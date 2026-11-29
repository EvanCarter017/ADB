"""AI-Driven Horse-Race Creative Reuse Advisor & Cross-Site Safe Gene Cloner (`app/ai/horse_race_reuse_advisor.py`).

Implements the exact architecture from `Ad Brain.pdf` (Pages 12-13: Dual-Layer Pixel Lifecycle State Machine)
and `无法读取链接.pdf` (Page 29: Strict Buyer Sight Isolation + "Pass Abstract Formula Only, Never Raw Image" Cross-BM Cloning):
1. Same-Site AI Diagnosis (`BUYER` on own site & `ADMIN` on any site):
   - Evaluates origin site's 7d conversion event depth (`Stage A <50 events` vs `Stage B/C >=50 events`), active winner count,
     `CPQI / CPA / Cash POAS`, `14D B2B Persona Score`, `Frequency` fatigue, and `PR` secondary geo coverage;
   - Prescribes whether to lock original `Post ID` into main scaling (keeping exact same `?cr=Cxxxx` URL), expand to `PR` feeder,
     launch a single-variable anti-fatigue visual derivative, or hold inside the 48h observation window.
2. Cross-Site Safe Gene Cloning & 1-Click Task Dispatch (`ADMIN` only -> desensitized `creative_prescriptions_log` for `BUYER`s):
   - Multimodal Vision AI inspects the seed winner image on the backend, extracts abstract `core_winning_dna`, allocates
     mutually disjoint 4-tuple skins (`pHash < 80%`) + target site's own brand/SKUs/live promos, generates standalone
     text-to-image commercial poster prompts (NEVER sharing raw image files across BMs), and dispatches desensitized tasks
     into each target buyer's `今日上传与任务指引`.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
import uuid
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, normalize_site_status, utc_now_iso
from ..engines.bayes_creative_recommender import (
    _extract_site_promo_summary,
    _format_prescription_row_for_client,
    _is_ai_poster_prompt_safe,
    adopt_prescription_for_link_studio,
    select_profit_safe_staggered_skus,
)
from ..engines.horse_race_engine import build_horse_race_war_room
from ..utils.image_hash import resolve_creative_media_urls
from .copy_diversifier import build_lightweight_opener_fingerprint_block
from .llm_router import LLMRouter
from .memory_vault import build_domain_rules_prompt_block
from .prompt_guardrails import (
    GUARD_EPISTEMIC_HONESTY_CN,
    GUARD_OPERABILITY_AND_48H_CN,
    GUARD_PEPTIDE_AD_COMPLIANCE_CN,
    GUARD_PLAIN_CHINESE_CN,
    build_role_finance_guard,
)
from .visual_exclusivity_lock import (
    CAMERA_ANGLE_LABELS_CN,
    CAP_PALETTE_LABELS_CN,
    SCENE_CARRIER_LABELS_CN,
    VIAL_ARRANGEMENT_LABELS_CN,
    allocate_disjoint_visual_skins,
    build_english_image_gen_prompt,
    get_occupied_visual_skins,
)

REUSE_MODE_BADGES_CN: dict[str, str] = {
    "POST_ID_MAIN_SCALE": "🚀 锁原帖 Post ID 晋升/扩量本站主力池（严禁换新 C 码）",
    "CROSS_GEO_PR_FEEDER": "🌴 同站跨市场复用到波多黎各 (PR) 独立低价副仓",
    "SAME_SITE_DERIVATIVE": "♻️ 同站单变量防疲劳衍生（保留出单钩子，换新机位接力）",
    "OBSERVE_HOLD": "⏳ 保护窗留观积累样本（暂勿改预算或频繁折腾）",
}


def _load_seed_image_bytes(settings: Any, file_path: str | None) -> bytes | None:
    fp = str(file_path or "").strip()
    if not fp or fp.startswith(("http://", "https://")) or settings is None:
        return None
    abs_p = (settings.root_dir / fp).resolve()
    if abs_p.exists() and abs_p.is_file():
        try:
            return abs_p.read_bytes()
        except Exception:
            return None
    return None


def _max_promo_pct(site: dict[str, Any]) -> float:
    raw = site.get("active_promos_json")
    if not raw:
        return 0.0
    try:
        obj = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(obj, dict):
            return float(obj.get("max_equiv_discount_pct") or 0.0)
    except (ValueError, TypeError):
        pass
    return 0.0


def diagnose_horse_race_reuse_plan(
    settings: Any,
    con: sqlite3.Connection,
    seed_global_cr_id: str,
    *,
    viewer_role: str = "BUYER",
    viewer_user_id: str | None = None,
    allow_llm: bool = True,
) -> dict[str, Any]:
    """Multimodal AI diagnosis of HOW to reuse a Horse-Race creative (Same-Site State Machine + Admin Cross-Site Gene Clones)."""
    reg = DynamicRegistry(con)
    row = con.execute(
        """
        SELECT c.*, s.site_display_name, s.current_brand_name, s.active_clean_domain,
               s.daily_budget_cap_usd, s.secondary_geo_cap_usd, s.active_promos_json, s.default_age_range
        FROM creatives_vault c
        JOIN sites s ON s.site_id = c.site_id
        WHERE c.global_cr_id = ?
        """,
        (seed_global_cr_id,),
    ).fetchone()
    if not row:
        raise ValueError(f"未找到素材: {seed_global_cr_id}")
    cv = dict(row)
    if cv.get("lifecycle_state") == "BLACKLISTED" or cv.get("cohort_mode") == "legacy_falsified":
        raise ValueError("已淘汰拉黑素材严禁复用或跨站裂变")

    origin_sid = str(cv["site_id"])
    origin_brand = str(cv.get("current_brand_name") or "VialCove").strip()
    origin_cc = str(cv.get("target_country") or "US").upper()
    origin_promo_cn, origin_promo_en, origin_badge_en = _extract_site_promo_summary(cv)
    origin_max_pct = _max_promo_pct(cv)

    # Pull live Horse-Race War Room card & origin site state
    war = build_horse_race_war_room(reg, site_ids=[origin_sid], viewer_role="ADMIN")
    all_origin_cards = (
        list(war.get("tab1_personal_horse_race") or [])
        + list(war.get("tab3_main_and_legacy_winners") or [])
    )
    seed_card = next((c for c in all_origin_cards if c.get("global_cr_id") == seed_global_cr_id), None) or {}
    if seed_card.get("verdict_code") in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE"):
        raise ValueError("当前素材已触发止损淘汰线，严禁复用扩量")

    spend_usd = float(seed_card.get("spend_usd") or cv.get("store_spend_usd") or 0.0)
    paid_cnt = int(seed_card.get("paid_orders_cnt") or cv.get("store_orders_cnt") or 0)
    paid_rev = float(seed_card.get("paid_revenue_usd") or cv.get("store_sales_usd") or 0.0)
    cpa_usd = seed_card.get("realized_cpa_usd")
    be_cpa = float(seed_card.get("breakeven_cpa_usd") or 117.05)
    poas_val = seed_card.get("cash_poas_ratio")
    cpqi_usd = seed_card.get("cpqi_usd")
    ic_cnt = int(seed_card.get("dedup_ic_cnt") or 0)
    wa_cnt = int(seed_card.get("qualified_wa_cnt") or 0)
    freq_val = float(seed_card.get("frequency") or 0.0)
    persona_score = float(seed_card.get("b2b_persona_score") or 50.0)
    can_promote = bool(seed_card.get("can_promote"))
    is_main_serving = str(seed_card.get("verdict_code") or "") == "MAIN_SERVING" or str(cv.get("cohort_mode") or "") == "legacy_winner"

    # Origin site 7d conversion event depth (`Ad Brain.pdf` P12-13 Stage A vs Stage B/C)
    ev_row = con.execute(
        """
        SELECT COALESCE(SUM(checkouts_initiated), 0) + COALESCE(SUM(fb_purchases), 0) AS ev_cnt
        FROM v_ad_canonical_latest
        WHERE site_id = ? AND country_code = 'US' AND COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
        """,
        (origin_sid,),
    ).fetchone()
    events_7d = int(ev_row["ev_cnt"] or 0) if ev_row else 0
    pixel_stage_code = "STAGE_BC_PURCHASE_SCALING" if events_7d >= 50 else "STAGE_A_SHALLOW_LEARNING"
    pixel_stage_cn = (
        f"Stage B/C 像素成熟扩量期（近窗累计 {events_7d} 个高意向/购买事件 >= 50）"
        if events_7d >= 50
        else f"Stage A 像素浅层破冰期（近窗累计 {events_7d}/50 个高意向/购买事件）"
    )

    origin_winners_cnt = sum(
        1 for c in all_origin_cards
        if c.get("can_promote") or c.get("verdict_code") == "MAIN_SERVING" or c.get("cohort_mode") == "legacy_winner"
    )
    has_pr_run = bool(
        con.execute(
            "SELECT 1 FROM ad_insights_snapshots WHERE global_cr_id = ? AND country_code = 'PR' LIMIT 1",
            (seed_global_cr_id,),
        ).fetchone()
        or origin_cc == "PR"
    )
    sec_cap = float(cv.get("secondary_geo_cap_usd") or 30.0)

    # Deterministic baseline recommendation (refined/overridden by Multimodal AI when active)
    if freq_val >= 2.35:
        def_mode = "SAME_SITE_DERIVATIVE"
    elif can_promote:
        def_mode = "POST_ID_MAIN_SCALE"
    elif is_main_serving and (not has_pr_run) and sec_cap >= 15.0:
        def_mode = "CROSS_GEO_PR_FEEDER"
    elif paid_cnt >= 1 or (ic_cnt + wa_cnt) >= 2:
        def_mode = "POST_ID_MAIN_SCALE" if not is_main_serving else "SAME_SITE_DERIVATIVE"
    else:
        def_mode = "OBSERVE_HOLD"

    # Allocate a disjoint anti-fatigue derivative skin for `origin_sid` (avoiding sibling skins AND seed's own skin!)
    occ_origin = get_occupied_visual_skins(con, country_code="US", exclude_site_id=origin_sid, viewer_role="BUYER")
    seed_ca = str(cv.get("camera_angle_tag") or "EYE_LEVEL_FLAT").upper()
    seed_sc = str(cv.get("scene_carrier_tag") or "CLEAN_BOX_LINEUP").upper()
    occ_for_deriv = dict(occ_origin)
    occ_for_deriv["occupied_pairs"] = list(occ_origin.get("occupied_pairs") or []) + [[seed_ca, seed_sc]]
    deriv_skin = allocate_disjoint_visual_skins(
        occ_for_deriv,
        [{"hook_tag": cv.get("hook_tag") or "现货库存", "selling_point_tag": cv.get("selling_point_tag") or "纯度", "sku_bundle_tier": "WHALE_KIT"}],
        site_id=f"{origin_sid}_deriv",
    )[0]
    origin_skus = select_profit_safe_staggered_skus(reg, origin_sid, slot_idx=0, sku_bundle_tier="WHALE_KIT")
    origin_sku_codes = list(dict.fromkeys(s["sku_code"] for s in origin_skus))
    origin_sku_join = " / ".join(origin_sku_codes[:4])

    # Prepare cross-site target specifications (ONLY when `viewer_role == 'ADMIN'`)
    is_admin = str(viewer_role or "").upper() == "ADMIN"
    buyer_by_site: dict[str, dict[str, str]] = {}
    for sba in con.execute(
        """
        SELECT sba.site_id, u.user_id, u.display_name
        FROM site_buyer_assignments sba
        JOIN users_and_buyers u ON u.user_id = sba.user_id
        WHERE sba.effective_to_gmt IS NULL AND u.is_active = 1
        ORDER BY CASE WHEN sba.assignment_role = 'PRIMARY_BUYER' THEN 0 ELSE 1 END
        """
    ).fetchall():
        buyer_by_site.setdefault(str(sba["site_id"]), {"user_id": str(sba["user_id"]), "display_name": str(sba["display_name"] or "对应投手")})

    sibling_sites: list[dict[str, Any]] = []
    sibling_skins: list[dict[str, str]] = []
    if is_admin:
        sibling_sites = [
            s
            for s in reg.list_sites(active_only=True)
            if s["site_id"] != origin_sid
            and normalize_site_status(s.get("site_status"), is_active=s.get("is_active", 1)) in ("ACTIVE", "WARMING")
            and str(s.get("active_clean_domain") or "").strip()
            and "待填" not in str(s.get("active_clean_domain") or "")
            and not str(s.get("active_clean_domain") or "").endswith(".local")
        ]
        if not sibling_sites:
            # In test environments where domains may end with `.local` or be unconfigured, include active operable sibling sites
            sibling_sites = [
                s
                for s in reg.list_sites(active_only=True)
                if s["site_id"] != origin_sid
                and normalize_site_status(s.get("site_status"), is_active=s.get("is_active", 1)) in ("ACTIVE", "WARMING")
            ]
        occ_global = get_occupied_visual_skins(con, country_code="US", exclude_site_id=None, viewer_role="ADMIN")
        occ_global_plus_seed = dict(occ_global)
        occ_global_plus_seed["occupied_pairs"] = list(occ_global.get("occupied_pairs") or []) + [[seed_ca, seed_sc]]
        sibling_slot_specs = [
            {
                "hook_tag": cv.get("hook_tag") or "源头厂家",
                "selling_point_tag": cv.get("selling_point_tag") or "纯度",
                "sku_bundle_tier": "WHALE_KIT",
            }
            for _ in sibling_sites
        ]
        sibling_skins = allocate_disjoint_visual_skins(occ_global_plus_seed, sibling_slot_specs, site_id=f"clone_{seed_global_cr_id}")

    core_dna_default = [
        f"L1 业务报价基因：延续『{cv.get('l1_offer_structure') or '10支整盒阶梯批发直采'}』筛除零散低客单围观客，锁定高复购科研/诊所采购人群",
        f"L2B 版式与钩子机制：保留『{cv.get('hook_tag') or '源头实力'} × {cv.get('selling_point_tag') or '纯度背书'}』首屏视觉重心与清晰冻干粉饼实物信任感",
        f"承接与风控锚点：落地页直通高意向承接页（{cv.get('landing_value') or 'bestselling'}），跨站只传抽象爆款配方、严禁传原图，确保各独立 BM 视觉指纹 pHash < 80%",
    ]

    # ---- Multimodal Vision AI Diagnosis (`LLMRouter`) ----
    img_bytes = _load_seed_image_bytes(settings, cv.get("file_path"))
    router = LLMRouter(settings) if (allow_llm and settings is not None) else None
    ai_out: dict[str, Any] | None = None

    if router and router.public_status()["active"]:
        visitor_purity_cn = "高净值直购客群纯度偏高" if persona_score >= 65.0 else ("客群纯度中等" if persona_score >= 45.0 else "客群纯度偏低或样本不足")
        seed_truth = {
            "global_cr_id": seed_global_cr_id,
            "store_cr_code": cv.get("store_cr_code"),
            "origin_country": origin_cc,
            "origin_brand": origin_brand,
            "spend_usd": round(spend_usd, 2),
            "paid_orders_cnt": paid_cnt,
            "paid_revenue_usd": round(paid_rev, 2),
            "gross_roas": round(paid_rev / spend_usd, 2) if spend_usd > 0 else 0.0,
            "realized_cpa_usd": cpa_usd,
            "warning_cpa_usd": round(be_cpa, 2),
            **({"cash_poas_ratio": poas_val} if is_admin else {}),
            "qualified_intent_cost_usd": cpqi_usd,
            "qualified_intent_actions": ic_cnt + wa_cnt,
            "frequency": round(freq_val, 2),
            "visitor_purity_tier_cn": visitor_purity_cn,
            "pixel_lifecycle_stage": pixel_stage_cn,
            "origin_site_winners_count": origin_winners_cnt,
            "already_tested_in_pr": has_pr_run,
            "pr_secondary_cap_usd": sec_cap,
            "hook_tag": cv.get("hook_tag"),
            "selling_point_tag": cv.get("selling_point_tag"),
            "l1_offer_structure": cv.get("l1_offer_structure"),
            "l1_target_tier": cv.get("l1_target_tier"),
            "l2b_layout_type": cv.get("l2b_layout_type"),
            "primary_text": str(cv.get("primary_text") or "")[:360],
            "headline_text": str(cv.get("headline_text") or "")[:120],
            "origin_promo_truth": origin_promo_cn,
            "origin_deriv_locked_skin": deriv_skin,
            "origin_in_stock_skus": origin_sku_codes,
        }
        sibling_briefs = []
        if is_admin:
            for idx, (ts, tskin) in enumerate(zip(sibling_sites, sibling_skins)):
                t_skus = select_profit_safe_staggered_skus(reg, ts["site_id"], slot_idx=idx + 1, sku_bundle_tier="WHALE_KIT")
                t_codes = list(dict.fromkeys(s["sku_code"] for s in t_skus))
                t_p_cn, t_p_en, _ = _extract_site_promo_summary(ts)
                sibling_briefs.append(
                    {
                        "site_id": ts["site_id"],
                        "brand_name": ts.get("current_brand_name") or ts["site_display_name"],
                        "live_promo_cn": t_p_cn,
                        "live_promo_en": t_p_en,
                        "max_allowed_discount_pct": _max_promo_pct(ts),
                        "staggered_skus": t_codes,
                        "mandatory_disjoint_skin": tskin,
                    }
                )

        domain_rule_block = build_domain_rules_prompt_block(con, limit=8)
        light_opener_block = build_lightweight_opener_fingerprint_block(con, origin_sid, lang_tag=("西语" if origin_cc == "PR" else "英文"))
        role_fin_guard = build_role_finance_guard(viewer_role)
        win_cond_cn = (
            "若已出首单跑赢预警线（或现金毛利回报比 POAS >= 1.0x / 单次合格高意向成本 <= $35）且频次健康"
            if is_admin
            else "若已出首单跑赢预警线（或账面 ROAS 达标 / 单次合格高意向成本 <= $35）且频次健康"
        )
        diag_summary_hint = (
            "结合像素阶段、首单单均成本相对预警线与现金回报（POAS）、进站客群纯度与频次，2~3句直白中文说明为何选该复用动作最优"
            if is_admin
            else "结合像素阶段、首单单均成本相对预警线优势、账面 ROAS、进站客群纯度与频次，2~3句直白中文说明为何选该复用动作最优（严禁提及 POAS/COGS/内部打分字段）"
        )
        sys_same = (
            "你是跨境多肽独立站矩阵的赛马复用与防关联扩量顾问。\n"
            "请结合输入的赛马素材画面与真实首单转化漏斗，严格按双层像素生命周期决策本命站复用方式，并提炼 3 条纯抽象爆款基因 `core_winning_dna`：\n"
            "- 若频次 `frequency >= 2.35` 出现疲劳苗头：选 `SAME_SITE_DERIVATIVE`（锁死出单钩子与报价逻辑，换新机位载体生成接力图）；\n"
            f"- {win_cond_cn}：选 `POST_ID_MAIN_SCALE`（在同账户内选『使用现有帖子』延续原帖互动，严禁跨广告户硬搬原帖编号，且严禁更换 ?cr=Cxxxx 追踪码；Stage A 或单赢家保持独立 1-1-1 扩量 <=20%，>=2 条赢家合入 70% 主力 CBO）；\n"
            "- 若美区已验证稳跑、尚未投过波多黎各 (`already_tested_in_pr = false`) 且副仓预算充足：可推荐 `CROSS_GEO_PR_FEEDER`（单独建波多黎各系列突出岛内平价、满 $285 免运费、零岛屿附加费与 7–11 个工作日直邮时效，沿用原 ?cr=Cxxxx）；\n"
            "- 若花费尚浅未满 48 小时测试窗且无软风控惩罚：选 `OBSERVE_HOLD`。\n\n"
            f"{GUARD_PLAIN_CHINESE_CN}\n\n"
            f"{role_fin_guard}\n\n"
            f"{GUARD_OPERABILITY_AND_48H_CN}\n\n"
            f"{GUARD_PEPTIDE_AD_COMPLIANCE_CN}\n\n"
            f"{GUARD_EPISTEMIC_HONESTY_CN}\n\n"
            f"{domain_rule_block}"
            + (f"\n\n{light_opener_block}" if light_opener_block else "")
        )
        usr_same = (
            f"待诊断赛马素材真值（成交仅计首单实付，不含回购）：{json.dumps(seed_truth, ensure_ascii=False)}\n"
            "请严格返回简洁精准的 JSON：\n"
            "{\n"
            '  "recommended_primary_mode": "POST_ID_MAIN_SCALE | CROSS_GEO_PR_FEEDER | SAME_SITE_DERIVATIVE | OBSERVE_HOLD",\n'
            f'  "ai_diagnosis_summary_cn": "{diag_summary_hint}",\n'
            '  "post_id_scale_steps_cn": ["步骤1...", "步骤2...", "步骤3..."],\n'
            '  "pr_feeder_pack": {"should_expand_pr": true, "rationale_cn": "...", "primary_text": "...", "headline": "...", "description": "..."},\n'
            '  "anti_fatigue_derivative": {\n'
            '    "chosen_layout_type_cn": "商业海报版式名称",\n'
            '    "rationale_cn": "同站单变量衍生要点",\n'
            '    "image_gen_prompt_en": "完整英文 1:1 square (1024x1024) commercial Meta feed advertisement poster 提示词（含 1~6 六段，严格匹配 origin_deriv_locked_skin）",\n'
            '    "primary_text": "...", "headline": "...", "description": "..."\n'
            "  },\n"
            '  "core_winning_dna": ["抽象爆款基因1", "抽象爆款基因2", "抽象爆款基因3"]\n'
            "}"
        )

        if is_admin and sibling_briefs:
            sys_cross = (
                "你是多站点矩阵防关联裂变专家。铁律：只传抽象爆款配方、绝对严禁传原图（严禁写上传原图改图）！\n"
                "请针对输入的目标兄弟站，严格按其 `mandatory_disjoint_skin`（更换机位视角 + 前景载体道具 + 瓶数排布与瓶盖色 100% 匹配，严禁仅加边框/水平镜像/微调折扣数字）、专属品牌名与真实促销，生成独立英文 `1:1 (1024x1024)` 商业广告海报文生图提示词（含 1~6 六段结构）与三槽位英文文案。\n"
                "- 严禁泄露友站真实域名或内部站点代号，严禁照抄源素材首句开头。\n\n"
                f"{GUARD_PLAIN_CHINESE_CN}\n\n"
                f"{role_fin_guard}\n\n"
                f"{GUARD_PEPTIDE_AD_COMPLIANCE_CN}\n\n"
                f"{domain_rule_block}"
                + (f"\n\n{light_opener_block}" if light_opener_block else "")
            )
            seed_hook_meta = {
                k: seed_truth[k]
                for k in ("hook_tag", "selling_point_tag", "l1_offer_structure", "l1_target_tier", "l2b_layout_type", "paid_orders_cnt", "realized_cpa_usd")
            }

            def _call_same() -> dict[str, Any] | None:
                return router.generate_json(usr_same, system_prompt=sys_same, image_bytes=img_bytes, use_pro=False, reasoning_effort="low")

            def _call_one_sibling(sb: dict[str, Any]) -> dict[str, Any] | None:
                usr_one = (
                    f"原胜图核心表现与钩子：{json.dumps(seed_hook_meta, ensure_ascii=False)}\n"
                    f"目标兄弟站配置：{json.dumps(sb, ensure_ascii=False)}\n"
                    "严格返回单个 JSON 对象：\n"
                    '{"site_id": "...", "chosen_layout_type_cn": "...", "adaptation_rationale_cn": "...", '
                    '"image_gen_prompt_en": "Create a high-converting 1:1 square (1024x1024) commercial Meta feed advertisement poster... 1. [BACKGROUND & ATMOSPHERE]: ... 2. [TOP HEADER & BOLD AD TYPOGRAPHY]: ... 3. [HIGH-IMPACT OFFER BADGE]: ... 4. [HERO PRODUCT & RAZOR-SHARP LABELS]: ... 5. [BOTTOM 4-ICON TRUST BAR]: ... 6. [STRICT COMPLIANCE EXCLUSIONS]: ...", '
                    '"primary_text": "...", "headline": "...", "description": "..."}'
                )
                out_s = LLMRouter(settings).generate_json(usr_one, system_prompt=sys_cross, use_pro=False, reasoning_effort="low")
                if isinstance(out_s, dict):
                    out_s["site_id"] = sb["site_id"]
                return out_s

            with ThreadPoolExecutor(max_workers=min(6, 1 + len(sibling_briefs))) as pool:
                f_same = pool.submit(_call_same)
                f_sibs = [pool.submit(_call_one_sibling, sb) for sb in sibling_briefs]
                res_same = f_same.result() or {}
                clones_collected = [f.result() for f in f_sibs]
            ai_out = {
                **res_same,
                "cross_site_clones": [c for c in clones_collected if isinstance(c, dict) and c.get("site_id")],
            }
        else:
            ai_out = router.generate_json(
                usr_same,
                system_prompt=sys_same,
                image_bytes=img_bytes,
                use_pro=False,
                reasoning_effort="low",
            )

    rec_mode = str((ai_out or {}).get("recommended_primary_mode") or def_mode).strip().upper()
    if rec_mode not in REUSE_MODE_BADGES_CN:
        rec_mode = def_mode

    deriv_reason_tail = (
        "频次已接近疲劳阈值，建议保留原钩子与阶梯报价逻辑，使用下方新机位衍生图同站接力。"
        if freq_val >= 2.35
        else "该赢家已在主力池稳定出单（CPA 显著优于预警线），建议保持原帖稳产的同时，用下方新机位衍生图同站扩圈储备接力素材。"
    )
    default_diag_cn = (
        f"当前素材在 {cv.get('site_display_name')} 已累计花费 ${spend_usd:.2f}、实付 {paid_cnt} 单"
        + (f"（单均 CPA ${cpa_usd:.2f} vs 预警线 ${be_cpa:.2f}）" if cpa_usd is not None else "")
        + f"，站内高意向客群活跃，频次 {freq_val:.2f}；{pixel_stage_cn}。"
        + (
            deriv_reason_tail
            if rec_mode == "SAME_SITE_DERIVATIVE"
            else (
                "建议在 Meta 后台选『使用现有帖子』锁死原帖 Post ID 承接社交点赞评论背书，并直接沿用原 ?cr=Cxxxx 追踪链接稳步放量（单次加幅 <=20%）。"
                if rec_mode == "POST_ID_MAIN_SCALE"
                else (
                    "美区模型已跑通且尚未覆盖波多黎各（PR），建议单独建波多黎各独立系列复用该胜图获取更低竞价流量。"
                    if rec_mode == "CROSS_GEO_PR_FEEDER"
                    else "当前处于测试样本积累窗口，请保持预算与定向锁手不动，待跑满保护窗后再执行晋升或衍生。"
                )
            )
        )
    )
    ai_diag_cn = str((ai_out or {}).get("ai_diagnosis_summary_cn") or default_diag_cn).strip()

    default_post_steps = [
        (
            f"① 仓位动作：{pixel_stage_cn} — "
            + (
                f"本站已有 {origin_winners_cnt} 条达标赢家，合入 70% 主力销量 CBO 系列（开启赋能型广告系列预算 On）"
                if origin_winners_cnt >= 2
                else "当前保持独立 1-1-1 赢家扩量系列，单次上调日预算不超过 +20%（避免触发重新学习）"
            )
        ),
        "② 锁原帖背书：在广告层级『广告设置』切换为『使用现有帖子 (Use existing post)』，填入原出单帖 Post ID，100% 继承历史点赞与询单评论社交背书。",
        f"③ 严禁换新 C 码：继续沿用原追踪链接 `{cv.get('tracking_url') or ('?cr=' + str(cv.get('store_cr_code') or ''))}`（Meta 动态 `utm_campaign` 会自动区分测款组与主力组流量，换码反而切断数据血缘）。",
    ]
    raw_steps = (ai_out or {}).get("post_id_scale_steps_cn")
    post_steps = [str(s) for s in raw_steps if str(s).strip()] if isinstance(raw_steps, list) and raw_steps else default_post_steps

    # PR Feeder Pack
    ai_pr = (ai_out or {}).get("pr_feeder_pack") if isinstance((ai_out or {}).get("pr_feeder_pack"), dict) else {}
    pr_pack = {
        "should_expand_pr": bool(ai_pr.get("should_expand_pr")) if "should_expand_pr" in ai_pr else (not has_pr_run and sec_cap >= 15.0),
        "already_tested_in_pr": has_pr_run,
        "secondary_geo_cap_usd": sec_cap,
        "rationale_cn": str(
            ai_pr.get("rationale_cn")
            or (
                f"波多黎各（PR）竞价成本更低，单独建 1-1-1 波多黎各测试系列（预算上限 ${sec_cap:g}/天），复用原 `{cv.get('store_cr_code') or 'Cxxxx'}` 链接并改用价格优势与物流时效文案即可低成本拓量。"
                if not has_pr_run
                else "该素材已有波多黎各投放记录，可关注频次按需补充波多黎各本地化新图。"
            )
        ),
        "primary_text": str(
            ai_pr.get("primary_text")
            or f"{origin_brand} Verified >=99% HPLC 10-Vial Lyophilized Kits ({origin_sku_join}) — Direct 7-11 business day delivery to Puerto Rico (7-11 días) with Free Shipping over $285 and ZERO island surcharges! {origin_promo_en}."
        ),
        "headline": str(ai_pr.get("headline") or f"{origin_brand} · Puerto Rico 7-11D Cold-Chain ({origin_sku_join})"),
        "description": str(ai_pr.get("description") or "Zero Island Surcharges · >=99% Batch COA · Direct Online Order"),
    }

    # Same-Site Anti-Fatigue Derivative Pack
    ai_deriv = (ai_out or {}).get("anti_fatigue_derivative") if isinstance((ai_out or {}).get("anti_fatigue_derivative"), dict) else {}
    raw_deriv_prompt = str(ai_deriv.get("image_gen_prompt_en") or "").strip()
    if _is_ai_poster_prompt_safe(raw_deriv_prompt, max_allowed_pct=origin_max_pct):
        deriv_prompt_en = raw_deriv_prompt
    else:
        deriv_prompt_en = build_english_image_gen_prompt(
            brand_name=origin_brand,
            sku_codes=origin_sku_codes,
            sku_items=origin_skus,
            skin=deriv_skin,
            hook_tag=str(cv.get("hook_tag") or "现货库存"),
            selling_point_tag=str(cv.get("selling_point_tag") or "纯度"),
            country_code=origin_cc,
            promo_badge_en=origin_badge_en,
            layout_archetype_en=str(ai_deriv.get("chosen_layout_type_cn") or ""),
        )
    deriv_pack = {
        "site_id": origin_sid,
        "country_code": origin_cc,
        "chosen_layout_type_cn": str(ai_deriv.get("chosen_layout_type_cn") or "同站单变量防疲劳商业海报"),
        "rationale_cn": str(
            ai_deriv.get("rationale_cn")
            or f"保留原胜图『{cv.get('hook_tag') or '源头实力'}×{cv.get('selling_point_tag') or '纯度'}』成交内核，单变量切换机位载体为「{deriv_skin['camera_angle_cn']} + {deriv_skin['scene_carrier_cn']}」打破同户审美疲劳。"
        ),
        "locked_skin": deriv_skin,
        "recommended_skus": [
            {"sku_code": s["sku_code"], "spec_label": s["spec_label"], "retail_price_usd": s["retail_price_usd"]}
            for s in origin_skus
        ],
        "image_gen_prompt_en": deriv_prompt_en,
        "ad_copy_pack": {
            "primary_text": str(
                ai_deriv.get("primary_text")
                or cv.get("primary_text")
                or f"{origin_brand} Factory-Direct >=99% HPLC COA 10-Vial Kits ({origin_sku_join}) in US cold-chain stock. {origin_promo_en}."
            ),
            "headline": str(ai_deriv.get("headline") or cv.get("headline_text") or f"{origin_brand} · >=99% COA Kits ({origin_sku_join})"),
            "description": str(ai_deriv.get("description") or cv.get("description_text") or "5-8 Day Tracked Dispatch · Tiered Bulk Pricing"),
        },
    }

    from .compliance_scanner import collect_all_site_domains, sanitize_ad_copy_prohibitions, sanitize_copy_dict_prohibitions

    all_site_doms = collect_all_site_domains(reg)
    pr_pack = sanitize_copy_dict_prohibitions(pr_pack, all_site_doms, is_spanish=True)
    deriv_pack["ad_copy_pack"] = sanitize_copy_dict_prohibitions(deriv_pack["ad_copy_pack"], all_site_doms)

    prim_u, _ = resolve_creative_media_urls(seed_global_cr_id, cv.get("file_path"), cv.get("thumb_url"))

    result: dict[str, Any] = {
        "ok": True,
        "seed_global_cr_id": seed_global_cr_id,
        "seed_store_cr_code": cv.get("store_cr_code") or "",
        "seed_site_id": origin_sid,
        "seed_site_name": cv.get("site_display_name") or origin_sid,
        "seed_image_url": prim_u,
        "tracking_url": cv.get("tracking_url") or "",
        "can_promote_now": can_promote,
        "pixel_stage_code": pixel_stage_code,
        "pixel_stage_cn": pixel_stage_cn,
        "recommended_primary_mode": rec_mode,
        "recommended_mode_badge_cn": REUSE_MODE_BADGES_CN[rec_mode],
        "ai_diagnosis_summary_cn": ai_diag_cn,
        "same_site_plan": {
            "post_id_scale_steps_cn": post_steps,
            "keep_same_cr_note_cn": "同站锁帖晋升主力或同站跨投波多黎各副仓时，请直接沿用原 ?cr=Cxxxx 链接（严禁换新 C 码切断历史累积转化血缘）！仅当生成全新防疲劳衍生新图时才申领新 C 码。",
            "pr_feeder_pack": pr_pack,
            "anti_fatigue_derivative": deriv_pack,
        },
    }

    if is_admin:
        ai_dna = (ai_out or {}).get("core_winning_dna")
        core_dna = [str(x).strip() for x in ai_dna[:3] if str(x).strip()] if isinstance(ai_dna, list) and len(ai_dna) >= 3 else core_dna_default[:3]
        ai_clones_by_site = {
            str(item.get("site_id")): item
            for item in ((ai_out or {}).get("cross_site_clones") or [])
            if isinstance(item, dict) and item.get("site_id")
        }
        cross_site_prescriptions: list[dict[str, Any]] = []
        for idx, (ts, tskin) in enumerate(zip(sibling_sites, sibling_skins)):
            tsid = str(ts["site_id"])
            t_brand = str(ts.get("current_brand_name") or ts.get("site_display_name") or tsid).strip()
            t_dom = str(ts.get("active_clean_domain") or "").strip()
            t_buyer = buyer_by_site.get(tsid, {"user_id": "u_admin", "display_name": "对应投手"})
            t_skus = select_profit_safe_staggered_skus(reg, tsid, slot_idx=idx + 1, sku_bundle_tier="WHALE_KIT")
            t_codes = list(dict.fromkeys(s["sku_code"] for s in t_skus))
            t_sku_join = " / ".join(t_codes[:4])
            t_p_cn, t_p_en, t_badge_en = _extract_site_promo_summary(ts)
            t_max_pct = _max_promo_pct(ts)

            hit = ai_clones_by_site.get(tsid) or {}
            raw_clone_prompt = str(hit.get("image_gen_prompt_en") or "").strip()
            # Enforce strict "NEVER pass raw image" rule + nuclear safety check
            if (
                _is_ai_poster_prompt_safe(raw_clone_prompt, max_allowed_pct=t_max_pct)
                and "传原图" not in raw_clone_prompt
                and "original image" not in raw_clone_prompt.lower()
            ):
                clone_prompt_en = raw_clone_prompt
            else:
                clone_prompt_en = build_english_image_gen_prompt(
                    brand_name=t_brand,
                    sku_codes=t_codes,
                    sku_items=t_skus,
                    skin=tskin,
                    hook_tag=str(cv.get("hook_tag") or "源头厂家"),
                    selling_point_tag=str(cv.get("selling_point_tag") or "纯度"),
                    country_code="US",
                    promo_badge_en=t_badge_en,
                    layout_archetype_en=str(hit.get("chosen_layout_type_cn") or ""),
                )

            default_clone_copy = (
                f"{t_brand} Factory-Direct Lyophilized 10-Vial Kits ({t_sku_join}) — Engineered for research clinics, labs & volume buyers.\n\n"
                f"Skip middleman markups with verified >=99% batch HPLC COA purity and temperature-controlled US stock.\n\n"
                f"{t_p_en}. View live multi-kit tiered pricing — tap 'Shop Now' below."
            )
            raw_ai_copy = str(hit.get("primary_text") or "").strip()
            final_clone_copy = sanitize_ad_copy_prohibitions(raw_ai_copy or default_clone_copy, all_site_doms)
            clone_hl = sanitize_ad_copy_prohibitions(str(hit.get("headline") or f"{t_brand} · >=99% COA 10-Vial Kits ({t_sku_join})").strip(), all_site_doms)
            clone_ds = sanitize_ad_copy_prohibitions(str(hit.get("description") or "Factory-Direct Tiered Pricing · 5-8 Day US Dispatch").strip(), all_site_doms)
            cross_site_prescriptions.append(
                {
                    "site_id": tsid,
                    "site_display_name": ts["site_display_name"],
                    "buyer_user_id": t_buyer["user_id"],
                    "buyer_name": t_buyer["display_name"],
                    "brand_name": t_brand,
                    "domain": t_dom,
                    "hook_tag": str(cv.get("hook_tag") or "源头厂家"),
                    "selling_point_tag": str(cv.get("selling_point_tag") or "纯度"),
                    "landing_type": str(cv.get("landing_type") or "CATEGORY").upper(),
                    "chosen_layout_type_cn": str(hit.get("chosen_layout_type_cn") or "异构商业信息流海报"),
                    "visual_direction": f"{tskin['camera_angle_cn']} + {tskin['scene_carrier_cn']}",
                    "layout_guardrail": (
                        str(hit.get("adaptation_rationale_cn") or "").strip()
                        or f"只传爆款获客配方、严禁传原图！已锁定排他皮相【{tskin['camera_angle_cn']} + {tskin['scene_carrier_cn']} + {tskin['vial_arrangement_cn']}】，品牌标设为『{t_brand}』，确保跨 BM 画面 pHash < 80%。"
                    ),
                    "locked_skin": tskin,
                    "recommended_skus": t_skus,
                    "promo_rule_cn": t_p_cn,
                    "image_prompt": clone_prompt_en,
                    "image_gen_prompt_en": clone_prompt_en,
                    "ad_copy": final_clone_copy,
                    "ad_copy_pack": {
                        "primary_text": final_clone_copy,
                        "headline": clone_hl,
                        "description": clone_ds,
                        "promo_rule_cn": t_p_cn,
                        "url_params_reminder_cn": "完整带 ?cr=Cxxxx 探针的追踪链接请粘贴至 Meta『网站网址 (Website URL)』，底下的『网址参数 (URL parameters)』框保持留空。",
                    },
                }
            )

        result["core_winning_dna"] = core_dna
        result["prescriptions"] = cross_site_prescriptions
        result["cross_site_gene_clones"] = cross_site_prescriptions

    return result


def dispatch_reuse_prescriptions_to_buyers(
    settings: Any,
    con: sqlite3.Connection,
    payload: dict[str, Any],
    *,
    actor_user: dict[str, Any],
) -> dict[str, Any]:
    """Persist AI-diagnosed reuse prescriptions into `creative_prescriptions_log` so buyers execute them in 1 click.

    Modes:
    - `SAME_SITE_DERIVATIVE` / `SAME_SITE_PR`: Accessible to `BUYER` (own site) or `ADMIN`.
      Writes a `WINNER_DERIVATIVE` prescription onto `seed_site_id` and returns 1-click `adopt_prefill`.
    - `CROSS_SITE_GENE_CLONE`: Accessible strictly to `ADMIN`.
      Writes strictly desensitized `WINNER_GENE_CLONE` prescriptions into target sibling sites' queues
      (zero raw image, zero origin site domain/ID leaked to sibling buyers, while recording `parent_seed_cr_id`
      for automatic L1 bloodline stamping on link confirmation).
    """
    seed_id = str(payload.get("seed_global_cr_id") or "").strip()
    if not seed_id:
        raise ValueError("缺少种子素材编号 seed_global_cr_id")

    dispatch_mode = str(payload.get("dispatch_mode") or "CROSS_SITE_GENE_CLONE").strip().upper()
    role = str(actor_user.get("role") or "BUYER").upper()

    seed_row = con.execute("SELECT * FROM creatives_vault WHERE global_cr_id = ?", (seed_id,)).fetchone()
    if not seed_row:
        raise ValueError(f"未找到种子素材: {seed_id}")
    seed_cv = dict(seed_row)
    origin_sid = str(seed_cv["site_id"])

    now_iso = utc_now_iso()
    date_compact = now_iso[:10].replace("-", "")

    if dispatch_mode in ("SAME_SITE_DERIVATIVE", "SAME_SITE_PR"):
        if role != "ADMIN" and origin_sid not in (actor_user.get("allowed_site_ids") or []):
            raise PermissionError("无权操作其他站点的赛马素材")
        plan = payload.get("reuse_plan")
        if not isinstance(plan, dict) or not plan.get("same_site_plan"):
            plan = diagnose_horse_race_reuse_plan(
                settings,
                con,
                seed_id,
                viewer_role=role,
                viewer_user_id=actor_user.get("user_id"),
                allow_llm=bool(payload.get("allow_llm", True)),
            )
        ssp = plan["same_site_plan"]
        deriv = ssp["anti_fatigue_derivative"]
        pr_pack = ssp["pr_feeder_pack"]
        target_cc = "PR" if dispatch_mode == "SAME_SITE_PR" else str(deriv.get("country_code") or "US").upper()
        skin = deriv["locked_skin"]
        occ_info = get_occupied_visual_skins(con, country_code=target_cc, exclude_site_id=origin_sid, viewer_role="BUYER")
        site_obj = DynamicRegistry(con).get_site(origin_sid) or {"site_id": origin_sid}
        promo_cn, _, _ = _extract_site_promo_summary(site_obj)

        copy_pack = (
            {
                "primary_text": pr_pack["primary_text"],
                "headline": pr_pack["headline"],
                "description": pr_pack["description"],
                "promo_rule_cn": promo_cn,
                "url_params_reminder_cn": "完整带 ?cr=Cxxxx 探针的追踪链接请粘贴至 Meta『网站网址 (Website URL)』，底下的『网址参数 (URL parameters)』框保持留空。",
            }
            if target_cc == "PR"
            else {
                **deriv["ad_copy_pack"],
                "promo_rule_cn": promo_cn,
                "url_params_reminder_cn": "完整带 ?cr=Cxxxx 探针的追踪链接请粘贴至 Meta『网站网址 (Website URL)』，底下的『网址参数 (URL parameters)』框保持留空。",
            }
        )
        rx_id = f"rx_{date_compact}_{origin_sid}_dv_{uuid.uuid4().hex[:4]}"
        bullets = [
            f"源自本站赛马潜力/赢家素材 `{seed_id}` 的 AI 单变量防疲劳衍生方案（{deriv.get('chosen_layout_type_cn') or '商业海报'}）。",
            str(pr_pack["rationale_cn"] if target_cc == "PR" else deriv["rationale_cn"]),
            f"已锁定新视觉皮相「{skin['camera_angle_cn']} + {skin['scene_carrier_cn']} + {skin['vial_arrangement_cn']}」，避免同户素材自相残杀。",
        ]
        ev_trace = {
            "summary_reason_cn": " ".join(bullets),
            "bullets_cn": bullets,
            "parent_seed_cr_id": seed_id,
            "reuse_mode": dispatch_mode,
            "occupied_pairs_avoided_count": occ_info["occupied_pairs_count"],
        }
        con.execute(
            """
            INSERT INTO creative_prescriptions_log (
                prescription_id, site_id, target_user_id, country_code, allocation_bucket,
                slot_key_used, sampled_score, recommended_hook_tag, recommended_selling_tag,
                recommended_landing_type, recommended_skus_json,
                locked_camera_angle, locked_scene_carrier, locked_vial_arrangement, locked_cap_palette,
                avoided_skins_json, evidence_trace_json, image_gen_prompt_en, ad_copy_pack_json,
                buyer_guardrail_note_cn, status, created_at
            ) VALUES (?, ?, ?, ?, 'WINNER_DERIVATIVE', ?, 0.92, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ISSUED', ?)
            """,
            (
                rx_id,
                origin_sid,
                actor_user.get("user_id") or "u_admin",
                target_cc,
                f"DERIV|{target_cc}|{seed_id}",
                str(seed_cv.get("hook_tag") or "现货库存"),
                str(seed_cv.get("selling_point_tag") or "纯度"),
                str(seed_cv.get("landing_type") or "CATEGORY").upper(),
                json.dumps(deriv["recommended_skus"], ensure_ascii=False),
                skin["camera_angle_tag"],
                skin["scene_carrier_tag"],
                skin["vial_arrangement_tag"],
                skin["cap_palette_tag"],
                json.dumps(occ_info["avoided_skins_desensitized"], ensure_ascii=False),
                json.dumps(ev_trace, ensure_ascii=False),
                deriv["image_gen_prompt_en"],
                json.dumps(copy_pack, ensure_ascii=False),
                "同站赢家防疲劳衍生：请复制上方英文生图提示词生成全新画面后再申领新 Cxxxx 链接入 30% 测款池。",
                now_iso,
            ),
        )
        con.commit()
        adopted_bundle = adopt_prescription_for_link_studio(con, rx_id, viewer_role=role)
        return {
            "ok": True,
            "dispatch_mode": dispatch_mode,
            "dispatched_count": 1,
            "prescription_id": rx_id,
            "adopt_bundle": adopted_bundle,
        }

    # ---- Cross-Site Safe Gene Clone Dispatch (`ADMIN` ONLY) ----
    if role != "ADMIN":
        raise PermissionError("仅超级管理员可派发跨站爆款基因复用任务单")

    target_filter = {str(x).strip() for x in (payload.get("target_site_ids") or []) if str(x).strip()}
    pre_clones = payload.get("prescriptions") or payload.get("cross_site_gene_clones")
    core_dna = payload.get("core_winning_dna")
    if not isinstance(pre_clones, list) or not pre_clones:
        full_plan = diagnose_horse_race_reuse_plan(
            settings,
            con,
            seed_id,
            viewer_role="ADMIN",
            viewer_user_id=actor_user.get("user_id"),
            allow_llm=bool(payload.get("allow_llm", True)),
        )
        pre_clones = full_plan.get("cross_site_gene_clones") or []
        core_dna = full_plan.get("core_winning_dna") or []

    dna_list = [str(x).strip() for x in (core_dna or []) if str(x).strip()][:3]
    dispatched_rows: list[dict[str, Any]] = []

    for idx, cp_item in enumerate(pre_clones, start=1):
        tsid = str(cp_item.get("site_id") or "").strip()
        if not tsid or tsid == origin_sid:
            continue
        if target_filter and tsid not in target_filter:
            continue

        # Expire previous un-adopted clone from the same seed on `tsid` so re-dispatching cleanly updates it
        old_clones = con.execute(
            "SELECT prescription_id, evidence_trace_json FROM creative_prescriptions_log WHERE site_id = ? AND status = 'ISSUED' AND allocation_bucket = 'WINNER_GENE_CLONE'",
            (tsid,),
        ).fetchall()
        for oc in old_clones:
            try:
                oev = json.loads(oc["evidence_trace_json"] or "{}")
                if oev.get("parent_seed_cr_id") == seed_id:
                    con.execute("UPDATE creative_prescriptions_log SET status = 'EXPIRED' WHERE prescription_id = ?", (oc["prescription_id"],))
            except ValueError:
                pass

        skin = cp_item.get("locked_skin") or {
            "camera_angle_tag": "TOP_DOWN_45",
            "camera_angle_cn": CAMERA_ANGLE_LABELS_CN["TOP_DOWN_45"],
            "scene_carrier_tag": "BLISTER_TRAY",
            "scene_carrier_cn": SCENE_CARRIER_LABELS_CN["BLISTER_TRAY"],
            "vial_arrangement_tag": "TEN_KIT_BOX",
            "vial_arrangement_cn": VIAL_ARRANGEMENT_LABELS_CN["TEN_KIT_BOX"],
            "cap_palette_tag": "BLUE_SILVER",
            "cap_palette_cn": CAP_PALETTE_LABELS_CN["BLUE_SILVER"],
        }
        occ_t = get_occupied_visual_skins(con, country_code="US", exclude_site_id=tsid, viewer_role="BUYER")
        rx_id = f"rx_{date_compact}_{tsid}_gc{idx:02d}_{uuid.uuid4().hex[:4]}"

        # STRICT DESENSITIZATION: Zero origin site_id / domain / brand / raw image exposed to sibling buyer!
        desens_bullets = [
            "🏆 全队赛马验证胜图基因下发（只传抽象获客配方 · 严禁索要或上传其他站点原图，防跨 BM 视觉同源连坐）！",
            *([f"必留出单基因：{d}" for d in dna_list[:2]] if dna_list else ["必留出单基因：10支整盒阶梯批发实力定位 + >=99% HPLC COA 纯度锚点"]),
            f"跨站防撞排他锁已自动避开全队在投机位，为你锁定本站专属「{skin.get('camera_angle_cn') or skin['camera_angle_tag']} + {skin.get('scene_carrier_cn') or skin['scene_carrier_tag']} + {skin.get('vial_arrangement_cn') or skin['vial_arrangement_tag']}」。",
        ]
        ev_trace = {
            "summary_reason_cn": " ".join(desens_bullets),
            "bullets_cn": desens_bullets,
            "parent_seed_cr_id": seed_id,  # Stripped automatically for non-ADMIN in `_format_prescription_row_for_client`!
            "source_site_id": origin_sid,  # Stripped automatically for non-ADMIN in `_format_prescription_row_for_client`!
            "occupied_pairs_avoided_count": occ_t["occupied_pairs_count"],
        }
        ad_pack = cp_item.get("ad_copy_pack") or {
            "primary_text": str(cp_item.get("ad_copy") or ""),
            "headline": f"{cp_item.get('brand_name') or 'Direct Supply'} · >=99% COA 10-Vial Kits",
            "description": "Factory-Direct Tiered Pricing · 5-8 Day Tracked US Dispatch",
            "promo_rule_cn": str(cp_item.get("promo_rule_cn") or ""),
            "url_params_reminder_cn": "完整带 ?cr=Cxxxx 探针的追踪链接请粘贴至 Meta『网站网址 (Website URL)』，底下的『网址参数 (URL parameters)』框保持留空。",
        }
        guardrail_cn = (
            "跨站爆款基因安全克隆纪律：严禁向同事索要原图微调（上新防撞门会自动拦截 pHash >= 80% 同源图）！"
            "请直接复制上方英文独立商业海报生图指令生成全新底图，并点击『一键采用并去生成 Cxxxx 链接』入本站 30% 测款池。"
        )
        target_uid = str(cp_item.get("buyer_user_id") or "").strip()
        if not target_uid:
            u_hit = con.execute(
                "SELECT user_id FROM site_buyer_assignments WHERE site_id = ? AND effective_to_gmt IS NULL ORDER BY CASE WHEN assignment_role='PRIMARY_BUYER' THEN 0 ELSE 1 END LIMIT 1",
                (tsid,),
            ).fetchone()
            target_uid = str(u_hit["user_id"]) if u_hit else "u_admin"

        con.execute(
            """
            INSERT INTO creative_prescriptions_log (
                prescription_id, site_id, target_user_id, country_code, allocation_bucket,
                slot_key_used, sampled_score, recommended_hook_tag, recommended_selling_tag,
                recommended_landing_type, recommended_skus_json,
                locked_camera_angle, locked_scene_carrier, locked_vial_arrangement, locked_cap_palette,
                avoided_skins_json, evidence_trace_json, image_gen_prompt_en, ad_copy_pack_json,
                buyer_guardrail_note_cn, status, created_at
            ) VALUES (?, ?, ?, 'US', 'WINNER_GENE_CLONE', ?, 0.96, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ISSUED', ?)
            """,
            (
                rx_id,
                tsid,
                target_uid,
                f"GENE_CLONE|US|{tsid}",
                str(cp_item.get("hook_tag") or "源头厂家"),
                str(cp_item.get("selling_point_tag") or "纯度"),
                str(cp_item.get("landing_type") or "CATEGORY").upper(),
                json.dumps(cp_item.get("recommended_skus") or [], ensure_ascii=False),
                skin["camera_angle_tag"],
                skin["scene_carrier_tag"],
                skin["vial_arrangement_tag"],
                skin["cap_palette_tag"],
                json.dumps(occ_t["avoided_skins_desensitized"], ensure_ascii=False),
                json.dumps(ev_trace, ensure_ascii=False),
                str(cp_item.get("image_gen_prompt_en") or cp_item.get("image_prompt") or ""),
                json.dumps(ad_pack, ensure_ascii=False),
                guardrail_cn,
                now_iso,
            ),
        )
        raw_ins = con.execute("SELECT * FROM creative_prescriptions_log WHERE prescription_id = ?", (rx_id,)).fetchone()
        dispatched_rows.append(
            {
                "prescription_id": rx_id,
                "site_id": tsid,
                "site_display_name": cp_item.get("site_display_name") or tsid,
                "buyer_name": cp_item.get("buyer_name") or "对应投手",
                "prescription": _format_prescription_row_for_client(dict(raw_ins), viewer_role="ADMIN"),
            }
        )

    con.commit()
    return {
        "ok": True,
        "dispatch_mode": "CROSS_SITE_GENE_CLONE",
        "seed_global_cr_id": seed_id,
        "dispatched_count": len(dispatched_rows),
        "dispatched": dispatched_rows,
    }
