"""Kiểm tra toàn vẹn cả bộ dữ liệu theo giọng (mọi tập trong split.json). Chỉ đọc, không sửa gì.

  python -I training/ted_accent/validate_dataset.py

Mỗi bài: thư mục tồn tại, audio.wav 16 kHz mono 16 bit, câu nằm trong độ dài âm thanh, không chồng thời gian, không rỗng, không còn mã HTML,
câu dài 0,3–30 s. Giữa các tập: một bài chỉ ở một tập (ngoài v1/v2 ⊂ v3 theo thiết kế), bài dev/test không trùng câu tập đánh giá cũ
(eval_leak), bài nhãn Whisper không ở dev/test. Phần dev/test v3: phút lời nói của từng người nói, để thấy người nào lấn át giọng của mình.
In LỖI (phải sửa) và CẢNH BÁO (nên xem), mã thoát 1 nếu có LỖI.
"""
import json
import re
import sys
import wave
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_v3 import who  # noqa: E402
from layout import talk_dir  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset" / "ted_accent"
DP = ROOT / "dataset" / "ted_accent_whisper_label"
HTML = re.compile(r"&(nbsp|amp|#\d+|quot|lt|gt|apos);|\xa0")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sp = json.loads((DS / "split.json").read_text(encoding="utf-8"))["split"]
    ix = {t["id"]: t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))}
    px = {t["id"]: t for t in json.loads((DP / "index.json").read_text(encoding="utf-8"))}
    allx = {**px, **ix}
    err, warn = [], []
    seen = defaultdict(set)
    for part, ids in sp.items():
        if len(ids) != len(set(ids)):
            err.append(f"{part}: có bài lặp lại trong cùng tập")
        for tid in ids:
            seen[tid].add(part)
            t = allx.get(tid)
            if t is None:
                err.append(f"{part}/{tid}: không có trong index")
                continue
            d = talk_dir(tid)
            if not (d / "audio.wav").exists() or not (d / "segments.jsonl").exists():
                err.append(f"{part}/{tid}: thiếu audio.wav hoặc segments.jsonl ({d})")
                continue
            with wave.open(str(d / "audio.wav")) as w:
                sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
            if (sr, ch, sw) != (16000, 1, 2):
                err.append(f"{part}/{tid}: âm thanh {sr} Hz, {ch} kênh, {8 * sw} bit (cần 16 kHz mono 16 bit)")
            span = n / sr
            segs = [json.loads(x) for x in (d / "segments.jsonl").read_text(encoding="utf-8").splitlines()]
            if not segs:
                err.append(f"{part}/{tid}: không có câu nào")
                continue
            out = sum(s["end"] > span + 0.05 or s["start"] < 0 for s in segs)
            bad_t = sum(s["end"] <= s["start"] for s in segs)
            empty = sum(not re.sub(r"[^A-Za-z0-9]", "", s["en"]) for s in segs)
            html_ = sum(bool(HTML.search(s["en"] + s.get("vi", ""))) for s in segs)
            ovl = sum(b["start"] < a["end"] - 0.05 for a, b in zip(segs, segs[1:]))
            longs = sum(s["end"] - s["start"] > 30 for s in segs)
            if out or bad_t or empty or html_:
                err.append(f"{part}/{tid}: vượt âm thanh {out}, start>=end {bad_t}, rỗng {empty}, mã HTML {html_}")
            if part in ("dev_v3", "test_v3", "dev", "test") and (ovl or longs):
                warn.append(f"{part}/{tid}: chồng thời gian {ovl}, câu > 30 s {longs}")
            if part not in ("train", "train_pseudo", "train_extra"):
                if t.get("eval_leak"):
                    err.append(f"{part}/{tid}: trùng câu tập đánh giá IWSLT/PhoST (eval_leak)")
                if tid in px and tid not in ix:
                    err.append(f"{part}/{tid}: bài nhãn Whisper nằm trong tập đánh giá")
            if t.get("keep") is False:
                err.append(f"{part}/{tid}: bài đã bị loại (keep=False) vẫn nằm trong tập")
    trains = {"train", "train_pseudo", "train_extra"}
    evals = {"dev", "test", "dev_v3", "test_v3"}
    for tid, parts in seen.items():
        if parts & trains and parts & evals:
            err.append(f"{tid}: vừa ở train vừa ở dev/test ({sorted(parts)})")
        if {"dev_v3", "test_v3"} <= parts or {"dev", "test"} <= parts:
            err.append(f"{tid}: vừa ở dev vừa ở test ({sorted(parts)})")
    # phút lời nói của từng người nói trong dev/test v3
    for part in ("dev_v3", "test_v3"):
        acc = defaultdict(lambda: defaultdict(float))
        for tid in sp.get(part, []):
            t = allx[tid]
            acc[t["accent"]][who(t)] += t.get("speech_min", 0)
        print(f"\n{part}: phút lời nói theo người nói")
        for a, m in sorted(acc.items()):
            tot = sum(m.values())
            top = max(m.items(), key=lambda x: x[1])
            print(f"  {a:12} {len(m)} người, {tot:6.1f} phút | " + ", ".join(f"{k} {v:.1f}" for k, v in sorted(m.items(), key=lambda x: -x[1])))
            if len(m) > 1 and top[1] / tot > 0.4:
                warn.append(f"{part}/{a}: {top[0]} chiếm {100 * top[1] / tot:.0f}% số phút của giọng này")
            if len(m) < 3:
                warn.append(f"{part}/{a}: chỉ {len(m)} người nói")
    print(f"\nLỖI ({len(err)}):")
    for e in err:
        print("  " + e)
    print(f"CẢNH BÁO ({len(warn)}):")
    for w in warn:
        print("  " + w)
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
