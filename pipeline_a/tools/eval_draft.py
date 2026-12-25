"""Đo chất lượng BẢN DỊCH TẠM (draft) của Pipeline A.

    python tools/eval_draft.py --split dev --talks 3 --label mốc
    python tools/eval_draft.py --split dev --talks 3 --label "k=3" --set policy.k=3

Bản tạm chỉ dịch phần đã nghe nên không có đáp án chuẩn cho nửa câu. Script phát lại các bài PhoST và so bản tạm với hai "đáp án thay thế":
  - bản CHỐT TẠM (provisional): cùng chữ Zipformer, nhưng dịch cả câu bằng beam 4. Sai khác với bản tạm cho biết
    cái giá của việc dịch dở dang (và beam 1), không lẫn lỗi nhận dạng.
  - bản CHỐT (Whisper nghe lại rồi dịch beam 4): sai khác gồm cả lỗi nhận dạng của Zipformer.

Các chỉ số (tính trên toàn bộ câu của các bài):
  1. Bản tạm CUỐI CÙNG của mỗi câu (trước lúc chốt) so với hai đáp án trên: chrF++, BLEU.
  2. Phần ĐÃ KHOÁ (chữ đậm) của bản tạm cuối: người xem tin vào phần này, nên nó phải đúng. Chỉ số độ chính xác chrF (beta=0):
     bao nhiêu phần nội dung hiện ra có trong đáp án (không phạt phần chưa dịch tới).
  3. Đường cong theo mức đã nghe: độ chính xác của MỌI bản tạm, chia theo tỉ lệ từ của câu đã nghe (0–25%, 25–50%, 50–75%, 75–100%).
  4. Số từ đã nghe khi bản tạm đầu tiên hiện ra (độ chờ của chính sách wait-k), số bản tạm mỗi câu, tỉ lệ câu có bản tạm.
  5. Nhấp nháy (đã có từ eval_stream): chữ hiện rồi bị xoá. Điều kiện ràng buộc: cải thiện nội dung không được làm chữ nhảy nhiều hơn.

Kết quả ghi ở logs/eval_draft-<thời điểm>.json; chạy lại với cấu hình khác (--set, --label) để so sánh.
Mặc định chạy đúng nhịp thời gian thật (mỗi bài ~3 phút), vì bản tạm phụ thuộc việc dịch có kịp hay không. --fast để thử nhanh.
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import eval_stream as es                     # noqa: E402
import main as cli                           # noqa: E402
from engine.config import Cfg                # noqa: E402
from engine.metrics import Metrics           # noqa: E402
from engine.pipeline import Engine           # noqa: E402

BUCKETS = [(0.0, 0.25), (0.25, 0.5), (0.5, 0.75), (0.75, 1.01)]


def parse_sets(items: list[str]) -> list[tuple[str, str, object]]:
    out = []
    for it in items:
        k, _, v = it.partition("=")
        sec, _, name = k.partition(".")
        try:
            val: object = json.loads(v)
        except json.JSONDecodeError:
            val = v
        out.append((sec, name, val))
    return out


def run_talk(a: argparse.Namespace, wav: Path, sets) -> tuple[list, Metrics]:
    cfg = Cfg()
    for sec, name, val in sets:
        obj = getattr(cfg, sec)
        if not hasattr(obj, name):
            sys.exit(f"Không có tham số {sec}.{name}")
        setattr(obj, name, val)
    if a.fast:
        cfg.whisper.max_backlog = 100000          # chế độ nhanh: đừng bỏ lượt Whisper vì hàng đợi dài (xem eval_phost_a.py)
    vad, asr, mt, mt_final, punct, refiner = cli.build(a, cfg)
    events: list = []
    metrics = Metrics()
    engine = Engine(cfg, asr, vad, mt, events.append, metrics, final_translator=mt_final, punct=punct, refiner=refiner)
    for chunk, t_in in es.WavSource(str(wav), cfg.audio.chunk_ms, realtime=not a.fast):
        engine.push(chunk, t_in)
    engine.close()
    return events, metrics


def collect(events: list) -> list[dict]:
    """Gom sự kiện theo câu: các bản tạm, bản chốt tạm (provisional), bản chốt."""
    by: dict[int, dict] = {}
    for e in events:
        d = by.setdefault(e.utt, {"drafts": [], "prov": None, "final": None})
        if e.type == "draft":
            d["drafts"].append(e)
        elif e.type == "final":
            d["prov" if e.provisional else "final"] = e
    out = []
    for utt in sorted(by):
        d = by[utt]
        f = d["final"]
        if f is None or not f.text.strip() or not f.asr.strip():
            continue
        out.append({"utt": utt, "n_full": len(f.asr.split()), **d})
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    ap.add_argument("--data", default=str(ROOT / "samples" / "phost"))
    ap.add_argument("--talks", type=int, default=3, help="số bài đầu tiên")
    ap.add_argument("--fast", action="store_true", help="phát nhanh hơn thời gian thật (chỉ để thử)")
    ap.add_argument("--set", nargs="*", default=[], help="khu.tham_so=giá_trị, vd. policy.k=3")
    ap.add_argument("--label", default="")
    cli.add_model_args(ap)
    a = ap.parse_args()
    sets = parse_sets(a.set)

    folder = Path(a.data) / a.split
    talks = sorted(p.name[:-len(".segments.json")] for p in folder.glob("*.segments.json"))[:a.talks]
    if not talks:
        sys.exit(f"Không có clip trong {folder}. Chạy: python tools/fetch_phost.py --split {a.split} --talks 0")

    import sacrebleu
    from sacrebleu.metrics import CHRF
    chrf = CHRF(word_order=2)                    # chrF++ chuẩn
    chrf_p = CHRF(word_order=2, beta=0)          # chỉ xét độ chính xác: nội dung hiện ra có trong đáp án không

    sents: list[dict] = []
    flick_all = []
    lat: dict[str, list[float]] = {}
    t0 = time.time()
    for tid in talks:
        events, metrics = run_talk(a, folder / f"{tid}.wav", sets)
        got = collect(events)
        sents += got
        flick_all.append(es.flicker(events))
        for st, v in es.stats(metrics).items():
            lat.setdefault(st, []).append(v["p50"])
        print(f"  {tid}: {len(got)} câu, {sum(1 for s in got if s['drafts'])} câu có bản tạm", flush=True)

    with_draft = [s for s in sents if s["drafts"]]
    res: dict = {"label": a.label, "split": a.split, "talks": talks, "set": a.set, "asr": a.asr, "whisper": a.whisper,
                 "fast": a.fast, "minutes": round((time.time() - t0) / 60, 1),
                 "sentences": len(sents), "with_draft": len(with_draft)}

    def score(hyps, refs):
        return {"chrf": round(chrf.corpus_score(hyps, [refs]).score, 2), "bleu": round(sacrebleu.corpus_bleu(hyps, [refs]).score, 2),
                "precision": round(chrf_p.corpus_score(hyps, [refs]).score, 2)}

    # 1, 2: bản tạm cuối cùng và phần đã khoá của nó
    last = [(s["drafts"][-1], s) for s in with_draft]
    fin = [s["final"].text for _, s in last]
    prov_pairs = [(d, s) for d, s in last if s["prov"] is not None]
    res["last_draft_vs_final"] = score([d.text for d, _ in last], fin)
    res["last_draft_vs_provisional"] = score([d.text for d, s in prov_pairs], [s["prov"].text for _, s in prov_pairs]) if prov_pairs else None
    st_pairs = [(d, s) for d, s in last if d.stable.strip()]
    res["locked_vs_final"] = score([d.stable for d, _ in st_pairs], [s["final"].text for _, s in st_pairs]) if st_pairs else None
    res["locked_vs_provisional"] = (score([d.stable for d, s in st_pairs if s["prov"] is not None],
                                          [s["prov"].text for d, s in st_pairs if s["prov"] is not None])
                                    if any(s["prov"] is not None for _, s in st_pairs) else None)
    # mốc tham chiếu: bản chốt tạm (Zipformer, dịch cả câu) khác bản chốt Whisper bao nhiêu (= phần lỗi do nhận dạng)
    pp = [s for s in sents if s["prov"] is not None]
    res["provisional_vs_final"] = score([s["prov"].text for s in pp], [s["final"].text for s in pp]) if pp else None

    # 3: đường cong theo mức đã nghe (độ chính xác của mọi bản tạm so với bản chốt)
    curve = []
    for lo, hi in BUCKETS:
        hyps, refs = [], []
        for s in with_draft:
            for e in s["drafts"]:
                f = len(e.src.split()) / max(1, s["n_full"])
                if lo <= f < hi and e.text.strip():
                    hyps.append(e.text)
                    refs.append(s["final"].text)
        curve.append({"da_nghe": f"{int(lo * 100)}-{min(100, int(hi * 100))}%", "so_ban_tam": len(hyps),
                      "precision_vs_final": round(chrf_p.corpus_score(hyps, [refs]).score, 2) if hyps else None})
    res["curve"] = curve

    # 4: độ chờ và độ dày của bản tạm
    first_words = [len(s["drafts"][0].src.split()) for s in with_draft]
    frac_last = [min(1.0, len(s["drafts"][-1].src.split()) / max(1, s["n_full"])) for s in with_draft]
    res["wait"] = {"tu_da_nghe_khi_ban_tam_dau_hien_p50": statistics.median(first_words) if first_words else None,
                   "ti_le_cau_co_ban_tam": round(len(with_draft) / max(1, len(sents)), 3),
                   "ban_tam_moi_cau": round(statistics.mean(len(s["drafts"]) for s in with_draft), 1) if with_draft else None,
                   "ti_le_cau_nghe_duoc_o_ban_tam_cuoi": round(statistics.mean(frac_last), 2) if frac_last else None}

    # 5: nhấp nháy và độ trễ
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    res["flicker"] = {k: avg([f[k] for f in flick_all]) for k in ("erased_per_100", "stable_erased_per_100", "final_rewrites_stable_per_100")}
    res["latency_p50_ms"] = {k: avg(lat[k]) for k in ("e2e_draft", "mt_draft", "seg_delay") if k in lat}

    print(f"\n=== bản tạm [{a.label or '-'}] {a.split}, {len(talks)} bài, {len(sents)} câu ({len(with_draft)} có bản tạm) ===")
    print("1. Bản tạm CUỐI so với bản chốt Whisper      :", res["last_draft_vs_final"])
    print("   ... so với bản chốt tạm (cùng chữ Zipformer):", res["last_draft_vs_provisional"])
    print("   (mốc) bản chốt tạm so với bản chốt Whisper :", res["provisional_vs_final"], "← phần sai khác do nhận dạng")
    print("2. Phần ĐÃ KHOÁ so với bản chốt              :", res["locked_vs_final"])
    print("   ... so với bản chốt tạm                    :", res["locked_vs_provisional"])
    print("3. Đường cong (độ chính xác theo mức đã nghe):")
    for c in curve:
        print(f"     đã nghe {c['da_nghe']:>8}: {c['precision_vs_final']}  ({c['so_ban_tam']} bản tạm)")
    print("4. Độ chờ:", res["wait"])
    print("5. Nhấp nháy:", res["flicker"], "| độ trễ p50 (ms):", res["latency_p50_ms"])
    out = ROOT / "logs" / f"eval_draft-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("đã ghi", out)


if __name__ == "__main__":
    main()
