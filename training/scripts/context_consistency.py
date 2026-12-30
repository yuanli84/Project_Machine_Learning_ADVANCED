"""Dịch có ngữ cảnh có làm bản dịch NHẤT QUÁN hơn giữa các câu không? (đo lại E9 bằng chỉ số phù hợp)

  python context_consistency.py                 # E7 (không ngữ cảnh), E9 có ngữ cảnh, E9 không ngữ cảnh
  python context_consistency.py --no-comet

Vì sao cần: lần trước (E9, BAO_CAO_THUC_NGHIEM.md mục 7.6) chỉ chấm COMET, mà COMET chấm TỪNG CÂU riêng lẻ, không thấy được việc
xưng hô đổi qua lại giữa các câu, đúng thứ ngữ cảnh có thể giúp.

Dữ liệu: các bài TED theo giọng đã xác nhận, có phụ đề Việt do người làm, Marian CHƯA học (seen_by_marian = false, không trùng tập
đánh giá cũ). Câu nguồn là phụ đề EN người làm (chữ sạch), để chỉ đo khâu dịch.

Chỉ số:
- đổi xưng hô ngôi 2: với các câu EN có "you/your...", lấy cách gọi trong bản dịch (quý vị / các bạn / mọi người / bạn / anh / chị / em);
  đếm số lần câu sau gọi khác câu trước trong cùng một bài, tính trên 100 cặp liền nhau. Thấp hơn = nhất quán hơn.
- đổi xưng hô ngôi 1 số ít: câu EN có "I/me/my...", cách xưng (tôi / mình / tớ / em / ta).
- chrF++ và COMET (wmt22) so với phụ đề Việt người làm: để chắc ngữ cảnh không làm hỏng bản dịch từng câu.
- bản dịch của người làm cũng được đo đổi xưng hô, làm mốc (người dịch cũng đổi có chủ đích, ví dụ "you" chung chung).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import sacrebleu
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DS = ROOT / "dataset" / "ted_accent"
RUNS = ROOT / "training" / "runs"
sys.path.insert(0, str(HERE))
from evaluate import CTX_SEP, comet_scores, load, translate   # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training" / "ted_accent"))
from layout import talk_dir  # noqa: E402

PREFIX = ">>vie<<"
YOU = re.compile(r"\byou(r|rs|rself|rselves)?\b", re.I)
ME = re.compile(r"\b(I|me|my|mine|myself)\b")
# thứ tự quan trọng: cụm dài trước ("các bạn" trước "bạn")
FORMS2 = ["quý vị", "các bạn", "mọi người", "bạn", "anh", "chị", "em"]
FORMS1 = ["tôi", "mình", "tớ", "em", "ta"]


def form(vi: str, forms: list[str]) -> str | None:
    low = " " + re.sub(r"[^\w\s]", " ", vi.lower()) + " "
    best = None
    for f in forms:
        m = re.search(r"\s" + re.escape(f) + r"\s", low)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), f)
    return best[1] if best else None


def switches(talks: list[list[tuple[str, str]]], pat: re.Pattern, forms: list[str]) -> tuple[float, int]:
    """talks: [[(en, vi), ...], ...]. Trả về số lần đổi xưng hô trên 100 cặp câu liền nhau có xưng hô, và số cặp."""
    sw = pairs = 0
    for t in talks:
        seq = [f for en, vi in t if pat.search(en) and (f := form(vi, forms))]
        pairs += max(0, len(seq) - 1)
        sw += sum(1 for a, b in zip(seq, seq[1:]) if a != b)
    return (round(100 * sw / pairs, 2) if pairs else 0.0), pairs


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-comet", action="store_true")
    a = ap.parse_args()
    index = json.loads((DS / "index.json").read_text(encoding="utf-8"))
    talks = []
    for t in index:
        if not t.get("keep") or t.get("seen_by_marian") or t.get("eval_leak"):
            continue
        segs = [json.loads(x) for x in (talk_dir(t["id"]) / "segments.jsonl").read_text(encoding="utf-8").splitlines()]
        segs = [s for s in segs if s.get("en", "").strip() and s.get("vi", "").strip()]
        if len(segs) >= 10:
            talks.append([(s["en"].strip(), s["vi"].strip()) for s in segs])
    src = [en for t in talks for en, _ in t]
    ref = [vi for t in talks for _, vi in t]
    print(f"{len(talks)} bài, {len(src)} câu", flush=True)
    # câu trước theo đúng thứ tự trong bài (câu đầu bài: ngữ cảnh rỗng), đúng định dạng train của E9
    prev = [""] + src[:-1]
    starts, k = set(), 0
    for t in talks:
        starts.add(k); k += len(t)
    ctx = [(("" if i in starts else prev[i]) + CTX_SEP + s) for i, s in enumerate(src)]
    systems = {
        "E7 (không ngữ cảnh)": ("E7", [PREFIX + " " + s for s in src]),
        "E9 có ngữ cảnh": ("E9", [PREFIX + " " + c for c in ctx]),
        "E9 không ngữ cảnh": ("E9", [PREFIX + " " + CTX_SEP.strip() + " " + s for s in src]),
    }
    res = {}
    loaded: dict = {}
    for name, (mid, inp) in systems.items():
        if mid not in loaded:
            loaded.clear(); torch.cuda.empty_cache()
            loaded[mid] = load(str(RUNS / mid / "best"))
        hyp = translate(*loaded[mid], inp, beams=4)
        res[name] = hyp
    res["Người dịch (mốc)"] = ref
    out = {"talks": len(talks), "sentences": len(src), "systems": {}}
    for name, hyp in res.items():
        k, per = 0, []
        for t in talks:
            per.append([(en, h) for (en, _), h in zip(t, hyp[k:k + len(t)])]); k += len(t)
        s2, p2 = switches(per, YOU, FORMS2)
        s1, p1 = switches(per, ME, FORMS1)
        row = {"doi_ngoi2_per100": s2, "cap_ngoi2": p2, "doi_ngoi1_per100": s1, "cap_ngoi1": p1}
        if name != "Người dịch (mốc)":
            row["chrf++"] = round(sacrebleu.corpus_chrf(hyp, [ref], word_order=2).score, 2)
            if not a.no_comet:
                row["comet"] = round(comet_scores(src, hyp, ref)[0], 2)
        out["systems"][name] = row
        print(f"{name:22} {row}", flush=True)
    (RUNS / "context_consistency.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    (RUNS / "context_consistency_hyp.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print("XONG", RUNS / "context_consistency.json")


if __name__ == "__main__":
    main()
