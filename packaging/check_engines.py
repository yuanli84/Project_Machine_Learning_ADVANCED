"""Chạy thử ba engine của bản app đóng gói bằng chính Python nhúng đi kèm, đúng môi trường Electron dựng cho chúng.

  python packaging/check_engines.py

Mỗi engine phải gửi sự kiện "ready" trong vòng 180 giây. Không dùng Python hay thư viện nào của máy phát triển.
"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App dịch ngôn ngữ thời gian thực" / "resources"
PY = APP / "python" / "python.exe"


def check(name: str) -> bool:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON") and k != "VIRTUAL_ENV"}
    env.update(TRANSLATOR_MODELS_DIR=str(APP / "models"), HF_HUB_OFFLINE="1", PYTHONNOUSERSITE="1",
               PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    script = APP / "engines" / name / "engine_server.py"
    t0 = time.time()
    p = subprocess.Popen([str(PY), "-u", str(script)], cwd=script.parent, env=env, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    err: list[str] = []
    threading.Thread(target=lambda: err.extend(p.stderr), daemon=True).start()
    ok = False
    while time.time() - t0 < 180:
        line = p.stdout.readline()
        if not line:
            break
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "ready" or ev.get("event") == "ready":
            ok = True
            print(f"  {name}: READY sau {time.time() - t0:.1f} s  {json.dumps(ev, ensure_ascii=False)[:200]}")
            break
        if "error" in json.dumps(ev).lower():
            print(f"  {name}: {line.strip()[:300]}")
    try:
        p.stdin.write(json.dumps({"type": "shutdown", "cmd": "shutdown"}) + "\n")
        p.stdin.flush()
        p.wait(10)
    except Exception:
        p.kill()
    if not ok:
        print(f"  {name}: KHÔNG ready. stderr cuối:\n" + "".join(err[-15:]))
    return ok


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    res = [check(n) for n in ("pipeline_c", "pipeline_b", "pipeline_a")]
    sys.exit(0 if all(res) else 1)
