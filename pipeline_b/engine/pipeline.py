"""Pipeline B: ảnh → (cắt vùng) → OCR → gom đoạn → chuẩn hoá chữ → dịch (bộ nhớ + glossary) → kết quả.

`ImagePipeline.process(bgr)` dùng cho một ảnh (tải lên, chụp camera, một khung video).
`ScreenSession` đọc màn hình liên tục, chỉ OCR khi khung đổi, chỉ báo khi chữ đổi.
"""
from __future__ import annotations
import threading
import time
from dataclasses import dataclass, field
from typing import Callable
import numpy as np
from .config import Cfg
from .gate import FrameGate
from .layout import Block, english_like, group, merge_same_line, normalize_case, split_sentences


@dataclass
class BlockResult:
    box: tuple[float, float, float, float]       # pixel trong ảnh gốc (đã cộng lại phần bị cắt)
    en: str
    vi: str
    score: float
    lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"box": [round(v, 1) for v in self.box], "en": self.en, "vi": self.vi,
                "score": round(self.score, 3), "lines": self.lines}


@dataclass
class FrameResult:
    w: int
    h: int
    blocks: list[BlockResult]
    ms: dict

    @property
    def text_key(self) -> str:
        return "\n".join(b.en.lower() for b in self.blocks)

    def to_dict(self) -> dict:
        return {"w": self.w, "h": self.h, "blocks": [b.to_dict() for b in self.blocks],
                "ms": {k: round(v, 1) for k, v in self.ms.items()}}


class _Identity:
    def translate(self, text: str, fn: Callable[[str], str]) -> str:
        return fn(text)

    def apply(self, text: str) -> str:
        return text


def norm_text(s: str) -> str:
    """Khoá so sánh một dòng chữ: bỏ khác biệt hoa thường, dấu câu, khoảng trắng do OCR."""
    return " ".join("".join(c if c.isalnum() else " " for c in s.lower()).split())


class StaticText:
    """Nhận ra chữ nền khi đọc màn hình liên tục, theo hai cách:

    1. Dòng chữ có mặt liên tục từ `after` giây trở lên: logo, tên kênh, watermark đứng yên (phụ đề đổi câu sau vài giây).
    2. Dòng ngắn, tối đa `repeat_words` từ, xuất hiện riêng rẽ từ `repeat_times` lần trở lên trong `repeat_window` giây:
       chữ nền chỉ thoáng qua từng lúc vì camera di chuyển, đổi góc. Các cách OCR đọc khác nhau của cùng một chữ ngắn,
       chữ này nằm trong chữ kia (andinh, tandinh, dxtandinh), được gom về một khoá.
    Một dòng vắng mặt quá `gap` giây thì tính là một lần xuất hiện mới (OCR đôi khi đọc sót một khung).
    """

    def __init__(self, after: float, gap: float = 1.5, forget: float = 60.0,
                 repeat_words: int = 2, repeat_times: int = 0, repeat_window: float = 120.0):
        self.after, self.gap, self.forget = after, gap, forget
        self.repeat_words, self.repeat_times, self.repeat_window = repeat_words, repeat_times, repeat_window
        self._first: dict[str, float] = {}
        self._last: dict[str, float] = {}
        self._episodes: dict[str, list[float]] = {}
        self.static: set[str] = set()

    @classmethod
    def from_cfg(cls, sc) -> "StaticText":
        return cls(sc.static_after, repeat_words=sc.repeat_words, repeat_times=sc.repeat_times,
                   repeat_window=sc.repeat_window)

    def _short(self, key: str) -> bool:
        return len(key.split()) <= self.repeat_words

    def canon(self, key: str) -> str:
        """Khoá chung cho các cách đọc khác nhau của cùng một chữ ngắn."""
        if key in self._last or not self._short(key) or len(key.replace(" ", "")) < 5:
            return key
        flat = key.replace(" ", "")
        for k in self._last:
            kf = k.replace(" ", "")
            if self._short(k) and len(kf) >= 5 and (flat in kf or kf in flat):
                return k
        return key

    def is_static(self, text: str) -> bool:
        key = norm_text(text)
        return bool(key) and self.canon(key) in self.static

    def update(self, texts, now: float) -> set[str]:
        if self.after <= 0 and self.repeat_times <= 0:
            return self.static
        for t in {self.canon(norm_text(x)) for x in texts} - {""}:
            new_episode = t not in self._first or now - self._last[t] > self.gap
            if new_episode:
                self._first[t] = now
                eps = [e for e in self._episodes.get(t, []) if now - e <= self.repeat_window]
                eps.append(now)
                self._episodes[t] = eps
            self._last[t] = now
            if self.after > 0 and now - self._first[t] >= self.after:
                self.static.add(t)
            if self.repeat_times > 0 and self._short(t) and len(self._episodes[t]) >= self.repeat_times:
                self.static.add(t)
        keep = max(self.forget, self.repeat_window)
        for t in [t for t, s in self._last.items() if now - s > keep]:
            for d in (self._first, self._last, self._episodes):
                d.pop(t, None)
            self.static.discard(t)
        return self.static


def crop(bgr: np.ndarray, region: tuple[float, float, float, float] | None) -> tuple[np.ndarray, int, int]:
    """Cắt theo vùng tỉ lệ (x0, y0, x1, y1). Trả về ảnh cắt và độ lệch (dx, dy) để quy đổi toạ độ."""
    if not region or tuple(region) == (0.0, 0.0, 1.0, 1.0):
        return bgr, 0, 0
    h, w = bgr.shape[:2]
    x0, y0, x1, y1 = (int(round(region[0] * w)), int(round(region[1] * h)),
                      int(round(region[2] * w)), int(round(region[3] * h)))
    return bgr[y0:y1, x0:x1], x0, y0


class ImagePipeline:
    def __init__(self, cfg: Cfg, ocr, translator, glossary=None):
        """`ocr(bgr) -> list[TextLine]`; `translator`: CachedTranslator."""
        self.cfg, self.ocr, self.mt = cfg, ocr, translator
        self.glossary = glossary or _Identity()
        self.last_lines, self.last_offset = [], (0, 0)
        self._lock = threading.Lock()            # OCR + dịch một ảnh một lúc (màn hình và ảnh tải lên dùng chung model)

    def source_text(self, b: Block) -> str:
        return normalize_case(b.text)

    def _translate(self, texts: list[str]) -> list[str]:
        """Đoạn dài tách thành câu, dịch qua bộ nhớ + glossary, rồi ghép lại."""
        parts: list[list[str]] = [split_sentences(t, self.cfg.layout.max_words) for t in texts]
        flat = [s for p in parts for s in p]
        vis = self.mt.translate_many(flat, translate_one=self.glossary.translate)
        out, i = [], 0
        for p in parts:
            out.append(" ".join(v for v in vis[i:i + len(p)] if v))
            i += len(p)
        return out

    def process(self, bgr: np.ndarray, region=None, translate: bool = True,
                skip: "set[str] | StaticText | None" = None) -> FrameResult:
        """skip: chữ nền cần bỏ qua, là một StaticText (khi đọc màn hình) hoặc tập khoá norm_text."""
        t0 = time.perf_counter()
        img, dx, dy = crop(bgr, region)
        with self._lock:
            t1 = time.perf_counter()
            lines = self.ocr(img)
            if self.cfg.layout.english_only:
                lines = [l for l in lines if english_like(l.text)]
            t2 = time.perf_counter()
            self.last_lines = merge_same_line(lines, self.cfg.layout)   # cho bộ đo (tools/eval_ocr.py) và StaticText
            self.last_offset = (dx, dy)
            kept = ([l for l in self.last_lines if not skip.is_static(l.text)] if isinstance(skip, StaticText)
                    else [l for l in self.last_lines if norm_text(l.text) not in skip] if skip else self.last_lines)
            blocks = group(kept, self.cfg.layout)
            srcs = [self.source_text(b) for b in blocks]
            t3 = time.perf_counter()
            vis = self._translate(srcs) if translate else [""] * len(srcs)
            t4 = time.perf_counter()
        res = []
        for b, en, vi in zip(blocks, srcs, vis):
            x0, y0, x1, y1 = b.box
            res.append(BlockResult((x0 + dx, y0 + dy, x1 + dx, y1 + dy), en, vi, b.score, [l.text for l in b.lines]))
        h, w = bgr.shape[:2]
        return FrameResult(w, h, res, {"crop": (t1 - t0) * 1000, "ocr": (t2 - t1) * 1000,
                                       "layout": (t3 - t2) * 1000, "mt": (t4 - t3) * 1000,
                                       "total": (t4 - t0) * 1000})


class ScreenSession:
    """Đọc màn hình liên tục ở `fps` khung/giây trong một luồng riêng.

    on_result(FrameResult, seq) chỉ được gọi khi tập chữ đọc được đổi (thêm/bớt/đổi đoạn), hoặc khi chữ biến mất
    `clear_after` lần liên tiếp (để xoá phụ đề cũ).
    """

    def __init__(self, cfg: Cfg, pipe: ImagePipeline, grab: Callable[[], np.ndarray],
                 on_result: Callable[[FrameResult, int], None], region=None, fps: float | None = None,
                 on_stats: Callable[[dict], None] | None = None):
        self.cfg, self.pipe, self.grab, self.on_result = cfg, pipe, grab, on_result
        self.region, self.fps = region, fps or cfg.screen.fps
        self.on_stats = on_stats
        self.gate = FrameGate(cfg.gate)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.stats = {"frames": 0, "ocr_runs": 0, "emits": 0}
        self._last_key: str | None = None
        self._empty = 0
        self._seq = 0
        self.static = StaticText.from_cfg(cfg.screen)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def step(self, frame: np.ndarray) -> FrameResult | None:
        """Xử lý một khung (tách ra để test được không cần luồng). Trả về kết quả nếu có thay đổi cần báo."""
        self.stats["frames"] += 1
        region_img, _, _ = crop(frame, self.region)
        if not self.gate.should_run(region_img):
            # khung không đổi: nếu lần đọc trước không thấy chữ thì khung này cũng trống (để còn xoá phụ đề cũ)
            return self._on_empty(None) if self._empty else None
        self.stats["ocr_runs"] += 1
        r = self.pipe.process(frame, self.region, skip=self.static)
        self.static.update([l.text for l in getattr(self.pipe, "last_lines", [])], time.monotonic())
        key = r.text_key
        if not r.blocks:
            return self._on_empty(r)
        self._empty = 0
        if key == self._last_key:
            return None
        self._last_key = key
        return self._emit(r)

    def _on_empty(self, r: FrameResult | None) -> FrameResult | None:
        self._empty += 1
        if self._last_key and self._empty >= self.cfg.screen.clear_after:
            self._last_key = ""
            return self._emit(r or FrameResult(0, 0, [], {}))
        return None

    def _emit(self, r: FrameResult) -> FrameResult:
        self._seq += 1
        self.stats["emits"] += 1
        self.on_result(r, self._seq)
        return r

    def _run(self) -> None:
        period = 1.0 / max(0.1, self.fps)
        while not self._stop.is_set():
            t = time.perf_counter()
            try:
                self.step(self.grab())
            except Exception as e:                   # một khung lỗi không làm dừng cả phiên
                if self.on_stats:
                    self.on_stats({"error": f"{type(e).__name__}: {e}"})
            if self.on_stats and self.stats["frames"] % 10 == 0:
                self.on_stats(dict(self.stats))
            self._stop.wait(max(0.0, period - (time.perf_counter() - t)))
        close = getattr(self.grab, "close", None)
        if close:
            close()                                  # giải phóng tài nguyên chụp màn hình trong đúng luồng đã tạo
