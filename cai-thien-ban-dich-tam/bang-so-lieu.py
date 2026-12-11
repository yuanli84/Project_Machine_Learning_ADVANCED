"""In bảng markdown so sánh các lần đo (đã lưu trong results/ của mọi bước) với một mốc, để dán vào README của từng bước.

  python cai-thien-ban-dich-tam/bang-so-lieu.py t00-co-so t03-nguong-0.2 t03-nguong-0.3
Nhãn đầu tiên là mốc. Mỗi cột: chỉ số tổng, rồi kết quả so theo từng câu so với mốc (số câu tốt hơn / tệ hơn, p của kiểm định dấu)."""
import json
import sys
from pathlib import Path

EXP = Path(__file__).resolve().parent
sys.path.insert(0, str(EXP / "buoc-1-do-truoc-de-lam-ban-goc-doi-chieu"))
from metrics import paired  # noqa: E402

COLS = [("final_change_pct", "Đổi %"), ("final_change_stable_pct", "Khoá %"), ("similarity_pct", "Giống %"),
        ("prefix_agree_pct", "Đầu %"), ("erased_per_100_words", "Xoá/100"), ("churn", "Nhảy/100"), ("first_draft_at_word", "Chữ đầu"),
        ("mean_lag_words", "Trễ (từ)"), ("final_bleu", "BLEU")]


def value(d: dict, key: str):
    """Giá trị trung vị của một chỉ số. "churn" (Nhảy/100) là chỉ số gộp: số chữ đã hiện rồi bị rút lại, tính trên 100 chữ của bản chốt,
    gồm chữ bị xoá lúc đang nói (erased) và chữ bị đổi lúc chốt câu (đổi % × số chữ bản tạm / số chữ bản chốt)."""
    s = d["summary"]
    if key == "churn":
        if not all(k in s for k in ("erased_per_100_words", "final_change_pct", "draft_words", "final_words")):
            return None
        return round(s["erased_per_100_words"]["median"] + s["final_change_pct"]["median"] * s["draft_words"]["median"] / s["final_words"]["median"], 1)
    return s.get(key, {}).get("median")


def load(label: str) -> dict:
    hits = sorted(EXP.glob(f"*/results/{label}.json"))
    if not hits:
        raise SystemExit(f"không thấy {label}")
    return json.loads(hits[0].read_text(encoding="utf-8"))


def main() -> None:
    labels = sys.argv[1:]
    base = load(labels[0])
    head = "| Nhãn | " + " | ".join(c for _, c in COLS) + " | Xoá: tốt/tệ hơn (p) | Đổi: tốt/tệ hơn (p) |"
    print(head)
    print("|" + "---|" * (len(COLS) + 3))
    for l in labels:
        d = load(l)
        cells = []
        for k, _ in COLS:
            v, b = value(d, k), value(base, k)
            cells.append("—" if v is None else (f"{v:g}" if l == labels[0] or b is None else f"{v:g} ({v - b:+.1f})"))
        if l == labels[0]:
            pe = pc = "—"
        else:
            p = paired(base["utterances"], d["utterances"])
            f = lambda x: f"{x['better']}/{x['worse']} (p={x['sign_test_p']})"
            pe, pc = f(p["erased"]), f(p["changed"])
        print(f"| {l} | " + " | ".join(cells) + f" | {pe} | {pc} |")


if __name__ == "__main__":
    main()
