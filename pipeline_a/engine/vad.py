"""Silero VAD (ONNX v5) kèm máy trạng thái bắt đầu / hết câu."""
from __future__ import annotations
import numpy as np
import onnxruntime as ort
from .config import VadCfg

WIN = 512      # mẫu / cửa sổ ở 16kHz (32ms)
CTX = 64       # ngữ cảnh Silero v5 yêu cầu


class SileroVad:
    def __init__(self, cfg: VadCfg, sample_rate: int = 16000):
        assert sample_rate == 16000
        self.cfg = cfg
        so = ort.SessionOptions()
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
        self.sess = ort.InferenceSession(str(cfg.model), so, providers=["CPUExecutionProvider"])
        self._sr = np.array(16000, dtype=np.int64)
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._ctx = np.zeros((1, CTX), dtype=np.float32)
        self._buf = np.zeros(0, dtype=np.float32)
        self.in_speech = False
        self._speech_ms = 0.0
        self._silence_ms = 0.0
        self._utt_ms = 0.0

    def _prob(self, win: np.ndarray) -> float:
        x = np.concatenate([self._ctx, win[None, :]], axis=1)
        out, self._state = self.sess.run(None, {"input": x, "state": self._state, "sr": self._sr})
        self._ctx = x[:, -CTX:]
        return float(out[0, 0])

    def feed(self, samples: np.ndarray) -> list[str]:
        """Nhận âm thanh float32 16kHz, trả về danh sách sự kiện: 'start' / 'end'."""
        events: list[str] = []
        self._buf = np.concatenate([self._buf, samples.astype(np.float32, copy=False)])
        step_ms = WIN / 16.0
        while len(self._buf) >= WIN:
            win, self._buf = self._buf[:WIN], self._buf[WIN:]
            p = self._prob(win)
            if not self.in_speech:
                if p >= self.cfg.threshold:
                    self._speech_ms += step_ms
                    if self._speech_ms >= self.cfg.min_speech_ms:
                        self.in_speech = True
                        self._silence_ms = 0.0
                        self._utt_ms = self._speech_ms
                        events.append("start")
                else:
                    self._speech_ms = 0.0
            else:
                self._utt_ms += step_ms
                if p < self.cfg.neg_threshold:
                    self._silence_ms += step_ms
                else:
                    self._silence_ms = 0.0
                too_long = 0 < self.cfg.max_utterance_s * 1000 <= self._utt_ms
                if self._silence_ms >= self.cfg.min_silence_ms or too_long:
                    self.in_speech = False
                    self._speech_ms = 0.0
                    events.append("end")
        return events
