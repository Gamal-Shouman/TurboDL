"""Download engine: task queue, parallel workers and yt-dlp integration."""
from __future__ import annotations

import glob
import json
import os
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import yt_dlp
from yt_dlp.utils import DownloadCancelled, sanitize_filename

from . import turbo_http
from .config import Settings, data_dir, find_tool, js_runtimes

turbo_http.install()


class S:  # task status values
    QUEUED = "queued"
    FETCHING = "fetching"
    DOWNLOADING = "downloading"
    PROCESSING = "processing"
    DONE = "done"
    SKIPPED = "skipped"
    PAUSED = "paused"
    CANCELED = "canceled"
    ERROR = "error"


ACTIVE = {S.FETCHING, S.DOWNLOADING, S.PROCESSING}
FINISHED = {S.DONE, S.SKIPPED, S.CANCELED}
QUALITIES = ["best", "2160", "1440", "1080", "720", "480", "360", "audio"]


@dataclass
class Task:
    id: str
    url: str
    title: str
    quality: str = "best"
    status: str = S.QUEUED
    group_id: str | None = None
    group_title: str | None = None
    index: int | None = None
    out_dir: str = ""
    media_url: str | None = None      # direct video URL from the page (fallback)
    referer: str | None = None
    user_agent: str | None = None
    progress: float = 0.0             # 0..1
    downloaded: int = 0
    total: int = 0
    speed: float = 0.0
    eta: int | None = None
    filepath: str | None = None
    error: str | None = None
    added_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    thumbnail: str | None = None
    duration: float | None = None
    stage: str = ""                   # e.g. "video 1/2", "audio 2/2", "merging"

    # runtime only (not saved)
    _flag: str | None = field(default=None, repr=False)          # 'pause' | 'cancel'
    _prefetched: dict | None = field(default=None, repr=False)
    _prefetched_at: float = field(default=0.0, repr=False)
    _cookies: list | None = field(default=None, repr=False)
    _tmpfiles: set = field(default_factory=set, repr=False)
    _segments: list | None = field(default=None, repr=False)     # per-part progress (multi-connection)
    _conns: int = field(default=0, repr=False)                   # live connections

    def to_json(self) -> dict:
        return {k: v for k, v in asdict(self).items() if not k.startswith("_")}


@dataclass
class Group:
    id: str
    title: str
    url: str
    out_dir: str
    added_at: float = field(default_factory=time.time)


# ---------------------------------------------------------------- URL helpers
YT_HOSTS = ("youtube.com", "youtu.be", "music.youtube.com", "youtube-nocookie.com")


def is_youtube(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    return any(host == h or host.endswith("." + h) for h in YT_HOSTS)


def strip_playlist(url: str) -> str:
    """youtube.com/watch?v=X&list=Y -> youtube.com/watch?v=X"""
    p = urlparse(url)
    if not is_youtube(url):
        return url
    q = parse_qs(p.query)
    if "v" in q:
        keep = {"v": q["v"][0]}
        if "t" in q:
            keep["t"] = q["t"][0]
        return urlunparse(p._replace(query=urlencode(keep)))
    return url


def has_playlist(url: str) -> bool:
    p = urlparse(url)
    q = parse_qs(p.query)
    return ("list" in q) or p.path.rstrip("/").endswith("/playlist")


def looks_like_url(text: str) -> bool:
    return bool(re.match(r"^https?://[^\s/$.?#].[^\s]*$", text.strip(), re.I))


class _QuietLogger:
    def __init__(self, task: Task | None = None):
        self.task = task
        self.last_error = None

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        self.last_error = re.sub(r"^ERROR:\s*", "", str(msg))


# ---------------------------------------------------------------- manager
class DownloadManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.tasks: dict[str, Task] = {}
        self.groups: dict[str, Group] = {}
        self.lock = threading.RLock()
        self.cond = threading.Condition(self.lock)
        self.listeners: list[Callable[[str, Task], None]] = []
        self._dirty = False
        self._stopping = False
        self.queue_path = data_dir() / "queue.json"
        self.archive_path = data_dir() / "archive.txt"
        self.cookie_dir = data_dir() / "cookies"
        self.cookie_dir.mkdir(exist_ok=True)
        self.ffmpeg = find_tool("ffmpeg")
        self._load()
        self._scheduler = threading.Thread(target=self._schedule_loop, daemon=True, name="scheduler")
        self._scheduler.start()
        threading.Thread(target=self._autosave_loop, daemon=True, name="autosave").start()

    def refresh_tools(self) -> None:
        """Look for ffmpeg / node again (after the user installed them)."""
        find_tool.cache_clear()
        self.ffmpeg = find_tool("ffmpeg")

    # ------------------------------------------------------------ events
    def _emit(self, event: str, task: Task) -> None:
        for cb in list(self.listeners):
            try:
                cb(event, task)
            except Exception:
                pass

    def _changed(self) -> None:
        self._dirty = True

    # ------------------------------------------------------------ public API
    def add(self, url: str, quality: str | None = None, mode: str = "auto",
            media_url: str | None = None, title: str | None = None,
            referer: str | None = None, user_agent: str | None = None,
            cookies: list | None = None, out_dir: str | None = None) -> Task:
        """Add a URL. mode: 'single' (just this video), 'playlist', or 'auto'."""
        url = url.strip()
        quality = quality or self.settings.get("default_quality")
        out_dir = out_dir or self.settings.get("download_dir")
        if mode == "single":
            url = strip_playlist(url)
        task = Task(id=uuid.uuid4().hex[:12], url=url, title=title or url, quality=quality,
                    status=S.FETCHING, out_dir=out_dir, media_url=media_url,
                    referer=referer, user_agent=user_agent)
        task._cookies = cookies
        with self.lock:
            self.tasks[task.id] = task
            self._changed()
        self._emit("added", task)
        threading.Thread(target=self._resolve, args=(task, mode), daemon=True, name="resolve").start()
        return task

    def pause(self, task_id: str) -> None:
        with self.lock:
            t = self.tasks.get(task_id)
            if not t:
                return
            if t.status in ACTIVE:
                t._flag = "pause"
            elif t.status in (S.QUEUED, S.ERROR):
                t.status = S.PAUSED
                t.speed = 0
            self._changed()
            self.cond.notify_all()

    def resume(self, task_id: str) -> None:
        with self.lock:
            t = self.tasks.get(task_id)
            if t and t.status in (S.PAUSED, S.ERROR, S.CANCELED):
                t.status = S.QUEUED
                t.error = None
                t._flag = None
                self._changed()
                self.cond.notify_all()

    def cancel(self, task_id: str) -> None:
        with self.lock:
            t = self.tasks.get(task_id)
            if not t:
                return
            if t.status in ACTIVE:
                t._flag = "cancel"
            elif t.status not in (S.DONE, S.SKIPPED):
                t.status = S.CANCELED
                t.speed = 0
                self._cleanup_partials(t)
            self._changed()

    def remove(self, task_id: str, delete_file: bool = False) -> None:
        with self.lock:
            t = self.tasks.get(task_id)
            if not t:
                return
            if t.status in ACTIVE:
                t._flag = "cancel"
            del self.tasks[task_id]
            if t.group_id and not any(x.group_id == t.group_id for x in self.tasks.values()):
                self.groups.pop(t.group_id, None)
            self._changed()
        if delete_file and t.filepath and os.path.exists(t.filepath):
            try:
                os.remove(t.filepath)
            except OSError:
                pass
        if t.status not in (S.DONE, S.SKIPPED):
            self._cleanup_partials(t)
        self._emit("removed", t)

    def retry(self, task_id: str) -> None:
        with self.lock:
            t = self.tasks.get(task_id)
            if t and t.status in (S.ERROR, S.CANCELED, S.PAUSED):
                t._prefetched = None
                t.progress = 0 if t.status == S.CANCELED else t.progress
        self.resume(task_id)

    def pause_all(self) -> None:
        for tid in list(self.tasks):
            self.pause(tid)

    def resume_all(self) -> None:
        for tid in list(self.tasks):
            t = self.tasks.get(tid)
            if t and t.status in (S.PAUSED, S.ERROR):
                self.resume(tid)

    def clear_finished(self) -> None:
        with self.lock:
            for tid in [k for k, t in self.tasks.items() if t.status in FINISHED]:
                t = self.tasks.pop(tid)
                self._emit("removed", t)
            live_groups = {t.group_id for t in self.tasks.values()}
            for gid in list(self.groups):
                if gid not in live_groups:
                    del self.groups[gid]
            self._changed()

    def set_max_parallel(self, n: int) -> None:
        self.settings.set("max_parallel", max(1, int(n)))
        self.settings.save()
        with self.lock:
            self.cond.notify_all()

    def snapshot(self) -> list[Task]:
        with self.lock:
            return list(self.tasks.values())

    def total_speed(self) -> float:
        with self.lock:
            return sum(t.speed or 0 for t in self.tasks.values() if t.status == S.DOWNLOADING)

    def shutdown(self) -> None:
        self._stopping = True
        interrupted = []
        with self.lock:
            for t in self.tasks.values():
                if t.status in ACTIVE:
                    t._flag = "pause"
                    interrupted.append(t)
            self.cond.notify_all()
        deadline = time.time() + 4
        while time.time() < deadline and any(t.status in ACTIVE for t in self.snapshot()):
            time.sleep(0.1)
        with self.lock:
            for t in interrupted:   # continue these automatically next time the app starts
                if t.status in ACTIVE or t.status == S.PAUSED:
                    t.status = S.QUEUED
        self.save()

    # ------------------------------------------------------------ persistence
    def save(self) -> None:
        with self.lock:
            data = {
                "groups": [asdict(g) for g in self.groups.values()],
                "tasks": [t.to_json() for t in self.tasks.values()],
            }
            self._dirty = False
        tmp = self.queue_path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.queue_path)
        except OSError:
            pass

    def _load(self) -> None:
        if not self.queue_path.exists():
            return
        try:
            data = json.loads(self.queue_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        fields = set(Task.__dataclass_fields__)
        for g in data.get("groups", []):
            try:
                self.groups[g["id"]] = Group(**g)
            except TypeError:
                pass
        for raw in data.get("tasks", []):
            try:
                t = Task(**{k: v for k, v in raw.items() if k in fields and not k.startswith("_")})
            except TypeError:
                continue
            if t.status in ACTIVE:
                t.status = S.QUEUED          # was running when the app closed -> resume
            t.speed = 0
            t.eta = None
            self.tasks[t.id] = t

    def _autosave_loop(self) -> None:
        while not self._stopping:
            time.sleep(2)
            if self._dirty:
                self.save()

    # ------------------------------------------------------------ resolve
    def _base_opts(self, logger: _QuietLogger | None = None) -> dict:
        s = self.settings
        opts = {
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "logger": logger or _QuietLogger(),
            "socket_timeout": 20,
            "retries": int(s.get("retries")),
            "fragment_retries": int(s.get("retries")),
            "extractor_retries": 3,
            "windowsfilenames": True,
            "js_runtimes": js_runtimes(),
        }
        if s.get("proxy"):
            opts["proxy"] = s.get("proxy")
        if s.get("cookies_browser"):
            opts["cookiesfrombrowser"] = (s.get("cookies_browser"),)
        if self.ffmpeg:
            opts["ffmpeg_location"] = self.ffmpeg
        return opts

    def _resolve(self, task: Task, mode: str) -> None:
        """Find out whether the URL is a single video or a playlist."""
        logger = _QuietLogger(task)
        opts = self._base_opts(logger)
        opts["noplaylist"] = (mode == "single")
        opts["extract_flat"] = "in_playlist"
        cookie_file = self._write_cookie_file(task)
        if cookie_file:
            opts["cookiefile"] = cookie_file
            opts.pop("cookiesfrombrowser", None)
        self._apply_headers(opts, task)
        url = task.url
        try:
            info = None
            with yt_dlp.YoutubeDL(opts) as ydl:
                for _ in range(4):  # follow redirects like youtu.be / channel -> videos tab
                    info = ydl.extract_info(url, download=False, process=False)
                    kind = info.get("_type", "video")
                    if kind in ("url", "url_transparent") and info.get("url") and info["url"] != url:
                        if mode == "single":
                            break
                        url = info["url"]
                        continue
                    break
                kind = info.get("_type", "video")
                if kind in ("playlist", "multi_video") and mode != "single":
                    entries = list(info.get("entries") or [])
                    if entries:
                        self._expand_playlist(task, info, entries)
                        return
                with self.lock:
                    if kind == "video":
                        task._prefetched = info
                        task._prefetched_at = time.time()
                    task.title = info.get("title") or task.title
                    task.thumbnail = info.get("thumbnail") or _best_thumb(info)
                    task.duration = info.get("duration")
                    if task.status == S.FETCHING:
                        task.status = S.QUEUED
                    self._changed()
                    self.cond.notify_all()
        except Exception as e:  # noqa: BLE001
            msg = logger.last_error or str(e)
            with self.lock:
                if task.media_url and task.media_url != task.url:
                    # site isn't supported by yt-dlp but the page gave us a direct link
                    task.url = task.media_url
                    task.status = S.QUEUED
                else:
                    task.status = S.ERROR
                    task.error = _short_error(msg)
                self._changed()
                self.cond.notify_all()
            self._emit("updated", task)

    def _expand_playlist(self, placeholder: Task, info: dict, entries: list) -> None:
        title = info.get("title") or info.get("id") or "Playlist"
        out_dir = placeholder.out_dir
        if self.settings.get("playlist_subfolder"):
            out_dir = os.path.join(out_dir, sanitize_filename(title, restricted=False) or "Playlist")
        group = Group(id=uuid.uuid4().hex[:12], title=title, url=placeholder.url, out_dir=out_dir)
        new_tasks = []
        for i, e in enumerate(entries, start=1):
            if not e:
                continue
            u = e.get("url") or e.get("webpage_url")
            if not u:
                continue
            if e.get("ie_key") == "Youtube" and not u.startswith("http"):
                u = f"https://www.youtube.com/watch?v={u}"
            t = Task(id=uuid.uuid4().hex[:12], url=u,
                     title=e.get("title") or u, quality=placeholder.quality,
                     status=S.QUEUED, group_id=group.id, group_title=title,
                     index=e.get("playlist_index") or i, out_dir=out_dir,
                     referer=placeholder.referer, user_agent=placeholder.user_agent,
                     thumbnail=_best_thumb(e), duration=e.get("duration"))
            t._cookies = placeholder._cookies
            if e.get("_type", "video") == "video" and e.get("formats"):
                t._prefetched = e
                t._prefetched_at = time.time()
            new_tasks.append(t)
        with self.lock:
            self.tasks.pop(placeholder.id, None)
            self.groups[group.id] = group
            for t in new_tasks:
                self.tasks[t.id] = t
            self._changed()
            self.cond.notify_all()
        self._emit("removed", placeholder)
        for t in new_tasks:
            self._emit("added", t)

    # ------------------------------------------------------------ scheduling
    def _schedule_loop(self) -> None:
        while not self._stopping:
            with self.lock:
                limit = max(1, int(self.settings.get("max_parallel")))
                running = sum(1 for t in self.tasks.values()
                              if t.status in (S.DOWNLOADING, S.PROCESSING))
                to_start = []
                if running < limit:
                    for t in self.tasks.values():
                        if t.status == S.QUEUED and t._flag is None:
                            to_start.append(t)
                            if running + len(to_start) >= limit:
                                break
                for t in to_start:
                    t.status = S.DOWNLOADING
                    t.stage = ""
                    t.error = None
                    self._changed()
                if not to_start:
                    self.cond.wait(timeout=1.0)
            for t in to_start:
                threading.Thread(target=self._run, args=(t,), daemon=True, name=f"dl-{t.id}").start()

    # ------------------------------------------------------------ download
    def _format_for(self, quality: str) -> tuple[str, list[str]]:
        prefer_mp4 = self.settings.get("prefer_mp4")
        sort = ["res", "fps"]
        if prefer_mp4:
            sort += ["vcodec:h264", "acodec:m4a"]
        if quality == "audio":
            return "bestaudio/best", []
        if quality == "best" or not quality.isdigit():
            return "bv*+ba/b", sort
        h = int(quality)
        return f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b", [f"res:{h}"] + sort[1:]

    def _build_opts(self, task: Task, logger: _QuietLogger) -> dict:
        s = self.settings
        opts = self._base_opts(logger)
        fmt, sort = self._format_for(task.quality)
        name = "%(title).180B.%(ext)s"
        if task.group_id and s.get("playlist_index_prefix") and task.index:
            name = f"{int(task.index):03d} - " + name
        Path(task.out_dir).mkdir(parents=True, exist_ok=True)
        opts.update({
            "format": fmt,
            "outtmpl": {"default": os.path.join(task.out_dir, name)},
            "noplaylist": True,
            "continuedl": True,
            "concurrent_fragment_downloads": int(s.get("fragments")),
            "turbo_connections": int(s.get("aria2_connections")) if s.get("use_aria2") else 1,
            "progress_hooks": [lambda d, t=task: self._on_progress(t, d)],
            "postprocessor_hooks": [lambda d, t=task: self._on_postprocess(t, d)],
            "overwrites": False,
            "http_chunk_size": 10 * 1024 * 1024,
        })
        if sort:
            opts["format_sort"] = sort
        if s.get("speed_limit_kb"):
            per_task = int(s.get("speed_limit_kb")) * 1024 / max(1, int(s.get("max_parallel")))
            opts["ratelimit"] = max(32 * 1024, int(per_task))
        if s.get("skip_existing"):
            opts["download_archive"] = str(self.archive_path)

        pps = []
        if task.quality == "audio":
            if self.ffmpeg:
                pps.append({"key": "FFmpegExtractAudio", "preferredcodec": s.get("audio_format"),
                            "preferredquality": "0"})
        elif self.ffmpeg:
            opts["merge_output_format"] = "mp4" if s.get("prefer_mp4") else "mp4/mkv"
        else:
            # no ffmpeg: only formats that already contain audio+video
            opts["format"] = "b[height<=%s]/b" % task.quality if task.quality.isdigit() else "b"
        if s.get("subtitles") and task.quality != "audio":
            opts["writesubtitles"] = True
            opts["writeautomaticsub"] = True
            opts["subtitleslangs"] = [x.strip() for x in str(s.get("subtitle_langs")).split(",") if x.strip()]
            if self.ffmpeg:
                pps.append({"key": "FFmpegEmbedSubtitle", "already_have_subtitle": False})
        if s.get("embed_metadata") and self.ffmpeg:
            pps.append({"key": "FFmpegMetadata", "add_metadata": True, "add_chapters": True})
        if s.get("embed_thumbnail") and self.ffmpeg:
            opts["writethumbnail"] = True
            pps.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
        if pps:
            opts["postprocessors"] = pps
        cookie_file = self._write_cookie_file(task)
        if cookie_file:
            opts["cookiefile"] = cookie_file
            opts.pop("cookiesfrombrowser", None)
        self._apply_headers(opts, task)
        return opts

    def _apply_headers(self, opts: dict, task: Task) -> None:
        headers = {}
        if task.referer and not is_youtube(task.url):
            headers["Referer"] = task.referer
        if task.user_agent:
            headers["User-Agent"] = task.user_agent
        if headers:
            opts["http_headers"] = headers

    def _write_cookie_file(self, task: Task) -> str | None:
        """Cookies sent by the browser extension (opt-in) -> Netscape cookie file."""
        if not task._cookies:
            return None
        path = self.cookie_dir / f"{task.id}.txt"
        lines = ["# Netscape HTTP Cookie File"]
        for c in task._cookies:
            try:
                domain = c["domain"]
                lines.append("\t".join([
                    domain,
                    "TRUE" if domain.startswith(".") else "FALSE",
                    c.get("path", "/"),
                    "TRUE" if c.get("secure") else "FALSE",
                    str(int(c.get("expirationDate") or 0)),
                    c["name"],
                    c.get("value", ""),
                ]))
            except (KeyError, TypeError):
                continue
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(path)

    def _run(self, task: Task) -> None:
        logger = _QuietLogger(task)
        task._tmpfiles = set()

        try:
            opts = self._build_opts(task, logger)
            with yt_dlp.YoutubeDL(opts) as ydl:
                fresh = task._prefetched and time.time() - task._prefetched_at < 20 * 60
                if fresh:
                    info = ydl.process_ie_result(task._prefetched, download=True)
                else:
                    info = ydl.extract_info(task.url, download=True)
            task._prefetched = None
            if info and info.get("_type") == "playlist":
                info = next((e for e in info.get("entries") or [] if e), info)
            downloads = (info or {}).get("requested_downloads") or []
            with self.lock:
                if downloads:
                    task.filepath = downloads[-1].get("filepath") or downloads[-1].get("_filename")
                    task.status = S.DONE
                else:
                    # nothing downloaded: already in the archive
                    task.status = S.SKIPPED
                task.title = (info or {}).get("title") or task.title
                task.progress = 1.0
                task.speed = 0
                task.eta = None
                task.stage = ""
                task.finished_at = time.time()
                self._changed()
            self._emit("finished", task)
        except DownloadCancelled:
            with self.lock:
                flag = task._flag
                task.speed = 0
                task.eta = None
                task.status = S.CANCELED if flag == "cancel" else S.PAUSED
                task._flag = None
                self._changed()
            if flag == "cancel":
                self._cleanup_partials(task)
        except Exception as e:  # noqa: BLE001
            msg = logger.last_error or str(e)
            with self.lock:
                flag = task._flag
                task._flag = None
                task.speed = 0
                task.eta = None
                if flag in ("pause", "cancel"):
                    task.status = S.CANCELED if flag == "cancel" else S.PAUSED
                elif task.media_url and task.url != task.media_url:
                    # extractor failed: try the direct link the page was playing
                    task.url = task.media_url
                    task.status = S.QUEUED
                else:
                    task.status = S.ERROR
                    task.error = _short_error(msg)
                self._changed()
                self.cond.notify_all()
            if task.status == S.ERROR:
                self._emit("failed", task)
        finally:
            if task._cookies is not None:
                try:
                    (self.cookie_dir / f"{task.id}.txt").unlink(missing_ok=True)
                except OSError:
                    pass
            with self.lock:
                self.cond.notify_all()

    def _on_progress(self, task: Task, d: dict) -> None:
        if task._flag in ("pause", "cancel") or self._stopping:
            raise DownloadCancelled()
        info = d.get("info_dict") or {}
        if d.get("tmpfilename"):
            task._tmpfiles.add(d["tmpfilename"])
        if d.get("filename"):
            task._tmpfiles.add(d["filename"])
        reqs = info.get("requested_formats") or []
        fid = info.get("format_id")
        downloaded = d.get("downloaded_bytes") or 0
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        if d.get("status") == "downloading":
            if len(reqs) > 1:
                sizes = [(f.get("filesize") or f.get("filesize_approx") or 0) for f in reqs]
                idx = next((i for i, f in enumerate(reqs) if f.get("format_id") == fid), 0)
                if total:
                    sizes[idx] = total
                if all(sizes):
                    whole = sum(sizes)
                    done_before = sum(sizes[:idx])
                    task.progress = min(1.0, (done_before + downloaded) / whole)
                    task.total = whole
                    task.downloaded = done_before + downloaded
                else:
                    frac = downloaded / total if total else 0
                    task.progress = min(1.0, (idx + frac) / len(reqs))
                    task.total = total
                    task.downloaded = downloaded
                kind = "audio" if (reqs[idx].get("vcodec") in (None, "none")) else "video"
                task.stage = f"{kind} {idx + 1}/{len(reqs)}"
            else:
                task.progress = min(1.0, downloaded / total) if total else task.progress
                task.total = total
                task.downloaded = downloaded
                task.stage = ""
            task._segments = d.get("turbo_segments")
            task._conns = d.get("turbo_connections") or 0
            task.speed = d.get("speed") or 0
            task.eta = d.get("eta")
            if task.status != S.DOWNLOADING:
                task.status = S.DOWNLOADING
            if task.title == task.url and info.get("title"):
                task.title = info["title"]
            self._dirty = True

    def _on_postprocess(self, task: Task, d: dict) -> None:
        if d.get("status") == "started":
            pp = d.get("postprocessor") or ""
            task.status = S.PROCESSING
            task.speed = 0
            task.eta = None
            task.stage = {"Merger": "merging", "ExtractAudio": "converting",
                          "EmbedThumbnail": "thumbnail", "FFmpegMetadata": "metadata"}.get(pp, pp.lower())
            self._dirty = True

    def _cleanup_partials(self, task: Task) -> None:
        for f in list(getattr(task, "_tmpfiles", set()) or []):
            if not f or (task.status == S.DONE and f == task.filepath):
                continue
            for p in glob.glob(glob.escape(f) + "*"):
                if p.endswith((".part", ".ytdl", ".turbo")) or ".part-Frag" in p or p == f:
                    try:
                        os.remove(p)
                    except OSError:
                        pass


def _best_thumb(info: dict) -> str | None:
    thumbs = info.get("thumbnails") or []
    if thumbs:
        return thumbs[-1].get("url")
    return info.get("thumbnail")


def _short_error(msg: str) -> str:
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(msg))
    msg = re.sub(r"^\[[^\]]+\]\s*[\w-]+:\s*", "", msg)
    return msg.strip()[:300]
