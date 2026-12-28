"""A / B / C 详情布局设置：校验、持久化与本地 HTTP 边界。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from aetidy.core.library import Library
from aetidy.services.dashboard import DashboardService
from aetidy.web.backend import WebBackend
from aetidy.web.httpd import LocalAppServer


class DetailSettingsBackendTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="aetidy-detail-settings-")
        self.addCleanup(tmp.cleanup)
        self.db_path = str(Path(tmp.name) / "web.db")
        self.service = DashboardService(db_path=self.db_path)
        self.backend = WebBackend(service=self.service)
        self.addCleanup(self.backend.close)

    def test_defaults_to_inline_c(self) -> None:
        self.assertEqual(self.backend.settings(), {"detail_style": "C"})

    def test_switches_between_three_layouts_and_persists_after_restart(self) -> None:
        for style in ("A", "B", "C", "A"):
            with self.subTest(style=style):
                self.assertEqual(self.backend.update_settings(style), {"detail_style": style})
                self.assertEqual(self.backend.settings(), {"detail_style": style})
        self.backend.close()
        reopened = DashboardService(db_path=self.db_path)
        backend = WebBackend(service=reopened)
        try:
            self.assertEqual(backend.settings(), {"detail_style": "A"})
            self.assertEqual(backend.update_settings("B"), {"detail_style": "B"})
        finally:
            backend.close()

    def test_rejects_invalid_choices_without_changing_saved_value(self) -> None:
        self.backend.update_settings("B")
        for invalid in ("D", "a", " b", "C ", "", None, True, 1, ["A"]):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(ValueError, "detail_style"):
                    self.backend.update_settings(invalid)
                self.assertEqual(self.backend.settings(), {"detail_style": "B"})

    def test_unknown_stored_value_normalizes_to_c_on_read(self) -> None:
        self.backend.close()
        library = Library(self.db_path)
        try:
            library.set_setting("detail_style", "unknown")
        finally:
            library.close()
        service = DashboardService(db_path=self.db_path)
        backend = WebBackend(service=service)
        try:
            self.assertEqual(backend.settings(), {"detail_style": "C"})
        finally:
            backend.close()


class DetailSettingsHttpTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="aetidy-detail-settings-http-")
        self.addCleanup(tmp.cleanup)
        self.db_path = str(Path(tmp.name) / "web.db")
        self.service = DashboardService(db_path=self.db_path)
        self.backend = WebBackend(service=self.service)
        self.server = LocalAppServer(self.backend).start()
        self.addCleanup(self.server.stop)
        self.addCleanup(self.backend.close)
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

    def _post(self, path: str, body: object, **kwargs):
        return self._json(path, method="POST", body=body, origin=self.origin, **kwargs)

    def test_serves_new_assets_and_links_them_from_the_shell(self) -> None:
        status, _, html = self._call("/", token=False)
        self.assertEqual(status, 200)
        self.assertIn(b'/static/detail-alt.css', html)
        for asset, content_type in (("detail-alt.css", "text/css"), ("detail-themes.js", "text/javascript")):
            with self.subTest(asset=asset):
                status, headers, body = self._call(f"/static/{asset}", token=False)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"].split(";")[0], content_type)
                self.assertGreater(len(body), 300)

    def test_get_settings_requires_local_token(self) -> None:
        self.assertEqual(self._call("/api/settings", token=False)[0], 403)
        self.assertEqual(self._call("/api/settings", token="wrong")[0], 403)
        status, payload = self._json("/api/settings")
        self.assertEqual((status, payload), (200, {"detail_style": "C"}))

    def test_switch_roundtrip_and_persistence_in_sqlite(self) -> None:
        for style in ("A", "B", "C"):
            with self.subTest(style=style):
                status, payload = self._post("/api/settings", {"detail_style": style})
                self.assertEqual((status, payload), (200, {"detail_style": style}))
                self.assertEqual(self._json("/api/settings")[1], {"detail_style": style})
        self.assertEqual(self.backend.settings(), {"detail_style": "C"})

    def test_invalid_settings_requests_are_rejected(self) -> None:
        self.assertEqual(self._post("/api/settings", {"detail_style": "A"})[0], 200)
        for body in ({}, {"detail_style": "Z"}, {"detail_style": "a"}, {"detail_style": True},
                     {"detail_style": 0}, {"detail_style": ["B"]}, {"detail_style": "A "}, []):
            with self.subTest(body=body):
                self.assertEqual(self._post("/api/settings", body)[0], 400)
        self.assertEqual(self.backend.settings(), {"detail_style": "A"})

    def test_settings_write_keeps_token_origin_and_json_guards(self) -> None:
        payload = {"detail_style": "B"}
        self.assertEqual(self._call("/api/settings", method="POST", body=payload, token="wrong", origin=self.origin)[0], 403)
        self.assertEqual(self._call("/api/settings", method="POST", body=payload, origin="http://evil.example")[0], 403)
        self.assertEqual(self._call("/api/settings", method="POST", body=payload, origin=self.origin, content_type="text/plain")[0], 415)
        self.assertEqual(self._call("/api/settings", method="POST", body=b"{broken", origin=self.origin)[0], 400)
        self.assertEqual(self.backend.settings(), {"detail_style": "C"})


if __name__ == "__main__":
    unittest.main()
