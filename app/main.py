"""Entry point: python -m app.main"""
from __future__ import annotations

import json
import sys
import urllib.request


def _already_running(port: int) -> bool:
    """If another copy is running, ask it to show its window and return True."""
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/show", data=b"{}", method="POST",
                                     headers={"X-TurboDL": "1", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1.5) as r:
            return json.loads(r.read() or b"{}").get("ok") is True
    except Exception:
        return False


def main() -> int:
    import os
    # windowed .exe / pythonw: there is no console, and yt-dlp prints some warnings
    # straight to stderr -> give it somewhere harmless to write
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    from .config import Settings
    settings = Settings()
    port = int(settings.get("server_port"))
    if _already_running(port):
        return 0

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from . import APP_NAME
    from .engine import DownloadManager
    from .i18n import set_language
    from .server import ApiServer
    from .ui import MainWindow, apply_theme

    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TurboDL.App")
        except Exception:
            pass

    set_language(settings.get("language"))
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    apply_theme(app, settings)
    if settings.get("language") == "ar":
        app.setLayoutDirection(Qt.RightToLeft)

    manager = DownloadManager(settings)
    server = ApiServer(manager, port)
    ok = server.start()
    win = MainWindow(settings, manager, ok, server.error)
    server.on_show = win.bridge.show_window.emit
    server.on_added = win.bridge.added.emit
    if "--minimized" not in sys.argv:
        win.show()
    code = app.exec()
    server.stop()
    return code


if __name__ == "__main__":
    sys.exit(main())
