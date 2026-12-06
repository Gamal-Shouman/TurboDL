"""TurboDL "Signal" design system: color tokens, type, icons and the app logo.

Petrol base + amber "speed" accent. One typeface (Readex Pro) for Arabic and Latin.
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .config import RESOURCE_DIR

DARK = {
    "bg": "#0B3236",        # window
    "surface": "#0F3E43",   # header, list
    "raised": "#145057",    # inputs, hover
    "line": "#1F5D64",
    "track": "#0A2B2F",     # empty progress
    "text": "#E8F1EF",
    "muted": "#93B5B1",
    "accent": "#FFB627",    # speed / primary action
    "accent_hover": "#FFC550",
    "on_accent": "#1F1600",
    "ok": "#5FD3A5",
    "err": "#FF6B5B",
    "paused": "#C9A45A",
    "select": "#1B5A61",
}

LIGHT = {
    "bg": "#EAF1EF",
    "surface": "#FFFFFF",
    "raised": "#E1EBE9",
    "line": "#D2E0DD",
    "track": "#DCE7E5",
    "text": "#0D3B40",
    "muted": "#5B7C78",
    "accent": "#FFB627",
    "accent_hover": "#FFC550",
    "on_accent": "#2A1C00",
    "ok": "#1F9E6E",
    "err": "#D9483B",
    "paused": "#B08A3A",
    "select": "#D5E8E5",
}

T: dict = dict(DARK)   # active tokens (mutated by apply())
FONT_FAMILY = "Segoe UI"


def apply(name: str) -> None:
    T.clear()
    T.update(LIGHT if name == "light" else DARK)


def load_fonts() -> str:
    """Register the bundled Readex Pro font; returns the family to use."""
    global FONT_FAMILY
    path = RESOURCE_DIR / "assets" / "fonts" / "ReadexPro.ttf"
    if path.exists():
        fid = QFontDatabase.addApplicationFont(str(path))
        fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        if fams:
            FONT_FAMILY = fams[0]
    return FONT_FAMILY


def font(size: float = 10, weight: QFont.Weight = QFont.Normal) -> QFont:
    f = QFont(FONT_FAMILY)
    f.setPointSizeF(size)
    f.setWeight(weight)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def stylesheet() -> str:
    t = T
    arrow = (RESOURCE_DIR / "assets").as_posix()
    return f"""
* {{ font-family: '{FONT_FAMILY}'; font-size: 10pt; color: {t['text']}; }}
QMainWindow, QDialog {{ background: {t['bg']}; }}
QToolTip {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['line']}; padding: 6px 8px; border-radius: 6px; }}
#Header {{ background: {t['surface']}; border-radius: 18px; }}
#Wordmark {{ font-size: 17pt; font-weight: 700; }}
#Tagline {{ color: {t['muted']}; font-size: 9.5pt; }}
#SpeedValue {{ font-size: 20pt; font-weight: 700; color: {t['accent']}; }}
#SpeedLabel {{ color: {t['muted']}; font-size: 9pt; }}
QLineEdit, QComboBox, QSpinBox {{ background: {t['raised']}; border: 1px solid transparent; border-radius: 12px; padding: 8px 12px; selection-background-color: {t['accent']}; selection-color: {t['on_accent']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 1px solid {t['accent']}; }}
QLineEdit#UrlField {{ font-size: 11pt; padding: 11px 12px; border-radius: 14px; }}
QComboBox#QualityBox {{ padding: 11px 12px; border-radius: 14px; min-width: 120px; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url({arrow}/arrow-down.svg); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['line']}; border-radius: 10px; padding: 4px; selection-background-color: {t['select']}; outline: 0; }}
QSpinBox {{ min-width: 58px; padding: 6px 8px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 18px; border: none; background: transparent; }}
QSpinBox::up-arrow {{ image: url({arrow}/arrow-up.svg); width: 10px; height: 10px; }}
QSpinBox::down-arrow {{ image: url({arrow}/arrow-down.svg); width: 10px; height: 10px; }}
QPushButton {{ background: {t['raised']}; border: none; border-radius: 12px; padding: 8px 16px; }}
QPushButton:hover {{ background: {t['line']}; }}
QPushButton:disabled {{ color: {t['muted']}; }}
QPushButton#Primary {{ background: {t['accent']}; color: {t['on_accent']}; font-weight: 700; padding: 11px 26px; border-radius: 14px; }}
QPushButton#Primary:hover {{ background: {t['accent_hover']}; }}
QPushButton#Icon {{ background: transparent; padding: 7px; border-radius: 10px; }}
QPushButton#Icon:hover {{ background: {t['raised']}; }}
QPushButton#Filter {{ background: transparent; color: {t['muted']}; padding: 7px 14px; border-radius: 10px; }}
QPushButton#Filter:hover {{ color: {t['text']}; }}
QPushButton#Filter:checked {{ background: {t['surface']}; color: {t['text']}; font-weight: 600; }}
#FilterBar {{ background: {t['raised']}; border-radius: 13px; }}
QListView#Downloads {{ background: {t['surface']}; border: none; border-radius: 18px; padding: 6px; outline: 0; }}
#Empty {{ background: transparent; }}
#EmptyTitle {{ font-size: 13pt; font-weight: 600; }}
#EmptyText {{ color: {t['muted']}; }}
#Banner {{ background: {t['raised']}; border-radius: 12px; }}
#BannerText {{ color: {t['text']}; }}
#Muted {{ color: {t['muted']}; }}
QStatusBar {{ background: {t['bg']}; padding: 0 22px 4px 22px; }}
QStatusBar QLabel {{ color: {t['muted']}; font-size: 9pt; padding: 0 4px; }}
QStatusBar::item {{ border: none; }}
QMenu {{ background: {t['surface']}; border: 1px solid {t['line']}; border-radius: 10px; padding: 5px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 7px; }}
QMenu::item:selected {{ background: {t['select']}; }}
QMenu::separator {{ height: 1px; background: {t['line']}; margin: 4px 8px; }}
QTabWidget::pane {{ border: none; background: {t['surface']}; border-radius: 14px; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {t['muted']}; padding: 9px 16px; margin: 0 2px; border-radius: 10px; }}
QTabBar::tab:selected {{ background: {t['surface']}; color: {t['text']}; font-weight: 600; }}
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1.5px solid {t['line']}; border-radius: 5px; background: {t['raised']}; }}
QCheckBox::indicator:hover {{ border-color: {t['accent']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url({arrow}/check-dark.svg); }}
#Toast {{ background: {t['surface']}; border: 1px solid {t['line']}; border-radius: 16px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 6px 2px; }}
QScrollBar::handle:vertical {{ background: {t['line']}; border-radius: 3px; min-height: 40px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QMessageBox {{ background: {t['bg']}; }}
"""


# ---------------------------------------------------------------- icons
# 24x24 line icons; {c} is replaced by the color. Filled ones use fill instead of stroke.
_ICONS = {
    "link": '<path d="M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1.1 1.1"/><path d="M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1.1-1.1"/>',
    "paste": '<rect x="8" y="3" width="8" height="4" rx="1.2"/><path d="M16 5h2a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2"/>',
    "pause": 'F<rect x="6.5" y="5" width="4" height="14" rx="1.3"/><rect x="13.5" y="5" width="4" height="14" rx="1.3"/>',
    "play": 'F<path d="M8 5.8v12.4a1 1 0 0 0 1.5.86l10-6.2a1 1 0 0 0 0-1.72l-10-6.2A1 1 0 0 0 8 5.8z"/>',
    "close": '<path d="M7 7l10 10M17 7L7 17"/>',
    "retry": '<path d="M20 12a8 8 0 1 1-2.34-5.66"/><path d="M20 4.5v5h-5"/>',
    "folder": '<path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2.2h7a2 2 0 0 1 2 2v7.8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    "settings": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2.2"/><circle cx="9" cy="17" r="2.2"/>',
    "clear": '<path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l.8 11.2a2 2 0 0 0 2 1.8h5.4a2 2 0 0 0 2-1.8L17.5 7"/>',
    "chevron": '<path d="M7 10l5 5 5-5"/>',
    "download": '<path d="M12 4v10.5M7.5 10.5L12 15l4.5-4.5M5 19.5h14"/>',
    "music": '<path d="M9 17.5V6.5l10-2v11"/><circle cx="6.5" cy="17.5" r="2.5"/><circle cx="16.5" cy="15.5" r="2.5"/>',
    "check": '<path d="M5.5 12.5l4 4 9-9"/>',
    "playlist": '<path d="M4 6.5h12M4 12h12M4 17.5h7"/><path d="M16 15v6l4.5-3z"/>',
    "pause_all": 'F<rect x="6.5" y="5" width="4" height="14" rx="1.3"/><rect x="13.5" y="5" width="4" height="14" rx="1.3"/>',
    "resume_all": 'F<path d="M8 5.8v12.4a1 1 0 0 0 1.5.86l10-6.2a1 1 0 0 0 0-1.72l-10-6.2A1 1 0 0 0 8 5.8z"/>',
    "film": '<rect x="3.5" y="5" width="17" height="14" rx="2"/><path d="M10 9.5v5l4-2.5z"/>',
}


def svg_icon_pixmap(name: str, color: str, size: int = 20, dpr: float = 2.0) -> QPixmap:
    body = _ICONS.get(name, "")
    filled = body.startswith("F")
    if filled:
        body = body[1:]
        attrs = f'fill="{color}" stroke="none"'
    else:
        attrs = f'fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"'
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" {attrs}>{body}</svg>'
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


_icon_cache: dict = {}


def icon(name: str, color: str | None = None, size: int = 20) -> QIcon:
    color = color or T["text"]
    key = (name, color, size)
    if key not in _icon_cache:
        _icon_cache[key] = QIcon(svg_icon_pixmap(name, color, size))
    return _icon_cache[key]


def clear_icon_cache() -> None:
    _icon_cache.clear()


# ---------------------------------------------------------------- logo
def make_icon(size: int = 256) -> QPixmap:
    """App logo: amber tile, petrol arrow built from three stacked segments
    (the multi-part download that makes TurboDL fast)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = float(size)
    tile = QPainterPath()
    tile.addRoundedRect(QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92), s * 0.26, s * 0.26)
    p.fillPath(tile, QColor("#FFB627"))
    ink = QColor("#0D3B40")
    p.setPen(Qt.NoPen)
    p.setBrush(ink)
    # three segments of the shaft, gaps between them
    w = s * 0.16
    x = s * 0.5 - w / 2
    for i, (y, h) in enumerate(((0.19, 0.11), (0.33, 0.11), (0.47, 0.07))):
        r = QRectF(x, s * y, w, s * h)
        p.drawRoundedRect(r, s * 0.025, s * 0.025)
    head = QPainterPath()
    head.moveTo(QPointF(s * 0.27, s * 0.53))
    head.lineTo(QPointF(s * 0.73, s * 0.53))
    head.lineTo(QPointF(s * 0.5, s * 0.76))
    head.closeSubpath()
    p.drawPath(head)
    p.drawRoundedRect(QRectF(s * 0.26, s * 0.80, s * 0.48, s * 0.065), s * 0.03, s * 0.03)
    p.end()
    return pm
