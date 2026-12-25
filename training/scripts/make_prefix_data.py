"""Dữ liệu E10: dạy Marian dịch câu DỞ DANG (prefix augmentation, Arivazhagan et al. 2020, "Re-translation versus
streaming for simultaneous translation").

Bản tạm của Pipeline A dịch lại phần câu đã nghe nhiều lần (re-translation), nhưng Marian chỉ từng học câu hoàn chỉnh.
Cách làm: lấy đúng dữ liệu IWSLT của E7 (đã lặp 3 lần, đã có nhiễu ASR), với mỗi bản lặp chọn ngẫu nhiên P% câu và thay bằng
một cặp "đầu câu": giữ r phần đầu số từ tiếng Anh và đúng r phần đầu số từ tiếng Việt, r ~ U(0,3; 0,9).
Cắt theo tỉ lệ (không dùng gióng từ) vì tiếng Việt và tiếng Anh cùng trật tự S-V-O, lệch chủ yếu trong cụm danh từ ngắn.
Tổng số cặp giữ bằng E7 để chỉ đổi đúng một yếu tố (không thêm dữ liệu, không đổi số bước train).

  python make_prefix_data.py --p 0.3
"""
import argparse
import json
import random
from pathlib import Path

from common import SEED, read_pair

DATA = Path(__file__).resolve().parent.parent / "data"
MIN_WORDS = 4


def prefix(en: str, vi: str, rng: random.Random) -> tuple[str, str]:
    e, v = en.split(), vi.split()
    r = rng.uniform(0.3, 0.9)
    ne, nv = max(2, round(r * len(e))), max(1, round(r * len(v)))
    return " ".join(e[:ne]), " ".join(v[:nv])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--p", type=float, default=0.3, help="tỉ lệ câu IWSLT được thay bằng đầu câu")
    ap.add_argument("--repeat", type=int, default=3, help="số lần lặp IWSLT như E7 (iwslt*3)")
    a = ap.parse_args()
    src = DATA / "e6_e2" / "iwslt"
    en, vi = read_pair((src / "en.txt", src / "vi.txt"))
    rng = random.Random(SEED)
    out_en, out_vi, n_pref = [], [], 0
    for _ in range(a.repeat):                       # mỗi bản lặp chọn câu và điểm cắt khác nhau
        for e, v in zip(en, vi):
            if len(e.split()) >= MIN_WORDS and rng.random() < a.p:
                e, v = prefix(e, v, rng)
                n_pref += 1
            out_en.append(e)
            out_vi.append(v)
    dst = DATA / f"e10_prefix{int(a.p * 100)}" / "iwslt"
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "en.txt").write_text("\n".join(out_en) + "\n", encoding="utf-8")
    (dst / "vi.txt").write_text("\n".join(out_vi) + "\n", encoding="utf-8")
    stats = {"pairs": len(out_en), "prefix_pairs": n_pref, "p": a.p, "repeat": a.repeat, "seed": SEED}
    (dst / "stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print(dst, stats)


if __name__ == "__main__":
    main()
