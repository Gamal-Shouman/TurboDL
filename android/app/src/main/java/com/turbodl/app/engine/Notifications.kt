package com.turbodl.app.engine

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.app.Notification
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.turbodl.app.MainActivity
import com.turbodl.app.R
import com.turbodl.app.data.DownloadTask
import com.turbodl.app.data.Status
import com.turbodl.app.util.Fmt

object Notifications {
    const val PROGRESS_ID = 1
    private const val CH_PROGRESS = "progress"
    private const val CH_DONE = "done"
    private const val ACCENT = 0xFFFFB627.toInt()

    fun createChannels(context: Context) {
        val nm = context.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CH_PROGRESS, context.getString(R.string.ch_progress), NotificationManager.IMPORTANCE_LOW)
                .apply { setShowBadge(false) }
        )
        nm.createNotificationChannel(
            NotificationChannel(CH_DONE, context.getString(R.string.ch_done), NotificationManager.IMPORTANCE_DEFAULT)
        )
    }

    private fun openApp(context: Context) = PendingIntent.getActivity(
        context, 0, Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    fun progress(context: Context, tasks: List<DownloadTask>): Notification {
        val active = tasks.filter { it.status.active }
        val speed = active.sumOf { it.speed }
        val title = if (active.isEmpty()) context.getString(R.string.n_preparing)
        else context.getString(R.string.n_running, active.size)
        val first = active.firstOrNull { it.status == Status.DOWNLOADING }
        val text = listOfNotNull(
            Fmt.speed(speed).takeIf { speed > 0 },
            first?.title?.takeIf { it.isNotBlank() },
        ).joinToString("  ")
        val pct = if (active.isEmpty()) 0 else (active.sumOf { it.progress.toDouble() } / active.size * 100).toInt()
        val pause = PendingIntent.getService(
            context, 1, Intent(context, DownloadService::class.java).setAction(DownloadService.ACTION_PAUSE_ALL),
            PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(context, CH_PROGRESS)
            .setSmallIcon(R.drawable.ic_notification)
            .setColor(ACCENT)
            .setContentTitle(title)
            .setContentText(text)
            .setOnlyAlertOnce(true)
            .setOngoing(true)
            .setSilent(true)
            .setProgress(100, pct, active.isEmpty())
            .setContentIntent(openApp(context))
            .addAction(0, context.getString(R.string.a_pause_all), pause)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .build()
    }

    private fun canPost(context: Context) =
        ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    @Suppress("MissingPermission")
    fun update(context: Context, tasks: List<DownloadTask>) {
        if (canPost(context)) NotificationManagerCompat.from(context).notify(PROGRESS_ID, progress(context, tasks))
    }

    @Suppress("MissingPermission")
    private fun post(context: Context, id: Int, title: String, text: String, open: PendingIntent) {
        if (!canPost(context)) return
        val n = NotificationCompat.Builder(context, CH_DONE)
            .setSmallIcon(R.drawable.ic_notification)
            .setColor(ACCENT)
            .setContentTitle(title)
            .setContentText(text)
            .setAutoCancel(true)
            .setContentIntent(open)
            .build()
        NotificationManagerCompat.from(context).notify(id, n)
    }

    fun done(context: Context, t: DownloadTask) {
        val uri = t.files.firstOrNull()
        val open = if (uri != null) PendingIntent.getActivity(
            context, t.id.hashCode(),
            Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse(uri), t.mime)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE,
        ) else openApp(context)
        post(context, t.id.hashCode(), context.getString(R.string.n_finished), t.title, open)
    }

    fun failed(context: Context, t: DownloadTask) =
        post(context, t.id.hashCode(), context.getString(R.string.n_failed_title), t.title.ifBlank { t.url }, openApp(context))

    fun groupDone(context: Context, tasks: List<DownloadTask>) {
        val first = tasks.firstOrNull() ?: return
        val ok = tasks.count { it.status == Status.DONE }
        post(
            context, (first.groupId ?: first.id).hashCode(), context.getString(R.string.n_finished),
            "${first.groupTitle.orEmpty()}  ${context.getString(R.string.n_done, ok)}", openApp(context),
        )
    }
}
