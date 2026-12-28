"""DashboardService：界面读取工程库、导入工程、生成概览快照的唯一入口。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable

from ..core import fsutil
from ..core.library import Library
from ..core.scanner import scan_roots


def blank_snapshot(*, loading: bool = True) -> dict[str, Any]:
    """界面首帧 / 读库期间使用的零值快照，不含任何演示数据。"""
    return {
        "stats": {"projects": 0, "size": 0, "missing": 0, "layers": 0, "comps": 0,
                  "footages": 0, "categories": 0},
        "projects": [],
        "recent": [],
        "recent_comps": [],
        "library_path": "",
        "library_dir": "",
        "scanned_at": 0,
        "last_scan": "正在读取…" if loading else "尚未整理",
        "total_footages": 0,
        "missing": 0,
        "healthy_footages": 0,
        "coverage": 0.0,
        "size_text": fsutil.human_size(0),
        "ready": False,
    }


def _when(timestamp: Any, pattern: str = "%m/%d %H:%M") -> str:
    try:
        stamp = float(timestamp or 0)
    except (TypeError, ValueError):
        return ""
    if stamp <= 0:
        return ""
    try:
        return datetime.fromtimestamp(stamp).strftime(pattern)
    except (OverflowError, OSError, ValueError):
        return ""


class DashboardService:
    """封装 Library：所有方法可在工作线程调用；写库只经 core.scanner。"""

    def __init__(self, library: Library | None = None, db_path: str | None = None):
        if library is not None and db_path is not None:
            raise ValueError("library 与 db_path 只能给一个")
        self.library = library if library is not None else Library(db_path)

    @property
    def library_path(self) -> str:
        return str(self.library.path)

    def snapshot(self) -> dict[str, Any]:
        """一次汇总首页所需的全部只读指标；空库也返回结构完整的零值快照。"""
        try:
            return self._snapshot()
        finally:
            self.library.close_thread_connection()

    def _snapshot(self) -> dict[str, Any]:
        stats = self.library.stats()
        projects = self.library.search(order="mtime")
        scanned_at = max((float(row.get("scanned_at") or 0) for row in projects), default=0.0)
        comps: list[dict[str, Any]] = []
        for project in projects[:24]:
            detail = self.library.get(project["id"])
            if not detail:
                continue
            for comp in detail.get("comps", []):
                if len(comps) >= 6:
                    break
                comps.append({
                    "name": str(comp.get("name") or "未命名合成"),
                    "project_id": project["id"],
                    "project_name": str(project.get("name") or ""),
                    "layer_count": int(comp.get("layer_count") or 0),
                })
            if len(comps) >= 6:
                break
        total_footages = int(stats.get("footages") or 0)
        missing = int(stats.get("missing") or 0)
        healthy = max(0, total_footages - missing)
        coverage = (healthy / total_footages) if total_footages else 0.0
        library_dir = Path(self.library.path).parent.name or "library"
        return {
            "stats": stats,
            "projects": projects,
            "recent": projects[:8],
            "recent_comps": comps,
            "library_path": str(self.library.path),
            "library_dir": library_dir,
            "scanned_at": scanned_at,
            "last_scan": _when(scanned_at) or "尚未整理",
            "total_footages": total_footages,
            "missing": missing,
            "healthy_footages": healthy,
            "coverage": max(0.0, min(1.0, coverage)),
            "size_text": fsutil.human_size(int(stats.get("size") or 0)),
            "ready": True,
        }

    def search_projects(self, query: str = "", *, only_missing: bool = False) -> list[dict[str, Any]]:
        try:
            return self.library.search(query=query, only_missing=only_missing, order="mtime")
        finally:
            self.library.close_thread_connection()

    def project_detail(self, project_id: int) -> dict[str, Any] | None:
        try:
            return self.library.get(int(project_id))
        finally:
            self.library.close_thread_connection()

    def detach_project(self, project_id: int) -> dict[str, Any] | None:
        """移出工程索引并返回完整快照，供调用方在限时窗口内恢复。"""
        try:
            return self.library.detach_project(int(project_id))
        finally:
            self.library.close_thread_connection()

    def restore_project(self, snapshot: dict[str, Any]) -> int:
        """按快照恢复索引；具体冲突由数据库层整笔回滚并抛出。"""
        try:
            return self.library.restore_project(snapshot)
        finally:
            self.library.close_thread_connection()

    def import_paths(self, paths: Iterable[str],
                     progress: Callable[[int, int, str], None] | None = None) -> dict[str, object]:
        roots = [str(Path(path)) for path in paths if str(path).strip()]
        if not roots:
            raise ValueError("没有选择工程文件或文件夹")
        try:
            return scan_roots(self.library, roots, progress=progress)
        finally:
            self.library.close_thread_connection()

    def close(self) -> None:
        self.library.close()

    def __enter__(self) -> "DashboardService":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
