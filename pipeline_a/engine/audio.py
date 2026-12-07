"""Nguồn âm thanh. Mỗi nguồn là một generator trả về (chunk float32 16kHz mono, t_vào).

- WavSource: phát file wav theo thời gian thực để thử trên mọi máy.
- LoopbackSource: WASAPI loopback (Windows), thu âm thanh đang phát ra loa.
"""
from __future__ import annotations
import queue, time, wave
from math import gcd
import numpy as np
from .metrics import now


def _read_wav(path: str) -> tuple[np.ndarray, int]:
    with wave.open(path) as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    assert sw == 2, "chỉ hỗ trợ wav 16-bit"
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def _resample(x: np.ndarray, sr: int, target: int) -> np.ndarray:
    if sr == target:
        return x
    from scipy.signal import resample_poly
    g = gcd(sr, target)
    return resample_poly(x, target // g, sr // g).astype(np.float32)


class WavSource:
    def __init__(self, path: str, chunk_ms: int = 160, realtime: bool = True, tail_s: float = 1.5):
        x, sr = _read_wav(path)
        x = _resample(x, sr, 16000)
        self.x = np.concatenate([x, np.zeros(int(tail_s * 16000), dtype=np.float32)])
        self.n = int(16000 * chunk_ms / 1000)
        self.realtime = realtime

    def __iter__(self):
        t0 = now()
        for i in range(0, len(self.x), self.n):
            if self.realtime:
                wait = t0 + (i + self.n) / 16000 - now()   # chunk chỉ "đến" khi đã phát xong
                if wait > 0:
                    time.sleep(wait)
            yield self.x[i:i + self.n], now()


def drain(q: "queue.Queue", chunk_ms: int, convert=lambda data: data):
    """Biến hàng đợi thành luồng chunk đều đặn.

    WASAPI loopback KHÔNG gửi dữ liệu khi máy đang im lặng. Nếu cứ chờ `q.get()` vô hạn thì vòng lặp
    không bao giờ có cơ hội kiểm tra lệnh dừng và VAD không bao giờ thấy khoảng lặng để chốt câu.
    Vì vậy hết thời gian chờ thì phát một chunk im lặng thay thế.
    """
    n = int(16000 * chunk_ms / 1000)
    wait = chunk_ms / 1000
    while True:
        try:
            data, t = q.get(timeout=wait)
        except queue.Empty:
            yield np.zeros(n, dtype=np.float32), now()
            continue
        yield convert(data), t


class LoopbackSource:
    """WASAPI loopback qua pyaudiowpatch (pip install pyaudiowpatch soxr).

    Chọn thiết bị: mặc định là loa/tai nghe đang là thiết bị phát mặc định của Windows. Muốn chọn thiết bị
    khác, đặt biến môi trường LOOPBACK_DEVICE=<một phần tên> (xem tools/list_audio_devices.py).
    """

    def __init__(self, chunk_ms: int = 160):
        import os
        import pyaudiowpatch as pa
        import soxr
        self._pa = pa
        self.chunk_ms = chunk_ms
        self.p = pa.PyAudio()
        host = self.p.get_host_api_info_by_type(pa.paWASAPI)
        want = os.environ.get("LOOPBACK_DEVICE", "").strip().lower()
        dev = None
        if want:
            for lb in self.p.get_loopback_device_info_generator():
                if want in lb["name"].lower():
                    dev = lb
                    break
            if dev is None:
                raise RuntimeError(f"Không thấy thiết bị loopback chứa '{want}'. Chạy tools/list_audio_devices.py để xem danh sách.")
        else:
            out = self.p.get_device_info_by_index(host["defaultOutputDevice"])
            dev = out if out.get("isLoopbackDevice") else None
            if dev is None:
                for lb in self.p.get_loopback_device_info_generator():
                    if out["name"] in lb["name"]:
                        dev = lb
                        break
            if dev is None:
                raise RuntimeError(f"Không tìm thấy loopback cho thiết bị phát mặc định '{out['name']}'.")
        self.dev = dev
        self.rate = int(dev["defaultSampleRate"])
        self.ch = int(dev["maxInputChannels"])
        self.frames = int(self.rate * chunk_ms / 1000)
        self.rs = soxr.ResampleStream(self.rate, 16000, 1, dtype="float32")
        self.q: queue.Queue = queue.Queue(maxsize=200)

    def describe(self) -> str:
        return f"{self.dev['name']} ({self.rate}Hz, {self.ch} kênh)"

    def _cb(self, data, frame_count, time_info, status):
        try:
            self.q.put_nowait((data, now()))
        except queue.Full:
            pass                       # thà rơi chunk còn hơn để độ trễ tăng dần
        return (None, self._pa.paContinue)

    def _convert(self, data: bytes) -> np.ndarray:
        x = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
        if self.ch > 1:
            x = x.reshape(-1, self.ch).mean(axis=1)
        return self.rs.resample_chunk(x)

    def __iter__(self):
        s = self.p.open(format=self._pa.paInt16, channels=self.ch, rate=self.rate, input=True,
                        input_device_index=self.dev["index"], frames_per_buffer=self.frames,
                        stream_callback=self._cb)
        try:
            yield from drain(self.q, self.chunk_ms, self._convert)
        finally:
            s.stop_stream(); s.close(); self.p.terminate()
