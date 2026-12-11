"""Đo chất lượng BẢN DỊCH TẠM của Pipeline A trên file wav mẫu, để mỗi lần cải thiện đều có số so sánh.

Chạy file wav theo đúng thời gian thực qua LivePipeline (giống tools/bench.py), ghi lại mọi sự kiện kèm thời điểm, rồi tính
cho từng câu: bản tạm cuối (cái người xem đang đọc ngay trước khi câu được chốt) so với bản chốt (cái họ thấy cuối cùng).

Ba nhóm số (định nghĩa chi tiết ở metrics.py):
  1. final_change_pct  % chữ đang hiện trên màn hình bị đổi khi chốt câu (và riêng phần đã "khoá", đáng lẽ không bao giờ đổi)
  2. similarity_pct    bản tạm cuối giống bản chốt bao nhiêu % (+ prefix_agree_pct, exact_match_pct)
  3. độ trễ            first_vi, draft_lag, prov_delay, final_wait (lấy từ pipe.metrics) + draft_visible_ms (bản tạm hiện bao lâu)
  kèm erased_per_100_words: độ "nhảy" trong lúc đang nói (chữ đã hiện rồi bị xoá).

Cách dùng (dùng đúng Python 3.10 của dự án):
  python <thư mục bước 1>/measure_draft.py --label 00-co-so --runs 3
  python <thư mục bước 1>/measure_draft.py --label 02-giu-tu-chuc-nang --set policy.hold_function_words=true --out-dir <thư mục bước 2>/results
  python <thư mục bước 1>/measure_draft.py --compare 00-co-so 02-giu-tu-chuc-nang     # tự tìm kết quả trong mọi bước
Kết quả ghi vào <out-dir>/<label>.json và thêm một dòng vào <out-dir>/summary.csv (mặc định: results/ cạnh file này). Nên chạy ít nhất 3 lần (--runs 3): thời gian
thực làm các con số dao động nhẹ, bảng in cả trung vị lẫn [min–max].
Lúc đo đừng mở thêm việc nặng trên máy (app dịch đang chạy nền thì được, miễn là không đang dịch): CPU tranh nhau làm sai độ trễ.
"""
from __future__ import annotations
import argparse
import csv
import datetime as dt
import json
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# thư mục gốc của các thí nghiệm (cai-thien-ban-dich-tam), mỗi bước một thư mục con; công cụ này nằm trong thư mục của bước 1
EXP = next(p for p in (HERE, *HERE.parents) if p.name == "cai-thien-ban-dich-tam")
PROJECT = EXP.parent
PIPE = PROJECT / "backend" / "pipeline_a"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(PIPE))
sys.path.insert(0, str(PIPE / "tools"))

from metrics import compare_draft_final, erased_words, median_over_runs, norm_words, paired, summarize  # noqa: E402

DEFAULT_RESULTS = HERE / "results"
LATENCY_KEYS = ["first_vi", "draft_lag", "prov_delay", "final_wait"]
# chiều tốt hơn của từng chỉ số: "down" = nhỏ hơn là tốt, "up" = lớn hơn là tốt, "" = chỉ để tham khảo
SHOW = [
    ("final_change_pct", "down", "% chữ đang hiện bị đổi khi chốt"),
    ("final_change_stable_pct", "down", "% chữ đã khoá bị đổi khi chốt"),
    ("similarity_pct", "up", "% bản tạm cuối giống bản chốt"),
    ("prefix_agree_pct", "up", "% phần đầu giống bản chốt"),
    ("exact_match_pct", "up", "% câu bản tạm cuối = bản chốt"),
    ("coverage_pct", "", "độ dài bản tạm / bản chốt (%)"),
    ("erased_per_100_words", "down", "chữ bị xoá lúc đang nói /100 chữ"),
    ("draft_visible_ms_p50", "", "bản tạm hiện trước khi chốt (ms, p50)"),
    ("lat_first_vi", "down", "bắt đầu nói → chữ Việt đầu (ms, p50)"),
    ("lat_draft_lag", "down", "chữ Anh mới → bản tạm (ms, p50)"),
    ("lat_prov_delay", "down", "hết câu → bản chốt tạm (ms, p50)"),
    ("lat_final_wait", "down", "chốt câu → bản Whisper (ms, p50)"),
    ("wer_final", "down", "tỉ lệ lỗi từ của câu Anh (để chắc ASR không hỏng)"),
    # chỉ có ở bộ mô phỏng văn bản (simulate_draft.py): độ trễ tính bằng "số từ Anh", và chất lượng bản chốt
    ("first_draft_at_word", "down", "chữ Việt đầu hiện khi đã nghe bao nhiêu từ Anh"),
    ("mean_lag_words", "down", "độ trễ trung bình của phụ đề (số từ Anh)"),
    ("final_bleu", "up", "BLEU bản chốt so với bản dịch tham chiếu"),
]


def build_utterances(events: list[tuple[float, dict]]) -> tuple[list[dict], dict]:
    """Từ chuỗi sự kiện có thời điểm → danh sách các câu đã đo + vài số đếm."""
    drafts: dict[int, list[tuple[float, dict]]] = {}
    finals: dict[int, list[tuple[float, dict]]] = {}
    for t, e in events:
        if e["type"] == "draft":
            drafts.setdefault(e["utt"], []).append((t, e))
        elif e["type"] == "final":
            finals.setdefault(e["utt"], []).append((t, e))
    out: list[dict] = []
    no_draft = no_final = 0
    for utt in sorted(set(drafts) | set(finals)):
        fin = [(t, e) for t, e in finals.get(utt, []) if e["text"].strip()]
        dr = drafts.get(utt, [])
        if not fin:
            no_final += bool(dr)
            continue
        if not dr:
            no_draft += 1
            continue
        t_first_final, _ = fin[0]
        before = [(t, e) for t, e in dr if t <= t_first_final] or dr
        last_t, last = before[-1]
        words = norm_words(last["stable"] + " " + last["tail"])
        final_ev = fin[-1][1]
        final_words = norm_words(final_ev["text"])
        if not words or not final_words:
            continue
        rec = compare_draft_final(words, final_words, len(norm_words(last["stable"])))
        ds, fs = norm_words(last["src"]), norm_words(final_ev["src"])
        rec.update(
            utt=utt,
            erased=erased_words([w for w in (norm_words(e["stable"] + " " + e["tail"]) for _, e in before) if w]),
            n_updates=len(before),
            src_differs=fs[:len(ds)] != ds,        # Whisper sửa câu tiếng Anh trong phần bản tạm đã dựa vào?
            visible_ms=round((t_first_final - before[0][0]) * 1000, 1),
            draft=" ".join(words),
            final=final_ev["text"],
            src_draft=last["src"],
            src_final=final_ev["src"],
        )
        out.append(rec)
    return out, {"utts_without_draft": no_draft, "drafts_without_final": no_final}


def apply_sets(cfg, sets: list[str]) -> None:
    """Áp các --set a.b=giá trị lên Cfg (bench.set_path hiểu bool/int/float/str; thêm Path cho đường dẫn model)."""
    from bench import set_path
    for item in sets:
        k, v = item.split("=", 1)
        obj = cfg
        for part in k.split(".")[:-1]:
            obj = getattr(obj, part)
        if isinstance(getattr(obj, k.split(".")[-1]), Path):
            setattr(obj, k.split(".")[-1], Path(v))
        else:
            set_path(cfg, k, v)


def run_once(wav: Path, sets: list[str], glossary: Path) -> dict:
    from bench import wer
    from engine.capture import WavSource
    from engine.config import Cfg
    from engine.pipeline import LivePipeline
    from main import load_glossary_csv

    cfg = Cfg()
    apply_sets(cfg, sets)
    events: list[tuple[float, dict]] = []
    pipe = LivePipeline(cfg, lambda e: events.append((time.perf_counter(), e)), lambda *a: None)
    pipe.set_glossary(load_glossary_csv(glossary))
    if pipe.whisper.enabled:
        pipe.whisper.warm_up()
    pipe.run(WavSource(wav, cfg.capture, realtime=True), threading.Event())

    utts, counts = build_utterances(events)
    snap = pipe.metrics.snapshot()
    lat = {f"lat_{k}": snap.get(k, {}).get("p50") for k in LATENCY_KEYS}
    lat.update({f"lat_{k}_p95": snap.get(k, {}).get("p95") for k in LATENCY_KEYS})
    out = {"utts": utts, "latency": lat, **counts}
    ref = wav.with_suffix(".txt")
    if ref.exists():
        final_src = {}
        for _, e in events:
            if e["type"] == "final" and e["src"].strip():
                final_src[e["utt"]] = e["src"]
        out["wer_final"] = round(wer(ref.read_text(encoding="utf-8"), " ".join(final_src[u] for u in sorted(final_src))), 3)
    return out


def measure(wavs: list[Path], sets: list[str], glossary: Path, runs: int) -> dict:
    per_run: list[dict] = []          # mỗi phần tử: số liệu gộp mọi wav của một lần chạy
    per_wav_runs: dict[str, list[dict]] = {w.name: [] for w in wavs}
    first_run_utts: list[dict] = []
    for r in range(runs):
        all_utts: list[dict] = []
        lat_sum: dict[str, list[float]] = {}
        wer_vals: list[float] = []
        extra = {"utts_without_draft": 0, "drafts_without_final": 0}
        for w in wavs:
            print(f"  lần {r + 1}/{runs}: {w.name} ...", flush=True)
            res = run_once(w, sets, glossary)
            for u in res["utts"]:
                u["wav"] = w.name
            all_utts += res["utts"]
            for k, v in res["latency"].items():
                if v is not None:
                    lat_sum.setdefault(k, []).append(v)
            if "wer_final" in res:
                wer_vals.append(res["wer_final"])
            for k in extra:
                extra[k] += res[k]
            per_wav_runs[w.name].append({**summarize(res["utts"]), **res["latency"], "wer_final": res.get("wer_final")})
        row = {**summarize(all_utts), **extra}
        # độ trễ: trung vị giữa hai file wav (mỗi file đã là p50 của chính nó)
        row.update({k: sorted(v)[len(v) // 2] for k, v in lat_sum.items()})
        if wer_vals:
            row["wer_final"] = round(sum(wer_vals) / len(wer_vals), 3)
        per_run.append(row)
        if r == 0:
            first_run_utts = all_utts
    return {
        "summary": median_over_runs(per_run),
        "per_wav": {n: median_over_runs([{k: v for k, v in x.items() if v is not None} for x in rs])
                    for n, rs in per_wav_runs.items()},
        "runs_raw": per_run,
        "utterances": first_run_utts,
    }


def fmt(m: dict | None, key: str) -> str:
    if not m or key not in m:
        return "—"
    x = m[key]
    med, lo, hi = x["median"], x["min"], x["max"]
    return f"{med}" if lo == hi else f"{med} [{lo}–{hi}]"


def print_summary(label: str, res: dict) -> None:
    print(f"\n=== {label}: {res['summary'].get('utts', {}).get('median', '?')} câu ===")
    for key, better, desc in SHOW:
        arrow = {"down": "↓", "up": "↑", "": " "}[better]
        print(f"  {arrow} {desc:50s} {fmt(res['summary'], key)}")
    s = res["summary"]
    print(f"    câu Whisper sửa tiếng Anh: {fmt(s, 'asr_changed_utts')} câu, bản tạm đổi {fmt(s, 'asr_changed_change_pct')}%"
          f"   | câu giữ nguyên tiếng Anh: {fmt(s, 'asr_same_utts')} câu, bản tạm đổi {fmt(s, 'asr_same_change_pct')}%")


def show_utterances(utts: list[dict], limit: int) -> None:
    worst = sorted(utts, key=lambda u: (-u["changed"], u["utt"]))[:limit]
    print(f"\n{len(worst)} câu bị đổi nhiều nhất khi chốt:")
    for u in worst:
        print(f"  [{u['wav']} #{u['utt']}] đổi {u['changed']}/{u['n_draft']} chữ, Whisper sửa Anh: {u['src_differs']}")
        print(f"     tạm : {u['draft']}")
        print(f"     chốt: {u['final']}")


def save(label: str, sets: list[str], wavs: list[Path], runs: int, res: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now().isoformat(timespec="seconds")
    doc = {"label": label, "created": now, "sets": sets, "wavs": [w.name for w in wavs], "runs": runs, **res}
    (out_dir / f"{label}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    cols = [k for k, _, _ in SHOW]
    new = not (out_dir / "summary.csv").exists()
    with open(out_dir / "summary.csv", "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["label", "created", "sets", "runs", "utts"] + cols)
        w.writerow([label, now, " ".join(sets) or "(mặc định)", runs, fmt(res["summary"], "utts")]
                   + [res["summary"].get(c, {}).get("median", "") for c in cols])
    print(f"\nĐã ghi {out_dir / (label + '.json')} và thêm một dòng vào {out_dir / 'summary.csv'}")


def find_result(label: str) -> Path:
    """Tìm results/<label>.json trong thư mục của mọi bước (hoặc nhận thẳng đường dẫn file)."""
    if Path(label).is_file():
        return Path(label)
    hits = sorted(EXP.glob(f"*/results/{label}.json"))
    if not hits:
        raise SystemExit(f"Không thấy kết quả '{label}' trong {EXP}/*/results/")
    return hits[0]


def compare(labels: list[str]) -> None:
    docs = [json.loads(find_result(l).read_text(encoding="utf-8")) for l in labels]
    print(f"{'chỉ số':54s}" + "".join(f"{l:>22s}" for l in labels))
    for key, better, desc in SHOW:
        cells = []
        base = docs[0]["summary"].get(key, {}).get("median")
        for i, d in enumerate(docs):
            v = d["summary"].get(key, {}).get("median")
            if v is None:
                cells.append("—")
            elif i == 0 or base is None:
                cells.append(f"{v}")
            else:
                delta = round(v - base, 2)
                good = better and ((delta < 0) == (better == "down")) and delta != 0
                cells.append(f"{v} ({delta:+}){'✓' if good else ''}")
        arrow = {"down": "↓", "up": "↑", "": " "}[better]
        print(f"{arrow} {desc:52s}" + "".join(f"{c:>22s}" for c in cells))
    print("(✓ = tốt hơn mốc đầu tiên; ↓ nhỏ hơn là tốt, ↑ lớn hơn là tốt)")
    # so theo từng câu: một cải thiện chỉ nhờ một câu thì chưa đáng tin
    names = {"changed": "chữ bị đổi khi chốt", "erased": "chữ bị xoá lúc đang nói"}
    for label, d in zip(labels[1:], docs[1:]):
        p = paired(docs[0].get("utterances", []), d.get("utterances", []))
        print(f"\nTheo từng câu, {label} so với {labels[0]} ({p['matched']} câu ghép được, {p['unmatched']} không ghép được):")
        for k, name in names.items():
            x = p[k]
            share = f", câu lớn nhất chiếm {x['top_share_pct']}% chênh lệch" if x["top_share_pct"] is not None else ""
            sig = "" if x["sign_test_p"] is None else f", p = {x['sign_test_p']}" + (" (có ý nghĩa)" if x["sign_test_p"] < 0.05 else " (chưa có ý nghĩa)")
            print(f"  {name:26s} tốt hơn {x['better']} câu, tệ hơn {x['worse']}, bằng {x['same']}; tổng {x['total_delta']:+d} chữ{share}{sig}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", help="tên lần đo, dùng làm tên file kết quả (vd. 00-co-so)")
    ap.add_argument("--set", action="append", default=[], help="đổi tham số theo engine/config.py, vd. policy.k=4")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--wav", action="append", help="mặc định: samples/test_continuous.wav và samples/test_long.wav")
    ap.add_argument("--glossary", default=str(PROJECT / "glossary.csv"))
    ap.add_argument("--show", type=int, default=0, help="in thêm N câu bị đổi nhiều nhất khi chốt")
    ap.add_argument("--out-dir", default=str(DEFAULT_RESULTS), help="thư mục ghi kết quả; mỗi bước dùng results/ của riêng nó")
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--compare", nargs="+", metavar="LABEL", help="so sánh các lần đo đã lưu, không chạy gì")
    a = ap.parse_args()
    if a.compare:
        compare(a.compare)
        return
    if not a.label:
        ap.error("cần --label (hoặc dùng --compare)")
    wavs = [Path(w) for w in a.wav] if a.wav else [PIPE / "samples" / "test_continuous.wav", PIPE / "samples" / "test_long.wav"]
    print(f"Đo '{a.label}': {' '.join(a.set) or '(cấu hình mặc định)'}, {a.runs} lần × {len(wavs)} file wav (thời gian thực)")
    res = measure(wavs, a.set, Path(a.glossary), a.runs)
    print_summary(a.label, res)
    if a.show:
        show_utterances(res["utterances"], a.show)
    if not a.no_save:
        save(a.label, a.set, wavs, a.runs, res, Path(a.out_dir))


if __name__ == "__main__":
    main()
