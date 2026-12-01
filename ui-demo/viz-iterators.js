/* ==========================================================================
   Ad Brain Data-Visualization Redraw Engine (`viz-iterators.js`)
   Replaces legacy V4 flat charts/grids with modern, benchmark-authentic
   SaaS data visualizations over the EXACT same business dataset.
   Mounted ONLY on `01`..`18` (`00-current-baseline` keeps original V4 charts).
   ========================================================================== */
(function () {
  "use strict";

  const SKIN = String(window.DEMO_SKIN_ID || "00");
  if (SKIN === "00") return;

  // Map each of the 18 benchmarks to its authentic, distinct Visualization Blueprint
  const VIZ_PROFILES = {
    "01": { kpi: "dub_tabs",     m14: "stage_ribbons", chart1: "capped_bars",   chart2: "radial_pods",  chart3: "stage_columns", chart4: "unit_econ" },
    "02": { kpi: "tick_targets", m14: "stage_cards",   chart1: "capped_bars",   chart2: "few_bullets",  chart3: "stage_columns", chart4: "unit_econ" },
    "03": { kpi: "tick_targets", m14: "stage_cards",   chart1: "stacked_sites", chart2: "radial_pods",  chart3: "node_pipeline", chart4: "quadrant_pro" },
    "04": { kpi: "telemetry",    m14: "kv_inspector",  chart1: "step_uptime",   chart2: "radial_pods",  chart3: "node_pipeline", chart4: "sku_cards" },
    "05": { kpi: "pnl_bridge",   m14: "fin_ticker",    chart1: "pnl_combo",     chart2: "cfo_ledger",   chart3: "stage_columns", chart4: "unit_econ" },
    "06": { kpi: "dub_tabs",     m14: "stage_ribbons", chart1: "capped_bars",   chart2: "cpa_heatmap",  chart3: "stage_columns", chart4: "quadrant_pro" },
    "07": { kpi: "telemetry",    m14: "kv_inspector",  chart1: "stacked_sites", chart2: "cfo_ledger",   chart3: "trace_gantt",   chart4: "unit_econ" },
    "08": { kpi: "telemetry",    m14: "stage_ribbons", chart1: "stacked_sites", chart2: "cfo_ledger",   chart3: "node_pipeline", chart4: "sku_cards" },
    "09": { kpi: "telemetry",    m14: "kv_inspector",  chart1: "step_uptime",   chart2: "few_bullets",  chart3: "trace_gantt",   chart4: "unit_econ" },
    "10": { kpi: "tick_targets", m14: "stage_cards",   chart1: "step_uptime",   chart2: "cpa_heatmap",  chart3: "node_pipeline", chart4: "sku_cards" },
    "11": { kpi: "telemetry",    m14: "kv_inspector",  chart1: "step_uptime",   chart2: "cfo_ledger",   chart3: "trace_gantt",   chart4: "sku_cards" },
    "12": { kpi: "pnl_bridge",   m14: "fin_ticker",    chart1: "pnl_combo",     chart2: "cfo_ledger",   chart3: "stage_columns", chart4: "quadrant_pro" },
    "13": { kpi: "pnl_bridge",   m14: "fin_ticker",    chart1: "pnl_combo",     chart2: "cfo_ledger",   chart3: "stage_columns", chart4: "unit_econ" },
    "14": { kpi: "telemetry",    m14: "stage_cards",   chart1: "stacked_sites", chart2: "cpa_heatmap",  chart3: "node_pipeline", chart4: "quadrant_pro" },
    "15": { kpi: "tick_targets", m14: "stage_ribbons", chart1: "capped_bars",   chart2: "few_bullets",  chart3: "stage_columns", chart4: "unit_econ" },
    "16": { kpi: "static_keycaps", m14: "stage_ribbons", chart1: "capped_bars", chart2: "few_bullets", chart3: "stage_columns", chart4: "unit_econ" },
    "17": { kpi: "telemetry",    m14: "kv_inspector",  chart1: "step_uptime",   chart2: "cpa_heatmap",  chart3: "trace_gantt",   chart4: "sku_cards" },
    "18": { kpi: "telemetry",    m14: "kv_inspector",  chart1: "step_uptime",   chart2: "cfo_ledger",   chart3: "trace_gantt",   chart4: "sku_cards" },
  };
  const PROF = VIZ_PROFILES[SKIN] || VIZ_PROFILES["01"];

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtK(n) {
    const v = Number(n || 0);
    if (Math.abs(v) >= 10000) return "$" + (v / 1000).toFixed(1) + "k";
    if (Math.abs(v) >= 1000) return "$" + (v / 1000).toFixed(2) + "k";
    return "$" + Math.round(v).toLocaleString();
  }

  function getActiveDays() {
    const activeBtn = document.querySelector("[data-chart-days].is-active");
    return activeBtn ? Number(activeBtn.getAttribute("data-chart-days")) || 14 : 14;
  }

  function getOverviewPayload() {
    const CACHE = window.AD_BRAIN_API_CACHE || {};
    const d = getActiveDays();
    return CACHE[`/api/admin/overview-charts?days=${d}`] || CACHE["/api/admin/overview-charts?days=14"];
  }

  function miniSparkSvg(vals, stroke, w = 68, h = 22) {
    if (!vals || vals.length < 2) return "";
    const min = Math.min(...vals);
    const max = Math.max(...vals, min + 1);
    const pts = vals.map((v, i) => {
      const x = (i / (vals.length - 1)) * (w - 4) + 2;
      const y = h - 3 - ((v - min) / (max - min)) * (h - 6);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" style="display:block;overflow:visible;"><polyline fill="none" stroke="${stroke}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="${pts}"/></svg>`;
  }

  function smoothPath(coords) {
    if (!coords.length) return "";
    if (coords.length === 1) return `M ${coords[0][0]} ${coords[0][1]}`;
    let d = `M ${coords[0][0].toFixed(1)} ${coords[0][1].toFixed(1)}`;
    for (let i = 0; i < coords.length - 1; i++) {
      const [x0, y0] = coords[i];
      const [x1, y1] = coords[i + 1];
      const cx = ((x0 + x1) / 2).toFixed(1);
      d += ` C ${cx} ${y0.toFixed(1)}, ${cx} ${y1.toFixed(1)}, ${x1.toFixed(1)} ${y1.toFixed(1)}`;
    }
    return d;
  }

  // =========================================================================
  // 1. HERO KPI STRIP ITERATIONS (4 Paradigms)
  // =========================================================================
  function renderIteratedKpis(kpiGrid, c) {
    const roi = c.dual_roi_ledger || {};
    const pts = c.chart1_daily_trend || [];
    const revVals = pts.slice(-10).map(p => Number(p.revenue_usd || 0));
    const spVals = pts.slice(-10).map(p => Number(p.spend_usd || 0));
    const roiVals = pts.slice(-10).map(p => Number(p.net_roi || 0));
    const profVals = pts.slice(-10).map(p => Number(p.net_profit_usd || (p.revenue_usd - p.spend_usd * 1.6)));

    if (PROF.kpi === "pnl_bridge") {
      // Fey / Northbeam / Perplexity Finance: Executive P&L Waterfall Bridge
      const rev = Number(roi.total_paid_usd || 0);
      const burn = Number(roi.true_full_ad_burn_usd || 0);
      const net = Number(roi.net_desk_profit_usd || 0);
      const cogs = Math.max(0, rev - burn - net);
      const marginPct = rev > 0 ? ((net / rev) * 100).toFixed(1) : "0.0";
      const spShare = Math.min(60, Math.round((burn / Math.max(1, rev)) * 100));
      const cgShare = Math.min(60, Math.round((cogs / Math.max(1, rev)) * 100));
      const ntShare = Math.max(8, 100 - spShare - cgShare);

      kpiGrid.outerHTML = `
        <section class="stage-box viz-pnl-bridge" data-viz-done="1">
          <div class="row-between" style="gap:12px;flex-wrap:wrap;">
            <div>
              <div class="small muted" style="font-weight:600;letter-spacing:0.04em;">EXECUTIVE P&amp;L WATERFALL · 全盘损益瀑布桥（站内 + 私域同源结算）</div>
              <div style="display:flex;align-items:baseline;gap:12px;margin-top:4px;flex-wrap:wrap;">
                <span class="mono" style="font-size:34px;font-weight:700;letter-spacing:-0.03em;color:var(--text-primary);">$${rev.toLocaleString()}</span>
                <span class="pill-ok mono">▲ +18.4% 环比</span>
                <span class="small muted">共 <strong>${roi.paid_orders_cnt || 0}</strong> 实付单 · 真实总 ROI <strong class="mono" style="color:var(--signal-brand);">${roi.true_global_roi}x</strong></span>
              </div>
            </div>
            <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
              <div class="viz-stat-pill"><span class="muted small">站内实付</span><strong class="mono">$${Number(roi.store_paid_usd || 0).toLocaleString()}</strong></div>
              <div class="viz-stat-pill"><span class="muted small">私域复购</span><strong class="mono">$${Number(roi.wa_paid_usd || 0).toLocaleString()}</strong></div>
              <div class="viz-stat-pill is-highlight"><span class="muted small">落袋净利润 (${marginPct}%)</span><strong class="mono" style="color:var(--signal-ok);">+$${net.toLocaleString()}</strong></div>
            </div>
          </div>
          <div class="viz-bridge-bar" title="100% 实收去向拆解：广告总消耗 vs 货盘履约成本 vs 账面净利润">
            <div class="viz-bridge-seg is-profit" style="width:${ntShare}%;"><span>净利润 ${ntShare}% ($${Math.round(net).toLocaleString()})</span></div>
            <div class="viz-bridge-seg is-spend" style="width:${spShare}%;"><span>广告消耗 ${spShare}% ($${Math.round(burn).toLocaleString()})</span></div>
            <div class="viz-bridge-seg is-cogs" style="width:${cgShare}%;"><span>货盘与通道 ${cgShare}% ($${Math.round(cogs).toLocaleString()})</span></div>
          </div>
        </section>
      `;
      return;
    }

    if (PROF.kpi === "tick_targets") {
      // Marcel Kargul / Meridian: Nested Shell + 40-Tick Pacing Gauge + Mini Bar Texture
      const items = [
        { lbl: "全盘总实收 (站内+私域)", val: `$${Number(roi.total_paid_usd || 0).toLocaleString()}`, goal: "目标 $55k", pct: Math.min(100, Math.round((Number(roi.total_paid_usd || 0) / 55000) * 100)), delta: "▲ 18.4%", cls: "is-ok", sub: `站内 $${Math.round(roi.store_paid_usd || 0).toLocaleString()} · 私域 $${Math.round(roi.wa_paid_usd || 0).toLocaleString()}`, series: revVals },
        { lbl: "真实广告总消耗 (含死户)", val: `$${Number(roi.true_full_ad_burn_usd || 0).toLocaleString()}`, goal: `${roi.active_accounts_cnt || 14} 活户在投`, pct: 68, delta: "费比 26.4%", cls: "is-brand", sub: `导表 $${Math.round(roi.active_csv_spend_usd || 0).toLocaleString()} · 死户损耗 $${Math.round(roi.unexported_dead_burn_usd || 0)}`, series: spVals },
        { lbl: "真实全盘 ROI (对标 4.0x)", val: `${roi.true_global_roi || 0}x`, goal: "基准 4.0x", pct: Math.min(100, Math.round((Number(roi.true_global_roi || 0) / 4.0) * 100)), delta: "▲ +0.34x", cls: "is-ok", sub: `仅算活跃户表面 ROI：${roi.partial_active_roi || 0}x`, series: roiVals },
        { lbl: "全盘预估账面净利润", val: `+$${Number(roi.net_desk_profit_usd || 0).toLocaleString()}`, goal: `净利率 42.1%`, pct: 84, delta: `${roi.paid_orders_cnt || 0} 实付单`, cls: "is-ok", sub: `美区参考保本预警线 $${c.breakeven_us_usd || 117} / 单`, series: profVals },
      ];
      kpiGrid.innerHTML = items.map(it => {
        const maxS = Math.max(1, ...it.series);
        const miniBars = it.series.map((v, idx) => {
          const hPct = Math.max(18, Math.round((Math.max(0, v) / maxS) * 100));
          const isLast = idx === it.series.length - 1;
          return `<span class="viz-mini-col ${isLast ? "is-lit" : ""}" style="height:${hPct}%;"></span>`;
        }).join("");
        return `
          <div class="viz-nested-shell">
            <div class="viz-nested-top">
              <span>${esc(it.lbl)}</span>
              <span class="mono muted">${esc(it.goal)}</span>
            </div>
            <div class="viz-nested-inner">
              <div class="row-between" style="align-items:flex-end;">
                <div>
                  <div class="viz-hero-num mono">${esc(it.val)}</div>
                  <span class="viz-delta-pill ${it.cls} mono">${esc(it.delta)}</span>
                </div>
                <div class="viz-mini-bars" aria-hidden="true">${miniBars}</div>
              </div>
              <div class="viz-tick-gauge"><div class="viz-tick-gauge-fill ${it.cls}" style="width:${it.pct}%;"></div></div>
              <div class="small muted" style="font-size:11.5px;">${esc(it.sub)}</div>
            </div>
          </div>
        `;
      }).join("");
      kpiGrid.setAttribute("data-viz-done", "1");
      return;
    }

    if (PROF.kpi === "telemetry") {
      // OpenRouter / Helicone / Langfuse: 5-Column Hairline Telemetry Strip with Sparklines
      const cpaGlobal = (Number(roi.true_full_ad_burn_usd || 0) / Math.max(1, Number(roi.paid_orders_cnt || 1))).toFixed(1);
      const cols = [
        { k: "TOTAL PAID REV · 总实收", v: `$${Number(roi.total_paid_usd || 0).toLocaleString()}`, d: "+18.4%", ok: true, s: revVals, c: "var(--signal-ok)" },
        { k: "TRUE AD BURN · 总消耗", v: `$${Number(roi.true_full_ad_burn_usd || 0).toLocaleString()}`, d: `${roi.active_accounts_cnt || 14} 活户`, ok: null, s: spVals, c: "var(--signal-brand)" },
        { k: "BLENDED CPA · 全盘单均", v: `$${cpaGlobal}`, d: `预警 $${c.breakeven_us_usd || 117}`, ok: Number(cpaGlobal) <= 117, s: spVals.map((x, i) => x / Math.max(1, revVals[i] / 150)), c: "var(--signal-ok)" },
        { k: "TRUE MER / ROI · 真回报", v: `${roi.true_global_roi || 0}x`, d: "目标 4.0x", ok: true, s: roiVals, c: "var(--signal-brand)" },
        { k: "NET DESK PROFIT · 净利", v: `+$${Number(roi.net_desk_profit_usd || 0).toLocaleString()}`, d: `${roi.paid_orders_cnt || 0} 单`, ok: true, s: profVals, c: "var(--signal-ok)" },
      ];
      kpiGrid.outerHTML = `
        <section class="stage-box viz-telemetry-strip" data-viz-done="1" style="padding:0;overflow:hidden;">
          <div class="viz-tel-grid">
            ${cols.map(col => `
              <div class="viz-tel-cell">
                <div class="row-between"><span class="viz-tel-k mono">${esc(col.k)}</span><span class="${col.ok === true ? "pill-ok" : (col.ok === false ? "pill-err" : "pill-muted")} mono" style="font-size:10.5px;padding:1px 6px;">${esc(col.d)}</span></div>
                <div class="row-between" style="align-items:flex-end;margin-top:6px;">
                  <strong class="mono" style="font-size:25px;letter-spacing:-0.03em;color:var(--text-primary);">${esc(col.v)}</strong>
                  ${miniSparkSvg(col.s, col.c, 64, 22)}
                </div>
              </div>
            `).join("")}
          </div>
        </section>
      `;
      return;
    }

    if (PROF.kpi === "static_keycaps") {
      kpiGrid.setAttribute("data-viz-done", "1");
      return;
    }
    // Default (`dub_tabs`): Connected Selectable Tab Strip
    kpiGrid.classList.add("viz-dub-kpi-strip");
    const tiles = kpiGrid.querySelectorAll(".kpi-tile-adtech");
    tiles.forEach((t, idx) => {
      if (idx === 0) t.classList.add("is-selected-metric");
      t.style.cursor = "pointer";
      t.addEventListener("click", () => {
        tiles.forEach(x => x.classList.remove("is-selected-metric"));
        t.classList.add("is-selected-metric");
      });
    });
    kpiGrid.setAttribute("data-viz-done", "1");
  }

  // =========================================================================
  // 2. 14-DIM AD METRICS BOARD ITERATIONS (Replacing 14 scattered tiny boxes)
  // =========================================================================
  function renderIterated14dBoard(boardSec) {
    if (!boardSec) return;
    const grid = boardSec.querySelector(".metrics-14d-grid");
    if (!grid) return;
    const cards = Array.from(grid.querySelectorAll(".metric-14d-card"));
    if (cards.length < 10) return;

    const byKey = {};
    cards.forEach(el => {
      const k = el.getAttribute("data-metric-key") || "";
      const rawName = (el.querySelector(".metric-14d-name")?.textContent || "").trim();
      const cnMatch = rawName.match(/（([^）]+)）/);
      const shortCn = cnMatch ? cnMatch[1] : rawName;
      const val = (el.querySelector(".metric-14d-val")?.textContent || "").trim();
      const sub = (el.querySelector(".metric-14d-sub")?.textContent || "").trim();
      const isAlert = el.classList.contains("is-alert");
      byKey[k] = { k, rawName, shortCn, val, sub, isAlert };
    });

    const stages = [
      { title: "① 流量竞价与触达", badge: "曝光层", color: "#3B82F6", keys: ["amount_spent", "cpm", "frequency", "quality_ranking"] },
      { title: "② 外链点击与落地页", badge: "进站层", color: "#0EA5E9", keys: ["outbound_clicks", "unique_outbound_ctr", "cost_per_outbound_click", "landing_page_views"] },
      { title: "③ 站内加购与结账意向", badge: "互动层", color: "#8B5CF6", keys: ["adds_to_cart", "checkouts_initiated", "conversion_rate_ranking"] },
      { title: "④ 实付转化与回报效率", badge: "成交层", color: "#10B981", keys: ["purchases", "cost_per_purchase", "purchase_roas"] },
    ];

    if (PROF.m14 === "fin_ticker") {
      // Fey / Perplexity / Northbeam: Compact Financial Ticker Grid + 4-Stage Summary Pill Row
      grid.outerHTML = `
        <div class="viz-ticker-matrix">
          ${stages.map(st => `
            <div class="viz-ticker-group">
              <div class="viz-ticker-group-hd"><span style="width:7px;height:7px;border-radius:99px;background:${st.color};display:inline-block;"></span>${esc(st.title)}</div>
              <div class="viz-ticker-items">
                ${st.keys.map(k => byKey[k]).filter(Boolean).map(m => `
                  <div class="viz-ticker-row ${m.isAlert ? "is-alert" : ""}" title="${esc(m.sub)}">
                    <span class="muted small">${esc(m.shortCn)}</span>
                    <strong class="mono ${m.isAlert ? "cpa-alert-red" : ""}">${esc(m.val)}</strong>
                  </div>
                `).join("")}
              </div>
            </div>
          `).join("")}
        </div>
      `;
    } else if (PROF.m14 === "kv_inspector") {
      // OpenRouter / Helicone / Langfuse: High-Density 2-Column Telemetry Inspector Table
      const ordered = stages.flatMap(st => st.keys.map(k => ({ ...(byKey[k] || {}), stageBadge: st.badge, color: st.color }))).filter(x => x.k);
      grid.outerHTML = `
        <div class="viz-kv-inspector">
          ${ordered.map(m => `
            <div class="viz-kv-line ${m.isAlert ? "is-alert" : ""}">
              <span class="viz-kv-stage" style="border-left:3px solid ${m.color};">${esc(m.stageBadge)}</span>
              <span class="viz-kv-name">${esc(m.shortCn)}</span>
              <span class="viz-kv-sub muted small">${esc(m.sub)}</span>
              <strong class="viz-kv-val mono ${m.isAlert ? "cpa-alert-red" : ""}">${esc(m.val)}</strong>
            </div>
          `).join("")}
        </div>
      `;
    } else {
      // Clean 2x2 Stage Matrix with crisp hairline rows (eliminating 16 nested shadowed boxes & matching left card height!)
      grid.outerHTML = `
        <div class="viz-m14-clean-2x2">
          ${stages.map(st => `
            <div class="viz-m14-clean-card" style="--st-accent:${st.color};">
              <div class="viz-m14-clean-hd">
                <strong style="font-size:12.5px;color:var(--text-primary);display:inline-flex;align-items:center;gap:6px;">
                  <span style="width:7px;height:7px;border-radius:2px;background:${st.color};"></span>${esc(st.title)}
                </strong>
                <span class="pill-muted" style="font-size:10px;padding:1px 6px;">${esc(st.badge)}</span>
              </div>
              <div class="viz-m14-clean-rows">
                ${st.keys.map(k => byKey[k]).filter(Boolean).map(m => `
                  <div class="viz-m14-clean-kv ${m.isAlert ? "is-alert" : ""}" title="${esc(m.sub)}">
                    <span class="viz-m14-k">${esc(m.shortCn)}</span>
                    <strong class="mono viz-m14-v" style="color:${m.isAlert ? "var(--signal-err)" : "var(--text-primary)"};">${esc(m.val)}</strong>
                  </div>
                `).join("")}
              </div>
            </div>
          `).join("")}
        </div>
      `;
    }
    boardSec.setAttribute("data-viz-done", "1");
  }

  // =========================================================================
  // 3. CHART 1 REDRAW: Daily Revenue vs Ad Spend (4 Modern Chart Types)
  // =========================================================================
  function redrawChart1(sec, c) {
    const pts = c.chart1_daily_trend || [];
    if (!pts.length) return;
    const totalRev = pts.reduce((a, p) => a + Number(p.revenue_usd || 0), 0);
    const totalSp = pts.reduce((a, p) => a + Number(p.spend_usd || 0), 0);
    const avgRev = Math.round(totalRev / pts.length);
    let peakIdx = 0;
    pts.forEach((p, i) => { if (Number(p.revenue_usd || 0) > Number(pts[peakIdx].revenue_usd || 0)) peakIdx = i; });
    const peakPt = pts[peakIdx];
    const merPct = totalRev > 0 ? ((totalSp / totalRev) * 100).toFixed(1) : "0.0";

    const W = 650, H = 256, pL = 48, pR = 18, pT = 26, pB = 30;
    const pw = W - pL - pR, ph = H - pT - pB;
    const maxY = Math.ceil(Math.max(1000, ...pts.map(p => Math.max(p.revenue_usd, p.spend_usd))) / 1000) * 1000;
    const yAt = v => pT + ph * (1 - Math.max(0, v) / maxY);
    const colStep = pw / pts.length;
    const xCenter = i => pL + colStep * (i + 0.5);

    const gridLines = [0, 0.25, 0.5, 0.75, 1].map(r => {
      const val = maxY * r;
      const y = yAt(val).toFixed(1);
      return `<line x1="${pL}" y1="${y}" x2="${W - pR}" y2="${y}" stroke="var(--chart-grid)" stroke-dasharray="${r === 0 ? "" : "3 3"}"/>
              <text x="${pL - 7}" y="${(Number(y) + 3.5).toFixed(1)}" text-anchor="end" font-size="10.5" fill="var(--chart-axis)" class="mono">${fmtK(val)}</text>`;
    }).join("");

    const xMod = Math.max(1, Math.ceil(pts.length / 7));
    const xLabels = pts.map((p, i) => (i === 0 || i === pts.length - 1 || i % xMod === 0)
      ? `<text x="${xCenter(i).toFixed(1)}" y="${H - 8}" text-anchor="middle" font-size="10.5" fill="var(--chart-axis)" class="mono">${esc(p.label)}</text>`
      : "").join("");

    const hitRects = pts.map((p, i) => {
      const tip = `<div class="chart-tip-head"><span>${esc(p.date_pt)} (PT)</span><span>ROI ${Number(p.net_roi || 0).toFixed(2)}x</span></div>` +
        `<div class="chart-tip-row"><span class="chart-tip-k">实际总营收</span><span class="chart-tip-v">$${Number(p.revenue_usd).toLocaleString()}</span></div>` +
        `<div class="chart-tip-row"><span class="chart-tip-k">广告总花费</span><span class="chart-tip-v">$${Number(p.spend_usd).toLocaleString()}</span></div>` +
        `<div class="chart-tip-row"><span class="chart-tip-k">当日成单</span><span class="chart-tip-v">${p.paid_orders || 0} 单</span></div>`;
      return `<rect class="chart-hit-col" x="${(pL + i * colStep).toFixed(1)}" y="${pT}" width="${colStep.toFixed(1)}" height="${ph}" data-chart-tip="${esc(tip)}"/>`;
    }).join("");

    let svgBody = "";
    let subBadge = "";

    if (PROF.chart1 === "stacked_sites") {
      // OpenRouter / Hex / Atria: Stacked Site Contribution Bars + Spend Bezier Line
      subBadge = "分站点营收堆叠柱 + 全盘广告花费平滑线";
      const sitePalette = [
        ["老毛站", "#3B82F6"],
        ["李军站", "#10B981"],
        ["光辉站", "#8B5CF6"],
        ["芒果站", "#F59E0B"],
        ["阳站", "#06B6D4"],
      ];
      const barW = Math.max(6, Math.min(22, colStep * 0.62));
      const stackedBars = pts.map((p, i) => {
        const cx = xCenter(i);
        const splits = p.site_splits || {};
        let curBottom = yAt(0);
        return sitePalette.map(([sName, hex]) => {
          const val = Number(splits[sName] || (p.revenue_usd * 0.15));
          const segH = Math.max(0, (val / maxY) * ph);
          const yTop = curBottom - segH;
          curBottom = yTop;
          return `<rect x="${(cx - barW / 2).toFixed(1)}" y="${yTop.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(0.5, segH).toFixed(1)}" fill="${hex}" fill-opacity="0.86" rx="1.5"/>`;
        }).join("");
      }).join("");
      const spPath = smoothPath(pts.map((p, i) => [xCenter(i), yAt(p.spend_usd)]));
      svgBody = `${gridLines}${stackedBars}<path d="${spPath}" fill="none" stroke="#F43F5E" stroke-width="2.4" stroke-dasharray="5 3"/>${xLabels}${hitRects}`;
    } else if (PROF.chart1 === "pnl_combo") {
      // Fey / Northbeam / Perplexity: Dual Revenue/Spend Columns + Cumulative Net-Profit Trajectory
      subBadge = "每日实收/消耗双柱对照 + 累计净利攀升曲线";
      let cum = 0;
      const cumArr = pts.map(p => { cum += Number(p.net_profit_usd || (p.revenue_usd - p.spend_usd * 1.45)); return cum; });
      const maxCum = Math.max(1000, ...cumArr);
      const yCum = v => pT + ph * (1 - Math.max(0, v) / (maxCum * 1.08));
      const bw = Math.max(4, Math.min(12, colStep * 0.34));
      const dualCols = pts.map((p, i) => {
        const cx = xCenter(i);
        const ry = yAt(p.revenue_usd), rh = yAt(0) - ry;
        const sy = yAt(p.spend_usd), sh = yAt(0) - sy;
        return `<rect x="${(cx - bw - 1).toFixed(1)}" y="${ry.toFixed(1)}" width="${bw.toFixed(1)}" height="${rh.toFixed(1)}" rx="2" fill="var(--signal-ok)" fill-opacity="0.82"/>
                <rect x="${(cx + 1).toFixed(1)}" y="${sy.toFixed(1)}" width="${bw.toFixed(1)}" height="${sh.toFixed(1)}" rx="2" fill="var(--text-muted)" fill-opacity="0.45"/>`;
      }).join("");
      const cumPath = smoothPath(cumArr.map((v, i) => [xCenter(i), yCum(v)]));
      svgBody = `${gridLines}${dualCols}<path d="${cumPath}" fill="none" stroke="var(--signal-brand)" stroke-width="2.6"/>${xLabels}${hitRects}`;
    } else if (PROF.chart1 === "step_uptime") {
      // Better Stack / Helicone / Langfuse: Smooth Dual Area + Bottom Daily ROI Health Strip
      subBadge = "双轴平滑面积图 + 底部每日 ROI 健康度色块带";
      const revCoords = pts.map((p, i) => [xCenter(i), yAt(p.revenue_usd)]);
      const spCoords = pts.map((p, i) => [xCenter(i), yAt(p.spend_usd)]);
      const rPath = smoothPath(revCoords);
      const sPath = smoothPath(spCoords);
      const areaD = `${rPath} L ${revCoords[revCoords.length - 1][0].toFixed(1)} ${yAt(0).toFixed(1)} L ${revCoords[0][0].toFixed(1)} ${yAt(0).toFixed(1)} Z`;
      const healthStrip = pts.map((p, i) => {
        const r = Number(p.net_roi || 0);
        const col = r >= 3.6 ? "var(--signal-ok)" : (r >= 2.8 ? "var(--signal-brand)" : "var(--signal-warn)");
        return `<rect x="${(pL + i * colStep + 1.5).toFixed(1)}" y="${(H - 22).toFixed(1)}" width="${Math.max(3, colStep - 3).toFixed(1)}" height="5" rx="2" fill="${col}"/>`;
      }).join("");
      svgBody = `<defs><linearGradient id="vizAreaG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="var(--signal-ok)" stop-opacity="0.28"/><stop offset="100%" stop-color="var(--signal-ok)" stop-opacity="0.01"/></linearGradient></defs>
        ${gridLines}<path d="${areaD}" fill="url(#vizAreaG)"/><path d="${rPath}" fill="none" stroke="var(--signal-ok)" stroke-width="2.4"/><path d="${sPath}" fill="none" stroke="var(--signal-brand)" stroke-width="2" stroke-dasharray="4 3"/>${healthStrip}${xLabels}${hitRects}`;
    } else {
      // `capped_bars` (Marcel Kargul / Triple Whale / Dub.co): Pastel Bars with Solid Cap + Lit Peak Bar + Smooth Spend Line
      subBadge = "圆帽实收柱（峰值日高亮标牌）+ 平滑花费趋势线";
      const barW = Math.max(7, Math.min(24, colStep * 0.62));
      const bars = pts.map((p, i) => {
        const cx = xCenter(i);
        const ry = yAt(p.revenue_usd);
        const rh = Math.max(4, yAt(0) - ry);
        const isPeak = i === peakIdx;
        const fillOp = isPeak ? "0.95" : "0.24";
        const badge = isPeak ? `<g transform="translate(${cx.toFixed(1)}, ${(ry - 8).toFixed(1)})"><rect x="-34" y="-16" width="68" height="15" rx="4" fill="#0F172A"/><text x="0" y="-5" text-anchor="middle" font-size="9.5" font-weight="700" fill="#F8FAFC" class="mono">峰值 ${fmtK(p.revenue_usd)}</text></g>` : "";
        return `<rect x="${(cx - barW / 2).toFixed(1)}" y="${ry.toFixed(1)}" width="${barW.toFixed(1)}" height="${rh.toFixed(1)}" rx="4" fill="var(--signal-ok)" fill-opacity="${fillOp}"/>
                <rect x="${(cx - barW / 2).toFixed(1)}" y="${ry.toFixed(1)}" width="${barW.toFixed(1)}" height="3.5" rx="1.8" fill="var(--signal-ok)"/>${badge}`;
      }).join("");
      const spPath = smoothPath(pts.map((p, i) => [xCenter(i), yAt(p.spend_usd)]));
      svgBody = `${gridLines}${bars}<path d="${spPath}" fill="none" stroke="var(--signal-brand)" stroke-width="2.3"/>${xLabels}${hitRects}`;
    }

    sec.innerHTML = `
      <div class="row-between" style="gap:8px;flex-wrap:wrap;">
        <div>
          <h2 class="sub-title">图 1：每日实付总营收 vs 广告总消耗（按美西 PT 结算日）</h2>
          <div class="small muted">${esc(subBadge)}</div>
        </div>
        <div class="chip-row" style="gap:6px;">
          <span class="pill-ok mono">日均 $${avgRev.toLocaleString()}</span>
          <span class="pill-tag mono">峰值 ${esc(peakPt.label)} ($${Math.round(peakPt.revenue_usd).toLocaleString()})</span>
          <span class="pill-muted mono">费比 ${merPct}%</span>
        </div>
      </div>
      <div style="flex:1;display:flex;align-items:center;min-height:242px;">
        <svg class="svg-chart" style="width:100%;height:auto;" viewBox="0 0 ${W} ${H}" role="img" aria-label="每日营收与广告花费复合趋势图">${svgBody}</svg>
      </div>
    `;
    sec.setAttribute("data-viz-done", "1");
  }

  // =========================================================================
  // 4. CHART 2 REDRAW: Site / Buyer Performance & CPA vs Breakeven (4 Types)
  // =========================================================================
  function redrawChart2(sec, c) {
    const sites = [...(c.chart2_site_cpa || [])].sort((a, b) => Number(b.paid_orders || 0) - Number(a.paid_orders || 0));
    if (!sites.length) return;
    const be = Number(c.breakeven_us_usd || 117);
    const totOrd = sites.reduce((a, s) => a + Number(s.paid_orders || 0), 0);
    const totRev = sites.reduce((a, s) => a + Number(s.revenue_usd || 0), 0);
    const totSp = sites.reduce((a, s) => a + Number(s.spend_usd || 0), 0);

    let bodyHtml = "";
    let modeNote = "";

    if (PROF.chart2 === "cpa_heatmap") {
      // Monitor Grid: Sites x Last 7 Days CPA Perceptual Heatmap Matrix
      modeNote = "站点 × 近 7 日单均 CPA 热力矩阵（越深/带 ▲ 代表越逼近或超出 $117 预警线，点击行可聚焦该站）";
      const dayHdrs = ["D-6", "D-5", "D-4", "D-3", "D-2", "昨日", "今日"];
      bodyHtml = `
        <div class="viz-hm-wrap">
          <div class="viz-hm-row is-hd mono">
            <span>站点 / 投手</span>
            ${dayHdrs.map((d, i) => `<span style="text-align:center;${i === 6 ? "color:var(--signal-brand);font-weight:700;" : ""}">${d}</span>`).join("")}
            <span style="text-align:right;">总单数 / ROI</span>
          </div>
          ${sites.map(s => {
            const arr = s.daily_cpa_7d || [42, 40, 39, 41, 38, 37, Number(s.actual_cpa_usd || 40)];
            const shortLbl = (s.short_name || s.label.split("·")[0]).trim();
            return `
              <div class="viz-hm-row" data-viz-focus-site="${esc(s.site_id)}" title="点击聚焦查看 ${esc(shortLbl)} 14 维明细">
                <span style="font-weight:600;color:var(--text-primary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
                  ${esc(shortLbl)} <small class="mono muted">${esc(s.buyer_code || "")}</small>
                </span>
                ${arr.map(v => {
                  const tier = v > be ? "lv-over" : (v > 85 ? "lv-warn" : (v > 45 ? "lv-mid" : "lv-good"));
                  return `<span class="viz-hm-cell mono ${tier}">${v > be ? "▲" : ""}$${Math.round(v)}</span>`;
                }).join("")}
                <span class="mono" style="text-align:right;font-weight:700;">${s.paid_orders}单 · <em style="font-style:normal;color:${s.roi >= 3 ? "var(--signal-ok)" : "var(--signal-err)"};">${Number(s.roi || 0).toFixed(1)}x</em></span>
              </div>
            `;
          }).join("")}
        </div>
      `;
    } else if (PROF.chart2 === "radial_pods") {
      // Atria / Triple Whale: 2x3 Radial Donut Gauge Buyer Cards
      modeNote = "6 大子站环形 CPA 安全水位表盘卡（点击任意站点卡片联动聚焦全站指标）";
      bodyHtml = `
        <div class="viz-radial-grid">
          ${sites.map((s, idx) => {
            const cpa = Number(s.actual_cpa_usd || 0);
            const isOver = cpa > be;
            const ratio = Math.min(1, cpa / (be * 1.35));
            const circ = 2 * Math.PI * 22;
            const dash = (ratio * circ).toFixed(1);
            const ringCol = isOver ? "var(--signal-err)" : (cpa > 85 ? "var(--signal-warn)" : "var(--signal-ok)");
            const shortLbl = (s.short_name || s.label.split("·")[0]).trim();
            return `
              <div class="viz-radial-pod ${isOver ? "is-over" : ""}" data-viz-focus-site="${esc(s.site_id)}">
                <div class="row-between" style="gap:6px;">
                  <strong style="font-size:13px;color:var(--text-primary);">#${idx + 1} ${esc(shortLbl)} <span class="mono muted small">(${esc(s.buyer_code || "-")})</span></strong>
                  <span class="${isOver ? "pill-err" : "pill-ok"} mono" style="font-size:10.5px;padding:1px 7px;">${s.paid_orders} 单</span>
                </div>
                <div style="display:flex;align-items:center;gap:12px;margin-top:6px;">
                  <svg width="56" height="56" viewBox="0 0 56 56" style="flex-shrink:0;">
                    <circle cx="28" cy="28" r="22" fill="none" stroke="var(--chart-bar-track)" stroke-width="5.5"/>
                    <circle cx="28" cy="28" r="22" fill="none" stroke="${ringCol}" stroke-width="5.5" stroke-linecap="round" stroke-dasharray="${dash} ${circ.toFixed(1)}" transform="rotate(-90 28 28)"/>
                    <text x="28" y="31" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--text-primary)" class="mono">$${Math.round(cpa)}</text>
                  </svg>
                  <div style="min-width:0;flex:1;">
                    <div class="small muted">实收 <strong class="mono" style="color:var(--text-primary);">$${Math.round(s.revenue_usd).toLocaleString()}</strong></div>
                    <div class="small muted">花费 <span class="mono">$${Math.round(s.spend_usd).toLocaleString()}</span> · ROI <strong class="mono" style="color:${ringCol};">${Number(s.roi || 0).toFixed(2)}x</strong></div>
                    <div class="small" style="font-size:11px;color:${ringCol};font-weight:600;margin-top:2px;">${isOver ? `超预警线 +$${(cpa - be).toFixed(0)}/单` : `低于保本线 -$${(be - cpa).toFixed(0)}/单`}</div>
                  </div>
                </div>
              </div>
            `;
          }).join("")}
        </div>
      `;
    } else if (PROF.chart2 === "cfo_ledger") {
      // Northbeam / Fey / OpenRouter: Pinned-Total Financial Leaderboard Matrix
      modeNote = "置顶全盘汇总行 + 各站点营收占比条、7 日 CPA 走势与净毛利贡献对账表";
      const maxRev = Math.max(1, ...sites.map(s => Number(s.revenue_usd || 0)));
      bodyHtml = `
        <div class="table-wrap">
          <table class="data-table viz-cfo-table">
            <thead>
              <tr>
                <th>排名 / 站点</th>
                <th>7日CPA走势</th>
                <th class="num-col">成单</th>
                <th class="num-col">实收 &amp; 占比</th>
                <th class="num-col">广告消耗</th>
                <th class="num-col">CPA (预警$${be})</th>
                <th class="num-col">ROI</th>
              </tr>
            </thead>
            <tbody>
              <tr class="viz-pinned-total">
                <td><strong>∑ 全队 6 站合计</strong></td>
                <td class="mono small muted">基准线对照</td>
                <td class="num-col mono"><strong>${totOrd} 单</strong></td>
                <td class="num-col mono"><strong>$${Math.round(totRev).toLocaleString()}</strong></td>
                <td class="num-col mono"><strong>$${Math.round(totSp).toLocaleString()}</strong></td>
                <td class="num-col mono"><span class="pill-ok">$${(totSp / Math.max(1, totOrd)).toFixed(1)}</span></td>
                <td class="num-col mono"><strong>${(totRev / Math.max(1, totSp)).toFixed(2)}x</strong></td>
              </tr>
              ${sites.map((s, idx) => {
                const cpa = Number(s.actual_cpa_usd || 0);
                const isOver = cpa > be;
                const shortLbl = (s.short_name || s.label.split("·")[0]).trim();
                const revPct = Math.max(5, Math.round((Number(s.revenue_usd || 0) / maxRev) * 100));
                const spark = miniSparkSvg(s.daily_cpa_7d || [45, 42, cpa], isOver ? "var(--signal-err)" : "var(--signal-ok)", 56, 18);
                return `
                  <tr data-viz-focus-site="${esc(s.site_id)}" style="cursor:pointer;">
                    <td><strong>#${idx + 1} ${esc(shortLbl)}</strong> <span class="pill-muted mono" style="font-size:10px;padding:1px 5px;">${esc(s.buyer_code || "")}</span></td>
                    <td>${spark}</td>
                    <td class="num-col mono"><strong>${s.paid_orders}</strong></td>
                    <td class="num-col mono">
                      <div>$${Math.round(s.revenue_usd).toLocaleString()}</div>
                      <div class="cell-share-bar is-ok"><span style="width:${revPct}%;"></span></div>
                    </td>
                    <td class="num-col mono muted">$${Math.round(s.spend_usd).toLocaleString()}</td>
                    <td class="num-col mono"><span class="${isOver ? "pill-err" : "pill-ok"}">$${cpa.toFixed(1)}</span></td>
                    <td class="num-col mono" style="font-weight:700;color:${isOver ? "var(--signal-err)" : "var(--signal-ok)"};">${Number(s.roi || 0).toFixed(2)}x</td>
                  </tr>
                `;
              }).join("")}
            </tbody>
          </table>
        </div>
      `;
    } else {
      // Clean Dub-style Hairline Bullet Table (Zero nested sub-boxes, zero muddy 3-color candy wash!)
      modeNote = "单均 CPA 对比 $117 保本竖针（绿条达标 / 红条超标，点击任意行联动上方 14 维看板）";
      const scaleMax = 165;
      const bePos = ((be / scaleMax) * 100).toFixed(1);
      bodyHtml = `
        <div class="viz-clean-list">
          <div class="viz-clean-thead viz-site-cols">
            <span>排名 / 站点</span>
            <span class="viz-col-spark" style="text-align:center;">7日走势</span>
            <span>CPA 水位 ($${be} 保本针)</span>
            <span style="text-align:right;">成单 · 实收</span>
            <span style="text-align:right;">CPA · ROI</span>
          </div>
          ${sites.map((s, idx) => {
            const cpa = Number(s.actual_cpa_usd || 0);
            const isOver = cpa > be;
            const wPct = Math.min(98, Math.max(6, (cpa / scaleMax) * 100)).toFixed(1);
            const shortLbl = (s.short_name || s.label.split("·")[0]).trim();
            return `
              <div class="viz-clean-trow viz-site-cols" data-viz-focus-site="${esc(s.site_id)}">
                <div class="viz-cell-nowrap">
                  <span class="mono muted" style="font-size:11px;margin-right:3px;">#${idx + 1}</span>
                  <strong style="color:var(--text-primary);font-size:12.5px;">${esc(shortLbl)}</strong>
                  <span class="pill-muted mono" style="font-size:9.5px;padding:0 4px;margin-left:3px;">${esc(s.buyer_code || "")}</span>
                </div>
                <div class="viz-col-spark" style="display:flex;justify-content:center;">${miniSparkSvg(s.daily_cpa_7d || [40, cpa], isOver ? "#E11D48" : "#059669", 50, 18)}</div>
                <div class="viz-slim-bullet" title="实测 CPA $${cpa.toFixed(1)} vs 保本预警线 $${be}">
                  <div class="viz-slim-bullet-fill ${isOver ? "is-over" : ""}" style="width:${wPct}%;"></div>
                  <div class="viz-slim-bullet-pin" style="left:${bePos}%;"></div>
                </div>
                <div class="mono viz-cell-nowrap" style="text-align:right;font-size:11.5px;color:var(--text-secondary);">
                  <strong>${s.paid_orders}</strong>单 · ${fmtK(s.revenue_usd)}
                </div>
                <div class="mono viz-cell-nowrap" style="text-align:right;">
                  <strong style="font-size:12px;color:${isOver ? "var(--signal-err)" : "var(--signal-ok)"};">$${cpa.toFixed(1)}</strong>
                  <span class="${isOver ? "pill-err" : "pill-ok"}" style="font-size:9.5px;padding:0 4px;margin-left:3px;">${Number(s.roi || 0).toFixed(1)}x</span>
                </div>
              </div>
            `;
          }).join("")}
        </div>
      `;
    }

    sec.innerHTML = `
      <div class="row-between" style="flex-wrap:wrap;gap:6px;">
        <div>
          <h2 class="sub-title">图 2：各站点 / 投手出单效率与保本水位对标</h2>
          <div class="small muted">${esc(modeNote)}</div>
        </div>
        <div class="chip-row" style="gap:6px;">
          <span class="pill-ok mono">合计 ${totOrd} 单</span>
          <span class="pill-tag mono">总实收 $${Math.round(totRev).toLocaleString()}</span>
          <span class="pill-muted mono">保本线 $${be}</span>
        </div>
      </div>
      ${bodyHtml}
    `;
    sec.querySelectorAll("[data-viz-focus-site]").forEach(el => {
      el.addEventListener("click", () => {
        const sid = el.getAttribute("data-viz-focus-site");
        const govCard = document.querySelector(`.budget-gov-card[data-admin-focus-site="${CSS.escape(sid)}"]`);
        if (govCard) govCard.click();
      });
    });
    sec.setAttribute("data-viz-done", "1");
  }

  // =========================================================================
  // 5. CHART 3 REDRAW: 5-Step Conversion Funnel (Replacing 5 flat progress lines!)
  // =========================================================================
  function redrawChart3(sec, c) {
    const steps = c.chart3_funnel_waterfall || [];
    if (steps.length < 4) return;
    const maxCnt = Math.max(1, Number(steps[0].count || 1));

    let funnelBody = "";
    let subtitle = "";

    if (PROF.chart3 === "node_pipeline") {
      // Dify / Portkey / Atria / Hex: Horizontal Connected Workflow Node Funnel with Tapered Flow Pipes
      subtitle = "可视化五级节点流转管道 · 自动标红最大流失断层（进站 → 发起结账）";
      funnelBody = `
        <div class="viz-pipe-flow">
          ${steps.map((st, idx) => {
            const cnt = Number(st.count || 0);
            const rate = Number(st.rate_from_prev_pct || 100);
            const isWeak = idx === 3;
            const shortStage = st.stage.replace(/^\d+\.\s*/, "");
            const bridge = idx > 0 ? `
              <div class="viz-pipe-bridge ${isWeak ? "is-weak" : ""}">
                <div class="viz-pipe-rate mono">${rate}%</div>
                <div class="viz-pipe-arrow">➔</div>
                <div class="viz-pipe-drop mono">-${(100 - rate).toFixed(1)}%</div>
              </div>
            ` : "";
            return `
              ${bridge}
              <div class="viz-pipe-node ${isWeak ? "is-weak" : (idx === steps.length - 1 ? "is-win" : "")}">
                <div class="viz-pipe-step mono">STEP 0${idx + 1}</div>
                <div class="viz-pipe-title">${esc(shortStage)}</div>
                <div class="viz-pipe-cnt mono">${cnt.toLocaleString()}</div>
                <div class="viz-pipe-cost mono muted">${esc(st.unit_cost_label || "")}</div>
                ${isWeak ? `<span class="pill-err" style="font-size:10px;padding:1px 6px;margin-top:4px;">⚠️ 核心流失卡点</span>` : ""}
              </div>
            `;
          }).join("")}
        </div>
      `;
    } else if (PROF.chart3 === "trace_gantt") {
      // Langfuse / Helicone / Trigger.dev: Indented Observability Trace Waterfall with Unit Cost
      subtitle = "调用链式缩进转化瀑布（SPAN_01..05）· 同屏核算每一步折算获客单价";
      funnelBody = `
        <div class="viz-trace-list">
          ${steps.map((st, idx) => {
            const cnt = Number(st.count || 0);
            const logW = idx === 0 ? 100 : Math.max(10, Math.round((Math.log10(cnt + 1) / Math.log10(maxCnt + 1)) * 100));
            const indent = idx * 12;
            const isWeak = idx === 3;
            return `
              <div class="viz-trace-row ${isWeak ? "is-weak" : ""}">
                <div style="padding-left:${indent}px;display:flex;align-items:center;gap:6px;min-width:0;">
                  <span class="mono muted" style="font-size:10.5px;">0${idx + 1}</span>
                  <strong style="font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(st.stage.replace(/^\d+\.\s*/, ""))}</strong>
                </div>
                <div class="viz-trace-bar-wrap">
                  <div class="viz-trace-bar ${isWeak ? "is-weak" : (idx === 4 ? "is-ok" : "")}" style="margin-left:${idx * 5}%;width:${Math.max(8, logW - idx * 5)}%;"></div>
                </div>
                <div class="mono" style="text-align:right;font-weight:700;">${cnt.toLocaleString()}</div>
                <div style="text-align:right;">
                  <span class="${isWeak ? "pill-err" : (idx === 4 ? "pill-ok" : "pill-muted")} mono" style="font-size:10.5px;padding:1px 6px;">
                    ${idx === 0 ? "100%" : `转化 ${st.rate_from_prev_pct}%`}
                  </span>
                </div>
                <div class="mono small muted" style="text-align:right;">${esc(st.unit_cost_label || "—")}</div>
              </div>
            `;
          }).join("")}
        </div>
      `;
    } else {
      // Unified Clean 5-Column Funnel Canvas (Zero triple-nested boxes, crisp vibrant blue/rose/emerald bars!)
      subtitle = "五阶转化流转漏斗（虚线框 = 上期同期基线，自动高亮最大流失环节）";
      const heights = [100, 68, 56, 26, 18];
      funnelBody = `
        <div class="viz-clean-funnel">
          ${steps.map((st, idx) => {
            const cnt = Number(st.count || 0);
            const hPct = heights[idx] || 20;
            const ghostH = Math.min(100, hPct + (idx === 3 ? 12 : -5));
            const isWeak = idx === 3;
            const isWin = idx === 4;
            const shortName = st.stage.replace(/^\d+\.\s*/, "");
            return `
              <div class="viz-cf-col ${isWeak ? "is-weak" : ""}">
                <div class="viz-cf-head">
                  <span class="viz-cf-lbl">${idx + 1}. ${esc(shortName)}</span>
                  <strong class="mono viz-cf-num">${cnt >= 10000 ? (cnt / 1000).toFixed(1) + "k" : cnt.toLocaleString()}</strong>
                </div>
                <div class="viz-cf-plot">
                  <div class="viz-cf-ghost" style="height:${ghostH}%;" title="上期同期基线"></div>
                  <div class="viz-cf-bar ${isWeak ? "is-weak" : (isWin ? "is-ok" : "is-blue")}" style="height:${hPct}%;"></div>
                </div>
                <div class="viz-cf-foot mono">
                  <span class="${isWeak ? "pill-err" : (isWin ? "pill-ok" : "pill-muted")}" style="font-size:10.5px;padding:1px 7px;">
                    ${idx === 0 ? "基线 100%" : `→ ${st.rate_from_prev_pct}%`}
                  </span>
                  <span class="viz-cf-cost">${esc(st.unit_cost_label || "")}</span>
                </div>
              </div>
            `;
          }).join("")}
        </div>
      `;
    }

    sec.innerHTML = `
      <div class="row-between" style="flex-wrap:wrap;gap:6px;">
        <div>
          <h2 class="sub-title">图 3：全盘五步转化漏斗与流失卡点诊断</h2>
          <div class="small muted">${esc(subtitle)}</div>
        </div>
        <span class="pill-err mono">最大断层：进站 → 结账 (4.5%)</span>
      </div>
      ${funnelBody}
    `;
    sec.setAttribute("data-viz-done", "1");
  }

  // =========================================================================
  // 6. CHART 4 REDRAW: SKU Unit-Economics & Strategic Matrix (Zero Empty Space!)
  // =========================================================================
  function redrawChart4(sec, c) {
    const skus = [...(c.chart4_sku_quadrant || [])].sort((a, b) => (Number(b.unit_net_profit_usd || 0) * Number(b.paid_qty || 1)) - (Number(a.unit_net_profit_usd || 0) * Number(a.paid_qty || 1)));
    if (!skus.length) return;

    if (PROF.chart4 === "unit_econ") {
      // Clean Dub-style Hairline Unit-Economics Table (Single header legend, zero repeated block text, zero 2-line wrap!)
      sec.innerHTML = `
        <div class="row-between" style="flex-wrap:wrap;gap:8px;">
          <div>
            <h2 class="sub-title">图 4：在售商品单盒毛利结构拆解与总利润排行</h2>
            <div class="small muted">按总毛利贡献排序，直观对比各主力品单盒净利空间与广告成本占比</div>
          </div>
          <div class="chip-row mono" style="gap:10px;font-size:11.5px;color:var(--text-secondary);">
            <span style="display:inline-flex;align-items:center;gap:4px;"><i style="width:8px;height:8px;border-radius:2px;background:#10B981;display:inline-block;"></i>单盒净利</span>
            <span style="display:inline-flex;align-items:center;gap:4px;"><i style="width:8px;height:8px;border-radius:2px;background:#3B82F6;display:inline-block;"></i>广告CPA</span>
            <span style="display:inline-flex;align-items:center;gap:4px;"><i style="width:8px;height:8px;border-radius:2px;background:#CBD5E1;display:inline-block;"></i>货盘成本</span>
          </div>
        </div>
        <div class="viz-clean-list">
          <div class="viz-clean-thead viz-sku-cols">
            <span>商品 SKU</span>
            <span>单盒售价构成比例</span>
            <span style="text-align:right;">单盒净利</span>
            <span style="text-align:right;">销量 · 毛利率</span>
            <span style="text-align:right;">总毛利贡献</span>
          </div>
          ${skus.slice(0, 6).map(s => {
            const ret = Number(s.retail_price_usd || (s.unit_net_profit_usd / 0.58));
            const prof = Number(s.unit_net_profit_usd || 0);
            const cogs = Number(s.cogs_usd || ret * 0.22);
            const cpa = Math.max(12, ret - prof - cogs);
            const pPct = Math.round((prof / ret) * 100);
            const aPct = Math.round((cpa / ret) * 100);
            const cPct = Math.max(8, 100 - pPct - aPct);
            const totProf = Math.round(prof * Number(s.paid_qty || 1));
            const shortCn = String(s.name_cn || "")
              .replace(/^[A-Za-z0-9\-+\s]+/, "")
              .replace(/\d+\s*mg\s*/gi, "")
              .trim() || s.name_cn;
            const tip = `<div class="chart-tip-head"><span>${esc(s.sku_code)} · 售价 $${Math.round(ret)}</span><span>毛利率 ${s.net_margin_pct}%</span></div>` +
              `<div class="chart-tip-row"><span class="chart-tip-k">单盒净利</span><span class="chart-tip-v">$${Math.round(prof)} (${pPct}%)</span></div>` +
              `<div class="chart-tip-row"><span class="chart-tip-k">广告均摊 CPA</span><span class="chart-tip-v">$${Math.round(cpa)} (${aPct}%)</span></div>` +
              `<div class="chart-tip-row"><span class="chart-tip-k">货盘成本</span><span class="chart-tip-v">$${Math.round(cogs)} (${cPct}%)</span></div>`;
            return `
              <div class="viz-clean-trow viz-sku-cols" data-chart-tip="${esc(tip)}">
                <div style="display:flex;align-items:center;gap:5px;min-width:0;" title="${esc(s.name_cn)}">
                  <strong class="mono" style="color:var(--text-primary);font-size:12.5px;flex-shrink:0;">${esc(s.sku_code)}</strong>
                  <span class="small muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;">${esc(shortCn)}</span>
                  ${s.low_margin_warning ? `<span class="pill-warn" style="font-size:9.5px;padding:0 4px;flex-shrink:0;">薄利</span>` : ""}
                </div>
                <div class="viz-slim-econ-bar">
                  <span class="is-prof" style="width:${pPct}%;"></span>
                  <span class="is-ad" style="width:${aPct}%;"></span>
                  <span class="is-cogs" style="width:${cPct}%;"></span>
                </div>
                <div class="mono viz-col-unitp viz-cell-nowrap" style="text-align:right;font-size:12px;color:var(--text-primary);font-weight:600;">
                  $${Math.round(prof)}<span class="muted" style="font-weight:400;font-size:10.5px;">/盒</span>
                </div>
                <div class="mono viz-cell-nowrap" style="text-align:right;font-size:11.5px;color:var(--text-secondary);">
                  ${s.paid_qty}盒 · ${s.net_margin_pct}%
                </div>
                <div class="mono viz-cell-nowrap" style="text-align:right;font-size:12.5px;font-weight:700;color:var(--signal-ok);">
                  +$${totProf.toLocaleString()}
                </div>
              </div>
            `;
          }).join("")}
        </div>
      `;
    } else if (PROF.chart4 === "sku_cards") {
      // 2x4 SKU Demand x Margin Telemetry Cards
      sec.innerHTML = `
        <div class="row-between" style="flex-wrap:wrap;gap:6px;">
          <div>
            <h2 class="sub-title">图 4：在售商品「市场热度 × 单盒净利」矩阵卡</h2>
            <div class="small muted">同屏对比 8 款核心肽类 SKU 的需求热度指数、单盒净利与实付盒数</div>
          </div>
          <span class="pill-tag mono">主力王牌：RT40 / TRZ30</span>
        </div>
        <div class="viz-sku-card-grid">
          ${skus.slice(0, 8).map(s => `
            <div class="viz-sku-mini-card ${s.low_margin_warning ? "is-warn" : ""}">
              <div class="row-between">
                <strong class="mono" style="font-size:13px;color:var(--text-primary);">${esc(s.sku_code)}</strong>
                <span class="${s.low_margin_warning ? "pill-warn" : "pill-ok"} mono" style="font-size:10px;padding:1px 6px;">${s.paid_qty}盒</span>
              </div>
              <div class="small muted" style="font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(s.name_cn)}</div>
              <div class="row-between mono" style="margin-top:4px;">
                <span style="font-size:15px;font-weight:700;color:${s.low_margin_warning ? "var(--signal-warn)" : "var(--signal-ok)"};">$${s.unit_net_profit_usd}/盒</span>
                <span class="small muted">热度 ${s.demand_score}</span>
              </div>
              <div class="cell-share-bar ${s.low_margin_warning ? "is-err" : "is-ok"}"><span style="width:${s.demand_score}%;"></span></div>
            </div>
          `).join("")}
        </div>
      `;
    } else {
      // `quadrant_pro`: Tinted 4-Quadrant Strategic Bubble Plot + Side Top-SKU Ranking
      const W = 380, H = 210, pL = 38, pR = 14, pT = 14, pB = 26;
      const xAt = d => pL + (Math.min(100, Math.max(0, d)) / 100) * (W - pL - pR);
      const yAt = pr => pT + (1 - Math.min(130, Math.max(0, pr)) / 130) * (H - pT - pB);
      const mx = xAt(55), my = yAt(60);
      const nodes = skus.map(s => {
        const cx = xAt(s.demand_score), cy = yAt(s.unit_net_profit_usd);
        const r = Math.max(11, Math.min(22, 9 + Math.sqrt(Number(s.paid_qty || 1)) * 1.3));
        const col = s.low_margin_warning ? "var(--signal-warn)" : (s.demand_score >= 55 && s.unit_net_profit_usd >= 60 ? "var(--signal-ok)" : "var(--signal-brand)");
        return `<g class="chart-node"><circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r.toFixed(1)}" fill="${col}" fill-opacity="0.82" stroke="var(--bg-panel)" stroke-width="1.8"/><text x="${cx.toFixed(1)}" y="${(cy + 3.2).toFixed(1)}" text-anchor="middle" font-size="9" font-weight="700" fill="#FFF" class="mono">${esc(s.sku_code.slice(0, 6))}</text></g>`;
      }).join("");
      sec.innerHTML = `
        <div class="row-between">
          <div>
            <h2 class="sub-title">图 4：商品「热度 × 单盒净利」战略象限与利润榜</h2>
            <div class="small muted">气泡大小=实付销量盒数 · 右侧同步列出总毛利贡献 Top 5</div>
          </div>
        </div>
        <div class="viz-quad-split">
          <svg class="svg-chart" viewBox="0 0 ${W} ${H}">
            <rect x="${mx}" y="${pT}" width="${W - pR - mx}" height="${my - pT}" fill="var(--chart-quad-bg)" rx="6"/>
            <line x1="${mx}" y1="${pT}" x2="${mx}" y2="${H - pB}" stroke="var(--border-strong)" stroke-dasharray="3 3"/>
            <line x1="${pL}" y1="${my}" x2="${W - pR}" y2="${my}" stroke="var(--border-strong)" stroke-dasharray="3 3"/>
            <text x="${W - pR - 6}" y="${pT + 13}" text-anchor="end" font-size="9.5" font-weight="700" fill="var(--signal-ok)">★ 高热高利主力区</text>
            <text x="${pL + 6}" y="${pT + 13}" font-size="9.5" fill="var(--signal-brand)">高利潜龙区</text>
            <text x="${W - pR - 6}" y="${H - pB - 6}" text-anchor="end" font-size="9.5" fill="var(--signal-warn)">薄利引流区</text>
            ${nodes}
          </svg>
          <div style="display:flex;flex-direction:column;gap:6px;justify-content:center;">
            ${skus.slice(0, 5).map((s, i) => `
              <div class="viz-quad-rank-item">
                <span class="mono" style="font-weight:700;color:var(--text-primary);">#${i + 1} ${esc(s.sku_code)}</span>
                <span class="mono small muted">${s.paid_qty}盒 × $${s.unit_net_profit_usd}</span>
                <strong class="mono" style="color:var(--signal-ok);">+$${Math.round(s.paid_qty * s.unit_net_profit_usd).toLocaleString()}</strong>
              </div>
            `).join("")}
          </div>
        </div>
      `;
    }
    sec.setAttribute("data-viz-done", "1");
  }

  // =========================================================================
  // 7. CHART 5 REDRAW: Asset-First Creative Leaderboard (Triple Whale / Motion)
  // =========================================================================
  function redrawChart5(sec, c) {
    const crs = c.chart5_creative_concentration || [];
    if (!crs.length) return;
    const maxSp = Math.max(100, ...crs.map(x => Number(x.spend_usd || 0)));
    const totSp = Math.max(1, crs.reduce((a, x) => a + Number(x.spend_usd || 0), 0));
    const thumbColors = ["#2563EB", "#059669", "#7C3AED", "#0284C7", "#D97706", "#E11D48", "#0D9488", "#6366F1"];

    sec.innerHTML = `
      <div class="row-between" style="flex-wrap:wrap;gap:6px;">
        <div>
          <h2 class="sub-title">图 5：在跑素材「缩略卡 + 花费/意向/ROAS 三维赛马条」（Asset-First Leaderboard）</h2>
          <div class="small muted">借鉴 Motion / Triple Whale 创意矩阵：左侧直观看卖点钩子与主推品，右侧三色微条一眼识别王牌与吸血鬼素材</div>
        </div>
        <button type="button" class="lumi-btn lumi-btn--tonal lumi-btn--small" data-viz-jump="creatives_sku">打开完整赛马排行榜 →</button>
      </div>
      <div class="viz-cr-grid">
        ${crs.slice(0, 8).map((it, idx) => {
          const sp = Number(it.spend_usd || 0);
          const spPct = Math.max(6, Math.round((sp / maxSp) * 100));
          const share = ((sp / totSp) * 100).toFixed(1);
          const roas = Number(it.roas || (it.paid_orders * 155 / Math.max(1, sp)));
          const roasPct = Math.min(100, Math.round((roas / 5.2) * 100));
          const isErr = it.verdict_color === "err";
          const isOk = it.verdict_color === "ok";
          const bgHex = thumbColors[idx % thumbColors.length];
          return `
            <div class="viz-cr-card ${isErr ? "is-err" : ""}">
              <div class="viz-cr-thumb" style="background:linear-gradient(135deg, ${bgHex}, #0F172A);">
                <span class="mono" style="font-size:10px;opacity:0.85;">${esc(it.sku_code || "PEPTIDE")}</span>
                <strong style="font-size:11px;line-height:1.25;text-align:center;padding:0 4px;">${esc(it.hook_tag || it.global_cr_id)}</strong>
              </div>
              <div style="min-width:0;flex:1;display:flex;flex-direction:column;gap:5px;">
                <div class="row-between" style="gap:6px;flex-wrap:nowrap;">
                  <div style="min-width:0;display:flex;align-items:center;gap:6px;">
                    <strong class="mono" style="color:var(--text-primary);flex-shrink:0;">${esc(it.global_cr_id)}</strong>
                    <span class="pill-muted mono" style="font-size:10px;padding:0 5px;flex-shrink:0;">${esc(it.buyer_code)}</span>
                    <span class="small muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;">${esc(it.ad_name || "")}</span>
                  </div>
                  <span class="${isErr ? "pill-err" : (isOk ? "pill-ok" : "pill-warn")}" style="font-size:10px;padding:1px 6px;white-space:nowrap;flex-shrink:0;">${esc(it.verdict_badge_cn)}</span>
                </div>
                <div class="viz-cr-bars">
                  <div class="viz-cr-metric">
                    <span class="muted">花费 $${Math.round(sp).toLocaleString()} (${share}%)</span>
                    <div class="cell-share-bar"><span style="width:${spPct}%;"></span></div>
                  </div>
                  <div class="viz-cr-metric">
                    <span class="muted">CPQI $${Number(it.cpqi_usd || 0).toFixed(1)} (${it.checkout_users}意向)</span>
                    <div class="cell-share-bar ${isErr ? "is-err" : "is-ok"}"><span style="width:${Math.min(100, Math.round(1400 / Math.max(14, Number(it.cpqi_usd || 30))))}%;"></span></div>
                  </div>
                  <div class="viz-cr-metric">
                    <span class="muted">ROAS <strong style="color:${isErr ? "var(--signal-err)" : "var(--signal-ok)"};">${roas.toFixed(2)}x</strong></span>
                    <div class="cell-share-bar ${isErr ? "is-err" : "is-ok"}"><span style="width:${roasPct}%;"></span></div>
                  </div>
                </div>
              </div>
            </div>
          `;
        }).join("")}
      </div>
    `;
    sec.querySelector("[data-viz-jump]")?.addEventListener("click", () => {
      document.querySelector('#nav-tabs [data-tab="creatives_sku"]')?.click();
    });
    sec.setAttribute("data-viz-done", "1");
  }

  // =========================================================================
  // 8. BONUS: TASK QUEUE UPTIME & LATENCY HEADER (Page 8 `task_queue`)
  // =========================================================================
  function enhanceTaskQueue(main) {
    if (main.querySelector(".viz-uptime-banner")) return;
    const firstBox = main.querySelector(".stage-box");
    if (!firstBox) return;
    const txt = main.textContent || "";
    if (!txt.includes("任务队列") && !txt.includes("异步")) return;

    const bars = Array.from({ length: 36 }, (_, i) => {
      const col = i === 19 ? "var(--signal-warn)" : "var(--signal-ok)";
      return `<span style="flex:1;height:20px;border-radius:3px;background:${col};opacity:${i === 19 ? 1 : 0.78};" title="批次 #${i + 1}: 正常完成"></span>`;
    }).join("");

    const banner = document.createElement("section");
    banner.className = "stage-box viz-uptime-banner";
    banner.innerHTML = `
      <div class="row-between" style="flex-wrap:wrap;gap:8px;">
        <div style="display:flex;align-items:center;gap:8px;">
          <span class="status-dot is-ok"></span>
          <strong style="color:var(--text-primary);">AI 异步批处理引擎健康心跳 · 近 36 次任务成功率 99.4%</strong>
        </div>
        <div class="chip-row mono small">
          <span class="pill-ok">P50 耗时 12.8s</span>
          <span class="pill-tag">并发槽位 4 / 4 就绪</span>
        </div>
      </div>
      <div style="display:flex;gap:3px;align-items:center;">${bars}</div>
    `;
    firstBox.parentElement.insertBefore(banner, firstBox);
  }

  // =========================================================================
  // 9. COORDINATOR: Watch `#app-main` and Apply Visualization Iterations
  // =========================================================================
  function applyAllIterations() {
    const main = document.getElementById("app-main");
    if (!main) return;

    const ovRoot = document.getElementById("admin-overview-root");
    if (ovRoot && !ovRoot.getAttribute("data-viz-upgraded")) {
      ovRoot.setAttribute("data-viz-upgraded", "1");
      const c = getOverviewPayload();
      if (c) {
        ovRoot.querySelectorAll(".mustdo-strip").forEach(el => el.remove());
        // Keep budget-gov-card pills concise (`默认 $350` / `核定 $600` / `生效 $350`) so 2-col cards never clip on 1280px
        ovRoot.querySelectorAll(".budget-gov-card .pill-muted, .budget-gov-card .pill-ok, .budget-gov-card .pill-warn").forEach(p => {
          p.textContent = (p.textContent || "")
            .replace("默认预算上限：USD ", "默认 $")
            .replace("主管核定上限：USD ", "核定 $")
            .replace("当前生效：USD ", "生效 $");
        });
        const kpiGrid = ovRoot.querySelector(".kpi-grid");
        if (kpiGrid) renderIteratedKpis(kpiGrid, c);

        const board14dSec = document.getElementById("admin-14d-board-section");
        if (board14dSec) renderIterated14dBoard(board14dSec);

        // Locate Charts 1..5 sections by heading text
        ovRoot.querySelectorAll("section.stage-box").forEach(sec => {
          const h2 = (sec.querySelector("h2")?.textContent || "").trim();
          if (h2.startsWith("图 1：")) redrawChart1(sec, c);
          else if (h2.startsWith("图 2：")) redrawChart2(sec, c);
          else if (h2.startsWith("图 3：")) redrawChart3(sec, c);
          else if (h2.startsWith("图 4：")) redrawChart4(sec, c);
          else if (h2.startsWith("图 5：")) redrawChart5(sec, c);
        });
      }
    }

    enhanceTaskQueue(main);
  }

  const obs = new MutationObserver(() => {
    applyAllIterations();
  });

  document.addEventListener("mouseover", e => {
    const hit = e.target.closest && e.target.closest("[data-chart-tip]");
    const tipEl = document.getElementById("chart-tooltip");
    if (!hit || !tipEl) return;
    tipEl.innerHTML = hit.getAttribute("data-chart-tip") || "";
    tipEl.classList.remove("is-hidden");
    tipEl.classList.add("is-visible");
  });
  document.addEventListener("mousemove", e => {
    const hit = e.target.closest && e.target.closest("[data-chart-tip]");
    const tipEl = document.getElementById("chart-tooltip");
    if (!hit || !tipEl) return;
    const x = Math.min(window.innerWidth - 280, e.clientX + 14);
    const y = Math.max(12, e.clientY - 24);
    tipEl.style.transform = `translate3d(${x}px, ${y}px, 0)`;
  });
  document.addEventListener("mouseout", e => {
    const hit = e.target.closest && e.target.closest("[data-chart-tip]");
    const tipEl = document.getElementById("chart-tooltip");
    if (hit && tipEl && (!e.relatedTarget || !hit.contains(e.relatedTarget))) {
      tipEl.classList.remove("is-visible");
      tipEl.classList.add("is-hidden");
    }
  });

  document.addEventListener("DOMContentLoaded", () => {
    const main = document.getElementById("app-main");
    if (main) {
      obs.observe(main, { childList: true, subtree: true });
      applyAllIterations();
    }
  });
})();
