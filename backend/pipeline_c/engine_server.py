"""Engine Python của Pipeline C (dịch video), chạy như tiến trình con của backend .NET.

Giao thức: mỗi dòng là một JSON. stdin = lệnh, stdout = sự kiện, stderr = log.

Lệnh vào:
  {"cmd":"transcribe","job":1,"path":"video.mp4","whisper":"small.en","mt":"marian"}
  {"cmd":"cancel","job":1}
  {"cmd":"glossary","entries":[{"from":"bờ","to":"ngân hàng"}]}
  {"cmd":"shutdown"}

Sự kiện ra:
  {"type":"ready","capabilities":{"whisper":[..],"defaultWhisper":"small.en","mt":["marian"]}}
  {"type":"status","state":"idle|error","message":"..."}
  {"type":"c_progress","job":1,"phase":"loading|transcribing","done":giây,"total":giây}
  {"type":"c_cue","job":1,"idx":0,"start":0.0,"end":4.9,"en":".."}     câu tiếng Anh vừa nhận dạng xong
  {"type":"c_vi","job":1,"idx":0,"vi":".."}                             bản dịch của câu đó
  {"type":"c_done","job":1,"cues":12,"duration":33.0,"seconds":9.1}    hoặc c_error / c_cancelled
"""
from __future__ import annotations
import json, sys, threading, traceback

_OUT = sys.stdout                            # kênh giao thức; main() chuyển print() lạc sang stderr
_out_lock = threading.Lock()


def emit(obj: dict) -> None:
    with _out_lock:
        _OUT.write(json.dumps(obj, ensure_ascii=False) + "\n")
        _OUT.flush()


def log(*a) -> None:
    print("[engine]", *a, file=sys.stderr, flush=True)


from engine.config import Cfg
from engine.translate import Translator
from engine.glossary import Glossary
from engine.offline import OfflineRunner


class Jobs:
    """Một video tại một thời điểm (backend lo xếp hàng)."""

    def __init__(self, runner: OfflineRunner):
        self.runner = runner
        self.thread: threading.Thread | None = None
        self.cancel = threading.Event()
        self.job: int | None = None

    @property
    def busy(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self, job: int, path: str, whisper: str, mt: str) -> None:
        if self.busy:
            emit({"type": "c_error", "job": job, "message": "Engine đang xử lý video khác"})
            return
        self.cancel = threading.Event()
        self.job = job
        self.thread = threading.Thread(target=self.runner.run, args=(job, path, whisper, mt, self.cancel), daemon=True)
        self.thread.start()

    def stop(self, job: int | None = None) -> None:
        if self.busy and (job is None or job == self.job):
            self.cancel.set()


def load_translators(cfg: Cfg) -> dict[str, Translator]:
    if not cfg.mt.ct2_dir.exists():
        raise FileNotFoundError(f"Chưa có model dịch ở {cfg.mt.ct2_dir}. Chạy: python tools/convert_mt.py --kind marian")
    out = {"marian": Translator(cfg.mt)}      # chỉ Marian: app nhẹ (đã thử NLLB-600M, bỏ vì nặng; báo cáo mục 8)
    for t in out.values():
        t.translate("warm up")
    return out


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
    preload("numpy", "faster_whisper")
    sys.stdout = sys.stderr                  # mọi print() lạc đi vào stderr, không làm hỏng giao thức JSON
    cfg = Cfg()
    from engine.modelcheck import require, marian_files, whisper_files
    from engine.config import MODELS
    require(marian_files(cfg.mt.ct2_dir) + [(f"Whisper {cfg.whisper.default}", whisper_files(cfg.whisper.root, cfg.whisper.default))],
            emit, MODELS)
    log("nạp model dịch...")
    translators = load_translators(cfg)
    glossary = Glossary()
    jobs = Jobs(OfflineRunner(cfg.whisper, translators, glossary.translate, emit, cfg.sentence))
    emit({"type": "ready", "capabilities": {"whisper": list(cfg.whisper.allowed), "defaultWhisper": cfg.whisper.default,
                                            "mt": list(translators)}})
    emit({"type": "status", "state": "idle", "message": "sẵn sàng"})
    log("sẵn sàng, model dịch:", ", ".join(translators))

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
            if cmd == "transcribe":
                jobs.start(int(c["job"]), c["path"], c.get("whisper", cfg.whisper.default), c.get("mt", "marian"))
            elif cmd == "cancel":
                jobs.stop(c.get("job"))
            elif cmd == "glossary":
                glossary.set_entries(c.get("entries", []))
                log(f"glossary: {len(c.get('entries', []))} mục")
            elif cmd == "shutdown":
                break
        except Exception as e:
            log(traceback.format_exc())
            emit({"type": "status", "state": "error", "message": f"{type(e).__name__}: {e}"})
    jobs.stop()


if __name__ == "__main__":
    main()
