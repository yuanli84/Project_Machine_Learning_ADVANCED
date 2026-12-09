"""Vòng thí nghiệm bổ sung, theo câu hỏi tự nhiên sau khi đã có model tốt nhất:

E8 — "Train lâu hơn có tốt hơn không, hay 10.000 bước đã bão hoà?"
     Giữ nguyên cấu hình E7 (dữ liệu e6_e2: IWSLT×3 + PhoMT 500k có nhiễu ASR, lr 5e-5, token >>vie<<), tăng lên 20.000 bước
     (~1 epoch). Nếu dev COMET tăng rõ → model trước còn thiếu train; nếu không tăng → đã bão hoà, nên đổi dữ liệu/model.
E9 — "Dịch từng câu riêng lẻ làm xưng hô/đại từ không nhất quán; đưa câu trước vào làm ngữ cảnh có giúp không?"
     (khối Context Manager trong sơ đồ báo cáo). Như E7 nhưng thêm bản IWSLT có ngữ cảnh "câu trước ||| câu hiện tại" (đích chỉ là
     câu hiện tại) vào dữ liệu; chấm dev cả có và không có ngữ cảnh.
N2 — "NLLB mới train 2.000 bước (do GPU chậm); train thêm có lên nữa không?"
     Train tiếp từ N1 thêm 2.000 bước, lr 3e-5 (nhỏ hơn vì đang ở gần điểm tốt), cùng dữ liệu.

Mỗi model chấm dev (BLEU, chrF++, COMET); chỉ chấm test nếu dev tốt hơn model đang triển khai.
  python -u run_more.py
"""
from __future__ import annotations
import json

from common import RUNS, BASE_MODEL
from run_all import run, log, decide

TOKEN = ">>vie<<"
DATA = ["../data/e6_e2/iwslt*3", "../data/e6_e2/phomt"]


def dev(rid: str, model: str, prefix: str, note: str) -> dict:
    f = RUNS / rid / "eval_iwslt_dev_phomt_dev_1500.json"
    if not f.exists():
        args = ["evaluate.py", "--id", rid, "--model", model, "--comet", "--note", note]
        if prefix:
            args += ["--src-prefix", prefix]
        run(args, RUNS / f"{rid}.log")
    r = json.loads(f.read_text(encoding="utf-8"))
    return {k: {m: float(v) for m, v in r[k].items() if m in ("bleu", "chrf2", "comet")} for k in ("iwslt_dev", "phomt_dev_1500")}


def test(rid: str, model: str, prefix: str) -> None:
    if (RUNS / rid / "eval_iwslt_test_phomt_test.json").exists():
        return
    args = ["evaluate.py", "--id", rid, "--model", model, "--sets", "iwslt_test", "phomt_test", "--comet",
            "--comet-max", "2000", "--note", "test (chấm một lần)"]
    if prefix:
        args += ["--src-prefix", prefix]
    log(f"chấm test {rid}")
    run(args, RUNS / "test.log")


def main() -> None:
    e7 = json.loads((RUNS / "E7" / "eval_iwslt_dev_phomt_dev_1500.json").read_text(encoding="utf-8"))
    n1 = json.loads((RUNS / "N1" / "eval_dev.json").read_text(encoding="utf-8"))
    c = lambda r, k: float(r[k]["comet"])

    # E8: gấp đôi số bước
    if not (RUNS / "E8" / "best").exists():
        log("E8: bắt đầu train (như E7, 20.000 bước)")
        run(["train.py", "--id", "E8", "--init", BASE_MODEL, "--data", *DATA, "--lr", "5e-5", "--steps", "20000",
             "--src-prefix", TOKEN], RUNS / "E8.log")
    e8 = dev("E8", str(RUNS / "E8" / "best"), TOKEN, "như E7 nhưng 20.000 bước")
    decide(f"E8 (20.000 bước) IWSLT dev COMET {e8['iwslt_dev']['comet']:.2f} vs E7 (10.000) {c(e7, 'iwslt_dev'):.2f}; "
           f"PhoMT {e8['phomt_dev_1500']['comet']:.2f} vs {c(e7, 'phomt_dev_1500'):.2f}.")
    if e8["iwslt_dev"]["comet"] > c(e7, "iwslt_dev") + 0.1:
        test("E8", str(RUNS / "E8" / "best"), TOKEN)

    # E9: train có ngữ cảnh câu trước
    if not (RUNS / "E9" / "best").exists():
        log("E9: bắt đầu train (như E7 + IWSLT có ngữ cảnh câu trước)")
        run(["train.py", "--id", "E9", "--init", BASE_MODEL, "--data", *DATA, "../data/e7_e6_e2/iwslt_ctx", "--lr", "5e-5",
             "--steps", "10000", "--src-prefix", TOKEN, "--dev-context"], RUNS / "E9.log")
    f9 = RUNS / "E9" / "eval_iwslt_dev_phomt_dev_1500.json"            # có ngữ cảnh
    if not f9.exists():
        run(["evaluate.py", "--id", "E9", "--model", str(RUNS / "E9" / "best"), "--comet", "--context", "--src-prefix", TOKEN,
             "--note", "E9 dịch có ngữ cảnh câu trước"], RUNS / "E9.log")
    e9c = json.loads(f9.read_text(encoding="utf-8"))
    e9n = dev("E9n", str(RUNS / "E9" / "best"), TOKEN, "E9 dịch KHÔNG có ngữ cảnh (kiểm tra không tệ đi)")
    decide(f"E9 (ngữ cảnh câu trước) IWSLT dev COMET có ngữ cảnh {c(e9c, 'iwslt_dev'):.2f}, không ngữ cảnh "
           f"{e9n['iwslt_dev']['comet']:.2f}; E7 {c(e7, 'iwslt_dev'):.2f}. PhoMT có ngữ cảnh {c(e9c, 'phomt_dev_1500'):.2f} "
           f"vs E7 {c(e7, 'phomt_dev_1500'):.2f}.")

    # N2: train tiếp NLLB
    if not (RUNS / "N2" / "best").exists():
        log("N2: bắt đầu train tiếp từ N1 (+2.000 bước, lr 3e-5)")
        run(["train.py", "--id", "N2", "--init", str(RUNS / "N1" / "best"), "--data", *DATA, "--lr", "3e-5", "--steps", "2000",
             "--batch", "8", "--accum", "4", "--optim", "adafactor", "--freeze-emb", "--no-dev-eval", "--warmup", "50",
             "--eval-batch", "8"], RUNS / "N2.log")
    n2 = dev("N2", str(RUNS / "N2" / "best"), "", "N1 train tiếp 2.000 bước (tổng 4.000), lr 3e-5")
    decide(f"N2 (NLLB 4.000 bước) IWSLT dev COMET {n2['iwslt_dev']['comet']:.2f} vs N1 (2.000) {c(n1, 'iwslt_dev'):.2f}; "
           f"PhoMT {n2['phomt_dev_1500']['comet']:.2f} vs {c(n1, 'phomt_dev_1500'):.2f}.")
    if n2["iwslt_dev"]["comet"] > c(n1, "iwslt_dev") + 0.1:
        test("N2", str(RUNS / "N2" / "best"), "")
    log("XONG MORE")


if __name__ == "__main__":
    main()
