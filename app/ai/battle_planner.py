"""Knowledge-Vault-Driven AI Chief Media-Buying Strategist & Daily Battle Planner (`app/ai/battle_planner.py`).

Two-Stage Decoupled Architecture:
- Stage 1 (Time-Accumulated Learning): Handled strictly inside `knowledge_calibrator.py`, `memory_vault.py`, and `rubric_calibrator.py`.
  `battle_planner.py` NEVER aggregates raw historical snapshot/order/visitor logs directly!
- Stage 2 (Online Prescription & Budget Synthesis):
  Reads ONLY:
    1) The 4-Layer Hybrid AI Knowledge Vault (`creative_slot_posteriors`, `contrastive_case_vault`, `whatsapp_voc_insights`,
       `domain_rule_memory`, `buyer_memory_vault`, and `bayes_creative_recommender` disjoint 80/20 prescriptions);
    2) Today's Instantaneous Site Board State (`sites`, `country_market_rules`, and live slot state in `det_bp`).
  Synthesizes via `gemini-4-carbon` (`pro_reasoning_effort = "medium"`) with an ironclad Python post-LLM budget safety cage.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.bayes_creative_recommender import (
    generate_creative_prescriptions,
    list_site_prescriptions,
)
from ..engines.knowledge_calibrator import ensure_knowledge_vault_initialized
from ..settings import AppSettings
from ..utils.tz_clock import today_pt_str
from .llm_router import LLMRouter
from .memory_vault import (
    build_domain_rules_prompt_block,
    build_personal_memory_prompt_block,
)
from .prompt_guardrails import (
    GUARD_EPISTEMIC_HONESTY_CN,
    GUARD_OPERABILITY_AND_48H_CN,
    GUARD_PEPTIDE_AD_COMPLIANCE_CN,
    GUARD_PLAIN_CHINESE_CN,
    build_role_finance_guard,
)

CHIEF_STRATEGIST_SYSTEM_PROMPT = (
    "你是跨境多肽独立站矩阵的站点每日投流作战参谋。\n"
    "请基于该站点在投活户实盘表现、站点日预算硬上限、80/20 防撞处方单与团队操盘铁律本，"
    "输出今日 `00:15 UTC-8` 切日调优与 `04:00 UTC-8` 上新排期 JSON。\n\n"
    "【仓位结构与预算硬约束】：\n"
    "1. 严格遵守站点日预算上限锁：所有保留组与新增测试组的日预算总和绝对不得超过输入给定的站点日上限。\n"
    "2. 样本量与动态预警线标尺：单组 ABO 测试日预算锚定本国预警线的 `0.35x–0.55x` 区间（按站点总预算上限动态缩放并预留 10%–20% 弹性），"
    "确保 48 小时保护窗内积累足够有效进站样本；无已验证赢家时主力 CBO 保持 `$0`，预算集中给 1-1-1 独立 ABO 测新；"
    "当站点上限充足且副仓允许时，将波多黎各 (PR) 拆为独立 ABO 系列避免低价流量吸干美区主力预算。\n"
    "3. 已有跑赢预警线的验证赢家时，主力仓承接 60%–70% 预算（单日上调不超过 20%），剩余配额用于独立 ABO 80/20 测新。\n"
    "4. 跨站视觉排他与双市场分工：每组新建测试严格沿用输入分配好的四维防撞皮相与推荐在售 SKU；"
    "美区 (US) 主打质量与 `>=99% HPLC COA` 检测背书、10 支西林瓶/彩盖盒直购；波多黎各 (PR) 主打岛内平价与 `7–11` 个工作日直邮时效（满 `$285` 免运费、零岛屿附加费）。\n"
    "5. Meta 后台字段严格使用官方简体中文界面词：『销量 (Sales)』、『赋能型广告系列预算』、『转化发生的位置』、『成效目标』、"
    "『切换到原始受众选项』、『手动版位』、『单图片或视频』、『多广告主广告』、『进阶赋能型创意』、『去逛逛』、『网站网址 (Website URL)』、『网址参数 (URL parameters)』。\n\n"
    f"{GUARD_PLAIN_CHINESE_CN}\n\n"
    f"{build_role_finance_guard('BUYER')}\n\n"
    f"{GUARD_OPERABILITY_AND_48H_CN}\n\n"
    f"{GUARD_PEPTIDE_AD_COMPLIANCE_CN}\n\n"
    f"{GUARD_EPISTEMIC_HONESTY_CN}\n\n"
    "严格返回合法 JSON 对象。"
)


def compute_battle_plan_signature(
    con: sqlite3.Connection,
    site_id: str,
    det_bp: dict[str, Any],
) -> str:
    """Compute a fast `<2ms` signature over Knowledge Vault state + instantaneous site board state."""
    post_stat = con.execute(
        "SELECT COUNT(*) AS n, COALESCE(MAX(last_recomputed_at), '') AS ts, ROUND(COALESCE(SUM(alpha_post), 0), 3) AS asum FROM creative_slot_posteriors"
    ).fetchone()
    voc_stat = con.execute(
        "SELECT COUNT(*) AS n, COALESCE(SUM(hit_count), 0) AS h FROM whatsapp_voc_insights WHERE status = 'APPROVED_ACTIVE'"
    ).fetchone()
    rule_stat = con.execute(
        "SELECT COUNT(*) AS n, COALESCE(MAX(updated_at), '') AS ts FROM domain_rule_memory WHERE status = 'ACTIVE'"
    ).fetchone()
    sig_payload = {
        "v": "v42_dual_cap_ondemand_rx",
        "site_id": site_id,
        "cap": det_bp.get("effective_budget_cap_usd") or det_bp.get("daily_budget_cap_usd"),
        "default_cap": det_bp.get("default_daily_budget_cap_usd"),
        "override_cap": det_bp.get("admin_override_budget_cap_usd"),
        "sec_cap": det_bp.get("secondary_geo_cap_usd"),
        "be_cpa": det_bp.get("breakeven_cpa_usd"),
        "has_win": det_bp.get("has_proven_winner"),
        "occ_slots": det_bp.get("occupied_abo_slots"),
        "pause_n": len(det_bp.get("pause_immediately_ads") or []),
        "scale_n": len(det_bp.get("scale_plus20_winners") or []),
        "prot_n": len(det_bp.get("protected_surviving_ads") or []),
        "kb_post": [int(post_stat["n"] or 0), str(post_stat["ts"] or ""), float(post_stat["asum"] or 0.0)],
        "kb_voc": [int(voc_stat["n"] or 0), int(voc_stat["h"] or 0)],
        "kb_rules": [int(rule_stat["n"] or 0), str(rule_stat["ts"] or "")],
    }
    raw = json.dumps(sig_payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _build_clean_chinese_site_brief(
    reg: DynamicRegistry,
    site_obj: dict[str, Any],
    det_bp: dict[str, Any],
    *,
    viewer_role: str = "BUYER",
) -> tuple[str, dict[str, Any]]:
    """Backwards-compatible wrapper assembling the clean Chinese Knowledge-Vault + Board brief."""
    return _assemble_kb_and_board_brief(
        None, reg, site_obj, det_bp, refresh_prescriptions=False, allow_rx_llm=False, viewer_role=viewer_role
    )


def _assemble_kb_and_board_brief(
    settings: AppSettings | None,
    reg: DynamicRegistry,
    site_obj: dict[str, Any],
    det_bp: dict[str, Any],
    *,
    refresh_prescriptions: bool = False,
    allow_rx_llm: bool = False,
    viewer_role: str = "BUYER",
) -> tuple[str, dict[str, Any]]:
    """Assemble the daily briefing strictly from the 4-Layer Knowledge Vault + Today's Instantaneous Board State."""
    con = reg.con
    is_admin = str(viewer_role or "").strip().upper() == "ADMIN"
    ensure_knowledge_vault_initialized(con)

    sid = str(site_obj["site_id"])
    buyer_code = str(det_bp.get("primary_buyer_code") or site_obj.get("primary_buyer_code") or "BY").strip()
    buyer_name = str(det_bp.get("primary_buyer_name") or site_obj.get("primary_buyer_name") or "投手").strip()
    buyer_uid = str(det_bp.get("primary_buyer_id") or site_obj.get("primary_buyer_id") or "").strip()
    if not buyer_uid:
        u_hit = con.execute(
            "SELECT user_id FROM site_buyer_assignments WHERE site_id = ? AND effective_to_gmt IS NULL AND assignment_role = 'PRIMARY_BUYER' LIMIT 1",
            (sid,),
        ).fetchone()
        buyer_uid = str(u_hit["user_id"]) if u_hit else "u_admin"

    site_name = str(site_obj.get("site_display_name") or sid)
    brand = str(site_obj.get("current_brand_name") or "VialCove")
    domain = str(site_obj.get("active_clean_domain") or "")
    default_cap = float(site_obj.get("default_daily_budget_cap_usd") or site_obj.get("daily_budget_cap_usd") or det_bp.get("daily_budget_cap_usd") or 180.0)
    override_cap = site_obj.get("admin_override_budget_cap_usd")
    site_cap = float(override_cap) if (override_cap is not None and str(override_cap).strip() != "") else default_cap
    sec_cap = float(site_obj.get("secondary_geo_cap_usd") or det_bp.get("secondary_geo_cap_usd") or 35.0)
    age_range = str(site_obj.get("default_age_range") or "30-65+")
    has_cloak = bool(site_obj.get("has_cloak_enabled", 1))
    mmdd = today_pt_str()[5:].replace("-", "")

    us_rule = reg.get_country_rule("US")
    pr_rule = reg.get_country_rule("PR")
    be_us = float(det_bp.get("breakeven_cpa_usd") or us_rule.get("fallback_breakeven_cpa") or 117.05)
    be_pr = float(pr_rule.get("fallback_breakeven_cpa") or 98.0)
    target_us = round(be_us * 0.85, 2)

    freed_slots = max(0, int(det_bp.get("freed_abo_slots") if det_bp.get("freed_abo_slots") is not None else 3))
    us_rx_count = max(1, min(4, freed_slots if freed_slots > 0 else 3))
    want_pr = (not bool(det_bp.get("has_proven_winner"))) and site_cap >= 110.0 and sec_cap >= 15.0

    # V4 On-Demand AI Paradigm: NEVER auto-generate creative prescriptions on page load, daily cutoff, or plan recalculation!
    # Read ONLY already-issued prescriptions if present; manual click on [手动生成素材灵感] generates new ones.
    us_rx_bundle = list_site_prescriptions(
        settings, con, site_id=sid, user_id=buyer_uid, country_code="US", viewer_role="ADMIN", auto_generate_if_empty=False, allow_llm_on_empty=False
    )
    pr_rx_bundle = (
        list_site_prescriptions(
            settings, con, site_id=sid, user_id=buyer_uid, country_code="PR", viewer_role="ADMIN", auto_generate_if_empty=False, allow_llm_on_empty=False
        )
        if want_pr
        else {"prescriptions": []}
    )

    us_rxs = (us_rx_bundle.get("prescriptions") or [])[:us_rx_count]
    pr_rxs = (pr_rx_bundle.get("prescriptions") or [])[:1]

    # Next available Cxxxx slot labels (read strictly from creatives_vault metadata)
    existing_codes_cnt = int(
        con.execute(
            "SELECT COUNT(*) AS n FROM creatives_vault WHERE site_id = ? AND store_cr_code LIKE 'C00%' AND COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'",
            (sid,),
        ).fetchone()["n"]
        or 0
    )
    code_slots = [f"C{existing_codes_cnt + 1 + i:04d}" for i in range(max(4, us_rx_count + 1))]

    # Layer 2 Posterior Summary Lines
    l2_rows = con.execute(
        """
        SELECT country_code, hook_tag, selling_point_tag, settled_runs_n, realized_cps_usd,
               cash_poas_ratio, alpha_post, beta_post, adlib_longevity_boost, voc_demand_boost
        FROM creative_slot_posteriors
        WHERE hierarchy_level = 2 AND country_code IN ('US', 'PR')
        ORDER BY country_code DESC, (alpha_post / (alpha_post + beta_post)) DESC
        LIMIT 8
        """
    ).fetchall()
    # Battle plans are cached per (site_id, settlement_date_pt) and shared with BUYER views:
    # always generate & store buyer-safe text (zero cash_poas_ratio / COGS / margin leaks).
    posterior_lines = []
    for r in l2_rows:
        mean_pct = round(float(r["alpha_post"]) / (float(r["alpha_post"]) + float(r["beta_post"])) * 100.0, 1)
        cps_s = f" · 实收单均成本 ${float(r['realized_cps_usd']):.2f}" if r["realized_cps_usd"] is not None else ""
        posterior_lines.append(
            f"- [{r['country_code']}] 骨架『{r['hook_tag']} + {r['selling_point_tag']}』：结案权重 {float(r['settled_runs_n']):g} 组 · 后验胜率 {mean_pct}%{cps_s}（长寿热度 +{float(r['adlib_longevity_boost']):.2f} / 客服原声 +{float(r['voc_demand_boost']):.2f}）"
        )

    # Layer 3 Contrastive Cases & WhatsApp VoC Lines
    case_rows = con.execute(
        "SELECT country_code, polarity, title_cn, lesson_summary_cn FROM contrastive_case_vault ORDER BY updated_at DESC LIMIT 5"
    ).fetchall()
    case_lines = [f"- [{c['country_code']}·{c['polarity']}] {c['title_cn']}：{c['lesson_summary_cn']}" for c in case_rows]

    voc_rows = con.execute(
        "SELECT country_code, objection_category, customer_raw_quote, distilled_ad_hook_cn, hit_count FROM whatsapp_voc_insights WHERE status = 'APPROVED_ACTIVE' ORDER BY hit_count DESC, voc_id DESC LIMIT 5"
    ).fetchall()
    voc_lines = [
        f"- [{v['country_code']} 高频顾虑 ×{v['hit_count']}] 「{v['customer_raw_quote'][:70]}」→ 转化钩子：{v['distilled_ad_hook_cn']}"
        for v in voc_rows
    ]

    # Layer 4 Team Playbook & Buyer Personal Memory
    playbook_block = build_domain_rules_prompt_block(con, limit=8)
    personal_mem_block, _ = build_personal_memory_prompt_block(con, buyer_uid, limit=5)

    # Assigned 80/20 Disjoint Prescriptions Summary
    rx_lines = []
    for idx, rx in enumerate(us_rxs):
        sk_codes = "/".join(s["sku_code"] for s in (rx.get("recommended_skus") or []) if isinstance(s, dict) and s.get("sku_code"))
        sl = rx["locked_skin_labels_cn"]
        cp = rx["ad_copy_pack"]
        rx_lines.append(
            f"- 美区槽位 #{idx+1}（探针 {code_slots[idx]} · 处方单 {rx['prescription_id']} · {rx['allocation_badge_cn']}）："
            f"钩子『{rx['recommended_hook_tag']}+{rx['recommended_selling_tag']}』 | 主推高毛利规格：{sk_codes} | "
            f"跨站排他三必改锁定：【机位：{sl['camera_angle_cn']}】+【载体：{sl['scene_carrier_cn']}】+【排布：{sl['vial_arrangement_cn']} · {sl['cap_palette_cn']}】 | "
            f"建议英文标题：{cp.get('headline')} | 主文案核心：{str(cp.get('primary_text') or '')[:140]}"
        )
    if pr_rxs:
        prx = pr_rxs[0]
        sk_pr = "/".join(s["sku_code"] for s in (prx.get("recommended_skus") or []) if isinstance(s, dict) and s.get("sku_code"))
        sl_pr = prx["locked_skin_labels_cn"]
        cp_pr = prx["ad_copy_pack"]
        rx_lines.append(
            f"- 波多黎各副仓槽位（处方单 {prx['prescription_id']} · 可独立生链或复用本站美区首推探针 {code_slots[0]}）："
            f"钩子『{prx['recommended_hook_tag']}+{prx['recommended_selling_tag']}』 | 规格：{sk_pr} | "
            f"跨站排他锁定：【{sl_pr['camera_angle_cn']} + {sl_pr['scene_carrier_cn']}】 | "
            f"波多黎各本地化文案：{str(cp_pr.get('primary_text') or '')[:140]}"
        )

    # Instantaneous Board Running Ads
    live_lines: list[str] = []
    for w in det_bp.get("scale_plus20_winners") or []:
        live_lines.append(
            f"- 【在跑验证赢家】{w['global_cr_id']}：已花费 ${w['spend_usd']:.2f}，实付 {w['paid_orders_cnt']} 单"
        )
    for p in det_bp.get("protected_surviving_ads") or []:
        live_lines.append(
            f"- 【48h保护期在跑组】{p['global_cr_id']}：当前日预算 ${p['daily_budget_usd']}/天，已花费 ${p['spend_usd']:.2f}（余 {p['hours_left_48h']}h 保护锁）"
        )
    for s in det_bp.get("pause_immediately_ads") or []:
        live_lines.append(
            f"- 【触发止损待关停】{s['ad_name']}（账户 {s['ad_account_id']}）：已花费 ${s['spend_usd']:.2f} · {s['verdict_badge_cn']}"
        )

    promos_raw = site_obj.get("active_promos_json")
    promos_desc = "官网明码标价阶梯直购"
    if promos_raw:
        try:
            po = json.loads(promos_raw) if isinstance(promos_raw, str) else promos_raw
            if isinstance(po, dict) and po.get("tiers"):
                promos_desc = "阶梯立减 " + " / ".join(str(x) for x in po["tiers"]) + f"（活动：{po.get('campaign_name') or '站内满减'}）"
        except ValueError:
            pass

    be_lbl = "保本单均线" if is_admin else "单均成本预警线"
    brief_md = f"""### 一、本站今日瞬时盘面状态（非历史滚动汇总）
- 站点：{site_name}（{sid}） | 主责投手：{buyer_name}（短码：{buyer_code}，日期后缀：{mmdd}）
- 对客品牌：{brand} | Meta 过审安全域名：{domain} | 斗篷防审：{'已开启（强制仅移动设备 + 关死进阶赋能型创意网站精选防爬白页）' if has_cloak else '常规'}
- 今日站点单日总预算硬上限：${site_cap:.2f}/天 | 次级市场（PR）副仓上限：${sec_cap:.2f}/天 | 默认年龄段：{age_range}
- 本站生效真实促销：{promos_desc}
- 市场成本标尺：美区（US）{be_lbl} ${be_us:.2f}（控本目标 ${target_us:.2f}，阶段一止损体检线 ${float(us_rule.get('stage1_spend_usd') or 22.0):.0f}）；波多黎各（PR）{be_lbl} ${be_pr:.2f}（阶段一体检线 ${float(pr_rule.get('stage1_spend_usd') or 15.0):.0f}）
- 当前盘面赢家与槽位：是否有已验证网站赢家={'是' if det_bp.get('has_proven_winner') else '否（主力 CBO 必须锁 $0）'} | 保护期已占槽位 {det_bp.get('occupied_abo_slots', 0)}/{det_bp.get('max_abo_slots', 3)} 组 | 今日空闲可建美区测试槽位：{freed_slots} 组
- 此刻在跑计划状态：
{chr(10).join(live_lines) if live_lines else '- 当前盘面 0 在跑测试组，从干净槽位新建起跑。'}

### 二、L2 分层经验贝叶斯槽位后验矩阵（知识库沉淀）
{chr(10).join(posterior_lines) if posterior_lines else '- 冷启动先验初始化完成（基准胜率 25.0%）。'}

### 三、L3 正负反差案例库与 WhatsApp 客服原声金矿（知识库沉淀）
{chr(10).join(case_lines) if case_lines else '- 尚无满 72h 新结案反差卡片，按合规直购基线执行。'}
{chr(10).join(voc_lines) if voc_lines else '- 暂无新增私域原声顾虑录入。'}

### 四、L4 团队操盘铁律与该投手个人长期记忆（知识库沉淀）
{playbook_block}
{personal_mem_block}

### 五、L1 跨站排他锁已签发的今日 80/20 素材处方单（必须逐一绑定到下方广告组）
{chr(10).join(rx_lines)}
"""
    ctx = {
        "site_id": sid,
        "site_display_name": site_name,
        "buyer_code": buyer_code,
        "buyer_name": buyer_name,
        "buyer_uid": buyer_uid,
        "brand": brand,
        "domain": domain,
        "mmdd": mmdd,
        "site_cap": site_cap,
        "default_cap": default_cap,
        "override_cap": float(override_cap) if (override_cap is not None and str(override_cap).strip() != "") else None,
        "sec_cap": sec_cap,
        "age_range": age_range,
        "has_cloak": has_cloak,
        "be_us": be_us,
        "be_pr": be_pr,
        "target_us": target_us,
        "freed_slots": freed_slots,
        "code_slots": code_slots,
        "us_prescriptions": us_rxs,
        "pr_prescriptions": pr_rxs,
        "promos_desc": promos_desc,
    }
    return brief_md, ctx


def _build_kb_deterministic_plan(ctx: dict[str, Any], det_bp: dict[str, Any]) -> dict[str, Any]:
    """100% Knowledge-Vault-driven deterministic plan when external LLM is offline or disabled."""
    site_cap = float(ctx["site_cap"])
    sec_cap = float(ctx["sec_cap"])
    has_win = bool(det_bp.get("has_proven_winner"))
    prot_usd = float(det_bp.get("protected_abo_running_usd") or 0.0)
    freed_slots = max(0, int(ctx["freed_slots"]))
    bcode = ctx["buyer_code"]
    mmdd = ctx["mmdd"]
    sname = ctx["site_display_name"].split("·")[0].strip()
    codes = ctx["code_slots"]
    us_rxs = ctx["us_prescriptions"]
    pr_rxs = ctx["pr_prescriptions"]

    main_cbo_usd = float(det_bp.get("main_cbo_70pct_usd") or 0.0) if has_win else 0.0
    rem = max(0.0, site_cap - main_cbo_usd - prot_usd)

    pr_usd = 0.0
    if (not has_win) and site_cap >= 110.0 and sec_cap >= 15.0 and rem >= 85.0:
        pr_usd = float(min(sec_cap, max(20.0, math.floor(min(rem * 0.20, 35.0) / 5.0) * 5.0)))
        if pr_usd > sec_cap:
            pr_usd = sec_cap

    avail_us = max(0.0, rem - pr_usd)
    us_sets_cnt = min(freed_slots, max(len(us_rxs), min(3, freed_slots))) if freed_slots > 0 else 0
    us_per_set = 0.0
    if us_sets_cnt > 0 and avail_us >= 10.0:
        # Derive per-set budget mathematically from target_us * 0.42 clamped to site_cap utilization (~82%)
        cpa_based = ctx["target_us"] * 0.42
        cap_based = (min(avail_us, site_cap * 0.68) if not has_win else avail_us) / us_sets_cnt
        raw_per = min(cpa_based, cap_based)
        us_per_set = float(max(10.0, round(raw_per / 5.0) * 5.0)) if raw_per >= 12.0 else float(max(5.0, math.floor(avail_us / us_sets_cnt)))
        while us_sets_cnt > 0 and (us_sets_cnt * us_per_set + pr_usd + main_cbo_usd + prot_usd) > site_cap:
            if us_per_set > 15.0:
                us_per_set -= 5.0
            else:
                us_sets_cnt -= 1

    us_series = f"{bcode}_US_ABO_Test_{mmdd}"
    pr_series = f"{bcode}_PR_ABO_Feeder_{mmdd}"
    rows: list[dict[str, Any]] = []

    for i in range(us_sets_cnt):
        c_tok = codes[min(i, len(codes) - 1)]
        if i < len(us_rxs):
            rx = us_rxs[i]
            sk_list = [s["sku_code"] for s in (rx.get("recommended_skus") or []) if isinstance(s, dict) and s.get("sku_code")]
            sk_str = " / ".join(sk_list[:3])
            sl = rx["locked_skin_labels_cn"]
            skin_chips = [
                sl["camera_angle_cn"].split(" (")[0].strip(),
                sl["scene_carrier_cn"].split(" (")[0].strip(),
                sl["vial_arrangement_cn"].split(" (")[0].strip(),
                sl["cap_palette_cn"].split(" (")[0].strip(),
            ]
            rows.append(
                {
                    "prescription_id": rx["prescription_id"],
                    "allocation_bucket": rx["allocation_bucket"],
                    "series_and_budget_type": "新建广告组 · 按组设日预算",
                    "adset_standard_name": f"{bcode}_US_ABO_{c_tok}_SingleMedia_{mmdd}",
                    "daily_budget_usd": us_per_set,
                    "country_code": "US",
                    "target_geo_cn": f"美国 · 仅手机端 · {ctx['age_range']}",
                    "creative_and_probe_cn": f"{rx['recommended_hook_tag']} × {rx['recommended_selling_tag']}",
                    "hook_selling_label_cn": f"{rx['recommended_hook_tag']} × {rx['recommended_selling_tag']}",
                    "locked_skin_chips": [c for c in skin_chips if c],
                    "sku_codes_label": sk_str,
                    "visual_and_copy_mandate_cn": f"{' · '.join(skin_chips[:3])} · {sk_str}" if sk_str else " · ".join(skin_chips[:3]),
                }
            )
        else:
            rows.append(
                {
                    "prescription_id": "",
                    "allocation_bucket": "EXPLOIT_80" if i < max(1, us_sets_cnt - 1) else "EXPLORE_20",
                    "series_and_budget_type": "新建广告组 · 按组设日预算",
                    "adset_standard_name": f"{bcode}_US_ABO_{c_tok}_SingleMedia_{mmdd}",
                    "daily_budget_usd": us_per_set,
                    "country_code": "US",
                    "target_geo_cn": f"美国 · 仅手机端 · {ctx['age_range']}",
                    "creative_and_probe_cn": f"美区新图测试 #{i+1}（自选图或手动生成灵感）",
                    "hook_selling_label_cn": f"美区测图位 #{i+1}",
                    "locked_skin_chips": [],
                    "sku_codes_label": "",
                    "visual_and_copy_mandate_cn": "1 组 1 图，如需 AI 推荐构图请点击下方【手动生成素材灵感】",
                }
            )

    if pr_usd > 0:
        pr_code = codes[min(us_sets_cnt, len(codes) - 1)] if codes else "C0004"
        if pr_rxs:
            prx = pr_rxs[0]
            sl_p = prx["locked_skin_labels_cn"]
            sk_p_list = [s["sku_code"] for s in (prx.get("recommended_skus") or []) if isinstance(s, dict) and s.get("sku_code")]
            sk_p_str = " / ".join(sk_p_list[:3])
            skin_p_chips = [
                sl_p["camera_angle_cn"].split(" (")[0].strip(),
                sl_p["scene_carrier_cn"].split(" (")[0].strip(),
                sl_p["vial_arrangement_cn"].split(" (")[0].strip(),
                sl_p["cap_palette_cn"].split(" (")[0].strip(),
            ]
            rows.append(
                {
                    "prescription_id": prx["prescription_id"],
                    "allocation_bucket": prx["allocation_bucket"],
                    "series_and_budget_type": "波多黎各单独建系列 · 按组设日预算",
                    "adset_standard_name": f"{bcode}_PR_ABO_{pr_code}_SingleMedia_{mmdd}",
                    "daily_budget_usd": pr_usd,
                    "country_code": "PR",
                    "target_geo_cn": f"波多黎各 · 仅手机端 · {ctx['age_range']}",
                    "creative_and_probe_cn": f"{prx['recommended_hook_tag']} × {prx['recommended_selling_tag']}",
                    "hook_selling_label_cn": f"{prx['recommended_hook_tag']} × {prx['recommended_selling_tag']}",
                    "locked_skin_chips": [c for c in skin_p_chips if c],
                    "sku_codes_label": sk_p_str,
                    "visual_and_copy_mandate_cn": f"主打平价直邮不加运费 · {sk_p_str}" if sk_p_str else "主打平价直邮不加运费",
                }
            )
        else:
            rows.append(
                {
                    "prescription_id": "",
                    "allocation_bucket": "EXPLOIT_80",
                    "series_and_budget_type": "波多黎各单独建系列 · 按组设日预算",
                    "adset_standard_name": f"{bcode}_PR_ABO_{pr_code}_SingleMedia_{mmdd}",
                    "daily_budget_usd": pr_usd,
                    "country_code": "PR",
                    "target_geo_cn": f"波多黎各 · 仅手机端 · {ctx['age_range']}",
                    "creative_and_probe_cn": "波多黎各测图位（价格优势 × 物流时效）",
                    "hook_selling_label_cn": "波多黎各独立系列",
                    "locked_skin_chips": [],
                    "sku_codes_label": "",
                    "visual_and_copy_mandate_cn": "单独建系列主打平价直邮不加运费",
                }
            )

    tot = round(main_cbo_usd + prot_usd + us_sets_cnt * us_per_set + pr_usd, 2)
    new_cnt_tot = us_sets_cnt + (1 if pr_usd > 0 else 0)
    if new_cnt_tot == 0:
        headline_cn = f"在跑保护期已占满今日预算（共 ${tot:g} / 上限 ${site_cap:g}），今日无需新建组"
        rationale_cn = (
            f"1. 预算分配：当前已有 ${prot_usd:g} 保护期/刚开启广告组在跑，已用满或接近今日上限 ${site_cap:g}，无需重复新建组。\n"
            f"2. 操作纪律：新广告组跑满 2 天前先别改预算，专注盯紧下方在跑组的点击与站内转化即可。"
        )
    else:
        headline_cn = f"今日新建 {new_cnt_tot} 组新图测试（含在跑共 ${tot:g}），排期 04:00 起跑"
        rationale_cn = (
            f"1. 预算分配：目前在跑保护期 ${prot_usd:g}，剩余预算分给新图测款（美区 {us_sets_cnt} 组"
            + (f" + 波多黎各 1 组" if pr_usd > 0 else "")
            + f"），总花费控制在上限 ${site_cap:g} 以内。\n"
            f"2. 操作纪律：新广告组跑满 2 天前先别改预算；每组只放 1 张图，画面风格系统已自动错开不撞图。"
        )
    return {
        "headline_summary_cn": headline_cn,
        "dual_layer_rationale_cn": rationale_cn,
        "main_cbo_usd": main_cbo_usd,
        "adset_rows": rows,
        "meta_setup_steps": _build_default_meta_setup_steps(ctx, us_per_set=us_per_set, pr_usd=pr_usd),
    }


def _build_default_meta_setup_steps(ctx: dict[str, Any], *, us_per_set: float, pr_usd: float) -> list[dict[str, str]]:
    has_pr = pr_usd > 0
    return [
        {
            "step_no": "①",
            "title_cn": "第 1 步：建广告系列",
            "sub_badge_cn": "美国和波多黎各分开建系列，别混在一起",
            "body_cn": (
                "目标选「销量 (Sales)」→ 手动销量广告系列；"
                "把「赋能型广告系列预算」关掉（Off），让每个广告组自己控日预算。"
            ),
        },
        {
            "step_no": "②",
            "title_cn": "第 2 步：设转化和启动时间",
            "sub_badge_cn": f"单组日预算：美国 ${us_per_set:g}" + (f" · 波多黎各 ${pr_usd:g}" if has_pr else ""),
            "body_cn": (
                "转化位置选「网站」→ 事件选「购物 (Purchase)」；"
                "如果快到美西半夜了，把开始时间定在次日 00:05 或 04:00，避免半夜几小时把全天预算花光。"
            ),
        },
        {
            "step_no": "③",
            "title_cn": "第 3 步：选人群和展示位置（最重要）",
            "sub_badge_cn": f"年龄 {ctx['age_range']} · 只投手机端",
            "body_cn": (
                "国家只选美国" + ("（另一系列只选波多黎各）" if has_pr else "") +
                f"，切到「原始受众选项」把年龄设为 {ctx['age_range']}（兴趣词不填）；"
                "版位选「手动版位」→ 设备只勾「移动设备」（取消电脑端）→ 平台只勾「Facebook + Instagram」（并取消已排除版位的 5% 预算分配）。"
            ),
        },
        {
            "step_no": "④",
            "title_cn": "第 4 步：放图、粘链接、关 AI 美化",
            "sub_badge_cn": "必须关掉「进阶赋能型创意」",
            "body_cn": (
                "格式选「单图片或视频」，取消勾选「多广告主广告」，把「进阶赋能型创意」里的网站精选、自动改图/改字全关掉；"
                "把【生成投放链接】给你的完整网址粘进「网站网址」，底下的「网址参数」留空不填。"
            ),
        },
    ]


def _enforce_hard_budget_cage(
    raw_plan: dict[str, Any],
    *,
    ctx: dict[str, Any],
    det_bp: dict[str, Any],
    engine_mode: str,
    model_used: str,
) -> dict[str, Any]:
    """Post-LLM mathematical safety cage: guarantees total <= site_cap, 0 CBO without winner, and prescription binding."""
    def _safe_budget_float(raw_v: Any, default_v: float) -> float:
        if raw_v is None or raw_v == "":
            return default_v
        try:
            return float(raw_v)
        except (TypeError, ValueError):
            m_num = re.search(r"-?\d+(?:\.\d+)?", str(raw_v).replace(",", ""))
            return float(m_num.group(0)) if m_num else default_v

    site_cap = float(ctx["site_cap"])
    sec_cap = float(ctx["sec_cap"])
    has_win = bool(det_bp.get("has_proven_winner"))
    prot_usd = round(float(det_bp.get("protected_abo_running_usd") or 0.0), 2)
    main_cbo = round(_safe_budget_float(raw_plan.get("main_cbo_usd"), 0.0), 2) if has_win else 0.0
    main_cbo = max(0.0, min(main_cbo, round(site_cap * 0.75, 2)))

    us_rxs = ctx["us_prescriptions"]
    pr_rxs = ctx["pr_prescriptions"]
    all_rx_by_id = {r["prescription_id"]: r for r in (us_rxs + pr_rxs)}

    raw_rows = [r for r in (raw_plan.get("adset_rows") or []) if isinstance(r, dict)]
    if not raw_rows:
        fallback = _build_kb_deterministic_plan(ctx, det_bp)
        raw_rows = fallback["adset_rows"]

    clean_rows: list[dict[str, Any]] = []
    us_idx = 0
    for idx, r in enumerate(raw_rows[:6]):
        cc = str(r.get("country_code") or ("PR" if "PR" in str(r.get("adset_standard_name") or "").upper() else "US")).strip().upper()
        bgt = max(5.0, round(_safe_budget_float(r.get("daily_budget_usd"), 30.0), 2))
        if cc == "PR":
            bgt = min(bgt, sec_cap)

        rx_id = str(r.get("prescription_id") or "").strip()
        bound_rx = all_rx_by_id.get(rx_id)
        if not bound_rx:
            if cc == "PR" and pr_rxs:
                bound_rx = pr_rxs[0]
            elif us_rxs:
                bound_rx = us_rxs[min(us_idx, len(us_rxs) - 1)]
        if cc != "PR":
            us_idx += 1

        c_tok = ctx["code_slots"][min(idx, len(ctx["code_slots"]) - 1)]
        skin_chips: list[str] = []
        sku_codes_lbl = ""
        hook_sell_lbl = ""
        if bound_rx:
            sl = bound_rx.get("locked_skin_labels_cn") or {}
            skin_chips = [
                str(sl.get(k) or "").split(" (")[0].strip()
                for k in ("camera_angle_cn", "scene_carrier_cn", "vial_arrangement_cn", "cap_palette_cn")
                if str(sl.get(k) or "").strip()
            ]
            sk_list = [
                (s["sku_code"] if isinstance(s, dict) else str(s))
                for s in (bound_rx.get("recommended_skus") or [])
                if (isinstance(s, dict) and s.get("sku_code")) or (isinstance(s, str) and s.strip())
            ]
            sku_codes_lbl = " / ".join(dict.fromkeys(sk_list[:3]))
            hook_sell_lbl = f"{bound_rx.get('recommended_hook_tag') or ''} × {bound_rx.get('recommended_selling_tag') or ''}".strip(" ×")

        probe_txt = hook_sell_lbl or str(r.get("creative_and_probe_cn") or r.get("creative_and_probe_label") or f"新图 {c_tok}").strip()
        mandate_txt = str(r.get("visual_and_copy_mandate_cn") or "").strip()
        if not mandate_txt and skin_chips:
            mandate_txt = " · ".join(skin_chips[:3]) + (f" · {sku_codes_lbl}" if sku_codes_lbl else "")

        clean_rows.append(
            {
                "prescription_id": bound_rx["prescription_id"] if bound_rx else (rx_id or ""),
                "allocation_bucket": bound_rx["allocation_bucket"] if bound_rx else str(r.get("allocation_bucket") or "EXPLOIT_80"),
                "series_and_budget_type": "波多黎各单独建系列 · 按组设日预算" if cc == "PR" else "新建广告组 · 按组设日预算",
                "adset_standard_name": str(r.get("adset_standard_name") or f"{ctx['buyer_code']}_{cc}_ABO_{c_tok}_SingleMedia_{ctx['mmdd']}"),
                "daily_budget_usd": bgt,
                "country_code": cc,
                "target_geo_cn": f"波多黎各 · 仅手机端 · {ctx['age_range']}" if cc == "PR" else f"美国 · 仅手机端 · {ctx['age_range']}",
                "creative_and_probe_cn": probe_txt,
                "hook_selling_label_cn": hook_sell_lbl or probe_txt,
                "locked_skin_chips": skin_chips,
                "sku_codes_label": sku_codes_lbl,
                "visual_and_copy_mandate_cn": mandate_txt,
            }
        )

    # Enforce strict site_cap budget ceiling
    avail_for_new = max(0.0, round(site_cap - main_cbo - prot_usd, 2))
    sum_new = sum(x["daily_budget_usd"] for x in clean_rows)
    if sum_new > avail_for_new and sum_new > 0:
        scale = avail_for_new / sum_new
        for x in clean_rows:
            x["daily_budget_usd"] = max(0.0, float(math.floor(x["daily_budget_usd"] * scale)))
        clean_rows = [x for x in clean_rows if x["daily_budget_usd"] >= 5.0]

    us_rows = [x for x in clean_rows if x["country_code"] != "PR"]
    pr_rows = [x for x in clean_rows if x["country_code"] == "PR"]
    new_us_tot = round(sum(x["daily_budget_usd"] for x in us_rows), 2)
    pr_tot = round(sum(x["daily_budget_usd"] for x in pr_rows), 2)
    per_us_bgt = round(us_rows[0]["daily_budget_usd"], 2) if us_rows else 0.0
    rec_total = round(main_cbo + prot_usd + new_us_tot + pr_tot, 2)

    raw_steps = raw_plan.get("meta_setup_steps") or raw_plan.get("four_step_meta_sop")
    if isinstance(raw_steps, list) and len(raw_steps) >= 3 and all(isinstance(s, dict) and s.get("body_cn") for s in raw_steps):
        steps_out = [
            {
                "step_no": str(s.get("step_no") or f"({i+1})"),
                "title_cn": str(s.get("title_cn") or f"执行步骤 {i+1}"),
                "sub_badge_cn": str(s.get("sub_badge_cn") or ""),
                "body_cn": str(s.get("body_cn") or ""),
            }
            for i, s in enumerate(raw_steps[:4])
        ]
    else:
        steps_out = _build_default_meta_setup_steps(ctx, us_per_set=per_us_bgt or 35.0, pr_usd=pr_tot)

    return {
        "site_id": ctx["site_id"],
        "settlement_date_pt": today_pt_str(),
        "engine_mode": engine_mode,
        "model_used": model_used,
        "daily_budget_cap_usd": site_cap,
        "default_daily_budget_cap_usd": float(ctx.get("default_cap") or site_cap),
        "admin_override_budget_cap_usd": ctx.get("override_cap"),
        "effective_budget_cap_usd": site_cap,
        "recommended_total_usd": rec_total,
        "unallocated_buffer_usd": round(max(0.0, site_cap - rec_total), 2),
        "main_cbo_usd": main_cbo,
        "protected_abo_running_usd": prot_usd,
        "new_us_abo_total_usd": new_us_tot,
        "feeder_pr_abo_usd": pr_tot,
        "per_us_adset_budget_usd": per_us_bgt,
        "us_new_adsets_cnt": len(us_rows),
        "pr_adsets_cnt": len(pr_rows),
        "campaigns_total_cnt": (1 if main_cbo > 0 else 0) + int(det_bp.get("occupied_abo_slots") or 0) + len(us_rows) + (1 if pr_rows else 0),
        "headline_summary_cn": str(raw_plan.get("headline_summary_cn") or f"今日推荐总预算 ${rec_total:g} / 上限 ${site_cap:g}"),
        "dual_layer_rationale_cn": str(raw_plan.get("dual_layer_rationale_cn") or ""),
        "adset_rows": clean_rows,
        "meta_setup_steps": steps_out,
        "four_step_meta_sop": steps_out,
    }


def generate_ai_site_battle_plan(
    settings: AppSettings,
    con: sqlite3.Connection,
    site_id: str,
    *,
    det_bp: dict[str, Any] | None = None,
    force: bool = False,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    """Generate (or return signature-fresh cached) Knowledge-Vault-driven AI Battle Plan for `site_id`."""
    reg = DynamicRegistry(con)
    site_obj = reg.get_site(site_id)
    if not site_obj:
        raise ValueError(f"未知站点: {site_id}")

    if det_bp is None:
        from ..engines.horse_race_engine import build_site_1600_battle_blueprints

        bps = build_site_1600_battle_blueprints(reg, [site_id], viewer_role="ADMIN", _skip_ai_overlay=True)
        if not bps:
            raise ValueError(f"站点 {site_id} 当前不可操作或未启用")
        det_bp = bps[0]

    today_pt = today_pt_str()
    ensure_knowledge_vault_initialized(con)
    sig = compute_battle_plan_signature(con, site_id, det_bp)

    if not force:
        cached = con.execute(
            "SELECT plan_json, data_signature, engine_mode FROM site_ai_battle_plans WHERE site_id = ? AND settlement_date_pt = ?",
            (site_id, today_pt),
        ).fetchone()
        if cached and cached["data_signature"] == sig and cached["engine_mode"] == "GEMINI_PRO_CHIEF_STRATEGIST":
            try:
                return json.loads(cached["plan_json"])
            except ValueError:
                pass

    router = LLMRouter(settings)
    st = router.public_status()
    brief_md, ctx = _assemble_kb_and_board_brief(
        settings,
        reg,
        site_obj,
        det_bp,
        refresh_prescriptions=force,
        allow_rx_llm=bool(st["active"]),
        viewer_role=viewer_role,
    )

    ai_raw: dict[str, Any] | None = None
    engine_mode = "KB_BAYES_DETERMINISTIC_FALLBACK"
    model_used = "local-4layer-kb"

    if st["active"]:
        user_prompt = f"""请研读以下《{ctx['site_display_name']} 实盘状态与今日作战简报》，独立推演今日该站点的预算分配、ABO/CBO 广告组排布、每组绑定的防撞处方执行令，以及 Meta 后台四步填表指引：

{brief_md}

请严格返回以下 JSON 结构（金额必须由你独立推算，总和严禁超站点日上限 ${ctx['site_cap']:.0f}；面向一线投手展示，正常使用 ABO/CBO/UTC-8 等日常投放词，严禁提及进货成本/COGS/POAS/CPQI 或内部数据库字段名）：
{{
  "headline_summary_cn": "一句直白中文总结今日新建与保留几组（严格 <=24 字，不写算式）",
  "dual_layer_rationale_cn": "用直白实战中文写 2 条核心说明（总字数 <=80 字）：1. 今日预算分仓依据；2. 新测图跑满 48 小时保护提醒。",
  "main_cbo_usd": 0,
  "adset_rows": [
    {{
      "prescription_id": "原样填入第五节对应的 rx_... 处方单编号",
      "series_and_budget_type": "新建 ABO 广告组 · 独立预算",
      "adset_standard_name": "标准广告组名称",
      "daily_budget_usd": "数字类型单组日预算",
      "country_code": "US 或 PR",
      "target_geo_cn": "美国 · 仅手机端 · 30-65+（或 波多黎各）",
      "creative_and_probe_cn": "钩子 × 卖点（<=14字）",
      "visual_and_copy_mandate_cn": "精简画面与文案提示（<=20字，严禁域名与分期词）"
    }}
  ],
  "meta_setup_steps": [
    {{
      "step_no": "①",
      "title_cn": "第 1 步：建广告系列",
      "sub_badge_cn": "一句话核心提醒（<=16字）",
      "body_cn": "用 Facebook 简体中文后台原词写明怎么勾选（<=45字）"
    }},
    {{
      "step_no": "②",
      "title_cn": "第 2 步：设转化和启动时间",
      "sub_badge_cn": "写明单组日预算（<=18字）",
      "body_cn": "写明网站购物事件与 04:00 UTC-8 排期要求（<=45字）"
    }},
    {{
      "step_no": "③",
      "title_cn": "广告组层受众与手动版位设定",
      "sub_badge_cn": "『切换到原始受众选项』与『手动版位』",
      "body_cn": "写明地区、年龄边界与仅移动设备 FB/IG 版位要求"
    }},
    {{
      "step_no": "④",
      "title_cn": "广告层三槽位与专属追踪链接防错",
      "sub_badge_cn": "关闭『进阶赋能型创意』与『多广告主广告』",
      "body_cn": "写明『单图片或视频』、『去逛逛』、关闭网站精选，以及完整 ?cr=Cxxxx 贴入『网站网址 (Website URL)』且『网址参数 (URL parameters)』留空"
    }}
  ]
}}"""
        ai_raw = router.generate_json(
            user_prompt,
            system_prompt=CHIEF_STRATEGIST_SYSTEM_PROMPT,
            use_pro=True,
            reasoning_effort=None,
        )
        _avail_new = float(ctx.get("avail_for_new") or 0.0)
        _has_valid_rows = lambda raw: bool(
            raw
            and isinstance(raw.get("adset_rows"), list)
            and (len(raw["adset_rows"]) > 0 or _avail_new <= 0.0)
        )
        if not _has_valid_rows(ai_raw):
            ai_raw = router.generate_json(
                user_prompt,
                system_prompt=CHIEF_STRATEGIST_SYSTEM_PROMPT,
                use_pro=True,
                reasoning_effort="low",
            )
        if _has_valid_rows(ai_raw):
            engine_mode = "GEMINI_PRO_CHIEF_STRATEGIST"
            model_used = str(st.get("pro_model") or st.get("model") or "gemini-4-carbon")

    if not ai_raw or not isinstance(ai_raw.get("adset_rows"), list):
        ai_raw = _build_kb_deterministic_plan(ctx, det_bp)

    # Recompute signature after prescription refresh so cached signature matches subsequent reads
    sig = compute_battle_plan_signature(con, site_id, det_bp)
    final_plan = _enforce_hard_budget_cage(
        ai_raw,
        ctx=ctx,
        det_bp=det_bp,
        engine_mode=engine_mode,
        model_used=model_used,
    )
    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO site_ai_battle_plans (
            site_id, settlement_date_pt, data_signature, model_used, engine_mode,
            executive_brief_md, plan_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(site_id, settlement_date_pt) DO UPDATE SET
            data_signature = excluded.data_signature,
            model_used = excluded.model_used,
            engine_mode = excluded.engine_mode,
            executive_brief_md = excluded.executive_brief_md,
            plan_json = excluded.plan_json,
            updated_at = excluded.updated_at
        """,
        (
            site_id,
            today_pt,
            sig,
            model_used,
            engine_mode,
            brief_md,
            json.dumps(final_plan, ensure_ascii=False),
            now,
            now,
        ),
    )
    con.commit()
    return final_plan


def overlay_cached_ai_plan_onto_blueprint(
    reg: DynamicRegistry,
    bp: dict[str, Any],
    *,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    """Overlay persisted Knowledge-Vault AI Battle Plan (if signature-fresh) onto `bp`, or attach KB deterministic preview."""
    con = reg.con
    sid = str(bp["site_id"])
    today_pt = today_pt_str()
    ensure_knowledge_vault_initialized(con)

    plan_obj: dict[str, Any] | None = None
    try:
        row = con.execute(
            "SELECT plan_json, data_signature, engine_mode FROM site_ai_battle_plans WHERE site_id = ? AND settlement_date_pt = ?",
            (sid, today_pt),
        ).fetchone()
        if row and row["plan_json"]:
            cur_sig = compute_battle_plan_signature(con, sid, bp)
            loaded = json.loads(row["plan_json"])
            if isinstance(loaded, dict) and row["data_signature"] == cur_sig:
                plan_obj = loaded
    except (sqlite3.Error, ValueError):
        plan_obj = None

    if not (plan_obj and plan_obj.get("engine_mode") == "GEMINI_PRO_CHIEF_STRATEGIST"):
        site_obj = reg.get_site(sid) or bp
        _, ctx = _assemble_kb_and_board_brief(None, reg, site_obj, bp, refresh_prescriptions=False, allow_rx_llm=False)
        plan_obj = _enforce_hard_budget_cage(
            _build_kb_deterministic_plan(ctx, bp),
            ctx=ctx,
            det_bp=bp,
            engine_mode="KB_BAYES_DETERMINISTIC_PREVIEW",
            model_used="local-4layer-kb",
        )

    # Single Source of Truth: ALWAYS synchronize top-level `bp` budget totals & counts with the attached `plan_obj`
    # so topbar telemetry, card summary pills, and adset table rows NEVER show conflicting budgets (e.g. $54 vs $100)!
    is_live_ai = plan_obj.get("engine_mode") == "GEMINI_PRO_CHIEF_STRATEGIST"
    site_cap = float(bp["daily_budget_cap_usd"])
    main_cbo = round(float(plan_obj.get("main_cbo_usd") or 0.0), 2) if bp.get("has_proven_winner") else 0.0
    prot_abo = round(float(bp.get("protected_abo_running_usd") or 0.0), 2)
    new_us = round(float(plan_obj.get("new_us_abo_total_usd") or 0.0), 2)
    pr_bgt = round(float(plan_obj.get("feeder_pr_abo_usd") or 0.0), 2)

    if round(main_cbo + prot_abo + new_us + pr_bgt, 2) <= site_cap + 1e-6:
        tot = round(main_cbo + prot_abo + new_us + pr_bgt, 2)
        bp["main_cbo_70pct_usd"] = main_cbo
        bp["new_abo_total_usd"] = new_us
        bp["feeder_pr_abo_usd"] = pr_bgt
        bp["test_abo_30pct_usd"] = round(prot_abo + new_us, 2)
        bp["recommended_total_usd"] = tot
        bp["unallocated_buffer_usd"] = round(max(0.0, site_cap - tot), 2)
        if plan_obj.get("per_us_adset_budget_usd"):
            bp["per_abo_adset_budget_usd"] = float(plan_obj["per_us_adset_budget_usd"])
        if plan_obj.get("us_new_adsets_cnt") is not None:
            bp["new_abo_adsets_to_create"] = int(plan_obj["us_new_adsets_cnt"])
            bp["new_test_campaigns_to_create"] = int(plan_obj["us_new_adsets_cnt"])
            bp["new_ads_to_create"] = int(plan_obj["us_new_adsets_cnt"]) + int(plan_obj.get("pr_adsets_cnt") or 0)
        bp["pr_campaigns_cnt"] = 1 if pr_bgt > 0 else 0
        bp["campaigns_total_cnt"] = (
            int(bp.get("winner_campaigns_cnt") or (1 if main_cbo > 0 else 0))
            + int(bp.get("occupied_abo_slots") or 0)
            + int(bp.get("new_test_campaigns_to_create") or 0)
            + int(bp.get("pr_campaigns_cnt") or 0)
        )
        if is_live_ai:
            if plan_obj.get("headline_summary_cn"):
                bp["structure_mode_cn"] = plan_obj["headline_summary_cn"]
                bp["cbo_vs_abo_answer_cn"] = plan_obj["headline_summary_cn"]
            if plan_obj.get("dual_layer_rationale_cn"):
                bp["structure_decision_reason_cn"] = plan_obj["dual_layer_rationale_cn"]
                bp["abo_budget_basis_cn"] = f"四层混合知识库 × {plan_obj.get('model_used')} 推演（已过跨站防撞与上限校验）"

        # Synchronize `abo_distribution_rule_cn`, `step_by_step_orders_cn`, and `one_line_battle_order_cn` with exact budgets!
        ai_adsets = [r for r in (plan_obj.get("adset_rows") or []) if isinstance(r, dict)]
        us_bgts = [round(float(r.get("daily_budget_usd") or 0.0), 2) for r in ai_adsets if str(r.get("country_code") or "US").upper() != "PR"]
        pr_bgts = [round(float(r.get("daily_budget_usd") or 0.0), 2) for r in ai_adsets if str(r.get("country_code") or "US").upper() == "PR"]
        occ_n = int(bp.get("occupied_abo_slots") or 0)
        sched_lbl = str(bp.get("scheduled_start_time_pt") or "04:00 PT")
        if us_bgts:
            if len(set(us_bgts)) == 1:
                us_bgt_phrase = f"美区 {len(us_bgts)} 组每组填 ${us_bgts[0]:g}/天（合计 ${new_us:g}/天）"
                bucket_per_lbl = f"${us_bgts[0]:g}/组"
            else:
                bgt_join = " + ".join(f"${b:g}" for b in us_bgts)
                us_bgt_phrase = f"美区 {len(us_bgts)} 组按处方后验权重填 {bgt_join}（合计 ${new_us:g}/天）"
                bucket_per_lbl = "/".join(f"${b:g}" for b in us_bgts)
            pr_phrase = f"，另单独建波多黎各（PR）副仓 1 组填 ${sum(pr_bgts):g}/天" if pr_bgts else ""
            bp["abo_distribution_rule_cn"] = (
                f"今日新建测试组（关闭系列预算，1组=1图）：{us_bgt_phrase}{pr_phrase}；"
                + (
                    f"已在跑保护期的 {occ_n} 组维持原预算（合计 ${prot_abo:g}/天）不动。"
                    if occ_n > 0
                    else "跑满 48 小时保护期再看去留。"
                )
            )
            synced_steps = [
                st_line for st_line in (bp.get("step_by_step_orders_cn") or [])
                if not str(st_line).startswith("③ 今日上新：")
            ]
            synced_steps.append(
                f"③ 今日上新：按处方表创建 {us_bgt_phrase}{pr_phrase}（关闭赋能型广告系列预算，排期美西 {sched_lbl} 启动）"
            )
            bp["step_by_step_orders_cn"] = synced_steps
            bp["one_line_battle_order_cn"] = " ； ".join(synced_steps)
        else:
            bucket_per_lbl = f"${bp['per_abo_adset_budget_usd']:g}/组"
    else:
        bucket_per_lbl = f"${bp['per_abo_adset_budget_usd']:g}/组"

    bp["buckets"] = [
        {
            "bucket": "PRIMARY_US_CBO",
            "label": (
                "1. 主力赢家池系列（仅放 POAS >= 1.0x 或跑赢预警线的验证赢家）"
                if str(viewer_role or "").strip().upper() == "ADMIN"
                else "1. 主力赢家池系列（仅放稳定跑赢预警线的验证赢家）"
            ),
            "current_usd": 0,
            "recommended_usd": bp["main_cbo_70pct_usd"],
            "rule_note": "有达标网站赢家时稳产扩量（单次<=20%）；无赢家时严格锁 $0 不空开 CBO",
        },
        {
            "bucket": "TEST_US_ABO",
            "label": f"2. 美区 80/20 防撞赛马 ABO 系列（1组=1图 · {bucket_per_lbl}）",
            "current_usd": bp["protected_abo_running_usd"],
            "recommended_usd": round(float(bp["protected_abo_running_usd"]) + float(bp["new_abo_total_usd"]), 2),
            "rule_note": f"在跑保护期 ${bp['protected_abo_running_usd']:g} + 今日新建 {bp['new_abo_adsets_to_create']} 组跨站排他处方（合计 ${bp['new_abo_total_usd']:g}）",
        },
    ] + (
        [
            {
                "bucket": "FEEDER_PR_ABO",
                "label": "3. 波多黎各独立测试系列",
                "current_usd": 0,
                "recommended_usd": bp["feeder_pr_abo_usd"],
                "rule_note": f"单独建系列仅投波多黎各（${bp['feeder_pr_abo_usd']:g}/天），主打价格优势与物流时效，不与美国主系列混投",
            }
        ]
        if float(bp["feeder_pr_abo_usd"] or 0) > 0
        else []
    )
    bp["ai_battle_plan"] = plan_obj
    return bp
