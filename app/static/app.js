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
    cockpitSubtab: "actions",
    cockpitReportIdx: 0,
    adminChartDays: 14,
    // Creative Lab & Link Gen prefill bridge
    labMode: "PRE_LAUNCH_DRAFT",
    labLastResult: null,
    labHistory: [],
    linkPrefill: null,
    linkDraftAudit: null,
    linkIssuedResult: null,
    // Review Hub state
    reviewSessions: [],
    reviewRecommendations: null,
    reviewAskMode: "deep",
    reviewWarmTimer: null,
    activeSession: null,
    reviewMountedSelection: null,
    playbookDraft: null,
    // Unified Horse-Race Creative Table state (single 5-column table + status pills)
    hrActiveTab: "all_running",
    hrSiteFilter: "",
    hrCountryFilter: "",
    hrSearch: "",
    hrOnlyPromote: false,
    hrShowUnverified: false,
    lbSortKey: "score_personal",
    lbSortAsc: false,
    lbSearch: "",
    lbCountry: "",
    lbState: "",
    // Upload receipt
    csvReceipt: null,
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
    // Evidence drawer lookup store
    evidenceMap: new Map(),
    evidenceSeq: 0,
    // Selected ad/creative checkboxes
    selectedAdsForReview: new Set(),
    // 4-Layer Knowledge Vault, 80/20 Prescriptions & VoC state
    rxCountry: "US",
    rxBundle: null,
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
    adlibRelevantOnly: false,
    adlibActiveAdId: "",
    adlibActiveAdSeed: null,
    adlibAdvDir: {},
    adlibAdvFilter: "",
    adlibVault: null,
    adlibVaultCat: "",
    adlibVaultFunnel: "",
    adlibVaultQ: "",
    adlibVaultStarred: false,
    labStagedExternal: null,
    clockTimer: null,
  };

  const ADMIN_TABS = [
    { key: "overview", icon: "📊", label: "全盘数据总览" },
    { key: "creatives_sku", icon: "🏆", label: "全队素材与选品" },
    { key: "adlib", icon: "📚", label: "外部素材库" },
    { key: "creative_lab", icon: "🔍", label: "素材解析与改优" },
    { key: "knowledge_vault", icon: "🧠", label: "知识库进化中心" },
    { key: "review_rules", icon: "📝", label: "全盘复盘与规则" },
    { key: "config", icon: "⚙️", label: "系统与货盘配置" },
  ];

  const TECH_TABS = [
    { key: "tech_scrapers", icon: "🔧", label: "采集管道运维" },
    { key: "tech_ai", icon: "🤖", label: "AI 引擎配置" },
    { key: "tech_health", icon: "🩺", label: "站点与埋点健康" },
  ];

  const BUYER_TABS = [
    { key: "my_cockpit", icon: "📊", label: "个人数据看板" },
    { key: "today_tasks", icon: "🎯", label: "今日任务指引" },
    { key: "adlib", icon: "📚", label: "外部素材库" },
    { key: "creative_lab", icon: "🔍", label: "素材解析改优" },
    { key: "issue_link", icon: "🔗", label: "生成投放链接" },
    { key: "campaigns_creatives", icon: "🏁", label: "计划与赛马表现" },
    { key: "my_review_growth", icon: "📝", label: "复盘与成长诊断" },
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
      .replace(/`([^`]+)`/g, '<code class="mono" style="background:rgba(37,99,235,0.08);padding:1px 5px;border-radius:4px;">$1</code>');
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
  let _bgPillTimer = null;

  function _syncFloatingAiPill() {
    let pill = document.getElementById("ai-bg-floating-pill");
    if (ACTIVE_BG_AI_JOBS.size === 0) {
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
    const jobs = Array.from(ACTIVE_BG_AI_JOBS.values());
    const topJob = jobs[jobs.length - 1];
    const sec = ((performance.now() - topJob.startedAt) / 1000).toFixed(1);
    const cntBadge = jobs.length > 1 ? ` (${jobs.length}项并行)` : "";
    pill.innerHTML = `
      <span class="ai-orbit-spinner"></span>
      <span>后台 AI 异步运行中${cntBadge}：<strong>${esc(topJob.titleCn)}</strong> · ${sec}s（切页操作零阻塞）</span>
    `;
    if (!_bgPillTimer) {
      _bgPillTimer = setInterval(_syncFloatingAiPill, 200);
    }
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
    ACTIVE_BG_AI_JOBS.set(jobId, {
      jobId,
      titleCn: init.title_cn || fallbackTitle,
      startedAt: performance.now(),
    });
    _syncFloatingAiPill();

    try {
      while (true) {
        await new Promise(r => setTimeout(r, 750));
        const st = await api(`/api/ai-jobs/${encodeURIComponent(jobId)}`);
        if (st.status === "SUCCEEDED") {
          return st.result;
        }
        if (st.status === "FAILED") {
          throw new Error(st.error || "后台 AI 任务执行失败");
        }
      }
    } finally {
      ACTIVE_BG_AI_JOBS.delete(jobId);
      _syncFloatingAiPill();
    }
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

    if (btn) {
      btn.dataset.aiBusy = "1";
      btn.disabled = true;
      btn.classList.add("is-ai-loading");
      btn.innerHTML = `<span class="ai-spin-ring"></span><span data-ai-btn-txt>${esc(btnLabel)}</span><span class="ai-elapsed-chip" data-ai-btn-sec>0.0s</span>`;
    }

    const hostCard = cfg.bannerHost !== false
      ? (cfg.bannerHost || (btn ? btn.closest(".stage-box, .recessed-box, form") : null))
      : null;
    if (hostCard && !hostCard.querySelector(":scope > .ai-work-banner")) {
      bannerEl = document.createElement("div");
      bannerEl.className = "ai-work-banner";
      bannerEl.innerHTML = `
        <div class="ai-work-bar"></div>
        <div class="ai-work-main">
          <div class="ai-orbit-spinner"></div>
          <div>
            <div class="ai-work-stage" data-ai-stage-txt>${esc(stages[0])}</div>
            <div class="ai-work-sub">${esc(subHint)}</div>
          </div>
        </div>
        <span class="ai-work-timer" data-ai-banner-sec>0.0s</span>
      `;
      hostCard.insertBefore(bannerEl, hostCard.firstChild);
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
      if (btn) {
        delete btn.dataset.aiBusy;
        if (document.body.contains(btn)) {
          btn.classList.remove("is-ai-loading");
          btn.disabled = origDisabled;
          btn.innerHTML = origHtml;
        }
      }
    }
  }

  function registerEvidence(trace) {
    if (!trace) return "";
    const id = "ev_" + (++STATE.evidenceSeq);
    STATE.evidenceMap.set(id, trace);
    return id;
  }

  function evidenceBtnHtml(trace, label = "依据") {
    if (!trace) return "";
    const id = registerEvidence(trace);
    return `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-evid="${id}">${esc(label)}</button>`;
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

  // ---- Global Drawers & Modal ----
  function openEvidenceDrawer(trace) {
    if (!trace) return;
    const body = document.getElementById("evidence-drawer-body");
    const formulas = (trace.formula_breakdown || []).map(f => `
      <tr>
        <td>${esc(f.label)}</td>
        <td class="mono">${esc(f.raw_value)}</td>
        <td class="mono">${f.contribution !== undefined ? esc(f.contribution) : "-"}</td>
      </tr>
    `).join("");

    const ads = (trace.cited_ads || []).map(a => `
      <tr>
        <td>
          <div><strong>${esc(a.ad_name || a.campaign_name)}</strong> ${a.is_legacy_plus8 ? '<span class="pill-warn">存量+8时区户</span>' : ""}</div>
          <div class="small muted mono">${esc(a.ad_id || "-")} · 批次 ${esc(a.batch_id || "-")} · ${esc(a.settlement_date_pt || a.date_range || "")}</div>
        </td>
        <td class="mono">$${Number(a.spend_usd || 0).toFixed(2)}</td>
        <td class="mono">${a.link_clicks || 0} / ${a.click_to_visit_pct || 0}%</td>
      </tr>
    `).join("");

    const isAdmin = STATE.user && STATE.user.role === "ADMIN";
    const orders = (trace.cited_orders || []).map(o => `
      <tr>
        <td>
          <div class="mono"><strong>${esc(o.order_id)}</strong> (${esc(o.country_code)})</div>
          <div class="small muted">${esc(o.skus_summary || "")} · 账期 ${esc(o.settlement_date_pt || "")}</div>
        </td>
        <td><span class="${o.payment_status === "PAID" ? "pill-ok" : "pill-warn"}">${o.payment_status === "PAID" ? "已付款" : "发起结账未付"}</span></td>
        <td class="mono">$${Number(o.gross_paid_usd || 0).toFixed(2)}${isAdmin && o.acct_net_profit_usd !== undefined ? `<div class="small muted">毛利 $${Number(o.acct_net_profit_usd).toFixed(1)} (${esc(o.cogs_basis_key_used || "")})</div>` : ""}</td>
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
        <div class="table-wrap"><table class="data-table"><thead><tr><th>子项</th><th>实测值</th><th>贡献</th></tr></thead><tbody>${formulas}</tbody></table></div>
      </div>` : ""}

      ${vis.total_n > 0 ? `
      <div class="recessed-box">
        <div class="sub-title">进站访客 14 维质量统计</div>
        <div class="small">${esc(vis.note_cn || `共 ${vis.total_n} 次进站 · 高端旗舰机 ${vis.flagship_device_pct}% · 住宅网络 ${vis.residential_network_pct}% · 深浏览 ${vis.deep_browse_pct}%`)}</div>
      </div>` : ""}

      ${ads ? `
      <div>
        <div class="sub-title" style="margin-bottom:6px;">关联广告结算记录（${trace.cited_ads.length} 条）</div>
        <div class="table-wrap"><table class="data-table"><thead><tr><th>广告与账期</th><th>花费</th><th>点击/进站率</th></tr></thead><tbody>${ads}</tbody></table></div>
      </div>` : ""}

      ${orders ? `
      <div>
        <div class="sub-title" style="margin-bottom:6px;">关联订单记录（${trace.cited_orders.length} 笔${isAdmin ? " · 主管完整毛利视图" : " · 投手脱敏视图，已隐藏进价"}）</div>
        <div class="table-wrap"><table class="data-table"><thead><tr><th>订单与商品</th><th>状态</th><th>实付金额</th></tr></thead><tbody>${orders}</tbody></table></div>
      </div>` : ""}

      ${waInquiries ? `
      <div>
        <div class="sub-title" style="margin-bottom:6px;">关联 WhatsApp 批发询盘台账（${trace.cited_wa_inquiries.length} 条记录）</div>
        <div class="table-wrap"><table class="data-table"><thead><tr><th>询盘客户与备注</th><th>状态</th></tr></thead><tbody>${waInquiries}</tbody></table></div>
      </div>` : ""}

      ${benchmarks ? `<div class="recessed-box"><div class="sub-title">对照标准与基准</div>${benchmarks}</div>` : ""}
    `;
    document.getElementById("evidence-drawer").classList.remove("is-hidden");
  }

  async function openOnboardingDrawer() {
    const body = document.getElementById("onboarding-drawer-body");
    body.innerHTML = `<div class="muted">正在加载新手操作手册…</div>`;
    document.getElementById("onboarding-drawer").classList.remove("is-hidden");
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
          document.getElementById("onboarding-drawer").classList.add("is-hidden");
          switchTab(btn.dataset.jumpTab);
        });
      });
      const doneBtn = document.getElementById("btn-mark-onboarding-done");
      if (doneBtn) {
        doneBtn.addEventListener("click", async () => {
          await api("/api/me/onboarding-complete", { method: "POST" });
          STATE.user.onboarding_done = true;
          STATE.user.show_onboarding_banner = false;
          document.getElementById("onboarding-drawer").classList.add("is-hidden");
          toast("已关闭首页置顶提示，随时可点击顶栏【📖 新手操作指南】复查");
          renderActiveTab();
        });
      }
    } catch (err) {
      body.innerHTML = `<div class="banner-err">${esc(err.message)}</div>`;
    }
  }

  function openModal(title, htmlContent) {
    document.getElementById("modal-title").textContent = title;
    document.getElementById("modal-body").innerHTML = htmlContent;
    document.getElementById("global-modal").classList.remove("is-hidden");
  }

  function closeModal() {
    document.getElementById("global-modal").classList.add("is-hidden");
  }

  // ---- Dual Clock Refresh ----
  async function refreshClock() {
    try {
      const c = await api("/api/clock");
      document.getElementById("clock-pt").textContent = `美西 ${String(c.pt_display || "").replace(/\s*美西.*$/, "").slice(-5)}`;
      document.getElementById("clock-bjt").textContent = `北京 ${String(c.bjt_display || "").replace(/\s*北京.*$/, "").slice(-5)}`;
      document.getElementById("clock-countdown").textContent = "下午 4 点更新昨日数据";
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
    } else {
      previewSel.classList.add("is-hidden");
    }
  }

  async function loadIntelGalleryData() {
    const qs = new URLSearchParams();
    if (STATE.adlibVaultCat) qs.set("visual_category", STATE.adlibVaultCat);
    if (STATE.adlibVaultFunnel) qs.set("funnel_type", STATE.adlibVaultFunnel);
    if (STATE.adlibVaultStarred) qs.set("starred_only", "true");
    if (STATE.adlibVaultQ) qs.set("q", STATE.adlibVaultQ);
    const [vaultRes, baseRes] = await Promise.all([
      api(`/api/adlib/curated-vault?${qs.toString()}`).catch(() => ({ items: [], categories: [], total_count: 0 })),
      api("/api/adlib/baselines").catch(() => ({ baselines: [] })),
    ]);
    STATE.adlibVault = vaultRes;
    STATE.adlibBaselines = baseRes.baselines || [];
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

    if (STATE.user.role === "TECH") {
      document.getElementById("admin-preview-select")?.classList.add("is-hidden");
      STATE.techOverview = await api("/api/tech/overview");
      renderNavTabs();
      const techDefault = STATE.activeTab && STATE.activeTab.startsWith("tech_") ? STATE.activeTab : "tech_scrapers";
      await switchTab(techDefault);
    } else {
      await refreshWorkbenchData();
      renderNavTabs();
      if (checkAdHashDeepLink()) {
        await switchTab("adlib");
      } else {
        const defaultTab = STATE.user.role === "ADMIN" ? "overview" : "my_cockpit";
        const validTab = STATE.activeTab && !STATE.activeTab.startsWith("tech_") ? STATE.activeTab : defaultTab;
        await switchTab(validTab);
      }
    }

    refreshClock();
    clearInterval(STATE.clockTimer);
    STATE.clockTimer = setInterval(refreshClock, 30000);
  }

  async function refreshWorkbenchData() {
    if (STATE.user?.role === "TECH") {
      STATE.techOverview = await api("/api/tech/overview");
      return;
    }
    STATE.wb = await api("/api/workbench");
    syncAdminPreviewSelect();
    if (STATE.wb.clock) {
      document.getElementById("clock-pt").textContent = `美西 ${String(STATE.wb.clock.pt_display || "").replace(/\s*美西.*$/, "").slice(-5)}`;
      document.getElementById("clock-bjt").textContent = `北京 ${String(STATE.wb.clock.bjt_display || "").replace(/\s*北京.*$/, "").slice(-5)}`;
      document.getElementById("clock-countdown").textContent = "下午 4 点更新昨日数据";
      document.getElementById("anchor-hint-bar").textContent = "";
    }
  }

  function renderNavTabs() {
    let tabs = BUYER_TABS;
    if (STATE.user.role === "TECH") {
      tabs = TECH_TABS;
    } else if (STATE.user.role === "ADMIN" && !STATE.previewUserId) {
      tabs = ADMIN_TABS;
    }
    const wrap = document.getElementById("nav-tabs");
    wrap.innerHTML = tabs.map(t => `
      <button type="button" class="nav-tab ${STATE.activeTab === t.key ? "is-active" : ""}" data-tab="${t.key}" title="${esc(t.label)}">
        <span class="nav-tab-icon">${esc(t.icon || "•")}</span>
        <span class="nav-tab-label">${esc(t.label)}</span>
      </button>
    `).join("");
    wrap.querySelectorAll("[data-tab]").forEach(btn => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });
  }

  async function switchTab(tabKey) {
    if (tabKey === "review_hub") {
      tabKey = (STATE.user?.role === "ADMIN" && !STATE.previewUserId) ? "review_rules" : "my_review_growth";
    } else if (tabKey === "creative_perf") {
      tabKey = (STATE.user?.role === "ADMIN" && !STATE.previewUserId) ? "creatives_sku" : "campaigns_creatives";
    }
    STATE.activeTab = tabKey;
    renderNavTabs();
    const main = document.getElementById("app-main");
    main.innerHTML = `<div class="stage-box"><div class="muted">正在加载页面数据…</div></div>`;
    try {
      if (tabKey.startsWith("tech_")) {
        STATE.techOverview = await api("/api/tech/overview");
      } else if (tabKey === "overview") {
        STATE.adminCharts = await api(`/api/admin/overview-charts?days=${STATE.adminChartDays}`);
      } else if (tabKey === "my_cockpit") {
        const q = STATE.previewUserId ? `&preview_user_id=${encodeURIComponent(STATE.previewUserId)}` : "";
        STATE.cockpit = await api(`/api/me/cockpit?range=${STATE.cockpitRange}${q}`);
      } else if (tabKey === "adlib") {
        await loadIntelGalleryData();
      } else if (tabKey === "knowledge_vault") {
        STATE.kvOverview = await api(`/api/knowledge/vault-overview?country_code=${encodeURIComponent(STATE.kvCountry || "US")}`);
      } else if (tabKey === "today_tasks" || tabKey === "issue_link") {
        const defaultSid = (STATE.linkPrefill && STATE.linkPrefill.site_id) || STATE.wb?.selected_site_id || (STATE.wb?.sites?.[0]?.site_id) || "";
        const [rxRes, vocRes] = await Promise.all([
          defaultSid ? api(`/api/me/recommendations?site_id=${encodeURIComponent(defaultSid)}&country_code=${encodeURIComponent(STATE.rxCountry || "US")}&auto_init=true`) : Promise.resolve(null),
          api(`/api/voc/insights?country_code=${encodeURIComponent(STATE.vocCountry || "")}`),
        ]);
        if (rxRes) STATE.rxBundle = rxRes;
        if (vocRes) STATE.vocData = vocRes;
      } else if (tabKey === "creative_lab") {
        const h = await api("/api/creative-lab/history");
        STATE.labHistory = h.history || [];
      } else if (tabKey === "review_rules" || tabKey === "my_review_growth") {
        const [s, rec] = await Promise.all([
          api("/api/review/sessions"),
          api("/api/review/recommendations"),
        ]);
        STATE.reviewSessions = s.sessions || [];
        STATE.reviewRecommendations = rec;
        if (!STATE.activeSession && STATE.reviewSessions.length > 0) {
          const detail = await api(`/api/review/sessions/${STATE.reviewSessions[0].session_id}`);
          STATE.activeSession = detail.session;
        }
      }
      renderActiveTab();
    } catch (err) {
      main.innerHTML = `<div class="banner-err">加载失败：${esc(err.message)}</div>`;
    }
  }

  function renderActiveTab() {
    STATE.evidenceMap.clear();
    const t = STATE.activeTab;
    if (t === "tech_scrapers") return renderTechScrapers();
    if (t === "tech_ai") return renderTechAiConfig();
    if (t === "tech_health") return renderTechSiteHealth();
    if (t === "overview") return renderAdminOverview();
    if (t === "creatives_sku") return renderAdminCreativesAndSku();
    if (t === "adlib") return renderAdminAdLibrary();
    if (t === "knowledge_vault") return renderAdminKnowledgeVault();
    if (t === "review_rules") return renderReviewAndMemoryHub(true);
    if (t === "config") return renderAdminConfig();
    if (t === "my_cockpit") return renderBuyerCockpit();
    if (t === "today_tasks") return renderBuyerTodayTasks();
    if (t === "creative_lab") return renderCreativeLab();
    if (t === "issue_link") return renderIssueLinkPage();
    if (t === "campaigns_creatives") return renderBuyerCampaignsCreatives();
    if (t === "my_review_growth") return renderReviewAndMemoryHub(false);
    if (STATE.user?.role === "TECH") return renderTechScrapers();
    if (STATE.user?.role === "ADMIN" && !STATE.previewUserId) return renderAdminOverview();
    return renderBuyerCockpit();
  }

  // =========================================================================
  // ADMIN TAB 1: 全盘数据总览（纯可视化 5 张原生零 CDN 交互图表）
  // =========================================================================
  function renderAdminOverview() {
    const main = document.getElementById("app-main");
    const c = STATE.adminCharts;
    if (!c) return;
    const roi = c.dual_roi_ledger || {};

    // Chart 1 SVG: Daily Spend vs Revenue vs Net ROI
    const pts = c.chart1_daily_trend || [];
    const maxVal = Math.max(100, ...pts.map(p => Math.max(p.spend_usd, p.revenue_usd)));
    const w1 = 620, h1 = 190, padL = 44, padR = 20, padT = 18, padB = 30;
    const stepX = pts.length > 1 ? (w1 - padL - padR) / (pts.length - 1) : 1;
    const yMap = v => padT + (h1 - padT - padB) * (1 - v / maxVal);
    const revLine = pts.map((p, i) => `${(padL + i * stepX).toFixed(1)},${yMap(p.revenue_usd).toFixed(1)}`).join(" ");
    const spLine = pts.map((p, i) => `${(padL + i * stepX).toFixed(1)},${yMap(p.spend_usd).toFixed(1)}`).join(" ");
    const xTicks1 = pts.map((p, i) => (i === 0 || i === pts.length - 1 || i % Math.max(1, Math.floor(pts.length / 5)) === 0)
      ? `<text x="${(padL + i * stepX).toFixed(1)}" y="${h1 - 8}" text-anchor="middle" font-size="11" fill="#5c6a7c">${esc(p.label)}</text>`
      : "").join("");
    const dots1 = pts.map((p, i) => {
      const cx = (padL + i * stepX).toFixed(1);
      return `
        <circle class="chart-node" cx="${cx}" cy="${yMap(p.revenue_usd).toFixed(1)}" r="3.5" fill="#15803d"><title>${esc(p.date_pt)} PT · 营收 $${p.revenue_usd} · 花费 $${p.spend_usd} · ROI ${p.net_roi}x</title></circle>
        <circle class="chart-node" cx="${cx}" cy="${yMap(p.spend_usd).toFixed(1)}" r="3.2" fill="#2563eb"><title>${esc(p.date_pt)} PT · 花费 $${p.spend_usd}</title></circle>
      `;
    }).join("");

    // Chart 2 SVG: Horizontal Bars Site/Buyer CPA vs Breakeven
    const sitesCpa = c.chart2_site_cpa || [];
    const maxCpa = Math.max(c.breakeven_us_usd * 1.4, ...sitesCpa.map(s => s.actual_cpa_usd || 0), 150);
    const rowH = 30, h2 = Math.max(140, sitesCpa.length * rowH + 38), w2 = 520, lblW = 148, barMaxW = w2 - lblW - 56;
    const beX = lblW + (c.breakeven_us_usd / maxCpa) * barMaxW;
    const bars2 = sitesCpa.map((s, idx) => {
      const y = 26 + idx * rowH;
      const val = s.actual_cpa_usd || 0;
      const bw = val > 0 ? Math.max(6, (val / maxCpa) * barMaxW) : 4;
      const col = val === 0 ? "#cbd5e1" : (s.beat_breakeven ? "#16a34a" : "#dc2626");
      const evId = registerEvidence(s.evidence_trace);
      return `
        <g class="chart-node" data-evid="${evId}">
          <text x="${lblW - 8}" y="${y + 13}" text-anchor="end" font-size="11" fill="#17212f">${esc(s.label.slice(0, 16))}</text>
          <rect x="${lblW}" y="${y + 2}" width="${bw.toFixed(1)}" height="16" rx="4" fill="${col}"><title>${esc(s.label)} · 花费 $${s.spend_usd} · ${s.paid_orders}单 · 单均 ${val ? "$" + val : "暂无"} (点击查看依据)</title></rect>
          <text x="${(lblW + bw + 6).toFixed(1)}" y="${y + 14}" font-size="11" fill="#17212f">${val ? "$" + val : "0单($" + s.spend_usd + ")"}</text>
        </g>
      `;
    }).join("");

    // Chart 3: Global 5-Step Funnel Waterfall
    const fSteps = c.chart3_funnel_waterfall || [];
    const maxF = Math.max(1, fSteps[0]?.count || 1);
    const hasGlobalClicks = Number(fSteps[1]?.count || 0) > 0;
    const funnelHtml = fSteps.map((st, idx) => {
      const cntNum = st.count != null ? Number(st.count) : 0;
      const pctBar = cntNum <= 0 ? 0 : (idx === 0 ? 100 : Math.max(6, Math.min(100, Math.round(Math.log10(cntNum + 1) / Math.log10(maxF + 1) * 100))));
      const warn = cntNum > 0 && st.rate_from_prev_pct != null && ((idx === 2 && st.rate_from_prev_pct < 60) || (idx === 3 && st.rate_from_prev_pct < 5));
      const rateSuffix = idx > 0
        ? (st.rate_from_prev_pct != null
            ? `（上步转化 ${st.rate_from_prev_pct}%）`
            : (hasGlobalClicks ? "（未绑探针·老站基线）" : "（暂无数据）"))
        : "";
      return `
        <div class="funnel-row">
          <div class="row-between small">
            <span>${esc(st.stage)}</span>
            <span class="num"><strong>${cntNum.toLocaleString()}</strong> ${esc(rateSuffix)}</span>
          </div>
          <div class="funnel-track"><div class="funnel-fill ${warn ? "warn" : ""}" style="width:${pctBar}%;"></div></div>
        </div>
      `;
    }).join("");

    // Chart 4 SVG: 4-Quadrant SKU Bubble Chart (Demand Score x Unit Net Profit)
    const skusB = c.chart4_sku_quadrant || [];
    const maxProf = Math.max(120, ...skusB.map(b => b.unit_net_profit_usd || 0));
    const w4 = 520, h4 = 210, pL4 = 42, pB4 = 28, pT4 = 16, pR4 = 18;
    const x4 = d => pL4 + (Math.min(100, Math.max(0, d)) / 100) * (w4 - pL4 - pR4);
    const y4 = pr => pT4 + (1 - Math.max(0, pr) / maxProf) * (h4 - pT4 - pB4);
    const bubbles4 = skusB.map(b => {
      const cx = x4(b.demand_score).toFixed(1);
      const cy = y4(b.unit_net_profit_usd).toFixed(1);
      const r = Math.max(7, Math.min(20, 7 + b.paid_qty * 2.2));
      const fill = b.low_margin_warning ? "#f59e0b" : (b.demand_score >= 60 ? "#2563eb" : "#64748b");
      const evId = registerEvidence(b.evidence_trace);
      return `
        <g class="chart-node" data-evid="${evId}">
          <circle cx="${cx}" cy="${cy}" r="${r}" fill="${fill}" fill-opacity="0.72" stroke="#fff" stroke-width="1.5">
            <title>${esc(b.sku_code)} (${esc(b.name_cn)}) · 需求分 ${b.demand_score} · 单盒净利 $${b.unit_net_profit_usd} (${b.net_margin_pct}%) · 点击查看依据</title>
          </circle>
          <text x="${cx}" y="${Number(cy) + 3}" text-anchor="middle" font-size="9.5" font-weight="600" fill="#fff">${esc(b.sku_code)}</text>
        </g>
      `;
    }).join("");

    // Chart 5: Team Active Creatives Spend vs Output Concentration (Single Horse-Race Engine Verdict)
    const crs5 = c.chart5_creative_concentration || [];
    const maxSp5 = Math.max(50, ...crs5.map(x => x.spend_usd || 0));
    const bars5 = crs5.slice(0, 8).map(it => {
      const pct = Math.max(5, Math.round((it.spend_usd / maxSp5) * 100));
      const evId = registerEvidence(it.evidence_trace);
      const pill = it.verdict_color === "ok" ? "pill-ok" : (it.verdict_color === "err" ? "pill-err" : "pill-tag");
      const cpqiStr = it.cpqi_usd != null ? `CPQI $${it.cpqi_usd}` : "0意向";
      return `
        <div class="row-between" style="gap:10px; cursor:pointer;" data-evid="${evId}">
          <div style="min-width:140px;" class="small"><strong>${esc(it.global_cr_id)}</strong> <span class="muted">(${esc(it.buyer_code)})</span></div>
          <div style="flex:1;" class="funnel-track"><div class="funnel-fill ${it.verdict_color === "err" ? "warn" : ""}" style="width:${pct}%;"></div></div>
          <div class="small num" style="min-width:255px; text-align:right;">$${it.spend_usd.toFixed(0)} · ${esc(cpqiStr)} · <span class="${pill}">${esc(it.verdict_badge_cn || `${it.paid_orders}单 / ${it.checkout_users}结账`)}</span></div>
        </div>
      `;
    }).join("");

    const mustDoHtml = (c.top3_must_do || []).length ? `
      <div class="proposal-box">
        <div class="row-between">
          <span class="sub-title">⚡ 今日全盘必办 ${c.top3_must_do.length} 件事（赛马单引擎统一裁决 · 与站会/投手作战台 100% 同源）</span>
          <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-admin-jump="creatives_sku">进入双榜赛马作战台 →</button>
        </div>
        <div class="grid-3">
          ${c.top3_must_do.map(m => {
            const pCls = m.action_code === "STOP_NOW" ? "pill-err" : (m.action_code === "SCALE_UP" ? "pill-ok" : "pill-warn");
            const jumpTab = m.nav_target === "review_hub" ? "review_rules" : (m.nav_target === "creative_perf" ? "creatives_sku" : (m.target_tab || "creatives_sku"));
            return `
              <div class="recessed-box small" style="display:flex; flex-direction:column; gap:6px;">
                <div class="row-between">
                  <span class="${pCls}">${esc(m.verdict_badge_cn || m.verdict_code)}</span>
                  <span class="mono muted">${esc(m.buyer_name || "")} · ${esc(m.site_name || "")}${m.ad_account_id ? " · " + esc(m.ad_account_id) : ""}</span>
                </div>
                <div><strong>${esc(m.ad_name || m.global_cr_id)}</strong></div>
                <div class="muted">${esc(m.reason_cn || "")}</div>
                <div class="chip-row" style="margin-top:auto;">
                  <button type="button" class="lumi-btn lumi-btn--small" data-admin-jump="${esc(jumpTab)}">${esc(m.action_label_cn || "去处理 →")}</button>
                  ${m.ad_account_id ? `<button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" data-mark-acct-dead="${esc(m.ad_account_id)}" data-site-id="${esc(m.site_id || "")}">标记该户已封/停用</button>` : ""}
                </div>
              </div>
            `;
          }).join("")}
        </div>
      </div>
    ` : "";
    const adminResurrectHtml = renderDeadAccountResurrectionsHtml(c.dead_account_resurrections || [], true);

    main.innerHTML = `
      <div class="row-between">
        <div>
          <h2 class="section-title">全盘数据总览</h2>
          <div class="small muted">${esc(c.window_pt)} · 点击图表可看源数据</div>
        </div>
        <div class="lumi-segmented-group">
          ${[7, 14, 30].map(d => `<button type="button" class="lumi-segmented-btn ${STATE.adminChartDays === d ? "is-active" : ""}" data-chart-days="${d}">近 ${d} 天</button>`).join("")}
        </div>
      </div>

      ${mustDoHtml}
      ${adminResurrectHtml}

      <div class="kpi-grid">
        <div class="summary-card">
          <div class="kpi-label">全盘站内 + 私域总实收</div>
          <div class="kpi-num">$${Number(roi.total_paid_usd || 0).toLocaleString()}</div>
          <div class="kpi-sub">实付 ${roi.paid_orders_cnt || 0} 单（站内 $${roi.store_paid_usd || 0} + 私域 $${roi.wa_paid_usd || 0}）</div>
        </div>
        <div class="summary-card">
          <div class="kpi-label">全盘真实总消耗（含封户/点位）</div>
          <div class="kpi-num">$${Number(roi.true_full_ad_burn_usd || 0).toLocaleString()}</div>
          <div class="kpi-sub">活跃导表花费 $${roi.active_csv_spend_usd || 0} · 死户未导出 $${roi.unexported_dead_burn_usd || 0}</div>
        </div>
        <div class="summary-card">
          <div class="kpi-label">真实全盘 ROI（对比参考 4.0x）</div>
          <div class="kpi-num">${roi.true_global_roi ? roi.true_global_roi + "x" : "计算中"}</div>
          <div class="kpi-sub">仅活跃户表面 ROI：${roi.partial_active_roi ? roi.partial_active_roi + "x" : "-"}</div>
        </div>
        <div class="summary-card">
          <div class="kpi-label">全盘预估账面净利润</div>
          <div class="kpi-num" style="color:${(roi.net_desk_profit_usd || 0) >= 0 ? "var(--positive)" : "var(--error)"};">$${Number(roi.net_desk_profit_usd || 0).toLocaleString()}</div>
          <div class="kpi-sub">美区参考保本线 $${c.breakeven_us_usd} / 单 · 活跃户 ${roi.active_accounts_cnt || 0} 个</div>
        </div>
      </div>

      <div class="grid-2">
        <div class="stage-box">
          <div class="row-between">
            <span class="sub-title">图 1：每日广告总花费 vs 实际总营收（按美西 PT 日对齐）</span>
            <span class="small muted"><span style="color:#15803d;">● 营收</span> &nbsp; <span style="color:#2563eb;">● 花费</span></span>
          </div>
          <svg class="svg-chart" viewBox="0 0 ${w1} ${h1}">
            <line x1="${padL}" y1="${h1 - padB}" x2="${w1 - padR}" y2="${h1 - padB}" stroke="#dce4ee"/>
            <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${h1 - padB}" stroke="#dce4ee"/>
            <text x="${padL - 6}" y="${padT + 8}" text-anchor="end" font-size="10" fill="#5c6a7c">$${Math.round(maxVal)}</text>
            <text x="${padL - 6}" y="${h1 - padB}" text-anchor="end" font-size="10" fill="#5c6a7c">$0</text>
            <polyline fill="none" stroke="#15803d" stroke-width="2.2" points="${revLine}"/>
            <polyline fill="none" stroke="#2563eb" stroke-width="2" stroke-dasharray="4 2" points="${spLine}"/>
            ${dots1}
            ${xTicks1}
          </svg>
        </div>

        <div class="stage-box">
          <div class="row-between">
            <span class="sub-title">图 2：各站点 / 投手单均付款成本 vs 保本线（$${c.breakeven_us_usd}）</span>
            <span class="pill-tag">点击柱条看明细</span>
          </div>
          <svg class="svg-chart" viewBox="0 0 ${w2} ${h2}">
            <line x1="${beX.toFixed(1)}" y1="14" x2="${beX.toFixed(1)}" y2="${h2 - 14}" stroke="#dc2626" stroke-width="1.4" stroke-dasharray="4 4"/>
            <text x="${beX.toFixed(1)}" y="11" text-anchor="middle" font-size="10.5" fill="#dc2626">保本线 $${c.breakeven_us_usd}</text>
            ${bars2}
          </svg>
        </div>
      </div>

      <div class="grid-2">
        <div class="stage-box">
          <div class="row-between">
            <span class="sub-title">图 3：全盘五步转化漏斗与流失卡点</span>
            <span class="small muted">展示 → 点击 → 进站 → 结账/询盘 → 实付</span>
          </div>
          <div class="funnel-list">${funnelHtml}</div>
        </div>

        <div class="stage-box">
          <div class="row-between">
            <span class="sub-title">图 4：在售商品「市场需求热度 × 单盒净利」四象限</span>
            <span class="small muted">横轴=需求分 · 纵轴=净利($) · 橙=低毛利预警</span>
          </div>
          <svg class="svg-chart" viewBox="0 0 ${w4} ${h4}">
            <line x1="${pL4}" y1="${h4 - pB4}" x2="${w4 - pR4}" y2="${h4 - pB4}" stroke="#dce4ee"/>
            <line x1="${pL4}" y1="${pT4}" x2="${pL4}" y2="${h4 - pB4}" stroke="#dce4ee"/>
            <line x1="${x4(50)}" y1="${pT4}" x2="${x4(50)}" y2="${h4 - pB4}" stroke="#cbd5e1" stroke-dasharray="3 3"/>
            <line x1="${pL4}" y1="${y4(maxProf * 0.45)}" x2="${w4 - pR4}" y2="${y4(maxProf * 0.45)}" stroke="#cbd5e1" stroke-dasharray="3 3"/>
            <text x="${w4 - pR4}" y="${pT4 + 10}" text-anchor="end" font-size="10" fill="#15803d">高需求 × 高净利（必推主力区）</text>
            <text x="${w4 / 2}" y="${h4 - 6}" text-anchor="middle" font-size="10.5" fill="#5c6a7c">市场需求综合分 (0–100)</text>
            ${bubbles4}
          </svg>
        </div>
      </div>

      <div class="stage-box">
        <div class="row-between">
          <span class="sub-title">图 5：全队在跑素材花费与产出集中度分布（点击任意行看数据依据）</span>
          <span class="small muted">避免预算过度集中在无结账素材上</span>
        </div>
        <div class="cards-grid-2" style="gap:10px 18px;">${bars5 || '<div class="muted small">暂无在跑素材记录</div>'}</div>
      </div>
    `;

    main.querySelectorAll("[data-chart-days]").forEach(btn => {
      btn.addEventListener("click", async () => {
        STATE.adminChartDays = Number(btn.dataset.chartDays);
        STATE.adminCharts = await api(`/api/admin/overview-charts?days=${STATE.adminChartDays}`);
        renderAdminOverview();
      });
    });
    main.querySelectorAll("[data-admin-jump]").forEach(btn => {
      btn.addEventListener("click", () => switchTab(btn.dataset.adminJump));
    });
    bindMarkAccountDeadButtons(main);
    bindEvidenceClicks(main);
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
            STATE.cockpit = await api(`/api/me/cockpit?range=${STATE.cockpitRange || "7d_pt"}${q}`);
          }
          if (STATE.user?.role === "ADMIN" && STATE.activeTab === "overview") {
            STATE.adminCharts = await api(`/api/admin/overview-charts?days=${STATE.adminChartDays || 14}`);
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
  function renderBuyerCockpit() {
    const main = document.getElementById("app-main");
    const cp = STATE.cockpit;
    if (!cp) return;
    const h = cp.header;
    const sitesStr = (h.sites || []).map(s => s.site_display_name).join(" / ") || "暂未绑定站点";

    // SVG Trend Chart (CPA vs Breakeven Line)
    const pts = cp.cpa_trend.points || [];
    const be = cp.cpa_trend.breakeven_cpa_usd || 117;
    const maxY = Math.max(be * 1.35, ...pts.map(p => p.cpa_usd || 0), 140);
    const w = 360, ht = 142, xL = 34, xR = 344, yT = 18, yB = 114;
    const yPos = v => yT + (yB - yT) * (1 - Math.min(maxY, v) / maxY);
    const beY = yPos(be).toFixed(1);
    const dx = pts.length > 1 ? (xR - xL) / (pts.length - 1) : 1;
    const validPts = pts.map((p, i) => ({ ...p, x: xL + i * dx, y: p.cpa_usd != null ? yPos(p.cpa_usd) : null }));
    const poly = validPts.filter(p => p.y != null).map(p => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
    const dots = validPts.map(p => {
      if (p.y == null) {
        return `<circle cx="${p.x.toFixed(1)}" cy="${yB - 4}" r="2.5" fill="#cbd5e1"><title>${esc(p.date_pt)} PT · 花费 $${p.spend_usd} · 0 实付单</title></circle>`;
      }
      const col = p.status === "above_be" ? "#dc2626" : "#15803d";
      return `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4" fill="${col}"><title>${esc(p.date_pt)} PT · 花费 $${p.spend_usd} · ${p.paid_orders}单 · 单均 $${p.cpa_usd}</title></circle>`;
    }).join("");
    const xLbls = validPts.filter((_, i) => i === 0 || i === validPts.length - 1 || i === Math.floor(validPts.length / 2))
      .map(p => `<text x="${p.x.toFixed(1)}" y="131" text-anchor="middle" font-size="11" fill="#5c6a7c">${esc(p.label)}${p.cpa_usd != null ? ` ($${Math.round(p.cpa_usd)})` : ""}</text>`).join("");

    // 4-step Funnel Bars
    const funnelHtml = (cp.four_step_funnel || []).map(f => `
      <div class="funnel-row">
        <div class="row-between small">
          <span style="${f.is_weakest ? "color:var(--error);font-weight:600;" : ""}">${esc(f.title_cn)}${f.is_weakest ? "（这里掉人最多）" : ""}</span>
          <span class="num" style="${f.is_weakest ? "color:var(--error);" : ""}">${f.count != null ? `${f.count} ${esc(f.unit_cn)}（${esc(f.rate_label_cn)}）` : esc(f.rate_label_cn || "老网站暂未统计")}</span>
        </div>
        <div class="funnel-track"><div class="funnel-fill ${f.is_weakest ? "warn" : ""}" style="width:${f.bar_pct}%;"></div></div>
      </div>
    `).join("");

    // Bottom 4-subtab body
    let subBody = "";
    if (STATE.cockpitSubtab === "actions") {
      const rows = (cp.active_campaign_actions || []).map(a => {
        const visitSub = a.clean_visit_rate_pct == null ? "老网站暂未统计" : `打开率 ${a.clean_visit_rate_pct}%`;
        return `
        <tr>
          <td><input type="checkbox" class="chk-review-ad" value="${esc(a.ad_id)}" ${STATE.selectedAdsForReview.has(a.ad_id) ? "checked" : ""}></td>
          <td class="mono small">
            <div>${esc(a.ad_account_id || "-")}</div>
            ${a.ad_account_id && a.ad_account_id !== "-" ? `<button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" style="padding:2px 6px; font-size:11px; margin-top:3px;" data-mark-acct-dead="${esc(a.ad_account_id)}" data-site-id="${esc(a.site_id || "")}">标为已封户</button>` : ""}
          </td>
          <td>
            <div><strong>${esc(a.ad_name)}</strong> ${a.is_legacy_plus8 ? '<span class="pill-warn">旧时区户</span>' : ""}</div>
            <div class="small muted">${esc(a.global_cr_id || "未领专属链接")} · ${esc(a.country_code)} · ${esc(visitSub)}</div>
          </td>
          <td class="mono">$${a.spend_usd.toFixed(1)} / ${a.checkout_users}人 / ${a.paid_orders}单</td>
          <td><span class="pill-${a.pill_style}">${esc(a.action_label_cn)}</span></td>
          <td class="small">${esc(a.reason_cn)}</td>
          <td>${evidenceBtnHtml(a.evidence_trace)}</td>
        </tr>
      `;
      }).join("");
      const cockpitResurrectHtml = renderDeadAccountResurrectionsHtml(cp.dead_account_resurrections || [], false);
      subBody = `
        <div class="row-between" style="margin-bottom:8px;">
          <span class="small muted">这里只显示正在跑的广告（已封号的自动隐藏）；勾选后可带去【复盘】提问</span>
          <button type="button" id="btn-send-selected-review" class="lumi-btn lumi-btn--tonal lumi-btn--small">带选中项去复盘 →</button>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th style="width:30px;"></th><th>广告账户</th><th>广告名称</th><th>花费 / 结账 / 成交</th><th>建议操作</th><th>原因</th><th>明细</th></tr></thead>
            <tbody>${rows || '<tr><td colspan="7" class="muted">当前没有需要处理的在跑广告</td></tr>'}</tbody>
          </table>
        </div>
        ${cockpitResurrectHtml}
      `;
    } else {
      const typeMap = { daily: "DAILY", weekly: "WEEKLY", monthly: "MONTHLY" };
      const rtype = typeMap[STATE.cockpitSubtab] || "DAILY";
      const list = (cp.periodic_reports || {})[STATE.cockpitSubtab] || [];
      const idx = Math.min(STATE.cockpitReportIdx || 0, Math.max(0, list.length - 1));
      const latest = list[idx];
      if (!latest) {
        subBody = `
          <div class="recessed-box small muted">系统正按 UTC-8 结算周期自动归档中，稍后刷新即可查看。</div>
        `;
      } else {
        const acts = latest.action_commitments || [];
        const actsHtml = acts.length ? `
          <div style="margin-top:8px; display:flex; flex-direction:column; gap:6px;">
            <div class="small" style="font-weight:600;">待办承诺打卡（死户封停自动豁免，不计入周报扣分）：</div>
            ${acts.map((a, aIdx) => {
              const isExempt = String(a.resolution_status || "").toUpperCase() === "EXEMPT_ASSET_DEAD";
              if (isExempt) {
                return `
                  <div class="small muted" style="display:flex; align-items:center; gap:8px;">
                    <span class="pill-muted">⚪ 已豁免考核</span>
                    <span style="text-decoration:line-through;">${esc(a.text)}</span>
                    <span class="muted">（${esc(a.exempt_reason || "账户已封停/归档，自动豁免执行考核")}）</span>
                  </div>
                `;
              }
              return `
                <label style="display:flex; align-items:center; gap:8px; cursor:pointer; font-size:13px;">
                  <input type="checkbox" data-rpt-id="${esc(latest.report_id)}" data-act-idx="${aIdx}" ${a.done ? "checked" : ""}>
                  <span style="${a.done ? "text-decoration:line-through;color:var(--on-surface-variant);" : ""}">${esc(a.text)}</span>
                </label>
              `;
            }).join("")}
          </div>
        ` : "";
        const badgeText = rtype === "WEEKLY"
          ? `待办兑现率 ${latest.fulfillment_rate != null ? Math.round(latest.fulfillment_rate * 100) + "%" : "统计中"}${latest.sql_truth?.delayed_backfill_orders > 0 ? ` · 延迟回填 +${latest.sql_truth.delayed_backfill_orders} 单` : ""}`
          : (rtype === "MONTHLY" ? (latest.digest?.monthly_grade || "自动月度归档") : "自动日切归档");
        const periodSelHtml = list.length > 1 ? `
          <select id="sel-rpt-history" class="input" style="width:auto; padding:3px 8px; font-size:12px;">
            ${list.map((item, i) => `<option value="${i}" ${i === idx ? "selected" : ""}>${esc(item.period_key)}</option>`).join("")}
          </select>
        ` : "";
        subBody = `
          <div class="recessed-box">
            <div class="row-between">
              <span class="sub-title">${esc(latest.title_cn)}</span>
              <div class="chip-row">
                ${periodSelHtml}
                <span class="pill-ok">${esc(badgeText)}</span>
                ${evidenceBtnHtml(latest.evidence_trace)}
              </div>
            </div>
            <div style="font-size:13px; line-height:1.65;">${renderSimpleMd(latest.markdown_body)}</div>
            ${actsHtml}
          </div>
        `;
      }
    }

    main.innerHTML = `
      <div class="row-between">
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
          <div>
            <h2 class="section-title" style="margin:0;">个人看板 · ${esc(h.display_name)}</h2>
            <div class="small muted">${esc(sitesStr)} · 每单广告费不超过 $${Math.round(h.breakeven_cpa_usd)} 就赚钱</div>
          </div>
          ${STATE.user.show_onboarding_banner && !STATE.previewUserId ? `
            <button type="button" id="btn-banner-guide" class="lumi-btn lumi-btn--tonal lumi-btn--small">📖 3 分钟新手指南</button>
          ` : ""}
        </div>
        <div class="chip-row">
          ${[["7d_pt", "近 7 天"], ["today_pt", "今天"], ["month_pt", "本月"]].map(([k, lbl]) => `
            <button type="button" class="lumi-chip ${STATE.cockpitRange === k ? "is-active" : ""}" data-cp-range="${k}">${lbl}</button>
          `).join("")}
        </div>
      </div>

      <div class="kpi-grid">
        ${(cp.kpis || []).map(k => `
          <div class="summary-card">
            <div class="kpi-label">${esc(k.label)}</div>
            <div class="kpi-num">${esc(k.value)}</div>
            <div class="kpi-sub">${esc(k.sub_text)}</div>
          </div>
        `).join("")}
      </div>

      <div class="bento-main-side">
        <div class="stage-box">
          <div class="row-between">
            <div class="chip-row">
              <button type="button" class="lumi-chip ${STATE.cockpitSubtab === "actions" ? "is-active" : ""}" data-subtab="actions">在跑广告建议 (${(cp.active_campaign_actions || []).length})</button>
              <button type="button" class="lumi-chip ${STATE.cockpitSubtab === "daily" ? "is-active" : ""}" data-subtab="daily">每日总结</button>
              <button type="button" class="lumi-chip ${STATE.cockpitSubtab === "weekly" ? "is-active" : ""}" data-subtab="weekly">每周总结</button>
              <button type="button" class="lumi-chip ${STATE.cockpitSubtab === "monthly" ? "is-active" : ""}" data-subtab="monthly">每月总结</button>
            </div>
            <span class="small muted">每天下午 4 点自动更新昨日数据</span>
          </div>
          <div>${subBody}</div>
        </div>

        <div class="bento-stack">
          <div class="stage-box">
            <div class="row-between">
              <span class="sub-title">近 ${pts.length} 天每单广告费 vs 保本线 ($${Math.round(be)})</span>
              <span class="pill-ok">${cp.cpa_trend.streak_below_breakeven_days > 0 ? `连续 ${cp.cpa_trend.streak_below_breakeven_days} 天盈利` : "按天统计"}</span>
            </div>
            <svg class="svg-chart" viewBox="0 0 ${w} ${ht}">
              <line x1="${xL}" y1="${beY}" x2="${xR}" y2="${beY}" stroke="#dc2626" stroke-width="1.2" stroke-dasharray="4 4"/>
              <text x="${xR - 2}" y="${Number(beY) - 5}" text-anchor="end" font-size="11" fill="#dc2626">保本线 $${be}</text>
              <line x1="${xL}" y1="${yB}" x2="${xR}" y2="${yB}" stroke="#dce4ee"/>
              ${poly ? `<polyline points="${poly}" fill="none" stroke="#2563eb" stroke-width="2.2"/>` : ""}
              ${dots}
              ${xLbls}
            </svg>
          </div>

          <div class="stage-box">
            <span class="sub-title">客户转化四步体检（看哪一步掉人最多）</span>
            <div class="funnel-list">${funnelHtml}</div>
          </div>
        </div>
      </div>
    `;

    const bg = document.getElementById("btn-banner-guide");
    if (bg) bg.addEventListener("click", openOnboardingDrawer);

    main.querySelectorAll("[data-cp-range]").forEach(btn => {
      btn.addEventListener("click", async () => {
        STATE.cockpitRange = btn.dataset.cpRange;
        const q = STATE.previewUserId ? `&preview_user_id=${encodeURIComponent(STATE.previewUserId)}` : "";
        STATE.cockpit = await api(`/api/me/cockpit?range=${STATE.cockpitRange}${q}`);
        renderBuyerCockpit();
      });
    });
    main.querySelectorAll("[data-subtab]").forEach(btn => {
      btn.addEventListener("click", () => {
        STATE.cockpitSubtab = btn.dataset.subtab;
        STATE.cockpitReportIdx = 0;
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
    main.querySelectorAll("[data-gen-rpt]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const rptName = btn.dataset.genRpt === "MONTHLY" ? "月报" : (btn.dataset.genRpt === "WEEKLY" ? "周报" : "日报");
        try {
          await withAiLoading(btn, {
            label: `AI 生成${rptName}中`,
            stages: [
              `正在汇总 SQL 实盘准账与历史待办兑现率…`,
              `Gemini 正在后台撰写${rptName}归因诊断与改进清单…`,
              `正在落盘归档并刷新个人看板…`,
            ],
          }, async () => {
            const tabAtStart = STATE.activeTab;
            await callAiAsync("/api/reports/generate", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ user_id: h.user_id, report_type: btn.dataset.genRpt }),
            }, `生成${rptName}`);
            toast(`✅ AI ${rptName}已按最新准账后台生成完成`);
            const q = STATE.previewUserId ? `&preview_user_id=${encodeURIComponent(STATE.previewUserId)}` : "";
            STATE.cockpit = await api(`/api/me/cockpit?range=${STATE.cockpitRange}${q}`);
            if (STATE.activeTab === tabAtStart) renderBuyerCockpit();
          });
        } catch (err) { toast(err.message); }
      });
    });
    main.querySelectorAll("[data-rpt-id]").forEach(chk => {
      chk.addEventListener("change", async () => {
        try {
          await api(`/api/reports/${chk.dataset.rptId}/check-action`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action_index: Number(chk.dataset.actIdx), done: chk.checked }),
          });
          toast("待办打卡状态已保存");
          const q = STATE.previewUserId ? `&preview_user_id=${encodeURIComponent(STATE.previewUserId)}` : "";
          STATE.cockpit = await api(`/api/me/cockpit?range=${STATE.cockpitRange}${q}`);
          renderBuyerCockpit();
        } catch (err) { toast(err.message); }
      });
    });
    main.querySelectorAll("[data-go-tab]").forEach(btn => {
      btn.addEventListener("click", () => switchTab(btn.dataset.goTab));
    });
    main.querySelectorAll("[data-copy-txt]").forEach(btn => {
      btn.addEventListener("click", () => copyText(btn.dataset.copyTxt, btn));
    });
    bindBattlePlanRegenButtons(main);
    bindMarkAccountDeadButtons(main);
    const defaultCockpitSid = STATE.wb?.selected_site_id || STATE.wb?.sites?.[0]?.site_id || "";
    bindPrescriptionAndVocEvents(main, defaultCockpitSid, () => renderBuyerCockpit());
    bindEvidenceClicks(main);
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
    const r = STATE.csvReceipt;
    const selectedUploadSiteId = (STATE.csvUploadSiteId && sites.some(s => s.site_id === STATE.csvUploadSiteId))
      ? STATE.csvUploadSiteId
      : ((sites[0] && sites[0].site_id) || "");
    const selSiteObj = sites.find(s => s.site_id === selectedUploadSiteId) || {};
    const defaultAttrMode = String(selSiteObj.site_status || "").toUpperCase() === "RETIRED_LEGACY" ? "LEGACY_UNBOUND" : "BOUND_VERIFIED";

    const renderAcctOpts = sid => {
      const list = allAccountsFull.filter(a => a.site_id === sid);
      return `<option value="">自动按表内/文件名识别${list.length ? `（本站已登记 ${list.length} 个账户）` : ""}</option>` +
        list.map(a => `<option value="${esc(a.ad_account_id)}" data-operable="${a.account_is_operable === false ? "0" : "1"}">${esc(a.ad_account_id)} · ${esc(a.account_status_cn || a.account_status || "ACTIVE")} (${esc(a.account_timezone || "UTC-8")})</option>`).join("");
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

      return `
        <div class="stage-box" style="gap:12px;">
          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
              <h2 class="section-title" style="margin:0;">📊 ${esc(bp.site_display_name)} · 今日预算与建组</h2>
              <span class="${isLiveAiPlan ? "pill-ok" : "pill-tag"}">今日方案</span>
            </div>
            <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-regen-battle-plan="${esc(bp.site_id)}">🔄 重新生成</button>
          </div>

          <div class="row-between" style="flex-wrap:wrap; gap:8px;">
            <div class="chip-row small" style="flex-wrap:wrap; gap:6px;">
              <span class="pill-warn">今日共投 <strong>$${bp.recommended_total_usd}</strong>（上限 $${bp.daily_budget_cap_usd}）</span>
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
                            <strong class="mono" style="word-break:break-all;">${esc(row.adset_standard_name)}</strong>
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
          ` : ""}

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
                        <td class="mono small">
                          <div>${esc(x.ad_account_id || "-")}</div>
                          ${x.ad_account_id ? `<button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" style="padding:2px 6px; font-size:11px; margin-top:3px;" data-mark-acct-dead="${esc(x.ad_account_id)}" data-site-id="${esc(bp.site_id)}">标为封户</button>` : ""}
                        </td>
                        <td><strong>${esc(x.ad_name)}</strong>${x.global_cr_id ? ` <span class="muted mono">(${esc(x.global_cr_id)})</span>` : ""}</td>
                        <td class="mono">$${Number(x.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">花钱不出单，关掉省预算</td>
                      </tr>
                    `).join("")}
                    ${scaleList.map(w => `
                      <tr>
                        <td><span class="pill-ok">🚀 表现好·稳跑</span></td>
                        <td class="mono small">
                          <div>${esc(w.ad_account_id || "-")}</div>
                          ${w.ad_account_id ? `<button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" style="padding:2px 6px; font-size:11px; margin-top:3px;" data-mark-acct-dead="${esc(w.ad_account_id)}" data-site-id="${esc(bp.site_id)}">标为封户</button>` : ""}
                        </td>
                        <td><strong>${esc(w.global_cr_id)}</strong></td>
                        <td class="mono">$${Number(w.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">${w.paid_orders_cnt > 0 ? `已成交 ${w.paid_orders_cnt} 单（每单 $${w.realized_cpa_usd ?? "-"}）` : `进站意向良好`} · 主力预算 <strong>$${bp.main_cbo_70pct_usd}/天</strong></td>
                      </tr>
                    `).join("")}
                    ${overCapList.map(c => `
                      <tr>
                        <td><span class="pill-warn">⚠️ 成本偏贵</span></td>
                        <td class="mono small">
                          <div>${esc(c.ad_account_id || "-")}</div>
                          ${c.ad_account_id ? `<button type="button" class="lumi-btn lumi-btn--danger lumi-btn--small" style="padding:2px 6px; font-size:11px; margin-top:3px;" data-mark-acct-dead="${esc(c.ad_account_id)}" data-site-id="${esc(bp.site_id)}">标为封户</button>` : ""}
                        </td>
                        <td><strong>${esc(c.global_cr_id)}</strong></td>
                        <td class="mono">$${Number(c.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">每单超保本线，先降预算别加钱</td>
                      </tr>
                    `).join("")}
                    ${holdTechList.map(h => `
                      <tr>
                        <td><span class="pill-warn">⚡ 先查网页</span></td>
                        <td class="mono small">${esc(h.ad_account_id || "-")}</td>
                        <td><strong>${esc(h.ad_name)}</strong></td>
                        <td class="mono">$${Number(h.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">网页打开率仅 ${h.clean_visit_rate_pct}%，先找技术看测速</td>
                      </tr>
                    `).join("")}
                    ${protectedList.map(p => `
                      <tr>
                        <td><span class="pill-tag">🛡️ 刚上新·别动</span></td>
                        <td class="mono small">${esc(p.ad_account_id || "-")}</td>
                        <td><strong>${esc(p.global_cr_id)}</strong></td>
                        <td class="mono">$${Number(p.spend_usd || 0).toFixed(2)}</td>
                        <td class="small">刚跑不满 2 天，耐心等数据稳定</td>
                      </tr>
                    `).join("")}
                    ${unboundList.slice(0, 5).map(u => `
                      <tr>
                        <td><span class="pill-muted">🔗 补领编号</span></td>
                        <td class="mono small">${esc(u.ad_account_id || "-")}</td>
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
                <label>选择从 Facebook 导出的表格（CSV / Excel）*</label>
                <input class="input" type="file" name="file" id="inp-task-csv-file" accept=".csv,.xlsx,.tsv" required>
              </div>
              <button type="submit" class="lumi-btn lumi-btn--accent" style="justify-content:center; height:38px;">上传并更新今日方案</button>

              <details class="small">
                <summary style="cursor:pointer; color:var(--on-surface-variant); font-weight:500;">⚙️ 高级选项（默认不用改）</summary>
                <div class="task-csv-grid" style="margin-top:8px;">
                  <div class="field">
                    <label>指定广告户（可选）</label>
                    <select class="input" name="ad_account_id" id="sel-task-ad-account-id">${renderAcctOpts(selectedUploadSiteId)}</select>
                  </div>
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
                ${allAccountsFull.length ? `
                  <div class="recessed-box" style="gap:6px;">
                    <div class="row-between" style="flex-wrap:wrap; gap:6px;">
                      <strong>批量归档已停用/封禁账户</strong>
                      <div class="chip-row">
                        <label><input type="checkbox" id="chk-buyer-batch-legacy" checked> 标为老站记录</label>
                        <button type="button" id="btn-buyer-batch-archive" class="lumi-btn lumi-btn--danger lumi-btn--small">批量归档</button>
                      </div>
                    </div>
                    <div class="chip-row">
                      ${allAccountsFull.map(a => `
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

            ${r ? `
              <div class="proposal-box small" style="margin-top:2px; padding:8px 10px;">
                <div class="row-between">
                  <strong>✅ 上传成功：导入 ${r.inserted_rows} 条广告数据</strong>
                  <span class="pill-ok">匹配 ${r.matched_creatives_count} 张图</span>
                </div>
              </div>
            ` : ""}
          </div>

          ${renderVocGoldmineHtml(selectedUploadSiteId)}
        </div>
      </div>

      ${renderPrescriptionCardsHtml(selectedUploadSiteId)}
    `;

    document.getElementById("sel-task-site-id")?.addEventListener("change", e => {
      STATE.csvUploadSiteId = e.target.value;
      const acctSel = document.getElementById("sel-task-ad-account-id");
      if (acctSel) acctSel.innerHTML = renderAcctOpts(e.target.value);
      const sObj = sites.find(s => s.site_id === e.target.value);
      const attrSel = document.getElementById("sel-task-attr-mode");
      if (attrSel && String(sObj?.site_status || "").toUpperCase() === "RETIRED_LEGACY") {
        attrSel.value = "LEGACY_UNBOUND";
      }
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
      try {
        const res = await api("/api/csv/upload", { method: "POST", body: fd });
        STATE.csvReceipt = res;
        await refreshWorkbenchData();
        toast(`导入成功：${res.inserted_rows} 条记录，下方开关与今日上新方案已更新`);
        renderBuyerTodayTasks();
      } catch (err) { toast("导入失败：" + err.message); }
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
    const crs = (STATE.wb.creatives_vault || []).filter(c => {
      const am = String(c.attribution_mode || "").toUpperCase();
      const lc = String(c.lifecycle_state || "").toUpperCase();
      return am !== "LEGACY_UNBOUND" && lc !== "LEGACY_ARCHIVED";
    });
    const res = STATE.labLastResult;
    const stagedExt = STATE.labStagedExternal;

    main.innerHTML = `
      <div class="row-between" style="gap:10px;">
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
          <h2 class="section-title" style="margin:0;">素材解析与改优</h2>
          <div class="lumi-segmented-group" style="margin:0;">
            ${[
              ["PRE_LAUNCH_DRAFT", "审新图 & 领改图词"],
              ["LIVE_CREATIVE_DIAGNOSIS", "帮在跑的图找毛病"],
              ["COMPETITOR_TEARDOWN", "拆解同行好图"],
            ].map(([k, lbl]) => `<button type="button" class="lumi-segmented-btn ${STATE.labMode === k ? "is-active" : ""}" data-lab-mode="${k}">${lbl}</button>`).join("")}
          </div>
        </div>
        <span class="pill-ok">不限次数 · 审完直接领链接</span>
      </div>

      <div class="bento-side-main">
        <form id="form-creative-lab" class="stage-box">
          ${stagedExt ? `
            <div class="proposal-box" style="display:flex; gap:10px; align-items:center;">
              ${stagedExt.has_image ? `<img src="${esc(stagedExt.image_data_uri)}" style="width:68px; height:68px; object-fit:cover; border-radius:8px; border:1px solid #cbd5e1;">` : ""}
              <div style="flex:1; min-width:0;">
                <div class="small"><strong>已从【📚 外部素材库】载入公开同行广告：</strong>${esc(stagedExt.page_name || "-")} <span class="mono muted">#${esc(stagedExt.ad_archive_id || "")}</span></div>
                <div class="small muted" style="margin-top:2px;">${esc(stagedExt.epistemic_note_cn || "用于拆解视觉构图与转化钩子，请勿原图直接照搬投放。")}</div>
              </div>
              <button type="button" id="btn-clear-staged-ext" class="lumi-btn lumi-btn--small">清除</button>
            </div>
          ` : ""}

          <div class="form-grid">
            <div class="field">
              <label>投放站点（用于核对站内在售 SKU 与价格）</label>
              <select class="input" name="site_id">
                ${sites.map(s => `<option value="${esc(s.site_id)}">${esc(s.site_display_name)}</option>`).join("")}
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

          ${STATE.labMode === "LIVE_CREATIVE_DIAGNOSIS" ? `
            <div class="field">
              <label>选择库内在投素材</label>
              <select class="input" name="source_cr_id" required>
                ${crs.map(c => `<option value="${esc(c.global_cr_id)}">${esc(c.global_cr_id)} · ${esc(c.lifecycle_state)}</option>`).join("")}
              </select>
            </div>
          ` : ""}

          <div class="field">
            <label>${STATE.labMode === "LIVE_CREATIVE_DIAGNOSIS" ? "上传新改对比图（可选，不传则读取该素材原图）" : (stagedExt?.has_image ? "更换本地图片（可选，留空直接使用上方外部素材库原图）" : (STATE.labMode === "COMPETITOR_TEARDOWN" ? "上传同行广告原图 / 截图" : "上传待审图片"))}</label>
            <input class="input" type="file" name="file" accept="image/*" ${(STATE.labMode !== "LIVE_CREATIVE_DIAGNOSIS" && !stagedExt?.has_image) ? "required" : ""}>
          </div>
          <div class="field">
            <label>草稿主文案（可选，留空则自动生成 3 套现成文案）</label>
            <textarea class="input" name="primary_text" placeholder="可粘贴你准备用的文案让 AI 一起核对，或直接留空">${esc(stagedExt?.primary_text || "")}</textarea>
          </div>
          <div class="form-grid">
            <div class="field"><label>卡片标题 Headline（可选）</label><input class="input" name="headline_text" placeholder="可选" value="${esc(stagedExt?.headline_text || "")}"></div>
            <div class="field"><label>副标题 Description（可选）</label><input class="input" name="description_text" placeholder="可选" value="${esc(stagedExt?.description_text || "")}"></div>
          </div>
          <button type="submit" class="lumi-btn lumi-btn--accent" style="justify-content:center;">开始比对同行素材并生成改图方案</button>
        </form>

        <div class="stage-box">
          <div class="row-between">
            <span class="sub-title">诊断结论与改图方案</span>
            ${res ? evidenceBtnHtml(res.evidence_trace, "数据依据") : '<span class="small muted">上传图片后在此查看对错标注与 AI 改图指令</span>'}
          </div>
          ${res ? renderLabResultPanel(res) : `
            <div class="recessed-box small muted" style="line-height:1.7;">
              <div><strong>上传图片后，这里只给你 4 样最实在的结果：</strong></div>
              <div>1. 🟢 <strong>这张图做对了什么</strong>（哪些元素要保留）</div>
              <div>2. 🔴 <strong>这张图错在哪里 & 怎么改</strong>（核对站内真实 SKU、价格与同行经验）</div>
              <div>3. 🖼️ <strong>同行长寿真图与原文案并排比对</strong>（直接对照外部素材库长寿真图怎么拍、怎么写）</div>
              <div>4. 🪄 <strong>一键复制 AI 改图提示词 + 3 套投放文案</strong>（发给 ChatGPT/Gemini/MJ 改完原创图后，一键带去领追踪链接）</div>
            </div>
          `}
        </div>
      </div>

      ${STATE.labHistory.length ? `
        <div class="stage-box">
          <span class="sub-title">最近解析记录（已生成链接的素材自动回显投放结果）</span>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>时间</th><th>一句话结论</th><th>上架后表现</th><th>依据</th></tr></thead>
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
                    <td>${evidenceBtnHtml(h.evidence_trace, "依据")}</td>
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
      const pickedFile = fd.get("file");
      if ((!pickedFile || !pickedFile.size) && STATE.labStagedExternal?.has_image) {
        const blob = dataUriToBlob(STATE.labStagedExternal.image_data_uri);
        if (blob) fd.set("file", blob, STATE.labStagedExternal.filename || "ext_ref.jpg");
      }
      const subBtn = formTarget.querySelector('button[type="submit"]');
      try {
        await withAiLoading(subBtn, {
          label: "AI 审图拆解中",
          bannerHost: formTarget,
          stages: [
            "正在提取上传图片 pHash 与视觉构图特征…",
            "正在检索外部同行长寿真图进行同品类对照…",
            "Gemini 多模态正在后台拆解优劣元素并撰写改图指令…",
          ],
          subHint: "后台异步审图中，可随时切换其他页面操作，完成后自动提醒",
        }, async () => {
          const data = await callAiAsync("/api/creative-lab/analyze", { method: "POST", body: fd }, "多模态审图拆解");
          STATE.labLastResult = data;
          const h = await api("/api/creative-lab/history");
          STATE.labHistory = h.history || [];
          toast("✅ 审图解析完成：已标出对错元素、同行真图比对与 AI 改图指令");
          if (STATE.activeTab === "creative_lab") renderCreativeLab();
        });
      } catch (err) {
        toast("解析失败：" + err.message);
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
    bindEvidenceClicks(main);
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

    const copiesHtml = (r.copy_prescriptions || []).map((c, idx) => `
      <div class="mem-item">
        <div class="row-between">
          <strong>${esc(c.angle || `推荐文案 ${idx + 1}`)}</strong>
          <div class="chip-row">
            <button type="button" class="lumi-btn lumi-btn--small" data-copy-txt="${esc(`Primary: ${c.primary_text}\nHeadline: ${c.headline_text}\nDescription: ${c.description_text}`)}">一键复制文案</button>
            <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-pick-copy-idx="${idx}">用这套文案去生成投放链接 →</button>
          </div>
        </div>
        <div class="small" style="white-space:pre-wrap; line-height:1.55; margin-top:4px;"><strong>四段式主文案：</strong>\n${esc(c.primary_text)}</div>
        <div class="small" style="margin-top:4px;"><strong>标题：</strong>${esc(c.headline_text)}</div>
        <div class="small muted"><strong>副标题：</strong>${esc(c.description_text)}</div>
      </div>
    `).join("");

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

      <!-- 3. 同行长寿真图与原文案并排比对 -->
      ${peers.length ? `
        <div class="recessed-box" style="border:1px solid #93c5fd; gap:8px;">
          <div class="row-between">
            <strong>🖼️ 同行长寿真图比对</strong>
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
      ` : ""}

      <!-- 4. 一键复制 AI 改图指令 -->
      ${r.ai_image_edit_prompt ? `
        <div class="row-between" style="padding:10px 12px; border-radius:8px; border:1px dashed #6366f1; background:rgba(99,102,241,0.04); flex-wrap:wrap; gap:8px;">
          <div class="small">
            <strong>🪄 AI 改图提示词已就绪</strong>
            <span class="muted">（复制发给 ChatGPT / Gemini 重绘原创图）</span>
          </div>
          <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-copy-txt="${esc(r.ai_image_edit_prompt)}">📋 复制改图提示词</button>
        </div>
      ` : ""}

      <!-- 5. 3 套现成投放文案 -->
      <div style="display:flex; flex-direction:column; gap:8px;">
        <div class="sub-title">📝 3 套可直接投放的广告文案（点选任意一套直接带去领链接）</div>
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

  function renderIssueLinkPage() {
    const main = document.getElementById("app-main");
    const sites = STATE.wb.sites || [];
    STATE.siteOptionsCache = STATE.siteOptionsCache || {};
    if (STATE.wb.selected_site_id && STATE.wb.store_link_options) {
      STATE.siteOptionsCache[STATE.wb.selected_site_id] = STATE.wb.store_link_options;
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
    const remoteUnreg = (siteAlerts.unregistered_ads || []).map(u => ({
      source: "独立站实时捕获",
      site_id: activeSiteId,
      ad_id: u.ad_id || "",
      ad_name: u.ad_name || "(独立站未登记广告)",
      clicks: u.clicks || 0,
      visitors: u.visitors || 0,
      first_seen_ms: u.first_seen_ms || null,
      spend_usd: null,
    }));
    const remoteMissing = (siteAlerts.missing_param_ads || []).map(m => ({
      source: "疑似漏填链接参数",
      site_id: activeSiteId,
      ad_id: m.ad_id || "",
      ad_name: m.ad_name || "(有点击无进站参数)",
      clicks: m.clicks || 0,
      visitors: m.visitors || 0,
      first_seen_ms: null,
      spend_usd: null,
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
      spend_usd: w.spend_usd,
    }))].forEach(item => {
      const key = `${item.site_id}::${item.ad_id || item.ad_name}`;
      if (!seenAdKeys.has(key) && (item.ad_id || item.ad_name)) {
        seenAdKeys.add(key);
        mergedUnregAds.push(item);
      }
    });

    main.innerHTML = `
      <div class="banner-info" style="padding:10px 14px;">
        <div class="small">
          <strong>🔗 生成专属投放链接</strong>
          <span class="muted"> · 一张图对应一条专属链接，方便系统自动统计每张图赚不赚钱</span>
        </div>
        <button type="button" id="btn-issue-sync-store" class="lumi-btn lumi-btn--tonal lumi-btn--small">🔄 刷新本店素材</button>
      </div>

      ${renderPrescriptionCardsHtml(activeSiteId, { compact: true })}

      <div class="split-grid">
        <form id="form-pre-audit" class="stage-box">
          <div class="row-between" style="flex-wrap:wrap; gap:6px;">
            <span class="sub-title">上传素材 & 领追踪链接</span>
            <span class="small mono muted">${esc(activeSiteRow.current_brand_name || "VialCove")} · ${esc(curOpts.domain || activeSiteRow.active_clean_domain || "")}</span>
          </div>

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
              <label>素材类型</label>
              <div class="chip-row" style="padding-top:4px;">
                <label class="small" style="display:flex; align-items:center; gap:4px; cursor:pointer;">
                  <input type="radio" name="media_kind_ui" value="IMAGE" ${!isVideoKind ? "checked" : ""}> <strong>图文素材</strong><span class="muted">（单图、轮播）</span>
                </label>
                <label class="small" style="display:flex; align-items:center; gap:4px; cursor:pointer;">
                  <input type="radio" name="media_kind_ui" value="VIDEO" ${isVideoKind ? "checked" : ""}> <strong>视频素材</strong><span class="muted">（传封面图即可）</span>
                </label>
              </div>
              <input type="hidden" name="media_type" id="hid-issue-media-type" value="${isVideoKind ? "VIDEO" : "STATIC_IMAGE"}">
            </div>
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

          <div class="field">
            <label id="lbl-issue-file">${pre.lab_analysis_id ? "替换图片（可选）" : (isVideoKind ? "视频封面图 *" : "素材图片 *")}</label>
            <input class="input" type="file" name="file" accept=".jpg,.jpeg,.png,.gif,.webp,image/*" ${pre.lab_analysis_id ? "" : "required"}>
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

          <input type="hidden" name="auto_issue" id="hid-auto-issue" value="1">
          <button type="submit" id="btn-submit-direct-issue" class="lumi-btn lumi-btn--accent" style="justify-content:center; height:38px;">上传并生成专属链接</button>

          <details class="recessed-box" ${copyExpanded ? "open" : ""}>
            <summary class="small" style="cursor:pointer; font-weight:600; color:var(--on-surface-variant);">⚙️ 更多选填项（形式 / 备注 / 广告词预检 · 默认不用改）</summary>
            <div style="display:flex; flex-direction:column; gap:8px; margin-top:8px;">
              <div class="form-grid">
                <div class="field">
                  <label>素材形式</label>
                  <select class="input" name="format_tag" id="sel-issue-fmt" required>
                    ${fmtOpts.map(o => `<option value="${esc(o.value)}" ${(curFmt === o.value || curFmt === o.label) ? "selected" : ""}>${esc(o.label)}</option>`).join("")}
                  </select>
                </div>
                <div class="field">
                  <label>文案语言</label>
                  <select class="input" name="lang_tag">
                    <option value="" ${curLang === "" ? "selected" : ""}>默认</option>
                    ${langOpts.map(o => `<option value="${esc(o.value)}" ${(curLang === o.value || curLang === o.label) ? "selected" : ""}>${esc(o.label)}</option>`).join("")}
                  </select>
                </div>
                <div class="field">
                  <label>备注（可选）</label>
                  <input class="input" name="store_remark" maxlength="500" placeholder="例如：黑五主图" value="${esc(pre.store_remark || "")}">
                </div>
                <div class="field">
                  <label>落地页版本名（可选）</label>
                  <input class="input mono" name="lp_ver" maxlength="32" pattern="[A-Za-z0-9_.-]{1,32}" placeholder="可不填" value="${esc(pre.lp_ver || "")}">
                </div>
              </div>
              <div class="form-grid">
                <div class="field">
                  <label>目标市场</label>
                  <select class="input" name="target_country">
                    <option value="US" ${pre.target_country !== "PR" ? "selected" : ""}>美国 (US)</option>
                    <option value="PR" ${pre.target_country === "PR" ? "selected" : ""}>波多黎各 (PR)</option>
                  </select>
                </div>
                <div class="field">
                  <label>按钮文字 (CTA)</label>
                  <select class="input" name="call_to_action" id="sel-issue-cta">
                    <option value="SHOP_NOW" ${(!pre.call_to_action || pre.call_to_action === "SHOP_NOW") ? "selected" : ""}>去逛逛 (Shop Now)</option>
                    <option value="LEARN_MORE" ${pre.call_to_action === "LEARN_MORE" ? "selected" : ""}>了解更多 (Learn More)</option>
                    <option value="ORDER_NOW" ${pre.call_to_action === "ORDER_NOW" ? "selected" : ""}>立即下单 (Order Now)</option>
                  </select>
                </div>
                <div class="field">
                  <label>Facebook 广告格式</label>
                  <select class="input" name="post_format">
                    <option value="SINGLE_IMAGE_VIDEO" ${(!pre.post_format || pre.post_format === "SINGLE_IMAGE_VIDEO" || pre.post_format === "LINK_CARD") ? "selected" : ""}>单图片或视频</option>
                    <option value="CAROUSEL" ${pre.post_format === "CAROUSEL" ? "selected" : ""}>轮播</option>
                    <option value="EXISTING_POST" ${pre.post_format === "EXISTING_POST" ? "selected" : ""}>现有帖子</option>
                  </select>
                </div>
                <div class="field">
                  <label>公共主页名称</label>
                  <input class="input" name="page_name_used" value="${esc(pre.page_name_used || "Official Lab Supply")}">
                </div>
              </div>
              <div class="form-grid">
                <div class="field"><label>产品线</label><select class="input" name="l1_product_line">${prodLines.map(x => `<option value="${esc(x)}" ${pre.l1_product_line === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></div>
                <div class="field"><label>报价形式</label><select class="input" name="l1_offer_structure">${offerStructs.map(x => `<option value="${esc(x)}" ${pre.l1_offer_structure === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></div>
                <div class="field"><label>面向客户</label><select class="input" name="l1_target_tier">${targetTiers.map(x => `<option value="${esc(x)}" ${pre.l1_target_tier === x ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></div>
                <div class="field"><label>创意分组编号</label><input class="input mono" name="concept_id" placeholder="可不填" value="${esc(pre.concept_id || "")}"></div>
              </div>
              <div class="field"><label>广告正文（选填）</label><textarea class="input" name="primary_text" placeholder="选填：填入后同步查违禁词">${esc(pre.primary_text || "")}</textarea></div>
              <div class="form-grid">
                <div class="field"><label>标题（选填）</label><input class="input" name="headline_text" value="${esc(pre.headline_text || "")}"></div>
                <div class="field"><label>副标题（选填）</label><input class="input" name="description_text" value="${esc(pre.description_text || "")}"></div>
              </div>
              <button type="button" id="btn-submit-audit-only" class="lumi-btn lumi-btn--tonal lumi-btn--small" style="align-self:flex-start;">仅检查图片和广告词（暂不生链）</button>
            </div>
          </details>
        </form>

        <div class="stage-box">
          <span class="sub-title">生成的专属链接 & 粘贴步骤</span>

          ${curOpts.bridge_error_cn ? `<div class="banner-err small"><strong>⚠️ 独立站接口拉取异常：</strong>${esc(curOpts.bridge_error_cn)}（线上站严禁本地伪造假编号，请排查网络后重试）</div>` : ""}

          ${audit ? `
            <div class="${audit.verdict === "HARD_GATE_BLOCK" ? "banner-err" : "proposal-box"} small">
              <div><strong>${esc(audit.gate_summary)}</strong></div>
            </div>
            ${(audit.hard_gate_violations || []).map(v => `<div class="banner-err small"><strong>⛔ 违规必改拦截 [${esc(v.code)}]</strong> ${esc(v.match)}：${esc(v.reason)}</div>`).join("")}
            ${(!issued && (audit.can_issue_link || audit.can_explore_bypass) && audit.verdict !== "HARD_GATE_BLOCK") ? `
              <form id="form-confirm-link" class="recessed-box">
                <div class="small muted">预审已完成，确认下方选项即可正式向独立站申请 <code>Cxxxx</code> 编号：</div>
                ${audit.can_explore_bypass ? `<label class="small"><input type="checkbox" name="use_exploration_bypass" checked> 消耗 1 个本周新创意试错名额放行（剩余 ${audit.remaining_explore_quota} 个）</label>` : ""}
                <button type="submit" class="lumi-btn lumi-btn--accent" style="justify-content:center;">确认向独立站签发专属追踪链接</button>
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
              <div class="recessed-box small" style="background:#fff; display:flex; flex-direction:column; gap:4px;">
                <div style="font-weight:700;">📌 Facebook 后台 3 步核对：</div>
                <div>1. <strong>广告系列</strong>：目标选「销量」→ 关掉「赋能型广告系列预算」</div>
                <div>2. <strong>广告组</strong>：转化发生的位置选「网站」→ 成效目标选「购物」→ 点「切换到原始受众选项」设年龄 <strong>${esc(activeRules.ageRange)}</strong> → <strong style="${activeRules.hasCloak ? "color:var(--error);" : ""}">${esc(activeRules.placementInlineCn)}</strong></div>
                <div>3. <strong>广告</strong>：取消「多广告主广告」→ 按钮选「<strong>${esc(issuedCta)}</strong>」→ <strong style="color:var(--error);">关掉「进阶赋能型创意」</strong> → 「网址参数」留空</div>
              </div>
            </div>
          ` : (!audit ? `<div class="recessed-box small muted">在左侧选好图片、钩子、卖点和落地页，点击「上传并生成专属链接」即可拿到专属网址。</div>` : "")}
        </div>
      </div>

      <div class="stage-box">
        <div class="row-between">
          <div>
            <span class="sub-title">我的素材链接（${siteCreatives.length}）</span>
            <div class="small muted">复制链接粘到 Facebook 广告「网址」一栏。同一个素材的所有广告都用这一条；点击「换落地页」保存后，请把新链接重新粘回 Meta 替换旧链接。</div>
          </div>
          <span class="pill-ok">${esc(activeSiteRow.site_display_name || activeSiteId)}</span>
        </div>
        ${siteCreatives.length ? `
          <div class="cards-grid-2">
            ${siteCreatives.map(c => {
              const tagsStr = [c.hook_tag, c.format_tag, c.selling_point_tag, c.lang_tag].filter(Boolean).join(" · ");
              const curLpHint = c.landing_type === "HOME" ? "首页" : `${c.landing_type === "PRODUCT" ? "商品页" : "专辑页"}：${c.landing_value || "/"}`;
              const baseTrack = c.tracking_url || "";
              const curLpUrlGuess = baseTrack.includes("?") ? baseTrack.split("?")[0] : "";
              return `
                <div class="recessed-box" style="display:flex; flex-direction:column; gap:6px; ${c.url_needs_meta_sync ? "border-color:#f59e0b; background:#fffbeb;" : ""}">
                  <div class="row-between" style="gap:10px; flex-wrap:wrap;">
                    <div style="display:flex; gap:10px; align-items:center;">
                      ${c.preview_url ? `<img class="thumb-sm" src="${esc(c.preview_url)}" alt="${esc(c.store_cr_code)}" onerror="this.style.display='none'">` : ""}
                      <div>
                        <div>
                          <strong class="mono" style="font-size:15px;">${esc(c.store_cr_code)}</strong>
                          <span class="small muted" style="margin-left:6px;">${esc(tagsStr)}</span>
                          ${c.lp_ver ? `<span class="hr-capsule mono">lp_ver: ${esc(c.lp_ver)}</span>` : ""}
                          ${c.store_remark ? `<span class="small muted">· 备注：${esc(c.store_remark)}</span>` : ""}
                        </div>
                        <div class="small muted">
                          落地页：<strong>${esc(curLpHint)}</strong>
                          · 进站访客 <strong class="mono">${c.store_visitors_cnt ?? 0}</strong>（有效 <span class="mono">${c.store_valid_visitors_cnt ?? 0}</span>）
                          · 成交 <strong class="mono">${c.store_orders_cnt ?? 0}</strong> 单
                        </div>
                      </div>
                    </div>
                    <div class="chip-row small">
                      ${c.url_needs_meta_sync ? `<button type="button" class="lumi-btn lumi-btn--small" data-ack-sync="${esc(c.global_cr_id)}">✅ 已在 Meta 替换新链接</button>` : ""}
                      ${c.suggested_ad_name ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-copy-txt="${esc(c.suggested_ad_name)}">复制广告名</button>` : ""}
                      <details class="small" style="position:relative;">
                        <summary class="lumi-btn lumi-btn--tonal lumi-btn--small" style="list-style:none; cursor:pointer;">换落地页</summary>
                        <div class="stage-box" style="margin-top:6px; min-width:340px; z-index:20; box-shadow:0 8px 24px rgba(15,23,42,0.14);">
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
                    </div>
                  </div>
                  ${c.url_needs_meta_sync ? `<div class="small" style="color:#b45309; font-weight:600;">⚠️ 该素材刚更换过落地页或版本号，请复制下方最新链接到 Meta 广告里替换旧链接！</div>` : ""}
                  ${baseTrack ? `
                    <div style="display:flex; gap:8px; align-items:center;">
                      <input class="input mono small" style="flex:1;" readonly value="${esc(baseTrack)}" onclick="this.select()">
                      <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-copy-txt="${esc(baseTrack)}">复制链接</button>
                    </div>
                  ` : ""}
                </div>
              `;
            }).join("")}
          </div>
        ` : `<div class="recessed-box small muted">当前店铺暂无已生成链接的素材记录（可点击右上角「同步本店最新素材」或在上方上传首张素材生成链接）。</div>`}
      </div>

      ${mergedUnregAds.length ? `
        <div class="stage-box">
          <div class="row-between">
            <div>
              <span class="sub-title" style="color:var(--error);">未登记 / 漏参广告归位池（共 ${mergedUnregAds.length} 条）</span>
              <div class="small muted">这些广告带来了访客或花费，但链接里没有 <code>Cxxxx</code> 素材编号（统计时算“未登记”）。可直接「归到已有素材」，或点「补传素材」生成新编号并自动找回之前的数据。</div>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>捕获来源</th><th>广告编号 (ad_id)</th><th>广告名称</th><th>点击 / 进站</th><th>处理（归到已有素材 或 补传新素材）</th></tr></thead>
              <tbody>
                ${mergedUnregAds.map(w => {
                  const isNumericAd = /^\d{6,25}$/.test(String(w.ad_id || ""));
                  const firstSeenTxt = w.first_seen_ms ? new Date(Number(w.first_seen_ms)).toISOString().slice(0, 16).replace("T", " ") : "";
                  return `
                    <tr>
                      <td class="small"><span class="pill-warn">${esc(w.source)}</span>${firstSeenTxt ? `<div class="muted mono" style="margin-top:2px;">首次: ${esc(firstSeenTxt)}</div>` : ""}</td>
                      <td class="mono small">${esc(w.ad_id || "-")}</td>
                      <td>${esc(w.ad_name || "-")}</td>
                      <td class="mono small">点击 ${w.clicks || 0} · 访客 ${w.visitors || 0}${w.spend_usd != null ? ` · $${Number(w.spend_usd).toFixed(2)}` : ""}</td>
                      <td>
                        <div class="chip-row">
                          ${siteCreatives.length ? `
                            <select class="input small" style="width:auto;">
                              ${siteCreatives.map(c => `<option value="${esc(c.store_cr_code)}">${esc(c.store_cr_code)} (${esc(c.hook_tag || "")})</option>`).join("")}
                            </select>
                            <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-reclaim-site="${esc(w.site_id)}" data-reclaim-ad="${esc(w.ad_id || "")}" data-reclaim-name="${esc(w.ad_name || "")}">归到这个素材</button>
                          ` : `<span class="small muted">暂无已有素材，请点右侧补传→</span>`}
                          ${isNumericAd ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-backfill-upload-ad="${esc(w.ad_id)}" data-backfill-site="${esc(w.site_id)}">补传素材</button>` : ""}
                        </div>
                      </td>
                    </tr>
                  `;
                }).join("")}
              </tbody>
            </table>
          </div>
        </div>
      ` : ""}
    `;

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

    document.getElementById("btn-clear-rx-mount")?.addEventListener("click", () => {
      if (STATE.linkPrefill) {
        delete STATE.linkPrefill.prescription_id;
        delete STATE.linkPrefill.camera_angle_tag;
        delete STATE.linkPrefill.scene_carrier_tag;
        delete STATE.linkPrefill.vial_arrangement_tag;
        delete STATE.linkPrefill.cap_palette_tag;
        delete STATE.linkPrefill.locked_skin_labels_cn;
      }
      renderIssueLinkPage();
    });

    bindPrescriptionAndVocEvents(main, activeSiteId, () => renderIssueLinkPage());

    const formEl = document.getElementById("form-pre-audit");
    const autoInp = document.getElementById("hid-auto-issue");
    let activeAuditBtn = document.getElementById("btn-submit-direct-issue");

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
      };
      const triggerBtn = activeAuditBtn || formEl.querySelector('button[type="submit"]');
      try {
        await withAiLoading(triggerBtn, {
          label: wantAuto ? "AI 预审并签发链接中" : "AI 合规预审中",
          bannerHost: formEl,
          stages: [
            "正在核验跨站加框/镜像/贴标防关联多维哈希门禁…",
            "AI 合规与打分引擎正在扫描禁词、假折扣与站内真实满减…",
            wantAuto ? "体检通过，正在向独立站签发专属 ?cr=Cxxxx 追踪链接…" : "正在输出图文合规诊断与改优建议…",
          ],
        }, async () => {
          const res = await callAiAsync("/api/creatives/pre-audit", { method: "POST", body: fd }, "图文预审与签发链接");
          STATE.linkDraftAudit = res;
          if (res.issued_result) {
            STATE.linkIssuedResult = res.issued_result;
            if (STATE.linkPrefill) delete STATE.linkPrefill.from_ad_id;
            await refreshWorkbenchData();
            toast(`✅ 已生成独立站投放链接：${res.issued_result.store_cr_code}`);
          } else {
            STATE.linkIssuedResult = null;
            if (res.verdict === "HARD_GATE_BLOCK") toast("触发封号/撞图红线拦截，请修改后重试");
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

    main.querySelectorAll("[data-copy-txt]").forEach(btn => btn.addEventListener("click", () => copyText(btn.dataset.copyTxt)));

    // Inline `换落地页` (`PATCH /api/creatives/{site_id}/{cr_code}/landing`)
    main.querySelectorAll("[data-save-lp-code]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.saveLpSite;
        const code = btn.dataset.saveLpCode;
        const gid = btn.dataset.saveLpGid;
        const urlSel = main.querySelector(`[data-upd-lp-url="${CSS.escape(gid)}"]`);
        const verInp = main.querySelector(`[data-upd-lp-ver="${CSS.escape(gid)}"]`);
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
    main.querySelectorAll("[data-ack-sync]").forEach(btn => {
      btn.addEventListener("click", async () => {
        try {
          await api(`/api/creatives/${encodeURIComponent(btn.dataset.ackSync)}/ack-url-sync`, { method: "POST" });
          await refreshWorkbenchData();
          renderIssueLinkPage();
        } catch (err) { toast(err.message); }
      });
    });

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
  }

  // =========================================================================
  // UNIFIED CREATIVE PERFORMANCE MASTER TABLE (Admin & Buyer Shared Core)
  // =========================================================================
  function _normalizeHrFilterKey(rawKey) {
    if (rawKey === "tab1" || rawKey === "testing") return "testing";
    if (rawKey === "tab2" || rawKey === "tab3" || rawKey === "winners") return "winners";
    if (rawKey === "tab4" || rawKey === "eliminated") return "eliminated";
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

  function _renderUnifiedCreativeRow(it, isAdmin, isEliminatedView) {
    const isBlacklisted = isEliminatedView || it.lifecycle_state === "BLACKLISTED" || it.cohort_mode === "legacy_falsified";

    // Column 2: Spend & Frontend
    let colSpendHtml = "";
    if (Number(it.spend_usd || 0) > 0) {
      const visitPart = it.clean_visit_rate_pct != null ? ` · 进站率 ${it.clean_visit_rate_pct}%` : "";
      const extraParts = [];
      if (Number(it.frequency || 0) > 0) extraParts.push(`频次 ${Number(it.frequency).toFixed(2)}`);
      if (it.hook_rate_pct != null) extraParts.push(`前3秒 ${it.hook_rate_pct}%`);
      colSpendHtml = `
        <div class="mono"><strong>$${Number(it.spend_usd).toFixed(2)}</strong></div>
        <div class="small muted mono" style="margin-top:2px;">点击率 ${it.ctr_pct ?? 0}%${esc(visitPart)}</div>
        ${extraParts.length ? `<div class="small muted mono" style="margin-top:2px;">${esc(extraParts.join(" · "))}</div>` : ""}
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
      unitCostHtml = ` · 单均 <strong>$${it.realized_cpa_usd}</strong> <span class="muted">(保本 $${it.breakeven_cpa_usd})</span>`;
    } else if (paidCnt > 0 && Number(it.spend_usd || 0) <= 0) {
      unitCostHtml = ` · <span class="muted">单均待传CSV</span>`;
    } else if (it.cpqi_usd != null) {
      unitCostHtml = ` · 单次意向 $${it.cpqi_usd}`;
    }

    const funnelLine = it.has_store_bridge_truth
      ? `进站 ${it.store_valid_visitors ?? 0} → 加购 ${it.store_add_to_cart ?? 0} → 结账 ${it.store_checkout ?? 0} → 收银台 ${it.store_cashier ?? 0}`
      : `发起结账 ${it.dedup_ic_cnt ?? 0}${Number(it.qualified_wa_cnt || 0) > 0 ? ` · 批发询盘 ${it.qualified_wa_cnt}` : ""}`;

    const colFunnelHtml = `
      <div class="mono">实付 <strong>${paidCnt}</strong> 单${paidRev > 0 ? ` ($${paidRev.toFixed(0)})` : ""}${unitCostHtml}</div>
      <div class="small muted mono" style="margin-top:2px;">${esc(funnelLine)}</div>
      ${it.persona_badge_cn ? `<div class="small muted" style="margin-top:2px;">${esc(it.persona_badge_cn)}</div>` : ""}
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
      <div>${badgeHtml}</div>
      ${it.verdict_sub_tag && !isBlacklisted ? `<div class="small" style="margin-top:3px; font-weight:600;">${esc(_plainChineseGuide(it.verdict_sub_tag))}</div>` : ""}
      <div class="small muted" style="margin-top:3px; max-width:290px; line-height:1.45;">${esc(_plainChineseGuide(isBlacklisted ? "已锁定图像指纹，上传相似图将自动拦截防重复空烧" : it.action_guide_cn))}</div>
      ${it.cashier_diagnosis && !isBlacklisted ? `<div class="small" style="margin-top:3px;"><span class="pill-warn">💳 ${esc(it.cashier_diagnosis.label_cn)}</span></div>` : ""}
    `;

    // Column 5: Actions
    let primaryActHtml = "";
    if (isBlacklisted) {
      primaryActHtml = `<span class="pill-muted" title="已锁定图像指纹，拦截重复上传">已锁指纹</span>`;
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
    } else if (it.verdict_code === "MAIN_SERVING" || it.cohort_mode === "legacy_winner") {
      primaryActHtml = it.is_fatigued ? `<span class="pill-warn">建议换新图</span>` : `<span class="pill-ok">主力稳跑中</span>`;
    } else {
      primaryActHtml = `<span class="pill-muted">满2天再动</span>`;
    }

    const showAiRemixBtn = !isBlacklisted && (
      it.can_remix || it.can_promote || paidCnt >= 1 || Number(it.qualified_intent_cnt || 0) >= 1 || it.cohort_mode === "legacy_winner" || Number(it.spend_usd || 0) >= 15
    );
    const aiRemixBtnHtml = showAiRemixBtn
      ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-hr-ai-remix="${esc(it.global_cr_id)}" data-hr-is-admin="${isAdmin ? "1" : "0"}">✨ 照这张再做新图</button>`
      : "";

    return `
      <tr>
        <td>${isBlacklisted ? "" : `<input type="checkbox" class="chk-review-cr" value="${esc(it.global_cr_id)}">`}</td>
        <td>${_renderCreativeIdentityCell(it)}</td>
        <td>${colSpendHtml}</td>
        <td>${colFunnelHtml}</td>
        <td>${colVerdictHtml}</td>
        <td>
          <div class="chip-row">
            ${primaryActHtml}
            ${aiRemixBtnHtml}
            ${evidenceBtnHtml(it.evidence_trace, "明细")}
          </div>
        </td>
      </tr>
    `;
  }

  function renderHorseRaceWarRoomHtml(isAdmin = false) {
    const hr = STATE.wb.horse_race || {};
    const sc = hr.summary_cards || {};
    const aboS = sc.abo_slots || {};
    const seedS = sc.seed_radar || {};
    const promS = sc.ready_to_promote || {};
    const gw = hr.gateway_outage_shield || {};
    const sites = STATE.wb.sites || [];

    STATE.hrActiveTab = _normalizeHrFilterKey(STATE.hrActiveTab);

    const tab1All = hr.tab1_personal_horse_race || [];
    const tab3All = hr.tab3_main_and_legacy_winners || [];
    const tab4Obj = hr.tab4_falsified_and_archive || {};
    const tab4Falsified = tab4Obj.falsified_blacklist || [];
    const tab4UnvCr = tab4Obj.legacy_unverified_creatives || [];
    const tab4UnvSnap = tab4Obj.legacy_unverified_snapshots || [];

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
      emptyHint = "当前暂无已淘汰拉黑素材。";
    } else if (allRunningBase.length === 0 && winnersBase.length > 0) {
      emptyHint = `当前无新开跑测试图（历史赢家共 ${winnersBase.length} 张，可切到上方「主力赢家」查看）。`;
    }

    const filteredList = _filterHrList(activeSource);
    const isEliminatedView = STATE.hrActiveTab === "eliminated";
    const rowsHtml = filteredList.map(it => _renderUnifiedCreativeRow(it, isAdmin, isEliminatedView)).join("");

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
    const bridgeAlertBannerHtml = brAlerts.has_any_alert ? `
      <div class="banner-err" style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px;">
        <div class="small">
          <strong>🚨 独立站漏参待补链提醒：</strong>
          未登记广告 <strong>${brAlerts.total_unreg_ads || 0}</strong> 条 ·
          有点击 0 带参广告 <strong>${brAlerts.total_missing_param_ads || 0}</strong> 条
          ${(brAlerts.untagged_alert_sites || []).map(u => ` · <strong>${esc(u.site_display_name)}</strong> 未带参访客占比 <strong style="color:var(--error);">${u.untagged_share_pct}%</strong>`).join("")}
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
          <div class="hr-tabs-bar" style="border-bottom:none; padding-bottom:0;">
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
              已淘汰避坑 (${eliminatedBase.length})
            </button>
          </div>

          <div class="chip-row">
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
            <input class="input" style="width:190px; padding:5px 10px;" id="hr-search-inp" placeholder="搜编号 / 站点 / 投手 / 卖点…" value="${esc(STATE.hrSearch)}">
            <button type="button" id="btn-hr-to-review" class="lumi-btn lumi-btn--tonal lumi-btn--small">勾选去复盘</button>
          </div>
        </div>

        <div class="row-between small muted" style="padding:4px 0 6px;">
          <div>
            正在测试 <strong>${aboS.active_abo_count ?? 0}/${aboS.max_safe_slots ?? 6}</strong> 组 ·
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

        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th style="width:28px;"></th>
                <th>素材与归属</th>
                <th>广告花费与前端</th>
                <th>站内漏斗与成交</th>
                <th>当前诊断结论</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              ${rowsHtml || `<tr><td colspan="6" class="muted" style="text-align:center; padding:28px;">${esc(emptyHint)}</td></tr>`}
            </tbody>
          </table>
        </div>

        ${unvHtml}
      </div>
    `;
  }

  function openQuickCsvUploadModal(siteId, isAdmin) {
    const sites = (STATE.wb?.sites || []).filter(s => s.is_active !== 0 && s.is_active !== false);
    const targetSiteId = siteId || sites[0]?.site_id || "";
    openModal("补传在投广告户 CSV 花费表", `
      <form id="form-hr-quick-csv" style="display:flex; flex-direction:column; gap:12px;">
        <div class="small muted">从 Meta 广告后台导出该在投户的 CSV / XLSX 报表上传后，系统将自动补齐真实花费并刷新单均成交成本。</div>
        <div class="field">
          <label>所属站点</label>
          <select class="input" name="site_id" required>
            ${sites.map(s => `<option value="${esc(s.site_id)}" ${s.site_id === targetSiteId ? "selected" : ""}>${esc(s.site_display_name)}</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <label>选择 Meta 导出 CSV / XLSX 原文件</label>
          <input class="input" type="file" name="file" accept=".csv,.xlsx,.tsv" required>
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
    document.getElementById("btn-hr-jump-full-upload")?.addEventListener("click", () => {
      document.getElementById("global-modal")?.classList.add("is-hidden");
      STATE.csvUploadSiteId = targetSiteId;
      switchTab("today_tasks");
    });
    document.getElementById("form-hr-quick-csv")?.addEventListener("submit", async e => {
      e.preventDefault();
      const btn = document.getElementById("btn-hr-submit-quick-csv");
      if (btn) {
        btn.disabled = true;
        btn.textContent = "正在导入核算…";
      }
      try {
        const fd = new FormData(e.target);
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
          await withAiLoading(btnEl, { label: "正在下发任务单", bannerHost: false }, async () => {
            const dRes = await callAiAsync("/api/horse-race/dispatch-reuse-prescriptions", {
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
            btnEl.textContent = "✅ 已派发至投手今日任务";
            btnEl.disabled = true;
            toast(`✅ 已将脱敏爆款基因复用单下发至 ${dRes.dispatched_count} 个站点的投手【今日任务指引】（零原图防撞关联）`);
          });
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
    const hr = STATE.wb.horse_race || {};
    const allCards = _dedupHrById([
      ...(hr.tab1_personal_horse_race || []),
      ...(hr.tab2_global_top10 || []),
      ...(hr.tab3_main_and_legacy_winners || []),
      ...(hr.tab4_falsified_and_archive?.falsified_blacklist || []),
    ]);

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

    container.querySelectorAll("[data-preview-cr]").forEach(img => {
      img.addEventListener("click", () => {
        const it = allCards.find(x => x.global_cr_id === img.dataset.previewCr);
        if (!it) return;
        const hdSrc = it.full_image_url || it.thumbnail_url || "";
        const fbSrc = it.thumb_url || "";
        openModal(`素材详情 · ${it.global_cr_id}`, `
          <div class="split-grid">
            <img src="${esc(hdSrc)}" data-fb="${esc(fbSrc)}" onerror="if(this.dataset.fb&&this.src!==this.dataset.fb)this.src=this.dataset.fb" style="width:100%; border-radius:12px; border:1px solid var(--stroke-default);">
            <div style="display:flex; flex-direction:column; gap:10px;">
              <div><strong>站点：</strong>${esc(it.site_display_name)} · <strong>投手：</strong>${esc(it.creator_name || "—")} · <strong>市场：</strong>${esc(it.country_code)}</div>
              ${it.cross_site_dup_warning ? `<div class="banner-err small">⚠️ ${esc(it.cross_site_dup_warning)}</div>` : ""}
              <div class="recessed-box small">
                <div><strong>钩子方向：</strong>${esc(it.hook_tag || "—")} · <strong>核心卖点：</strong>${esc(it.selling_point_tag || "—")}</div>
                <div><strong>承接落地页：</strong>${esc(it.landing_value || "默认承接页")}</div>
              </div>
              <div class="recessed-box small">
                <div><strong>主文案：</strong><div style="white-space:pre-wrap; margin-top:2px;">${esc(it.primary_text || "—")}</div></div>
                <div style="margin-top:4px;"><strong>标题：</strong>${esc(it.headline_text || "—")} · <strong>副标题：</strong>${esc(it.description_text || "—")}</div>
              </div>
              <div class="small">
                <div class="row-between" style="margin-bottom:4px;">
                  <strong>专属追踪链接</strong>
                  ${it.tracking_url ? `<button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" id="btn-copy-preview-url">复制链接</button>` : ""}
                </div>
                <div class="mono muted" style="word-break:break-all;">${esc(it.tracking_url || "—")}</div>
              </div>
            </div>
          </div>
        `);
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

    bindEvidenceClicks(container);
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

  function renderBuyerCampaignsCreatives() {
    const main = document.getElementById("app-main");
    const plans = STATE.wb.budget_plans || [];
    const intra = STATE.wb.intraday_clinic || {};

    main.innerHTML = `
      ${renderHorseRaceWarRoomHtml(false)}

      <div class="${plans.length ? "bento-main-side" : ""}">
        ${plans.length ? `
          <div class="stage-box">
            <div class="row-between">
              <h2 class="section-title" style="margin:0;">本站今日预算分配</h2>
              <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" onclick="document.querySelector('[data-tab=today_tasks]')?.click()">去【今日任务指引】看建组明细 →</button>
            </div>
            ${plans.map(p => `
              <div class="recessed-box" style="display:flex; flex-direction:column; gap:10px;">
                <div class="row-between" style="flex-wrap:wrap; gap:8px;">
                  <strong>${esc(p.site_display_name)} · 今日建议 $${p.recommended_total_usd}（上限 $${p.daily_budget_cap_usd}）</strong>
                  <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-regen-battle-plan="${esc(p.site_id)}">🔄 重新计算</button>
                </div>
                <div class="grid-3">
                  ${(p.buckets || []).map(b => `
                    <div class="mem-item">
                      <div class="sub-title">${esc(String(b.label || "").replace(/（.*?）/g, "").replace(/ABO|CBO/g, "").trim() || b.label)}</div>
                      <div class="mono">当前 $${b.current_usd} → <strong>建议 $${b.recommended_usd}</strong></div>
                      <div class="small muted">${esc(_shortText(String(b.rule_note || "").replace(/ABO|CBO/g, ""), 28))}</div>
                    </div>
                  `).join("")}
                </div>
              </div>
            `).join("")}
          </div>
        ` : ""}

        <div class="stage-box">
          <div class="row-between">
            <span class="sub-title">今日异常提醒</span>
            <span class="pill-muted">${intra.ready_for_diff ? `已对比最新报表` : "暂无异常"}</span>
          </div>
          ${(intra.alerts || []).map(a => `<div class="banner-err small"><strong>${esc(a.entity)}</strong>：${esc(a.detail)}</div>`).join("") || `<div class="small muted">当前没有发现乱花钱或网页异常的情况。</div>`}
        </div>
      </div>
    `;
    bindHorseRaceWarRoomEvents(main, false, "my_review_growth");
    bindBattlePlanRegenButtons(main);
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

      <div class="grid-2">
        <div class="stage-box">
          <div class="row-between">
            <h2 class="section-title">商品需求与净利排行</h2>
            <span class="pill-tag">成本档：${esc(demand.active_cogs_basis_key || "cost_100box_cny")}</span>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>SKU</th><th>选品分</th><th>实销 / 结账</th><th>外部热度</th><th>单盒净利</th><th>定位</th><th>依据</th></tr></thead>
              <tbody>
                ${(demand.all_skus || []).slice(0, 12).map(s => `
                  <tr>
                    <td><strong>${esc(s.sku_code)}</strong> ${s.is_manual_pinned ? '<span class="pill-ok">置顶</span>' : ""}<div class="small muted">${esc(s.product_full_name || s.product_name_en || s.product_name_cn)}${s.spec_label && s.spec_label !== "-" ? " · " + esc(s.spec_label) : ""}</div></td>
                    <td class="mono"><strong>${s.composite_score}</strong></td>
                    <td class="mono">${s.internal_paid_qty} 盒 / ${s.internal_checkout_cart_hits} 次</td>
                    <td><span class="${s.external_market_heat === "HOT_EXPLOSIVE" ? "pill-ok" : "pill-tag"}">${esc(s.external_heat_label_cn)}</span></td>
                    <td class="mono">${s.has_retail_price === false ? '<span class="pill-warn">待配售价</span>' : (s.has_cost_price === false ? '<span class="pill-warn">待配成本</span>' : (s.est_unit_net_profit_usd != null ? "$" + s.est_unit_net_profit_usd : "-"))} ${s.low_margin_warning ? '<span class="pill-warn">低利</span>' : ""}</td>
                    <td class="small">${esc(s.recommendation_badge_cn)}</td>
                    <td>${evidenceBtnHtml(s.evidence_trace)}</td>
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
                        ${evidenceBtnHtml(r.evidence_trace)}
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

  function adlibMediaUrl(rawUrl, dl = false, fname = "fb_ad") {
    if (!rawUrl) return "";
    let u = `/api/adlib/media?u=${encodeURIComponent(rawUrl)}`;
    if (dl) u += `&dl=1&name=${encodeURIComponent(fname)}`;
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

  const ADLIB_FLUFF_SET = new Set([
    "direct", "directly", "source", "sourcing", "manufacturer", "manufacturers", "factory", "factories",
    "supplier", "suppliers", "supply", "wholesale", "bulk", "best", "top", "buy", "sale", "shop", "store",
    "online", "official", "price", "discount", "free", "shipping", "quality", "premium", "high", "pure",
    "purity", "oem", "odm", "usa", "us", "lab", "labs", "company", "brand", "the", "for", "and", "with",
  ]);

  function isAdRelevantLocal(ad) {
    const kwRaw = String(ad.keyword || STATE.adlibQuery || "").toLowerCase();
    const words = kwRaw.split(/[^a-z0-9+]+/).filter(w => w.length >= 2 && !ADLIB_FLUFF_SET.has(w));
    if (!words.length) return true;
    const hay = [
      ad.page, ad.title, ad.body, ad.linkDesc, ad.domain, ad.link,
      ...((ad.cards || []).map(c => `${c.title || ""} ${c.body || ""} ${c.desc || ""}`)),
    ].join(" ").toLowerCase();
    return words.some(w => {
      const stem = w.length >= 5 && w.endsWith("s") ? w.slice(0, -1) : w;
      return hay.includes(stem);
    });
  }

  function getFilteredAdlibAds() {
    let list = (STATE.adlibAds || []).slice();
    if (STATE.adlibRelevantOnly && STATE.adlibMode === "keyword") {
      list = list.filter(isAdRelevantLocal);
    }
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

  async function sendExternalAdToCreativeLab(btn, ad) {
    try {
      await withAiLoading(btn, {
        label: "载入审图室中",
        stages: ["正在缓存高清原图并预填文案至【素材解析与改优】…"],
      }, async () => {
        const res = await api("/api/adlib/stage-for-lab", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ad }),
        });
        STATE.labMode = "COMPETITOR_TEARDOWN";
        STATE.labStagedExternal = res;
        toast("✅ 已载入【素材解析与改优】：可一键拆解构图并生成原创改图指令");
        await switchTab("creative_lab");
      });
    } catch (err) {
      toast("送入审图室失败：" + err.message);
    }
  }

  async function ingestExternalAdToKb(btn, ad) {
    try {
      await withAiLoading(btn, {
        label: "沉淀入库中",
        stages: ["正在永久缓存原图并同步反哺四层知识库长寿先验权重…"],
      }, async () => {
        const res = await api("/api/adlib/ingest-to-kb", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ad: { ...ad, country: STATE.adlibCountry || "US" } }),
        });
        await loadIntelGalleryData();
        toast(`✅ 已永久沉淀至团队共享标杆库（流派：${res.visual_category} · 已刷新知识库长寿先验）`);
      });
    } catch (err) {
      toast("沉淀失败：" + err.message);
    }
  }

  function openAdlib8DPenetration(adId, seedAd = null) {
    const cleanId = String(adId || "").trim();
    if (!cleanId) return;
    STATE.adlibActiveAdId = cleanId;
    STATE.adlibActiveAdSeed = seedAd || (STATE.adlibAds || []).find(x => String(x.id) === cleanId) || null;
    STATE.adlibSubview = "pen8d";
    try {
      history.replaceState(null, "", `#/ad/${encodeURIComponent(cleanId)}`);
    } catch {}
    renderAdminAdLibrary();
    window.scrollTo({ top: 0, behavior: "smooth" });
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
            <button type="button" id="btn-pen8d-back" class="lumi-btn lumi-btn--small">← 返回检索列表</button>
            <span class="section-title" style="margin:0;">📊 单条广告 8 维深度穿透</span>
            <span class="pill-tag mono">#${esc(adId)}</span>
            <button type="button" class="lumi-btn lumi-btn--small" id="btn-pen8d-copy-id">复制编号</button>
            <a href="${esc(adlibCitationUrl(seed || { id: adId }))}" target="_blank" rel="noopener" class="lumi-btn lumi-btn--small">官网原帖 ↗</a>
          </div>
          <div class="chip-row">
            <button type="button" id="btn-pen8d-force-refresh" class="lumi-btn lumi-btn--small">🔄 强制重抓刷新</button>
            <button type="button" id="btn-pen8d-to-lab" class="lumi-btn lumi-btn--tonal lumi-btn--small">🔬 送入审图实验室改图</button>
            <button type="button" id="btn-pen8d-to-kb" class="lumi-btn lumi-btn--accent lumi-btn--small">🎯 沉淀入标杆库 & 反哺四层知识库</button>
          </div>
        </div>
      </div>

      <div class="pen8d-layout">
        <aside class="pen8d-sidenav">
          <div class="small muted" style="padding:4px 8px; font-weight:700;">8 维穿透导航</div>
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
      STATE.adlibSubview = "search";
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
      sendExternalAdToCreativeLab(e.currentTarget, liveAd);
    });
    document.getElementById("btn-pen8d-to-kb")?.addEventListener("click", e => {
      if (!liveAd) return toast("正在拉取广告详情，请稍候 1 秒");
      ingestExternalAdToKb(e.currentTarget, liveAd);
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
                    <tr>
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
  }

  function renderAdlibSharedCuratedVault(hostEl) {
    const v = STATE.adlibVault || { items: [], categories: [], total_count: 0 };
    const items = v.items || [];
    const cats = v.categories || [];

    hostEl.innerHTML = `
      <div class="stage-box" style="margin-bottom:14px;">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div>
            <h3 class="sub-title" style="margin:0;">⭐ 团队共享已沉淀长寿标杆库（永久本地存储 · 自动反哺四层知识库先验）</h3>
            <div class="small muted">全员在实时搜索页点击【🎯 沉淀入知识库】的优质样本均永久保存在服务器本地磁盘，不受 Meta 链接 3 天过期影响，且全队投手与主管共享学习。</div>
          </div>
          <span class="pill-ok">在库标杆 ${v.total_count || items.length} 组</span>
        </div>
        <div class="row-between" style="flex-wrap:wrap; gap:8px; margin-top:10px;">
          <div class="chip-row">
            <button type="button" class="lumi-chip ${!STATE.adlibVaultCat && !STATE.adlibVaultStarred ? "is-active" : ""}" data-vcat="">全部流派</button>
            ${cats.map(c => `<button type="button" class="lumi-chip ${STATE.adlibVaultCat === c.visual_category ? "is-active" : ""}" data-vcat="${esc(c.visual_category)}">${esc(c.visual_category)} (${c.cnt})</button>`).join("")}
            <button type="button" class="lumi-chip ${STATE.adlibVaultStarred ? "is-active" : ""}" id="btn-vault-starred">★ 仅看星标</button>
          </div>
          <div class="chip-row">
            <input id="inp-vault-q" class="input" style="width:220px; padding:5px 10px;" placeholder="搜主页 / 域名 / 文案 / 编号…" value="${esc(STATE.adlibVaultQ)}">
            <button type="button" id="btn-vault-q" class="lumi-btn lumi-btn--small">筛选</button>
          </div>
        </div>
      </div>

      ${items.length ? `
        <div class="adlib-cards-grid">
          ${items.map(it => `
            <div class="adlib-card">
              <div class="adlib-card-head">
                <div style="flex:1; min-width:0;">
                  <div style="font-weight:700; font-size:13.5px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(it.page_name || "同行标杆样本")}</div>
                  <div class="small muted mono">${esc(it.landing_domain || it.funnel_badge || "-")}</div>
                </div>
                <button type="button" class="lumi-btn lumi-btn--small" data-vault-star="${it.id}" data-next="${it.starred ? "0" : "1"}">${it.starred ? "★ 已星标" : "☆ 星标"}</button>
              </div>
              <div class="adlib-media-box">
                ${it.media_url ? `<img src="${esc(it.media_url)}" loading="lazy">` : `<div class="small muted">纯文案记录</div>`}
                <div class="adlib-media-badges">
                  <span class="adlib-badge-pill is-evergreen">🔥 存活 ${it.max_running_days} 天</span>
                  <span class="adlib-badge-pill">${esc(it.visual_category || "肽类标杆")}</span>
                </div>
              </div>
              <div class="adlib-card-body">
                <div class="row-between small">
                  <span class="pill-tag">${esc(it.funnel_badge || it.funnel_type || "独立站")}</span>
                  <span class="muted mono">钩子：${esc(it.hook_angle || "-")}</span>
                </div>
                ${it.headline ? `<div style="font-weight:700; font-size:13px;">${esc(it.headline)}</div>` : ""}
                <div class="adlib-copy-clamp">${esc(it.ad_text || "(无正文)")}</div>
              </div>
              <div class="adlib-card-actions">
                ${/^\d{8,22}$/.test(String(it.ext_ad_id || "")) ? `<button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-vault-8d="${esc(it.ext_ad_id)}">📊 8维穿透</button>` : ""}
                <button type="button" class="lumi-btn lumi-btn--small" data-vault-copy="${esc(`Headline: ${it.headline || ""}\nPrimary: ${it.ad_text || ""}`)}">复制文案</button>
              </div>
            </div>
          `).join("")}
        </div>
      ` : `<div class="stage-box small muted" style="text-align:center; padding:30px;">暂无符合筛选条件的已沉淀标杆样本。可在【🔍 实时检索监控】中点击任意卡片上的【🎯 沉淀入知识库】一键收录。</div>`}
    `;

    const reloadVault = async () => {
      await loadIntelGalleryData();
      renderAdlibSharedCuratedVault(hostEl);
    };
    hostEl.querySelectorAll("[data-vcat]").forEach(b => {
      b.addEventListener("click", () => {
        STATE.adlibVaultCat = b.dataset.vcat;
        STATE.adlibVaultStarred = false;
        reloadVault();
      });
    });
    document.getElementById("btn-vault-starred")?.addEventListener("click", () => {
      STATE.adlibVaultStarred = !STATE.adlibVaultStarred;
      reloadVault();
    });
    document.getElementById("btn-vault-q")?.addEventListener("click", () => {
      STATE.adlibVaultQ = document.getElementById("inp-vault-q")?.value.trim() || "";
      reloadVault();
    });
    hostEl.querySelectorAll("[data-vault-star]").forEach(b => {
      b.addEventListener("click", async () => {
        await api("/api/adlib/curated-vault/star", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: Number(b.dataset.vaultStar), starred: b.dataset.next === "1" }),
        });
        reloadVault();
      });
    });
    hostEl.querySelectorAll("[data-vault-8d]").forEach(b => {
      b.addEventListener("click", () => openAdlib8DPenetration(b.getAttribute("data-vault-8d")));
    });
    hostEl.querySelectorAll("[data-vault-copy]").forEach(b => {
      b.addEventListener("click", () => copyText(b.dataset.vaultCopy));
    });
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
            <button type="button" class="lumi-segmented-btn ${sub === "vault" ? "is-active" : ""}" data-adlib-sub="vault">⭐ 团队收藏库 (${STATE.adlibVault?.total_count ?? 0})</button>
          </div>
        </div>
      </div>
      <div id="adlib-subview-mount"></div>
    `;

    main.innerHTML = topHeaderHtml;
    main.querySelectorAll("[data-adlib-sub]").forEach(btn => {
      btn.addEventListener("click", () => {
        STATE.adlibSubview = btn.dataset.adlibSub;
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
          <div class="chip-row small">
            <span class="muted">快捷热词：</span>
            ${["Peptides", "Lyophilized Peptides", "Retatrutide", "NAD+ Vials", "GHK-Cu", "Peptide Wholesale"].map(kw =>
              `<button type="button" class="lumi-btn lumi-btn--small" data-quick-kw="${esc(kw)}" style="padding:2px 8px; font-size:11.5px;">${esc(kw)}</button>`
            ).join("")}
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
                <label class="small" style="display:flex; align-items:center; gap:4px; cursor:pointer;">
                  <input type="checkbox" id="chk-rel-only" ${STATE.adlibRelevantOnly ? "checked" : ""}> 智能剔除擦边词噪音
                </label>
              </div>
              <input id="inp-adlib-local-filter" class="input" style="width:210px; padding:4px 10px; font-size:12px;" placeholder="在结果中即时过滤主页/域名/文案…" value="${esc(STATE.adlibFilterText)}">
            </div>
          </div>
        ` : ""}
      </div>

      ${filtered.length ? `
        <div class="adlib-cards-grid">
          ${filtered.map(ad => {
            const thumb = ad.poster || (ad.images && ad.images[0]) || "";
            const dlUrl = ad.video || thumb;
            const tierCls = ad.tier === "t1" ? "is-evergreen" : (ad.tier === "t2" ? "is-mid" : "");
            return `
              <article class="adlib-card">
                <div class="adlib-card-head">
                  ${ad.avatar ? `<img src="${esc(adlibMediaUrl(ad.avatar))}" class="adlib-avatar" loading="lazy">` : `<div class="adlib-avatar"></div>`}
                  <div style="flex:1; min-width:0;">
                    <div style="font-weight:700; font-size:13.5px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${esc(ad.page)}">${esc(ad.page || "未知广告主")}</div>
                    <div class="small muted mono" style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(ad.host || ad.destLabel || "-")} · ${esc(ad.start || "")}</div>
                  </div>
                  <span class="pill-tag mono">#${esc(String(ad.id).slice(-6))}</span>
                </div>

                <div class="adlib-media-box" style="cursor:pointer;" data-open-8d="${esc(ad.id)}">
                  ${ad.videoPreview
                    ? `<video preload="none" poster="${esc(adlibMediaUrl(thumb))}" src="${esc(adlibMediaUrl(ad.videoPreview))}" muted playsinline onmouseenter="this.play().catch(()=>{})" onmouseleave="this.pause()"></video>`
                    : (thumb ? `<img src="${esc(adlibMediaUrl(thumb))}" loading="lazy" alt="${esc(ad.page)}">` : `<div class="small muted">纯文案卡片（点击进入 8 维穿透）</div>`)}
                  <div class="adlib-media-badges">
                    <span class="adlib-badge-pill ${tierCls}">${ad.days >= 30 ? "🔥" : "⏱"} 存活 ${ad.days} 天</span>
                    <span class="adlib-badge-pill">${ad.type === "video" || ad.video ? "🎬 视频" : (ad.type === "carousel" ? `🎠 轮播(${ad.cards?.length || 2})` : "🖼 图片")}</span>
                    ${(ad.variants || 1) > 1 || (ad.mergedGroupCount || 1) > 1 ? `<span class="adlib-badge-pill">同素材 ${Math.max(ad.variants || 1, ad.mergedGroupCount || 1)} 组</span>` : ""}
                  </div>
                </div>

                <div class="adlib-card-body">
                  <div class="row-between small" style="gap:4px; flex-wrap:wrap;">
                    <span class="pill-tag">${esc(ad.destLabel || ad.dest)}</span>
                    ${ad.cta ? `<span class="small muted mono">按钮: ${esc(ad.cta)}</span>` : ""}
                  </div>
                  ${ad.title ? `<div style="font-weight:700; font-size:13px; line-height:1.4;">${esc(ad.title)}</div>` : ""}
                  <div class="adlib-copy-clamp">${esc(ad.body || "(无正文文案)")}</div>
                </div>

                <div class="adlib-card-actions">
                  <button type="button" class="lumi-btn lumi-btn--accent lumi-btn--small" data-open-8d="${esc(ad.id)}">📊 8维深度穿透</button>
                  <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-to-lab="${esc(ad.id)}">🔬 审图改图</button>
                  <button type="button" class="lumi-btn lumi-btn--small" data-to-kb="${esc(ad.id)}" title="永久缓存原图并反哺四层知识库先验">🎯 沉淀</button>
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

      await withAiLoading(btnEl, {
        label: appendNextPage ? "加载下一批中" : "极速检索公开库中",
        stages: [
          "正在通过直连高速通道拉取公开广告精简流…",
          "正在对齐本地监控基线并整理存活天数与承接链路…",
        ],
      }, async () => {
        const res = await api("/api/adlib/search", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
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
        executeLiveSearch(b, false).catch(err => toast(err.message));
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
        const r = await api("/api/adlib/baselines", {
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
        const baseRes = await api("/api/adlib/baselines").catch(() => ({ baselines: [] }));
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
    document.getElementById("chk-rel-only")?.addEventListener("change", e => {
      STATE.adlibRelevantOnly = e.target.checked;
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
      el.addEventListener("click", e => {
        const found = rawAds.find(x => String(x.id) === String(el.dataset.toKb));
        if (found) ingestExternalAdToKb(e.currentTarget, found);
      });
    });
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
          <div class="row-between">
            <span class="sub-title">ScrapeCreators 密钥与分流代理配置</span>
            <button type="button" id="btn-tech-test-scraper" class="lumi-btn lumi-btn--tonal lumi-btn--small">实测 ScrapeCreators 连通性</button>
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
              <label>海外媒体与无头截图本机代理地址 (media_proxy_url)</label>
              <input class="input mono" name="media_proxy_url" value="${esc(sc.media_proxy_url || "http://127.0.0.1:8800")}" placeholder="http://127.0.0.1:8800（留空则纯直连）">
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
    main.innerHTML = `
      <form id="form-tech-llm" class="stage-box" style="max-width:860px;">
        <div class="row-between">
          <h2 class="section-title">双协议 AI 大模型路由与密钥配置（TECH 独占）</h2>
          <span class="${ai.active ? "pill-ok" : "pill-warn"}">${ai.active ? esc(ai.provider_label_cn) + " · " + esc(ai.model || "") + " 在线" : "未配 Key · 本地规则引擎运行"}</span>
        </div>
        <div class="small muted">此处配置的模型与 API Key 供全系统审图、复盘流式问答、周期报告及外部同行原图视觉打标共享调用；主管与投手界面物理隐藏密钥。</div>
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
  }

  function renderTechSiteHealth() {
    const main = document.getElementById("app-main");
    const sites = STATE.techOverview?.sites_tech_health || [];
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
    main.innerHTML = `
      ${topoHtml}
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
  // PROTOTYPE 1: 主动复盘分析 + 本地 SQLite 双螺旋持久记忆 + 成长诊断
  // =========================================================================
  async function runStreamingReviewTurn({ question, preset_key, labelHint, forceNewSession, isAdminView, triggerEl }) {
    const streamEl = document.getElementById("review-chat-stream");
    const askInput = document.querySelector('#form-review-ask input[name="question"]');
    const submitBtn = document.querySelector('#form-review-ask button[type="submit"]');
    const displayQ = question || labelHint || "正在发起实盘诊断…";

    // 1. Optimistic UI at 0ms — animated orbital spinner + shimmer skeleton bars!
    if (streamEl) {
      const emptyHint = streamEl.querySelector(".recessed-box");
      if (emptyHint) emptyHint.remove();
      const userDiv = document.createElement("div");
      userDiv.className = "msg-user";
      userDiv.textContent = displayQ;
      streamEl.appendChild(userDiv);

      const aiDiv = document.createElement("div");
      aiDiv.className = "msg-ai";
      aiDiv.innerHTML = `
        <div class="ai-live-status" style="display:flex; align-items:center; gap:8px;">
          <span class="ai-orbit-spinner" style="width:18px; height:18px;"></span>
          <span id="live-stage-txt">正在挂载实盘账本、14维访客画像与本地持久记忆… (0.0s)</span>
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
    if (askInput) askInput.value = "";
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.classList.add("is-ai-loading");
      submitBtn.innerHTML = `<span class="ai-spin-ring"></span><span>流式分析中…</span>`;
    }
    if (triggerEl && triggerEl !== submitBtn && triggerEl.tagName) {
      triggerEl.disabled = true;
      triggerEl.classList.add("is-ai-loading");
      triggerEl.innerHTML = `<span class="ai-spin-ring"></span><span>${esc(triggerEl.textContent.trim().slice(0, 18))}</span>`;
    }

    const t0 = performance.now();
    let stagePrefix = "正在挂载实盘数据与记忆库";
    const tick = setInterval(() => {
      const el = document.getElementById("live-stage-txt");
      if (el) {
        const sec = ((performance.now() - t0) / 1000).toFixed(1);
        el.textContent = `${stagePrefix} (${sec}s)`;
      }
    }, 100);

    try {
      const useSessionId = (!forceNewSession && STATE.activeSession) ? STATE.activeSession.session_id : null;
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
      });
      if (!res.ok || !res.body) {
        throw new Error(`流式分析请求失败 (${res.status})`);
      }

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

          if (evt.type === "meta") {
            stagePrefix = evt.instant_cache
              ? `⚡ 命中非思考预生成缓存 · 已穿透 ${evt.ads_count} 条广告与 ${evt.orders_count} 笔订单`
              : `已挂载 ${evt.ads_count} 条广告 · ${evt.orders_count} 笔订单 · 14维访客(${evt.visitors_n}人) · ${evt.model_label}准备中`;
          } else if (evt.type === "thinking") {
            stagePrefix = `🧠 ${evt.text || "顾问大脑正在深度推演 6 步漏斗与竞价归因…"}`;
          } else if (evt.type === "delta") {
            accMd += evt.text || "";
            stagePrefix = "正在实时流式生成结构化结论";
            const mdBox = document.getElementById("live-stream-md");
            if (mdBox) {
              mdBox.removeAttribute("style");
              mdBox.className = "";
              mdBox.innerHTML = renderSimpleMd(accMd);
              if (streamEl) streamEl.scrollTop = streamEl.scrollHeight;
            }
          } else if (evt.type === "error") {
            throw new Error(evt.detail || "分析中断");
          } else if (evt.type === "done" && evt.session) {
            STATE.activeSession = evt.session;
            STATE.reviewMountedSelection = null;
          }
        }
      }
      clearInterval(tick);
      try {
        if (!isAdminView) {
          const pm = await api("/api/memory/personal");
          if (STATE.wb) STATE.wb.personal_memories = pm.memories || [];
        } else {
          const dr = await api("/api/memory/domain-rules");
          if (STATE.wb) {
            STATE.wb.domain_rules = dr.rules || [];
            if (dr.standup_radar) STATE.wb.standup_radar = dr.standup_radar;
            if (dr.calibration_status) STATE.wb.calibration_status = dr.calibration_status;
          }
        }
      } catch (_) {}
      renderReviewAndMemoryHub(isAdminView);
      const afterStream = document.getElementById("review-chat-stream");
      if (afterStream) afterStream.scrollTop = afterStream.scrollHeight;
    } catch (err) {
      clearInterval(tick);
      toast("分析失败：" + err.message);
      renderReviewAndMemoryHub(isAdminView);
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

  function renderReviewAndMemoryHub(isAdminView) {
    const main = document.getElementById("app-main");
    const presets = STATE.wb.review_presets || [];
    const recInfo = STATE.reviewRecommendations || {};
    const smartCards = recInfo.cards?.length ? recInfo.cards : presets;
    const warmingNow = Boolean(recInfo.warming_in_progress);
    const sess = STATE.activeSession;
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
              ⚙️ 系统阈值自校准：当前已沉淀满 72h 稳定赛马素材 <strong>${calStatus.settled_count || 0} / ${calStatus.required_min || 30}</strong> 套${calStatus.ready_for_auto_tuning ? "（已达统计校准门槛）" : "（未满 30 套前锁定人工标准阈值，不生成自动改参提案）"}
            </div>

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

    const coachingSectionHtml = `
      <div class="stage-box">
        <div class="row-between">
          <h2 class="section-title" style="margin:0;">投手五维评估</h2>
          <span class="pill-ok">每日 16:00 自动评估</span>
        </div>

        ${coachingCards.map(card => `
          <div class="recessed-box" style="gap:10px;">
            <div class="row-between" style="flex-wrap:wrap; gap:6px;">
              <div>
                <strong>${esc(card.display_name)} (${esc(card.buyer_code)})</strong>
                <span class="pill-ok" style="margin-left:6px;">${card.overall_score} 分</span>
                <span class="pill-muted">${esc(card.environment_baseline?.pixel_maturity || "-")}</span>
              </div>
              <div class="chip-row">
                <span class="small muted">未绑链 ${card.wild_unregistered_count} 条 · 待办兑现 ${card.daily_action_fulfillment_pct != null ? card.daily_action_fulfillment_pct + "%" : "暂无"}</span>
                <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-eval-coaching="${esc(card.user_id)}">🔄 AI 重评</button>
                ${evidenceBtnHtml(card.evidence_trace)}
              </div>
            </div>
            <div class="${isAdminView ? "cards-grid-5" : "cards-grid-2"}">
              ${(card.dimensions || []).map(d => {
                const isHigh = Number(d.score || 0) >= 75;
                const fullDetail = isHigh ? (d.why_high_analysis || "") : (d.why_low_analysis || "");
                const firstStep = (d.actionable_next_steps || [])[0] || "";
                const shortSummary = d.short_summary_cn || _shortText(fullDetail.split(/[。！!；;\n]/)[0], 22);
                const shortAction = d.short_action_cn || _shortText(firstStep.split(/[。！!；;\n]/)[0], 22);
                return `
                  <div class="stage-box" style="padding:11px 12px; gap:8px;">
                    <div class="row-between">
                      <span class="sub-title">${esc(d.label_cn)}</span>
                      <span class="${d.score >= 80 ? "pill-ok" : d.score >= 65 ? "pill-tag" : "pill-err"}">${d.score} 分</span>
                    </div>
                    <div class="small" style="line-height:1.5;">
                      <strong style="color:${isHigh ? "var(--positive)" : "var(--error)"};">${isHigh ? "👍 做的好：" : "⚠️ 待改进："}</strong>${esc(shortSummary)}
                    </div>
                    <div class="small" style="line-height:1.5;">
                      <strong>👉 下一步：</strong>${esc(shortAction)}
                    </div>
                    ${(fullDetail || (d.actionable_next_steps || []).length) ? `
                      <details class="small">
                        <summary style="cursor:pointer; color:var(--on-surface-variant);">查看详细原因</summary>
                        <div class="muted" style="margin-top:6px; line-height:1.55; display:flex; flex-direction:column; gap:4px;">
                          ${fullDetail ? `<div>${esc(fullDetail)}</div>` : ""}
                          ${(d.actionable_next_steps || []).map(s => `<div>• ${esc(s)}</div>`).join("")}
                        </div>
                      </details>
                    ` : ""}
                    <div class="row-between" style="margin-top:auto; padding-top:4px;">
                      ${evidenceBtnHtml(d.evidence_trace, "明细")}
                      <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-dim-review="${esc(d.review_jump_prompt)}">去左边问怎么做</button>
                    </div>
                  </div>
                `;
              }).join("")}
            </div>
          </div>
        `).join("")}
      </div>
    `;

    main.innerHTML = `
      <div class="${isAdminView ? "bento-main-side" : "bento-chat-growth"}">
        <!-- Left: Active Multi-Turn Review Chat -->
        <div class="stage-box">
          <div class="row-between">
            <span class="sub-title">实盘复盘对话</span>
            <div class="chip-row">
              <span class="pill-tag">${esc(capsuleText)}</span>
              <button type="button" id="btn-prewarm-recs" class="lumi-btn lumi-btn--small">${warmingNow ? "预热中…" : "刷新推荐"}</button>
            </div>
          </div>

          <div class="chip-row">
            ${smartCards.map(p => `
              <button type="button" class="lumi-chip ${p.pregenerated ? "lumi-chip--pregen" : ""}" data-preset="${esc(p.key)}" data-preset-label="${esc(p.prompt || p.label)}">
                ${esc(p.smart_label || p.label)}${p.badge_cn ? ` <span class="muted" style="font-size:11px;">· ${esc(p.badge_cn)}</span>` : ""}
              </button>
            `).join("")}
          </div>

          <div class="chat-stream" id="review-chat-stream">
            ${msgs.length ? msgs.map((m, idx) => m.sender_role === "USER" ? `
              <div class="msg-user">${esc(m.content_md)}</div>
            ` : `
              <div class="msg-ai">
                <div>${renderSimpleMd(m.content_md)}</div>
                <div class="row-between" style="margin-top:6px; flex-wrap:wrap; gap:6px;">
                  <div class="chip-row">
                    ${evidenceBtnHtml(m.evidence_trace)}
                    ${(m.evidence_trace?.inline_citations || []).map(ic => evidenceBtnHtml(m.evidence_trace, ic.label)).join("")}
                  </div>
                  ${isAdminView ? `
                    <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-distill-msg-idx="${idx}">📌 提炼为团队铁律</button>
                  ` : ""}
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
            `).join("") : `
              <div class="recessed-box small muted">${isAdminView ? "点击上方推荐问题或右侧异常项一键拆解，或在下方直接输入问题。" : "点击上方推荐问题，或点右侧五维卡片「在左侧追问」快速复盘。"}</div>
            `}
          </div>

          ${proposalHtml}

          <form id="form-review-ask" style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
            <input class="input" style="flex:1; min-width:220px;" name="question" placeholder="${sess ? "继续追问…" : (isAdminView ? "输入问题（如：各投手近期短板与待办兑现率对比）" : "输入复盘问题（如：哪条素材最值得加预算、漏斗卡在哪）")}" required>
            <select id="sel-ask-mode" class="input" style="width:auto; padding:7px 10px; font-size:12px;">
              <option value="fast" ${STATE.reviewAskMode === "fast" ? "selected" : ""}>极速</option>
              <option value="deep" ${STATE.reviewAskMode !== "fast" ? "selected" : ""}>深度</option>
            </select>
            <button type="submit" class="lumi-btn lumi-btn--accent">发送</button>
            ${sess ? `<button type="button" id="btn-new-review-sess" class="lumi-btn">新会话</button>` : ""}
          </form>
        </div>

        <!-- Right: Standup Radar + Playbook (Admin) OR 5-Dimension Growth Cards (Buyer) -->
        ${isAdminView ? rightColumnHtml : coachingSectionHtml}
      </div>

      ${isAdminView ? coachingSectionHtml : ""}
    `;

    // Auto-poll once if background non-thinking prewarm is currently running
    clearTimeout(STATE.reviewWarmTimer);
    if (warmingNow) {
      STATE.reviewWarmTimer = setTimeout(async () => {
        if (STATE.activeTab !== "review_rules" && STATE.activeTab !== "my_review_growth") return;
        try {
          const rec = await api("/api/review/recommendations");
          STATE.reviewRecommendations = rec;
          const askInp = document.querySelector('#form-review-ask input[name="question"]');
          if (!askInp || !askInp.value.trim()) {
            renderReviewAndMemoryHub(isAdminView);
          }
        } catch (_) {}
      }, 3200);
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
            toast("已在后台启动刷新，完成后自动更新");
            renderReviewAndMemoryHub(isAdminView);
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
    if (newBtn) newBtn.addEventListener("click", () => { STATE.activeSession = null; renderReviewAndMemoryHub(isAdminView); });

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
    bindEvidenceClicks(main);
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

    main.innerHTML = `
      <!-- 0. Team Members & Sites Manager -->
      <div class="grid-2" id="team-site-manager">
        <div class="stage-box">
          <div class="row-between">
            <h2 class="section-title">投手账号管理</h2>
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
              <input class="input" name="password" placeholder="初始密码（默认 buyer123）" value="buyer123" required>
              <select class="input" name="site_id">
                <option value="">暂不绑定站点</option>
                ${sites.filter(s => s.is_active).map(s => `<option value="${esc(s.site_id)}">直接指派：${esc(s.site_display_name)}</option>`).join("")}
              </select>
            </div>
            <button type="submit" class="lumi-btn lumi-btn--accent lumi-btn--small" style="align-self:flex-start;">+ 新增投手</button>
          </form>
        </div>

        <div class="stage-box">
          <div class="row-between" style="flex-wrap:wrap; gap:6px;">
            <div>
              <h2 class="section-title">独立站、对客品牌(蓝V)与主责分配</h2>
              <div class="small muted">共牌验证期各站对客品牌可统一填 <code>VialCove</code>（过审域名仅给 Meta 看）；后续切换每人独立蓝V时，直接修改「对客品牌(蓝V)」并勾选「🔒独占蓝V防串牌」即可自动防串牌</div>
            </div>
            <span class="pill-tag">恒定结算周期：每日 00:00 美西(UTC-8) / 16:00 北京</span>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>站点</th><th>站点名称 / 对客品牌(蓝V) / Meta域名</th><th>日上限($)</th><th>受众年龄 / 斗篷版位</th><th>主责投手</th><th>状态</th><th>操作</th></tr></thead>
              <tbody>
                ${sites.map(s => `
                  <tr data-site-row="${esc(s.site_id)}">
                    <td class="mono"><strong>${esc(s.site_id)}</strong></td>
                    <td style="min-width:230px;">
                      <input class="input" style="padding:3px 6px; font-size:12px; margin-bottom:4px;" data-sf="site_display_name" value="${esc(s.site_display_name)}" title="内部站点显示名">
                      <div style="display:flex; gap:4px; align-items:center; margin-bottom:4px;">
                        <input class="input" style="flex:1; padding:3px 6px; font-size:12px;" data-sf="current_brand_name" value="${esc(s.current_brand_name || "VialCove")}" placeholder="对客品牌/蓝V名" title="给客户看的产品品牌 / 蓝V品牌名">
                        <input class="input mono" style="flex:1.15; padding:3px 6px; font-size:12px;" data-sf="active_clean_domain" value="${esc(s.active_clean_domain || "")}" placeholder="Meta过审域名" title="给 Meta 审核看的过审跳转域名">
                      </div>
                      <div><label class="small" title="开启后严格要求本站素材瓶贴/Logo必须为当前对客品牌，禁止混用共牌期 VialCove 或兄弟站品牌"><input type="checkbox" data-sf="enforce_exclusive_brand" ${s.enforce_exclusive_brand ? "checked" : ""}>🔒 独占蓝V防串牌（禁混用共牌/他站品牌）</label></div>
                    </td>
                    <td><input class="cell-edit" type="number" step="10" data-sf="daily_budget_cap_usd" value="${s.daily_budget_cap_usd}"></td>
                    <td>
                      <input class="input mono" style="width:86px; padding:3px 6px; font-size:12px; margin-bottom:3px;" data-sf="default_age_range" value="${esc(s.default_age_range || "30-65+")}" placeholder="30-65+">
                      <div><label class="small"><input type="checkbox" data-sf="has_cloak_enabled" ${(s.has_cloak_enabled !== 0 && s.has_cloak_enabled !== false) ? "checked" : ""}>斗篷锁移动版位</label></div>
                    </td>
                    <td>
                      <select class="input" style="width:118px; padding:4px 6px; font-size:12px;" data-sf="primary_user_id">
                        <option value="">(未指派)</option>
                        ${activeBuyers.map(b => `<option value="${esc(b.user_id)}" ${primaryBySite[s.site_id] === b.user_id ? "selected" : ""}>${esc(b.display_name)} (${esc(b.buyer_code)})</option>`).join("")}
                      </select>
                    </td>
                    <td>
                      <select class="input" style="width:128px; padding:3px 6px; font-size:12px; margin-bottom:3px;" data-sf="site_status">
                        <option value="ACTIVE" ${(s.site_status || "ACTIVE") === "ACTIVE" ? "selected" : ""}>正常在投 (ACTIVE)</option>
                        <option value="WARMING" ${s.site_status === "WARMING" ? "selected" : ""}>养站预热 (WARMING)</option>
                        <option value="RETIRED_LEGACY" ${s.site_status === "RETIRED_LEGACY" ? "selected" : ""}>历史老站只读</option>
                      </select>
                      <div><label class="small"><input type="checkbox" data-sf="is_active" ${s.is_active ? "checked" : ""}>启用</label></div>
                    </td>
                    <td><button type="button" class="lumi-btn lumi-btn--small" data-save-site="${esc(s.site_id)}">保存</button></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
          <form id="form-add-site" class="recessed-box">
            <div class="sub-title">新增独立站（支持共牌或独立蓝V品牌）</div>
            <div class="form-grid">
              <input class="input" name="site_display_name" placeholder="站点名称（如 阿杰主力站）" required>
              <input class="input" name="current_brand_name" placeholder="对客品牌/蓝V名（默认 VialCove）" value="VialCove" required>
              <input class="input" name="active_clean_domain" placeholder="Meta过审域名（如 dalhoben.com）" required>
              <input class="input" type="number" step="10" name="daily_budget_cap_usd" placeholder="日预算上限($)" value="250" required>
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
            <strong>👥 扩招投手工位翻译器：</strong>${esc(ht.verdict_cn || "")}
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

    document.getElementById("form-add-site").addEventListener("submit", async e => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = Object.fromEntries(fd.entries());
      body.daily_budget_cap_usd = Number(body.daily_budget_cap_usd || 250);
      body.has_cloak_enabled = fd.has("has_cloak_enabled") ? 1 : 0;
      body.enforce_exclusive_brand = fd.has("enforce_exclusive_brand") ? 1 : 0;
      try {
        const r = await api("/api/admin/sites", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
        await refreshWorkbenchData();
        toast(`已新增站点 ${r.site_id}`);
        renderAdminConfig();
      } catch (err) { toast(err.message); }
    });

    main.querySelectorAll("[data-save-site]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.saveSite;
        const tr = main.querySelector(`tr[data-site-row="${sid}"]`);
        const payload = { site_id: sid };
        tr.querySelectorAll("[data-sf]").forEach(inp => {
          const k = inp.dataset.sf;
          if (inp.type === "checkbox") payload[k] = inp.checked ? 1 : 0;
          else if (inp.type === "number") payload[k] = Number(inp.value || 250);
          else payload[k] = inp.value;
        });
        try {
          await api("/api/admin/sites", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
          await refreshWorkbenchData();
          toast(`站点 ${sid} 及排班绑定已更新`);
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
        toast("核算成本档已切换，净利与保本线已实时重算");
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

    return `
      <div class="stage-box" style="gap:10px;">
        <div class="row-between" style="flex-wrap:wrap; gap:8px;">
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <h2 class="section-title" style="margin:0;">🎯 今日推荐广告图</h2>
            <span class="pill-ok">${bundle.exploit_count ?? 0} 张稳妥主推 · ${bundle.explore_count ?? 0} 张新方向试水${Number(bundle.clone_count || 0) > 0 ? ` · 🏆 翻拍 ${bundle.clone_count} 张` : ""}</span>
          </div>
          <div class="chip-row">
            <select id="sel-rx-country" class="input" style="width:auto; padding:5px 10px;">
              ${countries.map(c => `<option value="${esc(c.country_code)}" ${curCountry === c.country_code ? "selected" : ""}>${esc(c.country_name_cn || c.country_code)}</option>`).join("")}
            </select>
            <button type="button" id="btn-generate-rx-batch" class="lumi-btn lumi-btn--accent lumi-btn--small" data-site-id="${esc(siteId)}">⚡ 重新生成推荐</button>
          </div>
        </div>

        ${list.length ? `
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
                plainWhy = `老客户验证过，容易出单（约 $${Math.round(Number(ev.realized_cps_usd))}/单）`;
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
        ` : `<div class="recessed-box small muted">点击【⚡ 重新生成推荐】生成今日广告图方案。</div>`}
      </div>
    `;
  }

  function renderVocGoldmineHtml(siteId) {
    const vd = STATE.vocData || {};
    const cats = vd.categories || [
      { code: "SHIPPING_CUSTOMS", label_cn: "清关与时效" },
      { code: "SHIPPING_FEE", label_cn: "海岛/运费" },
      { code: "PURITY_COA", label_cn: "纯度与 COA" },
      { code: "PAYMENT_DECLINE_TRUST", label_cn: "支付与信任" },
      { code: "PRICE_BUNDLE", label_cn: "批发阶梯价" },
      { code: "SPEC_PACKAGING", label_cn: "规格与包装" },
    ];
    const items = vd.items || [];
    const curTab = STATE.vocTab || "quick";

    return `
      <div class="stage-box" style="gap:10px;">
        <div class="row-between" style="flex-wrap:wrap; gap:6px;">
          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
            <h2 class="section-title" style="margin:0;">💬 客户原声录入</h2>
            <span class="pill-muted">${items.length} 条</span>
          </div>
          <div class="lumi-segmented-group" style="margin:0;">
            <button type="button" class="lumi-segmented-btn ${curTab === "quick" ? "is-active" : ""}" data-voc-tab="quick" style="padding:4px 10px; font-size:12px;">随手记</button>
            <button type="button" class="lumi-segmented-btn ${curTab === "batch" ? "is-active" : ""}" data-voc-tab="batch" style="padding:4px 10px; font-size:12px;">批量提炼</button>
          </div>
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

        ${items.length ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>市场</th><th>分类</th><th>客户原话</th><th>钩子</th><th>频次</th><th>操作</th></tr></thead>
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
        ` : ""}
      </div>
    `;
  }

  function bindPrescriptionAndVocEvents(root, siteId, rerenderFn) {
    root.querySelectorAll("[data-copy-rx-txt]").forEach(btn => {
      btn.addEventListener("click", () => copyText(btn.dataset.copyRxTxt, btn));
    });

    root.querySelector("#sel-rx-country")?.addEventListener("change", async e => {
      STATE.rxCountry = e.target.value;
      if (siteId) {
        try {
          STATE.rxBundle = await api(`/api/me/recommendations?site_id=${encodeURIComponent(siteId)}&country_code=${encodeURIComponent(STATE.rxCountry)}&auto_init=true`);
          rerenderFn();
        } catch (err) { toast(err.message); }
      }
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
            "正在执行 80% 稳健赢家 + 20% 探索钩子分层贝叶斯抽样…",
            "正在后台生成不撞车生图指令与本地化三槽位合规文案…",
          ],
        }, async () => {
          const tabAtStart = STATE.activeTab;
          STATE.rxBundle = await callAiAsync("/api/recommendations/generate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ site_id: sid, country_code: STATE.rxCountry || "US", batch_size: 4 }),
          }, `${sid} 生成 80/20 处方单`);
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

  function bindEvidenceClicks(root) {
    root.querySelectorAll("[data-evid]").forEach(el => {
      el.addEventListener("click", e => {
        e.stopPropagation();
        const trace = STATE.evidenceMap.get(el.dataset.evid);
        if (trace) openEvidenceDrawer(trace);
      });
    });
  }

  // ---- Global Event Listeners ----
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

  document.getElementById("btn-sync-site-truth")?.addEventListener("click", async () => {
    const btn = document.getElementById("btn-sync-site-truth");
    if (btn) btn.disabled = true;
    toast("正在调用独立站双桥同步最新洁净访客、意向与订单真值…");
    try {
      const res = await api("/api/store/sync-all", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ days: 7, mode: "last" }),
      });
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
      if (btn) btn.disabled = false;
    }
  });

  document.getElementById("btn-open-onboarding").addEventListener("click", openOnboardingDrawer);
  document.getElementById("btn-close-onboarding").addEventListener("click", () => document.getElementById("onboarding-drawer").classList.add("is-hidden"));
  document.getElementById("btn-close-evidence").addEventListener("click", () => document.getElementById("evidence-drawer").classList.add("is-hidden"));
  document.getElementById("btn-close-modal").addEventListener("click", closeModal);

  document.getElementById("evidence-drawer").addEventListener("click", e => { if (e.target.id === "evidence-drawer") e.target.classList.add("is-hidden"); });
  document.getElementById("onboarding-drawer").addEventListener("click", e => { if (e.target.id === "onboarding-drawer") e.target.classList.add("is-hidden"); });
  document.getElementById("global-modal").addEventListener("click", e => { if (e.target.id === "global-modal") closeModal(); });

  document.getElementById("admin-preview-select").addEventListener("change", async e => {
    if (e.target.value === "__MANAGE__") {
      STATE.previewUserId = "";
      syncAdminPreviewSelect();
      STATE.activeTab = "config";
      renderNavTabs();
      await switchTab("config");
      return;
    }
    STATE.previewUserId = e.target.value;
    STATE.activeTab = STATE.previewUserId ? "my_cockpit" : "overview";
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
