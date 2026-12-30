"""Đợt 23: sửa nhãn bài dev/test có nhãn đáng ngờ bằng đồng thuận với Whisper large-v3 (cách của đợt 13b, áp cho từng câu).

  training/.venv/Scripts/python.exe training/ted_accent/consensus_eval.py ID [ID ...]      (GPU, môi trường train)

Với mỗi câu: large-v3 nghe đúng đoạn âm thanh của câu (đệm 0,2 s), tính WER giữa nhãn và large-v3. Giữ câu có WER <= MAX_DISAGREE:
hai hệ thống độc lập (phụ đề YouTube / chủ kênh và large-v3) cùng nghe ra một lời. Câu bị bỏ thường là nhãn sai hoặc lệch thời gian.
Bản gốc lưu ở segments_goc.jsonl (chạy lại sẽ luôn lọc từ bản gốc), mỗi câu giữ lại có thêm agree_wer.
Hạn chế, ghi trong báo cáo: câu giữ lại là câu large-v3 nghe đúng, nên phần còn lại dễ hơn một chút.
"""
import json
import re
import sys
import wave
from pathlib import Path

import jiwer
import numpy as np
import torch
from transformers import pipeline

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout import talk_dir  # noqa: E402

DS = Path(__file__).resolve().parents[2] / "dataset" / "ted_accent"
SR, PAD, MAX_DISAGREE = 16000, 0.2, 0.2


def norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", s)).strip()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ids = sys.argv[1:]
    asr = pipeline("automatic-speech-recognition", model="openai/whisper-large-v3", torch_dtype=torch.float16, device=0, chunk_length_s=30, batch_size=1)
    index_p = DS / "index.json"
    index = {t["id"]: t for t in json.loads(index_p.read_text(encoding="utf-8"))}
    for tid in ids:
        folder = talk_dir(tid)
        goc = folder / "segments_goc.jsonl"
        if not goc.exists():
            (folder / "segments.jsonl").replace(goc)
        segs = [json.loads(x) for x in goc.read_text(encoding="utf-8").splitlines()]
        with wave.open(str(folder / "audio.wav")) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        clips = [audio[int(max(0, s["start"] - PAD) * SR): int((s["end"] + PAD) * SR)] for s in segs]
        outs = asr([{"raw": c, "sampling_rate": SR} for c in clips], generate_kwargs={"language": "en", "task": "transcribe"})
        kept = []
        for s, o in zip(segs, outs):
            r, h = norm(s["en"]), norm(o["text"])
            if not r:
                continue
            d = jiwer.wer(r, h or "trong")
            if d <= MAX_DISAGREE:
                kept.append({**s, "agree_wer": round(d, 3)})
        with open(folder / "segments.jsonl", "w", encoding="utf-8") as f:
            for s in kept:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
        sec = sum(s["end"] - s["start"] for s in kept)
        t = index[tid]
        t.update({"sentences": len(kept), "speech_min": round(sec / 60, 1), "sentences_goc": len(segs),
                  "label_filter": f"đồng thuận large-v3, WER <= {MAX_DISAGREE}"})
        print(f"{tid}: giữ {len(kept)}/{len(segs)} câu ({100 * len(kept) / max(1, len(segs)):.0f}%), {sec / 60:.1f} phút", flush=True)
    index_p.write_text(json.dumps(list(index.values()), ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
