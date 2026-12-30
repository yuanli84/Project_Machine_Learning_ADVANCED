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
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training" / "ted_accent"))
from layout import talk_dir  # noqa: E402

DS = Path(__file__).resolve().parents[2] / "dataset" / "ted_accent"
TARGET_TEST_MIN = 12


DP = DS.parent / "ted_accent_whisper_label"
NEW_DEV, NEW_TEST, MIN_NEW = 1, 2, 6


def main_v2() -> None:
    """Sau đợt 2–3: GIỮ NGUYÊN dev/test cũ (dev_v1, test_v1) để các kết quả trước vẫn so được, và mở rộng chúng bằng bài nhãn người
    mới: mỗi giọng có từ MIN_NEW bài mới đã xác nhận thì lấy thêm NEW_DEV bài dev và NEW_TEST bài test (không trùng tập đánh giá cũ,
    ưu tiên bài Marian chưa học). Còn lại vào train. Bài nhãn Whisper CHỈ vào train (train_pseudo), không bao giờ vào dev/test."""
    old = json.loads((DS / "split.json").read_text(encoding="utf-8"))
    v1 = old.get("v1") or {k: old["split"][k] for k in ("train", "dev", "test")}
    human = [t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))
             if t.get("keep", True) and t.get("review") != "pending" and not t.get("eval_part")]   # eval_part: tập đã gán tay (dev_v3/test_v3/train_extra)
    pseudo = [t for t in json.loads((DP / "index.json").read_text(encoding="utf-8"))
              if t.get("keep") and t.get("review") not in ("pending", None)
              and (talk_dir(t["id"]) / "segments.jsonl").exists()] if (DP / "index.json").exists() else []
    stats_p = DP / "label_stats.json"          # số phút giữ lại sau lọc đồng thuận (ghi riêng khi gán nhãn)
    stats = json.loads(stats_p.read_text(encoding="utf-8")) if stats_p.exists() else {}
    for t in pseudo:
        t.update(stats.get(t["id"], {}))
    used_v1 = set(v1["train"]) | set(v1["dev"]) | set(v1["test"])
    split = {"train": list(v1["train"]), "dev": list(v1["dev"]), "test": list(v1["test"]), "train_pseudo": []}
    summary = {}
    for acc in sorted({t["accent"] for t in human} | {t["accent"] for t in pseudo}):
        new = [t for t in human if t["accent"] == acc and t["id"] not in used_v1]
        add_dev, add_test = [], []
        if len(new) >= MIN_NEW:
            ok = sorted((t for t in new if not t["eval_leak"]),
                        key=lambda t: (t["seen_by_marian"], abs(t["speech_min"] - TARGET_TEST_MIN)))
            add_test, add_dev = ok[:NEW_TEST], ok[NEW_TEST:NEW_TEST + NEW_DEV]
        rest = [t for t in new if t not in add_dev and t not in add_test]
        ps = [t for t in pseudo if t["accent"] == acc]
        split["dev"] += [t["id"] for t in add_dev]
        split["test"] += [t["id"] for t in add_test]
        split["train"] += [t["id"] for t in rest]
        split["train_pseudo"] += [t["id"] for t in ps]
        summary[acc] = {"bai_moi_nhan_nguoi": len(new), "them_dev": len(add_dev), "them_test": len(add_test),
                        "train_moi_phut": round(sum(t["speech_min"] for t in rest), 1),
                        "train_whisper_phut": round(sum(t.get("speech_min", 0) for t in ps), 1)}
        print(f"{acc:12} mới (nhãn người) {len(new):3} bài: +{len(add_dev)} dev, +{len(add_test)} test, "
              f"train +{summary[acc]['train_moi_phut']:6} phút | nhãn Whisper (chỉ train) {summary[acc]['train_whisper_phut']:6} phút")
    for k, v in old["split"].items():          # giữ các tập khác (dev_v3, test_v3) do script khác tạo
        split.setdefault(k, v)
    (DS / "split.json").write_text(json.dumps({"split": split, "v1": v1, "summary": summary, "summary_v1": old.get("summary_v1",
                                                old.get("summary"))}, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    import sys
    if "--v2" in sys.argv:
        main_v2()
        return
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
