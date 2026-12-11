"""Dữ liệu văn bản cho bộ mô phỏng: câu tiếng Anh từ bài nói TED (IWSLT15 en-vi, tập tst2013) đã làm sạch.

IWSLT lưu văn bản đã tách từ ("it 's", "do n't", "hello , world .", "&quot;"), nên cần ghép lại cho giống câu người đọc.
Tập tst2013 KHÔNG nằm trong dữ liệu train của bước 7 (finetune dùng tập train), nên đo trên đây là công bằng cho cả model gốc lẫn model finetune.
"""
from __future__ import annotations
import html
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

_RULES = [
    (re.compile(r"\s+([,.;:!?%)\]])"), r"\1"),
    (re.compile(r"([(\[$])\s+"), r"\1"),
    (re.compile(r"\s+(n't|'s|'re|'ve|'ll|'m|'d)\b"), r"\1"),
    (re.compile(r"\s+'(\s|$)"), r"'\1"),
    (re.compile(r"\s{2,}"), " "),
]


def clean_iwslt(s: str) -> str:
    """&quot; → ", tách từ → câu thường: "I do n't know , but it 's good ." → "I don't know, but it's good."."""
    s = html.unescape(html.unescape(s)).replace("`` ", '"').replace(" ''", '"')
    for pat, rep in _RULES:
        s = pat.sub(rep, s)
    return s.strip()


def partial_words(sentence: str) -> list[str]:
    """Từ chữ thường không dấu câu (giữ dấu nháy trong từ như "it's"). Không còn dùng trong bộ mô phỏng: partial thật của Pipeline A
    có chữ hoa và dấu câu (do model dấu câu), nên bộ mô phỏng dùng thẳng sentence.split()."""
    return re.sub(r"[^\w'\- ]", " ", sentence.lower()).split()


def load_pairs(n: int = 400, min_words: int = 8, max_words: int = 35, name: str = "tst2013") -> list[tuple[str, str]]:
    """n câu đầu tiên (theo thứ tự file) có độ dài trong khoảng, kèm bản dịch tham chiếu. Xác định, lần nào cũng như nhau."""
    en = (DATA / f"{name}.en").read_text(encoding="utf-8").splitlines()
    vi = (DATA / f"{name}.vi").read_text(encoding="utf-8").splitlines()
    out = []
    for e, v in zip(en, vi):
        if min_words <= len(e.split()) <= max_words:
            out.append((e, v))
            if len(out) == n:
                break
    return out
