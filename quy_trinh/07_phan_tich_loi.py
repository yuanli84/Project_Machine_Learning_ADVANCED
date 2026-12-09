"""BƯỚC 7 — Phân tích sâu: model sai kiểu gì, beam bao nhiêu là đủ, đã train đủ chưa.

Điểm số chỉ cho biết sai bao nhiêu; muốn cải thiện có chủ đích phải biết sai kiểu gì (BAO_CAO_THUC_NGHIEM.md mục 7).

    python quy_trinh/07_phan_tich_loi.py              # cả ba phần (CPU + GPU)
    python quy_trinh/07_phan_tich_loi.py --chi loi    # loi | beam | ten_rieng

  - loi: phân loại lỗi tự động (sai số liệu, sai tên riêng, sót tiếng Anh, bỏ ý, lặp/bịa) cho E0, E0v, E7, N1 trên IWSLT dev,
         kèm ví dụ để đọc tay → quy_trinh/ket_qua/error_analysis_iwslt_dev.md.
         Phát hiện: Marian hay "dịch" cả tên riêng (3,0% câu), NLLB gần như không (0,3%) — điểm yếu duy nhất đáng kể của
         Marian so với model lớn; xử lý bằng thuật ngữ (glossary) thay vì đổi sang model nặng.
  - beam: quét beam 1/2/4/6/8 (Marian E7) ở dạng app dùng (CTranslate2 INT8, CPU): bão hoà ở beam 4.
    (Lúc thí nghiệm có quét thêm NLLB N1 beam 1/2/4; model NLLB đã gỡ khỏi app nên không chạy lại.)
  - ten_rieng: thí nghiệm tự giữ nguyên tên riêng cho Marian (giảm lỗi tên 58% trên IWSLT, nhưng hại trên giọng thật → tắt).
"""
import argparse
from _chung import ROOT, PY_TRAIN, tieu_de, chay

SC = ROOT / "training" / "scripts"
E7 = str(ROOT / "pipeline_a" / "models" / "opus-mt-en-vi-ft-ct2")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--chi", choices=["loi", "beam", "ten_rieng"])
    a = ap.parse_args()
    tieu_de("BƯỚC 7 — Phân tích lỗi", "hiểu model sai ở đâu để chọn hướng cải thiện tiếp")
    if a.chi in (None, "loi"):
        chay(PY_TRAIN, "error_analysis.py --set iwslt_dev --runs E0 E0v E7 N1", SC)
    if a.chi in (None, "beam"):
        for b in (1, 2, 4, 6, 8):
            chay(PY_TRAIN, ["ct2_check.py", "--ct2", E7, "--tok", E7, "--prefix", "token", "--beam", str(b), "--sets", "iwslt_dev",
                            "--label", "E7"], SC)
    if a.chi in (None, "ten_rieng"):
        chay(PY_TRAIN, ["name_protect.py", "--ct2", E7, "--prefix", ">>vie<<", "--label", "E7"], SC)
    chay(PY_TRAIN, "quy_trinh/tong_hop_ket_qua.py", ROOT)
