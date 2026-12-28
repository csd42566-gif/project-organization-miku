"""Project Organization（ みく） 命令行入口：默认打开高清界面；--classic 回退到旧 Tk 主窗口。"""

from __future__ import annotations

import sys

from aetidy import APP_NAME, __version__


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("--version", "-V"):
        print(f"{APP_NAME} v{__version__}")
        return 0
    if args and args[0] == "--classic":
        from aetidy.ui.app import App

        return App().run()
    from aetidy.web.launcher import run_web

    return run_web()
