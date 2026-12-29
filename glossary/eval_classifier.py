"""Đo bộ chọn chủ đề trên một tập: dev (tests trong topics.json), dev2, heldout, test2.
Đúng = chủ đề kỳ vọng nằm trong danh sách được chọn; âm tính đúng = không chọn chủ đề nào.
  python glossary/eval_classifier.py dev|dev2|heldout|test2 [--show]"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline_a"))
from engine.topics import TopicClassifier  # noqa: E402

G = ROOT / "glossary"


def load(name):
    d = json.loads((G / "topics.json").read_text(encoding="utf-8"))
    if name == "dev":
        return {t["id"]: t["tests"] for t in d["topics"]}, d.get("negative_tests", []), d
    f = {"dev2": "topics_dev2.json", "heldout": "topics_test_heldout.json", "test2": "topics_test2.json"}[name]
    x = json.loads((G / f).read_text(encoding="utf-8"))
    pos = {k: (v if isinstance(v, list) else [v]) for k, v in x["positive"].items()}
    return pos, x["negative"], d


def main():
    name = sys.argv[1]; show = "--show" in sys.argv
    pos, neg, d = load(name)
    parent = {t["id"]: t["parent"] for t in d["topics"]}
    clf = TopicClassifier(G / "topics.json", ROOT / "pipeline_a" / "models" / "minilm-multilingual")
    n = ok = pok = 0; by = {"keyword": [0, 0], "embedding": [0, 0]}; none = 0; wrong = []
    for tid, sents in pos.items():
        for s in sents:
            r = clf.classify(s); n += 1
            hit = tid in r["topics"]; ok += hit
            pok += any(parent.get(t) == parent[tid] for t in r["topics"])
            if r["method"] in by: by[r["method"]][0] += hit; by[r["method"]][1] += 1
            else: none += 1
            if not hit: wrong.append((tid, s, r["topics"], r["method"]))
    fp = [(s, clf.classify(s)["topics"]) for s in neg]
    fp = [x for x in fp if x[1]]
    res = {"tap": name, "n": n, "dung": ok, "dung_nhom_cha": pok, "keyword": by["keyword"], "embedding": by["embedding"],
           "khong_chon": none, "am_n": len(neg), "bat_nham": len(fp)}
    print(json.dumps(res, ensure_ascii=False))
    if show:
        for w in wrong: print("  SAI", w)
        for f in fp: print("  NHẦM", f)
    (G / f"_eval_{name}.json").write_text(json.dumps({**res, "sai": wrong, "nham": fp}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
