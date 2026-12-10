"""Khâu 1. Thu âm thanh: chia luồng âm thanh thành từng khúc (chunk) 100–160 ms.

Hai nguồn, cùng một giao diện: lặp `for chunk, rate in source:` nhận `float32 [n, kênh]` và tần số lấy mẫu.

- LoopbackSource: "nghe trộm" đúng thứ đang phát ra loa (WASAPI loopback trên Windows, monitor của PulseAudio trên
  Linux) qua thư viện `soundcard`. Thu toàn hệ thống: mọi app đang phát tiếng đều vào đây (thu riêng từng app cần
  API Process Loopback của Windows 10 2004+, chưa làm).
- WavSource: đọc file âm thanh, có thể giả lập thời gian thực (ngủ đúng bằng độ dài mỗi chunk) để đo trễ như thật.

Vì sao chunk 100–160 ms: nhỏ hơn thì Python tốn nhiều vòng lặp cho rất ít âm thanh; lớn hơn thì mọi khâu sau phải đợi
lâu hơn mới có dữ liệu (trễ tăng đúng bằng độ dài chunk).
"""
from __future__ import annotations
import sys
import threading
import time
from pathlib import Path
from typing import Iterator

import numpy as np

from .config import CaptureCfg


def _com_init_this_thread() -> bool:
    """COM (soundcard dùng để gọi WASAPI) được khởi tạo THEO TỪNG LUỒNG, không theo tiến trình: thư viện
    soundcard chỉ tự làm việc này một lần, trên luồng đầu tiên nó được dùng (lúc `import soundcard` chạy thật,
    không phải từ cache). Mỗi lần bấm "Bắt đầu dịch" lại tạo một luồng thu âm MỚI (xem pipeline.py: _capture_loop)
    → từ lần dịch thứ hai, module đã nằm trong cache nên không tự khởi tạo lại, luồng mới chưa có COM, gọi WASAPI
    sẽ lỗi "Error 0x800401f0" (CO_E_NOTINITIALIZED). Phải gọi SAU khi `import soundcard` đã chạy xong (không phải
    trước): soundcard tự khởi tạo COM ở lần import đầu và không chịu được việc COM đã được ai khác khởi tạo trước.
    Trả về True nếu chính luồng này vừa khởi tạo (cần CoUninitialize khi xong)."""
    if sys.platform != "win32":
        return False
    import ctypes
    hr = ctypes.windll.ole32.CoInitializeEx(None, 0)  # 0 = COINIT_MULTITHREADED, giống soundcard tự làm
    return hr == 0                                     # S_OK: của mình; S_FALSE/RPC_E_CHANGED_MODE: đã có sẵn, không sở hữu


def _numpy2_compat_for_soundcard() -> None:
    """soundcard cũ gọi numpy.fromstring (chế độ nhị phân), numpy 2 đã bỏ; thay bằng frombuffer cho tương thích."""
    if getattr(np, "_fromstring_patched", False):
        return
    orig = np.fromstring

    def fromstring(s, dtype=float, count=-1, sep="", **kw):
        if sep == "":
            return np.frombuffer(s, dtype=dtype, count=count).copy()
        return orig(s, dtype=dtype, count=count, sep=sep, **kw)

    np.fromstring = fromstring
    np._fromstring_patched = True


def list_speakers() -> list[str]:
    import soundcard as sc
    return [s.name for s in sc.all_speakers()]


class LoopbackSource:
    def __init__(self, cfg: CaptureCfg):
        self.cfg = cfg
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def __iter__(self) -> Iterator[tuple[np.ndarray, int]]:
        _numpy2_compat_for_soundcard()
        import soundcard as sc          # lần import thật (đầu tiên trong tiến trình) tự khởi tạo COM cho luồng này
        owns_com = _com_init_this_thread()   # các luồng sau (import chỉ lấy từ cache): tự khởi tạo COM lấy
        try:
            spk = sc.default_speaker()
            if self.cfg.speaker:
                spk = next(s for s in sc.all_speakers() if self.cfg.speaker.lower() in s.name.lower())
            # "Micro" loopback = chính cái loa đó, nhìn từ phía thu âm.
            mic = sc.get_microphone(id=str(spk.name), include_loopback=True)
            rate = self.cfg.device_rate
            n = rate * self.cfg.chunk_ms // 1000
            with mic.recorder(samplerate=rate, blocksize=n) as rec:
                while not self._stop.is_set():
                    data = rec.record(numframes=n)            # chặn cho tới khi đủ n mẫu
                    yield np.asarray(data, dtype=np.float32), rate
        finally:
            if owns_com:
                import ctypes
                ctypes.windll.ole32.CoUninitialize()


class WavSource:
    def __init__(self, path: str | Path, cfg: CaptureCfg, realtime: bool = True):
        self.path, self.cfg, self.realtime = Path(path), cfg, realtime
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def __iter__(self) -> Iterator[tuple[np.ndarray, int]]:
        import soundfile as sf
        data, rate = sf.read(str(self.path), dtype="float32", always_2d=True)
        n = rate * self.cfg.chunk_ms // 1000
        t0 = time.perf_counter()
        for i, start in enumerate(range(0, len(data), n)):
            if self._stop.is_set():
                return
            if self.realtime:                              # khúc thứ i chỉ "có" sau (i+1)·chunk_ms
                wait = t0 + (i + 1) * self.cfg.chunk_ms / 1000 - time.perf_counter()
                if wait > 0:
                    time.sleep(wait)
            yield data[start:start + n], rate
        # thêm 1,5 s im lặng ở cuối để VAD thấy "hết câu" và chốt câu cuối cùng
        tail = np.zeros((n, data.shape[1]), np.float32)
        for _ in range(int(1500 / self.cfg.chunk_ms)):
            if self._stop.is_set():
                return
            if self.realtime:
                time.sleep(self.cfg.chunk_ms / 1000)
            yield tail, rate
