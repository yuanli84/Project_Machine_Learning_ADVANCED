"""Nhận dạng chữ: PP-OCRv4 det (tìm vùng chữ) + rec (đọc chữ), chạy bằng onnxruntime qua RapidOCR."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from .config import OcrCfg


@dataclass
class TextLine:
    """Một dòng chữ OCR đọc được. Toạ độ là hình chữ nhật bao (pixel của ảnh đưa vào)."""
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    score: float

    @property
    def h(self) -> float:
        return self.y1 - self.y0

    @property
    def w(self) -> float:
        return self.x1 - self.x0


class Ocr:
    def __init__(self, cfg: OcrCfg):
        from rapidocr_onnxruntime import RapidOCR
        kw = dict(det_limit_type="max", det_box_thresh=cfg.box_thresh,
                  det_unclip_ratio=cfg.unclip_ratio, use_cls=False, text_score=cfg.min_score,
                  intra_op_num_threads=cfg.threads)
        if cfg.det_model:
            kw["det_model_path"] = str(cfg.det_model)
        from .config import REC_MODELS
        rec, keys = (cfg.rec_model, cfg.rec_keys) if cfg.rec_model else REC_MODELS[cfg.rec]
        if rec is not None:
            if not Path(rec).exists():
                raise FileNotFoundError(f"Chưa có model nhận dạng {rec}. Chạy: python tools/download_models.py")
            kw["rec_model_path"] = str(rec)
        if keys is not None:
            kw["rec_keys_path"] = str(keys)
        self.cfg = cfg
        self.engine = RapidOCR(**kw)

    def __call__(self, bgr: np.ndarray) -> list[TextLine]:
        """`bgr`: ảnh HxWx3 uint8 theo thứ tự kênh BGR (như OpenCV / mss).

        upscale = 0 (tự động): đọc ở kích thước gốc; nếu không thấy chữ hoặc chữ nhỏ (chiều cao dòng trung vị dưới
        `small_text_px`) thì đọc lại ở ×`auto_factor`. Chữ to (phụ đề) không bị chậm thêm, chữ nhỏ (màn hình) đọc tốt hơn."""
        if bgr.size == 0:
            return []
        if not self.cfg.upscale:
            lines = self._run(bgr, 1.0)
            hs = sorted(l.h for l in lines)
            if not hs or hs[len(hs) // 2] < self.cfg.small_text_px:
                return self._run(bgr, self.cfg.auto_factor)
            return lines
        return self._run(bgr, self.cfg.upscale)

    def _run(self, bgr: np.ndarray, f: float) -> list[TextLine]:
        if f and f != 1.0:
            import cv2
            bgr = cv2.resize(bgr, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
        else:
            f = 1.0
        res, _ = self.engine(bgr, use_cls=False, box_thresh=self.cfg.box_thresh,
                             unclip_ratio=self.cfg.unclip_ratio, text_score=self.cfg.min_score)
        out: list[TextLine] = []
        for box, text, score in res or []:
            text = clean(text)
            if not text or float(score) < self.cfg.min_score:
                continue
            xs = [p[0] for p in box]; ys = [p[1] for p in box]
            out.append(TextLine(float(min(xs)) / f, float(min(ys)) / f, float(max(xs)) / f, float(max(ys)) / f, text, float(score)))
        return out


_FIX = {"|": "I", "“": '"', "”": '"', "‘": "'", "’": "'", "，": ",", "。": ".", "：": ":", "；": ";", "！": "!", "？": "?",
        "（": "(", "）": ")"}


def clean(text: str) -> str:
    """Sửa lỗi hay gặp của model rec (vốn train cho cả tiếng Trung): dấu câu toàn khổ, '|' thay cho 'I'."""
    t = "".join(_FIX.get(c, c) for c in text)
    # bỏ ký tự CJK lạc (model rec đôi khi đọc vệt nhiễu thành chữ Hán)
    t = "".join(c for c in t if not ("一" <= c <= "鿿" or "぀" <= c <= "ヿ"))
    return " ".join(t.split())
