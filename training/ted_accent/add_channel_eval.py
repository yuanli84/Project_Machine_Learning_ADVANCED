"""Đợt 23: đưa mọi video của một kênh YouTube vào dev v3 / test v3 (người làm đề tài đã kiểm phụ đề của kênh).

  python -I training/ted_accent/add_channel_eval.py --channel https://www.youtube.com/@HaVN-life --accent vietnam

- Video có phụ đề EN do chủ kênh tải lên: dùng phụ đề đó (label_source = human_upload).
- Video chỉ có phụ đề tự động: dùng phụ đề tự động en-orig (json3, có dấu câu và mốc từng từ), label_source = auto_verified.
  NGOẠI LỆ có chủ ý với quy tắc "dev/test chỉ dùng phụ đề người làm": người làm đề tài đã nghe và xác nhận phụ đề tự động của kênh
  này đúng. Bài ghi eval_only = True: không bao giờ vào train (make_split bỏ qua), và nguồn nhãn ghi rõ để báo cáo tách riêng được.
- Một kênh = một người nói, nên mỗi video chỉ vào MỘT tập; chia xen kẽ theo ngày đăng (dev, test, dev, ...).
Ghi index.json, split.json (dev_v3, test_v3) và sheet "da_dua_vao_dev_test" trong review_eval_v3.xlsx.
"""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import openpyxl
import yt_dlp

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_dataset as bd  # noqa: E402
from layout import home, organize  # noqa: E402

HERE = Path(__file__).resolve().parent
DS = bd.OUT
SHEET = HERE / "review_eval_v3.xlsx"
MAX_WORDS, MAX_GAP, MAX_DUR = 40, 1.5, 20.0
MAX_SENT_S = 15.0       # phụ đề chủ kênh tải lên hay không có dấu câu: ngắt câu ở ranh giới dòng khi dài quá 15 s


def auto_sentences(p: Path) -> list[dict]:
    """Câu từ phụ đề tự động json3: gom từ tới dấu chấm câu, ngắt thêm khi im lặng > MAX_GAP s hoặc câu quá dài.
    Mốc kết thúc của một từ = lúc từ kế tiếp bắt đầu (từ cuối của một dòng phụ đề: hết dòng), tối đa thêm 1 s."""
    words = []
    for ev in json.loads(p.read_text(encoding="utf-8")).get("events", []):
        t0, segs = ev.get("tStartMs", 0) / 1000, ev.get("segs") or []
        ev_end = t0 + ev.get("dDurationMs", 0) / 1000
        for sg in segs:
            w = html.unescape(sg.get("utf8") or "").replace("\xa0", " ").strip()
            if w:
                words.append([t0 + sg.get("tOffsetMs", 0) / 1000, None, w, ev_end])
    for i, w in enumerate(words):
        nxt = words[i + 1][0] if i + 1 < len(words) else w[3]
        w[1] = min(nxt, w[0] + 1.0, w[3]) if nxt > w[0] else w[0] + 0.3
    out, buf = [], []

    def flush():
        if buf:
            text = re.sub(r"\[[^\]]*\]|\([^)]*\)|♪|♫", " ", " ".join(x[2] for x in buf))
            text = re.sub(r"\s+", " ", text).strip()
            s, e = buf[0][0], buf[-1][1]
            if text:
                out.append({"start": round(s, 2), "end": round(e, 2), "en": text, "vi": "",
                            "wps": round(len(text.split()) / max(0.1, e - s), 2)})
            buf.clear()
    for w in words:
        if buf and (w[0] - buf[-1][1] > MAX_GAP or w[1] - buf[0][0] > MAX_DUR):
            flush()
        buf.append(w)
        if re.search(r"[.?!…][\"')\]]*$", w[2]) or len(buf) >= MAX_WORDS:
            flush()
    flush()
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="", help="mọi video của kênh, chia xen kẽ dev_v3 / test_v3")
    ap.add_argument("--videos", nargs="*", default=[],
                    help="từng video: ID=TẬP=NGƯỜI_NÓI[=ĐẦU-CUỐI], TẬP là dev_v3, test_v3 hoặc train_extra; ĐẦU-CUỐI (giây hoặc m:ss) chỉ lấy "
                         "đoạn đó của video (vd. bỏ phần giới thiệu, giới hạn 40 phút)")
    ap.add_argument("--accent", required=True)
    ap.add_argument("--source", default="người làm đề tài chọn và kiểm phụ đề")
    a = ap.parse_args()
    index_p, split_p = DS / "index.json", DS / "split.json"
    index = {t["id"]: t for t in json.loads(index_p.read_text(encoding="utf-8"))}
    sets = bd.load_sets()
    plan = []                                       # (info, tập, người nói, khoảng thời gian hoặc None)

    def sec(x: str) -> float:
        p_ = [float(v) for v in x.split(":")]
        return sum(v * 60 ** k for k, v in enumerate(reversed(p_)))
    if a.channel:
        with yt_dlp.YoutubeDL({**bd.YDL, "extract_flat": "in_playlist"}) as y:
            flat = [e for e in (y.extract_info(a.channel.rstrip("/") + "/videos", download=False) or {}).get("entries") or [] if e]
        infos = sorted((i for i in (bd.full_info(e["id"]) for e in flat) if i), key=lambda i: i.get("upload_date") or "")
        plan += [(i, "dev_v3" if k % 2 == 0 else "test_v3", i.get("channel") or i.get("uploader"), None) for k, i in enumerate(infos)]
    for v in a.videos:
        vid_, part, who, win = (v.split("=") + ["", "", ""])[:4]
        assert part in ("dev_v3", "test_v3", "train_extra"), v
        info = bd.full_info(vid_)
        if info:
            # nhiều đoạn giữ: "0:00-1:52;2:49-14:56" (bỏ đoạn giữa như trích phim, tiếng Tagalog...)
            plan.append((info, part, who or info.get("channel") or info.get("uploader"),
                         [tuple(sec(x) for x in r.split("-")) for r in win.split(";")] if win else None))
    rows = []
    for info, part, who, win in plan:
        en, _ = bd.subs_keys(info)
        if en:     # phụ đề "en" chủ kênh tải lên đôi khi chỉ dịch vài câu (vd. đoạn phim tiếng Tagalog), không phải lời cả bài
            tmp = Path(tempfile.mkdtemp())
            bd.download_subs(info, tmp)
            cov = sum(b - a for a, b, _ in bd.cues(tmp / "en.vtt"))
            span_ = (win[-1][1] - win[0][0]) if win else (info.get("duration") or 1)
            shutil.rmtree(tmp, ignore_errors=True)
            if cov < 0.3 * span_:
                print(f"{info['id']}: phụ đề chủ kênh chỉ phủ {100 * cov / span_:.0f}% thời lượng, dùng phụ đề tự động", flush=True)
                en = None
        src = "human_upload" if en else "auto_verified"
        rec = {"id": info["id"], "accent": a.accent, "review": "dung", "keep": True, "label_source": src}
        folder = home(rec, pseudo=False)
        folder.mkdir(parents=True, exist_ok=True)
        if en:
            bd.download_subs(info, folder)
            segs = bd.sentences(bd.cues(folder / "en.vtt"), [], max_dur=MAX_SENT_S)
        else:
            if not (folder / "auto_en.json3").exists():
                subprocess.run([bd.PY, "-m", "yt_dlp", *bd.JS, "-q", "--no-warnings", "--skip-download", "--write-auto-subs",
                                "--sub-langs", "en-orig", "--sub-format", "json3", "-o", str(folder / "auto"),
                                info["webpage_url"]], check=True)
                if not (folder / "auto.en-orig.json3").exists():   # vd. video YouTube nhận là tiếng Hindi: "en" chỉ là bản dịch máy
                    print(f"{info['id']}: BỎ, không có phụ đề tự động gốc tiếng Anh (en-orig)", flush=True)
                    shutil.rmtree(folder, ignore_errors=True)
                    continue
                (folder / "auto.en-orig.json3").replace(folder / "auto_en.json3")
            segs = auto_sentences(folder / "auto_en.json3")
        if win:                                    # tải cả bài rồi tự cắt đúng mẫu (cắt khi tải bằng ffmpeg lệch vài giây)
            w0, w1 = win[0][0], win[-1][1]         # âm thanh giữ từ đầu đoạn đầu tới cuối đoạn cuối; câu chỉ lấy trong các đoạn giữ
            if not (folder / "audio.wav").exists():
                bd.download_audio(info, folder, "audio_full")
                with wave.open(str(folder / "audio_full.wav")) as w:
                    sr_, ch_, sw_ = w.getframerate(), w.getnchannels(), w.getsampwidth()
                    w.setpos(int(w0 * sr_))
                    frames = w.readframes(int((w1 - w0) * sr_))
                with wave.open(str(folder / "audio.wav"), "wb") as w:
                    w.setnchannels(ch_)
                    w.setsampwidth(sw_)
                    w.setframerate(sr_)
                    w.writeframes(frames)
                (folder / "audio_full.wav").unlink()
            segs = [{**s_, "start": round(s_["start"] - w0, 2), "end": round(s_["end"] - w0, 2)}
                    for s_ in segs if any(a_ <= s_["start"] and s_["end"] <= b_ for a_, b_ in win)]
        else:
            bd.download_audio(info, folder)
        with open(folder / "segments.jsonl", "w", encoding="utf-8") as f:
            for s in segs:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
        keyed = [bd.norm(s["en"]) for s in segs if len(bd.norm(s["en"]).split()) >= 6]
        overlap = {kk: round(sum(n in v for n in keyed) / max(1, len(keyed)), 3) for kk, v in sets.items()}
        speech = sum(s["end"] - s["start"] for s in segs)
        rec.update({"speaker": who, "source": f"{a.channel or 'chọn tay'} ({a.source})",
                    "title": info.get("title"), "channel": info.get("channel"), "url": info["webpage_url"],
                    "duration_s": info.get("duration"), "sentences": len(segs), "speech_min": round(speech / 60, 1),
                    "wps": round(sum(len(s["en"].split()) for s in segs) / max(1, speech), 2), "overlap": overlap,
                    "eval_leak": overlap["iwslt_test"] > 0.2 or overlap["phost_eval"] > 0.2,
                    "seen_by_marian": overlap["iwslt_train"] > 0.2, "has_vi": False, "batch": 4,
                    "eval_only": part != "train_extra", "eval_part": part, "accent_guess": a.accent,
                    "window_s": [list(r) for r in win] if win else None})
        index[info["id"]] = rec
        index_p.write_text(json.dumps(list(index.values()), ensure_ascii=False, indent=1), encoding="utf-8")
        rows.append([info["id"], part, a.accent, info.get("title"), info["webpage_url"], rec["speech_min"], len(segs),
                     src, info.get("upload_date"), rec["speaker"]])
        print(f"{info['id']}: {part}, {src}, {len(segs)} câu, {rec['speech_min']} phút lời nói", flush=True)
    sp = json.loads(split_p.read_text(encoding="utf-8"))
    for part in ("dev_v3", "test_v3", "train_extra"):
        cur = sp["split"].setdefault(part, [])
        cur += [r[0] for r in rows if r[1] == part and r[0] not in cur]
    split_p.write_text(json.dumps(sp, ensure_ascii=False, indent=1), encoding="utf-8")
    print("xếp thư mục:", organize(), "bài", flush=True)
    wb = openpyxl.load_workbook(SHEET) if SHEET.exists() else openpyxl.Workbook()
    name = "da_dua_vao_dev_test"
    ws = wb[name] if name in wb.sheetnames else wb.create_sheet(name)
    if not ws.cell(1, 1).value:                  # ghi tiêu đề vào đúng dòng 1 (append trên sheet mới có thể để trống dòng 1)
        for j, h in enumerate(["id", "tap", "giong", "tieu_de", "url", "phut_loi_noi", "so_cau", "nguon_nhan", "ngay_dang",
                               "nguoi_noi"], 1):
            ws.cell(1, j, h)
    have = {c.value for c in ws["A"]}
    for r in rows:
        if r[0] not in have:
            ws.append(r)
    wb.save(SHEET)
    print({k: len(sp["split"].get(k, [])) for k in ("dev_v3", "test_v3", "train_extra")}, "| ghi", SHEET, flush=True)


if __name__ == "__main__":
    main()
