"""Test pipeline và phiên đọc màn hình bằng OCR/dịch giả (không cần model)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from engine.config import Cfg
from engine.ocr import TextLine
from engine.pipeline import ImagePipeline, ScreenSession, StaticText, crop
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


def test_static_text_drops_logo_but_keeps_changing_subtitles():
    """Logo "AnDinh" luôn trên màn hình, phụ đề đổi câu mỗi 3 giây, đọc 2 lần mỗi giây trong 40 giây."""
    st = StaticText(after=10.0)
    subs_dropped, logo_dropped_at = set(), None
    for i in range(80):
        now = i * 0.5
        sub = f"subtitle number {int(now // 3)} is on screen"
        static = st.update([sub, "AnDinh"], now)
        if "andinh" in static and logo_dropped_at is None:
            logo_dropped_at = now
        subs_dropped |= {s for s in static if s.startswith("subtitle")}
    assert logo_dropped_at == 10.0          # sau đúng 10 giây liên tục thì logo bị coi là chữ nền
    assert not subs_dropped                 # không câu phụ đề nào bị bỏ


def test_static_text_tolerates_one_missed_read_and_is_off_when_zero():
    st = StaticText(after=2.0, gap=1.5)
    for now, seen in [(0, True), (0.5, True), (1.0, False), (1.5, True), (2.0, True)]:
        st.update(["Channel Name"] if seen else [], now)
    assert "channel name" in st.static      # đọc sót một khung vẫn tính là liên tục
    assert StaticText(after=0).update(["x y z"], 100.0) == set()


def test_process_skips_static_lines():
    lines = [TextLine(10, 20, 300, 50, "What is our search for our generation,", 0.95),
             TextLine(10, 200, 120, 230, "AnDinh", 0.95)]
    pipe, _ = make({3: lines})
    all_text = " ".join(b.en for b in pipe.process(frame(3)).blocks)
    kept = " ".join(b.en for b in pipe.process(frame(3), skip={"andinh"}).blocks)
    assert "AnDinh" in all_text and "AnDinh" not in kept and "generation" in kept


def test_default_static_after_is_4s_and_shown_subtitle_is_not_lost():
    """Với ngưỡng mặc định 4 giây: logo bị bỏ sau 4 giây; câu phụ đề vẫn được dịch ở lần đọc đầu tiên."""
    cfg = Cfg()
    assert cfg.screen.static_after == 4.0
    st = StaticText(cfg.screen.static_after)
    logo_at = None
    for i in range(20):
        now = i * 0.5
        if "tedxtandinh" in st.update(["TEDxTanDinh", f"line {int(now // 3)} of the talk"], now) and logo_at is None:
            logo_at = now
    assert logo_at == 4.0
    assert not {s for s in st.static if s.startswith("line")}


def test_short_text_flashing_in_and_out_is_background_even_with_ocr_variants():
    """Camera đổi góc: logo chỉ lọt vào khung khoảng 1 giây sau mỗi 8 giây, mỗi lần OCR đọc một kiểu khác."""
    st = StaticText.from_cfg(Cfg().screen)
    variants = ["DXTanDinh", "TanDinh", "AnDinh", "TEDxTanDinh", "DXTanDinh", "AnDinh"]
    seen_static_at = None
    for i in range(0, 120):                       # 60 giây, đọc 2 lần mỗi giây
        now = i * 0.5
        texts = [f"sentence number {i // 6} of the talk"]            # phụ đề đổi câu mỗi 3 giây
        k = int(now // 8)
        if now % 8 < 1.0 and k < len(variants):
            texts.append(variants[k])
        if i in (20, 80):
            texts.append("Thank you.")                                  # câu ngắn có thật, chỉ 2 lần
        st.update(texts, now)
        if seen_static_at is None and st.is_static("TanDinh"):
            seen_static_at = now
    assert seen_static_at is not None and seen_static_at <= 17.0   # lần thứ ba lọt vào khung là bị coi là chữ nền
    for v in set(variants):
        assert st.is_static(v), v                                   # mọi cách đọc đều bị bỏ
    assert not st.is_static("Thank you.")
    assert not any(st.is_static(f"sentence number {n} of the talk") for n in range(20))


def test_screen_session_drops_flashing_logo_from_translation():
    """Chạy qua ScreenSession thật: sau khi logo lọt vào khung lần thứ ba, bản dịch không còn chữ logo."""
    import engine.pipeline as P
    table, frames = {}, []
    for n in range(8):
        code = 10 + n
        lines = [TextLine(10, 20, 400, 50, f"Subtitle sentence number {n} here", 0.95)]
        if n % 2 == 0:
            lines.append(TextLine(10, 300, 120, 330, "DXTanDinh", 0.95))
        table[code] = lines
        frames.append(code)
    pipe, _ = make(table)
    out = []
    sess = ScreenSession(pipe.cfg, pipe, grab=lambda: None, on_result=lambda r, s: out.append(r))
    clock = [0.0]
    P.time.monotonic, real = (lambda: clock[0]), P.time.monotonic
    try:
        for code in frames:
            clock[0] += 3.0                         # mỗi câu 3 giây, logo lọt vào ở câu 0, 2, 4, 6
            sess.gate.should_run = lambda img: True
            sess.step(frame(code))
    finally:
        P.time.monotonic = real
    texts = [" ".join(b.en for b in r.blocks) for r in out]
    assert "DXTanDinh" in texts[0]                  # lần đầu chưa biết là chữ nền
    assert all("DXTanDinh" not in x for x in texts[5:])
    assert all("Subtitle sentence" in x for x in texts)
