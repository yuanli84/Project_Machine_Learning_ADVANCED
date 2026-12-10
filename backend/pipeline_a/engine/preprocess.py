"""Khâu 2. Tiền xử lý: stereo 48 kHz → mono 16 kHz, lọc thông cao, (tuỳ chọn) RNNoise.

Mọi model phía sau (Silero VAD, Zipformer, Whisper) đều được train trên âm thanh 16 kHz mono. Đưa 48 kHz vào thì model
"nghe" giọng nói như bị tua chậm 3 lần → nhận dạng hỏng hoàn toàn. Vì vậy khâu này là bắt buộc, không phải tối ưu.

Ba bước, đều có TRẠNG THÁI (giữ lại phần đuôi của chunk trước), để nối các chunk không bị "tách" ở ranh giới:
  1. trộn các kênh thành một (trung bình)
  2. đổi tần số lấy mẫu bằng soxr.ResampleStream (bộ lọc chống chồng phổ chất lượng cao, chạy theo luồng)
  3. lọc thông cao Butterworth bậc 2 ở 80 Hz (sosfilt có zi) — bỏ tiếng ù, giọng người nằm trên ~85 Hz
  4. RNNoise (mạng RNN nhỏ của Xiph/Mozilla, pretrained) nếu bật và đã cài `pyrnnoise`
"""
from __future__ import annotations
import sys

import numpy as np

from .config import PreCfg, SAMPLE_RATE


class Preprocessor:
    def __init__(self, cfg: PreCfg):
        self.cfg = cfg
        self._rs = None
        self._rate = None
        from scipy.signal import butter
        self._sos = butter(2, cfg.highpass_hz, btype="highpass", fs=SAMPLE_RATE, output="sos")
        self._zi = np.zeros((self._sos.shape[0], 2))
        self._rnn = None
        if cfg.rnnoise:
            try:
                from pyrnnoise import RNNoise
                self._rnn = RNNoise(sample_rate=SAMPLE_RATE)
            except Exception as e:                       # không có thì chạy tiếp, chỉ báo
                print(f"[pre] không dùng được RNNoise ({e}); chỉ lọc thông cao", file=sys.stderr)

    def reset(self) -> None:
        self._rs, self._rate = None, None
        self._zi[:] = 0
        if self._rnn is not None:
            self._rnn.reset()

    def __call__(self, chunk: np.ndarray, rate: int) -> np.ndarray:
        """chunk float32 [n] hoặc [n, kênh] ở `rate` Hz → float32 [m] ở 16 kHz."""
        x = chunk.mean(axis=1) if chunk.ndim == 2 else chunk
        x = np.ascontiguousarray(x, dtype=np.float32)
        if rate != SAMPLE_RATE:
            if self._rs is None or self._rate != rate:
                import soxr
                self._rs, self._rate = soxr.ResampleStream(rate, SAMPLE_RATE, 1, dtype="float32"), rate
            x = self._rs.resample_chunk(x)
        if len(x) == 0:
            return x
        from scipy.signal import sosfilt
        x, self._zi = sosfilt(self._sos, x, zi=self._zi)
        x = x.astype(np.float32)
        if self._rnn is not None:
            pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)[None, :]
            frames = [f for _, f in self._rnn.denoise_chunk(pcm)]
            # RNNoise làm việc theo khung 10 ms nên có thể giữ lại vài mẫu sang lần sau
            x = (np.concatenate(frames, axis=1)[0].astype(np.float32) / 32767) if frames else np.zeros(0, np.float32)
        return x


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
