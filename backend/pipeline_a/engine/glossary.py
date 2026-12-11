"""Glossary (UC-04): ép cách dịch thuật ngữ / thay từ không mong muốn trong bản dịch.

Mỗi mục là "vế trái → vế phải". Có hai cách áp dụng:

1. Mục tiếng Anh (vế trái không có dấu tiếng Việt, ví dụ "machine learning" → "học máy",
   "Spotify" → "Spotify"): áp dụng TRÊN CÂU TIẾNG ANH, trước khi dịch.
   Marian hay làm mất hoặc dịch bậy tên riêng và thuật ngữ ("Spotify" → "thống kê", "Android" → "tuyến vú",
   "fine-tuning" → "sự khéo léo"), nên sửa trên bản tiếng Việt là không đủ: từ đã mất thì không còn gì để thay.
   Cách làm: tạm đổi thuật ngữ trong câu tiếng Anh thành một tên riêng quen thuộc mà Marian luôn chép nguyên
   (Twitter, Google, Paris...), dịch, rồi đổi tên đó thành vế phải. Nếu bản dịch làm mất chỗ giữ thì thử tên
   khác; thử hết vẫn hỏng thì dùng bản dịch thường. (Giữ chỗ bằng số hay ký hiệu như "[1]", "#1", "ZQX"
   đã thử và Marian làm hỏng thường xuyên.)
   - Hai vế giống nhau nghĩa là "giữ nguyên, không dịch" (tên riêng, thương hiệu).
   - Vế trái viết hoa chữ đầu thì chỉ khớp chữ viết hoa chữ đầu trong câu: "React" là tên riêng
     (Whisper luôn viết hoa), còn "react" là động từ thường và vẫn được dịch.
   - Vế trái viết thường thì khớp không phân biệt hoa thường.

2. Mục tiếng Việt (vế trái có dấu, ví dụ "đèn vàng" → "đèn natri", "trí thông minh nhân tạo" → "trí tuệ nhân tạo"):
   áp dụng trên bản dịch tiếng Việt, không phân biệt hoa thường, theo ranh giới từ, mục dài được thay trước.
"""
from __future__ import annotations
import re
import threading
from typing import Callable

# Xếp theo độ tin cậy đo trên Marian opus-mt-en-vi (số câu mẫu mà Marian chép nguyên tên đó, trên 14 câu):
# Twitter 14, Berlin 14, Google 13, Paris 13, Boston 13, Washington 13, London 12, Chicago 12, Hawaii 12.
# (Netflix, Instagram: 0/14 — Marian làm hỏng, không dùng được.)
_HOLDERS = ("Twitter", "Berlin", "Google", "Paris", "Boston", "Washington", "London", "Chicago", "Hawaii")


def _pattern(term: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)


def _source_pattern(term: str) -> re.Pattern:
    """Như _pattern, nhưng chữ hoa "có nghĩa" phải khớp chữ hoa:
    - chữ hoa đầu mỗi từ: "React" không khớp "react", "The Rock" không khớp "The rock";
    - cả từ viết hoa (từ viết tắt): "WHO" không khớp "Who", "SAT" không khớp "Sat".
    Các chữ còn lại không phân biệt hoa thường ("YouTube" vẫn khớp "Youtube").
    Thuật ngữ viết thường ("machine learning") khớp không phân biệt hoa thường.
    """
    out = []
    for word in re.split(r"(\s+)", term):
        letters = [c for c in word if c.isalpha()]
        acronym = len(letters) >= 2 and all(c.isupper() for c in letters)
        for j, ch in enumerate(word):
            word_start = j == 0 or not word[j - 1].isalnum()
            if ch.isupper() and (acronym or word_start):
                out.append("(?-i:" + re.escape(ch) + ")")
            else:
                out.append(re.escape(ch))
    return re.compile(r"(?<!\w)" + "".join(out) + r"(?!\w)", re.IGNORECASE)


def _is_source_term(term: str) -> bool:
    """Vế trái không có chữ tiếng Việt có dấu → coi là thuật ngữ tiếng Anh, áp dụng trên câu nguồn."""
    return any(ch.isalpha() for ch in term) and not any("À" <= ch <= "ỿ" for ch in term)


class Glossary:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rules: list[tuple[re.Pattern, str]] = []
        self._source: list[tuple[re.Pattern, str]] = []

    def set_entries(self, entries: list[dict]) -> None:
        clean = [(e.get("from", "").strip(), e.get("to", "").strip()) for e in entries]
        clean = sorted((c for c in clean if c[0] and c[1]), key=lambda c: -len(c[0]))
        # Mục tiếng Anh chỉ áp trên câu nguồn. Nếu áp cả trên bản dịch, "app" → "ứng dụng" sẽ phá
        # "App Store" vừa được giữ nguyên thành "ứng dụng Store".
        rules = [(_pattern(src), dst) for src, dst in clean if not _is_source_term(src)]
        source = [(_source_pattern(src), dst) for src, dst in clean if _is_source_term(src)]
        with self._lock:
            self._rules, self._source = rules, source

    def translate(self, text: str, translate: Callable[[str], str]) -> str:
        """Dịch một câu tiếng Anh có áp thuật ngữ trên câu nguồn, rồi áp các mục thay thế lên bản tiếng Việt."""
        return self.translate_prefixed(text, lambda s, _p: translate(s), "", False)

    def translate_prefixed(self, text: str, translate: Callable[[str, str], str], prefix: str = "",
                           map_prefix: bool = False) -> str:
        """Như translate, nhưng cho phép ép bản dịch bắt đầu bằng `prefix` (phần đã khoá của bản tạm): translate(câu, prefix).
        Khi câu có thuật ngữ, câu nguồn bị đổi thành chỗ giữ nên prefix chứa thuật ngữ đã dịch sẽ lệch với câu nguồn:
          map_prefix=False  không ép prefix (cách cũ, câu có thuật ngữ dễ "nhảy" hơn câu thường);
          map_prefix=True   đổi thuật ngữ trong prefix thành đúng chỗ giữ đang dùng rồi mới ép."""
        with self._lock:
            source = self._source
        found, taken = [], []
        for pat, dst in source:                      # mục dài trước; bỏ mục nằm chồng lên mục dài hơn đã chọn
            spans = [m.span() for m in pat.finditer(text)
                     if not any(a < m.end() and m.start() < b for a, b in taken)]
            if spans:
                found.append((pat, dst))
                taken += spans
        vi = self._translate_with(text, found, translate, prefix, map_prefix) if found else translate(text, prefix)
        return self.apply(vi)

    def _translate_with(self, text: str, found: list[tuple[re.Pattern, str]],
                        translate: Callable[[str, str], str], prefix: str = "", map_prefix: bool = False) -> str:
        # Không dùng chỗ giữ đã có sẵn trong câu, hoặc trùng với vế phải của mục nào đó.
        holders = [h for h in _HOLDERS
                   if not _pattern(h).search(text) and all(h.casefold() != d.casefold() for _, d in found)]
        if len(found) <= len(holders):
            for shift in range(len(holders)):
                pick = [holders[(shift + i) % len(holders)] for i in range(len(found))]
                src, counts = text, []
                for (pat, _), h in zip(found, pick):
                    src, n = pat.subn(lambda _m, h=h: h, src)
                    counts.append(n)
                p = prefix
                if map_prefix and prefix:
                    for (_, dst), h in zip(found, pick):
                        p = _pattern(dst).sub(lambda _m, h=h: h, p)
                vi = translate(src, p if map_prefix else "")
                if all(vi.count(h) == n for h, n in zip(pick, counts)):
                    starts = any(vi.startswith(h) for h in pick)
                    for (_, dst), h in zip(found, pick):
                        vi = vi.replace(h, dst)
                    if starts and vi[:1].islower():
                        vi = vi[0].upper() + vi[1:]   # thuật ngữ đứng đầu câu
                    return vi
        # Không giữ được: dịch thường, rồi ít nhất sửa lại nếu từ tiếng Anh còn sót trong bản dịch.
        vi = translate(text, prefix)
        for pat, dst in found:
            vi = pat.sub(lambda _m, d=dst: d, vi)
        return vi

    def apply(self, text: str) -> str:
        with self._lock:
            rules = self._rules
        for pat, dst in rules:
            text = pat.sub(lambda m, d=dst: _match_case(m.group(0), d), text)
        return text


def _match_case(original: str, replacement: str) -> str:
    """Nếu từ gốc viết hoa chữ đầu (đầu câu) thì giữ chữ hoa cho từ thay thế."""
    if original[:1].isupper() and replacement[:1].islower():
        return replacement[:1].upper() + replacement[1:]
    return replacement
