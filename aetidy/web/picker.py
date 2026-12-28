"""在独立进程中打开原生文件 / 文件夹选择框。

HTTP 处理线程不直接创建 Tk 根窗口；子进程退出后父进程读取临时 JSON。
被 pythonw.exe 启动时同样可用。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def _choose(mode: str) -> list[str]:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
        root.update()
        if mode == "folder":
            chosen = filedialog.askdirectory(parent=root, title="选择包含 AE 工程的文件夹",
                                              mustexist=True)
            return [chosen] if chosen else []
        chosen_files = filedialog.askopenfilenames(
            parent=root,
            title="选择 After Effects 工程",
            filetypes=[("After Effects 工程", "*.aep *.aepx"), ("所有文件", "*.*")],
        )
        return [str(item) for item in chosen_files]
    finally:
        root.destroy()


def pick_native(mode: str, *, timeout: float = 600.0) -> list[str]:
    """打开原生对话框并返回所选路径；取消时返回空列表。"""
    if mode not in {"files", "folder"}:
        raise ValueError("mode 只能是 files 或 folder")
    with tempfile.TemporaryDirectory(prefix="aetidy-picker-") as tmp:
        output = Path(tmp) / "picked.json"
        command = [sys.executable, str(Path(__file__).resolve()), "--mode", mode,
                   "--output", str(output)]
        completed = subprocess.run(command, timeout=timeout, check=False)
        if completed.returncode != 0 or not output.exists():
            return []
        try:
            data = json.loads(output.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        return [str(item) for item in data] if isinstance(data, list) else []


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("files", "folder"), required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    picked = _choose(args.mode)
    Path(args.output).write_text(json.dumps(picked, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
