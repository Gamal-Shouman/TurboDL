package com.turbodl.app

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.Public
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.turbodl.app.data.LinkRequest
import com.turbodl.app.ui.QualitySheet
import com.turbodl.app.ui.Turbo
import com.turbodl.app.ui.TurboTheme
import com.turbodl.app.ui.screens.BrowserScreen
import com.turbodl.app.ui.screens.BrowserState
import com.turbodl.app.ui.screens.HomeScreen
import com.turbodl.app.ui.screens.SearchScreen
import com.turbodl.app.ui.screens.SearchViewModel
import com.turbodl.app.ui.screens.SettingsScreen
import kotlinx.coroutines.launch

class MainActivity : AppCompatActivity() {
    private val askNotifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}
    private val browser = BrowserState()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val app = application as TurboApp
        setContent {
            val theme by app.settings.theme.flow.collectAsStateWithLifecycle()
            TurboTheme(theme) {
                val dark = Turbo.colors.dark
                DisposableEffect(dark) {
                    val style = if (dark) SystemBarStyle.dark(Color.TRANSPARENT)
                    else SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
                    enableEdgeToEdge(style, style)
                    onDispose {}
                }
                AppRoot(browser)
            }
        }
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) askNotifications.launch(Manifest.permission.POST_NOTIFICATIONS)
        app.resumePending()
    }

    override fun onDestroy() {
        if (isFinishing) browser.webView?.destroy()
        super.onDestroy()
    }
}

@Composable
private fun AppRoot(browser: BrowserState) {
    val app = TurboApp.instance
    val c = Turbo.colors
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var sheet by remember { mutableStateOf<LinkRequest?>(null) }
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    val search: SearchViewModel = viewModel()
    val tasks by app.repo.tasks.collectAsStateWithLifecycle()
    val running = tasks.count { it.status.active }
    val added = stringResource(R.string.added)
    val message: (String) -> Unit = { m -> scope.launch { snackbar.currentSnackbarData?.dismiss(); snackbar.showSnackbar(m) } }

    Scaffold(
        containerColor = c.bg,
        snackbarHost = {
            SnackbarHost(snackbar) { Snackbar(it, containerColor = c.text, contentColor = c.bg) }
        },
        bottomBar = {
            NavigationBar(containerColor = c.surface, tonalElevation = 0.dp) {
                val colors = NavigationBarItemDefaults.colors(
                    indicatorColor = c.accent, selectedIconColor = c.onAccent, selectedTextColor = c.text,
                    unselectedIconColor = c.muted, unselectedTextColor = c.muted,
                )
                listOf(
                    Triple(Icons.Rounded.Download, R.string.tab_downloads, 0),
                    Triple(Icons.Rounded.Search, R.string.tab_search, 1),
                    Triple(Icons.Rounded.Public, R.string.tab_browser, 2),
                    Triple(Icons.Rounded.Tune, R.string.tab_settings, 3),
                ).forEach { (icon, label, i) ->
                    NavigationBarItem(
                        selected = tab == i, onClick = { tab = i }, colors = colors,
                        icon = {
                            if (i == 0 && running > 0 && tab != 0) {
                                BadgedBox(badge = { Badge(containerColor = c.accent, contentColor = c.onAccent) { Text("$running") } }) {
                                    Icon(icon, null)
                                }
                            } else Icon(icon, null)
                        },
                        label = { Text(stringResource(label), fontWeight = if (tab == i) FontWeight.SemiBold else FontWeight.Normal) },
                    )
                }
            }
        },
    ) { pad ->
        Box(Modifier.fillMaxSize().padding(pad).consumeWindowInsets(pad)) {
            when (tab) {
                0 -> HomeScreen(
                    onRequest = { sheet = it },
                    onSearch = { q -> tab = 1; search.search(q) },
                    onMessage = message,
                )
                1 -> SearchScreen(search) { sheet = it }
                2 -> BrowserScreen(browser) { sheet = it }
                else -> SettingsScreen()
            }
        }
    }

    sheet?.let { req ->
        QualitySheet(
            request = req,
            defaultQuality = app.settings.quality.value,
            onDismiss = { sheet = null },
            onConfirm = { q, whole ->
                app.controller.add(req, q, whole)
                sheet = null
                message(added)
            },
        )
    }
}
