"""Render the app icon to PNG/ICO files (extension icons + Windows .ico)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication(sys.argv)
from app.theme import make_icon  # noqa: E402

ext = ROOT / "extension" / "icons"
ext.mkdir(parents=True, exist_ok=True)
for size in (16, 32, 48, 128):
    make_icon(size * 4).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(ext / f"icon{size}.png"))

assets = ROOT / "assets"
assets.mkdir(exist_ok=True)
make_icon(256).save(str(assets / "icon.png"))
make_icon(256).save(str(assets / "icon.ico"))
print("icons written")
