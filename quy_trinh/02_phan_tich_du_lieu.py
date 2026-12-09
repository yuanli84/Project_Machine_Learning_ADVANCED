"""BƯỚC 2 — Phân tích dữ liệu trước khi train.

Trước khi train cần biết: câu dài bao nhiêu (chọn độ dài tối đa 128 token), có câu nào của dev/test lẫn trong train không (nếu có,
điểm sẽ bị thổi phồng), dữ liệu bẩn tới đâu (cặp lặp, chưa dịch, lệch độ dài).

    python quy_trinh/02_phan_tich_du_lieu.py

Kết quả: training/reports/step0.md (+ biểu đồ độ dài), chép sang quy_trinh/ket_qua/step0.md.
Phát hiện chính: 16,5% câu IWSLT dev và 17,1% câu IWSLT test trùng với train → phải bỏ (thí nghiệm E2).
"""
from _chung import ROOT, PY_TRAIN, tieu_de, chay

if __name__ == "__main__":
    tieu_de("BƯỚC 2 — Phân tích dữ liệu", "độ dài câu, câu dev/test trùng với train, chất lượng cặp câu")
    chay(PY_TRAIN, "step0_analyze.py", ROOT / "training" / "scripts")
    chay(PY_TRAIN, "quy_trinh/tong_hop_ket_qua.py", ROOT)
