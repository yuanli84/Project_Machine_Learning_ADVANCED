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


def main() -> None:
    index = json.loads((DS / "index.json").read_text(encoding="utf-8"))
    rows = []
    for t in sorted(index, key=lambda x: (x["accent"], x["title"] or "")):
        folder = DS / t["id"]
        segs = [json.loads(ln) for ln in (folder / "segments.jsonl").read_text(encoding="utf-8").splitlines()]
        start = pick_start(segs)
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
        parts.append(f"<div class='c'><b>{html.escape(t['id'])}</b> · {html.escape(t['title'] or '')} · "
                     f"<a href='{html.escape(t['url'])}&t={int(start)}' target='_blank'>YouTube</a><br>"
                     f"<audio controls preload='none' src='{rel}'></audio><br><small>{html.escape(text)}</small></div>")
    page = ("<!DOCTYPE html><meta charset='utf-8'><title>Nghe xác nhận giọng</title>"
            "<style>body{font:14px system-ui;max-width:900px;margin:20px auto;padding:0 12px}"
            ".c{padding:8px 0;border-bottom:1px solid #ddd}audio{width:100%;margin:4px 0}small{color:#555}</style>"
            "<h1>Nghe 10 giây mỗi bài, điền kết quả vào review_accents.csv</h1>" + "".join(parts))
    (OUT / "review.html").write_text(page, encoding="utf-8")
    print(f"{len(rows)} đoạn → {OUT / 'review.html'}")


if __name__ == "__main__":
    main()
