"""工程库 / 扫描 / 自动分类测试（随迁自 v4，含台账 #3/#4/#5/#7/#14 的回归测试）。"""

from __future__ import annotations

import contextlib
import io
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aetidy.core.classify import auto_categorize, looks_like_plugin, suggest_category
from aetidy.core.library import WRITE_METHODS, Library
from aetidy.core.scanner import index_files, iter_project_files
from tests.fixtures import make_aep, make_sample_folder


class TempCase(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Path(tempfile.mkdtemp(prefix="aetidy-v5-test-"))
        self.samples = make_sample_folder(self.workspace / "samples")

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace, ignore_errors=True)


class TestLibrary(TempCase):
    def setUp(self) -> None:
        super().setUp()
        self.library = Library(str(self.workspace / "lib.db"))
        index_files(self.library, self.samples.values())

    def tearDown(self) -> None:
        self.library.close()
        super().tearDown()

    def test_index_counts(self) -> None:
        stats = self.library.stats()
        self.assertEqual(stats["projects"], 3)
        self.assertGreaterEqual(stats["comps"], 5)

    def test_search_variants(self) -> None:
        self.assertEqual(len(self.library.search("样本工程A")), 1)
        self.assertTrue(self.library.search("片头"))
        self.assertTrue(self.library.search("背景.mp4"))
        self.assertTrue(self.library.search("Curves"))
        self.assertTrue(self.library.search(only_missing=True))
        self.assertFalse(self.library.search("绝对不存在的关键词zzz"))

    def test_tags_note_and_search(self) -> None:
        pid = int(self.library.search("样本工程B")[0]["id"])
        self.library.set_tags(pid, ["客户B"])
        self.library.set_note(pid, "待确认镜头")
        self.assertTrue(self.library.search("客户B"))
        self.assertTrue(self.library.search("待确认镜头"))
        self.assertIn("客户B", self.library.all_tags())

    def test_upsert_updates_not_duplicates(self) -> None:
        result = index_files(self.library, [self.samples["aep"]])
        self.assertEqual(result["updated"], 1)
        self.assertEqual(result["added"], 0)
        self.assertEqual(len(self.library.search("样本工程A")), 1)

    def test_remove_and_prune(self) -> None:
        pid = int(self.library.search("样本工程B")[0]["id"])
        self.library.remove(pid)
        self.assertFalse(self.library.search("样本工程B"))
        Path(self.samples["aepx"]).unlink()
        self.assertEqual(self.library.remove_missing(), 1)

    def test_legacy_backfill_runs_once(self) -> None:
        """台账 #5：回填记 schema 版本，打开即打标，二次打开不再全表跑。"""
        self.assertEqual(self.library._schema_version(), 1)
        with Library(str(self.workspace / "lib.db")) as again:
            self.assertEqual(again._schema_version(), 1)
            self.assertEqual(len(again.search()), 3)

    def test_categories_is_read_only(self) -> None:
        """台账 #4：categories() 是读方法，工程里未登记的分类只带出来、不落库。"""
        pid = int(self.library.search("样本工程A")[0]["id"])
        self.library.conn.execute(
            "UPDATE projects SET category = '遗留分类' WHERE id = ?", (pid,)
        )
        self.library.conn.commit()
        names = [item["name"] for item in self.library.categories()]
        self.assertIn("遗留分类", names)
        rows = self.library.conn.execute(
            "SELECT name FROM categories WHERE name = '遗留分类'"
        ).fetchall()
        self.assertEqual(rows, [])
        self.library.ensure_category("遗留分类")   # 写入口显式落库
        rows = self.library.conn.execute(
            "SELECT name FROM categories WHERE name = '遗留分类'"
        ).fetchall()
        self.assertEqual(len(rows), 1)

    def test_archived_write_is_guarded(self) -> None:
        """台账 #3：归档切换是写方法，必须挂写锁。"""
        self.assertIn("set_group_archived", WRITE_METHODS)
        self.assertTrue(getattr(Library.set_group_archived, "__write_guarded__", False))

    def test_backfill_failure_is_diagnosed(self) -> None:
        """台账 #14：全文索引补建失败要留诊断，不能静默。"""
        if not self.library._fts:
            self.skipTest("本机 SQLite 无 FTS5")
        self.library.conn.execute("DROP TABLE project_search")
        buffer = io.StringIO()
        with contextlib.redirect_stderr(buffer):
            self.library._backfill_search()      # 不准抛
        self.assertIn("[诊断]", buffer.getvalue())


class TestCategories(TempCase):
    def setUp(self) -> None:
        super().setUp()
        self.library = Library(str(self.workspace / "lib.db"))
        index_files(self.library, self.samples.values())

    def tearDown(self) -> None:
        self.library.close()
        super().tearDown()

    def test_default_categories(self) -> None:
        names = [item["name"] for item in self.library.categories()]
        self.assertEqual(names[:4], ["视频", "素材", "插件", "工程文件"])

    def test_category_management(self) -> None:
        self.assertTrue(self.library.add_category("客户A"))
        self.assertFalse(self.library.add_category("客户A"))
        self.assertTrue(self.library.rename_category("客户A", "客户B"))
        self.assertTrue(self.library.move_category("客户B", -1))
        self.assertFalse(self.library.move_category("客户B", -99))
        self.assertGreaterEqual(self.library.delete_category("客户B"), 0)
        self.assertNotIn("客户B", [item["name"] for item in self.library.categories()])

    def test_move_projects_and_filter(self) -> None:
        pid = int(self.library.search("样本工程A")[0]["id"])
        self.assertEqual(self.library.set_category([pid], "插件"), 1)
        self.assertEqual(self.library.category_of(pid), "插件")
        self.assertEqual(len(self.library.search(category="插件")), 1)
        self.assertEqual(len(self.library.search("样本工程A", category="插件")), 1)
        self.assertEqual(len(self.library.search("样本工程A", category="视频")), 0)

    def test_delete_category_moves_projects(self) -> None:
        pid = int(self.library.search("样本工程B")[0]["id"])
        self.library.set_category([pid], "素材")
        self.library.delete_category("素材")
        self.assertEqual(self.library.category_of(pid), "工程文件")
        self.assertEqual(len(self.library.search(category="素材")), 0)

    def test_suggest_rules(self) -> None:
        self.assertEqual(suggest_category([{"kind": "视频"}], []), "视频")
        self.assertEqual(suggest_category([{"kind": "序列"}], []), "视频")
        self.assertEqual(suggest_category([{"kind": "图片"}], []), "素材")
        self.assertEqual(suggest_category([], ["tc Particular（插件）"]), "插件")
        self.assertEqual(suggest_category([], ["Curves"]), "工程文件")
        self.assertTrue(looks_like_plugin("BCC 高斯模糊"))
        self.assertFalse(looks_like_plugin("填充"))

    def test_auto_categorize_covers_all(self) -> None:
        counters = auto_categorize(self.library)
        self.assertEqual(sum(counters.values()), len(self.library.search()))

    def test_auto_categorize_assigns_expected(self) -> None:
        """台账 #7 回归：批量判类结果正确（A=视频，B/C=素材），落库生效。"""
        counters = auto_categorize(self.library)
        self.assertEqual(counters.get("视频"), 1)
        self.assertEqual(counters.get("素材"), 2)
        self.assertEqual(len(self.library.search(category="视频")), 1)
        self.assertEqual(len(self.library.search(category="素材")), 2)

    def test_added_at_default_and_edit(self) -> None:
        row = self.library.search()[0]
        self.assertGreater(row["added_at"], 0)
        stamp = datetime(2025, 6, 1, 8, 15).timestamp()
        self.assertEqual(self.library.set_added_at([int(row["id"])], stamp), 1)
        self.assertAlmostEqual(self.library.get(int(row["id"]))["added_at"], stamp, delta=1)

    def test_settings_kv(self) -> None:
        self.library.set_setting("avatar", "C:/x.png")
        self.assertEqual(self.library.setting("avatar"), "C:/x.png")
        self.assertEqual(self.library.setting("missing-key", "default"), "default")


class TestScanner(TempCase):
    def test_iter_files_respects_filters(self) -> None:
        autosave_dir = self.workspace / "Adobe After Effects 自动保存"
        autosave_dir.mkdir()
        make_aep(autosave_dir / "样本自动保存 1.aep")
        without = list(iter_project_files([self.workspace], recursive=True))
        with_autosave = list(
            iter_project_files([self.workspace], recursive=True, include_autosave=True)
        )
        self.assertEqual(len(with_autosave), len(without) + 1)
        self.assertTrue(all("自动保存" not in str(p) for p in without))

    def test_non_recursive(self) -> None:
        folder = self.workspace / "samples"
        nested = folder / "深层"
        nested.mkdir()
        make_aep(nested / "深层工程.aep")
        top = list(iter_project_files([folder], recursive=False))
        self.assertEqual(len(top), 3)
        deep = list(iter_project_files([folder], recursive=True))
        self.assertEqual(len(deep), 4)


class TestSearchAndMeta(TempCase):
    """FTS5 搜索 + 评分 / 喜欢 / 合集 / 智能视图。"""

    def _library(self) -> Library:
        library = Library(str(self.workspace / "lib.db"))
        index_files(library, list(self.samples.values()))
        return library

    def test_fts_index_is_used_and_matches_like(self) -> None:
        library = self._library()
        self.assertTrue(library._fts, "本机 SQLite 应该支持 FTS5")
        # 工程名 / 素材名 / 插件名 / 缺失 都要能搜到（跟以前的 LIKE 行为一致）
        self.assertTrue(library.search("样本工程A"), "搜工程名失败")
        self.assertTrue(library.search("背景"), "搜素材名失败")
        self.assertTrue(library.search("Particular"), "搜插件名失败")
        self.assertTrue(library.search("缺失"), "搜缺失素材失败")
        self.assertEqual(library.search("绝对不存在的词zzz"), [])
        # 短词（<3 字）走 LIKE 兜底，也要能用
        self.assertTrue(library.search("样本"), "短词搜索失败")
        library.close()

    def test_search_still_works_after_update(self) -> None:
        library = self._library()
        row = library.search("样本工程B")[0]
        index_files(library, [self.samples["aep2"]])          # 重新入库（触发 UPDATE + 触发器）
        self.assertTrue(library.search("样本工程B"), "更新后搜不到了")
        library.set_note(int(row["id"]), "这是待确认镜头")
        self.assertTrue(library.search("待确认镜头"), "改备注后搜不到（触发器没同步）")
        library.close()

    def test_rating_like_and_smart_views(self) -> None:
        library = self._library()
        pid = int(library.search("样本工程A")[0]["id"])
        library.set_rating(pid, 5)
        self.assertEqual(library.get(pid)["rating"], 5)
        library.set_rating(pid, 9)                      # 超范围会被夹到 5
        self.assertEqual(library.get(pid)["rating"], 5)
        self.assertIn(pid, library.smart_view("高分"))
        self.assertTrue(library.toggle_liked(pid))
        self.assertIn(pid, library.smart_view("收藏"))
        self.assertFalse(library.toggle_liked(pid))
        self.assertNotIn(pid, library.smart_view("收藏"))
        self.assertTrue(library.smart_view("最近导入"))
        self.assertTrue(library.smart_view("最近修改"))
        library.close()

    def test_collections_cross_projects(self) -> None:
        library = self._library()
        first = int(library.search("样本工程A")[0]["id"])
        second = int(library.search("样本工程B")[0]["id"])
        cid = library.create_collection("客户A", "片头合集")
        self.assertEqual(library.create_collection("客户A"), cid, "同名合集应复用")
        self.assertEqual(library.add_to_collection(cid, [first, second]), 2)
        self.assertEqual(library.add_to_collection(cid, [first]), 1)   # 重复加不报错
        self.assertEqual(sorted(library.projects_in_collection(cid)), sorted([first, second]))
        self.assertIn("客户A", library.collections_of(first))
        rows = [one for one in library.collections() if one["name"] == "客户A"]
        self.assertEqual(rows[0]["total"], 2)
        self.assertEqual(library.remove_from_collection(cid, [second]), 1)
        self.assertEqual(library.projects_in_collection(cid), [first])
        library.delete_collection(cid)
        self.assertEqual(library.collections(), [])
        library.close()

    def test_missing_view_and_footage_types(self) -> None:
        library = self._library()
        missing = library.search("", only_missing=True)
        self.assertTrue(missing, "示例工程里有缺素材的，应该能筛出来")
        self.assertIn(int(missing[0]["id"]), library.smart_view("缺素材"))
        library.close()


class TestOldLibraryCompatibility(TempCase):
    """老版本数据库必须还能打开（只加不改的迁移纪律）。"""

    def _make_old_db(self) -> Path:
        """造一个「老版本」库：projects 表没有 rating / liked / search_extra 这些列。"""
        import sqlite3

        path = self.workspace / "old.db"
        conn = sqlite3.connect(str(path))
        conn.executescript(
            """
            CREATE TABLE projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL DEFAULT '',
                ext TEXT NOT NULL DEFAULT '',
                container TEXT NOT NULL DEFAULT '',
                size INTEGER NOT NULL DEFAULT 0,
                mtime REAL NOT NULL DEFAULT 0,
                ctime REAL NOT NULL DEFAULT 0,
                ae_version TEXT NOT NULL DEFAULT '',
                created TEXT NOT NULL DEFAULT '',
                modified TEXT NOT NULL DEFAULT '',
                item_count INTEGER NOT NULL DEFAULT 0,
                folder_count INTEGER NOT NULL DEFAULT 0,
                solid_count INTEGER NOT NULL DEFAULT 0,
                layer_count INTEGER NOT NULL DEFAULT 0,
                missing_count INTEGER NOT NULL DEFAULT 0,
                effects TEXT NOT NULL DEFAULT '[]',
                tags TEXT NOT NULL DEFAULT '[]',
                note TEXT NOT NULL DEFAULT '',
                warnings TEXT NOT NULL DEFAULT '[]',
                scanned_at REAL NOT NULL DEFAULT 0,
                source TEXT NOT NULL DEFAULT 'scan',
                category TEXT NOT NULL DEFAULT '工程文件',
                added_at REAL NOT NULL DEFAULT 0
            );
            INSERT INTO projects (path, name, tags, note, added_at, category)
            VALUES ('D:/老库/老工程.aep', '老工程', '["老标签"]', '老备注', 1700000000, '视频');
            """
        )
        conn.commit()
        conn.close()
        return path

    def test_old_library_opens_and_searches(self) -> None:
        path = self._make_old_db()
        library = Library(str(path))          # 关键：老库要能打开、不崩
        self.assertTrue(library.search("老工程"), "老库里的工程搜不到")
        self.assertTrue(library.search("老标签"), "老库的标签搜不到")
        self.assertTrue(library.search("老备注"), "老库的备注搜不到")
        row = library.search("老工程")[0]
        self.assertEqual(int(row["rating"]), 0, "老库没有 rating 列，要降级成 0")
        self.assertEqual(int(row["liked"]), 0)
        library.set_rating(int(row["id"]), 4)     # 迁移后要能写新字段
        self.assertEqual(library.get(int(row["id"]))["rating"], 4)
        self.assertIn(int(row["id"]), library.smart_view("高分"))
        library.close()

    def test_migration_only_adds_columns(self) -> None:
        """迁移只加列，不删不改。"""
        from aetidy.core.library import PROJECT_COLUMNS

        path = self._make_old_db()
        library = Library(str(path))
        columns = {row["name"] for row in library.conn.execute("PRAGMA table_info(projects)")}
        for name, _definition in PROJECT_COLUMNS:
            self.assertIn(name, columns, f"迁移后仍缺列 {name}")
        self.assertIn("note", columns, "老列不能被删掉")
        library.close()


class TestLibraryThreadSafety(TempCase):
    """后台线程（扫描 / 打包）也要能用工程库：主线程建的库不能在别的线程直接查。"""

    @staticmethod
    def _run_in_thread(func) -> list:
        """在新线程里跑 func，返回它抛出的异常列表。"""
        errors: list = []

        def target() -> None:
            try:
                func()
            except Exception as exc:  # noqa: BLE001 - 测试就是要抓异常
                errors.append(exc)

        worker = threading.Thread(target=target, daemon=True)
        worker.start()
        worker.join(timeout=30)
        return errors

    def test_read_from_worker_thread(self) -> None:
        library = Library(str(self.workspace / "lib.db"))
        index_files(library, [self.samples["aep"]])
        seen: list = []

        errors = self._run_in_thread(lambda: seen.append(len(library.search(""))))
        self.assertFalse(errors, f"后台线程读工程库失败：{errors}")
        self.assertEqual(seen, [1])
        library.close()

    def test_index_files_from_worker_thread(self) -> None:
        """界面里「添加工程 / 扫描文件夹」就是这么干的，以前会报 sqlite 线程错。"""
        library = Library(str(self.workspace / "lib.db"))
        project_files = [self.samples[key] for key in ("aep", "aep2", "aepx")]

        errors = self._run_in_thread(lambda: index_files(library, project_files))
        self.assertFalse(errors, f"后台线程扫描入库失败：{errors}")
        self.assertEqual(len(library.search("")), len(project_files))
        library.close()

    def test_settings_write_from_worker_thread(self) -> None:
        library = Library(str(self.workspace / "lib.db"))

        def work() -> None:
            library.set_setting("host", "After Effects")
            library.add_category("客户A")

        errors = self._run_in_thread(work)
        self.assertFalse(errors, f"后台线程写设置失败：{errors}")
        self.assertEqual(library.setting("host"), "After Effects")
        self.assertIn("客户A", [str(row["name"]) for row in library.categories()])
        library.close()


class TestSingleWriter(TempCase):
    """单一写者：多个后台线程一起写库时排队，不再撞 "database is locked"。"""

    def test_write_methods_are_guarded(self) -> None:
        self.assertGreaterEqual(len(WRITE_METHODS), 20)
        for name in WRITE_METHODS:
            method = getattr(Library, name)
            self.assertTrue(
                getattr(method, "__write_guarded__", False), f"{name} 没挂写锁"
            )

    def test_write_lock_is_reentrant(self) -> None:
        library = Library(str(self.workspace / "lib.db"))
        with library.write() as conn:
            with library.write() as inner:      # 同一线程再进一次不能死锁
                self.assertIs(conn, inner)
        library.close()

    def test_many_threads_write_together(self) -> None:
        """4 条线程同时 upsert + 加分类 + 写设置，全部成功且数据对得上。"""
        library = Library(str(self.workspace / "lib.db"))
        samples = [self.samples[key] for key in ("aep", "aep2", "aepx")]
        errors: list = []
        barrier = threading.Barrier(4, timeout=30)

        def work(index: int) -> None:
            try:
                barrier.wait()
                for round_index in range(6):
                    path = samples[(index + round_index) % len(samples)]
                    index_files(library, [path])
                    library.add_category(f"并发分类{index}")
                    library.set_setting(f"t{index}", str(round_index))
            except Exception as exc:  # noqa: BLE001 - 测试就是要抓异常
                errors.append(exc)

        threads = [threading.Thread(target=work, args=(i,), daemon=True) for i in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
        self.assertFalse(errors, f"并发写库失败：{errors}")
        self.assertEqual(len(library.search("")), len(samples))
        names = [str(row["name"]) for row in library.categories()]
        for index in range(4):
            self.assertIn(f"并发分类{index}", names)
            self.assertEqual(library.setting(f"t{index}"), "5")
        library.close()


if __name__ == "__main__":
    unittest.main()
