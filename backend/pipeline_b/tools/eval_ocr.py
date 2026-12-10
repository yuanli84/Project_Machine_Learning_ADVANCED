"""Đo Pipeline B trên bộ phụ đề cứng tự sinh (tools/make_hardsub.py).

Chỉ số (theo kế hoạch đánh giá trong docs/hoi_dap_do_an.docx):
  - Phát hiện dòng chữ: Precision / Recall / F1 (IoU ≥ 0,5) giữa dòng OCR (đã ghép mảnh cùng dòng) và dòng đáp án.
  - Nhận dạng: CER, WER của chữ đọc được so với chữ hiển thị (không phân biệt hoa thường).
  - Gom đoạn: tỉ lệ ảnh mà các dòng được gom thành đúng 1 đoạn (mỗi ảnh tự sinh có đúng 1 câu).
  - Dịch: BLEU, chrF++ của bản dịch từ ảnh so với bản dịch chuẩn; và của bản dịch từ chữ chuẩn (trần trên khi OCR
    hoàn hảo), để biết OCR làm mất bao nhiêu điểm.
  - Tốc độ: ms/ảnh (OCR, dịch, tổng) p50/p95.

  python tools/eval_ocr.py --split test
  python tools/eval_ocr.py --split test --ablation          # vùng đọc cả khung / dải phụ đề, có / không chuẩn hoá chữ hoa
  python tools/eval_ocr.py --split dev_hard --set ocr.upscale=1.5
"""
from __future__ import annotations
import argparse, json, sys, time
from dataclasses import replace
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.config import Cfg
from engine.capture import read_image
from engine.ocr import Ocr
from engine.translate import Translator, CachedTranslator
from engine.pipeline import ImagePipeline


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def match(pred: list, gt: list, thr: float = 0.5) -> int:
    """Ghép tham lam theo IoU giảm dần, mỗi hộp chỉ ghép một lần. Trả về số cặp đúng."""
    pairs = sorted(((iou(p, g), i, j) for i, p in enumerate(pred) for j, g in enumerate(gt)), reverse=True)
    used_p, used_g, tp = set(), set(), 0
    for v, i, j in pairs:
        if v < thr:
            break
        if i in used_p or j in used_g:
            continue
        used_p.add(i); used_g.add(j); tp += 1
    return tp


def norm(s: str) -> str:
    return " ".join(s.lower().split())


def pct(xs: list[float], q: float) -> float:
    return float(np.percentile(xs, q)) if xs else 0.0


def run(cfg: Cfg, items: list[dict], folder: Path, region_mode: str, case_norm: bool, ocr: Ocr, mt) -> dict:
    import jiwer
    import sacrebleu
    pipe = ImagePipeline(cfg, ocr, mt)
    if not case_norm:
        pipe.source_text = lambda b: b.text
    tp = n_pred = n_gt = 0
    refs_txt, hyps_txt, vi_hyp, vi_ref, one_block = [], [], [], [], 0
    t_ocr, t_mt, t_all, rows = [], [], [], []
    for it in items:
        img = read_image(folder / it["file"])
        region = cfg.screen.regions["full"] if (region_mode == "full" or it["kind"] == "screen") \
            else cfg.screen.regions["subtitle"]
        r = pipe.process(img, region)
        lines, (dx, dy) = pipe.last_lines, pipe.last_offset      # dòng OCR đã ghép mảnh cùng dòng
        pred = [(l.x0 + dx, l.y0 + dy, l.x1 + dx, l.y1 + dy) for l in lines]
        gt = [tuple(l["box"]) for l in it["lines"]]
        tp += match(pred, gt); n_pred += len(pred); n_gt += len(gt)
        got = " ".join(b.en for b in r.blocks)
        hyps_txt.append(norm(" ".join(line for b in r.blocks for line in b.lines)) or "-")
        refs_txt.append(norm(it["shown"]))
        one_block += len(r.blocks) == 1
        vi_hyp.append(" ".join(b.vi for b in r.blocks)); vi_ref.append(it["vi"])
        t_ocr.append(r.ms["ocr"]); t_mt.append(r.ms["mt"]); t_all.append(r.ms["total"])
        rows.append({"file": it["file"], "kind": it["kind"], "upper": it["upper"], "shown": it["shown"], "ocr": got,
                     "vi": vi_hyp[-1], "ref_vi": it["vi"], "blocks": len(r.blocks)})
    p = tp / n_pred if n_pred else 0.0
    rc = tp / n_gt if n_gt else 0.0
    upper_idx = [i for i, it in enumerate(items) if it["upper"]]
    res = {
        "n": len(items),
        "det": {"precision": round(p * 100, 2), "recall": round(rc * 100, 2),
                "f1": round(2 * p * rc / (p + rc) * 100 if p + rc else 0.0, 2)},
        "cer": round(jiwer.cer(refs_txt, hyps_txt) * 100, 2),
        "wer": round(jiwer.wer(refs_txt, hyps_txt) * 100, 2),
        "group_ok": round(one_block / len(items) * 100, 2),
        "bleu": round(sacrebleu.corpus_bleu(vi_hyp, [vi_ref]).score, 2),
        "chrf": round(sacrebleu.corpus_chrf(vi_hyp, [vi_ref], word_order=2).score, 2),
        "ms": {"ocr_p50": round(pct(t_ocr, 50)), "ocr_p95": round(pct(t_ocr, 95)),
               "mt_p50": round(pct(t_mt, 50)), "total_p50": round(pct(t_all, 50)), "total_p95": round(pct(t_all, 95))},
    }
    if upper_idx:
        res["upper"] = {"n": len(upper_idx),
                        "bleu": round(sacrebleu.corpus_bleu([vi_hyp[i] for i in upper_idx],
                                                            [[vi_ref[i] for i in upper_idx]]).score, 2)}
    return res, rows


def gold_bleu(items: list[dict], mt) -> dict:
    """Trần trên: dịch thẳng câu chuẩn (như thể OCR hoàn hảo)."""
    import sacrebleu
    hyp = mt.mt.translate_batch([it["en"] for it in items])
    ref = [it["vi"] for it in items]
    return {"bleu": round(sacrebleu.corpus_bleu(hyp, [ref]).score, 2),
            "chrf": round(sacrebleu.corpus_chrf(hyp, [ref], word_order=2).score, 2)}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test")
    ap.add_argument("--data", default=str(ROOT / "samples" / "hardsub"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--ablation", action="store_true")
    ap.add_argument("--label", default="")
    ap.add_argument("--set", nargs="*", default=[], help="khu.tham_so=giá_trị trong engine/config.py, vd. layout.para_gap=0.6")
    ap.add_argument("--rec", default=None, help="model nhận dạng: ch_v4 | en_v3 | en_v5 (mặc định theo config)")
    a = ap.parse_args()

    folder = Path(a.data) / a.split
    items = [json.loads(l) for l in (folder / "labels.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.limit:
        items = items[:a.limit]
    cfg = Cfg()
    if a.rec:
        cfg.ocr = replace(cfg.ocr, rec=a.rec)
    for it in a.set:
        k, _, v = it.partition("=")
        sec, _, name = k.partition(".")
        obj = getattr(cfg, sec)
        if not hasattr(obj, name):
            sys.exit(f"Không có tham số {sec}.{name}")
        try:
            val = json.loads(v)
        except json.JSONDecodeError:
            val = v
        setattr(cfg, sec, replace(obj, **{name: val}))
    ocr = Ocr(cfg.ocr)
    ocr(np.full((64, 256, 3), 255, np.uint8))
    tr = Translator(cfg.mt); tr.translate("warm up")

    configs = [("dải phụ đề + chuẩn hoá hoa", "subtitle", True)]
    if a.ablation:
        configs = [("cả khung, không chuẩn hoá", "full", False), ("cả khung + chuẩn hoá hoa", "full", True),
                   ("dải phụ đề + chuẩn hoá hoa", "subtitle", True)]
    report = {"split": a.split, "n": len(items), "label": a.label, "upscale": cfg.ocr.upscale,
              "rec": cfg.ocr.rec, "set": a.set, "runs": {}}
    report["gold"] = gold_bleu(items, CachedTranslator(tr, cfg.mt))
    report["src"] = [it["en"] for it in items]
    report["ref"] = [it["vi"] for it in items]
    for name, mode, cn in configs:
        t = time.time()
        res, rows = run(cfg, items, folder, mode, cn, ocr, CachedTranslator(tr, cfg.mt))   # bộ nhớ mới cho mỗi cấu hình
        res["wall_s"] = round(time.time() - t, 1)
        report["runs"][name] = res
        report.setdefault("examples", rows[:40])
        report.setdefault("hyps", {})[name] = [r["vi"] for r in rows]     # toàn bộ bản dịch, để chấm COMET sau
        print(f"[{name}] {json.dumps(res, ensure_ascii=False)}")

    names = list(report["runs"])
    print(f"\n{len(items)} ảnh ({a.split}), dịch từ chữ chuẩn: BLEU {report['gold']['bleu']}, chrF++ {report['gold']['chrf']}\n")
    print("| chỉ số | " + " | ".join(names) + " |")
    print("|---|" + "---|" * len(names))
    R = report["runs"]
    for label, f in [("phát hiện dòng P / R / F1 (%)", lambda r: f"{r['det']['precision']} / {r['det']['recall']} / {r['det']['f1']}"),
                     ("CER / WER (%)", lambda r: f"{r['cer']} / {r['wer']}"),
                     ("gom đúng 1 đoạn (%)", lambda r: f"{r['group_ok']}"),
                     ("BLEU / chrF++", lambda r: f"{r['bleu']} / {r['chrf']}"),
                     ("BLEU câu VIẾT HOA", lambda r: f"{r.get('upper', {}).get('bleu', '-')} (n={r.get('upper', {}).get('n', 0)})"),
                     ("OCR p50 / p95 (ms)", lambda r: f"{r['ms']['ocr_p50']} / {r['ms']['ocr_p95']}"),
                     ("tổng p50 / p95 (ms)", lambda r: f"{r['ms']['total_p50']} / {r['ms']['total_p95']}")]:
        print(f"| {label} | " + " | ".join(f(R[n]) for n in names) + " |")
    logs = ROOT / "logs"; logs.mkdir(exist_ok=True)
    out = logs / f"eval-hardsub-{a.split}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nđã ghi", out)


if __name__ == "__main__":
    main()
