"""Cắt mỗi bài một đoạn ~10 s (lấy ở khoảng 1/3 bài, chỗ chắc chắn có lời) để người nghe xác nhận giọng.

  python -I training/ted_accent/make_review_clips.py

Ra dataset/ted_accent/_review/<giọng>/<id>.wav và trang dataset/ted_accent/_review/review.html (mở bằng trình duyệt).
Không cắt ở đầu bài vì đầu bài thường là nhạc, vỗ tay hoặc người giới thiệu chứ không phải người nói chính.
"""
import html
import json
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset" / "ted_accent"
OUT = DS / "_review"
CLIP_S = 10.0
sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout import home, organize, talk_dir  # noqa: E402


def pick_start(segs: list[dict]) -> float:
    """Câu đầu tiên sau mốc 1/3 bài mà từ đó có đủ ~10 s lời nói liền mạch."""
    i0 = len(segs) // 3
    for i in range(i0, len(segs)):
        j, end = i, segs[i]["end"]
        while j + 1 < len(segs) and segs[j + 1]["start"] - end < 1.0 and end - segs[i]["start"] < CLIP_S:
            j += 1
            end = segs[j]["end"]
        if end - segs[i]["start"] >= CLIP_S:
            return segs[i]["start"]
    return segs[i0]["start"]


CODES = ["vietnam", "japan", "korea", "china", "india", "africa", "middle_east", "latin", "italy", "france", "us", "uk",
         "australia", "khac", "bo"]


def main() -> None:
    import argparse
    import csv
    ap = argparse.ArgumentParser()
    ap.add_argument("--pending", action="store_true",
                    help="đợt 2: chỉ các bài đang chờ xác nhận; ra review_v2.html và review_accents_v2.csv (cột giong_that)")
    args = ap.parse_args()
    index = [dict(t, _root=DS) for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))]
    if args.pending:
        dp = DS.parent / "ted_accent_whisper_label"        # bài nhãn Whisper cũng cần người nghe xác nhận giọng
        if (dp / "index.json").exists():
            index += [dict(t, _root=dp) for t in json.loads((dp / "index.json").read_text(encoding="utf-8"))]
        index = [t for t in index if t.get("review") == "pending" and (talk_dir(t["id"]) / "audio.wav").exists()]
    rows = []
    for t in sorted(index, key=lambda x: (x["accent"], x["title"] or "")):
        folder = talk_dir(t["id"])
        sp = folder / "segments.jsonl"
        segs = [json.loads(ln) for ln in sp.read_text(encoding="utf-8").splitlines()] if sp.exists() else []
        start = pick_start(segs) if segs else (t.get("duration_s") or 300) / 3   # chưa gán nhãn xong: lấy 1/3 bài
        dst = OUT / t["accent"] / f"{t['id']}.wav"
        dst.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(folder / "audio.wav")) as w:
            sr = w.getframerate()
            w.setpos(int(start * sr))
            frames = w.readframes(int(CLIP_S * sr))
            params = w.getparams()
        with wave.open(str(dst), "wb") as o:
            o.setparams(params)
            o.writeframes(frames)
        text = " ".join(s["en"] for s in segs if start <= s["start"] < start + CLIP_S)
        rows.append((t, dst.relative_to(OUT).as_posix(), start, text))

    parts, cur = [], None
    for t, rel, start, text in rows:
        if t["accent"] != cur:
            cur = t["accent"]
            parts.append(f"<h2>{html.escape(cur)}</h2>")
        src = "nhãn Whisper" if t.get("label_source") == "pseudo" else "phụ đề người làm"
        parts.append(f"<div class='c'><b>{html.escape(t['id'])}</b> · <i>{src}</i> · {html.escape(t['title'] or '')} · "
                     f"<a href='{html.escape(t['url'])}&t={int(start)}' target='_blank'>YouTube</a><br>"
                     f"<audio controls preload='none' src='{rel}'></audio><br><small>{html.escape(text)}</small></div>")
    name, sheet = ("review_v2.html", "review_accents_v2.csv") if args.pending else ("review.html", "review_accents.csv")
    guide = ("<p><b>Điền cột giong_that</b> trong " + sheet + " bằng một mã: " + ", ".join(CODES) +
             ". <i>khac</i> = giọng khác danh sách (ghi rõ ở ghi_chu); <i>bo</i> = bỏ bài (nhạc, nhiều người nói, không phải tiếng Anh).</p>"
             if args.pending else "")
    page = ("<!DOCTYPE html><meta charset='utf-8'><title>Nghe xác nhận giọng</title>"
            "<style>body{font:14px system-ui;max-width:900px;margin:20px auto;padding:0 12px}"
            ".c{padding:8px 0;border-bottom:1px solid #ddd}audio{width:100%;margin:4px 0}small{color:#555}</style>"
            f"<h1>Nghe 10 giây mỗi bài, điền kết quả vào {sheet}</h1>" + guide + "".join(parts))
    (OUT / name).write_text(page, encoding="utf-8")
    if args.pending:
        # Excel đọc mã video bắt đầu bằng "-" như công thức: thêm dấu ' để giữ nguyên chữ (đợt 1 bị #NAME?)
        xlsx_p = Path(__file__).resolve().parent / sheet.replace(".csv", ".xlsx")
        if xlsx_p.exists():
            # người nghe làm việc trên bản Excel: chỉ NỐI bài mới vào cuối, không đụng dòng, nhãn, ghi chú hay màu đã có
            import openpyxl
            wb = openpyxl.load_workbook(xlsx_p)
            ws = wb.worksheets[0]
            have = {str(c.value).lstrip("'") for c in ws["A"][1:] if c.value}
            n_new = 0
            for t, rel, start, text in rows:
                if t["id"] not in have:
                    ws.append([t["id"], "whisper" if t.get("label_source") == "pseudo" else "nguoi", t["accent"], t["title"],
                               t["url"], t.get("speech_min", round((t.get("duration_s") or 0) / 60, 1)), None, None])
                    n_new += 1
            wb.save(xlsx_p)
            print(f"nối {n_new} bài mới vào {xlsx_p.name}")
            print(f"{len(rows)} đoạn → {OUT / name}")
            return
        sheet_p = Path(__file__).resolve().parent / sheet
        # tạo lại bảng (thêm bài mới) nhưng GIỮ NGUYÊN nhãn và ghi chú người nghe đã điền
        old = {r["id"].lstrip("'"): r for r in csv.DictReader(sheet_p.open(encoding="utf-8-sig"))} if sheet_p.exists() else {}
        with sheet_p.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "nguon_nhan", "giong_doan", "tieu_de", "url", "phut", "giong_that", "ghi_chu"])
            for t, rel, start, text in rows:
                prev = old.get(t["id"], {})
                w.writerow(["'" + t["id"] if t["id"].startswith("-") else t["id"],
                            "whisper" if t.get("label_source") == "pseudo" else "nguoi", t["accent"], t["title"], t["url"],
                            t.get("speech_min", round((t.get("duration_s") or 0) / 60, 1)),
                            prev.get("giong_that", ""), prev.get("ghi_chu", "")])
    print(f"{len(rows)} đoạn → {OUT / name}")


if __name__ == "__main__":
    main()
