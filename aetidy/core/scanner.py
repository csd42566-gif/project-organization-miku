"""扫描目录 / 导入 AE 工程文件到工程库。

v5 精简：只认 AE 工程（.aep/.aepx），多宿主（Pr/达芬奇/剪映/CapCut）
的草稿识别不迁移（方案 §0 功能边界）。
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable, Iterable, Iterator

from .library import Library
from .model import ProjectInfo
from .parse.reader import SUPPORTED_EXTS, UnsupportedProject, is_autosave, read_project

Progress = Callable[[int, int, str], None]
SKIP_DIRS = {
    "$recycle.bin", "system volume information", "windows", "node_modules",
    "__pycache__", ".git", "appdata",
}


_ROOT_CACHE: dict[str, str] = {}


def clear_project_root_cache() -> None:
    """文件夹结构变了（刷新 / 重新扫描）时清一下缓存。"""
    _ROOT_CACHE.clear()


def project_root_for(path: str | Path, *, max_up: int = 4) -> Path:
    """从一个 .aep 反推它属于哪个"工程文件夹"。

    常见情况一：解压出来会多套一层同名文件夹
        D:\\作品\\（临摹）MG动画\\（临摹）MG动画\\xxx.aep
    常见情况二：一个工程里放了好几个 .aep（正片 + 副本 + 分段的工程）
        ...\\（临摹）MG动画\\正片.aep
        ...\\（临摹）MG动画\\最后两段镜头\\最后两段.aep
    两种都算**同一个工程**。做法：从 .aep 所在目录往上走，只要父目录满足
      · 是"多套了一层同名文件夹"（父目录里只有这一个同名文件夹、没别的文件），或
      · 父目录本身就是一个工程文件夹（里面直接放着 1~3 个 .aep），
    就继续往上，直到不满足为止。这样"分段工程放在子文件夹里"也会归到同一个工程。
    """
    cache_key = os.path.normcase(str(path))
    cached = _ROOT_CACHE.get(cache_key)
    if cached:
        return Path(cached)
    file_path = Path(path)
    folder = file_path.parent
    for _ in range(max_up):
        parent = folder.parent
        if str(parent) == str(folder) or not parent.is_dir():
            break
        try:
            entries = list(parent.iterdir())
        except OSError:
            break
        dirs = [e for e in entries if e.is_dir() and not e.name.startswith(".")]
        files = [e for e in entries if e.is_file() and not e.name.startswith(".")]
        same_name_wrapper = (
            os.path.normcase(parent.name) == os.path.normcase(folder.name)
            and len(dirs) == 1
            and not files
            and os.path.normcase(str(dirs[0])) == os.path.normcase(str(folder))
        )
        project_files = [f for f in files if f.suffix.lower() in SUPPORTED_EXTS]
        parent_is_project = 1 <= len(project_files) <= 3
        if same_name_wrapper or parent_is_project:
            folder = parent
            continue
        break
    if cache_key:
        _ROOT_CACHE[cache_key] = str(folder)
    return folder


def iter_project_files(
    roots: Iterable[str | Path],
    *,
    recursive: bool = True,
    include_autosave: bool = False,
    follow_links: bool = False,
    exts: Iterable[str] | None = None,
) -> Iterator[Path]:
    wanted = {e.lower() for e in (exts or SUPPORTED_EXTS)}
    for root in roots:
        root_path = Path(root)
        if root_path.is_file():
            if root_path.suffix.lower() in wanted:
                yield root_path
            continue
        if not root_path.is_dir():
            continue
        if not recursive:
            for entry in sorted(root_path.iterdir()):
                if entry.is_file() and entry.suffix.lower() in wanted:
                    yield entry
            continue
        for current, dirs, files in os.walk(root_path, followlinks=follow_links):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS and not d.startswith(".")]
            for name in sorted(files):
                candidate = Path(current) / name
                if candidate.suffix.lower() not in wanted:
                    continue
                if not include_autosave and is_autosave(candidate):
                    continue
                yield candidate


def index_files(
    library: Library,
    files: Iterable[str | Path],
    *,
    progress: Progress | None = None,
    resolve_media: bool = True,
    add_tags: Iterable[str] = (),
    note: str = "",
) -> dict[str, object]:
    """把一批 AE 工程文件解析后写入工程库。"""
    file_list = [Path(f) for f in files]
    total = len(file_list)
    added = 0
    updated = 0
    failed: list[tuple[str, str]] = []
    tags = [t for t in add_tags if t]
    for index, path in enumerate(file_list, start=1):
        if progress:
            progress(index, total, str(path))
        try:
            info = read_project(path, resolve_media=resolve_media)
        except UnsupportedProject as exc:
            failed.append((str(path), str(exc)))
            continue
        except (OSError, ValueError) as exc:
            failed.append((str(path), f"读取失败：{exc}"))
            continue
        existed = library.find_by_path(info.path) is not None
        if tags:
            info.tags = list(tags)
        if note:
            info.note = note
        library.upsert(info)
        if existed:
            updated += 1
        else:
            added += 1
    return {
        "total": total,
        "added": added,
        "updated": updated,
        "failed": failed,
        "finished_at": time.time(),
    }


def scan_roots(
    library: Library,
    roots: Iterable[str | Path],
    *,
    recursive: bool = True,
    include_autosave: bool = False,
    progress: Progress | None = None,
) -> dict[str, object]:
    files = list(iter_project_files(roots, recursive=recursive, include_autosave=include_autosave))
    result = index_files(library, files, progress=progress)
    result["roots"] = [str(r) for r in roots]
    return result
