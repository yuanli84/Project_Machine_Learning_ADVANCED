"""Chuỗi tự chạy C4: chờ gán nhãn Whisper xong → chia tập v2 → chấm phụ đề train mới → train Zipformer (Docker) → xuất ONNX → đo.

  python -I training/ted_accent/run_c4_pipeline.py

C4 = công thức của C3 (lr 0,002, 15 epoch, chọn epoch có loss dev thấp nhất), chỉ đổi dữ liệu: thêm bài phụ đề người làm mới và bài
nhãn Whisper đã được người nghe xác nhận; bỏ giới hạn phút mỗi giọng (CAP_MIN=0). Dữ liệu và model C4 nằm ở thư mục riêng (data_c4,
exp_c4, onnx_c4), không ghi đè C3. Mỗi bước ghi vào training/runs/C4_pipeline.log; bước nào lỗi thì dừng ở đó.
"""
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "training" / "ted_accent"
ZF = ROOT / "training" / "zipformer_ft"
RUNS = ROOT / "training" / "runs"
LOG = RUNS / "C4_pipeline.log"
PY310 = r"C:\Users\pc\AppData\Local\Programs\Python\Python310\python.exe"
VENV = str(ROOT / "training" / ".venv" / "Scripts" / "python.exe")
IMAGE = "k2fsa/icefall:torch2.4.1-cuda12.4"
MOUNTS = ["-v", f"{ZF}:/work", "-v", f"{ROOT / 'dataset' / 'ted_accent'}:/data:ro",
          "-v", f"{ROOT / 'dataset' / 'ted_accent_whisper_label'}:/data_whisper:ro"]


def log(msg: str) -> None:
    line = f"[{datetime.now():%d/%m %H:%M}] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def run(name: str, cmd: list[str], cwd: Path = ROOT, out: Path | None = None) -> None:
    log(f"BẮT ĐẦU {name}")
    t0 = time.time()
    with (out or (RUNS / f"C4_{name}.log")).open("w", encoding="utf-8") as f:
        r = subprocess.run(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT)
    if r.returncode:
        log(f"LỖI {name} (mã {r.returncode}), xem {out or RUNS / f'C4_{name}.log'}")
        notify(f"Chuỗi C4 bị LỖI ở bước {name}. Nhắn Claude để sửa.")    # lần 27/12 dừng 9 giờ mà không ai biết
        sys.exit(1)
    log(f"XONG {name} sau {(time.time() - t0) / 60:.0f} phút")


def labeling_running() -> bool:
    return any("pseudo_label.py" in " ".join(p.info["cmdline"] or []) for p in psutil.process_iter(["cmdline"]))


def notify(text: str) -> None:
    """Hộp thông báo trên màn hình người dùng (msg.exe có sẵn trên Windows Pro), để biết ngay mà không phải hỏi."""
    subprocess.run(["msg", "*", "/TIME:0", text], check=False)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if "--all" in sys.argv:
        # Chạy liền: dữ liệu → tài liệu kiểm chứng → train → đo. C4 = dữ liệu CHƯA qua các điểm kiểm chứng #2–#6 của người (chỉ có xác nhận
        # giọng), để sau này so với C5 (sau kiểm chứng) và đo được công sức kiểm chứng đóng góp bao nhiêu.
        log("chạy liền dữ liệu + train C4 (chưa kiểm chứng #2–#6); chờ gán nhãn Whisper xong")
        while labeling_running():
            time.sleep(60)
        run("chia_tap_v2", [PY310, "-I", str(HERE / "make_split.py"), "--v2"])
        run("cham_phu_de_train", [VENV, str(HERE / "score_train_labels.py")], cwd=HERE)
        run("tai_lieu_kiem_chung", [PY310, "-I", str(HERE / "make_dataset_checks.py")])
        log("dataset xong, tài liệu kiểm chứng đã tạo; train C4 luôn")
    elif "--train" not in sys.argv:
        # Phần dữ liệu: dừng TRƯỚC khi train, để người kiểm chứng dataset (BAO_CAO_TONG_HOP.md mục 3b) rồi mới cho train
        log("phần dữ liệu khởi động; chờ gán nhãn Whisper xong (cùng dùng GPU)")
        while labeling_running():
            time.sleep(60)
        run("chia_tap_v2", [PY310, "-I", str(HERE / "make_split.py"), "--v2"])
        run("cham_phu_de_train", [VENV, str(HERE / "score_train_labels.py")], cwd=HERE)
        run("tai_lieu_kiem_chung", [PY310, "-I", str(HERE / "make_dataset_checks.py")])
        log("DATASET XONG, chờ người kiểm chứng trước khi train (chạy lại với --train)")
        notify("Dataset đã xong. Mở dataset/ted_accent/_review/kiem_chung.html và training/ted_accent/kiem_chung_dataset.xlsx "
               "để kiểm chứng, rồi nhắn Claude để train C4.")
        return
    log("phần train C4 khởi động")
    if "--from-stage3" in sys.argv:
        pass      # stage1, stage2 đã xong (container chạy hết dù bộ điều phối bị tắt); loss đọc từ log của icefall bên dưới
    elif "--skip-stage1" in sys.argv:
        # Container stage1 đã chạy từ trước (bộ điều phối bị tắt giữa chừng nhưng container vẫn chạy): chờ nó xong rồi kiểm tra kết quả
        while IMAGE in subprocess.run(["docker", "ps", "--format", "{{.Image}}"], capture_output=True, text=True).stdout:
            time.sleep(60)
        if not (ZF / "data_c4" / "ted_cuts_dev.jsonl.gz").exists():
            log("LỖI stage1 (container cũ) không tạo đủ dữ liệu, xem C4_stage1_du_lieu.log")
            notify("Chuỗi C4 bị LỖI ở stage1. Nhắn Claude để sửa.")
            sys.exit(1)
        log("stage1 (container cũ) đã xong")
    else:
      run("stage1_du_lieu",["docker", "run", "--rm", "--gpus", "all", *MOUNTS, "-e", "DATA_OUT=/work/data_c4", "-e", "CAP_MIN=0",
                           IMAGE, "bash", "/work/stage1.sh"])
    if "--from-stage3" not in sys.argv:
        run("stage2_train", ["docker", "run", "--rm", "--gpus", "all", "--shm-size", "8g", *MOUNTS, "-e", "ID=c4",
                             "-e", "MANIFEST=/work/data_c4", "-e", "EPOCHS=15", "-e", "LR=0.002", IMAGE, "bash", "/work/stage2.sh"])
    # đọc loss từ log của chính icefall (đầy đủ kể cả khi log console bị cắt)
    icefall_log = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in sorted((ZF / "exp_c4" / "log").glob("log-train-*")))
    losses = [(int(m.group(1)), float(m.group(2))) for m in re.finditer(r"Epoch (\d+), validation: loss=([\d.]+)", icefall_log)]
    best = min(losses, key=lambda x: x[1])
    log("loss dev theo epoch: " + ", ".join(f"{e}:{l:.4f}" for e, l in losses) + f" → chọn epoch {best[0]}")
    run("stage3_xuat_onnx", ["docker", "run", "--rm", "--gpus", "all", *MOUNTS, "-e", "ID=c4", "-e", f"EPOCH={best[0]}",
                             IMAGE, "bash", "/work/stage3.sh"])
    c3 = ROOT / "pipeline_a" / "models" / "sherpa-onnx-streaming-zipformer-en-ted-c3"
    run("do_dev_v2", [PY310, "-I", str(HERE / "eval_asr_accent.py"), "--label", "C4_so_sanh", "--parts", "dev", "--models",
                      "zipformer_agc", f"zipformer_agc:{c3}", f"zipformer_agc:{ZF / 'onnx_c4'}"])
    run("do_phost", [PY310, str(ROOT / "pipeline_a" / "tools" / "compare_zipformer_phost.py"), "--dirs", str(c3), str(ZF / "onnx_c4")],
        cwd=ROOT / "pipeline_a")
    log("CHUỖI C4 XONG")
    notify("C4 (Zipformer train lại trên dataset mới) đã xong và đã đo. Nhắn Claude để xem kết quả. Tài liệu kiểm chứng dataset: "
           "dataset/ted_accent/_review/kiem_chung.html và training/ted_accent/kiem_chung_dataset.xlsx")


if __name__ == "__main__":
    main()
