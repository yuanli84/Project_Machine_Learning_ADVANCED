"""Chuỗi tự chạy C5 (đợt 24): kiểm tra dataset v3 → train Zipformer C5a (không giới hạn phút) và C5b (mỗi giọng tối đa 300 phút)
→ xuất ONNX → đo C4 / C5a / C5b trên dev v2, dev v3 và PhoST.

  python -I training/ted_accent/run_c5_pipeline.py [--skip-data] [--only c5a|c5b]

Công thức như C4 (lr 0,002, 15 epoch, chọn epoch có loss dev thấp nhất), khác ở dữ liệu: thêm train_extra (Philippines, The Mo Show, ...)
và chọn epoch theo loss trên dev v3 (DEV_PART=dev_v3). C5b kiểm chứng quy tắc "cân bằng số giờ giữa các giọng".
Bước kiểm tra dữ liệu nào lỗi thì DỪNG, không train trên dữ liệu sai. Log: training/runs/C5_pipeline.log.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_c4_pipeline as p  # noqa: E402

p.LOG = p.RUNS / "C5_pipeline.log"
VARIANTS = {"c5a": "0", "c5b": "300", "c5c": "300"}   # CAP_MIN: 0 = không giới hạn
EXEMPT = {"c5c": "vietnam"}   # C5c: như C5b nhưng giữ đủ 523 phút giọng Việt (C5b làm dev_v3 Việt tệ đi 2,1 điểm)


def run(name: str, cmd: list[str], cwd: Path = p.ROOT) -> None:
    p.run(name, cmd, cwd=cwd, out=p.RUNS / f"C5_{name}.log")


def data_checks() -> None:
    run("gioi_han_dev_test", [p.PY310, "-I", str(p.HERE / "cap_eval.py")])
    run("cham_phu_de_train", [p.VENV, str(p.HERE / "score_train_labels.py")], cwd=p.HERE)
    run("gop_v3_va_ro_ri", [p.PY310, "-I", str(p.HERE / "check_v3.py"), "--chi-gop"])
    leak = (p.RUNS / "C5_gop_v3_va_ro_ri.log").read_text(encoding="utf-8")
    if "rò rỉ người nói: không có" not in leak:
        p.log("DỪNG: có rò rỉ người nói, xem C5_gop_v3_va_ro_ri.log")
        p.notify("Chuỗi C5 DỪNG: dataset có rò rỉ người nói. Nhắn Claude.")
        sys.exit(1)
    run("kiem_tra_toan_ven", [p.PY310, "-I", str(p.HERE / "validate_dataset.py")])   # mã thoát 1 nếu có LỖI → dừng


def train(vid: str, cap: str) -> None:
    mounts = p.MOUNTS
    run(f"{vid}_stage1", ["docker", "run", "--rm", "--gpus", "all", *mounts, "-e", f"DATA_OUT=/work/data_{vid}",
                          "-e", f"CAP_MIN={cap}", "-e", f"CAP_EXEMPT={EXEMPT.get(vid, '')}", "-e", "DEV_PART=dev_v3", p.IMAGE, "bash", "/work/stage1.sh"])
    run(f"{vid}_stage2", ["docker", "run", "--rm", "--gpus", "all", "--shm-size", "8g", *mounts, "-e", f"ID={vid}",
                          "-e", f"MANIFEST=/work/data_{vid}", "-e", "EPOCHS=15", "-e", "LR=0.002", p.IMAGE, "bash",
                          "/work/stage2.sh"])
    txt = "".join(f.read_text(encoding="utf-8", errors="ignore") for f in sorted((p.ZF / f"exp_{vid}" / "log").glob("log-train-*")))
    losses = [(int(m.group(1)), float(m.group(2))) for m in re.finditer(r"Epoch (\d+), validation: loss=([\d.]+)", txt)]
    best = min(losses, key=lambda x: x[1])
    p.log(f"{vid} loss dev v3 theo epoch: " + ", ".join(f"{e}:{l:.4f}" for e, l in losses) + f" → chọn epoch {best[0]}")
    run(f"{vid}_stage3", ["docker", "run", "--rm", "--gpus", "all", *mounts, "-e", f"ID={vid}", "-e", f"EPOCH={best[0]}",
                          p.IMAGE, "bash", "/work/stage3.sh"])


BUSY = ("add_channel_eval.py", "add_philippines.py", "check_v3.py", "consensus_eval.py", "score_train_labels.py")


def wait_for_data_jobs() -> None:
    """Chờ các script tải / gán nhãn dữ liệu đang chạy xong (chúng cùng ghi index.json, split.json)."""
    import time
    import psutil
    me = psutil.Process().pid
    while any(any(b in " ".join(q.info["cmdline"] or []) for b in BUSY) for q in psutil.process_iter(["pid", "cmdline"])
              if q.info["pid"] != me):
        time.sleep(60)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p.log("chuỗi C5 khởi động, chờ các bước tải dữ liệu xong")
    wait_for_data_jobs()
    p.log("dữ liệu đã tải xong, bắt đầu kiểm tra")
    if "--skip-data" not in sys.argv:
        data_checks()
        p.log("dataset v3 đã kiểm tra: không lỗi, không rò rỉ người nói")
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    for vid, cap in VARIANTS.items():
        if (only and vid != only) or (not only and vid == "c5c"):
            continue
        train(vid, cap)
    models = [f"zipformer_agc:{p.ZF / d}" for d in ("onnx_c4", "onnx_c5a", "onnx_c5b", "onnx_c5c") if (p.ZF / d / "tokens.txt").exists()
              and not (only == "c5c" and d == "onnx_c5a")]
    tag = "_c5c" if only == "c5c" else ""   # không ghi đè log đo của C5a/C5b
    run("do_dev" + tag, [p.PY310, "-I", str(p.HERE / "eval_asr_accent.py"), "--label", "C5_so_sanh" if only != "c5c" else "C5c_so_sanh", "--parts", "dev", "dev_v3",
                   "--models", *models])
    run("do_phost" + tag, [p.PY310, str(p.ROOT / "pipeline_a" / "tools" / "compare_zipformer_phost.py"), "--dirs",
                     *[m.split(":", 1)[1] for m in models]], cwd=p.ROOT / "pipeline_a")
    p.log("CHUỖI C5 XONG")
    p.notify("C5a, C5b đã train và đo xong. Nhắn Claude để xem kết quả.")


if __name__ == "__main__":
    main()
