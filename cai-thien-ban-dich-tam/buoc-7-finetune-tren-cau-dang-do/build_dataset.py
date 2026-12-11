"""Dựng dữ liệu finetune "prefix-to-prefix" từ IWSLT15 en-vi (tập train, bài nói TED) cho Marian.

Bản dịch tạm của app dịch phần câu mới nghe được, rồi cắt theo ngân sách wait-k: sau khi nghe n từ thì chỉ giữ ceil((n - k + 1) * 1,3) âm tiết đầu
(xem engine/policy.py). Marian gốc chưa từng được train trên câu dang dở nên đoán mò phần chưa nghe. Dữ liệu ở đây dạy đúng việc đó:
  - ví dụ ĐẦY ĐỦ  : (câu Anh, câu Việt) như thường, có kết thúc câu (EOS);
  - ví dụ PREFIX  : (n từ đầu của câu Anh, ceil((n - k + 1) * 1,3) âm tiết đầu của câu Việt), KHÔNG có EOS ở cuối nhãn, để model học
                    "dịch phần đã nghe rồi dừng chỗ này" chứ không học cách kết thúc câu giữa chừng.
Câu nguồn luôn bắt đầu bằng ">>vie<<" như app dùng. n được bốc ngẫu nhiên (hạt giống cố định) trong [k, số từ - 1].
`--full-only` chỉ tạo ví dụ đầy đủ: dùng làm nhóm ĐỐI CHỨNG để tách tác dụng "finetune trên miền TED" khỏi tác dụng "học câu dang dở".

Cần pyarrow (venv riêng, xem README). Chạy:
  python build_dataset.py --train data/train.parquet --out data/prefix.jsonl
  python build_dataset.py --train data/train.parquet --out data/full.jsonl --full-only
"""
from __future__ import annotations
import argparse
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "buoc-1-do-truoc-de-lam-ban-goc-doi-chieu"))
from textdata import clean_iwslt  # noqa: E402

LANG = ">>vie<<"


def prefix_example(en_words: list[str], vi_words: list[str], k: int, ratio: float, rng: random.Random) -> tuple[str, str] | None:
    """(n từ Anh đầu, số âm tiết Việt tương ứng theo ngân sách wait-k) hoặc None nếu câu quá ngắn."""
    if len(en_words) <= k:
        return None
    n = rng.randint(k, len(en_words) - 1)
    m = min(len(vi_words), math.ceil((n - k + 1) * ratio))
    if m < 1:
        return None
    return " ".join(en_words[:n]), " ".join(vi_words[:m])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--full-only", action="store_true")
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--ratio", type=float, default=1.3)
    ap.add_argument("--min-words", type=int, default=3)
    ap.add_argument("--max-words", type=int, default=60)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    import pyarrow.parquet as pq
    rows = pq.read_table(a.train).to_pylist()
    rng = random.Random(a.seed)
    n_full = n_prefix = 0
    with open(a.out, "w", encoding="utf-8") as f:
        for r in rows[: a.limit or None]:
            en, vi = clean_iwslt(r["translation"]["en"]), clean_iwslt(r["translation"]["vi"])
            ew, vw = en.split(), vi.split()
            if not (a.min_words <= len(ew) <= a.max_words and 1 <= len(vw) <= 2 * a.max_words):
                continue
            f.write(json.dumps({"src": f"{LANG} {en}", "tgt": vi, "eos": True}, ensure_ascii=False) + "\n")
            n_full += 1
            if not a.full_only and (ex := prefix_example(ew, vw, a.k, a.ratio, rng)):
                f.write(json.dumps({"src": f"{LANG} {ex[0]}", "tgt": ex[1], "eos": False}, ensure_ascii=False) + "\n")
                n_prefix += 1
    print(f"{n_full} ví dụ đầy đủ, {n_prefix} ví dụ prefix -> {a.out}")


if __name__ == "__main__":
    main()
