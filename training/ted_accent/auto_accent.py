"""Đoán giọng tự động (gợi ý, KHÔNG thay người nghe) bằng model CommonAccent ECAPA (SpeechBrain,
Jzuluaga/accent-id-commonaccent_ecapa, train trên Common Voice, 16 giọng tiếng Anh).

Model chỉ biết các giọng: us, canada, england, scotland, wales, ireland, australia, newzealand, indian, african,
hongkong, malaysia, singapore, philippines, bermuda, southatlandtic. Không có giọng Việt, Trung, Nhật, Hàn, Ý, Pháp,
Mỹ Latin, Trung Đông. Vì vậy:
  - nhóm model biết (us, uk, australia, india, africa): kiểm tra được "đúng nhóm hay không";
  - nhóm model không biết: chỉ cảnh báo được khi model rất chắc đó là giọng bản xứ (có thể người nói không thuộc nhóm).
Mỗi bài nghe 3 đoạn 10 s (ở 1/3, 1/2, 2/3 bài) rồi cộng xác suất.

  <venv có speechbrain>/python training/ted_accent/auto_accent.py
"""
import csv
import json
import sys
from pathlib import Path

import soundfile as sf
import torch
from speechbrain.inference.classifiers import EncoderClassifier
from speechbrain.utils.fetching import LocalStrategy
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training" / "ted_accent"))
from layout import talk_dir  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset" / "ted_accent"
CSV = Path(__file__).resolve().parent / "review_accents.csv"
GROUP = {"us": "us", "canada": "us", "england": "uk", "scotland": "uk", "wales": "uk", "ireland": "uk",
         "australia": "australia", "newzealand": "australia", "indian": "india", "african": "africa",
         "hongkong": "asia_english", "malaysia": "asia_english", "singapore": "asia_english", "philippines": "asia_english"}
KNOWN = {"us", "uk", "australia", "india", "africa"}
NATIVE = {"us", "uk", "australia"}


def windows(segs: list[dict]) -> list[float]:
    return [segs[int(len(segs) * f)]["start"] for f in (1 / 3, 1 / 2, 2 / 3)]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    clf = EncoderClassifier.from_hparams(source="Jzuluaga/accent-id-commonaccent_ecapa",
                                         savedir=str(DS / "_review" / "model_commonaccent"),
                                         local_strategy=LocalStrategy.COPY)   # Windows không cho tạo symlink
    labels = clf.hparams.label_encoder.decode_ndim(list(range(len(clf.hparams.label_encoder))))
    index = {t["id"]: t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))}
    rows = list(csv.DictReader(CSV.open(encoding="utf-8-sig")))
    for row in rows:
        t = index[row["id"]]
        segs = [json.loads(ln) for ln in (talk_dir(t["id"]) / "segments.jsonl").read_text(encoding="utf-8").splitlines()]
        audio, sr = sf.read(str(talk_dir(t["id"]) / "audio.wav"), dtype="float32")
        probs = torch.zeros(len(labels))
        for s in windows(segs):
            clip = torch.from_numpy(audio[int(s * sr): int((s + 10) * sr)]).unsqueeze(0)
            out_prob, _, _, _ = clf.classify_batch(clip)
            probs += out_prob.squeeze(0).exp() if out_prob.max() <= 0 else out_prob.squeeze(0)
        probs /= probs.sum()
        top = torch.topk(probs, 3)
        names = [labels[i] for i in top.indices.tolist()]
        best, conf = GROUP.get(names[0], names[0]), float(top.values[0])
        want = t["accent"]
        if want in KNOWN:
            verdict = "khớp" if best == want else f"KHÔNG khớp (máy nghe như {best})"
        elif best in NATIVE and conf >= 0.8:
            verdict = f"NGHI NGỜ: máy rất chắc là giọng {best}"
        else:
            verdict = "máy không nhận được nhóm này, cần nghe"
        row["may_doan"] = ", ".join(f"{n} {float(p):.2f}" for n, p in zip(names, top.values.tolist()))
        row["may_ket_luan"] = verdict
        print(f"{want:12} {row['id']}  {row['may_doan']:45}  {verdict}", flush=True)
    fields = list(rows[0].keys())
    with CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print("đã ghi", CSV)


if __name__ == "__main__":
    main()
