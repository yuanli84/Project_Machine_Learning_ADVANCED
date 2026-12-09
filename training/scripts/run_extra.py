"""Bước bổ sung sau run_all.py và run_nllb.py: token đích ">>vie<<" và chọn model để triển khai.

Phát hiện (ct2_check.py, Marian gốc INT8 trên IWSLT dev): thêm ">>vie<<" vào đầu câu nguồn tăng BLEU 28,40 → 31,88. App A và B
luôn thêm token này, nhưng E0..E6 được train và chấm KHÔNG có token. Vì vậy:
  1. E0v: chấm lại Marian gốc có token (mốc trung thực cho app A/B).
  2. <best>v: chấm model finetune tốt nhất có token (model chưa từng thấy token khi train).
  3. E7: train lại đúng cấu hình tốt nhất nhưng thêm token vào câu nguồn khi train và chấm (train = dùng).
  4. Chọn biến thể Marian có COMET IWSLT dev cao nhất; chấm test một lần; ghi runs/final_deploy.json.

  python -u run_extra.py      (đợi "XONG NLLB" trong runs/pipeline.log)
"""
from __future__ import annotations
import json
import time
from pathlib import Path

from common import RUNS, BASE_MODEL
from run_all import run, log, decide

TOKEN = ">>vie<<"


def dev_eval(rid: str, model: str, prefix: str, note: str) -> dict:
    f = RUNS / rid / "eval_iwslt_dev_phomt_dev_1500.json"
    if not f.exists():
        args = ["evaluate.py", "--id", rid, "--model", model, "--comet", "--note", note]
        if prefix:
            args += ["--src-prefix", prefix]
        run(args, RUNS / f"{rid}.log")
    r = json.loads(f.read_text(encoding="utf-8"))
    return {"iwslt": float(r["iwslt_dev"]["comet"]), "phomt": float(r["phomt_dev_1500"]["comet"]),
            "iwslt_bleu": float(r["iwslt_dev"]["bleu"]), "model": model, "prefix": prefix}


def train(rid: str, init: str, data: list[str], lr: float, steps: int, note: str) -> str:
    d = RUNS / rid
    if not (d / "best").exists():
        log(f"{rid}: bắt đầu train ({note})")
        run(["train.py", "--id", rid, "--init", init, "--data", *data, "--lr", str(lr), "--steps", str(steps),
             "--src-prefix", TOKEN], RUNS / f"{rid}.log")
    return str(d / "best")


def main() -> None:
    plog = RUNS / "pipeline.log"
    while "XONG NLLB" not in plog.read_text(encoding="utf-8"):
        time.sleep(60)
    best = json.loads((RUNS / "final.json").read_text(encoding="utf-8"))
    bid = best["id"]
    bmeta = json.loads((RUNS / bid / "meta.json").read_text(encoding="utf-8"))

    e0v = dev_eval("E0v", BASE_MODEL, TOKEN, "Marian gốc + >>vie<< (như app A/B)")
    bv = dev_eval(f"{bid}v", best["model"], TOKEN, f"{bid} + >>vie<< (model chưa thấy token khi train)")
    decide(f"Token >>vie<<: Marian gốc IWSLT dev COMET 79,66 (không token) → {e0v['iwslt']:.2f} (có token); "
           f"{bid}: {best['iwslt']:.2f} (không token) → {bv['iwslt']:.2f} (có token).")

    # E7: lặp lại cấu hình tốt nhất (kể cả hai giai đoạn) với token trong câu nguồn
    if best["init"] != BASE_MODEL:                       # hai giai đoạn: init là model của giai đoạn 1
        s1 = Path(best["init"]).parent.name
        s1_ev = json.loads((RUNS / s1 / "eval_dev.json").read_text(encoding="utf-8"))
        s1_meta = json.loads((RUNS / s1 / "meta.json").read_text(encoding="utf-8"))
        init7 = train("E7a", s1_ev["init"], s1_ev["data"], s1_ev["lr"], s1_meta["steps"], f"như {s1} + token")
        m7 = train("E7", init7, best["data"], best["lr"], bmeta["steps"], f"như {bid} (giai đoạn 2) + token")
    else:
        m7 = train("E7", BASE_MODEL, best["data"], best["lr"], bmeta["steps"], f"như {bid} + token")
    e7 = dev_eval("E7", m7, TOKEN, f"như {bid} nhưng train và dùng với >>vie<<")
    cands = {bid: {**best, "prefix": ""}, f"{bid}v": bv, "E7": e7}
    pick = max(cands, key=lambda k: cands[k]["iwslt"])
    decide(f"E7 (train có token) IWSLT dev COMET {e7['iwslt']:.2f}, PhoMT {e7['phomt']:.2f}. "
           f"Chọn Marian để triển khai: {pick} (IWSLT dev COMET {cands[pick]['iwslt']:.2f}, tiền tố '{cands[pick]['prefix']}').")

    n1 = json.loads((RUNS / "N1" / "eval_dev.json").read_text(encoding="utf-8"))
    deploy = {"marian": {"id": pick, "model": cands[pick]["model"], "prefix": cands[pick]["prefix"],
                         "iwslt_comet": cands[pick]["iwslt"], "phomt_comet": cands[pick]["phomt"]},
              "nllb": {"id": "N1", "model": str(RUNS / "N1" / "best"),
                       "iwslt_comet": float(n1["iwslt_dev"]["comet"]), "phomt_comet": float(n1["phomt_dev_1500"]["comet"])}}
    (RUNS / "final_deploy.json").write_text(json.dumps(deploy, indent=2, ensure_ascii=False), encoding="utf-8")

    for rid in dict.fromkeys(["E0v", pick]):
        if rid == bid or (RUNS / rid / "eval_iwslt_test_phomt_test.json").exists():
            continue
        model = BASE_MODEL if rid == "E0v" else cands[rid]["model"]
        args = ["evaluate.py", "--id", rid, "--model", model, "--sets", "iwslt_test", "phomt_test", "--comet",
                "--comet-max", "2000", "--note", "test (chấm một lần)", "--src-prefix", TOKEN]
        log(f"chấm test {rid}")
        run(args, RUNS / "test.log")
    log("XONG EXTRA")


if __name__ == "__main__":
    main()
