"""Mô phỏng bản dịch tạm trên VĂN BẢN: cùng các chỉ số với measure_draft.py nhưng chạy trên hàng trăm câu, không cần âm thanh.

Cho từng câu tiếng Anh "được nói" từng từ một, chạy ĐÚNG các thành phần thật của Pipeline A (WaitK, DraftEngine = Marian + glossary,
Stabilizer), rồi so bản tạm cuối với bản chốt (Marian beam 4 trên cả câu). Khác với đo bằng âm thanh:
  + nhanh (vài phút cho 400 câu) và xác định, nên có đủ câu để kết luận chắc, và quét nhiều cấu hình được;
  + loại bỏ nhiễu của khâu nghe: đo riêng phần dịch + chính sách + stabilizer;
  - không có lỗi nghe (Zipformer) và không có thời gian thật. Độ trễ tính bằng "số từ Anh" chứ không phải mili giây
    (một từ nói mất khoảng 0,3 s). Vì vậy kết quả cuối cùng của mỗi bước vẫn phải kiểm lại bằng measure_draft.py.

Chỉ số độ trễ riêng của bộ mô phỏng:
  first_draft_at_word  chữ Việt đầu tiên hiện ra khi đã nghe bao nhiêu từ Anh (trung bình)
  mean_lag_words       tại mỗi từ Anh vừa nghe, phụ đề đang chậm bao nhiêu từ Anh so với người nói (trung bình);
                       lúc chưa có chữ nào hiện thì chậm đúng bằng số từ đã nghe, nên chỉ số này gộp cả "đợi k từ" lẫn "dịch ngắn hơn".
  final_bleu           BLEU của bản chốt so với bản dịch tham chiếu (sacrebleu, để chắc thay đổi không làm hỏng chất lượng)

  python .../simulate_draft.py --label 00-co-so-van-ban                       # 400 câu, cấu hình mặc định
  python .../simulate_draft.py --label t02 --set policy.hold_function_words=true --out-dir <thư mục bước>/results
  python .../simulate_draft.py --label t09 --topics all                       # nạp thêm các gói chủ đề vào glossary
"""
from __future__ import annotations
import argparse
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import measure_draft as md  # noqa: E402  (cũng đặt sẵn sys.path tới backend/pipeline_a)
from metrics import compare_draft_final, erased_words, median_over_runs, norm_words, summarize  # noqa: E402
from textdata import load_pairs  # noqa: E402


def load_topics(ids: str) -> list[dict]:
    """Đọc các gói chủ đề (backend/TranslatorApi/Topics/*.csv) thành danh sách mục glossary. ids: "all" hoặc "y-te,tai-chinh"."""
    folder = md.PROJECT / "backend" / "TranslatorApi" / "Topics"
    names = [p.stem for p in sorted(folder.glob("*.csv"))] if ids == "all" else [x for x in ids.split(",") if x]
    out = []
    for n in names:
        for line in (folder / f"{n}.csv").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "," in line:
                a, b = line.split(",", 1)
                out.append({"from": a.strip(), "to": b.strip()})
    return out


def simulate_sentence(cfg, drafter, glossary, mt, en: str) -> dict | None:
    from engine.policy import WaitK
    from engine.stabilizer import Stabilizer

    words = en.split()      # từ giữ nguyên chữ hoa và dấu câu: model dấu câu của Pipeline A đưa ra partial có hoa và dấu câu như vậy
    policy, stab = WaitK(cfg.policy), Stabilizer(cfg.stab.agree)
    shown: list[list[str]] = []            # mỗi lần cập nhật: các chữ Việt đang hiện (khoá + đuôi)
    display_at = [0] * (len(words) + 1)    # số chữ Việt đang hiện sau khi nghe i từ Anh
    last = ("", "", "")
    first_at = None
    for i in range(1, len(words) + 1):
        vis = policy.visible(words[:i])
        if policy.should_translate(len(vis)):
            cand, confs = drafter.candidate(stab, " ".join(vis), policy.budget(len(vis)))
            stable, tail = stab.update(cand)
            tail = " ".join(drafter.gate_tail(len(stab.stable), cand, confs))
            cur = (stable + " " + tail).split()
            if cur:
                shown.append(cur)
                first_at = first_at or i
                last = (stable, tail, " ".join(vis))
        display_at[i] = len(shown[-1]) if shown else 0
    final_vi = glossary.translate(en, lambda s: mt.final(s))
    fw, dw = norm_words(final_vi), norm_words(last[0] + " " + last[1])
    if not fw or not dw:
        return None
    rec = compare_draft_final(dw, fw, len(norm_words(last[0])))
    ratio = len(fw) / max(1, len(words))
    lag = [max(0.0, i - display_at[i] / ratio) for i in range(1, len(words) + 1)]
    rec.update(erased=erased_words(shown), n_updates=len(shown), src_differs=False, visible_ms=None,
               first_draft_at_word=first_at, lag=sum(lag) / len(lag), draft=" ".join(dw), final=final_vi,
               src_draft=last[2], src_final=en)
    return rec


def run(sets: list[str], glossary_path: Path, topics: str, n: int, min_words: int, max_words: int, bleu: bool) -> dict:
    from engine.config import Cfg
    from engine.draft import DraftEngine
    from engine.glossary import Glossary
    from engine.translate import Translator
    from main import load_glossary_csv

    cfg = Cfg()
    md.apply_sets(cfg, sets)
    mt = Translator(cfg.mt)
    mt.final("Warm up.")
    glossary = Glossary()
    entries = load_glossary_csv(glossary_path) + (load_topics(topics) if topics else [])
    glossary.set_entries(entries)
    drafter = DraftEngine(cfg, mt, glossary)
    pairs = load_pairs(n, min_words, max_words)
    utts, refs, hyps = [], [], []
    t0 = time.perf_counter()
    for idx, (en, ref) in enumerate(pairs):
        rec = simulate_sentence(cfg, drafter, glossary, mt, en)
        if rec is None:
            continue
        rec.update(wav="tst2013", utt=idx)
        utts.append(rec)
        refs.append(ref)
        hyps.append(rec["final"])
        if (idx + 1) % 50 == 0:
            print(f"    {idx + 1}/{len(pairs)} câu ({time.perf_counter() - t0:.0f} s)", flush=True)
    row = summarize(utts)
    row["first_draft_at_word"] = round(sum(u["first_draft_at_word"] or 0 for u in utts) / len(utts), 2)
    row["mean_lag_words"] = round(sum(u["lag"] for u in utts) / len(utts), 2)
    row["glossary_entries"] = len(entries)
    pats = [re.compile(r"(?<!\w)" + re.escape(t["from"].lower()) + r"(?!\w)") for t in entries if any(c.isalpha() for c in t["from"])]
    row["sentences_with_term"] = sum(1 for e, _ in pairs if any(p.search(e.lower()) for p in pats))
    if bleu:
        import sacrebleu
        row["final_bleu"] = round(sacrebleu.corpus_bleu(hyps, [refs]).score, 2)
    return {"row": row, "utts": utts}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", required=True)
    ap.add_argument("--set", action="append", default=[], help="đổi tham số theo engine/config.py")
    ap.add_argument("--n", type=int, default=400, help="số câu")
    ap.add_argument("--min-words", type=int, default=8)
    ap.add_argument("--max-words", type=int, default=35)
    ap.add_argument("--topics", default="", help='gói chủ đề nạp thêm vào glossary: "all" hoặc "y-te,tai-chinh"')
    ap.add_argument("--glossary", default=str(md.PROJECT / "glossary.csv"))
    ap.add_argument("--no-bleu", action="store_true")
    ap.add_argument("--show", type=int, default=0)
    ap.add_argument("--out-dir", default=str(md.DEFAULT_RESULTS))
    ap.add_argument("--no-save", action="store_true")
    a = ap.parse_args()
    print(f"Mô phỏng '{a.label}': {' '.join(a.set) or '(cấu hình mặc định)'}, {a.n} câu, chủ đề: {a.topics or 'không'}")
    res = run(a.set, Path(a.glossary), a.topics, a.n, a.min_words, a.max_words, not a.no_bleu)
    res_doc = {"summary": median_over_runs([res["row"]]), "per_wav": {}, "runs_raw": [res["row"]], "utterances": res["utts"]}
    md.print_summary(a.label, res_doc)
    print(f"    glossary {res['row']['glossary_entries']} mục, {res['row']['sentences_with_term']} câu có chứa thuật ngữ")
    if a.show:
        md.show_utterances(res["utts"], a.show)
    if not a.no_save:
        md.save(a.label, a.set + ([f"topics={a.topics}"] if a.topics else []), [Path("tst2013 (văn bản)")], 1, res_doc, Path(a.out_dir))


if __name__ == "__main__":
    main()
