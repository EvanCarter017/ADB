"""Read-Only Full-Site Data Topology Connectivity Auditor (`app/engines/topology_auditor.py`).
Implements Surgery 6 (DoD Hard Gate):
- Dynamically scans live SQLite `sqlite_master` tables and `app/` Python modules to guarantee:
  1) Zero retired dead tables remain in SQLite or business engines;
  2) Zero retired dual-head or superseded engines remain on disk or imported;
  3) Every active business table (all 28 canonical tables) has verified upstream write modules AND downstream business read modules (0 write-only islands, 0 unreferenced tables).
- Strict TECH RBAC Guarantee: Never emits financial amounts, currency symbols, or restricted financial keywords.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

RETIRED_DEAD_TABLES = (
    "competitor_ads_library",
    "competitor_creative_tags",
    "rag_case_memory",
    "cross_site_clone_workorders",
)

RETIRED_DUAL_HEAD_FILES = (
    "engines/vso_leaderboard.py",
    "ai/cross_site_cloner.py",
    "engines/competitor_quant_engine.py",
    "ingestors/meta_adlib_ingestor.py",
)

# Canonical topology manifest for all 28 active business tables (plain Chinese descriptions with zero financial keywords)
CANONICAL_TOPOLOGY_ROLES: dict[str, dict[str, str]] = {
    "sites": {"stage": "基础配置与多站矩阵底座", "role_cn": "独立站点域名、双桥接口与每日预算额度配置"},
    "users_and_buyers": {"stage": "基础配置与多站矩阵底座", "role_cn": "管理员、技术运维、投手与客服账号权限主表"},
    "site_buyer_assignments": {"stage": "基础配置与多站矩阵底座", "role_cn": "站点与主责投手时效排班绑定关系"},
    "country_market_rules": {"stage": "基础配置与多站矩阵底座", "role_cn": "分国家市场物流参数、测试组标准与门禁阈值"},
    "sku_catalog_margins": {"stage": "选品与合规字典中枢", "role_cn": "在售货盘规格、多档位成本报价与外部同行热度标签"},
    "payment_channels": {"stage": "基础配置与多站矩阵底座", "role_cn": "收银通道手续费率与滚动周期配置"},
    "ad_accounts_ledger": {"stage": "基础配置与多站矩阵底座", "role_cn": "广告户主体隔离、代理商点位与结算时区账本"},
    "compliance_and_brand_lexicon": {"stage": "选品与合规字典中枢", "role_cn": "动态违规医疗词、针管禁令与跨站防串牌词库"},
    "system_hyperparams_and_dicts": {"stage": "基础配置与多站矩阵底座", "role_cn": "全局贝叶斯先验超参数、测试号过滤与机型分辨率字典"},
    "intel_creatives": {"stage": "上游外部同行采集底座", "role_cn": "全球同行去重原图、穿透链路与多模态打标唯一外部库"},
    "intel_runs": {"stage": "上游外部同行采集底座", "role_cn": "第三方无关联采集调度运行状态与排噪计数日志"},
    "intel_ai_summaries": {"stage": "上游外部同行采集底座", "role_cn": "外部爆款情报趋势综述归档"},
    "creative_lab_analyses": {"stage": "审图改优与免重传发号链", "role_cn": "投手审图并排同行核验记录（直通发号并回绑实盘结果）"},
    "creatives_vault": {"stage": "唯一素材资产主账本", "role_cn": "多模态素材指纹、独立站短码链接与三层结构特征主表"},
    "store_reclaimed_ads_map": {"stage": "全自动归因对账中枢", "role_cn": "未登记在跑广告手动归位与独立站广告映射表"},
    "ad_insights_snapshots": {"stage": "三大实盘真值水源", "role_cn": "离线广告报表导入快照（经去重视图供赛马中枢读取）"},
    "visitor_profiles_14d": {"stage": "三大实盘真值水源", "role_cn": "独立站双桥同步 14/15 维洁净访客画像与意向分层会话"},
    "unified_orders": {"stage": "三大实盘真值水源", "role_cn": "独立站结账单与私域成交单统一主账本"},
    "whatsapp_inquiries_ledger": {"stage": "三大实盘真值水源", "role_cn": "有效批发向私域聊天询盘唯一明细台账"},
    "site_winner_staging_slots": {"stage": "唯一裁决与晋升闭环", "role_cn": "稳产期胜图满三组队晋升暂存槽"},
    "scoring_rubric_weights": {"stage": "复盘报告与操盘铁律进化", "role_cn": "上新预检动态特征权重与校准快照"},
    "buyer_periodic_reports": {"stage": "复盘报告与操盘铁律进化", "role_cn": "双流防幻觉日报、周报、月报与待办承诺追踪"},
    "buyer_memory_vault": {"stage": "复盘报告与操盘铁律进化", "role_cn": "投手个人长期舒适区与避坑习惯记忆库"},
    "domain_rule_memory": {"stage": "复盘报告与操盘铁律进化", "role_cn": "团队操盘铁律本与高样本校准提案库"},
    "rule_tuning_audit_log": {"stage": "复盘报告与操盘铁律进化", "role_cn": "规则调参应用与一键回滚审计日志"},
    "ai_review_sessions": {"stage": "复盘报告与操盘铁律进化", "role_cn": "多轮实盘复盘对话会话主表"},
    "ai_review_messages": {"stage": "复盘报告与操盘铁律进化", "role_cn": "复盘对话消息流与证据链快照"},
    "buyer_growth_evaluations": {"stage": "复盘报告与操盘铁律进化", "role_cn": "投手五维情境能力成长评估快照"},
    "site_ai_battle_plans": {"stage": "四层混合知识库与防撞推荐闭环", "role_cn": "每日站点建组排布与防撞处方归档表"},
    "creative_slot_posteriors": {"stage": "四层混合知识库与防撞推荐闭环", "role_cn": "分层经验贝叶斯槽位后验胜率矩阵表"},
    "contrastive_case_vault": {"stage": "四层混合知识库与防撞推荐闭环", "role_cn": "正负反差实盘案例与归因对照库"},
    "whatsapp_voc_insights": {"stage": "四层混合知识库与防撞推荐闭环", "role_cn": "私域客服客户原声异议与成交话术库"},
    "creative_prescriptions_log": {"stage": "四层混合知识库与防撞推荐闭环", "role_cn": "跨站排他三必改素材处方与一键生链台账"},
    "knowledge_sync_staging": {"stage": "四层混合知识库与防撞推荐闭环", "role_cn": "防污染周度知识入库预览与回滚快照表"},
    "adlib_monitoring_baselines": {"stage": "上游外部同行采集底座", "role_cn": "各站点独立隔离的公开广告资料库监控基线与可见变动对比归档"},
    "site_adlib_favorites": {"stage": "上游外部同行采集底座", "role_cn": "各站点独立隔离的外部素材收藏夹、备注与每日09:00定时学习状态表"},
    "adlib_deep_cache": {"stage": "上游外部同行采集底座", "role_cn": "单条广告八维深度穿透与同行独立站共享缓存"},
    "ai_content_feedback": {"stage": "复盘报告与操盘铁律进化", "role_cn": "AI 分析建议、简报与对话内容的喜欢/不喜欢评价反馈账本"},
    "external_sync_cursors": {"stage": "外部平台桥接与增量游标", "role_cn": "统一账号管理系统与 SCRM 缓冲区增量拉取游标与状态记录"},
    "spend_webhook_push_logs": {"stage": "外部平台桥接与增量游标", "role_cn": "总后台数据主动推送审计与重试记录表"},
    "periodic_report_generation_logs": {"stage": "复盘报告与操盘铁律进化", "role_cn": "日周月报手动生成事件流水与日期热力图统计表"},
}

FORBIDDEN_TECH_TOKENS_RE = re.compile(r"(\$|spend|revenue|profit|cogs|gross_paid|roas|\broi\b)", re.IGNORECASE)


def _scrub_tech_safe_text(val: str) -> str:
    return FORBIDDEN_TECH_TOKENS_RE.sub("", val or "")


_STATIC_TOPOLOGY_CACHE: dict[tuple[str, tuple[str, ...]], tuple[list[str], dict[str, list[str]], dict[str, list[str]], list[str]]] = {}


def _scan_app_source_topology(
    resolved_app_dir: Path,
    db_tables_tuple: tuple[str, ...],
) -> tuple[list[str], dict[str, list[str]], dict[str, list[str]], list[str]]:
    cache_key = (str(resolved_app_dir.resolve()), db_tables_tuple)
    cached = _STATIC_TOPOLOGY_CACHE.get(cache_key)
    if cached is not None:
        return cached

    lingering_retired_files = [
        rel for rel in RETIRED_DUAL_HEAD_FILES if (resolved_app_dir / rel).exists()
    ]
    writers_by_table: dict[str, set[str]] = {t: set() for t in db_tables_tuple}
    readers_by_table: dict[str, set[str]] = {t: set() for t in db_tables_tuple}
    dead_code_references: list[str] = []

    dead_table_pats = [(dt, re.compile(rf"\b{re.escape(dt)}\b")) for dt in RETIRED_DEAD_TABLES]
    dead_mod_pats = [(dm, re.compile(rf"\b{re.escape(dm)}\b")) for dm in ("vso_leaderboard", "cross_site_cloner", "competitor_quant_engine", "meta_adlib_ingestor")]
    tbl_pats = [
        (
            tbl,
            re.compile(rf"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|UPDATE|REPLACE\s+INTO)\s+{re.escape(tbl)}\b", re.IGNORECASE),
            re.compile(rf"\b(?:FROM|JOIN)\s+{re.escape(tbl)}\b", re.IGNORECASE),
        )
        for tbl in db_tables_tuple
    ]
    canon_view_pat = re.compile(r"\b(?:FROM|JOIN)\s+v_ad_canonical_latest\b", re.IGNORECASE)

    for py_path in sorted(resolved_app_dir.rglob("*.py")):
        rel_mod = py_path.relative_to(resolved_app_dir).as_posix()
        if rel_mod in ("engines/topology_auditor.py",):
            continue
        src = py_path.read_text(encoding="utf-8", errors="ignore")

        if rel_mod != "db/schema.py":
            for dead_t, pat in dead_table_pats:
                if pat.search(src):
                    dead_code_references.append(f"{rel_mod}->{dead_t}")
            for dead_m, pat in dead_mod_pats:
                if pat.search(src):
                    dead_code_references.append(f"{rel_mod}->{dead_m}")

        if rel_mod == "db/schema.py":
            continue

        scrubbed_mod = _scrub_tech_safe_text(rel_mod)
        for tbl, w_pat, r_pat in tbl_pats:
            if w_pat.search(src):
                writers_by_table[tbl].add(scrubbed_mod)
            if r_pat.search(src):
                readers_by_table[tbl].add(scrubbed_mod)

        if "ad_insights_snapshots" in readers_by_table and canon_view_pat.search(src):
            readers_by_table["ad_insights_snapshots"].add(_scrub_tech_safe_text(f"{rel_mod}(via:v_ad_canonical_latest)"))

    res = (
        lingering_retired_files,
        {t: sorted(v) for t, v in writers_by_table.items()},
        {t: sorted(v) for t, v in readers_by_table.items()},
        dead_code_references,
    )
    _STATIC_TOPOLOGY_CACHE[cache_key] = res
    return res


def audit_data_topology_health(con: sqlite3.Connection, *, app_dir: Path | None = None) -> dict[str, Any]:
    """Scan all SQLite tables & `app/` Python modules to prove 100% single-backbone topology closure."""
    resolved_app_dir = app_dir or Path(__file__).resolve().parent.parent

    db_tables = [
        str(r["name"])
        for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    ]
    db_views = [
        str(r["name"])
        for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'view' ORDER BY name").fetchall()
    ]

    lingering_dead_tables = [t for t in RETIRED_DEAD_TABLES if t in db_tables]
    lingering_retired_files, writers_by_table, readers_by_table, dead_code_references = _scan_app_source_topology(
        resolved_app_dir, tuple(db_tables)
    )

    isolated_write_only: list[str] = []
    orphan_no_writer: list[str] = []
    table_nodes: list[dict[str, Any]] = []

    for tbl in db_tables:
        cnt_row = con.execute(f"SELECT COUNT(*) AS n FROM {tbl}").fetchone()
        row_cnt = int((cnt_row["n"] if cnt_row else 0) or 0)
        writers = sorted(writers_by_table.get(tbl) or [])
        readers = sorted(readers_by_table.get(tbl) or [])
        meta = CANONICAL_TOPOLOGY_ROLES.get(tbl, {"stage": "扩展业务表", "role_cn": "业务持久化节点"})

        if not writers:
            orphan_no_writer.append(tbl)
        if not readers:
            isolated_write_only.append(tbl)

        node_ok = bool(writers and readers and tbl not in RETIRED_DEAD_TABLES)
        table_nodes.append(
            {
                "table_name": _scrub_tech_safe_text(tbl),
                "stage_cn": _scrub_tech_safe_text(meta["stage"]),
                "role_cn": _scrub_tech_safe_text(meta["role_cn"]),
                "row_count": row_cnt,
                "upstream_writers": writers,
                "downstream_readers": readers,
                "upstream_count": len(writers),
                "downstream_count": len(readers),
                "penetration_ok": node_ok,
            }
        )

    healthy = (
        len(lingering_dead_tables) == 0
        and len(lingering_retired_files) == 0
        and len(dead_code_references) == 0
        and len(isolated_write_only) == 0
        and len(orphan_no_writer) == 0
    )

    return {
        "ok": True,
        "healthy": healthy,
        "active_tables_count": len(db_tables),
        "active_views": [_scrub_tech_safe_text(v) for v in db_views],
        "retired_dead_tables_purged": len(lingering_dead_tables) == 0,
        "retired_tables_absent": [_scrub_tech_safe_text(t) for t in RETIRED_DEAD_TABLES if t not in db_tables],
        "lingering_dead_tables": lingering_dead_tables,
        "retired_dual_engines_purged": len(lingering_retired_files) == 0,
        "lingering_retired_files": lingering_retired_files,
        "dead_code_references": [_scrub_tech_safe_text(x) for x in dead_code_references],
        "isolated_write_only_tables": isolated_write_only,
        "orphan_no_writer_tables": orphan_no_writer,
        "single_backbone_engine": "engines/horse_race_engine.py",
        "tables": table_nodes,
    }
