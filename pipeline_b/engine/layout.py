"""Gom các dòng OCR thành đoạn, để dịch cả câu chứ không dịch từng mảnh dòng.

Hai bước:
  1. Ghép các mảnh nằm trên cùng một dòng (det hay cắt một dòng thành nhiều hộp khi có khoảng trắng rộng).
  2. Ghép các dòng liền nhau thành đoạn: khoảng cách dọc nhỏ, cỡ chữ gần bằng nhau, chồng nhau theo chiều ngang.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from .config import LayoutCfg
from .ocr import TextLine


@dataclass
class Block:
    lines: list[TextLine] = field(default_factory=list)

    @property
    def box(self) -> tuple[float, float, float, float]:
        return (min(l.x0 for l in self.lines), min(l.y0 for l in self.lines),
                max(l.x1 for l in self.lines), max(l.y1 for l in self.lines))

    @property
    def text(self) -> str:
        return join_lines([l.text for l in self.lines])

    @property
    def score(self) -> float:
        n = sum(len(l.text) for l in self.lines) or 1
        return sum(l.score * len(l.text) for l in self.lines) / n

    @property
    def line_h(self) -> float:
        return sum(l.h for l in self.lines) / len(self.lines)


def join_lines(lines: list[str]) -> str:
    """Nối các dòng của một đoạn; từ bị ngắt bằng gạch nối cuối dòng ("transla-" + "tion") được nối liền."""
    out = ""
    for t in lines:
        t = t.strip()
        if not t:
            continue
        if out.endswith("-") and len(out) > 1 and out[-2].isalpha() and t[:1].islower():
            out = out[:-1] + t
        else:
            out = (out + " " + t) if out else t
    return out


def _v_overlap(a: TextLine, b: TextLine) -> float:
    return max(0.0, min(a.y1, b.y1) - max(a.y0, b.y0)) / max(1e-6, min(a.h, b.h))


def merge_same_line(lines: list[TextLine], cfg: LayoutCfg) -> list[TextLine]:
    lines = sorted(lines, key=lambda l: (l.y0 + l.y1) / 2)
    rows: list[list[TextLine]] = []
    for l in lines:
        for row in rows:
            if _v_overlap(row[0], l) >= cfg.same_line_overlap:
                row.append(l)
                break
        else:
            rows.append([l])
    out: list[TextLine] = []
    for row in rows:
        row.sort(key=lambda r: r.x0)
        cur = row[0]
        for nxt in row[1:]:
            h = max(cur.h, nxt.h)
            if nxt.x0 - cur.x1 < cfg.same_line_gap * h:
                n = len(cur.text) + len(nxt.text) or 1
                cur = TextLine(min(cur.x0, nxt.x0), min(cur.y0, nxt.y0), max(cur.x1, nxt.x1), max(cur.y1, nxt.y1),
                               cur.text + " " + nxt.text, (cur.score * len(cur.text) + nxt.score * len(nxt.text)) / n)
            else:
                out.append(cur)
                cur = nxt
        out.append(cur)
    return out


def group(lines: list[TextLine], cfg: LayoutCfg) -> list[Block]:
    """Dòng OCR → các đoạn, xếp theo thứ tự đọc (trên xuống, trái sang)."""
    rows = sorted(merge_same_line(lines, cfg), key=lambda l: (l.y0, l.x0))
    blocks: list[Block] = []
    for l in rows:
        best = None
        for b in blocks:
            last = b.lines[-1]
            gap = l.y0 - last.y1
            hr = max(l.h, last.h) / max(1e-6, min(l.h, last.h))
            h_overlap = min(l.x1, last.x1) - max(l.x0, last.x0)
            narrow = max(1e-6, min(l.x1 - l.x0, last.x1 - last.x0))
            if (-0.5 * last.h <= gap < cfg.para_gap * last.h and hr <= cfg.para_height_ratio
                    and h_overlap > 0 and h_overlap >= cfg.para_min_overlap * narrow):
                if best is None or gap < best[0]:
                    best = (gap, b)
        if best:
            best[1].lines.append(l)
        else:
            blocks.append(Block([l]))
    blocks = [b for b in blocks if len(re.sub(r"[^A-Za-z]", "", b.text)) >= cfg.min_chars]
    blocks.sort(key=lambda b: (round(b.box[1] / max(1.0, b.line_h)), b.box[0]))
    return blocks


_SENT = re.compile(r"(?<=[.!?…])\s+(?=[\"'(\[]?[A-Z0-9])")


def split_sentences(text: str, max_words: int) -> list[str]:
    """Đoạn dài: tách theo dấu kết câu để model dịch không bị cắt cụt (Marian dịch kém câu quá dài)."""
    if len(text.split()) <= max_words:
        return [text]
    return [s for s in _SENT.split(text) if s.strip()]


def normalize_case(text: str) -> str:
    """Phụ đề / biển hiệu VIẾT HOA TOÀN BỘ: đổi về chữ thường kiểu câu, vì Marian dịch chữ hoa toàn bộ rất kém
    (hay giữ nguyên hoặc dịch từng chữ). Giữ nguyên từ viết tắt ngắn (AI, USA, NASA)."""
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 6 or sum(c.isupper() for c in letters) / len(letters) < 0.8:
        return text
    words = []
    for w in text.split():
        core = re.sub(r"[^A-Za-z]", "", w)
        words.append(w if 2 <= len(core) <= 4 and core.isupper() and core in _ACRONYMS else w.lower())
    s = " ".join(words)
    s = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), s)
    return re.sub(r"\bi\b", "I", s)


_ACRONYMS = {"AI", "USA", "UK", "EU", "UN", "NASA", "FBI", "CIA", "CEO", "TV", "PC", "OK", "DNA", "GPS", "USB",
             "API", "CPU", "GPU", "PDF", "URL", "VIP", "BBC", "CNN", "NBA", "FIFA"}
# không đưa vào: IT, WHO, US, ID... vì trùng với từ thường ("it", "who", "us", "id") hay gặp hơn nhiều trong câu viết hoa


_WORD2 = re.compile(r"[A-Za-z]{2,}")


def english_like(text: str) -> bool:
    """Dòng OCR có đáng dịch không: có ít nhất một từ tiếng Anh 2 chữ cái và không mang nhiều chữ cái có dấu."""
    if not _WORD2.search(text):
        return False
    letters = [c for c in text if c.isalpha()]
    accented = sum(1 for c in letters if ord(c) > 127)
    return not (accented >= 2 and accented >= 0.03 * len(letters))
