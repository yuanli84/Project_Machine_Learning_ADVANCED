"""Đo nhận dạng giọng nói THEO GIỌNG và THEO TỐC ĐỘ NÓI trên bộ TED theo giọng (dev + test của split.json).

  python -I training/ted_accent/eval_asr_accent.py --label B0

Mỗi câu được cắt theo mốc thời gian (đệm 0,2 s hai đầu) rồi cho từng model nghe riêng, giống lượt hai của app (Whisper nghe lại
từng câu). Model: Zipformer lớn INT8 (bản tạm của app), Whisper base.en và small.en (faster-whisper INT8, beam 3 như app).
Đáp án là phụ đề EN do người làm, chuẩn hoá (viết thường, bỏ dấu câu). Phụ đề có thể lược bớt từ, nên WER ở đây có một "sàn"
không về 0 được; so sánh GIỮA các model và GIỮA các giọng vẫn công bằng vì cùng đáp án.
Kèm số lỗi thay / xoá / chèn: nói nhanh thường làm tăng lỗi xoá (mất chữ), giọng lạ thường làm tăng lỗi thay (nghe nhầm).
"""
import argparse
import json
import re
import sys
import time
import wave
from dataclasses import replace
from pathlib import Path

import jiwer
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset" / "ted_accent"
sys.path.insert(0, str(ROOT / "pipeline_a"))
from engine.asr import StreamingAsr          # noqa: E402
from engine.config import pick_asr            # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training" / "ted_accent"))
from layout import talk_dir  # noqa: E402

PAD = 0.2        # Zipformer: đệm 0,2 s (giữ nguyên để so với C1)
PAD_W = 0.4      # Whisper: như app (WhisperCfg.pad_s), rồi chỉ giữ từ có điểm giữa nằm trong câu (refine.select_words)
SPEED = [("chậm <2", 0, 2.0), ("vừa 2–3", 2.0, 3.0), ("nhanh >3", 3.0, 99)]


def norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", s)).strip()


def clips(ids: list[str]):
    for tid in ids:
        segs = [json.loads(x) for x in (talk_dir(tid) / "segments.jsonl").read_text(encoding="utf-8").splitlines()]
        with wave.open(str(talk_dir(tid) / "audio.wav")) as w:
            sr = w.getframerate()
            audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        for s in segs:
            if norm(s["en"]):
                lead = min(PAD_W, s["start"])
                a = audio[int((s["start"] - lead) * sr): int((s["end"] + PAD_W) * sr)]
                yield tid, s, (a, lead)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--parts", nargs="+", default=["dev", "test"])
    ap.add_argument("--models", nargs="+", default=["zipformer", "base.en", "small.en"],
                    help="zipformer | zipformer_agc | base.en | small.en | đường dẫn model CTranslate2 (B1...)")
    ap.add_argument("--no-ts", action="store_true",
                    help="giải mã Whisper KHÔNG có token mốc thời gian (vẫn lấy thời gian từng từ qua attention)")
    a = ap.parse_args()
    a_no_ts = a.no_ts
    split = json.loads((DS / "split.json").read_text(encoding="utf-8"))["split"]
    index = {t["id"]: t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))}
    from faster_whisper import WhisperModel
    res: dict = {"label": a.label}
    for part in a.parts:
        items = list(clips(split[part]))
        refs = [norm(s["en"]) for _, s, _ in items]
        res[part] = {"cau": len(items)}
        for m in a.models:
            t0 = time.time()
            if m.split(":")[0] in ("zipformer", "zipformer_agc"):
                # zipformer_agc: cùng model, bật tự cân bằng âm lượng (C1); đưa âm thanh theo chunk 160 ms như app,
                # trạng thái AGC giữ qua các câu của một bài và đặt lại khi sang bài mới.
                # "zipformer_agc:<thư mục>": model Zipformer khác (vd. bản finetune C3), cùng tên file với bản lớn.
                kind, _, mdir = m.partition(":")
                cfg = replace(pick_asr("big"), agc_target=0.07 if kind == "zipformer_agc" else 0.0)
                if mdir:
                    cfg = replace(cfg, dir=Path(mdir))
                asr = StreamingAsr(cfg)
                hyps, cur = [], None
                for tid, s, (au, lead) in items:
                    x = au[int((lead - min(PAD, lead)) * 16000): int((lead + s["end"] - s["start"] + PAD) * 16000)]
                    if asr.agc and tid != cur:
                        asr.agc.level, cur = 0.0, tid
                    for k in range(0, len(x), 2560):
                        asr.feed(x[k:k + 2560])
                    hyps.append(norm(asr.finish()))
            else:
                wm = WhisperModel(m, device="cpu", compute_type="int8", cpu_threads=4,
                                  download_root=str(ROOT / "pipeline_a" / "models" / "whisper"))
                # đúng cách app gọi Whisper (engine/refine.py): temperature 0 cố định, có mốc thời gian từng từ,
                # rồi chỉ giữ từ có điểm giữa nằm trong câu (bỏ nửa từ của câu bên cạnh lọt vào phần đệm)
                hyps = []
                for _, s, (au, lead) in items:
                    segs, _ = wm.transcribe(au, beam_size=3, language="en", temperature=0.0, word_timestamps=True,
                                            condition_on_previous_text=False, without_timestamps=a_no_ts, vad_filter=False)
                    dur = s["end"] - s["start"]
                    words = [w.word for sg in segs for w in (sg.words or []) if lead <= (w.start + w.end) / 2 <= lead + dur]
                    hyps.append(norm("".join(words)))
            rows = {}
            groups = {}
            for (tid, s, _), r, h in zip(items, refs, hyps):
                groups.setdefault(("giong", index[tid]["accent"]), []).append((r, h))
                sp = next(n for n, lo, hi in SPEED if lo <= s["wps"] < hi)
                groups.setdefault(("toc_do", sp), []).append((r, h))
                groups.setdefault(("bai", tid), []).append((r, h))      # theo bài: để tính lại khi bỏ một bài (vd. bài dev bị rò rỉ người nói)
            for (kind, g), pairs in sorted(groups.items()):
                o = jiwer.process_words([p[0] for p in pairs], [p[1] or "<trong>" for p in pairs])
                n = sum(len(p[0].split()) for p in pairs)
                rows[f"{kind}:{g}"] = {"cau": len(pairs), "tu": n, "loi": o.substitutions + o.deletions + o.insertions,
                                       "wer_%": round(100 * o.wer, 2),
                                       "thay_%": round(100 * o.substitutions / n, 2), "xoa_%": round(100 * o.deletions / n, 2),
                                       "chen_%": round(100 * o.insertions / n, 2)}
            allw = jiwer.wer(refs, [h or "<trong>" for h in hyps])
            res[part][m] = {"wer_%": round(100 * allw, 2), "phut_xu_ly": round((time.time() - t0) / 60, 1), "nhom": rows}
            print(f"[{part}] {m}: WER {100 * allw:.2f}% ({len(items)} câu, {(time.time() - t0) / 60:.1f} phút)", flush=True)
            for k, v in rows.items():
                if not k.startswith("bai:"):
                    print(f"     {k:22} {v}", flush=True)
    out = ROOT / "training" / "runs" / "asr_accent"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.label}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("XONG", out / f"{a.label}.json")


if __name__ == "__main__":
    main()
