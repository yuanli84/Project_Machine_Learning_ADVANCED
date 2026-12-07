"""Đo độ trễ từng khâu. Dùng thời gian đơn điệu (time.perf_counter)."""
from __future__ import annotations
import json, time, statistics
from collections import defaultdict
from pathlib import Path


def now() -> float:
    return time.perf_counter()


class Metrics:
    def __init__(self, log_path: Path | None = None):
        self.samples: dict[str, list[float]] = defaultdict(list)
        self._fh = open(log_path, "a", encoding="utf-8") if log_path else None

    def add(self, stage: str, seconds: float, **extra) -> None:
        self.samples[stage].append(seconds)
        if self._fh:
            self._fh.write(json.dumps({"stage": stage, "ms": round(seconds * 1000, 1), **extra},
                                      ensure_ascii=False) + "\n")
            self._fh.flush()

    def report(self) -> str:
        rows = ["stage                n     p50(ms)  p95(ms)  max(ms)"]
        for stage, xs in sorted(self.samples.items()):
            ms = sorted(x * 1000 for x in xs)
            p50 = statistics.median(ms)
            p95 = ms[min(len(ms) - 1, int(len(ms) * 0.95))]
            rows.append(f"{stage:<20} {len(ms):<5} {p50:>7.0f} {p95:>8.0f} {ms[-1]:>8.0f}")
        return "\n".join(rows)
