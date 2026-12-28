"""用本机 Edge 的独立应用窗口承载 Project Organization（ みく） 高清界面。"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .backend import WebBackend
from .httpd import LocalAppServer


def find_edge() -> str | None:
    configured = os.environ.get("AETIDY_BROWSER", "").strip()
    candidates = [configured] if configured else []
    candidates += [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    located = shutil.which("msedge")
    if located:
        candidates.append(located)
    return next((item for item in candidates if item and Path(item).is_file()), None)


def run_web(db_path: str | None = None, *, browser_path: str | None = None) -> int:
    """启动本地服务与独立应用窗口；用户关闭窗口后回收服务与临时 profile。"""
    edge = browser_path or find_edge()
    if not edge or not Path(edge).is_file():
        print("未找到 Microsoft Edge，无法打开高清界面；可使用 aetidy --classic。", file=sys.stderr)
        return 2
    backend = WebBackend(db_path=db_path)
    server = LocalAppServer(backend)
    profile = Path(tempfile.mkdtemp(prefix="aetidy-edge-"))
    process: subprocess.Popen[bytes] | None = None
    try:
        server.start()
        command = [
            edge,
            f"--app={server.url}",
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-default-apps",
            "--disable-extensions",
            "--disable-sync",
            "--disable-features=msEdgeFirstRunExperience,Translate",
            "--window-size=1500,960",
            "--window-position=90,42",
            "--lang=zh-CN",
        ]
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return process.wait()
    except KeyboardInterrupt:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        return 0
    finally:
        server.stop()
        backend.close()
        shutil.rmtree(profile, ignore_errors=True)
