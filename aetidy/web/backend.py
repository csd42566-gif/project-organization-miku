"""Web 界面的服务层适配：快照、检索、详情、异步导入与限时撤回。

审批闸门只负责收集“允许 / 拒绝”；真正的写入始终由这里完成。导入按所选
条目逐项推进，撤回只移除本批新增的索引记录，不改动任何源文件。
"""

from __future__ import annotations

import logging
import os
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..services.dashboard import DashboardService

log = logging.getLogger(__name__)

UNDO_WINDOW_SECONDS = 10.0
REMOVE_WINDOW_SECONDS = 10.0
SUPPORTED_SUFFIXES = {".aep", ".aepx"}
_MAX_SELECTION = 200
_PREVIEW_TYPES: dict[str, tuple[str, str]] = {
    ".mp4": ("video", "video/mp4"), ".m4v": ("video", "video/mp4"), ".webm": ("video", "video/webm"),
    ".mov": ("video", "video/quicktime"), ".ogv": ("video", "video/ogg"),
    ".mp3": ("audio", "audio/mpeg"), ".wav": ("audio", "audio/wav"), ".m4a": ("audio", "audio/mp4"),
    ".aac": ("audio", "audio/aac"), ".ogg": ("audio", "audio/ogg"), ".oga": ("audio", "audio/ogg"),
    ".flac": ("audio", "audio/flac"),
    ".png": ("image", "image/png"), ".jpg": ("image", "image/jpeg"), ".jpeg": ("image", "image/jpeg"),
    ".gif": ("image", "image/gif"), ".webp": ("image", "image/webp"), ".bmp": ("image", "image/bmp"),
    ".avif": ("image", "image/avif"),
}


class UndoExpired(ValueError):
    """本次导入已超过撤回时限。"""


class ImportConflict(ValueError):
    """当前导入状态不允许执行该操作。"""


class PreviewUnavailable(ValueError):
    """素材不存在或当前无法预览。"""


class PreviewUnsupported(PreviewUnavailable):
    """浏览器不能直接呈现这种素材格式。"""


class LaunchError(RuntimeError):
    """没有可用的外部程序来打开或定位目标。"""


def _launch_external(path: str, action: str) -> None:
    if action == "ae":
        if os.name == "nt":
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return
    if os.name == "nt":
        subprocess.Popen(["explorer.exe", f"/select,{path}"])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", str(Path(path).parent)])


@dataclass
class ImportJob:
    id: str
    paths: list[str]
    total: int
    state: str = "queued"
    completed: int = 0
    current: str = ""
    added: int = 0
    updated: int = 0
    added_ids: list[int] = field(default_factory=list)
    failed: list[dict[str, str]] = field(default_factory=list)
    error: str = ""
    removed: int = 0
    created_at: float = field(default_factory=time.monotonic)
    completed_at: float | None = None
    undone: bool = False
    undoing: bool = False

    def public(self) -> dict[str, Any]:
        now = time.monotonic()
        left = 0.0
        if self.completed_at is not None and not self.undone:
            left = max(0.0, UNDO_WINDOW_SECONDS - (now - self.completed_at))
        return {
            "id": self.id,
            "state": self.state,
            "total": self.total,
            "completed": self.completed,
            "current": self.current,
            "added": self.added,
            "updated": self.updated,
            "failed": list(self.failed),
            "error": self.error,
            "undone": self.undone,
            "removed": self.removed,
            "undo_available": bool(self.added_ids) and not self.undone and not self.undoing and left > 0,
            "undo_seconds": left,
        }


@dataclass
class RemovalJob:
    id: str
    project_id: int
    project_name: str
    snapshot: dict[str, Any] = field(repr=False)
    removed_at: float = field(default_factory=time.monotonic)
    state: str = "removed"
    restored_id: int | None = None

    def public(self) -> dict[str, Any]:
        left = 0.0
        if self.state == "removed":
            left = max(0.0, REMOVE_WINDOW_SECONDS - (time.monotonic() - self.removed_at))
        state = "expired" if self.state == "removed" and left <= 0 else self.state
        return {
            "id": self.id,
            "project_id": self.project_id,
            "project_name": self.project_name,
            "state": state,
            "undo_available": state == "removed",
            "undo_seconds": left,
            "restored_id": self.restored_id,
        }


class WebBackend:
    """可供多个本地 HTTP 请求线程调用的窄接口。"""

    def __init__(self, service: DashboardService | None = None, db_path: str | None = None,
                 picker: Callable[[str], list[str]] | None = None,
                 launcher: Callable[[str, str], None] | None = None):
        if service is not None and db_path is not None:
            raise ValueError("service 与 db_path 只能给一个")
        self.service = service if service is not None else DashboardService(db_path=db_path)
        self._picker = picker
        self._launcher = launcher
        self._lock = threading.RLock()
        self._import_lock = threading.Lock()
        self._jobs: dict[str, ImportJob] = {}
        self._removals: dict[str, RemovalJob] = {}
        self._threads: list[threading.Thread] = []

    # ---------- 只读 ----------

    def settings(self) -> dict[str, str]:
        try:
            value = self.service.library.setting("detail_style", "C")
        finally:
            self.service.library.close_thread_connection()
        return {"detail_style": value if value in {"A", "B", "C"} else "C"}

    def update_settings(self, detail_style: Any) -> dict[str, str]:
        if not isinstance(detail_style, str) or detail_style not in {"A", "B", "C"}:
            raise ValueError("detail_style 只能是 A、B 或 C")
        try:
            self.service.library.set_setting("detail_style", detail_style)
        finally:
            self.service.library.close_thread_connection()
        return {"detail_style": detail_style}

    def snapshot(self) -> dict[str, Any]:
        return self.service.snapshot()

    def search_projects(self, query: str = "", *, only_missing: bool = False) -> dict[str, Any]:
        rows = self.service.search_projects(query, only_missing=only_missing)
        return {"items": rows, "total": len(rows)}

    def project_detail(self, project_id: int) -> dict[str, Any] | None:
        return self.service.project_detail(project_id)

    # ---------- 原生选择 ----------

    def pick(self, mode: str) -> dict[str, Any]:
        if mode not in {"files", "folder"}:
            raise ValueError("mode 只能是 files 或 folder")
        raw = self._dialog(mode)
        items = [self._describe(path) for path in raw if str(path).strip()]
        return {"mode": mode, "items": items}

    def _dialog(self, mode: str) -> list[str]:
        if self._picker is not None:
            return list(self._picker(mode) or [])
        from .picker import pick_native

        return pick_native(mode)

    @staticmethod
    def _describe(path: str | Path) -> dict[str, str]:
        target = Path(path)
        is_dir = target.is_dir()
        suffix = target.suffix.lower().lstrip(".")
        return {
            "path": str(target),
            "name": target.name or str(target),
            "parent": str(target.parent),
            "kind": "folder" if is_dir else "file",
            "ext": "folder" if is_dir else (suffix or "file"),
        }

    # ---------- 导入与撤回 ----------

    @staticmethod
    def _validate(paths: Any) -> list[str]:
        if not isinstance(paths, list) or not paths:
            raise ValueError("没有选择工程文件或文件夹")
        if len(paths) > _MAX_SELECTION:
            raise ValueError(f"一次最多选择 {_MAX_SELECTION} 个条目")
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in paths:
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError("路径格式不正确")
            target = Path(raw)
            if not target.exists():
                raise ValueError(f"找不到路径：{raw}")
            if not target.is_dir() and target.suffix.lower() not in SUPPORTED_SUFFIXES:
                raise ValueError(f"只支持 .aep / .aepx 或文件夹：{target.name}")
            key = str(target).casefold()
            if key not in seen:
                seen.add(key)
                cleaned.append(str(target))
        return cleaned

    def start_import(self, paths: Any) -> dict[str, Any]:
        selected = self._validate(paths)
        job = ImportJob(id=secrets.token_urlsafe(9), paths=selected, total=len(selected))
        with self._lock:
            self._jobs[job.id] = job
            worker = threading.Thread(target=self._run_import, args=(job,),
                                      name=f"aetidy-import-{job.id}", daemon=True)
            self._threads = [t for t in self._threads if t.is_alive()]
            self._threads.append(worker)
        worker.start()
        return job.public()

    def _project_ids(self) -> set[int]:
        return {int(row["id"]) for row in self.service.search_projects("")}

    def _run_import(self, job: ImportJob) -> None:
        final_state = "done"
        try:
            with self._import_lock:
                before = self._project_ids()
                for index, path in enumerate(job.paths, start=1):
                    job.current = Path(path).name
                    self._import_one(job, path)
                    job.completed = index
                job.added_ids = sorted(self._project_ids() - before)
                job.added = len(job.added_ids)
        except Exception as exc:  # 错误写进任务状态，交给界面显示
            final_state = "failed"
            job.error = str(exc) or type(exc).__name__
            log.exception("Web 导入失败 job=%s", job.id)
        finally:
            # 状态是界面开始轮询撤回窗口的信号：时间戳必须先于 done 对外可见。
            with self._lock:
                job.current = ""
                job.completed_at = time.monotonic()
                job.state = final_state

    def _import_one(self, job: ImportJob, path: str) -> None:
        try:
            result = self.service.import_paths([path])
        except Exception as exc:
            job.failed.append({"path": path, "reason": str(exc)})
            log.warning("导入条目失败 %s: %s", path, exc)
            return
        job.updated += int(result.get("updated") or 0)
        for entry in result.get("failed") or []:
            if isinstance(entry, (tuple, list)) and len(entry) >= 2:
                job.failed.append({"path": str(entry[0]), "reason": str(entry[1])})
            else:
                job.failed.append({"path": path, "reason": str(entry)})

    def import_status(self, import_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._get_job(import_id)
            return job.public()

    def undo_import(self, import_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._get_job(import_id)
            if job.state in {"queued", "running"}:
                raise ImportConflict("导入尚未完成，暂时不能撤回")
            if job.undoing:
                raise ImportConflict("这次导入正在撤回")
            if job.undone:
                return job.public()
            if not job.added_ids:
                raise ImportConflict("本次没有可撤回的新增工程")
            elapsed = time.monotonic() - (job.completed_at or 0.0)
            if elapsed > UNDO_WINDOW_SECONDS:
                raise UndoExpired("10 秒撤回窗口已结束")
            ids = list(job.added_ids)
            job.undoing = True
        try:
            with self._import_lock:
                for project_id in ids:
                    self.service.library.remove(project_id)
                self.service.library.close_thread_connection()
        except Exception:
            with self._lock:
                job.undoing = False
            raise
        with self._lock:
            job.undoing = False
            job.removed = len(ids)
            job.added_ids = []
            job.undone = True
            return job.public()

    def _get_job(self, import_id: str) -> ImportJob:
        job = self._jobs.get(str(import_id))
        if job is None:
            raise KeyError("找不到这次导入任务")
        return job

    def wait_import(self, import_id: str, timeout: float = 10.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status = self.import_status(import_id)
            if status["state"] not in {"queued", "running"}:
                return status
            time.sleep(0.02)
        raise TimeoutError("等待导入任务超时")

    # ---------- 移出索引与限时恢复 ----------

    def remove_project(self, project_id: int) -> dict[str, Any]:
        with self._import_lock:
            snapshot = self.service.detach_project(int(project_id))
        if snapshot is None:
            raise KeyError("找不到这个工程，可能已被移除")
        project = snapshot["project"]
        job = RemovalJob(id=secrets.token_urlsafe(9), project_id=int(project["id"]),
                         project_name=str(project.get("name") or "未命名工程"), snapshot=snapshot)
        with self._lock:
            self._removals[job.id] = job
            return job.public()

    def removal_status(self, removal_id: str) -> dict[str, Any]:
        with self._lock:
            return self._get_removal(removal_id).public()

    def undo_remove(self, removal_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._get_removal(removal_id)
            if job.state == "restored":
                return job.public()
            if job.state == "restoring":
                raise ImportConflict("正在恢复这个工程，请稍候")
            if job.state != "removed":
                raise UndoExpired("10 秒恢复窗口已结束，可以重新导入工程")
            if job.public()["state"] == "expired":
                job.state = "expired"
                job.snapshot = {}
                raise UndoExpired("10 秒恢复窗口已结束，可以重新导入工程")
            job.state = "restoring"
            snapshot = job.snapshot
        try:
            with self._import_lock:
                restored_id = self.service.restore_project(snapshot)
        except (ValueError, sqlite3.Error) as exc:
            with self._lock:
                job.state = "removed"
            raise ImportConflict(f"无法恢复工程：{exc}") from exc
        except Exception:
            with self._lock:
                job.state = "removed"
            raise
        with self._lock:
            job.state = "restored"
            job.restored_id = restored_id
            job.snapshot = {}
            return job.public()

    def _get_removal(self, removal_id: str) -> RemovalJob:
        job = self._removals.get(str(removal_id))
        if job is None:
            raise KeyError("找不到这次移出记录")
        return job

    # ---------- 本地预览与外部程序 ----------

    def resolve_media(self, project_id: int, footage_index: int) -> dict[str, Any]:
        """只从已入库工程的素材引用定位本地文件；拒绝任意路径。"""
        detail = self.project_detail(project_id)
        if detail is None:
            raise KeyError("找不到这个工程，可能已被移除")
        footages = detail.get("footages") or []
        if footage_index < 0 or footage_index >= len(footages):
            raise IndexError("找不到这条素材引用")
        footage = footages[footage_index]
        suffix = Path(str(footage.get("resolved_path") or footage.get("source_path") or "")).suffix.lower()
        spec = _PREVIEW_TYPES.get(suffix)
        if spec is None:
            raise PreviewUnsupported("这种素材格式暂不支持内联预览")
        if not bool(footage.get("exists_flag")):
            raise PreviewUnavailable("源素材当前不在磁盘上")
        path = Path(str(footage.get("resolved_path") or ""))
        try:
            if not path.is_file():
                raise PreviewUnavailable("源素材当前不在磁盘上")
            size = path.stat().st_size
        except OSError as exc:
            raise PreviewUnavailable("源素材当前无法读取") from exc
        kind, mime = spec
        return {"path": path, "size": size, "mime": mime, "kind": kind,
                "name": str(footage.get("name") or path.name)}

    def open_target(self, project_id: int, action: str, footage_index: int | None = None) -> dict[str, Any]:
        """用 AE 打开工程，或在资源管理器中定位工程 / 选中的源素材。"""
        if action not in {"ae", "reveal"}:
            raise ValueError("不支持的打开方式")
        if action == "ae" and footage_index is not None:
            raise ValueError("用 AE 打开只作用于工程文件")
        detail = self.project_detail(project_id)
        if detail is None:
            raise KeyError("找不到这个工程，可能已被移除")
        target = Path(str(detail.get("path") or ""))
        name = str(detail.get("name") or target.name)
        if footage_index is not None:
            footages = detail.get("footages") or []
            if footage_index < 0 or footage_index >= len(footages):
                raise IndexError("找不到这条素材引用")
            footage = footages[footage_index]
            target = Path(str(footage.get("resolved_path") or ""))
            name = str(footage.get("name") or target.name)
            if not bool(footage.get("exists_flag")) or not target.is_file():
                raise LaunchError("源素材当前不在磁盘上，无法定位")
        elif action == "ae" and not target.is_file():
            raise LaunchError("工程文件当前不在原位置，无法用 AE 打开")
        try:
            if self._launcher is not None:
                self._launcher(str(target), action)
            else:
                _launch_external(str(target), action)
        except OSError as exc:
            if action == "ae":
                raise LaunchError("没有找到能打开这个工程的 After Effects，请检查系统文件关联") from exc
            raise LaunchError("无法打开资源管理器来定位这个文件") from exc
        return {"ok": True, "action": action, "project_id": int(project_id), "name": name}

    def close(self) -> None:
        with self._lock:
            threads = list(self._threads)
            for removal in self._removals.values():
                removal.snapshot = {}
        for worker in threads:
            if worker.is_alive():
                worker.join(timeout=2.0)
        self.service.close()

    def __enter__(self) -> "WebBackend":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
