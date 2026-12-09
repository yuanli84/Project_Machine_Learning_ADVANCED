"""Ghép các khâu của Pipeline A.

  âm thanh ─┬→ Zipformer streaming (chạy liên tục, partial + thời gian từng từ)
            └→ Silero VAD (chỉ để biết người nói vừa dừng)
           → đặt dấu câu → Segmenter (tách câu ngay cả khi người nói không dừng)
           ├─ câu đang mở → policy wait-k → dịch bản tạm → Stabilizer (LocalAgreement) → "draft"
           └─ câu vừa chốt ─┬→ dịch ngay bản Zipformer → "final" (provisional=True)   [luồng nhanh]
                            └→ Whisper nghe lại đúng đoạn âm thanh của câu → dịch beam 4 → "final"  [luồng chốt]

Ba luồng:
- luồng âm thanh (push): VAD, ASR, dấu câu, tách câu. Không bao giờ chờ model dịch.
- luồng nhanh: bản tạm (kiểu "mới nhất thắng") và bản chốt tạm thời của câu vừa tách.
- luồng chốt: Whisper + dịch chất lượng, theo đúng thứ tự câu. Whisper chậm (~1 s/câu) nên không được
  làm nghẽn bản tạm của câu kế tiếp.

Vì sao luồng ASR không bị cắt theo VAD nữa: bản cũ tạo luồng ASR mới và reset VAD ở mỗi khoảng lặng. VAD
vừa reset báo "bắt đầu nói" muộn, phần pre-roll chỉ còn 1–2 chunk, và Zipformer còn bỏ ~1 s đầu mỗi luồng
mới, nên câu nào cũng mất vài từ đầu ("then you can start with" → "t with"). Giờ câu được tách trên một
luồng liên tục, VAD chỉ là một tín hiệu ngắt câu.

Mỗi câu có một số `utt` tăng dần; giao diện thay bản tạm bằng bản chốt theo số này.
"""
from __future__ import annotations
import threading
from collections import deque
from dataclasses import dataclass
from typing import Callable
import numpy as np
from .config import Cfg
from .metrics import Metrics, now
from .policy import WaitKPolicy
from .punct import NullPunctuator
from .refine import ZWord
from .segmenter import find_cut, split_all
from .stabilizer import Stabilizer


@dataclass
class Event:
    type: str            # "src" | "draft" | "final"
    utt: int
    text: str = ""       # bản dịch (draft/final)
    stable: str = ""
    tail: str = ""
    src: str = ""        # câu tiếng Anh tương ứng (final: bản Whisper nếu có)
    t: float = 0.0
    provisional: bool = False   # final: bản chốt tạm (Zipformer), bản Whisper sẽ thay sau
    asr: str = ""        # final: bản Zipformer đã đặt dấu, để so với bản Whisper
    reason: str = ""     # final: vì sao tách câu ở đây (punct/comma/conj/hard/pause)


@dataclass
class _Draft:
    utt: int
    text: str
    t_in: float          # lúc chunk âm thanh gây ra yêu cầu này đến


@dataclass
class _Sealed:
    utt: int
    text: str            # câu Zipformer đã đặt dấu
    audio: np.ndarray    # âm thanh của câu, đệm thêm hai bên
    inner: tuple[float, float]   # phần thuộc câu này trong `audio` (giây)
    ctx: list                    # list[ZWord]: từ Zipformer trong `audio`, để gióng với Whisper
    t_in: float
    reason: str


class _Identity:
    """Glossary rỗng (khi chạy không có backend)."""
    def translate(self, text, fn, keep=()): return fn(text)
    def apply(self, text): return text
    def hotwords(self, context=""): return []
    def correct(self, text): return text


class Engine:
    def __init__(self, cfg: Cfg, asr, vad, translator, on_event: Callable[[Event], None],
                 metrics: Metrics | None = None, final_translator=None, glossary=None,
                 punct=None, refiner=None):
        # Bản tạm và bản chốt cùng dùng Marian: bản tạm beam 1 (nhanh), bản chốt beam 4.
        self.cfg, self.asr, self.vad, self.mt = cfg, asr, vad, translator
        self.mt_final = final_translator or translator
        if glossary is None:
            from .glossary import Glossary
            glossary = Glossary()              # rỗng, nhưng vẫn giữ chỗ được tên riêng (names.py)
        self.gloss = glossary
        self.punct = punct or NullPunctuator()
        self.refiner = refiner                    # WhisperRefiner hoặc None
        self.on_event = on_event
        self.m = metrics or Metrics()
        self.policy = WaitKPolicy(cfg.policy)
        self.stab = Stabilizer(cfg.stab)
        self.sr = cfg.audio.sample_rate
        self.utt = 0

        # --- trạng thái luồng âm thanh (vị trí tính bằng mẫu, từ đầu luồng ASR hiện tại) ---
        self._buf = np.zeros(0, np.float32)     # âm thanh từ mẫu _base tới _n
        self._pending: list[np.ndarray] = []
        self._base = 0
        self._n = 0
        self._cut = 0                            # mẫu bắt đầu câu đang mở
        self._ncommit = 0                        # số từ ASR thuộc các câu đã chốt
        self._open = 0                           # số từ của câu đang mở (lần partial gần nhất)
        self._speaking = False
        self._end_wait = -1                      # đếm ngược chunk sau khi VAD báo dừng

        # --- hàng đợi giữa các luồng ---
        self._lock = threading.Condition()
        self._draft: _Draft | None = None
        self._prov: deque[_Sealed] = deque()     # luồng nhanh: bản chốt tạm
        self._finals: deque[_Sealed] = deque()   # luồng chốt
        self._closing = False
        self._sealed_upto = -1                   # câu <= số này đã chốt: bỏ bản tạm đến muộn
        self._final_done = -1                    # câu <= số này đã có bản chốt cuối
        self._stab_utt = -1
        self._fast = threading.Thread(target=self._fast_loop, daemon=True)
        self._slow = threading.Thread(target=self._final_loop, daemon=True)
        self._fast.start()
        self._slow.start()

    @property
    def refining(self) -> bool:
        return self.refiner is not None and self.refiner.enabled

    # ======================= luồng âm thanh =======================
    def push(self, chunk: np.ndarray, t_in: float) -> None:
        t0 = now()
        events = self.vad.feed(chunk)
        self._pending.append(chunk)
        self._n += len(chunk)
        changed = self.asr.feed(chunk) is not None
        if "start" in events:
            self._speaking, self._end_wait = True, -1
        if "end" in events:
            self._speaking, self._end_wait = False, self.cfg.seg.end_wait_chunks
        if changed:
            self._on_partial(t_in)
        if self._end_wait == 0:
            self._end_wait = -1
            self._seal_rest(self.asr.words(), t_in)
        elif self._end_wait > 0:
            self._end_wait -= 1
        if not self._speaking and self._end_wait < 0:
            self._idle()
        elif self._n > self.cfg.asr.max_stream_s * self.sr:
            self._new_stream(t_in)               # nói liên tục quá lâu: ép tạo luồng mới
        self.m.add("push", now() - t0)

    def _sec_to_sample(self, t: float) -> int:
        return int(t * self.sr)

    def _sample_at(self, t_word: float) -> int:
        """Điểm cắt âm thanh ngay trước một từ (bù độ trễ timestamp của Zipformer)."""
        s = self._sec_to_sample(t_word - self.cfg.asr.lag_s)
        return min(max(s, self._cut), self._n)

    def _audio(self, a: int, b: int) -> np.ndarray:
        if self._pending:
            self._buf = np.concatenate([self._buf, *self._pending])
            self._pending = []
        a, b = max(a, self._base), max(b, self._base)
        return self._buf[a - self._base:b - self._base].copy()

    def _trim(self) -> None:
        """Bỏ âm thanh không còn cần (trước câu đang mở, trừ phần đệm cho Whisper)."""
        keep = max(0, self._cut - self._sec_to_sample(self.cfg.whisper.pad_s))
        if keep - self._base > self.sr * 5:
            self._audio(0, 0)                    # gom _pending vào _buf
            self._buf = self._buf[keep - self._base:]
            self._base = keep

    def _keep(self, text: str) -> list[str]:
        """Tên riêng cần giữ nguyên khi dịch câu này (mặc định tắt, xem config MtCfg.protect_names)."""
        if not getattr(self.cfg.mt, "protect_names", False) or self.cfg.mt.kind != "marian":
            return []
        from .names import names_to_keep
        return names_to_keep(text)

    def _on_partial(self, t_in: float) -> None:
        allw = self.asr.words()
        words = allw[self._ncommit:]
        self._open = len(words)
        if not words:
            return
        t0 = now()
        pw = self.punct.punctuate([w.text for w in words])
        cut = find_cut(pw, self.cfg.seg)
        while cut and cut[0] < len(words):
            n, reason = cut
            self._seal(pw[:n], allw, self._sample_at(words[n].t), t_in, reason)
            words = words[n:]
            pw = self.punct.punctuate([w.text for w in words])
            cut = find_cut(pw, self.cfg.seg)
        self._open = len(words)
        self.m.add("punct_seg", now() - t0)
        if not pw:
            return
        src = " ".join(pw)
        self.on_event(Event("src", self.utt, src=src, t=now()))
        text = self.policy.decide(src)
        if text:
            with self._lock:
                self._draft = _Draft(self.utt, text, t_in)
                self._lock.notify_all()

    def _seal(self, pw: list[str], allw: list, end: int, t_in: float, reason: str) -> None:
        """Chốt câu đang mở: các từ `pw` (= allw[_ncommit:_ncommit+len(pw)]), âm thanh từ _cut tới `end`
        (cộng phần đệm hai bên)."""
        pad = self._sec_to_sample(self.cfg.whisper.pad_s)
        a, b = max(self._base, self._cut - pad), min(self._n, end + pad)
        audio = self._audio(a, b)
        inner = ((self._cut - a) / self.sr, (end - a) / self.sr)
        i0, i1 = self._ncommit, self._ncommit + len(pw)
        lag = self.cfg.asr.lag_s
        ctx = ([ZWord(w.text, -1) for w in allw[:i0] if self._sec_to_sample(w.t - lag) >= a - pad]
               + [ZWord(w, 0) for w in pw]
               + [ZWord(w.text, 1) for w in allw[i1:] if self._sec_to_sample(w.t - lag) <= b])
        self.m.add("seg_delay", (self._n - end) / self.sr)   # đã nghe thêm bao lâu sau câu mới tách được
        r = _Sealed(self.utt, " ".join(pw), audio, inner, ctx, t_in, reason)
        self._cut = end
        self._ncommit += len(pw)
        with self._lock:
            self._sealed_upto = self.utt
            if self.refining:
                self._prov.append(r)
            self._finals.append(r)
            self._lock.notify_all()
        self.utt += 1
        self.policy.reset()
        self._trim()

    def _seal_rest(self, allw, t_in: float) -> None:
        """Người nói đã dừng: chốt mọi từ của câu đang mở (có thể chia thành vài câu)."""
        self._open = 0
        words = allw[self._ncommit:]
        if not words:
            return
        pw = self.punct.punctuate([w.text for w in words])
        pos = 0
        pieces = split_all(pw, self.cfg.seg)
        for k, (n, reason) in enumerate(pieces):
            if k == len(pieces) - 1:
                # Câu cuối: dừng ~1 s sau lúc từ cuối bắt đầu, không đưa cả khoảng lặng cho Whisper
                # (Whisper hay "nghe" ra chữ trong im lặng).
                end = min(self._n, max(self._cut, self._sec_to_sample(words[-1].t - self.cfg.asr.lag_s + 1.0)))
            else:
                end = self._sample_at(words[pos + n].t)
            self._seal(pw[pos:pos + n], allw, end, t_in, "pause" if k == len(pieces) - 1 else reason)
            pos += n

    def _idle(self) -> None:
        """Đang im lặng và không còn câu mở: dời điểm bắt đầu câu tới gần hiện tại, thỉnh thoảng làm mới luồng."""
        if self._open:
            return
        self._cut = max(self._cut, self._n - self.sr)
        self._trim()
        if self._n > self.cfg.asr.reset_after_s * self.sr:
            self._new_stream(now())

    def _new_stream(self, t_in: float) -> None:
        self.asr.finish()
        self._seal_rest(self.asr.final_words, t_in)
        self._buf, self._pending = np.zeros(0, np.float32), []
        self._base = self._n = self._cut = self._ncommit = self._open = 0

    def close(self) -> None:
        self.asr.finish()
        self._seal_rest(self.asr.final_words, now())
        with self._lock:
            self._closing = True
            self._lock.notify_all()
        self._fast.join(timeout=30)
        self._slow.join(timeout=120)

    # ======================= luồng nhanh =======================
    def _fast_loop(self) -> None:
        while True:
            with self._lock:
                while not self._prov and self._draft is None and not self._closing:
                    self._lock.wait()
                if self._prov:
                    job = self._prov.popleft()
                elif self._draft is not None:
                    job, self._draft = self._draft, None
                else:
                    return
            try:
                if isinstance(job, _Sealed):
                    self._provisional(job)
                else:
                    self._translate_draft(job)
            except Exception:                    # một câu lỗi không được làm chết cả luồng
                import sys, traceback
                print("[engine] lỗi bản tạm:", traceback.format_exc(), file=sys.stderr, flush=True)

    def _translate_draft(self, r: _Draft) -> None:
        with self._lock:
            if r.utt <= self._sealed_upto:
                return                           # bản tạm của câu đã chốt
        if r.utt != self._stab_utt:
            self.stab.reset()
            self._stab_utt = r.utt
        locked = self.stab.locked if self.cfg.policy.force_prefix else ""
        t0 = now()
        out = self.gloss.translate(r.text, lambda s: self.mt.translate(s, final=False, prefix=locked))
        t1 = now()
        v = self.stab.update(out)
        with self._lock:
            if r.utt <= self._sealed_upto:
                return
            self.m.add("mt_draft", t1 - t0, words=len(r.text.split()))
            self.m.add("e2e_draft", now() - r.t_in)
            self.on_event(Event("draft", r.utt, text=v.text, stable=v.stable, tail=v.tail, src=r.text, t=now()))

    def _provisional(self, r: _Sealed) -> None:
        src = self.gloss.correct(r.text)
        out = self.gloss.translate(src, lambda s: self.mt.translate(s, final=True), self._keep(src))
        with self._lock:
            if r.utt <= self._final_done:
                return                           # bản Whisper đã ra trước: không ghi đè
            self.m.add("e2e_provisional", now() - r.t_in)
            self.on_event(Event("final", r.utt, text=out, src=src, asr=r.text, provisional=True,
                                reason=r.reason, t=now()))

    # ======================= luồng chốt =======================
    def _final_loop(self) -> None:
        while True:
            with self._lock:
                while not self._finals and not self._closing:
                    self._lock.wait()
                if not self._finals:
                    return
                r = self._finals.popleft()
                behind = len(self._finals) >= self.cfg.whisper.max_backlog
            try:
                self._final(r, skip_whisper=behind)
            except Exception as e:               # một câu lỗi không được làm chết cả luồng chốt
                import sys, traceback
                print("[engine] lỗi bản chốt:", traceback.format_exc(), file=sys.stderr, flush=True)
                self._emit_final(r, "", r.text, f"error:{type(e).__name__}")

    def _final(self, r: _Sealed, skip_whisper: bool = False) -> None:
        src = r.text
        if skip_whisper and self.refining:
            self.m.add("whisper_skipped", 0.0)
        elif self.refining:
            t0 = now()
            terms = self.gloss.hotwords(r.text)
            prompt = ("Glossary: " + ", ".join(terms) + ".") if terms else ""
            src = self.refiner.refine(r.audio, r.text, prompt, r.inner, r.ctx)
            self.m.add("whisper", now() - t0, audio_s=round(len(r.audio) / self.sr, 2))
        src = self.gloss.correct(src)
        t0 = now()
        out = self.gloss.translate(src, lambda s: self.mt_final.translate(s, final=True), self._keep(src)) if src else ""
        self.m.add("mt_final", now() - t0, words=len(src.split()))
        self._emit_final(r, out, src, r.reason)

    def _emit_final(self, r: _Sealed, out: str, src: str, reason: str) -> None:
        with self._lock:
            self._final_done = max(self._final_done, r.utt)
            self.m.add("e2e_final", now() - r.t_in)
            self.on_event(Event("final", r.utt, text=out, src=src, asr=r.text, reason=reason, t=now()))
