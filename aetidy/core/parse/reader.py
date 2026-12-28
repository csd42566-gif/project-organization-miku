"""按扩展名分派到对应解析器。"""

from __future__ import annotations

from pathlib import Path

from .aep import UnsupportedProject, read_aep
from .aepx import read_aepx

SUPPORTED_EXTS = {".aep", ".aepx"}
AUTOSAVE_KEYWORDS = ("自动保存", "autosave", "auto-save", "auto save", "自动恢复")


def is_autosave(path: str | Path) -> bool:
    lowered = str(path).lower()
    return any(keyword.lower() in lowered for keyword in AUTOSAVE_KEYWORDS)


def read_project(path: str | Path, *, resolve_media: bool = True):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".aep":
        return read_aep(path, resolve_media=resolve_media)
    if suffix == ".aepx":
        return read_aepx(path, resolve_media=resolve_media)
    raise UnsupportedProject(f"不支持的工程格式：{suffix or path.name}")


__all__ = ["read_project", "UnsupportedProject", "SUPPORTED_EXTS", "is_autosave"]
