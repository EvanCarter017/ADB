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
    compute_image_color_signature,
    infer_l1_and_l2b_features,
)
from ..engines.rubric_calibrator import get_enforcement_phase_status
from ..integrations.store_link_api import (
    StoreBridgeError,
    StoreLinkAPIClient,
    compress_image_to_base64_thumb,
    validate_lp_ver,
)
from ..settings import AppSettings
from ..utils.image_hash import (
    compute_anti_lazy_hashes,
    compute_bytes_md5_and_phash,
    extract_embedded_text,
    validate_raster_image_upload,
)
from ..utils.tz_clock import get_dual_clock_status
from .compliance_scanner import (
    PCT_OFF_RE,
    SKU_TOKEN_RE,
    scan_deterministic_compliance_and_duplicates,
)
from .llm_router import LLMRouter
from .visual_exclusivity_lock import (
    ANTI_COLLISION_BLOCK_MESSAGE_CN,
    check_upload_anti_collision_gate,
    infer_skin_tags_from_hints,
)

DIRECT_BUY_RE = re.compile(r"\b(shop|buy|order|restock|checkout|pricing on our website|in stock|ready to ship)\b", re.I)

COMPLETE_META_POST_FORMATS = {
    "SINGLE_IMAGE_VIDEO",
    "CAROUSEL",
    "FLEXIBLE",
    "EXISTING_POST",
    "LINK_CARD",
}

META_FORMAT_LABELS_CN = {
    "SINGLE_IMAGE_VIDEO": "单图片或视频 (Single image or video)",
    "CAROUSEL": "轮播 (Carousel)",
    "FLEXIBLE": "灵活 (Flexible)",
    "EXISTING_POST": "使用现有帖子 (Use existing post · 锁 Post ID)",
    "LINK_CARD": "单图片或视频 (Single image or video)",
    "PHOTO_POST": "单图片或视频 (Single image or video)",
}

META_CTA_LABELS_CN = {
    "SHOP_NOW": "去逛逛 (Shop Now)",
    "LEARN_MORE": "了解更多 (Learn More)",
    "ORDER_NOW": "立即下单 (Order Now)",
}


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
    fmt_upper = str(post_format or "SINGLE_IMAGE_VIDEO").strip().upper()
    fmt_map = {
        "SINGLE_IMAGE_VIDEO": "SingleMedia",
        "CAROUSEL": "Carousel",
        "FLEXIBLE": "Flexible",
        "EXISTING_POST": "PostID",
        "LINK_CARD": "LinkCard",
        "PHOTO_POST": "PhotoPost",
    }
    fmt_clean = fmt_map.get(fmt_upper, "SingleMedia")
    day_tag = mmdd or datetime.now(timezone.utc).strftime("%m%d")
    return tpl.format(
        buyer_code=(buyer_code or "BY").upper(),
        country=(country_code or "US").upper(),
        bucket=(bucket or "ABO").upper(),
        cr_code=(cr_code or "C0001").upper(),
        post_format=fmt_clean,
        mmdd=day_tag,
    )


def build_meta_ads_setup_card(
    site: dict[str, Any],
    *,
    target_country: str = "US",
    post_format: str = "SINGLE_IMAGE_VIDEO",
    per_abo_budget_usd: float = 25.0,
    clock_info: dict[str, Any] | None = None,
    page_name_used: str = "",
    tracking_url: str = "",
    primary_text: str = "",
    headline_text: str = "",
    description_text: str = "",
    call_to_action: str = "SHOP_NOW",
) -> dict[str, Any]:
    """Build 1:1 Meta Ads Manager (`广告管理工具`) 3-layer Chinese setup instructions from live site rules."""
    clk = clock_info or get_dual_clock_status()
    cc = (target_country or "US").strip().upper()
    country_label = "美国 (United States)" if cc == "US" else ("波多黎各 (Puerto Rico)" if cc == "PR" else cc)
    has_cloak = bool(site.get("has_cloak_enabled", 1))
    age_range = str(site.get("default_age_range") or "30-65+").strip() or "30-65+"
    raw_devs = site.get("allowed_devices") or ["mobile"]
    raw_pubs = site.get("allowed_publishers") or ["facebook", "instagram"]

    dev_map = {"mobile": "移动设备", "desktop": "桌面设备"}
    pub_map = {
        "facebook": "Facebook",
        "instagram": "Instagram",
        "audience_network": "Audience Network",
        "messenger": "Messenger",
    }
    dev_labels = [dev_map.get(str(d).lower(), str(d)) for d in raw_devs] or ["移动设备"]
    pub_labels = [pub_map.get(str(p).lower(), str(p)) for p in raw_pubs] or ["Facebook", "Instagram"]
    excluded_pubs = [
        lbl for key, lbl in (("audience_network", "Audience Network"), ("messenger", "Messenger"), ("desktop_pub", ""))
        if lbl and key not in {str(p).lower() for p in raw_pubs}
    ]
    dev_desc = (
        "设备仅勾「移动设备」（取消桌面设备）"
        if [str(d).lower() for d in raw_devs] == ["mobile"]
        else f"设备勾选「{' + '.join(dev_labels)}」"
    )
    pub_desc = f"平台只勾「{' + '.join(pub_labels)}」" + (
        f"（取消 {' 与 '.join(excluded_pubs)}）" if excluded_pubs else ""
    )
    placement_text = (
        f"切「手动版位」→ {dev_desc} + {pub_desc}"
        if has_cloak
        else f"版位：{dev_desc} · {pub_desc}"
    )

    fmt_upper = str(post_format or "SINGLE_IMAGE_VIDEO").strip().upper()
    ad_setup_label = "使用现有帖子 (Use existing post)" if fmt_upper == "EXISTING_POST" else "创建广告 (Create ad)"
    format_label = META_FORMAT_LABELS_CN.get(fmt_upper, "单图片或视频 (Single image or video)")
    cta_key = str(call_to_action or "SHOP_NOW").strip().upper()
    cta_label = META_CTA_LABELS_CN.get(cta_key, cta_key if "逛逛" in cta_key else "去逛逛 (Shop Now)")
    sched_pt = clk.get("recommended_schedule_pt") or "04:00"
    sched_bjt = clk.get("recommended_schedule_bjt") or "北京 20:00"

    return {
        "site_id": site.get("site_id") or "",
        "has_cloak_enabled": has_cloak,
        "allowed_devices": list(raw_devs),
        "allowed_publishers": list(raw_pubs),
        "default_age_range": age_range,
        "post_format": fmt_upper,
        "call_to_action": cta_label,
        "layer1_campaign": {
            "title_cn": "第一层【广告系列 Campaign】",
            "buying_type": "竞拍",
            "objective": "销量 (Sales) → 手动销量广告系列",
            "special_ad_categories": "留空（未声明类别）",
            "ab_test": "关 (Off)",
            "advantage_campaign_budget": "测新图选「关 (Off)」（1-1-1 一刀流：1 个系列 = 1 个广告组 = 1 条广告）",
        },
        "layer2_adset": {
            "title_cn": "第二层【广告组 Ad Set】",
            "conversion_location": "网站 (Website)",
            "performance_goal": "最大化转化量",
            "dataset_and_event": "本站绑定 Pixel + 转化事件「购物 (Purchase)」",
            "attribution_setting": "点击后 7 天内或浏览后 1 天内",
            "daily_budget_cn": f"${per_abo_budget_usd:g}/天",
            "schedule_cn": f"开始日期 美西(-8) {sched_pt}（{sched_bjt}）· 结束日期 不勾选（长期）",
            "audience_cn": f"地区 {country_label} · 点底部「切换到原始受众选项」锁年龄 {age_range} 宽放（细分定位留空）",
            "placements_cn": placement_text,
        },
        "layer3_ad": {
            "title_cn": "第三层【广告 Ad】",
            "identity_cn": page_name_used or f"{site.get('current_brand_name') or '本站'} 公共主页",
            "ad_setup_cn": ad_setup_label,
            "creative_source_cn": "手动上传 (Manual upload)",
            "format_cn": format_label,
            "multi_advertiser_ads_cn": "取消勾选「多广告主广告」",
            "website_url": tracking_url or "",
            "primary_text": primary_text or "",
            "headline_text": headline_text or "",
            "description_text": description_text or "",
            "call_to_action_cn": cta_label,
            "advantage_plus_creative_cn": "「进阶赋能型创意 (Advantage+ creative)」全部 AI 增强项手动关掉 (Off)（防 AI 扩图/改字篡改瓶贴触发拒登）",
            "url_parameters_cn": "留空（防重复拼接）",
        },
        "compact_checklist_cn": (
            f"购物 (Purchase) · 切换到原始受众选项 {age_range} 宽放 · {placement_text} · "
            f"取消勾选多广告主广告 · 行动号召 {cta_label} · 进阶赋能型创意 AI 增强全部关掉 (Off)"
        ),
    }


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
    l2b_scene_override: str | None = None,
    l2b_layout_override: str | None = None,
    camera_angle_tag: str | None = None,
    scene_carrier_tag: str | None = None,
    vial_arrangement_tag: str | None = None,
    cap_palette_tag: str | None = None,
    prescription_id: str | None = None,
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
    try:
        link_options = store_client.get_link_options(site_id)
    except StoreBridgeError as exc:
        link_options = store_client._default_mock_options(site)
        link_options["mode"] = "LIVE_BRIDGE_UNAVAILABLE"
        link_options["bridge_error_cn"] = str(exc)
    clock_info = get_dual_clock_status()

    anti_hashes = compute_anti_lazy_hashes(image_bytes)
    md5_hex = str(anti_hashes["md5"] or "")
    phash_hex = anti_hashes["image_phash"]
    flipped_phash_hex = anti_hashes["flipped_phash"]
    center_crop_dhash_hex = anti_hashes["center_crop_dhash"]
    embedded_txt = extract_embedded_text(image_bytes, filename)
    combined_text = "\n".join(filter(None, [primary_text, headline_text, description_text, embedded_txt]))
    color_sig = compute_image_color_signature(image_bytes)

    scan = scan_deterministic_compliance_and_duplicates(
        reg,
        site_id=site_id,
        combined_text=combined_text,
        page_name_used=page_name_used,
        md5_hex=md5_hex,
        phash_hex=phash_hex,
    )
    hard_violations: list[dict[str, str]] = list(scan["hard_violations"])
    soft_penalties: list[dict[str, str]] = list(scan["soft_penalties"])
    detected_skus: list[str] = list(scan["detected_skus"])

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
        cur_brand_lbl = str(site.get("current_brand_name") or "VialCove").strip()
        exclusive_brand_on = bool(int(site.get("enforce_exclusive_brand") or 0))
        clean_dom_word = str(site.get("active_clean_domain") or "").split(".", 1)[0].lower()
        brand_rule_line = (
            f"【独立蓝V专属品牌核验】：本站已开启独占蓝V模式，对客唯一合法品牌为 {cur_brand_lbl}（注意：域名 {site['active_clean_domain']} 仅给 Meta 审核看，切勿拿域名核对画面 Logo！）。"
            f"画面出现 {cur_brand_lbl} 合规；仅当画面明显印着其他非 {cur_brand_lbl} 的品牌名（如老共牌名或其他投手蓝V名）时，才报 BRAND_MISMATCH。\n"
            if exclusive_brand_on
            else f"【共牌期规则】：本站对客合法品牌为 {cur_brand_lbl}，而链接域名 {site['active_clean_domain']} 仅作为给 Meta 审核看的过审跳转域名！"
            f"图片瓶贴、包装盒、COA 报告或文案中出现 {cur_brand_lbl} / VialCove 完全合规，严禁报 BRAND_MISMATCH 或要求把品牌改成域名单词！\n"
        )
        prompt = (
            f"你是跨境多肽广告素材上新合规检查与转化优化助手（全程大白话，严禁出现股市炒股词）。\n"
            f"目标市场: {cc} (语言: {c_rule['default_lang_tag']}) | 站点ID: {site_id} | 对客展示品牌: {cur_brand_lbl} | Meta过审域名: {site['active_clean_domain']}\n"
            f"{brand_rule_line}"
            f"【硬红线范围】：画面出现真实针头/注射器/胰岛素笔、裸露身材对比/软尺量腰、直白减肥治病医疗词或受控处方药全称时写入 hard_gate_violations。\n"
            f"版式: {post_format} | 主文案: {primary_text} | 标题: {headline_text} | 副标题: {description_text} | 主页: {page_name_used}\n"
            f"合法生链选项字典: {json.dumps(link_options, ensure_ascii=False)}\n"
            "输出 JSON: {\"hard_gate_violations\": [{\"code\":..., \"match\":..., \"reason\":...}], "
            "\"detected_features\": [\"FORMAT_LINK_CARD\", ...], \"visual_motif\": \"KIT_10VIAL\", "
            "\"visual_skin\": {\"camera_angle_tag\": \"EYE_LEVEL_FLAT|TOP_DOWN_45|OVERHEAD_90|MACRO_CLOSEUP|UNBOXING_POV|LAB_WORKFLOW_SHOT\", "
            "\"scene_carrier_tag\": \"BLISTER_TRAY|THERMAL_COOLER_ICE|LAB_TUBE_RACK|DARK_BENCH_COA|CLEAN_BOX_LINEUP|ACRYLIC_RISER\", "
            "\"vial_arrangement_tag\": \"SINGLE_HERO|DUO_PAIR|TRIO_STAGGERED|FIVE_ROW|SIX_GRID|TEN_KIT_BOX\", "
            "\"cap_palette_tag\": \"BLUE_SILVER|RED_SILVER|MATTE_BLACK_SILVER|TEAL_WHITE|GOLD_DARK|PURPLE_SILVER\"}, "
            "\"prefilled_link_package\": {\"hook_tag\":..., \"format_tag\":..., \"selling_point_tag\":..., \"lang_tag\":..., \"landing_type\":..., \"landing_value\":..., \"remark\":...}, "
            "\"optimized_copy\": {\"primary_text\":..., \"headline_text\":..., \"description_text\":...}}"
        )
        ai_resp = router.generate_json(prompt, image_bytes=image_bytes, reasoning_effort="low")
        if ai_resp and isinstance(ai_resp.get("hard_gate_violations"), list):
            for hv in ai_resp["hard_gate_violations"]:
                if isinstance(hv, dict) and hv.get("reason"):
                    v_code = str(hv.get("code") or "VISION_HARD_GATE").strip().upper()
                    v_match = str(hv.get("match") or "画面高危特征")
                    v_reason = str(hv["reason"])
                    blob_v = f"{v_code} {v_match} {v_reason}".lower()
                    is_brand_issue = "brand" in v_code.lower() or "mismatch" in v_code.lower() or ("品牌" in v_reason and "logo" in blob_v)
                    if is_brand_issue:
                        if clean_dom_word and len(clean_dom_word) >= 4 and clean_dom_word in v_reason.lower() and clean_dom_word != cur_brand_lbl.lower():
                            continue
                        if (not exclusive_brand_on) or (cur_brand_lbl and cur_brand_lbl.lower() in v_match.lower()):
                            continue
                    hard_violations.append(
                        {
                            "code": v_code,
                            "match": v_match,
                            "reason": v_reason,
                        }
                    )

    ai_skin = (ai_resp or {}).get("visual_skin") if isinstance((ai_resp or {}).get("visual_skin"), dict) else {}
    skin_tags = infer_skin_tags_from_hints(
        text_blob=combined_text,
        visual_motif=str((ai_resp or {}).get("visual_motif") or ""),
        color_sig=color_sig,
        overrides={
            "camera_angle_tag": camera_angle_tag or ai_skin.get("camera_angle_tag"),
            "scene_carrier_tag": scene_carrier_tag or ai_skin.get("scene_carrier_tag"),
            "vial_arrangement_tag": vial_arrangement_tag or ai_skin.get("vial_arrangement_tag"),
            "cap_palette_tag": cap_palette_tag or ai_skin.get("cap_palette_tag"),
        },
    )
    anti_col = check_upload_anti_collision_gate(
        con,
        site_id=site_id,
        anti_hashes=anti_hashes,
        skin_tags=skin_tags,
        cross_site_max_sim=reg.get_float("phash_cross_site_max_sim", 0.80),
    )
    existing_codes_set = {v.get("code") for v in hard_violations}
    for hb in anti_col["hard_blocks"]:
        if "CROSS_SITE_PHASH_COLLISION" in existing_codes_set:
            for hv_old in hard_violations:
                if hv_old.get("code") == "CROSS_SITE_PHASH_COLLISION":
                    hv_old["reason"] = ANTI_COLLISION_BLOCK_MESSAGE_CN
        else:
            hard_violations.append(hb)
    for sw in anti_col["soft_warnings"]:
        soft_penalties.append(sw)

    # ---- Effect Optimization Score ----
    detected_features: list[str] = []
    fmt_norm = str(post_format or "SINGLE_IMAGE_VIDEO").strip().upper()
    if fmt_norm in COMPLETE_META_POST_FORMATS and headline_text.strip():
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
        def_ltype = "CATEGORY"
        def_lval = "bestselling" if "bestselling" in [str(x).lower() for x in valid_cats] else valid_cats[0]

    sku_tag_str = "_".join(detected_skus[:3]) if detected_skus else "MultiKit"
    chosen_ltype = "PRODUCT" if (ai_pkg.get("landing_type") == "PRODUCT" and ai_pkg.get("landing_value") in valid_prods) else def_ltype
    chosen_lval = ai_pkg.get("landing_value") if (ai_pkg.get("landing_value") in valid_cats + valid_prods) else def_lval
    prefill_lp_url = ""
    raw_lp_list = link_options.get("landing_pages") or []
    if raw_lp_list:
        exact_hit = next(
            (
                lp.get("url")
                for lp in raw_lp_list
                if str(lp.get("type") or "").upper() == chosen_ltype and str(lp.get("value") or "").lower() == str(chosen_lval).lower()
            ),
            None,
        )
        default_lp = link_options.get("default_landing_url") if chosen_ltype == "CATEGORY" else None
        type_hit = next((lp.get("url") for lp in raw_lp_list if str(lp.get("type") or "").upper() == chosen_ltype), None)
        prefill_lp_url = str(exact_hit or default_lp or type_hit or raw_lp_list[0].get("url") or "").strip()

    prefilled_package = {
        "media_kind": "VIDEO" if media_type == "VIDEO" else ("CAROUSEL" if media_type == "CAROUSEL" else "IMAGE"),
        "hook_tag": _pick(ai_pkg.get("hook_tag"), valid_hooks, valid_hooks.index(default_hook) if default_hook in valid_hooks else 0),
        "format_tag": _pick(ai_pkg.get("format_tag"), valid_formats, valid_formats.index(default_fmt) if default_fmt in valid_formats else 0),
        "selling_point_tag": _pick(ai_pkg.get("selling_point_tag"), valid_sells, valid_sells.index(default_sell) if default_sell in valid_sells else 0),
        "lang_tag": _pick(ai_pkg.get("lang_tag"), valid_langs, valid_langs.index(default_lang) if default_lang in valid_langs else 0),
        "landing_type": chosen_ltype,
        "landing_value": chosen_lval,
        "landing_url": prefill_lp_url,
        "remark": str(ai_pkg.get("remark") or f"{motif}_{sku_tag_str}_{post_format}")[:80],
    }

    # ---- L1 + L2B 3-Layer Structured Feature Extraction & Unconditional Peer Anti-Theft Gate ----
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

    phase = phase_info["phase"]
    pass_line = float(phase_info["dynamic_pass_score"])

    has_copy_input = bool(primary_text.strip() or headline_text.strip())
    if hard_violations:
        verdict = "HARD_GATE_BLOCK"
        can_issue_link = False
        can_explore_bypass = False
        has_anti_col_msg = any(ANTI_COLLISION_BLOCK_MESSAGE_CN in str(v.get("reason") or "") for v in hard_violations)
        gate_summary = (
            ANTI_COLLISION_BLOCK_MESSAGE_CN
            if has_anti_col_msg
            else f"违规必改项拦截（共 {len(hard_violations)} 项封号/撞图红线）：新创意试错名额不可绕过，请修改后再生成投放链接。"
        )
    elif not has_copy_input:
        verdict = "PASS_ADVISORY"
        can_issue_link = True
        can_explore_bypass = False
        gate_summary = "图片/封面防撞图与画面红线检查通过（未附带广告文案），可直接签发独立站专属追踪链接。"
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
    lifecycle = "HARD_BLOCKED" if hard_violations else "DRAFT"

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
    per_set_budget = float(
        c_rule["single_test_abo_usd"]
        if c_rule["market_tier"] == "TIER_1_PRIMARY"
        else site["secondary_geo_cap_usd"]
    )
    meta_setup_card = build_meta_ads_setup_card(
        site,
        target_country=cc,
        post_format=post_format or "SINGLE_IMAGE_VIDEO",
        per_abo_budget_usd=per_set_budget,
        clock_info=clock_info,
        page_name_used=page_name_used,
        primary_text=primary_text,
        headline_text=headline_text,
        description_text=description_text,
    )
    clean_rx_id = str(prescription_id or "").strip() or None
    audit_bundle = {
        "verdict": verdict,
        "lab_analysis_id": clean_lab_id,
        "prescription_id": clean_rx_id,
        "visual_skin": skin_tags,
        "link_options_mode": link_options.get("mode"),
        "default_landing_url": link_options.get("default_landing_url") or prefill_lp_url,
        "hard_gate_violations": hard_violations,
        "soft_penalties": soft_penalties,
        "detected_features": detected_features,
        "soft_score": soft_score,
        "phase": phase,
        "dynamic_pass_score": pass_line,
        "optimized_copy": optimized_copy,
        "schedule_tip_cn": schedule_tip,
        "meta_ads_setup_card": meta_setup_card,
        "target_bucket_advice": (
            f"建议新建 1-1-1 独立【销量】测款系列（赋能型广告系列预算=关 Off · 单组 ${c_rule['single_test_abo_usd']:g}/天）；{schedule_tip}"
            if c_rule["market_tier"] == "TIER_1_PRIMARY"
            else f"建议投往【{cc} 低成本引流系列 · 赋能型广告系列预算=关 Off · 上限 ${site['secondary_geo_cap_usd']:g}/天】；{schedule_tip}"
        ),
    }

    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO creatives_vault (
            global_cr_id, site_id, created_by_user_id, store_cr_code, parent_seed_cr_id,
            target_country, media_type, post_format, file_path, file_md5, image_phash,
            flipped_phash, center_crop_dhash,
            camera_angle_tag, scene_carrier_tag, vial_arrangement_tag, cap_palette_tag,
            color_signature_json,
            primary_text, headline_text, description_text, page_name_used,
            hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value, store_remark,
            visual_motif, featured_skus_json, trust_badges_json, rubric_version_used,
            ai_pre_score, is_exploration_bypass, ai_audit_json,
            cohort_mode, concept_id, l1_product_line, l1_offer_structure, l1_target_tier,
            l2b_product_display, l2b_scene_setting, l2b_layout_type, l2b_selling_points_json,
            lifecycle_state, created_at
        ) VALUES (
            ?, ?, ?, NULL, NULL,
            ?, ?, ?, ?, ?, ?,
            ?, ?,
            ?, ?, ?, ?,
            ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, 0, ?,
            'standard_abo', ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?
        )
        """,
        (
            draft_id,
            site_id,
            user_id,
            cc,
            media_type or "STATIC_IMAGE",
            post_format or "SINGLE_IMAGE_VIDEO",
            str(saved_path.relative_to(settings.root_dir)),
            md5_hex,
            phash_hex,
            flipped_phash_hex,
            center_crop_dhash_hex,
            skin_tags["camera_angle_tag"],
            skin_tags["scene_carrier_tag"],
            skin_tags["vial_arrangement_tag"],
            skin_tags["cap_palette_tag"],
            json.dumps(color_sig),
            primary_text.strip() or f"(独立站生链素材 · {Path(filename or 'creative').name})",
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
            lifecycle,
            now,
        ),
    )
    con.commit()

    return {
        "draft_cr_id": draft_id,
        "lab_analysis_id": clean_lab_id,
        "prescription_id": clean_rx_id,
        "visual_skin": skin_tags,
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
        "meta_ads_setup_card": meta_setup_card,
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
    site_info = reg.get_site(cv["site_id"]) or {"site_id": cv["site_id"]}
    c_rule = reg.get_country_rule(cv.get("target_country") or "US")
    per_set_usd = float(
        c_rule["single_test_abo_usd"]
        if c_rule.get("market_tier") == "TIER_1_PRIMARY"
        else (site_info.get("secondary_geo_cap_usd") or 25.0)
    )
    clock_info = get_dual_clock_status()
    schedule_tip = f"建议在 Meta 广告组把启动时间排期为美西 {clock_info['recommended_schedule_pt']}（{clock_info['recommended_schedule_bjt']}），精准承接美东早高峰。"
    ov = overrides or {}
    cta_choice = str(ov.get("call_to_action") or "SHOP_NOW")

    if cv.get("store_cr_code") and cv.get("tracking_url"):
        setup_card = build_meta_ads_setup_card(
            site_info,
            target_country=cv.get("target_country") or "US",
            post_format=cv.get("post_format") or "SINGLE_IMAGE_VIDEO",
            per_abo_budget_usd=per_set_usd,
            clock_info=clock_info,
            page_name_used=cv.get("page_name_used") or "",
            tracking_url=cv["tracking_url"],
            primary_text=cv.get("primary_text") or "",
            headline_text=cv.get("headline_text") or "",
            description_text=cv.get("description_text") or "",
            call_to_action=cta_choice,
        )
        return {
            "ok": True,
            "idempotent_replay": True,
            "global_cr_id": cv["global_cr_id"],
            "store_cr_code": cv["store_cr_code"],
            "tracking_url": cv["tracking_url"],
            "standard_ad_name": cv.get("suggested_ad_name"),
            "primary_text": cv.get("primary_text") or "",
            "headline_text": cv.get("headline_text") or "",
            "description_text": cv.get("description_text") or "",
            "post_format": cv.get("post_format") or "SINGLE_IMAGE_VIDEO",
            "call_to_action": setup_card["call_to_action"],
            "meta_ads_setup_card": setup_card,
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

    linked_lab_id = str(ov.get("lab_analysis_id") or audit.get("lab_analysis_id") or "").strip() or None
    hook_tag = str(ov.get("hook_tag") or cv["hook_tag"])
    format_tag = str(ov.get("format_tag") or cv["format_tag"])
    selling_point_tag = str(ov.get("selling_point_tag") or cv["selling_point_tag"])
    lang_tag = str(ov.get("lang_tag") or cv["lang_tag"])
    landing_type = str(ov.get("landing_type") or cv["landing_type"]).upper()
    landing_value = str(ov.get("landing_value") or cv["landing_value"]).strip()
    landing_url = str(ov.get("landing_url") or "").strip() or None
    if landing_url:
        if "/product/" in landing_url:
            landing_type = "PRODUCT"
            landing_value = landing_url.split("/product/", 1)[1].split("?", 1)[0].strip("/") or landing_value
        elif "/product-category/" in landing_url:
            landing_type = "CATEGORY"
            landing_value = landing_url.split("/product-category/", 1)[1].split("?", 1)[0].strip("/") or landing_value
        elif "vc_catalog_category=" in landing_url:
            landing_type = "CATEGORY"
            landing_value = landing_url.split("vc_catalog_category=", 1)[1].split("&", 1)[0].strip() or landing_value
        elif landing_url.rstrip("/").count("/") <= 2 and "?" not in landing_url:
            landing_type = "HOME"
            landing_value = ""
    elif audit.get("link_options_mode") == "LIVE_STORE_API" and not ov.get("landing_type") and not ov.get("landing_value"):
        landing_url = str(audit.get("default_landing_url") or "").strip() or None
    lp_ver = validate_lp_ver(ov.get("lp_ver") if ov.get("lp_ver") is not None else (cv.get("lp_ver") or ""))
    remark = str(ov.get("remark") if ov.get("remark") is not None else (ov.get("note") if ov.get("note") is not None else (cv.get("store_remark") or "")))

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
        con.execute(
            """
            DELETE FROM creatives_vault
            WHERE (global_cr_id = ?)
               OR (site_id = ? AND created_by_user_id = ? AND file_md5 = ? AND store_cr_code IS NULL AND lifecycle_state = 'DRAFT' AND global_cr_id <> ?)
            """,
            (draft_cr_id, cv["site_id"], user_id, cv["file_md5"], dup["global_cr_id"]),
        )
        if linked_lab_id:
            con.execute(
                "UPDATE creative_lab_analyses SET spawned_global_cr_id = ? WHERE analysis_id = ?",
                (dup["global_cr_id"], linked_lab_id),
            )
        con.commit()
        setup_card = build_meta_ads_setup_card(
            site_info,
            target_country=cv.get("target_country") or "US",
            post_format=cv.get("post_format") or "SINGLE_IMAGE_VIDEO",
            per_abo_budget_usd=per_set_usd,
            clock_info=clock_info,
            page_name_used=cv.get("page_name_used") or "",
            tracking_url=dup["tracking_url"],
            primary_text=cv.get("primary_text") or "",
            headline_text=cv.get("headline_text") or "",
            description_text=cv.get("description_text") or "",
            call_to_action=cta_choice,
        )
        return {
            "ok": True,
            "idempotent_replay": True,
            "global_cr_id": dup["global_cr_id"],
            "store_cr_code": dup["store_cr_code"],
            "tracking_url": dup["tracking_url"],
            "standard_ad_name": dup["suggested_ad_name"],
            "primary_text": cv.get("primary_text") or "",
            "headline_text": cv.get("headline_text") or "",
            "description_text": cv.get("description_text") or "",
            "post_format": cv.get("post_format") or "SINGLE_IMAGE_VIDEO",
            "call_to_action": setup_card["call_to_action"],
            "meta_ads_setup_card": setup_card,
            "spawned_from_lab_analysis_id": linked_lab_id,
            "schedule_tip_cn": schedule_tip,
        }

    u_row = con.execute("SELECT buyer_code FROM users_and_buyers WHERE user_id = ?", (user_id,)).fetchone()
    buyer_code = u_row["buyer_code"] if u_row else "BY"

    abs_file = settings.root_dir / cv["file_path"]
    raw_img_bytes = abs_file.read_bytes() if abs_file.exists() else b""
    b64_thumb = compress_image_to_base64_thumb(raw_img_bytes) if raw_img_bytes else ""
    img_fname = f"{Path(cv['file_path']).stem or 'creative'}.jpg"
    idem_suffix = f"_{lp_ver.lower()}" if lp_ver else ""
    idem_key = f"{cv['site_id']}_{cv['file_md5']}_{landing_type.lower()}_{landing_value.lower()}{idem_suffix}"

    store_client = StoreLinkAPIClient(settings, con)
    issued = store_client.register_creative_link(
        cv["site_id"],
        {
            "idempotency_key": idem_key,
            "site_id": cv["site_id"],
            "buyer_code": buyer_code,
            "media_kind": "VIDEO" if cv["media_type"] == "VIDEO" else ("CAROUSEL" if cv["media_type"] == "CAROUSEL" else "IMAGE"),
            "image_base64": b64_thumb,
            "image_filename": img_fname,
            "want_code": str(ov.get("want_code") or "").strip(),
            "from_ad_id": str(ov.get("from_ad_id") or "").strip(),
            "attrs": {
                "hook": hook_tag,
                "fmt": format_tag,
                "angle": selling_point_tag,
                "lang": lang_tag,
            },
            "hook_tag": hook_tag,
            "format_tag": format_tag,
            "selling_point_tag": selling_point_tag,
            "lang_tag": lang_tag,
            "landing_type": landing_type,
            "landing_value": landing_value,
            "landing_url": landing_url,
            "lp_ver": lp_ver,
            "note": remark,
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

    existing_code_row = con.execute(
        """
        SELECT global_cr_id FROM creatives_vault
        WHERE (global_cr_id = ? OR (site_id = ? AND store_cr_code = ?))
          AND global_cr_id <> ?
        LIMIT 1
        """,
        (global_cr_id, cv["site_id"], cr_code, draft_cr_id),
    ).fetchone()

    if existing_code_row:
        global_cr_id = str(existing_code_row["global_cr_id"])
        # Delete draft first so ux_cv_site_md5_landing unique index never collides during merge
        con.execute("DELETE FROM creatives_vault WHERE global_cr_id = ?", (draft_cr_id,))
        con.execute(
            """
            UPDATE creatives_vault
            SET created_by_user_id = COALESCE(created_by_user_id, ?),
                idempotency_key = ?,
                target_country = ?,
                media_type = ?,
                post_format = ?,
                file_path = ?,
                file_md5 = ?,
                image_phash = COALESCE(?, image_phash),
                flipped_phash = COALESCE(?, flipped_phash),
                center_crop_dhash = COALESCE(?, center_crop_dhash),
                camera_angle_tag = CASE WHEN ? IS NOT NULL AND ? != 'UNKNOWN' THEN ? ELSE camera_angle_tag END,
                scene_carrier_tag = CASE WHEN ? IS NOT NULL AND ? != 'UNKNOWN' THEN ? ELSE scene_carrier_tag END,
                vial_arrangement_tag = CASE WHEN ? IS NOT NULL AND ? != 'UNKNOWN' THEN ? ELSE vial_arrangement_tag END,
                cap_palette_tag = CASE WHEN ? IS NOT NULL AND ? != 'UNKNOWN' THEN ? ELSE cap_palette_tag END,
                primary_text = ?,
                headline_text = ?,
                description_text = ?,
                page_name_used = ?,
                hook_tag = ?,
                format_tag = ?,
                selling_point_tag = ?,
                lang_tag = ?,
                landing_type = ?,
                landing_value = ?,
                lp_ver = COALESCE(NULLIF(?, ''), lp_ver),
                thumb_url = COALESCE(NULLIF(?, ''), thumb_url),
                store_remark = ?,
                suggested_ad_name = ?,
                tracking_url = ?,
                visual_motif = COALESCE(?, visual_motif),
                ai_pre_score = COALESCE(?, ai_pre_score),
                ai_audit_json = COALESCE(?, ai_audit_json),
                concept_id = COALESCE(?, concept_id),
                l1_product_line = COALESCE(?, l1_product_line),
                l1_offer_structure = COALESCE(?, l1_offer_structure),
                l1_target_tier = COALESCE(?, l1_target_tier),
                l2b_product_display = COALESCE(?, l2b_product_display),
                l2b_scene_setting = COALESCE(?, l2b_scene_setting),
                l2b_layout_type = COALESCE(?, l2b_layout_type),
                l2b_selling_points_json = COALESCE(?, l2b_selling_points_json),
                color_signature_json = COALESCE(?, color_signature_json),
                is_exploration_bypass = ?,
                lifecycle_state = CASE WHEN lifecycle_state IN ('DRAFT', 'TESTING_ABO') THEN 'TESTING_ABO' ELSE lifecycle_state END
            WHERE global_cr_id = ?
            """,
            (
                user_id,
                idem_key,
                cv.get("target_country") or "US",
                cv.get("media_type") or "STATIC_IMAGE",
                cv.get("post_format") or "LINK_CARD",
                cv["file_path"],
                cv["file_md5"],
                cv.get("image_phash"),
                cv.get("flipped_phash"),
                cv.get("center_crop_dhash"),
                cv.get("camera_angle_tag"),
                cv.get("camera_angle_tag"),
                cv.get("camera_angle_tag"),
                cv.get("scene_carrier_tag"),
                cv.get("scene_carrier_tag"),
                cv.get("scene_carrier_tag"),
                cv.get("vial_arrangement_tag"),
                cv.get("vial_arrangement_tag"),
                cv.get("vial_arrangement_tag"),
                cv.get("cap_palette_tag"),
                cv.get("cap_palette_tag"),
                cv.get("cap_palette_tag"),
                cv.get("primary_text") or "",
                cv.get("headline_text") or "",
                cv.get("description_text") or "",
                cv.get("page_name_used") or "",
                hook_tag,
                format_tag,
                selling_point_tag,
                lang_tag,
                landing_type,
                landing_value,
                str(issued.get("lp_ver") or lp_ver or ""),
                str(issued.get("thumb_url") or ""),
                remark,
                std_ad_name,
                issued["tracking_url"],
                cv.get("visual_motif"),
                cv.get("ai_pre_score"),
                cv.get("ai_audit_json"),
                cv.get("concept_id"),
                cv.get("l1_product_line"),
                cv.get("l1_offer_structure"),
                cv.get("l1_target_tier"),
                cv.get("l2b_product_display"),
                cv.get("l2b_scene_setting"),
                cv.get("l2b_layout_type"),
                cv.get("l2b_selling_points_json"),
                cv.get("color_signature_json"),
                1 if use_exploration_bypass else 0,
                global_cr_id,
            ),
        )
    else:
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
                lp_ver = COALESCE(NULLIF(?, ''), lp_ver),
                thumb_url = COALESCE(NULLIF(?, ''), thumb_url),
                store_remark = ?,
                suggested_ad_name = ?,
                tracking_url = ?,
                is_exploration_bypass = ?,
                lifecycle_state = 'TESTING_ABO'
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
                str(issued.get("lp_ver") or lp_ver or ""),
                str(issued.get("thumb_url") or ""),
                remark,
                std_ad_name,
                issued["tracking_url"],
                1 if use_exploration_bypass else 0,
                draft_cr_id,
            ),
        )
    con.execute(
        """
        DELETE FROM creatives_vault
        WHERE site_id = ?
          AND created_by_user_id = ?
          AND file_md5 = ?
          AND store_cr_code IS NULL
          AND lifecycle_state = 'DRAFT'
          AND global_cr_id <> ?
        """,
        (cv["site_id"], user_id, cv["file_md5"], global_cr_id),
    )
    if linked_lab_id:
        con.execute(
            "UPDATE creative_lab_analyses SET spawned_global_cr_id = ? WHERE analysis_id = ?",
            (global_cr_id, linked_lab_id),
        )
    linked_rx_id = str(ov.get("prescription_id") or audit.get("prescription_id") or "").strip() or None
    if linked_rx_id:
        con.execute(
            "UPDATE creative_prescriptions_log SET status = 'ADOPTED', adopted_global_cr_id = ? WHERE prescription_id = ?",
            (global_cr_id, linked_rx_id),
        )
        rx_meta = con.execute(
            "SELECT evidence_trace_json FROM creative_prescriptions_log WHERE prescription_id = ?",
            (linked_rx_id,),
        ).fetchone()
        if rx_meta and rx_meta["evidence_trace_json"]:
            try:
                ev_obj = json.loads(rx_meta["evidence_trace_json"])
                seed_parent = str((ev_obj or {}).get("parent_seed_cr_id") or "").strip()
                if seed_parent and seed_parent != global_cr_id:
                    con.execute(
                        "UPDATE creatives_vault SET parent_seed_cr_id = COALESCE(parent_seed_cr_id, ?) WHERE global_cr_id = ?",
                        (seed_parent, global_cr_id),
                    )
            except ValueError:
                pass
    con.commit()

    setup_card = build_meta_ads_setup_card(
        site_info,
        target_country=cv.get("target_country") or "US",
        post_format=cv.get("post_format") or "SINGLE_IMAGE_VIDEO",
        per_abo_budget_usd=per_set_usd,
        clock_info=clock_info,
        page_name_used=cv.get("page_name_used") or "",
        tracking_url=issued["tracking_url"],
        primary_text=cv.get("primary_text") or "",
        headline_text=cv.get("headline_text") or "",
        description_text=cv.get("description_text") or "",
        call_to_action=cta_choice,
    )
    return {
        "ok": True,
        "idempotent_replay": bool(issued.get("idempotent_replay")),
        "issuer_mode": issued.get("issuer_mode"),
        "global_cr_id": global_cr_id,
        "store_cr_code": cr_code,
        "tracking_url": issued["tracking_url"],
        "landing_url": issued.get("landing_url") or landing_url,
        "landing_label": str(issued.get("landing_label") or ""),
        "lp_ver": str(issued.get("lp_ver") or lp_ver or ""),
        "thumb_url": str(issued.get("thumb_url") or ""),
        "standard_ad_name": std_ad_name,
        "wp_suggested_ad_name": str(issued.get("suggested_ad_name") or ""),
        "attr_notes": issued.get("attr_notes") or [],
        "warnings": issued.get("warnings") or [],
        "relinked": bool(issued.get("relinked")),
        "primary_text": cv.get("primary_text") or "",
        "headline_text": cv.get("headline_text") or "",
        "description_text": cv.get("description_text") or "",
        "post_format": cv.get("post_format") or "SINGLE_IMAGE_VIDEO",
        "call_to_action": setup_card["call_to_action"],
        "meta_ads_setup_card": setup_card,
        "spawned_from_lab_analysis_id": linked_lab_id,
        "used_exploration_bypass": bool(use_exploration_bypass),
        "schedule_tip_cn": schedule_tip,
    }
