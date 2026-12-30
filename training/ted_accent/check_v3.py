"""Đợt 23: kiểm tra và chốt dev v3 / test v3.

  python -I training/ted_accent/check_v3.py [--chi-gop]

1. Gộp: dev_v3 = dev (v2) + bài gán tay dev_v3; test_v3 = test (v2) + bài gán tay test_v3 (các bài keep). Dev/test v1, v2 giữ nguyên.
2. Rò rỉ người nói: mỗi người nói (tên trong index, hoặc tách từ tiêu đề) chỉ được ở một trong train / dev_v3 / test_v3.
3. Chất lượng từng bài MỚI: Whisper base.en nghe lại mọi câu, so với nhãn:
   - WER cả bài cao (> 0,5) = có thể không phải tiếng Anh, hoặc phụ đề lệch thời gian;
   - câu lệch nhiều (WER >= 0,5, >= 4 từ) đưa ra sheet để người nghe lại (link tua đúng giây);
   - thống kê câu: dài > 20 s, ngắn < 1 s, chồng thời gian, vượt độ dài âm thanh.
Ra split.json (dev_v3, test_v3) và hai sheet kiem_tra_v3, cau_nghi_sai trong review_eval_v3.xlsx.
"""
import json
import re
import sys
import unicodedata
import wave
from collections import defaultdict
from pathlib import Path

import jiwer
import numpy as np
import openpyxl
from openpyxl.styles import Font

sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_vn_names import speaker  # noqa: E402
from layout import talk_dir  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset" / "ted_accent"
DP = ROOT / "dataset" / "ted_accent_whisper_label"
SHEET = Path(__file__).resolve().parent / "review_eval_v3.xlsx"
# Bài dev/test CŨ không đưa vào v3 vì rò rỉ người nói (v1, v2 giữ nguyên để so kết quả cũ).
V3_EXCLUDE = {"bGlgJ3iCG-w": "Hoang Huy Nguyen có bài train P7ZDi_2ngao (rò rỉ đã ghi ở đợt 14)"}


def norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", s)).strip()


def who(t: dict) -> str:
    n = t.get("speaker") if t.get("eval_part") else speaker(t.get("title") or "")[0]
    d = unicodedata.normalize("NFD", (n or "").lower().replace("đ", "d"))       # bỏ dấu tiếng Việt, không xoá cả chữ
    d = "".join(c for c in d if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", d)).strip() or f"?{t['id']}"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    index = {t["id"]: t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))}
    pidx = {t["id"]: t for t in json.loads((DP / "index.json").read_text(encoding="utf-8"))}
    sp_all = json.loads((DS / "split.json").read_text(encoding="utf-8"))
    sp = sp_all["split"]
    new = {p: [t["id"] for t in index.values() if t.get("eval_part") == p and t.get("keep", True)]
           for p in ("dev_v3", "test_v3", "train_extra")}
    sp["dev_v3"] = [i for i in dict.fromkeys(sp["dev"] + new["dev_v3"]) if i not in V3_EXCLUDE]
    sp["test_v3"] = [i for i in dict.fromkeys(sp["test"] + new["test_v3"]) if i not in V3_EXCLUDE]
    sp["train_extra"] = new["train_extra"]
    (DS / "split.json").write_text(json.dumps(sp_all, ensure_ascii=False, indent=1), encoding="utf-8")

    # 2. rò rỉ người nói giữa train / dev_v3 / test_v3
    allx = {**pidx, **index}
    parts = {"train": sp["train"] + sp.get("train_pseudo", []) + sp["train_extra"], "dev_v3": sp["dev_v3"], "test_v3": sp["test_v3"]}
    where = defaultdict(set)
    for p, ids in parts.items():
        for i in ids:
            where[who(allx[i])].add(p)
    leaks = {k: sorted(v) for k, v in where.items() if len(v) > 1 and not k.startswith("?")}
    print("rò rỉ người nói:", leaks or "không có", flush=True)
    if "--chi-gop" in sys.argv:                     # chỉ gộp tập và dò rò rỉ, không chạy lại Whisper
        return

    # 3. chất lượng bài mới
    from faster_whisper import WhisperModel
    wm = WhisperModel("base.en", device="cpu", compute_type="int8", cpu_threads=4,
                      download_root=str(ROOT / "pipeline_a" / "models" / "whisper"))
    rows, bad_rows = [], []
    only = set(sys.argv[sys.argv.index("--ids") + 1:]) if "--ids" in sys.argv else None     # chỉ kiểm tra các bài này
    for p in ("dev_v3", "test_v3", "train_extra"):
        for tid in new[p]:
            if only is not None and tid not in only:
                continue
            t, folder = index[tid], talk_dir(tid)
            segs = [json.loads(x) for x in (folder / "segments.jsonl").read_text(encoding="utf-8").splitlines()]
            with wave.open(str(folder / "audio.wav")) as w:
                sr = w.getframerate()
                audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
            span = len(audio) / sr
            refs, hyps = [], []
            for s in segs:
                r = norm(s["en"])
                if not r:
                    continue
                a = audio[int(max(0, s["start"] - 0.2) * sr): int((s["end"] + 0.2) * sr)]
                out, _ = wm.transcribe(a, beam_size=1, language="en", temperature=0.0, condition_on_previous_text=False,
                                       vad_filter=False)
                h = norm(" ".join(x.text for x in out))
                refs.append(r)
                hyps.append(h)
                wer = jiwer.wer(r, h or "trong")
                if wer >= 0.5 and len(r.split()) >= 4:
                    bad_rows.append([tid, p, t["accent"], round(s["start"], 1), round(wer, 2), s["en"], h,
                                     f"https://www.youtube.com/watch?v={tid}&t={max(0, int(s['start']) - 1)}s", ""])
            wer_all = jiwer.wer(" ".join(refs), " ".join(hyps)) if refs else 1.0
            d = [s["end"] - s["start"] for s in segs]
            overlap = sum(1 for a_, b_ in zip(segs, segs[1:]) if b_["start"] < a_["end"] - 1e-3)
            n_bad = sum(1 for r in bad_rows if r[0] == tid)
            verdict = "ỔN" if wer_all <= 0.3 else ("XEM LẠI" if wer_all <= 0.5 else "NGHI KHÔNG DÙNG ĐƯỢC")
            rows.append([tid, p, t["accent"], t.get("speaker"), t.get("label_source"), len(segs), round(sum(d) / 60, 1),
                         round(100 * wer_all, 1), n_bad, sum(x > 20 for x in d), sum(x < 1 for x in d), overlap,
                         sum(s["end"] > span + 0.05 for s in segs), verdict])
            print(f"{tid} {p:11} {t['accent']:8} WER {100 * wer_all:5.1f}% | {len(segs)} câu, câu nghi sai {n_bad}, "
                  f"> 20 s: {rows[-1][9]}, chồng: {overlap} → {verdict}", flush=True)

    if only is not None:                              # chạy một phần: không ghi đè sheet tổng
        return
    wb = openpyxl.load_workbook(SHEET)
    for name, hdr, data in (
            ("kiem_tra_v3", ["id", "tap", "giong", "nguoi_noi", "nguon_nhan", "so_cau", "phut_loi_noi", "wer_whisper_base_%",
                             "so_cau_nghi_sai", "cau_dai_hon_20s", "cau_ngan_hon_1s", "cau_chong_thoi_gian", "cau_vuot_am_thanh",
                             "ket_luan"], rows),
            ("cau_nghi_sai", ["id", "tap", "giong", "giay", "wer", "nhan", "whisper_nghe", "url", "nguoi_nghe (dung/sai/sua: ...)"],
             bad_rows)):
        if name in wb.sheetnames:
            del wb[name]
        ws = wb.create_sheet(name)
        for j, h in enumerate(hdr, 1):
            ws.cell(1, j, h).font = Font(bold=True)
        for r in data:
            ws.append(r)
        ws.freeze_panes = "A2"
    wb["cau_nghi_sai"].column_dimensions["F"].width = 60
    wb["cau_nghi_sai"].column_dimensions["G"].width = 60
    wb.save(SHEET)
    cnt = {p: defaultdict(set) for p in ("dev_v3", "test_v3")}
    for p in cnt:
        for i in sp[p]:
            cnt[p][allx[i]["accent"]].add(who(allx[i]))
    print("số người nói:", {p: {a: len(v) for a, v in sorted(c.items())} for p, c in cnt.items()}, flush=True)
    print("số bài: dev_v3", len(sp["dev_v3"]), "| test_v3", len(sp["test_v3"]), "| train_extra", len(sp["train_extra"]), flush=True)


if __name__ == "__main__":
    main()
