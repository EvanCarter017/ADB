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
import sqlite3
from datetime import date, timedelta
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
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
        SELECT COALESCE(SUM(spend_usd), 0) AS sp,
               COALESCE(SUM(impressions), 0) AS impr,
               COALESCE(SUM(link_clicks), 0) AS clicks,
               COALESCE(SUM(landing_page_views), 0) AS lpv,
               SUM(CASE WHEN is_unregistered_wild = 1 THEN 1 ELSE 0 END) AS wild_cnt
        FROM v_ad_canonical_latest
        WHERE (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, report_end_date) BETWEEN ? AND ?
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
    from ..engines.horse_race_engine import evaluate_running_ads_unified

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
    clicks = int(ad_row["clicks"] or 0)
    raw_lpv = int(ad_row["lpv"] or 0)
    clean_lpv = min(clicks, raw_lpv) if clicks > 0 else raw_lpv
    paid_n = int(ord_row["paid_n"] or 0)
    chk_users = int(ord_row["chk_users"] or 0)
    wa_leads = int((wa_row["wa_leads"] if wa_row else 0) or 0)
    total_rev = round(float(ord_row["total_rev"] or 0.0), 2)
    avg_cpa = round(spend / paid_n, 2) if paid_n > 0 else None
    net_roi = round(total_rev / spend, 2) if spend > 0 else None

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
        else:
            d["verdict_code"] = "PROTECTED_48H"
            d["verdict_badge_cn"] = "🛡️ 保护期观察中"
            d["cpqi_usd"] = None
            d["qualified_intent_cnt"] = int(d.get("chk_n") or 0)
            d["action_code"] = "PROTECTED_OBSERVE"
            d["action_label_cn"] = "🛡️ 保护期观察中"
        enriched_crs.append(d)

    top_crs = [
        d for d in enriched_crs
        if d["verdict_code"] in ("CHAMPION_PROMOTE", "MAIN_SERVING") or int(d["paid_n"] or 0) > 0
    ][:3]
    weak_crs = [
        d for d in enriched_crs
        if d["verdict_code"] in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE")
    ][:3]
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
        }
        for d in enriched_crs
    }

    return {
        "start_date_pt": start_pt,
        "end_date_pt": end_pt,
        "spend_usd": spend,
        "impressions": int(ad_row["impr"] or 0),
        "link_clicks": clicks,
        "landing_page_views": clean_lpv,
        "click_to_visit_pct": min(100.0, round(clean_lpv * 100.0 / clicks, 1)) if clicks > 0 else 0.0,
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
        "creative_verdicts": creative_verdicts,
    }


def _parse_report_row(r: sqlite3.Row, viewer_role: str = "BUYER") -> dict[str, Any]:
    d = dict(r)
    for col in ("site_ids_json", "sql_truth_json", "digest_json", "action_commitments_json", "evidence_trace_json"):
        try:
            d[col.replace("_json", "")] = json.loads(d.get(col) or "{}")
        except ValueError:
            d[col.replace("_json", "")] = [] if col in ("site_ids_json", "action_commitments_json") else {}
    if str(viewer_role or "").upper() != "ADMIN":
        if isinstance(d.get("sql_truth"), dict):
            d["sql_truth"] = {k: v for k, v in d["sql_truth"].items() if k != "acct_net_profit_usd"}
            d["sql_truth_json"] = json.dumps(d["sql_truth"], ensure_ascii=False)
        if isinstance(d.get("evidence_trace"), dict):
            d["evidence_trace"] = scrub_evidence_for_role(d["evidence_trace"], viewer_role)
            d["evidence_trace_json"] = json.dumps(d["evidence_trace"], ensure_ascii=False)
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
            total_actions_cnt = len(prev_acts)
            fulfilled_cnt = sum(1 for a in prev_acts if isinstance(a, dict) and a.get("done"))
            fulfillment_rate = round(fulfilled_cnt / total_actions_cnt, 3) if total_actions_cnt else None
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
        for dr in day_rows:
            d_truth = json.loads(dr["sql_truth_json"] or "{}")
            daily_instant_paid_sum += int(d_truth.get("paid_orders_cnt") or 0)
            acts = json.loads(dr["action_commitments_json"] or "[]")
            total_actions_cnt += len(acts)
            fulfilled_cnt += sum(1 for a in acts if isinstance(a, dict) and a.get("done"))
            prior_digests.append({"period_key": dr["period_key"], "digest": json.loads(dr["digest_json"] or "{}"), "instant_paid": int(d_truth.get("paid_orders_cnt") or 0)})
        # CRITICAL ANTI-HALLUCINATION CHECK: SQL weekly truth minus sum of instant daily snapshots!
        delayed_backfill_orders = sql_truth["paid_orders_cnt"] - daily_instant_paid_sum
        sql_truth["daily_instant_paid_sum"] = daily_instant_paid_sum
        sql_truth["delayed_backfill_orders"] = delayed_backfill_orders
        fulfillment_rate = round(fulfilled_cnt / total_actions_cnt, 3) if total_actions_cnt else None
        sql_truth["action_fulfilled_cnt"] = fulfilled_cnt
        sql_truth["action_total_cnt"] = total_actions_cnt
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

    # Build structured action commitments & deterministic plain-language report
    actions: list[dict[str, Any]] = []
    if sql_truth["weak_creatives"]:
        wk_cr = sql_truth["weak_creatives"][0]
        actions.append(
            {
                "id": f"act_stop_{wk_cr['global_cr_id']}",
                "text": f"美西 00:15 PT 黄金窗第一时间关停空烧素材 {wk_cr['global_cr_id']}（已花 ${wk_cr['sp']:.1f} 零结账）",
                "done": False,
            }
        )
    if sql_truth["top_creatives"]:
        top_cr = sql_truth["top_creatives"][0]
        actions.append(
            {
                "id": f"act_scale_{top_cr['global_cr_id']}",
                "text": f"沿用爆款素材 {top_cr['global_cr_id']} 的实拍风格新做 2 张直购链接卡片，排期美西 04:00 PT 上新测试",
                "done": False,
            }
        )
    if sql_truth["wild_unregistered_cnt"] > 0:
        actions.append(
            {
                "id": "act_reclaim_wild",
                "text": f"把 {sql_truth['wild_unregistered_cnt']} 条未绑定追踪码的计划全部归位绑定，杜绝丢单",
                "done": False,
            }
        )
    if not actions:
        actions.append(
            {
                "id": "act_standard_test",
                "text": "按美西 04:00 PT 排期规范上新 2 套直购链接卡片图，并在次日 00:00 PT 后上传完整结算表",
                "done": False,
            }
        )

    cpa_str = f"${sql_truth['avg_paid_cpa_usd']:.2f}" if sql_truth["avg_paid_cpa_usd"] is not None else "暂无实付单"
    be_cmp = (
        f"低于保本线 ${be_cpa:.0f}（单均省 ${be_cpa - sql_truth['avg_paid_cpa_usd']:.1f}）"
        if sql_truth["avg_paid_cpa_usd"] is not None and sql_truth["avg_paid_cpa_usd"] <= be_cpa
        else (f"高于保本线 ${be_cpa:.0f}" if sql_truth["avg_paid_cpa_usd"] is not None else f"参考保本线 ${be_cpa:.0f}")
    )

    if rtype == "DAILY":
        title_cn = f"{pkey} AI 个人日报 · {u_row['display_name']}（美西 PT 结算日）"
        top_txt = (
            f"主力素材 {sql_truth['top_creatives'][0]['global_cr_id']} 产出 {sql_truth['top_creatives'][0]['paid_n']} 笔实际付款单"
            if sql_truth["top_creatives"]
            else f"当日累计花费 ${sql_truth['spend_usd']:.2f}，发起结账 {sql_truth['checkout_users_cnt']} 人"
        )
        weak_txt = (
            f"素材 {sql_truth['weak_creatives'][0]['global_cr_id']} 花费 ${sql_truth['weak_creatives'][0]['sp']:.1f} 仍 0 结账，建议及时止损"
            if sql_truth["weak_creatives"]
            else "当日无超标空烧素材，止损纪律良好"
        )
        md_body = (
            f"1. **今日实盘核心账本（美西 {pkey}）**：总花费 `${sql_truth['spend_usd']:.2f}`，点击进站率 `{sql_truth['click_to_visit_pct']}%`，"
            f"发起结账 `{sql_truth['checkout_users_cnt']}` 人，实际付款 `{sql_truth['paid_orders_cnt']}` 单，单均付款成本 `{cpa_str}`（{be_cmp}）。\n"
            f"2. **今日亮点**：{top_txt}。\n"
            f"3. **今日漏损卡点**：{weak_txt}。\n"
            f"4. **明日待办承诺（将由周报自动核查兑现率）**："
            + "；".join(f"①②③"[i] + " " + a["text"] for i, a in enumerate(actions[:3]))
            + "。"
        )
        digest = {
            "key_wins": [top_txt],
            "funnel_bottlenecks": [weak_txt],
            "prev_action_fulfilled_rate": fulfillment_rate,
            "action_commitments_count": len(actions),
        }
    elif rtype == "WEEKLY":
        title_cn = f"{pkey} AI 汇总周报 · {u_row['display_name']}（SQL 7天去重准账 + 日报轨迹双流合成）"
        backfill_note = (
            f"（含跨日延迟回传与私域补单多回填 **{delayed_backfill_orders} 单**，绝非简单拼接日报文本）"
            if delayed_backfill_orders > 0
            else "（已按美西 7 个结算日 SQL 重新聚合去重校验，无漏算）"
        )
        rate_str = f"{fulfillment_rate*100:.1f}%（{fulfilled_cnt}/{total_actions_cnt} 项已落实）" if fulfillment_rate is not None else "待开始打卡统计"
        md_body = (
            f"1. **全周 SQL 准账重算（{start_pt} ~ {end_pt} PT）**：累计花费 `${sql_truth['spend_usd']:.2f}`，实际付款 **{sql_truth['paid_orders_cnt']} 单**{backfill_note}，"
            f"发起结账 `{sql_truth['checkout_users_cnt']}` 人，真实单均付款成本 `{cpa_str}`（{be_cmp}）。\n"
            f"2. **本周日报待办兑现率**：`{rate_str}`。\n"
            f"3. **本周习惯进化与下周唯一突破点**：已沉淀个人长期记忆 `{len(mem_ids)}` 条；下周聚焦把进站后发起结账转化率拉升至 `7.5%+`，坚持新测图 `04:00 PT` 排期启动。"
        )
        digest = {
            "key_wins": [f"全周实付 {sql_truth['paid_orders_cnt']} 单，单均成本 {cpa_str}"],
            "delayed_backfill_orders": delayed_backfill_orders,
            "action_fulfillment_rate": fulfillment_rate,
            "next_week_focus": "提升进站结账转化率，坚守 00:15 PT 黄金止损扩量窗",
        }
        # Auto-sync weekly breakthrough goal into personal memory vault (updates cleanly when delayed orders arrive)
        upsert_auto_memory_dedup(
            con,
            user_id=user_id,
            memory_slot="ACTIVE_GOAL",
            title_cn=f"{pkey} 周报锁定突破目标",
            content_cn=f"本周实付 {sql_truth['paid_orders_cnt']} 单（单均 {cpa_str}），待办兑现率 {rate_str}；下周重点优化进站到发起结账转化率。",
            source_type="PERIODIC_REPORT",
            source_ref_id=f"WEEKLY_{pkey}",
            confidence=0.88,
        )
    else:  # MONTHLY
        title_cn = f"{pkey} AI 月度总评报告 · {u_row['display_name']}（周报轨迹 + 整月真值账本合成）"
        roi_str = f"1:{sql_truth['net_roi']:.2f}" if sql_truth["net_roi"] is not None else "暂无"
        grade = "A 级主力投手（具备扩管新站点或上调日预算上限资格）" if (sql_truth["avg_paid_cpa_usd"] and sql_truth["avg_paid_cpa_usd"] <= be_cpa) else "B 级稳健成长投手（建议持续强化测新图胜率）"
        curve_pts = " → ".join(f"{x['date_pt'][5:]}:{x['score']:.0f}分" for x in (sql_truth.get("growth_curve") or [])[-4:]) or "持续记录中"
        md_body = (
            f"1. **月度经营贡献（{start_pt} ~ {end_pt} PT）**：累计广告花费 `${sql_truth['spend_usd']:.2f}`，站内与私域总实收 `${sql_truth['paid_revenue_usd']:.2f}`"
            f"（真实净 ROI `{roi_str}`），实际付款 `{sql_truth['paid_orders_cnt']}` 单，累计孵化爆款素材 `{sql_truth['winning_creatives_cnt']}` 套。\n"
            f"2. **本月能力跃迁轨迹**：{curve_pts}。\n"
            f"3. **月度评级与管理建议**：**{grade}**。"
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

    # Optional LLM enhancement when active & period has real activity (strictly preserving SQL truth numbers!)
    router = LLMRouter(settings)
    if allow_llm and has_activity and router.public_status()["active"]:
        prompt = (
            f"请基于以下确定性 SQL 真实账本（严禁篡改任何数字）与个人长期记忆，精炼输出中文【{title_cn}】：\n"
            f"{mem_block}\n"
            f"SQL 准账 JSON: {json.dumps(scrub_pii_payload(sql_truth), ensure_ascii=False)}\n"
            f"历史摘要流 JSON: {json.dumps(scrub_pii_payload(prior_digests), ensure_ascii=False)}\n"
            "请返回 JSON: {\"markdown_body\": \"...（精炼务实，严禁出现任何股市炒股词或扫盲科普废话）\"}"
        )
        ai_res = (
            router.generate_fast_json(prompt)
            if rtype == "DAILY"
            else router.generate_json(prompt, use_pro=True)
        )
        if ai_res and ai_res.get("markdown_body"):
            md_body = str(ai_res["markdown_body"])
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
    # Preserve user-checked action states if regenerating an existing DAILY report
    existing = con.execute(
        "SELECT action_commitments_json FROM buyer_periodic_reports WHERE report_id = ?",
        (report_id,),
    ).fetchone()
    if existing and rtype == "DAILY":
        try:
            old_acts = {a["id"]: bool(a.get("done")) for a in json.loads(existing["action_commitments_json"] or "[]") if isinstance(a, dict) and a.get("id")}
            for a in actions:
                if a["id"] in old_acts:
                    a["done"] = old_acts[a["id"]]
        except ValueError:
            pass

    con.execute(
        """
        INSERT INTO buyer_periodic_reports (
            report_id, user_id, report_type, period_key, site_ids_json, title_cn, markdown_body,
            sql_truth_json, digest_json, action_commitments_json, fulfillment_rate, evidence_trace_json,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id, report_type, period_key) DO UPDATE SET
            site_ids_json = excluded.site_ids_json,
            title_cn = excluded.title_cn,
            markdown_body = excluded.markdown_body,
            sql_truth_json = excluded.sql_truth_json,
            digest_json = excluded.digest_json,
            action_commitments_json = excluded.action_commitments_json,
            fulfillment_rate = excluded.fulfillment_rate,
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
            fulfillment_rate,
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
    acts[action_index]["done"] = bool(done)
    done_cnt = sum(1 for a in acts if a.get("done"))
    rate = round(done_cnt / len(acts), 3) if acts else None
    con.execute(
        "UPDATE buyer_periodic_reports SET action_commitments_json = ?, fulfillment_rate = ?, updated_at = ? WHERE report_id = ?",
        (json.dumps(acts, ensure_ascii=False), rate, utc_now_iso(), report_id),
    )
    con.commit()
    return {"ok": True, "report_id": report_id, "action_commitments": acts, "fulfillment_rate": rate}
