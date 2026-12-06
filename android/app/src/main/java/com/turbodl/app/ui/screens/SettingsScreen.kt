package com.turbodl.app.ui.screens

import android.content.Intent
import android.net.Uri
import androidx.appcompat.app.AppCompatDelegate
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Remove
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.os.LocaleListCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.turbodl.app.BuildConfig
import com.turbodl.app.R
import com.turbodl.app.TurboApp
import com.turbodl.app.data.Pref
import com.turbodl.app.engine.YtDlp
import com.turbodl.app.ui.Choice
import com.turbodl.app.ui.Logo
import com.turbodl.app.ui.QualityChoices
import com.turbodl.app.ui.Turbo
import kotlinx.coroutines.launch

@Composable
fun SettingsScreen() {
    val s = TurboApp.instance.settings
    val c = Turbo.colors
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Section(stringResource(R.string.s_downloads)) {
            Stepper(stringResource(R.string.s_parallel), stringResource(R.string.s_parallel_desc), s.parallel, 1..8)
            Divider()
            Stepper(stringResource(R.string.s_connections), stringResource(R.string.s_connections_desc), s.connections, 1..16)
            Divider()
            Label(stringResource(R.string.s_quality))
            val q by s.quality.flow.collectAsStateWithLifecycle()
            QualityChoices(q) { s.quality.set(it) }
            Divider()
            Label(stringResource(R.string.s_audio_format))
            val a by s.audioFormat.flow.collectAsStateWithLifecycle()
            ChoiceRow(listOf("mp3" to "MP3", "m4a" to "M4A", "opus" to "Opus"), a) { s.audioFormat.set(it) }
            Divider()
            Toggle(stringResource(R.string.s_prefer_mp4), stringResource(R.string.s_prefer_mp4_desc), s.preferMp4)
            Divider()
            Toggle(stringResource(R.string.s_playlist_folder), stringResource(R.string.s_where), s.playlistFolder)
        }

        Section(stringResource(R.string.s_look)) {
            Label(stringResource(R.string.s_theme))
            val t by s.theme.flow.collectAsStateWithLifecycle()
            ChoiceRow(
                listOf(
                    "system" to stringResource(R.string.theme_system),
                    "dark" to stringResource(R.string.theme_dark),
                    "light" to stringResource(R.string.theme_light),
                ), t,
            ) { s.theme.set(it) }
            Divider()
            Label(stringResource(R.string.s_language))
            val current = remember { AppCompatDelegate.getApplicationLocales().toLanguageTags().take(2) }
            ChoiceRow(
                listOf("" to stringResource(R.string.lang_system), "ar" to "العربية", "en" to "English"), current,
            ) { tag ->
                AppCompatDelegate.setApplicationLocales(
                    if (tag.isEmpty()) LocaleListCompat.getEmptyLocaleList() else LocaleListCompat.forLanguageTags(tag)
                )
            }
        }

        Section(stringResource(R.string.s_engine)) { EngineRow() }

        About()
    }
}

@Composable
private fun Section(title: String, content: @Composable () -> Unit) {
    val c = Turbo.colors
    Column {
        Text(title, color = c.muted, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(start = 6.dp, bottom = 8.dp))
        Column(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(22.dp)).background(c.surface).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) { content() }
    }
}

@Composable
private fun Divider() = Box(Modifier.fillMaxWidth().height(1.dp).background(Turbo.colors.line.copy(alpha = 0.6f)))

@Composable
private fun Label(text: String) = Text(text, color = Turbo.colors.text, fontSize = 15.sp, fontWeight = FontWeight.Medium)

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ChoiceRow(options: List<Pair<String, String>>, selected: String, onSelect: (String) -> Unit) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        options.forEach { (k, label) -> Choice(label, k == selected) { onSelect(k) } }
    }
}

@Composable
private fun Stepper(title: String, desc: String, pref: Pref<Int>, range: IntRange) {
    val c = Turbo.colors
    val v by pref.flow.collectAsStateWithLifecycle()
    Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Label(title)
            Text(desc, color = c.muted, fontSize = 12.sp)
        }
        Row(
            Modifier.clip(RoundedCornerShape(14.dp)).background(c.raised),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            StepButton(Icons.Rounded.Remove, v > range.first) { pref.set(v - 1) }
            Text(
                "$v", color = c.accent, fontWeight = FontWeight.Bold, fontSize = 17.sp,
                modifier = Modifier.widthIn(min = 30.dp), textAlign = TextAlign.Center,
            )
            StepButton(Icons.Rounded.Add, v < range.last) { pref.set(v + 1) }
        }
    }
}

@Composable
private fun StepButton(icon: androidx.compose.ui.graphics.vector.ImageVector, enabled: Boolean, onClick: () -> Unit) {
    val c = Turbo.colors
    Box(
        Modifier.size(44.dp).clickable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { Icon(icon, null, tint = if (enabled) c.text else c.line) }
}

@Composable
private fun Toggle(title: String, desc: String, pref: Pref<Boolean>) {
    val c = Turbo.colors
    val v by pref.flow.collectAsStateWithLifecycle()
    Row(Modifier.clickable { pref.set(!v) }, verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Label(title)
            Text(desc, color = c.muted, fontSize = 12.sp)
        }
        Spacer(Modifier.width(12.dp))
        Switch(
            v, { pref.set(it) },
            colors = SwitchDefaults.colors(
                checkedTrackColor = c.accent, checkedThumbColor = c.onAccent,
                uncheckedTrackColor = c.raised, uncheckedThumbColor = c.muted, uncheckedBorderColor = c.line,
            ),
        )
    }
}

@Composable
private fun EngineRow() {
    val app = TurboApp.instance
    val c = Turbo.colors
    val scope = rememberCoroutineScope()
    val version by YtDlp.version.collectAsStateWithLifecycle()
    var state by remember { mutableStateOf(0) }   // 0 idle, 1 updating, 2 done, 3 failed
    Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Label("yt-dlp ${version ?: ""}")
            Text(
                when (state) {
                    2 -> stringResource(R.string.s_updated)
                    3 -> stringResource(R.string.s_update_failed)
                    else -> stringResource(R.string.s_auto_update_desc)
                },
                color = if (state == 3) c.err else c.muted, fontSize = 12.sp,
            )
        }
        Spacer(Modifier.width(12.dp))
        Box(
            Modifier.clip(RoundedCornerShape(12.dp)).background(c.accent)
                .clickable(enabled = state != 1) {
                    state = 1
                    scope.launch {
                        val ok = YtDlp.update(app)
                        if (ok) app.settings.lastUpdate.set(System.currentTimeMillis())
                        state = if (ok) 2 else 3
                    }
                }
                .padding(horizontal = 14.dp, vertical = 10.dp),
            contentAlignment = Alignment.Center,
        ) {
            if (state == 1) CircularProgressIndicator(Modifier.size(18.dp), color = c.onAccent, strokeWidth = 2.dp)
            else Text(stringResource(R.string.s_update), color = c.onAccent, fontWeight = FontWeight.Bold, fontSize = 13.sp)
        }
    }
    Divider()
    Toggle(stringResource(R.string.s_auto_update), stringResource(R.string.s_auto_update_desc), app.settings.autoUpdate)
}

@Composable
private fun About() {
    val c = Turbo.colors
    val context = LocalContext.current
    Column(
        Modifier.fillMaxWidth().padding(vertical = 18.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Logo(48.dp)
        Spacer(Modifier.height(10.dp))
        Text("TurboDL", color = c.text, fontWeight = FontWeight.Bold, fontSize = 17.sp)
        Text(stringResource(R.string.s_version, BuildConfig.VERSION_NAME), color = c.muted, fontSize = 12.sp)
        Spacer(Modifier.height(10.dp))
        Text(
            stringResource(R.string.s_privacy), color = c.muted, fontSize = 13.sp,
            textAlign = TextAlign.Center, modifier = Modifier.padding(horizontal = 24.dp),
        )
        Spacer(Modifier.height(12.dp))
        Text(
            stringResource(R.string.s_source), color = c.accent, fontWeight = FontWeight.SemiBold, fontSize = 13.sp,
            modifier = Modifier.clip(RoundedCornerShape(10.dp)).clickable {
                context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/Gamal-Shouman/TurboDL")))
            }.padding(8.dp),
        )
    }
}
