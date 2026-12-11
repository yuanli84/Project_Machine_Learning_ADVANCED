"""Test các phép đo trong metrics.py (không cần model). Chạy: python -m pytest cai-thien-ban-dich-tam"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from metrics import (common_prefix_len, compare_draft_final, erased_words, median_over_runs, norm_words,  # noqa: E402
                     paired, summarize)


def test_norm_words_ignores_case_and_punctuation():
    assert norm_words("Chiếc xe ĐỎ, đang chạy.") == ["chiếc", "xe", "đỏ", "đang", "chạy"]
    assert norm_words("  ...  ") == []


def test_common_prefix_and_erasure():
    assert common_prefix_len(["a", "b", "c"], ["a", "b", "x"]) == 2
    # a b -> a b c (chỉ thêm, không xoá) -> a x c (đổi "b"): xoá 2 chữ (b, c)
    assert erased_words([["a", "b"], ["a", "b", "c"], ["a", "x", "c"]]) == 2
    assert erased_words([["a"]]) == 0


def test_compare_identical_after_normalization():
    d = norm_words("hôm nay tôi đi học")
    f = norm_words("Hôm nay, tôi đi học.")
    r = compare_draft_final(d, f, n_stable=3)
    assert r["exact"] and r["changed"] == 0 and r["prefix"] == 5


def test_compare_counts_changed_words_and_stable_part():
    d = norm_words("ngày nay tôi đi học muộn")       # 6 chữ, 3 chữ đầu đã khoá
    f = norm_words("Hôm nay tôi đi học muộn.")
    r = compare_draft_final(d, f, n_stable=3)
    assert r["changed"] == 1 and r["changed_stable"] == 1 and r["kept"] == 5 and r["prefix"] == 0
    assert not r["exact"]


def test_compare_draft_shorter_than_final():
    r = compare_draft_final(["a", "b"], ["a", "b", "c", "d"], n_stable=2)
    assert r["changed"] == 0 and r["prefix"] == 2 and r["n_final"] == 4


def _utt(**kw):
    base = dict(n_draft=10, n_final=10, n_stable=6, kept=8, changed=2, changed_stable=1, prefix=5, exact=False,
                erased=3, src_differs=False, visible_ms=1000.0)
    base.update(kw)
    return base


def test_summarize_totals_and_groups():
    s = summarize([_utt(), _utt(changed=0, kept=10, exact=True, src_differs=True, visible_ms=3000.0)])
    assert s["utts"] == 2
    assert s["final_change_pct"] == 10.0                # 2 / 20
    assert s["similarity_pct"] == 90.0                  # 2·18 / 40
    assert s["exact_match_pct"] == 50.0
    assert s["erased_per_100_words"] == 30.0
    assert s["asr_same_change_pct"] == 20.0 and s["asr_changed_change_pct"] == 0.0
    assert s["draft_visible_ms_p50"] in (1000.0, 3000.0)


def test_summarize_empty_and_median():
    assert summarize([]) == {"utts": 0}
    m = median_over_runs([{"a": 1, "b": "x"}, {"a": 3}, {"a": 2}])
    assert m == {"a": {"median": 2, "min": 1, "max": 3}}


def test_paired_counts_and_concentration():
    base = [dict(wav="a", utt=i, changed=c, erased=e) for i, (c, e) in enumerate([(4, 17), (1, 5), (2, 2), (0, 0)])]
    new = [dict(wav="a", utt=i, changed=c, erased=e) for i, (c, e) in enumerate([(1, 1), (3, 6), (2, 2), (0, 0)])]
    p = paired(base, new)
    assert p["matched"] == 4 and p["unmatched"] == 0
    assert p["erased"]["better"] == 1 and p["erased"]["worse"] == 1 and p["erased"]["same"] == 2
    assert p["erased"]["total_delta"] == -15 and p["erased"]["top_share_pct"] == 94.1     # 16 / (16+1)
    assert p["changed"]["better"] == 1 and p["changed"]["worse"] == 1


def test_paired_unmatched_and_no_change():
    base = [dict(wav="a", utt=0, changed=1, erased=0)]
    new = [dict(wav="a", utt=0, changed=1, erased=0), dict(wav="a", utt=1, changed=2, erased=0)]
    p = paired(base, new)
    assert p["matched"] == 1 and p["unmatched"] == 1 and p["changed"]["top_share_pct"] is None


def test_clean_iwslt_and_partial_words():
    from textdata import clean_iwslt, partial_words
    assert clean_iwslt("I do n't know , but it 's good . &quot; Hi &quot;") == 'I don\'t know, but it\'s good. " Hi "' or \
        clean_iwslt("I do n't know , but it 's good .") == "I don't know, but it's good."
    assert clean_iwslt("I do n't know , but it 's good .") == "I don't know, but it's good."
    assert partial_words("Hello, world! It's a well-known fact.") == ["hello", "world", "it's", "a", "well-known", "fact"]


def test_sign_test_p():
    from metrics import sign_test_p
    assert sign_test_p(0, 0) is None
    assert sign_test_p(5, 5) == 1.0
    assert sign_test_p(10, 0) == 0.002          # 2 · (1/1024)
    assert sign_test_p(149, 103) < 0.01          # mẫu lớn: xấp xỉ chuẩn
    assert sign_test_p(5, 4) > 0.5               # chênh lệch nhỏ: không có ý nghĩa
