package com.turbodl.app.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.Canvas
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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.SubcomposeAsyncImage
import com.turbodl.app.R
import com.turbodl.app.data.LinkRequest
import com.turbodl.app.data.QUALITIES
import com.turbodl.app.util.Fmt
import com.turbodl.app.util.Links

/** App mark: amber tile, petrol arrow made of three segments (the parallel download). */
@Composable
fun Logo(size: Dp = 40.dp) {
    val c = Turbo.colors
    Canvas(Modifier.size(size)) {
        val s = this.size.width
        drawRoundRect(c.accent, Offset(s * .04f, s * .04f), Size(s * .92f, s * .92f), CornerRadius(s * .26f))
        val ink = Color(0xFF0D3B40)
        val w = s * .16f
        val x = s * .5f - w / 2
        listOf(.19f to .11f, .33f to .11f, .47f to .07f).forEach { (y, h) ->
            drawRoundRect(ink, Offset(x, s * y), Size(w, s * h), CornerRadius(s * .025f))
        }
        val head = Path().apply {
            moveTo(s * .27f, s * .53f); lineTo(s * .73f, s * .53f); lineTo(s * .5f, s * .76f); close()
        }
        drawPath(head, ink)
        drawRoundRect(ink, Offset(s * .26f, s * .80f), Size(s * .48f, s * .065f), CornerRadius(s * .03f))
    }
}

/**
 * The signature element: progress drawn as separate segments.
 * Single video: segments fill in order. Playlist: one segment per video, colored by its state.
 */
@Composable
fun SegmentedBar(
    progress: Float,
    modifier: Modifier = Modifier,
    color: Color = Turbo.colors.accent,
    segments: Int = 18,
    values: List<Float>? = null,
    colors: List<Color>? = null,
    height: Dp = 6.dp,
) {
    val track = Turbo.colors.track
    val animated by animateFloatAsState(progress.coerceIn(0f, 1f), label = "progress")
    Canvas(modifier.fillMaxWidth().height(height)) {
        val n = values?.size ?: segments
        if (n == 0) return@Canvas
        val gap = (3.dp.toPx()).coerceAtMost(size.width / n / 3f)
        val w = (size.width - gap * (n - 1)) / n
        val r = CornerRadius(size.height / 2)
        val rtl = layoutDirection == LayoutDirection.Rtl
        for (i in 0 until n) {
            val x = if (rtl) size.width - (i + 1) * w - i * gap else i * (w + gap)
            drawRoundRect(track, Offset(x, 0f), Size(w, size.height), r)
            val f = values?.getOrNull(i) ?: (animated * n - i).coerceIn(0f, 1f)
            if (f > 0f) {
                val fw = (w * f).coerceAtLeast(minOf(size.height, w))
                val fx = if (rtl) x + w - fw else x
                drawRoundRect(colors?.getOrNull(i) ?: color, Offset(fx, 0f), Size(fw, size.height), r)
            }
        }
    }
}

@Composable
fun Thumb(
    url: String?,
    modifier: Modifier = Modifier,
    duration: Long = 0,
    audio: Boolean = false,
    corner: Dp = 12.dp,
) {
    val c = Turbo.colors
    Box(modifier.aspectRatio(16f / 9f).clip(RoundedCornerShape(corner)).background(c.raised)) {
        val placeholder = @Composable {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Icon(if (audio) Icons.Rounded.MusicNote else Icons.Rounded.PlayArrow, null, tint = c.muted)
            }
        }
        if (url != null) {
            SubcomposeAsyncImage(
                model = url, contentDescription = null, contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(), loading = { placeholder() }, error = { placeholder() },
            )
        } else placeholder()
        if (duration > 0) {
            Text(
                Fmt.time(duration), color = Color.White, fontSize = 10.sp, fontWeight = FontWeight.SemiBold,
                modifier = Modifier.align(Alignment.BottomEnd).padding(5.dp)
                    .background(Color(0xC0000000), RoundedCornerShape(5.dp)).padding(horizontal = 5.dp, vertical = 1.dp),
            )
        }
    }
}

@Composable
fun RoundAction(icon: ImageVector, label: String, onClick: () -> Unit, tint: Color = Turbo.colors.text) {
    IconButton(onClick = onClick, modifier = Modifier.size(40.dp)) {
        Icon(icon, contentDescription = label, tint = tint, modifier = Modifier.size(22.dp))
    }
}

@Composable
fun PrimaryButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    icon: ImageVector? = Icons.Rounded.Download,
    enabled: Boolean = true,
) {
    val c = Turbo.colors
    Button(
        onClick = onClick, enabled = enabled, modifier = modifier.heightIn(min = 52.dp),
        shape = RoundedCornerShape(16.dp),
        colors = ButtonDefaults.buttonColors(containerColor = c.accent, contentColor = c.onAccent),
        contentPadding = PaddingValues(horizontal = 22.dp),
    ) {
        if (icon != null) {
            Icon(icon, null, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(8.dp))
        }
        Text(text, fontWeight = FontWeight.Bold, fontSize = 16.sp)
    }
}

@Composable
fun qualityLabel(q: String): String = when (q) {
    "best" -> stringResource(R.string.q_best)
    "audio" -> stringResource(R.string.q_audio)
    "2160" -> stringResource(R.string.q_4k)
    else -> "${q}p"
}

@Composable
fun Choice(text: String, selected: Boolean, onClick: () -> Unit) {
    val c = Turbo.colors
    Box(
        Modifier.clip(RoundedCornerShape(12.dp))
            .background(if (selected) c.accent else c.raised)
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 10.dp),
    ) {
        Text(
            text, color = if (selected) c.onAccent else c.text, fontSize = 14.sp,
            fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun QualityChoices(selected: String, onSelect: (String) -> Unit) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        QUALITIES.forEach { q -> Choice(qualityLabel(q), q == selected) { onSelect(q) } }
    }
}

/** Bottom sheet that confirms a link: shows what it is, lets you pick quality, then adds it. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun QualitySheet(
    request: LinkRequest,
    defaultQuality: String,
    onDismiss: () -> Unit,
    onConfirm: (quality: String, wholePlaylist: Boolean) -> Unit,
) {
    val c = Turbo.colors
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var quality by remember { mutableStateOf(defaultQuality) }
    var whole by remember { mutableStateOf(false) }
    val askPlaylist = remember(request.url) { Links.isVideoInPlaylist(request.url) }
    ModalBottomSheet(
        onDismissRequest = onDismiss, sheetState = state, containerColor = c.surface,
        contentColor = c.text, scrimColor = Color(0x99000000),
    ) {
        Column(Modifier.padding(horizontal = 22.dp).padding(bottom = 28.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Thumb(
                    request.thumbnail ?: Links.youtubeThumb(request.url), Modifier.width(132.dp),
                    request.duration, audio = quality == "audio",
                )
                Spacer(Modifier.width(14.dp))
                Column(Modifier.weight(1f)) {
                    Text(
                        request.title?.takeIf { it.isNotBlank() } ?: request.url, fontWeight = FontWeight.SemiBold,
                        fontSize = 15.sp, maxLines = 3, overflow = TextOverflow.Ellipsis,
                    )
                    Spacer(Modifier.height(4.dp))
                    Text(Links.host(request.url), color = c.muted, fontSize = 12.sp)
                }
            }
            if (askPlaylist) {
                Spacer(Modifier.height(20.dp))
                Text(stringResource(R.string.playlist_q), color = c.muted, fontSize = 13.sp)
                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Choice(stringResource(R.string.only_video), !whole) { whole = false }
                    Choice(stringResource(R.string.whole_playlist), whole) { whole = true }
                }
            }
            Spacer(Modifier.height(20.dp))
            Text(stringResource(R.string.quality), color = c.muted, fontSize = 13.sp)
            Spacer(Modifier.height(8.dp))
            QualityChoices(quality) { quality = it }
            Spacer(Modifier.height(24.dp))
            PrimaryButton(stringResource(R.string.download), { onConfirm(quality, whole) }, Modifier.fillMaxWidth())
        }
    }
}

@Composable
fun Dot(color: Color, size: Dp = 8.dp) = Box(Modifier.size(size).background(color, CircleShape))
