import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.names import cap_spans, names_to_keep
from engine.glossary import Glossary


def test_spans_skip_sentence_starts():
    assert cap_spans("This is Bjorn Sundin.") == ["Bjorn Sundin"]
    assert cap_spans('He said, "Hello there." Then Anna left.') == ["Anna"]


def test_usually_translated_words_are_not_kept():
    keep = names_to_keep("We went to America on Friday with Citizens Connect.")
    assert "Citizens Connect" in keep
    assert "America" not in keep and "Friday" not in keep


def test_glossary_keeps_names_without_touching_user_terms():
    g = Glossary()
    g.set_entries([{"from": "machine learning", "to": "học máy"}])
    seen = []

    def fake_mt(s):
        seen.append(s)
        return s                                   # "dịch" = giữ nguyên, để thấy câu nguồn sau khi giữ chỗ

    out = g.translate("Bjorn Sundin loves machine learning.", fake_mt, keep=["Bjorn Sundin"])
    # lần đầu dịch thường; bản đó thiếu "học máy" nên dịch lại có chỗ giữ, tên đã được thay trước khi dịch
    assert "Bjorn Sundin" not in seen[-1]
    assert "Bjorn Sundin" in out and "học máy" in out
    assert g.translate("Plain text.", fake_mt) == "Plain text."


def test_glossary_plain_first_keeps_correct_plain_translation():
    g = Glossary()
    g.set_entries([{"from": "Sweden", "to": "Thụy Điển"}])
    calls = []

    def fake_mt(s):
        calls.append(s)
        return "Tôi sống ở Thuỵ Điển."               # đã đúng (khác kiểu đặt dấu vẫn tính là đúng)

    assert g.translate("I live in Sweden.", fake_mt) == "Tôi sống ở Thuỵ Điển."
    assert calls == ["I live in Sweden."]          # không phải dịch lại bằng chỗ giữ
