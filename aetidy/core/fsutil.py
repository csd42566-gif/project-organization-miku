"""文件小工具：全项目唯一实现。

收编 v4 的 4 份 human_size（media/prune/versioning/model）与 5 份原子写
（oneclick/frame_ai/batch/mcp_bridge/sequence_ai）——v4 八处乱源里
"同一件事多套做法"的教训，从 v5 第一块砖开始杜绝再造副本。

M1 迁移调用点时，以这里的输出格式为准与 v4 行为比对一次。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_UNITS = ("B", "KB", "MB", "GB", "TB", "PB")


def human_size(num: float) -> str:
    """字节数 → 人读的大小。

    契约：B 不带小数（"512 B"），其余单位一位小数（"1.5 KB"）。
    """
    size = float(num)
    for unit in _UNITS:
        if abs(size) < 1024.0 or unit == _UNITS[-1]:
            text = f"{int(size)}" if unit == "B" else f"{size:.1f}"
            return f"{text} {unit}"
        size /= 1024.0
    raise AssertionError("unreachable")


def atomic_write(path: str | os.PathLike[str], text: str, *, encoding: str = "utf-8") -> None:
    """原子写文本：先写临时文件再整体替换，避免写到一半被打断截断历史。

    目录不存在会自动创建；写入内容按原样落盘（不做换行翻译）。
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=target.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="") as fh:
            fh.write(text)
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
