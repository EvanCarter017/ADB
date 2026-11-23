"""Role-Tailored Cockpit Data Builders (`app/engines/cockpit_builder.py`).
100% Powered by `horse_race_engine.py` Single Source of Truth (ZERO custom verdict if-else forks!):
- `build_buyer_cockpit`: 6-section personal cockpit + 16:00 battle blueprint (`GET /api/me/cockpit`) with strict RBAC and COGS scrubbing.
- `build_admin_overview_charts`: Top-3 Must-Do Bar + 5 native interactive chart datasets (`GET /api/admin/overview-charts`).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from ..ai.buyer_coach import get_buyer_growth_history
from ..ai.periodic_reporter import list_periodic_reports
from ..config.dynamic_registry import DynamicRegistry
from ..utils.tz_clock import get_dual_clock_status, pt_date_range, pt_month_bounds, today_pt_str
from .evidence_builder import (
    build_cited_ads,
    build_cited_orders,
    make_evidence_trace,
)
from .horse_race_engine import (
    build_site_1600_battle_blueprints,
    build_unified_leaderboard_view,
    evaluate_running_ads_unified,
)
from .margin_and_breakeven import compute_dual_roi_ledger, dynamic_breakeven_cpa
from .sku_market_demand import rank_skus_by_market_demand_and_margin


def _resolve_range_pt(range_key: str) -> tuple[str, str, str]:
    rk = (range_key or "7d_pt").strip().lower()
    today = today_pt_str()
    if rk in ("today_pt", "1d", "today"):
        return "today_pt", today, today
    if rk in ("30d_pt", "30d"):
        s, e = pt_date_range(30)
        return "30d_pt", s, e
    if rk in ("month_pt", "month"):
        _, s, e = pt_month_bounds()
        return "month_pt", s, e
    s, e = pt_date_range(7)
    return "7d_pt", s, e


def _pill_style_from_verdict(verdict_code: str) -> str:
    if verdict_code in ("CHAMPION_PROMOTE", "MAIN_SERVING"):
        return "ok"
    if verdict_code == "LINK_ANOMALY_HOLD":
        return "warn"
    if verdict_code in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE"):
        return "err"
    return "tag"


def build_buyer_cockpit(
    reg: DynamicRegistry,
    *,
    target_user_id: str,
    viewer_role: str = "BUYER",
    range_key: str = "7d_pt",
) -> dict[str, Any]:
    """Assemble all 6 clear sections of the Buyer Personal Cockpit (`GET /api/me/cockpit`), 100% aligned with `horse_race_engine`."""
    con = reg.con
    u_row = con.execute("SELECT * FROM users_and_buyers WHERE user_id = ?", (target_user_id,)).fetchone()
    if not u_row:
        raise ValueError(f"未找到投手账号: {target_user_id}")

    rk, start_pt, end_pt = _resolve_range_pt(range_key)
    site_ids = reg.get_user_active_site_ids(target_user_id, u_row["role"])
    all_sites = [s for s in reg.list_sites(active_only=False) if s["site_id"] in site_ids]
    total_site_cap = round(sum(float(s.get("daily_budget_cap_usd") or 250.0) for s in all_sites), 2)
    be_us = dynamic_breakeven_cpa(reg, "US", site_ids[0] if len(site_ids) == 1 else None)
    be_cpa = float(be_us["breakeven_cpa_usd"])
    clock = get_dual_clock_status()

    def _query_ads_orders(s_pt: str, e_pt: str):
        if not site_ids:
            return [], []
        ph = ",".join("?" * len(site_ids))
        a_rows = con.execute(
            f"""
            SELECT v.*, COALESCE(v.reporting_tz, l.account_timezone, 'America/Los_Angeles') AS eff_tz
            FROM v_ad_canonical_latest v
            LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
            WHERE (v.user_id_at_time = ? OR v.site_id IN ({ph}))
              AND COALESCE(v.settlement_date_pt, v.report_end_date) BETWEEN ? AND ?
            ORDER BY v.spend_usd DESC
            """,
            [target_user_id, *site_ids, s_pt, e_pt],
        ).fetchall()
        o_rows = con.execute(
            f"""
            SELECT * FROM unified_orders
            WHERE is_internal_test = 0
              AND (user_id_at_time = ? OR site_id IN ({ph}))
              AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
            ORDER BY created_at_gmt DESC
            """,
            [target_user_id, *site_ids, s_pt, e_pt],
        ).fetchall()
        return [dict(r) for r in a_rows], [dict(r) for r in o_rows]

    ads_rows, ord_rows = _query_ads_orders(start_pt, end_pt)

    total_spend = round(sum(float(a["spend_usd"] or 0.0) for a in ads_rows), 2)
    total_impr = sum(int(a["impressions"] or 0) for a in ads_rows)
    total_clicks = sum(int(a["link_clicks"] or 0) for a in ads_rows)
    total_lpv = sum(int(a["landing_page_views"] or 0) for a in ads_rows)

    paid_orders = [o for o in ord_rows if o["payment_status"] == "PAID"]
    unpaid_checkouts = [o for o in ord_rows if o["payment_status"] != "PAID"]
    paid_n = len(paid_orders)
    uniq_checkout_users = len({o["customer_hash"] for o in ord_rows})
    unpaid_uniq_users = len({o["customer_hash"] for o in unpaid_checkouts} - {o["customer_hash"] for o in paid_orders})

    wa_leads = 0
    if site_ids:
        ph = ",".join("?" * len(site_ids))
        wa_leads = int(
            con.execute(
                f"""
                SELECT COALESCE(SUM(COALESCE(qualified_leads_cnt, 1)), 0) AS w
                FROM whatsapp_inquiries_ledger
                WHERE site_id IN ({ph}) AND is_qualified_wholesale = 1
                """,
                site_ids,
            ).fetchone()["w"]
            or 0
        )

    avg_paid_cpa = round(total_spend / paid_n, 2) if (paid_n > 0 and total_spend > 0.0) else None
    cpa_delta = round(be_cpa - avg_paid_cpa, 2) if avg_paid_cpa is not None else None

    eval_hist = get_buyer_growth_history(con, target_user_id, limit=10)
    latest_score = eval_hist[-1]["overall_score"] if eval_hist else 80.0
    prev_score = eval_hist[-2]["overall_score"] if len(eval_hist) >= 2 else latest_score
    score_delta = round(latest_score - prev_score, 1)

    today_sp = round(
        sum(float(a["spend_usd"] or 0.0) for a in ads_rows if (a.get("settlement_date_pt") or a.get("report_end_date")) == clock["pt_date"]),
        2,
    )
    budget_rem = round(max(0.0, total_site_cap - today_sp), 2)

    kpis = [
        {
            "key": "spend",
            "label": "今日实时花费" if rk == "today_pt" else ("本月累计总花费" if rk == "month_pt" else "区间个人总花费"),
            "value": f"${total_spend:,.2f}",
            "raw_value": total_spend,
            "sub_text": f"今日站点上限 ${total_site_cap:g} · 剩余可用 ${budget_rem:g}" + (" · 0 超支" if today_sp <= total_site_cap else " · ⚠️ 接近上限"),
            "status": "ok" if today_sp <= total_site_cap else "warn",
        },
        {
            "key": "paid_orders",
            "label": "实际付款单数",
            "value": f"{paid_n} 单",
            "raw_value": paid_n,
            "sub_text": f"另有发起结账未付款 {unpaid_uniq_users} 人 + 有效批发询盘 {wa_leads} 人",
            "status": "ok" if paid_n > 0 else "neutral",
        },
        {
            "key": "avg_cpa",
            "label": "个人单均付款成本",
            "value": f"${avg_paid_cpa:.1f}" if avg_paid_cpa is not None else ("待导消耗" if paid_n > 0 else "暂无实付"),
            "raw_value": avg_paid_cpa,
            "sub_text": (
                f"比保本线(${be_cpa:.0f})省 ${cpa_delta:.1f}/单"
                if (cpa_delta is not None and cpa_delta >= 0)
                else (
                    f"超保本线(${be_cpa:.0f}) ${abs(cpa_delta):.1f}/单"
                    if cpa_delta is not None
                    else (f"站内已实付 {paid_n} 单 · 上传花费表后自动算单均成本" if paid_n > 0 else f"目标国参考保本线 ${be_cpa:.0f}/单")
                )
            ),
            "status": "ok" if (cpa_delta is not None and cpa_delta >= 0) else ("err" if cpa_delta is not None else "neutral"),
        },
        {
            "key": "growth_score",
            "label": "个人综合成长分",
            "value": f"{latest_score:.0f} 分",
            "raw_value": latest_score,
            "sub_text": f"较上次评估 {'+' if score_delta >= 0 else ''}{score_delta:g} 分（点击下方查看高低因解读）",
            "status": "ok" if score_delta >= 0 else "warn",
        },
    ]

    trend_days = 14 if rk in ("30d_pt", "month_pt") else 7
    end_d = date.fromisoformat(clock["pt_date"])
    t_start = (end_d - timedelta(days=trend_days - 1)).isoformat()
    t_ads, t_ords = _query_ads_orders(t_start, clock["pt_date"])

    spend_by_day: dict[str, float] = {}
    paid_by_day: dict[str, int] = {}
    for a in t_ads:
        dkey = str(a.get("settlement_date_pt") or a.get("report_end_date") or "")[:10]
        if dkey:
            spend_by_day[dkey] = spend_by_day.get(dkey, 0.0) + float(a["spend_usd"] or 0.0)
    for o in t_ords:
        if o["payment_status"] == "PAID":
            dkey = str(o.get("settlement_date_pt") or o.get("created_at_gmt") or "")[:10]
            if dkey:
                paid_by_day[dkey] = paid_by_day.get(dkey, 0) + 1

    trend_series: list[dict[str, Any]] = []
    streak_below = 0
    for i in range(trend_days):
        dk = (end_d - timedelta(days=trend_days - 1 - i)).isoformat()
        sp = round(spend_by_day.get(dk, 0.0), 2)
        pn = paid_by_day.get(dk, 0)
        cpa = round(sp / pn, 2) if (pn > 0 and sp > 0.0) else None
        status = "below_be" if (cpa is not None and cpa <= be_cpa) else ("above_be" if cpa is not None else "no_order")
        trend_series.append({"date_pt": dk, "label": dk[5:], "spend_usd": sp, "paid_orders": pn, "cpa_usd": cpa, "status": status})

    for pt in reversed(trend_series):
        if pt["status"] == "below_be":
            streak_below += 1
        elif pt["spend_usd"] > 0:
            break

    # Phase 4.B.2 (`三不用 #2`): Exclude `LEGACY_UNBOUND` rows missing probe LPV from visit/checkout rate denominators!
    has_traffic = total_clicks > 0
    bound_or_probed_ads = [
        a
        for a in ads_rows
        if str(a.get("attribution_mode") or "BOUND_VERIFIED").upper() == "BOUND_VERIFIED"
        or int(a.get("landing_page_views") or 0) > 0
    ]
    probe_clicks_denom = sum(int(a["link_clicks"] or 0) for a in bound_or_probed_ads)
    probe_lpv_raw = sum(int(a["landing_page_views"] or 0) for a in bound_or_probed_ads)
    has_probe_funnel_denom = probe_clicks_denom > 0
    is_legacy_only_traffic = has_traffic and not has_probe_funnel_denom

    clean_lpv = min(probe_clicks_denom, probe_lpv_raw) if probe_clicks_denom > 0 else probe_lpv_raw
    ctr_pct = round(total_clicks * 100.0 / total_impr, 2) if total_impr > 0 else 0.0
    visit_pct: float | None = min(100.0, round(clean_lpv * 100.0 / probe_clicks_denom, 1)) if has_probe_funnel_denom else None
    visit_to_chk_pct: float | None = min(100.0, round(uniq_checkout_users * 100.0 / clean_lpv, 1)) if (has_probe_funnel_denom and clean_lpv > 0) else None
    chk_denom = max(uniq_checkout_users, paid_n)
    chk_to_paid_pct = min(100.0, round(paid_n * 100.0 / chk_denom, 1)) if chk_denom > 0 else 0.0

    weakest_key: str | None = None
    if has_traffic:
        benchmarks: list[tuple[str, float, float]] = [("clicks", 1.8, ctr_pct)]
        if visit_pct is not None:
            benchmarks.append(("visits", 75.0, visit_pct))
        if visit_to_chk_pct is not None:
            benchmarks.append(("checkouts", 6.5, visit_to_chk_pct))
        if chk_denom > 0:
            benchmarks.append(("paid", 45.0, chk_to_paid_pct))
        worst = min(benchmarks, key=lambda x: (x[2] / x[1]) if x[1] > 0 else 1.0)
        if worst[1] > 0 and (worst[2] / worst[1]) < 1.0:
            weakest_key = worst[0]

    if not has_traffic:
        visits_count: int | None = 0
        visits_rate_label = "暂无数据"
        visits_bar_pct = 0
        visits_tip = "当前时间区间暂无广告流量数据，导表同步后自动统计"

        chk_rate_label = "待导流量数据" if uniq_checkout_users > 0 else "暂无数据"
        chk_bar_pct = 0
        chk_tip = "当前时间区间暂无广告流量数据，导表同步后自动统计"
    elif is_legacy_only_traffic:
        visits_count = None
        visits_rate_label = "未绑探针（老站基线）"
        visits_bar_pct = 0
        visits_tip = "未绑探针（老站基线）：缺失探针不计 0%，不拉低漏斗均值"

        chk_rate_label = "未绑探针（老站基线）"
        chk_bar_pct = 0
        chk_tip = "老站基线按实付订单计，缺失探针不计入进站结账率分母"
    else:
        visits_count = clean_lpv
        visits_rate_label = f"洁净进站率 {visit_pct:.1f}%"
        visits_bar_pct = max(8, min(100, int(round(visit_pct)))) if clean_lpv > 0 else 0
        visits_tip = (
            "进站率 <75% 属于链路/斗篷排障信号，严禁盲目砍广告，请先排查落地页加载与斗篷规则"
            if weakest_key == "visits"
            else "进站链路正常"
        )

        if visit_to_chk_pct is not None:
            chk_rate_label = f"进站结账率 {visit_to_chk_pct:.1f}%"
            chk_bar_pct = max(8, min(100, int(round(min(100.0, visit_to_chk_pct * 5.0))))) if uniq_checkout_users > 0 else 0
            chk_tip = (
                "当前最薄弱环节：进了网站但很少发起结账，建议强化透明阶梯价与质检背书"
                if weakest_key == "checkouts"
                else "进站转化健康"
            )
        else:
            chk_rate_label = "暂无进站样本"
            chk_bar_pct = 0
            chk_tip = "当前区间尚无有效进站样本，暂不计算进站结账率"

    four_step_funnel = [
        {
            "step_key": "clicks",
            "title_cn": "1. 广告链接点击",
            "count": total_clicks,
            "unit_cn": "次",
            "rate_label_cn": f"点击率 {ctr_pct:.2f}%" if total_impr > 0 else "暂无流量数据",
            "bar_pct": 100 if has_traffic else 0,
            "is_weakest": weakest_key == "clicks",
            "tip_cn": (
                "当前时间区间暂无广告流量数据，导表同步后自动统计"
                if not has_traffic
                else ("点击率偏低说明首图构图或前两行钩子不够吸引人" if weakest_key == "clicks" else "前端吸引力正常")
            ),
        },
        {
            "step_key": "visits",
            "title_cn": "2. 成功打开网页（洁净进站率）",
            "count": visits_count,
            "unit_cn": "人",
            "rate_label_cn": visits_rate_label,
            "bar_pct": visits_bar_pct,
            "is_weakest": weakest_key == "visits",
            "tip_cn": visits_tip,
        },
        {
            "step_key": "checkouts",
            "title_cn": "3. 发起结账人数（进站结账率）",
            "count": uniq_checkout_users,
            "unit_cn": "人",
            "rate_label_cn": chk_rate_label,
            "bar_pct": chk_bar_pct,
            "is_weakest": weakest_key == "checkouts",
            "tip_cn": chk_tip,
        },
        {
            "step_key": "paid",
            "title_cn": "4. 实际付款单数（结账付款率）",
            "count": paid_n,
            "unit_cn": "单",
            "rate_label_cn": f"结账付款率 {chk_to_paid_pct:.1f}%" if chk_denom > 0 else ("暂无数据" if not has_traffic else "暂无结账样本"),
            "bar_pct": max(8, min(100, int(round(chk_to_paid_pct)))) if paid_n > 0 else 0,
            "is_weakest": weakest_key == "paid",
            "tip_cn": (
                "当前时间区间暂无结账与付款数据"
                if chk_denom == 0
                else ("结账到付款流失较大，注意核查目标区支付通道承接是否顺畅" if weakest_key == "paid" else "付款承接正常")
            ),
        },
    ]

    # Section 5: Active Running Campaigns Immediate Actions — STRICTLY Operable & Active (`is_operable == True` & `not is_already_stopped`)!
    ueval = evaluate_running_ads_unified(reg, site_ids=site_ids, viewer_role=viewer_role)
    blueprints_1600 = build_site_1600_battle_blueprints(reg, site_ids=site_ids, viewer_role=viewer_role, unified_eval=ueval)

    active_actions: list[dict[str, Any]] = []
    for ad in ueval["operable_ads"][:15]:
        active_actions.append(
            {
                "ad_account_id": ad.get("ad_account_id") or "-",
                "account_status": ad.get("account_status") or "ACTIVE",
                "account_status_cn": ad.get("account_status_cn") or "正常在投可操作",
                "site_status": ad.get("site_status") or "ACTIVE",
                "is_operable": True,
                "attribution_mode": ad.get("attribution_mode") or "BOUND_VERIFIED",
                "ad_id": ad["ad_id"],
                "ad_name": ad["ad_name"],
                "campaign_name": ad["campaign_name"],
                "site_id": ad["site_id"],
                "global_cr_id": ad["global_cr_id"],
                "country_code": ad["country_code"],
                "reporting_tz": ad["reporting_tz"],
                "is_legacy_plus8": ad["is_legacy_plus8_tz"],
                "spend_usd": ad["spend_usd"],
                "qualified_intent_cnt": ad["qualified_intent_cnt"],
                "checkout_users": ad["qualified_intent_cnt"],
                "paid_orders": ad["paid_orders_cnt"],
                "cpqi_usd": ad["cpqi_usd"],
                "clean_visit_rate_pct": ad["clean_visit_rate_pct"],
                "click_to_visit_pct": ad["clean_visit_rate_pct"],
                "realized_cpa_usd": ad["realized_cpa_usd"],
                "verdict_code": ad["verdict_code"],
                "verdict_badge_cn": ad["verdict_badge_cn"],
                "action_code": ad["action_code"],
                "action_label_cn": ad["action_label_cn"],
                "pill_style": _pill_style_from_verdict(ad["verdict_code"]),
                "reason_cn": ad["reason_cn"],
                "evidence_trace": ad["evidence_trace"],
            }
        )

    r_daily = list_periodic_reports(con, user_id=target_user_id, report_type="DAILY", viewer_role=viewer_role, limit=5)
    r_weekly = list_periodic_reports(con, user_id=target_user_id, report_type="WEEKLY", viewer_role=viewer_role, limit=4)
    r_monthly = list_periodic_reports(con, user_id=target_user_id, report_type="MONTHLY", viewer_role=viewer_role, limit=3)

    return {
        "header": {
            "user_id": u_row["user_id"],
            "buyer_code": u_row["buyer_code"],
            "display_name": u_row["display_name"],
            "sites": [{"site_id": s["site_id"], "site_display_name": s["site_display_name"], "daily_budget_cap_usd": s["daily_budget_cap_usd"]} for s in all_sites],
            "breakeven_cpa_usd": be_cpa,
            "range_key": rk,
            "window_pt": f"{start_pt} ~ {end_pt}",
            "clock": clock,
        },
        "kpis": kpis,
        "cpa_trend": {
            "breakeven_cpa_usd": be_cpa,
            "streak_below_breakeven_days": streak_below,
            "points": trend_series,
        },
        "four_step_funnel": four_step_funnel,
        "probe_funnel_averages": ueval["war_room"].get("probe_funnel_averages"),
        "country_market_watermarks": ueval["war_room"].get("country_market_watermarks"),
        "active_campaign_actions": active_actions,
        "dead_account_resurrections": ueval.get("dead_account_resurrections") or [],
        "battle_blueprints_1600": blueprints_1600,
        "periodic_reports": {
            "daily": r_daily,
            "weekly": r_weekly,
            "monthly": r_monthly,
        },
    }


def build_admin_overview_charts(reg: DynamicRegistry, *, days: int = 14) -> dict[str, Any]:
    """Assemble Top-3 Must-Do Bar + all 5 interactive chart datasets for Admin Executive Overview, 100% unified on `horse_race_engine`."""
    con = reg.con
    d_cnt = max(7, min(30, int(days or 14)))
    clock = get_dual_clock_status()
    end_d = date.fromisoformat(clock["pt_date"])
    start_pt = (end_d - timedelta(days=d_cnt - 1)).isoformat()

    sites = reg.list_sites(active_only=True)
    be_us = float(dynamic_breakeven_cpa(reg, "US")["breakeven_cpa_usd"])
    dual_roi = compute_dual_roi_ledger(reg)

    # Single Brain Evaluation (shared by Top-3 Must-Do & Chart 5!)
    ueval = evaluate_running_ads_unified(reg, viewer_role="ADMIN")
    lb = build_unified_leaderboard_view(reg, apply_state_transitions=False, viewer_role="ADMIN", war_room_cache=ueval["war_room"])

    # Build Admin Homepage `top3_must_do` strictly from OPERABLE & ACTIVE `ueval["operable_ads"]` + `lb["items"]` (0 dead-account commands!)
    must_do_candidates: list[tuple[int, float, dict[str, Any]]] = []
    seen_targets: set[str] = set()
    for ad in ueval["operable_ads"]:
        if ad["delivery_status"] in ("PAUSED", "ARCHIVED", "DELETED") and ad["verdict_code"] not in ("CHAMPION_PROMOTE", "MAIN_SERVING"):
            continue
        t_key = ad["global_cr_id"] or f"{ad['site_id']}:{ad['ad_id'] or ad['ad_name']}"
        if t_key in seen_targets:
            continue
        vcode = ad["verdict_code"]
        if vcode in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE"):
            prio = 1
            nav_target = "creative_perf"
        elif vcode in ("LINK_ANOMALY_HOLD", "UNBOUND_WILD"):
            prio = 2
            nav_target = "review_hub" if vcode == "LINK_ANOMALY_HOLD" else "creative_perf"
        elif vcode in ("CHAMPION_PROMOTE", "MAIN_SERVING"):
            prio = 3
            nav_target = "creative_perf"
        else:
            continue
        seen_targets.add(t_key)
        must_do_candidates.append(
            (
                prio,
                -float(ad["spend_usd"] or 0.0),
                {
                    "site_id": ad["site_id"],
                    "site_name": ad["site_name"],
                    "buyer_name": ad["buyer_name"],
                    "ad_account_id": ad.get("ad_account_id") or "",
                    "account_status": ad.get("account_status") or "ACTIVE",
                    "is_operable": True,
                    "ad_id": ad["ad_id"],
                    "ad_name": ad["ad_name"],
                    "global_cr_id": ad["global_cr_id"],
                    "spend_usd": ad["spend_usd"],
                    "cpqi_usd": ad["cpqi_usd"],
                    "clean_visit_rate_pct": ad["clean_visit_rate_pct"],
                    "paid_orders_cnt": ad["paid_orders_cnt"],
                    "verdict_code": vcode,
                    "verdict_badge_cn": ad["verdict_badge_cn"],
                    "action_code": ad["action_code"],
                    "action_label_cn": ad["action_label_cn"],
                    "reason_cn": ad["reason_cn"],
                    "nav_target": nav_target,
                },
            )
        )

    # Also ensure newly scored `CHAMPION_PROMOTE` creatives on operable sites/accounts surface in Top-3
    for cr in lb["items"]:
        if not cr.get("is_operable", True):
            continue
        cid = cr["global_cr_id"]
        if cid in seen_targets:
            continue
        if cr["verdict_code"] in ("CHAMPION_PROMOTE", "MAIN_SERVING", "FALSIFIED_STOP", "LINK_ANOMALY_HOLD"):
            seen_targets.add(cid)
            prio = 1 if cr["verdict_code"] == "FALSIFIED_STOP" else (2 if cr["verdict_code"] == "LINK_ANOMALY_HOLD" else 3)
            must_do_candidates.append(
                (
                    prio,
                    -float(cr["spend_usd"] or 0.0),
                    {
                        "site_id": cr["site_id"],
                        "site_name": cr["site_display_name"],
                        "buyer_name": cr["creator_name"],
                        "ad_account_id": cr.get("ad_account_id") or "",
                        "account_status": cr.get("account_status") or "ACTIVE",
                        "is_operable": True,
                        "ad_id": "",
                        "ad_name": cid,
                        "global_cr_id": cid,
                        "spend_usd": cr["spend_usd"],
                        "cpqi_usd": cr["cpqi_usd"],
                        "clean_visit_rate_pct": cr["clean_visit_rate_pct"],
                        "paid_orders_cnt": cr["paid_orders_cnt"],
                        "verdict_code": cr["verdict_code"],
                        "verdict_badge_cn": cr["verdict_badge_cn"],
                        "action_code": cr["unified_action_code"],
                        "action_label_cn": cr["unified_action_label_cn"],
                        "reason_cn": cr["action_guide_cn"],
                        "nav_target": "creative_perf",
                    },
                )
            )

    must_do_candidates.sort(key=lambda x: (x[0], x[1]))
    top3_must_do = [item[2] for item in must_do_candidates[:3]]

    # Chart 1: Daily Spend vs Revenue vs Net ROI (PT-aligned)
    ad_daily = con.execute(
        """
        SELECT COALESCE(settlement_date_pt, report_end_date) AS d_pt,
               site_id,
               SUM(spend_usd) AS sp
        FROM v_ad_canonical_latest
        WHERE COALESCE(settlement_date_pt, report_end_date) >= ?
        GROUP BY d_pt, site_id
        """,
        (start_pt,),
    ).fetchall()
    ord_daily = con.execute(
        """
        SELECT COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) AS d_pt,
               site_id,
               SUM(CASE WHEN payment_status='PAID' THEN gross_paid_usd ELSE 0 END) AS rev
        FROM unified_orders
        WHERE is_internal_test = 0
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) >= ?
        GROUP BY d_pt, site_id
        """,
        (start_pt,),
    ).fetchall()

    sp_by_day: dict[str, float] = {}
    rev_by_day: dict[str, float] = {}
    for r in ad_daily:
        sp_by_day[r["d_pt"]] = sp_by_day.get(r["d_pt"], 0.0) + float(r["sp"] or 0.0)
    for r in ord_daily:
        rev_by_day[r["d_pt"]] = rev_by_day.get(r["d_pt"], 0.0) + float(r["rev"] or 0.0)

    chart1_daily_trend = []
    for i in range(d_cnt):
        dk = (end_d - timedelta(days=d_cnt - 1 - i)).isoformat()
        sp = round(sp_by_day.get(dk, 0.0), 2)
        rev = round(rev_by_day.get(dk, 0.0), 2)
        roi = round(rev / sp, 2) if sp > 0 else 0.0
        chart1_daily_trend.append({"date_pt": dk, "label": dk[5:], "spend_usd": sp, "revenue_usd": rev, "net_roi": roi})

    # Chart 2: Site / Buyer Actual Blended CPA vs Breakeven Line (includes `UNATTRIBUTED_LEGACY` site-level revenue/orders!)
    chart2_site_cpa = []
    for s in sites:
        sid = s["site_id"]
        sp = float(con.execute("SELECT COALESCE(SUM(spend_usd),0) AS sp FROM v_ad_canonical_latest WHERE site_id = ?", (sid,)).fetchone()["sp"] or 0.0)
        pn = int(con.execute("SELECT COUNT(*) AS n FROM unified_orders WHERE site_id = ? AND is_internal_test = 0 AND payment_status='PAID'", (sid,)).fetchone()["n"] or 0)
        rev = float(con.execute("SELECT COALESCE(SUM(gross_paid_usd),0) AS r FROM unified_orders WHERE site_id = ? AND is_internal_test = 0 AND payment_status='PAID'", (sid,)).fetchone()["r"] or 0.0)
        cpa = round(sp / pn, 2) if pn > 0 else None
        ev = make_evidence_trace(
            summary_reason_cn=f"{s['site_display_name']}（{s.get('primary_buyer_name') or '未指派'}）：累计花费 ${sp:.2f}，实际付款 {pn} 单（营收 ${rev:.2f}），站点混合单均成本 {f'${cpa:.1f}' if cpa else '暂无实付'} vs 美区保本线 ${be_us:.0f}。",
            cited_ads=build_cited_ads(con, site_ids=[sid], limit=6),
            cited_orders=build_cited_orders(con, viewer_role="ADMIN", site_ids=[sid], breakeven_cpa_usd=be_us, limit=6),
            viewer_role="ADMIN",
        )
        chart2_site_cpa.append(
            {
                "site_id": sid,
                "label": f"{s['site_display_name']} ({s.get('primary_buyer_code') or '-'})",
                "buyer_name": s.get("primary_buyer_name") or "未指派",
                "spend_usd": round(sp, 2),
                "paid_orders": pn,
                "revenue_usd": round(rev, 2),
                "actual_cpa_usd": cpa,
                "breakeven_cpa_usd": be_us,
                "beat_breakeven": bool(cpa is not None and cpa <= be_us),
                "evidence_trace": ev,
            }
        )

    # Chart 3: Global 5-Step Funnel Waterfall (`三不用 #2`: probe visit rate strictly excludes `LEGACY_UNBOUND` missing-probe rows!)
    f_ad = con.execute(
        """
        SELECT COALESCE(SUM(impressions), 0) AS impr,
               COALESCE(SUM(link_clicks), 0) AS clk,
               COALESCE(SUM(CASE WHEN COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR landing_page_views > 0 THEN link_clicks ELSE 0 END), 0) AS probe_clk,
               COALESCE(SUM(CASE WHEN COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR landing_page_views > 0 THEN landing_page_views ELSE 0 END), 0) AS lpv
        FROM v_ad_canonical_latest
        """
    ).fetchone()
    f_ord = con.execute("SELECT COUNT(*) AS total_ord, COUNT(CASE WHEN payment_status='PAID' THEN 1 END) AS paid FROM unified_orders WHERE is_internal_test = 0").fetchone()
    f_wa = int(
        con.execute(
            "SELECT COALESCE(SUM(COALESCE(qualified_leads_cnt, 1)), 0) AS w FROM whatsapp_inquiries_ledger WHERE is_qualified_wholesale = 1"
        ).fetchone()["w"]
        or 0
    )
    impr, clk, probe_clk, raw_lpv = int(f_ad["impr"] or 0), int(f_ad["clk"] or 0), int(f_ad["probe_clk"] or 0), int(f_ad["lpv"] or 0)
    clean_lpv_tot = min(probe_clk, raw_lpv) if probe_clk > 0 else raw_lpv
    paid_tot = int(f_ord["paid"] or 0)
    chk_and_wa = max(int(f_ord["total_ord"] or 0) + f_wa, paid_tot)
    chart3_funnel = [
        {"stage": "1. 广告展示", "count": impr, "rate_from_prev_pct": 100.0},
        {"stage": "2. 链接点击", "count": clk, "rate_from_prev_pct": round(clk * 100.0 / impr, 2) if impr else 0.0},
        {"stage": "3. 洁净进站", "count": clean_lpv_tot, "rate_from_prev_pct": min(100.0, round(clean_lpv_tot * 100.0 / probe_clk, 1)) if probe_clk else None},
        {"stage": "4. 发起结账/询盘", "count": chk_and_wa, "rate_from_prev_pct": min(100.0, round(chk_and_wa * 100.0 / clean_lpv_tot, 1)) if clean_lpv_tot else None},
        {"stage": "5. 实际付款", "count": paid_tot, "rate_from_prev_pct": min(100.0, round(paid_tot * 100.0 / chk_and_wa, 1)) if chk_and_wa else 0.0},
    ]

    # Chart 4: Active SKUs 4-Quadrant Bubble Chart (`Real Market Demand Score × Active-Basis Unit Net Profit`)
    sku_demand = rank_skus_by_market_demand_and_margin(reg, country_code="US", viewer_role="ADMIN")
    priced_demand = [s for s in sku_demand["all_skus"] if s.get("has_retail_price", True) and s.get("has_cost_price", True)]
    chart4_sku_bubbles = [
        {
            "sku_code": s["sku_code"],
            "name_cn": s.get("product_full_name") or s["product_name_cn"],
            "demand_score": s["composite_score"],
            "unit_net_profit_usd": float(s.get("est_unit_net_profit_usd") or 0.0),
            "net_margin_pct": round(float(s.get("net_margin_pct") or 0.0) * 100.0, 1),
            "paid_qty": s["internal_paid_qty"],
            "external_peer_ads_cnt": s["external_peer_ads_cnt"],
            "external_heat": s["external_heat_label_cn"],
            "low_margin_warning": s["low_margin_warning"],
            "evidence_trace": s["evidence_trace"],
        }
        for s in priced_demand[:16]
    ]

    # Chart 5: Team Active Creatives Spend vs Output Concentration (100% Unified Verdict, CPQI & Action!)
    chart5_creative_dist = [
        {
            "global_cr_id": it["global_cr_id"],
            "site_display_name": it["site_display_name"],
            "buyer_code": it["buyer_code"],
            "spend_usd": it["spend_usd"],
            "paid_orders": it["paid_orders_cnt"],
            "checkout_users": it["qualified_intent_cnt"],
            "cpqi_usd": it["cpqi_usd"],
            "performance_score": it["score_personal"],
            "verdict_code": it["verdict_code"],
            "verdict_badge_cn": it["verdict_badge_cn"],
            "action_label_cn": it["unified_action_label_cn"],
            "lifecycle_label_cn": it["verdict_badge_cn"],
            "evidence_trace": it["evidence_trace"],
        }
        for it in lb["items"][:12]
    ]

    return {
        "days": d_cnt,
        "window_pt": f"{start_pt} ~ {clock['pt_date']}",
        "clock": clock,
        "dual_roi_ledger": dual_roi,
        "country_market_watermarks": ueval["war_room"].get("country_market_watermarks"),
        "dead_account_resurrections": ueval.get("dead_account_resurrections") or [],
        "breakeven_us_usd": be_us,
        "top3_must_do": top3_must_do,
        "chart1_daily_trend": chart1_daily_trend,
        "chart2_site_cpa": chart2_site_cpa,
        "chart3_funnel_waterfall": chart3_funnel,
        "chart4_sku_quadrant": chart4_sku_bubbles,
        "chart5_creative_concentration": chart5_creative_dist,
    }
