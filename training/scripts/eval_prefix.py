"""Đo nhanh (không cần âm thanh) chất lượng dịch câu DỞ DANG, đúng cách bản tạm của Pipeline A dịch.

  python eval_prefix.py --model <thư mục ct2> --label E7

Với mỗi câu IWSLT dev (>= 6 từ) và mỗi mức đã nghe r = 25/50/75/100% số từ: dịch đầu câu bằng hàm dịch của app
(engine/translate.py, beam 1 như bản tạm), so với:
  - bản chốt của CHÍNH model đó (cả câu, beam 4): độ chính xác chrF (beta=0) như eval_draft.py, tức là phần đã hiện
    có nằm trong bản cuối không (bản tạm "đi đúng hướng" bao nhiêu);
  - bản dịch người làm (cả câu): độ chính xác chrF.
Kèm "thừa chữ": tỉ lệ độ dài bản tạm / độ dài phần tương ứng của bản chốt (model chưa học câu dở dang hay tự bịa đuôi câu).
"""
import argparse
import json
import sys
import time
from pathlib import Path

from sacrebleu.metrics import CHRF

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline_a"))
from engine.config import MtCfg            # noqa: E402
from engine.translate import Translator    # noqa: E402

RATIOS = (0.25, 0.5, 0.75, 1.0)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="thư mục CTranslate2 (có kèm tokenizer)")
    ap.add_argument("--label", required=True)
    ap.add_argument("--limit", type=int, default=600, help="số câu dev (600 câu ~ vài phút CPU)")
    a = ap.parse_args()
    d = ROOT / "dataset" / "iwslt15-en-vi" / "clean"
    pairs = [(e, v) for e, v in zip((d / "dev.en").read_text(encoding="utf-8").splitlines(),
                                    (d / "dev.vi").read_text(encoding="utf-8").splitlines()) if len(e.split()) >= 6][:a.limit]
    mt = Translator(MtCfg(ct2_dir=Path(a.model), hf_name=a.model))
    chrf_p = CHRF(word_order=2, beta=0)
    t0 = time.time()
    finals = [mt.translate(e, final=True) for e, _ in pairs]
    res = {"label": a.label, "model": a.model, "sentences": len(pairs), "by_ratio": {}}
    for r in RATIOS:
        drafts = [mt.translate(" ".join(e.split()[:max(2, round(r * len(e.split())))])) for e, _ in pairs]
        over = sum(len(dr.split()) for dr in drafts) / max(1, sum(r * len(f.split()) for f in finals))
        res["by_ratio"][f"{int(r * 100)}%"] = {
            "precision_vs_own_final": round(chrf_p.corpus_score(drafts, [finals]).score, 2),
            "precision_vs_reference": round(chrf_p.corpus_score(drafts, [[v for _, v in pairs]]).score, 2),
            "length_ratio": round(over, 3)}
        print(f"  đã nghe {int(r * 100):>3}%: {res['by_ratio'][f'{int(r * 100)}%']}", flush=True)
    res["minutes"] = round((time.time() - t0) / 60, 1)
    out = ROOT / "training" / "runs" / "prefix_eval"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.label}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("đã ghi", out / f"{a.label}.json")


if __name__ == "__main__":
    main()
