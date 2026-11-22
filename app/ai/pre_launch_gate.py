"""Pre-Launch Compliance Check & Store Tracking Link Issuance (`app/ai/pre_launch_gate.py`).
Implements Iron Law #2 (Store API owns Cxxxx issuance) + V3.1 Plain-Language & 04:00 PT Scheduling Tip:
- Compliance Hard Checks (immutable; cannot be bypassed by trial quota):
  1. Cross-site `pHash > 0.80` & cross-site MD5 anti-association lock
  2. Global blacklisted waste creative `pHash > 0.85` lock
  3. Dynamic `compliance_and_brand_lexicon` scan + peer site brand leak check
  4. Dynamic `active_promos_json` fake-discount / non-existent Free Samples check
  5. Dynamic `sku_catalog_margins` SKU spelling & mg specification consistency check
- Optimization Suggestions (`scoring_rubric_weights` driven) + weekly creative trial quota
- Default scheduling tip:美西 `04:00 PT`（美东清晨 `07:00 ET`）起跑避开深夜低质流量。
"""
from __future__ import annotations

import base64
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.horse_race_engine import (
    color_signature_similarity,
    compute_image_color_signature,
    infer_l1_and_l2b_features,
)
from ..engines.rubric_calibrator import get_enforcement_phase_status
from ..integrations.store_link_api import StoreLinkAPIClient
from ..settings import AppSettings
from ..utils.image_hash import (
    compute_bytes_md5_and_phash,
    extract_embedded_text,
    phash_similarity,
    validate_raster_image_upload,
)
from ..utils.tz_clock import get_dual_clock_status
from .llm_router import LLMRouter

PCT_OFF_RE = re.compile(r"(\d{1,2})\s*%\s*off", re.IGNORECASE)
SKU_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2,4}\d{1,3})(?![A-Za-z0-9])")
DIRECT_BUY_RE = re.compile(r"\b(shop|buy|order|restock|checkout|pricing on our website|in stock|ready to ship)\b", re.I)


def build_standard_ad_name(
    reg: DynamicRegistry,
    buyer_code: str,
    country_code: str,
    bucket: str,
    cr_code: str,
    post_format: str,
    mmdd: str | None = None,
) -> str:
    tpl = str(reg.get_hyperparam("ad_naming_template", "{buyer_code}_{country}_{bucket}_{cr_code}_{post_format}_{mmdd}"))
    fmt_clean = "LinkCard" if str(post_format).upper() == "LINK_CARD" else "PhotoPost"
    day_tag = mmdd or datetime.now(timezone.utc).strftime("%m%d")
    return tpl.format(
        buyer_code=(buyer_code or "BY").upper(),
        country=(country_code or "US").upper(),
        bucket=(bucket or "ABO").upper(),
        cr_code=(cr_code or "C0001").upper(),
        post_format=fmt_clean,
        mmdd=day_tag,
    )


def audit_and_prepare_link_package(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    site_id: str,
    user_id: str,
    target_country: str,
    media_type: str,
    post_format: str,
    primary_text: str,
    headline_text: str,
    description_text: str,
    page_name_used: str,
    image_bytes: bytes | None = None,
    filename: str = "creative.png",
    lab_analysis_id: str | None = None,
    l1_product_line: str | None = None,
    l1_offer_structure: str | None = None,
    l1_target_tier: str | None = None,
    concept_id: str | None = None,
    source_clone_order_id: str | None = None,
    l2b_scene_override: str | None = None,
    l2b_layout_override: str | None = None,
) -> dict[str, Any]:
    reg = DynamicRegistry(con)
    site = reg.get_site(site_id)
    if not site:
        raise ValueError(f"未知站点: {site_id}")

    user_row = con.execute("SELECT * FROM users_and_buyers WHERE user_id = ?", (user_id,)).fetchone()
    buyer_code = user_row["buyer_code"] if user_row else "BY"
    viewer_role = str(user_row["role"] or "BUYER").upper() if user_row else "BUYER"
    remaining_explore = max(0, int(user_row["weekly_explore_quota"] or 2) - int(user_row["weekly_explore_used"] or 0)) if user_row else 2

    clean_lab_id = str(lab_analysis_id or "").strip() or None
    if (not image_bytes) and clean_lab_id:
        lab_row = con.execute(
            "SELECT analysis_id, user_id, image_path FROM creative_lab_analyses WHERE analysis_id = ?",
            (clean_lab_id,),
        ).fetchone()
        if not lab_row:
            raise ValueError(f"未找到关联审图记录: {clean_lab_id}")
        if viewer_role != "ADMIN" and str(lab_row["user_id"]) != str(user_id):
            raise PermissionError("无权引用他人审图实验室文件")
        rel_img = str(lab_row["image_path"] or "").strip()
        if not rel_img:
            raise ValueError("该次审图记录未保存图片文件，请上传定稿图片文件")
        abs_lab_img = settings.root_dir / rel_img
        if not abs_lab_img.exists():
            raise ValueError("审图原图缓存已不存在，请重新选择图片上传")
        image_bytes = abs_lab_img.read_bytes()
        filename = abs_lab_img.name

    if not image_bytes:
        raise ValueError("请上传广告素材图片，或从【素材解析与改优】点击免重传直通生链")
    canon_ext = validate_raster_image_upload(image_bytes, filename)

    cc = (target_country or "US").strip().upper()
    c_rule = reg.get_country_rule(cc)
    store_client = StoreLinkAPIClient(settings, con)
    link_options = store_client.get_link_options(site_id)
    clock_info = get_dual_clock_status()

    md5_hex, phash_hex = compute_bytes_md5_and_phash(image_bytes)
    embedded_txt = extract_embedded_text(image_bytes, filename)
    combined_text = "\n".join(filter(None, [primary_text, headline_text, description_text, embedded_txt]))

    hard_violations: list[dict[str, str]] = []
    soft_penalties: list[dict[str, str]] = []

    # ---- L2A Compliance Check 1: Cross-Site pHash (>0.80), Global Vault Duplicate (>0.85) & Blacklist ----
    max_cross_sim = reg.get_float("phash_cross_site_max_sim", 0.80)
    bl_min_sim = reg.get_float("phash_blacklist_min_sim", 0.85)
    color_sig = compute_image_color_signature(image_bytes)

    peer_creatives = con.execute(
        """
        SELECT global_cr_id, site_id, file_md5, image_phash, color_signature_json,
               lifecycle_state, cohort_mode, l2b_scene_setting, l2b_layout_type
        FROM creatives_vault
        WHERE lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED')
        """
    ).fetchall()

    for pc in peer_creatives:
        sim = phash_similarity(phash_hex, pc["image_phash"]) if (phash_hex and pc["image_phash"] and pc["image_phash"] != "0000000000000000") else 0.0
        if pc["site_id"] != site_id:
            if pc["file_md5"] == md5_hex or sim > max_cross_sim:
                sim_pct = 100.0 if pc["file_md5"] == md5_hex else round(sim * 100, 1)
                hard_violations.append(
                    {
                        "code": "CROSS_SITE_PHASH_COLLISION",
                        "match": f"{pc['global_cr_id']} (相似度 {sim_pct}%)",
                        "reason": f"跨站点撞图必改项：与站点 {pc['site_id']} 素材 {pc['global_cr_id']} 画面相似度达 {sim_pct}%（上限 {max_cross_sim*100:.0f}%），严禁多站混用同源图导致关联风险。",
                    }
                )
                break
        if (pc["lifecycle_state"] == "BLACKLISTED" or pc["cohort_mode"] == "legacy_falsified") and (pc["file_md5"] == md5_hex or sim > bl_min_sim):
            sim_pct = 100.0 if pc["file_md5"] == md5_hex else round(sim * 100, 1)
            hard_violations.append(
                {
                    "code": "BLACKLISTED_WASTE_CREATIVE",
                    "match": f"{pc['global_cr_id']} (相似度 {sim_pct}%)",
                    "reason": f"命中全队已证伪停用废图库 ({pc['global_cr_id']}，相似度 {sim_pct}% > 85%)，严禁重复空烧历史确认不出单的废图。",
                }
            )
            break
        if pc["site_id"] == site_id and (pc["file_md5"] == md5_hex or sim > bl_min_sim):
            sim_pct = 100.0 if pc["file_md5"] == md5_hex else round(sim * 100, 1)
            hard_violations.append(
                {
                    "code": "DUPLICATE_VAULT_CREATIVE",
                    "match": f"{pc['global_cr_id']} (相似度 {sim_pct}%)",
                    "reason": f"命中资产底库同图防重门禁：与已入库素材 {pc['global_cr_id']} 相似度达 {sim_pct}%（>85%），禁止把历史老图或在跑同图重复上传占赛马位。",
                }
            )
            break

    # Bare syringe / needle deterministic block
    m_needle = re.search(r"\b(syringe|syringes|needle|needles|hypodermic|subcutaneous)\b|注射器|针头", combined_text, re.I)
    if m_needle:
        hard_violations.append(
            {
                "code": "BANNED_SYRINGE_VISUAL_OR_TEXT",
                "match": m_needle.group(0),
                "reason": "L2A 3秒安检硬拦截：检测到针头/注射器/皮下注射相关高危词或画面标签，请脱敏重传纯盲标西林瓶画面。",
            }
        )

    # ---- Compliance Check 2: Dynamic Compliance & Deprecated/Peer Brand Lexicon ----
    lexicon = reg.list_lexicon(site_id=site_id, active_only=True)
    for entry in lexicon:
        etype = entry["entry_type"]
        pat = entry["pattern_text"]
        sev = entry["severity"]
        target_haystack = page_name_used if etype == "BAD_PAGE_REGEX" else combined_text
        if not target_haystack:
            continue
        try:
            m = re.search(pat, target_haystack, re.IGNORECASE)
        except re.error:
            m = re.search(re.escape(pat), target_haystack, re.IGNORECASE)
        if m:
            item = {
                "code": etype,
                "match": m.group(0),
                "reason": entry.get("reason_note") or f"命中合规词库规则 [{etype}]",
            }
            if sev == "HARD_BLOCK":
                hard_violations.append(item)
            else:
                soft_penalties.append(item)

    for other_site in reg.list_sites(active_only=True):
        if other_site["site_id"] != site_id and other_site["current_brand_name"]:
            obrand = other_site["current_brand_name"].strip()
            if len(obrand) >= 4 and re.search(re.escape(obrand), combined_text, re.I):
                hard_violations.append(
                    {
                        "code": "CROSS_SITE_BRAND_LEAK",
                        "match": obrand,
                        "reason": f"跨站串牌必改项：文案或图片出现了兄弟站点 {other_site['site_id']} 的品牌词 '{obrand}'（本站品牌为 '{site['current_brand_name']}'）。",
                    }
                )

    # ---- Compliance Check 3: Store Active Promo Integrity ----
    promos = site.get("active_promos") or {}
    max_pct_allowed = float(promos.get("max_equiv_discount_pct") or 15.0)
    allow_free_samples = bool(promos.get("allow_free_samples", False))
    for m_pct in PCT_OFF_RE.finditer(combined_text):
        claimed_pct = float(m_pct.group(1))
        if claimed_pct > max_pct_allowed:
            hard_violations.append(
                {
                    "code": "FAKE_DISCOUNT_OVERCLAIM",
                    "match": m_pct.group(0),
                    "reason": f"虚假折扣必改项：宣称 '{m_pct.group(0)}' 超出本站当前真实最高折算力度 ({max_pct_allowed:g}% OFF)。",
                }
            )
    if not allow_free_samples and re.search(r"\bfree\s+samples?\b", combined_text, re.I):
        hard_violations.append(
            {
                "code": "FAKE_FREE_SAMPLE_CLAIM",
                "match": "FREE SAMPLES",
                "reason": "本站当前未开启免费小样活动，禁止写 'FREE SAMPLES' 招来低意向白嫖流量。",
            }
        )

    # ---- Compliance Check 4: SKU Code & Specification Consistency ----
    sku_map = {
        r["sku_code"].upper(): dict(r)
        for r in con.execute("SELECT sku_code, spec_label, retail_price_usd FROM sku_catalog_margins").fetchall()
    }
    known_typos = {"MOST10": "MOTS10", "TRZ30": "TR30", "RTA40": "RT40"}
    for bad_sku, right_sku in known_typos.items():
        if re.search(rf"\b{bad_sku}\b", combined_text, re.I):
            hard_violations.append(
                {
                    "code": "SKU_SPELLING_TYPO",
                    "match": bad_sku,
                    "reason": f"瓶贴/文案商品代号拼写错误：检测到 '{bad_sku}'（正确应为 '{right_sku}'）。",
                }
            )

    detected_skus = sorted({m.group(1).upper() for m in SKU_TOKEN_RE.finditer(combined_text) if m.group(1).upper() in sku_map})
    for sk in detected_skus:
        spec_lbl = sku_map[sk]["spec_label"]
        expected_mg = re.match(r"(\d+)\s*mg", spec_lbl, re.I)
        if expected_mg:
            mg_val = expected_mg.group(1)
            wrong_mg = re.search(rf"\b{sk}\s*[-:]?\s*(\d+)\s*mg\b", combined_text, re.I)
            if wrong_mg and wrong_mg.group(1) != mg_val:
                hard_violations.append(
                    {
                        "code": "SKU_MG_MISMATCH",
                        "match": wrong_mg.group(0),
                        "reason": f"规格毫克数不符：{sk} 标准规格为 {spec_lbl}，文案误写为 {wrong_mg.group(1)}mg。",
                    }
                )

    # ---- Optional Dual-Protocol LLM Vision Check ----
    router = LLMRouter(settings)
    rubric_weights = {
        r["feature_key"]: float(r["active_weight"])
        for r in con.execute("SELECT feature_key, active_weight FROM scoring_rubric_weights WHERE rule_tier = 'SOFT_DYNAMIC'").fetchall()
    }
    rubric_ver = int(con.execute("SELECT COALESCE(MAX(rubric_version), 1) AS v FROM scoring_rubric_weights").fetchone()["v"] or 1)
    phase_info = get_enforcement_phase_status(reg)

    ai_resp = None
    if router.public_status()["active"]:
        prompt = (
            f"你是跨境多肽广告素材上新合规检查与转化优化助手（全程大白话，严禁出现股市炒股词）。\n"
            f"目标市场: {cc} (语言: {c_rule['default_lang_tag']}) | 站点: {site_id}:{site['active_clean_domain']} (品牌: {site['current_brand_name']})\n"
            f"版式: {post_format} | 主文案: {primary_text} | 标题: {headline_text} | 副标题: {description_text} | 主页: {page_name_used}\n"
            f"合法生链选项字典: {json.dumps(link_options, ensure_ascii=False)}\n"
            "输出 JSON: {\"hard_gate_violations\": [{\"code\":..., \"match\":..., \"reason\":...}], "
            "\"detected_features\": [\"FORMAT_LINK_CARD\", ...], \"visual_motif\": \"KIT_10VIAL\", "
            "\"prefilled_link_package\": {\"hook_tag\":..., \"format_tag\":..., \"selling_point_tag\":..., \"lang_tag\":..., \"landing_type\":..., \"landing_value\":..., \"remark\":...}, "
            "\"optimized_copy\": {\"primary_text\":..., \"headline_text\":..., \"description_text\":...}}"
        )
        ai_resp = router.generate_json(prompt, image_bytes=image_bytes, reasoning_effort="low")
        if ai_resp and isinstance(ai_resp.get("hard_gate_violations"), list):
            for hv in ai_resp["hard_gate_violations"]:
                if isinstance(hv, dict) and hv.get("reason"):
                    hard_violations.append(
                        {
                            "code": str(hv.get("code") or "VISION_HARD_GATE"),
                            "match": str(hv.get("match") or "画面高危特征"),
                            "reason": str(hv["reason"]),
                        }
                    )

    # ---- Effect Optimization Score ----
    detected_features: list[str] = []
    if str(post_format).upper() == "LINK_CARD" and headline_text.strip() and description_text.strip():
        detected_features.append("FORMAT_LINK_CARD")

    has_direct_buy = bool(DIRECT_BUY_RE.search(combined_text))
    has_b2b_inquiry_penalty = any(p["code"] == "BANNED_INQUIRY_PHRASE" for p in soft_penalties)
    if has_direct_buy and not has_b2b_inquiry_penalty:
        detected_features.append("COPY_DIRECT_BUY_VS_INQUIRY")

    motif = (ai_resp or {}).get("visual_motif")
    if not motif:
        if re.search(r"\b(10\s*vials?|blister|kit|coa|cold\s*storage|99%)\b", combined_text, re.I) or detected_skus:
            motif = "KIT_10VIAL"
        else:
            motif = "EXPLORE_NEW"
    if motif in ("KIT_10VIAL", "LAB_VIALS", "CLEANROOM_WAREHOUSE"):
        detected_features.append("VISUAL_PROVEN_MOTIF")

    if not soft_penalties and len(primary_text.strip()) >= 20:
        detected_features.append("COPY_CLEAN_CLARITY")

    if ai_resp and isinstance(ai_resp.get("detected_features"), list):
        for f_extra in ai_resp["detected_features"]:
            if f_extra in rubric_weights and f_extra not in detected_features:
                detected_features.append(f_extra)

    max_possible = sum(v for k, v in rubric_weights.items() if not k.startswith("STORE_") and v > 0) or 100.0
    raw_points = sum(rubric_weights.get(fk, 0.0) for fk in detected_features)
    penalty_deduct = len(soft_penalties) * 12.0
    soft_score = round(max(0.0, min(100.0, (raw_points / max_possible) * 100.0 - penalty_deduct)), 1)

    valid_hooks = link_options.get("hooks") or ["发货速度"]
    valid_formats = link_options.get("formats") or ["单图"]
    valid_sells = link_options.get("selling_points") or ["纯度"]
    valid_langs = link_options.get("languages") or ["英文"]
    valid_cats = [c["value"] for c in (link_options.get("categories") or [{"value": "bestselling"}])]
    valid_prods = [p["value"] for p in (link_options.get("products") or [])]

    ai_pkg = (ai_resp or {}).get("prefilled_link_package") or {}

    def _pick(val: str | None, allowed: list[str], fallback_idx: int = 0) -> str:
        if val and val in allowed:
            return val
        return allowed[min(fallback_idx, len(allowed) - 1)]

    default_hook = "发货速度" if re.search(r"\b(days|ship|dispatch|stock)\b", combined_text, re.I) else valid_hooks[0]
    default_sell = "纯度" if re.search(r"\b(coa|99%|purity|hplc)\b", combined_text, re.I) else valid_sells[0]
    default_fmt = "轮播图" if media_type == "CAROUSEL" else ("视频" if media_type == "VIDEO" else "单图")
    default_lang = c_rule.get("default_lang_tag") or "英文"

    if len(detected_skus) == 1 and detected_skus[0].lower() in valid_prods:
        def_ltype, def_lval = "PRODUCT", detected_skus[0].lower()
    else:
        def_ltype, def_lval = "CATEGORY", valid_cats[0]

    sku_tag_str = "_".join(detected_skus[:3]) if detected_skus else "MultiKit"
    prefilled_package = {
        "media_kind": "VIDEO" if media_type == "VIDEO" else ("CAROUSEL" if media_type == "CAROUSEL" else "IMAGE"),
        "hook_tag": _pick(ai_pkg.get("hook_tag"), valid_hooks, valid_hooks.index(default_hook) if default_hook in valid_hooks else 0),
        "format_tag": _pick(ai_pkg.get("format_tag"), valid_formats, valid_formats.index(default_fmt) if default_fmt in valid_formats else 0),
        "selling_point_tag": _pick(ai_pkg.get("selling_point_tag"), valid_sells, valid_sells.index(default_sell) if default_sell in valid_sells else 0),
        "lang_tag": _pick(ai_pkg.get("lang_tag"), valid_langs, valid_langs.index(default_lang) if default_lang in valid_langs else 0),
        "landing_type": "PRODUCT" if (ai_pkg.get("landing_type") == "PRODUCT" and ai_pkg.get("landing_value") in valid_prods) else def_ltype,
        "landing_value": ai_pkg.get("landing_value") if (ai_pkg.get("landing_value") in valid_cats + valid_prods) else def_lval,
        "remark": str(ai_pkg.get("remark") or f"{motif}_{sku_tag_str}_{post_format}")[:80],
    }

    # ---- L1 + L2B 3-Layer Structured Feature Extraction & Anti-Fake-Wash Gate ----
    parent_seed_id = None
    wo_row = None
    if source_clone_order_id:
        wo_row = con.execute(
            "SELECT * FROM cross_site_clone_workorders WHERE workorder_id = ?",
            (source_clone_order_id.strip(),),
        ).fetchone()
        if wo_row:
            parent_seed_id = wo_row["seed_global_cr_id"]
            if not concept_id:
                concept_id = wo_row["concept_id"]

    ai_l2b_raw = (ai_resp or {}).get("l2b_slots") if isinstance((ai_resp or {}).get("l2b_slots"), dict) else {}
    if l2b_scene_override:
        ai_l2b_raw = {**ai_l2b_raw, "scene_setting": l2b_scene_override}
    if l2b_layout_override:
        ai_l2b_raw = {**ai_l2b_raw, "layout_type": l2b_layout_override}

    three_layer = infer_l1_and_l2b_features(
        primary_text,
        headline_text,
        l1_overrides={
            "l1_product_line": l1_product_line,
            "l1_offer_structure": l1_offer_structure,
            "l1_target_tier": l1_target_tier,
            "concept_id": concept_id,
        },
        ai_l2b=ai_l2b_raw,
    )

    # Anti-Fake-Wash Gate (`防假洗图占赛马位门禁`) when submitting against a cross-site clone workorder
    if parent_seed_id:
        seed_row = con.execute(
            "SELECT global_cr_id, image_phash, color_signature_json, l2b_scene_setting, l2b_layout_type, primary_text, headline_text FROM creatives_vault WHERE global_cr_id = ?",
            (parent_seed_id,),
        ).fetchone()
        if seed_row:
            seed_sim = phash_similarity(phash_hex, seed_row["image_phash"]) if (phash_hex and seed_row["image_phash"]) else 0.0
            try:
                seed_csig = json.loads(seed_row["color_signature_json"] or "[]")
            except ValueError:
                seed_csig = []
            col_sim = color_signature_similarity(color_sig, seed_csig)
            seed_inf = infer_l1_and_l2b_features(seed_row["primary_text"] or "", seed_row["headline_text"] or "")
            seed_scene = seed_row["l2b_scene_setting"] or seed_inf["l2b_scene_setting"]
            seed_layout = seed_row["l2b_layout_type"] or seed_inf["l2b_layout_type"]
            same_scene_and_layout = (
                three_layer["l2b_scene_setting"] == seed_scene and three_layer["l2b_layout_type"] == seed_layout
            )
            if seed_sim > 0.85 or (col_sim >= 0.94 and same_scene_and_layout):
                hard_violations.append(
                    {
                        "code": "FAKE_WASH_SAME_LAYOUT",
                        "match": f"源图 {parent_seed_id} (pHash {seed_sim*100:.1f}% / 色彩分布 {col_sim*100:.1f}%)",
                        "reason": (
                            f"防假洗图门禁拦截：当前改款与源站图 {parent_seed_id} 场景【{seed_scene}】与版式【{seed_layout}】未做实质重构"
                            f"（禁止仅调 2% 色温/微裁边占用本站宝贵的 3 个 ABO 测试名额），请切换底图场景或构图后重传！"
                        ),
                    }
                )
    elif wo_row and str(wo_row["source_kind"] or "") == "EXTERNAL_PEER_IMITATE" and wo_row["source_intel_id"]:
        peer_row = con.execute(
            "SELECT id, page_name, md5, phash FROM intel_creatives WHERE id = ?",
            (int(wo_row["source_intel_id"]),),
        ).fetchone()
        if peer_row:
            peer_sim = (
                1.0
                if (peer_row["md5"] and peer_row["md5"] == md5_hex)
                else (phash_similarity(phash_hex, peer_row["phash"]) if (phash_hex and peer_row["phash"]) else 0.0)
            )
            if peer_sim > 0.90:
                hard_violations.append(
                    {
                        "code": "FAKE_WASH_RAW_COMPETITOR_IMAGE",
                        "match": f"同行原图 #{peer_row['id']} ({peer_row['page_name']} · 相似度 {peer_sim*100:.1f}%)",
                        "reason": "防搬运门禁拦截：严禁直接上传未重构的外部同行原图占测试槽！请按仿拍工单改图指南换台面、换视角重新实拍或 AI 异构重做后再传。",
                    }
                )

    phase = phase_info["phase"]
    pass_line = float(phase_info["dynamic_pass_score"])

    if hard_violations:
        verdict = "HARD_GATE_BLOCK"
        can_issue_link = False
        can_explore_bypass = False
        gate_summary = f"违规必改项拦截（共 {len(hard_violations)} 项封号/撞图红线）：新创意试错名额不可绕过，请修改后再生成投放链接。"
    elif phase == "PHASE_A_ADVISORY":
        verdict = "PASS_CLEAN" if soft_score >= 70.0 else "PASS_ADVISORY"
        can_issue_link = True
        can_explore_bypass = False
        gate_summary = f"违规必改项全部通过（效果建议分 {soft_score} 分），可直接点击下方按钮向独立站申请专属追踪链接。"
    else:
        if soft_score >= pass_line:
            verdict = "PASS_CLEAN"
            can_issue_link = True
            can_explore_bypass = False
            gate_summary = f"素材上新检查通过（效果建议分 {soft_score} >= 门槛 {pass_line} 分），可直接生成独立站专属追踪链接。"
        else:
            verdict = "SOFT_GATE_HOLD"
            can_issue_link = False
            can_explore_bypass = remaining_explore > 0
            gate_summary = (
                f"效果优化建议分 {soft_score} 分低于当前建议线 {pass_line} 分。"
                + (
                    f"可先按下方建议补全直购三槽位文案，或勾选消耗 1 个【新创意试错名额（本周剩余 {remaining_explore} 个）】直接上架实测。"
                    if can_explore_bypass
                    else "本周新创意试错名额已用完，请按下方建议优化文案后再申请链接。"
                )
            )

    raw_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(filename or "creative").stem).strip("_") or "creative"
    safe_fname = f"{uuid.uuid4().hex[:8]}_{raw_stem[:48]}{canon_ext}"
    saved_path = settings.uploads_dir / site_id / safe_fname
    saved_path.parent.mkdir(parents=True, exist_ok=True)
    saved_path.write_bytes(image_bytes)

    draft_id = f"DRAFT_{site_id}_{uuid.uuid4().hex[:10]}"
    lifecycle = "HARD_BLOCKED" if hard_violations else "READY_FOR_LINK"

    optimized_copy = (ai_resp or {}).get("optimized_copy") or {
        "primary_text": (
            f"HPLC >=99% Batch COA Verified ({', '.join(detected_skus[:3]) or '10-Vial Lyophilized Kits'}). "
            f"Cold-chain stocked & ready to order online — transparent tiered pricing on our website ({site['active_clean_domain']})."
            if c_rule["default_lang_tag"] == "英文"
            else f"Pureza >=99% verificada por COA ({', '.join(detected_skus[:3]) or 'Kits de 10 viales'}). Compra directa online con precios transparentes en {site['active_clean_domain']}."
        ),
        "headline_text": f"{site['current_brand_name']} · >=99% COA 10-Vial Kits · Shop Direct Online",
        "description_text": "Cold-Storage Verified · 5-8 Days Tracked Delivery · Apple Pay & Klarna Supported",
    }

    schedule_tip = (
        f"排期提醒：新建测新图计划建议将启动时间排期在美西 {clock_info['recommended_schedule_pt']}"
        f"（{clock_info['recommended_schedule_bjt']}，对应美东清晨 07:00），避开 00:00–03:30 PT 全美深夜低质流量空烧。"
    )
    audit_bundle = {
        "verdict": verdict,
        "lab_analysis_id": clean_lab_id,
        "hard_gate_violations": hard_violations,
        "soft_penalties": soft_penalties,
        "detected_features": detected_features,
        "soft_score": soft_score,
        "phase": phase,
        "dynamic_pass_score": pass_line,
        "optimized_copy": optimized_copy,
        "schedule_tip_cn": schedule_tip,
        "target_bucket_advice": (
            f"建议投往【{cc} 测新图计划 · ABO · 单组 ${c_rule['single_test_abo_usd']:g}/天】；{schedule_tip}"
            if c_rule["market_tier"] == "TIER_1_PRIMARY"
            else f"建议投往【{cc} 低成本引流计划 · ABO · 上限 ${site['secondary_geo_cap_usd']:g}/天】；{schedule_tip}"
        ),
    }

    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO creatives_vault (
            global_cr_id, site_id, created_by_user_id, store_cr_code, parent_seed_cr_id,
            target_country, media_type, post_format, file_path, file_md5, image_phash, color_signature_json,
            primary_text, headline_text, description_text, page_name_used,
            hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value, store_remark,
            visual_motif, featured_skus_json, trust_badges_json, rubric_version_used,
            ai_pre_score, is_exploration_bypass, ai_audit_json,
            cohort_mode, concept_id, l1_product_line, l1_offer_structure, l1_target_tier,
            l2b_product_display, l2b_scene_setting, l2b_layout_type, l2b_selling_points_json, source_clone_order_id,
            lifecycle_state, created_at
        ) VALUES (
            ?, ?, ?, NULL, ?,
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, 0, ?,
            'standard_abo', ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?
        )
        """,
        (
            draft_id,
            site_id,
            user_id,
            parent_seed_id,
            cc,
            media_type or "STATIC_IMAGE",
            post_format or "LINK_CARD",
            str(saved_path.relative_to(settings.root_dir)),
            md5_hex,
            phash_hex,
            json.dumps(color_sig),
            primary_text,
            headline_text,
            description_text,
            page_name_used,
            prefilled_package["hook_tag"],
            prefilled_package["format_tag"],
            prefilled_package["selling_point_tag"],
            prefilled_package["lang_tag"],
            prefilled_package["landing_type"],
            prefilled_package["landing_value"],
            prefilled_package["remark"],
            motif,
            json.dumps(detected_skus, ensure_ascii=False),
            json.dumps(["COA", "COLD_STORAGE", "SECURE_PAY"], ensure_ascii=False),
            rubric_ver,
            soft_score,
            json.dumps(audit_bundle, ensure_ascii=False),
            three_layer["concept_id"],
            three_layer["l1_product_line"],
            three_layer["l1_offer_structure"],
            three_layer["l1_target_tier"],
            three_layer["l2b_product_display"],
            three_layer["l2b_scene_setting"],
            three_layer["l2b_layout_type"],
            json.dumps(three_layer["l2b_selling_points"], ensure_ascii=False),
            source_clone_order_id.strip() if source_clone_order_id else None,
            lifecycle,
            now,
        ),
    )
    con.commit()

    return {
        "draft_cr_id": draft_id,
        "lab_analysis_id": clean_lab_id,
        "site_id": site_id,
        "buyer_code": buyer_code,
        "target_country": cc,
        "verdict": verdict,
        "gate_summary": gate_summary,
        "can_issue_link": can_issue_link,
        "can_explore_bypass": can_explore_bypass,
        "remaining_explore_quota": remaining_explore,
        "hard_gate_violations": hard_violations,
        "soft_penalties": soft_penalties,
        "detected_features": detected_features,
        "three_layer_features": three_layer,
        "soft_score": soft_score,
        "phase_info": phase_info,
        "prefilled_link_package": prefilled_package,
        "link_options": link_options,
        "optimized_copy": optimized_copy,
        "schedule_tip_cn": schedule_tip,
        "strategy_advice": audit_bundle["target_bucket_advice"],
        "file_md5": md5_hex,
        "image_phash": phash_hex,
    }


def confirm_and_issue_store_link(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    draft_cr_id: str,
    user_id: str,
    overrides: dict[str, Any] | None = None,
    use_exploration_bypass: bool = False,
) -> dict[str, Any]:
    """Buyer confirms prefilled link options -> call Store API (Iron Law #2) -> return tracking URL, standard ad name & 04:00 PT schedule tip."""
    reg = DynamicRegistry(con)
    row = con.execute("SELECT * FROM creatives_vault WHERE global_cr_id = ?", (draft_cr_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到待生成链接的素材记录: {draft_cr_id}")
    cv = dict(row)
    clock_info = get_dual_clock_status()
    schedule_tip = f"建议在 Meta 广告组把启动时间排期为美西 {clock_info['recommended_schedule_pt']}（{clock_info['recommended_schedule_bjt']}），精准承接美东早高峰。"

    if cv.get("store_cr_code") and cv.get("tracking_url"):
        return {
            "ok": True,
            "idempotent_replay": True,
            "global_cr_id": cv["global_cr_id"],
            "store_cr_code": cv["store_cr_code"],
            "tracking_url": cv["tracking_url"],
            "standard_ad_name": cv.get("suggested_ad_name"),
            "schedule_tip_cn": schedule_tip,
        }

    if cv["lifecycle_state"] == "HARD_BLOCKED":
        raise PermissionError("违规必改项未通过（HARD_GATE_BLOCK），严禁调用独立站接口签发追踪链接！")

    audit = json.loads(cv.get("ai_audit_json") or "{}")
    if audit.get("verdict") == "SOFT_GATE_HOLD":
        if not use_exploration_bypass:
            raise PermissionError("当前效果建议分未达标，请先优化素材文案，或勾选消耗 1 个【新创意试错名额】放行。")
        u = con.execute("SELECT weekly_explore_quota, weekly_explore_used FROM users_and_buyers WHERE user_id = ?", (user_id,)).fetchone()
        if not u or int(u["weekly_explore_used"] or 0) >= int(u["weekly_explore_quota"] or 0):
            raise PermissionError("本周新创意试错名额已用完，请按建议优化文案后再申领链接。")
        con.execute(
            "UPDATE users_and_buyers SET weekly_explore_used = weekly_explore_used + 1 WHERE user_id = ?",
            (user_id,),
        )

    ov = overrides or {}
    linked_lab_id = str(ov.get("lab_analysis_id") or audit.get("lab_analysis_id") or "").strip() or None
    hook_tag = str(ov.get("hook_tag") or cv["hook_tag"])
    format_tag = str(ov.get("format_tag") or cv["format_tag"])
    selling_point_tag = str(ov.get("selling_point_tag") or cv["selling_point_tag"])
    lang_tag = str(ov.get("lang_tag") or cv["lang_tag"])
    landing_type = str(ov.get("landing_type") or cv["landing_type"]).upper()
    landing_value = str(ov.get("landing_value") or cv["landing_value"]).strip()
    remark = str(ov.get("remark") or cv.get("store_remark") or "")

    dup = con.execute(
        """
        SELECT global_cr_id, store_cr_code, tracking_url, suggested_ad_name
        FROM creatives_vault
        WHERE site_id = ? AND file_md5 = ? AND landing_type = ? AND landing_value = ?
          AND lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED')
          AND store_cr_code IS NOT NULL
        LIMIT 1
        """,
        (cv["site_id"], cv["file_md5"], landing_type, landing_value),
    ).fetchone()
    if dup:
        con.execute("DELETE FROM creatives_vault WHERE global_cr_id = ?", (draft_cr_id,))
        if linked_lab_id:
            con.execute(
                "UPDATE creative_lab_analyses SET spawned_global_cr_id = ? WHERE analysis_id = ?",
                (dup["global_cr_id"], linked_lab_id),
            )
        con.commit()
        return {
            "ok": True,
            "idempotent_replay": True,
            "global_cr_id": dup["global_cr_id"],
            "store_cr_code": dup["store_cr_code"],
            "tracking_url": dup["tracking_url"],
            "standard_ad_name": dup["suggested_ad_name"],
            "spawned_from_lab_analysis_id": linked_lab_id,
            "schedule_tip_cn": schedule_tip,
        }

    u_row = con.execute("SELECT buyer_code FROM users_and_buyers WHERE user_id = ?", (user_id,)).fetchone()
    buyer_code = u_row["buyer_code"] if u_row else "BY"

    abs_file = settings.root_dir / cv["file_path"]
    b64_img = base64.b64encode(abs_file.read_bytes()).decode("ascii") if abs_file.exists() else ""
    idem_key = f"{cv['site_id']}_{cv['file_md5']}_{landing_type.lower()}_{landing_value.lower()}"

    store_client = StoreLinkAPIClient(settings, con)
    issued = store_client.register_creative_link(
        cv["site_id"],
        {
            "idempotency_key": idem_key,
            "site_id": cv["site_id"],
            "buyer_code": buyer_code,
            "media_kind": "VIDEO" if cv["media_type"] == "VIDEO" else ("CAROUSEL" if cv["media_type"] == "CAROUSEL" else "IMAGE"),
            "assets": [{"filename": abs_file.name, "content_base64": b64_img}],
            "hook_tag": hook_tag,
            "format_tag": format_tag,
            "selling_point_tag": selling_point_tag,
            "lang_tag": lang_tag,
            "landing_type": landing_type,
            "landing_value": landing_value,
            "remark": remark,
        },
    )

    cr_code = issued["cr_code"].upper()
    global_cr_id = f"{cv['site_id']}_{cr_code}"
    std_ad_name = build_standard_ad_name(
        reg,
        buyer_code=buyer_code,
        country_code=cv["target_country"],
        bucket="ABO",
        cr_code=cr_code,
        post_format=cv["post_format"],
    )

    con.execute(
        """
        UPDATE creatives_vault
        SET global_cr_id = ?,
            store_cr_code = ?,
            idempotency_key = ?,
            hook_tag = ?,
            format_tag = ?,
            selling_point_tag = ?,
            lang_tag = ?,
            landing_type = ?,
            landing_value = ?,
            store_remark = ?,
            suggested_ad_name = ?,
            tracking_url = ?,
            is_exploration_bypass = ?,
            lifecycle_state = 'LINK_ISSUED'
        WHERE global_cr_id = ?
        """,
        (
            global_cr_id,
            cr_code,
            idem_key,
            hook_tag,
            format_tag,
            selling_point_tag,
            lang_tag,
            landing_type,
            landing_value,
            remark,
            std_ad_name,
            issued["tracking_url"],
            1 if use_exploration_bypass else 0,
            draft_cr_id,
        ),
    )
    if cv.get("source_clone_order_id"):
        con.execute(
            """
            UPDATE cross_site_clone_workorders
            SET status = 'SUBMITTED_ABO', submitted_cr_id = ?, updated_at_gmt = ?
            WHERE workorder_id = ?
            """,
            (global_cr_id, utc_now_iso(), cv["source_clone_order_id"]),
        )
    if linked_lab_id:
        con.execute(
            "UPDATE creative_lab_analyses SET spawned_global_cr_id = ? WHERE analysis_id = ?",
            (global_cr_id, linked_lab_id),
        )
    con.commit()

    return {
        "ok": True,
        "idempotent_replay": bool(issued.get("idempotent_replay")),
        "issuer_mode": issued.get("issuer_mode"),
        "global_cr_id": global_cr_id,
        "store_cr_code": cr_code,
        "tracking_url": issued["tracking_url"],
        "standard_ad_name": std_ad_name,
        "spawned_from_lab_analysis_id": linked_lab_id,
        "used_exploration_bypass": bool(use_exploration_bypass),
        "schedule_tip_cn": schedule_tip,
    }
