"""BƯỚC 5 — Thí nghiệm trên từng pipeline (A: giọng nói trực tiếp, B: chữ trong ảnh, C: video), trên tập dev.

Danh sách: quy_trinh/thong_so/thi_nghiem_pipeline.json (câu hỏi, lệnh đo, quyết định).

    python quy_trinh/05_thi_nghiem_pipeline.py --list            # xem toàn bộ
    python quy_trinh/05_thi_nghiem_pipeline.py --list --pipeline B
    python quy_trinh/05_thi_nghiem_pipeline.py --id B13          # chạy lại một thí nghiệm
    python quy_trinh/05_thi_nghiem_pipeline.py --pipeline C      # chạy lần lượt mọi thí nghiệm của C

Kết quả: pipeline_*/logs/*.json → quy_trinh/ket_qua/pipeline_{a,b,c}.csv (bước tổng hợp).
Thời gian (CPU): A ~12–25 phút / thí nghiệm (10 bài), B ~2–4 phút, C ~10–20 phút (15 bài).
"""
import argparse
import json
import shlex
from _chung import ROOT, THONG_SO, PY_APP, tieu_de, chay


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--id")
    ap.add_argument("--pipeline", choices=["A", "B", "C"])
    a = ap.parse_args()
    cfg = json.loads((THONG_SO / "thi_nghiem_pipeline.json").read_text(encoding="utf-8"))
    exps = [e for e in cfg["thi_nghiem"] if (not a.pipeline or e["pipeline"] == a.pipeline) and (not a.id or e["id"] == a.id)]
    if a.list or not (a.id or a.pipeline):
        for e in exps:
            print(f"{e['pipeline']} {e['id']:16} | {e['cau_hoi']}\n{'':20} → {e['quyet_dinh']}"
                  + (" [chỉ còn trong báo cáo]" if e.get("khong_chay_lai") else ""))
        return
    if not exps:
        raise SystemExit(f"Không có thí nghiệm {a.id}")
    for e in exps:
        if e.get("khong_chay_lai"):
            print(f"Bỏ qua {e['id']}: {e['khong_chay_lai']}")
            continue
        bo_do = cfg["bo_do"][e["pipeline"]]
        tieu_de(f"BƯỚC 5 — Thí nghiệm {e['pipeline']} / {e['id']}", e["cau_hoi"])
        print("Dữ liệu:", bo_do["du_lieu"], "| chỉ số:", bo_do["chi_so"])
        args = shlex.split(e["lenh"])
        ghim = [] if e.get("dung_cau_hinh_hien_tai") else bo_do.get("co_dinh_luc_thi_nghiem", [])
        if ghim:          # đặt trước tham số của thí nghiệm để tham số của thí nghiệm (nếu trùng) được áp sau và thắng
            if "--set" in args:
                i = args.index("--set") + 1
                args[i:i] = ghim
            else:
                args += ["--set", *ghim]
        chay(PY_APP, [bo_do["script"], *args, "--label", e["id"]], ROOT / bo_do["thu_muc"])
        print(f"\nQuyết định đã ghi trong báo cáo: {e['quyet_dinh']}")


if __name__ == "__main__":
    main()
