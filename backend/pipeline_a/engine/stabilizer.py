"""Khâu 8. Stabilizer: chống phụ đề "nhảy".

Mỗi lần có thêm từ nguồn, model dịch lại cả prefix → bản dịch có thể đổi từ đầu ("Hôm nay tôi..." → "Ngày nay tôi...").
Người đọc rất khó chịu nếu chữ đã đọc bị thay. Stabilizer dùng "local agreement" (Liu và cộng sự, 2020; Polák 2022):

  - nhớ `agree` bản dịch gần nhất,
  - phần đầu chung (longest common prefix, theo từ) của cả `agree` bản = phần ỔN ĐỊNH → khoá lại, hiện chữ đậm,
  - phần ổn định CHỈ ĐƯỢC DÀI THÊM, không bao giờ bị sửa hay rút ngắn (giữ prefix),
  - phần còn lại của bản mới nhất = "đuôi" tạm, hiện mờ, có thể đổi ở lần sau.

agree = 1: tin ngay bản mới nhất (nhanh, hay sai); agree = 3: phải 3 lần giống nhau (chắc, chậm hơn).
Đến khi câu được chốt thì bản chốt (beam 4) thay toàn bộ dòng — lúc đó mới được phép sửa cả phần đã khoá.
"""
from __future__ import annotations
from collections import deque


def common_prefix(seqs: list[list[str]]) -> list[str]:
    if not seqs:
        return []
    out = []
    for parts in zip(*seqs):
        if all(p == parts[0] for p in parts):
            out.append(parts[0])
        else:
            break
    return out


class Stabilizer:
    def __init__(self, agree: int):
        self.agree = max(1, agree)
        self.hist: deque[list[str]] = deque(maxlen=self.agree)
        self.stable: list[str] = []

    def update(self, candidate: list[str]) -> tuple[str, str]:
        self.hist.append(candidate)
        if len(self.hist) >= self.agree:
            p = common_prefix(list(self.hist))
            if len(p) > len(self.stable) and p[:len(self.stable)] == self.stable:
                self.stable = p
        tail = candidate[len(self.stable):] if len(candidate) > len(self.stable) else []
        return " ".join(self.stable), " ".join(tail)
