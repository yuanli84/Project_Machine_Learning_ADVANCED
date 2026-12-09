"""Chấm model dịch ở đúng dạng app dùng (CTranslate2 INT8, CPU, beam 4) trên dev, có và không có token đích ">>vie<<".

Vì sao: (1) app chạy bản INT8 đã convert, có thể lệch một chút so với bản PyTorch chấm lúc train; (2) Pipeline A và B thêm
">>vie<<" vào đầu câu (giúp Marian gốc), nhưng lúc finetune không có token này, nên phải đo lại với model đã finetune.

  python ct2_check.py --ct2 ../../pipeline_a/models/opus-mt-en-vi-ct2 --tok Helsinki-NLP/opus-mt-en-vi --label "Marian gốc"
  python ct2_check.py --ct2 ../runs/E4c/ct2 --tok ../runs/E4c/best --label E4c
  python ct2_check.py --ct2 ../runs/N1/ct2 --tok ../runs/N1/best --nllb --label N1
"""
from __future__ import annotations
import argparse, json, time
from pathlib import Path

import sacrebleu
from common import read_pair, REPORTS


def prepare(text: str) -> str:            # giống engine/translate.py của app
    text = " ".join(text.split())
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    if not text.endswith((".", "?", "!", "…")):
        text += "."
    return text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ct2", required=True)
    ap.add_argument("--tok", required=True)
    ap.add_argument("--nllb", action="store_true")
    ap.add_argument("--sets", nargs="+", default=["iwslt_dev", "phomt_dev_1500"])
    ap.add_argument("--label", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--beam", type=int, default=4)
    ap.add_argument("--prefix", choices=["both", "none", "token"], default="both", help="Marian: chấm có/không token")
    a = ap.parse_args()

    import ctranslate2
    from transformers import AutoTokenizer
    tr = ctranslate2.Translator(a.ct2, device="cpu", compute_type="int8", intra_threads=8)
    tok = AutoTokenizer.from_pretrained(a.tok, src_lang="eng_Latn") if a.nllb else AutoTokenizer.from_pretrained(a.tok)
    variants = [("nllb", "")] if a.nllb else [("không token", ""), (">>vie<<", ">>vie<<")]
    if not a.nllb and a.prefix != "both":
        variants = [variants[0 if a.prefix == "none" else 1]]
    out = {"label": a.label, "ct2": a.ct2, "results": {}}
    for name in a.sets:
        src, ref = read_pair(name)
        if a.limit:
            src, ref = src[:a.limit], ref[:a.limit]
        for vname, token in variants:
            if token and token not in tok.get_vocab():
                continue
            t0 = time.time()
            batch = [tok.convert_ids_to_tokens(tok.encode((token + " " if token else "") + prepare(s))) for s in src]
            res = tr.translate_batch(batch, beam_size=a.beam, max_decoding_length=256, repetition_penalty=1.1,
                                     target_prefix=[["vie_Latn"]] * len(batch) if a.nllb else None, max_batch_size=32)
            hyp = []
            for r in res:
                toks = r.hypotheses[0][1:] if a.nllb else r.hypotheses[0]
                hyp.append(tok.decode(tok.convert_tokens_to_ids(toks), skip_special_tokens=True).strip())
            secs = time.time() - t0
            b = sacrebleu.corpus_bleu(hyp, [ref]).score
            c = sacrebleu.corpus_chrf(hyp, [ref], word_order=2).score
            out["beam"] = a.beam
            out["results"][f"{name} | {vname}"] = {"bleu": round(b, 2), "chrf": round(c, 2), "sec": round(secs, 1), "n": len(src)}
            print(f"[{a.label} beam {a.beam}] {name} | {vname}: BLEU {b:.2f}, chrF++ {c:.2f}, {secs:.0f} s ({len(src)} câu, CPU INT8)", flush=True)
    p = REPORTS / "ct2_check.jsonl"
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
