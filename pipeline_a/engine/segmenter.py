"""Tách câu trong luồng nói liên tục.

Trước đây Pipeline A chỉ ngắt câu khi VAD thấy im lặng. Người nói không dừng thì câu dài mãi tới
max_words rồi bị cắt cứng giữa câu, Marian nhận mảnh vụn nên dịch kém. Giờ ngắt theo nhiều tín hiệu:

1. Dấu kết câu (. ? !) do model đặt dấu câu sinh ra, khi đã nghe thêm `right_ctx` từ sau nó
   (dấu câu ở từ cuối cùng của partial chưa đáng tin, vì model chưa thấy ngữ cảnh bên phải).
2. Khoảng lặng: do VAD lo (VadCfg.min_silence_ms) → Engine gọi split_all() cho phần còn lại.
3. Câu quá dài (> max_words): cắt mềm ở dấu phẩy / chấm phẩy, không có thì trước từ nối
   ("and", "but", "so", "because"...), cuối cùng mới cắt cứng.

Hàm thuần (không trạng thái) để dễ kiểm thử.
"""
from __future__ import annotations
from .config import SegCfg

_END = (".", "?", "!")
_SOFT = (",", ";", ":")
_ABBREV = {"mr", "mrs", "ms", "dr", "prof", "st", "vs", "etc", "jr", "sr", "e.g", "i.e", "u.s", "a.m", "p.m"}
# Từ nối thường mở đầu một mệnh đề mới: cắt ngay trước chúng ít hại nghĩa nhất.
_CONJ = {"and", "but", "so", "because", "or", "then", "which", "where", "when", "while", "although",
         "though", "however", "if", "unless", "until", "since", "whereas"}


def is_end(word: str) -> bool:
    w = word.rstrip("\"')]}”’")
    if not w.endswith(_END):
        return False
    base = w.rstrip(".?!").lower()
    return not (w.endswith(".") and (base in _ABBREV or (len(base) == 1 and base.isalpha())))


def _bare(word: str) -> str:
    return word.strip(".,;:?!\"'()").lower()


def find_cut(pw: list[str], cfg: SegCfg, final: bool = False) -> tuple[int, str] | None:
    """pw: các từ (đã có dấu câu) của câu đang mở. Trả về (số từ cần chốt, lý do) hoặc None.

    final=True: người nói đã dừng (VAD), không cần ngữ cảnh bên phải.
    """
    n = len(pw)
    right = 0 if final else cfg.right_ctx
    for i in range(cfg.min_words - 1, n - right):
        if is_end(pw[i]):
            if final and n - (i + 1) < cfg.min_words and i + 1 < n:
                break                      # phần còn lại quá ngắn: để chung một câu
            return i + 1, "punct"
    if n < cfg.max_words:
        return None
    hi = min(n - right, cfg.max_words)    # chỉ xét vùng đã ổn định
    for i in range(hi - 1, cfg.min_split - 2, -1):
        if pw[i].endswith(_SOFT):
            return i + 1, "comma"
    for j in range(hi - 1, cfg.min_split - 1, -1):
        if _bare(pw[j]) in _CONJ:
            return j, "conj"
    return max(cfg.min_split, hi), "hard"


def split_all(pw: list[str], cfg: SegCfg) -> list[tuple[int, str]]:
    """Chia toàn bộ phần còn lại khi luồng kết thúc. Trả về độ dài từng câu (tổng = len(pw))."""
    out: list[tuple[int, str]] = []
    rest = pw
    while rest:
        c = find_cut(rest, cfg, final=True)
        if c is None or c[0] >= len(rest):
            out.append((len(rest), "pause"))
            break
        out.append(c)
        rest = rest[c[0]:]
    return out
