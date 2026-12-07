import queue, sys, threading, time, pathlib
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from engine.audio import drain


def test_drain_yields_silence_when_no_audio():
    """Loopback im lặng không gửi dữ liệu: vẫn phải có chunk đều đặn để dừng và chốt câu được."""
    q = queue.Queue()
    it = drain(q, 100)
    t0 = time.perf_counter()
    chunks = [next(it) for _ in range(4)]
    assert time.perf_counter() - t0 < 1.0
    for c, _ in chunks:
        assert len(c) == 1600 and not c.any()


def test_drain_passes_real_data_through():
    q = queue.Queue()
    q.put((b"abc", 1.0))
    c, t = next(drain(q, 100, convert=lambda d: np.frombuffer(d, dtype=np.uint8).astype(np.float32)))
    assert t == 1.0 and list(c) == [97, 98, 99]


def test_session_stops_quickly_on_silent_source(monkeypatch):
    import engine_server as es
    events = []
    monkeypatch.setattr(es, "emit", lambda o: events.append(o))

    class SilentSource:
        def __init__(self, *_): self.q = queue.Queue()
        def describe(self): return "thiết bị giả"
        def __iter__(self): return drain(self.q, 50)
    monkeypatch.setattr(es, "LoopbackSource", SilentSource)

    class Vad:
        def feed(self, c): return []
        def reset(self): pass
    class Asr:
        final_words = []
        def feed(self, c): return None
        def words(self): return []
        def finish(self): return ""
    class Mt:
        def translate(self, t, final=False): return ""
    cfg = es.Cfg()
    s = es.Session(cfg, Asr(), Vad(), Mt(), None, es.Glossary())
    s.start("loopback", None, True)
    time.sleep(0.8)
    assert any(e["type"] == "status" and e["state"] == "running" and e["message"] == "thiết bị giả" for e in events)
    assert any(e["type"] == "level" for e in events)       # giao diện nhận được mức âm thanh (ở đây là 0)
    t0 = time.perf_counter()
    s.stop()
    assert time.perf_counter() - t0 < 2.0, "dừng phải nhanh dù không có âm thanh"
    assert not s.running
    assert events[-1]["state"] == "idle"
