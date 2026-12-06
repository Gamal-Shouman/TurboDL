package com.turbodl.app.util

import android.net.Uri
import java.util.Locale

/** Sizes, speeds and durations. Always western digits so numbers read the same in both languages. */
object Fmt {
    fun size(bytes: Long): String {
        if (bytes <= 0) return ""
        val units = arrayOf("B", "KB", "MB", "GB", "TB")
        var v = bytes.toDouble()
        var i = 0
        while (v >= 1024 && i < units.size - 1) {
            v /= 1024
            i++
        }
        return if (i == 0) "$bytes B"
        else String.format(Locale.US, if (v >= 100) "%.0f %s" else "%.1f %s", v, units[i])
    }

    fun speed(bps: Long): String = if (bps <= 0) "0 B/s" else size(bps) + "/s"

    fun time(seconds: Long): String {
        if (seconds <= 0) return ""
        val h = seconds / 3600
        val m = (seconds % 3600) / 60
        val s = seconds % 60
        return if (h > 0) String.format(Locale.US, "%d:%02d:%02d", h, m, s)
        else String.format(Locale.US, "%d:%02d", m, s)
    }

    fun count(n: Long): String = when {
        n >= 1_000_000_000 -> String.format(Locale.US, "%.1fB", n / 1e9)
        n >= 1_000_000 -> String.format(Locale.US, "%.1fM", n / 1e6)
        n >= 1_000 -> String.format(Locale.US, "%.1fK", n / 1e3)
        else -> n.toString()
    }
}

object Links {
    private val URL = Regex("""https?://[^\s<>"'`]+""")
    private val YT_ID = Regex("""(?:youtu\.be/|[?&]v=|/shorts/|/embed/|/live/)([A-Za-z0-9_-]{11})""")
    private val LIST = Regex("""[?&]list=([A-Za-z0-9_-]+)""")

    /** First http(s) link in a piece of shared text ("Check this out https://youtu.be/..."). */
    fun extract(text: String?): String? =
        text?.let { URL.find(it)?.value?.trimEnd('.', ',', ')', ']', '!', '?', '»', '"') }

    fun isUrl(text: String): Boolean {
        val t = text.trim()
        if (!t.startsWith("http://") && !t.startsWith("https://")) return false
        return runCatching { Uri.parse(t).host?.contains('.') == true }.getOrDefault(false)
    }

    fun host(url: String): String = runCatching {
        Uri.parse(url).host.orEmpty().removePrefix("www.").removePrefix("m.").removePrefix("music.")
    }.getOrDefault("")

    fun isYoutube(url: String): Boolean {
        val h = host(url)
        return h == "youtube.com" || h == "youtu.be" || h.endsWith(".youtube.com") || h == "youtube-nocookie.com"
    }

    fun youtubeId(url: String): String? = if (isYoutube(url)) YT_ID.find(url)?.groupValues?.get(1) else null

    fun youtubeThumb(url: String): String? = youtubeId(url)?.let { "https://i.ytimg.com/vi/$it/mqdefault.jpg" }

    fun playlistId(url: String): String? = if (isYoutube(url)) LIST.find(url)?.groupValues?.get(1) else null

    /** A YouTube link that is only a playlist (no single video in it). */
    fun isPlaylistOnly(url: String): Boolean = isYoutube(url) && playlistId(url) != null && youtubeId(url) == null

    /** A YouTube video link that also carries a playlist: ask which one the user wants. */
    fun isVideoInPlaylist(url: String): Boolean {
        val list = playlistId(url) ?: return false
        // "RD..." mixes and the "WL"/"LL" personal lists are not real playlists to download
        return youtubeId(url) != null && !list.startsWith("RD") && list != "WL" && list != "LL"
    }

    fun playlistUrl(url: String): String = "https://www.youtube.com/playlist?list=" + playlistId(url)

    fun safeFileName(name: String): String =
        name.replace(Regex("""[\\/:*?"<>|\u0000-\u001f]"""), " ").replace(Regex("\\s+"), " ").trim().take(120)
            .ifBlank { "TurboDL" }
}
