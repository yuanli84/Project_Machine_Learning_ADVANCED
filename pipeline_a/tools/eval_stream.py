"""Bộ đo Pipeline A (E0): phát file wav vào engine như luồng thật, ghi mọi sự kiện, tính chỉ số.

  python tools/eval_stream.py --wav samples/test_long.wav --ref-en samples/test_long.en.txt
  python tools/eval_stream.py --wav x.wav --ref-en x.en.txt --ref-vi x.vi.txt          # thêm BLEU/chrF
  python tools/eval_stream.py --wav x.wav --ref-en x.en.txt --ablation                 # so 3 cấu hình
  python tools/eval_stream.py --wav x.wav --fast                                       # nhanh, bỏ qua độ trễ

Chỉ số:
- WER (%) của câu tiếng Anh chốt cuối, và của bản Zipformer (trước Whisper), kèm số lỗi thay/xoá/chèn.
- Tách câu: số câu, độ dài trung bình, số câu theo lý do (punct/comma/conj/hard/pause).
- Độ nhấp nháy bản tạm: số ký tự đã hiện rồi bị xoá, trên 100 ký tự hiện ra.
- Độ trễ (chỉ đúng khi chạy thời gian thực, mặc định): e2e_draft, e2e_provisional, e2e_final (từ lúc chunk
  âm thanh tới đến lúc có sự kiện), seg_delay (nghe thêm bao lâu sau khi câu kết thúc mới tách được câu),
  whisper (thời gian lượt hai mỗi câu).
- BLEU, chrF (nếu có --ref-vi và đã pip install sacrebleu): so cả bài (ghép mọi câu), vì cách chia câu
  của app khác bản tham chiếu.
Kết quả ghi ra logs/eval-*.json để đưa vào báo cáo.
"""
from __future__ import annotations
import argparse, json, re, statistics, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.config import Cfg                       # noqa: E402
from engine.metrics import Metrics, now             # noqa: E402
from engine.pipeline import Engine, Event           # noqa: E402
from engine.audio import WavSource                  # noqa: E402
import main as cli                                  # noqa: E402


def norm_words(text: str) -> list[str]:
    text = text.lower().replace("-", " ")
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    return text.split()


def wer(ref: str, hyp: str) -> dict:
    r, h = norm_words(ref), norm_words(hyp)
    # Levenshtein theo từ, giữ lại số lỗi từng loại
    d = [[(0, 0, 0, 0)] * (len(h) + 1) for _ in range(len(r) + 1)]   # (cost, sub, del, ins)
    for i in range(1, len(r) + 1):
        d[i][0] = (i, 0, i, 0)
    for j in range(1, len(h) + 1):
        d[0][j] = (j, 0, 0, j)
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            if r[i - 1] == h[j - 1]:
                d[i][j] = d[i - 1][j - 1]
                continue
            c, s, de, ins = d[i - 1][j - 1]; sub = (c + 1, s + 1, de, ins)
            c, s, de, ins = d[i - 1][j]; dl = (c + 1, s, de + 1, ins)
            c, s, de, ins = d[i][j - 1]; it = (c + 1, s, de, ins + 1)
            d[i][j] = min(sub, dl, it)
    c, s, de, ins = d[len(r)][len(h)]
    return {"wer": round(100 * c / max(1, len(r)), 2), "sub": s, "del": de, "ins": ins, "ref_words": len(r)}


def _churn(pairs) -> tuple[int, int]:
    erased = shown = 0
    for old, new in pairs:
        k = 0
        while k < min(len(old), len(new)) and old[k] == new[k]:
            k += 1
        erased += len(old) - k
        shown += len(new) - k
    return erased, shown


def flicker(events: list[Event]) -> dict:
    """Ký tự đã hiện trên màn hình rồi bị xoá đi (bản tạm đổi ý), tính trên mỗi câu.

    - all: cả phần đuôi mờ (vốn được phép đổi).
    - stable: chỉ phần đậm đã "khoá" bị rút lại — đây là phần người xem thấy nhảy thật sự.
    - final_vs_draft: bản chốt khác phần đậm cuối cùng của bản tạm bao nhiêu.
    """
    p_all, p_st, p_fin = [], [], []
    last_all: dict[int, str] = {}
    last_st: dict[int, str] = {}
    for e in events:
        if e.type == "draft":
            p_all.append((last_all.get(e.utt, ""), e.text)); last_all[e.utt] = e.text
            p_st.append((last_st.get(e.utt, ""), e.stable)); last_st[e.utt] = e.stable
        elif e.type == "final" and not e.provisional and e.utt in last_st:
            p_fin.append((last_st[e.utt], e.text))
    ea, sa = _churn(p_all)
    es, ss = _churn(p_st)
    ef, sf = _churn(p_fin)
    return {"drafts": len(p_all), "erased_per_100": round(100 * ea / max(1, sa), 1),
            "stable_erased_per_100": round(100 * es / max(1, ss), 1),
            "final_rewrites_stable_per_100": round(100 * ef / max(1, ss), 1)}


def stats(m: Metrics) -> dict:
    out = {}
    for stage, xs in sorted(m.samples.items()):
        ms = sorted(x * 1000 for x in xs)
        out[stage] = {"n": len(ms), "p50": round(statistics.median(ms)), "p95": round(ms[min(len(ms) - 1, int(len(ms) * 0.95))]),
                      "max": round(ms[-1])}
    return out


def run_once(a, label: str) -> dict:
    cfg = Cfg()
    p = cfg.policy
    p.k, p.step, p.hold_last = a.k or p.k, a.step or p.step, p.hold_last if a.hold is None else a.hold
    p.force_prefix = not a.no_force_prefix
    cfg.stab.agree = a.agree or cfg.stab.agree
    vad, asr, mt, mt_final, punct, refiner = cli.build(a, cfg)
    events: list[Event] = []
    metrics = Metrics()
    engine = Engine(cfg, asr, vad, mt, events.append, metrics, final_translator=mt_final, punct=punct, refiner=refiner)
    t0 = time.perf_counter()
    for chunk, t_in in WavSource(a.wav, cfg.audio.chunk_ms, realtime=not a.fast):
        engine.push(chunk, t_in)
    engine.close()
    wall = time.perf_counter() - t0

    finals: dict[int, Event] = {}
    for e in events:
        if e.type == "final" and not e.provisional:
            finals[e.utt] = e
    sents = [finals[k] for k in sorted(finals) if finals[k].src.strip()]
    en_final = " ".join(e.src for e in sents)
    en_asr = " ".join(e.asr for e in sents)
    vi = " ".join(e.text for e in sents)
    reasons: dict[str, int] = {}
    for e in sents:
        reasons[e.reason] = reasons.get(e.reason, 0) + 1
    res = {
        "label": label, "wav": a.wav, "realtime": not a.fast, "wall_s": round(wall, 1),
        "config": {"asr": cfg.asr.dir.name, "punct": type(punct).__name__, "whisper": cfg.whisper.model,
                   "k": p.k, "step": p.step, "hold": p.hold_last, "agree": cfg.stab.agree,
                   "force_prefix": p.force_prefix, "seg": vars(cfg.seg)},
        "sentences": {"n": len(sents), "avg_words": round(statistics.mean([len(e.src.split()) for e in sents]), 1) if sents else 0,
                      "by_reason": reasons},
        "flicker": flicker(events),
        "latency_ms": stats(metrics),
        "text": {"en_final": en_final, "en_zipformer": en_asr, "vi": vi},
        "per_sentence": [{"utt": e.utt, "reason": e.reason, "zipformer": e.asr, "en": e.src, "vi": e.text} for e in sents],
    }
    if a.ref_en:
        ref = Path(a.ref_en).read_text(encoding="utf-8-sig")
        res["wer_final"] = wer(ref, en_final)
        res["wer_zipformer"] = wer(ref, en_asr)
    if a.ref_vi:
        try:
            import sacrebleu
            ref_vi = Path(a.ref_vi).read_text(encoding="utf-8-sig").strip()
            res["bleu"] = round(sacrebleu.corpus_bleu([vi], [[ref_vi]]).score, 2)
            res["chrf"] = round(sacrebleu.corpus_chrf([vi], [[ref_vi]]).score, 2)
        except ImportError:
            res["bleu"] = res["chrf"] = "pip install sacrebleu"
    return res


def show(rs: list[dict]) -> None:
    def g(r, *path, default="-"):
        for p in path:
            if not isinstance(r, dict) or p not in r:
                return default
            r = r[p]
        return r
    rows = [
        ("WER cuối (%)", lambda r: g(r, "wer_final", "wer")),
        ("  thay/xoá/chèn", lambda r: "/".join(str(g(r, "wer_final", k)) for k in ("sub", "del", "ins"))),
        ("WER Zipformer (%)", lambda r: g(r, "wer_zipformer", "wer")),
        ("BLEU / chrF", lambda r: f"{g(r, 'bleu')} / {g(r, 'chrf')}"),
        ("số câu", lambda r: g(r, "sentences", "n")),
        ("từ / câu", lambda r: g(r, "sentences", "avg_words")),
        ("lý do tách", lambda r: " ".join(f"{k}:{v}" for k, v in g(r, "sentences", "by_reason", default={}).items())),
        ("nhấp nháy /100 ký tự", lambda r: g(r, "flicker", "erased_per_100")),
        ("  phần đậm bị rút lại", lambda r: g(r, "flicker", "stable_erased_per_100")),
        ("  bản chốt sửa phần đậm", lambda r: g(r, "flicker", "final_rewrites_stable_per_100")),
        ("e2e_draft p50/p95", lambda r: f"{g(r, 'latency_ms', 'e2e_draft', 'p50')}/{g(r, 'latency_ms', 'e2e_draft', 'p95')}"),
        ("e2e_provisional p50/p95", lambda r: f"{g(r, 'latency_ms', 'e2e_provisional', 'p50')}/{g(r, 'latency_ms', 'e2e_provisional', 'p95')}"),
        ("e2e_final p50/p95", lambda r: f"{g(r, 'latency_ms', 'e2e_final', 'p50')}/{g(r, 'latency_ms', 'e2e_final', 'p95')}"),
        ("seg_delay p50/p95", lambda r: f"{g(r, 'latency_ms', 'seg_delay', 'p50')}/{g(r, 'latency_ms', 'seg_delay', 'p95')}"),
        ("whisper p50/p95", lambda r: f"{g(r, 'latency_ms', 'whisper', 'p50')}/{g(r, 'latency_ms', 'whisper', 'p95')}"),
    ]
    w = 26
    print("\n" + "chỉ số".ljust(w) + "".join(r["label"].ljust(w) for r in rs))
    for name, f in rows:
        print(name.ljust(w) + "".join(str(f(r)).ljust(w) for r in rs))
    if any(not r["realtime"] for r in rs):
        print("(chạy --fast: các số độ trễ không có ý nghĩa)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", required=True)
    ap.add_argument("--ref-en")
    ap.add_argument("--ref-vi")
    ap.add_argument("--fast", action="store_true", help="chạy nhanh hơn thời gian thực (bỏ qua độ trễ)")
    ap.add_argument("--ablation", action="store_true",
                    help="chạy 3 cấu hình: chỉ VAD | + dấu câu | + dấu câu + Whisper")
    ap.add_argument("--out", default=str(ROOT / "logs"))
    ap.add_argument("--k", type=int, help="policy wait-k (mặc định theo config)")
    ap.add_argument("--step", type=int)
    ap.add_argument("--hold", type=int)
    ap.add_argument("--agree", type=int, help="LocalAgreement-N của Stabilizer")
    ap.add_argument("--no-force-prefix", action="store_true", help="tắt ép phần đã khoá (để so sánh)")
    ap.add_argument("--sweep-k", action="store_true", help="chạy k = 2..6 (E4: vẽ chất lượng theo độ trễ)")
    ap.add_argument("--label", default="hiện tại")
    cli.add_model_args(ap)
    a = ap.parse_args()

    configs = [(a.label, {})]
    if a.sweep_k:
        configs = [(f"k={k}", {"k": k}) for k in range(2, 7)]
    if a.ablation:
        configs = [("chỉ VAD", {"no_punct": True, "whisper": "off"}),
                   ("+ dấu câu", {"no_punct": False, "whisper": "off"}),
                   (f"+ Whisper {a.whisper if a.whisper != 'off' else 'small.en'}",
                    {"no_punct": False, "whisper": a.whisper if a.whisper != "off" else "small.en"})]
    results = []
    for label, over in configs:
        aa = argparse.Namespace(**{**vars(a), **over})
        print(f"\n=== {label} ===")
        results.append(run_once(aa, label))
    show(results)
    Path(a.out).mkdir(exist_ok=True)
    out = Path(a.out) / f"eval-{Path(a.wav).stem}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nđã ghi:", out)


if __name__ == "__main__":
    main()
