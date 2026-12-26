"""C3: chuyển bộ TED theo giọng sang dạng dữ liệu của icefall (lhotse CutSet + fbank 80 chiều). Chạy TRONG container.

  python /work/prep_ted.py

- train: phần train của split.json, bỏ câu có WER(Whisper small.en, phụ đề) > 0,3 (như B3), mỗi giọng tối đa 41,4 phút (như B).
- dev: phần dev của split.json (không lọc, để đo trung thực).
- Chữ: VIẾT HOA, chỉ giữ A-Z, dấu ' và khoảng trắng, như LibriSpeech mà model đã học (bộ BPE 500 không có chữ số, dấu câu).
  Câu có chữ số bị bỏ, vì không đọc thành chữ được mà không có công cụ đọc số.
"""
import json
import random
import re
from pathlib import Path

from lhotse import CutSet, Fbank, FbankConfig, LilcomChunkyWriter, Recording, RecordingSet, SupervisionSegment, SupervisionSet

DS = Path("/data")
OUT = Path("/work/data")
MAX_WER, CAP_MIN, SEED = 0.3, 41.4, 42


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
    for tid in ids:
        recs.append(Recording.from_file(DS / tid / "audio.wav", recording_id=tid))
        for k, ln in enumerate((DS / tid / "segments.jsonl").read_text(encoding="utf-8").splitlines()):
            s = json.loads(ln)
            text, dur = norm(s["en"]), s["end"] - s["start"]
            if text and 1.0 <= dur <= 20.0 and (tid, k) not in bad:
                by_acc.setdefault(index[tid]["accent"], []).append(
                    SupervisionSegment(id=f"{tid}_{k:04d}", recording_id=tid, start=s["start"], duration=dur,
                                       channel=0, text=text, language="English", speaker=tid))
    rng = random.Random(SEED)
    for acc, items in sorted(by_acc.items()):
        rng.shuffle(items)
        mins = 0.0
        for sp in items:
            if cap is not None and mins >= cap:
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
    build(sp["train"], index, bad, CAP_MIN, "train")
    build(sp["dev"], index, set(), None, "dev")


if __name__ == "__main__":
    main()
