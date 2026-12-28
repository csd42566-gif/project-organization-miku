"""DashboardService 的真实库集成测试，全部在临时数据库上运行。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from aetidy.services.dashboard import DashboardService, blank_snapshot
from tests import fixtures


class DashboardServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="aetidy-dashboard-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.samples = self.root / "projects"
        fixtures.make_sample_folder(self.samples)
        self.db_path = self.root / "library.db"
        self.service = DashboardService(db_path=str(self.db_path))
        self.addCleanup(self.service.close)

    def test_blank_snapshot_is_zeroed_and_independent(self) -> None:
        first, second = blank_snapshot(), blank_snapshot(loading=False)
        self.assertEqual(first["stats"]["projects"], 0)
        self.assertEqual(first["coverage"], 0.0)
        self.assertEqual(first["last_scan"], "正在读取…")
        self.assertEqual(second["last_scan"], "尚未整理")
        first["stats"]["projects"] = 99
        self.assertEqual(second["stats"]["projects"], 0)

    def test_import_then_snapshot_search_filter_and_detail(self) -> None:
        result = self.service.import_paths([str(self.samples)])
        self.assertEqual(result["added"], 3)
        self.assertEqual(result["failed"], [])

        snap = self.service.snapshot()
        self.assertTrue(snap["ready"])
        self.assertEqual(snap["stats"]["projects"], 3)
        self.assertGreater(snap["stats"]["comps"], 0)
        self.assertGreater(snap["stats"]["layers"], 0)
        self.assertEqual(snap["missing"], snap["stats"]["missing"])
        self.assertGreater(snap["missing"], 0)
        self.assertEqual(snap["healthy_footages"] + snap["missing"], snap["total_footages"])
        self.assertGreater(len(snap["recent"]), 0)

        rows = self.service.search_projects("样本")
        self.assertEqual(len(rows), 3)
        with_missing = self.service.search_projects(only_missing=True)
        self.assertGreater(len(with_missing), 0)
        self.assertTrue(all(row["missing_count"] > 0 for row in with_missing))
        self.assertEqual(self.service.search_projects("不存在的关键词xyz"), [])

        detail = self.service.project_detail(rows[0]["id"])
        self.assertIsNotNone(detail)
        self.assertEqual(detail["id"], rows[0]["id"])
        self.assertGreater(len(detail["comps"]), 0)
        self.assertGreater(len(detail["footages"]), 0)
        self.assertIsNone(self.service.project_detail(99999999))


if __name__ == "__main__":
    unittest.main()
