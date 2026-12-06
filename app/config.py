"""Settings storage (JSON file in the user's AppData folder)."""
from __future__ import annotations

import functools
import json
import os
import shutil
import sys
import threading
from pathlib import Path

from . import APP_NAME

FROZEN = bool(getattr(sys, "frozen", False))          # running as TurboDL.exe
PROJECT_ROOT = Path(__file__).resolve().parent.parent
# files bundled inside the exe (icons, svgs) vs. the folder the exe lives in
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT))
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else PROJECT_ROOT
BIN_DIR = APP_DIR / "bin"


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    d = Path(base) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def default_download_dir() -> str:
    d = Path.home() / "Downloads" / APP_NAME
    return str(d)


DEFAULTS: dict = {
    "language": "ar",                 # ar | en
    "theme": "dark",                  # dark | light
    "download_dir": default_download_dir(),
    "max_parallel": 3,                # how many videos download at the same time
    "fragments": 8,                   # concurrent fragments per video (HLS/DASH)
    "use_aria2": True,                # use aria2c (multi-connection) when available
    "aria2_connections": 16,          # connections per file for aria2c
    "speed_limit_kb": 0,              # 0 = unlimited
    "default_quality": "best",        # best | 2160 | 1440 | 1080 | 720 | 480 | 360 | audio
    "audio_format": "mp3",            # mp3 | m4a | opus
    "prefer_mp4": True,               # prefer H.264/AAC so the file plays everywhere
    "playlist_subfolder": True,       # put playlists in their own folder
    "playlist_index_prefix": True,    # "001 - title.mp4"
    "subtitles": False,
    "subtitle_langs": "ar,en",
    "embed_thumbnail": True,
    "embed_metadata": True,
    "skip_existing": True,            # remember finished videos and never re-download
    "cookies_browser": "",            # "", chrome, edge, firefox, brave, opera
    "proxy": "",
    "clipboard_monitor": True,
    "notifications": True,
    "minimize_to_tray": True,
    "start_with_windows": False,
    "server_port": 47321,
    "retries": 10,
}


class Settings:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.path = data_dir() / "settings.json"
        self._data = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                stored = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(stored, dict):
                    for k, v in stored.items():
                        if k in DEFAULTS:
                            self._data[k] = v
            except (OSError, ValueError):
                pass

    def save(self) -> None:
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)

    def get(self, key: str):
        with self._lock:
            return self._data.get(key, DEFAULTS.get(key))

    def set(self, key: str, value) -> None:
        with self._lock:
            self._data[key] = value

    def update(self, values: dict) -> None:
        with self._lock:
            self._data.update({k: v for k, v in values.items() if k in DEFAULTS})
        self.save()

    def as_dict(self) -> dict:
        with self._lock:
            return dict(self._data)


def set_autostart(enabled: bool) -> None:
    """Add/remove the app from Windows startup (HKCU Run key), started minimized to tray."""
    if os.name != "nt":
        return
    import winreg
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    if FROZEN:
        cmd = f'"{Path(sys.executable).resolve()}" --minimized'
    else:
        exe = Path(sys.executable)
        pythonw = exe.with_name("pythonw.exe")
        if pythonw.exists():
            exe = pythonw
        cmd = f'"{exe}" "{PROJECT_ROOT / "TurboDL.pyw"}" --minimized'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass


@functools.lru_cache(maxsize=None)
def find_tool(name: str) -> str | None:
    """Look for a helper program (ffmpeg, aria2c) in ./bin, then on PATH,
    then in the WinGet package folder (winget installs aren't always on PATH
    until the next login)."""
    exe = name + (".exe" if os.name == "nt" else "")
    local = BIN_DIR / exe
    if local.exists():
        return str(local)
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt":
        # PATH of this process isn't refreshed after a winget install: look in the usual places
        for d in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "nodejs",
                  Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links",
                  Path(os.environ.get("USERPROFILE", "")) / ".deno" / "bin"):
            if (d / exe).exists():
                return str(d / exe)
        root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
        if root.exists():
            for p in root.rglob(exe):
                return str(p)
    return None


def js_runtimes() -> dict:
    """JavaScript runtimes yt-dlp may use to solve YouTube's challenges."""
    out = {}
    for name in ("deno", "node"):
        path = find_tool(name)
        if path:
            out[name] = {"path": path}
    return out or {"node": {}, "deno": {}}
