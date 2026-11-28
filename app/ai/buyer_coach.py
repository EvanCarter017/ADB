"""AI Contextual 5-Dimension Buyer Growth Diagnosis Engine (`app/ai/buyer_coach.py`).
Implements V3.1 Module 13:
- Layer 1: Assembles the buyer's 7-day PT behavioral & environmental dossier
  (operation timeline, creative output quality, daily report action commitment fulfillment rate,
  site environment baseline [pixel maturity, account tz, payment success rate], team medians, personal memories).
- Layer 2: Evaluates 5 plain-language dimensions (0–100):
  1. `stop_loss_judgment` (止损与留观判断力)
  2. `creative_craft` (新素材打磨质量)
  3. `traffic_precision` (引流人群精准度)
  4. `execution_discipline` (日常执行与待办兑现度)
  5. `scaling_rhythm` (主力放量节奏感)
- Each dimension MUST return:
  - `why_high_analysis` (🟢 分数为什么高 / 做对了什么)
  - `why_low_analysis` (🔴 分数为什么低 / 深层习惯病根)
  - `actionable_next_steps` (🎯 怎么改变这个分数)
  - `evidence_trace` (citing concrete `ad_id` / `global_cr_id` / `order_id`)
- Persists to `buyer_growth_evaluations` (same PT date updates cleanly; history powers 30-day trend).
- Graceful offline fallback with transparent note when no LLM API key is configured.
"""
from __future__ import annotations

import json
import sqlite3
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
from ..utils.tz_clock import is_legacy_plus8_timezone, pt_date_range, today_pt_str
from .llm_router import LLMRouter, scrub_pii_payload
from .memory_vault import build_domain_rules_prompt_block, build_personal_memory_prompt_block
from .periodic_reporter import compute_commitment_fulfillment_stats
from .prompt_guardrails import (
    GUARD_EPISTEMIC_HONESTY_CN,
    GUARD_OPERABILITY_AND_48H_CN,
    GUARD_PLAIN_CHINESE_CN,
    build_role_finance_guard,
)


def _assemble_7d_buyer_dossier(reg: DynamicRegistry, user_id: str, viewer_role: str = "BUYER") -> dict[str, Any]:
    con = reg.con
    b = con.execute("SELECT * FROM users_and_buyers WHERE user_id = ?", (user_id,)).fetchone()
    if not b:
        raise ValueError(f"未找到投手账号: {user_id}")
    site_ids = reg.get_user_active_site_ids(user_id, b["role"])
    start_pt, end_pt = pt_date_range(7)
    be_cpa = float(dynamic_breakeven_cpa(reg, "US")["breakeven_cpa_usd"])

    # 1. Ads & operation timeline
    ads = build_cited_ads(con, site_ids=site_ids, start_date_pt=start_pt, end_date_pt=end_pt, limit=25)
    if not ads:
        ads = build_cited_ads(con, user_id=user_id, limit=20)
    orders = build_cited_orders(con, viewer_role=viewer_role, site_ids=site_ids, start_date_pt=start_pt, end_date_pt=end_pt, breakeven_cpa_usd=be_cpa, limit=25)
    if not orders:
        orders = build_cited_orders(con, viewer_role=viewer_role, user_id=user_id, breakeven_cpa_usd=be_cpa, limit=20)
    visitors = build_cited_visitors(con, site_ids=site_ids)

    # Historical lifetime tenure totals (handover-safe via user_id_at_time!)
    tenure_snap = con.execute(
        """
        SELECT COUNT(*) AS rows_n,
               SUM(CASE
                   WHEN v.is_unregistered_wild = 1
                    AND COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
                    AND COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
                    AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
                   THEN 1 ELSE 0 END) AS wild_n,
               COALESCE(SUM(v.spend_usd), 0) AS sp
        FROM v_ad_canonical_latest v
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
        LEFT JOIN sites s ON s.site_id = v.site_id
        WHERE v.user_id_at_time = ?
        """,
        (user_id,),
    ).fetchone()
    tenure_ord = con.execute(
        """
        SELECT COUNT(CASE WHEN payment_status='PAID' THEN 1 END) AS paid_n,
               COUNT(*) AS total_n,
               COALESCE(SUM(CASE WHEN payment_status='PAID' THEN gross_paid_usd ELSE 0 END), 0) AS paid_rev
        FROM unified_orders
        WHERE user_id_at_time = ? AND is_internal_test = 0
        """,
        (user_id,),
    ).fetchone()

    # 2. Creative output quality
    cr_rows = [
        dict(r)
        for r in con.execute(
            """
            SELECT c.global_cr_id, c.site_id,
                   COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) AS site_status,
                   CASE WHEN COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING') THEN 1 ELSE 0 END AS is_operable,
                   COALESCE(c.attribution_mode, 'BOUND_VERIFIED') AS attribution_mode,
                   c.post_format, c.headline_text, c.lifecycle_state, c.alpha_score, c.ai_pre_score, c.hook_tag, c.selling_point_tag, c.created_at
            FROM creatives_vault c
            LEFT JOIN sites s ON s.site_id = c.site_id
            WHERE c.created_by_user_id = ?
              AND c.lifecycle_state NOT IN ('DRAFT', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED')
            ORDER BY c.created_at DESC LIMIT 20
            """,
            (user_id,),
        ).fetchall()
    ]
    for c_it in cr_rows:
        c_it["is_operable"] = bool(c_it.get("is_operable", 1))
        c_it["account_status"] = "ACTIVE" if c_it["is_operable"] else "LEGACY_READONLY"
    winners_cnt = sum(1 for c in cr_rows if c["lifecycle_state"] == "TOP10_ACTIVE")
    hard_blocked_cnt = sum(1 for c in cr_rows if c["lifecycle_state"] == "HARD_BLOCKED")
    valid_meta_formats = {"SINGLE_IMAGE_VIDEO", "CAROUSEL", "FLEXIBLE", "EXISTING_POST", "LINK_CARD"}
    link_card_cnt = sum(
        1
        for c in cr_rows
        if str(c.get("post_format") or "").upper() in valid_meta_formats
        and (str(c.get("headline_text") or "").strip() or str(c.get("post_format") or "").upper() == "LINK_CARD")
    )

    # 3. Daily report action commitment fulfillment rate
    rpt_rows = con.execute(
        """
        SELECT period_key, fulfillment_rate, action_commitments_json
        FROM buyer_periodic_reports
        WHERE user_id = ? AND report_type = 'DAILY' AND period_key >= ?
        ORDER BY period_key DESC LIMIT 7
        """,
        (user_id, start_pt),
    ).fetchall()
    all_rpt_acts: list[dict[str, Any]] = []
    for rr in rpt_rows:
        try:
            all_rpt_acts.extend(a for a in json.loads(rr["action_commitments_json"] or "[]") if isinstance(a, dict))
        except ValueError:
            pass
    c_stats = compute_commitment_fulfillment_stats(all_rpt_acts)
    act_total = c_stats["evaluable_total_cnt"]
    act_done = c_stats["done_cnt"]
    fulfillment_pct = round(act_done * 100.0 / act_total, 1) if act_total > 0 else None

    # 4. Site objective environment baseline (fairness calibration)
    acct_tzs = []
    if site_ids:
        ph = ",".join("?" * len(site_ids))
        acct_tzs = [
            r["account_timezone"]
            for r in con.execute(f"SELECT DISTINCT account_timezone FROM ad_accounts_ledger WHERE site_id IN ({ph})", site_ids).fetchall()
        ]
    has_legacy_plus8 = any(is_legacy_plus8_timezone(tz) for tz in acct_tzs)
    total_ord_n = int(tenure_ord["total_n"] or 0)
    paid_ord_n = int(tenure_ord["paid_n"] or 0)
    pay_success_pct = round(paid_ord_n * 100.0 / total_ord_n, 1) if total_ord_n > 0 else None
    pixel_maturity = "成熟稳定期" if paid_ord_n >= 10 else ("爬坡积累期" if paid_ord_n >= 2 else "冷启动初期")

    # 5. Team anonymized median reference + personal memories
    team_sp = con.execute("SELECT AVG(ctr_link_pct) AS med_ctr FROM v_ad_canonical_latest WHERE impressions > 100").fetchone()
    team_avg_ctr = round(float(team_sp["med_ctr"] or 2.5), 2)
    mem_block, mem_ids = build_personal_memory_prompt_block(con, user_id, limit=6)

    return {
        "user_id": user_id,
        "buyer_code": b["buyer_code"],
        "display_name": b["display_name"],
        "active_sites": site_ids,
        "window_pt": f"{start_pt} ~ {end_pt}",
        "breakeven_cpa_usd": be_cpa,
        "tenure_spend_usd": round(float(tenure_snap["sp"] or 0.0), 2),
        "tenure_paid_orders": paid_ord_n,
        "tenure_paid_revenue_usd": round(float(tenure_ord["paid_rev"] or 0.0), 2),
        "wild_unregistered_count": int(tenure_snap["wild_n"] or 0),
        "total_ad_rows": int(tenure_snap["rows_n"] or 0),
        "creatives_count": len(cr_rows),
        "winners_count": winners_cnt,
        "hard_blocked_count": hard_blocked_cnt,
        "link_card_ratio_pct": round(link_card_cnt * 100.0 / len(cr_rows), 1) if cr_rows else 100.0,
        "daily_action_fulfillment_pct": fulfillment_pct,
        "daily_actions_done": act_done,
        "daily_actions_total": act_total,
        "environment_baseline": {
            "pixel_maturity": pixel_maturity,
            "account_timezones": acct_tzs or ["America/Los_Angeles"],
            "has_legacy_plus8_account": has_legacy_plus8,
            "payment_approval_rate_pct": pay_success_pct,
            "team_avg_ctr_pct": team_avg_ctr,
        },
        "injected_memory_ids": mem_ids,
        "memory_block": mem_block,
        "cited_ads": ads,
        "cited_orders": orders,
        "cited_visitors": visitors,
        "creatives_sample": cr_rows[:8],
    }


def _evaluate_five_dimensions_contextual(dossier: dict[str, Any], viewer_role: str = "BUYER") -> list[dict[str, Any]]:
    """Build 5 plain-language dimensions with deep why-high, why-low, next-steps & per-dimension evidence_trace."""
    ads = dossier["cited_ads"]
    orders = dossier["cited_orders"]
    vis = dossier["cited_visitors"]
    be_cpa = float(dossier["breakeven_cpa_usd"])
    env = dossier["environment_baseline"]

    paid_by_cr: dict[str, int] = {}
    chk_by_cr: dict[str, int] = {}
    for o in orders:
        cid = o.get("global_cr_id") or ""
        if cid:
            chk_by_cr[cid] = chk_by_cr.get(cid, 0) + 1
            if o["payment_status"] == "PAID":
                paid_by_cr[cid] = paid_by_cr.get(cid, 0) + 1

    overburn_ads = [
        a
        for a in ads
        if a.get("is_operable", True)
        and a.get("attribution_mode", "BOUND_VERIFIED") == "BOUND_VERIFIED"
        and a["spend_usd"] >= 45.0
        and chk_by_cr.get(a.get("global_cr_id") or "", 0) == 0
        and a["fb_purchases"] == 0
    ]
    smart_hold_ads = [
        a
        for a in ads
        if a.get("is_operable", True)
        and 20.0 <= a["spend_usd"] <= 60.0
        and chk_by_cr.get(a.get("global_cr_id") or "", 0) >= 1
        and paid_by_cr.get(a.get("global_cr_id") or "", 0) == 0
    ]
    winning_ads = [a for a in ads if paid_by_cr.get(a.get("global_cr_id") or "", 0) > 0 or a["fb_purchases"] > 0]
    total_spend = sum(a["spend_usd"] for a in ads)
    paid_n = sum(1 for o in orders if o["payment_status"] == "PAID")
    realized_cpa = round(total_spend / paid_n, 2) if (paid_n > 0 and total_spend > 0.0) else None

    # Dim 1: 止损与留观判断力 (Contextual: rewards smart hold when checkout/flagship is good!)
    s1 = 84.0 - len(overburn_ads) * 14.0 + len(smart_hold_ads) * 6.0 + (4.0 if len(overburn_ads) == 0 else 0.0)
    s1 = round(max(42.0, min(96.0, s1)), 1)
    d1_high = (
        f"对已有结账意向的计划（如 {smart_hold_ads[0]['ad_name']}）没有因一时未扣款就急着误砍，展现出良好的留观盘感；且在美区环境处于【{env['pixel_maturity']}】阶段整体稳住了无效烧钱。"
        if smart_hold_ads
        else (
            f"近 7 个美西结算日内无超 $45 零结账还死扛的漏关记录（当前站点像素阶段：{env['pixel_maturity']}），止损响应干净果断。"
            if not overburn_ads
            else f"在主力计划（如 {winning_ads[0]['ad_name'] if winning_ads else '在投计划'}）上守住了转化节奏，未出现盲目全盘关停。"
        )
    )
    d1_low = (
        f"存在 {len(overburn_ads)} 条计划（如 {overburn_ads[0]['ad_name']}，花费 ${overburn_ads[0]['spend_usd']:.2f} 且 0 发起结账）超标后仍未第一时间止损，背后习惯病根是容易对“高点击但无结账”的新图抱侥幸心理。"
        if overburn_ads
        else "目前样本期暂无重大漏关，但需防范个别测试组在花费 $22–$45 区间犹豫不决、既不查进站人群也不及时做结论。"
    )
    d1_steps = [
        "每天美西 00:15–01:00 PT（北京 16:15–17:00 冬）上传结算表后，先处理所有标红【立即关停止损】计划，绝不拖到第二天。",
        "遇到单次花费到 $22–$30 还没出单的测试组，先点开【查看依据】看进站高端机型占比与是否已有发起结账，再决定留观还是关停。",
    ]

    # Dim 2: 新素材打磨质量
    s2 = 66.0 + dossier["winners_count"] * 10.0 + (8.0 if dossier["link_card_ratio_pct"] >= 80 else -6.0) - dossier["hard_blocked_count"] * 12.0
    s2 = round(max(45.0, min(97.0, s2)), 1)
    d2_high = (
        f"已产出 {dossier['winners_count']} 套跑进全队爆款榜的优质素材，且标准单图片或视频/轮播完整版式占比达 {dossier['link_card_ratio_pct']:.0f}%，画面与三槽位直购结构扎实。"
        if dossier["winners_count"] > 0
        else f"已提交 {dossier['creatives_count']} 套测试素材，版式规范度（完整三槽位直购版式占比 {dossier['link_card_ratio_pct']:.0f}%）保持稳定。"
    )
    d2_low = (
        f"近期有 {dossier['hard_blocked_count']} 次上新草稿触碰合规红线被拦截，反映出套用外部文案时缺少先走【素材解析与改优】清洗敏感词的习惯。"
        if dossier["hard_blocked_count"] > 0
        else (
            "近 7 天新图测出爆款的密度偏低，习惯病根在于新图往往只换字不换核心视觉结构，容易与站内老图同质化。"
            if dossier["winners_count"] == 0
            else "爆款素材集中于少数几套老图，新测创意迭代数量偏少，需提前准备替补防主力疲劳。"
        )
    )
    d2_steps = [
        "每次做新图前先用【素材解析与改优】对照同行长寿赢家公式，至少产出 2 种完全不同构图视角再上架。",
        "严格填满主文案、链接卡片标题、副标题三个槽位，并在首行写清透明官网价与 >=99% COA 质检背书。",
    ]

    # Dim 3: 引流人群精准度
    flag_pct = float(vis.get("flagship_device_pct") or 0.0)
    deep_pct = float(vis.get("deep_browse_pct") or 0.0)
    probed_ads = [a for a in ads if a.get("landing_page_views") is not None]
    avg_visit_pct = (
        min(100.0, round(sum(int(a["landing_page_views"] or 0) for a in probed_ads) * 100.0 / max(1, sum(int(a["link_clicks"] or 0) for a in probed_ads)), 1))
        if probed_ads
        else 78.0
    )
    s3 = 68.0 + (16.0 if flag_pct >= 65 else (8.0 if flag_pct >= 45 else -6.0)) + (8.0 if avg_visit_pct >= 75 else -8.0)
    s3 = round(max(46.0, min(96.0, s3)), 1)
    d3_high = (
        f"进站访客画像表现亮眼（{vis.get('note_cn')}），点击进站率达 {avg_visit_pct:.1f}%，说明图文把真正有消费力的客户精准筛进了网站。"
        if vis["total_n"] > 0
        else f"广告平均点击进站率达 {avg_visit_pct:.1f}%，落地页承接链路顺畅，无严重跳失。"
    )
    d3_low = (
        "部分测试图文案带促销噱头或缺少明确起订规格提示，导致进站后多页深浏览占比偏低、发起结账转化承压。"
        if deep_pct < 35.0
        else "进站人群整体优质，但仍需持续关注美区高客单州（TX/FL/CA/AZ）转化集中度，避免误投低质版位。"
    )
    d3_steps = [
        "新建广告组时严格勾选仅移动端与官方推荐版位，并在主文案前两行写明 10 支装现货与官网透明价筛掉低意向围观客。",
        "每周在【个人复盘】运行一次「进站访客质量体检」，及时剔除机房跳出异常计划。",
    ]

    # Dim 4: 日常执行与待办兑现度
    wild_n = dossier["wild_unregistered_count"]
    fulfill = dossier["daily_action_fulfillment_pct"]
    s4 = 90.0 - wild_n * 16.0 + ((fulfill - 70.0) * 0.25 if fulfill is not None else 0.0)
    s4 = round(max(38.0, min(98.0, s4)), 1)
    d4_high = (
        f"全站点广告 100% 绑定了独立站专属追踪码（0 条野计划），"
        + (f"近 7 天日报待办兑现率达 {fulfill:.1f}%（{dossier['daily_actions_done']}/{dossier['daily_actions_total']} 项已落实），执行闭环极强。" if fulfill is not None else "数据归因清晰无丢单。")
        if wild_n == 0
        else f"已按美西账期坚持导入报表核算，具备基础数据跟踪意识。"
    )
    d4_low = (
        f"当前名下存在 {wild_n} 条未绑定 Cxxxx 追踪码的广告计划，病根在于图省事直接在 Meta 后台点复制广告副本，导致出单后无法算清究竟哪张图立功。"
        if wild_n > 0
        else (
            f"近 7 天日报待办兑现率偏低（{fulfill:.1f}%），容易看完了建议却忘记在美西 00:15 PT 窗口逐项落地。"
            if (fulfill is not None and fulfill < 75.0)
            else "日常规范保持优秀；若名下仍有存量 +8 时区老户，注意在结算表核对时查看系统自动标注的时区徽标。"
        )
    )
    d4_steps = [
        f"立即把 {wild_n} 条未绑定计划在【生成投放链接 -> 未登记广告归位】中补齐绑定，严禁直接复制无码副本。" if wild_n > 0 else "每天美西 00:00 PT 后按时导表，并在【我的个人数据看板】逐条勾选完成 AI 日报待办清单。",
        "每次新建测试广告一律先在【生成投放链接】拿标准链接与广告名，并排期在美西 04:00 PT 启动。",
    ]

    # Dim 5: 主力放量节奏感
    beat_be = realized_cpa is not None and realized_cpa <= be_cpa
    s5 = 72.0 + (16.0 if beat_be else (-6.0 if realized_cpa and realized_cpa > be_cpa * 1.25 else 0.0)) + min(8.0, paid_n * 2.0)
    s5 = round(max(45.0, min(97.0, s5)), 1)
    d5_high = (
        f"近期实付 {paid_n} 单，单均付款成本 ${realized_cpa:.2f} 稳稳低于美区参考预警线（${be_cpa:.0f}），主力计划在守住站点日预算上限前提下实现了健康盈利。"
        if beat_be
        else f"严格遵守站点日预算上限，未出现盲目翻倍拉预算导致系统学习期崩盘的激进操作。"
    )
    d5_low = (
        f"近期单均付款成本（${realized_cpa:.2f}）高于预警线（${be_cpa:.0f}），反映出主力放量与测新图预算配比尚未拉开，缺少足够多已验证胜图接力。"
        if (realized_cpa is not None and not beat_be)
        else (
            "近 7 天尚未形成连续稳定出单的主力放量计划，需先集中精力打磨 1–2 套跑赢预警线的核心母本图。"
            if paid_n == 0
            else "主力放量节奏整体稳健，注意在美区周五至周日晚高峰前 24 小时提前做好预算梯度准备，避免临时猛加预算。"
        )
    )
    d5_steps = [
        "单均付款成本连续 2 天低于预警线时，在美西 00:15 PT 稳步上调主力计划预算 +20%（严禁单次翻倍）。",
        "保持主力放量计划与测新图计划分离，每周至少储备 1 套替补爆款防止主力突然衰退。",
    ]

    dims_spec = [
        ("stop_loss_judgment", "及时止损能力", s1, d1_high, d1_low, d1_steps, overburn_ads[:3] or smart_hold_ads[:3] or ads[:3]),
        ("creative_craft", "做图抓人能力", s2, d2_high, d2_low, d2_steps, winning_ads[:3] or ads[:3]),
        ("traffic_precision", "引流精准度", s3, d3_high, d3_low, d3_steps, ads[:4]),
        ("execution_discipline", "按时导表与规范", s4, d4_high, d4_low, d4_steps, ads[:3]),
        ("scaling_rhythm", "加预算节奏", s5, d5_high, d5_low, d5_steps, winning_ads[:3] or ads[:3]),
    ]

    out_dims: list[dict[str, Any]] = []
    for key, label, sc, hi, lo, steps, ref_ads in dims_spec:
        dim_trace = make_evidence_trace(
            summary_reason_cn=f"【{label}】得分 {sc} 分：{hi}",
            formula_breakdown=[{"label": label, "raw_value": f"{sc} 分", "weight": 0.20, "contribution": round(sc * 0.20, 1)}],
            cited_ads=ref_ads,
            cited_orders=orders[:5],
            cited_visitors=vis,
            cited_benchmarks=[
                {"label": "站点像素成熟度（公平校准）", "value": env["pixel_maturity"]},
                {"label": "全队平均点击率参考", "value": f"{env['team_avg_ctr_pct']}%"},
            ],
            viewer_role=viewer_role,
        )
        out_dims.append(
            {
                "dimension_key": key,
                "label_cn": label,
                "score": sc,
                "short_summary_cn": _first_short_clause(hi if sc >= 75 else lo, 20),
                "short_action_cn": _first_short_clause(steps[0] if steps else "保持当前节奏", 20),
                "why_high_analysis": hi,
                "why_low_analysis": lo,
                "actionable_next_steps": steps,
                "review_jump_prompt": f"针对我的「{label}」（当前 {sc} 分），请用大白话告诉我明天具体第一步该怎么做？",
                "evidence_trace": dim_trace,
            }
        )
    return out_dims


BEGINNER_DIM_LABELS: dict[str, str] = {
    "stop_loss_judgment": "及时止损能力",
    "creative_craft": "做图抓人能力",
    "traffic_precision": "引流精准度",
    "execution_discipline": "按时导表与规范",
    "scaling_rhythm": "加预算节奏",
}


def _first_short_clause(text: str, max_len: int = 20) -> str:
    raw = str(text or "").strip()
    if not raw:
        return ""
    for sep in ("。", "！", "!", "；", ";", "\n"):
        if sep in raw:
            part = raw.split(sep, 1)[0].strip()
            if 4 <= len(part) <= max_len + 4:
                raw = part
                break
    if len(raw) > max_len:
        for sep in ("，", ",", "：", ":"):
            if sep in raw:
                part = raw.split(sep, 1)[0].strip()
                if 4 <= len(part) <= max_len + 2:
                    return part
        return raw[:max_len].rstrip("，,、：:；;（(")
    return raw


def evaluate_buyer_growth_contextual(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    user_id: str,
    viewer_role: str = "BUYER",
    eval_date_pt: str | None = None,
) -> dict[str, Any]:
    """Run AI Contextual 5-Dimension Growth Diagnosis & persist snapshot into `buyer_growth_evaluations`."""
    reg = DynamicRegistry(con)
    dossier = _assemble_7d_buyer_dossier(reg, user_id, viewer_role=viewer_role)
    dims = _evaluate_five_dimensions_contextual(dossier, viewer_role=viewer_role)
    engine_mode = "LOCAL_RULE_FALLBACK"

    router = LLMRouter(settings)
    if router.public_status()["active"]:
        domain_rule_block = build_domain_rules_prompt_block(con, limit=8)
        coach_sys = (
            "你是并肩作战的资深多肽投流复盘搭档，正在帮一线实操投手梳理近 7 天最值得保持的优势动作和最能省钱多出首单的改进抓手。\n\n"
            f"{GUARD_PLAIN_CHINESE_CN}\n\n"
            f"{build_role_finance_guard(viewer_role)}\n\n"
            f"{GUARD_OPERABILITY_AND_48H_CN}\n\n"
            f"{GUARD_EPISTEMIC_HONESTY_CN}\n\n"
            "【搭档沟通原则】：\n"
            "- 尊重专业一线投手：自然使用 `ABO`、`CBO`、`UTC-8`、点击率、进站率等日常投放词，严禁居高临下说教，严禁在任何中文点评里输出分数（如 `X分` / `0-100`）或等级字母。\n"
            "- 若有站内首单实付但花费为 `$0`，温和提示上传对应账户最新 CSV 即可，严禁写出单均成本 `$0.00`。\n\n"
            f"{domain_rule_block}"
        )
        prompt = (
            f"{dossier['memory_block']}\n"
            f"近 7 天实盘数据（仅计首单实付）：{json.dumps(scrub_pii_payload({k: v for k, v in dossier.items() if k != 'memory_block'}), ensure_ascii=False)[:6000]}\n"
            f"待撰写点评的 5 个维度键：{json.dumps([{'dimension_key': d['dimension_key'], 'label_cn': d['label_cn']} for d in dims], ensure_ascii=False)}\n"
            "请返回严格 JSON（不要在文本里提任何打分或等级，数字进度由后端固定算法维持）：\n"
            '{"dimensions": [{"dimension_key": "...", '
            '"short_summary_cn": "1句干练实战中文点明优势或卡点（<=20字）", '
            '"short_action_cn": "1句明确可执行动作（<=20字）", '
            '"why_high_analysis": "做对了什么（<=60字）", '
            '"why_low_analysis": "可优化的实操卡点（<=60字）", '
            '"actionable_next_steps": ["下一步动作1（<=36字）", "下一步动作2（<=36字）"]}]}'
        )
        ai_res = router.generate_json(prompt, system_prompt=coach_sys, use_pro=False, reasoning_effort="low")
        if ai_res and isinstance(ai_res.get("dimensions"), list):
            by_k = {x.get("dimension_key"): x for x in ai_res["dimensions"] if isinstance(x, dict) and x.get("dimension_key")}
            for d in dims:
                upd = by_k.get(d["dimension_key"])
                if upd:
                    if upd.get("short_summary_cn"):
                        d["short_summary_cn"] = str(upd["short_summary_cn"]).strip()[:24]
                    if upd.get("short_action_cn"):
                        d["short_action_cn"] = str(upd["short_action_cn"]).strip()[:24]
                    if upd.get("why_high_analysis"):
                        d["why_high_analysis"] = str(upd["why_high_analysis"])
                    if upd.get("why_low_analysis"):
                        d["why_low_analysis"] = str(upd["why_low_analysis"])
                    if isinstance(upd.get("actionable_next_steps"), list) and upd["actionable_next_steps"]:
                        d["actionable_next_steps"] = [str(s) for s in upd["actionable_next_steps"][:3]]
                    if not upd.get("short_summary_cn"):
                        d["short_summary_cn"] = _first_short_clause(d["why_high_analysis"] if d["score"] >= 75 else d["why_low_analysis"], 20)
                    if not upd.get("short_action_cn") and d.get("actionable_next_steps"):
                        d["short_action_cn"] = _first_short_clause(d["actionable_next_steps"][0], 20)
            engine_mode = f"AI_CONTEXTUAL ({router.public_status()['engine_mode']})"

    overall = round(sum(d["score"] for d in dims) / len(dims), 1)
    date_pt = (eval_date_pt or today_pt_str())[:10]
    now = utc_now_iso()

    overall_trace = make_evidence_trace(
        summary_reason_cn=(
            f"{dossier['display_name']} {date_pt} 五维综合成长分 {overall} 分（近 7 天 PT 客观底稿 + {len(dossier['injected_memory_ids'])} 条历史个人记忆校准）。"
        ),
        formula_breakdown=[{"label": d["label_cn"], "raw_value": f"{d['score']} 分", "weight": 0.20, "contribution": round(d["score"] * 0.20, 1)} for d in dims],
        cited_ads=dossier["cited_ads"][:8],
        cited_orders=dossier["cited_orders"][:8],
        cited_visitors=dossier["cited_visitors"],
        cited_benchmarks=[
            {"label": "站点像素阶段", "value": dossier["environment_baseline"]["pixel_maturity"]},
            {"label": "历史日报待办兑现率", "value": f"{dossier['daily_action_fulfillment_pct']}%" if dossier["daily_action_fulfillment_pct"] is not None else "待累计"},
        ],
        viewer_role=viewer_role,
    )

    dossier_persist = {k: v for k, v in dossier.items() if k not in ("cited_ads", "cited_orders", "memory_block")}
    con.execute(
        """
        INSERT INTO buyer_growth_evaluations (
            user_id, eval_date_pt, overall_score, dimensions_json, dossier_json, evidence_trace_json, engine_mode, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id, eval_date_pt) DO UPDATE SET
            overall_score = excluded.overall_score,
            dimensions_json = excluded.dimensions_json,
            dossier_json = excluded.dossier_json,
            evidence_trace_json = excluded.evidence_trace_json,
            engine_mode = excluded.engine_mode,
            created_at = excluded.created_at
        """,
        (
            user_id,
            date_pt,
            overall,
            json.dumps(dims, ensure_ascii=False),
            json.dumps(dossier_persist, ensure_ascii=False),
            json.dumps(overall_trace, ensure_ascii=False),
            engine_mode,
            now,
        ),
    )
    con.commit()

    return {
        "user_id": user_id,
        "buyer_code": dossier["buyer_code"],
        "display_name": dossier["display_name"],
        "active_sites": dossier["active_sites"],
        "eval_date_pt": date_pt,
        "overall_score": overall,
        "overall_radar_score": overall,
        "tenure_spend_usd": dossier["tenure_spend_usd"],
        "tenure_paid_orders": dossier["tenure_paid_orders"],
        "tenure_paid_revenue_usd": dossier["tenure_paid_revenue_usd"],
        "wild_unregistered_count": dossier["wild_unregistered_count"],
        "winners_count": dossier["winners_count"],
        "environment_baseline": dossier["environment_baseline"],
        "engine_mode": engine_mode,
        "fallback_notice_cn": (
            "当前未配置外部大模型密钥，已由本地规则引擎基于实盘数据生成基础评估；配置 AI 模型后可开启更深度的情境高低因剖析。"
            if engine_mode == "LOCAL_RULE_FALLBACK"
            else ""
        ),
        "dimensions": dims,
        "evidence_trace": overall_trace,
        "history": get_buyer_growth_history(con, user_id, limit=30, viewer_role=viewer_role),
    }


def _scrub_dimensions_for_role(dims: list[Any], viewer_role: str = "BUYER") -> list[Any]:
    is_admin = str(viewer_role or "").upper() == "ADMIN"
    cleaned_dims: list[Any] = []
    for item in dims or []:
        if isinstance(item, dict):
            dc = dict(item)
            dk = str(dc.get("dimension_key") or "")
            if dk in BEGINNER_DIM_LABELS:
                dc["label_cn"] = BEGINNER_DIM_LABELS[dk]
            sc = float(dc.get("score") or 0)
            if not dc.get("short_summary_cn"):
                src = dc.get("why_high_analysis") if sc >= 75 else dc.get("why_low_analysis")
                dc["short_summary_cn"] = _first_short_clause(str(src or ""), 20)
            if not dc.get("short_action_cn"):
                steps = dc.get("actionable_next_steps") or []
                dc["short_action_cn"] = _first_short_clause(str(steps[0] if steps else "保持当前节奏"), 20)
            if (not is_admin) and isinstance(dc.get("evidence_trace"), dict):
                dc["evidence_trace"] = scrub_evidence_for_role(dc["evidence_trace"], viewer_role)
            cleaned_dims.append(dc)
        else:
            cleaned_dims.append(item)
    return cleaned_dims


def get_buyer_growth_history(
    con: sqlite3.Connection,
    user_id: str,
    limit: int = 30,
    viewer_role: str = "BUYER",
) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        SELECT eval_id, eval_date_pt, overall_score, dimensions_json, engine_mode, created_at
        FROM buyer_growth_evaluations
        WHERE user_id = ?
        ORDER BY eval_date_pt DESC
        LIMIT ?
        """,
        (user_id, limit),
    ).fetchall()
    out = []
    for r in reversed(rows):
        out.append(
            {
                "eval_id": r["eval_id"],
                "eval_date_pt": r["eval_date_pt"],
                "overall_score": float(r["overall_score"]),
                "dimensions": _scrub_dimensions_for_role(json.loads(r["dimensions_json"] or "[]"), viewer_role),
                "engine_mode": r["engine_mode"],
                "created_at": r["created_at"],
            }
        )
    return out


def build_buyer_radar_and_coaching(
    reg: DynamicRegistry,
    filter_user_id: str | None = None,
    *,
    settings: AppSettings | None = None,
    viewer_role: str = "ADMIN",
) -> list[dict[str, Any]]:
    """Return latest contextual 5-dim evaluation summary for every active BUYER (preserving API compatibility)."""
    where_u = "AND user_id = ?" if filter_user_id else ""
    params = (filter_user_id,) if filter_user_id else ()
    buyers = reg.con.execute(
        f"SELECT * FROM users_and_buyers WHERE role = 'BUYER' AND is_active = 1 {where_u} ORDER BY buyer_code",
        params,
    ).fetchall()

    cards: list[dict[str, Any]] = []
    for b in buyers:
        uid = b["user_id"]
        dossier = _assemble_7d_buyer_dossier(reg, uid, viewer_role=viewer_role)
        latest = reg.con.execute(
            "SELECT * FROM buyer_growth_evaluations WHERE user_id = ? ORDER BY eval_date_pt DESC LIMIT 1",
            (uid,),
        ).fetchone()
        if latest:
            dims = _scrub_dimensions_for_role(json.loads(latest["dimensions_json"] or "[]"), viewer_role)
            overall = float(latest["overall_score"])
            raw_ev = json.loads(latest["evidence_trace_json"] or "{}")
            ev_trace = scrub_evidence_for_role(raw_ev, viewer_role) if isinstance(raw_ev, dict) else {}
            eval_date = latest["eval_date_pt"]
            eng_mode = latest["engine_mode"]
        else:
            dims = _evaluate_five_dimensions_contextual(dossier, viewer_role=viewer_role)
            overall = round(sum(d["score"] for d in dims) / len(dims), 1)
            ev_trace = make_evidence_trace(
                summary_reason_cn=f"{dossier['display_name']} 综合成长分 {overall} 分",
                cited_ads=dossier["cited_ads"][:5],
                cited_orders=dossier["cited_orders"][:5],
                cited_visitors=dossier["cited_visitors"],
                viewer_role=viewer_role,
            )
            eval_date = today_pt_str()
            eng_mode = "LOCAL_RULE_FALLBACK"

        weakest = min(dims, key=lambda d: d["score"]) if dims else None
        cards.append(
            {
                "user_id": uid,
                "buyer_code": b["buyer_code"],
                "display_name": b["display_name"],
                "active_sites": dossier["active_sites"],
                "eval_date_pt": eval_date,
                "overall_score": overall,
                "overall_radar_score": overall,
                "tenure_spend_usd": dossier["tenure_spend_usd"],
                "tenure_paid_orders": dossier["tenure_paid_orders"],
                "tenure_paid_revenue_usd": dossier["tenure_paid_revenue_usd"],
                "wild_unregistered_count": dossier["wild_unregistered_count"],
                "winners_count": dossier["winners_count"],
                "daily_action_fulfillment_pct": dossier["daily_action_fulfillment_pct"],
                "environment_baseline": dossier["environment_baseline"],
                "engine_mode": eng_mode,
                "weakest_dimension": weakest["label_cn"] if weakest else "",
                "weakness_diagnosis": weakest["why_low_analysis"] if weakest else "",
                "top_action_step": (weakest["actionable_next_steps"][0] if (weakest and weakest["actionable_next_steps"]) else ""),
                "dimensions": dims,
                "evidence_trace": ev_trace,
                "history": get_buyer_growth_history(reg.con, uid, limit=30, viewer_role=viewer_role),
            }
        )
    cards.sort(key=lambda x: -x["overall_score"])
    return cards
