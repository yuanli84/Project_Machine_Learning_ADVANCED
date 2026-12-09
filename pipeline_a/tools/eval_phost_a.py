"""Đo Pipeline A trên nhiều bài PhoST (giọng người thật) và gộp kết quả.

Chuẩn bị clip (một lần): python tools/fetch_phost.py --split dev --talks 0   (và --split test)

  python tools/eval_phost_a.py --split dev --talks 8 --fast --label baseline
  python tools/eval_phost_a.py --split dev --talks 8 --fast --asr big --label "Zipformer lớn"
  python tools/eval_phost_a.py --split dev --talks 8 --fast --set whisper.pad_s=0.8 --label "pad 0,8"
  python tools/eval_phost_a.py --split test --label "cấu hình cuối"          # thời gian thực: có số độ trễ

--set khu.tham_so=giá_trị đổi một tham số trong engine/config.py (vd. seg.max_words=30, policy.k=5) mà không sửa code.
Chỉ số gộp: WER = tổng lỗi / tổng số từ mẫu của mọi bài; BLEU, chrF = cấp bài (ghép cả bài, vì app tách câu khác bản mẫu);
độ trễ = trung bình p50 / p95 của các bài (chỉ có nghĩa khi không chạy --fast); độ nhấp nháy = trung bình các bài.
Kết quả: logs/phost-a-<split>-<thời điểm>.json
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import eval_stream as es                            # noqa: E402
import main as cli                                  # noqa: E402
from engine.config import Cfg                       # noqa: E402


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


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    ap.add_argument("--data", default=str(ROOT / "samples" / "phost"))
    ap.add_argument("--talks", type=int, default=0, help="số bài đầu tiên (0 = tất cả)")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--k", type=int); ap.add_argument("--step", type=int); ap.add_argument("--hold", type=int)
    ap.add_argument("--agree", type=int); ap.add_argument("--no-force-prefix", action="store_true")
    ap.add_argument("--set", nargs="*", default=[], help="khu.tham_so=giá_trị, vd. whisper.pad_s=0.8")
    ap.add_argument("--label", default="")
    cli.add_model_args(ap)
    a = ap.parse_args()

    # --fast đẩy âm thanh nhanh hơn thời gian thực: hàng đợi Whisper dài ra và cơ chế max_backlog (cho máy yếu đuổi kịp)
    # sẽ bỏ lượt hai của phần lớn câu, làm WER đo được sai hẳn (đo thử: 17,3% thay vì 6,25%). Khi đo chất lượng ở chế độ
    # nhanh thì tắt cơ chế đó; chạy thời gian thực (không --fast) mới đo được cả độ trễ lẫn tỉ lệ câu bị bỏ lượt hai thật.
    if a.fast and not any(s.startswith("whisper.max_backlog") for s in a.set):
        a.set.append("whisper.max_backlog=100000")
    sets = parse_sets(a.set)
    base_cfg = Cfg

    def patched_cfg():
        c = base_cfg()
        for sec, name, val in sets:
            obj = getattr(c, sec)
            if not hasattr(obj, name):
                sys.exit(f"Không có tham số {sec}.{name}")
            setattr(obj, name, val)
        return c
    # run_once tạo Cfg() mới cho mỗi bài. Lưu ý: cli.build() thay cả khu asr (theo --asr) và whisper.model (theo --whisper),
    # nên chọn model bằng --asr / --whisper; --set dùng cho các tham số khác.
    es.Cfg = patched_cfg

    folder = Path(a.data) / a.split
    talks = sorted(p.name[:-len(".segments.json")] for p in folder.glob("*.segments.json"))
    if a.talks:
        talks = talks[:a.talks]
    import sacrebleu
    errs = refw = sub = dele = ins = errs_z = 0
    hyp_vi, ref_vi, per = [], [], []
    lat: dict[str, list[tuple[int, int]]] = {}
    flick: dict[str, list[float]] = {}
    reasons: dict[str, int] = {}
    t0 = time.time()
    for tid in talks:
        aa = argparse.Namespace(**{**vars(a), "wav": str(folder / f"{tid}.wav"),
                                   "ref_en": str(folder / f"{tid}.en.txt"), "ref_vi": str(folder / f"{tid}.vi.txt")})
        r = es.run_once(aa, a.label or tid)
        w, wz = r["wer_final"], r["wer_zipformer"]
        errs += round(w["wer"] * w["ref_words"] / 100); refw += w["ref_words"]
        sub += w["sub"]; dele += w["del"]; ins += w["ins"]
        errs_z += round(wz["wer"] * wz["ref_words"] / 100)
        hyp_vi.append(r["text"]["vi"]); ref_vi.append(Path(aa.ref_vi).read_text(encoding="utf-8-sig").strip().replace("\n", " "))
        for st, v in r["latency_ms"].items():
            lat.setdefault(st, []).append((v["p50"], v["p95"]))
        for k, v in r["flicker"].items():
            if k != "drafts":
                flick.setdefault(k, []).append(v)
        for k, v in r["sentences"]["by_reason"].items():
            reasons[k] = reasons.get(k, 0) + v
        per.append({"talk": tid, "wer": w["wer"], "wer_zipformer": wz["wer"], "bleu": r.get("bleu"), "sents": r["sentences"]["n"]})
        print(f"  {tid}: WER {w['wer']}% (Zipformer {wz['wer']}%), BLEU {r.get('bleu')}", flush=True)
        cfg_used = r["config"]

    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    res = {
        "label": a.label, "split": a.split, "talks": len(per), "fast": a.fast, "set": a.set,
        "config": cfg_used, "final_nllb": a.final_nllb,
        "wer": round(100 * errs / max(1, refw), 2), "wer_zipformer": round(100 * errs_z / max(1, refw), 2),
        "sub_del_ins": [sub, dele, ins], "ref_words": refw,
        "bleu": round(sacrebleu.corpus_bleu(hyp_vi, [ref_vi]).score, 2),
        "chrf": round(sacrebleu.corpus_chrf(hyp_vi, [ref_vi], word_order=2).score, 2),
        "latency_ms": {k: {"p50": avg([x[0] for x in v]), "p95": avg([x[1] for x in v])} for k, v in lat.items()},
        "flicker": {k: avg(v) for k, v in flick.items()}, "reasons": reasons,
        "minutes": round((time.time() - t0) / 60, 1), "per_talk": per,
    }
    print(f"\n[{a.label}] {a.split}, {len(per)} bài: WER {res['wer']}% (Zipformer {res['wer_zipformer']}%), "
          f"thay/xoá/chèn {sub}/{dele}/{ins}, BLEU {res['bleu']}, chrF++ {res['chrf']}")
    for k in ("e2e_draft", "e2e_provisional", "e2e_final", "whisper"):
        if k in res["latency_ms"]:
            print(f"  {k}: p50 {res['latency_ms'][k]['p50']} ms, p95 {res['latency_ms'][k]['p95']} ms")
    print("  nhấp nháy:", res["flicker"], "| lý do tách:", reasons)
    out = ROOT / "logs" / f"phost-a-{a.split}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("đã ghi", out)


if __name__ == "__main__":
    main()
