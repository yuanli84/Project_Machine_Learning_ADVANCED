"""Chạy Pipeline A từ console, không cần backend/giao diện — để xem từng khâu làm gì.

  python main.py --loopback                       # dịch thứ đang phát trên loa (mở YouTube rồi chạy)
  python main.py --wav samples/test_long.wav      # dịch file, giả lập thời gian thực
  python main.py --wav x.wav --fast               # chạy nhanh hết mức (không ngủ), để xem kết quả cuối
  python main.py --wav x.wav --show-drafts        # in cả bản dịch tạm (thấy wait-k + Stabilizer hoạt động)
  python main.py --wav x.wav --k 2 --agree 1      # thử policy khác
  python main.py --wav x.wav --whisper off        # chỉ Zipformer (so với có Whisper)
  python main.py --list                           # liệt kê loa để chọn --speaker
"""
from __future__ import annotations
import argparse
import csv
import json
import sys
import threading
import time
from pathlib import Path

from engine.config import Cfg, ROOT

GRAY, BOLD, GREEN, CYAN, RESET = "\033[90m", "\033[1m", "\033[32m", "\033[36m", "\033[0m"


def load_glossary_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for row in csv.reader(f):
            if len(row) >= 2 and row[0].strip() and not row[0].lstrip().startswith("#"):
                out.append({"from": row[0].strip(), "to": row[1].strip()})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--loopback", action="store_true")
    src.add_argument("--wav")
    src.add_argument("--list", action="store_true")
    ap.add_argument("--fast", action="store_true", help="wav: không giả lập thời gian thực")
    ap.add_argument("--speaker", help="một phần tên loa (mặc định: loa mặc định)")
    ap.add_argument("--k", type=int)
    ap.add_argument("--step", type=int)
    ap.add_argument("--hold", type=int)
    ap.add_argument("--agree", type=int)
    ap.add_argument("--whisper", help="off | tiny.en | base.en | small.en | distil-small.en")
    ap.add_argument("--glossary", default=str(ROOT.parent.parent / "glossary.csv"))
    ap.add_argument("--show-drafts", action="store_true")
    ap.add_argument("--jsonl", help="ghi mọi sự kiện ra file .jsonl để xem lại")
    a = ap.parse_args()

    if a.list:
        from engine.capture import list_speakers
        for s in list_speakers():
            print(" -", s)
        return

    cfg = Cfg()
    cfg.capture.speaker = a.speaker
    cfg.apply_settings({k: v for k, v in dict(k=a.k, step=a.step, holdLast=a.hold, agree=a.agree,
                                              whisper=a.whisper).items() if v is not None})
    log = lambda *x: print(GRAY + "[engine]", *x, RESET, file=sys.stderr, flush=True)
    jf = open(a.jsonl, "w", encoding="utf-8") if a.jsonl else None
    t0 = time.perf_counter()
    finals: dict[int, dict] = {}

    def emit(e: dict) -> None:
        if jf:
            jf.write(json.dumps({"t": round(time.perf_counter() - t0, 3), **e}, ensure_ascii=False) + "\n")
        t = f"{time.perf_counter() - t0:6.2f}s"
        if e["type"] == "draft" and a.show_drafts:
            print(f"{GRAY}{t} [tạm #{e['utt']}] {RESET}{BOLD}{e['stable']}{RESET} {GRAY}{e['tail']}{RESET}   "
                  f"{GRAY}← {e['src']}{RESET}")
        elif e["type"] == "final":
            finals[e["utt"]] = e
            tag = "chốt tạm" if e.get("provisional") else ("WHISPER" if e["reason"] == "whisper" else "chốt")
            col = CYAN if e.get("provisional") else GREEN
            print(f"{t} {col}[{tag} #{e['utt']}]{RESET} {e['text']}")
            print(f"{' ' * 8}{GRAY}EN: {e['src']}{RESET}")
            if e["reason"] == "whisper" and e.get("asr") and e["asr"] != e["src"]:
                print(f"{' ' * 8}{GRAY}(Zipformer nghe: {e['asr']}){RESET}")
        elif e["type"] == "status":
            log("trạng thái:", e["state"], e.get("message", ""))

    from engine.pipeline import LivePipeline
    from engine.capture import LoopbackSource, WavSource
    pipe = LivePipeline(cfg, emit, log)
    entries = load_glossary_csv(Path(a.glossary))
    pipe.set_glossary(entries)
    log(f"glossary: {len(entries)} mục, {len(pipe.corrector.hotwords)} hotwords")

    source = LoopbackSource(cfg.capture) if a.loopback else WavSource(a.wav, cfg.capture, realtime=not a.fast)
    stop = threading.Event()
    try:
        pipe.run(source, stop)
    except KeyboardInterrupt:
        stop.set()
    print("\n== Thời gian từng khâu (ms) ==")
    for k, v in pipe.metrics.snapshot().items():
        print(f"  {k:12s} n={v['n']:5d}  p50={v['p50']:7.1f}  p95={v['p95']:7.1f}  max={v['max']:7.1f}")
    if jf:
        jf.close()


if __name__ == "__main__":
    main()
