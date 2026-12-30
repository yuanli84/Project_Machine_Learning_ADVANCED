"""Kiểm chứng cấp CÂU: lấy ngẫu nhiên N câu mỗi giọng, cắt âm thanh đúng theo mốc thời gian của câu, để người nghe chấm
3 thứ: lời EN có đúng lời nói không, mốc thời gian có khớp không, bản dịch VI có đúng câu EN không.

  python -I training/ted_accent/make_sentence_audit.py --n 10

Ra dataset/ted_accent/_review/audit/<id_câu>.wav, trang _review/audit.html, và bảng chấm training/ted_accent/audit_sentences.csv
(người chấm điền các cột en_dung, thoi_gian, vi_dung). Chọn câu bằng seed cố định nên chạy lại ra đúng các câu đó.
"""
import argparse
import csv
import html
import json
import random
import wave
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training" / "ted_accent"))
from layout import talk_dir  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset" / "ted_accent"
OUT = DS / "_review"
CSV = Path(__file__).resolve().parent / "audit_sentences.csv"
PAD_S = 0.3   # thêm chút âm thanh hai đầu để người nghe nghe trọn từ đầu/cuối câu
SEED = 42


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10, help="số câu mỗi giọng")
    a = ap.parse_args()
    index = [t for t in json.loads((DS / "index.json").read_text(encoding="utf-8")) if t.get("keep", True)]
    rng = random.Random(SEED)
    rows = []
    for accent in sorted({t["accent"] for t in index}):
        pool = []
        for t in (x for x in index if x["accent"] == accent):
            for k, ln in enumerate((talk_dir(t["id"]) / "segments.jsonl").read_text(encoding="utf-8").splitlines()):
                s = json.loads(ln)
                if 3 <= len(s["en"].split()) <= 40:
                    pool.append((t, k, s))
        for t, k, s in rng.sample(pool, min(a.n, len(pool))):
            sid = f"{t['id']}_{k:04d}"
            dst = OUT / "audit" / f"{sid}.wav"
            dst.parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(talk_dir(t["id"]) / "audio.wav")) as w:
                sr = w.getframerate()
                start = max(0.0, s["start"] - PAD_S)
                w.setpos(int(start * sr))
                frames = w.readframes(int((s["end"] + PAD_S - start) * sr))
                params = w.getparams()
            with wave.open(str(dst), "wb") as o:
                o.setparams(params)
                o.writeframes(frames)
            rows.append({"id_cau": sid, "giong": accent, "bai": t["title"], "bat_dau_s": s["start"], "ket_thuc_s": s["end"],
                         "tu_moi_giay": s["wps"], "en": s["en"], "vi": s["vi"],
                         "en_dung": "", "thoi_gian": "", "vi_dung": "", "ghi_chu": ""})
    with CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    parts, cur = [], None
    for r in rows:
        if r["giong"] != cur:
            cur = r["giong"]
            parts.append(f"<h2>{html.escape(cur)}</h2>")
        parts.append(f"<div class='c'><b>{r['id_cau']}</b> · {r['tu_moi_giay']} từ/giây<br>"
                     f"<audio controls preload='none' src='audit/{r['id_cau']}.wav'></audio>"
                     f"<div>EN: {html.escape(r['en'])}</div><div>VI: {html.escape(r['vi'])}</div></div>")
    guide = ("<p><b>Chấm mỗi câu 3 cột trong audit_sentences.csv:</b><br>"
             "en_dung: <i>dung</i> (khớp từng từ) / <i>rut_gon</i> (phụ đề lược bớt từ) / <i>sai</i> (khác lời nói)<br>"
             "thoi_gian: <i>dung</i> / <i>cat_dau</i> (mất từ đầu) / <i>cat_cuoi</i> (mất từ cuối) / <i>lech</i> (sang câu khác)<br>"
             "vi_dung: <i>dung</i> / <i>thieu_y</i> / <i>sai</i> / <i>lech_cau</i> (là bản dịch của câu bên cạnh)</p>")
    page = ("<!DOCTYPE html><meta charset='utf-8'><title>Kiểm chứng câu</title>"
            "<style>body{font:14px system-ui;max-width:900px;margin:20px auto;padding:0 12px}"
            ".c{padding:8px 0;border-bottom:1px solid #ddd}audio{width:100%;margin:4px 0}</style>"
            "<h1>Kiểm chứng cấp câu</h1>" + guide + "".join(parts))
    (OUT / "audit.html").write_text(page, encoding="utf-8")
    print(f"{len(rows)} câu → {OUT / 'audit.html'}, bảng chấm {CSV}")


if __name__ == "__main__":
    main()
