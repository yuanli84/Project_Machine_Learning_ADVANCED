"""Kiểm glossary theo chủ đề: mỗi chủ đề nhỏ phải đạt đủ yêu cầu (đặt TRƯỚC khi chạy, BAO_CAO_TONG_HOP.md đợt 15).

  python glossary/check_topics.py                 # kiểm tất cả, in bảng ĐẠT/CHƯA ĐẠT, ghi glossary/_check_report.json
  python glossary/check_topics.py --only bong_ro  # chỉ kiểm một số chủ đề
  python glossary/check_topics.py --no-mt         # bỏ phần cần dịch (R2, R5): chỉ kiểm số lượng, mâu thuẫn, bộ chọn chủ đề

Yêu cầu:
  R1  số mục ĐẠT (qua R2 và R5) >= 30 mỗi chủ đề nhỏ.
  R2  ra đúng thuật ngữ: dịch 2 câu mẫu chứa thuật ngữ bằng Marian E7 + glossary (cách áp "dịch thường trước" của app),
      bản dịch phải chứa vế phải ở ít nhất 1 câu.
  R3  không mâu thuẫn: không mục nào trùng vế trái với glossary chung mà khác vế phải (chung luôn bật cùng mọi chủ đề).
  R4  chọn đúng chủ đề: >= 5/6 câu ngữ cảnh thử (topics.json "tests") chọn đúng chủ đề đó.
  R5  không gây hại: như G3 (đợt 10), với các câu thật chứa thuật ngữ trong PhoMT phần Marian CHƯA học (tối đa 12 câu),
      dịch có và không có mục đó; >= 3 câu mà chrF++ trung bình giảm quá 1 điểm là mục có hại.
Kết quả dịch được lưu đệm (glossary/_check_cache.json) nên vòng sau chỉ dịch lại mục đã sửa.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "pipeline_a"))
from engine.topics import TopicClassifier       # noqa: E402

MIN_ENTRIES, MIN_TESTS_OK, K, MIN_N, HARM = 30, 5, 12, 3, -1.0
TEMPLATES = ["Everyone was talking about the {t} after the event.", "We need to look at {t} in more detail."]
CACHE = HERE / "_check_cache.json"


def load_tsv(p: Path) -> list[tuple[str, str]]:
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        parts = ln.split("\t")
        if len(parts) >= 2 and parts[0].strip() and parts[1].strip():
            out.append((parts[0].strip(), parts[1].strip()))
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--no-mt", action="store_true")
    a = ap.parse_args()
    meta = json.loads((HERE / "topics.json").read_text(encoding="utf-8"))
    topics = [t for t in meta["topics"] if not a.only or t["id"] in a.only]
    chung = load_tsv(HERE / "chung.tsv")
    data = {t["id"]: load_tsv(HERE / f"{t['id']}.tsv") if (HERE / f"{t['id']}.tsv").exists() else [] for t in topics}
    chung_map = {f.casefold(): v for f, v in chung}

    # ---------- R3: mâu thuẫn với chung ----------
    ovr = {t["id"]: {x.casefold() for x in t.get("overrides", [])} for t in topics}     # ghi đè có chủ đích (từ nhiều nghĩa)
    conflicts = {tid: [(f, v, chung_map[f.casefold()]) for f, v in rows if f.casefold() in chung_map
                       and chung_map[f.casefold()] != v and f.casefold() not in ovr[tid]] for tid, rows in data.items()}

    # ---------- R4: bộ chọn chủ đề ----------
    model_dir = ROOT / "pipeline_a" / "models" / "minilm-multilingual"
    clf = TopicClassifier(HERE / "topics.json", model_dir)
    r4 = {}
    for t in topics:
        ok = []
        for q in t.get("tests", []):
            r = clf.classify(q)
            ok.append((q, t["id"] in r["topics"], r["topics"], r["method"]))
        r4[t["id"]] = ok
    neg = [(q, clf.classify(q)) for q in meta.get("negative_tests", [])] if not a.only else []

    # ---------- R2 + R5: cần dịch ----------
    entry_res: dict[str, dict] = {}
    if not a.no_mt:
        entry_res = check_mt(data, chung)

    report, all_ok = {}, True
    print(f"\n{'chủ đề':16} {'mục':>4} {'đạt':>4} {'R2 hỏng':>7} {'R5 hại':>6} {'R3':>3} {'R4':>4}  kết quả")
    for t in topics:
        tid = t["id"]
        rows = data[tid]
        keep = set(t.get("keep_despite_r5", {}))       # ngoại lệ có lý do (vd. y khoa: bản dịch người làm sai nghĩa)
        res = [dict(entry_res.get(f"{tid}|{f}|{v}", {}), **({"r5": True} if f in keep else {})) for f, v in rows]
        r2_bad = sum(1 for r in res if r.get("r2") is False)
        r5_bad = sum(1 for r in res if r.get("r5") is False)
        good = sum(1 for r in res if r.get("r2", True) and r.get("r5", True))
        r4_ok = sum(1 for x in r4[tid] if x[1])
        ok = good >= MIN_ENTRIES and not conflicts[tid] and r4_ok >= MIN_TESTS_OK and (a.no_mt or (r2_bad == 0 and r5_bad == 0))
        all_ok &= ok
        print(f"{tid:16} {len(rows):4} {good:4} {r2_bad:7} {r5_bad:6} {len(conflicts[tid]):3} {r4_ok:2}/{len(r4[tid])}  "
              f"{'ĐẠT' if ok else 'CHƯA ĐẠT'}")
        report[tid] = {"entries": len(rows), "good": good, "r2_bad": [f for (f, v), r in zip(rows, res) if r.get("r2") is False],
                       "r5_bad": [(f, v, r.get("delta"), r.get("n")) for (f, v), r in zip(rows, res) if r.get("r5") is False],
                       "conflicts": conflicts[tid], "r4": r4[tid], "pass": ok}
    if neg:
        neg_ok = sum(1 for _, r in neg if not r["topics"])
        print(f"\ncâu ngữ cảnh không thuộc chủ đề nào (không được bật glossary): {neg_ok}/{len(neg)} đúng")
        for q, r in neg:
            if r["topics"]:
                print("   bật nhầm:", q, "->", r["topics"], r["method"], r["why"])
        report["_negative"] = [(q, r) for q, r in neg]
    tot_pos = sum(len(v) for v in r4.values()); ok_pos = sum(1 for v in r4.values() for x in v if x[1])
    print(f"câu ngữ cảnh thử chọn đúng chủ đề: {ok_pos}/{tot_pos}")
    if "chung" in entry_res:
        print("glossary chung:", entry_res["chung"])
    (HERE / "_check_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nTẤT CẢ ĐẠT" if all_ok else "\nCÒN CHỦ ĐỀ CHƯA ĐẠT")


def check_mt(data: dict[str, list[tuple[str, str]]], chung: list[tuple[str, str]]) -> dict:
    sys.path.insert(0, str(ROOT / "training" / "scripts"))
    from sacrebleu.metrics import CHRF
    from engine.config import MtCfg
    from engine.glossary import Glossary, _is_source_term, _source_pattern
    from engine.translate import Translator
    from glossary_eval import heldout_phomt, vnorm
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {"plain": {}, "entries": {}, "picked": {}}
    todo = [(tid, f, v) for tid, rows in list(data.items()) + [("chung", chung)] for f, v in rows if _is_source_term(f)
            and f"{tid}|{f}|{v}" not in cache["entries"]]
    print(f"cần dịch kiểm: {len(todo)} mục (đã lưu đệm: {len(cache['entries'])})", flush=True)
    if todo:
        need = {f for _, f, _ in todo if f not in cache["picked"]}
        if need:
            first = defaultdict(list)
            for f in need:
                key = re.sub(r"[^\w]", " ", f.casefold()).split()
                if key:
                    first[key[0]].append((f, _source_pattern(f)))
            picked = defaultdict(list)
            t0 = time.time()
            for s, v in heldout_phomt():
                if not 5 <= len(s.split()) <= 40:
                    continue
                for w in set(re.sub(r"[^\w]", " ", s.casefold()).split()) & first.keys():
                    for f, pat in first[w]:
                        if len(picked[f]) < K and pat.search(s):
                            picked[f].append((s, v))
            for f in need:
                cache["picked"][f] = picked.get(f, [])
            print(f"  lấy câu từ PhoMT chưa học: {time.time() - t0:.0f} s", flush=True)
        E7 = ROOT / "pipeline_a" / "models" / "opus-mt-en-vi-ft-ct2"
        mt = Translator(MtCfg(ct2_dir=E7, hf_name=str(E7)))
        chrf = CHRF(word_order=2)

        def plain(s: str) -> str:
            if s not in cache["plain"]:
                cache["plain"][s] = mt.translate(s, final=True)
            return cache["plain"][s]
        t0 = time.time()
        for k, (tid, f, v) in enumerate(todo):
            g = Glossary(plain_first=True)
            g.set_entries([{"from": f, "to": v}])
            tr = lambda x: plain(x)
            dst = vnorm(v)
            r2 = any(dst in vnorm(g.translate(tp.format(t=f), tr)) for tp in TEMPLATES)
            pairs = cache["picked"].get(f, [])
            d = []
            for s, ref in pairs:
                p, w = plain(s), g.translate(s, tr)
                d.append(chrf.sentence_score(vnorm(w), [vnorm(ref)]).score - chrf.sentence_score(vnorm(p), [vnorm(ref)]).score)
            delta = sum(d) / len(d) if d else 0.0
            cache["entries"][f"{tid}|{f}|{v}"] = {"r2": r2, "n": len(pairs), "delta": round(delta, 2),
                                                  "r5": not (len(pairs) >= MIN_N and delta < HARM)}
            if k % 100 == 0:
                print(f"  {k}/{len(todo)} mục, {time.time() - t0:.0f} s", flush=True)
                CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    res = dict(cache["entries"])
    cr = [res[f"chung|{f}|{v}"] for f, v in chung if f"chung|{f}|{v}" in res]
    res["chung"] = {"muc_tieng_anh": len(cr), "r2_hong": sum(1 for r in cr if not r["r2"]),
                    "r5_hai": sum(1 for r in cr if not r["r5"])}
    return res


if __name__ == "__main__":
    main()
