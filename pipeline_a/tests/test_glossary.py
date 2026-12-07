import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from engine.glossary import Glossary, _source_pattern, _is_source_term


def g(*pairs):
    x = Glossary()
    x.set_entries([{"from": f, "to": t} for f, t in pairs])
    return x


def fake_mt(text):
    """Giả lập Marian: chép nguyên câu (giữ các tên riêng), chỉ đổi vài từ cho có dấu hiệu đã dịch."""
    return text.replace("I use", "Tôi dùng").replace("every day", "mỗi ngày")


def test_case_rules():
    assert _source_pattern("React").search("I use React")
    assert not _source_pattern("React").search("how do you react")
    assert not _source_pattern("WHO").search("Who are you")
    assert not _source_pattern("The Rock").search("The rock fell")
    assert _source_pattern("YouTube").search("on Youtube")
    assert _source_pattern("machine learning").search("Machine learning is fun")


def test_source_or_vietnamese_entry():
    assert _is_source_term("Spotify") and _is_source_term("C++") and _is_source_term("machine learning")
    assert not _is_source_term("đèn vàng") and not _is_source_term("học máy")


def test_keep_and_force_translation():
    x = g(("Spotify", "Spotify"), ("machine learning", "học máy"))
    assert x.translate("I use Spotify every day", fake_mt) == "Tôi dùng Spotify mỗi ngày"
    assert x.translate("I use machine learning every day", fake_mt) == "Tôi dùng học máy mỗi ngày"


def test_longer_entry_wins_and_vi_rule_does_not_break_kept_name():
    x = g(("App Store", "App Store"), ("app", "ứng dụng"))
    assert x.translate("I use App Store every day", fake_mt) == "Tôi dùng App Store mỗi ngày"
    assert x.translate("I use app every day", fake_mt) == "Tôi dùng ứng dụng mỗi ngày"


def test_falls_back_when_placeholder_is_lost():
    x = g(("Spotify", "Spotify"))
    assert x.translate("I use Spotify", lambda s: "mất hết") == "mất hết"


def test_vietnamese_rule_applies_on_output():
    x = g(("trí thông minh nhân tạo", "trí tuệ nhân tạo"))
    assert x.translate("x", lambda s: "Trí thông minh nhân tạo rất mạnh") == "Trí tuệ nhân tạo rất mạnh"


def test_hotwords_only_terms_near_this_sentence():
    x = g(("machine learning", "học máy"), ("Spotify", "Spotify"), ("App Store", "App Store"))
    assert x.hotwords("so today i want to talk about machine leaning") == ["machine learning"]
    assert x.hotwords("i listen on spot if i every day") == ["Spotify"]
    assert x.hotwords("nothing related here") == []


def test_correct_fixes_near_miss_terms_only():
    x = g(("machine learning", "học máy"), ("app", "ứng dụng"))
    assert x.correct("We use machine leaning, every day.") == "We use machine learning, every day."
    assert x.correct("Machine leaning is fun") == "Machine learning is fun"
    assert x.correct("I am apt to go") == "I am apt to go"                      # mục quá ngắn: không sửa
    assert x.correct("We like marine life") == "We like marine life"            # không đủ giống
