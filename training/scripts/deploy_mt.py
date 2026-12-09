"""Đưa model dịch đã finetune vào app: convert sang CTranslate2 INT8 (kèm tokenizer), chép vào models/ của các pipeline.

Model cũ không bị ghi đè: model mới nằm ở thư mục riêng (mặc định `opus-mt-en-vi-ft-ct2` / `nllb-600m-ft-ct2`), engine chọn
model qua `MtCfg.ct2_dir` và `MtCfg.hf_name` (tokenizer lấy từ chính thư mục đó).

  python deploy_mt.py --model ../runs/E7/best --name opus-mt-en-vi-ft-ct2 --to a b c
  python deploy_mt.py --model ../runs/N1/best --name nllb-600m-ft-ct2 --to c
"""
from __future__ import annotations
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGETS = {"a": ROOT / "pipeline_a" / "models", "b": ROOT / "pipeline_b" / "models",
           "c": ROOT / "backend" / "pipeline_c" / "models"}
TOK_FILES = ["source.spm", "target.spm", "vocab.json", "sentencepiece.bpe.model", "tokenizer.json",
             "tokenizer_config.json", "special_tokens_map.json", "generation_config.json", "config.json"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="thư mục model Hugging Face (runs/<ID>/best)")
    ap.add_argument("--name", required=True, help="tên thư mục đích trong models/")
    ap.add_argument("--to", nargs="+", default=["a", "b", "c"], choices=list(TARGETS))
    a = ap.parse_args()
    src = Path(a.model).resolve()
    first = TARGETS[a.to[0]] / a.name
    if first.exists():
        shutil.rmtree(first)
    subprocess.run([sys.executable, "-m", "ctranslate2.converters.transformers", "--model", str(src),
                    "--output_dir", str(first), "--quantization", "int8"], check=True)
    for f in TOK_FILES:                               # tokenizer đi cùng model, để engine không phải tải từ Hugging Face
        if (src / f).exists() and not (first / f).exists():
            shutil.copy2(src / f, first / f)
    print("đã convert:", first)
    for t in a.to[1:]:
        dst = TARGETS[t] / a.name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(first, dst)
        print("đã chép:", dst)


if __name__ == "__main__":
    main()
