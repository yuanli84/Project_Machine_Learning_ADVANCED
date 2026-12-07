"""Cổng thay đổi khung hình: chỉ chạy OCR khi vùng đọc thật sự đổi, để màn hình đứng yên không tốn CPU."""
from __future__ import annotations
import numpy as np
from .config import GateCfg


def small_gray(bgr: np.ndarray, width: int) -> np.ndarray:
    h, w = bgr.shape[:2]
    step = max(1, w // width)
    g = bgr[::step, ::step, :3].astype(np.float32)
    return 0.114 * g[..., 0] + 0.587 * g[..., 1] + 0.299 * g[..., 2]


class FrameGate:
    def __init__(self, cfg: GateCfg):
        self.cfg = cfg
        self._last: np.ndarray | None = None
        self._skipped = 0

    def reset(self) -> None:
        self._last, self._skipped = None, 0

    def diff(self, bgr: np.ndarray) -> float:
        g = small_gray(bgr, self.cfg.width)
        if self._last is None or self._last.shape != g.shape:
            return float("inf")
        return float(np.abs(g - self._last).mean())

    def should_run(self, bgr: np.ndarray) -> bool:
        """True nếu nên OCR khung này (và ghi nhớ nó làm mốc so sánh)."""
        d = self.diff(bgr)
        if d >= self.cfg.threshold or self._skipped + 1 >= self.cfg.force_every:
            self._last = small_gray(bgr, self.cfg.width)
            self._skipped = 0
            return True
        self._skipped += 1
        return False
