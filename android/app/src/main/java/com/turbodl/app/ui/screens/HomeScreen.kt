package com.turbodl.app.ui.screens

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.ContentPaste
import androidx.compose.material.icons.rounded.DeleteSweep
import androidx.compose.material.icons.rounded.ExpandLess
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material.icons.rounded.HighQuality
import androidx.compose.material.icons.rounded.Link
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.turbodl.app.R
import com.turbodl.app.TurboApp
import com.turbodl.app.data.DownloadTask
import com.turbodl.app.data.LinkRequest
import com.turbodl.app.data.QUALITIES
import com.turbodl.app.data.Status
import com.turbodl.app.engine.EngineState
import com.turbodl.app.engine.YtDlp
import com.turbodl.app.ui.Logo
import com.turbodl.app.ui.PrimaryButton
import com.turbodl.app.ui.RoundAction
import com.turbodl.app.ui.SegmentedBar
import com.turbodl.app.ui.Thumb
import com.turbodl.app.ui.Turbo
import com.turbodl.app.ui.qualityLabel
import com.turbodl.app.util.Fmt
import com.turbodl.app.util.Links

private sealed interface Entry {
    val key: String

    data class Single(val t: DownloadTask) : Entry { override val key get() = t.id }
    data class Group(val id: String, val title: String, val tasks: List<DownloadTask>, val expanded: Boolean) : Entry {
        override val key get() = "g:$id"
    }
    data class Child(val t: DownloadTask, val last: Boolean) : Entry { override val key get() = t.id }
}

private val FILTERS = listOf("all", "active", "done", "failed")

private fun matches(t: DownloadTask, f: String) = when (f) {
    "active" -> t.status.waiting || t.status == Status.PAUSED
    "done" -> t.status == Status.DONE
    "failed" -> t.status == Status.ERROR || t.status == Status.CANCELED
    else -> true
}

private fun buildEntries(tasks: List<DownloadTask>, filter: String, expanded: Set<String>): List<Entry> {
    val groups = tasks.filter { it.groupId != null }.groupBy { it.groupId!! }
    val seen = HashSet<String>()
    val out = ArrayList<Entry>()
    for (t in tasks.asReversed()) {   // newest on top
        val gid = t.groupId
        if (gid == null) {
            if (matches(t, filter)) out += Entry.Single(t)
        } else if (seen.add(gid)) {
            val kids = groups[gid].orEmpty().sortedBy { it.index }
            val shown = kids.filter { matches(it, filter) }
            if (shown.isEmpty()) continue
            val open = gid in expanded
            out += Entry.Group(gid, kids.first().groupTitle.orEmpty(), kids, open)
            if (open) shown.forEachIndexed { i, k -> out += Entry.Child(k, i == shown.lastIndex) }
        }
    }
    return out
}

@Composable
fun statusLabel(s: Status): String = stringResource(
    when (s) {
        Status.QUEUED -> R.string.st_queued
        Status.FETCHING -> R.string.st_fetching
        Status.DOWNLOADING -> R.string.st_downloading
        Status.PROCESSING -> R.string.st_processing
        Status.DONE -> R.string.st_done
        Status.PAUSED -> R.string.st_paused
        Status.ERROR -> R.string.st_error
        Status.CANCELED -> R.string.st_canceled
    }
)

@Composable
private fun statusColor(s: Status): Color {
    val c = Turbo.colors
    return when (s) {
        Status.DONE -> c.ok
        Status.ERROR -> c.err
        Status.PAUSED -> c.paused
        Status.QUEUED, Status.CANCELED -> c.muted
        else -> c.accent
    }
}

fun copyText(context: Context, text: String) {
    context.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("TurboDL", text))
    Toast.makeText(context, R.string.copied, Toast.LENGTH_SHORT).show()
}

private fun openFile(context: Context, t: DownloadTask) {
    val uri = t.files.firstOrNull() ?: return
    try {
        context.startActivity(
            Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse(uri), t.mime ?: "video/*")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        )
    } catch (_: ActivityNotFoundException) {
        Toast.makeText(context, R.string.cant_open, Toast.LENGTH_SHORT).show()
    }
}

private fun shareFile(context: Context, t: DownloadTask) {
    val uri = t.files.firstOrNull() ?: return
    val send = Intent(Intent.ACTION_SEND).setType(t.mime ?: "video/*")
        .putExtra(Intent.EXTRA_STREAM, Uri.parse(uri)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    context.startActivity(Intent.createChooser(send, null))
}

@Composable
fun HomeScreen(onRequest: (LinkRequest) -> Unit, onSearch: (String) -> Unit, onMessage: (String) -> Unit) {
    val app = TurboApp.instance
    val c = Turbo.colors
    val tasks by app.repo.tasks.collectAsStateWithLifecycle()
    val engine by YtDlp.state.collectAsStateWithLifecycle()
    var filter by rememberSaveable { mutableStateOf("all") }
    var expanded by remember { mutableStateOf(setOf<String>()) }
    val entries = remember(tasks, filter, expanded) { buildEntries(tasks, filter, expanded) }
    val counts = remember(tasks) { FILTERS.associateWith { f -> tasks.count { matches(it, f) } } }
    val speed = tasks.sumOf { if (it.status == Status.DOWNLOADING) it.speed else 0L }
    val running = tasks.count { it.status.active }

    LazyColumn(
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 24.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item(key = "header") { Header(speed, running) }
        item(key = "link") { LinkCard(onRequest, onSearch, onMessage) }
        if (engine !is EngineState.Ready) item(key = "engine") { EngineBanner(engine) }
        item(key = "filters") {
            FilterRow(filter, counts, { filter = it }, onPauseAll = { app.controller.pauseAll() },
                onResumeAll = { app.controller.resumeAll() }, onClear = { app.controller.clearFinished() })
        }
        if (entries.isEmpty()) {
            item(key = "empty") { EmptyState(tasks.isEmpty()) }
        }
        items(entries, key = { it.key }) { e ->
            when (e) {
                is Entry.Single -> TaskCard(e.t)
                is Entry.Child -> Box(Modifier.padding(start = 18.dp)) { TaskCard(e.t, compact = true) }
                is Entry.Group -> GroupCard(e) {
                    expanded = if (e.id in expanded) expanded - e.id else expanded + e.id
                }
            }
        }
    }
}

@Composable
private fun Header(speed: Long, running: Int) {
    val c = Turbo.colors
    Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Logo(42.dp)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text("TurboDL", fontWeight = FontWeight.Bold, fontSize = 22.sp, color = c.text)
            Text(stringResource(R.string.tagline), fontSize = 12.sp, color = c.muted)
        }
        Column(horizontalAlignment = Alignment.End) {
            Text(Fmt.speed(speed), fontWeight = FontWeight.Bold, fontSize = 24.sp, color = c.accent)
            Text(
                if (running > 0) stringResource(R.string.speed_running, running) else stringResource(R.string.speed_now),
                fontSize = 11.sp, color = c.muted,
            )
        }
    }
}

@Composable
private fun LinkCard(onRequest: (LinkRequest) -> Unit, onSearch: (String) -> Unit, onMessage: (String) -> Unit) {
    val app = TurboApp.instance
    val c = Turbo.colors
    val context = LocalContext.current
    val focus = LocalFocusManager.current
    var text by rememberSaveable { mutableStateOf("") }
    val defaultQ by app.settings.quality.flow.collectAsStateWithLifecycle()
    var quality by rememberSaveable(defaultQ) { mutableStateOf(defaultQ) }
    val added = stringResource(R.string.added)

    fun go() {
        val t = text.trim()
        if (t.isEmpty()) return
        focus.clearFocus()
        val url = Links.extract(t)
        when {
            url != null && Links.isVideoInPlaylist(url) -> onRequest(LinkRequest(url))
            url != null -> {
                app.controller.add(LinkRequest(url), quality)
                onMessage(added)
            }
            else -> onSearch(t)
        }
        text = ""
    }

    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).background(c.surface).padding(14.dp),
    ) {
        Row(
            Modifier.fillMaxWidth().height(56.dp).clip(RoundedCornerShape(16.dp)).background(c.raised)
                .padding(start = 14.dp, end = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(Icons.Rounded.Link, null, tint = c.muted, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(10.dp))
            Box(Modifier.weight(1f), contentAlignment = Alignment.CenterStart) {
                if (text.isEmpty()) Text(
                    stringResource(R.string.link_hint), color = c.muted, fontSize = 14.sp,
                    maxLines = 1, overflow = TextOverflow.Ellipsis,
                )
                BasicTextField(
                    value = text, onValueChange = { text = it }, singleLine = true,
                    textStyle = TextStyle(color = c.text, fontSize = 15.sp, fontFamily = com.turbodl.app.ui.Readex),
                    cursorBrush = SolidColor(c.accent),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Go),
                    keyboardActions = KeyboardActions(onGo = { go() }),
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            if (text.isEmpty()) {
                RoundAction(Icons.Rounded.ContentPaste, stringResource(R.string.paste), {
                    val clip = context.getSystemService(ClipboardManager::class.java).primaryClip
                    text = clip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(context)?.toString()?.trim().orEmpty()
                })
            } else {
                RoundAction(Icons.Rounded.Close, stringResource(R.string.clear), { text = "" }, tint = c.muted)
            }
        }
        Spacer(Modifier.height(10.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            QualityPicker(quality, { quality = it }, Modifier.weight(1f))
            Spacer(Modifier.width(10.dp))
            PrimaryButton(stringResource(R.string.download), { go() })
        }
    }
}

@Composable
private fun QualityPicker(value: String, onChange: (String) -> Unit, modifier: Modifier = Modifier) {
    val c = Turbo.colors
    var open by remember { mutableStateOf(false) }
    Box(modifier) {
        Row(
            Modifier.fillMaxWidth().height(52.dp).clip(RoundedCornerShape(16.dp)).background(c.raised)
                .clickable { open = true }.padding(horizontal = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                if (value == "audio") Icons.Rounded.MusicNote else Icons.Rounded.HighQuality, null,
                tint = c.muted, modifier = Modifier.size(20.dp),
            )
            Spacer(Modifier.width(10.dp))
            Text(qualityLabel(value), color = c.text, fontSize = 14.sp, modifier = Modifier.weight(1f), maxLines = 1)
            Icon(Icons.Rounded.ExpandMore, null, tint = c.muted)
        }
        DropdownMenu(open, { open = false }, containerColor = c.raised) {
            QUALITIES.forEach { q ->
                DropdownMenuItem(
                    text = { Text(qualityLabel(q), fontWeight = if (q == value) FontWeight.Bold else FontWeight.Normal) },
                    onClick = { onChange(q); open = false },
                )
            }
        }
    }
}

@Composable
private fun EngineBanner(state: EngineState) {
    val c = Turbo.colors
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(c.raised).padding(14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (state is EngineState.Loading) {
            CircularProgressIndicator(Modifier.size(18.dp), color = c.accent, strokeWidth = 2.dp)
            Spacer(Modifier.width(12.dp))
            Text(stringResource(R.string.engine_loading), color = c.text, fontSize = 13.sp)
        } else if (state is EngineState.Failed) {
            Text(stringResource(R.string.engine_failed, state.message), color = c.err, fontSize = 13.sp)
        }
    }
}

@Composable
private fun FilterRow(
    filter: String, counts: Map<String, Int>, onFilter: (String) -> Unit,
    onPauseAll: () -> Unit, onResumeAll: () -> Unit, onClear: () -> Unit,
) {
    val c = Turbo.colors
    var menu by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        LazyRow(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            items(FILTERS) { f ->
                val sel = f == filter
                val n = counts[f] ?: 0
                Row(
                    Modifier.clip(RoundedCornerShape(12.dp)).background(if (sel) c.surface else Color.Transparent)
                        .clickable { onFilter(f) }.padding(horizontal = 14.dp, vertical = 9.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        stringResource(
                            when (f) {
                                "active" -> R.string.f_active
                                "done" -> R.string.f_done
                                "failed" -> R.string.f_failed
                                else -> R.string.f_all
                            }
                        ),
                        color = if (sel) c.text else c.muted, fontSize = 14.sp,
                        fontWeight = if (sel) FontWeight.Bold else FontWeight.Medium,
                    )
                    if (n > 0) {
                        Spacer(Modifier.width(6.dp))
                        Text("$n", color = if (sel) c.accent else c.muted, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
        Box {
            RoundAction(Icons.Rounded.MoreVert, stringResource(R.string.a_more), { menu = true }, tint = c.muted)
            DropdownMenu(menu, { menu = false }, containerColor = c.raised) {
                DropdownMenuItem({ Text(stringResource(R.string.a_pause_all)) }, { onPauseAll(); menu = false },
                    leadingIcon = { Icon(Icons.Rounded.Pause, null) })
                DropdownMenuItem({ Text(stringResource(R.string.a_resume_all)) }, { onResumeAll(); menu = false },
                    leadingIcon = { Icon(Icons.Rounded.PlayArrow, null) })
                DropdownMenuItem({ Text(stringResource(R.string.a_clear_done)) }, { onClear(); menu = false },
                    leadingIcon = { Icon(Icons.Rounded.DeleteSweep, null) })
            }
        }
    }
}

@Composable
private fun EmptyState(nothingAtAll: Boolean) {
    val c = Turbo.colors
    Column(
        Modifier.fillMaxWidth().padding(top = 48.dp, bottom = 24.dp, start = 24.dp, end = 24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        if (nothingAtAll) {
            Logo(72.dp)
            Spacer(Modifier.height(18.dp))
            Text(stringResource(R.string.empty_title), fontWeight = FontWeight.Bold, fontSize = 20.sp, color = c.text)
            Spacer(Modifier.height(8.dp))
            Text(
                stringResource(R.string.empty_text), color = c.muted, fontSize = 14.sp,
                textAlign = TextAlign.Center, lineHeight = 22.sp,
            )
        } else {
            Text(stringResource(R.string.empty_filter), color = c.muted, fontSize = 15.sp)
        }
    }
}

@Composable
private fun CardBox(compact: Boolean, content: @Composable () -> Unit) {
    val c = Turbo.colors
    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(if (compact) 18.dp else 22.dp))
            .background(c.surface).padding(if (compact) 12.dp else 14.dp).animateContentSize(),
    ) { content() }
}

@Composable
private fun TaskCard(t: DownloadTask, compact: Boolean = false) {
    val app = TurboApp.instance
    val ctl = app.controller
    val c = Turbo.colors
    val context = LocalContext.current
    var menu by remember { mutableStateOf(false) }
    val color = statusColor(t.status)
    CardBox(compact) {
        Row {
            Thumb(
                t.thumbnail, Modifier.width(if (compact) 104.dp else 124.dp), t.duration, audio = t.quality == "audio",
            )
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    (if (t.index > 0) "${t.index}. " else "") + t.title.ifBlank { t.url },
                    color = c.text, fontWeight = FontWeight.SemiBold, fontSize = if (compact) 13.5.sp else 14.5.sp,
                    maxLines = 2, overflow = TextOverflow.Ellipsis, lineHeight = 20.sp,
                )
                Spacer(Modifier.height(4.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(Links.host(t.url), color = c.muted, fontSize = 12.sp, maxLines = 1)
                    Text(qualityLabel(t.quality), color = c.muted, fontSize = 12.sp)
                    if (t.total > 0) Text(Fmt.size(t.total), color = c.muted, fontSize = 12.sp)
                }
            }
        }
        Spacer(Modifier.height(12.dp))
        SegmentedBar(
            if (t.status == Status.DONE) 1f else t.progress, color = color,
            segments = if (compact) 14 else 18,
        )
        Spacer(Modifier.height(8.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                if (t.status == Status.DOWNLOADING && t.speed > 0) {
                    Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(Fmt.speed(t.speed), color = c.accent, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        if (t.eta > 0) Text(stringResource(R.string.left, Fmt.time(t.eta)), color = c.muted, fontSize = 12.sp)
                        t.stage?.let { stageLabel(it) }?.let { Text(it, color = c.muted, fontSize = 12.sp) }
                    }
                } else {
                    val label = t.stage?.takeIf { t.status == Status.PROCESSING }?.let { stageLabel(it) } ?: statusLabel(t.status)
                    Text(label, color = color, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                    if (t.status == Status.ERROR && !t.error.isNullOrBlank()) {
                        Text(t.error, color = c.muted, fontSize = 11.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    }
                }
            }
            when (t.status) {
                Status.QUEUED, Status.FETCHING, Status.DOWNLOADING, Status.PROCESSING ->
                    RoundAction(Icons.Rounded.Pause, stringResource(R.string.a_pause), { ctl.pause(t.id) })
                Status.PAUSED -> RoundAction(Icons.Rounded.PlayArrow, stringResource(R.string.a_resume), { ctl.resume(t.id) })
                Status.ERROR, Status.CANCELED ->
                    RoundAction(Icons.Rounded.Refresh, stringResource(R.string.a_retry), { ctl.retry(t.id) }, tint = c.accent)
                Status.DONE -> {
                    RoundAction(Icons.Rounded.Share, stringResource(R.string.a_share), { shareFile(context, t) })
                    RoundAction(Icons.Rounded.PlayArrow, stringResource(R.string.a_open), { openFile(context, t) }, tint = c.accent)
                }
            }
            Box {
                RoundAction(Icons.Rounded.MoreVert, stringResource(R.string.a_more), { menu = true }, tint = c.muted)
                DropdownMenu(menu, { menu = false }, containerColor = c.raised) {
                    if (t.status.waiting || t.status == Status.PAUSED) {
                        DropdownMenuItem({ Text(stringResource(R.string.a_cancel)) }, { ctl.cancel(t.id); menu = false })
                    }
                    DropdownMenuItem({ Text(stringResource(R.string.a_copy_link)) }, { copyText(context, t.url); menu = false })
                    if (!t.error.isNullOrBlank()) {
                        DropdownMenuItem({ Text(stringResource(R.string.a_copy_error)) }, { copyText(context, t.error); menu = false })
                    }
                    DropdownMenuItem({ Text(stringResource(R.string.a_remove)) }, { ctl.remove(listOf(t.id)); menu = false })
                    if (t.files.isNotEmpty()) {
                        DropdownMenuItem(
                            { Text(stringResource(R.string.a_delete_file), color = c.err) },
                            { ctl.remove(listOf(t.id), deleteFiles = true); menu = false },
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun stageLabel(stage: String): String? = when (stage) {
    "video" -> stringResource(R.string.stage_video)
    "audio" -> stringResource(R.string.stage_audio)
    "merging" -> stringResource(R.string.stage_merging)
    "converting" -> stringResource(R.string.stage_converting)
    "saving" -> stringResource(R.string.stage_saving)
    else -> null
}

@Composable
private fun GroupCard(g: Entry.Group, onToggle: () -> Unit) {
    val app = TurboApp.instance
    val c = Turbo.colors
    val tasks = g.tasks
    val done = tasks.count { it.status == Status.DONE }
    val failed = tasks.count { it.status == Status.ERROR }
    val active = tasks.filter { it.status.active }
    val speed = active.sumOf { it.speed }
    val paused = tasks.any { it.status == Status.PAUSED }
    val waiting = tasks.any { it.status.waiting }
    val shown = tasks.take(80)
    val values = shown.map { if (it.status == Status.DONE || it.status == Status.ERROR) 1f else it.progress }
    val colors = shown.map { statusColor(it.status) }
    CardBox(false) {
        Row(Modifier.clickable(onClick = onToggle)) {
            Box(Modifier.width(124.dp).padding(top = 8.dp)) {
                // two cards peeking behind the cover: reads as "a stack of videos"
                Box(
                    Modifier.matchParentSize().padding(horizontal = 12.dp).offset(y = (-8).dp)
                        .clip(RoundedCornerShape(10.dp)).background(c.line.copy(alpha = 0.55f))
                )
                Box(
                    Modifier.matchParentSize().padding(horizontal = 6.dp).offset(y = (-4).dp)
                        .clip(RoundedCornerShape(10.dp)).background(c.line)
                )
                Thumb(tasks.firstOrNull { it.thumbnail != null }?.thumbnail, Modifier.fillMaxWidth())
                Text(
                    "${tasks.size}", color = Color.White, fontSize = 11.sp, fontWeight = FontWeight.Bold,
                    modifier = Modifier.align(Alignment.TopStart).padding(6.dp)
                        .background(Color(0xC0000000), RoundedCornerShape(6.dp)).padding(horizontal = 7.dp, vertical = 1.dp),
                )
            }
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    g.title, color = c.text, fontWeight = FontWeight.SemiBold, fontSize = 14.5.sp,
                    maxLines = 2, overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(4.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(stringResource(R.string.items, tasks.size), color = c.muted, fontSize = 12.sp)
                    Text(stringResource(R.string.n_done, done), color = if (done > 0) c.ok else c.muted, fontSize = 12.sp)
                    if (failed > 0) Text(stringResource(R.string.n_failed, failed), color = c.err, fontSize = 12.sp)
                }
            }
        }
        Spacer(Modifier.height(12.dp))
        SegmentedBar(0f, values = values, colors = colors)
        Spacer(Modifier.height(8.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                if (speed > 0) {
                    Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(Fmt.speed(speed), color = c.accent, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        Text(stringResource(R.string.speed_running, active.size), color = c.muted, fontSize = 12.sp)
                    }
                } else {
                    val s = when {
                        done == tasks.size -> Status.DONE
                        active.isNotEmpty() -> Status.DOWNLOADING
                        waiting -> Status.QUEUED
                        paused -> Status.PAUSED
                        failed > 0 -> Status.ERROR
                        else -> Status.DONE
                    }
                    Text("${statusLabel(s)}  $done/${tasks.size}", color = statusColor(s), fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                }
            }
            val ids = tasks.map { it.id }
            if (waiting) RoundAction(Icons.Rounded.Pause, stringResource(R.string.a_pause_all), { app.controller.pauseAll(ids) })
            else if (paused) RoundAction(Icons.Rounded.PlayArrow, stringResource(R.string.a_resume_all), { app.controller.resumeAll(ids) })
            else if (done > 0) RoundAction(Icons.Rounded.Folder, stringResource(R.string.a_expand), onToggle)
            RoundAction(
                if (g.expanded) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                stringResource(if (g.expanded) R.string.a_collapse else R.string.a_expand), onToggle, tint = c.muted,
            )
        }
    }
}
