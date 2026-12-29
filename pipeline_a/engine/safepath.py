"""Đường dẫn an toàn cho thư viện C++ trên Windows (sentencepiece, CTranslate2, sherpa-onnx...).

Các thư viện này mở file bằng đường dẫn kiểu `char*`, Windows hiểu theo bảng mã ANSI của máy (thường là 1252/1258), nên đường dẫn có chữ
ngoài bảng mã (vd. "App dịch ngôn ngữ thời gian thực", "C:\\Users\\Nguyễn") không mở được và engine sập. Máy bật "Unicode UTF-8" (65001)
thì không lỗi, vì vậy lỗi này không lộ ra trên máy phát triển.

ascii_path(p) trả về một đường dẫn chỉ gồm ký tự ASCII trỏ tới cùng chỗ:
  1. đã ASCII (hoặc không phải Windows): giữ nguyên;
  2. tên ngắn 8.3 của Windows (GetShortPathNameW) nếu ổ đĩa có bật tên ngắn;
  3. không thì tạo một directory junction ở thư mục ASCII (C:\\Users\\Public\\TranslatorApp\\links\\<mã>), không cần quyền admin.
Không làm được thì trả về như cũ (và log), để lỗi gốc vẫn hiện ra.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path


def _log(*a) -> None:
    print("[safepath]", *a, file=sys.stderr, flush=True)


def _short(s: str) -> str | None:
    try:
        import ctypes
        from ctypes import wintypes
        f = ctypes.windll.kernel32.GetShortPathNameW
        f.argtypes, f.restype = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD], wintypes.DWORD
        buf = ctypes.create_unicode_buffer(1024)
        n = f(s, buf, 1024)
        return buf.value if 0 < n < 1024 else None
    except Exception:
        return None


def _link_roots() -> list[Path]:
    roots = []
    for v in (os.environ.get("PUBLIC"), os.environ.get("ProgramData"), (os.environ.get("SystemDrive") or "C:") + "\\"):
        if v and v.isascii():
            roots.append(Path(v) / "TranslatorApp" / "links")
    return roots


def _same(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
    except OSError:
        return False


def _junction(target: Path) -> Path | None:
    tag = hashlib.sha1(os.path.normcase(str(target.resolve())).encode("utf-8")).hexdigest()[:12]
    for root in _link_roots():
        link = root / tag
        try:
            if link.exists() and _same(link, target):
                return link
            root.mkdir(parents=True, exist_ok=True)
            if os.path.lexists(link):           # junction cũ trỏ chỗ khác (app bị chuyển thư mục): tạo lại
                os.rmdir(link)
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if link.exists() and _same(link, target):   # engine khác có thể vừa tạo cùng lúc: chỉ cần đúng chỗ
                return link
        except OSError as e:
            _log("không tạo được junction ở", root, e)
    return None


def ascii_path(p: Path | str) -> Path:
    p = Path(p)
    s = str(p)
    if os.name != "nt" or s.isascii():
        return p
    if p.exists():
        sp = _short(s)
        if sp and sp.isascii():
            return Path(sp)
    d, name = (p, "") if p.is_dir() else (p.parent, p.name)
    if name and not name.isascii() or not d.is_dir():
        _log("không đổi được sang đường dẫn ASCII:", s)
        return p
    link = _junction(d)
    if link is None:
        _log("không đổi được sang đường dẫn ASCII:", s)
        return p
    return link / name if name else link
