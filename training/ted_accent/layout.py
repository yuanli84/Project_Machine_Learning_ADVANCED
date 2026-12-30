"""Bố cục thư mục của bộ dữ liệu theo giọng: mỗi bài nằm theo giọng thật và loại nhãn.

  dataset/ted_accent/
    index.json, split.json, label_scores.jsonl, rejected.json       thông tin chung (bài phụ đề người làm)
    accent_<giọng>/phu_de_nguoi/<id>/    audio.wav, en.vtt, vi.vtt, segments.jsonl     (đã xác nhận giọng, dùng được)
    accent_<giọng>/nhan_whisper/<id>/    audio.wav, auto_en.json3, segments.jsonl
    accent_<giọng>/phu_de_tu_dong/<id>/  audio.wav, auto_en.json3, segments.jsonl     (phụ đề tự động người đã kiểm, dev/test v3)
    _cho_xac_nhan/accent_<giọng đoán>/{phu_de_nguoi,nhan_whisper}/<id>/                (review = pending)
    _bi_loai/{phu_de_nguoi,nhan_whisper}/<id>/                                        (keep = False: người nghe loại, trùng tập đánh giá...)
  dataset/ted_accent_whisper_label/index.json                       thông tin của phần nhãn Whisper (bài nằm trong ted_accent ở trên)

Script đọc bài bằng talk_dir(id), không tự ghép đường dẫn: bố cục đổi (vd. người nghe đổi giọng) thì chỉ cần organize().
  python -I training/ted_accent/layout.py            # xếp lại mọi bài theo index.json (in số bài đã chuyển)
  python -I training/ted_accent/layout.py --dry-run  # chỉ in, không chuyển
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset" / "ted_accent"
DP = ROOT / "dataset" / "ted_accent_whisper_label"
KIND = {False: "phu_de_nguoi", True: "nhan_whisper"}
MARKERS = ("segments.jsonl", "audio.wav", "en.vtt", "auto_en.json3")


def status(rec: dict) -> str:
    if rec.get("review") == "pending":
        return "pending"
    if rec.get("keep", True) is False or rec.get("review") in ("bo", "khac"):
        return "drop"
    return "ok"


def home(rec: dict, pseudo: bool) -> Path:
    """Chỗ đúng của bài theo trạng thái hiện tại trong index."""
    kind, st = KIND[pseudo], status(rec)
    if rec.get("label_source") == "auto_verified":     # phụ đề tự động người làm đề tài đã kiểm (chỉ dùng cho dev/test v3)
        kind = "phu_de_tu_dong"
    if st == "ok":
        return DS / f"accent_{rec['accent']}" / kind / rec["id"]
    if st == "pending":
        return DS / "_cho_xac_nhan" / f"accent_{rec['accent']}" / kind / rec["id"]
    return DS / "_bi_loai" / kind / rec["id"]


_CACHE: dict[str, Path] | None = None


def _scan() -> dict[str, Path]:
    out: dict[str, Path] = {}
    pats = ["*", "accent_*/*/*", "_cho_xac_nhan/*/*/*", "_bi_loai/*/*"]
    for base in (DS, DP):
        for pat in pats:
            for d in base.glob(pat):
                if d.is_dir() and any((d / m).exists() for m in MARKERS):
                    out.setdefault(d.name, d)
    return out


def talk_dir(tid: str) -> Path:
    """Thư mục hiện tại của bài (bố cục mới hoặc thư mục phẳng cũ). Không có thì trả đường dẫn không tồn tại (.exists() = False)."""
    global _CACHE
    if _CACHE is None or tid not in _CACHE or not _CACHE[tid].exists():
        _CACHE = _scan()
    return _CACHE.get(tid, DS / "_khong_co" / tid)


def load_index(pseudo: bool) -> list[dict]:
    p = (DP if pseudo else DS) / "index.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def organize(dry_run: bool = False) -> int:
    """Chuyển mọi bài tới home() theo index.json hiện tại. Cùng ổ đĩa nên chỉ là đổi tên thư mục."""
    global _CACHE
    found = _scan()
    moved = 0
    for pseudo in (False, True):
        for rec in load_index(pseudo):
            src, dst = found.get(rec["id"]), home(rec, pseudo)
            if src is None or src == dst:
                continue
            if dst.exists():
                sys.exit(f"[layout] {dst} đã tồn tại, không ghi đè ({src})")
            if dry_run:
                print(f"  {src.relative_to(ROOT)} -> {dst.relative_to(ROOT)}")
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
            moved += 1
    _CACHE = None
    return moved


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    n = organize(a.dry_run)
    print(f"{'sẽ chuyển' if a.dry_run else 'đã chuyển'} {n} bài")
    if not a.dry_run:
        from collections import Counter
        c = Counter(str(p.parent.relative_to(DS)) for p in _scan().values())
        for k, v in sorted(c.items()):
            print(f"  {k:45} {v:4} bài")


if __name__ == "__main__":
    main()
