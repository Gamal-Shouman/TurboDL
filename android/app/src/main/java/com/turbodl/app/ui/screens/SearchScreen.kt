package com.turbodl.app.ui.screens

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.turbodl.app.R
import com.turbodl.app.TurboApp
import com.turbodl.app.data.LinkRequest
import com.turbodl.app.data.SearchResult
import com.turbodl.app.engine.YtDlp
import com.turbodl.app.ui.Readex
import com.turbodl.app.ui.RoundAction
import com.turbodl.app.ui.Thumb
import com.turbodl.app.ui.Turbo
import com.turbodl.app.util.Fmt
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

sealed interface SearchState {
    data object Idle : SearchState
    data object Loading : SearchState
    data object Empty : SearchState
    data object Failed : SearchState
    data class Results(val items: List<SearchResult>) : SearchState
}

class SearchViewModel : ViewModel() {
    var query by mutableStateOf("")
    var state by mutableStateOf<SearchState>(SearchState.Idle)
        private set
    private var job: Job? = null

    fun search(q: String = query) {
        val text = q.trim()
        if (text.isEmpty()) return
        query = text
        val app = TurboApp.instance
        app.settings.pushRecent(text)
        job?.cancel()
        state = SearchState.Loading
        job = viewModelScope.launch {
            state = try {
                val r = YtDlp.search(app, text)
                if (r.isEmpty()) SearchState.Empty else SearchState.Results(r)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Throwable) {
                SearchState.Failed
            }
        }
    }
}

@Composable
fun SearchScreen(vm: SearchViewModel, onRequest: (LinkRequest) -> Unit) {
    val c = Turbo.colors
    val focus = LocalFocusManager.current
    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier.padding(16.dp).fillMaxWidth().height(56.dp).clip(RoundedCornerShape(18.dp))
                .background(c.surface).padding(start = 16.dp, end = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(Icons.Rounded.Search, null, tint = c.muted)
            Spacer(Modifier.width(10.dp))
            Box(Modifier.weight(1f), contentAlignment = Alignment.CenterStart) {
                if (vm.query.isEmpty()) Text(stringResource(R.string.search_hint), color = c.muted, fontSize = 15.sp)
                BasicTextField(
                    value = vm.query, onValueChange = { vm.query = it }, singleLine = true,
                    textStyle = TextStyle(color = c.text, fontSize = 15.sp, fontFamily = Readex),
                    cursorBrush = SolidColor(c.accent),
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                    keyboardActions = KeyboardActions(onSearch = { focus.clearFocus(); vm.search() }),
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            if (vm.query.isNotEmpty()) RoundAction(Icons.Rounded.Close, stringResource(R.string.clear), { vm.query = "" }, tint = c.muted)
        }
        when (val s = vm.state) {
            SearchState.Idle -> Recent { focus.clearFocus(); vm.search(it) }
            SearchState.Loading -> Skeleton()
            SearchState.Empty -> Message(stringResource(R.string.search_none))
            SearchState.Failed -> Message(stringResource(R.string.search_failed), stringResource(R.string.retry)) { vm.search() }
            is SearchState.Results -> LazyColumn(
                contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                items(s.items, key = { it.id }) { r ->
                    ResultRow(r) { onRequest(LinkRequest(r.url, r.title, r.thumbnail, r.duration)) }
                }
            }
        }
    }
}

@Composable
private fun ResultRow(r: SearchResult, onClick: () -> Unit) {
    val c = Turbo.colors
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).clickable(onClick = onClick)) {
        Thumb(r.thumbnail, Modifier.width(156.dp), r.duration)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f).padding(top = 2.dp)) {
            Text(
                r.title, color = c.text, fontWeight = FontWeight.SemiBold, fontSize = 14.sp,
                maxLines = 2, overflow = TextOverflow.Ellipsis, lineHeight = 20.sp,
            )
            Spacer(Modifier.height(4.dp))
            if (r.channel.isNotBlank()) Text(r.channel, color = c.muted, fontSize = 12.sp, maxLines = 1)
            if (r.views > 0) Text(stringResource(R.string.views, Fmt.count(r.views)), color = c.muted, fontSize = 12.sp)
        }
        Box(
            Modifier.padding(top = 2.dp).size(40.dp).clip(RoundedCornerShape(12.dp)).background(c.accent)
                .clickable(onClick = onClick),
            contentAlignment = Alignment.Center,
        ) {
            Icon(Icons.Rounded.Download, stringResource(R.string.download), tint = c.onAccent, modifier = Modifier.size(22.dp))
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Recent(onPick: (String) -> Unit) {
    val c = Turbo.colors
    val recent = TurboApp.instance.settings.recent()
    Column(Modifier.padding(horizontal = 16.dp)) {
        if (recent.isEmpty()) {
            Text(
                stringResource(R.string.search_empty), color = c.muted, fontSize = 14.sp,
                modifier = Modifier.fillMaxWidth().padding(top = 40.dp), textAlign = TextAlign.Center,
            )
            return@Column
        }
        Text(stringResource(R.string.recent), color = c.muted, fontSize = 13.sp)
        Spacer(Modifier.height(10.dp))
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            recent.forEach { q ->
                Row(
                    Modifier.clip(RoundedCornerShape(12.dp)).background(c.surface).clickable { onPick(q) }
                        .padding(horizontal = 12.dp, vertical = 9.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(Icons.Rounded.History, null, tint = c.muted, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(q, color = c.text, fontSize = 13.sp, maxLines = 1)
                }
            }
        }
    }
}

@Composable
private fun Skeleton() {
    val c = Turbo.colors
    val t = rememberInfiniteTransition(label = "skeleton")
    val a by t.animateFloat(0.45f, 0.9f, infiniteRepeatable(tween(750), RepeatMode.Reverse), label = "alpha")
    Column(Modifier.padding(horizontal = 16.dp).alpha(a), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        repeat(6) {
            Row {
                Box(Modifier.width(156.dp).aspectRatio(16f / 9f).clip(RoundedCornerShape(12.dp)).background(c.surface))
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f).padding(top = 4.dp)) {
                    Box(Modifier.fillMaxWidth().height(14.dp).clip(RoundedCornerShape(6.dp)).background(c.surface))
                    Spacer(Modifier.height(8.dp))
                    Box(Modifier.fillMaxWidth(0.7f).height(14.dp).clip(RoundedCornerShape(6.dp)).background(c.surface))
                    Spacer(Modifier.height(10.dp))
                    Box(Modifier.fillMaxWidth(0.4f).height(10.dp).clip(RoundedCornerShape(5.dp)).background(c.surface))
                }
            }
        }
    }
}

@Composable
private fun Message(text: String, action: String? = null, onAction: () -> Unit = {}) {
    val c = Turbo.colors
    Column(Modifier.fillMaxWidth().padding(32.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Text(text, color = c.muted, fontSize = 14.sp, textAlign = TextAlign.Center)
        if (action != null) {
            Spacer(Modifier.height(14.dp))
            Text(
                action, color = c.onAccent, fontWeight = FontWeight.Bold,
                modifier = Modifier.clip(RoundedCornerShape(12.dp)).background(c.accent).clickable(onClick = onAction)
                    .padding(horizontal = 18.dp, vertical = 10.dp),
            )
        }
    }
}
