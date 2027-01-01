"""Hình cho báo cáo đầy đủ (BAO_CAO_DAY_DU.md), đợt 23–24. Số liệu lấy từ:
  training/runs/C5_c5c_stage1.log (phút train C5c sau lọc), thống kê split.json (dev_v3, test_v3),
  training/runs/C5c_test_v3.log (WER test v3).

  python bao_cao/make_figures_c5.py   -> bao_cao/hinh_nop/20_dataset_v3.png, 21_C5c_test_v3.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent / "hinh_nop"
S1, S2, S3 = "#257de0", "#f47230", "#00b894"
TXT, TXT2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.family": "Segoe UI", "font.size": 10, "text.color": TXT, "axes.labelcolor": TXT2,
    "xtick.color": TXT2, "ytick.color": TXT2, "axes.edgecolor": "#cccccc", "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "legend.frameon": False, "savefig.dpi": 200,
    "axes.titlesize": 11.5, "axes.titleweight": "bold", "axes.titlelocation": "left",
})

VI = {"vietnam": "Việt Nam", "middle_east": "Trung Đông", "japan": "Nhật", "philippines": "Philippines", "us": "Mỹ",
      "india": "Ấn Độ", "italy": "Ý", "china": "Trung Quốc", "uk": "Anh", "korea": "Hàn", "africa": "Châu Phi",
      "france": "Pháp", "latin": "Mỹ Latin"}

# phút train thực dùng ở C5c (sau lọc câu 1–20 s, WER phụ đề ≤ 0,3, giới hạn 300 phút trừ giọng Việt)
TRAIN = {"vietnam": 523.7, "middle_east": 300.0, "japan": 282.5, "philippines": 236.8, "us": 236.4, "india": 60.4,
         "italy": 47.5, "china": 28.7, "uk": 28.7, "korea": 27.5, "africa": 18.5, "france": 15.8, "latin": 11.1}
DEV = {"philippines": 58.2, "vietnam": 49.5, "india": 44.8, "china": 37.1, "japan": 32.5, "africa": 18.3,
       "middle_east": 14.9, "italy": 13.5, "us": 11.7, "uk": 9.9, "korea": 8.7}
TEST = {"philippines": 58.0, "vietnam": 42.8, "india": 38.8, "japan": 37.9, "china": 34.6, "italy": 34.2,
        "middle_east": 26.6, "africa": 16.6, "france": 14.6, "uk": 12.9, "us": 11.8, "latin": 11.2, "korea": 10.0}


def fig_dataset():
    accs = list(TRAIN)
    y = np.arange(len(accs))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.6), sharey=True, gridspec_kw={"width_ratios": [1.3, 1]})
    a1.barh(y, [TRAIN[a] for a in accs], color=S1, height=0.62)
    for i, a in enumerate(accs):
        a1.text(TRAIN[a] + 6, i, f"{TRAIN[a]:.0f}", va="center", fontsize=8.5, color=TXT2)
    a1.set_title("Train (C5c, phút lời nói thực dùng)")
    a1.set_xlabel("phút")
    a1.set_yticks(y, [VI[a] for a in accs])
    a1.invert_yaxis()
    h = 0.38
    a2.barh(y - h / 2, [DEV.get(a, 0) for a in accs], height=h, color=S2, label="dev v3", edgecolor="white", linewidth=1)
    a2.barh(y + h / 2, [TEST.get(a, 0) for a in accs], height=h, color=S3, label="test v3", edgecolor="white", linewidth=1)
    a2.set_title("Dev v3 / test v3 (phút)")
    a2.set_xlabel("phút")
    a2.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(OUT / "20_dataset_v3.png", bbox_inches="tight", facecolor="white")


C4 = {"Mỹ": 34.65, "Pháp": 31.09, "Ấn Độ": 29.38, "Trung Quốc": 26.13, "Nhật": 24.77, "Ý": 20.11, "Philippines": 18.44,
      "Trung Đông": 17.57, "Anh": 13.81, "Châu Phi": 13.71, "Mỹ Latin": 13.50, "Việt Nam": 12.75, "Hàn": 12.38}
C5 = {"Mỹ": 33.86, "Pháp": 29.57, "Ấn Độ": 26.45, "Trung Quốc": 25.38, "Nhật": 24.59, "Ý": 20.69, "Philippines": 14.47,
      "Trung Đông": 15.87, "Anh": 14.40, "Châu Phi": 12.56, "Mỹ Latin": 13.97, "Việt Nam": 12.37, "Hàn": 11.64}


def fig_test():
    names = ["Tổng"] + list(C4)
    c4 = [20.91] + list(C4.values())
    c5 = [19.51] + [C5[n] for n in C4]
    y = np.arange(len(names))
    h = 0.38
    fig, ax = plt.subplots(figsize=(8.6, 5.8))
    ax.barh(y - h / 2, c4, height=h, color="#a8a8a8", label="C4 (bản cũ)", edgecolor="white", linewidth=1)
    ax.barh(y + h / 2, c5, height=h, color=S1, label="C5c (bản đưa vào app)", edgecolor="white", linewidth=1)
    for i, (a, b) in enumerate(zip(c4, c5)):
        ax.text(max(a, b) + 0.5, i, f"{b - a:+.1f}", va="center", fontsize=8.5, color=TXT2)
    ax.set_yticks(y, names)
    ax.invert_yaxis()
    ax.set_xlabel("WER % trên test v3 (thấp hơn là tốt; số bên phải: C5c − C4)")
    ax.set_title("WER theo giọng trên test v3, chạy một lần")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(OUT / "21_C5c_test_v3.png", bbox_inches="tight", facecolor="white")


VERS = ["Gốc + AGC", "C3\n4,0 giờ", "C4\n20,8 giờ", "C4i\n+18 phút Ấn", "C5a\n36,6 giờ", "C5b\n≤300 ph/giọng", "C5c\n30,3 giờ"]
DEV2 = [21.66, 18.73, 16.51, 16.74, 16.31, 16.26, 15.77]
DEV3 = [None, None, 20.93, None, 20.25, 20.09, 19.89]
PHOST = [15.42, 14.59, 14.76, 14.63, 14.36, 14.06, 14.35]


def fig_progress():
    x = np.arange(len(VERS))
    w = 0.26
    fig, ax = plt.subplots(figsize=(10, 4.8))
    for k, (vals, col, lab) in enumerate([(DEV2, S1, "dev v2 (1.392 câu)"), (DEV3, S2, "dev v3 (2.571 câu)"),
                                          (PHOST, S3, "PhoST dev (giọng chuẩn)")]):
        xs = [xi + (k - 1) * w for xi, v in zip(x, vals) if v is not None]
        vs = [v for v in vals if v is not None]
        ax.bar(xs, vs, width=w, color=col, label=lab, edgecolor="white", linewidth=1)
        for xi, v in zip(xs, vs):
            ax.text(xi, v + 0.25, f"{v:.2f}".replace(".", ","), ha="center", fontsize=7.5, color=TXT2)
    ax.set_xticks(x, VERS, fontsize=9)
    ax.set_ylabel("WER % (thấp hơn là tốt)")
    ax.set_ylim(0, 24)
    ax.set_title("WER của Zipformer qua từng lần cải thiện (Gốc = bản gốc; PhoST của bản gốc đo không có AGC)")
    ax.legend(loc="upper right", ncol=3)
    fig.tight_layout()
    fig.savefig(OUT / "22_zipformer_tien_trinh.png", bbox_inches="tight", facecolor="white")


ACC3 = ["Trung Đông", "Ấn Độ", "Philippines", "Việt Nam", "Châu Phi", "Nhật", "Mỹ", "Ý", "Hàn", "Trung Quốc", "Anh"]
D3 = {  # dev v3, C5_do_dev.log và C5_do_dev_c5c.log
    "C4": [29.39, 23.14, 22.62, 21.74, 22.17, 20.39, 18.78, 18.21, 16.00, 16.01, 8.86],
    "C5a (không giới hạn)": [27.63, 22.22, 19.60, 23.41, 21.29, 19.73, 18.25, 17.89, 18.28, 15.99, 8.18],
    "C5b (≤ 300 phút/giọng)": [26.95, 20.76, 20.02, 23.85, 21.39, 19.36, 17.76, 17.48, 17.99, 16.78, 7.64],
    "C5c (≤ 300, giữ đủ giọng Việt)": [28.31, 21.25, 19.85, 22.49, 21.36, 19.11, 17.18, 17.12, 16.00, 16.84, 7.64],
}


def fig_c5abc():
    names = ["Tổng"] + ACC3
    tot = {"C4": 20.93, "C5a (không giới hạn)": 20.25, "C5b (≤ 300 phút/giọng)": 20.09, "C5c (≤ 300, giữ đủ giọng Việt)": 19.89}
    cols = ["#a8a8a8", S3, S2, S1]
    x = np.arange(len(names))
    w = 0.2
    fig, ax = plt.subplots(figsize=(11, 4.8))
    for k, (lab, col) in enumerate(zip(D3, cols)):
        ax.bar(x + (k - 1.5) * w, [tot[lab]] + D3[lab], width=w, color=col, label=lab, edgecolor="white", linewidth=0.8)
    ax.set_xticks(x, names, fontsize=9)
    ax.set_ylabel("WER % trên dev v3")
    ax.set_title("Ba cách cân bằng dữ liệu khi train C5, so với C4 (dev v3, theo giọng)")
    ax.legend(loc="upper right", ncol=2, fontsize=9)
    ax.set_ylim(0, 34)
    fig.tight_layout()
    fig.savefig(OUT / "23_C5abc_dev_v3.png", bbox_inches="tight", facecolor="white")


if __name__ == "__main__":
    fig_dataset()
    fig_test()
    fig_progress()
    fig_c5abc()
    print("xong")
