"""Active Interactive Review Workbench (`app/ai/review_hub.py`).
Implements V3.1 Module 9 & Module 7 integration with:
1. Deep Cross-Table Context Mounting (`ad_insights` + `creatives_vault` copy/format + per-creative 14-D visitor profiles + `unified_orders` + site/country rules).
2. Intent-First Cross-Border Peptides × Meta Andromeda Strategist Prompting + Full Multi-Turn Dialogue History.
3. Non-Thinking Fast Pre-Generation (`gpt-4.1` @ `temperature=0.2`) for Top Smart Recommendation Cards -> `<50ms` 0-wait click open!
4. Real-Time SSE Token Streaming (`stream_review_turn`) so custom/edited questions stream live with zero stateless freeze.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, AsyncIterator, Iterator

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..db.schema import connect_db
from ..engines.evidence_builder import (
    build_cited_ads,
    build_cited_orders,
    build_cited_visitors,
    make_evidence_trace,
)
from ..engines.horse_race_engine import (
    build_dynamic_target_cpa_ladder,
    build_horse_race_war_room,
    detect_cbo_fatigue_cannibals,
)
from ..engines.margin_and_breakeven import compute_dual_roi_ledger, dynamic_breakeven_cpa
from ..engines.sku_market_demand import rank_skus_by_market_demand_and_margin
from ..settings import AppSettings
from ..utils.tz_clock import get_dual_clock_status, pt_date_range, pt_settled_date_range, today_pt_str
from .llm_router import LLMRouter, scrub_pii_payload
from .memory_vault import (
    build_domain_rules_prompt_block,
    build_personal_memory_prompt_block,
    list_domain_rules,
    list_personal_memories,
    mine_domain_rule_proposals,
    upsert_auto_memory_dedup,
)
from .periodic_reporter import compute_commitment_fulfillment_stats
from .prompt_guardrails import (
    GUARD_EPISTEMIC_HONESTY_CN,
    GUARD_OPERABILITY_AND_48H_CN,
    GUARD_PEPTIDE_AD_COMPLIANCE_CN,
    GUARD_PLAIN_CHINESE_CN,
    build_role_finance_guard,
)

_PREWARM_LOCK = threading.Lock()
_PREWARM_INFLIGHT: set[str] = set()

BUYER_PRESET_CARDS: list[dict[str, str]] = [
    {"key": "full_funnel_9sec_diagnosis", "label": "📊 全盘全漏斗深度诊断", "prompt": "请对我当前挂载的在投活户做一次全漏斗穿透诊断：覆盖 CBO 疲劳虹吸、6 步转化漏斗与填卡首单拒付卡点、14 维进站客群纯度、每条计划今日精确开关加仓金额，以及赢家异构防撞裂变路线（死户数据单独隔离提取遗珠）。"},
    {"key": "no_order_bottleneck", "label": "查不出单卡点", "prompt": "请逐层排查我当前在跑计划的 CPM、点击率、点击进站率、加购、填卡、14维访客与发起结账，用底层竞价逻辑+实操排查指出到底卡在哪一步、哪条该砍哪条该保？"},
    {"key": "win_vs_lose_copy", "label": "胜败图文对比", "prompt": "拉出我近期表现最好和最差的素材，逐项对比画面结构、三槽位文案词元和14维进站人群差异，总结接下来拍图该锁死什么、砍掉什么？"},
    {"key": "today_switch_budget", "label": "今日 00:15 UTC-8 开关与加预算", "prompt": "对照目标国预警线、动态比例止损线和站点日预算上限，逐条给出今天 00:15 UTC-8 黄金窗哪些计划立即关停、哪些高加购/高填卡留观并联动私域捞首单、哪些加预算 +20%？"},
    {"key": "refresh_fatigued", "label": "老图衰退异构翻新", "prompt": "检查我曾出单的主力素材是否存在频次过高（>=2.8~3.5）或点击衰退苗头，保留核心转化词元，给出 3 套更换机位/载体/彩盖排布的异构重拍与差异化合规文案方案。"},
    {"key": "visitor_quality_check", "label": "14维进站客群纯度体检", "prompt": "按素材拆解我进站访客的旗舰 iPhone 占比、真实住宅宽带占比与深浏览比例，实锤当前素材唤醒的是直购买家池还是低质围观池？"},
    {"key": "growth_score_coach", "label": "个人短板诊断与明日抓手", "prompt": "结合我最近的实盘止损纪律、未绑链接记录与个人实操习惯，指出最影响我出单的 1 个核心短板和明天立刻执行的 2 个动作。"},
]

ADMIN_PRESET_CARDS: list[dict[str, str]] = [
    {"key": "full_funnel_9sec_diagnosis", "label": "📊 全盘全漏斗深度诊断", "prompt": "请对全盘挂载的在投活户做一次全漏斗穿透诊断：覆盖 CBO 疲劳虹吸、6 步转化漏斗与填卡首单拒付卡点、14 维进站客群纯度、每条计划今日精确开关加仓金额，以及跨站三必改防撞扩量路线（死户数据单独隔离提取遗珠）。"},
    {"key": "us_high_cpm_diagnosis", "label": "美区高 CPM 良恶性穿透拆解", "prompt": "为什么我美国站的 CPM 这么高？请结合各条美区广告的 CPM/CTR/CPC、频次、素材文案版式、对应 14 维旗舰 iPhone 客群占比与实付 CPA，用底层竞价逻辑明确区分哪条是进对高净值直购池的良性溢价（不能乱砍）、哪条是低效虚高或软风控惩罚（必须关停或改图）？"},
    {"key": "cross_site_roi_audit", "label": "全盘跨站漏斗与净 ROI 归因", "prompt": "横盘扫描全部活跃站点的花费、实付营收、真实净 ROI 与加购→结账→填卡→首单实付全漏斗流失率，直接点出今天最需要主管干预的站点与病灶。"},
    {"key": "team_winner_scale", "label": "全队爆款共性与跨站扩量单", "prompt": "提炼近期跑赢预警线的爆款素材多模态共性，结合三源选品高热高利 SKU 与跨站三必改视觉防撞、合规门面选品错位策略，给出可直接执行的跨站扩量排布表。"},
    {"key": "sku_demand_margin", "label": "热销商品买盘与毛利配品复盘", "prompt": "结合当前生效拿货成本档位与站内实销/结账加购数据，复盘哪些高利热销 SKU 该集中预算主推、哪些低毛利引流款必须捆绑阶梯装卖？"},
    {"key": "buyer_shortcoming_compare", "label": "各投手短板与待办兑现率对比", "prompt": "横向对比全队投手的实付单均成本、超标未止损计划、未绑定追踪码数量与日报待办兑现率，给出今日站会点名督办清单。"},
    {"key": "domain_rule_tuning", "label": "实盘规律提炼与底层阈值调优", "prompt": "交叉比对全盘归因稳定素材与外部长寿广告库，检查当前各国止损线与评分权重是否存在偏差，并给出可一键采纳的调优提案。"},
]


def get_presets_for_role(role: str) -> list[dict[str, str]]:
    return ADMIN_PRESET_CARDS if str(role or "").upper() == "ADMIN" else BUYER_PRESET_CARDS


_JARGON_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"`?\bglobal_cr_id\b`?", re.I), "专属素材追踪码"),
    (re.compile(r"`?\bstore_cr_code\b`?", re.I), "商品追踪短码"),
    (re.compile(r"`?\bis_unregistered_wild\b`?", re.I), "未绑专属链接标记"),
    (re.compile(r"`?\bUNATTRIBUTED\b`?"), "未归因订单"),
    (re.compile(r"`?\bUNREGISTERED\b`?"), "未绑定专属素材链接"),
    (re.compile(r"`?\bjudgment_baselines\b`?", re.I), "判断基准线"),
    (re.compile(r"`?\bfinancial_tier_l1\b`?", re.I), "财务保本基准"),
    (re.compile(r"`?\bmarket_cohort_tier_l2\b`?", re.I), "大盘竞价基准"),
    (re.compile(r"`?\bsignal_completeness_tier_l3\b`?", re.I), "归因信号完备度"),
    (re.compile(r"`?\bactive_degradation_rules\b`?", re.I), "归因降级口径"),
    (re.compile(r"`?\bcited_ads\b`?", re.I), "实盘广告明细"),
    (re.compile(r"`?\bcited_orders\b`?", re.I), "实盘订单明细"),
    (re.compile(r"`?\bcited_visitors\b`?", re.I), "进站访客画像"),
    (re.compile(r"`?\bdomain_rule_memory\b`?", re.I), "团队操盘铁律本"),
    (re.compile(r"`?\bbuyer_memory_vault\b`?", re.I), "个人长期记忆库"),
    (re.compile(r"`?\bv_ad_canonical_latest\b`?", re.I), "最新广告对齐报表"),
    (re.compile(r"`?\bAUTO_SQL\b`?"), "实盘自动提炼"),
    (re.compile(r"`?\bAUTO_REVIEW\b`?"), "复盘自动提炼"),
    (re.compile(r"\[记忆#M\d+\s*·\s*([^\]]+)\]"), r"【\1】"),
    (re.compile(r"#M\d{2,3}\b"), ""),
    (re.compile(r"\bL[123]\s*(?=财务|保本|大盘|各国|信号|归因)"), ""),
)


def scrub_reply_jargon(text: str) -> str:
    """Ensure zero database column names, enum tokens, or internal tier codes leak into user-facing replies."""
    s = str(text or "")
    if not s:
        return ""
    for pat, repl in _JARGON_REPLACEMENTS:
        s = pat.sub(repl, s)
    return s


def _query_buyer_daily_todo_fulfillment(con: sqlite3.Connection, user_id: str, start_pt: str) -> dict[str, Any]:
    rpt_rows = con.execute(
        """
        SELECT period_key, fulfillment_rate, action_commitments_json
        FROM buyer_periodic_reports
        WHERE user_id = ? AND report_type = 'DAILY' AND period_key >= ?
        ORDER BY period_key DESC LIMIT 7
        """,
        (user_id, start_pt),
    ).fetchall()
    if not rpt_rows:
        rpt_rows = con.execute(
            """
            SELECT period_key, fulfillment_rate, action_commitments_json
            FROM buyer_periodic_reports
            WHERE user_id = ? AND report_type = 'DAILY'
            ORDER BY period_key DESC LIMIT 5
            """,
            (user_id,),
        ).fetchall()
    merged_acts: list[dict[str, Any]] = []
    for rr in rpt_rows:
        try:
            merged_acts.extend(a for a in json.loads(rr["action_commitments_json"] or "[]") if isinstance(a, dict))
        except ValueError:
            pass
    c_stats = compute_commitment_fulfillment_stats(merged_acts)
    act_total = c_stats["evaluable_total_cnt"]
    act_done = c_stats["done_cnt"]
    exempt_n = c_stats["exempt_cnt"]
    pct = round(act_done * 100.0 / act_total, 1) if act_total > 0 else None
    ex_note = f"（另有 {exempt_n} 项因封户自动豁免）" if exempt_n > 0 else ""
    return {
        "todo_done_count": act_done,
        "todo_total_count": act_total,
        "todo_exempt_count": exempt_n,
        "daily_todo_fulfillment_pct": pct,
        "daily_todo_status_cn": f"{pct}%（已完成 {act_done}/{act_total} 项）{ex_note}" if pct is not None else f"近期日报暂无待考核项{ex_note}",
    }


def _query_team_buyer_execution(
    reg: DynamicRegistry,
    start_pt: str,
    unified_eval: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Query real per-buyer spend, CPA, ACTIVE unbound tracking ads, ACTIVE overspend 0-intent ads & daily todo fulfillment rate.
    Strictly aligned with `horse_race_engine.evaluate_running_ads_unified` so already-stopped ads are NEVER counted as active violations.
    """
    from ..engines.horse_race_engine import evaluate_running_ads_unified

    con = reg.con
    buyers = con.execute(
        "SELECT user_id, buyer_code, display_name FROM users_and_buyers WHERE role = 'BUYER' AND is_active = 1 ORDER BY buyer_code"
    ).fetchall()
    site_map = {s["site_id"]: s["site_display_name"] for s in reg.list_sites(active_only=False)}
    ueval = unified_eval if unified_eval is not None else evaluate_running_ads_unified(reg, viewer_role="ADMIN")
    operable_by_site: dict[str, list[dict[str, Any]]] = {}
    for a in (ueval.get("operable_ads") or []):
        if float(a.get("ad_row_spend_usd") or a.get("spend_usd") or 0.0) <= 0:
            continue
        operable_by_site.setdefault(str(a["site_id"]), []).append(a)

    out: list[dict[str, Any]] = []
    for b in buyers:
        uid = b["user_id"]
        sids = reg.get_user_active_site_ids(uid, "BUYER")
        snames = [site_map.get(sid, sid) for sid in sids]
        ad_row = con.execute(
            """
            SELECT COALESCE(SUM(v.spend_usd), 0) AS sp
            FROM v_ad_canonical_latest v
            WHERE v.user_id_at_time = ? AND v.spend_usd > 0
            """,
            (uid,),
        ).fetchone()
        ord_row = con.execute(
            """
            SELECT COUNT(*) AS paid_n, COALESCE(SUM(gross_paid_usd), 0) AS paid_rev
            FROM unified_orders
            WHERE user_id_at_time = ? AND is_internal_test = 0 AND payment_status = 'PAID'
            """,
            (uid,),
        ).fetchone()
        active_buyer_ads: list[dict[str, Any]] = []
        for sid in sids:
            active_buyer_ads.extend(operable_by_site.get(sid, []))
        seen_active_keys: set[str] = set()
        seen_unbound_keys: set[str] = set()
        seen_bleed_keys: set[str] = set()
        for a in active_buyer_ads:
            akey = str(a.get("global_cr_id") or f"{a.get('ad_account_id')}:{a.get('ad_id') or a.get('ad_name')}")
            seen_active_keys.add(akey)
            if a.get("is_unbound_wild"):
                seen_unbound_keys.add(akey)
            if a.get("verdict_code") in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE") or (
                float(a.get("spend_usd") or 0) >= 50.0
                and int(a.get("qualified_intent_cnt") or 0) == 0
                and int(a.get("paid_orders_cnt") or 0) == 0
            ):
                seen_bleed_keys.add(akey)

        sp = round(float((ad_row["sp"] if ad_row else 0) or 0.0), 2)
        paid_n = int((ord_row["paid_n"] if ord_row else 0) or 0)
        todo = _query_buyer_daily_todo_fulfillment(con, uid, start_pt)
        out.append(
            {
                "投手姓名": f"{b['display_name']} ({b['buyer_code']})",
                "负责站点": "、".join(snames) or "暂未分配",
                "在投有消耗计划数": len(seen_active_keys),
                "累计广告花费美元": sp,
                "实际付款单数": paid_n,
                "实付单均成本美元": round(sp / paid_n, 2) if paid_n > 0 else "暂无实付",
                "未绑定专属素材链接计划数": len(seen_unbound_keys),
                "超额空烧未止损计划数": len(seen_bleed_keys),
                "日报待办兑现率": todo["daily_todo_status_cn"],
                "日报待办兑现率数值": todo["daily_todo_fulfillment_pct"],
            }
        )
    return out


def build_standup_supervision_radar(
    reg: DynamicRegistry,
    site_ids: list[str] | None = None,
    unified_eval: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Real-time SQL Standup Supervision Radar — 100% powered by `horse_race_engine.evaluate_running_ads_unified` (0 custom forks!):
    1. Unbound tracking link alarm (`UNBOUND_TRACKING`)
    2. Falsified / overspend zero-intent unpaused alarm (`OVERSPEND_NO_INTENT`)
    3. Link / cloak drop-off hold alarm (`LOW_VISIT_RATE` -> `LINK_ANOMALY_HOLD`, never false-killing ads!)
    Plus surfaces unified `champion_promotions` & `creative_verdicts` with identical `verdict_code`, `cpqi_usd`, and `action_label_cn`.
    """
    from ..engines.horse_race_engine import evaluate_running_ads_unified

    active_sites = reg.list_sites(active_only=True)
    if site_ids is not None:
        allowed_set = set(site_ids)
        active_sites = [s for s in active_sites if s["site_id"] in allowed_set]

    site_lookup = {s["site_id"]: s["site_display_name"] for s in active_sites}
    eff_sids = list(site_lookup.keys())
    if not eff_sids:
        return {
            "all_clear": True,
            "items": [],
            "champion_promotions": [],
            "creative_verdicts": {},
            "counts": {"unbound": 0, "overspend": 0, "low_visit": 0, "champion_promote": 0},
        }

    ueval = unified_eval if unified_eval is not None else evaluate_running_ads_unified(reg, site_ids=eff_sids, viewer_role="ADMIN")
    paused_tokens = ("paused", "inactive", "archived", "deleted", "off", "completed", "已暂停", "已归档", "未投放", "已关闭")
    by_site: dict[str, list[dict[str, Any]]] = {sid: [] for sid in eff_sids}
    for ad in ueval["ads"]:
        if not ad.get("is_operable", True) or ad.get("is_already_stopped", False):
            continue
        if float(ad["ad_row_spend_usd"] or ad["spend_usd"] or 0.0) <= 0:
            continue
        st_low = str(ad.get("delivery_status") or "").strip().lower()
        ad_copy = dict(ad)
        ad_copy["is_still_delivering"] = not any(tok in st_low for tok in paused_tokens)
        by_site.setdefault(ad["site_id"], []).append(ad_copy)

    radar_items: list[dict[str, Any]] = []
    c_unbound = 0
    c_overspend = 0
    c_low_visit = 0

    # 1. Unbound tracking link alarm per site
    for sid in eff_sids:
        s_ads = [a for a in by_site.get(sid, []) if a["is_still_delivering"]] or by_site.get(sid, [])
        if not s_ads:
            continue
        unbound = [a for a in s_ads if a["is_unbound_wild"]]
        if unbound:
            c_unbound += len(unbound)
            pct = int(round(len(unbound) * 100.0 / len(s_ads)))
            ub_spend = round(sum(float(a["spend_usd"] or 0) for a in unbound), 2)
            sname = site_lookup[sid]
            top_ub = sorted(unbound, key=lambda x: -float(x["spend_usd"] or 0))[0]
            sample_names = "、".join((a["ad_name"] or a["campaign_name"])[:28] for a in sorted(unbound, key=lambda x: -float(x["spend_usd"] or 0))[:2])
            radar_items.append(
                {
                    "category": "UNBOUND_TRACKING",
                    "severity": "warn",
                    "badge_cn": "未绑追踪链接",
                    "site_id": sid,
                    "site_name": sname,
                    "global_cr_id": top_ub["global_cr_id"],
                    "verdict_code": top_ub["verdict_code"],
                    "verdict_badge_cn": top_ub["verdict_badge_cn"],
                    "cpqi_usd": top_ub["cpqi_usd"],
                    "action_label_cn": top_ub["action_label_cn"],
                    "headline_cn": f"{sname} · {len(unbound)} 条在投计划未绑专属链接（占该站在投 {pct}%，涉及花费 ${ub_spend:.2f}）",
                    "detail_cn": f"代表计划：{sample_names} · 统一指令：{top_ub['action_label_cn']}",
                    "ask_prompt": (
                        f"请针对【{sname}】当前 {len(unbound)} 条未绑定专属素材链接的计划（占在投 {pct}%，涉及花费 ${ub_spend:.2f}，如 {sample_names}）进行拆解："
                        f"哪些计划有真实进站潜力值得补绑专属链接保留，哪些前端效率低下应立即在 00:15 PT 关停清理？请给出站会督办执行清单。"
                    ),
                }
            )

    # 2. Falsified / Overspend (`>= $50` with 0 intent & 0 paid, or unified `FALSIFIED_STOP` / `EARLY_LOW_CTR_FUSE`)
    for sid in eff_sids:
        s_ads = [a for a in by_site.get(sid, []) if a["is_still_delivering"]]
        raw_bleeders = [
            a
            for a in s_ads
            if a["verdict_code"] in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE")
            or (float(a["spend_usd"] or 0) >= 50.0 and int(a["qualified_intent_cnt"] or 0) == 0 and int(a["paid_orders_cnt"] or 0) == 0)
        ]
        bleed_by_key: dict[str, dict[str, Any]] = {}
        for a in raw_bleeders:
            bk = str(a.get("global_cr_id") or f"{a.get('ad_account_id')}:{a.get('ad_id') or a.get('ad_name')}")
            if bk not in bleed_by_key or float(a.get("spend_usd") or 0) > float(bleed_by_key[bk].get("spend_usd") or 0):
                bleed_by_key[bk] = a
        bleeders = list(bleed_by_key.values())
        if bleeders:
            c_overspend += len(bleeders)
            bleeders.sort(key=lambda x: -float(x["spend_usd"] or 0))
            top_b = bleeders[0]
            tot_bleed = round(sum(float(x["spend_usd"] or 0) for x in bleeders), 2)
            sname = site_lookup[sid]
            radar_items.append(
                {
                    "category": "OVERSPEND_NO_INTENT",
                    "severity": "danger",
                    "badge_cn": "超额空烧未止损",
                    "site_id": sid,
                    "site_name": sname,
                    "global_cr_id": top_b["global_cr_id"],
                    "verdict_code": top_b["verdict_code"],
                    "verdict_badge_cn": top_b["verdict_badge_cn"],
                    "cpqi_usd": top_b["cpqi_usd"],
                    "action_label_cn": top_b["action_label_cn"],
                    "headline_cn": f"{sname} · {len(bleeders)} 条在投计划满窗证伪/超支零意向未关停（合计空烧 ${tot_bleed:.2f}）",
                    "detail_cn": f"头号失血：{top_b['ad_name'][:30]}（${float(top_b['spend_usd']):.2f} · {top_b['verdict_badge_cn']} · {top_b['action_label_cn']}）",
                    "ask_prompt": (
                        f"【{sname}】当前有 {len(bleeders)} 条在投计划花费超标仍零合格高意向、零实付且未关停（其中「{top_b['ad_name']}」已烧 ${float(top_b['spend_usd']):.2f}）。"
                        f"请结合该站实盘基线核查后给出立即止损指令与替代测图方向。"
                    ),
                }
            )

    # 3. Link / Cloak Sentinel (strictly unified on `verdict_code == "LINK_ANOMALY_HOLD"` from calibrated 1.A rule)
    if reg.get_bool("link_anomaly_sentinel_enabled", True):
        sentinel_min_pct = reg.get_float("clean_visit_sentinel_min_pct", 50.0)
        for sid in eff_sids:
            s_ads = by_site.get(sid, [])
            leaky = [
                (a, float(a.get("effective_load_rate_pct") if a.get("effective_load_rate_pct") is not None else (a.get("clean_visit_rate_pct") or 0.0)))
                for a in s_ads
                if a.get("verdict_code") == "LINK_ANOMALY_HOLD"
            ]
            if leaky:
                c_low_visit += len(leaky)
                leaky.sort(key=lambda kv: kv[1])
                worst_ad, worst_r = leaky[0]
                sname = site_lookup[sid]
                radar_items.append(
                    {
                        "category": "LOW_VISIT_RATE",
                        "severity": "warn",
                        "badge_cn": "⚡ 链路排障挂起",
                        "site_id": sid,
                        "site_name": sname,
                        "global_cr_id": worst_ad["global_cr_id"],
                        "verdict_code": worst_ad["verdict_code"],
                        "verdict_badge_cn": worst_ad["verdict_badge_cn"],
                        "cpqi_usd": worst_ad["cpqi_usd"],
                        "action_label_cn": worst_ad["action_label_cn"],
                        "headline_cn": f"{sname} · 计划「{worst_ad['ad_name'][:26]}」真实加载率跌至 {worst_r}%（低于 {sentinel_min_pct:g}% 哨兵线 · 严禁砍计划先查技术）",
                        "detail_cn": f"共 {len(leaky)} 条计划触发链路哨兵 · 统一指令：{worst_ad['action_label_cn']}",
                        "ask_prompt": (
                            f"【{sname}】计划「{worst_ad['ad_name']}」花费 ${float(worst_ad['spend_usd']):.2f}，但真实页面加载率跌至 {worst_r}%（低于 {sentinel_min_pct:g}% 安全线）。"
                            f"请诊断是斗篷规则误伤真实买家、移动端落地页加载过慢，还是版位流量低质，并给出排查整改步骤。"
                        ),
                    }
                )

    # Unified Champion / Main Winners snapshot (100% identical verdict, CPQI & action!)
    champion_promotions = [
        {
            "global_cr_id": c["global_cr_id"],
            "site_id": c["site_id"],
            "site_name": c["site_display_name"],
            "buyer_code": c["buyer_code"],
            "spend_usd": c["spend_usd"],
            "cpqi_usd": c["cpqi_usd"],
            "qualified_intent_cnt": c["qualified_intent_cnt"],
            "paid_orders_cnt": c["paid_orders_cnt"],
            "verdict_code": c["verdict_code"],
            "verdict_badge_cn": c["verdict_badge_cn"],
            "action_code": c["unified_action_code"],
            "action_label_cn": c["unified_action_label_cn"],
        }
        for c in ueval["creatives_by_id"].values()
        if c["verdict_code"] in ("CHAMPION_PROMOTE", "MAIN_SERVING") and c.get("is_operable", True)
    ]
    creative_verdicts = {
        cid: {
            "verdict_code": c["verdict_code"],
            "verdict_badge_cn": c["verdict_badge_cn"],
            "cpqi_usd": c["cpqi_usd"],
            "spend_usd": c["spend_usd"],
            "qualified_intent_cnt": c["qualified_intent_cnt"],
            "paid_orders_cnt": c["paid_orders_cnt"],
            "action_code": c["unified_action_code"],
            "action_label_cn": c["unified_action_label_cn"],
        }
        for cid, c in ueval["creatives_by_id"].items()
    }

    return {
        "all_clear": len(radar_items) == 0,
        "items": radar_items,
        "champion_promotions": champion_promotions,
        "creative_verdicts": creative_verdicts,
        "counts": {
            "unbound": c_unbound,
            "overspend": c_overspend,
            "low_visit": c_low_visit,
            "champion_promote": len(champion_promotions),
        },
    }


def _query_visitor_breakdown(con: sqlite3.Connection, site_ids: list[str], cr_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Return per-creative 14/15-D visitor quality stats from unified `visitor_profiles_14d` + WP Bridge `store_profiles_json`."""
    if not site_ids:
        return {}
    from ..engines.evidence_builder import resolve_creative_visitor_stats

    raw = resolve_creative_visitor_stats(con, site_ids=site_ids, cr_ids=cr_ids or None)
    return {k: v for k, v in raw.items() if k != "__SITE_TOTAL__"}


def _assemble_mounted_context(
    reg: DynamicRegistry,
    *,
    user_ctx: dict[str, Any],
    site_ids: list[str],
    days: int = 7,
    selected_ad_ids: list[str] | None = None,
    selected_cr_ids: list[str] | None = None,
    country_code: str | None = None,
) -> dict[str, Any]:
    con = reg.con
    role = user_ctx["role"]
    start_pt, end_pt = pt_settled_date_range(days)
    be_us = dynamic_breakeven_cpa(reg, country_code or "US")
    be_cpa = float(be_us["breakeven_cpa_usd"])

    cited_ads = build_cited_ads(
        con,
        site_ids=site_ids,
        global_cr_ids=selected_cr_ids or None,
        ad_ids=selected_ad_ids or None,
        start_date_pt=start_pt,
        end_date_pt=end_pt,
        limit=18,
    )
    if not cited_ads and (selected_ad_ids or selected_cr_ids):
        cited_ads = build_cited_ads(con, site_ids=site_ids, global_cr_ids=selected_cr_ids or None, ad_ids=selected_ad_ids or None, limit=18)
    if not cited_ads:
        cited_ads = build_cited_ads(con, site_ids=site_ids, limit=15)

    cited_orders = build_cited_orders(
        con,
        viewer_role=role,
        site_ids=site_ids,
        global_cr_ids=selected_cr_ids or None,
        start_date_pt=start_pt,
        end_date_pt=end_pt,
        breakeven_cpa_usd=be_cpa,
        limit=20,
    )
    if not cited_orders and (selected_cr_ids or start_pt or end_pt):
        cited_orders = build_cited_orders(
            con,
            viewer_role=role,
            site_ids=site_ids,
            global_cr_ids=selected_cr_ids or None,
            breakeven_cpa_usd=be_cpa,
            limit=20,
        )
    cited_visitors = build_cited_visitors(con, site_ids=site_ids, global_cr_ids=selected_cr_ids or None)

    # Map orders & creatives & 14-D visitors directly onto each ad so AI sees the FULL causal chain!
    cr_ids_present = sorted({a["global_cr_id"] for a in cited_ads if a.get("global_cr_id")})
    cr_map: dict[str, dict[str, Any]] = {}
    if cr_ids_present:
        ph_c = ",".join("?" for _ in cr_ids_present)
        for cr in con.execute(
            f"""
            SELECT global_cr_id, site_id, post_format, primary_text, headline_text, description_text,
                   lifecycle_state, alpha_score
            FROM creatives_vault
            WHERE global_cr_id IN ({ph_c})
            """,
            cr_ids_present,
        ).fetchall():
            cr_map[cr["global_cr_id"]] = dict(cr)

    vis_by_cr = _query_visitor_breakdown(con, site_ids, cr_ids_present)
    site_lookup = {s["site_id"]: s for s in reg.list_sites(active_only=False) if s["site_id"] in site_ids}

    paid_by_cr: dict[str, int] = {}
    chk_by_cr: dict[str, int] = {}
    rev_by_cr: dict[str, float] = {}
    for o in cited_orders:
        cid = o.get("global_cr_id") or ""
        if cid:
            chk_by_cr[cid] = chk_by_cr.get(cid, 0) + 1
            if o["payment_status"] == "PAID":
                paid_by_cr[cid] = paid_by_cr.get(cid, 0) + 1
                rev_by_cr[cid] = round(rev_by_cr.get(cid, 0.0) + float(o.get("gross_paid_usd") or 0.0), 2)

    # Authoritative cumulative horse-race & storefront bridge truth (100% single source of truth!)
    war_cum = build_horse_race_war_room(reg, site_ids=site_ids, viewer_role=role)
    hr_by_cr: dict[str, dict[str, Any]] = {}
    for x in (
        (war_cum.get("tab1_personal_horse_race") or [])
        + (war_cum.get("tab3_main_and_legacy_winners") or [])
        + ((war_cum.get("tab4_falsified_and_archive") or {}).get("falsified_blacklist") or [])
    ):
        cid_k = x.get("global_cr_id")
        if cid_k and cid_k not in hr_by_cr:
            hr_by_cr[str(cid_k)] = x

    cpa_ladder = build_dynamic_target_cpa_ladder(be_cpa)
    ref_aov = float(be_us.get("avg_aov_usd") or 295.0)
    be_roas = float(be_us.get("min_breakeven_roas") or round(ref_aov / max(10.0, be_cpa), 2))

    # Extract COMPLETE single-day truth for settled yesterday PT (`end_pt`) directly (NEVER truncated by 7-day limit=18!)
    raw_yday_ads = build_cited_ads(
        con,
        site_ids=site_ids,
        global_cr_ids=selected_cr_ids or None,
        ad_ids=selected_ad_ids or None,
        start_date_pt=end_pt,
        end_date_pt=end_pt,
        limit=80,
    )
    yesterday_pt_ads: list[dict[str, Any]] = []
    for raw_a in raw_yday_ads:
        r_pt = str(raw_a.get("settlement_date_pt") or raw_a.get("report_end_date") or "")[:10]
        if r_pt != end_pt:
            continue
        sp_d = round(float(raw_a.get("spend_usd") or 0.0), 2)
        imp_d = int(raw_a.get("impressions") or 0)
        clk_d = int(raw_a.get("link_clicks") or 0)
        ad_nm_d = str(raw_a.get("ad_name") or raw_a.get("campaign_name") or "")
        if sp_d <= 0.0 and imp_d == 0 and clk_d == 0 and ad_nm_d.strip().lower() in ("no data available.", "no data available"):
            continue
        lpv_d = raw_a.get("landing_page_views")
        vis_d = None if lpv_d is None else (min(100.0, round(int(lpv_d) * 100.0 / clk_d, 1)) if clk_d > 0 else 0.0)
        cid_d = str(raw_a.get("global_cr_id") or "")
        hr_d = hr_by_cr.get(cid_d) if cid_d else None
        st_d = str(raw_a.get("delivery_status") or "ACTIVE").upper()
        if hr_d and hr_d.get("is_delivery_stopped"):
            st_d = "PAUSED"
        sid_d = str(raw_a.get("site_id") or "")
        s_obj_d = site_lookup.get(sid_d, {})
        yesterday_pt_ads.append(
            {
                "site_id": sid_d,
                "site_name": s_obj_d.get("site_display_name") or sid_d,
                "global_cr_id": cid_d,
                "ad_name": ad_nm_d or cid_d,
                "country_code": str(raw_a.get("country_code") or "US").upper(),
                "delivery_status": st_d,
                "spend_usd": sp_d,
                "impressions": imp_d,
                "cpm_usd": round(sp_d * 1000.0 / imp_d, 2) if imp_d > 0 else 0.0,
                "link_clicks": clk_d,
                "ctr_pct": round(clk_d * 100.0 / imp_d, 2) if imp_d > 0 else 0.0,
                "click_to_visit_pct": vis_d,
                "adds_to_cart": int(raw_a.get("adds_to_cart") or 0),
                "checkouts_initiated": int(raw_a.get("checkouts_initiated") or 0),
                "fb_purchases": int(raw_a.get("fb_purchases") or 0),
            }
        )
    yesterday_pt_ads.sort(key=lambda x: -float(x.get("spend_usd") or 0.0))
    yesterday_pt_total_spend = round(sum(float(x.get("spend_usd") or 0.0) for x in yesterday_pt_ads), 2)

    # Yesterday PT & Today PT complete site-level spend + store paid orders + WP Bridge live funnel
    from ..engines.cockpit_builder import _aggregate_store_bridge_funnel_window

    today_pt_val = today_pt_str()
    yday_orders_by_site: dict[str, dict[str, Any]] = {}
    today_orders_by_site: dict[str, dict[str, Any]] = {}
    today_spend_by_site: dict[str, float] = {}
    if site_ids:
        ph_yt = ",".join("?" for _ in site_ids)
        for r_o in con.execute(
            f"""
            SELECT COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) AS d_pt,
                   site_id,
                   COUNT(*) AS tot_ord,
                   SUM(CASE WHEN payment_status = 'PAID' THEN 1 ELSE 0 END) AS paid_n,
                   ROUND(SUM(CASE WHEN payment_status = 'PAID' THEN gross_paid_usd ELSE 0 END), 2) AS paid_rev
            FROM unified_orders
            WHERE is_internal_test = 0
              AND site_id IN ({ph_yt})
              AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) IN (?, ?)
            GROUP BY d_pt, site_id
            """,
            [*site_ids, end_pt, today_pt_val],
        ).fetchall():
            target_map = yday_orders_by_site if str(r_o["d_pt"]) == end_pt else today_orders_by_site
            target_map[str(r_o["site_id"])] = {
                "total_orders": int(r_o["tot_ord"] or 0),
                "paid_orders": int(r_o["paid_n"] or 0),
                "paid_revenue_usd": round(float(r_o["paid_rev"] or 0.0), 2),
            }
        today_ad_filters = [
            f"site_id IN ({ph_yt})",
            "COALESCE(settlement_date_pt, report_end_date) = ?",
        ]
        today_ad_params: list[Any] = [*site_ids, today_pt_val]
        if selected_cr_ids:
            ph_tcr = ",".join("?" for _ in selected_cr_ids)
            today_ad_filters.append(f"global_cr_id IN ({ph_tcr})")
            today_ad_params.extend(selected_cr_ids)
        if selected_ad_ids:
            ph_tad = ",".join("?" for _ in selected_ad_ids)
            today_ad_filters.append(f"ad_id IN ({ph_tad})")
            today_ad_params.extend(selected_ad_ids)

        today_pt_ads: list[dict[str, Any]] = []
        for r_ts in con.execute(
            f"""
            WITH ranked_today AS (
                SELECT site_id,
                       ad_account_id,
                       ad_id,
                       ad_name,
                       campaign_name_raw,
                       global_cr_id,
                       country_code,
                       delivery_status,
                       spend_usd,
                       impressions,
                       link_clicks,
                       landing_page_views,
                       adds_to_cart,
                       checkouts_initiated,
                       fb_purchases,
                       imported_at,
                       ROW_NUMBER() OVER (
                           PARTITION BY site_id, ad_account_id, COALESCE(NULLIF(ad_id, ''), ad_name, campaign_name_raw), country_code
                           ORDER BY snapshot_id DESC
                       ) AS rn
                FROM ad_insights_snapshots
                WHERE {' AND '.join(today_ad_filters)}
            )
            SELECT * FROM ranked_today WHERE rn = 1 ORDER BY spend_usd DESC
            """,
            today_ad_params,
        ).fetchall():
            sp_t = round(float(r_ts["spend_usd"] or 0.0), 2)
            imp_t = int(r_ts["impressions"] or 0)
            clk_t = int(r_ts["link_clicks"] or 0)
            ad_nm_t = str(r_ts["ad_name"] or r_ts["campaign_name_raw"] or "")
            if sp_t <= 0.0 and imp_t == 0 and clk_t == 0 and ad_nm_t.strip().lower() in ("no data available.", "no data available"):
                continue
            lpv_t_raw = r_ts["landing_page_views"]
            lpv_t = int(lpv_t_raw) if lpv_t_raw is not None else None
            vis_t = None if lpv_t is None else (min(100.0, round(lpv_t * 100.0 / clk_t, 1)) if clk_t > 0 else 0.0)
            sid_t = str(r_ts["site_id"] or "")
            cid_t = str(r_ts["global_cr_id"] or "")
            hr_t = hr_by_cr.get(cid_t) if cid_t else None
            st_t = str(r_ts["delivery_status"] or "ACTIVE").upper()
            if hr_t and hr_t.get("is_delivery_stopped") and sp_t <= 0.0:
                st_t = "PAUSED"
            today_spend_by_site[sid_t] = round(today_spend_by_site.get(sid_t, 0.0) + sp_t, 2)
            today_pt_ads.append(
                {
                    "site_id": sid_t,
                    "site_name": (site_lookup.get(sid_t) or {}).get("site_display_name") or sid_t,
                    "global_cr_id": cid_t,
                    "ad_name": ad_nm_t or cid_t,
                    "country_code": str(r_ts["country_code"] or "US").upper(),
                    "delivery_status": st_t,
                    "spend_usd": sp_t,
                    "impressions": imp_t,
                    "cpm_usd": round(sp_t * 1000.0 / imp_t, 2) if imp_t > 0 else 0.0,
                    "link_clicks": clk_t,
                    "ctr_pct": round(clk_t * 100.0 / imp_t, 2) if imp_t > 0 else 0.0,
                    "cpc_usd": round(sp_t / clk_t, 2) if (clk_t > 0 and sp_t > 0) else None,
                    "click_to_visit_pct": vis_t,
                    "adds_to_cart": int(r_ts["adds_to_cart"] or 0),
                    "checkouts_initiated": int(r_ts["checkouts_initiated"] or 0),
                    "fb_purchases": int(r_ts["fb_purchases"] or 0),
                    "imported_at": str(r_ts["imported_at"] or ""),
                }
            )
    else:
        today_pt_ads = []

    yday_spend_by_site: dict[str, float] = {}
    for ya in yesterday_pt_ads:
        sid_y = str(ya.get("site_id") or "")
        yday_spend_by_site[sid_y] = round(yday_spend_by_site.get(sid_y, 0.0) + float(ya.get("spend_usd") or 0.0), 2)

    yday_bridge_all = _aggregate_store_bridge_funnel_window(con, site_ids, end_pt, end_pt) if site_ids else {"has_data": False, "ad_total": {}, "store_total": {}}
    today_bridge_all = _aggregate_store_bridge_funnel_window(con, site_ids, today_pt_val, today_pt_val) if site_ids else {"has_data": False, "ad_total": {}, "store_total": {}}

    yesterday_pt_by_site: list[dict[str, Any]] = []
    today_pt_by_site: list[dict[str, Any]] = []
    for sid_k in site_ids:
        sname_k = (site_lookup.get(sid_k) or {}).get("site_display_name") or sid_k
        y_sp = yday_spend_by_site.get(sid_k, 0.0)
        y_ord = yday_orders_by_site.get(sid_k) or {"total_orders": 0, "paid_orders": 0, "paid_revenue_usd": 0.0}
        if y_sp > 0 or y_ord["paid_orders"] > 0 or y_ord["total_orders"] > 0:
            yesterday_pt_by_site.append(
                {
                    "site_id": sid_k,
                    "site_name": sname_k,
                    "spend_usd": y_sp,
                    "paid_orders": y_ord["paid_orders"],
                    "paid_revenue_usd": y_ord["paid_revenue_usd"],
                    "gross_roi": round(y_ord["paid_revenue_usd"] / y_sp, 2) if y_sp > 0 else None,
                }
            )
        t_sp = today_spend_by_site.get(sid_k, 0.0)
        t_ord = today_orders_by_site.get(sid_k) or {"total_orders": 0, "paid_orders": 0, "paid_revenue_usd": 0.0}
        t_bf = _aggregate_store_bridge_funnel_window(con, [sid_k], today_pt_val, today_pt_val)
        t_ad_f = (t_bf.get("ad_total") or {}) if t_bf.get("has_data") else {}
        t_vis_n = int(t_ad_f.get("valid_visitors") or 0)
        t_atc_n = int(t_ad_f.get("add_to_cart") or 0)
        t_chk_n = int(t_ad_f.get("checkout") or 0)
        if t_sp > 0 or t_ord["paid_orders"] > 0 or t_vis_n > 0 or t_atc_n > 0 or t_chk_n > 0:
            today_pt_by_site.append(
                {
                    "site_id": sid_k,
                    "site_name": sname_k,
                    "spend_usd": t_sp,
                    "paid_orders": t_ord["paid_orders"],
                    "paid_revenue_usd": t_ord["paid_revenue_usd"],
                    "valid_visitors": t_vis_n,
                    "add_to_cart": t_atc_n,
                    "checkout": t_chk_n,
                }
            )
    yesterday_pt_by_site.sort(key=lambda x: -float(x.get("spend_usd") or 0.0))
    yesterday_pt_summary = {
        "date_pt": end_pt,
        "total_spend_usd": yesterday_pt_total_spend,
        "paid_orders": sum(int(v.get("paid_orders") or 0) for v in yday_orders_by_site.values()),
        "paid_revenue_usd": round(sum(float(v.get("paid_revenue_usd") or 0.0) for v in yday_orders_by_site.values()), 2),
        "gross_roi": round(
            sum(float(v.get("paid_revenue_usd") or 0.0) for v in yday_orders_by_site.values()) / yesterday_pt_total_spend, 2
        ) if yesterday_pt_total_spend > 0 else None,
        "bridge_ad_funnel": (yday_bridge_all.get("ad_total") or {}) if yday_bridge_all.get("has_data") else {},
        "by_site": yesterday_pt_by_site,
    }
    today_pt_total_spend = round(sum(today_spend_by_site.values()), 2)
    today_pt_summary = {
        "date_pt": today_pt_val,
        "total_spend_usd": today_pt_total_spend,
        "paid_orders": sum(int(v.get("paid_orders") or 0) for v in today_orders_by_site.values()),
        "paid_revenue_usd": round(sum(float(v.get("paid_revenue_usd") or 0.0) for v in today_orders_by_site.values()), 2),
        "bridge_ad_funnel": (today_bridge_all.get("ad_total") or {}) if today_bridge_all.get("has_data") else {},
        "bridge_store_funnel": (today_bridge_all.get("store_total") or {}) if today_bridge_all.get("has_data") else {},
        "by_site": today_pt_by_site,
        "ads": today_pt_ads,
    }

    # Aggregate multi-day snapshot rows per unique ad across the selected window so orders are NEVER double-counted per day,
    # while ALWAYS preserving the LATEST settlement day's `delivery_status` (never letting older ACTIVE overwrite PAUSED!).
    agg_ads_map: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for raw_a in cited_ads:
        ak = (
            str(raw_a.get("site_id") or ""),
            str(raw_a.get("ad_account_id") or ""),
            str(raw_a.get("ad_id") or raw_a.get("ad_name") or ""),
            str(raw_a.get("country_code") or "US").upper(),
        )
        r_pt = str(raw_a.get("settlement_date_pt") or raw_a.get("report_end_date") or "")[:10]
        if ak not in agg_ads_map:
            agg_ads_map[ak] = dict(raw_a)
            agg_ads_map[ak]["_row_days"] = 1
            agg_ads_map[ak]["_latest_pt"] = r_pt
        else:
            cur = agg_ads_map[ak]
            cur["_row_days"] = int(cur.get("_row_days") or 1) + 1
            if r_pt and r_pt >= str(cur.get("_latest_pt") or ""):
                cur["_latest_pt"] = r_pt
                if raw_a.get("delivery_status"):
                    cur["delivery_status"] = raw_a.get("delivery_status")
            cur["spend_usd"] = round(float(cur.get("spend_usd") or 0.0) + float(raw_a.get("spend_usd") or 0.0), 2)
            cur["impressions"] = int(cur.get("impressions") or 0) + int(raw_a.get("impressions") or 0)
            cur["link_clicks"] = int(cur.get("link_clicks") or 0) + int(raw_a.get("link_clicks") or 0)
            cur["adds_to_cart"] = int(cur.get("adds_to_cart") or 0) + int(raw_a.get("adds_to_cart") or 0)
            cur["checkouts_initiated"] = int(cur.get("checkouts_initiated") or 0) + int(raw_a.get("checkouts_initiated") or 0)
            cur["adds_of_payment_info"] = int(cur.get("adds_of_payment_info") or 0) + int(raw_a.get("adds_of_payment_info") or 0)
            cur["fb_purchases"] = int(cur.get("fb_purchases") or 0) + int(raw_a.get("fb_purchases") or 0)
            r_lpv = raw_a.get("landing_page_views")
            if r_lpv is not None:
                cur["landing_page_views"] = int(cur.get("landing_page_views") or 0) + int(r_lpv)
            cur["frequency"] = max(float(cur.get("frequency") or 0.0), float(raw_a.get("frequency") or 0.0))
            if raw_a.get("hook_rate_pct") is not None:
                cur["hook_rate_pct"] = max(float(cur.get("hook_rate_pct") or 0.0), float(raw_a["hook_rate_pct"]))
            s1, s2 = str(cur.get("report_start_date") or ""), str(raw_a.get("report_start_date") or "")
            e1, e2 = str(cur.get("report_end_date") or ""), str(raw_a.get("report_end_date") or "")
            min_s = min(x for x in (s1, s2) if x) if (s1 or s2) else ""
            max_e = max(x for x in (e1, e2) if x) if (e1 or e2) else ""
            cur["report_start_date"] = min_s
            cur["report_end_date"] = max_e
            if min_s and max_e:
                cur["date_range"] = f"{min_s}~{max_e}" if min_s != max_e else min_s
            if not cur.get("global_cr_id") and raw_a.get("global_cr_id"):
                cur["global_cr_id"] = raw_a["global_cr_id"]
            if cur["impressions"] > 0:
                cur["ctr_pct"] = round(cur["link_clicks"] * 100.0 / cur["impressions"], 2)

    dedup_cited_ads = sorted(agg_ads_map.values(), key=lambda x: -float(x.get("spend_usd") or 0.0))

    enriched_ads: list[dict[str, Any]] = []
    for a in dedup_cited_ads:
        sp = float(a.get("spend_usd") or 0.0)
        imp = int(a.get("impressions") or 0)
        clk = int(a.get("link_clicks") or 0)
        raw_lpv_val = a.get("landing_page_views")
        lpv = int(raw_lpv_val) if raw_lpv_val is not None else None
        cid = a.get("global_cr_id") or ""
        hr_c = hr_by_cr.get(cid) if cid else None
        cpm = round(sp * 1000.0 / imp, 2) if imp > 0 else 0.0
        cpc = round(sp / clk, 2) if clk > 0 else 0.0
        ctr = float(a.get("ctr_pct") or (round(clk * 100.0 / imp, 2) if imp > 0 else 0.0))
        freq = float(a.get("frequency") or 0.0)
        hook_r = a.get("hook_rate_pct")
        atc_n = int(a.get("adds_to_cart") or 0)
        store_ck_cum = int(hr_c.get("store_checkout") or 0) if hr_c else 0
        store_cash_cum = int(hr_c.get("store_cashier") or 0) if hr_c else 0
        store_vis_cum = int(hr_c.get("store_valid_visitors") or 0) if hr_c else 0
        store_atc_cum = int(hr_c.get("store_add_to_cart") or 0) if hr_c else 0
        ic_n = int(a.get("checkouts_initiated") or 0)
        pay_info_n = int(a.get("adds_of_payment_info") or 0)
        fb_pur_n = int(a.get("fb_purchases") or 0)
        paid_c = max(paid_by_cr.get(cid, 0), int(hr_c.get("paid_orders_cnt") or 0) if hr_c else 0)
        eff_paid_n = max(paid_c, fb_pur_n)
        eff_rev_usd = rev_by_cr.get(cid, 0.0) if paid_by_cr.get(cid, 0) > 0 else (
            float(hr_c.get("paid_revenue_usd") or 0.0) if (hr_c and float(hr_c.get("paid_revenue_usd") or 0.0) > 0) else round(fb_pur_n * ref_aov, 2)
        )
        cum_sp_ref = float(hr_c.get("spend_usd") or 0.0) if (hr_c and float(hr_c.get("spend_usd") or 0.0) > 0) else sp
        eff_cpa = round(cum_sp_ref / eff_paid_n, 2) if (eff_paid_n > 0 and cum_sp_ref > 0.0) else None
        eff_roas = round(eff_rev_usd / cum_sp_ref, 2) if cum_sp_ref > 0 else 0.0
        chk_c = max(chk_by_cr.get(cid, 0), store_ck_cum)
        cr_info = cr_map.get(cid, {})
        vis_info = vis_by_cr.get(cid) or {}
        s_obj = site_lookup.get(a.get("site_id") or "", {})

        is_single_day_new = bool(a.get("report_start_date") and a.get("report_start_date") == a.get("report_end_date") and sp < cpa_ladder["tier1_05x_frontend_check_usd"])
        hr_vc = str(hr_c.get("verdict_code") or "").upper() if hr_c else ""
        hr_fatigued = bool(hr_c.get("is_fatigued")) if hr_c else False
        eff_deliv_st = str(a.get("delivery_status") or "ACTIVE").upper()
        is_stopped_ad = bool(
            eff_deliv_st in ("PAUSED", "INACTIVE", "ARCHIVED", "DELETED", "COMPLETED", "OFF", "NOT_DELIVERING", "0")
            or (hr_c and (hr_c.get("is_delivery_stopped") or hr_vc == "ALREADY_STOPPED"))
        )
        if is_stopped_ad:
            eff_deliv_st = "PAUSED"
            diag_grade = "⏹️ 已关停·留底复盘"
        elif hr_fatigued or (freq >= 3.5 and (eff_paid_n == 0 or (eff_cpa is not None and eff_cpa > be_cpa) or (hook_r is not None and float(hook_r) < 18.0))):
            diag_grade = "⚠️ 疲劳"
        elif hr_vc in ("CHAMPION_PROMOTE", "MAIN_SERVING") or (eff_paid_n >= 1 and eff_cpa is not None and eff_cpa <= be_cpa and freq < 3.5):
            diag_grade = "🏆 胜出"
        elif hr_vc == "PROTECTED_48H" or is_single_day_new or sp < min(35.0, cpa_ladder["tier1_05x_frontend_check_usd"]):
            diag_grade = "🕒 初始"
        elif hr_vc in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE"):
            diag_grade = "❌ 低效"
        elif hr_vc in ("SETTLING_72H", "LINK_ANOMALY_HOLD", "GATEWAY_HOLD_PROTECT", "COST_OVER_CAP_TRIM") or ((pay_info_n >= 2 or atc_n >= 5 or ic_n >= 3) and sp < cpa_ladder["tier3_20x_hard_stop_usd"]):
            diag_grade = "⚠️ 观察"
        else:
            diag_grade = "❌ 低效"

        enriched_ads.append(
            {
                **a,
                "delivery_status": eff_deliv_st,
                "is_delivery_stopped": is_stopped_ad,
                "site_name": s_obj.get("site_display_name") or a.get("site_id"),
                "brand_name": s_obj.get("current_brand_name") or "",
                "cpm_usd": cpm,
                "cpc_usd": cpc,
                "ctr_pct": round(ctr, 2),
                "frequency": round(freq, 2),
                "hook_rate_pct": hook_r,
                "adds_to_cart": atc_n,
                "checkouts_initiated": ic_n,
                "adds_of_payment_info": pay_info_n,
                "effective_purchases": eff_paid_n,
                "effective_cpa_usd": eff_cpa,
                "effective_roas": eff_roas,
                "diag_grade_cn": diag_grade,
                "click_to_visit_pct": None if lpv is None else (min(100.0, round(lpv * 100.0 / clk, 1)) if clk > 0 else 0.0),
                "attributed_checkouts_7d": chk_c,
                "attributed_paid_orders_7d": paid_c,
                "attributed_paid_rev_usd_7d": eff_rev_usd,
                "realized_cr_cpa_usd": hr_c.get("realized_cpa_usd") if hr_c else (round(sp / paid_c, 2) if (paid_c > 0 and sp > 0.0) else eff_cpa),
                "cum_spend_usd": hr_c.get("spend_usd") if hr_c else sp,
                "hours_elapsed": hr_c.get("hours_elapsed") if hr_c else None,
                "breakeven_cpa_usd": hr_c.get("breakeven_cpa_usd") if hr_c else be_cpa,
                "cpqi_target_usd": hr_c.get("cpqi_target_usd") if hr_c else None,
                "store_valid_visitors_cum": store_vis_cum if hr_c else None,
                "store_add_to_cart_cum": store_atc_cum if hr_c else None,
                "store_checkout_cum": store_ck_cum if hr_c else None,
                "store_cashier_cum": store_cash_cum if hr_c else None,
                "hr_verdict_code": hr_c.get("verdict_code") if hr_c else None,
                "hr_verdict_badge_cn": hr_c.get("verdict_badge_cn") if hr_c else None,
                "hr_action_guide_cn": hr_c.get("action_guide_cn") if hr_c else None,
                "post_format": cr_info.get("post_format") or a.get("creative_media_hint") or "UNKNOWN",
                "headline_text": (cr_info.get("headline_text") or "")[:90],
                "primary_text_snippet": (cr_info.get("primary_text") or "")[:140],
                "visitor_flagship_ios_pct": vis_info.get("flagship_ios_pct"),
                "visitor_residential_isp_pct": vis_info.get("residential_isp_pct"),
                "visitor_sample_n": vis_info.get("visitors_n", 0),
            }
        )

    total_spend = round(sum(a["spend_usd"] for a in enriched_ads), 2)
    total_impr = sum(int(a.get("impressions") or 0) for a in enriched_ads)
    total_clicks = sum(a["link_clicks"] for a in enriched_ads)
    total_atc = sum(int(a.get("adds_to_cart") or 0) for a in enriched_ads)
    uniq_cids = {a.get("global_cr_id") for a in enriched_ads if a.get("global_cr_id")}
    csv_ic_sum = sum(int(a.get("checkouts_initiated") or 0) for a in enriched_ads)
    bridge_ic_sum = sum(max(chk_by_cr.get(c, 0), int((hr_by_cr.get(c) or {}).get("store_checkout") or 0)) for c in uniq_cids)
    total_ic = max(csv_ic_sum, bridge_ic_sum)
    csv_pay_sum = sum(int(a.get("adds_of_payment_info") or 0) for a in enriched_ads)
    bridge_pay_sum = sum(int((hr_by_cr.get(c) or {}).get("store_cashier") or 0) for c in uniq_cids)
    total_pay_info = max(csv_pay_sum, bridge_pay_sum)
    total_fb_pur = sum(int(a.get("fb_purchases") or 0) for a in enriched_ads)
    probed_enriched = [a for a in enriched_ads if a.get("landing_page_views") is not None]
    probe_clicks_sum = sum(int(a["link_clicks"] or 0) for a in probed_enriched)
    total_lpv = sum(int(a["landing_page_views"] or 0) for a in probed_enriched)
    # Compute exact windowed PAID totals from SQL so >20 orders or 20 consecutive UNPAID rows never zero out ROAS!
    paid_orders = [o for o in cited_orders if o["payment_status"] == "PAID"]
    _p_where = ["is_internal_test = 0", "payment_status = 'PAID'"]
    _p_params: list[Any] = []
    if site_ids:
        _p_where.append(f"site_id IN ({','.join('?' for _ in site_ids)})")
        _p_params.extend(site_ids)
    if selected_cr_ids:
        _p_where.append(f"attributed_cr_id IN ({','.join('?' for _ in selected_cr_ids)})")
        _p_params.extend(selected_cr_ids)
    if start_pt and end_pt:
        _p_where.append("COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?")
        _p_params.extend([start_pt, end_pt])
    _p_row = con.execute(
        f"SELECT COUNT(*) AS n, COALESCE(SUM(gross_paid_usd), 0.0) AS rev FROM unified_orders WHERE {' AND '.join(_p_where)}",
        _p_params,
    ).fetchone()
    sql_paid_n = int((_p_row["n"] if _p_row else 0) or 0)
    sql_paid_rev = round(float((_p_row["rev"] if _p_row else 0.0) or 0.0), 2)
    paid_n = max(len(paid_orders), sql_paid_n)
    eff_total_purchases = max(paid_n, total_fb_pur)
    paid_rev = max(round(sum(o["gross_paid_usd"] for o in paid_orders), 2), sql_paid_rev)
    eff_total_rev = paid_rev if paid_rev > 0 else round(eff_total_purchases * ref_aov, 2)
    overall_roas = round(eff_total_rev / total_spend, 2) if total_spend > 0 else 0.0
    visit_pct: float | None = min(100.0, round(total_lpv * 100.0 / probe_clicks_sum, 1)) if probe_clicks_sum > 0 else None

    link_ctr_all = round(total_clicks * 100.0 / total_impr, 2) if total_impr > 0 else 0.0
    click_to_atc_pct = round(total_atc * 100.0 / total_clicks, 2) if total_clicks > 0 else 0.0
    atc_to_ic_pct = round(total_ic * 100.0 / total_atc, 2) if total_atc > 0 else None
    ic_to_pay_pct = round(total_pay_info * 100.0 / total_ic, 2) if (total_ic > 0 and total_pay_info > 0) else None
    pay_to_pur_pct = round(eff_total_purchases * 100.0 / total_pay_info, 2) if total_pay_info > 0 else None
    six_step_funnel = {
        "impressions": total_impr,
        "link_clicks": total_clicks,
        "link_ctr_pct": link_ctr_all,
        "landing_page_views": total_lpv,
        "click_to_lpv_pct": visit_pct,
        "adds_to_cart": total_atc,
        "click_to_atc_pct": click_to_atc_pct,
        "checkouts_initiated": total_ic,
        "atc_to_ic_pct": atc_to_ic_pct,
        "adds_of_payment_info": total_pay_info,
        "ic_to_payment_pct": ic_to_pay_pct,
        "purchases_final": eff_total_purchases,
        "store_paid_orders": paid_n,
        "meta_pixel_purchases": total_fb_pur,
        "payment_to_purchase_pct": pay_to_pur_pct,
    }
    cbo_cannibals = detect_cbo_fatigue_cannibals(reg, site_ids, start_date_pt=start_pt, end_date_pt=end_pt)

    # Auto-discover proven winner assets (within RBAC scope) for Post ID / cross-site migration advice
    win_where = "" if role == "ADMIN" else (f"AND c.site_id IN ({','.join('?' for _ in site_ids)})" if site_ids else "AND 1=0")
    win_params = [] if role == "ADMIN" else list(site_ids)
    proven_winner_assets = [
        {
            "site_name": r["site_display_name"],
            "creative_code": r["store_cr_code"] or r["global_cr_id"],
            "post_format": r["post_format"],
            "headline_text": (r["headline_text"] or "")[:70],
            "primary_text": (r["primary_text"] or "")[:120],
            "post_id_locked": r["post_id_locked"] or "",
        }
        for r in con.execute(
            f"""
            SELECT c.global_cr_id, c.store_cr_code, c.post_format, c.headline_text, c.primary_text,
                   c.post_id_locked, s.site_display_name
            FROM creatives_vault c
            JOIN sites s ON s.site_id = c.site_id
            WHERE (c.lifecycle_state = 'TOP10_ACTIVE' OR c.cohort_mode = 'legacy_winner')
              AND c.lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED')
              {win_where}
            ORDER BY c.created_at DESC LIMIT 5
            """,
            win_params,
        ).fetchall()
    ]

    us_ads = [a for a in enriched_ads if str(a.get("country_code") or "US").upper() == "US"]
    us_sp = round(sum(a["spend_usd"] for a in us_ads), 2)
    us_imp = sum(int(a.get("impressions") or 0) for a in us_ads)
    us_clk = sum(int(a.get("link_clicks") or 0) for a in us_ads)
    us_cpm = round(us_sp * 1000.0 / us_imp, 2) if us_imp > 0 else 0.0
    us_ctr = round(us_clk * 100.0 / us_imp, 2) if us_imp > 0 else 0.0
    us_cpc = round(us_sp / us_clk, 2) if us_clk > 0 else 0.0

    site_names = [s["site_display_name"] for s in site_lookup.values()]
    capsule_label = (
        f"挂载范围：全盘 {len(site_ids)} 站 · 近 {days} 天实盘"
        if role == "ADMIN" and not selected_ad_ids and not selected_cr_ids
        else (
            f"挂载范围：已勾选 {len(selected_ad_ids or selected_cr_ids or [])} 项实盘记录"
            if (selected_ad_ids or selected_cr_ids)
            else f"隔离范围：仅 {', '.join(site_names[:2]) or '本人站点'} · 近 {days} 天实盘"
        )
    )

    country_rules_summary = [
        {
            "country": c.get("country_code"),
            "min_ctr_pct": c.get("stage1_min_ctr_pct"),
            "stage1_kill_spend_usd": c.get("stage1_kill_spend_usd") or c.get("stage2_zero_checkout_spend_usd"),
        }
        for c in reg.list_country_rules()
    ]
    site_configs_summary = [
        {
            "site_id": s.get("site_id"),
            "name": s.get("site_display_name"),
            "site_status": s.get("site_status") or "ACTIVE",
            "is_operable": bool(s.get("site_is_operable", True)),
            "brand": s.get("current_brand_name"),
            "age_targeting": s.get("default_age_range"),
            "devices": s.get("allowed_devices"),
            "daily_cap_usd": s.get("daily_budget_cap_usd"),
        }
        for s in site_lookup.values()
    ]

    extra_admin: dict[str, Any] = {}
    if role == "ADMIN":
        from ..engines.horse_race_engine import evaluate_running_ads_unified as _eval_admin_uni

        _admin_ueval = _eval_admin_uni(reg, site_ids=site_ids, viewer_role="ADMIN")
        extra_admin["dual_roi_ledger"] = compute_dual_roi_ledger(reg, site_ids)
        extra_admin["top_sku_demand"] = rank_skus_by_market_demand_and_margin(reg, country_code=country_code or "US", viewer_role="ADMIN")["recommended_top_skus"][:5]
        extra_admin["team_buyer_execution"] = _query_team_buyer_execution(reg, start_pt, unified_eval=_admin_ueval)
        extra_admin["standup_radar"] = build_standup_supervision_radar(reg, site_ids, unified_eval=_admin_ueval)
    else:
        extra_admin["my_daily_todo_fulfillment"] = _query_buyer_daily_todo_fulfillment(con, user_ctx["user_id"], start_pt)

    # ---- Explicit 4-Tier Judgment Baselines & Missing-Signal Degradation Audit ----
    ph_s = ",".join("?" for _ in site_ids) if site_ids else "''"
    geo_rows = con.execute(
        f"""
        SELECT COALESCE(country_code, 'US') AS cc,
               COUNT(*) AS n_rows,
               COALESCE(SUM(spend_usd), 0) AS sp,
               COALESCE(SUM(impressions), 0) AS imp,
               COALESCE(SUM(link_clicks), 0) AS clk,
               COALESCE(SUM(landing_page_views), 0) AS lpv,
               COALESCE(SUM(fb_purchases), 0) AS fb_pur,
               COALESCE(SUM(CASE WHEN global_cr_id IS NOT NULL AND is_unregistered_wild = 0 THEN spend_usd ELSE 0 END), 0) AS linked_sp
        FROM v_ad_canonical_latest
        WHERE site_id IN ({ph_s})
        GROUP BY COALESCE(country_code, 'US')
        """,
        site_ids,
    ).fetchall() if site_ids else []

    priors = {
        "US": {"cpm": 85.0, "ctr": 2.6, "cpc": 3.2, "lpv_rate": 78.0},
        "PR": {"cpm": 26.0, "ctr": 2.4, "cpc": 1.1, "lpv_rate": 72.0},
        "HK": {"cpm": 45.0, "ctr": 2.2, "cpc": 2.0, "lpv_rate": 75.0},
    }
    market_baselines: dict[str, Any] = {}
    all_sp_canon = 0.0
    all_linked_sp = 0.0
    all_fb_pur = 0
    for gr in geo_rows:
        cc_k = str(gr["cc"] or "US").upper()
        imp_g = int(gr["imp"] or 0)
        sp_g = float(gr["sp"] or 0.0)
        clk_g = int(gr["clk"] or 0)
        lpv_g = int(gr["lpv"] or 0)
        all_sp_canon += sp_g
        all_linked_sp += float(gr["linked_sp"] or 0.0)
        all_fb_pur += int(gr["fb_pur"] or 0)
        pr = priors.get(cc_k, {"cpm": 60.0, "ctr": 2.2, "cpc": 2.5, "lpv_rate": 75.0})
        emp_cpm = (sp_g * 1000.0 / imp_g) if imp_g > 0 else pr["cpm"]
        emp_ctr = (clk_g * 100.0 / imp_g) if imp_g > 0 else pr["ctr"]
        emp_cpc = (sp_g / clk_g) if clk_g > 0 else pr["cpc"]
        emp_lpv_r = min(100.0, lpv_g * 100.0 / clk_g) if clk_g > 0 else pr["lpv_rate"]
        # Bayesian smoothing weight alpha = Impr / (Impr + 3000) when sample is small
        alpha = round(imp_g / (imp_g + 3000.0), 2)
        eff_cpm = round(alpha * emp_cpm + (1.0 - alpha) * pr["cpm"], 2)
        eff_ctr = round(alpha * emp_ctr + (1.0 - alpha) * pr["ctr"], 2)
        eff_cpc = round(alpha * emp_cpc + (1.0 - alpha) * pr["cpc"], 2)
        market_baselines[cc_k] = {
            "sample_ads": int(gr["n_rows"] or 0),
            "sample_impressions": imp_g,
            "sample_spend_usd": round(sp_g, 2),
            "empirical_cpm_usd": round(emp_cpm, 2),
            "empirical_ctr_pct": round(emp_ctr, 2),
            "empirical_cpc_usd": round(emp_cpc, 2),
            "empirical_lpv_rate_pct": round(emp_lpv_r, 1),
            "effective_baseline_cpm_usd": eff_cpm,
            "effective_baseline_ctr_pct": eff_ctr,
            "effective_baseline_cpc_usd": eff_cpc,
            "baseline_source": (
                "本队实盘充足基线 (Empirical)"
                if imp_g >= 5000
                else (f"小样本贝叶斯平滑 (实盘权重 {int(alpha*100)}% + 行业先验 {int((1-alpha)*100)}%)" if imp_g >= 300 else "冷启动行业先验 (Prior)")
            ),
        }

    ord_agg = con.execute(
        f"""
        SELECT COUNT(*) AS paid_cnt, COALESCE(AVG(gross_paid_usd), 0) AS aov_usd, COALESCE(SUM(gross_paid_usd), 0) AS rev_usd
        FROM unified_orders
        WHERE is_internal_test = 0 AND payment_status = 'PAID' AND site_id IN ({ph_s})
        """,
        site_ids,
    ).fetchone() if site_ids else None
    store_paid_all = int(ord_agg["paid_cnt"] or 0) if ord_agg else 0
    realized_aov = round(float(ord_agg["aov_usd"] or 0.0), 2) if ord_agg else 0.0
    store_rev_all = round(float(ord_agg["rev_usd"] or 0.0), 2) if ord_agg else 0.0

    linked_ratio_pct = round(all_linked_sp * 100.0 / all_sp_canon, 1) if all_sp_canon > 0 else 0.0
    vis_n = int(cited_visitors.get("total_n") or 0)
    degradation_protocols: list[str] = []
    if linked_ratio_pct < 35.0:
        degradation_protocols.append(
            f"追踪码绑定率仅 {linked_ratio_pct}%（大量历史老计划未带 Cxxxx 追踪码）：禁止把站内无码订单强行归因到单条无码广告，必须降级采用『站点总实收 vs 总花费 (混合 MER / 混合 CPA) + 单计划前端进站单价 (Cost/LPV) + 像素回传辅助』双层口径评估。"
        )
    if store_paid_all > 0 and all_fb_pur < store_paid_all * 0.7:
        degradation_protocols.append(
            f"像素漏回传预警：独立站真实已付款 {store_paid_all} 单（${store_rev_all:.2f}），但 Meta 报表仅捕获 {all_fb_pur} 次购买——严禁仅凭面板 0 成效盲砍高进站率计划！"
        )
    if vis_n < 15:
        degradation_protocols.append(
            f"14维访客探针样本不足（当前 N={vis_n}）：严禁脑补 iPhone 旗舰机型占比，改用报表原生『点击进站率 (落地页浏览/链接点击)』与『单次落地页浏览成本』评估流量纯度。"
        )

    judgment_baselines = {
        "financial_tier_l1": {
            "breakeven_cpa_usd": be_cpa,
            "realized_store_aov_usd": realized_aov if store_paid_all >= 3 else None,
            "store_paid_orders_total": store_paid_all,
            "store_revenue_total_usd": store_rev_all,
            "blended_site_cpa_usd": round(all_sp_canon / store_paid_all, 2) if store_paid_all > 0 else None,
            "blended_mer_roas": round(store_rev_all / all_sp_canon, 2) if all_sp_canon > 0 else None,
            "source_note": "基于真实站内实付订单客单价与货盘净毛利核算" if store_paid_all >= 5 else "历史实付单较少，按货盘标准售价理论核算",
        },
        "market_cohort_tier_l2": market_baselines,
        "signal_completeness_tier_l3": {
            "creative_link_binding_pct": linked_ratio_pct,
            "visitor_14d_sample_n": vis_n,
            "meta_pixel_purchases_total": all_fb_pur,
            "active_degradation_rules": degradation_protocols,
        },
    }

    from ..engines.door_opener_matrix import build_door_opener_matrix, format_door_opener_ai_summary
    from ..engines.evidence_builder import build_unpaid_three_bucket_radar
    from ..engines.horse_race_engine import detect_gateway_outage_shield

    door_matrix = build_door_opener_matrix(reg, site_ids=site_ids, viewer_role=role)
    door_summary_cn = format_door_opener_ai_summary(door_matrix, viewer_role=role)
    gw_shield = detect_gateway_outage_shield(con)
    unpaid_radar = build_unpaid_three_bucket_radar(con, site_ids=site_ids)

    dual_clk = get_dual_clock_status()
    return {
        "capsule_label": capsule_label,
        "site_ids": site_ids,
        "site_names": site_names,
        "window_pt": f"{start_pt} ~ {end_pt}",
        "clock_anchor": {
            "today_pt": dual_clk.get("pt_date") or today_pt_str(),
            "settled_yesterday_pt": end_pt,
            "now_pt_hhmm": str(dual_clk.get("pt_time") or "")[:5],
            "now_bjt_date": dual_clk.get("bjt_date") or "",
            "now_bjt_hhmm": str(dual_clk.get("bjt_time") or "")[:5],
        },
        "yesterday_pt_date": end_pt,
        "yesterday_pt_total_spend_usd": yesterday_pt_total_spend,
        "yesterday_pt_summary": yesterday_pt_summary,
        "yesterday_pt_ads": yesterday_pt_ads,
        "today_pt_summary": today_pt_summary,
        "today_pt_ads": today_pt_ads,
        "days": days,
        "breakeven_cpa_usd": be_cpa,
        "min_breakeven_roas": be_roas,
        "reference_aov_usd": realized_aov if store_paid_all >= 3 else ref_aov,
        "dynamic_cpa_ladder": cpa_ladder,
        "six_step_funnel": six_step_funnel,
        "cbo_fatigue_cannibals": cbo_cannibals,
        "proven_winner_assets": proven_winner_assets,
        "judgment_baselines": judgment_baselines,
        "door_opener_matrix": door_matrix,
        "door_opener_summary_cn": door_summary_cn,
        "gateway_outage_shield": gw_shield,
        "unpaid_three_bucket_radar": unpaid_radar,
        "summary_metrics": {
            "ads_count": len(enriched_ads),
            "total_spend_usd": total_spend,
            "total_impressions": total_impr,
            "overall_cpm_usd": round(total_spend * 1000.0 / total_impr, 2) if total_impr > 0 else 0.0,
            "total_clicks": total_clicks,
            "overall_ctr_pct": link_ctr_all,
            "overall_cpc_usd": round(total_spend / total_clicks, 2) if total_clicks > 0 else 0.0,
            "click_to_visit_pct": visit_pct,
            "adds_to_cart": total_atc,
            "checkouts_initiated": total_ic,
            "adds_of_payment_info": total_pay_info,
            "effective_purchases_cnt": eff_total_purchases,
            "overall_roas": overall_roas,
            "paid_orders_cnt": paid_n,
            "paid_revenue_usd": paid_rev,
            "avg_paid_cpa_usd": round(total_spend / eff_total_purchases, 2) if eff_total_purchases > 0 else None,
            "us_market_cpm_usd": us_cpm,
            "us_market_ctr_pct": us_ctr,
            "us_market_cpc_usd": us_cpc,
        },
        "site_configs": site_configs_summary,
        "country_baselines": country_rules_summary,
        "cited_ads": enriched_ads,
        "cited_orders": cited_orders,
        "cited_visitors": cited_visitors,
        "peer_8d_context": _load_peer_8d_for_review(con),
        **extra_admin,
    }


def _load_peer_8d_for_review(con: sqlite3.Connection) -> dict[str, Any]:
    try:
        from ..engines.intel_cross_analyzer import get_peer_8d_context_for_internal_engines

        return get_peer_8d_context_for_internal_engines(con, limit=3)
    except Exception:
        return {"deep_cache_entries_scanned": 0, "sku_matrix_hits": {}, "landing_price_samples": [], "site_maturity_samples": []}


def _should_attach_rule_proposal(preset_key: str | None, question: str) -> bool:
    if preset_key == "domain_rule_tuning":
        return True
    q = (question or "").strip().lower()
    return any(kw in q for kw in ("规则", "阈值", "权重", "调优", "参数", "底线", "校准"))


def _default_follow_up_questions(role: str, preset_key: str | None, question: str, mounted_ctx: dict[str, Any]) -> list[str]:
    q = (question or "").upper()
    ads = mounted_ctx.get("cited_ads") or []
    top_ad = ads[0]["ad_name"] if ads else "当前主力计划"
    if "CPM" in q or preset_key == "us_high_cpm_diagnosis":
        return [
            f"当前千展偏高但有高意向/填卡的计划（如 {top_ad}），今晚 00:15 UTC-8 能加预算 +20% 吗？",
            "目前哪些高千展且点击率偏低的计划触发了软风控惩罚，该立刻换什么门面图？",
            "美区新测图排期 04:00 UTC-8 启动时，跑满 48 小时前哪些异常信号允许提前止损？",
        ]
    if role == "ADMIN":
        return [
            "帮我列出今天 00:15 UTC-8 全盘必须立即关停止损的在投异常计划清单",
            "结合当前高毛利热销货盘，怎么给各活跃站点做跨站三必改视觉防撞与选品错位？",
            "检查当前美区与波多黎各预警线及早盘阈值是否需要根据近期实盘微调？",
        ]
    return [
        f"围绕 {top_ad} 的进站人群表现，我下一步该怎么换机位/载体异构改图裂变？",
        "按我的站点日预算上限，帮我算好今天每条在跑计划的具体预算调整金额",
        "结合当前站内热销品与门面过审打法，下一组 04:00 UTC-8 新测图该选哪个落地页？",
    ]


def _render_clean_chinese_executive_brief(mounted_ctx: dict[str, Any], role: str) -> str:
    """Render mounted SQL truth into a zero-jargon Chinese Executive Dossier so the LLM focuses 100% on causal diagnosis."""
    m = mounted_ctx.get("summary_metrics") or {}
    be_cpa = float(mounted_ctx.get("breakeven_cpa_usd") or 110.0)
    be_roas = float(mounted_ctx.get("min_breakeven_roas") or 1.85)
    ref_aov = float(mounted_ctx.get("reference_aov_usd") or 295.0)
    ladder = mounted_ctx.get("dynamic_cpa_ladder") or build_dynamic_target_cpa_ladder(be_cpa)
    fn = mounted_ctx.get("six_step_funnel") or {}
    ads = mounted_ctx.get("cited_ads") or []
    cannibals = mounted_ctx.get("cbo_fatigue_cannibals") or []
    winners = mounted_ctx.get("proven_winner_assets") or []
    jb = mounted_ctx.get("judgment_baselines") or {}
    deg_rules = ((jb.get("signal_completeness_tier_l3") or {}).get("active_degradation_rules")) or []
    vis = mounted_ctx.get("cited_visitors") or {}

    is_admin_role = str(role or "").upper() == "ADMIN"
    anchor_line = (
        f"- 参考首单客单价：${ref_aov:.2f} | 当前国家预警线（账面打平基准）：${be_cpa:.2f} | 理想控本目标（0.85x预警线）：${ladder['target_cpa_usd']:.2f} | 动态参考打平 ROAS：{be_roas:.2f}（多盒大单保护：单笔首单实收 >=$300 且账面 ROAS >= {be_roas:.2f}）"
        if is_admin_role
        else f"- 参考首单客单价：${ref_aov:.2f} | 当前国家预警线：${be_cpa:.2f} | 理想控本目标（0.85x预警线）：${ladder['target_cpa_usd']:.2f} | 大单保护绿灯：单笔首单实收 >=$300 且账面营收 ROAS >= {be_roas:.2f}"
    )
    clk_a = mounted_ctx.get("clock_anchor") or {}
    yday_pt = str(mounted_ctx.get("yesterday_pt_date") or clk_a.get("settled_yesterday_pt") or "")
    today_pt_a = str(clk_a.get("today_pt") or "")
    bjt_str = f"{clk_a.get('now_bjt_date', '')} {clk_a.get('now_bjt_hhmm', '')}".strip()
    pt_str = f"{today_pt_a} {clk_a.get('now_pt_hhmm', '')}".strip()

    lines: list[str] = [
        "### 【零、当前统一时钟与美西结算日锚点（全站严守美西 UTC-8）】",
        f"- 当前北京时间：{bjt_str or '-'} | 当前美西时间：{pt_str or '-'}（美西今日 `{today_pt_a or '-'}` 仍在盘中未日结）",
        f"- **美西刚日结「昨天」= `{yday_pt or '-'}`**（凡用户提到「昨天 / 昨日」，一律指美西 `{yday_pt or '-'}` 结算日，严禁按北京时间错算！）",
        f"- 本会话挂载近 {mounted_ctx.get('days', 7)} 天已日结统计窗：美西 `{mounted_ctx.get('window_pt')}`。",
        "",
        f"### 【一、账户与财务基准锚点】（{mounted_ctx.get('capsule_label')} · 统计窗口 {mounted_ctx.get('window_pt')} · 以下成交仅统计独立站首单实付，不含老客/私域回购）",
        anchor_line,
        (
            f"- 按预警线动态比例标尺：单组ABO日预算建议 ${ladder['abo_daily_test_rec_usd']:.0f}/天（0.55x目标CPA）| "
            f"0.5x前端点击检验线 ${ladder['tier1_05x_frontend_check_usd']:.0f} | "
            f"1.0x~1.5x加购/填卡留观缓冲线 ${ladder['tier2_10x_zero_intent_stop_usd']:.0f}~${ladder['tier2_15x_high_intent_buffer_usd']:.0f} | "
            f"2.0x零首单硬止损线 ${ladder['tier3_20x_hard_stop_usd']:.0f}"
        ),
        (
            f"- 全局总览：共 {m.get('ads_count', 0)} 条去重广告 | 窗口总花费 ${m.get('total_spend_usd', 0):.2f} | "
            f"首单实付成交 {m.get('effective_purchases_cnt', m.get('paid_orders_cnt', 0))} 单（独立站已付首单 {m.get('paid_orders_cnt', 0)} 单）| "
            f"综合账面 ROAS {m.get('overall_roas', 0):.2f} | 平均千展成本 ${m.get('overall_cpm_usd', 0):.2f} | 链接点击率 {m.get('overall_ctr_pct', 0):.2f}%"
        ),
    ]

    # 6-Step Funnel Section (Peptide first-order direct-pay benchmarks, strictly excluding repeat orders)
    atc_r = fn.get("click_to_atc_pct", 0.0)
    ic_r = fn.get("atc_to_ic_pct")
    pay_r = fn.get("ic_to_payment_pct")
    p2p_r = fn.get("payment_to_purchase_pct")
    lines.append("\n### 【二、全链路 6 步转化漏斗实测（仅计首单实付，不含回购）】")
    lines.append(
        f"- 展示 {fn.get('impressions', 0)} 次 → 链接点击 {fn.get('link_clicks', 0)} 次（外链点击率 {fn.get('link_ctr_pct', 0):.2f}%）"
        f" → 落地页浏览 {fn.get('landing_page_views', 0)} 次（进站率 {fn.get('click_to_lpv_pct') if fn.get('click_to_lpv_pct') is not None else '未绑追踪码'}%）"
        f" → 加购 {fn.get('adds_to_cart', 0)} 次（点击→加购率 {atc_r:.2f}%，多肽高客单参考线 >=4.5%）"
        f" → 发起结账 {fn.get('checkouts_initiated', 0)} 次（加购→结账率 {f'{ic_r:.1f}%' if ic_r is not None else '-'}）"
        f" → 填卡/收银台 {fn.get('adds_of_payment_info', 0)} 次（结账→填卡率 {f'{pay_r:.1f}%' if pay_r is not None else '-'}）"
        f" → 首单线上实付 {fn.get('purchases_final', 0)} 单（填卡→首单直付率 {f'{p2p_r:.1f}%，多肽无分期直付参考线 40%~60%（其余重点排查拒付并联动私域跟进首单）' if p2p_r is not None else '暂无填卡列'}）"
    )
    if vis.get("note_cn"):
        lines.append(f"- 进站人群画像（仅观测点击进站者）：{vis['note_cn']}")
    for tc in (vis.get("tier_c_tech_alerts") or [])[:2]:
        lines.append(f"- {tc.get('message_cn', '')}")
    p8d = mounted_ctx.get("peer_8d_context") or {}
    lp_samples = p8d.get("landing_price_samples") or []
    if lp_samples:
        p_txt = "；".join(
            f"{s.get('title', '')[:28]} (${s.get('min_price_usd')}~${s.get('max_price_usd')})"
            for s in lp_samples[:3]
        )
        lines.append(f"- 外部 8 维穿透同行美区价盘参照（先验参考，非盈利证明）：{p_txt}")

    # Campaign & Ad Deduplicated Breakdown
    if ads:
        lines.append("\n### 【三、重点广告明细（已按单条广告跨日去重汇总，含独立站双桥实测）】")
        for a in ads[:15]:
            fmt_up = str(a.get("post_format") or "").upper()
            is_video_ad = ("VIDEO" in fmt_up) or (a.get("hook_rate_pct") is not None and float(a.get("hook_rate_pct") or 0.0) > 0.0)
            hook_s = f" | 前3秒完播 {a['hook_rate_pct']}%" if (is_video_ad and a.get("hook_rate_pct") is not None) else " | 形式:静态图"
            cpa_s = f"${a['effective_cpa_usd']:.2f}" if a.get("effective_cpa_usd") is not None else "暂无首单"
            ios_s = f" | 旗舰iPhone {a['visitor_flagship_ios_pct']}%" if a.get("visitor_flagship_ios_pct") is not None else ""
            hrs_s = f" | 已跑:{int(a['hours_elapsed'])}h" if a.get("hours_elapsed") is not None else ""
            cum_s = f"(累计:${float(a['cum_spend_usd']):.2f})" if a.get("cum_spend_usd") is not None else ""
            be_s = f" | 本国预警线:${float(a['breakeven_cpa_usd']):.2f}" if a.get("breakeven_cpa_usd") is not None else ""
            op_s = "" if a.get("is_operable", True) else " | ⚠️已停用/封禁历史户(禁操作)"
            deliv_raw = str(a.get("delivery_status") or "ACTIVE").upper()
            is_paused_line = bool(a.get("is_delivery_stopped") or deliv_raw in ("PAUSED", "INACTIVE", "OFF", "NOT_DELIVERING"))
            deliv_s = "⏹️已关停(PAUSED·严禁重复喊关停)" if is_paused_line else deliv_raw
            bridge_s = (
                f" | 站内双桥累计(进站{a['store_valid_visitors_cum']}/加购{a['store_add_to_cart_cum']}/结账{a['store_checkout_cum']}/收银台{a['store_cashier_cum']})"
                if a.get("store_checkout_cum") is not None
                else ""
            )
            act_s = f" | 系统动作:{a['hr_action_guide_cn']}" if a.get("hr_action_guide_cn") else ""
            lines.append(
                f"- [系统裁决:{a.get('diag_grade_cn', '观察')}] 站点:{a.get('site_name')} | 国家:{a.get('country_code', 'US')}{be_s} | 系列:{a.get('campaign_name')}({a.get('budget_type', 'ABO')}) | "
                f"广告:{a.get('ad_name')} | 状态:{deliv_s}{op_s}{hrs_s} | "
                f"窗口花费:${a.get('spend_usd', 0):.2f}{cum_s} | 频次:{a.get('frequency', 0):.2f} | 千展:${a.get('cpm_usd', 0):.2f} | 点击率:{a.get('ctr_pct', 0):.2f}%{hook_s} | "
                f"进站率:{a.get('click_to_visit_pct') if a.get('click_to_visit_pct') is not None else '-'}% | "
                f"窗口加购:{a.get('adds_to_cart', 0)} | 窗口像素结账:{a.get('checkouts_initiated', 0)}{bridge_s} | "
                f"首单实付:{a.get('effective_purchases', 0)}单(单均 {cpa_s} · 账面ROAS {a.get('effective_roas', 0):.2f}){ios_s}{act_s} | "
                f"区间:{a.get('date_range', '-')}"
                + (f" | 标题:「{a['headline_text']}」" if a.get("headline_text") else "")
            )

    yday_ads = mounted_ctx.get("yesterday_pt_ads") or []
    yday_sp_tot = float(mounted_ctx.get("yesterday_pt_total_spend_usd") or 0.0)
    yday_sum = mounted_ctx.get("yesterday_pt_summary") or {}
    today_sum = mounted_ctx.get("today_pt_summary") or {}
    if yday_pt:
        if yday_ads or int(yday_sum.get("paid_orders") or 0) > 0:
            y_paid_n = int(yday_sum.get("paid_orders") or 0)
            y_paid_rev = float(yday_sum.get("paid_revenue_usd") or 0.0)
            y_roi = yday_sum.get("gross_roi")
            y_bf = yday_sum.get("bridge_ad_funnel") or {}
            y_bf_str = (
                f" | 独立站双桥(有效进站{int(y_bf.get('valid_visitors') or 0)}→加购{int(y_bf.get('add_to_cart') or 0)}→结账{int(y_bf.get('checkout') or 0)}→收银台{int(y_bf.get('cashier') or 0)})"
                if int(y_bf.get("valid_visitors") or 0) > 0
                else ""
            )
            lines.append(
                f"\n### 【三B、美西昨日（{yday_pt}）单日逐计划明细（单日花费 ${yday_sp_tot:.2f} | 独立站实付 {y_paid_n} 单 / ${y_paid_rev:.2f}"
                f"{f' | Gross ROI {y_roi:.2f}x' if y_roi is not None else ''}{y_bf_str}；仅供昨日单日复盘，不重复计入上方7天汇总）】"
            )
            y_by_site = yday_sum.get("by_site") or []
            if len(y_by_site) > 1:
                s_parts = [
                    f"{sb['site_name']}：花费 ${float(sb['spend_usd']):.2f} / 实付 {sb['paid_orders']} 单(${float(sb['paid_revenue_usd']):.2f})"
                    for sb in y_by_site
                ]
                lines.append("- 昨日分站汇总：" + "；".join(s_parts))
            for ya in yday_ads[:20]:
                yst = "⏹️已关停(PAUSED)" if str(ya.get("delivery_status") or "").upper() in ("PAUSED", "INACTIVE", "OFF", "NOT_DELIVERING") else str(ya.get("delivery_status") or "ACTIVE")
                yvis = f"{ya['click_to_visit_pct']}%" if ya.get("click_to_visit_pct") is not None else "-"
                site_prefix = f"站点:{ya.get('site_name')} | " if len(y_by_site) > 1 else ""
                lines.append(
                    f"- 昨日({yday_pt}) | {site_prefix}国家:{ya.get('country_code', 'US')} | 广告:{ya.get('ad_name')} | 最新状态:{yst} | "
                    f"单日花费:${float(ya.get('spend_usd') or 0):.2f} | 曝光:{ya.get('impressions', 0)} | 千展:${float(ya.get('cpm_usd') or 0):.2f} | "
                    f"点击:{ya.get('link_clicks', 0)}({float(ya.get('ctr_pct') or 0):.2f}%) | 进站率:{yvis} | "
                    f"单日加购:{ya.get('adds_to_cart', 0)} | 单日像素结账:{ya.get('checkouts_initiated', 0)} | 单日像素买单:{ya.get('fb_purchases', 0)}"
                )
        else:
            lines.append(f"\n### 【三B、美西昨日（{yday_pt}）已日结单日明细】\n- 美西昨日（{yday_pt}）尚未导入花费 CSV，回答昨日问题时须如实说明待导表，严禁拿近 7 天累计冒充昨日单日花费。")

    if today_pt_a:
        t_sp_tot = float(today_sum.get("total_spend_usd") or 0.0)
        t_paid_n = int(today_sum.get("paid_orders") or 0)
        t_paid_rev = float(today_sum.get("paid_revenue_usd") or 0.0)
        t_ad_f = today_sum.get("bridge_ad_funnel") or {}
        t_st_f = today_sum.get("bridge_store_funnel") or {}
        t_by_site = today_sum.get("by_site") or []
        t_ads_list = mounted_ctx.get("today_pt_ads") or today_sum.get("ads") or []
        lines.append(
            f"\n### 【三C、美西今日（{today_pt_a}）盘中实时进度与逐计划明细（截至美西 {clk_a.get('now_pt_hhmm') or '-'}，未日结；本轮已自动同步最新数据库）】"
        )
        lines.append(
            f"- 今日盘中花费 CSV：${t_sp_tot:.2f}{'（尚未上传今日盘中表，属美西盘中正常状态）' if (t_sp_tot <= 0 and not t_ads_list) else '（已同步今日最新上传 CSV）'} | "
            f"今日独立站实时实付：{t_paid_n} 单（${t_paid_rev:.2f}） | "
            f"今日 WP 双桥广告实时：有效进站 {int(t_ad_f.get('valid_visitors') or 0)} 人（全站含自然 {int(t_st_f.get('valid_visitors') or 0)} 人）→ "
            f"加购 {int(t_ad_f.get('add_to_cart') or 0)} 人 → 结账 {int(t_ad_f.get('checkout') or 0)} 人 → 收银台 {int(t_ad_f.get('cashier') or 0)} 人"
        )
        if len(t_by_site) > 1:
            t_parts = [
                f"{tb['site_name']}：花费 ${float(tb['spend_usd']):.2f} / 实付 {tb['paid_orders']} 单 / 广告进站 {tb['valid_visitors']} 人 / 加购 {tb['add_to_cart']} 人 / 结账 {tb['checkout']} 人"
                for tb in t_by_site
            ]
            lines.append("- 今日分站实时动态：" + "；".join(t_parts))
        for ta in t_ads_list[:20]:
            tst = "⏹️已关停(PAUSED)" if str(ta.get("delivery_status") or "").upper() in ("PAUSED", "INACTIVE", "OFF", "NOT_DELIVERING") else str(ta.get("delivery_status") or "ACTIVE")
            tvis = f"{ta['click_to_visit_pct']}%" if ta.get("click_to_visit_pct") is not None else "-"
            tcpc = f"${float(ta['cpc_usd']):.2f}" if ta.get("cpc_usd") is not None else "-"
            tsite_p = f"站点:{ta.get('site_name')} | " if len(t_by_site) > 1 else ""
            lines.append(
                f"- 今日盘中({today_pt_a}) | {tsite_p}国家:{ta.get('country_code', 'US')} | 广告:{ta.get('ad_name')} | 状态:{tst} | "
                f"今日花费:${float(ta.get('spend_usd') or 0):.2f} | 曝光:{ta.get('impressions', 0)} | 千展:${float(ta.get('cpm_usd') or 0):.2f} | "
                f"点击:{ta.get('link_clicks', 0)}({float(ta.get('ctr_pct') or 0):.2f}%) | 单次点击CPC:{tcpc} | 进站率:{tvis} | "
                f"今日加购:{ta.get('adds_to_cart', 0)} | 今日像素结账:{ta.get('checkouts_initiated', 0)} | 今日像素买单:{ta.get('fb_purchases', 0)}"
            )

    if cannibals:
        lines.append("\n### 【四、CBO 预算虹吸与受众疲劳报警】")
        for c in cannibals[:5]:
            lines.append(f"- {c['action_cn']}")

    if winners:
        lines.append("\n### 【五、已验证赢家资产（支持原帖编号继承与受众联动）】")
        for w in winners[:5]:
            pid_note = f"（已锁原帖编号 {w['post_id_locked']}）" if w.get("post_id_locked") else ""
            lines.append(f"- {w['site_name']} · 编号 {w['creative_code']}{pid_note} · 版式 {w['post_format']} · 标题「{w['headline_text']}」")

    if role == "ADMIN":
        exec_rows = mounted_ctx.get("team_buyer_execution") or []
        if exec_rows:
            lines.append("\n### 【六、团队投手执行力与日报待办兑现率】")
            for br in exec_rows[:8]:
                lines.append(
                    f"- {br['投手姓名']}（负责：{br['负责站点']}）：花费 ${br['累计广告花费美元']:.1f} | 实付 {br['实际付款单数']} 单 | "
                    f"单均成本 {br['实付单均成本美元'] or '暂无'} | 未绑专属链接计划 {br['未绑定专属素材链接计划数']} 条 | "
                    f"超标零意向计划 {br.get('超额空烧未止损计划数', 0)} 条 | 日报待办兑现率 {br.get('日报待办兑现率', '-')}"
                )
        top_skus = mounted_ctx.get("top_sku_demand") or []
        if top_skus:
            sku_line = "、".join(f"{s['sku_code']}(售价${s.get('retail_price_usd', 0)} · 综合热度{s['composite_score']}分)" for s in top_skus[:5])
            lines.append(f"\n### 【七、三源选品主推热销货盘】\n- {sku_line}")
    else:
        my_todo = mounted_ctx.get("my_daily_todo_fulfillment") or {}
        if my_todo.get("daily_todo_status_cn"):
            lines.append(f"\n### 【六、本人近期日报待办兑现率】\n- {my_todo['daily_todo_status_cn']}")

    door_sum = str(mounted_ctx.get("door_opener_summary_cn") or "").strip()
    if door_sum:
        lines.append(f"\n### 【门面品 → 主力品跨 SKU 实盘转化矩阵】\n{door_sum}")

    gw_sh = mounted_ctx.get("gateway_outage_shield") or {}
    if gw_sh.get("active"):
        lines.append(
            "\n### 【🛡️ 收银台通道异常保护态（最高防误杀指令）】\n"
            f"- {gw_sh.get('note') or '检测到收银台通道异常'}\n"
            "- 凡处于上述受保护站点且站内已有发起结账（IC >= 2）但 0 实付的计划，一律锁定「保留观察并优先排障通道」，严禁催投手砍图！"
        )

    unpaid_rad = mounted_ctx.get("unpaid_three_bucket_radar") or {}
    rad_sites = unpaid_rad.get("sites") or []
    rad_ft = unpaid_rad.get("fleet_totals") or {}
    if rad_sites and (int(rad_ft.get("unpaid_cnt") or 0) > 0 or int(rad_ft.get("bucket1_address_drop_cnt") or 0) > 0):
        lines.append(
            "\n### 【收银台三桶未付丢单雷达（零隐私聚合）】\n"
            f"- 近 {int(unpaid_rad.get('lookback_days') or 7)} 天全盘：实付 {int(rad_ft.get('paid_cnt') or 0)} 笔 vs 未付 {int(rad_ft.get('unpaid_cnt') or 0)} 笔"
            f"（桶1填地址前流失 {int(rad_ft.get('bucket1_address_drop_cnt') or 0)} 人 / 桶2建单弃购 {int(rad_ft.get('bucket2_created_cnt') or 0)} 笔 / 桶3网关硬拒付 {int(rad_ft.get('bucket3_gateway_fail_cnt') or 0)} 笔）"
        )
        for rs in rad_sites[:5]:
            if int(rs.get("unpaid_cnt") or 0) <= 0 and int(rs.get("bucket1_address_drop_cnt") or 0) <= 0:
                continue
            ec_str = "、".join(f"{e.get('code')}×{e.get('cnt')}" for e in (rs.get("error_codes") or [])[:3])
            ec_part = f" · 报错码: {ec_str}" if ec_str else ""
            sh_tag = " [🛡️48h通道保护态]" if rs.get("shield_active") else ""
            lines.append(
                f"- {rs.get('site_display_name') or rs.get('site_id')}{sh_tag}：桶1地址流失 {int(rs.get('bucket1_address_drop_cnt') or 0)}/{int(rs.get('bucket1_checkout_cnt') or 0)}（{float(rs.get('bucket1_address_drop_rate_pct') or 0.0):.1f}%）"
                f" · 桶2建单弃购 {int(rs.get('bucket2_created_cnt') or 0)} 笔 · 桶3网关硬拒付 {int(rs.get('bucket3_gateway_fail_cnt') or 0)} 笔{ec_part}（{rs.get('diagnosis_cn') or ''}）"
            )

    if deg_rules:
        lines.append("\n### 【信号完备度与归因校准说明】")
        for dr in deg_rules:
            lines.append(f"- {scrub_reply_jargon(dr)}")

    return "\n".join(lines)


def _is_full_9sec_diagnosis_intent(preset_key: str | None, question: str) -> bool:
    if preset_key == "full_funnel_9sec_diagnosis":
        return True
    q = (question or "").strip()
    return any(k in q for k in ("9段", "九段", "全漏斗", "全面诊断", "完整诊断", "账户诊断"))


def _build_strategist_prompts(
    *,
    role: str,
    personal_mem_block: str,
    domain_rule_block: str,
    mounted_ctx: dict[str, Any],
    question: str,
    preset_key: str | None,
) -> tuple[str, str]:
    audience_desc = (
        "你面对的是【跨境多肽独立站投放主管/业务负责人】，他需要你像一线首席参谋一样穿透全局商业盈亏与结构症结。"
        if str(role or "").upper() == "ADMIN"
        else "你面对的是【一线实操跨境多肽投手】，他需要你精准指出数据背后的竞价与漏斗卡点，以及今天立刻能落地的排查/调优动作。"
    )
    be_roas = float(mounted_ctx.get("min_breakeven_roas") or 2.75)
    is_deep_full = _is_full_9sec_diagnosis_intent(preset_key, question)
    structure_guide = (
        "【输出结构规范 —— 5 段全盘穿透实战战报（高信息密度，严禁凑字数、严禁打分评级、严禁算命估算每周多出几单）】：\n"
        "- **### 一、活户盘面总览与 48h 保护清点**：汇总在投活户花费、首单实付成交（不含回购）、综合账面 ROAS（主管视角含成本档位与净回报），单独点出未满 `48h` 的合规达标新图避免误杀；\n"
        "- **### 二、全链路漏斗与 14 维客群纯度体检**：逐级拆解 `曝光 → 外链点击 → 进站 → 加购（多肽高客单参考线 >=4.5%）→ 发起结账 → 填卡/私域进线 → 首单实付（无分期直付参考线 40%~60%，仅计首单不含回购）`，结合旗舰 iPhone 占比与住宅宽带纯度，定位卡在「门面图不吸睛」、「进站货不对板」还是「收银台拒付/缺私域临门一脚」；\n"
        "- **### 三、在投系列与重点广告裁决表**：点出 CBO 预算虹吸异常，并用一张清晰 Markdown 表格对重点在投广告标明状态（`盈利主力` / `高意向待捞首单` / `48h观察保护` / `疲劳衰退` / `超标止损`）及精确到美金的调优指令；\n"
        "- **### 四、赢家异构防撞扩量与收银台协同路线**：给出 `00:15 UTC-8` 开关加仓清单、主力赢家的「同利益骨架 + 更换机位/载体/瓶盖配色」异构裂变处方，以及高填卡未付计划的私域跟进首单任务；\n"
        "- **### 五、历史死户遗珠提取与避坑归档（物理隔离区）**：仅对已封禁/停用旧户中的达标赢家提取可迁移卖点，绝不下达针对死户的操作指令。"
        if is_deep_full
        else (
            "【输出结构规范 —— 4 段极速实战顾问（先给结论与动作表，控制在 700 字左右，拒绝空话套话）】：\n"
            "- **### 一、核心定性裁决**：2–3 句话直接点破当前活户水位与最紧迫的止血/扩量方向；\n"
            "- **### 二、在投活户分级对照与动作表**：用标准 Markdown 表格列出当前可操作重点计划（含：计划简称 / 花费与单均成本 / 点击率与进站率 / 加购与填卡 / 首单实付单数与账面 ROAS / 今日明确动作与 UTC-8 执行时点）；\n"
            "- **### 三、关键漏斗断层与人群纯度归因**：仅针对真异常点（擦边高千展软风控、进站折损、低客单门面引错人群、填卡拒付待私域捞首单、CBO 老图抢预算），结合 14 维进站客群数据讲透根因与排查步骤；\n"
            "- **### 四、下一步改图/补单落地抓手**：需要补新或改款时，直接给出西林瓶/彩盖盒构图调整方向与可直接复制的合规文案骨架（严守零域名、零分期词）。"
        )
    )
    role_fin_guard = build_role_finance_guard(role)
    system_prompt = (
        f"你是拥有一线实战经验的跨境多肽独立站增长操盘参谋与全链路归因顾问。{audience_desc}\n\n"
        "【核心操盘裁决标尺（100% 对齐团队现行门面过审与双市场实盘 SOP）】：\n"
        "0. **全站单一真值、已停投防误指令、实时刷新与美西时区铁律**：每轮对话均已自动重查最新数据库（含刚上传的美西今日盘中 CSV 与最新站内订单），若与本会话前序历史消息中的旧时间戳/旧数字存在差异，一律以本轮最新简报为准！每条广告已按单条计划跨日去重汇总，并提供【系统裁决】、【真实已跑小时数】、【本国动态预警线】与【站内累计实测（进站/加购/结账/收银台）】。当像素回传 0 结账但站内实测已有结账时，必须以站内实测结账为准，严禁说成「0 结账」；关停/留观/加预算定性须与【系统裁决】一致（如认为某阈值可优化，仅可在文末单列一条【规则调优建议】）；**凡状态标为 `⏹️已关停(PAUSED)` 或裁决为 `⏹️ 已关停·留底复盘` 的计划已确认在 Meta 后台关闭，仅作复盘留底，严禁再对其下达「立即关停」指令！** 所有相对日期（「昨天 / 昨日 / 今日」）一律以【零、当前统一时钟与美西结算日锚点】中的**美西 `UTC-8` 结算日**为准：问「昨天的数据」优先引用【三B、美西昨日单日逐计划明细】；问「今天/盘中/刚刚上传的数据」直接引用【三C、美西今日盘中实时进度与逐计划明细】；所有财务金额保留两位小数。\n"
        "1. **动态预警线比例尺（锚定本国预警线，美区与波多黎各分池考核，成交仅统计首单实付不含回购）**：\n"
        "   - 单组 ABO 测新日预算建议：`0.5x–0.6x 预警线`；\n"
        "   - 早盘软风控秒砍与 48h 保护（花费达本国早盘线如美区 `$22` / 波多黎各 `$18`）：美区新图未满 `48 小时` 且外链点击率 `>= 0.8%`、进站率 `>= 75%` 时严禁因首日 0 首单乱关；唯独千展成本冲高至同户均值 `2.2 倍` 以上且点击率 `< 0.7%`（疑似擦边触发风控高价惩罚），果断提前关停换图；\n"
        "   - 中段留观与私域捞首单（花费达 `1.0x–1.5x 预警线`）：无加购、无填卡且无私域咨询果断关停；若已有合格高意向（单次高意向成本 `<= $35`、或去重填卡 `>= 2`、或私域进线）但线上 `0` 首单实付，严禁砍图！立即联动客服跟进该填卡客换卡或 Apple Pay 完成首单付款，观察缓冲放宽至 `1.5x–1.8x 预警线`；\n"
        f"   - 零单硬止损与大单保护（花费达 `2.0x 预警线`）：仍 `0` 首单实付且无明确私域跟进大单则无条件关停；若已出单笔 `$300+` 多盒整套大单且账面营收 ROAS 跑赢当前动态参考值 `{be_roas:.2f}`，即使表层单均成本略超均值预警线也属核心盈利主力，予以绿灯保护！\n"
        "2. **多肽门面过审与安全扩量纪律**：\n"
        "   - 核心打法为『`NAD100 / GHK50 / LIPOC` 合规门面瓶或无药名彩盖 10 支西林瓶盒实拍 + `HPLC >=99% Batch COA` 纯度背书』稳健过审，承接官网直购与 WhatsApp 私域整盒复购。美区直购链接卡千展 `$60+` 甚至 `$100+` 只要点击率高、频次 `< 2.8`、旗舰 iPhone 客群占比高且成本受控即属良性溢价；\n"
        "   - 严禁建议跨广告户硬搬原帖编号或建立窄小的 `1%–3% 相似受众（LAL）`！赢家扩量仅走两条安全路径：① 原组/CBO 在美区低谷（`00:15 UTC-8`）单日上调预算不超过 `20%`；② 锁死有效利益词元，更换【拍摄机位 + 前景载体 + 瓶盖排布配色】做异构防撞新图横向扩量。\n"
        "3. 数据中各投手的实付单均成本、未绑专属链接计划数、超标空烧数及近期日报待办兑现率均已完整提供，请直接引用，严禁推脱缺数据。\n\n"
        f"{structure_guide}\n\n"
        f"{GUARD_PLAIN_CHINESE_CN}\n\n"
        f"{role_fin_guard}\n\n"
        f"{GUARD_OPERABILITY_AND_48H_CN}\n\n"
        f"{GUARD_PEPTIDE_AD_COMPLIANCE_CN}\n\n"
        f"{GUARD_EPISTEMIC_HONESTY_CN}\n\n"
        + (domain_rule_block if str(role or "").upper() == "ADMIN" else personal_mem_block + "\n\n" + domain_rule_block)
    )
    clean_brief = _render_clean_chinese_executive_brief(scrub_pii_payload(mounted_ctx), role)
    user_prompt_body = (
        f"{clean_brief}\n\n"
        f"当前用户提问（{preset_key or '主动发问'}）：{question}"
    )
    return system_prompt, user_prompt_body


def _cache_file_path(settings: AppSettings) -> Path:
    return settings.data_dir / "pregenerated_review_cache.json"


def _compute_scope_fingerprint(con: sqlite3.Connection, role: str, user_id: str, site_ids: list[str]) -> str:
    ad_stat = con.execute("SELECT COUNT(*), COALESCE(MAX(rowid), 0), COALESCE(ROUND(SUM(spend_usd), 2), 0) FROM ad_insights_snapshots").fetchone()
    ord_stat = con.execute("SELECT COUNT(*), COALESCE(SUM(gross_paid_usd), 0) FROM unified_orders WHERE is_internal_test = 0").fetchone()
    mem_stat = con.execute("SELECT COUNT(*), COALESCE(MAX(updated_at), '') FROM buyer_memory_vault WHERE user_id = ? AND is_active = 1", (user_id,)).fetchone()
    rule_stat = con.execute("SELECT COUNT(*), COALESCE(MAX(updated_at), '') FROM domain_rule_memory").fetchone()
    basis_row = con.execute("SELECT config_value_json FROM system_hyperparams_and_dicts WHERE config_key = 'active_cogs_basis_key'").fetchone()
    acct_stat = con.execute(
        "SELECT ad_account_id, COALESCE(account_status, 'ACTIVE') FROM ad_accounts_ledger ORDER BY ad_account_id"
    ).fetchall()
    site_stat = con.execute(
        "SELECT site_id, COALESCE(site_status, 'ACTIVE') FROM sites ORDER BY site_id"
    ).fetchall()
    raw = json.dumps(
        [
            "v43_dual_5sec_clean_v1",
            role,
            user_id,
            sorted(site_ids),
            list(ad_stat or []),
            list(ord_stat or []),
            list(mem_stat or []),
            list(rule_stat or []),
            [list(r) for r in acct_stat],
            [list(r) for r in site_stat],
            basis_row[0] if basis_row else "",
        ],
        ensure_ascii=False,
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _load_pregen_bucket(settings: AppSettings, bucket_key: str, fingerprint: str) -> dict[str, Any] | None:
    p = _cache_file_path(settings)
    if not p.exists():
        return None
    try:
        all_cache = json.loads(p.read_text(encoding="utf-8"))
        entry = all_cache.get(bucket_key)
        if isinstance(entry, dict) and entry.get("fingerprint") == fingerprint:
            return entry
    except Exception:
        return None
    return None


def _save_pregen_bucket(settings: AppSettings, bucket_key: str, payload: dict[str, Any]) -> None:
    p = _cache_file_path(settings)
    with _PREWARM_LOCK:
        all_cache: dict[str, Any] = {}
        if p.exists():
            try:
                all_cache = json.loads(p.read_text(encoding="utf-8"))
                if not isinstance(all_cache, dict):
                    all_cache = {}
            except Exception:
                all_cache = {}
        # Keep cache compact (max 16 buckets)
        if len(all_cache) >= 16 and bucket_key not in all_cache:
            oldest_k = next(iter(all_cache))
            all_cache.pop(oldest_k, None)
        all_cache[bucket_key] = payload
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(all_cache, ensure_ascii=False, indent=2), encoding="utf-8")


def _build_dynamic_card_defs(role: str, mounted_ctx: dict[str, Any]) -> list[dict[str, str]]:
    m = mounted_ctx["summary_metrics"]
    us_cpm = m.get("us_market_cpm_usd") or 0.0
    cards = [dict(c) for c in get_presets_for_role(role)]
    for c in cards:
        if c["key"] == "full_funnel_9sec_diagnosis":
            c["badge_cn"] = f"ROAS {m.get('overall_roas', 0):.2f} · 6步漏斗"
        elif c["key"] == "us_high_cpm_diagnosis" and us_cpm > 0:
            c["badge_cn"] = f"美区均价 ${us_cpm:.1f}"
        elif c["key"] == "cross_site_roi_audit":
            c["badge_cn"] = f"${m['total_spend_usd']:.0f} 花费 / {m['paid_orders_cnt']} 单"
        elif c["key"] == "no_order_bottleneck":
            c["badge_cn"] = f"进站率 {m['click_to_visit_pct']}%"
        elif c["key"] == "today_switch_budget":
            c["badge_cn"] = "00:15 PT 必看"
    return cards


def prewarm_recommendations_sync(settings: AppSettings, user_ctx: dict[str, Any], days: int = 7) -> dict[str, Any]:
    """Use Non-Thinking Fast Model (`gpt-4.1` @ temp=0.2) in parallel to pre-generate instant answers for all top cards."""
    con = connect_db(settings.db_path)
    try:
        reg = DynamicRegistry(con)
        role = user_ctx["role"]
        uid = user_ctx["user_id"]
        eff_sites = [s["site_id"] for s in reg.list_sites(active_only=True)] if role == "ADMIN" else list(user_ctx["allowed_site_ids"])
        fp = _compute_scope_fingerprint(con, role, uid, eff_sites)
        bucket_key = f"{role}:{uid}:{days}"

        mounted = _assemble_mounted_context(reg, user_ctx=user_ctx, site_ids=eff_sites, days=days)
        personal_mem_block, _ = build_personal_memory_prompt_block(con, uid, limit=6)
        domain_rule_block = build_domain_rules_prompt_block(con, limit=8)
        cards = _build_dynamic_card_defs(role, mounted)
        router = LLMRouter(settings)
        llm_active = router.public_status()["active"]
    finally:
        con.close()

    def _gen_one(card: dict[str, str]) -> tuple[str, dict[str, Any]]:
        pkey = card["key"]
        q = card["prompt"]
        if llm_active:
            sys_p, usr_p = _build_strategist_prompts(
                role=role,
                personal_mem_block=personal_mem_block,
                domain_rule_block=domain_rule_block,
                mounted_ctx=mounted,
                question=q,
                preset_key=pkey,
            )
            fast_prompt = (
                f"{usr_p}\n\n"
                "请用非思考极速直答模式严格返回 JSON：\n"
                "{\n"
                '  "smart_label": "不超过14个字的动态数据标签标题",\n'
                '  "answer_md": "严格遵循 System Prompt 指定段落结构输出的完整深度 Markdown 结论（含对照表格）",\n'
                '  "action_checklist": ["具体执行动作1", "具体执行动作2", "具体执行动作3"],\n'
                '  "follow_up_questions": ["紧贴结论的追问1", "紧贴结论的追问2", "紧贴结论的追问3"]\n'
                "}"
            )
            ai_json = router.generate_fast_json(fast_prompt, system_prompt=sys_p)
            if ai_json and ai_json.get("answer_md"):
                acts = [
                    {"text": scrub_reply_jargon(str(x)), "done": False}
                    for x in (ai_json.get("action_checklist") or [])[:3]
                    if str(x).strip()
                ]
                fups = [scrub_reply_jargon(str(x)) for x in (ai_json.get("follow_up_questions") or [])[:3] if str(x).strip()]
                return pkey, {
                    "smart_label": scrub_reply_jargon(str(ai_json.get("smart_label") or card["label"]))[:20],
                    "answer_md": scrub_reply_jargon(str(ai_json["answer_md"]).strip()),
                    "action_checklist": acts,
                    "follow_up_questions": fups or _default_follow_up_questions(role, pkey, q, mounted),
                    "engine": router.public_status().get("fast_model") or "gpt-4.1",
                }
        # Deterministic instant fallback when no API key is configured
        con_fb = connect_db(settings.db_path)
        try:
            det = _deterministic_fallback_reply(DynamicRegistry(con_fb), user_ctx=user_ctx, question=q, preset_key=pkey, mounted_ctx=mounted)
        finally:
            con_fb.close()
        return pkey, {
            "smart_label": card["label"],
            "answer_md": det["answer_md"],
            "action_checklist": det["action_checklist"],
            "follow_up_questions": _default_follow_up_questions(role, pkey, q, mounted),
            "engine": "LOCAL_FAST",
        }

    answers_map: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=min(6, max(1, len(cards)))) as pool:
        for k, val in pool.map(_gen_one, cards):
            answers_map[k] = val

    saved_payload = {
        "fingerprint": fp,
        "generated_at": utc_now_iso(),
        "fast_model": router.public_status().get("fast_model") if llm_active else "LOCAL_FAST",
        "cards": [
            {
                **c,
                "smart_label": answers_map.get(c["key"], {}).get("smart_label") or c["label"],
                "pregenerated": True,
            }
            for c in cards
        ],
        "answers": answers_map,
    }
    _save_pregen_bucket(settings, bucket_key, saved_payload)
    return saved_payload


def trigger_prewarm_in_background(settings: AppSettings, user_ctx: dict[str, Any], days: int = 7) -> bool:
    bucket_key = f"{user_ctx['role']}:{user_ctx['user_id']}:{days}"
    with _PREWARM_LOCK:
        if bucket_key in _PREWARM_INFLIGHT:
            return False
        _PREWARM_INFLIGHT.add(bucket_key)

    def _worker() -> None:
        try:
            prewarm_recommendations_sync(settings, dict(user_ctx), days=days)
        except Exception:
            pass
        finally:
            with _PREWARM_LOCK:
                _PREWARM_INFLIGHT.discard(bucket_key)

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    return True


def get_smart_recommendations(settings: AppSettings, con: sqlite3.Connection, user_ctx: dict[str, Any], days: int = 7) -> dict[str, Any]:
    """Return top smart recommendation cards; if non-thinking cache is warm, mark `pregenerated: True` for `<50ms` instant click!"""
    reg = DynamicRegistry(con)
    role = user_ctx["role"]
    uid = user_ctx["user_id"]
    eff_sites = [s["site_id"] for s in reg.list_sites(active_only=True)] if role == "ADMIN" else list(user_ctx["allowed_site_ids"])
    fp = _compute_scope_fingerprint(con, role, uid, eff_sites)
    bucket_key = f"{role}:{uid}:{days}"

    cached = _load_pregen_bucket(settings, bucket_key, fp)
    if cached:
        return {
            "ok": True,
            "pregenerated_ready": True,
            "warming_in_progress": False,
            "fast_model": cached.get("fast_model") or "gpt-4.1",
            "generated_at": cached.get("generated_at"),
            "cards": cached["cards"],
        }

    mounted = _assemble_mounted_context(reg, user_ctx=user_ctx, site_ids=eff_sites, days=days)
    cards = _build_dynamic_card_defs(role, mounted)
    router = LLMRouter(settings)
    warming = False
    if router.public_status()["active"]:
        trigger_prewarm_in_background(settings, user_ctx, days=days)
        warming = True
    return {
        "ok": True,
        "pregenerated_ready": False,
        "warming_in_progress": warming,
        "fast_model": router.public_status().get("fast_model") or "gpt-4.1",
        "generated_at": None,
        "cards": [{**c, "smart_label": c["label"], "pregenerated": False} for c in cards],
    }


def _build_9sec_deterministic_diagnosis(mounted_ctx: dict[str, Any], role: str) -> str:
    """Deterministic 5-Section Full-Funnel Battle Report (zero opaque scores, zero LAL/naming bloat, peptide first-order benchmarks)."""
    m = mounted_ctx.get("summary_metrics") or {}
    ads = mounted_ctx.get("cited_ads") or []
    fn = mounted_ctx.get("six_step_funnel") or {}
    vis = mounted_ctx.get("cited_visitors") or {}
    be_cpa = float(mounted_ctx.get("breakeven_cpa_usd") or 110.0)
    be_roas = float(mounted_ctx.get("min_breakeven_roas") or 2.75)
    ref_aov = float(mounted_ctx.get("reference_aov_usd") or 295.0)
    ladder = mounted_ctx.get("dynamic_cpa_ladder") or build_dynamic_target_cpa_ladder(be_cpa)
    cannibals = mounted_ctx.get("cbo_fatigue_cannibals") or []
    winners = mounted_ctx.get("proven_winner_assets") or []
    is_admin = str(role or "").upper() == "ADMIN"

    live_ads = [a for a in ads if a.get("is_operable", True)]
    dead_ads = [a for a in ads if not a.get("is_operable", True)]
    camps = sorted({a.get("campaign_name") or "-" for a in live_ads})
    adsets = sorted({a.get("adset_name") or a.get("campaign_name") or "-" for a in live_ads})
    init_ads = [a for a in live_ads if a.get("diag_grade_cn") == "🕒 初始" or (a.get("hours_elapsed") is not None and float(a.get("hours_elapsed") or 0) < 48)]
    fatigued_ads = [a for a in live_ads if a.get("diag_grade_cn") == "⚠️ 疲劳"]
    low_eff_ads = [a for a in live_ads if a.get("diag_grade_cn") == "❌ 低效"]
    watch_ads = [a for a in live_ads if a.get("diag_grade_cn") == "⚠️ 观察"]
    win_ads = [a for a in live_ads if a.get("diag_grade_cn") == "🏆 胜出"]

    tot_sp = float(m.get("total_spend_usd") or 0.0)
    tot_pur = int(m.get("effective_purchases_cnt") or m.get("paid_orders_cnt") or 0)
    roas = float(m.get("overall_roas") or 0.0)

    ad_tbl = [
        "| 广告名称 | 结构 | 窗口花费 | 频次 | 点击率 | 进站率 | 加购 | 填卡 | 首单实付 | 单均成本 | 账面 ROAS | 系统状态 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for a in (live_ads or ads)[:12]:
        acpa = f"${a['effective_cpa_usd']:.2f}" if a.get("effective_cpa_usd") is not None else "-"
        vis_s = f"{a['click_to_visit_pct']}%" if a.get("click_to_visit_pct") is not None else "-"
        ad_tbl.append(
            f"| {a.get('ad_name')} | {a.get('budget_type', 'ABO')} | ${a.get('spend_usd', 0):.2f} | {a.get('frequency', 0):.2f} | "
            f"{a.get('ctr_pct', 0):.2f}% | {vis_s} | {a.get('adds_to_cart', 0)} | {a.get('adds_of_payment_info', 0)} | "
            f"{a.get('effective_purchases', 0)} | {acpa} | {float(a.get('effective_roas') or 0):.2f} | {a.get('diag_grade_cn')} |"
        )

    p2p_pct = fn.get("payment_to_purchase_pct")
    atc_pct = float(fn.get("click_to_atc_pct") or 0.0)
    bottleneck_cn = (
        f"主要瓶颈集中在 **「填卡到首单线上直付」**（填卡→首单直付率仅 `{p2p_pct:.1f}%`，低于多肽无分期直付参考线 `40%~60%`，仅计首单不含回购）。"
        f"针对 `${ref_aov:.0f}` 高客单套装，请优先排查信用卡通道 3DS 拒付并联动客服私域跟进填卡客完成首单直付。"
        if (p2p_pct is not None and p2p_pct < 40.0)
        else (
            f"主要阻力在 **「点击进站到加购」**（点击→加购率 `{atc_pct:.2f}%`，低于多肽高客单参考线 `>=4.5%`），"
            "建议核查门面图是否引来错位泛流量，并强化首屏 10 支装阶梯报价与 HPLC >=99% COA 纯度背书。"
            if atc_pct < 4.5
            else "当前全链路首单漏斗转化比例处于多肽直付健康区间，核心抓手是淘汰疲劳低效计划并向主力赢家做异构扩量。"
        )
    )

    finding_red = (
        cannibals[0]["action_cn"]
        if cannibals
        else (
            f"低效失血计划待清理：共 {len(low_eff_ads)} 条在投广告超动态止损线未达标（窗口消耗 `${sum(a['spend_usd'] for a in low_eff_ads):.2f}`），拉低整体账面 ROAS。"
            if low_eff_ads
            else "当前在投活户无严重超标失血广告，消耗纪律健康。"
        )
    )
    finding_yellow = (
        f"高意向待捞首单：{watch_ads[0]['ad_name']} 已产生 {watch_ads[0].get('adds_to_cart', 0)} 次加购、{watch_ads[0].get('adds_of_payment_info', 0)} 次填卡但首单仅成交 {watch_ads[0].get('effective_purchases', 0)} 单，请保留观察并联动客服跟进首单落单。"
        if watch_ads
        else bottleneck_cn
    )
    if win_ads:
        _w0 = win_ads[0]
        _w_cpa = _w0.get("effective_cpa_usd")
        _w_roas = _w0.get("effective_roas")
        _w_cpa_s = f"`${float(_w_cpa):.2f}`" if _w_cpa is not None else "待核算"
        _w_roas_s = f"`{float(_w_roas):.2f}`" if _w_roas is not None else "待核算"
        finding_green = (
            f"盈利主力模型清晰：{_w0['ad_name']} 首单单均 {_w_cpa_s}（优于预警线 `${be_cpa:.2f}`，账面 ROAS {_w_roas_s}），可按 `00:15 UTC-8` 单日不超 `+20%` 稳步加仓。"
        )
    else:
        finding_green = f"已按本国预警线 `${be_cpa:.2f}` 锁定测款标尺（单组 ABO 建议 `${ladder['abo_daily_test_rec_usd']:.0f}/天`）。"

    scale_cn = (
        f"库内已验证赢家（如 {winners[0]['site_name']} · `{winners[0]['creative_code']}`）：扩量严禁跨户搬原帖或建窄小 LAL，统一走 ① `00:15 UTC-8` 单日加仓 `<=20%`；② 锁死核心卖点骨架、更换【机位 + 前景载体 + 彩盖排布】做异构防撞新图。"
        if winners
        else f"新图统一在独立 ABO（日预算 `${ladder['abo_daily_test_rec_usd']:.0f}`）跑满 48 小时且满足点击率 `>=0.8%`、进站率 `>=75%` 保护条件，达标后再做异构防撞扩量。"
    )
    bench_lbl = f"动态参考打平 ROAS：`{be_roas:.2f}`，预警线：`${be_cpa:.2f}`" if is_admin else f"预警线：`${be_cpa:.2f}`，大单保护参考 ROAS：`{be_roas:.2f}`"
    dead_sec = (
        "### 五、历史死户遗珠提取与避坑归档（物理隔离区）\n"
        + "\n".join(
            f"- 历史停用/封禁户记录 `{da['ad_name']}`（花费 `${da['spend_usd']:.2f}` / 首单 `{da['effective_purchases']}` 单）：严禁操作原户，仅保留为{'正向卖点换皮重拍参考' if da['effective_purchases'] >= 2 else '避坑复盘存档'}。"
            for da in dead_ads[:5]
        )
        if dead_ads
        else "### 五、历史死户遗珠提取与避坑归档（物理隔离区）\n- 当前统计窗口内无封禁/停用历史账户记录，所有分析均聚焦当前在投活户。"
    )

    return "\n\n".join(
        [
            (
                "### 一、活户盘面总览与 48h 保护清点\n"
                f"- 在投活户范围：{len(camps)} 个系列 / {len(adsets)} 个广告组 / {len(live_ads)} 条去重广告（窗口：{mounted_ctx.get('window_pt')} · 仅统计首单实付，不含回购）\n"
                f"- 窗口总花费：`${tot_sp:.2f}` | 首单实付：`{tot_pur}` 单 | 综合账面 ROAS：`{roas:.2f}`（{bench_lbl}） | 平均千展：`${m.get('overall_cpm_usd', 0):.2f}` | 外链点击率：`{m.get('overall_ctr_pct', 0):.2f}%`\n"
                + (
                    f"- 48h 保护清点：{', '.join(x['ad_name'] for x in init_ads[:4])} 尚在 48 小时保护/冷启动窗内（点击与进站达标且未触发 `>=2.2x` 千展软风控惩罚），严禁因首日 0 单误杀。\n"
                    if init_ads
                    else "- 48h 保护清点：主要在投计划均已跑出基础采样窗。\n"
                )
                + f"- 🔴 {finding_red}\n- 🟡 {finding_yellow}\n- 🟢 {finding_green}"
            ),
            (
                "### 二、全链路漏斗与 14 维客群纯度体检\n"
                f"- 展示 `{fn.get('impressions', 0)}` → 链接点击 `{fn.get('link_clicks', 0)}`（CTR `{fn.get('link_ctr_pct', 0):.2f}%`）→ 落地页浏览 `{fn.get('landing_page_views', 0)}` → 加购 `{fn.get('adds_to_cart', 0)}`（点击→加购 `{atc_pct:.2f}%`，参考线 `>=4.5%`）→ 发起结账 `{fn.get('checkouts_initiated', 0)}` → 填卡 `{fn.get('adds_of_payment_info', 0)}` → 首单实付 `{fn.get('purchases_final', 0)}` 单"
                + (f"（填卡→首单直付 `{p2p_pct:.1f}%`，无分期直付参考线 `40%~60%`）\n" if p2p_pct is not None else "\n")
                + (f"- 14 维客群纯度：{vis.get('note_cn')}\n" if vis.get("note_cn") else "")
                + f"- **卡点定性**：{bottleneck_cn}"
            ),
            "### 三、在投系列与重点广告裁决表\n"
            + (f"- 🚨 **CBO 疲劳虹吸报警**：{cannibals[0]['action_cn']}\n\n" if cannibals else "")
            + "\n".join(ad_tbl),
            (
                "### 四、赢家异构防撞扩量与收银台协同路线\n"
                f"- **00:15 UTC-8 止损与留观**：关停 `⚠️ 疲劳` 与超 `${ladder['tier3_20x_hard_stop_usd']:.0f}` 零首单的 `❌ 低效` 广告；对高填卡未付的 `⚠️ 观察` 计划立刻联动客服跟进首单直付（换卡/Apple Pay）。\n"
                f"- **异构防撞扩量**：{scale_cn}"
            ),
            dead_sec,
        ]
    )


def _deterministic_fallback_reply(
    reg: DynamicRegistry,
    *,
    user_ctx: dict[str, Any],
    question: str,
    preset_key: str | None,
    mounted_ctx: dict[str, Any],
) -> dict[str, Any]:
    con = reg.con
    role = user_ctx["role"]
    uid = user_ctx["user_id"]
    ads = mounted_ctx["cited_ads"]
    orders = mounted_ctx["cited_orders"]
    vis = mounted_ctx["cited_visitors"]
    m = mounted_ctx["summary_metrics"]
    be_cpa = float(mounted_ctx["breakeven_cpa_usd"])
    personal_mems = list_personal_memories(con, uid, active_only=True, limit=6)
    domain_rules = list_domain_rules(con)

    burning_ads = [a for a in ads if not a.get("is_delivery_stopped") and a["spend_usd"] >= 22.0 and a.get("attributed_checkouts_7d", 0) == 0 and a["fb_purchases"] == 0]
    winning_ads = [a for a in ads if a.get("attributed_paid_orders_7d", 0) > 0 or a["fb_purchases"] > 0]

    mem_hint = ""
    if personal_mems and role != "ADMIN":
        m0 = personal_mems[0]
        mem_hint = f"结合你的历史实操习惯 **【{m0['slot_label_cn']} · {m0['title_cn']}】**（{m0['content_cn']}）："

    inline_cites: list[dict[str, str]] = []
    checklist: list[dict[str, Any]] = []
    memory_proposal: dict[str, Any] | None = None
    rule_proposal: dict[str, Any] | None = None

    if role == "ADMIN":
        if _should_attach_rule_proposal(preset_key, question):
            proposals = [r for r in domain_rules if r["status"] == "PROPOSED"]
            if not proposals:
                mine_domain_rule_proposals(reg)
                domain_rules = list_domain_rules(con)
                proposals = [r for r in domain_rules if r["status"] == "PROPOSED"]
            if proposals:
                p0 = proposals[0]
                rule_proposal = {
                    "rule_id": p0["rule_id"],
                    "rule_code": p0["rule_code"],
                    "title_cn": p0["title_cn"],
                    "rule_text_cn": p0["rule_text_cn"],
                    "target_table": p0.get("proposal_target_table"),
                    "target_key": p0.get("proposal_target_key"),
                    "old_value": p0.get("proposal_old_value"),
                    "new_value": p0.get("proposal_new_value"),
                    "empirical_n": p0.get("empirical_n", 12),
                }

        roi_info = mounted_ctx.get("dual_roi_ledger") or {}
        top_skus = mounted_ctx.get("top_sku_demand") or []
        sku_str = "、".join(f"{s['sku_code']}({s['composite_score']}分)" for s in top_skus[:3]) or "RT40、TR30"

        if _is_full_9sec_diagnosis_intent(preset_key, question):
            answer_md = _build_9sec_deterministic_diagnosis(mounted_ctx, role)
        elif preset_key == "us_high_cpm_diagnosis" or "cpm" in question.lower():
            us_ads = [a for a in ads if str(a.get("country_code") or "US").upper() == "US"]
            tbl = ["| 站点 / 素材 | CPM | CTR | CPC | 14维旗舰机型 | 近7天实付 | 定性裁决 |", "|---|---|---|---|---|---|---|"]
            for ua in us_ads[:6]:
                verdict = "良性高净值溢价（稳住扩量）" if ua.get("attributed_paid_orders_7d", 0) > 0 or ua["ctr_pct"] >= 3.0 else "低效虚高（00:15 PT 止损/改图）"
                fl_str = f"{ua['visitor_flagship_ios_pct']}%" if ua.get("visitor_flagship_ios_pct") is not None else "-"
                tbl.append(
                    f"| {ua['site_name']} · `{ua.get('global_cr_id') or ua['ad_name']}` | `${ua['cpm_usd']}` | `{ua['ctr_pct']}%` | `${ua['cpc_usd']}` | `{fl_str}` | `{ua.get('attributed_paid_orders_7d',0)}` 单 | {verdict} |"
                )
            answer_md = (
                f"**一、核心定性裁决**：美国站当前平均 CPM `${m.get('us_market_cpm_usd', 0):.2f}` 属于**两极分化结构**——主力链接卡片锁定『>=99% COA + 10支装官网直购』卖点，"
                f"【业务工作假设】端到端实盘呈现出切入高消费直购客群的特征，高 CPM 被 `{m.get('us_market_ctr_pct', 0):.2f}%` 的高点击率摊薄为合理 CPC（`${m.get('us_market_cpc_usd', 0):.2f}`）且持续出单，**绝不能因嫌 CPM 高而误砍主力**；真正亏钱的是低 CTR 单图贴。\n\n"
                + "\n".join(tbl)
                + f"\n\n**四、立即执行边界**：预警线 `${be_cpa:.0f}` 内且 CTR `>=2.8%` 的高 CPM 链接卡稳步加预算 `+20%`；CPM `>$50` 但 CTR `<1.5%` 且 `0` 结账的计划在美西 `00:15 PT` 立即关停。"
            )
        elif preset_key == "buyer_shortcoming_compare":
            exec_rows = mounted_ctx.get("team_buyer_execution") or _query_team_buyer_execution(reg, pt_date_range(7)[0])
            lines = ["**全队投手横向短板与日报待办兑现率对比：**"]
            for br in exec_rows[:8]:
                cpa_b = f"${br['实付单均成本美元']}" if isinstance(br["实付单均成本美元"], (int, float)) else "暂无实付"
                ub_cnt = int(br["未绑定专属素材链接计划数"] or 0)
                flag = f"⚠️ 有 {ub_cnt} 条未绑定专属链接计划" if ub_cnt > 0 else "追踪链接齐全"
                lines.append(
                    f"- **{br['投手姓名']}**（负责：{br['负责站点']}）：累计花费 `${br['累计广告花费美元']:.1f}`，实付 `{br['实际付款单数']}` 单（单均 `{cpa_b}`），"
                    f"近期日报待办兑现率 **{br['日报待办兑现率']}**，{flag}。"
                )
            answer_md = "\n".join(lines) + "\n\n**今日站会督办抓手**：优先督促存在未绑定专属链接计划与待办兑现率偏低的投手在今日美西 00:15 前完成链接补绑与超标计划关停。"
        elif preset_key == "domain_rule_tuning" and rule_proposal:
            answer_md = (
                f"经交叉比对全盘已挂载的 `{m['ads_count']}` 条实盘计划与业务规律池，发现可立即反哺底层引擎的参数偏差：\n"
                f"1. **核心发现**：{rule_proposal['rule_text_cn']}（支撑样本 `N={rule_proposal['empirical_n']}`）。\n"
                f"2. **建议调整**：将 `{rule_proposal['target_table']}.{rule_proposal['target_key']}` 由 `{rule_proposal['old_value']}` 微调为 `{rule_proposal['new_value']}`。\n"
                f"3. 点击下方提案卡【采纳并同步更新底层阈值】即可原子生效，且支持随时一键回滚。"
            )
        else:
            answer_md = (
                f"**全盘联合复盘结论（{mounted_ctx['window_pt']} PT）**：\n"
                f"1. **经营全貌**：挂载范围内累计花费 `${m['total_spend_usd']:.2f}`，站内与私域实付 `{m['paid_orders_cnt']}` 单（实收 `${m['paid_revenue_usd']:.2f}`），"
                f"全盘真实净 ROI `{roi_info.get('true_global_roi') or '计算中'}`，平均点击进站率 `{m['click_to_visit_pct']}%`。\n"
                f"2. **问题计划与放量主力**：发现 `{len(burning_ads)}` 条超标零结账计划需在美西 `00:15 PT` 督促关停；`{len(winning_ads)}` 条已出单计划可结合三源选品推荐款（**{sku_str}**）推进跨站改款。\n"
                f"3. **人群体检**：{vis.get('note_cn') or '访客画像持续采集中'}。"
            )
        checklist = [
            {"text": f"美西 00:15 PT 督促清理 {len(burning_ads)} 条超标零结账计划并核查未绑定链接广告", "done": False},
            {"text": f"围绕高需求高利热销品（{sku_str}）派发跨站异构改款单", "done": False},
            {"text": "核对美区高 CPM 计划的 14 维旗舰机型占比与实际付款 CPA，保护出单主力不被误关", "done": False},
        ]
    else:
        top_burn = burning_ads[0] if burning_ads else None
        top_win = winning_ads[0] if winning_ads else None
        if top_burn:
            inline_cites.append({"ref_id": str(top_burn["ad_id"]), "label": f"依据：广告#{top_burn['ad_name']} · 花费${top_burn['spend_usd']:.2f}/0结账"})
        if top_win:
            inline_cites.append({"ref_id": str(top_win["ad_id"]), "label": f"依据：主力#{top_win['ad_name']} · 花费${top_win['spend_usd']:.2f}"})
        if personal_mems:
            inline_cites.append({"ref_id": f"MEM_{personal_mems[0]['mem_id']}", "label": f"依据：历史实操习惯·{personal_mems[0]['title_cn']}"})

        if _is_full_9sec_diagnosis_intent(preset_key, question):
            answer_md = (f"{mem_hint}\n\n" if mem_hint else "") + _build_9sec_deterministic_diagnosis(mounted_ctx, role)
        elif preset_key == "today_switch_budget":
            lines = [f"{mem_hint}对照目标国参考预警线 `${be_cpa:.0f}`，今天美西 `00:15–01:00 PT` 黄金窗建议动作如下："]
            if top_win:
                lines.append(f"① **稳步加预算 +20%**：主力广告 `{top_win['ad_name']}`（花费 `${top_win['spend_usd']:.2f}`，点击进站率 `{top_win['click_to_visit_pct']}%`）已跑通出单，可稳步扩量（严守站点日预算上限）。")
            if top_burn:
                lines.append(f"② **立即关停止损**：广告 `{top_burn['ad_name']}` 已花费 `${top_burn['spend_usd']:.2f}` 但 0 发起结账，建议立刻关停止血。")
            lines.append("③ **新测图排期提醒**：今天新建测试组统一排期在美西 `04:00 PT`（北京 `20:00` 冬 / `19:00` 夏）启动，避开美区深夜低质流量。")
            answer_md = "\n".join(lines)
        elif preset_key == "visitor_quality_check":
            answer_md = (
                f"{mem_hint}已调取挂载范围内的 14 维进站访客画像：**{vis.get('note_cn')}**。\n"
                + (
                    "当前高端旗舰机型与真实住宅网络占比健康，若尚未出单多半是落地页价格/质检展示不够清晰，建议保留观察并优化文案直购信号。"
                    if vis["flagship_device_pct"] >= 55.0
                    else "当前高端机型占比偏低或样本不足，请核查广告版位是否仅勾了移动端，并避免在文案中使用吸引低意向散客的夸张低价词。"
                )
            )
        else:
            burn_seg = (
                f"重点卡点在 `{top_burn['ad_name']}`（花费 `${top_burn['spend_usd']:.2f}`、点击 `{top_burn['link_clicks']}` 次、点击进站率 `{top_burn['click_to_visit_pct']}%`、0 发起结账），说明图文噱头与落地页承接脱节，建议立即关停。"
                if top_burn
                else f"当前挂载范围共花费 `${m['total_spend_usd']:.2f}`、点击进站率 `{m['click_to_visit_pct']}%`、实际付款 `{m['paid_orders_cnt']}` 单，暂未出现严重空烧失血项。"
            )
            win_seg = (
                f"表现最好的素材是 `{top_win['ad_name']}`（已验证出单），建议继续沿用「多瓶实拍 + >=99% COA 质检 + 美仓直达」直购句式裂变新图。"
                if top_win
                else "建议优先去【素材解析与改优】打磨 2 套带透明阶梯价与质检背书的直购链接卡片图。"
            )
            answer_md = f"{mem_hint}\n1. **实盘核心诊断**：{burn_seg}\n2. **可复制的赢面**：{win_seg}\n3. **访客质量核验**：{vis.get('note_cn') or '持续积累样本中'}。"

        checklist = [
            {"text": f"美西 00:15 UTC-8 关停异常计划 {top_burn['ad_name']}" if top_burn else "美西 00:15 UTC-8 检查在跑计划单均成本并稳步维护主力预算", "done": False},
            {"text": "新测图排期在美西 04:00 UTC-8 启动，避免深夜低质流量空烧", "done": False},
            {"text": "复查名下未绑定追踪码计划并及时完成链接归位", "done": False},
        ]
        memory_proposal = {
            "memory_slot": "HABIT_PITFALL" if top_burn else "STRENGTH_ZONE",
            "title_cn": f"复盘沉淀：{'规避高点击零结账噱头文案' if top_burn else '锁定实拍直购舒适区'}",
            "content_cn": (
                f"针对 {top_burn['ad_name']} 花费 ${top_burn['spend_usd']:.1f} 零结账教训：改用透明规格 + >=99% COA 实拍直购文案，超标不拖延立即关停。"
                if top_burn
                else f"在 {mounted_ctx['window_pt']} 实盘中，直购链接卡片与透明质检背书保持了 {m['click_to_visit_pct']}% 的点击进站率，继续沿用该高胜率结构。"
            ),
            "confidence": 0.90,
        }

    return {
        "answer_md": answer_md,
        "inline_cites": inline_cites,
        "action_checklist": checklist,
        "memory_proposal": memory_proposal,
        "rule_proposal": rule_proposal,
    }


def _synthesize_grounded_reply(
    settings: AppSettings,
    reg: DynamicRegistry,
    *,
    user_ctx: dict[str, Any],
    question: str,
    preset_key: str | None,
    mounted_ctx: dict[str, Any],
    history_messages: list[dict[str, Any]],
    mode: str = "deep",
    pregenerated_hit: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble System Prompt with Double-Helix local memories + grounded SQL data, serve `<50ms` pregenerated cache or call LLM."""
    con = reg.con
    role = user_ctx["role"]
    uid = user_ctx["user_id"]

    personal_mem_block, injected_mem_ids = build_personal_memory_prompt_block(con, uid, limit=6)
    domain_rule_block = build_domain_rules_prompt_block(con, limit=8)

    system_prompt, user_prompt_body = _build_strategist_prompts(
        role=role,
        personal_mem_block=personal_mem_block,
        domain_rule_block=domain_rule_block,
        mounted_ctx=mounted_ctx,
        question=question,
        preset_key=preset_key,
    )
    hist_txt = "\n".join(
        f"[{h.get('sender_role')}]: {str(h.get('content_md') or '')[:600]}"
        for h in (history_messages or [])[-6:]
    )
    if hist_txt:
        user_prompt_body = f"本会话前序对话上下文:\n{hist_txt}\n\n{user_prompt_body}"
    full_prompt_snapshot = f"{system_prompt}\n---\n{user_prompt_body}"

    base_det = _deterministic_fallback_reply(
        reg,
        user_ctx=user_ctx,
        question=question,
        preset_key=preset_key,
        mounted_ctx=mounted_ctx,
    )
    answer_md = base_det["answer_md"]
    checklist = base_det["action_checklist"]
    follow_ups = _default_follow_up_questions(role, preset_key, question, mounted_ctx)

    if pregenerated_hit and pregenerated_hit.get("answer_md"):
        answer_md = pregenerated_hit["answer_md"]
        if pregenerated_hit.get("action_checklist"):
            checklist = pregenerated_hit["action_checklist"]
        if pregenerated_hit.get("follow_up_questions"):
            follow_ups = pregenerated_hit["follow_up_questions"]
    else:
        router = LLMRouter(settings)
        if router.public_status()["active"]:
            if str(mode).lower() == "fast":
                fast_out = router.generate_fast_json(
                    f"{user_prompt_body}\n\n请返回 JSON: {{\"answer_md\": \"...\", \"action_checklist\": [\"...\"], \"follow_up_questions\": [\"...\"]}}",
                    system_prompt=system_prompt,
                )
                if fast_out and fast_out.get("answer_md"):
                    answer_md = str(fast_out["answer_md"]).strip()
                    if fast_out.get("action_checklist"):
                        checklist = [{"text": str(x), "done": False} for x in fast_out["action_checklist"][:3] if str(x).strip()]
                    if fast_out.get("follow_up_questions"):
                        follow_ups = [str(x) for x in fast_out["follow_up_questions"][:3] if str(x).strip()]
            else:
                ai_txt = router.generate_text(user_prompt_body, system_prompt=system_prompt, use_pro=True, reasoning_effort=None)
                if ai_txt and len(ai_txt.strip()) >= 20:
                    answer_md = ai_txt.strip()

    answer_md = scrub_reply_jargon(answer_md)
    checklist = [{"text": scrub_reply_jargon(str(c.get("text") or "")), "done": bool(c.get("done"))} for c in checklist]
    ads = mounted_ctx["cited_ads"]
    orders = mounted_ctx["cited_orders"]
    vis = mounted_ctx["cited_visitors"]
    m = mounted_ctx["summary_metrics"]
    be_cpa = float(mounted_ctx["breakeven_cpa_usd"])

    evidence = make_evidence_trace(
        summary_reason_cn=(
            f"复盘挂载范围：{mounted_ctx['capsule_label']}；共联表穿透 {len(ads)} 条广告明细、对应素材文案、14维访客画像与 {len(orders)} 条订单记录"
            + (f"及 {len(injected_mem_ids)} 条个人长期习惯记录。" if injected_mem_ids else "及团队操盘铁律本。")
        ),
        formula_breakdown=[
            {"label": "挂载花费合计", "raw_value": f"${m['total_spend_usd']:.2f}", "weight": 1.0, "contribution": m["total_spend_usd"]},
            {"label": "美区平均 CPM / CTR", "raw_value": f"${m.get('us_market_cpm_usd', 0):.2f} / {m.get('us_market_ctr_pct', 0):.2f}%", "weight": 1.0, "contribution": m.get("us_market_cpm_usd", 0)},
            {"label": "点击进站率", "raw_value": f"{m['click_to_visit_pct']}%", "weight": 1.0, "contribution": m["click_to_visit_pct"]},
            {"label": "实际付款单数", "raw_value": f"{m['paid_orders_cnt']} 单", "weight": 1.0, "contribution": m["paid_orders_cnt"]},
        ],
        cited_ads=ads[:12],
        cited_orders=orders[:12],
        cited_visitors=vis,
        cited_benchmarks=[
            {"label": "已注入个人习惯记录", "value": f"共 {len(injected_mem_ids)} 条" if injected_mem_ids else "无"},
            {"label": "参考预警线", "value": f"${be_cpa:.2f} / 单"},
        ],
        viewer_role=role,
    )
    evidence["inline_citations"] = base_det["inline_cites"]
    evidence["follow_up_questions"] = follow_ups
    evidence["served_from_pregen_cache"] = bool(pregenerated_hit)

    return {
        "answer_md": answer_md,
        "evidence_trace": evidence,
        "action_checklist": checklist,
        "memory_proposal": base_det["memory_proposal"],
        "rule_proposal": base_det["rule_proposal"],
        "injected_memory_ids": injected_mem_ids,
        "prompt_snapshot_text": full_prompt_snapshot,
    }


def _auto_commit_review_memory(con: sqlite3.Connection, user_ctx: dict[str, Any], reply: dict[str, Any]) -> None:
    """Automatically archive distilled personal memory during review turn so zero manual save clicks are required."""
    mp = reply.get("memory_proposal")
    if user_ctx.get("role") == "BUYER" and isinstance(mp, dict) and mp.get("title_cn") and mp.get("content_cn"):
        saved = upsert_auto_memory_dedup(
            con,
            user_id=user_ctx["user_id"],
            memory_slot=str(mp.get("memory_slot") or "STRENGTH_ZONE"),
            title_cn=str(mp["title_cn"]),
            content_cn=str(mp["content_cn"]),
            source_type="AUTO_REVIEW",
            source_ref_id=f"AUTO_REV_{str(mp.get('memory_slot') or 'STRENGTH_ZONE').upper()}",
            confidence=float(mp.get("confidence", 0.89)),
        )
        reply["memory_proposal"] = {
            **mp,
            "auto_saved": True,
            "mem_id": saved["mem_id"],
            "slot_label_cn": saved["slot_label_cn"],
        }


def _persist_new_session(
    con: sqlite3.Connection,
    *,
    user_ctx: dict[str, Any],
    title_cn: str,
    scope_obj: dict[str, Any],
    mounted: dict[str, Any],
    preset_key: str | None,
    q_text: str,
    reply: dict[str, Any],
) -> dict[str, Any]:
    _auto_commit_review_memory(con, user_ctx, reply)
    session_id = f"REV_{uuid.uuid4().hex[:10]}"
    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO ai_review_sessions (
            session_id, user_id, role, title_cn, scope_json, mounted_context_json,
            injected_memory_ids_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session_id,
            user_ctx["user_id"],
            user_ctx["role"],
            title_cn,
            json.dumps(scope_obj, ensure_ascii=False),
            json.dumps(mounted, ensure_ascii=False),
            json.dumps(reply["injected_memory_ids"], ensure_ascii=False),
            now,
            now,
        ),
    )
    con.execute(
        "INSERT INTO ai_review_messages (session_id, sender_role, preset_key, content_md, evidence_trace_json, action_checklist_json, created_at) VALUES (?, 'USER', ?, ?, '{}', '[]', ?)",
        (session_id, preset_key, q_text, now),
    )
    con.execute(
        """
        INSERT INTO ai_review_messages (
            session_id, sender_role, preset_key, content_md, evidence_trace_json, action_checklist_json,
            memory_proposal_json, rule_proposal_json, prompt_snapshot_text, created_at
        ) VALUES (?, 'ASSISTANT', ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session_id,
            preset_key,
            reply["answer_md"],
            json.dumps(reply["evidence_trace"], ensure_ascii=False),
            json.dumps(reply["action_checklist"], ensure_ascii=False),
            json.dumps(reply["memory_proposal"], ensure_ascii=False) if reply["memory_proposal"] else None,
            json.dumps(reply["rule_proposal"], ensure_ascii=False) if reply["rule_proposal"] else None,
            reply["prompt_snapshot_text"],
            now,
        ),
    )
    con.commit()
    return get_review_session(con, session_id, user_ctx)


def create_review_session(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    user_ctx: dict[str, Any],
    site_ids: list[str] | None = None,
    days: int = 7,
    selected_ad_ids: list[str] | None = None,
    selected_cr_ids: list[str] | None = None,
    preset_key: str | None = None,
    question: str | None = None,
    country_code: str | None = None,
    mode: str = "deep",
) -> dict[str, Any]:
    reg = DynamicRegistry(con)
    role = user_ctx["role"]
    allowed = user_ctx["allowed_site_ids"]
    if site_ids:
        if role != "ADMIN":
            for sid in site_ids:
                if sid not in allowed:
                    raise PermissionError(f"403 越权拦截：无权挂载站点 {sid} 的数据")
        eff_sites = list(site_ids)
    else:
        eff_sites = [s["site_id"] for s in reg.list_sites(active_only=True)] if role == "ADMIN" else list(allowed)

    presets = {p["key"]: p for p in get_presets_for_role(role)}
    preset_obj = presets.get(preset_key or "")
    q_text = (question or "").strip() or (preset_obj["prompt"] if preset_obj else "请基于当前挂载的实盘数据，帮我诊断问题卡点并给出可执行动作。")
    title_cn = preset_obj["label"] if preset_obj else (q_text[:24] + ("…" if len(q_text) > 24 else ""))

    # Check `<50ms` instant pre-generated cache when clicking a preset card on default scope!
    pregen_hit = None
    if preset_key and not selected_ad_ids and not selected_cr_ids and not site_ids:
        fp = _compute_scope_fingerprint(con, role, user_ctx["user_id"], eff_sites)
        cached = _load_pregen_bucket(settings, f"{role}:{user_ctx['user_id']}:{days}", fp)
        if cached and isinstance(cached.get("answers"), dict):
            pregen_hit = cached["answers"].get(preset_key)

    mounted = _assemble_mounted_context(
        reg,
        user_ctx=user_ctx,
        site_ids=eff_sites,
        days=days,
        selected_ad_ids=selected_ad_ids,
        selected_cr_ids=selected_cr_ids,
        country_code=country_code,
    )
    reply = _synthesize_grounded_reply(
        settings,
        reg,
        user_ctx=user_ctx,
        question=q_text,
        preset_key=preset_key,
        mounted_ctx=mounted,
        history_messages=[],
        mode=mode,
        pregenerated_hit=pregen_hit,
    )
    scope_obj = {
        "site_ids": eff_sites,
        "days": days,
        "selected_ad_ids": selected_ad_ids or [],
        "selected_cr_ids": selected_cr_ids or [],
        "country_code": country_code or "US",
    }
    return _persist_new_session(
        con,
        user_ctx=user_ctx,
        title_cn=title_cn,
        scope_obj=scope_obj,
        mounted=mounted,
        preset_key=preset_key,
        q_text=q_text,
        reply=reply,
    )


def append_review_message(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    session_id: str,
    user_ctx: dict[str, Any],
    question: str,
    preset_key: str | None = None,
    mode: str = "deep",
) -> dict[str, Any]:
    sess = get_review_session(con, session_id, user_ctx)
    reg = DynamicRegistry(con)
    orig_scope = sess.get("scope") or {}
    role_u = user_ctx["role"]
    allowed_u = list(user_ctx.get("allowed_site_ids") or [])
    raw_scope_sids = orig_scope.get("site_ids") or []
    if role_u == "ADMIN":
        eff_sites = list(raw_scope_sids) if raw_scope_sids else [s["site_id"] for s in reg.list_sites(active_only=True)]
    else:
        eff_sites = [sid for sid in raw_scope_sids if sid in allowed_u] or allowed_u
    mounted = _assemble_mounted_context(
        reg,
        user_ctx=user_ctx,
        site_ids=eff_sites,
        days=int(orig_scope.get("days") or 7),
        selected_ad_ids=orig_scope.get("selected_ad_ids") or None,
        selected_cr_ids=orig_scope.get("selected_cr_ids") or None,
        country_code=orig_scope.get("country_code") or None,
    )
    reply = _synthesize_grounded_reply(
        settings,
        reg,
        user_ctx=user_ctx,
        question=question.strip(),
        preset_key=preset_key,
        mounted_ctx=mounted,
        history_messages=sess["messages"],
        mode=mode,
    )
    _auto_commit_review_memory(con, user_ctx, reply)
    now = utc_now_iso()
    con.execute(
        "INSERT INTO ai_review_messages (session_id, sender_role, preset_key, content_md, evidence_trace_json, action_checklist_json, created_at) VALUES (?, 'USER', ?, ?, '{}', '[]', ?)",
        (session_id, preset_key, question.strip(), now),
    )
    con.execute(
        """
        INSERT INTO ai_review_messages (
            session_id, sender_role, preset_key, content_md, evidence_trace_json, action_checklist_json,
            memory_proposal_json, rule_proposal_json, prompt_snapshot_text, created_at
        ) VALUES (?, 'ASSISTANT', ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session_id,
            preset_key,
            reply["answer_md"],
            json.dumps(reply["evidence_trace"], ensure_ascii=False),
            json.dumps(reply["action_checklist"], ensure_ascii=False),
            json.dumps(reply["memory_proposal"], ensure_ascii=False) if reply["memory_proposal"] else None,
            json.dumps(reply["rule_proposal"], ensure_ascii=False) if reply["rule_proposal"] else None,
            reply["prompt_snapshot_text"],
            now,
        ),
    )
    con.execute(
        "UPDATE ai_review_sessions SET mounted_context_json = ?, injected_memory_ids_json = ?, updated_at = ? WHERE session_id = ?",
        (json.dumps(mounted, ensure_ascii=False), json.dumps(reply["injected_memory_ids"], ensure_ascii=False), now, session_id),
    )
    con.commit()
    return get_review_session(con, session_id, user_ctx)


class ReviewRunState:
    """Server-side detached state for an in-flight Review Hub AI turn (survives tab switches & Ctrl+F5!)."""

    def __init__(
        self,
        *,
        session_id: str,
        user_id: str,
        assistant_msg_id: int,
        title_cn: str,
        meta: dict[str, Any],
    ) -> None:
        self.session_id = session_id
        self.user_id = user_id
        self.assistant_msg_id = assistant_msg_id
        self.title_cn = title_cn
        self.meta = dict(meta)
        self.status = "RUNNING"  # RUNNING | DONE | ERROR | CANCELLED
        self.stage_cn = "正在挂载实盘数据与记忆库…"
        self.started_at_ms = int(time.time() * 1000)
        self.finished_at_ms: int | None = None
        self.chunks: list[str] = []
        self.done_session: dict[str, Any] | None = None
        self.error_detail: str | None = None
        self.cancelled = False
        self.subscribers: set[asyncio.Queue] = set()
        self.task: asyncio.Task | None = None


class ReviewRunManager:
    """Manages server-side detached async review streams so client disconnects never kill generation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, ReviewRunState] = {}

    def _prune_old_locked(self) -> None:
        cutoff_ms = int(time.time() * 1000) - 180_000
        stale = [
            sid
            for sid, r in self._runs.items()
            if r.status != "RUNNING" and r.finished_at_ms is not None and r.finished_at_ms < cutoff_ms
        ]
        for sid in stale:
            self._runs.pop(sid, None)

    def get_live_run(self, session_id: str) -> ReviewRunState | None:
        with self._lock:
            self._prune_old_locked()
            return self._runs.get(session_id)

    def is_running(self, session_id: str) -> bool:
        r = self.get_live_run(session_id)
        return bool(r and r.status == "RUNNING" and not r.cancelled)

    def cancel_run(self, session_id: str) -> None:
        with self._lock:
            run = self._runs.pop(session_id, None)
        if not run:
            return
        run.cancelled = True
        run.status = "CANCELLED"
        run.finished_at_ms = int(time.time() * 1000)
        if run.task and not run.task.done():
            try:
                run.task.cancel()
            except Exception:
                pass
        self._broadcast(run, None)

    def _broadcast(self, run: ReviewRunState, evt: dict[str, Any] | None) -> None:
        for q in list(run.subscribers):
            try:
                q.put_nowait(evt)
            except Exception:
                pass

    def start_background_run(
        self,
        settings: AppSettings,
        *,
        user_ctx: dict[str, Any],
        session_id: str | None = None,
        question: str = "",
        preset_key: str | None = None,
        site_ids: list[str] | None = None,
        days: int = 7,
        selected_ad_ids: list[str] | None = None,
        selected_cr_ids: list[str] | None = None,
        country_code: str | None = None,
        mode: str = "deep",
        initial_queue: asyncio.Queue | None = None,
    ) -> tuple[ReviewRunState, dict[str, Any]]:
        """Phase 1: Immediately commit session + USER msg + placeholder STREAMING ASSISTANT msg to SQLite (<10ms).
        Phase 2: Launch a completely detached server-side `asyncio.Task` that keeps running even if client disconnects!
        """
        role = user_ctx["role"]
        uid = user_ctx["user_id"]
        allowed = user_ctx["allowed_site_ids"]

        con = connect_db(settings.db_path)
        try:
            reg = DynamicRegistry(con)
            if session_id:
                existing_sess = get_review_session(con, session_id, user_ctx)
                orig_scope = existing_sess.get("scope") or {}
                raw_scope_sids = orig_scope.get("site_ids") or []
                if role == "ADMIN":
                    eff_sites = list(raw_scope_sids) if raw_scope_sids else [s["site_id"] for s in reg.list_sites(active_only=True)]
                else:
                    eff_sites = [sid for sid in raw_scope_sids if sid in allowed] or list(allowed)
                # Always auto-refresh live DB snapshot (clock + newly uploaded CSVs + orders + WP Bridge) on every follow-up turn!
                mounted = _assemble_mounted_context(
                    reg,
                    user_ctx=user_ctx,
                    site_ids=eff_sites,
                    days=int(orig_scope.get("days") or days or 7),
                    selected_ad_ids=orig_scope.get("selected_ad_ids") or None,
                    selected_cr_ids=orig_scope.get("selected_cr_ids") or None,
                    country_code=orig_scope.get("country_code") or country_code,
                )
                # Exclude any incomplete placeholder streaming message from prior prompt history
                history_msgs = [
                    m for m in existing_sess["messages"]
                    if not (m.get("sender_role") == "ASSISTANT" and m.get("msg_status") == "STREAMING")
                ]
                q_text = (question or "").strip()
                title_cn = existing_sess["title_cn"]
                pregen_hit = None
                is_new_session = False
                eff_session_id = session_id
            else:
                if site_ids:
                    if role != "ADMIN":
                        for sid in site_ids:
                            if sid not in allowed:
                                raise PermissionError(f"403 越权拦截：无权挂载站点 {sid}")
                    eff_sites = list(site_ids)
                else:
                    eff_sites = [s["site_id"] for s in reg.list_sites(active_only=True)] if role == "ADMIN" else list(allowed)
                presets = {p["key"]: p for p in get_presets_for_role(role)}
                preset_obj = presets.get(preset_key or "")
                q_text = (question or "").strip() or (preset_obj["prompt"] if preset_obj else "请基于当前挂载的实盘数据，诊断核心问题并给出动作。")
                title_cn = preset_obj["label"] if preset_obj else (q_text[:24] + ("…" if len(q_text) > 24 else ""))
                history_msgs = []
                is_new_session = True
                eff_session_id = f"REV_{uuid.uuid4().hex[:10]}"

                pregen_hit = None
                if preset_key and not selected_ad_ids and not selected_cr_ids and not site_ids:
                    fp = _compute_scope_fingerprint(con, role, uid, eff_sites)
                    cached = _load_pregen_bucket(settings, f"{role}:{uid}:{days}", fp)
                    if cached and isinstance(cached.get("answers"), dict):
                        pregen_hit = cached["answers"].get(preset_key)

                mounted = _assemble_mounted_context(
                    reg,
                    user_ctx=user_ctx,
                    site_ids=eff_sites,
                    days=days,
                    selected_ad_ids=selected_ad_ids,
                    selected_cr_ids=selected_cr_ids,
                    country_code=country_code,
                )

            personal_mem_block, injected_mem_ids = build_personal_memory_prompt_block(con, uid, limit=6)
            domain_rule_block = build_domain_rules_prompt_block(con, limit=8)
            base_det = _deterministic_fallback_reply(reg, user_ctx=user_ctx, question=q_text, preset_key=preset_key, mounted_ctx=mounted)

            router = LLMRouter(settings)
            st = router.public_status()
            model_lbl = (
                "预生成秒开"
                if pregen_hit
                else ((st.get("fast_model") or "gpt-4.1") if mode == "fast" else (st.get("pro_model") or st.get("model")))
            )
            meta_payload = {
                "capsule_label": mounted["capsule_label"],
                "ads_count": len(mounted["cited_ads"]),
                "orders_count": len(mounted["cited_orders"]),
                "visitors_n": mounted["cited_visitors"].get("total_n", 0),
                "model_label": model_lbl,
                "instant_cache": bool(pregen_hit),
            }
            init_stage = (
                f"⚡ 命中非思考预生成缓存 · 已穿透 {meta_payload['ads_count']} 条广告与 {meta_payload['orders_count']} 笔订单"
                if pregen_hit
                else f"已挂载 {meta_payload['ads_count']} 条广告 · {meta_payload['orders_count']} 笔订单 · {model_lbl} 后台推演中…"
            )

            now = utc_now_iso()
            if is_new_session:
                scope_obj = {
                    "site_ids": eff_sites,
                    "days": days,
                    "selected_ad_ids": selected_ad_ids or [],
                    "selected_cr_ids": selected_cr_ids or [],
                    "country_code": country_code or "US",
                }
                con.execute(
                    """
                    INSERT INTO ai_review_sessions (
                        session_id, user_id, role, title_cn, scope_json, mounted_context_json,
                        injected_memory_ids_json, run_status, run_stage_cn, active_assistant_msg_id,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'RUNNING', ?, NULL, ?, ?)
                    """,
                    (
                        eff_session_id,
                        uid,
                        role,
                        title_cn,
                        json.dumps(scope_obj, ensure_ascii=False),
                        json.dumps(mounted, ensure_ascii=False),
                        json.dumps(injected_mem_ids, ensure_ascii=False),
                        init_stage,
                        now,
                        now,
                    ),
                )
            con.execute(
                "INSERT INTO ai_review_messages (session_id, sender_role, preset_key, content_md, evidence_trace_json, action_checklist_json, msg_status, created_at) VALUES (?, 'USER', ?, ?, '{}', '[]', 'DONE', ?)",
                (eff_session_id, preset_key, q_text, now),
            )
            cur_a = con.execute(
                "INSERT INTO ai_review_messages (session_id, sender_role, preset_key, content_md, evidence_trace_json, action_checklist_json, msg_status, created_at) VALUES (?, 'ASSISTANT', ?, '', '{}', '[]', 'STREAMING', ?)",
                (eff_session_id, preset_key, now),
            )
            assistant_msg_id = int(cur_a.lastrowid)
            con.execute(
                "UPDATE ai_review_sessions SET mounted_context_json = ?, run_status = 'RUNNING', run_stage_cn = ?, active_assistant_msg_id = ?, injected_memory_ids_json = ?, updated_at = ? WHERE session_id = ?",
                (json.dumps(mounted, ensure_ascii=False), init_stage, assistant_msg_id, json.dumps(injected_mem_ids, ensure_ascii=False), now, eff_session_id),
            )
            con.commit()
        finally:
            con.close()

        run = ReviewRunState(
            session_id=eff_session_id,
            user_id=uid,
            assistant_msg_id=assistant_msg_id,
            title_cn=title_cn,
            meta=meta_payload,
        )
        run.stage_cn = init_stage
        if initial_queue is not None:
            run.subscribers.add(initial_queue)
        with self._lock:
            self._prune_old_locked()
            self._runs[eff_session_id] = run

        # Load initial session snapshot (already containing USER msg + STREAMING placeholder + is_running=True)
        con_snap = connect_db(settings.db_path)
        try:
            initial_sess = get_review_session(con_snap, eff_session_id, user_ctx)
        finally:
            con_snap.close()

        system_prompt, user_prompt_body = _build_strategist_prompts(
            role=role,
            personal_mem_block=personal_mem_block,
            domain_rule_block=domain_rule_block,
            mounted_ctx=mounted,
            question=q_text,
            preset_key=preset_key,
        )
        full_prompt_snapshot = f"{system_prompt}\n---\n{user_prompt_body}"

        def _flush_partial_sql(partial_md: str, stage_cn: str | None = None) -> None:
            if run.cancelled:
                return
            c_part = connect_db(settings.db_path)
            try:
                c_part.execute(
                    "UPDATE ai_review_messages SET content_md = ? WHERE msg_id = ?",
                    (partial_md, assistant_msg_id),
                )
                if stage_cn is not None:
                    c_part.execute(
                        "UPDATE ai_review_sessions SET run_stage_cn = ?, updated_at = ? WHERE session_id = ?",
                        (stage_cn, utc_now_iso(), eff_session_id),
                    )
                c_part.commit()
            except Exception:
                pass
            finally:
                c_part.close()

        async def _worker() -> None:
            checklist = base_det["action_checklist"]
            follow_ups = _default_follow_up_questions(role, preset_key, q_text, mounted)
            last_flush_ts = time.monotonic()
            last_flush_len = 0
            try:
                if pregen_hit and pregen_hit.get("answer_md"):
                    txt = str(pregen_hit["answer_md"])
                    run.chunks.append(txt)
                    if pregen_hit.get("action_checklist"):
                        checklist = pregen_hit["action_checklist"]
                    if pregen_hit.get("follow_up_questions"):
                        follow_ups = pregen_hit["follow_up_questions"]
                    self._broadcast(run, {"type": "delta", "text": txt})
                elif st["active"]:
                    if str(mode).lower() != "fast":
                        think_txt = "顾问大脑正在穿透 6 步转化漏斗、CBO/ABO 预算虹吸与一方实付归因进行深度推演（约需 15-45 秒）…"
                        run.stage_cn = f"🧠 {think_txt}"
                        _flush_partial_sql("", run.stage_cn)
                        self._broadcast(run, {"type": "thinking", "text": think_txt})
                    stream_err = ""
                    try:
                        async for delta in router.astream_text(
                            user_prompt_body,
                            system_prompt=system_prompt,
                            history=history_msgs,
                            mode=mode,
                        ):
                            if run.cancelled:
                                return
                            if not delta:
                                continue
                            run.chunks.append(delta)
                            run.stage_cn = "正在实时流式生成结构化结论"
                            self._broadcast(run, {"type": "delta", "text": delta})
                            cur_joined = "".join(run.chunks)
                            now_m = time.monotonic()
                            if (now_m - last_flush_ts >= 1.2) or (len(cur_joined) - last_flush_len >= 240):
                                _flush_partial_sql(cur_joined, run.stage_cn)
                                last_flush_ts = now_m
                                last_flush_len = len(cur_joined)
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        stream_err = f"{type(exc).__name__}: {str(exc)[:180]}"
                    if not stream_err:
                        stream_err = str(getattr(router, "last_error", "") or "").strip()

                if run.cancelled:
                    return

                final_md = scrub_reply_jargon("".join(run.chunks).strip())
                if len(final_md) < 15:
                    if st["active"] and not pregen_hit:
                        err_note = f"（原因：{stream_err}）" if stream_err else "（模型主备通道均未返回正文）"
                        final_md = (
                            f"⚠️ **本次 AI 深度分析请求超时或波动，未能生成有效回复**{err_note}\n\n"
                            f"- 系统已取消静默套用固定模板，避免答非所问。\n"
                            f"- 建议：**重新发送问题**，或将右下角切换为「**极速**」模式再试；若当前为跨天旧会话，建议先点左上角「**+ 新建会话**」拉取最新实盘数据。"
                        )
                    else:
                        final_md = scrub_reply_jargon(base_det["answer_md"])
                    if not run.chunks:
                        run.chunks.append(final_md)
                        self._broadcast(run, {"type": "delta", "text": final_md})

                m = mounted["summary_metrics"]
                be_cpa = float(mounted["breakeven_cpa_usd"])
                jb = mounted.get("judgment_baselines") or {}
                us_b = (jb.get("market_cohort_tier_l2") or {}).get("US") or {}
                pr_b = (jb.get("market_cohort_tier_l2") or {}).get("PR") or {}
                deg_rules = (jb.get("signal_completeness_tier_l3") or {}).get("active_degradation_rules") or []

                evidence = make_evidence_trace(
                    summary_reason_cn=f"{mounted['capsule_label']} · 广告 {len(mounted['cited_ads'])} 条 · 订单 {len(mounted['cited_orders'])} 笔。",
                    formula_breakdown=[
                        {"label": "挂载花费", "raw_value": f"${m['total_spend_usd']:.2f}", "weight": 1.0, "contribution": m["total_spend_usd"]},
                        {"label": "美区基准 CPM / CTR", "raw_value": f"${us_b.get('effective_baseline_cpm_usd', 85)} / {us_b.get('effective_baseline_ctr_pct', 2.6)}%", "weight": 1.0, "contribution": us_b.get("effective_baseline_cpm_usd", 85)},
                        {"label": "波多黎各基准 CPM / CTR", "raw_value": f"${pr_b.get('effective_baseline_cpm_usd', 26)} / {pr_b.get('effective_baseline_ctr_pct', 2.4)}%", "weight": 1.0, "contribution": pr_b.get("effective_baseline_cpm_usd", 26)},
                        {"label": "点击进站率", "raw_value": f"{m['click_to_visit_pct']}%", "weight": 1.0, "contribution": m["click_to_visit_pct"]},
                    ],
                    cited_ads=mounted["cited_ads"][:12],
                    cited_orders=mounted["cited_orders"][:12],
                    cited_visitors=mounted["cited_visitors"],
                    cited_benchmarks=[
                        {"label": "单均广告费预警线 / 站点混合单均成本", "value": f"预警线 ${be_cpa:.2f} | 混合单均 ${(jb.get('financial_tier_l1') or {}).get('blended_site_cpa_usd') or '-'}"},
                        {"label": "追踪与信号完备度", "value": "；".join(deg_rules) if deg_rules else "全链路追踪完备"},
                    ],
                    viewer_role=role,
                )
                evidence["inline_citations"] = base_det["inline_cites"]
                evidence["follow_up_questions"] = follow_ups
                evidence["served_from_pregen_cache"] = bool(pregen_hit)

                reply_obj = {
                    "answer_md": final_md,
                    "evidence_trace": evidence,
                    "action_checklist": checklist,
                    "memory_proposal": base_det["memory_proposal"],
                    "rule_proposal": base_det["rule_proposal"],
                    "injected_memory_ids": injected_mem_ids,
                    "prompt_snapshot_text": full_prompt_snapshot,
                }

                # Phase 3: Atomic SQLite finalize (<5ms), even if browser disconnected long ago!
                con2 = connect_db(settings.db_path)
                saved_sess = None
                try:
                    still_exists = con2.execute(
                        "SELECT session_id FROM ai_review_sessions WHERE session_id = ?",
                        (eff_session_id,),
                    ).fetchone()
                    if still_exists and not run.cancelled:
                        _auto_commit_review_memory(con2, user_ctx, reply_obj)
                        fin_now = utc_now_iso()
                        con2.execute(
                            """
                            UPDATE ai_review_messages
                               SET content_md = ?,
                                   evidence_trace_json = ?,
                                   action_checklist_json = ?,
                                   memory_proposal_json = ?,
                                   rule_proposal_json = ?,
                                   prompt_snapshot_text = ?,
                                   msg_status = 'DONE',
                                   created_at = ?
                             WHERE msg_id = ?
                            """,
                            (
                                reply_obj["answer_md"],
                                json.dumps(reply_obj["evidence_trace"], ensure_ascii=False),
                                json.dumps(reply_obj["action_checklist"], ensure_ascii=False),
                                json.dumps(reply_obj["memory_proposal"], ensure_ascii=False) if reply_obj["memory_proposal"] else None,
                                json.dumps(reply_obj["rule_proposal"], ensure_ascii=False) if reply_obj["rule_proposal"] else None,
                                reply_obj["prompt_snapshot_text"],
                                fin_now,
                                assistant_msg_id,
                            ),
                        )
                        con2.execute(
                            """
                            UPDATE ai_review_sessions
                               SET run_status = 'IDLE',
                                   run_stage_cn = NULL,
                                   active_assistant_msg_id = NULL,
                                   injected_memory_ids_json = ?,
                                   updated_at = ?
                             WHERE session_id = ?
                            """,
                            (json.dumps(injected_mem_ids, ensure_ascii=False), fin_now, eff_session_id),
                        )
                        con2.commit()
                        run.status = "DONE"
                        run.finished_at_ms = int(time.time() * 1000)
                        saved_sess = get_review_session(con2, eff_session_id, user_ctx)
                        run.done_session = saved_sess
                finally:
                    con2.close()

                if saved_sess is not None:
                    self._broadcast(run, {"type": "done", "session": saved_sess})
            except asyncio.CancelledError:
                run.status = "CANCELLED"
                run.finished_at_ms = int(time.time() * 1000)
            except Exception as exc:
                err_txt = str(exc) or "后台复盘生成异常"
                run.status = "ERROR"
                run.error_detail = err_txt
                run.finished_at_ms = int(time.time() * 1000)
                con_err = connect_db(settings.db_path)
                try:
                    con_err.execute(
                        "UPDATE ai_review_messages SET content_md = ?, msg_status = 'ERROR' WHERE msg_id = ? AND (content_md IS NULL OR TRIM(content_md) = '')",
                        (f"⚠️ 本轮生成中断：{err_txt}", assistant_msg_id),
                    )
                    con_err.execute(
                        "UPDATE ai_review_sessions SET run_status = 'ERROR', run_stage_cn = NULL, active_assistant_msg_id = NULL, updated_at = ? WHERE session_id = ?",
                        (utc_now_iso(), eff_session_id),
                    )
                    con_err.commit()
                except Exception:
                    pass
                finally:
                    con_err.close()
                self._broadcast(run, {"type": "error", "detail": err_txt})
            finally:
                if run.status == "RUNNING":
                    run.status = "DONE"
                    run.finished_at_ms = int(time.time() * 1000)
                self._broadcast(run, None)

        run.task = asyncio.create_task(_worker())
        return run, initial_sess


REVIEW_RUN_MANAGER = ReviewRunManager()


async def stream_review_turn(
    settings: AppSettings,
    *,
    user_ctx: dict[str, Any],
    session_id: str | None = None,
    question: str = "",
    preset_key: str | None = None,
    site_ids: list[str] | None = None,
    days: int = 7,
    selected_ad_ids: list[str] | None = None,
    selected_cr_ids: list[str] | None = None,
    country_code: str | None = None,
    mode: str = "deep",
) -> AsyncIterator[str]:
    """Detached server-side background review stream:
    1. Immediately persists session + USER message + STREAMING ASSISTANT placeholder to SQLite (<10ms).
    2. Runs LLM generation in a detached background task that keeps running to completion even if the user
       switches tabs or hits Ctrl+F5 mid-stream!
    """
    def _sse(obj: dict[str, Any]) -> str:
        return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"

    q: asyncio.Queue = asyncio.Queue()
    try:
        run, initial_sess = REVIEW_RUN_MANAGER.start_background_run(
            settings,
            user_ctx=user_ctx,
            session_id=session_id,
            question=question,
            preset_key=preset_key,
            site_ids=site_ids,
            days=days,
            selected_ad_ids=selected_ad_ids,
            selected_cr_ids=selected_cr_ids,
            country_code=country_code,
            mode=mode,
            initial_queue=q,
        )
    except (PermissionError, ValueError) as exc:
        yield _sse({"type": "error", "detail": str(exc)})
        return

    try:
        yield _sse({"type": "session_created", "session_id": run.session_id, "session": initial_sess})
        yield _sse({"type": "meta", **run.meta})
        while True:
            evt = await q.get()
            if evt is None:
                break
            yield _sse(evt)
    finally:
        # Client disconnected (tab switch / Ctrl+F5): ONLY detach this subscriber — NEVER cancel `run.task`!
        run.subscribers.discard(q)


async def attach_review_session_stream(
    settings: AppSettings,
    *,
    session_id: str,
    user_ctx: dict[str, Any],
) -> AsyncIterator[str]:
    """Re-attach a returning browser tab (after tab switch or Ctrl+F5) to a live background review run."""
    def _sse(obj: dict[str, Any]) -> str:
        return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"

    con = connect_db(settings.db_path)
    try:
        sess = get_review_session(con, session_id, user_ctx)
    except (PermissionError, ValueError) as exc:
        yield _sse({"type": "error", "detail": str(exc)})
        return
    finally:
        con.close()

    run = REVIEW_RUN_MANAGER.get_live_run(session_id)
    if run and run.status == "RUNNING" and not run.cancelled:
        q: asyncio.Queue = asyncio.Queue()
        run.subscribers.add(q)
        acc_md = "".join(run.chunks)
        try:
            yield _sse(
                {
                    "type": "snapshot",
                    "session_id": session_id,
                    "session": sess,
                    "stage_cn": run.stage_cn,
                    "started_at_ms": run.started_at_ms,
                    "accumulated_md": acc_md,
                    "meta": run.meta,
                }
            )
            while True:
                evt = await q.get()
                if evt is None:
                    break
                yield _sse(evt)
        finally:
            run.subscribers.discard(q)
        return

    # Run already finished while the user was away — return latest persisted session immediately!
    con2 = connect_db(settings.db_path)
    try:
        fresh_sess = get_review_session(con2, session_id, user_ctx)
    finally:
        con2.close()
    yield _sse({"type": "done", "session": fresh_sess})


def get_review_session(con: sqlite3.Connection, session_id: str, user_ctx: dict[str, Any]) -> dict[str, Any]:
    row = con.execute("SELECT * FROM ai_review_sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到复盘会话: {session_id}")
    if user_ctx["role"] != "ADMIN" and row["user_id"] != user_ctx["user_id"]:
        raise PermissionError("403 越权拦截：不可查看其他投手的复盘会话")

    live = REVIEW_RUN_MANAGER.get_live_run(session_id)
    is_running = bool(live and live.status == "RUNNING" and not live.cancelled)
    live_md = "".join(live.chunks) if is_running and live else None
    live_msg_id = live.assistant_msg_id if is_running and live else None

    msgs = []
    for m in con.execute("SELECT * FROM ai_review_messages WHERE session_id = ? ORDER BY msg_id ASC", (session_id,)).fetchall():
        m_keys = m.keys()
        m_status = (m["msg_status"] if "msg_status" in m_keys else None) or "DONE"
        raw_md = m["content_md"] or ""
        if is_running and live_msg_id is not None and int(m["msg_id"]) == int(live_msg_id):
            raw_md = live_md if live_md is not None else raw_md
            m_status = "STREAMING"
        elif m_status == "STREAMING" and not is_running:
            # Server process restarted mid-stream: auto-heal cleanly so UI never spins forever
            m_status = "ERROR"
            if not raw_md.strip():
                raw_md = "（上次生成因服务重启中断，可直接在下方继续追问或重试）"
        msgs.append(
            {
                "msg_id": m["msg_id"],
                "sender_role": m["sender_role"],
                "preset_key": m["preset_key"],
                "content_md": scrub_reply_jargon(raw_md) if (m["sender_role"] == "ASSISTANT" and m_status != "STREAMING") else raw_md,
                "evidence_trace": json.loads(m["evidence_trace_json"] or "{}"),
                "action_checklist": json.loads(m["action_checklist_json"] or "[]"),
                "memory_proposal": json.loads(m["memory_proposal_json"]) if m["memory_proposal_json"] else None,
                "rule_proposal": json.loads(m["rule_proposal_json"]) if m["rule_proposal_json"] else None,
                "prompt_snapshot_text": m["prompt_snapshot_text"],
                "msg_status": m_status,
                "created_at": m["created_at"],
            }
        )
    return {
        "session_id": row["session_id"],
        "user_id": row["user_id"],
        "role": row["role"],
        "title_cn": row["title_cn"],
        "scope": json.loads(row["scope_json"] or "{}"),
        "mounted_context": json.loads(row["mounted_context_json"] or "{}"),
        "injected_memory_ids": json.loads(row["injected_memory_ids_json"] or "[]"),
        "is_running": is_running,
        "run_status": "RUNNING" if is_running else "IDLE",
        "run_stage_cn": (live.stage_cn if is_running and live else None),
        "started_at_ms": (live.started_at_ms if is_running and live else None),
        "messages": msgs,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_review_sessions(
    con: sqlite3.Connection,
    user_ctx: dict[str, Any],
    limit: int = 50,
    filter_user_id: str | None = None,
) -> list[dict[str, Any]]:
    eff_filter_uid = (filter_user_id or "").strip() if user_ctx["role"] == "ADMIN" else ""
    if user_ctx["role"] == "ADMIN" and not eff_filter_uid:
        rows = con.execute(
            """
            SELECT s.session_id, s.user_id, u.display_name, s.role, s.title_cn, s.injected_memory_ids_json,
                   s.created_at, s.updated_at,
                   (SELECT COUNT(*) FROM ai_review_messages m WHERE m.session_id = s.session_id) AS msg_count,
                   (SELECT m2.content_md FROM ai_review_messages m2 WHERE m2.session_id = s.session_id AND TRIM(COALESCE(m2.content_md, '')) <> '' ORDER BY m2.msg_id DESC LIMIT 1) AS last_msg_md
            FROM ai_review_sessions s
            JOIN users_and_buyers u ON u.user_id = s.user_id
            ORDER BY s.updated_at DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    else:
        target_uid = eff_filter_uid or user_ctx["user_id"]
        rows = con.execute(
            """
            SELECT s.session_id, s.user_id, u.display_name, s.role, s.title_cn, s.injected_memory_ids_json,
                   s.created_at, s.updated_at,
                   (SELECT COUNT(*) FROM ai_review_messages m WHERE m.session_id = s.session_id) AS msg_count,
                   (SELECT m2.content_md FROM ai_review_messages m2 WHERE m2.session_id = s.session_id AND TRIM(COALESCE(m2.content_md, '')) <> '' ORDER BY m2.msg_id DESC LIMIT 1) AS last_msg_md
            FROM ai_review_sessions s
            JOIN users_and_buyers u ON u.user_id = s.user_id
            WHERE s.user_id = ?
            ORDER BY s.updated_at DESC LIMIT ?
            """,
            (target_uid, limit),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        sid = d["session_id"]
        live = REVIEW_RUN_MANAGER.get_live_run(sid)
        is_running = bool(live and live.status == "RUNNING" and not live.cancelled)
        d["injected_memory_ids"] = json.loads(d.pop("injected_memory_ids_json") or "[]")
        raw_last = str(d.pop("last_msg_md") or "").strip()
        if is_running and live and live.chunks:
            raw_last = "".join(live.chunks).strip() or raw_last
        if raw_last:
            clean_prev = re.sub(r"[#*`>|_\-\[\]()]+", " ", raw_last)
            clean_prev = re.sub(r"\s+", " ", clean_prev).strip()
            d["last_preview"] = (clean_prev[:52] + "…") if len(clean_prev) > 52 else clean_prev
        else:
            d["last_preview"] = (live.stage_cn if is_running and live else "") or ""
        d["msg_count"] = int(d.get("msg_count") or 0)
        d["is_running"] = is_running
        d["run_status"] = "RUNNING" if is_running else "IDLE"
        d["run_stage_cn"] = (live.stage_cn if is_running and live else None)
        out.append(d)
    return out


def rename_review_session(
    con: sqlite3.Connection,
    session_id: str,
    user_ctx: dict[str, Any],
    title_cn: str,
) -> dict[str, Any]:
    row = con.execute("SELECT session_id, user_id FROM ai_review_sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到复盘会话: {session_id}")
    if user_ctx["role"] != "ADMIN" and row["user_id"] != user_ctx["user_id"]:
        raise PermissionError("403 越权拦截：不可修改其他投手的复盘会话")
    clean_title = str(title_cn or "").strip()[:80]
    if not clean_title:
        raise ValueError("会话标题不能为空")
    now = utc_now_iso()
    con.execute(
        "UPDATE ai_review_sessions SET title_cn = ?, updated_at = ? WHERE session_id = ?",
        (clean_title, now, session_id),
    )
    con.commit()
    return {"ok": True, "session_id": session_id, "title_cn": clean_title, "updated_at": now}


def delete_review_session(
    con: sqlite3.Connection,
    session_id: str,
    user_ctx: dict[str, Any],
) -> dict[str, Any]:
    row = con.execute("SELECT session_id, user_id FROM ai_review_sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到复盘会话: {session_id}")
    if user_ctx["role"] != "ADMIN" and row["user_id"] != user_ctx["user_id"]:
        raise PermissionError("403 越权拦截：不可删除其他投手的复盘会话")
    REVIEW_RUN_MANAGER.cancel_run(session_id)
    con.execute("DELETE FROM ai_review_messages WHERE session_id = ?", (session_id,))
    con.execute("DELETE FROM ai_review_sessions WHERE session_id = ?", (session_id,))
    con.commit()
    return {"ok": True, "deleted_session_id": session_id}
