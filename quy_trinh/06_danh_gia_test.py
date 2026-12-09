"""BƯỚC 6 — Chấm cấu hình đã chọn trên tập TEST (chỉ chạy một lần, sau khi mọi quyết định đã chốt trên dev).

    python quy_trinh/06_danh_gia_test.py               # tất cả: lõi dịch (GPU) + A, B, C (CPU), ~2,5 giờ
    python quy_trinh/06_danh_gia_test.py --chi mt      # mt | a | b | c

So sánh "trước / sau" (bảng ở BAO_CAO_THUC_NGHIEM.md mục 6 và phần Tóm tắt):
  - lõi dịch: Marian gốc + token (mốc trung thực) / Marian E7, trên IWSLT tst2013 và PhoMT test.
    (NLLB N1 cũng đã chấm một lần để so sánh, BAO_CAO mục 2.4; app không dùng nên bước này không chấm lại.)
  - A: cấu hình gốc (Zipformer 20M, beam 1, Marian gốc) / cấu hình cuối (Zipformer lớn, beam 3, E7), PhoST test 28 bài.
  - B: OCR gốc + Marian gốc / OCR mới (phóng ảnh tự động) + Marian E7, ảnh test và test_hard.
  - C: cấu hình gốc (Marian gốc, không token) / cấu hình cuối (token, ngữ cảnh Whisper, Marian E7), PhoST test 28 bài.
"""
import argparse
from _chung import ROOT, PY_APP, PY_TRAIN, tieu_de, chay

RUNS = ROOT / "training" / "runs"

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--chi", choices=["mt", "a", "b", "c"])
    a = ap.parse_args()
    tieu_de("BƯỚC 6 — Đánh giá trên tập test", "đo trung thực mức cải thiện của cấu hình đã chọn trên dữ liệu chưa dùng để chọn")
    if a.chi in (None, "mt"):
        chay(PY_TRAIN, ["test.py", "mt", "--model", "Helsinki-NLP/opus-mt-en-vi", "--prefix", ">>vie<<"], ROOT)
        chay(PY_TRAIN, ["test.py", "mt", "--model", str(RUNS / "E7" / "best"), "--prefix", ">>vie<<"], ROOT)
    if a.chi in (None, "a"):
        pa = ROOT / "pipeline_a"
        chay(PY_APP, ["tools/eval_phost_a.py", "--split", "test", "--fast", "--label", "TRƯỚC: A gốc", "--asr", "small", "--set",
                      "whisper.beam=1", "mt.ct2_dir=models/opus-mt-en-vi-ct2", "mt.hf_name=Helsinki-NLP/opus-mt-en-vi"], pa)
        chay(PY_APP, ["tools/eval_phost_a.py", "--split", "test", "--fast", "--label", "SAU: A cuối", "--asr", "big"], pa)
        chay(PY_APP, ["tools/eval_phost_a.py", "--split", "test", "--talks", "5", "--label", "SAU: A cuối, thời gian thực",
                      "--asr", "big"], pa)
    if a.chi in (None, "b"):
        pb = ROOT / "pipeline_b"
        for split in ("test", "test_hard"):
            chay(PY_APP, ["tools/eval_ocr.py", "--split", split, "--label", f"TRƯỚC: B gốc ({split})", "--set", "ocr.upscale=1.0",
                          "mt.kind=marian", "mt.ct2_dir=opus-mt-en-vi-ct2", "mt.hf_name=Helsinki-NLP/opus-mt-en-vi"], pb)
            chay(PY_APP, ["tools/eval_ocr.py", "--split", split, "--label", f"SAU: B cuối ({split})"], pb)
    if a.chi in (None, "c"):
        pc = ROOT / "backend" / "pipeline_c"
        chay(PY_APP, ["tools/eval_phost.py", "--split", "test", "--label", "TRƯỚC: C gốc", "--set", "whisper.condition_prev=false",
                      "mt.target_token="], pc)
        chay(PY_APP, ["tools/eval_phost.py", "--split", "test", "--label", "SAU: C cuối"], pc)
    chay(PY_TRAIN, "quy_trinh/tong_hop_ket_qua.py", ROOT)
