"""Chạy cả Pipeline A trên samples/test_long.wav (không giả lập thời gian thực, không Whisper).
Bỏ qua nếu chưa tải model (python tools/download_models.py && python tools/convert_mt.py)."""
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine.config import Cfg  # noqa: E402

cfg = Cfg()
need = [cfg.vad.model, cfg.asr.dir / "tokens.txt", cfg.mt.ct2_dir / "model.bin"]
pytestmark = pytest.mark.skipif(not all(p.exists() for p in need), reason="chưa tải model")


def test_end_to_end_without_whisper():
    from engine.pipeline import LivePipeline
    from engine.capture import WavSource
    cfg.whisper.model = "off"
    events = []
    pipe = LivePipeline(cfg, events.append, lambda *a: None)
    pipe.set_glossary([{"from": "PyTorch", "to": "PyTorch"}, {"from": "GitHub", "to": "GitHub"}])
    pipe.run(WavSource(ROOT / "samples" / "test_long.wav", cfg.capture, realtime=False), threading.Event())

    finals = [e for e in events if e["type"] == "final"]
    assert len(finals) >= 4                                   # 5 câu trong file mẫu
    assert all(not e["provisional"] for e in finals)          # không Whisper → bản chốt là bản cuối
    assert [e["utt"] for e in finals] == sorted(e["utt"] for e in finals)
    text = " ".join(e["src"] for e in finals)
    assert "PyTorch" in text and "GitHub" in text             # hotwords + sửa lỗi nghe nhầm
    assert any(e["type"] == "metrics" for e in events)
