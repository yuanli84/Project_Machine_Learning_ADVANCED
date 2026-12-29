"""Whisper chốt câu (lượt hai).

Zipformer 20M cho bản tạm rất nhanh nhưng nghe nhầm và bỏ sót từ (trên test_wavs/0.wav nó mất hẳn
"After early nightfall"). Khi Segmenter chốt một câu, Engine cắt đúng đoạn âm thanh của câu đó (các đoạn
nối liền nhau, nên không từ nào rơi vào khe hở) và đưa cho Whisper nhận dạng lại. Whisper tự có
dấu câu, chữ hoa, nên bản dịch chốt cũng tốt hơn.

Thuật ngữ trong Glossary được đưa vào initial_prompt để Whisper nghe đúng tên riêng. (Không đưa câu
trước vào prompt: đã thử, Whisper hay chép lại một phần câu trước thành chữ của câu này.)
"""
from __future__ import annotations
import re
import threading
from dataclasses import dataclass
from difflib import SequenceMatcher
import numpy as np
from .config import WhisperCfg


@dataclass
class WWord:
    text: str
    start: float
    end: float


def pick_words(words: list[WWord], a: float, b: float) -> list[WWord]:
    """Giữ các từ có điểm giữa nằm trong [a, b] (giây, trong đoạn âm thanh đã đệm hai bên).

    Từ của câu bên cạnh lọt vào phần đệm thì bị bỏ; từ của câu này bị điểm cắt (ước lượng) xén mất
    một nửa thì vẫn được giữ, vì Whisper nghe được trọn từ trong phần đệm.
    Từ có độ dài 0 là dấu hiệu Whisper chép lại prompt hoặc bịa, cũng bỏ.
    """
    return [w for w in words if w.end > w.start and a <= (w.start + w.end) / 2 <= b]


@dataclass
class ZWord:
    """Từ Zipformer trong đoạn âm thanh đưa cho Whisper. region: -1 câu trước, 0 câu này, +1 câu sau."""
    text: str
    region: int


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9']", "", s.lower())


def select_words(words: list[WWord], ctx: list[ZWord], a: float, b: float) -> list[WWord]:
    """Chọn các từ Whisper thuộc câu này bằng cách gióng hàng với chuỗi từ Zipformer.

    Zipformer biết chắc từ nào thuộc câu nào (Segmenter cắt trên chuỗi từ của nó), chỉ không biết chính
    xác thời gian. Whisper thì ngược lại: chữ đúng hơn nhưng không biết ranh giới câu. Gióng hai chuỗi
    (difflib) rồi lấy vùng của từ Zipformer tương ứng. Từ Whisper không khớp từ nào (Zipformer bỏ sót)
    lấy vùng theo thời gian [a, b], kẹp giữa vùng của hai từ khớp hai bên.
    """
    if not ctx:
        return pick_words(words, a, b)
    reg: list[int | None] = [None] * len(words)
    sm = SequenceMatcher(None, [_norm(w.text) for w in words], [_norm(z.text) for z in ctx], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                reg[i1 + k] = ctx[j1 + k].region
        elif tag == "replace":                    # nghe khác nhau ("base line" / "baseline"): chia đều
            for k in range(i1, i2):
                reg[k] = ctx[j1 + (k - i1) * (j2 - j1) // (i2 - i1)].region
    for k, w in enumerate(words):
        if reg[k] is not None:
            continue
        mid = (w.start + w.end) / 2
        r = -1 if mid < a else (1 if mid > b else 0)
        lo = max([x for x in reg[:k] if x is not None], default=-1)
        hi = min([x for x in reg[k + 1:] if x is not None], default=1)
        reg[k] = min(max(r, lo), hi)
    return [w for w, r in zip(words, reg) if r == 0 and w.end > w.start]


def plausible(hyp: str, fallback: str) -> bool:
    """Chặn Whisper bịa chữ (hay gặp với đoạn quá ngắn hoặc toàn nhạc nền)."""
    h, f = hyp.split(), fallback.split()
    if not h:
        return False
    if len(h) > 2.5 * len(f) + 6:
        return False
    # Whisper chỉ giữ được một mẩu nhỏ của câu Zipformer đã nghe ("World." thay cho 13 từ): không tin.
    if len(f) >= 4 and len(h) < 0.5 * len(f):
        return False
    # Lặp một cụm nhiều lần là dấu hiệu bịa ("thank you thank you thank you ...").
    if len(h) >= 8 and len(set(x.lower() for x in h)) < len(h) / 3:
        return False
    return True


class WhisperRefiner:
    def __init__(self, cfg: WhisperCfg):
        self.cfg = cfg
        self._lock = threading.Lock()
        self._name = ""
        self._model = None

    @property
    def enabled(self) -> bool:
        return self.cfg.model != "off"

    def set_model(self, name: str) -> None:
        if name not in self.cfg.allowed:
            raise ValueError(f"Model Whisper '{name}' không hợp lệ ({', '.join(self.cfg.allowed)})")
        self.cfg.model = name

    def load(self):
        """Nạp model (lần đầu có thể tải từ Internet). Gọi trước để không tính vào độ trễ câu đầu."""
        name = self.cfg.model
        if name == "off":
            return None
        with self._lock:
            if self._name != name:
                from faster_whisper import WhisperModel
                self.cfg.root.mkdir(parents=True, exist_ok=True)
                self._model = None                       # chỉ giữ một model trong RAM
                # Bản app đóng gói để sẵn model đã lượng tử INT8 ở <root>/<tên> (vd. whisper/small.en/model.bin, 241 MB thay vì 464 MB);
                # có thư mục đó thì nạp thẳng, không thì tải theo tên như cũ.
                local = self.cfg.root / name
                src = str(local) if (local / "model.bin").exists() else name
                self._model = WhisperModel(src, device="cpu", compute_type=self.cfg.compute_type,
                                           cpu_threads=self.cfg.cpu_threads, download_root=str(self.cfg.root))
                self._name = name
            return self._model

    def refine(self, audio: np.ndarray, fallback: str, prompt: str = "",
               inner: tuple[float, float] | None = None, ctx: list[ZWord] | None = None) -> str:
        """Nhận dạng lại một câu. `inner`: phần của câu trong `audio` (giây), phần ngoài là đệm.
        `ctx`: các từ Zipformer nằm trong `audio`, kèm vùng (xem select_words).

        Trả về `fallback` (bản Zipformer đã đặt dấu) nếu Whisper không đáng tin.
        """
        model = self.load()
        if model is None or len(audio) < 16000 * 0.3:
            return fallback
        a, b = inner or (0.0, len(audio) / 16000)
        segs, _ = model.transcribe(
            audio.astype(np.float32, copy=False), language="en", beam_size=self.cfg.beam,
            temperature=0.0, word_timestamps=True, condition_on_previous_text=False,
            vad_filter=False, initial_prompt=prompt or None, without_timestamps=False)
        words = [WWord(w.word, float(w.start), float(w.end)) for s in segs for w in (s.words or [])]
        words = select_words(words, ctx or [], a, b)
        text = " ".join("".join(w.text for w in words).split())
        text = text[:1].upper() + text[1:]        # câu bắt đầu giữa đoạn Whisper ("and most teams...")
        if not text and len(fallback.split()) <= 2:
            return ""            # Zipformer "nghe" ra 1–2 từ trong tiếng ồn, Whisper không nghe thấy gì: bỏ câu
        return text if plausible(text, fallback) else fallback
