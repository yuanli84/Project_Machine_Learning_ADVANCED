"""Vẽ bản dịch tiếng Việt đè lên đúng chỗ chữ gốc (dùng cho dòng lệnh và xem kết quả đánh giá)."""
from __future__ import annotations
from pathlib import Path
import numpy as np

FONTS = [Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/segoeui.ttf"),
         Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")]


def _font(size: int):
    from PIL import ImageFont
    for f in FONTS:
        if f.exists():
            return ImageFont.truetype(str(f), size)
    return ImageFont.load_default()


def _wrap(draw, text: str, font, width: float) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render(bgr: np.ndarray, blocks: list[dict]) -> np.ndarray:
    """Phủ mỗi đoạn bằng nền tối mờ và viết bản dịch, cỡ chữ tự co cho vừa hộp."""
    from PIL import Image, ImageDraw
    img = Image.fromarray(bgr[:, :, ::-1].copy()).convert("RGBA")
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for b in blocks:
        if not b.get("vi"):
            continue
        x0, y0, x1, y1 = b["box"]
        w, h = max(20.0, x1 - x0), max(12.0, y1 - y0)
        size = max(10, int(h / max(1, len(b.get("lines", [1]))) * 0.8))
        while size > 9:
            font = _font(size)
            lines = _wrap(d, b["vi"], font, w)
            if len(lines) * size * 1.25 <= h * 1.15 or size <= 10:
                break
            size -= 1
        bh = max(h, len(lines) * size * 1.25)
        d.rectangle([x0 - 4, y0 - 2, x0 + w + 4, y0 + bh + 2], fill=(10, 14, 22, 242))
        for i, ln in enumerate(lines):
            d.text((x0, y0 + i * size * 1.25), ln, font=font, fill=(255, 226, 122, 255))
    out = Image.alpha_composite(img, over).convert("RGB")
    return np.asarray(out)[:, :, ::-1].copy()
