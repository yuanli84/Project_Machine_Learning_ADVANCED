"""Dựng bộ dữ liệu TED theo giọng (accent): âm thanh + câu EN + bản dịch VI do người làm, kèm mốc thời gian.

  python -I training/ted_accent/build_dataset.py              # mọi bài trong talks.json
  python -I training/ted_accent/build_dataset.py --only india # một nhóm giọng

Mỗi bài ra dataset/ted_accent/<video_id>/: audio.wav (16 kHz mono), en.vtt, vi.vtt, segments.jsonl
(mỗi dòng: start, end, en, vi, wps). Tổng hợp ở dataset/ted_accent/index.json.

Chỉ nhận video có phụ đề EN và VI do người làm (không dùng phụ đề tự động: đó là đầu ra của model khác).
Kiểm tra trùng: tỉ lệ câu của bài (>= 6 từ) trùng với IWSLT train (Marian E7 đã học), IWSLT tst2012/2013 và PhoST dev/test
(tập đánh giá). Bài trùng tập đánh giá không được dùng để train; bài Marian đã học không được dùng làm test cho Marian.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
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


def usable(info: dict | None) -> bool:
    """Kênh TED chính hoặc TEDx Talks (không lấy TED-Ed: hoạt hình do người Mỹ đọc), âm thanh tiếng Anh,
    dài 3–30 phút, có phụ đề EN và VI do người làm."""
    if not info or info.get("channel") not in ("TED", "TEDx Talks"):
        return False
    lang = info.get("language")
    if lang and not lang.startswith("en"):      # TEDx địa phương hay nói tiếng bản xứ, phụ đề EN khi đó chỉ là bản dịch
        return False
    return 180 <= (info.get("duration") or 0) <= 1800 and all(subs_keys(info))


def search(query: str, n: int) -> list[dict]:
    with yt_dlp.YoutubeDL(YDL) as ydl:
        res = ydl.extract_info(f"ytsearch{n}:{query}", download=False) or {}
    return [i for i in res.get("entries") or [] if i]


def find(entry: dict, taken: set[str]) -> dict | None:
    if "url" in entry:
        with yt_dlp.YoutubeDL(YDL) as ydl:
            info = ydl.extract_info(entry["url"], download=False)
        return info if usable(info) else None
    return next((i for i in search(entry["query"], entry.get("search", 5)) if i["id"] not in taken and usable(i)), None)


def download(info: dict, folder: Path) -> None:
    en, _ = subs_keys(info)
    folder.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):                     # YouTube thỉnh thoảng trả 403 ngẫu nhiên; thử lại sau ít giây
        if (folder / "audio.wav").exists():
            break
        r = subprocess.run([PY, "-m", "yt_dlp", *JS, "-q", "--no-warnings", "-f", "bestaudio", "-x", "--audio-format", "wav",
                            "--postprocessor-args", "ffmpeg:-ar 16000 -ac 1", "-o", str(folder / "audio.%(ext)s"),
                            info["webpage_url"]])
        if r.returncode and attempt == 2:
            raise subprocess.CalledProcessError(r.returncode, "yt_dlp")
        if r.returncode:
            time.sleep(15)
    for key, name in ((en, "en"), ("vi", "vi")):
        if not (folder / f"{name}.vtt").exists():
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
                text = re.sub(r"\([^)]*\)|\[[^\]]*\]|♫|♪", " ", text)
                text = re.sub(r"\s+", " ", text).strip(" -")
                if text:
                    out.append((cur[0], cur[1], text))
                cur = None
    return out


def sentences(en: list, vi: list) -> list[dict]:
    out, buf = [], []
    for c in en:
        buf.append(c)
        words = sum(len(x[2].split()) for x in buf)
        if re.search(r"[.?!…][\"')\]]*$", c[2]) or words >= MAX_WORDS:
            s, e = buf[0][0], buf[-1][1]
            v = " ".join(t for a, b, t in vi if s <= (a + b) / 2 <= e)
            text = " ".join(x[2] for x in buf)
            if v:
                out.append({"start": round(s, 2), "end": round(e, 2), "en": text, "vi": v,
                            "wps": round(len(text.split()) / max(0.1, e - s), 2)})
            buf = []
    return out


def process(info: dict, accent: str, speaker: str, source: str, index: dict, sets: dict) -> dict | None:
    folder = OUT / info["id"]
    try:
        download(info, folder)
    except subprocess.CalledProcessError as e:
        print(f"[{accent}] {info.get('title')}: LỖI tải ({e})", flush=True)
        return None
    segs = sentences(cues(folder / "en.vtt"), cues(folder / "vi.vtt"))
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
           "seen_by_marian": overlap["iwslt_train"] > 0.2}
    index[info["id"]] = rec
    (OUT / "index.json").write_text(json.dumps(list(index.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{accent}] {rec['title']}: {rec['sentences']} câu, {rec['speech_min']} phút, {rec['wps']} từ/giây, trùng {overlap}",
          flush=True)
    return rec


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="chỉ một nhóm giọng")
    ap.add_argument("--fill", type=float, default=0, help="lấp đầy mỗi giọng tới N phút lời nói bằng accents.json")
    ap.add_argument("--per-query", type=int, default=20, help="số kết quả tìm kiếm xét cho mỗi từ khoá")
    a = ap.parse_args()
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
