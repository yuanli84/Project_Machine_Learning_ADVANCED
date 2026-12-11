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


def test_topic_packs_are_well_formed():
    """Các gói chủ đề (backend/TranslatorApi/Topics/*.csv) đúng định dạng "từ,bản dịch", không trùng, và engine nạp được hết."""
    from pathlib import Path
    folder = Path(__file__).resolve().parents[2] / "TranslatorApi" / "Topics"
    files = sorted(folder.glob("*.csv"))
    assert len(files) >= 8
    for f in files:
        entries, seen = [], set()
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            left, sep, right = line.partition(",")
            assert sep and left.strip() and right.strip(), f"{f.name}: dòng lỗi: {line!r}"
            assert left.lower() not in seen, f"{f.name}: trùng {left!r}"
            seen.add(left.lower())
            entries.append({"from": left, "to": right})
        assert len(entries) >= 40, f.name
        x = Glossary()
        x.set_entries(entries)          # dựng hết mẫu regex, không được ném lỗi
        assert x.translate("central bank", lambda s: s)


def test_prefix_is_mapped_to_placeholders_when_sentence_has_terms():
    """Bước 4: câu có thuật ngữ vẫn ép được phần đã khoá, sau khi đổi thuật ngữ trong đó về đúng chỗ giữ."""
    x = Glossary()
    x.set_entries([{"from": "PyTorch", "to": "PyTorch"}, {"from": "machine learning", "to": "học máy"}])
    seen = []

    def mt(src, prefix):
        seen.append((src, prefix))
        return (prefix + " " if prefix else "") + "Twitter rất tốt"

    en = "we use PyTorch for ml"
    out_old = x.translate_prefixed("we use PyTorch", mt, "Chúng tôi dùng PyTorch", map_prefix=False)
    assert seen[-1][1] == ""                                      # cách cũ: câu có thuật ngữ thì không ép prefix
    out_new = x.translate_prefixed("we use PyTorch", mt, "Chúng tôi dùng PyTorch", map_prefix=True)
    src, prefix = seen[-1]
    assert prefix.endswith(src.split()[-1]) and "PyTorch" not in prefix       # PyTorch → chỗ giữ, cùng chỗ giữ với câu nguồn
    assert out_new.startswith("Chúng tôi dùng PyTorch")           # và được đổi lại thành PyTorch ở kết quả
    # không có thuật ngữ: prefix được ép nguyên văn ở cả hai chế độ
    x.translate_prefixed("the sky is blue", mt, "Bầu trời", map_prefix=False)
    assert seen[-1] == ("the sky is blue", "Bầu trời")
    assert en
