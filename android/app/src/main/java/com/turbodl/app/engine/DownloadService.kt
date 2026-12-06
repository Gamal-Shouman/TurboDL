package com.turbodl.app.engine

import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import androidx.core.content.ContextCompat
import com.turbodl.app.TurboApp
import com.turbodl.app.data.DownloadTask
import com.turbodl.app.data.Status
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch
import java.util.concurrent.ConcurrentHashMap

/**
 * Foreground service that keeps downloads running with the screen off or the app closed.
 * Runs up to "At once" tasks together and stops itself when the queue is empty.
 */
class DownloadService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val running = ConcurrentHashMap<String, Job>()
    private val app get() = application as TurboApp
    private var loopStarted = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startForeground(
            Notifications.PROGRESS_ID,
            Notifications.progress(this, app.repo.tasks.value),
            ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC,
        )
        if (intent?.action == ACTION_PAUSE_ALL) app.controller.pauseAll()
        if (!loopStarted) {
            loopStarted = true
            scope.launch { loop() }
        }
        return START_NOT_STICKY
    }

    private suspend fun loop() {
        scope.launch {
            combine(app.repo.tasks, app.settings.parallel.flow) { _, _ -> }.collect { schedule() }
        }
        scope.launch {   // live notification, once a second
            while (true) {
                Notifications.update(this@DownloadService, app.repo.tasks.value)
                delay(1000)
            }
        }
        var idle = 0
        while (true) {
            delay(1500)
            val pending = app.repo.tasks.value.any { it.status.waiting }
            idle = if (running.isEmpty() && !pending) idle + 1 else 0
            if (idle >= 2) {
                app.repo.writeNow()
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf()
                return
            }
        }
    }

    @Synchronized
    private fun schedule() {
        val limit = app.settings.parallel.value.coerceAtLeast(1)
        for (t in app.repo.tasks.value) {
            if (running.size >= limit) break
            if (t.status != Status.QUEUED || running.containsKey(t.id)) continue
            val job = scope.launch(Dispatchers.IO, start = CoroutineStart.LAZY) {
                try {
                    run(t.id)
                } finally {
                    running.remove(t.id)
                    schedule()
                }
            }
            running[t.id] = job
            job.start()
        }
    }

    private suspend fun run(id: String) {
        if (!YtDlp.await()) {
            val msg = (YtDlp.state.value as? EngineState.Failed)?.message ?: "engine"
            app.repo.update(id) { it.copy(status = Status.ERROR, error = msg) }
            return
        }
        val t = app.repo.get(id) ?: return
        if (t.status != Status.QUEUED) return
        if (!t.resolved) {
            try {
                Downloader.expand(app, t)
            } catch (e: Throwable) {
                app.repo.update(id) { it.copy(status = Status.ERROR, error = e.message ?: "playlist") }
            }
            return
        }
        Downloader.download(app, t, ::finished)
    }

    private fun finished(t: DownloadTask) {
        if (t.status == Status.DONE && t.groupId == null) Notifications.done(this, t)
        if (t.status == Status.ERROR) Notifications.failed(this, t)
        if (t.groupId != null) {
            val siblings = app.repo.tasks.value.filter { it.groupId == t.groupId }
            if (siblings.none { it.status.waiting || it.status == Status.PAUSED }) Notifications.groupDone(this, siblings)
        }
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    companion object {
        const val ACTION_PAUSE_ALL = "com.turbodl.app.PAUSE_ALL"

        fun start(context: Context) {
            ContextCompat.startForegroundService(context, Intent(context, DownloadService::class.java))
        }
    }
}
