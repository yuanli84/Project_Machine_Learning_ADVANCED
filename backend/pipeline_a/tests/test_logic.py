"""Unit test cho các khâu thuần logic của Pipeline A (không cần model): wait-k, Stabilizer, tách câu, sửa lỗi nghe nhầm."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.config import PolicyCfg, CorrectCfg, ContextCfg
from engine.policy import WaitK
from engine.stabilizer import Stabilizer, common_prefix
from engine.segmenter import complete_sentences, split_like, map_boundary
from engine.correct import Corrector, phonetic_key
from engine.context import ContextManager


# ---------------------------------------------------------------- wait-k
def test_waitk_waits_k_words_then_every_step():
    p = WaitK(PolicyCfg(k=4, step=2, hold_last=1))
    assert not p.should_translate(3)
    assert p.should_translate(4)          # đủ k từ: dịch lần đầu
    assert not p.should_translate(5)      # mới thêm 1 từ < step
    assert p.should_translate(6)
    p.reset()
    assert p.should_translate(4)


def test_waitk_hold_last_and_budget():
    p = WaitK(PolicyCfg(k=3, hold_last=1, vi_per_en=1.0))
    assert p.visible("a b c d".split()) == ["a", "b", "c"]
    assert p.visible(["a"]) == []
    assert p.budget(2) == 0               # chưa đủ k
    assert p.budget(3) == 1               # n − k + 1
    assert p.budget(6) == 4


# ---------------------------------------------------------------- Stabilizer
def test_common_prefix():
    assert common_prefix([["a", "b", "c"], ["a", "b", "x"]]) == ["a", "b"]
    assert common_prefix([]) == []


def test_stabilizer_needs_agreement_and_never_shrinks():
    s = Stabilizer(agree=2)
    assert s.update("Hôm nay tôi".split()) == ("", "Hôm nay tôi")              # mới một bản: chưa khoá gì
    assert s.update("Hôm nay tôi muốn".split()) == ("Hôm nay tôi", "muốn")      # hai bản giống "Hôm nay tôi"
    stable, tail = s.update("Ngày nay chúng ta".split())                        # model đổi ý ở đầu câu
    assert stable == "Hôm nay tôi"                                              # phần đã khoá giữ nguyên
    assert s.update("Hôm nay tôi muốn nói".split())[0] == "Hôm nay tôi"         # 2 bản cuối không giống nhau


def test_stabilizer_agree_1_trusts_latest():
    s = Stabilizer(agree=1)
    assert s.update(["a", "b"]) == ("a b", "")


# ---------------------------------------------------------------- tách câu / gióng Whisper
def test_complete_sentences_margin():
    w = "Hello everyone. Today we will talk".split()
    assert complete_sentences(w, margin=2) == [2]
    assert complete_sentences("Hello everyone. Today".split(), margin=2) == []   # dấu chấm còn ở sát mép phải
    assert complete_sentences("Hello. Hi.".split(), margin=0) == [1, 2]


def test_map_boundary():
    a = "hullo every one and welcome".split()
    b = "Hello everyone, and welcome".split()
    assert map_boundary(a, b, 3) == 2          # ranh giới trước "and" → trước "and" bên Whisper


def test_split_like_follows_asr_sentences():
    asr = ["Hullo every one.", "We will talk about nero networks."]
    wh = "Hello everyone. We will talk about neural networks."
    assert split_like(asr, wh) == ["Hello everyone.", "We will talk about neural networks."]


def test_split_like_single_and_empty():
    assert split_like(["anything"], " Hi there. ") == ["Hi there."]
    parts = split_like(["a b c.", "d e."], "")
    assert parts == ["", ""]


# ---------------------------------------------------------------- sửa lỗi nghe nhầm
COMMON = {"pie", "torch", "get", "hub", "a", "model", "makes", "until", "small", "react", "to", "i", "we", "use",
          "and", "data", "the", "zoom", "unity", "you", "tube", "open", "error", "becomes"}


def make_corrector():
    c = Corrector(CorrectCfg(), COMMON)
    c.set_terms([{"from": t, "to": t} for t in ("PyTorch", "GitHub", "macOS", "Unity", "Zoom", "React", "YouTube")]
                + [{"from": "AI model", "to": "mô hình AI"}, {"from": "học máy", "to": "học máy"}])
    return c


def test_phonetic_key_same_for_mishearing():
    assert phonetic_key("pie torch") == phonetic_key("PyTorch")


def test_corrector_fixes_split_rare_terms():
    c = make_corrector()
    assert c.correct("we use pie torch and get hub data.") == "we use PyTorch and GitHub data."
    assert c.correct("open you tube") == "open YouTube"


def test_corrector_leaves_common_words():
    c = make_corrector()
    s = "a model makes a prediction until the error becomes small"
    assert c.correct(s) == s                                     # không thành "AI model macOS ... Unity ... Zoom"
    assert c.correct("I react to this") == "I react to this"     # "react" động từ, không phải React


def test_hotwords_only_rare_terms():
    c = make_corrector()
    assert "PYTORCH" in c.hotwords and "PY TORCH" in c.hotwords
    assert "ZOOM" not in c.hotwords and "UNITY" not in c.hotwords


# ---------------------------------------------------------------- Context Manager
def test_context_prompt_and_concat():
    ctx = ContextManager(ContextCfg(size=3, mt_mode="concat"))
    assert ctx.translate("Hi.", lambda s: "X") == "X"           # chưa có câu trước
    ctx.add("I bought a car.", "Tôi đã mua một chiếc xe.")
    fake = {"I bought a car. It is red.": "Tôi đã mua một chiếc xe. Nó màu đỏ.", "It is red.": "Đó là màu đỏ."}
    assert ctx.translate("It is red.", fake.get) == "Nó màu đỏ."
    assert "I bought a car." in ctx.whisper_prompt()


# ---------------------------------------------------------------- tối ưu pipeline
from engine.segmenter import trim_edges
from engine.config import Cfg


def test_trim_edges_drops_overlap_words_only_when_sure():
    assert trim_edges("ends. Whisper listens to it.", "Whisper listens to it") == "Whisper listens to it."
    assert trim_edges("Today I want to go.", "To day, I want to go") == "Today I want to go."     # đầu không khớp: giữ
    assert trim_edges("We go home. Then", "We go home.") == "We go home."
    assert trim_edges("", "abc") == ""


def test_thread_budget_never_oversubscribes():
    c = Cfg()
    for n in (2, 4, 8, 16):
        c.split_threads(n)
        assert c.asr.threads + c.mt.threads + c.whisper.threads <= max(n, 3)
        assert min(c.asr.threads, c.mt.threads, c.whisper.threads) >= 1


def test_whisper_prompt_has_briefing_keywords_first():
    from engine.config import ContextCfg
    c = ContextManager(ContextCfg())
    c.add("We talked about revenue.", "Chúng tôi nói về doanh thu.")
    assert c.whisper_prompt() == "We talked about revenue."          # chưa có từ khoá thì như cũ
    c.set_keywords(["PyTorch", " ARR ", ""])
    p = c.whisper_prompt()
    assert p.startswith("Glossary: PyTorch, ARR.")                   # từ khoá đứng trước câu trước đó
    assert p.endswith("We talked about revenue.")
    c.clear()                                                         # bắt đầu phiên nghe mới không làm mất từ khoá
    assert c.whisper_prompt() == "Glossary: PyTorch, ARR."


def test_briefing_keywords_are_capped():
    from engine.config import ContextCfg
    c = ContextManager(ContextCfg())
    c.set_keywords([f"term{i:03d}" for i in range(200)])
    assert len(c.keywords_prompt()) <= 300
    assert c.keywords_prompt().startswith("Glossary: term000, term001")
