"""Khâu 4b. Whisper chốt câu: khi VAD báo hết đoạn nói, Whisper nghe lại ĐÚNG đoạn âm thanh đó MỘT lần.

Vì sao cần hai model ASR:
  - Zipformer (streaming) nhanh và ra chữ liên tục nhưng chỉ thấy rất ít ngữ cảnh bên phải và được train trên ít dữ liệu
    (sách nói) → hay nghe nhầm từ hiếm, tên riêng, giọng lạ.
  - Whisper small.en (encoder-decoder, 680 nghìn giờ dữ liệu web) nhìn cả đoạn một lúc, tự thêm dấu câu, chính xác
    hơn nhiều — nhưng phải đợi hết câu. Chạy Whisper liên tục trên partial thì quá tốn CPU.
  → Dùng Zipformer cho bản tạm (người xem thấy ngay), Whisper cho bản chốt (thay vào sau ~1–2 s). Đây là kiểu
    "two-pass": lượt 1 nhanh, lượt 2 chính xác.

faster-whisper = Whisper chạy trên CTranslate2 (INT8, CPU), nhanh hơn bản PyTorch gốc ~4 lần, cùng trọng số pretrained.
"""
from __future__ import annotations
import sys
import threading

import numpy as np

from .config import WhisperCfg


class WhisperFinalizer:
    ALLOWED = ("tiny.en", "base.en", "small.en", "distil-small.en")

    def __init__(self, cfg: WhisperCfg):
        self.cfg = cfg
        self._model = None
        self._name = None
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self.cfg.model in self.ALLOWED

    def _load(self):
        name = self.cfg.model
        if self._model is None or self._name != name:
            from faster_whisper import WhisperModel
            print(f"[whisper] nạp {name} (lần đầu sẽ tải về {self.cfg.root})", file=sys.stderr, flush=True)
            self._model = WhisperModel(name, device="cpu", compute_type=self.cfg.compute_type,
                                       cpu_threads=self.cfg.threads, download_root=str(self.cfg.root))
            self._name = name
        return self._model

    def warm_up(self) -> None:
        if self.enabled:
            with self._lock:
                self._load()

    def transcribe(self, audio: np.ndarray, prompt: str = "") -> str:
        """audio float32 16 kHz mono → chữ (có dấu câu, chữ hoa)."""
        with self._lock:
            m = self._load()
            # Đệm 0,2 s im lặng hai đầu: VAD cắt sát, Whisper hay bỏ âm đầu/cuối nếu không có khoảng lặng.
            pad = np.zeros(3200, np.float32)
            segs, _ = m.transcribe(
                np.concatenate([pad, audio, pad]),
                language="en",
                beam_size=self.cfg.beam,
                initial_prompt=prompt or None,
                condition_on_previous_text=False,   # mỗi lần một đoạn ngắn, ngữ cảnh đã đưa qua initial_prompt
                vad_filter=False,                   # đoạn đã do Silero cắt sẵn
                without_timestamps=True,
                temperature=0.0,
            )
            return " ".join(s.text.strip() for s in segs).strip()
