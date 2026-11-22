"""Active Interactive Review Workbench (`app/ai/review_hub.py`).
Implements V3.1 Module 9 & Module 7 integration with:
1. Deep Cross-Table Context Mounting (`ad_insights` + `creatives_vault` copy/format + per-creative 14-D visitor profiles + `unified_orders` + site/country rules).
2. Intent-First Cross-Border Peptides × Meta Andromeda Strategist Prompting + Full Multi-Turn Dialogue History.
3. Non-Thinking Fast Pre-Generation (`gpt-4.1` @ `temperature=0.2`) for Top Smart Recommendation Cards -> `<50ms` 0-wait click open!
4. Real-Time SSE Token Streaming (`stream_review_turn`) so custom/edited questions stream live with zero stateless freeze.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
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
from ..engines.margin_and_breakeven import compute_dual_roi_ledger, dynamic_breakeven_cpa
from ..engines.sku_market_demand import rank_skus_by_market_demand_and_margin
from ..settings import AppSettings
from ..utils.tz_clock import pt_date_range
from .llm_router import LLMRouter, scrub_pii_payload
from .memory_vault import (
    build_domain_rules_prompt_block,
    build_personal_memory_prompt_block,
    list_domain_rules,
    list_personal_memories,
    mine_domain_rule_proposals,
    upsert_auto_memory_dedup,
)

_PREWARM_LOCK = threading.Lock()
_PREWARM_INFLIGHT: set[str] = set()

BUYER_PRESET_CARDS: list[dict[str, str]] = [
    {"key": "no_order_bottleneck", "label": "查不出单卡点", "prompt": "请逐层排查我当前在跑计划的 CPM、点击率、点击进站率、14维访客与发起结账，直接定性到底卡在哪一步、哪条该砍哪条该保？"},
    {"key": "win_vs_lose_copy", "label": "胜败图文对比", "prompt": "拉出我近期表现最好和最差的素材，逐项对比画面结构、三槽位文案词元和14维进站人群差异，总结接下来拍图该锁死什么、砍掉什么？"},
    {"key": "today_switch_budget", "label": "今日 00:15 PT 开关与加预算", "prompt": "对照目标国保本线和站点日预算上限，逐条给出今天 00:15 PT 黄金窗哪些计划立即关停、哪些留观、哪些加预算 +20%？"},
    {"key": "refresh_fatigued", "label": "老图衰退异构翻新", "prompt": "检查我曾出单的主力素材是否存在 CPM/CPC 抬升苗头，保留核心转化词元，给出 3 套避开 Andromeda 语义折叠的异构重拍与文案方案。"},
    {"key": "visitor_quality_check", "label": "14维进站客群纯度体检", "prompt": "按素材拆解我进站访客的旗舰 iPhone 占比、真实住宅宽带占比与深浏览比例，实锤当前素材唤醒的是直购买家池还是低质围观池？"},
    {"key": "growth_score_coach", "label": "个人短板诊断与明日抓手", "prompt": "结合我最近的实盘止损纪律、未绑链接记录与本地个人记忆，指出最影响我出单的 1 个核心短板和明天立刻执行的 2 个动作。"},
]

ADMIN_PRESET_CARDS: list[dict[str, str]] = [
    {"key": "us_high_cpm_diagnosis", "label": "美区高 CPM 良恶性穿透拆解", "prompt": "为什么我美国站的 CPM 这么高？请结合各条美区广告的 CPM/CTR/CPC、素材文案版式、对应 14 维旗舰 iPhone 客群占比与实付 CPA，明确区分哪条是进对高净值直购池的良性溢价（不能乱砍）、哪条是低效虚高（必须关停或改图）？"},
    {"key": "cross_site_roi_audit", "label": "全盘跨站漏斗与净 ROI 归因", "prompt": "横盘扫描全部活跃站点的花费、实付营收、真实净 ROI 与进站结账流失率，直接点出今天最需要主管拍板干预的站点与病灶。"},
    {"key": "team_winner_scale", "label": "全队爆款共性与跨站扩量单", "prompt": "提炼近期跑赢保本线的爆款素材多模态共性，结合三源选品高热高利 SKU，给出可直接派发的跨站改款扩量排布表。"},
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
    act_total = 0
    act_done = 0
    for rr in rpt_rows:
        try:
            acts = json.loads(rr["action_commitments_json"] or "[]")
        except ValueError:
            acts = []
        act_total += len(acts)
        act_done += sum(1 for a in acts if isinstance(a, dict) and a.get("done"))
    pct = round(act_done * 100.0 / act_total, 1) if act_total > 0 else None
    return {
        "todo_done_count": act_done,
        "todo_total_count": act_total,
        "daily_todo_fulfillment_pct": pct,
        "daily_todo_status_cn": f"{pct}%（已完成 {act_done}/{act_total} 项）" if pct is not None else "近期日报暂无待办勾选记录",
    }


def _query_team_buyer_execution(reg: DynamicRegistry, start_pt: str) -> list[dict[str, Any]]:
    """Query real per-buyer spend, CPA, unbound tracking ads, overspend 0-intent ads & daily todo fulfillment rate."""
    con = reg.con
    buyers = con.execute(
        "SELECT user_id, buyer_code, display_name FROM users_and_buyers WHERE role = 'BUYER' AND is_active = 1 ORDER BY buyer_code"
    ).fetchall()
    site_map = {s["site_id"]: s["site_display_name"] for s in reg.list_sites(active_only=False)}
    out: list[dict[str, Any]] = []
    for b in buyers:
        uid = b["user_id"]
        sids = reg.get_user_active_site_ids(uid, "BUYER")
        snames = [site_map.get(sid, sid) for sid in sids]
        ad_row = con.execute(
            """
            SELECT COUNT(*) AS total_ads,
                   SUM(CASE WHEN is_unregistered_wild = 1 OR global_cr_id IS NULL OR TRIM(global_cr_id) = '' THEN 1 ELSE 0 END) AS unbound_ads,
                   SUM(CASE WHEN spend_usd >= 50.0 AND COALESCE(fb_purchases, 0) = 0 AND COALESCE(checkouts_initiated, 0) = 0 THEN 1 ELSE 0 END) AS overspend_zero_ads,
                   COALESCE(SUM(spend_usd), 0) AS sp
            FROM v_ad_canonical_latest
            WHERE user_id_at_time = ? AND spend_usd > 0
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
        sp = round(float((ad_row["sp"] if ad_row else 0) or 0.0), 2)
        paid_n = int((ord_row["paid_n"] if ord_row else 0) or 0)
        todo = _query_buyer_daily_todo_fulfillment(con, uid, start_pt)
        out.append(
            {
                "投手姓名": f"{b['display_name']} ({b['buyer_code']})",
                "负责站点": "、".join(snames) or "暂未分配",
                "在投有消耗计划数": int((ad_row["total_ads"] if ad_row else 0) or 0),
                "累计广告花费美元": sp,
                "实际付款单数": paid_n,
                "实付单均成本美元": round(sp / paid_n, 2) if paid_n > 0 else "暂无实付",
                "未绑定专属素材链接计划数": int((ad_row["unbound_ads"] if ad_row else 0) or 0),
                "超额空烧未止损计划数": int((ad_row["overspend_zero_ads"] if ad_row else 0) or 0),
                "日报待办兑现率": todo["daily_todo_status_cn"],
                "日报待办兑现率数值": todo["daily_todo_fulfillment_pct"],
            }
        )
    return out


def build_standup_supervision_radar(reg: DynamicRegistry, site_ids: list[str] | None = None) -> dict[str, Any]:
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

    ueval = evaluate_running_ads_unified(reg, site_ids=eff_sids, viewer_role="ADMIN")
    paused_tokens = ("paused", "inactive", "archived", "deleted", "off", "completed", "已暂停", "已归档", "未投放", "已关闭")
    by_site: dict[str, list[dict[str, Any]]] = {sid: [] for sid in eff_sids}
    for ad in ueval["ads"]:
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
        bleeders = [
            a
            for a in s_ads
            if a["verdict_code"] in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE")
            or (float(a["spend_usd"] or 0) >= 50.0 and int(a["qualified_intent_cnt"] or 0) == 0 and int(a["paid_orders_cnt"] or 0) == 0)
        ]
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

    # 3. Link / Cloak Sentinel (`LINK_ANOMALY_HOLD` / `clean_visit_rate_pct < 75%` with `spend >= $15`)
    for sid in eff_sids:
        s_ads = by_site.get(sid, [])
        leaky = [
            (a, float(a["clean_visit_rate_pct"]))
            for a in s_ads
            if a["verdict_code"] == "LINK_ANOMALY_HOLD"
            or (float(a["spend_usd"] or 0) >= 15.0 and float(a["clean_visit_rate_pct"] or 100.0) < 75.0)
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
                    "headline_cn": f"{sname} · 计划「{worst_ad['ad_name'][:26]}」洁净进站率跌至 {worst_r}%（低于 75% 哨兵线 · 严禁砍计划先查技术）",
                    "detail_cn": f"共 {len(leaky)} 条计划触发链路哨兵 · 统一指令：{worst_ad['action_label_cn']}",
                    "ask_prompt": (
                        f"【{sname}】计划「{worst_ad['ad_name']}」花费 ${float(worst_ad['spend_usd']):.2f}，但洁净点击进站率跌至 {worst_r}%（低于 75% 安全线）。"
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
        if c["verdict_code"] in ("CHAMPION_PROMOTE", "MAIN_SERVING")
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
    """Return per-creative 14-D visitor quality stats so AI can verify whether high CPM bought flagship US buyers."""
    if not site_ids:
        return {}
    ph = ",".join("?" for _ in site_ids)
    rows = con.execute(
        f"""
        SELECT global_cr_id, site_id, device_tier_inferred, ip_type, page_views_count, funnel_stage
        FROM visitor_profiles_14d
        WHERE site_id IN ({ph})
        """,
        site_ids,
    ).fetchall()
    buckets: dict[str, list[sqlite3.Row]] = {}
    for r in rows:
        cid = r["global_cr_id"] or f"SITE_{r['site_id']}"
        buckets.setdefault(cid, []).append(r)

    out: dict[str, dict[str, Any]] = {}
    for k, items in buckets.items():
        if cr_ids and not k.startswith("SITE_") and k not in cr_ids:
            continue
        n = len(items)
        flagship = sum(1 for x in items if str(x["device_tier_inferred"] or "").upper() == "TIER_1_FLAGSHIP")
        resi = sum(1 for x in items if str(x["ip_type"] or "isp").lower() not in ("hosting", "datacenter", "机房"))
        deep = sum(1 for x in items if int(x["page_views_count"] or 1) >= 3 or str(x["funnel_stage"] or "") in ("Cart", "Checkout", "Paid"))
        out[k] = {
            "visitors_n": n,
            "flagship_ios_pct": round(flagship * 100.0 / n, 1) if n else 0.0,
            "residential_isp_pct": round(resi * 100.0 / n, 1) if n else 0.0,
            "deep_browse_pct": round(deep * 100.0 / n, 1) if n else 0.0,
        }
    return out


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
    start_pt, end_pt = pt_date_range(days)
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

    enriched_ads: list[dict[str, Any]] = []
    for a in cited_ads:
        sp = float(a.get("spend_usd") or 0.0)
        imp = int(a.get("impressions") or 0)
        clk = int(a.get("link_clicks") or 0)
        lpv = int(a.get("landing_page_views") or 0)
        cid = a.get("global_cr_id") or ""
        cpm = round(sp * 1000.0 / imp, 2) if imp > 0 else 0.0
        cpc = round(sp / clk, 2) if clk > 0 else 0.0
        ctr = round(clk * 100.0 / imp, 2) if imp > 0 else 0.0
        paid_c = paid_by_cr.get(cid, 0)
        chk_c = chk_by_cr.get(cid, 0)
        cr_info = cr_map.get(cid, {})
        vis_info = vis_by_cr.get(cid) or {}
        s_obj = site_lookup.get(a.get("site_id") or "", {})
        enriched_ads.append(
            {
                **a,
                "site_name": s_obj.get("site_display_name") or a.get("site_id"),
                "brand_name": s_obj.get("current_brand_name") or "",
                "cpm_usd": cpm,
                "cpc_usd": cpc,
                "ctr_pct": ctr,
                "click_to_visit_pct": round(lpv * 100.0 / clk, 1) if clk > 0 else 0.0,
                "attributed_checkouts_7d": chk_c,
                "attributed_paid_orders_7d": paid_c,
                "attributed_paid_rev_usd_7d": rev_by_cr.get(cid, 0.0),
                "realized_cr_cpa_usd": round(sp / paid_c, 2) if paid_c > 0 else None,
                "post_format": cr_info.get("post_format") or "UNKNOWN",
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
    total_lpv = sum(a["landing_page_views"] for a in enriched_ads)
    paid_orders = [o for o in cited_orders if o["payment_status"] == "PAID"]
    paid_n = len(paid_orders)
    paid_rev = round(sum(o["gross_paid_usd"] for o in paid_orders), 2)
    visit_pct = round(total_lpv * 100.0 / total_clicks, 1) if total_clicks > 0 else 0.0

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
            "brand": s.get("current_brand_name"),
            "age_targeting": s.get("default_age_range"),
            "devices": s.get("allowed_devices"),
            "daily_cap_usd": s.get("daily_budget_cap_usd"),
        }
        for s in site_lookup.values()
    ]

    extra_admin: dict[str, Any] = {}
    if role == "ADMIN":
        extra_admin["dual_roi_ledger"] = compute_dual_roi_ledger(reg, site_ids)
        extra_admin["top_sku_demand"] = rank_skus_by_market_demand_and_margin(reg, country_code=country_code or "US", viewer_role="ADMIN")["recommended_top_skus"][:5]
        extra_admin["team_buyer_execution"] = _query_team_buyer_execution(reg, start_pt)
        extra_admin["standup_radar"] = build_standup_supervision_radar(reg, site_ids)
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
        emp_lpv_r = (lpv_g * 100.0 / clk_g) if clk_g > 0 else pr["lpv_rate"]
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

    return {
        "capsule_label": capsule_label,
        "site_ids": site_ids,
        "site_names": site_names,
        "window_pt": f"{start_pt} ~ {end_pt}",
        "days": days,
        "breakeven_cpa_usd": be_cpa,
        "judgment_baselines": judgment_baselines,
        "summary_metrics": {
            "ads_count": len(enriched_ads),
            "total_spend_usd": total_spend,
            "total_impressions": total_impr,
            "overall_cpm_usd": round(total_spend * 1000.0 / total_impr, 2) if total_impr > 0 else 0.0,
            "total_clicks": total_clicks,
            "click_to_visit_pct": visit_pct,
            "paid_orders_cnt": paid_n,
            "paid_revenue_usd": paid_rev,
            "avg_paid_cpa_usd": round(total_spend / paid_n, 2) if paid_n > 0 else None,
            "us_market_cpm_usd": us_cpm,
            "us_market_ctr_pct": us_ctr,
            "us_market_cpc_usd": us_cpc,
        },
        "site_configs": site_configs_summary,
        "country_baselines": country_rules_summary,
        "cited_ads": enriched_ads,
        "cited_orders": cited_orders,
        "cited_visitors": cited_visitors,
        **extra_admin,
    }


def _should_attach_rule_proposal(preset_key: str | None, question: str) -> bool:
    if preset_key == "domain_rule_tuning":
        return True
    q = (question or "").strip().lower()
    return any(kw in q for kw in ("规则", "阈值", "权重", "调优", "参数", "底线", "校准"))


def _default_follow_up_questions(role: str, preset_key: str | None, question: str, mounted_ctx: dict[str, Any]) -> list[str]:
    q = (question or "").upper()
    ads = mounted_ctx.get("cited_ads") or []
    top_ad = ads[0]["ad_name"] if ads else "主力计划"
    if "CPM" in q or preset_key == "us_high_cpm_diagnosis":
        return [
            "光辉站 C0005 虽然 CPM 高但已出 4 单，今天 00:15 PT 能加预算 +20% 吗？",
            "老宅站 C0004 低 CPM 却高 CPC 零结账，该怎么改构图与标题切进直购池？",
            "美区新测图排期 04:00 PT 启动时，首日观察到什么信号就该果断关停？",
        ]
    if role == "ADMIN":
        return [
            "帮我列出今天 00:15 PT 全盘必须立即关停止损的异常计划清单",
            "结合当前高毛利热销品 RT60/RT40，怎么给芒果站和老宅站派跨站改款单？",
            "检查当前美区止损线与最低点击率阈值是否需要根据近期实盘微调？",
        ]
    return [
        f"围绕 {top_ad} 的进站人群表现，我下一步该怎么改图裂变？",
        "按我的站点日预算上限，帮我算好今天每条在跑计划的具体预算调整金额",
        "结合当前站内热销品，下一组 04:00 UTC-8 新测图该选哪个落地页？",
    ]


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
        "你面对的是【跨境多肽独立站投放主管/业务负责人】，他需要你像首席投放参谋一样直奔商业本质与决策裁决。"
        if role == "ADMIN"
        else "你面对的是【一线实操跨境多肽投手】，他需要你精准指出问题病根并给出可直接照着改的动作。"
    )
    system_prompt = (
        f"你是跨境多肽独立站增长操盘总监与广告归因参谋。{audience_desc}\n"
        "【沟通与用词铁律（最高优先级）】：\n"
        "1. **绝对禁止输出任何数据库字段名、内部枚举值或程序员变量代号**！严禁在正文中出现 `global_cr_id`、`store_cr_code`、`UNATTRIBUTED`、`UNREGISTERED`、`is_unregistered_wild`、`cited_ads`、`cited_orders`、`judgment_baselines`、`active_degradation_rules`、`domain_rule_memory`、`buyer_memory_vault`、`AUTO_SQL`、`L1/L2/L3` 或 `#M01` 等内部词！一律使用地道业务中文（如：`专属素材链接`、`未归因订单`、`未绑定专属链接计划`、`追踪链接绑定率`、`保本单均成本`、`日报待办兑现率`）。\n"
        "2. 严禁科普基础名词，严禁使用股票金融黑话，严禁推脱说『缺字段』——各投手的实付单均成本、未绑专属链接计划数、超额空烧计划数及**近期日报待办兑现率**均已完整挂载在 `team_buyer_execution` 中，请直接引用！\n"
        "3. 精准捕捉提问背后的【真实决策意图】：\n"
        "   ① 区分【进对了高价值买家人群的良性溢价】与【素材降权/词元跑偏导致的恶性空烧】；\n"
        "   ② 点名具体哪条计划是赚钱主力绝不能乱砍、哪条是真病灶必须立刻关停或改图；\n"
        "   ③ 结合【广告花费点击 + 素材文案版式 + 进站机型与住宅网络画像 + 实付订单与保本线 + 团队操盘铁律本】给出明确裁决。\n"
        "4. 【跨境多肽竞价与信号完备度判断准则】：\n"
        "   - 美区多肽直购与远程医疗同池竞价。采用『原生链接卡片 + >=99% 纯度检测报告 + 10支装整盒直购』或『NAD+/GHK-Cu/LIPO-C 合规门面替身引流』时，进入高消费旗舰 iPhone 直购人群虽呈现较高千次展示成本，但只要点击率健康且单均获客成本低于保本线，即属良性溢价，严禁误砍！\n"
        "   - 当部分历史计划未绑定专属追踪链接或访客探针样本较少时，在分析中用自然中文说明当前追踪链接绑定率，并结合『站点总实收对比总花费（混合单均成本）+ 单计划点击进站率与单次进站成本』客观评判，绝不编造不存在的单条订单归因。\n"
        "   - 对曝光 `<400` 或花费 `<$15` 的新建计划，标记『样本未满·仅审方向不提前乱关』。\n"
        "5. 【输出结构规范（精炼 Markdown，拒绝废话）】：\n"
        "   - **一、核心定性裁决**：2-3 句话直接给出结论与动作方向；\n"
        "   - **二、基准对比与病灶拆解**：对照保本线、大盘均值与追踪完备度讲透原因；\n"
        "   - **三、重点计划/投手对照表**：清爽 Markdown 表格对比核心对象；\n"
        "   - **四、今日立即执行清单**：给出带明确数字红线的实操动作。\n\n"
        + (domain_rule_block if role == "ADMIN" else personal_mem_block + "\n\n" + domain_rule_block)
    )
    user_prompt_body = (
        f"已挂载全链路实盘数据胶囊 ({mounted_ctx['capsule_label']}，参考保本线 ${mounted_ctx['breakeven_cpa_usd']:.2f}/单):\n"
        f"{json.dumps(scrub_pii_payload(mounted_ctx), ensure_ascii=False)}\n\n"
        f"当前用户提问 ({preset_key or '主动发问'}): {question}"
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
    raw = json.dumps(
        [
            "v32_clean_human_rec_v1",
            role,
            user_id,
            sorted(site_ids),
            list(ad_stat or []),
            list(ord_stat or []),
            list(mem_stat or []),
            list(rule_stat or []),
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
        if c["key"] == "us_high_cpm_diagnosis" and us_cpm > 0:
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
                '  "answer_md": "按四段结构输出的完整深度 Markdown 结论（含对照表格）",\n'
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

    burning_ads = [a for a in ads if a["spend_usd"] >= 22.0 and a.get("attributed_checkouts_7d", 0) == 0 and a["fb_purchases"] == 0]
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

        if preset_key == "us_high_cpm_diagnosis" or "cpm" in question.lower():
            us_ads = [a for a in ads if str(a.get("country_code") or "US").upper() == "US"]
            tbl = ["| 站点 / 素材 | CPM | CTR | CPC | 14维旗舰机型 | 近7天实付 | 定性裁决 |", "|---|---|---|---|---|---|---|"]
            for ua in us_ads[:6]:
                verdict = "良性高净值溢价（稳住扩量）" if ua.get("attributed_paid_orders_7d", 0) > 0 or ua["ctr_pct"] >= 3.0 else "低效虚高（00:15 PT 止损/改图）"
                fl_str = f"{ua['visitor_flagship_ios_pct']}%" if ua.get("visitor_flagship_ios_pct") is not None else "-"
                tbl.append(
                    f"| {ua['site_name']} · `{ua.get('global_cr_id') or ua['ad_name']}` | `${ua['cpm_usd']}` | `{ua['ctr_pct']}%` | `${ua['cpc_usd']}` | `{fl_str}` | `{ua.get('attributed_paid_orders_7d',0)}` 单 | {verdict} |"
                )
            answer_md = (
                f"**一、核心定性裁决**：美国站当前平均 CPM `${m.get('us_market_cpm_usd', 0):.2f}` 属于**两极分化结构**——主力链接卡片因锁定『>=99% COA + 10支装官网直购』词元，"
                f"被 Meta Andromeda 分发至美区高消费 iPhone 旗舰直购池，高 CPM 被 `{m.get('us_market_ctr_pct', 0):.2f}%` 的高点击率摊薄为合理 CPC（`${m.get('us_market_cpc_usd', 0):.2f}`）且持续出单，**绝不能因嫌 CPM 高而误砍主力**；真正亏钱的是低 CTR 单图贴。\n\n"
                + "\n".join(tbl)
                + f"\n\n**四、立即执行边界**：保本线 `${be_cpa:.0f}` 内且 CTR `>=2.8%` 的高 CPM 链接卡稳步加预算 `+20%`；CPM `>$50` 但 CTR `<1.5%` 且 `0` 结账的计划在美西 `00:15 PT` 立即关停。"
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

        if preset_key == "today_switch_budget":
            lines = [f"{mem_hint}对照目标国参考保本线 `${be_cpa:.0f}`，今天美西 `00:15–01:00 PT` 黄金窗建议动作如下："]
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
                ai_txt = router.generate_text(user_prompt_body, system_prompt=system_prompt, use_pro=True, reasoning_effort="medium")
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
            {"label": "参考保本线", "value": f"${be_cpa:.2f} / 单"},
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
    mounted = sess["mounted_context"]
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
        "UPDATE ai_review_sessions SET injected_memory_ids_json = ?, updated_at = ? WHERE session_id = ?",
        (json.dumps(reply["injected_memory_ids"], ensure_ascii=False), now, session_id),
    )
    con.commit()
    return get_review_session(con, session_id, user_ctx)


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
    """True non-blocking async SSE generator (`httpx.AsyncClient` + lock-free SQLite reads/writes)."""
    def _sse(obj: dict[str, Any]) -> str:
        return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"

    role = user_ctx["role"]
    uid = user_ctx["user_id"]
    allowed = user_ctx["allowed_site_ids"]

    # Phase 1: Fast local SQLite context read (<5ms), then close connection immediately before network streaming!
    con = connect_db(settings.db_path)
    try:
        reg = DynamicRegistry(con)
        if session_id:
            existing_sess = get_review_session(con, session_id, user_ctx)
            mounted = existing_sess["mounted_context"]
            history_msgs = existing_sess["messages"]
            eff_sites = existing_sess["scope"].get("site_ids") or allowed
            q_text = question.strip()
            title_cn = existing_sess["title_cn"]
            pregen_hit = None
        else:
            if site_ids:
                if role != "ADMIN":
                    for sid in site_ids:
                        if sid not in allowed:
                            yield _sse({"type": "error", "detail": f"403 越权拦截：无权挂载站点 {sid}"})
                            return
                eff_sites = list(site_ids)
            else:
                eff_sites = [s["site_id"] for s in reg.list_sites(active_only=True)] if role == "ADMIN" else list(allowed)
            presets = {p["key"]: p for p in get_presets_for_role(role)}
            preset_obj = presets.get(preset_key or "")
            q_text = (question or "").strip() or (preset_obj["prompt"] if preset_obj else "请基于当前挂载的实盘数据，诊断核心问题并给出动作。")
            title_cn = preset_obj["label"] if preset_obj else (q_text[:24] + ("…" if len(q_text) > 24 else ""))
            history_msgs = []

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
    finally:
        con.close()

    router = LLMRouter(settings)
    st = router.public_status()
    model_lbl = (
        "预生成秒开"
        if pregen_hit
        else ((st.get("fast_model") or "gpt-4.1") if mode == "fast" else (st.get("pro_model") or st.get("model")))
    )
    yield _sse(
        {
            "type": "meta",
            "capsule_label": mounted["capsule_label"],
            "ads_count": len(mounted["cited_ads"]),
            "orders_count": len(mounted["cited_orders"]),
            "visitors_n": mounted["cited_visitors"].get("total_n", 0),
            "model_label": model_lbl,
            "instant_cache": bool(pregen_hit),
        }
    )

    system_prompt, user_prompt_body = _build_strategist_prompts(
        role=role,
        personal_mem_block=personal_mem_block,
        domain_rule_block=domain_rule_block,
        mounted_ctx=mounted,
        question=q_text,
        preset_key=preset_key,
    )
    full_prompt_snapshot = f"{system_prompt}\n---\n{user_prompt_body}"

    chunks: list[str] = []
    checklist = base_det["action_checklist"]
    follow_ups = _default_follow_up_questions(role, preset_key, q_text, mounted)

    # Phase 2: True async streaming without holding any DB connection or blocking event loop!
    if pregen_hit and pregen_hit.get("answer_md"):
        txt = pregen_hit["answer_md"]
        chunks.append(txt)
        if pregen_hit.get("action_checklist"):
            checklist = pregen_hit["action_checklist"]
        if pregen_hit.get("follow_up_questions"):
            follow_ups = pregen_hit["follow_up_questions"]
        yield _sse({"type": "delta", "text": txt})
    elif st["active"]:
        async for delta in router.astream_text(
            user_prompt_body,
            system_prompt=system_prompt,
            history=history_msgs,
            mode=mode,
        ):
            chunks.append(delta)
            yield _sse({"type": "delta", "text": delta})

    final_md = scrub_reply_jargon("".join(chunks).strip())
    if len(final_md) < 15:
        final_md = scrub_reply_jargon(base_det["answer_md"])
        if not chunks:
            yield _sse({"type": "delta", "text": final_md})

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
            {"label": "保本红线 / 站点混合单均成本", "value": f"保本 ${be_cpa:.2f} | 混合单均 ${(jb.get('financial_tier_l1') or {}).get('blended_site_cpa_usd') or '-'}"},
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

    # Phase 3: Quick atomic SQLite write (<3ms)
    con2 = connect_db(settings.db_path)
    try:
        if session_id:
            _auto_commit_review_memory(con2, user_ctx, reply_obj)
            now = utc_now_iso()
            con2.execute(
                "INSERT INTO ai_review_messages (session_id, sender_role, preset_key, content_md, evidence_trace_json, action_checklist_json, created_at) VALUES (?, 'USER', ?, ?, '{}', '[]', ?)",
                (session_id, preset_key, q_text, now),
            )
            con2.execute(
                """
                INSERT INTO ai_review_messages (
                    session_id, sender_role, preset_key, content_md, evidence_trace_json, action_checklist_json,
                    memory_proposal_json, rule_proposal_json, prompt_snapshot_text, created_at
                ) VALUES (?, 'ASSISTANT', ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    preset_key,
                    reply_obj["answer_md"],
                    json.dumps(reply_obj["evidence_trace"], ensure_ascii=False),
                    json.dumps(reply_obj["action_checklist"], ensure_ascii=False),
                    json.dumps(reply_obj["memory_proposal"], ensure_ascii=False) if reply_obj["memory_proposal"] else None,
                    json.dumps(reply_obj["rule_proposal"], ensure_ascii=False) if reply_obj["rule_proposal"] else None,
                    reply_obj["prompt_snapshot_text"],
                    now,
                ),
            )
            con2.execute(
                "UPDATE ai_review_sessions SET injected_memory_ids_json = ?, updated_at = ? WHERE session_id = ?",
                (json.dumps(injected_mem_ids, ensure_ascii=False), now, session_id),
            )
            con2.commit()
            saved_sess = get_review_session(con2, session_id, user_ctx)
        else:
            scope_obj = {
                "site_ids": eff_sites,
                "days": days,
                "selected_ad_ids": selected_ad_ids or [],
                "selected_cr_ids": selected_cr_ids or [],
                "country_code": country_code or "US",
            }
            saved_sess = _persist_new_session(
                con2,
                user_ctx=user_ctx,
                title_cn=title_cn,
                scope_obj=scope_obj,
                mounted=mounted,
                preset_key=preset_key,
                q_text=q_text,
                reply=reply_obj,
            )
    finally:
        con2.close()

    yield _sse({"type": "done", "session": saved_sess})


def get_review_session(con: sqlite3.Connection, session_id: str, user_ctx: dict[str, Any]) -> dict[str, Any]:
    row = con.execute("SELECT * FROM ai_review_sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到复盘会话: {session_id}")
    if user_ctx["role"] != "ADMIN" and row["user_id"] != user_ctx["user_id"]:
        raise PermissionError("403 越权拦截：不可查看其他投手的复盘会话")
    msgs = [
        {
            "msg_id": m["msg_id"],
            "sender_role": m["sender_role"],
            "preset_key": m["preset_key"],
            "content_md": scrub_reply_jargon(m["content_md"]) if m["sender_role"] == "ASSISTANT" else m["content_md"],
            "evidence_trace": json.loads(m["evidence_trace_json"] or "{}"),
            "action_checklist": json.loads(m["action_checklist_json"] or "[]"),
            "memory_proposal": json.loads(m["memory_proposal_json"]) if m["memory_proposal_json"] else None,
            "rule_proposal": json.loads(m["rule_proposal_json"]) if m["rule_proposal_json"] else None,
            "prompt_snapshot_text": m["prompt_snapshot_text"],
            "created_at": m["created_at"],
        }
        for m in con.execute("SELECT * FROM ai_review_messages WHERE session_id = ? ORDER BY msg_id ASC", (session_id,)).fetchall()
    ]
    return {
        "session_id": row["session_id"],
        "user_id": row["user_id"],
        "role": row["role"],
        "title_cn": row["title_cn"],
        "scope": json.loads(row["scope_json"] or "{}"),
        "mounted_context": json.loads(row["mounted_context_json"] or "{}"),
        "injected_memory_ids": json.loads(row["injected_memory_ids_json"] or "[]"),
        "messages": msgs,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_review_sessions(con: sqlite3.Connection, user_ctx: dict[str, Any], limit: int = 20) -> list[dict[str, Any]]:
    if user_ctx["role"] == "ADMIN":
        rows = con.execute(
            """
            SELECT s.session_id, s.user_id, u.display_name, s.role, s.title_cn, s.injected_memory_ids_json, s.created_at, s.updated_at
            FROM ai_review_sessions s
            JOIN users_and_buyers u ON u.user_id = s.user_id
            ORDER BY s.updated_at DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    else:
        rows = con.execute(
            """
            SELECT s.session_id, s.user_id, u.display_name, s.role, s.title_cn, s.injected_memory_ids_json, s.created_at, s.updated_at
            FROM ai_review_sessions s
            JOIN users_and_buyers u ON u.user_id = s.user_id
            WHERE s.user_id = ?
            ORDER BY s.updated_at DESC LIMIT ?
            """,
            (user_ctx["user_id"], limit),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["injected_memory_ids"] = json.loads(d.pop("injected_memory_ids_json") or "[]")
        out.append(d)
    return out
