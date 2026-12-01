/* Peptides Ad Brain V3.1 — Plain-Language Frontend Controller (Zero External CDN) */
(() => {
  "use strict";

  const STATE = {
    user: null,
    wb: null,
    cockpit: null,
    adminCharts: null,
    activeTab: null,
    previewUserId: "",
    cockpitRange: "7d_pt",
    cockpitStartDate: "",
    cockpitEndDate: "",
    cockpitPeriodBoard: null,
    cockpitBottomTab: "actions",
    cockpitReportType: "daily",
    cockpitSubtab: "actions",
    cockpitReportIdx: 0,
    cockpitHeatmapFilter: "all",
    cockpitHeatmapDate: "",
    cockpitGenPeriod: "",
    cockpitChatSession: null,
    cockpitFeedbackMap: {},
    adminChartDays: 14,
    adminRangeKey: "14d_pt",
    adminFocusedSiteId: "",
    admin14dAggMode: "sum",
    admin14dQuickRange: "",
    admin14dOverrideBoard: null,
    // Creative Lab & Link Gen prefill bridge
    labMode: "PRE_LAUNCH_DRAFT",
    labLastResult: null,
    labHistory: [],
    labSelectedFolder: "",
    labSelectedIntelIds: new Set(),
    labCopyIntensity: "AGGRESSIVE",
    selectedCsvAdAccountId: "",
    linkPrefill: null,
    linkDraftAudit: null,
    linkIssuedResult: null,
    issuePrecheckResult: null,
    // Review Hub state
    reviewSessions: [],
    reviewSessionSearch: "",
    reviewSidebarCollapsed: false,
    reviewPresetsExpanded: false,
    reviewRecommendations: null,
    reviewAskMode: "deep",
    reviewWarmTimer: null,
    activeSession: null,
    reviewExplicitNew: false,
    reviewStreamAbort: null,
    activeReviewStreamSid: null,
    cockpitStreamAbort: null,
    reviewMountedSelection: null,
    playbookDraft: null,
    // Unified Horse-Race Creative Table state (single 5-column table + status pills)
    hrActiveTab: "all_running",
    hrSiteFilter: "",
    hrSortBy: "race",
    hrCountryFilter: "",
    hrSearch: "",
    hrOnlyPromote: false,
    hrShowUnverified: false,
    hrStartDate: "",
    hrEndDate: "",
    hrBoardData: null,
    hrWindowAiResult: null,
    hrWindowAiLoading: false,
    // External bridges state
    availableAdAccounts: [],
    availableAdAccountsLoaded: false,
    scrmStatus: null,
    // Issue-link vault filter & sort state + pending file cache (survives precheck re-renders!)
    issueLinksCountry: "",
    issueLinksTimePreset: "ALL",
    issueLinksDateFrom: "",
    issueLinksDateTo: "",
    issueLinksQuery: "",
    issueLinksSort: "created_desc",
    issueLinksShowArchived: false,
    issuePendingFile: null,
    issuePendingFileUrl: "",
    issuePrecheckFileKey: "",
    lbSortKey: "score_personal",
    lbSortAsc: false,
    lbSearch: "",
    lbCountry: "",
    lbState: "",
    // Upload receipt & post-upload joint Meta x Store AI diagnosis (persisted per site in SQLite)
    csvUploadSiteId: "",
    csvReceipt: null,
    csvAiVerdict: null,
    csvAiLoading: false,
    persistedUploadDiagnoses: {},
    // 30-second live Store Bridge pull telemetry for topbar AB logo ring
    storeSyncStatus: null,
    storeSyncTimer: null,
    storeSyncPollTimer: null,
    storeSyncManualBusy: false,
    lastStoreSyncSeq: 0,
    lastStoreSyncCalibMs: 0,
    geneFlywheel: null,
    adlibCrossSiteId: "",
    // SKU sheet preview cache & currency/filter state
    skuPreviewData: null,
    skuCurrencyView: "USD",
    skuSearch: "",
    skuFilter: "ALL",
    // TECH console & Competitor Intel Gallery state
    techOverview: null,
    intelGallery: null,
    intelFilterCat: "",
    intelFilterFunnel: "",
    intelFilterCountry: "",
    intelFilterMinDays: 0,
    intelFilterStarred: false,
    intelSearch: "",
    intelSortBy: "days",
    // Selected ad/creative checkboxes
    selectedAdsForReview: new Set(),
    // 4-Layer Knowledge Vault, 80/20 Prescriptions & VoC state
    rxCountry: "US",
    rxBundle: null,
    rxPanelExpanded: false,
    vocTab: "quick",
    vocCountry: "US",
    vocData: null,
    kvCountry: "US",
    kvSubtab: "l1_heatmap",
    kvOverview: null,
    // Team-Wide External Meta Ad Library Monitoring + 8-Dimension Penetration
    adlibSubview: "search",
    adlibMode: "keyword",
    adlibQuery: "Peptides",
    adlibHotKeywords: [
      { term: "Peptides", count: 0, is_default: true },
      { term: "Peptide Vials", count: 0, is_default: true },
      { term: "Peptide distributor", count: 0, is_default: true },
      { term: "Peptide Factory", count: 0, is_default: true },
    ],
    adlibCompanyId: "",
    adlibCompanyName: "",
    adlibCompaniesSuggest: [],
    adlibCountry: "US",
    adlibStatus: "ACTIVE",
    adlibSortBy: "total_impressions",
    adlibExact: false,
    adlibAds: [],
    adlibFeed: {},
    adlibTotal: {},
    adlibCreditsRemaining: null,
    adlibMonitoringReport: null,
    adlibBaselines: [],
    adlibFilterTier: "",
    adlibFilterType: "",
    adlibFilterDest: "",
    adlibFilterText: "",
    adlibMergeVariants: true,
    adlibActiveAdId: "",
    adlibActiveAdSeed: null,
    adlibAdvDir: {},
    adlibAdvFilter: "",
    adlibVault: null,
    adlibVaultCat: "",
    adlibVaultFunnel: "",
    adlibVaultQ: "",
    adlibVaultStarred: false,
    adlibFavorites: null,
    adlibFavFolder: "",
    adlibFavQ: "",
    adlibFavMineOnly: false,
    adlibFavShowAllVault: false,
    adlibLastFavFolder: "默认收藏",
    adlibSiteScope: "",
    adlibReturnSubview: "search",
    adlibScrollBySubview: { search: 0, vault: 0, advertisers: 0 },
    adlibLastClickedAdId: "",
    adlibPendingScrollRestore: null,
    labFavFolder: "",
    labStagedExternal: null,
    csvGuideLang: "zh",
    clockTimer: null,
    _tabReqSeq: 0,
    _overviewReqSeq: 0,
    _cockpitReqSeq: 0,
    _periodBoardReqSeq: 0,
  };

  const ADMIN_TABS = [
    { key: "overview", icon: "📊", label: "全盘数据总览", group: "盯盘与赛马" },
    { key: "creatives_sku", icon: "🏆", label: "全队素材与选品", group: "盯盘与赛马" },
    { key: "adlib", icon: "📚", label: "外部素材库", group: "找图与审改" },
    { key: "creative_lab", icon: "🔍", label: "素材解析与改优", group: "找图与审改" },
    { key: "review_rules", icon: "📝", label: "全盘复盘与规则", group: "进化与配置" },
    { key: "config", icon: "⚙️", label: "系统与货盘配置", group: "进化与配置" },
    { key: "task_queue", icon: "📋", label: "任务队列", group: "后台任务" },
  ];

  const TECH_TABS = [
    { key: "tech_scrapers", icon: "🔧", label: "采集管道运维" },
    { key: "tech_ai", icon: "🤖", label: "AI 引擎配置" },
    { key: "tech_health", icon: "🩺", label: "站点与埋点健康" },
  ];

  const BUYER_TABS = [
    { key: "my_cockpit", icon: "📊", label: "个人数据看板", group: "每日开局与盯盘" },
    { key: "campaigns_creatives", icon: "🏁", label: "计划与赛马表现", group: "每日开局与盯盘" },
    { key: "today_tasks", icon: "🎯", label: "今日任务指引", group: "每日开局与盯盘" },
    { key: "creative_lab", icon: "🔍", label: "素材解析改优", group: "找图 · 改图 · 上新" },
    { key: "adlib", icon: "📚", label: "外部素材库", group: "找图 · 改图 · 上新" },
    { key: "issue_link", icon: "🔗", label: "生成投放链接", group: "找图 · 改图 · 上新" },
    { key: "my_review_growth", icon: "📝", label: "复盘与成长诊断", group: "复盘与进化" },
    { key: "task_queue", icon: "📋", label: "任务队列", group: "后台任务" },
  ];

  // ---- Utilities ----
  function esc(v) {
    return String(v ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatInlineMd(rawLine) {
    return esc(rawLine || "")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, '<code class="mono" style="background:var(--tint-brand);color:var(--signal-brand);padding:1px 5px;border-radius:4px;">$1</code>');
  }

  function safeExternalUrl(rawUrl) {
    const s = String(rawUrl || "").trim();
    if (!s) return "";
    try {
      const u = new URL(s, window.location.origin);
      return (u.protocol === "http:" || u.protocol === "https:") ? u.href : "";
    } catch (_) {
      return "";
    }
  }

  function renderSimpleMd(text) {
    const normalized = String(text || "")
      .replace(/^([-*])\s*\r?\n\s*/gm, "$1 ")
      .replace(/([^\r\n])\s+([*-]\s+(?:\*\*)?[①②③④⑤1-9])/g, "$1\n$2");
    const lines = normalized.split(/\r?\n/);
    const out = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      const trimmed = line.trim();
      // Parse Markdown Table block
      if (trimmed.startsWith("|") && trimmed.endsWith("|") && i + 1 < lines.length && /^\s*\|[\s:\-|]+\|\s*$/.test(lines[i + 1])) {
        const headers = trimmed.slice(1, -1).split("|").map(c => formatInlineMd(c.trim()));
        i += 2;
        const bodyRows = [];
        while (i < lines.length && lines[i].trim().startsWith("|") && lines[i].trim().endsWith("|")) {
          const cells = lines[i].trim().slice(1, -1).split("|").map(c => formatInlineMd(c.trim()));
          bodyRows.push(`<tr>${cells.map(c => `<td>${c}</td>`).join("")}</tr>`);
          i++;
        }
        out.push(`<div class="md-table-wrap"><table class="md-table"><thead><tr>${headers.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${bodyRows.join("")}</tbody></table></div>`);
        continue;
      }
      if (/^#{1,4}\s+/.test(trimmed)) {
        out.push(`<div class="md-h3">${formatInlineMd(trimmed.replace(/^#{1,4}\s+/, ""))}</div>`);
      } else if (/^(?:---|\*\*\*|___)\s*$/.test(trimmed)) {
        out.push(`<hr style="border:none;border-top:1px solid rgba(148,163,184,0.35);margin:10px 0;">`);
      } else if (/^[-*]\s+/.test(trimmed)) {
        out.push(`<div style="padding-left:10px;">• ${formatInlineMd(trimmed.replace(/^[-*]\s+/, ""))}</div>`);
      } else if (/^\d+[.、．]\s+/.test(trimmed)) {
        const mNum = trimmed.match(/^(\d+[.、．])\s+(.*)$/);
        out.push(`<div style="padding-left:8px;margin-top:2px;"><strong>${esc(mNum[1])}</strong> ${formatInlineMd(mNum[2])}</div>`);
      } else if (trimmed === "") {
        out.push(`<div style="height:4px;"></div>`);
      } else {
        out.push(`<div>${formatInlineMd(line)}</div>`);
      }
      i++;
    }
    return out.join("");
  }

  function toast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.remove("is-hidden");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.add("is-hidden"), 3200);
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, { credentials: "same-origin", ...opts });
    const ct = res.headers.get("content-type") || "";
    const data = ct.includes("application/json") ? await res.json() : await res.text();
    if (!res.ok) {
      const detail = typeof data === "object" && data ? data.detail || JSON.stringify(data) : String(data);
      throw new Error(detail || `请求失败 (${res.status})`);
    }
    return data;
  }

  // ---- Unified Manual AI Generation Loading Engine (Spinner + Live Elapsed Timer + Card Shimmer Banner) ----
  function buildAiModalSkeletonHtml(stageTitle = "AI 正在深度推演生成中…", subNote = "正在读取四层进化知识库与站内真值数据，请稍候…") {
    return `
      <div class="ai-modal-loader">
        <div class="ai-work-banner" style="margin-bottom:0;">
          <div class="ai-work-bar"></div>
          <div class="ai-work-main">
            <div class="ai-orbit-spinner"></div>
            <div>
              <div class="ai-work-stage" data-ai-modal-stage>${esc(stageTitle)}</div>
              <div class="ai-work-sub">${esc(subNote)}</div>
            </div>
          </div>
          <span class="ai-work-timer" data-ai-modal-timer>0.0s</span>
        </div>
        <div class="ai-skeleton-card">
          <div class="ai-skeleton-line w-40"></div>
          <div class="ai-skeleton-line w-95"></div>
          <div class="ai-skeleton-line w-85"></div>
        </div>
        <div class="ai-skeleton-card">
          <div class="ai-skeleton-line w-65"></div>
          <div class="ai-skeleton-line w-95"></div>
          <div class="ai-skeleton-line w-65"></div>
        </div>
      </div>
    `;
  }

  const ACTIVE_BG_AI_JOBS = new Map();
  const TASK_QUEUE_JOBS = new Map(); // job_id -> full or summary job record
  const TASK_QUEUE_UNREAD = new Set(); // completed job_ids not yet viewed
  const TASK_QUEUE_CALLBACKS = new Map(); // job_id -> { onDone, onFail }
  let _bgPillTimer = null;
  let _tqPollTimer = null;
  let _floatingNoticeJobId = null; // finished/failed job pinned on bottom floating pill until dismissed/opened

  function _updateTaskQueueNavBadge() {
    const btn = document.querySelector('#nav-tabs [data-tab="task_queue"]');
    if (!btn) return;
    let badge = btn.querySelector(".nav-tab-badge");
    const runningCnt = Array.from(TASK_QUEUE_JOBS.values()).filter(j => j.status === "RUNNING" || j.status === "QUEUED").length;
    const unreadCnt = TASK_QUEUE_UNREAD.size;
    if (runningCnt === 0 && unreadCnt === 0) {
      if (badge) badge.remove();
      return;
    }
    if (!badge) {
      badge = document.createElement("span");
      badge.className = "nav-tab-badge";
      btn.appendChild(badge);
    }
    if (runningCnt > 0) {
      badge.className = "nav-tab-badge is-running";
      badge.textContent = `${runningCnt} 跑中`;
    } else {
      badge.className = "nav-tab-badge is-unread";
      badge.textContent = `${unreadCnt} 完成`;
    }
  }

  function _syncFloatingAiPill() {
    _updateTaskQueueNavBadge();
    let pill = document.getElementById("ai-bg-floating-pill");
    const runningList = Array.from(TASK_QUEUE_JOBS.values()).filter(j => j.status === "RUNNING" || j.status === "QUEUED");
    const noticeJob = _floatingNoticeJobId ? TASK_QUEUE_JOBS.get(_floatingNoticeJobId) : null;

    if (runningList.length === 0 && !noticeJob) {
      if (pill) pill.remove();
      if (_bgPillTimer) {
        clearInterval(_bgPillTimer);
        _bgPillTimer = null;
      }
      return;
    }
    if (!pill) {
      pill = document.createElement("div");
      pill.id = "ai-bg-floating-pill";
      pill.className = "ai-bg-floating-pill";
      document.body.appendChild(pill);
    }

    if (runningList.length > 0) {
      if (document.hidden) return;
      const topJob = runningList[0];
      const started = topJob._localStartedAt || performance.now();
      const baseSec = topJob._baseElapsedSec || 0;
      const sec = (baseSec + (performance.now() - started) / 1000).toFixed(1);
      const cntBadge = runningList.length > 1 ? ` (${runningList.length} 项并行)` : "";
      pill.className = "ai-bg-floating-pill";
      pill.innerHTML = `
        <span class="ai-orbit-spinner"></span>
        <span style="min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">AI 后台执行中${cntBadge}：<strong>${esc(topJob.title_cn || "后台任务")}</strong> · ${sec}s</span>
        <button type="button" class="pill-mini-btn is-primary" data-pill-open-queue>📋 任务队列</button>
      `;
      pill.querySelector("[data-pill-open-queue]")?.addEventListener("click", () => switchTab("task_queue"));
      if (!_bgPillTimer) {
        _bgPillTimer = setInterval(_syncFloatingAiPill, 250);
      }
      return;
    }

    // No running jobs, show completed/failed interactive notice until user opens or dismisses!
    if (_bgPillTimer) {
      clearInterval(_bgPillTimer);
      _bgPillTimer = null;
    }
    const isOk = noticeJob.status === "SUCCEEDED";
    pill.className = `ai-bg-floating-pill ${isOk ? "is-done" : "is-err"}`;
    pill.innerHTML = `
      <span>${isOk ? "✅" : "⚠️"}</span>
      <span style="min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${isOk ? "已完成" : "失败"}：<strong>${esc(noticeJob.title_cn || "后台任务")}</strong></span>
      ${isOk ? `<button type="button" class="pill-mini-btn is-emerald" data-pill-preview>🪟 悬浮窗看结果</button>` : ""}
      ${isOk ? `<button type="button" class="pill-mini-btn" data-pill-jump>↪ 跳回原页</button>` : `<button type="button" class="pill-mini-btn" data-pill-open-queue>📋 看队列</button>`}
      <button type="button" class="pill-mini-btn" data-pill-close title="收起">×</button>
    `;
    pill.querySelector("[data-pill-preview]")?.addEventListener("click", () => {
      _floatingNoticeJobId = null;
      _syncFloatingAiPill();
      openTaskResultModal(noticeJob.job_id);
    });
    pill.querySelector("[data-pill-jump]")?.addEventListener("click", () => {
      _floatingNoticeJobId = null;
      _syncFloatingAiPill();
      jumpToTaskResult(noticeJob.job_id);
    });
    pill.querySelector("[data-pill-open-queue]")?.addEventListener("click", () => {
      _floatingNoticeJobId = null;
      _syncFloatingAiPill();
      switchTab("task_queue");
    });
    pill.querySelector("[data-pill-close]")?.addEventListener("click", () => {
      _floatingNoticeJobId = null;
      _syncFloatingAiPill();
    });
  }

  function _upsertTaskQueueJob(rec) {
    if (!rec || !rec.job_id) return null;
    const prev = TASK_QUEUE_JOBS.get(rec.job_id) || {};
    const merged = {
      ...prev,
      ...rec,
      meta: { ...(prev.meta || {}), ...(rec.meta || {}) },
    };
    if ((merged.status === "RUNNING" || merged.status === "QUEUED") && !merged._localStartedAt) {
      merged._localStartedAt = performance.now();
      merged._baseElapsedSec = Number(merged.elapsed_sec || 0);
    }
    TASK_QUEUE_JOBS.set(merged.job_id, merged);
    return merged;
  }

  function _ensureTaskQueuePoller() {
    if (_tqPollTimer) return;
    _tqPollTimer = setInterval(async () => {
      const running = Array.from(TASK_QUEUE_JOBS.values()).filter(j => j.status === "RUNNING" || j.status === "QUEUED");
      if (running.length === 0) {
        clearInterval(_tqPollTimer);
        _tqPollTimer = null;
        return;
      }
      for (const job of running) {
        try {
          const st = await api(`/api/ai-jobs/${encodeURIComponent(job.job_id)}`);
          const updated = _upsertTaskQueueJob(st);
          if (st.status === "SUCCEEDED") {
            ACTIVE_BG_AI_JOBS.delete(job.job_id);
            const cb = TASK_QUEUE_CALLBACKS.get(job.job_id);
            TASK_QUEUE_CALLBACKS.delete(job.job_id);
            let handledInline = false;
            if (cb?.onDone) {
              try { handledInline = Boolean(await cb.onDone(st.result, updated)); } catch (_) {}
            }
            if (!handledInline) {
              TASK_QUEUE_UNREAD.add(job.job_id);
              _floatingNoticeJobId = job.job_id;
            }
            if (STATE.activeTab === "task_queue") renderTaskQueuePage();
          } else if (st.status === "FAILED") {
            ACTIVE_BG_AI_JOBS.delete(job.job_id);
            const cb = TASK_QUEUE_CALLBACKS.get(job.job_id);
            TASK_QUEUE_CALLBACKS.delete(job.job_id);
            if (cb?.onFail) {
              try { cb.onFail(new Error(st.error || "后台 AI 任务执行失败"), updated); } catch (_) {}
            }
            _floatingNoticeJobId = job.job_id;
            if (STATE.activeTab === "task_queue") renderTaskQueuePage();
          }
        } catch (_) {}
      }
      _syncFloatingAiPill();
    }, 1100);
  }

  async function syncTaskQueueFromServer() {
    if (!STATE.user || STATE.user.role === "TECH") return;
    try {
      const res = await api("/api/ai-jobs");
      for (const j of (res.jobs || [])) {
        _upsertTaskQueueJob(j);
      }
      const hasRunning = Array.from(TASK_QUEUE_JOBS.values()).some(j => j.status === "RUNNING" || j.status === "QUEUED");
      if (hasRunning) _ensureTaskQueuePoller();
      _syncFloatingAiPill();
    } catch (_) {}
  }

  async function dispatchAiTaskToQueue(url, opts = {}, fallbackTitle = "AI 后台任务", callbacks = {}) {
    const reqOpts = { ...opts };
    if (reqOpts.body instanceof FormData) {
      reqOpts.body.set("async_job", "1");
    } else if (typeof reqOpts.body === "string") {
      try {
        const parsed = JSON.parse(reqOpts.body || "{}");
        reqOpts.body = JSON.stringify({ ...parsed, async_job: true });
      } catch (_) {}
    } else if (!reqOpts.body && (reqOpts.method || "POST").toUpperCase() === "POST") {
      reqOpts.headers = { ...(reqOpts.headers || {}), "Content-Type": "application/json" };
      reqOpts.body = JSON.stringify({ async_job: true });
    }
    const init = await api(url, reqOpts);
    if (!init || !init.async_job || !init.job_id) {
      if (callbacks?.onDone) await callbacks.onDone(init, null);
      return { immediate: true, result: init };
    }
    const job = _upsertTaskQueueJob({
      ...init,
      title_cn: init.title_cn || fallbackTitle,
      _localStartedAt: performance.now(),
      _baseElapsedSec: 0,
    });
    ACTIVE_BG_AI_JOBS.set(job.job_id, { jobId: job.job_id, titleCn: job.title_cn, startedAt: performance.now() });
    if (callbacks && (callbacks.onDone || callbacks.onFail)) {
      TASK_QUEUE_CALLBACKS.set(job.job_id, callbacks);
    }
    _syncFloatingAiPill();
    _ensureTaskQueuePoller();
    return { immediate: false, job };
  }

  async function callAiAsync(url, opts = {}, fallbackTitle = "AI 后台推理") {
    const reqOpts = { ...opts };
    if (reqOpts.body instanceof FormData) {
      reqOpts.body.set("async_job", "1");
    } else if (typeof reqOpts.body === "string") {
      try {
        const parsed = JSON.parse(reqOpts.body || "{}");
        reqOpts.body = JSON.stringify({ ...parsed, async_job: true });
      } catch (_) {}
    } else if (!reqOpts.body && (reqOpts.method || "POST").toUpperCase() === "POST") {
      reqOpts.headers = { ...(reqOpts.headers || {}), "Content-Type": "application/json" };
      reqOpts.body = JSON.stringify({ async_job: true });
    }

    const init = await api(url, reqOpts);
    if (!init || !init.async_job || !init.job_id) {
      return init;
    }

    const jobId = init.job_id;
    const tabAtStart = STATE.activeTab;
    _upsertTaskQueueJob({
      ...init,
      title_cn: init.title_cn || fallbackTitle,
      _localStartedAt: performance.now(),
      _baseElapsedSec: 0,
    });
    ACTIVE_BG_AI_JOBS.set(jobId, {
      jobId,
      titleCn: init.title_cn || fallbackTitle,
      startedAt: performance.now(),
    });
    _syncFloatingAiPill();

    try {
      while (true) {
        await new Promise(r => setTimeout(r, 850));
        const st = await api(`/api/ai-jobs/${encodeURIComponent(jobId)}`);
        _upsertTaskQueueJob(st);
        if (st.status === "SUCCEEDED") {
          if (STATE.activeTab !== tabAtStart) {
            TASK_QUEUE_UNREAD.add(jobId);
            _floatingNoticeJobId = jobId;
          }
          if (STATE.activeTab === "task_queue") renderTaskQueuePage();
          return st.result;
        }
        if (st.status === "FAILED") {
          _floatingNoticeJobId = jobId;
          if (STATE.activeTab === "task_queue") renderTaskQueuePage();
          throw new Error(st.error || "后台 AI 任务执行失败");
        }
      }
    } finally {
      ACTIVE_BG_AI_JOBS.delete(jobId);
      _syncFloatingAiPill();
    }
  }

  function buildCrossAnalysisBoardHtml(res, { inModal = false } = {}) {
    const db = res?.decision_brief || {};
    const lvl = String(db.verdict_level || "PARTIAL_BORROW").toUpperCase();
    const isSkip = lvl === "SKIP";
    const isRec = lvl === "RECOMMEND";
    const accentColor = isRec ? "var(--signal-ok)" : (isSkip ? "var(--signal-err)" : "var(--signal-warn)");
    const bgTint = isRec ? "var(--tint-ok)" : (isSkip ? "var(--tint-err)" : "var(--tint-warn)");
    const borderTint = isRec ? "var(--tint-ok-border)" : (isSkip ? "var(--tint-err-border)" : "var(--tint-warn-border)");
    const badgeCls = isRec ? "pill-ok" : (isSkip ? "pill-err" : "pill-warn");
    const csum = db.creative_summary || {
      visual_brief_cn: db.visual_teardown?.structure_cn || db.visual_note_cn || "",
      copy_brief_cn: db.copy_teardown?.structure_cn || "",
    };
    const sections = Array.isArray(db.board_sections) ? db.board_sections : [];
    const pillCls = tone => (tone === "ok" ? "pill-ok" : (tone === "err" ? "pill-err" : (tone === "warn" ? "pill-warn" : "pill-tag")));

    return `
      <div class="cross-fade-in" style="display:flex; flex-direction:column; gap:10px;">
        <!-- 总 · 顶栏：拍板 + 素材速写 -->
        <div style="padding:12px 14px; border-radius:10px; border:1px solid ${borderTint}; background:${bgTint};">
          <div class="row-between" style="flex-wrap:wrap; gap:6px;">
            <div class="chip-row" style="gap:6px;">
              <span class="${badgeCls}" style="font-size:12.5px; font-weight:700;">${esc(db.verdict_badge_cn || "评估中")}</span>
              ${db.track_tag_cn ? `<span class="pill-tag">${esc(db.track_tag_cn)}</span>` : ""}
              ${db.ai_powered ? `<span class="small muted">${db.vision_used ? "👁️ AI 已看图+读文" : "🤖 AI 已读文"}</span>` : ""}
            </div>
            ${!inModal ? (isSkip
              ? `<button type="button" id="btn-cross-skip-back" class="lumi-btn lumi-btn--small">← 跳过，回列表看下一条</button>`
              : `<button type="button" id="btn-cross-go-lab" class="lumi-btn lumi-btn--accent lumi-btn--small">🔬 按这条去审图室改图 →</button>`) : ""}
          </div>
          <div style="font-size:15px; font-weight:600; margin-top:6px; color:var(--text-primary);">${esc(db.verdict_title_cn || "")}</div>
          <div class="small" style="margin-top:3px; color:var(--text-secondary); line-height:1.5;">${esc(db.why_verdict_cn || "")}</div>
          ${(!isSkip && (csum.visual_brief_cn || csum.copy_brief_cn)) ? `
            <div class="cross-sum-grid">
              ${csum.visual_brief_cn ? `<div class="cross-sum-item"><span class="cross-sum-k">🖼️ 画面</span><span>${esc(csum.visual_brief_cn)}</span></div>` : ""}
              ${csum.copy_brief_cn ? `<div class="cross-sum-item"><span class="cross-sum-k">✍️ 文案</span><span>${esc(csum.copy_brief_cn)}</span></div>` : ""}
            </div>
          ` : ""}
        </div>

        <!-- 分 · 中栏：基于站内真实数据的精炼卡片（宁缺毋滥，无数据不凑格） -->
        ${sections.length ? `
          <div class="cross-board-grid" style="${sections.length === 1 ? "grid-template-columns:1fr;" : ""}">
            ${sections.map(sec => {
              const pts = Array.isArray(sec.points) ? sec.points.filter(Boolean) : [];
              const isPlain = sec.key === "mechanism";
              return `
                <div class="cross-sec-card">
                  <div class="cross-sec-head">
                    <span class="cross-sec-title">${esc(sec.icon || "•")} ${esc(sec.title_cn || "")}</span>
                    ${sec.badge_cn ? `<span class="${pillCls(sec.badge_tone)}" style="font-size:11px;">${esc(sec.badge_cn)}</span>` : ""}
                  </div>
                  <ul class="cross-sec-list ${isPlain ? "is-plain" : ""}">
                    ${pts.map(pt => `<li>${esc(pt)}</li>`).join("")}
                  </ul>
                </div>
              `;
            }).join("")}
          </div>
        ` : ""}

        <!-- 总 · 底栏：落地建议 + 核对数据源 -->
        <div class="row-between small" style="flex-wrap:wrap; gap:8px; padding:9px 12px; border-radius:8px; background:var(--surface-dim);">
          <div><strong>👉 建议动作：</strong>${esc(db.site_action_cn || "")}</div>
          ${db.evidence_footer_cn ? `<span class="small muted">${esc(db.evidence_footer_cn)}</span>` : ""}
        </div>
      </div>
    `;
  }

  function _bindLabPanelInteractions(rootEl, data) {
    if (!rootEl || !data) return;
    const res = data;
    rootEl.querySelector("#btn-lab-to-link")?.addEventListener("click", () => {
      const basePre = res?.result?.prefill_for_link_page;
      if (!basePre) return;
      STATE.linkPrefill = {
        ...basePre,
        lab_analysis_id: basePre.lab_analysis_id || res.analysis_id,
        uploaded_thumbnail_url: res.uploaded_thumbnail_url || "",
        l1_product_line: res.result?.inferred_l1?.l1_product_line || basePre.l1_product_line || "",
        l1_offer_structure: res.result?.inferred_l1?.l1_offer_structure || basePre.l1_offer_structure || "",
        l1_target_tier: res.result?.inferred_l1?.l1_target_tier || basePre.l1_target_tier || "",
      };
      closeModal();
      toast("已挂载图片与第 1 套推荐文案 → 进入生成投放链接页");
      switchTab("issue_link");
    });
    rootEl.querySelectorAll("[data-pick-copy-idx]").forEach(btn => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.pickCopyIdx || 0);
        const picked = (res?.result?.copy_prescriptions || [])[idx];
        const basePre = res?.result?.prefill_for_link_page || {};
        if (!picked) return;
        STATE.linkPrefill = {
          ...basePre,
          lab_analysis_id: basePre.lab_analysis_id || res?.analysis_id,
          uploaded_thumbnail_url: res?.uploaded_thumbnail_url || "",
          l1_product_line: res?.result?.inferred_l1?.l1_product_line || basePre.l1_product_line || "",
          l1_offer_structure: res?.result?.inferred_l1?.l1_offer_structure || basePre.l1_offer_structure || "",
          l1_target_tier: res?.result?.inferred_l1?.l1_target_tier || basePre.l1_target_tier || "",
          primary_text: picked.primary_text,
          headline_text: picked.headline_text,
          description_text: picked.description_text,
        };
        closeModal();
        toast(`已选用第 ${idx + 1} 套文案 → 进入生成投放链接页`);
        switchTab("issue_link");
      });
    });
    rootEl.querySelectorAll("[data-copy-txt]").forEach(btn => {
      btn.addEventListener("click", () => copyText(btn.dataset.copyTxt, btn));
    });
  }

  async function _loadFullJob(jobId) {
    let job = TASK_QUEUE_JOBS.get(jobId);
    if (!job || (job.status === "SUCCEEDED" && !job.result)) {
      const full = await api(`/api/ai-jobs/${encodeURIComponent(jobId)}`);
      job = _upsertTaskQueueJob(full);
    }
    return job;
  }

  async function openTaskResultModal(jobId, directLabRecord = null) {
    try {
      if (directLabRecord) {
        const fakeData = {
          analysis_id: directLabRecord.analysis_id,
          uploaded_thumbnail_url: directLabRecord.uploaded_thumbnail_url,
          result: directLabRecord.result,
          evidence_trace: directLabRecord.evidence_trace,
        };
        openModal(`🪟 审图结果悬浮窗 · ${directLabRecord.site_id || ""} (${(directLabRecord.created_at || "").slice(5, 16).replace("T", " ")})`, `
          <div style="display:flex; flex-direction:column; gap:10px;">
            <div class="row-between">
              <span class="small muted">历史存档结果（可一键跳回审图室完整页继续操作）</span>
              <button type="button" id="btn-modal-jump-lab-hist" class="lumi-btn lumi-btn--accent lumi-btn--small">↪ 跳回审图室完整页</button>
            </div>
            ${renderLabResultPanel(fakeData)}
          </div>
        `);
        const mb = document.getElementById("modal-body");
        _bindLabPanelInteractions(mb, fakeData);
        mb?.querySelector("#btn-modal-jump-lab-hist")?.addEventListener("click", () => {
          STATE.labLastResult = fakeData;
          closeModal();
          switchTab("creative_lab");
        });
        return;
      }

      const job = await _loadFullJob(jobId);
      if (!job) return toast("任务记录已过期");
      TASK_QUEUE_UNREAD.delete(jobId);
      _updateTaskQueueNavBadge();
      if (STATE.activeTab === "task_queue") renderTaskQueuePage();

      if (job.status === "RUNNING" || job.status === "QUEUED") {
        return toast("该任务仍在后台运行中，完成后会自动提醒");
      }
      if (job.status === "FAILED") {
        openModal(`⚠️ 任务执行失败 · ${job.title_cn || job.job_id}`, `<div class="banner-err">${esc(job.error || "未知错误")}</div>`);
        return;
      }

      const res = job.result;
      let innerHtml = "";
      if (job.job_type === "CREATIVE_LAB_ANALYZE" && res?.result) {
        innerHtml = renderLabResultPanel(res);
      } else if (job.job_type === "ADLIB_CROSS_ANALYSIS" && res?.decision_brief) {
        innerHtml = buildCrossAnalysisBoardHtml(res, { inModal: true });
      } else if (job.job_type === "GENERATE_REPORT" && res?.report) {
        const rp = res.report;
        innerHtml = `
          <div class="stage-box">
            <div class="sub-title" style="margin-top:0;">${esc(rp.title_cn || "周期诊断报告")}</div>
            <div class="small" style="white-space:pre-wrap; line-height:1.65;">${esc(rp.markdown_body || rp.executive_summary_cn || JSON.stringify(rp, null, 2))}</div>
          </div>
        `;
      } else if (job.job_type === "BATTLE_PLAN_GENERATE" && res?.plan) {
        const pl = res.plan;
        innerHtml = `
          <div class="stage-box">
            <div class="sub-title" style="margin-top:0;">${esc(pl.headline_cn || pl.executive_verdict_cn || "作战方案")}</div>
            <div class="small" style="white-space:pre-wrap; line-height:1.65;">${esc(pl.strategy_md || pl.executive_verdict_cn || JSON.stringify(pl, null, 2))}</div>
          </div>
        `;
      } else {
        innerHtml = `
          <div class="recessed-box small" style="white-space:pre-wrap; line-height:1.6;">${esc(job.result_summary_cn || "任务已完成，请点击右上角跳回原页面查看完整交互面板。")}</div>
        `;
      }

      openModal(`🪟 后台任务结果 · ${job.title_cn || job.job_type}`, `
        <div style="display:flex; flex-direction:column; gap:10px;">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <span class="small muted">耗时 ${Number(job.elapsed_sec || 0).toFixed(1)}s · 完成于 ${esc((job.finished_at || "").slice(11, 19))}</span>
            <button type="button" id="btn-modal-jump-back" class="lumi-btn lumi-btn--accent lumi-btn--small">↪ 跳回原页面继续操作</button>
          </div>
          ${innerHtml}
        </div>
      `);
      const mb = document.getElementById("modal-body");
      if (job.job_type === "CREATIVE_LAB_ANALYZE" && res?.result) {
        _bindLabPanelInteractions(mb, res);
      }
      mb?.querySelector("#btn-modal-jump-back")?.addEventListener("click", () => jumpToTaskResult(jobId));
    } catch (err) {
      toast("打开结果失败：" + err.message);
    }
  }

  async function jumpToTaskResult(jobId) {
    try {
      const job = await _loadFullJob(jobId);
      if (!job) return toast("任务记录已过期");
      TASK_QUEUE_UNREAD.delete(jobId);
      _updateTaskQueueNavBadge();
      closeModal();

      const meta = job.meta || {};
      const jt = job.job_type || "";
      if (jt === "CREATIVE_LAB_ANALYZE" && job.result) {
        STATE.labLastResult = job.result;
        if (meta.scene_mode) STATE.labMode = meta.scene_mode;
        await switchTab("creative_lab");
        return;
      }
      if (jt === "ADLIB_CROSS_ANALYSIS" && meta.ad_id) {
        if (meta.site_id) STATE.adlibCrossSiteId = meta.site_id;
        await switchTab("adlib");
        openAdlib8DPenetration(meta.ad_id);
        return;
      }
      if (jt === "GENERATE_RX_BATCH" && job.result) {
        STATE.rxBundle = job.result;
        STATE.rxPanelExpanded = true;
        await switchTab("today_tasks");
        return;
      }
      const targetTab = meta.source_tab || (STATE.user?.role === "ADMIN" ? "overview" : "my_cockpit");
      await switchTab(targetTab);
    } catch (err) {
      toast("跳转失败：" + err.message);
    }
  }

  function renderTaskQueuePage() {
    const main = document.getElementById("app-main");
    if (!main) return;
    const allJobs = Array.from(TASK_QUEUE_JOBS.values()).sort((a, b) => String(b.created_at || "").localeCompare(String(a.created_at || "")));
    const running = allJobs.filter(j => j.status === "RUNNING" || j.status === "QUEUED");
    const finished = allJobs.filter(j => j.status === "SUCCEEDED" || j.status === "FAILED");
    const labHist = STATE.labHistory || [];

    const fmtT = iso => (iso ? String(iso).slice(5, 19).replace("T", " ") : "-");
    const typeLabel = jt => ({
      CREATIVE_LAB_ANALYZE: "🔍 素材解析改优",
      ADLIB_CROSS_ANALYSIS: "📚 外图研判分析",
      GENERATE_REPORT: "📊 周期诊断报告",
      BATTLE_PLAN_GENERATE: "🧭 作战方案推演",
      GENERATE_RX_BATCH: "🎯 80/20 处方单",
      PRE_AUDIT_LINK: "🔗 上线预审领链",
      COACHING_EVAL: "📝 能力成长诊断",
      VOC_BATCH_EXTRACT: "💬 客户原声提炼",
      ADLIB_LIVE_SEARCH: "📚 外部素材检索",
    }[jt] || jt || "AI 后台任务");

    main.innerHTML = `
      <div class="stage-box" style="margin-bottom:14px;">
        <div class="row-between" style="flex-wrap:wrap; gap:10px;">
          <div>
            <h2 class="section-title" style="margin:0;">📋 后台 AI 任务队列</h2>
            <div class="small muted" style="margin-top:3px;">审图、二创、生成报告等重任务提交后自动在后台并行执行，可随时切页干活，跑完后点悬浮窗查看或一键跳回原页。</div>
          </div>
          <div class="chip-row">
            <span class="pill-tag">运行中 ${running.length}</span>
            <span class="pill-ok">已完成 ${finished.filter(j => j.status === "SUCCEEDED").length}</span>
            ${TASK_QUEUE_UNREAD.size ? `<button type="button" id="btn-tq-read-all" class="lumi-btn lumi-btn--small">✓ 全部标为已读</button>` : ""}
            <button type="button" id="btn-tq-refresh" class="lumi-btn lumi-btn--small">🔄 刷新队列</button>
          </div>
        </div>
      </div>

      ${running.length ? `
        <div class="stage-box" style="margin-bottom:14px;">
          <div class="sub-title" style="margin-top:0;">⏳ 正在后台执行（${running.length}）</div>
          <div style="display:flex; flex-direction:column; gap:10px;">
            ${running.map(j => `
              <div class="tq-card is-running">
                <div class="row-between" style="flex-wrap:wrap; gap:8px;">
                  <div class="chip-row" style="gap:8px;">
                    <span class="cross-skel-dot"></span>
                    <strong>${esc(j.title_cn || typeLabel(j.job_type))}</strong>
                    <span class="pill-tag">${esc(typeLabel(j.job_type))}</span>
                  </div>
                  <span class="small muted mono">已运行 ${Number(j.elapsed_sec || 0).toFixed(1)}s · 发起 ${esc(fmtT(j.created_at))}</span>
                </div>
                <div class="tq-progress-track"><div class="tq-progress-indet"></div></div>
              </div>
            `).join("")}
          </div>
        </div>
      ` : ""}

      <div class="stage-box" style="margin-bottom:14px;">
        <div class="sub-title" style="margin-top:0;">✅ 本次会话已完成 / 失败任务（${finished.length}）</div>
        ${finished.length ? `
          <div style="display:flex; flex-direction:column; gap:10px;">
            ${finished.map(j => {
              const isOk = j.status === "SUCCEEDED";
              const isUnread = TASK_QUEUE_UNREAD.has(j.job_id);
              return `
                <div class="tq-card ${isUnread ? "is-unread" : ""}">
                  <div class="row-between" style="flex-wrap:wrap; gap:8px;">
                    <div class="chip-row" style="gap:7px;">
                      <span class="${isOk ? "pill-ok" : "pill-err"}">${isOk ? "✅ 完成" : "⚠️ 失败"}</span>
                      ${isUnread ? `<span class="pill-ok" style="font-size:11px;">未读</span>` : ""}
                      <strong>${esc(j.title_cn || typeLabel(j.job_type))}</strong>
                      <span class="pill-tag">${esc(typeLabel(j.job_type))}</span>
                    </div>
                    <div class="chip-row" style="gap:6px;">
                      <span class="small muted mono">${Number(j.elapsed_sec || 0).toFixed(1)}s · ${esc(fmtT(j.finished_at || j.created_at))}</span>
                      ${isOk ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-tq-preview="${esc(j.job_id)}">🪟 悬浮窗看结果</button>` : ""}
                      ${isOk ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-tq-jump="${esc(j.job_id)}">↪ 跳回原页</button>` : ""}
                    </div>
                  </div>
                  ${(j.result_summary_cn || j.error) ? `<div class="small ${isOk ? "muted" : ""}" style="${isOk ? "" : "color:var(--error);"}">${esc(isOk ? j.result_summary_cn : j.error)}</div>` : ""}
                </div>
              `;
            }).join("")}
          </div>
        ` : `<div class="small muted">暂无后台任务记录。去「🔍 素材解析改优」上传图片提交，或生成周报/作战方案时会自动出现在这里。</div>`}
      </div>

      ${labHist.length ? `
        <div class="stage-box">
          <div class="sub-title" style="margin-top:0;">🗂️ 历史审图存档（持久化保存，重启不丢）</div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>时间</th><th>站点 / 模式</th><th>一句话结论</th><th>操作</th></tr></thead>
              <tbody>
                ${labHist.slice(0, 12).map((h, idx) => `
                  <tr>
                    <td class="mono small">${esc(fmtT(h.created_at))}</td>
                    <td class="small">${esc(h.site_id || "-")} · ${esc(h.scene_mode === "COMPETITOR_TEARDOWN" ? "拆解同行" : (h.scene_mode === "LIVE_CREATIVE_DIAGNOSIS" ? "老图诊病" : "审新图"))}</td>
                    <td class="small">${esc((h.result?.headline_verdict_cn || "-").slice(0, 64))}</td>
                    <td>
                      <div class="chip-row" style="gap:6px;">
                        <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-tq-lab-hist-view="${idx}">🪟 悬浮窗看</button>
                        <button type="button" class="lumi-btn lumi-btn--small" data-tq-lab-hist-jump="${idx}">↪ 载入审图室</button>
                      </div>
                    </td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      ` : ""}
    `;

    main.querySelector("#btn-tq-refresh")?.addEventListener("click", async () => {
      await syncTaskQueueFromServer();
      try {
        const h = await api("/api/creative-lab/history");
        STATE.labHistory = h.history || [];
      } catch (_) {}
      renderTaskQueuePage();
    });
    main.querySelector("#btn-tq-read-all")?.addEventListener("click", () => {
      TASK_QUEUE_UNREAD.clear();
      _floatingNoticeJobId = null;
      _syncFloatingAiPill();
      renderTaskQueuePage();
    });
    main.querySelectorAll("[data-tq-preview]").forEach(b => {
      b.addEventListener("click", () => openTaskResultModal(b.dataset.tqPreview));
    });
    main.querySelectorAll("[data-tq-jump]").forEach(b => {
      b.addEventListener("click", () => jumpToTaskResult(b.dataset.tqJump));
    });
    main.querySelectorAll("[data-tq-lab-hist-view]").forEach(b => {
      b.addEventListener("click", () => {
        const h = labHist[Number(b.dataset.tqLabHistView)];
        if (h) openTaskResultModal(null, h);
      });
    });
    main.querySelectorAll("[data-tq-lab-hist-jump]").forEach(b => {
      b.addEventListener("click", () => {
        const h = labHist[Number(b.dataset.tqLabHistJump)];
        if (!h) return;
        STATE.labLastResult = { analysis_id: h.analysis_id, uploaded_thumbnail_url: h.uploaded_thumbnail_url, result: h.result, evidence_trace: h.evidence_trace };
        if (h.scene_mode) STATE.labMode = h.scene_mode;
        switchTab("creative_lab");
      });
    });
  }

  async function withAiLoading(triggerEl, opts, asyncFn) {
    const cfg = typeof opts === "string" ? { label: opts } : (opts || {});
    const btnLabel = cfg.label || "AI 生成中…";
    const stages = Array.isArray(cfg.stages) && cfg.stages.length
      ? cfg.stages
      : [btnLabel, "大模型正在结合四层知识库后台异步推演…", "正在校验业务红线与结构化输出…"];
    const subHint = cfg.subHint || "后台异步执行中，您可以随时切换其他页面继续操作，完成后自动提醒";
    const btn = triggerEl && triggerEl.tagName ? triggerEl : null;
    if (btn && btn.dataset.aiBusy === "1") return;

    const origHtml = btn ? btn.innerHTML : "";
    const origDisabled = btn ? btn.disabled : false;
    let bannerEl = null;
    let addedOverlayHostCls = false;

    const hostCard = cfg.bannerHost !== false
      ? (cfg.bannerHost || (btn ? (btn.closest(".stage-box, .recessed-box") || btn.closest("form")) : null))
      : null;
    if (hostCard && !hostCard.querySelector(":scope > .ai-work-banner")) {
      const hostRect = hostCard.getBoundingClientRect();
      const hostH = hostRect.height || hostCard.offsetHeight || 0;
      let overlayCls = "";
      if (cfg.overlayMode === "inline") {
        overlayCls = "";
      } else if (hostH > 0 && hostH <= 104) {
        overlayCls = hostH < 56 ? " is-overlay-fill is-compact" : " is-overlay-fill";
      } else if (hostH > 104) {
        let dockBottom = false;
        if (btn && hostCard.contains(btn)) {
          const btnRect = btn.getBoundingClientRect();
          dockBottom = (btnRect.top - hostRect.top) > (hostH * 0.55);
        }
        overlayCls = dockBottom ? " is-overlay-bottom" : " is-overlay-top";
      }
      if (overlayCls && window.getComputedStyle(hostCard).position === "static") {
        hostCard.classList.add("has-ai-work-overlay");
        addedOverlayHostCls = true;
      }
      bannerEl = document.createElement("div");
      bannerEl.className = `ai-work-banner${overlayCls}`;
      bannerEl.innerHTML = `
        <div class="ai-work-bar"></div>
        <div class="ai-work-main">
          <div class="ai-orbit-spinner"></div>
          <div class="ai-work-text">
            <div class="ai-work-stage" data-ai-stage-txt>${esc(stages[0])}</div>
            <div class="ai-work-sub">${esc(subHint)}</div>
          </div>
        </div>
        <span class="ai-work-timer" data-ai-banner-sec>0.0s</span>
      `;
      hostCard.insertBefore(bannerEl, hostCard.firstChild);
    }

    if (btn) {
      btn.dataset.aiBusy = "1";
      btn.disabled = true;
      if (bannerEl) {
        btn.classList.add("is-ai-hidden-by-banner");
      } else {
        btn.classList.add("is-ai-loading");
        btn.innerHTML = `<span class="ai-spin-ring"></span><span data-ai-btn-txt>${esc(btnLabel)}</span><span class="ai-elapsed-chip" data-ai-btn-sec>0.0s</span>`;
      }
    }

    const t0 = performance.now();
    const timerId = setInterval(() => {
      const elapsed = (performance.now() - t0) / 1000;
      const secTxt = `${elapsed.toFixed(1)}s`;
      if (btn) {
        const chip = btn.querySelector("[data-ai-btn-sec]");
        if (chip) chip.textContent = secTxt;
      }
      if (bannerEl) {
        const tEl = bannerEl.querySelector("[data-ai-banner-sec]");
        if (tEl) tEl.textContent = secTxt;
        const stEl = bannerEl.querySelector("[data-ai-stage-txt]");
        if (stEl && stages.length > 1) {
          const idx = elapsed < 3.2 ? 0 : (elapsed < 8.5 ? Math.min(1, stages.length - 1) : Math.min(2, stages.length - 1));
          stEl.textContent = stages[idx];
        }
      }
    }, 100);

    try {
      return await asyncFn();
    } finally {
      clearInterval(timerId);
      if (bannerEl && bannerEl.parentNode) {
        bannerEl.remove();
      }
      if (addedOverlayHostCls && hostCard && document.body.contains(hostCard)) {
        hostCard.classList.remove("has-ai-work-overlay");
      }
      if (btn) {
        delete btn.dataset.aiBusy;
        if (document.body.contains(btn)) {
          btn.classList.remove("is-ai-loading", "is-ai-hidden-by-banner");
          btn.disabled = origDisabled;
          btn.innerHTML = origHtml;
        }
      }
    }
  }

  function _shortSkin(lbl) {
    return String(lbl || "").replace(/\s*\([^)]*\)/g, "").trim();
  }

  function _shortText(txt, maxLen = 58) {
    const s = String(txt || "").replace(/\s+/g, " ").trim();
    return s.length > maxLen ? s.slice(0, maxLen) + "…" : s;
  }

  function _flashCopyBtnState(btn) {
    if (!btn || !(btn instanceof HTMLElement)) return;
    if (!btn.dataset.origLabel) {
      btn.dataset.origLabel = btn.textContent || "复制";
    }
    if (btn._copyResetTimer) {
      clearTimeout(btn._copyResetTimer);
    }
    btn.textContent = "✅ 已复制";
    btn.style.background = "rgba(22, 163, 74, 0.14)";
    btn.style.color = "#15803d";
    btn.style.borderColor = "rgba(22, 163, 74, 0.45)";
    btn._copyResetTimer = setTimeout(() => {
      btn.textContent = btn.dataset.origLabel || "复制";
      btn.style.background = "";
      btn.style.color = "";
      btn.style.borderColor = "";
      btn._copyResetTimer = null;
    }, 2200);
  }

  function copyText(text, triggerBtn = null) {
    const _fallbackCopy = () => {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      document.execCommand("copy");
      ta.remove();
      _flashCopyBtnState(triggerBtn);
      toast("已复制到剪贴板");
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(() => {
        _flashCopyBtnState(triggerBtn);
        toast("已复制到剪贴板");
      }).catch(_fallbackCopy);
    } else {
      _fallbackCopy();
    }
  }

  // ---- Theme Controller (Locked 16 · Dub Hardware Light Mode) ----
  function applyTheme() {
    const next = "light";
    document.documentElement.setAttribute("data-theme", next);
    const meta = document.getElementById("meta-theme-color");
    if (meta) meta.setAttribute("content", "#E2E6EE");
    try { localStorage.setItem("adbrain_theme", next); } catch (_) {}
  }

  // ---- Unified Floating Glassmorphic Chart Tooltip & Interactive SVG Helpers ----
  function hideChartTooltip() {
    const tip = document.getElementById("chart-tooltip");
    if (!tip) return;
    tip.classList.remove("is-visible");
    tip.classList.add("is-hidden");
    tip.setAttribute("aria-hidden", "true");
  }

  function showChartTooltip(html, clientX, clientY) {
    const tip = document.getElementById("chart-tooltip");
    if (!tip || !html) return;
    tip.innerHTML = html;
    tip.classList.remove("is-hidden");
    tip.setAttribute("aria-hidden", "false");
    const pad = 14;
    const vw = window.innerWidth || 1280;
    const vh = window.innerHeight || 800;
    const rect = tip.getBoundingClientRect();
    let x = clientX + 14;
    let y = clientY - rect.height - 12;
    if (x + rect.width + pad > vw) x = Math.max(pad, clientX - rect.width - 14);
    if (y < pad) y = Math.min(vh - rect.height - pad, clientY + 16);
    tip.style.transform = `translate3d(${Math.round(x)}px, ${Math.round(y)}px, 0)`;
    tip.classList.add("is-visible");
  }

  function niceTicks(maxVal, targetCount = 4) {
    const safeMax = Math.max(1, Number(maxVal) || 1);
    const rough = safeMax / Math.max(1, targetCount);
    const mag = Math.pow(10, Math.floor(Math.log10(rough)));
    const norm = rough / mag;
    let step = mag;
    if (norm > 5) step = 10 * mag;
    else if (norm > 2.5) step = 5 * mag;
    else if (norm > 2) step = 2.5 * mag;
    else if (norm > 1) step = 2 * mag;
    const niceMax = Math.ceil(safeMax / step) * step;
    const ticks = [];
    for (let v = 0; v <= niceMax + step * 0.001; v += step) {
      ticks.push(Number(v.toFixed(4)));
    }
    return { max: niceMax, ticks };
  }

  function fmtCompactUsd(v) {
    const n = Number(v || 0);
    if (Math.abs(n) >= 1000000) return `$${(n / 1000000).toFixed(1)}M`;
    if (Math.abs(n) >= 1000) {
      const k = n / 1000;
      return `$${k >= 10 ? Math.round(k) : Number(k.toFixed(1))}k`;
    }
    return `$${Math.round(n)}`;
  }

  function fmtUsd(v) {
    const n = Number(v || 0);
    return n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function buildSparklineSvg(values, colorCss, gradId) {
    const arr = (values || []).map(v => Number(v || 0));
    if (arr.length < 2) return "";
    const w = 82, h = 28, pad = 3;
    const minV = Math.min(...arr);
    const maxV = Math.max(...arr);
    const span = maxV - minV;
    const step = (w - pad * 2) / Math.max(1, arr.length - 1);
    const pts = arr.map((v, i) => {
      const x = pad + i * step;
      const y = span > 0 ? (h - pad) - ((v - minV) / span) * (h - pad * 2) : h * 0.55;
      return [x, y];
    });
    const linePts = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
    const areaPts = `${pad},${h - 1} ${linePts} ${(w - pad).toFixed(1)},${h - 1}`;
    const last = pts[pts.length - 1];
    return `
      <svg class="kpi-tile-spark" viewBox="0 0 ${w} ${h}" aria-hidden="true">
        <defs>
          <linearGradient id="${esc(gradId)}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${colorCss}" stop-opacity="0.24"/>
            <stop offset="100%" stop-color="${colorCss}" stop-opacity="0"/>
          </linearGradient>
        </defs>
        <polygon points="${areaPts}" fill="url(#${esc(gradId)})"/>
        <polyline points="${linePts}" fill="none" stroke="${colorCss}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
        <circle cx="${last[0].toFixed(1)}" cy="${last[1].toFixed(1)}" r="2.2" fill="${colorCss}"/>
      </svg>
    `;
  }

  function buildTickBarHtml(pct, tone = "brand", markerPct = null) {
    const clamped = Math.max(0, Math.min(100, Number(pct || 0)));
    const cls = tone === "ok" ? "is-ok" : (tone === "err" ? "is-err" : (tone === "warn" ? "is-warn" : ""));
    const markerHtml = (markerPct != null && markerPct >= 0 && markerPct <= 100)
      ? `<span class="tick-bar-marker" style="left:${Number(markerPct).toFixed(1)}%;" aria-hidden="true"></span>`
      : "";
    return `
      <div class="tick-bar-wrap" aria-hidden="true">
        <div class="tick-bar-track">
          <div class="tick-bar-fill ${cls}" style="width:${clamped.toFixed(1)}%;"></div>
          ${markerHtml}
        </div>
      </div>
    `;
  }

  function bindInteractiveChartLayer(root) {
    if (!root) return;
    root.querySelectorAll("[data-chart-tip]").forEach(el => {
      const getTipHtml = () => el.getAttribute("data-chart-tip") || "";
      const chId = el.getAttribute("data-crosshair-id") || "";
      const chX = el.getAttribute("data-crosshair-x") || "";
      el.addEventListener("mouseenter", e => {
        showChartTooltip(getTipHtml(), e.clientX, e.clientY);
        if (chId && chX) {
          const line = root.querySelector(`#${CSS.escape(chId)}`);
          if (line) {
            line.setAttribute("x1", chX);
            line.setAttribute("x2", chX);
            line.classList.add("is-visible");
          }
        }
      });
      el.addEventListener("mousemove", e => {
        showChartTooltip(getTipHtml(), e.clientX, e.clientY);
      });
      el.addEventListener("mouseleave", () => {
        hideChartTooltip();
        if (chId) {
          const line = root.querySelector(`#${CSS.escape(chId)}`);
          if (line) line.classList.remove("is-visible");
        }
      });
      el.addEventListener("focus", () => {
        const r = el.getBoundingClientRect();
        showChartTooltip(getTipHtml(), r.left + r.width / 2, r.top);
      });
      el.addEventListener("blur", () => {
        hideChartTooltip();
      });
    });

    root.querySelectorAll("[data-legend-target]").forEach(btn => {
      const targetId = btn.getAttribute("data-legend-target") || "";
      const series = btn.getAttribute("data-legend-series") || "";
      const svg = targetId ? root.querySelector(`#${CSS.escape(targetId)}`) : null;
      if (!svg || !series) return;
      btn.addEventListener("mouseenter", () => {
        svg.setAttribute("data-focus-series", series);
        btn.classList.add("is-hover");
      });
      btn.addEventListener("mouseleave", () => {
        svg.removeAttribute("data-focus-series");
        btn.classList.remove("is-hover");
      });
    });
  }

  function renderSkeletonDashboardHtml(tabKey) {
    if (tabKey === "overview" || tabKey === "my_cockpit") {
      const kpiCount = tabKey === "my_cockpit" ? 5 : 4;
      return `
        <div class="skel-shell" aria-busy="true" aria-label="正在加载数据看板">
          <div class="skel-kpi-grid" style="grid-template-columns:repeat(${kpiCount}, minmax(0, 1fr));">
            ${Array.from({ length: kpiCount }, () => `<div class="skel-card"></div>`).join("")}
          </div>
          <div class="skel-chart-grid">
            <div class="skel-chart"></div>
            <div class="skel-chart"></div>
          </div>
        </div>
      `;
    }
    return `<div class="stage-box"><div class="small muted">正在加载页面数据…</div></div>`;
  }

  // ---- Global Smooth Drawers & Modal (GPU Transform + Opacity, Escape-closable) ----
  function openDrawerEl(drawerId) {
    const el = document.getElementById(drawerId);
    if (!el) return;
    hideChartTooltip();
    clearTimeout(el._closeT);
    el.classList.remove("is-hidden");
    requestAnimationFrame(() => {
      requestAnimationFrame(() => el.classList.add("is-open"));
    });
  }

  function closeDrawerEl(drawerId) {
    const el = document.getElementById(drawerId);
    if (!el || el.classList.contains("is-hidden")) return;
    el.classList.remove("is-open");
    clearTimeout(el._closeT);
    el._closeT = setTimeout(() => {
      if (!el.classList.contains("is-open")) el.classList.add("is-hidden");
    }, 230);
  }

  function openEvidenceDrawer(trace) {
    if (!trace) return;
    const body = document.getElementById("evidence-drawer-body");
    const formulas = (trace.formula_breakdown || []).map(f => `
      <tr>
        <td>${esc(f.label)}</td>
        <td class="mono num-col">${esc(f.raw_value)}</td>
        <td class="mono num-col">${f.contribution !== undefined ? esc(f.contribution) : "-"}</td>
      </tr>
    `).join("");

    const ads = (trace.cited_ads || []).map(a => `
      <tr>
        <td>
          <div><strong>${esc(a.ad_name || a.campaign_name)}</strong> ${a.is_legacy_plus8 ? '<span class="pill-warn">存量+8时区户</span>' : ""}</div>
          <div class="small muted mono" translate="no">${esc(a.ad_id || "-")} · 批次 ${esc(a.batch_id || "-")} · ${esc(a.settlement_date_pt || a.date_range || "")}</div>
        </td>
        <td class="mono num-col">$${Number(a.spend_usd || 0).toFixed(2)}</td>
        <td class="mono num-col">${a.link_clicks || 0} / ${a.click_to_visit_pct || 0}%</td>
      </tr>
    `).join("");

    const isAdmin = STATE.user && STATE.user.role === "ADMIN";
    const orders = (trace.cited_orders || []).map(o => `
      <tr>
        <td>
          <div class="mono" translate="no"><strong>${esc(o.order_id)}</strong> (${esc(o.country_code)})</div>
          <div class="small muted">${esc(o.skus_summary || "")} · 账期 ${esc(o.settlement_date_pt || "")}</div>
        </td>
        <td><span class="${o.payment_status === "PAID" ? "pill-ok" : "pill-warn"}">${o.payment_status === "PAID" ? "已付款" : "发起结账未付"}</span></td>
        <td class="mono num-col">$${Number(o.gross_paid_usd || 0).toFixed(2)}${isAdmin && o.acct_net_profit_usd !== undefined ? `<div class="small muted">毛利 $${Number(o.acct_net_profit_usd).toFixed(1)} (${esc(o.cogs_basis_key_used || "")})</div>` : ""}</td>
      </tr>
    `).join("");

    const waInquiries = (trace.cited_wa_inquiries || []).map(w => `
      <tr>
        <td>
          <div><strong>${esc(w.customer_tag || w.wa_lead_id)}</strong> · 有效批发询盘 <strong>${w.qualified_leads_cnt || 1}</strong> 人</div>
          <div class="small muted">${esc(w.note_text || "高意向批发询盘")} · 账期 ${esc(w.settlement_date_pt || "")}</div>
        </td>
        <td><span class="${w.converted_status === "PAID" ? "pill-ok" : "pill-tag"}">${w.converted_status === "PAID" ? "已私域成单" : "有效高意向询盘"}</span></td>
      </tr>
    `).join("");

    const benchmarks = (trace.cited_benchmarks || []).map(b => `
      <div class="row-between small">
        <span class="muted">${esc(b.label)}</span>
        <span class="mono"><strong>${esc(b.value)}</strong></span>
      </div>
    `).join("");

    const vis = trace.cited_visitors || {};
    body.innerHTML = `
      <div class="proposal-box">
        <div class="sub-title">一句话判断依据</div>
        <div>${esc(trace.summary_reason_cn || "基于系统实时核算数据得出")}</div>
      </div>

      ${formulas ? `
      <div class="recessed-box">
        <div class="sub-title">指标公式与权重拆解</div>
        <div class="table-wrap"><table class="data-table"><thead><tr><th>子项</th><th class="num-col">实测值</th><th class="num-col">贡献</th></tr></thead><tbody>${formulas}</tbody></table></div>
      </div>` : ""}

      ${vis.total_n > 0 ? `
      <div class="recessed-box">
        <div class="sub-title">进站访客 14 维质量统计</div>
        <div class="small">${esc(vis.note_cn || `共 ${vis.total_n} 次进站 · 高端旗舰机 ${vis.flagship_device_pct}% · 住宅网络 ${vis.residential_network_pct}% · 深浏览 ${vis.deep_browse_pct}%`)}</div>
      </div>` : ""}

      ${ads ? `
      <div>
        <div class="sub-title" style="margin-bottom:6px;">关联广告结算记录（${trace.cited_ads.length} 条）</div>
        <div class="table-wrap"><table class="data-table"><thead><tr><th>广告与账期</th><th class="num-col">花费</th><th class="num-col">点击/进站率</th></tr></thead><tbody>${ads}</tbody></table></div>
      </div>` : ""}

      ${orders ? `
      <div>
        <div class="sub-title" style="margin-bottom:6px;">关联订单记录（${trace.cited_orders.length} 笔${isAdmin ? " · 主管完整毛利视图" : " · 投手脱敏视图，已隐藏进价"}）</div>
        <div class="table-wrap"><table class="data-table"><thead><tr><th>订单与商品</th><th>状态</th><th class="num-col">实付金额</th></tr></thead><tbody>${orders}</tbody></table></div>
      </div>` : ""}

      ${waInquiries ? `
      <div>
        <div class="sub-title" style="margin-bottom:6px;">关联 WhatsApp 批发询盘台账（${trace.cited_wa_inquiries.length} 条记录）</div>
        <div class="table-wrap"><table class="data-table"><thead><tr><th>询盘客户与备注</th><th>状态</th></tr></thead><tbody>${waInquiries}</tbody></table></div>
      </div>` : ""}

      ${benchmarks ? `<div class="recessed-box"><div class="sub-title">对照标准与基准</div>${benchmarks}</div>` : ""}
    `;
    openDrawerEl("evidence-drawer");
  }

  async function openOnboardingDrawer() {
    const body = document.getElementById("onboarding-drawer-body");
    body.innerHTML = `<div class="muted">正在加载新手操作手册…</div>`;
    openDrawerEl("onboarding-drawer");
    try {
      const data = await api("/api/onboarding/guide");
      const isBuyer = STATE.user && STATE.user.role === "BUYER";
      const stepsHtml = (data.steps || []).map((s, idx) => `
        <details class="recessed-box" ${idx === 0 ? "open" : ""}>
          <summary style="cursor:pointer; font-weight:600; font-size:13px;">第 ${s.step} 步：${esc(s.title)}</summary>
          <div class="small" style="margin-top:8px; line-height:1.6;">${esc(s.summary)}</div>
          ${isBuyer ? `<div style="margin-top:8px;"><button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-jump-tab="${esc(s.target_tab)}">${esc(s.jump_label)}</button></div>` : ""}
        </details>
      `).join("");

      body.innerHTML = `
        ${stepsHtml}
        <details class="stage-box">
          <summary style="cursor:pointer; font-weight:600;">展开阅读完整文字版操作手册</summary>
          <div class="small" style="margin-top:10px; line-height:1.65;">${renderSimpleMd(data.markdown || "")}</div>
        </details>
        ${isBuyer ? `
        <div class="proposal-box">
          <div class="row-between">
            <span class="small">已熟悉基础流程？勾选后首页不再置顶新手提示横幅（顶栏指南按钮随时可点开）。</span>
            <button type="button" id="btn-mark-onboarding-done" class="lumi-btn lumi-btn--accent lumi-btn--small">我已熟悉基础操作</button>
          </div>
        </div>` : ""}
      `;
      body.querySelectorAll("[data-jump-tab]").forEach(btn => {
        btn.addEventListener("click", () => {
          closeDrawerEl("onboarding-drawer");
          switchTab(btn.getAttribute("data-jump-tab"));
        });
      });
      const doneBtn = document.getElementById("btn-mark-onboarding-done");
      if (doneBtn) {
        doneBtn.addEventListener("click", async () => {
          await api("/api/me/onboarding-complete", { method: "POST" });
          STATE.user.onboarding_done = true;
          STATE.user.show_onboarding_banner = false;
          closeDrawerEl("onboarding-drawer");
          toast("已关闭首页置顶提示，随时可点击顶栏【操作指南】复查");
          renderActiveTab();
        });
      }
    } catch (err) {
      body.innerHTML = `<div class="banner-err">${esc(err.message)}</div>`;
    }
  }

  function openModal(title, htmlContent) {
    hideChartTooltip();
    document.getElementById("modal-title").textContent = title;
    document.getElementById("modal-body").innerHTML = htmlContent;
    const modal = document.getElementById("global-modal");
    if (!modal) return;
    clearTimeout(modal._closeT);
    modal.classList.remove("is-hidden");
    requestAnimationFrame(() => {
      requestAnimationFrame(() => modal.classList.add("is-open"));
    });
  }

  function closeModal() {
    const modal = document.getElementById("global-modal");
    if (!modal || modal.classList.contains("is-hidden")) return;
    modal.classList.remove("is-open");
    clearTimeout(modal._closeT);
    modal._closeT = setTimeout(() => {
      if (!modal.classList.contains("is-open")) modal.classList.add("is-hidden");
    }, 190);
  }

  // ---- Multi-Language Meta Ads Manager CSV Export Fields Guide (ZH / EN / VI) ----
  const META_CSV_GUIDE_LANGS = [
    {
      code: "zh",
      label: "🇨🇳 简体中文",
      menuPath: "Meta 广告管理工具 → 切到「广告」层 → 右上角「列」→「自定义列」→ 搜索勾选下方词条 → 左下角「保存为预设」→ 导出「表格数据 (.csv 原始数据)」",
      presetTip: "导出后请直接上传原始 CSV，切勿用 Excel 打开覆盖保存（会导致 18 位广告编号变成科学计数法）。",
      copyAllBtn: "📋 一键复制中文全部搜索词",
      autoTag: "默认自带",
      colMeaning: "字段用途与注意事项",
      colSearch: "Meta 后台「自定义列」搜索关键词（点击复制）",
      colLevel: "级别",
      filterPh: "快速筛选字段或关键词…",
    },
    {
      code: "en",
      label: "🇺🇸 English",
      menuPath: "Meta Ads Manager → Ads tab → Columns → Customize columns → Search & check fields below → Save as preset → Export table data (.csv raw data)",
      presetTip: "Upload the raw CSV exported from Meta directly; never re-save in Excel (prevents 18-digit Ad IDs turning into scientific notation).",
      copyAllBtn: "📋 Copy all English keywords",
      autoTag: "Auto-exported",
      colMeaning: "字段说明 (CN)",
      colSearch: "Search Keywords in Meta Customize Columns (Click to copy)",
      colLevel: "Level",
      filterPh: "Filter fields or English keywords…",
    },
    {
      code: "vi",
      label: "🇻🇳 Tiếng Việt (越南语)",
      menuPath: "Trình quản lý quảng cáo Meta → tab「Quảng cáo」→「Cột」→「Tùy chỉnh cột」→ Tìm & tích chọn từ khóa bên dưới →「Lưu làm mẫu cài đặt sẵn」→ Xuất dữ liệu thô (.csv)",
      presetTip: "Tải trực tiếp file CSV gốc từ Meta (không mở lưu đè bằng Excel để tránh hỏng ID 18 chữ số). Lưu ý chọn「Lượt mua」/「Lượt mua trên trang web」, KHÔNG chỉ chọn「Lượt mua hàng trong ứng dụng」.",
      copyAllBtn: "📋 复制全部越南语搜索词",
      autoTag: "Mặc định có sẵn",
      colMeaning: "字段说明 (CN)",
      colSearch: "Từ khóa tìm kiếm trong「Tùy chỉnh cột」(Bấm để sao chép)",
      colLevel: "级别",
      filterPh: "Tìm nhanh trường hoặc từ khóa Tiếng Việt…",
    },
  ];

  const META_CSV_GUIDE_GROUPS = [
    {
      key: "required",
      title_cn: "① 必填核心字段（缺少任一项上传会被拦截）",
      badge_cls: "pill-err",
      badge_txt: "必填",
      items: [
        {
          meaning: "报告开始/结束日期",
          note: "导出 CSV 时 Meta 默认自动带出，无需手动搜索",
          autoIncluded: true,
          zh: ["报告开始日期", "报告结束日期"],
          en: ["Reporting starts", "Reporting ends"],
          vi: ["Lượt bắt đầu báo cáo", "Lượt kết thúc báo cáo"],
        },
        {
          meaning: "广告名称（务必在「广告」层导出）",
          note: "用于匹配单图素材 C 编号与独立站归因，默认自动带出",
          autoIncluded: true,
          zh: ["广告名称"],
          en: ["Ad name"],
          vi: ["Tên quảng cáo"],
        },
        {
          meaning: "广告编号 (Ad ID)",
          note: "必填：防同名广告/副本冲突，保证同日覆盖去重与精确归因（越南语后台请搜 Mã quảng cáo）",
          zh: ["广告编号"],
          en: ["Ad ID"],
          vi: ["Mã quảng cáo"],
        },
        {
          meaning: "已花费金额",
          note: "核算单图真实花费、CPA 与 ROI 的必备字段",
          zh: ["已花费金额"],
          en: ["Amount spent"],
          vi: ["Số tiền đã chi tiêu"],
        },
        {
          meaning: "展示次数",
          note: "计算 CPM、真实点击率 CTR 与视频前 3 秒完播率",
          zh: ["展示次数"],
          en: ["Impressions"],
          vi: ["Lượt hiển thị"],
        },
        {
          meaning: "出站点击量 / 链接点击量",
          note: "优先勾选「出站点击量」（剔除站内点赞水分），建议两个都勾",
          zh: ["出站点击量", "链接点击量"],
          en: ["Outbound clicks", "Link clicks"],
          vi: ["Lượt click ra ngoài", "Lượt click vào liên kết"],
        },
        {
          meaning: "落地页浏览量 (LPV)",
          note: "用于计算点击进站率（排查落地页加载慢 / 斗篷拦截）",
          zh: ["落地页浏览量"],
          en: ["Landing page views"],
          vi: ["Lượt xem trang đích"],
        },
        {
          meaning: "网站购物次数",
          note: "⚠️ 请勾「购物 / 网站购物」，切勿只勾「应用内购物 (In-App)」",
          zh: ["购物", "网站购物"],
          en: ["Purchases", "Website purchases"],
          vi: ["Lượt mua", "Lượt mua trên trang web"],
        },
      ],
    },
    {
      key: "recommended",
      title_cn: "② 强推荐归因与漏斗诊断字段（强烈建议配进预设）",
      badge_cls: "pill-warn",
      badge_txt: "强推",
      items: [
        {
          meaning: "广告组名称 & 广告组编号",
          note: "区分测图组/扩量组与单组结构诊断",
          zh: ["广告组名称", "广告组编号"],
          en: ["Ad set name", "Ad set ID"],
          vi: ["Tên nhóm quảng cáo", "ID nhóm quảng cáo"],
        },
        {
          meaning: "广告系列名称 & 广告系列编号",
          note: "识别 CBO/ABO 系列层级与历史数据汇总",
          zh: ["广告系列名称", "广告系列编号"],
          en: ["Campaign name", "Campaign ID"],
          vi: ["Tên chiến dịch", "ID chiến dịch"],
        },
        {
          meaning: "广告投放状态",
          note: "区分在投/已关停广告，避免系统给已关广告出止损建议",
          zh: ["投放状态", "广告投放状态"],
          en: ["Delivery", "Ad delivery"],
          vi: ["Phân phối quảng cáo"],
        },
        {
          meaning: "加入购物车 (ATC)",
          note: "定位落地页商品卖点与价格接受度",
          zh: ["加入购物车"],
          en: ["Adds to cart"],
          vi: ["Lượt thêm vào giỏ hàng"],
        },
        {
          meaning: "发起结账 (IC)",
          note: "四步转化漏斗关键节点，识别加购到结账流失",
          zh: ["发起结账"],
          en: ["Checkouts initiated"],
          vi: ["Lượt bắt đầu thanh toán"],
        },
        {
          meaning: "添加支付信息（填卡数）",
          note: "配合实付单量定位收银台/Stripe/PayPal 拒付问题",
          zh: ["添加支付信息"],
          en: ["Adds of payment info"],
          vi: ["Lượt thêm thông tin thanh toán"],
        },
        {
          meaning: "网站购物转化价值",
          note: "与独立站实付金额核对 Meta ROAS 与 CAPI 回传偏差",
          zh: ["购物转化价值"],
          en: ["Purchases conversion value"],
          vi: ["Giá trị chuyển đổi của lượt mua trên web"],
        },
      ],
    },
    {
      key: "optional",
      title_cn: "③ 进阶预算、流量质量与视频诊断字段（可选，有则更精准）",
      badge_cls: "pill-tag",
      badge_txt: "可选",
      items: [
        {
          meaning: "覆盖人数 & 频次",
          note: "监控受众触达与素材疲劳度（频次过高预警）",
          zh: ["覆盖人数", "频次"],
          en: ["Reach", "Frequency"],
          vi: ["Người tiếp cận", "Tần suất"],
        },
        {
          meaning: "唯一出站点击量",
          note: "去重后的独立出站人数，比总点击更贴近真实访客",
          zh: ["唯一出站点击量"],
          en: ["Unique outbound clicks"],
          vi: ["Lượt click ra ngoài duy nhất"],
        },
        {
          meaning: "CPM / CTR（链接点击率） / CPC",
          note: "不勾也可由系统按花费/展示/点击自动反算",
          zh: ["CPM", "链接点击率", "单次链接点击费用"],
          en: ["CPM (cost per 1,000 impressions)", "CTR (link click-through rate)", "CPC (cost per link click)"],
          vi: ["CPM (Chi phí trên mỗi 1.000 lượt hiển thị)", "CTR (tỷ lệ click vào liên kết)", "CPC (chi phí trên mỗi lượt click vào liên kết)"],
        },
        {
          meaning: "广告组预算 / 广告系列预算 & 结束日期",
          note: "自动识别 ABO / CBO 预算分配与排期停投状态",
          zh: ["广告组预算", "广告系列预算", "结束日期"],
          en: ["Ad set budget", "Campaign budget", "Ends"],
          vi: ["Ngân sách nhóm quảng cáo", "Ngân sách chiến dịch", "Kết thúc"],
        },
        {
          meaning: "成效 & 成效指标 & 单次成效费用",
          note: "识别私信/WhatsApp 与独立站不同转化目标",
          zh: ["成效", "成效指标", "单次成效费用"],
          en: ["Results", "Result indicator", "Cost per results"],
          vi: ["Kết quả", "Chỉ báo kết quả", "Chi phí trên mỗi kết quả"],
        },
        {
          meaning: "质量排名 & 转化率排名",
          note: "Meta 广告竞价质量与同行转化率分位参考",
          zh: ["质量排名", "转化率排名"],
          en: ["Quality ranking", "Conversion rate ranking"],
          vi: ["Xếp thứ tự chất lượng", "Xếp thứ tự tỷ lệ chuyển đổi"],
        },
        {
          meaning: "3 秒视频播放次数",
          note: "视频素材用于自动计算前 3 秒 Hook 完播率",
          zh: ["3秒视频播放次数"],
          en: ["3-second video plays"],
          vi: ["Lượt phát video trong tối thiểu 3 giây"],
        },
      ],
    },
  ];

  function openMetaCsvFieldsGuideModal(initLang = null) {
    if (initLang && ["zh", "en", "vi"].includes(initLang)) {
      STATE.csvGuideLang = initLang;
    }
    const langCode = ["zh", "en", "vi"].includes(STATE.csvGuideLang) ? STATE.csvGuideLang : "zh";
    let filterText = "";

    const renderBody = () => {
      const curLang = ["zh", "en", "vi"].includes(STATE.csvGuideLang) ? STATE.csvGuideLang : "zh";
      const meta = META_CSV_GUIDE_LANGS.find(l => l.code === curLang) || META_CSV_GUIDE_LANGS[0];
      const needle = filterText.trim().toLowerCase();

      const allSearchableTerms = [];
      META_CSV_GUIDE_GROUPS.forEach(g => {
        g.items.forEach(it => {
          if (it.autoIncluded) return;
          (it[curLang] || []).forEach(t => {
            if (t && !allSearchableTerms.includes(t)) allSearchableTerms.push(t);
          });
        });
      });

      const sectionsHtml = META_CSV_GUIDE_GROUPS.map(g => {
        const matchedItems = g.items.filter(it => {
          if (!needle) return true;
          const hay = [it.meaning, it.note || "", ...(it.zh || []), ...(it.en || []), ...(it.vi || [])].join(" ").toLowerCase();
          return hay.includes(needle);
        });
        if (!matchedItems.length) return "";
        return `
          <div class="csv-guide-group">
            <div class="csv-guide-group-hd">
              <span>${esc(g.title_cn)}</span>
              <span class="${g.badge_cls}">${esc(g.badge_txt)} · ${matchedItems.length} 项</span>
            </div>
            <div class="table-wrap">
              <table class="data-table csv-guide-table">
                <thead>
                  <tr>
                    <th style="width:42%;">${esc(meta.colMeaning)}</th>
                    <th>${esc(meta.colSearch)}</th>
                  </tr>
                </thead>
                <tbody>
                  ${matchedItems.map(it => {
                    const terms = it[curLang] || [];
                    return `
                      <tr>
                        <td>
                          <div style="font-weight:600;">${esc(it.meaning)}${it.autoIncluded ? ` <span class="pill-tag" style="font-size:10.5px; margin-left:4px;">${esc(meta.autoTag)}</span>` : ""}</div>
                          ${it.note ? `<div class="small muted" style="margin-top:2px; line-height:1.45;">${esc(it.note)}</div>` : ""}
                        </td>
                        <td>
                          <div class="csv-guide-kw-wrap">
                            ${terms.map(t => `<button type="button" class="csv-guide-kw-chip" data-csv-kw="${esc(t)}" title="点击复制到剪贴板">${esc(t)} <span class="csv-guide-kw-ico">📋</span></button>`).join("")}
                          </div>
                        </td>
                      </tr>
                    `;
                  }).join("")}
                </tbody>
              </table>
            </div>
          </div>
        `;
      }).filter(Boolean).join("");

      return `
        <div class="csv-guide-shell">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div class="lumi-segmented-group" style="margin:0;">
              ${META_CSV_GUIDE_LANGS.map(l => `
                <button type="button" class="lumi-segmented-btn ${curLang === l.code ? "is-active" : ""}" data-csv-guide-lang="${l.code}">${esc(l.label)}</button>
              `).join("")}
            </div>
            <button type="button" id="btn-csv-guide-copy-all" class="lumi-btn lumi-btn--accent lumi-btn--small">${esc(meta.copyAllBtn)}</button>
          </div>

          <div class="recessed-box small" style="line-height:1.6;">
            <div><strong>📍 导出路径：</strong>${esc(meta.menuPath)}</div>
            <div class="muted" style="margin-top:4px;">💡 ${esc(meta.presetTip)}（系统已自动支持中 / 英 / 越南语三种表头直接导入）</div>
          </div>

          <div class="field" style="margin:0;">
            <input type="search" class="input" id="inp-csv-guide-filter" placeholder="${esc(meta.filterPh)}" value="${esc(filterText)}" autocomplete="off">
          </div>

          ${sectionsHtml || `<div class="recessed-box small muted" style="text-align:center; padding:18px;">未找到匹配的字段或关键词，请清空筛选词重试。</div>`}
        </div>
      `;
    };

    const mountEvents = () => {
      const bodyEl = document.getElementById("modal-body");
      if (!bodyEl) return;

      bodyEl.querySelectorAll("[data-csv-guide-lang]").forEach(btn => {
        btn.addEventListener("click", () => {
          STATE.csvGuideLang = btn.dataset.csvGuideLang || "zh";
          bodyEl.innerHTML = renderBody();
          mountEvents();
        });
      });

      const inp = document.getElementById("inp-csv-guide-filter");
      if (inp) {
        inp.addEventListener("input", () => {
          filterText = inp.value || "";
          const pos = inp.selectionStart ?? filterText.length;
          bodyEl.innerHTML = renderBody();
          mountEvents();
          const nextInp = document.getElementById("inp-csv-guide-filter");
          if (nextInp) {
            nextInp.focus();
            try { nextInp.setSelectionRange(pos, pos); } catch (_) {}
          }
        });
      }

      bodyEl.querySelectorAll("[data-csv-kw]").forEach(btn => {
        btn.addEventListener("click", () => {
          const kw = btn.getAttribute("data-csv-kw") || "";
          if (kw) copyText(kw, btn);
        });
      });

      document.getElementById("btn-csv-guide-copy-all")?.addEventListener("click", e => {
        const curLang = ["zh", "en", "vi"].includes(STATE.csvGuideLang) ? STATE.csvGuideLang : "zh";
        const lines = [];
        META_CSV_GUIDE_GROUPS.forEach(g => {
          const groupTerms = [];
          g.items.forEach(it => {
            if (it.autoIncluded) return;
            (it[curLang] || []).forEach(t => { if (t && !groupTerms.includes(t)) groupTerms.push(t); });
          });
          if (groupTerms.length) {
            lines.push(`# ${g.title_cn}`);
            groupTerms.forEach(t => lines.push(t));
          }
        });
        copyText(lines.join("\n"), e.currentTarget);
      });
    };

    openModal("📋 Facebook 导出报表所需字段（多语言搜索词）", renderBody());
    mountEvents();
  }

  // ---- Top Command Bar Telemetry (Clock + Budget Waterline + Intraday Patrol · Zero Finance for TECH) ----
  const EXTRA_COUNTRY_TZ_MAP = {
    CA: { code: "CA", label_cn: "加拿大(多伦多)", iana: "America/Toronto", supportsDst: true },
    GB: { code: "UK", label_cn: "英国(伦敦)", iana: "Europe/London", supportsDst: true },
    UK: { code: "UK", label_cn: "英国(伦敦)", iana: "Europe/London", supportsDst: true },
    AU: { code: "AU", label_cn: "澳洲(悉尼)", iana: "Australia/Sydney", supportsDst: true },
    MX: { code: "MX", label_cn: "墨西哥", iana: "America/Mexico_City", supportsDst: false },
    DE: { code: "DE", label_cn: "德国(柏林)", iana: "Europe/Berlin", supportsDst: true },
    FR: { code: "FR", label_cn: "法国(巴黎)", iana: "Europe/Paris", supportsDst: true },
  };

  function _formatIanaParts(dateObj, ianaName) {
    try {
      const fmt = new Intl.DateTimeFormat("en-CA", {
        timeZone: ianaName,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hourCycle: "h23",
        timeZoneName: "shortOffset",
      });
      const parts = {};
      fmt.formatToParts(dateObj).forEach(p => { parts[p.type] = p.value; });
      const hh = parts.hour === "24" ? "00" : (parts.hour || "00");
      const mm = parts.minute || "00";
      const ss = parts.second || "00";
      const dateStr = `${parts.year || "2026"}-${parts.month || "01"}-${parts.day || "01"}`;
      const rawOff = String(parts.timeZoneName || "").replace(/^GMT/i, "UTC") || "UTC";
      const normOff = rawOff === "UTC" ? "UTC+0" : rawOff.replace(/([+-])0(\d)/, "$1$2");
      return { date: dateStr, hhmm: `${hh}:${mm}`, time: `${hh}:${mm}:${ss}`, hour: Number(hh), offsetLabel: normOff };
    } catch (_) {
      return null;
    }
  }

  function _buyerActivityPhaseCn(code, hour) {
    if (code === "BJT") return { label: "国内作业时段", cls: "" };
    if (hour >= 0 && hour < 6) return { label: "深夜休息", cls: "is-sleep" };
    if (hour >= 6 && hour < 9) return { label: "清晨刚醒", cls: "" };
    if (hour >= 9 && hour < 17) return { label: "日间活跃", cls: "" };
    if (hour >= 17 && hour < 22) return { label: "晚间黄金转化期", cls: "is-prime" };
    return { label: "夜间放缓", cls: "is-sleep" };
  }

  function _collectExtraActiveMarketZones() {
    const out = [];
    const seen = new Set(["US", "PR"]);
    const sites = Array.isArray(STATE.wb?.sites) ? STATE.wb.sites : [];
    for (const s of sites) {
      if (s.is_active === 0 || s.is_active === false) continue;
      const rawList = Array.isArray(s.target_countries)
        ? s.target_countries
        : String(s.target_countries_csv || s.target_country || "").split(/[,;\s]+/);
      for (const cc of rawList) {
        const up = String(cc || "").trim().toUpperCase();
        if (!up || seen.has(up)) continue;
        if (EXTRA_COUNTRY_TZ_MAP[up]) {
          seen.add(up);
          out.push(EXTRA_COUNTRY_TZ_MAP[up]);
        }
      }
    }
    return out;
  }

  function _buildLiveMarketZones(nowMs, serverZones) {
    const d = new Date(nowMs);
    const srvByCode = {};
    (Array.isArray(serverZones) ? serverZones : []).forEach(z => {
      if (z && z.code) srvByCode[z.code] = z;
    });
    const baseDefs = [
      { code: "BJT", label_cn: "北京", iana: "Asia/Shanghai", stdOff: "UTC+8", supportsDst: false, cls: "" },
      { code: "PT", label_cn: "美西", iana: "America/Los_Angeles", stdOff: "UTC-8", supportsDst: true, cls: "is-primary" },
      { code: "MT", label_cn: "美山", iana: "America/Denver", stdOff: "UTC-7", supportsDst: true, cls: "" },
      { code: "CT", label_cn: "美中", iana: "America/Chicago", stdOff: "UTC-6", supportsDst: true, cls: "" },
      { code: "ET", label_cn: "美东", iana: "America/New_York", stdOff: "UTC-5", supportsDst: true, cls: "" },
      { code: "PR", label_cn: "波多黎各", iana: "America/Puerto_Rico", stdOff: "UTC-4", supportsDst: false, cls: "is-pr" },
    ];
    for (const ex of _collectExtraActiveMarketZones()) {
      baseDefs.push({ ...ex, stdOff: "", cls: "" });
    }
    return baseDefs.map(def => {
      const p = _formatIanaParts(d, def.iana);
      const srv = srvByCode[def.code];
      const offLabel = (p && p.offsetLabel) || srv?.utc_offset_label || def.stdOff || "UTC";
      const isDst = def.supportsDst
        ? (srv && typeof srv.is_dst === "boolean" ? srv.is_dst : (def.stdOff ? offLabel !== def.stdOff : false))
        : false;
      const dstLabel = !def.supportsDst ? "全年恒定" : (isDst ? "夏令时" : "冬令时");
      const hour = p ? p.hour : Number(String(srv?.hhmm || "00").slice(0, 2));
      const phase = _buyerActivityPhaseCn(def.code, hour);
      return {
        code: def.code,
        label_cn: def.label_cn,
        iana: def.iana,
        cls: def.cls,
        date: (p && p.date) || srv?.date || "",
        hhmm: (p && p.hhmm) || srv?.hhmm || "--:--",
        time: (p && p.time) || srv?.time || "--:--:--",
        utc_offset_label: offLabel,
        dst_label_cn: dstLabel,
        buyer_phase_cn: phase.label,
        phase_cls: phase.cls,
      };
    });
  }

  function _renderLocalClockImmediate() {
    const nowMs = Date.now() + Number(STATE.clockServerOffsetMs || 0);
    const pt = new Date(nowMs - 8 * 3600 * 1000);
    const secIntoPtDay = pt.getUTCHours() * 3600 + pt.getUTCMinutes() * 60 + pt.getUTCSeconds();
    const remSec = Math.max(0, 86400 - secIntoPtDay);
    const remH = Math.floor(remSec / 3600);
    const remM = Math.floor((remSec % 3600) / 60);
    _renderClockCapsules({
      utc_epoch_ms: nowMs,
      cutoff_countdown_cn: `距 16:00 日切 ${remH}h ${String(remM).padStart(2, "0")}m`,
      market_zones: STATE.lastServerMarketZones || null,
    });
  }

  function _renderClockCapsules(c) {
    if (!c) return;
    if (c.utc_epoch_ms && Number.isFinite(Number(c.utc_epoch_ms))) {
      // Only update server offset when payload came from server (has canonical_timezone)
      if (c.canonical_timezone) {
        STATE.clockServerOffsetMs = Number(c.utc_epoch_ms) - Date.now();
      }
    }
    if (Array.isArray(c.market_zones) && c.market_zones.length) {
      STATE.lastServerMarketZones = c.market_zones;
    }
    const nowMs = Date.now() + Number(STATE.clockServerOffsetMs || 0);
    const zones = _buildLiveMarketZones(nowMs, STATE.lastServerMarketZones);
    const inlineEl = document.getElementById("clock-zones-inline");
    const cdEl = document.getElementById("clock-countdown");
    const popEl = document.getElementById("clock-tz-pop");

    if (inlineEl) {
      inlineEl.innerHTML = zones.map((z, idx) => {
        const sepHtml = idx === 0 ? "" : (idx === 1 ? `<span class="sep" aria-hidden="true">|</span>` : `<span class="dot-sep" aria-hidden="true">·</span>`);
        return `${sepHtml}<span class="clock-zone-chip ${z.cls || ""}"><span class="tz-lbl">${esc(z.label_cn)}</span><span class="tz-hm">${esc(z.hhmm)}</span></span>`;
      }).join("");
    }
    if (cdEl) {
      const ptFixed = new Date(nowMs - 8 * 3600 * 1000);
      const secIntoPtDay = ptFixed.getUTCHours() * 3600 + ptFixed.getUTCMinutes() * 60 + ptFixed.getUTCSeconds();
      const remSec = Math.max(0, 86400 - secIntoPtDay);
      const remH = Math.floor(remSec / 3600);
      const remM = Math.floor((remSec % 3600) / 60);
      cdEl.textContent = `距 16:00 固定日切 ${remH}h ${String(remM).padStart(2, "0")}m`;
    }
    if (popEl) {
      popEl.innerHTML = `
        <div class="clock-tz-pop-title">🌐 投放区多时区实时对照（自动夏令时）</div>
        <div class="clock-tz-pop-sub">财务结算与日报日切恒定锚定 <strong>美西 UTC-8（每日北京时间 16:00 切日，全年 24h 不漂移）</strong></div>
        <div class="clock-tz-table">
          ${zones.map(z => `
            <div class="clock-tz-row">
              <span class="tz-r-name">${esc(z.label_cn)}</span>
              <span class="tz-r-time">${esc(z.date)} ${esc(z.time)}</span>
              <span class="tz-r-off">${esc(z.utc_offset_label)} · ${esc(z.dst_label_cn)}</span>
              <span class="tz-r-phase ${z.phase_cls || ""}">${esc(z.buyer_phase_cn)}</span>
            </div>
          `).join("")}
        </div>
      `;
    }
  }

  function updateTopbarTelemetry() {
    const intraEl = document.getElementById("topbar-intraday-pill");
    if (!intraEl) return;
    if (!STATE.user || STATE.user.role === "TECH" || !STATE.wb) {
      intraEl.classList.add("is-hidden");
      intraEl.innerHTML = "";
      return;
    }

    // Intraday Patrol Anomaly Indicator (pulsing dot ONLY when P0 stop-loss anomalies exist)
    const ic = STATE.wb.intraday_clinic;
    let alertCount = 0;
    if (ic && Array.isArray(ic.alerts)) {
      alertCount = ic.alerts.filter(a => String(a.severity || a.level || "").toUpperCase().includes("P0") || String(a.action || "").toUpperCase() === "STOP_NOW").length || ic.alerts.length;
    } else if (ic && typeof ic.stop_count === "number") {
      alertCount = ic.stop_count;
    } else if (Array.isArray(STATE.adminCharts?.top3_must_do)) {
      alertCount = STATE.adminCharts.top3_must_do.filter(m => m.action_code === "STOP_NOW").length;
    }
    intraEl.className = `cmd-intraday-pill ${alertCount > 0 ? "is-alert" : ""}`;
    intraEl.innerHTML = `
      <span class="cmd-live-dot" aria-hidden="true"></span>
      <span>${alertCount > 0 ? `盘中止损预警 ${alertCount} 项` : "盘中巡检正常"}</span>
    `;
  }

  // ---- 30s Store Bridge Live Sync Ring (Topbar AB Logo) & Persisted Upload Diagnosis Helpers ----
  function _fmtClockHms(epochMs) {
    if (!epochMs || !Number.isFinite(Number(epochMs))) return "等待首次抓取";
    const d = new Date(Number(epochMs));
    const pad = n => String(n).padStart(2, "0");
    return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  }

  function _fmtShortLocalDateTime(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return String(isoStr).slice(0, 16).replace("T", " ");
    const pad = n => String(n).padStart(2, "0");
    return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  function _applyStoreSyncStatus(ss) {
    if (!ss || typeof ss !== "object") return;
    const prevSeq = Number(STATE.lastStoreSyncSeq || 0);
    const nextSeq = Number(ss.sync_seq || 0);
    const srvNow = Number(ss.server_now_ms || 0);
    const skewMs = srvNow > 0 ? (Date.now() - srvNow) : 0;
    const rawNext = Number(ss.next_sync_epoch_ms || 0);
    const intervalSec = Math.max(5, Number(ss.interval_sec || 30));
    const clientNextMs = rawNext > 0 ? (rawNext + skewMs) : (Date.now() + intervalSec * 1000);
    STATE.storeSyncStatus = {
      ...ss,
      interval_sec: intervalSec,
      client_next_sync_ms: clientNextMs,
      client_last_finished_ms: ss.last_sync_finished_ms ? (Number(ss.last_sync_finished_ms) + skewMs) : null,
    };
    STATE.lastStoreSyncCalibMs = Date.now();
    if (nextSeq > prevSeq) {
      STATE.lastStoreSyncSeq = nextSeq;
      if (prevSeq > 0 && !ss.is_syncing && STATE.user && STATE.user.role !== "TECH") {
        // Silently refresh ledger state when a new 30s background pull finishes without interrupting form inputs
        if (document.hidden) {
          STATE._pendingWorkbenchRefresh = true;
        } else {
          STATE._pendingWorkbenchRefresh = false;
          refreshWorkbenchData().catch(() => {});
        }
      }
    }
    _renderLogoSyncProgress();
  }

  function _renderLogoSyncProgress() {
    if (document.hidden) return;
    const ringEl = document.getElementById("logo-sync-ring");
    const barEl = document.getElementById("logo-sync-progress");
    const popEl = document.getElementById("logo-sync-pop");
    if (!ringEl || !barEl) return;

    const ss = STATE.storeSyncStatus;
    const intervalSec = Math.max(5, Number(ss?.interval_sec || 30));
    const intervalMs = intervalSec * 1000;
    const isSyncing = Boolean(ss?.is_syncing || STATE.storeSyncManualBusy);
    const nowMs = Date.now();

    let remMs = intervalMs;
    if (ss && Number.isFinite(ss.client_next_sync_ms)) {
      remMs = Math.max(0, ss.client_next_sync_ms - nowMs);
    } else {
      remMs = intervalMs - (nowMs % intervalMs);
    }

    const pct = isSyncing ? 100 : Math.max(0, Math.min(100, (1 - remMs / intervalMs) * 100));
    const remSec = isSyncing ? 0 : Math.ceil(remMs / 1000);
    const dashOffset = isSyncing ? 0 : Math.max(0, 100 - pct);

    ringEl.classList.toggle("is-syncing", isSyncing);
    barEl.style.strokeDashoffset = dashOffset.toFixed(2);
    ringEl.setAttribute(
      "aria-label",
      isSyncing
        ? "正在同步独立站最新订单与访客数据…"
        : `独立站自动抓取倒计时：距下次抓取 ${remSec} 秒（每 ${intervalSec} 秒自动抓取，点击可立即同步）`
    );

    if (popEl) {
      const lastTime = _fmtClockHms(ss?.client_last_finished_ms || ss?.last_sync_finished_ms);
      const sitesCnt = Number(ss?.last_synced_sites_count || 0);
      const ordersCnt = Number(ss?.last_orders_ingested || 0);
      const visCnt = Number(ss?.last_visitors_ingested || 0);
      const errTxt = ss?.last_error ? `<div style="color:#FCA5A5; margin-top:4px;">最近告警：${esc(ss.last_error)}</div>` : "";
      popEl.innerHTML = `
        <div class="logo-sync-pop-title">${isSyncing ? "🟢 正在抓取独立站后台数据…" : `🔄 距下次独立站抓取还有 ${remSec} 秒`}</div>
        <div style="color:#CBD5E1;">抓取频率：每 <strong>${intervalSec} 秒</strong> 自动同步在投独立站订单与访客</div>
        <div class="logo-sync-pop-track"><div class="logo-sync-pop-fill" style="width:${pct.toFixed(1)}%;"></div></div>
        <div style="display:flex; justify-content:space-between; color:#94A3B8; font-size:11px;">
          <span>最近抓取：${esc(lastTime)}</span>
          <span>${sitesCnt} 站 · ${ordersCnt} 单 · ${visCnt} 访客</span>
        </div>
        ${errTxt}
        <div style="color:#7DD3FC; font-size:11px; margin-top:5px;">💡 点击左上角 AB 图标可立即手动触发同步</div>
      `;
    }

    // When countdown hits 0, gently recalibrate from /api/clock so the ring tracks the backend cycle closely
    if (!isSyncing && remMs <= 200 && (nowMs - Number(STATE.lastStoreSyncCalibMs || 0)) >= 2500) {
      STATE.lastStoreSyncCalibMs = nowMs;
      refreshClock();
    }
  }

  function hydratePersistedUploadDiagnosis(siteId) {
    const map = STATE.persistedUploadDiagnoses || STATE.wb?.persisted_upload_diagnoses || {};
    const sid = String(siteId || "").trim();
    const entry = sid ? map[sid] : null;
    if (entry && entry.upload_joint_diagnosis) {
      const summary = entry.receipt_summary || {};
      STATE.csvReceipt = {
        ...summary,
        site_id: sid,
        batch_id: entry.batch_id || summary.batch_id || "",
        settlement_dates_pt: entry.settlement_dates_pt || summary.settlement_dates_pt || [],
        upload_joint_diagnosis: entry.upload_joint_diagnosis,
        restored_from_db: true,
        persisted_updated_at: entry.updated_at || "",
      };
      STATE.csvAiVerdict = entry.ai_verdict || null;
      STATE.csvAiLoading = false;
      return STATE.csvReceipt;
    }
    if (STATE.csvReceipt && sid) {
      const curSid = STATE.csvReceipt.upload_joint_diagnosis?.site_id || STATE.csvReceipt.site_id || "";
      if (curSid && curSid !== sid) {
        STATE.csvReceipt = null;
        STATE.csvAiVerdict = null;
        STATE.csvAiLoading = false;
      }
    }
    return STATE.csvReceipt;
  }

  // ---- Dual Clock Refresh ----
  async function refreshClock(force = false) {
    if (!force && document.hidden) return;
    try {
      const c = await api("/api/clock");
      _renderClockCapsules(c);
      if (c.store_sync_status) _applyStoreSyncStatus(c.store_sync_status);
      const hint = document.getElementById("anchor-hint-bar");
      if (hint) hint.textContent = "";
    } catch (_) {}
  }

  // ---- Authentication & Bootstrap ----
  async function loadQuickAccounts() {
    try {
      const res = await api("/api/auth/accounts-hint");
      const wrap = document.getElementById("quick-accounts");
      wrap.innerHTML = (res.accounts || []).map(a => `
        <button type="button" class="lumi-chip" data-q-user="${esc(a.username)}" data-q-role="${esc(a.role)}">
          ${esc(a.display_name)} (${esc(a.username)})
        </button>
      `).join("");
      wrap.querySelectorAll("[data-q-user]").forEach(btn => {
        btn.addEventListener("click", () => {
          document.getElementById("login-username").value = btn.dataset.qUser;
          const r = btn.dataset.qRole;
          document.getElementById("login-password").value = r === "ADMIN" ? "peptides888" : (r === "TECH" ? "tech888" : "buyer123");
        });
      });
    } catch (_) {}
  }

  function syncAdminPreviewSelect() {
    const previewSel = document.getElementById("admin-preview-select");
    const bannerEl = document.getElementById("admin-preview-banner");
    if (!previewSel || !STATE.user) return;
    if (STATE.user.role === "ADMIN") {
      previewSel.classList.remove("is-hidden");
      const activeBuyers = (STATE.wb?.users || []).filter(u => u.role === "BUYER" && u.is_active);
      if (STATE.previewUserId && !activeBuyers.some(b => b.user_id === STATE.previewUserId)) {
        STATE.previewUserId = "";
      }
      previewSel.innerHTML =
        `<option value="">主管全局视角</option>` +
        activeBuyers.map(b =>
          `<option value="${esc(b.user_id)}" ${STATE.previewUserId === b.user_id ? "selected" : ""}>预览投手：${esc(b.display_name)} (${esc(b.buyer_code)})</option>`
        ).join("") +
        `<option value="__MANAGE__">⚙️ 管理成员与站点…</option>`;
      if (bannerEl) {
        const pb = activeBuyers.find(b => b.user_id === STATE.previewUserId);
        if (pb) {
          const siteNames = (STATE.wb?.sites || []).map(s => s.site_display_name || s.site_id).join(" / ");
          bannerEl.classList.remove("is-hidden");
          bannerEl.innerHTML = `
            <div>👁️ 当前正在预览投手 <strong>${esc(pb.display_name)} (${esc(pb.buyer_code)})</strong> 视角${siteNames ? ` · 负责站点：${esc(siteNames)}` : ""}（全部页签已同步按该投手站点过滤）</div>
            <button type="button" id="btn-exit-admin-preview" class="lumi-btn lumi-btn--small">退出预览 · 恢复超管全局</button>
          `;
          document.getElementById("btn-exit-admin-preview")?.addEventListener("click", async () => {
            STATE.previewUserId = "";
            STATE.activeTab = "overview";
            await refreshWorkbenchData();
            renderNavTabs();
            await switchTab("overview");
          });
        } else {
          bannerEl.classList.add("is-hidden");
          bannerEl.innerHTML = "";
        }
      }
    } else {
      previewSel.classList.add("is-hidden");
      if (bannerEl) {
        bannerEl.classList.add("is-hidden");
        bannerEl.innerHTML = "";
      }
    }
  }

  function getActiveAdlibSiteScope() {
    if (STATE.user?.role === "ADMIN") {
      if (STATE.adlibSiteScope) return STATE.adlibSiteScope;
      if (STATE.previewUserId) {
        const previewBuyer = (STATE.wb?.buyers || []).find(b => b.user_id === STATE.previewUserId);
        const pSites = previewBuyer?.allowed_site_ids || (STATE.wb?.sites || []).map(s => s.site_id);
        if (pSites && pSites.length) return String(pSites[0]);
      }
      return "__ADMIN__";
    }
    const allowed = STATE.user?.allowed_site_ids || [];
    if (allowed.length) return String(allowed[0]);
    const sites = STATE.wb?.sites || [];
    return sites.length ? String(sites[0].site_id) : "";
  }

  function getActiveLabSiteScope() {
    const formSiteSel = document.querySelector('#form-creative-lab select[name="site_id"]');
    if (formSiteSel && formSiteSel.value) return String(formSiteSel.value);
    if (STATE.labSiteId) return String(STATE.labSiteId);
    const sites = STATE.wb?.sites || [];
    if (STATE.user?.role === "ADMIN" && !STATE.previewUserId && sites.length) {
      return String(sites[0].site_id);
    }
    return getActiveAdlibSiteScope();
  }

  function formatNextBjt0900Cn(utcIso) {
    try {
      const targetMs = utcIso ? Date.parse(utcIso) : NaN;
      const now = new Date();
      let tgt = Number.isFinite(targetMs) ? new Date(targetMs) : null;
      const toBjtParts = d => {
        const ms = d.getTime() + 8 * 3600 * 1000;
        const b = new Date(ms);
        return {
          y: b.getUTCFullYear(),
          m: b.getUTCMonth() + 1,
          day: b.getUTCDate(),
          hh: b.getUTCHours(),
          mm: b.getUTCMinutes(),
          ymd: `${b.getUTCFullYear()}-${String(b.getUTCMonth() + 1).padStart(2, "0")}-${String(b.getUTCDate()).padStart(2, "0")}`,
          dayKey: Date.UTC(b.getUTCFullYear(), b.getUTCMonth(), b.getUTCDate()),
        };
      };
      const curB = toBjtParts(now);
      if (!tgt) {
        const slotTodayUtc = Date.UTC(curB.y, curB.m - 1, curB.day, 1, 0, 0); // 09:00 BJT = 01:00 UTC
        tgt = new Date(now.getTime() < slotTodayUtc ? slotTodayUtc : slotTodayUtc + 24 * 3600 * 1000);
      }
      const tB = toBjtParts(tgt);
      const mmdd = `${String(tB.m).padStart(2, "0")}-${String(tB.day).padStart(2, "0")} ${String(tB.hh).padStart(2, "0")}:${String(tB.mm).padStart(2, "0")}`;
      const diffDays = Math.round((tB.dayKey - curB.dayKey) / (24 * 3600 * 1000));
      if (diffDays === 0) return `今日 09:00（北京时间 ${mmdd}）`;
      if (diffDays === 1) return `明日 09:00（北京时间 ${mmdd}）`;
      return `北京时间 ${mmdd}`;
    } catch {
      return "下一个北京时间 09:00";
    }
  }

  async function loadAdlibFavorites(opts = {}) {
    const qs = new URLSearchParams();
    const effSid = opts.siteId || getActiveAdlibSiteScope();
    if (effSid) qs.set("site_id", effSid);
    if (opts.folder) qs.set("folder", opts.folder);
    if (opts.q) qs.set("q", opts.q);
    if (opts.mineOnly) qs.set("mine_only", "true");
    if (opts.includeUnstarred) qs.set("include_unstarred", "true");
    qs.set("limit", String(opts.limit || 150));
    const res = await api(`/api/adlib/favorites?${qs.toString()}`).catch(() => ({
      items: [],
      folders: [{ name: "默认收藏", cnt: 0, is_default: true }],
      favorites_count: 0,
      total_vault_count: 0,
      starred_ad_ids: [],
      starred_folder_map: {},
    }));
    if (!opts.dontOverwriteState) {
      STATE.adlibFavorites = res;
    }
    return res;
  }

  async function loadIntelGalleryData() {
    const effSid = getActiveAdlibSiteScope();
    const qs = new URLSearchParams();
    if (effSid) qs.set("site_id", effSid);
    if (STATE.adlibVaultCat) qs.set("visual_category", STATE.adlibVaultCat);
    if (STATE.adlibVaultFunnel) qs.set("funnel_type", STATE.adlibVaultFunnel);
    if (STATE.adlibVaultStarred) qs.set("starred_only", "true");
    if (STATE.adlibVaultQ) qs.set("q", STATE.adlibVaultQ);
    const sidQs = effSid ? `?site_id=${encodeURIComponent(effSid)}` : "";
    const [vaultRes, baseRes, favRes, hotKwRes] = await Promise.all([
      api(`/api/adlib/curated-vault?${qs.toString()}`).catch(() => ({ items: [], categories: [], total_count: 0 })),
      api(`/api/adlib/baselines${sidQs}`).catch(() => ({ baselines: [] })),
      loadAdlibFavorites({
        siteId: effSid,
        folder: STATE.adlibFavFolder,
        q: STATE.adlibFavQ,
        mineOnly: STATE.adlibFavMineOnly,
        includeUnstarred: false,
      }),
      api(`/api/adlib/hot-keywords${sidQs}`).catch(() => null),
    ]);
    STATE.adlibVault = vaultRes;
    STATE.adlibBaselines = baseRes.baselines || [];
    STATE.adlibFavorites = favRes;
    if (hotKwRes && Array.isArray(hotKwRes.keywords) && hotKwRes.keywords.length) {
      STATE.adlibHotKeywords = hotKwRes.keywords;
    }
  }

  function checkAdHashDeepLink() {
    const m = String(window.location.hash || "").match(/^#\/?ad\/(\d{8,22})/);
    if (m && STATE.user && STATE.user.role !== "TECH") {
      STATE.adlibActiveAdId = m[1];
      STATE.adlibSubview = "pen8d";
      return true;
    }
    return false;
  }

  async function bootstrapWorkspace() {
    const me = await api("/api/auth/me");
    STATE.user = me.user;
    document.getElementById("login-view").classList.add("is-hidden");
    document.getElementById("app-shell").classList.remove("is-hidden");

    const roleCn = STATE.user.role === "ADMIN" ? "投放主管" : (STATE.user.role === "TECH" ? "技术运维" : "一线投手");
    document.getElementById("user-role-pill").textContent = `${roleCn} · ${STATE.user.display_name}`;

    const guideBtn = document.getElementById("btn-open-onboarding");
    if (guideBtn) guideBtn.classList.toggle("is-hidden", STATE.user.role === "TECH");
    const syncTruthBtn = document.getElementById("btn-sync-site-truth");
    if (syncTruthBtn) syncTruthBtn.classList.toggle("is-hidden", STATE.user.role === "TECH");

    // 0ms immediate multi-timezone clock + visibility-aware timers (paused in hidden tabs; single 30s poll)
    _renderLocalClockImmediate();
    _renderLogoSyncProgress();
    refreshClock(true);
    clearInterval(STATE.clockTimer);
    clearInterval(STATE.clockTickTimer);
    clearInterval(STATE.storeSyncTimer);
    clearInterval(STATE.storeSyncPollTimer);
    STATE.clockTickTimer = setInterval(() => { if (!document.hidden) _renderLocalClockImmediate(); }, 1000);
    STATE.storeSyncTimer = setInterval(() => { if (!document.hidden) _renderLogoSyncProgress(); }, 250);
    STATE.storeSyncPollTimer = setInterval(() => { if (!document.hidden) refreshClock(); }, 30000);
    STATE.clockTimer = null;
    if (!STATE._visBound) {
      STATE._visBound = true;
      document.addEventListener("visibilitychange", () => {
        if (document.hidden) return;
        _renderLocalClockImmediate();
        _renderLogoSyncProgress();
        _syncFloatingAiPill();
        refreshClock(true);
        if (STATE._pendingWorkbenchRefresh && STATE.user && STATE.user.role !== "TECH") {
          STATE._pendingWorkbenchRefresh = false;
          refreshWorkbenchData().catch(() => {});
        }
      });
    }

    const bootDefaultTab = STATE.user.role === "TECH"
      ? (STATE.activeTab && STATE.activeTab.startsWith("tech_") ? STATE.activeTab : "tech_scrapers")
      : (STATE.user.role === "ADMIN" ? "overview" : "my_cockpit");
    let savedTab = "";
    try {
      savedTab = sessionStorage.getItem(`adbrain_last_tab_${STATE.user.user_id}`) || "";
    } catch (_) {}
    const validTabKeys = new Set(
      (STATE.user.role === "TECH" ? TECH_TABS : (STATE.user.role === "ADMIN" && !STATE.previewUserId ? ADMIN_TABS : BUYER_TABS)).map(t => t.key)
    );
    const restoredTab = (savedTab && validTabKeys.has(savedTab)) ? savedTab : "";
    const bootTargetTab = STATE.user.role === "TECH"
      ? (restoredTab || bootDefaultTab)
      : (STATE.activeTab && !STATE.activeTab.startsWith("tech_") ? STATE.activeTab : (restoredTab || bootDefaultTab));
    STATE.activeTab = bootTargetTab;
    renderNavTabs();
    const bootMain = document.getElementById("app-main");
    if (bootMain) bootMain.innerHTML = renderSkeletonDashboardHtml(bootTargetTab);

    if (STATE.user.role === "TECH") {
      document.getElementById("admin-preview-select")?.classList.add("is-hidden");
      STATE.techOverview = await api("/api/tech/overview");
      renderNavTabs();
      await switchTab(bootTargetTab, { reuseLoaded: true });
    } else {
      await refreshWorkbenchData();
      renderNavTabs();
      syncTaskQueueFromServer();
      if (checkAdHashDeepLink()) {
        await switchTab("adlib");
      } else {
        await switchTab(bootTargetTab);
      }
    }
  }

  function isOperableAdAccount(a) {
    if (!a) return false;
    if (a.account_is_operable === false || a.is_operable === false) return false;
    const st = String(a.account_status || "ACTIVE").toUpperCase();
    return st === "ACTIVE" || st === "PAUSED_OPERABLE";
  }

  function getOperableAdAccountsForSite(sid) {
    const source = STATE.availableAdAccountsLoaded && Array.isArray(STATE.availableAdAccounts)
      ? STATE.availableAdAccounts
      : (STATE.wb?.ad_accounts_all || STATE.wb?.ad_accounts || []);
    return source.filter(a => isOperableAdAccount(a) && (!sid || a.site_id === sid));
  }

  async function refreshWorkbenchData() {
    if (STATE.user?.role === "TECH") {
      STATE.techOverview = await api("/api/tech/overview");
      updateTopbarTelemetry();
      return;
    }
    const wbUrl = (STATE.user?.role === "ADMIN" && STATE.previewUserId)
      ? `/api/workbench?preview_user_id=${encodeURIComponent(STATE.previewUserId)}`
      : "/api/workbench";
    STATE.wb = await api(wbUrl);
    // Keep availableAdAccounts strictly synchronized with operable accounts from latest ledger state
    const freshOperable = (STATE.wb?.ad_accounts_all || STATE.wb?.ad_accounts || []).filter(isOperableAdAccount);
    STATE.availableAdAccounts = freshOperable;
    STATE.availableAdAccountsLoaded = true;
    // Hydrate persisted post-upload Meta x Store joint diagnoses & AI verdicts from SQLite
    STATE.persistedUploadDiagnoses = STATE.wb.persisted_upload_diagnoses || {};
    if (!STATE.csvAiLoading) {
      const targetSid = STATE.csvUploadSiteId
        || STATE.csvReceipt?.upload_joint_diagnosis?.site_id
        || STATE.csvReceipt?.site_id
        || (STATE.wb?.sites?.[0]?.site_id || "");
      if (!STATE.csvReceipt && targetSid && STATE.persistedUploadDiagnoses[targetSid]) {
        hydratePersistedUploadDiagnosis(targetSid);
      } else if (STATE.csvReceipt && targetSid && !STATE.csvAiVerdict && STATE.persistedUploadDiagnoses[targetSid]?.ai_verdict) {
        STATE.csvAiVerdict = STATE.persistedUploadDiagnoses[targetSid].ai_verdict;
      }
    }
    syncAdminPreviewSelect();
    if (STATE.wb.clock) {
      _renderClockCapsules(STATE.wb.clock);
      const hintEl = document.getElementById("anchor-hint-bar");
      if (hintEl) hintEl.textContent = "";
    }
    if (STATE.wb.store_sync_status) {
      _applyStoreSyncStatus(STATE.wb.store_sync_status);
    }
    updateTopbarTelemetry();
  }

  function renderNavTabs() {
    let tabs = BUYER_TABS;
    if (STATE.user.role === "TECH") {
      tabs = TECH_TABS;
    } else if (STATE.user.role === "ADMIN" && !STATE.previewUserId) {
      tabs = ADMIN_TABS;
    }
    const wrap = document.getElementById("nav-tabs");
    let lastGroup = "";
    wrap.innerHTML = tabs.map(t => {
      const grpHtml = (t.group && t.group !== lastGroup)
        ? `<div class="nav-group-label">${esc(t.group)}</div>`
        : "";
      if (t.group) lastGroup = t.group;
      return `${grpHtml}
      <button type="button" class="nav-tab ${STATE.activeTab === t.key ? "is-active" : ""}" data-tab="${t.key}" title="${esc(t.label)}">
        <span class="nav-tab-icon">${esc(t.icon || "•")}</span>
        <span class="nav-tab-label">${esc(t.label)}</span>
      </button>`;
    }).join("");
    wrap.querySelectorAll("[data-tab]").forEach(btn => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });
    _updateTaskQueueNavBadge();
  }

  async function switchTab(tabKey, opts = {}) {
    if (tabKey === "review_hub") {
      tabKey = (STATE.user?.role === "ADMIN" && !STATE.previewUserId) ? "review_rules" : "my_review_growth";
    } else if (tabKey === "creative_perf") {
      tabKey = (STATE.user?.role === "ADMIN" && !STATE.previewUserId) ? "creatives_sku" : "campaigns_creatives";
    }
    hideChartTooltip();
    _detachActiveReviewStream();
    _detachActiveCockpitStream();
    STATE.activeTab = tabKey;
    try {
      if (STATE.user?.user_id) sessionStorage.setItem(`adbrain_last_tab_${STATE.user.user_id}`, tabKey);
    } catch (_) {}
    const reqId = ++STATE._tabReqSeq;
    renderNavTabs();
    const main = document.getElementById("app-main");
    main.classList.toggle("is-review-fullscreen", tabKey === "my_review_growth" || tabKey === "review_rules");
    main.innerHTML = renderSkeletonDashboardHtml(tabKey);
    try {
      if (tabKey.startsWith("tech_")) {
        if (!opts.reuseLoaded || !STATE.techOverview) {
          STATE.techOverview = await api("/api/tech/overview");
        }
        updateTopbarTelemetry();
      } else if (tabKey === "task_queue") {
        await Promise.all([
          syncTaskQueueFromServer(),
          api("/api/creative-lab/history").then(h => { STATE.labHistory = h.history || []; }).catch(() => {}),
        ]);
      } else if (tabKey === "overview") {
        const admRk = STATE.adminRangeKey || `${STATE.adminChartDays || 14}d_pt`;
        STATE.adminCharts = await api(`/api/admin/overview-charts?range_key=${encodeURIComponent(admRk)}&days=${STATE.adminChartDays || 14}`);
        updateTopbarTelemetry();
      } else if (tabKey === "my_cockpit") {
        const qPrev = STATE.previewUserId ? `&preview_user_id=${encodeURIComponent(STATE.previewUserId)}` : "";
        const qCustom = (STATE.cockpitRange === "custom" && STATE.cockpitStartDate)
          ? `&start_date=${encodeURIComponent(STATE.cockpitStartDate)}&end_date=${encodeURIComponent(STATE.cockpitEndDate || STATE.cockpitStartDate)}`
          : "";
        let savedCpSid = "";
        try {
          if (STATE.user?.user_id) savedCpSid = localStorage.getItem(`adbrain_cockpit_chat_sess_${STATE.user.user_id}`) || "";
        } catch (_) {}
        const cpSessToFetch = STATE.cockpitChatSession?.session_id || savedCpSid;
        const [cpRes, cpSessRes] = await Promise.all([
          api(`/api/me/cockpit?range=${encodeURIComponent(STATE.cockpitRange)}${qCustom}${qPrev}`),
          cpSessToFetch ? api(`/api/review/sessions/${encodeURIComponent(cpSessToFetch)}`).catch(() => null) : Promise.resolve(null),
        ]);
        if (STATE._tabReqSeq !== reqId || STATE.activeTab !== tabKey) return;
        let syncedPb = cpRes?.period_board || null;
        if (!syncedPb) {
          const fallbackPeriod = STATE.cockpitRange === "today_pt" ? "daily" : (STATE.cockpitRange === "yesterday_pt" ? "yesterday_pt" : (STATE.cockpitRange === "month_pt" ? "monthly" : (STATE.cockpitRange === "custom" ? "custom" : "weekly")));
          syncedPb = await api(`/api/cockpit/period-board?period=${encodeURIComponent(fallbackPeriod)}${qCustom}${qPrev}`).catch(() => null);
          if (STATE._tabReqSeq !== reqId || STATE.activeTab !== tabKey) return;
        }
        STATE.cockpit = cpRes;
        STATE.cockpitPeriodBoard = syncedPb;
        if (cpSessRes?.session) {
          STATE.cockpitChatSession = cpSessRes.session;
        }
        if (cpRes?.feedback_map && typeof cpRes.feedback_map === "object") {
          STATE.cockpitFeedbackMap = { ...(STATE.cockpitFeedbackMap || {}), ...cpRes.feedback_map };
        }
        updateTopbarTelemetry();
      } else if (tabKey === "adlib") {
        STATE.adlibFavShowAllVault = false;
        await loadIntelGalleryData();
      } else if (tabKey === "today_tasks") {
        const defaultSid = (STATE.linkPrefill && STATE.linkPrefill.site_id) || STATE.wb?.selected_site_id || (STATE.wb?.sites?.[0]?.site_id) || "";
        const [rxRes, vocRes, acctRes, scrmRes] = await Promise.all([
          defaultSid ? api(`/api/me/recommendations?site_id=${encodeURIComponent(defaultSid)}&country_code=${encodeURIComponent(STATE.rxCountry || "US")}&auto_init=false`) : Promise.resolve(null),
          api(`/api/voc/insights?country_code=${encodeURIComponent(STATE.vocCountry || "")}`),
          api("/api/ad-accounts/available").catch(() => null),
          api(`/api/voc/scrm-status${defaultSid ? `?site_id=${encodeURIComponent(defaultSid)}` : ""}`).catch(() => null),
        ]);
        if (STATE._tabReqSeq !== reqId || STATE.activeTab !== tabKey) return;
        if (rxRes) STATE.rxBundle = rxRes;
        if (vocRes) STATE.vocData = vocRes;
        if (acctRes && Array.isArray(acctRes.accounts)) {
          STATE.availableAdAccounts = acctRes.accounts.filter(isOperableAdAccount);
          STATE.availableAdAccountsLoaded = true;
        }
        if (scrmRes) STATE.scrmStatus = scrmRes;
      } else if (tabKey === "issue_link") {
        // Section 2.6 图 8 红框 1: Zero auto-loaded AI prescriptions on issue_link page!
      } else if (tabKey === "campaigns_creatives" || tabKey === "creatives_sku") {
        const ptToday = STATE.wb?.clock?.pt_date || "";
        const settledPt = STATE.wb?.clock?.settled_pt_date || (ptToday ? (() => { const d = new Date(ptToday + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() - 1); return d.toISOString().slice(0, 10); })() : "");
        if (!STATE.hrStartDate && settledPt) {
          const d7 = new Date(settledPt + "T12:00:00Z");
          d7.setUTCDate(d7.getUTCDate() - 6);
          STATE.hrStartDate = d7.toISOString().slice(0, 10);
        }
        if (!STATE.hrEndDate && settledPt) STATE.hrEndDate = settledPt;
        const qsHr = new URLSearchParams();
        if (STATE.hrStartDate) qsHr.set("start_date", STATE.hrStartDate);
        if (STATE.hrEndDate) qsHr.set("end_date", STATE.hrEndDate);
        if (STATE.hrSiteFilter) qsHr.set("site_id", STATE.hrSiteFilter);
        if (STATE.hrCountryFilter) qsHr.set("country_code", STATE.hrCountryFilter);
        if (STATE.user?.role === "ADMIN" && STATE.previewUserId) qsHr.set("preview_user_id", STATE.previewUserId);
        const [boardRes, fbRes] = await Promise.all([
          api(`/api/horse-race/board?${qsHr.toString()}`).catch(() => null),
          api("/api/ai/feedback?target_type=HORSE_RACE_WINDOW_AI").catch(() => null),
        ]);
        if (STATE._tabReqSeq !== reqId || STATE.activeTab !== tabKey) return;
        if (boardRes) STATE.hrBoardData = boardRes;
        if (fbRes?.feedback_map) {
          STATE.cockpitFeedbackMap = { ...(STATE.cockpitFeedbackMap || {}), ...fbRes.feedback_map };
        }
      } else if (tabKey === "creative_lab") {
        const labSid = getActiveLabSiteScope();
        const [h] = await Promise.all([
          api("/api/creative-lab/history"),
          loadAdlibFavorites({ siteId: labSid, includeUnstarred: false, limit: 150 }),
        ]);
        if (STATE._tabReqSeq !== reqId || STATE.activeTab !== tabKey) return;
        STATE.labHistory = h.history || [];
      } else if (tabKey === "review_rules" || tabKey === "my_review_growth") {
        const sessUrl = (STATE.user?.role === "ADMIN" && STATE.previewUserId)
          ? `/api/review/sessions?preview_user_id=${encodeURIComponent(STATE.previewUserId)}`
          : "/api/review/sessions";
        const [s, rec] = await Promise.all([
          api(sessUrl),
          api("/api/review/recommendations"),
        ]);
        if (STATE._tabReqSeq !== reqId || STATE.activeTab !== tabKey) return;
        STATE.reviewSessions = s.sessions || [];
        STATE.reviewRecommendations = rec;
        const sessIds = new Set(STATE.reviewSessions.map(x => x.session_id));
        let savedSid = "";
        try {
          if (STATE.user?.user_id) savedSid = localStorage.getItem(`adbrain_active_review_sess_${STATE.user.user_id}`) || "";
        } catch (_) {}
        const runningSess = STATE.reviewSessions.find(x => x.is_running);
        let pickSid = "";
        if (STATE.activeSession?.session_id && sessIds.has(STATE.activeSession.session_id)) {
          pickSid = STATE.activeSession.session_id;
        } else if (savedSid && sessIds.has(savedSid)) {
          pickSid = savedSid;
        } else if (runningSess) {
          pickSid = runningSess.session_id;
        } else if (!STATE.reviewExplicitNew && STATE.reviewSessions.length > 0) {
          pickSid = STATE.reviewSessions[0].session_id;
        }
        if (pickSid) {
          const detail = await api(`/api/review/sessions/${encodeURIComponent(pickSid)}`).catch(() => null);
          if (STATE._tabReqSeq !== reqId || STATE.activeTab !== tabKey) return;
          STATE.activeSession = detail?.session || null;
          if (STATE.activeSession?.session_id) _saveActiveReviewSessId(STATE.activeSession.session_id);
        } else {
          STATE.activeSession = null;
        }
      }
      if (STATE._tabReqSeq !== reqId || STATE.activeTab !== tabKey) return;
      renderActiveTab();
      if ((tabKey === "review_rules" || tabKey === "my_review_growth") && STATE.activeSession?.is_running) {
        attachLiveReviewStream(STATE.activeSession.session_id, tabKey === "review_rules");
      } else if (tabKey === "my_cockpit" && STATE.cockpitChatSession?.is_running) {
        attachLiveCockpitChatStream(STATE.cockpitChatSession.session_id);
      }
    } catch (err) {
      if (STATE._tabReqSeq !== reqId || STATE.activeTab !== tabKey) return;
      main.innerHTML = `<div class="banner-err">加载失败：${esc(err.message)}</div>`;
    }
  }

  function renderActiveTab() {
    const t = STATE.activeTab;
    if (t === "tech_scrapers") return renderTechScrapers();
    if (t === "tech_ai") return renderTechAiConfig();
    if (t === "tech_health") return renderTechSiteHealth();
    if (t === "overview") return renderAdminOverview();
    if (t === "creatives_sku") return renderAdminCreativesAndSku();
    if (t === "adlib") return renderAdminAdLibrary();
    if (t === "review_rules") return renderReviewAndMemoryHub(true);
    if (t === "config") return renderAdminConfig();
    if (t === "my_cockpit") return renderBuyerCockpit();
    if (t === "today_tasks") return renderBuyerTodayTasks();
    if (t === "creative_lab") return renderCreativeLab();
    if (t === "issue_link") return renderIssueLinkPage();
    if (t === "campaigns_creatives") return renderBuyerCampaignsCreatives();
    if (t === "my_review_growth") return renderReviewAndMemoryHub(false);
    if (t === "task_queue") return renderTaskQueuePage();
    if (STATE.user?.role === "TECH") return renderTechScrapers();
    if (STATE.user?.role === "ADMIN" && !STATE.previewUserId) return renderAdminOverview();
    return renderBuyerCockpit();
  }

  // =========================================================================
  // ADMIN TAB 1: 全盘数据总览（AdTech Command Screen · 5 组交互图表 + 1:1 字段守恒）
  // =========================================================================
  function _renderDoorOpenerMatrixCard(isAdmin = false) {
    const dm = STATE.wb?.door_opener_matrix;
    if (!dm) return "";
    const archs = Array.isArray(dm.by_archetype) ? dm.by_archetype : [];
    const crs = Array.isArray(dm.by_creative) ? dm.by_creative : [];
    return `
      <section class="stage-box" id="door-opener-matrix-box">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div>
            <h2 class="section-title">🚪 合规门面品 → 主力大盒跨 SKU 转化矩阵（仅首单实付）</h2>
            <div class="small muted">${esc(dm.summary_cn || "自动追踪不同过审门面招揽的实收客单与王牌主力大盒连带率")}</div>
          </div>
          <span class="pill-tag">已归因首单 ${Number(dm.attributed_first_orders || 0)} / ${Number(dm.total_first_orders || 0)} 笔</span>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>门面流派</th>
                <th>素材 / 首单</th>
                <th>平均实收客单 (升单倍数)</th>
                <th>主力大盒渗透 / 免邮达标</th>
                ${isAdmin ? "<th>扣费后净毛利 / 现金 POAS</th>" : ""}
                <th>实销王牌 SKU</th>
              </tr>
            </thead>
            <tbody>
              ${archs.map(a => {
                const topSkus = (a.top_sold_skus || []).map(x => `<span class="${x.is_flagship ? "pill-ok" : "pill-muted"} mono">${esc(x.sku)}×${x.qty}</span>`).join(" ") || '<span class="muted">—</span>';
                const poasTxt = a.cash_poas_ratio != null ? `${Number(a.cash_poas_ratio).toFixed(2)}x` : "—";
                return `
                  <tr>
                    <td><strong>${esc(a.archetype_short_cn || a.archetype_label_cn)}</strong><div class="small muted">${esc(a.desc_cn || "")}</div></td>
                    <td class="mono">${Number(a.creatives_cnt || 0)} 套 / <strong>${Number(a.paid_orders_cnt || 0)} 单</strong></td>
                    <td class="mono">${Number(a.paid_orders_cnt || 0) > 0 ? `<strong>$${fmtUsd(a.avg_aov_usd)}</strong> <span class="pill-tag">${Number(a.upsell_multiple || 0).toFixed(1)}x</span>` : '<span class="muted">—</span>'}</td>
                    <td class="mono">${Number(a.paid_orders_cnt || 0) > 0 ? `主力 ${Number(a.flagship_sku_penetration_pct || 0).toFixed(0)}% · 免邮 ${Number(a.free_shipping_hit_rate_pct || 0).toFixed(0)}%` : '<span class="muted">—</span>'}</td>
                    ${isAdmin ? `<td class="mono">${Number(a.paid_orders_cnt || 0) > 0 ? `<strong>$${fmtUsd(a.total_acct_profit_usd)}</strong> · POAS ${poasTxt}` : '<span class="muted">—</span>'}</td>` : ""}
                    <td><div class="chip-row" style="gap:4px;">${topSkus}</div></td>
                  </tr>
                `;
              }).join("")}
            </tbody>
          </table>
        </div>
        ${crs.length ? `
          <div class="recessed-box small" style="padding:8px 10px; gap:6px;">
            <strong>🏆 已归因实付素材明细（门面 → 实销主力款）：</strong>
            <div class="chip-row" style="gap:6px; flex-wrap:wrap;">
              ${crs.slice(0, 8).map(c => {
                const sk = (c.top_sold_skus || []).slice(0, 3).map(x => `${x.sku}×${x.qty}`).join("+") || "-";
                const prof = isAdmin && c.total_acct_profit_usd != null ? ` · 净利$${fmtUsd(c.total_acct_profit_usd)}` : "";
                return `<span class="pill-ok mono" translate="no">${esc(c.global_cr_id)} (${esc(c.archetype_short_cn)}) · ${c.paid_orders_cnt}单 均$${fmtUsd(c.avg_aov_usd)} → ${esc(sk)}${prof}</span>`;
              }).join("")}
            </div>
          </div>
        ` : ""}
      </section>
    `;
  }

  function _renderUnpaidThreeBucketRadarCard(radarObj, isTech = false) {
    if (!radarObj || !Array.isArray(radarObj.sites)) return "";
    const ft = radarObj.fleet_totals || {};
    const sites = radarObj.sites || [];
    const protIds = Array.isArray(radarObj.protected_site_ids) ? radarObj.protected_site_ids : [];
    const showUsd = !isTech && ft.unpaid_usd !== undefined;
    return `
      <section class="stage-box" id="unpaid-three-bucket-radar">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div>
            <h2 class="section-title">🛡️ 收银台三段失血雷达与通道异常保护盾（零客户隐私 · 近 ${Number(radarObj.lookback_days || 7)} 天）</h2>
            <div class="small muted">将未付流失拆为【地址步断层 / 建单未付弃购 / 网关硬拒付】，凡 48h 实付率 &lt;30% 或网关失败率 &ge;40% 自动触发站级通道保护盾（严禁催投手误砍好图）。</div>
          </div>
          <span class="${protIds.length ? "pill-warn" : "pill-ok"}">${protIds.length ? `🛡️ ${protIds.length} 站处于通道保护态 (${esc(protIds.join(", "))})` : "✅ 全站通道运行平稳"}</span>
        </div>
        <div class="grid-3">
          <div class="recessed-box small" style="padding:9px 11px;">
            <div class="muted">桶 1 · 地址步流失（发起结账未填地址）</div>
            <div class="mono" style="font-size:18px; font-weight:700; margin-top:2px;">${Number(ft.bucket1_address_drop_cnt || 0)} 人</div>
            <div class="muted">定位表单脚本 / 运费弹窗劝退卡点</div>
          </div>
          <div class="recessed-box small" style="padding:9px 11px;">
            <div class="muted">桶 2 · 建单未付弃购（停留 created）</div>
            <div class="mono" style="font-size:18px; font-weight:700; margin-top:2px;">${Number(ft.bucket2_created_cnt || 0)} 笔${showUsd ? ` · $${fmtUsd(ft.bucket2_created_usd)}` : ""}</div>
            <div class="muted">定位高客单犹豫 / 凑单免邮与召回邮件</div>
          </div>
          <div class="recessed-box small" style="padding:9px 11px; border-color:${Number(ft.bucket3_gateway_fail_cnt || 0) > 0 ? "rgba(239,68,68,0.45)" : "var(--border-hairline)"};">
            <div class="muted">桶 3 · 网关硬拒付（FAILED / 通道报错）</div>
            <div class="mono" style="font-size:18px; font-weight:700; color:${Number(ft.bucket3_gateway_fail_cnt || 0) > 0 ? "var(--signal-err)" : "inherit"}; margin-top:2px;">${Number(ft.bucket3_gateway_fail_cnt || 0)} 笔${showUsd ? ` · $${fmtUsd(ft.bucket3_gateway_fail_usd)}` : ""}</div>
            <div class="muted">${(ft.error_codes || []).slice(0, 3).map(e => `${esc(e.code)}(${e.cnt})`).join(" · ") || "暂无网关报错码"}</div>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>站点</th>
                <th>通道保护盾 (48h)</th>
                <th>桶 1 · 地址步流失</th>
                <th>桶 2 · 建单未付</th>
                <th>桶 3 · 网关硬拒付 &amp; 错误码</th>
                <th>诊断与动作</th>
              </tr>
            </thead>
            <tbody>
              ${sites.map(s => {
                const b1 = s.bucket1_address_step || {};
                const b2 = s.bucket2_created_abandoned || {};
                const b3 = s.bucket3_gateway_declined || {};
                const errTags = (b3.error_codes || []).slice(0, 3).map(e => `<span class="pill-err mono">${esc(e.code)}×${e.cnt}</span>`).join(" ");
                return `
                  <tr>
                    <td><strong class="mono">${esc(s.site_id)}</strong><div class="small muted">${esc(s.site_display_name || "")}</div></td>
                    <td>${s.shield_active ? `<span class="pill-warn">🛡️ 保护中 (实付${s.paid_rate_48h_pct ?? 0}% / 拒付${s.gateway_fail_rate_48h_pct ?? 0}%)</span>` : `<span class="pill-ok">正常${s.paid_completion_rate_pct != null ? ` (${s.paid_completion_rate_pct}%)` : ""}</span>`}</td>
                    <td class="mono">${Number(b1.drop_cnt || 0)} / ${Number(b1.checkout_cnt || 0)} 人${Number(b1.checkout_cnt || 0) > 0 ? ` (${Number(b1.drop_rate_pct || 0).toFixed(0)}%)` : ""}</td>
                    <td class="mono">${Number(b2.cnt || 0)} 笔${showUsd && b2.usd != null ? ` ($${fmtUsd(b2.usd)})` : ""}</td>
                    <td><div class="mono">${Number(b3.cnt || 0)} 笔${showUsd && b3.usd != null ? ` ($${fmtUsd(b3.usd)})` : ""}</div>${errTags ? `<div class="chip-row" style="gap:4px; margin-top:3px;">${errTags}</div>` : ""}</td>
                    <td class="small">${esc(s.diagnosis_cn || "")}</td>
                  </tr>
                `;
              }).join("")}
            </tbody>
          </table>
        </div>
      </section>
    `;
  }

  function renderAdminOverview() {
    const main = document.getElementById("app-main");
    const c = STATE.adminCharts;
    if (!c) return;
    hideChartTooltip();
    const roi = c.dual_roi_ledger || {};

    const smoothSvgPath = coords => {
      if (!coords.length) return "";
      if (coords.length === 1) return `M ${coords[0][0].toFixed(1)} ${coords[0][1].toFixed(1)}`;
      let d = `M ${coords[0][0].toFixed(1)} ${coords[0][1].toFixed(1)}`;
      for (let i = 0; i < coords.length - 1; i++) {
        const [x0, y0] = coords[i];
        const [x1, y1] = coords[i + 1];
        const cx = ((x0 + x1) / 2).toFixed(1);
        d += ` C ${cx} ${y0.toFixed(1)}, ${cx} ${y1.toFixed(1)}, ${x1.toFixed(1)} ${y1.toFixed(1)}`;
      }
      return d;
    };

    // Chart 1 SVG: Dub/Kargul Capped Pastel Revenue Bars (Lit Peak Badge) + Smooth Spend Curve
    const pts = c.chart1_daily_trend || [];
    const totalRev1 = pts.reduce((a, p) => a + Number(p.revenue_usd || 0), 0);
    const totalSp1 = pts.reduce((a, p) => a + Number(p.spend_usd || 0), 0);
    const avgRev1 = pts.length ? Math.round(totalRev1 / pts.length) : 0;
    const merPct1 = totalRev1 > 0 ? ((totalSp1 / totalRev1) * 100).toFixed(1) : null;
    let peakIdx1 = 0;
    pts.forEach((p, i) => {
      if (Number(p.revenue_usd || 0) > Number(pts[peakIdx1]?.revenue_usd || 0)) peakIdx1 = i;
    });
    const peakPt1 = pts[peakIdx1] || null;
    const hasPeakRev1 = Boolean(peakPt1 && Number(peakPt1.revenue_usd || 0) > 0);

    const rawMax1 = Math.max(100, ...pts.map(p => Math.max(Number(p.spend_usd || 0), Number(p.revenue_usd || 0))));
    const yScale1 = niceTicks(rawMax1, 4);
    const maxVal = yScale1.max;
    const w1 = 650, h1 = 256, padL = 50, padR = 18, padT = 28, padB = 30;
    const plotW1 = w1 - padL - padR;
    const plotH1 = h1 - padT - padB;
    const colStep1 = pts.length ? (plotW1 / pts.length) : plotW1;
    const xMap1 = i => padL + colStep1 * (i + 0.5);
    const yMap1 = v => padT + plotH1 * (1 - Math.max(0, Number(v || 0)) / maxVal);
    const baseY1 = yMap1(0);

    const grid1 = yScale1.ticks.map(tk => {
      const y = yMap1(tk).toFixed(1);
      return `
        <line x1="${padL}" y1="${y}" x2="${w1 - padR}" y2="${y}" stroke="var(--chart-grid)" stroke-dasharray="${tk === 0 ? "" : "3 3"}"/>
        <text x="${padL - 8}" y="${(Number(y) + 3.5).toFixed(1)}" text-anchor="end" font-size="10.5" fill="var(--chart-axis)" class="mono">${esc(fmtCompactUsd(tk))}</text>
      `;
    }).join("");

    const barW1 = Math.max(7, Math.min(26, colStep1 * 0.62));
    const revBars1 = pts.map((p, i) => {
      const revVal = Number(p.revenue_usd || 0);
      if (revVal <= 0) return "";
      const cx = xMap1(i);
      const ry = yMap1(revVal);
      const rh = Math.max(4, baseY1 - ry);
      const isPeak = hasPeakRev1 && i === peakIdx1;
      const fillOp = isPeak ? "0.94" : "0.24";
      const badgeX = Math.max(padL + 38, Math.min(w1 - padR - 38, cx));
      const badgeY = Math.max(20, ry - 7);
      const badge = isPeak
        ? `<g transform="translate(${badgeX.toFixed(1)}, ${badgeY.toFixed(1)})"><rect x="-36" y="-16" width="72" height="16" rx="4" fill="#0F172A"/><text x="0" y="-4.5" text-anchor="middle" font-size="9.5" font-weight="700" fill="#F8FAFC" class="mono">峰值 ${esc(fmtCompactUsd(revVal))}</text></g>`
        : "";
      return `
        <rect x="${(cx - barW1 / 2).toFixed(1)}" y="${ry.toFixed(1)}" width="${barW1.toFixed(1)}" height="${rh.toFixed(1)}" rx="4" fill="var(--signal-ok)" fill-opacity="${fillOp}"/>
        <rect x="${(cx - barW1 / 2).toFixed(1)}" y="${ry.toFixed(1)}" width="${barW1.toFixed(1)}" height="3.5" rx="1.8" fill="var(--signal-ok)"/>
        ${badge}
      `;
    }).join("");

    const spCoords = pts.map((p, i) => [xMap1(i), yMap1(p.spend_usd)]);
    const spSmoothD = smoothSvgPath(spCoords);
    const spDots1 = pts.map((p, i) => {
      const cx = xMap1(i).toFixed(1);
      const sY = yMap1(p.spend_usd).toFixed(1);
      return `<circle cx="${cx}" cy="${sY}" r="2.8" fill="var(--signal-brand)" stroke="var(--bg-panel)" stroke-width="1.5"/>`;
    }).join("");

    const xTickMod = Math.max(1, Math.ceil(pts.length / 7));
    const xTicks1 = pts.map((p, i) => (i === 0 || i === pts.length - 1 || i % xTickMod === 0)
      ? `<text x="${xMap1(i).toFixed(1)}" y="${h1 - 9}" text-anchor="middle" font-size="10.5" fill="var(--chart-axis)" class="mono">${esc(p.label)}</text>`
      : "").join("");

    const hitCols1 = pts.map((p, i) => {
      const cx = xMap1(i);
      const rx = padL + i * colStep1;
      const tipHtml = `
        <div class="chart-tip-head"><span>${esc(p.date_pt)} 美西 PT</span><span>ROI ${Number(p.net_roi || 0).toFixed(2)}x</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k"><span class="chart-legend-swatch" style="background:var(--signal-ok);"></span>实际营收</span><span class="chart-tip-v">$${Number(p.revenue_usd || 0).toLocaleString()}</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k"><span class="chart-legend-swatch" style="background:var(--signal-brand);"></span>广告花费</span><span class="chart-tip-v">$${Number(p.spend_usd || 0).toLocaleString()}</span></div>
      `;
      return `<rect class="chart-hit-col" x="${rx.toFixed(1)}" y="${padT}" width="${Math.max(8, colStep1).toFixed(1)}" height="${plotH1}" data-crosshair-id="adm-ch-1" data-crosshair-x="${cx.toFixed(1)}" data-chart-tip="${esc(tipHtml)}"/>`;
    }).join("");

    // Sparkline values aligned to Chart 1 window
    const revSparkSvg = buildSparklineSvg(pts.map(p => p.revenue_usd), "var(--signal-ok)", "admSparkRev");
    const spendSparkSvg = buildSparklineSvg(pts.map(p => p.spend_usd), "var(--signal-brand)", "admSparkSpend");

    // Chart 2: Clean Dub Hairline Bullet Table (Real Site CPA vs Breakeven Pin, click row to focus site)
    const sitesCpa = [...(c.chart2_site_cpa || [])].sort(
      (a, b) =>
        (Number(b.paid_orders || 0) - Number(a.paid_orders || 0)) ||
        (Number(b.revenue_usd || 0) - Number(a.revenue_usd || 0)) ||
        (Number(b.spend_usd || 0) - Number(a.spend_usd || 0))
    );
    const totalOrders2 = sitesCpa.reduce((acc, s) => acc + Number(s.paid_orders || 0), 0);
    const totalRev2 = sitesCpa.reduce((acc, s) => acc + Number(s.revenue_usd || 0), 0);
    const beVal2 = Number(c.breakeven_us_usd || 117);
    const rawMaxCpa = Math.max(
      beVal2 * 1.4,
      ...sitesCpa.map(s => Math.max(Number(s.actual_cpa_usd || 0), Number(s.paid_orders || 0) === 0 ? Number(s.spend_usd || 0) : 0)),
      165
    );
    const cpaScale = niceTicks(rawMaxCpa, 4);
    const maxCpa = Math.max(1, cpaScale.max);
    const bePct2 = Math.max(6, Math.min(94, (beVal2 / maxCpa) * 100));
    const formatCompactSiteLbl = rawLbl => {
      const s = String(rawLbl || "").trim();
      const mBuyer = s.match(/\(([^()]+)\)\s*$/);
      const buyerTag = mBuyer ? mBuyer[1] : "";
      const base = s.replace(/\s*\([^()]*\)/g, "").replace(/\s*·\s*VialCove/i, "").trim();
      return { base: base || s, buyerTag };
    };
    const chart2RowsHtml = sitesCpa.map((s, idx) => {
      const ord = Number(s.paid_orders || 0);
      const sp = Number(s.spend_usd || 0);
      const rev = Number(s.revenue_usd || 0);
      const cpa = s.actual_cpa_usd != null ? Number(s.actual_cpa_usd) : null;
      const isOver = ord > 0 && cpa != null && !s.beat_breakeven;
      const isOk = ord > 0 && cpa != null && s.beat_breakeven;
      const { base, buyerTag } = formatCompactSiteLbl(s.label);
      const roiVal = s.roi != null ? Number(s.roi) : (sp > 0 ? rev / sp : null);
      const isFocusedRow = Boolean(STATE.adminFocusedSiteId && STATE.adminFocusedSiteId === s.site_id);

      let fillPct = 0;
      let fillCls = "";
      if (ord > 0 && cpa != null) {
        fillPct = Math.max(6, Math.min(98, (cpa / maxCpa) * 100));
        fillCls = isOk ? "" : "is-over";
      } else if (ord > 0 && cpa == null) {
        fillPct = 28;
        fillCls = "is-pending";
      } else if (sp > 0) {
        fillPct = Math.max(5, Math.min(98, (sp / maxCpa) * 100));
        fillCls = "is-burn";
      }

      let rightMetricHtml = `<span class="muted">—</span>`;
      if (ord > 0 && cpa != null) {
        rightMetricHtml = `<strong style="font-size:12px;color:${isOver ? "var(--signal-err)" : "var(--signal-ok)"};">$${cpa.toFixed(1)}</strong>`
          + (roiVal != null ? `<span class="${isOver ? "pill-err" : "pill-ok"}" style="font-size:9.5px;padding:0 4px;margin-left:3px;">${roiVal.toFixed(1)}x</span>` : "");
      } else if (ord > 0 && cpa == null) {
        rightMetricHtml = `<span class="pill-warn" style="font-size:9.5px;padding:0 5px;">待传CSV</span>`;
      } else if (sp > 0) {
        rightMetricHtml = `<span class="muted" style="font-size:11px;">暂未出单</span>`;
      }

      const midSummaryHtml = ord > 0
        ? `<strong>${ord}</strong>单 · ${esc(fmtCompactUsd(rev))}`
        : (sp > 0 ? `0单 · 花${esc(fmtCompactUsd(sp))}` : `0单 · $0`);

      const tipHtml = `
        <div class="chart-tip-head"><span>${esc(s.label)}</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">实付成单</span><span class="chart-tip-v">${ord} 单</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">实付销售额</span><span class="chart-tip-v">$${fmtUsd(rev)}</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">广告花费</span><span class="chart-tip-v">$${fmtUsd(sp)}</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">单均成本 / 预警线</span><span class="chart-tip-v">${cpa != null ? "$" + fmtUsd(cpa) : (ord > 0 ? "待传 CSV" : "暂无实付")} / $${fmtUsd(beVal2)}</span></div>
        ${roiVal != null ? `<div class="chart-tip-row"><span class="chart-tip-k">Gross ROI</span><span class="chart-tip-v">${roiVal.toFixed(2)}x</span></div>` : ""}
      `;
      return `
        <div class="viz-clean-trow viz-site-cols ${isFocusedRow ? "is-focused" : ""}" data-admin-focus-site="${esc(s.site_id)}" data-chart-tip="${esc(tipHtml)}" title="点击聚焦查看 ${esc(base)} 14 维明细">
          <div class="viz-cell-nowrap">
            <span class="mono muted" style="font-size:11px;margin-right:3px;">#${idx + 1}</span>
            <strong style="color:var(--text-primary);font-size:12.5px;">${esc(base)}</strong>
            ${buyerTag ? `<span class="pill-muted mono" style="font-size:9.5px;padding:0 4px;margin-left:3px;">${esc(buyerTag)}</span>` : ""}
          </div>
          <div class="viz-slim-bullet">
            ${fillPct > 0 ? `<div class="viz-slim-bullet-fill ${fillCls}" style="width:${fillPct.toFixed(1)}%;"></div>` : ""}
            <div class="viz-slim-bullet-pin" style="left:${bePct2.toFixed(1)}%;"></div>
          </div>
          <div class="mono viz-cell-nowrap" style="text-align:right;font-size:11.5px;color:var(--text-secondary);">
            ${midSummaryHtml}
          </div>
          <div class="mono viz-cell-nowrap" style="text-align:right;">
            ${rightMetricHtml}
          </div>
        </div>
      `;
    }).join("");

    // Chart 3: Clean 5-Column Vibrant Funnel Canvas (100% Real Data & Dynamic Bottleneck Detection)
    const fSteps = c.chart3_funnel_waterfall || [];
    const maxF = Math.max(0, ...fSteps.map(st => Number(st?.count || 0)));
    const hasGlobalClicks = Number(fSteps[1]?.count || 0) > 0;
    let weakIdx3 = -1;
    let lowestRate3 = Infinity;
    fSteps.forEach((st, idx) => {
      if (idx === 0) return;
      const prevCnt = Number(fSteps[idx - 1]?.count || 0);
      if (prevCnt <= 0 || st.rate_from_prev_pct == null) return;
      const r = Number(st.rate_from_prev_pct);
      const isHardWarn = (idx === 2 && r < 60) || (idx === 3 && r < 5);
      if (isHardWarn) {
        weakIdx3 = idx;
        lowestRate3 = -1;
      } else if (lowestRate3 >= 0 && r < lowestRate3) {
        lowestRate3 = r;
        weakIdx3 = idx;
      }
    });
    const weakBadge3Html = (() => {
      if (maxF <= 0) return `<span class="pill-muted mono">当前窗口暂无漏斗数据</span>`;
      if (weakIdx3 <= 0 || !fSteps[weakIdx3]) return `<span class="pill-ok mono">全链路平稳</span>`;
      const prevName = String(fSteps[weakIdx3 - 1]?.stage || "").replace(/^\d+\.\s*/, "");
      const curName = String(fSteps[weakIdx3]?.stage || "").replace(/^\d+\.\s*/, "");
      const rVal = Number(fSteps[weakIdx3].rate_from_prev_pct || 0);
      return `<span class="pill-err mono">最大断层：${esc(prevName)} → ${esc(curName)} (${rVal}%)</span>`;
    })();
    const funnelHtml = fSteps.map((st, idx) => {
      const cntNum = st.count != null ? Number(st.count) : 0;
      const hPct = cntNum <= 0
        ? 0
        : (idx === 0 ? 100 : Math.max(14, Math.min(96, Math.round((Math.log10(cntNum + 1) / Math.log10(Math.max(2, maxF) + 1)) * 96))));
      const isWeak = idx === weakIdx3 && maxF > 0;
      const isWin = idx === fSteps.length - 1 && cntNum > 0;
      const shortName = String(st.stage || "").replace(/^\d+\.\s*/, "");
      const dropVal = (idx > 0 && st.rate_from_prev_pct != null) ? Math.max(0, 100 - Number(st.rate_from_prev_pct)) : null;
      const rateChip = idx === 0
        ? `<span class="pill-muted" style="font-size:10px;padding:1px 7px;">基线 100%</span>`
        : (st.rate_from_prev_pct != null
            ? `<span class="${isWeak ? "pill-err" : (isWin ? "pill-ok" : "pill-muted")}" style="font-size:10px;padding:1px 7px;">→ ${st.rate_from_prev_pct}%</span>`
            : `<span class="pill-muted" style="font-size:10px;padding:1px 6px;">${hasGlobalClicks ? "未绑探针" : "暂无"}</span>`);
      const dropNote = idx === 0
        ? "总曝光入口"
        : (dropVal != null ? `流失 −${dropVal.toFixed(1)}%` : "待补数");
      const barCls = cntNum <= 0 ? "is-zero" : (isWeak ? "is-weak" : (isWin ? "is-ok" : "is-blue"));
      return `
        <div class="viz-cf-col ${isWeak ? "is-weak" : ""}">
          <div class="viz-cf-head">
            <span class="viz-cf-lbl">${idx + 1}. ${esc(shortName)}</span>
            <strong class="mono viz-cf-num">${cntNum >= 10000 ? (cntNum / 1000).toFixed(1) + "k" : cntNum.toLocaleString()}</strong>
          </div>
          <div class="viz-cf-plot">
            <div class="viz-cf-bar ${barCls}" style="height:${hPct}%;"></div>
          </div>
          <div class="viz-cf-foot mono">
            ${rateChip}
            <span class="viz-cf-cost">${esc(dropNote)}</span>
          </div>
        </div>
      `;
    }).join("");

    // Chart 4: Clean Dub Hairline SKU Margin & Profit Leaderboard (100% Real Data)
    const skusB = [...(c.chart4_sku_quadrant || [])].sort((a, b) => {
      const pa = Number(a.paid_qty || 0) * Number(a.unit_net_profit_usd || 0);
      const pb = Number(b.paid_qty || 0) * Number(b.unit_net_profit_usd || 0);
      if (pb !== pa) return pb - pa;
      return (Number(b.demand_score || 0) * Number(b.unit_net_profit_usd || 0)) - (Number(a.demand_score || 0) * Number(a.unit_net_profit_usd || 0));
    });
    const chart4RowsHtml = skusB.slice(0, 6).map(s => {
      const prof = Number(s.unit_net_profit_usd || 0);
      const mPct = Math.max(0, Math.min(100, Number(s.net_margin_pct || 0)));
      const costPct = Math.max(0, 100 - mPct);
      const qty = Number(s.paid_qty || 0);
      const totProf = Math.round(prof * qty);
      const shortCn = String(s.name_cn || "")
        .replace(/^[A-Za-z0-9\-+\s]+/, "")
        .replace(/\d+\s*mg\s*/gi, "")
        .trim() || String(s.name_cn || "");
      const tipHtml = `
        <div class="chart-tip-head"><span translate="no">${esc(s.sku_code)}</span><span>毛利率 ${mPct.toFixed(1)}%</span></div>
        <div style="color:#CBD5E1; margin-bottom:4px;">${esc(s.name_cn || "")}</div>
        <div class="chart-tip-row"><span class="chart-tip-k">单盒净利</span><span class="chart-tip-v">$${prof.toFixed(1)} / 盒</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">实付销量</span><span class="chart-tip-v">${qty} 盒</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">市场热度</span><span class="chart-tip-v">${Number(s.demand_score || 0)} (${esc(s.external_heat || "常规")})</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">同行活跃素材</span><span class="chart-tip-v">${Number(s.external_peer_ads_cnt || 0)} 条</span></div>
      `;
      return `
        <div class="viz-clean-trow viz-sku-cols" data-chart-tip="${esc(tipHtml)}">
          <div style="display:flex;align-items:center;gap:5px;min-width:0;" title="${esc(s.name_cn || "")}">
            <strong class="mono" translate="no" style="color:var(--text-primary);font-size:12.5px;flex-shrink:0;">${esc(s.sku_code)}</strong>
            <span class="small muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;">${esc(shortCn)}</span>
            ${s.low_margin_warning ? `<span class="pill-warn" style="font-size:9.5px;padding:0 4px;flex-shrink:0;">薄利</span>` : ""}
          </div>
          <div class="viz-slim-econ-bar" title="单盒毛利率 ${mPct.toFixed(1)}% · 其余成本与推广占比 ${costPct.toFixed(1)}%">
            <span class="${s.low_margin_warning ? "is-warn" : "is-prof"}" style="width:${mPct.toFixed(1)}%;"></span>
            <span class="is-cost" style="width:${costPct.toFixed(1)}%;"></span>
          </div>
          <div class="mono viz-col-unitp viz-cell-nowrap" style="text-align:right;font-size:12px;color:var(--text-primary);font-weight:600;">
            $${Math.round(prof)}<span class="muted" style="font-weight:400;font-size:10.5px;">/盒</span>
          </div>
          <div class="mono viz-cell-nowrap" style="text-align:right;font-size:11.5px;color:var(--text-secondary);">
            ${qty}盒 · ${Math.round(mPct)}%
          </div>
          <div class="mono viz-cell-nowrap" style="text-align:right;font-size:12px;font-weight:700;color:${qty > 0 ? "var(--signal-ok)" : "var(--text-muted)"};">
            ${qty > 0 ? `+$${totProf.toLocaleString()}` : `热度 ${Math.round(Number(s.demand_score || 0))}`}
          </div>
        </div>
      `;
    }).join("");

    // Chart 5: Asset-First Creative Cards (100% Real Fields from Horse-Race Engine)
    const crs5 = c.chart5_creative_concentration || [];
    const maxSp5 = Math.max(50, ...crs5.map(x => Number(x.spend_usd || 0)));
    const totalSp5 = Math.max(1, crs5.reduce((acc, x) => acc + Number(x.spend_usd || 0), 0));
    const maxOrd5 = Math.max(1, ...crs5.map(x => Number(x.paid_orders || 0)));
    const thumbColors5 = ["#2563EB", "#059669", "#7C3AED", "#0284C7", "#D97706", "#E11D48", "#0D9488", "#6366F1"];
    const getVerdictTone5 = it => {
      const vc = String(it.verdict_code || "").toUpperCase();
      if (["CHAMPION_PROMOTE", "MAIN_SERVING"].includes(vc)) return "ok";
      if (["FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE", "LEGACY_LOW_CTR_FAILED", "COST_OVER_CAP_TRIM"].includes(vc)) return "err";
      if (vc === "ALREADY_STOPPED") return "muted";
      return "warn";
    };
    const bars5 = crs5.slice(0, 8).map((it, idx) => {
      const sp = Number(it.spend_usd || 0);
      const spPct = Math.max(6, Math.round((sp / maxSp5) * 100));
      const sharePct = ((sp / totalSp5) * 100).toFixed(1);
      const tone = getVerdictTone5(it);
      const isErr = tone === "err";
      const isOk = tone === "ok";
      const pillCls = isErr ? "pill-err" : (isOk ? "pill-ok" : (tone === "muted" ? "pill-muted" : "pill-warn"));
      const cpqiStr = it.cpqi_usd != null ? `CPQI $${Number(it.cpqi_usd).toFixed(1)}` : "0意向";
      const intentBarPct = it.cpqi_usd != null ? Math.min(100, Math.max(12, Math.round(1400 / Math.max(14, Number(it.cpqi_usd))))) : (Number(it.checkout_users || 0) > 0 ? 45 : 6);
      const ordNum = Number(it.paid_orders || 0);
      const ordBarPct = ordNum > 0 ? Math.max(16, Math.round((ordNum / maxOrd5) * 100)) : 6;
      const shortSite = String(it.site_display_name || "").replace(/\s*·\s*VialCove/i, "").trim();
      const bgHex = thumbColors5[idx % thumbColors5.length];
      return `
        <div class="viz-cr-card ${isErr ? "is-err" : (isOk ? "is-ok" : "")}" title="${esc(it.action_label_cn || it.verdict_badge_cn || "")}">
          <div class="viz-cr-thumb" style="background:linear-gradient(135deg, ${bgHex}, #0F172A);">
            <span class="mono" style="font-size:10px;opacity:0.85;">${esc(it.buyer_code || "-")}</span>
            <strong class="mono" translate="no" style="font-size:11.5px;line-height:1.2;text-align:center;">${esc(it.global_cr_id)}</strong>
          </div>
          <div style="min-width:0;flex:1;display:flex;flex-direction:column;gap:5px;">
            <div class="row-between" style="gap:6px;flex-wrap:nowrap;">
              <div style="min-width:0;display:flex;align-items:center;gap:6px;">
                <strong class="mono" translate="no" style="color:var(--text-primary);flex-shrink:0;">${esc(it.global_cr_id)}</strong>
                <span class="pill-muted mono" translate="no" style="font-size:10px;padding:0 5px;flex-shrink:0;">${esc(it.buyer_code || "-")}</span>
                <span class="small muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;">${esc(shortSite)}</span>
              </div>
              <span class="${pillCls}" style="font-size:10px;padding:1px 6px;white-space:nowrap;flex-shrink:0;">${esc(it.verdict_badge_cn || `${ordNum}单 / ${it.checkout_users || 0}意向`)}</span>
            </div>
            <div class="viz-cr-bars">
              <div class="viz-cr-metric">
                <span class="muted mono">花费 $${fmtUsd(sp)} (${sharePct}%)</span>
                <div class="cell-share-bar"><span style="width:${spPct}%;"></span></div>
              </div>
              <div class="viz-cr-metric">
                <span class="muted mono">${esc(cpqiStr)} (${it.checkout_users || 0}意向)</span>
                <div class="cell-share-bar ${isErr ? "is-err" : (Number(it.checkout_users || 0) > 0 ? "is-ok" : "")}"><span style="width:${intentBarPct}%;"></span></div>
              </div>
              <div class="viz-cr-metric">
                <span class="muted mono">实付 <strong style="color:${ordNum > 0 ? "var(--signal-ok)" : (isErr ? "var(--signal-err)" : "var(--text-secondary)")};">${ordNum} 单</strong></span>
                <div class="cell-share-bar ${ordNum > 0 ? "is-ok" : (isErr ? "is-err" : "")}"><span style="width:${ordBarPct}%;"></span></div>
              </div>
            </div>
          </div>
        </div>
      `;
    }).join("");

    // Must-Do Top-3 High-Salience Command Strip
    const mustDoHtml = (c.top3_must_do || []).length ? `
      <section class="mustdo-strip" aria-label="今日全盘必办事项">
        <div class="row-between">
          <div class="chip-row">
            <span class="status-dot is-warn" aria-hidden="true"></span>
            <span class="sub-title">今日全盘必办 ${c.top3_must_do.length} 件事（赛马单引擎统一裁决 · 与站会/投手作战台 100% 同源）</span>
          </div>
          <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-admin-jump="creatives_sku">进入双榜赛马作战台 →</button>
        </div>
        <div class="grid-3">
          ${c.top3_must_do.map(m => {
            const isStop = m.action_code === "STOP_NOW";
            const isScale = m.action_code === "SCALE_UP";
            const pCls = isStop ? "pill-err" : (isScale ? "pill-ok" : "pill-warn");
            const cardCls = isStop ? "is-stop" : (isScale ? "is-scale" : "");
            const jumpTab = m.nav_target === "review_hub" ? "review_rules" : (m.nav_target === "creative_perf" ? "creatives_sku" : (m.target_tab || "creatives_sku"));
            return `
              <div class="mustdo-card ${cardCls} small">
                <div class="row-between">
                  <span class="${pCls}">${esc(m.verdict_badge_cn || m.verdict_code)}</span>
                  <span class="mono muted" translate="no">${esc(m.buyer_name || "")} · ${esc(m.site_name || "")}${m.ad_account_id ? " · " + esc(m.ad_account_id) : ""}</span>
                </div>
                <div style="color:var(--text-primary); font-weight:600; word-break:break-word;">${esc(m.ad_name || m.global_cr_id)}</div>
                <div class="muted" style="line-height:1.5;">${esc(m.reason_cn || "")}</div>
                <div class="chip-row" style="margin-top:auto; padding-top:4px;">
                  <button type="button" class="lumi-btn lumi-btn--small" data-admin-jump="${esc(jumpTab)}">${esc(m.action_label_cn || "去处理 →")}</button>
                </div>
              </div>
            `;
          }).join("")}
        </div>
      </section>
    ` : "";
    const adminResurrectHtml = renderDeadAccountResurrectionsHtml(c.dead_account_resurrections || [], true);

    const curRangeKey = c.range_key || STATE.adminRangeKey || `${STATE.adminChartDays || 14}d_pt`;
    const rangeLbl = c.range_label_cn || `近 ${STATE.adminChartDays || 14} 天`;
    const isTodayRange = curRangeKey === "today_pt";
    const wKpi = c.window_kpi_ledger || null;
    const wBf = wKpi?.bridge_ad_funnel || {};
    const roiBench = Number(roi.target_roi_benchmark || 4.0);
    const kpiPaidUsd = wKpi ? Number(wKpi.total_paid_usd || 0) : Number(roi.total_paid_usd || 0);
    const kpiStorePaidUsd = wKpi ? Number(wKpi.store_paid_usd || 0) : Number(roi.store_paid_usd || 0);
    const kpiWaPaidUsd = wKpi ? Number(wKpi.wa_paid_usd || 0) : Number(roi.wa_paid_usd || 0);
    const kpiPaidCnt = wKpi ? Number(wKpi.paid_orders_cnt || 0) : Number(roi.paid_orders_cnt || 0);
    const kpiSpendUsd = wKpi ? Number(wKpi.total_csv_spend_usd || 0) : Number(roi.true_full_ad_burn_usd || 0);
    const kpiSpendWithFee = wKpi ? Number(wKpi.spend_with_fee_usd || 0) : Number(roi.true_full_ad_burn_usd || 0);
    const kpiActiveSites = wKpi ? Number(wKpi.active_spend_sites_cnt || 0) : Number(roi.active_accounts_cnt || 0);
    const roiNum = wKpi ? Number(wKpi.gross_roi || 0) : Number(roi.true_global_roi || 0);
    const roiPct = roiNum > 0 ? Math.min(100, (roiNum / (roiBench * 1.25)) * 100) : 0;
    const roiMarkerPct = Math.min(100, (roiBench / (roiBench * 1.25)) * 100);
    const roiTone = roiNum >= roiBench ? "ok" : (roiNum >= 2.0 ? "brand" : (roiNum > 0 ? "warn" : "brand"));
    const netProfitVal = wKpi ? Number(wKpi.est_net_profit_usd || 0) : Number(roi.net_desk_profit_usd || 0);
    const todayLiveHint = (isTodayRange && Number(wBf.valid_visitors || 0) > 0)
      ? ` · 今日广告进站 ${Number(wBf.valid_visitors || 0)} 人 / 加购 ${Number(wBf.add_to_cart || 0)} 人`
      : "";

    main.innerHTML = `
      <div class="view-enter" id="admin-overview-root" style="display:flex; flex-direction:column; gap:14px;">
        <div class="cockpit-head-bar">
          <div>
            <h1 class="cockpit-head-title">全盘数据总览</h1>
            <div class="cockpit-head-meta">
              <span class="mono">${esc(c.window_pt)}</span>
              <span class="${isTodayRange ? "pill-warn" : "pill-muted"}" style="font-size:11px; padding:1px 7px;">${esc(c.status_badge_cn || "已结算口径 · 截至昨日 T-1")}</span>
              <span class="cockpit-meta-sep">·</span>
              <span>美区参考预警线 <strong class="mono">$${Number(c.breakeven_us_usd || 0)}</strong> / 单</span>
            </div>
          </div>
          <div class="chip-row" style="gap:8px; flex-wrap:wrap;">
            <div class="lumi-segmented-group" role="group" aria-label="统计周期切换">
              ${[["today_pt", "今日"], ["yesterday_pt", "昨日"], ["7d_pt", "近 7 天"], ["14d_pt", "近 14 天"], ["30d_pt", "近 30 天"]].map(([rkOpt, lblOpt]) => `<button type="button" class="lumi-segmented-btn ${curRangeKey === rkOpt ? "is-active" : ""}" data-admin-range="${rkOpt}" aria-pressed="${curRangeKey === rkOpt ? "true" : "false"}">${lblOpt}</button>`).join("")}
            </div>
          </div>
        </div>

        ${adminResurrectHtml}

        <!-- 4 Hero AdTech KPI Target Tiles (Synced to selected top window + cumulative reference) -->
        <div class="kpi-grid">
          <div class="kpi-tile-adtech kpi-stagger">
            <div class="kpi-tile-head">
              <span class="kpi-tile-label"><span class="kpi-entity-dot is-money"></span>${esc(rangeLbl)}站内 + 私域总实收</span>
              <span class="pill-ok">${kpiPaidCnt} 单</span>
            </div>
            <div class="kpi-tile-main">
              <div class="kpi-tile-value">$${fmtUsd(kpiPaidUsd)}</div>
              ${revSparkSvg}
            </div>
            <div class="kpi-sub">站内 $${fmtUsd(kpiStorePaidUsd)} · 私域 $${fmtUsd(kpiWaPaidUsd)}${esc(todayLiveHint)} · 累计 $${Number(roi.total_paid_usd || 0).toLocaleString()}</div>
          </div>

          <div class="kpi-tile-adtech kpi-stagger">
            <div class="kpi-tile-head">
              <span class="kpi-tile-label"><span class="kpi-entity-dot"></span>${esc(rangeLbl)}广告导表花费</span>
              <span class="pill-muted">${kpiActiveSites} 活跃站</span>
            </div>
            <div class="kpi-tile-main">
              <div class="kpi-tile-value">$${fmtUsd(kpiSpendUsd)}</div>
              ${spendSparkSvg}
            </div>
            <div class="kpi-sub">含点位估算 $${fmtUsd(kpiSpendWithFee)} · 累计含封户总耗 $${Number(roi.true_full_ad_burn_usd || 0).toLocaleString()}</div>
          </div>

          <div class="kpi-tile-adtech kpi-stagger">
            <div class="kpi-tile-head">
              <span class="kpi-tile-label"><span class="kpi-entity-dot ${roiTone === "ok" ? "is-money" : (roiTone === "warn" ? "is-warn" : "")}"></span>${esc(rangeLbl)}全盘 ROI</span>
              <span class="${roiNum >= roiBench ? "pill-ok" : "pill-muted"}">目标 ${roiBench.toFixed(1)}x</span>
            </div>
            <div class="kpi-tile-value">${roiNum > 0 ? roiNum.toFixed(2) + "x" : (isTodayRange ? "盘中待导表" : "—")}</div>
            ${buildTickBarHtml(roiPct, roiTone, roiMarkerPct)}
            <div class="kpi-sub">含点位 ROI：${wKpi?.true_window_roi != null ? Number(wKpi.true_window_roi).toFixed(2) + "x" : "—"}${wKpi?.avg_cpa_usd != null ? ` · 单均 CPA $${fmtUsd(wKpi.avg_cpa_usd)}` : ""} · 累计真 ROI ${roi.true_global_roi ? roi.true_global_roi + "x" : "—"}</div>
          </div>

          <div class="kpi-tile-adtech kpi-stagger">
            <div class="kpi-tile-head">
              <span class="kpi-tile-label"><span class="kpi-entity-dot ${netProfitVal >= 0 ? "is-money" : "is-err"}"></span>${esc(rangeLbl)}预估账面净利润</span>
              <span class="${netProfitVal >= 0 ? "pill-ok" : "pill-err"}">${netProfitVal >= 0 ? "正毛利" : "亏损警示"}</span>
            </div>
            <div class="kpi-tile-value ${netProfitVal >= 0 ? "is-ok" : "is-err"}">$${fmtUsd(netProfitVal)}</div>
            <div class="kpi-sub">累计预估净利 $${Number(roi.net_desk_profit_usd || 0).toLocaleString()} · 活跃户 ${roi.active_accounts_cnt || 0} 个</div>
          </div>
        </div>

        ${_renderUnpaidThreeBucketRadarCard(STATE.wb?.unpaid_three_bucket_radar, false)}

        <!-- Dual-Layer Site Budget Cap Governance + Click-to-Focus 14-Dim Ad Metrics -->
        ${(() => {
          const activeSites = (STATE.wb?.sites || []).filter(s => s.is_active !== 0 && s.is_active !== false);
          if (!activeSites.length) return "";
          const maxCap = Math.max(100, ...activeSites.map(s => Number(s.effective_budget_cap_usd ?? s.daily_budget_cap_usd ?? 250)));
          const board14d = (STATE.admin14dQuickRange && STATE.admin14dOverrideBoard)
            ? STATE.admin14dOverrideBoard
            : (c.admin_14d_board || null);
          const perSiteMap = board14d?.per_site || {};
          const focusedSid = (STATE.adminFocusedSiteId && perSiteMap[STATE.adminFocusedSiteId])
            ? STATE.adminFocusedSiteId
            : "";
          const aggMode = STATE.admin14dAggMode === "avg" ? "avg" : "sum";
          const activeDataCnt = Number(board14d?.active_data_sites_cnt || 0);
          const totalSitesCnt = Number(board14d?.total_sites_cnt || activeSites.length);

          let active14dBlock = null;
          let boardScopeTitle = "";
          if (board14d) {
            if (focusedSid && perSiteMap[focusedSid]) {
              const ps = perSiteMap[focusedSid];
              active14dBlock = ps;
              boardScopeTitle = `聚焦：${ps.site_display_name}（${ps.buyer_name || ps.buyer_code || "-"}）`;
            } else if (aggMode === "avg") {
              active14dBlock = board14d.all_average;
              boardScopeTitle = `活跃站均（按 ${activeDataCnt} 个有数据站均摊）`;
            } else {
              active14dBlock = board14d.all_aggregate;
              boardScopeTitle = `全队汇总（共 ${totalSitesCnt} 站 · 有数据 ${activeDataCnt} 站）`;
            }
          }
          const m14Adm = active14dBlock?.metrics_14d || [];
          const drillAdm = active14dBlock?.rows || [];
          const sumAdm = active14dBlock?.summary || {};
          const maxDrillAdmSp = Math.max(1, ...drillAdm.map(d => Number(d.spend_usd || 0)));
          const warnCpaAdm = Number(sumAdm.warning_line_cpa_usd || board14d?.warning_line_cpa_usd || c.breakeven_us_usd || 117);
          const quickKey = STATE.admin14dQuickRange || "";

          const board14dHtml = board14d ? `
            <section class="stage-box" id="admin-14d-board-section" style="gap:10px;">
              <div class="row-between" style="flex-wrap:wrap; gap:8px;">
                <div class="chip-row" style="flex-wrap:wrap; gap:8px;">
                  <h2 class="sub-title">📊 14 维标准广告指标看板 · ${esc(boardScopeTitle)}</h2>
                  ${focusedSid
                    ? `<button type="button" id="btn-admin-clear-focus" class="lumi-chip is-active">✕ 取消聚焦（回全队）</button>`
                    : `
                      <div class="lumi-segmented-group" role="group" aria-label="汇总与平均切换">
                        <button type="button" class="lumi-segmented-btn ${aggMode === "sum" ? "is-active" : ""}" data-admin-14d-mode="sum" aria-pressed="${aggMode === "sum" ? "true" : "false"}">全队汇总</button>
                        <button type="button" class="lumi-segmented-btn ${aggMode === "avg" ? "is-active" : ""}" data-admin-14d-mode="avg" aria-pressed="${aggMode === "avg" ? "true" : "false"}">活跃站均 (${activeDataCnt}站)</button>
                      </div>
                    `}
                </div>
                <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
                  <button type="button" class="lumi-chip ${quickKey === "" ? "is-active" : ""}" data-admin-14d-range="">跟随全盘 (${esc(rangeLbl)})</button>
                  <button type="button" class="lumi-chip ${quickKey === "today_pt" ? "is-active" : ""}" data-admin-14d-range="today_pt">今日</button>
                  <button type="button" class="lumi-chip ${quickKey === "yesterday_pt" ? "is-active" : ""}" data-admin-14d-range="yesterday_pt">昨日</button>
                </div>
              </div>
              <div class="row-between small muted" style="flex-wrap:wrap; gap:6px;">
                <span>
                  统计窗口（美西 UTC-8）：<strong class="mono" style="color:var(--text-primary);">${esc(board14d.window_pt || "-")}</strong>
                  · ${!focusedSid && aggMode === "avg" ? "站均实付销售额" : "实付销售额"} <strong class="mono" style="color:var(--signal-ok);">$${fmtUsd(sumAdm.gross_sales_usd)}</strong>
                  · Gross ROI <strong class="mono" style="color:var(--text-primary);">${sumAdm.gross_roi != null ? sumAdm.gross_roi + "x" : "—"}</strong>
                  · 预警线 <strong class="mono">$${fmtUsd(warnCpaAdm)}</strong>
                  ${!focusedSid && aggMode === "avg" ? ` · 比率类指标按全队真实加权` : ""}
                </span>
                <span>点击左侧任意子站卡片可切换单人视图，再次点击恢复全队</span>
              </div>
              ${(() => {
                const byKey14 = {};
                m14Adm.forEach(m => { if (m && m.key) byKey14[m.key] = m; });
                const stages14 = [
                  { title: "① 流量竞价与触达", badge: "曝光层", color: "#3B82F6", keys: ["amount_spent", "cpm", "frequency", "quality_ranking"] },
                  { title: "② 外链点击与落地页", badge: "进站层", color: "#0EA5E9", keys: ["outbound_clicks", "unique_outbound_ctr", "cost_per_outbound_click", "landing_page_views"] },
                  { title: "③ 站内加购与结账意向", badge: "互动层", color: "#8B5CF6", keys: ["adds_to_cart", "checkouts_initiated", "conversion_rate_ranking"] },
                  { title: "④ 实付转化与回报效率", badge: "成交层", color: "#10B981", keys: ["purchases", "cost_per_purchase", "purchase_roas"] },
                ];
                const used14 = new Set(stages14.flatMap(st => st.keys));
                const extra14 = m14Adm.filter(m => m && m.key && !used14.has(m.key));
                if (extra14.length) stages14[3].keys = [...stages14[3].keys, ...extra14.map(m => m.key)];
                const trimMetricLbl = lbl => {
                  const s = String(lbl || "").trim();
                  const m = s.match(/（([^）]+)）/);
                  return m ? m[1] : s;
                };
                return `
                  <div class="viz-m14-clean-2x2">
                    ${stages14.map(st => `
                      <div class="viz-m14-clean-card" style="--st-accent:${st.color};">
                        <div class="viz-m14-clean-hd">
                          <strong style="font-size:12.5px;color:var(--text-primary);display:inline-flex;align-items:center;gap:6px;">
                            <span style="width:7px;height:7px;border-radius:2px;background:${st.color};flex-shrink:0;"></span>${esc(st.title)}
                          </strong>
                          <span class="pill-muted" style="font-size:10px;padding:1px 6px;">${esc(st.badge)}</span>
                        </div>
                        <div class="viz-m14-clean-rows">
                          ${st.keys.map(k => byKey14[k]).filter(Boolean).map(m => {
                            const isAlert = Boolean(m.is_over_warning_line || m.is_alert);
                            const shortCn = trimMetricLbl(m.label_cn);
                            return `
                              <div class="viz-m14-clean-kv ${isAlert ? "is-alert" : ""}" data-metric-key="${esc(m.key)}" title="${esc(m.sub_text || m.label_cn || "")}">
                                <span class="viz-m14-k">
                                  <span>${esc(shortCn)}</span>
                                  ${renderMetricTooltipHtml(m.label_cn, m.formula_cn, m.tooltip_cn)}
                                </span>
                                <strong class="mono viz-m14-v ${m.is_over_warning_line ? "cpa-alert-red" : ""}" style="color:${isAlert ? "var(--signal-err)" : "var(--text-primary)"};">${esc(m.value)}</strong>
                              </div>
                            `;
                          }).join("")}
                        </div>
                      </div>
                    `).join("")}
                  </div>
                `;
              })()}
              ${drillAdm.length ? `
                <details style="margin-top:4px;">
                  <summary class="small" style="cursor:pointer; font-weight:600; color:var(--signal-brand);">展开区间广告明细下钻（共 ${drillAdm.length} 条 · 仅聚合 DAILY_CANONICAL）▾</summary>
                  <div class="table-wrap" style="margin-top:8px; max-height:360px;">
                    <table class="data-table">
                      <thead>
                        <tr>
                          <th>广告 / 账户</th>
                          <th class="num-col">花费</th>
                          <th class="num-col">购买</th>
                          <th class="num-col">CPA</th>
                          <th class="num-col">ROAS</th>
                          <th class="num-col">出站 / LPV</th>
                          <th class="num-col">ATC / IC</th>
                          <th class="num-col">CTR / CPC</th>
                          <th class="num-col">CPM / Freq</th>
                          <th>质量 / 转化排名</th>
                        </tr>
                      </thead>
                      <tbody>
                        ${drillAdm.slice(0, 25).map(dr => {
                          const spVal = Number(dr.spend_usd || 0);
                          const spPct = Math.max(4, Math.round((spVal / maxDrillAdmSp) * 100));
                          return `
                            <tr>
                              <td class="small">
                                <div><strong>${esc(dr.ad_name || dr.campaign_name)}</strong></div>
                                <div class="muted mono" translate="no">${esc(dr.site_id || "-")} · ${esc(dr.ad_account_id)} · ${esc(dr.global_cr_id || "未绑码")} · ${esc(dr.country_code)}</div>
                              </td>
                              <td class="mono num-col">
                                <div>$${spVal.toFixed(2)}</div>
                                <div class="cell-share-bar ${dr.is_over_warning_line ? "is-err" : ""}"><span style="width:${spPct}%;"></span></div>
                              </td>
                              <td class="mono num-col">${dr.purchases || 0}</td>
                              <td class="mono num-col ${dr.is_over_warning_line ? "cpa-alert-red" : ""}">${dr.cpa_usd != null ? "$" + dr.cpa_usd : "—"}</td>
                              <td class="mono num-col">${dr.purchase_roas != null ? dr.purchase_roas + "x" : "—"}</td>
                              <td class="mono num-col small">${dr.outbound_clicks || 0} / ${dr.landing_page_views || 0}${dr.lpv_load_pct != null ? ` (${dr.lpv_load_pct}%)` : ""}</td>
                              <td class="mono num-col small">${dr.adds_to_cart || 0} / ${dr.checkouts_initiated || 0}</td>
                              <td class="mono num-col small">${dr.link_ctr_pct != null ? dr.link_ctr_pct + "%" : (dr.unique_outbound_ctr_pct != null ? dr.unique_outbound_ctr_pct + "%" : "—")} / ${dr.cost_per_outbound_click != null ? "$" + dr.cost_per_outbound_click : "—"}</td>
                              <td class="mono num-col small">${dr.cpm_usd != null ? "$" + dr.cpm_usd : "—"} / <span class="${(dr.frequency || 0) >= 2.2 ? "cpa-alert-red" : ""}">${dr.frequency != null ? dr.frequency : "—"}</span></td>
                              <td class="small muted">${esc(dr.quality_ranking)} / ${esc(dr.conversion_rate_ranking)}</td>
                            </tr>
                          `;
                        }).join("")}
                      </tbody>
                    </table>
                  </div>
                </details>
              ` : `<div class="small muted" style="margin-top:4px;">当前时间窗口暂无已导入的广告日结明细。</div>`}
            </section>
          ` : "";

          const budgetGovSectionHtml = `
            <section class="stage-box" style="gap:10px;">
              <div class="row-between" style="flex-wrap:wrap; gap:8px;">
                <div>
                  <h2 class="sub-title">💰 子站双层预算上限治理（默认上限 vs 主管核定上限）</h2>
                  <div class="small muted">点击任意子站卡片可在右侧聚焦查看该投手 14 维看板（再次点击恢复全队）；修改核定上限立即联动今日推荐投法</div>
                </div>
                <span class="pill-tag">仅主管可修改</span>
              </div>
              <div class="budget-gov-grid">
                ${activeSites.map(s => {
                  const defCap = Number(s.default_daily_budget_cap_usd ?? s.daily_budget_cap_usd ?? 250);
                  const ovCap = s.admin_override_budget_cap_usd != null ? Number(s.admin_override_budget_cap_usd) : null;
                  const effCap = Number(s.effective_budget_cap_usd ?? (ovCap != null ? ovCap : defCap));
                  const barPct = Math.min(100, Math.round((effCap / maxCap) * 100));
                  const isFoc = focusedSid === s.site_id;
                  return `
                    <div class="budget-gov-card small ${isFoc ? "is-focused" : ""}" data-admin-focus-site="${esc(s.site_id)}" role="button" tabindex="0" aria-pressed="${isFoc ? "true" : "false"}">
                      <div class="row-between" style="gap:6px;">
                        <strong style="color:var(--text-primary);">${esc(s.site_display_name)}</strong>
                        <span class="chip-row" style="gap:4px;">
                          ${isFoc ? '<span class="pill-ok" style="font-size:10px; padding:1px 6px;">已聚焦</span>' : ""}
                          <span class="mono muted" translate="no">${esc(s.site_id)}</span>
                        </span>
                      </div>
                      <div class="chip-row" style="gap:5px;">
                        <span class="pill-muted">默认 $${defCap}</span>
                        <span class="${ovCap != null ? "pill-warn" : "pill-ok"}">${ovCap != null ? `核定 $${ovCap}` : `生效 $${effCap}`}</span>
                      </div>
                      ${buildTickBarHtml(barPct, ovCap != null ? "warn" : "ok")}
                      ${s.budget_override_by ? `<div class="muted" style="font-size:11px;">最近核定：${esc(s.budget_override_by)} · ${esc(String(s.budget_override_updated_at || "").slice(0, 16).replace("T", " "))}</div>` : ""}
                      <div style="margin-top:auto;">
                        <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-admin-edit-cap="${esc(s.site_id)}">✏️ 修改预算上限</button>
                      </div>
                    </div>
                  `;
                }).join("")}
              </div>
            </section>
          `;

          return board14dHtml
            ? `<div class="admin-gov-14d-split">${budgetGovSectionHtml}${board14dHtml}</div>`
            : budgetGovSectionHtml;
        })()}

        <!-- Charts Row 1 (Equal Height) -->
        <div class="grid-2">
          <section class="stage-box">
            <div class="row-between" style="gap:8px; flex-wrap:wrap;">
              <div>
                <h2 class="sub-title">图 1：每日实付总营收 vs 广告总消耗（按美西 PT 结算日）</h2>
                <div class="small muted">圆帽实收柱（峰值日高亮标牌）+ 平滑花费趋势线</div>
              </div>
              <div class="chip-row" style="gap:6px; flex-wrap:wrap;">
                <span class="pill-ok mono">日均 $${avgRev1.toLocaleString()}</span>
                ${hasPeakRev1 ? `<span class="pill-tag mono">峰值 ${esc(peakPt1.label)} ($${Math.round(Number(peakPt1.revenue_usd || 0)).toLocaleString()})</span>` : ""}
                <span class="pill-muted mono">${merPct1 != null ? `费比 ${merPct1}%` : `总花费 $${Math.round(totalSp1).toLocaleString()}`}</span>
              </div>
            </div>
            <div class="row-between" style="margin-top:2px;">
              <span class="small muted">点击图例可单独显隐系列，悬停任意柱列看当日对账</span>
              <div class="chart-legend">
                <button type="button" class="chart-legend-btn" data-legend-target="adm-chart-1" data-legend-series="rev"><span class="chart-legend-swatch" style="background:var(--signal-ok);"></span>实际营收</button>
                <button type="button" class="chart-legend-btn" data-legend-target="adm-chart-1" data-legend-series="spend"><span class="chart-legend-swatch" style="background:var(--signal-brand);"></span>广告花费</button>
              </div>
            </div>
            <div style="flex:1; display:flex; align-items:center; min-height:242px;">
              <svg id="adm-chart-1" class="svg-chart" style="width:100%; height:auto;" viewBox="0 0 ${w1} ${h1}" role="img" aria-label="每日广告总花费与实际总营收趋势图">
                ${grid1}
                <g class="chart-series" data-series="rev">${revBars1}</g>
                <g class="chart-series" data-series="spend">
                  ${spSmoothD ? `<path d="${spSmoothD}" fill="none" stroke="var(--signal-brand)" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/>` : ""}
                  ${spDots1}
                </g>
                <line id="adm-ch-1" class="chart-crosshair" x1="0" y1="${padT}" x2="0" y2="${h1 - padB}"/>
                ${xTicks1}
                ${hitCols1}
              </svg>
            </div>
          </section>

          <section class="stage-box">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <div>
                <h2 class="sub-title">图 2：各站点 / 投手出单效率与预警水位对标（${esc(rangeLbl)}）</h2>
                <div class="small muted">单均 CPA 对比 $${Math.round(beVal2)} 预警竖针（绿达标 / 红超标，点击行联动上方 14 维看板）</div>
              </div>
              <div class="chip-row" style="gap:6px;">
                <span class="${totalOrders2 > 0 ? "pill-ok" : "pill-muted"} mono">合计 ${totalOrders2} 单</span>
                ${totalRev2 > 0 ? `<span class="pill-tag mono">实付 $${Math.round(totalRev2).toLocaleString()}</span>` : ""}
                <span class="pill-muted mono">预警线 $${Math.round(beVal2)}</span>
              </div>
            </div>
            ${sitesCpa.length ? `
              <div class="viz-clean-list">
                <div class="viz-clean-thead viz-site-cols">
                  <span>排名 / 站点</span>
                  <span>CPA 水位 ($${Math.round(beVal2)} 预警针)</span>
                  <span style="text-align:right;">成单 · 实收</span>
                  <span style="text-align:right;">CPA · ROI</span>
                </div>
                ${chart2RowsHtml}
              </div>
            ` : `<div class="small muted" style="padding:24px 14px; text-align:center;">当前时间窗口暂无站点投放或出单记录</div>`}
          </section>
        </div>

        <!-- Charts Row 2 (Equal Height) -->
        <div class="grid-2">
          <section class="stage-box">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <div>
                <h2 class="sub-title">图 3：全盘五步转化漏斗与流失卡点诊断（${esc(rangeLbl)}）</h2>
                <div class="small muted">展示 → 点击 → 洁净进站 → 发起结账/询盘 → 实际付款（实时自动高亮最大断层）</div>
              </div>
              ${weakBadge3Html}
            </div>
            <div class="viz-clean-funnel">${funnelHtml}</div>
          </section>

          <section class="stage-box">
            <div class="row-between" style="flex-wrap:wrap; gap:8px;">
              <div>
                <h2 class="sub-title">图 4：在售商品单盒毛利结构与热度排行</h2>
                <div class="small muted">按实付总毛利贡献与热度排序，直观对比各品单盒毛利率与净利空间</div>
              </div>
              <div class="chip-row mono" style="gap:10px; font-size:11.5px; color:var(--text-secondary);">
                <span style="display:inline-flex;align-items:center;gap:4px;"><i style="width:8px;height:8px;border-radius:2px;background:#10B981;display:inline-block;"></i>单盒毛利率</span>
                <span style="display:inline-flex;align-items:center;gap:4px;"><i style="width:8px;height:8px;border-radius:2px;background:#CBD5E1;display:inline-block;"></i>成本与推广占比</span>
              </div>
            </div>
            ${skusB.length ? `
              <div class="viz-clean-list">
                <div class="viz-clean-thead viz-sku-cols">
                  <span>商品 SKU</span>
                  <span>单盒毛利率占比</span>
                  <span style="text-align:right;">单盒净利</span>
                  <span style="text-align:right;">销量 · 毛利率</span>
                  <span style="text-align:right;">总毛利 / 热度</span>
                </div>
                ${chart4RowsHtml}
              </div>
            ` : `<div class="small muted" style="padding:24px 14px; text-align:center;">暂无已定价 SKU 数据，补全货盘成本后自动生成排行</div>`}
          </section>
        </div>

        <!-- Chart 5: Asset-First Creative Cards -->
        <section class="stage-box">
          <div class="row-between" style="flex-wrap:wrap; gap:6px;">
            <div>
              <h2 class="sub-title">图 5：全队在跑素材花费与产出赛马卡</h2>
              <div class="small muted">按花费集中度排序，三色微条一眼识别放量主力与零意向烧钱素材</div>
            </div>
            <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-admin-jump="creatives_sku">打开完整赛马排行榜 →</button>
          </div>
          <div class="viz-cr-grid">${bars5 || '<div class="muted small">暂无在跑素材记录</div>'}</div>
        </section>
      </div>
    `;

    main.querySelectorAll("[data-admin-range]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const nextRk = btn.getAttribute("data-admin-range") || "14d_pt";
        STATE.adminRangeKey = nextRk;
        if (nextRk === "7d_pt") STATE.adminChartDays = 7;
        else if (nextRk === "14d_pt") STATE.adminChartDays = 14;
        else if (nextRk === "30d_pt") STATE.adminChartDays = 30;
        STATE.admin14dQuickRange = "";
        STATE.admin14dOverrideBoard = null;
        const reqId = ++STATE._overviewReqSeq;
        const rootEl = document.getElementById("admin-overview-root");
        if (rootEl) rootEl.classList.add("is-stale-loading");
        try {
          const nextCharts = await api(`/api/admin/overview-charts?range_key=${encodeURIComponent(nextRk)}&days=${STATE.adminChartDays || 14}`);
          if (STATE._overviewReqSeq !== reqId || STATE.activeTab !== "overview") return;
          STATE.adminCharts = nextCharts;
          updateTopbarTelemetry();
          renderAdminOverview();
        } catch (err) {
          if (rootEl) rootEl.classList.remove("is-stale-loading");
          toast("切换周期失败：" + err.message);
        }
      });
    });
    main.querySelectorAll("[data-admin-focus-site]").forEach(card => {
      const toggleFocus = () => {
        const sid = card.getAttribute("data-admin-focus-site") || "";
        STATE.adminFocusedSiteId = (STATE.adminFocusedSiteId === sid) ? "" : sid;
        renderAdminOverview();
      };
      card.addEventListener("click", e => {
        if (e.target.closest("[data-admin-edit-cap]")) return;
        toggleFocus();
      });
      card.addEventListener("keydown", e => {
        if (e.key === "Enter" || e.key === " ") {
          if (e.target.closest("[data-admin-edit-cap]")) return;
          e.preventDefault();
          toggleFocus();
        }
      });
    });
    document.getElementById("btn-admin-clear-focus")?.addEventListener("click", () => {
      STATE.adminFocusedSiteId = "";
      renderAdminOverview();
    });
    main.querySelectorAll("[data-admin-14d-mode]").forEach(btn => {
      btn.addEventListener("click", () => {
        STATE.admin14dAggMode = btn.getAttribute("data-admin-14d-mode") || "sum";
        renderAdminOverview();
      });
    });
    main.querySelectorAll("[data-admin-14d-range]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const rk = btn.getAttribute("data-admin-14d-range") || "";
        if (!rk) {
          STATE.admin14dQuickRange = "";
          STATE.admin14dOverrideBoard = null;
          renderAdminOverview();
          return;
        }
        STATE.admin14dQuickRange = rk;
        const secEl = document.getElementById("admin-14d-board-section");
        if (secEl) secEl.classList.add("is-stale-loading");
        const reqId = ++STATE._overviewReqSeq;
        try {
          const resp = await api(`/api/admin/overview-14d-board?range_key=${encodeURIComponent(rk)}`);
          if (STATE._overviewReqSeq !== reqId || STATE.activeTab !== "overview") return;
          STATE.admin14dOverrideBoard = resp;
          renderAdminOverview();
        } catch (err) {
          if (secEl) secEl.classList.remove("is-stale-loading");
          toast("切换 14 维看板日期失败：" + err.message);
        }
      });
    });
    main.querySelectorAll("[data-admin-jump]").forEach(btn => {
      btn.addEventListener("click", () => switchTab(btn.getAttribute("data-admin-jump")));
    });
    main.querySelectorAll("[data-admin-edit-cap]").forEach(btn => {
      btn.addEventListener("click", e => {
        e.stopPropagation();
        const sid = btn.getAttribute("data-admin-edit-cap");
        const sObj = (STATE.wb?.sites || []).find(x => x.site_id === sid);
        if (sObj) openAdminBudgetCapModal(sObj, () => renderAdminOverview());
      });
    });
    bindInteractiveChartLayer(main);
    bindMarkAccountDeadButtons(main);
  }

  function renderDeadAccountResurrectionsHtml(resList, isAdminView = false) {
    const list = Array.isArray(resList) ? resList : [];
    if (!list.length) return "";
    const jumpAttr = isAdminView ? 'data-admin-jump="creatives_sku"' : 'data-go-tab="creative_lab"';
    const jumpLabel = isAdminView ? "去双榜赛马库查看原图 →" : "去【素材解析与改优】改底色重拍 →";
    return `
      <details class="proposal-box small" style="margin-top:8px;">
        <summary style="cursor:pointer; font-weight:700; display:flex; align-items:center; justify-content:space-between;">
          <span>🧬 死户遗珠翻拍提取建议（检出 ${list.length} 枚不可操作账户历史真赢家 · 严禁登录原死户操作）</span>
          <span class="pill-ok">仅提取视觉文案 · 新户绑 Cxxxx 重测</span>
        </summary>
        <div style="display:flex; flex-direction:column; gap:8px; margin-top:10px;">
          ${list.map(it => `
            <div class="recessed-box" style="display:flex; flex-direction:column; gap:5px;">
              <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                <div>
                  <span class="pill-tag">死户遗珠</span>
                  <strong>${esc(it.ad_name || it.global_cr_id || it.campaign_name)}</strong>
                  ${it.global_cr_id ? `<span class="mono muted">(${esc(it.global_cr_id)})</span>` : ""}
                </div>
                <span class="mono muted">原户 ${esc(it.ad_account_id)} (${esc(it.account_status_cn || it.account_status)}) · 历史 $${Number(it.realized_cpa_usd || 0).toFixed(2)} CPA / ${it.paid_orders_cnt} 单</span>
              </div>
              <div style="line-height:1.6;">${esc(it.resurrection_copy_cn)}</div>
              <div>
                <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" ${jumpAttr}>${jumpLabel}</button>
              </div>
            </div>
          `).join("")}
        </div>
      </details>
    `;
  }

  function bindMarkAccountDeadButtons(container) {
    container.querySelectorAll("[data-mark-acct-dead]").forEach(btn => {
      btn.addEventListener("click", async e => {
        e.stopPropagation();
        const rawAcc = String(btn.dataset.markAcctDead || "").split("/")[0].trim();
        if (!rawAcc || rawAcc === "-") return;
        const targetSt = btn.dataset.nextStatus || "BANNED";
        const markLeg = btn.dataset.markLegacy === "1";
        const sidHint = btn.dataset.siteId || "";
        btn.disabled = true;
        try {
          const res = await api(`/api/ad-accounts/${encodeURIComponent(rawAcc)}/status`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              account_status: targetSt,
              site_id: sidHint || undefined,
              mark_legacy_unbound: markLeg,
              status_reason: targetSt === "ACTIVE" ? "恢复正常在投可操作状态" : "一键标记封户/历史停用死户",
            }),
          });
          await refreshWorkbenchData();
          if (STATE.user?.role === "BUYER" || STATE.previewUserId) {
            const q = STATE.previewUserId ? `&preview_user_id=${encodeURIComponent(STATE.previewUserId)}` : "";
            const qCustom = (STATE.cockpitRange === "custom" && STATE.cockpitStartDate)
              ? `&start_date=${encodeURIComponent(STATE.cockpitStartDate)}&end_date=${encodeURIComponent(STATE.cockpitEndDate || STATE.cockpitStartDate)}`
              : "";
            STATE.cockpit = await api(`/api/me/cockpit?range=${encodeURIComponent(STATE.cockpitRange || "7d_pt")}${qCustom}${q}`);
            STATE.cockpitPeriodBoard = STATE.cockpit?.period_board || null;
          }
          if (STATE.user?.role === "ADMIN" && STATE.activeTab === "overview") {
            const admRk = STATE.adminRangeKey || `${STATE.adminChartDays || 14}d_pt`;
            STATE.adminCharts = await api(`/api/admin/overview-charts?range_key=${encodeURIComponent(admRk)}&days=${STATE.adminChartDays || 14}`);
          }
          const exMsg = res.exempted_commitments_count > 0 ? `，并自动豁免 ${res.exempted_commitments_count} 项关联待办考核` : "";
          toast(`账户【${rawAcc}】已更新为「${res.account_status_cn}」${exMsg}`);
          renderActiveTab();
        } catch (err) {
          btn.disabled = false;
          toast("更新账户状态失败：" + err.message);
        }
      });
    });
  }

  // =========================================================================
  // BUYER TAB 1: 我的个人数据看板（6 区段 + 原型 2 视觉结构）
  // =========================================================================
  // =========================================================================
  // V4 SHARED HELPERS: AI Content Feedback (LIKE/DISLIKE), Admin Dual-Layer Budget Cap Modal & Cockpit AI Chat
  // =========================================================================
  function renderAiFeedbackBarHtml(targetType, targetRefId, siteId = "") {
    const tType = String(targetType || "COCKPIT_ADVICE").toUpperCase();
    const tRef = String(targetRefId || "").trim();
    if (!tRef) return "";
    const key = `${tType}::${tRef}`;
    const saved = (STATE.cockpitFeedbackMap || {})[key] || {};
    const curRating = String(saved.rating || "").toUpperCase();
    const commentTxt = String(saved.comment_text || "").trim();
    return `
      <div class="ai-feedback-bar" data-fb-wrap="${esc(key)}" data-fb-type="${esc(tType)}" data-fb-ref="${esc(tRef)}" data-fb-site="${esc(siteId || "")}">
        <button type="button" class="ai-fb-btn ${curRating === "LIKE" ? "is-liked" : ""}" data-ai-fb-btn="LIKE" title="觉得这条 AI 分析/建议有帮助">👍 喜欢</button>
        <button type="button" class="ai-fb-btn ${curRating === "DISLIKE" ? "is-disliked" : ""}" data-ai-fb-btn="DISLIKE" title="觉得不准或无用（可附简短备注）">👎 不喜欢</button>
        ${commentTxt ? `<span class="small muted" data-fb-comment-lbl>备注：${esc(_shortText(commentTxt, 24))}</span>` : `<span class="small muted" data-fb-comment-lbl></span>`}
      </div>
    `;
  }

  function bindAiFeedbackEvents(root) {
    if (!root) return;
    root.querySelectorAll("[data-fb-wrap]").forEach(wrap => {
      wrap.querySelectorAll("[data-ai-fb-btn]").forEach(btn => {
        btn.addEventListener("click", async () => {
          const want = btn.dataset.aiFbBtn;
          const tType = wrap.dataset.fbType;
          const tRef = wrap.dataset.fbRef;
          const sid = wrap.dataset.fbSite || "";
          const key = `${tType}::${tRef}`;
          const prev = (STATE.cockpitFeedbackMap || {})[key] || {};
          const nextRating = prev.rating === want ? "NONE" : want;
          let commentText = "";
          if (nextRating === "DISLIKE") {
            const input = window.prompt("可选：简短说明为什么不喜欢这条 AI 输出（直接确定可跳过）", prev.comment_text || "");
            if (input === null) return;
            commentText = String(input || "").trim();
          }
          try {
            const res = await api("/api/ai/feedback", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                site_id: sid || null,
                target_type: tType,
                target_ref_id: tRef,
                rating: nextRating,
                comment_text: commentText,
              }),
            });
            STATE.cockpitFeedbackMap = STATE.cockpitFeedbackMap || {};
            if (res.rating === "NONE") {
              delete STATE.cockpitFeedbackMap[key];
            } else {
              STATE.cockpitFeedbackMap[key] = { rating: res.rating, comment_text: res.comment_text || "" };
            }
            const likeBtn = wrap.querySelector('[data-ai-fb-btn="LIKE"]');
            const disBtn = wrap.querySelector('[data-ai-fb-btn="DISLIKE"]');
            const cLbl = wrap.querySelector("[data-fb-comment-lbl]");
            if (likeBtn) likeBtn.classList.toggle("is-liked", res.rating === "LIKE");
            if (disBtn) disBtn.classList.toggle("is-disliked", res.rating === "DISLIKE");
            if (cLbl) cLbl.textContent = res.comment_text ? `备注：${_shortText(res.comment_text, 24)}` : "";
            toast(res.rating === "LIKE" ? "已记录：喜欢 👍" : (res.rating === "DISLIKE" ? "已记录：不喜欢 👎（用于持续校准 AI 输出）" : "已取消评价"));
          } catch (err) {
            toast("反馈提交失败：" + err.message);
          }
        });
      });
    });
  }

  function openAdminBudgetCapModal(siteObj, onUpdated = null) {
    if (!siteObj || STATE.user?.role !== "ADMIN") return;
    const sid = siteObj.site_id;
    const defCap = Number(siteObj.default_daily_budget_cap_usd ?? siteObj.daily_budget_cap_usd ?? 250);
    const ovCap = siteObj.admin_override_budget_cap_usd != null ? Number(siteObj.admin_override_budget_cap_usd) : null;
    const effCap = Number(siteObj.effective_budget_cap_usd ?? (ovCap != null ? ovCap : defCap));

    openModal(`✏️ 修改子站预算上限 · ${siteObj.site_display_name || sid}`, `
      <form id="form-admin-budget-cap" style="display:flex; flex-direction:column; gap:12px;">
        <div class="recessed-box small" style="display:flex; flex-direction:column; gap:4px;">
          <div><strong>默认预算上限：</strong>USD ${defCap}</div>
          <div><strong>当前主管核定上限：</strong>${ovCap != null ? `USD ${ovCap}` : "未设置（回退默认上限）"}</div>
          <div><strong>当前生效上限：</strong><strong style="color:var(--primary);">USD ${effCap}</strong></div>
        </div>
        <div class="form-grid">
          <div class="field">
            <label>主管修改的预算上限 (USD，留空即清除覆盖)</label>
            <input class="input mono" type="number" step="10" min="10" max="50000" name="admin_override_budget_cap_usd" value="${ovCap != null ? ovCap : ""}" placeholder="例如：320">
          </div>
          <div class="field">
            <label>默认预算上限 (USD，一般无需改)</label>
            <input class="input mono" type="number" step="10" min="10" max="50000" name="default_daily_budget_cap_usd" value="${defCap}">
          </div>
        </div>
        <div class="small muted">保存后将立即失效该站今日缓存方案并按新上限重算今日 AI 推荐预算（硬锁：总推荐额 ≤ 生效上限）。</div>
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <button type="button" id="btn-reset-budget-override" class="lumi-btn lumi-btn--small">恢复默认上限</button>
          <div class="chip-row">
            <button type="button" id="btn-cancel-budget-cap" class="lumi-btn lumi-btn--small">取消</button>
            <button type="submit" class="lumi-btn lumi-btn--accent">保存并立即重算方案</button>
          </div>
        </div>
      </form>
    `);

    document.getElementById("btn-cancel-budget-cap")?.addEventListener("click", closeModal);

    const submitCap = async (payload) => {
      try {
        const res = await api(`/api/admin/sites/${encodeURIComponent(sid)}/budget-cap`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        closeModal();
        await refreshWorkbenchData();
        const nextEff = res.site?.effective_budget_cap_usd ?? effCap;
        toast(`✅ ${sid} 生效预算上限已更新为 USD ${nextEff}，今日投法已联动重算`);
        if (typeof onUpdated === "function") onUpdated(res);
      } catch (err) {
        toast("更新预算上限失败：" + err.message);
      }
    };

    document.getElementById("btn-reset-budget-override")?.addEventListener("click", () => {
      submitCap({ reset_override: true });
    });

    document.getElementById("form-admin-budget-cap")?.addEventListener("submit", e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const rawOv = String(fd.get("admin_override_budget_cap_usd") || "").trim();
      const rawDef = String(fd.get("default_daily_budget_cap_usd") || "").trim();
      const payload = {};
      if (rawOv) payload.admin_override_budget_cap_usd = Number(rawOv);
      else payload.reset_override = true;
      if (rawDef) payload.default_daily_budget_cap_usd = Number(rawDef);
      submitCap(payload);
    });
  }

  function renderMetricTooltipHtml(labelCn, formulaCn, tooltipCn) {
    return `
      <span class="metric-tip-wrap" tabindex="0">
        <span class="metric-tip-icon" aria-label="指标说明">?</span>
        <span class="metric-tip-pop">
          <strong>${esc(labelCn)}</strong>
          ${formulaCn ? `<div class="tip-formula">口径：${esc(formulaCn)}</div>` : ""}
          <div>${esc(tooltipCn || "")}</div>
        </span>
      </span>
    `;
  }

  function _detachActiveCockpitStream() {
    if (STATE.cockpitStreamAbort) {
      try { STATE.cockpitStreamAbort.abort(); } catch (_) {}
      STATE.cockpitStreamAbort = null;
    }
  }

  function _saveCockpitChatSessId(sid) {
    try {
      if (!STATE.user?.user_id) return;
      const k = `adbrain_cockpit_chat_sess_${STATE.user.user_id}`;
      if (sid) localStorage.setItem(k, sid);
      else localStorage.removeItem(k);
    } catch (_) {}
  }

  async function attachLiveCockpitChatStream(sessionId) {
    if (!sessionId) return;
    _detachActiveCockpitStream();
    const ac = new AbortController();
    STATE.cockpitStreamAbort = ac;
    try {
      const res = await fetch(`/api/review/sessions/${encodeURIComponent(sessionId)}/stream`, {
        method: "GET",
        credentials: "same-origin",
        signal: ac.signal,
      });
      if (!res.ok || !res.body) return;
      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buf = "";
      let accMd = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const block of parts) {
          const line = block.trim();
          if (!line.startsWith("data: ")) continue;
          let evt = null;
          try { evt = JSON.parse(line.slice(6)); } catch (_) { continue; }
          if (!evt) continue;
          if (evt.type === "snapshot") {
            accMd = evt.accumulated_md || "";
            const stEl = document.getElementById("cockpit-live-stage");
            if (stEl && evt.stage_cn) stEl.textContent = evt.stage_cn;
            const mdBox = document.getElementById("cockpit-live-md");
            if (mdBox && accMd) mdBox.innerHTML = renderSimpleMd(accMd);
          } else if (evt.type === "delta") {
            accMd += evt.text || "";
            const mdBox = document.getElementById("cockpit-live-md");
            const streamEl = document.getElementById("cockpit-ai-chat-stream");
            if (mdBox) {
              const stickBottom = _isNearScrollBottom(streamEl);
              mdBox.innerHTML = renderSimpleMd(accMd);
              if (streamEl && stickBottom) streamEl.scrollTop = streamEl.scrollHeight;
            }
          } else if (evt.type === "done" && evt.session) {
            STATE.cockpitChatSession = evt.session;
            _saveCockpitChatSessId(evt.session.session_id);
          }
        }
      }
      if (STATE.activeTab === "my_cockpit" && STATE.cockpitChatSession?.session_id === sessionId) {
        const beforeEl = document.getElementById("cockpit-ai-chat-stream");
        const prevTop = beforeEl ? beforeEl.scrollTop : null;
        const stickBottom = _isNearScrollBottom(beforeEl);
        renderBuyerCockpit();
        const afterEl = document.getElementById("cockpit-ai-chat-stream");
        if (afterEl) {
          afterEl.scrollTop = stickBottom ? afterEl.scrollHeight : (prevTop ?? 0);
        }
      }
    } catch (err) {
      if (err && err.name === "AbortError") return;
    } finally {
      if (STATE.cockpitStreamAbort === ac) STATE.cockpitStreamAbort = null;
    }
  }

  async function runCockpitEmbeddedChatTurn(question, siteId) {
    const q = String(question || "").trim();
    if (!q) return;
    _detachActiveCockpitStream();
    const ac = new AbortController();
    STATE.cockpitStreamAbort = ac;
    const streamEl = document.getElementById("cockpit-ai-chat-stream");
    const askInput = document.querySelector('#form-cockpit-chat input[name="question"]');
    const submitBtn = document.querySelector('#form-cockpit-chat button[type="submit"]');

    // Build compact context prefix from active 14-dim period board so AI directly references live metrics
    const pb = STATE.cockpit?.period_board || STATE.cockpitPeriodBoard;
    let contextNote = "";
    if (pb && pb.summary) {
      const s = pb.summary;
      const mMap = {};
      (pb.metrics_14d || []).forEach(m => { mMap[m.key] = m.value; });
      contextNote = `[当前个人数据看板上下文：${pb.period_label_cn || ""} (${pb.window_pt || ""}) | 花费=${mMap.amount_spent || "-"}, 购买=${mMap.purchases || "-"}, CPA=${mMap.cost_per_purchase || "-"} (预警线 $${s.warning_line_cpa_usd || 0}), 实付销售额=$${s.gross_sales_usd || 0}, ROI=${s.gross_roi != null ? s.gross_roi + "x" : "—"}, LPV=${mMap.landing_page_views || "-"}, ATC=${mMap.adds_to_cart || "-"}, IC=${mMap.checkouts_initiated || "-"}, CTR(link)=${mMap.unique_outbound_ctr || "-"}, CPM=${mMap.cpm || "-"}, Frequency=${mMap.frequency || "-"}]\n用户问题：`;
    }

    if (streamEl) {
      const emptyBox = streamEl.querySelector(".cockpit-chat-empty");
      if (emptyBox) emptyBox.remove();
      const uDiv = document.createElement("div");
      uDiv.className = "msg-user";
      uDiv.textContent = q;
      streamEl.appendChild(uDiv);

      const aiDiv = document.createElement("div");
      aiDiv.className = "msg-ai";
      aiDiv.innerHTML = `
        <div class="ai-live-status" style="display:flex; align-items:center; gap:8px;">
          <span class="ai-orbit-spinner" style="width:16px; height:16px;"></span>
          <span id="cockpit-live-stage">正在挂载 14 维看板数据与实付订单流式分析中…</span>
        </div>
        <div id="cockpit-live-md" style="margin-top:6px;"></div>
      `;
      streamEl.appendChild(aiDiv);
      streamEl.scrollTop = streamEl.scrollHeight;
    }
    if (askInput) askInput.value = "";
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "分析中…";
    }

    try {
      const useSessionId = STATE.cockpitChatSession ? STATE.cockpitChatSession.session_id : null;
      let chatDays = 7;
      if (STATE.cockpitRange === "month_pt") {
        chatDays = 30;
      } else if (STATE.cockpitRange === "today_pt") {
        chatDays = 1;
      } else if (STATE.cockpitRange === "yesterday_pt") {
        chatDays = 2;
      } else if (STATE.cockpitRange === "custom" && STATE.cockpitStartDate) {
        const sMs = Date.parse(STATE.cockpitStartDate);
        const eMs = Date.parse(STATE.cockpitEndDate || STATE.cockpitStartDate);
        if (Number.isFinite(sMs) && Number.isFinite(eMs)) {
          chatDays = Math.max(1, Math.min(90, Math.round(Math.abs(eMs - sMs) / 86400000) + 1));
        }
      }
      const payload = {
        session_id: useSessionId,
        question: useSessionId ? q : (contextNote + q),
        days: chatDays,
        mode: "fast",
        ...(siteId ? { site_ids: [siteId] } : {}),
      };
      const res = await fetch("/api/review/stream", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: ac.signal,
      });
      if (!res.ok || !res.body) throw new Error(`流式对话失败 (${res.status})`);
      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buf = "";
      let accMd = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const block of parts) {
          const line = block.trim();
          if (!line.startsWith("data: ")) continue;
          let evt = null;
          try { evt = JSON.parse(line.slice(6)); } catch (_) { continue; }
          if (!evt) continue;
          if (evt.type === "session_created" && evt.session) {
            STATE.cockpitChatSession = evt.session;
            _saveCockpitChatSessId(evt.session.session_id);
          } else if (evt.type === "delta") {
            accMd += evt.text || "";
            const mdBox = document.getElementById("cockpit-live-md");
            if (mdBox) {
              const stickBottom = _isNearScrollBottom(streamEl);
              mdBox.innerHTML = renderSimpleMd(accMd);
              if (streamEl && stickBottom) streamEl.scrollTop = streamEl.scrollHeight;
            }
          } else if (evt.type === "error") {
            throw new Error(evt.detail || "AI 对话中断");
          } else if (evt.type === "done" && evt.session) {
            STATE.cockpitChatSession = evt.session;
            _saveCockpitChatSessId(evt.session.session_id);
          }
        }
      }
      if (STATE.activeTab === "my_cockpit") {
        const beforeEl = document.getElementById("cockpit-ai-chat-stream");
        const prevTop = beforeEl ? beforeEl.scrollTop : null;
        const stickBottom = _isNearScrollBottom(beforeEl);
        renderBuyerCockpit();
        const afterEl = document.getElementById("cockpit-ai-chat-stream");
        if (afterEl) {
          afterEl.scrollTop = stickBottom ? afterEl.scrollHeight : (prevTop ?? 0);
        }
      }
    } catch (err) {
      if (err && err.name === "AbortError") return;
      toast("AI 数据分析失败：" + err.message);
      if (STATE.activeTab === "my_cockpit") renderBuyerCockpit();
    } finally {
      if (STATE.cockpitStreamAbort === ac) STATE.cockpitStreamAbort = null;
    }
  }

  function renderBuyerCockpit() {
    const main = document.getElementById("app-main");
    const cp = STATE.cockpit;
    if (!cp) return;
    hideChartTooltip();
    const h = cp.header || {};
    const sitesStr = (h.sites || []).map(s => s.site_display_name).join(" / ") || "暂未绑定站点";
    const defaultCockpitSid = (h.sites && h.sites[0] && h.sites[0].site_id) || STATE.wb?.selected_site_id || STATE.wb?.sites?.[0]?.site_id || "";
    const warningLineUsd = Number(h.warning_line_cpa_usd ?? h.breakeven_cpa_usd ?? cp.cpa_trend?.warning_line_cpa_usd ?? cp.cpa_trend?.breakeven_cpa_usd ?? 117);
    const activeBuyerSites = Array.isArray(h.sites) ? h.sites : [];
    const totalBuyerCap = activeBuyerSites.reduce((acc, s) => acc + Number(s.effective_budget_cap_usd ?? s.daily_budget_cap_usd ?? 0), 0);

    // Interactive SVG Trend Chart (Dub/Kargul Capped CPA Bars vs 预警线 + Spend-Only Day Stubs + Crosshair + Glass Tooltip)
    const pts = cp.cpa_trend?.points || [];
    const be = warningLineUsd;
    const rawMaxY = Math.max(be * 1.35, ...pts.map(p => Number(p.cpa_usd || 0)), 140);
    const cpaScale = niceTicks(rawMaxY, 4);
    const maxY = cpaScale.max;
    const w = 560, ht = 236, xL = 48, xR = 542, yT = 28, yB = 202;
    const plotW = xR - xL;
    const plotH = yB - yT;
    const yPos = v => yT + plotH * (1 - Math.min(maxY, Math.max(0, Number(v || 0))) / maxY);
    const beY = yPos(be);
    const colStepCpa = pts.length ? (plotW / pts.length) : plotW;
    const xCenterCpa = i => xL + colStepCpa * (i + 0.5);
    const validPts = pts.map((p, i) => ({
      ...p,
      x: xCenterCpa(i),
      y: p.cpa_usd != null ? yPos(p.cpa_usd) : null,
    }));
    const pricedPts = validPts.filter(p => p.y != null);
    const totalTrendOrders = pts.reduce((acc, p) => acc + Number(p.paid_orders || 0), 0);
    const poly = pricedPts.length > 1
      ? pricedPts.map(p => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ")
      : "";
    const gridCpa = cpaScale.ticks.map(tk => {
      const yy = yPos(tk).toFixed(1);
      return `
        <line x1="${xL}" y1="${yy}" x2="${xR}" y2="${yy}" stroke="var(--chart-grid)" stroke-dasharray="${tk === 0 ? "" : "3 3"}"/>
        <text x="${xL - 8}" y="${(Number(yy) + 3.5).toFixed(1)}" text-anchor="end" font-size="10.5" fill="var(--chart-axis)" class="mono">${esc(fmtCompactUsd(tk))}</text>
      `;
    }).join("");
    const barWCpa = Math.max(10, Math.min(34, colStepCpa * 0.56));
    const cpaBarsSvg = validPts.map(p => {
      const cx = p.x;
      if (p.y != null) {
        const isOver = p.status === "above_be" || Number(p.cpa_usd || 0) > be;
        const barH = Math.max(6, yB - p.y);
        const fillCol = isOver ? "var(--signal-err)" : "var(--signal-ok)";
        const pillY = Math.max(18, p.y - 7);
        const pillX = Math.max(xL + 28, Math.min(xR - 28, cx));
        return `
          <rect x="${(cx - barWCpa / 2).toFixed(1)}" y="${p.y.toFixed(1)}" width="${barWCpa.toFixed(1)}" height="${barH.toFixed(1)}" rx="5" fill="${fillCol}" fill-opacity="0.24"/>
          <rect x="${(cx - barWCpa / 2).toFixed(1)}" y="${p.y.toFixed(1)}" width="${barWCpa.toFixed(1)}" height="3.5" rx="1.8" fill="${fillCol}"/>
          <circle cx="${cx.toFixed(1)}" cy="${p.y.toFixed(1)}" r="3.6" fill="${fillCol}" stroke="var(--bg-panel)" stroke-width="1.5"/>
          <g transform="translate(${pillX.toFixed(1)}, ${pillY.toFixed(1)})">
            <rect x="-26" y="-15" width="52" height="15" rx="4" fill="${isOver ? "#E11D48" : "#059669"}"/>
            <text x="0" y="-4" text-anchor="middle" font-size="9.5" font-weight="700" fill="#FFFFFF" class="mono">$${Math.round(Number(p.cpa_usd || 0))}</text>
          </g>
        `;
      }
      if (Number(p.spend_usd || 0) > 0) {
        return `
          <rect x="${(cx - barWCpa / 2).toFixed(1)}" y="${(yB - 14).toFixed(1)}" width="${barWCpa.toFixed(1)}" height="14" rx="4" fill="rgba(217, 119, 6, 0.22)" stroke="rgba(217, 119, 6, 0.55)" stroke-dasharray="3 2"/>
          <text x="${cx.toFixed(1)}" y="${(yB - 18).toFixed(1)}" text-anchor="middle" font-size="9" fill="var(--text-muted)" class="mono">0单</text>
        `;
      }
      return `<circle cx="${cx.toFixed(1)}" cy="${(yB - 4).toFixed(1)}" r="2.6" fill="var(--text-faint)"/>`;
    }).join("");
    const hitColsCpa = validPts.map((p, i) => {
      const rx = xL + i * colStepCpa;
      const isAbove = p.cpa_usd != null && p.cpa_usd > be;
      const tipHtml = `
        <div class="chart-tip-head"><span>${esc(p.date_pt)} 美西 PT</span><span>${p.cpa_usd != null ? (isAbove ? "高于预警线" : "健康达标") : (Number(p.spend_usd || 0) > 0 ? "有花费未出单" : "无投放")}</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">单均成本</span><span class="chart-tip-v">${p.cpa_usd != null ? "$" + Number(p.cpa_usd).toFixed(2) : "—"}</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">预警线参考</span><span class="chart-tip-v">$${fmtUsd(be)}</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">当日花费 / 实付</span><span class="chart-tip-v">$${fmtUsd(p.spend_usd)} · ${p.paid_orders || 0} 单</span></div>
      `;
      return `<rect class="chart-hit-col" x="${rx.toFixed(1)}" y="${yT}" width="${Math.max(10, colStepCpa).toFixed(1)}" height="${plotH}" data-crosshair-id="buyer-cpa-ch" data-crosshair-x="${p.x.toFixed(1)}" data-chart-tip="${esc(tipHtml)}"/>`;
    }).join("");
    const xModCpa = Math.max(1, Math.ceil(validPts.length / 7));
    const xLbls = validPts.map((p, i) => (i === 0 || i === validPts.length - 1 || i % xModCpa === 0)
      ? `<text x="${p.x.toFixed(1)}" y="${ht - 10}" text-anchor="middle" font-size="10.5" fill="var(--chart-axis)" class="mono">${esc(p.label)}</text>`
      : "").join("");

    // 4-Step Clean Vibrant Vertical Funnel Canvas (Parity with Admin Chart 3)
    const fBuyerSteps = cp.four_step_funnel || [];
    const weakBuyerStep = fBuyerSteps.find(f => f.is_weakest) || null;
    const maxBuyerF = Math.max(0, ...fBuyerSteps.map(f => Number(f?.count || 0)));
    const funnelHtml = fBuyerSteps.map((f, idx) => {
      const cntNum = f.count != null ? Number(f.count) : 0;
      const hPct = cntNum <= 0
        ? 0
        : (idx === 0 ? 100 : Math.max(14, Math.min(96, Math.round((Math.log10(cntNum + 1) / Math.log10(Math.max(2, maxBuyerF) + 1)) * 96))));
      const isWeak = Boolean(f.is_weakest);
      const isWin = idx === fBuyerSteps.length - 1 && cntNum > 0 && !isWeak;
      const barCls = cntNum <= 0 ? "is-zero" : (isWeak ? "is-weak" : (isWin ? "is-ok" : "is-blue"));
      const shortTitle = String(f.title_cn || "").replace(/^\d+\.\s*/, "");
      const tipHtml = `
        <div class="chart-tip-head"><span>${idx + 1}. ${esc(shortTitle)}</span><span>${esc(f.rate_label_cn || "—")}</span></div>
        <div class="chart-tip-row"><span class="chart-tip-k">实测体量</span><span class="chart-tip-v">${f.count != null ? `${cntNum.toLocaleString()} ${esc(f.unit_cn || "")}` : "—"}</span></div>
        ${f.detail_cn ? `<div class="small" style="color:#CBD5E1; margin-top:4px; line-height:1.45;">${esc(f.detail_cn)}</div>` : ""}
      `;
      return `
        <div class="viz-cf-col ${isWeak ? "is-weak" : ""}" data-chart-tip="${esc(tipHtml)}">
          <div class="viz-cf-head">
            <span class="viz-cf-lbl">${idx + 1}. ${esc(shortTitle)}</span>
            <strong class="mono viz-cf-num">${f.count != null ? (cntNum >= 10000 ? (cntNum / 1000).toFixed(1) + "k" : cntNum.toLocaleString()) : "—"}${f.count != null && f.unit_cn ? `<span style="font-size:11px;font-weight:500;color:var(--text-muted);margin-left:2px;">${esc(f.unit_cn)}</span>` : ""}</strong>
          </div>
          <div class="viz-cf-plot">
            <div class="viz-cf-bar ${barCls}" style="height:${hPct}%;"></div>
          </div>
          <div class="viz-cf-foot mono">
            <span class="${isWeak ? "pill-err" : (isWin ? "pill-ok" : "pill-muted")}" style="font-size:10px;padding:1px 7px;">${esc(f.rate_label_cn || "暂未统计")}</span>
            ${f.detail_cn ? `<span class="viz-cf-detail" title="${esc(f.detail_cn)}">${esc(f.detail_cn)}</span>` : `<span class="viz-cf-cost">${isWeak ? "掉人最多" : "正常流转"}</span>`}
          </div>
        </div>
      `;
    }).join("");

    // =========================================================================
    // RED BOX 2: 14 维标准广告指标看板（4 列阶段彩色矩阵 · 与主管页同源）
    // =========================================================================
    const pb = STATE.cockpit?.period_board || STATE.cockpitPeriodBoard;
    const m14 = pb?.metrics_14d || [];
    const drillRows = pb?.drilldown_rows || pb?.rows || [];
    const maxDrillSpend = Math.max(1, ...drillRows.map(d => Number(d.spend_usd || 0)));
    const pbSummary = pb?.summary || {};
    const periodBoardHtml = pb ? (() => {
      const byKeyB = {};
      m14.forEach(m => { if (m && m.key) byKeyB[m.key] = m; });
      const stagesB = [
        { title: "① 流量竞价与触达", badge: "曝光层", color: "#3B82F6", keys: ["amount_spent", "cpm", "frequency", "quality_ranking"] },
        { title: "② 外链点击与落地页", badge: "进站层", color: "#0EA5E9", keys: ["outbound_clicks", "unique_outbound_ctr", "cost_per_outbound_click", "landing_page_views"] },
        { title: "③ 站内加购与结账意向", badge: "互动层", color: "#8B5CF6", keys: ["adds_to_cart", "checkouts_initiated", "conversion_rate_ranking"] },
        { title: "④ 实付转化与回报效率", badge: "成交层", color: "#10B981", keys: ["purchases", "cost_per_purchase", "purchase_roas"] },
      ];
      const usedB = new Set(stagesB.flatMap(st => st.keys));
      const extraB = m14.filter(m => m && m.key && !usedB.has(m.key));
      if (extraB.length) stagesB[3].keys = [...stagesB[3].keys, ...extraB.map(m => m.key)];
      const trimLblB = lbl => {
        const s = String(lbl || "").trim();
        const m = s.match(/（([^）]+)）/);
        return m ? m[1] : s;
      };
      return `
      <div class="row-between small muted" style="margin:0 0 8px; flex-wrap:wrap; gap:6px;">
        <span>统计窗口（美西 UTC-8）：<strong class="mono" style="color:var(--text-primary);">${esc(pb.window_pt || "-")}</strong> · 实付销售额 <strong class="mono" style="color:var(--signal-ok);">$${fmtUsd(pbSummary.gross_sales_usd)}</strong> · Gross ROI <strong class="mono" style="color:var(--text-primary);">${pbSummary.gross_roi != null ? pbSummary.gross_roi + "x" : "—"}</strong> · 预警线 <strong class="mono">$${fmtUsd(pbSummary.warning_line_cpa_usd || warningLineUsd)}</strong></span>
        <span>悬停指标旁 <strong>?</strong> 查看口径与控盘防坑提示</span>
      </div>
      <div class="viz-m14-clean-4col">
        ${stagesB.map(st => `
          <div class="viz-m14-clean-card" style="--st-accent:${st.color};">
            <div class="viz-m14-clean-hd">
              <strong style="font-size:12.5px;color:var(--text-primary);display:inline-flex;align-items:center;gap:6px;">
                <span style="width:7px;height:7px;border-radius:2px;background:${st.color};flex-shrink:0;"></span>${esc(st.title)}
              </strong>
              <span class="pill-muted" style="font-size:10px;padding:1px 6px;">${esc(st.badge)}</span>
            </div>
            <div class="viz-m14-clean-rows">
              ${st.keys.map(k => byKeyB[k]).filter(Boolean).map(m => {
                const isAlert = Boolean(m.is_over_warning_line || m.is_alert);
                const shortCn = trimLblB(m.label_cn);
                return `
                  <div class="viz-m14-clean-kv ${isAlert ? "is-alert" : ""}" data-metric-key="${esc(m.key)}" title="${esc(m.sub_text || m.label_cn || "")}">
                    <div style="min-width:0;flex:1;">
                      <span class="viz-m14-k">
                        <span>${esc(shortCn)}</span>
                        ${renderMetricTooltipHtml(m.label_cn, m.formula_cn, m.tooltip_cn)}
                      </span>
                      ${m.sub_text ? `<div class="viz-m14-subline">${esc(m.sub_text)}</div>` : ""}
                    </div>
                    <strong class="mono viz-m14-v ${m.is_over_warning_line ? "cpa-alert-red" : ""}" style="color:${isAlert ? "var(--signal-err)" : "var(--text-primary)"};">${esc(m.value)}</strong>
                  </div>
                `;
              }).join("")}
            </div>
          </div>
        `).join("")}
      </div>
      ${drillRows.length ? `
        <details style="margin-top:10px; padding-top:8px; border-top:1px solid var(--border-subtle);">
          <summary class="small" style="cursor:pointer; font-weight:600; color:var(--signal-brand);">展开区间广告明细下钻（共 ${drillRows.length} 条 · 仅聚合 DAILY_CANONICAL）▾</summary>
          <div class="table-wrap" style="margin-top:8px; max-height:360px;">
            <table class="data-table">
              <thead>
                <tr>
                  <th>广告 / 账户</th>
                  <th class="num-col" title="选定区间花费">花费</th>
                  <th class="num-col" title="面板回传购买数">购买</th>
                  <th class="num-col" title="单次购买成本（超预警线红色高亮）">CPA</th>
                  <th class="num-col" title="广告花费回报率">ROAS</th>
                  <th class="num-col" title="出站点击 / 落地页浏览 (加载率)">出站 / LPV</th>
                  <th class="num-col" title="加购 / 结账">ATC / IC</th>
                  <th class="num-col" title="链接点击率 CTR (link) / 出站单价 CPC">CTR / CPC</th>
                  <th class="num-col" title="千次展示成本 / 频次">CPM / Freq</th>
                  <th>质量 / 转化排名</th>
                </tr>
              </thead>
              <tbody>
                ${drillRows.slice(0, 20).map(dr => {
                  const spVal = Number(dr.spend_usd || 0);
                  const spPct = Math.max(4, Math.round((spVal / maxDrillSpend) * 100));
                  return `
                    <tr>
                      <td class="small">
                        <div><strong>${esc(dr.ad_name || dr.campaign_name)}</strong></div>
                        <div class="muted mono" translate="no">${esc(dr.ad_account_id)} · ${esc(dr.global_cr_id || "未绑码")} · ${esc(dr.country_code)}</div>
                      </td>
                      <td class="mono num-col">
                        <div>$${spVal.toFixed(2)}</div>
                        <div class="cell-share-bar ${dr.is_over_warning_line ? "is-err" : ""}"><span style="width:${spPct}%;"></span></div>
                      </td>
                      <td class="mono num-col">${dr.purchases || 0}</td>
                      <td class="mono num-col ${dr.is_over_warning_line ? "cpa-alert-red" : ""}">${dr.cpa_usd != null ? "$" + dr.cpa_usd : "—"}</td>
                      <td class="mono num-col">${dr.purchase_roas != null ? dr.purchase_roas + "x" : "—"}</td>
                      <td class="mono num-col small">${dr.outbound_clicks || 0} / ${dr.landing_page_views || 0}${dr.lpv_load_pct != null ? ` (${dr.lpv_load_pct}%)` : ""}</td>
                      <td class="mono num-col small">${dr.adds_to_cart || 0} / ${dr.checkouts_initiated || 0}</td>
                      <td class="mono num-col small" title="${dr.unique_outbound_ctr_pct != null ? `唯一出站点击率 ${dr.unique_outbound_ctr_pct}%` : ""}">${dr.link_ctr_pct != null ? dr.link_ctr_pct + "%" : (dr.unique_outbound_ctr_pct != null ? dr.unique_outbound_ctr_pct + "%" : "—")} / ${dr.cost_per_outbound_click != null ? "$" + dr.cost_per_outbound_click : "—"}</td>
                      <td class="mono num-col small">${dr.cpm_usd != null ? "$" + dr.cpm_usd : "—"} / <span class="${(dr.frequency || 0) >= 2.2 ? "cpa-alert-red" : ""}">${dr.frequency != null ? dr.frequency : "—"}</span></td>
                      <td class="small muted">${esc(dr.quality_ranking)} / ${esc(dr.conversion_rate_ranking)}</td>
                    </tr>
                  `;
                }).join("")}
              </tbody>
            </table>
          </div>
        </details>
      ` : `<div class="small muted" style="margin-top:8px;">当前所选看板区间暂无已导入的广告日结明细，上传 Meta CSV 报表后自动填充 14 维明细。</div>`}
    `;
    })() : `<div class="recessed-box small muted">正在加载 14 维广告数据看板…</div>`;

    // =========================================================================
    // RED BOX 3: 三合一底部工作舱（在跑广告建议 + 日/周/月报 + 内嵌 AI 数据分析对话 + 喜欢/不喜欢反馈）
    // =========================================================================
    let box3Body = "";
    const curBottomTab = STATE.cockpitBottomTab || "actions";
    if (curBottomTab === "actions") {
      const actionsList = cp.active_campaign_actions || [];
      const maxActSpend = Math.max(1, ...actionsList.map(a => Number(a.spend_usd || 0)));
      const rows = actionsList.map(a => {
        const visitSub = a.clean_visit_rate_pct == null ? "老网站暂未统计" : `打开率 ${a.clean_visit_rate_pct}%`;
        const hoursSub = a.hours_elapsed != null ? ` · 已跑 ${Math.round(Number(a.hours_elapsed))}h` : "";
        const refId = `advice_${a.site_id || defaultCockpitSid}_${a.ad_id || a.global_cr_id || a.ad_name}`;
        const sp = Number(a.spend_usd || 0);
        const rowSp = a.ad_row_spend_usd != null ? Number(a.ad_row_spend_usd) : sp;
        const showRowSpSub = a.ad_row_spend_usd != null && Math.abs(sp - rowSp) >= 0.5;
        const spPct = Math.max(4, Math.round((sp / maxActSpend) * 100));
        const dotTone = a.pill_style === "err" ? "is-err" : (a.pill_style === "ok" ? "is-ok" : (a.pill_style === "warn" ? "is-warn" : "is-tag"));
        return `
        <tr>
          <td><input type="checkbox" class="chk-review-ad" value="${esc(a.ad_id)}" aria-label="选中广告 ${esc(a.ad_name)}" ${STATE.selectedAdsForReview.has(a.ad_id) ? "checked" : ""}></td>
          <td class="mono small" translate="no">
            <div>${esc(a.ad_account_id || "-")}</div>
          </td>
          <td>
            <div><strong>${esc(a.ad_name)}</strong> ${a.is_legacy_plus8 ? '<span class="pill-warn">旧时区户</span>' : ""}</div>
            <div class="small muted mono" translate="no">${esc(a.global_cr_id || "未领专属链接")} · ${esc(a.country_code)} · ${esc(visitSub)}${esc(hoursSub)}</div>
          </td>
          <td class="mono num-col">
            <div>$${sp.toFixed(1)} · ${a.checkout_users}人 · ${a.paid_orders}单</div>
            ${showRowSpSub ? `<div class="small muted">最新一期 $${rowSp.toFixed(1)}</div>` : ""}
            <div class="cell-share-bar ${dotTone === "is-err" ? "is-err" : (dotTone === "is-ok" ? "is-ok" : "")}"><span style="width:${spPct}%;"></span></div>
          </td>
          <td><span class="status-dot-tag"><span class="status-dot ${dotTone}"></span><span class="pill-${a.pill_style}">${esc(a.action_label_cn)}</span></span></td>
          <td class="small">
            <div>${esc(a.reason_cn)}</div>
            <div style="margin-top:5px;">${renderAiFeedbackBarHtml("COCKPIT_ADVICE", refId, a.site_id || defaultCockpitSid)}</div>
          </td>
        </tr>
      `;
      }).join("");
      const cockpitResurrectHtml = renderDeadAccountResurrectionsHtml(cp.dead_account_resurrections || [], false);
      box3Body = `
        <div class="row-between" style="margin-bottom:8px; flex-wrap:wrap; gap:8px;">
          <span class="small muted">这里只显示正在跑的广告（已封号的自动隐藏）；勾选后可带去【复盘】提问，或点击每条建议下方点赞/点踩反馈</span>
          <div class="chip-row">
            ${renderAiFeedbackBarHtml("COCKPIT_ADVICE_BATCH", `batch_${defaultCockpitSid}_${h.window_pt || STATE.cockpitRange}`, defaultCockpitSid)}
            <button type="button" id="btn-send-selected-review" class="lumi-btn lumi-btn--tonal lumi-btn--small">带选中项去复盘 →</button>
          </div>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th style="width:30px;"></th><th>广告账户</th><th>广告名称</th><th class="num-col">花费 / 结账 / 成交</th><th>建议操作</th><th>原因与反馈</th></tr></thead>
            <tbody>${rows || '<tr><td colspan="6" class="muted">当前没有需要处理的在跑广告</td></tr>'}</tbody>
          </table>
        </div>
        ${cockpitResurrectHtml}
      `;
    } else if (curBottomTab === "reports") {
      const rKey = STATE.cockpitReportType || "daily";
      const typeMap = { daily: "DAILY", weekly: "WEEKLY", monthly: "MONTHLY" };
      const rtype = typeMap[rKey] || "DAILY";
      const prWrap = cp.periodic_reports || {};
      const list = prWrap[rKey] || [];
      const hm = prWrap.heatmap || null;
      const idx = Math.min(STATE.cockpitReportIdx || 0, Math.max(0, list.length - 1));
      const latest = list[idx];
      const defPeriods = hm?.default_periods || {};
      const curGenPeriod = (STATE.cockpitGenPeriod && (
        (rKey === "daily" && /^\d{4}-\d{2}-\d{2}$/.test(STATE.cockpitGenPeriod)) ||
        (rKey === "weekly" && /^\d{4}-W\d{2}$/.test(STATE.cockpitGenPeriod)) ||
        (rKey === "monthly" && /^\d{4}-\d{2}$/.test(STATE.cockpitGenPeriod))
      )) ? STATE.cockpitGenPeriod : (defPeriods[rKey] || "");
      const pickerType = rKey === "monthly" ? "month" : (rKey === "weekly" ? "week" : "date");
      const rptCnLabel = rKey === "monthly" ? "月报" : (rKey === "weekly" ? "周报" : "日报");

      const switcherBar = `
        <div class="row-between" style="margin-bottom:10px; flex-wrap:wrap; gap:8px;">
          <div class="chip-row">
            ${[["daily", "日报"], ["weekly", "周报"], ["monthly", "月报"]].map(([k, lbl]) => `
              <button type="button" class="lumi-chip ${rKey === k ? "is-active" : ""}" data-cp-rpt-type="${k}">${lbl}</button>
            `).join("")}
          </div>
          <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
            <input type="${pickerType}" id="inp-gen-period" class="input mono" style="width:auto; padding:4px 8px; font-size:12px;" value="${esc(curGenPeriod)}" data-chart-tip="${esc(`<div class="chart-tip-row"><span class="chart-tip-k">美西 UTC-8 账期</span><span class="chart-tip-v">选择要手动生成的${rptCnLabel}区间</span></div>`)}" aria-label="选择报告账期">
            <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-gen-rpt="${rtype}">✨ 手动生成该期${rptCnLabel}</button>
          </div>
        </div>
      `;

      const formatPeriodKeyCn = pk => {
        const s = String(pk || "").trim();
        const mw = s.match(/^(\d{4})-W(\d{1,2})$/i);
        if (mw) return `${mw[1]}年 第${Number(mw[2])}周`;
        const mm = s.match(/^(\d{4})-(\d{2})$/);
        if (mm) return `${mm[1]}年${Number(mm[2])}月`;
        return s;
      };
      const formatWeekShortCn = wk => {
        const s = String(wk || "").trim();
        const m = s.match(/W(\d{1,2})$/i);
        return m ? `第${Number(m[1])}周` : s;
      };

      // Report Generation Calendar Heatmap (Adaptive: GitHub 7×16 Daily Grid for All/Daily, 7×16 Week-Wrapped Grid for Weekly, 5×12 1-Dot=1-Week Month-Wrapped Grid for Monthly)
      let heatmapHtml = "";
      if (hm && Array.isArray(hm.cells) && hm.cells.length) {
        const hmFilter = STATE.cockpitHeatmapFilter || "all";
        const hmSum = hm.summary || {};
        const hmLevelOf = n => (n <= 0 ? 0 : (n === 1 ? 1 : (n === 2 ? 2 : (n <= 4 ? 3 : 4))));
        const isWeekMode = hmFilter === "weekly" && Array.isArray(hm.week_cells) && hm.week_cells.length > 0;
        const isMonthMode = hmFilter === "monthly" && Array.isArray(hm.month_cells) && hm.month_cells.length > 0;

        let hmTitleTxt = `📅 报告生成热力图（近 ${hm.weeks_count || 16} 周 · 美西 UTC-8）`;
        let hmStatTxt = `累计手动 ${hmSum.total_generations || 0} 次 · 活跃 ${hmSum.active_days || 0} 天（日 ${hmSum.daily_total || 0} · 周 ${hmSum.weekly_total || 0} · 月 ${hmSum.monthly_total || 0}）`;
        let hmGridBody = "";
        let selStripHtml = "";

        if (isWeekMode) {
          const wCells = hm.week_cells;
          const weeksDayGroups = [];
          for (let i = 0; i < hm.cells.length; i += 7) weeksDayGroups.push(hm.cells.slice(i, i + 7));
          const wkMonthTicks = [];
          let lastWkMo = "";
          weeksDayGroups.forEach((wkDays, wi) => {
            const firstValid = wkDays.find(c => !c.is_future) || wkDays[0];
            const mo = firstValid ? String(firstValid.date_pt || "").slice(5, 7) : "";
            if (mo && mo !== lastWkMo) {
              wkMonthTicks.push({ col: wi, label: `${Number(mo)}月` });
              lastWkMo = mo;
            }
          });
          hmTitleTxt = `📅 周报热力图（近 ${wCells.length} 周 · 每点 = 1 天 · 整周框选）`;
          hmStatTxt = `已覆盖 ${hmSum.covered_weeks || 0} / ${wCells.length} 周 · 累计手动生成 ${hmSum.weekly_period_generations || 0} 次`;
          hmGridBody = `
            <div class="rpt-hm-body">
              <div class="rpt-hm-wkdays" aria-hidden="true">
                <span>一</span><span></span><span>三</span><span></span><span>五</span><span></span><span>日</span>
              </div>
              <div class="rpt-hm-grid-wrap">
                <div class="rpt-hm-months" style="grid-template-columns: repeat(${wCells.length}, 14px);">
                  ${wCells.map((_, wi) => {
                    const tk = wkMonthTicks.find(m => m.col === wi);
                    return `<span>${tk ? esc(tk.label) : ""}</span>`;
                  }).join("")}
                </div>
                <div class="rpt-hm-grid" style="grid-template-columns: repeat(${wCells.length}, 14px);">
                  ${wCells.map((w, wi) => {
                    const cnt = Number(w.count || 0);
                    const lv = hmLevelOf(cnt);
                    const wkDays = weeksDayGroups[wi] || [];
                    const wkCn = formatPeriodKeyCn(w.period_key);
                    const tipHtml = `<div class="chart-tip-head"><span>${esc(wkCn)}${w.is_current ? " · 本周" : ""}</span><span>手动 ${cnt} 次</span></div>`
                      + `<div class="chart-tip-row"><span class="chart-tip-k">美西整周</span><span class="chart-tip-v">${esc(w.range_label || `${w.start_pt}~${w.end_pt}`)}</span></div>`
                      + `<div class="chart-tip-row"><span class="chart-tip-k">归档状态</span><span class="chart-tip-v">${w.has_report ? "已生成周报" : "尚未生成"}</span></div>`
                      + (w.last_generated_pt ? `<div class="chart-tip-row"><span class="chart-tip-k">最近生成日</span><span class="chart-tip-v">美西 ${esc(w.last_generated_pt)}</span></div>` : "");
                    const wrapCls = [
                      "rpt-hm-col-range",
                      w.is_current ? "is-current-range" : "",
                      STATE.cockpitHeatmapPeriod === w.period_key ? "is-selected" : "",
                    ].filter(Boolean).join(" ");
                    const dotsHtml = wkDays.map(c => {
                      const dotLv = c.is_future ? 0 : lv;
                      const dotCls = [
                        "rpt-hm-cell",
                        `rpt-hm-lv${dotLv}`,
                        c.is_today_pt ? "is-today" : "",
                        c.is_future ? "is-future" : "",
                      ].filter(Boolean).join(" ");
                      return `<span class="${dotCls}" aria-hidden="true"></span>`;
                    }).join("");
                    return `<button type="button" class="${wrapCls}" data-hm-period-sel="${esc(w.period_key)}" data-chart-tip="${esc(tipHtml)}" aria-label="${esc(`${wkCn}（${w.range_label}）手动生成 ${cnt} 次`)}">${dotsHtml}</button>`;
                  }).join("")}
                </div>
              </div>
            </div>
          `;
          const selWk = STATE.cockpitHeatmapPeriod ? wCells.find(x => x.period_key === STATE.cockpitHeatmapPeriod) : null;
          if (selWk) {
            const selWkCn = formatPeriodKeyCn(selWk.period_key);
            selStripHtml = `
              <div class="rpt-hm-daybar">
                <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
                  <span class="small"><strong>${esc(selWkCn)}</strong></span>
                  <span class="small muted">（美西 ${esc(selWk.start_pt)} ~ ${esc(selWk.end_pt)} · 手动生成 ${selWk.count} 次）</span>
                  ${selWk.has_report
                    ? `<button type="button" class="lumi-chip is-active" data-hm-open-rpt="weekly" data-hm-period="${esc(selWk.period_key)}">查看 ${esc(selWkCn)} 周报</button>`
                    : `<span class="small muted">该周尚未生成周报</span>`}
                </div>
                <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-hm-use-kind="weekly" data-hm-use-period="${esc(selWk.period_key)}">以此周为账期</button>
              </div>
            `;
          }
        } else if (isMonthMode) {
          const mCells = hm.month_cells;
          hmTitleTxt = `📅 月报热力图（近 ${mCells.length} 个月 · 每点 = 1 周 · 整月框选）`;
          hmStatTxt = `已覆盖 ${hmSum.covered_months || 0} / ${mCells.length} 月 · 累计手动生成 ${hmSum.monthly_period_generations || 0} 次`;
          hmGridBody = `
            <div class="rpt-hm-body">
              <div class="rpt-hm-wkdays is-month-rows" aria-hidden="true">
                <span>1周</span><span></span><span>3周</span><span></span><span>5周</span>
              </div>
              <div class="rpt-hm-grid-wrap">
                <div class="rpt-hm-months is-month-cols" style="grid-template-columns: repeat(${mCells.length}, 24px);">
                  ${mCells.map((m, mi) => {
                    const prevYr = mi > 0 ? mCells[mi - 1].year_label : "";
                    const lbl = (mi === 0 || (prevYr && prevYr !== m.year_label))
                      ? `${String(m.year_label || "").slice(2)}/${Number(String(m.period_key || "").slice(5, 7))}`
                      : esc(m.short_label || m.period_key);
                    return `<span>${lbl}</span>`;
                  }).join("")}
                </div>
                <div class="rpt-hm-grid is-month-cols" style="grid-template-columns: repeat(${mCells.length}, 24px);">
                  ${mCells.map(m => {
                    const cnt = Number(m.count || 0);
                    const lv = hmLevelOf(cnt);
                    const moCn = formatPeriodKeyCn(m.period_key);
                    const wDots = Array.isArray(m.week_dots) && m.week_dots.length ? m.week_dots : [
                      { week_key: "W1", is_future: false },
                      { week_key: "W2", is_future: false },
                      { week_key: "W3", is_future: false },
                      { week_key: "W4", is_future: false },
                    ];
                    const wkSpanTxt = wDots.length
                      ? `${formatWeekShortCn(wDots[0].short_label || wDots[0].week_key)} ~ ${formatWeekShortCn(wDots[wDots.length - 1].short_label || wDots[wDots.length - 1].week_key)}（共 ${wDots.length} 周）`
                      : "";
                    const tipHtml = `<div class="chart-tip-head"><span>${esc(moCn)}${m.is_current ? " · 本月" : ""}</span><span>手动 ${cnt} 次</span></div>`
                      + `<div class="chart-tip-row"><span class="chart-tip-k">美西账期</span><span class="chart-tip-v">${esc(m.start_pt)} ~ ${esc(m.end_pt)}</span></div>`
                      + (wkSpanTxt ? `<div class="chart-tip-row"><span class="chart-tip-k">包含周点</span><span class="chart-tip-v">${esc(wkSpanTxt)}</span></div>` : "")
                      + `<div class="chart-tip-row"><span class="chart-tip-k">归档状态</span><span class="chart-tip-v">${m.has_report ? "已生成月报" : "尚未生成"}</span></div>`
                      + (m.last_generated_pt ? `<div class="chart-tip-row"><span class="chart-tip-k">最近生成日</span><span class="chart-tip-v">美西 ${esc(m.last_generated_pt)}</span></div>` : "");
                    const wrapCls = [
                      "rpt-hm-col-range",
                      "is-month-col",
                      m.is_current ? "is-current-range" : "",
                      STATE.cockpitHeatmapPeriod === m.period_key ? "is-selected" : "",
                    ].filter(Boolean).join(" ");
                    const dotsHtml = wDots.map(wd => {
                      const dotLv = wd.is_future ? 0 : lv;
                      const dotCls = [
                        "rpt-hm-cell",
                        `rpt-hm-lv${dotLv}`,
                        wd.is_current_week ? "is-today" : "",
                        wd.is_future ? "is-future" : "",
                      ].filter(Boolean).join(" ");
                      return `<span class="${dotCls}" aria-hidden="true"></span>`;
                    }).join("");
                    return `<button type="button" class="${wrapCls}" data-hm-period-sel="${esc(m.period_key)}" data-chart-tip="${esc(tipHtml)}" aria-label="${esc(`${moCn} 月报手动生成 ${cnt} 次`)}">${dotsHtml}</button>`;
                  }).join("")}
                </div>
              </div>
            </div>
          `;
          const selMo = STATE.cockpitHeatmapPeriod ? mCells.find(x => x.period_key === STATE.cockpitHeatmapPeriod) : null;
          if (selMo) {
            const selMoCn = formatPeriodKeyCn(selMo.period_key);
            const wDotsSel = Array.isArray(selMo.week_dots) ? selMo.week_dots : [];
            selStripHtml = `
              <div class="rpt-hm-daybar">
                <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
                  <span class="small"><strong>${esc(selMoCn)}</strong></span>
                  <span class="small muted">（美西 ${esc(selMo.start_pt)} ~ ${esc(selMo.end_pt)} · 含 ${wDotsSel.length} 周 · 手动生成 ${selMo.count} 次）</span>
                  ${selMo.has_report
                    ? `<button type="button" class="lumi-chip is-active" data-hm-open-rpt="monthly" data-hm-period="${esc(selMo.period_key)}">查看 ${esc(selMoCn)} 月报</button>`
                    : `<span class="small muted">该月尚未生成月报</span>`}
                </div>
                <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-hm-use-kind="monthly" data-hm-use-period="${esc(selMo.period_key)}">以此月为账期</button>
              </div>
            `;
          }
        } else {
          const hmCountOf = c => (hmFilter === "daily" ? Number(c.daily_count || 0) : Number(c.total_count || 0));
          const weeks = [];
          for (let i = 0; i < hm.cells.length; i += 7) weeks.push(hm.cells.slice(i, i + 7));
          const monthTicks = [];
          let lastMo = "";
          weeks.forEach((wk, wi) => {
            const firstValid = wk.find(c => !c.is_future) || wk[0];
            const mo = firstValid ? String(firstValid.date_pt || "").slice(5, 7) : "";
            if (mo && mo !== lastMo) {
              monthTicks.push({ col: wi, label: `${Number(mo)}月` });
              lastMo = mo;
            }
          });
          hmGridBody = `
            <div class="rpt-hm-body">
              <div class="rpt-hm-wkdays" aria-hidden="true">
                <span>一</span><span></span><span>三</span><span></span><span>五</span><span></span><span>日</span>
              </div>
              <div class="rpt-hm-grid-wrap">
                <div class="rpt-hm-months" style="grid-template-columns: repeat(${weeks.length}, 14px);">
                  ${weeks.map((_, wi) => {
                    const tk = monthTicks.find(m => m.col === wi);
                    return `<span>${tk ? esc(tk.label) : ""}</span>`;
                  }).join("")}
                </div>
                <div class="rpt-hm-grid" style="grid-template-columns: repeat(${weeks.length}, 14px);">
                  ${weeks.map(wk => `
                    <div class="rpt-hm-col">
                      ${wk.map(c => {
                        const cnt = hmCountOf(c);
                        const lv = hmLevelOf(cnt);
                        const hasWM = hmFilter === "all" && (Number(c.weekly_count || 0) + Number(c.monthly_count || 0)) > 0;
                        const evDesc = (c.events || []).map(e => `${e.report_type === "MONTHLY" ? "月" : (e.report_type === "WEEKLY" ? "周" : "日")}:${formatPeriodKeyCn(e.period_key)}×${e.count}`).join("，");
                        const tip = `美西 ${c.date_pt}（北京 ${c.date_bjt_hint || ""}）· 共生成 ${c.total_count} 次（日报 ${c.daily_count} / 周报 ${c.weekly_count} / 月报 ${c.monthly_count}）${evDesc ? " · " + evDesc : ""}`;
                        const tipHtml = `<div class="chart-tip-head"><span>美西 ${esc(c.date_pt)}</span><span>共生成 ${c.total_count} 次</span></div>`
                          + (c.date_bjt_hint ? `<div class="chart-tip-row"><span class="chart-tip-k">北京窗口</span><span class="chart-tip-v">${esc(c.date_bjt_hint)}</span></div>` : "")
                          + `<div class="chart-tip-row"><span class="chart-tip-k">日 / 周 / 月报</span><span class="chart-tip-v">${c.daily_count} / ${c.weekly_count} / ${c.monthly_count}</span></div>`
                          + (evDesc ? `<div class="chart-tip-row"><span class="chart-tip-k">生成记录</span><span class="chart-tip-v">${esc(evDesc)}</span></div>` : "");
                        const cls = [
                          "rpt-hm-cell",
                          `rpt-hm-lv${lv}`,
                          c.is_today_pt ? "is-today" : "",
                          c.is_future ? "is-future" : "",
                          hasWM ? "has-wm" : "",
                          STATE.cockpitHeatmapDate === c.date_pt ? "is-selected" : "",
                        ].filter(Boolean).join(" ");
                        return `<button type="button" class="${cls}" data-hm-day="${esc(c.date_pt)}" data-chart-tip="${esc(tipHtml)}" aria-label="${esc(tip)}"></button>`;
                      }).join("")}
                    </div>
                  `).join("")}
                </div>
              </div>
            </div>
          `;
          const selCell = STATE.cockpitHeatmapDate ? hm.cells.find(c => c.date_pt === STATE.cockpitHeatmapDate) : null;
          if (selCell) {
            const evs = (selCell.events || []).filter(e =>
              hmFilter === "all" || (hmFilter === "daily" && e.report_type === "DAILY")
            );
            const evBtns = evs.length ? evs.map(e => {
              const kLow = e.report_type === "MONTHLY" ? "monthly" : (e.report_type === "WEEKLY" ? "weekly" : "daily");
              const tLbl = e.report_type === "MONTHLY" ? "月报" : (e.report_type === "WEEKLY" ? "周报" : "日报");
              return `<button type="button" class="lumi-chip is-active" data-hm-open-rpt="${kLow}" data-hm-period="${esc(e.period_key)}">${tLbl} ${esc(formatPeriodKeyCn(e.period_key))} ×${e.count}</button>`;
            }).join("") : `<span class="small muted">该日无手动生成记录</span>`;
            selStripHtml = `
              <div class="rpt-hm-daybar">
                <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
                  <span class="small mono"><strong>美西 ${esc(selCell.date_pt)}</strong></span>
                  <span class="small muted">（北京 ${esc(selCell.date_bjt_hint || "")} · 共 ${selCell.total_count} 次：日 ${selCell.daily_count} / 周 ${selCell.weekly_count} / 月 ${selCell.monthly_count}）</span>
                  ${evBtns}
                </div>
                ${!selCell.is_future ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-hm-use-date="${esc(selCell.date_pt)}">以此日期为账期</button>` : ""}
              </div>
            `;
          }
        }

        heatmapHtml = `
          <div class="rpt-hm-card">
            <div class="row-between" style="flex-wrap:wrap; gap:8px; margin-bottom:8px;">
              <div class="chip-row" style="flex-wrap:wrap; gap:8px;">
                <span class="sub-title" style="font-size:13px;">${hmTitleTxt}</span>
                <span class="small muted mono">${hmStatTxt}</span>
              </div>
              <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
                ${[["all", "全部"], ["daily", "仅日报"], ["weekly", "按周"], ["monthly", "按月"]].map(([fk, fl]) => `
                  <button type="button" class="lumi-chip ${hmFilter === fk ? "is-active" : ""}" style="padding:2px 8px; font-size:11px;" data-hm-filter="${fk}">${fl}</button>
                `).join("")}
                <span class="rpt-hm-legend" aria-label="生成次数色阶">
                  <span class="small muted">少</span>
                  <i class="rpt-hm-cell rpt-hm-lv0"></i>
                  <i class="rpt-hm-cell rpt-hm-lv1"></i>
                  <i class="rpt-hm-cell rpt-hm-lv2"></i>
                  <i class="rpt-hm-cell rpt-hm-lv3"></i>
                  <i class="rpt-hm-cell rpt-hm-lv4"></i>
                  <span class="small muted">多</span>
                </span>
              </div>
            </div>
            <div class="rpt-hm-scroll">
              ${hmGridBody}
            </div>
            ${selStripHtml}
          </div>
        `;
      }

      if (!latest) {
        box3Body = `
          ${switcherBar}
          ${heatmapHtml}
          <div class="recessed-box small muted">暂无已生成的${rptCnLabel}（已关闭自动生成，需要复盘时选好上方账期点击「✨ 手动生成该期${rptCnLabel}」即可，周报与月报均会自动重算区间内全量原始数据）。</div>
        `;
      } else {
        const acts = latest.action_commitments || [];
        const actsHtml = acts.length ? `
          <div style="margin-top:8px; display:flex; flex-direction:column; gap:6px;">
            <div class="small" style="font-weight:600; color:var(--text-primary);">待办承诺打卡（死户封停自动豁免）：</div>
            ${acts.map((a, aIdx) => {
              const isExempt = String(a.resolution_status || "").toUpperCase() === "EXEMPT_ASSET_DEAD";
              if (isExempt) {
                return `
                  <div class="small muted" style="display:flex; align-items:center; gap:8px;">
                    <span class="pill-muted">已豁免</span>
                    <span style="text-decoration:line-through;">${esc(a.text)}</span>
                    <span class="muted">（${esc(a.exempt_reason || "账户已封停/归档")}）</span>
                  </div>
                `;
              }
              return `
                <label style="display:flex; align-items:center; gap:8px; cursor:pointer; font-size:13px;">
                  <input type="checkbox" data-rpt-id="${esc(latest.report_id)}" data-act-idx="${aIdx}" ${a.done ? "checked" : ""}>
                  <span style="${a.done ? "text-decoration:line-through;color:var(--text-muted);" : ""}">${esc(a.text)}</span>
                </label>
              `;
            }).join("")}
          </div>
        ` : "";
        const periodSelHtml = list.length > 1 ? `
          <select id="sel-rpt-history" class="input" style="width:auto; padding:3px 8px; font-size:12px;" aria-label="选择历史报告账期">
            ${list.map((item, i) => `<option value="${i}" ${i === idx ? "selected" : ""}>${esc(formatPeriodKeyCn(item.period_key))}</option>`).join("")}
          </select>
        ` : "";
        const displayTitleCn = String(latest.title_cn || "").replace(/(\d{4})-W(\d{1,2})/gi, (_, y, w) => `${y}年 第${Number(w)}周`);
        box3Body = `
          ${switcherBar}
          ${heatmapHtml}
          <div class="recessed-box">
            <div class="row-between" style="flex-wrap:wrap; gap:8px;">
              <span class="sub-title">${esc(displayTitleCn)}</span>
              ${periodSelHtml ? `<div class="chip-row">${periodSelHtml}</div>` : ""}
            </div>
            <div style="font-size:13px; line-height:1.65;">${renderSimpleMd(latest.markdown_body)}</div>
            ${actsHtml}
            <div class="row-between" style="margin-top:10px; padding-top:8px; border-top:1px dashed var(--border-hairline); flex-wrap:wrap; gap:8px;">
              <span class="small muted">这份简报对你的控盘有帮助吗？</span>
              ${renderAiFeedbackBarHtml("COCKPIT_REPORT", String(latest.report_id || `${rtype}_${latest.period_key}`), defaultCockpitSid)}
            </div>
          </div>
        `;
      }
    } else {
      const chatMsgs = STATE.cockpitChatSession?.messages || [];
      box3Body = `
        <div style="display:flex; flex-direction:column; gap:10px;">
          <div class="row-between" style="flex-wrap:wrap; gap:6px;">
            <div class="small muted">已自动挂载当前站点与上方【${esc(pb?.period_label_cn || "14 维广告看板")}】实时指标，可直接追问异常 CPA / CPM / LPV / ROAS 原因</div>
            <div class="chip-row">
              <button type="button" class="lumi-chip" data-cp-quick-q="请结合当前 14 维看板数据，指出最值得优先处理的前 2 个异常指标和具体止损/加预算动作">一键诊断当前 14 维异常</button>
              <button type="button" class="lumi-chip" data-cp-quick-q="为什么当前有点击/加购但成交偏少？拆解出站点击→LPV→ATC→IC→实付哪一环掉队">拆解转化断层</button>
              ${STATE.cockpitChatSession ? `<button type="button" id="btn-cp-chat-reset" class="lumi-btn lumi-btn--small">新对话</button>` : ""}
            </div>
          </div>
          <div class="cockpit-chat-stream" id="cockpit-ai-chat-stream">
            ${chatMsgs.length ? chatMsgs.map((m, idx) => m.sender_role === "USER" ? `
              <div class="msg-user">${esc(String(m.content_md || "").replace(/^\[当前个人数据看板上下文：[\s\S]*?\]\n用户问题：/, ""))}</div>
            ` : ((m.msg_status === "STREAMING" || (STATE.cockpitChatSession?.is_running && idx === chatMsgs.length - 1)) ? `
              <div class="msg-ai">
                <div class="ai-live-status" style="display:flex; align-items:center; gap:8px;">
                  <span class="ai-orbit-spinner" style="width:16px; height:16px;"></span>
                  <span id="cockpit-live-stage">${esc(STATE.cockpitChatSession?.run_stage_cn || "后台持续流式分析中…")}</span>
                </div>
                <div id="cockpit-live-md" style="margin-top:6px;">${m.content_md ? renderSimpleMd(m.content_md) : ""}</div>
              </div>
            ` : `
              <div class="msg-ai">
                <div>${renderSimpleMd(m.content_md)}</div>
                <div class="row-between" style="margin-top:8px; padding-top:6px; border-top:1px dashed var(--border-hairline); justify-content:flex-end; flex-wrap:wrap; gap:6px;">
                  ${renderAiFeedbackBarHtml("COCKPIT_CHAT", `${STATE.cockpitChatSession.session_id}_m${m.msg_id || m.message_id || idx}`, defaultCockpitSid)}
                </div>
              </div>
            `)).join("") : `
              <div class="cockpit-chat-empty small muted" style="text-align:center; padding:26px 12px;">
                直接点上方快捷问题，或在下方输入任何数据问题（例如：「美区哪组 CPA 超预警线该先关？」「为什么今天 CPM 突然翻倍？」），AI 将基于上方 14 维看板实时流式拆解。
              </div>
            `}
          </div>
          <form id="form-cockpit-chat" style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
            <input class="input" style="flex:1; min-width:220px;" name="question" placeholder="输入你想拆解的广告数据问题（自动带入当前 14 维看板上下文）…" required>
            <button type="submit" class="lumi-btn lumi-btn--accent">发送分析</button>
          </form>
        </div>
      `;
    }

    const startInputVal = STATE.cockpitStartDate || h.start_date_pt || h.start_pt || "";
    const endInputVal = STATE.cockpitEndDate || h.end_date_pt || h.end_pt || startInputVal;

    // Render 5 Hero AdTech KPI Tiles (honest spend sparkline on multi-day windows, daily budget tick bar on today_pt)
    const buyerSpendSpark = buildSparklineSvg(pts.map(p => p.spend_usd), "var(--signal-brand)", "buyerSparkSpend");
    const kpiCardsHtml = (cp.kpis || []).map(k => {
      const isOverWarn = Boolean(k.is_over_warning_line);
      const rawV = Number(k.raw_value);
      let entityDotCls = "";
      let extraGaugeHtml = "";
      let rightSparkHtml = "";
      let valExtraCls = "";

      if (k.key === "spend") {
        entityDotCls = k.status === "warn" ? "is-warn" : "";
        if (STATE.cockpitRange === "today_pt" && totalBuyerCap > 0 && Number.isFinite(rawV)) {
          const pct = Math.min(100, (rawV / totalBuyerCap) * 100);
          extraGaugeHtml = buildTickBarHtml(pct, k.status === "warn" ? "warn" : "brand", 100);
        } else if (buyerSpendSpark) {
          rightSparkHtml = buyerSpendSpark;
        }
      } else if (k.key === "paid_orders") {
        entityDotCls = "is-money";
      } else if (k.key === "gross_sales") {
        entityDotCls = "is-money";
      } else if (k.key === "roi") {
        entityDotCls = k.status === "ok" ? "is-money" : (k.status === "warn" ? "is-warn" : "is-neutral");
        if (Number.isFinite(rawV) && rawV > 0) {
          const pct = Math.min(100, (rawV / 4.0) * 100);
          extraGaugeHtml = buildTickBarHtml(pct, rawV >= 2.0 ? "ok" : (rawV < 1.0 ? "warn" : "brand"), 50);
        }
      } else if (k.key === "avg_cpa") {
        entityDotCls = isOverWarn ? "is-err" : (k.status === "ok" ? "is-money" : "is-neutral");
        if (isOverWarn) valExtraCls = "cpa-alert-red";
        else if (k.status === "ok") valExtraCls = "is-ok";
        if (Number.isFinite(rawV) && rawV > 0 && warningLineUsd > 0) {
          const scaleMax = Math.max(warningLineUsd * 1.4, rawV * 1.05);
          const pct = Math.min(100, (rawV / scaleMax) * 100);
          const warnMark = Math.min(100, (warningLineUsd / scaleMax) * 100);
          extraGaugeHtml = buildTickBarHtml(pct, isOverWarn ? "err" : "ok", warnMark);
        }
      }

      return `
        <div class="kpi-tile-adtech kpi-stagger ${isOverWarn ? "is-warning-alert" : ""}" data-kpi-key="${esc(k.key)}">
          <div class="kpi-tile-head">
            <span class="kpi-tile-label"><span class="kpi-entity-dot ${entityDotCls}"></span>${esc(k.label)}</span>
            ${isOverWarn ? `<span class="pill-err">超预警线</span>` : ""}
          </div>
          <div class="kpi-tile-main">
            <div class="kpi-tile-value ${valExtraCls}">${esc(k.value)}</div>
            ${rightSparkHtml}
          </div>
          ${extraGaugeHtml}
          <div class="kpi-sub ${isOverWarn ? "cpa-alert-red" : ""}">${esc(k.sub_text)}</div>
        </div>
      `;
    }).join("");

    main.innerHTML = `
      <div class="view-enter" id="buyer-cockpit-root" style="display:flex; flex-direction:column; gap:14px;">
        <!-- RED BOX 1: Command Header, Time-Range + Custom Picker, 5 Core Operating KPIs -->
        <div class="cockpit-head-bar">
          <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
            <div>
              <h1 class="cockpit-head-title">个人看板 · ${esc(h.display_name)}</h1>
              <div class="cockpit-head-meta">
                <span>${esc(sitesStr)}</span>
                <span class="cockpit-meta-sep">·</span>
                <span>单均广告费预警线：<strong class="mono">USD ${Math.round(warningLineUsd)}</strong></span>
                <span class="cockpit-meta-sep">·</span>
                <span class="mono">窗口 ${esc(h.window_pt || "")}</span>
              </div>
            </div>
            ${STATE.user.show_onboarding_banner && !STATE.previewUserId ? `
              <button type="button" id="btn-banner-guide" class="lumi-btn lumi-btn--tonal lumi-btn--small">📖 3 分钟新手指南</button>
            ` : ""}
          </div>

          <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
            <div class="lumi-segmented-group" role="group" aria-label="时间范围快速切换">
              ${[["today_pt", "今天"], ["yesterday_pt", "昨日"], ["7d_pt", "近 7 天"], ["month_pt", "本月"]].map(([k, lbl]) => `
                <button type="button" class="lumi-segmented-btn ${STATE.cockpitRange === k ? "is-active" : ""}" data-cp-range="${k}" aria-pressed="${STATE.cockpitRange === k ? "true" : "false"}">${lbl}</button>
              `).join("")}
            </div>
            <span class="small muted" style="margin-left:2px;">自定义：</span>
            <input type="date" id="inp-cp-start" class="input mono" aria-label="起始日期" style="width:auto; padding:4px 8px; font-size:12px;" value="${esc(startInputVal)}">
            <span class="small muted">至</span>
            <input type="date" id="inp-cp-end" class="input mono" aria-label="结束日期" style="width:auto; padding:4px 8px; font-size:12px;" value="${esc(endInputVal)}">
            <button type="button" id="btn-cp-custom-apply" class="lumi-btn lumi-btn--tonal lumi-btn--small ${STATE.cockpitRange === "custom" ? "is-active" : ""}">查询区间</button>
          </div>
        </div>

        <div class="kpi-grid-5">${kpiCardsHtml}</div>

        <!-- Row 1: Full-Width 4-Column Stage Matrix (14-Dim Ad Metrics Board · Parity with Admin Overview) -->
        <section class="stage-box" id="buyer-period-board-box">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <h2 class="sub-title">📊 14 维标准广告指标看板（按曝光 → 进站 → 互动 → 成交四段归类）</h2>
            <span class="pill-tag">${esc(pb?.period_label_cn || "已联动顶部时间窗")}</span>
          </div>
          <div>${periodBoardHtml}</div>
        </section>

        <!-- Row 2: Equal-Height Symmetric 2-Column Row (CPA Capped Bar Chart + 4-Col Vibrant Funnel Canvas) -->
        <div class="grid-2">
          <section class="stage-box">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <div>
                <h2 class="sub-title">近 ${pts.length} 天每单广告费 vs 预警线 ($${fmtUsd(be)})</h2>
                <div class="small muted">绿柱达标 / 红柱超预警线 · 虚线矮柱代表当日有花费暂未出单（悬停看明细）</div>
              </div>
              <div class="chip-row" style="gap:6px;">
                <span class="${totalTrendOrders > 0 ? "pill-ok" : "pill-muted"} mono">${cp.cpa_trend?.streak_below_breakeven_days > 0 ? `连续 ${cp.cpa_trend.streak_below_breakeven_days} 天达标` : `区间 ${totalTrendOrders} 单`}</span>
                <span class="pill-muted mono">预警线 $${Math.round(be)}</span>
              </div>
            </div>
            <div style="flex:1; display:flex; align-items:center; min-height:236px;">
              <svg class="svg-chart" style="width:100%; height:auto;" viewBox="0 0 ${w} ${ht}" role="img" aria-label="每单广告费趋势与预警线对比图">
                ${gridCpa}
                <line x1="${xL}" y1="${beY.toFixed(1)}" x2="${xR}" y2="${beY.toFixed(1)}" stroke="var(--signal-err)" stroke-width="1.4" stroke-dasharray="5 3"/>
                <text x="${xR - 2}" y="${(beY - 6).toFixed(1)}" text-anchor="end" font-size="10.5" font-weight="600" fill="var(--signal-err)" class="mono">预警线 $${Math.round(be)}</text>
                ${poly ? `<polyline points="${poly}" fill="none" stroke="var(--signal-brand)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" stroke-opacity="0.72"/>` : ""}
                ${cpaBarsSvg}
                <line id="buyer-cpa-ch" class="chart-crosshair" x1="0" y1="${yT}" x2="0" y2="${yB}"/>
                ${xLbls}
                ${hitColsCpa}
              </svg>
            </div>
          </section>

          <section class="stage-box">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <div>
                <h2 class="sub-title">客户转化四步体检（看哪一步掉人最多）</h2>
                <div class="small muted">点击进站 → 成功打开 → 发起结账 → 实际付款（悬停每列看细项拆解）</div>
              </div>
              ${weakBuyerStep ? `<span class="pill-err mono">掉人最多：${esc(String(weakBuyerStep.title_cn || "").replace(/^\d+\.\s*/, ""))} (${esc(weakBuyerStep.rate_label_cn || "—")})</span>` : `<span class="pill-ok mono">全链路平稳</span>`}
            </div>
            ${cp.unpaid_failure_summary_cn ? `
              <div class="buyer-unpaid-strip">
                <strong>💳 未支付 / 通道拦截摘要：</strong><span>${esc(cp.unpaid_failure_summary_cn)}</span>
              </div>
            ` : ""}
            <div class="viz-clean-funnel is-4col">${funnelHtml}</div>
          </section>
        </div>

        <!-- RED BOX 3: 三合一底部工作舱（在跑广告建议 + 日/周/月报 + 内嵌 AI 数据分析对话） -->
        <section class="stage-box" id="cockpit-bottom-cabin">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div class="lumi-segmented-group" role="tablist" aria-label="底部工作舱子页签">
              <button type="button" class="lumi-segmented-btn ${curBottomTab === "actions" ? "is-active" : ""}" data-bottom-tab="actions">🚦 在跑广告建议 (${(cp.active_campaign_actions || []).length})</button>
              <button type="button" class="lumi-segmented-btn ${curBottomTab === "reports" ? "is-active" : ""}" data-bottom-tab="reports">📋 日 / 周 / 月报</button>
              <button type="button" class="lumi-segmented-btn ${curBottomTab === "chat" ? "is-active" : ""}" data-bottom-tab="chat">💬 AI 数据分析对话</button>
            </div>
            <span class="small muted">所有 AI 建议、简报与对话均支持 👍喜欢 / 👎不喜欢 反馈校准</span>
          </div>
          <div>${box3Body}</div>
        </section>
      </div>
    `;

    const bg = document.getElementById("btn-banner-guide");
    if (bg) bg.addEventListener("click", openOnboardingDrawer);

    const reloadCockpitRange = async () => {
      const reqId = ++STATE._cockpitReqSeq;
      const rootEl = document.getElementById("buyer-cockpit-root");
      if (rootEl) rootEl.classList.add("is-stale-loading");
      try {
        const qPrev = STATE.previewUserId ? `&preview_user_id=${encodeURIComponent(STATE.previewUserId)}` : "";
        const qCustom = (STATE.cockpitRange === "custom" && STATE.cockpitStartDate)
          ? `&start_date=${encodeURIComponent(STATE.cockpitStartDate)}&end_date=${encodeURIComponent(STATE.cockpitEndDate || STATE.cockpitStartDate)}`
          : "";
        const nextCp = await api(`/api/me/cockpit?range=${encodeURIComponent(STATE.cockpitRange)}${qCustom}${qPrev}`);
        if (STATE._cockpitReqSeq !== reqId || STATE.activeTab !== "my_cockpit") return;
        STATE.cockpit = nextCp;
        STATE.cockpitPeriodBoard = nextCp?.period_board || null;
        if (STATE.cockpit?.feedback_map) {
          STATE.cockpitFeedbackMap = { ...(STATE.cockpitFeedbackMap || {}), ...STATE.cockpit.feedback_map };
        }
        renderBuyerCockpit();
      } catch (err) {
        if (rootEl) rootEl.classList.remove("is-stale-loading");
        toast("切换统计窗口失败：" + err.message);
      }
    };

    main.querySelectorAll("[data-cp-range]").forEach(btn => {
      btn.addEventListener("click", async () => {
        STATE.cockpitRange = btn.getAttribute("data-cp-range");
        STATE.cockpitStartDate = "";
        STATE.cockpitEndDate = "";
        await reloadCockpitRange();
      });
    });

    document.getElementById("btn-cp-custom-apply")?.addEventListener("click", async () => {
      const sVal = document.getElementById("inp-cp-start")?.value || "";
      const eVal = document.getElementById("inp-cp-end")?.value || sVal;
      if (!sVal) { toast("请先选择起始日期"); return; }
      STATE.cockpitStartDate = sVal;
      STATE.cockpitEndDate = eVal || sVal;
      STATE.cockpitRange = "custom";
      await reloadCockpitRange();
    });

    main.querySelectorAll("[data-bottom-tab]").forEach(btn => {
      btn.addEventListener("click", () => {
        STATE.cockpitBottomTab = btn.getAttribute("data-bottom-tab");
        renderBuyerCockpit();
      });
    });

    main.querySelectorAll("[data-cp-rpt-type]").forEach(btn => {
      btn.addEventListener("click", () => {
        hideChartTooltip();
        const nextType = btn.getAttribute("data-cp-rpt-type") || "daily";
        STATE.cockpitReportType = nextType;
        STATE.cockpitReportIdx = 0;
        STATE.cockpitGenPeriod = "";
        STATE.cockpitHeatmapDate = "";
        STATE.cockpitHeatmapPeriod = "";
        STATE.cockpitHeatmapFilter = nextType === "weekly" ? "weekly" : (nextType === "monthly" ? "monthly" : "all");
        renderBuyerCockpit();
      });
    });

    const genPeriodInp = document.getElementById("inp-gen-period");
    if (genPeriodInp) {
      genPeriodInp.addEventListener("change", e => {
        STATE.cockpitGenPeriod = String(e.target.value || "").trim();
      });
    }

    main.querySelectorAll("[data-hm-filter]").forEach(btn => {
      btn.addEventListener("click", () => {
        hideChartTooltip();
        STATE.cockpitHeatmapFilter = btn.getAttribute("data-hm-filter") || "all";
        STATE.cockpitHeatmapDate = "";
        STATE.cockpitHeatmapPeriod = "";
        renderBuyerCockpit();
      });
    });

    main.querySelectorAll("[data-hm-day]").forEach(btn => {
      btn.addEventListener("click", () => {
        hideChartTooltip();
        const d = btn.getAttribute("data-hm-day") || "";
        STATE.cockpitHeatmapDate = (STATE.cockpitHeatmapDate === d) ? "" : d;
        STATE.cockpitHeatmapPeriod = "";
        renderBuyerCockpit();
      });
    });

    main.querySelectorAll("[data-hm-period-sel]").forEach(btn => {
      btn.addEventListener("click", () => {
        hideChartTooltip();
        const pk = btn.getAttribute("data-hm-period-sel") || "";
        STATE.cockpitHeatmapPeriod = (STATE.cockpitHeatmapPeriod === pk) ? "" : pk;
        STATE.cockpitHeatmapDate = "";
        renderBuyerCockpit();
      });
    });

    main.querySelectorAll("[data-hm-use-period]").forEach(btn => {
      btn.addEventListener("click", () => {
        hideChartTooltip();
        const pKind = btn.getAttribute("data-hm-use-kind") || "weekly";
        const pVal = btn.getAttribute("data-hm-use-period") || "";
        if (!pVal) return;
        STATE.cockpitReportType = pKind;
        STATE.cockpitGenPeriod = pVal;
        renderBuyerCockpit();
      });
    });

    main.querySelectorAll("[data-hm-open-rpt]").forEach(btn => {
      btn.addEventListener("click", () => {
        const k = btn.getAttribute("data-hm-open-rpt") || "daily";
        const pk = btn.getAttribute("data-hm-period") || "";
        STATE.cockpitReportType = k;
        const tList = ((STATE.cockpit?.periodic_reports || {})[k]) || [];
        const foundIdx = tList.findIndex(x => String(x.period_key) === pk);
        STATE.cockpitReportIdx = foundIdx >= 0 ? foundIdx : 0;
        STATE.cockpitGenPeriod = pk;
        renderBuyerCockpit();
      });
    });

    main.querySelectorAll("[data-hm-use-date]").forEach(btn => {
      btn.addEventListener("click", () => {
        const d = btn.getAttribute("data-hm-use-date") || "";
        if (!d) return;
        const rk = STATE.cockpitReportType || "daily";
        if (rk === "daily") {
          STATE.cockpitGenPeriod = d;
        } else if (rk === "monthly") {
          STATE.cockpitGenPeriod = d.slice(0, 7);
        } else {
          // Convert YYYY-MM-DD to ISO YYYY-Www for <input type="week">
          const dt = new Date(`${d}T12:00:00Z`);
          const dayNum = (dt.getUTCDay() + 6) % 7;
          dt.setUTCDate(dt.getUTCDate() - dayNum + 3);
          const firstThu = new Date(Date.UTC(dt.getUTCFullYear(), 0, 4));
          const wkNo = 1 + Math.round(((dt - firstThu) / 86400000 - 3 + ((firstThu.getUTCDay() + 6) % 7)) / 7);
          STATE.cockpitGenPeriod = `${dt.getUTCFullYear()}-W${String(wkNo).padStart(2, "0")}`;
        }
        renderBuyerCockpit();
      });
    });

    const rptHistSel = document.getElementById("sel-rpt-history");
    if (rptHistSel) {
      rptHistSel.addEventListener("change", e => {
        STATE.cockpitReportIdx = Number(e.target.value || 0);
        renderBuyerCockpit();
      });
    }

    main.querySelectorAll(".chk-review-ad").forEach(chk => {
      chk.addEventListener("change", () => {
        if (chk.checked) STATE.selectedAdsForReview.add(chk.value);
        else STATE.selectedAdsForReview.delete(chk.value);
      });
    });

    const sendBtn = document.getElementById("btn-send-selected-review");
    if (sendBtn) {
      sendBtn.addEventListener("click", () => {
        const ids = Array.from(STATE.selectedAdsForReview);
        STATE.reviewMountedSelection = { selected_ad_ids: ids };
        switchTab("my_review_growth");
      });
    }

    main.querySelectorAll("[data-cp-quick-q]").forEach(btn => {
      btn.addEventListener("click", () => {
        runCockpitEmbeddedChatTurn(btn.getAttribute("data-cp-quick-q"), defaultCockpitSid);
      });
    });

    document.getElementById("btn-cp-chat-reset")?.addEventListener("click", () => {
      _detachActiveCockpitStream();
      STATE.cockpitChatSession = null;
      _saveCockpitChatSessId("");
      renderBuyerCockpit();
    });

    document.getElementById("form-cockpit-chat")?.addEventListener("submit", e => {
      e.preventDefault();
      const q = String(new FormData(e.target).get("question") || "").trim();
      if (q) runCockpitEmbeddedChatTurn(q, defaultCockpitSid);
    });

    main.querySelectorAll("[data-gen-rpt]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const genType = btn.getAttribute("data-gen-rpt");
        const rptName = genType === "MONTHLY" ? "月报" : (genType === "WEEKLY" ? "周报" : "日报");
        const chosenPeriod = String(document.getElementById("inp-gen-period")?.value || STATE.cockpitGenPeriod || "").trim();
        try {
          await withAiLoading(btn, {
            label: `AI 生成${rptName}中`,
            stages: [
              `正在全量重算区间内广告五段漏斗、分国单价与实付订单…`,
              `AI 正在结合团队铁律本撰写${rptName}复盘与可执行动作…`,
              `正在落盘归档并刷新报告生成热力图…`,
            ],
          }, async () => {
            const tabAtStart = STATE.activeTab;
            const reqPayload = { user_id: h.user_id, report_type: genType };
            if (chosenPeriod) reqPayload.period_key = chosenPeriod;
            const genResp = await callAiAsync("/api/reports/generate", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(reqPayload),
            }, `生成${rptName}`);
            toast(`✅ AI ${rptName}（${genResp?.report?.period_key || chosenPeriod || "最新"}）已生成并记入热力图`);
            const qPrev = STATE.previewUserId ? `&preview_user_id=${encodeURIComponent(STATE.previewUserId)}` : "";
            const qCustom = (STATE.cockpitRange === "custom" && STATE.cockpitStartDate)
              ? `&start_date=${encodeURIComponent(STATE.cockpitStartDate)}&end_date=${encodeURIComponent(STATE.cockpitEndDate || STATE.cockpitStartDate)}`
              : "";
            STATE.cockpit = await api(`/api/me/cockpit?range=${encodeURIComponent(STATE.cockpitRange)}${qCustom}${qPrev}`);
            STATE.cockpitPeriodBoard = STATE.cockpit?.period_board || null;
            const rkLow = genType === "MONTHLY" ? "monthly" : (genType === "WEEKLY" ? "weekly" : "daily");
            const newList = (STATE.cockpit?.periodic_reports || {})[rkLow] || [];
            const newPk = genResp?.report?.period_key || chosenPeriod;
            const hitIdx = newPk ? newList.findIndex(x => String(x.period_key) === String(newPk)) : 0;
            STATE.cockpitReportIdx = hitIdx >= 0 ? hitIdx : 0;
            if (genResp?.report?.generation_event?.generated_date_pt) {
              STATE.cockpitHeatmapDate = genResp.report.generation_event.generated_date_pt;
            }
            if (STATE.activeTab === tabAtStart) renderBuyerCockpit();
          });
        } catch (err) { toast(err.message); }
      });
    });

    main.querySelectorAll("[data-rpt-id]").forEach(chk => {
      chk.addEventListener("change", async () => {
        try {
          await api(`/api/reports/${chk.getAttribute("data-rpt-id")}/check-action`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action_index: Number(chk.getAttribute("data-act-idx")), done: chk.checked }),
          });
          toast("待办打卡状态已保存");
          await reloadCockpitRange();
        } catch (err) { toast(err.message); }
      });
    });

    main.querySelectorAll("[data-go-tab]").forEach(btn => {
      btn.addEventListener("click", () => switchTab(btn.getAttribute("data-go-tab")));
    });
    main.querySelectorAll("[data-copy-txt]").forEach(btn => {
      btn.addEventListener("click", () => copyText(btn.getAttribute("data-copy-txt"), btn));
    });
    bindInteractiveChartLayer(main);
    bindAiFeedbackEvents(main);
    bindBattlePlanRegenButtons(main);
    bindMarkAccountDeadButtons(main);
    bindPrescriptionAndVocEvents(main, defaultCockpitSid, () => renderBuyerCockpit());
  }

  function formatSiteMetaRules(siteObj) {
    const s = siteObj || {};
    const hasCloak = s.has_cloak_enabled !== 0 && s.has_cloak_enabled !== false;
    const ageRange = s.default_age_range || "30-65+";
    const rawDevs = Array.isArray(s.allowed_devices) && s.allowed_devices.length ? s.allowed_devices : ["mobile"];
    const rawPubs = Array.isArray(s.allowed_publishers) && s.allowed_publishers.length ? s.allowed_publishers : ["facebook", "instagram"];
    const devMap = { mobile: "移动设备", desktop: "桌面设备" };
    const pubMap = { facebook: "Facebook", instagram: "Instagram", audience_network: "Audience Network", messenger: "Messenger" };
    const devLabels = rawDevs.map(d => devMap[String(d).toLowerCase()] || d);
    const pubLabels = rawPubs.map(p => pubMap[String(p).toLowerCase()] || p);
    const pubLower = new Set(rawPubs.map(p => String(p).toLowerCase()));
    const excludedPubs = [
      !pubLower.has("audience_network") ? "Audience Network" : null,
      !pubLower.has("messenger") ? "Messenger" : null,
    ].filter(Boolean);
    const devRuleCn = (rawDevs.length === 1 && String(rawDevs[0]).toLowerCase() === "mobile")
      ? "设备仅勾【移动设备】（取消桌面设备）"
      : `设备勾选【${devLabels.join(" + ")}】`;
    const pubRuleCn = `平台只勾【${pubLabels.join(" + ")}】${excludedPubs.length ? `（取消 ${excludedPubs.join(" 与 ")}）` : ""}`;
    return {
      hasCloak,
      ageRange,
      devRuleCn,
      pubRuleCn,
      placementBadgeHtml: hasCloak
        ? `<span class="pill-err">只勾手机端 · 只勾 FB + IG</span>`
        : `<span class="pill-tag">${esc(devLabels.join("+"))} · ${esc(pubLabels.join("+"))}</span>`,
      placementInlineCn: hasCloak
        ? `手动版位：只勾「移动设备」 + 只勾「Facebook + Instagram」`
        : `版位：${devRuleCn} · ${pubRuleCn}`,
    };
  }

  function bindBattlePlanRegenButtons(container) {
    if (!container) return;
    container.querySelectorAll("[data-regen-battle-plan]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.regenBattlePlan;
        if (!sid || btn.disabled) return;
        try {
          await withAiLoading(btn, {
            label: "AI 推演方案中",
            stages: [
              `正在读取四层进化知识库与 ${sid} 今日瞬时盘面…`,
              `正在锁定跨站排他 80/20 防撞处方槽位…`,
              `Gemini 4 首席操盘官正在后台拍板预算分仓与建组指令…`,
            ],
            subHint: "后台异步推演中，可自由切换其他页面，完成后自动通知",
          }, async () => {
            const tabAtStart = STATE.activeTab;
            await callAiAsync("/api/battle-plan/generate", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ site_id: sid, force: true }),
            }, `${sid} 作战方案推演`);
            await refreshWorkbenchData();
            toast(`✅ ${sid} 今日 AI 预算与图文作战方案已在后台拍板完成`);
            if (STATE.activeTab === tabAtStart) renderActiveTab();
          });
        } catch (err) {
          toast("重算失败：" + err.message);
        }
      });
    });
  }

  // =========================================================================
  // BUYER TAB 2: 今日上传与任务指引（16:00 传表 → AI 首席操盘官预算与图文作战表 → 2026.11 四步防坑填法）
  // =========================================================================
  function renderBuyerTodayTasks() {
    const main = document.getElementById("app-main");
    const sites = STATE.wb.sites || [];
    const allAccounts = STATE.wb.ad_accounts || [];
    const allAccountsFull = STATE.wb.ad_accounts_all || allAccounts;
    const clock = STATE.wb.clock || {};
    const blueprints = STATE.wb.battle_blueprints_1600 || [];
    const selectedUploadSiteId = (STATE.csvUploadSiteId && sites.some(s => s.site_id === STATE.csvUploadSiteId))
      ? STATE.csvUploadSiteId
      : ((sites[0] && sites[0].site_id) || "");
    const curReceiptSid = STATE.csvReceipt?.upload_joint_diagnosis?.site_id || STATE.csvReceipt?.site_id || "";
    if (!STATE.csvReceipt || (selectedUploadSiteId && curReceiptSid && curReceiptSid !== selectedUploadSiteId)) {
      hydratePersistedUploadDiagnosis(selectedUploadSiteId);
    }
    const r = STATE.csvReceipt;
    const selSiteObj = sites.find(s => s.site_id === selectedUploadSiteId) || {};
    const defaultAttrMode = String(selSiteObj.site_status || "").toUpperCase() === "RETIRED_LEGACY" ? "LEGACY_UNBOUND" : "BOUND_VERIFIED";

    const operableAccountsAll = allAccountsFull.filter(isOperableAdAccount);
    const acctNameMap = {};
    allAccountsFull.forEach(a => {
      if (a && a.ad_account_id) acctNameMap[a.ad_account_id] = a.account_name || a.ad_account_id;
    });
    const displayAcctName = rawId => {
      const s = String(rawId || "").trim();
      if (!s) return "-";
      return s.split(/\s*\/\s*/).map(tok => acctNameMap[tok] || tok).join(" / ");
    };

    const renderAcctOpts = sid => {
      const list = getOperableAdAccountsForSite(sid);
      if (!list.length) {
        return `<option value="">暂无可用在投广告账户 — 请点右上角「+ 手动添加账户」</option>`;
      }
      const preferred = STATE.selectedCsvAdAccountId;
      return `<option value="">请选择具体广告账户（必选）…</option>` +
        list.map((a, idx) => {
          const isSel = preferred ? (a.ad_account_id === preferred) : (list.length === 1 && idx === 0);
          return `<option value="${esc(a.ad_account_id)}" data-operable="1" ${isSel ? "selected" : ""}>${esc(formatAdAccountOptionLabel(a))}</option>`;
        }).join("");
    };

    const renderSiteActionPlan = bp => {
      const pauseList = bp.pause_immediately_ads || [];
      const scaleList = bp.scale_plus20_winners || [];
      const overCapList = bp.cost_over_cap_ads || [];
      const holdTechList = bp.hold_check_tech_ads || [];
      const protectedList = bp.protected_surviving_ads || [];
      const unboundList = bp.unbound_reclaim_ads || [];
      const hasAnyOld = pauseList.length || scaleList.length || overCapList.length || holdTechList.length || protectedList.length || unboundList.length;
      const rules = formatSiteMetaRules(bp);
      const aiPlan = bp.ai_battle_plan || {};
      const adsetRows = aiPlan.adset_rows || [];
      const fourStepSop = aiPlan.meta_setup_steps || aiPlan.four_step_meta_sop || [];
      const isLiveAiPlan = aiPlan.engine_mode === "GEMINI_PRO_CHIEF_STRATEGIST";
      const prPart = Number(bp.feeder_pr_abo_usd || 0) > 0 ? ` + 波多黎各副仓 <strong>$${bp.feeder_pr_abo_usd}</strong>` : "";

      const rxMap = {};
      ((STATE.rxBundle && STATE.rxBundle.prescriptions) || []).forEach(rx => {
        if (rx && rx.prescription_id) rxMap[rx.prescription_id] = rx;
      });
      const usRowsCnt = adsetRows.filter(r => String(r.country_code || "US").toUpperCase() !== "PR").length;
      const prRowsCnt = adsetRows.filter(r => String(r.country_code || "").toUpperCase() === "PR").length;
      const mainUsd = Number(bp.main_cbo_70pct_usd || 0);
      const protUsd = Number(bp.protected_abo_running_usd || 0);
      const usUsd = Number(bp.new_abo_total_usd || 0);
      const prUsd = Number(bp.feeder_pr_abo_usd || 0);
      const rationaleTxt = aiPlan.dual_layer_rationale_cn || bp.structure_decision_reason_cn || "";

      const siteMetaObj = sites.find(s => s.site_id === bp.site_id) || {};
      const defaultCapUsd = Number(bp.default_daily_budget_cap_usd ?? siteMetaObj.default_daily_budget_cap_usd ?? bp.daily_budget_cap_usd ?? 250);
      const overrideCapUsd = (bp.admin_override_budget_cap_usd != null)
        ? Number(bp.admin_override_budget_cap_usd)
        : (siteMetaObj.admin_override_budget_cap_usd != null ? Number(siteMetaObj.admin_override_budget_cap_usd) : null);
      const effectiveCapUsd = Number(bp.effective_budget_cap_usd ?? bp.daily_budget_cap_usd ?? (overrideCapUsd != null ? overrideCapUsd : defaultCapUsd));
      const isAdminUser = STATE.user?.role === "ADMIN";

      return `
        <div class="stage-box" style="gap:12px;">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
              <h2 class="section-title" style="margin:0;">📊 ${esc(bp.site_display_name)} · 今日预算与建组</h2>
              <span class="${isLiveAiPlan ? "pill-ok" : "pill-tag"}">今日方案</span>
            </div>
            <div class="chip-row">
              ${isAdminUser ? `<button type="button" class="lumi-btn lumi-btn--small" data-admin-edit-cap="${esc(bp.site_id)}">✏️ 修改预算上限</button>` : ""}
              <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-regen-battle-plan="${esc(bp.site_id)}">🔄 重新生成</button>
            </div>
          </div>

          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div class="chip-row small" style="flex-wrap:wrap; gap:6px;">
              <span class="pill-warn">今日共投 <strong>$${bp.recommended_total_usd}</strong>（生效上限 USD ${effectiveCapUsd}）</span>
              <span class="pill-muted">默认预算上限：USD ${defaultCapUsd}</span>
              <span class="${overrideCapUsd != null ? "pill-ok" : "pill-tag"}">主管核定上限：${overrideCapUsd != null ? `USD ${overrideCapUsd}` : "未覆盖（沿用默认）"}</span>
              ${mainUsd > 0 ? `<span class="pill-ok">主力广告 <strong>$${mainUsd}</strong></span>` : ""}
              ${protUsd > 0 ? `<span class="pill-muted">观察期广告 <strong>$${protUsd}</strong></span>` : ""}
              ${usUsd > 0 ? `<span class="pill-ok">美国 ${usRowsCnt || bp.new_abo_adsets_to_create || 0} 组共 <strong>$${usUsd}</strong></span>` : ""}
              ${prUsd > 0 ? `<span class="pill-tag">波多黎各 ${prRowsCnt || 1} 组 <strong>$${prUsd}</strong></span>` : ""}
            </div>
          </div>

          ${rationaleTxt ? `
            <details class="small">
              <summary style="cursor:pointer; color:var(--on-surface-variant);">查看为什么这么分预算 ▾</summary>
              <div class="recessed-box muted" style="white-space:pre-line; margin-top:6px; line-height:1.6;">${esc(rationaleTxt)}</div>
            </details>
          ` : ""}

          ${adsetRows.length ? `
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th style="width:195px;">广告组名（点一下复制）</th>
                    <th style="width:74px;">日预算</th>
                    <th style="width:86px;">投哪里</th>
                    <th style="width:165px;">用哪张图</th>
                    <th>画面长什么样</th>
                  </tr>
                </thead>
                <tbody>
                  ${adsetRows.map((row, rIdx) => {
                    const mRx = row.prescription_id ? rxMap[row.prescription_id] : null;
                    const isPr = String(row.country_code || "US").toUpperCase() === "PR";
                    const hookSell = (mRx && mRx.recommended_hook_tag)
                      ? `${mRx.recommended_hook_tag} × ${mRx.recommended_selling_tag || ""}`.replace(/\s*×\s*$/, "")
                      : (row.hook_selling_label_cn || _shortText(String(row.creative_and_probe_cn || "").replace(/^.*?(?:探针\s*\S+\s*\+?\s*|\[\d+%[^\]]*\]\s*)/, ""), 18) || `第 ${rIdx + 1} 张新图`);
                    const chips = (Array.isArray(row.locked_skin_chips) && row.locked_skin_chips.length)
                      ? row.locked_skin_chips
                      : (mRx && mRx.locked_skin_labels_cn
                        ? [
                            _shortSkin(mRx.locked_skin_labels_cn.camera_angle_cn),
                            _shortSkin(mRx.locked_skin_labels_cn.scene_carrier_cn),
                            _shortSkin(mRx.locked_skin_labels_cn.vial_arrangement_cn),
                            _shortSkin(mRx.locked_skin_labels_cn.cap_palette_cn),
                          ].filter(Boolean)
                        : []);
                    const skuLbl = row.sku_codes_label || (mRx && Array.isArray(mRx.recommended_skus)
                      ? mRx.recommended_skus.slice(0, 3).map(s => typeof s === "object" ? s.sku_code : s).filter(Boolean).join(" / ")
                      : "");
                    return `
                      <tr>
                        <td class="small">
                          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                            <strong class="mono" style="overflow-wrap:break-word; word-break:normal;">${esc(row.adset_standard_name).replace(/_/g, "_<wbr>")}</strong>
                            <button type="button" class="lumi-btn lumi-btn--small" style="padding:2px 6px; font-size:11px;" data-copy-txt="${esc(row.adset_standard_name)}">📋 复制</button>
                          </div>
                          <div class="muted" style="font-size:11px; margin-top:2px;">${isPr ? "波多黎各单独建系列 · 按组设日预算" : "新建广告组 · 按组设日预算"}</div>
                        </td>
                        <td class="mono"><strong>$${Number(row.daily_budget_usd || 0).toFixed(0)}</strong></td>
                        <td><span class="${isPr ? "pill-tag" : "pill-ok"}">${isPr ? "波多黎各" : "美国"}</span></td>
                        <td>
                          <div class="small"><strong>${esc(hookSell)}</strong></div>
                          ${row.prescription_id ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" style="margin-top:5px;" data-adopt-rx="${esc(row.prescription_id)}">去领链接 →</button>` : ""}
                        </td>
                        <td>
                          ${chips.length ? `
                            <div class="chip-row" style="gap:4px;">
                              ${chips.slice(0, 3).map(ch => `<span class="pill-muted">${esc(_shortSkin(ch))}</span>`).join("")}
                              ${skuLbl ? `<span class="small mono" style="color:var(--primary); font-weight:600;">瓶贴 ${esc(skuLbl)}</span>` : ""}
                            </div>
                          ` : `<div class="small muted">${esc(_shortText(String(row.visual_and_copy_mandate_cn || "").replace(/^严格执行[^：:]+[：:]/, "").replace(/[【】]/g, " "), 36))}</div>`}
                        </td>
                      </tr>
                    `;
                  }).join("")}
                </tbody>
              </table>
            </div>
          ` : `
            <div class="recessed-box small" style="padding:10px 12px; display:flex; align-items:center; gap:8px;">
              <span class="pill-ok">✅ 今日无需新建组</span>
              <span class="muted">当前在跑保护期广告已占满预算（$${protUsd} / 生效上限 USD ${effectiveCapUsd}），专心盯好下方在跑组即可。</span>
            </div>
          `}

          <!-- Facebook 后台设置防错核对（默认收起） -->
          <details class="recessed-box small" style="padding:8px 12px;">
            <summary style="cursor:pointer; list-style:none;">
              <div class="row-between" style="flex-wrap:wrap; gap:8px;">
                <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                  <strong>⚠️ Facebook 后台必核对：</strong>
                  ${rules.placementBadgeHtml}
                  <span class="muted">· 年龄 ${esc(rules.ageRange)} · 关掉「多广告主」和「AI 进阶创意」</span>
                </div>
                <span class="muted">展开图文步骤 ▾</span>
              </div>
            </summary>
            <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(240px, 1fr)); gap:8px; margin-top:10px;">
              ${fourStepSop.map(st => `
                <div class="stage-box" style="padding:10px; line-height:1.55;">
                  <div style="font-weight:700;">${esc(st.step_no)} ${esc(st.title_cn)}</div>
                  ${st.sub_badge_cn ? `<div class="small" style="color:var(--error); font-weight:600; margin-top:2px;">${esc(st.sub_badge_cn)}</div>` : ""}
                  <div class="small muted" style="margin-top:4px;">${renderSimpleMd(st.body_cn || "")}</div>
                </div>
              `).join("")}
            </div>
            <div class="chip-row" style="margin-top:8px;">
              <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-go-tab="creative_lab">去审新图 →</button>
              <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-go-tab="issue_link">去领专属链接 →</button>
            </div>
          </details>

          <!-- 存量在跑计划动作表 -->
          ${hasAnyOld ? `
            <div style="border-top:1px solid var(--stroke-default); padding-top:10px;">
              <div class="sub-title" style="margin-bottom:6px;">老广告需要处理</div>
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th style="width:128px;">建议操作</th><th style="width:125px;">账户</th><th>广告名称</th><th style="width:90px;">花费</th><th>原因</th></tr></thead>
                  <tbody>
                    ${pauseList.map(x => `
                      <tr>
                        <td><span class="pill-err">🛑 立即关停</span></td>
                        <td class="mono small">${esc(displayAcctName(x.ad_account_id))}</td>
                        <td><strong>${esc(x.ad_name).replace(/_/g, "_<wbr>")}</strong>${x.global_cr_id ? ` <span class="muted mono">(${esc(x.global_cr_id)})</span>` : ""}</td>
                        <td class="mono">$${Number(x.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">花钱不出单，关掉省预算</td>
                      </tr>
                    `).join("")}
                    ${scaleList.map(w => `
                      <tr>
                        <td><span class="pill-ok">🚀 表现好·稳跑</span></td>
                        <td class="mono small">${esc(displayAcctName(w.ad_account_id))}</td>
                        <td><strong>${esc(w.global_cr_id)}</strong></td>
                        <td class="mono">$${Number(w.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">${w.paid_orders_cnt > 0 ? `已成交 ${w.paid_orders_cnt} 单（每单 $${w.realized_cpa_usd ?? "-"}）` : `进站意向良好`} · 主力预算 <strong>$${bp.main_cbo_70pct_usd}/天</strong></td>
                      </tr>
                    `).join("")}
                    ${overCapList.map(c => `
                      <tr>
                        <td><span class="pill-warn">⚠️ 成本偏贵</span></td>
                        <td class="mono small">${esc(displayAcctName(c.ad_account_id))}</td>
                        <td><strong>${esc(c.global_cr_id)}</strong></td>
                        <td class="mono">$${Number(c.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">每单超预警线，先降预算别加钱</td>
                      </tr>
                    `).join("")}
                    ${holdTechList.map(h => `
                      <tr>
                        <td><span class="pill-warn">⚡ 先查网页</span></td>
                        <td class="mono small">${esc(displayAcctName(h.ad_account_id))}</td>
                        <td><strong>${esc(h.ad_name).replace(/_/g, "_<wbr>")}</strong></td>
                        <td class="mono">$${Number(h.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">网页打开率仅 ${h.clean_visit_rate_pct}%，先找技术看测速</td>
                      </tr>
                    `).join("")}
                    ${protectedList.map(p => `
                      <tr>
                        <td><span class="pill-tag">${esc(p.verdict_badge_cn || "🛡️ 刚上新·别动")}</span></td>
                        <td class="mono small">${esc(displayAcctName(p.ad_account_id))}</td>
                        <td><strong>${esc(p.global_cr_id)}</strong>${p.daily_budget_usd ? ` <span class="pill-muted mono">日预算 $${Number(p.daily_budget_usd).toFixed(0)}</span>` : ""}</td>
                        <td class="mono">$${Number(p.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">${Number(p.spend_usd || 0) <= 0 ? "已在跑待起量，48h 内先别改预算" : "刚跑不满 2 天，耐心等数据稳定"}</td>
                      </tr>
                    `).join("")}
                    ${unboundList.slice(0, 5).map(u => `
                      <tr>
                        <td><span class="pill-muted">🔗 补领编号</span></td>
                        <td class="mono small">${esc(displayAcctName(u.ad_account_id))}</td>
                        <td><strong>${esc(u.ad_name)}</strong></td>
                        <td class="mono">$${Number(u.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">广告名缺 C 编号，去【生成投放链接】归位</td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
              </div>
              ${renderDeadAccountResurrectionsHtml(bp.dead_account_resurrections || [], false)}
            </div>
          ` : `
            <div class="small muted" style="display:flex; align-items:center; gap:6px;">
              <span class="pill-ok">✅ 老广告不用动</span> 今天没有需要关停或改预算的旧计划
            </div>
            ${renderDeadAccountResurrectionsHtml(bp.dead_account_resurrections || [], false)}
          `}
        </div>
      `;
    };

    main.innerHTML = `
      <div class="bento-main-side">
        <!-- Left Main Column: Daily Budget & Adset Execution Blueprint -->
        <div class="bento-stack">
          ${blueprints.map(renderSiteActionPlan).join("")}
        </div>

        <!-- Right Utility Rail: Slim CSV Upload + WhatsApp VoC -->
        <div class="bento-stack">
          <div class="stage-box" style="gap:10px;">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <h2 class="section-title" style="margin:0;">📤 上传昨天的 Facebook 报表</h2>
              <span class="pill-tag small">每天下午 4 点传一次</span>
            </div>

            <form id="form-csv-upload" style="display:flex; flex-direction:column; gap:10px;">
              <div class="field">
                <label>选择店铺</label>
                <select class="input" name="site_id" id="sel-task-site-id">${sites.map(s => `<option value="${esc(s.site_id)}" data-site-status="${esc(s.site_status || "ACTIVE")}" ${s.site_id === selectedUploadSiteId ? "selected" : ""}>${esc(s.site_display_name)}${s.site_status === "RETIRED_LEGACY" ? " (老站)" : ""}</option>`).join("")}</select>
              </div>
              <div class="field">
                <div class="row-between" style="gap:6px; flex-wrap:wrap;">
                  <label>选择具体广告账户（必选）*</label>
                  <div class="chip-row" style="gap:4px;">
                    <button type="button" id="btn-manual-add-account" class="lumi-btn lumi-btn--accent lumi-btn--small" style="padding:2px 9px; font-size:11.5px;">+ 手动添加账户</button>
                    <button type="button" id="btn-manage-ad-accounts" class="lumi-btn lumi-btn--tonal lumi-btn--small" style="padding:2px 9px; font-size:11.5px;">管理账户</button>
                  </div>
                </div>
                <select class="input" name="ad_account_id" id="sel-task-ad-account-id" required>${renderAcctOpts(selectedUploadSiteId)}</select>
              </div>
              <div class="field">
                <label>选择从 Facebook 导出的表格（CSV / Excel）*</label>
                <div class="csv-file-row">
                  <input class="input" type="file" name="file" id="inp-task-csv-file" accept=".csv,.xlsx,.tsv" required>
                  <button type="button" id="btn-csv-fields-guide" class="lumi-btn lumi-btn--tonal lumi-btn--small csv-guide-btn" title="查看 Meta 广告后台导出报表所需字段的多语言搜索关键词（中 / 英 / 越南语）">📋 字段搜索词</button>
                </div>
              </div>
              <label class="small" style="display:flex; align-items:center; gap:6px; cursor:pointer; color:var(--on-surface-variant);">
                <input type="checkbox" name="sync_store_bridge" value="1" checked>
                同时拉取该站独立站最新订单与访客真值（Meta × 独立站联合分析）
              </label>
              <button type="submit" class="lumi-btn lumi-btn--accent" style="justify-content:center; height:38px;">上传并生成联合 AI 研判</button>

              <details class="small">
                <summary style="cursor:pointer; color:var(--on-surface-variant); font-weight:500;">⚙️ 高级选项（默认不用改）</summary>
                <div class="task-csv-grid" style="margin-top:8px;">
                  <div class="field">
                    <label>报表类型</label>
                    <select class="input" name="snapshot_kind">
                      <option value="DAILY_CANONICAL">昨日完整报表</option>
                      <option value="INTRADAY_DIFF">盘中临时表</option>
                    </select>
                  </div>
                  <div class="field">
                    <label>网站类型</label>
                    <select class="input" name="attribution_mode" id="sel-task-attr-mode">
                      <option value="BOUND_VERIFIED" ${defaultAttrMode === "BOUND_VERIFIED" ? "selected" : ""}>带追踪码的新站</option>
                      <option value="LEGACY_UNBOUND" ${defaultAttrMode === "LEGACY_UNBOUND" ? "selected" : ""}>老网站历史数据</option>
                    </select>
                  </div>
                  <div class="field">
                    <label>账户状态</label>
                    <select class="input" name="account_status" id="sel-task-acct-status">
                      <option value="AUTO" selected>自动识别</option>
                      <option value="ACTIVE">正常在投</option>
                      <option value="LEGACY_READONLY">已停用旧户</option>
                      <option value="BANNED">已封禁账户</option>
                    </select>
                  </div>
                </div>
                <label class="small" style="display:flex; align-items:center; gap:6px; cursor:pointer; margin-top:8px; color:var(--signal-warn);">
                  <input type="checkbox" name="allow_incomplete_columns" value="1">
                  强制放行缺失 Ad ID / 非广告层级表（默认拦截以防汇总行串户；应急先传后，改传含 Ad ID 广告层全表会自动覆盖去重）
                </label>
              </details>
            </form>

            <details class="small">
              <summary style="cursor:pointer; color:var(--on-surface-variant); font-weight:500;">其他工具：刷新网站订单 / 批量归档已封账户</summary>
              <div style="display:flex; flex-direction:column; gap:8px; margin-top:8px;">
                <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
                  <button type="button" id="btn-pull-store-bridge" class="lumi-btn lumi-btn--tonal lumi-btn--small">🔄 刷新店铺最新订单</button>
                  <form id="form-store-export" style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
                    <select class="input" name="attribution_mode" style="width:auto; font-size:12px; padding:4px 8px;">
                      <option value="BOUND_VERIFIED" ${defaultAttrMode === "BOUND_VERIFIED" ? "selected" : ""}>新站订单</option>
                      <option value="LEGACY_UNBOUND" ${defaultAttrMode === "LEGACY_UNBOUND" ? "selected" : ""}>老站订单</option>
                    </select>
                    <input class="input" type="file" name="file" accept=".json,.csv" required style="width:170px; font-size:12px; padding:4px;">
                    <button type="submit" class="lumi-btn lumi-btn--small">导入离线包</button>
                  </form>
                </div>
                ${operableAccountsAll.length ? `
                  <div class="recessed-box" style="gap:6px;">
                    <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                      <strong>批量归档已停用/封禁账户</strong>
                      <div class="chip-row">
                        <label><input type="checkbox" id="chk-buyer-batch-legacy" checked> 标为老站记录</label>
                        <button type="button" id="btn-buyer-batch-archive" class="lumi-btn lumi-btn--danger lumi-btn--small">批量归档</button>
                      </div>
                    </div>
                    <div class="chip-row">
                      ${operableAccountsAll.map(a => `
                        <label class="pill-tag mono" style="cursor:pointer; display:inline-flex; align-items:center; gap:4px;">
                          <input type="checkbox" class="chk-buyer-acct-batch" value="${esc(a.ad_account_id)}">
                          ${esc(a.ad_account_id)} (${esc(a.account_status_cn || a.account_status)})
                        </label>
                      `).join("")}
                    </div>
                  </div>
                ` : ""}
              </div>
            </details>

            ${r && !r.restored_from_db ? `
              <div class="proposal-box small" style="margin-top:2px; padding:8px 10px;">
                <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                  <strong>✅ 上传成功：导入 ${r.inserted_rows} 条广告数据</strong>
                  <div class="chip-row">
                    <span class="pill-ok">匹配 ${r.matched_creatives_count} 张图</span>
                    ${r.store_bridge_sync ? `<span class="${r.store_bridge_sync.ok ? "pill-ok" : "pill-warn"}">${r.store_bridge_sync.ok ? `已同步独立站 ${r.store_bridge_sync.orders_ingested || 0} 笔单` : "独立站同步未连通"}</span>` : ""}
                  </div>
                </div>
                ${Array.isArray(r.missing_recommended_columns) && r.missing_recommended_columns.length ? `
                  <div class="small" style="margin-top:6px; color:var(--signal-warn);">
                    ⚠️ 本表缺少部分推荐列（不影响已导入数据，建议在 Meta 自定义列预设里补勾）：${esc(r.missing_recommended_columns.join("、"))}
                  </div>
                ` : ""}
              </div>
            ` : ""}
          </div>

          ${renderVocGoldmineHtml(selectedUploadSiteId)}
        </div>
      </div>

      ${r?.upload_joint_diagnosis ? renderPostUploadJointDiagnosisCardHtml(r.upload_joint_diagnosis, r) : ""}

      ${renderPrescriptionCardsHtml(selectedUploadSiteId)}
    `;

    document.getElementById("sel-task-site-id")?.addEventListener("change", e => {
      STATE.csvUploadSiteId = e.target.value;
      hydratePersistedUploadDiagnosis(e.target.value);
      renderBuyerTodayTasks();
    });

    document.getElementById("sel-task-ad-account-id")?.addEventListener("change", e => {
      const opt = e.target.selectedOptions?.[0];
      const stSel = document.getElementById("sel-task-acct-status");
      if (opt && opt.dataset.operable === "0" && stSel) {
        stSel.value = "LEGACY_READONLY";
      }
    });

    document.getElementById("inp-task-csv-file")?.addEventListener("change", e => {
      const file = e.target.files?.[0];
      if (!file || !/\.csv$/i.test(file.name)) return;
      const reader = new FileReader();
      reader.onload = () => {
        const txt = String(reader.result || "");
        const dates = txt.match(/20\d{2}-\d{2}-\d{2}/g) || [];
        if (!dates.length) return;
        const maxD = dates.sort().slice(-1)[0];
        const ageDays = (Date.now() - Date.parse(maxD + "T12:00:00Z")) / 86400000;
        const chosenAcc = document.getElementById("sel-task-ad-account-id")?.value || "";
        const knownActive = allAccountsFull.some(a => a.ad_account_id === chosenAcc && a.account_is_operable !== false);
        const stSel = document.getElementById("sel-task-acct-status");
        if (ageDays > 5 && !knownActive && stSel) {
          stSel.value = "LEGACY_READONLY";
        }
      };
      reader.readAsText(file.slice(0, 8192));
    });

    document.getElementById("btn-buyer-batch-archive")?.addEventListener("click", async () => {
      const ids = Array.from(main.querySelectorAll(".chk-buyer-acct-batch:checked")).map(c => c.value);
      if (!ids.length) { toast("请先勾选要归档的历史死户"); return; }
      const markLeg = Boolean(document.getElementById("chk-buyer-batch-legacy")?.checked);
      try {
        const res = await api("/api/ad-accounts/batch-status", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            ad_account_ids: ids,
            account_status: "LEGACY_READONLY",
            mark_legacy_unbound: markLeg,
            status_reason: "批量归档历史停用死户",
          }),
        });
        await refreshWorkbenchData();
        toast(`已批量归档 ${res.updated_count} 个历史死户，已熔断全部无效关停建议`);
        renderBuyerTodayTasks();
      } catch (err) { toast(err.message); }
    });

    main.querySelectorAll("[data-admin-edit-cap]").forEach(btn => {
      btn.addEventListener("click", () => {
        const sid = btn.dataset.adminEditCap;
        const sObj = sites.find(x => x.site_id === sid);
        if (sObj) openAdminBudgetCapModal(sObj, () => renderBuyerTodayTasks());
      });
    });

    document.getElementById("btn-manual-add-account")?.addEventListener("click", () => {
      const sid = document.getElementById("sel-task-site-id")?.value || selectedUploadSiteId;
      openManualAdAccountModal(sid, null, newId => {
        if (newId) STATE.selectedCsvAdAccountId = newId;
        renderBuyerTodayTasks();
      });
    });

    document.getElementById("btn-manage-ad-accounts")?.addEventListener("click", () => {
      const sid = document.getElementById("sel-task-site-id")?.value || selectedUploadSiteId;
      openManageAdAccountsModal(sid, () => renderBuyerTodayTasks());
    });

    document.getElementById("btn-csv-fields-guide")?.addEventListener("click", () => {
      openMetaCsvFieldsGuideModal();
    });

    main.querySelectorAll("[data-go-tab]").forEach(btn => {
      btn.addEventListener("click", () => switchTab(btn.dataset.goTab));
    });
    main.querySelectorAll("[data-copy-txt]").forEach(btn => {
      btn.addEventListener("click", () => copyText(btn.dataset.copyTxt, btn));
    });
    bindBattlePlanRegenButtons(main);
    bindMarkAccountDeadButtons(main);
    bindPrescriptionAndVocEvents(main, selectedUploadSiteId, () => renderBuyerTodayTasks());

    document.getElementById("form-csv-upload").addEventListener("submit", async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const chosenAcct = String(fd.get("ad_account_id") || "").trim();
      if (!chosenAcct) {
        toast("请先选择具体的广告账户（必选）后再上传 CSV 报表");
        document.getElementById("sel-task-ad-account-id")?.focus();
        return;
      }
      const subBtn = e.target.querySelector('button[type="submit"]');
      try {
        await withAiLoading(subBtn, {
          label: "导入并对账中",
          stages: ["正在解析 Meta 报表并联合对账独立站订单与访客真值…"],
        }, async () => {
          const res = await api("/api/csv/upload", { method: "POST", body: fd });
          const uploadedSid = res?.upload_joint_diagnosis?.site_id || String(fd.get("site_id") || "");
          if (uploadedSid) STATE.csvUploadSiteId = uploadedSid;
          STATE.csvReceipt = { ...res, site_id: uploadedSid, restored_from_db: false, persisted_updated_at: new Date().toISOString() };
          STATE.csvAiVerdict = null;
          STATE.csvAiLoading = true;
          await refreshWorkbenchData();
          toast(`导入成功（账户 ${chosenAcct}）：${res.inserted_rows} 条记录，正在生成 Meta × 独立站 AI 联合研判…`);
          renderBuyerTodayTasks();
          triggerPostUploadAiVerdict(STATE.csvReceipt);
        });
      } catch (err) { toast("导入失败：" + err.message); }
    });

    document.getElementById("btn-csv-ai-rerun")?.addEventListener("click", () => {
      if (STATE.csvReceipt) triggerPostUploadAiVerdict(STATE.csvReceipt);
    });
    document.getElementById("btn-csv-to-review")?.addEventListener("click", async () => {
      const diag = STATE.csvReceipt?.upload_joint_diagnosis;
      if (diag) {
        STATE.pendingReviewQuestion = `请基于刚上传的【${diag.site_display_name}（${diag.date_range_pt}）】Meta 广告数据（花费 $${diag.meta_summary?.spend_usd || 0}、CTR ${diag.meta_summary?.ctr_pct || 0}%）与独立站真值（实付 ${diag.store_summary?.store_paid_orders || 0} 单、CAPI 差值 ${diag.store_summary?.capi_gap_orders || 0}），逐条拆解哪条计划该止损、哪条该保留观察、下一轮素材该怎么改？`;
      }
      await switchTab(STATE.user?.role === "ADMIN" ? "review_rules" : "my_review_growth");
    });

    document.getElementById("btn-pull-store-bridge")?.addEventListener("click", async () => {
      const sid = document.getElementById("sel-task-site-id")?.value || (sites[0] && sites[0].site_id);
      if (!sid) return;
      toast(`正在从 ${sid} 同步最新访客与订单…`);
      try {
        const res = await api(`/api/store/${encodeURIComponent(sid)}/pull-bridge`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ days: 7 }),
        });
        await refreshWorkbenchData();
        toast(res.ok ? `同步完成：订单 ${res.orders_ingested || 0} 笔 · 访客 ${res.visitors_ingested || 0} 条` : (res.note_cn || "站点未配置远程密钥"));
        renderBuyerTodayTasks();
      } catch (err) { toast("拉取失败：" + err.message); }
    });

    document.getElementById("form-store-export")?.addEventListener("submit", async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const sid = document.getElementById("sel-task-site-id")?.value || "";
      if (sid) fd.set("site_id", sid);
      try {
        const res = await api("/api/store/import-export", { method: "POST", body: fd });
        await refreshWorkbenchData();
        toast(`离线包导入完成：订单 ${res.orders_ingested || 0} 笔 · 访客 ${res.visitors_ingested || 0} 条`);
        renderBuyerTodayTasks();
      } catch (err) { toast("导入失败：" + err.message); }
    });
  }

  async function triggerPostUploadAiVerdict(receipt) {
    const diag = receipt?.upload_joint_diagnosis;
    if (!diag?.site_id) return;
    STATE.csvAiLoading = true;
    const bodyEl = document.getElementById("box-csv-ai-verdict");
    if (bodyEl) {
      bodyEl.innerHTML = `<div class="ai-skeleton-card"><div class="ai-skeleton-line w-40"></div><div class="ai-skeleton-line w-95"></div><div class="ai-skeleton-line w-65"></div></div>`;
    }
    try {
      const out = await api("/api/csv/upload-ai-diagnosis", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          site_id: diag.site_id,
          batch_id: receipt.batch_id || "",
          settlement_dates_pt: receipt.settlement_dates_pt || [],
        }),
      });
      STATE.csvAiVerdict = out;
      const nowIso = new Date().toISOString();
      if (STATE.csvReceipt) STATE.csvReceipt.persisted_updated_at = nowIso;
      if (!STATE.persistedUploadDiagnoses) STATE.persistedUploadDiagnoses = {};
      STATE.persistedUploadDiagnoses[diag.site_id] = {
        ...(STATE.persistedUploadDiagnoses[diag.site_id] || {}),
        site_id: diag.site_id,
        batch_id: receipt.batch_id || "",
        settlement_dates_pt: receipt.settlement_dates_pt || [],
        upload_joint_diagnosis: diag,
        ai_verdict: out,
        updated_at: nowIso,
      };
    } catch (err) {
      STATE.csvAiVerdict = { ok: false, verdict_md: `AI 研判暂时不可用：${err.message}` };
    } finally {
      STATE.csvAiLoading = false;
      const box = document.getElementById("box-csv-ai-verdict");
      if (box && STATE.csvAiVerdict) {
        box.innerHTML = `
          <div class="small" style="line-height:1.68;">${renderSimpleMd(STATE.csvAiVerdict.verdict_md || "")}</div>
          <div class="small muted" style="margin-top:6px;">${STATE.csvAiVerdict.ai_powered ? `🤖 模型：${esc(STATE.csvAiVerdict.model_used || "LLM")}` : "📐 规则引擎联合研判"} · 已持久化保存</div>
        `;
      }
    }
  }

  function renderPostUploadJointDiagnosisCardHtml(diag, receiptMeta) {
    const ms = diag.meta_summary || {};
    const ss = diag.store_summary || {};
    const f = diag.overall_fault || {};
    const rows = diag.ad_diagnostics || [];
    const tierA = ss.tier_a || {};
    const tierS = ss.tier_s || {};
    const tcAlerts = ss.tier_c_tech_alerts || [];
    const faultCls = f.fault_stage_code === "HEALTHY_SCALING" ? "pill-ok" : (f.fault_stage_code === "CASHIER_DROP_SHIELD" || f.fault_stage_code === "WARMING_OBSERVE" ? "pill-warn" : "pill-err");
    const aiV = STATE.csvAiVerdict;
    const savedAt = _fmtShortLocalDateTime(receiptMeta?.persisted_updated_at);

    return `
      <div class="stage-box" style="margin-top:14px; border:1px solid #93c5fd;">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div class="chip-row">
            <h2 class="section-title" style="margin:0;">📊 本次上传 · Meta × 独立站联合体检与 AI 研判</h2>
            <span class="pill-tag">${esc(diag.site_display_name)} · ${esc(diag.date_range_pt)}</span>
            <span class="${faultCls}">${esc(f.fault_stage_cn || "联合体检")}</span>
            ${savedAt ? `<span class="pill-ok" title="已持久化写入数据库，刷新页面或重新登录后自动恢复">💾 已存档 · ${esc(savedAt)}</span>` : ""}
          </div>
          <div class="chip-row">
            <button type="button" id="btn-csv-ai-rerun" class="lumi-btn lumi-btn--small">🔄 刷新 AI 研判</button>
            <button type="button" id="btn-csv-to-review" class="lumi-btn lumi-btn--accent lumi-btn--small">带着这批数据去深度复盘 →</button>
          </div>
        </div>

        ${diag.attribution_warning_cn ? `<div class="banner-info small">${esc(diag.attribution_warning_cn)}</div>` : ""}
        ${tcAlerts.length ? tcAlerts.map(a => `<div class="banner-err small">${esc(a.message_cn)}</div>`).join("") : ""}

        <div class="pen8d-kv-grid" style="margin-top:4px;">
          <div class="pen8d-kv-cell">
            <div class="k">Meta 前端（${ms.ads_count || 0} 条 · 精确归因 ${ms.bound_verified_count || 0}）</div>
            <div class="v mono">花费 $${Number(ms.spend_usd || 0).toFixed(2)} · CPM $${Number(ms.cpm_usd || 0).toFixed(1)} · CTR ${Number(ms.ctr_pct || 0).toFixed(2)}%</div>
          </div>
          <div class="pen8d-kv-cell">
            <div class="k">独立站真实访客质量</div>
            <div class="v mono">${ss.visitors_source_mode !== "EMPTY" ? `真实访客 ${tierS.clean_visit_ratio_pct ?? 0}% · 高端设备 ${tierA.flagship_device_pct ?? 0}%${ss.visitors_total_n ? ` · 共 ${ss.visitors_total_n} 人` : ""}` : "待新探针 ?cr= 产生实流量"}</div>
          </div>
          <div class="pen8d-kv-cell">
            <div class="k">独立站后端成交 & 收银台付款率</div>
            <div class="v mono">实付 ${ss.store_paid_orders || 0} 单 ($${fmtUsd(ss.store_paid_revenue_usd)}) · 未付 ${ss.store_unpaid_checkouts || 0} 笔${ss.cashier_pay_rate_pct != null ? ` · 付款率 ${ss.cashier_pay_rate_pct}%` : ""}</div>
          </div>
          <div class="pen8d-kv-cell">
            <div class="k">CAPI 回传差值（站内实付 − Meta 面板）</div>
            <div class="v mono">${(ss.capi_gap_orders || 0) >= 3 ? `<span style="color:var(--error);">漏传 +${ss.capi_gap_orders} 单</span>` : `${(ss.capi_gap_orders || 0) >= 0 ? "+" : ""}${ss.capi_gap_orders || 0} 单（正常）`}</div>
          </div>
        </div>

        <div class="recessed-box" style="margin-top:8px; border-left:4px solid #2563eb; background:#f8fbff;">
          <div class="row-between" style="margin-bottom:6px;">
            <strong>🤖 AI 联合研判结论（结合 Meta 报表 + 独立站订单与访客明细）</strong>
            <span class="small muted">单均预警线 $${fmtUsd(diag.breakeven_cpa_usd || 100)}/单</span>
          </div>
          <div id="box-csv-ai-verdict">
            ${STATE.csvAiLoading
              ? `<div class="ai-skeleton-card"><div class="ai-skeleton-line w-40"></div><div class="ai-skeleton-line w-95"></div><div class="ai-skeleton-line w-65"></div></div>`
              : (aiV
                ? `<div class="small" style="line-height:1.68;">${renderSimpleMd(aiV.verdict_md || "")}</div><div class="small muted" style="margin-top:6px;">${aiV.ai_powered ? `🤖 模型：${esc(aiV.model_used || "LLM")}` : "📐 规则引擎联合研判"} · 已持久化保存</div>`
                : `<div class="small muted">${esc(f.fault_stage_detail_cn || "")}</div>`)}
          </div>
        </div>

        ${rows.length ? `
          <details class="small" open style="margin-top:8px;">
            <summary style="cursor:pointer; font-weight:600; color:var(--primary);">📋 逐计划单日数据与赛马统一裁决明细（前 ${rows.length} 条 · 与上方老广告处理 100% 同源）</summary>
            <div class="table-wrap" style="margin-top:6px;">
              <table class="data-table">
                <thead><tr><th>计划 / 素材</th><th>本日 Meta 前端（含累计）</th><th>本日站内中后端</th><th>赛马统一裁决</th><th>下一步动作</th></tr></thead>
                <tbody>
                  ${rows.map(rw => {
                    const vBadge = rw.verdict_badge_cn || rw.fault_stage_cn;
                    const vStyle = rw.verdict_style || (rw.fault_stage_code === "HEALTHY_SCALING" ? "ok" : (rw.fault_stage_code === "CASHIER_DROP_SHIELD" || rw.fault_stage_code === "WARMING_OBSERVE" ? "warn" : "err"));
                    const vPillCls = vStyle === "ok" ? "pill-ok" : (vStyle === "err" ? "pill-err" : (vStyle === "warn" ? "pill-warn" : "pill-tag"));
                    const cumLine = (rw.cum_spend_usd != null && Number(rw.cum_spend_usd) > 0)
                      ? `<div class="small muted mono">累计 $${fmtUsd(rw.cum_spend_usd)}${rw.hours_elapsed != null ? ` · 已跑 ${Math.round(Number(rw.hours_elapsed))}h` : ""}${rw.cum_paid_orders != null ? ` · 累计 ${rw.cum_paid_orders} 单` : ""}</div>`
                      : "";
                    return `
                      <tr>
                        <td>
                          <div class="small"><strong>${esc(String(rw.ad_name || "-").slice(0, 38))}</strong></div>
                          <div class="small muted mono">${esc(rw.global_cr_id || "未绑探针")} · ${rw.attribution_mode === "BOUND_VERIFIED" ? "精确归因" : "老站未绑"}</div>
                        </td>
                        <td>
                          <div class="mono small">本日 $${fmtUsd(rw.spend_usd)} · CPM $${fmtUsd(rw.cpm_usd)} · CTR ${Number(rw.ctr_pct || 0).toFixed(2)}% · 频次 ${Number(rw.frequency || 0).toFixed(1)}</div>
                          ${cumLine}
                        </td>
                        <td class="mono small">访客 ${rw.clean_visits ?? 0} · 结账 ${rw.checkouts ?? 0} · 实付 <strong>${rw.paid_orders ?? 0}</strong></td>
                        <td><span class="${vPillCls}">${esc(_plainChineseGuide(vBadge))}</span></td>
                        <td class="small">${esc(_plainChineseGuide(rw.next_action_cn))}</td>
                      </tr>
                    `;
                  }).join("")}
                </tbody>
              </table>
            </div>
          </details>
        ` : ""}
      </div>
    `;
  }

  // =========================================================================
  // BUYER & ADMIN TAB: 素材解析与改优（并排对标外部素材库真图 · 对错清单 · AI 改图提示词）
  // =========================================================================
  function dataUriToBlob(dataUri) {
    const parts = String(dataUri || "").split(",");
    if (parts.length < 2) return null;
    const mimeMatch = parts[0].match(/:(.*?);/);
    const mime = mimeMatch ? mimeMatch[1] : "image/jpeg";
    const binStr = atob(parts[1]);
    const arr = new Uint8Array(binStr.length);
    for (let i = 0; i < binStr.length; i++) arr[i] = binStr.charCodeAt(i);
    return new Blob([arr], { type: mime });
  }

  function renderCreativeLab() {
    const main = document.getElementById("app-main");
    const sites = STATE.wb.sites || [];
    if (STATE.labMode !== "PRE_LAUNCH_DRAFT" && STATE.labMode !== "COMPETITOR_TEARDOWN") {
      STATE.labMode = "PRE_LAUNCH_DRAFT";
    }
    const isTeardown = STATE.labMode === "COMPETITOR_TEARDOWN";
    const res = STATE.labLastResult;
    const stagedExt = isTeardown ? STATE.labStagedExternal : null;
    const favData = STATE.adlibFavorites || { items: [], folders: [], favorites_count: 0, total_vault_count: 0 };
    const favFolders = favData.folders || [];
    const allFavItems = favData.items || [];
    const visibleFavItems = STATE.labFavFolder
      ? allFavItems.filter(it => (it.folder || "默认收藏") === STATE.labFavFolder)
      : allFavItems;
    const activeStagedIntelId = stagedExt?.intel_id ? Number(stagedExt.intel_id) : null;

    const favQuickStripHtml = isTeardown ? `
      <div class="fav-strip-box">
        <div class="row-between" style="flex-wrap:wrap; gap:6px;">
          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
            <span style="font-weight:700; font-size:12.5px;">⭐ 从外部素材收藏夹快速选用</span>
            <span class="pill-tag">${favData.favorites_count || 0} 张</span>
          </div>
          <div class="chip-row" style="gap:5px;">
            <button type="button" id="btn-lab-open-fav-picker" class="lumi-btn lumi-btn--small">展开筛选收藏夹</button>
            <button type="button" id="btn-lab-goto-favs" class="lumi-btn lumi-btn--small">管理收藏夹 →</button>
          </div>
        </div>
        ${allFavItems.length ? `
          <div class="chip-row" style="flex-wrap:wrap; gap:5px;">
            <button type="button" class="lumi-chip ${!STATE.labFavFolder ? "is-active" : ""}" data-lab-fav-folder="">全部 (${allFavItems.length})</button>
            ${favFolders.filter(f => f.cnt > 0 || f.name === STATE.labFavFolder).map(f => `
              <button type="button" class="lumi-chip ${STATE.labFavFolder === f.name ? "is-active" : ""}" data-lab-fav-folder="${esc(f.name)}">📁 ${esc(f.name)} (${f.cnt})</button>
            `).join("")}
          </div>
          ${visibleFavItems.length ? `
            <div class="fav-strip-scroll">
              ${visibleFavItems.slice(0, 16).map(it => {
                const isSel = activeStagedIntelId && activeStagedIntelId === Number(it.id);
                const tip = [it.page_name, it.folder ? `收藏夹：${it.folder}` : "", it.note ? `备注：${it.note}` : "", it.headline || ""].filter(Boolean).join(" · ");
                return `
                  <button type="button" class="fav-mini-card ${isSel ? "is-selected" : ""}" data-lab-pick-fav="${it.id}" title="${esc(tip)}">
                    <div class="fav-mini-thumb">
                      ${it.media_url ? `<img src="${esc(it.media_url)}" loading="lazy" alt="">` : `<span class="small muted">纯文案</span>`}
                      <span class="fav-mini-badge">${isSel ? "✓ 已选用" : `${it.max_running_days || 1}天`}</span>
                    </div>
                    <div class="fav-mini-meta">
                      <div class="fav-mini-title">${esc(it.page_name || "同行素材")}</div>
                      <div class="fav-mini-sub">${esc(it.note || it.folder || "默认收藏")}</div>
                    </div>
                  </button>
                `;
              }).join("")}
            </div>
          ` : `<div class="small muted">该收藏夹暂无素材，点上方切换其他分类或去外部素材库添加。</div>`}
        ` : `
          <div class="small muted">收藏夹还是空的：可在【外部素材库】点 <strong>⭐ 收藏</strong> 把心仪同行图收进来，以后在这里点一下缩略图就能直接拆解改图。</div>
        `}
      </div>
    ` : "";

    const selIdsSet = STATE.labSelectedIntelIds instanceof Set ? STATE.labSelectedIntelIds : new Set();
    const selFolder = STATE.labSelectedFolder || "";
    const manualPeerItems = selFolder
      ? allFavItems.filter(it => (it.folder || "默认收藏") === selFolder)
      : allFavItems;
    const manualPeerSelectorHtml = `
      <div class="lab-manual-peer-box">
        <div class="row-between" style="flex-wrap:wrap; gap:6px;">
          <div>
            <strong style="font-size:12.5px;">🎯 手动选择比对基准（可选 · 已关停自动同行匹配）</strong>
            <div class="small muted">不选则仅做本站独立质检；指定收藏夹或勾选收藏素材后，AI 才针对所选样本做深度构图与文案比对</div>
          </div>
          <div class="chip-row">
            ${(selFolder || selIdsSet.size > 0) ? `<button type="button" id="btn-lab-clear-peers" class="lumi-btn lumi-btn--small">清空选择</button>` : ""}
            <span class="pill-tag">${selIdsSet.size > 0 ? `已勾 ${selIdsSet.size} 张` : (selFolder ? `整夹：${esc(selFolder)}` : "未选择")}</span>
          </div>
        </div>
        <div class="field" style="margin:0;">
          <label class="small">方式 1：指定整个收藏夹（可选）</label>
          <select class="input" id="sel-lab-peer-folder" name="selected_folder_name">
            <option value="">不指定整个收藏夹（仅独立质检，或下方手选单张）</option>
            ${favFolders.map(f => `<option value="${esc(f.name)}" ${selFolder === f.name ? "selected" : ""}>📁 ${esc(f.name)} (${f.cnt} 张)</option>`).join("")}
          </select>
        </div>
        ${manualPeerItems.length ? `
          <div class="small muted">方式 2：勾选单张或多张收藏素材（点击卡片切换勾选）：</div>
          <div class="lab-peer-check-grid">
            ${manualPeerItems.slice(0, 18).map(it => {
              const checked = selIdsSet.has(String(it.id));
              return `
                <label class="lab-peer-check-item ${checked ? "is-checked" : ""}" data-lab-peer-card="${it.id}">
                  <div style="display:flex; align-items:center; justify-content:space-between; gap:4px;">
                    <input type="checkbox" class="chk-lab-peer-id" value="${it.id}" ${checked ? "checked" : ""}>
                    <span class="small muted">${it.max_running_days || 1}天</span>
                  </div>
                  ${it.media_url ? `<img src="${esc(it.media_url)}" loading="lazy" style="width:100%; height:64px; object-fit:cover; border-radius:5px;">` : `<div class="small muted" style="height:64px; display:flex; align-items:center; justify-content:center; background:#f1f5f9; border-radius:5px;">纯文案</div>`}
                  <div class="small" style="font-weight:600; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${esc(it.page_name || "")}">${esc(it.page_name || "同行收藏")}</div>
                  <div class="muted" style="font-size:11px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">📁 ${esc(it.folder || "默认收藏")}</div>
                </label>
              `;
            }).join("")}
          </div>
        ` : `<div class="small muted">暂无星标收藏素材，可先去【外部素材库】点 ⭐ 收藏后再回来勾选比对。</div>`}
      </div>
    `;

    main.innerHTML = `
      <div class="row-between" style="gap:10px;">
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
          <h2 class="section-title" style="margin:0;">素材解析与改优</h2>
          <div class="lumi-segmented-group" style="margin:0;">
            ${[
              ["PRE_LAUNCH_DRAFT", "审新图 & 领改图词"],
              ["COMPETITOR_TEARDOWN", "拆解同行好图"],
            ].map(([k, lbl]) => `<button type="button" class="lumi-segmented-btn ${STATE.labMode === k ? "is-active" : ""}" data-lab-mode="${k}">${lbl}</button>`).join("")}
          </div>
        </div>
        <span class="pill-ok">不限次数 · 审完直接领链接</span>
      </div>

      <div class="bento-side-main">
        <form id="form-creative-lab" class="stage-box">
          ${favQuickStripHtml}

          ${stagedExt ? `
            <div class="proposal-box" style="display:flex; gap:10px; align-items:center;">
              ${stagedExt.has_image ? `<img src="${esc(stagedExt.image_data_uri)}" style="width:68px; height:68px; object-fit:cover; border-radius:8px; border:1px solid #cbd5e1;">` : ""}
              <div style="flex:1; min-width:0;">
                <div class="small">
                  <strong>已载入同行参考素材：</strong>${esc(stagedExt.page_name || "-")}
                  ${stagedExt.favorite_folder ? `<span class="fav-folder-pill" style="margin-left:4px;">📁 ${esc(stagedExt.favorite_folder)}</span>` : ""}
                  <span class="mono muted">#${esc(stagedExt.ad_archive_id || "")}</span>
                </div>
                ${stagedExt.favorite_note ? `<div class="small" style="margin-top:2px; color:#92400e;">📝 备注：${esc(stagedExt.favorite_note)}</div>` : ""}
                <div class="small muted" style="margin-top:2px;">${esc(stagedExt.epistemic_note_cn || "用于拆解视觉构图与卖点，请按我方站点优势二创原创素材。")}</div>
              </div>
              <button type="button" id="btn-clear-staged-ext" class="lumi-btn lumi-btn--small">清除</button>
            </div>
          ` : ""}

          <div class="form-grid">
            <div class="field">
              <label>投放站点（用于核对站内在售 SKU、价格及本站收藏基准）</label>
              <select class="input" name="site_id" id="sel-lab-site-id">
                ${sites.map(s => `<option value="${esc(s.site_id)}" ${(STATE.labSiteId || sites[0]?.site_id) === s.site_id ? "selected" : ""}>${esc(s.site_display_name)}</option>`).join("")}
              </select>
            </div>
            <div class="field">
              <label>目标地区与文案语言</label>
              <select class="input" name="target_country">
                <option value="US" ${stagedExt?.country !== "PR" ? "selected" : ""}>US 美国（英文文案）</option>
                <option value="PR" ${stagedExt?.country === "PR" ? "selected" : ""}>PR 波多黎各（西语文案）</option>
              </select>
            </div>
          </div>

          <div class="field">
            <label>${stagedExt?.has_image ? "更换本地图片（可选，留空直接使用上方收藏原图）" : (STATE.labMode === "COMPETITOR_TEARDOWN" ? "上传同行广告原图 / 截图" : "上传待审图片")}</label>
            <input class="input" type="file" name="file" accept="image/*" ${!stagedExt?.has_image ? "required" : ""}>
          </div>
          <div class="field">
            <label>草稿主文案（可选，留空则自动生成 3 套现成文案）</label>
            <textarea class="input" name="primary_text" placeholder="可粘贴你准备用的文案让 AI 一起核对，或直接留空">${esc(stagedExt?.primary_text || "")}</textarea>
          </div>
          <div class="form-grid">
            <div class="field"><label>卡片标题 Headline（可选）</label><input class="input" name="headline_text" placeholder="可选" value="${esc(stagedExt?.headline_text || "")}"></div>
            <div class="field"><label>副标题 Description（可选）</label><input class="input" name="description_text" placeholder="可选" value="${esc(stagedExt?.description_text || "")}"></div>
          </div>
          <div class="field">
            <label>文案商业进攻尺度（3 套文体显著分化 + 合规红线兜底）</label>
            <select class="input" name="copy_intensity" id="sel-lab-copy-intensity">
              <option value="STANDARD" ${STATE.labCopyIntensity === "STANDARD" ? "selected" : ""}>标准商业尺度（稳健直卖）</option>
              <option value="AGGRESSIVE" ${(STATE.labCopyIntensity || "AGGRESSIVE") === "AGGRESSIVE" ? "selected" : ""}>进攻高转化尺度（推荐 · 暴击比价 + 现货逼单 + 行话极简）</option>
              <option value="BLITZ" ${STATE.labCopyIntensity === "BLITZ" ? "selected" : ""}>暴击高尺度（最强价格撕裂与硬核批发钩子）</option>
            </select>
          </div>
          ${manualPeerSelectorHtml}
          <button type="submit" class="lumi-btn lumi-btn--accent" style="justify-content:center;">开始解析素材并生成改图与多风格文案</button>
        </form>

        <div class="stage-box">
          <div class="row-between">
            <span class="sub-title">诊断结论与改图方案</span>
            ${res ? "" : '<span class="small muted">上传图片后在此查看对错标注、AI 改图提示词与 3 套多风格文案</span>'}
          </div>
          ${res ? renderLabResultPanel(res) : `
            <div class="recessed-box small muted" style="line-height:1.7;">
              <div><strong>上传图片后，这里给你 4 样最实在的结果：</strong></div>
              <div>1. 🟢 <strong>这张图做对了什么</strong>（哪些元素要保留）</div>
              <div>2. 🔴 <strong>这张图错在哪里 & 怎么改</strong>（核对站内真实 SKU、价格与本站实盘数据）</div>
              <div>3. 🪄 <strong>AI 改图提示词（纯文本一键复制）</strong>（可复制到外部工具出图，站内不自动生图）</div>
              <div>4. 🔥 <strong>3 套结构迥异、高商业进攻尺度的投放文案</strong>（暴击比价撕裂体 / 现货紧迫质检体 / 高穿透行话极简体；如左侧手动勾选了收藏样本，才额外展开同行比对）</div>
            </div>
          `}
        </div>
      </div>

      ${STATE.labHistory.length ? `
        <div class="stage-box">
          <span class="sub-title">最近解析记录（已生成链接的素材自动回显投放结果）</span>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>时间</th><th>一句话结论</th><th>上架后表现</th></tr></thead>
              <tbody>
                ${STATE.labHistory.slice(0, 8).map(h => {
                  const out = h.spawned_creative_outcome;
                  const outHtml = out
                    ? `<span class="pill-tag">${esc(out.global_cr_id)} · ${esc(out.verdict_badge_cn)}</span> <span class="small muted mono">花费 $${out.spend_usd}</span>`
                    : `<span class="small muted">未领链</span>`;
                  return `
                  <tr>
                    <td class="mono small">${esc((h.created_at || "").slice(0, 16).replace("T", " "))}</td>
                    <td class="small">${esc(h.result?.headline_verdict_cn || "-")}</td>
                    <td>${outHtml}</td>
                  </tr>
                `;
                }).join("")}
              </tbody>
            </table>
          </div>
        </div>
      ` : ""}
    `;

    document.getElementById("btn-clear-staged-ext")?.addEventListener("click", () => {
      STATE.labStagedExternal = null;
      renderCreativeLab();
    });

    main.querySelectorAll("[data-lab-fav-folder]").forEach(btn => {
      btn.addEventListener("click", () => {
        STATE.labFavFolder = btn.getAttribute("data-lab-fav-folder") || "";
        renderCreativeLab();
      });
    });

    main.querySelectorAll("[data-lab-pick-fav]").forEach(card => {
      card.addEventListener("click", async () => {
        const intelId = Number(card.getAttribute("data-lab-pick-fav"));
        if (!intelId) return;
        card.style.opacity = "0.65";
        await stageFavoriteToCreativeLab(intelId, { stayOnLab: true });
      });
    });

    document.getElementById("btn-lab-open-fav-picker")?.addEventListener("click", () => {
      openLabFavoritePickerModal(false);
    });

    document.getElementById("btn-lab-goto-favs")?.addEventListener("click", async () => {
      STATE.adlibSubview = "vault";
      STATE.adlibFavShowAllVault = false;
      await switchTab("adlib");
    });

    document.getElementById("sel-lab-site-id")?.addEventListener("change", async e => {
      const nextSid = String(e.target.value || "");
      STATE.labSiteId = nextSid;
      STATE.labFavFolder = "";
      STATE.labSelectedFolder = "";
      STATE.labSelectedIntelIds = new Set();
      await loadAdlibFavorites({ siteId: nextSid, includeUnstarred: false, limit: 150 });
      renderCreativeLab();
    });

    document.getElementById("sel-lab-peer-folder")?.addEventListener("change", e => {
      STATE.labSelectedFolder = e.target.value || "";
      renderCreativeLab();
    });

    document.getElementById("sel-lab-copy-intensity")?.addEventListener("change", e => {
      STATE.labCopyIntensity = e.target.value || "AGGRESSIVE";
    });

    document.getElementById("btn-lab-clear-peers")?.addEventListener("click", () => {
      STATE.labSelectedFolder = "";
      STATE.labSelectedIntelIds = new Set();
      renderCreativeLab();
    });

    main.querySelectorAll(".chk-lab-peer-id").forEach(chk => {
      chk.addEventListener("change", () => {
        if (!(STATE.labSelectedIntelIds instanceof Set)) STATE.labSelectedIntelIds = new Set();
        const v = String(chk.value);
        if (chk.checked) STATE.labSelectedIntelIds.add(v);
        else STATE.labSelectedIntelIds.delete(v);
        chk.closest(".lab-peer-check-item")?.classList.toggle("is-checked", chk.checked);
      });
    });

    main.querySelectorAll("[data-lab-mode]").forEach(btn => {
      btn.addEventListener("click", () => {
        STATE.labMode = btn.dataset.labMode;
        renderCreativeLab();
      });
    });

    document.getElementById("form-creative-lab").addEventListener("submit", async e => {
      e.preventDefault();
      const formTarget = e.target;
      const fd = new FormData(formTarget);
      fd.set("scene_mode", STATE.labMode);
      fd.set("copy_intensity", STATE.labCopyIntensity || "AGGRESSIVE");
      fd.set("selected_folder_name", STATE.labSelectedFolder || "");
      const pickedIds = Array.from(STATE.labSelectedIntelIds || []);
      fd.set("selected_intel_ids_json", JSON.stringify(pickedIds));
      const activeExt = STATE.labMode === "COMPETITOR_TEARDOWN" ? STATE.labStagedExternal : null;
      if (activeExt?.cross_site_brief) {
        fd.set("external_cross_context_json", JSON.stringify(activeExt.cross_site_brief));
      }
      const pickedFile = fd.get("file");
      if ((!pickedFile || !pickedFile.size) && activeExt?.has_image) {
        const blob = dataUriToBlob(activeExt.image_data_uri);
        if (blob) fd.set("file", blob, activeExt.filename || "ext_ref.jpg");
      }
      const subBtn = formTarget.querySelector('button[type="submit"]');
      const origTxt = subBtn ? subBtn.textContent : "";
      if (subBtn) {
        subBtn.disabled = true;
        subBtn.textContent = "正在派发到后台任务队列…";
      }
      try {
        const dispatched = await dispatchAiTaskToQueue(
          "/api/creative-lab/analyze",
          { method: "POST", body: fd },
          "素材解析与改优",
          {
            onDone: async (data) => {
              STATE.labLastResult = data;
              try {
                const h = await api("/api/creative-lab/history");
                STATE.labHistory = h.history || [];
              } catch (_) {}
              if (STATE.activeTab === "creative_lab") {
                toast("✅ 审图任务已完成，结果已自动展示在右侧");
                renderCreativeLab();
                return true;
              }
              return false;
            },
            onFail: (err) => {
              toast("后台审图任务失败：" + err.message);
            },
          },
        );
        if (dispatched.immediate) {
          toast("✅ 审图解析完成");
        } else {
          toast("📥 已派发至后台任务队列，可继续上传下一张或切页干活（跑完自动弹窗提醒）");
          let hint = formTarget.querySelector("[data-lab-dispatched-hint]");
          if (!hint) {
            hint = document.createElement("div");
            hint.setAttribute("data-lab-dispatched-hint", "1");
            hint.className = "proposal-box small";
            hint.style.marginTop = "8px";
            formTarget.appendChild(hint);
          }
          hint.innerHTML = `
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <span>⏳ <strong>${esc(dispatched.job?.title_cn || "审图任务")}</strong> 已在后台并行执行，可直接传下一张图或去别处操作。</span>
              <button type="button" class="lumi-btn lumi-btn--small" data-jump-tq-inline>📋 查看任务队列 →</button>
            </div>
          `;
          hint.querySelector("[data-jump-tq-inline]")?.addEventListener("click", () => switchTab("task_queue"));
        }
      } catch (err) {
        toast("派发失败：" + err.message);
      } finally {
        if (subBtn) {
          subBtn.disabled = false;
          subBtn.textContent = origTxt || "开始比对同行素材并生成改图方案";
        }
      }
    });

    const jumpBtn = document.getElementById("btn-lab-to-link");
    if (jumpBtn && res?.result?.prefill_for_link_page) {
      jumpBtn.addEventListener("click", () => {
        const basePre = res.result.prefill_for_link_page;
        STATE.linkPrefill = {
          ...basePre,
          lab_analysis_id: basePre.lab_analysis_id || res.analysis_id,
          uploaded_thumbnail_url: res.uploaded_thumbnail_url || "",
          l1_product_line: res.result?.inferred_l1?.l1_product_line || basePre.l1_product_line || "",
          l1_offer_structure: res.result?.inferred_l1?.l1_offer_structure || basePre.l1_offer_structure || "",
          l1_target_tier: res.result?.inferred_l1?.l1_target_tier || basePre.l1_target_tier || "",
        };
        toast("已挂载图片与第 1 套推荐文案 → 进入生成投放链接页");
        switchTab("issue_link");
      });
    }
    main.querySelectorAll("[data-pick-copy-idx]").forEach(btn => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.pickCopyIdx || 0);
        const picked = (res?.result?.copy_prescriptions || [])[idx];
        const basePre = res?.result?.prefill_for_link_page || {};
        if (!picked) return;
        STATE.linkPrefill = {
          ...basePre,
          lab_analysis_id: basePre.lab_analysis_id || res?.analysis_id,
          uploaded_thumbnail_url: res?.uploaded_thumbnail_url || "",
          l1_product_line: res?.result?.inferred_l1?.l1_product_line || basePre.l1_product_line || "",
          l1_offer_structure: res?.result?.inferred_l1?.l1_offer_structure || basePre.l1_offer_structure || "",
          l1_target_tier: res?.result?.inferred_l1?.l1_target_tier || basePre.l1_target_tier || "",
          primary_text: picked.primary_text,
          headline_text: picked.headline_text,
          description_text: picked.description_text,
        };
        toast(`已选用第 ${idx + 1} 套文案 → 进入生成投放链接页`);
        switchTab("issue_link");
      });
    });
    main.querySelectorAll("[data-copy-txt]").forEach(btn => {
      btn.addEventListener("click", () => copyText(btn.dataset.copyTxt, btn));
    });
    main.querySelectorAll("[data-peer-zoom]").forEach(img => {
      img.addEventListener("click", () => {
        const pid = img.dataset.peerZoom;
        const p = (res?.result?.peer_benchmarks || []).find(x => String(x.intel_id) === String(pid));
        if (!p) return;
        openModal(`同行长寿参考原图 · ${p.page_name}（在投 ${p.max_running_days} 天）`, `
          <div style="display:flex; flex-direction:column; gap:10px;">
            <div style="background:#0f172a; padding:8px; border-radius:10px; text-align:center;">
              <img src="${esc(p.media_url)}" style="max-width:100%; max-height:58vh; object-fit:contain; border-radius:6px;">
            </div>
            ${p.hook_angle ? `<div class="small"><strong>🎯 人家为什么能跑久：</strong>${esc(p.hook_angle)}</div>` : ""}
            <div class="recessed-box small">
              ${p.headline ? `<div><strong>同行标题：</strong>${esc(p.headline)}</div>` : ""}
              <div style="white-space:pre-wrap;"><strong>同行正文：</strong>${esc(p.ad_text || "(无正文)")}</div>
            </div>
          </div>
        `);
      });
    });
  }

  function renderLabResultPanel(data) {
    const r = data.result || {};
    const warnHtml = (r.compliance_warnings || []).map(w => `
      <div class="banner-err small"><strong>[${esc(w.severity)}] 命中「${esc(w.match)}」</strong>：${esc(w.reason)}</div>
    `).join("");

    const dupHtml = (r.duplicate_comparisons || []).map(d => `
      <div class="recessed-box" style="border:1px solid #fca5a5;">
        <div class="row-between">
          <strong style="color:var(--error);">⚠️ 撞图提醒：与库内 ${esc(d.matched_global_cr_id)} 相似度 ${d.similarity_pct}%</strong>
          <span class="pill-err">${esc(d.matched_site_name)} · ${esc(d.matched_lifecycle_state)}</span>
        </div>
        <div style="display:flex; gap:12px; align-items:center; flex-wrap:wrap;">
          ${data.uploaded_thumbnail_url ? `<div><div class="small muted">本次上传图</div><img class="thumb-md" src="${esc(data.uploaded_thumbnail_url)}"></div>` : ""}
          ${d.thumbnail_url ? `<div><div class="small muted">库内历史图 (${esc(d.matched_global_cr_id)})</div><img class="thumb-md" src="${esc(d.thumbnail_url)}"></div>` : ""}
          <div class="small" style="flex:1; min-width:160px;">${esc(d.reason_cn)}</div>
        </div>
      </div>
    `).join("");

    const goodList = r.keep_good_points || [];
    const fixList = r.must_fix_points || [];
    const peers = r.peer_benchmarks || [];
    const odf = r.own_data_feedback || null;
    const ownFeedbackHtml = odf ? (() => {
      const sp = odf.slot_posterior || {};
      const sb = odf.site_baseline || {};
      const vs = odf.visitor_sa_summary || {};
      const f4 = odf.fault_4stage || null;
      const l2a = odf.l2a_objective_features || {};
      const ow = odf.own_winners || [];
      const op = odf.own_pitfalls || [];
      const extBrief = odf.external_cross_brief || null;
      return `
        <div class="recessed-box" style="border:1px solid #cbd5e1; background:#f8faff; gap:8px;">
          <div class="row-between" style="flex-wrap:wrap; gap:6px;">
            <strong>📊 对照本站真实情况</strong>
            <div class="chip-row">
              <span class="pill-tag">方向：${esc(odf.inferred_gene_slot?.hook_tag || "-")} × ${esc(odf.inferred_gene_slot?.selling_point_tag || "-")}</span>
              <span class="${(sp.settled_runs_n || 0) >= 1 ? "pill-ok" : "pill-tag"}">${(sp.settled_runs_n || 0) >= 1 ? `自家跑过 ${sp.settled_runs_n} 轮` : "自家未测新方向"}</span>
              ${f4 ? `<span class="${f4.fault_stage_code === "HEALTHY_SCALING" ? "pill-ok" : "pill-warn"}">${esc(f4.fault_stage_cn)}</span>` : ""}
            </div>
          </div>
          <div class="pen8d-kv-grid">
            ${vs.total_n > 0 ? `
              <div class="pen8d-kv-cell">
                <div class="k">进站访客质量</div>
                <div class="v small">高端机 ${vs.flagship_device_pct}% · 住宅网 ${vs.residential_network_pct}% · 深浏览 ${vs.deep_browse_pct}%</div>
              </div>
            ` : ""}
            <div class="pen8d-kv-cell">
              <div class="k">本站参考均值</div>
              <div class="v small">站均点击率 ${sb.site_avg_ctr_pct != null ? sb.site_avg_ctr_pct + "%" : "-"} · 结账支付率 ${sb.site_cashier_pay_rate_pct != null ? sb.site_cashier_pay_rate_pct + "%" : "-"}${sb.live_frequency != null ? ` · 频次 ${sb.live_frequency}${sb.fatigue_warning ? " ⚠️注意防审美疲劳" : ""}` : ""}</div>
            </div>
            <div class="pen8d-kv-cell">
              <div class="k">画面关键信息检查</div>
              <div class="v small">${l2a.is_square_1to1 ? "1:1正方图" : (l2a.aspect_ratio ? `比例${l2a.aspect_ratio}` : "未传图")} · COA检测:${l2a.has_coa_token ? "✅" : "❌"} · 10支规格:${l2a.has_kit_spec_token ? "✅" : "❌"} · 价格信息:${l2a.has_price_anchor ? "✅" : "❌"}</div>
            </div>
          </div>
          ${extBrief ? `
            <div class="small" style="padding:6px 8px; border-radius:6px; background:#eff6ff; border:1px solid #bfdbfe;">
              <strong>⚔️ 已融合竞品 8 维对撞：</strong>${esc(extBrief.pricing_verdict_cn || "")} · ${esc(extBrief.compatibility_badge_cn || "")} · ${esc(extBrief.gene_badge_cn || "")}
            </div>
          ` : ""}
          ${(ow.length || op.length) ? `
            <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:8px;">
              ${ow.length ? `<div class="mem-item small"><strong style="color:var(--positive);">🏆 自家验证赢家对照 (${ow.length})</strong>${ow.map(x => `<div style="margin-top:3px;">• <strong>${esc(x.title_cn)}</strong>：${esc(x.lesson_summary_cn)}</div>`).join("")}</div>` : ""}
              ${op.length ? `<div class="mem-item small"><strong style="color:var(--error);">⚠️ 自家实盘避坑对照 (${op.length})</strong>${op.map(x => `<div style="margin-top:3px;">• <strong>${esc(x.title_cn)}</strong>：${esc(x.lesson_summary_cn)}</div>`).join("")}</div>` : ""}
            </div>
          ` : ""}
        </div>
      `;
    })() : "";

    const copiesHtml = (r.copy_prescriptions || []).map((c, idx) => {
      const styleBadge = c.style_badge || `差异化视角 ${idx + 1}`;
      const styleCls = idx === 0 ? "is-shock" : (idx === 1 ? "is-urgency" : "is-sniper");
      return `
      <div class="mem-item">
        <div class="row-between" style="flex-wrap:wrap; gap:6px;">
          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
            <span class="copy-style-pill ${styleCls}">${esc(styleBadge)}</span>
            <strong>${esc(c.angle || `推荐文案 ${idx + 1}`)}</strong>
          </div>
          <div class="chip-row">
            <button type="button" class="lumi-btn lumi-btn--small" data-copy-txt="${esc(`Primary: ${c.primary_text}\nHeadline: ${c.headline_text}\nDescription: ${c.description_text}`)}">一键复制文案</button>
            <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-pick-copy-idx="${idx}">用这套文案去生成投放链接 →</button>
          </div>
        </div>
        <div class="small" style="white-space:pre-wrap; line-height:1.55; margin-top:6px;">${esc(c.primary_text)}</div>
        <div class="small" style="margin-top:5px;"><strong>标题：</strong>${esc(c.headline_text)}</div>
        <div class="small muted"><strong>副标题：</strong>${esc(c.description_text)}</div>
      </div>
    `;
    }).join("");

    const td20 = r.twenty_dim_teardown || {};
    const tdEntries = Object.entries(td20);
    const twentyDimHtml = tdEntries.length ? `
      <details class="recessed-box" ${r.scene_mode === "COMPETITOR_TEARDOWN" ? "open" : ""} style="border:1px solid #cbd5e1; gap:6px;">
        <summary class="small" style="cursor:pointer; font-weight:600; color:var(--primary);">🔬 查看深度拆解（选看 · ${tdEntries.length} 项）</summary>
        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap:6px; margin-top:8px;">
          ${["Hook类型", "Hook抗划走原因", "本质卖点", "是否排除某类人群", "是否具备问题证明结果结构", "CTA类型"].filter(k => td20[k]).map(k => `
            <div class="mem-item small" style="padding:6px 8px;">
              <div class="muted" style="font-size:11px;">${esc(k)}</div>
              <div style="font-weight:600; margin-top:2px;">${esc(td20[k])}</div>
            </div>
          `).join("")}
        </div>
        <details class="small" style="margin-top:6px;">
          <summary style="cursor:pointer; color:var(--on-surface-variant);">展开完整拆解明细表</summary>
          <div class="table-wrap" style="margin-top:6px;">
            <table class="data-table">
              <thead><tr><th style="width:160px;">维度</th><th>判断</th></tr></thead>
              <tbody>${tdEntries.map(([k, v]) => `<tr><td><strong>${esc(k)}</strong></td><td>${esc(String(v))}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </details>
      </details>
    ` : "";

    const strategyMdHtml = r.strategy_report_md ? `
      <details class="recessed-box" style="border:1px solid #bfdbfe;">
        <summary class="small" style="cursor:pointer; font-weight:600; color:var(--primary);">📑 查看进阶打法思路（选看）</summary>
        <div class="small" style="margin-top:8px; line-height:1.65;">${renderSimpleMd(r.strategy_report_md)}</div>
      </details>
    ` : "";

    return `
      <!-- 1. 一句话重点结论 -->
      <div class="proposal-box">
        <div style="font-size:15px; font-weight:700;">📌 一句话结论：${esc(r.headline_verdict_cn || "已完成检查")}</div>
        ${r.detected_elements_summary_cn ? `<div class="small muted" style="margin-top:4px;">画面识别：${esc(r.detected_elements_summary_cn)}</div>` : ""}
      </div>

      ${warnHtml}
      ${dupHtml}
      ${ownFeedbackHtml}

      <!-- 2. 对的元素 vs 错的元素（一目了然） -->
      <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap:10px;">
        <div class="recessed-box" style="border-left:4px solid #16a34a;">
          <div style="font-weight:700; color:var(--positive); margin-bottom:4px;">🟢 做对了（保留别改）</div>
          ${goodList.length
            ? goodList.map(g => `<div class="small" style="line-height:1.6;">• ${esc(g)}</div>`).join("")
            : `<div class="small muted">• 产品主体明确，按右侧改好细节即可</div>`}
        </div>
        <div class="recessed-box" style="border-left:4px solid #dc2626;">
          <div style="font-weight:700; color:var(--error); margin-bottom:4px;">🔴 需要改（照着改）</div>
          ${fixList.length
            ? fixList.map(f => `<div class="small" style="line-height:1.6;">• ${esc(f)}</div>`).join("")
            : `<div class="small muted">• 没发现硬伤，可以直接用下面广告词去投放</div>`}
        </div>
      </div>

      ${twentyDimHtml}
      ${strategyMdHtml}

      <!-- 3. 手动指定收藏样本比对（图 4 红框：仅当手动选择收藏夹/单张收藏图时展示） -->
      ${peers.length ? `
        <div class="recessed-box" style="border:1px solid #93c5fd; gap:8px;">
          <div class="row-between">
            <strong>🖼️ 已选收藏样本深度比对（${peers.length} 张 · 手动指定）</strong>
            <span class="pill-tag">点击放大看原文案</span>
          </div>
          <div style="display:grid; grid-template-columns: minmax(115px, 145px) 1fr; gap:12px; align-items:start;">
            <div style="text-align:center;">
              <div class="small muted" style="margin-bottom:4px;">我方当前图</div>
              ${data.uploaded_thumbnail_url ? `<img src="${esc(data.uploaded_thumbnail_url)}" style="width:100%; max-height:155px; object-fit:contain; border-radius:6px; border:1px solid #cbd5e1;">` : `<div class="small muted">未传图片</div>`}
            </div>
            <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(155px, 1fr)); gap:8px;">
              ${peers.map(p => `
                <div class="mem-item small" style="padding:8px;">
                  ${p.media_url ? `<img src="${esc(p.media_url)}" data-peer-zoom="${p.intel_id}" style="width:100%; height:100px; object-fit:cover; border-radius:6px; margin-bottom:4px; cursor:zoom-in;" title="点击放大查看高清同行图与完整文案">` : ""}
                  <div><strong>${esc(p.page_name || "同行主页")}</strong> · <span class="pill-ok">在投 ${p.max_running_days} 天</span></div>
                  <div class="muted">${esc(p.funnel_badge || "")}</div>
                  ${p.hook_angle ? `<div style="margin-top:3px;">💡 <strong>可借一招：</strong>${esc(p.hook_angle)}</div>` : ""}
                  ${p.ad_text ? `<details style="margin-top:4px;"><summary style="cursor:pointer; color:var(--primary);">看同行原文案</summary><div class="muted" style="white-space:pre-wrap; margin-top:3px;">${esc(p.ad_text)}</div></details>` : ""}
                </div>
              `).join("")}
            </div>
          </div>
        </div>
      ` : `
        <div class="recessed-box small muted" style="padding:8px 12px;">
          ℹ️ 未选择外部收藏样本，本次仅基于本站真实货盘与实盘数据做独立质检（如需同行比对，可在左侧【手动选择比对基准】勾选收藏夹或单张收藏素材后重新分析）。
        </div>
      `}

      <!-- 4. AI 改图提示词（纯文本，可一键复制外用；站内已彻底下线 AI 生图） -->
      ${r.ai_image_edit_prompt ? `
        <div style="padding:10px 12px; border-radius:8px; border:1px dashed #6366f1; background:rgba(99,102,241,0.04); display:flex; flex-direction:column; gap:8px;">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div class="small">
              <strong>🪄 AI 改图提示词已就绪</strong>
              <span class="muted">（纯文本指令，可一键复制到外部绘图/改图工具使用）</span>
            </div>
            <div class="chip-row">
              <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-copy-txt="${esc(r.ai_image_edit_prompt)}">📋 复制改图提示词</button>
            </div>
          </div>
          <details class="small">
            <summary style="cursor:pointer; color:var(--text-muted);">展开查看改图提示词全文</summary>
            <div class="recessed-box mono small" style="margin-top:6px; white-space:pre-wrap; line-height:1.55;">${esc(r.ai_image_edit_prompt)}</div>
          </details>
        </div>
      ` : ""}

      <!-- 5. 3 套多风格高商业进攻尺度投放文案（图 6 红框） -->
      <div style="display:flex; flex-direction:column; gap:8px;">
        <div class="row-between" style="flex-wrap:wrap; gap:6px;">
          <div class="sub-title">🔥 3 套差异化高商业尺度广告文案（点选任意一套直接带去领链接）</div>
          <span class="pill-tag">暴击比价 / 现货逼单 / 行话极简</span>
        </div>
        ${copiesHtml}
      </div>
      <div style="margin-top:4px;">
        <button type="button" id="btn-lab-to-link" class="lumi-btn lumi-btn--accent" style="width:100%; justify-content:center;">图已改好 / 无需改图 → 直接带文案去【生成投放链接】→</button>
      </div>
    `;
  }

  // =========================================================================
  // BUYER TAB 4: 生成投放链接（1:1 对齐独立站 pc-buyer-ads + 3秒防封红线 + 我的素材链接 + 线上未登记广告归位）
  // =========================================================================
  function decodeHtmlEntities(str) {
    return String(str || "")
      .replace(/&amp;/gi, "&")
      .replace(/&#038;/g, "&")
      .replace(/&quot;/gi, '"')
      .replace(/&#039;/g, "'")
      .replace(/&lt;/gi, "<")
      .replace(/&gt;/gi, ">");
  }

  function buildGroupedLandingSelectOptions(landingPages, selectedUrl, keywordFilter = "") {
    const kw = String(keywordFilter || "").trim().toLowerCase();
    const list = (landingPages || []).filter(lp => {
      if (!lp || !lp.url) return false;
      if (!kw) return true;
      const hay = `${decodeHtmlEntities(lp.label)} ${lp.url} ${lp.value || ""}`.toLowerCase();
      return hay.includes(kw);
    });
    if (!list.length) {
      return `<option value="">未匹配到包含 "${esc(keywordFilter)}" 的落地页（请清空搜索词）</option>`;
    }

    let effSelected = String(selectedUrl || "").trim();
    if (!effSelected || !list.some(lp => lp.url === effSelected)) {
      const bestHit = list.find(lp => String(lp.type || "").toUpperCase() === "CATEGORY" && (String(lp.value || "").toLowerCase() === "bestselling" || String(lp.url || "").toLowerCase().includes("bestselling")));
      const catHit = list.find(lp => String(lp.type || "").toUpperCase() === "CATEGORY");
      effSelected = (bestHit && bestHit.url) || (catHit && catHit.url) || list[0].url;
    }

    const homes = list.filter(lp => String(lp.type || "").toUpperCase() === "HOME");
    const cats = list.filter(lp => String(lp.type || "").toUpperCase() === "CATEGORY");
    const prods = list.filter(lp => String(lp.type || "").toUpperCase() === "PRODUCT");
    const others = list.filter(lp => !["HOME", "CATEGORY", "PRODUCT"].includes(String(lp.type || "").toUpperCase()));

    const renderOpt = lp => {
      const lbl = decodeHtmlEntities(lp.label || lp.url);
      return `<option value="${esc(lp.url)}" ${lp.url === effSelected ? "selected" : ""}>${esc(lbl)}</option>`;
    };

    let html = homes.map(renderOpt).join("");
    if (cats.length) {
      html += `<optgroup label="专辑页 (${cats.length})">${cats.map(renderOpt).join("")}</optgroup>`;
    }
    if (prods.length) {
      html += `<optgroup label="商品页 (${prods.length})">${prods.map(renderOpt).join("")}</optgroup>`;
    }
    if (others.length) {
      html += `<optgroup label="其他页面 (${others.length})">${others.map(renderOpt).join("")}</optgroup>`;
    }
    return html;
  }

  const _LINK_PREFILL_SS_KEY = "adbrain_issue_link_prefill_v1";
  function _saveLinkPrefillSession(obj) {
    try {
      if (obj && typeof obj === "object" && Object.keys(obj).length) {
        sessionStorage.setItem(_LINK_PREFILL_SS_KEY, JSON.stringify(obj));
      } else {
        sessionStorage.removeItem(_LINK_PREFILL_SS_KEY);
      }
    } catch (_) {}
  }
  function _loadLinkPrefillSession() {
    try {
      const raw = sessionStorage.getItem(_LINK_PREFILL_SS_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      return (parsed && typeof parsed === "object") ? parsed : null;
    } catch (_) {
      return null;
    }
  }

  function renderIssueLinkPage() {
    const main = document.getElementById("app-main");
    const sites = STATE.wb.sites || [];
    STATE.siteOptionsCache = STATE.siteOptionsCache || {};
    if (STATE.wb.selected_site_id && STATE.wb.store_link_options) {
      STATE.siteOptionsCache[STATE.wb.selected_site_id] = STATE.wb.store_link_options;
    }

    if (!STATE.linkPrefill) {
      const restoredPre = _loadLinkPrefillSession();
      if (restoredPre) STATE.linkPrefill = restoredPre;
    } else {
      _saveLinkPrefillSession(STATE.linkPrefill);
    }
    const pre = STATE.linkPrefill || {};
    const audit = STATE.linkDraftAudit;
    const issued = STATE.linkIssuedResult;
    const crs = (STATE.wb.creatives_vault || []).filter(c => {
      const am = String(c.attribution_mode || "").toUpperCase();
      const lc = String(c.lifecycle_state || "").toUpperCase();
      return am !== "LEGACY_UNBOUND" && lc !== "LEGACY_ARCHIVED";
    });
    const clock = STATE.wb.clock || {};
    const hr = STATE.wb.horse_race || {};
    const enums = hr.feature_enums || {};
    const prodLines = enums.l1_product_lines || ["多肽工厂全目录", "冻干瓶组合套盒", "高纯度定制批发", "代谢与修复专项"];
    const offerStructs = enums.l1_offer_structures || ["阶梯批发报价", "首单试样包", "免邮/包清关门槛", "纯工厂实力背书"];
    const targetTiers = enums.l1_target_tiers || ["诊所/实验室 B2B", "批发二道经销商", "C端零售自用"];

    const activeSiteId = pre.site_id || (issued && issued.meta_ads_setup_card?.site_id) || (audit && audit.site_id) || STATE.wb.selected_site_id || (sites[0] && sites[0].site_id) || "";
    const activeSiteRow = sites.find(s => s.site_id === activeSiteId) || {};
    const activeSiteObj = (issued && issued.meta_ads_setup_card) || (audit && audit.meta_ads_setup_card) || activeSiteRow || {};
    const activeRules = formatSiteMetaRules(activeSiteObj);

    const curOpts = STATE.siteOptionsCache[activeSiteId] || (audit && audit.site_id === activeSiteId ? audit.link_options : null) || STATE.wb.store_link_options || {};
    if (activeSiteId && !STATE.siteOptionsCache[activeSiteId] && !STATE._loadingSiteOpts) {
      STATE._loadingSiteOpts = activeSiteId;
      api(`/api/store/${encodeURIComponent(activeSiteId)}/link-options`)
        .then(res => {
          STATE.siteOptionsCache[activeSiteId] = res;
          STATE._loadingSiteOpts = null;
          if (STATE.activeTab === "issue_link") renderIssueLinkPage();
        })
        .catch(() => { STATE._loadingSiteOpts = null; });
    }

    const vCat = curOpts.vocab_catalog || {};
    const hookOpts = (vCat.hook && vCat.hook.length)
      ? vCat.hook
      : (curOpts.hooks || ["检测报告", "价格", "发货速度", "提问式"]).map(x => ({ value: x, label: x }));
    const fmtOpts = (vCat.fmt && vCat.fmt.length)
      ? vCat.fmt
      : (curOpts.formats || ["视频", "单图", "轮播", "用户视角"]).map(x => ({ value: x, label: x }));
    const angleOpts = (vCat.angle && vCat.angle.length)
      ? vCat.angle
      : (curOpts.selling_points || ["纯度", "价格", "信任", "品类齐全"]).map(x => ({ value: x, label: x }));
    const langOpts = (vCat.lang && vCat.lang.length)
      ? vCat.lang
      : (curOpts.languages || ["英文", "西班牙文"]).map(x => ({ value: x, label: x }));

    const isVideoKind = pre.media_kind_ui === "VIDEO";
    const defaultFmtVal = isVideoKind
      ? ((fmtOpts.find(o => o.value === "vid" || o.label.includes("视频")) || fmtOpts[0] || {}).value || "vid")
      : ((fmtOpts.find(o => o.value === "img" || o.label.includes("单图")) || fmtOpts[0] || {}).value || "img");

    const curHook = pre.hook_tag || (hookOpts[0] && hookOpts[0].value) || "";
    const curFmt = pre.format_tag || defaultFmtVal;
    const curAngle = pre.selling_point_tag || (angleOpts[0] && angleOpts[0].value) || "";
    const curLang = pre.lang_tag !== undefined ? pre.lang_tag : ((langOpts[0] && langOpts[0].value) || "en");
    const curLandingUrl = pre.landing_url || curOpts.default_landing_url || "";
    const landingPages = curOpts.landing_pages || [];

    const issuedPrimary = (issued && issued.primary_text && !String(issued.primary_text).startsWith("(独立站生链素材")) ? issued.primary_text : (pre.primary_text || "");
    const issuedHeadline = (issued && issued.headline_text) || pre.headline_text || "";
    const issuedDesc = (issued && issued.description_text) || pre.description_text || "";
    const issuedCta = (issued && issued.call_to_action) || "去逛逛 (Shop Now)";
    const copyExpanded = Boolean(pre.primary_text || pre.headline_text || pre.lab_analysis_id);

    // Filter creatives (strictly current store domain, excluding retired LEGACY_UNBOUND archives!) & merge live WP unregistered_ads
    const cleanActiveDom = String(activeSiteRow.active_clean_domain || "").toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "").replace(/\/+$/, "");
    const siteCreatives = crs.filter(c => {
      if (c.site_id !== activeSiteId || !c.store_cr_code) return false;
      if (String(c.attribution_mode || "").toUpperCase() === "LEGACY_UNBOUND") return false;
      if (String(c.lifecycle_state || "").toUpperCase() === "LEGACY_ARCHIVED") return false;
      const tUrl = String(c.tracking_url || "").toLowerCase();
      if (tUrl && cleanActiveDom && !cleanActiveDom.endsWith(".local") && !tUrl.includes(cleanActiveDom)) return false;
      return true;
    });
    const localWilds = (STATE.wb.leaderboard?.wild_ads || []).filter(w => !activeSiteId || w.site_id === activeSiteId);
    const siteAlerts = activeSiteRow.bridge_alerts || {};
    const ignoredUnregAds = Array.isArray(siteAlerts.ignored_unreg_ads) ? siteAlerts.ignored_unreg_ads : [];
    const ignoredUnregIdSet = new Set(ignoredUnregAds.map(x => String(x.ad_id || "")));
    const remoteUnreg = (siteAlerts.unregistered_ads || []).map(u => ({
      source: "独立站实时捕获",
      site_id: activeSiteId,
      ad_id: u.ad_id || "",
      ad_name: u.ad_name || "(独立站未登记广告)",
      clicks: u.clicks || 0,
      visitors: u.visitors || 0,
      first_seen_ms: u.first_seen_ms || null,
      last_seen_ms: u.last_seen_ms || u.first_seen_ms || null,
      seen_span_sec: u.seen_span_sec || 0,
      spend_usd: u.spend_usd != null ? u.spend_usd : null,
      in_meta_csv: Boolean(u.in_meta_csv),
      csv_spend_usd: u.csv_spend_usd || 0,
      triage_level: u.triage_level || ((Number(u.visitors || 0) > 0 || Number(u.clicks || 0) > 0 || Number(u.spend_usd || 0) > 0) ? "ACTION_REQUIRED" : "SUSPECTED_NOISE"),
      triage_badge_cn: u.triage_badge_cn || "",
      triage_reason_cn: u.triage_reason_cn || "",
    }));
    const remoteMissing = (siteAlerts.missing_param_ads || []).map(m => ({
      source: "疑似漏填链接参数",
      site_id: activeSiteId,
      ad_id: m.ad_id || "",
      ad_name: m.ad_name || "(有点击无进站参数)",
      clicks: m.clicks || 0,
      visitors: m.visitors || 0,
      first_seen_ms: m.first_seen_ms || null,
      last_seen_ms: m.last_seen_ms || null,
      seen_span_sec: m.seen_span_sec || 0,
      spend_usd: m.spend_usd != null ? m.spend_usd : null,
      in_meta_csv: Boolean(m.in_meta_csv),
      csv_spend_usd: m.csv_spend_usd || 0,
      triage_level: m.triage_level || "ACTION_REQUIRED",
      triage_badge_cn: m.triage_badge_cn || "⚠️ 真实漏参·待归位",
      triage_reason_cn: m.triage_reason_cn || "有点击但未识别 ?cr= 参数，建议核对链接并归位",
    }));
    const seenAdKeys = new Set();
    const mergedUnregAds = [];
    [...remoteUnreg, ...remoteMissing, ...localWilds.map(w => ({
      source: "本地Meta导表",
      site_id: w.site_id,
      ad_id: w.ad_id || "",
      ad_name: w.ad_name || w.campaign_name_raw || "",
      clicks: w.link_clicks || 0,
      visitors: 0,
      first_seen_ms: null,
      last_seen_ms: null,
      seen_span_sec: 0,
      spend_usd: w.spend_usd,
      in_meta_csv: true,
      csv_spend_usd: Number(w.spend_usd || 0),
      triage_level: "ACTION_REQUIRED",
      triage_badge_cn: "⚠️ 真实漏参·待归位",
      triage_reason_cn: `已在 Meta 报表产生花费 $${Number(w.spend_usd || 0).toFixed(2)}，但未关联到专属素材编号，请立刻归位或补传`,
    }))].forEach(item => {
      const aidClean = String(item.ad_id || "").trim();
      if (aidClean && ignoredUnregIdSet.has(aidClean)) return;
      const key = `${item.site_id}::${aidClean || item.ad_name}`;
      if (!seenAdKeys.has(key) && (aidClean || item.ad_name)) {
        seenAdKeys.add(key);
        mergedUnregAds.push(item);
      }
    });
    const actionableUnregAds = mergedUnregAds.filter(x => x.triage_level === "ACTION_REQUIRED");
    const noiseUnregAds = mergedUnregAds.filter(x => x.triage_level !== "ACTION_REQUIRED");

    const formatLinkCreatedBjt = isoStr => {
      if (!isoStr) return { dateStr: "", dateTimeStr: "未知时间", ts: 0 };
      const ms = Date.parse(isoStr);
      if (!Number.isFinite(ms)) {
        const raw = String(isoStr);
        return { dateStr: raw.slice(0, 10), dateTimeStr: raw.slice(0, 16).replace("T", " "), ts: 0 };
      }
      const bjt = new Date(ms + 8 * 3600 * 1000);
      const y = bjt.getUTCFullYear();
      const m = String(bjt.getUTCMonth() + 1).padStart(2, "0");
      const d = String(bjt.getUTCDate()).padStart(2, "0");
      const hh = String(bjt.getUTCHours()).padStart(2, "0");
      const mm = String(bjt.getUTCMinutes()).padStart(2, "0");
      return { dateStr: `${y}-${m}-${d}`, dateTimeStr: `${y}-${m}-${d} ${hh}:${mm}`, ts: ms };
    };
    const formatLinkCountryPill = cc => {
      const up = String(cc || "US").toUpperCase();
      if (up === "US") return "🇺🇸 美国 (US)";
      if (up === "PR") return "🇵🇷 波多黎各 (PR)";
      return up;
    };
    const enrichedSiteCreatives = siteCreatives.map(c => ({
      ...c,
      _createdMeta: formatLinkCreatedBjt(c.created_at),
      _country: String(c.target_country || "US").toUpperCase(),
      _filename: String(c.upload_filename || "").trim(),
      _archived: Boolean(c.links_vault_archived),
    }));
    const activeLinkCreatives = enrichedSiteCreatives.filter(c => !c._archived);
    const archivedLinkCreatives = enrichedSiteCreatives.filter(c => c._archived);
    if (STATE.issueLinksShowArchived && !archivedLinkCreatives.length) {
      STATE.issueLinksShowArchived = false;
    }
    const currentViewPool = STATE.issueLinksShowArchived ? archivedLinkCreatives : activeLinkCreatives;
    const linkCountrySet = new Set(["US", "PR"]);
    currentViewPool.forEach(c => {
      if (c._country) linkCountrySet.add(c._country);
    });
    const shiftBjtDateStr = offsetDays => {
      const bjtNow = new Date(Date.now() + 8 * 3600 * 1000 + offsetDays * 86400 * 1000);
      const y = bjtNow.getUTCFullYear();
      const m = String(bjtNow.getUTCMonth() + 1).padStart(2, "0");
      const d = String(bjtNow.getUTCDate()).padStart(2, "0");
      return `${y}-${m}-${d}`;
    };
    const resolvePresetDates = preset => {
      const today = shiftBjtDateStr(0);
      if (preset === "TODAY") return { from: today, to: today };
      if (preset === "YESTERDAY") {
        const yest = shiftBjtDateStr(-1);
        return { from: yest, to: yest };
      }
      if (preset === "LAST_3D") return { from: shiftBjtDateStr(-2), to: today };
      if (preset === "LAST_7D") return { from: shiftBjtDateStr(-6), to: today };
      if (preset === "LAST_30D") return { from: shiftBjtDateStr(-29), to: today };
      return { from: "", to: "" };
    };
    const hasActiveLinkFilters = () => Boolean(
      String(STATE.issueLinksQuery || "").trim()
      || String(STATE.issueLinksCountry || "").trim()
      || String(STATE.issueLinksDateFrom || "").trim()
      || String(STATE.issueLinksDateTo || "").trim()
    );
    const getFilteredSortedCreatives = () => {
      const q = String(STATE.issueLinksQuery || "").trim().toLowerCase();
      const ccF = String(STATE.issueLinksCountry || "").trim().toUpperCase();
      const dtFrom = String(STATE.issueLinksDateFrom || "").trim();
      const dtTo = String(STATE.issueLinksDateTo || "").trim();
      const sortKey = STATE.issueLinksSort === "created_asc" ? "created_asc" : "created_desc";
      return currentViewPool
        .filter(c => {
          if (ccF && c._country !== ccF) return false;
          const dStr = c._createdMeta.dateStr || "";
          if (dtFrom && (!dStr || dStr < dtFrom)) return false;
          if (dtTo && (!dStr || dStr > dtTo)) return false;
          if (q) {
            const hay = `${c._filename} ${c.store_cr_code || ""} ${c.landing_value || ""} ${c.store_remark || ""} ${c.hook_tag || ""} ${c.selling_point_tag || ""} ${c.suggested_ad_name || ""}`.toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        })
        .sort((a, b) => {
          const diff = (a._createdMeta.ts || 0) - (b._createdMeta.ts || 0);
          if (diff !== 0) return sortKey === "created_asc" ? diff : -diff;
          const codeCmp = String(a.store_cr_code || "").localeCompare(String(b.store_cr_code || ""));
          return sortKey === "created_asc" ? codeCmp : -codeCmp;
        });
    };
    const _fileKey = f => (f && f.name) ? `${f.name}::${f.size || 0}::${f.lastModified || 0}` : "";
    const _setPendingIssueFile = file => {
      if (STATE.issuePendingFileUrl) {
        try { URL.revokeObjectURL(STATE.issuePendingFileUrl); } catch (_) {}
      }
      if (file && file.size > 0) {
        STATE.issuePendingFile = file;
        try {
          STATE.issuePendingFileUrl = URL.createObjectURL(file);
        } catch (_) {
          STATE.issuePendingFileUrl = "";
        }
      } else {
        STATE.issuePendingFile = null;
        STATE.issuePendingFileUrl = "";
        STATE.issuePrecheckFileKey = "";
      }
    };

    const renderLinkCardItemHtml = c => {
      const tagsStr = [c.hook_tag, c.format_tag, c.selling_point_tag, c.lang_tag].filter(Boolean).join(" · ");
      const curLpHint = c.landing_type === "HOME" ? "首页" : `${c.landing_type === "PRODUCT" ? "商品页" : "专辑页"}：${c.landing_value || "/"}`;
      const baseTrack = c.tracking_url || "";
      const curLpUrlGuess = baseTrack.includes("?") ? baseTrack.split("?")[0] : "";
      const fnameShow = c._filename || "未记录文件名";
      const compCopies = Array.isArray(c.companion_copies) ? c.companion_copies : [];
      const hasCompanionCopy = compCopies.length > 0 || Boolean(c.saved_copy);
      return `
        <div class="recessed-box" style="display:flex; flex-direction:column; gap:6px; ${c.url_needs_meta_sync ? "border-color:#f59e0b; background:rgba(245,158,11,0.08);" : (c._archived ? "opacity:0.86;" : "")}">
          <div class="row-between" style="gap:8px; flex-wrap:wrap; align-items:flex-start;">
            <div style="display:flex; gap:10px; align-items:flex-start; min-width:0; flex:1 1 240px;">
              ${c.preview_url ? `<img class="thumb-sm" src="${esc(c.preview_url)}" alt="${esc(c.store_cr_code)}" onerror="this.style.display='none'">` : ""}
              <div style="min-width:0; flex:1;">
                <div style="display:flex; flex-wrap:wrap; align-items:center; gap:5px;">
                  <strong class="mono" style="font-size:15px;">${esc(c.store_cr_code)}</strong>
                  <span class="pill-tag small" style="padding:1px 7px;">${esc(formatLinkCountryPill(c._country))}</span>
                  <span class="pill-tag small mono" style="padding:1px 7px;" title="创建时间（北京时间）">📅 ${esc(c._createdMeta.dateTimeStr)}</span>
                  ${c._archived ? `<span class="pill-warn small" style="padding:1px 7px;">已归档</span>` : ""}
                  ${c.lp_ver ? `<span class="hr-capsule mono">lp_ver: ${esc(c.lp_ver)}</span>` : ""}
                </div>
                <div class="small" style="margin-top:4px; display:flex; flex-wrap:wrap; gap:6px; align-items:center;">
                  <span title="上传文件名：${esc(fnameShow)}" style="font-weight:600; word-break:break-all;">📄 ${esc(fnameShow)}</span>
                  ${tagsStr ? `<span class="muted">· ${esc(tagsStr)}</span>` : ""}
                  ${c.store_remark ? `<span class="muted">· 备注：${esc(c.store_remark)}</span>` : ""}
                </div>
                <div class="small muted" style="margin-top:2px;">
                  落地页：<strong>${esc(curLpHint)}</strong>
                  · 进站访客 <strong class="mono">${c.store_visitors_cnt ?? 0}</strong>（有效 <span class="mono">${c.store_valid_visitors_cnt ?? 0}</span>）
                  · 成交 <strong class="mono">${c.store_orders_cnt ?? 0}</strong> 单
                </div>
              </div>
            </div>
            <div class="chip-row small" style="flex-shrink:0;">
              ${c.url_needs_meta_sync ? `<button type="button" class="lumi-btn lumi-btn--small" data-ack-sync="${esc(c.global_cr_id)}">✅ 已在 Meta 替换新链接</button>` : ""}
              ${hasCompanionCopy
                ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-view-copy-gid="${esc(c.global_cr_id)}" title="查看并一键复制预检或生成的配套广告文案">📝 查看配套文案${compCopies.length ? ` (${compCopies.length})` : ""}</button>`
                : `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-gen-copy-site="${esc(c.site_id)}" data-gen-copy-code="${esc(c.store_cr_code)}" data-gen-copy-gid="${esc(c.global_cr_id)}" title="未做预检时可按当前图片一键生成 3 套高转化配套文案">✨ 生成配套文案</button>`}
              ${c.suggested_ad_name ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-copy-txt="${esc(c.suggested_ad_name)}">复制广告名</button>` : ""}
              <details class="small" style="position:relative;">
                <summary class="lumi-btn lumi-btn--tonal lumi-btn--small" style="list-style:none; cursor:pointer;">换落地页</summary>
                <div class="stage-box" style="margin-top:6px; min-width:300px; max-width:360px; z-index:20; box-shadow:0 8px 24px rgba(15,23,42,0.28);">
                  <div class="field">
                    <label>选择新落地页</label>
                    <select class="input small" data-upd-lp-url="${esc(c.global_cr_id)}">
                      ${buildGroupedLandingSelectOptions(landingPages, curLpUrlGuess, "")}
                    </select>
                  </div>
                  <div class="field">
                    <label>落地页版本名 lp_ver（留空即去掉版本）</label>
                    <input class="input mono small" data-upd-lp-ver="${esc(c.global_cr_id)}" value="${esc(c.lp_ver || "")}" placeholder="版本名（可不填），如 cat_best">
                  </div>
                  <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-save-lp-site="${esc(c.site_id)}" data-save-lp-code="${esc(c.store_cr_code)}" data-save-lp-gid="${esc(c.global_cr_id)}">保存并生成新链接</button>
                </div>
              </details>
              ${c._archived
                ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-archive-link-site="${esc(c.site_id)}" data-archive-link-code="${esc(c.store_cr_code)}" data-archive-next="0" title="恢复显示到当前素材链接列表">恢复显示</button>`
                : `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-archive-link-site="${esc(c.site_id)}" data-archive-link-code="${esc(c.store_cr_code)}" data-archive-next="1" title="仅从此列表隐藏不占视线，数据、归因与同步全部照常保留">📦 归档</button>`}
              <button type="button" class="lumi-btn lumi-btn--small" style="color:var(--error); border-color:var(--tint-err-border);" data-delete-link-site="${esc(c.site_id)}" data-delete-link-code="${esc(c.store_cr_code)}" title="调用独立站桥接口删除：未使用则永久删除作废，已有数据则自动安全归档保留全部数据">🗑️ 删除</button>
            </div>
          </div>
          ${c.url_needs_meta_sync ? `<div class="small" style="color:#f59e0b; font-weight:600;">⚠️ 该素材刚更换过落地页或版本号，请复制下方最新链接到 Meta 广告里替换旧链接！</div>` : ""}
          ${baseTrack ? `
            <div style="display:flex; gap:8px; align-items:center;">
              <input class="input mono small" style="flex:1; min-width:0;" readonly value="${esc(baseTrack)}" onclick="this.select()">
              <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" style="flex-shrink:0;" data-copy-txt="${esc(baseTrack)}">复制链接</button>
            </div>
          ` : ""}
        </div>
      `;
    };
    const initFilteredLinks = getFilteredSortedCreatives();

    main.innerHTML = `
      <div class="banner-info" style="padding:10px 14px;">
        <div class="small">
          <strong>🔗 生成专属投放链接</strong>
          <span class="muted"> · 一张图对应一条专属链接；发号前可随时点「🔍 预检」只读核验合规、撞图与文案（零发号副作用）</span>
        </div>
        <button type="button" id="btn-issue-sync-store" class="lumi-btn lumi-btn--tonal lumi-btn--small">🔄 刷新本店素材</button>
      </div>

      <div class="split-grid">
        <div style="display:flex; flex-direction:column; gap:14px; min-width:0;">
          <form id="form-pre-audit" class="stage-box">
          <div class="row-between" style="flex-wrap:wrap; gap:6px;">
            <span class="sub-title">上传素材 & 领追踪链接</span>
            <span class="small mono muted">${esc(activeSiteRow.current_brand_name || "VialCove")} · ${esc(curOpts.domain || activeSiteRow.active_clean_domain || "")}</span>
          </div>

          ${(() => {
            const pendingRxList = ((STATE.wb.pending_prescriptions_by_site || {})[activeSiteId] || []);
            const winnerCandidates = siteCreatives.slice(0, 30);
            if (!pendingRxList.length && !winnerCandidates.length) return "";
            return `
              <div class="recessed-box small" style="padding:8px 10px; gap:6px;">
                <div style="font-weight:600; color:var(--on-surface);">🧬 选填：血缘 / 处方归因挂载（便于跑马复盘追踪母本效果）</div>
                <div class="form-grid" style="gap:8px;">
                  ${pendingRxList.length ? `
                    <div class="field" style="margin:0;">
                      <label class="small muted">挂载待执行 AI 处方</label>
                      <select class="input" id="sel-issue-lineage-rx" style="font-size:12px;">
                        <option value="">不挂载处方（独立原创测图）</option>
                        ${pendingRxList.map(rx => {
                          const rxLabel = [rx.prescription_id, rx.recommended_hook_tag, rx.recommended_selling_tag, rx.camera_angle_tag].filter(Boolean).join(" · ");
                          return `<option value="${esc(rx.prescription_id)}" ${pre.prescription_id === rx.prescription_id ? "selected" : ""}>${esc(rxLabel)}</option>`;
                        }).join("")}
                      </select>
                    </div>
                  ` : ""}
                  ${winnerCandidates.length ? `
                    <div class="field" style="margin:0;">
                      <label class="small muted">母本素材（若为爆款裂变/换皮）</label>
                      <select class="input" id="sel-issue-parent-winner" style="font-size:12px;">
                        <option value="">无母本（全新创意）</option>
                        ${winnerCandidates.map(wc => {
                          const lbl = `${wc.store_cr_code || wc.global_cr_id} · ${wc.hook_tag || ""}/${wc.selling_point_tag || ""}${wc.store_remark ? " · " + String(wc.store_remark).slice(0, 18) : ""}`;
                          return `<option value="${esc(wc.global_cr_id)}" ${pre.parent_seed_cr_id === wc.global_cr_id ? "selected" : ""}>${esc(lbl)}</option>`;
                        }).join("")}
                      </select>
                    </div>
                  ` : ""}
                </div>
                <input type="hidden" name="parent_seed_cr_id" value="${esc(pre.parent_seed_cr_id || "")}">
              </div>
            `;
          })()}

          ${pre.prescription_id ? `
            <div class="proposal-box small" style="background:var(--positive-container); border-color:#86efac; padding:8px 10px;">
              <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                <div>
                  <strong style="color:var(--positive);">🎯 已挂载处方</strong>
                  <span class="muted"> · ${esc(_shortSkin(pre.locked_skin_labels_cn?.camera_angle_cn || pre.camera_angle_tag))} / ${esc(_shortSkin(pre.locked_skin_labels_cn?.scene_carrier_cn || pre.scene_carrier_tag))} / ${esc(_shortSkin(pre.locked_skin_labels_cn?.vial_arrangement_cn || pre.vial_arrangement_tag))}</span>
                </div>
                <button type="button" id="btn-clear-rx-mount" class="lumi-btn lumi-btn--small">取消</button>
              </div>
              <input type="hidden" name="prescription_id" value="${esc(pre.prescription_id)}">
              <input type="hidden" name="camera_angle_tag" value="${esc(pre.camera_angle_tag || "")}">
              <input type="hidden" name="scene_carrier_tag" value="${esc(pre.scene_carrier_tag || "")}">
              <input type="hidden" name="vial_arrangement_tag" value="${esc(pre.vial_arrangement_tag || "")}">
              <input type="hidden" name="cap_palette_tag" value="${esc(pre.cap_palette_tag || "")}">
            </div>
          ` : ""}

          ${pre.from_ad_id ? `
            <div class="proposal-box small" style="background:#fef3c7; border-color:#f59e0b;">
              <div class="row-between">
                <div>
                  <strong>📌 补传素材：广告 <span class="mono">${esc(pre.from_ad_id)}</span></strong>
                  <div class="muted">上传并生成链接后，这条广告之前的访客与订单数据会自动归到新生成的素材编号下。</div>
                </div>
                <button type="button" id="btn-clear-from-ad" class="lumi-btn lumi-btn--small">取消补传</button>
              </div>
              <input type="hidden" name="from_ad_id" value="${esc(pre.from_ad_id)}">
            </div>
          ` : ""}

          <div class="form-grid">
            <div class="field">
              <label>投放店铺</label>
              <select class="input" name="site_id" id="sel-issue-site-id">
                ${sites.map(s => `<option value="${esc(s.site_id)}" ${activeSiteId === s.site_id ? "selected" : ""}>${esc(s.site_display_name)}</option>`).join("")}
              </select>
            </div>
            <div class="field">
              <label>目标市场 *</label>
              <select class="input" name="target_country" id="sel-issue-country">
                <option value="US" ${pre.target_country !== "PR" ? "selected" : ""}>美国 (US)</option>
                <option value="PR" ${pre.target_country === "PR" ? "selected" : ""}>波多黎各 (PR)</option>
              </select>
            </div>
          </div>

          <div class="field">
            <label>素材类型</label>
            <div class="chip-row" style="padding-top:2px;">
              <label class="small" style="display:flex; align-items:center; gap:4px; cursor:pointer;">
                <input type="radio" name="media_kind_ui" value="IMAGE" ${!isVideoKind ? "checked" : ""}> <strong>图文素材</strong><span class="muted">（单图、轮播）</span>
              </label>
              <label class="small" style="display:flex; align-items:center; gap:4px; cursor:pointer;">
                <input type="radio" name="media_kind_ui" value="VIDEO" ${isVideoKind ? "checked" : ""}> <strong>视频素材</strong><span class="muted">（传封面图即可）</span>
              </label>
            </div>
            <input type="hidden" name="media_type" id="hid-issue-media-type" value="${isVideoKind ? "VIDEO" : "STATIC_IMAGE"}">
          </div>

          ${pre.lab_analysis_id ? `
            <div class="proposal-box small" style="background:var(--positive-container); border-color:#86efac;">
              <div class="row-between">
                <div style="display:flex; gap:10px; align-items:center;">
                  ${pre.uploaded_thumbnail_url ? `<img class="thumb-sm" src="${esc(pre.uploaded_thumbnail_url)}">` : ""}
                  <div>
                    <strong style="color:var(--positive);">✅ 已挂载【素材解析与改优】原图 (${esc(pre.lab_analysis_id)}) · 免二次重传！</strong>
                    <div class="muted">可直接点击下方按钮生成链接；若重绘了新图，也可在下方重新选择文件覆盖。</div>
                  </div>
                </div>
                <button type="button" id="btn-clear-lab-mount" class="lumi-btn lumi-btn--small">改传本地新图</button>
              </div>
              <input type="hidden" name="lab_analysis_id" value="${esc(pre.lab_analysis_id)}">
            </div>
          ` : ""}

          ${(!pre.lab_analysis_id && STATE.issuePendingFile) ? `
            <div class="proposal-box small" id="pending-issue-file-box" style="background:var(--positive-container); border-color:#86efac; padding:8px 10px;">
              <div class="row-between" style="gap:8px; flex-wrap:wrap;">
                <div style="display:flex; gap:10px; align-items:center; min-width:0;">
                  ${STATE.issuePendingFileUrl ? `<img class="thumb-sm" src="${esc(STATE.issuePendingFileUrl)}" alt="已选素材">` : ""}
                  <div style="min-width:0;">
                    <strong style="color:var(--positive); word-break:break-all;">✅ 已暂存待上传素材：${esc(STATE.issuePendingFile.name)}</strong>
                    <div class="muted">预检后无需重新上传，直接点下方「上传并生成专属链接」即可；如需换图可直接重选文件。</div>
                  </div>
                </div>
                <button type="button" id="btn-clear-pending-file" class="lumi-btn lumi-btn--small">清除重选</button>
              </div>
            </div>
          ` : ""}

          <div class="field">
            <label id="lbl-issue-file">${(pre.lab_analysis_id || STATE.issuePendingFile) ? "替换图片（可选）" : (isVideoKind ? "视频封面图 *" : "素材图片 *")}</label>
            <input class="input" id="inp-issue-file" type="file" name="file" accept=".jpg,.jpeg,.png,.gif,.webp,image/*" ${(pre.lab_analysis_id || STATE.issuePendingFile) ? "" : "required"}>
          </div>

          <div class="form-grid">
            <div class="field">
              <label>钩子（吸引人点进来的点）*</label>
              <select class="input" name="hook_tag" required>
                ${hookOpts.map(o => `<option value="${esc(o.value)}" ${(curHook === o.value || curHook === o.label) ? "selected" : ""}>${esc(o.label)}</option>`).join("")}
              </select>
            </div>
            <div class="field">
              <label>核心卖点 *</label>
              <select class="input" name="selling_point_tag" required>
                ${angleOpts.map(o => `<option value="${esc(o.value)}" ${(curAngle === o.value || curAngle === o.label) ? "selected" : ""}>${esc(o.label)}</option>`).join("")}
              </select>
            </div>
          </div>

          <div class="field">
            <div class="row-between" style="gap:8px; flex-wrap:wrap;">
              <label>客户点进来打开哪个页面 * (${landingPages.length} 个)</label>
              <input class="input small" id="inp-lp-search" style="max-width:220px; padding:3px 8px;" placeholder="🔍 搜商品名或分类" value="${esc(pre.lp_search || "")}">
            </div>
            <select class="input" name="landing_url" id="sel-issue-landing-url" required>
              ${buildGroupedLandingSelectOptions(landingPages, curLandingUrl, pre.lp_search || "")}
            </select>
          </div>

          <input type="hidden" name="primary_text" value="${esc(pre.primary_text || "")}">
          <input type="hidden" name="headline_text" value="${esc(pre.headline_text || "")}">
          <input type="hidden" name="description_text" value="${esc(pre.description_text || "")}">
          <input type="hidden" name="auto_issue" id="hid-auto-issue" value="1">
          <input type="hidden" name="force_issue" id="hid-force-issue" value="1">
          <input type="hidden" name="format_tag" id="sel-issue-fmt" value="${esc(curFmt || (isVideoKind ? "vid" : "img"))}">
          <input type="hidden" name="lang_tag" id="sel-issue-lang" value="${esc(curLang || (pre.target_country === "PR" ? "es" : "en"))}">
          <input type="hidden" name="store_remark" value="${esc(pre.store_remark || "")}">
          <input type="hidden" name="lp_ver" value="${esc(pre.lp_ver || "")}">
          <input type="hidden" name="call_to_action" value="${esc(pre.call_to_action || "SHOP_NOW")}">
          <input type="hidden" name="post_format" value="${esc(pre.post_format || "SINGLE_IMAGE_VIDEO")}">
          <input type="hidden" name="page_name_used" value="${esc(pre.page_name_used || "Official Lab Supply")}">
          <input type="hidden" name="l1_product_line" value="${esc(pre.l1_product_line || "")}">
          <input type="hidden" name="l1_offer_structure" value="${esc(pre.l1_offer_structure || "")}">
          <input type="hidden" name="l1_target_tier" value="${esc(pre.l1_target_tier || "")}">
          <input type="hidden" name="concept_id" value="${esc(pre.concept_id || "")}">
          <div style="display:grid; grid-template-columns: minmax(110px, 0.42fr) 1fr; gap:8px;">
            <button type="button" id="btn-issue-precheck" class="lumi-btn lumi-btn--tonal" style="justify-content:center; height:38px;">🔍 预检</button>
            <button type="submit" id="btn-submit-direct-issue" class="lumi-btn lumi-btn--accent" style="justify-content:center; height:38px;">上传并生成专属链接</button>
          </div>
        </form>

        <div class="stage-box" id="my-creative-links-box">
          <div class="row-between" style="flex-wrap:wrap; gap:6px;">
            <div>
              <span class="sub-title" id="my-creative-links-count">${STATE.issueLinksShowArchived ? `已归档素材链接（${initFilteredLinks.length}）` : `我的素材链接（${initFilteredLinks.length}${initFilteredLinks.length !== currentViewPool.length ? ` / 共 ${currentViewPool.length}` : ""}）`}</span>
              <div class="small muted">${STATE.issueLinksShowArchived ? "这些链接仅从此列表隐藏，所有订单、访客、赛马与同步数据照常运行，可随时点「恢复显示」。" : "复制链接粘到 Facebook 广告「网址」一栏；点「归档」仅从本列表隐藏不占视线，其余数据与同步全部照常。"}</div>
            </div>
            <div class="chip-row small">
              ${STATE.issueLinksShowArchived
                ? `<button type="button" id="btn-toggle-archived-links" class="lumi-btn lumi-btn--accent lumi-btn--small">← 返回当前链接 (${activeLinkCreatives.length})</button>`
                : (archivedLinkCreatives.length ? `<button type="button" id="btn-toggle-archived-links" class="lumi-btn lumi-btn--tonal lumi-btn--small">📦 已归档 (${archivedLinkCreatives.length})</button>` : "")}
              <span class="pill-ok">${esc(activeSiteRow.site_display_name || activeSiteId)}</span>
            </div>
          </div>

          <div style="display:flex; flex-direction:column; gap:6px;">
            <div style="display:flex; flex-wrap:wrap; gap:6px; align-items:center;">
              <input class="input small" id="inp-links-search" style="flex:1 1 160px; min-width:130px; padding:5px 9px;" placeholder="🔍 搜文件名 / 编号 / 落地页" value="${esc(STATE.issueLinksQuery || "")}">
              <select class="input small" id="sel-links-country" style="flex:0 1 auto; width:auto; min-width:110px; padding:5px 8px;" title="按投放国家筛选">
                <option value="" ${!STATE.issueLinksCountry ? "selected" : ""}>全部国家</option>
                ${Array.from(linkCountrySet).map(cc => `<option value="${esc(cc)}" ${STATE.issueLinksCountry === cc ? "selected" : ""}>${esc(formatLinkCountryPill(cc))}</option>`).join("")}
              </select>
              <select class="input small" id="sel-links-sort" style="flex:0 1 auto; width:auto; min-width:128px; padding:5px 8px;" title="按创建时间排序">
                <option value="created_desc" ${STATE.issueLinksSort !== "created_asc" ? "selected" : ""}>时间：最新在前</option>
                <option value="created_asc" ${STATE.issueLinksSort === "created_asc" ? "selected" : ""}>时间：最早在前</option>
              </select>
            </div>
            <div style="display:flex; flex-wrap:wrap; gap:6px; align-items:center;">
              <select class="input small" id="sel-links-time-preset" style="flex:0 1 auto; width:auto; min-width:108px; padding:5px 8px;" title="按创建时间快捷筛选">
                <option value="ALL" ${STATE.issueLinksTimePreset === "ALL" ? "selected" : ""}>📅 全部时间</option>
                <option value="TODAY" ${STATE.issueLinksTimePreset === "TODAY" ? "selected" : ""}>今天</option>
                <option value="YESTERDAY" ${STATE.issueLinksTimePreset === "YESTERDAY" ? "selected" : ""}>昨天</option>
                <option value="LAST_3D" ${STATE.issueLinksTimePreset === "LAST_3D" ? "selected" : ""}>近 3 天</option>
                <option value="LAST_7D" ${STATE.issueLinksTimePreset === "LAST_7D" ? "selected" : ""}>近 7 天</option>
                <option value="LAST_30D" ${STATE.issueLinksTimePreset === "LAST_30D" ? "selected" : ""}>近 30 天</option>
                <option value="CUSTOM" ${STATE.issueLinksTimePreset === "CUSTOM" ? "selected" : ""}>自定义日期</option>
              </select>
              <input type="date" class="input small mono" id="inp-links-date-from" style="flex:0 1 132px; min-width:122px; padding:4px 7px;" title="开始日期（北京时间）" value="${esc(STATE.issueLinksDateFrom || "")}">
              <span class="small muted">至</span>
              <input type="date" class="input small mono" id="inp-links-date-to" style="flex:0 1 132px; min-width:122px; padding:4px 7px;" title="结束日期（北京时间）" value="${esc(STATE.issueLinksDateTo || "")}">
              <button type="button" id="btn-links-reset-filters" class="lumi-btn lumi-btn--small" style="${hasActiveLinkFilters() ? "" : "display:none;"}">清空筛选</button>
            </div>
          </div>

          <div id="my-creative-links-list" style="display:flex; flex-direction:column; gap:8px;">
            ${initFilteredLinks.length
              ? initFilteredLinks.map(renderLinkCardItemHtml).join("")
              : `<div class="recessed-box small muted">${currentViewPool.length ? "当前筛选条件下没有匹配的素材链接，可清空筛选条件查看全部。" : (STATE.issueLinksShowArchived ? "暂无已归档链接。" : (archivedLinkCreatives.length ? `当前活跃列表为空（另有 ${archivedLinkCreatives.length} 条已归档，可点右上角「已归档」查看）。` : "当前店铺暂无已生成链接的素材记录（可在上方上传首张素材生成链接）。"))}</div>`}
          </div>
        </div>
        </div>

        <div class="stage-box" id="issue-ai-analysis-panel">
          <span class="sub-title">AI 预检结果 & 生成的专属链接</span>

          ${curOpts.bridge_error_cn ? `
            <div class="banner-err small row-between" style="gap:8px; flex-wrap:wrap;">
              <div><strong>⚠️ 独立站连接波动：</strong>${esc(curOpts.bridge_error_cn)}（跨境网络偶发抖动，点右侧重试即可恢复，线上站不会本地伪造编号）</div>
              <button type="button" id="btn-retry-bridge-opts" class="lumi-btn lumi-btn--small" style="flex-shrink:0;">🔄 重试连接</button>
            </div>
          ` : ""}

          ${STATE.issuePrecheckResult ? (() => {
            const pc = STATE.issuePrecheckResult;
            const vCls = pc.verdict === "BLOCK" ? "banner-warn" : (pc.verdict === "WARN" ? "banner-warn" : "proposal-box");
            const vBadge = pc.verdict === "BLOCK" ? "⚠️ 风险提醒（不拦上传）" : (pc.verdict === "WARN" ? "⚠️ 预警" : "✅ 通过");
            const lpChk = pc.landing_match_check || {};
            const sugs = pc.copy_suggestions || [];
            return `
              <div style="display:flex; flex-direction:column; gap:10px; border:1px solid var(--border-strong); border-radius:10px; padding:12px; background:var(--bg-inset);">
                <div class="${vCls} small" style="margin:0;">
                  <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                    <strong>${vBadge} · ${esc(pc.verdict_label_cn || "预检完成")}</strong>
                    <span class="pill-tag">只读预检 · 零 Cxxxx 消耗</span>
                  </div>
                </div>
                ${(pc.hard_gate_violations || []).map(v => `
                  <div class="banner-warn small"><strong>⚠️ 风险提醒 [${esc(v.code)}]</strong> ${esc(v.match || "")}：${esc(v.reason || "")}</div>
                `).join("")}
                ${(pc.soft_warnings || []).map(w => `
                  <div class="banner-info small"><strong>💡 优化提醒 [${esc(w.code)}]</strong> ${esc(w.match || "")}：${esc(w.reason || "")}</div>
                `).join("")}
                ${(pc.visual_qa_points || []).length ? `
                  <div class="recessed-box small" style="gap:4px;">
                    <strong>🔎 视觉 / 合规 / 防撞图核验：</strong>
                    ${pc.visual_qa_points.map(pt => `<div>• ${esc(pt)}</div>`).join("")}
                    ${(lpChk.notes || []).map(n => `<div>• 落地页核验：${esc(n)}</div>`).join("")}
                  </div>
                ` : ""}
                ${sugs.length ? `
                  <div style="display:flex; flex-direction:column; gap:6px;">
                    <div class="small"><strong>📝 AI 配套文案建议（看图定制 · 全盘跨站防撞句，签发链接后自动保存到下方卡片）：</strong></div>
                    ${pc.visual_anchor_cn ? `<div class="small muted">🎯 画面锚点：${esc(pc.visual_anchor_cn)}</div>` : ""}
                    ${sugs.map((sg, sIdx) => {
                      const sCls = sIdx === 0 ? "is-shock" : (sIdx === 1 ? "is-urgency" : "is-sniper");
                      return `
                      <div class="mem-item small" style="padding:8px 10px;">
                        <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                            ${sg.style_badge ? `<span class="copy-style-pill ${sCls}">${esc(sg.style_badge)}</span>` : ""}
                            <strong>${esc(sg.angle || `建议文案 ${sIdx + 1}`)}</strong>
                          </div>
                          <div class="chip-row">
                            <button type="button" class="lumi-btn lumi-btn--small" data-copy-txt="${esc(`Primary: ${sg.primary_text || ""}\nHeadline: ${sg.headline_text || ""}\nDescription: ${sg.description_text || ""}`)}">📋 复制</button>
                          </div>
                        </div>
                        <div style="white-space:pre-wrap; margin-top:4px; line-height:1.5;">${esc(sg.primary_text || "")}</div>
                        <div style="margin-top:3px;"><strong>标题：</strong>${esc(sg.headline_text || "")}</div>
                        <div class="muted"><strong>副标题：</strong>${esc(sg.description_text || "")}</div>
                      </div>
                    `;
                    }).join("")}
                  </div>
                ` : ""}
              </div>
            `;
          })() : ""}

          ${audit ? `
            <div class="${audit.verdict === "HARD_GATE_BLOCK" ? "banner-warn" : "proposal-box"} small">
              <div><strong>${esc(issued && audit.verdict === "HARD_GATE_BLOCK" ? "已按要求放行生成专属链接（下方风险提醒仅供参考）" : audit.gate_summary)}</strong></div>
            </div>
            ${(audit.hard_gate_violations || []).map(v => `<div class="banner-warn small"><strong>⚠️ 风险提醒 [${esc(v.code)}]</strong> ${esc(v.match)}：${esc(v.reason)}</div>`).join("")}
            ${!issued ? `
              <form id="form-confirm-link" class="recessed-box">
                <div class="small muted">${audit.verdict === "HARD_GATE_BLOCK" ? "以上仅为风险提醒，系统不做硬限制；确认要投可直接点下方按钮签发 <code>Cxxxx</code> 编号：" : "预审已完成，确认下方选项即可正式向独立站申请 <code>Cxxxx</code> 编号："}</div>
                ${audit.can_explore_bypass ? `<label class="small"><input type="checkbox" name="use_exploration_bypass" checked> 消耗 1 个本周新创意试错名额放行（剩余 ${audit.remaining_explore_quota} 个）</label>` : ""}
                <button type="submit" class="lumi-btn lumi-btn--accent" style="justify-content:center;">${audit.verdict === "HARD_GATE_BLOCK" ? "忽略风险提醒，继续生成专属追踪链接" : "确认向独立站签发专属追踪链接"}</button>
              </form>
            ` : ""}
          ` : ""}

          ${issued ? `
            <div class="proposal-box" style="background:var(--positive-container); border-color:#86efac; display:flex; flex-direction:column; gap:8px;">
              <div class="row-between">
                <strong style="color:var(--positive);">✅ 已签发独立站投放链接：${esc(issued.store_cr_code)}（${esc(issued.global_cr_id)}）</strong>
                <span class="pill-ok">${esc(issued.landing_label || issued.store_cr_code)}</span>
              </div>
              ${(issued.warnings && issued.warnings.length) ? `
                <div class="banner-warn small"><strong>⚠️ 独立站提示：</strong>${esc(issued.warnings.join(" · "))}</div>
              ` : ""}
              <div class="small">
                <div class="row-between" style="gap:8px; flex-wrap:wrap; margin-bottom:4px;">
                  <strong>专属投放链接（粘到 Facebook 广告「网站网址」一栏）：</strong>
                  <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-copy-txt="${esc(issued.tracking_url)}">📋 复制链接</button>
                </div>
                <input class="input mono small" readonly value="${esc(issued.tracking_url)}" onclick="this.select()">
              </div>
              <div class="small row-between" style="gap:8px; flex-wrap:wrap;">
                <div><strong>推荐广告名称：</strong><span class="mono">${esc(issued.wp_suggested_ad_name || issued.standard_ad_name)}</span></div>
                <button type="button" class="lumi-btn lumi-btn--small" data-copy-txt="${esc(issued.wp_suggested_ad_name || issued.standard_ad_name)}">📋 复制名称</button>
              </div>
              <div class="small muted">💡 广告名称以 <code>${esc(issued.store_cr_code)}</code> 开头即可，同一张图的多条广告共用这一条链接。</div>
              ${(issuedPrimary || issuedHeadline || issuedDesc) ? `
                <div class="chip-row small">
                  ${issuedPrimary ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-copy-txt="${esc(issuedPrimary)}">📋 复制正文</button>` : ""}
                  ${issuedHeadline ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-copy-txt="${esc(issuedHeadline)}">📋 复制标题</button>` : ""}
                  ${issuedDesc ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-copy-txt="${esc(issuedDesc)}">📋 复制副标题</button>` : ""}
                </div>
              ` : ""}
              <div class="recessed-box small" style="background:var(--bg-inset); display:flex; flex-direction:column; gap:4px;">
                <div style="font-weight:700;">📌 Facebook 后台 3 步核对：</div>
                <div>1. <strong>广告系列</strong>：目标选「销量」→ 关掉「赋能型广告系列预算」</div>
                <div>2. <strong>广告组</strong>：转化发生的位置选「网站」→ 成效目标选「购物」→ 点「切换到原始受众选项」设年龄 <strong>${esc(activeRules.ageRange)}</strong> → <strong style="${activeRules.hasCloak ? "color:var(--error);" : ""}">${esc(activeRules.placementInlineCn)}</strong></div>
                <div>3. <strong>广告</strong>：取消「多广告主广告」→ 按钮选「<strong>${esc(issuedCta)}</strong>」→ <strong style="color:var(--error);">关掉「进阶赋能型创意」</strong> → 「网址参数」留空</div>
              </div>
            </div>
          ` : (!audit && !STATE.issuePrecheckResult ? `<div class="recessed-box small muted">在左侧选好图片、钩子、卖点与落地页后，可先点「🔍 预检」查风险并获取 3 套配套文案建议（绝不提前消耗 C 编号），确认无误再点「上传并生成专属链接」。</div>` : "")}
        </div>
      </div>

      ${(actionableUnregAds.length || noiseUnregAds.length || ignoredUnregAds.length) ? `
        <div class="stage-box" style="gap:12px;">
          ${actionableUnregAds.length ? `
            <div class="row-between" style="flex-wrap:wrap; gap:8px;">
              <div>
                <span class="sub-title" style="color:var(--error);">⚠️ 真实漏参广告·待归位（共 ${actionableUnregAds.length} 条）</span>
                <div class="small muted">这些广告已产生真实访客或 Meta 花费，但网址漏填了 <code>?cr=Cxxxx</code> 素材编号。直接点「归到这个素材」或「补传素材」即可把历史流量和订单认领回来。</div>
              </div>
            </div>
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>判别与来源</th><th>广告编号 / 名称</th><th>数据信号</th><th>建议动作</th></tr></thead>
                <tbody>
                  ${actionableUnregAds.map(w => {
                    const isNumericAd = /^\d{6,25}$/.test(String(w.ad_id || ""));
                    const seenBjt = w.first_seen_ms ? formatLinkCreatedBjt(new Date(Number(w.first_seen_ms)).toISOString()).dateTimeStr : "";
                    return `
                      <tr>
                        <td class="small">
                          <span class="pill-err">${esc(w.triage_badge_cn || "⚠️ 真实漏参·待归位")}</span>
                          <div class="muted" style="margin-top:3px;">${esc(w.source)}${seenBjt ? ` · 首次 ${esc(seenBjt)}` : ""}</div>
                        </td>
                        <td>
                          <div class="mono small"><strong>${esc(w.ad_id || "-")}</strong></div>
                          <div class="small">${esc(w.ad_name || "-")}</div>
                          ${w.triage_reason_cn ? `<div class="small muted" style="margin-top:2px; max-width:340px;">${esc(w.triage_reason_cn)}</div>` : ""}
                        </td>
                        <td class="mono small">
                          点击 ${w.clicks || 0} · 访客 ${w.visitors || 0}${w.spend_usd != null && Number(w.spend_usd) > 0 ? ` · $${Number(w.spend_usd).toFixed(2)}` : ""}
                          <div class="muted">${w.in_meta_csv ? "✅ 已出现在 Meta CSV 报表" : "暂未在 Meta CSV 报表出现"}</div>
                        </td>
                        <td>
                          <div class="chip-row">
                            ${siteCreatives.length ? `
                              <select class="input small" style="width:auto;">
                                ${siteCreatives.map(c => `<option value="${esc(c.store_cr_code)}">${esc(c.store_cr_code)} (${esc(c.hook_tag || "")})</option>`).join("")}
                              </select>
                              <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-reclaim-site="${esc(w.site_id)}" data-reclaim-ad="${esc(w.ad_id || "")}" data-reclaim-name="${esc(w.ad_name || "")}">归到这个素材</button>
                            ` : `<span class="small muted">暂无已有素材，请补传→</span>`}
                            ${isNumericAd ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-backfill-upload-ad="${esc(w.ad_id)}" data-backfill-site="${esc(w.site_id)}">补传素材</button>` : ""}
                            ${w.ad_id ? `<button type="button" class="lumi-btn lumi-btn--small" data-ignore-unreg-site="${esc(w.site_id)}" data-ignore-unreg-ad="${esc(w.ad_id)}" data-ignore-unreg-name="${esc(w.ad_name || "")}" title="确认不是在投广告时可忽略隐藏">忽略</button>` : ""}
                          </div>
                        </td>
                      </tr>
                    `;
                  }).join("")}
                </tbody>
              </table>
            </div>
          ` : `
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <div>
                <span class="sub-title" style="color:var(--positive);">✅ 当前无真实漏参在投广告</span>
                <div class="small muted">你的在投素材链接归因正常，下方仅收起疑似爬虫探测或已忽略的历史噪音记录。</div>
              </div>
            </div>
          `}

          ${noiseUnregAds.length ? `
            <details class="recessed-box small" style="padding:10px 12px;">
              <summary style="cursor:pointer; font-weight:600; color:var(--text-secondary);">
                🤖 疑似审核爬虫 / 0 流量探测记录（共 ${noiseUnregAds.length} 条 · 默认折叠，无需绑定，建议点「忽略噪音」）
              </summary>
              <div class="small muted" style="margin:6px 0 8px;">以下记录均为 0 花费、0 有效访客且未出现在 Meta 报表的一次性访问（常见于 Meta 审核机器人/反斗篷扫描用随机假 ID 探测页面），切勿误绑到真实素材。</div>
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th>自动判别</th><th>捕获编号 / 名称</th><th>诊断依据</th><th>处理</th></tr></thead>
                  <tbody>
                    ${noiseUnregAds.map(w => {
                      const seenBjt = w.first_seen_ms ? formatLinkCreatedBjt(new Date(Number(w.first_seen_ms)).toISOString()).dateTimeStr : "";
                      return `
                        <tr>
                          <td class="small">
                            <span class="pill-muted">${esc(w.triage_badge_cn || "🤖 疑似爬虫噪音")}</span>
                            ${seenBjt ? `<div class="muted mono" style="margin-top:2px;">北京时间 ${esc(seenBjt)}</div>` : ""}
                          </td>
                          <td>
                            <div class="mono small">${esc(w.ad_id || "-")}</div>
                            <div class="small muted">${esc(w.ad_name || "-")}</div>
                          </td>
                          <td class="small muted" style="max-width:340px;">
                            <div>点击 ${w.clicks || 0} · 访客 ${w.visitors || 0} · 花费 $0 · 未在 Meta CSV 出现</div>
                            <div style="margin-top:2px;">${esc(w.triage_reason_cn || "一次性空探测，建议直接忽略")}</div>
                          </td>
                          <td>
                            <div class="chip-row">
                              <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-ignore-unreg-site="${esc(w.site_id)}" data-ignore-unreg-ad="${esc(w.ad_id || "")}" data-ignore-unreg-name="${esc(w.ad_name || "")}">🙈 忽略噪音</button>
                              ${siteCreatives.length ? `
                                <details class="small" style="display:inline-block;">
                                  <summary style="cursor:pointer; color:var(--text-muted); font-size:11.5px;">仍要手动归位</summary>
                                  <div class="chip-row" style="margin-top:4px;">
                                    <select class="input small" style="width:auto;">
                                      ${siteCreatives.map(c => `<option value="${esc(c.store_cr_code)}">${esc(c.store_cr_code)} (${esc(c.hook_tag || "")})</option>`).join("")}
                                    </select>
                                    <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-reclaim-site="${esc(w.site_id)}" data-reclaim-ad="${esc(w.ad_id || "")}" data-reclaim-name="${esc(w.ad_name || "")}">归到这个素材</button>
                                  </div>
                                </details>
                              ` : ""}
                            </div>
                          </td>
                        </tr>
                      `;
                    }).join("")}
                  </tbody>
                </table>
              </div>
            </details>
          ` : ""}

          ${ignoredUnregAds.length ? `
            <details class="small" style="padding:2px 4px;">
              <summary style="cursor:pointer; color:var(--text-muted);">已忽略的噪音记录（${ignoredUnregAds.length} 条 · 可随时恢复）</summary>
              <div class="table-wrap" style="margin-top:6px;">
                <table class="data-table">
                  <thead><tr><th>已忽略广告编号</th><th>原名称</th><th>忽略时间</th><th>操作</th></tr></thead>
                  <tbody>
                    ${ignoredUnregAds.map(ig => `
                      <tr>
                        <td class="mono small">${esc(ig.ad_id)}</td>
                        <td class="small muted">${esc(ig.ad_name || "-")}</td>
                        <td class="mono small muted">${esc(formatLinkCreatedBjt(ig.ignored_at).dateTimeStr || "-")}</td>
                        <td><button type="button" class="lumi-btn lumi-btn--small" data-restore-unreg-site="${esc(activeSiteId)}" data-restore-unreg-ad="${esc(ig.ad_id)}">↩️ 恢复</button></td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
              </div>
            </details>
          ` : ""}
        </div>
      ` : ""}
    `;

    // Retry store bridge options inline when a transient cross-border hiccup occurs
    document.getElementById("btn-retry-bridge-opts")?.addEventListener("click", async e => {
      if (!activeSiteId) return;
      const btn = e.currentTarget;
      btn.disabled = true;
      btn.textContent = "重连中…";
      try {
        const fresh = await api(`/api/store/${encodeURIComponent(activeSiteId)}/link-options`);
        STATE.siteOptionsCache[activeSiteId] = fresh;
        if (STATE.wb && STATE.wb.selected_site_id === activeSiteId) {
          STATE.wb.store_link_options = fresh;
        }
        toast("✅ 独立站连接已恢复");
        renderIssueLinkPage();
      } catch (err) {
        btn.disabled = false;
        btn.textContent = "🔄 重试连接";
        toast("重连失败：" + err.message);
      }
    });

    // Site switcher -> load store options & re-render
    document.getElementById("sel-issue-site-id")?.addEventListener("change", async e => {
      const nextSid = e.target.value;
      STATE.linkPrefill = { ...(STATE.linkPrefill || {}), site_id: nextSid, landing_url: "", lp_search: "" };
      STATE.linkDraftAudit = null;
      STATE.linkIssuedResult = null;
      if (!STATE.siteOptionsCache[nextSid]) {
        try {
          STATE.siteOptionsCache[nextSid] = await api(`/api/store/${encodeURIComponent(nextSid)}/link-options`);
        } catch (err) { toast("拉取该店选项异常：" + err.message); }
      }
      renderIssueLinkPage();
    });

    // Sync store catalog & unregistered ads right from issue page
    document.getElementById("btn-issue-sync-store")?.addEventListener("click", async () => {
      if (!activeSiteId) return;
      toast(`正在从独立站同步 ${activeSiteId} 最新素材与未登记广告…`);
      try {
        await api(`/api/store/${encodeURIComponent(activeSiteId)}/pull-bridge`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ days: 14, mode: "last" }),
        });
        STATE.siteOptionsCache[activeSiteId] = await api(`/api/store/${encodeURIComponent(activeSiteId)}/link-options`);
        await refreshWorkbenchData();
        toast("同步完成：已刷新本店素材链接与未登记广告池");
        renderIssueLinkPage();
      } catch (err) { toast("同步失败：" + err.message); }
    });

    // Auto-sync default copy language when switching US / PR market
    document.getElementById("sel-issue-country")?.addEventListener("change", e => {
      const cc = e.target.value;
      const langSel = document.getElementById("sel-issue-lang");
      if (langSel) {
        const hit = cc === "PR"
          ? langOpts.find(o => String(o.value).toLowerCase() === "es" || String(o.label).includes("西"))
          : langOpts.find(o => String(o.value).toLowerCase() === "en" || String(o.label).includes("英"));
        if (hit) langSel.value = hit.value;
      }
    });

    // Image vs Video radio toggle (matches `pc-buyer-ads` behavior: switching to Video auto-selects `视频` format)
    main.querySelectorAll('input[name="media_kind_ui"]').forEach(rad => {
      rad.addEventListener("change", () => {
        const isVid = rad.value === "VIDEO" && rad.checked;
        const fmtSel = document.getElementById("sel-issue-fmt");
        let nextFmt = fmtSel ? fmtSel.value : "";
        if (isVid) {
          const vOpt = fmtOpts.find(o => o.value === "vid" || o.label.includes("视频"));
          if (vOpt) nextFmt = vOpt.value;
        } else if (nextFmt === "vid" || nextFmt === "视频") {
          const iOpt = fmtOpts.find(o => o.value === "img" || o.label.includes("单图"));
          if (iOpt) nextFmt = iOpt.value;
        }
        STATE.linkPrefill = {
          ...(STATE.linkPrefill || {}),
          site_id: activeSiteId,
          media_kind_ui: isVid ? "VIDEO" : "IMAGE",
          format_tag: nextFmt,
        };
        renderIssueLinkPage();
      });
    });

    // Live search filter on the 103 landing pages without losing form selections
    document.getElementById("inp-lp-search")?.addEventListener("input", e => {
      const kw = e.target.value;
      if (STATE.linkPrefill) STATE.linkPrefill.lp_search = kw;
      else STATE.linkPrefill = { site_id: activeSiteId, lp_search: kw };
      const lpSel = document.getElementById("sel-issue-landing-url");
      if (lpSel) {
        const prevVal = lpSel.value;
        lpSel.innerHTML = buildGroupedLandingSelectOptions(landingPages, prevVal || curLandingUrl, kw);
      }
    });

    document.getElementById("btn-clear-lab-mount")?.addEventListener("click", () => {
      if (STATE.linkPrefill) {
        delete STATE.linkPrefill.lab_analysis_id;
        delete STATE.linkPrefill.uploaded_thumbnail_url;
      }
      renderIssueLinkPage();
    });

    document.getElementById("btn-clear-from-ad")?.addEventListener("click", () => {
      if (STATE.linkPrefill) delete STATE.linkPrefill.from_ad_id;
      renderIssueLinkPage();
    });

    document.getElementById("sel-issue-lineage-rx")?.addEventListener("change", e => {
      const rxId = String(e.target.value || "").trim();
      const pendingRxList = ((STATE.wb.pending_prescriptions_by_site || {})[activeSiteId] || []);
      const found = pendingRxList.find(r => r.prescription_id === rxId);
      STATE.linkPrefill = { ...(STATE.linkPrefill || {}), site_id: activeSiteId };
      if (found) {
        STATE.linkPrefill.prescription_id = found.prescription_id;
        if (found.camera_angle_tag) STATE.linkPrefill.camera_angle_tag = found.camera_angle_tag;
        if (found.scene_carrier_tag) STATE.linkPrefill.scene_carrier_tag = found.scene_carrier_tag;
        if (found.vial_arrangement_tag) STATE.linkPrefill.vial_arrangement_tag = found.vial_arrangement_tag;
        if (found.cap_palette_tag) STATE.linkPrefill.cap_palette_tag = found.cap_palette_tag;
        if (found.recommended_hook_tag) STATE.linkPrefill.hook_tag = found.recommended_hook_tag;
        if (found.recommended_selling_tag) STATE.linkPrefill.selling_point_tag = found.recommended_selling_tag;
      } else {
        delete STATE.linkPrefill.prescription_id;
        delete STATE.linkPrefill.camera_angle_tag;
        delete STATE.linkPrefill.scene_carrier_tag;
        delete STATE.linkPrefill.vial_arrangement_tag;
        delete STATE.linkPrefill.cap_palette_tag;
        delete STATE.linkPrefill.locked_skin_labels_cn;
      }
      _saveLinkPrefillSession(STATE.linkPrefill);
      renderIssueLinkPage();
    });

    document.getElementById("sel-issue-parent-winner")?.addEventListener("change", e => {
      const pid = String(e.target.value || "").trim();
      STATE.linkPrefill = { ...(STATE.linkPrefill || {}), site_id: activeSiteId };
      if (pid) STATE.linkPrefill.parent_seed_cr_id = pid;
      else delete STATE.linkPrefill.parent_seed_cr_id;
      _saveLinkPrefillSession(STATE.linkPrefill);
      renderIssueLinkPage();
    });

    document.getElementById("btn-clear-rx-mount")?.addEventListener("click", () => {
      if (STATE.linkPrefill) {
        delete STATE.linkPrefill.prescription_id;
        delete STATE.linkPrefill.camera_angle_tag;
        delete STATE.linkPrefill.scene_carrier_tag;
        delete STATE.linkPrefill.vial_arrangement_tag;
        delete STATE.linkPrefill.cap_palette_tag;
        delete STATE.linkPrefill.locked_skin_labels_cn;
        _saveLinkPrefillSession(STATE.linkPrefill);
      }
      renderIssueLinkPage();
    });

    bindPrescriptionAndVocEvents(main, activeSiteId, () => renderIssueLinkPage());

    const formEl = document.getElementById("form-pre-audit");
    const autoInp = document.getElementById("hid-auto-issue");
    let activeAuditBtn = document.getElementById("btn-submit-direct-issue");

    // Preserve selected file across precheck / form re-renders so users NEVER need to re-upload after precheck
    document.getElementById("inp-issue-file")?.addEventListener("change", e => {
      const f = e.target.files?.[0];
      if (!f || f.size <= 0) return;
      const newKey = _fileKey(f);
      if (newKey !== _fileKey(STATE.issuePendingFile)) {
        STATE.issuePrecheckResult = null;
        STATE.issuePrecheckFileKey = "";
        STATE.linkDraftAudit = null;
        STATE.linkIssuedResult = null;
      }
      _setPendingIssueFile(f);
      e.target.removeAttribute("required");
      const lbl = document.getElementById("lbl-issue-file");
      if (lbl) lbl.textContent = `已选素材：${f.name}（可重选替换）`;
    });

    document.getElementById("btn-clear-pending-file")?.addEventListener("click", () => {
      _setPendingIssueFile(null);
      STATE.issuePrecheckResult = null;
      STATE.linkDraftAudit = null;
      STATE.linkIssuedResult = null;
      renderIssueLinkPage();
    });

    // Inline strictly READ-ONLY Pre-Check (`POST /api/creatives/precheck` — zero Cxxxx issuance side effects!)
    document.getElementById("btn-issue-precheck")?.addEventListener("click", async e => {
      const btn = e.currentTarget;
      if (!formEl) return;
      const fdRaw = new FormData(formEl);
      const lpUrl = String(fdRaw.get("landing_url") || "").trim();
      let lType = "CATEGORY";
      let lVal = lpUrl;
      if (lpUrl.includes("/product/")) {
        lType = "PRODUCT";
        lVal = lpUrl.split("/product/")[1].split("?")[0].replace(/^\/+|\/+$/g, "");
      } else if (lpUrl.includes("/product-category/")) {
        lType = "CATEGORY";
        lVal = lpUrl.split("/product-category/")[1].split("?")[0].replace(/^\/+|\/+$/g, "");
      } else if (lpUrl && lpUrl.replace(/\/+$/, "").split("/").length <= 3) {
        lType = "HOME";
        lVal = "/";
      }
      const fd = new FormData();
      fd.set("site_id", String(fdRaw.get("site_id") || activeSiteId));
      fd.set("target_country", String(fdRaw.get("target_country") || "US"));
      fd.set("media_type", String(fdRaw.get("media_type") || "STATIC_IMAGE"));
      fd.set("hook_tag", String(fdRaw.get("hook_tag") || ""));
      fd.set("selling_point_tag", String(fdRaw.get("selling_point_tag") || ""));
      fd.set("landing_type", lType);
      fd.set("landing_value", lVal);
      fd.set("primary_text", String(fdRaw.get("primary_text") || ""));
      fd.set("headline_text", String(fdRaw.get("headline_text") || ""));
      fd.set("description_text", String(fdRaw.get("description_text") || ""));
      const labId = String(fdRaw.get("lab_analysis_id") || "").trim();
      if (labId) fd.set("lab_analysis_id", labId);
      const rawFileObj = fdRaw.get("file");
      const activeFile = (rawFileObj && rawFileObj.size > 0) ? rawFileObj : STATE.issuePendingFile;
      if (activeFile && activeFile.size > 0) {
        if (_fileKey(activeFile) !== _fileKey(STATE.issuePendingFile)) {
          _setPendingIssueFile(activeFile);
        }
        fd.set("file", activeFile, activeFile.name || "creative.png");
      }

      STATE.linkPrefill = {
        ...(STATE.linkPrefill || {}),
        site_id: String(fdRaw.get("site_id") || activeSiteId),
        target_country: String(fdRaw.get("target_country") || "US"),
        hook_tag: String(fdRaw.get("hook_tag") || ""),
        selling_point_tag: String(fdRaw.get("selling_point_tag") || ""),
        landing_url: lpUrl,
        primary_text: String(fdRaw.get("primary_text") || ""),
        headline_text: String(fdRaw.get("headline_text") || ""),
        description_text: String(fdRaw.get("description_text") || ""),
      };

      try {
        await withAiLoading(btn, {
          label: "AI 预检中",
          bannerHost: formEl,
          stages: [
            "正在只读核验合规红线、品牌规则与跨站防撞图（零 Cxxxx 发号）…",
            "正在核验落地页承接匹配度并生成优化文案建议…",
          ],
        }, async () => {
          const pcRes = await api("/api/creatives/precheck", { method: "POST", body: fd });
          STATE.issuePrecheckResult = pcRes;
          STATE.issuePrecheckFileKey = activeFile ? _fileKey(activeFile) : (labId ? `lab::${labId}` : "");
          toast(pcRes.verdict === "BLOCK" ? "⚠️ 预检发现风险提醒（不做硬拦截，已保留所选素材，可直接点「上传并生成专属链接」）" : "✅ 预检完成（已保留所选素材与配套文案，直接点「上传并生成专属链接」即可）");
          if (STATE.activeTab === "issue_link") renderIssueLinkPage();
        });
      } catch (err) {
        toast("预检失败：" + err.message);
      }
    });

    document.getElementById("btn-submit-audit-only")?.addEventListener("click", e => {
      activeAuditBtn = e.currentTarget;
      if (autoInp) autoInp.value = "0";
      formEl?.requestSubmit();
    });
    document.getElementById("btn-submit-direct-issue")?.addEventListener("click", e => {
      activeAuditBtn = e.currentTarget;
      if (autoInp) autoInp.value = "1";
    });

    formEl?.addEventListener("submit", async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const wantAuto = String(fd.get("auto_issue") || "1") === "1";
      const rawFileObj = fd.get("file");
      const activeFile = (rawFileObj && rawFileObj.size > 0) ? rawFileObj : STATE.issuePendingFile;
      const labId = String(fd.get("lab_analysis_id") || "").trim();
      if ((!activeFile || activeFile.size === 0) && !labId) {
        toast("请先选择素材图片");
        document.getElementById("inp-issue-file")?.focus();
        return;
      }
      if (activeFile && activeFile.size > 0) {
        if (_fileKey(activeFile) !== _fileKey(STATE.issuePendingFile)) {
          _setPendingIssueFile(activeFile);
        }
        fd.set("file", activeFile, activeFile.name || "creative.png");
      }
      // Persist precheck companion copy suggestions & fast-track MD5 proof so prechecked uploads skip duplicate LLM wait
      const curFileKey = activeFile ? _fileKey(activeFile) : (labId ? `lab::${labId}` : "");
      const matchesPrecheck = Boolean(
        STATE.issuePrecheckResult
        && (!STATE.issuePrecheckFileKey || STATE.issuePrecheckFileKey === curFileKey)
      );
      const pcSugs = STATE.issuePrecheckResult?.copy_suggestions;
      if (matchesPrecheck && Array.isArray(pcSugs) && pcSugs.length) {
        fd.set("precheck_copy_suggestions_json", JSON.stringify(pcSugs));
      }
      if (matchesPrecheck && STATE.issuePrecheckResult?.file_md5) {
        fd.set("precheck_verified_md5", String(STATE.issuePrecheckResult.file_md5));
        fd.set("precheck_hard_violations_json", JSON.stringify(STATE.issuePrecheckResult.hard_gate_violations || []));
        if (STATE.issuePrecheckResult.visual_anchor_cn) {
          fd.set("precheck_visual_anchor_cn", String(STATE.issuePrecheckResult.visual_anchor_cn));
        }
      }
      STATE.linkPrefill = {
        ...(STATE.linkPrefill || {}),
        site_id: String(fd.get("site_id") || activeSiteId),
        media_kind_ui: String(fd.get("media_kind_ui") || "IMAGE"),
        hook_tag: String(fd.get("hook_tag") || ""),
        format_tag: String(fd.get("format_tag") || ""),
        selling_point_tag: String(fd.get("selling_point_tag") || ""),
        lang_tag: String(fd.get("lang_tag") || ""),
        landing_url: String(fd.get("landing_url") || ""),
        store_remark: String(fd.get("store_remark") || ""),
        lp_ver: String(fd.get("lp_ver") || ""),
        target_country: String(fd.get("target_country") || "US"),
        post_format: String(fd.get("post_format") || "SINGLE_IMAGE_VIDEO"),
        call_to_action: String(fd.get("call_to_action") || "SHOP_NOW"),
        page_name_used: String(fd.get("page_name_used") || "Official Lab Supply"),
        primary_text: String(fd.get("primary_text") || ""),
        headline_text: String(fd.get("headline_text") || ""),
        description_text: String(fd.get("description_text") || ""),
        l1_product_line: String(fd.get("l1_product_line") || ""),
        l1_offer_structure: String(fd.get("l1_offer_structure") || ""),
        l1_target_tier: String(fd.get("l1_target_tier") || ""),
        concept_id: String(fd.get("concept_id") || ""),
        parent_seed_cr_id: String(fd.get("parent_seed_cr_id") || ""),
      };
      _saveLinkPrefillSession(STATE.linkPrefill);
      const triggerBtn = activeAuditBtn || formEl.querySelector('button[type="submit"]');
      try {
        await withAiLoading(triggerBtn, {
          label: matchesPrecheck && wantAuto ? "极速签发专属链接中" : (wantAuto ? "AI 预审并签发链接中" : "AI 合规预审中"),
          bannerHost: formEl,
          stages: matchesPrecheck
            ? [
                "已复用预检 AI 结论，跳过重复大模型推理…",
                "正在核验本地防撞图指纹并向独立站极速签发 ?cr=Cxxxx 追踪链接…",
              ]
            : [
                "正在核验跨站加框/镜像/贴标防关联多维哈希门禁…",
                "AI 合规与打分引擎正在扫描禁词、假折扣与站内真实满减…",
                wantAuto ? "体检通过，正在向独立站签发专属 ?cr=Cxxxx 追踪链接…" : "正在输出图文合规诊断与改优建议…",
              ],
        }, async () => {
          const res = await callAiAsync("/api/creatives/pre-audit", { method: "POST", body: fd }, "图文预审与签发链接");
          STATE.linkDraftAudit = res;
          if (res.issued_result) {
            STATE.linkIssuedResult = res.issued_result;
            _setPendingIssueFile(null);
            STATE.issuePrecheckResult = null;
            if (STATE.linkPrefill) {
              delete STATE.linkPrefill.from_ad_id;
              delete STATE.linkPrefill.prescription_id;
              delete STATE.linkPrefill.parent_seed_cr_id;
              delete STATE.linkPrefill.lab_analysis_id;
              _saveLinkPrefillSession(STATE.linkPrefill);
            }
            await refreshWorkbenchData();
            toast(res.issued_result.forced_override
              ? `✅ 已生成独立站投放链接：${res.issued_result.store_cr_code}（配套文案已保存，右侧风险提醒仅供参考）`
              : `✅ 已生成独立站投放链接：${res.issued_result.store_cr_code}（配套文案已保存至下方链接卡片）`);
          } else {
            STATE.linkIssuedResult = null;
            if (res.verdict === "HARD_GATE_BLOCK") toast("发现风险提醒（不做硬拦截），可点右侧按钮继续生成链接");
          }
          if (autoInp) autoInp.value = "1";
          if (STATE.activeTab === "issue_link") renderIssueLinkPage();
        });
      } catch (err) {
        if (autoInp) autoInp.value = "1";
        toast("生成失败：" + err.message);
      }
    });

    const cf = document.getElementById("form-confirm-link");
    if (cf) {
      cf.addEventListener("submit", async e => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const p = STATE.linkPrefill || {};
        const cfBtn = cf.querySelector('button[type="submit"]');
        try {
          await withAiLoading(cfBtn, {
            label: "正在签发专属链接",
            bannerHost: cf,
            stages: ["正在向独立站登记 Cxxxx 追踪探针与探索测试配额…"],
          }, async () => {
            STATE.linkIssuedResult = await api("/api/creatives/confirm-link", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                draft_cr_id: STATE.linkDraftAudit.draft_cr_id,
                use_exploration_bypass: Boolean(fd.get("use_exploration_bypass")),
                force_issue: true,
                overrides: {
                  hook_tag: p.hook_tag || undefined,
                  format_tag: p.format_tag || undefined,
                  selling_point_tag: p.selling_point_tag || undefined,
                  lang_tag: p.lang_tag,
                  landing_url: p.landing_url || undefined,
                  lp_ver: p.lp_ver || undefined,
                  remark: p.store_remark || undefined,
                  from_ad_id: p.from_ad_id || undefined,
                  call_to_action: p.call_to_action || "SHOP_NOW",
                },
              }),
            });
            if (STATE.linkPrefill) delete STATE.linkPrefill.from_ad_id;
            await refreshWorkbenchData();
            toast(`已签发专属追踪链接：${STATE.linkIssuedResult.store_cr_code}`);
            renderIssueLinkPage();
          });
        } catch (err) { toast("领链失败：" + err.message); }
      });
    }

    const openCompanionCopyModal = creativeObj => {
      if (!creativeObj) return;
      const copies = Array.isArray(creativeObj.companion_copies) ? creativeObj.companion_copies : [];
      const savedCopy = creativeObj.saved_copy || null;
      const fnameShow = creativeObj._filename || creativeObj.upload_filename || "未记录文件名";
      const vAnchor = String(creativeObj.companion_visual_anchor || "").trim();
      const lastHint = String(creativeObj.companion_direction_hint || "").trim();
      const renderCopyBlock = (title, obj, highlight = false, idx = -1) => {
        const pt = String(obj?.primary_text || "").trim();
        const hl = String(obj?.headline_text || "").trim();
        const ds = String(obj?.description_text || "").trim();
        const badge = String(obj?.style_badge || "").trim();
        const cls = idx === 0 ? "is-shock" : (idx === 1 ? "is-urgency" : "is-sniper");
        const fullTxt = [pt ? `Primary Text:\n${pt}` : "", hl ? `Headline: ${hl}` : "", ds ? `Description: ${ds}` : ""].filter(Boolean).join("\n\n");
        return `
          <div class="${highlight ? "proposal-box" : "mem-item"} small" style="padding:10px 12px; display:flex; flex-direction:column; gap:6px;">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                ${badge ? `<span class="copy-style-pill ${cls}">${esc(badge)}</span>` : ""}
                <strong>${esc(title)}</strong>
              </div>
              <div class="chip-row">
                ${pt ? `<button type="button" class="lumi-btn lumi-btn--small" data-modal-copy="${esc(pt)}">复制正文</button>` : ""}
                ${hl ? `<button type="button" class="lumi-btn lumi-btn--small" data-modal-copy="${esc(hl)}">复制标题</button>` : ""}
                ${ds ? `<button type="button" class="lumi-btn lumi-btn--small" data-modal-copy="${esc(ds)}">复制副标题</button>` : ""}
                ${fullTxt ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-modal-copy="${esc(fullTxt)}">📋 复制整套</button>` : ""}
              </div>
            </div>
            ${pt ? `<div style="white-space:pre-wrap; line-height:1.55;">${esc(pt)}</div>` : ""}
            ${hl ? `<div><strong>标题 Headline：</strong>${esc(hl)}</div>` : ""}
            ${ds ? `<div class="muted"><strong>副标题 Description：</strong>${esc(ds)}</div>` : ""}
          </div>
        `;
      };
      openModal(`📝 ${creativeObj.store_cr_code} 配套投放文案`, `
        <div style="display:flex; flex-direction:column; gap:10px;">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div style="display:flex; gap:10px; align-items:center;">
              ${creativeObj.preview_url ? `<img class="thumb-sm" src="${esc(creativeObj.preview_url)}" alt="${esc(creativeObj.store_cr_code)}" onerror="this.style.display='none'">` : ""}
              <div class="small">
                <div><strong class="mono">${esc(creativeObj.store_cr_code)}</strong> · <span>📄 ${esc(fnameShow)}</span> · <span class="pill-tag">${esc(formatLinkCountryPill(creativeObj.target_country || "US"))}</span></div>
                <div class="muted" style="margin-top:2px;">已开启全盘跨站防重复记忆：每次重生成自动避开旧版与全站近期开头，换全新视角。</div>
                ${vAnchor ? `<div style="margin-top:3px; color:var(--primary);">🎯 <strong>看图锚点：</strong>${esc(vAnchor)}</div>` : ""}
              </div>
            </div>
            <button type="button" id="btn-modal-regen-copy" class="lumi-btn lumi-btn--tonal lumi-btn--small">🔄 重新生成 3 套文案</button>
          </div>
          <div class="recessed-box small" style="padding:8px 10px; display:flex; flex-direction:column; gap:6px;">
            <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
              <input type="text" id="modal-regen-direction" class="input small" style="flex:1; min-width:220px;" value="${esc(lastHint)}" maxlength="160" placeholder="方向微调（选填，留空自动换全新视角；如：突出黑五买赠 / 偏向诊所批发 / 全用 3 行短句）">
            </div>
            <div class="chip-row" style="gap:5px; flex-wrap:wrap;">
              <span class="muted" style="font-size:11px;">快捷微调：</span>
              <button type="button" class="lumi-btn lumi-btn--small" data-hint-chip="3套都控制为高穿透极短句，3-5行内直接打核心卖点">⚡ 极短爆点</button>
              <button type="button" class="lumi-btn lumi-btn--small" data-hint-chip="重点围绕 >=99% HPLC 批次COA与实验室质检透明建立信任">🔬 侧重COA质检</button>
              <button type="button" class="lumi-btn lumi-btn--small" data-hint-chip="重点面向小B/诊所/复购批发客，突出单支试单+10支整盒阶梯价">📦 批发阶梯价</button>
              <button type="button" class="lumi-btn lumi-btn--small" data-hint-chip="紧扣画面里的促销活动/节日折扣机制，制造透明让利紧迫感">🎯 强促销活动</button>
            </div>
          </div>
          ${savedCopy ? renderCopyBlock("⭐ 发号时已填/选用的投放文案", savedCopy, true, -1) : ""}
          ${copies.length
            ? copies.map((sg, i) => renderCopyBlock(sg.angle || `配套文案 ${i + 1}`, sg, false, i)).join("")
            : `<div class="recessed-box small muted">暂无 AI 生成的 3 套风格文案，可点击上方「🔄 重新生成 3 套文案」立即生成。</div>`}
        </div>
      `);
      const modalBody = document.getElementById("modal-body");
      modalBody?.querySelectorAll("[data-modal-copy]").forEach(b => {
        b.addEventListener("click", () => copyText(b.dataset.modalCopy, b));
      });
      const hintInput = document.getElementById("modal-regen-direction");
      modalBody?.querySelectorAll("[data-hint-chip]").forEach(ch => {
        ch.addEventListener("click", () => {
          if (hintInput) {
            hintInput.value = ch.dataset.hintChip || "";
            hintInput.focus();
          }
        });
      });
      document.getElementById("btn-modal-regen-copy")?.addEventListener("click", async e => {
        const rb = e.currentTarget;
        const dirHint = String(hintInput?.value || "").trim();
        rb.disabled = true;
        rb.textContent = "AI 定制生成中…";
        try {
          await api(`/api/creatives/${encodeURIComponent(creativeObj.site_id)}/${encodeURIComponent(creativeObj.store_cr_code)}/generate-copy`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ allow_llm: true, direction_hint: dirHint }),
          });
          await refreshWorkbenchData();
          const fresh = (STATE.wb?.creatives_vault || []).find(x => x.global_cr_id === creativeObj.global_cr_id);
          toast(`✅ 已为 ${creativeObj.store_cr_code} 重新生成 3 套差异化配套文案`);
          if (STATE.activeTab === "issue_link") renderIssueLinkPage();
          if (fresh) openCompanionCopyModal(fresh);
        } catch (err) {
          rb.disabled = false;
          rb.textContent = "🔄 重新生成 3 套文案";
          toast("生成配套文案失败：" + err.message);
        }
      });
    };

    const bindLinksListEvents = hostEl => {
      if (!hostEl) return;
      hostEl.querySelectorAll("[data-copy-txt]").forEach(btn => btn.addEventListener("click", () => copyText(btn.dataset.copyTxt, btn)));

      // View saved companion copy modal (`📝 查看配套文案`)
      hostEl.querySelectorAll("[data-view-copy-gid]").forEach(btn => {
        btn.addEventListener("click", () => {
          const gid = btn.dataset.viewCopyGid;
          const found = enrichedSiteCreatives.find(x => x.global_cr_id === gid)
            || (STATE.wb?.creatives_vault || []).find(x => x.global_cr_id === gid);
          if (found) openCompanionCopyModal(found);
        });
      });

      // On-demand companion copy generation (`✨ 生成配套文案`) when link was issued without precheck
      hostEl.querySelectorAll("[data-gen-copy-code]").forEach(btn => {
        btn.addEventListener("click", async () => {
          const sid = btn.dataset.genCopySite;
          const code = btn.dataset.genCopyCode;
          const gid = btn.dataset.genCopyGid;
          const oldTxt = btn.textContent;
          btn.disabled = true;
          btn.textContent = "生成文案中…";
          try {
            await api(`/api/creatives/${encodeURIComponent(sid)}/${encodeURIComponent(code)}/generate-copy`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ allow_llm: true }),
            });
            await refreshWorkbenchData();
            const fresh = (STATE.wb?.creatives_vault || []).find(x => x.global_cr_id === gid);
            toast(`✅ 已为 ${code} 生成并保存 3 套配套文案`);
            if (STATE.activeTab === "issue_link") renderIssueLinkPage();
            if (fresh) openCompanionCopyModal(fresh);
          } catch (err) {
            btn.disabled = false;
            btn.textContent = oldTxt;
            toast("生成配套文案失败：" + err.message);
          }
        });
      });

      // Inline `换落地页` (`PATCH /api/creatives/{site_id}/{cr_code}/landing`)
      hostEl.querySelectorAll("[data-save-lp-code]").forEach(btn => {
        btn.addEventListener("click", async () => {
          const sid = btn.dataset.saveLpSite;
          const code = btn.dataset.saveLpCode;
          const gid = btn.dataset.saveLpGid;
          const urlSel = hostEl.querySelector(`[data-upd-lp-url="${CSS.escape(gid)}"]`);
          const verInp = hostEl.querySelector(`[data-upd-lp-ver="${CSS.escape(gid)}"]`);
          const newLpUrl = urlSel ? urlSel.value.trim() : "";
          const newLpVer = verInp ? verInp.value.trim() : "";
          if (!newLpUrl) { toast("请选择目标落地页"); return; }
          let lType = "CATEGORY";
          let lVal = "bestselling";
          if (newLpUrl.includes("/product/")) {
            lType = "PRODUCT";
            lVal = newLpUrl.split("/product/")[1].split("?")[0].replace(/^\/+|\/+$/g, "");
          } else if (newLpUrl.includes("/product-category/")) {
            lType = "CATEGORY";
            lVal = newLpUrl.split("/product-category/")[1].split("?")[0].replace(/^\/+|\/+$/g, "");
          } else if (newLpUrl.replace(/\/+$/, "").split("/").length <= 3) {
            lType = "HOME";
            lVal = "";
          }
          toast(`正在修改 ${code} 的落地页…`);
          try {
            const r = await api(`/api/creatives/${encodeURIComponent(sid)}/${encodeURIComponent(code)}/landing`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                landing_type: lType,
                landing_value: lVal,
                landing_url: newLpUrl,
                lp_ver: newLpVer,
              }),
            });
            await refreshWorkbenchData();
            toast(`${code} 落地页已更新，请复制新链接到 Meta 替换旧链接！`);
            if (r.tracking_url) copyText(r.tracking_url);
            renderIssueLinkPage();
          } catch (err) { toast("更换落地页失败：" + err.message); }
        });
      });

      // Acknowledge Meta URL replacement
      hostEl.querySelectorAll("[data-ack-sync]").forEach(btn => {
        btn.addEventListener("click", async () => {
          try {
            await api(`/api/creatives/${encodeURIComponent(btn.dataset.ackSync)}/ack-url-sync`, { method: "POST" });
            await refreshWorkbenchData();
            renderIssueLinkPage();
          } catch (err) { toast(err.message); }
        });
      });

      // Lossless archive / unarchive (`POST /api/creatives/{site_id}/{cr_code}/archive`)
      hostEl.querySelectorAll("[data-archive-link-code]").forEach(btn => {
        btn.addEventListener("click", async () => {
          const sid = btn.dataset.archiveLinkSite;
          const code = btn.dataset.archiveLinkCode;
          const nextArchived = btn.dataset.archiveNext !== "0";
          btn.disabled = true;
          try {
            const res = await api(`/api/creatives/${encodeURIComponent(sid)}/${encodeURIComponent(code)}/archive`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ archived: nextArchived }),
            });
            await refreshWorkbenchData();
            toast(res.note_cn || (nextArchived ? `已归档 ${code}` : `已恢复显示 ${code}`));
            renderIssueLinkPage();
          } catch (err) {
            btn.disabled = false;
            toast((nextArchived ? "归档失败：" : "恢复失败：") + err.message);
          }
        });
      });

      // Bridge §5 delete creative link (`POST /api/creatives/{site_id}/{cr_code}/delete` -> WP `creatives/delete`)
      hostEl.querySelectorAll("[data-delete-link-code]").forEach(btn => {
        btn.addEventListener("click", async () => {
          const sid = btn.dataset.deleteLinkSite;
          const code = btn.dataset.deleteLinkCode;
          const ok = window.confirm(
            `确定删除素材链接 ${code} 吗？\n\n`
            + `• 系统会优先调用独立站删除接口（未使用则永久作废，已有投放数据则由独立站转为归档）；\n`
            + `• 若独立站尚未上线或删除接口暂不可用，将自动降级为清除该链接在本系统的全部关联与图片指纹（从列表及归档彻底移除，后续同步不会复活）。\n`
            + `• 注意：不会自动关停 Meta 上的广告，如需停投请先在 Meta 后台关闭。`
          );
          if (!ok) return;
          btn.disabled = true;
          try {
            const res = await api(`/api/creatives/${encodeURIComponent(sid)}/${encodeURIComponent(code)}/delete`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ if_in_use: "archive" }),
            });
            await refreshWorkbenchData();
            toast(res.note_cn || `已处理 ${code}`);
            renderIssueLinkPage();
          } catch (err) {
            btn.disabled = false;
            toast("删除失败：" + err.message);
          }
        });
      });
    };

    document.getElementById("btn-toggle-archived-links")?.addEventListener("click", () => {
      STATE.issueLinksShowArchived = !STATE.issueLinksShowArchived;
      renderIssueLinkPage();
    });

    const rerenderLinksOnly = () => {
      const listHost = document.getElementById("my-creative-links-list");
      const cntEl = document.getElementById("my-creative-links-count");
      const resetBtn = document.getElementById("btn-links-reset-filters");
      if (resetBtn) resetBtn.style.display = hasActiveLinkFilters() ? "" : "none";
      const filtered = getFilteredSortedCreatives();
      if (cntEl) {
        cntEl.textContent = STATE.issueLinksShowArchived
          ? `已归档素材链接（${filtered.length}${filtered.length !== currentViewPool.length ? ` / 共 ${currentViewPool.length}` : ""}）`
          : `我的素材链接（${filtered.length}${filtered.length !== currentViewPool.length ? ` / 共 ${currentViewPool.length}` : ""}）`;
      }
      if (listHost) {
        listHost.innerHTML = filtered.length
          ? filtered.map(renderLinkCardItemHtml).join("")
          : `<div class="recessed-box small muted">${currentViewPool.length ? "当前筛选条件下没有匹配的素材链接，可点击「清空筛选」查看全部。" : (STATE.issueLinksShowArchived ? "暂无已归档链接。" : "当前店铺暂无已生成链接的素材记录（可在上方上传首张素材生成链接）。")}</div>`;
        bindLinksListEvents(listHost);
      }
    };

    document.getElementById("inp-links-search")?.addEventListener("input", e => {
      STATE.issueLinksQuery = e.target.value;
      rerenderLinksOnly();
    });
    document.getElementById("sel-links-country")?.addEventListener("change", e => {
      STATE.issueLinksCountry = e.target.value;
      rerenderLinksOnly();
    });
    document.getElementById("sel-links-sort")?.addEventListener("change", e => {
      STATE.issueLinksSort = e.target.value;
      rerenderLinksOnly();
    });
    document.getElementById("sel-links-time-preset")?.addEventListener("change", e => {
      const preset = e.target.value || "ALL";
      STATE.issueLinksTimePreset = preset;
      if (preset !== "CUSTOM") {
        const rng = resolvePresetDates(preset);
        STATE.issueLinksDateFrom = rng.from;
        STATE.issueLinksDateTo = rng.to;
        const fromEl = document.getElementById("inp-links-date-from");
        const toEl = document.getElementById("inp-links-date-to");
        if (fromEl) fromEl.value = rng.from;
        if (toEl) toEl.value = rng.to;
      }
      rerenderLinksOnly();
    });
    const syncCustomDateFilter = () => {
      const fromEl = document.getElementById("inp-links-date-from");
      const toEl = document.getElementById("inp-links-date-to");
      const presetEl = document.getElementById("sel-links-time-preset");
      STATE.issueLinksDateFrom = fromEl ? fromEl.value.trim() : "";
      STATE.issueLinksDateTo = toEl ? toEl.value.trim() : "";
      STATE.issueLinksTimePreset = (STATE.issueLinksDateFrom || STATE.issueLinksDateTo) ? "CUSTOM" : "ALL";
      if (presetEl) presetEl.value = STATE.issueLinksTimePreset;
      rerenderLinksOnly();
    };
    document.getElementById("inp-links-date-from")?.addEventListener("change", syncCustomDateFilter);
    document.getElementById("inp-links-date-to")?.addEventListener("change", syncCustomDateFilter);
    document.getElementById("btn-links-reset-filters")?.addEventListener("click", () => {
      STATE.issueLinksQuery = "";
      STATE.issueLinksCountry = "";
      STATE.issueLinksTimePreset = "ALL";
      STATE.issueLinksDateFrom = "";
      STATE.issueLinksDateTo = "";
      const sEl = document.getElementById("inp-links-search");
      const cEl = document.getElementById("sel-links-country");
      const pEl = document.getElementById("sel-links-time-preset");
      const fEl = document.getElementById("inp-links-date-from");
      const tEl = document.getElementById("inp-links-date-to");
      if (sEl) sEl.value = "";
      if (cEl) cEl.value = "";
      if (pEl) pEl.value = "ALL";
      if (fEl) fEl.value = "";
      if (tEl) tEl.value = "";
      rerenderLinksOnly();
    });

    // Bind copy buttons outside links list (AI panel, etc.) and bind all link list actions
    document.getElementById("issue-ai-analysis-panel")?.querySelectorAll("[data-copy-txt]").forEach(btn => {
      btn.addEventListener("click", () => copyText(btn.dataset.copyTxt, btn));
    });
    bindLinksListEvents(document.getElementById("my-creative-links-list"));

    // Relink unregistered ad to existing creative (`归到这个素材`)
    main.querySelectorAll("[data-reclaim-ad]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.reclaimSite;
        const adId = btn.dataset.reclaimAd || "";
        const adName = btn.dataset.reclaimName || "";
        const crCode = btn.closest("td")?.querySelector("select")?.value;
        if (!crCode) { toast("请先选择要归位到的已有素材编码"); return; }
        try {
          await api(`/api/store/${encodeURIComponent(sid)}/reclaim-ads`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ad_id: adId, ad_name: adName, cr_code: crCode }),
          });
          await refreshWorkbenchData();
          toast(`归位成功：已归入 ${crCode}`);
          renderIssueLinkPage();
        } catch (err) { toast("归位失败：" + err.message); }
      });
    });

    // Backfill upload creative for unregistered ad (`补传素材` -> scrolls to upload form with `from_ad_id`)
    main.querySelectorAll("[data-backfill-upload-ad]").forEach(btn => {
      btn.addEventListener("click", () => {
        const adId = btn.dataset.backfillUploadAd;
        const sid = btn.dataset.backfillSite || activeSiteId;
        STATE.linkPrefill = { ...(STATE.linkPrefill || {}), site_id: sid, from_ad_id: adId };
        renderIssueLinkPage();
        window.scrollTo({ top: 0, behavior: "smooth" });
        toast(`已绑定广告 ${adId}，请在上方选择图片并点「上传并生成链接」完成补传归位`);
      });
    });

    // Permanently ignore suspected bot / probe noise (`忽略噪音`)
    main.querySelectorAll("[data-ignore-unreg-ad]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.ignoreUnregSite || activeSiteId;
        const adId = btn.dataset.ignoreUnregAd || "";
        const adName = btn.dataset.ignoreUnregName || "";
        if (!sid || !adId) return;
        try {
          await api(`/api/store/${encodeURIComponent(sid)}/ignore-unreg-ad`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ad_id: adId, ad_name: adName, reason_cn: "用户标记为爬虫/探测噪音忽略" }),
          });
          await refreshWorkbenchData();
          toast(`已永久忽略噪音编号 ${adId}（后续同步不再弹出，可在底部「已忽略」随时恢复）`);
          renderIssueLinkPage();
        } catch (err) { toast("忽略失败：" + err.message); }
      });
    });

    // Restore an ignored unregistered ad (`恢复`)
    main.querySelectorAll("[data-restore-unreg-ad]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.restoreUnregSite || activeSiteId;
        const adId = btn.dataset.restoreUnregAd || "";
        if (!sid || !adId) return;
        try {
          await api(`/api/store/${encodeURIComponent(sid)}/restore-unreg-ad`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ad_id: adId }),
          });
          await refreshWorkbenchData();
          toast(`已恢复记录 ${adId}`);
          renderIssueLinkPage();
        } catch (err) { toast("恢复失败：" + err.message); }
      });
    });
  }

  // =========================================================================
  // UNIFIED CREATIVE PERFORMANCE MASTER TABLE (Admin & Buyer Shared Core)
  // =========================================================================
  function _normalizeHrFilterKey(rawKey) {
    if (rawKey === "tab1" || rawKey === "testing") return "testing";
    if (rawKey === "tab2" || rawKey === "tab3" || rawKey === "winners") return "winners";
    if (rawKey === "tab4" || rawKey === "eliminated") return "eliminated";
    if (rawKey === "team_winners_ref") return "team_winners_ref";
    return "all_running";
  }

  function _dedupHrById(items) {
    const seen = new Set();
    const out = [];
    for (const it of items || []) {
      if (!it || !it.global_cr_id || seen.has(it.global_cr_id)) continue;
      seen.add(it.global_cr_id);
      out.push(it);
    }
    return out;
  }

  function _foldWinnersByFamily(items, isAdmin) {
    if (!isAdmin) return items;
    const byFamily = new Map();
    const singles = [];
    for (const it of items || []) {
      const fam = String(it.l1?.concept_id || "").trim();
      if (!fam || fam === "-") {
        singles.push(it);
        continue;
      }
      if (!byFamily.has(fam)) byFamily.set(fam, []);
      byFamily.get(fam).push(it);
    }
    const folded = [...singles];
    for (const group of byFamily.values()) {
      group.sort((a, b) => (b.paid_orders_cnt || 0) - (a.paid_orders_cnt || 0) || (b.score_global || 0) - (a.score_global || 0));
      const best = { ...group[0] };
      const siteSet = new Set(group.map(g => g.site_id).filter(Boolean));
      const totOrders = group.reduce((acc, g) => acc + Number(g.paid_orders_cnt || 0), 0);
      if (siteSet.size > 1) {
        best._familySitesCnt = siteSet.size;
        best._familyOrdersCnt = totOrders;
      }
      folded.push(best);
    }
    folded.sort((a, b) => (b.paid_orders_cnt || 0) - (a.paid_orders_cnt || 0) || (b.score_global || 0) - (a.score_global || 0));
    return folded;
  }

  function _filterHrList(items) {
    let list = [...(items || [])];
    if (STATE.hrSiteFilter) list = list.filter(x => x.site_id === STATE.hrSiteFilter);
    if (STATE.hrCountryFilter) list = list.filter(x => x.country_code === STATE.hrCountryFilter);
    if (STATE.hrSearch) {
      const q = STATE.hrSearch.toLowerCase();
      list = list.filter(x =>
        (x.global_cr_id || "").toLowerCase().includes(q) ||
        (x.store_cr_code || "").toLowerCase().includes(q) ||
        (x.site_display_name || "").toLowerCase().includes(q) ||
        (x.creator_name || "").toLowerCase().includes(q) ||
        (x.buyer_code || "").toLowerCase().includes(q) ||
        (x.hook_tag || "").toLowerCase().includes(q) ||
        (x.selling_point_tag || "").toLowerCase().includes(q) ||
        (x.landing_value || "").toLowerCase().includes(q)
      );
    }
    return list;
  }

  function _plainChineseGuide(txt) {
    return String(txt || "")
      .replace(/CPQI/g, "单次意向成本")
      .replace(/standard_abo/g, "测试组")
      .replace(/POAS/g, "投产比")
      .replace(/（Legacy Proven Seed）/g, "")
      .replace(/探针/g, "专属链接")
      .replace(/副仓/g, "波多黎各")
      .replace(/满窗证伪/g, "测完不出单");
  }

  function _renderCreativeIdentityCell(it) {
    const metaParts = [];
    if (it.hook_tag) metaParts.push(`钩子：${it.hook_tag}`);
    if (it.selling_point_tag) metaParts.push(`卖点：${it.selling_point_tag}`);
    if (it.landing_value) metaParts.push(`落地页：${it.landing_value}`);
    const metaLine = metaParts.length
      ? metaParts.join(" · ")
      : (it.headline_text || (it.primary_text || "").slice(0, 38) || "直投标准链接");

    return `
      <div style="display:flex; gap:12px; align-items:center;">
        <img class="thumb-sm" src="${esc(it.thumbnail_url)}" data-fb="${esc(it.thumb_url || "")}" alt="${esc(it.global_cr_id)}" data-preview-cr="${esc(it.global_cr_id)}" onerror="if(this.dataset.fb&&this.src!==this.dataset.fb){this.src=this.dataset.fb;}else{this.style.opacity='0.25';}" style="width:54px; height:54px; object-fit:cover; border-radius:8px; cursor:zoom-in; flex-shrink:0;">
        <div style="min-width:0;">
          <div style="display:flex; flex-wrap:wrap; align-items:center; gap:6px;">
            <strong>${esc(it.global_cr_id)}</strong>
            ${it._familySitesCnt > 1 ? `<span class="pill-ok">已在 ${it._familySitesCnt} 站跑通 · 共 ${it._familyOrdersCnt} 单</span>` : ""}
            ${it.is_operable === false && it.cohort_mode === "legacy_winner" ? '<span class="pill-muted">历史赢家</span>' : ""}
            ${it.is_legacy_plus8_tz ? '<span class="pill-warn">+8时区老户</span>' : ""}
          </div>
          <div class="small muted" style="margin-top:2px;">${esc(it.site_display_name)} · ${esc(it.creator_name || "—")} · ${esc(it.country_code)}</div>
          <div class="small muted" style="margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:290px;">${esc(metaLine)}</div>
          ${it.cross_site_dup_warning ? `<div style="margin-top:4px;"><span class="pill-warn">⚠️ ${esc(it.cross_site_dup_warning)}</span></div>` : ""}
        </div>
      </div>
    `;
  }

  function _hrHasRealSignal(it) {
    return (
      Number(it.paid_orders_cnt || 0) > 0 ||
      Number(it.paid_revenue_usd || 0) > 0 ||
      Number(it.qualified_intent_cnt || 0) > 0 ||
      Number(it.store_cashier || 0) > 0 ||
      Number(it.store_checkout || 0) > 0 ||
      Number(it.store_add_to_cart || 0) > 0 ||
      Number(it.store_valid_visitors || 0) > 0 ||
      Number(it.spend_usd || 0) > 0
    );
  }

  function _hrRacePowerVal(it, sortMode) {
    const paid = Number(it.paid_orders_cnt || 0);
    const rev = Number(it.paid_revenue_usd || 0);
    const cash = Number(it.store_cashier || 0);
    const intent = Number(it.qualified_intent_cnt || 0);
    const atc = Number(it.store_add_to_cart || 0);
    const vis = Number(it.store_valid_visitors || 0);
    const sp = Number(it.spend_usd || 0);
    if (sortMode === "revenue") return rev;
    if (sortMode === "orders") return paid;
    if (sortMode === "intent") return intent;
    if (sortMode === "spend") return sp;
    if (sortMode === "cpqi_asc") return it.cpqi_usd != null && Number(it.cpqi_usd) > 0 ? Number(it.cpqi_usd) : 0;
    // Default visual race bar weight (Orders/Revenue dominate, then Checkout/Cashier intent, then ATC/Visitors)
    return paid * 1000 + rev + cash * 45 + intent * 25 + atc * 5 + vis;
  }

  function _sortHrList(list, sortMode) {
    const mode = sortMode || "race";
    const arr = [...(list || [])];
    arr.sort((a, b) => {
      const sigA = _hrHasRealSignal(a) ? 0 : 1;
      const sigB = _hrHasRealSignal(b) ? 0 : 1;
      if (sigA !== sigB) return sigA - sigB;
      if (mode === "revenue") {
        return (Number(b.paid_revenue_usd || 0) - Number(a.paid_revenue_usd || 0))
          || (Number(b.paid_orders_cnt || 0) - Number(a.paid_orders_cnt || 0))
          || (Number(b.qualified_intent_cnt || 0) - Number(a.qualified_intent_cnt || 0));
      }
      if (mode === "orders") {
        return (Number(b.paid_orders_cnt || 0) - Number(a.paid_orders_cnt || 0))
          || (Number(b.paid_revenue_usd || 0) - Number(a.paid_revenue_usd || 0))
          || (Number(b.qualified_intent_cnt || 0) - Number(a.qualified_intent_cnt || 0));
      }
      if (mode === "intent") {
        return (Number(b.qualified_intent_cnt || 0) - Number(a.qualified_intent_cnt || 0))
          || (Number(b.store_cashier || 0) - Number(a.store_cashier || 0))
          || (Number(b.store_add_to_cart || 0) - Number(a.store_add_to_cart || 0))
          || (Number(b.paid_orders_cnt || 0) - Number(a.paid_orders_cnt || 0));
      }
      if (mode === "spend") {
        return (Number(b.spend_usd || 0) - Number(a.spend_usd || 0))
          || (Number(b.paid_orders_cnt || 0) - Number(a.paid_orders_cnt || 0));
      }
      if (mode === "cpqi_asc") {
        const ca = (a.cpqi_usd != null && Number(a.cpqi_usd) > 0) ? Number(a.cpqi_usd) : 999999;
        const cb = (b.cpqi_usd != null && Number(b.cpqi_usd) > 0) ? Number(b.cpqi_usd) : 999999;
        return (ca - cb) || (Number(b.qualified_intent_cnt || 0) - Number(a.qualified_intent_cnt || 0));
      }
      // Default `race`: Paid Orders -> Paid Revenue -> Cashier -> Checkout/WA Intent -> ATC -> Valid Visitors -> Spend
      return (Number(b.paid_orders_cnt || 0) - Number(a.paid_orders_cnt || 0))
        || (Number(b.paid_revenue_usd || 0) - Number(a.paid_revenue_usd || 0))
        || (Number(b.store_cashier || 0) - Number(a.store_cashier || 0))
        || (Number(b.qualified_intent_cnt || 0) - Number(a.qualified_intent_cnt || 0))
        || (Number(b.store_add_to_cart || 0) - Number(a.store_add_to_cart || 0))
        || (Number(b.store_valid_visitors || 0) - Number(a.store_valid_visitors || 0))
        || (Number(b.spend_usd || 0) - Number(a.spend_usd || 0));
    });
    return arr;
  }

  function _renderUnifiedCreativeRow(it, isAdmin, isEliminatedView, rankCtx = {}) {
    const isStoppedArchive = it.verdict_code === "ALREADY_STOPPED";
    const isBlacklisted = !isStoppedArchive && (isEliminatedView || it.lifecycle_state === "BLACKLISTED" || it.cohort_mode === "legacy_falsified");
    const rankNum = rankCtx.rankNum || null;
    const maxSpend = Math.max(1, Number(rankCtx.maxSpend || 1));
    const maxRacePower = Math.max(1, Number(rankCtx.maxRacePower || 1));
    const sortMode = rankCtx.sortMode || "race";

    let rankCellHtml = `<span class="hr-rank-empty">—</span>`;
    if (!isBlacklisted && rankNum != null) {
      if (rankNum === 1) rankCellHtml = `<span class="hr-rank-badge is-1 mono" title="当前赛马第 1 名">🥇 1</span>`;
      else if (rankNum === 2) rankCellHtml = `<span class="hr-rank-badge is-2 mono" title="当前赛马第 2 名">🥈 2</span>`;
      else if (rankNum === 3) rankCellHtml = `<span class="hr-rank-badge is-3 mono" title="当前赛马第 3 名">🥉 3</span>`;
      else rankCellHtml = `<span class="hr-rank-badge mono">#${rankNum}</span>`;
    }

    // Column 2: Spend & Frontend
    let colSpendHtml = "";
    if (Number(it.spend_usd || 0) > 0) {
      const visitPart = it.clean_visit_rate_pct != null ? ` · 进站率 ${it.clean_visit_rate_pct}%` : "";
      const extraParts = [];
      if (Number(it.frequency || 0) > 0) extraParts.push(`频次 ${Number(it.frequency).toFixed(2)}`);
      if (it.hook_rate_pct != null) extraParts.push(`前3秒 ${it.hook_rate_pct}%`);
      const spBarPct = Math.max(5, Math.min(100, Math.round((Number(it.spend_usd || 0) / maxSpend) * 100)));
      colSpendHtml = `
        <div class="mono"><strong>$${Number(it.spend_usd).toFixed(2)}</strong></div>
        <div class="cell-share-bar" style="margin:3px 0;"><span style="width:${spBarPct}%;"></span></div>
        <div class="small muted mono" style="margin-top:2px;">点击率 ${it.ctr_pct ?? 0}%${esc(visitPart)}</div>
        ${extraParts.length ? `<div class="small muted mono" style="margin-top:2px;">${esc(extraParts.join(" · "))}</div>` : ""}
      `;
    } else if (it.verdict_code === "PENDING_LAUNCH" && it.has_csv_snapshot) {
      colSpendHtml = `
        <div class="mono"><strong>$0.00</strong></div>
        <div class="small muted" style="margin-top:2px;">CSV 已导入 · 0 曝光冷启动</div>
      `;
    } else if (it.verdict_code === "PENDING_LAUNCH") {
      colSpendHtml = `
        <div><span class="pill-tag">已领链·待起量</span></div>
        <div class="small muted" style="margin-top:3px;">开跑起量或导 CSV 后自动填充</div>
      `;
    } else if (it.verdict_code === "INTRADAY_PENDING_CSV") {
      colSpendHtml = `
        <div><span class="pill-tag">今日盘中</span></div>
        <div class="small muted" style="margin-top:3px;">今日未日结 · 待明日 16:00 导表</div>
      `;
    } else {
      colSpendHtml = `
        <div><span class="pill-warn">待传 CSV</span></div>
        <div class="small muted" style="margin-top:3px;">暂未导入该户花费表</div>
      `;
    }

    // Column 3: Storefront Funnel & Paid Orders (Single Unified Truth — zero conflicting numbers)
    const paidCnt = Number(it.paid_orders_cnt || 0);
    const paidRev = Number(it.paid_revenue_usd || 0);
    let unitCostHtml = "";
    if (paidCnt > 0 && it.realized_cpa_usd != null) {
      unitCostHtml = ` · 单均 <strong>$${it.realized_cpa_usd}</strong> <span class="muted">(预警线 $${it.breakeven_cpa_usd})</span>`;
    } else if (paidCnt > 0 && Number(it.spend_usd || 0) <= 0) {
      unitCostHtml = it.verdict_code === "INTRADAY_PENDING_CSV"
        ? ` · <span class="muted">盘中待日结核算</span>`
        : ` · <span class="muted">单均待传CSV</span>`;
    } else if (it.cpqi_usd != null) {
      unitCostHtml = ` · 单次意向 $${it.cpqi_usd}`;
    }

    const rawBridgeVis = Number(it.store_visitors ?? 0);
    const valBridgeVis = Number(it.store_valid_visitors ?? 0);
    const visLabel = rawBridgeVis > valBridgeVis ? `${valBridgeVis}（总${rawBridgeVis}）` : `${valBridgeVis}`;
    const funnelLine = it.has_store_bridge_truth
      ? `进站 ${visLabel} → 加购 ${it.store_add_to_cart ?? 0} → 结账 ${it.store_checkout ?? 0} → 收银台 ${it.store_cashier ?? 0}`
      : `发起结账 ${it.dedup_ic_cnt ?? 0}${Number(it.qualified_wa_cnt || 0) > 0 ? ` · 批发询盘 ${it.qualified_wa_cnt}` : ""}`;

    const curPower = _hrRacePowerVal(it, sortMode);
    const outBarPct = (!isBlacklisted && _hrHasRealSignal(it) && curPower > 0)
      ? Math.max(6, Math.min(100, Math.round((curPower / maxRacePower) * 100)))
      : 0;
    const outBarCls = paidCnt > 0 ? "is-ok" : "";

    const colFunnelHtml = `
      <div class="mono">实付 <strong>${paidCnt}</strong> 单${paidRev > 0 ? ` ($${fmtUsd(paidRev)})` : ""}${unitCostHtml}</div>
      ${outBarPct > 0 ? `<div class="cell-share-bar ${outBarCls}" style="margin:3px 0;"><span style="width:${outBarPct}%;"></span></div>` : ""}
      <div class="small muted mono" style="margin-top:2px;">${esc(funnelLine)}</div>
      ${it.persona_badge_cn && !String(it.persona_badge_cn).includes("分") ? `<div class="small muted" style="margin-top:2px;">${esc(it.persona_badge_cn)}</div>` : ""}
    `;

    // Column 4: Verdict & Plain-Chinese Explanation
    let badgeHtml = "";
    if (isBlacklisted) {
      badgeHtml = `<span class="pill-err">已淘汰 · ${esc(it.falsified_reason || "满窗零转化")}</span>`;
    } else if (it.cohort_mode === "legacy_winner" && it.verdict_code !== "COST_OVER_CAP_TRIM") {
      badgeHtml = `<span class="pill-ok">历史验证赢家</span>`;
    } else {
      const pillCls = it.verdict_style === "ok" ? "pill-ok" : (it.verdict_style === "err" ? "pill-err" : (it.verdict_style === "warn" ? "pill-warn" : "pill-tag"));
      badgeHtml = `<span class="${pillCls}">${esc(_plainChineseGuide(it.verdict_badge_cn))}</span>`;
    }
    const colVerdictHtml = `
      <div class="chip-row" style="gap:4px;">
        ${badgeHtml}
        ${it.whale_roas_green_shield && !isBlacklisted ? `<span class="pill-ok" title="高客单多盒大单账面 ROAS 跑赢保护线，禁止误砍">🟢 大单绿灯盾</span>` : ""}
        ${it.traffic_regime_badge_cn && !isBlacklisted ? `<span class="${it.traffic_regime === "SOFT_THROTTLE_RISK" ? "pill-warn" : "pill-ok"}">${esc(it.traffic_regime_badge_cn)}</span>` : ""}
        ${it.fault_stage_cn && !isBlacklisted ? `<span class="pill-tag" title="${esc(it.fault_stage_detail_cn || "")}">${esc(it.fault_stage_cn)}</span>` : ""}
      </div>
      ${it.verdict_sub_tag && !isBlacklisted ? `<div class="small" style="margin-top:3px; font-weight:600;">${esc(_plainChineseGuide(it.verdict_sub_tag))}</div>` : ""}
      <div class="small muted" style="margin-top:3px; max-width:290px; line-height:1.45;">${esc(_plainChineseGuide(isBlacklisted ? "已锁定图像指纹，上传相似图将自动拦截防重复空烧" : it.action_guide_cn))}</div>
      ${it.cashier_diagnosis && !isBlacklisted ? `<div class="small" style="margin-top:3px;"><span class="pill-warn">💳 ${esc(it.cashier_diagnosis.label_cn)}</span></div>` : ""}
    `;

    // Column 5: Actions
    let primaryActHtml = "";
    if (isStoppedArchive) {
      primaryActHtml = `
        <span class="pill-muted" title="${esc(it.stopped_reason_cn || "Meta 后台已关停，仅作留底复盘")}">⏹️ 已关停</span>
        <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-hr-blacklist="${esc(it.global_cr_id)}" data-hr-reason="已关停确认淘汰">锁指纹防重传</button>
      `;
    } else if (isBlacklisted) {
      primaryActHtml = `<span class="pill-muted" title="已锁定图像指纹，拦截重复上传">已锁指纹</span>`;
    } else if (it.verdict_code === "PENDING_LAUNCH") {
      primaryActHtml = `
        ${!it.has_csv_snapshot ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-hr-goto-csv="${esc(it.site_id)}">去传 CSV →</button>` : `<span class="pill-tag">等起量</span>`}
        <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-hr-archive="${esc(it.global_cr_id)}" title="若该链接已废弃不再投放，可从赛马榜移除归档">归档停投</button>
      `;
    } else if (it.verdict_code === "INTRADAY_PENDING_CSV") {
      primaryActHtml = `<span class="pill-muted" title="今日尚未到美西 00:00（北京 16:00）日结导表点">等日结导表</span>`;
    } else if (it.verdict_code === "AWAITING_CSV_SPEND") {
      primaryActHtml = `
        <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-hr-goto-csv="${esc(it.site_id)}">去传 CSV →</button>
        <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-hr-archive="${esc(it.global_cr_id)}" title="若该户已停用无法导 CSV，可归档释放测试槽位">归档停投</button>
      `;
    } else if (it.can_promote) {
      primaryActHtml = `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-hr-promote="${esc(it.global_cr_id)}">👍 表现好·加预算</button>`;
    } else if (it.can_blacklist) {
      primaryActHtml = `<button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" data-hr-blacklist="${esc(it.global_cr_id)}" data-hr-reason="${esc(it.falsified_reason || "测完不出单")}">🛑 不出单·关停</button>`;
    } else if (it.verdict_code === "LINK_ANOMALY_HOLD") {
      primaryActHtml = `<span class="pill-warn">先查网页速度</span>`;
    } else if (it.verdict_code === "GATEWAY_HOLD_PROTECT") {
      primaryActHtml = `<span class="pill-warn">先查收银台</span>`;
    } else if (it.verdict_code === "COST_OVER_CAP_TRIM") {
      primaryActHtml = `<span class="pill-warn">控本·先别加预算</span>`;
    } else if (it.verdict_code === "SETTLING_72H") {
      primaryActHtml = `<span class="pill-tag">继续观察</span>`;
    } else if (it.verdict_code === "MAIN_SERVING" || it.cohort_mode === "legacy_winner") {
      primaryActHtml = it.is_fatigued ? `<span class="pill-warn">建议换新图</span>` : `<span class="pill-ok">主力稳跑中</span>`;
    } else if (it.verdict_code === "PROTECTED_48H") {
      primaryActHtml = `<span class="pill-muted">满2天再动</span>`;
    } else {
      primaryActHtml = `<span class="pill-muted">观察中</span>`;
    }

    const showAiRemixBtn = !isBlacklisted && (
      it.can_remix || it.can_promote || paidCnt >= 1 || Number(it.qualified_intent_cnt || 0) >= 1 || it.cohort_mode === "legacy_winner" || Number(it.spend_usd || 0) >= 15
    );
    const aiRemixBtnHtml = showAiRemixBtn
      ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-hr-ai-remix="${esc(it.global_cr_id)}" data-hr-is-admin="${isAdmin ? "1" : "0"}">✨ 照这张再做新图</button>`
      : "";

    const dlOrigUrl = it.download_url || (it.global_cr_id ? `/api/media/creative/${encodeURIComponent(it.global_cr_id)}?download=1` : "");
    const dlOrigBtnHtml = dlOrigUrl
      ? `<a class="lumi-btn lumi-btn--small" href="${esc(dlOrigUrl)}" download data-hr-download-orig="${esc(it.global_cr_id)}" title="下载高清原图（改图防关联参考）">⬇ 原图</a>`
      : "";

    return `
      <tr>
        <td style="padding-left:10px; padding-right:4px;">${isBlacklisted ? "" : `<input type="checkbox" class="chk-review-cr" value="${esc(it.global_cr_id)}">`}</td>
        <td style="text-align:center; white-space:nowrap; padding-left:6px; padding-right:6px;">${rankCellHtml}</td>
        <td>${_renderCreativeIdentityCell(it)}</td>
        <td>${colSpendHtml}</td>
        <td>${colFunnelHtml}</td>
        <td>${colVerdictHtml}</td>
        <td>
          <div class="chip-row">
            ${primaryActHtml}
            ${aiRemixBtnHtml}
            ${dlOrigBtnHtml}
          </div>
        </td>
      </tr>
    `;
  }

  function renderHorseRaceWarRoomHtml(isAdmin = false) {
    const hr = (STATE.hrBoardData && STATE.hrBoardData.war_room) ? STATE.hrBoardData.war_room : (STATE.wb.horse_race || {});
    const sc = hr.summary_cards || {};
    const aboS = sc.abo_slots || {};
    const seedS = sc.seed_radar || {};
    const promS = sc.ready_to_promote || {};
    const gw = hr.gateway_outage_shield || {};
    const sites = STATE.wb.sites || [];
    const ptToday = STATE.wb?.clock?.pt_date || "";
    const curStart = STATE.hrStartDate || STATE.hrBoardData?.start_date_pt || ptToday;
    const curEnd = STATE.hrEndDate || STATE.hrBoardData?.end_date_pt || curStart;

    STATE.hrActiveTab = _normalizeHrFilterKey(STATE.hrActiveTab);
    if (isAdmin && STATE.hrActiveTab === "team_winners_ref") STATE.hrActiveTab = "all_running";
    const sortMode = STATE.hrSortBy || "race";

    const tab1All = hr.tab1_personal_horse_race || [];
    const tab3All = hr.tab3_main_and_legacy_winners || [];
    const tab4Obj = hr.tab4_falsified_and_archive || {};
    const tab4Falsified = tab4Obj.falsified_blacklist || [];
    const tab4UnvCr = tab4Obj.legacy_unverified_creatives || [];
    const tab4UnvSnap = tab4Obj.legacy_unverified_snapshots || [];
    const teamRefBase = _dedupHrById(hr.tab_team_winners_ref || []);

    const allRunningBase = _dedupHrById([
      ...tab1All,
      ...tab3All.filter(x => x.is_operable !== false),
    ]);
    const testingBase = _dedupHrById(tab1All);
    const winnersBase = _foldWinnersByFamily(
      _dedupHrById([...tab3All, ...tab1All.filter(x => x.can_promote)]),
      isAdmin
    );
    const eliminatedBase = _dedupHrById(tab4Falsified);

    const isTeamRefView = (!isAdmin && STATE.hrActiveTab === "team_winners_ref");
    let activeSource = allRunningBase;
    let emptyHint = "当前暂无在跑素材。去【生成投放链接】上传图片生成追踪链接并开跑后，将自动显示在这里。";
    if (STATE.hrActiveTab === "testing") {
      activeSource = testingBase;
      emptyHint = "当前暂无测试中素材。";
    } else if (STATE.hrActiveTab === "winners") {
      activeSource = winnersBase;
      emptyHint = "当前暂无主力赢家素材。";
    } else if (STATE.hrActiveTab === "eliminated") {
      activeSource = eliminatedBase;
      emptyHint = "当前暂无已淘汰或已停投素材。";
    } else if (isTeamRefView) {
      activeSource = teamRefBase;
      emptyHint = "当前暂无同事已出单或高意向验证好图可参考。";
    } else if (allRunningBase.length === 0 && winnersBase.length > 0) {
      emptyHint = `当前无新开跑测试图（历史赢家共 ${winnersBase.length} 张，可切到上方「主力赢家」查看）。`;
    }

    const isEliminatedView = STATE.hrActiveTab === "eliminated";
    const teamRefFiltered = isTeamRefView
      ? teamRefBase.filter(it => {
          if (STATE.hrCountryFilter && String(it.country_code || "").toUpperCase() !== STATE.hrCountryFilter) return false;
          const kw = String(STATE.hrSearch || "").trim().toLowerCase();
          if (kw) {
            const hay = `${it.ref_code || ""} ${it.country_code || ""} ${it.hook_tag || ""} ${it.selling_point_tag || ""} ${it.headline_text || ""} ${it.primary_text || ""} ${it.landing_value || ""}`.toLowerCase();
            if (!hay.includes(kw)) return false;
          }
          return true;
        })
      : [];
    const filteredList = isTeamRefView
      ? []
      : (isEliminatedView ? _filterHrList(activeSource) : _sortHrList(_filterHrList(activeSource), sortMode));
    const maxSpendInList = Math.max(1, ...filteredList.map(x => Number(x.spend_usd || 0)));
    const rankedCandidates = (isEliminatedView || isTeamRefView) ? [] : filteredList.filter(x => _hrHasRealSignal(x));
    const maxRacePower = Math.max(1, ...rankedCandidates.map(x => _hrRacePowerVal(x, sortMode)));

    let curRank = 0;
    const rowsHtml = filteredList.map(it => {
      const rNum = (!isEliminatedView && _hrHasRealSignal(it)) ? (++curRank) : null;
      return _renderUnifiedCreativeRow(it, isAdmin, isEliminatedView, {
        rankNum: rNum,
        maxSpend: maxSpendInList,
        maxRacePower,
        sortMode,
      });
    }).join("");

    const teamRefRowsHtml = teamRefFiltered.map(it => {
      const dlUrl = it.download_url || `/api/media/team-winner/${encodeURIComponent(it.global_cr_id)}?download=1`;
      const proofCls = it.proof_tier === "PAID_PROVEN" ? "pill-ok" : "pill-tag";
      const copyPreview = String(it.primary_text || "").trim();
      const copyShort = copyPreview.length > 110 ? copyPreview.slice(0, 110) + "…" : (copyPreview || "—");
      return `
        <tr>
          <td>
            <div style="display:flex; align-items:flex-start; gap:10px;">
              <img class="thumb-sm" src="${esc(it.thumbnail_url)}" alt="${esc(it.ref_code || it.global_cr_id)}" data-preview-cr="${esc(it.global_cr_id)}" style="width:62px; height:62px; object-fit:cover; border-radius:8px; cursor:zoom-in; flex-shrink:0; border:1px solid var(--stroke-default);" onerror="this.style.opacity='0.25'">
              <div style="min-width:0;">
                <div class="chip-row" style="gap:5px; margin-bottom:4px;">
                  <strong class="mono">${esc(it.ref_code || it.global_cr_id)}</strong>
                  <span class="pill-muted">${esc(it.country_code || "US")}</span>
                  <span class="${proofCls}">${esc(it.proof_badge_cn || "团队验证好图")}</span>
                </div>
                <div class="small muted">${esc(it.ctr_hint_cn || "")}</div>
                <div class="small muted" style="color:var(--signal-warn); margin-top:2px;">仅作改图参考 · 严禁原图直传</div>
              </div>
            </div>
          </td>
          <td class="small">
            <div><strong>钩子：</strong>${esc(it.hook_tag || "—")}</div>
            <div><strong>卖点：</strong>${esc(it.selling_point_tag || "—")}</div>
            <div class="muted"><strong>承接页：</strong>${esc(it.landing_value || "默认承接页")}</div>
          </td>
          <td class="small" style="max-width:340px;">
            ${it.headline_text ? `<div style="font-weight:600; margin-bottom:3px;">${esc(it.headline_text)}</div>` : ""}
            <div class="muted" style="white-space:pre-wrap; line-height:1.45;">${esc(copyShort)}</div>
          </td>
          <td>
            <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
              <a class="lumi-btn lumi-btn--accent lumi-btn--small" href="${esc(dlUrl)}" download data-hr-download-orig="${esc(it.global_cr_id)}" title="下载同事验证好图原图（请改图后再用）">⬇ 下载原图</a>
              <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-preview-cr="${esc(it.global_cr_id)}">🔍 看大图与文案</button>
            </div>
          </td>
        </tr>
      `;
    }).join("");

    // Visual Top-3 Race Podium Strip (human-first visual ranking!)
    const top3Podium = rankedCandidates.slice(0, 3);
    const podiumMaxVal = Math.max(1, ...top3Podium.map(x => _hrRacePowerVal(x, sortMode)));
    const podiumMedals = ["🥇 第 1 名", "🥈 第 2 名", "🥉 第 3 名"];
    const podiumHtml = (!isEliminatedView && top3Podium.length > 0) ? `
      <div class="hr-podium-grid">
        ${top3Podium.map((it, idx) => {
          const paid = Number(it.paid_orders_cnt || 0);
          const rev = Number(it.paid_revenue_usd || 0);
          const intent = Number(it.qualified_intent_cnt || 0);
          const sp = Number(it.spend_usd || 0);
          let heroTxt = paid > 0
            ? `实付 ${paid} 单${rev > 0 ? ` · $${fmtUsd(rev)}` : ""}`
            : (intent > 0 ? `结账/意向 ${intent} 人` : `进站 ${it.store_valid_visitors ?? 0} 人 · 加购 ${it.store_add_to_cart ?? 0}`);
          if (sortMode === "spend") heroTxt = `花费 $${sp.toFixed(2)}${paid > 0 ? ` · ${paid} 单` : ""}`;
          else if (sortMode === "cpqi_asc" && it.cpqi_usd != null) heroTxt = `单次意向 $${it.cpqi_usd} · ${intent} 人`;
          const pVal = _hrRacePowerVal(it, sortMode);
          const barPct = sortMode === "cpqi_asc"
            ? (idx === 0 ? 100 : (idx === 1 ? 72 : 48))
            : Math.max(12, Math.min(100, Math.round((pVal / podiumMaxVal) * 100)));
          const funnelBrief = it.has_store_bridge_truth
            ? `进站 ${it.store_valid_visitors ?? 0} → 加购 ${it.store_add_to_cart ?? 0} → 结账 ${it.store_checkout ?? 0} → 收银台 ${it.store_cashier ?? 0}`
            : `结账/意向 ${intent} · 花费 ${sp > 0 ? "$" + sp.toFixed(2) : "待传CSV"}`;
          return `
            <div class="hr-podium-card is-rank-${idx + 1}">
              <div class="row-between" style="gap:8px; min-width:0;">
                <span class="hr-rank-badge is-${idx + 1}">${podiumMedals[idx]}</span>
                <span class="small muted" style="min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(it.site_display_name)} · ${esc(it.creator_name || "—")} · ${esc(it.country_code)}</span>
              </div>
              <div class="hr-podium-head">
                <img class="thumb-sm" src="${esc(it.thumbnail_url)}" data-fb="${esc(it.thumb_url || "")}" alt="${esc(it.global_cr_id)}" data-preview-cr="${esc(it.global_cr_id)}" onerror="if(this.dataset.fb&&this.src!==this.dataset.fb){this.src=this.dataset.fb;}else{this.style.opacity='0.25';}" style="width:46px; height:46px; object-fit:cover; border-radius:8px; cursor:zoom-in; flex-shrink:0;">
                <div style="min-width:0; flex:1;">
                  <div class="mono" style="font-weight:700; font-size:13px; line-height:1.35; margin-bottom:2px;">${esc(it.global_cr_id)}</div>
                  <div class="hr-podium-metric mono">${esc(heroTxt)}</div>
                </div>
              </div>
              <div class="hr-podium-bar-track"><div class="hr-podium-bar-fill" style="width:${barPct}%;"></div></div>
              <div class="small muted mono">${esc(funnelBrief)}</div>
            </div>
          `;
        }).join("")}
      </div>
    ` : "";

    const unvHtml = (isEliminatedView && STATE.hrShowUnverified) ? `
      <div class="recessed-box" style="margin-top:12px;">
        <div class="row-between">
          <div>
            <strong>历史未绑码与非标测试归档（累计账面花费 $${Number(tab4Obj.legacy_unverified_total_spend_usd || 0).toFixed(2)}）</strong>
            <div class="small muted">包含老站未绑码野生计划、非目标市场小额测试及未跑满提前关停记录，仅留底对账，不计入在跑考核。</div>
          </div>
          <span class="pill-muted">历史归档只读</span>
        </div>
        ${tab4UnvCr.length ? `
          <div class="table-wrap" style="margin-top:6px;">
            <table class="data-table">
              <thead><tr><th>素材编号</th><th>站点</th><th>目标国花费</th><th>其他地区花费</th><th>归档说明</th></tr></thead>
              <tbody>
                ${tab4UnvCr.map(u => `
                  <tr>
                    <td class="mono"><strong>${esc(u.global_cr_id)}</strong></td>
                    <td>${esc(u.site_display_name)}</td>
                    <td class="mono">$${Number(u.spend_usd || 0).toFixed(2)}</td>
                    <td class="mono">$${Math.max(0, Number(u.all_geo_spend_usd || 0) - Number(u.spend_usd || 0)).toFixed(2)}</td>
                    <td class="small muted">${esc(_plainChineseGuide(u.action_guide_cn))}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        ` : ""}
        ${tab4UnvSnap.length ? `
          <div class="table-wrap" style="margin-top:6px;">
            <table class="data-table">
              <thead><tr><th>站点 / 广告户</th><th>历史系列名称</th><th>地区</th><th>花费</th><th>点击 / 账面购物</th><th>归档分类</th></tr></thead>
              <tbody>
                ${tab4UnvSnap.slice(0, 25).map(s => `
                  <tr>
                    <td class="mono">${esc(s.site_id)} · ${esc(s.ad_account_id)}</td>
                    <td>${esc(s.campaign_name_raw)}</td>
                    <td><span class="pill-muted">${esc(s.country_code)}</span></td>
                    <td class="mono">$${Number(s.spend_usd || 0).toFixed(2)}</td>
                    <td class="mono">${s.link_clicks || 0} / ${s.fb_purchases || 0}</td>
                    <td class="small muted">${esc(s.quarantine_reason)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        ` : ""}
      </div>
    ` : "";

    const brAlerts = hr.bridge_alerts || STATE.wb.bridge_alerts || {};
    const cashierAlerts = hr.cashier_bottleneck_alerts || [];
    const actionableUnregCnt = Number(brAlerts.total_actionable_unreg_ads ?? brAlerts.total_unreg_ads ?? 0);
    const actionableMissingCnt = Number(brAlerts.total_actionable_missing_param_ads ?? brAlerts.total_missing_param_ads ?? 0);
    const untaggedAlertSites = brAlerts.untagged_alert_sites || [];
    const hasActionableBridgeAlert = Boolean(
      actionableUnregCnt > 0 || actionableMissingCnt > 0 || untaggedAlertSites.length > 0
    );
    const bridgeAlertParts = [];
    if (actionableUnregCnt > 0) {
      bridgeAlertParts.push(`未登记广告 <strong>${actionableUnregCnt}</strong> 条`);
    }
    if (actionableMissingCnt > 0) {
      bridgeAlertParts.push(`有点击 0 带参广告 <strong>${actionableMissingCnt}</strong> 条`);
    }
    untaggedAlertSites.forEach(u => {
      bridgeAlertParts.push(
        `<strong>${esc(u.site_display_name)}</strong> 未带参访客占比 <strong style="color:var(--error);">${u.untagged_share_pct}%</strong>`
      );
    });
    const bridgeAlertBannerHtml = hasActionableBridgeAlert ? `
      <div class="banner-err" style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px;">
        <div class="small">
          <strong>🚨 独立站真实漏参待补链提醒：</strong>
          ${bridgeAlertParts.join(" · ")}
        </div>
        <button type="button" class="lumi-btn lumi-btn--small" onclick="document.querySelector('[data-tab=issue_link]')?.click()">去补绑素材编号 →</button>
      </div>
    ` : "";
    const cashierAlertBannerHtml = cashierAlerts.length ? `
      <div class="banner-info small">
        <strong>💳 收银台流失提醒：</strong>
        ${cashierAlerts.slice(0, 3).map(c => `<span style="margin-right:10px;">【${esc(c.global_cr_id)}】${esc(c.label_cn)}</span>`).join("")}
      </div>
    ` : "";

    return `
      ${bridgeAlertBannerHtml}
      ${cashierAlertBannerHtml}
      ${gw.active ? `<div class="banner-info"><strong>🛡️ 支付通道波动保护中：</strong><span class="small">${esc(gw.note)}</span></div>` : ""}

      <div class="stage-box">
        <div class="row-between" style="flex-wrap:wrap; gap:10px; padding-bottom:10px; border-bottom:1px solid var(--stroke-default);">
          <div class="hr-tabs-bar">
            <button type="button" class="hr-tab-btn ${STATE.hrActiveTab === "all_running" ? "is-active" : ""}" data-hr-tab="all_running">
              全部在跑 (${allRunningBase.length})
            </button>
            <button type="button" class="hr-tab-btn ${STATE.hrActiveTab === "testing" ? "is-active" : ""}" data-hr-tab="testing">
              测试中 (${testingBase.length})
            </button>
            <button type="button" class="hr-tab-btn ${STATE.hrActiveTab === "winners" ? "is-active" : ""}" data-hr-tab="winners">
              主力赢家 (${winnersBase.length})
            </button>
            <button type="button" class="hr-tab-btn ${STATE.hrActiveTab === "eliminated" ? "is-active" : ""}" data-hr-tab="eliminated">
              已淘汰 / 已停投 (${eliminatedBase.length})
            </button>
            ${!isAdmin ? `
              <button type="button" class="hr-tab-btn ${STATE.hrActiveTab === "team_winners_ref" ? "is-active" : ""}" data-hr-tab="team_winners_ref">
                🌟 团队好图参考 (${teamRefBase.length})
              </button>
            ` : ""}
          </div>

          <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
            ${!isTeamRefView ? `
              <div class="hr-date-bar">
                <span class="small muted">📅 美西结算日：</span>
                <input type="date" id="inp-hr-start" class="input" style="width:auto; padding:4px 8px; font-size:12px;" value="${esc(curStart)}">
                <span class="small muted">至</span>
                <input type="date" id="inp-hr-end" class="input" style="width:auto; padding:4px 8px; font-size:12px;" value="${esc(curEnd)}">
                <button type="button" id="btn-hr-apply-date" class="lumi-btn lumi-btn--accent lumi-btn--small">查该日赛马</button>
                <button type="button" id="btn-hr-yday" class="lumi-btn lumi-btn--small" title="查看最新完整日结日（美西昨日 T-1）">昨日已结</button>
                <button type="button" id="btn-hr-7d" class="lumi-btn lumi-btn--small" title="已结算近 7 天（T-7 ~ T-1，不含未日结今日）">近 7 天</button>
                <button type="button" id="btn-hr-today" class="lumi-btn lumi-btn--small" title="查看美西今日盘中实时流量（未日结不报待传 CSV）">今日实时</button>
              </div>
            ` : ""}
            ${isAdmin && sites.length > 1 ? `
              <select class="input" style="width:auto; padding:5px 10px;" id="hr-site-sel">
                <option value="">全部站点 (${sites.length}站)</option>
                ${sites.map(s => `<option value="${esc(s.site_id)}" ${STATE.hrSiteFilter === s.site_id ? "selected" : ""}>${esc(s.site_display_name)}</option>`).join("")}
              </select>
            ` : ""}
            <select class="input" style="width:auto; padding:5px 10px;" id="hr-country-sel">
              <option value="">US + PR</option>
              <option value="US" ${STATE.hrCountryFilter === "US" ? "selected" : ""}>US 美国</option>
              <option value="PR" ${STATE.hrCountryFilter === "PR" ? "selected" : ""}>PR 波多黎各</option>
            </select>
            ${(!isEliminatedView && !isTeamRefView) ? `
              <select class="input" style="width:auto; padding:5px 10px;" id="hr-sort-sel" aria-label="赛马排名排序方式">
                <option value="race" ${sortMode === "race" ? "selected" : ""}>🏆 综合赛马排名</option>
                <option value="orders" ${sortMode === "orders" ? "selected" : ""}>🛒 实付单数多→少</option>
                <option value="revenue" ${sortMode === "revenue" ? "selected" : ""}>💰 实付销售额高→低</option>
                <option value="intent" ${sortMode === "intent" ? "selected" : ""}>🔥 结账意向多→少</option>
                <option value="spend" ${sortMode === "spend" ? "selected" : ""}>💵 广告花费高→低</option>
                <option value="cpqi_asc" ${sortMode === "cpqi_asc" ? "selected" : ""}>🎯 单次意向成本低→高</option>
              </select>
            ` : ""}
            <input class="input" style="width:170px; padding:5px 10px;" id="hr-search-inp" placeholder="${isTeamRefView ? "搜编号 / 卖点 / 文案…" : "搜编号 / 站点 / 投手…"}" value="${esc(STATE.hrSearch)}">
            ${!isTeamRefView ? `<button type="button" id="btn-hr-to-review" class="lumi-btn lumi-btn--tonal lumi-btn--small">勾选去复盘</button>` : ""}
          </div>
        </div>

        ${isTeamRefView ? `
          <div class="banner-info small" style="margin-top:8px;">
            <strong>🛡️ 团队好图参考池（跨站脱敏）：</strong>
            仅展示同事已出单或高意向验证的好图、钩子卖点与文案骨架（已隐去同事站点域名、花费与账目）。<strong>严禁原图直传！</strong>请下载原图后更换机位、前景载体或瓶盖/背景配色再上新防关联。
          </div>
          <div class="table-wrap" style="margin-top:8px;">
            <table class="data-table">
              <thead>
                <tr>
                  <th>参考图与验证信号</th>
                  <th>钩子与卖点方向</th>
                  <th>文案骨架参考</th>
                  <th>原图下载与预览</th>
                </tr>
              </thead>
              <tbody>
                ${teamRefRowsHtml || `<tr><td colspan="4" class="muted" style="text-align:center; padding:28px;">${esc(emptyHint)}</td></tr>`}
              </tbody>
            </table>
          </div>
        ` : `
          <div class="row-between small muted" style="padding:4px 0 6px;">
            <div>
              正在测试 <strong>${aboS.active_abo_count ?? 0}/${aboS.max_safe_slots ?? 6}</strong> 组
              ${Number(aboS.pending_launch_count || 0) > 0 ? ` · 已领链待起量 <strong>${aboS.pending_launch_count}</strong> 张` : ""} ·
              刚上新不满 2 天 <strong>${seedS.protected_48h_count ?? 0}</strong> 张 ·
              跑出来的好图 <strong>${promS.winner_count ?? 0}</strong> 张
              ${STATE.hrActiveTab === "winners" && isAdmin ? ` · <span>同风格图已自动归并取最优代表</span>` : ""}
            </div>
            <div>
              ${isEliminatedView ? `
                <label style="display:inline-flex; align-items:center; gap:5px; cursor:pointer; font-weight:500;">
                  <input type="checkbox" id="chk-toggle-unverified" ${STATE.hrShowUnverified ? "checked" : ""}>
                  展开历史未绑码归档 (${tab4UnvCr.length}图 / ${tab4UnvSnap.length}组)
                </label>
              ` : (isAdmin ? `<a href="#" id="lnk-jump-intel" style="color:var(--primary); font-weight:500;">去外部爆款情报库找灵感 →</a>` : "")}
            </div>
          </div>

          ${podiumHtml}

          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th style="width:32px; padding-left:10px; padding-right:4px;"></th>
                  <th style="width:78px; text-align:center; padding-left:6px; padding-right:6px;">排名</th>
                  <th>素材与归属</th>
                  <th>广告花费与前端</th>
                  <th>站内漏斗与成交</th>
                  <th>当前诊断结论</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                ${rowsHtml || `<tr><td colspan="7" class="muted" style="text-align:center; padding:28px;">${esc(emptyHint)}</td></tr>`}
              </tbody>
            </table>
          </div>

          ${unvHtml}
        `}
      </div>
    `;
  }

  function formatAdAccountOptionLabel(a) {
    if (!a) return "";
    const id = String(a.ad_account_id || "").trim();
    const name = String(a.account_name || "").trim();
    const note = String(a.bm_note || a.market_note || "").trim();
    const st = String(a.account_status_cn || a.account_status || "在投").trim();
    const isAutoId = /^ACC_/i.test(id);
    const title = name
      ? (isAutoId || name === id ? name : `${name} (${id})`)
      : id;
    return `${title}${note ? `（${note}）` : ""} · ${st}`;
  }

  function openManualAdAccountModal(defaultSiteId, editAcct, onSaved) {
    const sites = (STATE.wb?.sites || []).filter(s => s.is_active !== 0 && s.is_active !== false);
    const curSiteId = (editAcct && editAcct.site_id) || defaultSiteId || sites[0]?.site_id || "";
    const isEdit = Boolean(editAcct && editAcct.ad_account_id);
    const editTitle = editAcct?.account_name || editAcct?.ad_account_id || "";
    openModal(isEdit ? `编辑广告账户 · ${editTitle}` : "+ 手动添加广告账户", `
      <form id="form-manual-ad-account" style="display:flex; flex-direction:column; gap:12px;">
        <div class="field">
          <label>所属站点 *</label>
          <select class="input" name="site_id" ${isEdit ? "disabled" : ""} required>
            ${sites.map(s => `<option value="${esc(s.site_id)}" ${s.site_id === curSiteId ? "selected" : ""}>${esc(s.site_display_name)}</option>`).join("")}
          </select>
          ${isEdit ? `<input type="hidden" name="site_id" value="${esc(curSiteId)}">` : ""}
        </div>
        <div class="field">
          <label>账户名称 *</label>
          <input class="input" name="account_name" value="${esc(editAcct?.account_name || (isEdit ? editAcct?.ad_account_id : "") || "")}" placeholder="如 主力户 01 / 芒果美区户" required>
        </div>
        <div class="field">
          <label>备注（选填）</label>
          <input class="input" name="bm_note" value="${esc(editAcct?.bm_note || "")}" placeholder="选填，如所属 BM 或用途说明">
        </div>
        ${isEdit ? `<input type="hidden" name="ad_account_id" value="${esc(editAcct.ad_account_id)}">` : ""}
        <div class="row-between" style="margin-top:4px;">
          <button type="button" class="lumi-btn lumi-btn--small" onclick="document.getElementById('global-modal')?.classList.add('is-hidden')">取消</button>
          <button type="submit" id="btn-submit-manual-acct" class="lumi-btn lumi-btn--accent">${isEdit ? "保存修改" : "保存并自动选中该账户"}</button>
        </div>
      </form>
    `);
    document.getElementById("form-manual-ad-account")?.addEventListener("submit", async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const btn = document.getElementById("btn-submit-manual-acct");
      if (btn) { btn.disabled = true; btn.textContent = "保存中…"; }
      try {
        const res = await api("/api/ad-accounts/manual-save", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            site_id: String(fd.get("site_id") || "").trim(),
            ad_account_id: String(fd.get("ad_account_id") || "").trim(),
            account_name: String(fd.get("account_name") || "").trim(),
            bm_note: String(fd.get("bm_note") || "").trim(),
            market_note: isEdit ? String(editAcct?.market_note || "").trim() : "",
            account_timezone: isEdit ? String(editAcct?.account_timezone || "UTC-8").trim() : "UTC-8",
            account_status: isEdit ? String(editAcct?.account_status || "ACTIVE").trim() : "ACTIVE",
          }),
        });
        await refreshWorkbenchData();
        const savedAcc = res.account || res || {};
        const savedId = savedAcc.ad_account_id || res.ad_account_id || "";
        const savedName = savedAcc.account_name || savedId;
        document.getElementById("global-modal")?.classList.add("is-hidden");
        toast(`✅ 账户【${savedName}】已保存`);
        if (typeof onSaved === "function") onSaved(savedId);
      } catch (err) {
        if (btn) { btn.disabled = false; btn.textContent = isEdit ? "保存修改" : "保存并自动选中该账户"; }
        toast("保存账户失败：" + err.message);
      }
    });
  }

  async function openManageAdAccountsModal(defaultSiteId, onUpdated) {
    const renderBody = async (sid) => {
      const qs = sid ? `?site_id=${encodeURIComponent(sid)}&include_non_operable=1` : "?include_non_operable=1";
      const av = await api(`/api/ad-accounts/available${qs}`).catch(() => ({ accounts: STATE.wb?.ad_accounts_all || [] }));
      const rows = Array.isArray(av.accounts) ? av.accounts : [];
      const sites = (STATE.wb?.sites || []).filter(s => s.is_active !== 0 && s.is_active !== false);
      openModal("管理广告账户", `
        <div style="display:flex; flex-direction:column; gap:10px;">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div class="chip-row">
              ${sites.length > 1 ? `
                <select id="sel-manage-acct-site" class="input" style="width:auto; padding:4px 8px; font-size:12px;">
                  <option value="">全部授权站点</option>
                  ${sites.map(s => `<option value="${esc(s.site_id)}" ${s.site_id === sid ? "selected" : ""}>${esc(s.site_display_name)}</option>`).join("")}
                </select>
              ` : `<span class="small muted">共 ${rows.length} 个已登记账户</span>`}
            </div>
            <button type="button" id="btn-manage-open-add" class="lumi-btn lumi-btn--accent lumi-btn--small">+ 手动添加账户</button>
          </div>
          ${rows.length ? `
            <div class="table-wrap" style="max-height:54vh; overflow:auto;">
              <table class="data-table small">
                <thead><tr><th>账户名称</th><th>备注</th><th>状态</th><th>操作</th></tr></thead>
                <tbody>
                  ${rows.map(a => {
                    const st = String(a.account_status || "ACTIVE").toUpperCase();
                    const isOp = a.is_operable !== false && (st === "ACTIVE" || st === "PAUSED_OPERABLE");
                    const dispName = a.account_name || a.ad_account_id;
                    const showSubId = a.ad_account_id && !/^ACC_/i.test(a.ad_account_id) && a.ad_account_id !== dispName;
                    return `
                      <tr>
                        <td>
                          <div><strong>${esc(dispName)}</strong></div>
                          ${showSubId ? `<div class="small muted mono">${esc(a.ad_account_id)}</div>` : ""}
                        </td>
                        <td class="small muted">${esc(a.bm_note || a.market_note || "—")}</td>
                        <td><span class="${isOp ? "pill-ok" : "pill-err"}">${esc(a.account_status_cn || st)}</span></td>
                        <td>
                          <div class="chip-row" style="gap:4px;">
                            <select class="input sel-manage-row-status" data-acct-id="${esc(a.ad_account_id)}" data-site-id="${esc(a.site_id)}" style="width:auto; padding:2px 6px; font-size:11.5px;">
                              <option value="ACTIVE" ${st === "ACTIVE" ? "selected" : ""}>在投</option>
                              <option value="STANDBY" ${st === "PAUSED_OPERABLE" ? "selected" : ""}>备用</option>
                              <option value="RETIRED" ${st === "RETIRED" || st === "LEGACY_READONLY" ? "selected" : ""}>停用</option>
                              <option value="BANNED" ${st === "BANNED" ? "selected" : ""}>封号</option>
                            </select>
                            <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-edit-manual-acct="${esc(a.ad_account_id)}">编辑</button>
                          </div>
                        </td>
                      </tr>
                    `;
                  }).join("")}
                </tbody>
              </table>
            </div>
          ` : `<div class="recessed-box small muted" style="text-align:center; padding:24px;">暂无已登记的广告账户，点击右上角「+ 手动添加账户」即可开始登记。</div>`}
        </div>
      `);
      document.getElementById("sel-manage-acct-site")?.addEventListener("change", e => renderBody(e.target.value));
      document.getElementById("btn-manage-open-add")?.addEventListener("click", () => {
        openManualAdAccountModal(sid || defaultSiteId, null, newId => {
          if (newId) STATE.selectedCsvAdAccountId = newId;
          if (typeof onUpdated === "function") onUpdated();
        });
      });
      document.querySelectorAll("[data-edit-manual-acct]").forEach(btn => {
        btn.addEventListener("click", () => {
          const aid = btn.dataset.editManualAcct;
          const obj = rows.find(x => x.ad_account_id === aid);
          if (obj) openManualAdAccountModal(obj.site_id, obj, () => {
            if (typeof onUpdated === "function") onUpdated();
          });
        });
      });
      document.querySelectorAll(".sel-manage-row-status").forEach(sel => {
        sel.addEventListener("change", async () => {
          const aid = sel.dataset.acctId;
          const acctSite = sel.dataset.siteId;
          const nextSt = sel.value;
          const rowObj = rows.find(x => x.ad_account_id === aid);
          sel.disabled = true;
          try {
            const r = await api(`/api/ad-accounts/${encodeURIComponent(aid)}/status`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ account_status: nextSt, site_id: acctSite, status_reason: "站内手动切换状态" }),
            });
            await refreshWorkbenchData();
            toast(`账户【${rowObj?.account_name || aid}】已切换为「${r.account_status_cn || nextSt}」`);
            if (typeof onUpdated === "function") onUpdated();
            renderBody(sid);
          } catch (err) {
            sel.disabled = false;
            toast("状态切换失败：" + err.message);
          }
        });
      });
    };
    await renderBody(defaultSiteId || "");
  }

  function openQuickCsvUploadModal(siteId, isAdmin) {
    const sites = (STATE.wb?.sites || []).filter(s => s.is_active !== 0 && s.is_active !== false);
    const targetSiteId = siteId || sites[0]?.site_id || "";
    const buildQuickAcctOpts = sid => {
      const list = getOperableAdAccountsForSite(sid);
      if (!list.length) {
        return `<option value="">暂无可用在投广告账户 — 请点右侧「+ 手动添加账户」</option>`;
      }
      const preferred = STATE.selectedCsvAdAccountId;
      return `<option value="">请选择具体广告账户（必选）…</option>` + list.map((a, idx) => {
        const isSel = preferred ? (a.ad_account_id === preferred) : (list.length === 1 && idx === 0);
        return `<option value="${esc(a.ad_account_id)}" ${isSel ? "selected" : ""}>${esc(formatAdAccountOptionLabel(a))}</option>`;
      }).join("");
    };
    openModal("补传在投广告户 CSV 花费表", `
      <form id="form-hr-quick-csv" style="display:flex; flex-direction:column; gap:12px;">
        <div class="small muted">从 Meta 广告后台导出该在投户的 CSV / XLSX 报表上传后，系统将自动补齐真实花费并刷新单均成交成本。</div>
        <div class="field">
          <label>所属站点</label>
          <select class="input" name="site_id" id="sel-quick-csv-site" required>
            ${sites.map(s => `<option value="${esc(s.site_id)}" ${s.site_id === targetSiteId ? "selected" : ""}>${esc(s.site_display_name)}</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <div class="row-between" style="gap:6px;">
            <label>选择具体广告账户（必选）*</label>
            <button type="button" id="btn-quick-manual-add-acct" class="lumi-btn lumi-btn--tonal lumi-btn--small" style="padding:2px 8px; font-size:11.5px;">+ 手动添加账户</button>
          </div>
          <select class="input" name="ad_account_id" id="sel-quick-csv-acct" required>
            ${buildQuickAcctOpts(targetSiteId)}
          </select>
        </div>
        <div class="field">
          <label>选择 Meta 导出 CSV / XLSX 原文件</label>
          <div class="csv-file-row">
            <input class="input" type="file" name="file" accept=".csv,.xlsx,.tsv" required>
            <button type="button" id="btn-quick-csv-fields-guide" class="lumi-btn lumi-btn--tonal lumi-btn--small csv-guide-btn" title="查看导出字段多语言搜索关键词">📋 字段搜索词</button>
          </div>
        </div>
        <input type="hidden" name="snapshot_kind" value="DAILY_CANONICAL">
        <input type="hidden" name="attribution_mode" value="BOUND_VERIFIED">
        <input type="hidden" name="account_status" value="AUTO">
        <div class="row-between" style="margin-top:4px;">
          ${!isAdmin ? `<button type="button" id="btn-hr-jump-full-upload" class="lumi-btn lumi-btn--tonal lumi-btn--small">去完整上传页操作 →</button>` : `<span></span>`}
          <button type="submit" id="btn-hr-submit-quick-csv" class="lumi-btn lumi-btn--accent">立即上传并核算成本</button>
        </div>
      </form>
    `);
    document.getElementById("sel-quick-csv-site")?.addEventListener("change", e => {
      const aSel = document.getElementById("sel-quick-csv-acct");
      if (aSel) aSel.innerHTML = buildQuickAcctOpts(e.target.value);
    });
    document.getElementById("btn-quick-manual-add-acct")?.addEventListener("click", () => {
      const curSid = document.getElementById("sel-quick-csv-site")?.value || targetSiteId;
      openManualAdAccountModal(curSid, null, newId => {
        if (newId) STATE.selectedCsvAdAccountId = newId;
        openQuickCsvUploadModal(curSid, isAdmin);
      });
    });
    document.getElementById("btn-quick-csv-fields-guide")?.addEventListener("click", () => {
      openMetaCsvFieldsGuideModal();
    });
    document.getElementById("btn-hr-jump-full-upload")?.addEventListener("click", () => {
      document.getElementById("global-modal")?.classList.add("is-hidden");
      STATE.csvUploadSiteId = targetSiteId;
      switchTab("today_tasks");
    });
    document.getElementById("form-hr-quick-csv")?.addEventListener("submit", async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      if (!String(fd.get("ad_account_id") || "").trim()) {
        toast("请先选择具体的广告账户（必选）后再上传");
        return;
      }
      const btn = document.getElementById("btn-hr-submit-quick-csv");
      if (btn) {
        btn.disabled = true;
        btn.textContent = "正在导入核算…";
      }
      try {
        const r = await api("/api/csv/upload", { method: "POST", body: fd });
        document.getElementById("global-modal")?.classList.add("is-hidden");
        await refreshWorkbenchData();
        toast(`导入成功：已更新 ${r.inserted_rows || 0} 条广告记录，关联 ${r.matched_creatives_count || 0} 套素材`);
        renderActiveTab();
      } catch (err) {
        if (btn) {
          btn.disabled = false;
          btn.textContent = "立即上传并核算成本";
        }
        toast("导入失败：" + err.message);
      }
    });
  }

  async function openAiRemixPrescriptionsModal(crId, triggerBtn = null, isAdmin = false) {
    openModal(
      `🤖 AI 赛马智能复用诊断与扩量工作台 · ${crId}`,
      buildAiModalSkeletonHtml(
        "多模态 AI 正在读取素材画面、像素阶段与转化漏斗，独立推演最优复用路径…",
        isAdmin
          ? "正在同步评估【本命站锁 Post ID / 波多黎各副仓 / 同站防疲劳衍生】与【跨站只传爆款基因配方、严禁传原图】异构派单"
          : "正在结合本站像素学习期阶段、频次、14维 B2B 画像与单均成交成本推演扩量与衍生方案"
      )
    );
    const modalStart = performance.now();
    const modalTick = setInterval(() => {
      const elapsed = (performance.now() - modalStart) / 1000;
      const tNode = document.querySelector("#modal-body [data-ai-modal-timer]");
      const sNode = document.querySelector("#modal-body [data-ai-modal-stage]");
      if (tNode) tNode.textContent = `${elapsed.toFixed(1)}s`;
      if (sNode && elapsed > 3.2) {
        sNode.textContent = isAdmin
          ? "Gemini 正在为各独立站分配不撞车的机位载体（pHash < 80%）并生成独立商业海报指令…"
          : "Gemini 正在生成本站防疲劳单变量衍生海报指令与波多黎各跨区文案包…";
      }
    }, 100);
    try {
      const res = await withAiLoading(triggerBtn, { label: "AI 诊断中", bannerHost: false }, () =>
        callAiAsync("/api/horse-race/ai-reuse-plan", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ seed_global_cr_id: crId }),
        }, `AI 赛马复用诊断 (${crId})`)
      );
      clearInterval(modalTick);

      const ssp = res.same_site_plan || {};
      const postStepsHtml = (ssp.post_id_scale_steps_cn || []).map(s => `<div class="small" style="padding:3px 0; line-height:1.55;">${esc(s)}</div>`).join("");
      const prPack = ssp.pr_feeder_pack || {};
      const deriv = ssp.anti_fatigue_derivative || {};
      const derivSkin = deriv.locked_skin || {};
      const derivCp = deriv.ad_copy_pack || {};

      const dnaHtml = (res.core_winning_dna || []).map(d => `<div class="small" style="padding:2px 0;">• ${esc(d)}</div>`).join("");
      const crossList = res.cross_site_gene_clones || res.prescriptions || [];
      const cardsHtml = isAdmin ? (crossList.map((p, idx) => {
        const cp = p.ad_copy_pack || {};
        const fullCopyTxt = `Primary: ${cp.primary_text || p.ad_copy || ""}\nHeadline: ${cp.headline || ""}\nDescription: ${cp.description || ""}`;
        return `
          <div class="recessed-box" style="gap:8px; border-left:4px solid #d97706; padding:10px 12px;">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <div>
                <strong>${idx + 1}. ${esc(p.site_display_name)}</strong>
                <span class="small muted"> · ${esc(p.buyer_name)} · <code>${esc(p.brand_name)}</code></span>
              </div>
              <div class="chip-row">
                <span class="pill-tag">${esc(p.chosen_layout_type_cn || "商业海报")} · ${esc(_shortSkin(p.visual_direction))}</span>
                <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-dispatch-single-site="${esc(p.site_id)}">派发给 ${esc(p.buyer_name)} →</button>
              </div>
            </div>
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <span class="small muted">独立文生图海报指令（零原图防关联）</span>
              <div class="chip-row">
                <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-rx-copy="${esc(p.image_gen_prompt_en || p.image_prompt)}">📋 复制生图指令</button>
                <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-rx-copy="${esc(fullCopyTxt)}">📋 复制文案</button>
              </div>
            </div>
            <details class="small">
              <summary style="cursor:pointer; color:var(--text-secondary);">查看文案与重构说明</summary>
              <div class="muted" style="margin-top:6px; line-height:1.5;">${esc(p.layout_guardrail)}</div>
              <div class="mono" style="white-space:pre-wrap; margin-top:6px; line-height:1.45;">${esc(cp.primary_text || p.ad_copy || "")}\n\nHeadline: ${esc(cp.headline || "")}\nDesc: ${esc(cp.description || "")}</div>
            </details>
          </div>
        `;
      }).join("") || `<div class="small muted">当前暂无其他可派发在投兄弟站点。</div>`) : "";

      const bodyEl = document.getElementById("modal-body");
      if (!bodyEl) return;
      bodyEl.innerHTML = `
        <div style="display:flex; flex-direction:column; gap:14px;">
          <div class="proposal-box" style="gap:6px; border-left:4px solid var(--primary);">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <strong style="font-size:15px;">AI 最优复用拍板：${esc(res.recommended_mode_badge_cn || "")}</strong>
              <span class="pill-ok">${esc(res.pixel_stage_cn || "")}</span>
            </div>
            <div class="small" style="line-height:1.6;">${esc(res.ai_diagnosis_summary_cn || "")}</div>
          </div>

          <div class="stage-box" style="gap:10px;">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <strong>① 本站（${esc(res.seed_site_name)}）原帖扩量、跨市场与防疲劳衍生执行包</strong>
              <div class="chip-row">
                ${res.tracking_url ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-rx-copy="${esc(res.tracking_url)}">复制原 ?cr=${esc(res.seed_store_cr_code || "Cxxxx")} 链接</button>` : ""}
                ${res.can_promote_now ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" id="btn-modal-promote-postid">🚀 锁原帖 Post ID 晋升本站主力</button>` : ""}
              </div>
            </div>
            <div class="recessed-box" style="gap:4px;">
              <div class="small" style="font-weight:700;">📌 锁原帖 Post ID 扩量步骤（保留历史点赞评论背书）：</div>
              ${postStepsHtml}
              <div class="small" style="color:var(--warn); margin-top:3px;">⚠️ ${esc(ssp.keep_same_cr_note_cn || "")}</div>
            </div>

            <div class="grid-2" style="gap:10px;">
              <div class="recessed-box" style="gap:6px;">
                <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                  <strong class="small">🌴 同站跨市场复用到波多黎各 (PR) 副仓</strong>
                  <div class="chip-row">
                    <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-rx-copy="${esc(`Primary: ${prPack.primary_text || ""}\nHeadline: ${prPack.headline || ""}\nDescription: ${prPack.description || ""}`)}">复制 PR 文案</button>
                    <button type="button" class="lumi-btn lumi-btn--small" id="btn-dispatch-same-pr">派入 PR 处方生新链</button>
                  </div>
                </div>
                <div class="small muted">${esc(prPack.rationale_cn || "")}</div>
                <div class="small mono" style="white-space:pre-wrap; background:rgba(15,23,42,0.04); padding:8px; border-radius:6px; max-height:130px; overflow:auto;">${esc(prPack.primary_text || "")}\nHeadline: ${esc(prPack.headline || "")}</div>
              </div>

              <div class="recessed-box" style="gap:8px; justify-content:space-between;">
                <div>
                  <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                    <strong class="small">♻️ 同站单变量防疲劳衍生（新机位接力）</strong>
                    <span class="pill-ok">生图指令已就绪</span>
                  </div>
                  <div class="small muted" style="margin-top:4px; line-height:1.55;">${esc(deriv.rationale_cn || "")}（锁定：${esc(derivSkin.camera_angle_cn || "")} + ${esc(derivSkin.scene_carrier_cn || "")}）</div>
                </div>
                <div class="chip-row" style="margin-top:4px;">
                  <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-rx-copy="${esc(deriv.image_gen_prompt_en || "")}">📋 复制生图指令</button>
                  <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" id="btn-dispatch-same-deriv">采用衍生单去领新 C 码 →</button>
                </div>
              </div>
            </div>
          </div>

          ${isAdmin ? `
            <div class="stage-box" style="gap:10px; border:1px solid rgba(217,119,6,0.35);">
              <div class="row-between" style="flex-wrap:wrap; gap:8px;">
                <div>
                  <strong>② 跨其余在投站「只传爆款基因配方 · 严禁传原图」安全异构克隆（管理员专享派单）</strong>
                  <div class="small muted">自动隐去原产站域名/花费/原图文件（防 5 个独立 BM 同图视觉指纹横向连坐），一键下发至对应投手【今日上传与任务指引】队列！</div>
                </div>
                ${crossList.length ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" id="btn-dispatch-all-gene-clones">🚀 一键派发至全部 ${crossList.length} 个兄弟站投手工作台</button>` : ""}
              </div>
              <div class="proposal-box" style="padding:8px 10px;">
                <div class="small" style="font-weight:700;">🧬 AI 提炼的抽象出单基因配方（已脱敏）：</div>
                ${dnaHtml}
              </div>
              ${cardsHtml}
            </div>
          ` : ""}
        </div>
      `;

      bodyEl.querySelectorAll("[data-rx-copy]").forEach(btn => {
        btn.addEventListener("click", () => copyText(btn.dataset.rxCopy || "", btn));
      });

      document.getElementById("btn-modal-promote-postid")?.addEventListener("click", () => {
        openPromoteWinnerModal(crId);
      });

      const _dispatchSameSite = async (modeStr, btnEl) => {
        if (!btnEl) return;
        try {
          await withAiLoading(btnEl, { label: "正在派入生链", bannerHost: false }, async () => {
            const dRes = await callAiAsync("/api/horse-race/dispatch-reuse-prescriptions", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                seed_global_cr_id: crId,
                dispatch_mode: modeStr,
                reuse_plan: res,
              }),
            }, `生成同站衍生处方 (${crId})`);
            STATE.linkPrefill = {
              ...(STATE.linkPrefill || {}),
              ...(dRes.adopt_bundle?.prefill || {}),
            };
            document.getElementById("global-modal")?.classList.add("is-hidden");
            toast(`✅ 已生成同站衍生处方 ${dRes.prescription_id} 并预填至生链工作台，请上传新生成图片申领 Cxxxx 链接`);
            await switchTab("issue_link");
          });
        } catch (err) {
          toast("派入失败：" + err.message);
        }
      };

      document.getElementById("btn-dispatch-same-deriv")?.addEventListener("click", e => _dispatchSameSite("SAME_SITE_DERIVATIVE", e.currentTarget));
      document.getElementById("btn-dispatch-same-pr")?.addEventListener("click", e => _dispatchSameSite("SAME_SITE_PR", e.currentTarget));

      const _dispatchCrossSites = async (targetSiteIds, btnEl) => {
        if (!btnEl) return;
        try {
          let dRes = null;
          await withAiLoading(btnEl, { label: "正在下发任务单", bannerHost: false }, async () => {
            dRes = await callAiAsync("/api/horse-race/dispatch-reuse-prescriptions", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                seed_global_cr_id: crId,
                dispatch_mode: "CROSS_SITE_GENE_CLONE",
                target_site_ids: targetSiteIds,
                core_winning_dna: res.core_winning_dna || [],
                prescriptions: crossList,
              }),
            }, `下发跨站爆款基因处方 (${crId})`);
          });
          btnEl.textContent = "✅ 已派发至投手今日任务";
          btnEl.disabled = true;
          toast(`✅ 已将脱敏爆款基因复用单下发至 ${dRes?.dispatched_count || targetSiteIds.length} 个站点的投手【今日任务指引】（零原图防撞关联）`);
        } catch (err) {
          toast("派发失败：" + err.message);
        }
      };

      document.getElementById("btn-dispatch-all-gene-clones")?.addEventListener("click", e => {
        _dispatchCrossSites([], e.currentTarget);
      });
      bodyEl.querySelectorAll("[data-dispatch-single-site]").forEach(btn => {
        btn.addEventListener("click", () => _dispatchCrossSites([btn.dataset.dispatchSingleSite], btn));
      });
    } catch (err) {
      clearInterval(modalTick);
      const bodyEl = document.getElementById("modal-body");
      if (bodyEl) {
        bodyEl.innerHTML = `<div class="banner-err small">AI 复用诊断失败：${esc(err.message)}</div>`;
      }
    }
  }

  function bindHorseRaceWarRoomEvents(container, isAdmin, targetReviewTab) {
    const hr = (STATE.hrBoardData && STATE.hrBoardData.war_room) ? STATE.hrBoardData.war_room : (STATE.wb.horse_race || {});
    const allCards = _dedupHrById([
      ...(hr.tab1_personal_horse_race || []),
      ...(hr.tab2_global_top10 || []),
      ...(hr.tab3_main_and_legacy_winners || []),
      ...(hr.tab4_falsified_and_archive?.falsified_blacklist || []),
      ...(hr.tab_team_winners_ref || []),
    ]);

    const fetchHorseRaceForWindow = async (sDate, eDate) => {
      STATE.hrStartDate = sDate || "";
      STATE.hrEndDate = eDate || sDate || "";
      STATE.hrWindowAiResult = null; // Strict On-Demand AI: changing date NEVER auto-triggers LLM!
      const qs = new URLSearchParams();
      if (STATE.hrStartDate) qs.set("start_date", STATE.hrStartDate);
      if (STATE.hrEndDate) qs.set("end_date", STATE.hrEndDate);
      if (STATE.hrSiteFilter) qs.set("site_id", STATE.hrSiteFilter);
      if (STATE.hrCountryFilter) qs.set("country_code", STATE.hrCountryFilter);
      try {
        STATE.hrBoardData = await api(`/api/horse-race/board?${qs.toString()}`);
        renderActiveTab();
      } catch (err) {
        toast("加载赛马窗口数据失败：" + err.message);
      }
    };

    document.getElementById("btn-hr-apply-date")?.addEventListener("click", () => {
      const sVal = document.getElementById("inp-hr-start")?.value || "";
      const eVal = document.getElementById("inp-hr-end")?.value || sVal;
      if (!sVal) { toast("请先选择日期"); return; }
      fetchHorseRaceForWindow(sVal, eVal || sVal);
    });
    document.getElementById("btn-hr-yday")?.addEventListener("click", () => {
      const ptToday = STATE.wb?.clock?.pt_date || "";
      const settledPt = STATE.wb?.clock?.settled_pt_date || (ptToday ? (() => { const d = new Date(ptToday + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() - 1); return d.toISOString().slice(0, 10); })() : "");
      if (settledPt) fetchHorseRaceForWindow(settledPt, settledPt);
    });
    document.getElementById("btn-hr-today")?.addEventListener("click", () => {
      const ptToday = STATE.wb?.clock?.pt_date || "";
      if (ptToday) fetchHorseRaceForWindow(ptToday, ptToday);
    });
    document.getElementById("btn-hr-7d")?.addEventListener("click", () => {
      const ptToday = STATE.wb?.clock?.pt_date || "";
      const settledPt = STATE.wb?.clock?.settled_pt_date || (ptToday ? (() => { const d = new Date(ptToday + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() - 1); return d.toISOString().slice(0, 10); })() : "");
      if (!settledPt) return;
      const d = new Date(settledPt + "T12:00:00Z");
      d.setUTCDate(d.getUTCDate() - 6);
      const start7 = d.toISOString().slice(0, 10);
      fetchHorseRaceForWindow(start7, settledPt);
    });

    container.querySelectorAll("[data-hr-tab]").forEach(btn => {
      btn.addEventListener("click", () => {
        STATE.hrActiveTab = btn.dataset.hrTab;
        renderActiveTab();
      });
    });

    document.getElementById("lnk-jump-intel")?.addEventListener("click", e => {
      e.preventDefault();
      switchTab("adlib");
    });

    document.getElementById("hr-site-sel")?.addEventListener("change", e => {
      STATE.hrSiteFilter = e.target.value;
      renderActiveTab();
    });
    document.getElementById("hr-country-sel")?.addEventListener("change", e => {
      STATE.hrCountryFilter = e.target.value;
      renderActiveTab();
    });
    document.getElementById("hr-sort-sel")?.addEventListener("change", e => {
      STATE.hrSortBy = e.target.value || "race";
      renderActiveTab();
    });
    document.getElementById("hr-search-inp")?.addEventListener("input", e => {
      STATE.hrSearch = e.target.value;
      const posStart = e.target.selectionStart ?? e.target.value.length;
      const posEnd = e.target.selectionEnd ?? posStart;
      renderActiveTab();
      const nextEl = document.getElementById("hr-search-inp");
      if (nextEl) {
        nextEl.focus();
        nextEl.setSelectionRange(posStart, posEnd);
      }
    });
    document.getElementById("chk-toggle-unverified")?.addEventListener("change", e => {
      STATE.hrShowUnverified = e.target.checked;
      renderActiveTab();
    });

    document.getElementById("btn-hr-to-review")?.addEventListener("click", () => {
      const crIds = Array.from(container.querySelectorAll(".chk-review-cr:checked")).map(c => c.value);
      STATE.reviewMountedSelection = { selected_cr_ids: crIds };
      switchTab(targetReviewTab);
    });

    container.querySelectorAll("[data-hr-download-orig]").forEach(a => {
      a.addEventListener("click", () => {
        toast("⬇️ 正在下载高清原图（提醒：跨站/复投请务必更换构图或底色防关联）");
      });
    });

    container.querySelectorAll("[data-preview-cr]").forEach(img => {
      img.addEventListener("click", () => {
        const it = allCards.find(x => x.global_cr_id === img.dataset.previewCr);
        if (!it) return;
        const hdSrc = it.full_image_url || it.thumbnail_url || "";
        const fbSrc = it.thumb_url || "";
        const dlUrl = it.download_url || (it.is_team_winner_ref
          ? `/api/media/team-winner/${encodeURIComponent(it.global_cr_id)}?download=1`
          : `/api/media/creative/${encodeURIComponent(it.global_cr_id)}?download=1`);
        const modalTitle = it.is_team_winner_ref
          ? `团队好图参考 · ${it.ref_code || it.global_cr_id}`
          : `素材详情 · ${it.global_cr_id}`;
        const copyBundle = [it.headline_text, it.primary_text, it.description_text].filter(Boolean).join("\n\n");
        openModal(modalTitle, `
          <div class="split-grid">
            <div style="display:flex; flex-direction:column; gap:10px;">
              <img src="${esc(hdSrc)}" data-fb="${esc(fbSrc)}" onerror="if(this.dataset.fb&&this.src!==this.dataset.fb)this.src=this.dataset.fb" style="width:100%; border-radius:12px; border:1px solid var(--stroke-default);">
              <div class="chip-row" style="justify-content:space-between;">
                <a class="lumi-btn lumi-btn--accent lumi-btn--small" id="btn-download-preview-orig" href="${esc(dlUrl)}" download>⬇ 下载高清原图</a>
                <span class="small muted">提醒：跨站/复投须改构图或底色防关联</span>
              </div>
            </div>
            <div style="display:flex; flex-direction:column; gap:10px;">
              ${it.is_team_winner_ref ? `
                <div class="chip-row" style="gap:6px;">
                  <span class="${it.proof_tier === "PAID_PROVEN" ? "pill-ok" : "pill-tag"}">${esc(it.proof_badge_cn || "团队验证好图")}</span>
                  <span class="pill-muted">市场：${esc(it.country_code || "US")}</span>
                  ${it.ctr_hint_cn ? `<span class="small muted">${esc(it.ctr_hint_cn)}</span>` : ""}
                </div>
                <div class="banner-err small">${esc(it.anti_assoc_note_cn || "⚠️ 严禁原图直传！请下载后更换机位/背景/瓶盖配色再上新防关联。")}</div>
              ` : `
                <div><strong>站点：</strong>${esc(it.site_display_name)} · <strong>投手：</strong>${esc(it.creator_name || "—")} · <strong>市场：</strong>${esc(it.country_code)}</div>
                ${it.cross_site_dup_warning ? `<div class="banner-err small">⚠️ ${esc(it.cross_site_dup_warning)}</div>` : ""}
              `}
              <div class="recessed-box small">
                <div><strong>钩子方向：</strong>${esc(it.hook_tag || "—")} · <strong>核心卖点：</strong>${esc(it.selling_point_tag || "—")}</div>
                <div><strong>承接落地页：</strong>${esc(it.landing_value || "默认承接页")}</div>
              </div>
              <div class="recessed-box small">
                <div class="row-between" style="margin-bottom:4px;">
                  <strong>文案参考骨架</strong>
                  ${copyBundle ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" id="btn-copy-preview-copy">复制文案</button>` : ""}
                </div>
                <div><strong>主文案：</strong><div style="white-space:pre-wrap; margin-top:2px;">${esc(it.primary_text || "—")}</div></div>
                <div style="margin-top:4px;"><strong>标题：</strong>${esc(it.headline_text || "—")} · <strong>副标题：</strong>${esc(it.description_text || "—")}</div>
              </div>
              ${!it.is_team_winner_ref ? `
                <div class="small">
                  <div class="row-between" style="margin-bottom:4px;">
                    <strong>专属追踪链接</strong>
                    ${it.tracking_url ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" id="btn-copy-preview-url">复制链接</button>` : ""}
                  </div>
                  <div class="mono muted" style="word-break:break-all;">${esc(it.tracking_url || "—")}</div>
                </div>
              ` : ""}
            </div>
          </div>
        `);
        document.getElementById("btn-download-preview-orig")?.addEventListener("click", () => {
          toast("⬇️ 正在下载高清原图（提醒：跨站/复投请务必更换构图或底色防关联）");
        });
        document.getElementById("btn-copy-preview-copy")?.addEventListener("click", () => copyText(copyBundle));
        document.getElementById("btn-copy-preview-url")?.addEventListener("click", () => copyText(it.tracking_url || ""));
      });
    });

    container.querySelectorAll("[data-hr-goto-csv]").forEach(btn => {
      btn.addEventListener("click", () => openQuickCsvUploadModal(btn.dataset.hrGotoCsv, isAdmin));
    });

    container.querySelectorAll("[data-hr-archive]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const crId = btn.dataset.hrArchive;
        if (!crId) return;
        try {
          await api("/api/horse-race/archive", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ global_cr_id: crId, reason_cn: "停投归档（释放测试槽位）" }),
          });
          await refreshWorkbenchData();
          toast(`已将 ${crId} 归档停投，测试槽位已释放`);
          renderActiveTab();
        } catch (err) { toast(err.message); }
      });
    });

    container.querySelectorAll("[data-hr-ai-remix]").forEach(btn => {
      btn.addEventListener("click", () => openAiRemixPrescriptionsModal(btn.dataset.hrAiRemix, btn, isAdmin));
    });

    container.querySelectorAll("[data-hr-promote]").forEach(btn => {
      btn.addEventListener("click", () => openPromoteWinnerModal(btn.dataset.hrPromote));
    });

    container.querySelectorAll("[data-hr-blacklist]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const crId = btn.dataset.hrBlacklist;
        const reason = btn.dataset.hrReason || "满窗零意向";
        try {
          const res = await api("/api/horse-race/blacklist", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ global_cr_id: crId, reason_cn: reason }),
          });
          await refreshWorkbenchData();
          toast(res.note || "已归入淘汰避坑并锁定指纹");
          renderActiveTab();
        } catch (err) { toast(err.message); }
      });
    });
  }

  function openPromoteWinnerModal(crId) {
    openModal(`晋升本站主力 · ${crId}`, `
      <div class="small muted">填写该胜出广告在 Meta 后台的原帖 Post ID（保留历史点赞评论互动），确认后移入本站主力池：</div>
      <div class="field">
        <label>Meta 原帖 Post ID（可留空自动生成编号）</label>
        <input id="inp-promote-post-id" class="input mono" placeholder="如 122145982039_987654321" value="POST_${esc(crId)}">
      </div>
      <button type="button" id="btn-confirm-promote" class="lumi-btn lumi-btn--accent" style="justify-content:center;">确认锁帖并晋升主力</button>
      <div id="promote-result-box"></div>
    `);
    document.getElementById("btn-confirm-promote")?.addEventListener("click", async () => {
      const pid = document.getElementById("inp-promote-post-id")?.value.trim() || "";
      try {
        const res = await api("/api/horse-race/promote", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ global_cr_id: crId, post_id: pid }),
        });
        document.getElementById("promote-result-box").innerHTML = `
          <div class="proposal-box" style="margin-top:8px;">
            <div><strong>${esc(res.title_cn)}</strong></div>
            <div class="small" style="line-height:1.65;">${renderSimpleMd(res.instruction_cn)}</div>
          </div>
        `;
        await refreshWorkbenchData();
        renderActiveTab();
      } catch (err) { toast(err.message); }
    });
  }

  function renderGeneFlywheelSectionHtml() {
    const gf = STATE.geneFlywheel;
    if (!gf) {
      return `
        <div class="stage-box" id="box-gene-flywheel" style="margin-top:12px;">
          <div class="row-between">
            <h2 class="section-title" style="margin:0;">🧬 结果倒推过程 · 素材基因学习飞轮</h2>
            <span class="small muted">正在加载贝叶斯槽位后验与校准进度…</span>
          </div>
        </div>
      `;
    }
    const slots = gf.slot_posteriors || [];
    const wins = gf.contrastive_winners || [];
    const pits = gf.contrastive_pitfalls || [];
    const rub = gf.rubric_weights || [];
    const phaseCls = gf.phase_code === "PHASE_C_ML_RANKING_READY" ? "pill-ok" : (gf.phase_code === "PHASE_B_BAYES_CONVERGING" ? "pill-tag" : "pill-warn");

    return `
      <div class="stage-box" id="box-gene-flywheel" style="margin-top:12px; gap:10px;">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div class="chip-row">
            <h2 class="section-title" style="margin:0;">🧬 结果倒推过程 · 素材基因学习飞轮</h2>
            <span class="${phaseCls}">${esc(gf.phase_label_cn)}</span>
          </div>
          <span class="small muted mono">已沉淀胜图案例 ${gf.winners_cases_count || 0} · 避坑负案例 ${gf.pitfalls_cases_count || 0} · 下一里程碑 ${gf.effective_settled_runs}/${gf.next_milestone_runs} 套</span>
        </div>

        <div class="recessed-box small" style="gap:6px;">
          <div style="display:flex; align-items:center; gap:10px;">
            <div style="flex:1; height:8px; border-radius:99px; background:#e2e8f0; overflow:hidden;">
              <div style="width:${Math.max(3, Number(gf.progress_pct || 0))}%; height:100%; background:linear-gradient(90deg,#2563eb,#16a34a);"></div>
            </div>
            <strong class="mono">${gf.progress_pct || 0}%</strong>
          </div>
          <div class="muted">${esc(gf.phase_desc_cn || "")}</div>
        </div>

        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>市场 · 基因槽位（钩子 × 卖点）</th>
                <th>干净结算轮次 n</th>
                <th>贝叶斯收缩胜率</th>
                <th>相对基线 Lift</th>
                ${state.user && state.user.role === "ADMIN" ? `<th>30天现金 POAS</th>` : ""}
                <th>外部长寿 / VoC 加成</th>
              </tr>
            </thead>
            <tbody>
              ${slots.slice(0, 10).map(s => `
                <tr>
                  <td><span class="pill-tag">${esc(s.country_code)}</span> <strong>${esc(s.hook_tag)}</strong> × ${esc(s.selling_point_tag)}</td>
                  <td class="mono">${s.settled_runs_n}（赢 ${s.profitable_wins_n} · ${s.paid_orders_cnt}单）</td>
                  <td class="mono"><strong>${s.shrunk_win_rate_pct}%</strong></td>
                  <td class="mono">${s.relative_lift >= 1.1 ? `<span style="color:var(--positive); font-weight:700;">${s.relative_lift}x</span>` : `${s.relative_lift}x`}</td>
                  ${state.user && state.user.role === "ADMIN" ? `<td class="mono">${s.cash_poas_ratio > 0 ? `${s.cash_poas_ratio}x` : "-"}</td>` : ""}
                  <td class="mono small muted">+${s.adlib_longevity_boost} / +${s.voc_demand_boost}</td>
                </tr>
              `).join("") || `<tr><td colspan="${state.user && state.user.role === "ADMIN" ? 6 : 5}" class="muted" style="text-align:center;">等待 1-1-1 ABO 跑满 48h+24h 归因结算后自动累积后验</td></tr>`}
            </tbody>
          </table>
        </div>

        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap:10px;">
          <div class="recessed-box small" style="border-left:4px solid #16a34a;">
            <strong style="color:var(--positive);">🏆 已沉淀正样本（赢家基因 · ${wins.length}）</strong>
            ${wins.length ? wins.slice(0, 4).map(w => `<div style="margin-top:4px;">• <strong>${esc(w.title_cn)}</strong>${state.user && state.user.role === "ADMIN" && w.cash_poas_ratio != null ? `（POAS ${w.cash_poas_ratio}x）` : ""}：${esc(w.lesson_summary_cn)}</div>`).join("") : `<div class="muted" style="margin-top:4px;">暂无</div>`}
          </div>
          <div class="recessed-box small" style="border-left:4px solid #dc2626;">
            <strong style="color:var(--error);">⚠️ 已沉淀负样本（避坑基因 · ${pits.length}）</strong>
            ${pits.length ? pits.slice(0, 4).map(p => `<div style="margin-top:4px;">• <strong>${esc(p.title_cn)}</strong>：${esc(p.lesson_summary_cn)}</div>`).join("") : `<div class="muted" style="margin-top:4px;">暂无干净结算负样本（仅吸收过审满窗且通过收银台护盾检验的真证伪案例）</div>`}
          </div>
        </div>

        <details class="small">
          <summary style="cursor:pointer; font-weight:600; color:var(--primary);">⚖️ 查看系统参考规则与 Meta 归因边界说明</summary>
          <div style="display:flex; flex-direction:column; gap:8px; margin-top:8px;">
            <div class="banner-info small">${esc(gf.epistemic_charter_cn || "")}</div>
            ${rub.length ? `
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th>特征项</th><th>说明</th><th>初始 / 当前权重</th><th>实盘样本 n</th><th>实盘 Lift</th></tr></thead>
                  <tbody>
                    ${rub.map(rw => `
                      <tr>
                        <td class="mono small">${esc(rw.feature_key)}</td>
                        <td class="small">${esc(rw.description_cn)}</td>
                        <td class="mono">${rw.initial_weight} → <strong>${rw.active_weight}</strong></td>
                        <td class="mono">${rw.empirical_n}</td>
                        <td class="mono">${rw.lift_vs_baseline}x</td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
              </div>
            ` : ""}
          </div>
        </details>
      </div>
    `;
  }

  async function hydrateGeneFlywheelPanel() {
    try {
      STATE.geneFlywheel = await api("/api/learning/gene-flywheel");
      const box = document.getElementById("box-gene-flywheel");
      if (box) {
        const tmp = document.createElement("div");
        tmp.innerHTML = renderGeneFlywheelSectionHtml().trim();
        box.replaceWith(tmp.firstElementChild);
      }
    } catch {}
  }

  function renderBuyerCampaignsCreatives() {
    const main = document.getElementById("app-main");
    const intra = STATE.wb.intraday_clinic || {};
    const board = STATE.hrBoardData || {};
    const readySum = board.ready_summary || {};
    const ptToday = STATE.wb?.clock?.pt_date || "";
    const winLabel = board.window_pt || `${STATE.hrStartDate || ptToday} ~ ${STATE.hrEndDate || STATE.hrStartDate || ptToday}`;
    const aiRes = STATE.hrWindowAiResult;
    const defaultSiteId = STATE.hrSiteFilter || STATE.wb?.selected_site_id || STATE.wb?.sites?.[0]?.site_id || "";

    const windowAiHtml = aiRes ? `
      <div style="display:flex; flex-direction:column; gap:12px;">
        <div class="proposal-box small" style="display:flex; flex-direction:column; gap:6px;">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <strong style="font-size:14px;">📌 ${esc(aiRes.headline_summary_cn || "多源窗口诊断完成")}</strong>
            <div class="chip-row">
              <span class="pill-tag mono">${esc(aiRes.window_pt || winLabel)}</span>
              <span class="pill-ok">${esc(aiRes.model_used || "AI 多源融合")}</span>
            </div>
          </div>
        </div>
        <div class="hr-window-ai-grid">
          ${(aiRes.cards || []).map(card => `
            <div class="hr-ai-card">
              <div class="row-between" style="gap:6px;">
                <span class="pill-tag">${esc(card.badge_cn || "多源诊断")}</span>
              </div>
              <div style="font-weight:700; font-size:14px; line-height:1.4;">${esc(card.title_cn || "")}</div>
              ${(card.metrics_strip || []).length ? `
                <div class="chip-row" style="gap:5px; flex-wrap:wrap;">
                  ${card.metrics_strip.map(m => `<span class="pill-muted mono" style="font-size:11px;">${esc(m)}</span>`).join("")}
                </div>
              ` : ""}
              <div class="small" style="line-height:1.6; color:var(--on-surface);">${esc(card.diagnosis_cn || "")}</div>
              ${(card.action_steps || []).length ? `
                <div style="margin-top:auto; padding-top:6px; border-top:1px dashed var(--stroke-default); display:flex; flex-direction:column; gap:3px;">
                  <div class="small" style="font-weight:600; color:var(--primary);">下一步动作：</div>
                  ${card.action_steps.map(st => `<div class="small muted">• ${esc(st)}</div>`).join("")}
                </div>
              ` : ""}
            </div>
          `).join("")}
        </div>
        <div class="row-between" style="padding-top:8px; border-top:1px dashed var(--stroke-default); flex-wrap:wrap; gap:8px;">
          <span class="small muted">这份窗口多源诊断对你的赛马决策有帮助吗？</span>
          ${renderAiFeedbackBarHtml("HORSE_RACE_WINDOW_AI", aiRes.analysis_ref_id || `hr_ai_${winLabel}`, defaultSiteId)}
        </div>
      </div>
    ` : `
      <div class="recessed-box" style="display:flex; flex-direction:column; gap:10px; padding:16px;">
        <div class="row-between" style="flex-wrap:wrap; gap:10px;">
          <div>
            <div style="font-weight:700; font-size:14px;">🔒 按需解锁当前窗口 AI 多源深度诊断（未自动调用大模型）</div>
            <div class="small muted" style="margin-top:3px;">
              已就绪时间窗 <strong class="mono">${esc(winLabel)}</strong>：
              CSV 报表 <strong>${readySum.csv_rows_cnt ?? 0}</strong> 条 ·
              活跃素材 <strong>${readySum.active_creatives_cnt ?? 0}</strong> 套 ·
              花费 <strong>$${Number(readySum.total_spend_usd || 0).toFixed(2)}</strong> ·
              独立站实付 <strong>${readySum.paid_orders_cnt ?? 0}</strong> 单（销售额 $${Number(readySum.gross_sales_usd || 0).toFixed(2)}，ROI ${readySum.gross_roi != null ? readySum.gross_roi + "x" : "—"}） ·
              14 维访客 <strong>${readySum.visitors_14d_cnt ?? 0}</strong> 人
            </div>
          </div>
          <button type="button" id="btn-unlock-hr-window-ai" class="lumi-btn lumi-btn--accent" style="flex-shrink:0;">✨ 点击解锁 AI 分析</button>
        </div>
      </div>
    `;

    main.innerHTML = `
      ${renderHorseRaceWarRoomHtml(false)}
      ${_renderDoorOpenerMatrixCard(false)}

      <!-- RED BOX 2 (图 2): 素材 + CSV 报表 + 独立站 14 维数据 AI 深度分析窗（彻底移除本站今日预算分配） -->
      <div class="stage-box" id="hr-window-ai-box" style="gap:10px;">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div>
            <h2 class="section-title" style="margin:0;">🧠 素材 + CSV 报表 + 独立站 14 维数据 AI 深度分析窗</h2>
            <div class="small muted">基于上方选定美西结算日窗口动态融合多源真值；仅在点击【解锁 AI 分析】时触发模型生成</div>
          </div>
          ${aiRes ? `<button type="button" id="btn-unlock-hr-window-ai" class="lumi-btn lumi-btn--tonal lumi-btn--small">🔄 重新运行 AI 分析</button>` : `<span class="pill-muted">当前状态：待手动解锁</span>`}
        </div>
        ${windowAiHtml}
      </div>

      <div class="stage-box">
        <div class="row-between">
          <span class="sub-title">今日盘中异常提醒</span>
          <span class="pill-muted">${intra.ready_for_diff ? `已对比最新盘中表` : "暂无异常"}</span>
        </div>
        ${(intra.alerts || []).map(a => `<div class="banner-err small"><strong>${esc(a.entity)}</strong>：${esc(a.detail)}</div>`).join("") || `<div class="small muted">当前没有发现乱花钱或网页异常的情况。</div>`}
      </div>
    `;

    document.getElementById("btn-unlock-hr-window-ai")?.addEventListener("click", async e => {
      const btn = e.currentTarget;
      try {
        await withAiLoading(btn, {
          label: "AI 多源深度分析中",
          bannerHost: document.getElementById("hr-window-ai-box"),
          stages: [
            `正在融合 ${winLabel} 的素材属性、Meta CSV 报表与独立站 14 维访客/实付单…`,
            "正在生成报表漏斗体检、赛马素材拆解与访客画像分栏诊断卡片…",
          ],
        }, async () => {
          const tabAtStart = STATE.activeTab;
          const res = await callAiAsync("/api/horse-race/window-ai-analysis", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              site_id: STATE.hrSiteFilter || "",
              country_code: STATE.hrCountryFilter || "",
              start_date: STATE.hrStartDate || ptToday || null,
              end_date: STATE.hrEndDate || STATE.hrStartDate || ptToday || null,
              async_job: true,
            }),
          }, `赛马窗口多源 AI 分析 (${winLabel})`);
          STATE.hrWindowAiResult = res;
          toast("✅ 赛马窗口多源 AI 深度分析已解锁");
          if (STATE.activeTab === tabAtStart) renderBuyerCampaignsCreatives();
        });
      } catch (err) {
        toast("AI 窗口分析失败：" + err.message);
      }
    });

    bindAiFeedbackEvents(main);
    bindHorseRaceWarRoomEvents(main, false, "my_review_growth");
  }

  // =========================================================================
  // ADMIN TAB 2: 全队素材双榜赛马作战台 + 三源选品排行 + 团队周期报告矩阵
  // =========================================================================
  function renderAdminCreativesAndSku() {
    const main = document.getElementById("app-main");
    const demand = STATE.wb.sku_market_demand || { all_skus: [], recommended_top_skus: [] };
    const teamReports = STATE.wb.team_periodic_reports || [];

    main.innerHTML = `
      ${renderHorseRaceWarRoomHtml(true)}
      ${_renderDoorOpenerMatrixCard(true)}

      <div class="grid-2">
        <div class="stage-box">
          <div class="row-between">
            <h2 class="section-title">商品需求与净利排行</h2>
            ${STATE.user && STATE.user.role === "ADMIN" ? `<span class="pill-tag">成本档：${esc(demand.active_cogs_basis_key || "cost_100box_cny")}</span>` : ""}
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>SKU</th><th>实销 / 结账</th><th>外部热度</th><th>单盒净利</th><th>定位</th></tr></thead>
              <tbody>
                ${(demand.all_skus || []).slice(0, 12).map(s => `
                  <tr>
                    <td><strong>${esc(s.sku_code)}</strong> ${s.is_manual_pinned ? '<span class="pill-ok">置顶</span>' : ""}<div class="small muted">${esc(s.product_full_name || s.product_name_en || s.product_name_cn)}${s.spec_label && s.spec_label !== "-" ? " · " + esc(s.spec_label) : ""}</div></td>
                    <td class="mono">${s.internal_paid_qty} 盒 / ${s.internal_checkout_cart_hits} 次</td>
                    <td><span class="${s.external_market_heat === "HOT_EXPLOSIVE" ? "pill-ok" : "pill-tag"}">${esc(s.external_heat_label_cn)}</span></td>
                    <td class="mono">${s.has_retail_price === false ? '<span class="pill-warn">待配售价</span>' : (s.has_cost_price === false ? '<span class="pill-warn">待配成本</span>' : (s.est_unit_net_profit_usd != null ? "$" + s.est_unit_net_profit_usd : "-"))} ${s.low_margin_warning ? '<span class="pill-warn">低利</span>' : ""}</td>
                    <td class="small" style="white-space:nowrap;">${esc(s.recommendation_badge_cn)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="stage-box">
          <div class="row-between">
            <h2 class="section-title">周期报告审阅</h2>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>投手</th><th>周期</th><th>账期</th><th>花费 / 实付</th><th>待办兑现</th><th>标题</th><th>操作</th></tr></thead>
              <tbody>
                ${teamReports.slice(0, 15).map((r, idx) => `
                  <tr>
                    <td><strong>${esc(r.buyer_name)}</strong> (${esc(r.buyer_code)})</td>
                    <td><span class="pill-tag">${r.report_type === "DAILY" ? "日报" : r.report_type === "WEEKLY" ? "周报" : "月报"}</span></td>
                    <td class="mono">${esc(r.period_key)}</td>
                    <td class="mono">$${Number(r.sql_truth?.spend_usd || 0).toFixed(1)} / ${r.sql_truth?.paid_orders_cnt || 0}单</td>
                    <td class="mono">${r.fulfillment_rate != null ? Math.round(r.fulfillment_rate * 100) + "%" : "-"}</td>
                    <td class="small">${esc((r.title_cn || "").slice(0, 36))}</td>
                    <td>
                      <div class="chip-row">
                        <button type="button" class="lumi-btn lumi-btn--small" data-read-rpt="${idx}">阅读</button>
                      </div>
                    </td>
                  </tr>
                `).join("") || '<tr><td colspan="7" class="muted">暂无报告</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    main.querySelectorAll("[data-read-rpt]").forEach(btn => {
      btn.addEventListener("click", () => {
        const r = teamReports[Number(btn.dataset.readRpt)];
        if (!r) return;
        openModal(r.title_cn || "周期报告详情", `<div style="line-height:1.7;">${renderSimpleMd(r.markdown_body || "")}</div>`);
      });
    });
    bindHorseRaceWarRoomEvents(main, true, "review_rules");
  }

  // =========================================================================
  // TEAM-WIDE TAB (`ADMIN` + ALL `BUYER`s): 📚 外部素材库
  // ScrapeCreators Live Monitoring + Skill Baseline Diff + 8-Dimension Penetration
  // =========================================================================
  let _pen8dToken = 0;

  function adlibMediaUrl(rawUrl, dl = false, fname = "fb_ad", width = 0) {
    if (!rawUrl) return "";
    let u = `/api/adlib/media?u=${encodeURIComponent(rawUrl)}`;
    if (dl) u += `&dl=1&name=${encodeURIComponent(fname)}`;
    else if (width > 0) u += `&w=${Number(width)}`;
    return u;
  }

  function adlibExtImgUrl(rawUrl) {
    if (!rawUrl) return "";
    return `/api/adlib/ext-img?u=${encodeURIComponent(rawUrl)}`;
  }

  function adlibCitationUrl(ad) {
    if (ad?.libraryUrl) return ad.libraryUrl;
    const aid = ad?.id || ad?.ad_archive_id || "";
    return aid ? `https://www.${"facebook.com"}/ads/library/?id=${encodeURIComponent(aid)}` : "";
  }

  function getFilteredAdlibAds() {
    let list = (STATE.adlibAds || []).slice();
    if (STATE.adlibFilterTier) {
      list = list.filter(a => a.tier === STATE.adlibFilterTier);
    }
    if (STATE.adlibFilterType === "video") {
      list = list.filter(a => a.type === "video" || Boolean(a.video));
    } else if (STATE.adlibFilterType === "image") {
      list = list.filter(a => a.type !== "video" && !a.video);
    }
    if (STATE.adlibFilterDest === "web") {
      list = list.filter(a => a.dest === "web");
    } else if (STATE.adlibFilterDest === "dm") {
      list = list.filter(a => ["whatsapp", "messenger", "instagram"].includes(a.dest));
    } else if (STATE.adlibFilterDest === "platform") {
      list = list.filter(a => a.dest === "platform");
    }
    if (STATE.adlibFilterText.trim()) {
      const q = STATE.adlibFilterText.trim().toLowerCase();
      list = list.filter(a =>
        `${a.id} ${a.page} ${a.host} ${a.title} ${a.body} ${a.cta}`.toLowerCase().includes(q)
      );
    }
    if (STATE.adlibMergeVariants) {
      const grouped = new Map();
      for (const ad of list) {
        const sig = `${ad.pageId || ad.page}|${(ad.body || "").slice(0, 80)}|${ad.host || ad.dest}`;
        if (!grouped.has(sig)) {
          grouped.set(sig, { ...ad, mergedGroupCount: 1 });
        } else {
          const cur = grouped.get(sig);
          cur.mergedGroupCount += 1;
          if ((ad.days || 0) > (cur.days || 0)) {
            const cnt = cur.mergedGroupCount;
            Object.assign(cur, ad, { mergedGroupCount: cnt });
          }
        }
      }
      list = Array.from(grouped.values());
    }
    return list;
  }

  async function sendExternalAdToCreativeLab(btn, ad, explicitSiteId = "") {
    const sites = STATE.wb?.sites || [];
    const targetSiteId = explicitSiteId || STATE.adlibCrossSiteId || sites[0]?.site_id || "";
    try {
      await withAiLoading(btn, {
        label: "载入审图室中",
        stages: ["正在缓存高清原图并打包【8维穿透 × 我方站点对撞数据】送入【素材解析与改优】…"],
      }, async () => {
        const res = await api("/api/adlib/stage-for-lab", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ad, site_id: targetSiteId }),
        });
        STATE.labMode = "COMPETITOR_TEARDOWN";
        STATE.labStagedExternal = res;
        toast("✅ 已载入【素材解析与改优】（附带 8 维敌我对撞数据包，可直接二创）");
        await switchTab("creative_lab");
      });
    } catch (err) {
      toast("送入审图室失败：" + err.message);
    }
  }

  async function ingestExternalAdToKb(btn, ad) {
    try {
      await withAiLoading(btn, {
        label: "收藏保存中",
        stages: ["正在永久缓存原图并存入外部素材收藏夹…"],
      }, async () => {
        const res = await api("/api/adlib/favorites/save", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            site_id: getActiveAdlibSiteScope(),
            ad: { ...ad, country: STATE.adlibCountry || "US" },
            folder: STATE.adlibLastFavFolder || "默认收藏",
          }),
        });
        await loadIntelGalleryData();
        toast(`⭐ 已收藏至「${res.folder || "默认收藏"}」（可在【素材解析改优】快速选用）`);
      });
    } catch (err) {
      toast("收藏失败：" + err.message);
    }
  }

  function getExternalAdFavoriteInfo(extAdId) {
    const map = STATE.adlibFavorites?.starred_folder_map || {};
    return map[String(extAdId || "").trim()] || null;
  }

  async function stageFavoriteToCreativeLab(intelId, opts = {}) {
    const sites = STATE.wb?.sites || [];
    const formSiteSel = document.querySelector('#form-creative-lab select[name="site_id"]');
    const targetSiteId = opts.siteId || formSiteSel?.value || STATE.adlibCrossSiteId || sites[0]?.site_id || "";
    const triggerBtn = opts.btn || null;
    const runStage = async () => {
      const res = await api("/api/adlib/stage-for-lab", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ intel_id: Number(intelId), site_id: targetSiteId }),
      });
      if (STATE.labMode !== "COMPETITOR_TEARDOWN") {
        STATE.labMode = "COMPETITOR_TEARDOWN";
      }
      STATE.labStagedExternal = res;
      if (opts.stayOnLab && STATE.activeTab === "creative_lab") {
        renderCreativeLab();
        const restoredSel = document.querySelector('#form-creative-lab select[name="site_id"]');
        if (restoredSel && targetSiteId) restoredSel.value = targetSiteId;
        toast(`✅ 已选用收藏素材「${res.page_name || ("#" + res.ad_archive_id)}」，可直接开始解析改优`);
      } else {
        toast(`✅ 已载入收藏素材「${res.page_name || ("#" + res.ad_archive_id)}」至【素材解析与改优】`);
        await switchTab("creative_lab");
      }
    };
    try {
      if (triggerBtn) {
        await withAiLoading(triggerBtn, { label: "载入中", stages: ["正在从本地缓存载入收藏素材与文案…"] }, runStage);
      } else {
        await runStage();
      }
    } catch (err) {
      toast("载入收藏素材失败：" + err.message);
    }
  }

  function openSaveFavoriteModal({ ad = null, item = null, onSaved = null }) {
    const favData = STATE.adlibFavorites || { folders: [{ name: "默认收藏", cnt: 0, is_default: true }] };
    const folders = (favData.folders || []).map(f => f.name);
    if (!folders.includes("默认收藏")) folders.unshift("默认收藏");

    const existingMap = ad ? getExternalAdFavoriteInfo(ad.id) : null;
    const isAlreadyFav = Boolean(item?.starred || existingMap);
    const initFolder = item?.folder || existingMap?.folder || STATE.adlibLastFavFolder || "默认收藏";
    const initNote = item?.note ?? existingMap?.note ?? "";
    const titleName = item?.page_name || ad?.page || "同行素材";
    const thumbSrc = item?.media_url || (ad ? adlibMediaUrl(ad.poster || (ad.images && ad.images[0]) || "") : "");
    const copyPreview = (item?.headline || ad?.title || item?.ad_text || ad?.body || "").slice(0, 90);
    const targetIntelId = item?.id || existingMap?.id || null;

    openModal(isAlreadyFav ? "⭐ 管理收藏夹与备注" : "⭐ 收藏到外部素材收藏夹", `
      <div style="display:flex; flex-direction:column; gap:12px;">
        <div class="recessed-box" style="display:flex; gap:10px; align-items:center;">
          ${thumbSrc ? `<img src="${esc(thumbSrc)}" style="width:56px; height:56px; object-fit:cover; border-radius:8px; border:1px solid #cbd5e1; flex-shrink:0;">` : ""}
          <div style="min-width:0; flex:1;">
            <div style="font-weight:700; font-size:13.5px;">${esc(titleName)}</div>
            <div class="small muted" style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(copyPreview || "永久缓存原图与文案，在【素材解析改优】里一键选用")}</div>
          </div>
        </div>

        <div class="field">
          <label>选择收藏夹分类</label>
          <div id="fav-modal-folder-pills" class="chip-row" style="flex-wrap:wrap; gap:6px; margin-bottom:6px;">
            ${folders.map(fn => `<button type="button" class="lumi-chip ${fn === initFolder ? "is-active" : ""}" data-pick-fav-folder="${esc(fn)}">📁 ${esc(fn)}</button>`).join("")}
          </div>
          <input id="inp-fav-custom-folder" class="input" placeholder="或直接输入新建收藏夹名称（留空则用上方选中分类）" maxlength="24">
        </div>

        <div class="field">
          <label>收藏备注（可选，方便改图时一眼认出怎么用）</label>
          <input id="inp-fav-note" class="input" placeholder="例：右下角放 COA 很干净，适合改造成 TR20 实拍" value="${esc(initNote)}" maxlength="160">
        </div>

        <div class="row-between" style="margin-top:4px;">
          <div>
            ${isAlreadyFav ? `<button type="button" id="btn-fav-modal-remove" class="lumi-btn lumi-btn--small" style="color:#b91c1c; border-color:#fecaca;">取消收藏</button>` : `<span class="small muted">永久保存本地原图，链接永不失效</span>`}
          </div>
          <div class="chip-row">
            <button type="button" id="btn-fav-modal-cancel" class="lumi-btn lumi-btn--small">关闭</button>
            <button type="button" id="btn-fav-modal-save" class="lumi-btn lumi-btn--accent">${isAlreadyFav ? "保存修改" : "⭐ 确认收藏"}</button>
          </div>
        </div>
      </div>
    `);

    let selectedFolder = initFolder;
    document.querySelectorAll("[data-pick-fav-folder]").forEach(btn => {
      btn.addEventListener("click", () => {
        selectedFolder = btn.getAttribute("data-pick-fav-folder") || "默认收藏";
        document.querySelectorAll("[data-pick-fav-folder]").forEach(x => x.classList.toggle("is-active", x === btn));
        const customInp = document.getElementById("inp-fav-custom-folder");
        if (customInp) customInp.value = "";
      });
    });

    document.getElementById("btn-fav-modal-cancel")?.addEventListener("click", closeModal);

    document.getElementById("btn-fav-modal-save")?.addEventListener("click", async e => {
      const customName = document.getElementById("inp-fav-custom-folder")?.value.trim() || "";
      const finalFolder = customName || selectedFolder || "默认收藏";
      const noteVal = document.getElementById("inp-fav-note")?.value.trim() || "";
      const btn = e.currentTarget;
      btn.disabled = true;
      btn.textContent = "保存中…";
      try {
        const body = { site_id: getActiveAdlibSiteScope(), folder: finalFolder, note: noteVal };
        if (targetIntelId) {
          body.id = Number(targetIntelId);
        } else if (ad) {
          body.ad = { ...ad, country: STATE.adlibCountry || ad.country || "US" };
        } else if (item?.id) {
          body.id = Number(item.id);
        }
        await api("/api/adlib/favorites/save", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        STATE.adlibLastFavFolder = finalFolder;
        await loadIntelGalleryData();
        closeModal();
        toast(`⭐ 已保存到本站收藏夹「${finalFolder}」`);
        if (typeof onSaved === "function") onSaved();
      } catch (err) {
        btn.disabled = false;
        btn.textContent = isAlreadyFav ? "保存修改" : "⭐ 确认收藏";
        toast("收藏失败：" + err.message);
      }
    });

    document.getElementById("btn-fav-modal-remove")?.addEventListener("click", async e => {
      const btn = e.currentTarget;
      btn.disabled = true;
      try {
        await api("/api/adlib/favorites/remove", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(
            targetIntelId
              ? { site_id: getActiveAdlibSiteScope(), id: Number(targetIntelId) }
              : { site_id: getActiveAdlibSiteScope(), ext_ad_id: String(ad?.id || "") }
          ),
        });
        await loadIntelGalleryData();
        closeModal();
        toast("已移出本站收藏夹");
        if (typeof onSaved === "function") onSaved();
      } catch (err) {
        btn.disabled = false;
        toast("取消收藏失败：" + err.message);
      }
    });
  }

  function openCreateFavoriteFolderModal(onDone = null) {
    openModal("📁 新建收藏夹", `
      <div style="display:flex; flex-direction:column; gap:10px;">
        <div class="field">
          <label>收藏夹名称（建议按用途或市场命名）</label>
          <input id="inp-new-fav-folder" class="input" placeholder="例：美区高转化瓶拍 / PR西语低价 / 黑五促销" maxlength="24" autofocus>
        </div>
        <div class="row-between">
          <span class="small muted">仅当前站点独立使用（各站收藏夹与学习严格隔离）</span>
          <div class="chip-row">
            <button type="button" id="btn-new-folder-cancel" class="lumi-btn lumi-btn--small">取消</button>
            <button type="button" id="btn-new-folder-ok" class="lumi-btn lumi-btn--accent">创建</button>
          </div>
        </div>
      </div>
    `);
    document.getElementById("btn-new-folder-cancel")?.addEventListener("click", closeModal);
    document.getElementById("btn-new-folder-ok")?.addEventListener("click", async () => {
      const name = document.getElementById("inp-new-fav-folder")?.value.trim() || "";
      if (!name) return toast("请输入收藏夹名称");
      try {
        await api("/api/adlib/favorites/folders", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ site_id: getActiveAdlibSiteScope(), action: "create", name }),
        });
        STATE.adlibLastFavFolder = name;
        await loadIntelGalleryData();
        closeModal();
        toast(`✅ 已创建本站收藏夹「${name}」`);
        if (typeof onDone === "function") onDone(name);
      } catch (err) {
        toast("创建失败：" + err.message);
      }
    });
  }

  async function openLabFavoritePickerModal() {
    const labSiteId = getActiveLabSiteScope();
    let pickFolder = STATE.labFavFolder || "";
    let pickQ = "";
    let pickerData = await loadAdlibFavorites({
      siteId: labSiteId,
      folder: pickFolder,
      q: pickQ,
      includeUnstarred: false,
      limit: 120,
      dontOverwriteState: true,
    });

    const renderPickerBody = () => {
      const items = pickerData.items || [];
      const folders = pickerData.folders || [];
      const activeId = STATE.labStagedExternal?.intel_id || null;

      openModal("⭐ 从外部素材收藏夹快速选用", `
        <div style="display:flex; flex-direction:column; gap:10px;">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <span class="pill-ok">⭐ 收藏夹 (${pickerData.favorites_count || 0})</span>
            <div class="chip-row">
              <input id="inp-pk-q" class="input" style="width:210px; padding:5px 10px;" placeholder="搜主页 / 文案 / 备注…" value="${esc(pickQ)}">
              <button type="button" id="btn-pk-search" class="lumi-btn lumi-btn--small">筛选</button>
            </div>
          </div>

          <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
            <button type="button" class="lumi-chip ${!pickFolder ? "is-active" : ""}" data-pk-folder="">全部收藏 (${pickerData.favorites_count || 0})</button>
            ${folders.map(f => `<button type="button" class="lumi-chip ${pickFolder === f.name ? "is-active" : ""}" data-pk-folder="${esc(f.name)}">📁 ${esc(f.name)} (${f.cnt})</button>`).join("")}
          </div>

          ${items.length ? `
            <div class="fav-picker-grid">
              ${items.map(it => {
                const isSel = activeId && Number(activeId) === Number(it.id);
                return `
                  <div class="fav-picker-card ${isSel ? "is-selected" : ""}">
                    <div class="fav-picker-img">
                      ${it.media_url ? `<img src="${esc(it.media_url)}" loading="lazy">` : `<div class="small muted">纯文案记录</div>`}
                      <span class="fav-mini-badge">${isSel ? "✓ 已选用" : `${it.max_running_days || 1}天`}</span>
                    </div>
                    <div class="fav-picker-body">
                      <div style="font-weight:700; font-size:12.5px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${esc(it.page_name || "")}">${esc(it.page_name || "同行素材")}</div>
                      <div class="chip-row" style="gap:4px; flex-wrap:wrap;">
                        <span class="fav-folder-pill">📁 ${esc(it.folder || "默认收藏")}</span>
                      </div>
                      ${it.note ? `<div class="fav-note-bar">${esc(it.note)}</div>` : ""}
                      <div class="small muted" style="display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; flex:1;">${esc(it.headline || it.ad_text || "(无文案)")}</div>
                      <div class="chip-row" style="margin-top:4px; justify-content:flex-end;">
                        <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-pk-use="${it.id}">${isSel ? "重新载入" : "✓ 选用"}</button>
                      </div>
                    </div>
                  </div>
                `;
              }).join("")}
            </div>
          ` : `<div class="recessed-box small muted" style="text-align:center; padding:26px;">当前收藏夹暂无素材，可先去【外部素材库】点 ⭐ 收藏心仪同行图。</div>`}
        </div>
      `);

      const reloadPicker = async () => {
        pickerData = await loadAdlibFavorites({
          siteId: labSiteId,
          folder: pickFolder,
          q: pickQ,
          includeUnstarred: false,
          limit: 120,
          dontOverwriteState: true,
        });
        renderPickerBody();
      };

      document.querySelectorAll("[data-pk-folder]").forEach(b => {
        b.addEventListener("click", () => {
          pickFolder = b.getAttribute("data-pk-folder") || "";
          reloadPicker();
        });
      });
      document.getElementById("btn-pk-search")?.addEventListener("click", () => {
        pickQ = document.getElementById("inp-pk-q")?.value.trim() || "";
        reloadPicker();
      });
      document.getElementById("inp-pk-q")?.addEventListener("keydown", e => {
        if (e.key === "Enter") {
          e.preventDefault();
          pickQ = e.target.value.trim();
          reloadPicker();
        }
      });
      document.querySelectorAll("[data-pk-use]").forEach(b => {
        b.addEventListener("click", async () => {
          const id = Number(b.getAttribute("data-pk-use"));
          closeModal();
          await stageFavoriteToCreativeLab(id, { stayOnLab: true, siteId: labSiteId });
        });
      });
      document.querySelectorAll("[data-pk-star-use]").forEach(b => {
        b.addEventListener("click", async () => {
          const id = Number(b.getAttribute("data-pk-star-use"));
          b.disabled = true;
          try {
            await api("/api/adlib/favorites/save", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ site_id: labSiteId, id, folder: STATE.adlibLastFavFolder || "默认收藏" }),
            });
            await loadAdlibFavorites({ siteId: labSiteId, includeUnstarred: false, limit: 150 });
            closeModal();
            await stageFavoriteToCreativeLab(id, { stayOnLab: true, siteId: labSiteId });
          } catch (err) {
            b.disabled = false;
            toast("收藏失败：" + err.message);
          }
        });
      });
    };

    renderPickerBody();
  }

  function _restoreAdlibScrollPosition(subview) {
    const pending = STATE.adlibPendingScrollRestore;
    if (!pending || pending.subview !== subview) return;
    STATE.adlibPendingScrollRestore = null;
    const savedY = Math.max(0, Number(pending.scrollY || 0));
    const adId = String(pending.adId || "").trim();
    const doRestore = (highlight) => {
      const card = adId ? document.querySelector(`[data-adlib-card-id="${CSS.escape(adId)}"]`) : null;
      if (savedY > 0) {
        window.scrollTo({ top: savedY, behavior: "instant" });
      }
      if (card) {
        const rect = card.getBoundingClientRect();
        const inView = rect.top >= 40 && rect.bottom <= (window.innerHeight - 20);
        if (!inView || savedY <= 0) {
          card.scrollIntoView({ block: "center", behavior: "instant" });
        }
        if (highlight) {
          const prevShadow = card.style.boxShadow;
          card.style.boxShadow = "0 0 0 2px var(--signal-brand, #2563eb)";
          setTimeout(() => {
            if (card.isConnected) card.style.boxShadow = prevShadow;
          }, 1500);
        }
      }
    };
    requestAnimationFrame(() => {
      doRestore(true);
      setTimeout(() => doRestore(false), 120);
    });
  }

  function openAdlib8DPenetration(adId, seedAd = null) {
    const cleanId = String(adId || "").trim();
    if (!cleanId) return;
    if (STATE.adlibSubview !== "pen8d") {
      const fromSub = STATE.adlibSubview || "search";
      STATE.adlibReturnSubview = fromSub;
      if (!STATE.adlibScrollBySubview) STATE.adlibScrollBySubview = {};
      STATE.adlibScrollBySubview[fromSub] = window.scrollY || document.documentElement.scrollTop || 0;
      STATE.adlibLastClickedAdId = cleanId;
    }
    STATE.adlibActiveAdId = cleanId;
    STATE.adlibActiveAdSeed = seedAd || (STATE.adlibAds || []).find(x => String(x.id) === cleanId) || null;
    STATE.adlibSubview = "pen8d";
    try {
      history.replaceState(null, "", `#/ad/${encodeURIComponent(cleanId)}`);
    } catch {}
    renderAdminAdLibrary();
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  function openSkillMonitoringReportModal(report) {
    if (!report) {
      toast("暂无对比数据，请先执行一次检索");
      return;
    }
    const cs = report.collection_settings || {};
    const sc = report.summary_counts || {};
    const changes = report.what_changed || [];
    const patterns = report.creative_patterns || [];
    const limits = report.limits_and_review_flags || [];

    const html = `
      <div style="display:flex; flex-direction:column; gap:14px;">
        <div class="recessed-box small" style="line-height:1.65;">
          <div><strong>1. 采集设置与样本范围声明（Collection Settings）</strong></div>
          <div>检索模式：<span class="mono">${esc(cs.mode || "-")}</span> · 国家/地区：<span class="mono">${esc(cs.country || "US")}</span> · 状态：<span class="mono">${esc(cs.status || "ACTIVE")}</span> · 媒体：<span class="mono">${esc(cs.media_type || "ALL")}</span> · 当前样本数：<strong>${cs.current_count ?? 0}</strong> 条</div>
          <div class="muted">样本边界声明：${esc(cs.sample_assumption_cn || "")}</div>
          ${report.has_prior_baseline
            ? `<div style="color:#166534; font-weight:600;">已对比历史基线 <span class="mono">${esc(report.prior_baseline_id)}</span>（保存于 ${esc((report.prior_created_at || "").slice(0, 19).replace("T", " "))} · 基线样本 ${report.prior_count} 条）</div>`
            : `<div style="color:#92400e; font-weight:600;">当前检索条件尚无历史基线记录。点击页面上方【📌 存为监控基线】后，下次同参数检索将自动输出增量可见变动对比！</div>`
          }
        </div>

        <div class="stage-box" style="padding:12px;">
          <div class="row-between" style="flex-wrap:wrap; gap:6px; margin-bottom:8px;">
            <strong>2. 可见创意变动明细（What Changed）</strong>
            <div class="chip-row small">
              <span class="pill-ok">新增公开广告 ${sc.new_public_ad ?? 0}</span>
              <span class="pill-warn">可见要素变更 ${sc.creative_modified ?? 0}</span>
              <span class="pill-tag">本次未出现/已停 ${sc.inactive_or_absent ?? 0}</span>
              <span class="muted">无显著变化 ${sc.unchanged ?? 0}</span>
            </div>
          </div>
          ${changes.length ? `
            <div class="table-wrap" style="max-height:280px; overflow-y:auto;">
              <table class="data-table">
                <thead><tr><th>广告编号</th><th>广告主主页</th><th>变动分类</th><th>可见事实描述</th><th>公开源链接</th></tr></thead>
                <tbody>
                  ${changes.map(c => `
                    <tr>
                      <td class="mono small"><button type="button" class="lumi-btn lumi-btn--small" data-modal-jump-8d="${esc(c.ad_archive_id)}">#${esc(c.ad_archive_id)}</button></td>
                      <td class="small"><strong>${esc(c.page_name || "-")}</strong></td>
                      <td><span class="${c.change_type === "new_public_ad" ? "pill-ok" : (c.change_type === "creative_modified" ? "pill-warn" : "pill-tag")}">${esc(c.change_badge_cn || c.change_type)}</span></td>
                      <td class="small">${esc(c.visible_change || "")}</td>
                      <td class="small"><a href="${esc(c.source_url)}" target="_blank" rel="noopener">原帖 ↗</a></td>
                    </tr>
                  `).join("")}
                </tbody>
              </table>
            </div>
          ` : `<div class="small muted">${report.has_prior_baseline ? "与上次基线相比，当前样本未检出可见创意或状态变动。" : "保存首次监控基线后，此处自动列出新增广告、改文案/换按钮/换落地页及本次未出现项。"}</div>`}
        </div>

        <div class="stage-box" style="padding:12px;">
          <strong>3. 跨样本创意主题归纳（Creative Patterns）</strong>
          <div style="display:flex; flex-direction:column; gap:6px; margin-top:8px;">
            ${patterns.length ? patterns.map(p => `
              <div class="recessed-box small">
                <div class="row-between">
                  <strong>${esc(p.theme_cn)}（命中 ${p.count} 条）</strong>
                  <span class="${p.count >= 2 ? "pill-ok" : "pill-tag"}">${esc(p.observation_tier_cn)}</span>
                </div>
                <div class="muted">关联公开样本：${(p.examples || []).map(ex => `<a href="${esc(ex.source_url)}" target="_blank" rel="noopener" class="mono">${esc(ex.page_name || ex.ad_archive_id)} (#${esc(ex.ad_archive_id)})</a>`).join(" · ")}</div>
              </div>
            `).join("") : `<div class="small muted">当前样本较少，暂无明显重复出现的主题模式。</div>`}
          </div>
        </div>

        <div class="recessed-box small" style="border-left:3px solid #f59e0b;">
          <strong>4. 公开数据证明边界与人工复核标记（Limits & Review Flags）</strong>
          <ul style="margin:6px 0 0 18px; padding:0; line-height:1.65;">
            ${limits.map(l => `<li>${esc(l)}</li>`).join("")}
          </ul>
        </div>
      </div>
    `;
    openModal("📊 公开广告资料库监控变动报告（meta-ad-library-monitoring）", html);
    document.getElementById("modal-body")?.querySelectorAll("[data-modal-jump-8d]").forEach(b => {
      b.addEventListener("click", () => {
        closeModal();
        openAdlib8DPenetration(b.getAttribute("data-modal-jump-8d"));
      });
    });
  }

  function openExportCopyForAiModal(filteredAds) {
    if (!filteredAds.length) {
      toast("当前无可导出的公开广告列表");
      return;
    }
    const buildExportStr = (fmt, list, transcriptsMap = {}) => {
      if (fmt === "jsonl") {
        return list.map(a => JSON.stringify({
          ad_archive_id: a.id,
          page_name: a.page,
          running_days: a.days,
          variants: a.variants,
          media_type: a.type,
          cta: a.cta,
          destination_host: a.host,
          headline: a.title,
          primary_text: a.body,
          transcript: transcriptsMap[a.id] || undefined,
          source_url: adlibCitationUrl(a),
        })).join("\n");
      }
      if (fmt === "txt") {
        return list.map((a, idx) => [
          `=== [${idx + 1}] ${a.page || "未知主页"} | 存活 ${a.days} 天 | 变体 ${a.variants} | #${a.id} ===`,
          `承接: ${a.destLabel || a.dest} (${a.host || "-"}) | 按钮: ${a.cta || "-"}`,
          a.title ? `标题: ${a.title}` : "",
          `正文:\n${a.body || "(无正文)"}`,
          transcriptsMap[a.id] ? `视频口播稿:\n${transcriptsMap[a.id]}` : "",
          `公开链接: ${adlibCitationUrl(a)}`,
        ].filter(Boolean).join("\n")).join("\n\n");
      }
      const header = [
        `# 公开同行广告样本整理（共 ${list.length} 条 · 采集地区 ${STATE.adlibCountry}）`,
        `> 说明：以下为公开广告资料库可见文案与承接结构，仅供归纳行业钩子与卖点参考，严禁逐字照搬。`,
        "",
      ].join("\n");
      const blocks = list.map((a, idx) => [
        `## ${idx + 1}. ${a.page || "未知主页"}（存活 ${a.days} 天 · 同素材 ${a.variants} 组 · \`#${a.id}\`）`,
        `- **媒体与去向**：${a.type === "video" ? "视频" : "图片/轮播"} · ${a.destLabel || a.dest}（\`${a.host || "-"}\`） · 按钮 \`${a.cta || "-"}\``,
        a.title ? `- **卡片标题**：${a.title}` : "",
        `- **公开源链接**：${adlibCitationUrl(a)}`,
        `- **正文文案**：\n\`\`\`text\n${a.body || "(无正文)"}\n\`\`\``,
        transcriptsMap[a.id] ? `- **视频口播逐字稿**：\n\`\`\`text\n${transcriptsMap[a.id]}\n\`\`\`` : "",
      ].filter(Boolean).join("\n"));
      return header + blocks.join("\n\n");
    };

    const transcriptsCache = {};
    let curFmt = "md";
    openModal(`📝 批量导出同行文案喂给 AI 分析（当前筛选 ${filteredAds.length} 条）`, `
      <div style="display:flex; flex-direction:column; gap:10px;">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div class="chip-row">
            <button type="button" class="lumi-chip is-active" data-exp-fmt="md">Markdown（推荐喂给 AI）</button>
            <button type="button" class="lumi-chip" data-exp-fmt="txt">纯文本 TXT</button>
            <button type="button" class="lumi-chip" data-exp-fmt="jsonl">JSONL 结构化</button>
          </div>
          <div class="chip-row">
            <button type="button" id="btn-exp-pull-tr" class="lumi-btn lumi-btn--tonal lumi-btn--small">🎙 补拉前 6 条视频口播逐字稿</button>
            <button type="button" id="btn-exp-copy" class="lumi-btn lumi-btn--accent lumi-btn--small">📋 一键复制全部</button>
            <button type="button" id="btn-exp-dl" class="lumi-btn lumi-btn--small">💾 下载文件</button>
          </div>
        </div>
        <textarea id="txt-adlib-export-preview" class="input mono small" rows="16" readonly></textarea>
      </div>
    `);
    const mBody = document.getElementById("modal-body");
    const txtArea = document.getElementById("txt-adlib-export-preview");
    const refreshText = () => {
      if (txtArea) txtArea.value = buildExportStr(curFmt, filteredAds, transcriptsCache);
    };
    refreshText();

    mBody?.querySelectorAll("[data-exp-fmt]").forEach(b => {
      b.addEventListener("click", () => {
        curFmt = b.dataset.expFmt;
        mBody.querySelectorAll("[data-exp-fmt]").forEach(x => x.classList.toggle("is-active", x === b));
        refreshText();
      });
    });
    document.getElementById("btn-exp-copy")?.addEventListener("click", () => copyText(txtArea.value));
    document.getElementById("btn-exp-dl")?.addEventListener("click", () => {
      const ext = curFmt === "jsonl" ? "jsonl" : (curFmt === "txt" ? "txt" : "md");
      const blob = new Blob([txtArea.value], { type: "text/plain;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `adlib_copy_${STATE.adlibCountry}_${Date.now()}.${ext}`;
      a.click();
    });
    document.getElementById("btn-exp-pull-tr")?.addEventListener("click", async e => {
      const btn = e.currentTarget;
      const vidAds = filteredAds.filter(a => a.type === "video" || a.video).slice(0, 6);
      if (!vidAds.length) {
        toast("当前列表中没有视频广告");
        return;
      }
      await withAiLoading(btn, { label: "提取口播稿中", stages: [`正在并发提取 ${vidAds.length} 条视频口播逐字稿…`] }, async () => {
        await Promise.all(vidAds.map(async v => {
          try {
            const tr = await api(`/api/adlib/transcript?id=${encodeURIComponent(v.id)}`);
            if (tr?.text) transcriptsCache[v.id] = tr.text;
          } catch {}
        }));
        refreshText();
        toast("✅ 已合并视频口播逐字稿");
      });
    });
  }

  function renderAudienceBarsHtml(audObj, sourceNoteCn = "") {
    if (!audObj || !audObj.eu) {
      return `<div class="small muted">该条美区商业广告未公开披露受众年龄与性别分布（Meta 仅对欧盟与英国法律辖区强制公开广告触达人口画像）。</div>`;
    }
    const g = audObj.byGender || { male: 0, female: 0, unknown: 0 };
    const gSum = Math.max(1, (g.male || 0) + (g.female || 0) + (g.unknown || 0));
    const mPct = Math.round(((g.male || 0) / gSum) * 100);
    const fPct = Math.round(((g.female || 0) / gSum) * 100);
    const agMap = audObj.byAgeGender || {};
    const ageKeys = ["18-24", "25-34", "35-44", "45-54", "55-64", "65+"].filter(k => agMap[k]);
    let maxRow = 1;
    ageKeys.forEach(k => {
      maxRow = Math.max(maxRow, (agMap[k].male || 0) + (agMap[k].female || 0));
    });

    return `
      <div style="display:flex; flex-direction:column; gap:10px;">
        ${sourceNoteCn ? `<div class="recessed-box small" style="background:#eff6ff; border-color:#bfdbfe; color:#1e3a8a;">${esc(sourceNoteCn)}</div>` : ""}
        <div class="pen8d-kv-grid">
          <div class="pen8d-kv-cell"><div class="k">英欧公开触达人数</div><div class="v mono">${audObj.euReach ? audObj.euReach.toLocaleString() : "-"}</div></div>
          <div class="pen8d-kv-cell"><div class="k">性别占比（男 / 女）</div><div class="v"><span style="color:#2563eb;">男 ${mPct}%</span> · <span style="color:#db2777;">女 ${fPct}%</span></div></div>
          <div class="pen8d-kv-cell"><div class="k">设定年龄区间</div><div class="v mono">${audObj.ageMin || 18} - ${audObj.ageMax || "65+"}</div></div>
          <div class="pen8d-kv-cell"><div class="k">出资主体 (Payer)</div><div class="v">${esc(audObj.payer || "未披露")}</div></div>
        </div>
        ${ageKeys.length ? `
          <div class="recessed-box">
            <div class="small muted" style="margin-bottom:6px;">年龄 × 性别触达结构（蓝色=男性 · 粉色=女性）</div>
            ${ageKeys.map(k => {
              const m = agMap[k].male || 0;
              const f = agMap[k].female || 0;
              const tot = m + f;
              const mw = Math.round((m / maxRow) * 100);
              const fw = Math.round((f / maxRow) * 100);
              const rowPct = Math.round((tot / gSum) * 100);
              return `
                <div class="pen8d-age-row">
                  <span class="mono">${esc(k)}</span>
                  <div class="pen8d-bar-track">
                    <div class="pen8d-bar-m" style="width:${mw}%" title="男 ${m}"></div>
                    <div class="pen8d-bar-f" style="width:${fw}%" title="女 ${f}"></div>
                  </div>
                  <span class="mono muted" style="text-align:right;">${rowPct}%</span>
                </div>
              `;
            }).join("")}
          </div>
        ` : ""}
      </div>
    `;
  }

  function renderAdlib8DPenetrationView(hostEl) {
    const adId = STATE.adlibActiveAdId;
    const seed = STATE.adlibActiveAdSeed;
    const token = ++_pen8dToken;

    if (!adId) {
      const quickAds = (STATE.adlibAds || []).slice(0, 8);
      hostEl.innerHTML = `
        <div class="stage-box" style="max-width:780px; margin:0 auto;">
          <h3 class="sub-title" style="margin-top:0;">📊 单条广告 8 维深度穿透</h3>
          <div class="small muted" style="margin-bottom:10px;">直接粘贴 Facebook 公开广告资料库编号（如 <code>1390366949857075</code>）或原帖链接，或从下方最近检索到的广告点选一条立刻穿透：</div>
          <form id="form-pen8d-direct" style="display:flex; gap:8px; flex-wrap:wrap;">
            <input id="inp-pen8d-direct-id" class="input mono" style="flex:1; min-width:260px;" placeholder="输入公开广告编号（10~22位数字）或粘贴公开广告原帖链接" required>
            <button type="submit" class="lumi-btn lumi-btn--accent">📊 立即 8 维穿透</button>
          </form>
          ${quickAds.length ? `
            <div class="recessed-box" style="margin-top:14px;">
              <div class="small muted" style="margin-bottom:6px;">快速从当前检索列表选一条穿透：</div>
              <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
                ${quickAds.map(a => `<button type="button" class="lumi-chip" data-quick-pen-id="${esc(a.id)}">${esc((a.page || "未知主页").slice(0, 20))} · #${esc(String(a.id).slice(-6))} (${a.days || 1}天)</button>`).join("")}
              </div>
            </div>
          ` : ""}
        </div>
      `;
      document.getElementById("form-pen8d-direct")?.addEventListener("submit", e => {
        e.preventDefault();
        const raw = document.getElementById("inp-pen8d-direct-id")?.value.trim() || "";
        const m = raw.match(/[?&]id=(\d{8,22})/) || raw.match(/(\d{8,22})/);
        if (!m) return toast("请输入有效的公开广告资料库编号（纯数字）或包含 ?id= 的原帖链接");
        openAdlib8DPenetration(m[1]);
      });
      hostEl.querySelectorAll("[data-quick-pen-id]").forEach(b => {
        b.addEventListener("click", () => {
          const id = b.getAttribute("data-quick-pen-id");
          const hit = (STATE.adlibAds || []).find(x => String(x.id) === String(id)) || null;
          openAdlib8DPenetration(id, hit);
        });
      });
      return;
    }

    const skel = (lines = 3) => `
      <div class="ai-skeleton-card">
        ${Array.from({ length: lines }).map((_, i) => `<div class="ai-skeleton-line ${i === 0 ? "w-40" : (i === lines - 1 ? "w-65" : "w-95")}"></div>`).join("")}
      </div>
    `;

    hostEl.innerHTML = `
      <div class="stage-box" style="margin-bottom:14px;">
        <div class="row-between" style="flex-wrap:wrap; gap:10px;">
          <div class="chip-row">
            <button type="button" id="btn-pen8d-back" class="lumi-btn lumi-btn--small">${STATE.adlibReturnSubview === "vault" ? "← 返回收藏夹" : (STATE.adlibReturnSubview === "advertisers" ? "← 返回品牌主页" : "← 返回检索列表")}</button>
            <span class="section-title" style="margin:0;">📊 单条广告 8 维深度穿透</span>
            <span class="pill-tag mono">#${esc(adId)}</span>
            <button type="button" class="lumi-btn lumi-btn--small" id="btn-pen8d-copy-id">复制编号</button>
            <a href="${esc(adlibCitationUrl(seed || { id: adId }))}" target="_blank" rel="noopener" class="lumi-btn lumi-btn--small">官网原帖 ↗</a>
          </div>
          <div class="chip-row">
            <button type="button" id="btn-pen8d-force-refresh" class="lumi-btn lumi-btn--small">🔄 强制重抓刷新</button>
            <button type="button" id="btn-pen8d-to-lab" class="lumi-btn lumi-btn--tonal lumi-btn--small">🔬 送去解析改优</button>
            ${(() => {
              const penFav = getExternalAdFavoriteInfo(adId);
              return `<button type="button" id="btn-pen8d-to-kb" class="lumi-btn ${penFav ? "btn-fav-active" : "lumi-btn--accent"} lumi-btn--small">${penFav ? `★ 已收藏 · ${esc(penFav.folder || "默认收藏")}` : "⭐ 收藏到收藏夹"}</button>`;
            })()}
          </div>
        </div>
      </div>

      <div class="pen8d-layout">
        <aside class="pen8d-sidenav">
          <div class="small muted" style="padding:4px 8px; font-weight:700;">单条深度分析</div>
          <button type="button" class="pen8d-nav-item" data-pen-nav="sec-pen-overview">① 📋 概览与存活复检</button>
          <button type="button" class="pen8d-nav-item" data-pen-nav="sec-pen-creative">② 🎬 素材1:1原貌与卡片</button>
          <button type="button" class="pen8d-nav-item" data-pen-nav="sec-pen-page">③ 🏠 广告主FB主页摸底</button>
          <button type="button" class="pen8d-nav-item" data-pen-nav="sec-pen-site">④ 🌐 独立站零额度侦察</button>
          <button type="button" class="pen8d-nav-item" data-pen-nav="sec-pen-audience">⑤ 👥 受众与英欧借镜</button>
          <button type="button" class="pen8d-nav-item" data-pen-nav="sec-pen-landing">⑥ 🛒 美国规格价与长截图</button>
          <button type="button" class="pen8d-nav-item" data-pen-nav="sec-pen-matrix">⑦ 🏢 该广告主在美全盘</button>
          <button type="button" class="pen8d-nav-item" data-pen-nav="sec-pen-transcript">⑧ 📝 视频口播逐字稿</button>
        </aside>

        <div class="pen8d-main">
          <section id="sec-pen-overview" class="stage-box"><div class="sub-title">① 📋 概览与实时状态复检</div><div id="body-pen-overview">${skel(3)}</div></section>
          <section id="sec-pen-creative" class="stage-box"><div class="sub-title">② 🎬 广告素材 1:1 原貌与多卡片拆解</div><div id="body-pen-creative">${skel(4)}</div></section>
          <section id="sec-pen-page" class="stage-box"><div class="sub-title">③ 🏠 广告主 Facebook 主页公开资料</div><div id="body-pen-page">${skel(3)}</div></section>
          <section id="sec-pen-site" class="stage-box"><div class="sub-title">④ 🌐 独立站零额度侦察（联系方式 · Tranco全球排名 · RDAP域名年龄）</div><div id="body-pen-site">${skel(3)}</div></section>
          <section id="sec-pen-audience" class="stage-box"><div class="sub-title">⑤ 👥 受众分析（含同广告主英国透明度借镜）</div><div id="body-pen-audience">${skel(3)}</div></section>
          <section id="sec-pen-landing" class="stage-box"><div class="sub-title">⑥ 🛒 落地页美国本土规格价 + 1440px 去弹窗桌面整页长截图</div><div id="body-pen-landing">${skel(4)}</div></section>
          <section id="sec-pen-matrix" class="stage-box"><div class="sub-title">⑦ 🏢 该广告主在美全盘在投矩阵（点击任意卡片无缝切换穿透）</div><div id="body-pen-matrix">${skel(4)}</div></section>
          <section id="sec-pen-transcript" class="stage-box"><div class="sub-title">⑧ 📝 视频口播英文逐字稿</div><div id="body-pen-transcript">${skel(2)}</div></section>
        </div>
      </div>
    `;

    let liveAd = seed ? { ...seed } : null;

    document.getElementById("btn-pen8d-back")?.addEventListener("click", () => {
      const targetSub = STATE.adlibReturnSubview || "search";
      STATE.adlibPendingScrollRestore = {
        subview: targetSub,
        scrollY: (STATE.adlibScrollBySubview && STATE.adlibScrollBySubview[targetSub]) || 0,
        adId: STATE.adlibLastClickedAdId || "",
      };
      STATE.adlibSubview = targetSub;
      try { history.replaceState(null, "", "#"); } catch {}
      renderAdminAdLibrary();
    });
    document.getElementById("btn-pen8d-copy-id")?.addEventListener("click", () => copyText(adId));
    hostEl.querySelectorAll("[data-pen-nav]").forEach(b => {
      b.addEventListener("click", () => {
        document.getElementById(b.dataset.penNav)?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });
    document.getElementById("btn-pen8d-to-lab")?.addEventListener("click", e => {
      if (!liveAd) return toast("正在拉取广告详情，请稍候 1 秒");
      const chosenSid = document.getElementById("sel-pen-cross-site")?.value || STATE.adlibCrossSiteId || "";
      sendExternalAdToCreativeLab(e.currentTarget, liveAd, chosenSid);
    });
    document.getElementById("btn-pen8d-to-kb")?.addEventListener("click", () => {
      if (!liveAd) return toast("正在拉取广告详情，请稍候 1 秒");
      openSaveFavoriteModal({
        ad: liveAd,
        onSaved: () => {
          const b = document.getElementById("btn-pen8d-to-kb");
          const nf = getExternalAdFavoriteInfo(adId);
          if (b) {
            b.className = `lumi-btn ${nf ? "btn-fav-active" : "lumi-btn--accent"} lumi-btn--small`;
            b.textContent = nf ? `★ 已收藏 · ${nf.folder || "默认收藏"}` : "⭐ 收藏到收藏夹";
          }
          const subBtn = document.querySelector('[data-adlib-sub="vault"]');
          if (subBtn) subBtn.textContent = `⭐ 收藏夹 (${STATE.adlibFavorites?.favorites_count ?? 0})`;
        },
      });
    });

    const hydrateAll8Dimensions = async (forceRefresh = false) => {
      const rf = forceRefresh ? "&refresh=1" : "";
      try {
        const detail = await api(`/api/adlib/detail?id=${encodeURIComponent(adId)}${rf}`);
        if (token !== _pen8dToken) return;
        if (detail.credits_remaining != null && STATE.user?.role === "ADMIN") {
          STATE.adlibCreditsRemaining = detail.credits_remaining;
        }
        const ad = detail.ad || seed || { id: adId, page: "未找到公开快照", days: 0, variants: 1, images: [], cards: [] };
        liveAd = ad;
        const st = detail.status || {};

        // 1. Overview
        const ovEl = document.getElementById("body-pen-overview");
        if (ovEl) {
          const stBadge = st.notFound
            ? `<span class="pill-err">公开库未检出</span>`
            : (st.takenDown ? `<span class="pill-err">已被平台下架</span>` : (st.active !== false ? `<span class="pill-ok">● 实时复检：在投中</span>` : `<span class="pill-warn">已停止投放 (${esc(st.end || ad.end || "-")})</span>`));
          ovEl.innerHTML = `
            <div style="display:flex; flex-direction:column; gap:10px; margin-top:8px;">
              <div class="row-between" style="flex-wrap:wrap; gap:8px;">
                <div class="chip-row">
                  ${ad.avatar ? `<img src="${esc(adlibMediaUrl(ad.avatar))}" class="adlib-avatar">` : ""}
                  <div>
                    <div style="font-size:15px; font-weight:700;">${esc(ad.page || "未知主页")}${ad.pageVerified && ad.pageVerified !== "NONE" ? ' <span class="pill-ok">蓝标认证</span>' : ""}</div>
                    <div class="small muted mono">Page ID: ${esc(ad.pageId || "-")} · 主页分类: ${esc(ad.pageCat || "-")} · 主页赞数: ${ad.pageLikes ? ad.pageLikes.toLocaleString() : "-"}</div>
                  </div>
                </div>
                ${stBadge}
              </div>
              <div class="pen8d-kv-grid">
                <div class="pen8d-kv-cell"><div class="k">连续投放时长</div><div class="v">${ad.days || 1} 天（${esc(ad.start || "-")} 起）</div></div>
                <div class="pen8d-kv-cell"><div class="k">同素材并行变体</div><div class="v">${ad.variants || 1} 组</div></div>
                <div class="pen8d-kv-cell"><div class="k">媒体版式</div><div class="v">${esc(ad.format || ad.type || "-")}</div></div>
                <div class="pen8d-kv-cell"><div class="k">行动号召按钮 (CTA)</div><div class="v">${esc(ad.cta || "无按钮")}</div></div>
                <div class="pen8d-kv-cell"><div class="k">转化承接去向</div><div class="v">${esc(ad.destLabel || ad.dest || "-")}</div></div>
                <div class="pen8d-kv-cell"><div class="k">发布版位平台</div><div class="v">${esc((ad.platforms || []).join(" / ") || "Facebook / Instagram")}</div></div>
              </div>
              ${ad.link ? `<div class="recessed-box small"><span class="muted">目标落地页 URL：</span><a href="${esc(ad.link)}" target="_blank" rel="noopener" class="mono" style="word-break:break-all;">${esc(ad.link)}</a></div>` : ""}
              <div class="small muted">公开数据声明：仅展示公开广告资料库可核验字段，不代表该广告实际花费、受众定向精准度或盈亏表现。</div>
            </div>
          `;
        }

        // 2. 1:1 Creative Card + Multi-Card Carousel
        const crEl = document.getElementById("body-pen-creative");
        if (crEl) {
          const primaryImg = (ad.images && ad.images[0]) || ad.poster || "";
          const dlTarget = ad.video || primaryImg;
          crEl.innerHTML = `
            <div class="split-grid" style="margin-top:8px; align-items:start;">
              <div class="pen8d-fb-mock">
                <div class="adlib-card-head">
                  ${ad.avatar ? `<img src="${esc(adlibMediaUrl(ad.avatar))}" class="adlib-avatar">` : `<div class="adlib-avatar"></div>`}
                  <div style="min-width:0; flex:1;">
                    <div style="font-weight:700; font-size:13.5px;">${esc(ad.page || "Advertiser")}</div>
                    <div class="small muted">Sponsored · 公开资料库原貌</div>
                  </div>
                </div>
                <div style="padding:10px 12px; font-size:13px; line-height:1.58; white-space:pre-wrap; word-break:break-word;">${esc(ad.body || "(无正文文案)")}</div>
                <div style="background:#0f172a; max-height:440px; display:flex; align-items:center; justify-content:center; overflow:hidden;">
                  ${ad.video
                    ? `<video controls preload="metadata" poster="${esc(adlibMediaUrl(ad.poster || primaryImg))}" src="${esc(adlibMediaUrl(ad.video))}" style="width:100%; max-height:440px;"></video>`
                    : (primaryImg ? `<img src="${esc(adlibMediaUrl(primaryImg))}" style="width:100%; max-height:440px; object-fit:contain;">` : `<div class="muted small" style="padding:36px;">暂无可用媒体预览</div>`)}
                </div>
                <div style="padding:10px 12px; background:#f8fafc; border-top:1px solid #e2e8f0; display:flex; align-items:center; justify-content:space-between; gap:10px;">
                  <div style="min-width:0;">
                    <div class="small muted mono" style="text-transform:uppercase;">${esc(ad.domain || ad.host || "")}</div>
                    <div style="font-weight:700; font-size:13.5px;">${esc(ad.title || "")}</div>
                    ${ad.linkDesc ? `<div class="small muted">${esc(ad.linkDesc)}</div>` : ""}
                  </div>
                  ${ad.cta ? `<span class="lumi-btn lumi-btn--small" style="pointer-events:none; flex-shrink:0;">${esc(ad.cta)}</span>` : ""}
                </div>
              </div>

              <div style="display:flex; flex-direction:column; gap:10px;">
                <div class="chip-row">
                  ${dlTarget ? `<a class="lumi-btn lumi-btn--accent lumi-btn--small" href="${esc(adlibMediaUrl(dlTarget, true, `${ad.page || "ad"}_${adId}`))}">⬇ 下载原始高清${ad.video ? "视频 (.mp4)" : "大图"}</a>` : ""}
                  <button type="button" class="lumi-btn lumi-btn--small" id="btn-pen8d-copy-fulltext">📋 复制整套标题+正文</button>
                </div>
                ${(ad.cards && ad.cards.length > 1) ? `
                  <div class="recessed-box">
                    <div style="font-weight:700; font-size:13px; margin-bottom:6px;">轮播 / 动态多卡片拆解（共 ${ad.cards.length} 张子卡）</div>
                    <div style="display:grid; grid-template-columns:repeat(auto-fill, minmax(175px, 1fr)); gap:8px;">
                      ${ad.cards.map((c, idx) => `
                        <div style="border:1px solid #e2e8f0; border-radius:8px; background:#fff; padding:7px; display:flex; flex-direction:column; gap:5px;">
                          ${c.image || c.poster ? `<img src="${esc(adlibMediaUrl(c.image || c.poster))}" style="width:100%; height:115px; object-fit:cover; border-radius:6px;">` : ""}
                          <div class="small"><strong>#${idx + 1} ${esc(c.title || "")}</strong></div>
                          <div class="small muted" style="font-size:11.5px;">${esc((c.body || c.desc || "").slice(0, 90))}</div>
                          ${c.link ? `<a href="${esc(c.link)}" target="_blank" rel="noopener" class="small mono">子卡链接 ↗</a>` : ""}
                        </div>
                      `).join("")}
                    </div>
                  </div>
                ` : `<div class="recessed-box small muted">单卡创意结构（无额外轮播子卡）。可直接点击上方【🔬 送入审图实验室改图】拆解构图与合规卖点。</div>`}
              </div>
            </div>
          `;
          document.getElementById("btn-pen8d-copy-fulltext")?.addEventListener("click", () => {
            copyText(`Headline: ${ad.title || ""}\nPrimary Text:\n${ad.body || ""}\nCTA: ${ad.cta || ""}\nLink: ${ad.link || ""}`);
          });
        }

        // 5. Audience + UK Reference Fallback
        const audEl = document.getElementById("body-pen-audience");
        if (detail.eu) {
          if (audEl) audEl.innerHTML = `<div style="margin-top:8px;">${renderAudienceBarsHtml(detail)}</div>`;
        } else if (ad.pageId) {
          api(`/api/adlib/ukref?pageId=${encodeURIComponent(ad.pageId)}${rf}`).then(uk => {
            if (token !== _pen8dToken || !audEl) return;
            if (uk?.ukAdCount > 0 && uk.agg?.reach > 0) {
              audEl.innerHTML = `<div style="margin-top:8px;">${renderAudienceBarsHtml(
                {
                  eu: true,
                  euReach: uk.agg.reach,
                  byGender: uk.agg.byGender,
                  byAgeGender: uk.agg.byAgeGender,
                  ageMin: uk.agg.ageMin,
                  ageMax: uk.agg.ageMax,
                  payer: (uk.ads?.[0]?.payer) || "",
                },
                `本条美区广告未直接披露受众，系统已自动穿透该主页在英国 (GB) 投放的 ${uk.ukAdCount} 条同源广告公开透明度数据作为人群画像参考：`
              )}</div>`;
            } else {
              audEl.innerHTML = `<div class="small muted" style="margin-top:8px;">该条美区广告未公开受众明细，且该广告主当前在英国 (GB) 无在投广告可供透明度借镜。</div>`;
            }
          }).catch(() => {
            if (token === _pen8dToken && audEl) audEl.innerHTML = `<div class="small muted" style="margin-top:8px;">暂无公开受众披露数据。</div>`;
          });
        } else if (audEl) {
          audEl.innerHTML = `<div class="small muted" style="margin-top:8px;">暂无公开受众披露数据。</div>`;
        }

        // 3. FB Page Profile
        const pgEl = document.getElementById("body-pen-page");
        if (ad.pageUrl || ad.pageId) {
          api(`/api/adlib/page?url=${encodeURIComponent(ad.pageUrl || ad.pageId)}${rf}`).then(pg => {
            if (token !== _pen8dToken || !pgEl) return;
            pgEl.innerHTML = `
              <div style="display:flex; flex-direction:column; gap:10px; margin-top:8px;">
                <div class="pen8d-kv-grid">
                  <div class="pen8d-kv-cell"><div class="k">主页名称 / 类别</div><div class="v">${esc(pg.name || ad.page || "-")} · <span class="muted">${esc(pg.category || "-")}</span></div></div>
                  <div class="pen8d-kv-cell"><div class="k">粉丝数 / 点赞数</div><div class="v mono">${pg.followers != null ? Number(pg.followers).toLocaleString() : "-"} / ${pg.likes != null ? Number(pg.likes).toLocaleString() : "-"}</div></div>
                  <div class="pen8d-kv-cell"><div class="k">主页创建时间</div><div class="v mono">${esc(pg.created || "未公开")}</div></div>
                  <div class="pen8d-kv-cell"><div class="k">公开邮箱</div><div class="v mono">${esc(pg.email || "-")}</div></div>
                  <div class="pen8d-kv-cell"><div class="k">公开电话 / WhatsApp</div><div class="v mono">${esc(pg.phone || pg.whatsapp || "-")}</div></div>
                  <div class="pen8d-kv-cell"><div class="k">绑定官网</div><div class="v mono">${pg.website ? `<a href="${esc(pg.website.startsWith("http") ? pg.website : "https://" + pg.website)}" target="_blank" rel="noopener">${esc(pg.website)}</a>` : "-"}</div></div>
                </div>
                ${pg.intro ? `<div class="recessed-box small"><strong>主页简介：</strong>${esc(pg.intro)}</div>` : ""}
              </div>
            `;
          }).catch(e => {
            if (token === _pen8dToken && pgEl) pgEl.innerHTML = `<div class="small muted" style="margin-top:8px;">主页公开资料暂不可用（${esc(e.message)}）</div>`;
          });
        } else if (pgEl) {
          pgEl.innerHTML = `<div class="small muted" style="margin-top:8px;">该广告无关联公开主页链接。</div>`;
        }

        // 4 & 6. Independent Site Recon + US Storefront Price + 1440px Full-Page Screenshot
        const siteEl = document.getElementById("body-pen-site");
        const lpEl = document.getElementById("body-pen-landing");
        if (ad.link && ad.dest === "web") {
          api(`/api/adlib/site?url=${encodeURIComponent(ad.link)}${rf}`).then(sr => {
            if (token !== _pen8dToken || !siteEl) return;
            const m = sr.metrics || {};
            siteEl.innerHTML = `
              <div style="display:flex; flex-direction:column; gap:10px; margin-top:8px;">
                <div class="pen8d-kv-grid">
                  <div class="pen8d-kv-cell"><div class="k">独立站域名 / 建站系统</div><div class="v mono">${esc(sr.host || "-")} ${sr.platform ? `<span class="pill-tag">${esc(sr.platform)}</span>` : ""}</div></div>
                  <div class="pen8d-kv-cell"><div class="k">Tranco 全球百万站排名</div><div class="v mono">${m.rank ? `#${Number(m.rank).toLocaleString()}` : "百万名外 / 新站"}</div></div>
                  <div class="pen8d-kv-cell"><div class="k">RDAP 域名注册时间</div><div class="v mono">${esc(m.registered ? String(m.registered).slice(0, 10) : "未披露")}${m.registrar ? ` <span class="small muted">(${esc(m.registrar)})</span>` : ""}</div></div>
                  <div class="pen8d-kv-cell"><div class="k">站内提取邮箱</div><div class="v mono">${esc((sr.emails || []).join(", ") || "未检出")}</div></div>
                  <div class="pen8d-kv-cell"><div class="k">站内 WhatsApp / Telegram</div><div class="v mono">${esc([...(sr.whatsapp || []), ...(sr.telegram || [])].join(" · ") || "未检出")}</div></div>
                  <div class="pen8d-kv-cell"><div class="k">三方流量核验</div><div class="v"><a href="${esc(sr.similarwebUrl)}" target="_blank" rel="noopener">跳转 Similarweb ↗</a></div></div>
                </div>
                ${(sr.socials || []).length ? `<div class="recessed-box small"><strong>关联社媒矩阵：</strong>${sr.socials.map(s => `<a href="${esc(s)}" target="_blank" rel="noopener" class="mono">${esc(s)}</a>`).join(" · ")}</div>` : ""}
              </div>
            `;
          }).catch(e => {
            if (token === _pen8dToken && siteEl) siteEl.innerHTML = `<div class="small muted" style="margin-top:8px;">独立站侦察受阻（${esc(e.message)}）</div>`;
          });

          api(`/api/adlib/landing?url=${encodeURIComponent(ad.link)}${rf}`).then(lp => {
            if (token !== _pen8dToken || !lpEl) return;
            const prod = lp.product;
            const shotSrc = `/api/adlib/landing-shot?url=${encodeURIComponent(ad.link)}${rf}`;
            lpEl.innerHTML = `
              <div class="split-grid" style="margin-top:8px; align-items:start;">
                <div style="display:flex; flex-direction:column; gap:10px;">
                  <div class="pen8d-kv-grid">
                    <div class="pen8d-kv-cell"><div class="k">最终落地页状态</div><div class="v">HTTP ${lp.status || "-"} ${lp.platform ? `· <span class="pill-ok">${esc(lp.platform)}</span>` : ""}</div></div>
                    <div class="pen8d-kv-cell"><div class="k">美国本土定位售价 (USD)</div><div class="v mono" style="color:#dc2626; font-size:16px;">${prod?.price != null ? `${esc(prod.currency || "USD")} $${prod.price}` : "非单品页 / 询价制"}${prod?.compareAt ? ` <s class="muted small">$${prod.compareAt}</s>` : ""}</div></div>
                  </div>
                  <div class="recessed-box small">
                    <div><strong>页面标题：</strong>${esc(prod?.name || lp.title || "-")}</div>
                    ${lp.description ? `<div class="muted" style="margin-top:4px;">${esc(lp.description.slice(0, 220))}</div>` : ""}
                  </div>
                  ${(prod?.variants && prod.variants.length) ? `
                    <div class="table-wrap" style="max-height:240px; overflow-y:auto;">
                      <table class="data-table">
                        <thead><tr><th>规格变体 (Variant)</th><th>美区售价</th><th>划线原价</th></tr></thead>
                        <tbody>
                          ${prod.variants.map(v => `
                            <tr>
                              <td class="small"><strong>${esc(v.name)}</strong></td>
                              <td class="mono small">${v.price != null ? `$${v.price}` : "-"}</td>
                              <td class="mono small muted">${v.compareAt != null ? `$${v.compareAt}` : "-"}</td>
                            </tr>
                          `).join("")}
                        </tbody>
                      </table>
                    </div>
                  ` : ""}
                  ${(prod?.images && prod.images.length) ? `
                    <div style="display:flex; gap:6px; flex-wrap:wrap;">
                      ${prod.images.slice(0, 4).map(im => `<img src="${esc(adlibExtImgUrl(im))}" style="width:74px; height:74px; object-fit:cover; border-radius:8px; border:1px solid #e2e8f0;">`).join("")}
                    </div>
                  ` : ""}
                </div>

                <div style="display:flex; flex-direction:column; gap:8px;">
                  <div class="row-between">
                    <span class="small"><strong>🖥 1440px 桌面去弹窗整页滚动截图</strong></span>
                    <a href="${esc(shotSrc)}" target="_blank" rel="noopener" class="small">新窗口看原尺寸大图 ↗</a>
                  </div>
                  <div class="pen8d-shot-viewport" id="box-pen-shot">
                    <div style="padding:24px; color:#94a3b8; font-size:12.5px; text-align:center;" id="hint-pen-shot">正在调度本机无头 Chrome 访问目标站并自动清理弹窗截取整页长图（约需 5~9 秒）…</div>
                    <img src="${esc(shotSrc)}" alt="落地页整页长截图" onload="document.getElementById('hint-pen-shot')?.remove()" onerror="const h=document.getElementById('hint-pen-shot'); if(h) h.textContent='目标站点开启了强人机拦截或连接超时，无法生成整页截图。'; this.remove();">
                  </div>
                </div>
              </div>
            `;
          }).catch(e => {
            if (token === _pen8dToken && lpEl) lpEl.innerHTML = `<div class="small muted" style="margin-top:8px;">落地页解析受阻（${esc(e.message)}）</div>`;
          });
        } else {
          const msgNonWeb = `<div class="small muted" style="margin-top:8px;">本条广告为「${esc(ad.destLabel || "私信/平台承接")}」，无外部独立站落地页可供爬虫侦察与长截图。</div>`;
          if (siteEl) siteEl.innerHTML = msgNonWeb;
          if (lpEl) lpEl.innerHTML = msgNonWeb;
        }

        // 7. Company US Active Matrix
        const matEl = document.getElementById("body-pen-matrix");
        if (ad.pageId) {
          api(`/api/adlib/company?pageId=${encodeURIComponent(ad.pageId)}&country=US${rf}`).then(cm => {
            if (token !== _pen8dToken || !matEl) return;
            const cAds = cm.ads || [];
            const egCnt = cAds.filter(x => (x.days || 0) >= 30).length;
            const vidCnt = cAds.filter(x => x.type === "video" || x.video).length;
            matEl.innerHTML = `
              <div style="display:flex; flex-direction:column; gap:10px; margin-top:8px;">
                <div class="pen8d-kv-grid">
                  <div class="pen8d-kv-cell"><div class="k">当前在美在投样本</div><div class="v mono">${cAds.length} 条（总计约 ${cm.total ?? cAds.length}）</div></div>
                  <div class="pen8d-kv-cell"><div class="k">≥30天常青款数量</div><div class="v mono">${egCnt} 条</div></div>
                  <div class="pen8d-kv-cell"><div class="k">视频 / 图片结构</div><div class="v mono">视频 ${vidCnt} · 图文 ${cAds.length - vidCnt}</div></div>
                </div>
                ${cAds.length ? `
                  <div style="display:grid; grid-template-columns:repeat(auto-fill, minmax(215px, 1fr)); gap:10px;">
                    ${cAds.slice(0, 12).map(ca => {
                      const thumb = ca.poster || (ca.images && ca.images[0]) || "";
                      const isCur = String(ca.id) === String(adId);
                      return `
                        <div class="recessed-box" style="padding:8px; cursor:pointer; border:${isCur ? "2px solid #2563eb" : "1px solid #e2e8f0"};" data-switch-8d="${esc(ca.id)}">
                          <div style="aspect-ratio:16/10; background:#0f172a; border-radius:6px; overflow:hidden; margin-bottom:6px;">
                            ${thumb ? `<img src="${esc(adlibMediaUrl(thumb))}" style="width:100%; height:100%; object-fit:cover;" loading="lazy">` : ""}
                          </div>
                          <div class="row-between small">
                            <span class="pill-tag">存活 ${ca.days} 天</span>
                            <span class="mono muted">#${esc(String(ca.id).slice(-6))}</span>
                          </div>
                          <div class="small muted" style="font-size:11.5px; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;">${esc(ca.body || ca.title || "(无文案)")}</div>
                        </div>
                      `;
                    }).join("")}
                  </div>
                ` : `<div class="small muted">该主页当前在美国区暂无其他在投公开广告。</div>`}
              </div>
            `;
            matEl.querySelectorAll("[data-switch-8d]").forEach(card => {
              card.addEventListener("click", () => {
                const nextId = card.getAttribute("data-switch-8d");
                const found = cAds.find(x => String(x.id) === String(nextId));
                openAdlib8DPenetration(nextId, found || null);
              });
            });
          }).catch(e => {
            if (token === _pen8dToken && matEl) matEl.innerHTML = `<div class="small muted" style="margin-top:8px;">广告主全盘拉取失败（${esc(e.message)}）</div>`;
          });
        } else if (matEl) {
          matEl.innerHTML = `<div class="small muted" style="margin-top:8px;">缺少 Page ID，无法拉取该主页其他广告。</div>`;
        }

        // 8. Video Transcript
        const trEl = document.getElementById("body-pen-transcript");
        if (ad.video || ad.type === "video") {
          api(`/api/adlib/transcript?id=${encodeURIComponent(adId)}${rf}`).then(tr => {
            if (token !== _pen8dToken || !trEl) return;
            if (tr?.text) {
              trEl.innerHTML = `
                <div style="display:flex; flex-direction:column; gap:8px; margin-top:8px;">
                  <div class="row-between">
                    <span class="small muted">已提取视频英文口播原稿：</span>
                    <button type="button" class="lumi-btn lumi-btn--small" id="btn-copy-pen-tr">📋 复制逐字稿</button>
                  </div>
                  <div class="recessed-box small" style="white-space:pre-wrap; line-height:1.65;">${esc(tr.text)}</div>
                </div>
              `;
              document.getElementById("btn-copy-pen-tr")?.addEventListener("click", () => copyText(tr.text));
            } else {
              trEl.innerHTML = `<div class="small muted" style="margin-top:8px;">该视频为纯配乐或画面字幕演示，未检出语音口播轨道。</div>`;
            }
          }).catch(() => {
            if (token === _pen8dToken && trEl) trEl.innerHTML = `<div class="small muted" style="margin-top:8px;">未检出语音口播逐字稿。</div>`;
          });
        } else if (trEl) {
          trEl.innerHTML = `<div class="small muted" style="margin-top:8px;">当前广告为静态图片/轮播素材，无视频口播音轨。</div>`;
        }
      } catch (err) {
        if (token === _pen8dToken) {
          const ovEl = document.getElementById("body-pen-overview");
          if (ovEl) ovEl.innerHTML = `<div class="banner-err">单条穿透拉取失败：${esc(err.message)}</div>`;
        }
      }
    };

    document.getElementById("btn-pen8d-force-refresh")?.addEventListener("click", async e => {
      await withAiLoading(e.currentTarget, { label: "强制刷新 8 维数据", stages: ["正在绕过本地缓存重新穿透最新公开数据…"] }, async () => {
        await hydrateAll8Dimensions(true);
      });
    });

    hydrateAll8Dimensions(false);
  }

  function renderAdlibAdvertiserDirectory(hostEl) {
    const map = new Map();
    for (const a of (STATE.adlibAds || [])) {
      const key = a.pageId || a.page;
      if (!key) continue;
      if (!map.has(key)) {
        map.set(key, {
          key,
          pageId: a.pageId || "",
          pageName: a.page || "未知主页",
          pageUrl: a.pageUrl || "",
          avatar: a.avatar || "",
          sampleLink: a.dest === "web" ? a.link : "",
          host: a.dest === "web" ? a.host : "",
          adsCount: 0,
          maxDays: 0,
          sampleAdId: a.id,
        });
      }
      const item = map.get(key);
      item.adsCount += 1;
      item.maxDays = Math.max(item.maxDays, a.days || 0);
      if (!item.sampleLink && a.dest === "web" && a.link) {
        item.sampleLink = a.link;
        item.host = a.host;
      }
    }
    let rows = Array.from(map.values()).sort((a, b) => b.adsCount - a.adsCount || b.maxDays - a.maxDays);
    if (STATE.adlibAdvFilter === "has_contact") {
      rows = rows.filter(r => {
        const st = STATE.adlibAdvDir[r.key] || {};
        return st.email || st.phone || st.whatsapp || (st.siteEmails && st.siteEmails.length) || (st.siteWhatsapp && st.siteWhatsapp.length);
      });
    } else if (STATE.adlibAdvFilter === "shopify") {
      rows = rows.filter(r => (STATE.adlibAdvDir[r.key]?.platform || "").toLowerCase().includes("shopify"));
    }

    hostEl.innerHTML = `
      <div class="stage-box">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div>
            <h3 class="sub-title" style="margin:0;">🏢 当前搜索结果广告主名录（共聚合 ${map.size} 家同行主体）</h3>
            <div class="small muted">支持一键批量拉取 FB 主页公开联系方式，或 0 额度并发深挖独立站邮箱 / WhatsApp / Tranco 流量排名 / 域名建站时间。</div>
          </div>
          <div class="chip-row">
            <button type="button" id="btn-adv-batch-fb" class="lumi-btn lumi-btn--tonal lumi-btn--small">🏠 批量拉取 FB 主页资料</button>
            <button type="button" id="btn-adv-batch-site" class="lumi-btn lumi-btn--accent lumi-btn--small">🌐 批量零额度爬独立站联系方式+排名</button>
            <button type="button" id="btn-adv-export-csv" class="lumi-btn lumi-btn--small">📥 导出名录 CSV</button>
          </div>
        </div>

        <div class="chip-row" style="margin:10px 0;">
          <button type="button" class="lumi-chip ${!STATE.adlibAdvFilter ? "is-active" : ""}" data-adv-f="">全部 (${map.size})</button>
          <button type="button" class="lumi-chip ${STATE.adlibAdvFilter === "has_contact" ? "is-active" : ""}" data-adv-f="has_contact">已挖出邮箱/电话/WA</button>
          <button type="button" class="lumi-chip ${STATE.adlibAdvFilter === "shopify" ? "is-active" : ""}" data-adv-f="shopify">Shopify 独立站</button>
        </div>

        ${rows.length ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>广告主主页</th><th>在投条数 / 最长存活</th><th>独立站域名 / 平台</th>
                  <th>Tranco 全球排名 / 建站</th><th>邮箱 / 电话 / WhatsApp</th><th>操作</th>
                </tr>
              </thead>
              <tbody>
                ${rows.map(r => {
                  const st = STATE.adlibAdvDir[r.key] || {};
                  const emails = Array.from(new Set([st.email, ...(st.siteEmails || [])].filter(Boolean)));
                  const phones = Array.from(new Set([st.phone, st.whatsapp, ...(st.siteWhatsapp || []), ...(st.sitePhones || [])].filter(Boolean)));
                  return `
                    <tr data-adlib-card-id="${esc(r.sampleAdId)}">
                      <td>
                        <div style="font-weight:700;">${esc(r.pageName)}</div>
                        <div class="small muted mono">ID: ${esc(r.pageId || "-")}</div>
                      </td>
                      <td class="mono small"><strong>${r.adsCount}</strong> 条 · 最高 ${r.maxDays} 天</td>
                      <td class="small mono">${esc(r.host || "-")} ${st.platform ? `<span class="pill-tag">${esc(st.platform)}</span>` : ""}</td>
                      <td class="small mono">${st.rank ? `#${Number(st.rank).toLocaleString()}` : "-"} ${st.registered ? `<div class="muted">${esc(String(st.registered).slice(0, 10))}</div>` : ""}</td>
                      <td class="small mono">
                        ${emails.length ? `<div>✉️ ${esc(emails.slice(0, 2).join(", "))}</div>` : ""}
                        ${phones.length ? `<div>💬 ${esc(phones.slice(0, 2).join(", "))}</div>` : ""}
                        ${!emails.length && !phones.length ? `<span class="muted">待抓取</span>` : ""}
                      </td>
                      <td>
                        <button type="button" class="lumi-btn lumi-btn--small" data-adv-jump="${esc(r.sampleAdId)}">📊 穿透代表广告</button>
                      </td>
                    </tr>
                  `;
                }).join("")}
              </tbody>
            </table>
          </div>
        ` : `<div class="recessed-box small muted">请先在【🔍 实时检索监控】搜出一批同行广告，此处将自动汇总全部同行广告主名录。</div>`}
      </div>
    `;

    hostEl.querySelectorAll("[data-adv-f]").forEach(b => {
      b.addEventListener("click", () => {
        STATE.adlibAdvFilter = b.dataset.advF;
        renderAdlibAdvertiserDirectory(hostEl);
      });
    });
    hostEl.querySelectorAll("[data-adv-jump]").forEach(b => {
      b.addEventListener("click", () => openAdlib8DPenetration(b.dataset.advJump));
    });

    document.getElementById("btn-adv-batch-fb")?.addEventListener("click", async e => {
      const targets = Array.from(map.values()).filter(r => (r.pageUrl || r.pageId) && !STATE.adlibAdvDir[r.key]?.fbLoaded);
      if (!targets.length) return toast("当前名录 FB 主页资料已全部拉取完毕");
      await withAiLoading(e.currentTarget, { label: `拉取 ${targets.length} 家主页`, stages: ["正在按 3 路并发提取同行 FB 主页公开资料…"] }, async () => {
        const queue = targets.slice();
        const workers = Array.from({ length: Math.min(3, queue.length) }).map(async () => {
          while (queue.length) {
            const item = queue.shift();
            try {
              const p = await api(`/api/adlib/page?url=${encodeURIComponent(item.pageUrl || item.pageId)}`);
              STATE.adlibAdvDir[item.key] = { ...(STATE.adlibAdvDir[item.key] || {}), fbLoaded: true, email: p.email, phone: p.phone, whatsapp: p.whatsapp, followers: p.followers };
            } catch {}
          }
        });
        await Promise.all(workers);
        if (STATE.activeTab === "adlib" && STATE.adlibSubview === "advertisers") renderAdlibAdvertiserDirectory(hostEl);
        toast("✅ FB 主页资料批量提取完成");
      });
    });

    document.getElementById("btn-adv-batch-site")?.addEventListener("click", async e => {
      const targets = Array.from(map.values()).filter(r => r.sampleLink && !STATE.adlibAdvDir[r.key]?.siteLoaded);
      if (!targets.length) return toast("当前名录独立站已全部侦察完毕");
      await withAiLoading(e.currentTarget, { label: `零额度侦察 ${targets.length} 站`, stages: ["正在并发抓取同行独立站联系方式、Tranco 流量排名与 RDAP 域名年龄…"] }, async () => {
        const queue = targets.slice();
        const workers = Array.from({ length: Math.min(3, queue.length) }).map(async () => {
          while (queue.length) {
            const item = queue.shift();
            try {
              const sr = await api(`/api/adlib/site?url=${encodeURIComponent(item.sampleLink)}`);
              STATE.adlibAdvDir[item.key] = {
                ...(STATE.adlibAdvDir[item.key] || {}),
                siteLoaded: true,
                platform: sr.platform,
                siteEmails: sr.emails || [],
                sitePhones: sr.phones || [],
                siteWhatsapp: sr.whatsapp || [],
                rank: sr.metrics?.rank,
                registered: sr.metrics?.registered,
              };
            } catch {}
          }
        });
        await Promise.all(workers);
        if (STATE.activeTab === "adlib" && STATE.adlibSubview === "advertisers") renderAdlibAdvertiserDirectory(hostEl);
        toast("✅ 独立站联系方式与全球排名侦察完成（消耗 0 API 积分）");
      });
    });

    document.getElementById("btn-adv-export-csv")?.addEventListener("click", () => {
      const lines = [["PageName", "PageID", "AdsCount", "MaxRunningDays", "Domain", "Platform", "TrancoRank", "DomainRegistered", "Emails", "Phones_WhatsApp"].join(",")];
      rows.forEach(r => {
        const st = STATE.adlibAdvDir[r.key] || {};
        const emails = Array.from(new Set([st.email, ...(st.siteEmails || [])].filter(Boolean))).join("; ");
        const phones = Array.from(new Set([st.phone, st.whatsapp, ...(st.siteWhatsapp || []), ...(st.sitePhones || [])].filter(Boolean))).join("; ");
        lines.push([r.pageName, r.pageId, r.adsCount, r.maxDays, r.host, st.platform || "", st.rank || "", st.registered || "", emails, phones].map(v => `"${String(v ?? "").replace(/"/g, '""')}"`).join(","));
      });
      const blob = new Blob(["\uFEFF" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `adlib_advertisers_${Date.now()}.csv`;
      a.click();
    });
    _restoreAdlibScrollPosition("advertisers");
  }

  function renderAdlibSharedCuratedVault(hostEl) {
    const fav = STATE.adlibFavorites || { items: [], folders: [{ name: "默认收藏", cnt: 0, is_default: true }], favorites_count: 0 };
    const items = (fav.items || []).filter(it => it.starred !== 0 && it.starred !== false);
    const folders = fav.folders || [];
    const isAdmin = STATE.user?.role === "ADMIN";
    const effScope = getActiveAdlibSiteScope();
    const sitesList = STATE.wb?.sites || [];
    const curSiteObj = sitesList.find(s => s.site_id === effScope);
    const scopeLabel = effScope === "__ADMIN__" ? "主管独立收藏夹" : (curSiteObj ? `${curSiteObj.site_display_name} (${effScope})` : effScope);
    const nextSlotLabel = fav.next_learn_slot_label_cn || formatNextBjt0900Cn(fav.next_learn_run_utc_iso);

    hostEl.innerHTML = `
      <div class="stage-box" style="margin-bottom:14px;">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div>
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
              <h3 class="sub-title" style="margin:0;">⭐ 外部素材收藏夹 (${fav.favorites_count || items.length})</h3>
              <span class="pill-tag">🔒 ${esc(scopeLabel)} · 各站独立隔离</span>
            </div>
            <div class="small muted" style="margin-top:4px;">收藏夹、分类与素材学习严格按站隔离。如需让 AI 学习某张标杆图，请手动开启卡片底部的「预备学习」开关（按下一个北京时间 09:00 AM 结算 · 下一结算点：<strong>${esc(nextSlotLabel)}</strong>，学完永久锁定防重）。</div>
          </div>
          <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
            ${isAdmin ? `
              <select id="sel-adlib-vault-site" class="input small" style="width:auto; min-width:170px; padding:5px 10px;" title="管理员可切换查看主管或任意子站收藏夹（各一线投手之间严格隔离）">
                <option value="__ADMIN__" ${effScope === "__ADMIN__" ? "selected" : ""}>👑 主管独立收藏夹</option>
                ${sitesList.map(s => `<option value="${esc(s.site_id)}" ${effScope === s.site_id ? "selected" : ""}>🏪 ${esc(s.site_display_name)} (${esc(s.site_id)})</option>`).join("")}
              </select>
            ` : ""}
            <button type="button" id="btn-fav-new-folder" class="lumi-btn lumi-btn--tonal lumi-btn--small">+ 新建收藏夹</button>
          </div>
        </div>

        <div class="row-between" style="flex-wrap:wrap; gap:8px; margin-top:10px;">
          <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
            <button type="button" class="lumi-chip ${!STATE.adlibFavFolder ? "is-active" : ""}" data-fav-folder="">全部收藏 (${fav.favorites_count || items.length})</button>
            ${folders.map(f => `
              <span style="display:inline-flex; align-items:center; gap:2px;">
                <button type="button" class="lumi-chip ${STATE.adlibFavFolder === f.name ? "is-active" : ""}" data-fav-folder="${esc(f.name)}">📁 ${esc(f.name)} (${f.cnt})</button>
                ${!f.is_default ? `<button type="button" class="lumi-btn lumi-btn--small" style="padding:2px 6px; font-size:11px;" data-del-folder="${esc(f.name)}" title="删除此收藏夹（素材自动移回默认收藏）">×</button>` : ""}
              </span>
            `).join("")}
          </div>
          <div class="chip-row">
            <input id="inp-vault-q" class="input" style="width:220px; padding:5px 10px;" placeholder="搜主页 / 域名 / 文案 / 备注…" value="${esc(STATE.adlibFavQ)}">
            <button type="button" id="btn-vault-q" class="lumi-btn lumi-btn--small">筛选</button>
          </div>
        </div>
      </div>

      ${items.length ? `
        <div class="adlib-cards-grid">
          ${items.map(it => {
            const lStatus = String(it.learning_status || "NONE").toUpperCase();
            const isLearned = lStatus === "LEARNED" || Boolean(it.is_learned);
            const isQueued = lStatus === "QUEUED";
            const isLearning = lStatus === "LEARNING";
            const isChecked = isLearned || isQueued || isLearning;
            const isDisabled = isLearned || isLearning;
            const settleLabel = it.scheduled_settle_label_cn || formatNextBjt0900Cn(it.scheduled_settle_at || fav.next_learn_run_utc_iso);
            const statusText = isLearned
              ? `已于 ${esc(String(it.learned_at || "").slice(0, 10))} 学完并锁定`
              : (isLearning ? "异步学习中…" : (isQueued ? `已排队 · 将于 ${esc(settleLabel)} 学习` : "关闭 · 未加入学习"));
            return `
            <div class="adlib-card" data-fav-card-id="${it.id}" data-adlib-card-id="${esc(it.ext_ad_id || it.id)}">
              <div class="adlib-card-head">
                <div style="flex:1; min-width:0;">
                  <div style="font-weight:700; font-size:13.5px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(it.page_name || "同行参考素材")}</div>
                  <div class="small muted mono">${esc(it.landing_domain || it.funnel_badge || "-")}${it.saved_by_name ? ` · ${esc(it.saved_by_name)}收藏` : ""}</div>
                </div>
                <div class="chip-row" style="gap:4px;">
                  ${isLearned ? `<span class="pill-ok" data-learned-badge="${it.id}">✅ 已学习</span>` : ""}
                  <button type="button" class="fav-folder-pill" data-fav-edit="${it.id}" title="点击更换收藏夹或修改备注">📁 ${esc(it.folder || "默认收藏")} ✎</button>
                </div>
              </div>
              <div class="adlib-media-box">
                ${it.media_url ? `<img src="${esc(it.media_url)}" loading="lazy">` : `<div class="small muted">纯文案记录</div>`}
                <div class="adlib-media-badges">
                  <span class="adlib-badge-pill is-evergreen">🔥 存活 ${it.max_running_days || 1} 天</span>
                  ${it.visual_category ? `<span class="adlib-badge-pill">${esc(it.visual_category)}</span>` : ""}
                  ${isLearned ? `<span class="adlib-badge-pill" style="background:#15803d; color:#fff;">✅ 已学习</span>` : (isQueued ? `<span class="adlib-badge-pill" style="background:#2563eb; color:#fff;">⏰ 09:00 待学</span>` : "")}
                </div>
              </div>
              <div class="adlib-card-body">
                ${it.note ? `<div class="fav-note-bar">📝 ${esc(it.note)}</div>` : ""}
                ${it.headline ? `<div style="font-weight:700; font-size:13px;">${esc(it.headline)}</div>` : ""}
                <div class="adlib-copy-clamp">${esc(it.ad_text || "(无正文)")}</div>
              </div>
              <div class="adlib-card-actions">
                <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-fav-to-lab="${it.id}">🔬 去解析改优</button>
                ${/^\d{8,22}$/.test(String(it.ext_ad_id || "")) ? `<button type="button" class="lumi-btn lumi-btn--small" data-vault-8d="${esc(it.ext_ad_id)}">📊 深度分析</button>` : ""}
                <button type="button" class="lumi-btn lumi-btn--small" data-vault-copy="${esc(`Headline: ${it.headline || ""}\nPrimary: ${it.ad_text || ""}`)}">复制文案</button>
                <button type="button" class="lumi-btn lumi-btn--small" data-fav-remove="${it.id}" title="移出本站收藏夹">★</button>
              </div>
              <!-- 预备学习开关 + 1:1 暗色悬浮提示气泡（按下一个北京时间 09:00 AM 结算，完成后打标 [已学习] 并永久禁用） -->
              <div class="prelearn-switch-row">
                <div style="display:inline-flex; align-items:center; gap:6px;">
                  <label class="prelearn-toggle ${isDisabled ? "is-disabled" : ""} ${isLearned ? "is-learned" : ""}">
                    <input type="checkbox" class="chk-prelearn-toggle" data-prelearn-id="${it.id}" ${isChecked ? "checked" : ""} ${isDisabled ? "disabled" : ""}>
                    <span class="prelearn-track"></span>
                    <span>${isLearned ? "已学习" : "预备学习"}</span>
                  </label>
                  ${renderMetricTooltipHtml(
                    "什么是「预备学习」？",
                    "每日北京时间 09:00 自动触发（按下一个 09:00 AM 精准结算） · 各站独立隔离 · 单次学习后永久防重锁定",
                    "开启后，系统会将该收藏素材加入本站专属 AI 学习队列，并于每日北京时间 09:00 自动触发批量学习（按下一个北京时间 09:00 AM 精准结算：09:00 前加入则今日 09:00 结算，09:00 后加入则明日 09:00 结算），提取画面构图、钩子套路与核心卖点，仅沉淀为本站投放参考（各站严格隔离，互不共享）；到点前可随时关闭，学习完成后自动标记为「已学习」并永久锁定，不会重复消耗 AI 额度。" +
                      (isLearned && it.learned_at ? `（本素材已于 ${String(it.learned_at).slice(0, 16).replace("T", " ")} 完成学习并锁定）` : ""),
                  )}
                </div>
                <span class="small muted">${statusText}</span>
              </div>
            </div>
          `;
          }).join("")}
        </div>
      ` : `
        <div class="stage-box small muted" style="text-align:center; padding:34px;">
          <div style="font-size:14px; font-weight:700; color:#334155; margin-bottom:6px;">${STATE.adlibFavFolder ? `收藏夹「${esc(STATE.adlibFavFolder)}」里还没有素材` : `${esc(scopeLabel)}还是空的`}</div>
          <div>可在【🔍 搜同行广告】中点卡片上的 <strong>⭐ 收藏</strong> 收录心仪同行图，收藏后即可在此按本站独立分类管理或手动开启「预备学习」。</div>
        </div>
      `}
    `;

    const reloadVault = async () => {
      STATE.adlibFavShowAllVault = false;
      await loadIntelGalleryData();
      const subBtn = document.querySelector('[data-adlib-sub="vault"]');
      if (subBtn) subBtn.textContent = `⭐ 收藏夹 (${STATE.adlibFavorites?.favorites_count ?? 0})`;
      renderAdlibSharedCuratedVault(hostEl);
    };

    document.getElementById("sel-adlib-vault-site")?.addEventListener("change", async e => {
      STATE.adlibSiteScope = String(e.target.value || "__ADMIN__");
      STATE.adlibFavFolder = "";
      STATE.adlibFavQ = "";
      await reloadVault();
    });

    hostEl.querySelectorAll(".chk-prelearn-toggle").forEach(chk => {
      chk.addEventListener("change", async () => {
        const id = chk.dataset.prelearnId;
        const want = Boolean(chk.checked);
        chk.disabled = true;
        try {
          const res = await api(`/api/adlib/favorites/${encodeURIComponent(id)}/toggle-learn`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ site_id: getActiveAdlibSiteScope(), enabled: want }),
          });
          toast(res.message_cn || (want ? `已加入下一个北京时间 09:00（${nextSlotLabel}）预备学习队列` : "已取消预备学习"));
          await reloadVault();
        } catch (err) {
          toast("切换预备学习失败：" + err.message);
          await reloadVault();
        }
      });
    });

    document.getElementById("btn-fav-new-folder")?.addEventListener("click", () => {
      openCreateFavoriteFolderModal(() => reloadVault());
    });
    hostEl.querySelectorAll("[data-fav-folder]").forEach(b => {
      b.addEventListener("click", () => {
        STATE.adlibFavFolder = b.getAttribute("data-fav-folder") || "";
        reloadVault();
      });
    });
    hostEl.querySelectorAll("[data-del-folder]").forEach(b => {
      b.addEventListener("click", async () => {
        const fname = b.getAttribute("data-del-folder");
        if (!fname || !confirm(`确认删除收藏夹「${fname}」吗？里面的素材会自动移回「默认收藏」，不会丢失。`)) return;
        try {
          await api("/api/adlib/favorites/folders", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ site_id: getActiveAdlibSiteScope(), action: "delete", name: fname }),
          });
          if (STATE.adlibFavFolder === fname) STATE.adlibFavFolder = "";
          toast(`已删除收藏夹「${fname}」`);
          reloadVault();
        } catch (err) {
          toast("删除失败：" + err.message);
        }
      });
    });
    document.getElementById("btn-vault-q")?.addEventListener("click", () => {
      STATE.adlibFavQ = document.getElementById("inp-vault-q")?.value.trim() || "";
      reloadVault();
    });
    document.getElementById("inp-vault-q")?.addEventListener("keydown", e => {
      if (e.key === "Enter") {
        e.preventDefault();
        STATE.adlibFavQ = e.target.value.trim();
        reloadVault();
      }
    });
    hostEl.querySelectorAll("[data-fav-edit]").forEach(b => {
      b.addEventListener("click", () => {
        const id = Number(b.getAttribute("data-fav-edit"));
        const hit = items.find(x => Number(x.id) === id);
        if (hit) openSaveFavoriteModal({ item: hit, onSaved: reloadVault });
      });
    });
    hostEl.querySelectorAll("[data-fav-add]").forEach(b => {
      b.addEventListener("click", () => {
        const id = Number(b.getAttribute("data-fav-add"));
        const hit = items.find(x => Number(x.id) === id);
        if (hit) openSaveFavoriteModal({ item: hit, onSaved: reloadVault });
      });
    });
    hostEl.querySelectorAll("[data-fav-remove]").forEach(b => {
      b.addEventListener("click", async () => {
        const id = Number(b.getAttribute("data-fav-remove"));
        try {
          await api("/api/adlib/favorites/remove", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ site_id: getActiveAdlibSiteScope(), id }),
          });
          toast("已移出本站收藏夹");
          reloadVault();
        } catch (err) {
          toast("操作失败：" + err.message);
        }
      });
    });
    hostEl.querySelectorAll("[data-fav-to-lab]").forEach(b => {
      b.addEventListener("click", () => {
        const id = Number(b.getAttribute("data-fav-to-lab"));
        stageFavoriteToCreativeLab(id, { btn: b, siteId: effScope });
      });
    });
    hostEl.querySelectorAll("[data-vault-8d]").forEach(b => {
      b.addEventListener("click", () => openAdlib8DPenetration(b.getAttribute("data-vault-8d")));
    });
    hostEl.querySelectorAll("[data-vault-copy]").forEach(b => {
      b.addEventListener("click", () => copyText(b.dataset.vaultCopy));
    });
    _restoreAdlibScrollPosition("vault");
  }

  function resolveAdlibDisplayCopy(ad) {
    const macroRe = /\{\{\s*product\.[^}]+\}\}/gi;
    const isPureMacro = s => {
      const t = String(s || "").trim();
      if (!t || !t.includes("{{")) return false;
      return !t.replace(macroRe, "").replace(/[\s·\-|,.;:/()\[\]—–]+/g, "");
    };
    const cleanField = (raw, cardKey, fb = "") => {
      const val = String(raw || "").trim();
      let wasMacro = macroRe.test(val);
      macroRe.lastIndex = 0;
      if (val && !isPureMacro(val)) {
        const cleaned = val.replace(macroRe, "").replace(/^[\s·\-|—]+|[\s·\-|—]+$/g, "").trim();
        return { text: cleaned || val, wasMacro };
      }
      for (const c of (ad?.cards || [])) {
        const cand = String(c?.[cardKey] || "").trim();
        if (cand && !isPureMacro(cand)) {
          const cleaned = cand.replace(macroRe, "").replace(/^[\s·\-|—]+|[\s·\-|—]+$/g, "").trim();
          if (cleaned) return { text: cleaned, wasMacro: true };
        }
      }
      const f = String(fb || "").trim();
      if (f && !isPureMacro(f)) return { text: f.replace(macroRe, "").trim(), wasMacro: true };
      return { text: "", wasMacro };
    };
    const tRes = cleanField(ad?.title, "title", ad?.linkDesc);
    const bRes = cleanField(ad?.body, "body", "");
    return {
      title: tRes.text,
      body: bRes.text,
      isDpa: Boolean(ad?.isDynamicTemplate || tRes.wasMacro || bRes.wasMacro),
    };
  }

  function renderAdminAdLibrary() {
    const main = document.getElementById("app-main");
    const isAdmin = STATE.user?.role === "ADMIN";
    const sub = STATE.adlibSubview || "search";

    const topHeaderHtml = `
      <div class="row-between" style="flex-wrap:wrap; gap:10px; margin-bottom:10px;">
        <div>
          <h2 class="section-title" style="margin:0;">📚 外部素材库</h2>
          <div class="small muted">搜同行正在投的广告，看中好图一键送去拆解改图</div>
        </div>
        <div class="chip-row">
          ${isAdmin && STATE.adlibCreditsRemaining != null ? `<span class="pill-ok mono">API 剩余额度：${Number(STATE.adlibCreditsRemaining).toLocaleString()}</span>` : ""}
          <div class="lumi-segmented-group" style="margin:0;">
            <button type="button" class="lumi-segmented-btn ${sub === "search" ? "is-active" : ""}" data-adlib-sub="search">🔍 搜同行广告 (${(STATE.adlibAds || []).length})</button>
            <button type="button" class="lumi-segmented-btn ${sub === "pen8d" ? "is-active" : ""}" data-adlib-sub="pen8d">📊 单条深度分析${STATE.adlibActiveAdId ? ` (#${String(STATE.adlibActiveAdId).slice(-6)})` : ""}</button>
            <button type="button" class="lumi-segmented-btn ${sub === "advertisers" ? "is-active" : ""}" data-adlib-sub="advertisers">🏢 品牌主页</button>
            <button type="button" class="lumi-segmented-btn ${sub === "vault" ? "is-active" : ""}" data-adlib-sub="vault">⭐ 收藏夹 (${STATE.adlibFavorites?.favorites_count ?? 0})</button>
          </div>
        </div>
      </div>
      <div id="adlib-subview-mount"></div>
    `;

    main.innerHTML = topHeaderHtml;
    main.querySelectorAll("[data-adlib-sub]").forEach(btn => {
      btn.addEventListener("click", () => {
        const prevSub = STATE.adlibSubview || "search";
        const nextSub = btn.dataset.adlibSub;
        if (prevSub !== "pen8d" && prevSub !== nextSub) {
          if (!STATE.adlibScrollBySubview) STATE.adlibScrollBySubview = {};
          STATE.adlibScrollBySubview[prevSub] = window.scrollY || document.documentElement.scrollTop || 0;
        }
        if (prevSub === "pen8d" && nextSub !== "pen8d") {
          STATE.adlibPendingScrollRestore = {
            subview: nextSub,
            scrollY: (STATE.adlibScrollBySubview && STATE.adlibScrollBySubview[nextSub]) || 0,
            adId: nextSub === STATE.adlibReturnSubview ? (STATE.adlibLastClickedAdId || "") : "",
          };
        }
        STATE.adlibSubview = nextSub;
        if (STATE.adlibSubview !== "pen8d") {
          try { history.replaceState(null, "", "#"); } catch {}
        }
        renderAdminAdLibrary();
      });
    });

    const mount = document.getElementById("adlib-subview-mount");
    if (!mount) return;
    if (sub === "pen8d") {
      return renderAdlib8DPenetrationView(mount);
    }
    if (sub === "advertisers") {
      return renderAdlibAdvertiserDirectory(mount);
    }
    if (sub === "vault") {
      return renderAdlibSharedCuratedVault(mount);
    }

    const filtered = getFilteredAdlibAds();
    const rawAds = STATE.adlibAds || [];
    const egCount = filtered.filter(a => (a.days || 0) >= 30).length;
    const vidCount = filtered.filter(a => a.type === "video" || a.video).length;
    const hasMore = Object.values(STATE.adlibFeed || {}).some(f => f && !f.done && f.cursor);
    const mon = STATE.adlibMonitoringReport;

    mount.innerHTML = `
      <div class="stage-box" style="margin-bottom:14px;">
        <div class="row-between" style="flex-wrap:wrap; gap:8px; margin-bottom:8px;">
          <div class="chip-row">
            ${[
              ["keyword", "🔤 按关键词搜（支持多词逗号并发）"],
              ["company", "🏢 按同行品牌主页搜"],
              ["ad_id", "🔢 输广告编号直达 8 维穿透"],
            ].map(([mKey, mLbl]) => `<button type="button" class="lumi-chip ${STATE.adlibMode === mKey ? "is-active" : ""}" data-adlib-mode="${mKey}">${mLbl}</button>`).join("")}
          </div>
          <div class="chip-row small" style="flex-wrap:wrap; gap:5px;">
            <span class="muted">快捷热词：</span>
            ${(STATE.adlibHotKeywords || []).map(item => {
              const kw = typeof item === "string" ? item : item.term;
              const isDef = typeof item === "string" ? true : Boolean(item.is_default);
              const cnt = typeof item === "string" ? 0 : Number(item.count || 0);
              const isAct = STATE.adlibMode === "keyword" && String(STATE.adlibQuery || "").trim().toLowerCase() === String(kw).toLowerCase();
              return `<span style="display:inline-flex; align-items:center; gap:0;">
                <button type="button" class="lumi-btn ${isAct ? "lumi-btn--tonal" : ""} lumi-btn--small" data-quick-kw="${esc(kw)}" style="padding:2px 8px; font-size:11.5px;${!isDef ? " border-top-right-radius:0; border-bottom-right-radius:0;" : ""}" title="${cnt > 0 ? `历史搜索 ${cnt} 次` : "点击立即搜索"}">${esc(kw)}</button>${!isDef ? `<button type="button" class="lumi-btn lumi-btn--small" data-del-hot-kw="${esc(kw)}" style="padding:2px 5px; font-size:11px; border-left:none; border-top-left-radius:0; border-bottom-left-radius:0; color:#94a3b8;" title="移除此搜索热词">×</button>` : ""}
              </span>`;
            }).join("")}
          </div>
        </div>

        <form id="form-adlib-search" class="adlib-toolbar-grid">
          <div class="field" style="position:relative;">
            <label>${STATE.adlibMode === "company" ? "输入同行品牌名称搜索主页（点选下方匹配主页）" : (STATE.adlibMode === "ad_id" ? "输入公开广告编号 (如 1063402342945135) 或粘贴原帖链接" : "搜索关键词（最多 5 个词用英文逗号分隔并发秒搜）")}</label>
            <div style="display:flex; gap:6px;">
              <input id="inp-adlib-query" class="input" value="${esc(STATE.adlibMode === "company" && STATE.adlibCompanyName ? STATE.adlibCompanyName : STATE.adlibQuery)}" placeholder="${STATE.adlibMode === "ad_id" ? "例如：1063402342945135" : "例如：Peptides, Lyophilized Vials"}">
              ${STATE.adlibMode === "company" ? `<button type="button" id="btn-find-companies" class="lumi-btn lumi-btn--tonal lumi-btn--small" style="flex-shrink:0;">查主页</button>` : ""}
            </div>
            ${STATE.adlibMode === "company" && STATE.adlibCompanyId ? `<div class="small mono" style="color:#1d4ed8; margin-top:3px;">已锁定主页：${esc(STATE.adlibCompanyName)} (pageId: ${esc(STATE.adlibCompanyId)})</div>` : ""}
            <div id="box-company-suggest"></div>
          </div>

          <div class="field">
            <label>目标国家 / 地区</label>
            <select id="sel-adlib-country" class="input">
              <option value="US" ${STATE.adlibCountry === "US" ? "selected" : ""}>🇺🇸 US 美国（含美属波多黎各）</option>
              <option value="CA" ${STATE.adlibCountry === "CA" ? "selected" : ""}>🇨🇦 CA 加拿大</option>
              <option value="AU" ${STATE.adlibCountry === "AU" ? "selected" : ""}>🇦🇺 AU 澳大利亚</option>
              <option value="GB" ${STATE.adlibCountry === "GB" ? "selected" : ""}>🇬🇧 GB 英国（披露受众画像）</option>
              <option value="DE" ${STATE.adlibCountry === "DE" ? "selected" : ""}>🇩🇪 DE 德国（欧盟披露受众）</option>
              <option value="ALL" ${STATE.adlibCountry === "ALL" ? "selected" : ""}>🌍 ALL 全球不限地区</option>
            </select>
          </div>

          <div class="field">
            <label>投放状态</label>
            <select id="sel-adlib-status" class="input">
              <option value="ACTIVE" ${STATE.adlibStatus === "ACTIVE" ? "selected" : ""}>● 仅在投中 (ACTIVE)</option>
              <option value="ALL" ${STATE.adlibStatus === "ALL" ? "selected" : ""}>全部（含已停投）</option>
            </select>
          </div>

          <div class="field">
            <label>排序与精确度</label>
            <select id="sel-adlib-sort" class="input">
              <option value="total_impressions" ${STATE.adlibSortBy === "total_impressions" ? "selected" : ""}>按总曝光从高到低（与官网一致）</option>
              <option value="relevancy_monthly_grouped" ${STATE.adlibSortBy === "relevancy_monthly_grouped" ? "selected" : ""}>按近期相关度优先</option>
            </select>
          </div>

          <div style="display:flex; flex-direction:column; gap:5px;">
            <label class="small" style="display:flex; align-items:center; gap:5px; cursor:pointer;">
              <input type="checkbox" id="chk-adlib-exact" ${STATE.adlibExact ? "checked" : ""}> 精确短语匹配
            </label>
            <button type="submit" id="btn-adlib-submit" class="lumi-btn lumi-btn--accent" style="justify-content:center; padding:8px 18px;">
              ${STATE.adlibMode === "ad_id" ? "📊 直达 8 维穿透" : "🔍 立即检索"}
            </button>
          </div>
        </form>

        ${rawAds.length ? `
          <div class="recessed-box" style="margin-top:12px; gap:8px;">
            <div class="row-between" style="flex-wrap:wrap; gap:8px;">
              <div class="chip-row small">
                <span>当前展示 <strong>${filtered.length}</strong> / 原始 ${rawAds.length} 条</span>
                <span class="pill-ok">🔥 ≥30天常青 ${egCount} 条</span>
                <span class="pill-tag">🎬 视频 ${vidCount} · 🖼 图文 ${filtered.length - vidCount}</span>
                ${mon?.has_prior_baseline ? `<span class="pill-warn">对比基线：新增 ${mon.summary_counts?.new_public_ad ?? 0} · 变更 ${mon.summary_counts?.creative_modified ?? 0} · 未出现 ${mon.summary_counts?.inactive_or_absent ?? 0}</span>` : ""}
              </div>
              <div class="chip-row">
                <button type="button" id="btn-adlib-save-baseline" class="lumi-btn lumi-btn--tonal lumi-btn--small">📌 存为监控基线</button>
                <button type="button" id="btn-adlib-open-diff" class="lumi-btn lumi-btn--small">📊 查看基线变动报告</button>
                <button type="button" id="btn-adlib-export-ai" class="lumi-btn lumi-btn--small">📝 批量导出文案给 AI</button>
              </div>
            </div>

            <div class="row-between" style="flex-wrap:wrap; gap:8px;">
              <div class="chip-row">
                ${[
                  ["", "全部存活"],
                  ["t1", "🔥 ≥30天常青"],
                  ["t2", "⏳ 14-29天"],
                  ["t3", "🆕 <14天新品"],
                ].map(([tk, tl]) => `<button type="button" class="lumi-chip ${STATE.adlibFilterTier === tk ? "is-active" : ""}" data-ftier="${tk}">${tl}</button>`).join("")}
                <select id="sel-ftype" class="input" style="width:auto; padding:4px 9px; font-size:12px;">
                  <option value="" ${!STATE.adlibFilterType ? "selected" : ""}>全部媒体</option>
                  <option value="video" ${STATE.adlibFilterType === "video" ? "selected" : ""}>🎬 仅视频</option>
                  <option value="image" ${STATE.adlibFilterType === "image" ? "selected" : ""}>🖼 仅图片/轮播</option>
                </select>
                <select id="sel-fdest" class="input" style="width:auto; padding:4px 9px; font-size:12px;">
                  <option value="" ${!STATE.adlibFilterDest ? "selected" : ""}>全部承接去向</option>
                  <option value="web" ${STATE.adlibFilterDest === "web" ? "selected" : ""}>🌐 独立站落地页</option>
                  <option value="dm" ${STATE.adlibFilterDest === "dm" ? "selected" : ""}>💬 私信询盘 (WA/Msg/IG)</option>
                  <option value="platform" ${STATE.adlibFilterDest === "platform" ? "selected" : ""}>🛍 第三方平台店</option>
                </select>
                <label class="small" style="display:flex; align-items:center; gap:4px; cursor:pointer;">
                  <input type="checkbox" id="chk-merge-var" ${STATE.adlibMergeVariants ? "checked" : ""}> 合并相同素材
                </label>
              </div>
              <input id="inp-adlib-local-filter" class="input" style="width:210px; padding:4px 10px; font-size:12px;" placeholder="在结果中即时过滤主页/域名/文案…" value="${esc(STATE.adlibFilterText)}">
            </div>
          </div>
        ` : ""}
      </div>

      ${filtered.length ? `
        <div class="adlib-cards-grid">
          ${filtered.map((ad, cardIdx) => {
            const fullImg = (ad.images && ad.images[0]) || ad.poster || "";
            const thumb = ad.thumb || ad.poster || fullImg || "";
            const dlUrl = ad.video || fullImg;
            const tierCls = ad.tier === "t1" ? "is-evergreen" : (ad.tier === "t2" ? "is-mid" : "");
            const isVideo = Boolean(ad.videoPreview || ad.video || ad.type === "video");
            const thumbReqUrl = thumb ? adlibMediaUrl(thumb, false, "fb_ad", 540) : "";
            const avatarSrc = ad.avatar || ad.pageAvatar || "";
            return `
              <article class="adlib-card" data-adlib-card-id="${esc(ad.id)}">
                <div class="adlib-card-head">
                  ${avatarSrc ? `<img data-avatar-src="${esc(adlibMediaUrl(avatarSrc, false, "av", 200))}" class="adlib-avatar" decoding="async" fetchpriority="low" onerror="this.style.visibility='hidden'">` : `<div class="adlib-avatar"></div>`}
                  <div style="flex:1; min-width:0;">
                    <div style="font-weight:700; font-size:13.5px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${esc(ad.page)}">${esc(ad.page || "未知广告主")}</div>
                    <div class="small muted mono" style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(ad.host || ad.destLabel || "-")} · ${esc(ad.start || "")}</div>
                  </div>
                  <span class="pill-tag mono">#${esc(String(ad.id).slice(-6))}</span>
                </div>

                <div class="adlib-media-box ${thumbReqUrl ? "is-loading" : ""}" style="cursor:pointer;" data-open-8d="${esc(ad.id)}" ${ad.videoPreview ? `data-video-hover="${esc(adlibMediaUrl(ad.videoPreview))}"` : ""}>
                  ${thumbReqUrl
                    ? `<img class="adlib-card-img" src="${esc(thumbReqUrl)}" ${cardIdx < 8 ? 'fetchpriority="high"' : 'loading="lazy"'} decoding="async" alt="${esc(ad.page || "")}">`
                    : `<div class="small muted">纯文案卡片（点击查看深度分析）</div>`}
                  ${isVideo ? `<span class="adlib-video-play-pill">▶ 悬停预览</span>` : ""}
                  <div class="adlib-media-badges">
                    <span class="adlib-badge-pill ${tierCls}">${ad.days >= 30 ? "🔥" : "⏱"} 存活 ${ad.days} 天</span>
                    <span class="adlib-badge-pill">${isVideo ? "🎬 视频" : (ad.type === "carousel" ? `🎠 轮播(${ad.cards?.length || 2})` : "🖼 图片")}</span>
                    ${(ad.variants || 1) > 1 || (ad.mergedGroupCount || 1) > 1 ? `<span class="adlib-badge-pill">同素材 ${Math.max(ad.variants || 1, ad.mergedGroupCount || 1)} 组</span>` : ""}
                  </div>
                </div>

                <div class="adlib-card-body">
                  ${(() => {
                    const cp = resolveAdlibDisplayCopy(ad);
                    return `
                      <div class="row-between small" style="gap:4px; flex-wrap:wrap;">
                        <div class="chip-row" style="gap:4px;">
                          <span class="pill-tag">${esc(ad.destLabel || ad.dest)}</span>
                          ${cp.isDpa ? `<span class="pill-muted" title="广告主使用 Meta 动态商品目录模板，展示时由 Meta 自动替换为对应 SKU 名称与品牌">动态目录模板</span>` : ""}
                        </div>
                        ${ad.cta ? `<span class="small muted mono">按钮: ${esc(ad.cta)}</span>` : ""}
                      </div>
                      ${cp.title ? `<div style="font-weight:700; font-size:13px; line-height:1.4;">${esc(cp.title)}</div>` : ""}
                      <div class="adlib-copy-clamp">${esc(cp.body || (cp.isDpa ? "（Meta 动态商品目录模板广告：具体商品标题与文案按用户浏览 SKU 动态替换，点击上方 8 维穿透查看落地页与多卡片原貌）" : "(无正文文案)"))}</div>
                    `;
                  })()}
                </div>

                <div class="adlib-card-actions">
                  <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-open-8d="${esc(ad.id)}">📊 深度分析</button>
                  <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-to-lab="${esc(ad.id)}">🔬 审图改图</button>
                  ${(() => {
                    const favInfo = getExternalAdFavoriteInfo(ad.id);
                    return `<button type="button" class="lumi-btn ${favInfo ? "btn-fav-active" : ""} lumi-btn--small" data-to-kb="${esc(ad.id)}" title="${favInfo ? `已收藏在「${esc(favInfo.folder)}」，点击切换分类或取消` : "永久缓存原图并收入收藏夹，供素材解析改优快速选用"}">${favInfo ? `★ ${esc((favInfo.folder || "已收藏").slice(0, 8))}` : "⭐ 收藏"}</button>`;
                  })()}
                  ${dlUrl ? `<a class="lumi-btn lumi-btn--small" href="${esc(adlibMediaUrl(dlUrl, true, `${ad.page || "ad"}_${ad.id}`))}" title="下载原视频/原图">⬇</a>` : ""}
                  <button type="button" class="lumi-btn lumi-btn--small" data-copy-ad="${esc(ad.id)}" title="复制标题与文案">📋</button>
                </div>
              </article>
            `;
          }).join("")}
        </div>

        ${hasMore ? `
          <div style="text-align:center; margin-top:16px;">
            <button type="button" id="btn-adlib-load-more" class="lumi-btn lumi-btn--tonal" style="padding:9px 28px;">⬇ 加载下一批公开广告结果（手动按需翻页，绝不后台偷跑流量）</button>
          </div>
        ` : ""}
      ` : `
        <div class="stage-box" style="text-align:center; padding:34px;">
          <div style="font-size:15px; font-weight:700; margin-bottom:6px;">${rawAds.length ? "当前本地筛选条件过严，暂无匹配卡片" : "输入肽类关键词、同行品牌名或广告编号（如 1063402342945135）开始极速检索"}</div>
          <div class="small muted">采用直连高速精简载荷 + 本地 SSD 媒体缓存架构，首屏约 3 秒直出；支持保存监控基线对比竞品新上/改版动态，或点进任意卡片查看 8 维深度穿透。</div>
          ${(STATE.adlibBaselines || []).length ? `
            <div style="margin-top:14px; display:flex; gap:6px; justify-content:center; flex-wrap:wrap;">
              <span class="small muted">最近保存的监控基线（点击一键复跑对比）：</span>
              ${STATE.adlibBaselines.slice(0, 5).map(b => `
                <button type="button" class="lumi-chip" data-rerun-base="${esc(b.baseline_id)}">
                  ${esc(b.mode === "company" ? (b.company_name || b.company_page_id) : b.query_text)} · ${esc(b.country_code)} (${b.ads_count}条)
                </button>
              `).join("")}
            </div>
          ` : ""}
        </div>
      `}
    `;

    // Events for Search Subview
    mount.querySelectorAll("[data-adlib-mode]").forEach(b => {
      b.addEventListener("click", () => {
        STATE.adlibMode = b.dataset.adlibMode;
        renderAdminAdLibrary();
      });
    });

    const executeLiveSearch = async (btnEl, appendNextPage = false) => {
      const qVal = document.getElementById("inp-adlib-query")?.value.trim() || STATE.adlibQuery;
      STATE.adlibCountry = document.getElementById("sel-adlib-country")?.value || STATE.adlibCountry;
      STATE.adlibStatus = document.getElementById("sel-adlib-status")?.value || STATE.adlibStatus;
      STATE.adlibSortBy = document.getElementById("sel-adlib-sort")?.value || STATE.adlibSortBy;
      STATE.adlibExact = Boolean(document.getElementById("chk-adlib-exact")?.checked);

      // Direct Archive ID jump shortcut
      const idMatch = qVal.match(/^(\d{10,22})$/) || qVal.match(/[?&]id=(\d{10,22})/);
      if (STATE.adlibMode === "ad_id" || idMatch) {
        const targetId = idMatch ? idMatch[1] : qVal.replace(/\D/g, "");
        if (!targetId) return toast("请输入有效的纯数字广告资料库编号（如 1063402342945135）");
        return openAdlib8DPenetration(targetId);
      }

      if (STATE.adlibMode === "keyword") STATE.adlibQuery = qVal;
      else if (!STATE.adlibCompanyId) STATE.adlibQuery = qVal;

      const searchHost = appendNextPage
        ? (btnEl?.parentElement || document.getElementById("form-adlib-search"))
        : document.getElementById("form-adlib-search");
      await withAiLoading(btnEl, {
        label: appendNextPage ? "加载下一批中" : "极速检索公开库中",
        bannerHost: searchHost,
        stages: [
          "正在通过直连高速通道拉取公开广告精简流…",
          "正在对齐本地监控基线并整理存活天数与承接链路…",
        ],
      }, async () => {
        const res = await api("/api/adlib/search", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            site_id: getActiveAdlibSiteScope(),
            mode: STATE.adlibMode,
            query: STATE.adlibMode === "company" ? (STATE.adlibCompanyName || qVal) : STATE.adlibQuery,
            companyPageId: STATE.adlibMode === "company" ? STATE.adlibCompanyId : "",
            companyName: STATE.adlibMode === "company" ? STATE.adlibCompanyName : "",
            country: STATE.adlibCountry,
            status: STATE.adlibStatus,
            sortBy: STATE.adlibSortBy,
            exact: STATE.adlibExact,
            feed: appendNextPage ? STATE.adlibFeed : null,
            compare_baseline: !appendNextPage,
          }),
        });
        if (res.mode === "ad_id" && res.direct_ad_id) {
          return openAdlib8DPenetration(res.direct_ad_id, (res.ads || [])[0] || null);
        }
        if (appendNextPage) {
          const existingIds = new Set((STATE.adlibAds || []).map(x => x.id));
          const added = (res.ads || []).filter(x => !existingIds.has(x.id));
          STATE.adlibAds = [...(STATE.adlibAds || []), ...added];
        } else {
          STATE.adlibAds = res.ads || [];
          STATE.adlibMonitoringReport = res.monitoring_report || null;
        }
        STATE.adlibFeed = res.feed || {};
        STATE.adlibTotal = { ...(STATE.adlibTotal || {}), ...(res.total || {}) };
        if (Array.isArray(res.hot_keywords) && res.hot_keywords.length) {
          STATE.adlibHotKeywords = res.hot_keywords;
        }
        if (res.credits_remaining != null && isAdmin) {
          STATE.adlibCreditsRemaining = res.credits_remaining;
        }
        if (res.empty_reason_cn) toast(res.empty_reason_cn);
        renderAdminAdLibrary();
      });
    };

    document.getElementById("form-adlib-search")?.addEventListener("submit", e => {
      e.preventDefault();
      executeLiveSearch(document.getElementById("btn-adlib-submit"), false).catch(err => toast(err.message));
    });

    mount.querySelectorAll("[data-quick-kw]").forEach(b => {
      b.addEventListener("click", () => {
        STATE.adlibMode = "keyword";
        STATE.adlibQuery = b.dataset.quickKw;
        const inp = document.getElementById("inp-adlib-query");
        if (inp) inp.value = STATE.adlibQuery;
        executeLiveSearch(document.getElementById("btn-adlib-submit") || b, false).catch(err => toast(err.message));
      });
    });

    mount.querySelectorAll("[data-del-hot-kw]").forEach(b => {
      b.addEventListener("click", async e => {
        e.stopPropagation();
        const term = b.getAttribute("data-del-hot-kw") || "";
        if (!term) return;
        try {
          const r = await api("/api/adlib/hot-keywords/remove", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ site_id: getActiveAdlibSiteScope(), term }),
          });
          if (Array.isArray(r.keywords)) STATE.adlibHotKeywords = r.keywords;
          renderAdminAdLibrary();
        } catch (err) {
          toast("移除失败：" + err.message);
        }
      });
    });

    document.getElementById("btn-find-companies")?.addEventListener("click", async e => {
      const q = document.getElementById("inp-adlib-query")?.value.trim() || "";
      if (!q) return toast("请先输入品牌英文名关键词");
      const box = document.getElementById("box-company-suggest");
      await withAiLoading(e.currentTarget, { label: "搜主页中", stages: ["正在检索匹配的 Facebook 公开主页…"] }, async () => {
        const r = await api(`/api/adlib/companies?q=${encodeURIComponent(q)}`);
        if (r.credits_remaining != null && isAdmin) STATE.adlibCreditsRemaining = r.credits_remaining;
        const list = r.companies || [];
        if (!box) return;
        if (!list.length) {
          box.innerHTML = `<div class="small muted" style="margin-top:4px;">未找到匹配主页，可尝试缩短品牌词</div>`;
          return;
        }
        box.innerHTML = `
          <div class="company-dropdown-list">
            ${list.slice(0, 12).map(c => `
              <div class="company-dropdown-item" data-pick-pid="${esc(c.page_id)}" data-pick-pname="${esc(c.name)}">
                ${c.avatar ? `<img src="${esc(adlibMediaUrl(c.avatar))}" class="adlib-avatar" style="width:28px;height:28px;">` : ""}
                <div style="flex:1; min-width:0;">
                  <div class="small"><strong>${esc(c.name)}</strong> <span class="muted">(${esc(c.category || "-")})</span></div>
                  <div class="small muted mono">pageId: ${esc(c.page_id)} · 赞 ${Number(c.likes || 0).toLocaleString()}</div>
                </div>
              </div>
            `).join("")}
          </div>
        `;
        box.querySelectorAll("[data-pick-pid]").forEach(item => {
          item.addEventListener("click", () => {
            STATE.adlibCompanyId = item.dataset.pickPid;
            STATE.adlibCompanyName = item.dataset.pickPname;
            box.innerHTML = "";
            executeLiveSearch(document.getElementById("btn-adlib-submit"), false).catch(err => toast(err.message));
          });
        });
      });
    });

    document.getElementById("btn-adlib-load-more")?.addEventListener("click", e => {
      executeLiveSearch(e.currentTarget, true).catch(err => toast(err.message));
    });

    document.getElementById("btn-adlib-save-baseline")?.addEventListener("click", async e => {
      await withAiLoading(e.currentTarget, { label: "保存基线中", stages: ["正在记录采集参数、公开链接与创意指纹快照…"] }, async () => {
        const curScope = getActiveAdlibSiteScope();
        const r = await api("/api/adlib/baselines", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            site_id: curScope,
            mode: STATE.adlibMode,
            query: STATE.adlibQuery,
            companyPageId: STATE.adlibCompanyId,
            companyName: STATE.adlibCompanyName,
            country: STATE.adlibCountry,
            status: STATE.adlibStatus,
            ads: STATE.adlibAds,
          }),
        });
        const baseRes = await api(`/api/adlib/baselines?site_id=${encodeURIComponent(curScope)}`).catch(() => ({ baselines: [] }));
        STATE.adlibBaselines = baseRes.baselines || [];
        toast(`✅ 已保存监控基线（共 ${r.ads_count} 条公开样本），下次同条件检索将自动对比可见变化`);
      });
    });

    document.getElementById("btn-adlib-open-diff")?.addEventListener("click", async e => {
      if (STATE.adlibMonitoringReport) {
        return openSkillMonitoringReportModal(STATE.adlibMonitoringReport);
      }
      await withAiLoading(e.currentTarget, { label: "生成对比报告", stages: ["正在比对最近一次监控基线…"] }, async () => {
        const r = await api("/api/adlib/baselines/compare", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            mode: STATE.adlibMode,
            query: STATE.adlibQuery,
            companyPageId: STATE.adlibCompanyId,
            companyName: STATE.adlibCompanyName,
            country: STATE.adlibCountry,
            status: STATE.adlibStatus,
            ads: STATE.adlibAds,
          }),
        });
        STATE.adlibMonitoringReport = r.report;
        openSkillMonitoringReportModal(r.report);
      });
    });

    document.getElementById("btn-adlib-export-ai")?.addEventListener("click", () => openExportCopyForAiModal(filtered));

    mount.querySelectorAll("[data-rerun-base]").forEach(b => {
      b.addEventListener("click", () => {
        const hit = (STATE.adlibBaselines || []).find(x => x.baseline_id === b.dataset.rerunBase);
        if (!hit) return;
        STATE.adlibMode = hit.mode === "company" ? "company" : "keyword";
        STATE.adlibQuery = hit.query_text || "";
        STATE.adlibCompanyId = hit.company_page_id || "";
        STATE.adlibCompanyName = hit.company_name || "";
        STATE.adlibCountry = hit.country_code || "US";
        STATE.adlibStatus = hit.status_filter || "ACTIVE";
        renderAdminAdLibrary();
        executeLiveSearch(document.getElementById("btn-adlib-submit"), false).catch(err => toast(err.message));
      });
    });

    // Client-side instant filters (0ms network roundtrip!)
    mount.querySelectorAll("[data-ftier]").forEach(b => {
      b.addEventListener("click", () => {
        STATE.adlibFilterTier = b.dataset.ftier;
        renderAdminAdLibrary();
      });
    });
    document.getElementById("sel-ftype")?.addEventListener("change", e => {
      STATE.adlibFilterType = e.target.value;
      renderAdminAdLibrary();
    });
    document.getElementById("sel-fdest")?.addEventListener("change", e => {
      STATE.adlibFilterDest = e.target.value;
      renderAdminAdLibrary();
    });
    document.getElementById("chk-merge-var")?.addEventListener("change", e => {
      STATE.adlibMergeVariants = e.target.checked;
      renderAdminAdLibrary();
    });
    document.getElementById("inp-adlib-local-filter")?.addEventListener("input", e => {
      STATE.adlibFilterText = e.target.value;
      const pos = e.target.selectionStart;
      renderAdminAdLibrary();
      const nextInp = document.getElementById("inp-adlib-local-filter");
      if (nextInp) {
        nextInp.focus();
        try { nextInp.setSelectionRange(pos, pos); } catch {}
      }
    });

    // Progressive image fade-in, automatic 1x retry & click-to-retry fallback
    // Also defer low-priority advertiser avatars until card cover media settles so Chrome's 6 HTTP/1.1 slots prioritize covers!
    const hydrateCardAvatar = cardEl => {
      const av = cardEl?.querySelector?.("img.adlib-avatar[data-avatar-src]");
      if (av && !av.getAttribute("src")) {
        av.setAttribute("src", av.getAttribute("data-avatar-src") || "");
      }
    };
    mount.querySelectorAll("article.adlib-card").forEach(cardEl => {
      if (!cardEl.querySelector("img.adlib-card-img")) {
        setTimeout(() => { if (cardEl.isConnected) hydrateCardAvatar(cardEl); }, 600);
      }
    });
    mount.querySelectorAll("img.adlib-card-img").forEach(img => {
      const box = img.closest(".adlib-media-box");
      const cardEl = img.closest("article.adlib-card");
      const markDone = () => {
        img.classList.add("is-loaded");
        if (box) box.classList.remove("is-loading");
        hydrateCardAvatar(cardEl);
      };
      if (img.complete && img.naturalWidth > 0) {
        markDone();
      } else {
        img.addEventListener("load", markDone, { once: true });
        img.addEventListener("error", () => {
          hydrateCardAvatar(cardEl);
          const origSrc = img.getAttribute("data-orig-src") || img.getAttribute("src") || "";
          if (!img.dataset.autoRetried && origSrc) {
            img.dataset.autoRetried = "1";
            img.setAttribute("data-orig-src", origSrc);
            setTimeout(() => {
              if (!img.isConnected) return;
              const sep = origSrc.includes("?") ? "&" : "?";
              img.src = `${origSrc}${sep}_r=1`;
            }, 900);
            return;
          }
          if (box) {
            box.classList.remove("is-loading");
            if (!box.querySelector(".adlib-img-retry")) {
              img.style.display = "none";
              const fb = document.createElement("div");
              fb.className = "adlib-img-retry";
              fb.innerHTML = `<span>图片暂未加载</span><button type="button" class="lumi-btn lumi-btn--small">🔄 重试</button>`;
              fb.querySelector("button")?.addEventListener("click", ev => {
                ev.stopPropagation();
                fb.remove();
                img.style.display = "";
                box.classList.add("is-loading");
                const sep = origSrc.includes("?") ? "&" : "?";
                img.src = `${origSrc}${sep}_r=${Date.now()}`;
              });
              box.appendChild(fb);
            }
          }
        });
      }
    });

    // On-demand video preview ONLY on intentional hover (>420ms), never choking initial image loading
    mount.querySelectorAll("[data-video-hover]").forEach(box => {
      let hoverTimer = null;
      let vidEl = null;
      const cleanup = () => {
        if (hoverTimer) { clearTimeout(hoverTimer); hoverTimer = null; }
        if (vidEl) {
          try { vidEl.pause(); vidEl.removeAttribute("src"); vidEl.load(); } catch {}
          vidEl.remove();
          vidEl = null;
        }
      };
      box.addEventListener("mouseenter", () => {
        const vSrc = box.getAttribute("data-video-hover");
        if (!vSrc || vidEl) return;
        hoverTimer = setTimeout(() => {
          if (!box.matches(":hover")) return;
          vidEl = document.createElement("video");
          vidEl.src = vSrc;
          vidEl.muted = true;
          vidEl.playsInline = true;
          vidEl.loop = true;
          vidEl.autoplay = true;
          vidEl.style.cssText = "position:absolute; inset:0; width:100%; height:100%; object-fit:cover; z-index:1;";
          box.appendChild(vidEl);
          vidEl.play().catch(() => {});
        }, 420);
      });
      box.addEventListener("mouseleave", cleanup);
    });

    // Per-card actions
    mount.querySelectorAll("[data-open-8d]").forEach(el => {
      el.addEventListener("click", () => {
        const aid = el.getAttribute("data-open-8d");
        const found = rawAds.find(x => String(x.id) === String(aid));
        openAdlib8DPenetration(aid, found || null);
      });
    });
    mount.querySelectorAll("[data-to-lab]").forEach(el => {
      el.addEventListener("click", e => {
        const found = rawAds.find(x => String(x.id) === String(el.dataset.toLab));
        if (found) sendExternalAdToCreativeLab(e.currentTarget, found);
      });
    });
    mount.querySelectorAll("[data-to-kb]").forEach(el => {
      el.addEventListener("click", () => {
        const found = rawAds.find(x => String(x.id) === String(el.dataset.toKb));
        if (found) {
          const keepY = window.scrollY || document.documentElement.scrollTop || 0;
          openSaveFavoriteModal({
            ad: found,
            onSaved: () => {
              STATE.adlibPendingScrollRestore = { subview: "search", scrollY: keepY, adId: String(found.id) };
              renderAdminAdLibrary();
            },
          });
        }
      });
    });
    _restoreAdlibScrollPosition("search");
    mount.querySelectorAll("[data-copy-ad]").forEach(el => {
      el.addEventListener("click", () => {
        const found = rawAds.find(x => String(x.id) === String(el.dataset.copyAd));
        if (found) copyText(`Headline: ${found.title || ""}\nPrimary Text:\n${found.body || ""}\nCTA: ${found.cta || ""}\nLink: ${found.link || ""}`);
      });
    });
  }

  // =========================================================================
  // TECH EXCLUSIVE CONSOLE: 采集管道与密钥运维 + OpenAI 引擎配置 + 脱敏站点健康度
  // =========================================================================
  function renderTechScrapers() {
    const main = document.getElementById("app-main");
    const ov = STATE.techOverview || {};
    const sc = ov.scrapers || {};
    const provs = sc.providers || {};
    const plan = sc.collection_plan || {};
    const pstat = ov.pipeline_status || {};
    const runs = ov.recent_runs || [];

    main.innerHTML = `
      <div class="stage-box">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div>
            <h2 class="section-title">外部公开素材库通道与本机代理运维（ScrapeCreators 主通道）</h2>
            <div class="small muted">
              团队已沉淀标杆原图：<strong>${pstat.total_creatives_in_vault ?? 0}</strong> 张
              · 模式：<span class="pill-ok">全员按需实时检索与 8 维穿透（后台自动定时轮询已按规范停用）</span>
            </div>
          </div>
          <div class="chip-row">
            <button type="button" id="btn-tech-refresh-runs" class="lumi-btn lumi-btn--small">刷新状态</button>
            <button type="button" id="btn-tech-run-now" class="lumi-btn lumi-btn--tonal lumi-btn--small" ${pstat.is_running_now ? "disabled" : ""}>
              ${pstat.is_running_now ? "手动采集中…" : "⚡ 手动补跑一轮批量入库（可选）"}
            </button>
          </div>
        </div>

        ${runs.length ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>时间 (UTC)</th><th>通道 / 触发</th><th>状态</th><th>词×国</th>
                  <th>原始拉取</th><th>短命剔除</th><th>美妆排噪</th><th>pHash去重</th><th>新图入库</th><th>AI打标</th><th>详情/报错</th>
                </tr>
              </thead>
              <tbody>
                ${runs.slice(0, 6).map(r => `
                  <tr>
                    <td class="mono small">${esc((r.started_at || "").slice(5, 19).replace("T", " "))}</td>
                    <td class="small"><strong>${esc(r.provider)}</strong> <span class="muted">(${esc(r.trigger_source)})</span></td>
                    <td><span class="${r.status === "ok" ? "pill-ok" : (r.status === "running" ? "pill-tag" : "pill-err")}">${esc(r.status)}</span></td>
                    <td class="mono">${r.keywords_count}</td>
                    <td class="mono">${r.fetched_count}</td>
                    <td class="mono">${r.filtered_short_lived}</td>
                    <td class="mono">${r.filtered_noise}</td>
                    <td class="mono">${r.dedup_merged_count}</td>
                    <td class="mono"><strong>${r.downloaded_new_count}</strong></td>
                    <td class="mono">${r.ai_tagged_count}</td>
                    <td class="small muted">${esc(r.error_message || "正常")}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        ` : ""}
      </div>

      <form id="form-tech-scrapers" class="grid-2">
        <div class="stage-box">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <span class="sub-title">ScrapeCreators 密钥与分流代理配置</span>
            <div class="chip-row">
              <button type="button" id="btn-tech-test-proxy" class="lumi-btn lumi-btn--tonal lumi-btn--small">🧪 实测代理连 FB 图床速度</button>
              <button type="button" id="btn-tech-test-scraper" class="lumi-btn lumi-btn--tonal lumi-btn--small">实测 ScrapeCreators 连通性</button>
            </div>
          </div>
          <div class="form-grid">
            <div class="field">
              <label>当前主用公开资料库通道</label>
              <select class="input" name="default_provider" id="sel-tech-def-prov">
                <option value="scrapecreators" ${sc.default_provider !== "apify" ? "selected" : ""}>ScrapeCreators (Meta Ad Library 实时搜索 + 8维穿透 · 主用)</option>
                <option value="apify" ${sc.default_provider === "apify" ? "selected" : ""}>Apify (备选批量爬虫)</option>
              </select>
            </div>
            <div class="field">
              <label>海外媒体与无头截图代理地址 (支持 http:// 与 socks5://，账密自动掩码)</label>
              <input class="input mono" id="inp-tech-media-proxy" name="media_proxy_url" value="${esc(sc.media_proxy_url ?? "http://127.0.0.1:8800")}" placeholder="http://127.0.0.1:8800 或 socks5://账号:密码@主机:端口（留空直连）">
            </div>
          </div>

          <div class="recessed-box">
            <div class="row-between small">
              <strong>1. ScrapeCreators 主通道（已存密钥：${esc(provs.scrapecreators?.masked_key || "未配置")}）</strong>
              <label><input type="checkbox" name="sc_enabled" ${provs.scrapecreators?.enabled !== false ? "checked" : ""}>启用</label>
            </div>
            <input class="input" type="password" name="sc_key" placeholder="输入新的 x-api-key（留空保持已存密钥不变）">
            <input class="input mono small" name="sc_url" value="${esc(provs.scrapecreators?.base_url || "https://api.scrapecreators.com/v1/facebook/adLibrary/search/ads")}">
            <div class="small muted">架构说明：API 搜索默认走高速直连长连接池（约 3 秒首屏），海外 CDN 视频图片与落地页无头 Chrome 长截图自动走上方本机代理端口。</div>
          </div>

          <div class="recessed-box">
            <div class="row-between small">
              <strong>2. Apify 备选通道（已存：${esc(provs.apify?.masked_key || "未配置")}）</strong>
              <label><input type="checkbox" name="ap_enabled" ${provs.apify?.enabled ? "checked" : ""}>启用</label>
            </div>
            <input class="input" type="password" name="ap_token" placeholder="Apify API Token（留空保持原值）">
            <input class="input mono small" name="ap_actor" value="${esc(provs.apify?.actor_id || "apify/facebook-ads-scraper")}">
          </div>

          <div class="recessed-box">
            <div class="sub-title">TECH 运维账号改密（当前账号：${esc(sc.tech_account?.username || "tech")}）</div>
            <input class="input" type="password" name="tech_password" placeholder="输入新密码以更新（留空不改）">
          </div>
        </div>

        <div class="stage-box">
          <span class="sub-title">手动批处理排噪词库（定时轮询已默认关闭）</span>
          <div class="form-grid">
            <div class="field">
              <label><input type="checkbox" name="ai_auto_tag" ${plan.ai_auto_tag !== false ? "checked" : ""}> 手动批处理新图自动调用 Vision AI 打标</label>
            </div>
            <div class="field"><label>pHash 去重归并阈值 (0.5~1.0)</label><input class="input" type="number" step="0.01" min="0.5" max="1" name="phash_dedup_threshold" value="${plan.phash_dedup_threshold ?? 0.90}"></div>
          </div>
          <div class="field">
            <label>预设行业参考关键词（每行一个）</label>
            <textarea class="input" rows="6" name="watch_keywords">${esc((plan.watch_keywords || []).join("\n"))}</textarea>
          </div>
          <div class="field">
            <label>美妆/日化负向排噪过滤词（每行一个）</label>
            <textarea class="input" rows="5" name="exclude_noise_keywords">${esc((plan.exclude_noise_keywords || []).join("\n"))}</textarea>
          </div>
          <button type="submit" class="lumi-btn lumi-btn--accent" style="justify-content:center;">保存 ScrapeCreators 密钥与代理配置</button>
        </div>
      </form>
    `;

    document.getElementById("btn-tech-refresh-runs").addEventListener("click", async () => {
      STATE.techOverview = await api("/api/tech/overview");
      renderTechScrapers();
    });

    document.getElementById("btn-tech-run-now").addEventListener("click", async e => {
      const btn = e.currentTarget;
      try {
        await withAiLoading(btn, {
          label: "启动手动采集中",
          stages: [
            "正在拉取同行广告流并执行 pHash 归并去重…",
            "正在调度多模态模型对新增原图进行视觉打标…",
          ],
        }, async () => {
          const r = await api("/api/tech/scrapers/run", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ async_bg: true }),
          });
          toast(r.note || "手动采集任务已在后台启动");
          setTimeout(async () => {
            if (STATE.activeTab === "tech_scrapers") {
              STATE.techOverview = await api("/api/tech/overview");
              renderTechScrapers();
            }
          }, 2500);
        });
      } catch (err) {
        toast(err.message);
      }
    });

    document.getElementById("btn-tech-test-proxy")?.addEventListener("click", async e => {
      const btn = e.currentTarget;
      const proxyVal = document.getElementById("inp-tech-media-proxy")?.value ?? "";
      try {
        await withAiLoading(btn, {
          label: "实测代理连 FB 图床中",
          stages: ["正在检测代理端口与 Meta 图床（fbcdn.net）HTTPS 握手延迟…"],
        }, async () => {
          const r = await api("/api/tech/scrapers/test-proxy", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ media_proxy_url: proxyVal }),
          });
          if (r.ok) {
            const warmPart = r.warm_ms != null ? `热复用RTT ${r.warm_ms}ms · ` : "";
            const verPart = r.http_version ? ` · ${r.http_version}` : "";
            toast(`✅ 代理可用 (${r.proxy_masked}) · ${warmPart}首连 ${r.total_ms}ms${verPart}${r.tcp_ms != null ? ` (本地TCP ${r.tcp_ms}ms)` : ""}`);
          } else {
            toast(`❌ 代理测速失败：${r.error || "连接超时"}`);
          }
        });
      } catch (err) { toast(err.message); }
    });

    document.getElementById("btn-tech-test-scraper").addEventListener("click", async e => {
      const btn = e.currentTarget;
      const prov = document.getElementById("sel-tech-def-prov").value || "scrapecreators";
      try {
        await withAiLoading(btn, {
          label: `测试 ${prov} 连通中`,
          stages: [`正在测试 ${prov} 通道单条拉取连通性与响应延迟…`],
        }, async () => {
          const r = await api("/api/tech/scrapers/test", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ provider: prov, keyword: "Lyophilized Peptides", country: "US" }),
          });
          if (r.ok) {
            toast(`连通正常 (${r.provider}) · 延迟 ${r.latency_ms}ms · 返回 ${r.fetched_count} 条样本`);
          } else {
            toast(`连通失败 (${r.provider})：${r.error}`);
          }
        });
      } catch (err) { toast(err.message); }
    });

    document.getElementById("form-tech-scrapers").addEventListener("submit", async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const payload = {
        default_provider: fd.get("default_provider") || "scrapecreators",
        media_proxy_url: fd.get("media_proxy_url") ?? "http://127.0.0.1:8800",
        auto_fallback: false,
        providers: {
          searchapi: { enabled: false },
          scrapecreators: { enabled: Boolean(fd.get("sc_enabled")), api_key: fd.get("sc_key") || "", base_url: fd.get("sc_url") || "" },
          apify: { enabled: Boolean(fd.get("ap_enabled")), api_token: fd.get("ap_token") || "", actor_id: fd.get("ap_actor") || "" },
        },
        collection_plan: {
          schedule_enabled: false,
          ai_auto_tag: Boolean(fd.get("ai_auto_tag")),
          phash_dedup_threshold: Number(fd.get("phash_dedup_threshold") || 0.90),
          watch_keywords: fd.get("watch_keywords") || "",
          exclude_noise_keywords: fd.get("exclude_noise_keywords") || "",
        },
        tech_account: {
          password: fd.get("tech_password") || "",
        },
      };
      try {
        await api("/api/tech/scrapers/config", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        STATE.techOverview = await api("/api/tech/overview");
        toast("ScrapeCreators 密钥与分流代理配置已保存生效");
        renderTechScrapers();
      } catch (err) { toast(err.message); }
    });
  }

  function renderTechAiConfig() {
    const main = document.getElementById("app-main");
    const ai = STATE.techOverview?.ai_engine || {};
    const bridges = STATE.techOverview?.external_bridges || {};
    const scrm = bridges.scrm || {};
    main.innerHTML = `
      <form id="form-tech-llm" class="stage-box" style="max-width:900px;">
        <div class="row-between">
          <h2 class="section-title">双协议 AI 大模型路由配置（TECH 独占）</h2>
          <span class="${ai.active ? "pill-ok" : "pill-warn"}">${ai.active ? esc(ai.provider_label_cn) + " · " + esc(ai.model || "") + " 在线" : "未配 Key · 本地规则引擎运行"}</span>
        </div>
        <div class="small muted">此处配置的文本/多模态模型与 API Key 供全系统共享调用（统一使用 <code>x-goog-api-key</code> 请求头鉴权，严禁拼接 URL）；主管与投手界面物理隐藏密钥。站内生图功能已永久下线，仅保留改图提示词文本生成。</div>
        <div class="form-grid">
          <div class="field">
            <label>协议类型</label>
            <select class="input" name="provider">
              <option value="openai_compatible" ${ai.provider === "openai_compatible" ? "selected" : ""}>OpenAI 兼容协议 (/chat/completions)</option>
              <option value="gemini_native" ${ai.provider !== "openai_compatible" ? "selected" : ""}>Google Gemini 原生协议</option>
            </select>
          </div>
          <div class="field"><label>API Base URL</label><input class="input" name="base_url" value="${esc(ai.base_url || (ai.provider === "openai_compatible" ? "https://api.openai.com/v1" : "https://generativelanguage.googleapis.com"))}"></div>
          <div class="field"><label>日常/多模态模型 (vision/model)</label><input class="input" list="dl-ai-vision-models" name="model" value="${esc(ai.model || (ai.provider === "openai_compatible" ? "gpt-6.2-astra" : "gemini-4-neon"))}"></div>
          <div class="field"><label>深度推理模型 (pro_model · 复盘/策略/周月报)</label><input class="input" list="dl-ai-pro-models" name="pro_model" value="${esc(ai.pro_model || (ai.provider === "openai_compatible" ? "gpt-6.2-astra" : "gemini-4-carbon"))}"></div>
          <div class="field"><label>极速预生成模型 (fast_model)</label><input class="input" list="dl-ai-fast-models" name="fast_model" value="${esc(ai.fast_model || (ai.provider === "openai_compatible" ? "gpt-4.1" : "gemini-4-hydrogen"))}"></div>
          <div class="field"><label>最大思考+输出 Token 上限 (max_completion_tokens)</label><input class="input mono" type="number" step="1024" min="2048" max="32768" name="max_completion_tokens" value="${ai.max_completion_tokens ?? 16384}"></div>
          <datalist id="dl-ai-vision-models">
            <option value="gemini-4-neon">Gemini 4 Neon (推荐多模态主力 · 65K Out)</option>
            <option value="gemini-4-carbon">Gemini 4 Carbon (深度多模态)</option>
            <option value="gemini-4-argon">Gemini 4 Argon (旗舰推理 · 1M In / 32K Out)</option>
            <option value="gemini-4-hydrogen">Gemini 4 Hydrogen (极速轻量)</option>
            <option value="gemini-3.8-flash">Gemini 3.8 Flash</option>
            <option value="gpt-6.2-astra">OpenAI GPT-6.2 Astra</option>
          </datalist>
          <datalist id="dl-ai-pro-models">
            <option value="gemini-4-carbon">Gemini 4 Carbon (深度复盘主力 · 32K Out)</option>
            <option value="gemini-4-argon">Gemini 4 Argon (最高阶旗舰推理 · 1M In / 32K Out)</option>
            <option value="gemini-3.1-pro-preview">Gemini 3.1 Pro Preview (65K Out)</option>
            <option value="gemini-4-neon">Gemini 4 Neon</option>
            <option value="gpt-6.2-astra">OpenAI GPT-6.2 Astra</option>
          </datalist>
          <datalist id="dl-ai-fast-models">
            <option value="gemini-4-hydrogen">Gemini 4 Hydrogen (极速秒答 · LOW Thinking)</option>
            <option value="gemini-4-neon">Gemini 4 Neon</option>
            <option value="gemini-3.8-flash">Gemini 3.8 Flash</option>
            <option value="gpt-4.1">OpenAI GPT-4.1</option>
          </datalist>
          <div class="field">
            <label>日常/视觉思考深度 (reasoning_effort)</label>
            <select class="input" name="reasoning_effort">
              ${[["low", "low · 极速低延迟"], ["medium", "medium · 均衡推荐"], ["high", "high · 深度思考"], ["xhigh", "xhigh · 极限推理"]].map(([v, l]) => `<option value="${v}" ${(ai.reasoning_effort || "medium") === v ? "selected" : ""}>${l}</option>`).join("")}
            </select>
          </div>
          <div class="field">
            <label>深度复盘思考深度 (pro_reasoning_effort)</label>
            <select class="input" name="pro_reasoning_effort">
              ${[["low", "low · 极速"], ["medium", "medium · 均衡"], ["high", "high · 深度推荐"], ["xhigh", "xhigh · 极限推理"]].map(([v, l]) => `<option value="${v}" ${(ai.pro_reasoning_effort || "high") === v ? "selected" : ""}>${l}</option>`).join("")}
            </select>
          </div>
          <div class="field"><label>采样温度 (${esc(ai.temperature_note_cn || "1.0")})</label><input class="input" type="number" step="0.05" min="0" max="2" name="temperature" value="${ai.temperature ?? 1.0}"></div>
          <div class="field">
            <label>多模态审图精度 (image_detail)</label>
            <select class="input" name="image_detail">
              <option value="high" ${(ai.image_detail || "high") === "high" ? "selected" : ""}>high · 高清切片</option>
              <option value="auto" ${ai.image_detail === "auto" ? "selected" : ""}>auto · 自动</option>
              <option value="low" ${ai.image_detail === "low" ? "selected" : ""}>low · 低清省流</option>
            </select>
          </div>
        </div>
        <div class="field"><label>API Key（当前：${esc(ai.masked_key || "未设置")}）</label><input class="input" type="password" name="api_key" placeholder="留空保持现有密钥不变"></div>
        <div class="chip-row">
          <button type="submit" class="lumi-btn lumi-btn--accent">保存大模型配置</button>
          <button type="button" id="btn-tech-test-ai" class="lumi-btn lumi-btn--tonal">测试 AI 连通与延迟</button>
        </div>
      </form>

      <form id="form-tech-bridges" class="stage-box" style="max-width:900px; margin-top:14px;">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div>
            <h2 class="section-title" style="margin:0;">外部平台桥接配置（SCRM 客户对话缓冲区）</h2>
            <div class="small muted">密钥仅做掩码回显，且零财务金额字段；广告账户已切换为纯站内手动维护模式，不再依赖外部账号中心同步。</div>
          </div>
          <div class="chip-row">
            <span class="${scrm.configured ? "pill-ok" : "pill-muted"}">SCRM 缓冲区：${scrm.configured ? "已配置" : "待配置"}</span>
          </div>
        </div>

        <div class="recessed-box" style="gap:8px;">
          <strong>外部 SCRM 平台缓冲区（客户对话定期 + 手动增量拉取）</strong>
          <div class="form-grid">
            <div class="field">
              <label>SCRM_BASE_URL</label>
              <input class="input mono" name="scrm_base_url" value="${esc(scrm.base_url || "")}" placeholder="https://scrm.internal.example.com">
            </div>
            <div class="field">
              <label>SCRM_API_KEY（当前：${esc(scrm.masked_api_key || "未设置")}）</label>
              <input class="input" type="password" name="scrm_api_key" placeholder="留空保持现有密钥不变">
            </div>
            <div class="field">
              <label>SCRM_HMAC_SECRET（当前：${esc(scrm.masked_hmac_secret || "未设置")}）</label>
              <input class="input" type="password" name="scrm_hmac_secret" placeholder="留空保持现有签名密钥不变">
            </div>
            <div class="field">
              <label>定时拉取周期 SCRM_AUTO_PULL_MINUTES</label>
              <input class="input mono" type="number" min="5" max="1440" name="scrm_auto_pull_minutes" value="${scrm.auto_pull_minutes ?? 30}">
            </div>
          </div>
        </div>

        <div class="chip-row">
          <button type="submit" class="lumi-btn lumi-btn--accent">保存 SCRM 桥接配置</button>
        </div>
      </form>
    `;

    const llmForm = document.getElementById("form-tech-llm");
    const provSel = llmForm.querySelector('select[name="provider"]');
    if (provSel) {
      provSel.addEventListener("change", () => {
        const isOai = provSel.value === "openai_compatible";
        const baseEl = llmForm.querySelector('input[name="base_url"]');
        const modEl = llmForm.querySelector('input[name="model"]');
        const proEl = llmForm.querySelector('input[name="pro_model"]');
        const fastEl = llmForm.querySelector('input[name="fast_model"]');
        if (baseEl && (baseEl.value.includes("openai.com") || baseEl.value.includes("googleapis.com") || !baseEl.value.trim())) {
          baseEl.value = isOai ? "https://api.openai.com/v1" : "https://generativelanguage.googleapis.com";
        }
        if (modEl && (modEl.value.startsWith("gpt-") || modEl.value.startsWith("gemini-"))) {
          modEl.value = isOai ? "gpt-6.2-astra" : "gemini-4-neon";
        }
        if (proEl && (proEl.value.startsWith("gpt-") || proEl.value.startsWith("gemini-"))) {
          proEl.value = isOai ? "gpt-6.2-astra" : "gemini-4-carbon";
        }
        if (fastEl && (fastEl.value.startsWith("gpt-") || fastEl.value.startsWith("gemini-"))) {
          fastEl.value = isOai ? "gpt-4.1" : "gemini-4-hydrogen";
        }
      });
    }

    llmForm.addEventListener("submit", async e => {
      e.preventDefault();
      const body = Object.fromEntries(new FormData(e.target).entries());
      try {
        await api("/api/ai/config", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
        STATE.techOverview = await api("/api/tech/overview");
        toast("AI 引擎配置已热更新");
        renderTechAiConfig();
      } catch (err) { toast(err.message); }
    });

    document.getElementById("btn-tech-test-ai").addEventListener("click", async e => {
      const btn = e.currentTarget;
      const body = Object.fromEntries(new FormData(document.getElementById("form-tech-llm")).entries());
      try {
        await withAiLoading(btn, {
          label: "实测 AI 连通中",
          bannerHost: document.getElementById("form-tech-llm"),
          stages: ["正在向大模型网关发起真实推理握手并实测首包延迟…"],
        }, async () => {
          const r = await api("/api/ai/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
          toast(r.ok ? `连通成功：${r.model} · 延迟 ${r.latency_ms}ms` : `连通失败：${r.error || "未知错误"}`);
        });
      } catch (err) { toast(err.message); }
    });

    document.getElementById("form-tech-bridges")?.addEventListener("submit", async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const payload = {
        scrm: {
          base_url: String(fd.get("scrm_base_url") || "").trim(),
          api_key: String(fd.get("scrm_api_key") || "").trim(),
          hmac_secret: String(fd.get("scrm_hmac_secret") || "").trim(),
          auto_pull_minutes: Number(fd.get("scrm_auto_pull_minutes") || 30),
        },
      };
      try {
        await api("/api/tech/integrations-config", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        STATE.techOverview = await api("/api/tech/overview");
        toast("✅ SCRM 桥接配置已热更新（密钥已掩码保护）");
        renderTechAiConfig();
      } catch (err) { toast("保存失败：" + err.message); }
    });
  }

  function renderTechSiteHealth() {
    const main = document.getElementById("app-main");
    const sites = STATE.techOverview?.sites_tech_health || [];
    const activeBuyers = STATE.techOverview?.active_buyers || [];
    const topo = STATE.techOverview?.topology_health || null;
    const topoHtml = topo ? `
      <div class="stage-box">
        <div class="row-between">
          <div>
            <h2 class="section-title">全站数据拓扑单主干连通性自检（零孤岛 · 零双头引擎）</h2>
            <div class="small muted">只读扫描全库 ${topo.active_tables_count} 张活跃表上下游读写链路与已清退死表状态，100% 物理剥离商业金额数据。</div>
          </div>
          <span class="${topo.healthy ? "pill-ok" : "pill-err"}">${topo.healthy ? "✅ 全链路 100% 焊通健康" : "⚠️ 发现拓扑告警"}</span>
        </div>
        <div class="kpi-grid">
          <div class="recessed-box small"><strong>活跃主干表数：</strong><span class="mono">${topo.active_tables_count}</span> 张</div>
          <div class="recessed-box small"><strong>废弃孤岛表清退：</strong><span class="${topo.retired_dead_tables_purged ? "pill-ok" : "pill-err"}">${topo.retired_dead_tables_purged ? "已物理清除 4 张死表" : "存在残留"}</span></div>
          <div class="recessed-box small"><strong>旧双头引擎清退：</strong><span class="${topo.retired_dual_engines_purged ? "pill-ok" : "pill-err"}">${topo.retired_dual_engines_purged ? "唯一赛马单脑运行" : "存在双轨残留"}</span></div>
          <div class="recessed-box small"><strong>有进无出/无源孤表：</strong><span class="mono">${(topo.isolated_write_only_tables || []).length + (topo.orphan_no_writer_tables || []).length}</span> 张</div>
        </div>
      </div>
    ` : "";

    const siteBrandAssignHtml = `
      <div class="stage-box" id="tech-site-brand-manager">
        <div class="row-between" style="flex-wrap:wrap; gap:6px;">
          <div>
            <h2 class="section-title">独立站、对客品牌(蓝V)与主责分配（技术运维统一维护 · 零财务脱敏）</h2>
            <div class="small muted">共牌验证期各站对客品牌可统一填 <code>VialCove</code>（过审域名仅给 Meta 看）；后续切换每人独立蓝V时，直接修改「对客品牌(蓝V)」并勾选「🔒独占蓝V防串牌」即可自动防串牌（站点日预算上限仍由主管在全盘数据总览独立核定）</div>
          </div>
          <span class="pill-tag">恒定结算周期：每日 00:00 美西(UTC-8) / 16:00 北京</span>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>站点</th><th>站点名称 / 对客品牌(蓝V) / Meta域名</th><th>受众年龄 / 斗篷版位</th><th>主责投手</th><th>状态</th><th>操作</th></tr></thead>
            <tbody>
              ${sites.map(s => `
                <tr data-tech-site-row="${esc(s.site_id)}">
                  <td class="mono" translate="no"><strong>${esc(s.site_id)}</strong></td>
                  <td style="min-width:250px;">
                    <input class="input" style="padding:4px 7px; font-size:12px; margin-bottom:4px;" data-tsf="site_display_name" value="${esc(s.site_display_name)}" title="内部站点显示名">
                    <div style="display:flex; gap:5px; align-items:center; margin-bottom:4px;">
                      <input class="input" style="flex:1; padding:4px 7px; font-size:12px;" data-tsf="current_brand_name" value="${esc(s.current_brand_name || "VialCove")}" placeholder="对客品牌/蓝V名" title="给客户看的产品品牌 / 蓝V品牌名">
                      <input class="input mono" style="flex:1.15; padding:4px 7px; font-size:12px;" data-tsf="active_clean_domain" value="${esc(s.domain || "")}" placeholder="Meta过审域名" title="给 Meta 审核看的过审跳转域名">
                    </div>
                    <div><label class="small" title="开启后严格要求本站素材瓶贴/Logo必须为当前对客品牌，禁止混用共牌期 VialCove 或兄弟站品牌"><input type="checkbox" data-tsf="enforce_exclusive_brand" ${s.enforce_exclusive_brand ? "checked" : ""}> 🔒 独占蓝V防串牌（禁混用共牌/他站品牌）</label></div>
                  </td>
                  <td>
                    <input class="input mono" style="width:92px; padding:4px 7px; font-size:12px; margin-bottom:4px;" data-tsf="default_age_range" value="${esc(s.default_age_range || "30-65+")}" placeholder="30-65+">
                    <div><label class="small"><input type="checkbox" data-tsf="has_cloak_enabled" ${s.has_cloak_enabled !== false ? "checked" : ""}> 斗篷锁移动版位</label></div>
                  </td>
                  <td>
                    <select class="input" style="width:128px; padding:4px 6px; font-size:12px;" data-tsf="primary_user_id">
                      <option value="">(未指派)</option>
                      ${activeBuyers.map(b => `<option value="${esc(b.user_id)}" ${s.primary_user_id === b.user_id ? "selected" : ""}>${esc(b.display_name)} (${esc(b.buyer_code)})</option>`).join("")}
                    </select>
                  </td>
                  <td>
                    <select class="input" style="width:136px; padding:4px 6px; font-size:12px; margin-bottom:4px;" data-tsf="site_status">
                      <option value="ACTIVE" ${(s.site_status || "ACTIVE") === "ACTIVE" ? "selected" : ""}>正常在投 (ACTIVE)</option>
                      <option value="WARMING" ${s.site_status === "WARMING" ? "selected" : ""}>养站预热 (WARMING)</option>
                      <option value="RETIRED_LEGACY" ${s.site_status === "RETIRED_LEGACY" ? "selected" : ""}>历史老站只读</option>
                    </select>
                    <div><label class="small"><input type="checkbox" data-tsf="is_active" ${s.is_active ? "checked" : ""}> 启用</label></div>
                  </td>
                  <td><button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-tech-save-site="${esc(s.site_id)}">保存</button></td>
                </tr>
              `).join("") || '<tr><td colspan="6" class="muted">暂无站点记录</td></tr>'}
            </tbody>
          </table>
        </div>
        <form id="form-tech-add-site" class="recessed-box">
          <div class="sub-title">新增独立站（支持共牌或独立蓝V品牌）</div>
          <div class="form-grid">
            <input class="input" name="site_display_name" placeholder="站点名称（如 阿杰主力站）" required>
            <input class="input" name="current_brand_name" placeholder="对客品牌/蓝V名（默认 VialCove）" value="VialCove" required>
            <input class="input mono" name="active_clean_domain" placeholder="Meta过审域名（如 dalhoben.com）" required>
            <input class="input mono" name="default_age_range" placeholder="年龄范围（如 30-65+）" value="30-65+">
            <select class="input" name="primary_user_id">
              <option value="">指派主责投手（可选）</option>
              ${activeBuyers.map(b => `<option value="${esc(b.user_id)}">${esc(b.display_name)} (${esc(b.buyer_code)})</option>`).join("")}
            </select>
          </div>
          <div style="display:flex; flex-wrap:wrap; gap:14px;">
            <label class="small"><input type="checkbox" name="has_cloak_enabled" checked> 开启斗篷防护（强制手动版位：仅移动设备 Facebook + Instagram）</label>
            <label class="small"><input type="checkbox" name="enforce_exclusive_brand"> 🔒 开启独立蓝V品牌独占核验（禁混用共牌或他站品牌）</label>
          </div>
          <button type="submit" class="lumi-btn lumi-btn--tonal lumi-btn--small" style="align-self:flex-start;">+ 新增站点</button>
        </form>
      </div>
    `;

    main.innerHTML = `
      ${topoHtml}
      ${_renderUnpaidThreeBucketRadarCard(STATE.techOverview?.unpaid_three_bucket_radar, true)}
      ${siteBrandAssignHtml}
      <div class="stage-box">
        <div class="row-between">
          <div>
            <h2 class="section-title">站点双桥接口配置与技术健康面板（peptide-core ≥ 0.34.13 · 零财务物理脱敏）</h2>
            <div class="small muted">支持一键导入 VialCove 总后台「复制整份配置」JSON（stores 数组），或逐站维护 X-AdBrain-Site、base_url 与 HMAC 密钥（服务端独占存储，绝不下发前端）。</div>
          </div>
          <span class="pill-ok">共 ${sites.length} 个站点</span>
        </div>
        <details class="recessed-box" style="margin-bottom:10px;">
          <summary style="cursor:pointer; font-weight:700; font-size:13px;">📥 一键粘贴总后台「Ad Brain 接口 → 复制整份配置」JSON（支持多店铺自动匹配/建站与逐站验签）</summary>
          <div style="display:flex; flex-direction:column; gap:8px; margin-top:8px;">
            <textarea id="txt-import-stores-json" class="input mono small" rows="6" placeholder='{"stores":[{"store":"老毛","site":"korgavex.com","base_url":"https://www.korgavex.com/wp-json/peptide/v1/adbrain/","secret":"64位十六进制密钥"}]}'></textarea>
            <div class="chip-row">
              <label class="small"><input type="checkbox" id="chk-import-autotest" checked> 导入后立即对每家店执行 GET options 验签测试</label>
              <button type="button" id="btn-import-stores-json" class="lumi-btn lumi-btn--accent lumi-btn--small">导入整份配置</button>
            </div>
          </div>
        </details>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>站点 ID</th><th>站点名称 / 域名 / 时区</th><th>双桥连通与耗时</th>
                <th>最后同步与漏参报警</th><th>双桥 site / base_url / 密钥维护</th><th>操作</th>
              </tr>
            </thead>
            <tbody>
              ${sites.map(s => {
                const stPill = s.bridge_last_status === "OK" ? "pill-ok" : (s.bridge_last_status === "ERROR" ? "pill-err" : "pill-warn");
                const leakCount = (s.unreg_ads_count || 0) + (s.missing_param_ads_count || 0);
                return `
                <tr>
                  <td class="mono"><strong>${esc(s.site_id)}</strong><div class="small muted">${esc(s.bridge_mode || "LOCAL_MOCK")}</div></td>
                  <td>
                    ${esc(s.site_display_name)}
                    <div class="small muted mono">${esc(s.domain)}</div>
                    <div class="small muted">时区: <span class="mono">${esc(s.store_timezone || "待拉取")}</span> · CAPI: ${esc(s.capi_slot)}</div>
                  </td>
                  <td class="small">
                    <span class="${stPill}">${esc(s.bridge_last_status || "NEVER")}</span>
                    ${s.bridge_last_latency_ms != null ? `<span class="mono muted">${s.bridge_last_latency_ms}ms</span>` : ""}
                    <div class="muted" style="margin-top:3px;">${esc(s.diagnostic_note)}</div>
                  </td>
                  <td class="small">
                    <div class="mono muted">${esc((s.bridge_last_sync_at || "未同步").slice(0, 16).replace("T", " "))}</div>
                    <div>
                      <span class="${leakCount > 0 || s.untagged_alert ? "pill-err" : "pill-ok"}">
                        未登记 ${s.unreg_ads_count || 0} · 漏参 ${s.missing_param_ads_count || 0} · 未带参 ${Number(s.untagged_share_pct || 0).toFixed(1)}%
                      </span>
                      ${Number(s.noise_unreg_count || 0) > 0 ? `<div class="muted" style="margin-top:2px;">已过滤爬虫/0流量噪音 ${Number(s.noise_unreg_count)} 条</div>` : ""}
                    </div>
                  </td>
                  <td>
                    <div style="display:flex; flex-direction:column; gap:4px; min-width:250px;">
                      <input class="input mono small" data-br-sitekey="${esc(s.site_id)}" value="${esc(s.bridge_site_key || "")}" placeholder="X-AdBrain-Site (如 korgavex.com)">
                      <input class="input mono small" data-br-url="${esc(s.site_id)}" value="${esc(s.store_api_base_url || "")}" placeholder="https://www.店铺域名/wp-json/peptide/v1/adbrain/">
                      <input class="input mono small" type="password" data-br-secret="${esc(s.site_id)}" value="" placeholder="${s.has_bridge_secret ? "已配置密钥（留空则保持不变）" : "填入独立站 64位十六进制密钥"}">
                    </div>
                  </td>
                  <td>
                    <div class="chip-row" style="flex-direction:column; align-items:stretch;">
                      <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-br-save="${esc(s.site_id)}">保存配置</button>
                      <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-br-test="${esc(s.site_id)}">测试验签</button>
                      <button type="button" class="lumi-btn lumi-btn--small" data-br-sync="${esc(s.site_id)}">同步检查</button>
                    </div>
                  </td>
                </tr>
              `;
              }).join("") || '<tr><td colspan="6" class="muted">暂无站点记录</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;

    document.getElementById("form-tech-add-site")?.addEventListener("submit", async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = Object.fromEntries(fd.entries());
      body.has_cloak_enabled = fd.has("has_cloak_enabled") ? 1 : 0;
      body.enforce_exclusive_brand = fd.has("enforce_exclusive_brand") ? 1 : 0;
      try {
        const r = await api("/api/tech/sites", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        STATE.techOverview = await api("/api/tech/overview");
        toast(`已新增独立站 ${r.site_id}`);
        renderTechSiteHealth();
      } catch (err) { toast("新增站点失败：" + err.message); }
    });

    main.querySelectorAll("[data-tech-save-site]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const sid = btn.getAttribute("data-tech-save-site");
        const tr = main.querySelector(`tr[data-tech-site-row="${CSS.escape(sid)}"]`);
        if (!tr) return;
        const payload = { site_id: sid };
        tr.querySelectorAll("[data-tsf]").forEach(inp => {
          const k = inp.getAttribute("data-tsf");
          if (inp.type === "checkbox") payload[k] = inp.checked ? 1 : 0;
          else payload[k] = inp.value;
        });
        try {
          await api("/api/tech/sites", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          STATE.techOverview = await api("/api/tech/overview");
          toast(`站点 ${sid} 品牌、域名与主责配置已更新`);
          renderTechSiteHealth();
        } catch (err) { toast("保存失败：" + err.message); }
      });
    });

    document.getElementById("btn-import-stores-json")?.addEventListener("click", async () => {
      const rawTxt = document.getElementById("txt-import-stores-json")?.value.trim() || "";
      const autoTest = Boolean(document.getElementById("chk-import-autotest")?.checked);
      if (!rawTxt) { toast("请先粘贴从总后台复制的整份配置 JSON"); return; }
      toast("正在导入多店铺配置…");
      try {
        const res = await api("/api/tech/bridge/import-stores-json", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ raw_json: rawTxt, auto_create_missing: true, auto_test: autoTest }),
        });
        STATE.techOverview = await api("/api/tech/overview");
        toast(`成功导入 ${res.imported_count || 0} 家店铺接口配置`);
        renderTechSiteHealth();
      } catch (err) { toast("导入失败：" + err.message); }
    });

    main.querySelectorAll("[data-br-save]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.brSave;
        const siteKeyInp = main.querySelector(`[data-br-sitekey="${CSS.escape(sid)}"]`);
        const urlInp = main.querySelector(`[data-br-url="${CSS.escape(sid)}"]`);
        const secInp = main.querySelector(`[data-br-secret="${CSS.escape(sid)}"]`);
        try {
          await api(`/api/tech/sites/${encodeURIComponent(sid)}/bridge-config`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              bridge_site_key: siteKeyInp ? siteKeyInp.value.trim() : "",
              store_api_base_url: urlInp ? urlInp.value.trim() : "",
              store_api_hmac_secret: secInp ? secInp.value.trim() : "",
            }),
          });
          STATE.techOverview = await api("/api/tech/overview");
          toast(`站点 ${sid} 双桥接口配置已保存`);
          renderTechSiteHealth();
        } catch (err) { toast("保存失败：" + err.message); }
      });
    });

    main.querySelectorAll("[data-br-test]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.brTest;
        toast(`正在测试 ${sid} 双桥 HMAC 验签…`);
        try {
          const r = await api(`/api/tech/sites/${encodeURIComponent(sid)}/bridge-test`, { method: "POST" });
          STATE.techOverview = await api("/api/tech/overview");
          toast(r.ok ? (r.message_cn || "双桥连通正常") : (r.error_cn || "验签失败"));
          renderTechSiteHealth();
        } catch (err) { toast("测试失败：" + err.message); }
      });
    });

    main.querySelectorAll("[data-br-sync]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.brSync;
        toast(`正在同步 ${sid} 独立站技术状态…`);
        try {
          const r = await api(`/api/tech/sites/${encodeURIComponent(sid)}/bridge-sync`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ days: 7, mode: "last" }),
          });
          STATE.techOverview = await api("/api/tech/overview");
          toast(`同步完成：素材目录 ${r.catalog_creatives_synced || 0} · 漏参 ${r.missing_param_ads_count || 0}`);
          renderTechSiteHealth();
        } catch (err) { toast("同步失败：" + err.message); }
      });
    });
  }

  // =========================================================================
  // PROTOTYPE 1: 主动复盘分析 + 本地 SQLite 双螺旋持久记忆 + 后台断线续流
  // =========================================================================
  function _saveActiveReviewSessId(sid) {
    try {
      if (!STATE.user?.user_id) return;
      const k = `adbrain_active_review_sess_${STATE.user.user_id}`;
      if (sid) localStorage.setItem(k, sid);
      else localStorage.removeItem(k);
    } catch (_) {}
  }

  function _detachActiveReviewStream() {
    if (STATE.reviewStreamAbort) {
      try { STATE.reviewStreamAbort.abort(); } catch (_) {}
      STATE.reviewStreamAbort = null;
    }
    STATE.activeReviewStreamSid = null;
  }

  function _upsertReviewSessionSummary(sessObj, { isRunning = false, stageCn = "" } = {}) {
    if (!sessObj || !sessObj.session_id) return;
    const sid = sessObj.session_id;
    const list = Array.isArray(STATE.reviewSessions) ? [...STATE.reviewSessions] : [];
    const idx = list.findIndex(x => x.session_id === sid);
    const msgs = Array.isArray(sessObj.messages) ? sessObj.messages : [];
    const lastNonEmpty = [...msgs].reverse().find(m => String(m.content_md || "").trim());
    const preview = lastNonEmpty
      ? String(lastNonEmpty.content_md).replace(/[#*`>|_\-\[\]()]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 52)
      : (stageCn || "正在后台生成中…");
    const entry = {
      ...(idx >= 0 ? list[idx] : {}),
      session_id: sid,
      user_id: sessObj.user_id || STATE.user?.user_id || "",
      display_name: (idx >= 0 ? list[idx].display_name : STATE.user?.display_name) || "",
      role: sessObj.role || STATE.user?.role || "BUYER",
      title_cn: sessObj.title_cn || "实盘复盘对话",
      msg_count: msgs.length || (idx >= 0 ? list[idx].msg_count : 1),
      last_preview: preview,
      is_running: isRunning,
      run_status: isRunning ? "RUNNING" : "IDLE",
      run_stage_cn: isRunning ? (stageCn || "正在后台生成中…") : null,
      created_at: sessObj.created_at || new Date().toISOString(),
      updated_at: sessObj.updated_at || new Date().toISOString(),
    };
    if (idx >= 0) list.splice(idx, 1);
    list.unshift(entry);
    STATE.reviewSessions = list;
  }

  function _isNearScrollBottom(el, threshold = 64) {
    if (!el) return true;
    return (el.scrollHeight - el.scrollTop - el.clientHeight) <= threshold;
  }

  async function _refreshReviewAfterTurnDone(streamSid, isAdminView, finishedSess) {
    try {
      const [sessRes, memRes] = await Promise.all([
        api("/api/review/sessions").catch(() => null),
        !isAdminView
          ? api("/api/memory/personal").catch(() => null)
          : api("/api/memory/domain-rules").catch(() => null),
      ]);
      if (sessRes && Array.isArray(sessRes.sessions)) {
        STATE.reviewSessions = sessRes.sessions;
      }
      if (memRes && STATE.wb) {
        if (!isAdminView) {
          STATE.wb.personal_memories = memRes.memories || [];
        } else {
          STATE.wb.domain_rules = memRes.rules || [];
          if (memRes.standup_radar) STATE.wb.standup_radar = memRes.standup_radar;
          if (memRes.calibration_status) STATE.wb.calibration_status = memRes.calibration_status;
        }
      }
    } catch (_) {}

    const onReviewTab = (STATE.activeTab === "my_review_growth" || STATE.activeTab === "review_rules");
    if (onReviewTab) {
      if (!streamSid || STATE.activeSession?.session_id === streamSid) {
        if (finishedSess) STATE.activeSession = finishedSess;
        renderReviewAndMemoryHub(isAdminView, { followBottomIfAtBottom: true });
      } else {
        renderReviewAndMemoryHub(isAdminView);
      }
    } else if (finishedSess?.title_cn) {
      toast(`复盘会话「${finishedSess.title_cn}」已在后台生成完成`);
    }
  }

  async function attachLiveReviewStream(sessionId, isAdminView) {
    if (!sessionId) return;
    _detachActiveReviewStream();
    const ac = new AbortController();
    STATE.reviewStreamAbort = ac;
    STATE.activeReviewStreamSid = sessionId;

    let startedAtMs = Number(STATE.activeSession?.started_at_ms || Date.now());
    let stagePrefix = STATE.activeSession?.run_stage_cn || "后台持续推演中";
    let accMd = "";
    const msgsCur = STATE.activeSession?.messages || [];
    const lastStreaming = msgsCur.length ? msgsCur[msgsCur.length - 1] : null;
    if (lastStreaming && lastStreaming.sender_role === "ASSISTANT" && lastStreaming.content_md) {
      accMd = String(lastStreaming.content_md);
    }

    const tick = setInterval(() => {
      if (STATE.activeSession?.session_id !== sessionId) return;
      const el = document.getElementById("live-stage-txt");
      if (el) {
        const sec = Math.max(0, (Date.now() - startedAtMs) / 1000).toFixed(1);
        el.textContent = `${stagePrefix} (${sec}s)`;
      }
    }, 150);

    try {
      const res = await fetch(`/api/review/sessions/${encodeURIComponent(sessionId)}/stream`, {
        method: "GET",
        credentials: "same-origin",
        signal: ac.signal,
      });
      if (!res.ok || !res.body) {
        throw new Error(`恢复流式会话失败 (${res.status})`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buf = "";
      let finishedSess = null;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const block of parts) {
          const line = block.trim();
          if (!line.startsWith("data: ")) continue;
          let evt = null;
          try { evt = JSON.parse(line.slice(6)); } catch (_) { continue; }
          if (!evt) continue;

          if (evt.type === "snapshot") {
            if (evt.started_at_ms) startedAtMs = Number(evt.started_at_ms);
            if (evt.stage_cn) stagePrefix = evt.stage_cn;
            accMd = evt.accumulated_md || accMd;
            if (STATE.activeSession?.session_id === sessionId && accMd) {
              const mdBox = document.getElementById("live-stream-md");
              const streamEl = document.getElementById("review-chat-stream");
              if (mdBox) {
                const stickBottom = _isNearScrollBottom(streamEl);
                mdBox.removeAttribute("style");
                mdBox.className = "";
                mdBox.innerHTML = renderSimpleMd(accMd);
                if (streamEl && stickBottom) streamEl.scrollTop = streamEl.scrollHeight;
              }
            }
          } else if (evt.type === "thinking") {
            stagePrefix = `🧠 ${evt.text || "顾问大脑正在深度推演…"}`;
          } else if (evt.type === "delta") {
            accMd += evt.text || "";
            stagePrefix = "正在实时流式生成结构化结论";
            if (STATE.activeSession?.session_id === sessionId) {
              const mdBox = document.getElementById("live-stream-md");
              const streamEl = document.getElementById("review-chat-stream");
              if (mdBox) {
                const stickBottom = _isNearScrollBottom(streamEl);
                mdBox.removeAttribute("style");
                mdBox.className = "";
                mdBox.innerHTML = renderSimpleMd(accMd);
                if (streamEl && stickBottom) streamEl.scrollTop = streamEl.scrollHeight;
              }
            }
          } else if (evt.type === "error") {
            throw new Error(evt.detail || "后台分析异常");
          } else if (evt.type === "done" && evt.session) {
            finishedSess = evt.session;
            if (STATE.activeSession?.session_id === sessionId) {
              STATE.activeSession = evt.session;
            }
          }
        }
      }
      clearInterval(tick);
      await _refreshReviewAfterTurnDone(sessionId, isAdminView, finishedSess);
    } catch (err) {
      clearInterval(tick);
      if (err && err.name === "AbortError") return;
      toast("连接复盘会话失败：" + err.message);
    } finally {
      clearInterval(tick);
      if (STATE.reviewStreamAbort === ac) {
        STATE.reviewStreamAbort = null;
        STATE.activeReviewStreamSid = null;
      }
    }
  }

  async function runStreamingReviewTurn({ question, preset_key, labelHint, forceNewSession, isAdminView, triggerEl }) {
    _detachActiveReviewStream();
    const ac = new AbortController();
    STATE.reviewStreamAbort = ac;
    STATE.reviewExplicitNew = false;

    const streamEl = document.getElementById("review-chat-stream");
    const askInput = document.querySelector('#form-review-ask [name="question"]');
    const submitBtn = document.querySelector('#form-review-ask button[type="submit"]');
    const displayQ = question || labelHint || "正在发起实盘诊断…";

    // 1. Optimistic UI at 0ms — animated orbital spinner + shimmer skeleton bars!
    if (streamEl) {
      if (forceNewSession) {
        streamEl.innerHTML = "";
      } else {
        const emptyHint = streamEl.querySelector(".review-welcome-empty, .recessed-box");
        if (emptyHint) emptyHint.remove();
      }
      const userDiv = document.createElement("div");
      userDiv.className = "msg-user";
      userDiv.textContent = displayQ;
      streamEl.appendChild(userDiv);

      const aiDiv = document.createElement("div");
      aiDiv.className = "msg-ai";
      aiDiv.innerHTML = `
        <div class="ai-live-status" style="display:flex; align-items:center; gap:8px;">
          <span class="ai-orbit-spinner" style="width:18px; height:18px;"></span>
          <span id="live-stage-txt">正在创建持久化会话并挂载实盘数据… (0.0s)</span>
        </div>
        <div id="live-stream-md" style="display:flex; flex-direction:column; gap:7px; padding-top:6px;">
          <div class="ai-skeleton-line w-65"></div>
          <div class="ai-skeleton-line w-95"></div>
          <div class="ai-skeleton-line w-85"></div>
        </div>
      `;
      streamEl.appendChild(aiDiv);
      streamEl.scrollTop = streamEl.scrollHeight;
    }
    if (askInput) {
      askInput.value = "";
      askInput.style.height = "auto";
    }
    STATE.pendingReviewQuestion = "";
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.classList.add("is-ai-loading");
      submitBtn.innerHTML = `<span class="ai-spin-ring"></span><span>后台生成中…</span>`;
    }
    if (triggerEl && triggerEl !== submitBtn && triggerEl.tagName) {
      triggerEl.disabled = true;
      triggerEl.classList.add("is-ai-loading");
      triggerEl.innerHTML = `<span class="ai-spin-ring"></span><span>${esc(triggerEl.textContent.trim().slice(0, 18))}</span>`;
    }

    const t0 = performance.now();
    let stagePrefix = "正在挂载实盘数据与记忆库";
    let streamSid = (!forceNewSession && STATE.activeSession) ? STATE.activeSession.session_id : null;
    const tick = setInterval(() => {
      const el = document.getElementById("live-stage-txt");
      if (el) {
        const sec = ((performance.now() - t0) / 1000).toFixed(1);
        el.textContent = `${stagePrefix} (${sec}s)`;
      }
    }, 100);

    try {
      const useSessionId = streamSid;
      const payload = {
        session_id: useSessionId,
        question: question || "",
        preset_key: preset_key || null,
        days: 7,
        mode: (preset_key && preset_key !== "full_funnel_9sec_diagnosis") ? "fast" : (STATE.reviewAskMode || "deep"),
        ...(useSessionId ? {} : (STATE.reviewMountedSelection || {})),
      };
      const res = await fetch("/api/review/stream", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: ac.signal,
      });
      if (!res.ok || !res.body) {
        throw new Error(`流式分析请求失败 (${res.status})`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buf = "";
      let accMd = "";
      let finishedSess = null;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const block of parts) {
          const line = block.trim();
          if (!line.startsWith("data: ")) continue;
          let evt = null;
          try { evt = JSON.parse(line.slice(6)); } catch (_) { continue; }
          if (!evt) continue;

          if (evt.type === "session_created" && evt.session) {
            streamSid = evt.session_id || evt.session.session_id;
            STATE.activeReviewStreamSid = streamSid;
            STATE.activeSession = evt.session;
            STATE.reviewMountedSelection = null;
            _saveActiveReviewSessId(streamSid);
            _upsertReviewSessionSummary(evt.session, { isRunning: true, stageCn: evt.session.run_stage_cn || stagePrefix });
            const listEl = document.getElementById("review-sess-list");
            const footerCnt = document.querySelector(".review-sess-footer strong");
            const headerTitle = document.querySelector(".review-chat-header-title .sub-title");
            if (headerTitle && evt.session.title_cn) headerTitle.textContent = evt.session.title_cn;
            if (footerCnt) footerCnt.textContent = String(STATE.reviewSessions.length);
            if (listEl) {
              const s = STATE.reviewSessions[0];
              if (s && !listEl.querySelector(`[data-open-sess="${CSS.escape(s.session_id)}"]`)) {
                const emptyBox = listEl.querySelector(".muted");
                if (emptyBox && listEl.children.length === 1) listEl.innerHTML = "";
                listEl.querySelectorAll(".review-sess-item.is-active").forEach(n => n.classList.remove("is-active"));
                const tmp = document.createElement("div");
                tmp.innerHTML = `
                  <div class="review-sess-item is-active is-running" data-open-sess="${esc(s.session_id)}" role="button" tabindex="0">
                    <div class="review-sess-item-head">
                      <span class="review-sess-title" title="${esc(s.title_cn)}">${esc(s.title_cn)}</span>
                      <span class="review-sess-running-badge"><span class="ai-spin-ring"></span>生成中</span>
                    </div>
                    <div class="review-sess-preview">${esc(s.last_preview || "后台持续推演中，切页或刷新不中断…")}</div>
                    <div class="review-sess-meta"><span>后台持久运行</span><span class="mono">刚刚</span></div>
                  </div>
                `;
                if (tmp.firstElementChild) listEl.prepend(tmp.firstElementChild);
              }
            }
          } else if (evt.type === "meta") {
            stagePrefix = evt.instant_cache
              ? `⚡ 命中非思考预生成缓存 · 已穿透 ${evt.ads_count} 条广告与 ${evt.orders_count} 笔订单`
              : `已挂载 ${evt.ads_count} 条广告 · ${evt.orders_count} 笔订单 · 14维访客(${evt.visitors_n}人) · ${evt.model_label}准备中`;
          } else if (evt.type === "thinking") {
            stagePrefix = `🧠 ${evt.text || "顾问大脑正在深度推演 6 步漏斗与竞价归因…"}`;
          } else if (evt.type === "delta") {
            accMd += evt.text || "";
            stagePrefix = "正在实时流式生成结构化结论";
            const onSameView = (STATE.activeTab === "my_review_growth" || STATE.activeTab === "review_rules")
              && (!streamSid || STATE.activeSession?.session_id === streamSid);
            if (onSameView) {
              const mdBox = document.getElementById("live-stream-md");
              if (mdBox) {
                const liveStreamEl = document.getElementById("review-chat-stream");
                const stickBottom = _isNearScrollBottom(liveStreamEl);
                mdBox.removeAttribute("style");
                mdBox.className = "";
                mdBox.innerHTML = renderSimpleMd(accMd);
                if (liveStreamEl && stickBottom) liveStreamEl.scrollTop = liveStreamEl.scrollHeight;
              }
            }
          } else if (evt.type === "error") {
            throw new Error(evt.detail || "分析中断");
          } else if (evt.type === "done" && evt.session) {
            finishedSess = evt.session;
            STATE.activeSession = evt.session;
            STATE.reviewMountedSelection = null;
            _saveActiveReviewSessId(evt.session.session_id);
          }
        }
      }
      clearInterval(tick);
      await _refreshReviewAfterTurnDone(streamSid, isAdminView, finishedSess);
    } catch (err) {
      clearInterval(tick);
      if (err && err.name === "AbortError") {
        return;
      }
      toast("分析失败：" + err.message);
      if (STATE.activeTab === "my_review_growth" || STATE.activeTab === "review_rules") {
        renderReviewAndMemoryHub(isAdminView);
      }
    } finally {
      clearInterval(tick);
      if (STATE.reviewStreamAbort === ac) {
        STATE.reviewStreamAbort = null;
        STATE.activeReviewStreamSid = null;
      }
    }
  }

  function _extractDistilledRuleFromAiMsg(msgObj, sessTitle) {
    const raw = String(msgObj?.content_md || "").trim();
    const lines = raw
      .split(/\r?\n/)
      .map(l => l.replace(/^#{1,6}\s*/, "").replace(/\*\*/g, "").replace(/`/g, "").trim())
      .filter(l => l && !l.startsWith("|") && !/^[-:| ]+$/.test(l));
    let summaryLine = lines.find(l => l.includes("核心定性裁决") || l.includes("核心结论") || l.includes("执行边界")) || lines[0] || "";
    summaryLine = summaryLine.replace(/^[一二三四1234]+[、.．]\s*(?:核心定性裁决|核心结论|立即执行边界)?[:：]?\s*/, "").trim();
    if (summaryLine.length < 18 && lines.length > 1) {
      summaryLine = (summaryLine ? summaryLine + "；" : "") + lines[1].replace(/^[-•*]\s*/, "");
    }
    const chk0 = (msgObj?.action_checklist || [])[0]?.text || "";
    const bodyDraft = (summaryLine + (chk0 && !summaryLine.includes(chk0.slice(0, 10)) ? ` 执行红线：${chk0}` : "")).slice(0, 260);
    const cleanTitle = sessTitle ? `复盘铁律 · ${String(sessTitle).replace(/…$/, "").slice(0, 20)}` : "复盘提炼操盘规矩";
    return {
      rule_id: "",
      source_label: "复盘提炼",
      title_cn: cleanTitle,
      rule_text_cn: bodyDraft || "请在此微调本轮复盘得出的团队操盘规矩…",
    };
  }

  function renderReviewAndMemoryHub(isAdminView, opts = {}) {
    const main = document.getElementById("app-main");
    const prevStreamEl = document.getElementById("review-chat-stream");
    const prevSessId = prevStreamEl?.dataset?.sessId || "";
    const prevScrollTop = prevStreamEl ? prevStreamEl.scrollTop : null;
    const prevWasNearBottom = prevStreamEl ? _isNearScrollBottom(prevStreamEl) : true;
    const presets = STATE.wb.review_presets || [];
    const recInfo = STATE.reviewRecommendations || {};
    const smartCards = recInfo.cards?.length ? recInfo.cards : presets;
    const warmingNow = Boolean(recInfo.warming_in_progress);
    const sess = STATE.activeSession;
    const curSessId = sess?.session_id || "";
    const msgs = sess?.messages || [];
    const lastAi = [...msgs].reverse().find(m => m.sender_role === "ASSISTANT");
    const capsuleText = sess?.mounted_context?.capsule_label || (
      STATE.reviewMountedSelection
        ? `待挂载：已勾选 ${(STATE.reviewMountedSelection.selected_ad_ids || STATE.reviewMountedSelection.selected_cr_ids || []).length} 条记录`
        : (isAdminView ? `默认范围：全盘 ${(STATE.wb.sites || []).length} 站 · 近 7 天实盘` : `隔离范围：仅本人授权站点 · 近 7 天实盘`)
    );

    const personalMems = STATE.wb.personal_memories || [];
    const domainRules = STATE.wb.domain_rules || [];
    const standupRadar = STATE.wb.standup_radar || { all_clear: true, items: [] };
    const calStatus = STATE.wb.calibration_status || { settled_count: 0, required_min: 30, ready_for_auto_tuning: false };
    const coachingCards = STATE.wb.coaching_cards || [];
    const draft = STATE.playbookDraft || null;

    const memSrcLabel = st => {
      const s = String(st || "").toUpperCase();
      if (s === "AUTO_SQL") return "实盘提炼";
      if (s === "AUTO_REVIEW" || s === "REVIEW_CHAT") return "复盘沉淀";
      if (s === "PERIODIC_REPORT") return "周报沉淀";
      return "人工备注";
    };

    const playbookRules = domainRules.filter(r => r.status === "ACTIVE" || r.status === "PAUSED");
    const proposedTuningRules = calStatus.ready_for_auto_tuning
      ? domainRules.filter(r => r.status === "PROPOSED" && r.is_tuning_proposal)
      : [];

    const rightColumnHtml = isAdminView
      ? `
        <div style="display:flex; flex-direction:column; gap:14px;">
          <!-- Module A (Top-Right): Real-Time Standup Supervision Radar -->
          <div class="stage-box">
            <div class="row-between">
              <span class="sub-title">🚨 今日站会督办雷达（实时巡检）</span>
              <span class="${standupRadar.all_clear ? "pill-ok" : "pill-warn"}">${standupRadar.all_clear ? "全盘健康" : `待督办 ${(standupRadar.items || []).length} 项`}</span>
            </div>
            ${standupRadar.all_clear ? `
              <div class="recessed-box small" style="border-left:3px solid var(--positive); color:var(--positive); font-weight:500;">
                ✅ 今日全队追踪链接齐全、无超标空烧未关停计划
              </div>
            ` : `
              <div style="display:flex; flex-direction:column; gap:8px;">
                ${(standupRadar.items || []).map(it => `
                  <div class="recessed-box" style="gap:6px; border-left:3px solid ${it.severity === "danger" ? "var(--error)" : "#d97706"};">
                    <div class="row-between" style="gap:6px; flex-wrap:wrap;">
                      <span class="${it.severity === "danger" ? "pill-err" : "pill-warn"}">${esc(it.badge_cn)}</span>
                      <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-radar-ask="${esc(it.ask_prompt)}">在左侧追问拆解 →</button>
                    </div>
                    <div class="small"><strong>${esc(it.headline_cn)}</strong></div>
                    ${it.detail_cn ? `<div class="small muted">${esc(it.detail_cn)}</div>` : ""}
                  </div>
                `).join("")}
              </div>
            `}
          </div>

          <!-- Module B (Bottom-Right): Team Playbook Iron Laws -->
          <div class="stage-box" id="playbook-vault-box">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <span class="sub-title">📖 团队操盘铁律本（长期管住 AI 判断）</span>
              <button type="button" id="btn-open-playbook-form" class="lumi-btn lumi-btn--accent lumi-btn--small">+ 新增一条团队铁律</button>
            </div>
            <div class="small muted">写在这里的业务铁律会自动注入每次 AI 复盘、赛马诊断与日周月报，确保 AI 严格按你的生意规矩判断。</div>

            <form id="form-playbook-rule" class="recessed-box ${draft ? "" : "is-hidden"}" style="gap:8px; border:1px solid var(--primary);">
              <div class="row-between">
                <strong class="small">${draft?.rule_id ? "编辑团队操盘铁律" : (draft?.source_label === "复盘提炼" ? "📌 从左侧复盘对话提炼铁律（确认后入库）" : "新增团队操盘铁律")}</strong>
                <span class="pill-tag">${esc(draft?.source_label || "主管亲定")}</span>
              </div>
              <input type="hidden" name="rule_id" value="${esc(draft?.rule_id || "")}">
              <input type="hidden" name="source_label" value="${esc(draft?.source_label || "主管亲定")}">
              <input class="input" name="title_cn" placeholder="一句话铁律标题（如：美区新图未满48h防误杀纪律）" value="${esc(draft?.title_cn || "")}" required>
              <textarea class="input" name="rule_text_cn" rows="3" placeholder="写清具体业务规矩，AI 每次分析都会无条件遵守…" required>${esc(draft?.rule_text_cn || "")}</textarea>
              <div class="chip-row">
                <button type="submit" class="lumi-btn lumi-btn--accent lumi-btn--small">保存进团队铁律本</button>
                <button type="button" id="btn-cancel-playbook-form" class="lumi-btn lumi-btn--small">取消</button>
              </div>
            </form>

            ${playbookRules.length ? playbookRules.map(r => `
              <div class="mem-item ${r.status === "PAUSED" ? "inactive" : ""}">
                <div class="mem-meta">
                  <div class="chip-row" style="gap:6px;">
                    <span class="pill-tag">${esc(r.source_label_cn || "主管亲定")}</span>
                    <span class="${r.status === "ACTIVE" ? "pill-ok" : "pill-muted"}">${r.status === "ACTIVE" ? "生效中" : "已停用"}</span>
                  </div>
                  <div class="chip-row" style="gap:4px;">
                    <button type="button" class="lumi-btn lumi-btn--small" data-toggle-playbook="${r.rule_id}" data-next-act="${r.status === "ACTIVE" ? "0" : "1"}">${r.status === "ACTIVE" ? "停用" : "启用"}</button>
                    <button type="button" class="lumi-btn lumi-btn--small" data-edit-playbook="${r.rule_id}">编辑</button>
                    <button type="button" class="lumi-btn lumi-btn--small" data-del-playbook="${r.rule_id}">删除</button>
                  </div>
                </div>
                <div style="font-weight:600; margin-top:2px;">${esc(r.title_cn)}</div>
                <div class="small muted" style="line-height:1.55;">${renderSimpleMd(r.rule_text_cn)}</div>
                ${r.status === "ACTIVE" && r.is_tuning_proposal ? `
                  <div class="chip-row" style="margin-top:4px;">
                    <button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" data-rollback-rule="${r.rule_id}">回滚原参数</button>
                  </div>
                ` : ""}
              </div>
            `).join("") : `
              <div class="recessed-box small muted">暂无团队铁律，点击右上角「+ 新增一条团队铁律」或从左侧复盘回复一键提炼。</div>
            `}

            <!-- Honest Bottom Calibration Progress Bar -->
            <div class="recessed-box small muted" style="padding:8px 10px;">
              <div>⚙️ 系统阈值自校准：当前已沉淀满 72h 稳定赛马素材 <strong>${calStatus.settled_count || 0} / ${calStatus.required_min || 30}</strong> 套${calStatus.ready_for_auto_tuning ? "（已达统计校准门槛）" : "（未满 30 套前锁定人工标准阈值，不生成自动改参提案）"}</div>
            </div>

            <!-- Embedded Weekly Knowledge Calibration Approval Card (L2 Posteriors & L4 Sync Batches) -->
            <details id="admin-knowledge-sync-box" class="recessed-box small" style="padding:8px 10px;" ${STATE.kvOverview ? "open" : ""}>
              <summary style="cursor:pointer; font-weight:600; color:var(--on-surface);">🧠 知识库周度贝叶斯校准审批（L2 标签胜率后验 · 支持一键生效与回滚）</summary>
              <div style="display:flex; flex-direction:column; gap:8px; margin-top:8px;">
                <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                  <span class="muted">自动合并中英素材标签（如 price→价格优势、img→单图），剔除封禁死户免责样本</span>
                  <div class="chip-row" style="gap:4px;">
                    <button type="button" id="btn-admin-kv-refresh" class="lumi-btn lumi-btn--small">🔄 载入批次</button>
                    <button type="button" id="btn-admin-kv-stage-sync" class="lumi-btn lumi-btn--tonal lumi-btn--small">⚡ 预演本周校准</button>
                  </div>
                </div>
                ${(() => {
                  const batches = (STATE.kvOverview && Array.isArray(STATE.kvOverview.l4_sync_batches)) ? STATE.kvOverview.l4_sync_batches : [];
                  if (!STATE.kvOverview) {
                    return `<div class="muted">点击「🔄 载入批次」查看历史审批队列，或直接点「⚡ 预演本周校准」生成待审批次。</div>`;
                  }
                  if (!batches.length) {
                    return `<div class="muted">暂无历史校准批次，点击「⚡ 预演本周校准」即可生成首份待审更新。</div>`;
                  }
                  return batches.slice(0, 5).map(b => {
                    const st = String(b.status || "");
                    const badge = st === "APPLIED" ? "已生效" : (st === "ROLLED_BACK" ? "已回滚" : "待主管审批");
                    const diffs = Array.isArray(b.slot_diffs_cn) ? b.slot_diffs_cn.slice(0, 3) : [];
                    return `
                      <div class="proposal-box" style="padding:7px 9px;">
                        <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                          <div>
                            <strong class="mono">${esc(b.batch_id)}</strong>
                            <span class="pill-tag">${esc(badge)}</span>
                            <span class="muted"> · 结案 ${Number(b.settled_creatives_cnt || 0)} 组 · 死户免责 ${Number(b.censored_early_ban_cnt || 0)} 组</span>
                          </div>
                          <div class="chip-row" style="gap:4px;">
                            ${st === "PENDING_APPROVAL" ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-admin-kv-apply="${esc(b.batch_id)}">✅ 审批写入</button>` : ""}
                            ${st === "APPLIED" ? `<button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" data-admin-kv-rollback="${esc(b.batch_id)}">↩ 无损回滚</button>` : ""}
                          </div>
                        </div>
                        ${diffs.length ? `<div class="muted" style="margin-top:4px; line-height:1.5;">${diffs.map(d => {
                          if (typeof d === "string") return esc(d);
                          if (!d || typeof d !== "object") return "";
                          const sk = d.slot_key || `${d.country_code || "US"} · ${d.hook_tag || "-"} × ${d.selling_point_tag || "-"}`;
                          const wOld = d.old_win_rate_pct != null ? `${Number(d.old_win_rate_pct).toFixed(1)}%` : "冷启动";
                          const wNew = d.new_win_rate_pct != null ? `${Number(d.new_win_rate_pct).toFixed(1)}%` : "-";
                          const nOld = Number(d.old_settled_runs || 0);
                          const nNew = Number(d.new_settled_runs || 0);
                          const poas = d.cash_poas_ratio != null ? ` · 现金 POAS ${Number(d.cash_poas_ratio).toFixed(2)}x` : "";
                          const cps = d.realized_cps_usd != null ? ` · 实收单均 $${Number(d.realized_cps_usd).toFixed(2)}` : "";
                          return `• <strong>${esc(sk)}</strong>：胜率 ${esc(wOld)} → ${esc(wNew)}（样本 ${nOld} → ${nNew} 组${esc(poas)}${esc(cps)}）`;
                        }).filter(Boolean).join("<br>")}</div>` : ""}
                      </div>
                    `;
                  }).join("");
                })()}
              </div>
            </details>

            ${proposedTuningRules.map(r => `
              <div class="proposal-box">
                <div class="row-between">
                  <span class="sub-title">${esc(r.title_cn)}（真实满72h样本 ${r.empirical_n} 套）</span>
                  <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-apply-rule="${r.rule_id}">采纳校准</button>
                </div>
                <div class="small">${renderSimpleMd(r.rule_text_cn)}</div>
              </div>
            `).join("")}
          </div>
        </div>
      `
      : "";

    let proposalHtml = "";
    if (isAdminView && calStatus.ready_for_auto_tuning && lastAi?.rule_proposal) {
      const rp = lastAi.rule_proposal;
      proposalHtml = `
        <div class="proposal-box">
          <div class="row-between">
            <span class="sub-title">系统阈值校准建议（基于 ${rp.empirical_n} 套满 72h 稳定样本）</span>
            <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-apply-rule="${rp.rule_id}">确认校准</button>
          </div>
          <div class="small"><strong>${esc(rp.title_cn)}</strong>：${renderSimpleMd(rp.rule_text_cn)}</div>
        </div>
      `;
    }

    const formatSessTimeBjt = isoStr => {
      if (!isoStr) return "";
      const ms = Date.parse(isoStr);
      if (!Number.isFinite(ms)) return String(isoStr).slice(5, 16).replace("T", " ");
      const bjt = new Date(ms + 8 * 3600 * 1000);
      const nowBjt = new Date(Date.now() + 8 * 3600 * 1000);
      const hh = String(bjt.getUTCHours()).padStart(2, "0");
      const mm = String(bjt.getUTCMinutes()).padStart(2, "0");
      const sameDay =
        bjt.getUTCFullYear() === nowBjt.getUTCFullYear()
        && bjt.getUTCMonth() === nowBjt.getUTCMonth()
        && bjt.getUTCDate() === nowBjt.getUTCDate();
      if (sameDay) return `今天 ${hh}:${mm}`;
      const mo = String(bjt.getUTCMonth() + 1).padStart(2, "0");
      const da = String(bjt.getUTCDate()).padStart(2, "0");
      return `${mo}-${da} ${hh}:${mm}`;
    };

    const allSessions = Array.isArray(STATE.reviewSessions) ? STATE.reviewSessions : [];
    const renderSessionItemsHtml = () => {
      const q = String(STATE.reviewSessionSearch || "").trim().toLowerCase();
      const filtered = allSessions.filter(s => {
        if (!q) return true;
        const hay = `${s.title_cn || ""} ${s.last_preview || ""} ${s.display_name || ""}`.toLowerCase();
        return hay.includes(q);
      });
      if (!filtered.length) {
        return `<div class="small muted" style="padding:16px 10px; text-align:center; line-height:1.6;">${allSessions.length ? "没有匹配的会话记录" : "暂无历史会话<br>点击上方「+ 新建会话」或在右侧开始提问"}</div>`;
      }
      return filtered.map(s => {
        const isAct = sess && sess.session_id === s.session_id;
        const isRun = Boolean(s.is_running);
        const cntTxt = isRun ? "后台运行中" : (s.msg_count ? `${s.msg_count} 条` : "对话");
        return `
          <div class="review-sess-item ${isAct ? "is-active" : ""} ${isRun ? "is-running" : ""}" data-open-sess="${esc(s.session_id)}" role="button" tabindex="0">
            <div class="review-sess-item-head">
              <span class="review-sess-title" title="${esc(s.title_cn || "实盘复盘对话")}">${esc(s.title_cn || "实盘复盘对话")}</span>
              ${isRun ? `<span class="review-sess-running-badge"><span class="ai-spin-ring"></span>生成中</span>` : ""}
              <span class="review-sess-actions">
                <button type="button" class="review-sess-icon-btn" data-rename-sess="${esc(s.session_id)}" data-cur-title="${esc(s.title_cn || "")}" title="重命名会话">✏️</button>
                <button type="button" class="review-sess-icon-btn review-sess-icon-btn--del" data-delete-sess="${esc(s.session_id)}" data-cur-title="${esc(s.title_cn || "")}" title="删除会话">🗑️</button>
              </span>
            </div>
            ${s.last_preview ? `<div class="review-sess-preview">${esc(s.last_preview)}</div>` : ""}
            <div class="review-sess-meta">
              <span>${isAdminView && s.display_name ? `${esc(s.display_name)} · ` : ""}${esc(cntTxt)}</span>
              <span class="mono">${esc(formatSessTimeBjt(s.updated_at || s.created_at))}</span>
            </div>
          </div>
        `;
      }).join("");
    };

    main.classList.add("is-review-fullscreen");
    const showPresetsInline = msgs.length > 0 && STATE.reviewPresetsExpanded;
    const relayWorkspaceHtml = `
      <div class="review-relay-shell ${isAdminView ? "review-relay-shell--admin" : ""} ${STATE.reviewSidebarCollapsed ? "is-sess-collapsed" : ""}" id="review-relay-shell">
        <!-- Left Session Management Sidebar (ChatGPT / 中转站风格) -->
        <aside class="review-session-sidebar" aria-label="复盘会话管理">
          <div class="review-sess-top">
            <button type="button" id="btn-new-review-sess-side" class="lumi-btn lumi-btn--accent review-sess-new-btn">+ 新建会话</button>
            <input class="input review-sess-search" id="inp-review-sess-search" placeholder="🔍 搜索历史会话…" value="${esc(STATE.reviewSessionSearch || "")}">
          </div>
          <div class="review-sess-list" id="review-sess-list">
            ${renderSessionItemsHtml()}
          </div>
          <div class="review-sess-footer">
            <span>共 <strong class="mono">${allSessions.length}</strong> 个会话</span>
            <button type="button" id="btn-collapse-review-side" class="lumi-btn lumi-btn--small" style="padding:2px 8px; font-size:11px;">收起</button>
          </div>
        </aside>

        <!-- Right Main Multi-Turn Chat Stage (Fills 100% Remaining Height) -->
        <section class="review-chat-stage">
          <div class="review-chat-header">
            <div class="review-chat-header-title">
              ${STATE.reviewSidebarCollapsed ? `<button type="button" id="btn-expand-review-side" class="lumi-btn lumi-btn--tonal lumi-btn--small" title="展开左侧会话管理">🗂️ 会话 (${allSessions.length})</button>` : ""}
              <span class="sub-title" title="${esc(sess?.title_cn || "新复盘会话")}">${esc(sess?.title_cn || "新复盘会话")}</span>
              ${msgs.length ? `<span class="pill-tag small mono">${msgs.length} 条消息</span>` : ""}
            </div>
            <div class="chip-row small">
              <span class="pill-tag">${esc(capsuleText)}</span>
              ${msgs.length ? `<button type="button" id="btn-toggle-review-presets" class="lumi-btn lumi-btn--tonal lumi-btn--small">${STATE.reviewPresetsExpanded ? "收起快捷问法" : "⚡ 快捷问法"}</button>` : ""}
              <button type="button" id="btn-prewarm-recs" class="lumi-btn lumi-btn--small">${warmingNow ? "预热中…" : "刷新推荐"}</button>
            </div>
          </div>

          ${showPresetsInline ? `
            <div class="review-presets-bar">
              <div class="chip-row" id="review-presets-bar-chips">
                ${smartCards.map(p => `
                  <button type="button" class="lumi-chip ${p.pregenerated ? "lumi-chip--pregen" : ""}" data-preset="${esc(p.key)}" data-preset-label="${esc(p.prompt || p.label)}">
                    ${esc(p.smart_label || p.label)}${p.badge_cn ? ` <span class="muted" style="font-size:11px;">· ${esc(p.badge_cn)}</span>` : ""}
                  </button>
                `).join("")}
              </div>
            </div>
          ` : ""}

          <div class="chat-stream review-chat-messages" id="review-chat-stream" data-sess-id="${esc(curSessId)}">
            ${msgs.length ? msgs.map((m, idx) => m.sender_role === "USER" ? `
              <div class="msg-user">${esc(m.content_md)}</div>
            ` : ((m.msg_status === "STREAMING" || (sess?.is_running && idx === msgs.length - 1)) ? `
              <div class="msg-ai">
                <div class="ai-live-status" style="display:flex; align-items:center; gap:8px;">
                  <span class="ai-orbit-spinner" style="width:18px; height:18px;"></span>
                  <span id="live-stage-txt">${esc(sess?.run_stage_cn || "后台持续推演中（切页或刷新不中断）…")}</span>
                </div>
                <div id="live-stream-md" ${m.content_md ? "" : 'style="display:flex; flex-direction:column; gap:7px; padding-top:6px;"'}>
                  ${m.content_md
                    ? renderSimpleMd(m.content_md)
                    : `<div class="ai-skeleton-line w-65"></div><div class="ai-skeleton-line w-95"></div><div class="ai-skeleton-line w-85"></div>`}
                </div>
              </div>
            ` : `
              <div class="msg-ai">
                <div>${renderSimpleMd(m.content_md)}</div>
                <div class="row-between" style="margin-top:6px; justify-content:flex-end; flex-wrap:wrap; gap:6px;">
                  <div class="chip-row">
                    <button type="button" class="lumi-btn lumi-btn--small" data-copy-ai-msg="${esc(m.content_md || "")}">📋 复制</button>
                    ${renderAiFeedbackBarHtml("REVIEW_CHAT", `${sess?.session_id || "s"}_m${m.msg_id || m.message_id || idx}`)}
                    ${isAdminView ? `
                      <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-distill-msg-idx="${idx}">📌 提炼为团队铁律</button>
                    ` : ""}
                  </div>
                </div>
                ${(m.action_checklist || []).length ? `
                  <div style="border-top:1px solid var(--stroke-default); padding-top:6px;">
                    <div class="small" style="font-weight:600;">执行清单：</div>
                    ${m.action_checklist.map(a => `<div class="small">☐ ${esc(a.text)}</div>`).join("")}
                  </div>
                ` : ""}
                ${(m.evidence_trace?.follow_up_questions || []).length ? `
                  <div style="border-top:1px dashed var(--stroke-default); padding-top:6px;">
                    <div class="chip-row">
                      ${m.evidence_trace.follow_up_questions.map(fq => `<button type="button" class="lumi-chip--fup" data-fup-q="${esc(fq)}">${esc(fq)}</button>`).join("")}
                    </div>
                  </div>
                ` : ""}
              </div>
            `)).join("") : `
              <div class="review-welcome-empty">
                <div class="review-welcome-hero">
                  <h3>🧭 实盘复盘对话工作台</h3>
                  <div class="small muted">${isAdminView ? "自动穿透全盘实盘数据、14 维访客画像与团队操盘铁律本，点下方快捷卡片或直接输入问题发起新会话。" : "自动穿透本人授权站点的近 7 天 Meta 消耗、独立站真值订单与 14 维访客画像，点下方快捷问题或直接提问。"}</div>
                </div>
                <div class="review-welcome-grid">
                  ${smartCards.map(p => `
                    <button type="button" class="review-welcome-card" data-preset="${esc(p.key)}" data-preset-label="${esc(p.prompt || p.label)}">
                      <div style="font-size:13px; font-weight:600; display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
                        <span>${esc(p.smart_label || p.label)}</span>
                        ${p.pregenerated ? `<span class="pill-ok" style="font-size:10.5px; padding:1px 6px;">⚡ 秒开</span>` : ""}
                      </div>
                      ${p.badge_cn ? `<div class="small muted">${esc(p.badge_cn)}</div>` : ""}
                    </button>
                  `).join("")}
                </div>
              </div>
            `}
          </div>

          ${proposalHtml ? `<div style="padding:0 16px 8px; flex-shrink:0;">${proposalHtml}</div>` : ""}

          <form id="form-review-ask" class="review-composer-bar">
            <div class="review-composer-row">
              <textarea class="input review-composer-textarea" id="inp-review-question" name="question" rows="1" placeholder="${sess ? "继续追问（Enter 发送，Shift+Enter 换行）…" : (isAdminView ? "输入复盘问题（如：各站点近期单均广告费与漏斗瓶颈对比）…" : "输入复盘问题（如：哪条素材最值得加预算、漏斗卡在哪）…")}" required>${esc(STATE.pendingReviewQuestion || "")}</textarea>
              <select id="sel-ask-mode" class="input" style="width:auto; height:40px; padding:6px 10px; font-size:12px;">
                <option value="fast" ${STATE.reviewAskMode === "fast" ? "selected" : ""}>极速</option>
                <option value="deep" ${STATE.reviewAskMode !== "fast" ? "selected" : ""}>深度</option>
              </select>
              <button type="submit" class="lumi-btn lumi-btn--accent ${sess?.is_running ? "is-ai-loading" : ""}" style="height:40px; padding:0 18px;" ${sess?.is_running ? "disabled" : ""}>${sess?.is_running ? `<span class="ai-spin-ring"></span><span>后台生成中…</span>` : "发送"}</button>
            </div>
            <div class="review-composer-hint">
              <span>Enter 发送 · Shift + Enter 换行 · 发出即持久化并在后台运行，切页或 Ctrl+F5 不中断</span>
              ${sess ? `<button type="button" id="btn-new-review-sess" class="lumi-btn lumi-btn--small" style="padding:1px 8px; font-size:11px;">+ 开新会话</button>` : ""}
            </div>
          </form>
        </section>
      </div>
    `;

    main.innerHTML = isAdminView
      ? `
        <div class="review-admin-layout">
          ${relayWorkspaceHtml}
          <div class="review-admin-side">
            ${rightColumnHtml}
          </div>
        </div>
      `
      : relayWorkspaceHtml;

    // Strictly preserve user's reading scroll position on same-session re-renders; never hijack reading!
    const initStream = document.getElementById("review-chat-stream");
    if (initStream) {
      if (!STATE.reviewScrollTopBySess) STATE.reviewScrollTopBySess = {};
      if (msgs.length) {
        if (curSessId && curSessId === prevSessId && prevScrollTop !== null) {
          initStream.scrollTop = (opts.followBottomIfAtBottom && prevWasNearBottom)
            ? initStream.scrollHeight
            : prevScrollTop;
        } else if (curSessId && Number.isFinite(STATE.reviewScrollTopBySess[curSessId])) {
          initStream.scrollTop = STATE.reviewScrollTopBySess[curSessId];
        } else if (opts.scrollToBottom || msgs.length > 2) {
          initStream.scrollTop = initStream.scrollHeight;
        } else {
          initStream.scrollTop = 0;
        }
      }
      initStream.addEventListener("scroll", () => {
        if (curSessId) {
          STATE.reviewScrollTopBySess[curSessId] = initStream.scrollTop;
        }
      }, { passive: true });
    }

    // Bind left session sidebar (open / rename / delete / search / collapse / new)
    const bindSessionListEvents = listHost => {
      if (!listHost) return;
      listHost.querySelectorAll("[data-open-sess]").forEach(el => {
        el.addEventListener("click", async e => {
          if (e.target.closest("[data-rename-sess], [data-delete-sess]")) return;
          const sid = el.dataset.openSess;
          if (!sid || (STATE.activeSession && STATE.activeSession.session_id === sid)) return;
          _detachActiveReviewStream();
          try {
            const detail = await api(`/api/review/sessions/${encodeURIComponent(sid)}`);
            STATE.activeSession = detail.session;
            STATE.reviewExplicitNew = false;
            _saveActiveReviewSessId(sid);
            STATE.reviewPresetsExpanded = false;
            renderReviewAndMemoryHub(isAdminView);
            if (STATE.activeSession?.is_running) {
              attachLiveReviewStream(sid, isAdminView);
            }
          } catch (err) {
            toast("加载会话失败：" + err.message);
          }
        });
      });
      listHost.querySelectorAll("[data-rename-sess]").forEach(btn => {
        btn.addEventListener("click", async e => {
          e.stopPropagation();
          const sid = btn.dataset.renameSess;
          const curTitle = btn.dataset.curTitle || "";
          const nextTitle = window.prompt("修改会话标题：", curTitle);
          if (nextTitle === null) return;
          const clean = nextTitle.trim();
          if (!clean || clean === curTitle) return;
          try {
            await api(`/api/review/sessions/${encodeURIComponent(sid)}`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ title_cn: clean }),
            });
            const sRes = await api("/api/review/sessions");
            STATE.reviewSessions = sRes.sessions || [];
            if (STATE.activeSession && STATE.activeSession.session_id === sid) {
              STATE.activeSession.title_cn = clean;
            }
            toast("会话已重命名");
            renderReviewAndMemoryHub(isAdminView);
          } catch (err) {
            toast("重命名失败：" + err.message);
          }
        });
      });
      listHost.querySelectorAll("[data-delete-sess]").forEach(btn => {
        btn.addEventListener("click", async e => {
          e.stopPropagation();
          const sid = btn.dataset.deleteSess;
          const curTitle = btn.dataset.curTitle || "该会话";
          if (!window.confirm(`确定删除会话「${curTitle}」吗？删除后该会话消息不可恢复。`)) return;
          try {
            if (STATE.activeReviewStreamSid === sid) _detachActiveReviewStream();
            await api(`/api/review/sessions/${encodeURIComponent(sid)}`, { method: "DELETE" });
            const sRes = await api("/api/review/sessions");
            STATE.reviewSessions = sRes.sessions || [];
            if (STATE.activeSession && STATE.activeSession.session_id === sid) {
              if (STATE.reviewSessions.length > 0) {
                const nxt = await api(`/api/review/sessions/${encodeURIComponent(STATE.reviewSessions[0].session_id)}`).catch(() => null);
                STATE.activeSession = nxt?.session || null;
                _saveActiveReviewSessId(STATE.activeSession?.session_id || "");
              } else {
                STATE.activeSession = null;
                _saveActiveReviewSessId("");
              }
            }
            toast("会话已删除");
            renderReviewAndMemoryHub(isAdminView);
          } catch (err) {
            toast("删除失败：" + err.message);
          }
        });
      });
    };
    bindSessionListEvents(document.getElementById("review-sess-list"));

    document.getElementById("inp-review-sess-search")?.addEventListener("input", e => {
      STATE.reviewSessionSearch = e.target.value;
      const listHost = document.getElementById("review-sess-list");
      if (listHost) {
        listHost.innerHTML = renderSessionItemsHtml();
        bindSessionListEvents(listHost);
      }
    });

    const startNewSession = () => {
      _detachActiveReviewStream();
      STATE.activeSession = null;
      STATE.reviewExplicitNew = true;
      _saveActiveReviewSessId("");
      STATE.reviewPresetsExpanded = false;
      renderReviewAndMemoryHub(isAdminView);
      document.getElementById("inp-review-question")?.focus();
    };
    document.getElementById("btn-new-review-sess-side")?.addEventListener("click", startNewSession);

    document.getElementById("btn-collapse-review-side")?.addEventListener("click", () => {
      STATE.reviewSidebarCollapsed = true;
      renderReviewAndMemoryHub(isAdminView);
    });
    document.getElementById("btn-expand-review-side")?.addEventListener("click", () => {
      STATE.reviewSidebarCollapsed = false;
      renderReviewAndMemoryHub(isAdminView);
    });
    document.getElementById("btn-toggle-review-presets")?.addEventListener("click", () => {
      STATE.reviewPresetsExpanded = !STATE.reviewPresetsExpanded;
      renderReviewAndMemoryHub(isAdminView);
    });

    // Copy AI reply markdown
    main.querySelectorAll("[data-copy-ai-msg]").forEach(btn => {
      btn.addEventListener("click", () => copyText(btn.dataset.copyAiMsg, btn));
    });

    // Auto-grow composer textarea & Enter-to-send (Shift+Enter for newline)
    const askTa = document.getElementById("inp-review-question");
    if (askTa) {
      const resizeTa = () => {
        askTa.style.height = "auto";
        askTa.style.height = Math.min(140, Math.max(40, askTa.scrollHeight)) + "px";
      };
      resizeTa();
      askTa.addEventListener("input", resizeTa);
      askTa.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
          e.preventDefault();
          document.getElementById("form-review-ask")?.requestSubmit();
        }
      });
    }

    // Silently poll background prewarm status WITHOUT ever re-rendering `#review-chat-stream` or interrupting reading!
    clearTimeout(STATE.reviewWarmTimer);
    const scheduleSilentPrewarmPoll = (attempt = 0) => {
      if (attempt >= 15) return;
      STATE.reviewWarmTimer = setTimeout(async () => {
        if (STATE.activeTab !== "review_rules" && STATE.activeTab !== "my_review_growth") return;
        try {
          const rec = await api("/api/review/recommendations");
          STATE.reviewRecommendations = rec;
          const stillWarming = Boolean(rec?.warming_in_progress);
          const btnEl = document.getElementById("btn-prewarm-recs");
          if (btnEl && !btnEl.disabled) {
            btnEl.textContent = stillWarming ? "预热中…" : "刷新推荐";
          }
          // Only patch preset chips in-place if currently visible (never touch chat DOM!)
          const chipsHost = document.getElementById("review-presets-bar-chips");
          if (chipsHost && Array.isArray(rec?.cards) && rec.cards.length) {
            chipsHost.innerHTML = rec.cards.map(p => `
              <button type="button" class="lumi-chip ${p.pregenerated ? "lumi-chip--pregen" : ""}" data-preset="${esc(p.key)}" data-preset-label="${esc(p.prompt || p.label)}">
                ${esc(p.smart_label || p.label)}${p.badge_cn ? ` <span class="muted" style="font-size:11px;">· ${esc(p.badge_cn)}</span>` : ""}
              </button>
            `).join("");
            chipsHost.querySelectorAll("[data-preset]").forEach(btn => {
              btn.addEventListener("click", () => {
                STATE.reviewPresetsExpanded = false;
                runStreamingReviewTurn({
                  question: "",
                  preset_key: btn.dataset.preset,
                  labelHint: btn.dataset.presetLabel || btn.textContent.trim(),
                  forceNewSession: false,
                  isAdminView,
                  triggerEl: btn,
                });
              });
            });
          }
          if (stillWarming) {
            scheduleSilentPrewarmPoll(attempt + 1);
          }
        } catch (_) {}
      }, 3500);
    };
    if (warmingNow) {
      scheduleSilentPrewarmPoll(0);
    }

    const prewarmBtn = document.getElementById("btn-prewarm-recs");
    if (prewarmBtn) {
      prewarmBtn.addEventListener("click", async () => {
        try {
          await withAiLoading(prewarmBtn, {
            label: "AI 预热推荐中",
            stages: ["正在后台并行重算预设复盘建议卡片…"],
          }, async () => {
            const rec = await api("/api/review/recommendations/prewarm", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ days: 7 }),
            });
            STATE.reviewRecommendations = rec;
            toast("已在后台启动刷新，完成后静默更新推荐（不影响当前阅读）");
            if (Boolean(rec?.warming_in_progress)) {
              prewarmBtn.textContent = "预热中…";
              scheduleSilentPrewarmPoll(0);
            } else {
              prewarmBtn.textContent = "刷新推荐";
            }
          });
        } catch (err) {
          toast("刷新失败：" + err.message);
        }
      });
    }

    main.querySelectorAll("[data-eval-coaching]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const targetUid = btn.dataset.evalCoaching;
        if (!targetUid) return;
        try {
          await withAiLoading(btn, {
            label: "AI 重评五维中",
            stages: [
              "正在聚合归因规范度、止损纪律与测试产出数据…",
              "Gemini 正在后台重算五维情境评分与可执行改进建议…",
            ],
          }, async () => {
            const tabAtStart = STATE.activeTab;
            await callAiAsync(`/api/coaching/evaluate/${encodeURIComponent(targetUid)}`, { method: "POST" }, `五维能力重评 (${targetUid})`);
            await refreshWorkbenchData();
            toast("✅ 已完成投手五维能力 AI 后台实时重评");
            if (STATE.activeTab === tabAtStart) renderReviewAndMemoryHub(isAdminView);
          });
        } catch (err) { toast("重评失败：" + err.message); }
      });
    });

    const modeSel = document.getElementById("sel-ask-mode");
    if (modeSel) {
      modeSel.addEventListener("change", e => { STATE.reviewAskMode = e.target.value; });
    }

    // 1. Right-Top Standup Radar -> 1-Click Left Chat Deep Breakdown!
    main.querySelectorAll("[data-radar-ask]").forEach(btn => {
      btn.addEventListener("click", () => {
        const q = btn.dataset.radarAsk;
        if (!q) return;
        window.scrollTo({ top: 0, behavior: "smooth" });
        runStreamingReviewTurn({
          question: q,
          forceNewSession: true,
          isAdminView,
          triggerEl: btn,
        });
      });
    });

    // 2. Left Chat AI Bubble -> 1-Click Distill into Right Playbook Form!
    main.querySelectorAll("[data-distill-msg-idx]").forEach(btn => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.distillMsgIdx);
        const msgObj = msgs[idx];
        if (!msgObj) return;
        STATE.playbookDraft = _extractDistilledRuleFromAiMsg(msgObj, sess?.title_cn);
        renderReviewAndMemoryHub(isAdminView);
        const box = document.getElementById("playbook-vault-box");
        if (box) box.scrollIntoView({ behavior: "smooth", block: "center" });
        const ta = document.querySelector('#form-playbook-rule textarea[name="rule_text_cn"]');
        if (ta) ta.focus();
        toast("已将复盘结论预填至右侧「团队操盘铁律本」，微调确认后点击保存即可");
      });
    });

    // 3. Team Playbook Iron Laws CRUD (Add / Edit / Toggle / Delete)
    document.getElementById("btn-open-playbook-form")?.addEventListener("click", () => {
      STATE.playbookDraft = { rule_id: "", source_label: "主管亲定", title_cn: "", rule_text_cn: "" };
      renderReviewAndMemoryHub(isAdminView);
      document.querySelector('#form-playbook-rule input[name="title_cn"]')?.focus();
    });

    document.getElementById("btn-cancel-playbook-form")?.addEventListener("click", () => {
      STATE.playbookDraft = null;
      renderReviewAndMemoryHub(isAdminView);
    });

    const pbForm = document.getElementById("form-playbook-rule");
    if (pbForm) {
      pbForm.addEventListener("submit", async e => {
        e.preventDefault();
        const fd = new FormData(pbForm);
        const payload = {
          rule_id: fd.get("rule_id") || null,
          source_label: fd.get("source_label") || "主管亲定",
          title_cn: String(fd.get("title_cn") || "").trim(),
          rule_text_cn: String(fd.get("rule_text_cn") || "").trim(),
        };
        try {
          const r = await api("/api/memory/domain-rules/upsert", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          STATE.playbookDraft = null;
          STATE.wb.domain_rules = r.rules || [];
          toast("已永久保存进团队操盘铁律本，后续 AI 诊断将自动遵循");
          renderReviewAndMemoryHub(isAdminView);
        } catch (err) { toast(err.message); }
      });
    }

    main.querySelectorAll("[data-toggle-playbook]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const rid = btn.dataset.togglePlaybook;
        const nextAct = btn.dataset.nextAct === "1";
        try {
          const r = await api(`/api/memory/domain-rules/${rid}/toggle`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ is_active: nextAct }),
          });
          STATE.wb.domain_rules = r.rules || [];
          toast(nextAct ? "该团队铁律已恢复生效" : "该团队铁律已暂停注入");
          renderReviewAndMemoryHub(isAdminView);
        } catch (err) { toast(err.message); }
      });
    });

    main.querySelectorAll("[data-edit-playbook]").forEach(btn => {
      btn.addEventListener("click", () => {
        const rid = String(btn.dataset.editPlaybook);
        const target = domainRules.find(x => String(x.rule_id) === rid);
        if (!target) return;
        STATE.playbookDraft = {
          rule_id: target.rule_id,
          source_label: target.source_label_cn || "主管亲定",
          title_cn: target.title_cn,
          rule_text_cn: target.rule_text_cn,
        };
        renderReviewAndMemoryHub(isAdminView);
        document.querySelector('#form-playbook-rule textarea[name="rule_text_cn"]')?.focus();
      });
    });

    main.querySelectorAll("[data-del-playbook]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const rid = btn.dataset.delPlaybook;
        try {
          const r = await api(`/api/memory/domain-rules/${rid}/delete`, { method: "POST" });
          STATE.wb.domain_rules = r.rules || [];
          toast("已从团队操盘铁律本移除");
          renderReviewAndMemoryHub(isAdminView);
        } catch (err) { toast(err.message); }
      });
    });

    // Bind preset chips -> instant `<50ms` open (from pregen cache) or live stream!
    main.querySelectorAll("[data-preset]").forEach(btn => {
      btn.addEventListener("click", () => {
        runStreamingReviewTurn({
          preset_key: btn.dataset.preset,
          labelHint: btn.dataset.presetLabel || btn.textContent.trim(),
          forceNewSession: true,
          isAdminView,
          triggerEl: btn,
        });
      });
    });

    // Bind follow-up chips inside AI messages
    main.querySelectorAll("[data-fup-q]").forEach(btn => {
      btn.addEventListener("click", () => {
        runStreamingReviewTurn({
          question: btn.dataset.fupQ,
          forceNewSession: false,
          isAdminView,
          triggerEl: btn,
        });
      });
    });

    // Bind chat submit -> live optimistic bubble + SSE token stream
    document.getElementById("form-review-ask").addEventListener("submit", e => {
      e.preventDefault();
      const q = String(new FormData(e.target).get("question") || "").trim();
      if (!q) return;
      runStreamingReviewTurn({
        question: q,
        forceNewSession: false,
        isAdminView,
      });
    });

    const newBtn = document.getElementById("btn-new-review-sess");
    if (newBtn) newBtn.addEventListener("click", startNewSession);

    // Manual add personal memory (Buyer)
    const addMemForm = document.getElementById("form-add-personal-mem");
    if (addMemForm) {
      addMemForm.addEventListener("submit", async e => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api("/api/memory/personal/upsert", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ memory_slot: fd.get("memory_slot"), title_cn: fd.get("title_cn"), content_cn: fd.get("content_cn"), source_type: "MANUAL" }),
          });
          await refreshWorkbenchData();
          toast("个人习惯备注已永久保存");
          renderReviewAndMemoryHub(isAdminView);
        } catch (err) { toast(err.message); }
      });
    }

    main.querySelectorAll("[data-toggle-mem]").forEach(btn => {
      btn.addEventListener("click", async () => {
        await api(`/api/memory/personal/${btn.dataset.toggleMem}/toggle`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ is_active: btn.dataset.nextAct === "1" }),
        });
        await refreshWorkbenchData();
        renderReviewAndMemoryHub(isAdminView);
      });
    });

    main.querySelectorAll("[data-apply-rule]").forEach(btn => {
      btn.addEventListener("click", async () => {
        try {
          const r = await api(`/api/memory/domain-rules/${btn.dataset.applyRule}/apply-tuning`, { method: "POST" });
          await refreshWorkbenchData();
          toast(`已采纳校准：${r.old_value} → ${r.new_value}`);
          renderReviewAndMemoryHub(isAdminView);
        } catch (err) { toast(err.message); }
      });
    });
    main.querySelectorAll("[data-rollback-rule]").forEach(btn => {
      btn.addEventListener("click", async () => {
        try {
          const r = await api(`/api/memory/domain-rules/${btn.dataset.rollbackRule}/rollback`, { method: "POST" });
          await refreshWorkbenchData();
          toast(`已一键回滚至原值：${r.restored_value}`);
          renderReviewAndMemoryHub(isAdminView);
        } catch (err) { toast(err.message); }
      });
    });

    if (isAdminView) {
      const reloadKv = async () => {
        const cc = STATE.kvCountry || "US";
        STATE.kvOverview = await api(`/api/knowledge/vault-overview?country_code=${encodeURIComponent(cc)}`);
        renderReviewAndMemoryHub(true);
      };
      document.getElementById("btn-admin-kv-refresh")?.addEventListener("click", async () => {
        try { await reloadKv(); } catch (err) { toast(err.message); }
      });
      document.getElementById("admin-knowledge-sync-box")?.addEventListener("toggle", async e => {
        if (e.currentTarget.open && !STATE.kvOverview) {
          try { await reloadKv(); } catch (_) {}
        }
      });
      document.getElementById("btn-admin-kv-stage-sync")?.addEventListener("click", async e => {
        const btn = e.currentTarget;
        try {
          await withAiLoading(btn, {
            label: "周度知识库预演中",
            stages: ["正在对齐中英素材标签并重算三层贝叶斯后验…"],
          }, async () => {
            const res = await api("/api/knowledge/stage-weekly-sync", { method: "POST" });
            toast(`已生成待审批批次 ${res.batch_id}：结案 ${res.settled_creatives_cnt} 组 · 死户免责 ${res.censored_early_ban_cnt} 组`);
            await reloadKv();
          });
        } catch (err) { toast(err.message); }
      });
      main.querySelectorAll("[data-admin-kv-apply]").forEach(btn => {
        btn.addEventListener("click", async () => {
          try {
            await api(`/api/knowledge/batches/${encodeURIComponent(btn.dataset.adminKvApply)}/apply`, { method: "POST" });
            toast("已审批生效：知识库后验权重已原子更新！");
            await reloadKv();
          } catch (err) { toast(err.message); }
        });
      });
      main.querySelectorAll("[data-admin-kv-rollback]").forEach(btn => {
        btn.addEventListener("click", async () => {
          try {
            await api(`/api/knowledge/batches/${encodeURIComponent(btn.dataset.adminKvRollback)}/rollback`, { method: "POST" });
            toast("已无损回滚至上一版本知识库快照！");
            await reloadKv();
          } catch (err) { toast(err.message); }
        });
      });
    }

    main.querySelectorAll("[data-dim-review]").forEach(btn => {
      btn.addEventListener("click", () => {
        window.scrollTo({ top: 0, behavior: "smooth" });
        runStreamingReviewTurn({
          question: btn.dataset.dimReview,
          forceNewSession: true,
          isAdminView,
          triggerEl: btn,
        });
      });
    });
    bindAiFeedbackEvents(main);
  }

  // =========================================================================
  // ADMIN TAB 5: 系统与货盘配置（多阶梯报价表 + 在线表格 + 成本基键 + 双协议 LLM + 时区户）
  // =========================================================================
  function renderAdminConfig() {
    const main = document.getElementById("app-main");
    const skus = STATE.wb.sku_catalog || [];
    const fxRate = Number(STATE.wb.fx_usd_cny || skus[0]?.fx_usd_cny || 6.67);
    const currView = STATE.skuCurrencyView || "USD"; // "USD" | "CNY" | "ORIGIN"
    const retCurrMode = currView === "CNY" ? "CNY" : "USD";
    const costCurrMode = currView === "USD" ? "USD" : "CNY";
    const retSym = retCurrMode === "CNY" ? "¥" : "$";
    const costSym = costCurrMode === "USD" ? "$" : "¥";
    const pricedSkusCnt = skus.filter(s => s.has_retail_price !== false).length;
    const unpricedSkusCnt = skus.filter(s => s.has_retail_price === false).length;
    const promoSkusCnt = skus.filter(s => s.is_promoted_focus).length;
    const filteredSkus = skus.filter(s => {
      if (STATE.skuFilter === "PRICED" && s.has_retail_price === false) return false;
      if (STATE.skuFilter === "UNPRICED" && s.has_retail_price !== false) return false;
      if (STATE.skuFilter === "PROMOTED" && !s.is_promoted_focus) return false;
      if (STATE.skuSearch) {
        const q = STATE.skuSearch.toLowerCase();
        const hay = `${s.sku_code || ""} ${s.product_full_name || ""} ${s.product_name_en || ""} ${s.spec_label || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    const basisKeys = STATE.wb.available_cost_basis_keys || [];
    const activeBasis = STATE.wb.active_cogs_basis_key || "cost_100box_cny";
    const simCmp = STATE.wb.simulated_profit_comparison || {};
    const snaps = STATE.wb.sku_import_snapshots || [];
    const ai = STATE.wb.ai_status || {};
    const accounts = STATE.wb.vendor_topup_sheet?.accounts || [];
    const sites = STATE.wb.sites || [];
    const allUsers = (STATE.wb.users || []).filter(u => u.role === "BUYER");
    const activeBuyers = allUsers.filter(u => u.is_active);
    const activeAssigns = (STATE.wb.assignments_history || []).filter(a => !a.effective_to_gmt && a.assignment_role === "PRIMARY_BUYER");
    const sitesByUser = {};
    const primaryBySite = {};
    activeAssigns.forEach(a => {
      (sitesByUser[a.user_id] = sitesByUser[a.user_id] || []).push(a.site_display_name || a.site_id);
      primaryBySite[a.site_id] = a.user_id;
    });
    const lexicon = STATE.wb.lexicon || [];
    const swhWrap = STATE.wb.spend_webhook || {};
    const swhCfg = swhWrap.config || {};
    const swhLogs = swhWrap.recent_logs || [];
    const swhMapStr = JSON.stringify(swhCfg.site_code_map || { s0011: "s0001" });

    main.innerHTML = `
      <!-- 0. Team Members Manager (Site/Brand/Domain/Cloak Config Migrated to TECH -> 站点与埋点健康) -->
      <div id="team-site-manager">
        <div class="stage-box">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div>
              <h2 class="section-title">投手账号管理</h2>
              <div class="small muted">独立站域名、对客品牌(蓝V)、斗篷版位与主责分配已迁至【技术运维 → 站点与埋点健康】统一维护；子站日预算上限请在【全盘数据总览】调整。</div>
            </div>
            <span class="pill-ok">在岗 ${activeBuyers.length} 人</span>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>短码</th><th>姓名 / 登录名</th><th>负责站点</th><th>状态</th><th>操作</th></tr></thead>
              <tbody>
                ${allUsers.map(u => `
                  <tr>
                    <td class="mono"><strong>${esc(u.buyer_code)}</strong></td>
                    <td>${esc(u.display_name)} <span class="small muted">(${esc(u.username)})</span></td>
                    <td class="small">${esc((sitesByUser[u.user_id] || []).join("、") || "未分配")}</td>
                    <td><span class="${u.is_active ? "pill-ok" : "pill-muted"}">${u.is_active ? "启用" : "停用"}</span></td>
                    <td>
                      <div class="chip-row">
                        ${u.is_active ? `<button type="button" class="lumi-btn lumi-btn--small" data-jump-buyer="${esc(u.user_id)}">看板</button>` : ""}
                        <button type="button" class="lumi-btn lumi-btn--small" data-edit-buyer="${esc(u.user_id)}">改密</button>
                        <button type="button" class="lumi-btn lumi-btn--small" data-toggle-buyer="${esc(u.user_id)}" data-next-act="${u.is_active ? "0" : "1"}">${u.is_active ? "停用" : "启用"}</button>
                        <button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" data-del-buyer="${esc(u.user_id)}">删除</button>
                      </div>
                    </td>
                  </tr>
                `).join("") || '<tr><td colspan="5" class="muted">暂无投手账号</td></tr>'}
              </tbody>
            </table>
          </div>
          <form id="form-add-buyer" class="recessed-box">
            <div class="sub-title">新增投手</div>
            <div class="form-grid">
              <input class="input" name="buyer_code" placeholder="短码（如 ZS，也将作为登录名）" required>
              <input class="input" name="display_name" placeholder="姓名（如 张三）" required>
              <input class="input" name="password" type="password" placeholder="请设置初始登录密码" required>
              <select class="input" name="site_id">
                <option value="">暂不绑定站点</option>
                ${sites.filter(s => s.is_active).map(s => `<option value="${esc(s.site_id)}">直接指派：${esc(s.site_display_name)}</option>`).join("")}
              </select>
            </div>
            <button type="submit" class="lumi-btn lumi-btn--accent lumi-btn--small" style="align-self:flex-start;">+ 新增投手</button>
          </form>
        </div>
      </div>

      <!-- 1. Flexible SKU Cost / Retail Sheet Importer, Dual-Currency Toggle & Cost Basis Switcher -->
      <div class="stage-box">
        <div class="row-between">
          <div>
            <h2 class="section-title">货盘成本与前端售价管理</h2>
            <div class="small muted">成本表与前端售价表可分开导入；支持 CNY / USD 自动识别与统一汇率口径折算，历史订单快照利润保持不变</div>
          </div>
          <div class="chip-row">
            <a href="/api/admin/skus/export" class="lumi-btn lumi-btn--small">导出 CSV</a>
            ${snaps.length ? `<button type="button" id="btn-sku-rollback" class="lumi-btn lumi-btn--danger lumi-btn--small">回退上一版 (${snaps.length})</button>` : ""}
          </div>
        </div>

        <div class="proposal-box">
          <div class="row-between" style="flex-wrap:wrap; gap:10px;">
            <div class="chip-row">
              <strong>核算成本档：</strong>
              <select id="sel-global-basis" class="input" style="width:auto; font-weight:600;">
                ${basisKeys.map(k => `<option value="${esc(k.key)}" ${k.key === activeBasis ? "selected" : ""}>${esc(k.label)} (${esc(k.key)})</option>`).join("")}
              </select>
              <span class="small muted" style="margin-left:6px;">统一汇率：1 USD =</span>
              <input id="inp-fx-rate" class="cell-edit" style="width:68px;" type="number" step="0.01" min="0.1" value="${fxRate}">
              <span class="small muted">CNY</span>
              <button type="button" id="btn-save-fx" class="lumi-btn lumi-btn--small">保存汇率</button>
              <button type="button" id="btn-recalc-fallback-orders" class="lumi-btn lumi-btn--tonal lumi-btn--small" title="仅重算历史曾按 0.375 兜底估算的实付订单（已锁真实目录成本快照的订单绝不改动）">🔄 重算历史兜底估算单</button>
            </div>
            <div class="chip-row">
              <span class="small muted">显示/编辑口径：</span>
              <button type="button" class="lumi-btn lumi-btn--small ${currView === "USD" ? "lumi-btn--accent" : ""}" data-sku-curr="USD">统一 USD ($)</button>
              <button type="button" class="lumi-btn lumi-btn--small ${currView === "CNY" ? "lumi-btn--accent" : ""}" data-sku-curr="CNY">统一 CNY (¥)</button>
              <button type="button" class="lumi-btn lumi-btn--small ${currView === "ORIGIN" ? "lumi-btn--accent" : ""}" data-sku-curr="ORIGIN">售$ / 本¥ 对照</button>
            </div>
          </div>
          <div class="small muted" style="margin-top:6px;">
            共 <strong>${skus.length}</strong> 款（已配售价 ${pricedSkusCnt} 款${unpricedSkusCnt ? ` · <strong style="color:var(--warn);">待配售价 ${unpricedSkusCnt} 款</strong>` : ""}）
            · 历史冻结毛利 <strong>$${simCmp.frozen_profit_usd ?? 0}</strong> vs 当前档位模拟 <strong>$${simCmp.simulated_profit_usd ?? 0}</strong>（${Number(simCmp.delta_usd || 0) >= 0 ? "+" : ""}$${simCmp.delta_usd ?? 0}）
          </div>
        </div>

        <div class="recessed-box" style="flex-direction:row; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px;">
          <form id="form-sku-upload" class="chip-row" style="margin:0;">
            <input class="input" style="width:auto;" type="file" name="file" accept=".xlsx,.csv" required>
            <button type="submit" class="lumi-btn lumi-btn--tonal lumi-btn--small">导入成本表 / 售价表</button>
          </form>
          <div class="chip-row">
            <input id="sku-search" class="input" style="width:175px; padding:5px 8px;" placeholder="搜 SKU简称 / 产品全称…" value="${esc(STATE.skuSearch)}">
            <select id="sku-filter" class="input" style="width:auto; padding:5px 8px;">
              <option value="ALL" ${STATE.skuFilter === "ALL" ? "selected" : ""}>全部 (${skus.length})</option>
              <option value="PRICED" ${STATE.skuFilter === "PRICED" ? "selected" : ""}>已配售价 (${pricedSkusCnt})</option>
              <option value="UNPRICED" ${STATE.skuFilter === "UNPRICED" ? "selected" : ""}>待配售价 (${unpricedSkusCnt})</option>
              <option value="PROMOTED" ${STATE.skuFilter === "PROMOTED" ? "selected" : ""}>主推款 (${promoSkusCnt})</option>
            </select>
            <button type="button" id="btn-add-sku-row" class="lumi-btn lumi-btn--accent lumi-btn--small">+ 新增商品</button>
          </div>
        </div>

        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>SKU 简称</th><th>产品全称 / 规格</th><th>前端售价(${retSym})</th>
                <th>1盒成本(${costSym})</th><th>50盒成本(${costSym})</th><th>100盒成本(${costSym})</th><th>协议成本(${costSym})</th>
                <th>指定成本档</th><th>生效货本 / 单盒净利</th><th>外部热度</th><th>主推/置顶</th><th>操作</th>
              </tr>
            </thead>
            <tbody>
              ${filteredSkus.map(s => {
                const tMap = costCurrMode === "USD" ? (s.cost_tiers_usd || {}) : (s.cost_tiers || {});
                const retVal = s.has_retail_price === false ? "" : (retCurrMode === "CNY" ? s.retail_price_cny : s.retail_price_usd);
                const retStep = retCurrMode === "CNY" ? "1" : "0.5";
                const costStep = costCurrMode === "USD" ? "0.1" : "1";
                const costMain = currView === "CNY" ? `¥${s.effective_cost_cny}` : `$${s.effective_cost_usd}`;
                const costSub = currView === "CNY" ? `$${s.effective_cost_usd}` : `¥${s.effective_cost_cny}`;
                const profMain = currView === "CNY" ? `¥${s.est_unit_net_profit_cny}` : `$${s.est_unit_net_profit_usd}`;
                return `
                <tr data-sku-row="${esc(s.sku_code)}">
                  <td class="mono"><strong>${esc(s.sku_code)}</strong></td>
                  <td>
                    <input class="input" style="padding:3px 6px; font-size:12px; min-width:165px; margin-bottom:2px;" data-f="product_full_name" value="${esc(s.product_full_name || s.product_name_en || s.product_name_cn)}">
                    <div class="small muted">规格：<input class="cell-edit" style="width:95px; padding:1px 4px; font-size:11px;" data-f="spec_label" value="${esc(s.spec_label || "-")}"></div>
                  </td>
                  <td>
                    <input class="cell-edit" type="number" step="${retStep}" placeholder="待配售价" style="${s.has_retail_price === false ? "border-color:#f59e0b;background:#fffbeb;" : ""}" data-price-cell="1" data-f="retail_price" value="${retVal}">
                    ${s.has_retail_price !== false ? `<div class="small muted mono">${retCurrMode === "CNY" ? "$" + s.retail_price_usd : "¥" + s.retail_price_cny}</div>` : ""}
                  </td>
                  <td><input class="cell-edit" type="number" step="${costStep}" data-price-cell="1" data-f="cost_1box_cny" value="${tMap.cost_1box_cny ?? ""}"></td>
                  <td><input class="cell-edit" type="number" step="${costStep}" data-price-cell="1" data-f="cost_50box_cny" value="${tMap.cost_50box_cny ?? ""}"></td>
                  <td><input class="cell-edit" type="number" step="${costStep}" data-price-cell="1" data-f="cost_100box_cny" value="${tMap.cost_100box_cny ?? ""}"></td>
                  <td><input class="cell-edit" type="number" step="${costStep}" data-price-cell="1" data-f="cost_custom_cny" value="${tMap.cost_custom_cny ?? ""}"></td>
                  <td>
                    <select class="input" style="width:112px; padding:4px 6px; font-size:12px;" data-f="preferred_cost_key">
                      <option value="FOLLOW_GLOBAL" ${!s.preferred_cost_key ? "selected" : ""}>跟随全局档</option>
                      ${basisKeys.map(k => `<option value="${esc(k.key)}" ${s.preferred_cost_key === k.key ? "selected" : ""}>${esc(k.label)}</option>`).join("")}
                    </select>
                  </td>
                  <td class="mono small">
                    ${s.has_cost_price === false
                      ? '<span class="pill-warn">待配成本</span>'
                      : `货本 ${costMain} <span class="muted">(${costSub})</span>`}
                    <br>
                    ${s.has_retail_price === false
                      ? '<span class="pill-warn">待配售价</span>'
                      : (s.has_cost_price === false
                        ? '<span class="muted">补齐成本后算净利</span>'
                        : `<strong style="color:${s.low_margin_warning ? "var(--warn)" : "var(--positive)"};">净利 ${profMain} (${Math.round(s.net_margin_pct * 100)}%)</strong>`)}
                  </td>
                  <td>
                    <select class="input" style="width:92px; padding:4px; font-size:12px;" data-f="external_market_heat">
                      ${[["HOT_EXPLOSIVE", "全网爆款"], ["RISING", "上升趋势"], ["NORMAL", "常规款"], ["COLD", "冷门款"]].map(([v, l]) => `<option value="${v}" ${s.external_market_heat === v ? "selected" : ""}>${l}</option>`).join("")}
                    </select>
                  </td>
                  <td class="small">
                    <label><input type="checkbox" data-f="is_promoted_focus" ${s.is_promoted_focus ? "checked" : ""}>主推</label>
                    <label><input type="checkbox" data-f="is_manual_pinned" ${s.is_manual_pinned ? "checked" : ""}>置顶</label>
                  </td>
                  <td>
                    <div class="chip-row">
                      <button type="button" class="lumi-btn lumi-btn--small" data-save-sku="${esc(s.sku_code)}">保存</button>
                      <button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" data-del-sku="${esc(s.sku_code)}">删</button>
                    </div>
                  </td>
                </tr>
                `;
              }).join("") || '<tr><td colspan="12" class="muted">无匹配商品记录</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>

      <!-- 1.5 Executive Company-Level Breakeven, 1.5x-5x Scaling Floor & Hiring Seat ROI Sandbox -->
      ${(() => {
        const sb = STATE.roasSandboxOverride || STATE.wb.roas_sandbox;
        if (!sb) return "";
        const ht = sb.hiring_translator || {};
        const cs = sb.cold_start_reserve || {};
        return `
        <div class="stage-box" id="admin-roas-sandbox">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div>
              <h2 class="section-title">📈 公司级盈亏平衡与 1.5x–5x 扩量 / 扩编 ROAS 决策沙盘</h2>
              <div class="small muted">自动贯通当前生效拿货成本档（${esc(sb.active_cogs_basis_label || "-")}）、真实通道费率与充值点位；推演摊入团队固定月开支后的扩量最低 ROAS 底线与扩招工位回本消耗</div>
            </div>
            <span class="pill-tag mono">单品贡献毛利率 ${sb.effective_contribution_margin_pct}% · 单品保本 ROAS ${sb.product_breakeven_roas}</span>
          </div>

          <form id="form-roas-sandbox" class="recessed-box" style="gap:10px;">
            <div class="form-grid">
              <div class="field">
                <label>月固定运营开支 ($ USD · 团队/服务器/养户)</label>
                <input class="input mono" type="number" step="100" min="0" name="monthly_fixed_cost_usd" value="${sb.monthly_fixed_cost_usd}">
              </div>
              <div class="field">
                <label>模拟月广告总消耗 ($ USD)</label>
                <input class="input mono" type="number" step="500" min="500" name="monthly_ad_spend_usd" value="${sb.monthly_ad_spend_usd}">
              </div>
              <div class="field">
                <label>当前/目标整体 ROAS</label>
                <input class="input mono" type="number" step="0.05" min="0.5" name="current_roas" value="${sb.current_roas}">
              </div>
              <div class="field">
                <label>拟扩招单名投手综合月成本 (¥ CNY)</label>
                <input class="input mono" type="number" step="500" min="1000" name="new_hire_monthly_cny" value="${ht.new_hire_monthly_cny ?? 15000}">
              </div>
            </div>
            <div class="row-between" style="flex-wrap:wrap; gap:8px;">
              <span class="small muted">参考客单价 <strong>$${sb.aov_usd}</strong> · 单品保本 CPA <strong>$${sb.breakeven_cpa_usd}</strong> · 汇率 ${sb.fx_usd_cny}</span>
              <div class="chip-row">
                ${STATE.roasSandboxOverride ? `<button type="button" id="btn-reset-roas-sandbox" class="lumi-btn lumi-btn--small">恢复实盘默认</button>` : ""}
                <button type="submit" class="lumi-btn lumi-btn--accent lumi-btn--small">实时重算并保存固定开支基准</button>
              </div>
            </div>
          </form>

          <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(185px, 1fr)); gap:10px;">
            <div class="proposal-box">
              <div class="small muted">单品广告保本 ROAS</div>
              <div class="mono" style="font-size:20px; font-weight:700;">${sb.product_breakeven_roas}</div>
              <div class="small muted">不含固定人力开支</div>
            </div>
            <div class="proposal-box">
              <div class="small muted">公司全成本保本 ROAS</div>
              <div class="mono" style="font-size:20px; font-weight:700; color:${sb.current_roas >= sb.company_breakeven_roas ? "var(--positive)" : "var(--error)"};">${sb.company_breakeven_roas}</div>
              <div class="small muted">摊入月固定 $${sb.monthly_fixed_cost_usd} 后</div>
            </div>
            <div class="proposal-box">
              <div class="small muted">当前规模预估公司月净利</div>
              <div class="mono" style="font-size:20px; font-weight:700; color:${sb.company_net_profit_monthly_usd >= 0 ? "var(--positive)" : "var(--error)"};">$${sb.company_net_profit_monthly_usd}</div>
              <div class="small muted">折合 ¥${sb.company_net_profit_monthly_cny} / 月</div>
            </div>
            <div class="proposal-box">
              <div class="small muted">新站12个月冷启动安全备金</div>
              <div class="mono" style="font-size:20px; font-weight:700;">$${cs.recommended_startup_capital_usd ?? 0}</div>
              <div class="small muted">最大回撤 $${cs.max_cumulative_drawdown_usd ?? 0}${cs.estimated_payback_month ? ` · 第 ${cs.estimated_payback_month} 月回正` : ""}</div>
            </div>
          </div>

          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>扩量倍数</th>
                  <th>扩量后月消耗 / 日消耗</th>
                  <th>利润不缩水最低 ROAS 底线</th>
                  <th>允许当前 ROAS 回撤幅度</th>
                  <th>公司不亏钱最低 ROAS 底线</th>
                  <th>若维持当前 ROAS 预估月净利</th>
                </tr>
              </thead>
              <tbody>
                ${(sb.scaling_table || []).map(row => `
                  <tr>
                    <td><strong>${esc(row.label)}</strong></td>
                    <td class="mono">$${row.scaled_monthly_spend_usd} <span class="muted">($${row.scaled_daily_spend_usd}/天)</span></td>
                    <td class="mono"><strong style="color:var(--primary);">${row.keep_current_profit_min_roas}</strong></td>
                    <td class="mono">-${row.allowed_roas_drop_pct}%</td>
                    <td class="mono">${row.company_zero_loss_min_roas}</td>
                    <td class="mono" style="color:${row.projected_net_profit_if_roas_holds_usd >= 0 ? "var(--positive)" : "var(--error)"};"><strong>$${row.projected_net_profit_if_roas_holds_usd}</strong></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>

          <div class="recessed-box small" style="border-left:4px solid ${ht.ready_to_hire ? "#16a34a" : "#f59e0b"};">
            <div><strong>👥 扩招投手工位翻译器：</strong>${esc(ht.verdict_cn || "")}</div>
          </div>
        </div>
        `;
      })()}

      <!-- 2. Read-Only AI Engine Status (Keys Isolated to TECH) + Ad Account Timezone Ledger -->
      <div class="grid-2">
        <div class="stage-box">
          <div class="row-between">
            <span class="sub-title">AI 推理与外部采集底座运行状态（只读）</span>
            <span class="${ai.active ? "pill-ok" : "pill-warn"}">${ai.active ? esc(ai.provider_label_cn) + " · " + esc(ai.model || "") + " 在线" : "本地规则引擎运行中"}</span>
          </div>
          <div class="recessed-box small">
            <div><strong>日常/多模态审图模型：</strong><span class="mono">${esc(ai.model || "-")}</span>（思考深度：${esc(ai.reasoning_effort || "-")}）</div>
            <div><strong>深度复盘推理模型：</strong><span class="mono">${esc(ai.pro_model || "-")}</span>（思考深度：${esc(ai.pro_reasoning_effort || "-")}）</div>
            <div><strong>极速预生成模型：</strong><span class="mono">${esc(ai.fast_model || "-")}</span></div>
            <div class="muted" style="margin-top:4px;">权限物理隔离：OpenAI / Gemini API Key 及外部三方采集（SearchAPI / ScrapeCreators / Apify）密钥与定时调度已全部剥离至独立 <strong>tech</strong> 技术运维账号管理，业务页隐藏所有密钥表单以防误改。</div>
          </div>
        </div>

        <div class="stage-box">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <span class="sub-title">广告户资产账本与一键封停/历史归档</span>
            <div class="chip-row">
              <label class="small"><input type="checkbox" id="chk-admin-batch-legacy" checked> 同步标为老站未绑码基线</label>
              <button type="button" id="btn-admin-batch-dead" class="lumi-btn lumi-btn--danger lumi-btn--small">批量归档历史死户 / 老站</button>
              <button type="button" id="btn-admin-reconcile-legacy" class="lumi-btn lumi-btn--accent lumi-btn--small">🧹 一键清洗已导入老站/死户历史状态</button>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th style="width:28px;"><input type="checkbox" id="chk-admin-all-accts"></th><th>广告户编号</th><th>站点</th><th>时区</th><th>运行状态</th><th>快捷操作</th></tr></thead>
              <tbody>
                ${accounts.map(a => {
                  const isOp = a.account_is_operable !== false && (a.account_status === "ACTIVE" || a.account_status === "PAUSED_OPERABLE");
                  return `
                  <tr>
                    <td><input type="checkbox" class="chk-admin-acct" value="${esc(a.ad_account_id)}"></td>
                    <td class="mono"><strong>${esc(a.ad_account_id)}</strong></td>
                    <td>${esc(a.site_id)}</td>
                    <td>${a.account_timezone === "Asia/Shanghai" ? '<span class="pill-warn">存量+8户</span>' : '<span class="pill-ok">美西 UTC-8</span>'}</td>
                    <td><span class="${isOp ? "pill-ok" : "pill-err"}">${esc(a.account_status_cn || a.account_status)}</span></td>
                    <td>
                      <div class="chip-row">
                        ${isOp
                          ? `<button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" data-mark-acct-dead="${esc(a.ad_account_id)}" data-site-id="${esc(a.site_id)}" data-next-status="BANNED">标记该户已封/停用</button>`
                          : `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-mark-acct-dead="${esc(a.ad_account_id)}" data-site-id="${esc(a.site_id)}" data-next-status="ACTIVE">恢复在投</button>`}
                      </div>
                    </td>
                  </tr>
                `;
                }).join("")}
              </tbody>
            </table>
          </div>
          <form id="form-add-account" class="form-grid">
            <input class="input" name="ad_account_id" placeholder="新广告户编号" required>
            <select class="input" name="site_id">${sites.filter(s => s.is_active).map(s => `<option value="${esc(s.site_id)}">${esc(s.site_display_name)}</option>`).join("")}</select>
            <select class="input" name="account_timezone">
              <option value="UTC-8" selected>UTC-8 (恒定美西 · 固定北京16:00切日)</option>
              <option value="Asia/Shanghai">Asia/Shanghai (存量+8老户)</option>
            </select>
            <select class="input" name="account_status">
              <option value="ACTIVE" selected>正常在投可操作 (ACTIVE)</option>
              <option value="LEGACY_READONLY">历史只读死户 (LEGACY_READONLY)</option>
              <option value="BANNED">已封禁死户 (BANNED)</option>
            </select>
            <button type="submit" class="lumi-btn lumi-btn--tonal">登记广告户</button>
          </form>
        </div>
      </div>

      <!-- 2b. VialCove Spend Webhook Push Center (V3.4.0) -->
      <div class="stage-box" id="admin-spend-webhook-box">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div>
            <h2 class="section-title" style="margin:0;">总后台广告消耗主动推送 Webhook（V3.4.0）</h2>
            <div class="small muted">CSV 上传入库后自动按「广告户 × 美西日」聚合求和并后台推送至总后台；手动建户自动传户名（如 ZHT11231710），地瓜 s0011 自动对齐 s0001。</div>
          </div>
          <span class="${swhCfg.ready_to_push ? "pill-ok" : (swhCfg.configured ? "pill-warn" : "pill-muted")}">
            ${swhCfg.ready_to_push ? "自动推送已开启" : (swhCfg.configured ? "已配密钥 · 未开启" : "待配置 Token")}
          </span>
        </div>

        <form id="form-spend-webhook-cfg" class="recessed-box" style="gap:10px;">
          <div class="form-grid">
            <div class="field">
              <label>消耗推送接口 URL</label>
              <input class="input mono" name="endpoint_url" value="${esc(swhCfg.endpoint_url || "https://vialcoveresearch.com/index.php?rest_route=/ad-asset-brain/v1/webhook/spend")}" required>
            </div>
            <div class="field">
              <label>连通性自检 Ping URL</label>
              <input class="input mono" name="ping_url" value="${esc(swhCfg.ping_url || "https://vialcoveresearch.com/index.php?rest_route=/ad-asset-brain/v1/webhook/ping")}" required>
            </div>
            <div class="field">
              <label>X-AAB-Token 密钥（当前：${esc(swhCfg.masked_token || "未设置")}）</label>
              <input class="input" type="password" name="token" placeholder="粘贴总后台复制的 Token（留空保持不变）">
            </div>
            <div class="field">
              <label>店铺编码映射 JSON（默认将地瓜 s0011 映射为 s0001）</label>
              <input class="input mono" name="site_code_map" value="${esc(swhMapStr)}">
            </div>
          </div>
          <div class="chip-row" style="flex-wrap:wrap; gap:14px;">
            <label class="small"><input type="checkbox" name="enabled" ${swhCfg.enabled ? "checked" : ""}> CSV 上传后后台自动推送（正式日结 + 盘中快照）</label>
            <label class="small"><input type="checkbox" name="enforce_hmac" ${swhCfg.enforce_hmac ? "checked" : ""}> 启用强制 HMAC-SHA256 防重放签名</label>
            <label class="small"><input type="checkbox" name="skip_zero_spend" ${swhCfg.skip_zero_spend !== false ? "checked" : ""}> 自动跳过 $0.00 空消耗日</label>
          </div>
          <div class="chip-row" style="flex-wrap:wrap; gap:8px;">
            <button type="submit" class="lumi-btn lumi-btn--accent lumi-btn--small">保存 Webhook 配置</button>
            <button type="button" id="btn-swh-ping" class="lumi-btn lumi-btn--tonal lumi-btn--small">📡 Ping 连通自检</button>
            <button type="button" id="btn-swh-dryrun" class="lumi-btn lumi-btn--tonal lumi-btn--small">🧪 Dry-Run 预演联调</button>
            <button type="button" id="btn-swh-backfill" class="lumi-btn lumi-btn--small">🚀 一键回灌全部历史消耗</button>
          </div>
        </form>

        <div id="swh-action-preview" class="recessed-box small is-hidden"></div>

        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>时间 (UTC)</th><th>触发来源</th><th>条数 / 总消耗</th><th>推送结果</th><th>命中 / 告警</th><th>操作</th></tr></thead>
            <tbody>
              ${swhLogs.slice(0, 10).map(l => {
                const st = String(l.remote_status || "ERROR").toUpperCase();
                const pillCls = st === "OK" ? "pill-ok" : (st === "WARN" ? "pill-warn" : "pill-err");
                const warnTxt = (l.warnings && l.warnings.length) ? l.warnings[0] : (l.error_message || "-");
                return `
                  <tr>
                    <td class="mono small">${esc((l.created_at || "").slice(0, 19).replace("T", " "))}</td>
                    <td class="small">${esc(l.trigger_source)}${l.dry_run ? ' <span class="pill-muted">预演</span>' : ""}${l.site_id ? ` <span class="mono muted">${esc(l.site_id)}</span>` : ""}</td>
                    <td class="mono small">${l.records_count || 0} 条 · $${Number(l.total_spend_usd || 0).toFixed(2)}</td>
                    <td><span class="${pillCls}">${esc(st)}</span>${l.http_status ? ` <span class="mono small muted">HTTP ${l.http_status}</span>` : ""}</td>
                    <td class="small">命中 ${l.matched_rows || 0} · 未匹配户 ${l.unmatched_accounts || 0}${warnTxt !== "-" ? `<div class="muted">${esc(String(warnTxt).slice(0, 80))}</div>` : ""}</td>
                    <td>${!l.dry_run ? `<button type="button" class="lumi-btn lumi-btn--small" data-swh-retry="${esc(l.log_id)}">重推</button>` : '<span class="small muted">-</span>'}</td>
                  </tr>
                `;
              }).join("") || '<tr><td colspan="6" class="muted">暂无推送记录（配好 Token 后可先点【Ping 连通自检】或【Dry-Run 预演联调】）</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>

      <!-- 3. Compliance Lexicon Hot Update -->
      <div class="stage-box">
        <div class="row-between">
          <span class="sub-title">动态合规红线词库与废弃品牌拦截（热更新 0 重启生效）</span>
          <span class="small muted">共 ${lexicon.length} 条规则</span>
        </div>
        <form id="form-add-lexicon" class="form-grid">
          <select class="input" name="entry_type">
            <option value="DEPRECATED_BRAND_WORD">废弃品牌词拦截</option>
            <option value="BANNED_MEDICAL_TERM">高危医疗词拦截</option>
            <option value="BANNED_VISUAL_RULE">高危视觉禁令</option>
            <option value="BANNED_INQUIRY_PHRASE">低意向询盘词提醒</option>
          </select>
          <input class="input" name="pattern_text" placeholder="关键词或正则表达式" required>
          <input class="input" name="reason_note" placeholder="白话拦截说明">
          <button type="submit" class="lumi-btn lumi-btn--accent">新增合规规则</button>
        </form>
      </div>
    `;

    // ---- Team Member & Site Manager Event Handlers ----
    document.getElementById("form-add-buyer").addEventListener("submit", async e => {
      e.preventDefault();
      const body = Object.fromEntries(new FormData(e.target).entries());
      try {
        const r = await api("/api/admin/users", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
        await refreshWorkbenchData();
        toast(`已新增投手 ${r.buyer_code}（右上角视角切换器已实时同步）`);
        renderAdminConfig();
      } catch (err) { toast(err.message); }
    });

    main.querySelectorAll("[data-jump-buyer]").forEach(btn => {
      btn.addEventListener("click", async () => {
        STATE.previewUserId = btn.dataset.jumpBuyer;
        syncAdminPreviewSelect();
        STATE.activeTab = "my_cockpit";
        renderNavTabs();
        await switchTab("my_cockpit");
      });
    });

    main.querySelectorAll("[data-edit-buyer]").forEach(btn => {
      btn.addEventListener("click", () => {
        const u = allUsers.find(x => x.user_id === btn.dataset.editBuyer);
        if (!u) return;
        openModal(`编辑投手 · ${u.display_name} (${u.buyer_code})`, `
          <form id="form-edit-buyer-modal" style="display:flex; flex-direction:column; gap:10px;">
            <div class="form-grid">
              <div class="field"><label>姓名</label><input class="input" name="display_name" value="${esc(u.display_name)}" required></div>
              <div class="field"><label>登录账号</label><input class="input" name="username" value="${esc(u.username)}" required></div>
              <div class="field"><label>新密码（留空不改）</label><input class="input" type="password" name="password" placeholder="留空保持原密码"></div>
              <div class="field"><label>每周新图试错额度</label><input class="input" type="number" name="weekly_explore_quota" value="${u.weekly_explore_quota ?? 2}"></div>
            </div>
            <button type="submit" class="lumi-btn lumi-btn--accent">保存修改</button>
          </form>
        `);
        document.getElementById("form-edit-buyer-modal").addEventListener("submit", async ev => {
          ev.preventDefault();
          const body = Object.fromEntries(new FormData(ev.target).entries());
          body.user_id = u.user_id;
          body.buyer_code = u.buyer_code;
          body.weekly_explore_quota = Number(body.weekly_explore_quota || 2);
          await api("/api/admin/users", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
          closeModal();
          await refreshWorkbenchData();
          toast("投手信息已更新");
          renderAdminConfig();
        });
      });
    });

    main.querySelectorAll("[data-toggle-buyer]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const nextAct = btn.dataset.nextAct === "1";
        await api("/api/admin/users", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ user_id: btn.dataset.toggleBuyer, is_active: nextAct }),
        });
        await refreshWorkbenchData();
        toast(nextAct ? "已启用该投手账号" : "已停用该投手账号（已从右上角切换器移除）");
        renderAdminConfig();
      });
    });

    main.querySelectorAll("[data-del-buyer]").forEach(btn => {
      btn.addEventListener("click", async () => {
        try {
          const r = await api(`/api/admin/users/${encodeURIComponent(btn.dataset.delBuyer)}`, { method: "DELETE" });
          await refreshWorkbenchData();
          toast(r.mode === "DELETED" ? "已彻底删除该账号" : "该投手有历史订单/消耗记录，已归档停用并从列表隐藏");
          renderAdminConfig();
        } catch (err) { toast(err.message); }
      });
    });

    // Bind Global Cost Basis Switch, FX Rate Save & Currency Display Mode
    document.getElementById("sel-global-basis").addEventListener("change", async e => {
      try {
        await api("/api/admin/skus/cost-basis", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ active_cogs_basis_key: e.target.value }),
        });
        await refreshWorkbenchData();
        toast("核算成本档已切换，净利与预警线已实时重算");
        renderAdminConfig();
      } catch (err) { toast(err.message); }
    });

    document.getElementById("btn-save-fx").addEventListener("click", async () => {
      const val = Number(document.getElementById("inp-fx-rate").value);
      if (!val || val <= 0) { toast("请输入有效汇率"); return; }
      try {
        await api("/api/admin/skus/cost-basis", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ fx_usd_cny: val }),
        });
        STATE.roasSandboxOverride = null;
        await refreshWorkbenchData();
        toast(`统一折算汇率已更新为 1 USD = ${val} CNY`);
        renderAdminConfig();
      } catch (err) { toast(err.message); }
    });

    document.getElementById("btn-recalc-fallback-orders")?.addEventListener("click", async () => {
      if (!confirm("确认仅对历史按 0.375 兜底估算的实付订单重算最新货盘成本与专线运费？（已锁真实目录成本快照的订单不会改动）")) return;
      try {
        const r = await api("/api/admin/orders/recalc-fallback-costs", { method: "POST" });
        await refreshWorkbenchData();
        toast(`重算完成：更新 ${r.recalculated_orders_cnt} 笔兜底估算单（跳过 ${r.skipped_locked_orders_cnt} 笔已锁真实快照单，账面净利变动 ${r.delta_acct_profit_usd >= 0 ? "+" : ""}$${r.delta_acct_profit_usd}）`);
        renderAdminConfig();
      } catch (err) { toast(err.message); }
    });

    const roasForm = document.getElementById("form-roas-sandbox");
    if (roasForm) {
      roasForm.addEventListener("submit", async e => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const body = {
          persist: true,
          monthly_fixed_cost_usd: Number(fd.get("monthly_fixed_cost_usd") || 0),
          monthly_ad_spend_usd: Number(fd.get("monthly_ad_spend_usd") || 0),
          current_roas: Number(fd.get("current_roas") || 0),
          new_hire_monthly_cny: Number(fd.get("new_hire_monthly_cny") || 15000),
        };
        try {
          const r = await api("/api/admin/roas-sandbox", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          });
          STATE.roasSandboxOverride = r.roas_sandbox;
          if (STATE.wb) STATE.wb.roas_sandbox = r.roas_sandbox;
          toast("公司级扩量与扩编 ROAS 沙盘已实时重算并保存");
          renderAdminConfig();
        } catch (err) { toast(err.message); }
      });
    }
    const resetSandboxBtn = document.getElementById("btn-reset-roas-sandbox");
    if (resetSandboxBtn) {
      resetSandboxBtn.addEventListener("click", async () => {
        STATE.roasSandboxOverride = null;
        await refreshWorkbenchData();
        toast("已恢复实盘默认参数");
        renderAdminConfig();
      });
    }

    main.querySelectorAll("[data-sku-curr]").forEach(btn => {
      btn.addEventListener("click", () => {
        STATE.skuCurrencyView = btn.dataset.skuCurr;
        renderAdminConfig();
      });
    });

    const skuSearchEl = document.getElementById("sku-search");
    if (skuSearchEl) {
      skuSearchEl.addEventListener("input", e => {
        STATE.skuSearch = e.target.value;
        const pos = e.target.selectionStart;
        renderAdminConfig();
        const nextEl = document.getElementById("sku-search");
        if (nextEl) { nextEl.focus(); nextEl.setSelectionRange(pos, pos); }
      });
    }
    const skuFilterEl = document.getElementById("sku-filter");
    if (skuFilterEl) {
      skuFilterEl.addEventListener("change", e => {
        STATE.skuFilter = e.target.value;
        renderAdminConfig();
      });
    }

    // Track dirty price/cost inputs so untouched converted cells never suffer round-trip FX drift
    main.querySelectorAll("tr[data-sku-row] [data-price-cell]").forEach(inp => {
      inp.addEventListener("input", () => { inp.dataset.dirty = "1"; });
    });

    // Bind inline SKU save & delete
    main.querySelectorAll("[data-save-sku]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const code = btn.dataset.saveSku;
        const tr = main.querySelector(`tr[data-sku-row="${code}"]`);
        const payload = {
          sku_code: code,
          retail_currency: retCurrMode,
          cost_currency: costCurrMode,
        };
        tr.querySelectorAll("[data-f]").forEach(inp => {
          const f = inp.dataset.f;
          if (inp.type === "checkbox") {
            payload[f] = inp.checked;
          } else if (inp.dataset.priceCell) {
            if (inp.dataset.dirty === "1") {
              payload[f] = inp.value === "" ? "" : Number(inp.value);
            }
          } else {
            payload[f] = inp.value;
          }
        });
        try {
          await api("/api/admin/skus", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
          await refreshWorkbenchData();
          toast(`已保存 ${code}`);
          renderAdminConfig();
        } catch (err) { toast(err.message); }
      });
    });

    main.querySelectorAll("[data-del-sku]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const code = btn.dataset.delSku;
        try {
          await api(`/api/admin/skus/${encodeURIComponent(code)}`, { method: "DELETE" });
          await refreshWorkbenchData();
          toast(`已删除 ${code}`);
          renderAdminConfig();
        } catch (err) { toast(err.message); }
      });
    });

    // Add new SKU row modal (Unified SKU 简称 + 产品全称 + CNY/USD currency choice + optional retail price)
    document.getElementById("btn-add-sku-row").addEventListener("click", () => {
      openModal("新增商品", `
        <form id="form-new-sku" style="display:flex; flex-direction:column; gap:10px;">
          <div class="form-grid">
            <div class="field"><label>SKU 简称</label><input class="input" name="sku_code" placeholder="如 RT60" required></div>
            <div class="field"><label>产品全称</label><input class="input" name="product_full_name" placeholder="如 Retatrutide 60mg*10vials" required></div>
            <div class="field"><label>规格（可留空自动提取）</label><input class="input" name="spec_label" placeholder="如 60mg*10vials"></div>
            <div class="field">
              <label>前端售价（可留空=待配售价）</label>
              <div class="chip-row">
                <select class="input" style="width:86px;" name="retail_currency">
                  <option value="USD" selected>USD $</option>
                  <option value="CNY">CNY ¥</option>
                </select>
                <input class="input" style="flex:1;" type="number" step="0.01" name="retail_price" placeholder="选填">
              </div>
            </div>
            <div class="field">
              <label>拿货成本币种</label>
              <select class="input" name="cost_currency">
                <option value="CNY" selected>CNY 人民币 (¥)</option>
                <option value="USD">USD 美元 ($)</option>
              </select>
            </div>
            <div class="field"><label>1盒成本</label><input class="input" type="number" step="0.01" name="cost_1box_cny" placeholder="选填"></div>
            <div class="field"><label>50盒成本</label><input class="input" type="number" step="0.01" name="cost_50box_cny" placeholder="选填"></div>
            <div class="field"><label>100盒成本</label><input class="input" type="number" step="0.01" name="cost_100box_cny" placeholder="选填"></div>
          </div>
          <button type="submit" class="lumi-btn lumi-btn--accent">保存商品</button>
        </form>
      `);
      document.getElementById("form-new-sku").addEventListener("submit", async e => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const body = Object.fromEntries(fd.entries());
        for (const k of ["retail_price", "cost_100box_cny", "cost_50box_cny", "cost_1box_cny"]) {
          if (body[k] !== "" && body[k] != null) body[k] = Number(body[k]); else delete body[k];
        }
        await api("/api/admin/skus", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
        closeModal();
        await refreshWorkbenchData();
        toast("已新增商品");
        renderAdminConfig();
      });
    });

    // SKU Cost / Retail Sheet Upload -> Decoupled Scope + Unified Short/Full Name + CNY/USD Mapping Modal
    document.getElementById("form-sku-upload").addEventListener("submit", async e => {
      e.preventDefault();
      const formSku = e.target;
      const fd = new FormData(formSku);
      const skuBtn = formSku.querySelector('button[type="submit"]');
      try {
        const prev = await withAiLoading(skuBtn, {
          label: "AI 智能识别表头中",
          bannerHost: formSku,
          stages: ["正在解析报价表结构并由 AI 自动映射成本档与售价列…"],
        }, () => api("/api/admin/skus/parse-preview", { method: "POST", body: fd }));
        STATE.skuPreviewData = prev;
        const m = prev.suggested_mapping || {};
        const initScope = prev.suggested_import_scope || "COST_ONLY";
        const detectedTiers = prev.detected_cost_tier_columns || [];
        const opts = h => prev.headers.map(col => `<option value="${esc(col)}" ${col === h ? "selected" : ""}>${esc(col)}</option>`).join("");

        openModal(`导入确认 · ${prev.filename}（共 ${prev.total_rows} 行）`, `
          <div style="display:flex; flex-direction:column; gap:10px;">
            <div class="form-grid">
              <div class="field" style="grid-column:1 / -1;">
                <label>本张表导入内容</label>
                <select class="input" id="map-scope" style="font-weight:600;">
                  <option value="COST_ONLY" ${initScope === "COST_ONLY" ? "selected" : ""}>工厂成本表（仅导入拿货成本 · 已有售价保留，新商品标为待配售价）</option>
                  <option value="RETAIL_ONLY" ${initScope === "RETAIL_ONLY" ? "selected" : ""}>前端售价表（按 SKU 简称匹配更新售价 · 已有拿货成本保留）</option>
                  <option value="BOTH" ${initScope === "BOTH" ? "selected" : ""}>综合报价表（同时导入拿货成本与前端售价）</option>
                </select>
              </div>
              <div class="field"><label>SKU 简称列</label><select class="input" id="map-sku">${opts(m.sku_code)}</select></div>
              <div class="field"><label>产品全称列</label><select class="input" id="map-fullname"><option value="">(不更新全称)</option>${opts(m.product_full_name || m.product_name_en || m.product_name_cn)}</select></div>
              <div class="field"><label>规格列</label><select class="input" id="map-spec"><option value="">(从产品全称自动提取)</option>${opts(m.spec_label)}</select></div>
              <div class="field" id="field-map-mode">
                <label>导入方式</label>
                <select class="input" id="map-mode">
                  <option value="INCREMENTAL">增量合并（保留已有售价/成本与主推设置）</option>
                  <option value="OVERWRITE">全表覆盖（导入前自动备份快照）</option>
                </select>
              </div>
            </div>

            <div id="box-map-cost" class="recessed-box small">
              <div class="row-between" style="flex-wrap:wrap; gap:8px;">
                <strong>拿货成本列（识别到 ${detectedTiers.length} 档）</strong>
                <div class="chip-row">
                  <span>成本币种：</span>
                  <select class="input" style="width:auto; padding:3px 8px;" id="map-cost-curr">
                    <option value="CNY" ${prev.detected_cost_currency !== "USD" ? "selected" : ""}>CNY 人民币 (¥ / 元)</option>
                    <option value="USD" ${prev.detected_cost_currency === "USD" ? "selected" : ""}>USD 美元 ($)</option>
                  </select>
                  ${prev.cost_currency_auto_detected ? '<span class="pill-ok">已自动识别币种</span>' : ""}
                </div>
              </div>
              ${detectedTiers.length
                ? `<div class="chip-row" style="margin-top:4px;">${detectedTiers.map(c => `<span class="pill-tag">${esc(c.source_column)} → ${esc(c.tier_label)} (${esc(c.tier_key)})</span>`).join(" ")}</div>`
                : `<div class="field" style="margin-top:4px;"><label>未自动识别到阶梯表头，请手动指定单盒拿货价列：</label><select class="input" id="map-manual-cost"><option value="">-- 请选择成本列 --</option>${opts("")}</select></div>`}
            </div>

            <div id="box-map-retail" class="recessed-box small">
              <div class="form-grid">
                <div class="field">
                  <label>前端售价列</label>
                  <select class="input" id="map-retail"><option value="">-- 请选择售价列 --</option>${opts(m.retail_price || m.retail_price_usd)}</select>
                </div>
                <div class="field">
                  <label>售价币种 ${prev.retail_currency_auto_detected ? '<span class="pill-ok">自动识别</span>' : ""}</label>
                  <select class="input" id="map-retail-curr">
                    <option value="USD" ${prev.detected_retail_currency !== "CNY" ? "selected" : ""}>USD 美元 ($)</option>
                    <option value="CNY" ${prev.detected_retail_currency === "CNY" ? "selected" : ""}>CNY 人民币 (¥ / 元)</option>
                  </select>
                </div>
                <div class="field" id="field-unknown-policy" style="grid-column:1 / -1;">
                  <label>库内不存在的新 SKU 处理方式</label>
                  <select class="input" id="map-unknown-policy">
                    <option value="CREATE">顺带新建商品（标为待配成本）</option>
                    <option value="SKIP">跳过，仅更新库内已有 SKU 的售价</option>
                  </select>
                </div>
              </div>
            </div>

            <div class="row-between small recessed-box" style="flex-direction:row; align-items:center; flex-wrap:wrap;">
              <div class="chip-row">
                <span>折算汇率基准：1 USD =</span>
                <input class="cell-edit" style="width:72px;" type="number" step="0.01" min="0.1" id="map-fx-rate" value="${prev.current_fx_usd_cny || fxRate}">
                <span>CNY</span>
              </div>
              <label><input type="checkbox" id="map-persist-fx"> 同步更新全局汇率</label>
            </div>

            <div id="map-live-preview" class="table-wrap"></div>

            <button type="button" id="btn-confirm-sku-import" class="lumi-btn lumi-btn--accent" style="justify-content:center;">确认导入全部 ${prev.total_rows} 行</button>
          </div>
        `);

        const syncScopeUi = () => {
          const sc = document.getElementById("map-scope").value;
          document.getElementById("box-map-cost").style.display = sc === "RETAIL_ONLY" ? "none" : "flex";
          document.getElementById("box-map-retail").style.display = sc === "COST_ONLY" ? "none" : "block";
          document.getElementById("field-map-mode").style.display = sc === "RETAIL_ONLY" ? "none" : "flex";
          const unkEl = document.getElementById("field-unknown-policy");
          if (unkEl) unkEl.style.display = sc === "RETAIL_ONLY" ? "flex" : "none";

          // Render 3-row live sample preview
          const skuC = document.getElementById("map-sku").value;
          const fnC = document.getElementById("map-fullname").value;
          const retC = document.getElementById("map-retail")?.value || "";
          const cCurr = document.getElementById("map-cost-curr")?.value || "CNY";
          const rCurr = document.getElementById("map-retail-curr")?.value || "USD";
          const manualCostC = document.getElementById("map-manual-cost")?.value || "";
          const activeTiers = detectedTiers.length
            ? detectedTiers
            : (manualCostC ? [{ source_column: manualCostC, tier_label: "1盒拿货价" }] : []);
          const sample = (prev.preview_rows || []).slice(0, 3);
          document.getElementById("map-live-preview").innerHTML = `
            <table class="data-table">
              <thead>
                <tr>
                  <th>SKU 简称</th><th>产品全称</th>
                  ${sc !== "RETAIL_ONLY" ? `<th>成本预览 (${cCurr})</th>` : ""}
                  ${sc !== "COST_ONLY" ? `<th>售价预览 (${rCurr})</th>` : ""}
                </tr>
              </thead>
              <tbody>
                ${sample.map(r => `
                  <tr>
                    <td class="mono"><strong>${esc(r[skuC] || "-")}</strong></td>
                    <td class="small">${esc(fnC ? (r[fnC] || "-") : "(保持原全称)")}</td>
                    ${sc !== "RETAIL_ONLY" ? `<td class="mono small">${activeTiers.map(t => `${esc(t.tier_label)}: ${esc(r[t.source_column] || "-")}`).join(" / ") || "-"}</td>` : ""}
                    ${sc !== "COST_ONLY" ? `<td class="mono small">${esc(retC ? (r[retC] || "待配售价") : "未选列")}</td>` : ""}
                  </tr>
                `).join("")}
              </tbody>
            </table>
          `;
        };

        ["map-scope", "map-sku", "map-fullname", "map-spec", "map-cost-curr", "map-retail", "map-retail-curr", "map-manual-cost"].forEach(id => {
          const el = document.getElementById(id);
          if (el) el.addEventListener("change", syncScopeUi);
        });
        syncScopeUi();

        document.getElementById("btn-confirm-sku-import").addEventListener("click", async () => {
          const sc = document.getElementById("map-scope").value;
          const manualCostC = document.getElementById("map-manual-cost")?.value || "";
          const tierColsPayload = detectedTiers.length
            ? detectedTiers
            : (manualCostC ? [{ source_column: manualCostC, tier_key: "cost_1box_cny", tier_label: "1盒拿货价" }] : []);
          try {
            const r = await api("/api/admin/skus/confirm-import", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                filename: prev.filename,
                rows: prev.all_rows,
                import_scope: sc,
                import_mode: sc === "RETAIL_ONLY" ? "INCREMENTAL" : document.getElementById("map-mode").value,
                cost_currency: document.getElementById("map-cost-curr")?.value || "CNY",
                retail_currency: document.getElementById("map-retail-curr")?.value || "USD",
                fx_rate: Number(document.getElementById("map-fx-rate").value || fxRate),
                persist_fx_rate: Boolean(document.getElementById("map-persist-fx")?.checked),
                unknown_sku_policy: document.getElementById("map-unknown-policy")?.value || "CREATE",
                mapping: {
                  sku_code: document.getElementById("map-sku").value,
                  product_full_name: document.getElementById("map-fullname").value,
                  spec_label: document.getElementById("map-spec").value,
                  retail_price: sc === "COST_ONLY" ? "" : (document.getElementById("map-retail")?.value || ""),
                },
                cost_tier_columns: sc === "RETAIL_ONLY" ? [] : tierColsPayload,
              }),
            });
            closeModal();
            await refreshWorkbenchData();
            const extraNote = r.unpriced_retail_count ? `（其中 ${r.unpriced_retail_count} 款待配前端售价）` : "";
            toast(`导入完成：共处理 ${r.imported_count} 款（新增 ${r.created_count}，更新 ${r.updated_count}）${extraNote}`);
            renderAdminConfig();
          } catch (err) { toast("导入失败：" + err.message); }
        });
      } catch (err) { toast("表格解析失败：" + err.message); }
    });

    const rbBtn = document.getElementById("btn-sku-rollback");
    if (rbBtn) {
      rbBtn.addEventListener("click", async () => {
        const r = await api("/api/admin/skus/rollback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ snapshot_index: 0 }) });
        await refreshWorkbenchData();
        toast(`已回退至 ${r.restored_from} 快照（${r.restored_sku_count} 款商品）`);
        renderAdminConfig();
      });
    }

    document.getElementById("form-add-account").addEventListener("submit", async e => {
      e.preventDefault();
      const body = Object.fromEntries(new FormData(e.target).entries());
      await api("/api/admin/accounts-ledger", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      await refreshWorkbenchData();
      toast("广告户登记已保存");
      renderAdminConfig();
    });

    document.getElementById("chk-admin-all-accts")?.addEventListener("change", e => {
      main.querySelectorAll(".chk-admin-acct").forEach(c => { c.checked = e.target.checked; });
    });

    document.getElementById("btn-admin-batch-dead")?.addEventListener("click", async () => {
      const ids = Array.from(main.querySelectorAll(".chk-admin-acct:checked")).map(c => c.value);
      if (!ids.length) { toast("请先在账本左侧勾选需要归档的历史死户"); return; }
      const markLeg = Boolean(document.getElementById("chk-admin-batch-legacy")?.checked);
      try {
        const res = await api("/api/ad-accounts/batch-status", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            ad_account_ids: ids,
            account_status: "LEGACY_READONLY",
            mark_legacy_unbound: markLeg,
            status_reason: "主管批量归档历史死户/老站基线",
          }),
        });
        await refreshWorkbenchData();
        toast(`批量归档完成：共更新 ${res.updated_count} 个账户，自动豁免 ${res.exempted_commitments_count || 0} 项待办考核`);
        renderAdminConfig();
      } catch (err) { toast(err.message); }
    });

    document.getElementById("btn-admin-reconcile-legacy")?.addEventListener("click", () => {
      openModal("🧹 一键清洗已导入老站 / 死户历史状态", `
        <form id="form-reconcile-legacy-modal" style="display:flex; flex-direction:column; gap:12px;">
          <div class="small muted">勾选当前本地库中已停用/封禁的历史广告户或老站，系统将自动执行：<strong>① 熔断死户关停与调预算指令（遗珠赢家转入翻拍建议）</strong> · <strong>② 撤销老站 0 成交高点击好图的误拉黑标记（转为待重测潜力图）</strong> · <strong>③ 仅用新站探针闭环样本重算评分权重 empirical_n</strong> · <strong>④ 自动豁免死户未完成待办承诺</strong>。</div>
          <div class="recessed-box small">
            <div style="font-weight:700; margin-bottom:6px;">1. 选择已封禁 / 历史停用的广告账户（默认同步标为老站未绑码 LEGACY_UNBOUND）：</div>
            <div class="chip-row">
              ${accounts.map(a => `
                <label class="pill-tag mono" style="cursor:pointer; display:inline-flex; align-items:center; gap:4px;">
                  <input type="checkbox" name="dead_acct" value="${esc(a.ad_account_id)}" ${a.account_is_operable === false ? "checked" : ""}>
                  ${esc(a.ad_account_id)} (${esc(a.site_id)} · ${esc(a.account_status_cn || a.account_status)})
                </label>
              `).join("") || '<span class="muted">暂无广告户记录</span>'}
            </div>
          </div>
          <div class="recessed-box small">
            <div style="font-weight:700; margin-bottom:6px;">2. 选择已彻底停用的历史老域名站点（仍在投的新站请勿勾选）：</div>
            <div class="chip-row">
              ${sites.map(s => `
                <label class="pill-tag" style="cursor:pointer; display:inline-flex; align-items:center; gap:4px;">
                  <input type="checkbox" name="retired_site" value="${esc(s.site_id)}" ${s.site_status === "RETIRED_LEGACY" ? "checked" : ""}>
                  ${esc(s.site_display_name)} (${esc(s.site_id)})
                </label>
              `).join("")}
            </div>
          </div>
          <div class="field">
            <label>归档后账户状态</label>
            <select class="input" id="sel-reconcile-acct-status">
              <option value="LEGACY_READONLY" selected>历史只读死户 (LEGACY_READONLY)</option>
              <option value="BANNED">已封禁死户 (BANNED)</option>
              <option value="RETIRED">已退租停用 (RETIRED)</option>
            </select>
          </div>
          <button type="submit" class="lumi-btn lumi-btn--accent" style="justify-content:center;">立即执行全库历史状态清洗</button>
        </form>
      `);
      document.getElementById("form-reconcile-legacy-modal")?.addEventListener("submit", async ev => {
        ev.preventDefault();
        const deadIds = Array.from(ev.target.querySelectorAll('input[name="dead_acct"]:checked')).map(c => c.value);
        const retiredSids = Array.from(ev.target.querySelectorAll('input[name="retired_site"]:checked')).map(c => c.value);
        const stVal = document.getElementById("sel-reconcile-acct-status")?.value || "LEGACY_READONLY";
        try {
          const r = await api("/api/admin/reconcile-legacy-state", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              dead_ad_account_ids: deadIds,
              retired_site_ids: retiredSids,
              legacy_unbound_account_ids: deadIds,
              legacy_unbound_site_ids: retiredSids,
              account_status: stVal,
            }),
          });
          closeModal();
          await refreshWorkbenchData();
          const cls = r.legacy_creative_reclassification || {};
          toast(`清洗完成：归档死户 ${r.updated_dead_accounts} 个 · 恢复高点击潜力图 ${cls.potential_retest || 0} 张 · 豁免待办 ${r.exempted_commitments_count || 0} 项`);
          renderAdminConfig();
        } catch (err) { toast("清洗失败：" + err.message); }
      });
    });

    bindMarkAccountDeadButtons(main);

    document.getElementById("form-add-lexicon").addEventListener("submit", async e => {
      e.preventDefault();
      const body = Object.fromEntries(new FormData(e.target).entries());
      await api("/api/admin/lexicon", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      await refreshWorkbenchData();
      toast("新合规规则已即时生效");
      renderAdminConfig();
    });

    const swhForm = document.getElementById("form-spend-webhook-cfg");
    const swhBox = document.getElementById("swh-action-preview");
    const showSwhPreview = html => {
      if (!swhBox) return;
      swhBox.classList.remove("is-hidden");
      swhBox.innerHTML = html;
    };
    if (swhForm) {
      swhForm.addEventListener("submit", async e => {
        e.preventDefault();
        const fd = new FormData(swhForm);
        const payload = {
          endpoint_url: String(fd.get("endpoint_url") || "").trim(),
          ping_url: String(fd.get("ping_url") || "").trim(),
          token: String(fd.get("token") || "").trim(),
          site_code_map: String(fd.get("site_code_map") || "").trim(),
          enabled: Boolean(swhForm.querySelector('input[name="enabled"]')?.checked),
          enforce_hmac: Boolean(swhForm.querySelector('input[name="enforce_hmac"]')?.checked),
          skip_zero_spend: Boolean(swhForm.querySelector('input[name="skip_zero_spend"]')?.checked),
        };
        try {
          await api("/api/admin/spend-webhook/config", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
          await refreshWorkbenchData();
          toast("✅ 总后台消耗 Webhook 配置已保存");
          renderAdminConfig();
        } catch (err) { toast("保存失败：" + err.message); }
      });

      document.getElementById("btn-swh-ping")?.addEventListener("click", async () => {
        const fd = new FormData(swhForm);
        try {
          const r = await api("/api/admin/spend-webhook/ping", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ping_url: String(fd.get("ping_url") || "").trim(), token: String(fd.get("token") || "").trim() }),
          });
          showSwhPreview(
            r.ok
              ? `<strong>✅ Ping 连通正常</strong>（HTTP ${r.http_status} · ${r.latency_ms}ms）<div class="mono muted" style="margin-top:4px;">${esc(JSON.stringify(r.response || {}))}</div>`
              : `<strong>❌ Ping 失败</strong>：${esc(r.error || "连接异常")}`
          );
          toast(r.ok ? `Ping 成功 (${r.latency_ms}ms)` : "Ping 失败：" + (r.error || ""));
        } catch (err) { toast("Ping 异常：" + err.message); }
      });

      const runSwhPush = async (dryRun) => {
        if (!dryRun && !confirm("确认将站内当前所有已聚合的历史消耗记录推送至总后台？（服务端会自动按 户+日期 去重覆盖）")) return;
        try {
          const r = await api("/api/admin/spend-webhook/push", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ dry_run: dryRun }),
          });
          const warns = (r.warnings || []).map(w => `<li>${esc(w)}</li>`).join("");
          const pv = (r.resolved_preview || []).slice(0, 12).map(x => `<li><span class="mono">${esc(x.day_pst || "")}</span> · ${esc(x.input_buyer || x.resolved_buyer || "")} · <span class="mono">${esc(x.input_account || "")}</span> → <span class="mono">${esc(x.resolved_code || "")}</span> (${esc(x.match_type || "")}) · <strong>$${Number(x.spend_usd || 0).toFixed(2)}</strong></li>`).join("");
          showSwhPreview(`
            <div><strong>${r.ok ? "✅" : "❌"} ${dryRun ? "Dry-Run 预演结果（未写入总后台）" : "历史消耗回灌结果"}</strong> · 状态 <span class="mono">${esc(r.remote_status || "")}</span> · 共 ${r.records_count || 0} 条 · 总消耗 <strong>$${Number(r.total_spend_usd || 0).toFixed(2)}</strong>${r.latency_ms ? ` (${r.latency_ms}ms)` : ""}</div>
            ${r.error ? `<div style="color:var(--error); margin-top:4px;">${esc(r.error)}</div>` : ""}
            ${r.message_cn ? `<div class="muted" style="margin-top:4px;">${esc(r.message_cn)}</div>` : ""}
            ${warns ? `<ul style="margin:6px 0 0 18px; color:var(--warn);">${warns}</ul>` : ""}
            ${pv ? `<ul style="margin:6px 0 0 18px;">${pv}</ul>` : ""}
          `);
          await refreshWorkbenchData();
          toast(r.ok ? `${dryRun ? "预演" : "推送"}完成：${r.records_count || 0} 条 ($${Number(r.total_spend_usd || 0).toFixed(2)})` : "推送失败：" + (r.error || ""));
        } catch (err) { toast("执行失败：" + err.message); }
      };

      document.getElementById("btn-swh-dryrun")?.addEventListener("click", () => runSwhPush(true));
      document.getElementById("btn-swh-backfill")?.addEventListener("click", () => runSwhPush(false));
    }

    main.querySelectorAll("[data-swh-retry]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const lid = btn.getAttribute("data-swh-retry");
        try {
          const r = await api(`/api/admin/spend-webhook/retry/${encodeURIComponent(lid)}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dry_run: false }) });
          await refreshWorkbenchData();
          toast(r.ok ? `重推成功 (${r.remote_status})` : `重推失败：${r.error || ""}`);
          renderAdminConfig();
        } catch (err) { toast("重推失败：" + err.message); }
      });
    });
  }

  // =========================================================================
  // Phase 5 UI: 80/20 跨站防撞素材处方单 + WhatsApp 客户原声金矿 + 四层混合知识库中心
  // =========================================================================
  function renderPrescriptionCardsHtml(siteId, opts = {}) {
    const compact = Boolean(opts && opts.compact);
    const bundle = STATE.rxBundle || {};
    const list = (bundle.site_id === siteId ? bundle.prescriptions : null) || bundle.prescriptions || [];
    const countries = STATE.wb?.countries || [{ country_code: "US", country_name_cn: "美国" }, { country_code: "PR", country_name_cn: "波多黎各" }];
    const curCountry = STATE.rxCountry || "US";
    const avoidedCnt = Number(bundle.occupied_pairs_avoided_count || 0);

    // Compact 1-row quick-mount strip for the `生成投放链接` page so the upload form stays immediately above the fold!
    if (compact) {
      if (!list.length) return "";
      const pendingList = list.filter(x => x.status !== "ADOPTED");
      const showList = pendingList.length ? pendingList : list;
      return `
        <div class="recessed-box" style="padding:10px 12px; gap:8px;">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div class="small">
              <strong>🎯 快捷采用今日处方 (${showList.length})</strong>
              <span class="muted"> · 点选即自动带入机位与文案</span>
            </div>
            <div class="chip-row">
              <button type="button" id="btn-generate-rx-batch" class="lumi-btn lumi-btn--small" data-site-id="${esc(siteId)}">🔄 刷新处方</button>
            </div>
          </div>
          <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
            ${showList.map(rx => {
              const sk = rx.locked_skin_labels_cn || {};
              const codes = (rx.recommended_skus || []).slice(0, 3).map(s => typeof s === "object" ? s.sku_code : s).join("/");
              const tagPrefix = rx.allocation_bucket === "WINNER_GENE_CLONE" ? "🏆 " : (rx.allocation_bucket === "EXPLORE_20" ? "✨ " : "");
              return `
                <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-adopt-rx="${esc(rx.prescription_id)}" title="${esc(_shortSkin(sk.camera_angle_cn))} · ${esc(_shortSkin(sk.scene_carrier_cn))}">
                  ${tagPrefix}${esc(rx.recommended_hook_tag)}×${esc(rx.recommended_selling_tag)} (${esc(codes)}) →
                </button>
              `;
            }).join("")}
          </div>
        </div>
      `;
    }

    const isExpanded = Boolean(STATE.rxPanelExpanded);
    return `
      <div class="stage-box" style="gap:10px;${!isExpanded ? " padding:12px 16px;" : ""}">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <h2 class="section-title" style="margin:0;">🎯 今日素材灵感推荐（按需手动生成）</h2>
            ${isExpanded && list.length
              ? `<span class="pill-ok">${bundle.exploit_count ?? 0} 张稳妥主推 · ${bundle.explore_count ?? 0} 张新方向试水${Number(bundle.clone_count || 0) > 0 ? ` · 🏆 翻拍 ${bundle.clone_count} 张` : ""}</span>`
              : `<span class="pill-muted">${list.length ? `已收起 · 上次共 ${list.length} 张` : "默认不自动生成 · 按需点击触发"}</span>`}
          </div>
          <div class="chip-row">
            <select id="sel-rx-country" class="input" style="width:auto; padding:5px 10px;">
              ${countries.map(c => `<option value="${esc(c.country_code)}" ${curCountry === c.country_code ? "selected" : ""}>${esc(c.country_name_cn || c.country_code)}</option>`).join("")}
            </select>
            ${list.length ? `<button type="button" id="btn-toggle-rx-panel" class="lumi-btn lumi-btn--small">${isExpanded ? "收起" : `展开上次生成 (${list.length})`}</button>` : ""}
            <button type="button" id="btn-generate-rx-batch" class="lumi-btn lumi-btn--accent lumi-btn--small" data-site-id="${esc(siteId)}">${isExpanded && list.length ? "✨ 重新手动生成素材灵感" : "✨ 手动生成素材灵感"}</button>
          </div>
        </div>

        ${isExpanded ? (list.length ? `
          <div class="rx-cards-grid">
            ${list.map(rx => {
              const sk = rx.locked_skin_labels_cn || {};
              const cp = rx.ad_copy_pack || {};
              const ev = rx.evidence_trace || {};
              const skuCodes = (rx.recommended_skus || []).map(s => typeof s === "object" ? s.sku_code : s).filter(Boolean);
              const isExplore = rx.allocation_bucket === "EXPLORE_20";
              const isGeneClone = rx.allocation_bucket === "WINNER_GENE_CLONE";
              const isDeriv = rx.allocation_bucket === "WINNER_DERIVATIVE";
              const borderCol = isGeneClone ? "#d97706" : (isDeriv ? "#0d9488" : (isExplore ? "#6366f1" : "#16a34a"));
              const pillCls = isGeneClone ? "pill-warn" : (isExplore ? "pill-tag" : "pill-ok");
              const shortBadge = isGeneClone ? "🏆 爆款翻拍" : (isDeriv ? "♻️ 老图换新" : (isExplore ? "✨ 新方向试水" : "🔥 稳妥好出单"));
              const rawTier = String(cp.chosen_target_tier_cn || ev.chosen_target_tier_cn || "")
                .replace(/批发二道经销商/g, "适合整盒批发")
                .replace(/诊所\/实验室 B2B/g, "适合诊所实验室采购");
              const rawLayout = String(cp.chosen_layout_type_cn || ev.chosen_layout_type_cn || "")
                .replace(/中心主视觉10支盒装矩阵/g, "10支装主图")
                .replace(/上下背书条商业海报/g, "上下背书条海报")
                .replace(/阶梯批发实力信息卡/g, "阶梯价目卡");

              let plainWhy = "";
              if (isGeneClone) {
                plainWhy = "团队实测好出单的套路，换新画面再跑";
              } else if (isDeriv) {
                plainWhy = "老爆款防审美疲劳，换风格接着投";
              } else if (isExplore) {
                plainWhy = "参考同行热投的新卖点，小预算试水";
              } else if (ev.realized_cps_usd != null) {
                plainWhy = `老客户验证过，容易出单（约 $${fmtUsd(ev.realized_cps_usd)}/单）`;
              } else {
                plainWhy = "历史好出单方向，优先安排测试";
              }

              const rawBullets = (ev.bullets_cn || []).filter(b => !String(b).includes("跨站防撞排他锁已避开") && !String(b).includes("(+0.00)") && !String(b).includes("+0.00）"));
              const fullCopyTxt = `Primary:\n${cp.primary_text || ""}\n\nHeadline: ${cp.headline || ""}\nDescription: ${cp.description || ""}`;
              const cleanTip = String(rx.buyer_guardrail_note_cn || "").split(" | 个人防呆提醒")[0].replace(/^个人防呆提醒[：:]?/, "").trim();

              return `
                <div class="recessed-box" style="gap:8px; padding:12px; border-left:4px solid ${borderCol}; justify-content:space-between;">
                  <div style="display:flex; flex-direction:column; gap:7px;">
                    <div class="row-between" style="gap:6px;">
                      <span class="${pillCls}">${shortBadge}</span>
                      <span class="small muted">${rx.status === "ADOPTED" ? "✅ 已领链接" : "待使用"} · ${rx.country_code === "PR" ? "波多黎各" : "美国"}</span>
                    </div>

                    <div style="display:flex; align-items:baseline; justify-content:space-between; gap:6px; flex-wrap:wrap;">
                      <strong style="font-size:15px;">${esc(rx.recommended_hook_tag)} × ${esc(rx.recommended_selling_tag)}</strong>
                      <span class="mono small" style="color:var(--primary); font-weight:600;">${esc(skuCodes.slice(0, 4).join(" / "))}</span>
                    </div>

                    ${(rawTier || rawLayout) ? `<div class="small muted">${esc([rawTier, rawLayout].filter(Boolean).join(" · "))}</div>` : ""}

                    <div class="chip-row" style="gap:5px; flex-wrap:wrap;">
                      <span class="pill-muted">📷 ${esc(_shortSkin(sk.camera_angle_cn || rx.locked_camera_angle))}</span>
                      <span class="pill-muted">🧪 ${esc(_shortSkin(sk.scene_carrier_cn || rx.locked_scene_carrier))}</span>
                      <span class="pill-muted">📦 ${esc(_shortSkin(sk.vial_arrangement_cn || rx.locked_vial_arrangement))}</span>
                      <span class="pill-muted">🎨 ${esc(_shortSkin(sk.cap_palette_cn || rx.locked_cap_palette))}</span>
                    </div>

                    <div class="small" style="color:var(--on-surface-variant);">${esc(plainWhy)}</div>
                  </div>

                  <div style="display:flex; flex-direction:column; gap:6px;">
                    <div class="chip-row" style="flex-wrap:wrap; gap:6px;">
                      <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-copy-rx-txt="${esc(rx.image_gen_prompt_en || "")}">📋 复制画图指令</button>
                      <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-copy-rx-txt="${esc(fullCopyTxt)}">📋 复制广告词</button>
                      <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-adopt-rx="${esc(rx.prescription_id)}">用这张领链接 →</button>
                      <button type="button" class="lumi-btn lumi-btn--small" data-dismiss-rx="${esc(rx.prescription_id)}" title="暂不使用" style="margin-left:auto; padding:4px 8px;">✕</button>
                    </div>

                    <details class="small">
                      <summary style="cursor:pointer; color:var(--on-surface-variant);">查看广告词原文与拍照注意</summary>
                      <div style="display:flex; flex-direction:column; gap:5px; margin-top:6px; padding-top:6px; border-top:1px dashed var(--stroke-default);">
                        <div><strong>标题：</strong>${esc(cp.headline || "")}</div>
                        <div style="white-space:pre-wrap;" class="muted">${esc(cp.primary_text || "")}</div>
                        <div class="muted"><strong>副标题：</strong>${esc(cp.description || "")}</div>
                        ${cleanTip ? `<div style="color:var(--warn);">⚠️ ${esc(cleanTip)}</div>` : `<div style="color:var(--warn);">⚠️ 图上别出现针头、注射器或真人皮肤</div>`}
                      </div>
                    </details>
                  </div>
                </div>
              `;
            }).join("")}
          </div>
        ` : `
          <div class="recessed-box small muted" style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px;">
            <span>当前尚无该国家已生成的素材灵感，点击右侧 <strong>【✨ 手动生成素材灵感】</strong> 按需生成。</span>
          </div>
        `) : ""}
      </div>
    `;
  }

  function renderVocGoldmineHtml(siteId) {
    const vd = STATE.vocData || {};
    const scrm = STATE.scrmStatus || {};
    const cats = vd.categories || [
      { code: "SHIPPING_CUSTOMS", label_cn: "清关与时效" },
      { code: "SHIPPING_FEE", label_cn: "运费与物流" },
      { code: "PURITY_COA", label_cn: "纯度与 COA" },
      { code: "PAYMENT_DECLINE_TRUST", label_cn: "支付与信任" },
      { code: "PRICE_BUNDLE", label_cn: "批发阶梯价" },
      { code: "SPEC_PACKAGING", label_cn: "规格与包装" },
    ];
    const items = vd.items || [];
    const curTab = STATE.vocTab || "quick";
    const scrmConfigured = Boolean(scrm.configured);
    const scrmLastSync = scrm.last_sync_at ? String(scrm.last_sync_at).slice(0, 16).replace("T", " ") : "尚未同步";
    const scrmInterval = scrm.auto_pull_minutes || 30;
    const scrmStatusText = scrm.status_cn || (scrmConfigured ? `已连接 SCRM 缓冲区（每 ${scrmInterval} 分钟自动增量拉取）` : "待配置 SCRM 接口地址（可在 TECH 运维端配置 SCRM_BASE_URL）");

    return `
      <div class="stage-box" style="gap:10px;">
        <div class="row-between" style="flex-wrap:wrap; gap:6px;">
          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
            <h2 class="section-title" style="margin:0;">🔄 SCRM 平台客户对话同步与 AI 分析</h2>
            <span class="${scrmConfigured ? "pill-ok" : "pill-warn"}">${scrmConfigured ? "定时自动拉取中" : "待配置 SCRM"}</span>
            <span class="pill-muted">${items.length} 条原声</span>
          </div>
          <button type="button" id="btn-scrm-pull-now" class="lumi-btn lumi-btn--accent lumi-btn--small" data-site-id="${esc(siteId || "")}">🔄 立即拉取 SCRM 缓冲区</button>
        </div>

        <div class="${scrmConfigured ? "recessed-box" : "banner-info"} small" style="display:flex; flex-direction:column; gap:4px;">
          <div><strong>同步状态：</strong>${esc(scrmStatusText)}</div>
          <div class="muted">
            最近拉取：<span class="mono">${esc(scrmLastSync)}</span>
            · 累计缓冲区入库：<span class="mono">${scrm.ingested_total_count ?? 0}</span> 条
            · 拉取后自动脱敏（剥离电话/邮箱/地址）并触发 AI 提炼高频客户顾虑与高转化话术
          </div>
        </div>

        ${items.length ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>市场</th><th>分类</th><th>客户原话</th><th>提炼钩子</th><th>频次</th><th>操作</th></tr></thead>
              <tbody>
                ${items.slice(0, 8).map(v => `
                  <tr>
                    <td><span class="pill-tag">${esc(v.country_code)}</span></td>
                    <td class="small"><strong>${esc(v.category_label_cn || v.objection_category)}</strong></td>
                    <td class="small">
                      <div>「${esc(v.customer_raw_quote)}」</div>
                      ${v.winning_rebuttal_text ? `<div class="muted">回复：${esc(v.winning_rebuttal_text)}</div>` : ""}
                    </td>
                    <td class="small">${esc(v.distilled_ad_hook_cn || "")}</td>
                    <td class="mono"><strong>×${v.hit_count}</strong></td>
                    <td><button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-voc-hit="${v.voc_id}">+1 频次</button></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        ` : `<div class="recessed-box small muted">暂无已提炼的客户原声记录，点击上方【立即拉取 SCRM 缓冲区】或等待定时任务自动导入。</div>`}

        <details class="small">
          <summary style="cursor:pointer; color:var(--on-surface-variant); font-weight:500;">补充工具：手工录入单条原声 / 手动粘贴对话脱敏提炼 ▾</summary>
          <div style="margin-top:8px; display:flex; flex-direction:column; gap:8px;">
            <div class="lumi-segmented-group" style="margin:0; align-self:flex-start;">
              <button type="button" class="lumi-segmented-btn ${curTab === "quick" ? "is-active" : ""}" data-voc-tab="quick" style="padding:4px 10px; font-size:12px;">随手记</button>
              <button type="button" class="lumi-segmented-btn ${curTab === "batch" ? "is-active" : ""}" data-voc-tab="batch" style="padding:4px 10px; font-size:12px;">批量提炼</button>
            </div>
            ${curTab === "quick" ? `
              <form id="form-voc-quick" class="recessed-box" style="gap:8px;">
                <input type="hidden" name="site_id" value="${esc(siteId || "")}">
                <div style="display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.35fr) minmax(72px,0.65fr); gap:8px;">
                  <div class="field">
                    <label>市场</label>
                    <select class="input" name="country_code">
                      <option value="US">美国 (US)</option>
                      <option value="PR">波多黎各 (PR)</option>
                    </select>
                  </div>
                  <div class="field">
                    <label>顾虑分类</label>
                    <select class="input" name="objection_category">
                      ${cats.map(c => `<option value="${esc(c.code)}">${esc(c.label_cn)}</option>`).join("")}
                    </select>
                  </div>
                  <div class="field">
                    <label>挽回单数</label>
                    <input class="input" type="number" min="0" name="rescued_paid_orders_cnt" value="0">
                  </div>
                </div>
                <div style="display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:8px;">
                  <div class="field">
                    <label>客户原话 *</label>
                    <input class="input" name="customer_raw_quote" placeholder="例：Do you charge extra shipping to Puerto Rico?" required>
                  </div>
                  <div class="field">
                    <label>有效回复</label>
                    <input class="input" name="winning_rebuttal_text" placeholder="例：Flat-rate 5-8 day shipping, zero island surcharges.">
                  </div>
                </div>
                <button type="submit" class="lumi-btn lumi-btn--accent" style="justify-content:center; height:34px;">+ 录入原声</button>
              </form>
            ` : `
              <form id="form-voc-batch" class="recessed-box" style="gap:8px;">
                <input type="hidden" name="site_id" value="${esc(siteId || "")}">
                <div class="row-between" style="flex-wrap:wrap; gap:8px;">
                  <span class="small muted">粘贴对话，入库前自动剥离电话/邮箱/地址</span>
                  <select class="input" name="country_code" style="width:auto; padding:4px 10px;">
                    <option value="US">美国 (US)</option>
                    <option value="PR">波多黎各 (PR)</option>
                  </select>
                </div>
                <textarea class="input" name="raw_transcript" rows="3" placeholder="粘贴客户与客服对话片段…" required></textarea>
                <button type="submit" class="lumi-btn lumi-btn--accent" style="justify-content:center; height:34px;">自动脱敏并提炼</button>
              </form>
            `}
          </div>
        </details>
      </div>
    `;
  }

  function bindPrescriptionAndVocEvents(root, siteId, rerenderFn) {
    root.querySelectorAll("[data-copy-rx-txt]").forEach(btn => {
      btn.addEventListener("click", () => copyText(btn.dataset.copyRxTxt, btn));
    });

    root.querySelector("#btn-toggle-rx-panel")?.addEventListener("click", () => {
      STATE.rxPanelExpanded = !STATE.rxPanelExpanded;
      rerenderFn();
    });

    root.querySelector("#sel-rx-country")?.addEventListener("change", async e => {
      STATE.rxCountry = e.target.value;
      if (siteId) {
        try {
          STATE.rxBundle = await api(`/api/me/recommendations?site_id=${encodeURIComponent(siteId)}&country_code=${encodeURIComponent(STATE.rxCountry)}&auto_init=false`);
          rerenderFn();
        } catch (err) { toast(err.message); }
      }
    });

    root.querySelector("#btn-scrm-pull-now")?.addEventListener("click", async e => {
      const btn = e.currentTarget;
      const sid = btn.dataset.siteId || siteId || "";
      try {
        await withAiLoading(btn, {
          label: "拉取 SCRM 缓冲区中",
          stages: [
            "正在连接 SCRM 平台增量缓冲区并校验游标…",
            "正在对拉取到的客户对话执行本地隐私脱敏并写入原声账本…",
            "正在触发 AI 提炼客户痛点与高转化回复话术…",
          ],
        }, async () => {
          const res = await api("/api/voc/scrm-pull", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ site_id: sid || null }),
          });
          const [scrmSt, vocRes] = await Promise.all([
            api(`/api/voc/scrm-status${sid ? `?site_id=${encodeURIComponent(sid)}` : ""}`).catch(() => null),
            api(`/api/voc/insights?country_code=${encodeURIComponent(STATE.vocCountry || "")}`).catch(() => null),
          ]);
          if (scrmSt) STATE.scrmStatus = scrmSt;
          if (vocRes) STATE.vocData = vocRes;
          toast(res.note_cn || `SCRM 拉取完成：新增 ${res.inserted_messages || 0} 条对话，提炼 ${res.voc_extracted_count || 0} 条原声`);
          rerenderFn();
        });
      } catch (err) { toast("SCRM 拉取失败：" + err.message); }
    });

    root.querySelector("#btn-generate-rx-batch")?.addEventListener("click", async e => {
      const btn = e.currentTarget;
      const sid = btn.dataset.siteId || siteId;
      if (!sid) return;
      try {
        await withAiLoading(btn, {
          label: "AI 生成 80/20 处方中",
          stages: [
            "正在扫描全队在投机位排他锁与封禁死户高危皮相…",
            "正在结合本站实盘记录挑选今日主推与试水方向…",
            "正在后台生成不撞车生图指令与本地化三槽位合规文案…",
          ],
        }, async () => {
          const tabAtStart = STATE.activeTab;
          STATE.rxBundle = await callAiAsync("/api/recommendations/generate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ site_id: sid, country_code: STATE.rxCountry || "US", batch_size: 4 }),
          }, `${sid} 生成 80/20 处方单`);
          STATE.rxPanelExpanded = true;
          toast(`✅ 已生成 ${STATE.rxBundle.batch_size} 张跨站防撞处方单（避让占用皮相 ${STATE.rxBundle.occupied_pairs_avoided_count} 组）`);
          if (STATE.activeTab === tabAtStart) rerenderFn();
        });
      } catch (err) {
        toast("生成处方失败：" + err.message);
      }
    });

    root.querySelectorAll("[data-adopt-rx]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const rxId = btn.dataset.adoptRx;
        try {
          const res = await api(`/api/recommendations/${encodeURIComponent(rxId)}/adopt`, { method: "POST" });
          STATE.linkPrefill = {
            ...(STATE.linkPrefill || {}),
            ...(res.prefill || {}),
          };
          toast(`已带入处方 ${rxId}（含三必改锁定与本地化文案）→ 请上传定稿图领 Cxxxx 链接`);
          await switchTab("issue_link");
        } catch (err) { toast("采用处方失败：" + err.message); }
      });
    });

    root.querySelectorAll("[data-dismiss-rx]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const rxId = btn.dataset.dismissRx;
        try {
          await api(`/api/recommendations/${encodeURIComponent(rxId)}/dismiss`, { method: "POST" });
          if (siteId) {
            STATE.rxBundle = await api(`/api/me/recommendations?site_id=${encodeURIComponent(siteId)}&country_code=${encodeURIComponent(STATE.rxCountry || "US")}`);
          }
          toast("已归档该条处方单");
          rerenderFn();
        } catch (err) { toast(err.message); }
      });
    });

    root.querySelectorAll("[data-voc-tab]").forEach(btn => {
      btn.addEventListener("click", () => {
        STATE.vocTab = btn.dataset.vocTab;
        rerenderFn();
      });
    });

    root.querySelector("#form-voc-quick")?.addEventListener("submit", async e => {
      e.preventDefault();
      const qForm = e.target;
      const qBtn = qForm.querySelector('button[type="submit"]');
      const body = Object.fromEntries(new FormData(qForm).entries());
      try {
        await withAiLoading(qBtn, {
          label: "脱敏入库并刷新权重中",
          bannerHost: qForm,
          stages: ["正在执行正则隐私脱敏并刷新对应国家探索槽位加成…"],
        }, async () => {
          await api("/api/voc/quick-tag", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
          STATE.vocData = await api("/api/voc/insights");
          toast("客户原声已脱敏入库，对应国家探索槽位权重已同步刷新");
          rerenderFn();
        });
      } catch (err) { toast("录入失败：" + err.message); }
    });

    root.querySelector("#form-voc-batch")?.addEventListener("submit", async e => {
      e.preventDefault();
      const bForm = e.target;
      const bBtn = bForm.querySelector('button[type="submit"]');
      const body = Object.fromEntries(new FormData(bForm).entries());
      try {
        await withAiLoading(bBtn, {
          label: "AI 脱敏提炼中",
          bannerHost: bForm,
          stages: [
            "正在本地抹除客户邮箱、电话与西语/英语街道地址…",
            "Gemini 正在后台提炼高频成交抗拒点与本地化转化钩子…",
            "正在更新 L2 探索加成并刷新原声金矿…",
          ],
        }, async () => {
          const tabAtStart = STATE.activeTab;
          const res = await callAiAsync("/api/voc/batch-extract", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }, "WhatsApp 原声脱敏提炼");
          STATE.vocData = await api("/api/voc/insights");
          toast(`✅ 批量脱敏提炼完成：新增 ${res.inserted_count} 条客户异议金矿`);
          if (STATE.activeTab === tabAtStart) rerenderFn();
        });
      } catch (err) { toast("提炼失败：" + err.message); }
    });

    root.querySelectorAll("[data-voc-hit]").forEach(btn => {
      btn.addEventListener("click", async () => {
        try {
          await api(`/api/voc/${encodeURIComponent(btn.dataset.vocHit)}/hit`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
          STATE.vocData = await api("/api/voc/insights");
          toast("已 +1 同类高频顾虑热度");
          rerenderFn();
        } catch (err) { toast(err.message); }
      });
    });
  }

  function renderAdminKnowledgeVault() {
    const main = document.getElementById("app-main");
    const ov = STATE.kvOverview || {};
    const hm = ov.l1_skin_heatmap || { carriers: [], grid: [], total_cells: 36, occupied_cells_count: 0, banned_cells_count: 0 };
    const posteriors = ov.l2_slot_posteriors || [];
    const cases = ov.l3_contrastive_cases || [];
    const vocs = ov.l3_voc_insights || [];
    const batches = ov.l4_sync_batches || [];
    const censored = ov.l4_censored_early_ban_creatives || [];
    const sub = STATE.kvSubtab || "l1_heatmap";
    const cc = STATE.kvCountry || "US";

    let subBodyHtml = "";
    if (sub === "l1_heatmap") {
      subBodyHtml = `
        <div class="stage-box">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div>
              <h3 class="sub-title">L1 跨站机位 × 前景载体排他占用热力表（${esc(cc)} 市场）</h3>
              <div class="small muted">共 ${hm.total_cells} 个构图格：已占用/锁定 <strong>${hm.occupied_cells_count}</strong> 格 · 封禁户毒刺封锁 <strong style="color:var(--error);">${hm.banned_cells_count}</strong> 格</div>
            </div>
            <div class="chip-row small">
              <span class="pill-ok">空闲可派发</span>
              <span class="pill-tag">友站在投/处方锁定</span>
              <span class="pill-err">封禁死户60天禁入</span>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>机位透视 \\ 前景载体</th>
                  ${(hm.carriers || []).map(c => `<th>${esc(c.label_cn.split(" (")[0])}</th>`).join("")}
                </tr>
              </thead>
              <tbody>
                ${(hm.grid || []).map(row => `
                  <tr>
                    <td><strong>${esc(row.camera_angle_cn.split(" (")[0])}</strong></td>
                    ${(row.cells || []).map(cell => {
                      if (cell.state === "FREE") return `<td><span class="pill-ok">空闲</span></td>`;
                      const cls = cell.state === "BANNED_POISONED" ? "pill-err" : "pill-tag";
                      const lbl = cell.state === "BANNED_POISONED" ? "🚫死户封锁" : (cell.state === "ACTIVE_OCCUPIED" ? "🔒在投占用" : "📌处方预占");
                      const det = (cell.occupants || []).map(o => `${o.site_name}(${o.global_cr_id})`).join(", ");
                      return `<td><span class="${cls}">${lbl}</span><div class="small muted mono" style="margin-top:2px;">${esc(det)}</div></td>`;
                    }).join("")}
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (sub === "l2_posteriors") {
      subBodyHtml = `
        <div class="stage-box">
          <div>
            <h3 class="sub-title">L2 分国家槽位胜率与实收单均 CPS / 现金毛利回报比 (POAS) 榜（${esc(cc)}）</h3>
            <div class="small muted">分层经验贝叶斯收缩（L1 钩子 → L2 钩子+卖点 → L3 完整槽位）；大单只要现金毛利回报比 POAS &gt;= 1.0x 即判盈利胜出，绝不被平均单均成本误杀。</div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>层级</th><th>钩子 × 卖点 × 落地页 × 货盘档</th><th>结案组数</th>
                  <th>填卡提交 CPA (VSO)</th><th>实收单均 CPS</th><th>现金毛利回报比 (POAS)</th>
                  <th>后验胜率均值</th><th>同行长寿加成</th><th>客服原声加成</th>
                </tr>
              </thead>
              <tbody>
                ${posteriors.map(p => `
                  <tr>
                    <td><span class="pill-muted">L${p.hierarchy_level}</span></td>
                    <td class="mono small"><strong>${esc(p.hook_tag)}</strong> · ${esc(p.selling_point_tag)} · ${esc(p.landing_type)} · ${esc(p.sku_bundle_tier)}</td>
                    <td class="mono">${p.settled_runs_n}</td>
                    <td class="mono">${p.vso_cpa_usd != null ? "$" + Number(p.vso_cpa_usd).toFixed(2) : "-"}</td>
                    <td class="mono">${p.realized_cps_usd != null ? "$" + Number(p.realized_cps_usd).toFixed(2) : "-"}</td>
                    <td class="mono"><strong>${p.cash_poas_ratio != null ? Number(p.cash_poas_ratio).toFixed(2) + "x" : "-"}</strong></td>
                    <td class="mono"><span class="pill-ok">${p.posterior_win_rate_pct}%</span></td>
                    <td class="mono">+${Number(p.adlib_longevity_boost || 0).toFixed(2)}</td>
                    <td class="mono">+${Number(p.voc_demand_boost || 0).toFixed(2)}</td>
                  </tr>
                `).join("") || '<tr><td colspan="9" class="muted">暂无后验记录</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (sub === "l3_cases_voc") {
      subBodyHtml = `
        <div class="split-grid">
          <div class="stage-box">
            <h3 class="sub-title">L3 正负反差案例与封禁户遗珠库 (${cases.length})</h3>
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>市场/极性</th><th>标题与实盘教训</th><th>实收 CPS / POAS</th></tr></thead>
                <tbody>
                  ${cases.map(c => `
                    <tr>
                      <td><span class="${c.polarity === "NEGATIVE_PITFALL" ? "pill-err" : "pill-ok"}">${esc(c.country_code)} · ${esc(c.polarity)}</span></td>
                      <td class="small"><strong>${esc(c.title_cn)}</strong><div class="muted">${esc(c.lesson_summary_cn)}</div></td>
                      <td class="mono small">${c.realized_cps_usd != null ? "$" + c.realized_cps_usd : "-"} / ${c.cash_poas_ratio != null ? c.cash_poas_ratio + "x" : "-"}</td>
                    </tr>
                  `).join("") || '<tr><td colspan="3" class="muted">等待满 72h 结案案例沉淀</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
          <div class="stage-box">
            <h3 class="sub-title">L3 WhatsApp 客户原声与异议金矿 (${vocs.length})</h3>
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>市场</th><th>客户原话（已脱敏）</th><th>转化钩子</th><th>频次</th></tr></thead>
                <tbody>
                  ${vocs.map(v => `
                    <tr>
                      <td><span class="pill-tag">${esc(v.country_code)}</span></td>
                      <td class="small">「${esc(v.customer_raw_quote)}」</td>
                      <td class="small muted">${esc(v.distilled_ad_hook_cn || "")}</td>
                      <td class="mono"><strong>×${v.hit_count}</strong></td>
                    </tr>
                  `).join("") || '<tr><td colspan="4" class="muted">暂无客服原声记录</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
    } else {
      subBodyHtml = `
        <div class="stage-box">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div>
              <h3 class="sub-title">L4 四道防污染门控 · 周度知识入库预览与一键回滚</h3>
              <div class="small muted">严格执行：① T+72h 归因锁；② LEGACY_UNBOUND 零单 100% 物理剔除；③ 非正常封户未满初筛花费免责剔除（当前已免责保护 ${censored.length} 套素材）；④ 人工审批生效与一键无损回滚。</div>
            </div>
            <button type="button" id="btn-kv-stage-sync" class="lumi-btn lumi-btn--accent lumi-btn--small">🔍 生成本周知识入库预览</button>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>批次编号</th><th>生成时间</th><th>状态</th><th>结案入库数 / 死户免责数</th><th>槽位后验变动摘要</th><th>操作</th></tr></thead>
              <tbody>
                ${batches.map(b => `
                  <tr>
                    <td class="mono small"><strong>${esc(b.batch_id)}</strong></td>
                    <td class="mono small">${esc((b.created_at || "").slice(0, 19).replace("T", " "))}</td>
                    <td><span class="${b.status === "APPLIED" ? "pill-ok" : (b.status === "ROLLED_BACK" ? "pill-warn" : "pill-tag")}">${esc(b.status)}</span></td>
                    <td class="mono small">结案 ${b.settled_creatives_cnt} · 免责剔除 ${b.censored_early_ban_cnt}</td>
                    <td class="small">
                      ${(b.slot_diffs_cn || []).slice(0, 3).map(d => `<div>[${esc(d.country_code)}] ${esc(d.hook_tag)}+${esc(d.selling_point_tag)}：${d.old_win_rate_pct}% → <strong>${d.new_win_rate_pct}%</strong></div>`).join("") || '<span class="muted">无显著后验偏移（噪音已拦截）</span>'}
                    </td>
                    <td>
                      <div class="chip-row">
                        ${b.status === "PENDING_APPROVAL" ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-kv-apply="${esc(b.batch_id)}">确认生效写入知识库</button>` : ""}
                        ${b.status === "APPLIED" ? `<button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" data-kv-rollback="${esc(b.batch_id)}">一键回滚至上一版本</button>` : ""}
                      </div>
                    </td>
                  </tr>
                `).join("") || '<tr><td colspan="6" class="muted">点击右上角【生成本周知识入库预览】检查待结案样本</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    main.innerHTML = `
      <div class="row-between" style="flex-wrap:wrap; gap:8px;">
        <div>
          <h2 class="section-title">🧠 四层 AI 知识库与周度自进化中心</h2>
          <div class="small muted">时间累加学习只沉淀于此知识库；每日作战表与 80/20 处方单纯由当前知识库结晶驱动生成</div>
        </div>
        <div class="chip-row">
          <select id="sel-kv-country" class="input" style="width:auto; padding:5px 10px;">
            <option value="US" ${cc === "US" ? "selected" : ""}>美国市场 (US)</option>
            <option value="PR" ${cc === "PR" ? "selected" : ""}>波多黎各 (PR)</option>
          </select>
        </div>
      </div>

      <div class="lumi-segmented-group">
        ${[
          ["l1_heatmap", "L1 跨站机位占用热力表"],
          ["l2_posteriors", "L2 分国家槽位胜率与实收 CPS / POAS 榜"],
          ["l3_cases_voc", "L3 正负案例与客服原声库"],
          ["l4_sync", "L4 防污染周度同步与一键回滚"],
        ].map(([k, lbl]) => `<button type="button" class="lumi-segmented-btn ${sub === k ? "is-active" : ""}" data-kv-sub="${k}">${lbl}</button>`).join("")}
      </div>

      ${subBodyHtml}
    `;

    main.querySelectorAll("[data-kv-sub]").forEach(btn => {
      btn.addEventListener("click", () => {
        STATE.kvSubtab = btn.dataset.kvSub;
        renderAdminKnowledgeVault();
      });
    });

    document.getElementById("sel-kv-country")?.addEventListener("change", async e => {
      STATE.kvCountry = e.target.value;
      STATE.kvOverview = await api(`/api/knowledge/vault-overview?country_code=${encodeURIComponent(STATE.kvCountry)}`);
      renderAdminKnowledgeVault();
    });

    document.getElementById("btn-kv-stage-sync")?.addEventListener("click", async e => {
      const btn = e.currentTarget;
      try {
        await withAiLoading(btn, {
          label: "校准预演计算中",
          stages: [
            "正在扫描 T+72h 结案样本与封禁户未满初筛免责名单…",
            "正在重算三层经验贝叶斯后验与现金毛利回报比 POAS…",
          ],
        }, async () => {
          const res = await api("/api/knowledge/stage-weekly-sync", { method: "POST" });
          STATE.kvOverview = await api(`/api/knowledge/vault-overview?country_code=${encodeURIComponent(STATE.kvCountry)}`);
          toast(`已生成同步预览 ${res.batch_id}：结案 ${res.settled_creatives_cnt} 组 · 死户免责剔除 ${res.censored_early_ban_cnt} 组`);
          renderAdminKnowledgeVault();
        });
      } catch (err) { toast(err.message); }
    });

    main.querySelectorAll("[data-kv-apply]").forEach(btn => {
      btn.addEventListener("click", async () => {
        try {
          await withAiLoading(btn, { label: "写入知识库中", stages: ["正在原子写入 L2 槽位后验与 L3 反差案例库…"] }, async () => {
            await api(`/api/knowledge/batches/${encodeURIComponent(btn.dataset.kvApply)}/apply`, { method: "POST" });
            STATE.kvOverview = await api(`/api/knowledge/vault-overview?country_code=${encodeURIComponent(STATE.kvCountry)}`);
            toast("知识库周度批次已正式生效写入！");
            renderAdminKnowledgeVault();
          });
        } catch (err) { toast(err.message); }
      });
    });

    main.querySelectorAll("[data-kv-rollback]").forEach(btn => {
      btn.addEventListener("click", async () => {
        try {
          await withAiLoading(btn, { label: "无损回滚中", stages: ["正在还原上一版本后验权重与案例快照…"] }, async () => {
            await api(`/api/knowledge/batches/${encodeURIComponent(btn.dataset.kvRollback)}/rollback`, { method: "POST" });
            STATE.kvOverview = await api(`/api/knowledge/vault-overview?country_code=${encodeURIComponent(STATE.kvCountry)}`);
            toast("已一键无损回滚至上一版本知识库快照！");
            renderAdminKnowledgeVault();
          });
        } catch (err) { toast(err.message); }
      });
    });
  }

  // ---- Global Event Listeners ----
  applyTheme("light");
  document.getElementById("btn-toggle-theme")?.addEventListener("click", () => {
    applyTheme("light");
  });

  document.getElementById("topbar-intraday-pill")?.addEventListener("click", () => {
    if (!STATE.user || STATE.user.role === "TECH") return;
    const dest = (STATE.user.role === "ADMIN" && !STATE.previewUserId) ? "creatives_sku" : "campaigns_creatives";
    switchTab(dest);
  });

  document.getElementById("login-form").addEventListener("submit", async e => {
    e.preventDefault();
    const errEl = document.getElementById("login-error");
    errEl.classList.add("is-hidden");
    try {
      await api("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: document.getElementById("login-username").value.trim(),
          password: document.getElementById("login-password").value,
        }),
      });
      await bootstrapWorkspace();
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("is-hidden");
    }
  });

  const _appBodyEl = document.getElementById("app-body");
  if (_appBodyEl && localStorage.getItem("adbrain_sidebar_collapsed") === "1") {
    _appBodyEl.classList.add("is-sidebar-collapsed");
  }
  document.getElementById("btn-toggle-sidebar")?.addEventListener("click", () => {
    const bodyEl = document.getElementById("app-body");
    if (!bodyEl) return;
    const collapsed = bodyEl.classList.toggle("is-sidebar-collapsed");
    localStorage.setItem("adbrain_sidebar_collapsed", collapsed ? "1" : "0");
  });

  document.getElementById("btn-logout").addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" });
    location.reload();
  });

  async function triggerManualStoreSync(days = 7) {
    if (!STATE.user || STATE.user.role === "TECH" || STATE.storeSyncManualBusy) return;
    const btn = document.getElementById("btn-sync-site-truth");
    STATE.storeSyncManualBusy = true;
    if (btn) btn.disabled = true;
    _renderLogoSyncProgress();
    toast("正在调用独立站双桥同步最新洁净访客、意向与订单真值…");
    try {
      const res = await api("/api/store/sync-all", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ days, mode: "last" }),
      });
      if (res.store_sync_status) _applyStoreSyncStatus(res.store_sync_status);
      await refreshWorkbenchData();
      if (STATE.activeTab) await switchTab(STATE.activeTab);
      if (res.error_count > 0) {
        toast(`同步完成：成功 ${res.synced_count} 站 · 失败 ${res.error_count} 站（${res.errors[0]?.error || ""}）`);
      } else {
        toast(`已同步 ${res.synced_count} 个在投站点最新双桥真值`);
      }
    } catch (err) {
      toast("同步站点真值失败：" + err.message);
    } finally {
      STATE.storeSyncManualBusy = false;
      if (btn) btn.disabled = false;
      _renderLogoSyncProgress();
    }
  }

  document.getElementById("btn-sync-site-truth")?.addEventListener("click", () => triggerManualStoreSync(7));
  document.getElementById("logo-sync-ring")?.addEventListener("click", () => triggerManualStoreSync(2));
  document.getElementById("logo-sync-ring")?.addEventListener("keydown", e => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      triggerManualStoreSync(2);
    }
  });

  document.getElementById("btn-open-onboarding").addEventListener("click", openOnboardingDrawer);
  document.getElementById("btn-close-onboarding").addEventListener("click", () => closeDrawerEl("onboarding-drawer"));
  document.getElementById("btn-close-modal").addEventListener("click", closeModal);

  function bindSafeBackdropClose(el, onClose) {
    if (!el) return;
    let pointerDownOnBackdrop = false;
    el.addEventListener("pointerdown", e => {
      pointerDownOnBackdrop = (e.target === el);
    });
    el.addEventListener("click", e => {
      const shouldClose = pointerDownOnBackdrop && e.target === el;
      pointerDownOnBackdrop = false;
      if (shouldClose) onClose();
    });
  }
  bindSafeBackdropClose(document.getElementById("onboarding-drawer"), () => closeDrawerEl("onboarding-drawer"));
  bindSafeBackdropClose(document.getElementById("global-modal"), closeModal);

  document.addEventListener("keydown", e => {
    if (e.key !== "Escape") return;
    hideChartTooltip();
    hideGlossaryTooltip();
    const modal = document.getElementById("global-modal");
    if (modal && !modal.classList.contains("is-hidden")) {
      closeModal();
      return;
    }
    const ob = document.getElementById("onboarding-drawer");
    if (ob && !ob.classList.contains("is-hidden")) {
      closeDrawerEl("onboarding-drawer");
    }
  });

  window.addEventListener("scroll", () => {
    hideChartTooltip();
    hideGlossaryTooltip();
  }, { passive: true, capture: true });

  // =========================================================================
  // GLOBAL PLAIN-LANGUAGE ADTECH GLOSSARY TOOLTIPS (Auto-Decorates All Views)
  // =========================================================================
  const ADTECH_GLOSSARY_LIST = [
    { key: "CTR (link)", title: "CTR (link) · 链接点击率", desc: "链接/出站点击次数 ÷ 总曝光次数 × 100%，与 Meta 后台默认列 CTR (link click-through rate) 严格同口径，跨多组汇总零误差。", bench: "参考：与 CPM、CPC 满足严格传导关系，适合对账与大盘评估。" },
    { key: "Unique outbound CTR", title: "Unique outbound CTR · 唯一出站点击率", desc: "按人头去重后，看过广告的人里有多少比例点出了站外链接（去除了点赞/评论等无效互动水分）。", bench: "参考：多肽图文建议 ≥ 1.2%；曝光满 500 且 < 0.8% 说明首图抓人能力偏弱。" },
    { key: "Cost per outbound click", title: "Cost per outbound click · 单次出站点击成本", desc: "平均每带来 1 次跳出 Facebook 进入独立站的点击花了多少美元。", bench: "公式：广告花费 ÷ 出站点击数，由 CPM 和点击率共同决定。" },
    { key: "Conversion rate ranking", title: "Conversion rate ranking · Meta 转化率排名", desc: "Meta 预估点进你这条广告的人最终完成买单的概率，在同受众同行里的相对排名。", bench: "说明：仅 Ads 广告层级满 500 曝光才出分。" },
    { key: "Quality ranking", title: "Quality ranking · Meta 质量排名", desc: "Meta 综合用户隐藏、举报、停留等反馈，把你的广告质量与同受众同行对比得出的评级。", bench: "说明：仅 Ads 广告层级满 500 曝光才出分。" },
    { key: "Outbound clicks", title: "Outbound clicks · 出站点击数", desc: "把用户从 Facebook/Instagram 真正带出到独立站链接的点击次数（剔除站内点赞、展开全文等互动）。", bench: "实操：看进站漏斗时应以出站点击而非全部点击为准。" },
    { key: "Landing page views", title: "Landing page views (LPV) · 落地页浏览量", desc: "用户点广告后，网页真正加载打开并触发像素的次数。", bench: "参考：落地页打开率（LPV ÷ 出站点击）低于 65% 时优先查加载速度或斗篷。" },
    { key: "Purchase ROAS", title: "Purchase ROAS · Meta 广告花费回报率", desc: "Meta 后台归因统计的购物销售额 ÷ 广告花费（例如 3.0x 代表花 $1 带来 $3 销售额）。", bench: "提示：因为 CAPI 漏传或跨设备延迟，最终盈亏以独立站实付 ROI 为准。" },
    { key: "Hook Rate", title: "Hook Rate · 前 3 秒完播率 / 钩子率", desc: "刷到视频广告的人里，停下来看满前 3 秒的比例（3 秒播放 ÷ 曝光量）。", bench: "参考：视频素材建议 ≥ 25%，过低说明前 3 秒开场不够抓人。" },
    { key: "1-1-1 ABO", title: "1-1-1 ABO · 等预算单图测款结构", desc: "1 个广告系列 → 1 个广告组 → 1 条单图广告，并在广告组层级单独设日预算。", bench: "用途：防止系统把预算全吸给某一条老图，保证每张新图公平跑满 48 小时赛马窗。" },
    { key: "CAPI 回传差值", title: "CAPI 回传差值 · 站内实付 − Meta 面板", desc: "独立站后台实际收款单数减去 Meta 广告报表里看到的购物数。", bench: "参考：差值 ≥ +3 单说明像素/CAPI 回传丢单，需排查服务器回传配置。" },
    { key: "单均预警线", title: "单均预警线 · 安全单均广告费上限", desc: "在当前站点客单价与成本结构下，单笔实付订单最多能承受的广告费安全线。", bench: "操作：低于预警线说明盈利健康可放量；明显超过预警线需控本或换图。" },
    { key: "收银台付款率", title: "收银台付款率 · 支付成功率", desc: "已经进到收银台准备付钱的客户里，最终真正付款成功的比例。", bench: "参考：有结账但 0 实付或付款率骤降时，先保素材、优先排查收银台通道。" },
    { key: "冷启动观察期", title: "冷启动观察期 · 新计划学习保护窗", desc: "广告刚上线、花费和曝光还很少的初期阶段，算法仍在摸索目标买家人群。", bench: "纪律：未满 48 小时且未达止损线时不要频繁改预算或提前乱砍。" },
    { key: "点击进站率", title: "点击进站率 · 点广告后真正进站的比例", desc: "独立站实际进站人数（或 LPV）÷ 广告外链点击数。", bench: "参考：低于 75% 且点击满 15 次时，优先查斗篷规则或手机端落地页加载速度。" },
    { key: "美西结算日", title: "美西结算日 · 固定 UTC-8 业务日", desc: "全系统统一的财务与报表归属日期，固定按美西 UTC-8（每日北京时间 16:00 切日）。", bench: "原因：避免把美国买家的晚间下单高峰拦腰切成两天。" },
    { key: "日预算水位", title: "日预算水位 · 当前计划预算 ÷ 站点上限", desc: "当前所有在投/建议计划的每日预算总和，占该站点核定日预算上限的比例。", bench: "说明：系统自动控制总预算不超过主管核定的站点上限。" },
    { key: "前端钩子", title: "前端钩子 · 首屏抓停注意力的核心元素", desc: "用户刷信息流时前 1 秒看到的主图视觉焦点与痛点标题，直接决定是否停下来点击。", bench: "表现：点击率（CTR）过低通常说明前端钩子不够有冲击力。" },
    { key: "精确归因", title: "精确归因 · 专属追踪码闭环匹配", desc: "这条广告使用了系统生成的专属 ?cr=Cxxxx 链接，访客进站、加购和付款都能精确归到具体哪张图。", bench: "对比：未挂专属链接的老广告无法逐图穿透独立站行为。" },
    { key: "老站未绑", title: "老站未绑 · 历史无追踪码记录", desc: "未挂系统专属 ?cr= 追踪码的历史广告数据，仅作参考，不会污染新站精准归因。", bench: "建议：以后新开广告前先到【生成投放链接】领取专属链接。" },
    { key: "发起结账", title: "发起结账 (IC) · 进入结账填单页", desc: "客户点开购物车并进入填写收货地址/联系方式的结账页面，属于明确高意向信号。", bench: "实操：新图出现多次加购/结账但暂未出单时，应留观并检查支付通道。" },
    { key: "独立站实付", title: "独立站实付 · 站内真实收款订单", desc: "直接从独立站订单库拉取的、客户已经真正付款到账的订单与金额。", bench: "原则：比 Meta 面板归因更准，是判断盈亏的唯一真值。" },
    { key: "Meta 面板", title: "Meta 面板 · Facebook 广告后台统计口径", desc: "从 Meta Ads Manager 导出报表里显示的点击、加购、购物等数据。", bench: "注意：受浏览器隐私和 CAPI 延迟影响，可能会漏记部分站内真实成交。" },
    { key: "WA 询盘", title: "WA 询盘 · WhatsApp 批发咨询", desc: "客户从独立站点击 WhatsApp 发起的真实询价或批发咨询。", bench: "提示：多肽大额批发客常走 WhatsApp 成交，属于高价值意向。" },
    { key: "盘中巡检", title: "盘中巡检 · 实时止损与链路异常监控", desc: "系统结合实时花费与独立站回传，自动检查是否存在超标空烧或落地页掉线。", bench: "状态：绿灯代表无紧急异常；红灯时点击可直接定位异常计划。" },
    { key: "Post ID", title: "Post ID · Meta 广告帖子编号", desc: "每一条发布在主页/广告里的图文或视频对应的唯一编号。", bench: "技巧：扩量或复制到新组时复用老赢家的 Post ID，可完整保留原有赞评与互动权重。" },
    { key: "Frequency", title: "Frequency · 广告频次", desc: "平均每个触达的用户刷到你这条广告的次数（曝光量 ÷ 覆盖人数）。", bench: "参考：1.0–1.5 为新客健康区间；静态图文 ≥ 2.2 容易审美疲劳，需准备换新图。" },
    { key: "UTC-8", title: "UTC-8 · 恒定美西结算时区", desc: "全年固定比北京时间慢 16 小时（不随冬/夏令时漂移），对应每日北京时间 16:00 切日。", bench: "说明：确保每天的财务结算周期严格为 24 小时。" },
    { key: "Cloak", title: "Cloak · 斗篷分流防护", desc: "识别平台审核机器人/机房 IP 与真实买家的访问分流机制。", bench: "排查：若点击进站率突然暴跌，需第一时间确认斗篷是否误杀了真实买家。" },
    { key: "CAPI", title: "CAPI · Meta 转化 API（服务端回传）", desc: "Conversions API，由独立站服务器直接把加购、结账、付款事件回传给 Meta 算法。", bench: "作用：弥补浏览器 Cookie/iOS 隐私拦截，让 Meta 更准确找到会买单的人。" },
    { key: "ROAS", title: "ROAS · 广告花费回报率", desc: "Return on Ad Spend，销售额 ÷ 广告花费（如 3.5x 表示每花 $1 广告费卖了 $3.5）。", bench: "提示：ROAS 只看销售额不扣货本，真实赚钱还要结合单均成本与毛利。" },
    { key: "POAS", title: "POAS · 毛利广告回报率", desc: "Profit on Ad Spend，订单实收毛利 ÷ 广告花费（仅主管端可见）。", bench: "判断：POAS > 1.0x 才代表扣完货本和通道费后真正净赚。" },
    { key: "CPQI", title: "CPQI · 单次高意向成本", desc: "广告花费 ÷（独立站有效结账 + 合格批发询盘），用于新图出单前提前判断潜力。", bench: "用途：新图还没出实付单时，用来区分真有购买意向还是纯无效点击。" },
    { key: "CTR", title: "CTR · 广告点击率", desc: "Click-Through Rate，点击次数 ÷ 展示（曝光）次数 × 100%。衡量首图和标题吸不吸引人点进来。", bench: "参考：多肽图文建议 ≥ 1.2%；满 400 曝光仍 < 0.8% 说明首屏钩子偏弱，需换图。" },
    { key: "CPM", title: "CPM · 千次展示成本", desc: "Cost Per Mille，你的广告每向用户展示 1,000 次需要花的美元（花费 ÷ 曝光 × 1000）。", bench: "参考：美区核心池通常 $40~$95，波多黎各较便宜（$10~$35）；高 CPM 若带来高客单转化未必是坏事。" },
    { key: "CPC", title: "CPC · 单次点击成本", desc: "Cost Per Click，平均每获得 1 次链接点击花的广告费（花费 ÷ 点击数）。", bench: "规律：CPM 越低、CTR 越高，CPC 就越便宜。" },
    { key: "CPA", title: "CPA · 单均成交广告费", desc: "Cost Per Acquisition，平均每出 1 笔实付订单花费的广告费（总花费 ÷ 实付单数）。", bench: "判断：CPA 低于该站单均预警线即为达标赢家，高于则需优化或止损。" },
    { key: "ROI", title: "ROI · 广告投资回报率", desc: "独立站实付销售额 ÷ 广告花费（倍数越高说明广告回血越快）。", bench: "提示：与 Meta 面板 ROAS 相比，系统里的 ROI 锚定独立站实付真值。" },
    { key: "LPV", title: "LPV · 落地页浏览量", desc: "Landing Page Views，点击广告后真正把网站页面加载出来的次数。", bench: "排查：点击很多但 LPV 很少，说明网页打开太慢或斗篷拦截，用户没加载完就关了。" },
    { key: "ATC", title: "ATC · 加入购物车次数", desc: "Add to Cart，访客把商品加入购物车的次数。", bench: "作用：新图跑测试出首单之前，最重要的早期正向购买兴趣信号。" },
    { key: "ABO", title: "ABO · 广告组层级预算", desc: "Ad Set Budget Optimization，预算单独设在每个广告组上，各组互不抢钱。", bench: "用途：测新素材必用 ABO，确保每张图都能公平拿到测试曝光。" },
    { key: "CBO", title: "CBO · 广告系列层级预算", desc: "Campaign Budget Optimization，预算设在系列层级，由 Meta 算法自动把钱倾斜给好跑的组。", bench: "用途：适合已经验证出单的老赢家做扩量放量，不适合冷启动测新图。" },
    { key: "AOV", title: "AOV · 平均客单价", desc: "Average Order Value，总实付销售额 ÷ 实付订单数。", bench: "作用：AOV 越高（例如客户买 10 瓶组合装），可承受的单均广告费预警线就越高。" },
    { key: "SKU", title: "SKU · 商品规格编码", desc: "Stock Keeping Unit，用来唯一标识具体某款产品和规格的代号（如 RT40、TR30）。", bench: "用途：区分不同货盘拿货成本、售价与爆款热销程度。" },
    { key: "COA", title: "COA · 第三方纯度检测报告", desc: "Certificate of Analysis，独立实验室出具的多肽纯度与质谱检验报告。", bench: "作用：海外科研/诊所买家最核心的信任背书，极适合做首图信任钩子。" },
    { key: "IC", title: "IC · 发起结账次数", desc: "Initiated Checkouts，用户进入结账页准备填写地址/付款的次数。", bench: "作用：比加购更靠近买单一步，有 IC 0 实付时优先查收银台通道。" },
    { key: "频次", title: "频次 (Frequency) · 人均看到广告的次数", desc: "曝光次数 ÷ 触达人数，代表平均同一个人刷到了你这条广告几次。", bench: "参考：1.0–1.5 最健康；静态图文涨到 ≥ 2.2 容易审美疲劳导致点击率下滑。" },
    { key: "预警线", title: "单均预警线 · 安全获客成本红线", desc: "系统根据站点客单价与毛利测算出的单笔实付订单安全广告费上限。", bench: "判断：单均成本低于预警线代表健康盈利，超过则需要止损或控本。" },
    { key: "进站率", title: "进站率 · 点击后成功打开网页的比例", desc: "实际进站人数（或落地页浏览）÷ 广告外链点击数。", bench: "参考：低于 75% 时先查手机端打开速度与斗篷配置，不要误杀好图。" },
    { key: "赛马窗", title: "赛马窗 · 48 小时等预算测试观察期", desc: "给新上的 1-1-1 ABO 测试组预留满 48 小时观察再评判优劣的规则窗口。", bench: "作用：过滤单日随机波动，避免误杀慢热型赢家素材。" },
    { key: "冷启动", title: "冷启动 · 新广告算法学习期", desc: "新计划刚开始投放、系统正在积累首批点击/加购信号去摸索目标人群的阶段。", bench: "注意：冷启动期间频繁修改预算或定向会重置学习进度。" },
    { key: "熔断线", title: "熔断线 · 自动止损红线", desc: "当某条广告花费或曝光跑满门槛但点击率/转化极差时触发的止损边界。", bench: "例如：曝光 ≥ 400 次且外链点击率 < 0.8% 时会提示前端钩子偏弱。" },
    { key: "收银台", title: "收银台 · 独立站最后一步付款页", desc: "客户填完收货信息后进入选择支付方式并付款的最终页面。", bench: "重点：到达收银台但未付款通常与支付方式、通道风控或运费弹窗有关。" },
    { key: "单次意向", title: "单次意向成本 (CPQI)", desc: "广告花费 ÷ 有效结账/询盘次数，用来在出实付单前衡量引流效率。", bench: "用途：单次意向越低，说明这张图吸引来的精准想买人群越便宜。" },
    { key: "斗篷", title: "斗篷 (Cloak) · 访客识别分流防护", desc: "自动识别平台审核机房爬虫与真实目标地区买家并分流展示页面的保护层。", bench: "排查：若广告有点击但网站几乎没人进站，首先排查斗篷是否误拦。" },
    { key: "探针", title: "独立站探针 (?cr=Cxxxx)", desc: "挂在广告落地页网址后面的专属追踪参数，用来记录访客来自哪张素材以及后续加购/付款行为。", bench: "用法：每次上新前在【生成投放链接】领取专属链接即可自动生效。" },
    { key: "异构", title: "异构翻新 · 换结构重拍防审美疲劳", desc: "保留老赢家的核心卖点，但彻底更换画面构图、景别、主体比例或背景色调重新制作。", bench: "目的：让 Meta 算法识别为全新素材，重新拉高点击率并避开内部自相竞争。" },
    { key: "加购", title: "加购 (ATC) · 加入购物车", desc: "访客在独立站点击 Add to Cart 把商品放进购物车的行为。", bench: "意义：是新素材出首单之前最直观的正向购买意图信号。" },
    { key: "留观", title: "留观 · 暂时保留继续观察", desc: "当前样本还不够或已出现加购/结账正向信号，先保持原预算继续跑，不急于关停。", bench: "纪律：避免过早砍掉正在起势的潜力广告。" },
    { key: "漏传", title: "漏传 · Meta 少统计了站内真实成交", desc: "独立站后台实际已经付款成交，但 Meta 像素 / CAPI 没有把这笔订单回传给广告后台。", bench: "影响：会导致 Meta 面板 ROAS 偏低且算法学不到真实买家特征。" },
  ];

  const ADTECH_GLOSSARY_MAP = new Map(ADTECH_GLOSSARY_LIST.map(it => [it.key.toLowerCase(), it]));
  const ADTECH_GLOSSARY_REGEX = (() => {
    const sorted = [...ADTECH_GLOSSARY_LIST]
      .sort((a, b) => b.key.length - a.key.length)
      .map(it => it.key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    return new RegExp(`(${sorted.join("|")})`, "gi");
  })();

  let _glossTipEl = null;
  let _glossDecorating = false;
  let _glossTimer = null;

  function _ensureGlossaryTooltipEl() {
    if (_glossTipEl) return _glossTipEl;
    const el = document.createElement("div");
    el.id = "global-gloss-tooltip";
    el.className = "gloss-tooltip is-hidden";
    el.setAttribute("role", "tooltip");
    document.body.appendChild(el);
    _glossTipEl = el;
    return el;
  }

  function hideGlossaryTooltip() {
    if (!_glossTipEl) return;
    _glossTipEl.classList.remove("is-visible");
    _glossTipEl.classList.add("is-hidden");
  }

  function showGlossaryTooltip(targetEl) {
    if (!targetEl) return;
    const k = String(targetEl.dataset.glossKey || "").toLowerCase();
    const item = ADTECH_GLOSSARY_MAP.get(k);
    if (!item) return;
    const tip = _ensureGlossaryTooltipEl();
    tip.innerHTML = `
      <div class="gloss-tip-title">${esc(item.title)}</div>
      <div class="gloss-tip-desc">${esc(item.desc)}</div>
      ${item.bench ? `<div class="gloss-tip-bench">${esc(item.bench)}</div>` : ""}
    `;
    tip.classList.remove("is-hidden");
    tip.style.left = "-9999px";
    tip.style.top = "-9999px";

    const rect = targetEl.getBoundingClientRect();
    const tipRect = tip.getBoundingClientRect();
    const pad = 12;
    let left = rect.left + (rect.width - tipRect.width) / 2;
    left = Math.max(pad, Math.min(window.innerWidth - tipRect.width - pad, left));
    let top = rect.top - tipRect.height - 9;
    if (top < pad) {
      top = rect.bottom + 9;
    }
    if (top + tipRect.height > window.innerHeight - pad) {
      top = Math.max(pad, window.innerHeight - tipRect.height - pad);
    }
    tip.style.left = `${Math.round(left)}px`;
    tip.style.top = `${Math.round(top)}px`;
    requestAnimationFrame(() => tip.classList.add("is-visible"));
  }

  function _isAsciiWordChar(ch) {
    return Boolean(ch && /[A-Za-z0-9_]/.test(ch));
  }

  function decorateGlossaryTerms(rootEl) {
    if (!rootEl || _glossDecorating) return;
    _glossDecorating = true;
    try {
      const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEXTAREA", "INPUT", "SELECT", "OPTION", "CODE", "PRE", "SVG", "TITLE", "BUTTON"]);
      const SKIP_CLOSEST = ".gloss-term, .gloss-tooltip, .chart-tooltip-glass, .logo-sync-pop, .clock-tz-pop, .fav-learn-pop, .metric-tooltip, .metric-tooltip-pop, .metric-14d-head, .nav-tabs, #live-stream-md, #cockpit-live-md, [data-no-gloss]";
      const walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT, {
        acceptNode(node) {
          if (!node.nodeValue || node.nodeValue.trim().length < 2) return NodeFilter.FILTER_REJECT;
          const p = node.parentElement;
          if (!p || SKIP_TAGS.has(p.tagName)) return NodeFilter.FILTER_REJECT;
          if (p.closest(SKIP_CLOSEST)) return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_ACCEPT;
        },
      });
      const textNodes = [];
      let cur;
      while ((cur = walker.nextNode())) {
        textNodes.push(cur);
      }

      for (const tn of textNodes) {
        const txt = tn.nodeValue;
        ADTECH_GLOSSARY_REGEX.lastIndex = 0;
        let match;
        let lastIdx = 0;
        let frag = null;
        while ((match = ADTECH_GLOSSARY_REGEX.exec(txt)) !== null) {
          const matchedText = match[0];
          const start = match.index;
          const end = start + matchedText.length;
          // For ASCII-starting/ending tokens (CTR, CPM, ABO, IC, etc.), enforce strict boundary so MG_PR_ABO_C0006 or URLs are NEVER split!
          const firstCh = matchedText[0];
          const lastCh = matchedText[matchedText.length - 1];
          if (_isAsciiWordChar(firstCh) && start > 0 && _isAsciiWordChar(txt[start - 1])) continue;
          if (_isAsciiWordChar(lastCh) && end < txt.length && _isAsciiWordChar(txt[end])) continue;
          const entry = ADTECH_GLOSSARY_MAP.get(matchedText.toLowerCase());
          if (!entry) continue;

          if (!frag) frag = document.createDocumentFragment();
          if (start > lastIdx) frag.appendChild(document.createTextNode(txt.slice(lastIdx, start)));
          const span = document.createElement("span");
          span.className = "gloss-term";
          span.dataset.glossKey = entry.key;
          span.tabIndex = 0;
          span.textContent = matchedText;
          frag.appendChild(span);
          lastIdx = end;
        }
        if (frag && tn.parentNode) {
          if (lastIdx < txt.length) frag.appendChild(document.createTextNode(txt.slice(lastIdx)));
          tn.parentNode.replaceChild(frag, tn);
        }
      }
    } finally {
      _glossDecorating = false;
    }
  }

  function scheduleGlossaryDecoration() {
    clearTimeout(_glossTimer);
    _glossTimer = setTimeout(() => {
      const mainEl = document.getElementById("app-main");
      if (mainEl && !document.getElementById("app-shell")?.classList.contains("is-hidden")) {
        const revStream = document.getElementById("review-chat-stream");
        const cpStream = document.getElementById("cockpit-ai-chat-stream");
        const revTop = revStream ? revStream.scrollTop : null;
        const cpTop = cpStream ? cpStream.scrollTop : null;
        decorateGlossaryTerms(mainEl);
        if (revStream && revTop !== null && revStream.scrollTop !== revTop) revStream.scrollTop = revTop;
        if (cpStream && cpTop !== null && cpStream.scrollTop !== cpTop) cpStream.scrollTop = cpTop;
      }
      const modal = document.getElementById("global-modal");
      if (modal && !modal.classList.contains("is-hidden")) decorateGlossaryTerms(modal);
    }, 60);
  }

  // Single event delegation for hover & keyboard focus across the entire app
  document.addEventListener("pointerover", e => {
    const t = e.target?.closest?.(".gloss-term");
    if (t) showGlossaryTooltip(t);
  });
  document.addEventListener("pointerout", e => {
    const from = e.target?.closest?.(".gloss-term");
    if (!from) return;
    const to = e.relatedTarget?.closest?.(".gloss-term");
    if (to !== from) hideGlossaryTooltip();
  });
  document.addEventListener("focusin", e => {
    const t = e.target?.closest?.(".gloss-term");
    if (t) showGlossaryTooltip(t);
  });
  document.addEventListener("focusout", e => {
    if (e.target?.closest?.(".gloss-term")) hideGlossaryTooltip();
  });

  if (typeof MutationObserver !== "undefined") {
    const glossObs = new MutationObserver(() => {
      if (!_glossDecorating) scheduleGlossaryDecoration();
    });
    // Observe `#app-main` (NOT `#app-shell`) so 1s topbar clock ticks & 250ms logo sync ring never trigger full-DOM glossary scans!
    ["app-main", "global-modal"].forEach(id => {
      const node = document.getElementById(id);
      if (node) glossObs.observe(node, { childList: true, subtree: true });
    });
  }

  document.getElementById("admin-preview-select").addEventListener("change", async e => {
    if (e.target.value === "__MANAGE__") {
      STATE.previewUserId = "";
      await refreshWorkbenchData();
      STATE.activeTab = "config";
      renderNavTabs();
      await switchTab("config");
      return;
    }
    STATE.previewUserId = e.target.value;
    STATE.adlibSiteScope = "";
    STATE.adlibFavFolder = "";
    STATE.labSiteId = "";
    STATE.labFavFolder = "";
    STATE.labSelectedFolder = "";
    STATE.labSelectedIntelIds = new Set();
    STATE.hrSiteFilter = "";
    STATE.activeTab = STATE.previewUserId ? "my_cockpit" : "overview";
    await refreshWorkbenchData();
    renderNavTabs();
    await switchTab(STATE.activeTab);
  });

  window.addEventListener("hashchange", () => {
    if (checkAdHashDeepLink()) {
      if (STATE.activeTab === "adlib") renderAdminAdLibrary();
      else switchTab("adlib");
    }
  });

  // Boot check
  loadQuickAccounts();
  bootstrapWorkspace().catch(() => {
    document.getElementById("login-view").classList.remove("is-hidden");
    document.getElementById("app-shell").classList.add("is-hidden");
  });
})();
