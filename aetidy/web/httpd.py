"""仅监听回环地址的 Project Organization（ みく） Web 服务：静态资源 + 带会话令牌的 JSON API。"""

from __future__ import annotations

import hmac
import json
import logging
import os
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .backend import (
    ImportConflict,
    LaunchError,
    PreviewUnavailable,
    PreviewUnsupported,
    UndoExpired,
    WebBackend,
)

log = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"
_TOKEN_HEADER = "X-AeMiku-Token"
_STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/static/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/static/icons.js": ("icons.js", "text/javascript; charset=utf-8"),
    "/static/art.js": ("art.js", "text/javascript; charset=utf-8"),
    "/static/gate.js": ("gate.js", "text/javascript; charset=utf-8"),
    "/static/detail-actions.js": ("detail-actions.js", "text/javascript; charset=utf-8"),
    "/static/detail.css": ("detail.css", "text/css; charset=utf-8"),
    "/static/detail-themes.js": ("detail-themes.js", "text/javascript; charset=utf-8"),
    "/static/detail-alt.css": ("detail-alt.css", "text/css; charset=utf-8"),
    "/static/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
_MAX_BODY = 256 * 1024
_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$", re.IGNORECASE)
_INVALID_RANGE = object()


def parse_byte_range(header: str, size: int) -> tuple[int, int] | object | None:
    """解析单个字节范围；None 表示完整响应，_INVALID_RANGE 表示应返回 416。"""
    if not header:
        return None
    if "," in header or size <= 0:
        return _INVALID_RANGE
    match = _RANGE.fullmatch(header.strip())
    if match is None:
        return _INVALID_RANGE
    first, last = match.groups()
    if not first and not last:
        return _INVALID_RANGE
    try:
        if not first:
            suffix = int(last)
            if suffix <= 0:
                return _INVALID_RANGE
            return max(0, size - suffix), size - 1
        start = int(first)
        if start >= size:
            return _INVALID_RANGE
        if not last:
            return start, size - 1
        end = int(last)
        if end < start:
            return _INVALID_RANGE
        return start, min(end, size - 1)
    except ValueError:
        return _INVALID_RANGE


class AeHttpServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], backend: WebBackend):
        self.backend = backend
        self.token = secrets.token_urlsafe(24)
        super().__init__(address, _Handler)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: AeHttpServer

    def log_message(self, fmt: str, *args: Any) -> None:
        # 请求行可能包含媒体 URL 的短期会话令牌，只记录路径。
        path = urlsplit(getattr(self, "path", "") or "").path
        log.debug("%s - %s %s", self.address_string(), getattr(self, "command", ""), path)

    # ---------- 响应 ----------

    def _send(self, status: int, body: bytes, content_type: str,
              extra_headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; media-src 'self'; connect-src 'self'; object-src 'none'; "
                         "base-uri 'none'; frame-ancestors 'none'")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": message})

    # ---------- 鉴权 ----------

    def _allowed(self) -> bool:
        supplied = self.headers.get(_TOKEN_HEADER, "")
        if not supplied or not hmac.compare_digest(supplied, self.server.token):
            self._error(403, "会话令牌无效，请从 Project Organization（ みく） 应用窗口访问")
            return False
        return True

    def _same_origin(self) -> bool:
        origin = self.headers.get("Origin")
        expected = f"http://127.0.0.1:{self.server.server_port}"
        if origin and origin != expected:
            self._error(403, "不接受跨站请求")
            return False
        return True

    # ---------- 路由 ----------

    def do_GET(self) -> None:
        parts = urlsplit(self.path)
        path = parts.path
        if path in _STATIC:
            self._serve_static(path)
            return
        if path == "/api/media":
            try:
                self._serve_media(parse_qs(parts.query))
            except Exception as exc:
                log.exception("GET /api/media 失败")
                self._error(500, f"服务暂时不可用：{exc}")
            return
        if not path.startswith("/api/"):
            self._error(404, "页面不存在")
            return
        if not self._allowed():
            return
        try:
            self._get_api(path, parse_qs(parts.query))
        except Exception as exc:
            log.exception("GET %s 失败", path)
            self._error(500, f"服务暂时不可用：{exc}")

    def _serve_static(self, path: str) -> None:
        filename, mime = _STATIC[path]
        target = STATIC_DIR / filename
        try:
            body = target.read_bytes()
        except OSError:
            self._error(500, f"界面资源缺失：{filename}")
            return
        if path == "/":
            body = body.replace(b"__AETIDY_TOKEN__", self.server.token.encode("ascii"))
        self._send(200, body, mime)

    def _serve_media(self, query: dict[str, list[str]]) -> None:
        supplied = (query.get("token") or [""])[0]
        if not supplied or not hmac.compare_digest(supplied, self.server.token):
            self._error(403, "会话令牌无效，请从 Project Organization（ みく） 应用窗口访问")
            return
        try:
            project_id = int((query.get("id") or [""])[0])
            footage_index = int((query.get("index") or [""])[0])
        except ValueError:
            self._error(400, "素材编号不正确")
            return
        try:
            media = self.server.backend.resolve_media(project_id, footage_index)
        except PreviewUnsupported as exc:
            self._error(415, str(exc))
            return
        except (KeyError, IndexError, PreviewUnavailable) as exc:
            message = str(exc.args[0]) if exc.args else str(exc)
            self._error(404, message)
            return
        path: Path = media["path"]
        try:
            handle = path.open("rb")
            size = os.fstat(handle.fileno()).st_size
        except OSError:
            self._error(404, "源素材当前无法读取")
            return
        with handle:
            selected = parse_byte_range(self.headers.get("Range", ""), size)
            if selected is _INVALID_RANGE:
                self._send(416, b"", "text/plain; charset=utf-8",
                           {"Accept-Ranges": "bytes", "Content-Range": f"bytes */{size}"})
                return
            if selected is None:
                status, start, end = 200, 0, size - 1
            else:
                status = 206
                start, end = selected  # type: ignore[misc]
            length = max(0, end - start + 1)
            headers = {"Accept-Ranges": "bytes"}
            if status == 206:
                headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            self.send_response(status)
            self.send_header("Content-Type", str(media["mime"]))
            self.send_header("Content-Length", str(length))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            handle.seek(start)
            remaining = length
            try:
                while remaining > 0:
                    chunk = handle.read(min(64 * 1024, remaining))
                    if not chunk:
                        self.close_connection = True
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                self.close_connection = True

    def _get_api(self, path: str, query: dict[str, list[str]]) -> None:
        backend = self.server.backend
        if path == "/api/snapshot":
            self._json(200, backend.snapshot())
        elif path == "/api/settings":
            self._json(200, backend.settings())
        elif path == "/api/projects":
            keyword = (query.get("q") or [""])[0].strip()[:120]
            missing = (query.get("missing") or ["0"])[0] in {"1", "true"}
            self._json(200, backend.search_projects(keyword, only_missing=missing))
        elif path == "/api/project":
            raw = (query.get("id") or [""])[0]
            try:
                project_id = int(raw)
            except ValueError:
                self._error(400, "工程编号不正确")
                return
            detail = backend.project_detail(project_id)
            if detail is None:
                self._error(404, "找不到这个工程，可能已被移除")
            else:
                self._json(200, detail)
        elif path == "/api/import/status":
            self._import_status((query.get("id") or [""])[0])
        else:
            self._error(404, "接口不存在")

    def _import_status(self, import_id: str) -> None:
        try:
            self._json(200, self.server.backend.import_status(import_id))
        except KeyError as exc:
            self._error(404, str(exc.args[0]))

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if not path.startswith("/api/"):
            self._error(404, "接口不存在")
            return
        # Drain a bounded request body before any rejection. On Windows,
        # replying while the client is still writing can reset the loopback
        # connection instead of delivering the 403/415 response. Keeping the
        # bytes also prevents them from being parsed as a second HTTP request.
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.close_connection = True
            self._error(400, "Content-Length 不正确")
            return
        if length > _MAX_BODY:
            self.close_connection = True
            self._error(413, "请求体为空或过大")
            return
        raw = b""
        if length > 0:
            raw = self.rfile.read(length)
            if len(raw) != length:
                self.close_connection = True
                self._error(400, "请求体不完整")
                return
        if not self._same_origin() or not self._allowed():
            return
        content_type = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if content_type != "application/json":
            self._error(415, "请求必须为 application/json")
            return
        if length == 0:
            self._error(400, "请求体为空或过大")
            return
        try:
            body = json.loads(raw.decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("请求体必须是 JSON 对象")
            self._post_api(path, body)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._error(400, str(exc) or "请求无法解析")
        except Exception as exc:
            log.exception("POST %s 失败", path)
            self._error(500, f"服务暂时不可用：{exc}")

    def _post_api(self, path: str, body: dict[str, Any]) -> None:
        backend = self.server.backend
        if path == "/api/pick":
            self._json(200, backend.pick(str(body.get("mode") or "")))
        elif path == "/api/settings":
            self._json(200, backend.update_settings(body.get("detail_style")))
        elif path == "/api/import/start":
            job = backend.start_import(body.get("paths"))
            self._json(202, job)
        elif path == "/api/import/undo":
            self._undo(str(body.get("id") or ""))
        elif path == "/api/project/remove":
            self._remove(body)
        elif path == "/api/project/restore":
            self._restore(body)
        elif path == "/api/project/open":
            self._open(body)
        elif path == "/api/project/reveal":
            self._reveal(body)
        else:
            self._error(404, "接口不存在")

    def _undo(self, import_id: str) -> None:
        try:
            self._json(200, self.server.backend.undo_import(import_id))
        except KeyError:
            self._error(404, "找不到这次导入任务")
        except (UndoExpired, ImportConflict) as exc:
            self._error(409, str(exc))

    @staticmethod
    def _integer(value: Any, message: str) -> int:
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise ValueError(message)
        try:
            return int(value)
        except ValueError as exc:
            raise ValueError(message) from exc

    def _action_failed(self, exc: Exception) -> None:
        if isinstance(exc, (KeyError, IndexError, PreviewUnavailable)):
            message = str(exc.args[0]) if exc.args else str(exc)
            self._error(404, message)
        elif isinstance(exc, (UndoExpired, ImportConflict, LaunchError)):
            self._error(409, str(exc))
        elif isinstance(exc, ValueError):
            self._error(400, str(exc))
        else:
            raise exc

    def _remove(self, body: dict[str, Any]) -> None:
        try:
            result = self.server.backend.remove_project(self._integer(body.get("id"), "工程编号不正确"))
        except (KeyError, ValueError) as exc:
            self._action_failed(exc)
            return
        self._json(200, result)

    def _restore(self, body: dict[str, Any]) -> None:
        removal_id = body.get("id")
        if not isinstance(removal_id, str) or not removal_id:
            self._error(400, "恢复编号不正确")
            return
        try:
            result = self.server.backend.undo_remove(removal_id)
        except (KeyError, IndexError, UndoExpired, ImportConflict, LaunchError, ValueError) as exc:
            self._action_failed(exc)
            return
        self._json(200, result)

    def _open(self, body: dict[str, Any]) -> None:
        if "footage" in body:
            self._error(400, "打开工程时不接受素材编号")
            return
        try:
            result = self.server.backend.open_target(
                self._integer(body.get("id"), "工程编号不正确"), str(body.get("action") or ""))
        except (KeyError, IndexError, ValueError, LaunchError, PreviewUnavailable) as exc:
            self._action_failed(exc)
            return
        self._json(200, result)

    def _reveal(self, body: dict[str, Any]) -> None:
        index = body.get("footage")
        try:
            project_id = self._integer(body.get("id"), "工程编号不正确")
            footage_index = None if index is None else self._integer(index, "素材编号不正确")
            result = self.server.backend.open_target(project_id, "reveal", footage_index)
        except (KeyError, IndexError, ValueError, LaunchError, PreviewUnavailable) as exc:
            self._action_failed(exc)
            return
        self._json(200, result)


class LocalAppServer:
    """后台线程运行的本地服务，供 Edge 或 Playwright 使用。"""

    def __init__(self, backend: WebBackend, host: str = "127.0.0.1", port: int = 0):
        self.backend = backend
        self.httpd = AeHttpServer((host, port), backend)
        self.host, self.port = self.httpd.server_address[:2]
        self.token = self.httpd.token
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def start(self) -> "LocalAppServer":
        if self._thread is not None:
            return self
        self._thread = threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05},
                                        name="aetidy-http", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._thread is None:
            return
        self.httpd.shutdown()
        self.httpd.server_close()
        self._thread.join(timeout=3.0)
        self._thread = None

    def __enter__(self) -> "LocalAppServer":
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.stop()
