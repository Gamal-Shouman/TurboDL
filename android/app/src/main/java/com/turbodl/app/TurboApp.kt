package com.turbodl.app

import android.app.Application
import com.turbodl.app.data.AppSettings
import com.turbodl.app.data.DownloadRepository
import com.turbodl.app.engine.Controller
import com.turbodl.app.engine.DownloadService
import com.turbodl.app.engine.Notifications
import com.turbodl.app.engine.YtDlp
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

class TurboApp : Application() {
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    lateinit var settings: AppSettings
        private set
    lateinit var repo: DownloadRepository
        private set
    lateinit var controller: Controller
        private set

    override fun onCreate() {
        super.onCreate()
        instance = this
        settings = AppSettings(this)
        repo = DownloadRepository(this, scope)
        controller = Controller(this)
        Notifications.createChannels(this)
        scope.launch(Dispatchers.IO) {
            YtDlp.init(this@TurboApp)
            YtDlp.autoUpdate(this@TurboApp)
        }
    }

    /** Picks up downloads that were waiting when the app was last closed. */
    fun resumePending() {
        if (repo.tasks.value.any { it.status.waiting }) DownloadService.start(this)
    }

    companion object {
        lateinit var instance: TurboApp
            private set
    }
}
