"""Stabilizer: giữ prefix đã ổn định, chỉ cho phần đuôi thay đổi.

Cách làm: bản dịch (theo từ) được coi là ổn định khi phần đầu của nó trùng
nhau qua `agree` lần cập nhật liên tiếp. Phần đã khoá không bị rút lại trừ khi
một bản dịch mới mâu thuẫn hẳn với nó (khi đó rút về phần chung).
Khi hết câu, `finalize()` thay toàn bộ bằng bản chốt.
"""
from __future__ import annotations
from dataclasses import dataclass
from .config import StabilizerCfg


@dataclass
class View:
    stable: str      # phần đã khoá, hiển thị đậm
    tail: str        # phần còn có thể đổi, hiển thị mờ
    final: bool = False

    @property
    def text(self) -> str:
        return (self.stable + " " + self.tail).strip()


def _common_prefix(a: list[str], b: list[str]) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


class Stabilizer:
    def __init__(self, cfg: StabilizerCfg):
        self.cfg = cfg
        self.reset()

    def reset(self) -> None:
        self._locked: list[str] = []
        self._history: list[list[str]] = []

    @property
    def locked(self) -> str:
        return " ".join(self._locked)

    def update(self, hypothesis: str) -> View:
        hyp = hypothesis.split()
        # Nếu bản mới mâu thuẫn với phần đã khoá thì rút về phần chung.
        keep = _common_prefix(self._locked, hyp)
        if keep < len(self._locked):
            self._locked = self._locked[:keep]
        self._history.append(hyp)
        self._history = self._history[-self.cfg.agree:]
        if len(self._history) == self.cfg.agree:
            agreed = len(self._history[0])
            for h in self._history[1:]:
                agreed = min(agreed, _common_prefix(self._history[0], h))
            if agreed > len(self._locked):
                self._locked = hyp[:agreed]
        return View(" ".join(self._locked), " ".join(hyp[len(self._locked):]))

    def finalize(self, final_text: str) -> View:
        self.reset()
        return View(final_text.strip(), "", final=True)
