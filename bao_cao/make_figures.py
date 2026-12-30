"""Vẽ các hình cho BAO_CAO_TONG_HOP.md (số liệu lấy đúng từ các bảng trong báo cáo và log ở training/runs/).

  python bao_cao/make_figures.py      -> bao_cao/hinh/*.png
"""
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training" / "ted_accent"))
from layout import talk_dir  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "bao_cao" / "hinh"
OUT.mkdir(parents=True, exist_ok=True)

# Bảng màu đã kiểm tra mù màu (3 ô đầu), chữ dùng màu chữ, không dùng màu series
S1, S2, S3 = "#257de0", "#f47230", "#00b894"
GRAY, TXT, TXT2, GRID = "#a8a8a8", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.family": "Segoe UI", "font.size": 10, "text.color": TXT, "axes.labelcolor": TXT2,
    "xtick.color": TXT2, "ytick.color": TXT2, "axes.edgecolor": "#cccccc", "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "legend.frameon": False, "figure.dpi": 100, "savefig.dpi": 200,
    "axes.titlesize": 11.5, "axes.titleweight": "bold", "axes.titlelocation": "left",
})


OUT_NOP = ROOT / "bao_cao" / "hinh_nop"     # bản cho báo cáo nộp: bỏ tiền tố "Đợt N:" vì báo cáo nộp chia theo chủ đề, không theo đợt
OUT_NOP.mkdir(parents=True, exist_ok=True)


def _strip(t: str) -> str:
    t = re.sub(r"^(Minh hoạ )?(Đợt [^:]+|C1):\s*|^Kiểm chứng #1:\s*", "", t)
    return t[:1].upper() + t[1:]


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / name, bbox_inches="tight", facecolor="white")
    for ax in fig.axes:
        ax.set_title(_strip(ax.get_title(loc="left")), loc="left")
    if fig._suptitle is not None:
        fig._suptitle.set_text(_strip(fig._suptitle.get_text()))
    fig.savefig(OUT_NOP / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("  ", name)


def vn(x, d=2):
    return f"{x:.{d}f}".replace(".", ",")


def hbars(ax, labels, series, names, colors, fmt=lambda v: vn(v), xlabel=""):
    """Thanh ngang nhóm, mỗi thanh có nhãn số ở đầu."""
    n = len(series)
    h = 0.8 / n
    y = np.arange(len(labels))
    for i, (vals, nm, c) in enumerate(zip(series, names, colors)):
        pos = y - 0.4 + h * (i + 0.5)
        ax.barh(pos, vals, height=h * 0.9, color=c, label=nm)
        for p, v in zip(pos, vals):
            if v is not None:
                ax.text(v, p, " " + fmt(v), va="center", fontsize=8, color=TXT)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(xlabel)


# 1. Đợt 2: finetune Marian
def f_marian():
    runs = ["E0 gốc", "E1 finetune", "E2 bỏ trùng", "E3 lọc độ dài", "E4a IWSLT ×3", "E5 lr 1e-4"]
    comet = [79.66, 83.92, 83.82, 83.71, 83.99, 83.69]
    keep = [None, None, True, False, True, False]
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    cols = [GRAY if k is None else (S1 if k else S2) for k in keep]
    x = np.arange(len(runs))
    ax.plot(x, comet, color=GRID, lw=1.5, zorder=1)
    ax.scatter(x, comet, s=80, color=cols, zorder=3, edgecolor="white", linewidth=1.5)
    for i, v in enumerate(comet):
        ax.text(i, v + 0.22, vn(v), ha="center", fontsize=9)
    ax.set_xticks(x, runs)
    ax.set_ylim(79, 84.9)
    ax.set_ylabel("COMET, IWSLT dev")
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color=S1, label="giữ"), Line2D([], [], marker="o", ls="", color=S2, label="bỏ"),
                       Line2D([], [], marker="o", ls="", color=GRAY, label="mốc / bước trung gian")], loc="lower right", fontsize=8.5)
    ax.set_title("Đợt 2: mỗi lần train chỉ đổi một yếu tố")
    ax.grid(axis="x", visible=False)
    save(fig, "01_marian_dot2.png")


# 2. Đợt 4: test trước / sau
def f_test():
    labels = ["A: PhoST test (BLEU)", "A: thời gian thực (BLEU)", "B: ảnh khó (BLEU)", "B: ảnh thường (BLEU)",
              "C: PhoST test (BLEU)", "C: PhoST test (COMET)"]
    before = [31.87, 34.49, 29.82, 34.20, 27.22, 77.80]
    after = [32.55, 35.73, 32.26, 36.09, 30.80, 82.09]
    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    hbars(ax, labels, [before, after], ["Cấu hình ban đầu", "Cấu hình sau tối ưu"], [GRAY, S1])
    ax.set_xlim(0, 95)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)
    ax.set_title("Đợt 4: tập test, chạy một lần cho cấu hình đầu và cuối")
    save(fig, "02_test_truoc_sau.png")


# 3. Đợt 8: bộ dữ liệu vòng 1, trước và sau khi người nghe xác nhận giọng
def f_round1():
    acc = ["Mỹ", "Anh", "Úc", "Ấn Độ", "Trung Quốc", "Việt Nam", "Nhật", "Hàn", "Châu Phi", "Ý", "Pháp", "Mỹ Latin", "Trung Đông"]
    before = [69.3, 61.7, 63.6, 66.6, 60.5, 69.1, 66.4, 68.7, 69.0, 57.9, 72.9, 75.3, 61.6]
    after = [296.2, 64.2, 0, 57.8, 60.5, 58.6, 43.2, 52.4, 46.7, 30.0, 35.3, 24.3, 11.7]
    fig, ax = plt.subplots(figsize=(7.2, 5.0))
    hbars(ax, acc, [before, after], ["Theo giọng đoán (từ khoá)", "Sau khi người nghe xác nhận"], [GRAY, S1],
          fmt=lambda v: vn(v, 0), xlabel="phút lời nói")
    ax.set_xlim(0, 340)
    ax.legend(loc="lower right")
    ax.set_title("Đợt 8: đoán giọng theo từ khoá chỉ đúng 46/74 bài; phần lớn bài sai là người Mỹ")
    save(fig, "03_dataset_vong1.png")


# 4. Đợt 9: E7 và E10 theo phần câu đã nghe
def f_prefix():
    x = [25, 50, 75, 100]
    e7 = [70.62, 79.03, 82.29, 89.23]
    e10 = [71.30, 79.28, 81.81, 88.65]
    fig, ax = plt.subplots(figsize=(6.4, 3.3))
    ax.plot(x, e7, color=GRAY, lw=2, marker="o", ms=7, label="E7 (đang dùng)")
    ax.plot(x, e10, color=S1, lw=2, marker="o", ms=7, label="E10 (thêm dữ liệu đầu câu)")
    ax.plot([25, 100], [56.4, 60.2], color=S2, lw=2, ls="--", marker="s", ms=7, label="Cả pipeline, giọng thật (đợt 6)")
    ax.set_xticks(x, [f"{v}%" for v in x])
    ax.set_xlabel("phần câu đã nghe")
    ax.set_ylabel("độ chính xác chrF so với bản chốt")
    ax.legend(loc="lower right", fontsize=8.5)
    ax.set_title("Đợt 9: trên chữ sạch bản tạm tốt dần; trên giọng thật gần như phẳng")
    save(fig, "04_ban_tam_E7_E10.png")


# 5. Đợt 10: glossary (biểu đồ chấm vì trục không bắt đầu từ 0)
def f_glossary():
    vers = ["Không glossary", "G0 (cách áp cũ)", "G1 (cách áp cũ)", "G2 (dịch thường trước)", "G3 (dịch thường trước)"]
    ted = [55.58, 55.12, 55.51, 55.81, 55.90]
    iw = [53.93, 52.60, 53.61, 53.89, 53.82]
    fig, axs = plt.subplots(1, 2, figsize=(7.4, 2.9), sharey=True)
    for ax, vals, nm in [(axs[0], ted, "TED sạch, 344 câu"), (axs[1], iw, "IWSLT dev, 102 câu")]:
        y = np.arange(len(vers))
        ax.hlines(y, min(vals) - 0.3, vals, color=GRID, lw=1)
        ax.scatter(vals, y, s=60, color=[GRAY, S2, S2, S1, S1], zorder=3, edgecolor="white", linewidth=1.5)
        for v, yy in zip(vals, y):
            ax.text(v + 0.05, yy, vn(v), va="center", fontsize=8.5)
        ax.axvline(vals[0], color=TXT2, lw=0.8, ls=":")
        ax.set_yticks(y, vers)
        if ax is axs[0]:          # trục y dùng chung: chỉ lật một lần
            ax.invert_yaxis()
        ax.set_title(nm, fontsize=10, fontweight="normal")
        ax.set_xlabel("chrF++")
        ax.set_xlim(min(vals) - 0.3, max(vals) + 0.45)
        ax.grid(axis="y", visible=False)
    fig.suptitle("Đợt 10: đổi cách áp glossary mới là cải tiến chính (đường chấm = không glossary)",
                 x=0.01, ha="left", fontsize=11.5, fontweight="bold")
    save(fig, "05_glossary.png")


# 6. Đợt 11: B0, WER theo giọng của ba model nhận dạng
def f_b0():
    acc = ["Chung", "Anh", "Trung Quốc", "Nhật", "Việt Nam", "Hàn", "Châu Phi", "Mỹ", "Ấn Độ"]
    zf = [26.47, 10.89, 8.06, 82.53, 24.55, 28.41, 24.93, 21.72, 22.55]
    base = [9.23, 3.18, 2.88, 8.22, 9.77, 9.09, 11.04, 10.90, 13.73]
    small = [7.21, 1.69, 2.41, 4.07, 7.26, 8.05, 9.43, 9.61, 10.38]
    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    hbars(ax, acc, [zf, base, small], ["Zipformer (bản tạm)", "Whisper base.en", "Whisper small.en (bản chốt)"],
          [S1, S2, S3], xlabel="WER %, tập dev 988 câu")
    ax.set_xlim(0, 95)
    ax.legend(loc="lower right")
    ax.set_title("Đợt 11 (B0): Zipformer sai nhiều nhất; giọng Nhật 82,5% là bất thường")
    save(fig, "06_B0_theo_giong.png")


# 7. Đợt 11–12: Zipformer qua các bước cải tiến
def f_zipformer():
    acc = ["Chung", "Nhật", "Hàn", "Việt Nam", "Châu Phi", "Ấn Độ", "Mỹ", "Anh", "Trung Quốc"]
    g = [26.47, 82.53, 28.41, 24.55, 24.93, 22.55, 21.72, 10.89, 8.06]
    c1 = [21.94, 33.43, 28.22, 24.50, 25.48, 22.47, 21.76, 10.89, 8.24]
    c3 = [18.98, 30.94, 21.31, 19.24, 22.04, 19.91, 19.40, 9.87, 7.76]
    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    hbars(ax, acc, [g, c1, c3], ["Zipformer gốc", "C1: + tự cân bằng âm lượng (AGC)", "C3: + finetune TED theo giọng"],
          [GRAY, S2, S1], xlabel="WER %, tập dev")
    ax.set_xlim(0, 95)
    ax.legend(loc="lower right")
    ax.set_title("Đợt 11–12: AGC sửa lỗi do âm lượng (Nhật), finetune sửa lỗi do giọng (Hàn, Việt)")
    save(fig, "07_zipformer_C1_C3.png")


# 8. Đợt 11: LoRA cho Whisper base.en
def f_lora():
    runs = ["base.en gốc", "B1: lr 1e-3", "B2: lr 1e-4", "B3: lọc phụ đề lệch", "B4: LoRA chỉ encoder",
            "B5: chỉ encoder + mép đoạn sạch", "B6: cả hai + mép đoạn sạch"]
    wer = [14.37, 15.29, 16.29, 16.75, 65.55, 14.63, 18.35]
    loop = [None, False, True, True, True, False, True]
    cols = [GRAY if l is None else (S2 if l else S1) for l in loop]
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    y = np.arange(len(runs))
    ax.barh(y, wer, color=cols, height=0.6)
    for yy, v in zip(y, wer):
        ax.text(v, yy, " " + vn(v), va="center", fontsize=8.5)
    ax.axvline(14.37, color=TXT2, lw=0.8, ls=":")
    ax.set_yticks(y, runs)
    ax.invert_yaxis()
    ax.set_xlim(0, 75)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("WER %, tập dev, cách đo giống app")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=S2, label="có vòng lặp chữ"), Patch(color=S1, label="không lặp"),
                       Patch(color=GRAY, label="model gốc")], loc="lower right")
    ax.set_title("Đợt 11: vòng lặp chỉ hết khi mép đoạn sạch và không sửa decoder (B5)")
    save(fig, "08_whisper_lora.png")


# 9. Đợt 12: loss dev của C3 theo epoch (từ log)
def f_c3loss():
    log = (ROOT / "training" / "runs" / "C3_stage2.log").read_text(encoding="utf-8", errors="ignore")
    pts = [(int(a), float(b)) for a, b in re.findall(r"Epoch (\d+), validation: loss=([\d.]+)", log)]
    e, l = zip(*pts)
    best = min(pts, key=lambda p: p[1])
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    ax.plot(e, l, color=S1, lw=2, marker="o", ms=5)
    ax.scatter([best[0]], [best[1]], s=110, facecolor="none", edgecolor=TXT, lw=1.5, zorder=4)
    ax.annotate(f"chọn epoch {best[0]} ({vn(best[1], 3)})", (best[0], best[1]), xytext=(best[0] - 6, best[1] + 0.03),
                fontsize=9, arrowprops=dict(arrowstyle="-", color=TXT2, lw=0.8))
    ax.set_xlabel("epoch")
    ax.set_ylabel("loss trên tập dev")
    ax.set_xticks(e)
    ax.set_title("Đợt 12: C3, loss dev theo epoch (từ training/runs/C3_stage2.log)")
    save(fig, "09_C3_loss.png")


# 10. Đợt 13b: kiểm chứng nhãn Whisper large-v3
def f_pseudo():
    # cả bài, mọi đoạn: WER 15,79% gồm 610 thay / 388 xoá / 1.989 chèn -> quy ra %
    n = (610 + 388 + 1989) / 0.1579
    allseg = [610 / n * 100, 388 / n * 100, 1989 / n * 100]
    kept = [2.90, 5.96, 5.69]
    labels = ["Mọi đoạn large-v3\n(WER 15,79%)", "Chỉ đoạn được giữ\n(WER 14,55%)"]
    fig, ax = plt.subplots(figsize=(6.6, 2.6))
    left = np.zeros(2)
    for i, (nm, c) in enumerate(zip(["thay từ (nghe nhầm)", "xoá", "chèn (bịa chữ, lặp)"], [S1, S3, S2])):
        vals = np.array([allseg[i], kept[i]])
        ax.barh(labels, vals, left=left, color=c, height=0.55, label=nm, edgecolor="white", linewidth=2)
        for yy, (lf, v) in enumerate(zip(left, vals)):
            ax.text(lf + v / 2, yy, vn(v), ha="center", va="center", fontsize=8.5, color="white", fontweight="bold")
        left += vals
    ax.invert_yaxis()
    ax.set_xlabel("% số từ, so với phụ đề người làm (12 bài giọng Việt)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=3, fontsize=8.5)
    ax.set_title("Đợt 13b: bộ lọc đồng thuận cắt phần lớn chữ bịa của large-v3")
    save(fig, "10_nhan_whisper.png")


# 11. Đợt 8 + 13b: tỉ lệ đoán đúng giọng
def f_review():
    labels = ["Trung Quốc (v1)", "Việt Nam (v1)", "Ấn Độ (v1)", "Mỹ (v1)", "Hàn (v1)", "Anh (v1)", "Nhật (v1)", "Châu Phi (v1)",
              "Pháp (v1)", "Ý (v1)", "Mỹ Latin (v1)", "Trung Đông (v1)", "Úc (v1)",
              "Ý (v2)", "Việt Nam, nhãn Whisper (v2)", "Việt Nam, phụ đề (v2)", "Nhật (v2)"]
    ok = [4, 5, 4, 6, 6, 5, 5, 4, 2, 2, 2, 1, 0, 6, 114, 53, 35]
    tot = [4, 6, 5, 6, 8, 6, 7, 6, 5, 6, 5, 5, 5, 7, 154, 87, 79]
    pct = [o / t * 100 for o, t in zip(ok, tot)]
    fig, ax = plt.subplots(figsize=(7.2, 5.0))
    y = np.arange(len(labels))
    cols = [S1] * 13 + [S2] * 4
    ax.barh(y, pct, color=cols, height=0.62)
    for yy, p, o, t in zip(y, pct, ok, tot):
        ax.text(p, yy, f" {p:.0f}% ({o}/{t})", va="center", fontsize=8)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 118)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("% bài đoán đúng giọng (người nghe xác nhận)")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=S1, label="vòng 1: 74 bài"), Patch(color=S2, label="đợt 2–3: 328 bài")], loc="lower right")
    ax.set_title("Kiểm chứng #1: máy đoán giọng theo từ khoá đúng 0–100% tuỳ giọng")
    save(fig, "11_xac_nhan_giong.png")


# 12. Đợt 14: dữ liệu train C4 theo giọng (log stage1)
def f_c4data():
    log = (ROOT / "training" / "runs" / "C4_stage1_du_lieu.log").read_text(encoding="utf-8", errors="ignore")
    names = {"africa": "Châu Phi", "china": "Trung Quốc", "france": "Pháp", "india": "Ấn Độ", "italy": "Ý", "japan": "Nhật",
             "korea": "Hàn", "latin": "Mỹ Latin", "uk": "Anh", "us": "Mỹ", "vietnam": "Việt Nam"}
    pts = {a: float(m) for a, m in re.findall(r"\[train\] (\w+)\s+([\d.]+) phút", log)}
    order = sorted(pts, key=lambda a: -pts[a])
    fig, ax = plt.subplots(figsize=(7.2, 4.0))
    y = np.arange(len(order))
    ax.barh(y, [pts[a] for a in order], color=S1, height=0.6)
    for yy, a in zip(y, order):
        extra = " (gồm ~94 phút nhãn Whisper)" if a == "vietnam" else ""
        ax.text(max(pts[a], 41.4) + 4, yy, f"{vn(pts[a], 0)}{extra}", va="center", fontsize=8.5)
    ax.axvline(41.4, color=S2, lw=1.5, ls="--", zorder=0.5)
    ax.text(300, len(order) - 1.5, "đường đứt: giới hạn mỗi giọng của C3\n(41,4 phút); C4 bỏ giới hạn này", color=TXT, fontsize=8.5)
    ax.set_yticks(y, [names[a] for a in order])
    ax.invert_yaxis()
    ax.set_xlim(0, 760)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("phút lời nói trong tập train (sau lọc phụ đề lệch)")
    ax.set_title(f"Đợt 14: dữ liệu train C4, tổng {vn(sum(pts.values()) / 60, 1)} giờ (C3: 4,02 giờ)")
    save(fig, "12_du_lieu_C4.png")


# 13. Minh hoạ AGC: bài dev giọng Nhật nhỏ tiếng
def f_agc():
    ds = ROOT / "dataset" / "ted_accent"
    tid = "BZyFhHwbsMM"
    seg = [json.loads(l) for l in (talk_dir(tid) / "segments.jsonl").read_text(encoding="utf-8").splitlines()][5]
    sr = 16000
    a, _ = sf.read(talk_dir(tid) / "audio.wav", start=int(seg["start"] * sr), stop=int((seg["start"] + 8) * sr), dtype="float32")
    rms = float(np.sqrt(np.mean(a ** 2)))
    g = min(20.0, max(1.0, 0.07 / max(rms, 1e-6)))
    t = np.arange(len(a)) / sr
    fig, axs = plt.subplots(2, 1, figsize=(7.2, 3.4), sharex=True, sharey=True)
    axs[0].plot(t, a, color=GRAY, lw=0.4)
    axs[0].set_title(f"Âm thanh gốc (TEDxKyoto, bài dev giọng Nhật): RMS {vn(rms, 4)}", fontsize=10, fontweight="normal")
    axs[1].plot(t, np.clip(a * g, -1, 1), color=S1, lw=0.4)
    axs[1].set_title(f"Sau AGC: khuếch đại ×{vn(g, 1)} về RMS mục tiêu 0,07", fontsize=10, fontweight="normal")
    axs[1].set_xlabel("giây")
    for ax in axs:
        ax.set_ylim(-1, 1)
        ax.grid(False)
    fig.suptitle("Minh hoạ C1: Zipformer gần như không ra chữ với tín hiệu nhỏ như ảnh trên (lỗi xoá 70%)",
                 x=0.01, ha="left", fontsize=11, fontweight="bold")
    save(fig, "13_agc_minh_hoa.png")


# 14. Minh hoạ cấu trúc dữ liệu: một đoạn bài TED với các câu trong segments.jsonl
def f_segments():
    ds = ROOT / "dataset" / "ted_accent"
    tid = "arj7oStGLkU"
    segs = [json.loads(l) for l in (talk_dir(tid) / "segments.jsonl").read_text(encoding="utf-8").splitlines()]
    t0 = segs[10]["start"] - 0.5
    win = [s for s in segs if s["start"] >= t0 and s["end"] <= t0 + 22][:4]
    sr = 16000
    a, _ = sf.read(talk_dir(tid) / "audio.wav", start=int(t0 * sr), stop=int((t0 + 22) * sr), dtype="float32")
    t = t0 + np.arange(len(a)) / sr
    fig, (ax, axt) = plt.subplots(2, 1, figsize=(7.4, 4.2), gridspec_kw={"height_ratios": [2.2, 1.3]})
    ax.plot(t, a, color=GRAY, lw=0.3)
    cols = [S1, S2, S3, S1]
    lines = []
    for i, s in enumerate(win):
        ax.axvspan(s["start"], s["end"], color=cols[i], alpha=0.18, lw=0)
        ax.text((s["start"] + s["end"]) / 2, 0.93, str(i + 1), ha="center", fontsize=10, fontweight="bold",
                transform=ax.get_xaxis_transform(), color=TXT)
        txt = s["en"] if len(s["en"]) < 80 else s["en"][:77] + "…"
        vi = s.get("vi", "") or ""
        vi = vi if len(vi) < 80 else vi[:77] + "…"
        lines.append(f"{i + 1}.  {s['start']:.1f}–{s['end']:.1f} s   EN: {txt}\n       VI: {vi}")
    ax.set_xlabel("giây trong bài (Tim Urban, TED, giọng Mỹ, tập dev)")
    ax.set_yticks([])
    ax.grid(False)
    ax.set_xlim(t[0], t[-1])
    axt.axis("off")
    axt.text(0, 1, "\n".join(lines), va="top", fontsize=7.8, color=TXT, transform=axt.transAxes, linespacing=1.35)
    fig.suptitle("Một bài = audio.wav + segments.jsonl: mỗi câu là một khoảng [start, end] kèm lời EN và VI",
                 x=0.01, ha="left", fontsize=11, fontweight="bold")
    save(fig, "14_cau_truc_du_lieu.png")


# 15. Bảng ảnh: trích file nhãn người nghe (review_accents_v2.xlsx)
def f_review_sheet():
    import openpyxl
    ws = openpyxl.load_workbook(ROOT / "training" / "ted_accent" / "review_accents_v2.xlsx").active
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    pick = [r for r in rows if r[6] == "x" and r[7]][:5] + [r for r in rows if r[6] == "v"][:4]
    cells = [[r[1], r[2], (r[3] or "")[:46], r[6], (r[7] or "")[:34]] for r in pick]
    fig, ax = plt.subplots(figsize=(8.6, 3.0))
    ax.axis("off")
    tb = ax.table(cellText=cells, colLabels=["nguồn nhãn", "giọng đoán", "tiêu đề", "giọng thật", "ghi chú của người nghe"],
                  loc="center", cellLoc="left", colWidths=[0.1, 0.1, 0.43, 0.09, 0.3])
    tb.auto_set_font_size(False)
    tb.set_fontsize(8)
    tb.scale(1, 1.45)
    for (r, c), cell in tb.get_celld().items():
        cell.set_edgecolor("#dddddd")
        if r == 0:
            cell.set_facecolor("#f2f2f2")
            cell.set_text_props(fontweight="bold")
        elif c == 3:
            cell.set_text_props(fontweight="bold", color=S2 if cells[r - 1][3] == "x" else S1)
    n_v = sum(1 for r in rows if r[6] == "v")
    n_x = sum(1 for r in rows if r[6] == "x")
    ax.set_title(f"Trích review_accents_v2.xlsx: {len(rows)} bài, {n_v} 'v' (đúng giọng đoán), {n_x} 'x' (sai)", pad=14)
    save(fig, "15_file_nhan_giong.png")


# 18. Đợt 14: C4 so với gốc + AGC và C3 trên dev v2 (training/runs/asr_accent/C4_so_sanh.json)
def f_c4():
    d = json.loads((ROOT / "training" / "runs" / "asr_accent" / "C4_so_sanh.json").read_text(encoding="utf-8"))["dev"]
    keys = [k for k in d if k != "cau"]
    g, c3, c4 = [d[k] for k in keys]          # thứ tự đo: gốc + AGC, C3, C4
    names = {"africa": "Châu Phi", "china": "Trung Quốc", "india": "Ấn Độ", "italy": "Ý", "japan": "Nhật", "korea": "Hàn",
             "uk": "Anh", "us": "Mỹ", "vietnam": "Việt Nam"}
    accs = sorted(names, key=lambda a: -g["nhom"][f"giong:{a}"]["wer_%"])
    labels = ["Chung"] + [names[a] for a in accs]
    vals = [[m["wer_%"]] + [m["nhom"][f"giong:{a}"]["wer_%"] for a in accs] for m in (g, c3, c4)]
    fig, ax = plt.subplots(figsize=(7.2, 5.6))
    hbars(ax, labels, vals, ["Zipformer gốc + AGC", "C3 (4 giờ train)", "C4 (20,8 giờ train, đang dùng trong app)"],
          [GRAY, S2, S1], xlabel=f"WER %, tập dev v2 ({d['cau']} câu)")
    ax.set_xlim(0, 36)
    ax.legend(loc="lower right")
    ax.set_title("Đợt 14: C4 giảm WER ở 8/9 giọng, nhiều nhất ở Hàn, Nhật, Việt; châu Phi đứng yên")
    save(fig, "18_C4_so_sanh.png")

    log = "".join(p.read_text(encoding="utf-8", errors="ignore")
                  for p in sorted((ROOT / "training" / "zipformer_ft" / "exp_c4" / "log").glob("log-train-*")))
    pts = [(int(a), float(b)) for a, b in re.findall(r"Epoch (\d+), validation: loss=([\d.]+)", log)]
    e, l = zip(*pts)
    best = min(pts, key=lambda p: p[1])
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    ax.plot(e, l, color=S1, lw=2, marker="o", ms=5)
    ax.scatter([best[0]], [best[1]], s=110, facecolor="none", edgecolor=TXT, lw=1.5, zorder=4)
    ax.annotate(f"chọn epoch {best[0]} ({vn(best[1], 4)}); sau đó loss tăng: bắt đầu học thuộc", (best[0], best[1]),
                xytext=(4.5, best[1] + 0.085), fontsize=9, arrowprops=dict(arrowstyle="-", color=TXT2, lw=0.8))
    ax.set_xlabel("epoch")
    ax.set_ylabel("loss trên tập dev v2")
    ax.set_xticks(e)
    ax.set_title("Đợt 14: C4, loss dev theo epoch (exp_c4/log)")
    save(fig, "19_C4_loss.png")


if __name__ == "__main__":
    for f in [f_marian, f_test, f_round1, f_prefix, f_glossary, f_b0, f_zipformer, f_lora, f_c3loss, f_pseudo, f_review,
              f_c4data, f_agc, f_segments, f_review_sheet, f_c4]:
        f()
