"""Đợt 23: tìm video ứng viên cho dev v3 / test v3 (nhiều người nói hơn cho mỗi giọng). CHỈ TÌM, không tải.

  python -I training/ted_accent/find_eval_candidates.py [--only india] [--per-query 20]

Điều kiện một ứng viên:
  - âm thanh tiếng Anh, dài 3–30 phút (TED/TEDx) hoặc 3–40 phút (nguồn khác), có phụ đề EN DO NGƯỜI LÀM (không phải tự động):
    dev/test không bao giờ dùng nhãn Whisper;
  - chưa có trong dataset (index, nhãn Whisper, rejected);
  - người nói (tách từ tiêu đề) chưa có trong dataset, và mỗi người nói chỉ một video: tránh rò rỉ người nói giữa train và dev/test.
Ra training/ted_accent/review_eval_v3.xlsx để người nghe điền cột giong_that (v = đúng giọng đoán, x = không phải,
hoặc tên giọng thật). Sheet thứ hai liệt kê bài ĐÃ TẢI đang chờ xác nhận (_cho_xac_nhan), nghe được luôn.
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_dataset as bd  # noqa: E402
from label_vn_names import speaker  # noqa: E402

HERE = Path(__file__).resolve().parent
DS = bd.OUT
DP = DS.parent / "ted_accent_whisper_label"
OUT = HERE / "review_eval_v3.xlsx"

# Trọng tâm (người làm đề tài chọn, 29/12): châu Á (Việt Nam > Nhật > Hàn > Trung), Trung Đông / Ả Rập, Ấn Độ.
# Đích: mỗi giọng khoảng 4 người nói ở dev và 4 ở test; tỉ lệ người nghe xác nhận đúng giọng ở đợt 2 là 44–86%, nên tìm dư.
NEED = {"vietnam": 15, "japan": 12, "korea": 12, "china": 10, "middle_east": 15, "india": 15}
# Từ khoá thêm vào accents_v2.json (bài cũ đã lấy hết ở các từ khoá đầu).
EXTRA_QUERIES = {
    "vietnam": {"ted": ["TEDxRMITVietnam", "TEDxVinUniversity", "TEDxHUST", "TEDxBuiVienStreet", "TEDxVNU",
                        "TEDxYouth Hanoi English", "TEDxFTU", "TEDxUEH"],
                "other": ["Vietnamese founder English keynote", "Vietnamese doctor English talk"]},
    "japan": {"ted": ["TEDxShibuya", "TEDxKobe", "TEDxHiroshima", "TEDxWasedaU", "TEDxSophiaU", "TEDxHimi",
                      "TEDxSeeds", "TEDxKyotoUniversity"],
              "other": ["Japanese researcher English presentation", "Japanese engineer English talk"]},
    "korea": {"ted": ["TEDxDaegu", "TEDxSogangU", "TEDxPOSTECH", "TEDxHanyangU", "TEDxEwhaWomansU", "TEDxUlsan"],
              "other": ["Korean researcher English presentation", "Korean founder English keynote"]},
    "china": {"ted": ["TEDxXiamen", "TEDxHangzhou", "TEDxTsinghuaU", "TEDxPekingU", "TEDxSuzhou", "TEDxWuhan"],
              "other": ["Chinese researcher English presentation", "Chinese founder English keynote"]},
    "middle_east": {"ted": ["TEDxJeddah", "TEDxKuwait", "TEDxMuscat", "TEDxBaghdad", "TEDxAlexandria", "TEDxRamallah",
                            "TEDxManama", "TEDxMarrakesh", "TEDxTunis", "TEDxAUB", "TEDxQatarUniversity", "TEDxKFUPM"],
                    "other": ["Arab entrepreneur English keynote", "Lebanese speaker English talk",
                              "Jordanian speaker English talk", "Emirati speaker English talk"]},
    "india": {"ted": ["TEDxIITMadras", "TEDxIIMAhmedabad", "TEDxKolkata", "TEDxJaipur", "TEDxBITSPilani", "TEDxGateway"],
              "other": ["Indian researcher English presentation"]},
}


def key(name: str) -> str:
    d = unicodedata.normalize("NFD", name.lower())
    return re.sub(r"[^a-z ]", "", "".join(c for c in d if unicodedata.category(c) != "Mn")).strip()


def known() -> tuple[set[str], set[str]]:
    ids, names = set(), set()
    for p in (DS / "index.json", DP / "index.json"):
        if p.exists():
            for t in json.loads(p.read_text(encoding="utf-8")):
                ids.add(t["id"])
                n = key(speaker(t.get("title") or "")[0])
                if n:
                    names.add(n)
    rej = DS / "rejected.json"
    if rej.exists():
        ids |= set(json.loads(rej.read_text(encoding="utf-8")))
    return ids, names


def search_accent(acc: str, plan: dict, need: int, ids: set, names: set, per_query: int) -> list[dict]:
    out: list[dict] = []
    for ted_only, queries in ((True, plan.get("ted", [])), (False, plan.get("other", []))):
        for q in queries:
            if len(out) >= need:
                return out
            try:
                flat = bd.search_flat(q, per_query)
            except Exception as e:
                print(f"[{acc}] '{q}': LỖI {type(e).__name__}", flush=True)
                continue
            got = 0
            for f in flat:
                if len(out) >= need:
                    break
                if not f.get("id") or f["id"] in ids or not bd.quick_ok(f, ted_only):
                    continue
                ids.add(f["id"])
                info = bd.full_info(f["id"])
                if not bd.usable(info, ted_only=ted_only, need_vi=False):
                    continue
                name = speaker(info.get("title") or "")[0]
                if name and key(name) in names:      # người nói đã có trong dataset hoặc đã có ứng viên khác
                    continue
                if name:
                    names.add(key(name))
                en, vi = bd.subs_keys(info)
                out.append({"id": info["id"], "giong_doan": acc, "tieu_de": info.get("title"), "nguoi_noi": name,
                            "kenh": info.get("channel") or info.get("uploader"),
                            "url": f"https://www.youtube.com/watch?v={info['id']}&t=120",
                            "phut": round((info.get("duration") or 0) / 60, 1), "phu_de_vi": "có" if vi else "",
                            "tu_khoa": f"{'TED' if ted_only else 'khác'}: {q}"})
                got += 1
            print(f"[{acc}] '{q}': {len(flat)} kết quả, +{got} ứng viên (có {len(out)}/{need})", flush=True)
    return out


def pending_rows() -> list[list]:
    rows = []
    for t in json.loads((DS / "index.json").read_text(encoding="utf-8")):
        if t.get("review") == "pending" and t["accent"] in NEED:
            rows.append([t["id"], t["accent"], t.get("title"), speaker(t.get("title") or "")[0],
                         f"https://www.youtube.com/watch?v={t['id']}&t=120", t.get("speech_min"), "", ""])
    return sorted(rows, key=lambda r: (r[1], r[0]))


def write(cands: list[dict]) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "ung_vien_moi"
    cols = ["id", "giong_doan", "tieu_de", "nguoi_noi", "kenh", "url", "phut", "phu_de_vi", "tu_khoa", "giong_that", "ghi_chu"]
    ws.append(cols)
    for c in cands:
        ws.append([c.get(k, "") for k in cols])
    ws2 = wb.create_sheet("da_tai_cho_nghe")
    ws2.append(["id", "giong_doan", "tieu_de", "nguoi_noi", "url", "phut_loi_noi", "giong_that", "ghi_chu"])
    for r in pending_rows():
        ws2.append(r)
    ws3 = wb.create_sheet("huong_dan")
    for line in ["Mở url (đã tua tới phút 2), nghe khoảng 30 giây, điền cột giong_that:",
                 "  v = đúng giọng đoán; x = không phải giọng đó; hoặc ghi tên giọng thật (vd: us, uk, india...).",
                 "  Bỏ trống = chưa nghe. ghi_chu: tiếng ồn, nhạc nền, nhiều người nói, ...",
                 "Sheet ung_vien_moi: CHƯA tải, đều có phụ đề EN do người làm, người nói chưa có trong dataset.",
                 "Sheet da_tai_cho_nghe: đã tải từ đợt 2, đang chờ xác nhận giọng.",
                 "Bài được xác nhận sẽ được tải, kiểm tra tiếng Anh, và dùng cho dev v3 / test v3 (phần còn dư vào train)."]:
        ws3.append([line])
    for w in (ws, ws2):
        for cell in w[1]:
            cell.font = Font(bold=True)
        hdr = [c.value for c in w[1]]
        w.cell(1, hdr.index("giong_that") + 1).fill = PatternFill("solid", fgColor="FFF2CC")
        w.column_dimensions["C"].width = 70
        w.freeze_panes = "A2"
    wb.save(OUT)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--per-query", type=int, default=20)
    a = ap.parse_args()
    plans = json.loads((HERE / "accents_v2.json").read_text(encoding="utf-8"))
    for acc, extra in EXTRA_QUERIES.items():
        for k in ("ted", "other"):
            plans[acc][k] = plans[acc].get(k, []) + extra.get(k, [])
    ids, names = known()
    cands = []
    for acc, need in NEED.items():
        if a.only and acc != a.only:
            continue
        cands += search_accent(acc, plans[acc], need, ids, names, a.per_query)
        write(cands)                                 # ghi dần, dừng giữa chừng vẫn có file
    write(cands)
    by = {}
    for c in cands:
        by[c["giong_doan"]] = by.get(c["giong_doan"], 0) + 1
    print("ứng viên theo giọng:", by, "| ghi", OUT, flush=True)


if __name__ == "__main__":
    main()
