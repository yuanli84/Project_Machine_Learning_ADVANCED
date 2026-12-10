"""Đo Pipeline A một cách có thể so sánh: chạy file wav theo đúng thời gian thực rồi tóm tắt độ trễ, độ nhảy, CPU, WER.

  python tools/bench.py                                        # cấu hình mặc định
  python tools/bench.py --set mt.beam_draft=4 --set policy.k=2  # đổi tham số (đường dẫn theo engine/config.py)
  python tools/bench.py --runs 2 --json out.json                # chạy 2 lần lấy trung vị, ghi ra file

Chỉ số (ms trừ khi ghi khác; số nhỏ hơn là tốt hơn):
  first_vi     bắt đầu nói một câu → chữ tiếng Việt đầu tiên của câu đó hiện ra       (độ "nhanh nhạy" của phụ đề)
  draft_lag    có chữ tiếng Anh mới → bản dịch tạm tương ứng hiện ra                  (hàng đợi + thời gian dịch)
  prov_delay   VAD báo hết câu → bản chốt tạm hiện ra
  final_wait   một câu được chốt → bản Whisper của CHÍNH câu đó hiện ra (độ trễ bản cuối mà người xem cảm nhận)
  final_delay  VAD báo hết đoạn nói → bản Whisper của đoạn hiện ra
  whisper_batch số câu/đoạn được ghép vào một lần chạy Whisper (trung vị)
  flicker      số lần chữ Việt ĐÃ HIỆN bị đổi thành chữ khác trong lúc đang nói (không tính lần thay bằng bản chốt)
  mt_calls     số lần gọi Marian thật (không tính lần lấy từ cache)
  cpu          số nhân CPU dùng trung bình (thời gian CPU của tiến trình / thời gian chạy)
  wer_final    tỉ lệ lỗi từ của câu tiếng Anh cuối cùng so với samples/*.txt (nếu có)
"""
from __future__ import annotations
import argparse
import json
import re
import statistics
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.config import Cfg  # noqa: E402

KEYS = ["first_vi", "draft_lag", "prov_delay", "final_wait", "final_delay", "whisper_batch", "whisper_calls", "whisper_miss", "mt_draft", "mt_final", "whisper"]


def set_path(cfg, path: str, value: str) -> None:
    obj = cfg
    parts = path.split(".")
    for p in parts[:-1]:
        obj = getattr(obj, p)
    old = getattr(obj, parts[-1])
    if isinstance(old, bool):
        v = value.lower() in ("1", "true", "yes", "on")
    elif isinstance(old, int):
        v = int(value)
    elif isinstance(old, float):
        v = float(value)
    else:
        v = value
    setattr(obj, parts[-1], v)


def wer(ref: str, hyp: str) -> float:
    norm = lambda s: re.sub(r"[^a-z0-9' ]", " ", s.lower()).split()
    r, h = norm(ref), norm(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / max(1, len(r))


def run_once(wav: Path, sets: list[str], glossary: Path) -> dict:
    from engine.pipeline import LivePipeline
    from engine.capture import WavSource
    sys.path.insert(0, str(ROOT))
    from main import load_glossary_csv
    cfg = Cfg()
    for s in sets:
        k, v = s.split("=", 1)
        set_path(cfg, k, v)
    events: list[dict] = []
    pipe = LivePipeline(cfg, events.append, lambda *a: None)
    pipe.set_glossary(load_glossary_csv(glossary))
    if pipe.whisper.enabled:
        pipe.whisper.warm_up()
    calls = {"n": 0}
    orig = pipe.mt.ct2.translate_batch

    class Counting:                                      # đếm số lần Marian thật sự chạy
        def __getattr__(self, name):
            return getattr(pipe.mt.ct2_real, name)

        def translate_batch(self, *a, **kw):
            calls["n"] += 1
            return orig(*a, **kw)
    pipe.mt.ct2_real = pipe.mt.ct2
    pipe.mt.ct2 = Counting()

    c0, t0 = time.process_time(), time.perf_counter()
    pipe.run(WavSource(wav, cfg.capture, realtime=True), threading.Event())
    cpu = (time.process_time() - c0) / (time.perf_counter() - t0)

    snap = pipe.metrics.snapshot()
    out = {k: snap.get(k, {}).get("p50") for k in KEYS}
    out["whisper_calls"] = snap.get("whisper", {}).get("n", 0)
    out["whisper_miss"] = snap.get("whisper_miss", {}).get("n", 0)
    out.update({f"{k}_p95": snap.get(k, {}).get("p95") for k in ("first_vi", "draft_lag", "final_wait")})

    # độ nhảy: chữ đã hiện bị đổi
    shown: dict[int, list[str]] = {}
    flicker = drafts = 0
    finals: dict[int, dict] = {}
    for e in events:
        if e["type"] == "draft":
            drafts += 1
            cur = (e["stable"] + " " + e["tail"]).split()
            prev = shown.get(e["utt"], [])
            n = min(len(prev), len(cur))
            if prev[:n] != cur[:n]:
                flicker += 1
            shown[e["utt"]] = cur
        elif e["type"] == "final":
            finals[e["utt"]] = e
    out.update(flicker=flicker, drafts=drafts, mt_calls=calls["n"], cpu=round(cpu, 2))
    ref = wav.with_suffix(".txt")
    if ref.exists():
        hyp = " ".join(finals[u]["src"] for u in sorted(finals))
        out["wer_final"] = round(wer(ref.read_text(encoding="utf-8"), hyp), 3)
    out["_vi"] = [finals[u]["text"] for u in sorted(finals)]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", default=str(ROOT / "samples" / "test_long.wav"))
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--glossary", default=str(ROOT.parent.parent / "glossary.csv"))
    ap.add_argument("--json")
    ap.add_argument("--show-text", action="store_true")
    a = ap.parse_args()
    g = Path(a.glossary)
    if not g.exists():
        g = ROOT.parent / "glossary.csv"
    runs = [run_once(Path(a.wav), a.set, g) for _ in range(a.runs)]
    res = {}
    for k in runs[0]:
        vals = [r[k] for r in runs if r.get(k) is not None]
        res[k] = runs[0][k] if k == "_vi" else (statistics.median(vals) if vals else None)
    print(f"cấu hình: {' '.join(a.set) or '(mặc định)'}   runs={a.runs}")
    for k, v in res.items():
        if k != "_vi":
            print(f"  {k:12s} {v}")
    if a.show_text:
        for t in res["_vi"]:
            print("   ", t)
    if a.json:
        Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
