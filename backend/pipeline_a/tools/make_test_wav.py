"""Tạo file giọng nói thử (giọng máy Piper, pretrained) cho Pipeline A: biết trước nội dung nên dễ so.

  pip install piper-tts
  python tools/make_test_wav.py --out samples/my_test.wav --text "First sentence." "Second sentence."
Model giọng: models/vits-piper-en_US-lessac-medium (tải từ github.com/k2-fsa/sherpa-onnx/releases, mục tts-models).
samples/test_long.wav (đi kèm) được tạo đúng bằng script này với 5 câu mặc định bên dưới.
Lưu ý: giọng máy sạch và đều hơn giọng người thật; muốn đánh giá nghiêm túc thì dùng ghi âm thật (TED, bài giảng).
"""
import argparse
import tarfile
import tempfile
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
VOICE = ROOT / "models" / "vits-piper-en_US-lessac-medium"
URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_US-lessac-medium.tar.bz2"
DEFAULT = [
    "Hello everyone, and welcome to today's lecture on machine learning.",
    "We will talk about neural networks, and how they learn from data.",
    "First, a model makes a prediction. Then we compare it with the correct answer, "
    "and we update the weights using gradient descent.",
    "This process is repeated many times until the error becomes small.",
    "Next week, we will use PyTorch to train a small transformer model on GitHub data.",
]

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=str(ROOT / "samples" / "test_long.wav"))
ap.add_argument("--text", nargs="*", default=DEFAULT)
ap.add_argument("--pause", type=float, default=0.9, help="giây im lặng giữa các câu")
a = ap.parse_args()

if not VOICE.exists():
    with tempfile.TemporaryDirectory() as tmp:
        arc = Path(tmp) / "v.tar.bz2"
        print("tải giọng Piper...")
        urllib.request.urlretrieve(URL, arc)
        with tarfile.open(arc) as t:
            t.extractall(VOICE.parent)

from piper import PiperVoice   # noqa: E402
import soundfile as sf         # noqa: E402
import soxr                    # noqa: E402

v = PiperVoice.load(str(VOICE / "en_US-lessac-medium.onnx"), config_path=str(VOICE / "en_US-lessac-medium.onnx.json"))
sr = v.config.sample_rate
parts = []
for t in a.text:
    parts.append(np.concatenate([c.audio_float_array for c in v.synthesize(t)]))
    parts.append(np.zeros(int(sr * a.pause), np.float32))
y = soxr.resample(np.concatenate(parts).astype(np.float32), sr, 16000)
sf.write(a.out, y, 16000, subtype="PCM_16")
print(f"xong: {a.out} ({len(y) / 16000:.1f} s)")
