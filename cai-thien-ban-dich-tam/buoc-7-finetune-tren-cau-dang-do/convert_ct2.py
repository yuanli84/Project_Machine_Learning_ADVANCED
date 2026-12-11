"""Đổi model đã finetune (thư mục HF) sang CTranslate2 INT8 để app và bộ đo dùng được.

  python convert_ct2.py models/ft-prefix models/ft-prefix-ct2
Tokenizer không đổi khi finetune nên chép nguyên các file tokenizer từ bản Marian gốc đã convert (backend/pipeline_a/models/opus-mt-en-vi-ct2).
Chạy trong venv có torch + transformers + ctranslate2."""
import shutil
import subprocess
import sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
base = Path(__file__).resolve().parents[2] / "backend" / "pipeline_a" / "models" / "opus-mt-en-vi-ct2"
subprocess.check_call([sys.executable, "-m", "ctranslate2.converters.transformers", "--model", str(src),
                       "--output_dir", str(out), "--quantization", "int8", "--force"])
for f in base.iterdir():
    if f.name not in ("model.bin", "config.json") and not (out / f.name).exists():
        shutil.copy(f, out / f.name)
print("xong:", out)
