"""Project Organization（ みく） 主窗口：无边框自绘界面、页面切换、后台刷新 / 检索 / 导入。

主线程只做 Tk 绘制与交互；数据库和扫描工作全部交给 DashboardService，经
TaskRunner 回到这里派发。界面令牌全部来自 theme，不在本文件写颜色 / 字体字面量。
"""

from __future__ import annotations

import re
import tkinter as tk
from tkinter import filedialog, font as tkfont

from .. import APP_NAME, __version__, diagnostics
from ..services.dashboard import DashboardService, blank_snapshot
from ..services.tasks import TaskRunner
from . import chrome
from . import theme as T
from . import widgets as W
from .detail_view import draw_detail
from .home_view import draw_home
from .library_view import draw_library


def _error_text(exc):
    return str(exc) or type(exc).__name__


class App:
    """单 Canvas 自绘主窗口；持有服务、任务器与三个页面的状态。"""

    def __init__(self, root=None, *, db_path=None, service=None):
        self._closed = False
        self.root = root if root is not None else tk.Tk()
        self.service = service if service is not None else DashboardService(db_path=db_path)
        self.tasks = TaskRunner(on_error=self._task_error)
        self.root.title(f"{APP_NAME} v{__version__}")
        self.root.configure(bg=T.BG_BOTTOM)
        self.root.protocol("WM_DELETE_WINDOW", self.close_window)
        self.root.bind("<Map>", self._on_root_map, add="+")
        self.maximized = False
        self._minimized = False
        self._drag_offset = None
        self._initial_width, self._initial_height = self._choose_initial_size()
        self.width, self.height = self._initial_width, self._initial_height
        sx, sy = self._centered_position(self.width, self.height)
        self._normal_geometry = f"{self.width}x{self.height}+{sx}+{sy}"
        self.root.geometry(self._normal_geometry)
        self.root.overrideredirect(True)
        self.canvas = tk.Canvas(self.root, bg=T.BG_BOTTOM, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.root.update_idletasks()

        self.snapshot = blank_snapshot(loading=True)
        self.page = "home"
        self.refreshing = False
        self._refresh_pending = False
        self._importing = False
        self._search_seq = 0
        self._detail_seq = 0
        self.lib_query = ""
        self.lib_only_missing = False
        self.lib_results = []
        self.lib_loading = False
        self.lib_page = 0
        self.lib_page_size = 8
        self.home_query = ""
        self.detail_id = None
        self.detail_project = None
        self.detail_loading = False
        self._toast = None
        self._toast_after = None

        self.entries = {}
        self._entry_specs = {}
        self._entry_initial = {}
        self._entry_placeholder = {}
        self._entry_submit = {}
        self.home_entry = None
        self.library_entry = None
        self._poll_after = self.root.after(40, self._poll)
        try:
            self.refresh_snapshot()
        except BaseException:
            self.close_window()
            raise

    @property
    def importing(self):
        return self._importing

    # ---------- 窗口 ----------
    def _choose_initial_size(self):
        sw = max(640, int(self.root.winfo_screenwidth()))
        sh = max(480, int(self.root.winfo_screenheight()))
        avail_w = max(1, sw - 2 * T.SCREEN_MARGIN)
        avail_h = max(1, sh - 2 * T.SCREEN_MARGIN)
        return min(T.WINDOW_W, avail_w), min(T.WINDOW_H, avail_h)

    def _centered_position(self, width, height):
        sw = int(self.root.winfo_screenwidth())
        sh = int(self.root.winfo_screenheight())
        return max(0, (sw - width) // 2), max(0, (sh - height) // 2)

    def _drag_start(self, event):
        if self.maximized or self._closed:
            return
        self._drag_offset = (int(event.x_root) - self.root.winfo_x(),
                             int(event.y_root) - self.root.winfo_y())

    def _drag_move(self, event):
        if self._drag_offset is None or self.maximized or self._closed:
            return
        dx, dy = self._drag_offset
        x, y = int(event.x_root) - dx, int(event.y_root) - dy
        self.root.geometry(f"{self.width}x{self.height}+{x}+{y}")
        self._normal_geometry = f"{self.width}x{self.height}+{x}+{y}"

    def _drag_end(self, _event=None):
        self._drag_offset = None

    def minimize_window(self):
        if self._closed or self._minimized:
            return
        if not self.maximized:
            self._normal_geometry = self.root.geometry()
        self._minimized = True
        self.root.overrideredirect(False)
        self.root.iconify()

    def _on_root_map(self, event):
        if event.widget is self.root and self._minimized and not self._closed:
            self.root.after_idle(self._finish_restore)

    def _finish_restore(self):
        if self._closed or not self._minimized:
            return
        self.root.overrideredirect(True)
        if self.maximized:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            self.root.geometry(f"{sw}x{sh}+0+0")
            self.width, self.height = int(sw), int(sh)
        else:
            self.root.geometry(self._normal_geometry)
            self.root.update_idletasks()
            self.width, self.height = self._metrics_from_geometry(self.width, self.height)
        self._minimized = False
        self.render()

    def _metrics_from_geometry(self, fallback_w, fallback_h):
        actual_w, actual_h = self.root.winfo_width(), self.root.winfo_height()
        match = re.match(r"(\d+)x(\d+)", self._normal_geometry)
        if actual_w > 1 and actual_h > 1:
            return int(actual_w), int(actual_h)
        if match:
            return int(match.group(1)), int(match.group(2))
        return fallback_w, fallback_h

    def toggle_maximize(self):
        if self._closed or self._minimized:
            return
        if self.maximized:
            self.maximized = False
            self.root.geometry(self._normal_geometry)
            self.root.update_idletasks()
            self.width = self._initial_width if self.root.winfo_width() <= 1 else self.root.winfo_width()
            self.height = self._initial_height if self.root.winfo_height() <= 1 else self.root.winfo_height()
        else:
            self._normal_geometry = self.root.geometry()
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            self.maximized = True
            self.root.geometry(f"{sw}x{sh}+0+0")
            self.root.update_idletasks()
            self.width, self.height = int(sw), int(sh)
        self.render()

    def close_window(self):
        if self._closed:
            return
        self._closed = True
        for after_id in (self._poll_after, self._toast_after):
            if after_id is not None:
                try:
                    self.root.after_cancel(after_id)
                except tk.TclError:
                    pass
        self.tasks.close(wait=False)
        try:
            drained = self.tasks.wait(timeout=0.5)
            if drained:
                self.service.close()
        except Exception as exc:  # noqa: BLE001 - 关闭收尾不阻断窗口销毁
            diagnostics.note("关闭窗口时收尾", exc)
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self):
        self.root.mainloop()
        return 0

    # ---------- 调度与提示 ----------
    def _poll(self):
        if self._closed:
            return
        try:
            self.tasks.poll()
        finally:
            if not self._closed:
                self._poll_after = self.root.after(40, self._poll)

    def _task_error(self, label, exc):
        diagnostics.note(f"后台任务「{label}」", exc)
        if not self._closed:
            self.toast(f"{label}失败：{_error_text(exc)}", "danger")

    def toast(self, message, kind="info", duration_ms=3200):
        if self._closed:
            return
        if self._toast_after is not None:
            try:
                self.root.after_cancel(self._toast_after)
            except tk.TclError:
                pass
        self._toast = {"text": str(message), "kind": kind}
        self._toast_after = self.root.after(duration_ms, self._clear_toast)
        self.render()

    def _clear_toast(self):
        self._toast_after = None
        if self._closed:
            return
        self._toast = None
        self.render()

    def _draw_toast(self, c, width, height):
        data = self._toast
        if not data:
            return
        styles = {
            "info": (T.TOAST_BG, T.TOAST_BORDER, T.TEXT_SOFT, "info"),
            "success": (T.SUCCESS_TILE, T.SUCCESS, T.SUCCESS, "check"),
            "warning": (T.WARNING_TILE, T.WARNING, T.WARNING, "warning"),
            "danger": (T.DANGER_TILE, T.DANGER, T.TEXT_PRIMARY, "warning"),
        }
        fill, border, color, icon = styles.get(data["kind"], styles["info"])
        meter = tkfont.Font(root=c, font=T.TOAST_FONT)
        chrome_w = T.TOAST_PAD_X * 2 + T.TOPBAR_ICON_SIZE + T.TOAST_ICON_GAP
        toast_w = min(T.TOAST_MAX_W, meter.measure(data["text"]) + chrome_w)
        x, y = (width - toast_w) / 2, height - T.BOTTOM_MARGIN - T.TOAST_H
        W.round_rect(c, x, y, x + toast_w, y + T.TOAST_H, T.TOAST_H / 2, fill=fill,
                     outline=border, width=1, tags=("toast",))
        W.draw_icon(c, icon, x + T.TOAST_PAD_X + T.TOPBAR_ICON_SIZE / 2, y + T.TOAST_H / 2,
                    T.TOPBAR_ICON_SIZE, color, tags=("toast",))
        text = W.fit_text(c, data["text"], T.TOAST_FONT,
                          toast_w - chrome_w - T.SPACE_1)
        W.draw_text(c, x + T.TOAST_PAD_X + T.TOPBAR_ICON_SIZE + T.TOAST_ICON_GAP,
                    y + T.TOAST_H / 2, text, T.TOAST_FONT, color, anchor="w", tags=("toast",))

    # ---------- 原生输入框（覆盖在 Canvas 上，重绘时复用） ----------
    def _hide_entries(self):
        try:
            focused = self.root.focus_get()
        except (KeyError, tk.TclError):
            focused = None
        for key, entry in self.entries.items():
            try:
                if key != self.page or entry is not focused:
                    entry.place_forget()
            except tk.TclError:
                pass

    def _write_entry(self, entry, text, placeholder):
        entry.delete(0, "end")
        if text:
            entry.insert(0, text)
            entry.configure(fg=T.TEXT_PRIMARY)
            return False
        if placeholder:
            entry.insert(0, placeholder)
            entry.configure(fg=T.PLACEHOLDER_TEXT)
            return True
        entry.configure(fg=T.TEXT_PRIMARY)
        return False

    def place_entry(self, canvas, x, y, width, height, *, initial="", placeholder="",
                    on_submit=None, icon="search"):
        key = self.page
        self._entry_specs[key] = {"placeholder": placeholder}
        self._entry_submit[key] = on_submit
        entry = self.entries.get(key)
        if entry is None or not entry.winfo_exists():
            entry = tk.Entry(self.root, relief="flat", bd=0, highlightthickness=0,
                             bg=T.INPUT_BG, fg=T.TEXT_PRIMARY, insertbackground=T.TEXT_SECONDARY,
                             selectbackground=T.ACCENT_DEEP, selectforeground=T.TEXT_ON_ACCENT,
                             font=T.FONT_BODY)
            entry.bind("<Return>", lambda _e, k=key: self._entry_return(k))
            entry.bind("<FocusIn>", lambda _e, k=key: self._entry_focus_in(k))
            entry.bind("<FocusOut>", lambda _e, k=key: self._entry_focus_out(k))
            self.entries[key] = entry
            active = self._write_entry(entry, str(initial or ""), placeholder)
            self._entry_placeholder[key] = active
            self._entry_initial[key] = str(initial or "")
        elif initial != self._entry_initial.get(key, ""):
            active = self._write_entry(entry, str(initial or ""), placeholder)
            self._entry_placeholder[key] = active
            self._entry_initial[key] = str(initial or "")
        if key == "home":
            self.home_entry = entry
        elif key == "library":
            self.library_entry = entry
        W.round_rect(canvas, x, y, x + width, y + height, T.RADIUS_INPUT, fill=T.INPUT_BG,
                     outline=T.INPUT_BORDER, width=1)
        W.draw_icon(canvas, icon, x + T.SPACE_5, y + height / 2, T.TOPBAR_ICON_SIZE, T.TEXT_MUTED)
        text_x = x + T.SPACE_8 + T.SPACE_1
        entry_w = max(1, int(width - (text_x - x) - T.SPACE_4))
        entry.place(x=int(text_x), y=int(y + T.SPACE_1), width=entry_w,
                    height=max(1, int(height - T.SPACE_2)))
        return entry

    def _entry_focus_in(self, key):
        entry = self.entries.get(key)
        if entry is None or not self._entry_placeholder.get(key):
            return
        self._entry_placeholder[key] = False
        entry.delete(0, "end")
        entry.configure(fg=T.TEXT_PRIMARY)

    def _entry_focus_out(self, key):
        entry = self.entries.get(key)
        if entry is None or entry.get():
            return
        placeholder = self._entry_specs.get(key, {}).get("placeholder", "")
        if placeholder:
            self._entry_placeholder[key] = True
            entry.insert(0, placeholder)
            entry.configure(fg=T.PLACEHOLDER_TEXT)

    def _entry_return(self, key):
        callback = self._entry_submit.get(key)
        if callback is not None:
            callback()

    def entry_value(self, key):
        entry = self.entries.get(key)
        if entry is None or self._entry_placeholder.get(key):
            return ""
        return entry.get().strip()

    # ---------- 渲染 ----------
    def render(self):
        if self._closed:
            return
        c = self.canvas
        w, h = self.width, self.height
        c.delete("all")
        self._hide_entries()
        steps = max(2, T.BG_GRADIENT_STEPS)
        for i in range(steps):
            ratio = i / (steps - 1)
            y0 = h * i / steps
            y1 = h * (i + 1) / steps + 1
            c.create_line(0, y0, w, y0, fill=W.mix(T.BG_TOP, T.BG_BOTTOM, ratio), width=y1 - y0 + 1)
        active = "home" if self.page == "home" else "library"
        chrome.draw_topbar(c, self, w, active)
        chrome.draw_strip(c, self, w, self.snapshot)
        if self.page == "home":
            draw_home(c, self, self.snapshot, w, h)
        elif self.page == "library":
            draw_library(c, self, self.snapshot, w, h)
        else:
            draw_detail(c, self, self.detail_project, self.snapshot, w, h)
        c.tag_bind("drag_zone", "<ButtonPress-1>", self._drag_start)
        c.tag_bind("drag_zone", "<B1-Motion>", self._drag_move)
        c.tag_bind("drag_zone", "<ButtonRelease-1>", self._drag_end)
        self._draw_toast(c, w, h)

    # ---------- 导航 ----------
    def go_home(self):
        self.page = "home"
        self._search_seq += 1
        self.lib_loading = False
        self.render()

    def go_library(self):
        self.page = "library"
        self._load_library(reset_page=True)

    def clear_library_filter(self):
        self.lib_query = ""
        self.lib_only_missing = False
        self._load_library(reset_page=True)

    def submit_home_search(self, text=None):
        query = text.strip() if isinstance(text, str) else self.entry_value("home")
        self.home_query = query
        self.lib_query = query
        self.lib_only_missing = False
        self.go_library()

    def show_missing(self):
        self.lib_query = ""
        self.lib_only_missing = True
        if self.page == "library":
            self._load_library(reset_page=True)
        else:
            self.go_library()

    def show_about(self):
        self.toast(chrome.ABOUT_TEXT, "info")

    # ---------- 概览快照 ----------
    def refresh_snapshot(self):
        if self._closed:
            return
        if self.refreshing:
            self._refresh_pending = True
            self.render()
            return
        self.refreshing = True
        self.render()
        try:
            self.tasks.submit(self.service.snapshot, on_done=self._on_snapshot,
                              on_error=self._on_refresh_error, name="刷新概览")
        except RuntimeError as exc:
            self._on_refresh_error("刷新概览", exc)

    def _on_snapshot(self, snapshot):
        if self._closed:
            return
        self.snapshot = snapshot
        self.refreshing = False
        if self._refresh_pending:
            self._refresh_pending = False
            self.refresh_snapshot()
            return
        if self.page == "detail" and self.detail_id is not None:
            self._load_detail(self.detail_id)
        elif self.page == "library":
            self._load_library(reset_page=False)
        else:
            self.render()

    def _on_refresh_error(self, label, exc):
        diagnostics.note("刷新概览", exc)
        if self._closed:
            return
        self.refreshing = False
        self._refresh_pending = False
        self.toast(f"刷新概览失败：{_error_text(exc)}", "danger")

    # ---------- 工程库检索与翻页 ----------
    def _load_library(self, *, reset_page=True):
        self.lib_loading = True
        if reset_page:
            self.lib_page = 0
        self._search_seq += 1
        seq = self._search_seq
        self.render()
        query, missing = self.lib_query, self.lib_only_missing
        try:
            self.tasks.submit(lambda: self.service.search_projects(query, only_missing=missing),
                              on_done=lambda rows, s=seq: self._on_search_done(s, rows),
                              on_error=lambda label, exc, s=seq: self._on_search_error(s, label, exc),
                              name="检索工程库")
        except RuntimeError as exc:
            self._on_search_error(seq, "检索工程库", exc)

    def _on_search_done(self, seq, rows):
        if self._closed or seq != self._search_seq:
            return
        self.lib_loading = False
        self.lib_results = list(rows)
        self.lib_page = 0
        if self.page == "library":
            self.render()

    def _on_search_error(self, seq, label, exc):
        diagnostics.note("检索工程库", exc)
        if self._closed or seq != self._search_seq:
            return
        self.lib_loading = False
        self.toast(f"检索工程库失败：{_error_text(exc)}", "danger")

    def submit_library_search(self, text=None):
        if isinstance(text, str):
            self.lib_query = text.strip()
        else:
            self.lib_query = self.entry_value("library")
        self._load_library(reset_page=True)

    def toggle_missing_filter(self):
        self.lib_only_missing = not self.lib_only_missing
        self._load_library(reset_page=True)

    def prev_library_page(self):
        if self.lib_page > 0 and not self.lib_loading:
            self.lib_page -= 1
            self.render()

    def next_library_page(self):
        if self.lib_loading:
            return
        pages = max(1, (len(self.lib_results) + max(1, self.lib_page_size) - 1)
                    // max(1, self.lib_page_size))
        if self.lib_page + 1 < pages:
            self.lib_page += 1
            self.render()

    # ---------- 工程详情 ----------
    def open_project(self, project_id):
        if project_id is None or self._closed:
            return
        self.page = "detail"
        self.detail_id = project_id
        self.detail_project = None
        self._load_detail(project_id)

    def _load_detail(self, project_id):
        self.detail_loading = True
        self.detail_project = None
        self._detail_seq += 1
        seq = self._detail_seq
        self.render()
        try:
            self.tasks.submit(lambda pid=project_id: self.service.project_detail(pid),
                              on_done=lambda data, s=seq: self._on_detail_done(s, data),
                              on_error=lambda label, exc, s=seq: self._on_detail_error(s, label, exc),
                              name="读取工程详情")
        except RuntimeError as exc:
            self._on_detail_error(seq, "读取工程详情", exc)

    def _on_detail_done(self, seq, data):
        if self._closed or seq != self._detail_seq:
            return
        self.detail_project = data
        self.detail_loading = False
        if self.page == "detail":
            self.render()

    def _on_detail_error(self, seq, label, exc):
        diagnostics.note("读取工程详情", exc)
        if self._closed or seq != self._detail_seq:
            return
        self.detail_loading = False
        self.toast(f"读取工程详情失败：{_error_text(exc)}", "danger")

    # ---------- 导入 ----------
    def choose_files(self):
        paths = filedialog.askopenfilenames(parent=self.root, title="选择 After Effects 工程",
                                            filetypes=[("After Effects 工程", "*.aep *.aepx"),
                                                       ("所有文件", "*.*")])
        if paths:
            self.import_paths(paths)

    def choose_folder(self):
        path = filedialog.askdirectory(parent=self.root, title="选择包含工程文件的文件夹",
                                       mustexist=True)
        if path:
            self.import_paths([path])

    def import_paths(self, paths):
        if self._closed:
            return
        selected = list(dict.fromkeys(str(p) for p in paths if str(p).strip()))
        if not selected:
            return
        if self._importing:
            self.toast("已有工程正在导入，请等待本次完成。", "warning")
            return
        self._importing = True
        self.toast("正在扫描并导入所选工程…", "info", duration_ms=6000)
        try:
            self.tasks.submit(lambda: self.service.import_paths(selected),
                              on_done=self._on_import_done, on_error=self._on_import_error,
                              name="导入工程")
        except RuntimeError as exc:
            self._on_import_error("导入工程", exc)

    def _on_import_done(self, result):
        self._importing = False
        if self._closed:
            return
        data = result or {}
        total, added = int(data.get("total") or 0), int(data.get("added") or 0)
        updated = int(data.get("updated") or 0)
        raw_failed = data.get("failed") or 0
        failed = len(raw_failed) if isinstance(raw_failed, (list, tuple, dict, set)) else int(raw_failed)
        kind = "warning" if failed else "success"
        self.toast(f"导入完成：扫描 {total} 个 · 新增 {added} · 更新 {updated} · 失败 {failed}", kind)
        self.refresh_snapshot()

    def _on_import_error(self, label, exc):
        self._importing = False
        diagnostics.note("导入工程", exc)
        if self._closed:
            return
        self.toast(f"导入失败：{_error_text(exc)}", "danger")
