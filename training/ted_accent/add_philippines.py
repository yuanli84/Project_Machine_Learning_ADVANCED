"""Đợt 23: đưa 28 bài TEDx/TED giọng Philippines (training/ted_accent/philipine.xlsx, người làm đề tài nghe và đánh dấu đoạn giữ) vào dataset.

  python -I training/ted_accent/add_philippines.py

- Mỗi bài một người nói. Chia: 4 người dev_v3, 4 người test_v3 (chỉ chọn bài keep_full: không phải cắt gì), 20 người train_extra.
- Đoạn giữ lấy từ cột keep_segments (nhiều đoạn cách nhau bởi ";"), bỏ thêm đoạn nhiễu người nghe ghi trong audio_notes;
  mỗi bài lấy tối đa MAX_MIN phút tính theo các đoạn giữ (quyết định của người làm đề tài: 20 phút).
Gọi add_channel_eval.py, nên phụ đề người làm được ưu tiên, không có thì dùng phụ đề tự động gốc tiếng Anh.
"""
import subprocess
import sys
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
PY = sys.executable
MAX_MIN = 20.0
DEV = ["01OM492LjmY", "HORFwoaIz2g", "7SkBEblNoAk", "nC06omD-0kA"]
TEST = ["pQBawObMFOY", "nYzgoBVwG0A", "XcTLzueNk4c", "XTIx80w2Mjk"]
NAMES = {"I6xuJu7gLe0": "France Villarta", "zKwgR9IBovs": "Auraeus Solito"}   # tiêu đề không theo mẫu "Tựa | Tên"
EXTRA_CUT = {"plNNkf90jUU": [(7 * 60 + 47, 7 * 60 + 57)]}     # nhiễu ~07:47–07:57 người nghe ghi trong audio_notes


def sec(x: str) -> float:
    h, m, s = (["0"] * 3 + x.strip().split(":"))[-3:]
    return int(h) * 3600 + int(m) * 60 + float(s)


def ranges(keep: str, tid: str) -> list[tuple[float, float]]:
    rs = [tuple(sec(p) for p in r.split("-")) for r in keep.split(";") if r.strip()]
    for a, b in EXTRA_CUT.get(tid, []):                 # tách đoạn giữ quanh chỗ nhiễu
        out = []
        for x, y in rs:
            if x < a < y:
                out += [(x, a), (b, y)]
            else:
                out.append((x, y))
        rs = out
    left, cut = MAX_MIN * 60, []
    for x, y in rs:                                      # tối đa MAX_MIN phút theo các đoạn giữ
        if left <= 0:
            break
        cut.append((x, min(y, x + left)))
        left -= cut[-1][1] - x
    return cut


def fmt(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ws = openpyxl.load_workbook(HERE / "philipine.xlsx").active
    hdr = [str(c.value).split(" (")[0].strip() for c in ws[1]]
    args = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        row = dict(zip(hdr, r))
        if row.get("giong_that") != "v":
            continue
        tid = row["id"]
        part = "dev_v3" if tid in DEV else "test_v3" if tid in TEST else "train_extra"
        name = NAMES.get(tid) or (row["title"].split("|")[1].strip() if row["title"].count("|") >= 2
                                  else row["title"].split(":")[-1].split(" at ")[0].strip())
        win = ";".join(f"{fmt(a)}-{fmt(b)}" for a, b in ranges(row["keep_segments"], tid))
        args.append(f"{tid}={part}={name}={win}")
        print(tid, part, name, win, flush=True)
    subprocess.run([PY, "-I", str(HERE / "add_channel_eval.py"), "--accent", "philippines",
                    "--source", "philipine.xlsx (người làm đề tài nghe và đánh dấu đoạn giữ)", "--videos", *args], check=True)


if __name__ == "__main__":
    main()
