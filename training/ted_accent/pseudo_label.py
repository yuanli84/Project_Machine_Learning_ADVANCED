"""Đợt 3 (tự gán nhãn), bước 3–5. Chạy bằng môi trường train (GPU):

  python pseudo_label.py                 # gán nhãn mọi bài trong dataset/ted_accent_whisper_label/index.json chưa có segments.jsonl
  python pseudo_label.py --validate 6    # đo chất lượng nhãn trên 6 bài giọng Việt CÓ phụ đề người làm

3. Whisper large-v3 (fp16, GPU) chép lời cả bài, ra từng đoạn có mốc thời gian.
4. Đồng thuận: với mỗi đoạn, lấy các từ của phụ đề tự động YouTube (en-orig, json3, mốc từng từ) trong cùng khoảng thời gian (±0,3 s),
   tính WER giữa hai bên. Giữ đoạn có WER <= MAX_DISAGREE, dài 1–29 s, từ 3 từ trở lên. Hai hệ thống độc lập cùng nghe ra một lời thì
   nhãn đáng tin hơn hẳn.
5. --validate: chạy đúng bước 3–4 trên bài có phụ đề người làm, so nhãn máy với phụ đề người làm (đáp án) cho đoạn được GIỮ và đoạn bị BỎ:
   biết nhãn tự gán sai bao nhiêu, và bộ lọc đồng thuận có loại đúng nhãn sai không.
"""
import argparse
import html
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

import jiwer
import numpy as np
import torch
from transformers import pipeline

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout import home, organize, talk_dir  # noqa: E402
ROOT = HERE.parents[1]
DS = ROOT / "dataset" / "ted_accent"                # phụ đề người làm (dùng khi --validate)
DP = ROOT / "dataset" / "ted_accent_whisper_label"   # nhãn Whisper (thư mục riêng)
SR, MAX_DISAGREE, SLACK = 16000, 0.2, 0.3
PY310 = r"C:\Users\pc\AppData\Local\Programs\Python\Python310\python.exe"   # bản Python có yt-dlp (môi trường train không có)


def norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", s)).strip()


def auto_words(p: Path) -> list[tuple[float, str]]:
    out = []
    for ev in json.loads(p.read_text(encoding="utf-8")).get("events", []):
        t0 = ev.get("tStartMs", 0)
        for sg in ev.get("segs") or []:
            w = html.unescape(sg.get("utf8", "")).replace("\xa0", " ").strip()
            if w and w != "\n":
                out.append(((t0 + sg.get("tOffsetMs", 0)) / 1000, w))
    return out


def human_cues(p: Path) -> list[tuple[float, float, str]]:
    def ts(s):
        h, m, sec = ("0:" + s if s.count(":") == 1 else s).split(":")
        return int(h) * 3600 + int(m) * 60 + float(sec)
    out, cur = [], None
    for line in p.read_text(encoding="utf-8").splitlines() + [""]:
        if "-->" in line:
            a, b = line.split("-->")
            cur = [ts(a.strip()), ts(b.strip().split()[0]), []]
        elif cur is not None:
            if line.strip():
                cur[2].append(line.strip())
            else:
                out.append((cur[0], cur[1], html.unescape(re.sub(r"<[^>]+>", "", " ".join(cur[2]))).replace("\xa0", " ")))
                cur = None
    return out


def read_wav(p: Path) -> np.ndarray:
    with wave.open(str(p)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def label(asr, folder: Path) -> list[dict]:
    """Bước 3–4: các đoạn large-v3 kèm độ lệch với phụ đề tự động; chưa lọc."""
    audio = read_wav(folder / "audio.wav")
    res = asr({"raw": audio, "sampling_rate": SR}, return_timestamps=True, generate_kwargs={"language": "en", "task": "transcribe"})
    words = auto_words(folder / "auto_en.json3")
    segs = []
    for ch in res.get("chunks", []):
        s, e = ch["timestamp"]
        if s is None or e is None or not norm(ch["text"]):
            continue
        auto = " ".join(w for t, w in words if s - SLACK <= t <= e + SLACK)
        dis = jiwer.wer(norm(ch["text"]), norm(auto)) if norm(auto) else 1.0
        segs.append({"start": round(s, 2), "end": round(e, 2), "en": ch["text"].strip(), "vi": "", "agree_wer": round(dis, 3),
                     "wps": round(len(ch["text"].split()) / max(0.1, e - s), 2), "label_source": "pseudo"})
    return segs


def looped(text: str) -> bool:
    """Vòng lặp kiểu Whisper ("thank you for joining us today" x30): một cụm 2–5 từ xuất hiện từ 3 lần trở lên trong một đoạn.
    Kiểm chứng trên 12 bài: lọc đồng thuận đã loại 58/62 đoạn lặp; bộ lọc này loại nốt 4 đoạn còn sót."""
    w = norm(text).split()
    for n in (2, 3, 4, 5):
        grams = [" ".join(w[i:i + n]) for i in range(len(w) - n + 1)]
        if any(grams.count(g) >= 3 for g in set(grams)):
            return True
    return False


def keep(s: dict) -> bool:
    return (s["agree_wer"] <= MAX_DISAGREE and 1.0 <= s["end"] - s["start"] <= 29 and len(norm(s["en"]).split()) >= 3
            and not looped(s["en"]))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", type=int, default=0, help="đo chất lượng nhãn trên N bài giọng Việt có phụ đề người làm")
    a = ap.parse_args()
    asr = pipeline("automatic-speech-recognition", model="openai/whisper-large-v3", torch_dtype=torch.float16, device=0,
                   chunk_length_s=30, batch_size=2)   # batch 8 tràn 8 GB VRAM, phải mượn RAM hệ thống nên rất chậm
    if a.validate:
        idx = [t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))
               if t["accent"] == "vietnam" and (t.get("keep", True) or t.get("review") == "pending")][:a.validate]
        kept_pairs, drop_pairs, talk_pairs = [], [], []
        for t in idx:
            folder = talk_dir(t["id"])
            if not (folder / "auto_en.json3").exists():
                subprocess.run([PY310, "-m", "yt_dlp", "-q", "--no-warnings", "--skip-download", "--write-auto-subs",
                                "--sub-langs", "en-orig", "--sub-format", "json3", "-o", str(folder / "auto"), t["url"]], check=False)
                if (folder / "auto.en-orig.json3").exists():
                    (folder / "auto.en-orig.json3").replace(folder / "auto_en.json3")
            if not (folder / "auto_en.json3").exists():
                print(f"  {t['id']}: không có phụ đề tự động en-orig, bỏ qua", flush=True)
                continue
            cues = human_cues(folder / "en.vtt")
            cache = ROOT / "training" / "runs" / "pseudo_validate" / f"{t['id']}.json"
            cache.parent.mkdir(parents=True, exist_ok=True)
            segs = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else label(asr, folder)
            cache.write_text(json.dumps(segs, ensure_ascii=False), encoding="utf-8")
            for s in segs:
                ref = " ".join(c for a0, b0, c in cues if s["start"] - SLACK <= (a0 + b0) / 2 <= s["end"] + SLACK)
                if norm(ref):
                    (kept_pairs if keep(s) else drop_pairs).append((norm(ref), norm(s["en"])))
            # cả bài: toàn bộ lời large-v3 so với toàn bộ phụ đề (gióng theo trình tự từ, không phụ thuộc ranh giới đoạn),
            # chỉ trong khoảng thời gian có phụ đề, để biết phần sai ở cách so từng đoạn là do ranh giới hay do nhãn
            lo, hi = cues[0][0], cues[-1][1]
            talk_pairs.append((norm(" ".join(c for _, _, c in cues)),
                               norm(" ".join(s["en"] for s in segs if lo - 1 <= s["start"] <= hi + 1))))
            print(f"  {t['id']}: xong", flush=True)
        res = {"bai": len(idx), "doan_giu": len(kept_pairs), "doan_bo": len(drop_pairs),
               "wer_nhan_giu_vs_nguoi_%": round(100 * jiwer.wer(*map(list, zip(*kept_pairs))), 2) if kept_pairs else None,
               "wer_nhan_bo_vs_nguoi_%": round(100 * jiwer.wer(*map(list, zip(*drop_pairs))), 2) if drop_pairs else None,
               "wer_ca_bai_largev3_vs_nguoi_%": round(100 * jiwer.wer(*map(list, zip(*talk_pairs))), 2) if talk_pairs else None,
               "ca_bai_thay_xoa_chen": (lambda o: [o.substitutions, o.deletions, o.insertions])(
                   jiwer.process_words(*map(list, zip(*talk_pairs)))) if talk_pairs else None}
        (DS / "pseudo_validate.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("KIỂM CHỨNG:", res, flush=True)
        return
    p_path = DP / "index.json"
    pidx = json.loads(p_path.read_text(encoding="utf-8"))
    stats_p = DP / "label_stats.json"
    stats = json.loads(stats_p.read_text(encoding="utf-8")) if stats_p.exists() else {}
    for t in pidx:
        folder = talk_dir(t["id"])
        if (folder / "segments.jsonl").exists() or not (folder / "audio.wav").exists():
            continue
        # đọc lại danh sách mỗi lần: video người nghe đã loại (x / khac / bo) thì không gán nhãn, khỏi tốn GPU
        cur = next((x for x in json.loads(p_path.read_text(encoding="utf-8")) if x["id"] == t["id"]), t)
        if cur.get("review") not in (None, "pending") and not cur.get("keep"):
            print(f"  {t['id']}: bỏ qua (người nghe đã loại)", flush=True)
            continue
        segs = label(asr, folder)
        good = [s for s in segs if keep(s)]
        with (folder / "segments.jsonl").open("w", encoding="utf-8") as f:
            for s in good:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
        speech = sum(s["end"] - s["start"] for s in good)
        # ghi file riêng: index.json đang được collect_pseudo.py ghi song song, ghi chung sẽ đè mất thay đổi của nhau
        stats[t["id"]] = {"sentences": len(good), "segments_raw": len(segs), "speech_min": round(speech / 60, 1),
                          "wps": round(sum(len(s["en"].split()) for s in good) / max(1, speech), 2),
                          "kept_ratio": round(len(good) / max(1, len(segs)), 3)}
        stats_p.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
        t.update(stats[t["id"]])
        print(f"  {t['id']}: giữ {len(good)}/{len(segs)} đoạn, {t['speech_min']} phút", flush=True)
    print("XONG", flush=True)


if __name__ == "__main__":
    main()
