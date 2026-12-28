"""fsutil 的契约测试（v5 新增；M1 迁移调用点时以此对齐 v4 行为）。"""

import tempfile
import unittest
from pathlib import Path

from aetidy.core.fsutil import atomic_write, human_size


class HumanSizeTest(unittest.TestCase):
    def test_bytes_have_no_decimals(self) -> None:
        self.assertEqual(human_size(0), "0 B")
        self.assertEqual(human_size(512), "512 B")
        self.assertEqual(human_size(1023), "1023 B")

    def test_higher_units_one_decimal(self) -> None:
        self.assertEqual(human_size(1024), "1.0 KB")
        self.assertEqual(human_size(1536), "1.5 KB")
        self.assertEqual(human_size(1024**3), "1.0 GB")


class AtomicWriteTest(unittest.TestCase):
    def test_write_read_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.txt"
            atomic_write(path, "第一版")
            self.assertEqual(path.read_text(encoding="utf-8"), "第一版")
            atomic_write(path, "第二版")
            self.assertEqual(path.read_text(encoding="utf-8"), "第二版")

    def test_creates_missing_directories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deep" / "nest" / "a.json"
            atomic_write(path, "{}")
            self.assertTrue(path.exists())

    def test_leaves_no_tmp_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.txt"
            atomic_write(path, "ok")
            leftovers = [p for p in Path(tmp).iterdir() if p.name != "a.txt"]
            self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
