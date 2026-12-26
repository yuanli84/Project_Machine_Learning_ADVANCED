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
import unicodedata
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


_TONE = {"oà": "òa", "oá": "óa", "oả": "ỏa", "oã": "õa", "oạ": "ọa", "oè": "òe", "oé": "óe", "oẻ": "ỏe", "oẽ": "õe",
         "oẹ": "ọe", "uỳ": "ùy", "uý": "úy", "uỷ": "ủy", "uỹ": "ũy", "uỵ": "ụy"}
_TONE_RE = re.compile("|".join(_TONE))


def _vnorm(s: str) -> str:
    """So khớp chữ tiếng Việt không phân biệt hoa thường và hai kiểu đặt dấu thanh ("Thụy" / "Thuỵ")."""
    return _TONE_RE.sub(lambda m: _TONE[m.group(0)], unicodedata.normalize("NFC", s).casefold())


class Glossary:
    def __init__(self, plain_first: bool = True) -> None:
        # plain_first (G2): dịch thường trước, chỉ dùng chỗ giữ khi bản dịch thiếu vế phải của một mục. Thay thuật ngữ bằng tên
        # giữ chỗ làm câu nguồn méo đi; đo trên dev, phần lớn mục Marian vốn đã dịch đúng (BAO_CAO_TONG_HOP.md, đợt 10).
        self.plain_first = plain_first
        self._lock = threading.Lock()
        self._rules: list[tuple[re.Pattern, str]] = []
        self._source: list[tuple[re.Pattern, str]] = []
        self._terms: list[str] = []

    def set_entries(self, entries: list[dict]) -> None:
        clean = [(e.get("from", "").strip(), e.get("to", "").strip()) for e in entries]
        clean = sorted((c for c in clean if c[0] and c[1]), key=lambda c: -len(c[0]))
        # Mục tiếng Anh chỉ áp trên câu nguồn. Nếu áp cả trên bản dịch, "app" → "ứng dụng" sẽ phá
        # "App Store" vừa được giữ nguyên thành "ứng dụng Store".
        rules = [(_pattern(src), dst) for src, dst in clean if not _is_source_term(src)]
        source = [(_source_pattern(src), dst) for src, dst in clean if _is_source_term(src)]
        terms = [src for src, _ in clean if _is_source_term(src)]
        with self._lock:
            self._rules, self._source, self._terms = rules, source, terms

    def hotwords(self, context: str = "", limit: int = 5) -> list[str]:
        """Thuật ngữ tiếng Anh có thể đang xuất hiện trong câu này, để gợi ý cho Whisper (initial_prompt).

        Chỉ lấy mục gần giống một cụm từ trong `context` (bản Zipformer của câu), không đưa cả glossary:
        đã đo, prompt chứa thuật ngữ không liên quan làm Whisper bỏ từ và bịa chữ ("...real world" → "World.").
        """
        with self._lock:
            terms = self._terms
        scored = []
        words = _words(context)
        for t in _candidates(terms, context):
            tn = _norm(t)
            if len(tn.replace(" ", "")) < 6:      # mục ngắn: chỉ khi khớp nguyên từ (tránh "for" → "Ford"),
                if _source_pattern(t).search(context):   # theo đúng luật chữ hoa của glossary ("WHO" ≠ "who")
                    scored.append((1.0, t))
                continue
            r, _, _ = _best_window(words, t)
            if r >= 0.85:
                scored.append((r, t))
        return [t for _, t in sorted(scored, key=lambda x: -x[0])[:limit]]

    def correct(self, text: str, min_ratio: float = 0.86) -> str:
        """Sửa thuật ngữ bị nghe nhầm gần đúng trong câu tiếng Anh ("machine leaning" → "machine learning").

        Chỉ áp cho mục dài từ 6 ký tự để tránh sửa nhầm từ thường ("app" ~ "apt").
        """
        with self._lock:
            terms = self._terms
        for t in _candidates(terms, text):
            if len(_norm(t).replace(" ", "")) < 6:
                continue
            words = text.split()
            r, i, j = _best_window([_norm(w) for w in words], t)
            if r < min_ratio or " ".join(_norm(w) for w in words[i:j]) == _norm(t):
                continue
            tail = re.search(r"[^\w']*$", words[j - 1]).group(0)        # giữ dấu câu sau cụm
            rep = t
            if i == 0 and rep[:1].islower():
                rep = rep[:1].upper() + rep[1:]
            text = " ".join(words[:i] + [rep + tail] + words[j:])
        return text

    def translate(self, text: str, translate: Callable[[str], str], keep: list[str] | tuple = ()) -> str:
        """Dịch một câu tiếng Anh có áp thuật ngữ trên câu nguồn, rồi áp các mục thay thế lên bản tiếng Việt.
        `keep`: tên riêng cần giữ nguyên chỉ cho câu này (engine/names.py), thêm sau thuật ngữ của người dùng."""
        with self._lock:
            source = self._source
        if keep:
            user = {p.pattern for p, _ in source}
            extra = [(_source_pattern(k), k) for k in keep]
            source = source + [(p, d) for p, d in extra if p.pattern not in user]
        found, taken = [], []
        for pat, dst in source:                      # mục dài trước; bỏ mục nằm chồng lên mục dài hơn đã chọn
            spans = [m.span() for m in pat.finditer(text)
                     if not any(a < m.end() and m.start() < b for a, b in taken)]
            if spans:
                found.append((pat, dst))
                taken += spans
        if not found:
            return self.apply(translate(text))
        if self.plain_first:
            vi = translate(text)
            vn = _vnorm(vi)
            if all(_vnorm(dst) in vn for _, dst in found):
                return self.apply(vi)
        return self.apply(self._translate_with(text, found, translate))

    def _translate_with(self, text: str, found: list[tuple[re.Pattern, str]],
                        translate: Callable[[str], str]) -> str:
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
                vi = translate(src)
                if all(vi.count(h) == n for h, n in zip(pick, counts)):
                    starts = any(vi.startswith(h) for h in pick)
                    for (_, dst), h in zip(found, pick):
                        vi = vi.replace(h, dst)
                    if starts and vi[:1].islower():
                        vi = vi[0].upper() + vi[1:]   # thuật ngữ đứng đầu câu
                    return vi
        # Không giữ được: dịch thường, rồi ít nhất sửa lại nếu từ tiếng Anh còn sót trong bản dịch.
        vi = translate(text)
        for pat, dst in found:
            vi = pat.sub(lambda _m, d=dst: d, vi)
        return vi

    def apply(self, text: str) -> str:
        with self._lock:
            rules = self._rules
        for pat, dst in rules:
            text = pat.sub(lambda m, d=dst: _match_case(m.group(0), d), text)
        return text


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^\w' ]+", " ", s.casefold()).split())


def _words(s: str) -> list[str]:
    return _norm(s).split()


def _trigrams(s: str) -> set[str]:
    s = _norm(s).replace(" ", "")
    return {s[i:i + 3] for i in range(len(s) - 2)}


def _candidates(terms: list[str], text: str) -> list[str]:
    """Lọc nhanh: chỉ giữ mục có ít nhất một nửa bộ ba ký tự xuất hiện trong câu (glossary có thể hàng nghìn mục)."""
    have = _trigrams(text)
    out = []
    for t in terms:
        tg = _trigrams(t)
        if not tg:
            if _norm(t) and _norm(t) in _words(text):
                out.append(t)
        elif len(tg & have) >= 0.5 * len(tg):
            out.append(t)
    return out


def _best_window(words: list[str], term: str) -> tuple[float, int, int]:
    """Cụm liên tiếp trong `words` (đã chuẩn hoá) giống `term` nhất: (độ giống 0..1, i, j)."""
    from difflib import SequenceMatcher
    tn = _norm(term)
    n = len(tn.split())
    best = (0.0, 0, 0)
    for size in {max(1, n - 1), n, n + 1}:
        for i in range(0, len(words) - size + 1):
            cand = " ".join(words[i:i + size])
            sm = SequenceMatcher(None, cand, tn, autojunk=False)
            if sm.real_quick_ratio() < best[0] or sm.quick_ratio() < max(best[0], 0.7):
                continue
            r = sm.ratio()
            if r > best[0]:
                best = (r, i, i + size)
    return best


def _match_case(original: str, replacement: str) -> str:
    """Nếu từ gốc viết hoa chữ đầu (đầu câu) thì giữ chữ hoa cho từ thay thế."""
    if original[:1].isupper() and replacement[:1].islower():
        return replacement[:1].upper() + replacement[1:]
    return replacement
