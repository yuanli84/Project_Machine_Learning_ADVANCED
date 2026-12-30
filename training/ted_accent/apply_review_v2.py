"""Áp nhãn giọng do NGƯỜI NGHE xác nhận cho bài đợt 2 (phụ đề người làm) và đợt 3 (nhãn Whisper).

  python -I training/ted_accent/apply_review_v2.py [--file review_accents_v2.csv]

Đọc cột giong_that (mã giọng; khac = giọng ngoài danh sách; bo = bỏ). Dòng để trống thì bài vẫn chờ xác nhận.
Cập nhật index.json của đúng thư mục (dataset/ted_accent hoặc dataset/ted_accent_whisper_label): accent = giọng thật, accent_guess = giọng
đoán, review = dung/sai, keep. Bài "khac" và "bo" không được dùng (keep = False). Mã gõ sai thì dừng, không đoán.
Đọc được cả .csv và .xlsx (Excel).
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DS = HERE.parents[1] / "dataset" / "ted_accent"
DP = DS.parent / "ted_accent_whisper_label"
sys.path.insert(0, str(HERE))
from make_review_clips import CODES   # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout import home, organize, talk_dir  # noqa: E402


ALIASES = {"africa": "africa", "chau phi": "africa", "my": "us", "us": "us", "anh": "uk", "uk": "uk", "an do": "india",
           "india": "india", "trung": "china", "china": "china", "han": "korea", "korea": "korea", "nhat": "japan", "japan": "japan",
           "viet": "vietnam", "vietnam": "vietnam", "italy": "italy", "y": "italy", "phap": "france", "france": "france",
           "latin": "latin", "uc": "australia", "australia": "australia", "trung dong": "middle_east", "middle east": "middle_east"}


def to_code(raw: str, guess: str, note: str) -> str:
    """Quy ước của người nghe: v = đúng giọng đoán; x = không phải giọng đó. Với x, giọng thật lấy từ ghi chú nếu được nêu TRƯỚC
    chữ "ko phải/không phải" ("africa ko phai la italy" → africa); không nêu thì 'khac' (không dùng). Mã giọng đầy đủ dùng nguyên."""
    raw = raw.strip().lower()
    if raw == "v":
        return guess
    if raw != "x":
        return raw
    import unicodedata
    n = unicodedata.normalize("NFD", (note or "").lower().replace("đ", "d"))
    n = "".join(c for c in n if unicodedata.category(c) != "Mn")
    head = n.split("ko phai")[0].split("khong phai")[0] if ("ko phai" in n or "khong phai" in n) else ""
    for k in sorted(ALIASES, key=len, reverse=True):
        if re.search(rf"\b{k}\b", head):
            code = ALIASES[k]
            return code if code != guess else "khac"
    return "khac"


def read_rows(p: Path) -> list[dict]:
    if p.suffix.lower() == ".xlsx":
        import openpyxl
        ws = openpyxl.load_workbook(p, data_only=True).worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
        return [dict(zip(rows[0], r)) for r in rows[1:] if any(r)]
    return list(csv.DictReader(p.open(encoding="utf-8-sig")))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(HERE / "review_accents_v2.xlsx"))
    a = ap.parse_args()
    rows = read_rows(Path(a.file))
    bad = [(r["id"], r["giong_that"]) for r in rows if str(r.get("giong_that") or "").strip()
           and str(r["giong_that"]).strip().lower() not in CODES + ["v", "x"]]
    if bad:
        sys.exit(f"Mã giọng không hợp lệ (chỉ dùng: {', '.join(CODES)}): {bad[:10]}")
    idx = {root: {t["id"]: t for t in json.loads((root / "index.json").read_text(encoding="utf-8"))} for root in (DS, DP)
           if (root / "index.json").exists()}
    stat = Counter()
    for r in rows:
        vid = str(r["id"]).lstrip("'")
        code = str(r.get("giong_that") or "").strip().lower()
        if not code:
            stat["chua_nghe"] += 1
            continue
        t = next((ix[vid] for ix in idx.values() if vid in ix), None)
        if t is None:
            stat["khong_tim_thay"] += 1
            continue
        t.setdefault("accent_guess", t["accent"])
        code = to_code(code, t["accent_guess"], str(r.get("ghi_chu") or ""))
        t["review_note"] = (r.get("ghi_chu") or "").strip()
        t["review"] = "dung" if code == t["accent_guess"] else "sai"
        t["keep"] = code not in ("khac", "bo")
        t["drop_reason"] = "" if t["keep"] else ("giọng khác danh sách" if code == "khac" else "người nghe bỏ")
        if t["keep"]:
            t["accent"] = code
        stat[t["review"]] += 1
        stat["bo" if not t["keep"] else "giu"] += 1
    for root, ix in idx.items():
        (root / "index.json").write_text(json.dumps(list(ix.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    print("đã áp:", dict(stat))
    print(f"xếp lại thư mục theo giọng: chuyển {organize()} bài")
    for root, ix in idx.items():
        kept = Counter(t["accent"] for t in ix.values() if t.get("keep", True) and t.get("review") != "pending")
        print(f"  {root.name}: dùng được theo giọng {dict(sorted(kept.items()))}")


if __name__ == "__main__":
    main()
