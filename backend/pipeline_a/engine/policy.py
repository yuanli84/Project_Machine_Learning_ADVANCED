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

# Từ chức năng: đứng cuối phần đã nghe thì câu CHƯA ĐỦ NGHĨA, từ sắp tới mới là từ quyết định cách dịch.
# Tiếng Anh đảo trật tự so với tiếng Việt ("the red car" = "chiếc xe đỏ"), nên dịch ngay khi mới nghe "the red" là đoán mò.
# Chỉ gồm lớp từ đóng (mạo từ, giới từ, liên từ, trợ động từ, từ chỉ mức độ) để không giữ nhầm từ nội dung.
FUNCTION_WORDS = frozenset("""
    a an the this that these those my your his her its our their some any each every no another
    of to in on at for with from by about as into over under between through during before after than like
    and or but so because if when while although though that which who whom whose where whether
    is are was were be been being am will would can could should may might must shall have has had do does did
    very more most too quite really just also not
""".split())
_BOUNDARY = ",.;:!?"          # từ đã có dấu câu ở cuối là ranh giới cụm: không coi là đang dở


class WaitK:
    def __init__(self, cfg: PolicyCfg):
        self.cfg = cfg
        self.last_n = 0

    def reset(self) -> None:
        self.last_n = 0

    def visible(self, words: list[str]) -> list[str]:
        h = self.cfg.hold_last
        vis = words[:-h] if h and len(words) > h else (words if not h else [])
        if self.cfg.hold_function_words:
            vis = trim_function_words(vis, self.cfg.max_function_hold)
        return vis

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


def trim_function_words(words: list[str], max_trim: int) -> list[str]:
    """Bỏ tối đa `max_trim` từ chức năng ở cuối (không đụng từ có dấu câu đi kèm). Từ chức năng nằm giữa câu thì giữ nguyên."""
    end = len(words)
    while end > 0 and len(words) - end < max_trim:
        w = words[end - 1]
        if w[-1] in _BOUNDARY or w.lower().strip("'\"") not in FUNCTION_WORDS:
            break
        end -= 1
    return words[:end]
