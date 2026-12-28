"""统一的异常记录入口：静默吞错必须留下可诊断痕迹。"""

from __future__ import annotations

import sys


def note(where: str, exc: BaseException | None = None) -> None:
    """记录一次被兜住的异常。

    这类异常本来就不该打断主流程，但**不能什么都不留**：
    控制台 / 运行日志里至少有一行，方便排查。
    """
    if exc is None:
        detail = "未知异常"
    else:
        detail = f"{type(exc).__name__}: {exc}"
    line = f"[诊断] {where}: {detail}"
    print(line, file=sys.stderr)
    try:
        import logging

        logging.getLogger("aetidy").warning(line)
    except Exception as log_exc:  # noqa: BLE001 - 记录器失败也不能影响主流程
        print(f"[诊断] 记录器也失败了: {log_exc}", file=sys.stderr)


def trace(where: str) -> None:
    """在 except 里调用：自动取当前异常。"""
    note(where, sys.exc_info()[1])
