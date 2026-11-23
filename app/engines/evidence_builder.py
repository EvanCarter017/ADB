"""Global Traceable Evidence Layer (`app/engines/evidence_builder.py`).
Every metric, campaign recommendation, creative score, SKU demand score, competitor formula lift,
AI review answer, periodic report, and buyer growth evaluation returns a structured `evidence_trace`
with strict RBAC scrubbing (buyers NEVER see confidential factory unit COGS).
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..config.dynamic_registry import (
    is_asset_operable,
    is_site_operable,
    normalize_account_status,
    normalize_attribution_mode,
    normalize_site_status,
)
from ..utils.tz_clock import is_legacy_plus8_timezone

SENSITIVE_ORDER_FIELDS = {
    "snapshot_cogs_usd",
    "cogs_100box_usd",
    "cogs_basis_key_used",
    "acct_net_profit_usd",
    "cash_net_profit_usd",
    "shipping_cost_usd",
    "payment_fee_rate",
    "reserve_rate",
    "customer_name",
    "customer_email",
    "customer_phone",
}


def build_cited_ads(
    con: sqlite3.Connection,
    *,
    site_ids: list[str] | None = None,
    global_cr_ids: list[str] | None = None,
    ad_ids: list[str] | None = None,
    campaign_name: str | None = None,
    user_id: str | None = None,
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if site_ids is not None:
        if len(site_ids) == 0:
            return []
        clauses.append(f"v.site_id IN ({','.join('?' * len(site_ids))})")
        params.extend(site_ids)
    if global_cr_ids:
        clauses.append(f"v.global_cr_id IN ({','.join('?' * len(global_cr_ids))})")
        params.extend(global_cr_ids)
    if ad_ids:
        clauses.append(f"v.ad_id IN ({','.join('?' * len(ad_ids))})")
        params.extend(ad_ids)
    if campaign_name:
        clauses.append("v.campaign_name_raw = ?")
        params.append(campaign_name)
    if user_id:
        clauses.append("v.user_id_at_time = ?")
        params.append(user_id)
    if start_date_pt:
        clauses.append("COALESCE(v.settlement_date_pt, v.report_end_date) >= ?")
        params.append(start_date_pt)
    if end_date_pt:
        clauses.append("COALESCE(v.settlement_date_pt, v.report_end_date) <= ?")
        params.append(end_date_pt)

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = con.execute(
        f"""
        SELECT v.batch_id, v.ad_account_id, COALESCE(v.reporting_tz, l.account_timezone, 'America/Los_Angeles') AS reporting_tz,
               COALESCE(l.account_status, 'ACTIVE') AS account_status,
               COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) AS site_status,
               COALESCE(v.attribution_mode, 'BOUND_VERIFIED') AS attribution_mode,
               v.site_id, v.global_cr_id, v.campaign_name_raw, v.adset_name, v.ad_id, v.ad_name, v.country_code,
               v.delivery_status, v.budget_type, v.daily_budget_usd, v.creative_media_hint,
               v.report_start_date, v.report_end_date, COALESCE(v.settlement_date_pt, v.report_end_date) AS settlement_date_pt,
               v.spend_usd, v.impressions, v.reach, v.frequency, v.link_clicks, v.cpc_link_usd, v.ctr_link_pct,
               v.hook_rate_pct, v.post_engagements,
               v.landing_page_views, COALESCE(v.has_lpv_metric, 1) AS has_lpv_metric,
               v.adds_to_cart, v.checkouts_initiated, v.adds_of_payment_info, v.payment_to_purchase_pct, v.fb_purchases
        FROM v_ad_canonical_latest v
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
        LEFT JOIN sites s ON s.site_id = v.site_id
        {where_sql}
        ORDER BY v.spend_usd DESC, v.snapshot_id DESC
        LIMIT ?
        """,
        [*params, limit],
    ).fetchall()

    out: list[dict[str, Any]] = []
    for r in rows:
        clicks = int(r["link_clicks"] or 0)
        raw_lpv = r["landing_page_views"]
        lpv_int = int(raw_lpv or 0)
        tz = str(r["reporting_tz"] or "America/Los_Angeles")
        acc_st = normalize_account_status(r["account_status"])
        site_st = normalize_site_status(r["site_status"])
        attr_mode = normalize_attribution_mode(r["attribution_mode"])
        operable = is_asset_operable(acc_st, site_st)
        is_legacy_no_probe = (attr_mode == "LEGACY_UNBOUND" or int(r["has_lpv_metric"] or 0) == 0) and lpv_int == 0
        pay_info_cnt = int(r["adds_of_payment_info"] or 0)
        fb_pur_cnt = int(r["fb_purchases"] or 0)
        p2p_pct = (
            round(float(r["payment_to_purchase_pct"]), 1)
            if r["payment_to_purchase_pct"] is not None
            else (round(fb_pur_cnt * 100.0 / pay_info_cnt, 1) if pay_info_cnt > 0 else None)
        )
        out.append(
            {
                "batch_id": r["batch_id"] or "seed",
                "ad_account_id": r["ad_account_id"],
                "account_status": acc_st,
                "site_status": site_st,
                "is_operable": operable,
                "attribution_mode": attr_mode,
                "reporting_tz": tz,
                "is_legacy_plus8": is_legacy_plus8_timezone(tz),
                "site_id": r["site_id"],
                "global_cr_id": r["global_cr_id"],
                "campaign_name": r["campaign_name_raw"],
                "adset_name": r["adset_name"] or "",
                "ad_id": r["ad_id"] or r["ad_name"] or r["campaign_name_raw"],
                "ad_name": r["ad_name"] or r["campaign_name_raw"],
                "country_code": r["country_code"],
                "delivery_status": r["delivery_status"] or "ACTIVE",
                "budget_type": r["budget_type"] or "ABO",
                "daily_budget_usd": round(float(r["daily_budget_usd"]), 2) if r["daily_budget_usd"] is not None else None,
                "creative_media_hint": r["creative_media_hint"] or "",
                "report_start_date": r["report_start_date"],
                "report_end_date": r["report_end_date"],
                "settlement_date_pt": r["settlement_date_pt"],
                "date_range": f"{r['report_start_date']} ~ {r['report_end_date']}",
                "spend_usd": round(float(r["spend_usd"] or 0.0), 2),
                "impressions": int(r["impressions"] or 0),
                "reach": int(r["reach"] or 0),
                "frequency": round(float(r["frequency"] or 0.0), 2),
                "link_clicks": clicks,
                "cpc_usd": round(float(r["cpc_link_usd"] or 0.0), 2),
                "ctr_pct": round(float(r["ctr_link_pct"] or 0.0), 2),
                "hook_rate_pct": round(float(r["hook_rate_pct"]), 2) if r["hook_rate_pct"] is not None else None,
                "post_engagements": int(r["post_engagements"] or 0),
                "landing_page_views": None if is_legacy_no_probe else lpv_int,
                "click_to_visit_pct": None if is_legacy_no_probe else (round(lpv_int * 100.0 / clicks, 1) if clicks > 0 else 0.0),
                "adds_to_cart": int(r["adds_to_cart"] or 0),
                "checkouts_initiated": int(r["checkouts_initiated"] or 0),
                "adds_of_payment_info": pay_info_cnt,
                "payment_to_purchase_pct": p2p_pct,
                "fb_purchases": fb_pur_cnt,
            }
        )
    return out


def build_cited_orders(
    con: sqlite3.Connection,
    *,
    viewer_role: str = "BUYER",
    site_ids: list[str] | None = None,
    global_cr_ids: list[str] | None = None,
    user_id: str | None = None,
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
    breakeven_cpa_usd: float = 117.05,
    limit: int = 12,
) -> list[dict[str, Any]]:
    clauses = ["o.is_internal_test = 0"]
    params: list[Any] = []
    if site_ids is not None:
        if len(site_ids) == 0:
            return []
        clauses.append(f"o.site_id IN ({','.join('?' * len(site_ids))})")
        params.extend(site_ids)
    if global_cr_ids:
        clauses.append(f"o.attributed_cr_id IN ({','.join('?' * len(global_cr_ids))})")
        params.extend(global_cr_ids)
    if user_id:
        clauses.append("o.user_id_at_time = ?")
        params.append(user_id)
    if start_date_pt:
        clauses.append("COALESCE(o.settlement_date_pt, substr(o.created_at_gmt, 1, 10)) >= ?")
        params.append(start_date_pt)
    if end_date_pt:
        clauses.append("COALESCE(o.settlement_date_pt, substr(o.created_at_gmt, 1, 10)) <= ?")
        params.append(end_date_pt)

    rows = con.execute(
        f"""
        SELECT o.order_id, o.order_source, o.site_id, o.attributed_cr_id, o.attribution_method,
               COALESCE(o.attribution_mode, 'BOUND_VERIFIED') AS attribution_mode,
               COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) AS site_status,
               o.country_code, o.payment_status, o.payment_channel, o.items_json, o.gross_paid_usd,
               o.snapshot_fx_rate, o.cogs_basis_key_used, COALESCE(o.snapshot_cogs_usd, o.cogs_100box_usd) AS snap_cogs,
               o.shipping_cost_usd, o.acct_net_profit_usd, o.settlement_date_pt, o.created_at_gmt
        FROM unified_orders o
        LEFT JOIN sites s ON s.site_id = o.site_id
        WHERE {' AND '.join(clauses)}
        ORDER BY o.created_at_gmt DESC
        LIMIT ?
        """,
        [*params, limit],
    ).fetchall()

    is_admin = str(viewer_role or "").upper() == "ADMIN"
    out: list[dict[str, Any]] = []
    for r in rows:
        items = []
        try:
            items = json.loads(r["items_json"] or "[]")
        except ValueError:
            items = []
        box_qty = sum(int(float(it.get("qty") or 1)) for it in items)
        sku_list = [f"{it.get('sku')}×{int(float(it.get('qty') or 1))}" for it in items if it.get("sku")]
        gross = round(float(r["gross_paid_usd"] or 0.0), 2)
        site_st = normalize_site_status(r["site_status"])
        attr_mode = normalize_attribution_mode(r["attribution_mode"])
        rec: dict[str, Any] = {
            "order_id": r["order_id"],
            "order_source": r["order_source"],
            "site_id": r["site_id"],
            "site_status": site_st,
            "is_operable": is_site_operable(site_st),
            "attribution_mode": attr_mode,
            "global_cr_id": r["attributed_cr_id"],
            "attribution_method": r["attribution_method"],
            "country_code": r["country_code"],
            "payment_status": r["payment_status"],
            "payment_channel": r["payment_channel"],
            "skus_summary": ", ".join(sku_list) or "研究套装",
            "box_qty": box_qty,
            "gross_paid_usd": gross,
            "settlement_date_pt": r["settlement_date_pt"] or str(r["created_at_gmt"])[:10],
            "created_at_gmt": r["created_at_gmt"],
            "above_breakeven_order_size": gross >= breakeven_cpa_usd * 2.5,
        }
        if is_admin:
            rec["cogs_basis_key_used"] = r["cogs_basis_key_used"] or "cost_100box_cny"
            rec["snapshot_cogs_usd"] = round(float(r["snap_cogs"] or 0.0), 2)
            rec["shipping_cost_usd"] = round(float(r["shipping_cost_usd"] or 0.0), 2)
            rec["acct_net_profit_usd"] = round(float(r["acct_net_profit_usd"] or 0.0), 2)
        out.append(rec)
    return out


def build_cited_visitors(
    con: sqlite3.Connection,
    *,
    site_ids: list[str] | None = None,
    global_cr_ids: list[str] | None = None,
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []
    if site_ids is not None:
        if len(site_ids) == 0:
            return {
                "total_n": 0,
                "flagship_device_pct": 0.0,
                "residential_network_pct": 0.0,
                "deep_browse_pct": 0.0,
                "note_cn": "暂无关联访客画像记录",
            }
        clauses.append(f"site_id IN ({','.join('?' * len(site_ids))})")
        params.extend(site_ids)
    if global_cr_ids:
        clauses.append(f"global_cr_id IN ({','.join('?' * len(global_cr_ids))})")
        params.extend(global_cr_ids)
    if start_date_pt:
        clauses.append("COALESCE(settlement_date_pt, substr(visited_at_gmt, 1, 10)) >= ?")
        params.append(start_date_pt)
    if end_date_pt:
        clauses.append("COALESCE(settlement_date_pt, substr(visited_at_gmt, 1, 10)) <= ?")
        params.append(end_date_pt)

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    row = con.execute(
        f"""
        SELECT COUNT(*) AS n,
               SUM(CASE WHEN device_tier_inferred = 'TIER_1_FLAGSHIP' THEN 1 ELSE 0 END) AS flagship_n,
               SUM(CASE WHEN LOWER(COALESCE(ip_type,'isp')) NOT IN ('hosting','datacenter','机房') THEN 1 ELSE 0 END) AS res_n,
               SUM(CASE WHEN COALESCE(page_views_count,1) >= 3 OR funnel_stage IN ('Cart','Checkout','Paid') THEN 1 ELSE 0 END) AS deep_n
        FROM visitor_profiles_14d
        {where_sql}
        """,
        params,
    ).fetchone()
    n = int(row["n"] or 0) if row else 0
    if n == 0:
        return {
            "total_n": 0,
            "flagship_device_pct": 0.0,
            "residential_network_pct": 0.0,
            "deep_browse_pct": 0.0,
            "note_cn": "暂无关联访客画像记录",
        }
    flag_pct = round(int(row["flagship_n"] or 0) * 100.0 / n, 1)
    res_pct = round(int(row["res_n"] or 0) * 100.0 / n, 1)
    deep_pct = round(int(row["deep_n"] or 0) * 100.0 / n, 1)
    return {
        "total_n": n,
        "flagship_device_pct": flag_pct,
        "residential_network_pct": res_pct,
        "deep_browse_pct": deep_pct,
        "note_cn": f"共 {n} 次进站会话：高端旗舰机型占 {flag_pct}%，真实住宅/移动网络占 {res_pct}%，多页深度浏览占 {deep_pct}%",
    }


def build_cited_wa_inquiries(
    con: sqlite3.Connection,
    *,
    site_ids: list[str] | None = None,
    global_cr_ids: list[str] | None = None,
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    clauses = ["is_qualified_wholesale = 1"]
    params: list[Any] = []
    if site_ids is not None:
        if len(site_ids) == 0:
            return []
        clauses.append(f"site_id IN ({','.join('?' * len(site_ids))})")
        params.extend(site_ids)
    if global_cr_ids:
        clauses.append(f"global_cr_id IN ({','.join('?' * len(global_cr_ids))})")
        params.extend(global_cr_ids)
    if start_date_pt:
        clauses.append("COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) >= ?")
        params.append(start_date_pt)
    if end_date_pt:
        clauses.append("COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) <= ?")
        params.append(end_date_pt)

    rows = con.execute(
        f"""
        SELECT inquiry_id, site_id, global_cr_id, country_code,
               COALESCE(qualified_leads_cnt, 1) AS qualified_leads_cnt,
               estimated_order_usd, customer_tag, note_text, settlement_date_pt, created_at_gmt
        FROM whatsapp_inquiries_ledger
        WHERE {' AND '.join(clauses)}
        ORDER BY created_at_gmt DESC
        LIMIT ?
        """,
        [*params, limit],
    ).fetchall()
    return [
        {
            "inquiry_id": r["inquiry_id"],
            "site_id": r["site_id"],
            "global_cr_id": r["global_cr_id"],
            "country_code": r["country_code"],
            "qualified_leads_cnt": int(r["qualified_leads_cnt"] or 1),
            "estimated_order_usd": round(float(r["estimated_order_usd"] or 0.0), 2),
            "customer_tag": r["customer_tag"] or "批发向询盘",
            "note_text": r["note_text"] or "",
            "settlement_date_pt": r["settlement_date_pt"] or str(r["created_at_gmt"] or "")[:10],
            "created_at_gmt": r["created_at_gmt"],
        }
        for r in rows
    ]


def make_evidence_trace(
    *,
    summary_reason_cn: str,
    formula_breakdown: list[dict[str, Any]] | None = None,
    cited_ads: list[dict[str, Any]] | None = None,
    cited_orders: list[dict[str, Any]] | None = None,
    cited_visitors: dict[str, Any] | None = None,
    cited_wa_inquiries: list[dict[str, Any]] | None = None,
    cited_benchmarks: list[dict[str, Any]] | None = None,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    trace = {
        "summary_reason_cn": summary_reason_cn,
        "formula_breakdown": list(formula_breakdown or []),
        "cited_ads": list(cited_ads or []),
        "cited_orders": list(cited_orders or []),
        "cited_visitors": cited_visitors or {"total_n": 0, "flagship_device_pct": 0.0, "residential_network_pct": 0.0, "deep_browse_pct": 0.0},
        "cited_wa_inquiries": list(cited_wa_inquiries or []),
        "cited_benchmarks": list(cited_benchmarks or []),
    }
    return scrub_evidence_for_role(trace, viewer_role)


def scrub_evidence_for_role(trace: dict[str, Any], viewer_role: str = "BUYER") -> dict[str, Any]:
    """Ensure BUYER role NEVER receives confidential COGS unit cost or PII inside cited_orders."""
    if str(viewer_role or "").upper() == "ADMIN":
        return trace
    cleaned = dict(trace)
    safe_orders = []
    for o in cleaned.get("cited_orders") or []:
        if isinstance(o, dict):
            safe_orders.append({k: v for k, v in o.items() if k not in SENSITIVE_ORDER_FIELDS})
    cleaned["cited_orders"] = safe_orders
    return cleaned
