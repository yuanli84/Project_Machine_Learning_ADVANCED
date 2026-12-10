"""Nguồn ảnh: file ảnh, màn hình (mss), khung hình từ file video (PyAV), camera (OpenCV). Mọi ảnh trả về là BGR uint8."""
from __future__ import annotations
from pathlib import Path
from typing import Iterator
import numpy as np


def read_image(path: str | Path) -> np.ndarray:
    from PIL import Image
    img = Image.open(path).convert("RGB")
    return np.ascontiguousarray(np.asarray(img)[:, :, ::-1])


def decode_image(data: bytes) -> np.ndarray:
    import io
    from PIL import Image
    img = Image.open(io.BytesIO(data)).convert("RGB")
    return np.ascontiguousarray(np.asarray(img)[:, :, ::-1])


def list_monitors() -> list[dict]:
    """Danh sách màn hình theo mss (index 1 = màn hình chính)."""
    import mss
    with mss.mss() as s:
        return [{"index": i, "left": m["left"], "top": m["top"], "width": m["width"], "height": m["height"]}
                for i, m in enumerate(s.monitors) if i > 0]


class ScreenGrabber:
    """Chụp một màn hình. mss không an toàn giữa các luồng, nên tạo trong luồng dùng nó (lần gọi đầu)."""

    def __init__(self, monitor: int = 1):
        self.monitor = monitor
        self._sct = None

    def __call__(self) -> np.ndarray:
        import mss
        if self._sct is None:
            self._sct = mss.mss()
        mons = self._sct.monitors
        mon = mons[self.monitor] if 0 < self.monitor < len(mons) else mons[1]
        shot = self._sct.grab(mon)
        return np.ascontiguousarray(np.asarray(shot)[:, :, :3])     # BGRA → BGR

    def close(self) -> None:
        """Phải gọi từ chính luồng đã chụp (mss/GDI gắn với luồng). ScreenSession tự gọi khi luồng đọc kết thúc."""
        if self._sct is not None:
            try:
                self._sct.close()
            except Exception:
                pass
            self._sct = None


def video_frames(path: str | Path, fps: float = 2.0) -> Iterator[tuple[float, np.ndarray]]:
    """Lấy mẫu khung hình từ file video, `fps` khung mỗi giây. Trả về (thời điểm giây, ảnh BGR)."""
    import av
    with av.open(str(path)) as c:
        st = c.streams.video[0]
        st.thread_type = "AUTO"
        next_t = 0.0
        for fr in c.decode(st):
            if fr.time is None or fr.time + 1e-6 < next_t:
                continue
            next_t = fr.time + 1.0 / fps
            yield float(fr.time), fr.to_ndarray(format="bgr24")


def camera_frames(index: int = 0) -> Iterator[np.ndarray]:
    import cv2
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    try:
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            yield fr
    finally:
        cap.release()
