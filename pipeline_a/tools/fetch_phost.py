"""Tải vài bài TED trong PhoST (vinai/PhoST) và tạo dữ liệu đo cho Pipeline A.

Cần làm một lần (dataset có kiểm soát truy cập):
  1. Đăng nhập https://huggingface.co, mở https://huggingface.co/datasets/vinai/PhoST, bấm đồng ý điều khoản.
  2. Tạo token loại Read ở https://huggingface.co/settings/tokens
  3. Trong terminal:  hf auth login    (dán token khi được hỏi; token chỉ lưu trên máy bạn)

Rồi chạy:
  python tools/fetch_phost.py                          # 5 bài trong phần test, mỗi bài cắt 3 phút đầu
  python tools/fetch_phost.py --talks 10 --minutes 5
  python tools/fetch_phost.py --split dev              # dev: để chỉnh tham số (k, ngưỡng...), test: để báo cáo

Kết quả trong samples/phost/<split>/: <id>.wav (16 kHz mono), <id>.en.txt, <id>.vi.txt, <id>.segments.json
(thời gian từng câu, để sau này tính Average Lagging). Chỉ giữ các câu nằm trọn trong đoạn đã cắt, nên chép lời
khớp đúng âm thanh. Đo:
  python tools/eval_stream.py --wav samples/phost/test/1188.wav --ref-en samples/phost/test/1188.en.txt \\
         --ref-vi samples/phost/test/1188.vi.txt --ablation

Chỉ tải phần test/dev (nhỏ). Phần train (~70 GB) dùng để finetune, không dùng để đo.
"""
from __future__ import annotations
import argparse, json, re, sys, wave
from math import gcd
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
REPO = "vinai/PhoST"
LOCAL = ROOT.parent / "dataset" / "PhoST"        # bản đã tải sẵn (snapshot_download); có thì không tải lại


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    try:
        with wave.open(str(path)) as w:
            sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
            raw = w.readframes(w.getnframes())
        assert sw == 2
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if ch > 1:
            x = x.reshape(-1, ch).mean(axis=1)
        return x, sr
    except (wave.Error, AssertionError):
        import av                                   # wav không phải PCM 16-bit: đọc bằng PyAV (đi kèm faster-whisper)
        c = av.open(str(path))
        rs = av.AudioResampler(format="s16", layout="mono", rate=16000)
        parts = [f.to_ndarray().reshape(-1) for fr in c.decode(audio=0) for f in rs.resample(fr)]
        return np.concatenate(parts).astype(np.float32) / 32768.0, 16000


def to16k(x: np.ndarray, sr: int) -> np.ndarray:
    if sr == 16000:
        return x
    from scipy.signal import resample_poly
    g = gcd(sr, 16000)
    return resample_poly(x, 16000 // g, sr // g).astype(np.float32)


def parse_segments(text: str) -> list[dict]:
    """File .yaml của PhoST (kiểu MuST-C): mỗi dòng '- {duration: 2.5, offset: 13.1, ...}'.
    Đọc bằng PyYAML nếu có, không thì tách bằng regex."""
    try:
        import yaml
        segs = yaml.safe_load(text)
        if isinstance(segs, list):
            return [{"offset": float(s["offset"]), "duration": float(s["duration"])} for s in segs]
    except ImportError:
        pass
    out = []
    for line in text.splitlines():
        o = re.search(r"offset:\s*([\d.]+)", line)
        d = re.search(r"duration:\s*([\d.]+)", line)
        if o and d:
            out.append({"offset": float(o.group(1)), "duration": float(d.group(1))})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["test", "dev"], default="test")
    ap.add_argument("--talks", type=int, default=5, help="số bài (0 = tất cả)")
    ap.add_argument("--minutes", type=float, default=3.0, help="mỗi bài lấy các câu đầu, tổng tối đa N phút (0 = cả bài)")
    ap.add_argument("--out", default=str(ROOT / "samples" / "phost"))
    ap.add_argument("--max-gap", type=float, default=1.5, help="khoảng hở giữa hai câu dài hơn (giây) thì thay bằng im lặng")
    ap.add_argument("--fill-gap", type=float, default=0.8, help="độ dài im lặng thay cho khoảng hở dài (giây)")
    ap.add_argument("--local", default=str(LOCAL), help="thư mục PhoST đã tải sẵn")
    a = ap.parse_args()

    local = Path(a.local)
    wav_dir = local / "audio_data" / a.split / "wav"
    if wav_dir.exists():
        print("dùng bản đã tải:", local)
        files = [f"audio_data/{a.split}/wav/{p.name}" for p in wav_dir.glob("*.wav")]

        def get(rel: str) -> Path:
            return local / rel
    else:
        from huggingface_hub import HfApi, hf_hub_download
        from huggingface_hub.errors import LocalTokenNotFoundError
        api = HfApi()
        try:
            api.whoami()
        except LocalTokenNotFoundError:
            sys.exit("Chưa đăng nhập Hugging Face. Làm 3 bước ở đầu file này (hf auth login) rồi chạy lại.")
        files = api.list_repo_files(REPO, repo_type="dataset")

        def get(rel: str) -> Path:
            return Path(hf_hub_download(REPO, rel, repo_type="dataset"))
    from huggingface_hub.errors import GatedRepoError
    ids = sorted({f.split("/")[-1][:-4] for f in files if f.startswith(f"audio_data/{a.split}/wav/") and f.endswith(".wav")},
                 key=lambda s: int(s) if s.isdigit() else s)[: a.talks] if a.talks > 0 else None
    if ids is None:
        ids = sorted({f.split("/")[-1][:-4] for f in files if f.endswith(".wav")}, key=lambda s: int(s) if s.isdigit() else s)
    out = Path(a.out) / a.split
    out.mkdir(parents=True, exist_ok=True)
    for tid in ids:
        try:
            wav_p = get(f"audio_data/{a.split}/wav/{tid}.wav")
            txt = {ext: get(f"text_data/{a.split}/{tid}/{tid}.{ext}").read_text(encoding="utf-8-sig")
                   for ext in ("en", "vi", "yaml")}
        except GatedRepoError:
            sys.exit("Tài khoản chưa được cấp quyền: mở https://huggingface.co/datasets/vinai/PhoST và bấm đồng ý điều khoản.")
        en = [l.strip() for l in txt["en"].splitlines() if l.strip()]
        vi = [l.strip() for l in txt["vi"].splitlines() if l.strip()]
        segs = parse_segments(txt["yaml"])
        if not (len(en) == len(vi) == len(segs)):
            print(f"  bỏ bài {tid}: số câu không khớp (en {len(en)}, vi {len(vi)}, thời gian {len(segs)})")
            continue
        x, sr = read_wav(wav_p)
        x = to16k(x, sr)
        order = sorted(range(len(segs)), key=lambda i: segs[i]["offset"])
        # Ghép các câu có nhãn: khoảng hở ngắn (ngừng tự nhiên) giữ nguyên âm thanh gốc, khoảng hở dài (vỗ tay,
        # đoạn phim chèn, câu PhoST đã loại) thay bằng im lặng, để luồng không có lời nói nào thiếu đáp án.
        parts, keep, new_segs, t_out, prev_end = [], [], [], 0.0, None
        for i in order:
            o, d = segs[i]["offset"], segs[i]["duration"]
            if prev_end is not None:
                gap = o - prev_end
                if 0 < gap <= a.max_gap:
                    parts.append(x[int(prev_end * 16000): int(o * 16000)])
                    t_out += gap
                elif gap > a.max_gap:
                    parts.append(np.zeros(int(a.fill_gap * 16000), np.float32))
                    t_out += a.fill_gap
            if a.minutes > 0 and t_out + d > a.minutes * 60:
                break
            lead = 0.3 if prev_end is None else 0.0            # đệm 0,3 s trước câu đầu
            start = max(0.0, o - lead)
            parts.append(x[int(start * 16000): int((o + d) * 16000)])
            new_segs.append({"offset": round(t_out + lead, 3), "duration": d, "src_offset": o})
            t_out += lead + d
            keep.append(i)
            prev_end = o + d
        if not keep:
            print(f"  bỏ bài {tid}: không có câu nào")
            continue
        parts.append(np.zeros(16000, np.float32))               # 1 s im lặng cuối để engine chốt câu cuối
        clip = np.clip(np.concatenate(parts), -1, 1)
        with wave.open(str(out / f"{tid}.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes((clip * 32767).astype(np.int16).tobytes())
        (out / f"{tid}.en.txt").write_text("\n".join(en[i] for i in keep) + "\n", encoding="utf-8")
        (out / f"{tid}.vi.txt").write_text("\n".join(vi[i] for i in keep) + "\n", encoding="utf-8")
        (out / f"{tid}.segments.json").write_text(json.dumps(
            [{**ns, "en": en[i], "vi": vi[i]} for ns, i in zip(new_segs, keep)], ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  {tid}: {len(clip) / 16000:.0f} s, {len(keep)} câu")
    print("xong:", out)


if __name__ == "__main__":
    main()
