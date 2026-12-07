"""Chạy Pipeline C ở chế độ console (không cần backend/giao diện), tiện để đánh giá.

  python main.py video.mp4                         # in từng câu EN + VI, ghi video.vi.srt bên cạnh
  python main.py video.mp4 --whisper base.en --mt nllb --srt both
"""
import argparse, sys, threading
from pathlib import Path
from engine.config import Cfg
from engine.glossary import Glossary
from engine.offline import OfflineRunner
from engine_server import load_translators


def fmt(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main() -> None:
    cfg = Cfg()
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--whisper", default=cfg.whisper.default, choices=cfg.whisper.allowed)
    ap.add_argument("--mt", default="marian", choices=["marian", "nllb"])
    ap.add_argument("--srt", default="vi", choices=["en", "vi", "both", "none"])
    a = ap.parse_args()

    cues: dict[int, dict] = {}
    result: dict = {}

    def on(e: dict) -> None:
        t = e["type"]
        if t == "c_cue":
            cues[e["idx"]] = {"start": e["start"], "end": e["end"], "en": e["en"], "vi": ""}
        elif t == "c_vi":
            c = cues[e["idx"]]; c["vi"] = e["vi"]
            print(f"[{fmt(c['start'])}] {c['en']}\n               {c['vi']}", flush=True)
        elif t == "c_progress" and e["phase"] == "loading":
            print(f"nạp Whisper {a.whisper}...", flush=True)
        elif t in ("c_done", "c_error"):
            result.update(e)

    print("nạp model dịch...", flush=True)
    runner = OfflineRunner(cfg.whisper, load_translators(cfg), Glossary().translate, on, cfg.sentence)
    runner.run(0, a.video, a.whisper, a.mt, threading.Event())
    if result.get("type") == "c_error":
        sys.exit("Lỗi: " + result["message"])
    print(f"\nXong: {result['cues']} câu, video dài {result['duration']:.0f}s, xử lý {result['seconds']}s")
    if a.srt != "none":
        out = Path(a.video).with_suffix(f".{a.srt}.srt")
        blocks = []
        for i, c in enumerate(sorted(cues.values(), key=lambda c: c["start"]), 1):
            text = c["en"] if a.srt == "en" else c["vi"] if a.srt == "vi" else f"{c['en']}\n{c['vi']}"
            blocks.append(f"{i}\n{fmt(c['start'])} --> {fmt(c['end'])}\n{text}\n")
        out.write_text("\n".join(blocks), encoding="utf-8")
        print("Đã ghi", out)


if __name__ == "__main__":
    main()
