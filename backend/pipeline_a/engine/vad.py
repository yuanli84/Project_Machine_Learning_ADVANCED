"""Khâu 3. Phát hiện giọng nói bằng Silero VAD (pretrained, ONNX, ~2 MB), chạy qua sherpa-onnx.

Silero nhận từng cửa sổ 32 ms và trả xác suất "đây là tiếng nói". VAD gom các cửa sổ thành ĐOẠN NÓI:
  - bắt đầu đoạn khi xác suất > threshold,
  - kết thúc đoạn khi im lặng liên tục > min_silence (mặc định 0,55 s),
  - đoạn ngắn hơn min_speech bị bỏ (tiếng gõ phím, tiếng click),
  - đoạn dài hơn max_speech bị cắt cưỡng bức (người nói liền một mạch).

Pipeline dùng VAD cho hai việc:
  1. `speaking`: đang có người nói không (để biết nên chờ hay chốt).
  2. `pop()`: khi một đoạn nói KẾT THÚC, trả về đúng mẫu âm thanh của đoạn đó → đó là tín hiệu "hết câu (VAD)"
     trên sơ đồ, và chính đoạn âm thanh này được đưa cho Whisper nghe lại.
"""
from __future__ import annotations
from dataclasses import dataclass

import numpy as np

from .config import VadCfg, SAMPLE_RATE


@dataclass
class Segment:
    start: float          # giây, tính từ đầu phiên
    samples: np.ndarray   # float32 16 kHz

    @property
    def end(self) -> float:
        return self.start + len(self.samples) / SAMPLE_RATE


class Vad:
    def __init__(self, cfg: VadCfg, early: bool = False):
        import sherpa_onnx
        if not cfg.model.exists():
            raise FileNotFoundError(f"Chưa có {cfg.model}. Chạy: python tools/download_models.py")
        c = sherpa_onnx.VadModelConfig()
        c.silero_vad.model = str(cfg.model)
        c.silero_vad.threshold = cfg.threshold
        c.silero_vad.min_silence_duration = cfg.min_silence_early if early else cfg.min_silence
        c.silero_vad.min_speech_duration = cfg.min_speech
        c.silero_vad.max_speech_duration = cfg.max_speech
        c.silero_vad.window_size = cfg.window
        c.sample_rate = SAMPLE_RATE
        c.num_threads = 1
        self._vad = sherpa_onnx.VoiceActivityDetector(c, buffer_size_in_seconds=60)

    def accept(self, x: np.ndarray) -> None:
        self._vad.accept_waveform(x)

    @property
    def speaking(self) -> bool:
        return bool(self._vad.is_speech_detected())

    def pop(self) -> list[Segment]:
        """Các đoạn nói vừa kết thúc (thường 0 hoặc 1)."""
        out = []
        while not self._vad.empty():
            f = self._vad.front
            out.append(Segment(f.start / SAMPLE_RATE, np.array(f.samples, dtype=np.float32)))
            self._vad.pop()
        return out

    def flush(self) -> list[Segment]:
        self._vad.flush()
        return self.pop()
