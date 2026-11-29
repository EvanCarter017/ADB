"""Intraday Anomaly Check Engine (`app/engines/intraday_clinic.py`).
Computes ΔSpend / ΔClicks / ΔVisits / ΔPurchases between consecutive intraday snapshots.
IRON LAW #3 PHYSICAL ISOLATION:
This module ONLY reads `ad_insights_snapshots` and `unified_orders`. It NEVER imports, calls,
or writes to `scoring_rubric_weights` or periodic reports under any circumstance.
"""
from __future__ import annotations

from typing import Any

from ..config.dynamic_registry import DynamicRegistry, is_asset_operable, normalize_account_status, normalize_site_status


def diagnose_intraday_diff(reg: DynamicRegistry, site_id: str) -> dict[str, Any]:
    """Compare the latest two snapshot batches for `site_id` without touching scoring weights."""
    # Prefer latest two batches on the SAME settlement_date_pt so cross-day snapshots are never subtracted as intraday deltas
    batches = reg.con.execute(
        """
        SELECT batch_id, snapshot_kind, MAX(COALESCE(settlement_date_pt, report_end_date)) AS d_pt,
               MIN(imported_at) AS imported_at, COUNT(*) AS rows_n, SUM(spend_usd) AS tot_spend
        FROM ad_insights_snapshots
        WHERE site_id = ? AND snapshot_kind = 'INTRADAY_DIFF' AND batch_id IS NOT NULL
        GROUP BY batch_id
        ORDER BY MAX(snapshot_id) DESC
        LIMIT 6
        """,
        (site_id,),
    ).fetchall()
    if len(batches) >= 2:
        latest_d = batches[0]["d_pt"]
        same_day = [b for b in batches if b["d_pt"] == latest_d]
        batches = same_day[:2] if len(same_day) >= 2 else []
    if len(batches) < 2:
        all_b = reg.con.execute(
            """
            SELECT batch_id, snapshot_kind, MAX(COALESCE(settlement_date_pt, report_end_date)) AS d_pt,
                   MIN(imported_at) AS imported_at, COUNT(*) AS rows_n, SUM(spend_usd) AS tot_spend
            FROM ad_insights_snapshots
            WHERE site_id = ? AND batch_id IS NOT NULL
            GROUP BY batch_id
            ORDER BY MAX(snapshot_id) DESC
            LIMIT 6
            """,
            (site_id,),
        ).fetchall()
        if len(all_b) >= 2:
            latest_d = all_b[0]["d_pt"]
            same_day = [b for b in all_b if b["d_pt"] == latest_d]
            batches = same_day[:2] if len(same_day) >= 2 else []
        else:
            batches = all_b

    if len(batches) < 2:
        return {
            "site_id": site_id,
            "ready_for_diff": False,
            "isolation_guarantee": "PHYSICAL_ISOLATED_FROM_RUBRIC_WEIGHTS",
            "message": "当前站点尚不足 2 份同日快照，美西 09:30–10:30 PT 巡检时上传一份「盘中实时看数表」即可对比异常消耗差值。",
            "deltas": [],
            "alerts": [],
        }

    latest_batch = batches[0]["batch_id"]
    prev_batch = batches[1]["batch_id"]
    target_date_pt = str(batches[0]["d_pt"] or "").strip()[:10]

    def _load_batch(bid: str) -> dict[tuple[str, str], dict[str, Any]]:
        rows = reg.con.execute(
            """
            SELECT COALESCE(
                       NULLIF(s1.ad_id, ''),
                       COALESCE(NULLIF(s1.campaign_id, ''), s1.campaign_name_raw, '')
                       || '::' || COALESCE(NULLIF(s1.adset_id, ''), s1.adset_name, '')
                       || '::' || COALESCE(s1.ad_name, '')
                   ) AS ent_key,
                   s1.ad_account_id,
                   COALESCE(l.account_status, 'ACTIVE') AS account_status,
                   COALESCE(st.site_status, CASE WHEN COALESCE(st.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) AS site_status,
                   COALESCE(s1.attribution_mode, 'BOUND_VERIFIED') AS attribution_mode,
                   s1.campaign_name_raw, s1.ad_name, s1.global_cr_id, s1.country_code, s1.budget_type,
                   SUM(s1.spend_usd) AS spend, SUM(s1.link_clicks) AS clicks,
                   SUM(s1.landing_page_views) AS lpv, SUM(s1.fb_purchases) AS fb_p
            FROM ad_insights_snapshots s1
            LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = s1.ad_account_id
            LEFT JOIN sites st ON st.site_id = s1.site_id
            WHERE s1.site_id = ? AND s1.batch_id = ?
            GROUP BY ent_key, s1.country_code
            """,
            (site_id, bid),
        ).fetchall()
        return {(r["ent_key"], r["country_code"]): dict(r) for r in rows}

    cur_map = _load_batch(latest_batch)
    prev_map = _load_batch(prev_batch)

    ord_date_clause = ""
    ord_date_params: list[Any] = [site_id]
    if target_date_pt:
        ord_date_clause = "AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) = ?"
        ord_date_params.append(target_date_pt)
    checkout_by_cr = {
        r["attributed_cr_id"]: int(r["n"] or 0)
        for r in reg.con.execute(
            f"""
            SELECT attributed_cr_id, COUNT(DISTINCT customer_hash) AS n
            FROM unified_orders
            WHERE site_id = ? AND is_internal_test = 0 AND attributed_cr_id IS NOT NULL {ord_date_clause}
            GROUP BY attributed_cr_id
            """,
            ord_date_params,
        ).fetchall()
    }

    deltas: list[dict[str, Any]] = []
    alerts: list[dict[str, Any]] = []
    total_delta_spend = 0.0
    total_delta_fb_p = 0

    for key, cur in cur_map.items():
        prv = prev_map.get(key, {})
        d_spend = round(float(cur["spend"] or 0.0) - float(prv.get("spend") or 0.0), 2)
        d_clicks = int(cur["clicks"] or 0) - int(prv.get("clicks") or 0)
        d_lpv = int(cur["lpv"] or 0) - int(prv.get("lpv") or 0)
        d_fb_p = int(cur["fb_p"] or 0) - int(prv.get("fb_p") or 0)
        cr_id = cur.get("global_cr_id")
        chk_n = checkout_by_cr.get(cr_id, 0) if cr_id else 0

        total_delta_spend += max(0.0, d_spend)
        total_delta_fb_p += max(0, d_fb_p)

        operable = is_asset_operable(cur.get("account_status"), cur.get("site_status"))
        is_leg_unbound = str(cur.get("attribution_mode") or "BOUND_VERIFIED").upper() == "LEGACY_UNBOUND"
        status_tag = "NORMAL"
        if operable and not is_leg_unbound and cur.get("budget_type") == "CBO" and d_spend >= 35.0 and d_clicks >= 20 and chk_n == 0 and d_fb_p == 0:
            status_tag = "CBO_CLICKBAIT_VAMPIRE"
            alerts.append(
                {
                    "severity": "HIGH",
                    "type": "CBO_CLICKBAIT_VAMPIRE",
                    "entity": cur.get("ad_name") or cur["campaign_name_raw"],
                    "detail": f"盘中异常提醒：该条广告在两次看数间吸走主力计划预算 +${d_spend:.2f}（+{d_clicks} 次点击），但站内 0 人发起结账，建议盘中暂停释放预算给稳定出单的素材。",
                }
            )
        elif operable and not is_leg_unbound and d_clicks >= 15 and d_lpv < d_clicks * 0.50:
            status_tag = "CLOAK_OR_LANDING_DROP"
            alerts.append(
                {
                    "severity": "HIGH",
                    "type": "CLOAK_OR_LANDING_DROP",
                    "entity": cur.get("ad_name") or cur["campaign_name_raw"],
                    "detail": f"盘中异常提醒：新增点击 +{d_clicks} 次但成功打开网页仅 +{d_lpv} 人（点击进站率过低），请立即检查网站访问速度或跳转链接。",
                }
            )

        deltas.append(
            {
                "entity": cur.get("ad_name") or cur["campaign_name_raw"],
                "country_code": cur["country_code"],
                "budget_type": cur["budget_type"],
                "global_cr_id": cr_id,
                "delta_spend_usd": d_spend,
                "delta_clicks": d_clicks,
                "delta_lpv": d_lpv,
                "delta_fb_purchases": d_fb_p,
                "store_checkout_users": chk_n,
                "status_tag": status_tag,
            }
        )

    store_paid_cnt = reg.con.execute(
        f"SELECT COUNT(*) AS n FROM unified_orders WHERE site_id = ? AND is_internal_test = 0 AND payment_status = 'PAID' {ord_date_clause}",
        ord_date_params,
    ).fetchone()["n"]
    latest_fb_p_total = sum(int(r["fb_p"] or 0) for r in cur_map.values()) if isinstance(cur_map, dict) else 0
    if store_paid_cnt >= 2 and total_delta_spend >= 40.0 and total_delta_fb_p == 0 and latest_fb_p_total < store_paid_cnt:
        alerts.append(
            {
                "severity": "CRITICAL",
                "type": "CAPI_CALLBACK_DROP",
                "entity": site_id,
                "detail": f"像素回传异常提醒：站内已有 {store_paid_cnt} 笔实际付款单且盘中继续花费 +${total_delta_spend:.2f}，但广告后台累计购买回传仅 {latest_fb_p_total} 笔且盘中新增为 0，请核查独立站像素回传状态。",
            }
        )

    deltas.sort(key=lambda x: -x["delta_spend_usd"])
    return {
        "site_id": site_id,
        "ready_for_diff": True,
        "isolation_guarantee": "PHYSICAL_ISOLATED_FROM_RUBRIC_WEIGHTS",
        "prev_batch": {"batch_id": prev_batch, "imported_at": batches[1]["imported_at"]},
        "latest_batch": {"batch_id": latest_batch, "imported_at": batches[0]["imported_at"]},
        "total_delta_spend_usd": round(total_delta_spend, 2),
        "deltas": deltas,
        "alerts": alerts,
    }
