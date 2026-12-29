"""Pipeline C: dịch video tải lên (chạy theo lô, ưu tiên chất lượng).

  video/âm thanh → faster-whisper (thời gian từng từ) → gom từ thành câu → dịch từng câu → sự kiện

Whisper hay cắt segment ở giữa câu ("...the squalid quarter" / "of the brothels."), nếu dịch theo segment
thì mô hình dịch nhận hai mảnh vụn. Vì vậy ta gom từ lại thành câu hoàn chỉnh theo dấu câu, rồi mới dịch.
"""
from __future__ import annotations
import re
import threading
from collections import deque
import time
from dataclasses import dataclass
from typing import Callable
from .config import SentenceCfg, WhisperCfg


def _words(t: str) -> list[str]:
    return re.sub(r"[^\w\s']", " ", t.lower().replace("’", "'")).split()


def looped(words: list[str], min_rep: int = 4) -> bool:
    """Có cụm 1–4 từ lặp liền nhau >= min_rep lần, chiếm quá nửa số từ ("thank you thank you thank you thank you...")."""
    n = len(words)
    for k in range(1, 5):
        i = 0
        while i + k <= n:
            rep = 1
            while words[i + rep * k: i + (rep + 1) * k] == words[i: i + k]:
                rep += 1
            if rep >= min_rep and rep * k * 2 > n:
                return True
            i += max(1, (rep - 1) * k) if rep > 1 else 1
    return False


class RepeatGuard:
    """Lọc segment Whisper bị kẹt lặp (xem WhisperCfg.drop_repeats)."""

    def __init__(self) -> None:
        self.prev: deque[str] = deque(maxlen=2)
        self.dropped = 0

    def keep(self, text: str) -> bool:
        w = _words(text)
        key = " ".join(w)
        bad = bool(w) and (looped(w) or (len(w) >= 3 and key in self.prev))
        if bad:
            self.dropped += 1
        elif w:
            self.prev.append(key)
        return not bad


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class Sentence:
    start: float
    end: float
    text: str


# Viết tắt kết thúc bằng dấu chấm nhưng không phải hết câu.
_ABBREV = {"mr", "mrs", "ms", "dr", "prof", "st", "vs", "etc", "jr", "sr", "inc", "ltd", "mt", "e.g", "i.e", "u.s", "u.k", "a.m", "p.m"}
_END = (".", "?", "!", "…")
_SOFT = (",", ";", ":")


def _is_sentence_end(tok: str) -> bool:
    t = tok.strip().rstrip("\"'”’)]}")
    if not t.endswith(_END):
        return False
    if t.endswith(".") and not t.endswith(".."):
        base = t.rstrip(".").lower()
        if base in _ABBREV or (len(base) == 1 and base.isalpha()):   # "Dr." và tên viết tắt "J."
            return False
    return True


def _join(words: list[Word]) -> str:
    return " ".join("".join(w.text for w in words).split())


class SentenceBuilder:
    """Gom các từ (có thời gian) thành câu. Dùng được theo luồng: add() trả về các câu vừa hoàn chỉnh."""

    def __init__(self, max_words: int = 28, min_split: int = 10, pause: float = 1.5):
        self.max_words, self.min_split, self.pause = max_words, min_split, pause
        self.buf: list[Word] = []

    def _emit(self, words: list[Word]) -> Sentence | None:
        text = _join(words)
        return Sentence(words[0].start, words[-1].end, text) if text else None

    def add(self, words: list[Word]) -> list[Sentence]:
        out: list[Sentence] = []
        for w in words:
            if not w.text.strip():
                continue
            # Im lặng dài giữa hai từ: coi là ranh giới câu (nếu đã có đủ chữ).
            if self.buf and len(self.buf) >= 3 and w.start - self.buf[-1].end > self.pause:
                if s := self._emit(self.buf):
                    out.append(s)
                self.buf = []
            self.buf.append(w)
            if _is_sentence_end(w.text):
                if s := self._emit(self.buf):
                    out.append(s)
                self.buf = []
            elif len(self.buf) >= self.max_words:
                # Câu quá dài (phụ đề khó đọc): ưu tiên cắt sau dấu phẩy gần cuối, không có thì cắt cứng.
                cut = next((i for i in range(len(self.buf) - 1, self.min_split - 2, -1)
                            if self.buf[i].text.strip().endswith(_SOFT)), len(self.buf) - 1)
                if s := self._emit(self.buf[: cut + 1]):
                    out.append(s)
                self.buf = self.buf[cut + 1:]
        return out

    def flush(self) -> list[Sentence]:
        s = self._emit(self.buf) if self.buf else None
        self.buf = []
        return [s] if s else []


class OfflineRunner:
    """Chạy một job dịch video. Phát sự kiện c_* (xem engine_server.py)."""

    def __init__(self, cfg: WhisperCfg, translators: dict[str, object], post: Callable[[str, Callable[[str], str]], str],
                 emit: Callable[[dict], None], sentence: SentenceCfg | None = None):
        self.cfg = cfg
        self.sentence = sentence or SentenceCfg()
        self.translators = translators       # {"marian": Translator}
        self.post = post                     # glossary.translate(câu EN, hàm dịch) -> câu VI
        self.emit = emit
        self._models: dict = {}

    def _whisper(self, name: str):
        if name not in self._models:
            from faster_whisper import WhisperModel
            self.cfg.root.mkdir(parents=True, exist_ok=True)
            # Bản app đóng gói để sẵn model đã lượng tử INT8 ở <root>/<tên> (vd. whisper/small.en/model.bin, 241 MB thay vì 464 MB);
            # có thư mục đó thì nạp thẳng, không thì tải theo tên như cũ.
            local = self.cfg.root / name
            src = str(local) if (local / "model.bin").exists() else name
            self._models = {name: WhisperModel(src, device=self.cfg.device, compute_type=self.cfg.compute_type,
                                               download_root=str(self.cfg.root))}   # chỉ giữ một model trong RAM
        return self._models[name]

    def run(self, job: int, path: str, whisper: str, mt: str, cancel: threading.Event) -> None:
        t0 = time.perf_counter()
        try:
            if whisper not in self.cfg.allowed:
                raise ValueError(f"Model Whisper '{whisper}' không hợp lệ")
            if mt not in self.translators:
                raise ValueError(f"Model dịch '{mt}' chưa có. Chạy tools/convert_mt.py --kind {mt}")
            self.emit({"type": "c_progress", "job": job, "phase": "loading", "done": 0, "total": 0})
            try:
                model = self._whisper(whisper)
            except Exception as e:
                raise RuntimeError(f"Không nạp được Whisper '{whisper}' (lần đầu cần Internet để tải model): {e}") from e
            segments, info = model.transcribe(path, language="en", beam_size=self.cfg.beam, word_timestamps=True,
                                              vad_filter=self.cfg.vad_filter,
                                              condition_on_previous_text=self.cfg.condition_prev)
            total = float(info.duration or 0)
            self.emit({"type": "c_progress", "job": job, "phase": "transcribing", "done": 0, "total": total})
            sc = self.sentence
            builder, idx = SentenceBuilder(sc.max_words, sc.min_split, sc.pause), 0
            guard = RepeatGuard() if getattr(self.cfg, "drop_repeats", True) else None
            self.last_dropped = 0

            def handle(sentences: list[Sentence]) -> None:
                nonlocal idx
                for s in sentences:
                    if cancel.is_set():
                        return
                    self.emit({"type": "c_cue", "job": job, "idx": idx, "start": round(s.start, 2),
                               "end": round(s.end, 2), "en": s.text})
                    vi = self.post(s.text, self.translators[mt].translate)
                    self.emit({"type": "c_vi", "job": job, "idx": idx, "vi": vi})
                    idx += 1

            for seg in segments:
                if cancel.is_set():
                    break
                if guard is not None and not guard.keep(seg.text):
                    self.emit({"type": "c_progress", "job": job, "phase": "transcribing", "done": float(seg.end), "total": total})
                    continue
                words = [Word(float(w.start), float(w.end), w.word) for w in (seg.words or [])]
                if not words and seg.text.strip():             # không có thời gian từng từ: dùng cả segment
                    words = [Word(float(seg.start), float(seg.end), " " + seg.text.strip())]
                handle(builder.add(words))
                self.emit({"type": "c_progress", "job": job, "phase": "transcribing",
                           "done": float(seg.end), "total": total})
            if cancel.is_set():
                self.emit({"type": "c_cancelled", "job": job})
                return
            handle(builder.flush())
            self.last_dropped = guard.dropped if guard else 0
            self.emit({"type": "c_done", "job": job, "cues": idx, "duration": total,
                       "seconds": round(time.perf_counter() - t0, 1)})
        except Exception as e:               # báo lỗi về backend thay vì chết im
            self.emit({"type": "c_error", "job": job, "message": f"{type(e).__name__}: {e}"})
