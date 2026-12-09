"""Phân tích lỗi dịch theo loại (không chỉ điểm số), so nhiều model trên cùng tập dev.

Các loại lỗi được đếm tự động bằng luật đơn giản (mỗi câu có thể mắc nhiều loại):
  - so_lieu: một con số trong câu nguồn không xuất hiện trong bản dịch (sai/mất số, năm, số lượng).
  - ten_rieng: một từ viết hoa giữa câu nguồn mà bản dịch MẪU giữ nguyên (tên người, địa danh, thương hiệu) nhưng bản
    dịch máy làm mất hoặc dịch nghĩa (vd. "Bjorn Sundin" → "dung mạo").
  - sot_tieng_anh: bản dịch còn từ tiếng Anh thường (≥ 4 chữ, có trong câu nguồn, không phải tên riêng) → chưa dịch.
  - bo_y: bản dịch ngắn hơn 0,6 lần độ dài dự kiến (dựa trên tỉ lệ ký tự VI/EN của bản mẫu) → bỏ ý.
  - lap_bia: bản dịch dài hơn 1,6 lần dự kiến hoặc lặp một cụm 3 từ ≥ 3 lần → lặp/bịa thêm.
Ghi kèm ví dụ cho từng loại (lấy các câu có chrF thấp nhất) để đọc tay.

  python error_analysis.py --set iwslt_dev --runs E0v E7 N1
"""
from __future__ import annotations
import argparse, json, re
from collections import Counter

import sacrebleu
from common import RUNS, REPORTS, read_pair, read_lines

STOP_CAPS = {"I", "The", "A", "An", "And", "But", "So", "Now", "This", "That", "It", "We", "You", "They", "He", "She", "In",
             "On", "At", "If", "What", "When", "How", "Why", "There", "My", "Our", "Your", "Of", "To", "For", "OK", "Okay",
             "Yes", "No", "Well", "Oh", "Mr", "Mrs", "Dr", "Thank", "Thanks"}


def errors(src: str, hyp: str, ref: str) -> list[str]:
    out = []
    nums = re.findall(r"\d+(?:[.,]\d+)?", src)
    if any(n.replace(",", "") not in hyp.replace(",", "").replace(".", "") and n not in hyp for n in nums):
        out.append("so_lieu")
    toks = src.split()
    names = [re.sub(r"[^\w-]", "", t) for i, t in enumerate(toks) if i > 0 and t[:1].isupper()]
    names = [n for n in names if len(n) >= 3 and n not in STOP_CAPS]
    # chỉ tính tên mà bản dịch MẪU giữ nguyên (chắc chắn là tên cần giữ); tránh tính nhầm "Mama", "Friday" (dịch đúng thành từ Việt)
    names = [n for n in names if n.lower() in ref.lower()]
    if names and any(n.lower() not in hyp.lower() for n in names):
        out.append("ten_rieng")
    src_words = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", src)}
    left = [w for w in re.findall(r"\b[a-z]{4,}\b", hyp) if w in src_words]
    if left:
        out.append("sot_tieng_anh")
    exp = len(src) * (len(ref) / max(1, len(src)))
    if len(hyp) < 0.6 * exp and len(src.split()) >= 5:
        out.append("bo_y")
    w = hyp.lower().split()
    tri = Counter(tuple(w[i:i + 3]) for i in range(len(w) - 2))
    if len(hyp) > 1.6 * exp or (tri and tri.most_common(1)[0][1] >= 3):
        out.append("lap_bia")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="iwslt_dev")
    ap.add_argument("--runs", nargs="+", default=["E0v", "E7", "N1"])
    a = ap.parse_args()
    src, ref = read_pair(a.set)
    kinds = ["so_lieu", "ten_rieng", "sot_tieng_anh", "bo_y", "lap_bia"]
    table, examples = {}, {}
    for rid in a.runs:
        hyp = read_lines(RUNS / rid / f"hyp_{a.set}.txt")
        cnt = Counter()
        per = []
        for s, h, r in zip(src, hyp, ref):
            e = errors(s, h, r)
            cnt.update(e)
            per.append((sacrebleu.sentence_chrf(h, [r]).score, s, h, r, e))
        table[rid] = {k: round(100 * cnt[k] / len(src), 1) for k in kinds}
        table[rid]["any"] = round(100 * sum(1 for p in per if p[4]) / len(src), 1)
        per.sort(key=lambda p: p[0])
        examples[rid] = {k: [p for p in per if k in p[4]][:3] for k in kinds}
    lines = [f"# Phân tích lỗi theo loại ({a.set}, {len(src)} câu)", "",
             "Tỉ lệ % câu mắc từng loại lỗi (luật tự động, xem đầu `error_analysis.py`):", "",
             "| model | " + " | ".join(kinds) + " | có ít nhất 1 lỗi |", "|---|" + "---|" * (len(kinds) + 1)]
    for rid in a.runs:
        lines.append(f"| {rid} | " + " | ".join(str(table[rid][k]) for k in kinds) + f" | {table[rid]['any']} |")
    for k in kinds:
        lines += ["", f"## {k}"]
        for rid in a.runs:
            for _, s, h, r, _ in examples[rid][k][:2]:
                lines += [f"- [{rid}] EN: {s}", f"  - máy: {h}", f"  - mẫu: {r}"]
    out = REPORTS / f"error_analysis_{a.set}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    (REPORTS / f"error_analysis_{a.set}.json").write_text(json.dumps(table, indent=1), encoding="utf-8")
    print("\n".join(lines[:4 + len(a.runs) + 2]))
    print("đã ghi", out)


if __name__ == "__main__":
    main()
