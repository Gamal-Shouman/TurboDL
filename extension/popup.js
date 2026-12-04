const t = (k, ...a) => chrome.i18n.getMessage(k, a) || k;
const $ = id => document.getElementById(id);
const DEFAULTS = { port: 47321, sendCookies: false, showButton: true };

document.documentElement.dir = chrome.i18n.getUILanguage().startsWith("ar") ? "rtl" : "ltr";
document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });

let tab = null;

function msg(text, ok) {
  $("msg").textContent = text;
  $("msg").className = `msg ${ok ? "ok" : "err"}`;
}

function refreshStatus() {
  chrome.runtime.sendMessage({ type: "status" }, r => {
    const on = r && r.ok;
    $("dot").className = `dot ${on ? "on" : "off"}`;
    $("statusText").textContent = on ? `${t("connected")} · ${t("active", String(r.active), String(r.queued))}` : t("disconnected");
  });
}

async function init() {
  const s = { ...DEFAULTS, ...(await chrome.storage.sync.get(DEFAULTS)) };
  $("showButton").checked = s.showButton;
  $("sendCookies").checked = s.sendCookies;
  $("port").value = s.port;

  [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const url = tab && tab.url || "";
  const web = /^https?:/.test(url);
  $("page").textContent = web ? (tab.title || url) : t("noPage");
  $("page").title = url;
  $("dlVideo").disabled = !web;
  let hasList = false;
  try {
    const u = new URL(url);
    hasList = /youtube\.com$/.test(u.hostname) && (u.searchParams.has("list") || u.pathname === "/playlist");
  } catch (_) { /* not a URL */ }
  $("dlList").disabled = !hasList;
  refreshStatus();
  setInterval(refreshStatus, 1500);
}

function download(mode) {
  const url = tab.url;
  const isYT = /youtube\.com|youtu\.be/.test(url);
  chrome.runtime.sendMessage({
    type: "download",
    payload: { url, quality: $("quality").value, mode: mode || (isYT ? "single" : "auto"), title: tab.title, referer: url },
  }, r => {
    if (r && r.ok) msg(mode === "playlist" ? t("sentPlaylist") : t("sent"), true);
    else msg(r && r.error === "not_running" ? t("notRunning") : t("failed", (r && r.error) || "?"), false);
  });
}

$("dlVideo").addEventListener("click", () => download(null));
$("dlList").addEventListener("click", () => download("playlist"));
$("openApp").addEventListener("click", () => chrome.runtime.sendMessage({ type: "show" }, r => {
  if (!r || !r.ok) msg(t("notRunning"), false);
}));
$("showButton").addEventListener("change", e => chrome.storage.sync.set({ showButton: e.target.checked }));
$("sendCookies").addEventListener("change", e => chrome.storage.sync.set({ sendCookies: e.target.checked }));
$("port").addEventListener("change", e => {
  const p = parseInt(e.target.value, 10);
  if (p >= 1024 && p <= 65535) chrome.storage.sync.set({ port: p });
});

init();
