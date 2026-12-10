"""Test pipeline và phiên đọc màn hình bằng OCR/dịch giả (không cần model)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from engine.config import Cfg
from engine.ocr import TextLine
from engine.pipeline import ImagePipeline, ScreenSession, crop
from engine.translate import CachedTranslator
from engine.glossary import Glossary


class FakeMt:
    def __init__(self):
        self.calls = 0

    def translate(self, text):
        self.calls += 1
        return f"VI({text})"

    def translate_batch(self, texts):
        return [self.translate(t) for t in texts]


class FakeOcr:
    """Đọc 'chữ' từ một dict gắn vào ảnh: ảnh mang thuộc tính lines qua bảng tra theo giá trị pixel góc."""
    def __init__(self, table):
        self.table = table
        self.calls = 0

    def __call__(self, img):
        self.calls += 1
        return list(self.table.get(int(img[0, 0, 0]), []))


def frame(code: int, h=400, w=640):
    a = np.zeros((h, w, 3), np.uint8)
    a[:, :, :] = code
    return a


def make(table, cfg=None):
    cfg = cfg or Cfg()
    mt = FakeMt()
    return ImagePipeline(cfg, FakeOcr(table), CachedTranslator(mt, cfg.mt), Glossary()), mt


def test_process_returns_blocks_in_original_coordinates():
    lines = [TextLine(10, 20, 200, 50, "Hello there friend", 0.9)]
    pipe, _ = make({7: lines})
    r = pipe.process(frame(7), region=(0.5, 0.5, 1.0, 1.0))
    assert r.w == 640 and r.h == 400
    b = r.blocks[0]
    assert b.box == (330, 220, 520, 250)       # cộng lại phần bị cắt (320, 200)
    assert b.vi == "VI(Hello there friend)"


def test_crop_region():
    img, dx, dy = crop(frame(1, 100, 200), (0.0, 0.5, 1.0, 1.0))
    assert img.shape[:2] == (50, 200) and (dx, dy) == (0, 50)


def test_cache_and_fuzzy_reuse():
    pipe, mt = make({1: [TextLine(0, 0, 300, 30, "Welcome to the machine learning course", 0.9)],
                     2: [TextLine(0, 0, 300, 30, "Welcome to the machine leaming course", 0.9)]})   # OCR lệch 2 ký tự
    a = pipe.process(frame(1)).blocks[0].vi
    b = pipe.process(frame(2)).blocks[0].vi
    assert a == b and mt.calls == 1            # không dịch lại, bản dịch trên màn hình không nhảy


def test_uppercase_is_normalized_before_translation():
    pipe, _ = make({3: [TextLine(0, 0, 300, 30, "I HAD TO FIND A WAY", 0.9)]})
    assert pipe.process(frame(3)).blocks[0].en == "I had to find a way"


def test_glossary_applied():
    pipe, _ = make({4: [TextLine(0, 0, 300, 30, "We love Spotify a lot", 0.9)]})
    pipe.glossary.set_entries([{"from": "Spotify", "to": "Spotify"}])
    vi = pipe.process(frame(4)).blocks[0].vi
    assert "Spotify" in vi


def test_screen_session_emits_only_on_change_and_clears():
    sub = [TextLine(10, 300, 400, 330, "First subtitle line here", 0.9)]
    sub2 = [TextLine(10, 300, 400, 330, "Second subtitle line now", 0.9)]
    cfg = Cfg()
    cfg.screen.clear_after = 2
    cfg.gate.force_every = 100
    pipe, _ = make({10: sub, 80: sub2, 160: []}, cfg)
    got = []
    s = ScreenSession(cfg, pipe, grab=lambda: None, on_result=lambda r, seq: got.append((seq, [b.en for b in r.blocks])),
                      region=None)
    # khung giống hệt nhau thì cổng bỏ qua (không OCR); khung đổi màu = khung mới
    for code in [10, 10, 10, 80, 80, 160, 160, 160]:
        s.step(frame(code))
    # phụ đề biến mất, màn hình đứng yên: cổng chỉ OCR khung 160 một lần, nhưng 2 khung trống liên tiếp vẫn xoá phụ đề
    assert got == [(1, ["First subtitle line here"]), (2, ["Second subtitle line now"]), (3, [])]
    assert s.stats["ocr_runs"] == 3
