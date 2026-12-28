"""主窗口集成测试：真实 Tk 事件循环与临时演示库，不接触默认 data/。"""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

import tkinter as tk

from aetidy import APP_NAME, __version__
from aetidy.cli import main as cli_main
from aetidy.services.dashboard import DashboardService
from aetidy.ui.app import App
from aetidy.ui import theme as T
from tests import fixtures


class AppIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="aetidy-ui-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root_dir = Path(self._tmp.name)
        self.samples = self.root_dir / "projects"
        fixtures.make_sample_folder(self.samples)
        self.db_path = self.root_dir / "library.db"
        with DashboardService(db_path=str(self.db_path)) as service:
            service.import_paths([str(self.samples)])
        try:
            self.app = App(db_path=str(self.db_path))
        except tk.TclError as exc:
            self.skipTest(f"当前环境没有可用显示服务：{exc}")
        self.addCleanup(self._close_app)
        self.app.root.withdraw()
        self._wait(lambda: self.app.snapshot.get("ready") and not self.app.refreshing)

    def _close_app(self) -> None:
        if not self.app._closed:
            self.app.close_window()

    def _wait(self, predicate, timeout=6.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.root.update()
            if not self.app.tasks.pending and predicate():
                self.app.root.update_idletasks()
                return True
            time.sleep(0.01)
        self.fail(f"等待界面状态超时：page={self.app.page} ready={self.app.snapshot.get('ready')}")

    def test_home_has_real_data_and_all_controls(self) -> None:
        self.assertEqual(self.app.page, "home")
        self.assertEqual(self.app.snapshot["stats"]["projects"], 3)
        canvas = self.app.canvas
        for tag in ("nav_home", "nav_library", "home_hero_add", "home_hero_library",
                    "home_search", "home_refresh", "top_info", "win_min", "win_max",
                    "win_close", "home_overview_tile_0", "home_comp_0"):
            self.assertTrue(canvas.find_withtag(tag), f"首页缺少可交互元素 {tag}")
        self.assertEqual(self.app.entry_value("home"), "")
        self.assertEqual(self.app.entries["home"].get(), "搜索工程名称或合成…")

    def test_search_empty_state_missing_filter_detail_and_back(self) -> None:
        self.app.submit_home_search("样本工程A")
        self._wait(lambda: not self.app.lib_loading)
        self.assertEqual(self.app.page, "library")
        self.assertEqual(len(self.app.lib_results), 1)
        self.assertTrue(self.app.canvas.find_withtag("library_row_0"))

        self.app.submit_library_search("绝对不存在的关键词xyz")
        self._wait(lambda: not self.app.lib_loading and not self.app.lib_results)
        self.assertTrue(self.app.canvas.find_withtag("library_clear_search"))

        self.app.clear_library_filter()
        self._wait(lambda: not self.app.lib_loading and len(self.app.lib_results) == 3)
        self.app.show_missing()
        self._wait(lambda: not self.app.lib_loading and len(self.app.lib_results) > 0)
        self.assertTrue(all(row["missing_count"] > 0 for row in self.app.lib_results))

        target = self.app.lib_results[0]
        self.app.open_project(target["id"])
        self._wait(lambda: not self.app.detail_loading and self.app.detail_project is not None)
        self.assertEqual(self.app.page, "detail")
        self.assertEqual(self.app.detail_project["id"], target["id"])
        self.assertTrue(self.app.canvas.find_withtag("detail_back"))
        self.app.go_library()
        self._wait(lambda: not self.app.lib_loading and self.app.page == "library")
        self.app.go_home()
        self.assertEqual(self.app.page, "home")
        self.assertTrue(self.app.canvas.find_withtag("home_search"))

    def test_recent_projects_stay_inside_card_at_default_and_minimum_height(self) -> None:
        app, canvas = self.app, self.app.canvas
        original = (app.width, app.height)
        try:
            for width, height, rows in ((original[0], original[1], 3),
                                        (T.MIN_WINDOW_W, T.MIN_WINDOW_H, 2)):
                app.width, app.height = width, height
                app.render()
                usable = (height - T.MAIN_TOP - T.BOTTOM_MARGIN
                          - (len(T.ROW_WEIGHTS) - 1) * T.GAP)
                row_top = (T.MAIN_TOP + usable * T.ROW_WEIGHTS[0] / sum(T.ROW_WEIGHTS)
                           + T.GAP)
                card_bottom = row_top + usable * T.ROW_WEIGHTS[1] / sum(T.ROW_WEIGHTS)
                for index in range(rows):
                    bbox = canvas.bbox(f"home_recent_{index}")
                    self.assertIsNotNone(bbox, f"最近工程第 {index + 1} 行没有绘制")
                    self.assertLessEqual(bbox[3], card_bottom - T.SPACE_4 + 1)
                if rows < 3:
                    self.assertFalse(canvas.find_withtag(f"home_recent_{rows}"))
        finally:
            app.width, app.height = original
            app.render()

    def test_import_updates_snapshot_and_reports_success(self) -> None:
        new_file = fixtures.make_aep(
            self.root_dir / "inbox" / "导入测试.aep", project_name="导入测试",
            comps=[("导入后主合成", 4)], media=[],
        )
        self.app.import_paths([new_file])
        self._wait(lambda: (not self.app._importing and not self.app.refreshing
                            and self.app.snapshot["stats"]["projects"] == 4))
        self.assertIsNotNone(self.app._toast)
        self.assertEqual(self.app._toast["kind"], "success")
        self.assertIn("导入完成", self.app._toast["text"])
        self.assertIn("新增 1", self.app._toast["text"])

    def test_window_maximize_and_minimize_restore(self) -> None:
        app = self.app
        app.root.deiconify()
        app.root.update()
        app.toggle_maximize()
        app.root.update()
        self.assertTrue(app.maximized)
        self.assertEqual(app.width, app.root.winfo_screenwidth())
        self.assertEqual(app.height, app.root.winfo_screenheight())
        self.assertTrue(app.canvas.find_withtag("win_max"))

        app.toggle_maximize()
        app.root.update()
        self.assertFalse(app.maximized)
        self.assertEqual((app.width, app.height), (app._initial_width, app._initial_height))

        app.minimize_window()
        deadline = time.monotonic() + 3.0
        while app.root.state() != "iconic" and time.monotonic() < deadline:
            app.root.update()
            time.sleep(0.01)
        self.assertTrue(app._minimized)
        app.root.deiconify()
        self._wait(lambda: not app._minimized and app.root.overrideredirect())
        self.assertEqual(app.root.state(), "normal")
        self.assertEqual((app.width, app.height), (app._initial_width, app._initial_height))


class CliTest(unittest.TestCase):
    def test_version_flag_keeps_cli_output(self) -> None:
        from contextlib import redirect_stdout
        from io import StringIO

        buffer = StringIO()
        with redirect_stdout(buffer):
            code = cli_main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(buffer.getvalue().strip(), f"{APP_NAME} v{__version__}")


if __name__ == "__main__":
    unittest.main()
