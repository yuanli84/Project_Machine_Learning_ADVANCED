"""Kiểm tra đủ file model trước khi nạp, báo đúng tên file thiếu thay vì để engine sập rồi backend thử lại 5 lần.

Thiếu file: engine gửi {"type": "fatal", "message": ...} rồi thoát với mã FATAL_EXIT; backend thấy mã này thì dừng thử lại ngay và hiện
thông báo cho người dùng (thử lại cũng không tự có file).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, Iterable

FATAL_EXIT = 3


def whisper_files(root: Path, name: str) -> Path:
    """File model.bin của Whisper `name` (vd. "small.en"): thư mục root/<name> hoặc bộ đệm Hugging Face root/models--*-<name>."""
    p = Path(root) / name / "model.bin"
    if p.exists():
        return p
    for q in Path(root).glob(f"models--*whisper-{name}/snapshots/*/model.bin"):
        return q
    return Path(root) / f"models--Systran--faster-whisper-{name}" / "snapshots" / "…" / "model.bin"


def marian_files(d: Path) -> list[tuple[str, Path]]:
    d = Path(d)
    return [("model dịch Marian", d / "model.bin"), ("từ vựng Marian (nguồn)", d / "source.spm"),
            ("từ vựng Marian (đích)", d / "target.spm")]


def require(items: Iterable[tuple[str, Path]], emit: Callable[[dict], None], models_root: Path | None = None) -> None:
    missing = [(label, Path(p)) for label, p in items if not Path(p).exists()]
    if not missing:
        return

    def show(p: Path) -> str:
        if models_root is not None:
            try:
                return str(Path("models") / p.relative_to(models_root))
            except ValueError:
                pass
        return str(p)

    msg = ("Thiếu file model, engine không chạy được:\n" + "\n".join(f"- {label}: {show(p)}" for label, p in missing) +
           "\nHãy giải nén lại ĐẦY ĐỦ thư mục app (không chỉ chép file .exe), rồi mở lại app.")
    print("[modelcheck]", msg, file=sys.stderr, flush=True)
    emit({"type": "fatal", "message": msg})
    sys.exit(FATAL_EXIT)
