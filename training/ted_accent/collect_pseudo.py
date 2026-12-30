"""Đợt 3 (tự gán nhãn), bước 1–2: tìm video giọng cần thêm mà KHÔNG có phụ đề EN do người làm, tải âm thanh + phụ đề tự động.

  python -I training/ted_accent/collect_pseudo.py --accent vietnam --target 200

- Âm thanh tiếng Anh: phụ đề tự động của YouTube có "en-orig" (YouTube chỉ tạo <ngôn ngữ>-orig cho đúng ngôn ngữ nghe được trong âm
  thanh). Kiểm được trước khi tải âm thanh.
- Tải âm thanh 16 kHz + phụ đề tự động en-orig dạng json3 (mốc thời gian từng từ) → dataset/ted_accent/_cho_xac_nhan/accent_<giọng>/nhan_whisper/<id>/audio.wav, auto_en.json3 (bố cục ở layout.py).
- Ghi vào dataset/ted_accent_whisper_label/index.json (danh sách riêng, tách khỏi dữ liệu phụ đề người làm): batch 3, label_source "pseudo", chờ người nghe xác nhận giọng.
Bước 3–4 (Whisper large-v3 gán nhãn + lọc theo đồng thuận) ở pseudo_label.py.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_dataset as bd   # noqa: E402

OUT = bd.OUT                                    # dữ liệu nhãn người (dataset/ted_accent): chỉ đọc để tránh trùng
OUTP = bd.OUT.parent / "ted_accent_whisper_label"   # dữ liệu nhãn Whisper: thư mục riêng


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--accent", required=True)
    ap.add_argument("--target", type=int, required=True, help="tổng số video của giọng (tính cả bài nhãn người)")
    ap.add_argument("--per-query", type=int, default=40)
    a = ap.parse_args()
    main_index = {t["id"]: t for t in json.loads((OUT / "index.json").read_text(encoding="utf-8"))}
    OUTP.mkdir(exist_ok=True)
    p_path = OUTP / "index.json"
    pidx = {t["id"]: t for t in json.loads(p_path.read_text(encoding="utf-8"))} if p_path.exists() else {}
    rejected = json.loads((OUT / "rejected.json").read_text(encoding="utf-8")) if (OUT / "rejected.json").exists() else {}
    plan = json.loads((HERE / "accents_v2.json").read_text(encoding="utf-8"))[a.accent]

    def have() -> int:
        n_main = sum(1 for t in main_index.values() if t["accent"] == a.accent and (t.get("keep", True) or t.get("review") == "pending"))
        return n_main + sum(1 for t in pidx.values() if t["accent"] == a.accent and t.get("review") != "bo")

    for q in plan["ted"] + plan["other"]:
        if have() >= a.target:
            break
        try:
            flat = bd.search_flat(q, a.per_query)
        except Exception as e:
            print(f"[{a.accent}] tìm '{q}': LỖI {type(e).__name__}", flush=True)
            continue
        cand = [f for f in flat if f.get("id") and f["id"] not in main_index and f["id"] not in pidx and f["id"] not in rejected
                and bd.quick_ok(f, ted_only=False)]
        n_ok = 0
        for f in cand:
            if have() >= a.target:
                break
            info = bd.full_info(f["id"])
            if not info or "TED-Ed" in (info.get("channel") or "") or not 180 <= (info.get("duration") or 0) <= 2400:
                continue
            if "en-orig" not in (info.get("automatic_captions") or {}):
                continue                         # âm thanh không phải tiếng Anh (hoặc YouTube không nhận ra)
            if bd.subs_keys(info)[0]:
                continue                         # có phụ đề EN do người làm: thuộc đợt 2 (nhãn người), không tự gán nhãn
            folder = bd.home({"id": info["id"], "accent": a.accent, "review": "pending"}, pseudo=True)
            try:
                folder.mkdir(parents=True, exist_ok=True)
                subprocess.run([bd.PY, "-m", "yt_dlp", "-q", "--no-warnings", "--skip-download", "--write-auto-subs",
                                "--sub-langs", "en-orig", "--sub-format", "json3", "-o", str(folder / "auto"),
                                info["webpage_url"]], check=True)
                (folder / "auto.en-orig.json3").replace(folder / "auto_en.json3")
                bd.download_audio(info, folder)
            except (subprocess.CalledProcessError, FileNotFoundError) as e:
                print(f"[{a.accent}] {info.get('title')}: LỖI tải ({type(e).__name__})", flush=True)
                continue
            n_ok += 1
            pidx[info["id"]] = {"id": info["id"], "accent": a.accent, "title": info.get("title"), "channel": info.get("channel"),
                                "url": info["webpage_url"], "duration_s": info.get("duration"), "source": f"tự gán nhãn: {q}",
                                "batch": 3, "label_source": "pseudo", "review": "pending", "keep": False, "has_vi": False,
                                "eval_leak": False, "seen_by_marian": False}
            p_path.write_text(json.dumps(list(pidx.values()), ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"[{a.accent}] + {info.get('title')} ({info.get('duration')} s)", flush=True)
        print(f"[{a.accent}] từ khoá '{q}': {len(flat)} kết quả, {len(cand)} qua lọc nhanh, {n_ok} tải về", flush=True)
    print(f"[{a.accent}] có {have()} / {a.target} video", flush=True)
    print("XONG", flush=True)


if __name__ == "__main__":
    main()
