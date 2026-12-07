"""Tải các model của Pipeline A vào models/.

  python tools/download_models.py                    # Silero VAD + ASR nhỏ 20M + model dấu câu + Whisper small.en
  python tools/download_models.py --asr big          # thêm Zipformer lớn (chính xác hơn, engine tự dùng nếu có)
  python tools/download_models.py --whisper base.en  # Whisper nhỏ hơn cho máy yếu (hoặc off để bỏ qua)
Model dịch Marian: python tools/convert_mt.py --kind marian
"""
import argparse, sys, tarfile, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "models"
GH = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
ASR = {
    "small": "sherpa-onnx-streaming-zipformer-en-20M-2023-02-17",
    "big": "sherpa-onnx-streaming-zipformer-en-2023-06-26",
}
PUNCT = "sherpa-onnx-online-punct-en-2024-08-06"
VAD = "https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx"


def fetch_tar(url: str, name: str) -> None:
    if (ROOT / name).exists():
        print("đã có:", name)
        return
    print("tải:", name)
    tgz = ROOT / (name + ".tar.bz2")
    urllib.request.urlretrieve(url, tgz)
    with tarfile.open(tgz) as t:
        t.extractall(ROOT)
    tgz.unlink()


ap = argparse.ArgumentParser()
ap.add_argument("--asr", choices=ASR, default="small")
ap.add_argument("--whisper", default="small.en", help="off | tiny.en | base.en | small.en")
a = ap.parse_args()
ROOT.mkdir(exist_ok=True)
if not (ROOT / "silero_vad.onnx").exists():
    urllib.request.urlretrieve(VAD, ROOT / "silero_vad.onnx")
fetch_tar(GH + "asr-models/" + ASR["small"] + ".tar.bz2", ASR["small"])
if a.asr == "big":
    fetch_tar(GH + "asr-models/" + ASR["big"] + ".tar.bz2", ASR["big"])
fetch_tar(GH + "punctuation-models/" + PUNCT + ".tar.bz2", PUNCT)
if a.whisper != "off":
    sys.path.insert(0, str(ROOT.parent))
    from faster_whisper import WhisperModel
    print(f"tải Whisper {a.whisper} (lần đầu ~75–480 MB)...")
    WhisperModel(a.whisper, device="cpu", compute_type="int8", download_root=str(ROOT / "whisper"))
print("xong. Thư mục model:", ROOT)
