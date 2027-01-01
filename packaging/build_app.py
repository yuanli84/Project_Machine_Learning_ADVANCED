"""Đóng gói ứng dụng thành thư mục chạy được ngay (không cần cài Python, .NET hay Node):

  python packaging/build_app.py            # ra thư mục "../App dịch ngôn ngữ thời gian thực"
  python packaging/build_app.py --skip-ui  # dùng lại phần Electron đã build (khi chỉ đổi engine/model)

Cấu trúc kết quả:
  App dịch ngôn ngữ thời gian thực/
    Dich ngon ngu thoi gian thuc.exe   ← mở cái này
    HUONG_DAN.txt
    resources/
      app.asar            giao diện (Electron + React)
      backend/            TranslatorApi.exe (ASP.NET Core tự chứa) + appsettings.json + glossary.csv (G3)
      python/             Python 3.10 nhúng + đúng các thư viện engine cần (không torch, không transformers, không scipy)
      engines/            mã ba engine A, B, C (không kèm test, công cụ đo, dữ liệu)
      models/             chỉ các model app đang dùng, ba engine dùng chung (một bản Marian, một bản Whisper)

Chỉ đưa vào model mà cấu hình mặc định dùng tới (BAO_CAO_TONG_HOP.md mục 4):
  Marian E7, Zipformer C5c, đặt dấu câu (bản INT8), Silero VAD, Whisper small.en, OCR rec en_PP-OCRv5.
Không đưa: Zipformer gốc/20M/C3/C4, Marian gốc/E10, Whisper base.en, checkpoint train.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / "App dịch ngôn ngữ thời gian thực"
BUILD = ROOT / "packaging" / "_build"
CACHE = ROOT / "packaging" / "_cache"
PY_SYS = Path(r"C:\Users\pc\AppData\Local\Programs\Python\Python310\python.exe")   # cùng bản 3.10.11 với Python nhúng
PY_EMBED_URL = "https://www.python.org/ftp/python/3.10.11/python-3.10.11-embed-amd64.zip"
PRODUCT = "Dich ngon ngu thoi gian thuc"

# Thư viện engine cần lúc chạy, ghim đúng bản đang chạy tốt trên máy phát triển.
PACKAGES = [
    "numpy==2.2.6", "soxr==1.2.0", "onnxruntime==1.23.2", "sherpa-onnx==2.0.1", "ctranslate2==4.9.0",
    "sentencepiece==0.2.3", "faster-whisper==1.2.1", "av==16.1.0", "PyAudioWPatch==0.2.12.9",
    "rapidocr-onnxruntime==1.4.4", "opencv-python==5.1.0.95", "mss==10.2.0", "pillow==12.3.0",
    "huggingface-hub==1.32.0", "tokenizers==0.23.2",      # ghim như máy phát triển (pip tự chọn bản mới hơn nếu để trống)
]

M = ROOT / "pipeline_a" / "models"
MODELS = [   # (nguồn, đích trong resources/models, chỉ lấy các file này hoặc None = cả thư mục)
    (M / "opus-mt-en-vi-ft-ct2", "opus-mt-en-vi-ft-ct2", None),
    (M / "sherpa-onnx-streaming-zipformer-en-ted-c5", "sherpa-onnx-streaming-zipformer-en-ted-c5", None),
    (M / "sherpa-onnx-online-punct-en-2024-08-06", "sherpa-onnx-online-punct-en-2024-08-06", ["model.int8.onnx", "bpe.vocab"]),
    (M / "silero_vad.onnx", "silero_vad.onnx", None),
    (ROOT / "pipeline_b" / "models" / "ocr" / "en_v5", "ocr/en_v5", None),
    (M / "minilm-multilingual", "minilm-multilingual", None),     # khung chat ngữ cảnh: chọn glossary chủ đề (INT8, 122 MB)
]
WHISPER = "models--Systran--faster-whisper-small.en"

ENGINES = {   # đích → (thư mục nguồn, các mục cần chép)
    "pipeline_a": (ROOT / "pipeline_a", ["engine", "engine_server.py"]),
    "pipeline_b": (ROOT / "pipeline_b", ["engine", "engine_server.py", "main.py"]),
    "pipeline_c": (ROOT / "backend" / "pipeline_c", ["engine", "engine_server.py"]),
}

VC_DLLS = ["msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "vcruntime140.dll", "vcruntime140_1.dll", "concrt140.dll"]


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print(">", " ".join(map(str, cmd)), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=cwd, check=True, shell=(sys.platform == "win32" and str(cmd[0]).endswith(".cmd")))


def build_ui() -> Path:
    fe = ROOT / "frontend"
    run(["npm.cmd", "run", "build"], cwd=fe)
    cfg = {
        "appId": "vn.edu.realtime-translator",
        "productName": PRODUCT,
        "directories": {"output": str(BUILD / "electron")},
        "files": ["dist/**", "electron/**", "package.json"],
        "electronLanguages": ["en-US", "vi"],     # bỏ khoảng 50 gói ngôn ngữ giao diện Chromium không dùng
        "asar": True,
        "npmRebuild": False,
        # không ký số, không sửa thông tin exe: bước này cần tải winCodeSign (giải nén cần quyền tạo symlink trên Windows)
        "win": {"target": "dir", "signAndEditExecutable": False},
    }
    cfg_path = BUILD / "electron-builder.json"
    cfg_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    run([fe / "node_modules" / ".bin" / "electron-builder.cmd", "--win", "--dir", "--config", cfg_path], cwd=fe)
    return BUILD / "electron" / "win-unpacked"


def build_backend(dst: Path) -> None:
    run(["dotnet", "publish", ROOT / "backend" / "TranslatorApi", "-c", "Release", "-r", "win-x64", "--self-contained", "true",
         "-p:PublishSingleFile=true", "-p:IncludeNativeLibrariesForSelfExtract=true", "-p:EnableCompressionInSingleFile=true",
         "-p:DebugType=none", "-o", dst])
    for f in dst.glob("*.pdb"):
        f.unlink()
    settings = {
        "Urls": "http://127.0.0.1:5050",
        "Logging": {"LogLevel": {"Default": "Information", "Microsoft.AspNetCore": "Warning"}},   # Information: log file (data/logs) có cả stderr engine
        "ConnectionStrings": {"Default": "Data Source=data/app.db"},
        "Storage": {"VideosDir": "data/videos", "ImagesDir": "data/images"},
        "Glossary": {"Dir": "../engines/glossary"},     # glossary chung + theo chủ đề, nạp ở lần chạy đầu
    }
    for key, eng in (("Engine", "pipeline_a"), ("VideoEngine", "pipeline_c"), ("ImageEngine", "pipeline_b")):
        settings[key] = {"Python": "../python/python.exe", "Script": f"../engines/{eng}/engine_server.py", "ExtraArgs": [], "MaxRestarts": 5}
    (dst / "appsettings.json").write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
    (dst / "appsettings.Local.json").unlink(missing_ok=True)   # cấu hình riêng máy phát triển: không được lọt vào app


def build_python(dst: Path) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    z = CACHE / Path(PY_EMBED_URL).name
    if not z.exists():
        print("tải", PY_EMBED_URL)
        urllib.request.urlretrieve(PY_EMBED_URL, z)
    with zipfile.ZipFile(z) as f:
        f.extractall(dst)
    # Bỏ file ._pth: có nó thì Python nhúng không thêm thư mục của script vào sys.path, mà ba engine đều "import engine" từ đó.
    # Không có nó, Python tự tìm thư viện chuẩn trong python310.zip và site-packages ở Lib/site-packages như bản cài thường.
    for p in dst.glob("python*._pth"):
        p.unlink()
    site = dst / "Lib" / "site-packages"
    run([PY_SYS, "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location", "--only-binary=:all:",
         "--target", site, *PACKAGES])
    # gọn thêm: thư mục test của thư viện và các file .exe dòng lệnh pip tạo ra (engine không dùng)
    for d in list(site.rglob("tests")) + list(site.rglob("test")):
        if d.is_dir() and (d.parent / "__init__.py").exists():
            shutil.rmtree(d, ignore_errors=True)
    shutil.rmtree(site / "bin", ignore_errors=True)
    shutil.rmtree(site / "Scripts", ignore_errors=True)
    # sympy + mpmath: onnxruntime chỉ dùng trong công cụ phân tích model, không dùng khi chạy (đã thử chạy cả ba engine không có)
    for n in ("sympy", "mpmath"):
        shutil.rmtree(site / n, ignore_errors=True)
    # Thư viện C++ (onnxruntime, ctranslate2, opencv) cần bộ runtime Visual C++; máy chưa cài vẫn chạy được nhờ bản đi kèm.
    for n in VC_DLLS:
        s = Path(r"C:\Windows\System32") / n
        if s.exists() and not (dst / n).exists():
            shutil.copy2(s, dst / n)


def copy_engines(dst: Path) -> None:
    ign = shutil.ignore_patterns("__pycache__", "*.pyc", "tests", "logs")
    # glossary chung + theo chủ đề và cây chủ đề: backend nạp vào CSDL, engine A dùng topics.json để chọn chủ đề
    (dst / "glossary").mkdir(parents=True, exist_ok=True)
    for f in list((ROOT / "glossary").glob("*.tsv")) + [ROOT / "glossary" / "topics.json"]:
        shutil.copy2(f, dst / "glossary" / f.name)
    for name, (src, items) in ENGINES.items():
        for it in items:
            s, d = src / it, dst / name / it
            if s.is_dir():
                shutil.copytree(s, d, ignore=ign)
            else:
                d.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(s, d)


def copy_models(dst: Path) -> None:
    for src, rel, files in MODELS:
        d = dst / rel
        if src.is_file():
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, d)
        elif files:
            d.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copy2(src / f, d / f)
        else:
            shutil.copytree(src, d, ignore=shutil.ignore_patterns("*.md", "README*"))
    # Whisper small.en dạng cache của huggingface_hub (refs + snapshot), để faster-whisper tìm thấy khi chạy offline.
    w = ROOT / "backend" / "pipeline_c" / "models" / "whisper" / WHISPER
    wd = dst / "whisper" / WHISPER
    shutil.copytree(w / "refs", wd / "refs")
    shutil.copytree(w / "snapshots", wd / "snapshots")
    (wd / "blobs").mkdir(exist_ok=True)


GUIDE = """ỨNG DỤNG DỊCH NGÔN NGỮ THỜI GIAN THỰC (Anh → Việt) - nhóm 11

Cách dùng
1. Giải nén cả thư mục này vào một chỗ bất kỳ có quyền ghi (ví dụ Desktop hoặc ổ D:). Không cần cài thêm gì.
2. Mở "Dich ngon ngu thoi gian thuc.exe".
3. Lần mở đầu tiên mất khoảng 20–60 giây để nạp model; thanh trạng thái báo "sẵn sàng" là dùng được.

Ba chức năng
- Dịch trực tiếp: dịch âm thanh đang phát trên máy (video, cuộc gọi, livestream), phụ đề hiện trên cửa sổ trong suốt nổi trên màn hình.
  Ctrl + Alt + L: khoá/mở khoá cửa sổ phụ đề (khoá thì chuột bấm xuyên qua được).
  Ctrl + Alt + K: đổi ngữ cảnh ("Bạn đang xem gì?") ngay trên cửa sổ phụ đề, không cần mở app.
- Dịch hình ảnh: ảnh tải lên, dán ảnh, chụp màn hình, phụ đề cứng. Chế độ Màn hình có nút "Khoanh vùng trên màn hình"
  để chỉ đọc đúng chỗ có chữ; bản dịch hiện trên cửa sổ phụ đề nổi, câu cũ được đẩy lên trên.
- Dịch video: tải video lên, xem phụ đề song ngữ, xuất file .srt.
Danh sách đầy đủ phím tắt và mẹo dùng app hiệu quả: tab Hướng dẫn trong app.

Yêu cầu máy
- Windows 10/11 64-bit, RAM từ 8 GB. Chạy hoàn toàn trên CPU, không cần mạng, không gửi dữ liệu ra ngoài.
- App kèm sẵn Whisper small.en (chính xác nhất). Nếu chọn base.en hoặc tiny.en (nhanh hơn, cho máy yếu) trong Cài đặt
  hoặc tab Dịch video, lần đầu chọn cần có mạng để app tự tải model đó (khoảng 75–145 MB).

Dữ liệu của bạn (lịch sử, video đã dịch, glossary) nằm ở resources/backend/data. Xoá thư mục đó để đưa app về trạng thái ban đầu.
Glossary (bảng thuật ngữ): glossary Chung (tên người, địa danh, thương hiệu) luôn bật; 38 glossary theo chủ đề (bóng đá, F1, LMHT,
chứng khoán, y tế...) bật khi bạn gõ vào ô "Bạn đang xem gì?" ở các tab dịch, hoặc chọn tay. Sửa ở tab Thuật ngữ.

Khi gặp lỗi
- Engine báo lỗi: bấm nút "Khởi động lại engine" ngay dưới thông báo, không cần tắt cả app.
- Báo "thiếu file model": giải nén lại ĐẦY ĐỦ thư mục app (không chỉ chép file .exe).
- Thư mục có dấu tiếng Việt (vd. "App dịch ngôn ngữ thời gian thực", "C:\\Users\\Nguyễn") đã được hỗ trợ. Nếu engine vẫn không chạy,
  hãy giải nén vào thư mục không dấu, ví dụ C:\\AppDich.
- Cần nhờ người khác xem lỗi: gửi file log mới nhất trong resources/backend/data/logs (backend-<ngày>.log).
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-ui", action="store_true")
    a = ap.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    unpacked = BUILD / "electron" / "win-unpacked" if a.skip_ui else build_ui()
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(unpacked, OUT)
    res = OUT / "resources"
    build_backend(res / "backend")
    build_python(res / "python")
    copy_engines(res / "engines")
    copy_models(res / "models")
    (OUT / "HUONG_DAN.txt").write_text(GUIDE, encoding="utf-8-sig")
    total = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"XONG: {OUT}  ({total / 2**20:.0f} MB)")
    for p in sorted(res.iterdir()):
        sz = sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else p.stat().st_size
        print(f"  resources/{p.name:12} {sz / 2**20:7.0f} MB")


if __name__ == "__main__":
    main()
