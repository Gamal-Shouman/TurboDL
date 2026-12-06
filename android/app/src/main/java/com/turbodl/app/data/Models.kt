package com.turbodl.app.data

import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

enum class Status {
    QUEUED, FETCHING, DOWNLOADING, PROCESSING, DONE, PAUSED, ERROR, CANCELED;

    val active get() = this == FETCHING || this == DOWNLOADING || this == PROCESSING
    val waiting get() = this == QUEUED || active
}

val QUALITIES = listOf("best", "2160", "1080", "720", "480", "360", "audio")

data class DownloadTask(
    val id: String = newId(),
    val url: String,
    val quality: String,
    val title: String = "",
    val thumbnail: String? = null,
    val duration: Long = 0,
    val groupId: String? = null,
    val groupTitle: String? = null,
    val index: Int = 0,
    /** false = a YouTube playlist link that still has to be expanded into its videos */
    val resolved: Boolean = true,
    val status: Status = Status.QUEUED,
    val progress: Float = 0f,
    val speed: Long = 0,
    val eta: Long = 0,
    val total: Long = 0,
    val stage: String? = null,
    val error: String? = null,
    /** content:// URIs of the saved files (a playlist from other sites may save several) */
    val files: List<String> = emptyList(),
    val mime: String? = null,
    val createdAt: Long = System.currentTimeMillis(),
) {
    fun toJson(): JSONObject = JSONObject().apply {
        put("id", id); put("url", url); put("quality", quality); put("title", title)
        put("thumbnail", thumbnail); put("duration", duration)
        put("groupId", groupId); put("groupTitle", groupTitle); put("index", index)
        put("resolved", resolved); put("status", status.name); put("progress", progress.toDouble())
        put("total", total); put("error", error); put("files", JSONArray(files)); put("mime", mime)
        put("createdAt", createdAt)
    }

    companion object {
        fun fromJson(o: JSONObject): DownloadTask {
            val files = o.optJSONArray("files")?.let { a -> List(a.length()) { a.getString(it) } }.orEmpty()
            var status = runCatching { Status.valueOf(o.getString("status")) }.getOrDefault(Status.QUEUED)
            if (status.active) status = Status.QUEUED   // app was closed mid-download: continue later
            return DownloadTask(
                id = o.getString("id"),
                url = o.getString("url"),
                quality = o.optString("quality", "best"),
                title = o.optString("title"),
                thumbnail = o.optStringOrNull("thumbnail"),
                duration = o.optLong("duration"),
                groupId = o.optStringOrNull("groupId"),
                groupTitle = o.optStringOrNull("groupTitle"),
                index = o.optInt("index"),
                resolved = o.optBoolean("resolved", true),
                status = status,
                progress = o.optDouble("progress", 0.0).toFloat(),
                total = o.optLong("total"),
                error = o.optStringOrNull("error"),
                files = files,
                mime = o.optStringOrNull("mime"),
                createdAt = o.optLong("createdAt", System.currentTimeMillis()),
            )
        }
    }
}

fun JSONObject.optStringOrNull(key: String): String? =
    if (isNull(key) || !has(key)) null else optString(key).takeIf { it.isNotEmpty() && it != "null" }

fun newId(): String = UUID.randomUUID().toString().replace("-", "").take(12)

/** What the quality sheet is asked to download. */
data class LinkRequest(
    val url: String,
    val title: String? = null,
    val thumbnail: String? = null,
    val duration: Long = 0,
)

data class SearchResult(
    val id: String,
    val url: String,
    val title: String,
    val channel: String,
    val duration: Long,
    val views: Long,
    val thumbnail: String,
)
