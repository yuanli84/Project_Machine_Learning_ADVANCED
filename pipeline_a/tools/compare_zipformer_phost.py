"""So hai model Zipformer trên PhoST dev (giọng TED chuẩn, nghe nguyên bài như app), để kiểm tra model finetune không "quên"
giọng chuẩn. Dùng lại cách giải mã của compare_asr_precision.py; AGC theo cấu hình app (AsrCfg.agc_target).

  python tools/compare_zipformer_phost.py --dirs models/sherpa-onnx-streaming-zipformer-en-2023-06-26 ../training/zipformer_ft/onnx_c3
"""
import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

import jiwer

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from compare_asr_precision import SR, norm, read_wav   # noqa: E402
from engine.asr import StreamingAsr                     # noqa: E402
from engine.config import pick_asr                      # noqa: E402

CHUNK = int(SR * 0.16)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dirs", nargs="+", required=True)
    ap.add_argument("--talks", type=int, default=31)
    a = ap.parse_args()
    folder = ROOT / "samples" / "phost" / "dev"
    wavs = sorted(folder.glob("*.wav"))[:a.talks]
    refs = [norm((folder / f"{w.stem}.en.txt").read_text(encoding="utf-8")) for w in wavs]
    audios = [read_wav(w) for w in wavs]
    res = {}
    for d in a.dirs:
        asr = StreamingAsr(replace(pick_asr("big"), dir=Path(d)))
        t0, hyps = time.time(), []
        for au in audios:
            if asr.agc:
                asr.agc.level = 0.0
            for k in range(0, len(au), CHUNK):
                asr.stream.accept_waveform(SR, asr.agc(au[k:k + CHUNK]) if asr.agc else au[k:k + CHUNK])
                while asr.rec.is_ready(asr.stream):
                    asr.rec.decode_stream(asr.stream)
            hyps.append(norm(asr.finish()))
        o = jiwer.process_words(refs, hyps)
        n = sum(len(r.split()) for r in refs)
        res[d] = {"wer_%": round(100 * o.wer, 2), "thay_%": round(100 * o.substitutions / n, 2),
                  "xoa_%": round(100 * o.deletions / n, 2), "chen_%": round(100 * o.insertions / n, 2),
                  "phut": round((time.time() - t0) / 60, 1)}
        print(d, res[d], flush=True)
    out = ROOT / "logs" / f"zipformer_phost-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("đã ghi", out)


if __name__ == "__main__":
    main()
