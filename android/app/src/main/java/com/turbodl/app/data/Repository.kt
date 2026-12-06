package com.turbodl.app.data

import android.content.Context
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.json.JSONArray
import java.io.File

/** The download list: one source of truth for the UI, the service and the notification. */
class DownloadRepository(context: Context, private val scope: CoroutineScope) {
    private val file = File(context.filesDir, "queue.json")
    private val _tasks = MutableStateFlow(load())
    val tasks: StateFlow<List<DownloadTask>> = _tasks
    private var saveJob: Job? = null
    private val lock = Any()

    fun get(id: String): DownloadTask? = _tasks.value.firstOrNull { it.id == id }

    fun add(items: List<DownloadTask>) {
        _tasks.update { it + items }
        save()
    }

    /** Applies [change] to one task and returns the new value (null if it is gone). */
    fun update(id: String, change: (DownloadTask) -> DownloadTask): DownloadTask? {
        var result: DownloadTask? = null
        _tasks.update { list ->
            list.map { if (it.id == id) change(it).also { n -> result = n } else it }
        }
        save()
        return result
    }

    fun updateWhere(predicate: (DownloadTask) -> Boolean, change: (DownloadTask) -> DownloadTask) {
        _tasks.update { list -> list.map { if (predicate(it)) change(it) else it } }
        save()
    }

    /** Swaps one task (a playlist link) for the videos it contains, in the same spot. */
    fun replace(id: String, items: List<DownloadTask>) {
        _tasks.update { list ->
            val i = list.indexOfFirst { it.id == id }
            if (i < 0) list else list.subList(0, i) + items + list.subList(i + 1, list.size)
        }
        save()
    }

    fun remove(ids: Set<String>) {
        _tasks.update { list -> list.filterNot { it.id in ids } }
        save()
    }

    private fun save() {
        if (saveJob?.isActive == true) return
        saveJob = scope.launch(Dispatchers.IO) {
            delay(700)
            writeNow()
        }
    }

    fun writeNow() = synchronized(lock) {
        val arr = JSONArray()
        _tasks.value.forEach { arr.put(it.toJson()) }
        val tmp = File(file.parentFile, file.name + ".tmp")
        tmp.writeText(arr.toString())
        if (!tmp.renameTo(file)) {
            file.delete()
            tmp.renameTo(file)
        }
    }

    private fun load(): List<DownloadTask> = runCatching {
        if (!file.exists()) return emptyList()
        val arr = JSONArray(file.readText())
        List(arr.length()) { DownloadTask.fromJson(arr.getJSONObject(it)) }
    }.getOrDefault(emptyList())
}
