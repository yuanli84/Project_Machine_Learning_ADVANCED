"""Thí nghiệm: tự động giữ nguyên tên riêng khi dịch bằng Marian.

Giả thuyết (từ error_analysis.py): Marian "dịch" cả tên riêng ("Citizens Connect" → "Công dân Kết nối", "Bjorn Sundin" →
"dung mạo"), là loại lỗi Marian mắc nhiều nhất so với NLLB (3,0% so với 0,3% câu IWSLT dev). Nếu tự động phát hiện tên riêng
và cho qua cơ chế giữ chỗ của Glossary (đã có trong app), Marian sẽ bớt lỗi này mà vẫn giữ tốc độ.

Không phải từ viết hoa nào cũng nên giữ ("America" → "Mỹ", "Friday" → "thứ Sáu"). Cách chọn dựa trên dữ liệu: thống kê trên
IWSLT train mỗi từ viết hoa giữa câu được người dịch giữ nguyên bao nhiêu %; giữ chỗ cho từ có tỉ lệ ≥ ngưỡng, và từ chưa
gặp bao giờ (tên lạ: người, sản phẩm, tổ chức mới).

  python name_protect.py --ct2 ../../pipeline_a/models/opus-mt-en-vi-ft-ct2 --prefix ">>vie<<"
"""
from __future__ import annotations
import argparse, json, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path

import sacrebleu
from common import read_pair, REPORTS, ROOT
from error_analysis import errors, STOP_CAPS
from ct2_check import prepare

sys.path.insert(0, str(ROOT / "pipeline_a"))
from engine.glossary import Glossary                      # noqa: E402

WORD = re.compile(r"[A-Za-z][A-Za-z0-9'’-]*")


def cap_spans(text: str) -> list[str]:
    """Cụm từ viết hoa liên tiếp không ở đầu câu (bỏ từ ngay sau dấu chấm/hỏi/than/hai chấm/ngoặc kép)."""
    spans, cur, prev_end = [], [], 0
    for m in WORD.finditer(text):
        w, before = m.group(), text[prev_end:m.start()]
        sentence_start = m.start() == 0 or re.search(r'[.!?:"“(]\s*$', text[:m.start()]) is not None
        if w[0].isupper() and not sentence_start and w not in STOP_CAPS:
            if cur and before.strip() == "":
                cur.append(w)
            else:
                if cur:
                    spans.append(" ".join(cur))
                cur = [w]
        else:
            if cur:
                spans.append(" ".join(cur))
            cur = []
        prev_end = m.end()
    if cur:
        spans.append(" ".join(cur))
    return spans


def keep_stats(limit: int = 0) -> dict[str, tuple[int, int]]:
    """Mỗi từ viết hoa giữa câu trong IWSLT train: (số lần gặp, số lần bản dịch mẫu giữ nguyên)."""
    en, vi = read_pair("iwslt_train")
    st: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for e, v in zip(en[:limit or None], vi[:limit or None]):
        for span in cap_spans(e):
            for w in span.split():
                st[w][0] += 1
                st[w][1] += w in v
    return {w: (n, k) for w, (n, k) in st.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ct2", required=True)
    ap.add_argument("--prefix", default="")
    ap.add_argument("--sets", nargs="+", default=["iwslt_dev", "phomt_dev_1500"])
    ap.add_argument("--min-keep", type=float, default=0.5)
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    import ctranslate2
    from transformers import AutoTokenizer
    tr = ctranslate2.Translator(a.ct2, device="cpu", compute_type="int8", intra_threads=8)
    tok = AutoTokenizer.from_pretrained(a.ct2)

    def mt(text: str) -> str:
        s = (a.prefix + " " if a.prefix else "") + prepare(text)
        r = tr.translate_batch([tok.convert_ids_to_tokens(tok.encode(s))], beam_size=4, max_decoding_length=256,
                               repetition_penalty=1.1)[0].hypotheses[0]
        return tok.decode(tok.convert_tokens_to_ids(r), skip_special_tokens=True).strip()

    t0 = time.time()
    st = keep_stats()
    print(f"thống kê {len(st)} từ viết hoa trên IWSLT train ({time.time() - t0:.0f} s)", flush=True)

    def protect(span: str) -> bool:
        ws = span.split()
        rates = [st[w][1] / st[w][0] for w in ws if w in st and st[w][0] >= 2]
        if not rates:
            return True                                   # tên chưa gặp (hoặc gặp 1 lần): giữ nguyên
        return sum(rates) / len(rates) >= a.min_keep

    out = {"label": a.label, "min_keep": a.min_keep, "results": {}}
    g = Glossary()
    for name in a.sets:
        src, ref = read_pair(name)
        res = {}
        for variant in ("thường", "giữ tên riêng"):
            hyp, n_prot = [], 0
            t0 = time.time()
            for s in src:
                spans = [sp for sp in cap_spans(s) if protect(sp)] if variant != "thường" else []
                if spans:
                    n_prot += 1
                    g.set_entries([{"from": sp, "to": sp} for sp in spans])
                    hyp.append(g.translate(s, mt))
                else:
                    hyp.append(mt(s))
            err = sum("ten_rieng" in errors(s, h, r) for s, h, r in zip(src, hyp, ref))
            res[variant] = {"bleu": round(sacrebleu.corpus_bleu(hyp, [ref]).score, 2),
                            "chrf": round(sacrebleu.corpus_chrf(hyp, [ref], word_order=2).score, 2),
                            "ten_rieng_pct": round(100 * err / len(src), 2), "cau_duoc_giu_cho": n_prot,
                            "sec": round(time.time() - t0)}
            print(f"[{a.label}] {name} | {variant}: {res[variant]}", flush=True)
            (REPORTS / f"name_protect_{name}_{'protect' if spans or variant != 'thường' else 'plain'}.txt").write_text(
                "\n".join(hyp), encoding="utf-8")
        out["results"][name] = res
    with (REPORTS / "name_protect.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
