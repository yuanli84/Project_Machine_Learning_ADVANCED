"""Thêm video do NGƯỜI chọn tay (link trong file review, cột url, chưa có id) vào bộ dữ liệu theo giọng.

  python -I training/ted_accent/add_videos.py --file "review_accents_v2 1 (1).xlsx" --accent india

Mỗi link đi đúng một trong hai đường đã có, tuỳ phụ đề của video:
- Có phụ đề EN do người làm → như đợt 2 (build_dataset.process): kiểm tra tiếng Anh trên 90 s, tải cả bài vào dataset/ted_accent.
- Chỉ có phụ đề tự động en-orig → như đợt 3 (collect_pseudo): tải âm thanh + auto_en.json3 vào accent_<giọng>/nhan_whisper,
  rồi chạy pseudo_label.py (GPU) để gán nhãn Whisper large-v3 có lọc đồng thuận.
- Không có cả hai (âm thanh không phải tiếng Anh, hoặc YouTube không nhận ra) → bỏ, ghi lý do.
Người chọn link đã nghe và xác định giọng, nên bài ghi review "dung", keep True (khác bài tìm theo từ khoá, phải chờ xác nhận).
Bài chưa thuộc tập nào (train/dev/test): chia lại bằng make_split.py khi quyết định dùng.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_dataset as bd   # noqa: E402
from apply_review_v2 import read_rows   # noqa: E402

OUTP = bd.OUT.parent / "ted_accent_whisper_label"


def vid_of(url: str) -> str | None:
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", url or "")
    return m.group(1) if m else None


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--accent", required=True)
    ap.add_argument("--max-min", type=float, default=40, help="độ dài tối đa (phút); bài chọn tay có thể dài hơn giới hạn tìm kiếm")
    a = ap.parse_args()
    p = Path(a.file)
    rows = read_rows(p if p.is_absolute() else HERE / p)
    urls = [r["url"] for r in rows if not r.get("id") and str(r.get("giong_doan") or "").lower() == a.accent and r.get("url")]
    print(f"{len(urls)} link giọng {a.accent} chưa có id", flush=True)

    index_p, pidx_p, rej_p = bd.OUT / "index.json", OUTP / "index.json", bd.OUT / "rejected.json"
    index = {t["id"]: t for t in json.loads(index_p.read_text(encoding="utf-8"))}
    pidx = {t["id"]: t for t in json.loads(pidx_p.read_text(encoding="utf-8"))} if pidx_p.exists() else {}
    rejected = json.loads(rej_p.read_text(encoding="utf-8")) if rej_p.exists() else {}
    sets = bd.load_sets()
    summary = []
    for url in urls:
        vid = vid_of(url)
        if not vid:
            summary.append((url, "link không đọc được id"))
            continue
        if vid in index or vid in pidx:
            summary.append((vid, "đã có trong bộ dữ liệu"))
            continue
        info = bd.full_info(vid)
        if not info:
            summary.append((vid, "không lấy được thông tin (video bị chặn/xoá)"))
            continue
        title, dur = info.get("title"), info.get("duration") or 0
        if not 180 <= dur <= a.max_min * 60:
            summary.append((vid, f"độ dài {dur / 60:.1f} phút ngoài 3–{a.max_min:.0f} phút"))
            continue
        lang = info.get("language")
        if lang and not lang.startswith("en"):
            summary.append((vid, f"âm thanh {lang}, không phải tiếng Anh"))
            continue
        if bd.subs_keys(info)[0]:            # phụ đề EN do người làm
            rec = bd.process(info, a.accent, info.get("uploader", ""), "chọn tay: review_accents_v2", index, sets, batch=2,
                             rejected=rejected)
            if rec:
                rec.update({"review": "dung", "keep": True, "accent_guess": a.accent, "review_note": "người chọn link"})
                index_p.write_text(json.dumps(list(index.values()), ensure_ascii=False, indent=1), encoding="utf-8")
                summary.append((vid, f"phụ đề người làm: {rec['sentences']} câu, {rec['speech_min']} phút — {title}"))
            else:
                summary.append((vid, f"phụ đề người làm nhưng bị loại ở kiểm tra tiếng Anh / lỗi tải — {title}"))
            continue
        if "en-orig" not in (info.get("automatic_captions") or {}):
            summary.append((vid, f"không có phụ đề EN nào (YouTube không nhận ra tiếng Anh) — {title}"))
            continue
        folder = bd.home({"id": vid, "accent": a.accent, "review": "dung"}, pseudo=True)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            subprocess.run([bd.PY, "-m", "yt_dlp", "-q", "--no-warnings", "--skip-download", "--write-auto-subs",
                            "--sub-langs", "en-orig", "--sub-format", "json3", "-o", str(folder / "auto"), info["webpage_url"]],
                           check=True)
            (folder / "auto.en-orig.json3").replace(folder / "auto_en.json3")
            bd.download_audio(info, folder)
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            summary.append((vid, f"LỖI tải ({type(e).__name__}) — {title}"))
            continue
        pidx[vid] = {"id": vid, "accent": a.accent, "title": title, "channel": info.get("channel"), "url": info["webpage_url"],
                     "duration_s": dur, "source": "chọn tay: review_accents_v2", "batch": 3, "label_source": "pseudo",
                     "review": "dung", "keep": True, "accent_guess": a.accent, "review_note": "người chọn link",
                     "has_vi": False, "eval_leak": False, "seen_by_marian": False}
        pidx_p.write_text(json.dumps(list(pidx.values()), ensure_ascii=False, indent=1), encoding="utf-8")
        summary.append((vid, f"chỉ phụ đề tự động: đã tải, chờ pseudo_label.py — {dur / 60:.1f} phút — {title}"))
    print(f"xếp lại thư mục theo giọng: chuyển {bd.organize()} bài")
    print("\n== TÓM TẮT ==")
    for vid, msg in summary:
        print(f"{vid}: {msg}")
    print("XONG", flush=True)


if __name__ == "__main__":
    main()
