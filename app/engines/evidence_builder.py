"""Global Traceable Evidence Layer (`app/engines/evidence_builder.py`).
Every metric, campaign recommendation, creative score, SKU demand score, competitor formula lift,
AI review answer, periodic report, and buyer growth evaluation returns a structured `evidence_trace`
with strict RBAC scrubbing (buyers NEVER see confidential factory unit COGS).
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from ..config.dynamic_registry import (
    is_asset_operable,
    is_site_operable,
    normalize_account_status,
    normalize_attribution_mode,
    normalize_site_status,
)
from ..utils.tz_clock import expand_store_daily_end_date, is_legacy_plus8_timezone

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
                "click_to_visit_pct": None if is_legacy_no_probe else (min(100.0, round(lpv_int * 100.0 / clicks, 1)) if clicks > 0 else 0.0),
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


def _dist_share(dist: dict[str, Any] | None, positive_tokens: tuple[str, ...]) -> tuple[float, float]:
    """Return `(matched_weight, total_weight)` from a 15-dim profile distribution dict."""
    if not isinstance(dist, dict) or not dist:
        return 0.0, 0.0
    pos = 0.0
    tot = 0.0
    for k, v in dist.items():
        try:
            w = max(0.0, float(v or 0.0))
        except (TypeError, ValueError):
            continue
        tot += w
        kl = str(k or "").lower()
        if any(tok in kl for tok in positive_tokens):
            pos += w
    return pos, tot


def _merge_dist_counts(target: dict[str, float], src: dict[str, Any] | None, weight_scale: float = 1.0) -> None:
    if not isinstance(src, dict):
        return
    for k, v in src.items():
        lbl = str(k or "").strip()
        if not lbl:
            continue
        try:
            fv = max(0.0, float(v or 0.0))
        except (TypeError, ValueError):
            continue
        if fv <= 0:
            continue
        target[lbl] = round(target.get(lbl, 0.0) + fv * weight_scale, 3)


def _top_dist_items(dist: dict[str, float], limit: int = 4) -> list[dict[str, Any]]:
    tot = sum(dist.values())
    if tot <= 0:
        return []
    ranked = sorted(dist.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
    return [{"label": k, "weight": round(v, 2), "share_pct": round(v * 100.0 / tot, 1)} for k, v in ranked]


def _detect_tier_c_tech_alerts(slice_funnels: dict[str, list[dict[str, Any]]] | None) -> list[dict[str, Any]]:
    """Detect C-tier frontend/WebView compatibility drop-offs ONLY for tech alerts (NEVER for creative scoring)."""
    if not isinstance(slice_funnels, dict):
        return []
    alerts: list[dict[str, Any]] = []
    for dim_key, label_cn in (("browser", "浏览器/WebView"), ("model", "机型"), ("os_version", "系统版本"), ("screen", "屏幕分辨率")):
        items = slice_funnels.get(dim_key)
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            vis = int(it.get("visitors") or 0)
            carted = int(it.get("carted") or 0)
            chk = int(it.get("checkout") or 0)
            paid = int(it["orders"]) if it.get("orders") is not None else int(it.get("paid") or 0)
            # Flag only meaningful C-tier technical failure patterns (e.g. >=15 clicks/carted with 0 checkout or >=8 checkouts with 0 paid)
            if carted >= 8 and chk == 0:
                alerts.append(
                    {
                        "tier": "C_TECH_ONLY",
                        "dimension": dim_key,
                        "value": str(it.get("label") or it.get("value") or "-"),
                        "severity": "HIGH",
                        "message_cn": f"【C级前端兼容预警】{label_cn}「{it.get('label') or it.get('value')}」已有 {carted} 次加购但 0 次进入结账，请排查页面按钮/WebView 兼容（严禁扣减素材分）",
                    }
                )
            elif chk >= 6 and paid == 0 and vis >= 12:
                alerts.append(
                    {
                        "tier": "C_TECH_ONLY",
                        "dimension": dim_key,
                        "value": str(it.get("label") or it.get("value") or "-"),
                        "severity": "MEDIUM",
                        "message_cn": f"【C级支付兼容预警】{label_cn}「{it.get('label') or it.get('value')}」有 {chk} 次发起结账但 0 笔实付，请排查移动端收银台弹窗兼容（严禁扣减素材分）",
                    }
                )
    return alerts[:5]


def _empty_cited_visitors(note_cn: str = "暂无关联访客画像记录") -> dict[str, Any]:
    return {
        "total_n": 0,
        "valid_n": 0,
        "source_mode": "EMPTY",
        "flagship_device_pct": 0.0,
        "residential_network_pct": 0.0,
        "deep_browse_pct": 0.0,
        "tier_s": {"clean_visit_ratio_pct": 0.0, "residential_network_pct": 0.0, "bot_filtered_n": 0, "cloak_sentinel_ok": True},
        "tier_a": {
            "flagship_device_pct": 0.0,
            "deep_browse_pct": 0.0,
            "b2b_persona_score": None,
            "intent_high": 0,
            "intent_mid": 0,
            "intent_low": 0,
            "intent_invalid": 0,
        },
        "tier_b": {"top_regions": [], "top_languages": []},
        "tier_c_tech_alerts": [],
        "store_funnel": {"visitors": 0, "valid_visitors": 0, "add_to_cart": 0, "checkout": 0, "cashier": 0, "orders": 0},
        "selection_bias_note_cn": "口径提示：独立站访客画像仅观测点击进站用户（Click=1），用于判断素材引流客群质量与前端兼容，不直接等同于 Meta 全量曝光人群。",
        "note_cn": note_cn,
    }


def build_cited_visitors(
    con: sqlite3.Connection,
    *,
    site_ids: list[str] | None = None,
    global_cr_ids: list[str] | None = None,
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
) -> dict[str, Any]:
    """Dual-source 14/15-D visitor profiler with strict S/A/B/C tiering (`Ad Brain.pdf` P17–P18):
    1) Primary: session-level `visitor_profiles_14d`;
    2) Seamless fallback/fusion: WordPress `peptide-core /pull` aggregated 15-dim profiles & funnel truth on `creatives_vault`.
    """
    if site_ids is not None and len(site_ids) == 0:
        return _empty_cited_visitors()

    # ---- Source 1: Session-level `visitor_profiles_14d` ----
    clauses: list[str] = []
    params: list[Any] = []
    if site_ids is not None:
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
               SUM(CASE WHEN COALESCE(is_bot_or_datacenter, 0) = 0
                         AND LOWER(COALESCE(ip_type,'isp')) NOT IN ('hosting','datacenter','proxy','vpn','bot','机房')
                        THEN 1 ELSE 0 END) AS res_n,
               SUM(CASE WHEN device_tier_inferred = 'TIER_1_FLAGSHIP' THEN 1 ELSE 0 END) AS flagship_n,
               SUM(CASE WHEN COALESCE(page_views_count,1) >= 3 OR funnel_stage IN ('Cart','Checkout','Paid') THEN 1 ELSE 0 END) AS deep_n,
               SUM(CASE WHEN funnel_stage = 'Cart' THEN 1 ELSE 0 END) AS cart_n,
               SUM(CASE WHEN funnel_stage = 'Checkout' THEN 1 ELSE 0 END) AS chk_n,
               SUM(CASE WHEN funnel_stage = 'Paid' THEN 1 ELSE 0 END) AS paid_n
        FROM visitor_profiles_14d
        {where_sql}
        """,
        params,
    ).fetchone()
    sess_n = int(row["n"] or 0) if row else 0

    if sess_n > 0:
        res_n = int(row["res_n"] or 0)
        flag_n = int(row["flagship_n"] or 0)
        deep_n = int(row["deep_n"] or 0)
        flag_pct = round(flag_n * 100.0 / sess_n, 1)
        res_pct = round(res_n * 100.0 / sess_n, 1)
        deep_pct = round(deep_n * 100.0 / sess_n, 1)

        # B-tier region & language distribution (weekly/site calibration ONLY, not creative win-rate)
        reg_rows = con.execute(
            f"SELECT COALESCE(NULLIF(region_state,''), country_code, 'Unknown') AS k, COUNT(*) AS c FROM visitor_profiles_14d {where_sql} GROUP BY k ORDER BY c DESC LIMIT 4",
            params,
        ).fetchall()
        lang_rows = con.execute(
            f"SELECT COALESCE(NULLIF(browser_lang,''), 'en-US') AS k, COUNT(*) AS c FROM visitor_profiles_14d {where_sql} GROUP BY k ORDER BY c DESC LIMIT 4",
            params,
        ).fetchall()
        b2b_score = round(min(100.0, flag_pct * 0.55 + deep_pct * 0.45), 1)

        return {
            "total_n": sess_n,
            "valid_n": res_n,
            "source_mode": "SESSION_14D",
            "flagship_device_pct": flag_pct,
            "residential_network_pct": res_pct,
            "deep_browse_pct": deep_pct,
            "tier_s": {
                "clean_visit_ratio_pct": res_pct,
                "residential_network_pct": res_pct,
                "bot_filtered_n": max(0, sess_n - res_n),
                "cloak_sentinel_ok": res_pct >= 75.0,
            },
            "tier_a": {
                "flagship_device_pct": flag_pct,
                "deep_browse_pct": deep_pct,
                "b2b_persona_score": b2b_score,
                "intent_high": int(row["chk_n"] or 0) + int(row["paid_n"] or 0),
                "intent_mid": int(row["cart_n"] or 0),
                "intent_low": max(0, res_n - int(row["cart_n"] or 0) - int(row["chk_n"] or 0) - int(row["paid_n"] or 0)),
                "intent_invalid": max(0, sess_n - res_n),
            },
            "tier_b": {
                "top_regions": [{"label": str(r["k"]), "weight": int(r["c"]), "share_pct": round(int(r["c"]) * 100.0 / sess_n, 1)} for r in reg_rows],
                "top_languages": [{"label": str(r["k"]), "weight": int(r["c"]), "share_pct": round(int(r["c"]) * 100.0 / sess_n, 1)} for r in lang_rows],
            },
            "tier_c_tech_alerts": [],
            "store_funnel": {
                "visitors": sess_n,
                "valid_visitors": res_n,
                "add_to_cart": int(row["cart_n"] or 0),
                "checkout": int(row["chk_n"] or 0),
                "cashier": int(row["chk_n"] or 0),
                "orders": int(row["paid_n"] or 0),
            },
            "selection_bias_note_cn": "口径提示：独立站访客画像仅观测点击进站用户（Click=1），用于判断素材引流客群质量与前端兼容，不直接等同于 Meta 全量曝光人群。",
            "note_cn": f"共 {sess_n} 次进站会话（有效住宅/移动 {res_pct}%）：高端旗舰机型占 {flag_pct}%，多页/加购深度浏览占 {deep_pct}%",
        }

    # ---- Source 2: WordPress `peptide-core /pull` aggregated 15-dim profiles & funnel truth on `creatives_vault` ----
    cv_clauses = ["(COALESCE(cv.store_visitors_cnt, 0) > 0 OR COALESCE(cv.store_valid_visitors_cnt, 0) > 0 OR (cv.store_profiles_json IS NOT NULL AND cv.store_profiles_json != '' AND cv.store_profiles_json != '{}'))"]
    cv_params: list[Any] = []
    if site_ids is not None:
        cv_clauses.append(f"cv.site_id IN ({','.join('?' * len(site_ids))})")
        cv_params.extend(site_ids)
    if global_cr_ids:
        cv_clauses.append(f"cv.global_cr_id IN ({','.join('?' * len(global_cr_ids))})")
        cv_params.extend(global_cr_ids)

    cv_rows = con.execute(
        f"""
        SELECT cv.global_cr_id, cv.store_visitors_cnt, cv.store_valid_visitors_cnt,
               cv.store_intent_high, cv.store_intent_mid, cv.store_intent_low, cv.store_intent_invalid,
               cv.store_view_content_cnt, cv.store_add_to_cart_cnt, cv.store_checkout_cnt,
               cv.store_add_address_cnt, cv.store_add_shipping_cnt, cv.store_add_payment_info_cnt,
               cv.store_cashier_cnt, cv.store_orders_cnt,
               cv.store_events_json, cv.store_profiles_json, cv.store_daily_truth_json, s.store_timezone
        FROM creatives_vault cv
        LEFT JOIN sites s ON s.site_id = cv.site_id
        WHERE {' AND '.join(cv_clauses)}
        """,
        cv_params,
    ).fetchall()

    if not cv_rows:
        return _empty_cited_visitors()

    tot_vis = 0
    tot_valid = 0
    tot_ih = 0
    tot_im = 0
    tot_il = 0
    tot_iinv = 0
    tot_vc = 0
    tot_atc = 0
    tot_chk = 0
    tot_addr = 0
    tot_ship = 0
    tot_pay = 0
    tot_cash = 0
    tot_ord = 0
    tot_events: dict[str, int] = {}

    flag_pos = 0.0
    flag_tot = 0.0
    res_pos = 0.0
    res_tot = 0.0
    region_dist: dict[str, float] = {}
    lang_dist: dict[str, float] = {}
    tier_c_alerts: list[dict[str, Any]] = []

    for r in cv_rows:
        # Optional date slice via store_daily_truth_json when date bounds are requested
        used_daily = False
        d_vis = d_val = d_ih = d_im = d_il = d_iinv = d_vc = d_atc = d_chk = d_addr = d_ship = d_pay = d_cash = d_ord = 0
        d_ev: dict[str, int] = {}
        if (start_date_pt or end_date_pt) and r["store_daily_truth_json"]:
            try:
                dmap = json.loads(r["store_daily_truth_json"])
                if isinstance(dmap, dict):
                    meta_tz = str(dmap.get("_meta_tz") or "").strip()
                    if not meta_tz:
                        for dm_probe in dmap.values():
                            if isinstance(dm_probe, dict) and dm_probe.get("_tz"):
                                meta_tz = str(dm_probe.get("_tz")).strip()
                                break
                    eff_end_store = expand_store_daily_end_date(end_date_pt, meta_tz or r["store_timezone"])
                    day_entries = [(str(d_str)[:10], dm) for d_str, dm in dmap.items() if isinstance(dm, dict)]
                    if day_entries:
                        used_daily = True
                        for d_str, dm in day_entries:
                            if start_date_pt and d_str < start_date_pt:
                                continue
                            if eff_end_store and d_str > eff_end_store:
                                continue
                            d_vis += int(dm.get("visitors") or 0)
                            d_val += int(dm.get("valid_visitors") or 0)
                            d_ih += int(dm.get("intent_high") or 0)
                            d_im += int(dm.get("intent_mid") or 0)
                            d_il += int(dm.get("intent_low") or 0)
                            d_iinv += int(dm.get("intent_invalid") or 0)
                            d_vc += int(dm.get("view_content") or 0)
                            d_atc += int(dm.get("add_to_cart") or 0)
                            d_chk += int(dm.get("checkout") or 0)
                            d_addr += int(dm.get("add_address") or 0)
                            d_ship += int(dm.get("add_shipping") or 0)
                            d_pay += int(dm.get("add_payment_info") or 0)
                            d_cash += int(dm.get("cashier") or 0)
                            d_ord += int(dm.get("orders") or 0)
                            if isinstance(dm.get("events"), dict):
                                for ek, ev_v in dm["events"].items():
                                    d_ev[ek] = d_ev.get(ek, 0) + max(0, int(ev_v or 0))
            except ValueError:
                used_daily = False

        if used_daily:
            vis, val, ih, im, il, iinv = d_vis, d_val, d_ih, d_im, d_il, d_iinv
            vc, atc, chk, addr, ship, pay, cash, ords = d_vc, d_atc, d_chk, d_addr, d_ship, d_pay, d_cash, d_ord
            ev_cur = d_ev
        else:
            vis = int(r["store_visitors_cnt"] or 0)
            val = int(r["store_valid_visitors_cnt"] or 0)
            ih = int(r["store_intent_high"] or 0)
            im = int(r["store_intent_mid"] or 0)
            il = int(r["store_intent_low"] or 0)
            iinv = int(r["store_intent_invalid"] or 0)
            vc = int(r["store_view_content_cnt"] or 0)
            atc = int(r["store_add_to_cart_cnt"] or 0)
            chk = int(r["store_checkout_cnt"] or 0)
            addr = int(r["store_add_address_cnt"] or 0)
            ship = int(r["store_add_shipping_cnt"] or 0)
            pay = int(r["store_add_payment_info_cnt"] or 0)
            cash = int(r["store_cashier_cnt"] or 0)
            ords = int(r["store_orders_cnt"] or 0)
            ev_cur = {}
            if r["store_events_json"]:
                try:
                    raw_ev = json.loads(r["store_events_json"])
                    if isinstance(raw_ev, dict):
                        ev_cur = {str(k): max(0, int(v or 0)) for k, v in raw_ev.items()}
                except ValueError:
                    ev_cur = {}

        tot_vis += max(0, vis)
        tot_valid += max(0, val if val > 0 else max(0, vis - iinv))
        tot_ih += max(0, ih)
        tot_im += max(0, im)
        tot_il += max(0, il)
        tot_iinv += max(0, iinv)
        tot_vc += max(0, vc)
        tot_atc += max(0, atc)
        tot_chk += max(0, chk)
        tot_addr += max(0, addr)
        tot_ship += max(0, ship)
        tot_pay += max(0, pay)
        tot_cash += max(0, cash)
        tot_ord += max(0, ords)
        for ek, ev_v in ev_cur.items():
            tot_events[ek] = tot_events.get(ek, 0) + max(0, int(ev_v or 0))

        if r["store_profiles_json"] and not (used_daily and vis == 0):
            try:
                prof = json.loads(r["store_profiles_json"])
            except ValueError:
                prof = {}
            if isinstance(prof, dict):
                w_scale = float(max(1, vis)) if vis > 0 else 1.0
                # Flagship share from `tier` or fallback `os`/`device`
                fp, ft = _dist_share(prof.get("tier"), ("flagship", "tier_1", "high", "高端", "旗舰"))
                if ft <= 0:
                    fp, ft = _dist_share(prof.get("os"), ("ios", "macos", "iphone", "ipad"))
                if ft > 0:
                    flag_pos += (fp / ft) * w_scale
                    flag_tot += w_scale

                # Residential/mobile IP share from `ip_type`
                rp_bad, rt = _dist_share(prof.get("ip_type"), ("hosting", "datacenter", "proxy", "vpn", "bot", "机房"))
                if rt > 0:
                    res_pos += (max(0.0, rt - rp_bad) / rt) * w_scale
                    res_tot += w_scale

                _merge_dist_counts(region_dist, prof.get("region"), 1.0)
                _merge_dist_counts(lang_dist, prof.get("language"), 1.0)
                tier_c_alerts.extend(_detect_tier_c_tech_alerts(prof.get("slice_funnels")))

    eff_n = max(tot_vis, tot_valid)
    if eff_n <= 0:
        return _empty_cited_visitors()

    clean_ratio = round(min(100.0, tot_valid * 100.0 / eff_n), 1)
    res_pct = round(res_pos * 100.0 / res_tot, 1) if res_tot > 0 else clean_ratio
    flag_pct = round(flag_pos * 100.0 / flag_tot, 1) if flag_tot > 0 else 0.0
    deep_cnt = tot_ih + tot_im if (tot_ih + tot_im) > 0 else (tot_atc + tot_chk + tot_ord)
    deep_pct = round(min(100.0, deep_cnt * 100.0 / max(1, tot_valid or eff_n)), 1)
    b2b_score = round(min(100.0, (flag_pct * 0.45 if flag_tot > 0 else 30.0) + deep_pct * 0.55), 1)

    return {
        "total_n": eff_n,
        "valid_n": tot_valid,
        "source_mode": "STORE_BRIDGE_15D",
        "flagship_device_pct": flag_pct,
        "residential_network_pct": res_pct,
        "deep_browse_pct": deep_pct,
        "tier_s": {
            "clean_visit_ratio_pct": clean_ratio,
            "residential_network_pct": res_pct,
            "bot_filtered_n": max(0, eff_n - tot_valid),
            "cloak_sentinel_ok": clean_ratio >= 75.0,
        },
        "tier_a": {
            "flagship_device_pct": flag_pct,
            "deep_browse_pct": deep_pct,
            "b2b_persona_score": b2b_score,
            "intent_high": tot_ih,
            "intent_mid": tot_im,
            "intent_low": tot_il,
            "intent_invalid": tot_iinv,
        },
        "tier_b": {
            "top_regions": _top_dist_items(region_dist, limit=4),
            "top_languages": _top_dist_items(lang_dist, limit=4),
        },
        "tier_c_tech_alerts": tier_c_alerts[:5],
        "store_funnel": {
            "visitors": tot_vis,
            "valid_visitors": tot_valid,
            "view_content": tot_vc,
            "add_to_cart": tot_atc,
            "checkout": tot_chk,
            "add_address": tot_addr,
            "add_shipping": tot_ship,
            "add_payment_info": tot_pay,
            "cashier": tot_cash,
            "orders": tot_ord,
            "events": tot_events,
        },
        "selection_bias_note_cn": "口径提示：独立站 15 维访客画像仅观测点击进站用户（Click=1），用于判断素材引流客群质量与前端兼容，不直接等同于 Meta 全量曝光人群。",
        "note_cn": (
            f"独立站双桥实测 {eff_n} 次进站（有效访客 {tot_valid}，洁净度 {clean_ratio}%）："
            f"高端旗舰设备占 {flag_pct}%，中高意向/深度浏览占 {deep_pct}%"
            f"（看品 {tot_vc} / 加购 {tot_atc} / 结账 {tot_chk} / 填地址 {tot_addr} / 选支付 {tot_pay} / 收银台 {tot_cash} / 实付 {tot_ord}）"
        ),
    }


def resolve_creative_visitor_stats(
    con: sqlite3.Connection,
    *,
    site_ids: list[str] | None = None,
    cr_ids: list[str] | None = None,
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Unified 14/15-D visitor quality resolver across `visitor_profiles_14d` AND WP Bridge `creatives_vault.store_profiles_json`.

    Returns `{global_cr_id: {visitors_n, valid_visitors_n, flagship_ios_pct, residential_isp_pct, deep_browse_pct,
    mobile_share_pct, cart_or_deeper_n, checkout_stage_n, source_mode}}` plus `"__SITE_TOTAL__"` aggregate.
    """
    out: dict[str, dict[str, Any]] = {}
    if site_ids is not None and not site_ids:
        return out

    # 1. Session-level `visitor_profiles_14d` (used when session events exist)
    v_clauses: list[str] = ["1=1"]
    v_params: list[Any] = []
    if site_ids:
        v_clauses.append(f"site_id IN ({','.join('?' * len(site_ids))})")
        v_params.extend(site_ids)
    if start_date_pt:
        v_clauses.append("COALESCE(settlement_date_pt, substr(visited_at_gmt, 1, 10)) >= ?")
        v_params.append(start_date_pt)
    if end_date_pt:
        v_clauses.append("COALESCE(settlement_date_pt, substr(visited_at_gmt, 1, 10)) <= ?")
        v_params.append(end_date_pt)

    v_rows = con.execute(
        f"""
        SELECT global_cr_id, site_id, device_tier_inferred, device_type, os_name, ip_type,
               page_views_count, funnel_stage, is_bot_or_datacenter
        FROM visitor_profiles_14d
        WHERE {' AND '.join(v_clauses)}
        """,
        v_params,
    ).fetchall()

    v_buckets: dict[str, list[sqlite3.Row]] = {}
    for r in v_rows:
        cid = r["global_cr_id"] or f"SITE_{r['site_id']}"
        v_buckets.setdefault(cid, []).append(r)

    tot_n_all = 0
    tot_valid_all = 0
    tot_flag_w = 0.0
    tot_res_w = 0.0
    tot_deep_w = 0.0
    tot_mob_w = 0.0
    tot_cart_all = 0
    tot_chk_all = 0

    for cid, items in v_buckets.items():
        if cr_ids and not cid.startswith("SITE_") and cid not in cr_ids:
            continue
        n = len(items)
        if n <= 0:
            continue
        bots = sum(1 for x in items if int(x["is_bot_or_datacenter"] or 0) == 1)
        valid_n = max(0, n - bots)
        flag = sum(1 for x in items if str(x["device_tier_inferred"] or "").upper() == "TIER_1_FLAGSHIP")
        resi = sum(1 for x in items if str(x["ip_type"] or "isp").lower() not in ("hosting", "datacenter", "proxy", "vpn", "bot", "机房", "数据中心", "代理", "爬虫"))
        deep = sum(
            1
            for x in items
            if int(x["page_views_count"] or 1) >= 2
            or str(x["funnel_stage"] or "").upper() in ("ATC", "ADD_TO_CART", "CART", "CHECKOUT", "CASHIER", "PAID", "PURCHASE")
        )
        cart_n = sum(
            1
            for x in items
            if str(x["funnel_stage"] or "").upper() in ("ATC", "ADD_TO_CART", "CART", "CHECKOUT", "CASHIER", "PAID", "PURCHASE")
        )
        chk_n = sum(
            1 for x in items if str(x["funnel_stage"] or "").upper() in ("CHECKOUT", "CASHIER", "PAID", "PURCHASE")
        )
        mob_n = sum(
            1
            for x in items
            if "mobile" in str(x["device_type"] or "").lower()
            or str(x["os_name"] or "").lower() in ("ios", "android", "ipados")
        )
        f_pct = round(flag * 100.0 / n, 1)
        r_pct = round(resi * 100.0 / n, 1)
        d_pct = round(deep * 100.0 / n, 1)
        m_pct = round(mob_n * 100.0 / n, 1)
        out[cid] = {
            "visitors_n": n,
            "valid_visitors_n": valid_n,
            "flagship_ios_pct": f_pct,
            "residential_isp_pct": r_pct,
            "deep_browse_pct": d_pct,
            "mobile_share_pct": m_pct,
            "cart_or_deeper_n": cart_n,
            "checkout_stage_n": chk_n,
            "source_mode": "VISITOR_14D",
        }
        tot_n_all += n
        tot_valid_all += valid_n
        tot_flag_w += f_pct * n
        tot_res_w += r_pct * n
        tot_deep_w += d_pct * n
        tot_mob_w += m_pct * n
        tot_cart_all += cart_n
        tot_chk_all += chk_n

    # 2. WP Bridge `creatives_vault.store_profiles_json` (live production truth source!)
    cv_clauses = [
        "(COALESCE(cv.store_visitors_cnt, 0) > 0 OR COALESCE(cv.store_valid_visitors_cnt, 0) > 0 OR (cv.store_profiles_json IS NOT NULL AND cv.store_profiles_json NOT IN ('', '{}')))"
    ]
    cv_params: list[Any] = []
    if site_ids:
        cv_clauses.append(f"cv.site_id IN ({','.join('?' * len(site_ids))})")
        cv_params.extend(site_ids)
    if cr_ids:
        cv_clauses.append(f"cv.global_cr_id IN ({','.join('?' * len(cr_ids))})")
        cv_params.extend(cr_ids)

    cv_rows = con.execute(
        f"""
        SELECT cv.global_cr_id, cv.site_id, cv.store_visitors_cnt, cv.store_valid_visitors_cnt,
               cv.store_intent_high, cv.store_intent_mid, cv.store_add_to_cart_cnt,
               cv.store_checkout_cnt, cv.store_orders_cnt, cv.store_profiles_json,
               cv.store_daily_truth_json, s.store_timezone
        FROM creatives_vault cv
        LEFT JOIN sites s ON s.site_id = cv.site_id
        WHERE {' AND '.join(cv_clauses)}
        """,
        cv_params,
    ).fetchall()

    for r in cv_rows:
        cid = str(r["global_cr_id"])
        if cid in out and out[cid]["visitors_n"] > 0:
            continue
        vis = int(r["store_visitors_cnt"] or 0)
        val = int(r["store_valid_visitors_cnt"] or 0)
        ih = int(r["store_intent_high"] or 0)
        im = int(r["store_intent_mid"] or 0)
        atc = int(r["store_add_to_cart_cnt"] or 0)
        chk = int(r["store_checkout_cnt"] or 0)
        ords = int(r["store_orders_cnt"] or 0)

        if (start_date_pt or end_date_pt) and r["store_daily_truth_json"]:
            try:
                d_map = json.loads(r["store_daily_truth_json"])
            except ValueError:
                d_map = {}
            if isinstance(d_map, dict) and d_map:
                eff_end = expand_store_daily_end_date(end_date_pt, r["store_timezone"])
                d_vis = d_val = d_ih = d_im = d_atc = d_chk = d_ord = 0
                matched_any = False
                has_valid_day_buckets = False
                for dk, dm in d_map.items():
                    if dk == "_meta_tz" or not isinstance(dm, dict):
                        continue
                    has_valid_day_buckets = True
                    d_norm = str(dk)[:10]
                    if start_date_pt and d_norm < start_date_pt:
                        continue
                    if eff_end and d_norm > eff_end:
                        continue
                    matched_any = True
                    d_vis += max(0, int(dm.get("visitors") or 0))
                    d_val += max(0, int(dm.get("valid_visitors") or 0))
                    d_ih += max(0, int(dm.get("intent_high") or 0))
                    d_im += max(0, int(dm.get("intent_mid") or 0))
                    d_atc += max(0, int(dm.get("add_to_cart") or 0))
                    d_chk += max(0, int(dm.get("checkout") or 0))
                    d_ord += max(0, int(dm.get("orders") or 0))
                if matched_any or has_valid_day_buckets:
                    vis, val, ih, im, atc, chk, ords = d_vis, d_val, d_ih, d_im, d_atc, d_chk, d_ord

        prof: dict[str, Any] = {}
        if r["store_profiles_json"]:
            try:
                loaded_p = json.loads(r["store_profiles_json"])
                if isinstance(loaded_p, dict):
                    prof = loaded_p
            except ValueError:
                prof = {}

        eff_n = max(vis, val)
        if eff_n <= 0 and prof and not (start_date_pt or end_date_pt):
            # Infer visitor total from OS/device map only on all-time queries (never leak lifetime totals into zero-visit date windows)
            for dim_k in ("os", "device", "country"):
                if isinstance(prof.get(dim_k), dict):
                    eff_n = max(eff_n, int(round(sum(float(v or 0) for v in prof[dim_k].values()))))
        if eff_n <= 0:
            continue

        fp, ft = _dist_share(prof.get("tier"), ("flagship", "tier_1", "high", "高端", "旗舰"))
        if ft <= 0:
            fp, ft = _dist_share(prof.get("os"), ("ios", "macos", "iphone", "ipad"))
        flag_pct = round(fp * 100.0 / ft, 1) if ft > 0 else 0.0

        rp_bad, rt = _dist_share(prof.get("ip_type"), ("hosting", "datacenter", "proxy", "vpn", "bot", "机房", "数据中心", "代理", "爬虫"))
        clean_ratio = round(min(100.0, (val or eff_n) * 100.0 / eff_n), 1)
        res_pct = round(max(0.0, rt - rp_bad) * 100.0 / rt, 1) if rt > 0 else clean_ratio

        mp, mt = _dist_share(prof.get("device"), ("mobile", "phone", "tablet", "手机", "移动", "平板"))
        if mt <= 0:
            mp, mt = _dist_share(prof.get("os"), ("ios", "android", "ipados"))
        mob_pct = round(mp * 100.0 / mt, 1) if mt > 0 else 0.0

        deep_cnt = (ih + im) if (ih + im) > 0 else (atc + chk + ords)
        deep_pct = round(min(100.0, deep_cnt * 100.0 / max(1, val or eff_n)), 1)
        cart_n = max(atc, chk, ords)
        chk_n = max(chk, ords)

        out[cid] = {
            "visitors_n": eff_n,
            "valid_visitors_n": val or eff_n,
            "flagship_ios_pct": flag_pct,
            "residential_isp_pct": res_pct,
            "deep_browse_pct": deep_pct,
            "mobile_share_pct": mob_pct,
            "cart_or_deeper_n": cart_n,
            "checkout_stage_n": chk_n,
            "source_mode": "STORE_BRIDGE_15D",
        }
        tot_n_all += eff_n
        tot_valid_all += (val or eff_n)
        tot_flag_w += flag_pct * eff_n
        tot_res_w += res_pct * eff_n
        tot_deep_w += deep_pct * eff_n
        tot_mob_w += mob_pct * eff_n
        tot_cart_all += cart_n
        tot_chk_all += chk_n

    if tot_n_all > 0:
        out["__SITE_TOTAL__"] = {
            "visitors_n": tot_n_all,
            "valid_visitors_n": tot_valid_all,
            "flagship_ios_pct": round(tot_flag_w / tot_n_all, 1),
            "residential_isp_pct": round(tot_res_w / tot_n_all, 1),
            "deep_browse_pct": round(tot_deep_w / tot_n_all, 1),
            "mobile_share_pct": round(tot_mob_w / tot_n_all, 1),
            "cart_or_deeper_n": tot_cart_all,
            "checkout_stage_n": tot_chk_all,
            "source_mode": "UNIFIED_BRIDGE_15D",
        }
    return out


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


def is_gateway_hard_failure_row(row: dict[str, Any]) -> bool:
    """Return True if an `UNPAID_CHECKOUT` order reflects an explicit payment gateway decline/failure."""
    p_norm = str(row.get("payment_status_norm") or "").strip().upper()
    last_st = str(row.get("last_attempt_state") or "").strip().lower()
    fail_r = str(row.get("failure_reason") or "").strip().lower()
    err_c = str(row.get("gateway_error_code") or "").strip()
    if p_norm == "FAILED" or last_st in ("failed", "declined", "error", "rejected"):
        return True
    if any(tok in fail_r for tok in ("fail", "declin", "reject", "gateway", "insufficient", "do_not_honor", "fraud", "risk")):
        return True
    if err_c:
        return True
    return False


_is_gateway_hard_failure_row = is_gateway_hard_failure_row


def _sanitize_gateway_error_code(raw_code: str | None, raw_reason: str | None) -> str:
    c = str(raw_code or "").strip()
    if c:
        return re.sub(r"[^A-Za-z0-9_.\-/: ]+", "", c)[:48] or "gateway_declined"
    r = str(raw_reason or "").strip()
    if r:
        return re.sub(r"[^A-Za-z0-9_.\-/: ]+", "", r)[:48] or "gateway_reported_failure"
    return "gateway_attempt_failed"


def build_unpaid_three_bucket_radar(
    con: sqlite3.Connection,
    *,
    site_ids: list[str] | None = None,
    lookback_days: int = 7,
    include_financials: bool = True,
) -> dict[str, Any]:
    """P3-3 Zero-PII 3-Bucket Checkout Loss Radar + Site-Level 48h Gateway Outage Shield.

    Strictly zero customer PII (never reads customer name, email, phone, or hash):
    - Bucket 1 (`address_step_drop`): initiated checkout minus address-filled sessions from WP Bridge funnel snapshot;
    - Bucket 2 (`created_abandoned`): `UNPAID_CHECKOUT` orders stuck at `created` (never submitted card / abandoned);
    - Bucket 3 (`gateway_hard_declined`): `FAILED` / `last_attempt_state='failed'` / `gateway_reported_failure`
      with sanitized `gateway_error_code` breakdown.
    """
    from datetime import datetime, timedelta, timezone

    if site_ids is not None and not site_ids:
        return {
            "lookback_days": lookback_days,
            "fleet_totals": {
                "paid_cnt": 0,
                "paid_usd": 0.0,
                "unpaid_cnt": 0,
                "unpaid_usd": 0.0,
                "bucket1_address_drop_cnt": 0,
                "bucket2_created_cnt": 0,
                "bucket2_created_usd": 0.0,
                "bucket3_gateway_fail_cnt": 0,
                "bucket3_gateway_fail_usd": 0.0,
                "error_codes": [],
            },
            "protected_site_ids": [],
            "sites": [],
        }

    s_clauses = ["COALESCE(is_active, 1) = 1"]
    s_params: list[Any] = []
    if site_ids is not None:
        s_clauses = [f"site_id IN ({','.join('?' * len(site_ids))})"]
        s_params.extend(site_ids)

    site_rows = con.execute(
        f"""
        SELECT site_id, site_display_name, current_brand_name, store_funnel_snapshot_json
        FROM sites
        WHERE {' AND '.join(s_clauses)}
        ORDER BY site_id
        """,
        s_params,
    ).fetchall()
    site_meta = {str(r["site_id"]): dict(r) for r in site_rows}
    eff_sids = list(site_meta.keys())
    if not eff_sids:
        return {
            "lookback_days": lookback_days,
            "fleet_totals": {
                "paid_cnt": 0,
                "paid_usd": 0.0,
                "unpaid_cnt": 0,
                "unpaid_usd": 0.0,
                "bucket1_address_drop_cnt": 0,
                "bucket2_created_cnt": 0,
                "bucket2_created_usd": 0.0,
                "bucket3_gateway_fail_cnt": 0,
                "bucket3_gateway_fail_usd": 0.0,
                "error_codes": [],
            },
            "protected_site_ids": [],
            "sites": [],
        }

    # Query non-test PAID & UNPAID_CHECKOUT website orders (strictly zero PII columns!)
    ph = ",".join("?" * len(eff_sids))
    ord_rows = con.execute(
        f"""
        SELECT site_id, payment_status, payment_status_norm, last_attempt_state,
               gateway_error_code, failure_reason, gross_paid_usd,
               COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) AS d_pt
        FROM unified_orders
        WHERE is_internal_test = 0
          AND payment_status IN ('PAID', 'UNPAID_CHECKOUT')
          AND COALESCE(order_source, 'STORE_1ST') IN ('STORE_1ST', 'STORE_REPEAT')
          AND site_id IN ({ph})
        """,
        eff_sids,
    ).fetchall()

    by_site_orders: dict[str, list[dict[str, Any]]] = {sid: [] for sid in eff_sids}
    for r in ord_rows:
        by_site_orders.setdefault(str(r["site_id"]), []).append(dict(r))

    def _parse_d(ds: str | None) -> datetime | None:
        if not ds or len(str(ds)) < 10:
            return None
        try:
            return datetime.strptime(str(ds)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return None

    fleet_err_map: dict[str, dict[str, Any]] = {}
    fleet_totals = {
        "paid_cnt": 0,
        "paid_usd": 0.0,
        "unpaid_cnt": 0,
        "unpaid_usd": 0.0,
        "bucket1_address_drop_cnt": 0,
        "bucket2_created_cnt": 0,
        "bucket2_created_usd": 0.0,
        "bucket3_gateway_fail_cnt": 0,
        "bucket3_gateway_fail_usd": 0.0,
    }
    protected_site_ids: list[str] = []
    sites_out: list[dict[str, Any]] = []

    from ..utils.tz_clock import today_pt_str

    anchor_dt = _parse_d(today_pt_str()) or datetime.now(timezone.utc)
    cut_window = (anchor_dt - timedelta(days=max(0, int(lookback_days) - 1))).strftime("%Y-%m-%d")
    cut_48h = (anchor_dt - timedelta(days=1)).strftime("%Y-%m-%d")

    for sid in eff_sids:
        sm = site_meta[sid]
        ords = by_site_orders.get(sid) or []

        # Bucket 1 from WP Bridge `store_funnel_snapshot_json`
        snap: dict[str, Any] = {}
        try:
            loaded = json.loads(sm.get("store_funnel_snapshot_json") or "{}")
            if isinstance(loaded, dict):
                snap = loaded
        except ValueError:
            snap = {}

        chk_cnt = 0
        addr_cnt = 0
        daily_map = snap.get("daily_totals_by_day")
        has_daily_map = isinstance(daily_map, dict) and bool(daily_map)
        if has_daily_map:
            for dk, dv in daily_map.items():
                if len(str(dk)) < 10 or str(dk)[:10] < cut_window or not isinstance(dv, dict):
                    continue
                st_tot = dv.get("store_total") or dv.get("total") or {}
                if isinstance(st_tot, dict):
                    chk_cnt += int(st_tot.get("checkout") or 0)
                    addr_cnt += int(st_tot.get("add_address") or 0)
        elif not has_daily_map:
            st_tot = snap.get("store_total") or snap.get("dashboard_funnel") or snap.get("total") or {}
            if isinstance(st_tot, dict):
                chk_cnt = int(st_tot.get("checkout") or 0)
                addr_cnt = int(st_tot.get("add_address") or 0)
        addr_drop_cnt = max(0, chk_cnt - addr_cnt)
        addr_drop_rate_pct = round(addr_drop_cnt * 100.0 / chk_cnt, 1) if chk_cnt > 0 else 0.0

        # Bucket 2 & Bucket 3 across lookback window + 48h shield window
        paid_cnt = 0
        paid_usd = 0.0
        b2_cnt = 0
        b2_usd = 0.0
        b3_cnt = 0
        b3_usd = 0.0
        err_map: dict[str, dict[str, Any]] = {}

        tot_48h = 0
        paid_48h = 0
        fail_48h = 0

        for o in ords:
            d_pt = str(o.get("d_pt") or "")[:10]
            if d_pt and d_pt < cut_window:
                continue
            gross = float(o.get("gross_paid_usd") or 0.0)
            is_paid = str(o.get("payment_status") or "").upper() == "PAID"
            is_gw_fail = (not is_paid) and _is_gateway_hard_failure_row(o)

            if not d_pt or d_pt >= cut_48h:
                tot_48h += 1
                if is_paid:
                    paid_48h += 1
                elif is_gw_fail:
                    fail_48h += 1

            if is_paid:
                paid_cnt += 1
                paid_usd += gross
            elif is_gw_fail:
                b3_cnt += 1
                b3_usd += gross
                ecode = _sanitize_gateway_error_code(o.get("gateway_error_code"), o.get("failure_reason"))
                em = err_map.setdefault(ecode, {"code": ecode, "cnt": 0, "usd": 0.0})
                em["cnt"] += 1
                em["usd"] = round(em["usd"] + gross, 2)
                fm = fleet_err_map.setdefault(ecode, {"code": ecode, "cnt": 0, "usd": 0.0})
                fm["cnt"] += 1
                fm["usd"] = round(fm["usd"] + gross, 2)
            else:
                b2_cnt += 1
                b2_usd += gross

        unpaid_cnt = b2_cnt + b3_cnt
        unpaid_usd = round(b2_usd + b3_usd, 2)
        tot_win = paid_cnt + unpaid_cnt
        paid_rate_pct = round(paid_cnt * 100.0 / tot_win, 1) if tot_win > 0 else None
        gw_fail_rate_pct = round(b3_cnt * 100.0 / tot_win, 1) if tot_win > 0 else None

        paid_rate_48h = round(paid_48h * 100.0 / tot_48h, 1) if tot_48h > 0 else None
        gw_fail_rate_48h = round(fail_48h * 100.0 / tot_48h, 1) if tot_48h > 0 else None
        shield_active = bool(
            tot_48h >= 5 and ((paid_rate_48h is not None and paid_rate_48h < 30.0) or (gw_fail_rate_48h is not None and gw_fail_rate_48h >= 40.0))
        )
        if shield_active:
            protected_site_ids.append(sid)

        if b3_cnt >= 2 and (gw_fail_rate_pct or 0.0) >= 35.0:
            bottleneck = "GATEWAY_HARD_DECLINED"
            amt_s = f"（${b3_usd:,.2f}，占比 {gw_fail_rate_pct:.0f}%）" if include_financials else f"（占比 {gw_fail_rate_pct:.0f}%）"
            diag_cn = f"网关硬拒付重灾区：{b3_cnt} 笔失败{amt_s}，优先切备选收款通道/查发卡行风控"
        elif chk_cnt >= 3 and addr_drop_rate_pct >= 75.0:
            bottleneck = "ADDRESS_STEP_DROP"
            diag_cn = f"结账地址步硬断层：{chk_cnt} 人发起结账仅 {addr_cnt} 人填地址（流失 {addr_drop_rate_pct:.0f}%），优先拿真机排查表单/运费展示"
        elif b2_cnt >= 3 and (paid_rate_pct is None or paid_rate_pct < 45.0):
            bottleneck = "CREATED_ABANDONED"
            amt_s = f"（${b2_usd:,.2f}）" if include_financials else ""
            diag_cn = f"建单未付弃购偏高：{b2_cnt} 笔停留 created{amt_s}，检查免邮凑单提示、信任背书与弃购邮件召回"
        else:
            bottleneck = "HEALTHY"
            diag_cn = "收银台各环节转化平稳"

        err_list = sorted(err_map.values(), key=lambda x: (-int(x["cnt"]), -float(x["usd"])))[:6]
        if not include_financials:
            err_list = [{"code": x["code"], "cnt": x["cnt"]} for x in err_list]
        site_entry: dict[str, Any] = {
            "site_id": sid,
            "site_display_name": sm.get("site_display_name") or sid,
            "brand_name": sm.get("current_brand_name") or "",
            "paid_cnt": paid_cnt,
            "unpaid_cnt": unpaid_cnt,
            "paid_completion_rate_pct": paid_rate_pct,
            "gateway_failure_rate_pct": gw_fail_rate_pct,
            "orders_48h_total": tot_48h,
            "paid_rate_48h_pct": paid_rate_48h,
            "gateway_fail_rate_48h_pct": gw_fail_rate_48h,
            "shield_active": shield_active,
            "primary_bottleneck": bottleneck,
            "diagnosis_cn": diag_cn,
            "bucket1_address_step": {
                "checkout_cnt": chk_cnt,
                "add_address_cnt": addr_cnt,
                "drop_cnt": addr_drop_cnt,
                "drop_rate_pct": addr_drop_rate_pct,
            },
            "bucket2_created_abandoned": (
                {"cnt": b2_cnt, "usd": round(b2_usd, 2)} if include_financials else {"cnt": b2_cnt}
            ),
            "bucket3_gateway_declined": (
                {"cnt": b3_cnt, "usd": round(b3_usd, 2), "error_codes": err_list}
                if include_financials
                else {"cnt": b3_cnt, "error_codes": err_list}
            ),
        }
        if include_financials:
            site_entry["paid_usd"] = round(paid_usd, 2)
            site_entry["unpaid_usd"] = unpaid_usd
        sites_out.append(site_entry)

        fleet_totals["paid_cnt"] += paid_cnt
        fleet_totals["paid_usd"] = round(fleet_totals["paid_usd"] + paid_usd, 2)
        fleet_totals["unpaid_cnt"] += unpaid_cnt
        fleet_totals["unpaid_usd"] = round(fleet_totals["unpaid_usd"] + unpaid_usd, 2)
        fleet_totals["bucket1_address_drop_cnt"] += addr_drop_cnt
        fleet_totals["bucket2_created_cnt"] += b2_cnt
        fleet_totals["bucket2_created_usd"] = round(fleet_totals["bucket2_created_usd"] + b2_usd, 2)
        fleet_totals["bucket3_gateway_fail_cnt"] += b3_cnt
        fleet_totals["bucket3_gateway_fail_usd"] = round(fleet_totals["bucket3_gateway_fail_usd"] + b3_usd, 2)

    sites_out.sort(
        key=lambda x: (
            -int(x["shield_active"]),
            -float(x.get("unpaid_usd", x["unpaid_cnt"])),
            -int(x["bucket1_address_step"]["drop_cnt"]),
            x["site_id"],
        )
    )
    f_errs = sorted(fleet_err_map.values(), key=lambda x: (-int(x["cnt"]), -float(x["usd"])))[:8]
    if not include_financials:
        fleet_totals = {
            "paid_cnt": fleet_totals["paid_cnt"],
            "unpaid_cnt": fleet_totals["unpaid_cnt"],
            "bucket1_address_drop_cnt": fleet_totals["bucket1_address_drop_cnt"],
            "bucket2_created_cnt": fleet_totals["bucket2_created_cnt"],
            "bucket3_gateway_fail_cnt": fleet_totals["bucket3_gateway_fail_cnt"],
            "error_codes": [{"code": x["code"], "cnt": x["cnt"]} for x in f_errs],
        }
    else:
        fleet_totals["error_codes"] = f_errs
    return {
        "lookback_days": lookback_days,
        "fleet_totals": fleet_totals,
        "protected_site_ids": protected_site_ids,
        "sites": sites_out,
    }
