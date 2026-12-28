"""Web 适配层测试：真实临时库导入、限时撤回与本地 HTTP 边界。"""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from aetidy.services.dashboard import DashboardService
from aetidy.web.backend import ImportConflict, UndoExpired, WebBackend
from aetidy.web.httpd import LocalAppServer
from tests import fixtures


def _first_project(root: Path) -> Path:
    return next(root.rglob("*.aep"))


class WebBackendTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="aetidy-web-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.samples = self.root / "projects"
        fixtures.make_sample_folder(self.samples)
        self.file = _first_project(self.samples)
        self.service = DashboardService(db_path=str(self.root / "web.db"))
        self.picked: list[str] = []
        self.backend = WebBackend(service=self.service, picker=lambda mode: self.picked)
        self.addCleanup(self.backend.close)

    def _import(self, paths: list[str]) -> dict:
        job = self.backend.start_import(paths)
        return self.backend.wait_import(job["id"], timeout=8)

    def test_pick_describes_files_and_folders_without_writing(self) -> None:
        self.picked = [str(self.file), str(self.samples)]
        result = self.backend.pick("files")
        self.assertEqual(result["mode"], "files")
        self.assertEqual(result["items"][0]["kind"], "file")
        self.assertEqual(result["items"][0]["ext"], "aep")
        self.assertEqual(result["items"][1]["kind"], "folder")
        self.assertEqual(result["items"][1]["ext"], "folder")
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 0)
        with self.assertRaises(ValueError):
            self.backend.pick("other")

    def test_validation_rejects_bad_selections(self) -> None:
        other = self.root / "notes.txt"
        other.write_text("not a project", encoding="utf-8")
        for paths in (None, [], "text", [""], [str(self.root / "missing.aep")], [str(other)]):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                self.backend.start_import(paths)
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 0)

    def test_import_then_undo_keeps_source_files(self) -> None:
        status = self._import([str(self.file), str(self.file)])
        self.assertEqual(status["state"], "done")
        self.assertEqual(status["total"], 1)
        self.assertEqual(status["added"], 1)
        self.assertEqual(status["failed"], [])
        self.assertGreater(status["undo_seconds"], 0)
        self.assertTrue(status["undo_available"])
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 1)

        undone = self.backend.undo_import(status["id"])
        self.assertTrue(undone["undone"])
        self.assertEqual(undone["removed"], 1)
        self.assertFalse(undone["undo_available"])
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 0)
        self.assertTrue(self.file.exists())
        self.assertEqual(self.backend.undo_import(status["id"])["removed"], 1)

    def test_import_running_blocks_undo_and_stamps_before_done(self) -> None:
        entered, release = threading.Event(), threading.Event()
        original = self.service.import_paths

        def slow_import(paths, progress=None):
            entered.set()
            release.wait(timeout=4)
            return original(paths, progress=progress)

        with mock.patch.object(self.service, "import_paths", side_effect=slow_import):
            job = self.backend.start_import([str(self.file)])
            self.assertTrue(entered.wait(timeout=4))
            with self.assertRaises(ImportConflict):
                self.backend.undo_import(job["id"])
            release.set()
            status = self.backend.wait_import(job["id"], timeout=8)
        self.assertEqual(status["state"], "done")
        self.assertGreater(status["undo_seconds"], 0)
        self.assertTrue(status["undo_available"])
        self.assertEqual(status["added"], 1)

    def test_expired_window_is_read_only(self) -> None:
        status = self._import([str(self.file)])
        job = self.backend._jobs[status["id"]]
        with self.backend._lock:
            job.completed_at -= 11
        current = self.backend.import_status(status["id"])
        self.assertEqual(current["undo_seconds"], 0)
        self.assertFalse(current["undo_available"])
        with self.assertRaises(UndoExpired):
            self.backend.undo_import(status["id"])
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 1)

    def test_refresh_of_existing_project_is_not_undoable(self) -> None:
        self.assertEqual(self._import([str(self.file)])["added"], 1)
        again = self._import([str(self.file)])
        self.assertEqual(again["state"], "done")
        self.assertEqual(again["added"], 0)
        self.assertFalse(again["undo_available"])
        with self.assertRaises(ImportConflict):
            self.backend.undo_import(again["id"])
        self.assertEqual(self.backend.snapshot()["stats"]["projects"], 1)


class LocalHttpTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="aetidy-http-test-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        samples = root / "projects"
        fixtures.make_sample_folder(samples)
        self.file = _first_project(samples)
        self.service = DashboardService(db_path=str(root / "web.db"))
        self.picked = [str(self.file)]
        self.backend = WebBackend(service=self.service, picker=lambda mode: self.picked)
        self.server = LocalAppServer(self.backend).start()
        self.addCleanup(self.backend.close)
        self.addCleanup(self.server.stop)
        self.origin = f"http://127.0.0.1:{self.server.port}"

    def _call(self, path: str, *, method: str = "GET", body: object = None,
              token: str | bool = True, origin: str | None = None,
              content_type: str | None = "application/json"):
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
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, dict(response.headers), response.read()
        except HTTPError as error:
            return error.code, dict(error.headers), error.read()

    def _json(self, path: str, **kwargs):
        status, headers, raw = self._call(path, **kwargs)
        return status, json.loads(raw.decode("utf-8"))

    def test_static_assets_carry_csp_and_session_bootstrap(self) -> None:
        status, headers, body = self._call("/", token=False)
        self.assertEqual(status, 200)
        self.assertIn(self.server.token.encode("ascii"), body)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertIn("no-store", headers["Cache-Control"])
        for asset in ("styles.css", "icons.js", "art.js", "gate.js", "app.js"):
            with self.subTest(asset=asset):
                status, _, raw = self._call(f"/static/{asset}", token=False)
                self.assertEqual(status, 200)
                self.assertGreater(len(raw), 100)
        self.assertEqual(self._call("/static/backend.py", token=False)[0], 404)

    def test_get_api_requires_token_and_explains_bad_ids(self) -> None:
        self.assertEqual(self._call("/api/snapshot", token=False)[0], 403)
        self.assertEqual(self._call("/api/snapshot", token="wrong")[0], 403)
        status, data = self._json("/api/snapshot")
        self.assertEqual(status, 200)
        self.assertEqual(data["stats"]["projects"], 0)
        self.assertEqual(self._json("/api/projects?q=%E6%A0%B7%E6%9C%AC&missing=1")[0], 200)
        self.assertEqual(self._json("/api/project?id=abc")[0], 400)
        self.assertEqual(self._json("/api/project?id=999")[0], 404)
        self.assertEqual(self._json("/api/import/status?id=missing")[0], 404)
        self.assertEqual(self._json("/api/not-there")[0], 404)

    def test_post_rejects_cross_origin_wrong_type_and_bad_tokens(self) -> None:
        payload = {"mode": "files"}
        self.assertEqual(self._call("/api/pick", method="POST", body=payload, token=False, origin=self.origin)[0], 403)
        self.assertEqual(self._call("/api/pick", method="POST", body=payload, token="wrong", origin=self.origin)[0], 403)
        self.assertEqual(self._call("/api/pick", method="POST", body=payload, origin="http://evil.example")[0], 403)
        self.assertEqual(self._call("/api/pick", method="POST", body=payload, origin=self.origin, content_type="text/plain")[0], 415)
        self.assertEqual(self._call("/api/pick", method="POST", body=b"not-json", origin=self.origin)[0], 400)
        self.assertEqual(self._call("/api/pick", method="POST", body=["not", "an", "object"], origin=self.origin)[0], 400)
        # No body means urllib sends no Content-Type; the server rejects that at the type gate.
        self.assertEqual(self._call("/api/pick", method="POST", body=None, origin=self.origin)[0], 415)
        self.assertEqual(self._json("/api/pick", method="POST", body={"mode": "other"}, origin=self.origin)[0], 400)
        self.assertEqual(self._json("/api/nope", method="POST", body=payload, origin=self.origin)[0], 404)
        status, data = self._json("/api/pick", method="POST", body={"mode": "files"}, origin=self.origin)
        self.assertEqual((status, data["items"][0]["name"]), (200, self.file.name))

    def test_http_import_status_and_undo_roundtrip(self) -> None:
        status, job = self._json("/api/import/start", method="POST", body={"paths": [str(self.file)]}, origin=self.origin)
        self.assertEqual(status, 202)
        self.backend.wait_import(job["id"], timeout=8)
        status, state = self._json(f"/api/import/status?id={job['id']}")
        self.assertEqual((status, state["state"], state["added"]), (200, "done", 1))
        self.assertEqual(self._json("/api/import/start", method="POST", body={"paths": []}, origin=self.origin)[0], 400)
        self.assertEqual(self._json("/api/import/undo", method="POST", body={"id": "missing"}, origin=self.origin)[0], 404)
        status, undone = self._json("/api/import/undo", method="POST", body={"id": job["id"]}, origin=self.origin)
        self.assertEqual((status, undone["undone"], undone["removed"]), (200, True, 1))
        self.assertEqual(self._json("/api/snapshot")[1]["stats"]["projects"], 0)
        self.assertTrue(self.file.exists())

    def test_rejected_posts_drain_body_before_replying(self) -> None:
        payload = {"mode": "files", "padding": "x" * 4096}
        for _ in range(24):
            status, _, raw = self._call(
                "/api/pick", method="POST", body=payload, token="wrong", origin=self.origin
            )
            self.assertEqual(status, 403)
            self.assertIn("令牌", json.loads(raw.decode("utf-8"))["error"])

    def test_http_expired_undo_returns_conflict(self) -> None:
        status, job = self._json("/api/import/start", method="POST", body={"paths": [str(self.file)]}, origin=self.origin)
        self.assertEqual(status, 202)
        self.backend.wait_import(job["id"], timeout=8)
        with self.backend._lock:
            self.backend._jobs[job["id"]].completed_at -= 11
        status, error = self._json("/api/import/undo", method="POST", body={"id": job["id"]}, origin=self.origin)
        self.assertEqual(status, 409)
        self.assertIn("窗口", error["error"])
        self.assertEqual(self._json("/api/snapshot")[1]["stats"]["projects"], 1)


if __name__ == "__main__":
    unittest.main()
