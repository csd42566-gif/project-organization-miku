"""在隔离临时库上启动真实主窗口并保存三页截图（不接触默认 data/）。

用法：
    <python> v5/tools/preview_ui.py --output docs/ui-preview
"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import tempfile
import time
from pathlib import Path

import tkinter as tk
from PIL import ImageGrab

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aetidy.services.dashboard import DashboardService
from aetidy.ui.app import App
from tests import fixtures


def _enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass


def _build_demo(folder: Path) -> None:
    base = fixtures.make_sample_folder(folder)
    media = [base["video"], base["image"]]
    fixtures.make_aepx(
        folder / "晨雾旅行宣传片.aepx", name="晨雾旅行宣传片",
        comps=[("主片 · 4K 调色", 3840, 2160, 18, 68.5, 25.0),
               ("竖版 · 抖音", 1080, 1920, 11, 31.0, 30.0),
               ("片头标识", 1920, 1080, 7, 6.0, 25.0)],
        media=media + [str(folder / "素材" / "航拍素材.mp4")],
    )
    fixtures.make_aep(
        folder / "Neon Pulse 视觉包装.aep", project_name="Neon Pulse 视觉包装",
        comps=[("主标题动效", 16), ("转场 · 故障", 12), ("尾版", 8), ("备用版本", 6)],
        media=media + [r"D:\素材\霓虹光效.mp4", r"D:\素材\故障音效.wav"], ae_major=24,
    )
    fixtures.make_aepx(
        folder / "山茶花品牌短片.aepx", name="山茶花品牌短片",
        comps=[("品牌故事 · 主片", 2560, 1440, 24, 92.0, 24.0),
               ("产品特写", 1920, 1080, 15, 18.0, 25.0),
               ("片尾落版", 1920, 1080, 9, 8.5, 25.0),
               ("社交平台方版", 1080, 1080, 10, 25.0, 30.0),
               ("预告 · 15 秒", 1920, 1080, 12, 15.0, 25.0)],
        media=media,
    )
    fixtures.make_aep(
        folder / "年末庆典开场.aep", project_name="年末庆典开场",
        comps=[("舞台主屏开场", 22), ("倒计时", 8), ("主标题", 13)],
        media=media + [r"D:\素材\舞台灯光.mp4", r"D:\素材\金粉粒子.png"], ae_major=25,
    )
    fixtures.make_aepx(
        folder / "未来实验室 UI 动效.aepx", name="未来实验室 UI 动效",
        comps=[("主界面演示", 2560, 1440, 29, 44.0, 60.0),
               ("图标循环", 800, 800, 8, 4.0, 60.0),
               ("数据图表", 1920, 1080, 17, 16.0, 30.0)],
        media=media + [r"D:\素材\界面音效.wav"],
    )
    fixtures.make_aepx(
        folder / "极光音乐节预告.aepx", name="极光音乐节预告",
        comps=[("60 秒预告", 1920, 1080, 20, 60.0, 25.0), ("竖屏预告", 1080, 1920, 14, 30.0, 30.0)],
        media=media,
    )


def _pump(app: App, predicate, timeout=8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.root.update()
        if not app.tasks.pending and predicate():
            app.root.update_idletasks()
            return True
        time.sleep(0.025)
    return False


def _shot(app: App, path: Path) -> tuple[int, int]:
    root = app.root
    root.attributes("-topmost", True)
    root.lift()
    root.update()
    time.sleep(0.35)
    root.update()
    x, y = root.winfo_rootx(), root.winfo_rooty()
    w, h = root.winfo_width(), root.winfo_height()
    image = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    image.save(path)
    root.attributes("-topmost", False)
    return image.size


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="docs/ui-preview", help="截图输出目录（相对 v5）")
    args = parser.parse_args()
    out_dir = Path(args.output)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    _enable_dpi_awareness()
    with tempfile.TemporaryDirectory(prefix="aetidy-preview-") as tmp:
        tmp_path = Path(tmp)
        os.environ["AETIDY_HOME"] = str(tmp_path)
        samples = tmp_path / "projects"
        _build_demo(samples)
        db_path = tmp_path / "library.db"
        with DashboardService(db_path=str(db_path)) as service:
            imported = service.import_paths([str(samples)])
            print("隔离演示库导入:", imported, "db=", db_path)
        app = App(db_path=str(db_path))
        try:
            if not _pump(app, lambda: app.snapshot.get("ready") and not app.refreshing):
                raise RuntimeError("概览加载超时")
            home_size = _shot(app, out_dir / "home.png")
            print("home:", home_size, "stats=", app.snapshot["stats"])

            app.go_library()
            if not _pump(app, lambda: not app.lib_loading):
                raise RuntimeError("工程库检索超时")
            library_size = _shot(app, out_dir / "library.png")
            print("library:", library_size, "results=", len(app.lib_results),
                  "page_size=", app.lib_page_size)

            target = next((row for row in app.snapshot["recent"]
                           if int(row.get("missing_count") or 0) > 0), app.snapshot["recent"][0])
            app.open_project(target["id"])
            if not _pump(app, lambda: not app.detail_loading and app.detail_project is not None):
                raise RuntimeError("工程详情加载超时")
            detail_size = _shot(app, out_dir / "detail.png")
            detail = app.detail_project
            print("detail:", detail_size, "name=", detail.get("name"),
                  "comps=", len(detail.get("comps") or []),
                  "footages=", len(detail.get("footages") or []))
            print("窗口实际状态:", app.root.state(), "尺寸=", app.root.winfo_width(),
                  app.root.winfo_height(), "无边框=", app.root.overrideredirect())
        finally:
            app.close_window()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
