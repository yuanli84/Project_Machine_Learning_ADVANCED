"""Việc 2: tạo các tập con CỐ ĐỊNH dùng chung cho mọi lần chạy (E1..E7).

- PhoMT train: chọn ngẫu nhiên N cặp câu (mặc định 500.000) với seed 42.
- PhoMT dev:   chọn ngẫu nhiên M cặp câu (mặc định 1.500) với seed 42, để chấm dev mỗi 2.000 bước cho nhanh.

Không lọc gì ở đây (E1 là train "mù"); bỏ câu trùng / làm sạch thuộc về E2, E3.
Lưu kèm số thứ tự dòng gốc (indices.txt, đếm từ 0) để chứng minh và tái tạo được tập con.

Chạy (từ thư mục gốc dự án):
    python training/scripts/make_subsets.py
"""
from __future__ import annotations
import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PHOMT = ROOT / "dataset" / "PhoMT" / "detokenization"
IWSLT = ROOT / "dataset" / "iwslt15-en-vi" / "clean"
OUT = ROOT / "training" / "data"


def read_lines(path: Path) -> list[bytes]:
    """Đọc theo byte và chỉ tách ở '\\n', để không bao giờ lệch dòng giữa file .en và .vi."""
    data = path.read_bytes()
    lines = data.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    return lines


def read_pair(folder: Path, name: str) -> tuple[list[bytes], list[bytes]]:
    en, vi = read_lines(folder / f"{name}.en"), read_lines(folder / f"{name}.vi")
    if len(en) != len(vi):
        raise SystemExit(f"{folder}/{name}: số dòng lệch (en={len(en)}, vi={len(vi)})")
    return en, vi


def sample(en: list[bytes], vi: list[bytes], n: int, seed: int, out: Path) -> dict:
    idx = sorted(random.Random(seed).sample(range(len(en)), n))   # giữ thứ tự gốc cho dễ đối chiếu
    out.mkdir(parents=True, exist_ok=True)
    for lang, lines in (("en", en), ("vi", vi)):
        (out / f"{lang}.txt").write_bytes(b"".join(lines[i] + b"\n" for i in idx))
    (out / "indices.txt").write_text("".join(f"{i}\n" for i in idx), encoding="utf-8")
    sha = {f: hashlib.sha256((out / f).read_bytes()).hexdigest()[:16] for f in ("en.txt", "vi.txt", "indices.txt")}
    empty = sum(1 for i in idx if not en[i].strip() or not vi[i].strip())
    return {"from": len(en), "picked": n, "seed": seed, "empty_pairs": empty, "sha256_16": sha}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-size", type=int, default=500_000)
    ap.add_argument("--dev-size", type=int, default=1_500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--batch", type=int, default=32)
    a = ap.parse_args()

    en, vi = read_pair(PHOMT / "train", "train")
    train = sample(en, vi, a.train_size, a.seed, OUT / f"phomt_train_{a.train_size // 1000}k")
    del en, vi
    en, vi = read_pair(PHOMT / "dev", "dev")
    dev = sample(en, vi, a.dev_size, a.seed, OUT / f"phomt_dev_{a.dev_size}")
    iwslt_train = len(read_pair(IWSLT, "train")[0])

    # Ngân sách bước train: 1 epoch của E1 (IWSLT train + tập con PhoMT), làm tròn lên bội số 1.000.
    e1_pairs = iwslt_train + a.train_size
    steps = -(-e1_pairs // a.batch)
    budget = -(-steps // 1000) * 1000

    report = {
        "phomt_train_subset": train,
        "phomt_dev_subset": dev,
        "iwslt_train_pairs": iwslt_train,
        "e1_pairs": e1_pairs,
        "batch": a.batch,
        "steps_one_epoch_e1": steps,
        "train_budget_steps": budget,
    }
    (OUT / "subsets.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
