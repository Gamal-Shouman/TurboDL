package com.turbodl.app.engine

import android.content.Context
import com.turbodl.app.TurboApp
import com.turbodl.app.data.SearchResult
import com.turbodl.app.data.optStringOrNull
import com.turbodl.app.util.Links
import com.yausername.ffmpeg.FFmpeg
import com.yausername.youtubedl_android.YoutubeDL
import com.yausername.youtubedl_android.YoutubeDLRequest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

sealed interface EngineState {
    data object Loading : EngineState
    data object Ready : EngineState
    data class Failed(val message: String) : EngineState
}

/** Thin layer over youtubedl-android (yt-dlp + Python + ffmpeg, bundled in the APK). */
object YtDlp {
    private val _state = MutableStateFlow<EngineState>(EngineState.Loading)
    val state: StateFlow<EngineState> = _state
    val version = MutableStateFlow<String?>(null)

    fun init(context: Context) {
        try {
            YoutubeDL.getInstance().init(context)
            FFmpeg.getInstance().init(context)
            version.value = YoutubeDL.getInstance().version(context)
            _state.value = EngineState.Ready
        } catch (e: Throwable) {
            _state.value = EngineState.Failed(e.message ?: e.javaClass.simpleName)
        }
    }

    /** Suspends until the engine is ready; false if it failed to start. */
    suspend fun await(): Boolean = state.first { it != EngineState.Loading } == EngineState.Ready

    /** yt-dlp needs updates as sites change; check at most once a day. */
    suspend fun autoUpdate(app: TurboApp) {
        val s = app.settings
        if (!s.autoUpdate.value || System.currentTimeMillis() - s.lastUpdate.value < 24 * 3600_000L) return
        if (update(app)) s.lastUpdate.set(System.currentTimeMillis())
    }

    suspend fun update(context: Context): Boolean = withContext(Dispatchers.IO) {
        if (!await()) return@withContext false
        runCatching {
            YoutubeDL.getInstance().updateYoutubeDL(context, YoutubeDL.UpdateChannel.STABLE)
            version.value = YoutubeDL.getInstance().version(context)
            true
        }.getOrDefault(false)
    }

    fun cacheDir(context: Context) = File(context.cacheDir, "yt-dlp").apply { mkdirs() }

    private fun base(url: String, context: Context) = YoutubeDLRequest(url).apply {
        addOption("--no-warnings")
        addOption("--cache-dir", cacheDir(context).absolutePath)
        addOption("--socket-timeout", "20")
    }

    /** YouTube search through yt-dlp's own search extractor (no API key, no account). */
    suspend fun search(context: Context, query: String, count: Int = 25): List<SearchResult> =
        withContext(Dispatchers.IO) {
            check(await()) { "engine" }
            val req = base("ytsearch$count:$query", context).apply {
                addOption("--flat-playlist")
                addOption("-J")
            }
            val out = YoutubeDL.getInstance().execute(req).out
            val entries = JSONObject(out).optJSONArray("entries") ?: return@withContext emptyList()
            (0 until entries.length()).mapNotNull { i ->
                val e = entries.optJSONObject(i) ?: return@mapNotNull null
                val id = e.optString("id").takeIf { it.length == 11 } ?: return@mapNotNull null
                SearchResult(
                    id = id,
                    url = "https://www.youtube.com/watch?v=$id",
                    title = e.optString("title"),
                    channel = e.optStringOrNull("channel") ?: e.optStringOrNull("uploader") ?: "",
                    duration = e.optDouble("duration", 0.0).toLong(),
                    views = e.optLong("view_count", 0),
                    thumbnail = "https://i.ytimg.com/vi/$id/mqdefault.jpg",
                )
            }
        }

    data class PlaylistEntry(val url: String, val title: String, val duration: Long, val thumbnail: String?)
    data class Playlist(val title: String, val entries: List<PlaylistEntry>)

    /** Lists a playlist without downloading anything (fast, one request per page). */
    fun playlist(context: Context, url: String): Playlist? {
        val req = base(url, context).apply {
            addOption("--flat-playlist")
            addOption("-J")
        }
        val o = JSONObject(YoutubeDL.getInstance().execute(req).out)
        if (o.optString("_type") != "playlist") return null
        val arr = o.optJSONArray("entries") ?: return Playlist(o.optString("title"), emptyList())
        val entries = (0 until arr.length()).mapNotNull { i ->
            val e = arr.optJSONObject(i) ?: return@mapNotNull null
            val id = e.optString("id")
            val link = e.optStringOrNull("url")?.takeIf { it.startsWith("http") }
                ?: e.optStringOrNull("webpage_url")
                ?: if (id.length == 11) "https://www.youtube.com/watch?v=$id" else return@mapNotNull null
            PlaylistEntry(
                url = link,
                title = e.optString("title"),
                duration = e.optDouble("duration", 0.0).toLong(),
                thumbnail = Links.youtubeThumb(link),
            )
        }
        return Playlist(o.optString("title").ifBlank { Links.host(url) }, entries)
    }

    /** Title and channel of a YouTube video from oEmbed: instant, no Python needed. */
    fun youtubeTitle(url: String): String? = runCatching {
        val api = "https://www.youtube.com/oembed?format=json&url=" + URLEncoder.encode(url, "UTF-8")
        val c = URL(api).openConnection() as HttpURLConnection
        c.connectTimeout = 8000
        c.readTimeout = 8000
        c.inputStream.use { JSONObject(it.reader().readText()).optString("title") }.takeIf { it.isNotBlank() }
    }.getOrNull()
}
