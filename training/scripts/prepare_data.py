"""Tạo dữ liệu train cho từng lần thử nghiệm. Mỗi bộ là một thư mục có en.txt, vi.txt, idx.txt (số dòng gốc).

  e1: IWSLT train + PhoMT 500k, không lọc gì
  e2: e1 bỏ mọi cặp có EN hoặc VI (chuẩn hoá) trùng với câu dev/test (danh sách từ Bước 0)
  e3: e2 bỏ thêm: cặp lặp, cặp EN = VI, > 128 token mỗi bên, tỉ lệ ký tự VI/EN ngoài ngưỡng Bước 0
  e6: <bộ gốc> + nhiễu kiểu ASR (viết thường, bỏ dấu câu) cho 30% câu EN, chọn ngẫu nhiên seed 42
  e7: IWSLT dạng "câu trước ||| câu hiện tại" (câu trước lấy theo thứ tự gốc của file IWSLT)

Chạy: python prepare_data.py e1 e2 e3        |   python prepare_data.py e6 --base e3   |   python prepare_data.py e7 --base e3
"""
from __future__ import annotations
import argparse
import json
import random
from collections import Counter

from common import DATA, REPORTS, SEED, BASE_MODEL, read_pair, read_lines, write_lines, norm

PARTS = {"iwslt": "iwslt_train", "phomt": "phomt_train_500k"}


def save(dirname: str, part: str, en, vi, idx) -> None:
    d = DATA / dirname / part
    write_lines(d / "en.txt", en); write_lines(d / "vi.txt", vi); write_lines(d / "idx.txt", [str(i) for i in idx])


def load(dirname: str, part: str):
    d = DATA / dirname / part
    en, vi = read_pair((d / "en.txt", d / "vi.txt"))
    return en, vi, [int(x) for x in read_lines(d / "idx.txt")]


def e1() -> dict:
    st = {}
    for part, name in PARTS.items():
        en, vi = read_pair(name)
        save("e1", part, en, vi, range(len(en)))
        st[part] = len(en)
    return st


def e2() -> dict:
    rm_en = set(read_lines(DATA / "overlap" / "remove_en.txt"))
    rm_vi = set(read_lines(DATA / "overlap" / "remove_vi.txt"))
    st = {}
    for part in PARTS:
        en, vi, idx = load("e1", part)
        keep = [i for i in range(len(en)) if norm(en[i]) not in rm_en and norm(vi[i]) not in rm_vi]
        save("e2", part, [en[i] for i in keep], [vi[i] for i in keep], [idx[i] for i in keep])
        st[part] = {"before": len(en), "after": len(keep), "removed": len(en) - len(keep)}
    return st


def e3() -> dict:
    from transformers import MarianTokenizer
    tok = MarianTokenizer.from_pretrained(BASE_MODEL)
    th = json.loads((DATA / "step0.json").read_text(encoding="utf-8"))["e3_thresholds"]
    lo, hi, mx = th["ratio_low"], th["ratio_high"], th["max_tokens"]
    rng = random.Random(SEED)
    st, examples = {}, {}
    for part in PARTS:
        en, vi, idx = load("e2", part)
        te = [len(x) for x in tok(en)["input_ids"]]
        tv = [len(x) for x in tok(text_target=vi)["input_ids"]]
        seen, keep, why = set(), [], Counter()
        for i in range(len(en)):
            r = (len(vi[i]) + 1) / (len(en[i]) + 1)
            reason = None
            if not en[i].strip() or not vi[i].strip():
                reason = "rỗng"
            elif (en[i], vi[i]) in seen:
                reason = "lặp"
            elif norm(en[i]) == norm(vi[i]):
                reason = "EN = VI"
            elif te[i] > mx or tv[i] > mx:
                reason = f"> {mx} token"
            elif not lo <= r <= hi:
                reason = "tỉ lệ độ dài bất thường"
            seen.add((en[i], vi[i]))
            if reason:
                why[reason] += 1
                examples.setdefault(reason, []).append((part, en[i], vi[i]))
            else:
                keep.append(i)
        save("e3", part, [en[i] for i in keep], [vi[i] for i in keep], [idx[i] for i in keep])
        st[part] = {"before": len(en), "after": len(keep), "removed": dict(why)}
    md = ["# E3: ví dụ cặp câu bị loại", ""]
    for reason, ex in examples.items():
        md += [f"## {reason} ({len(ex):,} cặp)", ""]
        for part, a, b in rng.sample(ex, min(8, len(ex))):
            md.append(f"- [{part}] EN: {a[:300]}\n  VI: {b[:300]}")
        md.append("")
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "e3_removed_examples.md").write_text("\n".join(md), encoding="utf-8")
    return st


def e6(base: str, frac: float = 0.3) -> dict:
    from evaluate import noisy
    rng = random.Random(SEED)
    st = {}
    for part in PARTS:
        en, vi, idx = load(base, part)
        pick = set(rng.sample(range(len(en)), int(len(en) * frac)))
        save(f"e6_{base}", part, [noisy(s) if i in pick else s for i, s in enumerate(en)], vi, idx)
        st[part] = {"pairs": len(en), "noisy": len(pick)}
    return st


def e7(base: str) -> dict:
    from evaluate import CTX_SEP
    full_en, _ = read_pair("iwslt_train")
    en, vi, idx = load(base, "iwslt")
    ctx = [(full_en[i - 1] if i > 0 else "") + CTX_SEP + s for i, s in zip(idx, en)]
    save(f"e7_{base}", "iwslt_ctx", ctx, vi, idx)
    return {"iwslt_ctx": len(ctx)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("steps", nargs="+", choices=["e1", "e2", "e3", "e6", "e7"])
    ap.add_argument("--base", default="e3")
    a = ap.parse_args()
    stats_p = DATA / "prepare_stats.json"
    stats = json.loads(stats_p.read_text(encoding="utf-8")) if stats_p.exists() else {}
    for s in a.steps:
        r = {"e1": e1, "e2": e2, "e3": e3}[s]() if s in ("e1", "e2", "e3") else {"e6": e6, "e7": e7}[s](a.base)
        key = s if s in ("e1", "e2", "e3") else f"{s}_{a.base}"
        stats[key] = r
        print(key, json.dumps(r, ensure_ascii=False))
    stats_p.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
