"""BƯỚC 4 — Thí nghiệm lõi dịch (finetune Marian; có thử NLLB-600M ở N1, N2 rồi bỏ), mỗi lần chỉ đổi một yếu tố.

Danh sách thí nghiệm, câu hỏi, tham số và quyết định: quy_trinh/thong_so/thi_nghiem_loi_dich.json.

    python quy_trinh/04_thi_nghiem_loi_dich.py --list          # xem danh sách và quyết định
    python quy_trinh/04_thi_nghiem_loi_dich.py --id E7         # train lại E7 rồi chấm dev (BLEU, chrF++, COMET)
    python quy_trinh/04_thi_nghiem_loi_dich.py --id E7 --chi-cham   # chỉ chấm model đã có
    python quy_trinh/04_thi_nghiem_loi_dich.py --id E7 --steps 200  # chạy thử nhanh (đặt tên E7_thu)

Kết quả: training/runs/<id>/ (model, log), training/results.csv → quy_trinh/ket_qua/loi_dich_dev.csv (bước tổng hợp).
Mỗi lần train Marian ~25 phút, NLLB 2.000 bước ~80 phút trên RTX 4060.
"""
import argparse
import json
from _chung import ROOT, THONG_SO, PY_TRAIN, tieu_de, chay

SCRIPTS = ROOT / "training" / "scripts"
RUNS = ROOT / "training" / "runs"


def train_args(rid: str, t: dict) -> list[str]:
    args = ["train.py", "--id", rid, "--init", t.get("init", "Helsinki-NLP/opus-mt-en-vi"), "--data", *t["data"],
            "--lr", str(t["lr"]), "--steps", str(t["steps"])]
    for key, flag in (("batch", "--batch"), ("accum", "--accum"), ("optim", "--optim"), ("warmup", "--warmup"),
                      ("eval_batch", "--eval-batch"), ("src_prefix", "--src-prefix")):
        if key in t:
            args += [flag, str(t[key])]
    for key, flag in (("freeze_emb", "--freeze-emb"), ("no_dev_eval", "--no-dev-eval"), ("dev_context", "--dev-context")):
        if t.get(key):
            args.append(flag)
    return args


def eval_args(rid: str, model: str, c: dict) -> list[str]:
    args = ["evaluate.py", "--id", rid, "--model", model, "--comet", "--note", f"quy_trinh/04 {rid}"]
    if c.get("src_prefix"):
        args += ["--src-prefix", c["src_prefix"]]
    if c.get("context"):
        args.append("--context")
    return args


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--id")
    ap.add_argument("--chi-cham", action="store_true", help="không train, chỉ chấm dev model đã có")
    ap.add_argument("--steps", type=int, help="ghi đè số bước (chạy thử); lưu vào <id>_thu")
    a = ap.parse_args()
    cfg = json.loads((THONG_SO / "thi_nghiem_loi_dich.json").read_text(encoding="utf-8"))
    exps = {e["id"]: e for e in cfg["thi_nghiem"]}
    if a.list or not a.id:
        for e in cfg["thi_nghiem"]:
            print(f"{e['id']:4} | {e['cau_hoi']}\n     thay đổi: {e['thay_doi']}\n     quyết định: {e['quyet_dinh']}")
        return
    e = exps[a.id]
    tieu_de(f"BƯỚC 4 — Thí nghiệm {a.id}", e["cau_hoi"])
    print("Thay đổi:", e["thay_doi"], "| so với:", e.get("so_voi"), "| điều kiện giữ:", e.get("dieu_kien_giu", "-"))
    rid = a.id + ("_thu" if a.steps else "")
    model = (e.get("cham") or {}).get("model") or str(RUNS / rid / "best")
    if e.get("train") and not a.chi_cham:
        t = dict(e["train"])
        if a.steps:
            t["steps"] = a.steps
        if str(t.get("init", "")).startswith("../runs/"):
            t["init"] = str(RUNS / t["init"].split("/")[2] / "best")
        chay(PY_TRAIN, train_args(rid, t), SCRIPTS)
    chay(PY_TRAIN, eval_args(rid, model, e.get("cham") or {}), SCRIPTS)
    print(f"\nQuyết định đã ghi trong báo cáo: {e['quyet_dinh']}")


if __name__ == "__main__":
    main()
