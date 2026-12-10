"""Chạy Pipeline B (dịch chữ trong hình ảnh) ở chế độ dòng lệnh.

  python main.py --image anh.png [--out anh.vi.png]          # một ảnh: in từng đoạn EN → VI, vẽ bản dịch lên ảnh
  python main.py --video phim.mp4 --region subtitle --srt out.srt   # phụ đề cứng trong video → file .srt (song ngữ)
  python main.py --screen [--monitor 1] [--region subtitle]  # đọc màn hình liên tục (Ctrl+C để dừng)
  python main.py --camera 0                                   # camera
"""
from __future__ import annotations
import argparse
import sys
import time
from pathlib import Path

from engine.config import Cfg
from engine.ocr import Ocr
from engine.translate import Translator, CachedTranslator
from engine.pipeline import ImagePipeline, ScreenSession, FrameResult
from engine import capture


def build(cfg: Cfg, translate: bool = True, glossary=None) -> ImagePipeline:
    import numpy as np
    ocr = Ocr(cfg.ocr)
    ocr(np.full((64, 256, 3), 255, np.uint8))     # khởi động onnxruntime, để lần đọc đầu không chậm
    mt = CachedTranslator(Translator(cfg.mt), cfg.mt) if translate else None
    if mt:
        mt.mt.translate("warm up")
    return ImagePipeline(cfg, ocr, mt, glossary)


def region_of(cfg: Cfg, name: str, box: str | None):
    if box:
        v = tuple(float(x) for x in box.split(","))
        assert len(v) == 4, "--box x0,y0,x1,y1 (tỉ lệ 0..1)"
        return v
    return cfg.screen.regions[name]


def show(r: FrameResult, prefix: str = "") -> None:
    for b in r.blocks:
        print(f"{prefix}EN: {b.en}\n{prefix}VI: {b.vi}\n")
    print(f"{prefix}[{len(r.blocks)} đoạn | OCR {r.ms['ocr']:.0f} ms, dịch {r.ms['mt']:.0f} ms, tổng {r.ms['total']:.0f} ms]")


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--image")
    g.add_argument("--video")
    g.add_argument("--screen", action="store_true")
    g.add_argument("--camera", type=int)
    ap.add_argument("--region", default=None, choices=["full", "subtitle"],
                    help="vùng đọc (mặc định: full cho ảnh/camera, subtitle cho video/màn hình)")
    ap.add_argument("--box", help="vùng tự chọn x0,y0,x1,y1 theo tỉ lệ 0..1, ví dụ 0,0.7,1,1")
    ap.add_argument("--out", help="ảnh: lưu ảnh đã vẽ bản dịch")
    ap.add_argument("--srt", help="video: ghi phụ đề song ngữ ra file .srt")
    ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--monitor", type=int, default=1)
    a = ap.parse_args()

    cfg = Cfg()
    t = time.perf_counter()
    pipe = build(cfg)
    print(f"[init] nạp model {time.perf_counter() - t:.1f} s")

    if a.image:
        img = capture.read_image(a.image)
        r = pipe.process(img, region_of(cfg, a.region or "full", a.box))
        show(r)
        if a.out:
            from PIL import Image
            from engine.render import render
            Image.fromarray(render(img, [b.to_dict() for b in r.blocks])[:, :, ::-1]).save(a.out)
            print("đã lưu", a.out)
        return

    if a.video:
        region = region_of(cfg, a.region or "subtitle", a.box)
        cues: list[list] = []                      # [bắt đầu, kết thúc, en, vi]
        last = None
        for ts, fr in capture.video_frames(a.video, a.fps):
            r = pipe.process(fr, region)
            en = " ".join(b.en for b in r.blocks)
            vi = " ".join(b.vi for b in r.blocks)
            key = en.lower()
            if last is not None and key == last and cues:
                cues[-1][1] = ts + 1.0 / a.fps
                continue
            last = key
            if en:
                cues.append([ts, ts + 1.0 / a.fps, en, vi])
                print(f"[{ts:7.2f}s] {en}\n           {vi}")
        if a.srt:
            with open(a.srt, "w", encoding="utf-8") as f:
                for i, (s, e, en, vi) in enumerate(cues, 1):
                    f.write(f"{i}\n{srt_time(s)} --> {srt_time(e)}\n{en}\n{vi}\n\n")
            print("đã ghi", a.srt, f"({len(cues)} câu)")
        st = pipe.mt
        print(f"[bộ nhớ bản dịch] dùng lại {st.hits}, dịch mới {st.misses}")
        return

    region = region_of(cfg, a.region or ("subtitle" if a.screen else "full"), a.box)
    if a.screen:
        grab = capture.ScreenGrabber(a.monitor)
        frames = iter(grab, None)
    else:
        frames = capture.camera_frames(a.camera)

    def on_result(r: FrameResult, seq: int) -> None:
        print(f"--- #{seq}")
        show(r)

    sess = ScreenSession(cfg, pipe, lambda: next(frames), on_result, region, a.fps)
    print("Đang đọc... Ctrl+C để dừng")
    try:
        period = 1.0 / a.fps
        while True:
            t = time.perf_counter()
            sess.step(next(frames))
            time.sleep(max(0.0, period - (time.perf_counter() - t)))
    except (KeyboardInterrupt, StopIteration):
        pass
    print(sess.stats)


if __name__ == "__main__":
    main()
