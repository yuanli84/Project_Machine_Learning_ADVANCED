"""Khâu 6. Policy dịch / đợi: wait-k (Ma và cộng sự, 2019), dùng ở thời điểm suy luận với model dịch cả câu.

Bài toán của dịch song song với lời nói: dịch quá sớm thì thiếu ngữ cảnh (tiếng Anh đảo trật tự so với tiếng Việt:
"the red car" = "chiếc xe đỏ"), dịch quá muộn thì phụ đề trễ. Wait-k là chính sách đơn giản nhất:

    đợi k từ nguồn → từ đó mỗi khi có thêm từ nguồn thì được phép hiện thêm từ đích,
    tức là bản dịch luôn đi SAU người nói k từ.

Ở đây model Marian là model dịch cả câu (không được train kiểu wait-k), nên làm như sau (test-time wait-k):
  1. Có n từ nguồn "đã ổn định" (bỏ `hold_last` từ cuối — Zipformer hay sửa từ cuối khi nghe thêm).
  2. Nếu n ≥ k và từ lần dịch trước đã có thêm ≥ `step` từ → dịch lại cả prefix n từ.
  3. Chỉ giữ (n − k + 1) × vi_per_en âm tiết đầu của bản dịch: phần sau là model "đoán" đoạn người nói chưa nói, dễ sai.
k nhỏ → nhanh, sai nhiều; k lớn → chậm, đúng hơn. Đổi trong tab Cài đặt để cảm nhận.
"""
from __future__ import annotations
import math

from .config import PolicyCfg


class WaitK:
    def __init__(self, cfg: PolicyCfg):
        self.cfg = cfg
        self.last_n = 0

    def reset(self) -> None:
        self.last_n = 0

    def visible(self, words: list[str]) -> list[str]:
        h = self.cfg.hold_last
        return words[:-h] if h and len(words) > h else (words if not h else [])

    def should_translate(self, n: int) -> bool:
        if n < self.cfg.k:
            return False
        if self.last_n == 0 or n - self.last_n >= self.cfg.step:
            self.last_n = n
            return True
        return False

    def budget(self, n: int) -> int:
        """Số âm tiết tiếng Việt được hiện khi đã nghe n từ tiếng Anh."""
        return max(0, math.ceil((n - self.cfg.k + 1) * self.cfg.vi_per_en))
