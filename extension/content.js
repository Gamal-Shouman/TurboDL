// TurboDL content script: floating download button on top of videos.
(() => {
  if (window.__turboDL) return;
  window.__turboDL = true;

  const MIN_W = 200, MIN_H = 110;
  const t = (k, ...a) => { try { return chrome.i18n.getMessage(k, a) || k; } catch { return k; } };
  const isRTL = (() => { try { return chrome.i18n.getUILanguage().startsWith("ar"); } catch { return false; } })();
  let enabled = true;

  try {
    chrome.storage.sync.get({ showButton: true }, s => { enabled = s.showButton !== false; });
    chrome.storage.onChanged.addListener(ch => {
      if (ch.showButton) { enabled = ch.showButton.newValue !== false; if (!enabled) hide(true); }
    });
  } catch (_) { /* extension reloaded */ }

  // ------------------------------------------------------------ UI (shadow DOM)
  const host = document.createElement("turbodl-root");
  host.style.cssText = "all:initial;position:fixed;top:0;left:0;width:0;height:0;z-index:2147483647;";
  const root = host.attachShadow({ mode: "closed" });
  root.innerHTML = `
  <style>
    :host { all: initial; }
    * { box-sizing: border-box; font-family: "Segoe UI", Tahoma, Arial, sans-serif; }
    .wrap { position: fixed; display: none; z-index: 2147483647; direction: ${isRTL ? "rtl" : "ltr"}; }
    .wrap.show { display: block; }
    .btn { display: flex; align-items: center; gap: 7px; height: 34px; padding: 0 14px 0 10px;
      border: 0; border-radius: 17px; cursor: pointer; color: #fff; font-size: 13px; font-weight: 600;
      background: linear-gradient(90deg, #4f7cff, #7a5cff); box-shadow: 0 4px 16px rgba(0,0,0,.35);
      opacity: .93; transition: transform .12s, opacity .12s; white-space: nowrap; }
    .btn:hover { opacity: 1; transform: translateY(-1px); }
    .btn svg { width: 18px; height: 18px; flex: none; }
    .menu { display: none; position: absolute; top: 40px; ${isRTL ? "right" : "left"}: 0; min-width: 230px;
      background: #171c2e; border: 1px solid #2f3758; border-radius: 12px; padding: 6px; color: #e6e9f2;
      box-shadow: 0 10px 30px rgba(0,0,0,.45); }
    .menu.open { display: block; }
    .sec { font-size: 11px; color: #8f99b8; padding: 6px 10px 3px; text-transform: uppercase; letter-spacing: .03em; }
    .item { display: flex; justify-content: space-between; align-items: center; width: 100%; border: 0; background: none;
      color: #e6e9f2; font-size: 13px; padding: 8px 10px; border-radius: 8px; cursor: pointer; text-align: start; }
    .item:hover { background: #2b3d78; }
    .item small { color: #8f99b8; font-size: 11px; }
    .sep { height: 1px; background: #2a3150; margin: 5px 4px; }
    .toast { position: fixed; bottom: 24px; ${isRTL ? "left" : "right"}: 24px; max-width: 360px; padding: 12px 16px;
      border-radius: 12px; color: #fff; font-size: 13px; background: #1c2238; border: 1px solid #3a4470;
      box-shadow: 0 8px 24px rgba(0,0,0,.4); opacity: 0; transform: translateY(10px); transition: all .2s;
      pointer-events: none; direction: ${isRTL ? "rtl" : "ltr"}; }
    .toast.show { opacity: 1; transform: none; }
    .toast.ok { border-color: #2fbf71; }
    .toast.err { border-color: #ef4444; }
  </style>
  <div class="wrap">
    <button class="btn" title="TurboDL">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 4v11"/><path d="M7 10l5 5 5-5"/><path d="M5 20h14"/></svg>
      <span class="label"></span>
    </button>
    <div class="menu"></div>
  </div>
  <div class="toast"></div>`;

  const wrap = root.querySelector(".wrap");
  const btn = root.querySelector(".btn");
  const menu = root.querySelector(".menu");
  const toastEl = root.querySelector(".toast");
  root.querySelector(".label").textContent = t("download");

  function mount() {
    const fs = document.fullscreenElement;
    const parent = fs && fs.tagName !== "VIDEO" ? fs : document.documentElement;
    if (host.parentNode !== parent) parent.appendChild(host);
  }

  // ------------------------------------------------------------ video tracking
  let current = null;
  let hideTimer = null;
  let overUI = false;

  function goodVideo(v) {
    if (!v || !v.isConnected) return false;
    const r = v.getBoundingClientRect();
    if (r.width < MIN_W || r.height < MIN_H) return false;
    const cs = getComputedStyle(v);
    return cs.visibility !== "hidden" && cs.display !== "none" && cs.opacity !== "0";
  }

  function videoAt(x, y) {
    let best = null, area = 0;
    for (const v of document.querySelectorAll("video")) {
      if (!goodVideo(v)) continue;
      const r = v.getBoundingClientRect();
      if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom && r.width * r.height > area) {
        best = v; area = r.width * r.height;
      }
    }
    return best;
  }

  function place() {
    if (!current || !goodVideo(current)) { hide(true); return; }
    const r = current.getBoundingClientRect();
    const w = wrap.offsetWidth || 120;
    const top = Math.max(r.top + 12, 6);
    const left = Math.min(Math.max(r.left + r.width / 2 - w / 2, 6), window.innerWidth - w - 6);
    wrap.style.top = `${top}px`;
    wrap.style.left = `${left}px`;
  }

  function show(v) {
    if (!enabled) return;
    mount();
    current = v;
    wrap.classList.add("show");
    place();
    clearTimeout(hideTimer);
  }

  function hide(now) {
    clearTimeout(hideTimer);
    const doHide = () => {
      if (overUI || menu.classList.contains("open")) return;
      wrap.classList.remove("show");
      current = null;
    };
    if (now) { menu.classList.remove("open"); overUI = false; doHide(); }
    else hideTimer = setTimeout(doHide, 1500);
  }

  let raf = 0;
  document.addEventListener("mousemove", e => {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      if (overUI) return;
      const v = videoAt(e.clientX, e.clientY);
      if (v) show(v);
      else if (current) hide(false);
    });
  }, { passive: true, capture: true });

  document.addEventListener("play", e => {
    if (e.target instanceof HTMLVideoElement && goodVideo(e.target)) {
      show(e.target);
      hide(false);
    }
  }, true);

  window.addEventListener("scroll", () => current && place(), { passive: true, capture: true });
  window.addEventListener("resize", () => current && place(), { passive: true });
  document.addEventListener("fullscreenchange", () => { mount(); setTimeout(() => current && place(), 150); });

  wrap.addEventListener("mouseenter", () => { overUI = true; clearTimeout(hideTimer); });
  wrap.addEventListener("mouseleave", () => { overUI = false; if (!menu.classList.contains("open")) hide(false); });
  document.addEventListener("mousedown", e => {
    if (!e.composedPath().includes(host)) { menu.classList.remove("open"); }
  }, true);

  // ------------------------------------------------------------ menu
  function pageInfo() {
    const url = location.href;
    const isYT = /(^|\.)youtube\.com$|(^|\.)youtube-nocookie\.com$/.test(location.hostname);
    const params = new URLSearchParams(location.search);
    const hasList = isYT && params.has("list") && !/^RD/.test(params.get("list") || "");
    const src = current && (current.currentSrc || current.src);
    return { url, isYT, hasList, media: src && /^https?:/.test(src) ? src : null };
  }

  const QUALITIES = [
    ["best", () => t("best")], ["1080", () => "1080p"], ["720", () => "720p"],
    ["480", () => "480p"], ["audio", () => t("audio")],
  ];

  function buildMenu() {
    const info = pageInfo();
    menu.innerHTML = "";
    const section = (label, mode) => {
      const s = document.createElement("div");
      s.className = "sec";
      s.textContent = label;
      menu.appendChild(s);
      for (const [q, label2] of QUALITIES) {
        const b = document.createElement("button");
        b.className = "item";
        b.innerHTML = `<span></span><small></small>`;
        b.firstChild.textContent = label2();
        b.lastChild.textContent = q === "audio" ? "MP3" : "MP4";
        b.addEventListener("click", ev => { ev.stopPropagation(); send(q, mode); });
        menu.appendChild(b);
      }
    };
    section(t("thisVideo"), info.isYT ? "single" : "auto");
    if (info.hasList) {
      const sep = document.createElement("div");
      sep.className = "sep";
      menu.appendChild(sep);
      section(t("wholePlaylist"), "playlist");
    }
  }

  btn.addEventListener("click", e => {
    e.stopPropagation();
    e.preventDefault();
    if (menu.classList.contains("open")) { menu.classList.remove("open"); return; }
    buildMenu();
    menu.classList.add("open");
  });

  function send(quality, mode) {
    menu.classList.remove("open");
    const info = pageInfo();
    const payload = {
      url: info.url,
      media_url: info.media,
      quality,
      mode,
      title: document.title,
      referer: location.href,
    };
    try {
      chrome.runtime.sendMessage({ type: "download", payload }, res => {
        if (chrome.runtime.lastError || !res) { toast(t("notRunning"), false); return; }
        if (res.ok) toast(mode === "playlist" ? t("sentPlaylist") : t("sent"), true);
        else toast(res.error === "not_running" ? t("notRunning") : t("failed", res.error), false);
      });
    } catch (_) {
      toast(t("reload"), false);
    }
  }

  let toastTimer = null;
  function toast(text, ok) {
    mount();
    toastEl.textContent = text;
    toastEl.className = `toast show ${ok ? "ok" : "err"}`;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.className = "toast"; }, 3500);
  }

  try {
    chrome.runtime.onMessage.addListener(msg => {
      if (msg && msg.type === "toast" && window.top === window) toast(msg.text, msg.ok);
    });
  } catch (_) { /* ignore */ }
})();
