"""Dual-Stream Map-Reduce Periodic Reporting Engine (`app/ai/periodic_reporter.py`).
Implements V3.1 Module 6 (`DAILY` -> `WEEKLY` -> `MONTHLY`):
- Stream A (Deterministic SQL Truth Re-Aggregation): Always re-aggregates canonical `v_ad_canonical_latest`
  and `unified_orders` by `settlement_date_pt` across the full period so 24–72h delayed attribution &
  private-domain WhatsApp orders are NEVER lost (explicitly reporting `delayed_backfill_orders` delta!).
- Stream B (Structured Cognitive Digest Evolution): Reads prior period `digest_json` sequences and
  computes exact `action_commitments` fulfillment rate (`fulfilled / total`) without bloating LLM tokens.
- Injects top-6 personal memories from `buyer_memory_vault` and attaches structured `evidence_trace`.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date, timedelta
from typing import Any

from ..config.dynamic_registry import (
    OPERABLE_ACCOUNT_STATUSES,
    OPERABLE_SITE_STATUSES,
    DynamicRegistry,
    is_asset_operable,
    normalize_account_status,
    normalize_site_status,
    utc_now_iso,
)
from ..engines.evidence_builder import (
    build_cited_ads,
    build_cited_orders,
    build_cited_visitors,
    make_evidence_trace,
    scrub_evidence_for_role,
)
from ..engines.margin_and_breakeven import dynamic_breakeven_cpa
from ..settings import AppSettings
from ..utils.tz_clock import pt_month_bounds, pt_week_bounds, today_pt_str
from .llm_router import LLMRouter, scrub_pii_payload
from .memory_vault import build_personal_memory_prompt_block, upsert_auto_memory_dedup, upsert_personal_memory

LLM_OPERABILITY_AND_LEGACY_GUARDRAILS_CN = (
    "【铁律 1 — 严禁对不可操作死户下达操作指令】：\n"
    "凡是已封禁或历史停用的旧账户/旧站，投手已无法登录后台修改，绝对禁止输出“关停该组”、“调预算”、“改链接”等针对旧死户的执行指令；对旧户赢家只提炼视觉卖点到当前在投活户重做，对旧户亏损只做避坑总结。\n\n"
    "【铁律 2 — 严禁对 legacy_unbound 老站数据妄下转化死刑】：\n"
    "老站未绑追踪探针的历史数据中，前端点击率达标但账面显示 0 成交的广告可能存在私域漏记，严禁直接定性为不转化废片，仅提示可在新活户绑新链接小预算重测。\n\n"
    "【铁律 3 — 全程说人话、严禁泄露代码词或算假 $0 成本，严守成本隔离】：\n"
    "在返回给用户的标题和正文中，绝对禁止出现 `is_operable`、`SQL 准账`、`BANNED`、`LEGACY_UNBOUND`、`BOUND_VERIFIED`、`CPQI`、同步毫秒数（如 `1534ms`）等内部字段名，绝对禁止罗列一长串 18 位广告 ID；"
    "对外统一称呼单均成本阈值为“预警线”（严禁出现“保本线”字样），且严禁在投手报告中提及货值成本、COGS、毛利、账面净利润或现金回报比 POAS，只呈现广告花费、实收总销售额、粗放 ROI 与单均付款成本；"
    "若本期独立站已有实付订单但广告花费为 $0.00（尚未导入在投户 CSV 花费表），必须写明“待导入在投户 CSV 花费表后核算单均成本”，严禁写出“单均 CPA $0.00”或“比预警线省 $XX”；且不要在正文第一行重复打印报告总标题。\n\n"
    "【铁律 4 — 严守 Meta 黑箱与独立站选择偏差边界】：\n"
    "外部报表只观测穿过定向→Andromeda检索→GEM精排→总价值竞价→Pacing后的幸存曝光，严禁把高 CPM 或不起量武断归因为“Andromeda 检索层排斥”；任何涉及平台内部黑箱偏好的推测必须标注【业务工作假设】，一切裁决以端到端实盘成本、站内相对提升度与 30 天现金回报为准。"
)


def compute_commitment_fulfillment_stats(acts: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute commitment fulfillment strictly excluding `EXEMPT_ASSET_DEAD` items from the denominator."""
    valid_items = [a for a in (acts or []) if isinstance(a, dict)]
    exempt_items = [a for a in valid_items if str(a.get("resolution_status") or "").upper() == "EXEMPT_ASSET_DEAD"]
    evaluable = [a for a in valid_items if str(a.get("resolution_status") or "PENDING").upper() != "EXEMPT_ASSET_DEAD"]
    done_cnt = sum(1 for a in evaluable if a.get("done") or str(a.get("resolution_status") or "").upper() == "FULFILLED")
    total_cnt = len(evaluable)
    rate = round(done_cnt / total_cnt, 3) if total_cnt > 0 else None
    if total_cnt == 0 and exempt_items:
        row_status = "EXEMPT_ASSET_DEAD"
        row_exempt_reason = str(exempt_items[0].get("exempt_reason") or "账户已封停/归档，自动豁免执行考核")
    elif total_cnt > 0 and done_cnt >= total_cnt:
        row_status = "FULFILLED"
        row_exempt_reason = None
    else:
        row_status = "PENDING"
        row_exempt_reason = str(exempt_items[0].get("exempt_reason") or "") or None if exempt_items else None
    return {
        "done_cnt": done_cnt,
        "evaluable_total_cnt": total_cnt,
        "exempt_cnt": len(exempt_items),
        "fulfillment_rate": rate,
        "resolution_status": row_status,
        "exempt_reason": row_exempt_reason,
    }


def exempt_dead_asset_commitments(
    con: sqlite3.Connection,
    *,
    ad_account_id: str | None = None,
    site_id: str | None = None,
    reason_cn: str | None = None,
) -> dict[str, Any]:
    """Immediately flip pending daily commitments referencing dead/non-operable accounts or retired sites to `EXEMPT_ASSET_DEAD`
    and recompute `fulfillment_rate` without penalizing the buyer!
    """
    eff_reason = str(reason_cn or "账户已封停/归档，自动豁免执行考核").strip()
    now = utc_now_iso()

    dead_accts = {
        str(r["ad_account_id"])
        for r in con.execute(
            "SELECT ad_account_id, account_status FROM ad_accounts_ledger"
        ).fetchall()
        if normalize_account_status(r["account_status"]) not in OPERABLE_ACCOUNT_STATUSES
    }
    if ad_account_id:
        acc_row = con.execute("SELECT account_status FROM ad_accounts_ledger WHERE ad_account_id = ?", (ad_account_id,)).fetchone()
        if not acc_row or normalize_account_status(acc_row["account_status"]) not in OPERABLE_ACCOUNT_STATUSES:
            dead_accts.add(str(ad_account_id).strip())

    dead_sites = {
        str(r["site_id"])
        for r in con.execute("SELECT site_id, site_status, is_active FROM sites").fetchall()
        if normalize_site_status(r["site_status"], is_active=r["is_active"]) not in OPERABLE_SITE_STATUSES
    }
    if site_id:
        s_row = con.execute("SELECT site_status, is_active FROM sites WHERE site_id = ?", (site_id,)).fetchone()
        if not s_row or normalize_site_status(s_row["site_status"], is_active=s_row["is_active"]) not in OPERABLE_SITE_STATUSES:
            dead_sites.add(str(site_id).strip())

    dead_only_crs: set[str] = set()
    if dead_accts or dead_sites:
        for cr_r in con.execute(
            """
            SELECT v.global_cr_id,
                   MAX(CASE
                       WHEN COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
                        AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
                       THEN 1 ELSE 0 END) AS has_live
            FROM v_ad_canonical_latest v
            LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
            LEFT JOIN sites s ON s.site_id = v.site_id
            WHERE v.global_cr_id IS NOT NULL
            GROUP BY v.global_cr_id
            """
        ).fetchall():
            if int(cr_r["has_live"] or 0) == 0:
                dead_only_crs.add(str(cr_r["global_cr_id"]))

    daily_rows = con.execute(
        "SELECT report_id, user_id, period_key, action_commitments_json FROM buyer_periodic_reports WHERE report_type = 'DAILY'"
    ).fetchall()

    exempted_cnt = 0
    affected_users: set[str] = set()
    for r in daily_rows:
        try:
            acts = json.loads(r["action_commitments_json"] or "[]")
        except ValueError:
            acts = []
        changed = False
        for a in acts:
            if not isinstance(a, dict):
                continue
            cur_res = str(a.get("resolution_status") or "PENDING").upper()
            if a.get("done") or cur_res in ("FULFILLED", "EXEMPT_ASSET_DEAD"):
                continue
            a_acc = str(a.get("ad_account_id") or "").strip()
            a_sid = str(a.get("site_id") or "").strip()
            a_cr = str(a.get("global_cr_id") or "").strip()
            a_txt = str(a.get("text") or "")
            hit_dead = (
                (a_acc and a_acc in dead_accts)
                or (a_sid and a_sid in dead_sites)
                or (a_cr and a_cr in dead_only_crs)
                or any(da and da in a_txt for da in dead_accts)
            )
            if hit_dead:
                a["resolution_status"] = "EXEMPT_ASSET_DEAD"
                a["exempt_reason"] = eff_reason
                exempted_cnt += 1
                changed = True
        if changed:
            stats = compute_commitment_fulfillment_stats(acts)
            con.execute(
                """
                UPDATE buyer_periodic_reports
                SET action_commitments_json = ?,
                    fulfillment_rate = ?,
                    resolution_status = ?,
                    exempt_reason = ?,
                    updated_at = ?
                WHERE report_id = ?
                """,
                (
                    json.dumps(acts, ensure_ascii=False),
                    stats["fulfillment_rate"],
                    stats["resolution_status"],
                    stats["exempt_reason"],
                    now,
                    r["report_id"],
                ),
            )
            affected_users.add(str(r["user_id"]))

    # Refresh WEEKLY / MONTHLY fulfillment rates for affected users
    for uid in affected_users:
        wk_rows = con.execute(
            "SELECT report_id, period_key FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'WEEKLY'",
            (uid,),
        ).fetchall()
        for wr in wk_rows:
            _, w_s, w_e = pt_week_bounds(wr["period_key"])
            d_in_wk = con.execute(
                "SELECT action_commitments_json FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key BETWEEN ? AND ?",
                (uid, w_s, w_e),
            ).fetchall()
            merged_acts: list[dict[str, Any]] = []
            for dr in d_in_wk:
                try:
                    merged_acts.extend(x for x in json.loads(dr["action_commitments_json"] or "[]") if isinstance(x, dict))
                except ValueError:
                    pass
            w_stats = compute_commitment_fulfillment_stats(merged_acts)
            con.execute(
                "UPDATE buyer_periodic_reports SET fulfillment_rate = ?, resolution_status = ?, exempt_reason = ?, updated_at = ? WHERE report_id = ?",
                (w_stats["fulfillment_rate"], w_stats["resolution_status"], w_stats["exempt_reason"], now, wr["report_id"]),
            )
    con.commit()
    return {"ok": True, "exempted_commitments_count": exempted_cnt, "affected_users": sorted(affected_users)}


def add_or_upsert_daily_commitment(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    user_id: str,
    text: str,
    period_key: str | None = None,
    ad_account_id: str | None = None,
    site_id: str | None = None,
    ad_id: str | None = None,
    global_cr_id: str | None = None,
    commitment_id: str | None = None,
) -> dict[str, Any]:
    """Create or append a daily action commitment for `user_id` on `period_key` (`DAILY` report)."""
    pkey = (period_key or today_pt_str())[:10]
    row = con.execute(
        "SELECT report_id, action_commitments_json FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key = ?",
        (user_id, pkey),
    ).fetchone()
    if not row:
        generate_periodic_report(settings, con, user_id=user_id, report_type="DAILY", period_key=pkey, viewer_role="ADMIN", allow_llm=False)
        row = con.execute(
            "SELECT report_id, action_commitments_json FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key = ?",
            (user_id, pkey),
        ).fetchone()

    acts: list[dict[str, Any]] = []
    try:
        acts = [a for a in json.loads(row["action_commitments_json"] or "[]") if isinstance(a, dict)]
    except ValueError:
        acts = []

    acc_st = "ACTIVE"
    if ad_account_id:
        ar = con.execute("SELECT account_status, site_id FROM ad_accounts_ledger WHERE ad_account_id = ?", (ad_account_id,)).fetchone()
        if ar:
            acc_st = normalize_account_status(ar["account_status"])
            if not site_id:
                site_id = str(ar["site_id"])
    site_st = "ACTIVE"
    if site_id:
        sr = con.execute("SELECT site_status, is_active FROM sites WHERE site_id = ?", (site_id,)).fetchone()
        if sr:
            site_st = normalize_site_status(sr["site_status"], is_active=sr["is_active"])

    operable = is_asset_operable(acc_st, site_st)
    cid = commitment_id or f"c_{hashlib.md5(f'{user_id}:{pkey}:{ad_account_id}:{ad_id}:{text}'.encode('utf-8')).hexdigest()[:10]}"
    item = {
        "id": cid,
        "text": text.strip(),
        "ad_account_id": ad_account_id,
        "site_id": site_id,
        "ad_id": ad_id,
        "global_cr_id": global_cr_id,
        "done": False,
        "resolution_status": "PENDING" if operable else "EXEMPT_ASSET_DEAD",
        "exempt_reason": None if operable else "账户已封停/归档，自动豁免执行考核",
    }
    replaced = False
    for i, ex in enumerate(acts):
        if ex.get("id") == cid:
            acts[i] = item
            replaced = True
            break
    if not replaced:
        acts.append(item)

    stats = compute_commitment_fulfillment_stats(acts)
    now = utc_now_iso()
    con.execute(
        """
        UPDATE buyer_periodic_reports
        SET action_commitments_json = ?,
            fulfillment_rate = ?,
            resolution_status = ?,
            exempt_reason = ?,
            updated_at = ?
        WHERE report_id = ?
        """,
        (json.dumps(acts, ensure_ascii=False), stats["fulfillment_rate"], stats["resolution_status"], stats["exempt_reason"], now, row["report_id"]),
    )
    con.commit()
    return {"ok": True, "report_id": row["report_id"], "period_key": pkey, "commitment": item, "fulfillment_rate": stats["fulfillment_rate"], "action_commitments": acts}


def compute_period_data_signature(
    con: sqlite3.Connection,
    *,
    user_id: str,
    site_ids: list[str],
    start_pt: str,
    end_pt: str,
    include_daily_checks: bool = False,
) -> str:
    """Fast `<1ms` SQL fingerprint to detect whether a period's ads, orders, or action checkboxes changed."""
    if not site_ids:
        return hashlib.sha1(f"empty:{user_id}:{start_pt}:{end_pt}".encode("utf-8")).hexdigest()[:16]
    ph = ",".join("?" * len(site_ids))
    ad_s = con.execute(
        f"""
        SELECT COUNT(*), COALESCE(ROUND(SUM(spend_usd), 2), 0), COALESCE(MAX(snapshot_id), 0)
        FROM v_ad_canonical_latest
        WHERE (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, report_end_date) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchone()
    ord_s = con.execute(
        f"""
        SELECT COUNT(*), COALESCE(ROUND(SUM(gross_paid_usd), 2), 0),
               SUM(CASE WHEN payment_status = 'PAID' THEN 1 ELSE 0 END)
        FROM unified_orders
        WHERE is_internal_test = 0
          AND (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchone()
    wa_s = con.execute(
        f"""
        SELECT COUNT(*), COALESCE(SUM(COALESCE(qualified_leads_cnt, 1)), 0)
        FROM whatsapp_inquiries_ledger
        WHERE site_id IN ({ph}) AND is_qualified_wholesale = 1
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        [*site_ids, start_pt, end_pt],
    ).fetchone()
    chk_s = ""
    if include_daily_checks:
        c_rows = con.execute(
            "SELECT period_key, fulfillment_rate FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key BETWEEN ? AND ? ORDER BY period_key",
            (user_id, start_pt, end_pt),
        ).fetchall()
        chk_s = "|".join(f"{r[0]}:{r[1]}" for r in c_rows)
    raw = json.dumps([user_id, sorted(site_ids), start_pt, end_pt, list(ad_s or []), list(ord_s or []), list(wa_s or []), chk_s], ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _query_sql_truth_window(
    reg: DynamicRegistry,
    *,
    user_id: str,
    site_ids: list[str],
    start_pt: str,
    end_pt: str,
) -> dict[str, Any]:
    """Stream A: Deterministic SQL re-aggregation across `[start_pt, end_pt]` in PT."""
    con = reg.con
    if not site_ids:
        return {
            "start_date_pt": start_pt,
            "end_date_pt": end_pt,
            "spend_usd": 0.0,
            "impressions": 0,
            "link_clicks": 0,
            "landing_page_views": 0,
            "click_to_visit_pct": 0.0,
            "wild_unregistered_cnt": 0,
            "paid_orders_cnt": 0,
            "paid_revenue_usd": 0.0,
            "store_revenue_usd": 0.0,
            "wa_revenue_usd": 0.0,
            "checkout_users_cnt": 0,
            "avg_paid_cpa_usd": None,
            "net_roi": None,
            "acct_net_profit_usd": 0.0,
            "new_creatives_cnt": 0,
            "winning_creatives_cnt": 0,
            "top_creatives": [],
            "weak_creatives": [],
        }

    ph = ",".join("?" * len(site_ids))
    ad_row = con.execute(
        f"""
        SELECT COALESCE(SUM(v.spend_usd), 0) AS sp,
               COALESCE(SUM(CASE
                   WHEN COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
                    AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
                   THEN v.spend_usd ELSE 0 END), 0) AS operable_sp,
               COALESCE(SUM(CASE
                   WHEN COALESCE(l.account_status, 'ACTIVE') NOT IN ('ACTIVE', 'PAUSED_OPERABLE')
                     OR COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) NOT IN ('ACTIVE', 'WARMING')
                   THEN v.spend_usd ELSE 0 END), 0) AS dead_sp,
               COALESCE(SUM(v.impressions), 0) AS impr,
               COALESCE(SUM(v.link_clicks), 0) AS clicks,
               COALESCE(SUM(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR v.landing_page_views > 0 THEN v.link_clicks ELSE 0 END), 0) AS probe_clicks,
               COALESCE(SUM(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR v.landing_page_views > 0 THEN v.landing_page_views ELSE 0 END), 0) AS lpv,
               SUM(CASE
                   WHEN v.is_unregistered_wild = 1
                    AND COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
                    AND COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
                    AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
                   THEN 1 ELSE 0 END) AS wild_cnt
        FROM v_ad_canonical_latest v
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
        LEFT JOIN sites s ON s.site_id = v.site_id
        WHERE (v.user_id_at_time = ? OR v.site_id IN ({ph}))
          AND COALESCE(v.settlement_date_pt, v.report_end_date) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchone()

    ord_row = con.execute(
        f"""
        SELECT COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid_n,
               COUNT(DISTINCT customer_hash) AS chk_users,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN gross_paid_usd ELSE 0 END), 0) AS total_rev,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' AND order_source IN ('STORE_1ST','STORE_REPEAT') THEN gross_paid_usd ELSE 0 END), 0) AS store_rev,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' AND order_source IN ('WHATSAPP_RESCUE','WHATSAPP_REPEAT') THEN gross_paid_usd ELSE 0 END), 0) AS wa_rev,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN acct_net_profit_usd ELSE 0 END), 0) AS acct_profit
        FROM unified_orders
        WHERE is_internal_test = 0
          AND (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchone()

    cr_perf = con.execute(
        f"""
        SELECT v.global_cr_id,
               SUM(v.spend_usd) AS sp,
               SUM(v.link_clicks) AS clicks,
               SUM(v.landing_page_views) AS lpv,
               (SELECT COUNT(*) FROM unified_orders o
                WHERE o.attributed_cr_id = v.global_cr_id AND o.is_internal_test = 0 AND o.payment_status = 'PAID'
                  AND COALESCE(o.settlement_date_pt, substr(o.created_at_gmt,1,10)) BETWEEN ? AND ?) AS paid_n,
               (SELECT COUNT(DISTINCT o.customer_hash) FROM unified_orders o
                WHERE o.attributed_cr_id = v.global_cr_id AND o.is_internal_test = 0
                  AND COALESCE(o.settlement_date_pt, substr(o.created_at_gmt,1,10)) BETWEEN ? AND ?) AS chk_n
        FROM v_ad_canonical_latest v
        WHERE v.global_cr_id IS NOT NULL
          AND (v.user_id_at_time = ? OR v.site_id IN ({ph}))
          AND COALESCE(v.settlement_date_pt, v.report_end_date) BETWEEN ? AND ?
        GROUP BY v.global_cr_id
        ORDER BY paid_n DESC, sp DESC
        """,
        [start_pt, end_pt, start_pt, end_pt, user_id, *site_ids, start_pt, end_pt],
    ).fetchall()

    new_cr_cnt = int(
        con.execute(
            """
            SELECT COUNT(*) AS n FROM creatives_vault
            WHERE created_by_user_id = ? AND substr(created_at, 1, 10) BETWEEN ? AND ?
            """,
            (user_id, start_pt, end_pt),
        ).fetchone()["n"]
        or 0
    )
    from ..engines.horse_race_engine import evaluate_running_ads_unified, load_site_bridge_alerts

    wa_row = con.execute(
        f"""
        SELECT COALESCE(SUM(COALESCE(qualified_leads_cnt, 1)), 0) AS wa_leads
        FROM whatsapp_inquiries_ledger
        WHERE site_id IN ({ph}) AND is_qualified_wholesale = 1
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        [*site_ids, start_pt, end_pt],
    ).fetchone()
    ueval = evaluate_running_ads_unified(reg, site_ids=site_ids, viewer_role="BUYER")
    cr_by_id = ueval["creatives_by_id"]

    winners_cnt = sum(
        1 for c in cr_by_id.values() if c["verdict_code"] in ("CHAMPION_PROMOTE", "MAIN_SERVING")
    )

    spend = round(float(ad_row["sp"] or 0.0), 2)
    operable_spend = round(float(ad_row["operable_sp"] or 0.0), 2)
    dead_spend = round(float(ad_row["dead_sp"] or 0.0), 2)
    clicks = int(ad_row["clicks"] or 0)
    probe_clicks = int(ad_row["probe_clicks"] or 0)
    raw_lpv = int(ad_row["lpv"] or 0)
    clean_lpv = min(probe_clicks, raw_lpv) if probe_clicks > 0 else (raw_lpv if probe_clicks > 0 else None)
    visit_pct: float | None = min(100.0, round(int(clean_lpv or 0) * 100.0 / probe_clicks, 1)) if probe_clicks > 0 else None
    paid_n = int(ord_row["paid_n"] or 0)
    chk_users = int(ord_row["chk_users"] or 0)
    wa_leads = int((wa_row["wa_leads"] if wa_row else 0) or 0)
    total_rev = round(float(ord_row["total_rev"] or 0.0), 2)
    avg_cpa = round(spend / paid_n, 2) if (paid_n > 0 and spend > 0.0) else None
    net_roi = round(total_rev / spend, 2) if spend > 0.0 else None

    enriched_crs: list[dict[str, Any]] = []
    for r in cr_perf:
        d = dict(r)
        cid = str(d["global_cr_id"])
        hr = cr_by_id.get(cid)
        if hr:
            d["verdict_code"] = hr["verdict_code"]
            d["verdict_badge_cn"] = hr["verdict_badge_cn"]
            d["cpqi_usd"] = hr["cpqi_usd"]
            d["qualified_intent_cnt"] = hr["qualified_intent_cnt"]
            d["action_code"] = hr["unified_action_code"]
            d["action_label_cn"] = hr["unified_action_label_cn"]
            d["is_operable"] = bool(hr.get("is_operable", True))
            d["ad_account_id"] = hr.get("ad_account_id")
            d["site_id"] = hr.get("site_id")
            d["attribution_mode"] = hr.get("attribution_mode", "BOUND_VERIFIED")
        else:
            d["verdict_code"] = "PROTECTED_48H"
            d["verdict_badge_cn"] = "🛡️ 保护期观察中"
            d["cpqi_usd"] = None
            d["qualified_intent_cnt"] = int(d.get("chk_n") or 0)
            d["action_code"] = "PROTECTED_OBSERVE"
            d["action_label_cn"] = "🛡️ 保护期观察中"
            d["is_operable"] = True
            d["ad_account_id"] = None
            d["site_id"] = site_ids[0] if site_ids else None
            d["attribution_mode"] = "BOUND_VERIFIED"
        enriched_crs.append(d)

    top_crs = [
        d for d in enriched_crs
        if d["verdict_code"] in ("CHAMPION_PROMOTE", "MAIN_SERVING") or int(d["paid_n"] or 0) > 0
    ][:3]
    weak_crs = [
        d for d in enriched_crs
        if d["verdict_code"] in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE") and d.get("is_operable", True)
    ][:3]
    operable_stop_ads = [a for a in (ueval.get("operable_ads") or []) if a.get("action_code") == "STOP_NOW"][:3]
    dead_resurrections = list(ueval.get("dead_account_resurrections") or [])[:4]
    cashier_bottlenecks = [
        {
            "global_cr_id": cid,
            "site_id": c.get("site_id"),
            **c["cashier_diagnosis"],
        }
        for cid, c in cr_by_id.items()
        if isinstance(c.get("cashier_diagnosis"), dict)
    ]
    bridge_alerts = load_site_bridge_alerts(con, site_ids)
    creative_verdicts = {
        d["global_cr_id"]: {
            "verdict_code": d["verdict_code"],
            "verdict_badge_cn": d["verdict_badge_cn"],
            "cpqi_usd": d["cpqi_usd"],
            "spend_usd": round(float(d["sp"] or 0.0), 2),
            "qualified_intent_cnt": d["qualified_intent_cnt"],
            "paid_orders_cnt": int(d["paid_n"] or 0),
            "action_code": d["action_code"],
            "action_label_cn": d["action_label_cn"],
            "is_operable": d["is_operable"],
            "attribution_mode": d["attribution_mode"],
        }
        for d in enriched_crs
    }

    return {
        "start_date_pt": start_pt,
        "end_date_pt": end_pt,
        "spend_usd": spend,
        "operable_spend_usd": operable_spend,
        "dead_sunk_spend_usd": dead_spend,
        "impressions": int(ad_row["impr"] or 0),
        "link_clicks": clicks,
        "landing_page_views": clean_lpv,
        "click_to_visit_pct": visit_pct,
        "wild_unregistered_cnt": int(ad_row["wild_cnt"] or 0),
        "paid_orders_cnt": paid_n,
        "checkout_users_cnt": chk_users,
        "wa_qualified_leads_cnt": wa_leads,
        "qualified_intent_cnt": chk_users + wa_leads,
        "paid_revenue_usd": total_rev,
        "store_revenue_usd": round(float(ord_row["store_rev"] or 0.0), 2),
        "wa_revenue_usd": round(float(ord_row["wa_rev"] or 0.0), 2),
        "acct_net_profit_usd": round(float(ord_row["acct_profit"] or 0.0), 2),
        "avg_paid_cpa_usd": avg_cpa,
        "net_roi": net_roi,
        "new_creatives_cnt": new_cr_cnt,
        "winning_creatives_cnt": winners_cnt,
        "top_creatives": top_crs,
        "weak_creatives": weak_crs,
        "operable_stop_ads": [
            {
                "ad_account_id": a.get("ad_account_id"),
                "site_id": a.get("site_id"),
                "ad_id": a.get("ad_id"),
                "ad_name": a.get("ad_name"),
                "global_cr_id": a.get("global_cr_id"),
                "spend_usd": a.get("spend_usd"),
            }
            for a in operable_stop_ads
        ],
        "dead_account_resurrections": dead_resurrections,
        "cashier_bottleneck_alerts": cashier_bottlenecks,
        "bridge_alerts": bridge_alerts,
        "creative_verdicts": creative_verdicts,
    }


def _sanitize_buyer_report_markdown(text: str) -> str:
    """Ensure BUYER-visible periodic reports never display `保本线` or legacy pre-V4 profit/COGS figures."""
    if not text:
        return text
    cleaned = text.replace("保本线", "预警线")
    # Strip pre-V4 cached clauses like `，当前账面净利润 $1,286.08` or `，账面毛利 $123.45`
    cleaned = re.sub(
        r"[，,]\s*(?:当前)?(?:账面)?(?:净)?(?:毛利|净利润|利润|货值成本|COGS)\s*(?:约|为)?\s*`?\$?-?[0-9][0-9,]*(?:\.[0-9]+)?`?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(?:当前)?(?:账面)?(?:净)?(?:毛利|净利润|货值成本|COGS)\s*(?:约|为)?\s*`?\$?-?[0-9][0-9,]*(?:\.[0-9]+)?`?",
        "（仅展示销售额与粗放 ROI）",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = cleaned.replace("净 ROI", "粗放 ROI").replace("净ROI", "粗放 ROI")
    return cleaned


def _parse_report_row(r: sqlite3.Row, viewer_role: str = "BUYER") -> dict[str, Any]:
    d = dict(r)
    for col in ("site_ids_json", "sql_truth_json", "digest_json", "action_commitments_json", "evidence_trace_json"):
        try:
            d[col.replace("_json", "")] = json.loads(d.get(col) or "{}")
        except ValueError:
            d[col.replace("_json", "")] = [] if col in ("site_ids_json", "action_commitments_json") else {}
    if str(viewer_role or "").upper() != "ADMIN":
        if isinstance(d.get("sql_truth"), dict):
            d["sql_truth"] = {
                k: v
                for k, v in d["sql_truth"].items()
                if k not in ("acct_net_profit_usd", "cogs_usd", "net_profit_usd", "cash_poas_ratio")
            }
            d["sql_truth_json"] = json.dumps(d["sql_truth"], ensure_ascii=False)
        if isinstance(d.get("evidence_trace"), dict):
            d["evidence_trace"] = scrub_evidence_for_role(d["evidence_trace"], viewer_role)
            d["evidence_trace_json"] = json.dumps(d["evidence_trace"], ensure_ascii=False)
        if isinstance(d.get("markdown_body"), str):
            d["markdown_body"] = _sanitize_buyer_report_markdown(d["markdown_body"])
        if isinstance(d.get("title_cn"), str):
            d["title_cn"] = d["title_cn"].replace("保本线", "预警线")
    return d


def generate_periodic_report(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    user_id: str,
    report_type: str = "DAILY",
    period_key: str | None = None,
    viewer_role: str = "BUYER",
    allow_llm: bool = True,
) -> dict[str, Any]:
    """Generate & persist an idempotent Dual-Stream DAILY / WEEKLY / MONTHLY report for `user_id`."""
    reg = DynamicRegistry(con)
    u_row = con.execute("SELECT * FROM users_and_buyers WHERE user_id = ?", (user_id,)).fetchone()
    if not u_row:
        raise ValueError(f"未找到用户: {user_id}")

    rtype = str(report_type or "DAILY").strip().upper()
    if rtype not in ("DAILY", "WEEKLY", "MONTHLY"):
        rtype = "DAILY"

    site_ids = reg.get_user_active_site_ids(user_id, u_row["role"])
    be_us = dynamic_breakeven_cpa(reg, "US")
    be_cpa = float(be_us["breakeven_cpa_usd"])
    mem_block, mem_ids = build_personal_memory_prompt_block(con, user_id, limit=6)

    if rtype == "DAILY":
        pkey = (period_key or today_pt_str())[:10]
        start_pt, end_pt = pkey, pkey
    elif rtype == "WEEKLY":
        pkey, start_pt, end_pt = pt_week_bounds(period_key)
    else:
        pkey, start_pt, end_pt = pt_month_bounds(period_key)

    # Stream A: Deterministic SQL re-aggregation across the exact PT period
    sql_truth = _query_sql_truth_window(reg, user_id=user_id, site_ids=site_ids, start_pt=start_pt, end_pt=end_pt)
    sql_truth["breakeven_cpa_usd"] = be_cpa

    # Stream B: Prior structured digests & action commitment tracking
    prior_digests: list[dict[str, Any]] = []
    fulfillment_rate: float | None = None
    fulfilled_cnt = 0
    total_actions_cnt = 0
    delayed_backfill_orders = 0

    if rtype == "DAILY":
        prev_day = (date.fromisoformat(pkey) - timedelta(days=1)).isoformat()
        prev_row = con.execute(
            "SELECT period_key, digest_json, action_commitments_json FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key = ?",
            (user_id, prev_day),
        ).fetchone()
        if prev_row:
            prev_acts = json.loads(prev_row["action_commitments_json"] or "[]")
            p_stats = compute_commitment_fulfillment_stats(prev_acts)
            total_actions_cnt = p_stats["evaluable_total_cnt"]
            fulfilled_cnt = p_stats["done_cnt"]
            fulfillment_rate = p_stats["fulfillment_rate"]
            prior_digests.append({"period_key": prev_day, "digest": json.loads(prev_row["digest_json"] or "{}"), "actions": prev_acts})
    elif rtype == "WEEKLY":
        day_rows = con.execute(
            """
            SELECT period_key, sql_truth_json, digest_json, action_commitments_json
            FROM buyer_periodic_reports
            WHERE user_id = ? AND report_type = 'DAILY' AND period_key BETWEEN ? AND ?
            ORDER BY period_key ASC
            """,
            (user_id, start_pt, end_pt),
        ).fetchall()
        daily_instant_paid_sum = 0
        all_wk_acts: list[dict[str, Any]] = []
        for dr in day_rows:
            d_truth = json.loads(dr["sql_truth_json"] or "{}")
            daily_instant_paid_sum += int(d_truth.get("paid_orders_cnt") or 0)
            acts = json.loads(dr["action_commitments_json"] or "[]")
            all_wk_acts.extend(a for a in acts if isinstance(a, dict))
            prior_digests.append({"period_key": dr["period_key"], "digest": json.loads(dr["digest_json"] or "{}"), "instant_paid": int(d_truth.get("paid_orders_cnt") or 0)})
        w_stats = compute_commitment_fulfillment_stats(all_wk_acts)
        total_actions_cnt = w_stats["evaluable_total_cnt"]
        fulfilled_cnt = w_stats["done_cnt"]
        fulfillment_rate = w_stats["fulfillment_rate"]
        # CRITICAL ANTI-HALLUCINATION CHECK: SQL weekly truth minus sum of instant daily snapshots!
        delayed_backfill_orders = sql_truth["paid_orders_cnt"] - daily_instant_paid_sum
        sql_truth["daily_instant_paid_sum"] = daily_instant_paid_sum
        sql_truth["delayed_backfill_orders"] = delayed_backfill_orders
        sql_truth["action_fulfilled_cnt"] = fulfilled_cnt
        sql_truth["action_total_cnt"] = total_actions_cnt
        sql_truth["action_exempt_dead_cnt"] = w_stats["exempt_cnt"]
    else:  # MONTHLY
        wk_rows = con.execute(
            """
            SELECT period_key, sql_truth_json, digest_json, fulfillment_rate
            FROM buyer_periodic_reports
            WHERE user_id = ? AND report_type = 'WEEKLY'
            ORDER BY period_key DESC LIMIT 5
            """,
            (user_id,),
        ).fetchall()
        for wr in reversed(wk_rows):
            prior_digests.append(
                {
                    "period_key": wr["period_key"],
                    "digest": json.loads(wr["digest_json"] or "{}"),
                    "fulfillment_rate": wr["fulfillment_rate"],
                }
            )
        eval_rows = con.execute(
            """
            SELECT eval_date_pt, overall_score FROM buyer_growth_evaluations
            WHERE user_id = ? AND eval_date_pt BETWEEN ? AND ?
            ORDER BY eval_date_pt ASC
            """,
            (user_id, start_pt, end_pt),
        ).fetchall()
        sql_truth["growth_curve"] = [{"date_pt": r["eval_date_pt"], "score": float(r["overall_score"])} for r in eval_rows]
        rates = [float(w["fulfillment_rate"]) for w in wk_rows if w["fulfillment_rate"] is not None]
        fulfillment_rate = round(sum(rates) / len(rates), 3) if rates else None

    # Build structured action commitments ONLY from `is_operable == True` assets (Phase 3: zero tasks on dead accounts!)
    has_operable_site = bool(reg.get_user_active_site_ids(user_id, u_row["role"], operable_only=True))
    operable_accts_exist = bool(
        site_ids
        and con.execute(
            f"SELECT 1 FROM ad_accounts_ledger WHERE site_id IN ({','.join('?' * len(site_ids))}) AND account_status IN ('ACTIVE', 'PAUSED_OPERABLE') LIMIT 1",
            site_ids,
        ).fetchone()
    )
    actions: list[dict[str, Any]] = []
    if sql_truth.get("operable_stop_ads"):
        st_ad = sql_truth["operable_stop_ads"][0]
        actions.append(
            {
                "id": f"act_stop_{st_ad.get('global_cr_id') or st_ad.get('ad_id') or 'ad'}",
                "ad_account_id": st_ad.get("ad_account_id"),
                "site_id": st_ad.get("site_id"),
                "ad_id": st_ad.get("ad_id"),
                "global_cr_id": st_ad.get("global_cr_id"),
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": f"美西 00:15 PT 黄金窗在活户【{st_ad.get('ad_account_id') or '-'}】关停空烧计划 {st_ad.get('ad_name') or st_ad.get('global_cr_id')}（已花 ${float(st_ad.get('spend_usd') or 0):.1f} 零转化）",
                "done": False,
            }
        )
    elif sql_truth["weak_creatives"]:
        wk_cr = sql_truth["weak_creatives"][0]
        actions.append(
            {
                "id": f"act_stop_{wk_cr['global_cr_id']}",
                "ad_account_id": wk_cr.get("ad_account_id"),
                "site_id": wk_cr.get("site_id"),
                "global_cr_id": wk_cr["global_cr_id"],
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": f"美西 00:15 PT 黄金窗第一时间关停在投空烧素材 {wk_cr['global_cr_id']}（已花 ${wk_cr['sp']:.1f} 零结账）",
                "done": False,
            }
        )
    operable_top_crs = [c for c in sql_truth["top_creatives"] if c.get("is_operable", True)]
    if operable_top_crs:
        top_cr = operable_top_crs[0]
        actions.append(
            {
                "id": f"act_scale_{top_cr['global_cr_id']}",
                "ad_account_id": top_cr.get("ad_account_id"),
                "site_id": top_cr.get("site_id"),
                "global_cr_id": top_cr["global_cr_id"],
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": f"沿用活户爆款素材 {top_cr['global_cr_id']} 的实拍风格新做 2 张直购链接卡片，排期美西 04:00 PT 上新测试",
                "done": False,
            }
        )
    if sql_truth["wild_unregistered_cnt"] > 0:
        actions.append(
            {
                "id": "act_reclaim_wild",
                "site_id": site_ids[0] if site_ids else None,
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": f"把当前活户中 {sql_truth['wild_unregistered_cnt']} 条未绑定追踪码的在投计划全部归位绑定 Cxxxx，杜绝丢单",
                "done": False,
            }
        )
    if not actions and has_operable_site and operable_accts_exist:
        actions.append(
            {
                "id": "act_standard_test",
                "site_id": site_ids[0] if site_ids else None,
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": "按美西 04:00 PT 排期在当前活跃在投账户规范上新 2 套绑好 Cxxxx 的直购卡片，并在次日 00:00 PT 后上传完整结算表",
                "done": False,
            }
        )

    cpa_str = (
        f"${sql_truth['avg_paid_cpa_usd']:.2f}"
        if sql_truth["avg_paid_cpa_usd"] is not None
        else ("待传CSV花费表" if int(sql_truth["paid_orders_cnt"] or 0) > 0 else "暂无实付单")
    )
    visit_str = f"{sql_truth['click_to_visit_pct']}%" if sql_truth.get("click_to_visit_pct") is not None else "待导入点击数据"
    be_cmp = (
        f"低于预警线 ${be_cpa:.0f}（单均省 ${be_cpa - sql_truth['avg_paid_cpa_usd']:.1f}）"
        if sql_truth["avg_paid_cpa_usd"] is not None and sql_truth["avg_paid_cpa_usd"] <= be_cpa
        else (
            f"高于预警线 ${be_cpa:.0f}"
            if sql_truth["avg_paid_cpa_usd"] is not None
            else (
                f"补传花费后对比预警线 ${be_cpa:.0f}"
                if int(sql_truth["paid_orders_cnt"] or 0) > 0
                else f"预警线 ${be_cpa:.0f}"
            )
        )
    )
    dead_res_list = sql_truth.get("dead_account_resurrections") or []
    cashier_alerts = sql_truth.get("cashier_bottleneck_alerts") or []
    cashier_alert_line = (
        "；".join(f"【{x.get('global_cr_id')}】{x.get('label_cn')}" for x in cashier_alerts[:3])
        if cashier_alerts
        else ""
    )
    dead_sunk_val = float(sql_truth.get("dead_sunk_spend_usd") or 0.0)
    dead_review_line = (
        (f"历史停用账户累计花费 `${dead_sunk_val:.2f}`（仅留账复盘，无需操作）；" if dead_sunk_val > 0 else "")
        + (
            f"历史老户曾跑出 **{len(dead_res_list)} 套低成本出单图**（如 `{dead_res_list[0]['ad_name']}` 单均 `${dead_res_list[0]['realized_cpa_usd']:.2f}`），可换构图与本站品牌后在活户重测。"
            if dead_res_list
            else "已停用旧账户待办已自动豁免，不计入执行考核。"
        )
    )

    if rtype == "DAILY":
        title_cn = f"{pkey} 个人日报 · {u_row['display_name']}"
        top_txt = (
            f"主力素材 {sql_truth['top_creatives'][0]['global_cr_id']} 产出 {sql_truth['top_creatives'][0]['paid_n']} 笔实付单"
            if sql_truth["top_creatives"]
            else f"当日已录入花费 ${sql_truth['spend_usd']:.2f}，发起结账 {sql_truth['checkout_users_cnt']} 人"
        )
        weak_txt = (
            f"在投素材 {sql_truth['weak_creatives'][0]['global_cr_id']} 花费 ${sql_truth['weak_creatives'][0]['sp']:.1f} 仍零结账，建议及时止损"
            if sql_truth["weak_creatives"]
            else "当前在投账户无超标空烧素材"
        )
        live_todo_line = (
            "；".join("①②③"[i] + " " + a["text"] for i, a in enumerate(actions[:3])) + "。"
            if actions
            else "当前在投账户暂无紧急待办动作。"
        )
        md_body = (
            f"### 一、 当日核心账目（{pkey} 美西）\n"
            f"- 广告花费 **`${sql_truth['spend_usd']:.2f}`** · 进站率 `{visit_str}` · 发起结账 **{sql_truth['checkout_users_cnt']} 人** · 实付 **{sql_truth['paid_orders_cnt']} 单**（实收 **`${sql_truth['paid_revenue_usd']:.2f}`**） · 单均成本 `{cpa_str}`（{be_cmp}）。\n\n"
            f"### 二、 在投账户下一步动作\n"
            f"- {live_todo_line}\n"
            f"- 盘面要点：{top_txt}；{weak_txt}"
            + (f"；收银台提醒：{cashier_alert_line}" if cashier_alert_line else "")
            + "。\n\n"
            f"### 三、 历史复盘备注\n"
            f"- {dead_review_line}"
        )
        digest = {
            "key_wins": [top_txt],
            "funnel_bottlenecks": ([cashier_alert_line] if cashier_alert_line else []) + [weak_txt],
            "prev_action_fulfilled_rate": fulfillment_rate,
            "action_commitments_count": len(actions),
        }
    elif rtype == "WEEKLY":
        title_cn = f"{pkey} 个人周报 · {u_row['display_name']}"
        backfill_note = (
            f"（含隔日延迟付款回填 **{delayed_backfill_orders} 单**）"
            if delayed_backfill_orders > 0
            else ""
        )
        exempt_wk = int(sql_truth.get("action_exempt_dead_cnt") or 0)
        exempt_suffix = f"（另有 {exempt_wk} 项因封户已豁免）" if exempt_wk > 0 else ""
        rate_str = f"{fulfillment_rate*100:.1f}%（{fulfilled_cnt}/{total_actions_cnt} 项已落实）{exempt_suffix}" if fulfillment_rate is not None else f"暂无待考核项{exempt_suffix}"
        md_body = (
            f"### 一、 本周核心账目（{start_pt} ~ {end_pt}）\n"
            f"- 已录入花费 **`${sql_truth['spend_usd']:.2f}`** · 实付 **{sql_truth['paid_orders_cnt']} 单**{backfill_note} · 实收 **`${sql_truth['paid_revenue_usd']:.2f}`** · 发起结账 **{sql_truth['checkout_users_cnt']} 人** · 单均成本 `{cpa_str}`（{be_cmp}）。\n\n"
            f"### 二、 本周执行与下周动作\n"
            f"- 待办落实率：`{rate_str}`。\n"
            f"- 下周重点：补齐在投账户每日 CSV 花费表，围绕已出单规格持续测新图。\n\n"
            f"### 三、 历史复盘备注\n"
            f"- {dead_review_line}"
        )
        digest = {
            "key_wins": [f"本周实付 {sql_truth['paid_orders_cnt']} 单（单均 {cpa_str}）"],
            "delayed_backfill_orders": delayed_backfill_orders,
            "action_fulfillment_rate": fulfillment_rate,
            "next_week_focus": "补齐在投花费核算并提升进站结账率",
        }
        upsert_auto_memory_dedup(
            con,
            user_id=user_id,
            memory_slot="ACTIVE_GOAL",
            title_cn=f"{pkey} 周报核心目标",
            content_cn=f"本周实付 {sql_truth['paid_orders_cnt']} 单（单均 {cpa_str}），待办落实率 {rate_str}；下周重点优化进站到发起结账转化率。",
            source_type="PERIODIC_REPORT",
            source_ref_id=f"WEEKLY_{pkey}",
            confidence=0.88,
        )
    else:  # MONTHLY
        title_cn = f"{pkey} 月度总结 · {u_row['display_name']}"
        roi_str = f"{sql_truth['net_roi']:.2f}x" if sql_truth["net_roi"] is not None else "待导花费后计算"
        grade = (
            "A 级主力投手（单均成本稳居预警线内，具备扩预算资格）"
            if (sql_truth["avg_paid_cpa_usd"] is not None and float(sql_truth["spend_usd"] or 0) > 0 and sql_truth["avg_paid_cpa_usd"] <= be_cpa)
            else "B 级稳健投手（建议补齐每日花费归因并提升新图胜率）"
        )
        curve_pts = " → ".join(f"{x['date_pt'][5:]}:{x['score']:.0f}分" for x in (sql_truth.get("growth_curve") or [])[-4:]) or "持续记录中"
        md_body = (
            f"### 一、 本月核心产出（{start_pt} ~ {end_pt}）\n"
            f"- 累计花费 **`${sql_truth['spend_usd']:.2f}`** · 总实收 **`${sql_truth['paid_revenue_usd']:.2f}`**（投产比 `{roi_str}`） · 实付 **{sql_truth['paid_orders_cnt']} 单** · 跑出主力素材 **{sql_truth['winning_creatives_cnt']} 套**。\n\n"
            f"### 二、 能力成长曲线\n"
            f"- {curve_pts}。\n\n"
            f"### 三、 月度评价与建议\n"
            f"- **{grade}**。"
        )
        digest = {
            "monthly_grade": grade,
            "net_roi": sql_truth["net_roi"],
            "winning_creatives_cnt": sql_truth["winning_creatives_cnt"],
            "growth_curve": sql_truth.get("growth_curve") or [],
        }

    data_sig = compute_period_data_signature(
        con,
        user_id=user_id,
        site_ids=site_ids,
        start_pt=start_pt,
        end_pt=end_pt,
        include_daily_checks=(rtype != "DAILY"),
    )
    ai_polished = False
    has_activity = float(sql_truth["spend_usd"] or 0.0) > 0 or int(sql_truth["paid_orders_cnt"] or 0) > 0

    # Optional LLM enhancement when active & period has real activity (clean plain-Chinese prompt, zero raw ID/code dumps!)
    router = LLMRouter(settings)
    if allow_llm and has_activity and router.public_status()["active"]:
        br_raw = sql_truth.get("bridge_alerts") or {}
        clean_truth_for_llm = {
            k: v
            for k, v in sql_truth.items()
            if k not in ("bridge_alerts", "creative_verdicts", "acct_net_profit_usd", "cogs_usd", "net_profit_usd", "cash_poas_ratio")
        }
        clean_truth_for_llm["untagged_bridge_summary"] = {
            "unregistered_ads_count": int(br_raw.get("total_actionable_unreg_ads", br_raw.get("total_unreg_ads")) or 0),
            "missing_param_ads_count": int(br_raw.get("total_actionable_missing_param_ads", br_raw.get("total_missing_param_ads")) or 0),
            "untagged_alert_sites": br_raw.get("untagged_alert_sites") or [],
        }
        prompt = (
            f"你是跨境独立站团队主管助理。请根据以下真实业务数据（严禁编造或改动任何金额/单数）与投手近期记录，写一份简明、干脆、给老板和投手看的【{title_cn}】。\n"
            f"{LLM_OPERABILITY_AND_LEGACY_GUARDRAILS_CN}\n\n"
            "固定按以下三个清晰小节输出 Markdown（总字数控制在 260~420 字以内，不要写废话套话，不要重复打印总标题）：\n"
            "### 一、 本期核心账目\n"
            "### 二、 在投账户下一步动作\n"
            "### 三、 复盘要点与经验沉淀\n\n"
            f"{mem_block}\n"
            f"本期真实数据 JSON: {json.dumps(scrub_pii_payload(clean_truth_for_llm), ensure_ascii=False)}\n"
            f"前期轨迹 JSON: {json.dumps(scrub_pii_payload(prior_digests), ensure_ascii=False)}\n"
            "请返回 JSON: {\"markdown_body\": \"### 一、 本期核心账目\\n...\"}"
        )
        ai_res = (
            router.generate_fast_json(prompt)
            if rtype == "DAILY"
            else router.generate_json(prompt, use_pro=True, reasoning_effort="low")
        )
        if ai_res and ai_res.get("markdown_body"):
            cleaned_md = str(ai_res["markdown_body"]).strip()
            # Strip accidental duplicate top-level H1/H2 title if model still prepended it
            md_lines = cleaned_md.splitlines()
            if md_lines and (title_cn[:10] in md_lines[0] or "汇总周报" in md_lines[0] or "月度总评" in md_lines[0]):
                md_lines = md_lines[1:]
                while md_lines and not md_lines[0].strip():
                    md_lines = md_lines[1:]
                cleaned_md = "\n".join(md_lines).strip()
            if cleaned_md:
                md_body = cleaned_md
                ai_polished = True

    digest["data_signature"] = data_sig
    digest["ai_polished"] = ai_polished
    digest["auto_generated"] = True

    cited_ads = build_cited_ads(con, site_ids=site_ids, start_date_pt=start_pt, end_date_pt=end_pt, limit=8)
    cited_orders = build_cited_orders(con, viewer_role=viewer_role, site_ids=site_ids, start_date_pt=start_pt, end_date_pt=end_pt, breakeven_cpa_usd=be_cpa, limit=10)
    cited_visitors = build_cited_visitors(con, site_ids=site_ids, start_date_pt=start_pt, end_date_pt=end_pt)
    evidence = make_evidence_trace(
        summary_reason_cn=f"{title_cn}：SQL 按美西账期 {start_pt} ~ {end_pt} 重新聚合，花费 ${sql_truth['spend_usd']:.2f}，实际付款 {sql_truth['paid_orders_cnt']} 单。",
        formula_breakdown=[
            {"label": "SQL 区间总花费", "raw_value": f"${sql_truth['spend_usd']:.2f}", "weight": 1.0, "contribution": sql_truth["spend_usd"]},
            {"label": "SQL 实际付款单数（含延迟回传）", "raw_value": f"{sql_truth['paid_orders_cnt']} 单", "weight": 1.0, "contribution": sql_truth["paid_orders_cnt"]},
            {"label": "历史日报待办兑现率", "raw_value": f"{fulfillment_rate*100:.1f}%" if fulfillment_rate is not None else "N/A", "weight": 1.0, "contribution": (fulfillment_rate or 0) * 100},
        ],
        cited_ads=cited_ads,
        cited_orders=cited_orders,
        cited_visitors=cited_visitors,
        viewer_role=viewer_role,
    )

    report_id = f"RPT_{user_id}_{rtype}_{pkey}"
    now = utc_now_iso()
    # Preserve user-checked / exempted / custom action states if regenerating an existing DAILY report
    existing = con.execute(
        "SELECT action_commitments_json, fulfillment_rate, resolution_status, exempt_reason FROM buyer_periodic_reports WHERE report_id = ?",
        (report_id,),
    ).fetchone()
    if existing and rtype == "DAILY":
        try:
            old_list = [a for a in json.loads(existing["action_commitments_json"] or "[]") if isinstance(a, dict) and a.get("id")]
            old_by_id = {a["id"]: a for a in old_list}
            new_ids = {a["id"] for a in actions}
            for a in actions:
                prev_a = old_by_id.get(a["id"])
                if prev_a:
                    a["done"] = bool(prev_a.get("done"))
                    if prev_a.get("resolution_status"):
                        a["resolution_status"] = prev_a["resolution_status"]
                    if prev_a.get("exempt_reason"):
                        a["exempt_reason"] = prev_a["exempt_reason"]
            for prev_a in old_list:
                if prev_a["id"] not in new_ids and (str(prev_a["id"]).startswith("c_") or prev_a.get("resolution_status") == "EXEMPT_ASSET_DEAD"):
                    actions.append(prev_a)
        except ValueError:
            pass

    own_stats = compute_commitment_fulfillment_stats(actions) if rtype == "DAILY" else {
        "fulfillment_rate": fulfillment_rate,
        "resolution_status": "PENDING",
        "exempt_reason": None,
    }
    eff_fulfillment_rate = own_stats["fulfillment_rate"] if (rtype == "DAILY" and existing and own_stats["fulfillment_rate"] is not None) else fulfillment_rate

    con.execute(
        """
        INSERT INTO buyer_periodic_reports (
            report_id, user_id, report_type, period_key, site_ids_json, title_cn, markdown_body,
            sql_truth_json, digest_json, action_commitments_json, fulfillment_rate, resolution_status, exempt_reason, evidence_trace_json,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id, report_type, period_key) DO UPDATE SET
            site_ids_json = excluded.site_ids_json,
            title_cn = excluded.title_cn,
            markdown_body = excluded.markdown_body,
            sql_truth_json = excluded.sql_truth_json,
            digest_json = excluded.digest_json,
            action_commitments_json = excluded.action_commitments_json,
            fulfillment_rate = excluded.fulfillment_rate,
            resolution_status = excluded.resolution_status,
            exempt_reason = excluded.exempt_reason,
            evidence_trace_json = excluded.evidence_trace_json,
            updated_at = excluded.updated_at
        """,
        (
            report_id,
            user_id,
            rtype,
            pkey,
            json.dumps(site_ids, ensure_ascii=False),
            title_cn,
            md_body,
            json.dumps(sql_truth, ensure_ascii=False),
            json.dumps(digest, ensure_ascii=False),
            json.dumps(actions, ensure_ascii=False),
            eff_fulfillment_rate,
            own_stats["resolution_status"],
            own_stats["exempt_reason"],
            json.dumps(evidence, ensure_ascii=False),
            now,
            now,
        ),
    )
    con.commit()
    row = con.execute("SELECT * FROM buyer_periodic_reports WHERE user_id = ? AND report_type = ? AND period_key = ?", (user_id, rtype, pkey)).fetchone()
    return _parse_report_row(row, viewer_role=viewer_role)


def list_periodic_reports(
    con: sqlite3.Connection,
    *,
    user_id: str | None = None,
    report_type: str | None = None,
    viewer_role: str = "BUYER",
    limit: int = 30,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if user_id:
        clauses.append("r.user_id = ?")
        params.append(user_id)
    if report_type:
        clauses.append("r.report_type = ?")
        params.append(report_type.upper())
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = con.execute(
        f"""
        SELECT r.*, u.display_name AS buyer_name, u.buyer_code
        FROM buyer_periodic_reports r
        JOIN users_and_buyers u ON u.user_id = r.user_id
        {where_sql}
        ORDER BY r.period_key DESC, r.updated_at DESC
        LIMIT ?
        """,
        [*params, limit],
    ).fetchall()
    return [_parse_report_row(r, viewer_role=viewer_role) for r in rows]


def check_report_action_commitment(
    con: sqlite3.Connection,
    *,
    report_id: str,
    action_index: int,
    done: bool,
) -> dict[str, Any]:
    row = con.execute("SELECT * FROM buyer_periodic_reports WHERE report_id = ?", (report_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到报告: {report_id}")
    acts = json.loads(row["action_commitments_json"] or "[]")
    if action_index < 0 or action_index >= len(acts):
        raise ValueError("待办项序号超出范围")
    if str(acts[action_index].get("resolution_status") or "").upper() != "EXEMPT_ASSET_DEAD":
        acts[action_index]["done"] = bool(done)
        acts[action_index]["resolution_status"] = "FULFILLED" if done else "PENDING"
    stats = compute_commitment_fulfillment_stats(acts)
    con.execute(
        "UPDATE buyer_periodic_reports SET action_commitments_json = ?, fulfillment_rate = ?, resolution_status = ?, exempt_reason = ?, updated_at = ? WHERE report_id = ?",
        (json.dumps(acts, ensure_ascii=False), stats["fulfillment_rate"], stats["resolution_status"], stats["exempt_reason"], utc_now_iso(), report_id),
    )
    con.commit()
    return {
        "ok": True,
        "report_id": report_id,
        "action_commitments": acts,
        "fulfillment_rate": stats["fulfillment_rate"],
        "resolution_status": stats["resolution_status"],
        "exempt_reason": stats["exempt_reason"],
    }
