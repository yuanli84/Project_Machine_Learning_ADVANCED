"""Đo glossary.csv bằng dữ liệu, trước khi sửa (G0) và sau khi sửa.

  python glossary_eval.py --glossary ../../glossary.csv --label G0

Phần 1, đối chiếu với người dịch (không cần model): với mỗi mục tiếng Anh, tìm mọi câu nguồn khớp (đúng luật chữ hoa của app)
trong IWSLT train, PhoMT 500k và bộ TED theo giọng; "đồng thuận" = tỉ lệ câu mà bản dịch NGƯỜI LÀM chứa vế phải. Mục có nhiều câu
khớp mà đồng thuận thấp nghĩa là người dịch thường dịch khác: glossary đang ép một cách dịch trái với thói quen người dịch.
Với mục tiếng Việt (thay trên bản dịch): đếm số lần vế trái xuất hiện trong bản dịch người làm. Người dịch hay dùng nó thì
việc thay nó đi đáng ngờ.

Phần 2, tác dụng lên bản dịch: các câu IWSLT dev + TED theo giọng (bài sạch) có chứa thuật ngữ, dịch bằng E7 (beam 4 như bản chốt)
có và không có glossary, chấm chrF++ so với bản dịch người làm; kèm tỉ lệ "giữ chỗ thất bại" (Marian làm mất tên giữ chỗ, phải
dịch thường) và thời gian dịch thêm.
"""
import argparse
import csv
import json
import re
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

from sacrebleu.metrics import CHRF

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline_a"))
from engine.config import MtCfg                                   # noqa: E402
from engine.glossary import Glossary, _is_source_term, _pattern, _source_pattern   # noqa: E402
from engine.translate import Translator                          # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training" / "ted_accent"))
from layout import talk_dir  # noqa: E402

E7 = ROOT / "pipeline_a" / "models" / "opus-mt-en-vi-ft-ct2"

# Hai kiểu đặt dấu thanh đều đúng chính tả ("Thụy Điển" / "Thuỵ Điển", "hòa" / "hoà"); người dịch dùng lẫn lộn. So chuỗi
# mà không đưa về một kiểu thì tính nhầm là khác nhau. Đưa về kiểu dấu đặt trên nguyên âm đầu, áp cho CẢ bản máy và bản người.
_TONE = {"oà": "òa", "oá": "óa", "oả": "ỏa", "oã": "õa", "oạ": "ọa", "oè": "òe", "oé": "óe", "oẻ": "ỏe", "oẽ": "õe",
         "oẹ": "ọe", "uỳ": "ùy", "uý": "úy", "uỷ": "ủy", "uỹ": "ũy", "uỵ": "ụy"}
_TONE_RE = re.compile("|".join(_TONE))


def vnorm(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    return _TONE_RE.sub(lambda m: _TONE[m.group(0)], s.casefold())


def read_glossary(p: Path) -> list[dict]:
    out, section = [], ""
    for row in csv.reader(p.read_text(encoding="utf-8").splitlines()):
        if not row or not row[0].strip():
            continue
        if row[0].lstrip().startswith("#"):
            m = re.match(r"#\s*=+\s*(.*?)\s*=+", ",".join(row))
            section = m.group(1) if m else section
            continue
        if len(row) >= 2 and row[1].strip():
            out.append({"from": row[0].strip(), "to": row[1].strip(), "section": section})
    return out


def corpora() -> dict[str, tuple[list[str], list[str]]]:
    def pair(d: Path):
        return (d / "en.txt").read_text(encoding="utf-8").splitlines(), (d / "vi.txt").read_text(encoding="utf-8").splitlines()
    iw = ROOT / "dataset" / "iwslt15-en-vi" / "clean"
    out = {"iwslt_train": ((iw / "train.en").read_text(encoding="utf-8").splitlines(),
                           (iw / "train.vi").read_text(encoding="utf-8").splitlines()),
           "phomt_500k": pair(ROOT / "training" / "data" / "phomt_train_500k")}
    out["ted_accent"] = ted_pairs(clean_only=False)
    return out


def ted_pairs(clean_only: bool) -> tuple[list[str], list[str]]:
    ds = ROOT / "dataset" / "ted_accent"
    en, vi = [], []
    for t in json.loads((ds / "index.json").read_text(encoding="utf-8")):
        if not t.get("keep", True) or (clean_only and (t["seen_by_marian"] or t["eval_leak"])):
            continue
        for ln in (talk_dir(t["id"]) / "segments.jsonl").read_text(encoding="utf-8").splitlines():
            s = json.loads(ln)
            en.append(s["en"]); vi.append(s["vi"])
    return en, vi


def audit(entries: list[dict]) -> list[dict]:
    """Phần 1. Lọc nhanh bằng chuỗi con viết thường, rồi mới chạy regex đúng luật của app."""
    src = [e for e in entries if _is_source_term(e["from"])]
    tgt = [e for e in entries if not _is_source_term(e["from"])]
    stats = {id(e): {"hits": 0, "agree": 0, "example": ""} for e in entries}
    first = defaultdict(list)
    for e in src:
        key = re.sub(r"[^\w]", " ", e["from"].casefold()).split()
        if key:
            first[key[0]].append((e, _source_pattern(e["from"]), vnorm(e["to"])))
    tpat = [(e, _pattern(e["from"])) for e in tgt]
    for name, (en, vi) in corpora().items():
        t0 = time.time()
        for s, v in zip(en, vi):
            words = set(re.sub(r"[^\w]", " ", s.casefold()).split())
            vcf = vnorm(v)
            for w in words & first.keys():
                for e, pat, dst in first[w]:
                    if pat.search(s):
                        st = stats[id(e)]
                        st["hits"] += 1
                        ok = dst in vcf
                        st["agree"] += ok
                        if not ok and not st["example"]:
                            st["example"] = f"{s} ||| {v}"
            for e, pat in tpat:                     # mục tiếng Việt: người dịch có dùng vế trái không
                if vnorm(e["from"]) in vcf and pat.search(v):
                    stats[id(e)]["hits"] += 1
                    if not stats[id(e)]["example"]:
                        stats[id(e)]["example"] = v
        print(f"  đối chiếu {name}: {len(en)} câu, {time.time() - t0:.0f} s", flush=True)
    rows = []
    for e in entries:
        st = stats[id(e)]
        kind = "en" if _is_source_term(e["from"]) else "vi"
        rows.append({"loai": kind, "nhom": e["section"], "ve_trai": e["from"], "ve_phai": e["to"], "so_cau_khop": st["hits"],
                     "dong_thuan": round(st["agree"] / st["hits"], 3) if kind == "en" and st["hits"] else "",
                     "vi_du_lech": st["example"]})
    return rows


def effect(entries: list[dict]) -> dict:
    """Phần 2."""
    g = Glossary()
    g.set_entries(entries)
    src = [(_source_pattern(e["from"])) for e in entries if _is_source_term(e["from"])]
    iw = ROOT / "dataset" / "iwslt15-en-vi" / "clean"
    sets = {"iwslt_dev": ((iw / "dev.en").read_text(encoding="utf-8").splitlines(), (iw / "dev.vi").read_text(encoding="utf-8").splitlines()),
            "ted_accent_sach": ted_pairs(clean_only=True)}
    mt = Translator(MtCfg(ct2_dir=E7, hf_name=str(E7)))
    calls = {"n": 0}

    def tr(x):
        calls["n"] += 1
        return mt.translate(x, final=True)

    chrf = CHRF(word_order=2)
    res = {}
    for name, (en, vi) in sets.items():
        idx = [i for i, s in enumerate(en) if any(p.search(s) for p in src)]
        refs = [vnorm(vi[i]) for i in idx]
        t0 = time.time()
        plain = [mt.translate(en[i], final=True) for i in idx]
        t_plain = time.time() - t0
        calls["n"] = 0
        t0 = time.time()
        withg = [g.translate(en[i], tr) for i in idx]
        t_g = time.time() - t0
        res[name] = {"cau": len(en), "cau_co_thuat_ngu": len(idx),
                     "chrf_khong_glossary": round(chrf.corpus_score([vnorm(x) for x in plain], [refs]).score, 2) if idx else None,
                     "chrf_co_glossary": round(chrf.corpus_score([vnorm(x) for x in withg], [refs]).score, 2) if idx else None,
                     "so_lan_dich_moi_cau": round(calls["n"] / max(1, len(idx)), 2),
                     "thoi_gian_them_%": round(100 * (t_g - t_plain) / max(1e-6, t_plain), 1),
                     "vi_du": [{"en": en[i], "ref": vi[i], "khong": p, "co": w}
                               for i, p, w in list(zip(idx, plain, withg)) if p != w][:15]}
        print(f"  {name}: {res[name]['cau_co_thuat_ngu']}/{len(en)} câu có thuật ngữ, chrF++ "
              f"{res[name]['chrf_khong_glossary']} → {res[name]['chrf_co_glossary']}", flush=True)
    return res


K_PER_ENTRY = 12
MIN_N, HARM = 3, -1.0          # quy tắc đặt trước: >= 3 câu mà chrF++ trung bình giảm quá 1 điểm thì mục có hại


def heldout_phomt():
    """PhoMT train trừ 500k câu E7 đã học: dữ liệu Marian chưa thấy, dùng để quyết định từng mục."""
    sub = ROOT / "training" / "data" / "phomt_train_500k" / "indices.txt"
    seen = {int(x) for x in sub.read_text().split()}
    d = ROOT / "dataset" / "PhoMT" / "detokenization" / "train"
    with (d / "train.en").open(encoding="utf-8") as fe, (d / "train.vi").open(encoding="utf-8") as fv:
        for i, (e, v) in enumerate(zip(fe, fv)):
            if i not in seen:
                yield e.strip(), v.strip()


def per_entry(entries: list[dict], label: str, out: Path, plain_first: bool = False, source: Path = ROOT / "glossary.csv") -> None:
    src = [e for e in entries if _is_source_term(e["from"])]
    first = defaultdict(list)
    for e in src:
        key = re.sub(r"[^\w]", " ", e["from"].casefold()).split()
        if key:
            first[key[0]].append((e, _source_pattern(e["from"])))
    picked = defaultdict(list)
    t0 = time.time()
    for s, v in heldout_phomt():
        if not 5 <= len(s.split()) <= 40:
            continue
        for w in set(re.sub(r"[^\w]", " ", s.casefold()).split()) & first.keys():
            for e, pat in first[w]:
                if len(picked[id(e)]) < K_PER_ENTRY and pat.search(s):
                    picked[id(e)].append((s, v))
    print(f"  lấy câu từ PhoMT chưa học: {time.time() - t0:.0f} s", flush=True)
    mt = Translator(MtCfg(ct2_dir=E7, hf_name=str(E7)))
    chrf = CHRF(word_order=2)
    tr = lambda x: mt.translate(x, final=True)
    rows, t0 = [], time.time()
    for k, e in enumerate(src):
        pairs = picked.get(id(e), [])
        if not pairs:
            rows.append({"ve_trai": e["from"], "ve_phai": e["to"], "nhom": e["section"], "n": 0}); continue
        g = Glossary(plain_first=plain_first)
        g.set_entries([e])
        dst, eng = vnorm(e["to"]), vnorm(e["from"])
        d, plain_has, ref_has, ref_eng = [], 0, 0, 0
        for s, v in pairs:
            p, w, r = vnorm(tr(s)), vnorm(g.translate(s, tr)), vnorm(v)
            d.append(chrf.sentence_score(w, [r]).score - chrf.sentence_score(p, [r]).score)
            plain_has += dst in p; ref_has += dst in r; ref_eng += eng in r
        n = len(pairs)
        delta = sum(d) / n
        if n < MIN_N or delta >= HARM:
            act, new = "giu", e["to"]
        elif ref_eng / n >= 0.5 and vnorm(e["to"]) != eng:
            act, new = "sua_giu_tieng_anh", e["from"]
        else:
            act, new = "bo", ""
        rows.append({"ve_trai": e["from"], "ve_phai": e["to"], "nhom": e["section"], "n": n,
                     "delta_chrf": round(delta, 2), "marian_da_dung": round(plain_has / n, 2),
                     "nguoi_dich_dung_ve_phai": round(ref_has / n, 2), "nguoi_dich_giu_tieng_anh": round(ref_eng / n, 2),
                     "quyet_dinh": act, "ve_phai_moi": new, "vi_du_en": pairs[0][0], "vi_du_ref": pairs[0][1]})
        if k % 100 == 0:
            print(f"  {k}/{len(src)} mục, {time.time() - t0:.0f} s", flush=True)
    with (out / f"{label}_tung_muc.csv").open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["ve_trai", "ve_phai", "nhom", "n", "delta_chrf", "marian_da_dung", "nguoi_dich_dung_ve_phai",
                  "nguoi_dich_giu_tieng_anh", "quyet_dinh", "ve_phai_moi", "vi_du_en", "vi_du_ref"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    # bản glossary mới: giữ nguyên chú thích và thứ tự, chỉ bỏ / sửa đúng các mục đã quyết định
    dec = {(r["ve_trai"], r["ve_phai"]): r for r in rows if r.get("quyet_dinh") in ("bo", "sua_giu_tieng_anh")}
    lines = []
    for ln in source.read_text(encoding="utf-8").splitlines():
        row = next(csv.reader([ln]), [])
        key = (row[0].strip(), row[1].strip()) if len(row) >= 2 and not ln.lstrip().startswith("#") else None
        if key in dec:
            r = dec[key]
            if r["quyet_dinh"] == "bo":
                continue
            ln = f"{key[0]},{r['ve_phai_moi']}"
        lines.append(ln)
    (out / f"glossary_{label}.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    c = defaultdict(int)
    for r in rows:
        c[r.get("quyet_dinh", "khong_co_cau")] += 1
    print("quyết định:", dict(c), "→", out / f"glossary_{label}.csv")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--glossary", default=str(ROOT / "glossary.csv"))
    ap.add_argument("--label", required=True)
    ap.add_argument("--skip-audit", action="store_true")
    ap.add_argument("--per-entry", action="store_true", help="thử từng mục trên PhoMT chưa học và tạo glossary_<label>.csv")
    ap.add_argument("--plain-first", action="store_true", help="thử từng mục với cách áp mới: dịch thường trước (G3)")
    a = ap.parse_args()
    entries = read_glossary(Path(a.glossary))
    out = ROOT / "training" / "runs" / "glossary_eval"
    out.mkdir(parents=True, exist_ok=True)
    if a.per_entry:
        per_entry(entries, a.label, out, a.plain_first, Path(a.glossary))
        return
    print(f"{len(entries)} mục ({sum(_is_source_term(e['from']) for e in entries)} tiếng Anh)", flush=True)
    if not a.skip_audit:
        rows = audit(entries)
        with (out / f"{a.label}_doi_chieu.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        en_rows = [r for r in rows if r["loai"] == "en"]
        hit = [r for r in en_rows if r["so_cau_khop"]]
        low = [r for r in hit if r["so_cau_khop"] >= 5 and r["dong_thuan"] < 0.5]
        print(f"mục tiếng Anh: {len(en_rows)}, có xuất hiện: {len(hit)}, khớp ≥5 câu mà đồng thuận < 50%: {len(low)}")
    res = effect(entries)
    (out / f"{a.label}_tac_dung.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("đã ghi", out)


if __name__ == "__main__":
    main()
