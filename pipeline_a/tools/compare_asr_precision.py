"""So sánh Zipformer lớn int8 (~68 MB) với fp32 (~252 MB, bản gốc chưa nén). Chỉ đo khâu ASR, cấu hình như app
(greedy, num_threads của AsrCfg, mỗi lần đưa 160 ms âm thanh).

  python tools/compare_asr_precision.py --phost 31
  python tools/compare_asr_precision.py --wav samples/youtube/tedx.wav --vtt samples/youtube/tedx.en.vtt --name tedx

Chỉ số: WER so với bản ghi chuẩn, thời gian giải mã / độ dài âm thanh (RTF), thời gian xử lý mỗi chunk 160 ms
(p50/p95, quyết định độ trễ realtime), thời gian nạp và RAM tăng thêm khi nạp model.
"""
import argparse
import gc
import json
import html
import re
import statistics
import sys
import time
import wave
from dataclasses import replace
from pathlib import Path

import jiwer
import numpy as np
import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine.asr import StreamingAsr      # noqa: E402
from engine.config import pick_asr       # noqa: E402

SR, CHUNK_S = 16000, 0.16


def read_wav(p: Path) -> np.ndarray:
    with wave.open(str(p)) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2, f"{p}: cần wav 16 kHz mono 16-bit"
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def read_vtt(p: Path) -> str:
    out: list[str] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line == "WEBVTT" or "-->" in line or line.isdigit() or line.startswith(("Kind:", "Language:", "NOTE")):
            continue
        line = html.unescape(re.sub(r"<[^>]+>", "", line)).replace("\xa0", " ")
        if not out or out[-1] != line:
            out.append(line)
    return " ".join(out)


def norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s)            # (Applause), [Music]
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def decode(asr: StreamingAsr, audio: np.ndarray) -> tuple[str, list[float], float]:
    n = int(SR * CHUNK_S)
    per_chunk = []
    t0 = time.perf_counter()
    for i in range(0, len(audio), n):
        t = time.perf_counter()
        asr.stream.accept_waveform(SR, audio[i:i + n])
        while asr.rec.is_ready(asr.stream):
            asr.rec.decode_stream(asr.stream)
        per_chunk.append(time.perf_counter() - t)
    text = asr.finish()
    return text, per_chunk, time.perf_counter() - t0


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--phost", type=int, default=0, help="số bài PhoST dev đầu tiên")
    ap.add_argument("--wav")
    ap.add_argument("--vtt", help="phụ đề làm bản ghi chuẩn cho --wav")
    ap.add_argument("--name", default="")
    a = ap.parse_args()

    items: list[tuple[str, np.ndarray, str]] = []
    if a.phost:
        folder = ROOT / "samples" / "phost" / "dev"
        for w in sorted(folder.glob("*.wav"))[:a.phost]:
            items.append((w.stem, read_wav(w), (folder / f"{w.stem}.en.txt").read_text(encoding="utf-8")))
    if a.wav:
        items.append((a.name or Path(a.wav).stem, read_wav(Path(a.wav)), read_vtt(Path(a.vtt))))
    if not items:
        sys.exit("Cần --phost N hoặc --wav ... --vtt ...")
    audio_s = sum(len(x[1]) for x in items) / SR
    refs = [norm(x[2]) for x in items]

    big = pick_asr("big")
    base = big.suffix.removesuffix(".int8")
    proc = psutil.Process()
    res: dict = {"data": a.name or ("phost_dev_" + str(a.phost)), "items": len(items), "audio_min": round(audio_s / 60, 1)}
    hyps_by: dict[str, list[str]] = {}
    for prec, suffix in (("int8", base + ".int8"), ("fp32", base)):
        gc.collect()
        rss0 = proc.memory_info().rss
        t = time.perf_counter()
        asr = StreamingAsr(replace(big, suffix=suffix))
        load_s = time.perf_counter() - t
        ram_mb = (proc.memory_info().rss - rss0) / 2**20
        hyps, chunks, dec_s = [], [], 0.0
        for name, audio, _ in items:
            text, pc, d = decode(asr, audio)
            hyps.append(norm(text)); chunks += pc; dec_s += d
            print(f"  [{prec}] {name}: {len(audio) / SR:.0f}s âm thanh, giải mã {d:.1f}s", flush=True)
        hyps_by[prec] = hyps
        ms = sorted(c * 1000 for c in chunks)
        res[prec] = {"wer_%": round(100 * jiwer.wer(refs, hyps), 2), "rtf": round(dec_s / audio_s, 3),
                     "chunk_ms_p50": round(statistics.median(ms), 1), "chunk_ms_p95": round(ms[int(0.95 * len(ms))], 1),
                     "load_s": round(load_s, 2), "ram_mb": round(ram_mb)}
        del asr

    res["fp32_vs_int8_khac_%"] = round(100 * jiwer.wer(hyps_by["int8"], hyps_by["fp32"]), 2)
    print(f"\n=== {res['data']}: {res['items']} file, {res['audio_min']} phút âm thanh ===")
    print(f"{'':6}{'WER %':>8}{'RTF':>8}{'chunk p50 ms':>14}{'chunk p95 ms':>14}{'nạp s':>8}{'RAM MB':>8}")
    for prec in ("int8", "fp32"):
        r = res[prec]
        print(f"{prec:6}{r['wer_%']:>8}{r['rtf']:>8}{r['chunk_ms_p50']:>14}{r['chunk_ms_p95']:>14}{r['load_s']:>8}{r['ram_mb']:>8}")
    print("Hai bản ra chữ khác nhau:", res["fp32_vs_int8_khac_%"], "% số từ")
    out = ROOT / "logs" / f"asr_precision-{res['data']}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("đã ghi", out)


if __name__ == "__main__":
    main()
