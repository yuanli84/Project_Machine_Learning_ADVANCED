"""Kiểm tra Engine với các model giả: tách câu khi nói liên tục, thứ tự sự kiện, cắt âm thanh cho Whisper."""
import sys, pathlib, time
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from engine.config import Cfg
from engine.asr import AsrWord
from engine.pipeline import Engine

SR = 16000
CHUNK = 2560   # 160 ms


class FakeAsr:
    """Mỗi từ (chữ, giây bắt đầu) "được nhận ra" sau lag giây, như Zipformer streaming greedy."""

    def __init__(self, words, lag=0.38):
        self.all, self.lag, self.t = words, lag, 0.0
        self.final_words, self._last = [], ""

    def words(self):
        return [AsrWord(w, s + self.lag) for w, s in self.all if s + self.lag <= self.t]

    def feed(self, chunk):
        self.t += len(chunk) / SR
        text = " ".join(w.text for w in self.words())
        if text and text != self._last:
            self._last = text
            return text
        return None

    def finish(self):
        self.final_words = [AsrWord(w, s + self.lag) for w, s in self.all if s <= self.t]
        self.all = [x for x in self.all if x[0] not in {w.text for w in self.final_words}]
        self.t, self._last = 0.0, ""
        return " ".join(w.text for w in self.final_words)


class FakeVad:
    def __init__(self, speech):           # speech: list (bắt đầu, kết thúc) giây
        self.speech, self.t, self.on = speech, 0.0, False

    def feed(self, chunk):
        self.t += len(chunk) / SR
        now_on = any(a <= self.t < b + 0.4 for a, b in self.speech)   # "end" sau 400 ms im lặng
        ev = []
        if now_on and not self.on:
            ev.append("start")
        if self.on and not now_on:
            ev.append("end")
        self.on = now_on
        return ev

    def reset(self):
        pass


class FakePunct:
    """Thêm dấu chấm sau các từ được chỉ định, viết hoa chữ đầu."""

    def __init__(self, ends):
        self.ends = ends

    def punctuate(self, words):
        out = [w + "." if w in self.ends else w for w in words]
        if out:
            out[0] = out[0][:1].upper() + out[0][1:]
        return out


class FakeMt:
    def translate(self, text, final=False, prefix=""):
        time.sleep(0.005)
        return f"VI[{text}]"


class FakeRefiner:
    enabled = True

    def __init__(self):
        self.calls = []

    def refine(self, audio, fallback, prompt="", inner=None, ctx=None):
        self.calls.append((len(audio), inner, ctx, fallback))
        time.sleep(0.05)
        return fallback.replace("teh", "the")          # "sửa lỗi nghe nhầm"


def run(words, speech, ends, total_s, refiner=None):
    cfg = Cfg()
    events = []
    eng = Engine(cfg, FakeAsr(words), FakeVad(speech), FakeMt(), events.append,
                 punct=FakePunct(ends), refiner=refiner)
    for _ in range(int(total_s * SR / CHUNK)):
        eng.push(np.full(CHUNK, 0.1, np.float32), time.perf_counter())
    eng.close()
    return events


# Hai câu nói liền, không có khoảng lặng nào ở giữa (VAD chỉ báo dừng ở cuối).
TEXT = "so i went to teh store yesterday afternoon then i bought some milk and bread for dinner"
WORDS = [(w, 0.5 + 0.3 * i) for i, w in enumerate(TEXT.split())]
END_T = WORDS[-1][1] + 0.3


def test_continuous_speech_is_split_into_sentences():
    ev = run(WORDS, [(0.4, END_T)], {"afternoon", "dinner"}, END_T + 2)
    finals = [e for e in ev if e.type == "final" and not e.provisional]
    assert [e.src for e in finals] == ["So i went to teh store yesterday afternoon.",
                                       "Then i bought some milk and bread for dinner."]
    assert finals[0].reason == "punct" and finals[1].reason == "pause"
    # câu đầu được chốt TRƯỚC khi người nói dừng
    t_end = next(e.t for e in ev if e.type == "final" and e.utt == 1)
    assert finals[0].t < t_end


def test_drafts_never_follow_their_final_and_ids_increase():
    ev = run(WORDS, [(0.4, END_T)], {"afternoon", "dinner"}, END_T + 2, refiner=FakeRefiner())
    done = set()
    for e in ev:
        if e.type == "draft":
            assert e.utt not in done, "bản tạm đến sau bản chốt"
        if e.type == "final":
            done.add(e.utt)
    utts = [e.utt for e in ev if e.type == "final" and not e.provisional]
    assert utts == sorted(utts) == [0, 1]


def test_whisper_pass_replaces_provisional_and_gets_contiguous_audio():
    ref = FakeRefiner()
    ev = run(WORDS, [(0.4, END_T)], {"afternoon", "dinner"}, END_T + 2, refiner=ref)
    f0 = [e for e in ev if e.type == "final" and e.utt == 0]
    assert [e.provisional for e in f0] == [True, False]            # bản tạm thời trước, bản Whisper sau
    assert "teh" in f0[0].src and f0[1].src == "So i went to the store yesterday afternoon."
    assert f0[1].asr == f0[0].src                                   # vẫn giữ bản Zipformer để so sánh
    # Vùng của câu trong ngữ cảnh gióng hàng đúng bằng các từ của câu.
    (_, in0, ctx0, fb0), (_, in1, ctx1, fb1) = ref.calls
    assert [z.text for z in ctx0 if z.region == 0] == fb0.split()
    assert [z.text for z in ctx1 if z.region == 0] == fb1.split()
    assert any(z.region == 1 for z in ctx0)                         # có đầu câu sau trong phần đệm
    assert in0[1] > in0[0] and in1[1] > in1[0]
    # Câu 1 bắt đầu gần "then" (0,5 + 0,3*8 = 2,9 s); phần đệm 0,4 s nên inner[0] ~ 0,4
    assert abs(in1[0] - 0.4) < 0.05


def test_pause_splits_and_silence_produces_nothing():
    w1 = [(w, 0.5 + 0.3 * i) for i, w in enumerate("hello there my friend".split())]
    w2 = [(w, 4.0 + 0.3 * i) for i, w in enumerate("how are you today".split())]
    ev = run(w1 + w2, [(0.4, 1.7), (3.9, 5.2)], set(), 8)
    finals = [e for e in ev if e.type == "final"]
    assert [e.src for e in finals] == ["Hello there my friend", "How are you today"]
    assert all(e.reason == "pause" for e in finals)


def test_whisper_backlog_is_skipped_to_catch_up():
    class SlowRefiner(FakeRefiner):
        def refine(self, *a, **k):
            time.sleep(0.6)
            return super().refine(*a, **k)
    ends = {"one", "two", "three", "four", "five", "six"}
    text = "this is sentence one this is sentence two this is sentence three this is sentence four " \
           "this is sentence five this is sentence six and more"
    words = [(w, 0.3 + 0.15 * i) for i, w in enumerate(text.split())]
    cfg_end = words[-1][1] + 0.3
    ref = SlowRefiner()
    ev = run(words, [(0.2, cfg_end)], ends, cfg_end + 1.5, refiner=ref)
    finals = [e for e in ev if e.type == "final" and not e.provisional]
    assert len(finals) >= 6
    assert len(ref.calls) < len(finals)          # vài câu đã bỏ lượt hai để đuổi kịp
