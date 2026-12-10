"""Tải Marian GỐC Helsinki-NLP/opus-mt-en-vi từ Hugging Face rồi convert sang CTranslate2 INT8 (kèm tokenizer).

  python tools/convert_mt.py
Cần (chỉ lúc convert): pip install torch transformers sentencepiece sacremoses

Kết quả models/opus-mt-en-vi-ct2/ (~75 MB) dùng chung cho cả ba pipeline (B và C tự tìm sang đây nếu chưa có riêng).
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME, OUT = "Helsinki-NLP/opus-mt-en-vi", ROOT / "models" / "opus-mt-en-vi-ct2"

ap = argparse.ArgumentParser()
ap.add_argument("--kind", choices=["marian"], default="marian", help="(giữ cho tương thích; chỉ có Marian)")
ap.parse_args()
if (OUT / "model.bin").exists():
    print("đã có:", OUT)
    sys.exit(0)
subprocess.check_call([sys.executable, "-m", "ctranslate2.converters.transformers", "--model", NAME,
                       "--output_dir", str(OUT), "--quantization", "int8", "--force"])
from transformers import AutoTokenizer   # noqa: E402
AutoTokenizer.from_pretrained(NAME).save_pretrained(str(OUT))   # để chạy offline, không cần tải tokenizer lần nữa
print("xong:", OUT)
