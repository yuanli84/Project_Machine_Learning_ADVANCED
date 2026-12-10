"""Tải các model PRETRAINED của Pipeline A vào models/ (chỉ tải một lần).

  python tools/download_models.py                 # VAD + Zipformer + dấu câu + Whisper small.en
  python tools/download_models.py --whisper base.en
  python tools/download_models.py --no-whisper

| model | nguồn | dung lượng |
|---|---|---|
| silero_vad.onnx | github.com/snakers4/silero-vad (bản đóng gói của sherpa-onnx) | 0,6 MB |
| sherpa-onnx-streaming-zipformer-en-2023-06-26 | k2-fsa/icefall, train LibriSpeech + GigaSpeech | ~75 MB (int8) |
| sherpa-onnx-online-punct-en-2024-08-06 | CNN-BiLSTM dấu câu + chữ hoa | ~7 MB (int8) |
| faster-whisper small.en | Systran/faster-whisper-small.en (Hugging Face) | ~250 MB |
Model dịch Marian: python tools/convert_mt.py
"""
import argparse
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
GH = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
ARCHIVES = {
    "sherpa-onnx-streaming-zipformer-en-2023-06-26": GH + "asr-models/sherpa-onnx-streaming-zipformer-en-2023-06-26.tar.bz2",
    "sherpa-onnx-online-punct-en-2024-08-06": GH + "punctuation-models/sherpa-onnx-online-punct-en-2024-08-06.tar.bz2",
}
# file float32 lớn đi kèm, app chỉ dùng bản int8 → xoá cho nhẹ
DROP = ("encoder-epoch-99-avg-1-chunk-16-left-128.onnx", "decoder-epoch-99-avg-1-chunk-16-left-128.onnx",
        "joiner-epoch-99-avg-1-chunk-16-left-128.onnx", "model.onnx")


def fetch(url: str, dst: Path) -> None:
    print("tải:", url)
    urllib.request.urlretrieve(url, dst)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--whisper", default="small.en")
    ap.add_argument("--no-whisper", action="store_true")
    a = ap.parse_args()
    MODELS.mkdir(exist_ok=True)

    vad = MODELS / "silero_vad.onnx"
    if not vad.exists():
        fetch(GH + "asr-models/silero_vad.onnx", vad)
    else:
        print("đã có:", vad.name)

    for name, url in ARCHIVES.items():
        d = MODELS / name
        if d.exists():
            print("đã có:", name)
            continue
        with tempfile.TemporaryDirectory() as tmp:
            arc = Path(tmp) / "m.tar.bz2"
            fetch(url, arc)
            with tarfile.open(arc) as t:
                t.extractall(MODELS)
        for f in DROP:
            (d / f).unlink(missing_ok=True)

    sys.path.insert(0, str(ROOT))
    from engine.asr_stream import ensure_bpe_vocab
    ensure_bpe_vocab(MODELS / "sherpa-onnx-streaming-zipformer-en-2023-06-26")
    print("bpe.vocab cho hotwords: xong")

    if not a.no_whisper:
        from faster_whisper import WhisperModel
        print(f"tải Whisper {a.whisper} (Hugging Face)...")
        WhisperModel(a.whisper, device="cpu", compute_type="int8", download_root=str(MODELS / "whisper"))
    print("xong:", MODELS)


if __name__ == "__main__":
    main()
