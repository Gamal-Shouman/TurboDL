package com.turbodl.app.ui.screens

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.BackHandler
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.turbodl.app.R
import com.turbodl.app.data.LinkRequest
import com.turbodl.app.ui.Readex
import com.turbodl.app.ui.RoundAction
import com.turbodl.app.ui.Turbo
import com.turbodl.app.util.Links
import kotlinx.coroutines.delay
import java.net.URLEncoder

/**
 * Puts a download button on every video in the page. It talks back only by navigating to
 * turbodl://grab, which the app intercepts; there is no JavaScript bridge into the app.
 */
private const val OVERLAY_JS = """
(function(){
  if (window.__tdl) return; window.__tdl = 1;
  function add(v){
    if (v.__tdl) return;
    var r = v.getBoundingClientRect(); if (r.width < 160 || r.height < 90) return;
    var p = v.parentElement; if (!p) return; v.__tdl = 1;
    var b = document.createElement('div');
    b.setAttribute('role','button'); b.setAttribute('aria-label','Download');
    b.setAttribute('style','position:absolute;z-index:2147483647;top:10px;inset-inline-end:10px;width:44px;height:44px;'+
      'border-radius:14px;background:#FFB627;box-shadow:0 2px 10px rgba(0,0,0,.35);display:flex;align-items:center;justify-content:center;cursor:pointer');
    b.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24"><path d="M10 2h4v3.6h-4zM10 6.8h4v3.6h-4zM10 11.6h4v2h-4zM4.5 13h15L12 20.5zM4 21h16v2H4z" fill="#1F1600"/></svg>';
    b.addEventListener('click', function(e){ e.preventDefault(); e.stopPropagation();
      location.href = 'turbodl://grab?u=' + encodeURIComponent(location.href); }, true);
    if (getComputedStyle(p).position === 'static') p.style.position = 'relative';
    p.appendChild(b);
  }
  function scan(){ document.querySelectorAll('video').forEach(add); }
  scan();
  new MutationObserver(scan).observe(document.documentElement, {childList:true, subtree:true});
  setInterval(scan, 2000);
})();
"""

class BrowserState {
    var webView: WebView? = null
    var url by mutableStateOf<String?>(null)
    var title by mutableStateOf<String?>(null)
    var progress by mutableIntStateOf(100)
    var canBack by mutableStateOf(false)
    var hasVideo by mutableStateOf(false)
    var started by mutableStateOf(false)
    var onGrab: (LinkRequest) -> Unit = {}

    fun load(input: String) {
        val t = input.trim()
        if (t.isEmpty()) return
        val target = when {
            Links.isUrl(t) -> t
            !t.contains(' ') && t.contains('.') -> "https://$t"
            else -> "https://www.google.com/search?q=" + URLEncoder.encode(t, "UTF-8")
        }
        started = true
        url = target
        webView?.loadUrl(target)
    }

    @SuppressLint("SetJavaScriptEnabled")
    fun obtain(context: Context): WebView {
        webView?.let { (it.parent as? ViewGroup)?.removeView(it); return it }
        return WebView(context).also { w ->
            w.settings.apply {
                javaScriptEnabled = true            // video sites need it
                domStorageEnabled = true
                mediaPlaybackRequiresUserGesture = true
                allowFileAccess = false
                allowContentAccess = false
                mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
                safeBrowsingEnabled = true
                setSupportMultipleWindows(false)
                javaScriptCanOpenWindowsAutomatically = false
            }
            CookieManager.getInstance().setAcceptThirdPartyCookies(w, false)
            w.webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                    val u = request.url
                    return when (u.scheme) {
                        "turbodl" -> {
                            val asked = u.getQueryParameter("u")?.takeIf { Links.isUrl(it) }
                            val target = asked ?: view.url
                            if (target != null && Links.isUrl(target)) onGrab(LinkRequest(target, view.title.takeIf { asked == null || asked == view.url }))
                            true
                        }
                        "http", "https" -> false
                        else -> true        // intent://, market://, file:// ... never leave the browser
                    }
                }

                override fun onPageStarted(view: WebView, u: String?, favicon: Bitmap?) {
                    url = u
                    hasVideo = false
                }

                override fun onPageFinished(view: WebView, u: String?) {
                    view.evaluateJavascript(OVERLAY_JS, null)
                }

                override fun doUpdateVisitedHistory(view: WebView, u: String?, isReload: Boolean) {
                    url = u
                    canBack = view.canGoBack()
                    view.evaluateJavascript(OVERLAY_JS, null)
                }
            }
            w.webChromeClient = object : WebChromeClient() {
                override fun onProgressChanged(view: WebView, newProgress: Int) {
                    progress = newProgress
                }

                override fun onReceivedTitle(view: WebView, t: String?) {
                    title = t
                }
            }
            webView = w
            url?.let { w.loadUrl(it) }
        }
    }
}

private data class Site(val name: String, val url: String)

private val SITES = listOf(
    Site("YouTube", "https://m.youtube.com"),
    Site("Google", "https://www.google.com"),
    Site("TikTok", "https://www.tiktok.com"),
    Site("Facebook", "https://m.facebook.com"),
    Site("Instagram", "https://www.instagram.com"),
    Site("X", "https://x.com"),
    Site("Vimeo", "https://vimeo.com"),
    Site("Dailymotion", "https://www.dailymotion.com"),
    Site("Reddit", "https://www.reddit.com"),
)

@Composable
fun BrowserScreen(state: BrowserState, onRequest: (LinkRequest) -> Unit) {
    val c = Turbo.colors
    val focus = LocalFocusManager.current
    state.onGrab = onRequest
    var input by remember { mutableStateOf("") }

    BackHandler(enabled = state.started) {
        val w = state.webView
        if (w != null && w.canGoBack()) w.goBack() else state.started = false
    }

    LaunchedEffect(state.started) {
        while (state.started) {
            state.webView?.evaluateJavascript("!!document.querySelector('video')") { state.hasVideo = it == "true" }
            delay(1500)
        }
    }

    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (state.started) {
                RoundAction(Icons.AutoMirrored.Rounded.ArrowBack, stringResource(R.string.back), {
                    val w = state.webView
                    if (w != null && w.canGoBack()) w.goBack() else state.started = false
                })
            }
            Row(
                Modifier.weight(1f).height(48.dp).clip(RoundedCornerShape(16.dp)).background(c.surface)
                    .padding(horizontal = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (state.started && state.url?.startsWith("https://") == true) {
                    Icon(Icons.Rounded.Lock, null, tint = c.muted, modifier = Modifier.size(14.dp))
                    Spacer(Modifier.width(8.dp))
                }
                Box(Modifier.weight(1f), contentAlignment = Alignment.CenterStart) {
                    val shown = if (state.started && input.isEmpty()) Links.host(state.url.orEmpty()) else ""
                    if (input.isEmpty()) Text(
                        shown.ifEmpty { stringResource(R.string.browser_hint) },
                        color = if (shown.isEmpty()) c.muted else c.text, fontSize = 14.sp, maxLines = 1,
                    )
                    BasicTextField(
                        value = input, onValueChange = { input = it }, singleLine = true,
                        textStyle = TextStyle(color = c.text, fontSize = 14.sp, fontFamily = Readex),
                        cursorBrush = SolidColor(c.accent),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Go),
                        keyboardActions = KeyboardActions(onGo = {
                            focus.clearFocus(); state.load(input); input = ""
                        }),
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            }
            if (state.started) {
                RoundAction(Icons.Rounded.Refresh, stringResource(R.string.reload), { state.webView?.reload() })
                RoundAction(Icons.Rounded.Home, stringResource(R.string.home), { state.started = false })
            }
        }
        if (state.started && state.progress < 100) {
            LinearProgressIndicator(
                progress = { state.progress / 100f }, modifier = Modifier.fillMaxWidth().height(2.dp),
                color = c.accent, trackColor = c.bg,
            )
        }
        Box(Modifier.weight(1f).fillMaxWidth()) {
            if (!state.started) {
                StartPage { state.load(it) }
            } else {
                AndroidView(factory = { ctx -> state.obtain(ctx) }, modifier = Modifier.fillMaxSize())
                val u = state.url.orEmpty()
                if (state.hasVideo || Links.youtubeId(u) != null) {
                    ExtendedFloatingActionButton(
                        onClick = { onRequest(LinkRequest(u, state.title)) },
                        containerColor = c.accent, contentColor = c.onAccent,
                        icon = { Icon(Icons.Rounded.Download, null) },
                        text = { Text(stringResource(R.string.browser_download), fontWeight = FontWeight.Bold) },
                        modifier = Modifier.align(Alignment.BottomEnd).padding(18.dp),
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun StartPage(onOpen: (String) -> Unit) {
    val c = Turbo.colors
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Spacer(Modifier.height(12.dp))
        Text(
            stringResource(R.string.browser_start), color = c.muted, fontSize = 14.sp,
            textAlign = TextAlign.Center, lineHeight = 22.sp,
        )
        Spacer(Modifier.height(24.dp))
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterHorizontally),
            verticalArrangement = Arrangement.spacedBy(16.dp),
            maxItemsInEachRow = 3,
        ) {
            SITES.forEach { s ->
                Column(
                    Modifier.width(96.dp).clip(RoundedCornerShape(18.dp)).clickable { onOpen(s.url) }.padding(vertical = 10.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Box(
                        Modifier.size(56.dp).clip(CircleShape).background(c.surface),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(s.name.take(1), color = c.accent, fontWeight = FontWeight.Bold, fontSize = 22.sp)
                    }
                    Spacer(Modifier.height(8.dp))
                    Text(s.name, color = c.text, fontSize = 12.sp, maxLines = 1)
                }
            }
        }
    }
}
