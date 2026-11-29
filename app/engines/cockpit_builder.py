"""Role-Tailored Cockpit Data Builders (`app/engines/cockpit_builder.py`).
100% Powered by `horse_race_engine.py` Single Source of Truth (ZERO custom verdict if-else forks!):
- `build_buyer_cockpit`: 6-section personal cockpit + 16:00 battle blueprint (`GET /api/me/cockpit`) with strict RBAC and COGS scrubbing.
- `build_admin_overview_charts`: Top-3 Must-Do Bar + 5 native interactive chart datasets (`GET /api/admin/overview-charts`).
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from ..ai.periodic_reporter import build_report_generation_heatmap, list_periodic_reports
from ..config.dynamic_registry import DynamicRegistry
from ..utils.tz_clock import (
    expand_store_daily_end_date,
    get_dual_clock_status,
    pt_date_range,
    pt_month_bounds,
    pt_settled_date_range,
    pt_week_bounds,
    today_pt_str,
    yesterday_pt_str,
)
from .evidence_builder import (
    build_cited_ads,
    build_cited_orders,
    build_unpaid_three_bucket_radar,
    make_evidence_trace,
)
from .horse_race_engine import (
    build_site_1600_battle_blueprints,
    build_unified_leaderboard_view,
    evaluate_running_ads_unified,
)
from .margin_and_breakeven import compute_dual_roi_ledger, dynamic_breakeven_cpa
from .sku_market_demand import rank_skus_by_market_demand_and_margin


def _resolve_range_pt(
    range_key: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[str, str, str]:
    s_in = str(start_date or "").strip()[:10]
    e_in = str(end_date or "").strip()[:10]
    if s_in and e_in and len(s_in) == 10 and len(e_in) == 10:
        if s_in > e_in:
            s_in, e_in = e_in, s_in
        return "custom", s_in, e_in
    if s_in and len(s_in) == 10:
        return "custom", s_in, s_in
    rk = (range_key or "7d_pt").strip().lower()
    today = today_pt_str()
    yday = yesterday_pt_str()
    if rk in ("today_pt", "1d", "today", "daily"):
        return "today_pt", today, today
    if rk in ("yesterday_pt", "yesterday", "yday", "yday_pt"):
        return "yesterday_pt", yday, yday
    if rk in ("weekly", "week_pt", "week"):
        _, s, e = pt_week_bounds()
        return "weekly", s, min(e, yday) if s <= yday else e
    if rk in ("30d_pt", "30d"):
        s, e = pt_settled_date_range(30)
        return "30d_pt", s, e
    if rk in ("month_pt", "month", "monthly"):
        _, s, _e = pt_month_bounds()
        return "month_pt", s, yday if yday >= s else today
    s, e = pt_settled_date_range(7)
    return "7d_pt", s, e


# Complete 14-Dim Standard Ad Metrics Catalog with实战控盘防坑 Tooltips (Prompt Section 2.1 Table)
METRICS_14D_TOOLTIPS: dict[str, dict[str, str]] = {
    "amount_spent": {
        "en_name": "Amount spent",
        "cn_name": "已花费金额",
        "formula_cn": "选定 UTC-8 区间内 SUM(spend_usd)，支持系列、广告组、单条图文下钻。",
        "tooltip_cn": "在右上角选定的时间段内，该广告系列/广告组/单条图文已烧掉多少广告费。注意它看的是账面实时消耗节奏：若预算给 USD 100 但半天只花了 USD 0.5，说明竞价没抢过别人或受众卡死了。",
    },
    "purchases": {
        "en_name": "Purchases",
        "cn_name": "购买总数",
        "formula_cn": "面板转化数 SUM(purchases_cnt)，同屏并列独立站 unified_orders 实付单数核对。",
        "tooltip_cn": "客户在独立站完成付款、并成功通过像素或服务端 CAPI 回传给 Meta 记账的成交单数。防坑点：若客户看完广告转去 WhatsApp 私域下单，或支付回调稍有延迟，面板会漏记或晚记，看盘时务必拿网站后台真实付款单二次核对。",
    },
    "cost_per_purchase": {
        "en_name": "Cost per purchase",
        "cn_name": "单次购买成本 (CPA)",
        "formula_cn": "Amount spent ÷ Purchases；当 CPA > 预警线 时强制红色高亮文本 #DC2626。",
        "tooltip_cn": "代表每买来 1 个成交客户花了多少广告费（如花 USD 120 出 3 单，CPA 就是 USD 40）。它是控盘硬红线——只要 CPA 低于预警线，这组广告就在稳定替你赚钱。",
    },
    "purchase_roas": {
        "en_name": "Purchase ROAS",
        "cn_name": "广告花费回报率",
        "formula_cn": "广告回传订单总营收 ÷ Amount spent（同步提供独立站实付口径 ROI）。",
        "tooltip_cn": "为什么有了 CPA 还要看 ROAS？因为不同客户买的单价不一样：若某组广告 CPA 高达 USD 80（看似偏贵），但买走的全是 USD 400 的多盒装大单（ROAS 达到 5.0），它其实是超级利润组，只看 CPA 就会误关。",
    },
    "landing_page_views": {
        "en_name": "Landing page views",
        "cn_name": "落地页浏览量 (LPV)",
        "formula_cn": "SUM(landing_page_views)，自动附带加载率 LPV ÷ Outbound clicks。",
        "tooltip_cn": "客户点了广告链接，并且独立站页面真正在手机上加载出来了，才算 1 次 LPV。这是照妖镜指标——若出站点击有 50 次但 LPV 只有 10 次，说明服务器太慢、跳转链路卡顿，客户还没看到商品就把网页关了。",
    },
    "adds_to_cart": {
        "en_name": "Adds to cart",
        "cn_name": "加入购物车数 (ATC)",
        "formula_cn": "SUM(adds_to_cart)，新图文未出首单前的核心早期信号。",
        "tooltip_cn": "客户进站看完产品和价格后点击“Add to Cart”的次数。在新图文刚花十几美金、还没跑出首单时，ATC 是最重要的早期信号：有加购说明图没骗人、客群精准、价格能接受，值得多给耐心；连加购都是 0 则基本没戏。",
    },
    "checkouts_initiated": {
        "en_name": "Checkouts initiated",
        "cn_name": "发起结账数 (IC)",
        "formula_cn": "SUM(checkouts_initiated)，自动计算 ATC→IC 与 IC→Purchases 两段转化。",
        "tooltip_cn": "客户从购物车点进收银台准备填地址、刷卡的次数。两段断层判法：有 ATC 却没 IC，多半是被高额运费或起订门槛吓跑了；有 IC 却没变成 Purchases，90% 是收单通道风控拒付或缺少 Apple Pay 等便捷支付方式。",
    },
    "outbound_clicks": {
        "en_name": "Outbound clicks",
        "cn_name": "出站点击数",
        "formula_cn": "SUM(outbound_clicks)，剔除站内互动水分的真实跳出点击。",
        "tooltip_cn": "客户点击图文底部的链接卡片或行动号召按钮，真正离开社交平台跳往外部独立站的点击次数。只有这个点击才有可能转化成生意。",
    },
    "unique_outbound_ctr": {
        "en_name": "CTR (link)",
        "cn_name": "链接点击率",
        "formula_cn": "链接/出站点击次数 ÷ 总曝光次数 × 100%（与 Meta 后台默认 CTR (link click-through rate) 1:1 对齐；副文案附唯一出站点击率参考）。",
        "tooltip_cn": "与 Meta 后台默认列 CTR (link click-through rate) 严格同口径（点击次数 ÷ 曝光次数），跨多组/跨多天汇总零去重误差，且与 CPM、CPC 满足严格传导关系。副文案同步给出按人头去重的唯一出站点击率供参考。",
    },
    "cost_per_outbound_click": {
        "en_name": "Cost per outbound click",
        "cn_name": "单次出站点击成本",
        "formula_cn": "Amount spent ÷ Outbound clicks，由 CPM ÷ CTR 传导决定。",
        "tooltip_cn": "代表把 1 个真实访客领进店门口花了多少钱。它由“流量底价（CPM）”除以“图文点击率（CTR）”决定——只要图文足够吸引人把点击率拉高，哪怕在美国高价区，单次进店成本也能压得很便宜。",
    },
    "cpm": {
        "en_name": "CPM",
        "cn_name": "千次展示成本",
        "formula_cn": "(Amount spent ÷ Impressions) × 1,000，同地区单日翻倍时触发预警。",
        "tooltip_cn": "广告在用户手机上每刷出来 1,000 次的收费，可理解成“商业街摊位费”。美国本土购买力强、抢量激烈，CPM 天然比波多黎各高一大截；但若同一地区某天 CPM 突然翻倍暴涨，往往是素材质量太差、受众过窄或擦边敏感词被系统惩罚性加价。",
    },
    "frequency": {
        "en_name": "Frequency",
        "cn_name": "频次",
        "formula_cn": "总展示次数 ÷ 覆盖独立人数；静态图文达 2.2 以上触发换图预警。",
        "tooltip_cn": "代表平均每个受众刷到这张图几次。数值在 1.0–1.5 说明基本都在触达新客；一旦静态图文频次爬升到 2.2–2.5 以上，同一批人反复看到死板旧图就会审美疲劳，表现为点击率下滑、CPA 抬头，提醒该换新图了。",
    },
    "quality_ranking": {
        "en_name": "Quality ranking",
        "cn_name": "质量排名",
        "formula_cn": "仅在 Ads 层级满 500 曝光时显示枚举等级，未满显示 未满 500 曝光。",
        "tooltip_cn": "把你的图文和抢同一批美国人群的同行广告做对比给出的视觉与体验体检分（Above average / Average / 低于平均后 35%·20%·10%）。掉进 Below average 说明图片模糊、铺字太满像牛皮癣或引起用户隐藏反感，系统会直接涨 CPM。",
    },
    "conversion_rate_ranking": {
        "en_name": "Conversion rate ranking",
        "cn_name": "转化率排名",
        "formula_cn": "仅在 Ads 层级满 500 曝光时显示枚举等级，未满显示 未满 500 曝光。",
        "tooltip_cn": "同样跟同行比，预估点你广告的人最终买单的概率排名。若 Unique outbound CTR 很高但 Conversion rate ranking 垫底，说明犯了“标题党/货不对板”的毛病——骗来了大量点击，但进站后没人买账。",
    },
}


def _empty_bridge_funnel_bucket() -> dict[str, Any]:
    return {
        "visitors": 0,
        "valid_visitors": 0,
        "view_content": 0,
        "add_to_cart": 0,
        "checkout": 0,
        "add_address": 0,
        "add_shipping": 0,
        "add_payment_info": 0,
        "cashier": 0,
        "orders": 0,
        "events": {
            "view_content": 0,
            "add_to_cart": 0,
            "checkout": 0,
            "add_address": 0,
            "add_shipping": 0,
            "add_payment_info": 0,
            "cashier": 0,
            "orders": 0,
        },
    }


def _add_funnel_dict(dst: dict[str, Any], src: dict[str, Any]) -> None:
    if not isinstance(src, dict):
        return
    for k in (
        "visitors",
        "valid_visitors",
        "view_content",
        "add_to_cart",
        "checkout",
        "add_address",
        "add_shipping",
        "add_payment_info",
        "cashier",
        "orders",
    ):
        dst[k] = int(dst.get(k) or 0) + max(0, int(src.get(k) or 0))
    raw_ev = src.get("events")
    if isinstance(raw_ev, dict):
        ev_dst = dst.setdefault("events", {})
        for ek in ("view_content", "add_to_cart", "checkout", "add_address", "add_shipping", "add_payment_info", "cashier", "orders"):
            ev_dst[ek] = int(ev_dst.get(ek) or 0) + max(0, int(raw_ev.get(ek) or 0))


def _aggregate_store_bridge_funnel_window(
    con: Any,
    site_ids: list[str],
    start_pt: str,
    end_pt: str,
) -> dict[str, Any]:
    """Aggregate 0.34.17 8-step funnel counts (`ad_total` & `store_total`) for `[start_pt, end_pt]`
    from `sites.store_funnel_snapshot_json.daily_totals_by_day`, falling back to `creatives_vault.store_daily_truth_json`.
    """
    ad_total = _empty_bridge_funnel_bucket()
    store_total = _empty_bridge_funnel_bucket()
    applied_tzs: list[str] = []
    has_data = False
    if not site_ids:
        return {"has_data": False, "applied_timezone": None, "ad_total": ad_total, "store_total": store_total}

    ph = ",".join("?" * len(site_ids))
    site_rows = con.execute(
        f"SELECT site_id, store_timezone, store_funnel_snapshot_json FROM sites WHERE site_id IN ({ph})",
        site_ids,
    ).fetchall()
    fallback_site_ids: list[str] = []
    for sr in site_rows:
        sid = sr["site_id"]
        site_matched = False
        if sr["store_funnel_snapshot_json"]:
            try:
                snap = json.loads(sr["store_funnel_snapshot_json"])
            except ValueError:
                snap = {}
            if isinstance(snap, dict):
                snap_tz = str(snap.get("applied_timezone") or snap.get("store_timezone") or sr["store_timezone"] or "").strip()
                if snap_tz and snap_tz not in applied_tzs:
                    applied_tzs.append(snap_tz)
                eff_end = expand_store_daily_end_date(end_pt, snap_tz) or end_pt
                d_by_day = snap.get("daily_totals_by_day")
                if isinstance(d_by_day, dict):
                    for dk, dv in d_by_day.items():
                        if not isinstance(dv, dict):
                            continue
                        d_norm = str(dk)[:10]
                        if d_norm < start_pt or d_norm > eff_end:
                            continue
                        site_matched = True
                        has_data = True
                        _add_funnel_dict(ad_total, dv.get("total") or {})
                        _add_funnel_dict(store_total, dv.get("store_total") or dv.get("total") or {})
        if not site_matched:
            fallback_site_ids.append(sid)

    if fallback_site_ids:
        f_ph = ",".join("?" * len(fallback_site_ids))
        cv_rows = con.execute(
            f"""
            SELECT cv.store_daily_truth_json, s.store_timezone
            FROM creatives_vault cv
            LEFT JOIN sites s ON s.site_id = cv.site_id
            WHERE cv.site_id IN ({f_ph})
              AND cv.store_daily_truth_json IS NOT NULL
              AND cv.lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED')
            """,
            fallback_site_ids,
        ).fetchall()
        for r in cv_rows:
            try:
                dmap = json.loads(r["store_daily_truth_json"])
            except ValueError:
                continue
            if not isinstance(dmap, dict):
                continue
            meta_tz = str(dmap.get("_meta_tz") or "").strip()
            if not meta_tz:
                for dm_p in dmap.values():
                    if isinstance(dm_p, dict) and dm_p.get("_tz"):
                        meta_tz = str(dm_p.get("_tz")).strip()
                        break
            eff_end = expand_store_daily_end_date(end_pt, meta_tz or r["store_timezone"]) or end_pt
            for dk, dm in dmap.items():
                if not isinstance(dm, dict):
                    continue
                d_norm = str(dk)[:10]
                if d_norm < start_pt or d_norm > eff_end:
                    continue
                has_data = True
                _add_funnel_dict(ad_total, dm)
                _add_funnel_dict(store_total, dm)

    return {
        "has_data": has_data,
        "applied_timezone": applied_tzs[0] if applied_tzs else None,
        "ad_total": ad_total,
        "store_total": store_total,
    }


def _summarize_unpaid_failure_reasons(unpaid_orders: list[dict[str, Any]]) -> str:
    if not unpaid_orders:
        return ""
    reason_labels = {
        "gateway_reported_failure": "通道拒付/报错",
        "order_marked_failed": "订单标为失败",
        "payment_result_unknown": "待付结果未知",
    }
    status_labels = {
        "CANCELLED": "用户取消",
        "FAILED": "支付失败",
        "UNPAID_CHECKOUT": "未付离开",
    }
    counts: dict[str, int] = {}
    for o in unpaid_orders:
        fr = str(o.get("failure_reason") or "").strip()
        sn = str(o.get("payment_status_norm") or o.get("payment_status") or "").strip().upper()
        lbl = reason_labels.get(fr) or status_labels.get(sn) or "未付款"
        counts[lbl] = counts.get(lbl, 0) + 1
    parts = [f"{k} {v}" for k, v in sorted(counts.items(), key=lambda x: -x[1])[:3]]
    return f"未付 {len(unpaid_orders)} 单（{' · '.join(parts)}）"


def _aggregate_14d_ad_metrics(
    ads_rows: list[dict[str, Any]],
    paid_orders: list[dict[str, Any]],
    *,
    warning_line_cpa: float,
    bridge_funnel: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Aggregate canonical ad rows + storefront paid orders into the 14 standard ad metrics + drill-down rows.
    Strictly zero COGS / net profit fields so BUYER payloads remain 100% cost-confidential.
    """
    tot_spend = round(sum(float(a.get("spend_usd") or 0.0) for a in ads_rows), 2)
    tot_impr = sum(int(a.get("impressions") or 0) for a in ads_rows)
    tot_reach = sum(int(a.get("reach") or 0) for a in ads_rows)
    tot_out_clicks = sum(int(a.get("outbound_clicks") or a.get("link_clicks") or 0) for a in ads_rows)
    tot_uniq_out = sum(
        int(a.get("unique_outbound_clicks") or 0) or (
            min(int(a.get("outbound_clicks") or a.get("link_clicks") or 0), int(a.get("reach") or 0))
            if int(a.get("reach") or 0) > 0
            else int(a.get("outbound_clicks") or a.get("link_clicks") or 0)
        )
        for a in ads_rows
    )
    tot_lpv = sum(int(a.get("landing_page_views") or 0) for a in ads_rows)
    tot_atc = sum(int(a.get("adds_to_cart") or 0) for a in ads_rows)
    tot_ic = sum(int(a.get("checkouts_initiated") or 0) for a in ads_rows)
    panel_purchases = sum(int(a.get("fb_purchases") or 0) for a in ads_rows)
    ad_attr_rev = round(sum(float(a.get("fb_purchase_value_usd") or 0.0) for a in ads_rows), 2)

    store_paid_cnt = len(paid_orders)
    store_gross_sales = round(sum(float(o.get("gross_paid_usd") or 0.0) for o in paid_orders), 2)

    eff_purchases = store_paid_cnt if store_paid_cnt > 0 else panel_purchases
    cpa_val = round(tot_spend / eff_purchases, 2) if (eff_purchases > 0 and tot_spend > 0.0) else None
    is_over_warn = bool(cpa_val is not None and cpa_val > warning_line_cpa)

    gross_roi = round(store_gross_sales / tot_spend, 2) if tot_spend > 0.0 else None
    panel_roas = round(ad_attr_rev / tot_spend, 2) if (tot_spend > 0.0 and ad_attr_rev > 0.0) else None
    display_roas = panel_roas if panel_roas is not None else gross_roi

    lpv_load_pct = min(100.0, round(tot_lpv * 100.0 / tot_out_clicks, 1)) if tot_out_clicks > 0 else None
    atc_to_ic_pct = min(100.0, round(tot_ic * 100.0 / tot_atc, 1)) if tot_atc > 0 else None
    ic_to_pur_pct = min(100.0, round(eff_purchases * 100.0 / tot_ic, 1)) if tot_ic > 0 else None

    reach_denom = tot_reach if tot_reach > 0 else tot_impr
    link_ctr = round(tot_out_clicks * 100.0 / tot_impr, 2) if tot_impr > 0 else None
    uniq_out_ctr = round(tot_uniq_out * 100.0 / reach_denom, 2) if reach_denom > 0 else None
    cost_per_out = round(tot_spend / tot_out_clicks, 2) if tot_out_clicks > 0 else None
    cpm_val = round(tot_spend * 1000.0 / tot_impr, 2) if tot_impr > 0 else None
    is_multi_row = len(ads_rows) > 1

    if tot_reach > 0:
        freq_val: float | None = round(tot_impr / tot_reach, 2)
    else:
        freq_rows = [float(a.get("frequency") or 0.0) for a in ads_rows if float(a.get("frequency") or 0.0) > 0]
        freq_val = round(sum(freq_rows) / len(freq_rows), 2) if freq_rows else None

    def _clean_ranking(val: Any) -> str:
        s = str(val or "").strip()
        if not s or s.lower() in {"-", "—", "none", "null", "n/a", "na", "unknown"}:
            return ""
        return s

    # Quality ranking & Conversion rate ranking: strictly show "未满 500 曝光" when impressions < 500;
    # NEVER fabricate a fake "Average" when the CSV did not include these Ads-level columns!
    if tot_impr < 500:
        qual_rank_str = "未满 500 曝光"
        conv_rank_str = "未满 500 曝光"
        qual_rank_sub = "曝光不足 500 暂不出分"
        conv_rank_sub = "曝光不足 500 暂不出分"
    else:
        q_vals = [_clean_ranking(a.get("quality_ranking")) for a in ads_rows if _clean_ranking(a.get("quality_ranking"))]
        c_vals = [_clean_ranking(a.get("conversion_rate_ranking")) for a in ads_rows if _clean_ranking(a.get("conversion_rate_ranking"))]
        qual_rank_str = q_vals[0] if q_vals else "—"
        conv_rank_str = c_vals[0] if c_vals else "—"
        qual_rank_sub = "满 500 曝光评级" if q_vals else "未导该列（仅 Ads 广告层提供）"
        conv_rank_sub = "满 500 曝光评级" if c_vals else "未导该列（仅 Ads 广告层提供）"

    def _m(
        key: str,
        display: str,
        raw: Any,
        sub_note: str = "",
        is_alert: bool = False,
        is_over_warning_line: bool = False,
    ) -> dict[str, Any]:
        meta = METRICS_14D_TOOLTIPS[key]
        return {
            "key": key,
            "en_name": meta["en_name"],
            "cn_name": meta["cn_name"],
            "label_cn": f"{meta['en_name']}（{meta['cn_name']}）",
            "display_value": display,
            "value": display,
            "raw_value": raw,
            "sub_note": sub_note,
            "sub_text": sub_note,
            "is_alert": is_alert,
            "is_over_warning_line": is_over_warning_line,
            "formula_cn": meta["formula_cn"],
            "tooltip_cn": meta["tooltip_cn"],
        }

    metrics_14d = [
        _m("amount_spent", f"${tot_spend:,.2f}", tot_spend, f"覆盖 {len(ads_rows)} 条 canonical 快照"),
        _m("purchases", f"{panel_purchases} 单", panel_purchases, f"独立站实付核对：{store_paid_cnt} 单"),
        _m(
            "cost_per_purchase",
            f"${cpa_val:.2f}" if cpa_val is not None else "—",
            cpa_val,
            (f"超出预警线 ${warning_line_cpa:.0f}" if is_over_warn else f"预警线 ${warning_line_cpa:.0f}"),
            is_alert=is_over_warn,
            is_over_warning_line=is_over_warn,
        ),
        _m(
            "purchase_roas",
            f"{display_roas:.2f}x" if display_roas is not None else "—",
            display_roas,
            f"独立站实付 ROI：{f'{gross_roi:.2f}x' if gross_roi is not None else '—'}",
        ),
        _m(
            "landing_page_views",
            f"{tot_lpv:,}",
            tot_lpv,
            f"页面加载率：{f'{lpv_load_pct:.1f}%' if lpv_load_pct is not None else '—'}",
            is_alert=bool(lpv_load_pct is not None and tot_out_clicks >= 15 and lpv_load_pct < 65.0),
        ),
        _m(
            "adds_to_cart",
            f"{tot_atc:,}",
            tot_atc,
            (
                (
                    f"独立站实测：{int((bridge_funnel or {}).get('ad_total', {}).get('add_to_cart') or 0)} 人加购"
                    + (
                        f"（{int(((bridge_funnel or {}).get('ad_total', {}).get('events') or {}).get('add_to_cart') or 0)} 次）"
                        if int(((bridge_funnel or {}).get("ad_total", {}).get("events") or {}).get("add_to_cart") or 0)
                        > int((bridge_funnel or {}).get("ad_total", {}).get("add_to_cart") or 0)
                        else ""
                    )
                )
                if (bridge_funnel and bridge_funnel.get("has_data") and int(bridge_funnel.get("ad_total", {}).get("add_to_cart") or 0) > 0)
                else "新图文首单前核心早期信号"
            ),
        ),
        _m(
            "checkouts_initiated",
            f"{tot_ic:,}",
            tot_ic,
            (
                (
                    f"独立站进结账：{int((bridge_funnel or {}).get('ad_total', {}).get('checkout') or 0)} 人"
                    + (
                        f"（{int(((bridge_funnel or {}).get('ad_total', {}).get('events') or {}).get('checkout') or 0)} 次）"
                        if int(((bridge_funnel or {}).get("ad_total", {}).get("events") or {}).get("checkout") or 0)
                        > int((bridge_funnel or {}).get("ad_total", {}).get("checkout") or 0)
                        else ""
                    )
                    + (
                        " · 面板仅计入收银台"
                        if tot_ic == 0
                        else f" · IC→买单 {f'{ic_to_pur_pct:.1f}%' if ic_to_pur_pct is not None else '—'}"
                    )
                )
                if (bridge_funnel and bridge_funnel.get("has_data") and int(bridge_funnel.get("ad_total", {}).get("checkout") or 0) > 0)
                else f"ATC→IC {f'{atc_to_ic_pct:.1f}%' if atc_to_ic_pct is not None else '—'} · IC→买单 {f'{ic_to_pur_pct:.1f}%' if ic_to_pur_pct is not None else '—'}"
            ),
        ),
        _m("outbound_clicks", f"{tot_out_clicks:,}", tot_out_clicks, "剔除站内互动水分的跳出点击"),
        _m(
            "unique_outbound_ctr",
            f"{link_ctr:.2f}%" if link_ctr is not None else "—",
            link_ctr,
            (
                f"点击 {tot_out_clicks:,} / 曝光 {tot_impr:,}"
                + (f" · 唯一出站 {uniq_out_ctr:.2f}%" if uniq_out_ctr is not None else "")
            ),
            is_alert=bool(link_ctr is not None and tot_impr >= 500 and link_ctr < 0.8),
        ),
        _m(
            "cost_per_outbound_click",
            f"${cost_per_out:.2f}" if cost_per_out is not None else "—",
            cost_per_out,
            "由 CPM ÷ CTR 传导决定",
        ),
        _m("cpm", f"${cpm_val:.2f}" if cpm_val is not None else "—", cpm_val, f"总曝光 {tot_impr:,}"),
        _m(
            "frequency",
            f"{freq_val:.2f}" if freq_val is not None else "—",
            freq_val,
            (
                ("多组累加参考 · " if is_multi_row else "")
                + ("≥2.2 触发换图防疲劳预警" if (freq_val is not None and freq_val >= 2.2) else "1.0–1.5 为新客健康区间")
            ),
            is_alert=bool(freq_val is not None and freq_val >= 2.2),
        ),
        _m(
            "quality_ranking",
            qual_rank_str,
            qual_rank_str if qual_rank_str != "—" else None,
            qual_rank_sub,
            is_alert="below" in qual_rank_str.lower(),
        ),
        _m(
            "conversion_rate_ranking",
            conv_rank_str,
            conv_rank_str if conv_rank_str != "—" else None,
            conv_rank_sub,
            is_alert="below" in conv_rank_str.lower(),
        ),
    ]

    # Per-entity drilldown rows (Campaign / AdSet / Ad)
    by_entity: dict[str, dict[str, Any]] = {}
    for a in ads_rows:
        ekey = f"{a.get('ad_account_id') or '-'}::{a.get('ad_id') or a.get('ad_name') or a.get('adset_name') or a.get('campaign_name_raw')}"
        b = by_entity.setdefault(
            ekey,
            {
                "site_id": a.get("site_id") or "",
                "ad_account_id": a.get("ad_account_id") or "-",
                "campaign_name": a.get("campaign_name_raw") or "-",
                "adset_name": a.get("adset_name") or "-",
                "ad_name": a.get("ad_name") or a.get("campaign_name_raw") or "-",
                "ad_id": a.get("ad_id") or "",
                "global_cr_id": a.get("global_cr_id") or "",
                "country_code": a.get("country_code") or "US",
                "spend_usd": 0.0,
                "purchases": 0,
                "fb_purchase_value_usd": 0.0,
                "impressions": 0,
                "reach": 0,
                "outbound_clicks": 0,
                "unique_outbound_clicks": 0,
                "landing_page_views": 0,
                "adds_to_cart": 0,
                "checkouts_initiated": 0,
                "quality_ranking": "",
                "conversion_rate_ranking": "",
            },
        )
        b["spend_usd"] += float(a.get("spend_usd") or 0.0)
        b["purchases"] += int(a.get("fb_purchases") or 0)
        b["fb_purchase_value_usd"] += float(a.get("fb_purchase_value_usd") or 0.0)
        b["impressions"] += int(a.get("impressions") or 0)
        b["reach"] += int(a.get("reach") or 0)
        oc = int(a.get("outbound_clicks") or a.get("link_clicks") or 0)
        b["outbound_clicks"] += oc
        b["unique_outbound_clicks"] += int(a.get("unique_outbound_clicks") or 0) or oc
        b["landing_page_views"] += int(a.get("landing_page_views") or 0)
        b["adds_to_cart"] += int(a.get("adds_to_cart") or 0)
        b["checkouts_initiated"] += int(a.get("checkouts_initiated") or 0)
        if not b["quality_ranking"] and a.get("quality_ranking"):
            b["quality_ranking"] = str(a["quality_ranking"])
        if not b["conversion_rate_ranking"] and a.get("conversion_rate_ranking"):
            b["conversion_rate_ranking"] = str(a["conversion_rate_ranking"])

    drill_rows: list[dict[str, Any]] = []
    for b in sorted(by_entity.values(), key=lambda x: -x["spend_usd"]):
        sp = round(b["spend_usd"], 2)
        pur = b["purchases"]
        imp = b["impressions"]
        rch = b["reach"] or imp
        oc = b["outbound_clicks"]
        cpa_r = round(sp / pur, 2) if (pur > 0 and sp > 0) else None
        roas_r = round(b["fb_purchase_value_usd"] / sp, 2) if (sp > 0 and b["fb_purchase_value_usd"] > 0) else None
        drill_rows.append(
            {
                **b,
                "spend_usd": sp,
                "cpa_usd": cpa_r,
                "is_over_warning_line": bool(cpa_r is not None and cpa_r > warning_line_cpa),
                "purchase_roas": roas_r,
                "lpv_load_pct": min(100.0, round(b["landing_page_views"] * 100.0 / oc, 1)) if oc > 0 else None,
                "link_ctr_pct": round(oc * 100.0 / imp, 2) if imp > 0 else None,
                "unique_outbound_ctr_pct": round(min(b["unique_outbound_clicks"], rch) * 100.0 / rch, 2) if rch > 0 else None,
                "cost_per_outbound_click": round(sp / oc, 2) if oc > 0 else None,
                "cpm_usd": round(sp * 1000.0 / imp, 2) if imp > 0 else None,
                "frequency": round(imp / b["reach"], 2) if b["reach"] > 0 else None,
                "quality_ranking": (_clean_ranking(b["quality_ranking"]) or "—") if imp >= 500 else "未满 500 曝光",
                "conversion_rate_ranking": (_clean_ranking(b["conversion_rate_ranking"]) or "—") if imp >= 500 else "未满 500 曝光",
            }
        )

    summary = {
        "spend_usd": tot_spend,
        "panel_purchases": panel_purchases,
        "store_paid_orders": store_paid_cnt,
        "gross_sales_usd": store_gross_sales,
        "ad_attributed_revenue_usd": ad_attr_rev,
        "gross_roi": gross_roi,
        "panel_roas": panel_roas,
        "cpa_usd": cpa_val,
        "warning_line_cpa_usd": warning_line_cpa,
        "is_over_warning_line": is_over_warn,
    }
    return metrics_14d, drill_rows[:50], summary


def build_cockpit_period_board(
    reg: DynamicRegistry,
    *,
    target_user_id: str,
    viewer_role: str = "BUYER",
    period: str = "daily",
    start_date: str | None = None,
    end_date: str | None = None,
    site_id: str | None = None,
) -> dict[str, Any]:
    """Build 14-Dim Period Ad Data Board (`GET /api/cockpit/period-board`: daily | weekly | monthly | custom).
    Iron Law #3: Strictly aggregates `v_ad_canonical_latest` (`DAILY_CANONICAL` only) + `unified_orders` paid revenue.
    RBAC: Strictly zero COGS / net profit / `cash_poas_ratio` fields exposed.
    """
    con = reg.con
    u_row = con.execute("SELECT * FROM users_and_buyers WHERE user_id = ?", (target_user_id,)).fetchone()
    if not u_row:
        raise ValueError(f"未找到投手账号: {target_user_id}")

    p_norm = (period or "daily").strip().lower()
    if p_norm not in ("daily", "yesterday", "yesterday_pt", "weekly", "monthly", "custom"):
        p_norm = "daily"
    rk, start_pt, end_pt = _resolve_range_pt(p_norm, start_date=start_date, end_date=end_date)

    site_ids = reg.get_user_active_site_ids(target_user_id, u_row["role"])
    if site_id and site_id.strip():
        sid = site_id.strip()
        if viewer_role != "ADMIN" and sid not in site_ids:
            raise PermissionError(f"无权查看站点 {sid} 的区间看板")
        site_ids = [sid]

    be_us = dynamic_breakeven_cpa(reg, "US", site_ids[0] if len(site_ids) == 1 else None)
    warning_line_cpa = float(be_us["breakeven_cpa_usd"])

    ads_rows: list[dict[str, Any]] = []
    paid_orders: list[dict[str, Any]] = []
    if site_ids:
        ph = ",".join("?" * len(site_ids))
        ads_rows = [
            dict(r)
            for r in con.execute(
                f"""
                SELECT v.*
                FROM v_ad_canonical_latest v
                WHERE v.site_id IN ({ph})
                  AND COALESCE(v.settlement_date_pt, v.report_end_date) BETWEEN ? AND ?
                ORDER BY v.spend_usd DESC
                """,
                [*site_ids, start_pt, end_pt],
            ).fetchall()
        ]
        paid_orders = [
            dict(r)
            for r in con.execute(
                f"""
                SELECT order_id, site_id, attributed_cr_id, country_code, payment_status, gross_paid_usd, settlement_date_pt, created_at_gmt
                FROM unified_orders
                WHERE is_internal_test = 0
                  AND payment_status = 'PAID'
                  AND site_id IN ({ph})
                  AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
                ORDER BY created_at_gmt DESC
                """,
                [*site_ids, start_pt, end_pt],
            ).fetchall()
        ]

    pb_bridge_funnel = _aggregate_store_bridge_funnel_window(con, site_ids, start_pt, end_pt)
    metrics_14d, drill_rows, summary = _aggregate_14d_ad_metrics(
        ads_rows,
        paid_orders,
        warning_line_cpa=warning_line_cpa,
        bridge_funnel=pb_bridge_funnel,
    )
    period_labels = {
        "daily": "每日看板",
        "yesterday": "昨日看板",
        "yesterday_pt": "昨日看板",
        "weekly": "每周看板",
        "monthly": "每月看板",
        "custom": "自定义区间看板",
    }
    return {
        "ok": True,
        "period": p_norm,
        "period_label_cn": period_labels.get(p_norm, "每日看板"),
        "range_key": rk,
        "start_date_pt": start_pt,
        "end_date_pt": end_pt,
        "window_pt": f"{start_pt} ~ {end_pt}",
        "site_ids": site_ids,
        "warning_line_cpa_usd": warning_line_cpa,
        "summary": summary,
        "metrics_14d": metrics_14d,
        "rows": drill_rows,
    }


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
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Assemble the Buyer Personal Cockpit (`GET /api/me/cockpit`):
    - 5 core KPIs (Spend, Purchases, Gross Sales Revenue, Gross ROI, Avg CPA vs 预警线 with red alert).
    - Zero subjective `综合表现分` score card and zero COGS/net profit exposure to BUYER.
    - 14-dim period ad data board + bottom 3-in-1 cabin (Running Ads + Periodic Reports + Embedded AI Chat).
    """
    con = reg.con
    u_row = con.execute("SELECT * FROM users_and_buyers WHERE user_id = ?", (target_user_id,)).fetchone()
    if not u_row:
        raise ValueError(f"未找到投手账号: {target_user_id}")

    rk, start_pt, end_pt = _resolve_range_pt(range_key, start_date=start_date, end_date=end_date)
    site_ids = reg.get_user_active_site_ids(target_user_id, u_row["role"])
    all_sites = [s for s in reg.list_sites(active_only=False) if s["site_id"] in site_ids]
    total_site_cap = round(sum(float(s.get("effective_budget_cap_usd") or s.get("daily_budget_cap_usd") or 250.0) for s in all_sites), 2)
    total_default_cap = round(sum(float(s.get("default_daily_budget_cap_usd") or s.get("daily_budget_cap_usd") or 250.0) for s in all_sites), 2)
    has_override_cap = any(s.get("admin_override_budget_cap_usd") is not None for s in all_sites)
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
            WHERE v.site_id IN ({ph})
              AND COALESCE(v.settlement_date_pt, v.report_end_date) BETWEEN ? AND ?
            ORDER BY v.spend_usd DESC
            """,
            [*site_ids, s_pt, e_pt],
        ).fetchall()
        o_rows = con.execute(
            f"""
            SELECT order_id, site_id, user_id_at_time, attributed_cr_id, customer_hash,
                   country_code, payment_status, payment_status_norm, failure_reason, payment_attempts,
                   gross_paid_usd, settlement_date_pt, created_at_gmt
            FROM unified_orders
            WHERE is_internal_test = 0
              AND site_id IN ({ph})
              AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
            ORDER BY created_at_gmt DESC
            """,
            [*site_ids, s_pt, e_pt],
        ).fetchall()
        return [dict(r) for r in a_rows], [dict(r) for r in o_rows]

    ads_rows, ord_rows = _query_ads_orders(start_pt, end_pt)
    bridge_funnel = _aggregate_store_bridge_funnel_window(con, site_ids, start_pt, end_pt)

    total_spend = round(sum(float(a["spend_usd"] or 0.0) for a in ads_rows), 2)
    total_impr = sum(int(a["impressions"] or 0) for a in ads_rows)
    total_clicks = sum(int(a["link_clicks"] or 0) for a in ads_rows)
    total_lpv = sum(int(a["landing_page_views"] or 0) for a in ads_rows)
    panel_purchases = sum(int(a.get("fb_purchases") or 0) for a in ads_rows)
    ad_attr_rev_usd = round(sum(float(a.get("fb_purchase_value_usd") or 0.0) for a in ads_rows), 2)

    paid_orders = [o for o in ord_rows if o["payment_status"] == "PAID"]
    unpaid_checkouts = [o for o in ord_rows if o["payment_status"] != "PAID"]
    unpaid_failure_summary_cn = _summarize_unpaid_failure_reasons(unpaid_checkouts)
    paid_n = len(paid_orders)
    gross_sales_usd = round(sum(float(o.get("gross_paid_usd") or 0.0) for o in paid_orders), 2)
    gross_roi = round(gross_sales_usd / total_spend, 2) if total_spend > 0.0 else None
    panel_roas = round(ad_attr_rev_usd / total_spend, 2) if (total_spend > 0.0 and ad_attr_rev_usd > 0.0) else None
    order_checkout_users = len({o["customer_hash"] for o in ord_rows})
    bridge_ad_tot = bridge_funnel["ad_total"]
    bridge_store_tot = bridge_funnel["store_total"]
    bridge_chk_users = int(bridge_ad_tot.get("checkout") or 0)
    uniq_checkout_users = max(order_checkout_users, bridge_chk_users)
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

    eff_paid_cnt = paid_n if paid_n > 0 else panel_purchases
    avg_paid_cpa = round(total_spend / eff_paid_cnt, 2) if (eff_paid_cnt > 0 and total_spend > 0.0) else None
    cpa_delta = round(be_cpa - avg_paid_cpa, 2) if avg_paid_cpa is not None else None
    is_over_warning_line = bool(avg_paid_cpa is not None and avg_paid_cpa > be_cpa)

    if site_ids:
        ph_t = ",".join("?" * len(site_ids))
        today_sp = round(
            float(
                con.execute(
                    f"""
                    SELECT COALESCE(SUM(spend_usd), 0) AS sp
                    FROM v_ad_canonical_latest
                    WHERE site_id IN ({ph_t})
                      AND COALESCE(settlement_date_pt, report_end_date) = ?
                    """,
                    [*site_ids, clock["pt_date"]],
                ).fetchone()["sp"]
                or 0.0
            ),
            2,
        )
    else:
        today_sp = 0.0
    budget_rem = round(max(0.0, total_site_cap - today_sp), 2)

    spend_label = {
        "today_pt": "今日广告花费",
        "yesterday_pt": "昨日广告花费",
        "month_pt": "本月广告花费",
        "custom": "自定义区间花费",
    }.get(rk, "近 7 天广告花费")
    cap_tag = f"主管核定上限 ${total_site_cap:g}（默认 ${total_default_cap:g}）" if has_override_cap else f"今日生效上限 ${total_site_cap:g}"

    # Exactly 5 core operating KPIs (removed `综合表现分`, added `销售额数据` & `ROI`, renamed `保本线` -> `预警线`)
    kpis = [
        {
            "key": "spend",
            "label": spend_label,
            "value": f"${total_spend:,.2f}",
            "raw_value": total_spend,
            "sub_text": f"{cap_tag} · 剩余可花 ${budget_rem:g}" + ("" if today_sp <= total_site_cap else " · 超上限提醒"),
            "status": "ok" if today_sp <= total_site_cap else "warn",
        },
        {
            "key": "paid_orders",
            "label": "实际成交单数",
            "value": f"{paid_n} 单",
            "raw_value": paid_n,
            "panel_purchases": panel_purchases,
            "sub_text": f"面板回传 {panel_purchases} 单 · 填单未付 {unpaid_uniq_users} 人 · WA 询盘 {wa_leads} 人",
            "status": "ok" if paid_n > 0 else "neutral",
        },
        {
            "key": "gross_sales",
            "label": "销售额数据",
            "value": f"${gross_sales_usd:,.2f}",
            "raw_value": gross_sales_usd,
            "ad_attributed_revenue_usd": ad_attr_rev_usd,
            "sub_text": f"独立站实付营收主口径 · 面板归因营收 ${ad_attr_rev_usd:,.2f}",
            "status": "ok" if gross_sales_usd > 0 else "neutral",
        },
        {
            "key": "roi",
            "label": "ROI（花费回报率）",
            "value": f"{gross_roi:.2f}x" if gross_roi is not None else "—",
            "raw_value": gross_roi,
            "panel_roas": panel_roas,
            "sub_text": (
                f"区间销售额 ÷ 广告花费 · 面板 ROAS {panel_roas:.2f}x"
                if panel_roas is not None
                else "区间销售额 ÷ 广告花费（无花费时显示 —）"
            ),
            "status": "ok" if (gross_roi is not None and gross_roi >= 2.0) else ("warn" if (gross_roi is not None and gross_roi < 1.0) else "neutral"),
        },
        {
            "key": "avg_cpa",
            "label": "平均每单广告费",
            "value": f"${avg_paid_cpa:.1f}" if avg_paid_cpa is not None else ("待传报表" if paid_n > 0 else "暂无成交"),
            "raw_value": avg_paid_cpa,
            "warning_line_usd": be_cpa,
            "is_over_warning_line": is_over_warning_line,
            "sub_text": (
                f"低于预警线 (${be_cpa:.0f}) ${cpa_delta:.1f}/单"
                if (cpa_delta is not None and cpa_delta >= 0)
                else (
                    f"超出预警线 (${be_cpa:.0f}) ${abs(cpa_delta):.1f}/单"
                    if cpa_delta is not None
                    else (f"已有 {paid_n} 单成交 · 上传报表后自动核算 CPA" if paid_n > 0 else f"单均广告费预警线：USD {be_cpa:.0f}")
                )
            ),
            "status": "err" if is_over_warning_line else ("ok" if (cpa_delta is not None and cpa_delta >= 0) else "neutral"),
        },
    ]

    trend_days = 14 if rk in ("30d_pt", "month_pt") else 7
    trend_end_s = end_pt if rk in ("today_pt", "yesterday_pt", "7d_pt", "30d_pt", "month_pt", "custom") else clock["settled_pt_date"]
    end_d = date.fromisoformat(trend_end_s)
    t_start = (end_d - timedelta(days=trend_days - 1)).isoformat()
    t_ads, t_ords = _query_ads_orders(t_start, trend_end_s)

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
        visits_tip = "当前时间段暂无广告数据，上传报表后自动显示"

        chk_rate_label = "待传报表" if uniq_checkout_users > 0 else "暂无数据"
        chk_bar_pct = 0
        chk_tip = "当前时间段暂无广告数据，上传报表后自动显示"
    elif is_legacy_only_traffic:
        visits_count = None
        visits_rate_label = "老网站暂未统计"
        visits_bar_pct = 0
        visits_tip = "历史老网站未统计进站人数，不拉低平均值"

        chk_rate_label = "老网站暂未统计"
        chk_bar_pct = 0
        chk_tip = "历史老网站按实付订单统计"
    else:
        visits_count = clean_lpv
        visits_rate_label = f"打开率 {visit_pct:.1f}%"
        visits_bar_pct = max(8, min(100, int(round(visit_pct)))) if clean_lpv > 0 else 0
        visits_tip = (
            "打开率偏低，先别急着关广告，找技术排查网页打开速度"
            if weakest_key == "visits"
            else "网页打开正常"
        )

        if visit_to_chk_pct is not None:
            chk_rate_label = f"结账率 {visit_to_chk_pct:.1f}%"
            chk_bar_pct = max(8, min(100, int(round(min(100.0, visit_to_chk_pct * 5.0))))) if uniq_checkout_users > 0 else 0
            chk_tip = (
                "点进来的人多，但很少去结账，建议检查价格或换更有吸引力的图"
                if weakest_key == "checkouts"
                else "进站结账正常"
            )
        else:
            chk_rate_label = "暂无进站人数"
            chk_bar_pct = 0
            chk_tip = "当前区间尚无有效进站人数"

    chk_detail_parts: list[str] = []
    if bridge_funnel.get("has_data") and (
        bridge_chk_users > 0
        or int(bridge_ad_tot.get("add_address") or 0) > 0
        or int(bridge_ad_tot.get("cashier") or 0) > 0
    ):
        chk_detail_parts.append(
            f"站端细步：填地址 {int(bridge_ad_tot.get('add_address') or 0)} → 选物流 {int(bridge_ad_tot.get('add_shipping') or 0)} → 选支付 {int(bridge_ad_tot.get('add_payment_info') or 0)} → 收银台 {int(bridge_ad_tot.get('cashier') or 0)}"
        )
        store_chk_all = int(bridge_store_tot.get("checkout") or 0)
        if store_chk_all > bridge_chk_users:
            chk_detail_parts.append(f"全站含自然/直接共 {store_chk_all} 人进结账")
    chk_detail_cn = " · ".join(chk_detail_parts)

    four_step_funnel = [
        {
            "step_key": "clicks",
            "title_cn": "1. 看到广告点进来",
            "count": total_clicks,
            "unit_cn": "次",
            "rate_label_cn": f"点击率 {ctr_pct:.2f}%" if total_impr > 0 else "暂无数据",
            "bar_pct": 100 if has_traffic else 0,
            "is_weakest": weakest_key == "clicks",
            "tip_cn": (
                "当前时间段暂无广告数据，上传报表后自动显示"
                if not has_traffic
                else ("点广告的人偏少，建议换更吸睛的新图" if weakest_key == "clicks" else "图片吸引力正常")
            ),
            "detail_cn": "",
        },
        {
            "step_key": "visits",
            "title_cn": "2. 成功打开网站",
            "count": visits_count,
            "unit_cn": "人",
            "rate_label_cn": visits_rate_label,
            "bar_pct": visits_bar_pct,
            "is_weakest": weakest_key == "visits",
            "tip_cn": visits_tip,
            "detail_cn": (
                f"独立站实测看品 {int(bridge_ad_tot.get('view_content') or 0)} 人 · 加购 {int(bridge_ad_tot.get('add_to_cart') or 0)} 人"
                if (bridge_funnel.get("has_data") and (int(bridge_ad_tot.get("view_content") or 0) > 0 or int(bridge_ad_tot.get("add_to_cart") or 0) > 0))
                else ""
            ),
        },
        {
            "step_key": "checkouts",
            "title_cn": "3. 去填单准备结账",
            "count": uniq_checkout_users,
            "unit_cn": "人",
            "rate_label_cn": chk_rate_label,
            "bar_pct": chk_bar_pct,
            "is_weakest": weakest_key == "checkouts",
            "tip_cn": chk_tip,
            "detail_cn": chk_detail_cn,
        },
        {
            "step_key": "paid",
            "title_cn": "4. 真正付完钱成交",
            "count": paid_n,
            "unit_cn": "单",
            "rate_label_cn": f"付款率 {chk_to_paid_pct:.1f}%" if chk_denom > 0 else ("暂无数据" if not has_traffic else "暂无结账人数"),
            "bar_pct": max(8, min(100, int(round(chk_to_paid_pct)))) if paid_n > 0 else 0,
            "is_weakest": weakest_key == "paid",
            "tip_cn": (
                "当前时间段暂无结账与付款数据"
                if chk_denom == 0
                else ("填单了但没付成，先排查网站收款是否正常" if weakest_key == "paid" else "收款付款正常")
            ),
            "detail_cn": unpaid_failure_summary_cn,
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
                "creative_spend_usd": ad.get("creative_spend_usd", ad["spend_usd"]),
                "ad_row_spend_usd": ad.get("ad_row_spend_usd", ad["spend_usd"]),
                "hours_elapsed": ad.get("hours_elapsed"),
                "hours_left_48h": ad.get("hours_left_48h"),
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

    r_daily = list_periodic_reports(con, user_id=target_user_id, report_type="DAILY", viewer_role=viewer_role, limit=30)
    r_weekly = list_periodic_reports(con, user_id=target_user_id, report_type="WEEKLY", viewer_role=viewer_role, limit=16)
    r_monthly = list_periodic_reports(con, user_id=target_user_id, report_type="MONTHLY", viewer_role=viewer_role, limit=12)
    r_heatmap = build_report_generation_heatmap(con, user_id=target_user_id, days=112)

    # Hydrate current user's AI content feedback map (`target_type::target_ref_id` -> {rating, comment_text})
    fb_rows = con.execute(
        "SELECT target_type, target_ref_id, rating, comment_text FROM ai_content_feedback WHERE user_id = ?",
        (target_user_id,),
    ).fetchall()
    feedback_map = {
        f"{r['target_type']}::{r['target_ref_id']}": {
            "rating": r["rating"],
            "comment_text": r["comment_text"] or "",
        }
        for r in fb_rows
    }

    # Build 14-dim period metrics for the currently selected range as default board snapshot
    cur_metrics_14d, cur_drill_rows, cur_summary_14d = _aggregate_14d_ad_metrics(
        ads_rows,
        paid_orders,
        warning_line_cpa=be_cpa,
        bridge_funnel=bridge_funnel,
    )

    return {
        "header": {
            "user_id": u_row["user_id"],
            "buyer_code": u_row["buyer_code"],
            "display_name": u_row["display_name"],
            "sites": [
                {
                    "site_id": s["site_id"],
                    "site_display_name": s["site_display_name"],
                    "daily_budget_cap_usd": s["effective_budget_cap_usd"],
                    "default_daily_budget_cap_usd": s["default_daily_budget_cap_usd"],
                    "admin_override_budget_cap_usd": s["admin_override_budget_cap_usd"],
                    "effective_budget_cap_usd": s["effective_budget_cap_usd"],
                }
                for s in all_sites
            ],
            "breakeven_cpa_usd": be_cpa,
            "warning_line_cpa_usd": be_cpa,
            "gross_sales_usd": gross_sales_usd,
            "gross_roi": gross_roi,
            "is_over_warning_line": is_over_warning_line,
            "range_key": rk,
            "start_date_pt": start_pt,
            "end_date_pt": end_pt,
            "window_pt": f"{start_pt} ~ {end_pt}",
            "clock": clock,
        },
        "kpis": kpis,
        "cpa_trend": {
            "breakeven_cpa_usd": be_cpa,
            "warning_line_cpa_usd": be_cpa,
            "streak_below_breakeven_days": streak_below,
            "points": trend_series,
        },
        "four_step_funnel": four_step_funnel,
        "store_funnel_bridge": bridge_funnel,
        "unpaid_failure_summary_cn": unpaid_failure_summary_cn,
        "unpaid_three_bucket_radar": build_unpaid_three_bucket_radar(con, site_ids=site_ids),
        "gateway_outage_shield": ueval["war_room"].get("gateway_outage_shield"),
        "probe_funnel_averages": ueval["war_room"].get("probe_funnel_averages"),
        "country_market_watermarks": ueval["war_room"].get("country_market_watermarks"),
        "period_board": {
            "period": "daily" if rk in ("today_pt", "yesterday_pt") else ("monthly" if rk == "month_pt" else ("custom" if rk == "custom" else "weekly")),
            "period_label_cn": {
                "today_pt": "今日（美西）",
                "yesterday_pt": "昨日（美西）",
                "7d_pt": "近 7 天",
                "30d_pt": "近 30 天",
                "month_pt": "本月",
                "custom": "自定义区间",
            }.get(rk, "近 7 天"),
            "range_key": rk,
            "start_date_pt": start_pt,
            "end_date_pt": end_pt,
            "window_pt": f"{start_pt} ~ {end_pt}",
            "warning_line_cpa_usd": be_cpa,
            "summary": cur_summary_14d,
            "metrics_14d": cur_metrics_14d,
            "rows": cur_drill_rows,
        },
        "active_campaign_actions": active_actions,
        "dead_account_resurrections": ueval.get("dead_account_resurrections") or [],
        "battle_blueprints_1600": blueprints_1600,
        "periodic_reports": {
            "daily": r_daily,
            "weekly": r_weekly,
            "monthly": r_monthly,
            "heatmap": r_heatmap,
        },
        "feedback_map": feedback_map,
    }


def build_admin_overview_charts(
    reg: DynamicRegistry,
    *,
    days: int = 14,
    range_key: str | None = None,
) -> dict[str, Any]:
    """Assemble Top-3 Must-Do Bar + window KPIs + all 5 interactive chart datasets for Admin Executive Overview, 100% unified on `horse_race_engine`."""
    con = reg.con
    clock = get_dual_clock_status()
    raw_rk = str(range_key or "").strip().lower()
    if raw_rk in ("today", "today_pt", "1d", "daily"):
        rk = "today_pt"
        d_cnt = 1
        end_pt = clock["pt_date"]
        start_pt = end_pt
        end_d = date.fromisoformat(end_pt)
        range_label_cn = "今日"
        status_badge_cn = "美西今日盘中 · 未日结"
        trend_days = 7
        trend_end_d = end_d
        trend_start_pt = (trend_end_d - timedelta(days=6)).isoformat()
        trend_end_pt = trend_end_d.isoformat()
        is_today_intraday = True
    elif raw_rk in ("yesterday", "yesterday_pt", "yday", "yday_pt"):
        rk = "yesterday_pt"
        d_cnt = 1
        end_pt = clock["settled_pt_date"]
        start_pt = end_pt
        end_d = date.fromisoformat(end_pt)
        range_label_cn = "昨日"
        status_badge_cn = "美西昨日已日结 · T-1"
        trend_days = 7
        trend_end_d = end_d
        trend_start_pt = (trend_end_d - timedelta(days=6)).isoformat()
        trend_end_pt = trend_end_d.isoformat()
        is_today_intraday = False
    else:
        if raw_rk in ("7d", "7d_pt"):
            d_cnt = 7
        elif raw_rk in ("30d", "30d_pt"):
            d_cnt = 30
        elif raw_rk in ("14d", "14d_pt"):
            d_cnt = 14
        else:
            d_cnt = max(7, min(30, int(days or 14)))
        rk = f"{d_cnt}d_pt"
        end_d = date.fromisoformat(clock["settled_pt_date"])
        end_pt = end_d.isoformat()
        start_pt = (end_d - timedelta(days=d_cnt - 1)).isoformat()
        range_label_cn = f"近 {d_cnt} 天"
        status_badge_cn = "已结算口径 · 截至昨日 T-1"
        trend_days = d_cnt
        trend_end_d = end_d
        trend_start_pt = start_pt
        trend_end_pt = end_pt
        is_today_intraday = False

    sites = reg.list_sites(active_only=True)
    site_ids_active = [s["site_id"] for s in sites]
    be_us = float(dynamic_breakeven_cpa(reg, "US")["breakeven_cpa_usd"])
    dual_roi = compute_dual_roi_ledger(reg)

    # Single Brain Evaluation (shared by Top-3 Must-Do & Chart 5!)
    ueval = evaluate_running_ads_unified(reg, viewer_role="ADMIN")
    lb = build_unified_leaderboard_view(reg, apply_state_transitions=False, viewer_role="ADMIN", war_room_cache=ueval["war_room"])

    # Build Admin Homepage `top3_must_do` strictly from OPERABLE & ACTIVE `ueval["operable_ads"]` + `lb["items"]` (0 dead-account commands!)
    must_do_candidates: list[tuple[int, float, dict[str, Any]]] = []
    seen_targets: set[str] = set()
    for ad in ueval["operable_ads"]:
        if ad.get("is_already_stopped") or ad["verdict_code"] in ("ALREADY_STOPPED", "ALREADY_STOPPED_ARCHIVE"):
            continue
        if float(ad.get("spend_usd") or 0.0) <= 0.0 and float(ad.get("ad_row_spend_usd") or 0.0) <= 0.0:
            continue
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
        if not cr.get("is_operable", True) or cr.get("is_delivery_stopped") or cr["verdict_code"] == "ALREADY_STOPPED":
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

    # Window-scoped KPI ledger (syncs top 4 Hero KPI cards to 今日 / 昨日 / 近 7/14/30 天 while preserving cumulative `dual_roi_ledger`!)
    w_ord = con.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN order_source IN ('STORE_1ST','STORE_REPEAT') AND payment_status='PAID' THEN gross_paid_usd ELSE 0 END), 0) AS store_paid_usd,
            COALESCE(SUM(CASE WHEN order_source IN ('WHATSAPP_RESCUE','WHATSAPP_REPEAT') AND payment_status='PAID' THEN gross_paid_usd ELSE 0 END), 0) AS wa_paid_usd,
            COALESCE(SUM(CASE WHEN payment_status='PAID' THEN gross_paid_usd ELSE 0 END), 0) AS total_paid_usd,
            COALESCE(SUM(CASE WHEN payment_status='PAID' THEN acct_net_profit_usd ELSE 0 END), 0) AS total_acct_profit_usd,
            COUNT(CASE WHEN payment_status='PAID' THEN 1 END) AS paid_orders_cnt
        FROM unified_orders
        WHERE is_internal_test = 0
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        (start_pt, end_pt),
    ).fetchone()
    if is_today_intraday:
        w_ad_rows = con.execute(
            """
            WITH ranked_today AS (
                SELECT site_id, ad_account_id, spend_usd, impressions, link_clicks, landing_page_views, attribution_mode,
                       ROW_NUMBER() OVER (
                           PARTITION BY site_id, ad_account_id, COALESCE(NULLIF(ad_id, ''), ad_name, campaign_name_raw), country_code
                           ORDER BY snapshot_id DESC
                       ) AS rn
                FROM ad_insights_snapshots
                WHERE COALESCE(settlement_date_pt, report_end_date) = ?
            )
            SELECT r.site_id,
                   r.ad_account_id,
                   COALESCE(SUM(r.spend_usd), 0) AS sp,
                   COALESCE(l.topup_fee_rate, 0.05) AS topup_fee_rate
            FROM ranked_today r
            LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = r.ad_account_id
            WHERE r.rn = 1
            GROUP BY r.site_id, r.ad_account_id
            """,
            (end_pt,),
        ).fetchall()
    else:
        w_ad_rows = con.execute(
            """
            SELECT v.site_id,
                   v.ad_account_id,
                   COALESCE(SUM(v.spend_usd), 0) AS sp,
                   COALESCE(l.topup_fee_rate, 0.05) AS topup_fee_rate
            FROM v_ad_canonical_latest v
            LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
            WHERE COALESCE(v.settlement_date_pt, v.report_end_date) BETWEEN ? AND ?
            GROUP BY v.site_id, v.ad_account_id
            """,
            (start_pt, end_pt),
        ).fetchall()
    w_csv_spend = round(sum(float(r["sp"] or 0.0) for r in w_ad_rows), 2)
    w_spend_with_fee = round(sum(float(r["sp"] or 0.0) * (1.0 + float(r["topup_fee_rate"] or 0.05)) for r in w_ad_rows), 2)
    w_spend_by_site: dict[str, float] = {}
    for r in w_ad_rows:
        w_spend_by_site[str(r["site_id"])] = round(w_spend_by_site.get(str(r["site_id"]), 0.0) + float(r["sp"] or 0.0), 2)
    w_active_spend_sites_cnt = sum(1 for v in w_spend_by_site.values() if v > 0)
    w_store_paid = round(float(w_ord["store_paid_usd"] or 0.0), 2)
    w_wa_paid = round(float(w_ord["wa_paid_usd"] or 0.0), 2)
    w_total_paid = round(float(w_ord["total_paid_usd"] or 0.0), 2)
    w_paid_cnt = int(w_ord["paid_orders_cnt"] or 0)
    w_acct_profit = float(w_ord["total_acct_profit_usd"] or 0.0)
    w_gross_roi = round(w_total_paid / w_csv_spend, 2) if w_csv_spend > 0 else None
    w_true_roi = round(w_total_paid / w_spend_with_fee, 2) if w_spend_with_fee > 0 else None
    w_avg_cpa = round(w_csv_spend / w_paid_cnt, 2) if (w_paid_cnt > 0 and w_csv_spend > 0) else None
    w_est_net_profit = round(w_acct_profit - w_spend_with_fee, 2)
    w_bridge = _aggregate_store_bridge_funnel_window(con, site_ids_active, start_pt, end_pt) if site_ids_active else {"has_data": False, "ad_total": {}, "store_total": {}}
    window_kpi_ledger = {
        "range_key": rk,
        "range_label_cn": range_label_cn,
        "window_pt": start_pt if start_pt == end_pt else f"{start_pt} ~ {end_pt}",
        "store_paid_usd": w_store_paid,
        "wa_paid_usd": w_wa_paid,
        "total_paid_usd": w_total_paid,
        "paid_orders_cnt": w_paid_cnt,
        "total_csv_spend_usd": w_csv_spend,
        "spend_with_fee_usd": w_spend_with_fee,
        "active_spend_sites_cnt": w_active_spend_sites_cnt,
        "gross_roi": w_gross_roi,
        "true_window_roi": w_true_roi,
        "avg_cpa_usd": w_avg_cpa,
        "est_net_profit_usd": w_est_net_profit,
        "bridge_ad_funnel": (w_bridge.get("ad_total") or {}) if w_bridge.get("has_data") else {},
        "bridge_store_funnel": (w_bridge.get("store_total") or {}) if w_bridge.get("has_data") else {},
    }

    # Chart 1: Daily Spend vs Revenue vs Net ROI (PT-aligned; keeps 7-day trend context on single-day views!)
    ad_daily = con.execute(
        """
        SELECT COALESCE(settlement_date_pt, report_end_date) AS d_pt,
               site_id,
               SUM(spend_usd) AS sp
        FROM v_ad_canonical_latest
        WHERE COALESCE(settlement_date_pt, report_end_date) BETWEEN ? AND ?
        GROUP BY d_pt, site_id
        """,
        (trend_start_pt, trend_end_pt),
    ).fetchall()
    ord_daily = con.execute(
        """
        SELECT COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) AS d_pt,
               site_id,
               SUM(CASE WHEN payment_status='PAID' THEN gross_paid_usd ELSE 0 END) AS rev
        FROM unified_orders
        WHERE is_internal_test = 0
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        GROUP BY d_pt, site_id
        """,
        (trend_start_pt, trend_end_pt),
    ).fetchall()

    sp_by_day: dict[str, float] = {}
    rev_by_day: dict[str, float] = {}
    for r in ad_daily:
        sp_by_day[r["d_pt"]] = sp_by_day.get(r["d_pt"], 0.0) + float(r["sp"] or 0.0)
    if is_today_intraday and w_csv_spend > 0 and sp_by_day.get(end_pt, 0.0) <= 0:
        sp_by_day[end_pt] = w_csv_spend
    for r in ord_daily:
        rev_by_day[r["d_pt"]] = rev_by_day.get(r["d_pt"], 0.0) + float(r["rev"] or 0.0)

    chart1_daily_trend = []
    for i in range(trend_days):
        dk = (trend_end_d - timedelta(days=trend_days - 1 - i)).isoformat()
        sp = round(sp_by_day.get(dk, 0.0), 2)
        rev = round(rev_by_day.get(dk, 0.0), 2)
        roi = round(rev / sp, 2) if sp > 0 else 0.0
        chart1_daily_trend.append({"date_pt": dk, "label": dk[5:], "spend_usd": sp, "revenue_usd": rev, "net_roi": roi})

    # Chart 2: Site / Buyer Paid Orders & Blended CPA vs Breakeven Line (aligned to top PT window `start_pt..end_pt`)
    chart2_site_cpa = []
    for s in sites:
        sid = s["site_id"]
        sp = float(w_spend_by_site.get(sid, 0.0))
        ord_row = con.execute(
            """
            SELECT COUNT(*) AS n, COALESCE(SUM(gross_paid_usd), 0) AS r
            FROM unified_orders
            WHERE site_id = ?
              AND is_internal_test = 0
              AND payment_status = 'PAID'
              AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
            """,
            (sid, start_pt, end_pt),
        ).fetchone()
        pn = int(ord_row["n"] or 0)
        rev = float(ord_row["r"] or 0.0)
        cpa = round(sp / pn, 2) if (pn > 0 and sp > 0) else None
        roi = round(rev / sp, 2) if sp > 0 else None
        ev = make_evidence_trace(
            summary_reason_cn=(
                f"{s['site_display_name']}（{s.get('primary_buyer_name') or '未指派'}，{start_pt} ~ {end_pt}）："
                f"实付 {pn} 单（营收 ${rev:.2f}），广告花费 ${sp:.2f}，"
                f"单均成本 {f'${cpa:.1f}' if cpa is not None else ('待传CSV' if pn > 0 else '暂无实付')} vs 美区预警线 ${be_us:.0f}。"
            ),
            cited_ads=build_cited_ads(con, site_ids=[sid], start_date_pt=start_pt, end_date_pt=end_pt, limit=6),
            cited_orders=build_cited_orders(con, viewer_role="ADMIN", site_ids=[sid], start_date_pt=start_pt, end_date_pt=end_pt, breakeven_cpa_usd=be_us, limit=6),
            viewer_role="ADMIN",
        )
        chart2_site_cpa.append(
            {
                "site_id": sid,
                "site_display_name": s["site_display_name"],
                "label": f"{s['site_display_name']} ({s.get('primary_buyer_code') or '-'})",
                "buyer_name": s.get("primary_buyer_name") or "未指派",
                "buyer_code": s.get("primary_buyer_code") or "-",
                "spend_usd": round(sp, 2),
                "paid_orders": pn,
                "revenue_usd": round(rev, 2),
                "actual_cpa_usd": cpa,
                "roi": roi,
                "breakeven_cpa_usd": be_us,
                "beat_breakeven": bool(cpa is not None and cpa <= be_us),
                "window_pt": f"{start_pt} ~ {end_pt}",
                "evidence_trace": ev,
            }
        )
    chart2_site_cpa.sort(
        key=lambda x: (-int(x["paid_orders"]), -float(x["revenue_usd"]), -float(x["spend_usd"]), str(x["site_id"]))
    )

    # Chart 3: Global 5-Step Funnel Waterfall (scoped to `[start_pt, end_pt]`, fusing WP Bridge truth when intraday!)
    if is_today_intraday:
        f_ad = con.execute(
            """
            WITH ranked_today AS (
                SELECT impressions, link_clicks, landing_page_views, attribution_mode,
                       ROW_NUMBER() OVER (
                           PARTITION BY site_id, ad_account_id, COALESCE(NULLIF(ad_id, ''), ad_name, campaign_name_raw), country_code
                           ORDER BY snapshot_id DESC
                       ) AS rn
                FROM ad_insights_snapshots
                WHERE COALESCE(settlement_date_pt, report_end_date) = ?
            )
            SELECT COALESCE(SUM(impressions), 0) AS impr,
                   COALESCE(SUM(link_clicks), 0) AS clk,
                   COALESCE(SUM(CASE WHEN COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR landing_page_views > 0 THEN link_clicks ELSE 0 END), 0) AS probe_clk,
                   COALESCE(SUM(CASE WHEN COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR landing_page_views > 0 THEN landing_page_views ELSE 0 END), 0) AS lpv
            FROM ranked_today
            WHERE rn = 1
            """,
            (end_pt,),
        ).fetchone()
    else:
        f_ad = con.execute(
            """
            SELECT COALESCE(SUM(impressions), 0) AS impr,
                   COALESCE(SUM(link_clicks), 0) AS clk,
                   COALESCE(SUM(CASE WHEN COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR landing_page_views > 0 THEN link_clicks ELSE 0 END), 0) AS probe_clk,
                   COALESCE(SUM(CASE WHEN COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR landing_page_views > 0 THEN landing_page_views ELSE 0 END), 0) AS lpv
            FROM v_ad_canonical_latest
            WHERE COALESCE(settlement_date_pt, report_end_date) BETWEEN ? AND ?
            """,
            (start_pt, end_pt),
        ).fetchone()
    f_ord = con.execute(
        """
        SELECT COUNT(*) AS total_ord,
               COUNT(CASE WHEN payment_status='PAID' THEN 1 END) AS paid
        FROM unified_orders
        WHERE is_internal_test = 0
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        (start_pt, end_pt),
    ).fetchone()
    f_wa = int(
        con.execute(
            """
            SELECT COALESCE(SUM(COALESCE(qualified_leads_cnt, 1)), 0) AS w
            FROM whatsapp_inquiries_ledger
            WHERE is_qualified_wholesale = 1
              AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
            """,
            (start_pt, end_pt),
        ).fetchone()["w"]
        or 0
    )
    impr, clk, probe_clk, raw_lpv = int(f_ad["impr"] or 0), int(f_ad["clk"] or 0), int(f_ad["probe_clk"] or 0), int(f_ad["lpv"] or 0)
    w_bf_ad = (w_bridge.get("ad_total") or {}) if w_bridge.get("has_data") else {}
    bf_valid_vis = int(w_bf_ad.get("valid_visitors") or 0)
    bf_chk = int(w_bf_ad.get("checkout") or 0)
    clean_lpv_tot = (min(probe_clk, raw_lpv) if probe_clk > 0 else raw_lpv) or bf_valid_vis
    paid_tot = int(f_ord["paid"] or 0)
    chk_and_wa = max(int(f_ord["total_ord"] or 0) + f_wa, bf_chk + f_wa, paid_tot)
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

    admin_14d_board = build_admin_14d_board(
        reg,
        start_pt=start_pt,
        end_pt=end_pt,
        window_label_cn=range_label_cn,
        sites=sites,
    )

    return {
        "days": d_cnt,
        "range_key": rk,
        "range_label_cn": range_label_cn,
        "status_badge_cn": status_badge_cn,
        "start_date_pt": start_pt,
        "end_date_pt": end_pt,
        "window_pt": f"{start_pt} ~ {end_pt}",
        "clock": clock,
        "dual_roi_ledger": dual_roi,
        "window_kpi_ledger": window_kpi_ledger,
        "country_market_watermarks": ueval["war_room"].get("country_market_watermarks"),
        "dead_account_resurrections": ueval.get("dead_account_resurrections") or [],
        "breakeven_us_usd": be_us,
        "top3_must_do": top3_must_do,
        "admin_14d_board": admin_14d_board,
        "chart1_daily_trend": chart1_daily_trend,
        "chart2_site_cpa": chart2_site_cpa,
        "chart3_funnel_waterfall": chart3_funnel,
        "chart4_sku_quadrant": chart4_sku_bubbles,
        "chart5_creative_concentration": chart5_creative_dist,
    }


def build_admin_14d_board(
    reg: DynamicRegistry,
    *,
    start_pt: str | None = None,
    end_pt: str | None = None,
    range_key: str | None = None,
    window_label_cn: str | None = None,
    sites: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the Admin Overview 14-dim standard ad metrics board:
    - `per_site`: exact same 14-dim board each buyer sees on their personal cockpit, keyed by `site_id`.
    - `all_aggregate`: team-wide sum across all active sites.
    - `all_average`: volume metrics divided by `active_data_sites_cnt` (active sites with real ad delivery or paid
      orders in the window), while rate/ratio metrics (CPA, ROAS, CTR, CPC, CPM, Frequency, LPV%) keep true weighted ratios.
    """
    con = reg.con
    clock = get_dual_clock_status()
    if not start_pt or not end_pt:
        rk_in = str(range_key or "14d").strip().lower()
        today_s = clock["pt_date"]
        y_s = clock["settled_pt_date"]
        if rk_in in ("today", "today_pt", "1d", "daily"):
            start_pt, end_pt = today_s, today_s
            window_label_cn = window_label_cn or "今日盘中（美西）"
        elif rk_in in ("yesterday", "yesterday_pt", "yday"):
            start_pt, end_pt = y_s, y_s
            window_label_cn = window_label_cn or "昨日（美西）"
        elif rk_in in ("7d", "7d_pt"):
            start_pt, end_pt = pt_settled_date_range(7)
            window_label_cn = window_label_cn or "近 7 天"
        elif rk_in in ("30d", "30d_pt"):
            start_pt, end_pt = pt_settled_date_range(30)
            window_label_cn = window_label_cn or "近 30 天"
        else:
            start_pt, end_pt = pt_settled_date_range(14)
            window_label_cn = window_label_cn or "近 14 天"
    window_label_cn = window_label_cn or f"{start_pt} ~ {end_pt}"

    active_sites = sites if sites is not None else reg.list_sites(active_only=True)
    site_ids = [s["site_id"] for s in active_sites]
    be_us = float(dynamic_breakeven_cpa(reg, "US")["breakeven_cpa_usd"])

    ads_by_site: dict[str, list[dict[str, Any]]] = {sid: [] for sid in site_ids}
    ord_by_site: dict[str, list[dict[str, Any]]] = {sid: [] for sid in site_ids}
    all_ads_rows: list[dict[str, Any]] = []
    all_paid_orders: list[dict[str, Any]] = []

    if site_ids:
        ph = ",".join("?" * len(site_ids))
        ad_q_rows = con.execute(
            f"""
            SELECT v.*
            FROM v_ad_canonical_latest v
            WHERE v.site_id IN ({ph})
              AND COALESCE(v.settlement_date_pt, v.report_end_date) BETWEEN ? AND ?
            ORDER BY v.spend_usd DESC
            """,
            [*site_ids, start_pt, end_pt],
        ).fetchall()
        if not ad_q_rows and start_pt == end_pt == clock["pt_date"]:
            ad_q_rows = con.execute(
                f"""
                WITH ranked_today AS (
                    SELECT s.*,
                           ROW_NUMBER() OVER (
                               PARTITION BY s.site_id, s.ad_account_id, COALESCE(NULLIF(s.ad_id, ''), s.ad_name, s.campaign_name_raw), s.country_code
                               ORDER BY s.snapshot_id DESC
                           ) AS rn
                    FROM ad_insights_snapshots s
                    WHERE s.site_id IN ({ph})
                      AND COALESCE(s.settlement_date_pt, s.report_end_date) = ?
                )
                SELECT * FROM ranked_today WHERE rn = 1 ORDER BY spend_usd DESC
                """,
                [*site_ids, start_pt],
            ).fetchall()
        for r in ad_q_rows:
            d = dict(r)
            all_ads_rows.append(d)
            if d.get("site_id") in ads_by_site:
                ads_by_site[d["site_id"]].append(d)

        for r in con.execute(
            f"""
            SELECT order_id, site_id, attributed_cr_id, country_code, payment_status,
                   gross_paid_usd, settlement_date_pt, created_at_gmt
            FROM unified_orders
            WHERE is_internal_test = 0
              AND payment_status = 'PAID'
              AND site_id IN ({ph})
              AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
            ORDER BY created_at_gmt DESC
            """,
            [*site_ids, start_pt, end_pt],
        ).fetchall():
            d = dict(r)
            all_paid_orders.append(d)
            if d.get("site_id") in ord_by_site:
                ord_by_site[d["site_id"]].append(d)

    per_site: dict[str, dict[str, Any]] = {}
    active_data_site_ids: list[str] = []
    for s in active_sites:
        sid = s["site_id"]
        s_ads = ads_by_site.get(sid) or []
        s_ords = ord_by_site.get(sid) or []
        s_warn_cpa = float(dynamic_breakeven_cpa(reg, "US", sid)["breakeven_cpa_usd"])
        s_bridge = _aggregate_store_bridge_funnel_window(con, [sid], start_pt, end_pt)
        m14, drills, summ = _aggregate_14d_ad_metrics(
            s_ads,
            s_ords,
            warning_line_cpa=s_warn_cpa,
            bridge_funnel=s_bridge,
        )
        s_impr_tot = sum(int(a.get("impressions") or 0) for a in s_ads)
        has_act = bool(
            float(summ.get("spend_usd") or 0.0) > 0.0
            or s_impr_tot > 0
            or int(summ.get("store_paid_orders") or 0) > 0
            or int(summ.get("panel_purchases") or 0) > 0
        )
        if has_act:
            active_data_site_ids.append(sid)
        per_site[sid] = {
            "site_id": sid,
            "site_display_name": s.get("site_display_name") or sid,
            "buyer_name": s.get("primary_buyer_name") or "未指派",
            "buyer_code": s.get("primary_buyer_code") or "-",
            "has_activity": has_act,
            "warning_line_cpa_usd": s_warn_cpa,
            "summary": summ,
            "metrics_14d": m14,
            "rows": drills,
        }

    all_bridge = _aggregate_store_bridge_funnel_window(con, site_ids, start_pt, end_pt)
    agg_m14, agg_drills, agg_summ = _aggregate_14d_ad_metrics(
        all_ads_rows,
        all_paid_orders,
        warning_line_cpa=be_us,
        bridge_funnel=all_bridge,
    )
    active_cnt = len(active_data_site_ids)
    div = max(1, active_cnt)

    def _fmt_avg_num(val: float) -> str:
        if abs(val - round(val)) < 0.05:
            return f"{int(round(val)):,}"
        return f"{val:,.1f}"

    avg_m14: list[dict[str, Any]] = []
    bridge_ad_tot = (all_bridge or {}).get("ad_total") or {}
    has_bridge_all = bool(all_bridge and all_bridge.get("has_data"))
    b_atc_u = int(bridge_ad_tot.get("add_to_cart") or 0)
    b_chk_u = int(bridge_ad_tot.get("checkout") or 0)
    tot_store_paid = len(all_paid_orders)
    tot_lpv_all = sum(int(a.get("landing_page_views") or 0) for a in all_ads_rows)
    tot_out_all = sum(int(a.get("outbound_clicks") or a.get("link_clicks") or 0) for a in all_ads_rows)
    lpv_load_all = min(100.0, round(tot_lpv_all * 100.0 / tot_out_all, 1)) if tot_out_all > 0 else None

    for item in agg_m14:
        m = dict(item)
        k = m["key"]
        raw_v = m.get("raw_value")
        if k == "amount_spent":
            tot_v = float(raw_v or 0.0)
            avg_v = round(tot_v / div, 2) if active_cnt > 0 else 0.0
            m["display_value"] = f"${avg_v:,.2f}"
            m["value"] = m["display_value"]
            m["raw_value"] = avg_v
            sub = f"按 {active_cnt} 个有数据站均摊 · 总花费 ${tot_v:,.2f}" if active_cnt > 0 else "本期暂无有消耗子站"
            m["sub_note"] = sub
            m["sub_text"] = sub
        elif k == "purchases":
            tot_v = float(raw_v or 0.0)
            avg_v = round(tot_v / div, 1) if active_cnt > 0 else 0.0
            avg_st = round(tot_store_paid / div, 1) if active_cnt > 0 else 0.0
            m["display_value"] = f"{_fmt_avg_num(avg_v)} 单"
            m["value"] = m["display_value"]
            m["raw_value"] = avg_v
            sub = f"独立站站均实付：{_fmt_avg_num(avg_st)} 单（共 {tot_store_paid} 单）"
            m["sub_note"] = sub
            m["sub_text"] = sub
        elif k == "landing_page_views":
            tot_v = float(raw_v or 0.0)
            avg_v = round(tot_v / div, 1) if active_cnt > 0 else 0.0
            m["display_value"] = _fmt_avg_num(avg_v)
            m["value"] = m["display_value"]
            m["raw_value"] = avg_v
            sub = f"加权加载率：{f'{lpv_load_all:.1f}%' if lpv_load_all is not None else '—'} · 总 LPV {int(tot_v):,}"
            m["sub_note"] = sub
            m["sub_text"] = sub
        elif k == "adds_to_cart":
            tot_v = float(raw_v or 0.0)
            avg_v = round(tot_v / div, 1) if active_cnt > 0 else 0.0
            m["display_value"] = _fmt_avg_num(avg_v)
            m["value"] = m["display_value"]
            m["raw_value"] = avg_v
            sub = (
                f"独立站站均：{_fmt_avg_num(b_atc_u / div)} 人加购 · 总加购 {int(tot_v):,}"
                if (has_bridge_all and b_atc_u > 0 and active_cnt > 0)
                else f"按 {active_cnt} 个有数据站均摊 · 总加购 {int(tot_v):,}"
            )
            m["sub_note"] = sub
            m["sub_text"] = sub
        elif k == "checkouts_initiated":
            tot_v = float(raw_v or 0.0)
            avg_v = round(tot_v / div, 1) if active_cnt > 0 else 0.0
            m["display_value"] = _fmt_avg_num(avg_v)
            m["value"] = m["display_value"]
            m["raw_value"] = avg_v
            sub = (
                f"独立站站均进结账：{_fmt_avg_num(b_chk_u / div)} 人 · 总 IC {int(tot_v):,}"
                if (has_bridge_all and b_chk_u > 0 and active_cnt > 0)
                else f"按 {active_cnt} 个有数据站均摊 · 总 IC {int(tot_v):,}"
            )
            m["sub_note"] = sub
            m["sub_text"] = sub
        elif k == "outbound_clicks":
            tot_v = float(raw_v or 0.0)
            avg_v = round(tot_v / div, 1) if active_cnt > 0 else 0.0
            m["display_value"] = _fmt_avg_num(avg_v)
            m["value"] = m["display_value"]
            m["raw_value"] = avg_v
            sub = f"按 {active_cnt} 个有数据站均摊 · 总出站点击 {int(tot_v):,}"
            m["sub_note"] = sub
            m["sub_text"] = sub
        avg_m14.append(m)

    avg_summ = dict(agg_summ)
    avg_summ["total_spend_usd"] = agg_summ["spend_usd"]
    avg_summ["total_gross_sales_usd"] = agg_summ["gross_sales_usd"]
    avg_summ["spend_usd"] = round(float(agg_summ["spend_usd"] or 0.0) / div, 2) if active_cnt > 0 else 0.0
    avg_summ["gross_sales_usd"] = round(float(agg_summ["gross_sales_usd"] or 0.0) / div, 2) if active_cnt > 0 else 0.0
    avg_summ["active_data_sites_cnt"] = active_cnt
    avg_summ["total_sites_cnt"] = len(active_sites)

    agg_summ_out = dict(agg_summ)
    agg_summ_out["active_data_sites_cnt"] = active_cnt
    agg_summ_out["total_sites_cnt"] = len(active_sites)

    return {
        "ok": True,
        "start_date_pt": start_pt,
        "end_date_pt": end_pt,
        "window_pt": f"{start_pt} ~ {end_pt}",
        "window_label_cn": window_label_cn,
        "warning_line_cpa_usd": be_us,
        "total_sites_cnt": len(active_sites),
        "active_data_sites_cnt": active_cnt,
        "active_data_site_ids": active_data_site_ids,
        "all_aggregate": {
            "summary": agg_summ_out,
            "metrics_14d": agg_m14,
            "rows": agg_drills,
        },
        "all_average": {
            "summary": avg_summ,
            "metrics_14d": avg_m14,
            "rows": agg_drills,
        },
        "per_site": per_site,
    }
