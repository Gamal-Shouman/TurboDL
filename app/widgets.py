"""Download list: model, thumbnail cache and the row painter (segmented progress bars)."""
from __future__ import annotations

import hashlib
import time
import re
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import (QAbstractListModel, QEvent, QModelIndex, QObject, QPointF, QRect, QRectF,
                            QSize, Qt, QUrl, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap, QTransform
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QToolTip

from . import theme
from .config import data_dir
from .engine import ACTIVE, S, Task
from .i18n import lang, tr

LRM = "‎"


# ---------------------------------------------------------------- text helpers
def _size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def human_size(n) -> str:
    return f"{LRM}{_size(n)}{LRM}" if n else ""


def human_speed(n) -> str:
    return f"{LRM}{_size(n)}/s{LRM}" if n else ""


def human_eta(sec) -> str:
    if sec is None or sec < 0:
        return ""
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return LRM + (f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}") + LRM


def bidi(text: str) -> str:
    """Keep Latin titles left-to-right inside the Arabic UI ("001. Title", not "Title .001")."""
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


def quality_label(q: str) -> str:
    if q == "best":
        return tr("q_best")
    if q == "audio":
        return tr("q_audio")
    return {"2160": "4K", "1440": "2K"}.get(q, f"{q}p")


def site_of(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return re.sub(r"^(www\.|m\.)", "", host)


def youtube_id(url: str) -> str | None:
    p = urlparse(url)
    host = p.netloc.lower()
    if host.endswith("youtu.be"):
        return p.path.strip("/").split("/")[0] or None
    if "youtube" in host:
        q = parse_qs(p.query)
        if "v" in q:
            return q["v"][0]
        m = re.match(r"^/(shorts|embed|live)/([\w-]{6,})", p.path)
        if m:
            return m.group(2)
    return None


def thumb_url(t: Task) -> str | None:
    vid = youtube_id(t.url)
    if vid:
        return f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"   # small (320x180) and always there
    return t.thumbnail


# ---------------------------------------------------------------- thumbnails
THUMB_W, THUMB_H = 120, 68


class ThumbCache(QObject):
    updated = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.nam = QNetworkAccessManager(self)
        self.mem: dict[str, QPixmap | None] = {}
        self.pending: set[str] = set()
        self.failed: dict[str, float] = {}   # url -> time of last failure (retried later)
        self.dir = data_dir() / "thumbs"
        self.dir.mkdir(exist_ok=True)

    def _path(self, url: str):
        return self.dir / (hashlib.sha1(url.encode()).hexdigest() + ".jpg")

    @staticmethod
    def _prep(pm: QPixmap) -> QPixmap:
        w, h = THUMB_W * 2, THUMB_H * 2
        pm = pm.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        x, y = (pm.width() - w) // 2, (pm.height() - h) // 2
        return pm.copy(x, y, w, h)

    def get(self, url: str | None) -> QPixmap | None:
        if not url or not url.startswith(("http://", "https://")):
            return None
        if url in self.mem:
            return self.mem[url]
        path = self._path(url)
        if path.exists():
            pm = QPixmap()
            if pm.load(str(path)):
                self.mem[url] = pm
                return pm
        if url not in self.pending and time.monotonic() - self.failed.get(url, -1e9) > 15:
            self.pending.add(url)
            req = QNetworkRequest(QUrl(url))
            req.setAttribute(QNetworkRequest.RedirectPolicyAttribute,
                             QNetworkRequest.NoLessSafeRedirectPolicy)
            reply = self.nam.get(req)
            reply.finished.connect(lambda r=reply, u=url: self._done(r, u))
        return None

    def _done(self, reply: QNetworkReply, url: str):
        data = bytes(reply.readAll())
        ok = reply.error() == QNetworkReply.NoError
        reply.deleteLater()
        pm = QPixmap()
        if ok and pm.loadFromData(data):
            pm = self._prep(pm)
            pm.save(str(self._path(url)), "JPG", 88)
            self.mem[url] = pm
            self.failed.pop(url, None)
        else:
            self.failed[url] = time.monotonic()   # slow/flaky network: try again later
        self.pending.discard(url)
        self.updated.emit()


# ---------------------------------------------------------------- model
FILTERS = ("all", "active", "done", "failed")


def _matches(t: Task, flt: str) -> bool:
    if flt == "active":
        return t.status in ACTIVE or t.status in (S.QUEUED, S.PAUSED)
    if flt == "done":
        return t.status in (S.DONE, S.SKIPPED)
    if flt == "failed":
        return t.status in (S.ERROR, S.CANCELED)
    return True


class DownloadModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list[tuple[str, str]] = []      # ("task", id) | ("group", gid) | ("child", id)
        self.tasks: dict[str, Task] = {}
        self.groups: dict[str, list[Task]] = {}
        self.expanded: set[str] = set()
        self.filter = "all"
        self.counts = {f: 0 for f in FILTERS}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        return None

    def entry(self, row: int):
        if 0 <= row < len(self.rows):
            kind, key = self.rows[row]
            if kind == "group":
                return kind, self.groups.get(key, [])
            return kind, self.tasks.get(key)
        return None, None

    def refresh(self, snapshot: list[Task]):
        self.tasks = {t.id: t for t in snapshot}
        groups: dict[str, list[Task]] = {}
        for t in snapshot:
            if t.group_id:
                groups.setdefault(t.group_id, []).append(t)
        self.groups = groups
        self.counts = {f: 0 for f in FILTERS}
        for t in snapshot:
            for f in FILTERS:
                if _matches(t, f):
                    self.counts[f] += 1

        rows: list[tuple[str, str]] = []
        seen_groups = set()
        for t in snapshot:
            if t.group_id:
                gid = t.group_id
                if gid in seen_groups:
                    continue
                seen_groups.add(gid)
                kids = [k for k in groups[gid] if _matches(k, self.filter)]
                if not kids:
                    continue
                rows.append(("group", gid))
                if gid in self.expanded:
                    rows.extend(("child", k.id) for k in kids)
            elif _matches(t, self.filter):
                rows.append(("task", t.id))

        if rows != self.rows:
            self.beginResetModel()
            self.rows = rows
            self.endResetModel()
        elif rows:
            self.dataChanged.emit(self.index(0), self.index(len(rows) - 1))

    def toggle(self, gid: str):
        if gid in self.expanded:
            self.expanded.discard(gid)
        else:
            self.expanded.add(gid)


# ---------------------------------------------------------------- row painter
ROW_H = 88


def _status_color(status: str) -> QColor:
    t = theme.T
    return QColor({
        S.DOWNLOADING: t["accent"], S.PROCESSING: t["accent"], S.FETCHING: t["muted"],
        S.QUEUED: t["muted"], S.DONE: t["ok"], S.SKIPPED: t["ok"], S.PAUSED: t["paused"],
        S.CANCELED: t["muted"], S.ERROR: t["err"],
    }.get(status, t["muted"]))


class DownloadDelegate(QStyledItemDelegate):
    action = Signal(str, str, str)     # kind ("task"/"group"), key, action

    def __init__(self, model: DownloadModel, thumbs: ThumbCache, parent=None):
        super().__init__(parent)
        self.model = model
        self.thumbs = thumbs
        self.hover: tuple[int, str | None] = (-1, None)

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), ROW_H)

    # ---------------------------------------------------- geometry
    @staticmethod
    def _mirror(r: QRect, outer: QRect, rtl: bool) -> QRect:
        if not rtl:
            return r
        return QRect(outer.left() + outer.right() - r.right(), r.top(), r.width(), r.height())

    def _geom(self, outer: QRect, rtl: bool, indent: int) -> dict:
        pad = 14
        top = outer.top()
        cy = outer.center().y()
        g = {}
        thumb = QRect(outer.left() + pad + indent, cy - THUMB_H // 2, THUMB_W, THUMB_H)
        b2 = QRect(outer.right() - pad - 34, cy - 17, 34, 34)
        b1 = QRect(b2.left() - 40, cy - 17, 34, 34)
        info = QRect(b1.left() - 150, top + 16, 138, ROW_H - 32)
        tx = thumb.right() + 16
        tw = info.left() - 16 - tx
        g["thumb"] = thumb
        g["title"] = QRect(tx, top + 14, tw, 24)
        g["meta"] = QRect(tx, top + 39, tw, 18)
        g["bar"] = QRect(tx, top + 64, tw, 7)
        g["info1"] = QRect(info.left(), top + 18, info.width(), 24)
        g["info2"] = QRect(info.left(), top + 44, info.width(), 18)
        g["b1"], g["b2"] = b1, b2
        return {k: self._mirror(v, outer, rtl) for k, v in g.items()}

    def _buttons(self, kind: str, obj) -> list[tuple[str, str, str]]:
        """(action, icon, tooltip) for the two row buttons."""
        if kind == "group":
            tasks = obj or []
            running = any(t.status in ACTIVE or t.status == S.QUEUED for t in tasks)
            first = ("pause", "pause", tr("m_pause")) if running else ("resume", "play", tr("m_resume"))
            return [first, ("toggle", "chevron", tr("m_expand"))]
        t: Task = obj
        if t is None:
            return []
        if t.status in ACTIVE or t.status == S.QUEUED:
            return [("pause", "pause", tr("m_pause")), ("cancel", "close", tr("m_cancel"))]
        if t.status == S.PAUSED:
            return [("resume", "play", tr("m_resume")), ("cancel", "close", tr("m_cancel"))]
        if t.status in (S.ERROR, S.CANCELED):
            return [("retry", "retry", tr("m_retry")), ("remove", "close", tr("m_remove"))]
        return [("open", "play", tr("m_open_file")), ("folder", "folder", tr("m_show_folder"))]

    def _hit(self, index: QModelIndex, option, pos) -> str | None:
        kind, obj = self.model.entry(index.row())
        if kind is None:
            return None
        rtl = option.direction == Qt.RightToLeft
        g = self._geom(option.rect, rtl, 28 if kind == "child" else 0)
        btns = self._buttons(kind, obj)
        for rect_key, b in zip(("b1", "b2"), btns):
            if g[rect_key].contains(pos):
                return b[0]
        return None

    # ---------------------------------------------------- events
    def editorEvent(self, event, model, option, index):
        et = event.type()
        if et == QEvent.MouseMove:
            hit = self._hit(index, option, event.position().toPoint())
            new = (index.row(), hit)
            if new != self.hover:
                self.hover = new
                self.parent().viewport().update()
            return False
        if et == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            hit = self._hit(index, option, event.position().toPoint())
            kind, obj = self.model.entry(index.row())
            if hit:
                key = self.model.rows[index.row()][1]
                self.action.emit("group" if kind == "group" else "task", key, hit)
                return True
            if kind == "group" and not (event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier)):
                self.action.emit("group", self.model.rows[index.row()][1], "toggle")
                return True
        return False

    def helpEvent(self, event, view, option, index):
        if event.type() == QEvent.ToolTip:
            kind, obj = self.model.entry(index.row())
            hit = self._hit(index, option, event.pos())
            if hit:
                for a, _i, tip in self._buttons(kind, obj):
                    if a == hit:
                        QToolTip.showText(event.globalPos(), tip, view)
                        return True
            if kind in ("task", "child") and obj is not None:
                tip = obj.title
                if obj.error:
                    tip += "\n\n" + obj.error
                QToolTip.showText(event.globalPos(), tip, view)
                return True
        return super().helpEvent(event, view, option, index)

    # ---------------------------------------------------- painting
    def paint(self, p: QPainter, option, index):
        kind, obj = self.model.entry(index.row())
        if kind is None:
            return
        t = theme.T
        rtl = option.direction == Qt.RightToLeft
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setLayoutDirection(option.direction)

        outer = option.rect.adjusted(2, 2, -2, -2)
        bg = None
        if option.state & QStyle.State_Selected:
            bg = QColor(t["select"])
        elif option.state & QStyle.State_MouseOver:
            bg = QColor(t["raised"])
            bg.setAlpha(150)
        if bg is not None:
            path = QPainterPath()
            path.addRoundedRect(QRectF(outer), 14, 14)
            p.fillPath(path, bg)

        indent = 28 if kind == "child" else 0
        g = self._geom(option.rect, rtl, indent)
        if kind == "child":
            # thin guide showing the row belongs to the playlist above
            gx = option.rect.left() + 26 if not rtl else option.rect.right() - 26
            p.setPen(QColor(t["line"]))
            p.drawLine(gx, option.rect.top(), gx, option.rect.bottom())

        if kind == "group":
            self._paint_group(p, g, obj, rtl, index.row())
        else:
            self._paint_task(p, g, obj, rtl, index.row())
        p.restore()

    def _text(self, p, rect, text, size=10.0, weight=QFont.Normal, color=None, align_lead=True, rtl=False):
        p.setFont(theme.font(size, weight))
        p.setPen(QColor(color or theme.T["text"]))
        fm = QFontMetrics(p.font())
        text = fm.elidedText(text, Qt.ElideRight, rect.width())
        lead = Qt.AlignRight if rtl else Qt.AlignLeft
        trail = Qt.AlignLeft if rtl else Qt.AlignRight
        p.drawText(rect, (lead if align_lead else trail) | Qt.AlignVCenter, text)

    def _meta(self, p, rect, items, rtl, color=None):
        """Draw meta items as separate runs with generous spacing (no separator glyphs)."""
        p.setFont(theme.font(9))
        fm = QFontMetrics(p.font())
        x = rect.right() if rtl else rect.left()
        gap = 18
        for text, col in items:
            if not text:
                continue
            w = fm.horizontalAdvance(text)
            avail = (x - rect.left()) if rtl else (rect.right() - x)
            if avail <= 20:
                break
            if w > avail:
                text = fm.elidedText(text, Qt.ElideRight, avail)
                w = fm.horizontalAdvance(text)
            r = QRect(x - w, rect.top(), w, rect.height()) if rtl else QRect(x, rect.top(), w, rect.height())
            p.setPen(QColor(col or color or theme.T["muted"]))
            p.drawText(r, Qt.AlignVCenter | (Qt.AlignRight if rtl else Qt.AlignLeft), text)
            x = x - w - gap if rtl else x + w + gap

    def _thumb(self, p, rect: QRect, pm: QPixmap | None, glyph: str, duration=None):
        t = theme.T
        path = QPainterPath()
        path.addRoundedRect(QRectF(rect), 10, 10)
        p.save()
        p.setClipPath(path)
        if pm is not None and not pm.isNull():
            p.drawPixmap(rect, pm)
        else:
            p.fillPath(path, QColor(t["raised"]))
            ic = theme.svg_icon_pixmap(glyph, t["muted"], 24)
            p.drawPixmap(rect.center().x() - 12, rect.center().y() - 12, ic)
        p.restore()
        if duration:
            d = int(duration)
            txt = f"{d // 3600}:{d % 3600 // 60:02d}:{d % 60:02d}" if d >= 3600 else f"{d // 60}:{d % 60:02d}"
            p.setFont(theme.font(7.5, QFont.DemiBold))
            fm = QFontMetrics(p.font())
            w = fm.horizontalAdvance(txt) + 10
            badge = QRectF(rect.right() - w - 4, rect.bottom() - 18, w, 15)
            bp = QPainterPath()
            bp.addRoundedRect(badge, 4, 4)
            p.fillPath(bp, QColor(0, 0, 0, 170))
            p.setPen(QColor("white"))
            p.drawText(badge, Qt.AlignCenter, txt)

    def _bar(self, p, rect: QRect, progress: float, segments, color: QColor, rtl: bool,
             seg_colors: list[QColor] | None = None):
        """Segmented bar: each block is one part of the file (or one video of a playlist)."""
        t = theme.T
        track = QColor(t["track"])
        r = QRectF(rect)
        if segments:
            n = len(segments)
            gap = 2.0 if n <= 60 else 1.0
            w = (r.width() - gap * (n - 1)) / n
            for i, frac in enumerate(segments):
                x = r.left() + i * (w + gap)
                if rtl:
                    x = r.right() - (i + 1) * w - i * gap
                cell = QRectF(x, r.top(), w, r.height())
                cp = QPainterPath()
                cp.addRoundedRect(cell, 2, 2)
                p.fillPath(cp, track)
                if frac > 0:
                    fw = max(2.0, w * min(1.0, frac))
                    fill = QRectF(cell.right() - fw if rtl else cell.left(), cell.top(), fw, cell.height())
                    fp = QPainterPath()
                    fp.addRoundedRect(fill, 2, 2)
                    p.fillPath(fp, seg_colors[i] if seg_colors else color)
            return
        bp = QPainterPath()
        bp.addRoundedRect(r, r.height() / 2, r.height() / 2)
        p.fillPath(bp, track)
        if progress > 0:
            fw = max(r.height(), r.width() * min(1.0, progress))
            fill = QRectF(r.right() - fw if rtl else r.left(), r.top(), fw, r.height())
            fp = QPainterPath()
            fp.addRoundedRect(fill, r.height() / 2, r.height() / 2)
            p.fillPath(fp, color)

    def _buttons_paint(self, p, g, kind, obj, row, expanded=False):
        t = theme.T
        for key, (act, ic, _tip) in zip(("b1", "b2"), self._buttons(kind, obj)):
            r = g[key]
            hovered = self.hover == (row, act)
            if hovered:
                bp = QPainterPath()
                bp.addRoundedRect(QRectF(r), 10, 10)
                p.fillPath(bp, QColor(t["line"]))
            color = t["accent"] if (hovered and act in ("resume", "open", "retry")) else t["text"]
            pm = theme.svg_icon_pixmap(ic, color, 18)
            if act == "toggle" and expanded:
                pm = pm.transformed(QTransform().rotate(180), Qt.SmoothTransformation)
            p.drawPixmap(r.center().x() - 9, r.center().y() - 9, pm)

    def _paint_task(self, p, g, task: Task, rtl: bool, row: int):
        t = theme.T
        if task is None:
            return
        glyph = "music" if task.quality == "audio" else "film"
        self._thumb(p, g["thumb"], self.thumbs.get(thumb_url(task)), glyph, task.duration)

        title = task.title
        if task.group_id and task.index:
            title = f"{int(task.index):03d}. {title}"
        self._text(p, g["title"], bidi(title), 10.5, QFont.DemiBold, rtl=rtl)

        color = _status_color(task.status)
        if task.status == S.ERROR and task.error:
            meta = [(task.error, t["err"])]
        else:
            size = ""
            if task.total:
                size = (f"{LRM}{_size(task.downloaded)} / {_size(task.total)}{LRM}"
                        if task.status in (S.DOWNLOADING, S.PAUSED) and task.downloaded else human_size(task.total))
            meta = [(site_of(task.url), None), (quality_label(task.quality), None), (size, None)]
        self._meta(p, g["meta"], meta, rtl)

        done = task.status in (S.DONE, S.SKIPPED)
        segs = task._segments if task.status == S.DOWNLOADING else None
        self._bar(p, g["bar"], 1.0 if done else task.progress, segs, color, rtl)

        # status column
        if task.status == S.DOWNLOADING and task.speed:
            self._text(p, g["info1"], human_speed(task.speed), 11.5, QFont.Bold, t["accent"], rtl=rtl)
            sub = human_eta(task.eta)
            if task._conns:
                conns = "⁨" + tr("conns", n=task._conns) + "⁩"   # isolate: keep the count off the ETA
                sub = f"{sub}    {conns}" if sub else conns
            self._text(p, g["info2"], sub, 9, color=t["muted"], rtl=rtl)
        else:
            label = tr("st_" + task.status)
            if task.status == S.PROCESSING and task.stage:
                key = "stage_" + task.stage
                label = tr(key) if tr(key) != key else label
            if task.status == S.DOWNLOADING and task.stage:
                label = tr("st_downloading")
            self._text(p, g["info1"], label, 10, QFont.DemiBold, color.name(), rtl=rtl)
            if task.status in (S.DOWNLOADING, S.PAUSED, S.PROCESSING) and task.progress:
                self._text(p, g["info2"], f"{LRM}{task.progress * 100:.0f}%{LRM}", 9, color=t["muted"], rtl=rtl)
        self._buttons_paint(p, g, "task", task, row)

    def _paint_group(self, p, g, tasks: list[Task], rtl: bool, row: int):
        t = theme.T
        if not tasks:
            return
        gid = tasks[0].group_id
        # stacked cover: two offset cards behind the first thumbnail
        tr_ = g["thumb"]
        for k, off in ((2, 8), (1, 4)):
            back = QRectF(tr_.left() + off, tr_.top() - off, tr_.width() - 2 * off, tr_.height())
            bp = QPainterPath()
            bp.addRoundedRect(back, 10, 10)
            c = QColor(t["line"])
            c.setAlpha(255 if k == 1 else 140)
            p.fillPath(bp, c)
        first = next((x for x in tasks if thumb_url(x)), tasks[0])
        self._thumb(p, tr_, self.thumbs.get(thumb_url(first)), "playlist")
        # count badge
        badge = QRectF(tr_.left() + 6 if not rtl else tr_.right() - 42, tr_.top() + 6, 36, 18)
        bp = QPainterPath()
        bp.addRoundedRect(badge, 5, 5)
        p.fillPath(bp, QColor(0, 0, 0, 175))
        p.setFont(theme.font(8, QFont.Bold))
        p.setPen(QColor("white"))
        p.drawText(badge, Qt.AlignCenter, str(len(tasks)))

        n = len(tasks)
        done = sum(1 for x in tasks if x.status in (S.DONE, S.SKIPPED))
        active = [x for x in tasks if x.status in ACTIVE]
        failed = sum(1 for x in tasks if x.status == S.ERROR)
        self._text(p, g["title"], bidi(tasks[0].group_title or ""), 10.5, QFont.DemiBold, rtl=rtl)
        meta = [(tr("items", n=n), None), (tr("n_done", n=done), t["ok"] if done else None)]
        if failed:
            meta.append((tr("n_failed", n=failed), t["err"]))
        self._meta(p, g["meta"], meta, rtl)

        # one segment per video, colored by its state
        shown = tasks[:120]
        segs = [1.0 if x.status in (S.DONE, S.SKIPPED, S.ERROR) else x.progress for x in shown]
        cols = [_status_color(x.status if x.status != S.SKIPPED else S.DONE) for x in shown]
        self._bar(p, g["bar"], 0, segs, QColor(t["accent"]), rtl, seg_colors=cols)

        speed = sum(x.speed or 0 for x in active if x.status == S.DOWNLOADING)
        if speed:
            self._text(p, g["info1"], human_speed(speed), 11.5, QFont.Bold, t["accent"], rtl=rtl)
            self._text(p, g["info2"], tr("n_active", n=len(active)), 9, color=t["muted"], rtl=rtl)
        else:
            if done == n:
                status = S.DONE
            elif active:
                status = S.DOWNLOADING
            elif any(x.status == S.QUEUED for x in tasks):
                status = S.QUEUED
            elif any(x.status == S.PAUSED for x in tasks):
                status = S.PAUSED
            elif failed:
                status = S.ERROR
            else:
                status = S.DONE
            self._text(p, g["info1"], tr("st_" + status), 10, QFont.DemiBold, _status_color(status).name(), rtl=rtl)
            self._text(p, g["info2"], f"{LRM}{done}/{n}{LRM}", 9, color=t["muted"], rtl=rtl)
        self._buttons_paint(p, g, "group", tasks, row, expanded=gid in self.model.expanded)
