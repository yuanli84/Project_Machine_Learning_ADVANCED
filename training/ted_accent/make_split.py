"""Chia bộ TED theo giọng thành train / dev / test THEO BÀI (một người nói chỉ ở một tập).

  python -I training/ted_accent/make_split.py

Quy tắc (đặt trước, ghi trong báo cáo):
  - chỉ dùng bài đã được người nghe xác nhận và giữ lại (keep);
  - test và dev chỉ lấy bài không trùng tập đánh giá cũ (eval_leak = False); ưu tiên bài Marian chưa học, để tập test dùng được
    cho cả nhận dạng lẫn dịch;
  - mỗi giọng: 1 bài test; thêm 1 bài dev nếu giọng có từ 3 bài trở lên; còn lại là train;
  - bài trùng tập đánh giá cũ chỉ được vào train của phần NHẬN DẠNG; dữ liệu train cho Marian phải bỏ chúng (cờ eval_leak giữ trong file).
Chọn bài test gần 12 phút lời nói nhất để các giọng có tập test cỡ gần nhau. Ra dataset/ted_accent/split.json.
"""
import json
from pathlib import Path

DS = Path(__file__).resolve().parents[2] / "dataset" / "ted_accent"
TARGET_TEST_MIN = 12


def main() -> None:
    index = [t for t in json.loads((DS / "index.json").read_text(encoding="utf-8")) if t.get("keep", True)]
    split = {"train": [], "dev": [], "test": []}
    summary = {}
    for acc in sorted({t["accent"] for t in index}):
        talks = [t for t in index if t["accent"] == acc]
        evalable = sorted((t for t in talks if not t["eval_leak"]),
                          key=lambda t: (t["seen_by_marian"], abs(t["speech_min"] - TARGET_TEST_MIN)))
        test = evalable[:1]
        dev = evalable[1:2] if len(talks) >= 3 else []
        rest = [t for t in talks if t not in test and t not in dev]
        for name, part in (("test", test), ("dev", dev), ("train", rest)):
            split[name] += [t["id"] for t in part]
        summary[acc] = {k: round(sum(t["speech_min"] for t in p), 1)
                        for k, p in (("train_phut", rest), ("dev_phut", dev), ("test_phut", test))}
        print(f"{acc:12} train {len(rest):2} bài {summary[acc]['train_phut']:6} phút | dev {len(dev)} | test {len(test)} "
              f"{summary[acc]['test_phut']:5} phút")
    (DS / "split.json").write_text(json.dumps({"split": split, "summary": summary}, ensure_ascii=False, indent=1),
                                   encoding="utf-8")


if __name__ == "__main__":
    main()
