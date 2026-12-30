"""Đợt 23: điền link video người làm đề tài gửi vào sheet form_link của review_eval_v3.xlsx (CHỈ lấy thông tin, chưa tải).

  python -I training/ted_accent/fill_form.py --accent india URL [URL ...]

Mỗi dòng: id, url, giọng, tiêu đề, kênh, phút, loại phụ đề EN (nguoi = người làm / chủ kênh tải lên, tu_dong = chỉ có phụ đề tự động,
khong = không có), người nói (tách từ tiêu đề, để thấy video nào trùng người), và ghi chú nếu video đã có trong dataset.
"""
import argparse
import json
import re
import sys
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_dataset as bd  # noqa: E402
from label_vn_names import speaker  # noqa: E402

SHEET = Path(__file__).resolve().parent / "review_eval_v3.xlsx"
COLS = ["id", "url", "giong", "tieu_de", "kenh", "phut", "phu_de_en", "nguoi_noi", "tap_de_xuat", "ghi_chu"]


def vid(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", url)
    return m.group(1) if m else url.strip()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--accent", required=True)
    ap.add_argument("urls", nargs="+")
    a = ap.parse_args()
    known = {}
    for p in (bd.OUT / "index.json", bd.OUT.parent / "ted_accent_whisper_label" / "index.json"):
        for t in json.loads(p.read_text(encoding="utf-8")):
            known[t["id"]] = t
    wb = openpyxl.load_workbook(SHEET)
    ws = wb["form_link"]
    hdr = [c.value for c in ws[1]]
    if hdr != COLS:                                  # sheet trống từ trước: đặt lại tiêu đề cột
        ws.delete_rows(1, ws.max_row)
        for j, h in enumerate(COLS, 1):
            ws.cell(1, j, h)
    have = {r[0] for r in ws.iter_rows(min_row=2, values_only=True)}
    for u in a.urls:
        i = vid(u)
        if i in have:
            print(f"{i}: đã có trong form", flush=True)
            continue
        info = bd.full_info(i)
        if not info:
            ws.append([i, u, a.accent, "", "", "", "", "", "", "không mở được video"])
            continue
        en, _ = bd.subs_keys(info)
        auto = any(k.startswith("en") for k in (info.get("automatic_captions") or {}))
        sub = "nguoi" if en else ("tu_dong" if auto else "khong")
        note = []
        if i in known:
            t = known[i]
            note.append(f"đã có trong dataset ({t.get('accent')}, {t.get('label_source', 'phu_de_nguoi')})")
        lang = info.get("language")
        if lang and not lang.startswith("en"):
            note.append(f"ngôn ngữ YouTube ghi là {lang}")
        row = [i, f"https://www.youtube.com/watch?v={i}", a.accent, info.get("title"), info.get("channel") or info.get("uploader"),
               round((info.get("duration") or 0) / 60, 1), sub, (speaker(info.get("title") or "")[0] if "TED" in (info.get("channel") or "") else (info.get("channel") or "")), "", "; ".join(note)]
        ws.append(row)
        have.add(i)
        print(" | ".join(str(x) for x in row), flush=True)
    wb.save(SHEET)
    print("ghi", SHEET, flush=True)


if __name__ == "__main__":
    main()
