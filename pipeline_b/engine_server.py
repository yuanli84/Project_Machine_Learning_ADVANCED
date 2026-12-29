"""Engine Pipeline B chạy như tiến trình con của backend .NET.

Giao thức: mỗi dòng là một JSON. stdin = lệnh, stdout = sự kiện, stderr = log.

Lệnh vào:
  {"cmd":"image","id":"abc","path":"C:/.../x.png","region":"full"}   dịch một ảnh (tải lên / chụp camera)
        region: "full" | "subtitle" | [x0,y0,x1,y1] theo tỉ lệ 0..1
  {"cmd":"screen_start","monitor":1,"region":"subtitle","fps":2}     đọc màn hình liên tục
  {"cmd":"screen_stop"}
  {"cmd":"glossary","entries":[{"from":"machine learning","to":"học máy"}]}
  {"cmd":"shutdown"}

Sự kiện ra:
  {"type":"ready","capabilities":{"monitors":[{"index":1,"width":1920,"height":1080,...}],"regions":{...}}}
  {"type":"status","state":"idle|running|error","message":"..."}       running = đang đọc màn hình
  {"type":"b_image","id":"abc","w":..,"h":..,"blocks":[{"box":[x0,y0,x1,y1],"en":"..","vi":"..","score":..,"lines":[..]}],"ms":{..}}
  {"type":"b_image_error","id":"abc","message":"..."}
  {"type":"b_screen","seq":3,"w":..,"h":..,"blocks":[..],"ms":{..}}   chỉ gửi khi chữ trên màn hình đổi
  {"type":"b_stats","frames":..,"ocr_runs":..,"emits":..}
"""
from __future__ import annotations
import json, sys, threading, traceback

_OUT = sys.stdout
_out_lock = threading.Lock()


def emit(obj: dict) -> None:
    with _out_lock:
        _OUT.write(json.dumps(obj, ensure_ascii=False) + "\n")
        _OUT.flush()


def log(*a) -> None:
    print("[engine-b]", *a, file=sys.stderr, flush=True)


from engine.config import Cfg
from engine.glossary import Glossary
from engine.pipeline import ScreenSession, FrameResult
from engine import capture
from main import build


def region_arg(cfg: Cfg, v):
    if isinstance(v, (list, tuple)) and len(v) == 4:
        r = tuple(min(1.0, max(0.0, float(x))) for x in v)
        if r[2] - r[0] < 0.02 or r[3] - r[1] < 0.02:
            raise ValueError("vùng đọc quá nhỏ")
        return r
    return cfg.screen.regions.get(v or "full", cfg.screen.regions["full"])


class Screen:
    def __init__(self, cfg: Cfg, pipe):
        self.cfg, self.pipe = cfg, pipe
        self.sess: ScreenSession | None = None
        self.grab: capture.ScreenGrabber | None = None

    @property
    def running(self) -> bool:
        return self.sess is not None and self.sess.running

    def start(self, monitor: int, region, fps: float) -> None:
        self.stop()
        self.pipe.mt.clear()
        self.grab = capture.ScreenGrabber(monitor)

        def on_result(r: FrameResult, seq: int) -> None:
            emit({"type": "b_screen", "seq": seq, **r.to_dict()})

        def on_stats(s: dict) -> None:
            if "error" in s:
                log("lỗi khung:", s["error"])
            else:
                emit({"type": "b_stats", **s})

        self.sess = ScreenSession(self.cfg, self.pipe, self.grab, on_result, region, fps, on_stats)
        self.sess.start()
        emit({"type": "status", "state": "running", "message": f"đang đọc màn hình {monitor}"})

    def stop(self) -> None:
        if self.sess:
            self.sess.stop()
            self.sess = None
            emit({"type": "b_screen", "seq": -1, "w": 0, "h": 0, "blocks": [], "ms": {}})   # xoá phụ đề đang hiện
            emit({"type": "status", "state": "idle", "message": "sẵn sàng"})
        self.grab = None


def do_image(cfg: Cfg, pipe, c: dict) -> None:
    jid = c.get("id")
    try:
        img = capture.read_image(c["path"])
        r = pipe.process(img, region_arg(cfg, c.get("region")))
        emit({"type": "b_image", "id": jid, **r.to_dict()})
    except Exception as e:
        log(traceback.format_exc())
        emit({"type": "b_image_error", "id": jid, "message": f"{type(e).__name__}: {e}"})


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
    preload("numpy", "PIL.Image", "mss", "av", "cv2", "rapidocr_onnxruntime", "ctranslate2")
    sys.stdout = sys.stderr                  # print() lạc đi vào stderr, không làm hỏng giao thức JSON
    cfg = Cfg()
    from engine.modelcheck import require, marian_files
    from engine.config import MODELS, REC_MODELS, find_mt_dir
    rec, keys = (cfg.ocr.rec_model, cfg.ocr.rec_keys) if cfg.ocr.rec_model else REC_MODELS[cfg.ocr.rec]
    need = [("OCR nhận dạng chữ", p) for p in (rec, keys) if p is not None]
    try:
        need += marian_files(find_mt_dir(cfg.mt))
    except Exception:
        need += marian_files(cfg.mt.ct2_dir)
    require(need, emit, MODELS)
    log("nạp model OCR + dịch...")
    glossary = Glossary()
    pipe = build(cfg, glossary=glossary)
    screen = Screen(cfg, pipe)
    try:
        monitors = capture.list_monitors()
    except Exception as e:
        log("không liệt kê được màn hình:", e)
        monitors = []
    emit({"type": "ready", "capabilities": {"monitors": monitors,
                                             "regions": {k: list(v) for k, v in cfg.screen.regions.items()}}})
    emit({"type": "status", "state": "idle", "message": "sẵn sàng"})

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
            if cmd == "image":
                # chạy ở luồng riêng: đọc lệnh tiếp (vd. screen_stop) trong lúc OCR; pipeline tự khoá, một ảnh một lúc
                threading.Thread(target=do_image, args=(cfg, pipe, c), daemon=True).start()
            elif cmd == "screen_start":
                screen.start(int(c.get("monitor", cfg.screen.monitor)), region_arg(cfg, c.get("region", "subtitle")),
                             float(c.get("fps", cfg.screen.fps)))
            elif cmd == "screen_stop":
                screen.stop()
            elif cmd == "glossary":
                glossary.set_entries(c.get("entries", []))
                pipe.mt.clear()                  # thuật ngữ đổi thì bản dịch cũ trong bộ nhớ không còn đúng
                log(f"glossary: {len(c.get('entries', []))} mục")
            elif cmd == "shutdown":
                break
        except Exception as e:
            log(traceback.format_exc())
            emit({"type": "status", "state": "error" if not screen.running else "running",
                  "message": f"{type(e).__name__}: {e}"})
    screen.stop()


if __name__ == "__main__":
    main()
