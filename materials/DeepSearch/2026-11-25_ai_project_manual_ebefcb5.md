# Peptides Ad Brain — AI Agent 项目说明书（System Manual & `AGENTS.md` Reference）

> **文档用途**：供任何接手本仓库的 AI / Coding Agent 在零先验上下文下快速、准确地理解系统架构、核心业务铁律、完整代码地图、数据库资产、API/SPA 结构、验证门禁以及已逐行核验的深水区风险。  
> **核验基线**：`D:\Ad Brain` · Git Commit `ebefcb5` + 当前工作区未提交代码（含 `intel_cross_analyzer.py` 9 维敌我交叉、`upload_diagnoser.py` 传表联合诊断与基因飞轮、AdLib 收藏夹/热词、任务队列与 15 维访客融合）· 基于 `/improve deep` 全库逐行只读审计生成 · 生成日期 `2026-11-25`。  
> **归档规范**：所有基于 `/improve deep` 生成的项目说明书统一存放在 `D:\Ad Brain\materials\DeepSearch\`，按 `YYYY-MM-DD_ai_project_manual_<short_sha>.md` 命名（`/materials/` 已在 `.gitignore` 中，不污染 Git）。  
> **文档权威度声明**：仓库根目录的 `README.md`、`ARCHITECTURE_TOPOLOGY.md` 与 `peptides_ad_brain_prd_v3_0_final.md` 仍停留在 V3.0 阶段（仍记载 16 表 / 33 路由 / 已废弃的 `CS_BD` 角色与已删除模块）；**一切以本说明书与当前源码实态为准**。

---

## 1. 工程物理边界与不可违背的铁律（Hard Boundaries & Iron Laws）

### 1.1 目录边界
| 路径 | 状态 | AI 操作规则 |
| :--- | :--- | :--- |
| `D:\Ad Brain` | **唯一现役生产仓库** | 所有代码读写、测试执行、架构计划（`plans/`）均在此目录进行 |
| `D:\Ad Brain\materials\DeepSearch\` | **AI 项目说明书归档目录（已 gitignore）** | 每次 `/improve deep` 生成的 AI 项目说明书均输出至此目录 |
| `D:\peptides-ad-brain` | **永久冻结历史目录** | **严禁任何读写、修改或删除** |
| `D:\Ad Brain\_legacy_v21` | **归档旧版 V2.1** | 只读参考，严禁修改或引入其依赖 |
| `D:\Ad Brain\data\` | **本地运行态数据** | 含现役 SQLite 库 `ad_brain_v3.sqlite`、上传图、缓存与会话；**严禁在自动化测试中污染此目录** |
| `D:\Ad Brain\config\*.local.json` & `.env` | **本地敏感配置（已 gitignore）** | 严禁提交进 Git，严禁在日志、计划、注释或输出中摘录任何密钥/密码原文 |

### 1.2 系统四大安全铁律（Four Iron Laws — 设计如此，严禁破坏）
1. **铁律 #1 — 100% 零 Meta Marketing / Graph API 依赖**
   - 物理防多绿盾 BM 关联连坐：Meta 广告消耗/点击/展示数据**仅通过人工导出分国家 CSV/XLSX 离线上传**。
   - **静态门禁（极易踩坑！）**：`tests/test_intel_and_tech_rbac.py:390-400` 扫描 `app/` 下全部 `.py/.js/.css/.html` 文件，**严禁在任何源码、注释或 UI 占位符中出现以下 4 个连续字面量**：
     - `graph.facebook.com`
     - `facebook_business`
     - `Marketing API`
     - `facebook.com/ads/library`
   - *(注：构造外部公开广告资料库跳转链接时，代码库采用字符串分段拼接以通过静态门禁，参见 `app/static/app.js:5321` 与 `app/ingestors/adlib_monitor_engine.py:567-568`。)*
2. **铁律 #2 — 发号权 100% 归属 WordPress 独立站 + 全局复合主键 `{site_id}_{store_cr_code}`**
   - 探针短码 `Cxxxx`（如 `C0001`）必须经 HMAC-SHA256 签名请求独立站 `peptide-core` REST API 幂等签发。
   - **线上在投站点（`store_api_base_url` 为 `http(s)://`）接口失败时，严禁静默降级伪造本地假 `Cxxxx` 编号**；仅 `local://mock-store/...` 站点允许本地模拟发号。
3. **铁律 #3 — 盘中快照（`INTRADAY_DIFF`）与正式日账/学习权重物理隔离**
   - `ad_insights_snapshots` 中 `snapshot_kind = 'INTRADAY_DIFF'` 仅用于盘中吸血鬼止损巡检（`intraday_clinic.py`），被视图 `v_ad_canonical_latest` 严格过滤，**永不参与正式日账、盈亏平衡或评分权重校准**。
4. **铁律 #4 — 预算硬上限锁定 + 历史订单利润静态冻结**
   - 任意站点单日推荐总预算严格满足 `SUM(推荐预算) <= sites.daily_budget_cap_usd`。
   - 订单写入 `unified_orders` 瞬间静态冻结当时汇率（`snapshot_fx_rate`）、百盒货本（`cogs_100box_usd`）与本国运费（`shipping_cost_usd`），后续调汇率/调价绝不篡改历史利润账。

### 1.3 科学认知边界声明（Andromeda Epistemic Charter）
- 外部观测到的永远是穿过 Meta 定向 → Andromeda 检索 → GEM 精排 → 总价值竞价 → Pacing 后的曝光幸存样本，外部 AI **严禁宣称能逆向证明黑箱单层权重**（所有涉及黑箱机制的推断须标注 `【业务工作假设】`）。
- 外部公开广告资料库（ScrapeCreators）**永不证明竞品真实花费或盈亏**，仅作为先验参考，严格从属于自家独立站已结算的 `CPQI`、Within-Site Lift 与 30 天现金 `POAS`。
- 跨站爆款克隆铁律：**只传抽象基因公式 + 独立文生图商业海报 Prompt + 互斥四元组视觉皮肤（`pHash < 80%`），严禁跨 BM 传递原始图片文件**。

### 1.4 角色与数据隔离不变量（RBAC Invariants）
系统存在 3 个现役角色（`app/auth.py`）：
- **`ADMIN`（投放主管）**：全站视野、双口径真实 ROI（含封户残值/号商点位）、货盘拿货成本与售价配置、四层知识库审批/回滚、跨站基因克隆派发、站点与投手管理。
- **`BUYER`（一线投手）**：
  - 严格按 `site_buyer_assignments` 时效排班隔离（`effective_to_gmt IS NULL`），跨站点 / 跨投手请求一律 HTTP `403`。
  - **成本保密铁律**：严禁向 `BUYER` 返回拿货成本（CNY/USD）、单盒净利、毛利率、单素材 `paid_profit_usd` / `pre_ad_*_margin_usd` 或可反推拿货成本的 `cash_poas_ratio` / `net_poas`（当前存在若干回归泄露点，见第 8.1 节）。
- **`TECH`（技术运维）**：
  - 仅可访问采集管道、AI 模型密钥、独立站桥接配置与健康度面板。
  - **零财务铁律**：所有 `/api/tech/*` 响应严禁包含任何财务/金额字段（`spend`、`sales`、`revenue`、`profit`、`cogs`、`gross_paid`、`roas`、`$`）。
- **密钥零下发铁律**：`sites.store_api_hmac_secret`、大模型 `api_key`、ScrapeCreators `api_key` 严禁以明文形式返回任何浏览器接口。

---

## 2. 真实业务背景与运行拓扑（Domain Context）

### 2.1 业务形态与恒定日切时钟
- **业务**：跨境多肽（Research Peptides，10-Vial Lyophilized Kits）多独立站矩阵 Meta 广告自营交易室中枢（前端直购保本放量 + WhatsApp 私域二转复购吃利）。
- **结算时钟**：全系统唯一官方自然日为**恒定美西标准时 `UTC-8`**（无冬夏令时切换，全年固定**北京时间 `16:00` 切日**，`app/utils/tz_clock.py`）。
- **新测排期**：美西 `04:00 PT`（北京时间 `20:00`）启动 1-1-1 ABO 独立测图计划，48 小时保护期内禁止因零实付误关。

### 2.2 双阶段品牌与域名解耦架构
| 阶段 | 对客品牌 (`current_brand_name`) | Meta 过审域名 (`active_clean_domain`) | 独占开关 (`enforce_exclusive_brand`) | 合规判定逻辑 |
| :--- | :--- | :--- | :---: | :--- |
| **阶段一（当前验证期 · 多站共牌）** | 统一为 `VialCove` | 各站独立过审域（仅给 Meta 审核/斗篷路由看） | `0`（关） | **绝不拿域名单词比对图片 Logo**；`VialCove` 瓶贴/COA 正常放行，仅拦截针头/医疗词/跨站高相似撞图 |
| **阶段二（后续每人独立蓝V期）** | 按单站配置各投手专属蓝V品牌 | 各站独立过审域 | `1`（开） | 严格校验画面与文案必须为本站 `current_brand_name`；拦截旧 `VialCove` 残留（`BRAND_MISMATCH`）与兄弟站蓝V串牌（`CROSS_SITE_BRAND_LEAK`） |

### 2.3 当前现役 6 站点绑定拓扑
- `s0006`（李军）：`sarnovea.com` · 线上 WP `peptide-core 0.34.13` 桥接已通
- `s0007`（阳）：`rovkazar.com` · 线上 WP 桥接已通
- `s0008`（光辉）：`lumornea.com` · 线上 WP 桥接已通
- `s0009`（老毛）：`korgavex.com` · 线上 WP 桥接已通
- `s0010`（芒果）：`dalhoben.com` · 线上 WP 桥接已通
- `s0011`（地瓜）：待配置正式域名（暂走 `local://mock-store/s0011`）

---

## 3. 系统架构与核心数据流

```mermaid
flowchart TB
    subgraph Browser["浏览器 SPA (app/static/app.js · 10,718 LOC · 左侧折叠边栏 + 宽屏 Bento Grid)"]
        UI_ADM["ADMIN (8页签含任务队列)"]
        UI_BUY["BUYER (8页签含任务队列)"]
        UI_TECH["TECH (3页签)"]
    end

    subgraph FastAPI["FastAPI 网关 (app/main.py · 168 路由 · 127.0.0.1:8890)"]
        AUTH["app/auth.py\nPBKDF2 + Session + 403隔离"]
        JOBS["AIJobManager + _run_db_worker\n有界线程池 + SSE 流式复盘 + 任务队列"]
        LIFE["AutoLifecycleController\n定时独立站同步 + 日切复盘"]
    end

    subgraph Core["核心业务层 (46 Python 模块 · 43,833 LOC)"]
        ING["Ingestors (7模块)\nfb_csv / store_sync / sku_sheet / adlib_monitor(含收藏夹与热词)"]
        ENG["Engines (14模块)\nhorse_race / margin / knowledge_calibrator / bayes / cockpit\n+ intel_cross_analyzer(9维交叉) + upload_diagnoser(联合诊断与基因飞轮)"]
        AI["AI Orchestration (11模块)\nllm_router / review_hub / battle_planner / pre_launch_gate\ncreative_analyzer / visual_exclusivity_lock + horse_race_reuse_advisor(复用与克隆)"]
        INT["Integrations (2模块)\nstore_link_api (WP HMAC) / external_bridges (CAPI & Roxy RO)"]
    end

    subgraph Storage["本地持久化"]
        DB[("SQLite WAL\ndata/ad_brain_v3.sqlite\n36 张表 + 1 视图")]
        FS[("本地文件\ndata/uploads/ · data/intel_media/\nconfig/scrapers.local.json · data/ai_runtime.json")]
    end

    subgraph External["外部协同系统 (零 Meta Graph API)"]
        WP["5 家 WordPress 独立站\npeptide-core 0.34.13\nHMAC-SHA256 REST"]
        SC["ScrapeCreators API\n公开广告库检索 + 8维穿透 + 9维交叉"]
        LLM["Gemini Native / OpenAI 兼容\n多模态审图 + 深度推理 + 5区商业海报"]
    end

    UI_ADM & UI_BUY & UI_TECH --> AUTH --> FastAPI
    FastAPI --> JOBS & LIFE
    FastAPI --> ING & ENG & AI & INT
    ING & ENG & AI & INT --> DB & FS
    INT <-->|"User-Agent: AdBrain-Bridge/1.0\nX-AdBrain-Site + HMAC"| WP
    ING -->|"可选本地代理 127.0.0.1:8800"| SC
    AI & ENG --> LLM
```

---

## 4. 代码仓库全量地图（46 个现役 Python 模块 · 43,833 LOC + 静态前端）

### 4.1 入口、鉴权、配置与底座
| 文件 | 行数 | 职责 |
| :--- | ---: | :--- |
| `app/main.py` | 4,177 | 单闭包 `create_app()` 定义全部 **168 个 FastAPI 路由**、lifespan 生命周期与 `_run_db_worker` / `_submit_db_ai_job` 调度 |
| `app/auth.py` | 142 | PBKDF2 密码校验、`SessionManager`（`sessions_v3.json`）、`enforce_roles`/`enforce_site_scope`/`enforce_user_scope` |
| `app/settings.py` | 103 | 环境变量解析 `AppSettings`（`.env` 驱动） |
| `app/config/dynamic_registry.py` | 502 | SQLite 动态配置注册中心（站点、排班、国家规则、收款通道、词库、超参数） |
| `app/db/schema.py` | 1,268 | **36 张表 + 1 视图** DDL 与幂等在线迁移 `_run_v31_idempotent_migrations`（已收窄 `BANNED_INQUIRY_PHRASE` 放行源头直供文案） |
| `app/db/seed.py` | 714 | 首次建库出厂字典（国家规则、收款通道、合规词库、初始权重、可选演示数据） |

### 4.2 数据接入与外部协同层（`app/ingestors/` & `app/integrations/`）
| 文件 | 行数 | 职责 |
| :--- | ---: | :--- |
| `app/ingestors/adlib_monitor_engine.py` | 2,914 | **现役外部素材库核心（大幅扩编）**：ScrapeCreators 多词并发检索、美妆/零售噪音与 DPA 宏过滤、动态热词管理（`adlib_hot_keywords_json`）、团队收藏夹与自定义文件夹（`adlib_favorite_folders_json` + `intel_creatives.funnel_intel_json`）、监控基线对比、单条 8 维穿透、独立站零额度侦察、无头 Chrome CDP 1440px 去弹窗长截图与单飞缩略图缓存 |
| `app/ingestors/store_sync.py` | 2,426 | 独立站真值入库：订单/利润冻结、测试单剥离、15 维访客与漏斗同步、条码 SKU 映射、未登记野广告归位、高清素材哈希回填 |
| `app/integrations/store_link_api.py` | 1,414 | WordPress `peptide-core 0.34.13` 双桥客户端（HMAC-SHA256、`options`/`issue`/`update-landing`/`relink-ad`/`pull`、`<=62天` 分窗） |
| `app/ingestors/fb_csv_parser.py` | 953 | Meta 离线导出 CSV/XLSX 解析（`utf-8-sig`/`gb18030`）、双目标识别（网站购物 vs 消息对话）、防重入库与历史死户识别 |
| `app/ingestors/sku_sheet_importer.py` | 741 | 货盘成本表/前端售价表灵活导入、双币种折算、5 版快照与一键回滚 |
| `app/integrations/external_bridges.py` | 216 | `peptides-capi-suite` 像素槽位监控 + `roxy-asset-vault` 只读挂库 + 号商报充与同主体防连坐预警 |
| `app/ingestors/legacy_archive_importer.py` | 308 | 存量老站未绑码历史数据分仓归档（⚠️ 含硬编码桌面路径待清理） |
| `app/ingestors/intel_scraper.py` | 2,223 | ⚠️ **大部分已被 `adlib_monitor_engine.py` 取代**：仅 `scrapers.local.json` 读写与 `sync_tech_user_to_db` 仍活跃，`IntelScraperDaemon.start()` 已禁用 |
| `app/ingestors/funnel_probe.py` / `app/intel_cli.py` | 505 / 67 | ⚠️ 仅被旧 `intel_scraper` / CLI 引用的遗留模块 |

### 4.3 量化引擎层（`app/engines/`）
| 文件 | 行数 | 职责 |
| :--- | ---: | :--- |
| `app/engines/horse_race_engine.py` | 4,594 | **核心赛马引擎（最大文件）**：全队素材赛马评分、`evaluate_running_ads_unified`、16:00 预算作战蓝图、收银台双段流失诊断、赢家晋升与废图拉黑 |
| `app/engines/knowledge_calibrator.py` | 1,403 | **V4 四层混合知识库引擎**：Gate 1(T+72h) / Gate 2(早期封户删失) / Gate 3(单站隔离) / Gate 4(周度暂存审批与一键回滚) + 新增收银台护盾（Cashier Shield Gate）+ L1/L2/L3 经验贝叶斯后验 |
| `app/engines/intel_cross_analyzer.py` | 1,129 | **🆕 第 9 维敌我交叉情报引擎**：打通 `adlib_deep_cache` 数据孤岛，将外部广告 8 维快照与本站 SKU/订单/四层后验/访客/VoC/词库交叉碰撞，输出「值不值得借鉴？怎么借？」总—分—总决策简报（缓存 `CROSS_VERDICT_V6:*`）并向审图实验室/复盘中心提供同行 8D 上下文 |
| `app/engines/bayes_creative_recommender.py` | 948 | 80% 稳健赢家 + 20% 探索的 Thompson Sampling 跨站防撞素材处方单生成与 AI 5 区海报驱动（已替换旧硬编码模板） |
| `app/engines/margin_and_breakeven.py` | 862 | 动态 30 日实单保本 CPA、双口径 ROI 账本（含死户/号商点位）、多档拿货成本模拟器、扩量 ROAS 沙盒 |
| `app/engines/evidence_builder.py` | 733 | **🆕 升级双源 S/A/B/C 访客融合引擎**：跨表聚合广告、订单、WA 询盘；`build_cited_visitors()` 已支持从老表 `SESSION_14D` 无缝回退至 WordPress `STORE_BRIDGE_15D`（`store_profiles_json` + `store_daily_truth_json` + C 级 WebView/浏览器兼容告警） |
| `app/engines/cockpit_builder.py` | 678 | 投手个人看板与主管总览 4 组趋势/漏斗/SKU 气泡图数据装配（已修复零流量时误报缺探针/最弱环节） |
| `app/engines/sku_market_demand.py` | 607 | 站内实销 + 结账意向 + 外部同行热度（含 `adlib_deep_cache` 融合）的三源选品净利排行 |
| `app/engines/upload_diagnoser.py` | 593 | **🆕 传表联合诊断 + L2A 客观特征提取 + 基因学习飞轮引擎**：CSV 上传后自动融合 Meta 前端 × 独立站 S/A/C 访客 × 实付订单 × CAPI 断层定位 4 阶段瓶颈（`HOOK_WEAK`/`CLOAK_OR_BOT`/`TRAFFIC_MISALIGNED`/`CASHIER_DROP_SHIELD`/`PROFIT_PRESSURE`/`HEALTHY_SCALING`/`WARMING_OBSERVE`）；提供 `extract_l2a_objective_features` 与 `GET /api/learning/gene-flywheel` |
| `app/engines/auto_lifecycle.py` | 556 | 后台守护线程：45 分钟定时拉取线上独立站真值、90 秒轻量状态检查、日切自动生成日报与记忆沉淀 |
| `app/engines/rubric_calibrator.py` | 275 | 冷启动(Phase A) → 校准期(Phase B) → 严控期(Phase C) 软门禁权重进化 |
| `app/engines/topology_auditor.py` / `ai_job_manager.py` / `intraday_clinic.py` | 185 / 184 / 175 | 表结构健康审计 / 有界线程池异步任务队列（含 `meta` 与摘要提取） / 盘中吸血鬼止损巡检 |

### 4.4 AI 编排与合规层（`app/ai/`）
| 文件 | 行数 | 职责 |
| :--- | ---: | :--- |
| `app/ai/review_hub.py` | 2,281 | 交互式 AI 复盘中心：跨表上下文 + 同行 8D 上下文挂载、预热缓存、SSE 流式对话（`/api/review/stream`）与自动记忆归档 |
| `app/ai/creative_analyzer.py` | 1,199 | 独立审图实验室：融合 L2A 客观特征 + 同行 8D/9D 交叉简报 + 本站正负案例的 20 维心理拆解与四段式文案/改图指令 |
| `app/ai/pre_launch_gate.py` | 1,165 | 上新前 3 秒红线安检 + pHash 跨站撞图/废图黑名单门禁 + 独立站直发 `Cxxxx`（现已把处方里的 `parent_seed_cr_id` 写入 `creatives_vault`） |
| `app/ai/periodic_reporter.py` | 1,165 | 日报 / 周报 / 月报双流生成与待办行动兑现率追踪 |
| `app/ai/llm_router.py` | 952 | 双引擎路由（Gemini Native REST + OpenAI 兼容）、PII 脱敏、思考档位（`thinkingLevel`/`thinkingBudget`）与异步 SSE 流 |
| `app/ai/visual_exclusivity_lock.py` | 926 | 跨站视觉机位/载体/摆阵/配色四元组排他锁 + 60 天封户视觉指纹避让 + 5 区 1:1 商业海报英文 Prompt 生成 |
| `app/ai/battle_planner.py` | 906 | 每日 AI 首席操盘官预算排布与 5 区商业海报建组指令（含硬预算上限校验） |
| `app/ai/horse_race_reuse_advisor.py` | 858 | **🆕 赛马素材 AI 复用顾问 & 跨站安全基因克隆派发器**：同站 4 态机（锁原帖 Post ID 扩量 / 跨 PR 副仓 / 同站防疲劳衍生 / 保护期留观）+ 主管端多站并行文生图克隆并一键下发脱敏处方单至目标投手今日任务 |
| `app/ai/memory_vault.py` | 856 | 双螺旋持久记忆：投手个人防呆记忆 + 全局业务规律提炼/审批/回滚 |
| `app/ai/buyer_coach.py` | 674 | 投手 5 维能力雷达与千人千面带教评估 |
| `app/ai/compliance_scanner.py` | 334 | 针头/医疗词/假折扣/双阶段品牌（共牌 `VialCove` vs 独立蓝V防串牌）确定性扫描器 |
| `app/ai/gemini_client.py` | 11 | ⚠️ 无任何引用方的废弃兼容别名 |

### 4.5 工具与前端静态层（`app/utils/` & `app/static/`）
- `app/utils/`: `image_hash.py` (347L, 多维抗裁切/镜像 pHash & 色彩指纹 + 媒体 URL 解析)、`tz_clock.py` (231L, 恒定 UTC-8 结算日历)、`table_reader.py` (229L, 零依赖 CSV/TSV/XLSX 读取器)、`stats_math.py` (89L, 不完全 Gamma 与 Spearman 秩相关)。
- `app/static/`:
  - `app.js` (**10,718 LOC**，单 IIFE 零打包 SPA，`?v=395`)
  - `styles.css` (**2,068 LOC**，`?v=390`，含左侧折叠边栏 `#app-sidebar` 与 1720px 宽屏 Bento Grid 系统)
  - `index.html` (127 LOC — ⚠️ 第 125 行存在多余的 `</script></script>` 闭合标签)
  - `onboarding_guide.md` (52 LOC，未随近两次迭代更新)
  - 本地自托管字体 `HarmonyOS_Sans_SC_*.woff2`（内网零 CDN）

---

## 5. 数据库全量资产（SQLite WAL · 36 张表 + 1 视图）

数据库路径：`data/ad_brain_v3.sqlite`（由 `app/db/schema.py` 幂等初始化；较 `391f2c3` 表结构数量未变）。

| 域分组 | 表名清单 | 关键设计约束 |
| :--- | :--- | :--- |
| **站点、权限与动态配置 (9)** | `sites`, `users_and_buyers`, `site_buyer_assignments`, `country_market_rules`, `sku_catalog_margins`, `payment_channels`, `ad_accounts_ledger`, `compliance_and_brand_lexicon`, `system_hyperparams_and_dicts` | `sites` 含 `current_brand_name`/`enforce_exclusive_brand`/`active_clean_domain`/`bridge_site_key`；全局汇率唯一权威键为 **`fx_usd_cny`**（默认 `6.67`）；`system_hyperparams_and_dicts` 亦存 `adlib_hot_keywords_json` 与 `adlib_favorite_folders_json` |
| **素材资产与归因真值 (7 + 1 视图)** | `creatives_vault`, `store_reclaimed_ads_map`, `scoring_rubric_weights`, `ad_insights_snapshots`, `visitor_profiles_14d`, `unified_orders`, `whatsapp_inquiries_ledger` + 视图 **`v_ad_canonical_latest`** | `creatives_vault.global_cr_id` 为 `{site_id}_{store_cr_code}`；含 `parent_seed_cr_id`（已由复用派发→生链写通）、`store_profiles_json`(15维) 与 `store_daily_truth_json`；`v_ad_canonical_latest` 严格过滤 `DAILY_CANONICAL` |
| **赛马晋升与作战排布 (2)** | `site_winner_staging_slots`, `site_ai_battle_plans` | 阶段 B/C 胜图入 `WAITING_3_PACK` 槽；作战表按站点+日期缓存 |
| **V4 四层混合知识库 (5)** | `creative_slot_posteriors`, `contrastive_case_vault`, `whatsapp_voc_insights`, `creative_prescriptions_log`, `knowledge_sync_staging` | 后验表含 L1/L2/L3 槽位 + `adlib_longevity_boost` + `voc_demand_boost`；`contrastive_case_vault` 含 3 种 `polarity`（`POSITIVE_WINNER` / `DEAD_ACCOUNT_GEM` / `NEGATIVE_PITFALL`） |
| **复盘、审图与双螺旋记忆 (8)** | `buyer_periodic_reports`, `buyer_memory_vault`, `domain_rule_memory`, `rule_tuning_audit_log`, `creative_lab_analyses`, `ai_review_sessions`, `ai_review_messages`, `buyer_growth_evaluations` | `ai_review_*` 支撑多轮 SSE 复盘会话；`buyer_periodic_reports` 区分 `DAILY`/`WEEKLY`/`MONTHLY` |
| **外部同行素材库与监控 (5)** | `intel_creatives`, `intel_runs`, `intel_ai_summaries`, `adlib_monitoring_baselines`, `adlib_deep_cache` | `adlib_deep_cache` 跨全员共享 `AD_SUMMARY`/`AD_DETAIL`/`PAGE_PROFILE`/`SITE_RECON`/`UK_REF`/`COMPANY_ADS`/`LANDING_INFO`/`CROSS_VERDICT_V6`；团队收藏夹复用 `intel_creatives(starred=1)` 与 `funnel_intel_json["favorite"]` |

---

## 6. FastAPI 路由分组（168 路由）与三角色前端 SPA 架构

### 6.1 核心 API 路由域（`app/main.py`）
- **鉴权与工作台**：`/api/auth/*` (4)、`/api/workbench` (1)、`/api/clock` (1)、`/api/health` (1)、`/api/me/*` (3)、`/api/onboarding/guide` (1)
- **数据导入、联合诊断与独立站双桥**：`/api/csv/upload` + **`POST /api/csv/upload-ai-diagnosis`** (2)、`/api/store/*` (6)、`/api/orders/ingest` (1)、`/api/visitors/ingest` (1)、`/api/wa-inquiries/ingest` (1)、`/api/creatives/*` (5)
- **赛马、复用克隆、作战与盘中**：`/api/horse-race/*` (7，新增 **`POST /api/horse-race/ai-reuse-plan`** 与 **`POST /api/horse-race/dispatch-reuse-prescriptions`**)、`/api/battle-plan/*` (2)、`/api/intraday/{site_id}` (1)、`/api/skus/market-demand` (1)
- **V4 知识库、飞轮、处方与 VoC**：`/api/knowledge/*` (4)、**`GET /api/learning/gene-flywheel`** (1)、`/api/recommendations/*` (3)、`/api/voc/*` (5)
- **AI 审图、复盘、带教与任务队列**：`/api/creative-lab/*` (2)、`/api/review/*` (8，含 SSE `POST /api/review/stream`)、`/api/memory/*` (12)、`/api/reports/*` (4)、`/api/coaching/*` (2)、`/api/ai-jobs/*` (2)
- **外部素材库、8 维穿透、9 维交叉与收藏夹**：`/api/adlib/*` (**27**，新增 **`GET|POST /api/adlib/ad/{ad_id}/cross-site-analysis`**、`/hot-keywords*`、`/favorites*`) + 遗留 `/api/intel/*` (3)
- **管理配置与技术运维**：`/api/admin/*` (30)、`/api/tech/*` (11)、`/api/ai/*` (3)、`/api/sites/*` & `/api/ad-accounts/*` (3)、安全媒体路由 `/api/media/*` (3) & `/intel-media/*` (1)

### 6.2 前端三角色左侧折叠边栏（`#app-sidebar`，`app/static/app.js`）
- **`ADMIN_TABS` (8)**：`overview`(全盘数据总览) · `creatives_sku`(全队素材与选品) · `adlib`(外部素材库) · `creative_lab`(素材解析与改优) · `knowledge_vault`(知识库进化中心) · `review_rules`(全盘复盘与规则) · `config`(系统与货盘配置) · **`task_queue`(任务队列)**
- **`BUYER_TABS` (8)**：`my_cockpit`(个人数据看板) · `campaigns_creatives`(计划与赛马表现) · `today_tasks`(今日任务指引) · `creative_lab`(素材解析改优) · `adlib`(外部素材库) · `issue_link`(生成投放链接) · `my_review_growth`(复盘与成长诊断) · **`task_queue`(任务队列)**
- **`TECH_TABS` (3)**：`tech_scrapers`(采集管道运维) · `tech_ai`(AI 引擎配置) · `tech_health`(站点与埋点健康)

---

## 7. 运行命令、环境变量与验证门禁

### 7.1 核心命令（Windows PowerShell，工作目录 `D:\Ad Brain`）
```powershell
# 启动服务（本机开发）
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8890

# 全量回归测试（17 个测试文件 · 8,942 LOC · 86 项用例 — 当前基线 86 passed, 1 warning）
.\.venv\Scripts\python.exe -m pytest tests -q

# 新能力快速冒烟
.\.venv\Scripts\python.exe -m pytest tests/test_ai_driven_prompts_and_hr_reuse.py tests/test_joint_diagnosis_and_9th_dim_cross.py tests/test_adlib_monitoring_and_8d.py -q
```

### 7.2 17 套自动化测试分布
- **架构、安全与隔离 (5)**：`test_v3_acceptance.py` · `test_v31_refactor.py` · `test_security_and_isolation_001.py` · `test_operability_and_legacy_isolation.py` · `test_topology_closure.py`
- **赛马、CSV 归因与策略 (4)**：`test_horse_race_war_room.py` · `test_csv_attribution_and_strategy_004.py` · `test_real_csv_and_daily_plan.py` · `test_fbadsmentor_v34_upgrades.py`
- **知识库、审图与 AI 复用 (3)**：`test_knowledge_vault_and_recommender.py` · `test_lab_to_link_parity_003.py` · **`test_ai_driven_prompts_and_hr_reuse.py` (新)**
- **外部情报、8D/9D 交叉与联合诊断 (3)**：`test_intel_and_tech_rbac.py` · `test_adlib_monitoring_and_8d.py` · **`test_joint_diagnosis_and_9th_dim_cross.py` (新)**
- **WordPress 双桥与 UI/缓存对齐 (2)**：`test_wp_adbrain_bridge.py` · `test_meta_1to1_ui_and_cache_005.py`

### 7.3 关键环境变量与本地配置文件（严禁写入源码或 Git）
- **路径与模式**：`ADBRAIN_HOST`, `ADBRAIN_PORT`, `ADBRAIN_DATA_DIR`, `ADBRAIN_DB_PATH`, `ADBRAIN_UPLOADS_DIR`, `ADBRAIN_SCRAPERS_CONFIG`, `SEED_DEMO_RECORDS`（生产务必设为 `0`，详见第 8.3 节）
- **AI 与外部采集**：`LLM_PROVIDER` (`gemini_native`|`openai_compatible`), `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_PRO_MODEL`, `GEMINI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_BASE_URL`, `SCRAPECREATORS_API_KEY`, `SCRAPECREATORS_BASE_URL`, `ADBRAIN_MEDIA_PROXY`（默认可选本地代理 `http://127.0.0.1:8800`）
- **本地运行态文件**：`data/ai_runtime.json`、`config/scrapers.local.json`、`data/sessions_v3.json`
- **已知依赖漂移**：`requirements.txt` 仍缺少运行期依赖 `websockets`（`adlib_monitor_engine.py:1916`）与 Windows `tzdata`（`tz_clock.py:11`），仍挂着未使用的 `google-genai>=1.0.0`，且 `Starlette 1.10` 在测试时持续报 `httpx2` 废弃警告。

---

## 8. 给后续 AI 的高危避坑清单（基于 `2026-11-25` `/improve deep` 全量实证）

> **状态更新（较 `2026-11-24` 已解决）**：① `app.js` 静态扫描禁用词已清零（86/86 测试全绿）；② 4 处 `data-*-8d` 的 HTML5 `dataset` 陷阱已改为 `getAttribute()`；③ `evidence_builder.py` 已实现 `STORE_BRIDGE_15D` 15 维访客双源回退（前端全局抽屉仍待展开渲染）；④ 复用派发→生链已写通 `creatives_vault.parent_seed_cr_id`。  
> **以下为当前代码库仍活跃的真实缺陷与红线陷阱（含精准行号），改任何相关模块前务必规避或顺手修复：**

### 8.1 安全、成本保密与租户隔离（高危）
1. **Gemini API Key 通过 URL 查询串泄漏到 `last_error`**（`app/ai/llm_router.py:495,499,509,659,708,802,843`）：仍用 `params={"key": ...}`，HTTP 异常时把带明文密钥的 URL 写入 `self.last_error`；`test_connection(override)`（`L896-901`）允许替换 `base_url` 带出已存密钥。**必须改用 `x-goog-api-key` 请求头并对异常 URL 脱敏**。
2. **`BUYER` 拿货成本/毛利与 `cash_poas_ratio` 泄露（已扩大至 6 处）**：
   - `horse_race_engine.py:2324-2330`（下发 `paid_profit_usd`/`pre_ad_*_margin_usd`/`cash_poas_ratio`/`net_poas`）
   - `battle_planner.py:145,149,156,160,630` & `horse_race_reuse_advisor.py:113,127,262`（对 `BUYER` 硬编码 `viewer_role="ADMIN"`）
   - **新漏点**：`upload_diagnoser.py:508,528,537`（`/api/learning/gene-flywheel`）、`intel_cross_analyzer.py:996`（`our_slot_cash_poas`）、`creative_analyzer.py:723,735,857`（含 `lesson_summary_cn` 内的 `POAS` 文本）。
3. **未绑站投手越权回退 & 跨站案例泄露**：
   - 当未分配站点的 `BUYER`（`allowed_site_ids == []`）省略 `site_id` 调用 `cross-site-analysis` / `stage-for-lab` / `creative-lab/analyze` 时，`intel_cross_analyzer.py:305-309` 与 `creative_analyzer.py:451-455` 会回退到 `reg.list_sites(active_only=True)[0]`（泄露兄弟站数据！）；
   - `intel_cross_analyzer.py:517` 查 `contrastive_case_vault` 用 `WHERE site_id = ? OR country_code = 'US'`，把兄弟站案例混进 `BUYER` 的 9 维交叉分析。
4. **路径穿越写文件 & 弱前缀校验**：
   - `adlib_monitor_engine.py:2314,2332-2333`（`ingest-to-kb` / `favorites/save`）直接把未清洗的客户端 `aid` 拼进 `perm_name = f"sc_{aid}_{md5_hex[:10]}.jpg"` 写盘；
   - `adlib_monitor_engine.py:2272-2275` 用 `str(target).startswith(str(base_dir))`（可被兄弟目录前缀绕过，必须改用 `target.is_relative_to(base_dir)`）；`intel_cross_analyzer.py:91-99` 与 `horse_race_reuse_advisor.py:57-60` 读本地图缺少 `is_relative_to` 校验；`main.py:407-415` `_is_within_allowed_roots` 仍放行整个 `root_dir`。
5. **SSRF、跳转复检与流式媒体头缺失**：
   - `adlib_monitor_engine.py:196-218` `is_safe_public_http_url()` 仅做正则匹配无 DNS/`ipaddress` 解析，`is_fb_cdn_url()` 放行 `*.facebook.com` 且缺协议检查，多处 `follow_redirects=True` 未逐跳复检；
   - `main.py:3895-3915` 流式 `/api/adlib/media` 漏加 `_safe_media_headers`（`nosniff` + `sandbox` CSP），且 `main.py:3927` / `adlib_monitor_engine.py:2156` 放行 `image/svg+xml`。
6. **共享收藏夹 / 热词 / 复用派发 / `AIJobManager` 越权与覆盖**：
   - 任意 `BUYER` 可覆盖/删除他人收藏夹、团队文件夹与自定义热词（`adlib_monitor_engine.py:668,2481-2648`），或通过伪造 `ad_seed` + `force_refresh=True` 污染共享 `CROSS_VERDICT_V6` 缓存（`intel_cross_analyzer.py:814,961`）；
   - `main.py:1949` & `horse_race_reuse_advisor.py:628-719` 未校验 `dispatch_mode` 白名单（非法值可绕过 `ADMIN` 拦截落入跨站克隆），也未校验客户端回传的 `reuse_plan`；
   - `ai_job_manager.py:47-51,103` `dedup_key` 不含 `(user_id, viewer_role)`，双人并发触发同站异步任务会导致 `BUYER` 轮询 404 或 `ADMIN` 拿到脱敏结果；
   - `store_sync.py:284,597,818` 无条件 `INSERT OR REPLACE` 仍允许跨站覆盖同主键订单/访客。
7. **前端 `<a href>` 协议注入 XSS**：`app.js:5836,5854,6146,6271,6322,6379,6408` 渲染外部链接仅做 `esc()` 未校验 `http:`/`https:`。

### 8.2 新模块与核心引擎的真实数据/逻辑 Bug（必看！）
8. **🆕 `adlib_deep_cache` 生产者与消费者字段名脱节（生产态静默失效！）**：
   - `adlib_monitor_engine.py:1701,1872` 实际写入 `product.name`、`metrics.registered`、`metrics.rank`、顶层 `whatsapp`；
   - `intel_cross_analyzer.py:237,383,402-405,1097,1112` 与 `sku_market_demand.py:247` 却读取 **`product.title`、`rdap.created`、`trancoRank`、`contacts.whatsapp`**（测试因手工伪造旧键名掩盖了该 Bug），导致真实缓存下域名年龄、Tranco 排名与竞品 WA 恒为空。
9. **🆕 `DEAD_ACCOUNT_GEM` 死户赢家被反转为负面避坑案例**：`upload_diagnoser.py:537-538` 与 `creative_analyzer.py:751-752` 用 `polarity != "POSITIVE_WINNER"` 归类避坑，把死户爆款全塞进负面教材（`intel_cross_analyzer.py:524` 则直接丢弃），且 `upload_diagnoser.py:532` 全局 `LIMIT 24` 在赢家 ≥24 时会截断全部负面避坑案例。
10. **🆕 Cashier Shield Gate 顺序倒置 + 无时间窗**（`knowledge_calibrator.py:607,643-649`）：第 607 行先给后验槽记了一次 `0.0` 败绩，第 643 行才判收银台护盾，且第 645 行查全历史订单未按时间窗过滤。
11. **🆕 `evidence_builder` 15 维日期切片回退与 `upload_diagnoser` `limit=60` 截断**：
    - `evidence_builder.py:516-554` 在日期过滤命中 0 天时会回退加总素材**全历史累计值**；
    - `upload_diagnoser.py:269` 单广告查访客漏传 `site_ids`/日期窗，且 `L191-235` 用 `limit=60` 切片加总全站消耗与实付营收。
12. **🆕 `SAME_SITE_PR` 派发错用美区皮肤与自相矛盾文案**（`horse_race_reuse_advisor.py:179,644,705-707`）：派发波多黎各副仓时仍按 `"US"` 分配视觉锁与生图提示词，并嘱咐投手申请新 `Cxxxx`（与同文件禁换 `Cxxxx` 规则矛盾）。
13. **🆕 `sku_market_demand.py:239-318` 矩阵信号断链**：`adlib_deep_cache` 的 `deep_matrix_ads_cnt` / `competitor_scraped_prices_usd` 下游未消费，且 `COMPANY_ADS` 未累进 `external_peer_ads_cnt` 导致热点同步跳过矩阵 SKU。
14. **既有账本与汇率陷阱仍未修**：
    - `store_sync.py:2397,2400`：`"paid" in "unpaid"` 把 CSV 未支付单算成 `PAID` 实付，空 SKU 默认 `"RT40"`；
    - 汇率键唯一标准为 **`fx_usd_cny`**（`6.67`）——切勿抄 `bayes_creative_recommender.py:52` 和新 `intel_cross_analyzer.py:408` 里的错误键名 **`fx_rate_usd_cny`**（`7.20`），且需统一调用 `resolve_sku_effective_cost_cny()`；
    - `fb_csv_parser.py:786-824` 单日与多日 Meta CSV 重叠会重复计费或误删未覆盖日；
    - 时间口径必须用 `UTC-8`（现存偏差：`pre_launch_gate.py:101`、`periodic_reporter.py:462`、`knowledge_calibrator.py:577`）。

### 8.3 并发、性能、SQL 与无头 Chrome 陷阱
15. **9 维交叉分析每次弹窗烧 2 倍 Vision LLM + 2,000 次正则重建**：`app.js:6551,6599` 在 `t=0` 与 `t=4.5s` 连发两次 `with_ai: true`（因 `loaded_dims` 增长必穿透缓存），且 `intel_cross_analyzer.py:812` 在查缓存前就读/拉 8 MB 原图；`_match_skus_in_text` 在循环内反复调用 `_build_sku_matchers` 重编译正则。
16. **SQLite 锁库与事件循环规范**：
    - 严禁在 `async def` 路由中直接跑同步 SQLite 写 / 120s 独立站拉取 / PBKDF2，也不应在持有 `con=Depends(get_db)` 时再 await `_run_db_worker`（反例：`main.py:1907,1943,3415`）；
    - 严禁在 SQLite 事务内做外网下载、LLM 调用或 DDL（反例：`store_sync.py:1409-1534`、`intel_scraper.py:2083-2151`），严禁裸用 `con.execute("BEGIN")`（`knowledge_calibrator.py:990,1125,1164`、`memory_vault.py:685,767`）；
    - `SEED_DEMO_RECORDS` 默认 `True` 导致 `auto_lifecycle.py:479` 跳过后台 45 分钟同步守护线程；
    - 缺失关键复合索引（`intel_creatives(ext_ad_id)`、`ad_insights_snapshots(global_cr_id, country_code)`、`unified_orders(attributed_cr_id, ...)`、`adlib_deep_cache(cache_kind, fetched_at DESC)`）且 `COALESCE(settlement_date_pt, ...)` 破坏索引。
17. **AdLib 并发与 Chrome CDP 陷阱**：
    - `adlib_monitor_engine.py:2081,2161` 缩略图用固定 `.tmp` 名在 Windows 并发下抛 `PermissionError`；收藏夹/热词 JSON 写 `system_hyperparams` 无锁无 `BEGIN IMMEDIATE`；
    - `adlib_monitor_engine.py:67,1919-2021` 全局 `_CHROME_SEM(1)` 内无超时读 `stderr` 可死锁，共享 `chrome_shot_profile` 且 `proc.kill()` 不清理 Windows 子进程树。

### 8.4 前端 SPA (`app/static/app.js` 10,718 LOC) 专属避坑
18. **🆕 任务队列轮询、派发按钮与未挂载 UI 缺陷**：
    - `app.js:293-331,384-424,493-524`：250ms 重写悬浮胶囊 `innerHTML` 致点击失效；`setInterval(async, 1100)` 无重入锁且吞掉重启后的 `404` 无限轮询，还与 `callAiAsync` 的 850ms 循环双倍轮询；
    - `app.js:711-718` & `ai_job_manager.py:152` 读错作战表键名（`headline_cn`/`strategy_md` 而非 `headline_summary_cn`/`dual_layer_rationale_cn`），预览弹窗吐原始 JSON；
    - `app.js:4855` 派发按钮置灰立即被 `withAiLoading` 的 `finally`（`L997`）还原；`main.py:1972` 派发 `dedup_key` 漏了 `target_site_ids`；
    - `app.js:5058-5172` 基因飞轮面板（`renderGeneFlywheelSectionHtml`）已写好但**未挂载到任何页签**；
    - `app.js:2663,8601` `STATE.pendingReviewQuestion` 永不清零；`index.html:125` 存在重复 `</script></script>` 标签。
19. **🆕 仍未收口的既定前端陷阱**：
    - `normalize_sc_ad()` 字段名还有 11 处未对齐（`app.js:5901-7261` 仍读 `ad.avatar`/`ad.destLabel`/`ad.pageCat`/`ad.type==="carousel"`，后端实际发 `pageAvatar`/`destLabelCn`/`category`/`cards`）；
    - 3 处搜索框在 `input` 中全量重写 `#app-main` 打断中文拼音 IME（`app.js:4923,7542,9565`）；
    - `switchTab`/`openModal`/9 维切站/Creative Lab 队列完成回调缺少单调序号守卫，存在切页后旧请求覆写或清掉正在编辑的表单的风险；
    - 跨分析送审图实验室丢弃所选 `site_id`（`app.js:5409,2934`）；`loadIntelGalleryData()` 仍在发已废弃的 `/api/adlib/curated-vault` 请求；顶部工具栏换行时（861–1150px）会遮挡固定 `top: 53px` 的左侧边栏。
    - 改 `app.js`/`styles.css` 后务必同步递增 `app/static/index.html` 的 `?v=` 版本号，并且涉及 `data-*-<数字>` 属性时永远用 `getAttribute()` 而非 `dataset.*`。

### 8.5 测试编写规范
20. **严禁硬编码固定日历日期**（现有 11/17 套测试硬编码 2025/2026-11 日期，跨月有集体过期风险），新测试一律基于 `today_pt_str()` 相对计算；**禁止手造脱离生产者的假缓存 JSON**（优先走真实 producer 函数 + Mock HTTP），并用 `with TestClient(app)` + 清除宿主 API Key 环境变量保证隔离。

---

## 9. 既有演进记录与高杠杆下一步（Roadmap）

- **Wave 1（已完成 · `plans/001`–`005`）**：Git 基线与初版安全隔离（`071a88c`）、清废弃 OA 与旧 AdLib（`92d00d3`）、审图室→生链打通（`0a7c066`）、CSV/归因/16:00 预算修复（`c813c70`）、Meta 1:1 界面与多户止损（`af363ce`）。
- **近期迭代（`f27fe28`..`ebefcb5` + 工作区）**：V4 四层混合知识库 & 80/20 贝叶斯处方、跨站视觉排他锁、VoC 客户原声管道、`AIJobManager` 异步任务队列、ScrapeCreators 外部素材库（8 维穿透 + 收藏夹 + 热词 + 9 维敌我交叉情报）、赛马 AI 复用顾问 & 跨站基因克隆一键派发、传表联合诊断（含 15 维访客融合）与基因学习飞轮、左侧折叠边栏 + 宽屏 Bento 布局。
- **当前最高杠杆治理优先级**：
  1. **立刻止血（P0）**：修通 `intel_cross_analyzer` ↔ `adlib_monitor_engine` 缓存字段脱节、修复 `DEAD_ACCOUNT_GEM` 反转与 `Cashier Shield Gate` 顺序、消除 9 维弹窗双倍 Vision LLM 烧额、补齐 `BUYER` 成本/POAS 与跨站隔离、修复 Gemini Key 查询串泄露与 `ad_payload.id` 路径穿越；
  2. **稳态收口（P1）**：挂载基因学习飞轮面板、修复任务队列轮询/预览/派发按钮、补齐 `index.html:125` 标签与剩余 11 处 `normalize_sc_ad` 字段、修准 CSV `"unpaid"` 订单状态与 `fx_usd_cny` 汇率键、解决 `SEED_DEMO_RECORDS` 守护线程耦合与 SQLite 复合索引；
  3. **工程与体验进阶（P2）**：合并投手「每日操盘与表现」单页流、在全局「数据依据」抽屉展开 15 维访客结构、补齐私域 WhatsApp 二转录单入口、建立 `tests/conftest.py` 消除 12 月测试过期、清理 ~2,800 行遗留 `intel_scraper` 死代码并按路由/原生 ES Module 拆分上帝文件。
