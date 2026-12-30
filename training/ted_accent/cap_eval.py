"""Đợt 23: chuẩn hoá câu và giới hạn số phút mỗi bài MỚI trong dev_v3 / test_v3 (để không người nói nào lấn át giọng của mình).

  python -I training/ted_accent/cap_eval.py [--cap 15]

Mọi bài trong split: bỏ câu rỗng (chỉ còn ký hiệu như ♪), cắt đuôi câu về độ dài âm thanh, bỏ câu ngắn hơn 0,3 s.
Bài mới (có eval_part) ở dev_v3 / test_v3: giữ các câu đầu tới khi đủ CAP phút lời nói; bản đầy đủ lưu ở segments_truoc_gioi_han.jsonl.
Bài train có danh sách câu thay đổi: xoá điểm trong label_scores.jsonl (số thứ tự câu đã đổi) để score_train_labels.py chấm lại.
"""
import argparse
import json
import re
import shutil
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout import talk_dir  # noqa: E402

DS = Path(__file__).resolve().parents[2] / "dataset" / "ted_accent"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, default=15.0)
    a = ap.parse_args()
    sp = json.loads((DS / "split.json").read_text(encoding="utf-8"))["split"]
    ix = {t["id"]: t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))}
    stale = set()
    for part, ids in sp.items():
        for tid in ids:
            d = talk_dir(tid)
            f = d / "segments.jsonl"
            if not f.exists():
                continue
            segs = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
            if not segs:
                continue
            with wave.open(str(d / "audio.wav")) as w:
                span = w.getnframes() / w.getframerate()
            new = []
            for s in segs:
                if not re.sub(r"[^A-Za-z0-9]", "", s["en"]):
                    continue
                if s["end"] > span:
                    s = {**s, "end": round(span, 2)}
                if s["end"] - s["start"] >= 0.3:
                    new.append(s)
            t = ix.get(tid)
            capped = False
            if part in ("dev_v3", "test_v3") and t and t.get("eval_part") \
                    and sum(s["end"] - s["start"] for s in new) / 60 > a.cap + 0.5:
                full = d / "segments_truoc_gioi_han.jsonl"
                if not full.exists():
                    shutil.copy(f, full)
                acc, keep = 0.0, []
                for s in new:
                    if acc + (s["end"] - s["start"]) / 60 > a.cap:
                        break
                    keep.append(s)
                    acc += (s["end"] - s["start"]) / 60
                new, capped = keep, True
            if new != segs:
                f.write_text("".join(json.dumps(s, ensure_ascii=False) + "\n" for s in new), encoding="utf-8")
                if t:
                    t.update({"sentences": len(new), "speech_min": round(sum(s["end"] - s["start"] for s in new) / 60, 1)})
                    if capped:
                        t["eval_cap_min"] = a.cap
                if part.startswith("train") and len(new) != len(segs):
                    stale.add(tid)
                print(f"{part}/{tid}: {len(segs)} -> {len(new)} câu" + (f" (giới hạn {a.cap:.0f} phút)" if capped else ""), flush=True)
    (DS / "index.json").write_text(json.dumps(list(ix.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    ls = DS / "label_scores.jsonl"
    if stale and ls.exists():
        lines = ls.read_text(encoding="utf-8").splitlines()
        keep = [x for x in lines if json.loads(x)["id"] not in stale]
        ls.write_text("\n".join(keep) + "\n", encoding="utf-8")
        print(f"label_scores: bỏ {len(lines) - len(keep)} dòng của {len(stale)} bài train đổi danh sách câu", flush=True)


if __name__ == "__main__":
    main()
