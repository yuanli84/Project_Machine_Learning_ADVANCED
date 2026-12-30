"""B3: chấm độ khớp giữa lời nói và phụ đề của từng câu TRAIN, bằng Whisper small.en (GPU), để lọc câu có phụ đề lược bớt.

  python score_train_labels.py

Ra dataset/ted_accent/label_scores.jsonl: mỗi dòng {id bài, số thứ tự câu, wer}. WER cao nghĩa là phụ đề khác lời nói
(thường là lược bớt từ, như B0 đã gợi ý qua lỗi chèn), hoặc mốc thời gian lệch. Chỉ chấm phần train, không đụng dev/test.
Hạn chế, ghi trong báo cáo: lọc bằng Whisper sẽ giữ lại câu mà Whisper vốn nghe tốt, nên dữ liệu còn lại dễ hơn một chút.
"""
import json
import re
import sys
import wave
from pathlib import Path

import jiwer
import numpy as np
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training" / "ted_accent"))
from layout import talk_dir  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset" / "ted_accent"
SR, PAD, BATCH = 16000, 0.2, 16


def norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", s)).strip()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    split = json.loads((DS / "split.json").read_text(encoding="utf-8"))["split"]
    proc = WhisperProcessor.from_pretrained("openai/whisper-small.en")
    model = WhisperForConditionalGeneration.from_pretrained("openai/whisper-small.en", torch_dtype=torch.float16).cuda().eval()
    path = DS / "label_scores.jsonl"
    done = {json.loads(x)["id"] for x in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()
    out = path.open("a", encoding="utf-8")       # nối thêm: bài đã chấm ở lần trước giữ nguyên, chỉ chấm bài mới
    talk_ids = split["train"] + split.get("train_extra", [])     # train_extra: bài train gán tay (đợt 23)
    for n, tid in enumerate(talk_ids):
        if tid in done:
            continue
        with wave.open(str(talk_dir(tid) / "audio.wav")) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        segs = [json.loads(x) for x in (talk_dir(tid) / "segments.jsonl").read_text(encoding="utf-8").splitlines()]
        items = [(k, s) for k, s in enumerate(segs) if norm(s["en"]) and 0.5 <= s["end"] - s["start"] <= 29]
        for b in range(0, len(items), BATCH):
            chunk = items[b:b + BATCH]
            clips = [audio[int(max(0, s["start"] - PAD) * SR): int((s["end"] + PAD) * SR)] for _, s in chunk]
            feats = proc.feature_extractor(clips, sampling_rate=SR, return_tensors="pt").input_features.half().cuda()
            with torch.no_grad():
                ids = model.generate(feats, num_beams=3, max_new_tokens=200)
            hyps = proc.batch_decode(ids, skip_special_tokens=True)
            for (k, s), h in zip(chunk, hyps):
                r = norm(s["en"])
                out.write(json.dumps({"id": tid, "k": k, "wer": round(jiwer.wer(r, norm(h) or "<trong>"), 3)}) + "\n")
        print(f"  {n + 1}/{len(talk_ids)} bài", flush=True)
    out.close()
    print("XONG", flush=True)


if __name__ == "__main__":
    main()
