package com.turbodl.app

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.widget.Toast
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.turbodl.app.data.LinkRequest
import com.turbodl.app.engine.YtDlp
import com.turbodl.app.ui.QualitySheet
import com.turbodl.app.ui.TurboTheme
import com.turbodl.app.util.Links
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Share target. "Share > TurboDL" from YouTube (or any app) opens a sheet over that app:
 * pick quality, press Download, and you are back where you were while it downloads.
 */
class ShareActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val text = intent?.getStringExtra(Intent.EXTRA_TEXT)
        val url = Links.extract(text) ?: Links.extract(intent?.getStringExtra(Intent.EXTRA_SUBJECT))
        if (intent?.action != Intent.ACTION_SEND || url == null) {
            Toast.makeText(this, R.string.no_link, Toast.LENGTH_SHORT).show()
            finish()
            return
        }
        // YouTube puts the video title in EXTRA_SUBJECT
        val subject = intent.getStringExtra(Intent.EXTRA_SUBJECT)?.takeIf { it.isNotBlank() && Links.extract(it) == null }
        enableEdgeToEdge(SystemBarStyle.dark(Color.TRANSPARENT), SystemBarStyle.dark(Color.TRANSPARENT))
        val app = application as TurboApp
        setContent {
            val theme by app.settings.theme.flow.collectAsStateWithLifecycle()
            TurboTheme(theme) {
                var req by remember { mutableStateOf(LinkRequest(url, subject, Links.youtubeThumb(url))) }
                LaunchedEffect(url) {
                    if (Links.youtubeId(url) != null) {
                        withContext(Dispatchers.IO) { YtDlp.youtubeTitle(url) }?.let { req = req.copy(title = it) }
                    }
                }
                QualitySheet(
                    request = req,
                    defaultQuality = app.settings.quality.value,
                    onDismiss = { finish() },
                    onConfirm = { q, whole ->
                        app.controller.add(req, q, whole)
                        Toast.makeText(this, R.string.added, Toast.LENGTH_SHORT).show()
                        finish()
                    },
                )
            }
        }
    }
}
