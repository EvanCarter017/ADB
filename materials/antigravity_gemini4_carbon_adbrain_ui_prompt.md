# Ad Brain 科技感广告数据大屏升级指南（Antigravity + Gemini 4 Carbon 专用 Prompt 套件）

> **适用仓库**：`D:\Ad Brain`（FastAPI 156 路由 + `app/static/app.js` 8,619 行零构建原生 SPA + `styles.css` 1,309 行）  
> **执行环境**：[Google Antigravity](https://antigravity.google/docs/skills/)（App / IDE / CLI） · 模型：**[Gemini 4 Carbon](https://blog.google/innovation-and-ai/models-and-research/gemini-4-carbon-now-available/)**  
> **核心目标**：在不删减任何现有功能模块、不篡改任何业务指标与 API 契约、不触碰四大安全铁律的前提下，打造具备现代广告投放平台质感、模块边界清晰、带 60fps 丝滑微动效的**首页数据作战大屏**与全站统一 UI 体系。

## 一、针对 Antigravity + Gemini 4 Carbon 的 Prompt 设计方法论

要让 Gemini 4 Carbon 在 Antigravity 中稳定产出专业级广告数据后台（而非花哨但丢字段的“AI 概念图”），Prompt 设计必须同时利用该组合的三大底层机制：

| 设计维度 | 底层机制依据 | 具体 Prompt 设计动作 |
| :--- | :--- | :--- |
| **1. 显式挂载 `.agents/skills/` 组合** | [Antigravity Skills 机制](https://antigravity.google/docs/skills/)默认扫描工作区 `.agents/skills/<name>/SKILL.md`，支持 `/<skill-name>` 斜杠触发与自然语言激活 | 不装大而杂的合集，精选 **4 个职责正交的 UI Skills**，在 Prompt 开头强制要求模型先读取对应 `SKILL.md` 并写入 `.interface-design/system.md` |
| **2. 先立“1:1 功能与字段守恒台账”** | [Gemini 4 Carbon](https://blog.google/innovation-and-ai/models-and-research/gemini-4-carbon-now-available/) 对遗留代码契约遵守率极高（实测 98% 拒绝捏造缺失数据），擅长先核对再动刀 | 结合 [Antigravity CLI 最佳实践](https://antigravity.google/docs/cli/best-practices/) 的 `Explore -> Plan -> Execute` 模式，强制第一步输出当前首页全部模块、指标字段、按钮事件、抽屉入口的盘点清单，承诺**零删减、零改名、零吞事件** |
| **3. 英文工程指令 + 合规同构语境 + 中文 UI 硬锁** | Gemini 4 Carbon 具备更严格的滥用与安全护栏，同时英文代码与 CSS 推理精度最高 | 工程指令全用干净英文撰写，将系统客观表述为 **多独立站跨境效果广告与归因决策平台（Multi-Storefront Performance AdTech Cockpit）**，同时硬性规定所有用户可见文案保持原有 **`zh-CN` 简体中文** 一字不改 |
| **4. 用精确 AdTech 视觉 Token 替代“科技感”形容词** | 泛泛要求“科技感”会让大模型堆砌刺眼霓虹光效与紫蓝渐变套娃卡片 | 明确锁定**深空暗曜石分层表面（Obsidian Layered Surfaces）+ 1px 微光精密边框 + 语义信号色 + `tabular-nums` 等宽财务数字 + 内联 SVG 微折线/漏斗条/3px 行边占比条** |
| **5. 硬件加速动效预算 + 自动化双门禁验收** | 8,619 行单文件 SPA 若滥用盒模型动画会引发大表重排掉帧，且改码易踩静态红线 | 限定仅对 `transform` 与 `opacity` 使用精准贝塞尔缓动；收尾强制跑通 `pytest tests -q`（守住四大铁律）与 Antigravity 内置 `/browser` 真实浏览器多视口巡检 |

## 二、前置准备：在 `D:\Ad Brain` 部署 4 个正交高质量 UI Skills

在启动 Prompt 前，先在 `D:\Ad Brain` 下打开 Windows PowerShell，将以下 4 个互补且均兼容**零打包原生 HTML/CSS/JS** 的高口碑 UI Skills 安装进 Antigravity 默认识别的 `.agents/skills/` 目录（并写入 `.gitignore` 防止污染仓库）：

1. **[abdiraimov-otabek/dashboard-design-skill](https://github.com/abdiraimov-otabek/dashboard-design-skill)**：浓缩自 127 个真实商业表盘，负责 KPI 目标磁贴、涨跌幅胶囊、排行榜 3px 行内占比条、子弹图、分级热力图与零废话 Tooltip。
2. **[Dammyjay93/interface-design](https://github.com/Dammyjay93/interface-design)**：专为 Dashboard / Admin Panel / BI 打造，负责将间距栅格（4px/8px）、表面明度阶梯与控件高度持久化锁入 `.interface-design/system.md`。
3. **[pbakaus/impeccable](https://github.com/pbakaus/impeccable)**：负责存量界面的视觉降噪（`distill`）、版式对齐（`typeset` / `layout`）、长文本防溢出加固（`harden`）与反 AI 塑料感审查。
4. **[emilkowalski/skills](https://github.com/emilkowalski/skills)** + **[vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills)**（[`web-design-guidelines`](https://github.com/vercel-labs/agent-skills/blob/main/skills/web-design-guidelines/SKILL.md)）：负责 60fps 丝滑微动效缓动曲线、去除拖慢效率的冗余动画、`tabular-nums` 广告财务数据对齐，以及 `break-ui` 超长字段压测。

```powershell
# 工作目录：D:\Ad Brain
Set-Location "D:\Ad Brain"
New-Item -ItemType Directory -Force -Path ".agents\skills" | Out-Null

# 1. 确保 .agents 与 .interface-design 加入 .gitignore（严防无关示例进入 Git 或触发扫描）
foreach ($ignoreEntry in @(".agents/", ".interface-design/")) {
    if (-not (Select-String -Path ".gitignore" -Pattern ([regex]::Escape($ignoreEntry)) -Quiet -ErrorAction SilentlyContinue)) {
        Add-Content -Path ".gitignore" -Value "`n$ignoreEntry"
    }
}

# 2. 使用 skills CLI 将核心表盘、界面一致性、丝滑交互与审计技能装入工作区
npx skills add abdiraimov-otabek/dashboard-design-skill --dir ".agents/skills"
npx skills add https://github.com/dammyjay93/interface-design --skill interface-design --dir ".agents/skills"
npx skills add emilkowalski/skills --dir ".agents/skills"
npx skills add vercel-labs/agent-skills --skill web-design-guidelines --dir ".agents/skills"

# 3. 安装 Impeccable（自动识别 Antigravity 并写入 .agents/skills/impeccable）
npx impeccable install --providers=antigravity --scope=project
```

> **提示**：安装完成后，在 Antigravity 对话框输入 `/skills reload`（或新开一个会话窗口，模型切换为 **Gemini 4 Carbon**）。建议第一阶段先输入 `/plan` 开启结构化计划审查模式，粘贴下方 **Prompt 模板一**。

## 三、Prompt 模板一（核心必跑）：设计系统建档 + 首页科技感广告数据大屏升级

此 Prompt 专门针对 **首页作战大屏**（即主管视角的 `ADMIN -> overview` 全盘数据总览与 `creatives_sku` 联动卡片，以及投手视角的 `BUYER -> my_cockpit` 我的个人数据看板与盘中巡检提示）建立全站 CSS 设计底座并完成首屏重构。请整段复制粘贴给 Antigravity：

```markdown
/plan

You are a Principal AdTech Design Engineer refactoring the frontend presentation layer of **Ad Brain** (`D:\Ad Brain`), a local-first, multi-storefront performance advertising, attribution, and creative analytics platform.

### STEP 0 — MANDATORY SKILL LOADING & SOURCE AUDIT (READ BEFORE PLANNING)
Before proposing any edits, read and internalize:
1. Project architecture & safety manual: `materials/DeepSearch/` latest manual (or root `AGENTS.md` if present), `app/static/index.html`, `app/static/styles.css`, `app/static/app.js`, and `app/engines/cockpit_builder.py` + `tests/test_intel_and_tech_rbac.py`.
2. Installed workspace UI skills under `.agents/skills/`:
   - `dashboard-design` (`SKILL.md` + `references/components.md`, `references/layout.md`, `references/perception.md`)
   - `interface-design` (`SKILL.md` — select combining `Precision & Density` + `Data & Analysis`, and persist the locked token contract to `.interface-design/system.md`)
   - `impeccable` (apply its `layout`, `typeset`, `distill`, and `harden` rules)
   - `emil-design-eng` / `animation-performance` (from `emilkowalski/skills`) and `web-design-guidelines`

### STEP 1 — NON-DESTRUCTIVE 1:1 FUNCTIONAL & DATA PARITY CONTRACT (ZERO FEATURE LOSS)
In your Antigravity Implementation Plan Artifact, first produce a **1:1 UI Parity Ledger** for `ADMIN` (`overview`) and `BUYER` (`my_cockpit`, plus the global top bar, navigation shell, and right-hand evidence drawer).
- **STRICT CONSERVATION RULE**: You MUST NOT delete, hide, rename, merge away, or mock out ANY existing module, metric, chart series, table column, filter control, button action, tooltip fact, SSE stream container, or API field binding in `app/static/app.js`.
- Every existing data point returned by `/api/workbench`, `/api/clock`, `/api/intraday/{site_id}`, `/api/horse-race/*`, `/api/battle-plan/*`, and `cockpit_builder.py` must remain 100% visible and interactive. You are upgrading visual hierarchy, layout ergonomics, ad-platform data encodings, and interaction fluidity—NOT altering business logic or trimming information.
- **LANGUAGE LOCK**: Keep ALL user-facing UI labels, badges, tooltips, empty states, and messages strictly in **Simplified Chinese (`zh-CN`)**, preserving existing domain terminology verbatim.

### STEP 2 — ADTECH COMMAND COCKPIT VISUAL DIRECTION ("TECH-FORWARD PRECISION")
Transform the homepage dashboard (`overview` for `ADMIN` and `my_cockpit` for `BUYER`) and global app shell into a sleek, authoritative **AdTech Command Screen** inspired by Meta Ads Manager Pro, Linear, Sentry, and Bloomberg—high-tech through surgical precision, layered depth, and real-time data encodings rather than noisy neon clutter or generic purple-pink AI gradients:

1. **Color & Surface Architecture (CSS Custom Properties in `styles.css`)**:
   - Default to a calibrated **Deep Obsidian AdTech Dark Theme** (with a clean high-contrast Light/Daylight toggle if supported, or crystal-clear dark surface hierarchy that eliminates eye strain during daily ops inspections):
     - Canvas Base: `#080C14` | Primary Panel Surface: `#0E1525` | Elevated Card / Drawer Surface: `#141E33` | Hover / Active Row Surface: `#1A2742`
     - Crisp Hairline Borders: `1px solid rgba(148, 163, 184, 0.12)` with subtle top-edge specular highlight (`inset 0 1px 0 rgba(255, 255, 255, 0.05)`)—no heavy drop-shadow muddiness and no triple-nested card wrappers.
   - Semantic AdTech Signal Palette (used strictly where data carries meaning):
     - Primary Brand / Active Signal: Electric Cyan-Blue (`#38BDF8` / `#0EA5E9`)
     - Profitable / Winner / Healthy ROAS / Scale-Up: Emerald (`#10B981`)
     - Protection Window (48h ABO) / Caution / Near Cap: Amber (`#F59E0B`)
     - Bleeder / Stop-Loss / Intraday Anomaly / Compliance Block: Coral-Rose (`#F43F5E`)
     - Neutral Muted Metadata: Slate (`#94A3B8` secondary, `#64748B` tertiary; maintain >= 4.5:1 WCAG contrast on all readable text).

2. **Ad-Platform Native Data Presentation (`ADMIN overview` & `BUYER my_cockpit`)**:
   - **Global Top Command Bar**: Sleek sticky command strip displaying active role badge, storefront selector/scope, live fixed `UTC-8` settlement clock & daily cutover countdown, daily budget cap utilization bar (`SUM(recommended) <= daily_budget_cap_usd`), and intraday anomaly status pill with a subtle live pulse dot when alerts exist.
   - **Hero KPI Metric Strip (Ad-Platform Tile Grammar)**:
     - Follow `dashboard-design` v2.1 target-tile & stat-strip patterns: crisp uppercase/compact Chinese metric label with dotted hover definition tooltip where helpful, prominent `tabular-nums` headline figure, compact delta pill (`+X.X%` or baseline comparison), inline SVG micro-sparkline or slim target/breakeven progress bar (e.g., actual CPA vs. 30d breakeven CPA, spend pacing vs. cap).
     - Enforce `font-variant-numeric: tabular-nums lining-nums` across ALL spend, ROAS, CPA, CTR, CVR, order counts, and timestamps.
   - **4-Quadrant Visual Analytics Matrix (`cockpit_builder.py` data)**:
     - Upgrade existing trend, 15-dimension storefront checkout funnel, horse-race tier distribution, and SKU demand/margin bubble visualizations using crisp responsive inline `<svg>` / `<canvas>` rendering (zero external CDN libraries) with interactive hover crosshairs, unified floating glassmorphic tooltip (`backdrop-filter: blur(10px)`), round axis ticks, and smooth series highlighting on legend hover.
     - Render conversion funnels as true ad-platform stepped stage bars showing both stage volume, step-to-step conversion %, and drop-off delta highlight (flagging two-stage checkout leakage clearly).
   - **High-Density Action & Horse-Race Tables**:
     - Sticky table headers, right-aligned numeric columns, left-aligned entity/creative columns with thumbnail preview zoom-on-hover, inline `3px` slim share bars under spend/revenue cells (from `dashboard-design`), semantic dot + crisp text status tags instead of bloated pill walls, and one-click slide-over **Evidence Drawer (`判断依据抽屉`)** trigger.

3. **60fps Silky Micro-Interactions & Motion Choreography (`emil-design-eng`)**:
   - Animate ONLY compositor-friendly properties (`transform` and `opacity`). Never animate `height`, `width`, `margin`, or `top`.
   - Tab & view transitions: crisp `160ms` fade + `4px` subtle upward settle (`cubic-bezier(0.16, 1, 0.3, 1)`), staggered lightly (`25ms` step, capped at `150ms` total) for KPI tiles on initial view mount.
   - Right-hand Evidence Drawer & Modals: silky `220ms` slide-over (`cubic-bezier(0.32, 0.72, 0, 1)`) with backdrop fade and `Escape` key close.
   - Interactive feedback: `120ms` hover border illumination on KPI cards, smooth row highlight, skeleton shimmer loading placeholders (replacing jarring layout jumps), subtle numeric count/flash feedback on manual refresh, and a restrained pulse indicator ONLY on active P0 intraday stop-loss alerts.
   - Respect `@media (prefers-reduced-motion: reduce)` globally.

### STEP 3 — HARD CODEBASE INVARIANTS & SECURITY GATES (NON-NEGOTIABLE)
Any violation of these rules fails the build:
1. **Iron Law #1 (Zero Forbidden Literals)**: `tests/test_intel_and_tech_rbac.py` scans every `.py/.js/.css/.html` file under `app/`. NEVER write, comment, or reference the 4 forbidden ad-platform API/URL literals listed in that test anywhere in `app/`.
2. **Zero External CDN & Zero Build Step**: Do NOT add npm/webpack/vite build steps or any external `<link>`/`<script>` CDN URLs (no Google Fonts, no unpkg/jsdelivr). Keep using the local `HarmonyOS_Sans_SC_*.woff2` font family paired with system monospace (`ui-monospace, "JetBrains Mono", Consolas, monospace`) for codes/IDs (`global_cr_id`, `Cxxxx`).
3. **RBAC Visual & Data Isolation**:
   - Never expose SKU COGS, unit net profit, or gross margin fields in `BUYER` views.
   - Never introduce any financial/currency fields or `$` symbols into `TECH` views (`/api/tech/*`).
4. **Vanilla SPA Pitfall Guards (`app/static/app.js`)**:
   - Always use `el.getAttribute("data-...")` for hyphen-digit attributes like `data-open-8d` (NEVER `el.dataset.open8d`).
   - Preserve backend `normalize_sc_ad()` field names (`pageAvatar`, `destLabelCn`, `category`, `cards`).
   - NEVER rewrite `#app-main.innerHTML` inside `input` event listeners; guard search inputs with `e.isComposing` + debounce and update only the local list/table tbody container so Chinese Pinyin IME composition is never interrupted.
   - Guard all async `await` / `setTimeout` / SSE (`/api/review/stream`) DOM updates against `STATE.activeTab` and monotonic request sequence IDs to prevent race-condition overwrites.
   - Validate `http:` / `https:` protocol on all dynamic external `<a href>` links before rendering.
   - Increment the `?v=` cache-busting query parameter on `styles.css` and `app.js` in `app/static/index.html`.

### STEP 4 — EXECUTION & VERIFICATION LOOP
1. Present the **1:1 UI Parity Ledger** and proposed token/component architecture in the Plan Artifact first.
2. Once approved, implement the token foundation in `app/static/styles.css`, update `app/static/index.html` (`?v=` bumped), and refactor the shell + homepage cockpit renderers (`ADMIN overview` & `BUYER my_cockpit` + shared KPI/Chart/Table/Drawer helpers) in `app/static/app.js` cleanly.
3. Run `.\.venv\Scripts\python.exe -m pytest tests -q` and ensure 100% of tests pass with zero regressions.
4. Use `/browser` on the local running server (`http://127.0.0.1:8890`) across `1920x1080` (desktop command screen) and `1440x900` (laptop) for both `ADMIN` and `BUYER` roles to verify visual alignment, zero text clipping, smooth drawer animation, and console cleanliness (`0` JS errors).
```

## 四、Prompt 模板二（全站协同）：其余页签分批对齐同一套广告平台视觉体系

当首页大屏（`overview` 与 `my_cockpit`）验收通过、且 `.interface-design/system.md` 与 `styles.css` 变量底座已经稳定后，在 Antigravity 中开启**新对话**（保持上下文干净），分两批升级剩余页签，确保全站 17 个页签视觉语言完全统一且单次改动可控：

```markdown
/plan

Load `.interface-design/system.md` and the workspace skills (`dashboard-design`, `interface-design`, `impeccable`, `emil-design-eng`, `web-design-guidelines`).

We are extending the new **AdTech Command Cockpit** visual system across the operational tabs in `app/static/app.js` and `app/static/styles.css` while maintaining **100% 1:1 functional, field, and action parity** (zero dropped features, zero altered API payloads, all UI text locked to `zh-CN`).

### TARGET TABS FOR THIS PASS
- **Batch A (Ad Execution & Creative Ops)**:
  - `ADMIN`: `creatives_sku` (全队素材与行情选品), `adlib` (外部素材库 & 8维穿透抽屉/弹窗), `creative_lab` (素材解析与改优)
  - `BUYER`: `today_tasks` (今日上传与任务指引), `issue_link` (生成投放链接 & Meta 1:1 填表包), `campaigns_creatives` (计划与素材表现)
- *(For Batch B in the next session, apply the exact same contract to `knowledge_vault`, `review_rules`, `config`, `my_review_growth`, and the 3 `TECH` tabs `tech_scrapers`, `tech_ai`, `tech_health`.)*

### SPECIFIC AD-PLATFORM UX UPGRADES REQUIRED
1. **Media & Creative Cards (`adlib`, `creatives_sku`, `campaigns_creatives`)**:
   - Crisp aspect-ratio-locked media containers with smooth hover preview, longevity/status badges, `tabular-nums` spend/ROAS/CPA strips, and silky 8D deep-recon modal/drawer transitions (`getAttribute("data-open-8d")` strictly preserved).
2. **Operational Workflows (`today_tasks`, `issue_link`, `creative_lab`)**:
   - Drag-and-drop CSV/XLSX & creative upload zones with clear hover/active border states, step-by-step progress feedback, one-click copy micro-confirmations (checkmark transition `150ms`) on `Cxxxx` tracking links and 1:1 ad setup copy blocks, and clear visual distinction for `INTRADAY_DIFF` vs. `DAILY_CANONICAL` status badges.
3. **Strict Guardrails**:
   - Zero external CDNs; zero forbidden literals in `app/`; strict `BUYER` COGS/profit secrecy and `TECH` zero-finance isolation; IME-safe (`e.isComposing` + debounced partial container render) search inputs; SSE `/api/review/stream` and `STATE.activeTab` race guards intact; bump `?v=` in `app/static/index.html`.

First output the **1:1 Parity Checklist** for every targeted tab in your Plan Artifact, then implement, run `.\.venv\Scripts\python.exe -m pytest tests -q`, and verify each tab live via `/browser` with zero console errors.
```

## 五、Prompt 模板三（终极抛光）：极端数据压测与反塑料感验收

全站改版完成后，可单独调用 `impeccable` 与 `emilkowalski/skills` 中的 `break-ui` 做一次只修细节瑕疵、不动业务结构的终极抛光：

```markdown
Load workspace skills `impeccable`, `break-ui` (from `emilkowalski/skills`), and `web-design-guidelines`.

Run a bounded visual QA and stress-test pass on `app/static/styles.css` and `app/static/app.js` using `/browser` at `http://127.0.0.1:8890` (`2560x1440`, `1920x1080`, and `1366x768`):
1. **Worst-Case Ad Data Stress Test (`break-ui`)**: Verify zero horizontal overflow, zero overlapping badges, and clean truncation-with-tooltip when rendering long composite IDs (`{site_id}_{store_cr_code}`), long clean domains, `$0.00` zero-spend 48h protection rows, negative ROI deltas, empty filter results, and multi-paragraph SSE streaming markdown in the review hub.
2. **Motion & Slop Audit (`impeccable`)**: Strip any redundant decorative borders or nested card padding bloat; verify every numeric column aligns vertically with `tabular-nums`; confirm all transitions run at 60fps on `transform`/`opacity` only; verify Pinyin IME input never loses composition focus during live filtering.
3. Bump `?v=` in `app/static/index.html` if any static file changed, and run `.\.venv\Scripts\python.exe -m pytest tests -q` to confirm 100% green tests.
```

## 六、人工快速验收清单（30 秒自查）

在 Antigravity 执行完上述 Prompt 并弹出 Artifact 预览时，你只需核对以下 5 点即可放行合并：

- **看 Plan 台账**：确认 Agent 列出的 **1:1 UI Parity Ledger** 完整覆盖了原有的 KPI 卡片、4 组核心图表、赛马表格操作按钮及右滑「判断依据抽屉」，没有任何“为简洁而折叠删除”的字段。
- **看首屏第一眼层级**：`1920x1080` 下无需剧烈滚动即可一眼扫清 **顶部 UTC-8 时钟与预算水位 → 核心指标磁贴与环比微折线 → 漏斗与趋势图表 → 盘中待处理止损/扩量信号**。
- **看财务与广告数字列**：所有消耗、实付、CPA、ROAS 小数点与千分位在表格纵向严格对齐（`tabular-nums` 生效），正负向色彩克制统一（仅在达标扩量、48h 保护期、止损预警处高亮）。
- **试高频丝滑交互**：切换顶栏页签、滑出右侧判断依据抽屉、悬停查看图表十字准星 Tooltip、在搜索框连续输入中文拼音筛选素材，全程无白屏闪烁、无打断拼音组词。
- **看终端门禁输出**：确认 `pytest tests -q` 全绿通过（证明四大安全铁律与 RBAC 角色隔离完好无损）。
