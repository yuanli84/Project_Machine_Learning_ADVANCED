"""BƯỚC 3 — Đo hệ thống ban đầu (baseline) trên tập dev, trước khi sửa gì.

Không đo mốc thì không biết sửa có tốt lên không, và không biết khâu nào yếu nhất để ưu tiên.

    python quy_trinh/03_do_baseline.py            # đo hết (lõi dịch cần GPU; A, B, C chạy CPU)
    python quy_trinh/03_do_baseline.py --chi mt   # chỉ lõi dịch (mt | a | b | c)

Mốc đo được (chi tiết: BAO_CAO_THUC_NGHIEM.md mục 2–5):
  - lõi dịch: Marian gốc IWSLT dev COMET 79,66 (không token) / 83,98 (có token >>vie<< như app A, B)
  - A: WER 4,41%, BLEU 30,25 (10 bài PhoST dev)        - B: ảnh khó BLEU 27,14, recall 89,9%
  - C: WER 3,63%, BLEU câu 23,81 (15 bài PhoST dev)
Kết luận rút ra từ mốc: khâu yếu chung là **lõi dịch** (lỗi nhận dạng của C gần như không làm mất BLEU; OCR của B chỉ mất ~1,3 BLEU)
→ ưu tiên finetune lõi dịch (bước 4).
"""
import argparse
import subprocess
from _chung import ROOT, PY_APP, tieu_de

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--chi", choices=["mt", "a", "b", "c"])
    a = ap.parse_args()
    tieu_de("BƯỚC 3 — Đo baseline", "biết hệ thống ban đầu đạt bao nhiêu và khâu nào yếu nhất")
    run = lambda script, ids: [subprocess.run([PY_APP, str(ROOT / "quy_trinh" / script), "--id", i], cwd=ROOT) for i in ids]
    if a.chi in (None, "mt"):
        run("04_thi_nghiem_loi_dich.py", ["E0", "E0v"])
    if a.chi in (None, "a"):
        run("05_thi_nghiem_pipeline.py", ["R1"])
    if a.chi in (None, "b"):
        run("05_thi_nghiem_pipeline.py", ["B0", "B0-kho"])
    if a.chi in (None, "c"):
        run("05_thi_nghiem_pipeline.py", ["C0"])
