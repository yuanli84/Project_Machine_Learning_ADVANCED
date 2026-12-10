"""Ghép mọi khâu của Pipeline A thành một luồng chạy thời gian thực.

                 ┌──────────── luồng THU ÂM ────────────┐
  loa/wav ──────▶│ capture: chunk 120 ms → hàng đợi      │
                 └──────────────────┬───────────────────┘
                                    ▼
  ┌──────────────────────── luồng ÂM THANH (vòng lặp chính) ─────────────────────────────┐
  │ tiền xử lý → Silero VAD ─┬──── hết đoạn nói (VAD) ───────────────────────────┐       │
  │                          └▶ Zipformer streaming → partial → dấu câu            │       │
  │                               → câu chốt: cắt âm thanh của câu theo mốc token ─┤       │
  │                               → tách câu: câu đã chốt ──▶ [dịch chốt tạm]      │       │
  │                               → phần đang nói: wait-k ──▶ [dịch tạm]           │       │
  └───────────────────────────────────────────────────────────────────────────────┼───────┘
                                                                                   ▼
  ┌──── luồng DỊCH (ưu tiên bản chốt, bản tạm chỉ giữ cái mới nhất) ────┐   ┌──── luồng WHISPER ────┐
  │ sửa lỗi nghe nhầm → glossary → Marian (+ngữ cảnh) → Stabilizer    │   │ nghe lại từng câu (ghép│
  │                                                                  │   │ khi dồn việc) → sửa    │
  │ → sự kiện draft / final(provisional)                              │   │ lỗi → gióng theo câu   │
  └──────────────────────────────────────────────────────────────────┘   │ → Marian → final       │
                                                                          └───────────────────────┘
Tách thành nhiều luồng vì: Whisper mất 0,5–2 s, Marian 50–150 ms; nếu chạy trong vòng lặp âm thanh thì vòng lặp
không kịp đọc chunk mới (120 ms/chunk) và âm thanh bị dồn ứ → trễ tăng dần.

Sự kiện phát ra (khớp frontend/src/types.ts):
  {"type":"src","utt":3,"text":"So today we will"}                      chữ tiếng Anh của câu đang nói
  {"type":"draft","utt":3,"stable":"Hôm nay","tail":"chúng ta sẽ","src":"..."}   bản dịch tạm
  {"type":"final","utt":3,"text":"...","src":"...","asr":"...","provisional":true,"reason":"punct|vad|maxlen"}
  {"type":"final","utt":3,"text":"...","src":"<chữ Whisper>","asr":"<chữ Zipformer>","provisional":false,"reason":"whisper"}
  {"type":"level","rms":0.03}   {"type":"metrics","stages":{...}}
"""
from __future__ import annotations
import queue

import numpy as np
import threading
import time
from collections import deque
from typing import Callable

from .asr_stream import StreamingAsr
from .config import Cfg
from .context import ContextManager
from .correct import Corrector, load_common_words
from .glossary import Glossary
from .metrics import Metrics
from .policy import WaitK
from .preprocess import Preprocessor, rms
from .segmenter import complete_sentences, split_like, norm, trim_edges
from .stabilizer import Stabilizer
from .translate import Translator
from .vad import Vad, Segment
from .config import SAMPLE_RATE
from .whisper_final import WhisperFinalizer

Emit = Callable[[dict], None]


class LivePipeline:
    """Nạp model một lần; mỗi lần `run()` là một phiên dịch."""

    def __init__(self, cfg: Cfg, emit: Emit, log: Callable[..., None] = print):
        self.cfg, self.emit, self.log = cfg, emit, log
        # scipy/soxr được Preprocessor import lười (lần dùng đầu); nạp trước ở đây (luồng chính, lúc khởi động)
        # vì nạp lần đầu trên luồng phụ của một phiên (session thread) từng bị treo vô thời hạn trên Windows —
        # xung đột loader lock của DLL BLAS/LAPACK với onnxruntime/ctranslate2 đã nạp sẵn.
        import scipy.signal  # noqa: F401
        import soxr  # noqa: F401
        log("nạp Zipformer streaming + model dấu câu...")
        self.asr = StreamingAsr(cfg.asr)
        log("nạp Marian opus-mt-en-vi (CTranslate2 INT8)...")
        self.mt = Translator(cfg.mt)
        self.mt.final("Warm up.")
        self.whisper = WhisperFinalizer(cfg.whisper)
        self.glossary = Glossary()
        self.corrector = Corrector(cfg.correct, load_common_words(cfg.mt.ct2_dir / "source.spm"))
        self.ctx = ContextManager(cfg.context)
        self.metrics = Metrics()
        if not self.asr.hotwords_ok:
            log("Zipformer dùng greedy_search: không có hotwords")
        if self.asr.punct is None:
            log("CẢNH BÁO: thiếu model dấu câu, câu chỉ được chốt khi VAD báo hết đoạn nói")

    # ================================================================== glossary
    def set_glossary(self, entries: list[dict]) -> None:
        self.glossary.set_entries(entries)
        self.corrector.set_terms(entries)
        self.asr.set_hotwords(self.corrector.hotwords)

    def _translate_final(self, en: str, provisional: bool = False) -> str:
        """Bản chốt: thuật ngữ (giữ chỗ trên câu nguồn) → Marian beam 4 (+ ngữ cảnh nếu bật) → thay trên bản Việt."""
        mt = self.mt.provisional if provisional else self.mt.final
        return self.glossary.translate(en, lambda s: self.ctx.translate(s, mt))

    # ================================================================== một phiên
    def run(self, source, stop: threading.Event) -> None:
        cfg = self.cfg
        self.metrics.clear()
        self.ctx.clear()
        S = _Session()
        S.pre = Preprocessor(cfg.pre)
        S.vad_early = cfg.early_whisper
        S.vad = Vad(cfg.vad, early=S.vad_early)
        S.policy = WaitK(cfg.policy)
        self.asr.finish_segment()                       # bỏ dư âm của phiên trước
        S.stream_audio = []
        self.S = S
        if self.whisper.enabled:
            self.log(f"nạp Whisper {cfg.whisper.model}...")
            self.whisper.warm_up()

        audio_q: queue.Queue = queue.Queue(maxsize=200)
        threads = [
            threading.Thread(target=self._capture_loop, args=(source, audio_q, stop), daemon=True, name="capture"),
            threading.Thread(target=self._mt_loop, daemon=True, name="mt"),
            threading.Thread(target=self._whisper_loop, daemon=True, name="whisper"),
        ]
        for t in threads:
            t.start()
        self.emit({"type": "status", "state": "running", "message": "đang nghe"})
        try:
            while True:
                try:
                    item = audio_q.get(timeout=0.2)
                except queue.Empty:
                    if stop.is_set():
                        break
                    continue
                if item is None:                         # nguồn đã hết (wav) hoặc bị dừng
                    break
                chunk, rate, t_cap = item
                self._process(chunk, rate, t_cap)
            # Xả: câu cuối cùng (nếu còn) được chốt như hết đoạn nói
            for seg in S.vad.flush():
                self._end_segment(seg)
            if S.seg_has_speech and S.committed_words < len(self.asr.partial().split()):
                self._end_segment(None)
        finally:
            source.stop()
            S.whisper_q.put(None)
            threads[2].join()
            with S.cv:
                S.closing = True
                S.cv.notify_all()
            threads[1].join()
            self.emit({"type": "metrics", "stages": self.metrics.snapshot()})

    # ------------------------------------------------------------------ luồng thu âm
    def _capture_loop(self, source, q: queue.Queue, stop: threading.Event) -> None:
        try:
            for chunk, rate in source:
                if stop.is_set():
                    break
                q.put((chunk, rate, time.perf_counter()))
        except Exception as e:
            self.log(f"lỗi thu âm: {type(e).__name__}: {e}")
            self.emit({"type": "status", "state": "error", "message": f"Không thu được âm thanh: {e}"})
        finally:
            q.put(None)

    # ------------------------------------------------------------------ vòng lặp âm thanh
    def _process(self, chunk, rate: int, t_cap: float) -> None:
        S, m = self.S, self.metrics
        now = time.perf_counter()
        m.add("lag_queue", (now - t_cap) * 1000)    # âm thanh phải đợi bao lâu mới được xử lý (lớn dần = không kịp)
        with m.time("pre"):
            x = S.pre(chunk, rate)
        if len(x) == 0:
            return
        if now - S.t_level > 0.1:
            S.t_level = now
            self.emit({"type": "level", "rms": round(rms(x), 5)})

        # đổi "Whisper chạy sớm" giữa phiên: chỉ thay VAD khi đang không ai nói
        if self.cfg.early_whisper != S.vad_early and not S.vad.speaking:
            S.vad_early = self.cfg.early_whisper
            S.vad = Vad(self.cfg.vad, early=S.vad_early)

        with m.time("vad"):
            S.vad.accept(x)
            segs = S.vad.pop()
        S.stream_audio.append(x)                     # giữ âm thanh của stream hiện tại để cắt theo câu cho Whisper
        with m.time("asr_stream"):
            self.asr.accept(x)
            raw = self.asr.partial()

        if S.vad.speaking:
            if not S.seg_has_speech:
                S.utt_start.setdefault(S.utt, now)      # người bắt đầu nói câu này (để đo "nói → thấy tiếng Việt")
            S.seg_has_speech, S.t_speech = True, now
        if raw != S.last_raw:
            S.last_raw = raw
            self._on_text(raw, final=False)
        for seg in segs:
            self._end_segment(seg)

        # Zipformer ra chữ mà VAD không hề thấy tiếng nói (nhạc, tiếng ồn) trong 3 s → bỏ, không dịch
        if raw and not S.seg_has_speech and now - S.t_speech > 3.0:
            self.asr.finish_segment()
            S.committed_words, S.last_raw = 0, ""
            S.stream_audio, S.sent_cut = [], None
            self.emit({"type": "src", "utt": S.utt, "text": ""})

        if now - S.t_metrics > 2.0:
            S.t_metrics = now
            self.emit({"type": "metrics", "stages": m.snapshot()})

    def _on_text(self, raw: str, final: bool) -> None:
        """Chữ mới của đoạn nói hiện tại → chốt các câu đã trọn, phần còn lại đưa qua wait-k."""
        S, cfg = self.S, self.cfg
        rest = raw.split()[S.committed_words:]
        if not rest:
            return
        with self.metrics.time("punct"):
            pw = self.asr.punctuate(" ".join(rest)).split()
        if len(pw) != len(rest):                        # model dấu câu tách/ghép từ: không dám cắt sớm
            pw = [w.lower() for w in rest]
            cuts = []
        else:
            cuts = complete_sentences(pw, margin=0 if final else 2)
        prev = 0
        times = None
        if cuts and not final and self._sentence_mode():
            times = self.asr.word_times()
            if len(times) != len(raw.split()):          # token không khớp từ: để câu này cho Whisper lúc hết đoạn
                times = None
        for c in cuts:
            utt = self._commit(" ".join(pw[prev:c]), "punct" if not final else "vad")
            w_end = S.committed_words + c - prev       # chỉ số từ (trong cả stream) ngay sau câu vừa chốt
            if utt is not None and times is not None:
                self._send_sentence(utt, times, w_end)
            S.committed_words = w_end
            prev = c
        cur = pw[prev:]
        if not cur:
            self.emit({"type": "src", "utt": S.utt, "text": ""})
            return
        if final:
            self._commit(" ".join(cur), "vad")
            S.committed_words += len(cur)
            return
        if len(cur) > cfg.policy.max_words:             # nói liền một mạch không có dấu chấm: cắt ở dấu phẩy cuối
            commas = [i + 1 for i, w in enumerate(cur[:-3]) if w.endswith(",")]
            c = commas[-1] if commas else len(cur) - cfg.policy.hold_last
            self._commit(" ".join(cur[:c]), "maxlen")
            S.committed_words += c
            cur = cur[c:]
        text = self.corrector.correct(" ".join(cur))
        self.emit({"type": "src", "utt": S.utt, "text": text})
        vis = S.policy.visible(text.split())
        if S.policy.should_translate(len(vis)):
            with S.cv:
                S.draft = (S.utt, " ".join(vis), S.policy.budget(len(vis)), time.perf_counter())
                S.cv.notify()

    def _commit(self, en: str, reason: str) -> int | None:
        """Chốt một câu: gán số câu (utt), gửi đi dịch bản chốt, nhớ lại để Whisper thay sau."""
        S = self.S
        en = self.corrector.correct(en.strip())
        if not any(c.isalnum() for c in en):
            return None
        utt = S.utt
        S.utt += 1
        S.utt_start.setdefault(S.utt, time.perf_counter())   # câu sau bắt đầu ngay khi câu này được chốt
        S.policy.reset()
        provisional = self.whisper.enabled
        if provisional:
            S.provisional.add(utt)
        S.seg_utts.append((utt, en))
        S.commit_t[utt] = time.perf_counter()
        S.utt_en[utt] = en
        S.prov_done[utt] = threading.Event()
        with S.cv:
            S.finals.append((utt, en, reason, provisional))
            S.draft = None
            S.cv.notify()
        return utt

    def _sentence_mode(self) -> bool:
        return self.whisper.enabled and self.cfg.whisper.unit == "sentence"

    def _stream_slice(self, t0: float, t1: float | None) -> "np.ndarray":
        audio = np.concatenate(self.S.stream_audio) if self.S.stream_audio else np.zeros(0, np.float32)
        a = max(0, int(t0 * SAMPLE_RATE))
        b = len(audio) if t1 is None else min(len(audio), int(t1 * SAMPLE_RATE))
        return audio[a:b]

    def _send_sentence(self, utt: int, times: list[tuple[float, float]], w_end: int) -> None:
        """Cắt âm thanh của câu `utt` (từ chỗ cắt trước tới giữa từ cuối câu và từ đầu câu sau), gửi Whisper ngay."""
        S = self.S
        # Token được phát ra TRỄ hơn lúc từ bắt đầu nói (transducer phải nghe một phần từ mới "nhận ra" nó), nên
        # không có chỗ cắt nào chắc chắn đúng. Cho hai câu GỐI lên nhau: câu này kéo tới qua token đầu của câu sau
        # một chút, câu sau bắt đầu ngay sau token cuối của câu này. Từ thừa ở mép được bỏ bằng trim_edges().
        last_end, next_start = times[w_end - 1][1], times[w_end][0]
        start = S.sent_cut if S.sent_cut is not None else max(0.0, times[0][0] - 0.4)
        audio = self._stream_slice(start, next_start + 0.1)
        S.sent_cut = last_end + 0.05
        S.seg_utts = [(u, e) for u, e in S.seg_utts if u != utt]
        S.whisper_q.put((audio, [(utt, S.utt_en[utt])], time.perf_counter()))

    def _end_segment(self, seg: Segment | None) -> None:
        """VAD báo hết đoạn nói: chốt nốt phần chữ còn lại, gửi đoạn âm thanh cho Whisper nghe lại."""
        S = self.S
        S.word_times_at_end = self.asr.word_times() if self._sentence_mode() else []
        raw = self.asr.finish_segment()
        self._on_text(raw, final=True)
        utts, S.seg_utts = S.seg_utts, []
        tail_audio = None
        if utts and self._sentence_mode():           # cắt TRƯỚC khi xoá bộ đệm của stream
            times = S.word_times_at_end
            start = S.sent_cut if S.sent_cut is not None else (max(0.0, times[0][0] - 0.4) if times else 0.0)
            tail_audio = self._stream_slice(start, None)
        S.committed_words, S.last_raw, S.seg_has_speech = 0, "", False
        S.stream_audio, S.sent_cut = [], None
        self.emit({"type": "src", "utt": S.utt, "text": ""})
        t_end = time.perf_counter()
        for u, _ in utts:
            S.seg_end_t.setdefault(u, t_end)
        if utts and tail_audio is not None:
            S.whisper_q.put((tail_audio, utts, time.perf_counter()))
        elif utts and seg is not None and self.whisper.enabled:
            S.whisper_q.put((seg.samples, utts, time.perf_counter()))
        elif utts:
            S.whisper_q.put((None, utts, time.perf_counter()))   # không có Whisper: chỉ cần "chốt hẳn" bản tạm

    def _first_vi(self, utt: int) -> None:
        S = self.S
        if utt not in S.first_vi_done and utt in S.utt_start:
            S.first_vi_done.add(utt)
            self.metrics.add("first_vi", (time.perf_counter() - S.utt_start[utt]) * 1000)

    # ------------------------------------------------------------------ luồng dịch
    def _mt_loop(self) -> None:
        S, m = self.S, self.metrics
        while True:
            with S.cv:
                while not S.finals and S.draft is None and not S.closing:
                    S.cv.wait()
                if S.finals:
                    job, kind = S.finals.popleft(), "final"
                elif S.draft is not None:
                    job, kind, S.draft = S.draft, "draft", None
                else:
                    return                               # closing và hết việc
            try:
                if kind == "final":
                    utt, en, reason, provisional = job
                    with m.time("mt_final"):
                        vi = self._translate_final(en, provisional)
                    S.done.add(utt)
                    S.prov_text[utt] = vi
                    self.emit({"type": "final", "utt": utt, "text": vi, "src": en, "asr": en,
                               "provisional": provisional, "reason": reason})
                    if not provisional:
                        self.ctx.add(en, vi)
                    S.prov_done[utt].set()
                    if utt in S.seg_end_t:
                        m.add("prov_delay", (time.perf_counter() - S.seg_end_t[utt]) * 1000)
                    self._first_vi(utt)
                else:
                    utt, en, budget, t_req = job
                    if utt in S.done:
                        continue
                    stab = S.stabs.get(utt)
                    if stab is None:
                        stab = S.stabs[utt] = Stabilizer(self.cfg.stab.agree)
                    mc = self.cfg.mt
                    prefix = " ".join(stab.stable) if mc.force_prefix else ""
                    limit = budget if mc.bounded_draft else 0
                    # Có thuật ngữ thì glossary thay bằng chỗ giữ trước khi dịch (s != en): khi đó không ép prefix
                    fn = lambda s: self.mt.draft(s, prefix if s == en else "", limit)
                    with m.time("mt_draft"):
                        vi = self.glossary.translate(en, fn)
                    if utt in S.done:                    # câu vừa được chốt trong lúc đang dịch tạm
                        continue
                    stable, tail = stab.update(vi.split()[:budget])
                    self.emit({"type": "draft", "utt": utt, "stable": stable, "tail": tail, "src": en})
                    m.add("draft_lag", (time.perf_counter() - t_req) * 1000)   # có chữ mới → bản tạm hiện ra
                    if stable or tail:
                        self._first_vi(utt)
            except Exception as e:
                self.log(f"lỗi dịch: {type(e).__name__}: {e}")

    # ------------------------------------------------------------------ luồng Whisper
    def _whisper_loop(self) -> None:
        S, m = self.S, self.metrics
        stop = False
        carry = None                                     # việc lấy ra nhưng không ghép vừa: làm ở vòng sau
        while True:
            if carry is not None:
                job, carry = carry, None
            elif stop:
                return
            else:
                job = S.whisper_q.get()
                if job is None:
                    return
            # Ghép các việc đang chờ vào một lần chạy (encoder Whisper tốn như nhau cho 3 s hay 24 s âm thanh)
            jobs = [job]
            total = len(job[0]) if job[0] is not None else 0
            while self.cfg.whisper.batch_max_s > 0 and job[0] is not None:
                try:
                    nxt = S.whisper_q.get_nowait()
                except queue.Empty:
                    break
                if nxt is None:
                    stop = True
                    break
                if nxt[0] is None or total + len(nxt[0]) > self.cfg.whisper.batch_max_s * SAMPLE_RATE:
                    carry = nxt                          # không ghép được: giữ lại, làm ngay vòng sau (giữ thứ tự)
                    break
                jobs.append(nxt)
                total += len(nxt[0])
            if len(jobs) > 1:
                gap = np.zeros(int(0.3 * SAMPLE_RATE), np.float32)
                audio = np.concatenate([p for j in jobs for p in (j[0], gap)][:-1])
                utts = [u for j in jobs for u in j[1]]
                t_end = jobs[0][2]
            else:
                audio, utts, t_end = job
            m.add("whisper_batch", len(jobs))
            for utt, _ in utts:                          # đợi bản chốt tạm của các câu này ra trước
                S.prov_done[utt].wait(10)
            if audio is not None and self.whisper.enabled and len(audio) < 0.3 * SAMPLE_RATE:
                # âm thanh quá ngắn: Whisper sẽ "bịa" (thường là chép lại prompt) → giữ bản chốt tạm
                for utt, en in utts:
                    self.emit({"type": "final", "utt": utt, "text": S.prov_text.get(utt, ""), "src": en, "asr": en,
                               "provisional": False, "reason": "whisper-skip"})
                    self.ctx.add(en, S.prov_text.get(utt, ""))
                continue
            if audio is None or not self.whisper.enabled:
                for utt, en in utts:
                    if utt in S.provisional:
                        # Đã hứa "sẽ có bản Whisper" nhưng giờ không có (Whisper bị tắt giữa chừng / không có âm thanh):
                        # gửi lại bản tạm dưới dạng bản chốt để giao diện và lịch sử coi là xong.
                        vi = S.prov_text.get(utt, "")
                        self.emit({"type": "final", "utt": utt, "text": vi, "src": en, "asr": en,
                                   "provisional": False, "reason": "no-whisper"})
                        self.ctx.add(en, vi)
                continue
            try:
                with m.time("whisper"):
                    text = self.whisper.transcribe(audio, self.ctx.whisper_prompt()
                                                   if self.cfg.whisper.use_context_prompt else "")
                text = self.corrector.correct(text)
                parts = split_like([en for _, en in utts], text)
                if self._sentence_mode():
                    parts = [trim_edges(p, en) for p, (_, en) in zip(parts, utts)]
                for (utt, en_asr), en in zip(utts, parts):
                    n_asr = len(en_asr.split())
                    if n_asr >= 3 and len(en.split()) < 0.5 * n_asr:
                        # Zipformer nghe rõ ≥ 3 từ mà Whisper gần như không ra gì: Whisper bỏ sót (hay gặp khi ghép
                        # nhiều câu), không phải tiếng ồn → giữ bản chốt tạm thay vì xoá dòng phụ đề.
                        m.add("whisper_miss", 0)
                        vi = S.prov_text.get(utt) or self._translate_final(en_asr)
                        self.emit({"type": "final", "utt": utt, "text": vi, "src": en_asr, "asr": en_asr,
                                   "provisional": False, "reason": "whisper-miss"})
                        self.ctx.add(en_asr, vi)
                        continue
                    if not any(c.isalnum() for c in en):
                        self.emit({"type": "final", "utt": utt, "text": "", "src": "", "asr": en_asr,
                                   "provisional": False, "reason": "whisper"})
                        continue
                    same = [norm(w) for w in en.split()] == [norm(w) for w in en_asr.split()]
                    if (same and self.cfg.reuse_same and utt in S.prov_text
                            and self.cfg.mt.beam_prov == self.cfg.mt.beam_final):
                        vi = S.prov_text[utt]                # Whisper xác nhận Zipformer nghe đúng: không dịch lại
                        m.add("reused", 0)
                    else:
                        with m.time("mt_final"):
                            vi = self._translate_final(en)
                    self.emit({"type": "final", "utt": utt, "text": vi, "src": en, "asr": en_asr,
                               "provisional": False, "reason": "whisper"})
                    self.ctx.add(en, vi)
                    if utt in S.commit_t:
                        m.add("final_wait", (time.perf_counter() - S.commit_t[utt]) * 1000)
                m.add("final_delay", (time.perf_counter() - t_end) * 1000)
            except Exception as e:
                self.log(f"lỗi Whisper: {type(e).__name__}: {e}")
                for utt, en in utts:
                    self.emit({"type": "final", "utt": utt, "text": S.prov_text.get(utt, ""), "src": en,
                               "asr": en, "provisional": False, "reason": "whisper-error"})


class _Session:
    """Trạng thái của một phiên dịch (để LivePipeline gọn)."""

    def __init__(self):
        self.pre = self.vad = self.policy = None
        self.vad_early = False
        self.utt = 0                       # số thứ tự câu tiếp theo (câu đang nói)
        self.committed_words = 0           # số từ Zipformer của đoạn nói hiện tại đã thuộc về câu đã chốt
        self.seg_utts: list[tuple[int, str]] = []   # các câu đã chốt trong đoạn nói hiện tại
        self.last_raw = ""
        self.seg_has_speech = False
        self.t_speech = time.perf_counter()
        self.t_level = self.t_metrics = 0.0
        self.utt_start: dict[int, float] = {}      # để đo: bắt đầu nói câu → chữ Việt đầu tiên
        self.first_vi_done: set[int] = set()
        self.seg_end_t: dict[int, float] = {}
        self.commit_t: dict[int, float] = {}       # để đo: câu được chốt → bản Whisper của câu đó
        self.utt_en: dict[int, str] = {}
        self.stream_audio: list = []               # âm thanh 16 kHz từ đầu stream Zipformer hiện tại
        self.sent_cut: float | None = None         # chỗ cắt (giây trong stream) của câu gần nhất đã gửi Whisper
        self.word_times_at_end: list = []      # để đo: hết câu (VAD) → bản chốt tạm
        # hàng đợi của luồng dịch
        self.cv = threading.Condition()
        self.finals: deque = deque()
        self.draft = None
        self.closing = False
        self.done: set[int] = set()
        self.stabs: dict[int, Stabilizer] = {}
        self.prov_text: dict[int, str] = {}
        self.provisional: set[int] = set()
        self.prov_done: dict[int, threading.Event] = {}
        self.whisper_q: queue.Queue = queue.Queue()
