"""Chạy tự động chuỗi thử nghiệm E1 → E6, chấm dev, chọn cấu hình tốt nhất, chấm test.

Quy tắc chọn (theo kế hoạch): COMET trên IWSLT dev cao nhất. Mỗi lần thử chỉ đổi một yếu tố so với cấu hình tốt nhất trước đó.
Có thể chạy lại: bước nào đã xong (có runs/<ID>/best và eval_dev.json) thì bỏ qua.
Nhật ký quyết định: training/reports/decisions.md ; log chung: training/runs/pipeline.log

Chạy: python -u run_all.py
"""
from __future__ import annotations
import json
import subprocess
import sys
import time
from pathlib import Path

from common import RUNS, REPORTS, DATA, BASE_MODEL, append_result

PY = sys.executable
HERE = Path(__file__).parent
STEPS = 10_000          # ngân sách cố định cho mọi lần chạy (rút từ 20.000 vì giới hạn thời gian)
LOG = RUNS / "pipeline.log"
DEC = REPORTS / "decisions.md"


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    RUNS.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def decide(msg: str) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    with DEC.open("a", encoding="utf-8") as f:
        f.write(msg + "\n\n")
    log("QUYẾT ĐỊNH: " + msg)


def run(args: list[str], logfile: Path) -> None:
    with logfile.open("a", encoding="utf-8") as f:
        p = subprocess.run([PY, "-u", *args], cwd=HERE, stdout=f, stderr=subprocess.STDOUT)
    if p.returncode != 0:
        log(f"LỖI khi chạy {args[:3]} (xem {logfile.name})")
        raise SystemExit(p.returncode)


def train_eval(rid: str, changed_vs: str, data: list[str], lr: float = 5e-5, init: str = BASE_MODEL,
               steps: int = STEPS, extra: list[str] | None = None, note: str = "") -> dict:
    d = RUNS / rid
    ev = d / "eval_dev.json"
    if ev.exists():
        log(f"{rid}: đã có, bỏ qua")
        return json.loads(ev.read_text(encoding="utf-8"))
    if not (d / "best").exists():
        log(f"{rid}: bắt đầu train ({note})")
        run(["train.py", "--id", rid, "--data", *data, "--lr", str(lr), "--init", init, "--steps", str(steps),
             *(extra or [])], RUNS / f"{rid}.log")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    log(f"{rid}: train xong sau {meta['minutes']} phút, chấm dev + COMET")
    run(["evaluate.py", "--id", rid, "--model", str(d / "best"), "--changed-vs", changed_vs, "--comet",
         "--note", f"{note}; {meta['pairs']} cặp; lr {lr}; {steps} bước; {meta['minutes']} phút"], RUNS / f"{rid}.log")
    res = json.loads((d / "eval_iwslt_dev_phomt_dev_1500.json").read_text(encoding="utf-8"))
    out = {"iwslt": float(res["iwslt_dev"]["comet"]), "phomt": float(res["phomt_dev_1500"]["comet"]),
           "iwslt_chrf": float(res["iwslt_dev"]["chrf2"]), "data": data, "lr": lr, "init": init,
           "model": str(d / "best")}
    ev.write_text(json.dumps(out, indent=2), encoding="utf-8")
    log(f"{rid}: IWSLT dev COMET {out['iwslt']:.2f}, PhoMT dev COMET {out['phomt']:.2f}")
    return out


def main() -> None:
    e0 = {"iwslt": 79.66, "phomt": 77.54}   # đã chấm ở E0 (results.csv)
    r = {"E0": e0}
    D = "../data"

    r["E1"] = train_eval("E1", "E0", [f"{D}/e1/iwslt", f"{D}/e1/phomt"], note="train mù: IWSLT + PhoMT 500k, không lọc")
    decide(f"E1 so với E0: IWSLT dev COMET {e0['iwslt']:.2f} → {r['E1']['iwslt']:.2f}; PhoMT dev {e0['phomt']:.2f} → {r['E1']['phomt']:.2f}.")

    r["E2"] = train_eval("E2", "E1", [f"{D}/e2/iwslt", f"{D}/e2/phomt"], note="bỏ câu trùng dev/test")
    decide("E2 bắt buộc giữ (điều kiện để kết quả hợp lệ). So sánh phần dev trùng / không trùng của E1 và E2 trong results.csv "
           f"để kiểm chứng rò rỉ. IWSLT dev COMET E1 {r['E1']['iwslt']:.2f}, E2 {r['E2']['iwslt']:.2f}.")
    best_id, best_data = "E2", "e2"

    r["E3"] = train_eval("E3", "E2", [f"{D}/e3/iwslt", f"{D}/e3/phomt"], note="làm sạch: lặp, EN=VI, >128 token, tỉ lệ độ dài")
    if r["E3"]["iwslt"] >= r[best_id]["iwslt"]:
        best_id, best_data = "E3", "e3"
    decide(f"E3 (làm sạch) {r['E3']['iwslt']:.2f} so với E2 {r['E2']['iwslt']:.2f} → {'GIỮ' if best_id == 'E3' else 'BỎ'} làm sạch. Dữ liệu dùng tiếp: {best_data}.")

    r["E4a"] = train_eval("E4a", best_id, [f"{D}/{best_data}/iwslt*3", f"{D}/{best_data}/phomt"], note="lặp IWSLT 3 lần")
    # chấp nhận nếu IWSLT dev tăng và PhoMT dev không giảm quá 0,5 COMET
    keep4a = r["E4a"]["iwslt"] > r[best_id]["iwslt"] and r["E4a"]["phomt"] >= r[best_id]["phomt"] - 0.5
    decide(f"E4a (IWSLT×3): IWSLT dev {r['E4a']['iwslt']:.2f} vs {r[best_id]['iwslt']:.2f}, PhoMT dev {r['E4a']['phomt']:.2f} vs "
           f"{r[best_id]['phomt']:.2f} → {'GIỮ' if keep4a else 'BỎ'}.")
    best_mix = [f"{D}/{best_data}/iwslt*3", f"{D}/{best_data}/phomt"] if keep4a else [f"{D}/{best_data}/iwslt", f"{D}/{best_data}/phomt"]
    if keep4a:
        best_id = "E4a"
    single_stage_best = best_id

    r["E4c"] = train_eval("E4c", best_id, [f"{D}/{best_data}/iwslt"], lr=1e-5, init=r[best_id]["model"], steps=4_000,
                          note=f"hai giai đoạn: từ {best_id}, train tiếp chỉ IWSLT, lr 1e-5, 4.000 bước (~1 epoch IWSLT)")
    keep4c = r["E4c"]["iwslt"] > r[best_id]["iwslt"] and r["E4c"]["phomt"] >= r[best_id]["phomt"] - 0.5
    decide(f"E4c (hai giai đoạn): IWSLT dev {r['E4c']['iwslt']:.2f} vs {r[best_id]['iwslt']:.2f}, PhoMT dev {r['E4c']['phomt']:.2f} vs "
           f"{r[best_id]['phomt']:.2f} → {'GIỮ' if keep4c else 'BỎ'}.")
    if keep4c:
        best_id = "E4c"

    # E5: đổi learning rate trên cấu hình một giai đoạn tốt nhất
    r["E5"] = train_eval("E5", single_stage_best, best_mix, lr=1e-4, note=f"như {single_stage_best} nhưng lr 1e-4")
    if r["E5"]["iwslt"] > r[single_stage_best]["iwslt"]:
        decide(f"E5 (lr 1e-4) {r['E5']['iwslt']:.2f} > {single_stage_best} (lr 5e-5) {r[single_stage_best]['iwslt']:.2f} → lr 1e-4 tốt hơn.")
        if r["E5"]["iwslt"] > r[best_id]["iwslt"]:
            best_id = "E5"
        lr_best, base_for_e6 = 1e-4, "E5"
    else:
        decide(f"E5 (lr 1e-4) {r['E5']['iwslt']:.2f} ≤ {single_stage_best} (lr 5e-5) {r[single_stage_best]['iwslt']:.2f} → giữ lr 5e-5.")
        lr_best, base_for_e6 = 5e-5, single_stage_best

    # E6: nhiễu ASR cho 30% câu EN, cùng cấu hình với base_for_e6
    subprocess.run([PY, "prepare_data.py", "e6", "--base", best_data], cwd=HERE, check=True,
                   stdout=open(RUNS / "E6.log", "a", encoding="utf-8"), stderr=subprocess.STDOUT)
    mix6 = [m.replace(f"/{best_data}/", f"/e6_{best_data}/") for m in best_mix]
    r["E6"] = train_eval("E6", base_for_e6, mix6, lr=lr_best, note="thêm nhiễu ASR (viết thường, bỏ dấu câu) cho 30% câu EN")
    # dev nhiễu: chấm E0, base_for_e6, E6 (chỉ BLEU/chrF, COMET bỏ để tiết kiệm thời gian)
    for rid, model in (("E0", BASE_MODEL), (base_for_e6, r[base_for_e6]["model"]), ("E6", r["E6"]["model"])):
        if not (RUNS / rid / "eval_iwslt_dev_noisy.json").exists():
            run(["evaluate.py", "--id", rid, "--model", model, "--sets", "iwslt_dev", "--noisy", "--note", "dev nhiễu ASR"],
                RUNS / "E6.log")
    def noisy_chrf(rid):
        j = json.loads((RUNS / rid / "eval_iwslt_dev_noisy.json").read_text(encoding="utf-8"))
        return float(j["iwslt_dev_noisy"]["chrf2"]), float(j["iwslt_dev"]["chrf2"])
    n6, c6 = noisy_chrf("E6"); nb, cb = noisy_chrf(base_for_e6)
    keep6 = n6 > nb and r["E6"]["iwslt"] >= r[base_for_e6]["iwslt"] - 0.3
    decide(f"E6 (nhiễu ASR): chrF++ dev nhiễu {nb:.2f} → {n6:.2f}; dev sạch COMET {r[base_for_e6]['iwslt']:.2f} → {r['E6']['iwslt']:.2f} "
           f"→ {'GIỮ' if keep6 else 'BỎ'}. (Ứng dụng nhận đầu ra Whisper nên khả năng chịu nhiễu có giá trị thực tế.)")
    if keep6 and r["E6"]["iwslt"] >= r[best_id]["iwslt"] - 0.3:
        best_id = "E6"

    decide(f"CHỐT: {best_id} (IWSLT dev COMET {r[best_id]['iwslt']:.2f}, PhoMT dev {r[best_id]['phomt']:.2f}).")
    (RUNS / "final.json").write_text(json.dumps({"id": best_id, **r[best_id]}, indent=2), encoding="utf-8")

    # Chấm test một lần: E0, E1, E2, model chốt
    for rid in dict.fromkeys(["E0", "E1", "E2", best_id]):
        if (RUNS / rid / "eval_iwslt_test_phomt_test.json").exists():
            continue
        model = BASE_MODEL if rid == "E0" else r[rid]["model"]
        log(f"chấm test {rid}")
        run(["evaluate.py", "--id", rid, "--model", model, "--sets", "iwslt_test", "phomt_test", "--comet",
             "--comet-max", "2000", "--note", "test (chấm một lần)"], RUNS / "test.log")
    log("XONG toàn bộ chuỗi thử nghiệm")


if __name__ == "__main__":
    main()
