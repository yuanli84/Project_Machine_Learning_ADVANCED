"""Đo thời gian từng khâu (ms): giữ 300 lần đo gần nhất mỗi khâu, báo n / p50 / p95 / max."""
from __future__ import annotations
import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager

import numpy as np


class Metrics:
    def __init__(self, keep: int = 300):
        self._d: dict[str, deque] = defaultdict(lambda: deque(maxlen=keep))
        self._n: dict[str, int] = defaultdict(int)
        self._lock = threading.Lock()

    def add(self, stage: str, ms: float) -> None:
        with self._lock:
            self._d[stage].append(ms)
            self._n[stage] += 1

    @contextmanager
    def time(self, stage: str):
        t = time.perf_counter()
        try:
            yield
        finally:
            self.add(stage, (time.perf_counter() - t) * 1000)

    def snapshot(self) -> dict:
        with self._lock:
            out = {}
            for k, v in self._d.items():
                a = np.fromiter(v, float)
                out[k] = {"n": self._n[k], "p50": round(float(np.percentile(a, 50)), 1),
                          "p95": round(float(np.percentile(a, 95)), 1), "max": round(float(a.max()), 1)}
            return out

    def clear(self) -> None:
        with self._lock:
            self._d.clear()
            self._n.clear()
