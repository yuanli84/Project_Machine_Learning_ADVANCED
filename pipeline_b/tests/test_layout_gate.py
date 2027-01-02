import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from engine.config import LayoutCfg, GateCfg
from engine.gate import FrameGate
from engine.layout import english_like, group, join_lines, merge_same_line, normalize_case, split_sentences
from engine.ocr import TextLine, clean


def L(x0, y0, x1, y1, t, s=0.95):
    return TextLine(x0, y0, x1, y1, t, s)


def test_two_subtitle_lines_become_one_block():
    lines = [L(300, 560, 980, 600, "So I want to talk to you today about"),
             L(260, 615, 1020, 655, "machine learning and the future of work.")]
    blocks = group(lines, LayoutCfg())
    assert len(blocks) == 1
    assert blocks[0].text == "So I want to talk to you today about machine learning and the future of work."
    assert blocks[0].box == (260, 560, 1020, 655)


def test_fragments_on_same_line_are_merged_in_order():
    lines = [L(500, 100, 700, 130, "world of"), L(100, 102, 480, 131, "Hello to the"), L(720, 99, 800, 129, "AI")]
    out = merge_same_line(lines, LayoutCfg())
    assert len(out) == 1 and out[0].text == "Hello to the world of AI"


def test_far_apart_text_stays_separate():
    lines = [L(50, 40, 300, 70, "File Edit View"),            # menu ở trên
             L(400, 500, 900, 540, "Press any key to continue")]  # câu ở giữa màn hình
    blocks = group(lines, LayoutCfg())
    assert [b.text for b in blocks] == ["File Edit View", "Press any key to continue"]


def test_different_font_size_not_merged():
    lines = [L(100, 100, 700, 180, "BIG TITLE"), L(100, 190, 600, 215, "small caption under the title")]
    assert len(group(lines, LayoutCfg())) == 2


def test_junk_blocks_dropped():
    lines = [L(10, 10, 30, 30, "1"), L(100, 300, 500, 330, "Real sentence here")]
    assert [b.text for b in group(lines, LayoutCfg())] == ["Real sentence here"]


def test_hyphenated_words_are_joined():
    assert join_lines(["we need better transla-", "tion tools"]) == "we need better translation tools"
    assert join_lines(["a well-", "Known fact"]) == "a well- Known fact"


def test_normalize_case():
    assert normalize_case("SO I HAD TO FIND A WAY OF SOLVING THIS PROBLEM.") == "So I had to find a way of solving this problem."
    assert normalize_case("I WORK AT NASA. IT IS FUN") == "I work at NASA. It is fun"
    assert normalize_case("Normal sentence with NASA") == "Normal sentence with NASA"


def test_split_long_paragraph():
    long = "First sentence is here. " * 20 + "Last one."
    parts = split_sentences(long.strip(), 30)
    assert len(parts) == 21 and parts[-1] == "Last one."
    assert split_sentences("Short one. Another.", 30) == ["Short one. Another."]


def test_clean_ocr_text():
    assert clean("|  think，so") == "I think,so"
    assert clean("hello 中文 world") == "hello world"


def test_gate_skips_static_frames():
    g = FrameGate(GateCfg(threshold=1.5, force_every=5))
    a = np.full((200, 320, 3), 100, np.uint8)
    assert g.should_run(a)                   # khung đầu luôn chạy
    assert not g.should_run(a.copy())        # không đổi
    b = a.copy(); b[150:190, 20:300] = 255    # phụ đề xuất hiện
    assert g.should_run(b)
    runs = sum(g.should_run(b) for _ in range(10))
    assert runs == 2                         # không đổi: chỉ chạy lại định kỳ mỗi 5 khung


def test_english_like_keeps_english_and_drops_vietnamese_and_noise():
    assert english_like("In terror, all the soldiers, the servants,")
    assert english_like("I love the café downtown.")          # một chữ có dấu trong từ mượn vẫn giữ
    assert english_like("Yes.")
    assert not english_like("Ngui giúp vic dang chqy góc phân Everv, Bác si")   # chữ tiếng Việt bị đọc sai
    assert not english_like("11 N")                            # số lượt thích, không có từ nào


def test_line_barely_touching_subtitle_is_not_merged():
    cfg = LayoutCfg()
    sub1 = L(205, 86, 761, 119, "In terror, all the soldiers, the servants,")
    sub2 = L(197, 123, 771, 163, "the maid were running in every corner,")
    side = L(0, 166, 210, 190, "on I Huu Tri Nguyen I TI")      # lệch sang trái, chỉ chạm mép phụ đề
    blocks = group([sub1, sub2, side], cfg)
    assert len(blocks) == 2
    assert blocks[0].text.startswith("In terror") and "Huu" not in blocks[0].text
