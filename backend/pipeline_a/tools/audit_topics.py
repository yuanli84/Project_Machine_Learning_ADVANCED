"""Đo xem các gói thuật ngữ theo chủ đề (backend/TranslatorApi/Topics/*.csv) thật sự sửa được bao nhiêu lỗi của Marian.

Với mỗi mục "từ tiếng Anh → bản dịch", cho Marian gốc dịch riêng từ đó rồi so với bản dịch trong gói:
  - trùng      : Marian đã dịch đúng sẵn, mục này chỉ để chắc ăn;
  - khác       : Marian dịch khác (sai hoặc cách gọi khác), mục này là một lần sửa thật.
Mục hai vế giống nhau (giữ nguyên tên riêng, từ viết tắt) không đo vì không có gì để so.

Chạy:  python tools/audit_topics.py            in tóm tắt mỗi chủ đề
       python tools/audit_topics.py --show 20  in thêm 20 mục "khác" đầu tiên của mỗi chủ đề (để rà bằng mắt)
Đây là số đo dịch từ đơn lẻ, không phải chất lượng cả câu; nó cho biết gói có đáng nạp hay không.
"""
from __future__ import annotations
import argparse
import glob
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from engine.config import Cfg            # noqa: E402
from engine.translate import Translator, prepare   # noqa: E402

TOPICS = os.path.join(os.path.dirname(__file__), "..", "..", "TranslatorApi", "Topics")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s).lower().strip(" ."))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", type=int, default=0, help="số mục 'khác' in ra cho mỗi chủ đề")
    args = ap.parse_args()
    mt = Translator(Cfg().mt)
    total = same_total = 0
    for f in sorted(glob.glob(os.path.join(TOPICS, "*.csv"))):
        rows = []
        for line in open(f, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "," not in line:
                continue
            en, vi = line.split(",", 1)
            if norm(en) == norm(vi):
                continue
            rows.append((en, vi, mt.final(prepare(en, False))))
        same = sum(norm(vi) == norm(out) for _, vi, out in rows)
        total += len(rows)
        same_total += same
        print(f"{os.path.basename(f)[:-4]:12s} {len(rows) - same:4d}/{len(rows):<4d} mục Marian dịch khác gói ({100 * (len(rows) - same) / max(1, len(rows)):.0f}%)")
        for en, vi, out in [r for r in rows if norm(r[1]) != norm(r[2])][: args.show]:
            print(f"    {en:34s} gói: {vi:34s} Marian: {out}")
    print(f"TỔNG {total - same_total}/{total} mục Marian dịch khác gói ({100 * (total - same_total) / max(1, total):.0f}%)")


if __name__ == "__main__":
    main()
