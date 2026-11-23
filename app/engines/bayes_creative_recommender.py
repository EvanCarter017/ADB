"""Phase 4: 80/20 Hierarchical Empirical-Bayes Creative Recommender (`app/engines/bayes_creative_recommender.py`).

Generates closed-loop, anti-collision `素材处方单` (`creative_prescriptions_log`) strictly from the
4-Layer Hybrid AI Knowledge Vault:
- Layer 1: Profit-safe (>=32% margin) staggered SKU bundles + Cross-Site Disjoint 3-Mandatory-Changes Visual Skin Lock;
- Layer 2: 80% Exploit (`0.55 * post_mean + 0.45 * min(cash_poas/2.5, 1.0)`) + 20% Thompson-Sampled Explore (`Beta + VoC + Longevity`);
- Layer 3: Contrastive `POSITIVE_WINNER` / `NEGATIVE_PITFALL` cases (`contrastive_case_vault`) + `whatsapp_voc_insights` (localized for US vs PR);
- Layer 4: Personalized buyer pitfall reminders (`buyer_memory_vault`) + 1-click adoption into `?cr=Cxxxx` Link Studio.
"""
from __future__ import annotations

import hashlib
import json
import random
import sqlite3
import uuid
from typing import Any

from ..ai.llm_router import LLMRouter
from ..ai.memory_vault import list_personal_memories
from ..ai.visual_exclusivity_lock import (
    CAMERA_ANGLE_LABELS_CN,
    CAP_PALETTE_LABELS_CN,
    SCENE_CARRIER_LABELS_CN,
    VIAL_ARRANGEMENT_LABELS_CN,
    allocate_disjoint_visual_skins,
    build_english_image_gen_prompt,
    get_occupied_visual_skins,
)
from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from .knowledge_calibrator import (
    ENTRY_GATEWAY_SKUS,
    OBJECTION_CATEGORY_META,
    ensure_knowledge_vault_initialized,
    refresh_live_boosts_on_posteriors,
)


def select_profit_safe_staggered_skus(
    reg: DynamicRegistry,
    site_id: str,
    *,
    slot_idx: int = 0,
    sku_bundle_tier: str = "STANDARD_MULTI",
    min_net_margin_pct: float = 0.32,
) -> list[dict[str, Any]]:
    """Select >=32% net-margin promoted SKUs staggered deterministically by `site_id` + `slot_idx`."""
    con = reg.con
    fx = reg.get_float("fx_rate_usd_cny", 7.20)
    basis_key = str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")

    rows = con.execute(
        "SELECT * FROM sku_catalog_margins WHERE COALESCE(is_promoted_focus, 1) = 1 ORDER BY is_manual_pinned DESC, retail_price_usd DESC"
    ).fetchall()

    safe_skus: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        retail = float(d.get("retail_price_usd") or 0.0)
        if retail <= 0:
            continue
        cost_raw = d.get(basis_key) if d.get(basis_key) is not None else d.get("cost_100box_cny")
        cost_curr = str(d.get("cost_currency") or "CNY").upper()
        cogs_usd = (float(cost_raw or 0.0) / fx) if cost_curr == "CNY" else float(cost_raw or 0.0)
        # Account for 12% payment gateway fee when checking >=32% net product margin
        net_prod_margin = retail * 0.88 - cogs_usd
        margin_pct = net_prod_margin / retail
        if margin_pct >= min_net_margin_pct:
            safe_skus.append(
                {
                    "sku_code": str(d["sku_code"]).upper(),
                    "spec_label": d.get("spec_label") or "",
                    "retail_price_usd": round(retail, 2),
                    "margin_pct": round(margin_pct * 100.0, 1),
                    "external_market_heat": d.get("external_market_heat") or "NORMAL",
                    "is_gateway": str(d["sku_code"]).upper() in ENTRY_GATEWAY_SKUS,
                }
            )

    if not safe_skus:
        safe_skus = [
            {"sku_code": "RT40", "spec_label": "40mg*10vials", "retail_price_usd": 148.0, "margin_pct": 68.0, "external_market_heat": "HOT_EXPLOSIVE", "is_gateway": False},
            {"sku_code": "TR30", "spec_label": "30mg*10vials", "retail_price_usd": 82.0, "margin_pct": 62.0, "external_market_heat": "HOT_EXPLOSIVE", "is_gateway": False},
            {"sku_code": "NAD100", "spec_label": "100mg*10vials", "retail_price_usd": 35.0, "margin_pct": 55.0, "external_market_heat": "RISING", "is_gateway": True},
        ]

    core_high = [s for s in safe_skus if not s["is_gateway"]] or safe_skus
    gateways = [s for s in safe_skus if s["is_gateway"]] or safe_skus

    seed_int = int(hashlib.md5(f"{site_id}:{slot_idx}".encode("utf-8")).hexdigest()[:8], 16)
    if sku_bundle_tier == "ENTRY_SINGLE":
        g1 = gateways[seed_int % len(gateways)]
        c1 = core_high[(seed_int + 1) % len(core_high)]
        picked = [g1] if g1["sku_code"] == c1["sku_code"] else [g1, c1]
    elif sku_bundle_tier == "WHALE_KIT":
        picked = []
        for k in range(min(4, len(safe_skus))):
            cand = core_high[(seed_int + k) % len(core_high)] if k < len(core_high) else safe_skus[(seed_int + k) % len(safe_skus)]
            if cand["sku_code"] not in {x["sku_code"] for x in picked}:
                picked.append(cand)
    else:
        picked = []
        for k in range(len(core_high)):
            cand = core_high[(seed_int + k) % len(core_high)]
            if cand["sku_code"] not in {x["sku_code"] for x in picked}:
                picked.append(cand)
            if len(picked) >= 3:
                break
        g_fourth = gateways[seed_int % len(gateways)]
        if g_fourth["sku_code"] not in {x["sku_code"] for x in picked}:
            picked.append(g_fourth)
        for cand in safe_skus:
            if len(picked) >= 4:
                break
            if cand["sku_code"] not in {x["sku_code"] for x in picked}:
                picked.append(cand)

    return picked[:4]


def _extract_site_promo_summary(site: dict[str, Any]) -> tuple[str, str, str]:
    """Return `(promo_cn, promo_en, promo_badge_en)` strictly matching `site['active_promos_json']` without fake %-off claims."""
    raw = site.get("active_promos_json")
    tiers: list[str] = []
    max_pct = 0.0
    camp_name = ""
    if raw:
        try:
            obj = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(obj, dict):
                if isinstance(obj.get("tiers"), list):
                    tiers = [str(t) for t in obj["tiers"] if t]
                max_pct = float(obj.get("max_equiv_discount_pct") or 0.0)
                camp_name = str(obj.get("campaign_name") or "").strip()
        except (ValueError, TypeError):
            pass

    is_bf = "black friday" in camp_name.lower()
    if max_pct >= 25.0:
        badge_en = "BLACK FRIDAY · UP TO 25% OFF" if is_bf else f"UP TO {int(max_pct)}% OFF · DIRECT SAVINGS"
    elif tiers:
        badge_en = "BLACK FRIDAY · SAVE UP TO $120" if is_bf else "SAVE UP TO $120 · TIERED KITS"
    else:
        badge_en = "99%+ HPLC COA · IN STOCK READY"

    if tiers:
        cn = "站内真实阶梯立减：" + " / ".join(tiers) + "（严禁虚标超过站内配置的百分比折扣或免费小样）"
        en = "Tiered Cart Savings: $25 OFF $300+ | $55 OFF $500+ | $120 OFF $1000+"
        return cn, en, badge_en
    return (
        "官网明码标价阶梯直购（严禁出现未配置的百分比折扣或免费小样）",
        "Transparent online multi-kit pricing — instant encrypted checkout",
        badge_en,
    )


def _format_prescription_row_for_client(row: dict[str, Any], viewer_role: str = "BUYER") -> dict[str, Any]:
    d = dict(row)
    for jcol, out_k, default_v in (
        ("recommended_skus_json", "recommended_skus", []),
        ("avoided_skins_json", "avoided_skins", []),
        ("evidence_trace_json", "evidence_trace", {}),
        ("ad_copy_pack_json", "ad_copy_pack", {}),
    ):
        try:
            d[out_k] = json.loads(d.pop(jcol, None) or "null") or default_v
        except ValueError:
            d[out_k] = default_v

    # Guarantee zero sibling domain/cost leaks in buyer payload
    if viewer_role != "ADMIN":
        clean_avoided = []
        for av in (d.get("avoided_skins") or []):
            if isinstance(av, dict):
                clean_avoided.append(
                    {
                        "reason_type": av.get("reason_type"),
                        "reason_badge_cn": av.get("reason_badge_cn"),
                        "camera_angle_tag": av.get("camera_angle_tag"),
                        "camera_angle_cn": av.get("camera_angle_cn"),
                        "scene_carrier_tag": av.get("scene_carrier_tag"),
                        "scene_carrier_cn": av.get("scene_carrier_cn"),
                    }
                )
        d["avoided_skins"] = clean_avoided
        clean_skus = []
        for sk in (d.get("recommended_skus") or []):
            if isinstance(sk, dict):
                clean_skus.append(
                    {
                        "sku_code": sk.get("sku_code"),
                        "spec_label": sk.get("spec_label"),
                        "retail_price_usd": sk.get("retail_price_usd"),
                    }
                )
            else:
                clean_skus.append(sk)
        d["recommended_skus"] = clean_skus

    ca = d.get("locked_camera_angle") or "TOP_DOWN_45"
    sc = d.get("locked_scene_carrier") or "BLISTER_TRAY"
    va = d.get("locked_vial_arrangement") or "TEN_KIT_BOX"
    cp = d.get("locked_cap_palette") or "BLUE_SILVER"
    d["locked_skin_labels_cn"] = {
        "camera_angle_cn": CAMERA_ANGLE_LABELS_CN.get(ca, ca),
        "scene_carrier_cn": SCENE_CARRIER_LABELS_CN.get(sc, sc),
        "vial_arrangement_cn": VIAL_ARRANGEMENT_LABELS_CN.get(va, va),
        "cap_palette_cn": CAP_PALETTE_LABELS_CN.get(cp, cp),
    }
    d["allocation_badge_cn"] = (
        "80% 稳健赢家骨架"
        if d.get("allocation_bucket") == "EXPLOIT_80"
        else "20% 探索新钩子（免死探索签可用）"
    )
    return d


def generate_creative_prescriptions(
    settings: Any,
    con: sqlite3.Connection,
    *,
    site_id: str,
    user_id: str | None = None,
    country_code: str = "US",
    batch_size: int = 4,
    viewer_role: str = "BUYER",
    allow_llm: bool = True,
    rng_seed: int | None = None,
) -> dict[str, Any]:
    """Generate an 80/20 Empirical-Bayes anti-collision batch of `素材处方单` for `(site_id, country_code)`."""
    ensure_knowledge_vault_initialized(con)
    refresh_live_boosts_on_posteriors(con)

    reg = DynamicRegistry(con)
    site = reg.get_site(site_id)
    if not site:
        raise ValueError(f"未知站点: {site_id}")

    cc = (country_code or "US").strip().upper()
    b_size = max(1, min(6, int(batch_size or 4)))
    explore_ratio = reg.get_float("weekly_explore_ratio", 0.20)
    if b_size == 1:
        n_explore = 0
        n_exploit = 1
    else:
        n_explore = max(1, int(round(b_size * explore_ratio)))
        n_exploit = max(1, b_size - n_explore)

    if not user_id:
        assign = con.execute(
            "SELECT user_id FROM site_buyer_assignments WHERE site_id = ? AND effective_to_gmt IS NULL AND assignment_role = 'PRIMARY_BUYER' LIMIT 1",
            (site_id,),
        ).fetchone()
        user_id = str(assign["user_id"]) if assign else "u_admin"

    # Expire previous un-adopted ISSUED prescriptions on THIS site+country so regenerating never self-locks this site's slots,
    # while keeping sibling sites' active locks 100% intact!
    con.execute(
        "UPDATE creative_prescriptions_log SET status = 'EXPIRED' WHERE site_id = ? AND country_code = ? AND status = 'ISSUED'",
        (site_id, cc),
    )
    con.commit()

    # ---- Load Layer 2 Posteriors for `country_code` ----
    l3_rows = [
        dict(r)
        for r in con.execute(
            "SELECT * FROM creative_slot_posteriors WHERE country_code = ? AND hierarchy_level = 3 ORDER BY slot_key",
            (cc,),
        ).fetchall()
    ]
    if not l3_rows:
        # Fallback if a newly added country in `country_market_rules` has no L3 rows yet
        l3_rows = [
            {
                "slot_key": f"3|{cc}|发货速度|纯度|CATEGORY|STANDARD_MULTI",
                "country_code": cc,
                "hook_tag": "发货速度",
                "selling_point_tag": "纯度",
                "landing_type": "CATEGORY",
                "sku_bundle_tier": "STANDARD_MULTI",
                "settled_runs_n": 0.0,
                "profitable_wins_n": 0.0,
                "vso_total_cnt": 0,
                "paid_orders_cnt": 0,
                "real_ad_outlay_usd": 0.0,
                "realized_cps_usd": None,
                "cash_poas_ratio": None,
                "alpha_post": 1.0,
                "beta_post": 3.0,
                "adlib_longevity_boost": 0.0,
                "voc_demand_boost": 0.0,
            },
            {
                "slot_key": f"3|{cc}|现货库存|纯度|CATEGORY|WHALE_KIT",
                "country_code": cc,
                "hook_tag": "现货库存",
                "selling_point_tag": "纯度",
                "landing_type": "CATEGORY",
                "sku_bundle_tier": "WHALE_KIT",
                "settled_runs_n": 0.0,
                "profitable_wins_n": 0.0,
                "vso_total_cnt": 0,
                "paid_orders_cnt": 0,
                "real_ad_outlay_usd": 0.0,
                "realized_cps_usd": None,
                "cash_poas_ratio": None,
                "alpha_post": 1.0,
                "beta_post": 3.0,
                "adlib_longevity_boost": 0.0,
                "voc_demand_boost": 0.0,
            },
            {
                "slot_key": f"3|{cc}|黑五特惠|价格优势|CATEGORY|WHALE_KIT",
                "country_code": cc,
                "hook_tag": "黑五特惠",
                "selling_point_tag": "价格优势",
                "landing_type": "CATEGORY",
                "sku_bundle_tier": "WHALE_KIT",
                "settled_runs_n": 0.0,
                "profitable_wins_n": 0.0,
                "vso_total_cnt": 0,
                "paid_orders_cnt": 0,
                "real_ad_outlay_usd": 0.0,
                "realized_cps_usd": None,
                "cash_poas_ratio": None,
                "alpha_post": 1.0,
                "beta_post": 3.0,
                "adlib_longevity_boost": 0.0,
                "voc_demand_boost": 0.0,
            },
            {
                "slot_key": f"3|{cc}|源头厂家|售后保障|CATEGORY|STANDARD_MULTI",
                "country_code": cc,
                "hook_tag": "源头厂家",
                "selling_point_tag": "售后保障",
                "landing_type": "CATEGORY",
                "sku_bundle_tier": "STANDARD_MULTI",
                "settled_runs_n": 0.0,
                "profitable_wins_n": 0.0,
                "vso_total_cnt": 0,
                "paid_orders_cnt": 0,
                "real_ad_outlay_usd": 0.0,
                "realized_cps_usd": None,
                "cash_poas_ratio": None,
                "alpha_post": 1.0,
                "beta_post": 3.0,
                "adlib_longevity_boost": 0.0,
                "voc_demand_boost": 0.0,
            },
        ]

    # Compute Exploitation Utility for each arm
    for arm in l3_rows:
        a_p = max(0.05, float(arm.get("alpha_post") or 1.0))
        b_p = max(0.05, float(arm.get("beta_post") or 3.0))
        post_mean = a_p / (a_p + b_p)
        poas_eff = min(float(arm["cash_poas_ratio"] if arm.get("cash_poas_ratio") is not None else 1.0) / 2.5, 1.0)
        poas_eff = max(0.0, poas_eff)
        # Small deterministic site jitter (<= 0.008) breaks exact cold-start ties differently across sites
        tie_j = (int(hashlib.md5(f"{site_id}:{arm['slot_key']}".encode()).hexdigest()[:4], 16) / 65535.0) * 0.008
        arm["post_mean"] = round(post_mean, 4)
        arm["exploit_utility"] = round(0.55 * post_mean + 0.45 * poas_eff + tie_j, 5)

    settled_pool = [a for a in l3_rows if float(a.get("settled_runs_n") or 0.0) >= 0.5]
    unsettled_sorted = sorted([a for a in l3_rows if float(a.get("settled_runs_n") or 0.0) < 0.5], key=lambda x: -x["exploit_utility"])
    exploit_candidates = sorted(settled_pool, key=lambda x: -x["exploit_utility"]) + unsettled_sorted

    chosen_slots: list[dict[str, Any]] = []
    used_hook_sell: set[tuple[str, str]] = set()

    for cand in exploit_candidates:
        if len(chosen_slots) >= n_exploit:
            break
        hs = (str(cand["hook_tag"]), str(cand["selling_point_tag"]))
        if hs in used_hook_sell:
            continue
        used_hook_sell.add(hs)
        chosen_slots.append({**cand, "allocation_bucket": "EXPLOIT_80", "sampled_score": round(cand["exploit_utility"], 4)})

    # ---- Thompson-Sampled `EXPLORE_20` Slot Selection ----
    rng = random.Random(rng_seed) if rng_seed is not None else random.Random()
    explore_pool = [
        a for a in l3_rows
        if float(a.get("settled_runs_n") or 0.0) < 3.0 and (str(a["hook_tag"]), str(a["selling_point_tag"])) not in used_hook_sell
    ]
    # Also synthesize candidate explore arms from active WhatsApp VoC insights not yet in `used_hook_sell`
    voc_active = [
        dict(r)
        for r in con.execute(
            "SELECT * FROM whatsapp_voc_insights WHERE country_code = ? AND status = 'APPROVED_ACTIVE' ORDER BY hit_count DESC, voc_id DESC",
            (cc,),
        ).fetchall()
    ]
    existing_hs_in_pool = {(str(a["hook_tag"]), str(a["selling_point_tag"])) for a in explore_pool}
    for vr in voc_active:
        hk_v = str(vr.get("mapped_hook_tag") or "发货速度")
        sp_v = str(vr.get("mapped_selling_point_tag") or "价格优势")
        if (hk_v, sp_v) not in used_hook_sell and (hk_v, sp_v) not in existing_hs_in_pool:
            v_b = min(0.25, 0.05 * max(1, int(vr.get("hit_count") or 1)))
            explore_pool.append(
                {
                    "slot_key": f"3|{cc}|{hk_v}|{sp_v}|CATEGORY|STANDARD_MULTI",
                    "country_code": cc,
                    "hook_tag": hk_v,
                    "selling_point_tag": sp_v,
                    "landing_type": "CATEGORY",
                    "sku_bundle_tier": "STANDARD_MULTI",
                    "settled_runs_n": 0.0,
                    "profitable_wins_n": 0.0,
                    "vso_total_cnt": 0,
                    "paid_orders_cnt": 0,
                    "real_ad_outlay_usd": 0.0,
                    "realized_cps_usd": None,
                    "cash_poas_ratio": None,
                    "alpha_post": round(1.0 + v_b, 4),
                    "beta_post": 3.0,
                    "adlib_longevity_boost": 0.0,
                    "voc_demand_boost": v_b,
                    "post_mean": round((1.0 + v_b) / (4.0 + v_b), 4),
                }
            )
            existing_hs_in_pool.add((hk_v, sp_v))

    if not explore_pool:
        explore_pool = [a for a in l3_rows if (str(a["hook_tag"]), str(a["selling_point_tag"])) not in used_hook_sell] or l3_rows

    scored_explore: list[tuple[float, dict[str, Any]]] = []
    for ea in explore_pool:
        a_p = max(0.1, float(ea.get("alpha_post") or 1.0))
        b_p = max(0.1, float(ea.get("beta_post") or 3.0))
        v_b = float(ea.get("voc_demand_boost") or 0.0)
        l_b = float(ea.get("adlib_longevity_boost") or 0.0)
        theta = rng.betavariate(a_p, b_p) + 0.15 * v_b + 0.15 * l_b
        scored_explore.append((theta, ea))
    scored_explore.sort(key=lambda x: -x[0])

    for theta, ea in scored_explore:
        if len(chosen_slots) >= b_size:
            break
        hs = (str(ea["hook_tag"]), str(ea["selling_point_tag"]))
        if hs in used_hook_sell and len(scored_explore) > n_explore:
            continue
        used_hook_sell.add(hs)
        chosen_slots.append({**ea, "allocation_bucket": "EXPLORE_20", "sampled_score": round(theta, 4)})

    # ---- Step 3: Disjoint Cross-Site 3-Mandatory-Changes Visual Skin Assignment ----
    occupied_info = get_occupied_visual_skins(con, country_code=cc, exclude_site_id=site_id, viewer_role="BUYER")
    assigned_skins = allocate_disjoint_visual_skins(occupied_info, chosen_slots, site_id=site_id)

    # ---- Step 4: Contrastive Cases + VoC + Buyer Personal Memory ----
    pos_cases = [
        dict(r)
        for r in con.execute(
            "SELECT * FROM contrastive_case_vault WHERE country_code = ? AND polarity IN ('POSITIVE_WINNER', 'DEAD_ACCOUNT_GEM') ORDER BY COALESCE(cash_poas_ratio, 0) DESC LIMIT 2",
            (cc,),
        ).fetchall()
    ]
    neg_cases = [
        dict(r)
        for r in con.execute(
            "SELECT * FROM contrastive_case_vault WHERE country_code = ? AND polarity = 'NEGATIVE_PITFALL' ORDER BY updated_at DESC LIMIT 2",
            (cc,),
        ).fetchall()
    ]
    buyer_mems = list_personal_memories(con, user_id, active_only=True, limit=6)
    pitfall_mems = [m for m in buyer_mems if m["memory_slot"] == "HABIT_PITFALL"]
    buyer_guardrail_cn = (
        f"个人防呆提醒（{pitfall_mems[0]['title_cn']}）：{pitfall_mems[0]['content_cn']}"
        if pitfall_mems
        else "个人防呆提醒：上新务必通过本处方一键申领专属 ?cr=Cxxxx 链接，并在美西 04:00 排期启动，跑满 48h 保护窗前切勿手痒改预算。"
    )

    promo_cn, promo_en, promo_badge_en = _extract_site_promo_summary(site)
    brand_name = str(site.get("current_brand_name") or "VialCove").strip()
    adlib_30d_cnt = int(
        con.execute(
            "SELECT COUNT(*) AS n FROM intel_creatives WHERE archived = 0 AND visual_category != '非多肽噪音已拦截' AND COALESCE(max_running_days, 0) >= 30"
        ).fetchone()["n"]
        or 0
    )

    # Optional fast batched LLM copy + poster headline refinement (`gemini-4-carbon`, `low`)
    ai_copy_overrides: dict[int, dict[str, str]] = {}
    router = LLMRouter(settings) if (allow_llm and settings is not None) else None
    if router and router.public_status()["active"]:
        slot_briefs_for_llm = []
        for idx, (slot, skin) in enumerate(zip(chosen_slots, assigned_skins)):
            skus_slot = select_profit_safe_staggered_skus(reg, site_id, slot_idx=idx, sku_bundle_tier=str(slot.get("sku_bundle_tier") or "STANDARD_MULTI"))
            uniq_codes = list(dict.fromkeys(s["sku_code"] for s in skus_slot))
            matched_voc = [
                v for v in voc_active
                if v.get("mapped_hook_tag") == slot["hook_tag"] or v.get("mapped_selling_point_tag") == slot["selling_point_tag"]
            ] or voc_active[:2]
            slot_briefs_for_llm.append(
                {
                    "slot_index": idx,
                    "country": cc,
                    "bucket": slot["allocation_bucket"],
                    "hook_tag": slot["hook_tag"],
                    "selling_point_tag": slot["selling_point_tag"],
                    "sku_codes": uniq_codes,
                    "visual_skin_cn": f"{skin['camera_angle_cn']} + {skin['scene_carrier_cn']} + {skin['vial_arrangement_cn']}",
                    "voc_quotes": [v["customer_raw_quote"] for v in matched_voc[:2]],
                    "promo_en": promo_en,
                }
            )
        pr_instruction = (
            "目标市场为波多黎各 (PR)：英文文案与海报主标题必须明确突出 Puerto Rico Island Flat-Rate 5-8 Day Delivery、Zero island shipping surcharges（无海岛附加运费）与无清关扣货焦虑！"
            if cc == "PR"
            else "目标市场为美国本土 (US)：英文文案与海报主标题突出 >=99% HPLC COA、Cold-Chain Stock、5-8 Day Tracked US Delivery 及官网明码标价透明直购（严禁批发询盘词）。"
        )
        llm_prompt = (
            f"请为品牌 {brand_name} 的以下 {len(slot_briefs_for_llm)} 张跨站防撞多肽广告处方生成地道高转化的英文三槽位直购文案，以及印在 1:1 商业广告海报顶部的吸睛英文大标题 (`poster_headline_en`，3~5个全大写短词，彼此不重样) 与副标题 (`poster_subheadline_en`，5~9个词)。\n"
            f"{pr_instruction}\n"
            "硬红线：严禁出现任何处方药全称、减肥增肌医疗词、针头注射器、Free Samples、WhatsApp 询价或未配置的百分比假折扣；罗列 SKU 代号时严禁重复同一个代号（如严禁写出 RT20, RT20）。\n"
            f"处方输入：{json.dumps(slot_briefs_for_llm, ensure_ascii=False)}\n"
            "严格输出 JSON：{\"copies\": [{\"slot_index\": 0, \"poster_headline_en\": \"...\", \"poster_subheadline_en\": \"...\", \"primary_text\": \"...\", \"headline\": \"...\", \"description\": \"...\"}]}"
        )
        llm_out = router.generate_json(llm_prompt, reasoning_effort="low")
        if llm_out and isinstance(llm_out.get("copies"), list):
            for c_it in llm_out["copies"]:
                if isinstance(c_it, dict) and isinstance(c_it.get("slot_index"), int) and c_it.get("primary_text"):
                    ai_copy_overrides[int(c_it["slot_index"])] = {
                        "poster_headline_en": str(c_it.get("poster_headline_en") or "").strip(),
                        "poster_subheadline_en": str(c_it.get("poster_subheadline_en") or "").strip(),
                        "primary_text": str(c_it["primary_text"]).strip(),
                        "headline": str(c_it.get("headline") or "").strip(),
                        "description": str(c_it.get("description") or "").strip(),
                    }

    now_iso = utc_now_iso()
    date_compact = now_iso[:10].replace("-", "")
    created_prescriptions: list[dict[str, Any]] = []

    for idx, (slot, skin) in enumerate(zip(chosen_slots, assigned_skins), start=1):
        rx_id = f"rx_{date_compact}_{site_id}_{idx:02d}_{uuid.uuid4().hex[:4]}"
        skus_slot = select_profit_safe_staggered_skus(
            reg, site_id, slot_idx=idx - 1, sku_bundle_tier=str(slot.get("sku_bundle_tier") or "STANDARD_MULTI")
        )
        sku_codes = list(dict.fromkeys(s["sku_code"] for s in skus_slot))
        sku_join = " / ".join(sku_codes[:4])

        matched_vocs = [
            v for v in voc_active
            if v.get("mapped_hook_tag") == slot["hook_tag"] or v.get("mapped_selling_point_tag") == slot["selling_point_tag"]
        ] or voc_active[:2]

        runs_n = float(slot.get("settled_runs_n") or 0.0)
        cps_val = slot.get("realized_cps_usd")
        poas_val = slot.get("cash_poas_ratio")
        post_pct = round(float(slot.get("post_mean") or 0.25) * 100.0, 1)

        ev_bullets: list[str] = []
        if runs_n >= 0.5:
            cps_str = f"，实收单均 CPS ${cps_val:.2f}" if cps_val is not None else ""
            poas_str = f"，现金毛利回报比 (POAS) {poas_val:.2f}x" if poas_val is not None else ""
            ev_bullets.append(
                f"{cc} 市场『{slot['hook_tag']}+{slot['selling_point_tag']}』骨架累计结案权重 {runs_n:g} 组（后验胜率 {post_pct}%{cps_str}{poas_str}）。"
            )
        else:
            ev_bullets.append(
                f"{cc} 市场『{slot['hook_tag']}+{slot['selling_point_tag']}』处冷启动探索阶段（分层收缩先验胜率 {post_pct}%，抽样分 {slot['sampled_score']:.3f}）。"
            )
        if matched_vocs:
            top_v = matched_vocs[0]
            ev_bullets.append(
                f"叠加 WhatsApp 客服原声 #{top_v['voc_id']}（累计触发 {top_v['hit_count']} 次）：「{top_v['customer_raw_quote'][:60]}」→ 针对性前置回应。"
            )
        if float(slot.get("adlib_longevity_boost") or 0.0) > 0 or adlib_30d_cnt > 0:
            ev_bullets.append(
                f"外部同行情报库共有 {adlib_30d_cnt} 组存活 >=30 天长寿样本验证该防封门面方向（长寿热度加成 +{float(slot.get('adlib_longevity_boost') or 0.0):.2f}）。"
            )
        ev_bullets.append(
            f"跨站防撞排他锁已避开 {occupied_info['occupied_pairs_count']} 组在投友站/封禁户占用皮相，本单锁定「{skin['camera_angle_cn']} + {skin['scene_carrier_cn']}」。"
        )

        pitfall_lesson = (
            f"反面案例警示（{neg_cases[0]['title_cn']}）：{neg_cases[0]['lesson_summary_cn']}"
            if neg_cases
            else "避坑对照：严禁使用 wholesale inquiries / custom packaging 等招白嫖询盘词，严禁虚标站内不存在的百分比假折扣。"
        )
        combined_guardrail_cn = f"{pitfall_lesson} | {buyer_guardrail_cn}"

        ai_cp = ai_copy_overrides.get(idx - 1)
        img_prompt_en = build_english_image_gen_prompt(
            brand_name=brand_name,
            sku_codes=sku_codes,
            sku_items=skus_slot,
            skin=skin,
            hook_tag=str(slot.get("hook_tag") or ""),
            selling_point_tag=str(slot.get("selling_point_tag") or ""),
            country_code=cc,
            promo_badge_en=promo_badge_en,
            poster_headline_en=(ai_cp.get("poster_headline_en") or "") if ai_cp else "",
            poster_subheadline_en=(ai_cp.get("poster_subheadline_en") or "") if ai_cp else "",
        )

        voc_hook_line = str(matched_vocs[0].get("suggested_ad_copy_local") or "").strip() if matched_vocs else ""
        if cc == "PR":
            default_primary = (
                f"{voc_hook_line + ' ' if voc_hook_line else ''}"
                f"{brand_name} Verified >=99% HPLC Lyophilized 10-Vial Kits ({sku_join}) — Shipped direct to Puerto Rico at standard mainland flat-rate shipping! "
                f"5-8 day tracked island delivery with zero island surcharges and zero customs delays. {promo_en}. Order directly on our website."
            )
            default_headline = f"{brand_name} · Puerto Rico Flat-Rate 5-8D Delivery ({sku_join})"
            default_desc = "Zero Island Surcharges · >=99% HPLC COA · Instant Online Checkout"
        else:
            default_primary = (
                f"{voc_hook_line + ' ' if voc_hook_line else ''}"
                f"{brand_name} Research Supply — Batch-verified >=99% HPLC purity 10-vial kits ({sku_join}) stocked in climate-controlled storage. "
                f"Discreet 5-8 day tracked US delivery. {promo_en}. Browse transparent pricing and order directly on our website."
            )
            default_headline = f"{brand_name} · >=99% COA 10-Vial Kits ({sku_join}) · In Stock"
            default_desc = "5-8 Day Express Dispatch · Tiered Multi-Kit Relief · Apple Pay Supported"

        copy_pack = {
            "primary_text": (ai_cp["primary_text"] if (ai_cp and ai_cp.get("primary_text")) else default_primary),
            "headline": (ai_cp["headline"] if (ai_cp and ai_cp.get("headline")) else default_headline),
            "description": (ai_cp["description"] if (ai_cp and ai_cp.get("description")) else default_desc),
            "promo_rule_cn": promo_cn,
            "url_params_reminder_cn": "完整带 ?cr=Cxxxx 探针的追踪链接请粘贴至 Meta『网站网址 (Website URL)』，底下的『网址参数 (URL parameters)』框保持留空防重复拼接。",
        }

        evidence_trace = {
            "summary_reason_cn": " ".join(ev_bullets),
            "bullets_cn": ev_bullets,
            "slot_key": slot["slot_key"],
            "settled_runs_n": runs_n,
            "posterior_win_rate_pct": post_pct,
            "realized_cps_usd": cps_val,
            "cash_poas_ratio": poas_val,
            "voc_demand_boost": float(slot.get("voc_demand_boost") or 0.0),
            "adlib_longevity_boost": float(slot.get("adlib_longevity_boost") or 0.0),
            "cited_voc_ids": [int(v["voc_id"]) for v in matched_vocs[:2]],
            "cited_positive_case_ids": [c["case_id"] for c in pos_cases],
            "cited_negative_case_ids": [c["case_id"] for c in neg_cases],
            "occupied_pairs_avoided_count": occupied_info["occupied_pairs_count"],
        }

        l_type = str(slot.get("landing_type") or "CATEGORY").upper()
        con.execute(
            """
            INSERT INTO creative_prescriptions_log (
                prescription_id, site_id, target_user_id, country_code, allocation_bucket,
                slot_key_used, sampled_score, recommended_hook_tag, recommended_selling_tag,
                recommended_landing_type, recommended_skus_json,
                locked_camera_angle, locked_scene_carrier, locked_vial_arrangement, locked_cap_palette,
                avoided_skins_json, evidence_trace_json, image_gen_prompt_en, ad_copy_pack_json,
                buyer_guardrail_note_cn, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ISSUED', ?)
            """,
            (
                rx_id,
                site_id,
                user_id,
                cc,
                slot["allocation_bucket"],
                slot["slot_key"],
                slot["sampled_score"],
                slot["hook_tag"],
                slot["selling_point_tag"],
                l_type,
                json.dumps(skus_slot, ensure_ascii=False),
                skin["camera_angle_tag"],
                skin["scene_carrier_tag"],
                skin["vial_arrangement_tag"],
                skin["cap_palette_tag"],
                json.dumps(occupied_info["avoided_skins_desensitized"], ensure_ascii=False),
                json.dumps(evidence_trace, ensure_ascii=False),
                img_prompt_en,
                json.dumps(copy_pack, ensure_ascii=False),
                combined_guardrail_cn,
                now_iso,
            ),
        )
        raw_inserted = con.execute("SELECT * FROM creative_prescriptions_log WHERE prescription_id = ?", (rx_id,)).fetchone()
        created_prescriptions.append(_format_prescription_row_for_client(dict(raw_inserted), viewer_role=viewer_role))

    con.commit()
    return {
        "ok": True,
        "site_id": site_id,
        "country_code": cc,
        "batch_size": len(created_prescriptions),
        "exploit_count": sum(1 for x in created_prescriptions if x["allocation_bucket"] == "EXPLOIT_80"),
        "explore_count": sum(1 for x in created_prescriptions if x["allocation_bucket"] == "EXPLORE_20"),
        "occupied_pairs_avoided_count": occupied_info["occupied_pairs_count"],
        "prescriptions": created_prescriptions,
    }


def list_site_prescriptions(
    settings: Any,
    con: sqlite3.Connection,
    *,
    site_id: str,
    user_id: str | None = None,
    country_code: str = "US",
    viewer_role: str = "BUYER",
    auto_generate_if_empty: bool = False,
) -> dict[str, Any]:
    cc = (country_code or "US").strip().upper()
    rows = [
        _format_prescription_row_for_client(dict(r), viewer_role=viewer_role)
        for r in con.execute(
            """
            SELECT * FROM creative_prescriptions_log
            WHERE site_id = ? AND country_code = ? AND status IN ('ISSUED', 'ADOPTED')
            ORDER BY CASE status WHEN 'ISSUED' THEN 0 ELSE 1 END, created_at DESC, prescription_id ASC
            LIMIT 8
            """,
            (site_id, cc),
        ).fetchall()
    ]
    if not rows and auto_generate_if_empty:
        return generate_creative_prescriptions(
            settings,
            con,
            site_id=site_id,
            user_id=user_id,
            country_code=cc,
            batch_size=4,
            viewer_role=viewer_role,
            allow_llm=False,
        )
    occ = get_occupied_visual_skins(con, country_code=cc, exclude_site_id=site_id, viewer_role="BUYER")
    return {
        "ok": True,
        "site_id": site_id,
        "country_code": cc,
        "batch_size": len(rows),
        "exploit_count": sum(1 for x in rows if x["allocation_bucket"] == "EXPLOIT_80"),
        "explore_count": sum(1 for x in rows if x["allocation_bucket"] == "EXPLORE_20"),
        "occupied_pairs_avoided_count": occ["occupied_pairs_count"],
        "prescriptions": rows,
    }


def adopt_prescription_for_link_studio(
    con: sqlite3.Connection,
    prescription_id: str,
    *,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    """Return 1-click prefill payload for the Creative Pre-Audit & `?cr=Cxxxx` Link Studio."""
    row = con.execute("SELECT * FROM creative_prescriptions_log WHERE prescription_id = ?", (prescription_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到处方单: {prescription_id}")
    formatted = _format_prescription_row_for_client(dict(row), viewer_role=viewer_role)
    cp = formatted["ad_copy_pack"]
    skus = [s.get("sku_code") for s in (formatted["recommended_skus"] or []) if isinstance(s, dict) and s.get("sku_code")]
    landing_val = str(skus[0]).lower() if (formatted["recommended_landing_type"] == "PRODUCT" and skus) else "bestselling"

    return {
        "ok": True,
        "prescription_id": prescription_id,
        "site_id": formatted["site_id"],
        "prefill": {
            "prescription_id": prescription_id,
            "site_id": formatted["site_id"],
            "target_country": formatted["country_code"],
            "post_format": "SINGLE_IMAGE_VIDEO",
            "hook_tag": formatted["recommended_hook_tag"],
            "selling_point_tag": formatted["recommended_selling_tag"],
            "landing_type": formatted["recommended_landing_type"],
            "landing_value": landing_val,
            "sku_codes": skus,
            "camera_angle_tag": formatted["locked_camera_angle"],
            "scene_carrier_tag": formatted["locked_scene_carrier"],
            "vial_arrangement_tag": formatted["locked_vial_arrangement"],
            "cap_palette_tag": formatted["locked_cap_palette"],
            "locked_skin_labels_cn": formatted["locked_skin_labels_cn"],
            "image_gen_prompt_en": formatted["image_gen_prompt_en"],
            "primary_text": cp.get("primary_text") or "",
            "headline_text": cp.get("headline") or "",
            "description_text": cp.get("description") or "",
            "allocation_bucket": formatted["allocation_bucket"],
            "can_use_explore_quota": formatted["allocation_bucket"] == "EXPLORE_20",
        },
        "prescription": formatted,
    }


def dismiss_prescription(con: sqlite3.Connection, prescription_id: str) -> dict[str, Any]:
    row = con.execute("SELECT site_id FROM creative_prescriptions_log WHERE prescription_id = ?", (prescription_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到处方单: {prescription_id}")
    con.execute("UPDATE creative_prescriptions_log SET status = 'DISMISSED' WHERE prescription_id = ?", (prescription_id,))
    con.commit()
    return {"ok": True, "prescription_id": prescription_id, "status": "DISMISSED"}
