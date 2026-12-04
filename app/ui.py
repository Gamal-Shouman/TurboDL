"""PySide6 desktop interface."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, QProcess, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QGuiApplication, QIcon, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
                               QPushButton, QSpinBox, QStyle, QStyledItemDelegate, QSystemTrayIcon,
                               QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import APP_NAME, APP_VERSION
from .config import FROZEN, RESOURCE_DIR, Settings, find_tool, set_autostart
from .engine import (ACTIVE, FINISHED, QUALITIES, DownloadManager, S, Task, has_playlist,
                     is_youtube, looks_like_url)
from .i18n import lang, tr

ROLE_ID = Qt.UserRole
ROLE_KIND = Qt.UserRole + 1     # "task" | "group"
ROLE_PROGRESS = Qt.UserRole + 2
ROLE_STATUS = Qt.UserRole + 3

COL_NAME, COL_SIZE, COL_PROGRESS, COL_SPEED, COL_ETA, COL_STATUS = range(6)

ACCENT = "#4f7cff"
STATUS_COLORS = {
    S.DOWNLOADING: "#4f7cff", S.PROCESSING: "#a970ff", S.FETCHING: "#7f8aa3",
    S.QUEUED: "#7f8aa3", S.DONE: "#2fbf71", S.SKIPPED: "#2fbf71",
    S.PAUSED: "#f0a020", S.CANCELED: "#6b7280", S.ERROR: "#ef4444",
}

QSS = """
* { font-family: 'Segoe UI', 'Tahoma'; font-size: 10pt; }
QMainWindow, QDialog { background: #0f1320; }
QWidget { color: #e6e9f2; }
#Header { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1a2140, stop:1 #241a40); border-radius: 14px; }
#Title { font-size: 17pt; font-weight: 700; color: white; }
#Subtitle { color: #aab3cf; }
QLineEdit, QComboBox, QSpinBox { background: #171c2e; border: 1px solid #2a3150; border-radius: 9px; padding: 7px 10px; selection-background-color: #4f7cff; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border: 1px solid #4f7cff; }
QSpinBox { min-width: 64px; }
QSpinBox::up-button, QSpinBox::down-button { width: 20px; border: none; background: transparent; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background: #2f3a63; border-radius: 4px; }
QSpinBox::up-arrow { image: url(@ASSETS@/arrow-up.svg); width: 10px; height: 10px; }
QSpinBox::down-arrow { image: url(@ASSETS@/arrow-down.svg); width: 10px; height: 10px; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url(@ASSETS@/arrow-down.svg); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: #171c2e; border: 1px solid #2a3150; selection-background-color: #2b3d78; }
QPushButton { background: #1c2238; border: 1px solid #2a3150; border-radius: 9px; padding: 7px 14px; }
QPushButton:hover { background: #242b47; border-color: #3a4470; }
QPushButton:pressed { background: #151a2b; }
QPushButton#Primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4f7cff, stop:1 #7a5cff); border: none; color: white; font-weight: 600; padding: 8px 22px; }
QPushButton#Primary:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6a90ff, stop:1 #8f75ff); }
QTreeWidget { background: #131828; border: 1px solid #222944; border-radius: 12px; alternate-background-color: #151b2d; outline: 0; }
QTreeWidget::item { height: 34px; border: none; }
QTreeWidget::item:selected { background: #22305c; }
QHeaderView::section { background: #171c2e; color: #8f99b8; border: none; border-bottom: 1px solid #222944; padding: 7px; font-weight: 600; }
QStatusBar { background: #0f1320; color: #8f99b8; }
QMenu { background: #171c2e; border: 1px solid #2a3150; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 6px; }
QMenu::item:selected { background: #2b3d78; }
QTabWidget::pane { border: 1px solid #222944; border-radius: 10px; top: -1px; }
QTabBar::tab { background: #171c2e; padding: 8px 16px; border-top-left-radius: 8px; border-top-right-radius: 8px; margin: 0 2px; }
QTabBar::tab:selected { background: #24305a; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #3a4470; border-radius: 4px; background: #171c2e; }
QCheckBox::indicator:hover { border-color: #4f7cff; }
QCheckBox::indicator:checked { background: #4f7cff; border-color: #4f7cff; image: url(@ASSETS@/check.svg); }
#Banner { background: #3a2a10; color: #ffd27a; border: 1px solid #6b4e1a; border-radius: 9px; padding: 8px; }
#Empty { color: #6f7a99; font-size: 11pt; }
#Toast { background: #1c2238; border: 1px solid #3a4470; border-radius: 12px; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #2a3150; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
""".replace("@ASSETS@", str(RESOURCE_DIR / "assets").replace("\\", "/"))


# ---------------------------------------------------------------- helpers
LRM = "‎"   # keeps "12.5 MB/s" in left-to-right order inside Arabic (RTL) text


def _size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def bidi(text: str) -> str:
    """In the Arabic (RTL) UI, show titles that start with Latin text left-to-right,
    so "001. My video" doesn't come out as "My video .001"."""
    if lang() != "ar":
        return text
    import unicodedata
    for ch in text:
        d = unicodedata.bidirectional(ch)
        if d == "L":
            return "‪" + text + "‬"
        if d in ("R", "AL"):
            return text
    return text


def human_size(n: float | None) -> str:
    return f"{LRM}{_size(n)}{LRM}" if n else ""


def human_speed(n: float | None) -> str:
    return f"{LRM}{_size(n)}/s{LRM}" if n else ""


def human_eta(sec: int | None) -> str:
    if sec is None or sec < 0:
        return ""
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return LRM + (f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}") + LRM


def quality_label(q: str) -> str:
    if q == "best":
        return tr("q_best")
    if q == "audio":
        return tr("q_audio")
    return {"2160": "4K (2160p)", "1440": "2K (1440p)"}.get(q, f"{q}p")


def make_icon(size: int = 256) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(size * 0.04, size * 0.04, size * 0.92, size * 0.92)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    g.setColorAt(0, QColor("#4f7cff"))
    g.setColorAt(1, QColor("#8a5cff"))
    path = QPainterPath()
    path.addRoundedRect(r, size * 0.24, size * 0.24)
    p.fillPath(path, QBrush(g))
    # down arrow
    w = size
    pen = QPen(QColor("white"), w * 0.09, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.drawLine(int(w * 0.5), int(w * 0.24), int(w * 0.5), int(w * 0.58))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("white"))
    p.drawPolygon(QPolygonF([QPoint(int(w * 0.3), int(w * 0.48)), QPoint(int(w * 0.7), int(w * 0.48)),
                             QPoint(int(w * 0.5), int(w * 0.7))]))
    p.setPen(pen)
    p.drawLine(int(w * 0.28), int(w * 0.78), int(w * 0.72), int(w * 0.78))
    p.end()
    return pm


def open_path(path: str) -> None:
    if not path:
        return
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def reveal_path(path: str) -> None:
    if sys.platform == "win32" and path and os.path.exists(path):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        open_path(os.path.dirname(path) if path else "")


# ---------------------------------------------------------------- widgets
class ProgressDelegate(QStyledItemDelegate):
    def paint(self, painter: QPainter, option, index):
        if index.column() != COL_PROGRESS:
            return super().paint(painter, option, index)
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor("#22305c"))
        prog = index.data(ROLE_PROGRESS) or 0.0
        status = index.data(ROLE_STATUS) or S.QUEUED
        color = QColor(STATUS_COLORS.get(status, ACCENT))
        rect = QRectF(option.rect.adjusted(8, 10, -8, -10))
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        bg = QPainterPath()
        bg.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        painter.fillPath(bg, QColor("#232a44"))
        if prog > 0:
            w = max(rect.height(), rect.width() * min(1.0, prog))
            fill = QRectF(rect)
            fill.setWidth(w)
            if option.direction == Qt.RightToLeft:
                fill.moveRight(rect.right())
            fp = QPainterPath()
            fp.addRoundedRect(fill, rect.height() / 2, rect.height() / 2)
            painter.fillPath(fp, color)
        painter.setPen(QColor("white"))
        f = QFont(option.font)
        f.setPointSizeF(8.5)
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(rect, Qt.AlignCenter, f"{prog * 100:.0f}%")
        painter.restore()

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QSize(max(s.width(), 140), 34)


class Toast(QFrame):
    """Small popup in the corner of the screen (clipboard link detected)."""
    accepted = Signal(str, str)   # url, quality

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.url = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        self.title = QLabel(tr("clip_detect"))
        self.title.setStyleSheet("font-weight:700; font-size:11pt;")
        self.link = QLabel()
        self.link.setStyleSheet("color:#aab3cf;")
        self.link.setMaximumWidth(360)
        row = QHBoxLayout()
        self.quality = QComboBox()
        for q in QUALITIES:
            self.quality.addItem(quality_label(q), q)
        btn = QPushButton(tr("download"))
        btn.setObjectName("Primary")
        btn.clicked.connect(self._go)
        ign = QPushButton(tr("ignore"))
        ign.clicked.connect(self.hide)
        row.addWidget(self.quality)
        row.addStretch(1)
        row.addWidget(ign)
        row.addWidget(btn)
        lay.addWidget(self.title)
        lay.addWidget(self.link)
        lay.addLayout(row)
        self.timer = QTimer(self, singleShot=True, interval=10000, timeout=self.hide)

    def popup(self, url: str, default_quality: str):
        self.url = url
        self.link.setText(self.fontMetrics().elidedText(url, Qt.ElideMiddle, 340))
        i = self.quality.findData(default_quality)
        self.quality.setCurrentIndex(max(0, i))
        self.adjustSize()
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.width() - 20, geo.bottom() - self.height() - 20)
        self.show()
        self.raise_()
        self.timer.start()

    def enterEvent(self, e):
        self.timer.stop()

    def leaveEvent(self, e):
        self.timer.start()

    def _go(self):
        self.hide()
        self.accepted.emit(self.url, self.quality.currentData())


class Bridge(QObject):
    """Moves engine/server callbacks (worker threads) onto the GUI thread."""
    task_event = Signal(str, object)
    show_window = Signal()
    added = Signal(str)


# ---------------------------------------------------------------- settings
class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.s = settings
        self.setWindowTitle(tr("settings"))
        self.setMinimumWidth(560)
        tabs = QTabWidget()

        # general
        g = QWidget()
        fg = QFormLayout(g)
        self.language = QComboBox()
        self.language.addItem("العربية", "ar")
        self.language.addItem("English", "en")
        self.language.setCurrentIndex(0 if settings.get("language") == "ar" else 1)
        self.folder = QLineEdit(settings.get("download_dir"))
        browse = QPushButton(tr("s_browse"))
        browse.clicked.connect(self._browse)
        frow = QHBoxLayout()
        frow.addWidget(self.folder, 1)
        frow.addWidget(browse)
        self.quality = QComboBox()
        for q in QUALITIES:
            self.quality.addItem(quality_label(q), q)
        self.quality.setCurrentIndex(max(0, self.quality.findData(settings.get("default_quality"))))
        self.audio_fmt = QComboBox()
        for a in ("mp3", "m4a", "opus"):
            self.audio_fmt.addItem(a.upper(), a)
        self.audio_fmt.setCurrentIndex(max(0, self.audio_fmt.findData(settings.get("audio_format"))))
        self.clipboard = QCheckBox(tr("s_clipboard"))
        self.clipboard.setChecked(bool(settings.get("clipboard_monitor")))
        self.notify = QCheckBox(tr("s_notifications"))
        self.notify.setChecked(bool(settings.get("notifications")))
        self.tray = QCheckBox(tr("s_tray"))
        self.tray.setChecked(bool(settings.get("minimize_to_tray")))
        self.autostart = QCheckBox(tr("s_autostart"))
        self.autostart.setChecked(bool(settings.get("start_with_windows")))
        fg.addRow(tr("s_language"), self.language)
        fg.addRow(tr("s_folder"), frow)
        fg.addRow(tr("s_default_quality"), self.quality)
        fg.addRow(tr("s_audio_format"), self.audio_fmt)
        fg.addRow(self.clipboard)
        fg.addRow(self.notify)
        fg.addRow(self.tray)
        fg.addRow(self.autostart)
        tabs.addTab(g, tr("s_general"))

        # speed
        sp = QWidget()
        fs = QFormLayout(sp)
        self.parallel = QSpinBox()
        self.parallel.setRange(1, 32)
        self.parallel.setValue(int(settings.get("max_parallel")))
        self.turbo = QCheckBox(tr("s_turbo"))
        self.turbo.setChecked(bool(settings.get("use_aria2")))
        self.connections = QSpinBox()
        self.connections.setRange(1, 32)
        self.connections.setValue(int(settings.get("aria2_connections")))
        self.fragments = QSpinBox()
        self.fragments.setRange(1, 32)
        self.fragments.setValue(int(settings.get("fragments")))
        self.limit = QSpinBox()
        self.limit.setRange(0, 10_000_000)
        self.limit.setSingleStep(256)
        self.limit.setValue(int(settings.get("speed_limit_kb")))
        fs.addRow(tr("s_max_parallel"), self.parallel)
        fs.addRow(self.turbo)
        fs.addRow(tr("s_connections"), self.connections)
        fs.addRow(tr("s_fragments"), self.fragments)
        fs.addRow(tr("s_speed_limit"), self.limit)
        tabs.addTab(sp, tr("s_speed"))

        # files
        fl = QWidget()
        ff = QFormLayout(fl)
        self.prefer_mp4 = QCheckBox(tr("s_prefer_mp4"))
        self.prefer_mp4.setChecked(bool(settings.get("prefer_mp4")))
        self.pl_folder = QCheckBox(tr("s_playlist_folder"))
        self.pl_folder.setChecked(bool(settings.get("playlist_subfolder")))
        self.index_prefix = QCheckBox(tr("s_index_prefix"))
        self.index_prefix.setChecked(bool(settings.get("playlist_index_prefix")))
        self.subs = QCheckBox(tr("s_subtitles"))
        self.subs.setChecked(bool(settings.get("subtitles")))
        self.sub_langs = QLineEdit(settings.get("subtitle_langs"))
        self.thumb = QCheckBox(tr("s_thumbnail"))
        self.thumb.setChecked(bool(settings.get("embed_thumbnail")))
        self.meta = QCheckBox(tr("s_metadata"))
        self.meta.setChecked(bool(settings.get("embed_metadata")))
        self.skip = QCheckBox(tr("s_skip_existing"))
        self.skip.setChecked(bool(settings.get("skip_existing")))
        for w in (self.prefer_mp4, self.pl_folder, self.index_prefix, self.subs):
            ff.addRow(w)
        ff.addRow(tr("s_sub_langs"), self.sub_langs)
        for w in (self.thumb, self.meta, self.skip):
            ff.addRow(w)
        tabs.addTab(fl, tr("s_files"))

        # advanced
        adv = QWidget()
        fa = QFormLayout(adv)
        self.cookies = QComboBox()
        self.cookies.addItem(tr("s_none"), "")
        for b in ("firefox", "chrome", "edge", "brave", "opera", "vivaldi"):
            self.cookies.addItem(b.capitalize(), b)
        self.cookies.setCurrentIndex(max(0, self.cookies.findData(settings.get("cookies_browser"))))
        self.proxy = QLineEdit(settings.get("proxy"))
        self.proxy.setPlaceholderText("http://127.0.0.1:8080  /  socks5://...")
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(int(settings.get("server_port")))
        ok = lambda p: tr("found") if p else tr("missing")  # noqa: E731
        tools = QLabel(tr("s_tools", f=ok(find_tool("ffmpeg")), n=ok(find_tool("node") or find_tool("deno"))))
        import yt_dlp.version
        engine_ver = QLabel(f"yt-dlp {yt_dlp.version.__version__}")
        engine_ver.setStyleSheet("color:#8f99b8;")
        self.update_btn = QPushButton(tr("s_update"))
        self.update_btn.clicked.connect(self._update_engine)
        fa.addRow(tr("s_cookies"), self.cookies)
        fa.addRow(tr("s_proxy"), self.proxy)
        fa.addRow(tr("s_port"), self.port)
        fa.addRow(tools)
        fa.addRow(engine_ver)
        if not FROZEN:   # inside the .exe the engine is updated by rebuilding (build.ps1)
            fa.addRow(self.update_btn)
        tabs.addTab(adv, tr("s_advanced"))

        note = QLabel(tr("s_restart_note"))
        note.setStyleSheet("color:#8f99b8;")
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText(tr("ok"))
        buttons.button(QDialogButtonBox.Save).setObjectName("Primary")
        buttons.button(QDialogButtonBox.Cancel).setText(tr("cancel"))
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(note)
        lay.addWidget(buttons)
        self.proc: QProcess | None = None

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, tr("s_folder"), self.folder.text())
        if d:
            self.folder.setText(d)

    def _update_engine(self):
        self.update_btn.setEnabled(False)
        self.update_btn.setText(tr("s_updating"))
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.finished.connect(self._update_done)
        self.proc.start(sys.executable, ["-m", "pip", "install", "-U", "yt-dlp[default]"])

    def _update_done(self, code, _status):
        out = bytes(self.proc.readAll()).decode(errors="replace")
        self.update_btn.setEnabled(True)
        self.update_btn.setText(tr("s_update"))
        if code == 0:
            QMessageBox.information(self, APP_NAME, tr("s_updated"))
        else:
            QMessageBox.warning(self, APP_NAME, tr("s_update_fail", e=out[-800:]))

    def _save(self):
        self.s.update({
            "language": self.language.currentData(),
            "download_dir": self.folder.text().strip() or self.s.get("download_dir"),
            "default_quality": self.quality.currentData(),
            "audio_format": self.audio_fmt.currentData(),
            "clipboard_monitor": self.clipboard.isChecked(),
            "notifications": self.notify.isChecked(),
            "minimize_to_tray": self.tray.isChecked(),
            "max_parallel": self.parallel.value(),
            "use_aria2": self.turbo.isChecked(),
            "aria2_connections": self.connections.value(),
            "fragments": self.fragments.value(),
            "speed_limit_kb": self.limit.value(),
            "prefer_mp4": self.prefer_mp4.isChecked(),
            "playlist_subfolder": self.pl_folder.isChecked(),
            "playlist_index_prefix": self.index_prefix.isChecked(),
            "subtitles": self.subs.isChecked(),
            "subtitle_langs": self.sub_langs.text().strip() or "ar,en",
            "embed_thumbnail": self.thumb.isChecked(),
            "embed_metadata": self.meta.isChecked(),
            "skip_existing": self.skip.isChecked(),
            "cookies_browser": self.cookies.currentData(),
            "proxy": self.proxy.text().strip(),
            "server_port": self.port.value(),
            "start_with_windows": self.autostart.isChecked(),
        })
        try:
            set_autostart(self.autostart.isChecked())
        except OSError:
            pass
        self.accept()


# ---------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, manager: DownloadManager, server_ok: bool, server_error: str | None):
        super().__init__()
        self.s = settings
        self.m = manager
        self.quitting = False
        self.items: dict[str, QTreeWidgetItem] = {}
        self.group_items: dict[str, QTreeWidgetItem] = {}
        self.icon = QIcon(make_icon(256))
        self.setWindowIcon(self.icon)
        self.setWindowTitle(f"{APP_NAME}")
        self.resize(1100, 680)
        self.bridge = Bridge()
        self.bridge.task_event.connect(self._on_task_event)
        self.bridge.show_window.connect(self.bring_to_front)
        self.bridge.added.connect(self._on_added_from_browser)
        manager.listeners.append(lambda ev, t: self.bridge.task_event.emit(ev, t))

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 8)
        root.setSpacing(12)

        # header with URL bar
        header = QFrame()
        header.setObjectName("Header")
        hl = QVBoxLayout(header)
        hl.setContentsMargins(18, 14, 18, 16)
        top = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(make_icon(40))
        title = QLabel(APP_NAME)
        title.setObjectName("Title")
        sub = QLabel(tr("app_subtitle"))
        sub.setObjectName("Subtitle")
        tcol = QVBoxLayout()
        tcol.setSpacing(0)
        tcol.addWidget(title)
        tcol.addWidget(sub)
        top.addWidget(logo)
        top.addLayout(tcol)
        top.addStretch(1)
        hl.addLayout(top)

        bar = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText(tr("paste_hint"))
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.returnPressed.connect(self._download_clicked)
        self.url_edit.setLayoutDirection(Qt.LeftToRight)
        paste = QPushButton(tr("paste"))
        paste.clicked.connect(self._paste)
        self.quality = QComboBox()
        for q in QUALITIES:
            self.quality.addItem(quality_label(q), q)
        self.quality.setCurrentIndex(max(0, self.quality.findData(settings.get("default_quality"))))
        dl = QPushButton(tr("download"))
        dl.setObjectName("Primary")
        dl.clicked.connect(self._download_clicked)
        bar.addWidget(self.url_edit, 1)
        bar.addWidget(paste)
        bar.addWidget(self.quality)
        bar.addWidget(dl)
        hl.addLayout(bar)
        root.addWidget(header)

        # missing helpers (ffmpeg / JavaScript runtime) -> banner with one-click install
        self.banner = QFrame()
        self.banner.setObjectName("Banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(10, 6, 10, 6)
        self.banner_text = QLabel()
        self.banner_text.setWordWrap(True)
        self.banner_btn = QPushButton(tr("install_tools"))
        self.banner_btn.clicked.connect(self._install_tools)
        bl.addWidget(self.banner_text, 1)
        bl.addWidget(self.banner_btn)
        root.addWidget(self.banner)
        self._tools_queue: list[str] = []
        self._update_banner()

        # toolbar
        tb = QHBoxLayout()
        for text, slot in ((tr("pause_all"), manager.pause_all), (tr("resume_all"), manager.resume_all),
                           (tr("clear_done"), manager.clear_finished),
                           (tr("open_folder"), lambda: self._open_download_dir())):
            b = QPushButton(text)
            b.clicked.connect(slot)
            tb.addWidget(b)
        tb.addStretch(1)
        tb.addWidget(QLabel(tr("parallel")))
        self.parallel = QSpinBox()
        self.parallel.setRange(1, 32)
        self.parallel.setValue(int(settings.get("max_parallel")))
        self.parallel.valueChanged.connect(manager.set_max_parallel)
        tb.addWidget(self.parallel)
        sbtn = QPushButton("⚙  " + tr("settings"))
        sbtn.clicked.connect(self._open_settings)
        tb.addWidget(sbtn)
        root.addLayout(tb)

        # list
        self.tree = QTreeWidget()
        self.tree.setColumnCount(6)
        self.tree.setHeaderLabels([tr("col_name"), tr("col_size"), tr("col_progress"),
                                   tr("col_speed"), tr("col_eta"), tr("col_status")])
        self.tree.setRootIsDecorated(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setUniformRowHeights(True)
        self.tree.setIndentation(18)
        self.tree.setItemDelegate(ProgressDelegate(self.tree))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemDoubleClicked.connect(self._double_click)
        h = self.tree.header()
        h.setSectionResizeMode(COL_NAME, QHeaderView.Stretch)
        for c, w in ((COL_SIZE, 90), (COL_PROGRESS, 170), (COL_SPEED, 100), (COL_ETA, 80), (COL_STATUS, 170)):
            h.setSectionResizeMode(c, QHeaderView.Interactive)
            self.tree.setColumnWidth(c, w)
        h.setStretchLastSection(False)

        self.empty = QLabel(tr("empty_hint"), self.tree.viewport())
        self.empty.setObjectName("Empty")
        self.empty.setAlignment(Qt.AlignCenter)
        self.tree.viewport().installEventFilter(self)
        root.addWidget(self.tree, 1)
        self.setCentralWidget(central)

        # status bar
        self.status_left = QLabel()
        self.status_right = QLabel()
        self.statusBar().addWidget(self.status_left, 1)
        self.statusBar().addPermanentWidget(self.status_right)
        if server_ok:
            self.server_label = tr("ext_connected", p=settings.get("server_port"))
        else:
            self.server_label = tr("server_fail", p=settings.get("server_port"), e=server_error)
            QTimer.singleShot(500, lambda: QMessageBox.warning(self, APP_NAME, self.server_label))

        # tray
        self.tray = QSystemTrayIcon(self.icon, self)
        menu = QMenu()
        menu.addAction(tr("tray_show"), self.bring_to_front)
        menu.addAction(tr("pause_all"), manager.pause_all)
        menu.addAction(tr("resume_all"), manager.resume_all)
        menu.addSeparator()
        menu.addAction(tr("tray_quit"), self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.bring_to_front()
                                    if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.tray.setToolTip(APP_NAME)
        self.tray.show()
        self._tray_hint_shown = False

        # clipboard watcher
        self.toast = Toast()
        self.toast.accepted.connect(lambda u, q: self.add_url(u, q))
        self._last_clip = QGuiApplication.clipboard().text().strip()
        QGuiApplication.clipboard().dataChanged.connect(self._clipboard_changed)

        self.timer = QTimer(self, interval=400, timeout=self.refresh)
        self.timer.start()
        self.refresh()

    # ------------------------------------------------------------ helper tools
    def _missing_tools(self) -> list[str]:
        missing = []
        if not self.m.ffmpeg:
            missing.append("ffmpeg")
        if not (find_tool("node") or find_tool("deno")):
            missing.append("node")
        return missing

    def _update_banner(self):
        missing = self._missing_tools()
        self.banner.setVisible(bool(missing))
        if missing:
            self.banner_text.setText(tr("missing_tools", t=" + ".join(
                {"ffmpeg": "ffmpeg", "node": "Node.js"}[m] for m in missing)))

    def _install_tools(self):
        """Install missing helpers with winget (built into Windows 10/11)."""
        ids = {"ffmpeg": "Gyan.FFmpeg", "node": "OpenJS.NodeJS.LTS"}
        self._tools_queue = [ids[m] for m in self._missing_tools()]
        if not self._tools_queue:
            return
        self.banner_btn.setEnabled(False)
        self._install_next()

    def _install_next(self):
        if not self._tools_queue:
            self.m.refresh_tools()
            self.banner_btn.setEnabled(True)
            self.banner_btn.setText(tr("install_tools"))
            self._update_banner()
            if not self._missing_tools():
                QMessageBox.information(self, APP_NAME, tr("tools_ready"))
            return
        pkg = self._tools_queue.pop(0)
        self.banner_btn.setText(tr("installing", p=pkg.split(".")[-1]))
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)

        def done(code, _st, proc=proc, pkg=pkg):
            out = bytes(proc.readAll()).decode(errors="replace")
            proc.deleteLater()
            if code != 0 and "already installed" not in out.lower():
                QMessageBox.warning(self, APP_NAME, tr("install_failed", p=pkg, e=out[-600:]))
            self._install_next()

        def failed(err):
            if err == QProcess.FailedToStart:   # winget not available on this PC
                QMessageBox.warning(self, APP_NAME, tr("no_winget"))
                self._tools_queue.clear()
                self._install_next()

        proc.finished.connect(done)
        proc.errorOccurred.connect(failed)
        proc.start("winget", ["install", "--id", pkg, "-e", "--silent",
                              "--accept-source-agreements", "--accept-package-agreements"])

    # ------------------------------------------------------------ events
    def eventFilter(self, obj, ev):
        if obj is self.tree.viewport() and ev.type() == QEvent.Resize:
            self.empty.resize(self.tree.viewport().size())
        return super().eventFilter(obj, ev)

    def closeEvent(self, e):
        if self.s.get("minimize_to_tray") and not self.quitting and QSystemTrayIcon.isSystemTrayAvailable():
            e.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self.tray.showMessage(APP_NAME, tr("tray_running"), self.icon, 4000)
                self._tray_hint_shown = True
            return
        self.quit_app()

    def quit_app(self):
        self.quitting = True
        self.timer.stop()
        self.tray.hide()
        self.m.shutdown()
        QApplication.quit()

    def bring_to_front(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------ adding
    def _paste(self):
        self.url_edit.setText(QGuiApplication.clipboard().text().strip())
        self.url_edit.setFocus()

    def _download_clicked(self):
        url = self.url_edit.text().strip()
        if not looks_like_url(url):
            QMessageBox.warning(self, APP_NAME, tr("invalid_url"))
            return
        if self.add_url(url, self.quality.currentData()):
            self.url_edit.clear()

    def add_url(self, url: str, quality: str) -> bool:
        mode = "auto"
        if is_youtube(url) and has_playlist(url) and "v=" in url:
            box = QMessageBox(self)
            box.setWindowTitle(tr("playlist_q_title"))
            box.setText(tr("playlist_q"))
            one = box.addButton(tr("only_video"), QMessageBox.AcceptRole)
            allb = box.addButton(tr("whole_playlist"), QMessageBox.AcceptRole)
            box.addButton(tr("cancel"), QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is one:
                mode = "single"
            elif box.clickedButton() is allb:
                mode = "playlist"
            else:
                return False
        self._last_clip = url
        self.m.add(url, quality=quality, mode=mode)
        self.refresh()
        return True

    def _clipboard_changed(self):
        if not self.s.get("clipboard_monitor"):
            return
        text = QGuiApplication.clipboard().text().strip()
        if not text or text == self._last_clip:
            return
        self._last_clip = text
        if not looks_like_url(text) or self.isActiveWindow():
            return
        if any(t.url == text for t in self.m.snapshot()):
            return
        if _is_supported(text):
            self.toast.popup(text, self.quality.currentData())

    def _on_added_from_browser(self, title: str):
        if self.s.get("notifications"):
            self.tray.showMessage(tr("added_title"), title[:120], self.icon, 2500)

    def _on_task_event(self, event: str, task: Task):
        if not self.s.get("notifications"):
            return
        if event == "finished" and task.status == S.DONE and not task.group_id:
            self.tray.showMessage(tr("finished_title"), task.title, self.icon, 4000)
        elif event == "failed":
            self.tray.showMessage(tr("failed_title"), f"{task.title}\n{task.error or ''}"[:200],
                                  QSystemTrayIcon.Warning, 5000)
        elif event == "finished" and task.group_id:
            siblings = [t for t in self.m.snapshot() if t.group_id == task.group_id]
            if siblings and all(t.status in FINISHED or t.status == S.ERROR for t in siblings):
                self.tray.showMessage(tr("finished_title"),
                                      f"{task.group_title} — {tr('items', n=len(siblings))}", self.icon, 5000)

    # ------------------------------------------------------------ refresh
    def refresh(self):
        tasks = self.m.snapshot()
        alive = set()
        groups: dict[str, list[Task]] = {}
        for t in tasks:
            alive.add(t.id)
            parent = None
            if t.group_id:
                groups.setdefault(t.group_id, []).append(t)
                parent = self.group_items.get(t.group_id)
                if parent is None:
                    parent = QTreeWidgetItem(self.tree)
                    parent.setData(0, ROLE_ID, t.group_id)
                    parent.setData(0, ROLE_KIND, "group")
                    parent.setExpanded(False)
                    f = parent.font(0)
                    f.setBold(True)
                    parent.setFont(0, f)
                    self.group_items[t.group_id] = parent
            item = self.items.get(t.id)
            if item is None:
                item = QTreeWidgetItem(parent) if parent else QTreeWidgetItem(self.tree)
                item.setData(0, ROLE_ID, t.id)
                item.setData(0, ROLE_KIND, "task")
                self.items[t.id] = item
            self._fill(item, t)

        for tid in [k for k in self.items if k not in alive]:
            it = self.items.pop(tid)
            (it.parent() or self.tree.invisibleRootItem()).removeChild(it)
        for gid in list(self.group_items):
            if gid not in groups:
                it = self.group_items.pop(gid)
                self.tree.invisibleRootItem().removeChild(it)
            else:
                self._fill_group(self.group_items[gid], groups[gid])

        self.empty.setVisible(not tasks)
        active = sum(1 for t in tasks if t.status in ACTIVE)
        queued = sum(1 for t in tasks if t.status == S.QUEUED)
        done = sum(1 for t in tasks if t.status in (S.DONE, S.SKIPPED))
        speed = self.m.total_speed()
        self.status_left.setText(tr("active_count", a=active, q=queued, d=done) + "    ·    " + self.server_label)
        self.status_right.setText(tr("total_speed", s=human_speed(speed) or "0 B/s"))
        self.tray.setToolTip(f"{APP_NAME} — {active} ↓ {human_speed(speed)}")

    def _status_text(self, t: Task) -> str:
        text = tr("st_" + t.status)
        if t.stage and t.status in (S.DOWNLOADING, S.PROCESSING):
            key = "stage_" + t.stage
            stage = tr(key) if tr(key) != key else t.stage
            stage = stage.replace("video", tr("w_video")).replace("audio", tr("w_audio"))
            text += f" · {stage}"
        if t.status == S.ERROR and t.error:
            text += f": {t.error}"
        return text

    def _fill(self, item: QTreeWidgetItem, t: Task):
        name = t.title
        if t.group_id and t.index:
            name = f"{int(t.index):03d}. {name}"
        if t.quality == "audio":
            name = "♪ " + name
        item.setText(COL_NAME, bidi(name))
        item.setToolTip(COL_NAME, f"{t.title}\n{t.url}" + (f"\n{t.filepath}" if t.filepath else ""))
        item.setText(COL_SIZE, human_size(t.total))
        item.setData(COL_PROGRESS, ROLE_PROGRESS, t.progress)
        item.setData(COL_PROGRESS, ROLE_STATUS, t.status)
        item.setText(COL_SPEED, human_speed(t.speed) if t.status == S.DOWNLOADING else "")
        item.setText(COL_ETA, human_eta(t.eta) if t.status == S.DOWNLOADING else "")
        st = self._status_text(t)
        item.setText(COL_STATUS, st)
        item.setToolTip(COL_STATUS, st)
        item.setForeground(COL_STATUS, QBrush(QColor(STATUS_COLORS.get(t.status, "#e6e9f2"))))

    def _fill_group(self, item: QTreeWidgetItem, tasks: list[Task]):
        n = len(tasks)
        done = sum(1 for t in tasks if t.status in (S.DONE, S.SKIPPED))
        active = [t for t in tasks if t.status in ACTIVE]
        errors = sum(1 for t in tasks if t.status == S.ERROR)
        prog = sum(t.progress for t in tasks) / n if n else 0
        speed = sum(t.speed or 0 for t in tasks if t.status == S.DOWNLOADING)
        total = sum(t.total or 0 for t in tasks)
        item.setText(COL_NAME, f"📁 {bidi(tasks[0].group_title or '')}  ({tr('items', n=n)})")
        item.setText(COL_SIZE, human_size(total))
        if active:
            status = S.DOWNLOADING
        elif done == n:
            status = S.DONE
        elif errors and errors + done == n:
            status = S.ERROR
        elif any(t.status == S.QUEUED for t in tasks):
            status = S.QUEUED
        elif any(t.status == S.PAUSED for t in tasks):
            status = S.PAUSED
        else:
            status = S.DONE
        item.setData(COL_PROGRESS, ROLE_PROGRESS, prog)
        item.setData(COL_PROGRESS, ROLE_STATUS, status)
        item.setText(COL_SPEED, human_speed(speed))
        remaining = sum(max(0, (t.total or 0) - (t.downloaded or 0)) for t in tasks if t.status not in FINISHED)
        item.setText(COL_ETA, human_eta(int(remaining / speed)) if speed > 0 and remaining else "")
        txt = f"{done}/{n} · {tr('st_' + status)}"
        if errors:
            txt += f" · {errors} {tr('st_error')}"
        item.setText(COL_STATUS, txt)
        item.setForeground(COL_STATUS, QBrush(QColor(STATUS_COLORS.get(status, "#e6e9f2"))))

    # ------------------------------------------------------------ actions
    def _selected_task_ids(self) -> list[str]:
        ids: list[str] = []
        for it in self.tree.selectedItems():
            if it.data(0, ROLE_KIND) == "group":
                for i in range(it.childCount()):
                    ids.append(it.child(i).data(0, ROLE_ID))
            else:
                ids.append(it.data(0, ROLE_ID))
        return list(dict.fromkeys(ids))

    def _context_menu(self, pos):
        ids = self._selected_task_ids()
        if not ids:
            return
        tasks = [self.m.tasks[i] for i in ids if i in self.m.tasks]
        if not tasks:
            return
        menu = QMenu(self)
        statuses = {t.status for t in tasks}
        if statuses & (ACTIVE | {S.QUEUED}):
            menu.addAction(tr("m_pause"), lambda: [self.m.pause(i) for i in ids])
        if statuses & {S.PAUSED}:
            menu.addAction(tr("m_resume"), lambda: [self.m.resume(i) for i in ids])
        if statuses & {S.ERROR, S.CANCELED}:
            menu.addAction(tr("m_retry"), lambda: [self.m.retry(i) for i in ids])
        if statuses & (ACTIVE | {S.QUEUED, S.PAUSED}):
            menu.addAction(tr("m_cancel"), lambda: [self.m.cancel(i) for i in ids])
        menu.addSeparator()
        if len(tasks) == 1:
            t = tasks[0]
            if t.filepath and os.path.exists(t.filepath):
                menu.addAction(tr("m_open_file"), lambda: open_path(t.filepath))
                menu.addAction(tr("m_show_folder"), lambda: reveal_path(t.filepath))
            else:
                menu.addAction(tr("m_show_folder"), lambda: open_path(t.out_dir) if os.path.isdir(t.out_dir) else None)
            menu.addAction(tr("m_copy_link"), lambda: QGuiApplication.clipboard().setText(t.url))
            if t.error:
                menu.addAction(tr("m_copy_error"), lambda: QGuiApplication.clipboard().setText(t.error))
        menu.addSeparator()
        menu.addAction(tr("m_remove"), lambda: [self.m.remove(i) for i in ids])
        if any(t.filepath for t in tasks):
            menu.addAction(tr("m_remove_file"), lambda: [self.m.remove(i, delete_file=True) for i in ids])
        menu.exec(self.tree.viewport().mapToGlobal(pos))
        self.refresh()

    def _double_click(self, item, _col):
        if item.data(0, ROLE_KIND) != "task":
            return
        t = self.m.tasks.get(item.data(0, ROLE_ID))
        if t and t.filepath and os.path.exists(t.filepath):
            open_path(t.filepath)

    def _open_download_dir(self):
        d = self.s.get("download_dir")
        os.makedirs(d, exist_ok=True)
        open_path(d)

    def _open_settings(self):
        dlg = SettingsDialog(self.s, self)
        if dlg.exec():
            self.parallel.blockSignals(True)
            self.parallel.setValue(int(self.s.get("max_parallel")))
            self.parallel.blockSignals(False)
            self.quality.setCurrentIndex(max(0, self.quality.findData(self.s.get("default_quality"))))
            with self.m.lock:
                self.m.cond.notify_all()


_extractors = None


def _is_supported(url: str) -> bool:
    """True if a dedicated yt-dlp extractor (not the generic one) handles this URL."""
    global _extractors
    if _extractors is None:
        from yt_dlp.extractor import gen_extractor_classes
        _extractors = [ie for ie in gen_extractor_classes() if ie.ie_key() != "Generic"]
    for ie in _extractors:
        try:
            if ie.suitable(url):
                return True
        except Exception:
            continue
    return False
