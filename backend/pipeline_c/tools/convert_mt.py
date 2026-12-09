"""Tải model dịch Marian gốc (Helsinki-NLP/opus-mt-en-vi) từ Hugging Face rồi convert sang CTranslate2 INT8.

  python tools/convert_mt.py

App dùng bản Marian đã finetune nếu có (models/opus-mt-en-vi-ft-ct2, tạo bằng training/scripts/deploy_mt.py hoặc
quy_trinh/08_trien_khai.py); bản gốc này là phương án dự phòng.
Cần: pip install transformers torch sentencepiece sacremoses
"""
import argparse, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME, OUT = "Helsinki-NLP/opus-mt-en-vi", ROOT / "models" / "opus-mt-en-vi-ct2"

ap = argparse.ArgumentParser()
ap.add_argument("--kind", choices=["marian"], default="marian", help="(giữ cho tương thích; chỉ còn Marian)")
ap.parse_args()
if OUT.exists():
    print("đã có:", OUT); sys.exit(0)
subprocess.check_call([sys.executable, "-m", "ctranslate2.converters.transformers", "--model", NAME, "--output_dir", str(OUT),
                       "--quantization", "int8"])
print("xong:", OUT)
