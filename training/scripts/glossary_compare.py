"""So nhiều bản glossary trên CÙNG một tập câu: các câu dev có chứa thuật ngữ của bản đầu tiên (G0).

  python glossary_compare.py --glossaries ../../glossary.csv ../runs/glossary_eval/glossary_G1.csv --labels G0 G1

Câu không còn thuật ngữ nào ở bản sau thì được dịch thường, đúng như app sẽ làm, nên ba cột (không glossary, G0, G1) so được trực tiếp.
"""
import argparse
import json
import sys
from pathlib import Path

from sacrebleu.metrics import CHRF

from glossary_eval import E7, ROOT, read_glossary, ted_pairs, vnorm
sys.path.insert(0, str(ROOT / "pipeline_a"))
from engine.config import MtCfg                                    # noqa: E402
from engine.glossary import Glossary, _is_source_term, _source_pattern   # noqa: E402
from engine.translate import Translator                           # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--glossaries", nargs="+", required=True)
    ap.add_argument("--labels", nargs="+", required=True)
    a = ap.parse_args()
    gls = []
    for p, lab in zip(a.glossaries, a.labels):
        g = Glossary(plain_first=lab.endswith("+pf"))     # nhãn "...+pf": bật "dịch thường trước" (G2)
        g.set_entries(read_glossary(Path(p)))
        gls.append(g)
    first = [_source_pattern(e["from"]) for e in read_glossary(Path(a.glossaries[0])) if _is_source_term(e["from"])]
    iw = ROOT / "dataset" / "iwslt15-en-vi" / "clean"
    sets = {"iwslt_dev": ((iw / "dev.en").read_text(encoding="utf-8").splitlines(), (iw / "dev.vi").read_text(encoding="utf-8").splitlines()),
            "ted_accent_sach": ted_pairs(clean_only=True)}
    mt = Translator(MtCfg(ct2_dir=E7, hf_name=str(E7)))
    tr = lambda x: mt.translate(x, final=True)
    chrf = CHRF(word_order=2)
    res = {}
    for name, (en, vi) in sets.items():
        idx = [i for i, s in enumerate(en) if any(p.search(s) for p in first)]
        refs = [vnorm(vi[i]) for i in idx]
        row = {"cau": len(idx), "khong_glossary": round(chrf.corpus_score([vnorm(tr(en[i])) for i in idx], [refs]).score, 2)}
        for lab, g in zip(a.labels, gls):
            row[lab] = round(chrf.corpus_score([vnorm(g.translate(en[i], tr)) for i in idx], [refs]).score, 2)
        res[name] = row
        print(name, row, flush=True)
    out = ROOT / "training" / "runs" / "glossary_eval" / f"so_sanh_{'_'.join(a.labels)}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
