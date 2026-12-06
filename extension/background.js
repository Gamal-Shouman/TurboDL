// TurboDL extension service worker: talks to the desktop app on 127.0.0.1.
const DEFAULTS = { port: 47321, sendCookies: false, showButton: true };
const t = (k, ...a) => chrome.i18n.getMessage(k, a) || k;

async function getSettings() {
  const s = await chrome.storage.sync.get(DEFAULTS);
  return { ...DEFAULTS, ...s };
}

async function api(path, body) {
  const { port } = await getSettings();
  const res = await fetch(`http://127.0.0.1:${port}${path}`, {
    method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json", "X-TurboDL": "1" },
    body: body ? JSON.stringify(body) : undefined,
  });
  return res.json();
}

function isYouTube(u) {
  try { return /(^|\.)youtube\.com$|(^|\.)youtu\.be$/.test(new URL(u).hostname); } catch { return false; }
}

async function sendDownload(p) {
  const s = await getSettings();
  const body = {
    url: p.url,
    quality: p.quality || null,
    mode: p.mode || "auto",
    media_url: p.media_url && /^https?:/.test(p.media_url) ? p.media_url : null,
    title: p.title || null,
    referer: p.referer || null,
    user_agent: navigator.userAgent,
  };
  if (s.sendCookies) {
    try {
      const cookies = await chrome.cookies.getAll({ url: p.url });
      body.cookies = cookies.map(c => ({
        domain: c.domain, name: c.name, value: c.value, path: c.path,
        secure: c.secure, expirationDate: c.expirationDate || 0,
      }));
    } catch (_) { /* ignore */ }
  }
  try {
    const r = await api("/download", body);
    if (r && r.ok) {
      flashBadge("✓", "#5FD3A5");
      return { ok: true };
    }
    return { ok: false, error: (r && r.error) || "error" };
  } catch (e) {
    flashBadge("!", "#FF6B5B");
    return { ok: false, error: "not_running" };
  }
}

function flashBadge(text, color) {
  chrome.action.setBadgeBackgroundColor({ color });
  chrome.action.setBadgeText({ text });
  setTimeout(() => chrome.action.setBadgeText({ text: "" }), 2500);
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === "download") {
    sendDownload(msg.payload).then(sendResponse);
    return true;
  }
  if (msg.type === "status") {
    api("/status").then(r => sendResponse({ ok: true, ...r })).catch(() => sendResponse({ ok: false }));
    return true;
  }
  if (msg.type === "show") {
    api("/show", {}).then(() => sendResponse({ ok: true })).catch(() => sendResponse({ ok: false }));
    return true;
  }
  if (msg.type === "settings") {
    getSettings().then(sendResponse);
    return true;
  }
});

// ---- right-click menus
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({ id: "tdl-video", title: t("ctxVideo"), contexts: ["video"] });
    chrome.contextMenus.create({ id: "tdl-link", title: t("ctxLink"), contexts: ["link"] });
    chrome.contextMenus.create({ id: "tdl-page", title: t("ctxPage"), contexts: ["page"] });
    chrome.contextMenus.create({ id: "tdl-audio", title: t("ctxAudio"), contexts: ["page", "link", "video"] });
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  const pageUrl = info.frameUrl || info.pageUrl || (tab && tab.url);
  let url = pageUrl;
  if (info.menuItemId === "tdl-link" || (info.menuItemId === "tdl-audio" && info.linkUrl)) url = info.linkUrl;
  const mode = isYouTube(url) && /[?&]v=/.test(url) ? "single" : "auto";
  const res = await sendDownload({
    url,
    media_url: info.srcUrl || null,
    quality: info.menuItemId === "tdl-audio" ? "audio" : null,
    mode,
    title: tab && tab.title,
    referer: pageUrl,
  });
  if (tab && tab.id >= 0) {
    chrome.tabs.sendMessage(tab.id, {
      type: "toast",
      ok: res.ok,
      text: res.ok ? t("sent") : (res.error === "not_running" ? t("notRunning") : t("failed", res.error)),
    }).catch(() => {});
  }
});
