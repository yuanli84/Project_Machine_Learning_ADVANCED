"""Tải model dịch Marian gốc (Helsinki-NLP/opus-mt-en-vi) từ Hugging Face rồi convert sang CTranslate2 INT8.

  python tools/convert_mt.py

Cả ba pipeline dùng chung bản này (chỉ cần convert ở một pipeline, các pipeline khác tự tìm sang).
Cần: pip install transformers torch sentencepiece sacremoses
"""
import argparse, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME, OUT = "Helsinki-NLP/opus-mt-en-vi", ROOT / "models" / "opus-mt-en-vi-ct2"

ap = argparse.ArgumentParser()
ap.add_argument("--kind", choices=["marian"], default="marian", help="(giữ cho tương thích; chỉ còn Marian)")
ap.parse_args()
if (OUT / "model.bin").exists():
    print("đã có:", OUT); sys.exit(0)
subprocess.check_call([sys.executable, "-m", "ctranslate2.converters.transformers", "--model", NAME, "--output_dir", str(OUT),
                       "--quantization", "int8"])
from transformers import AutoTokenizer   # noqa: E402
AutoTokenizer.from_pretrained(NAME).save_pretrained(str(OUT))   # tokenizer đi kèm, chạy offline
print("xong:", OUT)
