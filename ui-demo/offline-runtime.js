/* ==========================================================================
   Ad Brain Offline Runtime Shim for Pure UI Skin Comparison
   Mounts 100% unmodified `../app/static/app.js` & `index.html` DOM offline.
   Zero feature changes · Zero copy changes · Pure CSS skin isolation.
   ========================================================================== */
(function () {
  "use strict";

  const isIframe = (function () {
    try { return window.self !== window.top; } catch (_) { return true; }
  })();
  if (isIframe) document.documentElement.classList.add("in-iframe");

  const skinId = window.DEMO_SKIN_ID || "00";
  const forcedTheme = window.DEMO_FORCE_THEME || "dark";
  document.documentElement.setAttribute("data-theme", forcedTheme);

  // Eliminate initial #login-view flash before async bootstrapWorkspace() resolves
  const bootStyle = document.createElement("style");
  bootStyle.textContent = "#login-view { display: none !important; }";
  document.head.appendChild(bootStyle);

  // Isolate storage per skin & prevent shared localStorage("adbrain_theme") from overriding light/dark skins
  const memStore = new Map();
  try {
    const u = new URL(window.location.href);
    const initTab = u.searchParams.get("tab") || "";
    if (initTab) {
      memStore.set("adbrain_last_tab_u_admin", initTab);
    }
  } catch (_) {}

  try {
    Object.defineProperty(window, "localStorage", {
      value: {
        getItem(k) {
          if (k === "adbrain_theme") return memStore.get("theme") || forcedTheme;
          return memStore.has("ls:" + k) ? memStore.get("ls:" + k) : null;
        },
        setItem(k, v) {
          if (k === "adbrain_theme") memStore.set("theme", String(v));
          else memStore.set("ls:" + k, String(v));
        },
        removeItem(k) { memStore.delete("ls:" + k); },
      },
      configurable: true,
    });
    Object.defineProperty(window, "sessionStorage", {
      value: {
        getItem(k) { return memStore.has(k) ? memStore.get(k) : null; },
        setItem(k, v) { memStore.set(k, String(v)); },
        removeItem(k) { memStore.delete(k); },
      },
      configurable: true,
    });
  } catch (_) {}

  // Safe history.replaceState on file:// protocol
  const origReplace = history.replaceState;
  history.replaceState = function () {
    try { return origReplace.apply(this, arguments); } catch (_) {}
  };

  // Offline Zero-Latency Fetch Router backed by real FastAPI TestClient snapshot
  const CACHE = window.AD_BRAIN_API_CACHE || {};
  function jsonResp(obj, status) {
    return Promise.resolve(new Response(JSON.stringify(obj), {
      status: status || 200,
      headers: { "Content-Type": "application/json" },
    }));
  }

  window.fetch = function (input, init) {
    const rawUrl = typeof input === "string" ? input : (input && input.url ? input.url : "");
    let pathAndQs = rawUrl;
    try {
      const parsed = new URL(rawUrl, "http://localhost");
      pathAndQs = parsed.pathname + parsed.search;
    } catch (_) {}

    const method = ((init && init.method) || "GET").toUpperCase();

    if (CACHE[pathAndQs] !== undefined) {
      return jsonResp(CACHE[pathAndQs]);
    }
    const qIdx = pathAndQs.indexOf("?");
    const pathname = qIdx >= 0 ? pathAndQs.slice(0, qIdx) : pathAndQs;
    const search = qIdx >= 0 ? pathAndQs.slice(qIdx + 1) : "";
    const params = new URLSearchParams(search);

    if (pathname === "/api/admin/overview-charts") {
      const d = params.get("days") || "14";
      return jsonResp(CACHE[`/api/admin/overview-charts?days=${d}`] || CACHE["/api/admin/overview-charts?days=14"]);
    }
    if (pathname === "/api/admin/overview-14d-board") {
      const rk = params.get("range_key") || "14d";
      return jsonResp(CACHE[`/api/admin/overview-14d-board?range_key=${rk}`] || CACHE["/api/admin/overview-14d-board?range_key=14d"]);
    }
    if (pathname === "/api/horse-race/board") {
      return jsonResp(CACHE["/api/horse-race/board"] || { ok: true });
    }
    if (pathname === "/api/adlib/favorites") {
      return jsonResp(CACHE["/api/adlib/favorites"] || { items: [], folders: [], favorites_count: 0 });
    }
    if (pathname === "/api/adlib/curated-vault") {
      return jsonResp(CACHE["/api/adlib/curated-vault"] || { items: [], categories: [], total_count: 0 });
    }
    if (pathname === "/api/adlib/baselines") {
      return jsonResp(CACHE["/api/adlib/baselines"] || { baselines: [] });
    }
    if (pathname === "/api/adlib/hot-keywords") {
      return jsonResp(CACHE["/api/adlib/hot-keywords"] || { keywords: [] });
    }
    if (pathname === "/api/adlib/search") {
      return jsonResp(CACHE["/api/adlib/search"] || { ok: true, ads: [] });
    }
    if (pathname === "/api/knowledge/vault-overview") {
      const cc = (params.get("country_code") || "US").toUpperCase();
      return jsonResp(CACHE[`/api/knowledge/vault-overview?country_code=${cc}`] || CACHE["/api/knowledge/vault-overview?country_code=US"]);
    }
    if (pathname.startsWith("/api/review/sessions/")) {
      const sid = pathname.split("/")[4];
      const hit = CACHE[`/api/review/sessions/${sid}`];
      if (hit) return jsonResp(hit);
      const firstKey = Object.keys(CACHE).find(k => k.startsWith("/api/review/sessions/"));
      return jsonResp(firstKey ? CACHE[firstKey] : { ok: true, session: null });
    }
    if (pathname.startsWith("/api/ai-jobs/")) {
      const jid = decodeURIComponent(pathname.split("/")[3] || "");
      const list = (CACHE["/api/ai-jobs"] && CACHE["/api/ai-jobs"].jobs) || [];
      const found = list.find(j => j.job_id === jid) || list[0] || { job_id: jid, status: "SUCCEEDED" };
      return jsonResp(found);
    }
    if (pathname === "/api/me/cockpit") {
      const puid = params.get("preview_user_id") || "u_lm";
      return jsonResp(CACHE[`/api/me/cockpit?preview_user_id=${puid}`] || CACHE["/api/me/cockpit?preview_user_id=u_lm"] || { empty: false });
    }
    if (pathname === "/api/voc/insights") {
      return jsonResp(CACHE["/api/voc/insights?country_code=US"] || { insights: [] });
    }
    if (pathname === "/api/ad-accounts/available") {
      const wb = CACHE["/api/workbench"] || {};
      return jsonResp({ ok: true, accounts: wb.ad_accounts_all || wb.ad_accounts || [] });
    }
    if (pathname.endsWith("/link-options")) {
      const wb = CACHE["/api/workbench"] || {};
      return jsonResp({ ok: true, skus: wb.sku_catalog || [], landing_pages: [] });
    }
    if (pathname === "/api/adlib/detail") {
      const aid = params.get("id") || "";
      const pool = []
        .concat((CACHE["/api/adlib/search"] && CACHE["/api/adlib/search"].ads) || [])
        .concat((CACHE["/api/adlib/curated-vault"] && CACHE["/api/adlib/curated-vault"].items) || [])
        .concat((CACHE["/api/adlib/favorites"] && CACHE["/api/adlib/favorites"].items) || []);
      const hit = pool.find(x => String(x.id || x.ad_archive_id || "") === aid) || pool[0] || {};
      return jsonResp({ ok: true, ad: hit, ...hit });
    }
    if (method !== "GET") {
      return jsonResp({ ok: true, rating: "LIKE", message_cn: "UI 演示离线预览模式（数据只读保护）" });
    }
    return jsonResp({ ok: true });
  };

  function makeOfflineAdPoster(seedText) {
    const label = String(seedText || "Ad Creative").slice(0, 26).replace(/[<>&"']/g, "");
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="480" height="320" viewBox="0 0 480 320"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#0F172A"/><stop offset="100%" stop-color="#1E293B"/></linearGradient></defs><rect width="480" height="320" fill="url(#g)"/><circle cx="390" cy="70" r="95" fill="#38BDF8" fill-opacity="0.12"/><circle cx="95" cy="255" r="110" fill="#6366F1" fill-opacity="0.14"/><rect x="28" y="28" width="108" height="24" rx="12" fill="#38BDF8" fill-opacity="0.18"/><text x="82" y="44" text-anchor="middle" fill="#7DD3FC" font-family="sans-serif" font-size="11" font-weight="700">CREATIVE SNAPSHOT</text><text x="240" y="164" text-anchor="middle" fill="#F8FAFC" font-family="sans-serif" font-size="17" font-weight="700">${label}</text><text x="240" y="192" text-anchor="middle" fill="#94A3B8" font-family="sans-serif" font-size="12">离线快照预览图</text></svg>`;
    return "data:image/svg+xml;utf8," + encodeURIComponent(svg);
  }

  // Intercept innerHTML before browser parses `/api/media/...` or `/api/adlib/...` so zero 404 requests fire!
  try {
    const htmlDesc = Object.getOwnPropertyDescriptor(Element.prototype, "innerHTML");
    if (htmlDesc && htmlDesc.set) {
      Object.defineProperty(Element.prototype, "innerHTML", {
        get: htmlDesc.get,
        set(val) {
          let s = String(val == null ? "" : val);
          if (s.includes("/api/media/creative/") || s.includes("/api/adlib/media") || s.includes("/api/adlib/ext-img")) {
            s = s.replace(/\/api\/media\/creative\/([a-zA-Z0-9_\-]+)/g, (_, code) => makeOfflineAdPoster("素材 " + code));
            s = s.replace(/\/api\/adlib\/(?:media|ext-img)\?[^"'\s>]+/g, () => makeOfflineAdPoster("竞品素材预览"));
          }
          return htmlDesc.set.call(this, s);
        },
        configurable: true,
      });
    }
  } catch (_) {}

  function patchOfflineMediaProxy(root) {
    if (!root || !root.querySelectorAll) return;
    root.querySelectorAll('img[src*="/api/adlib/"], img[src*="/api/media/"]').forEach(img => {
      try {
        const rawSrc = img.getAttribute("src") || "";
        if (rawSrc.includes("/api/media/")) {
          const code = rawSrc.split("/").pop().split("?")[0] || "Creative";
          img.src = makeOfflineAdPoster("素材 " + code);
          return;
        }
        const u = new URL(rawSrc, "http://localhost").searchParams.get("u") || "";
        if (u.startsWith("../data/uploads/")) {
          img.src = u;
        } else {
          const card = img.closest("[data-ad-id], .intel-card, .stage-box, .recessed-box");
          const titleEl = card && card.querySelector("strong, .sub-title");
          img.src = makeOfflineAdPoster(titleEl ? titleEl.textContent.trim() : "Peptide Ad Creative");
        }
      } catch (_) {
        img.src = makeOfflineAdPoster("Peptide Ad Creative");
      }
    });
    root.querySelectorAll('video[poster*="/api/adlib/"]').forEach(vid => {
      vid.poster = makeOfflineAdPoster("Video Ad Creative");
      if ((vid.getAttribute("src") || "").includes("/api/adlib/")) vid.removeAttribute("src");
    });
  }

  window.addEventListener("error", (ev) => {
    const t = ev && ev.target;
    if (t && t.tagName === "IMG" && !(t.getAttribute("src") || "").startsWith("data:image/svg")) {
      t.src = makeOfflineAdPoster("Creative Preview");
    }
  }, true);

  // Auto-populate AdLib search cards once when opening `adlib` tab so cached ads appear immediately
  let adlibSeeded = false;
  const mutObs = new MutationObserver(() => {
    patchOfflineMediaProxy(document.body);
    const form = document.getElementById("form-adlib-search");
    if (form && !adlibSeeded) {
      adlibSeeded = true;
      setTimeout(() => {
        const btn = document.getElementById("btn-adlib-submit");
        if (btn) btn.click();
      }, 30);
    }
  });

  document.addEventListener("DOMContentLoaded", () => {
    mutObs.observe(document.body, { childList: true, subtree: true });

    if (!isIframe) {
      const back = document.createElement("a");
      back.href = "./index.html";
      back.textContent = "← 返回 19 套 UI 皮肤对比总控台";
      back.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:9999;padding:7px 13px;border-radius:999px;background:rgba(15,23,42,0.92);color:#F8FAFC;border:1px solid rgba(255,255,255,0.18);box-shadow:0 8px 24px rgba(0,0,0,0.3);font-size:12px;font-weight:600;text-decoration:none;backdrop-filter:blur(8px);";
      document.body.appendChild(back);
    }
  });

  // Bidirectional Sync with Master Comparison Hub (`ui-demo/index.html`)
  let suppressEcho = false;
  let suppressScroll = false;

  document.addEventListener("click", (e) => {
    if (!isIframe || suppressEcho) return;
    const navBtn = e.target.closest("#nav-tabs [data-tab]");
    if (navBtn) {
      window.scrollTo(0, 0);
      try { window.parent.postMessage({ type: "DEMO_TAB_CHANGED", tab: navBtn.getAttribute("data-tab") }, "*"); } catch (_) {}
      return;
    }
    const jumpBtn = e.target.closest("[data-admin-jump]");
    if (jumpBtn) {
      window.scrollTo(0, 0);
      const raw = jumpBtn.getAttribute("data-admin-jump");
      const mapped = raw === "review_hub" ? "review_rules" : (raw === "creative_perf" ? "creatives_sku" : raw);
      try { window.parent.postMessage({ type: "DEMO_TAB_CHANGED", tab: mapped }, "*"); } catch (_) {}
      return;
    }
    const daysBtn = e.target.closest("[data-chart-days]");
    if (daysBtn) {
      try { window.parent.postMessage({ type: "DEMO_DAYS_CHANGED", days: Number(daysBtn.getAttribute("data-chart-days")) }, "*"); } catch (_) {}
      return;
    }
    for (const attr of ["data-admin-focus-site", "data-admin-14d-mode", "data-admin-14d-range", "data-kv-sub", "data-adlib-sub", "data-lab-mode", "data-sku-curr", "data-hr-tab"]) {
      const hit = e.target.closest(`[${attr}]`);
      if (hit) {
        try { window.parent.postMessage({ type: "DEMO_ATTR_CLICK", attr, val: hit.getAttribute(attr) }, "*"); } catch (_) {}
        return;
      }
    }
  });

  document.addEventListener("change", (e) => {
    if (!isIframe || suppressEcho) return;
    if (e.target && e.target.id === "site-filter-select") {
      try { window.parent.postMessage({ type: "DEMO_SITE_CHANGED", siteId: e.target.value || "" }, "*"); } catch (_) {}
    }
  });

  window.addEventListener("scroll", () => {
    if (!isIframe || suppressScroll) return;
    const de = document.scrollingElement || document.documentElement;
    const maxS = Math.max(1, de.scrollHeight - de.clientHeight);
    if (maxS <= 2) return;
    try { window.parent.postMessage({ type: "DEMO_SCROLL", ratio: de.scrollTop / maxS, skinId }, "*"); } catch (_) {}
  }, { passive: true });

  window.addEventListener("message", (ev) => {
    const msg = ev.data;
    if (!msg || typeof msg !== "object") return;
    if (msg.type === "SYNC_SCROLL" && typeof msg.ratio === "number") {
      suppressScroll = true;
      const de = document.scrollingElement || document.documentElement;
      de.scrollTop = Math.round(msg.ratio * Math.max(0, de.scrollHeight - de.clientHeight));
      setTimeout(() => { suppressScroll = false; }, 55);
    } else if (msg.type === "SET_TAB" && msg.tab) {
      suppressEcho = true;
      const btn = document.querySelector(`#nav-tabs [data-tab="${CSS.escape(msg.tab)}"]`);
      if (btn && !btn.classList.contains("is-active")) btn.click();
      window.scrollTo(0, 0);
      setTimeout(() => { suppressEcho = false; }, 40);
    } else if (msg.type === "SET_DAYS" && msg.days) {
      suppressEcho = true;
      const btn = document.querySelector(`[data-chart-days="${CSS.escape(String(msg.days))}"]`);
      if (btn && !btn.classList.contains("is-active")) btn.click();
      setTimeout(() => { suppressEcho = false; }, 40);
    } else if (msg.type === "SET_SITE") {
      suppressEcho = true;
      const sel = document.getElementById("site-filter-select");
      if (sel && sel.value !== String(msg.siteId || "")) {
        sel.value = String(msg.siteId || "");
        sel.dispatchEvent(new Event("change", { bubbles: true }));
      }
      setTimeout(() => { suppressEcho = false; }, 40);
    } else if (msg.type === "CLICK_ATTR" && msg.attr) {
      suppressEcho = true;
      const el = document.querySelector(`[${msg.attr}="${CSS.escape(String(msg.val || ""))}"]`);
      if (el) el.click();
      setTimeout(() => { suppressEcho = false; }, 40);
    }
  });
})();
