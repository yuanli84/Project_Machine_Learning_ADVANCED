"""Đổi file parquet IWSLT15 (tải từ Hugging Face) thành data/tst2013.en và data/tst2013.vi đã làm sạch.
Cần pyarrow, mà Python của dự án không cài: dùng một venv riêng, ví dụ
  python -m venv .venv-data && .venv-data/Scripts/pip install pyarrow
  .venv-data/Scripts/python prepare_text_data.py
Nguồn: https://huggingface.co/datasets/mt_eng_vietnamese (nhánh refs/convert/parquet, iwslt2015-en-vi/test/0000.parquet)."""
import sys
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).parent))
from textdata import DATA, clean_iwslt  # noqa: E402

rows = pq.read_table(DATA / "tst2013.parquet").to_pylist()
en = [clean_iwslt(r["translation"]["en"]) for r in rows]
vi = [clean_iwslt(r["translation"]["vi"]) for r in rows]
keep = [(e, v) for e, v in zip(en, vi) if e and v]
(DATA / "tst2013.en").write_text("\n".join(e for e, _ in keep) + "\n", encoding="utf-8")
(DATA / "tst2013.vi").write_text("\n".join(v for _, v in keep) + "\n", encoding="utf-8")
print(len(keep), "cặp câu")
