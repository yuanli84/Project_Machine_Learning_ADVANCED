"""Engine Python của Pipeline A (dịch âm thanh trực tiếp), chạy như tiến trình con của backend .NET (EngineHost.cs).

Giao thức: mỗi dòng là một JSON. stdin = lệnh, stdout = sự kiện, stderr = log.

Lệnh vào:
  {"cmd":"start","source":"loopback"}                              bắt đầu nghe loa
  {"cmd":"start","source":"wav","path":"x.wav","realtime":true}    hoặc dịch một file
  {"cmd":"stop"}
  {"cmd":"glossary","entries":[{"from":"PyTorch","to":"PyTorch"}]}  (backend gửi lại mỗi khi bảng thuật ngữ đổi)
  {"cmd":"briefing","terms":["PyTorch","ARR"]}                       (từ khoá tiếng Anh của buổi họp, làm gợi ý cho Whisper)
  {"cmd":"config","k":4,"step":2,"holdLast":1,"agree":2,"whisper":"small.en","earlyWhisper":false}
  {"cmd":"shutdown"}

Sự kiện ra:
  {"type":"ready"}                                         đã nạp model; backend gửi glossary + config ngay sau đó
  {"type":"status","state":"idle|running|error","message":"..."}
  {"type":"src"|"draft"|"final"|"level"|"metrics", ...}   xem engine/pipeline.py
"""
from __future__ import annotations
import json
import sys
import threading
import traceback

_OUT = sys.stdout                            # kênh giao thức; main() chuyển print() lạc sang stderr
_out_lock = threading.Lock()


def emit(obj: dict) -> None:
    with _out_lock:
        _OUT.write(json.dumps(obj, ensure_ascii=False) + "\n")
        _OUT.flush()


def log(*a) -> None:
    print("[engine]", *a, file=sys.stderr, flush=True)


class Session:
    """Một phiên dịch chạy trong luồng riêng; stdin vẫn nhận lệnh (dừng, đổi cài đặt) trong lúc chạy."""

    def __init__(self, pipe):
        self.pipe = pipe
        self.thread: threading.Thread | None = None
        self.stop_ev = threading.Event()

    @property
    def busy(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self, c: dict) -> None:
        from engine.capture import LoopbackSource, WavSource
        if self.busy:
            self.stop()
        cfg = self.pipe.cfg
        if c.get("source") == "wav":
            source = WavSource(c["path"], cfg.capture, realtime=bool(c.get("realtime", True)))
        else:
            source = LoopbackSource(cfg.capture)
        self.stop_ev = threading.Event()

        def run():
            try:
                self.pipe.run(source, self.stop_ev)
                emit({"type": "status", "state": "idle", "message": "đã dừng"})
            except Exception as e:
                log(traceback.format_exc())
                emit({"type": "status", "state": "error", "message": f"{type(e).__name__}: {e}"})

        self.thread = threading.Thread(target=run, daemon=True, name="session")
        self.thread.start()

    def stop(self) -> None:
        if self.busy:
            self.stop_ev.set()
            self.thread.join(timeout=30)


def main() -> None:
    sys.stdout = sys.stderr                  # mọi print() lạc đi vào stderr, không làm hỏng giao thức JSON
    from engine.config import Cfg
    from engine.pipeline import LivePipeline
    cfg = Cfg()
    try:
        pipe = LivePipeline(cfg, emit, log)
    except Exception as e:
        log(traceback.format_exc())
        emit({"type": "status", "state": "error", "message": f"Không nạp được model: {e}"})
        return
    session = Session(pipe)
    emit({"type": "ready"})
    emit({"type": "status", "state": "idle", "message": "sẵn sàng"})
    log("sẵn sàng")

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            c = json.loads(line)
        except json.JSONDecodeError:
            log("dòng không phải JSON:", line[:80])
            continue
        cmd = c.get("cmd")
        try:
            if cmd == "start":
                session.start(c)
            elif cmd == "stop":
                session.stop()
            elif cmd == "glossary":
                pipe.set_glossary(c.get("entries", []))
                log(f"glossary: {len(c.get('entries', []))} mục, {len(pipe.corrector.hotwords)} hotwords")
            elif cmd == "briefing":
                pipe.ctx.set_keywords(c.get("terms", []))
                log(f"briefing: {len(c.get('terms', []))} từ khoá cho Whisper")
            elif cmd == "config":
                cfg.apply_settings(c)
                log(f"config: k={cfg.policy.k} step={cfg.policy.step} hold={cfg.policy.hold_last} "
                    f"agree={cfg.stab.agree} whisper={cfg.whisper.model} early={cfg.early_whisper}")
            elif cmd == "shutdown":
                break
        except Exception as e:
            log(traceback.format_exc())
            emit({"type": "status", "state": "error", "message": f"{type(e).__name__}: {e}"})
    session.stop()


if __name__ == "__main__":
    main()
