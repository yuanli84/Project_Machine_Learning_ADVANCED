"""Dựng bộ dữ liệu TED theo giọng (accent): âm thanh + câu EN + bản dịch VI do người làm, kèm mốc thời gian.

  python -I training/ted_accent/build_dataset.py              # mọi bài trong talks.json
  python -I training/ted_accent/build_dataset.py --only india # một nhóm giọng

Mỗi bài ra dataset/ted_accent/accent_<giọng>/phu_de_nguoi/<video_id>/ (bố cục ở layout.py): audio.wav (16 kHz mono), en.vtt, vi.vtt,
segments.jsonl
(mỗi dòng: start, end, en, vi, wps). Tổng hợp ở dataset/ted_accent/index.json.

Chỉ nhận video có phụ đề EN và VI do người làm (không dùng phụ đề tự động: đó là đầu ra của model khác).
Kiểm tra trùng: tỉ lệ câu của bài (>= 6 từ) trùng với IWSLT train (Marian E7 đã học), IWSLT tst2012/2013 và PhoST dev/test
(tập đánh giá). Bài trùng tập đánh giá không được dùng để train; bài Marian đã học không được dùng làm test cho Marian.
"""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

import yt_dlp

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = ROOT / "dataset" / "ted_accent"
DATA = ROOT / "dataset"
PY = sys.executable
# YouTube trả 403 cho một số video nếu yt-dlp không có trình chạy JavaScript; Node.js có sẵn trên máy.
JS = ["--js-runtimes", "node"] if shutil.which("node") else []
EN_KEYS = ("en", "en-US", "en-GB")
MAX_WORDS = 40
sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout import home, organize, talk_dir  # noqa: E402


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s.lower().replace("&apos;", "'").replace("'", ""))).strip()


def load_sets() -> dict[str, set[str]]:
    def lines(paths):
        out = set()
        for p in paths:
            for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                n = norm(re.sub(r"<[^>]+>", " ", ln))
                if len(n.split()) >= 6:
                    out.add(n)
        return out
    iw = DATA / "iwslt15-en-vi"
    phost = DATA / "PhoST" / "text_data"
    return {
        "iwslt_train": lines([iw / "clean" / "train.en"]),
        "iwslt_test": lines([iw / "raw" / "tst2012.en", iw / "raw" / "tst2013.en"]),
        "phost_eval": lines(list((phost / "dev").glob("*/*.en")) + list((phost / "test").glob("*/*.en"))),
    }


def subs_keys(info: dict) -> tuple[str | None, str | None]:
    subs = info.get("subtitles") or {}
    en = next((k for k in EN_KEYS if k in subs), None) or next((k for k in subs if k.startswith("en") and "orig" not in k), None)
    return en, ("vi" if "vi" in subs else None)


YDL = {"quiet": True, "no_warnings": True, "skip_download": True, "ignoreerrors": True}


def usable(info: dict | None, ted_only: bool = True, need_vi: bool = True) -> bool:
    """Âm thanh tiếng Anh, dài 3–30 phút (40 phút với nguồn ngoài TED), có phụ đề EN do người làm; VI chỉ bắt buộc khi need_vi.
    ted_only: chỉ kênh TED chính hoặc TEDx Talks. Không bao giờ lấy TED-Ed (hoạt hình do người Mỹ đọc)."""
    if not info or "TED-Ed" in (info.get("channel") or ""):
        return False
    if ted_only and info.get("channel") not in ("TED", "TEDx Talks"):
        return False
    lang = info.get("language")
    if lang and not lang.startswith("en"):      # TEDx địa phương hay nói tiếng bản xứ, phụ đề EN khi đó chỉ là bản dịch
        return False
    en, vi = subs_keys(info)
    return 180 <= (info.get("duration") or 0) <= (1800 if ted_only else 2400) and bool(en) and (bool(vi) or not need_vi)


def search(query: str, n: int) -> list[dict]:
    with yt_dlp.YoutubeDL(YDL) as ydl:
        res = ydl.extract_info(f"ytsearch{n}:{query}", download=False) or {}
    return [i for i in res.get("entries") or [] if i]


def search_flat(query: str, n: int) -> list[dict]:
    """Chỉ lấy danh sách kết quả (id, tiêu đề, kênh, độ dài), nhanh gấp khoảng 7 lần tải thông tin đầy đủ."""
    with yt_dlp.YoutubeDL({**YDL, "extract_flat": "in_playlist"}) as ydl:
        res = ydl.extract_info(f"ytsearch{n}:{query}", download=False) or {}
    return [i for i in res.get("entries") or [] if i]


def quick_ok(f: dict, ted_only: bool) -> bool:
    dur = f.get("duration")
    if dur and not 180 <= dur <= (1800 if ted_only else 2400):
        return False
    ch = f.get("channel") or f.get("uploader") or ""
    if "TED-Ed" in ch:
        return False
    return not (ted_only and ch and ch not in ("TED", "TEDx Talks"))


def full_info(vid: str) -> dict | None:
    with yt_dlp.YoutubeDL(YDL) as ydl:
        return ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)


def find(entry: dict, taken: set[str]) -> dict | None:
    if "url" in entry:
        with yt_dlp.YoutubeDL(YDL) as ydl:
            info = ydl.extract_info(entry["url"], download=False)
        return info if usable(info) else None
    return next((i for i in search(entry["query"], entry.get("search", 5)) if i["id"] not in taken and usable(i)), None)


def download_audio(info: dict, folder: Path, name: str = "audio", section: tuple[float, float] | None = None) -> None:
    """Tải âm thanh 16 kHz mono; section=(đầu, cuối) giây: chỉ tải đoạn đó (dùng để kiểm tra tiếng Anh trước khi tải cả bài)."""
    folder.mkdir(parents=True, exist_ok=True)
    extra = ["--download-sections", f"*{section[0]:.0f}-{section[1]:.0f}"] if section else []
    for attempt in range(3):                     # YouTube thỉnh thoảng trả 403 ngẫu nhiên; thử lại sau ít giây
        if (folder / f"{name}.wav").exists():
            break
        r = subprocess.run([PY, "-m", "yt_dlp", *JS, "-q", "--no-warnings", "-f", "bestaudio[format_note*=original]/bestaudio", "-x", "--audio-format", "wav",
                            *extra, "--postprocessor-args", "ffmpeg:-ar 16000 -ac 1", "-o", str(folder / f"{name}.%(ext)s"),
                            info["webpage_url"]])
        if r.returncode and attempt == 2:
            raise subprocess.CalledProcessError(r.returncode, "yt_dlp")
        if r.returncode:
            time.sleep(15)


def download(info: dict, folder: Path) -> None:
    download_subs(info, folder)
    download_audio(info, folder)


def download_subs(info: dict, folder: Path) -> None:
    en, vi = subs_keys(info)
    folder.mkdir(parents=True, exist_ok=True)
    for key, name in ((en, "en"), (vi, "vi")):
        if key and not (folder / f"{name}.vtt").exists():
            subprocess.run([PY, "-m", "yt_dlp", "-q", "--no-warnings", "--skip-download", "--write-subs", "--sub-langs", key,
                            "--sub-format", "vtt", "--convert-subs", "vtt", "-o", str(folder / "sub"), info["webpage_url"]], check=True)
            (folder / f"sub.{key}.vtt").replace(folder / f"{name}.vtt")


def ts(s: str) -> float:
    h, m, sec = ("0:" + s if s.count(":") == 1 else s).split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def cues(p: Path) -> list[tuple[float, float, str]]:
    out, cur = [], None
    for line in p.read_text(encoding="utf-8").splitlines() + [""]:
        if "-->" in line:
            a, b = line.split("-->")
            cur = [ts(a.strip()), ts(b.strip().split()[0]), []]
        elif cur is not None:
            if line.strip():
                cur[2].append(line.strip())
            else:
                text = re.sub(r"<[^>]+>", "", " ".join(cur[2]))
                text = html.unescape(text).replace("\xa0", " ")     # phụ đề chủ kênh tải lên hay có &nbsp; (đợt 23 mới phát hiện)
                text = re.sub(r"\([^)]*\)|\[[^\]]*\]|♫|♪", " ", text)
                text = re.sub(r"\s+", " ", text).strip(" -")
                if text:
                    out.append((cur[0], cur[1], text))
                cur = None
    return out


def sentences(en: list, vi: list, max_dur: float | None = None) -> list[dict]:
    """Gom các dòng phụ đề thành câu: tới dấu chấm câu, hoặc MAX_WORDS từ. max_dur (giây): ngắt thêm ở ranh giới dòng phụ đề khi câu
    sắp dài quá max_dur (phụ đề không có dấu câu tạo câu 20–50 s, quá cửa sổ 30 s của Whisper). Mặc định tắt để không đổi bài cũ."""
    out, buf = [], []
    for c in en:
        if max_dur and buf and c[1] - buf[0][0] > max_dur:
            s, e = buf[0][0], buf[-1][1]
            v = " ".join(t for a, b, t in vi if s <= (a + b) / 2 <= e)
            text = " ".join(x[2] for x in buf)
            out.append({"start": round(s, 2), "end": round(e, 2), "en": text, "vi": v,
                        "wps": round(len(text.split()) / max(0.1, e - s), 2)})
            buf = []
        buf.append(c)
        words = sum(len(x[2].split()) for x in buf)
        if re.search(r"[.?!…][\"')\]]*$", c[2]) or words >= MAX_WORDS:
            s, e = buf[0][0], buf[-1][1]
            v = " ".join(t for a, b, t in vi if s <= (a + b) / 2 <= e)
            text = " ".join(x[2] for x in buf)
            if v or not vi:                      # không có phụ đề VI: vẫn giữ câu (dùng cho nhận dạng), vi = ""
                out.append({"start": round(s, 2), "end": round(e, 2), "en": text, "vi": v,
                            "wps": round(len(text.split()) / max(0.1, e - s), 2)})
            buf = []
    return out


_CHECKER = None


CHECK_S = 90


def check_window(segs: list[dict]) -> tuple[float, float]:
    t0 = segs[len(segs) // 3]["start"] if segs else 0.0
    return t0, t0 + CHECK_S


def english_check(folder: Path, segs: list[dict], wav: str = "audio.wav", offset: float = 0.0) -> float:
    """WER trung vị giữa lời Whisper base.en nghe được và phụ đề EN trên tối đa 8 câu. Cao (> 0,6) nghĩa là âm thanh không phải
    tiếng Anh (phụ đề EN chỉ là bản dịch) hoặc phụ đề lệch thời gian. wav/offset: kiểm tra trên đoạn ngắn đã tải riêng."""
    global _CHECKER
    import jiwer
    import numpy as np
    from faster_whisper import WhisperModel
    if _CHECKER is None:
        _CHECKER = WhisperModel("base.en", device="cpu", compute_type="int8", cpu_threads=4,
                                download_root=str(ROOT / "pipeline_a" / "models" / "whisper"))
    with wave.open(str(folder / wav)) as w:
        sr = w.getframerate()
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    span = len(audio) / sr
    if wav != "audio.wav":
        # Đoạn tải riêng có thể lệch vài giây (ffmpeg cắt ở khung gần nhất): nghe cả đoạn một lần, so với toàn bộ phụ đề trong khoảng
        # đó; lệch vài giây chỉ ảnh hưởng vài từ ở hai đầu, thay vì làm lệch mọi câu.
        ref = " ".join(s["en"] for s in segs if offset + 3 <= (s["start"] + s["end"]) / 2 <= offset + span - 3)
        if len(norm(ref).split()) < 15:
            return 1.0
        out, _ = _CHECKER.transcribe(audio, beam_size=1, language="en", temperature=0.0, condition_on_previous_text=False)
        return jiwer.wer(norm(ref), norm(" ".join(x.text for x in out)) or "trong")
    mid = [s for s in segs if offset <= s["start"] and s["end"] <= offset + span and len(norm(s["en"]).split()) >= 5][:8]
    if not mid:
        return 1.0
    wers = []
    for s in mid:
        segs_out, _ = _CHECKER.transcribe(audio[int((s["start"] - offset) * sr): int((s["end"] - offset) * sr)], beam_size=1,
                                          language="en", temperature=0.0, condition_on_previous_text=False)
        wers.append(jiwer.wer(norm(s["en"]), norm(" ".join(x.text for x in segs_out)) or "trong"))
    return sorted(wers)[len(wers) // 2]


MAX_CHECK_WER = 0.6


def process(info: dict, accent: str, speaker: str, source: str, index: dict, sets: dict, batch: int = 1,
            rejected: dict | None = None) -> dict | None:
    folder = talk_dir(info["id"])               # bài đã có (chạy lại) ở đâu thì dùng đó; bài mới vào đúng thư mục theo giọng
    if not folder.exists():
        folder = home({"id": info["id"], "accent": accent, "review": "pending" if batch > 1 else None}, pseudo=False)
    vi_path = folder / "vi.vtt"
    try:
        download_subs(info, folder)
        segs = sentences(cues(folder / "en.vtt"), cues(vi_path) if vi_path.exists() else [])
        if batch > 1:                            # kiểm tra tiếng Anh trên 90 s trước, chỉ tải cả bài khi qua
            win = check_window(segs)
            download_audio(info, folder, "check", win)
            chk = english_check(folder, segs, "check.wav", win[0])
            (folder / "check.wav").unlink(missing_ok=True)
        if batch == 1 or chk <= MAX_CHECK_WER:
            download_audio(info, folder)
    except subprocess.CalledProcessError as e:
        print(f"[{accent}] {info.get('title')}: LỖI tải ({e})", flush=True)
        shutil.rmtree(folder, ignore_errors=True)
        return None
    if batch > 1:
        if chk > MAX_CHECK_WER:
            print(f"[{accent}] {info.get('title')}: LOẠI (WER kiểm tra {chk:.2f} > {MAX_CHECK_WER}: không phải tiếng Anh "
                  f"hoặc phụ đề lệch)", flush=True)
            shutil.rmtree(folder, ignore_errors=True)
            if rejected is not None:
                rejected[info["id"]] = {"accent": accent, "title": info.get("title"), "check_wer": round(chk, 2)}
                (OUT / "rejected.json").write_text(json.dumps(rejected, ensure_ascii=False, indent=1), encoding="utf-8")
            return None
    with open(folder / "segments.jsonl", "w", encoding="utf-8") as f:
        for s in segs:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    keyed = [norm(s["en"]) for s in segs if len(norm(s["en"]).split()) >= 6]
    overlap = {k: round(sum(n in v for n in keyed) / max(1, len(keyed)), 3) for k, v in sets.items()}
    speech = sum(s["end"] - s["start"] for s in segs)
    rec = {"id": info["id"], "accent": accent, "speaker": speaker, "source": source,
           "title": info.get("title"), "channel": info.get("channel"), "url": info["webpage_url"],
           "duration_s": info.get("duration"), "sentences": len(segs), "speech_min": round(speech / 60, 1),
           "wps": round(sum(len(s["en"].split()) for s in segs) / max(1, speech), 2), "overlap": overlap,
           "eval_leak": overlap["iwslt_test"] > 0.2 or overlap["phost_eval"] > 0.2,
           "seen_by_marian": overlap["iwslt_train"] > 0.2, "has_vi": vi_path.exists(), "batch": batch}
    if batch > 1:                                # bài mới: chưa dùng cho tới khi người nghe xác nhận giọng
        rec.update({"review": "pending", "keep": False, "check_wer": round(chk, 3)})
    index[info["id"]] = rec
    (OUT / "index.json").write_text(json.dumps(list(index.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{accent}] {rec['title']}: {rec['sentences']} câu, {rec['speech_min']} phút, {rec['wps']} từ/giây, trùng {overlap}",
          flush=True)
    return rec


def fill_videos(a) -> None:
    """Đợt 2: mỗi giọng tới `target` video (tính cả bài đã xác nhận đúng giọng). Tìm trên TED/TEDx trước (`ted`), hết mới tìm nguồn
    khác (`other`). Chỉ bắt buộc phụ đề EN do người làm. Bài mới qua kiểm tra tiếng Anh rồi chờ người nghe xác nhận."""
    index_p, rej_p = OUT / "index.json", OUT / "rejected.json"
    index = {t["id"]: t for t in json.loads(index_p.read_text(encoding="utf-8"))}
    rejected = json.loads(rej_p.read_text(encoding="utf-8")) if rej_p.exists() else {}
    sets = load_sets()
    plan = json.loads((HERE / "accents_v2.json").read_text(encoding="utf-8"))
    for accent, p in plan.items():
        if a.only and accent != a.only:
            continue
        have = lambda: sum(1 for t in index.values() if t["accent"] == accent and (t.get("keep", True) or t.get("review") == "pending"))
        for ted_only, queries in ((True, p.get("ted", [])), (False, p.get("other", []))):
            for q in queries:
                if have() >= p["target"]:
                    break
                try:
                    flat = search_flat(q, a.per_query)
                except Exception as e:           # mất mạng, YouTube chặn: bỏ qua từ khoá này
                    print(f"[{accent}] tìm '{q}': LỖI {type(e).__name__}", flush=True)
                    continue
                # lọc nhanh bằng thông tin có sẵn trong danh sách kết quả, rồi mới tải thông tin đầy đủ (~1,4 s mỗi video)
                cand = [f for f in flat if f.get("id") and f["id"] not in index and f["id"] not in rejected
                        and quick_ok(f, ted_only)]
                n_ok = 0
                for f in cand:
                    if have() >= p["target"]:
                        break
                    info = full_info(f["id"])
                    if not usable(info, ted_only=ted_only, need_vi=False):
                        continue
                    n_ok += 1
                    process(info, accent, info.get("uploader", ""), f"{'TED' if ted_only else 'khác'}: {q}", index, sets,
                            batch=2, rejected=rejected)
                print(f"[{accent}] từ khoá '{q}': {len(flat)} kết quả, {len(cand)} qua lọc nhanh, {n_ok} có phụ đề EN người làm",
                      flush=True)
        print(f"[{accent}] có {have()} / {p['target']} video", flush=True)
    print("XONG", flush=True)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="chỉ một nhóm giọng")
    ap.add_argument("--fill", type=float, default=0, help="lấp đầy mỗi giọng tới N phút lời nói bằng accents.json")
    ap.add_argument("--per-query", type=int, default=20, help="số kết quả tìm kiếm xét cho mỗi từ khoá")
    ap.add_argument("--fill-videos", action="store_true",
                    help="đợt 2: lấp đầy theo SỐ VIDEO mỗi giọng (accents_v2.json), TED trước rồi nguồn khác, bài mới chờ xác nhận")
    a = ap.parse_args()
    if a.fill_videos:
        fill_videos(a)
        return
    index_p = OUT / "index.json"
    index = {t["id"]: t for t in json.loads(index_p.read_text(encoding="utf-8"))} if index_p.exists() else {}
    sets = load_sets()
    print("đã nạp câu để kiểm tra trùng:", {k: len(v) for k, v in sets.items()}, flush=True)

    if not a.fill:
        for entry in json.loads((HERE / "talks.json").read_text(encoding="utf-8")):
            if a.only and entry["accent"] != a.only:
                continue
            label = entry.get("speaker") or entry.get("query")
            info = find(entry, set(index) - {t["id"] for t in index.values() if t.get("speaker") == label})
            if info is None:
                print(f"[{entry['accent']}] {label}: không tìm thấy video TED có phụ đề EN + VI người làm", flush=True)
                continue
            process(info, entry["accent"], entry.get("speaker") or info.get("uploader", ""), "chọn tay", index, sets)
    else:
        for accent, queries in json.loads((HERE / "accents.json").read_text(encoding="utf-8")).items():
            if a.only and accent != a.only:
                continue
            have = lambda: sum(t["speech_min"] for t in index.values() if t["accent"] == accent)
            for q in queries:
                if have() >= a.fill:
                    break
                for info in search(q, a.per_query):
                    if have() >= a.fill:
                        break
                    if info["id"] not in index and usable(info):
                        process(info, accent, info.get("uploader", ""), f"tìm: {q}", index, sets)
            print(f"[{accent}] có {have():.1f} / {a.fill:.0f} phút", flush=True)
    print("XONG", flush=True)


if __name__ == "__main__":
    main()
