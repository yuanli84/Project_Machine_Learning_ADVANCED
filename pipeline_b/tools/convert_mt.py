"""Tải model dịch từ HuggingFace rồi convert sang CTranslate2 INT8.

  python tools/convert_mt.py --kind marian
  python tools/convert_mt.py --kind nllb

Cần: pip install transformers torch sentencepiece sacremoses
"""
import argparse, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = {
    "marian": ("Helsinki-NLP/opus-mt-en-vi", ROOT / "models" / "opus-mt-en-vi-ct2"),
    "nllb": ("facebook/nllb-200-distilled-600M", ROOT / "models" / "nllb-600m-ct2"),
}

ap = argparse.ArgumentParser()
ap.add_argument("--kind", choices=MODELS, default="marian")
a = ap.parse_args()
name, out = MODELS[a.kind]
if out.exists():
    print("đã có:", out); sys.exit(0)
subprocess.check_call(["ct2-transformers-converter", "--model", name, "--output_dir", str(out),
                       "--quantization", "int8"])
print("xong:", out)
