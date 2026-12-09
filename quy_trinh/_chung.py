"""Phần dùng chung cho các bước trong quy_trinh/: đường dẫn, hai môi trường Python, hàm chạy lệnh."""
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THONG_SO = ROOT / "quy_trinh" / "thong_so"
KET_QUA = ROOT / "quy_trinh" / "ket_qua"

# Hai môi trường: app (sherpa-onnx, faster-whisper, rapidocr, ctranslate2...) và train (torch + CUDA, transformers 4.57, COMET).
# Máy khác thì sửa hai dòng này.
PY_APP = r"C:\Users\pc\AppData\Local\Programs\Python\Python310\python.exe"
PY_TRAIN = str(ROOT / "training" / ".venv" / "Scripts" / "python.exe")


def tieu_de(buoc: str, muc_dich: str) -> None:
    print("=" * 100)
    print(buoc)
    print("Mục đích:", muc_dich)
    print("=" * 100, flush=True)


def chay(python: str, args, cwd: Path, check: bool = True) -> int:
    """Chạy một lệnh Python trong thư mục cwd, in lệnh ra trước cho dễ theo dõi."""
    if isinstance(args, str):
        args = shlex.split(args, posix=True)
    print(f"\n> {Path(python).name} {' '.join(args)}   [trong {Path(cwd).relative_to(ROOT)}]", flush=True)
    rc = subprocess.run([python, *args], cwd=cwd).returncode
    if rc and check:
        sys.exit(f"Lệnh lỗi (mã {rc}). Dừng.")
    return rc
