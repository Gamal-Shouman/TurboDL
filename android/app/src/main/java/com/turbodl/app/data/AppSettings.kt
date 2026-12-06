package com.turbodl.app.data

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

class Pref<T>(
    private val prefs: SharedPreferences,
    private val key: String,
    default: T,
    read: SharedPreferences.(String, T) -> T,
    private val write: SharedPreferences.Editor.(String, T) -> Unit,
) {
    private val state = MutableStateFlow(prefs.read(key, default))
    val flow: StateFlow<T> = state
    val value: T get() = state.value

    fun set(v: T) {
        state.value = v
        prefs.edit().apply { write(key, v) }.apply()
    }
}

class AppSettings(context: Context) {
    private val p = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    private fun int(key: String, d: Int) = Pref(p, key, d, { k, v -> getInt(k, v) }, { k, v -> putInt(k, v) })
    private fun bool(key: String, d: Boolean) = Pref(p, key, d, { k, v -> getBoolean(k, v) }, { k, v -> putBoolean(k, v) })
    private fun str(key: String, d: String) = Pref(p, key, d, { k, v -> getString(k, v) ?: v }, { k, v -> putString(k, v) })
    private fun long(key: String, d: Long) = Pref(p, key, d, { k, v -> getLong(k, v) }, { k, v -> putLong(k, v) })

    val parallel = int("parallel", 3)
    val connections = int("connections", 8)
    val quality = str("quality", "best")
    val audioFormat = str("audio_format", "mp3")
    val preferMp4 = bool("prefer_mp4", true)
    val playlistFolder = bool("playlist_folder", true)
    val theme = str("theme", "system")            // system | dark | light
    val autoUpdate = bool("auto_update", true)
    val lastUpdate = long("last_update", 0L)
    val recentSearches = str("recent_searches", "")

    fun recent(): List<String> = recentSearches.value.split('\n').filter { it.isNotBlank() }

    fun pushRecent(q: String) {
        val list = (listOf(q.trim()) + recent().filterNot { it.equals(q.trim(), ignoreCase = true) }).take(8)
        recentSearches.set(list.joinToString("\n"))
    }
}
