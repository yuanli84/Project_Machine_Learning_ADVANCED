"""Bật glossary chủ đề có làm dịch chậm đi không? Chạy MỘT MÌNH trên máy (đo thời gian).

  python glossary/bench_latency.py

Với mỗi chủ đề: lấy tối đa 10 câu PhoMT (phần Marian chưa học) có chứa thuật ngữ của chủ đề (lấy từ glossary/_check_cache.json),
dịch bằng Marian E7 + glossary theo đúng cách app áp ("dịch thường trước"), hai cấu hình:
  A. chỉ glossary chung (như khi chưa bật chủ đề nào)
  B. chung + chủ đề đó (mục của chủ đề thắng mục chung trùng tên, như backend)
Đo: thời gian trung bình mỗi câu, tỉ lệ câu phải dịch lại lần hai (bản dịch thường thiếu thuật ngữ nên dịch lại có giữ chỗ).
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "pipeline_a"))
from engine.config import MtCfg           # noqa: E402
from engine.glossary import Glossary      # noqa: E402
from engine.translate import Translator   # noqa: E402
from check_topics import load_tsv          # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    meta = json.loads((HERE / "topics.json").read_text(encoding="utf-8"))
    cache = json.loads((HERE / "_check_cache.json").read_text(encoding="utf-8"))
    chung = load_tsv(HERE / "chung.tsv")
    E7 = ROOT / "pipeline_a" / "models" / "opus-mt-en-vi-ft-ct2"
    mt = Translator(MtCfg(ct2_dir=E7, hf_name=str(E7)))
    calls = [0]

    def tr(x: str) -> str:
        calls[0] += 1
        return mt.translate(x, final=True)
    tr("warm up")
    tot = {"A": [0.0, 0, 0], "B": [0.0, 0, 0]}         # giây, số câu, số câu phải dịch lại
    rows = []
    for t in meta["topics"]:
        topic = load_tsv(HERE / f"{t['id']}.tsv")
        sents = []
        for f, _ in topic:
            for s, _ in cache["picked"].get(f, [])[:2]:
                if s not in sents:
                    sents.append(s)
            if len(sents) >= 10:
                break
        if not sents:
            continue
        merged = {f.casefold(): (f, v) for f, v in chung}
        merged.update({f.casefold(): (f, v) for f, v in topic})
        res = {}
        for name, entries in (("A", chung), ("B", list(merged.values()))):
            g = Glossary(plain_first=True)
            g.set_entries([{"from": f, "to": v} for f, v in entries])
            t0, again = time.perf_counter(), 0
            for s in sents:
                calls[0] = 0
                g.translate(s, tr)
                again += calls[0] > 1
            dt = time.perf_counter() - t0
            res[name] = (dt / len(sents) * 1000, again / len(sents))
            tot[name][0] += dt; tot[name][1] += len(sents); tot[name][2] += again
        rows.append((t["id"], len(sents), *res["A"], *res["B"]))
        print(f"{t['id']:16} {len(sents):3} câu | chỉ chung {res['A'][0]:6.0f} ms, dịch lại {res['A'][1]:4.0%} | "
              f"chung + chủ đề {res['B'][0]:6.0f} ms, dịch lại {res['B'][1]:4.0%}", flush=True)
    for k, name in (("A", "chỉ chung"), ("B", "chung + chủ đề")):
        s, n, a = tot[k]
        print(f"TỔNG {name:15}: {s / n * 1000:.0f} ms/câu, phải dịch lại {a / n:.0%} ({n} câu)")
    (HERE / "_bench_latency.json").write_text(json.dumps({"rows": rows, "total": tot}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
