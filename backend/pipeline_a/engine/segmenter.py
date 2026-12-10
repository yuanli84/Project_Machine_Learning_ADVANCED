"""Tách câu từ chữ đã có dấu câu, và gióng chữ Whisper vào đúng các câu Zipformer đã chốt.

Một ĐOẠN NÓI (VAD) có thể chứa nhiều CÂU. Ta không đợi hết đoạn mới dịch: khi model dấu câu đặt dấu kết câu (. ? !)
và sau dấu đó đã có thêm vài từ (tức là dấu này đã "ổn định", không phải dấu tạm ở mép phải), câu trước dấu được chốt
ngay ("cụm đã chốt" trên sơ đồ) → dịch bản chốt tạm.

Hết đoạn nói, Whisper trả về chữ của CẢ đoạn. Muốn thay đúng từng câu đã hiện trên màn hình, ta gióng hai chuỗi từ
(Zipformer và Whisper) bằng difflib, đổi vị trí ranh giới câu bên Zipformer sang vị trí tương ứng bên Whisper.
"""
from __future__ import annotations
import difflib
import re

_END = re.compile(r"[.?!…]['\")\]]*$")


def words(text: str) -> list[str]:
    return text.split()


def norm(w: str) -> str:
    return "".join(c for c in w.lower() if c.isalnum() or c == "'")


def complete_sentences(punct_words: list[str], margin: int) -> list[int]:
    """Vị trí (chỉ số từ, tính từ 1) ngay sau mỗi dấu kết câu đã ổn định: sau dấu phải còn ≥ margin từ."""
    cuts = []
    for i, w in enumerate(punct_words):
        if _END.search(w) and len(punct_words) - (i + 1) >= margin:
            cuts.append(i + 1)
    return cuts


def map_boundary(a: list[str], b: list[str], cut: int) -> int:
    """Vị trí `cut` trong chuỗi từ a → vị trí tương ứng trong chuỗi từ b."""
    if cut <= 0:
        return 0
    if cut >= len(a):
        return len(b)
    sm = difflib.SequenceMatcher(None, [norm(w) for w in a], [norm(w) for w in b], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if i1 <= cut < i2 or (tag == "insert" and i1 == cut):
            if tag == "equal":
                return j1 + (cut - i1)
            if tag == "replace":
                return j1 + round((cut - i1) * (j2 - j1) / (i2 - i1))
            if tag == "delete":
                return j1
            if tag == "insert":
                continue
    return len(b)


def split_like(asr_sents: list[str], whisper_text: str) -> list[str]:
    """Chia chữ Whisper thành đúng len(asr_sents) phần, theo ranh giới câu của Zipformer.

    Ranh giới được "hút" về dấu kết câu gần nhất của Whisper (±2 từ) để không cắt giữa câu.
    Phần rỗng ("") nghĩa là câu đó Zipformer nghe ra nhưng Whisper bảo là không có (thường là tiếng ồn).
    """
    a: list[str] = []
    cuts = []
    for s in asr_sents:
        a += words(s)
        cuts.append(len(a))
    b = words(whisper_text)
    if len(asr_sents) <= 1:
        return [whisper_text.strip()]
    ends = {i + 1 for i, w in enumerate(b) if _END.search(w)}
    out, prev = [], 0
    for k, c in enumerate(cuts):
        if k == len(cuts) - 1:
            j = len(b)
        else:
            j = map_boundary(a, b, c)
            near = [e for e in ends if abs(e - j) <= 2 and e > prev]
            if near:
                j = min(near, key=lambda e: abs(e - j))
            j = max(prev, min(j, len(b)))
        out.append(" ".join(b[prev:j]))
        prev = j
    return out


def trim_edges(hyp: str, ref: str, max_extra: int = 2) -> str:
    """Bỏ tối đa `max_extra` từ thừa ở đầu/cuối chữ Whisper khi âm thanh được cắt gối lên câu bên cạnh.

    Chỉ bỏ khi chắc: từ đầu (cuối) của Zipformer khớp được một từ của Whisper nằm SAU (TRƯỚC) vài từ thừa.
        ref "Whisper listens to the audio"   hyp "ends. Whisper listens to the audio"  → bỏ "ends."
        ref "To day, I want"                 hyp "Today I want"                        → giữ nguyên (từ đầu ref không khớp)
    """
    h, r = hyp.split(), ref.split()
    if not h or not r:
        return hyp
    sm = difflib.SequenceMatcher(None, [norm(w) for w in r], [norm(w) for w in h], autojunk=False)
    blocks = [b for b in sm.get_matching_blocks() if b.size > 0]
    if not blocks:
        return hyp
    lo, hi = 0, len(h)
    first, last = blocks[0], blocks[-1]
    if first.a == 0 and 0 < first.b <= max_extra:
        lo = first.b
    if last.a + last.size == len(r) and 0 < len(h) - (last.b + last.size) <= max_extra:
        hi = last.b + last.size
    out = h[lo:hi]
    if lo > 0 and out:
        out[0] = out[0][:1].upper() + out[0][1:]
    if hi < len(h) and out and not _END.search(out[-1]) and _END.search(h[-1]):
        out[-1] = out[-1].rstrip(",;:") + h[-1][-1]          # giữ dấu kết câu của Whisper
    return " ".join(out)
