import sys, pathlib, threading
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from engine.offline import SentenceBuilder, Word, OfflineRunner
from engine.config import WhisperCfg


def words(text, t0=0.0, dt=0.3):
    return [Word(t0 + i * dt, t0 + i * dt + 0.25, " " + w) for i, w in enumerate(text.split())]


def test_sentence_spans_whisper_segments():
    """Whisper cắt giữa câu: hai segment phải gộp lại thành một câu."""
    b = SentenceBuilder()
    out = b.add(words("After early nightfall, the yellow lamps would light up here and there the squalid quarter"))
    assert out == []                                   # chưa hết câu, chưa phát
    out = b.add(words("of the brothels.", t0=5.0))
    assert len(out) == 1
    assert out[0].text.startswith("After early nightfall,") and out[0].text.endswith("brothels.")
    assert out[0].start == 0.0 and out[0].end > 5.0


def test_two_sentences_in_one_segment_and_flush():
    b = SentenceBuilder()
    out = b.add(words("This is one. And this is two? Trailing words"))
    assert [s.text for s in out] == ["This is one.", "And this is two?"]
    assert [s.text for s in b.flush()] == ["Trailing words"]
    assert b.flush() == []


def test_abbreviations_and_decimals_do_not_end_sentence():
    b = SentenceBuilder()
    out = b.add(words("Dr. Smith paid 3.5 dollars to J. Brown."))
    assert [s.text for s in out] == ["Dr. Smith paid 3.5 dollars to J. Brown."]


def test_long_pause_splits_sentence():
    b = SentenceBuilder(pause=1.5)
    out = b.add(words("so we went to the market") + words("then it started to rain", t0=10.0))
    assert [s.text for s in out] == ["so we went to the market"]
    assert [s.text for s in b.flush()] == ["then it started to rain"]


def test_long_sentence_splits_after_comma_then_hard():
    b = SentenceBuilder(max_words=20, min_split=8)
    txt = "one two three four five six seven eight nine, ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty twenty-one"
    out = b.add(words(txt))
    assert out[0].text.endswith("nine,")                # cắt sau dấu phẩy
    hard = SentenceBuilder(max_words=6).add(words("a b c d e f g h i j k l m"))
    assert [len(s.text.split()) for s in hard] == [6, 6]  # không có dấu phẩy: cắt cứng


def test_empty_and_whitespace_words_ignored():
    b = SentenceBuilder()
    assert b.add([Word(0, 1, " "), Word(1, 2, "")]) == [] and b.flush() == []


def test_runner_reports_errors_instead_of_crashing():
    ev = []
    r = OfflineRunner(WhisperCfg(), {"marian": object()}, lambda s, f: f(s), ev.append)
    r.run(1, "x.mp4", "khong-co", "marian", threading.Event())
    r.run(2, "x.mp4", "small.en", "model-chua-co", threading.Event())
    assert [e["type"] for e in ev] == ["c_error", "c_error"]
    assert "không hợp lệ" in ev[0]["message"] and "convert_mt" in ev[1]["message"]
