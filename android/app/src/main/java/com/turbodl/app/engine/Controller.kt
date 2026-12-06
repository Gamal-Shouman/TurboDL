package com.turbodl.app.engine

import android.net.Uri
import com.turbodl.app.TurboApp
import com.turbodl.app.data.DownloadTask
import com.turbodl.app.data.LinkRequest
import com.turbodl.app.data.Status
import com.turbodl.app.util.Links
import com.yausername.youtubedl_android.YoutubeDL
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.io.File

/** Every user action on downloads goes through here (UI, share sheet, notification). */
class Controller(private val app: TurboApp) {
    private val repo get() = app.repo

    fun add(req: LinkRequest, quality: String, wholePlaylist: Boolean = false) {
        val url = if (wholePlaylist) Links.playlistUrl(req.url) else req.url.trim()
        val isList = wholePlaylist || Links.isPlaylistOnly(url)
        val task = DownloadTask(
            url = url,
            quality = quality,
            title = if (isList) "" else req.title.orEmpty(),
            thumbnail = if (isList) null else req.thumbnail ?: Links.youtubeThumb(url),
            duration = req.duration,
            resolved = !isList,
        )
        repo.add(listOf(task))
        if (!isList && req.title.isNullOrBlank() && Links.isYoutube(url)) {
            app.scope.launch(Dispatchers.IO) {
                YtDlp.youtubeTitle(url)?.let { t -> repo.update(task.id) { if (it.title.isBlank()) it.copy(title = t) else it } }
            }
        }
        DownloadService.start(app)
    }

    private fun kill(id: String) {
        runCatching { YoutubeDL.getInstance().destroyProcessById(id) }
    }

    fun pause(id: String) {
        val t = repo.update(id) { if (it.status.waiting) it.copy(status = Status.PAUSED, speed = 0, eta = 0) else it }
        if (t?.status == Status.PAUSED) kill(id)
    }

    fun resume(id: String) {
        repo.update(id) {
            if (it.status == Status.PAUSED || it.status == Status.ERROR || it.status == Status.CANCELED)
                it.copy(status = Status.QUEUED, error = null, stage = null) else it
        }
        DownloadService.start(app)
    }

    fun retry(id: String) = resume(id)

    fun cancel(id: String) {
        val t = repo.update(id) {
            if (it.status.waiting || it.status == Status.PAUSED) it.copy(status = Status.CANCELED, speed = 0, eta = 0) else it
        }
        if (t?.status == Status.CANCELED) {
            kill(id)
            app.scope.launch(Dispatchers.IO) { Downloader.workDir(app, id).deleteRecursively() }
        }
    }

    fun remove(ids: Collection<String>, deleteFiles: Boolean = false) {
        val tasks = repo.tasks.value.filter { it.id in ids }
        tasks.forEach { if (it.status.waiting) kill(it.id) }
        repo.remove(ids.toSet())
        app.scope.launch(Dispatchers.IO) {
            tasks.forEach { t ->
                Downloader.workDir(app, t.id).deleteRecursively()
                if (deleteFiles) t.files.forEach { runCatching { app.contentResolver.delete(Uri.parse(it), null, null) } }
            }
        }
    }

    fun group(groupId: String) = repo.tasks.value.filter { it.groupId == groupId }

    fun pauseAll(ids: Collection<String>? = null) =
        (ids ?: repo.tasks.value.map { it.id }).forEach { pause(it) }

    fun resumeAll(ids: Collection<String>? = null) {
        val set = ids?.toSet()
        repo.updateWhere({ (set == null || it.id in set) && it.status == Status.PAUSED }) { it.copy(status = Status.QUEUED) }
        DownloadService.start(app)
    }

    fun clearFinished() {
        remove(repo.tasks.value.filter { it.status == Status.DONE || it.status == Status.CANCELED }.map { it.id })
    }
}
