"""Gom kết quả của mọi lần chạy (log JSON rải ở pipeline_*/logs, training/results.csv, training/reports) thành bảng CSV gọn
trong quy_trinh/ket_qua/. Log gốc không đưa lên git (lớn, có đường dẫn máy); các bảng này thì có.

    python quy_trinh/tong_hop_ket_qua.py
"""
import csv
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "quy_trinh" / "ket_qua"


def write(name: str, rows: list[dict]) -> None:
    if not rows:
        print("bỏ qua (chưa có dữ liệu):", name)
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(OUT / name, "w", encoding="utf-8-sig", newline="") as f:      # utf-8-sig: mở bằng Excel không lỗi dấu
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)
    print(f"{name}: {len(rows)} dòng")


def loi_dich() -> None:
    """training/results.csv: mỗi lần chấm một dòng; giữ dòng tổng (bỏ dòng tách câu trùng/không trùng), lần chấm mới nhất."""
    src = ROOT / "training" / "results.csv"
    last: dict[tuple, dict] = {}
    with open(src, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if "[" in r["eval_set"]:
                continue
            last[(r["id"], r["eval_set"])] = r
    rows = [{"id": r["id"], "tap": r["eval_set"], "so_cau": r["n"], "bleu": r["bleu"], "chrf++": r["chrf2"], "comet": r["comet"],
             "so_voi": r["changed_vs"], "ghi_chu": r["note"], "thoi_diem": r["time"]} for r in last.values()]
    write("loi_dich_dev.csv", [r for r in rows if "test" not in r["tap"]])
    write("loi_dich_test.csv", [r for r in rows if "test" in r["tap"]])


def pipeline_a() -> None:
    rows = []
    for f in sorted((ROOT / "pipeline_a" / "logs").glob("phost-a-*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        lat = r.get("latency_ms", {})
        rows.append({"nhan": r["label"], "tap": r["split"], "so_bai": r["talks"], "che_do": "nhanh" if r["fast"] else "thời gian thực",
                     "asr": r["config"]["asr"], "whisper": r["config"]["whisper"], "tham_so_doi": " ".join(r.get("set", [])),
                     "wer": r["wer"], "wer_zipformer": r["wer_zipformer"], "thay/xoa/chen": "/".join(map(str, r["sub_del_ins"])),
                     "bleu": r["bleu"], "chrf++": r["chrf"],
                     "ban_tam_p50_ms": lat.get("e2e_draft", {}).get("p50") if not r["fast"] else "",
                     "ban_chot_p50_ms": lat.get("e2e_final", {}).get("p50") if not r["fast"] else "",
                     "ban_chot_p95_ms": lat.get("e2e_final", {}).get("p95") if not r["fast"] else "",
                     "ghi_chu": ("nhãn ghi 20M nhưng thực chạy Zipformer lớn (--asr auto), xem báo cáo 5.4"
                                 if "20M" in r["label"] and "2023-06-26" in r["config"]["asr"] else ""),
                     "file": f.name})
    write("pipeline_a.csv", rows)


def pipeline_b() -> None:
    rows = []
    for f in sorted((ROOT / "pipeline_b" / "logs").glob("eval-hardsub-*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        for name, x in r["runs"].items():
            rows.append({"nhan": r.get("label") or name, "tap": r["split"], "so_anh": r["n"], "rec": r.get("rec", ""),
                         "tham_so_doi": " ".join(r.get("set", [])), "cau_hinh": name,
                         "precision": x["det"]["precision"], "recall": x["det"]["recall"], "f1": x["det"]["f1"],
                         "cer": x["cer"], "wer": x["wer"], "gom_dung_%": x["group_ok"], "bleu": x["bleu"], "chrf++": x["chrf"],
                         "comet": x.get("comet", ""), "ocr_p50_ms": x["ms"]["ocr_p50"], "tong_p50_ms": x["ms"]["total_p50"],
                         "tong_p95_ms": x["ms"]["total_p95"], "tran_bleu": r["gold"]["bleu"], "file": f.name})
    write("pipeline_b.csv", rows)


def pipeline_c() -> None:
    rows = []
    for f in sorted((ROOT / "backend" / "pipeline_c" / "logs").glob("phost-*/result.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        rows.append({"nhan": r["label"], "tap": r["split"], "so_bai": r["talks"], "so_cau_mau": r["ref_sents"], "whisper": r["whisper"],
                     "model_dich": r["mt"], "tham_so_doi": " ".join(r.get("set", [])), "wer": r["wer"], "bleu": r["bleu"],
                     "chrf++": r["chrf"], "comet": r.get("comet", ""), "bleu_cap_bai": r["bleu_doc"], "tran_bleu": r["gold_bleu"],
                     "lech_dau_cau_p90_ms": r["start_err_ms"]["p90"], "rtf": r["rtf"], "thu_muc": f.parent.name})
    write("pipeline_c.csv", rows)


def phan_tich() -> None:
    rep = ROOT / "training" / "reports"
    rows = []
    p = rep / "ct2_check.jsonl"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            for k, v in r["results"].items():
                rows.append({"model": r["label"], "beam": r.get("beam", 4), "tap | tien_to": k, "bleu": v["bleu"], "chrf++": v["chrf"],
                             "giay": v["sec"], "so_cau": v["n"]})
    write("cham_int8_va_beam.csv", rows)
    learning_curve(OUT / "duong_cong_hoc_E8.png")
    if (rep / "learning_curves.png").exists():                 # bản vẽ lúc điểm dev trong Trainer còn bị xáo thứ tự (7.3b)
        shutil.copy2(rep / "learning_curves.png", OUT / "duong_cong_hoc_E1-E7_LOI_DO.png")
    for name in ("error_analysis_iwslt_dev.md", "step0.md", "step0_lengths.png", "decisions.md",
                 "e3_removed_examples.md"):
        if (rep / name).exists():
            shutil.copy2(rep / name, OUT / name)
            print("chép:", name)


def learning_curve(out: Path) -> None:
    """Đường cong học đúng (sau khi sửa lỗi chấm dev): E8, 20.000 bước, chrF++ dev mỗi 2.000 bước."""
    import re
    log = ROOT / "training" / "runs" / "E8.log"
    if not log.exists():
        return
    pts = [tuple(map(float, m)) for m in re.findall(r"\] step (\d+): iwslt_bleu=[\d.]+, iwslt_chrf=([\d.]+), phomt_bleu=[\d.]+, "
                                                    r"phomt_chrf=([\d.]+)", log.read_text(encoding="utf-8", errors="ignore"))]
    pts = [p for p in pts if p[1] > 30]                       # bỏ các dòng của lần chạy E8 đầu tiên (còn lỗi chấm, ~9,7)
    if not pts:
        return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label="IWSLT dev (văn nói)")
    ax.plot([p[0] for p in pts], [p[2] for p in pts], marker="s", label="PhoMT dev (văn viết)")
    ax.set_xlabel("số bước train"); ax.set_ylabel("chrF++"); ax.grid(alpha=.3); ax.legend()
    ax.set_title("E8: điểm dev theo số bước (Marian, batch 32)")
    fig.tight_layout(); fig.savefig(out, dpi=110)
    print("vẽ:", out.name, f"({len(pts)} điểm)")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    loi_dich(); pipeline_a(); pipeline_b(); pipeline_c(); phan_tich()
