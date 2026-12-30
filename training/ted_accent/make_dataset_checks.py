"""Tạo tài liệu để NGƯỜI kiểm chứng dataset trước khi train (các điểm #2–#6, BAO_CAO_TONG_HOP.md mục 3b).

  python -I training/ted_accent/make_dataset_checks.py

Ra: dataset/ted_accent/_review/kiem_chung/ (đoạn âm thanh), trang kiem_chung.html và bảng training/ted_accent/kiem_chung_dataset.xlsx
(mỗi điểm một sheet, cột để chấm). Mẫu chọn ngẫu nhiên với seed 42, nên chạy lại ra đúng các mẫu đó.
  #2 bộ lọc tiếng Anh: 15 video bị loại (link YouTube nhảy tới giữa bài, vì âm thanh không được giữ lại)
  #3 phụ đề người làm (vòng 2): 10 câu mỗi giọng, trên bộ dữ liệu sau đợt 2
  #4 ngưỡng lọc phụ đề lệch: 20 câu có WER(Whisper, phụ đề) trong khoảng 0,2–0,4
  #5b nhãn Whisper: 20 đoạn được giữ (dữ liệu nhãn Whisper) + 10 đoạn bị loại (bộ kiểm chứng 12 bài)
  #6 rò rỉ người nói: tên người nói (tách từ tiêu đề) của mọi bài, đánh dấu tên xuất hiện ở hơn một tập
"""
import html
import json
import random
import re
import sys
import wave
from collections import defaultdict
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DS = ROOT / "dataset" / "ted_accent"
DP = ROOT / "dataset" / "ted_accent_whisper_label"
OUT = DS / "_review" / "kiem_chung"
sys.path.insert(0, str(HERE))
from label_vn_names import plain, speaker   # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout import home, organize, talk_dir  # noqa: E402

SEED, PAD = 42, 0.3


def clip(root: Path, tid: str, start: float, end: float, name: str) -> str:
    dst = OUT / f"{name}.wav"
    dst.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(talk_dir(tid) / "audio.wav")) as w:
        sr = w.getframerate()
        s = max(0.0, start - PAD)
        w.setpos(int(s * sr))
        frames = w.readframes(int((end + PAD - s) * sr))
        params = w.getparams()
    with wave.open(str(dst), "wb") as o:
        o.setparams(params)
        o.writeframes(frames)
    return f"kiem_chung/{dst.name}"


def segs(root: Path, tid: str) -> list[dict]:
    p = talk_dir(tid) / "segments.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    rng = random.Random(SEED)
    split = json.loads((DS / "split.json").read_text(encoding="utf-8"))["split"]
    human = {t["id"]: t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))}
    pseudo = {t["id"]: t for t in json.loads((DP / "index.json").read_text(encoding="utf-8"))} if (DP / "index.json").exists() else {}
    where = {tid: part for part in ("train", "dev", "test") for tid in split[part]}
    where.update({tid: "train (nhãn Whisper)" for tid in split.get("train_pseudo", [])})
    sheets, html_parts = {}, []

    # #2: video bị bộ lọc tiếng Anh loại
    rej = json.loads((DS / "rejected.json").read_text(encoding="utf-8")) if (DS / "rejected.json").exists() else {}
    picks = rng.sample(sorted(rej.items()), min(15, len(rej)))
    sheets["2_loc_tieng_anh"] = (["id", "giong_doan", "tieu_de", "wer_kiem_tra", "link", "ket_qua (dung_loai / loai_oan)", "ghi_chu"],
                                 [[k, v["accent"], v["title"], v["check_wer"], f"https://www.youtube.com/watch?v={k}&t=300", "", ""]
                                  for k, v in picks])
    html_parts.append("<h2>#2 Bộ lọc tiếng Anh: video bị loại</h2><p>Mở link, nghe khoảng 10 giây: <b>dung_loai</b> = thật sự không phải "
                      "tiếng Anh; <b>loai_oan</b> = là tiếng Anh mà bị loại.</p>" + "".join(
                          f"<div class='c'>{html.escape(v['title'] or '')} · WER kiểm tra {v['check_wer']} · "
                          f"<a href='https://www.youtube.com/watch?v={k}&t=300' target='_blank'>YouTube</a></div>" for k, v in picks))

    # #3: vòng 2, 10 câu mỗi giọng trên dữ liệu phụ đề người làm đang dùng
    rows3, parts3 = [], []
    for acc in sorted({human[t]["accent"] for t in where if t in human}):
        pool = [(tid, k, s) for tid in where if tid in human and human[tid]["accent"] == acc
                for k, s in enumerate(segs(DS, tid)) if 3 <= len(s["en"].split()) <= 40]
        for tid, k, s in rng.sample(pool, min(10, len(pool))):
            sid = f"v2_{tid}_{k:04d}"
            rel = clip(DS, tid, s["start"], s["end"], sid)
            rows3.append([sid, acc, where[tid], s["en"], s.get("vi", ""), "", "", "", ""])
            parts3.append(f"<div class='c'><b>{sid}</b> · {acc} · {where[tid]}<br><audio controls preload='none' src='{rel}'></audio>"
                          f"<div>EN: {html.escape(s['en'])}</div><div>VI: {html.escape(s.get('vi', ''))}</div></div>")
    sheets["3_phu_de_nguoi_lam"] = (["id_cau", "giong", "tap", "en", "vi", "en_dung (dung/rut_gon/sai)",
                                     "thoi_gian (dung/cat_dau/cat_cuoi/lech)", "vi_dung (dung/thieu_y/sai/lech_cau/khong_co)", "ghi_chu"], rows3)
    html_parts.append("<h2>#3 Phụ đề người làm (vòng 2)</h2><p>Nghe từng câu, chấm 3 cột trong sheet 3.</p>" + "".join(parts3))

    # #4: câu sát ngưỡng lọc phụ đề lệch
    scores = [json.loads(x) for x in (DS / "label_scores.jsonl").read_text(encoding="utf-8").splitlines()] \
        if (DS / "label_scores.jsonl").exists() else []
    near = [r for r in scores if 0.2 <= r["wer"] <= 0.4 and r["id"] in human]
    rows4, parts4 = [], []
    for r in rng.sample(near, min(20, len(near))):
        s = segs(DS, r["id"])[r["k"]]
        sid = f"nguong_{r['id']}_{r['k']:04d}"
        rel = clip(DS, r["id"], s["start"], s["end"], sid)
        rows4.append([sid, human[r["id"]]["accent"], r["wer"], "giữ" if r["wer"] <= 0.3 else "bỏ", s["en"], "", ""])
        parts4.append(f"<div class='c'><b>{sid}</b> · WER {r['wer']} · đang <b>{'giữ' if r['wer'] <= 0.3 else 'bỏ'}</b><br>"
                      f"<audio controls preload='none' src='{rel}'></audio><div>Phụ đề: {html.escape(s['en'])}</div></div>")
    sheets["4_nguong_loc"] = (["id_cau", "giong", "wer", "dang_xu_ly", "phu_de", "phu_de_dung (dung/sai)", "ghi_chu"], rows4)
    html_parts.append("<h2>#4 Ngưỡng lọc phụ đề lệch (WER &gt; 0,3 thì bỏ)</h2><p>Nghe từng câu: phụ đề có đúng lời nói không? "
                      "Nếu câu đang bị bỏ mà phụ đề đúng, hoặc đang giữ mà phụ đề sai, thì ngưỡng cần chỉnh.</p>" + "".join(parts4))

    # #5b: nhãn Whisper, đoạn được giữ + đoạn bị loại
    rows5, parts5 = [], []
    kept_pool = [(tid, s) for tid in split.get("train_pseudo", []) for s in segs(DP, tid)]
    for tid, s in rng.sample(kept_pool, min(20, len(kept_pool))):
        sid = f"whisper_giu_{tid}_{int(s['start'])}"
        rel = clip(DP, tid, s["start"], s["end"], sid)
        rows5.append([sid, "giữ", s["agree_wer"], s["en"], "", ""])
        parts5.append(f"<div class='c'><b>{sid}</b> · <b>được giữ</b><br><audio controls preload='none' src='{rel}'></audio>"
                      f"<div>Nhãn Whisper: {html.escape(s['en'])}</div></div>")
    def pl_keep(s: dict) -> bool:               # đúng điều kiện giữ đoạn của pseudo_label.keep (không import vì file đó cần torch)
        w = re.findall(r"[a-z0-9']+", plain(s["en"]))
        loop = any(sum(1 for i in range(len(w) - n + 1) if w[i:i + n] == g) >= 3
                   for n in (2, 3, 4, 5) for g in (w[j:j + n] for j in range(len(w) - n + 1)))
        return s["agree_wer"] <= 0.2 and 1.0 <= s["end"] - s["start"] <= 29 and len(w) >= 3 and not loop
    drop_pool = []
    for c in (ROOT / "training" / "runs" / "pseudo_validate").glob("*.json"):
        drop_pool += [(c.stem, s) for s in json.loads(c.read_text(encoding="utf-8")) if not pl_keep(s)]
    for tid, s in rng.sample(drop_pool, min(10, len(drop_pool))):
        sid = f"whisper_bo_{tid}_{int(s['start'])}"
        rel = clip(DS, tid, s["start"], s["end"], sid)
        rows5.append([sid, "bỏ", s["agree_wer"], s["en"], "", ""])
        parts5.append(f"<div class='c'><b>{sid}</b> · <b>bị loại</b><br><audio controls preload='none' src='{rel}'></audio>"
                      f"<div>Nhãn Whisper: {html.escape(s['en'])}</div></div>")
    sheets["5b_nhan_whisper"] = (["id_doan", "bo_loc", "do_lech_voi_phu_de_tu_dong", "nhan_whisper",
                                  "ket_qua (khop / sai_vai_tu / sai_nang)", "ghi_chu"], rows5)
    html_parts.append("<h2>#5b Nhãn Whisper</h2><p>Nghe từng đoạn, so với nhãn: <b>khop</b> / <b>sai_vai_tu</b> / <b>sai_nang</b>. "
                      "Đoạn bị loại mà nhãn khớp nghĩa là bộ lọc bỏ oan.</p>" + "".join(parts5))

    # #6: rò rỉ người nói giữa các tập
    by_name, rows6 = defaultdict(set), []
    for tid, part in where.items():
        t = human.get(tid) or pseudo.get(tid)
        name = speaker(t.get("title") or "")[0] if t else ""
        key = " ".join(plain(name).split())
        if key:
            by_name[key].add(part.split()[0])
        rows6.append([tid, part, t["accent"] if t else "", t.get("title") if t else "", name, key])
    for r in rows6:
        r.append("CÓ: tên này nằm ở hơn một tập" if r[5] and len(by_name[r[5]]) > 1 else "")
        r.append("")
    rows6.sort(key=lambda r: (r[6] == "", r[5], r[1]))
    sheets["6_ro_ri_nguoi_noi"] = (["id", "tap", "giong", "tieu_de", "ten_nguoi_noi", "ten_chuan_hoa", "trung_ten",
                                    "ket_qua (cung_nguoi / khac_nguoi)"], rows6)
    n_dup = sum(1 for r in rows6 if r[6])
    html_parts.append(f"<h2>#6 Rò rỉ người nói</h2><p>{n_dup} bài có tên người nói xuất hiện ở hơn một tập (tô đỏ, nằm đầu sheet 6). "
                      "Xem từng cặp: cùng một người thì phải chuyển về chung một tập.</p>")

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    red = PatternFill("solid", fgColor="F8CBAD")
    for name, (head, rows) in sheets.items():
        ws = wb.create_sheet(name)
        ws.append(head)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append(r)
            if name.startswith("6") and r[6]:
                for c in ws[ws.max_row]:
                    c.fill = red
    wb.save(HERE / "kiem_chung_dataset.xlsx")
    page = ("<!DOCTYPE html><meta charset='utf-8'><title>Kiểm chứng dataset</title><style>body{font:14px system-ui;max-width:900px;"
            "margin:20px auto;padding:0 12px}.c{padding:8px 0;border-bottom:1px solid #ddd}audio{width:100%;margin:4px 0}</style>"
            "<h1>Kiểm chứng dataset trước khi train</h1><p>Chấm vào training/ted_accent/kiem_chung_dataset.xlsx (mỗi mục một sheet).</p>"
            + "".join(html_parts))
    (DS / "_review" / "kiem_chung.html").write_text(page, encoding="utf-8")
    print({k: len(v[1]) for k, v in sheets.items()}, "| tên trùng giữa các tập:", n_dup)


if __name__ == "__main__":
    main()
