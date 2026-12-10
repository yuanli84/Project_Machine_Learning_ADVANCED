"""Khâu 5. Sửa lỗi nghe nhầm theo glossary: hotwords (trong lúc giải mã) + so khớp mờ (sau khi có chữ).

ASR không biết từ hiếm: nó nghe "PyTorch" thành "pie torch", "GitHub" thành "get hub", "Kubernetes" thành
"cooper net ease". Model dịch sau đó dịch nghĩa đen ("cái bánh ngọn đuốc") → sai hoàn toàn. Có hai lớp sửa:

1. Hotwords (trước): đưa danh sách thuật ngữ cho Zipformer, beam search cộng điểm cho chuỗi token của thuật ngữ
   (xem asr_stream.py). Rẻ, nhưng chỉ đẩy xác suất lên, không đảm bảo.
2. So khớp mờ theo cách đọc (sau) — file này: với mỗi cụm 1–3 từ liền nhau trong câu, ghép lại bỏ dấu cách, đổi sang
   "khoá phát âm" thô (ph→f, y→i, ch→q, th→t, bỏ chữ lặp...) rồi so với khoá của từng thuật ngữ. Đủ giống thì thay:
       "pie torch"  → pietorch → khoá "pitorq"  ==  PyTorch → pytorch → "pitorq"     → thay
       "get hub"    → gethub   → khoá "getub"   ~~  GitHub  → github  → "gitub" (0,8) → thay
   Để tránh sửa bừa ("a model makes" → "AI model macOS", "until" → "Unity", "I react to" → "I React"):
     - chỉ thuật ngữ đủ dài (≥ 5 chữ cái) mới so mờ, chữ đầu của khoá phải trùng, độ dài khoá chênh ≤ 2;
     - cụm toàn TỪ THÔNG DỤNG chỉ được sửa khi ASR đã "bẻ" một thuật ngữ HIẾM thành nhiều từ ("pie torch" → PyTorch),
       còn cụm có ít nhất một từ lạ ("uptate", "gredient") thì được so mờ bình thường.
     "Từ thông dụng" = từ có sẵn nguyên vẹn trong vocab SentencePiece của Marian (32.000 mảnh, học từ dữ liệu song ngữ),
     nên không cần từ điển riêng: "until", "small", "react" có trong vocab; "pytorch", "github", "uptate" thì không.
   Hotwords cho Zipformer cũng chỉ lấy thuật ngữ hiếm (thêm "Zoom", "Unity" vào hotwords làm Zipformer chèn chúng bừa).
"""
from __future__ import annotations
import difflib
import re
import threading

from .config import CorrectCfg
from .glossary import _is_source_term

_RULES = [("ph", "f"), ("ck", "k"), ("qu", "kw"), ("x", "ks"), ("ch", "q"), ("sh", "x"), ("th", "t"), ("wh", "w"),
          ("gh", "g"), ("dg", "j"), ("ee", "i"), ("ea", "i"), ("ie", "i"), ("oo", "u"), ("ou", "u"), ("y", "i"),
          ("z", "s")]
_VOWELS = set("aeiou")
# Hư từ không bao giờ là mảnh của một thuật ngữ bị nghe nhầm: cụm bắt đầu/kết thúc bằng chúng thì không ghép
# ("makes a" ≈ "macOS" là trùng hợp phát âm, không phải lỗi nghe).
_STOP = {"a", "an", "the", "of", "to", "in", "on", "at", "and", "or", "is", "it", "as", "by", "for", "with", "from",
         "be", "are", "was", "this", "that"}
_WORD = re.compile(r"\S+")


def phonetic_key(text: str) -> str:
    s = "".join(c for c in text.lower() if "a" <= c <= "z")
    s = re.sub(r"c(?=[eiy])", "s", s)
    for a, b in _RULES:
        s = s.replace(a, b)
    s = s.replace("c", "k")
    s = re.sub(r"(.)\1+", r"\1", s)                    # chữ lặp: "torrch" → "torch"
    if len(s) > 1 and s.endswith("e"):                 # e câm cuối từ: "ease" ~ "eas"
        s = s[:-1]
    return s


def _consonants(key: str) -> str:
    return "".join(c for c in key if c not in _VOWELS)


def _split_camel(term: str) -> str:
    """'PyTorch' → 'Py Torch', 'GitHub' → 'Git Hub' (ASR thường nghe từ ghép kiểu này thành hai từ)."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", term)


def load_common_words(spm_path) -> set[str]:
    """Các từ tiếng Anh nguyên vẹn trong vocab SentencePiece (mảnh bắt đầu bằng '▁', toàn chữ cái)."""
    try:
        import sentencepiece as spm
        sp = spm.SentencePieceProcessor(model_file=str(spm_path))
    except Exception:
        return set()
    out = set()
    for i in range(sp.vocab_size()):
        p = sp.id_to_piece(i)
        if p.startswith("\u2581") and p[1:].isalpha():
            out.add(p[1:].lower())
    return out


class Corrector:
    def __init__(self, cfg: CorrectCfg, common: set[str] | None = None):
        self.cfg = cfg
        self.common = common or set()
        self._lock = threading.Lock()
        self._index: dict[str, list[tuple[str, str, str, int]]] = {}
        self._exact: dict[str, tuple[str, bool]] = {}
        self.hotwords: list[str] = []

    def set_terms(self, entries: list[dict]) -> None:
        """Nhận glossary dạng [{"from":..., "to":...}]; chỉ dùng vế trái tiếng Anh (cách viết đúng của thuật ngữ)."""
        terms = sorted({e.get("from", "").strip() for e in entries
                        if _is_source_term(e.get("from", "").strip())}, key=len, reverse=True)
        index: dict[str, list] = {}
        exact: dict[str, tuple[str, bool]] = {}
        hot: list[str] = []
        for t in terms:
            letters = "".join(c for c in t.lower() if c.isalpha())
            if not letters:
                continue
            rare = self._rare(t)
            exact.setdefault(letters, (t, rare))
            if len(letters) >= self.cfg.min_len:
                k = phonetic_key(t)
                if k:
                    index.setdefault(k[0], []).append((t, k, _consonants(k), len(t.split()), rare))
            # Hotwords cho Zipformer: chữ HOA, chỉ A-Z, dấu nháy và dấu cách (vocab BPE của model); chỉ thuật ngữ hiếm
            if rare and re.fullmatch(r"[A-Za-z' ]{4,}", t):
                hot.append(t.upper())
                split = _split_camel(t).upper()
                if split != t.upper():
                    hot.append(split)
        with self._lock:
            self._index, self._exact = index, exact
            self.hotwords = hot[: self.cfg.max_hotwords]

    def _is_common(self, word: str) -> bool:
        return word.lower() in self.common

    def _rare(self, term: str) -> bool:
        """Thuật ngữ "hiếm": ghép liền lại không phải một từ thông dụng, và có ít nhất một từ không thông dụng."""
        joined = "".join(c for c in term.lower() if c.isalpha())
        return not self._is_common(joined) and not all(self._is_common(w) for w in re.findall(r"[A-Za-z]+", term))

    def _match(self, words: list[str]) -> str | None:
        letters = "".join(c for w in words for c in w.lower() if c.isalpha())
        if not letters:
            return None
        all_common = all(self._is_common(w) for w in words)
        if len(words) > 1 and (words[0].lower() in _STOP or words[-1].lower() in _STOP):
            return None
        hit = self._exact.get(letters)
        if hit:                                         # "git hub" → "github" khớp đúng chữ cái → "GitHub"
            term, _ = hit
            # Một từ khớp đúng chữ cái, chỉ khác hoa/thường: "react" (động từ) không được đổi thành "React";
            # chỉ sửa chữ hoa cho tên viết kiểu CamelCase ("github" → "GitHub").
            if len(words) == 1:
                return term if re.search(r"[a-z][A-Z]", term) else words[0]
            return term                                  # ghép nhiều từ ra ĐÚNG chữ cái của thuật ngữ: chắc chắn
        if len(letters) < self.cfg.min_len:
            return None
        k = phonetic_key(letters)
        if not k:
            return None
        best, best_score = None, 0.0
        for term, tk, tc, nw, rare in self._index.get(k[0], ()):
            if abs(len(tk) - len(k)) > 2 or not (nw - 1 <= len(words) <= nw + 1):
                continue
            # cụm toàn từ thông dụng: chỉ nhận khi là thuật ngữ hiếm bị bẻ thành nhiều từ hơn
            if all_common and not (rare and len(words) > nw):
                continue
            score = difflib.SequenceMatcher(None, k, tk).ratio()
            if len(tc) >= 3 and _consonants(k) == tc:   # cùng bộ phụ âm: "getub" / "gitub"
                score = max(score, 0.9)
            if score > best_score:
                best, best_score = term, score
        need = max(self.cfg.threshold, 0.85) if all_common else self.cfg.threshold
        return best if best_score >= need else None

    def correct(self, text: str) -> str:
        """Thay các cụm 1–3 từ nghe nhầm bằng thuật ngữ đúng. Cụm dài được thử trước."""
        with self._lock:
            if not self._index and not self._exact:
                return text
            toks = _WORD.findall(text)
            out, i = [], 0
            while i < len(toks):
                done = False
                for n in (3, 2, 1):
                    if i + n > len(toks):
                        continue
                    grp = toks[i:i + n]
                    # không ghép vượt qua dấu câu (", . ? !") ở giữa cụm
                    if any(re.search(r"[,.;:?!]$", w) for w in grp[:-1]):
                        continue
                    core = [w.strip("\"'(),.;:?!") for w in grp]
                    term = self._match(core)
                    if term is None:
                        continue
                    if n == 1 and core[0] == term:
                        break
                    trail = re.search(r"[\"'),.;:?!]*$", grp[-1]).group(0)
                    lead = re.match(r"^[\"'(]*", grp[0]).group(0)
                    out.append(lead + term + trail)
                    i += n
                    done = True
                    break
                if not done:
                    out.append(toks[i])
                    i += 1
            return " ".join(out)
