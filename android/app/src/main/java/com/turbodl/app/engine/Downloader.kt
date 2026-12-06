package com.turbodl.app.engine

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Environment
import android.provider.MediaStore
import com.turbodl.app.TurboApp
import com.turbodl.app.data.DownloadTask
import com.turbodl.app.data.Status
import com.turbodl.app.util.Links
import com.yausername.youtubedl_android.YoutubeDL
import com.yausername.youtubedl_android.YoutubeDLRequest
import java.io.File
import java.io.IOException

/** Runs one task from start to the saved file. Blocking: call on Dispatchers.IO. */
object Downloader {
    private val PROGRESS = Regex(
        """\[download]\s+([\d.]+)%\s+of\s+~?\s*([\d.]+)\s*([KMGT]?i?B)(?:\s+at\s+([\d.]+)\s*([KMGT]?i?B)/s)?(?:\s+ETA\s+([\d:]+))?"""
    )
    private val AUDIO_EXT = setOf("mp3", "m4a", "opus", "ogg", "flac", "wav", "aac")
    private val MEDIA_EXT = AUDIO_EXT + setOf("mp4", "webm", "mkv", "mov", "m4v", "3gp", "flv", "avi", "ts")

    fun workDir(context: Context, id: String) =
        File(context.getExternalFilesDir(null) ?: context.filesDir, "work/$id")

    private fun bytes(value: String, unit: String): Long {
        val v = value.toDoubleOrNull() ?: return 0
        val mult = when (unit.firstOrNull()) {
            'K' -> 1024.0
            'M' -> 1024.0 * 1024
            'G' -> 1024.0 * 1024 * 1024
            'T' -> 1024.0 * 1024 * 1024 * 1024
            else -> 1.0
        }
        return (v * mult).toLong()
    }

    private fun formatOptions(req: YoutubeDLRequest, t: DownloadTask, app: TurboApp) {
        val s = app.settings
        if (t.quality == "audio") {
            req.addOption("-f", "ba/b")
            req.addOption("-x")
            req.addOption("--audio-format", s.audioFormat.value)
            req.addOption("--audio-quality", "0")
            return
        }
        val h = t.quality.toIntOrNull()
        req.addOption("-f", if (h == null) "bv*+ba/b" else "bv*[height<=$h]+ba/b[height<=$h]/b")
        if (s.preferMp4.value) {
            req.addOption("-S", "res,ext:mp4:m4a")
            req.addOption("--merge-output-format", "mp4")
        }
    }

    /** Lists a YouTube playlist and replaces [t] by one task per video. */
    fun expand(app: TurboApp, t: DownloadTask) {
        val repo = app.repo
        repo.update(t.id) { it.copy(status = Status.FETCHING) }
        val pl = YtDlp.playlist(app, t.url)
        if (pl == null) {   // turned out to be a single video
            repo.update(t.id) { it.copy(resolved = true, status = Status.QUEUED) }
            return
        }
        if (pl.entries.isEmpty()) throw IOException("empty playlist")
        val gid = t.id
        repo.replace(t.id, pl.entries.mapIndexed { i, e ->
            DownloadTask(
                url = e.url, quality = t.quality, title = e.title, thumbnail = e.thumbnail,
                duration = e.duration, groupId = gid, groupTitle = pl.title, index = i + 1,
            )
        })
    }

    fun download(app: TurboApp, t0: DownloadTask, onFinished: (DownloadTask) -> Unit) {
        val repo = app.repo
        val id = t0.id
        val t = repo.update(id) {
            it.copy(status = Status.DOWNLOADING, error = null, stage = null, speed = 0, eta = 0)
        } ?: return
        val work = workDir(app, id).apply { mkdirs() }

        val req = YoutubeDLRequest(t.url).apply {
            addOption("--newline")
            addOption("--no-mtime")
            addOption("--no-warnings")
            addOption("--cache-dir", YtDlp.cacheDir(app).absolutePath)
            addOption("-o", File(work, "%(title).150B.%(ext)s").absolutePath)
            addOption("--concurrent-fragments", app.settings.connections.value.toString())
            addOption("--retries", "10")
            addOption("--fragment-retries", "10")
            addOption("--socket-timeout", "20")
            addOption("--embed-metadata")
            if (t.groupId != null || Links.youtubeId(t.url) != null) addOption("--no-playlist")
        }
        formatOptions(req, t, app)

        var stream = 0
        var lastPush = 0L
        try {
            YoutubeDL.getInstance().execute(req, id) { progress, eta, line ->
                var stage: String? = null
                var status = Status.DOWNLOADING
                when {
                    line.startsWith("[download] Destination:") -> stream++
                    line.startsWith("[Merger]") -> { stage = "merging"; status = Status.PROCESSING }
                    line.startsWith("[ExtractAudio]") || line.startsWith("[VideoConvertor]") ->
                        { stage = "converting"; status = Status.PROCESSING }
                }
                val m = PROGRESS.find(line)
                val now = System.currentTimeMillis()
                if (status == Status.PROCESSING || (m != null && now - lastPush > 300)) {
                    lastPush = now
                    val merging = t.quality != "audio" && stream >= 1
                    repo.update(id) { cur ->
                        if (cur.status != Status.DOWNLOADING && cur.status != Status.PROCESSING) return@update cur
                        if (status == Status.PROCESSING) cur.copy(status = status, stage = stage, speed = 0, eta = 0)
                        else cur.copy(
                            progress = (progress / 100f).coerceIn(0f, 1f),
                            eta = eta,
                            total = m?.let { bytes(it.groupValues[2], it.groupValues[3]) } ?: cur.total,
                            speed = m?.groupValues?.get(4)?.takeIf { it.isNotEmpty() }
                                ?.let { bytes(it, m.groupValues[5]) } ?: 0,
                            stage = if (merging) (if (stream >= 2) "audio" else "video") else null,
                        )
                    }
                }
            }
        } catch (e: Throwable) {
            val cur = repo.get(id)
            if (cur == null || cur.status == Status.PAUSED || cur.status == Status.CANCELED) return
            repo.update(id) { it.copy(status = Status.ERROR, error = cleanError(e), speed = 0, eta = 0) }
            repo.get(id)?.let(onFinished)
            return
        }

        // still wanted? (paused/canceled right as it finished)
        val cur = repo.get(id) ?: return
        if (cur.status == Status.PAUSED || cur.status == Status.CANCELED) return

        repo.update(id) { it.copy(status = Status.PROCESSING, stage = "saving", speed = 0, eta = 0, progress = 1f) }
        try {
            val saved = saveAll(app, repo.get(id) ?: return, work)
            if (saved.isEmpty()) throw IOException("no file was produced")
            val title = repo.get(id)?.title?.takeIf { it.isNotBlank() }
                ?: saved.first().second.substringBeforeLast('.')
            repo.update(id) {
                it.copy(
                    status = Status.DONE, stage = null, progress = 1f, files = saved.map { s -> s.first },
                    mime = saved.first().third, title = title,
                )
            }
            work.deleteRecursively()
        } catch (e: Throwable) {
            repo.update(id) { it.copy(status = Status.ERROR, error = cleanError(e), stage = null) }
        }
        repo.get(id)?.let(onFinished)
    }

    private fun cleanError(e: Throwable): String {
        val msg = e.message.orEmpty()
        val line = msg.lines().lastOrNull { it.startsWith("ERROR:") } ?: msg.lines().lastOrNull { it.isNotBlank() }
        return (line ?: e.javaClass.simpleName).removePrefix("ERROR:").trim().take(300)
    }

    private fun mimeOf(ext: String) = when (ext) {
        "mp4", "m4v" -> "video/mp4"
        "webm" -> "video/webm"
        "mkv" -> "video/x-matroska"
        "mov" -> "video/quicktime"
        "3gp" -> "video/3gpp"
        "ts" -> "video/mp2t"
        "mp3" -> "audio/mpeg"
        "m4a", "aac" -> "audio/mp4"
        "opus", "ogg" -> "audio/ogg"
        "flac" -> "audio/flac"
        "wav" -> "audio/wav"
        else -> "application/octet-stream"
    }

    /** Copies finished files into the shared library (Movies/TurboDL, Music/TurboDL). No storage permission needed. */
    private fun saveAll(app: TurboApp, t: DownloadTask, work: File): List<Triple<String, String, String>> {
        val files = work.listFiles().orEmpty()
            .filter { it.isFile && it.length() > 0 && it.extension.lowercase() in MEDIA_EXT }
        val resolver = app.contentResolver
        return files.map { f ->
            val ext = f.extension.lowercase()
            val audio = ext in AUDIO_EXT
            val sub = if (t.groupTitle != null && app.settings.playlistFolder.value) "/" + Links.safeFileName(t.groupTitle) else ""
            val rel = (if (audio) Environment.DIRECTORY_MUSIC else Environment.DIRECTORY_MOVIES) + "/TurboDL" + sub
            val name = if (t.groupId != null && t.index > 0) "%03d - %s".format(t.index, f.name) else f.name
            val collection = if (audio) MediaStore.Audio.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            else MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            val values = ContentValues().apply {
                put(MediaStore.MediaColumns.DISPLAY_NAME, name)
                put(MediaStore.MediaColumns.MIME_TYPE, mimeOf(ext))
                put(MediaStore.MediaColumns.RELATIVE_PATH, rel)
                put(MediaStore.MediaColumns.IS_PENDING, 1)
            }
            val uri: Uri = resolver.insert(collection, values) ?: throw IOException("could not create $name")
            try {
                resolver.openOutputStream(uri)?.use { out -> f.inputStream().use { it.copyTo(out, 1 shl 16) } }
                    ?: throw IOException("could not write $name")
                resolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
            } catch (e: Throwable) {
                runCatching { resolver.delete(uri, null, null) }
                throw e
            }
            f.delete()
            Triple(uri.toString(), name, mimeOf(ext))
        }
    }
}
