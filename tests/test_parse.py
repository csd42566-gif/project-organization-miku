"""解析链测试（随迁自 v4：TestRifx / TestAepReader / TestAepxReader / TestMedia /
TestEffectDescriptions）。测试样本由 tests/fixtures.py 生成。"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aetidy.core.media import classify, resolve_media_path
from aetidy.core.parse.aep import read_aep
from aetidy.core.parse.aepx import read_aepx
from aetidy.core.parse.effects import describe_effect
from aetidy.core.parse.reader import UnsupportedProject, read_project
from aetidy.core.parse.rifx import read_header, walk
from tests.fixtures import make_sample_folder


class TempCase(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Path(tempfile.mkdtemp(prefix="aetidy-v5-test-"))
        self.samples = make_sample_folder(self.workspace / "samples")

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace, ignore_errors=True)


class TestRifx(TempCase):
    def test_header_and_walk(self) -> None:
        data = Path(self.samples["aep"]).read_bytes()
        is_rifx, subtype = read_header(data)
        self.assertTrue(is_rifx)
        self.assertEqual(subtype, "Egg!")
        chunks = walk(data)
        self.assertTrue(chunks)
        self.assertTrue(any(c.tag == "head" for c in chunks))
        self.assertTrue(any(c.tag == "LIST" and c.subtype == "Item" for c in chunks))

    def test_rejects_garbage(self) -> None:
        junk = self.workspace / "junk.aep"
        junk.write_bytes(b"random bytes")
        with self.assertRaises(UnsupportedProject):
            read_project(junk)


class TestAepReader(TempCase):
    def test_reads_comps_layers_media(self) -> None:
        info = read_aep(self.samples["aep"])
        names = [c.name for c in info.comps]
        self.assertIn("主合成", names)
        main = next(c for c in info.comps if c.name == "主合成")
        self.assertEqual(main.layer_count, 4)
        self.assertEqual(len(info.footages), 3)
        self.assertEqual(info.missing_count, 1)
        self.assertTrue(any("Curves" == e for e in info.effects))
        self.assertTrue(info.ae_version)

    def test_keeps_original_full_path(self) -> None:
        info = read_aep(self.samples["aep"])
        paths = {f.source_path for f in info.footages}
        self.assertIn(str(self.samples["video"]), paths)
        self.assertIn(str(self.samples["image"]), paths)
        resolved = next(f for f in info.footages if f.source_path == self.samples["video"])
        self.assertTrue(resolved.exists)
        self.assertEqual(resolved.kind, "视频")

    def test_missing_media_detection(self) -> None:
        info = read_aep(self.samples["aep"])
        missing = [f for f in info.footages if not f.exists]
        present = [f for f in info.footages if f.exists]
        self.assertEqual(len(missing), 1)
        self.assertEqual(len(present), 2)
        self.assertTrue(missing[0].name.endswith(".mov"))


class TestAepxReader(TempCase):
    def test_reads_xml_project(self) -> None:
        info = read_aepx(self.samples["aepx"])
        self.assertEqual(info.comps[0].width, 1920)
        self.assertEqual(info.comps[0].height, 1080)
        self.assertEqual(info.comps[0].layer_count, 6)
        self.assertEqual(info.comps[0].frame_rate, 25.0)
        self.assertTrue(info.footages)
        self.assertGreaterEqual(info.folder_count, 1)


class TestMedia(TempCase):
    def test_classify(self) -> None:
        self.assertEqual(classify("a.mp4"), "视频")
        self.assertEqual(classify("a.WAV"), "音频")
        self.assertEqual(classify("a.PsD"), "图片")
        self.assertEqual(classify("a.aep"), "工程/预设")
        self.assertEqual(classify("a.unknown"), "其他")

    def test_resolve_by_basename(self) -> None:
        found = resolve_media_path(r"Z:\不存在\背景.mp4", str(self.workspace / "samples"))
        self.assertTrue(found.endswith("背景.mp4"))
        self.assertEqual(resolve_media_path("完全没有.xyz", str(self.workspace / "samples")), "")


class TestEffectDescriptions(unittest.TestCase):
    """插件/效果的中文说明（鼠标悬停时显示的内容）。"""

    def test_known_plugins(self) -> None:
        particular = describe_effect("tc Particular (插件)")
        self.assertIn("粒子", particular["category"])
        self.assertTrue(particular["desc"].strip())
        flares = describe_effect("Optical Flares")
        self.assertTrue(flares["desc"])
        bcc = describe_effect("BCC 高斯模糊")
        self.assertTrue(bcc["desc"])

    def test_known_builtin_effects(self) -> None:
        fractal = describe_effect("分形杂色")
        self.assertIn("噪声", fractal["desc"])
        curves = describe_effect("曲线")
        self.assertTrue(curves["desc"])
        self.assertEqual(curves["source"], "AE 自带 / 常用效果")

    def test_unknown_effect_still_has_hint(self) -> None:
        unknown = describe_effect("某个没收录的效果 (插件)")
        self.assertTrue(unknown["desc"])
        self.assertEqual(unknown["source"], "第三方插件")


if __name__ == "__main__":
    unittest.main()
