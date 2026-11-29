"""SQLite (WAL) Decoupled Schema & Idempotent V3.1 Migration Engine (`app/db/schema.py`).
Supports lossless upgrade from existing V3.0 `data/ad_brain_v3.sqlite` (16 tables -> 26 tables)
via `PRAGMA table_info(...)` column checks and `CREATE TABLE IF NOT EXISTS`.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from ..config.dynamic_registry import (
    OPERABLE_ACCOUNT_STATUSES,
    OPERABLE_SITE_STATUSES,
    is_asset_operable,
)
from ..utils.tz_clock import to_settlement_date_pt

SCHEMA_V3_SQL = """
-- 1. 独立站点资产、API密钥与站点级版位策略表
CREATE TABLE IF NOT EXISTS sites (
    site_id                  TEXT PRIMARY KEY,
    site_display_name        TEXT NOT NULL,
    current_brand_name       TEXT NOT NULL,
    enforce_exclusive_brand  INTEGER NOT NULL DEFAULT 0,
    active_clean_domain      TEXT NOT NULL,
    has_cloak_enabled        INTEGER NOT NULL DEFAULT 1,
    allowed_devices_json     TEXT NOT NULL DEFAULT '["mobile"]',
    allowed_publishers_json  TEXT NOT NULL DEFAULT '["facebook","instagram"]',
    default_age_range        TEXT NOT NULL DEFAULT '30-65+',
    store_api_base_url       TEXT NOT NULL,
    store_api_hmac_secret    TEXT NOT NULL,
    bridge_site_key          TEXT,
    store_timezone           TEXT,
    capi_primary_slot        TEXT,
    daily_budget_cap_usd     REAL NOT NULL DEFAULT 250.0,
    default_daily_budget_cap_usd REAL,
    admin_override_budget_cap_usd REAL,
    budget_override_by       TEXT,
    budget_override_updated_at TEXT,
    secondary_geo_cap_usd    REAL NOT NULL DEFAULT 40.0,
    active_promos_json       TEXT,
    site_status              TEXT NOT NULL DEFAULT 'ACTIVE',
    status_note              TEXT,
    retired_at               TEXT,
    bridge_last_sync_at      TEXT,
    bridge_last_status       TEXT,
    bridge_last_latency_ms   INTEGER,
    bridge_last_error        TEXT,
    bridge_alerts_json       TEXT,
    store_funnel_snapshot_json TEXT,
    is_active                INTEGER NOT NULL DEFAULT 1,
    updated_at               TEXT NOT NULL
);

-- 2. 系统账号与投手档案表
CREATE TABLE IF NOT EXISTS users_and_buyers (
    user_id                  TEXT PRIMARY KEY,
    username                 TEXT NOT NULL UNIQUE,
    buyer_code               TEXT NOT NULL UNIQUE,
    display_name             TEXT NOT NULL,
    role                     TEXT NOT NULL DEFAULT 'BUYER', -- ADMIN / BUYER / CS_BD
    password_hash            TEXT NOT NULL,
    weekly_explore_quota     INTEGER NOT NULL DEFAULT 2,
    weekly_explore_used      INTEGER NOT NULL DEFAULT 0,
    shift_schedule_json      TEXT,
    persona_tags_json        TEXT,
    onboarding_done          INTEGER NOT NULL DEFAULT 0,
    is_active                INTEGER NOT NULL DEFAULT 1,
    created_at               TEXT NOT NULL
);

-- 3. 站点 <-> 投手 多对多时效排班绑定表
CREATE TABLE IF NOT EXISTS site_buyer_assignments (
    assignment_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id                  TEXT NOT NULL REFERENCES sites(site_id),
    user_id                  TEXT NOT NULL REFERENCES users_and_buyers(user_id),
    assignment_role          TEXT NOT NULL DEFAULT 'PRIMARY_BUYER',
    roxy_folder_code         TEXT,
    effective_from_gmt       TEXT NOT NULL,
    effective_to_gmt         TEXT,
    assigned_by              TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_site_active_primary_buyer
ON site_buyer_assignments(site_id)
WHERE effective_to_gmt IS NULL AND assignment_role = 'PRIMARY_BUYER';

CREATE INDEX IF NOT EXISTS ix_sba_user_active
ON site_buyer_assignments(user_id, effective_to_gmt);

-- 4. 分国家市场财务运费、测图配额与止损阈值配置表
CREATE TABLE IF NOT EXISTS country_market_rules (
    country_code             TEXT PRIMARY KEY,
    country_name_cn          TEXT NOT NULL,
    market_tier              TEXT NOT NULL DEFAULT 'TIER_1_PRIMARY',
    default_lang_tag         TEXT NOT NULL DEFAULT '英文',
    shipping_cost_usd        REAL NOT NULL,
    fallback_breakeven_cpa   REAL NOT NULL,
    vso_target_ratio         REAL NOT NULL DEFAULT 0.65,
    single_test_abo_usd      REAL NOT NULL DEFAULT 25.0,
    daily_new_creatives_cnt  INTEGER NOT NULL DEFAULT 2,
    stage1_spend_usd         REAL NOT NULL DEFAULT 22.0,
    stage1_min_ctr_pct       REAL NOT NULL DEFAULT 1.5,
    stage1_max_cpc_usd       REAL NOT NULL DEFAULT 4.5,
    stage1_min_lpv_rate_pct  REAL NOT NULL DEFAULT 55.0,
    stage2_spend_usd         REAL NOT NULL DEFAULT 45.0,
    whale_cart_threshold_usd REAL NOT NULL DEFAULT 250.0,
    is_active                INTEGER NOT NULL DEFAULT 1,
    updated_at               TEXT NOT NULL
);

-- 5. 前后端货盘售价与多阶梯拿货成本字典表
CREATE TABLE IF NOT EXISTS sku_catalog_margins (
    sku_code                 TEXT PRIMARY KEY,
    product_name_en          TEXT NOT NULL,
    product_name_cn          TEXT,
    spec_label               TEXT NOT NULL,
    retail_price_usd         REAL NOT NULL,
    cost_1box_cny            REAL,
    cost_50box_cny           REAL,
    cost_100box_cny          REAL NOT NULL,
    cost_custom_cny          REAL,
    cost_tiers_json          TEXT,
    preferred_cost_key       TEXT,
    external_market_heat     TEXT NOT NULL DEFAULT 'NORMAL', -- HOT_EXPLOSIVE / RISING / NORMAL / COLD
    is_manual_pinned         INTEGER NOT NULL DEFAULT 0,
    pricing_warning_tag      TEXT,
    is_promoted_focus        INTEGER NOT NULL DEFAULT 1,
    updated_at               TEXT NOT NULL
);

-- 6. 多收款通道动态费率与滚动压款表
CREATE TABLE IF NOT EXISTS payment_channels (
    channel_code             TEXT PRIMARY KEY,
    display_name             TEXT NOT NULL,
    fee_rate                 REAL NOT NULL,
    reserve_rate             REAL NOT NULL DEFAULT 0.0,
    reserve_days             INTEGER NOT NULL DEFAULT 0,
    is_rate_provisional      INTEGER NOT NULL DEFAULT 0,
    rescue_templates_json    TEXT,
    is_active                INTEGER NOT NULL DEFAULT 1,
    effective_from           TEXT NOT NULL
);

-- 7. 广告户、母主体防撞衫、号商点位与时区账本
CREATE TABLE IF NOT EXISTS ad_accounts_ledger (
    ad_account_id            TEXT PRIMARY KEY,
    site_id                  TEXT NOT NULL REFERENCES sites(site_id),
    vendor_code              TEXT NOT NULL,
    owner_entity_name        TEXT NOT NULL,
    topup_fee_rate           REAL NOT NULL DEFAULT 0.05,
    account_timezone         TEXT NOT NULL DEFAULT 'America/Los_Angeles',
    account_status           TEXT NOT NULL DEFAULT 'ACTIVE',
    status_reason            TEXT,
    disabled_at              TEXT,
    total_topup_usd          REAL NOT NULL DEFAULT 0.0,
    unexported_burn_usd      REAL NOT NULL DEFAULT 0.0,
    refundable_bal_usd       REAL NOT NULL DEFAULT 0.0,
    updated_at               TEXT NOT NULL
);

-- 8. 动态合规红线词、高危视觉禁令与废弃品牌词库表
CREATE TABLE IF NOT EXISTS compliance_and_brand_lexicon (
    lexicon_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_type               TEXT NOT NULL,
    scope_site_id            TEXT,
    pattern_text             TEXT NOT NULL,
    severity                 TEXT NOT NULL DEFAULT 'HARD_BLOCK',
    reason_note              TEXT,
    is_active                INTEGER NOT NULL DEFAULT 1,
    updated_at               TEXT NOT NULL
);

-- 9. 全局统计超参数、内部测试号名单与设备屏幕分辨率字典表
CREATE TABLE IF NOT EXISTS system_hyperparams_and_dicts (
    config_key               TEXT PRIMARY KEY,
    config_value_json        TEXT NOT NULL,
    description_cn           TEXT NOT NULL,
    updated_at               TEXT NOT NULL
);

-- 10. 多模态素材资产、独立站生链包与生命周期主表
CREATE TABLE IF NOT EXISTS creatives_vault (
    global_cr_id             TEXT PRIMARY KEY,
    site_id                  TEXT NOT NULL REFERENCES sites(site_id),
    created_by_user_id       TEXT REFERENCES users_and_buyers(user_id),
    store_cr_code            TEXT,
    idempotency_key          TEXT,
    parent_seed_cr_id        TEXT,
    target_country           TEXT NOT NULL DEFAULT 'US',
    media_type               TEXT NOT NULL DEFAULT 'STATIC_IMAGE',
    post_format              TEXT NOT NULL DEFAULT 'LINK_CARD',
    file_path                TEXT NOT NULL,
    file_md5                 TEXT NOT NULL,
    image_phash              TEXT,
    carousel_or_video_json   TEXT,
    primary_text             TEXT NOT NULL,
    headline_text            TEXT,
    description_text         TEXT,
    page_name_used           TEXT,
    hook_tag                 TEXT NOT NULL,
    format_tag               TEXT NOT NULL,
    selling_point_tag        TEXT NOT NULL,
    lang_tag                 TEXT NOT NULL,
    landing_type             TEXT NOT NULL,
    landing_value            TEXT NOT NULL,
    store_remark             TEXT,
    suggested_ad_name        TEXT,
    tracking_url             TEXT,
    lp_ver                   TEXT,
    thumb_url                TEXT,
    url_needs_meta_sync      INTEGER NOT NULL DEFAULT 0,
    store_truth_updated_at   TEXT,
    store_truth_from_date    TEXT,
    store_truth_to_date      TEXT,
    store_visitors_cnt       INTEGER,
    store_valid_visitors_cnt INTEGER,
    store_clicks_cnt         INTEGER,
    store_intent_high        INTEGER,
    store_intent_mid         INTEGER,
    store_intent_low         INTEGER,
    store_intent_invalid     INTEGER,
    store_add_to_cart_cnt    INTEGER,
    store_checkout_cnt       INTEGER,
    store_view_content_cnt   INTEGER,
    store_add_address_cnt    INTEGER,
    store_add_shipping_cnt   INTEGER,
    store_add_payment_info_cnt INTEGER,
    store_cashier_cnt        INTEGER,
    store_orders_cnt         INTEGER,
    store_sales_usd          REAL,
    store_spend_usd          REAL,
    store_events_json        TEXT,
    store_profiles_json      TEXT,
    store_daily_truth_json   TEXT,
    visual_motif             TEXT,
    featured_skus_json       TEXT,
    trust_badges_json        TEXT,
    rubric_version_used      INTEGER DEFAULT 1,
    ai_pre_score             REAL,
    is_exploration_bypass    INTEGER NOT NULL DEFAULT 0,
    ai_audit_json            TEXT,
    independent_runs_cnt     INTEGER NOT NULL DEFAULT 0,
    wa_high_intent_leads     INTEGER NOT NULL DEFAULT 0,
    alpha_score              REAL DEFAULT 0.0,
    t3_settled_at            TEXT,
    attribution_mode         TEXT NOT NULL DEFAULT 'BOUND_VERIFIED',
    lifecycle_state          TEXT NOT NULL DEFAULT 'DRAFT',
    links_vault_archived     INTEGER NOT NULL DEFAULT 0,
    created_at               TEXT NOT NULL,
    UNIQUE(site_id, store_cr_code)
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_cv_site_md5_landing
ON creatives_vault(site_id, file_md5, landing_type, landing_value)
WHERE lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED');

CREATE INDEX IF NOT EXISTS ix_cv_site_state
ON creatives_vault(site_id, lifecycle_state);

-- 11. 独立站未登记广告手动归位映射表
CREATE TABLE IF NOT EXISTS store_reclaimed_ads_map (
    site_id                  TEXT NOT NULL REFERENCES sites(site_id),
    meta_ad_id               TEXT NOT NULL,
    meta_ad_name             TEXT,
    reclaimed_cr_code        TEXT NOT NULL,
    global_cr_id             TEXT NOT NULL REFERENCES creatives_vault(global_cr_id),
    synced_at_gmt            TEXT NOT NULL,
    PRIMARY KEY (site_id, meta_ad_id)
);

-- 12. 效果优化建议动态特征权重表
CREATE TABLE IF NOT EXISTS scoring_rubric_weights (
    feature_key              TEXT PRIMARY KEY,
    feature_category         TEXT NOT NULL,
    rule_tier                TEXT NOT NULL DEFAULT 'SOFT_DYNAMIC',
    description_cn           TEXT NOT NULL,
    initial_weight           REAL NOT NULL,
    active_weight            REAL NOT NULL,
    proposed_weight          REAL,
    empirical_n              INTEGER NOT NULL DEFAULT 0,
    empirical_win_rate       REAL,
    lift_vs_baseline         REAL,
    rubric_version           INTEGER NOT NULL DEFAULT 1,
    last_calibrated_at       TEXT
);

-- 13. Meta CSV 分国家多时点导入快照表
CREATE TABLE IF NOT EXISTS ad_insights_snapshots (
    snapshot_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id                 TEXT,
    snapshot_kind            TEXT NOT NULL DEFAULT 'DAILY_CANONICAL',
    ad_account_id            TEXT NOT NULL REFERENCES ad_accounts_ledger(ad_account_id),
    site_id                  TEXT NOT NULL,
    user_id_at_time          TEXT REFERENCES users_and_buyers(user_id),
    global_cr_id             TEXT REFERENCES creatives_vault(global_cr_id),
    is_unregistered_wild     INTEGER NOT NULL DEFAULT 0,
    reporting_tz             TEXT NOT NULL DEFAULT 'America/Los_Angeles',
    settlement_date_pt       TEXT,
    imported_at              TEXT NOT NULL,
    report_start_date        TEXT NOT NULL,
    report_end_date          TEXT NOT NULL,
    campaign_id              TEXT,
    campaign_name_raw        TEXT NOT NULL,
    base_series_name         TEXT NOT NULL,
    adset_id                 TEXT,
    adset_name               TEXT,
    ad_id                    TEXT,
    ad_name                  TEXT,
    last_edit_at             TEXT,
    country_code             TEXT NOT NULL,
    delivery_status          TEXT,
    daily_budget_usd         REAL,
    budget_type              TEXT,
    campaign_budget_usd      REAL,
    adset_budget_usd         REAL,
    spend_usd                REAL NOT NULL DEFAULT 0.0,
    impressions              INTEGER NOT NULL DEFAULT 0,
    reach                    INTEGER NOT NULL DEFAULT 0,
    frequency                REAL NOT NULL DEFAULT 0.0,
    cpm_usd                  REAL,
    link_clicks              INTEGER NOT NULL DEFAULT 0,
    outbound_clicks          INTEGER NOT NULL DEFAULT 0,
    unique_outbound_clicks   INTEGER NOT NULL DEFAULT 0,
    cpc_link_usd             REAL,
    ctr_link_pct             REAL,
    quality_ranking          TEXT,
    conversion_rate_ranking  TEXT,
    hook_rate_pct            REAL,
    video_3s_views           INTEGER NOT NULL DEFAULT 0,
    post_engagements         INTEGER NOT NULL DEFAULT 0,
    landing_page_views       INTEGER NOT NULL DEFAULT 0,
    has_lpv_metric           INTEGER NOT NULL DEFAULT 1,
    adds_to_cart             INTEGER NOT NULL DEFAULT 0,
    checkouts_initiated      INTEGER NOT NULL DEFAULT 0,
    adds_of_payment_info     INTEGER NOT NULL DEFAULT 0,
    payment_to_purchase_pct  REAL,
    fb_purchases             INTEGER NOT NULL DEFAULT 0,
    fb_purchase_value_usd    REAL NOT NULL DEFAULT 0.0,
    messaging_conversations  INTEGER NOT NULL DEFAULT 0,
    ad_objective_kind        TEXT NOT NULL DEFAULT 'WEBSITE_CONVERSION',
    creative_media_hint      TEXT,
    attribution_mode         TEXT NOT NULL DEFAULT 'BOUND_VERIFIED',
    ad_is_operable_hint      INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS ix_ais_site_country_date
ON ad_insights_snapshots(site_id, country_code, report_end_date, snapshot_kind);

-- 14. 独立站 14 维一方访客画像与会话行为表
CREATE TABLE IF NOT EXISTS visitor_profiles_14d (
    visit_id                 TEXT PRIMARY KEY,
    site_id                  TEXT NOT NULL,
    store_cr_code            TEXT,
    global_cr_id             TEXT,
    utm_campaign             TEXT,
    utm_term                 TEXT,
    utm_content              TEXT,
    placement                TEXT,
    visited_at_gmt           TEXT NOT NULL,
    settlement_date_pt       TEXT,
    os_name                  TEXT,
    device_model_raw         TEXT,
    browser_name             TEXT,
    region_state             TEXT,
    city_name                TEXT,
    timezone_str             TEXT,
    device_tier_inferred     TEXT,
    os_version               TEXT,
    device_type              TEXT,
    screen_resolution        TEXT,
    country_code             TEXT,
    isp_name                 TEXT,
    ip_type                  TEXT,
    browser_lang             TEXT,
    funnel_stage             TEXT,
    page_views_count         INTEGER DEFAULT 1,
    prob_fingerprint         TEXT
);

CREATE INDEX IF NOT EXISTS ix_vp14_site_cr
ON visitor_profiles_14d(site_id, global_cr_id, visited_at_gmt);

CREATE INDEX IF NOT EXISTS ix_vp14_fingerprint
ON visitor_profiles_14d(site_id, prob_fingerprint, visited_at_gmt);

-- 15. 独立站订单与私域成交统一营收主表
CREATE TABLE IF NOT EXISTS unified_orders (
    order_id                 TEXT PRIMARY KEY,
    order_source             TEXT NOT NULL,
    site_id                  TEXT NOT NULL,
    user_id_at_time          TEXT REFERENCES users_and_buyers(user_id),
    attributed_cr_id         TEXT,
    attributed_ad_id         TEXT,
    attribution_method       TEXT,
    attribution_mode         TEXT NOT NULL DEFAULT 'BOUND_VERIFIED',
    customer_hash            TEXT NOT NULL,
    customer_name            TEXT,
    customer_email           TEXT,
    customer_phone           TEXT,
    country_code             TEXT NOT NULL,
    state_code               TEXT,
    zip_code                 TEXT,
    browser_lang             TEXT DEFAULT 'en',
    prob_fingerprint         TEXT,
    avs_conflict_flag        INTEGER NOT NULL DEFAULT 0,
    is_internal_test         INTEGER NOT NULL DEFAULT 0,
    payment_status           TEXT NOT NULL,
    payment_channel          TEXT REFERENCES payment_channels(channel_code),
    items_json               TEXT NOT NULL,
    subtotal_usd             REAL NOT NULL,
    discount_usd             REAL NOT NULL DEFAULT 0.0,
    shipping_paid_usd        REAL NOT NULL,
    gross_paid_usd           REAL NOT NULL,
    snapshot_fx_rate         REAL NOT NULL,
    cogs_100box_usd          REAL NOT NULL,
    cogs_basis_key_used      TEXT DEFAULT 'cost_100box_cny',
    snapshot_cogs_usd        REAL,
    shipping_cost_usd        REAL NOT NULL,
    acct_net_profit_usd      REAL,
    cash_net_profit_usd      REAL,
    rescue_status            TEXT DEFAULT 'NONE',
    rescue_note              TEXT,
    payment_status_norm      TEXT,
    failure_reason           TEXT,
    gateway_error_code       TEXT,
    payment_attempts         INTEGER,
    last_attempt_state       TEXT,
    day_applied_tz           TEXT,
    settlement_date_pt       TEXT,
    created_at_gmt           TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_uo_site_status_time
ON unified_orders(site_id, is_internal_test, payment_status, created_at_gmt);

CREATE INDEX IF NOT EXISTS ix_uo_customer_dedup
ON unified_orders(site_id, customer_hash, created_at_gmt);

-- =========================================================================
-- V3.1/V3.2 核心进化与单主干穿透表（已清剿 rag_case_memory / competitor_ads_library / competitor_creative_tags 死表）
-- =========================================================================

-- 17. 双流 AI 周期报告表 (日报 DAILY / 周报 WEEKLY / 月报 MONTHLY)
CREATE TABLE IF NOT EXISTS buyer_periodic_reports (
    report_id                TEXT PRIMARY KEY,
    user_id                  TEXT NOT NULL REFERENCES users_and_buyers(user_id),
    report_type              TEXT NOT NULL, -- DAILY / WEEKLY / MONTHLY
    period_key               TEXT NOT NULL, -- YYYY-MM-DD / YYYY-Www / YYYY-MM
    site_ids_json            TEXT NOT NULL DEFAULT '[]',
    title_cn                 TEXT NOT NULL,
    markdown_body            TEXT NOT NULL,
    sql_truth_json           TEXT NOT NULL DEFAULT '{}',
    digest_json              TEXT NOT NULL DEFAULT '{}',
    action_commitments_json  TEXT NOT NULL DEFAULT '[]',
    fulfillment_rate         REAL,
    resolution_status        TEXT NOT NULL DEFAULT 'ACTIVE',
    exempt_reason            TEXT,
    evidence_trace_json      TEXT NOT NULL DEFAULT '{}',
    created_at               TEXT NOT NULL,
    updated_at               TEXT NOT NULL,
    UNIQUE(user_id, report_type, period_key)
);

CREATE INDEX IF NOT EXISTS ix_bpr_user_type_period
ON buyer_periodic_reports(user_id, report_type, period_key DESC);

-- 18. 投手个人长期持久记忆档案 (第一螺旋)
CREATE TABLE IF NOT EXISTS buyer_memory_vault (
    mem_id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                  TEXT NOT NULL REFERENCES users_and_buyers(user_id),
    memory_slot              TEXT NOT NULL DEFAULT 'STRENGTH_ZONE', -- STRENGTH_ZONE / HABIT_PITFALL / PREFERENCE_STYLE / ACTIVE_GOAL
    title_cn                 TEXT NOT NULL,
    content_cn               TEXT NOT NULL,
    source_type              TEXT NOT NULL DEFAULT 'REVIEW_CHAT', -- REVIEW_CHAT / PERIODIC_REPORT / COACHING / MANUAL
    source_ref_id            TEXT,
    confidence               REAL NOT NULL DEFAULT 0.85,
    is_active                INTEGER NOT NULL DEFAULT 1,
    created_at               TEXT NOT NULL,
    updated_at               TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_bmv_user_active
ON buyer_memory_vault(user_id, is_active, confidence DESC);

-- 19. 全局业务规律与参数自进化池 (第二螺旋)
CREATE TABLE IF NOT EXISTS domain_rule_memory (
    rule_id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_code                TEXT NOT NULL UNIQUE,
    category                 TEXT NOT NULL DEFAULT 'THRESHOLD', -- THRESHOLD / SCORING / CREATIVE_FORMULA / SKU_DEMAND / FUNNEL
    title_cn                 TEXT NOT NULL,
    rule_text_cn             TEXT NOT NULL,
    empirical_n              INTEGER NOT NULL DEFAULT 0,
    gain_metric_cn           TEXT,
    status                   TEXT NOT NULL DEFAULT 'PROPOSED', -- PROPOSED / ACTIVE / ROLLED_BACK / ARCHIVED
    proposal_target_table    TEXT, -- scoring_rubric_weights / country_market_rules / system_hyperparams_and_dicts
    proposal_target_key      TEXT, -- feature_key OR 'US.stage1_min_ctr_pct' OR config_key
    proposal_old_value_json  TEXT,
    proposal_new_value_json  TEXT,
    evidence_trace_json      TEXT NOT NULL DEFAULT '{}',
    created_at               TEXT NOT NULL,
    updated_at               TEXT NOT NULL
);

-- 20. 底层参数自调优审计与回滚快照表
CREATE TABLE IF NOT EXISTS rule_tuning_audit_log (
    audit_id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_id                  INTEGER NOT NULL REFERENCES domain_rule_memory(rule_id),
    action_type              TEXT NOT NULL, -- APPLY / ROLLBACK
    target_table             TEXT NOT NULL,
    target_key               TEXT NOT NULL,
    old_value_json           TEXT NOT NULL,
    new_value_json           TEXT NOT NULL,
    applied_by_user_id       TEXT,
    note_cn                  TEXT,
    created_at               TEXT NOT NULL
);

-- 21. 独立素材解析与改优历史记录表（支持 lab_analysis_id 免重传发号与 spawned_global_cr_id 后继回流）
CREATE TABLE IF NOT EXISTS creative_lab_analyses (
    analysis_id              TEXT PRIMARY KEY,
    user_id                  TEXT NOT NULL REFERENCES users_and_buyers(user_id),
    site_id                  TEXT,
    scene_mode               TEXT NOT NULL, -- PRE_LAUNCH_DRAFT / LIVE_CREATIVE_DIAGNOSIS
    source_cr_id             TEXT,
    source_adlib_id          TEXT,
    spawned_global_cr_id     TEXT,
    image_path               TEXT,
    image_md5                TEXT,
    image_phash              TEXT,
    input_payload_json       TEXT NOT NULL DEFAULT '{}',
    result_json              TEXT NOT NULL DEFAULT '{}',
    evidence_trace_json      TEXT NOT NULL DEFAULT '{}',
    created_at               TEXT NOT NULL
);

-- 22. 主动复盘分析多轮会话主表
CREATE TABLE IF NOT EXISTS ai_review_sessions (
    session_id               TEXT PRIMARY KEY,
    user_id                  TEXT NOT NULL REFERENCES users_and_buyers(user_id),
    role                     TEXT NOT NULL,
    title_cn                 TEXT NOT NULL,
    scope_json               TEXT NOT NULL DEFAULT '{}',
    mounted_context_json     TEXT NOT NULL DEFAULT '{}',
    injected_memory_ids_json TEXT NOT NULL DEFAULT '[]',
    run_status               TEXT NOT NULL DEFAULT 'IDLE',
    run_stage_cn             TEXT,
    active_assistant_msg_id  INTEGER,
    created_at               TEXT NOT NULL,
    updated_at               TEXT NOT NULL
);

-- 23. 主动复盘分析消息记录表
CREATE TABLE IF NOT EXISTS ai_review_messages (
    msg_id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id               TEXT NOT NULL REFERENCES ai_review_sessions(session_id),
    sender_role              TEXT NOT NULL, -- USER / ASSISTANT
    preset_key               TEXT,
    content_md               TEXT NOT NULL,
    evidence_trace_json      TEXT NOT NULL DEFAULT '{}',
    action_checklist_json    TEXT NOT NULL DEFAULT '[]',
    memory_proposal_json     TEXT,
    rule_proposal_json       TEXT,
    prompt_snapshot_text     TEXT,
    msg_status               TEXT NOT NULL DEFAULT 'DONE',
    created_at               TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_arm_session
ON ai_review_messages(session_id, msg_id ASC);

-- 26. 投手 AI 五维情境成长评估快照表
CREATE TABLE IF NOT EXISTS buyer_growth_evaluations (
    eval_id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id                  TEXT NOT NULL REFERENCES users_and_buyers(user_id),
    eval_date_pt             TEXT NOT NULL,
    overall_score            REAL NOT NULL,
    dimensions_json          TEXT NOT NULL DEFAULT '[]',
    dossier_json             TEXT NOT NULL DEFAULT '{}',
    evidence_trace_json      TEXT NOT NULL DEFAULT '{}',
    engine_mode              TEXT NOT NULL DEFAULT 'RULE_FALLBACK',
    created_at               TEXT NOT NULL,
    UNIQUE(user_id, eval_date_pt)
);

CREATE INDEX IF NOT EXISTS ix_bge_user_date
ON buyer_growth_evaluations(user_id, eval_date_pt DESC);

-- 27. 外部同行去重原图与 AI 视觉打标学习主表（按 pHash 归并创意簇）
CREATE TABLE IF NOT EXISTS intel_creatives (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cluster_key TEXT NOT NULL UNIQUE,
    ext_ad_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    keyword TEXT,
    countries_json TEXT DEFAULT '["GLOBAL"]',
    page_id TEXT,
    page_name TEXT,
    landing_domain TEXT,
    link_url TEXT DEFAULT '',
    ad_text TEXT,
    headline TEXT,
    cta TEXT,
    collation_count INTEGER DEFAULT 1,
    image_path TEXT NOT NULL,
    sha256 TEXT,
    md5 TEXT,
    phash TEXT,
    started_at TEXT,
    max_running_days INTEGER DEFAULT 0,
    seen_ads_count INTEGER DEFAULT 1,
    seen_ad_ids_json TEXT DEFAULT '[]',
    visual_category TEXT DEFAULT '',
    funnel_type TEXT DEFAULT '',
    funnel_badge TEXT DEFAULT '',
    funnel_summary TEXT DEFAULT '',
    hook_angle TEXT DEFAULT '',
    compliance_tactic TEXT DEFAULT '',
    sku_match_plan TEXT DEFAULT '',
    adaptation_guide TEXT DEFAULT '',
    funnel_intel_json TEXT DEFAULT '{}',
    quality_score REAL DEFAULT 0,
    ai_tagged INTEGER DEFAULT 0,
    ai_model TEXT DEFAULT '',
    starred INTEGER DEFAULT 0,
    archived INTEGER DEFAULT 0,
    learning_status TEXT NOT NULL DEFAULT 'NONE',
    queued_for_learn_at TEXT,
    learned_at TEXT,
    learned_summary_json TEXT,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_intel_creatives_rank
ON intel_creatives (archived, starred DESC, max_running_days DESC, seen_ads_count DESC);

-- 28. 外部自动采集管道运行历史与排噪统计日志表（供 tech 监控排障）
CREATE TABLE IF NOT EXISTS intel_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    trigger_source TEXT DEFAULT 'schedule',
    status TEXT NOT NULL,
    keywords_count INTEGER DEFAULT 0,
    fetched_count INTEGER DEFAULT 0,
    filtered_short_lived INTEGER DEFAULT 0,
    filtered_noise INTEGER DEFAULT 0,
    dedup_merged_count INTEGER DEFAULT 0,
    downloaded_new_count INTEGER DEFAULT 0,
    ai_tagged_count INTEGER DEFAULT 0,
    error_message TEXT DEFAULT '',
    started_at TEXT NOT NULL,
    finished_at TEXT
);

-- 29. 主管端外部爆款 AI 趋势总结归档表
CREATE TABLE IF NOT EXISTS intel_ai_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sample_count INTEGER DEFAULT 0,
    markdown TEXT NOT NULL,
    model TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

-- 30. 有效批发向 WhatsApp Contact 询盘统一明细账本（支撑合格高意向 I_i = 去重IC + 有效批发WA询盘）
CREATE TABLE IF NOT EXISTS whatsapp_inquiries_ledger (
    inquiry_id               TEXT PRIMARY KEY,
    site_id                  TEXT NOT NULL REFERENCES sites(site_id),
    global_cr_id             TEXT REFERENCES creatives_vault(global_cr_id),
    ad_id                    TEXT,
    click_session_id         TEXT,
    country_code             TEXT NOT NULL DEFAULT 'US',
    is_qualified_wholesale   INTEGER NOT NULL DEFAULT 1,
    qualified_leads_cnt      INTEGER NOT NULL DEFAULT 1,
    estimated_order_usd      REAL NOT NULL DEFAULT 0.0,
    customer_tag             TEXT,
    note_text                TEXT,
    created_at_gmt           TEXT NOT NULL,
    settlement_date_pt       TEXT
);

CREATE INDEX IF NOT EXISTS ix_wil_site_cr
ON whatsapp_inquiries_ledger(site_id, global_cr_id, settlement_date_pt);

-- 31. 阶段 B/C 本命站待组队胜图槽（攒满 3 张新建独立 Winner_Scale_CBO，不动稳产老组）
CREATE TABLE IF NOT EXISTS site_winner_staging_slots (
    slot_id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id                  TEXT NOT NULL REFERENCES sites(site_id),
    global_cr_id             TEXT NOT NULL REFERENCES creatives_vault(global_cr_id),
    post_id_locked           TEXT,
    slot_status              TEXT NOT NULL DEFAULT 'WAITING_3_PACK', -- WAITING_3_PACK / LAUNCHED_CBO
    cbo_batch_code           TEXT,
    staged_at_gmt            TEXT NOT NULL,
    UNIQUE(site_id, global_cr_id)
);

-- 32. CSV 上传后 Meta × 独立站联合体检与 AI 研判持久化缓存（按站点保存最新一次，刷新页面不丢失）
CREATE TABLE IF NOT EXISTS site_upload_ai_diagnoses (
    site_id                  TEXT PRIMARY KEY REFERENCES sites(site_id),
    batch_id                 TEXT,
    settlement_dates_json    TEXT,
    receipt_summary_json     TEXT,
    joint_diagnosis_json     TEXT NOT NULL,
    ai_verdict_json          TEXT,
    updated_by_user_id       TEXT,
    updated_at               TEXT NOT NULL
);
"""

VIEW_CANONICAL_SQL = """
DROP VIEW IF EXISTS v_ad_canonical_latest;
CREATE VIEW v_ad_canonical_latest AS
SELECT s.*
FROM ad_insights_snapshots s
JOIN (
    SELECT MAX(snapshot_id) AS max_id
    FROM ad_insights_snapshots
    WHERE snapshot_kind = 'DAILY_CANONICAL'
    GROUP BY ad_account_id,
             COALESCE(
                 NULLIF(ad_id, ''),
                 COALESCE(NULLIF(campaign_id, ''), campaign_name_raw, '')
                 || '::' || COALESCE(NULLIF(adset_id, ''), adset_name, '')
                 || '::' || COALESCE(ad_name, '')
             ),
             country_code,
             report_start_date,
             report_end_date
) latest ON latest.max_id = s.snapshot_id;
"""


def _existing_columns(con: sqlite3.Connection, table_name: str) -> set[str]:
    rows = con.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {str(r["name"]) for r in rows}


def _ensure_column(con: sqlite3.Connection, table_name: str, col_name: str, col_def: str) -> bool:
    cols = _existing_columns(con, table_name)
    if col_name in cols:
        return False
    con.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
    return True


def _migrate_unified_workorders_and_purge_dead_tables(con: sqlite3.Connection) -> None:
    """Idempotently drop retired dead tables and ensure schema extension columns exist."""
    con.execute("PRAGMA foreign_keys=OFF")
    try:
        for dead_tbl in (
            "competitor_creative_tags",
            "competitor_ads_library",
            "rag_case_memory",
            "cross_site_clone_workorders",
        ):
            con.execute(f"DROP TABLE IF EXISTS {dead_tbl}")
    finally:
        con.execute("PRAGMA foreign_keys=ON")

    _ensure_column(con, "creative_lab_analyses", "spawned_global_cr_id", "TEXT")
    _ensure_column(con, "whatsapp_inquiries_ledger", "qualified_leads_cnt", "INTEGER NOT NULL DEFAULT 1")


def _sync_wa_ledger_from_legacy_scalar(con: sqlite3.Connection) -> None:
    """Ensure every `creatives_vault.wa_high_intent_leads > 0` has matching rows in `whatsapp_inquiries_ledger`."""
    rows = con.execute(
        """
        SELECT c.global_cr_id, c.site_id, c.target_country, c.wa_high_intent_leads, c.created_at,
               COALESCE((
                   SELECT SUM(COALESCE(w.qualified_leads_cnt, 1))
                   FROM whatsapp_inquiries_ledger w
                   WHERE w.global_cr_id = c.global_cr_id AND w.is_qualified_wholesale = 1
               ), 0) AS ledger_sum
        FROM creatives_vault c
        WHERE COALESCE(c.wa_high_intent_leads, 0) > 0
        """
    ).fetchall()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for r in rows:
        diff = int(r["wa_high_intent_leads"] or 0) - int(r["ledger_sum"] or 0)
        if diff > 0:
            created_gmt = str(r["created_at"] or now_iso)
            con.execute(
                """
                INSERT INTO whatsapp_inquiries_ledger (
                    inquiry_id, site_id, global_cr_id, country_code, is_qualified_wholesale,
                    qualified_leads_cnt, estimated_order_usd, customer_tag, note_text,
                    created_at_gmt, settlement_date_pt
                ) VALUES (?, ?, ?, ?, 1, ?, 0.0, 'SYNC_BASELINE', '历史素材高意向批发询盘基线同步', ?, ?)
                ON CONFLICT(inquiry_id) DO UPDATE SET
                    qualified_leads_cnt = whatsapp_inquiries_ledger.qualified_leads_cnt + excluded.qualified_leads_cnt
                """,
                (
                    f"WA_SYNC_{r['global_cr_id']}",
                    r["site_id"],
                    r["global_cr_id"],
                    str(r["target_country"] or "US"),
                    diff,
                    created_gmt,
                    to_settlement_date_pt(created_gmt),
                ),
            )


def _run_v31_idempotent_migrations(con: sqlite3.Connection) -> None:
    """Losslessly add V3.1/V3.2 columns, purge dead tables, backfill PT dates & WA ledger, and refresh canonical view."""
    _migrate_unified_workorders_and_purge_dead_tables(con)
    _ensure_column(con, "users_and_buyers", "onboarding_done", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "ad_accounts_ledger", "account_timezone", "TEXT NOT NULL DEFAULT 'America/Los_Angeles'")
    _ensure_column(con, "ad_insights_snapshots", "reporting_tz", "TEXT NOT NULL DEFAULT 'America/Los_Angeles'")
    _ensure_column(con, "ad_insights_snapshots", "settlement_date_pt", "TEXT")
    _ensure_column(con, "unified_orders", "settlement_date_pt", "TEXT")
    _ensure_column(con, "unified_orders", "cogs_basis_key_used", "TEXT DEFAULT 'cost_100box_cny'")
    _ensure_column(con, "unified_orders", "snapshot_cogs_usd", "REAL")
    _ensure_column(con, "visitor_profiles_14d", "settlement_date_pt", "TEXT")
    _ensure_column(con, "sku_catalog_margins", "cost_custom_cny", "REAL")
    _ensure_column(con, "sku_catalog_margins", "cost_tiers_json", "TEXT")
    _ensure_column(con, "sku_catalog_margins", "preferred_cost_key", "TEXT")
    _ensure_column(con, "sku_catalog_margins", "external_market_heat", "TEXT NOT NULL DEFAULT 'NORMAL'")
    _ensure_column(con, "sku_catalog_margins", "is_manual_pinned", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "sku_catalog_margins", "product_full_name", "TEXT")
    _ensure_column(con, "sku_catalog_margins", "cost_currency", "TEXT NOT NULL DEFAULT 'CNY'")
    _ensure_column(con, "sku_catalog_margins", "retail_currency", "TEXT NOT NULL DEFAULT 'USD'")

    # Dual-Leaderboard Horse-Racing Engine, Cohort Isolation & 3-Layer Feature Columns
    _ensure_column(con, "creatives_vault", "cohort_mode", "TEXT NOT NULL DEFAULT 'standard_abo'")
    _ensure_column(con, "creatives_vault", "concept_id", "TEXT")
    _ensure_column(con, "creatives_vault", "l1_product_line", "TEXT")
    _ensure_column(con, "creatives_vault", "l1_offer_structure", "TEXT")
    _ensure_column(con, "creatives_vault", "l1_target_tier", "TEXT")
    _ensure_column(con, "creatives_vault", "l2b_product_display", "TEXT")
    _ensure_column(con, "creatives_vault", "l2b_scene_setting", "TEXT")
    _ensure_column(con, "creatives_vault", "l2b_layout_type", "TEXT")
    _ensure_column(con, "creatives_vault", "l2b_selling_points_json", "TEXT DEFAULT '[]'")
    _ensure_column(con, "creatives_vault", "color_signature_json", "TEXT")
    _ensure_column(con, "creatives_vault", "post_id_locked", "TEXT")
    _ensure_column(con, "creatives_vault", "promoted_at_gmt", "TEXT")
    _ensure_column(con, "creatives_vault", "falsified_reason", "TEXT")
    _ensure_column(con, "creatives_vault", "is_forced_issue", "INTEGER NOT NULL DEFAULT 0")

    _ensure_column(con, "ad_insights_snapshots", "cohort_mode", "TEXT NOT NULL DEFAULT 'standard_abo'")
    _ensure_column(con, "ad_insights_snapshots", "reach", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "ad_insights_snapshots", "frequency", "REAL NOT NULL DEFAULT 0.0")
    _ensure_column(con, "ad_insights_snapshots", "messaging_conversations", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "ad_insights_snapshots", "ad_objective_kind", "TEXT NOT NULL DEFAULT 'WEBSITE_CONVERSION'")
    _ensure_column(con, "ad_insights_snapshots", "campaign_budget_usd", "REAL")
    _ensure_column(con, "ad_insights_snapshots", "adset_budget_usd", "REAL")
    _ensure_column(con, "ad_insights_snapshots", "hook_rate_pct", "REAL")
    _ensure_column(con, "ad_insights_snapshots", "video_3s_views", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "ad_insights_snapshots", "post_engagements", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "ad_insights_snapshots", "adds_of_payment_info", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "ad_insights_snapshots", "payment_to_purchase_pct", "REAL")
    _ensure_column(con, "ad_insights_snapshots", "creative_media_hint", "TEXT")
    _ensure_column(con, "ad_insights_snapshots", "has_lpv_metric", "INTEGER NOT NULL DEFAULT 1")

    _ensure_column(con, "visitor_profiles_14d", "click_session_id", "TEXT")
    _ensure_column(con, "visitor_profiles_14d", "dwell_seconds", "INTEGER DEFAULT 25")
    _ensure_column(con, "visitor_profiles_14d", "viewed_catalog", "INTEGER DEFAULT 1")
    _ensure_column(con, "visitor_profiles_14d", "is_bot_or_datacenter", "INTEGER DEFAULT 0")

    # External Competitor Intel V2 (Global ALL, Funnel Penetration Probe & First-Party SKU Catalog Binding)
    _ensure_column(con, "intel_creatives", "link_url", "TEXT DEFAULT ''")
    _ensure_column(con, "intel_creatives", "collation_count", "INTEGER DEFAULT 1")
    _ensure_column(con, "intel_creatives", "funnel_type", "TEXT DEFAULT ''")
    _ensure_column(con, "intel_creatives", "funnel_badge", "TEXT DEFAULT ''")
    _ensure_column(con, "intel_creatives", "funnel_summary", "TEXT DEFAULT ''")
    _ensure_column(con, "intel_creatives", "sku_match_plan", "TEXT DEFAULT ''")
    _ensure_column(con, "intel_creatives", "funnel_intel_json", "TEXT DEFAULT '{}'")

    # Asset Operability Circuit-Breaker & `LEGACY_UNBOUND` Baseline Isolation Columns
    _ensure_column(con, "sites", "site_status", "TEXT NOT NULL DEFAULT 'ACTIVE'")
    _ensure_column(con, "sites", "status_note", "TEXT")
    _ensure_column(con, "sites", "retired_at", "TEXT")
    _ensure_column(con, "ad_accounts_ledger", "status_reason", "TEXT")
    _ensure_column(con, "ad_accounts_ledger", "disabled_at", "TEXT")
    _ensure_column(con, "ad_accounts_ledger", "account_name", "TEXT")
    _ensure_column(con, "ad_accounts_ledger", "bm_note", "TEXT")
    _ensure_column(con, "ad_accounts_ledger", "market_note", "TEXT")
    _ensure_column(con, "creatives_vault", "attribution_mode", "TEXT NOT NULL DEFAULT 'BOUND_VERIFIED'")
    _ensure_column(con, "ad_insights_snapshots", "attribution_mode", "TEXT NOT NULL DEFAULT 'BOUND_VERIFIED'")
    _ensure_column(con, "ad_insights_snapshots", "ad_is_operable_hint", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(con, "unified_orders", "attribution_mode", "TEXT NOT NULL DEFAULT 'BOUND_VERIFIED'")
    _ensure_column(con, "buyer_periodic_reports", "resolution_status", "TEXT NOT NULL DEFAULT 'ACTIVE'")
    _ensure_column(con, "buyer_periodic_reports", "exempt_reason", "TEXT")

    # WordPress `peptide-core` AdBrain_Bridge Truth, Funnel & 15-Dim Profiles Columns
    _ensure_column(con, "sites", "enforce_exclusive_brand", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "sites", "bridge_site_key", "TEXT")
    _ensure_column(con, "sites", "store_timezone", "TEXT")
    _ensure_column(con, "sites", "bridge_last_sync_at", "TEXT")
    _ensure_column(con, "sites", "bridge_last_status", "TEXT")
    _ensure_column(con, "sites", "bridge_last_latency_ms", "INTEGER")
    _ensure_column(con, "sites", "bridge_last_error", "TEXT")
    _ensure_column(con, "sites", "bridge_alerts_json", "TEXT")
    _ensure_column(con, "sites", "store_funnel_snapshot_json", "TEXT")
    _ensure_column(con, "creatives_vault", "lp_ver", "TEXT")
    _ensure_column(con, "creatives_vault", "thumb_url", "TEXT")
    _ensure_column(con, "creatives_vault", "store_truth_updated_at", "TEXT")
    _ensure_column(con, "creatives_vault", "store_truth_from_date", "TEXT")
    _ensure_column(con, "creatives_vault", "store_truth_to_date", "TEXT")
    _ensure_column(con, "creatives_vault", "store_visitors_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_valid_visitors_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_clicks_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_intent_high", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_intent_mid", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_intent_low", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_intent_invalid", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_view_content_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_add_to_cart_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_checkout_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_add_address_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_add_shipping_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_add_payment_info_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_cashier_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_orders_cnt", "INTEGER")
    _ensure_column(con, "creatives_vault", "store_sales_usd", "REAL")
    _ensure_column(con, "creatives_vault", "store_spend_usd", "REAL")
    _ensure_column(con, "creatives_vault", "store_events_json", "TEXT")
    _ensure_column(con, "creatives_vault", "store_profiles_json", "TEXT")
    _ensure_column(con, "creatives_vault", "store_daily_truth_json", "TEXT")
    _ensure_column(con, "unified_orders", "payment_status_norm", "TEXT")
    _ensure_column(con, "unified_orders", "failure_reason", "TEXT")
    _ensure_column(con, "unified_orders", "gateway_error_code", "TEXT")
    _ensure_column(con, "unified_orders", "payment_attempts", "INTEGER")
    _ensure_column(con, "unified_orders", "last_attempt_state", "TEXT")
    _ensure_column(con, "unified_orders", "day_applied_tz", "TEXT")

    # Safe idempotent backfill of operability & attribution defaults
    con.execute(
        """
        UPDATE sites
        SET site_status = CASE WHEN COALESCE(is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END
        WHERE site_status IS NULL OR TRIM(site_status) = ''
        """
    )
    con.execute(
        """
        UPDATE ad_accounts_ledger
        SET account_status = CASE
            WHEN UPPER(TRIM(COALESCE(account_status, ''))) IN ('ACTIVE', 'PAUSED_OPERABLE', 'BANNED', 'RETIRED', 'LEGACY_READONLY')
                THEN UPPER(TRIM(account_status))
            WHEN UPPER(TRIM(COALESCE(account_status, ''))) IN ('DISABLED', 'SUSPENDED', 'CLOSED')
                THEN 'BANNED'
            WHEN UPPER(TRIM(COALESCE(account_status, ''))) IN ('ARCHIVED', 'READONLY')
                THEN 'LEGACY_READONLY'
            ELSE 'ACTIVE'
        END
        """
    )
    con.execute(
        "UPDATE creatives_vault SET attribution_mode = 'BOUND_VERIFIED' WHERE attribution_mode IS NULL OR TRIM(attribution_mode) = ''"
    )
    con.execute(
        "UPDATE ad_insights_snapshots SET attribution_mode = 'BOUND_VERIFIED' WHERE attribution_mode IS NULL OR TRIM(attribution_mode) = ''"
    )
    con.execute(
        "UPDATE unified_orders SET attribution_mode = 'BOUND_VERIFIED' WHERE attribution_mode IS NULL OR TRIM(attribution_mode) = ''"
    )
    con.execute(
        """
        UPDATE ad_insights_snapshots
        SET ad_is_operable_hint = CASE
            WHEN COALESCE((SELECT account_status FROM ad_accounts_ledger l WHERE l.ad_account_id = ad_insights_snapshots.ad_account_id), 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
             AND COALESCE((SELECT site_status FROM sites s WHERE s.site_id = ad_insights_snapshots.site_id), 'ACTIVE') IN ('ACTIVE', 'WARMING')
            THEN 1 ELSE 0
        END
        """
    )

    # Ensure useful indexes on hot predicates
    con.execute(
        "CREATE INDEX IF NOT EXISTS ix_uo_settlement_pt ON unified_orders(site_id, settlement_date_pt, payment_status)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS ix_uo_attr_cr ON unified_orders(attributed_cr_id, is_internal_test, payment_status)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS ix_ais_settlement_pt ON ad_insights_snapshots(site_id, settlement_date_pt, snapshot_kind)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS ix_ais_user_id ON ad_insights_snapshots(user_id_at_time)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS ix_ais_acct_kind_date ON ad_insights_snapshots(ad_account_id, snapshot_kind, country_code, report_end_date)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS ix_ais_global_cr ON ad_insights_snapshots(global_cr_id)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS ix_vp14_settlement_pt ON visitor_profiles_14d(site_id, settlement_date_pt)"
    )

    # Backfill unified_orders snapshot_cogs_usd, cogs_basis_key_used, and settlement_date_pt
    con.execute(
        "UPDATE unified_orders SET snapshot_cogs_usd = cogs_100box_usd WHERE snapshot_cogs_usd IS NULL"
    )
    con.execute(
        "UPDATE unified_orders SET cogs_basis_key_used = 'cost_100box_cny' WHERE cogs_basis_key_used IS NULL OR cogs_basis_key_used = ''"
    )
    ord_missing_pt = con.execute(
        "SELECT order_id, created_at_gmt FROM unified_orders WHERE settlement_date_pt IS NULL OR settlement_date_pt = ''"
    ).fetchall()
    for r in ord_missing_pt:
        con.execute(
            "UPDATE unified_orders SET settlement_date_pt = ? WHERE order_id = ?",
            (to_settlement_date_pt(r["created_at_gmt"]), r["order_id"]),
        )

    # Backfill visitor_profiles_14d settlement_date_pt
    vis_missing_pt = con.execute(
        "SELECT visit_id, visited_at_gmt FROM visitor_profiles_14d WHERE settlement_date_pt IS NULL OR settlement_date_pt = ''"
    ).fetchall()
    for r in vis_missing_pt:
        con.execute(
            "UPDATE visitor_profiles_14d SET settlement_date_pt = ? WHERE visit_id = ?",
            (to_settlement_date_pt(r["visited_at_gmt"]), r["visit_id"]),
        )

    # Backfill ad_insights_snapshots settlement_date_pt
    con.execute(
        """
        UPDATE ad_insights_snapshots
        SET settlement_date_pt = COALESCE(NULLIF(report_end_date, ''), substr(imported_at, 1, 10))
        WHERE settlement_date_pt IS NULL OR settlement_date_pt = ''
        """
    )

    # Backfill sku_catalog_margins cost_tiers_json for legacy rows
    sku_rows = con.execute(
        "SELECT sku_code, cost_1box_cny, cost_50box_cny, cost_100box_cny, cost_custom_cny FROM sku_catalog_margins WHERE cost_tiers_json IS NULL OR cost_tiers_json = ''"
    ).fetchall()
    for r in sku_rows:
        tiers: dict[str, float] = {}
        if r["cost_1box_cny"] is not None:
            tiers["cost_1box_cny"] = float(r["cost_1box_cny"])
        if r["cost_50box_cny"] is not None:
            tiers["cost_50box_cny"] = float(r["cost_50box_cny"])
        if r["cost_100box_cny"] is not None:
            tiers["cost_100box_cny"] = float(r["cost_100box_cny"])
        if r["cost_custom_cny"] is not None:
            tiers["cost_custom_cny"] = float(r["cost_custom_cny"])
        con.execute(
            "UPDATE sku_catalog_margins SET cost_tiers_json = ? WHERE sku_code = ?",
            (json.dumps(tiers, ensure_ascii=False), r["sku_code"]),
        )

    con.execute(
        """
        UPDATE sku_catalog_margins
        SET product_full_name = COALESCE(NULLIF(product_name_en, ''), NULLIF(product_name_cn, ''), sku_code)
        WHERE product_full_name IS NULL OR product_full_name = ''
        """
    )

    # Pre-seed V3.1 hyperparams idempotently
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    v31_hyperparams = [
        ("canonical_settlement_timezone", '"UTC-8"', "全系统唯一固定 24 小时结算时区（恒定美西 UTC-8 · 每日固定北京 16:00 切日，无冬夏令时变动）"),
        ("recommended_ad_schedule_start_pt", '"04:00"', "新测广告计划默认推荐排期起跑时刻（美西 PT，对应美东清晨 07:00）"),
        ("active_cogs_basis_key", '"cost_100box_cny"', "当前全局核算与 AI 分析使用的默认商品拿货成本基键"),
        ("sku_import_snapshots_json", "[]", "货盘报价表导入历史快照队列（自动保留最近 5 版支持一键回滚）"),
        ("cpqi_target_usd", "35.0", "赛马合格高意向目标成本生死线（CPQI <= $35，对应行业冷启动先验 μ_0 ≈ 2.857）"),
        ("site_prior_tau_usd", "300.0", "站点动态先验基线 μ_s 平滑权重 τ_site（美元）"),
        ("creative_prior_tau_usd", "50.0", "单图经验贝叶斯收缩权重 τ（美元）"),
        ("clean_visit_sentinel_min_pct", "50.0", "落地页真实加载率断链/测速哨兵门禁下限（%）"),
        ("link_anomaly_sentinel_enabled", "true", "是否启用链路排障挂起（已校准为真实加载率 <50%、clicks>=15 且无加购/结账/成交反证口径）"),
        ("early_low_ctr_fuse_pct", "0.8", "24h 极低外链点击率熔断阈值（%）"),
        ("executive_monthly_fixed_cost_usd", "4500.0", "公司级盈亏与扩量沙盘默认月固定运营开支（人力/服务器/养户固定杂费 USD）"),
        ("executive_seat_monthly_cost_cny", "15000.0", "扩招单名投手综合人力月成本（CNY，用于测算养活新工位所需增量消耗）"),
    ]
    for k, raw_json, desc in v31_hyperparams:
        con.execute(
            """
            INSERT OR IGNORE INTO system_hyperparams_and_dicts (config_key, config_value_json, description_cn, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (k, raw_json, desc, now),
        )

    # Clean up legacy V3.0 stock-trading labels in existing SQLite DBs without losing records
    con.execute(
        "UPDATE users_and_buyers SET display_name = '投放主管 (管理员)' WHERE user_id = 'u_admin' AND display_name LIKE '%投资总监%'"
    )
    con.execute(
        "UPDATE users_and_buyers SET persona_tags_json = '[\"成长型投手\"]' WHERE persona_tags_json LIKE '%交易员%'"
    )
    con.execute(
        "UPDATE users_and_buyers SET display_name = '小雅 (私域成交专员)', persona_tags_json = '[\"WhatsApp咨询跟进\",\"西语/英语双修\"]' WHERE user_id = 'u_cs1' AND display_name LIKE '%抢救%'"
    )
    con.execute(
        "UPDATE system_hyperparams_and_dicts SET description_cn = '全队爆款素材榜展示名额上限 (Top K)' WHERE config_key = 'top_k_stock_pool_size'"
    )
    con.execute(
        "UPDATE system_hyperparams_and_dicts SET description_cn = '每位投手每周新创意试错名额比例 (默认 20%)' WHERE config_key = 'weekly_explore_ratio'"
    )
    con.execute(
        "UPDATE system_hyperparams_and_dicts SET description_cn = '测试素材关停或满额后进入满 72 小时归因稳定复盘池的静置小时数' WHERE config_key = 't3_settle_hours'"
    )
    con.execute(
        "UPDATE system_hyperparams_and_dicts SET description_cn = '效果优化建议从冷启动提示切换至数据校准期的满 72 小时归因稳定素材门槛' WHERE config_key = 'phase_b_min_settled'"
    )
    con.execute(
        "UPDATE system_hyperparams_and_dicts SET description_cn = '效果优化建议切换至严控期的满 72 小时归因稳定素材门槛' WHERE config_key = 'phase_c_min_settled'"
    )
    con.execute(
        "UPDATE system_hyperparams_and_dicts SET description_cn = '内部测试单强制剥离规则库（命中自动标记为测试单，永不计入发起结账人数与转化率）' WHERE config_key = 'test_account_patterns_json'"
    )

    # Refresh canonical deduplicated view so newly added columns appear in SELECT s.*
    con.executescript(VIEW_CANONICAL_SQL)

    # Upgrade ux_cv_site_md5_landing partial index to allow ARCHIVED_DUP & LEGACY_ARCHIVED deduplicated history codes
    con.executescript(
        """
        DROP INDEX IF EXISTS ux_cv_site_md5_landing;
        CREATE UNIQUE INDEX IF NOT EXISTS ux_cv_site_md5_landing
        ON creatives_vault(site_id, file_md5, landing_type, landing_value)
        WHERE lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED');

        CREATE TABLE IF NOT EXISTS site_ai_battle_plans (
            site_id             TEXT NOT NULL,
            settlement_date_pt  TEXT NOT NULL,
            data_signature      TEXT NOT NULL,
            model_used          TEXT NOT NULL,
            engine_mode         TEXT NOT NULL,
            executive_brief_md  TEXT NOT NULL,
            plan_json           TEXT NOT NULL,
            created_at          TEXT NOT NULL,
            updated_at          TEXT NOT NULL,
            PRIMARY KEY (site_id, settlement_date_pt)
        );

        -- 32. Layer 2 Hierarchical Empirical-Bayes Slot-Posterior Matrix
        CREATE TABLE IF NOT EXISTS creative_slot_posteriors (
            slot_key                 TEXT PRIMARY KEY,
            hierarchy_level          INTEGER NOT NULL,
            country_code             TEXT NOT NULL,
            hook_tag                 TEXT NOT NULL,
            selling_point_tag        TEXT DEFAULT '*',
            landing_type             TEXT DEFAULT '*',
            sku_bundle_tier          TEXT DEFAULT '*',
            settled_runs_n           REAL NOT NULL DEFAULT 0.0,
            profitable_wins_n        REAL NOT NULL DEFAULT 0.0,
            vso_total_cnt            INTEGER NOT NULL DEFAULT 0,
            paid_orders_cnt          INTEGER NOT NULL DEFAULT 0,
            real_ad_outlay_usd       REAL NOT NULL DEFAULT 0.0,
            pre_ad_acct_margin_usd   REAL NOT NULL DEFAULT 0.0,
            pre_ad_cash_margin_usd   REAL NOT NULL DEFAULT 0.0,
            realized_cps_usd         REAL,
            cash_poas_ratio          REAL,
            prior_mean               REAL NOT NULL DEFAULT 0.25,
            prior_strength_kappa     REAL NOT NULL DEFAULT 4.0,
            alpha_post               REAL NOT NULL DEFAULT 1.0,
            beta_post                REAL NOT NULL DEFAULT 3.0,
            adlib_longevity_boost    REAL NOT NULL DEFAULT 0.0,
            voc_demand_boost         REAL NOT NULL DEFAULT 0.0,
            last_recomputed_at       TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS ix_csp_country_lvl
        ON creative_slot_posteriors(country_code, hierarchy_level);

        -- 33. Layer 3 Contrastive Episodic Case Vault (Positive Winners, Negative Pitfalls & Dead-Account Gems)
        CREATE TABLE IF NOT EXISTS contrastive_case_vault (
            case_id                  TEXT PRIMARY KEY,
            source_cr_id             TEXT,
            site_id                  TEXT,
            country_code             TEXT NOT NULL DEFAULT 'US',
            polarity                 TEXT NOT NULL DEFAULT 'POSITIVE_WINNER',
            hook_tag                 TEXT DEFAULT '',
            selling_point_tag        TEXT DEFAULT '',
            camera_angle_tag         TEXT DEFAULT 'UNKNOWN',
            scene_carrier_tag        TEXT DEFAULT 'UNKNOWN',
            cash_poas_ratio          REAL,
            realized_cps_usd         REAL,
            failure_stage            TEXT DEFAULT 'NONE',
            attribution_mode         TEXT NOT NULL DEFAULT 'BOUND_VERIFIED',
            title_cn                 TEXT NOT NULL,
            lesson_summary_cn        TEXT NOT NULL,
            copy_snippet             TEXT DEFAULT '',
            keyword_tokens_json      TEXT NOT NULL DEFAULT '[]',
            embedding_json           TEXT DEFAULT '[]',
            created_at               TEXT NOT NULL,
            updated_at               TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS ix_ccv_country_polarity
        ON contrastive_case_vault(country_code, polarity);

        -- 34. Layer 3 WhatsApp Voice-of-Customer & Objection Goldmine
        CREATE TABLE IF NOT EXISTS whatsapp_voc_insights (
            voc_id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            site_id                  TEXT REFERENCES sites(site_id),
            country_code             TEXT NOT NULL DEFAULT 'US',
            submitted_by_user_id     TEXT REFERENCES users_and_buyers(user_id),
            source_type              TEXT NOT NULL DEFAULT 'QUICK_TAG',
            objection_category       TEXT NOT NULL,
            customer_raw_quote       TEXT NOT NULL,
            winning_rebuttal_text    TEXT,
            distilled_ad_hook_cn     TEXT,
            suggested_ad_copy_local  TEXT,
            mapped_hook_tag          TEXT,
            mapped_selling_point_tag TEXT,
            hit_count                INTEGER NOT NULL DEFAULT 1,
            rescued_paid_orders_cnt  INTEGER NOT NULL DEFAULT 0,
            status                   TEXT NOT NULL DEFAULT 'APPROVED_ACTIVE',
            created_at               TEXT NOT NULL,
            updated_at               TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS ix_wvi_country_status
        ON whatsapp_voc_insights(country_code, status, hit_count DESC);

        -- 35. Layer 4 Creative Prescriptions Audit & 1-Click Adoption Log
        CREATE TABLE IF NOT EXISTS creative_prescriptions_log (
            prescription_id          TEXT PRIMARY KEY,
            site_id                  TEXT NOT NULL REFERENCES sites(site_id),
            target_user_id           TEXT REFERENCES users_and_buyers(user_id),
            country_code             TEXT NOT NULL,
            allocation_bucket        TEXT NOT NULL,
            slot_key_used            TEXT,
            sampled_score            REAL,
            recommended_hook_tag     TEXT NOT NULL,
            recommended_selling_tag  TEXT NOT NULL,
            recommended_landing_type TEXT NOT NULL,
            recommended_skus_json    TEXT NOT NULL,
            locked_camera_angle      TEXT NOT NULL,
            locked_scene_carrier     TEXT NOT NULL,
            locked_vial_arrangement  TEXT NOT NULL,
            locked_cap_palette       TEXT NOT NULL,
            avoided_skins_json       TEXT NOT NULL,
            evidence_trace_json      TEXT NOT NULL,
            image_gen_prompt_en      TEXT NOT NULL,
            ad_copy_pack_json        TEXT NOT NULL,
            buyer_guardrail_note_cn  TEXT,
            adopted_global_cr_id     TEXT REFERENCES creatives_vault(global_cr_id),
            status                   TEXT NOT NULL DEFAULT 'ISSUED',
            created_at               TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS ix_cpl_site_country_created
        ON creative_prescriptions_log(site_id, country_code, created_at DESC);

        -- 36. Layer 4 Anti-Poisoning Staged Knowledge Sync & 1-Click Rollback Queue
        CREATE TABLE IF NOT EXISTS knowledge_sync_staging (
            batch_id                 TEXT PRIMARY KEY,
            created_at               TEXT NOT NULL,
            status                   TEXT NOT NULL DEFAULT 'PENDING_APPROVAL',
            settled_creatives_cnt    INTEGER NOT NULL DEFAULT 0,
            censored_early_ban_cnt   INTEGER NOT NULL DEFAULT 0,
            proposed_diff_json       TEXT NOT NULL,
            previous_snapshot_json   TEXT NOT NULL,
            approved_by              TEXT,
            applied_at               TEXT
        );

        -- 37. Meta Ad Library Monitoring Baselines (ScrapeCreators Skill Reproducible Snapshots)
        CREATE TABLE IF NOT EXISTS adlib_monitoring_baselines (
            baseline_id              TEXT PRIMARY KEY,
            mode                     TEXT NOT NULL DEFAULT 'keyword',
            scope_key                TEXT NOT NULL,
            query_text               TEXT,
            company_page_id          TEXT,
            company_name             TEXT,
            country_code             TEXT NOT NULL DEFAULT 'US',
            status_filter            TEXT NOT NULL DEFAULT 'ACTIVE',
            media_type               TEXT NOT NULL DEFAULT 'ALL',
            ads_count                INTEGER NOT NULL DEFAULT 0,
            ads_snapshot_json        TEXT NOT NULL DEFAULT '[]',
            created_by_user_id       TEXT REFERENCES users_and_buyers(user_id),
            created_at               TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS ix_amb_scope_created
        ON adlib_monitoring_baselines(scope_key, created_at DESC);

        -- 38. External Ad Library 8-Dimension Deep Penetration Shared Cache
        CREATE TABLE IF NOT EXISTS adlib_deep_cache (
            cache_key                TEXT PRIMARY KEY,
            cache_kind               TEXT NOT NULL,
            target_id                TEXT NOT NULL,
            payload_json             TEXT NOT NULL,
            fetched_at               TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS ix_adc_kind_target
        ON adlib_deep_cache(cache_kind, target_id);
        """
    )

    # Layer 1 Visual Structural Skin Tags & Anti-Lazy-Edit Hash Columns on `creatives_vault`
    _ensure_column(con, "creatives_vault", "camera_angle_tag", "TEXT DEFAULT 'UNKNOWN'")
    _ensure_column(con, "creatives_vault", "scene_carrier_tag", "TEXT DEFAULT 'UNKNOWN'")
    _ensure_column(con, "creatives_vault", "vial_arrangement_tag", "TEXT DEFAULT 'UNKNOWN'")
    _ensure_column(con, "creatives_vault", "cap_palette_tag", "TEXT DEFAULT 'UNKNOWN'")
    _ensure_column(con, "creatives_vault", "center_crop_dhash", "TEXT")
    _ensure_column(con, "creatives_vault", "flipped_phash", "TEXT")
    _ensure_column(con, "creatives_vault", "is_censored_early_ban", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "creatives_vault", "links_vault_archived", "INTEGER NOT NULL DEFAULT 0")

    # =========================================================================
    # V4 Prototype Refactor Idempotent Migrations (Section 3.1 Items 1–9)
    # =========================================================================
    # 1 & 2. Dual-layer site daily budget caps (`default_daily_budget_cap_usd` + `admin_override_budget_cap_usd`)
    _ensure_column(con, "sites", "default_daily_budget_cap_usd", "REAL")
    _ensure_column(con, "sites", "admin_override_budget_cap_usd", "REAL")
    _ensure_column(con, "sites", "budget_override_by", "TEXT")
    _ensure_column(con, "sites", "budget_override_updated_at", "TEXT")
    con.execute(
        """
        UPDATE sites
        SET default_daily_budget_cap_usd = COALESCE(daily_budget_cap_usd, 250.0)
        WHERE default_daily_budget_cap_usd IS NULL
        """
    )

    # 3. Bound ad-account composite index & 14-dim period board metrics on `ad_insights_snapshots`
    _ensure_column(con, "ad_insights_snapshots", "outbound_clicks", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "ad_insights_snapshots", "unique_outbound_clicks", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(con, "ad_insights_snapshots", "quality_ranking", "TEXT")
    _ensure_column(con, "ad_insights_snapshots", "conversion_rate_ranking", "TEXT")
    con.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_ais_site_account_date
        ON ad_insights_snapshots(site_id, ad_account_id, settlement_date_pt)
        """
    )

    # 4 & 5. Manual 09:00 BJT Favorites Learning State Machine & Audit Columns on `intel_creatives`
    _ensure_column(con, "intel_creatives", "learning_status", "TEXT NOT NULL DEFAULT 'NONE'")
    _ensure_column(con, "intel_creatives", "queued_for_learn_at", "TEXT")
    _ensure_column(con, "intel_creatives", "learned_at", "TEXT")
    _ensure_column(con, "intel_creatives", "learned_summary_json", "TEXT")
    con.execute(
        """
        UPDATE intel_creatives
        SET learning_status = 'NONE'
        WHERE learning_status IS NULL OR TRIM(learning_status) = ''
        """
    )

    # 5b. Durable background-running session state on `ai_review_sessions` & `ai_review_messages`
    _ensure_column(con, "ai_review_sessions", "run_status", "TEXT NOT NULL DEFAULT 'IDLE'")
    _ensure_column(con, "ai_review_sessions", "run_stage_cn", "TEXT")
    _ensure_column(con, "ai_review_sessions", "active_assistant_msg_id", "INTEGER")
    _ensure_column(con, "ai_review_messages", "msg_status", "TEXT NOT NULL DEFAULT 'DONE'")

    # 6 & 7. AI Generated Content Feedback Table (`LIKE` / `DISLIKE`) with Idempotent Unique Key
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS ai_content_feedback (
            feedback_id              TEXT PRIMARY KEY,
            user_id                  TEXT NOT NULL REFERENCES users_and_buyers(user_id),
            site_id                  TEXT,
            target_type              TEXT NOT NULL,
            target_ref_id            TEXT NOT NULL,
            rating                   TEXT NOT NULL,
            comment_text             TEXT,
            created_at               TEXT NOT NULL,
            updated_at               TEXT NOT NULL,
            UNIQUE(user_id, target_type, target_ref_id)
        );

        CREATE UNIQUE INDEX IF NOT EXISTS ux_ai_feedback_user_target
        ON ai_content_feedback(user_id, target_type, target_ref_id);

        -- 8. External Bridge Incremental Cursors Table (Account Hub & SCRM Buffer)
        CREATE TABLE IF NOT EXISTS external_sync_cursors (
            bridge_name              TEXT NOT NULL,
            scope_key                TEXT NOT NULL,
            cursor_token             TEXT,
            last_sync_at             TEXT,
            last_status_json         TEXT,
            PRIMARY KEY (bridge_name, scope_key)
        );

        -- 8b. Outbound Spend Webhook Push Audit Log (VialCove V3.4.0)
        CREATE TABLE IF NOT EXISTS spend_webhook_push_logs (
            log_id                   TEXT PRIMARY KEY,
            trigger_source           TEXT NOT NULL,
            site_id                  TEXT,
            batch_id                 TEXT,
            snapshot_kind            TEXT,
            dry_run                  INTEGER NOT NULL DEFAULT 0,
            endpoint_url             TEXT NOT NULL,
            records_count            INTEGER NOT NULL DEFAULT 0,
            total_spend_usd          REAL NOT NULL DEFAULT 0.0,
            http_status              INTEGER,
            remote_status            TEXT,
            remote_request_id        TEXT,
            inserted_count           INTEGER NOT NULL DEFAULT 0,
            updated_count            INTEGER NOT NULL DEFAULT 0,
            unchanged_skipped        INTEGER NOT NULL DEFAULT 0,
            matched_rows             INTEGER NOT NULL DEFAULT 0,
            unmatched_accounts       INTEGER NOT NULL DEFAULT 0,
            unmatched_buyers         INTEGER NOT NULL DEFAULT 0,
            warnings_json            TEXT,
            payload_preview_json     TEXT,
            response_preview_json    TEXT,
            error_message            TEXT,
            latency_ms               INTEGER,
            created_at               TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS ix_swpl_created
        ON spend_webhook_push_logs(created_at DESC);

        -- 8c. Periodic Report Generation Event Log (Heatmap Truth Source)
        CREATE TABLE IF NOT EXISTS periodic_report_generation_logs (
            gen_id                   TEXT PRIMARY KEY,
            report_id                TEXT NOT NULL,
            user_id                  TEXT NOT NULL REFERENCES users_and_buyers(user_id),
            report_type              TEXT NOT NULL,
            period_key               TEXT NOT NULL,
            generated_date_pt        TEXT NOT NULL,
            generated_date_bjt       TEXT NOT NULL,
            trigger_mode             TEXT NOT NULL DEFAULT 'MANUAL',
            ai_polished              INTEGER NOT NULL DEFAULT 0,
            created_at               TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS ix_prgl_user_date
        ON periodic_report_generation_logs(user_id, generated_date_pt DESC, created_at DESC);
        """
    )

    # 9. Soft-quarantine historical passive auto-learned external intel summaries & rules
    _ensure_column(con, "intel_ai_summaries", "status", "TEXT NOT NULL DEFAULT 'ACTIVE'")
    con.execute(
        """
        UPDATE intel_ai_summaries
        SET status = 'INACTIVE'
        WHERE COALESCE(status, 'ACTIVE') = 'ACTIVE'
          AND COALESCE(model, '') IN ('', 'local_rule', 'auto_passive')
        """
    )
    con.execute(
        """
        UPDATE domain_rule_memory
        SET status = 'ARCHIVED'
        WHERE status = 'ACTIVE'
          AND (rule_code LIKE 'AUTO_EXTERNAL_INTEL%' OR rule_code LIKE 'INTEL_AUTO_%' OR rule_code LIKE 'ADLIB_AUTO_%')
        """
    )
    con.execute(
        """
        UPDATE intel_creatives
        SET learning_status = 'NONE'
        WHERE COALESCE(starred, 0) = 0 AND learning_status IN ('QUEUED', 'LEARNING', 'LEARNED')
        """
    )

    # V4.3 Per-Site Isolated AdLib Favorites, Learning & Monitoring Baselines
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS site_adlib_favorites (
            site_id TEXT NOT NULL,
            intel_id INTEGER NOT NULL,
            ext_ad_id TEXT NOT NULL DEFAULT '',
            starred INTEGER NOT NULL DEFAULT 1,
            folder_name TEXT NOT NULL DEFAULT '默认收藏',
            note TEXT NOT NULL DEFAULT '',
            saved_by_user_id TEXT NOT NULL DEFAULT '',
            saved_by_name TEXT NOT NULL DEFAULT '',
            saved_at TEXT NOT NULL,
            learning_status TEXT NOT NULL DEFAULT 'NONE',
            queued_for_learn_at TEXT,
            scheduled_settle_at TEXT,
            learned_at TEXT,
            learned_summary_json TEXT,
            PRIMARY KEY (site_id, intel_id)
        );
        CREATE INDEX IF NOT EXISTS idx_site_adlib_fav_site_learn
            ON site_adlib_favorites(site_id, starred, learning_status, scheduled_settle_at);
        CREATE INDEX IF NOT EXISTS idx_site_adlib_fav_ext
            ON site_adlib_favorites(site_id, ext_ad_id);
        """
    )
    _ensure_column(con, "adlib_monitoring_baselines", "site_id", "TEXT NOT NULL DEFAULT '__ADMIN__'")
    con.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_adlib_base_site_scope
        ON adlib_monitoring_baselines(site_id, scope_key, created_at DESC)
        """
    )

    # One-time idempotent migration from legacy global `intel_creatives.starred` -> per-site `site_adlib_favorites`
    mig_row = con.execute(
        "SELECT config_value_json FROM system_hyperparams_and_dicts WHERE config_key = 'adlib_site_favorites_migrated_v1'"
    ).fetchone()
    if not mig_row:
        from ..utils.tz_clock import next_0900_bjt_iso

        user_site_map: dict[str, str] = {}
        try:
            for ur in con.execute(
                """
                SELECT user_id, site_id
                FROM site_buyer_assignments
                WHERE effective_to_gmt IS NULL
                ORDER BY CASE WHEN assignment_role = 'PRIMARY_BUYER' THEN 0 ELSE 1 END, site_id ASC
                """
            ).fetchall():
                uid_k = str(ur["user_id"] or "").strip()
                if uid_k and uid_k not in user_site_map:
                    user_site_map[uid_k] = str(ur["site_id"] or "").strip()
        except Exception:
            pass

        # Backfill existing baselines to creator's site
        for br in con.execute(
            "SELECT baseline_id, created_by_user_id FROM adlib_monitoring_baselines WHERE COALESCE(site_id, '') IN ('', '__ADMIN__')"
        ).fetchall():
            b_uid = str(br["created_by_user_id"] or "").strip()
            b_sid = user_site_map.get(b_uid) or "__ADMIN__"
            con.execute(
                "UPDATE adlib_monitoring_baselines SET site_id = ? WHERE baseline_id = ?",
                (b_sid, br["baseline_id"]),
            )

        next_slot_iso = next_0900_bjt_iso()
        migrated_sites: set[str] = set()
        for ir in con.execute(
            """
            SELECT id, ext_ad_id, funnel_intel_json, last_seen_at,
                   learning_status, queued_for_learn_at, learned_at, learned_summary_json
            FROM intel_creatives
            WHERE archived = 0 AND COALESCE(starred, 0) = 1
            """
        ).fetchall():
            fi = {}
            try:
                fi = json.loads(ir["funnel_intel_json"] or "{}") if ir["funnel_intel_json"] else {}
            except ValueError:
                fi = {}
            fav = fi.get("favorite") if isinstance(fi, dict) and isinstance(fi.get("favorite"), dict) else {}
            saved_uid = str(fav.get("saved_by_user_id") or "").strip()
            target_sid = user_site_map.get(saved_uid) or "__ADMIN__"
            migrated_sites.add(target_sid)
            ls = str(ir["learning_status"] or "NONE").strip().upper()
            if ls not in ("NONE", "QUEUED", "LEARNING", "LEARNED"):
                ls = "NONE"
            if ls == "LEARNING":
                ls = "QUEUED"
            # User decision 2.B: migrated QUEUED rows settle cleanly at next 09:00 AM BJT
            sched_at = next_slot_iso if ls == "QUEUED" else None
            con.execute(
                """
                INSERT OR IGNORE INTO site_adlib_favorites (
                    site_id, intel_id, ext_ad_id, starred, folder_name, note,
                    saved_by_user_id, saved_by_name, saved_at,
                    learning_status, queued_for_learn_at, scheduled_settle_at,
                    learned_at, learned_summary_json
                ) VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    target_sid,
                    int(ir["id"]),
                    str(ir["ext_ad_id"] or ""),
                    str(fav.get("folder") or "默认收藏").strip()[:24] or "默认收藏",
                    str(fav.get("note") or "").strip()[:160],
                    saved_uid,
                    str(fav.get("saved_by_name") or "").strip(),
                    str(fav.get("saved_at") or ir["last_seen_at"] or ""),
                    ls,
                    ir["queued_for_learn_at"] if ls in ("QUEUED", "LEARNED") else None,
                    sched_at,
                    ir["learned_at"] if ls == "LEARNED" else None,
                    ir["learned_summary_json"] if ls == "LEARNED" else None,
                ),
            )

        # Migrate custom folder list only to sites that actually owned legacy favorites
        legacy_folders_row = con.execute(
            "SELECT config_value_json FROM system_hyperparams_and_dicts WHERE config_key = 'adlib_favorite_folders_json'"
        ).fetchone()
        if legacy_folders_row and migrated_sites:
            try:
                lf = json.loads(legacy_folders_row["config_value_json"] or "[]")
            except ValueError:
                lf = []
            if isinstance(lf, list) and len(lf) > 1:
                for msid in migrated_sites:
                    con.execute(
                        """
                        INSERT OR IGNORE INTO system_hyperparams_and_dicts
                        (config_key, config_value_json, description_cn, updated_at)
                        VALUES (?, ?, ?, datetime('now'))
                        """,
                        (
                            f"adlib_favorite_folders_json:{msid}",
                            json.dumps(lf, ensure_ascii=False),
                            f"站点 {msid} 外部素材库自定义收藏夹列表",
                        ),
                    )

        con.execute(
            """
            INSERT OR REPLACE INTO system_hyperparams_and_dicts
            (config_key, config_value_json, description_cn, updated_at)
            VALUES ('adlib_site_favorites_migrated_v1', 'true', '外部素材收藏夹按站隔离迁移标记', datetime('now'))
            """
        )

    # Refresh canonical view AFTER all newly added `ad_insights_snapshots` columns exist
    con.executescript(VIEW_CANONICAL_SQL)

    # Ensure WhatsApp inquiry ledger and creatives_vault scalar stay 100% aligned
    _sync_wa_ledger_from_legacy_scalar(con)

    # Run full-DB attribution reconciliation (marking clue-free pre-tracking historical orders `UNATTRIBUTED_LEGACY`)
    from ..ingestors.store_sync import reconcile_all_attributions

    reconcile_all_attributions(con)

    # V3.2 Team Playbook Iron Laws cleanup & baseline seeding (purges fake N=12/N=18 PROPOSED cards & misplaced stat dumps)
    from ..ai.memory_vault import cleanup_and_seed_clean_playbook_rules

    cleanup_and_seed_clean_playbook_rules(con)

    # Align legacy overly-broad BANNED_INQUIRY_PHRASE so legitimate B2B factory-direct / no-middleman copy is never penalized
    con.execute(
        """
        UPDATE compliance_and_brand_lexicon
        SET pattern_text = ?,
            reason_note = '纯私信问价无官网价格引导词，易招只聊不付白嫖客'
        WHERE entry_type = 'BANNED_INQUIRY_PHRASE'
          AND pattern_text LIKE '%middleman%'
        """,
        (r"\b(dm\s+for\s+price|inbox\s+for\s+price|message\s+us\s+for\s+price)\b",),
    )


def connect_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path), timeout=30.0, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init_schema(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA_V3_SQL)
    _run_v31_idempotent_migrations(con)
    con.commit()
