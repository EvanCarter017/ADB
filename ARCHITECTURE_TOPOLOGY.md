# Peptides Ad Brain V3.0 全维度系统架构拓扑总览

> **基准代码库**：`D:\Ad Brain`（V3.0 全动态解耦版，16 张 SQLite WAL 表 + 1 个规范化视图 + 21 个 Python 核心模块 + 33 个 FastAPI 端点 + 零外部 CDN 响应式工作台；旧版 V2.1 归档于 `D:\Ad Brain\_legacy_v21`，原 `D:\peptides-ad-brain` 保持原样）。

---

## 一、跨系统物理部署与“四死全活”安全边界拓扑

本图展示 **Ad Brain V3.0** 与 Meta 离线导出流、三大本地协同系统（独立站总后台、`peptides-capi-suite`、`roxy-asset-vault`）及大模型推理层之间的物理连接、数据流向与 **4 条不可逾越的安全铁律**。

```mermaid
flowchart TB
    subgraph ClientLayer["浏览器终端 (内网零 CDN · 本地 IBM Plex Sans)"]
        U_ADMIN["投资总监 ADMIN\n(全局视野 · 配置热更新)"]
        U_BUYER["一线投手 BUYER (1..M)\n(M:N 授权站点视野)"]
        U_CS["私域客服 CS_BD\n(仅 60s 拒付抢救 & WA 二转)"]
    end

    subgraph ExternalMeta["Meta 外部广告环境 (物理防关联隔离区)"]
        META_UI["Roxy 独立指纹窗口\nMeta Ads Manager"]
        META_API["Meta Marketing / Graph API"]
    end

    subgraph AdBrain["Peptides Ad Brain V3.0 (FastAPI · 127.0.0.1:8890)"]
        GW["RBAC 鉴权与路由网关\napp/main.py + app/auth.py"]
        REG["动态表驱动配置注册中心\napp/config/dynamic_registry.py"]
        ING["离线数据解析与同步层\nfb_csv_parser.py + store_sync.py"]
        ENG["量化精算与决策引擎层\nmargin + vso + intraday + calibrator"]
        AI_CORE["AI 双轨审图 · 裂变 · 带教层\npre_launch_gate + cloner + coach"]
        INT["外部协同适配器层 (Auto / Live / Mock)\nstore_link_api.py + external_bridges.py"]
        DB[("SQLite WAL 核心库\ndata/ad_brain_v3.sqlite\n(16 张全解耦表 + 1 视图)")]
        FS[("本地静态文件存储\ndata/uploads/ + sessions_v3.json\n+ ai_runtime.json + mock_store")]
    end

    subgraph SiblingSystems["同级本地协同生态"]
        STORE["协同系统 1: 独立站多站点总后台\n4个内部 HMAC REST API + 订单/14维画像"]
        CAPI["协同系统 2: peptides-capi-suite V3.2\n1主力留_fbc + K-1热备剥_fbc 像素槽"]
        ROXY["协同系统 3: roxy-asset-vault V2.3\nSQLite 只读挂载 (号商点位/母主体/死户)"]
    end

    subgraph ModelLayer["AI 推理与兜底层"]
        GEMINI["Google Gemini API\n(google-genai / v1beta REST)"]
        FALLBACK["本地确定性规则与模板兜底\n(无 Key 时自动无缝降级)"]
    end

    U_ADMIN & U_BUYER & U_CS -->|"Cookie / Bearer HTTPS-Local"| GW
    META_UI -->|"人工离线导出分国家 CSV / XLSX\n(utf-8-sig / gb18030)"| ING
    GW -.->|"铁律 #1: 100% 严禁调用\n杜绝多绿盾 BM 关联连坐"| META_API

    GW --> REG & ING & ENG & AI_CORE
    ING & ENG & AI_CORE --> REG
    AI_CORE --> INT
    GW --> INT
    REG & ING & ENG & AI_CORE & INT --> DB
    AI_CORE & INT & GW --> FS

    INT <-->|"铁律 #2: HMAC-SHA256 + idempotency_key\n唯一发号权 Cxxxx 双向闭环"| STORE
    INT -->|"只读拉取槽位健康灯与断层差"| CAPI
    INT -->|"SQLite URI mode=ro 只读挂载"| ROXY

    AI_CORE -->|"结构化 JSON + 多模态图片"| GEMINI
    AI_CORE -->|"未配置密钥时降级"| FALLBACK
```

> [!IMPORTANT]
> **“四死全活”核心边界落点**
> - **铁律 #1（零 Meta API）**：已通过 [test_v3_acceptance.py](file:///D:/Ad%20Brain/tests/test_v3_acceptance.py#L61-L72) 静态全库扫描锁死 `app/` 下严禁出现 `graph.facebook.com` 与 `facebook_business`。
> - **铁律 #2（发号权归独立站）**：所有探针短码 `Cxxxx` 必须经 [store_link_api.py](file:///D:/Ad%20Brain/app/integrations/store_link_api.py) 幂等请求签发，并拼装全局复合主键 `{site_id}_{store_cr_code}`。
> - **铁律 #3（盘中与权重物理隔离）**：`INTRADAY_DIFF` 盘中快照被视图 `v_ad_canonical_latest` 彻底过滤，且 [intraday_clinic.py](file:///D:/Ad%20Brain/app/engines/intraday_clinic.py) 永不写 `scoring_rubric_weights`。
> - **铁律 #4（预算硬锁 + 历史账本冻结）**：[vso_leaderboard.py](file:///D:/Ad%20Brain/app/engines/vso_leaderboard.py#L343-L349) 代码级 `assert` 强校验 `SUM <= daily_budget_cap_usd`；[store_sync.py](file:///D:/Ad%20Brain/app/ingestors/store_sync.py#L283-L296) 订单入库瞬间静态冻结当时汇率、百盒货本与本国运费。

---

## 二、代码模块分层依赖拓扑

完整映射 `D:\Ad Brain\app\` 内 **21 个 Python 模块 + 3 个零打包静态前端文件** 的依赖关系。

```mermaid
flowchart LR
    subgraph UI["表现层 app/static/"]
        HTML["index.html"]
        CSS["styles.css + fonts/"]
        JS["app.js\n(7大页签 SPA)"]
    end

    subgraph Entry["接入与安全层 app/"]
        MAIN["main.py\n(33个 FastAPI 路由)"]
        AUTH["auth.py\n(PBKDF2 · Session · 403隔离)"]
        SET["settings.py\n(.env 全变量注入)"]
    end

    subgraph IngestInt["入库与协同层"]
        FBCSV["ingestors/fb_csv_parser.py"]
        STSYNC["ingestors/store_sync.py"]
        STAPI["integrations/store_link_api.py"]
        EXTBR["integrations/external_bridges.py"]
    end

    subgraph Engines["量化引擎层 app/engines/"]
        MARGIN["margin_and_breakeven.py"]
        VSO["vso_leaderboard.py"]
        INTRA["intraday_clinic.py"]
        CALIB["rubric_calibrator.py"]
    end

    subgraph AILayer["AI 决策层 app/ai/"]
        GATE["pre_launch_gate.py"]
        CLONE["cross_site_cloner.py"]
        COACH["buyer_coach.py"]
        GEM["gemini_client.py"]
    end

    subgraph Foundation["动态配置 · 工具 · 数据底座"]
        DREG["config/dynamic_registry.py"]
        U_HASH["utils/image_hash.py\n(64-bit 2D-DCT pHash)"]
        U_TBL["utils/table_reader.py\n(gb18030 + XLSX + 坏ID拦截)"]
        U_MATH["utils/stats_math.py\n(Gamma-Poisson + Spearman)"]
        SCHEMA["db/schema.py\n(16表 + 1视图)"]
        SEED["db/seed.py\n(出厂字典 + 演示数据)"]
    end

    JS --> MAIN
    HTML --> CSS & JS
    MAIN --> AUTH & SET & SCHEMA & SEED
    MAIN --> FBCSV & STSYNC & STAPI & EXTBR
    MAIN --> MARGIN & VSO & INTRA & CALIB
    MAIN --> GATE & CLONE & COACH & GEM

    FBCSV --> DREG & U_TBL
    STSYNC --> DREG & MARGIN
    STAPI --> DREG & SET
    EXTBR --> DREG & SET

    MARGIN --> DREG
    VSO --> DREG & MARGIN
    INTRA --> DREG
    CALIB --> DREG & MARGIN & VSO & U_MATH

    GATE --> DREG & CALIB & STAPI & U_HASH & GEM
    CLONE --> DREG & MARGIN & STAPI & GEM
    COACH --> DREG
    GEM --> SET
    AUTH --> DREG & SET
    SEED --> AUTH & DREG & STSYNC & U_HASH
```

### 核心文件直达索引

| 分层 | 文件 | 核心职责 |
| :--- | :--- | :--- |
| 入口与配置 | [main.py](file:///D:/Ad%20Brain/app/main.py) · [auth.py](file:///D:/Ad%20Brain/app/auth.py) · [settings.py](file:///D:/Ad%20Brain/app/settings.py) | FastAPI 生命周期、33 个 REST 接口、3 角色 RBAC 403 拦截、`.env` 路径解耦 |
| 数据库与配置 | [schema.py](file:///D:/Ad%20Brain/app/db/schema.py) · [seed.py](file:///D:/Ad%20Brain/app/db/seed.py) · [dynamic_registry.py](file:///D:/Ad%20Brain/app/config/dynamic_registry.py) | 16 张 SQLite WAL 表、部分唯一索引、`v_ad_canonical_latest` 视图、全表热读写 |
| 入库与协同 | [fb_csv_parser.py](file:///D:/Ad%20Brain/app/ingestors/fb_csv_parser.py) · [store_sync.py](file:///D:/Ad%20Brain/app/ingestors/store_sync.py) · [store_link_api.py](file:///D:/Ad%20Brain/app/integrations/store_link_api.py) · [external_bridges.py](file:///D:/Ad%20Brain/app/integrations/external_bridges.py) | 双编码 CSV 解析、测试单剥离、14 维机型反推与 7 天指纹缝合、60s 抢救台、独立站 4 API、CAPI/Roxy 桥接 |
| 量化引擎 | [margin_and_breakeven.py](file:///D:/Ad%20Brain/app/engines/margin_and_breakeven.py) · [vso_leaderboard.py](file:///D:/Ad%20Brain/app/engines/vso_leaderboard.py) · [intraday_clinic.py](file:///D:/Ad%20Brain/app/engines/intraday_clinic.py) · [rubric_calibrator.py](file:///D:/Ad%20Brain/app/engines/rubric_calibrator.py) | 快照级毛利、动态保本 CPA、双口径 ROI、SKU 巡检、VSO 赛马、三仓预算硬锁、盘中急诊、T+N 校准 |
| AI 与工具 | [pre_launch_gate.py](file:///D:/Ad%20Brain/app/ai/pre_launch_gate.py) · [cross_site_cloner.py](file:///D:/Ad%20Brain/app/ai/cross_site_cloner.py) · [buyer_coach.py](file:///D:/Ad%20Brain/app/ai/buyer_coach.py) · [gemini_client.py](file:///D:/Ad%20Brain/app/ai/gemini_client.py) · [image_hash.py](file:///D:/Ad%20Brain/app/utils/image_hash.py) · [table_reader.py](file:///D:/Ad%20Brain/app/utils/table_reader.py) · [stats_math.py](file:///D:/Ad%20Brain/app/utils/stats_math.py) | 双轨审图与预选包、1 变 N 裂变、RAG 误差沉淀、五维雷达与每日 1 问、DCT `pHash`、Spearman 秩相关 |
| 前端工作台 | [index.html](file:///D:/Ad%20Brain/app/static/index.html) · [styles.css](file:///D:/Ad%20Brain/app/static/styles.css) · [app.js](file:///D:/Ad%20Brain/app/static/app.js) | 多角色自适应交易室 SPA（7 大功能页签 + 一键复制 + 热配置面板） |

---

## 三、全库 16 张表 + 1 视图实体关系拓扑 (ER Topology)

为了确保清晰可读，按业务领域拆分为 **子图 A（组织、站点、财务与动态字典 · 表 1～9）** 和 **子图 B（素材、投放快照、14 维画像、统一营收与 AI 进化 · 表 10～16 + 规范化视图）**。

### 子图 A：组织排班、分国家规则、通道货盘与动态字典（表 1～9）

```mermaid
erDiagram
    sites {
        text site_id PK
        text site_display_name
        text current_brand_name
        text active_clean_domain
        int has_cloak_enabled
        text allowed_devices_json
        text store_api_base_url
        text store_api_hmac_secret
        real daily_budget_cap_usd
        real secondary_geo_cap_usd
        text active_promos_json
    }

    users_and_buyers {
        text user_id PK
        text username UK
        text buyer_code UK
        text display_name
        text role
        int weekly_explore_quota
        int weekly_explore_used
        int is_active
    }

    site_buyer_assignments {
        int assignment_id PK
        text site_id FK
        text user_id FK
        text assignment_role
        text roxy_folder_code
        text effective_from_gmt
        text effective_to_gmt
    }

    ad_accounts_ledger {
        text ad_account_id PK
        text site_id FK
        text vendor_code
        text owner_entity_name
        real topup_fee_rate
        text account_status
        real total_topup_usd
        real unexported_burn_usd
        real refundable_bal_usd
    }

    country_market_rules {
        text country_code PK
        text market_tier
        text default_lang_tag
        real shipping_cost_usd
        real fallback_breakeven_cpa
        real single_test_abo_usd
        real stage1_spend_usd
        real stage2_spend_usd
        real whale_cart_threshold_usd
    }

    sku_catalog_margins {
        text sku_code PK
        text spec_label
        real retail_price_usd
        real cost_100box_cny
        text pricing_warning_tag
        int is_promoted_focus
    }

    payment_channels {
        text channel_code PK
        real fee_rate
        real reserve_rate
        int reserve_days
        int is_rate_provisional
        text rescue_templates_json
    }

    compliance_and_brand_lexicon {
        int lexicon_id PK
        text entry_type
        text scope_site_id
        text pattern_text
        text severity
        int is_active
    }

    system_hyperparams_and_dicts {
        text config_key PK
        text config_value_json
        text description_cn
    }

    sites ||--o{ site_buyer_assignments : "M:N 时效排班 (主责唯一索引)"
    users_and_buyers ||--o{ site_buyer_assignments : "一人多店 / 换岗交接"
    sites ||--o{ ad_accounts_ledger : "下挂活跃与死户账本"
    sites ||--o{ compliance_and_brand_lexicon : "站点级或全局词条作用域"
```

### 子图 B：素材生命周期、Meta 快照、14 维画像、统一营收与 AI 校准闭环（表 10～16 + 视图）

```mermaid
erDiagram
    sites {
        text site_id PK
    }
    users_and_buyers {
        text user_id PK
    }
    ad_accounts_ledger {
        text ad_account_id PK
    }
    payment_channels {
        text channel_code PK
    }

    creatives_vault {
        text global_cr_id PK
        text site_id FK
        text created_by_user_id FK
        text store_cr_code
        text parent_seed_cr_id
        text file_md5
        text image_phash
        text tracking_url
        real ai_pre_score
        int is_exploration_bypass
        real alpha_score
        text t3_settled_at
        text lifecycle_state
    }

    store_reclaimed_ads_map {
        text site_id PK
        text meta_ad_id PK
        text reclaimed_cr_code
        text global_cr_id FK
    }

    ad_insights_snapshots {
        int snapshot_id PK
        text batch_id
        text snapshot_kind
        text ad_account_id FK
        text site_id
        text user_id_at_time FK
        text global_cr_id FK
        int is_unregistered_wild
        text ad_id
        text country_code
        real spend_usd
        int fb_purchases
    }

    v_ad_canonical_latest {
        int snapshot_id
        text ad_account_id
        text global_cr_id
        text country_code
        real spend_usd
    }

    visitor_profiles_14d {
        text visit_id PK
        text site_id
        text store_cr_code
        text global_cr_id
        text utm_content
        text device_tier_inferred
        text ip_type
        text funnel_stage
        text prob_fingerprint
    }

    unified_orders {
        text order_id PK
        text order_source
        text site_id
        text user_id_at_time FK
        text attributed_cr_id
        text customer_hash
        text country_code
        int avs_conflict_flag
        int is_internal_test
        text payment_status
        text payment_channel FK
        real gross_paid_usd
        real snapshot_fx_rate
        real cogs_100box_usd
        real shipping_cost_usd
        real acct_net_profit_usd
        text rescue_status
    }

    scoring_rubric_weights {
        text feature_key PK
        text rule_tier
        real initial_weight
        real active_weight
        real proposed_weight
        int empirical_n
        real lift_vs_baseline
        int rubric_version
    }

    rag_case_memory {
        int case_id PK
        text global_cr_id FK
        text case_type
        real predicted_pre_score
        real final_alpha_score
        text distilled_rule_text
    }

    sites ||--o{ creatives_vault : "拥有素材 (site_id+store_cr_code唯一)"
    users_and_buyers ||--o{ creatives_vault : "创作归属人"
    creatives_vault ||--o{ store_reclaimed_ads_map : "未登记广告追认归位"
    creatives_vault ||--o{ ad_insights_snapshots : "按 Cxxxx / 归位关联消耗"
    ad_accounts_ledger ||--o{ ad_insights_snapshots : "广告户快照归属"
    ad_insights_snapshots ||--|| v_ad_canonical_latest : "仅保留最新 DAILY_CANONICAL"
    creatives_vault ||--o{ visitor_profiles_14d : "cr锁母本 + utm_content锁实例"
    creatives_vault ||--o{ unified_orders : "探针 / WA备注 / 7天指纹归因"
    payment_channels ||--o{ unified_orders : "按通道扣费与压款"
    users_and_buyers ||--o{ unified_orders : "成单时刻当值主责人快照"
    creatives_vault ||--o{ rag_case_memory : "预测误差 >=25分 复盘入库"
    creatives_vault }o..o{ scoring_rubric_weights : "满 T+3 后驱动周度胜率重算"
```

---

## 四、三角色 RBAC 隔离与 `M:N` 换岗不断账权限拓扑

展示 [auth.py](file:///D:/Ad%20Brain/app/auth.py) 与 [dynamic_registry.py](file:///D:/Ad%20Brain/app/config/dynamic_registry.py#L283-L343) 如何实现**严格物理隔离**与**换岗历史不断账**。

```mermaid
flowchart TD
    REQ["HTTP 请求携带 Cookie (pab_v3_session)\n或 Authorization: Bearer"]
    AUTH_CHK{"会话有效性校验\nSessionManager.resolve_user_id"}
    R401["返回 HTTP 401 未登录"]

    ROLE_SPLIT{"读取 users_and_buyers.role"}

    subgraph RoleAdmin["角色 1: ADMIN (投资总监)"]
        A_SITES["视野 = 全部 sites (1..N)"]
        A_CAPS["全盘双口径 ROI · 号商报充 · CAPI槽\nT+N审批 · 1变N裂变 · 四死全活配置"]
    end

    subgraph RoleBuyer["角色 2: BUYER (一线投手)"]
        B_QUERY["查 site_buyer_assignments\nWHERE effective_to_gmt IS NULL"]
        B_SCOPE{"请求 site_id\n在授权集合内?"}
        B_403["返回 HTTP 403 越权物理隔离拦截"]
        B_VIEW["仅可见本站点三仓配额 · 双轨审图生链\nVSO赛马 · 盘中急诊 · 14维画像 · 个人带教\n(剥离 store_api_hmac_secret 与 AI明文Key)"]
    end

    subgraph RoleCS["角色 3: CS_BD (专职私域客服)"]
        C_SCOPE{"访问路径仅限\n抢救台 / 录单 / 挽回?"}
        C_403["返回 HTTP 403 角色权限拦截"]
        C_VIEW["仅可见授权站点 60s 拒付大单队列\n双语挽回话术 · WA 二转复购录入\n(零广告账户与生链权限)"]
    end

    subgraph Handover["M:N 时效换岗不断账机制 (示例: s0009 老毛 -> 李军)"]
        H1["旧记录关闭: LM effective_to_gmt = T_handover"]
        H2["新记录开启: LJ effective_from_gmt = T_handover, to = NULL\n(部分唯一索引 ux_site_active_primary_buyer 保障唯一主责)"]
        H3["T_handover 之前订单/快照: user_id_at_time = u_lm (永久归老毛)"]
        H4["T_handover 之后订单/快照: user_id_at_time = u_lj (独立算李军)"]
    end

    REQ --> AUTH_CHK
    AUTH_CHK -- "无效/过期" --> R401
    AUTH_CHK -- "通过" --> ROLE_SPLIT

    ROLE_SPLIT -- "ADMIN" --> A_SITES --> A_CAPS
    ROLE_SPLIT -- "BUYER" --> B_QUERY --> B_SCOPE
    B_SCOPE -- "否 / 访问 /api/admin/*" --> B_403
    B_SCOPE -- "是" --> B_VIEW
    ROLE_SPLIT -- "CS_BD" --> C_SCOPE
    C_SCOPE -- "否" --> C_403
    C_SCOPE -- "是" --> C_VIEW

    A_CAPS -.->|"POST /api/admin/assignments"| H1 --> H2
    H2 --> H3 & H4
```

---

## 五、业务闭环时序拓扑 A：17:00 双轨审图、探索签与独立站 API 双向发证

精确还原 [pre_launch_gate.py](file:///D:/Ad%20Brain/app/ai/pre_launch_gate.py) 与 [store_link_api.py](file:///D:/Ad%20Brain/app/integrations/store_link_api.py) 的四步握手闭环。

```mermaid
sequenceDiagram
    autonumber
    actor Buyer as "一线投手 (BUYER)"
    participant UI as "审图与生链舱 (app.js)"
    participant Gate as "双轨安检门 (pre_launch_gate.py)"
    participant DB as "SQLite (词库/权重/素材库)"
    participant AI as "Gemini Client (或本地兜底)"
    participant Store as "独立站后台 API (Live / Mock)"

    Buyer->>UI: 上传静态主图 + 三槽位文案 + 主页名 + 目标国
    UI->>Gate: POST /api/creatives/pre-audit (Multipart)
    Gate->>Store: GET /api/v1/ad-brain/sites/{site_id}/link-options (HMAC)
    Store-->>Gate: 返回合法枚举 (钩子/形式/卖点/语言/专辑与单品路由)

    rect rgb(254, 243, 242)
        Note over Gate,DB: 第一轨 Hard Gate (0样本永久硬红线 · 探索签不可绕过)
        Gate->>Gate: 计算 MD5 + 64-bit 2D-DCT pHash + 提取 PNG 隐藏文本
        Gate->>DB: 比对跨站 pHash > 80% & 全局 BLACKLISTED > 85%
        Gate->>DB: 实时加载 compliance_and_brand_lexicon (含废弃品牌/他站品牌/乱码主页)
        Gate->>DB: 核对 active_promos_json 虚假折扣 & sku_catalog_margins 毫克规格
        Gate->>AI: 可选多模态视觉审查 + 生成直购优化文案
        AI-->>Gate: 返回视觉违规项 / 特征标签 / 建议预选包
    end

    rect rgb(236, 253, 243)
        Note over Gate,DB: 第二轨 Soft Scoring & Phase A/B/C 门控
        Gate->>DB: 读取 scoring_rubric_weights 计算动态软评分
        Gate->>DB: 评估结案量决定 Phase A(纯建议) / B(校准) / C(严控)
        Gate->>DB: 写入 DRAFT_xxx (或 HARD_BLOCKED) 留痕
    end

    Gate-->>UI: 返回审查结论 + 可微调 6 项《预选链接创建包》+ 探索签状态

    alt 命中第一轨 HARD_GATE_BLOCK
        UI-->>Buyer: 红灯阻断 · 置灰生链按钮 (探索签亦禁止绕过)
    else 第一轨通过 (含 Phase B/C 勾选消耗 1 张 20% 探索签)
        Buyer->>UI: 微调或确认预选包 -> 点击【确认并签发探针链接】
        UI->>Gate: POST /api/creatives/confirm-link
        Gate->>Store: POST /creatives/register-link (HMAC + idempotency_key + assets[])
        Store-->>Gate: 正式签发 store_cr_code (C0004) + 完整带宏 tracking_url
        Gate->>DB: 主键升级为 s0010_C0004 (LINK_ISSUED) + 扣减探索签(若启用)
        Gate-->>UI: 回传 global_cr_id + 完整追踪 URL + 标准广告名 (一键复制)
    end

    opt 后续更换落地页
        Buyer->>UI: 点击【切换落地页】
        UI->>Store: PATCH /creatives/{cr_code}/landing (HMAC)
        Store-->>UI: 返回新 URL 并置位 url_needs_meta_sync = 1 (页面置顶红条提醒替换 Meta 旧链)
    end
```

---

## 六、业务闭环数据流 B：离线 CSV、14 维画像、归因瀑布、财务快照锁与 60s 抢救

完整呈现 [fb_csv_parser.py](file:///D:/Ad%20Brain/app/ingestors/fb_csv_parser.py)、[store_sync.py](file:///D:/Ad%20Brain/app/ingestors/store_sync.py)、[margin_and_breakeven.py](file:///D:/Ad%20Brain/app/engines/margin_and_breakeven.py) 与 [intraday_clinic.py](file:///D:/Ad%20Brain/app/engines/intraday_clinic.py) 的三流汇聚与物理隔离机制。

```mermaid
flowchart TB
    subgraph Stream1["数据流 1: Meta 离线分国家 CSV / XLSX"]
        S1_IN["拖拽 CSV / XLSX\n(fb_csv_parser.py)"]
        S1_DEC["自动编码探测\nutf-16 -> utf-8-sig -> gb18030 -> gbk"]
        S1_CLEAN["丢弃空汇总行 · 拦截科学计数法坏 ID\n合并双购买列 · 严分 US / PR 国家桶"]
        S1_LINK["正则提取 Cxxxx 或查归位表\n未命中标红 is_unregistered_wild=1"]
        S1_FORK{"snapshot_kind 分流墙"}
        S1_CANON["DAILY_CANONICAL\n-> 视图 v_ad_canonical_latest\n(同日多次导表自动去重)"]
        S1_INTRA["INTRADAY_DIFF\n-> 5.2 盘中急诊室\n算 ΔSpend 揪 CBO 吸血鬼与 CAPI 掉线"]
    end

    subgraph Stream2["数据流 2: 独立站 14 维一方访客画像"]
        S2_IN["访客探针日志入库\n(visitor_profiles_14d)"]
        S2_TIER["逻辑视口 (如 440x956) + OS 版本\n反推 TIER_1_FLAGSHIP / 2 / 3"]
        S2_FP["生成 14 维组合概率指纹\nprob_fingerprint = sha1(city|isp|os|screen|lang)"]
        S2_INSIGHT["样本门槛 N >= 30 保护\n机房IP >25% 告警 · 旗舰iOS早盘护组盾"]
    end

    subgraph Stream3["数据流 3: 独立站全状态订单 & WA 私域单"]
        S3_IN["订单入库 (store_sync.py)"]
        S3_SCRUB{"命中 9 组内部测试号\ntest_account_patterns?"}
        S3_TEST["标记 is_internal_test=1\n全局 ROI 与 VSO 彻底隔离"]
        S3_ATTR["4 级归因瀑布:\n1. EXACT_PROBE (?cr=Cxxxx)\n2. WA_REF_CODE ([Ref: s0010-C0003])\n3. RECLAIMED_AD (归位表)\n4. 7天 FINGERPRINT_STITCH (指纹缝合)"]
        S3_FREEZE["铁律 #4 静态快照冻结:\n锁定下单刻 FX=6.67 + 百盒货本 + 本国运费\n后续改汇率/运费绝不改历史利润"]
        S3_STATUS{"payment_status 判定"}
        S3_PAID["PAID 实付单\n更新双口径真实总消耗 ROI\n& 滚动30天分国家动态保本 CPA"]
        S3_FAIL["FAILED / PENDING / CANCELLED\n检测 PR 006xx-009xx AVS 冲突\n同客 24h 重试合并为 1 VSO"]
        S3_RESCUE["60 秒大单拒付黄金抢救台\n按 payment_channels 渲染 EN/ES 话术\n一键 WA 催付 -> 挽回成交反哺原素材"]
    end

    RUBRIC[("scoring_rubric_weights\n5.1/5.3 审图权重表")]

    S1_IN --> S1_DEC --> S1_CLEAN --> S1_LINK --> S1_FORK
    S1_FORK -- "收盘/7日回溯" --> S1_CANON
    S1_FORK -- "盘中急诊" --> S1_INTRA
    S1_INTRA -.->|"铁律 #3: 物理隔离禁止反向修改"| RUBRIC

    S2_IN --> S2_TIER --> S2_FP --> S2_INSIGHT
    S2_FP -->|"7天窗口找回无UTM孤儿单"| S3_ATTR

    S3_IN --> S3_SCRUB
    S3_SCRUB -- "是" --> S3_TEST
    S3_SCRUB -- "否" --> S3_ATTR --> S3_FREEZE --> S3_STATUS
    S3_STATUS -- "已付" --> S3_PAID
    S3_STATUS -- "拒付/卡单" --> S3_FAIL --> S3_RESCUE
    S3_RESCUE -->|"POST /api/orders/recover"| S3_PAID

    S1_CANON --> S3_PAID
```

---

## 七、素材四阶赛马状态机与 `T+N` 权重自进化闭环拓扑

精确描述 [vso_leaderboard.py](file:///D:/Ad%20Brain/app/engines/vso_leaderboard.py)、[rubric_calibrator.py](file:///D:/Ad%20Brain/app/engines/rubric_calibrator.py) 与 [cross_site_cloner.py](file:///D:/Ad%20Brain/app/ai/cross_site_cloner.py) 的状态流转与周度反馈闭环。

```mermaid
stateDiagram-v2
    [*] --> DRAFT: "上传静态主图与三槽位文案"

    DRAFT --> HARD_BLOCKED: "命中第一轨保命红线 (pHash>80% / 医疗词 / 废弃品牌 / 假折扣)"
    HARD_BLOCKED --> DRAFT: "整改文案或重绘画面后重提"

    DRAFT --> READY_FOR_LINK: "第一轨通过 (Phase A直接放行 / Phase B-C达标或备探索签)"
    READY_FOR_LINK --> LINK_ISSUED: "确认预选包 -> 调独立站 API 签发 Cxxxx"
    LINK_ISSUED --> TESTING: "按国家投入纯美区 $25 ABO 单组单图赛马"

    TESTING --> TESTING: "高 CPM 但前端健康 或 14维旗舰iOS高纯度保护 (严禁误杀)"
    TESTING --> RETIRED: "Stage 1 前端止损 或 Stage 2 单次满$45全零 (先退役防错杀)"
    TESTING --> OBSERVE: "Stage 3: 0实付但产生 >=1 笔真实大单拒付 VSO (留24h抢救)"
    OBSERVE --> TOP10_ACTIVE: "WhatsApp 挽回成单且 CPA <= 动态保本线"
    OBSERVE --> RETIRED: "24h 抢救未兑现且满终审花费"

    RETIRED --> BLACKLISTED: "累计独立测试 >=2次 或 累计空烧 >=$85 且 曝光>=1200 仍0 VSO"
    BLACKLISTED --> [*]: "永久写入全局废图硬拦截库 (pHash > 85% 秒拦)"

    TESTING --> TOP10_ACTIVE: "Stage 4: 实付CPA <= 动态保本线 或 >=2 VSO达标"
    TOP10_ACTIVE --> TOP10_ACTIVE: "切入主力 100% CBO (<=+25%扩量) + 触发 1变N 跨站克隆"
```

### 周度 `T+N`（72h）双闭环自进化拓扑

```mermaid
flowchart LR
    SETTLE["静置满 t3_settle_hours (72h)\n且消耗 >= stage2_spend_usd\n锁定 t3_settled_at 结案池"]
    LOOP1["闭环一 (个体误差复盘)\n|ai_pre_score - alpha_score| >= 25分\n-> 写入 rag_case_memory 供下次审图召回"]
    LOOP2["闭环二 (群体特征胜率 Lift)\n覆盖 AI特征 + 独立站 hook/selling_point\nlambda = clamp(n/40, 0, 1)\nproposed = (1-lambda)*init + lambda*emp"]
    BACKTEST{"Phase 门控回测\nN_settled & Spearman >= 0.40\n& 高分组胜率增益 >= 25%"}
    PA["Phase A (<50套)\n纯黄牌建议不卡软分"]
    PB["Phase B (50..119套 或 回测未达标)\n动态权重接管 + 20%探索签"]
    PC["Phase C (>=120套 且 回测达标)\n前45%动态分位门槛 + 20%探索签"]
    ADMIN_OK["超管周日一键审批生效\nrubric_version + 1 (支持一键回滚)"]

    SETTLE --> LOOP1
    SETTLE --> LOOP2 --> ADMIN_OK --> BACKTEST
    BACKTEST -- "< 50" --> PA
    BACKTEST -- "50..119 / 降级" --> PB
    BACKTEST -- ">= 120 且达标" --> PC
```

---

## 八、全量 33 个 FastAPI 接口与前端页签映射字典

| 模块分组 | HTTP 路由 | 权限角色 | 站点隔离 | 对应后端实现 | 前端页签入口 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **基础与鉴权** | `GET /` · `GET /api/health` · `GET /api/auth/accounts-hint` | 公开 | 无 | [main.py](file:///D:/Ad%20Brain/app/main.py#L103-L124) | 登录页 / 健康探活 |
| | `POST /api/auth/login` · `POST /api/auth/logout` · `GET /api/auth/me` | 公开 / 已登录 | 会话级 | [main.py](file:///D:/Ad%20Brain/app/main.py#L125-L180) | 登录与顶栏退出 |
| **工作台总快照** | `GET /api/workbench?site_id=...` | `ADMIN` / `BUYER` / `CS_BD` | 严格 403 | [main.py](file:///D:/Ad%20Brain/app/main.py#L182-L311) | 全部 7 页签数据源 |
| **Phase 1 入库与抢救** | `POST /api/csv/upload` | `ADMIN` / `BUYER` | 严格 403 | [fb_csv_parser.py](file:///D:/Ad%20Brain/app/ingestors/fb_csv_parser.py) | `clinic` 离线导表 |
| | `POST /api/orders/ingest` · `POST /api/orders/recover` | `ADMIN` / `BUYER` / `CS_BD` | 严格 403 | [store_sync.py](file:///D:/Ad%20Brain/app/ingestors/store_sync.py) | `rescue` 60s 抢救台 |
| | `POST /api/visitors/ingest` | `ADMIN` / `BUYER` | 严格 403 | [store_sync.py](file:///D:/Ad%20Brain/app/ingestors/store_sync.py#L140-L202) | 独立站画像同步接口 |
| **Phase 2 审图与生链** | `GET /api/store/{site_id}/link-options` | `ADMIN` / `BUYER` | 严格 403 | [store_link_api.py](file:///D:/Ad%20Brain/app/integrations/store_link_api.py#L84-L103) | `gate` 预选包下拉字典 |
| | `POST /api/creatives/pre-audit` | `ADMIN` / `BUYER` | 严格 403 | [pre_launch_gate.py](file:///D:/Ad%20Brain/app/ai/pre_launch_gate.py#L51-L363) | `gate` 双轨审图表单 |
| | `POST /api/creatives/confirm-link` | `ADMIN` / `BUYER` | 严格 403 | [pre_launch_gate.py](file:///D:/Ad%20Brain/app/ai/pre_launch_gate.py#L366-L491) | `gate` 确认生链按钮 |
| | `PATCH /api/creatives/{site_id}/{cr_code}/landing` · `POST .../ack-url-sync` | `ADMIN` / `BUYER` | 严格 403 | [store_link_api.py](file:///D:/Ad%20Brain/app/integrations/store_link_api.py#L172-L221) | `gate` 换落地页与红条确认 |
| | `POST /api/creatives/{global_cr_id}/wa-leads` | `ADMIN` / `BUYER` / `CS_BD` | 严格 403 | [main.py](file:///D:/Ad%20Brain/app/main.py#L467-L478) | `leaderboard` WA 询盘编辑 |
| | `POST /api/store/{site_id}/reclaim-ads` | `ADMIN` / `BUYER` | 严格 403 | [store_link_api.py](file:///D:/Ad%20Brain/app/integrations/store_link_api.py#L224-L295) | `overview` 野计划归位 |
| **Phase 3 急诊与校准** | `GET /api/intraday/{site_id}` | `ADMIN` / `BUYER` | 严格 403 | [intraday_clinic.py](file:///D:/Ad%20Brain/app/engines/intraday_clinic.py) | `clinic` 盘中急诊室 |
| | `POST /api/admin/calibrate-rubric` · `approve-rubric` · `rollback-rubric` | `ADMIN` 专属 | 全局 | [rubric_calibrator.py](file:///D:/Ad%20Brain/app/engines/rubric_calibrator.py) | `coaching` 权重自进化 |
| | `POST /api/admin/clone-1-to-n` | `ADMIN` 专属 | 全局 | [cross_site_cloner.py](file:///D:/Ad%20Brain/app/ai/cross_site_cloner.py) | `leaderboard` 1 变 N 裂变 |
| **四死全活热配置** | `POST /api/admin/hyperparams` · `country-rules` · `payment-channels` | `ADMIN` 专属 | 全局 | [dynamic_registry.py](file:///D:/Ad%20Brain/app/config/dynamic_registry.py) | `config` 超参数/国家/通道 |
| | `POST /api/admin/lexicon` · `lexicon/{id}/toggle` | `ADMIN` 专属 | 全局 | [dynamic_registry.py](file:///D:/Ad%20Brain/app/config/dynamic_registry.py#L220-L254) | `config` 合规与废弃品牌词 |
| | `POST /api/admin/sites` · `users` · `assignments` · `accounts-ledger` · `skus` | `ADMIN` 专属 | 全局 | [main.py](file:///D:/Ad%20Brain/app/main.py#L577-L767) | `config` 扩站/交接/账本/货盘 |
| | `POST /api/admin/gemini-config` | `ADMIN` 专属 | 全局 | [gemini_client.py](file:///D:/Ad%20Brain/app/ai/gemini_client.py) | `config` AI 模型密钥配置 |

---

## 九、AI 能力拓扑现状与“人为驱动 AI 数据工作台”演进缺口

紧扣当前实际体验差距，下图把 **已落地的后台被动 AI 管线**（实线）与 **待补齐的人机主动交互 AI 数据工作台**（虚线）清晰对照，方便下一步精准扩容。

```mermaid
flowchart LR
    subgraph CurrentAI["当前已落地 AI 能力 (被动触发 · 管线内嵌)"]
        C1["5.1 审图表单提交时\n顺带调用多模态预审"]
        C2["5.4 赛马进 Top10 后\n点击生成 1变N 克隆单"]
        C3["仅支持 Google Gemini 协议\n未填 Key 时降级为纯本地规则"]
    end

    subgraph GapAI["待补齐核心层: 人为驱动 AI 数据处理中枢 (AI Studio)"]
        G_ROUTER["双协议大模型路由引擎\n同时兼容 Gemini 原生 + OpenAI 协议\n(可直接无缝复用现有 gpt-6.2-astra)"]
        G_PICKER["数据切片自由挂载器 (Context Picker)\n勾选: 双口径ROI / 某站CSV / 盘中ΔSpend\n拒付大单 / 14维画像 / SKU表 + 粘贴外部杂乱数据"]
        G_STUDIO["独立【AI 数据参谋与洗数台】\n自由对话追问 · 跨站归因对比\n杂乱表格 AI 清洗转 JSON 入库"]
        G_INPLACE["各业务表旁【就地 AI 处理按钮】\nCSV 异动解读 · 疑难大单 1对1 定制话术\n胜败图对比重写文案 · 真AI动态投手病历"]
    end

    C1 & C2 --> C3
    G_PICKER --> G_STUDIO --> G_ROUTER
    G_INPLACE --> G_ROUTER
    C1 & C2 -.->|"升级统一接入双协议引擎"| G_ROUTER
```
