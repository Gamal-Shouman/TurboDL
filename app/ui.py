"""PySide6 desktop interface (TurboDL "Signal" design)."""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QEvent, QObject, QProcess, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox,
                               QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QListView, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QSpinBox, QSystemTrayIcon, QTabWidget,
                               QVBoxLayout, QWidget)

from . import APP_NAME, theme
from .config import FROZEN, Settings, find_tool, set_autostart
from .engine import (ACTIVE, FINISHED, QUALITIES, DownloadManager, S, Task, has_playlist,
                     is_youtube, looks_like_url)
from .i18n import tr
from .theme import icon, make_icon
from .widgets import (DownloadDelegate, DownloadModel, ThumbCache, human_speed, quality_label)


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


def apply_theme(app: QApplication, settings: Settings) -> None:
    theme.apply(settings.get("theme"))
    theme.load_fonts()
    theme.clear_icon_cache()
    app.setFont(theme.font(10))
    app.setStyleSheet(theme.stylesheet())


# ---------------------------------------------------------------- small widgets
class Toast(QFrame):
    """Corner popup when a video link is copied."""
    accepted = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.url = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(8)
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(make_icon(64).scaled(26, 26, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.title = QLabel(tr("clip_detect"))
        self.title.setStyleSheet("font-weight:700; font-size:11pt;")
        head.addWidget(logo)
        head.addWidget(self.title, 1)
        self.link = QLabel()
        self.link.setObjectName("Muted")
        self.link.setMaximumWidth(380)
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
        lay.addLayout(head)
        lay.addWidget(self.link)
        lay.addLayout(row)
        self.timer = QTimer(self, singleShot=True, interval=10000, timeout=self.hide)

    def popup(self, url: str, default_quality: str):
        self.url = url
        self.link.setText(self.fontMetrics().elidedText(url, Qt.ElideMiddle, 360))
        self.quality.setCurrentIndex(max(0, self.quality.findData(default_quality)))
        self.adjustSize()
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.width() - 24, geo.bottom() - self.height() - 24)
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


def icon_button(name: str, tip: str, slot, size: int = 20) -> QPushButton:
    b = QPushButton()
    b.setObjectName("Icon")
    b.setIcon(icon(name, size=size))
    b.setIconSize(QSize(size, size))
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(slot)
    return b


# ---------------------------------------------------------------- settings
class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.s = settings
        self.setWindowTitle(tr("settings"))
        self.setMinimumWidth(600)
        tabs = QTabWidget()

        def form(w):
            f = QFormLayout(w)
            f.setContentsMargins(20, 18, 20, 18)
            f.setVerticalSpacing(12)
            f.setHorizontalSpacing(18)
            return f

        g = QWidget()
        fg = form(g)
        self.language = QComboBox()
        self.language.addItem("العربية", "ar")
        self.language.addItem("English", "en")
        self.language.setCurrentIndex(0 if settings.get("language") == "ar" else 1)
        self.theme_box = QComboBox()
        self.theme_box.addItem(tr("s_theme_dark"), "dark")
        self.theme_box.addItem(tr("s_theme_light"), "light")
        self.theme_box.setCurrentIndex(max(0, self.theme_box.findData(settings.get("theme"))))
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
        fg.addRow(tr("s_theme"), self.theme_box)
        fg.addRow(tr("s_folder"), frow)
        fg.addRow(tr("s_default_quality"), self.quality)
        fg.addRow(tr("s_audio_format"), self.audio_fmt)
        for w in (self.clipboard, self.notify, self.tray, self.autostart):
            fg.addRow(w)
        tabs.addTab(g, tr("s_general"))

        sp = QWidget()
        fs = form(sp)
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

        fl = QWidget()
        ff = form(fl)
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

        adv = QWidget()
        fa = form(adv)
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
        engine_ver.setObjectName("Muted")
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
        note.setObjectName("Muted")
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText(tr("ok"))
        buttons.button(QDialogButtonBox.Save).setObjectName("Primary")
        buttons.button(QDialogButtonBox.Cancel).setText(tr("cancel"))
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 16)
        lay.setSpacing(12)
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
            "theme": self.theme_box.currentData(),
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
        self.icon = QIcon(make_icon(256))
        self.setWindowIcon(self.icon)
        self.setWindowTitle(APP_NAME)
        self.resize(1160, 740)
        self.setMinimumSize(860, 520)
        self.bridge = Bridge()
        self.bridge.task_event.connect(self._on_task_event)
        self.bridge.show_window.connect(self.bring_to_front)
        self.bridge.added.connect(self._on_added_from_browser)
        manager.listeners.append(lambda ev, t: self.bridge.task_event.emit(ev, t))

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(20, 18, 20, 10)
        root.setSpacing(14)

        # ---- header: identity, live speed, link field
        header = QFrame()
        header.setObjectName("Header")
        hl = QVBoxLayout(header)
        hl.setContentsMargins(22, 18, 22, 20)
        hl.setSpacing(16)
        top = QHBoxLayout()
        top.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(make_icon(96).scaled(42, 42, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        word = QLabel(APP_NAME)
        word.setObjectName("Wordmark")
        tag = QLabel(tr("app_subtitle"))
        tag.setObjectName("Tagline")
        tcol = QVBoxLayout()
        tcol.setSpacing(0)
        tcol.addWidget(word)
        tcol.addWidget(tag)
        top.addWidget(logo)
        top.addLayout(tcol)
        top.addStretch(1)
        scol = QVBoxLayout()
        scol.setSpacing(0)
        self.speed_value = QLabel("0")
        self.speed_value.setObjectName("SpeedValue")
        self.speed_value.setAlignment(Qt.AlignVCenter | Qt.AlignTrailing)
        self.speed_label = QLabel(tr("speed_now"))
        self.speed_label.setObjectName("SpeedLabel")
        self.speed_label.setAlignment(Qt.AlignVCenter | Qt.AlignTrailing)
        scol.addWidget(self.speed_value)
        scol.addWidget(self.speed_label)
        top.addLayout(scol)
        top.addSpacing(10)
        top.addWidget(icon_button("settings", tr("settings"), self._open_settings, 22))
        hl.addLayout(top)

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.url_edit = QLineEdit()
        self.url_edit.setObjectName("UrlField")
        self.url_edit.setPlaceholderText(tr("paste_hint"))
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.returnPressed.connect(self._download_clicked)
        self.url_edit.addAction(icon("link", theme.T["muted"]), QLineEdit.LeadingPosition)
        paste_act = QAction(icon("paste", theme.T["text"]), tr("paste"), self.url_edit)
        paste_act.setToolTip(tr("paste"))
        paste_act.triggered.connect(self._paste)
        self.url_edit.addAction(paste_act, QLineEdit.TrailingPosition)
        self.quality = QComboBox()
        self.quality.setObjectName("QualityBox")
        for q in QUALITIES:
            self.quality.addItem(icon("music" if q == "audio" else "film", theme.T["muted"], 16), quality_label(q), q)
        self.quality.setCurrentIndex(max(0, self.quality.findData(settings.get("default_quality"))))
        dl = QPushButton(tr("download"))
        dl.setObjectName("Primary")
        dl.setIcon(icon("download", theme.T["on_accent"], 18))
        dl.setCursor(Qt.PointingHandCursor)
        dl.clicked.connect(self._download_clicked)
        bar.addWidget(self.url_edit, 1)
        bar.addWidget(self.quality)
        bar.addWidget(dl)
        hl.addLayout(bar)
        root.addWidget(header)

        # ---- missing helpers banner (ffmpeg / Node.js) with one-click install
        self.banner = QFrame()
        self.banner.setObjectName("Banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 8, 10, 8)
        self.banner_text = QLabel()
        self.banner_text.setObjectName("BannerText")
        self.banner_text.setWordWrap(True)
        self.banner_btn = QPushButton(tr("install_tools"))
        self.banner_btn.setObjectName("Primary")
        self.banner_btn.clicked.connect(self._install_tools)
        bl.addWidget(self.banner_text, 1)
        bl.addWidget(self.banner_btn)
        root.addWidget(self.banner)
        self._tools_queue: list[str] = []
        self._update_banner()

        # ---- filters + list actions
        tb = QHBoxLayout()
        tb.setSpacing(6)
        fbar = QFrame()
        fbar.setObjectName("FilterBar")
        fl = QHBoxLayout(fbar)
        fl.setContentsMargins(4, 4, 4, 4)
        fl.setSpacing(2)
        self.filter_group = QButtonGroup(self)
        self.filter_buttons: dict[str, QPushButton] = {}
        for key in ("all", "active", "done", "failed"):
            b = QPushButton()
            b.setObjectName("Filter")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=key: self._set_filter(k))
            self.filter_group.addButton(b)
            self.filter_buttons[key] = b
            fl.addWidget(b)
        self.filter_buttons["all"].setChecked(True)
        tb.addWidget(fbar)
        tb.addStretch(1)
        par_label = QLabel(tr("parallel_label"))
        par_label.setObjectName("Muted")
        self.parallel = QSpinBox()
        self.parallel.setRange(1, 32)
        self.parallel.setValue(int(settings.get("max_parallel")))
        self.parallel.setToolTip(tr("s_max_parallel"))
        self.parallel.valueChanged.connect(manager.set_max_parallel)
        tb.addWidget(par_label)
        tb.addWidget(self.parallel)
        tb.addSpacing(10)
        tb.addWidget(icon_button("pause_all", tr("pause_all"), manager.pause_all))
        tb.addWidget(icon_button("resume_all", tr("resume_all"), manager.resume_all))
        tb.addWidget(icon_button("clear", tr("clear_done"), manager.clear_finished))
        tb.addWidget(icon_button("folder", tr("open_folder"), self._open_download_dir))
        root.addLayout(tb)

        # ---- the list
        self.thumbs = ThumbCache(self)
        self.model = DownloadModel(self)
        self.view = QListView()
        self.view.setObjectName("Downloads")
        self.view.setModel(self.model)
        self.view.setMouseTracking(True)
        self.view.setUniformItemSizes(True)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._context_menu)
        self.view.doubleClicked.connect(self._double_click)
        self.delegate = DownloadDelegate(self.model, self.thumbs, self.view)
        self.delegate.action.connect(self._row_action)
        self.view.setItemDelegate(self.delegate)
        self.thumbs.updated.connect(self.view.viewport().update)
        self.view.viewport().installEventFilter(self)

        self.empty = QWidget(self.view.viewport())
        self.empty.setObjectName("Empty")
        el = QVBoxLayout(self.empty)
        el.setAlignment(Qt.AlignCenter)
        el.setSpacing(8)
        eicon = QLabel()
        eicon.setPixmap(theme.svg_icon_pixmap("download", theme.T["accent"], 44))
        eicon.setAlignment(Qt.AlignCenter)
        self.empty_title = QLabel(tr("empty_title"))
        self.empty_title.setObjectName("EmptyTitle")
        self.empty_title.setAlignment(Qt.AlignCenter)
        self.empty_text = QLabel(tr("empty_text"))
        self.empty_text.setObjectName("EmptyText")
        self.empty_text.setAlignment(Qt.AlignCenter)
        self.empty_text.setWordWrap(True)
        self.empty_text.setMaximumWidth(460)
        el.addWidget(eicon)
        el.addWidget(self.empty_title)
        el.addWidget(self.empty_text, 0, Qt.AlignCenter)
        root.addWidget(self.view, 1)
        self.setCentralWidget(central)

        # ---- status bar
        self.status_left = QLabel()
        self.status_right = QLabel()
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().addWidget(self.status_left, 1)
        self.statusBar().addPermanentWidget(self.status_right)
        if server_ok:
            self.server_label = tr("ext_connected", p=settings.get("server_port"))
        else:
            self.server_label = tr("server_fail", p=settings.get("server_port"), e=server_error)
            QTimer.singleShot(500, lambda: QMessageBox.warning(self, APP_NAME, self.server_label))

        # ---- tray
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

        # ---- clipboard watcher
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

    # ------------------------------------------------------------ window events
    def eventFilter(self, obj, ev):
        if obj is self.view.viewport() and ev.type() == QEvent.Resize:
            self.empty.resize(self.view.viewport().size())
        if obj is self.view.viewport() and ev.type() == QEvent.Leave:
            self.delegate.hover = (-1, None)
            self.view.viewport().update()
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
                                      f"{task.group_title}\n{tr('items', n=len(siblings))}", self.icon, 5000)

    # ------------------------------------------------------------ list
    def _set_filter(self, key: str):
        self.model.filter = key
        self.refresh()

    def refresh(self):
        tasks = self.m.snapshot()
        self.model.refresh(tasks)
        for key, b in self.filter_buttons.items():
            n = self.model.counts.get(key, 0)
            b.setText(f"{tr('f_' + key)}  {n}" if n else tr("f_" + key))
        self.empty.setVisible(not self.model.rows)
        if tasks and not self.model.rows:
            self.empty_title.setText(tr("empty_filter"))
            self.empty_text.setText("")
        else:
            self.empty_title.setText(tr("empty_title"))
            self.empty_text.setText(tr("empty_text"))
        speed = self.m.total_speed()
        active = sum(1 for t in tasks if t.status in ACTIVE)
        self.speed_value.setText(human_speed(speed) if speed else "‎0 B/s‎")
        self.speed_label.setText(tr("speed_now_n", n=active) if active else tr("speed_now"))
        queued = sum(1 for t in tasks if t.status == S.QUEUED)
        self.status_left.setText(self.server_label)
        self.status_right.setText(tr("queued_n", n=queued) if queued else "")
        self.tray.setToolTip(f"{APP_NAME}\n{human_speed(speed)}" if speed else APP_NAME)

    def _row_action(self, kind: str, key: str, act: str):
        if kind == "group":
            if act == "toggle":
                self.model.toggle(key)
            else:
                ids = [t.id for t in self.model.groups.get(key, [])]
                for i in ids:
                    (self.m.pause if act == "pause" else self.m.resume)(i)
            self.refresh()
            return
        t = self.m.tasks.get(key)
        if not t:
            return
        if act == "pause":
            self.m.pause(key)
        elif act == "resume":
            self.m.resume(key)
        elif act == "cancel":
            self.m.cancel(key)
        elif act == "retry":
            self.m.retry(key)
        elif act == "remove":
            self.m.remove(key)
        elif act == "open" and t.filepath and os.path.exists(t.filepath):
            open_path(t.filepath)
        elif act == "folder":
            reveal_path(t.filepath) if t.filepath else open_path(t.out_dir)
        self.refresh()

    def _selected_task_ids(self) -> list[str]:
        ids: list[str] = []
        for idx in self.view.selectionModel().selectedIndexes():
            kind, key = self.model.rows[idx.row()]
            if kind == "group":
                ids += [t.id for t in self.model.groups.get(key, [])]
            else:
                ids.append(key)
        return list(dict.fromkeys(ids))

    def _context_menu(self, pos):
        idx = self.view.indexAt(pos)
        if idx.isValid() and not self.view.selectionModel().isSelected(idx):
            self.view.selectionModel().select(idx, self.view.selectionModel().ClearAndSelect)
        ids = self._selected_task_ids()
        tasks = [self.m.tasks[i] for i in ids if i in self.m.tasks]
        if not tasks:
            return
        menu = QMenu(self)
        statuses = {t.status for t in tasks}
        if statuses & (ACTIVE | {S.QUEUED}):
            menu.addAction(icon("pause"), tr("m_pause"), lambda: [self.m.pause(i) for i in ids])
        if statuses & {S.PAUSED}:
            menu.addAction(icon("play"), tr("m_resume"), lambda: [self.m.resume(i) for i in ids])
        if statuses & {S.ERROR, S.CANCELED}:
            menu.addAction(icon("retry"), tr("m_retry"), lambda: [self.m.retry(i) for i in ids])
        if statuses & (ACTIVE | {S.QUEUED, S.PAUSED}):
            menu.addAction(icon("close"), tr("m_cancel"), lambda: [self.m.cancel(i) for i in ids])
        menu.addSeparator()
        if len(tasks) == 1:
            t = tasks[0]
            if t.filepath and os.path.exists(t.filepath):
                menu.addAction(icon("play"), tr("m_open_file"), lambda: open_path(t.filepath))
                menu.addAction(icon("folder"), tr("m_show_folder"), lambda: reveal_path(t.filepath))
            elif os.path.isdir(t.out_dir):
                menu.addAction(icon("folder"), tr("m_show_folder"), lambda: open_path(t.out_dir))
            menu.addAction(icon("link"), tr("m_copy_link"), lambda: QGuiApplication.clipboard().setText(t.url))
            if t.error:
                menu.addAction(tr("m_copy_error"), lambda: QGuiApplication.clipboard().setText(t.error))
        menu.addSeparator()
        menu.addAction(icon("clear"), tr("m_remove"), lambda: [self.m.remove(i) for i in ids])
        if any(t.filepath for t in tasks):
            menu.addAction(tr("m_remove_file"), lambda: [self.m.remove(i, delete_file=True) for i in ids])
        menu.exec(self.view.viewport().mapToGlobal(pos))
        self.refresh()

    def _double_click(self, index):
        kind, obj = self.model.entry(index.row())
        if kind in ("task", "child") and obj and obj.filepath and os.path.exists(obj.filepath):
            open_path(obj.filepath)

    def _open_download_dir(self):
        d = self.s.get("download_dir")
        os.makedirs(d, exist_ok=True)
        open_path(d)

    def _open_settings(self):
        old_theme = self.s.get("theme")
        dlg = SettingsDialog(self.s, self)
        if dlg.exec():
            self.parallel.blockSignals(True)
            self.parallel.setValue(int(self.s.get("max_parallel")))
            self.parallel.blockSignals(False)
            self.quality.setCurrentIndex(max(0, self.quality.findData(self.s.get("default_quality"))))
            if self.s.get("theme") != old_theme:
                apply_theme(QApplication.instance(), self.s)
                self.view.viewport().update()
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
