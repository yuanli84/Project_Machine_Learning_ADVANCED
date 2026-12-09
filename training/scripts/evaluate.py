"""Chấm một model trên các tập dev/test: BLEU, chrF++ (sacrebleu), COMET (Unbabel/wmt22-comet-da).

- Dịch bằng beam 4 (giống app), lưu bản dịch vào training/runs/<id>/hyp_<tập>.txt
- Chấm riêng phần câu trùng / không trùng với train (cờ từ Bước 0) -> dòng "<tập>[trung]" và "<tập>[khong_trung]"
- Xuất 50 câu dịch kém nhất (theo COMET từng câu, hoặc chrF nếu không chạy COMET) vào training/reports/<id>_worst_<tập>.md
- Ghi mỗi tập một dòng vào training/results.csv

Ví dụ:
  python evaluate.py --id E0 --model Helsinki-NLP/opus-mt-en-vi --comet
  python evaluate.py --id E2 --model ../runs/E2/best --sets iwslt_test phomt_test --comet
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import sacrebleu
import torch

from common import SETS, DATA, RUNS, REPORTS, read_pair, read_lines, write_lines, append_result

CTX_SEP = " ||| "   # E7: "câu trước ||| câu hiện tại"


def load(model_path: str):
    if "nllb" in str(model_path).lower() or (Path(model_path) / "sentencepiece.bpe.model").exists():
        from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
        tok = AutoTokenizer.from_pretrained(model_path, src_lang="eng_Latn", tgt_lang="vie_Latn")
        model = AutoModelForSeq2SeqLM.from_pretrained(model_path, torch_dtype=torch.float16).to("cuda").eval()
        model.generation_config.forced_bos_token_id = tok.convert_tokens_to_ids("vie_Latn")
        return tok, model
    from transformers import MarianMTModel, MarianTokenizer
    tok = MarianTokenizer.from_pretrained(model_path)
    model = MarianMTModel.from_pretrained(model_path).to("cuda").eval()
    return tok, model


@torch.inference_mode()
def translate(tok, model, src: list[str], beams: int = 4, batch: int = 64, max_len: int = 256) -> list[str]:
    order = sorted(range(len(src)), key=lambda i: -len(src[i]))       # gom câu dài gần nhau cho nhanh
    out = [""] * len(src)
    for k in range(0, len(order), batch):
        idx = order[k:k + batch]
        enc = tok([src[i] for i in idx], return_tensors="pt", padding=True, truncation=True, max_length=256).to("cuda")
        gen = model.generate(**enc, num_beams=beams, max_new_tokens=max_len)
        for i, t in zip(idx, tok.batch_decode(gen, skip_special_tokens=True)):
            out[i] = t.strip()
    return out


def with_context(src: list[str]) -> list[str]:
    return [(src[i - 1] if i else "") + CTX_SEP + s for i, s in enumerate(src)]


def noisy(s: str) -> str:
    """E6: giả lập đầu ra ASR lỗi: viết thường, bỏ dấu câu (giữ dấu nháy trong từ như don't)."""
    import re
    s = s.lower()
    s = re.sub(r"[^\w\s']", " ", s)
    s = re.sub(r"(?<!\w)'|'(?!\w)", " ", s)
    return " ".join(s.split())


def scores(hyp: list[str], ref: list[str]) -> tuple[float, float]:
    return (sacrebleu.corpus_bleu(hyp, [ref]).score, sacrebleu.corpus_chrf(hyp, [ref], word_order=2).score)


_comet = None


def comet_scores(src, hyp, ref) -> tuple[float, list[float]]:
    global _comet
    from comet import download_model, load_from_checkpoint
    if _comet is None:
        _comet = load_from_checkpoint(download_model("Unbabel/wmt22-comet-da"))
    data = [{"src": s, "mt": h, "ref": r} for s, h, r in zip(src, hyp, ref)]
    o = _comet.predict(data, batch_size=32, gpus=1, progress_bar=False, num_workers=0)
    return float(o.system_score) * 100, [float(x) for x in o.scores]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--changed-vs", default="")
    ap.add_argument("--sets", nargs="+", default=["iwslt_dev", "phomt_dev_1500"])
    ap.add_argument("--comet", action="store_true")
    ap.add_argument("--noisy", action="store_true", help="thêm bản dev nhiễu kiểu ASR (E6)")
    ap.add_argument("--context", action="store_true", help="đưa câu trước làm ngữ cảnh (E7)")
    ap.add_argument("--note", default="")
    ap.add_argument("--src-prefix", default="", help='thêm vào đầu mỗi câu nguồn, vd. ">>vie<<" (token đích của Marian, app A/B dùng)')
    ap.add_argument("--comet-max", type=int, default=0, help="chỉ chấm COMET trên tập con cố định N câu (seed 42)")
    a = ap.parse_args()

    tok, model = load(a.model)
    run_dir = RUNS / a.id
    run_dir.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    jobs = [(name, False) for name in a.sets] + ([(name, True) for name in a.sets if name.startswith("iwslt")] if a.noisy else [])
    summary = {}
    for name, is_noisy in jobs:
        src, ref = read_pair(name)
        label = name + ("_noisy" if is_noisy else "")
        inp = [noisy(s) for s in src] if is_noisy else src
        if a.context:
            inp = with_context(inp)
        if a.src_prefix:
            inp = [a.src_prefix + " " + s for s in inp]
        hyp = translate(tok, model, inp)
        write_lines(run_dir / f"hyp_{label}.txt", hyp)
        bleu, chrf = scores(hyp, ref)
        comet, seg = None, None
        if a.comet and a.comet_max and len(src) > a.comet_max:
            import random
            sub = sorted(random.Random(42).sample(range(len(src)), a.comet_max))
            comet, _ = comet_scores([src[i] for i in sub], [hyp[i] for i in sub], [ref[i] for i in sub])
            a_note_sub = f"COMET trên {a.comet_max} câu chọn ngẫu nhiên (seed 42)"
        elif a.comet:
            comet, seg = comet_scores(src, hyp, ref)
        row = {"id": a.id, "changed_vs": a.changed_vs, "model": a.model, "eval_set": label, "n": len(src),
               "bleu": f"{bleu:.2f}", "chrf2": f"{chrf:.2f}", "comet": f"{comet:.2f}" if comet is not None else "",
               "note": a.note + (f"; {a_note_sub}" if a.comet and a.comet_max and len(src) > a.comet_max else "")}
        append_result(row)
        summary[label] = row
        print(f"{a.id} {label}: BLEU {bleu:.2f} chrF++ {chrf:.2f}" + (f" COMET {comet:.2f}" if comet is not None else ""), flush=True)

        # phần trùng / không trùng với train (cờ từ Bước 0)
        flags_p = DATA / "overlap" / f"{name}.flags"
        if flags_p.exists() and not is_noisy:
            flags = read_lines(flags_p)
            for part, want in (("trung", "1"), ("khong_trung", "0")):
                ii = [i for i, f in enumerate(flags) if f == want]
                b, c = scores([hyp[i] for i in ii], [ref[i] for i in ii])
                cm = sum(seg[i] for i in ii) / len(ii) * 100 if seg else None
                r2 = {**row, "eval_set": f"{label}[{part}]", "n": len(ii), "bleu": f"{b:.2f}", "chrf2": f"{c:.2f}",
                      "comet": f"{cm:.2f}" if cm is not None else ""}
                append_result(r2)
                summary[r2["eval_set"]] = r2
                print(f"   {part}: n={len(ii)} BLEU {b:.2f} chrF++ {c:.2f}" + (f" COMET {cm:.2f}" if cm is not None else ""))

        # 50 câu kém nhất để xem loại lỗi
        per = seg if seg else [sacrebleu.sentence_chrf(h, [r], word_order=2).score / 100 for h, r in zip(hyp, ref)]
        worst = sorted(range(len(src)), key=lambda i: per[i])[:50]
        md = [f"# {a.id}: 50 câu dịch kém nhất trên {label} (theo {'COMET' if seg else 'chrF++'} từng câu)", "",
              "| # | Điểm | EN | Tham chiếu | Model dịch | Loại lỗi |", "|---|---|---|---|---|---|"]
        for k, i in enumerate(worst, 1):
            cell = lambda s: s.replace("|", "\\|")
            md.append(f"| {k} | {per[i]:.2f} | {cell(inp[i])} | {cell(ref[i])} | {cell(hyp[i])} |  |")
        (REPORTS / f"{a.id}_worst_{label}.md").write_text("\n".join(md), encoding="utf-8")
    (run_dir / f"eval_{'_'.join(a.sets)}{'_noisy' if a.noisy else ''}.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
