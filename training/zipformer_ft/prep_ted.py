"""C3: chuyển bộ TED theo giọng sang dạng dữ liệu của icefall (lhotse CutSet + fbank 80 chiều). Chạy TRONG container.

  python /work/prep_ted.py

- train: phần train của split.json, bỏ câu có WER(Whisper small.en, phụ đề) > 0,3 (như B3), mỗi giọng tối đa 41,4 phút (như B).
- dev: phần dev của split.json (không lọc, để đo trung thực).
- Chữ: VIẾT HOA, chỉ giữ A-Z, dấu ' và khoảng trắng, như LibriSpeech mà model đã học (bộ BPE 500 không có chữ số, dấu câu).
  Câu có chữ số bị bỏ, vì không đọc thành chữ được mà không có công cụ đọc số.
"""
import json
import os
import random
import re
from pathlib import Path

from lhotse import CutSet, Fbank, FbankConfig, LilcomChunkyWriter, Recording, RecordingSet, SupervisionSegment, SupervisionSet

DS = Path("/data")                 # phụ đề người làm
DW = Path("/data_whisper")         # nhãn Whisper (thư mục riêng, chỉ dùng cho train), gắn vào nếu có
OUT = Path(os.environ.get("DATA_OUT", "/work/data"))      # C4: thư mục riêng, không ghi đè dữ liệu của C3
MAX_WER, SEED = 0.3, 42
CAP_MIN = float(os.environ.get("CAP_MIN", "41.4")) or None    # phút tối đa mỗi giọng; 0 = không giới hạn (C4)
CAP_EXEMPT = set(filter(None, os.environ.get("CAP_EXEMPT", "").split(",")))   # C5c: giọng không bị giới hạn (vietnam)


def talk_dirs() -> dict[str, Path]:
    """Thư mục của từng bài, theo bố cục accent_<giọng>/{phu_de_nguoi,nhan_whisper}/<id> (training/ted_accent/layout.py;
    file đó không được gắn vào container nên dò lại ở đây) hoặc thư mục phẳng cũ."""
    out: dict[str, Path] = {}
    for base in (DS, DW):
        for pat in ("*", "accent_*/*/*", "_cho_xac_nhan/*/*/*", "_bi_loai/*/*"):
            for d in base.glob(pat):
                if d.is_dir() and (d / "segments.jsonl").exists():
                    out.setdefault(d.name, d)
    return out


def norm(s: str) -> str | None:
    s = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", s).replace("’", "'")
    if re.search(r"\d", s):
        return None
    s = re.sub(r"[^A-Za-z' ]+", " ", s).upper()
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def build(ids: list[str], index: dict, bad: set, cap: float | None, name: str) -> CutSet:
    recs, sups = [], []
    by_acc: dict[str, list] = {}
    dirs = talk_dirs()
    for tid in ids:
        folder = dirs[tid]
        rec = Recording.from_file(folder / "audio.wav", recording_id=tid)
        recs.append(rec)
        prev_end = 0.0
        for k, ln in enumerate((folder / "segments.jsonl").read_text(encoding="utf-8").splitlines()):
            s = json.loads(ln)
            # C4: vài câu cuối kết thúc trễ hơn audio vài phần mười giây -> lhotse cắt ra cut rỗng và báo lỗi.
            # Cắt đuôi về đúng độ dài audio; bỏ câu chồng lên câu trước (8 trường hợp).
            end = min(s["end"], rec.duration)
            if s["start"] < prev_end - 1e-3:
                continue
            text, dur = norm(s["en"]), end - s["start"]
            if text and 1.0 <= dur <= 20.0 and (tid, k) not in bad:
                prev_end = end
                by_acc.setdefault(index[tid]["accent"], []).append(
                    SupervisionSegment(id=f"{tid}_{k:04d}", recording_id=tid, start=s["start"], duration=dur,
                                       channel=0, text=text, language="English", speaker=tid))
    rng = random.Random(SEED)
    for acc, items in sorted(by_acc.items()):
        rng.shuffle(items)
        mins = 0.0
        for sp in items:
            if cap is not None and mins >= cap and acc not in CAP_EXEMPT:
                break
            sups.append(sp)
            mins += sp.duration / 60
        print(f"  [{name}] {acc:12} {mins:5.1f} phút", flush=True)
    cuts = CutSet.from_manifests(recordings=RecordingSet.from_recordings(recs),
                                 supervisions=SupervisionSet.from_segments(sups)).trim_to_supervisions(keep_overlapping=False)
    cuts = cuts.compute_and_store_features(extractor=Fbank(FbankConfig(num_mel_bins=80)), storage_path=OUT / f"feats_{name}",
                                           num_jobs=4, storage_type=LilcomChunkyWriter)
    cuts.to_file(OUT / f"ted_cuts_{name}.jsonl.gz")
    print(f"[{name}] {len(cuts)} câu, {sum(c.duration for c in cuts) / 3600:.2f} giờ", flush=True)
    return cuts


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sp = json.loads((DS / "split.json").read_text(encoding="utf-8"))["split"]
    index = {t["id"]: t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))}
    scores = [json.loads(x) for x in (DS / "label_scores.jsonl").read_text(encoding="utf-8").splitlines()]
    bad = {(r["id"], r["k"]) for r in scores if r["wer"] > MAX_WER}
    train_ids = list(sp["train"]) + list(sp.get("train_extra", []))   # train_extra: video gán tay (đợt 23)
    if (DW / "index.json").exists() and sp.get("train_pseudo"):
        index.update({t["id"]: t for t in json.loads((DW / "index.json").read_text(encoding="utf-8"))})
        train_ids += sp["train_pseudo"]
    build(train_ids, index, bad, CAP_MIN, "train")
    build(sp[os.environ.get("DEV_PART", "dev")], index, set(), None, "dev")   # C5: DEV_PART=dev_v3 (chọn epoch theo dev v3)


if __name__ == "__main__":
    main()
