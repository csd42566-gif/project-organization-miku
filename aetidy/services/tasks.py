"""后台任务执行器：提交 → 工作线程执行 → 调用线程 poll 派发回调。

约束（v5/AGENTS.md）：
- 不 import tkinter；轮询由界面用 root.after 驱动，本模块只提供 poll / wait。
- 工作线程吞掉的结果必须留下诊断：业务异常交给 on_error，回调异常交给 diagnostics.note。
"""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable
from typing import Any

from .. import diagnostics

TaskCallback = Callable[[Any], None]
ErrorCallback = Callable[[str, BaseException], None]


class TaskRunner:
    """串行派发结果、并行执行的后台任务器；回调永远在调用 poll / wait 的线程上执行。"""

    def __init__(self, *, on_error: ErrorCallback | None = None, thread_prefix: str = "aetidy-task"):
        self._queue: queue.Queue[tuple[int, str, bool, Any, BaseException | None, TaskCallback | None,
                                      ErrorCallback | None]] = queue.Queue()
        self._on_error = on_error
        self._thread_prefix = thread_prefix
        self._lock = threading.Lock()
        self._next_id = 1
        self._pending = 0
        self._closed = False
        self._workers: set[threading.Thread] = set()

    @property
    def pending(self) -> int:
        with self._lock:
            return self._pending

    @property
    def busy(self) -> bool:
        return self.pending > 0

    def submit(self, fn: Callable[[], Any], *, on_done: TaskCallback | None = None,
               on_error: ErrorCallback | None = None, name: str | None = None) -> int:
        """在线程池之外起一个守护线程执行 fn；返回递增 task id。"""
        if not callable(fn):
            raise TypeError("TaskRunner.submit 需要可调用对象")
        if self._closed:
            raise RuntimeError("TaskRunner 已关闭")
        label = name or getattr(fn, "__name__", "任务")
        with self._lock:
            task_id = self._next_id
            self._next_id += 1
            self._pending += 1
            self._workers = {worker for worker in self._workers if worker.is_alive()}
        worker = threading.Thread(target=self._run, args=(task_id, label, fn, on_done, on_error),
                                  name=f"{self._thread_prefix}-{task_id}", daemon=True)
        with self._lock:
            self._workers.add(worker)
        try:
            worker.start()
        except RuntimeError as exc:
            with self._lock:
                self._pending -= 1
                self._workers.discard(worker)
            self._report(label, exc, on_error)
            return task_id
        return task_id

    def _run(self, task_id: int, label: str, fn: Callable[[], Any],
             on_done: TaskCallback | None, on_error: ErrorCallback | None) -> None:
        try:
            result = fn()
        except BaseException as exc:  # noqa: BLE001 - 工作线程边界必须把异常带回调用线程
            self._queue.put((task_id, label, False, None, exc, on_done, on_error))
        else:
            self._queue.put((task_id, label, True, result, None, on_done, on_error))

    def _join_workers(self, deadline: float | None) -> bool:
        """等工作线程完全退出，确保它们线程本地的数据库连接已释放。"""
        with self._lock:
            workers = list(self._workers)
        for worker in workers:
            if worker is threading.current_thread():
                continue
            if deadline is None:
                worker.join()
            else:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                worker.join(remaining)
        finished = not any(worker.is_alive() for worker in workers)
        if finished:
            with self._lock:
                self._workers.difference_update(workers)
        return finished

    def _report(self, label: str, exc: BaseException, handler: ErrorCallback | None) -> None:
        target = handler or self._on_error
        if target is None:
            diagnostics.note(f"后台任务「{label}」", exc)
            return
        try:
            target(label, exc)
        except Exception as callback_exc:  # noqa: BLE001 - 通知失败不能拖垮轮询
            diagnostics.note(f"后台任务「{label}」的错误回调", callback_exc)

    def _deliver(self, item) -> None:
        _task_id, label, ok, result, error, on_done, on_error = item
        with self._lock:
            self._pending = max(0, self._pending - 1)
        if ok:
            if on_done is not None:
                try:
                    on_done(result)
                except Exception as exc:  # noqa: BLE001 - 单个回调失败不影响后续结果
                    diagnostics.note(f"后台任务「{label}」的完成回调", exc)
        else:
            self._report(label, error, on_error)

    def poll(self, max_tasks: int | None = None) -> int:
        """非阻塞派发已完成任务，返回本次处理数量；只应在创建界面的线程调用。"""
        processed = 0
        while max_tasks is None or processed < max_tasks:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                break
            self._deliver(item)
            processed += 1
        return processed

    def wait(self, timeout: float | None = None) -> bool:
        """阻塞等待所有任务并派发回调（测试 / 命令行收尾用）。超时返回 False。"""
        deadline = None if timeout is None else time.monotonic() + max(0.0, timeout)
        while self.pending > 0:
            if deadline is None:
                item = self._queue.get()
            else:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                try:
                    item = self._queue.get(timeout=remaining)
                except queue.Empty:
                    return self.pending == 0
            self._deliver(item)
        return self._join_workers(deadline)

    def close(self, wait: bool = False, timeout: float | None = 1.0) -> None:
        """停止接收新任务；wait=True 时先等待队列排空。"""
        if wait:
            self.wait(timeout)
        self._closed = True
