"""Chạy Pipeline A ở chế độ console.

  python main.py --wav samples/test_long.wav --show-src
  python main.py --loopback                      # Windows: dịch âm thanh đang phát ra loa
  python main.py --wav x.wav --whisper off       # tắt lượt hai (so sánh với baseline)
"""
import argparse
from pathlib import Path
from engine.config import Cfg, pick_asr
from engine.metrics import Metrics, now
from engine.vad import SileroVad
from engine.asr import StreamingAsr
from engine.punct import make_punctuator, NullPunctuator
from engine.refine import WhisperRefiner
from engine.translate import Translator
from engine.pipeline import Engine, Event
from engine.audio import WavSource, LoopbackSource


def build(a, cfg: Cfg):
    """Nạp mọi model theo tham số dòng lệnh. Dùng chung cho main.py và tools/eval_stream.py."""
    cfg.asr = pick_asr(a.asr)
    cfg.whisper.model = a.whisper
    cfg.punct.enabled = not a.no_punct
    vad, asr, mt = SileroVad(cfg.vad), StreamingAsr(cfg.asr), Translator(cfg.mt)
    mt.translate("warm up")                      # tránh tính phí khởi động vào độ trễ
    mt_final = None
    if a.final_nllb:
        import copy
        c2 = copy.deepcopy(cfg.mt)
        c2.kind, c2.hf_name = "nllb", "facebook/nllb-200-distilled-600M"
        c2.ct2_dir = c2.ct2_dir.parent / "nllb-600m-ct2"
        mt_final = Translator(c2)
        mt_final.translate("warm up")
    punct = make_punctuator(cfg.punct)
    refiner = WhisperRefiner(cfg.whisper)
    refiner.load()
    print(f"[init] ASR={cfg.asr.dir.name}  dấu câu={'có' if not isinstance(punct, NullPunctuator) else 'không'}"
          f"  Whisper={cfg.whisper.model}")
    return vad, asr, mt, mt_final, punct, refiner


def add_model_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--asr", default="auto", choices=["auto", "small", "big"])
    ap.add_argument("--whisper", default=Cfg().whisper.model, choices=list(Cfg().whisper.allowed),
                    help="Whisper chốt câu (lượt hai). off = baseline chỉ có Zipformer")
    ap.add_argument("--no-punct", action="store_true", help="tắt model dấu câu (baseline: chỉ ngắt câu theo VAD)")
    ap.add_argument("--final-nllb", action="store_true",
                    help="dùng NLLB cho bản chốt (bản tạm vẫn dùng Marian cho nhanh)")


def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--wav")
    g.add_argument("--loopback", action="store_true")
    ap.add_argument("--fast", action="store_true", help="wav chạy nhanh hơn thời gian thực (không đo độ trễ được)")
    ap.add_argument("--log", default="logs/latency.jsonl")
    ap.add_argument("--show-src", action="store_true")
    ap.add_argument("--show-draft", action="store_true", help="in cả bản tạm (mặc định chỉ in bản chốt)")
    add_model_args(ap)
    a = ap.parse_args()

    cfg = Cfg()
    Path(a.log).parent.mkdir(exist_ok=True)
    metrics = Metrics(Path(a.log))
    t_start = now()

    def show(e: Event) -> None:
        ts = f"[{e.t - t_start:6.2f}s]"
        if e.type == "src":
            if a.show_src:
                print(f"{ts} EN    #{e.utt} {e.src}")
        elif e.type == "draft":
            if a.show_draft:
                print(f"{ts} DRAFT #{e.utt} {e.stable} \033[2m{e.tail}\033[0m")
        elif e.provisional:
            print(f"{ts} TẠM   #{e.utt} {e.text}  \033[2m({e.reason}: {e.src})\033[0m")
        else:
            fixed = f"\n          Zipformer: {e.asr}" if e.asr and e.asr != e.src else ""
            print(f"{ts} CHỐT  #{e.utt} {e.text}\n          EN: {e.src}{fixed}")

    print("[init] nạp model...")
    vad, asr, mt, mt_final, punct, refiner = build(a, cfg)
    engine = Engine(cfg, asr, vad, mt, show, metrics, final_translator=mt_final, punct=punct, refiner=refiner)
    src = (WavSource(a.wav, cfg.audio.chunk_ms, realtime=not a.fast) if a.wav
           else LoopbackSource(cfg.audio.chunk_ms))
    t_start = now()
    try:
        for chunk, t_in in src:
            engine.push(chunk, t_in)
    except KeyboardInterrupt:
        pass
    finally:
        engine.close()
        print("\n" + metrics.report())


if __name__ == "__main__":
    main()
