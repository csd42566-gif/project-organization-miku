"""方案 C 的 Web 回归测试：真实预览、索引移出与限时恢复、外部动作。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from aetidy.services.dashboard import DashboardService
from aetidy.web.backend import (
    ImportConflict,
    LaunchError,
    PreviewUnavailable,
    PreviewUnsupported,
    UndoExpired,
    WebBackend,
)
from aetidy.web.httpd import LocalAppServer
from tests import fixtures


def _first_project(root: Path) -> Path:
    return next(root.rglob("*.aep"))


class DetailBackendTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="aetidy-c-backend-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.samples = self.root / "projects"
        fixtures.make_sample_folder(self.samples)
        self.file = _first_project(self.samples)
        self.service = DashboardService(db_path=str(self.root / "web.db"))
        self.calls: list[tuple[str, str]] = []
        self.launcher_error: OSError | None = None

        def launcher(path: str, action: str) -> None:
            if self.launcher_error is not None:
                raise self.launcher_error
            self.calls.append((path, action))

        self.backend = WebBackend(service=self.service, picker=lambda mode: [str(self.file)], launcher=launcher)
        self.addCleanup(self.backend.close)
        status = self.backend.wait_import(self.backend.start_import([str(self.file)])["id"], timeout=8)
        self.assertEqual(status["state"], "done")
        self.project = self.service.library.search()[0]
        self.project_id = int(self.project["id"])

    def _detail(self, project_id: int | None = None) -> dict:
        detail = self.service.project_detail(self.project_id if project_id is None else project_id)
        self.assertIsNotNone(detail)
        return detail

    def _footage_index(self, suffix: str, *, exists: bool | None = None) -> int:
        for index, footage in enumerate(self._detail()["footages"]):
            if str(footage["name"]).lower().endswith(suffix) and (exists is None or bool(footage["exists_flag"]) == exists):
                return index
        self.fail(f"样本工程里没有找到后缀为 {suffix} 的素材")

    def test_remove_restore_roundtrip_preserves_snapshot_search_and_sources(self) -> None:
        before = self._detail()
        self.assertGreater(len(before["comps"]), 0)
        self.assertGreater(len(before["footages"]), 0)
        job = self.backend.remove_project(self.project_id)
        self.assertEqual(job["state"], "removed")
        self.assertTrue(job["undo_available"])
        self.assertGreater(job["undo_seconds"], 0)
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 0)
        self.assertEqual(self.service.search_projects(before["name"]), [])
        self.assertIsNone(self.backend.project_detail(self.project_id))
        self.assertTrue(self.file.exists())

        restored = self.backend.undo_remove(job["id"])
        self.assertEqual(restored["state"], "restored")
        self.assertEqual(restored["restored_id"], self.project_id)
        self.assertFalse(restored["undo_available"])
        after = self._detail()
        self.assertEqual((after["name"], len(after["comps"]), len(after["footages"])),
                         (before["name"], len(before["comps"]), len(before["footages"])))
        self.assertEqual([f["name"] for f in after["footages"]], [f["name"] for f in before["footages"]])
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 1)
        self.assertTrue(any(int(row["id"]) == self.project_id for row in self.service.search_projects(before["name"])))
        again = self.backend.undo_remove(job["id"])
        self.assertEqual(again["state"], "restored")
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 1)
        self.assertTrue(self.file.exists())

    def test_remove_unknown_and_expired_window(self) -> None:
        with self.assertRaises(KeyError):
            self.backend.remove_project(999999)
        job = self.backend.remove_project(self.project_id)
        self.backend._removals[job["id"]].removed_at -= 11
        self.assertEqual(self.backend.removal_status(job["id"]), {**job, "state": "expired", "undo_available": False, "undo_seconds": 0})
        with self.assertRaises(UndoExpired):
            self.backend.undo_remove(job["id"])
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 0)
        self.assertTrue(self.file.exists())
        with self.assertRaises(KeyError):
            self.backend.removal_status("missing")

    def test_restore_conflict_keeps_imported_copy_and_allows_only_explicit_resolution(self) -> None:
        job = self.backend.remove_project(self.project_id)
        status = self.backend.wait_import(self.backend.start_import([str(self.file)])["id"], timeout=8)
        self.assertEqual(status["state"], "done")
        new_id = int(self.service.library.search()[0]["id"])
        with self.assertRaises(ImportConflict):
            self.backend.undo_remove(job["id"])
        self.assertEqual(self.backend.removal_status(job["id"])["state"], "removed")
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 1)
        self.assertEqual(self._detail(new_id)["name"], self.project["name"])
        self.assertTrue(self.file.exists())

    def test_resolve_media_uses_only_recorded_footages(self) -> None:
        image_index = self._footage_index(".png", exists=True)
        video_index = self._footage_index(".mp4", exists=True)
        missing_index = self._footage_index(".mov", exists=False)
        image = self.backend.resolve_media(self.project_id, image_index)
        self.assertEqual((image["kind"], image["mime"]), ("image", "image/png"))
        self.assertEqual(image["size"], image["path"].stat().st_size)
        self.assertEqual(image["path"].read_bytes(), (self.samples / "素材" / "logo.png").read_bytes())
        video = self.backend.resolve_media(self.project_id, video_index)
        self.assertEqual((video["kind"], video["mime"]), ("video", "video/mp4"))
        with self.assertRaises(PreviewUnavailable):
            self.backend.resolve_media(self.project_id, missing_index)
        for bad_index in (-1, 999):
            with self.assertRaises(IndexError):
                self.backend.resolve_media(self.project_id, bad_index)
        with self.assertRaises(KeyError):
            self.backend.resolve_media(999999, 0)
        note = self.root / "note.txt"
        note.write_text("not media", encoding="utf-8")
        fake_detail = {"project": {"id": 1}, "footages": [{
            "name": note.name, "source_path": str(note), "resolved_path": str(note), "exists_flag": 1,
        }]}
        with mock.patch.object(self.service, "project_detail", return_value=fake_detail):
            with self.assertRaises(PreviewUnsupported):
                self.backend.resolve_media(1, 0)

    def test_open_and_reveal_use_injected_system_launcher(self) -> None:
        image_index = self._footage_index(".png", exists=True)
        missing_index = self._footage_index(".mov", exists=False)
        result = self.backend.open_target(self.project_id, "ae")
        self.assertEqual((result["ok"], result["action"]), (True, "ae"))
        self.assertEqual(self.calls[-1], (str(self.project["path"]), "ae"))
        result = self.backend.open_target(self.project_id, "reveal")
        self.assertEqual((result["ok"], self.calls[-1]), (True, (str(self.project["path"]), "reveal")))
        result = self.backend.open_target(self.project_id, "reveal", image_index)
        self.assertEqual(result["name"], "logo.png")
        self.assertTrue(self.calls[-1][0].endswith("logo.png"))
        self.assertEqual(self.calls[-1][1], "reveal")
        with self.assertRaises(LaunchError):
            self.backend.open_target(self.project_id, "reveal", missing_index)
        with self.assertRaises(ValueError):
            self.backend.open_target(self.project_id, "ae", image_index)
        with self.assertRaises(ValueError):
            self.backend.open_target(self.project_id, "delete")
        with self.assertRaises(IndexError):
            self.backend.open_target(self.project_id, "reveal", 999)
        self.file.unlink()
        with self.assertRaises(LaunchError):
            self.backend.open_target(self.project_id, "ae")

    def test_external_launcher_errors_are_reported(self) -> None:
        self.launcher_error = OSError("no association")
        with self.assertRaisesRegex(LaunchError, "没有找到能打开"):
            self.backend.open_target(self.project_id, "ae")
        with self.assertRaisesRegex(LaunchError, "无法打开资源管理器"):
            self.backend.open_target(self.project_id, "reveal")


class DetailHttpTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="aetidy-c-http-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        samples = self.root / "projects"
        fixtures.make_sample_folder(samples)
        self.file = _first_project(samples)
        self.service = DashboardService(db_path=str(self.root / "web.db"))
        self.calls: list[tuple[str, str]] = []
        self.backend = WebBackend(
            service=self.service,
            picker=lambda mode: [str(self.file)],
            launcher=lambda path, action: self.calls.append((path, action)),
        )
        self.server = LocalAppServer(self.backend).start()
        self.addCleanup(self.backend.close)
        self.addCleanup(self.server.stop)
        self.origin = f"http://127.0.0.1:{self.server.port}"
        job = self.backend.wait_import(self.backend.start_import([str(self.file)])["id"], timeout=8)
        self.assertEqual(job["state"], "done")
        self.project = self.service.library.search()[0]
        self.project_id = int(self.project["id"])

    def _call(self, path: str, *, method: str = "GET", body: object = None,
              token: str | bool = True, origin: str | None = None,
              content_type: str | None = "application/json", headers: dict[str, str] | None = None):
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode("utf-8"))
        request = Request(self.server.url.rstrip("/") + path, data=data, method=method)
        if token is True:
            request.add_header("X-AeMiku-Token", self.server.token)
        elif isinstance(token, str):
            request.add_header("X-AeMiku-Token", token)
        if origin is not None:
            request.add_header("Origin", origin)
        if content_type and data is not None:
            request.add_header("Content-Type", content_type)
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, dict(response.headers), response.read()
        except HTTPError as error:
            return error.code, dict(error.headers), error.read()

    def _json(self, path: str, **kwargs):
        status, headers, raw = self._call(path, **kwargs)
        return status, json.loads(raw.decode("utf-8"))

    def _post(self, path: str, body: object):
        return self._json(path, method="POST", body=body, origin=self.origin)

    def _detail(self) -> dict:
        detail = self.service.project_detail(self.project_id)
        self.assertIsNotNone(detail)
        return detail

    def _footage_index(self, suffix: str, *, exists: bool) -> int:
        return next(index for index, footage in enumerate(self._detail()["footages"])
                    if str(footage["name"]).lower().endswith(suffix) and bool(footage["exists_flag"]) == exists)

    def test_static_assets_include_detail_experience(self) -> None:
        status, headers, raw = self._call("/", token=False)
        self.assertEqual(status, 200)
        self.assertIn(b'/static/detail.css', raw)
        self.assertIn(b'/static/app.js', raw)
        self.assertIn("media-src 'self'", headers["Content-Security-Policy"])
        for asset in ("detail.css", "detail-actions.js", "icons.js", "app.js"):
            with self.subTest(asset=asset):
                status, _, body = self._call(f"/static/{asset}", token=False)
                self.assertEqual(status, 200)
                self.assertGreater(len(body), 100)
        self.assertEqual(self._call("/static/preview.js", token=False)[0], 404)
        for script in ("app.js", "detail-actions.js"):
            text = (Path(__file__).resolve().parents[1] / "aetidy" / "web" / "static" / script).read_text(encoding="utf-8")
            self.assertIn("DetailExperience" if script == "detail-actions.js" else "./detail-actions.js", text)

    def test_http_remove_restore_roundtrip_and_validation(self) -> None:
        for body in ({"id": "abc"}, {"id": True}, {}):
            self.assertEqual(self._post("/api/project/remove", body)[0], 400)
        self.assertEqual(self._post("/api/project/remove", {"id": 999999})[0], 404)
        status, job = self._post("/api/project/remove", {"id": self.project_id})
        self.assertEqual((status, job["state"], job["undo_available"]), (200, "removed", True))
        self.assertEqual(self._json("/api/snapshot")[1]["stats"]["projects"], 0)
        self.assertEqual(self._json(f"/api/project?id={self.project_id}")[0], 404)
        self.assertEqual(self._post("/api/project/restore", {"id": ""})[0], 400)
        self.assertEqual(self._post("/api/project/restore", {"id": "missing"})[0], 404)
        status, restored = self._post("/api/project/restore", {"id": job["id"]})
        self.assertEqual((status, restored["state"], restored["restored_id"]), (200, "restored", self.project_id))
        self.assertEqual(self._json(f"/api/project?id={self.project_id}")[0], 200)
        self.assertEqual(self._json("/api/snapshot")[1]["stats"]["projects"], 1)
        self.assertEqual(self._post("/api/project/restore", {"id": job["id"]})[0], 200)
        self.assertEqual(self._json("/api/snapshot")[1]["stats"]["projects"], 1)
        self.assertTrue(self.file.exists())

    def test_http_expired_remove_restore_returns_conflict(self) -> None:
        status, job = self._post("/api/project/remove", {"id": self.project_id})
        self.assertEqual(status, 200)
        self.backend._removals[job["id"]].removed_at -= 11
        status, error = self._post("/api/project/restore", {"id": job["id"]})
        self.assertEqual(status, 409)
        self.assertIn("10 秒", error["error"])
        self.assertEqual(self._json("/api/snapshot")[1]["stats"]["projects"], 0)

    def test_http_open_and_reveal_invoke_launcher(self) -> None:
        status, result = self._post("/api/project/open", {"id": self.project_id, "action": "ae"})
        self.assertEqual((status, result["ok"], result["action"]), (200, True, "ae"))
        self.assertEqual(self.calls[-1], (str(self.project["path"]), "ae"))
        for body in ({"id": self.project_id, "action": "delete"}, {"id": self.project_id, "action": "ae", "footage": 0}):
            self.assertEqual(self._post("/api/project/open", body)[0], 400)
        status, result = self._post("/api/project/reveal", {"id": self.project_id})
        self.assertEqual((status, result["ok"], result["action"]), (200, True, "reveal"))
        self.assertEqual(self.calls[-1], (str(self.project["path"]), "reveal"))
        logo_index = self._footage_index(".png", exists=True)
        missing_index = self._footage_index(".mov", exists=False)
        status, result = self._post("/api/project/reveal", {"id": self.project_id, "footage": logo_index})
        self.assertEqual((status, result["name"]), (200, "logo.png"))
        self.assertTrue(self.calls[-1][0].endswith("logo.png"))
        self.assertEqual(self._post("/api/project/reveal", {"id": self.project_id, "footage": missing_index})[0], 409)
        self.assertEqual(self._post("/api/project/reveal", {"id": self.project_id, "footage": True})[0], 400)
        self.assertEqual(self._post("/api/project/reveal", {"id": self.project_id, "footage": 999})[0], 404)

    def test_http_media_routes_real_bytes_ranges_and_errors(self) -> None:
        logo_index = self._footage_index(".png", exists=True)
        video_index = self._footage_index(".mp4", exists=True)
        missing_index = self._footage_index(".mov", exists=False)
        detail = self._detail()
        logo = Path(detail["footages"][logo_index]["resolved_path"])
        original = logo.read_bytes()
        self.assertGreater(len(original), 16)
        media = f"/api/media?id={self.project_id}&index={logo_index}&token={self.server.token}"
        status, headers, body = self._call(media, token=False)
        self.assertEqual((status, body), (200, original))
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertEqual(headers["Accept-Ranges"], "bytes")
        self.assertIn("no-store", headers["Cache-Control"])
        status, headers, body = self._call(media, token=False, headers={"Range": "bytes=0-7"})
        self.assertEqual((status, body), (206, original[:8]))
        self.assertEqual(headers["Content-Range"], f"bytes 0-7/{len(original)}")
        status, headers, body = self._call(media, token=False, headers={"Range": "bytes=8-"})
        self.assertEqual((status, body), (206, original[8:]))
        status, _, body = self._call(media, token=False, headers={"Range": "bytes=-4"})
        self.assertEqual((status, body), (206, original[-4:]))
        for header in ("bytes=999999-", "bytes=7-2", "bytes=0-1,3-4", "items=0-1", "bytes=-"):
            with self.subTest(header=header):
                status, headers, body = self._call(media, token=False, headers={"Range": header})
                self.assertEqual((status, body), (416, b""))
                self.assertEqual(headers["Content-Range"], f"bytes */{len(original)}")
        video_path = Path(detail["footages"][video_index]["resolved_path"])
        video_url = f"/api/media?id={self.project_id}&index={video_index}&token={self.server.token}"
        status, headers, body = self._call(video_url, token=False)
        self.assertEqual((status, body, headers["Content-Type"]), (200, video_path.read_bytes(), "video/mp4"))
        bad = [
            (f"/api/media?id={self.project_id}&index={logo_index}", 403, False),
            (f"/api/media?id={self.project_id}&index={logo_index}&token=wrong", 403, False),
            (f"/api/media?id=abc&index=0&token={self.server.token}", 400, False),
            (f"/api/media?id={self.project_id}&index=999&token={self.server.token}", 404, False),
            (f"/api/media?id={self.project_id}&index={missing_index}&token={self.server.token}", 404, False),
        ]
        for url, expected, with_header in bad:
            with self.subTest(url=url):
                self.assertEqual(self._call(url, token=with_header)[0], expected)
        status, _, _ = self._call(media, token=False, headers={"Range": "bytes=0-7"})
        self.assertEqual(status, 206)

    def test_http_details_actions_need_valid_token_and_same_origin(self) -> None:
        payload = {"id": self.project_id}
        self.assertEqual(self._call("/api/project/remove", method="POST", body=payload, token="wrong", origin=self.origin)[0], 403)
        self.assertEqual(self._call("/api/project/remove", method="POST", body=payload, origin="http://evil.example")[0], 403)
        self.assertEqual(self._json("/api/snapshot")[1]["stats"]["projects"], 1)


if __name__ == "__main__":
    unittest.main()
