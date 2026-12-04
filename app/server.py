"""Tiny local HTTP API used by the browser extension.

Listens on 127.0.0.1 only.  Requests are accepted only from browser
extensions (Origin chrome-extension:// / moz-extension://) or local tools
without an Origin, and must carry the X-TurboDL header, so ordinary web pages
can't drive the downloader.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from . import APP_NAME, APP_VERSION
from .engine import QUALITIES, DownloadManager, looks_like_url

EXT_ORIGINS = ("chrome-extension://", "moz-extension://", "extension://", "safari-web-extension://")


class ApiServer:
    def __init__(self, manager: DownloadManager, port: int, on_show: Callable[[], None] | None = None,
                 on_added: Callable[[str], None] | None = None):
        self.manager = manager
        self.port = port
        self.on_show = on_show
        self.on_added = on_added
        self.httpd: ThreadingHTTPServer | None = None
        self.error: str | None = None

    def start(self) -> bool:
        api = self

        class Handler(BaseHTTPRequestHandler):
            server_version = f"{APP_NAME}/{APP_VERSION}"

            def log_message(self, *args):  # silence console
                pass

            # ---------------------------------------------------- helpers
            def _origin_ok(self) -> bool:
                origin = self.headers.get("Origin")
                if origin and not origin.startswith(EXT_ORIGINS):
                    return False
                host = (self.headers.get("Host") or "").split(":")[0]
                return host in ("127.0.0.1", "localhost")

            def _send(self, code: int, body: dict | None = None):
                data = json.dumps(body or {}, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                origin = self.headers.get("Origin")
                if origin and origin.startswith(EXT_ORIGINS):
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Access-Control-Allow-Headers", "Content-Type, X-TurboDL")
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _guard(self) -> bool:
                if not self._origin_ok() or self.headers.get("X-TurboDL") != "1":
                    self._send(403, {"ok": False, "error": "forbidden"})
                    return False
                return True

            # ---------------------------------------------------- verbs
            def do_OPTIONS(self):
                if not self._origin_ok():
                    self.send_response(403)
                    self.end_headers()
                    return
                self._send(204)

            def do_GET(self):
                if not self._guard():
                    return
                if self.path.startswith("/ping"):
                    self._send(200, {"ok": True, "app": APP_NAME, "version": APP_VERSION})
                elif self.path.startswith("/status"):
                    tasks = api.manager.snapshot()
                    active = [t for t in tasks if t.status in ("downloading", "processing", "fetching")]
                    self._send(200, {
                        "ok": True,
                        "active": len(active),
                        "queued": sum(1 for t in tasks if t.status == "queued"),
                        "speed": api.manager.total_speed(),
                        "items": [{"title": t.title, "progress": t.progress, "status": t.status}
                                  for t in active[:5]],
                    })
                else:
                    self._send(404, {"ok": False})

            def do_POST(self):
                if not self._guard():
                    return
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n > 2_000_000:
                        raise ValueError("too large")
                    body = json.loads(self.rfile.read(n) or b"{}")
                except (ValueError, json.JSONDecodeError):
                    self._send(400, {"ok": False, "error": "bad json"})
                    return

                if self.path.startswith("/download"):
                    url = str(body.get("url") or "").strip()
                    if not looks_like_url(url):
                        self._send(400, {"ok": False, "error": "invalid url"})
                        return
                    quality = body.get("quality") or None
                    if quality and quality not in QUALITIES:
                        quality = None
                    mode = body.get("mode") if body.get("mode") in ("single", "playlist", "auto") else "auto"
                    media_url = body.get("media_url")
                    if media_url and not looks_like_url(str(media_url)):
                        media_url = None
                    cookies = body.get("cookies") if isinstance(body.get("cookies"), list) else None
                    task = api.manager.add(
                        url, quality=quality, mode=mode, media_url=media_url,
                        title=(body.get("title") or None),
                        referer=body.get("referer") or None,
                        user_agent=body.get("user_agent") or None,
                        cookies=cookies,
                    )
                    if api.on_added:
                        api.on_added(task.title)
                    self._send(200, {"ok": True, "id": task.id})
                elif self.path.startswith("/show"):
                    if api.on_show:
                        api.on_show()
                    self._send(200, {"ok": True})
                else:
                    self._send(404, {"ok": False})

        try:
            self.httpd = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        except OSError as e:
            self.error = str(e)
            return False
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True, name="api").start()
        return True

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
