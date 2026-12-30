"""Chuỗi tự chạy C4i (đợt 22): đúng công thức C4, chỉ thêm 10 bài giọng Ấn nhãn Whisper (chọn tay) vào train_pseudo.

  python -I training/ted_accent/run_c4i_pipeline.py [--skip-stage1] [--from-stage3]

So C4 với C4i trên cùng dev v2 cho biết riêng 25,8 phút giọng Ấn đóng góp bao nhiêu. Dữ liệu và model ở data_c4i, exp_c4i, onnx_c4i
(không ghi đè C4). Trước khi chạy: make_split.py --v2 (đã làm, split cũ lưu ở dataset/ted_accent/split_truoc_c4i.json).
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_c4_pipeline as p  # noqa: E402

ID = "c4i"
p.LOG = p.RUNS / "C4i_pipeline.log"


def run(name: str, cmd: list[str], cwd: Path = p.ROOT) -> None:
    p.run(name, cmd, cwd=cwd, out=p.RUNS / f"C4i_{name}.log")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p.log("chuỗi C4i khởi động (C4 + 10 bài giọng Ấn nhãn Whisper)")
    if "--skip-stage1" not in sys.argv and "--from-stage3" not in sys.argv:
        run("stage1_du_lieu", ["docker", "run", "--rm", "--gpus", "all", *p.MOUNTS, "-e", f"DATA_OUT=/work/data_{ID}",
                               "-e", "CAP_MIN=0", p.IMAGE, "bash", "/work/stage1.sh"])
    if "--from-stage3" not in sys.argv:
        run("stage2_train", ["docker", "run", "--rm", "--gpus", "all", "--shm-size", "8g", *p.MOUNTS, "-e", f"ID={ID}",
                             "-e", f"MANIFEST=/work/data_{ID}", "-e", "EPOCHS=15", "-e", "LR=0.002", p.IMAGE, "bash",
                             "/work/stage2.sh"])
    icefall_log = "".join(f.read_text(encoding="utf-8", errors="ignore")
                          for f in sorted((p.ZF / f"exp_{ID}" / "log").glob("log-train-*")))
    losses = [(int(m.group(1)), float(m.group(2))) for m in re.finditer(r"Epoch (\d+), validation: loss=([\d.]+)", icefall_log)]
    best = min(losses, key=lambda x: x[1])
    p.log("loss dev theo epoch: " + ", ".join(f"{e}:{l:.4f}" for e, l in losses) + f" → chọn epoch {best[0]}")
    run("stage3_xuat_onnx", ["docker", "run", "--rm", "--gpus", "all", *p.MOUNTS, "-e", f"ID={ID}", "-e", f"EPOCH={best[0]}",
                             p.IMAGE, "bash", "/work/stage3.sh"])
    run("do_dev_v2", [p.PY310, "-I", str(p.HERE / "eval_asr_accent.py"), "--label", "C4i_so_sanh", "--parts", "dev",
                      "--models", f"zipformer_agc:{p.ZF / 'onnx_c4'}", f"zipformer_agc:{p.ZF / f'onnx_{ID}'}"])
    run("do_phost", [p.PY310, str(p.ROOT / "pipeline_a" / "tools" / "compare_zipformer_phost.py"), "--dirs",
                     str(p.ZF / "onnx_c4"), str(p.ZF / f"onnx_{ID}")], cwd=p.ROOT / "pipeline_a")
    p.log("CHUỖI C4i XONG")
    p.notify("C4i (Zipformer + 10 bài giọng Ấn) đã train và đo xong. Nhắn Claude để xem kết quả.")


if __name__ == "__main__":
    main()
