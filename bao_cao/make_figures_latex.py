"""Hình cho báo cáo LaTeX theo mẫu của thầy (../bao_cao_latex): cùng số liệu với make_figures_c5.py
nhưng nhãn dùng tên gọi mô tả thay cho mã thí nghiệm (C3, C4, C5a...).

  python bao_cao/make_figures_latex.py   -> ../bao_cao_latex/Hinh_ve/{zipformer_tien_trinh,c5abc_dev_v3,c5c_test_v3}.png
"""
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt

import make_figures_c5 as f   # dùng lại số liệu và kiểu chữ, màu

OUT = Path(__file__).resolve().parents[2] / "bao_cao_latex" / "Hinh_ve"
f.OUT = OUT
f.VERS = ["Bản gốc\n+ AGC", "Tinh chỉnh\n4 giờ", "Tinh chỉnh\n20,8 giờ", "20,8 giờ\n+18 phút Ấn",
          "Không\ngiới hạn", "Cân bằng\nđều", "Ưu tiên\ngiọng Việt"]
f.D3 = dict(zip(["Bản 20,8 giờ (mốc)", "Không giới hạn", "Cân bằng đều (≤ 300 phút/giọng)",
                 "Ưu tiên giọng Việt (≤ 300, giữ đủ giọng Việt)"], f.D3.values()))


def fig_c5abc():
    names = ["Tổng"] + f.ACC3
    tot = [20.93, 20.25, 20.09, 19.89]
    cols = ["#a8a8a8", f.S3, f.S2, f.S1]
    x = np.arange(len(names))
    w = 0.2
    fig, ax = plt.subplots(figsize=(11, 4.8))
    for k, (lab, col) in enumerate(zip(f.D3, cols)):
        ax.bar(x + (k - 1.5) * w, [tot[k]] + f.D3[lab], width=w, color=col, label=lab, edgecolor="white", linewidth=0.8)
    ax.set_xticks(x, names, fontsize=9)
    ax.set_ylabel("WER % trên dev v3")
    ax.set_title("Ba cách cân bằng dữ liệu so với bản 20,8 giờ (dev v3, theo giọng)")
    ax.legend(loc="upper right", ncol=2, fontsize=9)
    ax.set_ylim(0, 34)
    fig.tight_layout()
    fig.savefig(OUT / "c5abc_dev_v3.png", bbox_inches="tight", facecolor="white")


def fig_test():
    names = ["Tổng"] + list(f.C4)
    c4 = [20.91] + list(f.C4.values())
    c5 = [19.51] + [f.C5[n] for n in f.C4]
    y = np.arange(len(names))
    h = 0.38
    fig, ax = plt.subplots(figsize=(8.6, 5.8))
    ax.barh(y - h / 2, c4, height=h, color="#a8a8a8", label="Bản cũ (20,8 giờ)", edgecolor="white", linewidth=1)
    ax.barh(y + h / 2, c5, height=h, color=f.S1, label="Bản cuối (ưu tiên giọng Việt)", edgecolor="white", linewidth=1)
    for i, (a, b) in enumerate(zip(c4, c5)):
        ax.text(max(a, b) + 0.5, i, f"{b - a:+.1f}".replace(".", ","), va="center", fontsize=8.5, color=f.TXT2)
    ax.set_yticks(y, names)
    ax.invert_yaxis()
    ax.set_xlabel("WER % trên test v3 (thấp hơn là tốt; số bên phải: bản cuối − bản cũ)")
    ax.set_title("WER theo giọng trên test v3, chạy một lần")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(OUT / "c5c_test_v3.png", bbox_inches="tight", facecolor="white")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    f.fig_progress()
    (OUT / "22_zipformer_tien_trinh.png").replace(OUT / "zipformer_tien_trinh.png")
    fig_c5abc()
    fig_test()
    print("xong:", OUT)
