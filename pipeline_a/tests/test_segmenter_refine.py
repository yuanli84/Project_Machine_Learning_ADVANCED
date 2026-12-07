import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from engine.config import SegCfg
from engine.segmenter import find_cut, split_all, is_end
from engine.refine import WWord, ZWord, select_words, plausible, pick_words
from engine.punct import NullPunctuator

CFG = SegCfg(right_ctx=2, min_words=3, max_words=12, min_split=4)


def W(s):
    return s.split()


def test_cut_at_sentence_end_only_with_right_context():
    assert find_cut(W("So I went to the store."), CFG) is None            # chưa nghe từ nào sau dấu chấm
    assert find_cut(W("So I went to the store. It"), CFG) is None
    assert find_cut(W("So I went to the store. It was"), CFG) == (6, "punct")


def test_short_sentence_is_not_split_off():
    assert find_cut(W("Yes. So I think that we"), CFG) is None            # "Yes." quá ngắn, để chung câu sau


def test_abbreviation_is_not_sentence_end():
    assert not is_end("Mr.") and not is_end("J.") and is_end("there.") and is_end("you?")


def test_long_sentence_cut_soft_then_conjunction_then_hard():
    s = W("we have one two three four, five six seven eight nine ten eleven twelve")
    assert find_cut(s, CFG) == (6, "comma")
    s = W("we have one two three four five six seven and eight nine ten eleven twelve")
    assert find_cut(s, CFG) == (9, "conj")                                # cắt TRƯỚC từ nối
    s = W("a b c d e f g h i j k l m n o p")
    n, reason = find_cut(s, CFG)
    assert reason == "hard" and 4 <= n <= len(s) - CFG.right_ctx


def test_split_all_at_pause():
    s = W("I went home. It was late. Then I slept")
    assert split_all(s, CFG) == [(3, "punct"), (3, "punct"), (3, "pause")]
    assert sum(n for n, _ in split_all(W("hello there"), CFG)) == 2
    # mảnh cuối quá ngắn thì gộp
    assert split_all(W("I went home today. Yes."), CFG) == [(5, "pause")]


def test_null_punctuator_capitalises():
    assert NullPunctuator().punctuate(["so", "i", "think", "i'm", "ok"]) == ["So", "I", "think", "I'm", "ok"]


def ww(text, start, end):
    return WWord(" " + text, start, end)


def test_select_words_by_alignment_ignores_neighbour_words():
    # Đoạn âm thanh có đuôi câu trước ("them") và đầu câu sau ("the first"), điểm cắt ước lượng lệch.
    words = [ww("them", 0.0, 0.3), ww("and", 0.3, 0.5), ww("most", 0.5, 0.8), ww("teams", 0.8, 1.1),
             ww("spend", 1.1, 1.4), ww("time.", 1.4, 1.8), ww("The", 1.9, 2.0), ww("first", 2.0, 2.3)]
    ctx = ([ZWord("them,", -1)] + [ZWord(w, 0) for w in ["And", "most", "teams", "spend", "time."]]
           + [ZWord("the", 1), ZWord("first", 1)])
    got = select_words(words, ctx, a=0.45, b=2.05)          # cắt quá muộn ở đầu, quá muộn ở cuối
    assert "".join(w.text for w in got).split() == ["and", "most", "teams", "spend", "time."]


def test_select_words_keeps_words_zipformer_missed():
    words = [ww("After", 0.4, 0.7), ww("early", 0.7, 1.0), ww("nightfall", 1.0, 1.6), ww("the", 1.6, 1.8),
             ww("yellow", 1.8, 2.1), ww("lamps", 2.1, 2.5)]
    ctx = [ZWord("the", 0), ZWord("yellow", 0), ZWord("lamps", 0)]   # Zipformer bỏ sót 3 từ đầu
    got = select_words(words, ctx, a=0.4, b=2.6)
    assert len(got) == 6


def test_select_words_handles_split_compounds():
    words = [ww("a", 0.0, 0.2), ww("baseline", 0.2, 0.7), ww("model", 0.7, 1.0)]
    ctx = [ZWord("a", 0), ZWord("base", 0), ZWord("line", 0), ZWord("model", 0)]
    assert len(select_words(words, ctx, 0, 1)) == 3


def test_pick_words_drops_zero_length_and_outside():
    words = [WWord(" We", 0.0, 0.0), WWord(" and", 0.3, 0.5), WWord(" late", 2.9, 3.2)]
    assert [w.text for w in pick_words(words, 0.2, 3.0)] == [" and"]


def test_plausible_rejects_hallucination():
    assert plausible("They cannot explain.", "they cannot explain")
    assert not plausible("", "they cannot explain")
    assert not plausible("thank you " * 10, "yes")
