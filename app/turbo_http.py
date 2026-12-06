"""Multi-connection HTTP downloader (IDM-style segmented download).

The file is split into chunks; N worker threads pull chunks from a shared
queue and download them with HTTP Range requests, writing each block straight
to its offset in the temp file.  Finished chunks are recorded in a small
``.turbo`` state file so a paused/interrupted download resumes where it left
off.  Slow connections don't hold the download back because workers keep
taking new chunks (work stealing).

It plugs into yt-dlp by replacing the plain HttpFD for http/https formats, so
progress hooks, pause and cancel keep working.  Anything it can't handle
(no Range support, unknown size, small files, special requests) falls back to
yt-dlp's normal downloader.
"""
from __future__ import annotations

import json
import os
import queue
import re
import sys
import threading
import time

from yt_dlp.downloader.http import HttpFD
from yt_dlp.networking import Request
from yt_dlp.networking.exceptions import HTTPError
from yt_dlp.utils import DownloadCancelled, DownloadError

MIN_TURBO_SIZE = 2 * 1024 * 1024          # below this a single connection is fine
MIN_CHUNK = 1 * 1024 * 1024
MAX_CHUNK = 10 * 1024 * 1024              # YouTube throttles very large ranges
BLOCK = 256 * 1024
CHUNK_RETRIES = 8


class _Abort(Exception):
    pass


class TurboHttpFD(HttpFD):
    """HttpFD with parallel ranged connections."""

    def real_download(self, filename, info_dict):
        conns = int(self.params.get('turbo_connections') or 1)
        if (conns <= 1 or filename == '-' or info_dict.get('to_stdout')
                or info_dict.get('request_data') is not None
                or self._get_impersonate_target(info_dict) is not None):
            return super().real_download(filename, info_dict)

        url = info_dict['url']
        headers = {'Accept-Encoding': 'identity', **(info_dict.get('http_headers') or {})}
        total = self._probe_size(url, headers)
        if not total or total < MIN_TURBO_SIZE:
            return super().real_download(filename, info_dict)
        return self._turbo(filename, info_dict, url, headers, total, conns)

    # ------------------------------------------------------------------ probe
    def _probe_size(self, url, headers):
        """Return total size if the server supports byte ranges, else None."""
        try:
            resp = self.ydl.urlopen(Request(url, headers={**headers, 'Range': 'bytes=0-0'}))
        except Exception:
            return None
        try:
            if resp.status != 206:
                return None
            m = re.search(r'/(\d+)\s*$', resp.headers.get('Content-Range', '') or '')
            return int(m.group(1)) if m else None
        finally:
            try:
                resp.close()
            except Exception:
                pass

    # ------------------------------------------------------------------ main
    def _turbo(self, filename, info_dict, url, headers, total, conns):
        tmp = self.temp_name(filename)
        state_path = tmp + '.turbo'
        chunk = max(MIN_CHUNK, min(MAX_CHUNK, total // (conns * 3) or MIN_CHUNK))
        n_chunks = (total + chunk - 1) // chunk

        done = set()
        if os.path.exists(state_path) and os.path.exists(tmp):
            try:
                st = json.loads(open(state_path, encoding='utf-8').read())
                if st.get('total') == total and st.get('chunk') == chunk and os.path.getsize(tmp) == total:
                    done = set(st.get('done', []))
            except (OSError, ValueError):
                done = set()
        if not done:
            # new download: pre-allocate (sparse) file of the final size
            with open(tmp, 'wb') as f:
                f.truncate(total)

        lock = threading.Lock()
        stop = threading.Event()
        errors: list[BaseException] = []
        counters = {'bytes': sum(min(chunk, total - i * chunk) for i in done)}
        start_bytes = counters['bytes']
        active: dict[int, int] = {}       # chunk index -> bytes received so far (in-flight chunks)

        def segments(max_buckets=48):
            """Per-part completion (0..1) for the UI's segmented progress bar."""
            fr = []
            for i in range(n_chunks):
                if i in done:
                    fr.append(1.0)
                else:
                    size = min(chunk, total - i * chunk)
                    fr.append(min(1.0, active.get(i, 0) / size) if size else 0.0)
            buckets = min(max_buckets, n_chunks)
            out = []
            for b in range(buckets):
                s, e = b * n_chunks // buckets, (b + 1) * n_chunks // buckets
                out.append(round(sum(fr[s:e]) / max(1, e - s), 3))
            return out
        ratelimit = self.params.get('ratelimit')

        work = queue.Queue()
        for i in range(n_chunks):
            if i not in done:
                work.put(i)

        def save_state():
            data = json.dumps({'total': total, 'chunk': chunk, 'done': sorted(done)})
            try:
                with open(state_path, 'w', encoding='utf-8') as sf:
                    sf.write(data)
            except OSError:
                pass

        start_time = time.time()

        def throttle():
            if not ratelimit:
                return
            elapsed = time.time() - start_time
            expected = (counters['bytes'] - start_bytes) / ratelimit
            if expected > elapsed:
                time.sleep(min(expected - elapsed, 1.0))

        def worker():
            fh = open(tmp, 'r+b')
            try:
                while not stop.is_set():
                    try:
                        idx = work.get_nowait()
                    except queue.Empty:
                        return
                    begin = idx * chunk
                    end = min(total, begin + chunk) - 1
                    pos = begin
                    attempt = 0
                    while pos <= end and not stop.is_set():
                        try:
                            resp = self.ydl.urlopen(Request(url, headers={**headers, 'Range': f'bytes={pos}-{end}'}))
                            if resp.status != 206:
                                resp.close()
                                raise _Abort('server ignored Range request')
                            while pos <= end and not stop.is_set():
                                data = resp.read(min(BLOCK, end - pos + 1))
                                if not data:
                                    break
                                with lock:
                                    fh.seek(pos)
                                    fh.write(data)
                                    counters['bytes'] += len(data)
                                pos += len(data)
                                active[idx] = pos - begin
                                throttle()
                            resp.close()
                            if pos <= end and not stop.is_set():
                                raise OSError('connection closed early')
                        except _Abort:
                            raise
                        except HTTPError as e:
                            if e.status in (401, 403, 404, 410):
                                raise          # link expired/forbidden: retrying won't help
                            attempt += 1
                            if attempt > CHUNK_RETRIES:
                                raise
                            time.sleep(min(2 ** attempt * 0.3, 8))
                        except Exception:
                            attempt += 1
                            if attempt > CHUNK_RETRIES:
                                raise
                            time.sleep(min(2 ** attempt * 0.3, 8))
                    if pos > end:
                        with lock:
                            done.add(idx)
                    active.pop(idx, None)
            except BaseException as e:
                errors.append(e)
                stop.set()
            finally:
                fh.close()

        threads = [threading.Thread(target=worker, daemon=True) for _ in range(min(conns, work.qsize() or 1))]
        for t in threads:
            t.start()

        last_t, last_b, speed = time.time(), counters['bytes'], None
        last_save = time.time()
        try:
            while any(t.is_alive() for t in threads):
                time.sleep(0.4)
                now = time.time()
                b = counters['bytes']
                inst = (b - last_b) / max(now - last_t, 1e-6)
                speed = inst if speed is None else speed * 0.7 + inst * 0.3
                last_t, last_b = now, b
                eta = int((total - b) / speed) if speed and speed > 0 else None
                if now - last_save > 3:
                    with lock:
                        save_state()
                    last_save = now
                # our progress hook raises DownloadCancelled on pause/cancel
                self._hook_progress({
                    'status': 'downloading',
                    'downloaded_bytes': b,
                    'total_bytes': total,
                    'tmpfilename': tmp,
                    'filename': filename,
                    'eta': eta,
                    'speed': speed,
                    'elapsed': now - start_time,
                    'turbo_connections': sum(t.is_alive() for t in threads),
                    'turbo_segments': segments(),
                }, info_dict)
        except BaseException:
            stop.set()
            for t in threads:
                t.join(5)
            with lock:
                save_state()
            raise

        for t in threads:
            t.join()

        if errors:
            with lock:
                save_state()
            err = errors[0]
            if isinstance(err, _Abort) and not done:
                # server doesn't really do ranges: wipe our sparse file and
                # use yt-dlp's normal single-connection path
                for p in (tmp, state_path):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
                return super().real_download(filename, info_dict)
            if isinstance(err, (DownloadCancelled, KeyboardInterrupt)):
                raise err
            raise DownloadError(f'Segmented download failed: {err}') from err

        if len(done) != n_chunks:
            with lock:
                save_state()
            raise DownloadError('Segmented download incomplete')

        try:
            os.remove(state_path)
        except OSError:
            pass
        self.try_rename(tmp, filename)
        elapsed = time.time() - start_time
        self._hook_progress({
            'downloaded_bytes': total,
            'total_bytes': total,
            'filename': filename,
            'status': 'finished',
            'elapsed': elapsed,
        }, info_dict)
        return True


_installed = False


def install() -> None:
    """Make yt-dlp use TurboHttpFD for plain http(s) downloads."""
    global _installed
    if _installed:
        return
    ydl_mod = sys.modules['yt_dlp.YoutubeDL']
    original = ydl_mod.get_suitable_downloader

    def patched(info_dict, params={}, *args, **kwargs):
        fd = original(info_dict, params, *args, **kwargs)
        if fd is HttpFD and int(params.get('turbo_connections') or 1) > 1 and not kwargs.get('to_stdout'):
            return TurboHttpFD
        return fd

    ydl_mod.get_suitable_downloader = patched
    _installed = True
