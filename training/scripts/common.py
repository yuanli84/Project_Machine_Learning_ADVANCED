"""Đường dẫn và hàm dùng chung cho mọi script trong training/."""
from __future__ import annotations
import csv
import re
import string
import unicodedata
from datetime import datetime
from pathlib import Path

try:  # máy có phần mềm quét HTTPS chèn chứng chỉ riêng: dùng kho chứng chỉ của Windows để tải model
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parents[2]
TRAINING = ROOT / "training"
DATA = TRAINING / "data"
RUNS = TRAINING / "runs"
REPORTS = TRAINING / "reports"
RESULTS = TRAINING / "results.csv"

IWSLT = ROOT / "dataset" / "iwslt15-en-vi" / "clean"
PHOMT = ROOT / "dataset" / "PhoMT" / "detokenization"
BASE_MODEL = "Helsinki-NLP/opus-mt-en-vi"
SEED = 42

# Các tập cố định (xem training/README.md). Mỗi mục: tên -> (file .en, file .vi)
SETS = {
    "iwslt_train": (IWSLT / "train.en", IWSLT / "train.vi"),
    "iwslt_dev": (IWSLT / "dev.en", IWSLT / "dev.vi"),
    "iwslt_test": (IWSLT / "test.en", IWSLT / "test.vi"),
    "phomt_train_500k": (DATA / "phomt_train_500k" / "en.txt", DATA / "phomt_train_500k" / "vi.txt"),
    "phomt_dev_1500": (DATA / "phomt_dev_1500" / "en.txt", DATA / "phomt_dev_1500" / "vi.txt"),
    "phomt_dev_full": (PHOMT / "dev" / "dev.en", PHOMT / "dev" / "dev.vi"),
    "phomt_test": (PHOMT / "test" / "test.en", PHOMT / "test" / "test.vi"),
}
DEV_SETS = ("iwslt_dev", "phomt_dev_1500")
TEST_SETS = ("iwslt_test", "phomt_test")


def read_lines(path: Path) -> list[str]:
    """Đọc UTF-8, chỉ tách ở '\\n' (không để ký tự lạ làm lệch dòng giữa .en và .vi)."""
    text = Path(path).read_bytes().decode("utf-8")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def write_lines(path: Path, lines: list[str]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes("".join(l + "\n" for l in lines).encode("utf-8"))


def read_pair(name_or_paths) -> tuple[list[str], list[str]]:
    en_p, vi_p = SETS[name_or_paths] if isinstance(name_or_paths, str) else name_or_paths
    en, vi = read_lines(en_p), read_lines(vi_p)
    if len(en) != len(vi):
        raise SystemExit(f"{en_p}: số dòng lệch (en={len(en)}, vi={len(vi)})")
    return en, vi


_PUNCT = re.compile("[" + re.escape(string.punctuation) + "“”‘’«»…–—]")


def norm(s: str) -> str:
    """Chuẩn hoá để so trùng: NFC, viết thường, bỏ dấu câu, gộp khoảng trắng."""
    s = unicodedata.normalize("NFC", s).lower()
    s = _PUNCT.sub(" ", s)
    return " ".join(s.split())


RESULT_FIELDS = ["time", "id", "changed_vs", "model", "eval_set", "n", "bleu", "chrf2", "comet", "note"]


def append_result(row: dict) -> None:
    new = not RESULTS.exists()
    with RESULTS.open("a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
        w = csv.DictWriter(f, fieldnames=RESULT_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"time": datetime.now().strftime("%Y-%m-%d %H:%M"), **{k: row.get(k, "") for k in RESULT_FIELDS[1:]}})
