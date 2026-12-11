"""Các phép đo chất lượng của BẢN DỊCH TẠM (thuần Python, không cần model nên test được nhanh).

Một câu đi qua hai giai đoạn trên màn hình:
  1. bản tạm: chữ Việt hiện dần trong lúc người nói còn đang nói (phần "khoá" đậm + phần "đuôi" mờ);
  2. bản chốt: khi câu xong, bản Whisper + Marian beam 4 thay toàn bộ dòng.
Người xem thấy phụ đề "nhảy" khi bản tạm khác nhiều so với bản chốt, hoặc khi chữ đã hiện bị đổi trong lúc đang nói.

Mọi phép so sánh đều làm trên TỪ đã chuẩn hoá (chữ thường, bỏ dấu câu) để chữ hoa đầu câu và dấu chấm cuối câu của bản chốt
không bị tính là "đổi".

Chỉ số cho mỗi câu (xem `compare_draft_final`):
  changed         số chữ của bản tạm cuối KHÔNG còn trong bản chốt (người xem thấy chúng biến mất hoặc bị thay)
  changed_stable  như trên nhưng chỉ tính phần đã "khoá" (phần đáng lẽ không bao giờ đổi)
  prefix          độ dài phần đầu giống hệt nhau giữa bản tạm cuối và bản chốt
  kept            số chữ giữ lại (khớp dài nhất theo thứ tự)
  erased          tổng số chữ đã hiện rồi bị xoá/đổi qua các lần cập nhật bản tạm (độ "nhảy" trong lúc đang nói)
"""
from __future__ import annotations
import difflib
import re
import statistics
import unicodedata

_PUNCT = re.compile(r"^[\W_]+|[\W_]+$")


def norm_words(text: str) -> list[str]:
    """Tách từ, chữ thường, NFC, bỏ dấu câu ở hai đầu mỗi từ; bỏ từ rỗng."""
    out = []
    for w in unicodedata.normalize("NFC", text).casefold().split():
        w = _PUNCT.sub("", w)
        if w:
            out.append(w)
    return out


def common_prefix_len(a: list[str], b: list[str]) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def erased_words(updates: list[list[str]]) -> int:
    """Với các lần cập nhật liên tiếp của một câu, đếm chữ đã hiện mà lần sau không giữ nguyên ở đúng chỗ.
    (Chữ mới thêm vào cuối không tính; chỉ tính phần của lần trước bị cắt hoặc đổi.)"""
    total = 0
    for prev, cur in zip(updates, updates[1:]):
        total += len(prev) - common_prefix_len(prev, cur)
    return total


def compare_draft_final(draft: list[str], final: list[str], n_stable: int) -> dict:
    """So bản tạm cuối (draft, n_stable chữ đầu là phần đã khoá) với bản chốt (final)."""
    sm = difflib.SequenceMatcher(None, draft, final, autojunk=False)
    matched: set[int] = set()
    for blk in sm.get_matching_blocks():
        matched.update(range(blk.a, blk.a + blk.size))
    kept = len(matched)
    return {
        "n_draft": len(draft),
        "n_final": len(final),
        "n_stable": n_stable,
        "kept": kept,
        "changed": len(draft) - kept,
        "changed_stable": sum(1 for i in range(min(n_stable, len(draft))) if i not in matched),
        "prefix": common_prefix_len(draft, final),
        "exact": draft == final,
    }


def pct(a: float, b: float) -> float | None:
    return round(100.0 * a / b, 1) if b else None


def percentile(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    return round(s[min(len(s) - 1, int(q * len(s)))], 1)


def summarize(utts: list[dict]) -> dict:
    """Gộp các câu (mỗi câu là dict gồm các trường của compare_draft_final + erased, src_differs, visible_ms)."""
    if not utts:
        return {"utts": 0}
    s = lambda k: sum(u[k] for u in utts)
    out = {
        "utts": len(utts),
        "draft_words": s("n_draft"),
        "final_words": s("n_final"),
        # (1) chữ đang hiện bị đổi khi chốt câu
        "final_change_pct": pct(s("changed"), s("n_draft")),
        "final_change_stable_pct": pct(s("changed_stable"), s("n_stable")),
        "changed_words_per_utt": round(s("changed") / len(utts), 2),
        # (2) bản tạm cuối giống bản chốt bao nhiêu
        "similarity_pct": pct(2 * s("kept"), s("n_draft") + s("n_final")),
        "prefix_agree_pct": pct(s("prefix"), s("n_draft")),
        "exact_match_pct": pct(sum(1 for u in utts if u["exact"]), len(utts)),
        "coverage_pct": pct(s("n_draft"), s("n_final")),
        # độ nhảy trong lúc đang nói: chữ đã hiện bị xoá, tính trên 100 chữ của bản chốt
        "erased_per_100_words": round(100.0 * s("erased") / max(1, s("n_final")), 1),
        # (3) bản tạm hiện trên màn hình bao lâu trước khi bị bản chốt thay
        "draft_visible_ms_p50": percentile([u["visible_ms"] for u in utts if u["visible_ms"] is not None], 0.5),
        "draft_visible_ms_p95": percentile([u["visible_ms"] for u in utts if u["visible_ms"] is not None], 0.95),
    }
    # tách theo việc Whisper có sửa câu tiếng Anh không: sai do nghe hay sai do dịch?
    for name, flag in (("asr_same", False), ("asr_changed", True)):
        g = [u for u in utts if u["src_differs"] is flag]
        out[f"{name}_utts"] = len(g)
        out[f"{name}_change_pct"] = pct(sum(u["changed"] for u in g), sum(u["n_draft"] for u in g))
    return out


def sign_test_p(better: int, worse: int) -> float | None:
    """Kiểm định dấu hai phía: nếu thay đổi không có tác dụng thì "tốt hơn" và "tệ hơn" đáng lẽ ngang nhau. Trả xác suất p
    (nhỏ hơn 0,05 = chênh lệch khó là ngẫu nhiên). Câu bằng nhau không tính. Dùng nhị thức chính xác (n nhỏ) hoặc xấp xỉ chuẩn (n lớn)."""
    n = better + worse
    if n == 0:
        return None
    k = min(better, worse)
    if n <= 60:
        from math import comb
        return round(min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n), 4)
    from math import erf, sqrt
    z = (abs(better - worse) - 1) / sqrt(n)          # có hiệu chỉnh liên tục
    return round(1 - erf(z / sqrt(2)), 4)


def paired(base: list[dict], new: list[dict], keys: tuple[str, ...] = ("changed", "erased")) -> dict:
    """So hai lần đo THEO TỪNG CÂU (ghép theo (wav, utt)). Với mỗi chỉ số (số nhỏ là tốt): bao nhiêu câu tốt hơn / tệ hơn / bằng,
    tổng chênh lệch, và câu đóng góp nhiều nhất chiếm bao nhiêu phần của chênh lệch đó.
    Mục đích: một cải thiện dồn vào MỘT câu thì chưa đáng tin; cải thiện rải đều nhiều câu mới đáng tin."""
    nb = {(u["wav"], u["utt"]): u for u in base}
    nn = {(u["wav"], u["utt"]): u for u in new}
    common = sorted(set(nb) & set(nn))
    out: dict = {"matched": len(common), "unmatched": len(set(nb) ^ set(nn))}
    for k in keys:
        deltas = [nn[c][k] - nb[c][k] for c in common]
        total = sum(deltas)
        biggest = max(deltas, key=abs, default=0)
        out[k] = {
            "better": sum(1 for d in deltas if d < 0),
            "worse": sum(1 for d in deltas if d > 0),
            "same": sum(1 for d in deltas if d == 0),
            "sign_test_p": sign_test_p(sum(1 for d in deltas if d < 0), sum(1 for d in deltas if d > 0)),
            "total_delta": total,
            "top_share_pct": pct(abs(biggest), sum(abs(d) for d in deltas)) if any(deltas) else None,
        }
    return out


def median_over_runs(runs: list[dict]) -> dict:
    """Trung vị từng chỉ số qua nhiều lần chạy, kèm min và max để thấy độ dao động."""
    agg: dict = {}
    for k in runs[0]:
        vals = [r[k] for r in runs if isinstance(r.get(k), (int, float))]
        if vals:
            agg[k] = {"median": round(statistics.median(vals), 2), "min": min(vals), "max": max(vals)}
    return agg
