import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from engine.config import PolicyCfg, StabilizerCfg
from engine.policy import WaitKPolicy
from engine.stabilizer import Stabilizer
from engine.translate import prepare


def partials(sentence):
    w = sentence.split()
    return [" ".join(w[:i]) for i in range(1, len(w) + 1)]


def test_policy_waits_then_translates_in_steps():
    p = WaitKPolicy(PolicyCfg(k=4, step=2, hold_last=1))
    out = [p.decide(x) for x in partials("i bought a red car that i really wanted yesterday")]
    fired = [o for o in out if o]
    assert out[:4] == [None] * 4                     # mới 4 từ, trừ từ cuối thì chưa đủ k
    assert fired[0] == "i bought a red"              # partial 5 từ: bỏ từ cuối chưa ổn định
    assert all(len(b.split()) - len(a.split()) >= 2 for a, b in zip(fired, fired[1:]))


def test_policy_fires_early_on_punctuation():
    p = WaitKPolicy(PolicyCfg(k=3, step=4, hold_last=1))
    assert p.decide("one two three four") == "one two three"
    assert p.decide("one two three four five six,  seven") == "one two three four five six,"


def test_policy_reset_between_utterances():
    p = WaitKPolicy(PolicyCfg(k=2, step=5, hold_last=0))
    assert p.decide("hello there") == "hello there"
    p.reset()
    assert p.decide("hello there") == "hello there"


def test_policy_caps_length():
    p = WaitKPolicy(PolicyCfg(k=2, step=1, hold_last=0, max_words=5))
    assert len(p.decide(" ".join(str(i) for i in range(20))).split()) == 5


def test_stabilizer_locks_prefix_after_agreement():
    s = Stabilizer(StabilizerCfg(agree=2))
    assert s.update("Tôi mua").stable == ""
    v = s.update("Tôi mua một chiếc xe")
    assert v.stable == "Tôi mua" and v.tail == "một chiếc xe"
    v = s.update("Tôi mua một chiếc xe màu đỏ")
    assert v.stable == "Tôi mua một chiếc xe"


def test_stabilizer_never_flickers_on_tail_change():
    s = Stabilizer(StabilizerCfg(agree=2))
    shown = []
    for h in ["Tôi mua", "Tôi mua một", "Tôi mua một chiếc ô", "Tôi mua một chiếc xe", "Tôi mua một chiếc xe đỏ"]:
        shown.append(s.update(h).stable)
    for a, b in zip(shown, shown[1:]):               # phần khoá chỉ dài thêm
        assert b.startswith(a)


def test_stabilizer_retracts_only_on_contradiction():
    s = Stabilizer(StabilizerCfg(agree=2))
    s.update("Vào ban đêm đèn vàng"); s.update("Vào ban đêm đèn vàng sẽ")
    v = s.update("Vào ban đêm ánh sáng")
    assert v.stable == "Vào ban đêm"


def test_stabilizer_final_replaces_everything_and_resets():
    s = Stabilizer(StabilizerCfg(agree=2))
    s.update("a b"); s.update("a b c")
    v = s.finalize("Bản chốt.")
    assert v.final and v.text == "Bản chốt." and v.tail == ""
    assert s.update("x y").stable == ""              # câu mới bắt đầu sạch


def test_prepare_adds_case_and_period():
    assert prepare("the bank of the river was steep") == "The bank of the river was steep."
    assert prepare("what is it?") == "What is it?"
    assert prepare("so i think i know") == "So I think I know."
