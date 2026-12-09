"""Đo Pipeline C (dịch video tải lên) trên PhoST: đưa âm thanh từng bài vào như một video rồi so với bản mẫu.

Chuẩn bị clip (một lần): cd pipeline_a && python tools/fetch_phost.py --split test --talks 0
  → pipeline_a/samples/phost/test/<id>.wav, <id>.segments.json (thời điểm, câu EN, câu VI của từng câu mẫu)

  python tools/eval_phost.py                                   # mọi bài trong phần test, Whisper small.en + Marian
  python tools/eval_phost.py --talks 5 --whisper base.en --mt nllb
  python tools/eval_phost.py --split dev                       # chỉnh tham số trên dev, test chỉ chạy để báo cáo

Chỉ số:
  - WER (%): chữ Whisper nghe được so với bản chép lời mẫu (viết thường, bỏ dấu câu), gộp cả bài.
  - BLEU, chrF++: câu máy dịch được gán vào câu mẫu theo thời gian (câu máy trùng thời gian nhiều nhất với câu mẫu nào thì
    thuộc câu đó), rồi chấm từng cặp. Kèm BLEU cấp bài (ghép cả bài) để không phụ thuộc cách tách câu.
  - Trần dịch: dịch thẳng câu chép lời mẫu bằng cùng model, để biết lỗi nhận dạng làm mất bao nhiêu điểm.
  - Lệch thời gian phụ đề (ms): |thời điểm bắt đầu câu máy đầu tiên − thời điểm bắt đầu câu mẫu|, và tương tự cho kết thúc.
  - RTF: thời gian xử lý / độ dài âm thanh (nhỏ hơn 1 = nhanh hơn thời gian thực).
Bản dịch, bản mẫu và câu nguồn (đã gióng theo câu mẫu) được ghi ra logs/phost-<thời điểm>/ để chấm COMET bằng
training/.venv nếu cần.
"""
from __future__ import annotations
import argparse, json, re, sys, threading, time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SAMPLES = ROOT.parent.parent / "pipeline_a" / "samples" / "phost"

from engine.config import Cfg
from engine.glossary import Glossary
from engine.offline import OfflineRunner
from engine_server import load_translators


def norm_words(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"[^\w\s']", " ", s)
    return " ".join(s.split())


def assign(cues: list[dict], segs: list[dict]) -> list[list[dict]]:
    """Gán mỗi câu máy vào câu mẫu trùng thời gian nhiều nhất (không trùng thì vào câu mẫu gần nhất)."""
    out: list[list[dict]] = [[] for _ in segs]
    for c in cues:
        best, score = None, -1e9
        for i, s in enumerate(segs):
            a, b = s["offset"], s["offset"] + s["duration"]
            ov = min(b, c["end"]) - max(a, c["start"])
            sc = ov if ov > 0 else -min(abs(c["start"] - b), abs(c["end"] - a))
            if sc > score:
                best, score = i, sc
        if best is not None:
            out[best].append(c)
    return out


def pct(xs, q):
    return float(np.percentile(xs, q)) if xs else 0.0


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = Cfg()
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test")
    ap.add_argument("--data", default=str(SAMPLES))
    ap.add_argument("--talks", type=int, default=0, help="số bài (0 = tất cả)")
    ap.add_argument("--whisper", default=cfg.whisper.default, choices=cfg.whisper.allowed)
    ap.add_argument("--mt", default="marian", choices=["marian", "nllb"])
    ap.add_argument("--label", default="")
    ap.add_argument("--set", nargs="*", default=[], help="khu.tham_so=giá_trị trong engine/config.py, vd. sentence.max_words=20")
    a = ap.parse_args()
    for it in a.set:                                   # đổi một tham số mà không sửa code (mỗi lần thử một yếu tố)
        k, _, v = it.partition("=")
        sec, _, name = k.partition(".")
        obj = getattr(cfg, sec)
        if not hasattr(obj, name):
            sys.exit(f"Không có tham số {sec}.{name}")
        try:
            val = json.loads(v)
        except json.JSONDecodeError:
            val = v
        if isinstance(getattr(obj, name), Path):          # giữ đúng kiểu (vd. đường dẫn model)
            val = Path(val)
        setattr(obj, name, val)

    import jiwer, sacrebleu
    folder = Path(a.data) / a.split
    talks = sorted(p.name[: -len(".segments.json")] for p in folder.glob("*.segments.json"))
    if a.talks:
        talks = talks[: a.talks]
    if not talks:
        sys.exit(f"Không có clip trong {folder}. Chạy: cd pipeline_a && python tools/fetch_phost.py --split {a.split} --talks 0")

    print(f"nạp model: Whisper {a.whisper}, dịch {a.mt}...", flush=True)
    translators = load_translators(cfg)
    if a.mt not in translators:
        sys.exit(f"Chưa có model dịch {a.mt}. Chạy: python tools/convert_mt.py --kind {a.mt}")
    glossary = Glossary()

    ref_en_talk, hyp_en_talk, ref_vi_talk, hyp_vi_talk = [], [], [], []
    src_seg, ref_seg, hyp_seg, gold_seg = [], [], [], []
    d_start, d_end, secs, durs, rows = [], [], [], [], []
    for tid in talks:
        segs = json.loads((folder / f"{tid}.segments.json").read_text(encoding="utf-8"))
        cues: dict[int, dict] = {}
        result: dict = {}

        def on(e: dict) -> None:
            t = e["type"]
            if t == "c_cue":
                cues[e["idx"]] = {"start": e["start"], "end": e["end"], "en": e["en"], "vi": ""}
            elif t == "c_vi":
                cues[e["idx"]]["vi"] = e["vi"]
            elif t in ("c_done", "c_error"):
                result.update(e)

        runner = OfflineRunner(cfg.whisper, translators, glossary.translate, on, cfg.sentence)
        runner.run(0, str(folder / f"{tid}.wav"), a.whisper, a.mt, threading.Event())
        if result.get("type") == "c_error":
            print(f"  {tid}: LỖI {result.get('message')}")
            continue
        cl = sorted(cues.values(), key=lambda c: c["start"])
        groups = assign(cl, segs)
        for s, g in zip(segs, groups):
            src_seg.append(s["en"]); ref_seg.append(s["vi"])
            hyp_seg.append(" ".join(c["vi"] for c in g))
            if g:
                d_start.append(abs(g[0]["start"] - s["offset"]) * 1000)
                d_end.append(abs(g[-1]["end"] - (s["offset"] + s["duration"])) * 1000)
        ref_en_talk.append(norm_words(" ".join(s["en"] for s in segs)))
        hyp_en_talk.append(norm_words(" ".join(c["en"] for c in cl)) or "-")
        ref_vi_talk.append(" ".join(s["vi"] for s in segs))
        hyp_vi_talk.append(" ".join(c["vi"] for c in cl))
        secs.append(float(result.get("seconds", 0))); durs.append(float(result.get("duration", 0)))
        w = jiwer.wer(ref_en_talk[-1], hyp_en_talk[-1]) * 100
        rows.append({"talk": tid, "ref_sents": len(segs), "cues": len(cl), "wer": round(w, 2),
                     "rtf": round(secs[-1] / max(1e-6, durs[-1]), 3)})
        print(f"  {tid}: {len(segs)} câu mẫu, {len(cl)} câu máy, WER {w:.1f}%, RTF {rows[-1]['rtf']}", flush=True)

    # Trần dịch: dịch thẳng câu chép lời mẫu
    mt = translators[a.mt]
    gold_seg = [glossary.translate(s, mt.translate) for s in src_seg]

    bleu = sacrebleu.corpus_bleu(hyp_seg, [ref_seg]).score
    chrf = sacrebleu.corpus_chrf(hyp_seg, [ref_seg], word_order=2).score
    res = {
        "split": a.split, "talks": len(rows), "ref_sents": len(ref_seg), "whisper": a.whisper, "mt": a.mt, "label": a.label,
        "set": a.set, "sentence_cfg": vars(cfg.sentence),
        "wer": round(jiwer.wer(ref_en_talk, hyp_en_talk) * 100, 2),
        "bleu": round(bleu, 2), "chrf": round(chrf, 2),
        "bleu_doc": round(sacrebleu.corpus_bleu(hyp_vi_talk, [ref_vi_talk]).score, 2),
        "gold_bleu": round(sacrebleu.corpus_bleu(gold_seg, [ref_seg]).score, 2),
        "gold_chrf": round(sacrebleu.corpus_chrf(gold_seg, [ref_seg], word_order=2).score, 2),
        "unmatched_ref_pct": round(100 * sum(1 for h in hyp_seg if not h) / max(1, len(hyp_seg)), 2),
        "start_err_ms": {"p50": round(pct(d_start, 50)), "p90": round(pct(d_start, 90))},
        "end_err_ms": {"p50": round(pct(d_end, 50)), "p90": round(pct(d_end, 90))},
        "rtf": round(sum(secs) / max(1e-6, sum(durs)), 3), "audio_min": round(sum(durs) / 60, 1),
        "per_talk": rows,
    }
    print(f"\n{res['talks']} bài, {res['audio_min']} phút âm thanh, {res['ref_sents']} câu mẫu "
          f"(Whisper {a.whisper} + {a.mt})\n")
    print("| chỉ số | giá trị |\n|---|---|")
    for k, v in [("WER (%)", res["wer"]), ("BLEU / chrF++ (gióng theo câu mẫu)", f"{res['bleu']} / {res['chrf']}"),
                 ("BLEU cấp bài", res["bleu_doc"]),
                 ("trần: dịch từ chép lời mẫu BLEU / chrF++", f"{res['gold_bleu']} / {res['gold_chrf']}"),
                 ("câu mẫu không có câu máy nào (%)", res["unmatched_ref_pct"]),
                 ("lệch đầu câu p50 / p90 (ms)", f"{res['start_err_ms']['p50']} / {res['start_err_ms']['p90']}"),
                 ("lệch cuối câu p50 / p90 (ms)", f"{res['end_err_ms']['p50']} / {res['end_err_ms']['p90']}"),
                 ("RTF", res["rtf"])]:
        print(f"| {k} | {v} |")
    out = ROOT / "logs" / f"phost-{a.split}-{a.whisper}-{a.mt}-{time.strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, lines in (("src.en", src_seg), ("ref.vi", ref_seg), ("hyp.vi", hyp_seg), ("gold.vi", gold_seg)):
        (out / name).write_text("\n".join(l.replace("\n", " ") for l in lines) + "\n", encoding="utf-8")
    print("\nđã ghi", out)


if __name__ == "__main__":
    main()
