"""Engine Python chạy như tiến trình con của backend .NET.

Giao thức: mỗi dòng là một JSON. stdin = lệnh, stdout = sự kiện, stderr = log.

Lệnh vào:
  {"cmd":"start","source":"loopback"}                    thu âm thanh hệ thống (Windows)
  {"cmd":"start","source":"wav","path":"x.wav","realtime":true}
  {"cmd":"stop"}
  {"cmd":"glossary","entries":[{"from":"bờ","to":"ngân hàng"}]}
  {"cmd":"config","k":4,"step":2,"holdLast":1,"agree":2,"whisper":"small.en","beam":3,"asr":"ted"}
      whisper: off|tiny.en|base.en|small.en; beam: beam của Whisper khi chốt câu; asr: ted (Zipformer lớn finetune C4) | small (20M)
  {"cmd":"classify","id":1,"text":"đang xem F1 chặng Monaco"}   chọn glossary chủ đề từ câu ngữ cảnh (khung chat)
  {"cmd":"shutdown"}

Sự kiện ra:
  {"type":"ready"} {"type":"status","state":"idle|running|error","message":"..."}
  {"type":"src","utt":0,"text":"..."}
  {"type":"draft","utt":0,"stable":"..","tail":"..","src":".."}
  {"type":"final","utt":0,"text":"..","src":"..","provisional":true}   bản chốt tạm (Zipformer), ra ngay khi tách câu
  {"type":"final","utt":0,"text":"..","src":"..","asr":"..","provisional":false}   bản chốt cuối (Whisper nghe lại)
  {"type":"metrics","stages":{"e2e_draft":{"n":..,"p50":..,"p95":..,"max":..}}}
"""
from __future__ import annotations
import json, sys, threading, traceback
from typing import Callable
import numpy as np
from pathlib import Path

_OUT = sys.stdout                            # kênh giao thức; main() sẽ chuyển print() lạc sang stderr
_out_lock = threading.Lock()


def emit(obj: dict) -> None:
    with _out_lock:
        _OUT.write(json.dumps(obj, ensure_ascii=False) + "\n")
        _OUT.flush()


def log(*a) -> None:
    print("[engine]", *a, file=sys.stderr, flush=True)


from engine.config import Cfg, pick_asr, MODELS
from engine.topics import TopicClassifier
from engine.punct import make_punctuator
from engine.refine import WhisperRefiner
from engine.metrics import Metrics, now
from engine.vad import SileroVad
from engine.asr import StreamingAsr
from engine.translate import Translator
from engine.pipeline import Engine, Event
from engine.glossary import Glossary
from engine.audio import WavSource, LoopbackSource


class Session:
    def __init__(self, cfg, asr, vad, mt, mt_final, glossary, punct=None, refiner=None):
        self.cfg, self.asr, self.vad, self.mt, self.mt_final, self.glossary = cfg, asr, vad, mt, mt_final, glossary
        self.punct, self.refiner = punct, refiner
        self.thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.engine: Engine | None = None
        self.pending_asr: str | None = None      # đổi Zipformer lúc đang dịch: áp dụng ở lần bắt đầu tiếp theo

    def set_asr(self, name: str) -> None:
        """Đổi model Zipformer (bản tạm). Đang dịch thì chưa đổi, vì luồng nhận dạng đang giữ trạng thái của câu dở dang."""
        if self.running:
            self.pending_asr = name
            emit({"type": "status", "state": "running", "message": "model nhận dạng mới sẽ dùng từ lần bắt đầu sau"})
            return
        self._swap_asr(name)

    def _swap_asr(self, name: str) -> None:
        self.pending_asr = None
        acfg = pick_asr(name)
        if acfg.dir == self.cfg.asr.dir:
            return
        self.asr = StreamingAsr(acfg)
        self.cfg.asr = acfg
        log("đổi ASR:", acfg.dir.name)

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self, source: str, path: str | None, realtime: bool) -> None:
        if self.running:
            emit({"type": "status", "state": "running", "message": "đã chạy"})
            return
        self._stop.clear()
        self.thread = threading.Thread(target=self._run, args=(source, path, realtime), daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self.thread:
            self.thread.join(timeout=10)

    def _run(self, source: str, path: str | None, realtime: bool) -> None:
        metrics = Metrics()
        try:
            src = (WavSource(path, self.cfg.audio.chunk_ms, realtime=realtime) if source == "wav"
                   else LoopbackSource(self.cfg.audio.chunk_ms))
            if self.pending_asr:
                self._swap_asr(self.pending_asr)
            self.vad.reset()
            self.asr.finish()                                  # reset luồng ASR
            self.engine = Engine(self.cfg, self.asr, self.vad, self.mt, self._on_event, metrics,
                                 final_translator=self.mt_final, glossary=self.glossary,
                                 punct=self.punct, refiner=self.refiner)
            emit({"type": "status", "state": "running",
                  "message": src.describe() if hasattr(src, "describe") else source})
            last_metrics = last_level = now()
            for chunk, t_in in src:
                if self._stop.is_set():
                    break
                self.engine.push(chunk, t_in)
                if now() - last_level > 0.2:       # cho giao diện hiện mức âm thanh đang nghe được
                    rms = float(np.sqrt(np.mean(np.square(chunk)))) if len(chunk) else 0.0
                    emit({"type": "level", "rms": round(rms, 5)}); last_level = now()
                if now() - last_metrics > 5:
                    emit({"type": "metrics", "stages": _stages(metrics)}); last_metrics = now()
            self.engine.close()
            emit({"type": "metrics", "stages": _stages(metrics)})
            emit({"type": "status", "state": "idle", "message": "đã dừng" if self._stop.is_set() else "hết nguồn"})
        except Exception as e:                                  # báo lỗi về backend thay vì chết im
            log(traceback.format_exc())
            emit({"type": "status", "state": "error", "message": f"{type(e).__name__}: {e}"})

    def _on_event(self, e: Event) -> None:
        if e.type == "src":
            emit({"type": "src", "utt": e.utt, "text": e.src})
        elif e.type == "draft":
            emit({"type": "draft", "utt": e.utt, "stable": e.stable, "tail": e.tail, "src": e.src})
        else:
            emit({"type": "final", "utt": e.utt, "text": e.text, "src": e.src, "asr": e.asr,
                  "provisional": e.provisional, "reason": e.reason})


def _stages(m: Metrics) -> dict:
    out = {}
    for stage, xs in m.samples.items():
        ms = sorted(x * 1000 for x in xs)
        out[stage] = {"n": len(ms), "p50": round(ms[len(ms) // 2], 1),
                      "p95": round(ms[min(len(ms) - 1, int(len(ms) * 0.95))], 1), "max": round(ms[-1], 1)}
    return out


def _load_whisper(refiner: WhisperRefiner, running: Callable[[], bool] = lambda: False) -> None:
    """Nạp Whisper trước để câu đầu không phải chờ. Lỗi (thường do lần đầu không có mạng) thì tắt lượt hai
    và báo lên giao diện, app vẫn dịch được bằng Zipformer."""
    if not refiner.enabled:
        return
    name = refiner.cfg.model
    try:
        log(f"nạp Whisper {name}...")
        refiner.load()
        log(f"Whisper {name} sẵn sàng")
    except Exception as e:
        log(traceback.format_exc())
        refiner.set_model("off")
        emit({"type": "status", "state": "running" if running() else "idle",
              "message": f"Không nạp được Whisper {name} (lần đầu cần Internet). Đã tắt Whisper chốt câu."})


def preload(*names: str) -> None:
    """Nạp trước ở luồng chính các thư viện có DLL mà engine chỉ dùng tới trong luồng phụ.

    Trên Windows, nạp DLL lần đầu (numpy/OpenBLAS, ffmpeg của av...) ở luồng phụ trong khi luồng chính đang chặn đọc pipe stdin
    có thể treo vĩnh viễn: phần khởi tạo của DLL hỏi trạng thái stdin và phải chờ lệnh đọc kia xong. Bản app đóng gói gặp đúng lỗi
    này ở engine C (không còn transformers nạp sẵn numpy), nên mọi engine đều nạp trước, trước khi vào vòng đọc lệnh.
    """
    import importlib
    for n in names:
        try:
            importlib.import_module(n)
        except Exception as e:        # thiếu thư viện tuỳ chọn thì để engine báo lỗi đúng chỗ như cũ
            log("không nạp trước được", n, e)


def main() -> None:
    preload("numpy", "soxr", "pyaudiowpatch", "faster_whisper", "onnxruntime", "tokenizers")
    sys.stdout = sys.stderr                  # mọi print() lạc đi vào stderr, không làm hỏng giao thức JSON
    cfg = Cfg()
    from engine.modelcheck import require, marian_files, whisper_files
    a = cfg.asr
    need = [("VAD", cfg.vad.model)] + [(f"Zipformer ({n})", a.dir / f"{n}-{a.suffix}.onnx") for n in ("encoder", "decoder", "joiner")]
    need += [("Zipformer (tokens)", a.dir / "tokens.txt")] + marian_files(cfg.mt.ct2_dir)
    if cfg.whisper.model != "off":
        need.append((f"Whisper {cfg.whisper.model}", whisper_files(cfg.whisper.root, cfg.whisper.model)))
    require(need, emit, MODELS)
    log("nạp model...")
    vad, asr, mt = SileroVad(cfg.vad), StreamingAsr(cfg.asr), Translator(cfg.mt)
    mt.translate("warm up")
    punct = make_punctuator(cfg.punct)
    log("ASR:", cfg.asr.dir.name, "| dấu câu:", type(punct).__name__)
    refiner = WhisperRefiner(cfg.whisper)
    _load_whisper(refiner)
    mt_final = None                          # bản chốt dùng chung Marian với bản tạm (beam 4 thay vì 1)
    glossary = Glossary()
    sess = Session(cfg, asr, vad, mt, mt_final, glossary, punct, refiner)
    emit({"type": "ready"})
    emit({"type": "status", "state": "idle", "message": "sẵn sàng"})

    # Bộ chọn chủ đề glossary: thư mục glossary nằm cạnh các engine (bản app: resources/engines/glossary; mã nguồn: gốc repo)
    import os
    gdir = Path(os.environ.get("TRANSLATOR_GLOSSARY_DIR") or Path(__file__).resolve().parent.parent / "glossary")
    topics = TopicClassifier(gdir / "topics.json", MODELS / "minilm-multilingual") if (gdir / "topics.json").exists() else None
    if topics and topics.has_model():
        # nạp model embedding + tính mẫu chủ đề ở nền (~4 s), để lần gửi ngữ cảnh đầu không làm luồng đọc lệnh đứng;
        # DLL onnxruntime đã nạp ở luồng chính (preload) nên không dính lỗi treo khi nạp DLL trong luồng phụ
        threading.Thread(target=topics._load, name="topics-warm", daemon=True).start()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            c = json.loads(line)
        except json.JSONDecodeError:
            log("dòng không phải JSON:", line[:80]); continue
        cmd = c.get("cmd")
        try:
            if cmd == "start":
                sess.start(c.get("source", "loopback"), c.get("path"), c.get("realtime", True))
            elif cmd == "stop":
                sess.stop()
            elif cmd == "glossary":
                glossary.set_entries(c.get("entries", []))
                log(f"glossary: {len(c.get('entries', []))} mục")
            elif cmd == "config":
                p, s = cfg.policy, cfg.stab
                p.k = int(c.get("k", p.k)); p.step = int(c.get("step", p.step))
                p.hold_last = int(c.get("holdLast", p.hold_last)); s.agree = int(c.get("agree", s.agree))
                if "beam" in c:
                    refiner.cfg.beam = max(1, min(5, int(c["beam"])))
                if c.get("asr"):
                    sess.set_asr(str(c["asr"]))
                w = c.get("whisper")
                if w and w != refiner.cfg.model:
                    refiner.set_model(w)
                    threading.Thread(target=_load_whisper, args=(refiner, lambda: sess.running), daemon=True).start()
                log("config:", p, s, "whisper:", refiner.cfg.model, "beam:", refiner.cfg.beam, "asr:", sess.cfg.asr.dir.name)
            elif cmd == "classify":
                # chạy ở luồng chính; model embedding đã được nạp ngầm từ lúc mở engine (lần đầu ~4 s, nếu gửi sớm thì chờ nạp xong)
                try:
                    r = topics.classify(c.get("text", "")) if topics else {"topics": [], "method": "none", "why": {}}
                except Exception as ex:            # luôn trả lời đúng id, để backend không phải chờ hết 20 s
                    log(traceback.format_exc())
                    r = {"topics": [], "method": "error", "why": {"error": f"{type(ex).__name__}: {ex}"}}
                if topics:
                    r["names"] = {t: topics.names.get(t, t) for t in r["topics"]}
                emit({"type": "topics", "id": c.get("id"), **r})
            elif cmd == "shutdown":
                break
        except Exception as e:
            log(traceback.format_exc())
            emit({"type": "status", "state": "error", "message": f"{type(e).__name__}: {e}"})
    sess.stop()


if __name__ == "__main__":
    main()
