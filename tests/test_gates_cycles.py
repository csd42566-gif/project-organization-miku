"""门禁查环器自身的测试：造一棵带环/不带环的小代码树，验证抓得住。"""

import importlib.util
import tempfile
import unittest
from pathlib import Path

_V5_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("gates", _V5_ROOT / "tools" / "gates.py")
gates = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(gates)


class CycleDetectorTest(unittest.TestCase):
    def setUp(self) -> None:
        self._old_root = gates.ROOT

    def tearDown(self) -> None:
        gates.ROOT = self._old_root

    def _build(self, root: Path, files: dict[str, str]) -> None:
        for rel, text in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")

    def test_detects_cycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gates.ROOT = root
            self._build(
                root,
                {
                    "aetidy/__init__.py": "",
                    "aetidy/a.py": "from aetidy.b import x\n",
                    "aetidy/b.py": "from aetidy.a import y\n",
                    "aetidy/c.py": "",
                },
            )
            cycles = gates.check_cycles()
            self.assertTrue(any("aetidy.a" in c and "aetidy.b" in c for c in cycles))

    def test_clean_tree_has_no_cycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gates.ROOT = root
            self._build(
                root,
                {
                    "aetidy/__init__.py": "",
                    "aetidy/a.py": "from aetidy.b import x\n",
                    "aetidy/b.py": "import aetidy.c\n",
                    "aetidy/c.py": "",
                },
            )
            self.assertEqual(gates.check_cycles(), [])


if __name__ == "__main__":
    unittest.main()
