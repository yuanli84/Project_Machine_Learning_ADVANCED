"""BƯỚC 8 — Đưa model đã chọn vào app.

Convert model Hugging Face sang CTranslate2 INT8 (chạy nhanh trên CPU), chép kèm tokenizer vào models/ của từng pipeline.
Model gốc không bị ghi đè; config mỗi pipeline tự dùng model mới nếu thư mục có model.bin.

    python quy_trinh/08_trien_khai.py

  - Marian E7 → models/opus-mt-en-vi-ft-ct2 của cả ba pipeline (A, B, C), ~75 MB mỗi bản.
  App chỉ dùng Marian (app nhỏ, bật thường trực); NLLB N1 đã thử nhưng không triển khai (BAO_CAO mục 8).
Sau khi triển khai: chạy `python test.py unit` và mở app (`npm run dev:all`) để kiểm tra.
"""
from _chung import ROOT, PY_TRAIN, tieu_de, chay

if __name__ == "__main__":
    tieu_de("BƯỚC 8 — Triển khai", "app dùng đúng model đã chọn qua thí nghiệm")
    sc = ROOT / "training" / "scripts"
    runs = ROOT / "training" / "runs"
    chay(PY_TRAIN, ["deploy_mt.py", "--model", str(runs / "E7" / "best"), "--name", "opus-mt-en-vi-ft-ct2", "--to", "a", "b", "c"], sc)
