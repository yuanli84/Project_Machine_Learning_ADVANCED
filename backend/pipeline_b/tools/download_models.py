"""Tải model nhận dạng chữ tiếng Anh cho Pipeline B vào models/ocr/.

  python tools/download_models.py            # en_v5 (mặc định) + en_v3 (để so sánh)
Model phát hiện vùng chữ (PP-OCRv4 det) đi kèm gói rapidocr-onnxruntime, không cần tải.
Model dịch: dùng chung với Pipeline A/C nếu đã có, hoặc python tools/convert_mt.py --kind marian
"""
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "models" / "ocr"
HF = "https://huggingface.co/"
FILES = {
    # en_PP-OCRv5_mobile_rec (PaddleOCR, Apache-2.0), bản ONNX
    "en_v5/rec.onnx": HF + "monkt/paddleocr-onnx/resolve/main/languages/english/rec.onnx",
    "en_v5/dict.txt": HF + "monkt/paddleocr-onnx/resolve/main/languages/english/dict.txt",
    # en_PP-OCRv3_rec (PaddleOCR, Apache-2.0), bản ONNX của dự án RapidOCR
    "en_v3/rec.onnx": HF + "SWHL/RapidOCR/resolve/main/PP-OCRv3/en_PP-OCRv3_rec_infer.onnx",
}

for rel, url in FILES.items():
    p = ROOT / rel
    if p.exists():
        print("đã có:", rel)
        continue
    p.parent.mkdir(parents=True, exist_ok=True)
    print("tải:", rel)
    urllib.request.urlretrieve(url, p)
print("xong:", ROOT)
