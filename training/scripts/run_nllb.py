"""Finetune NLLB-200-distilled-600M trên cùng dữ liệu với cấu hình Marian tốt nhất, rồi chấm dev và test.

Vì sao: trên PhoST test, NLLB gốc (chưa finetune) đã hơn Marian gốc ~3,2 BLEU (BAO_CAO_THUC_NGHIEM.md mục 3.1).
Cần biết sau khi finetune cả hai, model nào tốt hơn để đưa vào app.

Chạy sau run_all.py. NLLB 600M không vừa GPU 8 GB với AdamW (≈ 9,6 GB), nên dùng Adafactor, đóng băng embedding dùng chung
(262M tham số), batch 8 × cộng dồn 4 (hiệu dụng 32 như Marian). Vì NLLB chậm hơn Marian ~25 lần trên RTX 4060, ngân sách chỉ
2.000 bước (Marian: 10.000) — ghi rõ trong báo cáo.

  python -u run_nllb.py
"""
from __future__ import annotations
import json
import time

from common import RUNS
from run_all import run, log, decide

NLLB = "facebook/nllb-200-distilled-600M"


def main() -> None:
    final = RUNS / "final.json"
    plog = RUNS / "pipeline.log"
    # đợi run_all xong HẲN (kể cả chấm test): chấm test dùng ~7,9 GB GPU, chạy song song sẽ hết bộ nhớ
    while not (final.exists() and "XONG toàn bộ chuỗi" in plog.read_text(encoding="utf-8")):
        time.sleep(60)
    best = json.loads(final.read_text(encoding="utf-8"))
    data = best["data"]
    rid = "N1"
    d = RUNS / rid
    if not (d / "best").exists():
        log(f"{rid}: bắt đầu finetune NLLB-600M trên dữ liệu của {best['id']}: {data}")
        # Đo thử: batch 16 + grad-ckpt 0,145 bước/s (tràn VRAM sang RAM); batch 8×4 0,227; batch 8×4 + đóng băng embedding,
        # bỏ grad-ckpt 0,278 bước/s → 10.000 bước mất ~10 giờ. Giới hạn ngân sách: 2.000 bước (64k cặp, ~2 giờ), chấm dev mỗi 500.
        run(["train.py", "--id", rid, "--init", NLLB, "--data", *data, "--lr", "5e-5", "--steps", "2000",
             "--batch", "8", "--accum", "4", "--optim", "adafactor", "--freeze-emb", "--no-dev-eval",
             "--warmup", "100", "--eval-batch", "8"], RUNS / f"{rid}.log")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    if not (d / "eval_dev.json").exists():
        for rid_e, model, note in (("N0", NLLB, "NLLB-600M gốc, không train"),
                                   (rid, str(d / "best"), f"NLLB finetune trên dữ liệu {best['id']}; {meta['minutes']} phút")):
            run(["evaluate.py", "--id", rid_e, "--model", model, "--comet", "--note", note], RUNS / f"{rid}.log")
        res = json.loads((d / "eval_iwslt_dev_phomt_dev_1500.json").read_text(encoding="utf-8"))
        (d / "eval_dev.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    res = json.loads((d / "eval_dev.json").read_text(encoding="utf-8"))
    n0 = json.loads((RUNS / "N0" / "eval_iwslt_dev_phomt_dev_1500.json").read_text(encoding="utf-8"))
    c = lambda r, k: float(r[k]["comet"])              # evaluate.py lưu COMET dạng chuỗi
    decide(f"N1 (NLLB finetune): IWSLT dev COMET {c(n0, 'iwslt_dev'):.2f} → {c(res, 'iwslt_dev'):.2f}, "
           f"PhoMT dev {c(n0, 'phomt_dev_1500'):.2f} → {c(res, 'phomt_dev_1500'):.2f}; "
           f"Marian tốt nhất ({best['id']}) IWSLT dev {best['iwslt']:.2f}, PhoMT dev {best['phomt']:.2f}.")
    for rid_e, model in (("N0", NLLB), (rid, str(d / "best"))):
        if not (RUNS / rid_e / "eval_iwslt_test_phomt_test.json").exists():
            log(f"chấm test {rid_e}")
            run(["evaluate.py", "--id", rid_e, "--model", model, "--sets", "iwslt_test", "phomt_test", "--comet",
                 "--comet-max", "2000", "--note", "test (chấm một lần)"], RUNS / "test.log")
    log("XONG NLLB")


if __name__ == "__main__":
    main()
