# Ad Brain — Interface Design System (`Precision & Density` + `Data & Analysis`)

> **Repository**: `D:\Ad Brain` (Zero-build vanilla SPA: `app/static/index.html`, `app/static/styles.css`, `app/static/app.js`)
> **Mode**: `Operate` (Multi-Storefront Performance AdTech Command Cockpit)
> **Default Theme**: Deep Obsidian AdTech Dark (`data-theme="dark"`) with persisted Daylight Mode (`data-theme="light"`) toggle.
> **Language Lock**: All user-facing copy strictly `zh-CN` Simplified Chinese; domain codes (`global_cr_id`, `Cxxxx`, `site_id`, `ad_account_id`) wrapped with `translate="no"` and monospace `tabular-nums`.

---

## 1. Domain World & Visual Signature

- **Domain**: Multi-storefront performance advertising trading desk — fixed `UTC-8` settlement cutover (`16:00 BJT`), 1-1-1 ABO creative horse-racing, CPA warning-line (`预警线`) enforcement, dual-layer daily budget cap hard lock, 14-dimension Meta funnel telemetry, intraday stop-loss patrol, and auditable evidence chains.
- **Depth Strategy**: **Whisper-quiet Obsidian surface layering + 1px hairline borders** (`rgba(148, 163, 184, 0.12)`) with a subtle top-edge specular highlight (`inset 0 1px 0 rgba(255, 255, 255, 0.05)`). No heavy drop shadows on dark panels, no triple-nested card wrappers, no decorative neon glows or purple-pink AI gradients.
- **Signature Elements**:
  1. **Sticky Command Strip**: Live `UTC-8` settlement clock + BJT cutover countdown + daily budget cap utilization bar (hidden for `TECH`) + intraday P0 alert status pill (pulsing dot ONLY when active stop-loss anomalies exist).
  2. **AdTech Target KPI Tiles**: Compact Chinese metric label, 28px `tabular-nums` headline figure, inline 28px SVG sparkline or segmented tick bar (`预警线` / budget / ROI benchmark), semantic delta/status cue.
  3. **Interactive SVG Analytics + Shared Glassmorphic Tooltip**: `niceTicks` round gridlines, vertical crosshair hover hit columns, legend series highlighting, unified `#chart-tooltip` (`backdrop-filter: blur(10px)`).
  4. **3px Bottom-Edge Share Bars + Semantic Dot Status Tags**: High-density tables & leaderboards encode relative spend/output directly along the row edge without cluttered background blocks.
  5. **220ms Slide-Over Evidence Drawer**: Smooth iOS-curve right drawer (`cubic-bezier(0.32, 0.72, 0, 1)`) with `Escape` dismiss and `overscroll-behavior: contain`.

---

## 2. Color & Surface Token Architecture

### Dark Theme (Default — `[data-theme="dark"]`, `color-scheme: dark`)
| Token | Value | Role |
| :--- | :--- | :--- |
| `--bg-canvas` | `#080C14` | Root page canvas & unified sidebar base |
| `--bg-panel` | `#0E1525` | Primary stage containers & cards |
| `--bg-elevated` | `#141E33` | Elevated cards, drawers, modals, popovers |
| `--bg-hover` | `#1A2742` | Interactive row / tile hover & active tint |
| `--bg-inset` | `#090E1A` | Form inputs, recessed wells, table headers |
| `--border-hairline` | `rgba(148, 163, 184, 0.12)` | Standard panel & table hairlines |
| `--border-strong` | `rgba(148, 163, 184, 0.24)` | Interactive hover borders & input focus base |
| `--specular-top` | `inset 0 1px 0 rgba(255, 255, 255, 0.05)` | Precision metallic top-edge highlight |
| `--text-primary` | `#F1F5F9` | Headlines, KPI figures, table primary values |
| `--text-secondary` | `#CBD5E1` | Body prose, table secondary copy |
| `--text-muted` | `#94A3B8` | Labels, column headers, chart axes (≥ 5.5:1) |
| `--text-faint` | `#64748B` | Disabled / subtle dividers |
| `--signal-brand` | `#38BDF8` | Primary active accent, traffic/spend series, focus rings |
| `--signal-brand-solid` | `#0EA5E9` | Solid primary button fill |
| `--signal-ok` | `#10B981` | Profitable, below 预警线, winners, scale-up, revenue |
| `--signal-warn` | `#F59E0B` | 48h ABO protection, caution, near budget cap |
| `--signal-err` | `#F43F5E` | Over 预警线, bleeder stop-loss, P0 intraday alert, banned |

### Daylight Theme (`[data-theme="light"]`, `color-scheme: light`)
| Token | Value | Role |
| :--- | :--- | :--- |
| `--bg-canvas` | `#F2F5FA` | Light canvas & sidebar base |
| `--bg-panel` | `#FFFFFF` | Primary cards & containers |
| `--bg-elevated` | `#F8FAFD` | Drawers / hover tiles / tooltips |
| `--bg-hover` | `#EAF0F8` | Table row hover & interactive surface |
| `--bg-inset` | `#EDF2F7` | Recessed boxes & form fields |
| `--border-hairline` | `rgba(15, 23, 42, 0.09)` | Crisp daylight hairlines |
| `--border-strong` | `rgba(15, 23, 42, 0.18)` | Stronger control borders |
| `--text-primary` | `#0F172A` | Primary ink |
| `--text-secondary` | `#334155` | Secondary copy |
| `--text-muted` | `#526074` | Muted labels (≥ 5.8:1 on white) |
| `--text-faint` | `#7B8A9E` | Subtle metadata |
| `--signal-brand` | `#0284C7` | Primary interactive blue |
| `--signal-brand-solid` | `#0369A1` | Primary button fill |
| `--signal-ok` | `#059669` | Healthy / profitable |
| `--signal-warn` | `#D97706` | Caution / protection |
| `--signal-err` | `#E11D48` | Stop-loss / alert |

---

## 3. Typography, Spacing & Radius Grid

- **Fonts (Zero External CDN)**:
  - `--ff-sans`: `"HarmonyOS Sans SC", "HarmonyOS Sans", "PingFang SC", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`
  - `--ff-mono`: `ui-monospace, "JetBrains Mono", "Cascadia Code", SFMono-Regular, Menlo, Consolas, "HarmonyOS Sans SC", monospace`
- **Type Scale (Ratio ~1.22, dense operational cockpit)**:
  - `11px` micro badges / axis ticks / metadata
  - `12px` KPI labels / table headers / secondary captions
  - `13px` dense tables / buttons / form inputs / tooltips
  - `14px` base body copy (line-height `1.55`)
  - `15–16px` (`600`) panel headers (`text-wrap: balance`)
  - `20px` (`600`, `-0.02em`) 14D secondary metric figures
  - `26–28px` (`600`, `-0.025em`) Hero KPI figures (`font-variant-numeric: tabular-nums lining-nums`)
- **Spacing Grid (4px base)**: `4 / 8 / 12 / 14 / 16 / 20 / 24px`.
- **Radius Scale (Concentric)**: `--r-xs: 6px` (chips/mini-buttons) · `--r-s: 8px` (inputs/buttons/14D cells) · `--r-m: 12px` (KPI cards/tables/recessed blocks) · `--r-l: 16px` (stage panels/modals) · `--r-full: 9999px` (pills).

---

## 4. Motion Choreography & 60fps Budget

- **Compositor-Only Rule**: Animate ONLY `transform` and `opacity` (plus lightweight hover `border-color`/`background-color`). **NEVER** use `transition: all` or animate `width`, `height`, `margin`, `padding`, or `top`.
- **Curves**:
  - `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)` (buttons, modals, popovers)
  - `--ease-settle: cubic-bezier(0.16, 1, 0.3, 1)` (tab view settle, KPI mount stagger)
  - `--ease-drawer: cubic-bezier(0.32, 0.72, 0, 1)` (right-hand drawers)
- **Timings**:
  - Button press `:active`: `transform: scale(0.97)` (`110ms var(--ease-out)`)
  - Card hover illumination: `120ms ease` (`border-color`, gated by `@media (hover: hover) and (pointer: fine)`)
  - View entrance: `160ms var(--ease-settle)` (`opacity: 0; translateY(4px)` → settled)
  - KPI tile stagger: `25ms` increment, hard cap `125ms` total
  - Drawers: `220ms var(--ease-drawer)` (`translateX(100%)` → `translateX(0)`)
  - Modals: `180ms var(--ease-out)` (`scale(0.96); opacity: 0` → `scale(1); opacity: 1`)
  - Reduced motion: `@media (prefers-reduced-motion: reduce)` removes all transforms and infinite pulse animations while keeping instant opacity/color feedback.

---

## 5. Non-Negotiable Codebase Guardrails

1. **Zero Forbidden Meta API Literals**: Never introduce the 4 forbidden literals checked by `tests/test_intel_and_tech_rbac.py` anywhere in `app/`.
2. **Strict RBAC Visual Isolation**: `BUYER` sees Gross Sales & Gross ROI + `预警线` only (zero COGS/net profit/POAS/`保本线`); `TECH` sees zero currency symbols or financial telemetry.
3. **Vanilla SPA Contracts**: Use `getAttribute("data-...")` for hyphen-digit attrs (`data-open-8d`); preserve `normalize_sc_ad()` keys; guard IME composition (`e.isComposing`); guard async DOM renders with `STATE.activeTab` + monotonic request IDs; validate `http:`/`https:` on external links; bump `?v=` on static assets.
