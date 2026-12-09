"""Chấm (test) hệ thống dịch Anh → Việt.

    python test.py mt --model training/runs/E7/best --prefix ">>vie<<"   # model dịch trên IWSLT tst2013 + PhoMT test
    python test.py mt --model Helsinki-NLP/opus-mt-en-vi --prefix ">>vie<<" --split dev --limit 300   # thử nhanh
    python test.py a          # Pipeline A (dịch giọng nói trực tiếp) trên PhoST test, 28 bài
    python test.py b          # Pipeline B (chữ trong ảnh) trên bộ ảnh phụ đề test + test_hard
    python test.py c          # Pipeline C (dịch video) trên PhoST test, 28 bài
    python test.py unit       # toàn bộ unit test (pytest) của A, B, C

Chỉ số:
  - model dịch: BLEU, chrF++ (sacrebleu), COMET (Unbabel/wmt22-comet-da, sát đánh giá của người hơn BLEU).
  - A: WER (nhận dạng), BLEU / chrF++ (dịch, cấp bài); thêm --realtime để đo độ trễ thật (chậm: chạy đúng thời lượng âm thanh).
  - B: Precision/Recall phát hiện dòng chữ, CER/WER (OCR), BLEU/chrF++ (dịch), ms/ảnh.
  - C: WER, BLEU/chrF++ (gióng theo câu mẫu), BLEU cấp bài, lệch thời gian phụ đề, RTF.
Quy tắc: chọn cấu hình trên tập dev, tập test chỉ chạy để báo cáo (BAO_CAO_THUC_NGHIEM.md, mục 0).

Môi trường: `mt` cần torch + GPU (training/.venv); `a`, `b`, `c`, `unit` chạy bằng Python có thư viện của app (PYTHON_APP dưới đây).
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON_APP = r"C:\Users\pc\AppData\Local\Programs\Python\Python310\python.exe"   # Python có thư viện engine (sherpa-onnx, ...)
TEST_SETS = {
    "test": {"iwslt": (ROOT / "dataset/iwslt15-en-vi/clean/test.en", ROOT / "dataset/iwslt15-en-vi/clean/test.vi"),
             "phomt": (ROOT / "dataset/PhoMT/detokenization/test/test.en", ROOT / "dataset/PhoMT/detokenization/test/test.vi")},
    "dev": {"iwslt": (ROOT / "dataset/iwslt15-en-vi/clean/dev.en", ROOT / "dataset/iwslt15-en-vi/clean/dev.vi"),
            "phomt": (ROOT / "training/data/phomt_dev_1500/en.txt", ROOT / "training/data/phomt_dev_1500/vi.txt")},
}


def read_lines(path: Path) -> list[str]:
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    return lines[:-1] if lines and lines[-1] == "" else lines


# ---------------------------------------------------------------- model dịch
def test_mt(a) -> None:
    import random
    import sacrebleu
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    dev = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForSeq2SeqLM.from_pretrained(a.model, torch_dtype=torch.float16 if dev == "cuda" else torch.float32)
    model = model.to(dev).eval()
    gen = {"num_beams": 4, "max_new_tokens": 256}
    print(f"Model: {a.model}, thiết bị: {dev}, tiền tố: '{a.prefix}'")

    rows = []
    for name, (pe, pv) in TEST_SETS[a.split].items():
        src, ref = read_lines(pe), read_lines(pv)
        if a.limit:
            src, ref = src[:a.limit], ref[:a.limit]
        t0 = time.time()
        inp = [(a.prefix + " " + s) if a.prefix else s for s in src]
        order = sorted(range(len(inp)), key=lambda i: -len(inp[i]))        # câu dài đi cùng nhau cho nhanh
        hyp = [""] * len(inp)
        with torch.inference_mode():
            for k in range(0, len(order), 64):
                idx = order[k:k + 64]
                enc = tok([inp[i] for i in idx], return_tensors="pt", padding=True, truncation=True, max_length=256).to(dev)
                for i, t in zip(idx, tok.batch_decode(model.generate(**enc, **gen), skip_special_tokens=True)):
                    hyp[i] = t.strip()
        bleu = sacrebleu.corpus_bleu(hyp, [ref]).score
        chrf = sacrebleu.corpus_chrf(hyp, [ref], word_order=2).score
        comet = None
        if not a.no_comet:
            from comet import download_model, load_from_checkpoint
            pick = list(range(len(src)))
            if a.comet_max and len(pick) > a.comet_max:          # PhoMT test 19k câu: chấm COMET trên tập con cố định
                pick = sorted(random.Random(42).sample(pick, a.comet_max))
            cm = load_from_checkpoint(download_model("Unbabel/wmt22-comet-da"))
            o = cm.predict([{"src": src[i], "mt": hyp[i], "ref": ref[i]} for i in pick], batch_size=32,
                           gpus=1 if dev == "cuda" else 0, progress_bar=False, num_workers=0)
            comet = o.system_score * 100
        rows.append((name, len(src), bleu, chrf, comet, time.time() - t0))
        out = ROOT / "training" / "runs" / "test_outputs" / f"{Path(a.model).parent.name or 'model'}_{name}_{a.split}.txt"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(hyp) + "\n", encoding="utf-8")

    print(f"\n| tập ({a.split}) | số câu | BLEU | chrF++ | COMET | thời gian |\n|---|---|---|---|---|---|")
    for name, n, b, c, cm, s in rows:
        print(f"| {name} | {n} | {b:.2f} | {c:.2f} | {'-' if cm is None else f'{cm:.2f}'} | {s:.0f} s |")


# ---------------------------------------------------------------- các pipeline (gọi bộ đo của từng pipeline)
def run(cmd: list[str], cwd: Path) -> None:
    print(">", " ".join(cmd), f"   (trong {cwd.relative_to(ROOT)})", flush=True)
    r = subprocess.run([PYTHON_APP, *cmd], cwd=cwd)
    if r.returncode:
        sys.exit(r.returncode)


def test_a(a) -> None:
    clips = ROOT / "pipeline_a" / "samples" / "phost" / a.split
    if not any(clips.glob("*.wav")):
        run(["tools/fetch_phost.py", "--split", a.split, "--talks", "0"], ROOT / "pipeline_a")
    cmd = ["tools/eval_phost_a.py", "--split", a.split, "--label", f"test.py A ({a.split})"]
    if not a.realtime:
        cmd.append("--fast")                     # chỉ đo chất lượng; --realtime để đo cả độ trễ
    if a.talks:
        cmd += ["--talks", str(a.talks)]
    run(cmd, ROOT / "pipeline_a")


def test_b(a) -> None:
    for split in (a.split, a.split + "_hard"):
        if not (ROOT / "pipeline_b" / "samples" / "hardsub" / split / "labels.jsonl").exists():
            hard = ["--hard"] if split.endswith("_hard") else []
            run(["tools/make_hardsub.py", "--split", a.split, "--n", "200", *hard], ROOT / "pipeline_b")
        run(["tools/eval_ocr.py", "--split", split, "--label", f"test.py B ({split})"], ROOT / "pipeline_b")


def test_c(a) -> None:
    if not any((ROOT / "pipeline_a" / "samples" / "phost" / a.split).glob("*.wav")):
        run(["tools/fetch_phost.py", "--split", a.split, "--talks", "0"], ROOT / "pipeline_a")
    cmd = ["tools/eval_phost.py", "--split", a.split, "--label", f"test.py C ({a.split})"]
    if a.talks:
        cmd += ["--talks", str(a.talks)]
    run(cmd, ROOT / "backend" / "pipeline_c")


def test_unit(_a) -> None:
    for d in ("pipeline_a", "pipeline_b", "backend/pipeline_c"):
        run(["-m", "pytest", "tests", "-q"], ROOT / d)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("mt", help="chấm model dịch")
    p.add_argument("--model", required=True, help="thư mục model (training/runs/<tên>/best) hoặc tên trên Hugging Face")
    p.add_argument("--prefix", default="", help='tiền tố câu nguồn, vd. ">>vie<<" cho Marian (model train kèm token)')
    p.add_argument("--split", choices=["test", "dev"], default="test")
    p.add_argument("--limit", type=int, default=0, help="chỉ chấm N câu đầu (thử nhanh)")
    p.add_argument("--no-comet", action="store_true")
    p.add_argument("--comet-max", type=int, default=2000)
    for name, h in (("a", "Pipeline A"), ("b", "Pipeline B"), ("c", "Pipeline C")):
        q = sub.add_parser(name, help=h)
        q.add_argument("--split", default="test")
        if name in ("a", "c"):
            q.add_argument("--talks", type=int, default=0, help="số bài PhoST (0 = tất cả 28)")
        if name == "a":
            q.add_argument("--realtime", action="store_true", help="phát âm thanh đúng tốc độ thật để đo độ trễ")
    sub.add_parser("unit", help="unit test (pytest)")
    a = ap.parse_args()
    {"mt": test_mt, "a": test_a, "b": test_b, "c": test_c, "unit": test_unit}[a.what](a)


if __name__ == "__main__":
    main()
