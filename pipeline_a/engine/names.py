"""Tự động giữ nguyên tên riêng khi dịch bằng Marian (BAO_CAO_THUC_NGHIEM.md mục 7.3).

Marian hay "dịch" cả tên riêng ("Citizens Connect" → "Công dân Kết nối", "Bjorn Sundin" → "dung mạo"). Cụm từ viết hoa giữa
câu được cho qua cơ chế giữ chỗ của Glossary, trừ những từ mà người dịch thường dịch ra tiếng Việt (America → Mỹ, Friday →
thứ Sáu): danh sách này thống kê từ IWSLT train, lưu ở name_translate.json. Trên IWSLT dev: lỗi tên riêng 3,09 → 1,29% câu,
BLEU / COMET không đổi, không chậm hơn.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

_WORD = re.compile(r"[A-Za-z][A-Za-z0-9'’-]*")
_STOP = {"I", "The", "A", "An", "And", "But", "So", "Now", "This", "That", "It", "We", "You", "They", "He", "She", "In",
         "On", "At", "If", "What", "When", "How", "Why", "There", "My", "Our", "Your", "Of", "To", "For", "OK", "Okay",
         "Yes", "No", "Well", "Oh", "Mr", "Mrs", "Dr", "Thank", "Thanks"}
_RATES: dict[str, float] = json.loads((Path(__file__).with_name("name_translate.json")).read_text(encoding="utf-8"))["rates"]


def cap_spans(text: str) -> list[str]:
    """Cụm từ viết hoa liên tiếp không đứng đầu câu (bỏ từ ngay sau . ! ? : " “ ()."""
    spans, cur, prev_end = [], [], 0
    for m in _WORD.finditer(text):
        w, before = m.group(), text[prev_end:m.start()]
        start = m.start() == 0 or re.search(r'[.!?:"“(]\s*$', text[:m.start()]) is not None
        if w[0].isupper() and not start and w not in _STOP:
            if cur and before.strip() == "":
                cur.append(w)
            else:
                if cur:
                    spans.append(" ".join(cur))
                cur = [w]
        else:
            if cur:
                spans.append(" ".join(cur))
            cur = []
        prev_end = m.end()
    if cur:
        spans.append(" ".join(cur))
    return spans


def names_to_keep(text: str, min_keep: float = 0.5) -> list[str]:
    """Tên riêng nên giữ nguyên: trung bình tỉ lệ giữ của các từ trong cụm ≥ min_keep (từ không có trong danh sách = 1)."""
    out = []
    for sp in cap_spans(text):
        rates = [_RATES.get(w, 1.0) for w in sp.split()]
        if sum(rates) / len(rates) >= min_keep:
            out.append(sp)
    return out
