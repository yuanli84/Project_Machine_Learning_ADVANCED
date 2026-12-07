"""Bước 0: phân tích dữ liệu (chưa train).

Kết quả:
  training/reports/step0.md          báo cáo (bảng số liệu + ví dụ), đưa thẳng vào báo cáo đồ án
  training/reports/step0_*.png       biểu đồ độ dài câu và tỉ lệ độ dài
  training/data/overlap/             danh sách câu dev/test trùng với train (dùng cho E2)
  training/data/step0.json           số liệu thô + ngưỡng lọc cho E3

Chạy: training/.venv/Scripts/python training/scripts/step0_analyze.py
"""
from __future__ import annotations
import json
import random
from collections import Counter

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from common import SETS, DATA, REPORTS, SEED, BASE_MODEL, read_pair, norm, write_lines

TRAIN = ("iwslt_train", "phomt_train_500k")
EVAL = ("iwslt_dev", "iwslt_test", "phomt_dev_1500", "phomt_dev_full", "phomt_test")
MAX_TOKENS = 128


def pct(a, q):
    return float(np.percentile(a, q))


def main() -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    data = {name: read_pair(name) for name in TRAIN + EVAL}
    out: dict = {"sets": {}}
    md: list[str] = ["# Bước 0: phân tích dữ liệu", ""]

    # ---- 1. Số câu, độ dài (số từ) ----
    md += ["## 1. Số cặp câu và độ dài (số từ)", "",
           "| Bộ | Số cặp | EN TB | EN p95 | EN max | VI TB | VI p95 | VI max |", "|---|---|---|---|---|---|---|---|"]
    for name, (en, vi) in data.items():
        le = np.array([len(s.split()) for s in en]); lv = np.array([len(s.split()) for s in vi])
        st = {"pairs": len(en), "en_mean": float(le.mean()), "en_p95": pct(le, 95), "en_max": int(le.max()),
              "vi_mean": float(lv.mean()), "vi_p95": pct(lv, 95), "vi_max": int(lv.max()),
              "empty": int(sum(1 for a, b in zip(en, vi) if not a.strip() or not b.strip()))}
        out["sets"][name] = st
        md.append(f"| {name} | {len(en):,} | {st['en_mean']:.1f} | {st['en_p95']:.0f} | {st['en_max']} | "
                  f"{st['vi_mean']:.1f} | {st['vi_p95']:.0f} | {st['vi_max']} |")

    # ---- 2. Độ dài theo token Marian (giới hạn 128) ----
    from transformers import MarianTokenizer
    tok = MarianTokenizer.from_pretrained(BASE_MODEL)
    md += ["", f"## 2. Độ dài theo token của tokenizer Marian (giới hạn {MAX_TOKENS})", "",
           "| Bộ | EN p95 | EN max | EN > 128 | VI p95 | VI max | VI > 128 |", "|---|---|---|---|---|---|---|"]
    tok_lens = {}
    for name in TRAIN + ("iwslt_dev", "phomt_dev_1500"):
        en, vi = data[name]
        te = np.array([len(x) for x in tok(en, add_special_tokens=True)["input_ids"]])
        tv = np.array([len(x) for x in tok(text_target=vi, add_special_tokens=True)["input_ids"]])
        tok_lens[name] = (te, tv)
        s = out["sets"][name]
        s.update(tok_en_p95=pct(te, 95), tok_en_max=int(te.max()), tok_en_over=int((te > MAX_TOKENS).sum()),
                 tok_vi_p95=pct(tv, 95), tok_vi_max=int(tv.max()), tok_vi_over=int((tv > MAX_TOKENS).sum()))
        md.append(f"| {name} | {s['tok_en_p95']:.0f} | {s['tok_en_max']} | {s['tok_en_over']:,} | "
                  f"{s['tok_vi_p95']:.0f} | {s['tok_vi_max']} | {s['tok_vi_over']:,} |")

    # ---- 3. Trùng dev/test với train ----
    tr_en, tr_vi = [], []
    for name in TRAIN:
        tr_en += data[name][0]; tr_vi += data[name][1]
    exact_pair = set(zip(tr_en, tr_vi))
    n_en = set(map(norm, tr_en)); n_vi = set(map(norm, tr_vi)); n_pair = set(zip(map(norm, tr_en), map(norm, tr_vi)))
    md += ["", "## 3. Câu dev/test trùng với train (IWSLT train + PhoMT 500k)", "",
           "Chuẩn hoá = viết thường, bỏ dấu câu, gộp khoảng trắng. \"EN hoặc VI\" là tiêu chí dùng để xoá ở E2.", "",
           "| Bộ | Số câu | Trùng cặp tuyệt đối | Trùng cặp (chuẩn hoá) | Trùng EN (chuẩn hoá) | Trùng VI (chuẩn hoá) | EN hoặc VI | trong đó câu ≥ 5 từ |",
           "|---|---|---|---|---|---|---|---|"]
    remove_en, remove_vi = set(), set()
    out["overlap"] = {}
    for name in EVAL:
        en, vi = data[name]
        ne, nv = [norm(x) for x in en], [norm(x) for x in vi]
        hit = [a in n_en or b in n_vi for a, b in zip(ne, nv)]
        long_hit = sum(h and len(x.split()) >= 5 for h, x in zip(hit, en))
        o = {"n": len(en), "exact_pair": sum((a, b) in exact_pair for a, b in zip(en, vi)),
             "norm_pair": sum((a, b) in n_pair for a, b in zip(ne, nv)), "norm_en": sum(a in n_en for a in ne),
             "norm_vi": sum(b in n_vi for b in nv), "en_or_vi": sum(hit), "en_or_vi_ge5": long_hit}
        out["overlap"][name] = o
        md.append(f"| {name} | {o['n']:,} | {o['exact_pair']} | {o['norm_pair']} | {o['norm_en']} | {o['norm_vi']} | "
                  f"{o['en_or_vi']} ({o['en_or_vi'] / o['n']:.1%}) | {o['en_or_vi_ge5']} |")
        # đánh dấu từng câu dev là trùng / không trùng (để E2 chấm riêng hai phần)
        write_lines(DATA / "overlap" / f"{name}.flags", ["1" if h else "0" for h in hit])
        if name != "phomt_dev_full":
            remove_en.update(ne); remove_vi.update(nv)
    # E2 xoá khỏi train mọi cặp có EN hoặc VI (chuẩn hoá) trùng với bất kỳ câu dev/test nào đang dùng.
    write_lines(DATA / "overlap" / "remove_en.txt", sorted(remove_en))
    write_lines(DATA / "overlap" / "remove_vi.txt", sorted(remove_vi))
    hit_train = sum(1 for a, b in zip(tr_en, tr_vi) if norm(a) in remove_en or norm(b) in remove_vi)
    out["train_pairs_to_remove_e2"] = hit_train
    md += ["", f"Số cặp train sẽ bị xoá ở E2 (EN hoặc VI trùng với dev/test): **{hit_train:,}** / {len(tr_en):,}."]
    md += ["", "Ví dụ câu dev IWSLT trùng với train (≥ 5 từ):", ""]
    en, vi = data["iwslt_dev"]
    ex = [x for x in en if len(x.split()) >= 5 and norm(x) in n_en]
    md += [f"- {x}" for x in ex[:8]]

    # ---- 4. Lặp trong train, tỉ lệ độ dài bất thường ----
    md += ["", "## 4. Chất lượng train", ""]
    out["train_quality"] = {}
    ratios_all = {}
    for name in TRAIN:
        en, vi = data[name]
        c = Counter(zip(en, vi))
        dup = sum(v - 1 for v in c.values() if v > 1)
        same = sum(1 for a, b in zip(en, vi) if norm(a) == norm(b) and a.strip())
        r = np.array([(len(b) + 1) / (len(a) + 1) for a, b in zip(en, vi)])   # tỉ lệ ký tự VI/EN
        ratios_all[name] = r
        q = {"dup_pairs": dup, "src_eq_tgt": same, "ratio_p0.5": pct(r, 0.5), "ratio_p1": pct(r, 1),
             "ratio_p50": pct(r, 50), "ratio_p99": pct(r, 99), "ratio_p99.5": pct(r, 99.5)}
        out["train_quality"][name] = q
        md += [f"**{name}**: cặp lặp (thừa) {dup:,}; EN = VI (chưa dịch) {same:,}; tỉ lệ ký tự VI/EN: "
               f"p0.5 {q['ratio_p0.5']:.2f}, p1 {q['ratio_p1']:.2f}, trung vị {q['ratio_p50']:.2f}, "
               f"p99 {q['ratio_p99']:.2f}, p99.5 {q['ratio_p99.5']:.2f}", ""]
    # Ngưỡng cho E3: lấy theo phân vị trên toàn bộ train đã gộp.
    r = np.concatenate(list(ratios_all.values()))
    lo, hi = pct(r, 0.5), pct(r, 99.5)
    out["e3_thresholds"] = {"ratio_low": round(lo, 3), "ratio_high": round(hi, 3), "max_tokens": MAX_TOKENS,
                            "min_chars": 1}
    md += [f"Ngưỡng đề xuất cho E3: tỉ lệ ký tự VI/EN trong [{lo:.2f}, {hi:.2f}] (phân vị 0,5% và 99,5%), "
           f"≤ {MAX_TOKENS} token mỗi bên, bỏ cặp lặp và cặp EN = VI.", ""]
    md += ["Ví dụ cặp có tỉ lệ độ dài bất thường (sẽ bị loại ở E3):", ""]
    en, vi = data["phomt_train_500k"]; rr = ratios_all["phomt_train_500k"]
    bad = [i for i in range(len(en)) if (rr[i] < lo or rr[i] > hi) and 3 <= len(en[i].split()) <= 30]
    for i in rng.sample(bad, min(8, len(bad))):
        md.append(f"- EN: {en[i]}\n  VI: {vi[i]}")

    # ---- 5. Ví dụ ngẫu nhiên ----
    md += ["", "## 5. Ví dụ ngẫu nhiên (văn nói IWSLT và văn viết PhoMT)", ""]
    for name in ("iwslt_train", "phomt_train_500k"):
        en, vi = data[name]
        md += [f"**{name}**", ""]
        for i in rng.sample(range(len(en)), 6):
            md.append(f"- EN: {en[i]}\n  VI: {vi[i]}")
        md.append("")

    # ---- Biểu đồ ----
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for name in TRAIN:
        te, _ = tok_lens[name]
        ax[0].hist(np.clip(te, 0, 160), bins=80, alpha=0.6, density=True, label=name)
        ax[1].hist(np.clip(ratios_all[name], 0, 4), bins=120, alpha=0.6, density=True, label=name)
    ax[0].axvline(MAX_TOKENS, color="k", ls="--", lw=1); ax[0].set_title("Độ dài câu EN (token Marian)")
    ax[1].axvline(lo, color="k", ls="--", lw=1); ax[1].axvline(hi, color="k", ls="--", lw=1)
    ax[1].set_title("Tỉ lệ ký tự VI/EN"); ax[0].legend(); ax[1].legend()
    fig.tight_layout(); fig.savefig(REPORTS / "step0_lengths.png", dpi=120)
    md += ["![Độ dài và tỉ lệ độ dài](step0_lengths.png)", ""]

    (REPORTS / "step0.md").write_text("\n".join(md), encoding="utf-8")
    (DATA / "step0.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
