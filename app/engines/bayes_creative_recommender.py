"""Phase 4: 80/20 Hierarchical Empirical-Bayes Creative Recommender (`app/engines/bayes_creative_recommender.py`).

Generates closed-loop, anti-collision `素材处方单` (`creative_prescriptions_log`) strictly from the
4-Layer Hybrid AI Knowledge Vault:
- Layer 1: Profit-safe (>=32% margin) staggered SKU bundles + Cross-Site Disjoint 3-Mandatory-Changes Visual Skin Lock;
- Layer 2: 80% Exploit (`0.55 * post_mean + 0.45 * min(cash_poas/2.5, 1.0)`) + 20% Thompson-Sampled Explore (`Beta + VoC + Longevity`);
- Layer 3: Contrastive `POSITIVE_WINNER` / `NEGATIVE_PITFALL` cases (`contrastive_case_vault`) + `whatsapp_voc_insights` (localized for US vs PR);
- Layer 4: Personalized buyer pitfall reminders (`buyer_memory_vault`) + 1-click adoption into `?cr=Cxxxx` Link Studio.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import random
import re
import sqlite3
import uuid
from typing import Any

from ..ai.copy_diversifier import build_lightweight_opener_fingerprint_block
from ..ai.llm_router import LLMRouter
from ..ai.memory_vault import build_domain_rules_prompt_block, list_personal_memories
from ..ai.prompt_guardrails import (
    CANONICAL_LAYOUT_TYPE_ENUM_CN,
    CANONICAL_TARGET_TIER_ENUM_CN,
    GUARD_EPISTEMIC_HONESTY_CN,
    GUARD_PEPTIDE_AD_COMPLIANCE_CN,
    GUARD_PLAIN_CHINESE_CN,
    build_role_finance_guard,
)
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
    compute_market_angle_fit,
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
    fx = reg.get_float("fx_usd_cny", 6.67)
    fallback_cogs_ratio = reg.get_float("default_fallback_cogs_ratio", 0.375)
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
        if cost_raw is not None and float(cost_raw or 0.0) > 0:
            cogs_usd = (float(cost_raw) / fx) if cost_curr == "CNY" else float(cost_raw)
        else:
            # Never treat missing SKU cost as $0 (88% fake margin); apply conservative fallback COGS ratio
            cogs_usd = retail * fallback_cogs_ratio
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
    """Return `(promo_cn, promo_en, promo_badge_en)` strictly matching `site['active_promos_json']` without hardcoded fake promos."""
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

    camp_prefix = f"{camp_name.upper()} · " if camp_name and len(camp_name) <= 18 else ""
    if max_pct >= 15.0:
        badge_en = f"{camp_prefix}UP TO {int(max_pct)}% OFF · TIERED BULK"
    elif tiers:
        top_t = tiers[-1].upper()
        badge_en = f"{camp_prefix}{top_t}" if len(top_t) <= 28 else f"{camp_prefix}TIERED MULTI-KIT SAVINGS"
    else:
        badge_en = "99%+ HPLC COA · FACTORY-DIRECT SUPPLY"

    if tiers:
        tiers_join = " | ".join(tiers)
        cn = f"本站当前真实生效阶梯优惠：{tiers_join}" + (f"（活动：{camp_name}）" if camp_name else "") + "；严禁虚构超过后台配置的百分比假折扣"
        en = f"Live Tiered Savings: {tiers_join}"
        return cn, en, badge_en
    return (
        "本站当前无额外满减券，主打源头工厂直供、10支整盒透明阶梯批发价与 >=99% HPLC COA 实力背书（严禁编造未配置的百分比折扣或免费小样）",
        "Factory-direct tiered multi-kit pricing — transparent online checkout",
        badge_en,
    )


_NUCLEAR_DRUG_RE = re.compile(
    r"(s[e3]m[a4]?glut[i1]d|t[i1]rz[e3]p[a4]?t[i1]d|r[e3]t[a4]?trut[i1]d|[o0]z[e3]mp[i1]c|w[e3]g[o0]vy|m[o0]unj[a4]r[o0]|z[e3]pb[o0]und)",
    re.I,
)


def _is_ai_poster_prompt_safe(prompt_en: str, *, max_allowed_pct: float) -> bool:
    txt = str(prompt_en or "").strip()
    if len(txt) < 180:
        return False
    if _NUCLEAR_DRUG_RE.search(txt):
        return False
    # Block hallucinated high %-off claims when site has no such discount configured
    for m in re.finditer(r"(\d{1,2})\s*%\s*off", txt, re.I):
        pct = float(m.group(1))
        if pct > max(max_allowed_pct, 0.0) + 0.5:
            return False
    return True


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

    # Guarantee zero sibling domain/site_id/cost leaks in buyer payload (`无法读取链接.pdf` P29 视野隔离)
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
        if isinstance(d.get("evidence_trace"), dict):
            ev_clean = dict(d["evidence_trace"])
            ev_clean.pop("parent_seed_cr_id", None)
            ev_clean.pop("source_site_id", None)
            ev_clean.pop("source_site_name", None)
            ev_clean.pop("cash_poas_ratio", None)
            d["evidence_trace"] = ev_clean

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
    bucket_code = str(d.get("allocation_bucket") or "EXPLOIT_80").upper()
    if bucket_code == "WINNER_GENE_CLONE":
        d["allocation_badge_cn"] = "🏆 全队赛马胜图基因复用单"
    elif bucket_code == "WINNER_DERIVATIVE":
        d["allocation_badge_cn"] = "♻️ 本站赢家防疲劳衍生单"
    elif bucket_code == "EXPLORE_20":
        d["allocation_badge_cn"] = "20% 探索新钩子（探索测试配额可用）"
    else:
        d["allocation_badge_cn"] = "80% 稳健赢家骨架"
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

    # Expire previous un-adopted ISSUED 80/20 prescriptions on THIS site+country so regenerating never self-locks this site's slots,
    # while preserving dispatched `WINNER_GENE_CLONE` / `WINNER_DERIVATIVE` tasks and sibling sites' active locks!
    con.execute(
        "UPDATE creative_prescriptions_log SET status = 'EXPIRED' WHERE site_id = ? AND country_code = ? AND status = 'ISSUED' AND allocation_bucket IN ('EXPLOIT_80', 'EXPLORE_20')",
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

    # Compute Exploitation Utility for each arm (with cold-start US Quality/COA vs PR Price/Logistics market alignment)
    for arm in l3_rows:
        a_p = max(0.05, float(arm.get("alpha_post") or 1.0))
        b_p = max(0.05, float(arm.get("beta_post") or 3.0))
        post_mean = a_p / (a_p + b_p)
        poas_eff = min(float(arm["cash_poas_ratio"] if arm.get("cash_poas_ratio") is not None else 1.0) / 2.5, 1.0)
        poas_eff = max(0.0, poas_eff)
        runs_n = float(arm.get("settled_runs_n") or 0.0)
        fit_tier, fit_delta = compute_market_angle_fit(cc, str(arm.get("hook_tag") or ""), str(arm.get("selling_point_tag") or ""))
        market_bias = (fit_delta * 1.6) if runs_n < 3.0 else 0.0
        # Small deterministic site jitter (<= 0.008) breaks exact cold-start ties differently across sites
        tie_j = (int(hashlib.md5(f"{site_id}:{arm['slot_key']}".encode()).hexdigest()[:4], 16) / 65535.0) * 0.008
        arm["market_fit_tier"] = fit_tier
        arm["post_mean"] = round(post_mean, 4)
        arm["exploit_utility"] = round(0.55 * post_mean + 0.45 * poas_eff + market_bias + tie_j, 5)

    strong_settled = [
        a for a in l3_rows
        if float(a.get("settled_runs_n") or 0.0) >= 3.0
        or (float(a.get("settled_runs_n") or 0.0) >= 0.5 and a.get("market_fit_tier") != "MISMATCH")
    ]
    other_sorted = sorted([a for a in l3_rows if a not in strong_settled], key=lambda x: -x["exploit_utility"])
    exploit_candidates = sorted(strong_settled, key=lambda x: -x["exploit_utility"]) + other_sorted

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
    aligned_explore = [a for a in explore_pool if compute_market_angle_fit(cc, str(a.get("hook_tag") or ""), str(a.get("selling_point_tag") or ""))[0] != "MISMATCH"]
    if aligned_explore:
        explore_pool = aligned_explore

    scored_explore: list[tuple[float, dict[str, Any]]] = []
    for ea in explore_pool:
        a_p = max(0.1, float(ea.get("alpha_post") or 1.0))
        b_p = max(0.1, float(ea.get("beta_post") or 3.0))
        v_b = float(ea.get("voc_demand_boost") or 0.0)
        l_b = float(ea.get("adlib_longevity_boost") or 0.0)
        _, fit_d = compute_market_angle_fit(cc, str(ea.get("hook_tag") or ""), str(ea.get("selling_point_tag") or ""))
        theta = rng.betavariate(a_p, b_p) + 0.15 * v_b + 0.15 * l_b + fit_d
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
            "SELECT * FROM contrastive_case_vault WHERE country_code = ? AND polarity IN ('NEGATIVE_PITFALL', 'COMPLIANCE_REJECTED') ORDER BY updated_at DESC LIMIT 3",
            (cc,),
        ).fetchall()
    ]
    buyer_mems = list_personal_memories(con, user_id, active_only=True, limit=6)
    pitfall_mems = [m for m in buyer_mems if m["memory_slot"] == "HABIT_PITFALL"]
    buyer_guardrail_cn = (
        f"提醒：{pitfall_mems[0]['title_cn']}"
        if pitfall_mems
        else "图上别出现针头、注射器或真人皮肤，新图跑满 2 天前别乱改预算。"
    )

    promo_cn, promo_en, promo_badge_en = _extract_site_promo_summary(site)
    max_allowed_pct = 0.0
    if site.get("active_promos_json"):
        try:
            po_raw = json.loads(site["active_promos_json"]) if isinstance(site["active_promos_json"], str) else site["active_promos_json"]
            if isinstance(po_raw, dict):
                max_allowed_pct = float(po_raw.get("max_equiv_discount_pct") or 0.0)
        except (ValueError, TypeError):
            max_allowed_pct = 0.0

    brand_name = str(site.get("current_brand_name") or "VialCove").strip()
    adlib_30d_rows = [
        dict(r)
        for r in con.execute(
            """
            SELECT visual_category, hook_angle, compliance_tactic, max_running_days
            FROM intel_creatives
            WHERE archived = 0 AND visual_category != '非多肽噪音已拦截' AND COALESCE(max_running_days, 0) >= 30
            ORDER BY starred DESC, max_running_days DESC LIMIT 4
            """
        ).fetchall()
    ]
    adlib_30d_cnt = int(
        con.execute(
            "SELECT COUNT(*) AS n FROM intel_creatives WHERE archived = 0 AND visual_category != '非多肽噪音已拦截' AND COALESCE(max_running_days, 0) >= 30"
        ).fetchone()["n"]
        or 0
    )

    # ---- Step 5: True AI-Driven Creative & Poster Synthesis Grounded in the 4-Layer Knowledge Vault ----
    ai_slot_decisions: dict[int, dict[str, str]] = {}
    router = LLMRouter(settings) if (allow_llm and settings is not None) else None
    if router and router.public_status()["active"]:
        arr_exact_map = {
            "SINGLE_HERO": "1 hero vial",
            "DUO_PAIR": "2 paired vials (or 2 side-by-side 10-vial trays if BLISTER_TRAY)",
            "TRIO_STAGGERED": "3 staggered vials",
            "FIVE_ROW": "5 stepped vials in a row",
            "SIX_GRID": "6 vials in a 2x3 matrix",
            "TEN_KIT_BOX": "1 complete 10-vial kit pack (2x5 slots = 10 vials)",
        }
        slot_briefs_for_llm = []
        for idx, (slot, skin) in enumerate(zip(chosen_slots, assigned_skins)):
            skus_slot = select_profit_safe_staggered_skus(reg, site_id, slot_idx=idx, sku_bundle_tier=str(slot.get("sku_bundle_tier") or "STANDARD_MULTI"))
            uniq_skus = []
            seen_sc = set()
            for s_it in skus_slot:
                if s_it["sku_code"] not in seen_sc:
                    seen_sc.add(s_it["sku_code"])
                    uniq_skus.append({"code": s_it["sku_code"], "spec": s_it["spec_label"], "price_usd": s_it["retail_price_usd"], "heat": s_it["external_market_heat"]})
            matched_voc = [
                v for v in voc_active
                if v.get("mapped_hook_tag") == slot["hook_tag"] or v.get("mapped_selling_point_tag") == slot["selling_point_tag"]
            ] or voc_active[:2]
            is_admin_viewer = str(viewer_role or "").strip().upper() == "ADMIN"
            poas_raw = slot.get("cash_poas_ratio")
            prof_tier = (
                "高客单跑赢预警线"
                if (poas_raw is not None and float(poas_raw) >= 1.0)
                else ("历史表现稳定" if float(slot.get("settled_runs_n") or 0) >= 1 else "冷启动探索测试")
            )
            slot_briefs_for_llm.append(
                {
                    "slot_index": idx,
                    "country": cc,
                    "bucket": slot["allocation_bucket"],
                    "hook_tag": slot["hook_tag"],
                    "selling_point_tag": slot["selling_point_tag"],
                    "settled_runs_n": round(float(slot.get("settled_runs_n") or 0.0), 1),
                    "posterior_win_rate_pct": round(float(slot.get("post_mean") or 0.25) * 100.0, 1),
                    "realized_cps_usd": slot.get("realized_cps_usd"),
                    **({"cash_poas_ratio": poas_raw} if is_admin_viewer else {"profitability_tier": prof_tier}),
                    "in_stock_skus": uniq_skus,
                    "mandatory_locked_skin": {
                        "camera_angle": f"{skin['camera_angle_tag']} ({skin['camera_angle_cn']})",
                        "scene_carrier": f"{skin['scene_carrier_tag']} ({skin['scene_carrier_cn']})",
                        "exact_vial_count_and_arrangement": f"{skin['vial_arrangement_tag']} -> MUST depict {arr_exact_map.get(skin['vial_arrangement_tag'], '3 vials')}",
                        "cap_palette": f"{skin['cap_palette_tag']} ({skin['cap_palette_cn']})",
                    },
                    "voc_customer_quotes": [v["customer_raw_quote"] for v in matched_voc[:2]],
                }
            )

        is_admin_viewer = str(viewer_role or "").strip().upper() == "ADMIN"
        domain_rule_block = build_domain_rules_prompt_block(con, limit=8)
        light_opener_block = build_lightweight_opener_fingerprint_block(con, site_id, lang_tag=("西语" if cc == "PR" else "英文"))
        kb_context_obj = {
            "brand_name": brand_name,
            "target_market": cc,
            "live_site_promo_truth_cn": promo_cn,
            "live_site_promo_en": promo_en,
            "max_allowed_discount_pct": max_allowed_pct,
            "positive_winner_cases": [
                {
                    "title": c["title_cn"],
                    "lesson": c["lesson_summary_cn"],
                    **({"poas": c.get("cash_poas_ratio")} if is_admin_viewer else {}),
                }
                for c in pos_cases
            ],
            "negative_pitfall_cases": [{"title": c["title_cn"], "lesson": c["lesson_summary_cn"]} for c in neg_cases],
            "external_30d_benchmarks": adlib_30d_rows,
            "buyer_personal_habits": [f"{m['title_cn']}: {m['content_cn']}" for m in pitfall_mems[:2]],
            "door_opener_matrix_summary": (
                lambda: (
                    __import__("app.engines.door_opener_matrix", fromlist=["format_door_opener_ai_summary"]).format_door_opener_ai_summary(
                        __import__("app.engines.door_opener_matrix", fromlist=["build_door_opener_matrix"]).build_door_opener_matrix(
                            reg, site_ids=[site_id], viewer_role=viewer_role
                        ),
                        viewer_role=viewer_role,
                    )
                )
            )(),
        }
        sys_creative_director = (
            "你是跨境多肽独立站矩阵的高转化素材处方主理人。\n"
            "请将左脑锁定的【80% 稳健复用槽 / 20% 探索槽 + 排他四维视觉皮相 + 主推在售 SKU】合成为可直接落地的三槽位广告文案与外部英文生图提示词 JSON。\n\n"
            f"{GUARD_PLAIN_CHINESE_CN}\n\n"
            f"{build_role_finance_guard(viewer_role)}\n\n"
            f"{GUARD_PEPTIDE_AD_COMPLIANCE_CN}\n\n"
            f"{GUARD_EPISTEMIC_HONESTY_CN}\n\n"
            "【多肽高点击创意、版式枚举与双市场分离准则】：\n"
            "1. 切忌做成廉价大红大绿虚假促销图或纯私信闲聊框；优先贯彻团队门面过审打法（`NAD100 / GHK50 / LIPOC` 合规门面瓶或无药名彩盖 10 支西林瓶盒 + `HPLC >=99% Batch COA` 纯度背书），严禁编造超过 `max_allowed_discount_pct` 的假折扣。\n"
            f"2. 严格使用统一枚举值：`chosen_target_tier_cn` 仅限 `{CANONICAL_TARGET_TIER_ENUM_CN}`；`chosen_layout_type_cn` 仅限 `{CANONICAL_LAYOUT_TYPE_ENUM_CN}`。\n"
            "3. 英文 `1:1 (1024x1024)` 商业海报/摄影提示词（`image_gen_prompt_en`）必须与 `mandatory_locked_skin` 的机位、载体道具、精确瓶数/盒数与瓶盖色 100% 一致；商业质感真实微距，若为无药名彩盖盒须声明 `clean minimalist solid-color band labels with zero garbled text`，严禁出现针头/注射器/人体皮肤/软尺量腰。\n"
            "4. 冷启动诚实溯源：若某槽位 `settled_runs_n < 1`，在中文推荐理由中如实标明「基于同行共识与门面测款策略的探索方案」，严禁伪造历史出单率。\n\n"
            f"{domain_rule_block}"
            + (f"\n\n{light_opener_block}" if light_opener_block else "")
        )
        market_note = (
            "目标市场为波多黎各 (PR)：主打【直航波多黎各免岛屿附加费 / 满 $285 免运费 / 全程冷链保护 / 7-11 个工作日（7–11 días）稳定妥投】，采用地道波多黎各西语或西英混排，严禁承诺偏激进的 5-8 天时效，行动号召引导 `Toca 'Comprar ahora' abajo`（严禁域名与任何分期词）。"
            if cc == "PR"
            else "目标市场为美国 (US)：主打【质量背书 / 批次级第三方 COA / >=99% HPLC 纯度 / 10 支装整盒冷链直购】，干练科研直购语态，行动号召引导 `Tap 'Shop Now' below`（严禁域名与任何分期词）。"
        )
        def _build_pair_prompt(sub_briefs: list[dict[str, Any]]) -> str:
            return (
                f"{market_note}\n"
                f"知识库与站点真值上下文：{json.dumps(kb_context_obj, ensure_ascii=False)}\n"
                f"待决策的 {len(sub_briefs)} 个 80/20 防撞处方槽位：{json.dumps(sub_briefs, ensure_ascii=False)}\n"
                "请严格输出 JSON 对象：\n"
                "{\n"
                '  "prescriptions": [\n'
                "    {\n"
                '      "slot_index": 0,\n'
                f'      "chosen_target_tier_cn": "{CANONICAL_TARGET_TIER_ENUM_CN}",\n'
                f'      "chosen_layout_type_cn": "{CANONICAL_LAYOUT_TYPE_ENUM_CN}",\n'
                '      "ai_strategy_reason_cn": "1句直白中文说明为什么推荐这张图（严格 <=20 字，不暴露进货成本/POAS/内部字段）",\n'
                '      "poster_headline_en": "3~5个全大写英文吸睛主标题词",\n'
                '      "poster_subheadline_en": "6~10个词的清晰英文利益副标题",\n'
                '      "image_gen_prompt_en": "完整的英文 1:1 square (1024x1024) commercial Meta feed advertisement poster 生图提示词，包含 1. [BACKGROUND & ATMOSPHERE]: ... 2. [TOP HEADER & BOLD AD TYPOGRAPHY]: ... 3. [HIGH-IMPACT OFFER BADGE]: ... 4. [HERO PRODUCT & RAZOR-SHARP LABELS]: ... 5. [BOTTOM 4-ICON TRUST BAR]: ... 6. [STRICT COMPLIANCE EXCLUSIONS]: ... 六段完整描述，且机位/载体/精确瓶数/瓶盖色与 mandatory_locked_skin 100% 吻合",\n'
                '      "primary_text": "高转化目标市场主文案（首句避开近14天避重指纹，不重复同一SKU代号，零域名零分期）",\n'
                '      "headline": "Meta 标题槽",\n'
                '      "description": "Meta 描述槽",\n'
                '      "guardrail_note_cn": "1句直白拍照避坑提醒（严格 <=20 字，如：图上别出现针头、注射器或真人皮肤）"\n'
                "    }\n"
                "  ]\n"
                "}"
            )

        raw_rx_list: list[Any] = []
        if len(slot_briefs_for_llm) <= 2:
            llm_out = router.generate_json(_build_pair_prompt(slot_briefs_for_llm), system_prompt=sys_creative_director, reasoning_effort="low")
            raw_rx_list = list((llm_out or {}).get("prescriptions") or (llm_out or {}).get("copies") or [])
        else:
            chunks = [slot_briefs_for_llm[i : i + 2] for i in range(0, len(slot_briefs_for_llm), 2)]

            def _run_chunk(chk: list[dict[str, Any]]) -> list[Any]:
                out_c = LLMRouter(settings).generate_json(_build_pair_prompt(chk), system_prompt=sys_creative_director, reasoning_effort="low")
                return list((out_c or {}).get("prescriptions") or (out_c or {}).get("copies") or [])

            with ThreadPoolExecutor(max_workers=min(3, len(chunks))) as pool:
                for sub_res in pool.map(_run_chunk, chunks):
                    raw_rx_list.extend(sub_res)

        if isinstance(raw_rx_list, list):
            for c_it in raw_rx_list:
                if isinstance(c_it, dict) and isinstance(c_it.get("slot_index"), int):
                    ai_slot_decisions[int(c_it["slot_index"])] = {
                        "chosen_target_tier_cn": str(c_it.get("chosen_target_tier_cn") or "").strip(),
                        "chosen_layout_type_cn": str(c_it.get("chosen_layout_type_cn") or "").strip(),
                        "ai_strategy_reason_cn": str(c_it.get("ai_strategy_reason_cn") or "").strip(),
                        "poster_headline_en": str(c_it.get("poster_headline_en") or "").strip(),
                        "poster_subheadline_en": str(c_it.get("poster_subheadline_en") or "").strip(),
                        "image_gen_prompt_en": str(c_it.get("image_gen_prompt_en") or "").strip(),
                        "primary_text": str(c_it.get("primary_text") or "").strip(),
                        "headline": str(c_it.get("headline") or "").strip(),
                        "description": str(c_it.get("description") or "").strip(),
                        "guardrail_note_cn": str(c_it.get("guardrail_note_cn") or "").strip(),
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
        ai_dec = ai_slot_decisions.get(idx - 1) or {}

        ev_bullets: list[str] = []
        if ai_dec.get("ai_strategy_reason_cn"):
            ev_bullets.append(ai_dec["ai_strategy_reason_cn"])
        if runs_n >= 0.5:
            cps_str = f"（约 ${cps_val:.0f}/单）" if cps_val is not None else ""
            ev_bullets.append(f"老客户验证过，容易出单{cps_str}")
        else:
            ev_bullets.append("参考同行热投的新卖点，小预算试水")
        if matched_vocs:
            top_v = matched_vocs[0]
            ev_bullets.append(f"客户常问：「{top_v['customer_raw_quote'][:36]}」")
        if float(slot.get("adlib_longevity_boost") or 0.0) > 0:
            ev_bullets.append(f"同行热投参考：{adlib_30d_cnt} 条跑满 30 天以上")

        if ai_dec.get("guardrail_note_cn"):
            combined_guardrail_cn = ai_dec["guardrail_note_cn"]
        elif neg_cases:
            combined_guardrail_cn = f"避坑：{neg_cases[0]['title_cn']}"
        else:
            combined_guardrail_cn = "图上别出现针头、注射器或真人皮肤，价格与店铺保持一致。"

        ai_full_prompt = ai_dec.get("image_gen_prompt_en") or ""
        if _is_ai_poster_prompt_safe(ai_full_prompt, max_allowed_pct=max_allowed_pct):
            img_prompt_en = ai_full_prompt
        else:
            img_prompt_en = build_english_image_gen_prompt(
                brand_name=brand_name,
                sku_codes=sku_codes,
                sku_items=skus_slot,
                skin=skin,
                hook_tag=str(slot.get("hook_tag") or ""),
                selling_point_tag=str(slot.get("selling_point_tag") or ""),
                country_code=cc,
                promo_badge_en=promo_badge_en,
                poster_headline_en=ai_dec.get("poster_headline_en") or "",
                poster_subheadline_en=ai_dec.get("poster_subheadline_en") or "",
                layout_archetype_en=ai_dec.get("chosen_layout_type_cn") or "",
            )

        voc_hook_line = str(matched_vocs[0].get("suggested_ad_copy_local") or "").strip() if matched_vocs else ""
        if cc == "PR":
            default_primary = (
                f"{voc_hook_line + ' ' if voc_hook_line else ''}"
                f"{brand_name} Verified >=99% HPLC Lyophilized 10-Vial Kits ({sku_join}) — Envío directo a Puerto Rico sin recargos de isla, "
                f"envío gratis en pedidos desde $285 y cadena de frío completa (entrega estimada 7–11 días hábiles). {promo_en}. Toca 'Comprar ahora' abajo."
            )
            default_headline = f"{brand_name} · Puerto Rico Directo 7–11 Días · Envío Gratis $285+ ({sku_join})"
            default_desc = "Sin Recargos de Isla · Cadena de Frío · >=99% HPLC COA"
        else:
            default_primary = (
                f"{voc_hook_line + ' ' if voc_hook_line else ''}"
                f"{brand_name} Factory-Direct Supply — Batch-verified >=99% HPLC purity 10-vial lyophilized kits ({sku_join}) stocked in climate-controlled US fulfillment. "
                f"Discreet 7-11 business day tracked cold-chain delivery for labs, clinics & bulk buyers. {promo_en}."
            )
            default_headline = f"{brand_name} · >=99% COA 10-Vial Kits ({sku_join}) · US Stock"
            default_desc = "Factory-Direct Tiered Pricing · Cold-Chain Tracked Dispatch"

        from ..ai.compliance_scanner import collect_all_site_domains, sanitize_copy_dict_prohibitions

        all_doms_rx = collect_all_site_domains(reg)
        copy_pack = sanitize_copy_dict_prohibitions(
            {
                "primary_text": (ai_dec["primary_text"] if ai_dec.get("primary_text") else default_primary),
                "headline": (ai_dec["headline"] if ai_dec.get("headline") else default_headline),
                "description": (ai_dec["description"] if ai_dec.get("description") else default_desc),
                "chosen_target_tier_cn": ai_dec.get("chosen_target_tier_cn") or "诊所/实验室 B2B 与批发直采",
                "chosen_layout_type_cn": ai_dec.get("chosen_layout_type_cn") or "商业广告信息流海报",
                "promo_rule_cn": promo_cn,
                "url_params_reminder_cn": "完整带 ?cr=Cxxxx 探针的追踪链接请粘贴至 Meta『网站网址 (Website URL)』，底下的『网址参数 (URL parameters)』框保持留空防重复拼接。",
            },
            all_doms_rx,
            is_spanish=(cc == "PR"),
        )

        evidence_trace = {
            "summary_reason_cn": " ".join(ev_bullets),
            "bullets_cn": ev_bullets,
            "slot_key": slot["slot_key"],
            "chosen_target_tier_cn": copy_pack["chosen_target_tier_cn"],
            "chosen_layout_type_cn": copy_pack["chosen_layout_type_cn"],
            "ai_synthesized": bool(ai_dec),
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
        "clone_count": sum(1 for x in created_prescriptions if x["allocation_bucket"] in ("WINNER_GENE_CLONE", "WINNER_DERIVATIVE")),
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
    allow_llm_on_empty: bool = False,
) -> dict[str, Any]:
    cc = (country_code or "US").strip().upper()
    rows = [
        _format_prescription_row_for_client(dict(r), viewer_role=viewer_role)
        for r in con.execute(
            """
            SELECT * FROM creative_prescriptions_log
            WHERE site_id = ? AND country_code = ? AND status IN ('ISSUED', 'ADOPTED')
            ORDER BY
                CASE
                    WHEN status = 'ISSUED' AND allocation_bucket IN ('WINNER_GENE_CLONE', 'WINNER_DERIVATIVE') THEN 0
                    WHEN status = 'ISSUED' THEN 1
                    ELSE 2
                END,
                created_at DESC, prescription_id ASC
            LIMIT 10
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
            allow_llm=bool(allow_llm_on_empty),
        )
    occ = get_occupied_visual_skins(con, country_code=cc, exclude_site_id=site_id, viewer_role="BUYER")
    return {
        "ok": True,
        "site_id": site_id,
        "country_code": cc,
        "batch_size": len(rows),
        "exploit_count": sum(1 for x in rows if x["allocation_bucket"] == "EXPLOIT_80"),
        "explore_count": sum(1 for x in rows if x["allocation_bucket"] == "EXPLORE_20"),
        "clone_count": sum(1 for x in rows if x["allocation_bucket"] in ("WINNER_GENE_CLONE", "WINNER_DERIVATIVE")),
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
