"""Tạo bộ dữ liệu "phụ đề cứng" tự sinh để đo Pipeline B (chưa có bộ công khai nào gồm ảnh chữ Anh + bản dịch Việt).

Lấy cặp câu Anh–Việt của IWSLT'15 (dev = tst2012, test = tst2013), vẽ câu tiếng Anh lên khung hình với nhiều font,
cỡ chữ, màu, kiểu viền/nền, vị trí, nén JPEG. Nhờ vậy có sẵn đáp án: vị trí từng dòng, chữ gốc và bản dịch chuẩn,
đo được trọn chuỗi OCR → dịch.

  python tools/make_hardsub.py --split test --n 200
  python tools/make_hardsub.py --split dev --n 200 --bg-videos ../backend/TranslatorApi/data/videos

Kết quả: samples/hardsub/<split>/0000.jpg ... và labels.jsonl (mỗi dòng một ảnh).
Nền: khung hình lấy ngẫu nhiên từ các video trong --bg-videos (nếu có) và nền tự sinh (dải màu, nhiễu, khối màu).
Khoảng 15% ảnh là kiểu "màn hình" (chữ tối trên nền sáng, vị trí bất kỳ) và 10% câu VIẾT HOA để thử chuẩn hoá chữ hoa.
"""
from __future__ import annotations
import argparse, io, json, random
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT.parent / "dataset" / "iwslt15-en-vi" / "clean"
FONT_DIR = Path("C:/Windows/Fonts")
FONTS = ["arial.ttf", "arialbd.ttf", "calibri.ttf", "calibrib.ttf", "segoeui.ttf", "segoeuib.ttf", "tahoma.ttf",
         "tahomabd.ttf", "verdana.ttf", "verdanab.ttf", "georgia.ttf", "times.ttf", "timesbd.ttf", "trebuc.ttf",
         "consola.ttf", "impact.ttf"]
W, H = 1280, 720


def load_pairs(split: str, n: int, rng: random.Random) -> list[tuple[str, str]]:
    en = (DATA / f"{split}.en").read_text(encoding="utf-8").splitlines()
    vi = (DATA / f"{split}.vi").read_text(encoding="utf-8").splitlines()
    pairs = [(e.strip(), v.strip()) for e, v in zip(en, vi)
             if 4 <= len(e.split()) <= 24 and e.strip() and v.strip() and "&" not in e]
    rng.shuffle(pairs)
    return pairs[:n]


def video_backgrounds(folder: Path | None, k: int, rng: random.Random) -> list[Image.Image]:
    if not folder or not folder.exists():
        return []
    import av
    out = []
    for p in sorted(folder.iterdir()):
        try:
            with av.open(str(p)) as c:
                if not c.streams.video:
                    continue
                st = c.streams.video[0]
                dur = float(c.duration or 0) / 1e6
                for t in sorted(rng.uniform(0, max(1.0, dur - 1)) for _ in range(k)):
                    c.seek(int(t * 1e6))
                    for fr in c.decode(st):
                        out.append(fr.to_image().convert("RGB").resize((W, H)))
                        break
        except Exception as e:
            print("bỏ qua nền", p.name, e)
    return drop_text_frames(out)


def drop_text_frames(frames: list[Image.Image]) -> list[Image.Image]:
    """Bỏ khung nền đã có chữ sẵn (phụ đề cứng, tiêu đề trong video): chữ đó không có trong đáp án nên sẽ làm sai
    chỉ số. Dùng chính OCR của pipeline để quét (phát hiện ở bộ v1: nền lấy từ video có phụ đề "You just answer...")."""
    if not frames:
        return frames
    import sys
    sys.path.insert(0, str(ROOT))
    from engine.config import OcrCfg
    from engine.ocr import Ocr
    ocr = Ocr(OcrCfg(min_score=0.5))
    keep = []
    for im in frames:
        arr = np.asarray(im)[:, :, ::-1].copy()
        if not any(len(l.text.strip()) >= 2 for l in ocr(arr)):
            keep.append(im)
    print(f"nền từ video: giữ {len(keep)}/{len(frames)} khung không có chữ")
    return keep


def synthetic_background(rng: random.Random) -> Image.Image:
    kind = rng.choice(["gradient", "noise", "blocks", "solid"])
    if kind == "gradient":
        a, b = np.array([rng.randint(0, 255) for _ in range(3)]), np.array([rng.randint(0, 255) for _ in range(3)])
        t = np.linspace(0, 1, H)[:, None, None]
        arr = (a * (1 - t) + b * t).repeat(W, axis=1)
    elif kind == "noise":
        base = np.array([rng.randint(30, 220) for _ in range(3)])
        arr = base + np.random.default_rng(rng.randint(0, 1 << 30)).normal(0, rng.uniform(10, 50), (H, W, 3))
    elif kind == "blocks":
        img = Image.new("RGB", (W, H), tuple(rng.randint(0, 255) for _ in range(3)))
        d = ImageDraw.Draw(img)
        for _ in range(rng.randint(5, 25)):
            x, y = rng.randint(0, W), rng.randint(0, H)
            d.rectangle([x, y, x + rng.randint(40, 500), y + rng.randint(40, 300)],
                        fill=tuple(rng.randint(0, 255) for _ in range(3)))
        return img.filter(ImageFilter.GaussianBlur(rng.uniform(0, 3)))
    else:
        arr = np.zeros((H, W, 3)) + np.array([rng.randint(0, 255) for _ in range(3)])
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: float) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


def render(bg: Image.Image, text: str, rng: random.Random, screen: bool, hard: bool = False) -> tuple[Image.Image, list[dict], dict]:
    img = bg.copy()
    d = ImageDraw.Draw(img, "RGBA")
    fonts = [f for f in FONTS if (FONT_DIR / f).exists()] or ["arial.ttf"]
    fname = rng.choice(fonts)
    size = (rng.randint(11, 18) if screen else rng.randint(16, 26)) if hard else (rng.randint(18, 30) if screen else rng.randint(24, 48))
    font = ImageFont.truetype(str(FONT_DIR / fname), size)
    max_w = W * (rng.uniform(0.35, 0.6) if screen else rng.uniform(0.6, 0.85))
    lines = wrap(d, text, font, max_w)[:3]
    asc, desc = font.getmetrics()
    lh = int((asc + desc) * rng.uniform(1.05, 1.3))
    widths = [d.textlength(l, font=font) for l in lines]
    block_h = lh * len(lines)
    if screen:
        style, fill = "plain", tuple(rng.randint(0, 120 if hard else 70) for _ in range(3))
        x_left = rng.randint(20, int(W - max(widths) - 20))
        y0 = rng.randint(20, H - block_h - 20)
        bgc = tuple(rng.randint(160 if hard else 215, 255) for _ in range(3))
        d.rectangle([x_left - 16, y0 - 12, x_left + max(widths) + 16, y0 + block_h + 12], fill=bgc + (255,))
    else:
        style = rng.choice(["outline", "box", "shadow", "plain", "plain"] if hard else ["outline", "outline", "box", "shadow", "plain"])
        fill = rng.choice([(255, 255, 255), (255, 255, 255), (255, 235, 90), (235, 235, 235)])
        y0 = int(H - block_h - rng.uniform(0.04, 0.12) * H)
        if style == "box":
            pad = 10
            d.rectangle([(W - max(widths)) / 2 - pad, y0 - pad / 2, (W + max(widths)) / 2 + pad, y0 + block_h + pad / 2],
                        fill=(0, 0, 0, rng.randint(140, 220)))
    boxes = []
    for i, (l, lw) in enumerate(zip(lines, widths)):
        x = x_left if screen else (W - lw) / 2
        y = y0 + i * lh
        if style == "outline":
            d.text((x, y), l, font=font, fill=fill, stroke_width=max(2, size // 14), stroke_fill=(0, 0, 0))
        elif style == "shadow":
            d.text((x + 2, y + 2), l, font=font, fill=(0, 0, 0, 200))
            d.text((x, y), l, font=font, fill=fill)
        else:
            d.text((x, y), l, font=font, fill=fill)
        bb = d.textbbox((x, y), l, font=font)
        boxes.append({"text": l, "box": [round(v, 1) for v in bb]})
    if rng.random() < (0.6 if hard else 0.3):
        img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.4 if hard else 1.0)))
    if hard and rng.random() < 0.4:                      # quay video / màn hình độ phân giải thấp rồi phóng lên
        f = rng.uniform(0.5, 0.75)
        img = img.resize((int(W * f), int(H * f))).resize((W, H))
    meta = {"font": fname, "size": size, "style": style}
    return img, boxes, meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="test")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--hard", action="store_true", help="bộ khó: chữ nhỏ, tương phản thấp, mờ, nén mạnh, 50% kiểu màn hình")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--bg-videos", default=str(ROOT.parent / "backend" / "TranslatorApi" / "data" / "videos"))
    ap.add_argument("--out", default=str(ROOT / "samples" / "hardsub"))
    a = ap.parse_args()
    rng = random.Random(a.seed + (0 if a.split == "test" else 1000))
    pairs = load_pairs(a.split, a.n, rng)
    vids = video_backgrounds(Path(a.bg_videos) if a.bg_videos else None, 12, rng)
    print(f"{len(pairs)} câu, {len(vids)} nền lấy từ video")
    out = Path(a.out) / (a.split + ("_hard" if a.hard else ""))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "labels.jsonl", "w", encoding="utf-8") as f:
        for i, (en, vi) in enumerate(pairs):
            screen = rng.random() < (0.5 if a.hard else 0.15)
            upper = not screen and rng.random() < 0.10
            text = en.upper() if upper else en
            bg = rng.choice(vids) if vids and not screen and rng.random() < 0.6 else synthetic_background(rng)
            img, lines, meta = render(bg, text, rng, screen, a.hard)
            q = rng.randint(25, 70) if a.hard else rng.randint(45, 92)
            buf = io.BytesIO(); img.save(buf, "JPEG", quality=q)
            name = f"{i:04d}.jpg"
            (out / name).write_bytes(buf.getvalue())
            f.write(json.dumps({"file": name, "kind": "screen" if screen else "subtitle", "upper": upper,
                                "en": en, "shown": " ".join(l["text"] for l in lines), "vi": vi, "lines": lines,
                                "jpeg": q, **meta}, ensure_ascii=False) + "\n")
    print("xong:", out)


if __name__ == "__main__":
    main()
