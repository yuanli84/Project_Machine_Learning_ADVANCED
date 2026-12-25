"""Áp nhãn giọng do NGƯỜI NGHE xác nhận (review_accents.xlsx) vào bộ dữ liệu.

  python -I training/ted_accent/apply_review.py

Quy tắc (ghi trong báo cáo):
  - "dung": giữ giọng đã đoán.
  - "sai"/"ko" mà ghi chú nói rõ giọng thật là Mỹ hoặc Anh: chuyển bài sang giọng đó (RELABEL bên dưới, đọc từ ghi chú).
  - giọng pha, không rõ, không có lời nói, hoặc giọng chỉ có 1 bài (không chia được train/test): bỏ (DROP).
Ra index.json có thêm accent_guess, accent (nhãn cuối), review, review_note, keep; và bảng accent_final.csv.
"""
import csv
import json
import sys
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
DS = HERE.parents[1] / "dataset" / "ted_accent"

# nhãn sai nhưng ghi chú nói rõ giọng thật
RELABEL = {
    "QijH4UAqGD8": "us",   # "người Mỹ da đen, không phải châu Phi"
    "CyElHdaqkjo": "us", "MY5SatbZMAo": "us", "lKsvLGdoIH8": "us", "GqGksNRYu8s": "us", "fkOMupkw5D8": "uk",
    "iBMfg4WkKL8": "us", "R9g3Q-qvtss": "us", "U-jDA7ulwa0": "us", "RsXLT2z3X8g": "us", "8kjN1PnEGhA": "us",
    "k4vzhweOefs": "us", "VYU25aJpg5o": "us", "arj7oStGLkU": "us", "9kxL9Cf46VM": "us", "ts5MKtXNpMQ": "us",
    "ORthzIOEf30": "us", "MT2q1YKZQPE": "us", "R1vskiVDwl4": "us",
}
# bỏ: giọng pha / không rõ, không có lời nói, hoặc giọng chỉ có một bài
DROP = {
    "eVFzbxmKNUw": "giọng pha Úc + Mỹ",
    "RKK7wGAYP6k": "không còn đặc trưng giọng Pháp, không rõ giọng",
    "3r1IPsldbBg": "không còn đặc trưng giọng Latin, không rõ giọng",
    "g85WsxE1gAU": "nhiều người nói (Thổ Nhĩ Kỳ, Ả Rập, Mỹ)",
    "B4cEYHKOhVM": "video nhảy, không có lời nói tiếng Anh",
    "X564_fIhp_0": "video biểu diễn",
    "wiRhY8TU9qQ": "người Nga: chỉ một bài, không chia được train/test",
    "czW-xBvDtHY": "người Tây Ban Nha: chỉ một bài",
    "o_XVt5rdpFY": "người Slovakia: chỉ một bài",
}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ws = openpyxl.load_workbook(HERE / "review_accents.xlsx", data_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    head = rows[0]
    reviewed = [dict(zip(head, r)) for r in rows[1:] if any(r)]
    # Excel đọc id bắt đầu bằng "-" như công thức (#NAME?); khôi phục theo thứ tự dòng của file CSV gốc
    ids = [r["id"] for r in csv.DictReader((HERE / "review_accents.csv").open(encoding="utf-8-sig"))]
    assert len(ids) == len(reviewed), (len(ids), len(reviewed))
    index = {t["id"]: t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))}
    for rid, r in zip(ids, reviewed):
        assert r["id"] in (rid, "#NAME?"), (rid, r["id"])
        t = index[rid]
        t.setdefault("accent_guess", t["accent"])
        verdict = (r.get("xac_nhan_giong") or "").strip().lower()
        t["review"] = "dung" if verdict == "dung" else "sai"
        t["review_note"] = (r.get("ghi_chu") or "").strip()
        t["keep"] = rid not in DROP
        t["drop_reason"] = DROP.get(rid, "")
        t["accent"] = RELABEL.get(rid, t["accent_guess"]) if t["review"] == "sai" else t["accent_guess"]
        if t["review"] == "sai" and rid not in RELABEL and rid not in DROP:
            sys.exit(f"{rid}: nhãn 'sai' nhưng chưa có quy tắc RELABEL/DROP (ghi chú: {t['review_note']})")
    (DS / "index.json").write_text(json.dumps(list(index.values()), ensure_ascii=False, indent=1), encoding="utf-8")

    acc = {}
    for t in index.values():
        g = acc.setdefault(t["accent_guess"], {"bai": 0, "dung": 0})
        g["bai"] += 1
        g["dung"] += t["review"] == "dung"
    final = {}
    for t in index.values():
        if t["keep"]:
            f = final.setdefault(t["accent"], {"bai": 0, "phut": 0.0})
            f["bai"] += 1
            f["phut"] += t["speech_min"]
    with (HERE / "accent_final.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["giong", "bai_doan", "doan_dung", "do_chinh_xac_doan", "bai_sau_xac_nhan", "phut_sau_xac_nhan"])
        for g in sorted(set(acc) | set(final)):
            a, f = acc.get(g, {"bai": 0, "dung": 0}), final.get(g, {"bai": 0, "phut": 0.0})
            w.writerow([g, a["bai"], a["dung"], f"{a['dung'] / a['bai']:.0%}" if a["bai"] else "", f["bai"], round(f["phut"], 1)])
            print(f"{g:12} đoán {a['bai']:2} bài, đúng {a['dung']:2} | sau xác nhận: {f['bai']:2} bài, {f['phut']:5.1f} phút")
    n = len(index)
    ok = sum(t["review"] == "dung" for t in index.values())
    print(f"đoán đúng {ok}/{n} = {ok / n:.0%}; chuyển nhãn {len(RELABEL)}, bỏ {len(DROP)}")


if __name__ == "__main__":
    main()
