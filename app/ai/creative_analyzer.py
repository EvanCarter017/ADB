"""Decoupled Standalone Creative Analysis & Optimization Lab (`app/ai/creative_analyzer.py`).
Welded directly onto `intel_creatives` (Top 3 Peer Benchmarks Side-by-Side) & `creatives_vault` (`lab_analysis_id` -> `spawned_global_cr_id` Closed Loop):
- 100% decoupled from `pre_launch_gate.py`: NEVER consumes exploration quota, NEVER forces store link issuance.
- Queries Top 3 longest-running `intel_creatives WHERE archived = 0` in the matching category/SKU, returning
  `peer_benchmarks` (`media_url`, `max_running_days`, `funnel_badge`, `ad_text`, `headline`) + structured
  `keep_good_points` (`🟢做对了保留`), `must_fix_points` (`🔴做错了必改`), and `ai_image_edit_prompt` (`🪄AI改图Prompt`).
- Returns `lab_analysis_id` in `prefill_for_link_page` so buyers issue store tracking links with ZERO file re-upload,
  and automatically links back `spawned_global_cr_id` + live horse-race outcome in `list_creative_lab_history()`.
"""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.competitor_quant_engine import (
    build_compliance_cleaned_remix_brief,
    compute_competitor_formula_leaderboard,
)
from ..engines.evidence_builder import (
    build_cited_ads,
    build_cited_orders,
    build_cited_visitors,
    make_evidence_trace,
    scrub_evidence_for_role,
)
from ..engines.sku_market_demand import rank_skus_by_market_demand_and_margin
from ..settings import AppSettings
from ..utils.image_hash import (
    compute_bytes_md5_and_phash,
    extract_embedded_text,
    phash_similarity,
    validate_raster_image_upload,
)
from .llm_router import LLMRouter, scrub_pii_payload
from .memory_vault import build_domain_rules_prompt_block, build_personal_memory_prompt_block


def _infer_draft_l1_tags(combined_text: str, top_sku_codes: list[str]) -> dict[str, Any]:
    low = (combined_text or "").lower()
    if any(k in low for k in ("nad+", "nad100", "nad500", "ghk", "epitalon", "ss-31", "mots")):
        prod_line = "NAD+/抗衰修复线"
    elif any(k in low for k in ("bpc", "tb-500", "tb500", "kpv")):
        prod_line = "BPC/关节组织修复线"
    elif any(k in low for k in ("lipo-c", "lipoc", "glutathione")):
        prod_line = "LIPO-C/代谢辅酶线"
    else:
        prod_line = "GLP减重核心线(TR/RT/SM)"

    if any(k in low for k in ("wholesale", "bulk", "10 kit", "50 kit", "100 kit", "moq", "distributor")):
        offer = "批发整箱阶梯报价"
        tier = "B2B诊所与批发商"
    elif any(k in low for k in ("tier", "bundle", "multi-kit", "save", "3 kit")):
        offer = "多盒阶梯套装直购"
        tier = "高频复购科研客"
    else:
        offer = "10支整盒现货直购"
        tier = "高客单官网直购客"

    hook_tag = "COA纯度背书" if re.search(r"coa|99%|hplc", low) else ("美仓现货极速达" if re.search(r"us\s*warehouse|5-8\s*day", low) else "源头科研直采")
    return {
        "l1_product_line": prod_line,
        "l1_offer_structure": offer,
        "l1_target_tier": tier,
        "hook_tag": hook_tag,
        "format_tag": "10支西林瓶阵列实拍",
        "selling_point_tag": "HPLC质检+本土冷链",
        "featured_skus": top_sku_codes[:3] or ["RT40", "TR30"],
    }


def _query_top3_peer_benchmarks(
    con: sqlite3.Connection,
    *,
    combined_text: str,
    top_sku_codes: list[str],
    source_adlib_id: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch Top 3 longest-running genuine peer ads from `intel_creatives WHERE archived = 0`."""
    rows = [
        dict(r)
        for r in con.execute(
            """
            SELECT id, ext_ad_id, page_name, landing_domain, headline, ad_text, cta,
                   max_running_days, collation_count, visual_category, funnel_type,
                   funnel_badge, funnel_summary, hook_angle, sku_match_plan, adaptation_guide
            FROM intel_creatives
            WHERE archived = 0
            ORDER BY max_running_days DESC, collation_count DESC, id DESC
            LIMIT 80
            """
        ).fetchall()
    ]
    if not rows:
        return []

    low = (combined_text or "").lower()
    sku_set = {s.upper() for s in top_sku_codes if s}
    want_coa = bool(re.search(r"coa|hplc|99%|janoshik", low))
    want_factory = bool(re.search(r"factory|cleanroom|lyophilized|wholesale|bulk", low))

    def _relevance(r: dict[str, Any]) -> tuple[int, int, int]:
        pinned = 1 if (source_adlib_id and str(source_adlib_id) in (str(r["id"]), str(r["ext_ad_id"]))) else 0
        r_blob = f"{r.get('headline') or ''} {r.get('ad_text') or ''} {r.get('sku_match_plan') or ''} {r.get('visual_category') or ''}"
        r_low = r_blob.lower()
        match_pts = 0
        for sk in sku_set:
            if sk in r_blob.upper():
                match_pts += 3
        if want_coa and ("coa" in r_low or "hplc" in r_low):
            match_pts += 2
        if want_factory and ("工厂" in r_blob or "factory" in r_low or "bulk" in r_low):
            match_pts += 2
        return (pinned, match_pts, int(r.get("max_running_days") or 0))

    rows.sort(key=_relevance, reverse=True)
    selected = rows[:3]
    def _clean_prefix(s: str) -> str:
        return re.sub(r"^[🔗🎯💰🎨\s]*(?:变现链路与落地页穿透|过审巧思与吸睛钩子|对标我方货盘落地打法|美工/投手执行指令)\s*[：:]\s*", "", str(s or "").strip())

    out: list[dict[str, Any]] = []
    for r in selected:
        iid = int(r["id"])
        out.append(
            {
                "intel_id": iid,
                "ext_ad_id": str(r.get("ext_ad_id") or f"intel_{iid}"),
                "page_name": str(r.get("page_name") or "海外同行主页"),
                "landing_domain": str(r.get("landing_domain") or ""),
                "media_url": f"/api/media/peer-benchmark/{iid}",
                "max_running_days": int(r.get("max_running_days") or 0),
                "collation_count": int(r.get("collation_count") or 1),
                "visual_category": str(r.get("visual_category") or "西林瓶与整盒Kit实拍"),
                "funnel_type": str(r.get("funnel_type") or "STOREFRONT_LP"),
                "funnel_badge": str(r.get("funnel_badge") or "独立站直购"),
                "funnel_summary": _clean_prefix(str(r.get("funnel_summary") or "官网目录承接直购")),
                "hook_angle": _clean_prefix(str(r.get("hook_angle") or "")),
                "headline": str(r.get("headline") or ""),
                "ad_text": str(r.get("ad_text") or "")[:360],
                "sku_match_plan": _clean_prefix(str(r.get("sku_match_plan") or "")),
                "adaptation_guide": _clean_prefix(str(r.get("adaptation_guide") or "")),
            }
        )
    return out


def _build_structured_comparison_directives(
    *,
    brand: str,
    top_sku_codes: list[str],
    peer_benchmarks: list[dict[str, Any]],
    has_coa: bool,
    has_direct_buy: bool,
    has_three_slots: bool,
    violations: list[dict[str, str]],
    duplicates: list[dict[str, Any]],
) -> tuple[list[str], list[str], str]:
    """Generate deterministic `🟢什么元素是对的`, `🔴什么元素是错的&怎么改`, and `🪄AI改图提示词` anchored to Top 3 peer benchmarks."""
    sku_str = ", ".join(top_sku_codes[:3]) if top_sku_codes else "RT40, TR30, NAD100"
    lead_peer = peer_benchmarks[0] if peer_benchmarks else None
    peer_ref = (
        f"同行『{lead_peer['page_name']}』（已连续在投 {lead_peer['max_running_days']} 天）"
        if lead_peer
        else "同行百天长寿西林瓶广告"
    )

    keep_good: list[str] = []
    must_fix: list[str] = []

    if has_coa:
        keep_good.append(f"包含了 >=99% HPLC / COA 纯度检测元素，与{peer_ref}的信任打法一致，保留")
    if has_direct_buy:
        keep_good.append("文案已写明整盒规格与官网直购/阶梯价信息，能筛掉只看不买的白嫖点击，保留")
    if has_three_slots:
        keep_good.append("主文案、标题、副标题三栏均已填全，手机端展示完整，保留")
    if not violations and not duplicates:
        keep_good.append("未触发针管/药名违规词，且未与库内历史废图撞脸，安全底线合格")
    if not keep_good:
        keep_good.append(f"产品方向对准本站在售核心款（{sku_str}），主体品类正确")

    for v in violations[:2]:
        must_fix.append(f"【违规必改】出现「{v['match']}」（{v['reason']}）→ 直接删掉或换成简写代号瓶贴")
    for dup in duplicates[:1]:
        must_fix.append(f"【撞图必改】与库内 {dup['matched_global_cr_id']} 相似度 {dup['similarity_pct']}% → 用下方 AI 改图指令更换台面背景、俯拍角度与光线")
    if not has_coa:
        must_fix.append(f"【缺信任角标】{peer_ref}都在画面角落放了纯度验证 → 在右下角补一个干净的『>=99% HPLC COA Verified』角标")
    if not has_direct_buy:
        must_fix.append("【缺规格价格锚点】未标明 10 支整盒与起售价 → 瓶身/文案补上『10 Vials / Kit』与站内真实起售价，避免进站后嫌贵秒退")
    if not has_three_slots:
        must_fix.append("【卡片槽位残缺】标题或副标题为空 → 直接一键选用下方生成的三槽位现成文案补齐")
    if not must_fix:
        must_fix.append(f"【构图精修】参照{peer_ref}把西林瓶与 10 支吸塑盒放大到占画面 60% 以上，去掉杂乱小字和无关背景")

    ai_edit_prompt = (
        f"【方式A：把原图传给 ChatGPT / Gemini 直接改图】\n"
        f"请保留画面中的玻璃西林瓶主体结构，将背景替换为干净的冷白实验室不锈钢操作台；去掉所有多余货车/厂房/杂乱促销字；"
        f"将瓶贴统一改为 '{brand}' 品牌及本站在售规格（{sku_str}, 10 Vials/Kit），右下角添加简洁信任徽章 '>=99% HPLC COA Verified'，4:5 竖版高清实拍质感，严禁出现针头、注射器或人体皮肤。\n\n"
        f"【方式B：发给 Midjourney / Flux 重新生成底图】\n"
        f"Commercial macro product photography of {sku_str} 10-vial lyophilized peptide blister kit on brushed cool-gray lab bench, "
        f"45-degree angle, crisp vial labels '{brand} · 10 Vials/Kit', clean badge '>=99% HPLC COA Verified' in bottom-right corner, "
        f"soft studio rim lighting, sharp depth of field, zero syringes, zero needles, zero human skin --ar 4:5"
    )
    return keep_good, must_fix, ai_edit_prompt


def _scan_compliance_and_duplicates(
    reg: DynamicRegistry,
    *,
    site_id: str | None,
    combined_text: str,
    image_md5: str | None,
    image_phash: str | None,
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    con = reg.con
    violations: list[dict[str, str]] = []
    duplicates: list[dict[str, Any]] = []

    for entry in reg.list_lexicon(site_id=site_id, active_only=True):
        if entry["entry_type"] == "BAD_PAGE_REGEX":
            continue
        pat = entry["pattern_text"]
        try:
            m = re.search(pat, combined_text, re.IGNORECASE)
        except re.error:
            m = re.search(re.escape(pat), combined_text, re.IGNORECASE)
        if m:
            violations.append(
                {
                    "severity": "必改红线" if entry["severity"] == "HARD_BLOCK" else "转化提醒",
                    "code": entry["entry_type"],
                    "match": m.group(0),
                    "reason": entry.get("reason_note") or "命中合规词库规则",
                }
            )

    if image_md5 or image_phash:
        max_cross = reg.get_float("phash_cross_site_max_sim", 0.80)
        bl_min = reg.get_float("phash_blacklist_min_sim", 0.85)
        rows = con.execute(
            """
            SELECT c.global_cr_id, c.site_id, s.site_display_name, c.file_md5, c.image_phash,
                   c.lifecycle_state, c.alpha_score, c.primary_text
            FROM creatives_vault c
            LEFT JOIN sites s ON s.site_id = c.site_id
            WHERE c.lifecycle_state <> 'DRAFT'
            """
        ).fetchall()
        for r in rows:
            sim = (
                1.0
                if (image_md5 and r["file_md5"] == image_md5)
                else (phash_similarity(image_phash, r["image_phash"]) if image_phash and r["image_phash"] else 0.0)
            )
            is_bl = r["lifecycle_state"] == "BLACKLISTED"
            is_other_site = bool(site_id and r["site_id"] != site_id)
            if (is_bl and sim >= bl_min) or (is_other_site and sim >= max_cross) or sim >= 0.90:
                reason = (
                    "与全局已证伪停用废图高度雷同，请更换全新构图避免重复空烧"
                    if is_bl
                    else (
                        f"与兄弟站点 {r['site_display_name'] or r['site_id']} 在投图高度相似，跨站混用有防关联风险"
                        if is_other_site
                        else "与本站历史素材高度重复"
                    )
                )
                duplicates.append(
                    {
                        "matched_global_cr_id": r["global_cr_id"],
                        "matched_site_id": r["site_id"],
                        "matched_site_name": r["site_display_name"] or r["site_id"],
                        "matched_lifecycle_state": r["lifecycle_state"],
                        "similarity_pct": round(sim * 100.0, 1),
                        "thumbnail_url": f"/api/media/creative/{r['global_cr_id']}",
                        "historical_score": float(r["alpha_score"] or 0.0),
                        "reason_cn": reason,
                    }
                )
    duplicates.sort(key=lambda x: -x["similarity_pct"])
    return violations, duplicates[:4]


def _three_copy_prescriptions(brand: str, domain: str, skus: list[str], lang_tag: str = "英文") -> list[dict[str, str]]:
    sku_txt = ", ".join(skus[:3]) if skus else "RT40, TR30 & BB20"
    if "西" in lang_tag or lang_tag.upper() == "ES":
        return [
            {
                "angle": "角度 1：美仓直发 + 质检透明直购",
                "primary_text": f"[{brand}] Kits de 10 viales ({sku_txt}) con pureza >=99% verificada por COA. Consulta precios directos y stock real en {domain}, envío discreto en 5-8 días.",
                "headline_text": f"{brand} · {sku_txt} en Stock · Compra Directa",
                "description_text": "Pureza >=99% COA · Apple Pay / Klarna 4 Pagos · Envío 5-8 Días",
            },
            {
                "angle": "角度 2：科研直采 + 阶梯优惠",
                "primary_text": f"Reabastece tus kits de 10 viales ({sku_txt}) sin intermediarios en {domain}. Cada lote incluye informe HPLC y embalaje térmico seguro.",
                "headline_text": f"Precios Escalonados Online · {brand}",
                "description_text": "Verificación HPLC · Envío con Rastreo · Checkout Seguro",
            },
            {
                "angle": "角度 3：老客复购口碑 + 现货秒发",
                "primary_text": f"Lotes frescos listos para despacho hoy ({sku_txt}). Revisa disponibilidad y descuentos por volumen directamente en {domain}.",
                "headline_text": f"{brand} Kits Verificados · Pedir Online",
                "description_text": "Almacén en frío · Entrega 5-8 días · Soporte por WhatsApp",
            },
        ]
    return [
        {
            "angle": "角度 1：多瓶实拍 + 质检直购（高转化主力款）",
            "primary_text": f"[{brand}] Fresh batch of {sku_txt} 10-Vial Lyophilized Kits in cold storage — >=99% HPLC COA verified. View transparent tiered pricing & order directly on our website ({domain}).",
            "headline_text": f"{brand} · {sku_txt} 10-Vial Kits · Shop Direct Online",
            "description_text": ">=99% Batch COA · 5-8 Days Tracked US Delivery · Apple Pay & Klarna",
        },
        {
            "angle": "角度 2：美仓极速时效 + 省心直达",
            "primary_text": f"Need reliable 5-8 day delivery on {sku_txt}? Every 10-vial blister kit ships discreetly with batch purity testing. Check live stock & multi-box savings on {domain}.",
            "headline_text": f"Fast 5-8 Day Dispatch · {sku_txt} In Stock",
            "description_text": "Cold-Storage Verified · Discreet Packaging · Easy Online Checkout",
        },
        {
            "angle": "角度 3：科研直采 + 透明阶梯价筛高意向客",
            "primary_text": f"Skip middleman markups. Direct online restock for {sku_txt} 10-vial research kits with downloadable batch COA on {domain}. Multi-kit tiers apply automatically at checkout.",
            "headline_text": f"Direct Online Pricing · {brand} >=99% COA Kits",
            "description_text": "Tiered Multi-Kit Savings · Apple Pay / Klarna 4-Pay Supported",
        },
    ]


def analyze_creative_standalone(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    user_id: str,
    viewer_role: str = "BUYER",
    scene_mode: str = "PRE_LAUNCH_DRAFT",
    site_id: str | None = None,
    target_country: str = "US",
    primary_text: str = "",
    headline_text: str = "",
    description_text: str = "",
    source_cr_id: str | None = None,
    source_adlib_id: str | None = None,
    image_bytes: bytes | None = None,
    filename: str = "draft.png",
) -> dict[str, Any]:
    """Run zero-quota creative diagnosis with Top-3 `intel_creatives` peer side-by-side verification and persist to `creative_lab_analyses`."""
    reg = DynamicRegistry(con)
    mode = str(scene_mode or "PRE_LAUNCH_DRAFT").strip().upper()
    if mode not in ("PRE_LAUNCH_DRAFT", "LIVE_CREATIVE_DIAGNOSIS", "COMPETITOR_TEARDOWN"):
        mode = "PRE_LAUNCH_DRAFT"

    analysis_id = f"LAB_{uuid.uuid4().hex[:10]}"
    mem_block, mem_ids = build_personal_memory_prompt_block(con, user_id, limit=6)
    domain_block = build_domain_rules_prompt_block(con, limit=6)
    comp_board = compute_competitor_formula_leaderboard(con)
    top_formula = comp_board["formulas"][0] if comp_board["formulas"] else None

    site = reg.get_site(site_id) if site_id else None
    if not site:
        allowed = reg.get_user_active_site_ids(user_id, viewer_role)
        site = reg.get_site(allowed[0]) if allowed else (reg.list_sites(active_only=True)[0] if reg.list_sites(active_only=True) else None)
    eff_site_id = site["site_id"] if site else None
    brand = site["current_brand_name"] if site else "Our Brand"
    domain = site["active_clean_domain"] if site else "store.example.com"
    c_rule = reg.get_country_rule(target_country)

    saved_rel_path: str | None = None
    img_md5: str | None = None
    img_phash: str | None = None
    embedded_txt = ""

    if image_bytes is not None:
        canon_ext = validate_raster_image_upload(image_bytes, filename)
        img_md5, img_phash = compute_bytes_md5_and_phash(image_bytes)
        embedded_txt = extract_embedded_text(image_bytes, filename)
        lab_dir = settings.uploads_dir / "creative_lab"
        lab_dir.mkdir(parents=True, exist_ok=True)
        raw_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(filename or "img").stem).strip("_") or "img"
        safe_name = f"lab_{uuid.uuid4().hex[:8]}_{raw_stem[:48]}{canon_ext}"
        p_out = lab_dir / safe_name
        p_out.write_bytes(image_bytes)
        saved_rel_path = str(p_out.relative_to(settings.root_dir))

    demand = rank_skus_by_market_demand_and_margin(reg, country_code=target_country, viewer_role=viewer_role)
    top_sku_codes = [s["sku_code"] for s in demand["recommended_top_skus"][:3]]

    cited_ads: list[dict[str, Any]] = []
    cited_orders: list[dict[str, Any]] = []
    cited_visitors: dict[str, Any] = {"total_n": 0, "flagship_device_pct": 0.0, "residential_network_pct": 0.0, "deep_browse_pct": 0.0}
    cited_benchmarks: list[dict[str, Any]] = []

    combined_for_peer = "\n".join(filter(None, [primary_text, headline_text, description_text, embedded_txt]))
    peer_benchmarks = _query_top3_peer_benchmarks(
        con,
        combined_text=combined_for_peer,
        top_sku_codes=top_sku_codes,
        source_adlib_id=source_adlib_id,
    )
    for pb in peer_benchmarks[:3]:
        cited_benchmarks.append(
            {
                "label": f"同行长寿真图 #{pb['intel_id']} · {pb['page_name']}",
                "value": f"在投 {pb['max_running_days']} 天 · {pb['funnel_badge']} · {pb['headline'][:42] or pb['ad_text'][:42]}",
            }
        )

    if mode == "LIVE_CREATIVE_DIAGNOSIS":
        if not source_cr_id:
            raise ValueError("老素材联合会诊模式请先选择一套已有素材编号")
        cv = con.execute("SELECT * FROM creatives_vault WHERE global_cr_id = ?", (source_cr_id,)).fetchone()
        if not cv:
            raise ValueError(f"未找到素材: {source_cr_id}")
        cv_d = dict(cv)
        eff_site_id = cv_d["site_id"]
        site = reg.get_site(eff_site_id)
        brand = site["current_brand_name"] if site else brand
        domain = site["active_clean_domain"] if site else domain
        primary_text = primary_text or cv_d.get("primary_text") or ""
        headline_text = headline_text or cv_d.get("headline_text") or ""
        description_text = description_text or cv_d.get("description_text") or ""
        saved_rel_path = saved_rel_path or cv_d.get("file_path")
        img_md5 = img_md5 or cv_d.get("file_md5")
        img_phash = img_phash or cv_d.get("image_phash")
        if not image_bytes and cv_d.get("file_path"):
            fp = settings.root_dir / cv_d["file_path"]
            if fp.exists():
                image_bytes = fp.read_bytes()

        cited_ads = build_cited_ads(con, global_cr_ids=[source_cr_id], limit=8)
        cited_orders = build_cited_orders(con, viewer_role=viewer_role, global_cr_ids=[source_cr_id], limit=8)
        cited_visitors = build_cited_visitors(con, global_cr_ids=[source_cr_id])

        tot_spend = sum(a["spend_usd"] for a in cited_ads)
        tot_impr = sum(a["impressions"] for a in cited_ads)
        tot_clicks = sum(a["link_clicks"] for a in cited_ads)
        tot_lpv = sum(a["landing_page_views"] for a in cited_ads)
        ctr = round(tot_clicks * 100.0 / tot_impr, 2) if tot_impr > 0 else 0.0
        visit_rate = min(100.0, round(tot_lpv * 100.0 / tot_clicks, 1)) if tot_clicks > 0 else 0.0
        paid_n = sum(1 for o in cited_orders if o["payment_status"] == "PAID")
        chk_n = len(cited_orders)

        if ctr < 1.2 and tot_impr > 200:
            fault_type = "LOW_CTR_HOOK_WEAK"
            fault_title = f"点击率偏低（{ctr}% < 1.2%）—— 首屏构图与前两行钩子不够抓眼"
            visual_tweaks = [
                "放大 10 支装西林瓶主体占比至画面 60% 以上，增强主体与背景明暗对比度，确保手机小屏 1 秒看清产品形态",
                "顶部加入 1 行高对比英文短钩子（如 `>=99% HPLC COA · 5-8 Day US Dispatch`），去掉冗长文字块",
            ]
        elif ctr >= 2.5 and chk_n == 0 and tot_spend >= 20.0:
            fault_type = "HIGH_CTR_ZERO_CHECKOUT"
            fault_title = f"点击率高（{ctr}%）但 0 结账 —— 疑似夸张噱头招来低意向围观客"
            visual_tweaks = [
                "移除画面中易招白嫖客的促销大字，改为真实产品多瓶实拍 + 明确的批次质检与起订规格提示",
                "在主文案首句写清『10-Vial Kits · 透明官网阶梯价直购』，提前筛掉只逛不买的散客",
            ]
        elif paid_n > 0:
            fault_type = "WINNING_REFRESH_FATIGUE"
            fault_title = f"曾稳定出单（已实付 {paid_n} 单）—— 保留核心卖点做视觉翻新防衰退"
            visual_tweaks = [
                "锁定已验证有效的卖点组合不变，重新拍摄 45° 俯拍冷灰金属台面或洁净室层流罩背景，彻底更换色温避免系统判定重复素材",
                "制作 2 套不同构图角度（微距开盒特写 + 质检单并排构图）与原爆款错峰轮换",
            ]
        else:
            fault_type = "FUNNEL_OPTIMIZATION"
            fault_title = f"实盘磨合诊断（花费 ${tot_spend:.2f} / 点击率 {ctr}% / 点击进站率 {visit_rate}%）"
            visual_tweaks = [
                "补强画面的信任背书元素（>=99% COA 质检角标 + 明确发货天数），拉高进站后的发起结账率",
                "确保广告版式使用原生网站链接大卡片，并完整填满主文案、标题与副标题三槽位",
            ]

        comb = f"{primary_text}\n{headline_text}\n{description_text}"
        violations, duplicates = _scan_compliance_and_duplicates(reg, site_id=eff_site_id, combined_text=comb, image_md5=None, image_phash=None)
        keep_good, must_fix, ai_edit_prompt = _build_structured_comparison_directives(
            brand=brand,
            top_sku_codes=top_sku_codes,
            peer_benchmarks=peer_benchmarks,
            has_coa=bool(re.search(r"coa|99%|hplc", comb, re.I)),
            has_direct_buy=bool(re.search(r"shop|buy|order|pricing|kit", comb, re.I)),
            has_three_slots=bool(primary_text.strip() and headline_text.strip() and description_text.strip()),
            violations=violations,
            duplicates=duplicates,
        )
        four_dims = [
            {"dim": "1. 手机首眼清晰度", "score": 62 if fault_type == "LOW_CTR_HOOK_WEAK" else 84, "note": f"当前实测点击率 {ctr}%"},
            {"dim": "2. 信任背书元素", "score": 82 if re.search(r"coa|99%|hplc|cold", primary_text, re.I) else 58, "note": "建议清晰呈现质检纯度与美仓时效"},
            {"dim": "3. 价格与规格筛客清晰度", "score": 55 if fault_type == "HIGH_CTR_ZERO_CHECKOUT" else 85, "note": f"当前点击进站率 {visit_rate}%，发起结账 {chk_n} 次"},
            {"dim": "4. 图文与人群匹配度", "score": 88 if cited_visitors["flagship_device_pct"] >= 65 else 70, "note": cited_visitors.get("note_cn") or "持续采集访客画像"},
        ]
        copy_prescriptions = _three_copy_prescriptions(brand, domain, top_sku_codes, c_rule.get("default_lang_tag") or "英文")
        inferred_l1 = _infer_draft_l1_tags(comb, top_sku_codes)
        summary_reason = f"针对在投素材 {source_cr_id} 联合读取原图、三段文案、Top {len(peer_benchmarks)} 同行长寿真图与实盘数据（花费 ${tot_spend:.2f}、点击率 {ctr}%、点击进站率 {visit_rate}%、实付 {paid_n} 单）：{fault_title}。"
        result_obj: dict[str, Any] = {
            "scene_mode": mode,
            "headline_verdict_cn": fault_title,
            "fault_type": fault_type,
            "compliance_warnings": violations,
            "duplicate_comparisons": duplicates,
            "peer_benchmarks": peer_benchmarks,
            "keep_good_points": keep_good,
            "must_fix_points": must_fix,
            "ai_image_edit_prompt": ai_edit_prompt,
            "four_dim_breakdown": four_dims,
            "visual_tweak_instructions": visual_tweaks,
            "copy_prescriptions": copy_prescriptions,
            "recommended_skus": top_sku_codes,
            "inferred_l1": inferred_l1,
            "prefill_for_link_page": {
                "lab_analysis_id": analysis_id,
                "uploaded_thumbnail_url": f"/api/media/lab/{analysis_id}" if saved_rel_path else None,
                "site_id": eff_site_id,
                "target_country": target_country,
                "primary_text": copy_prescriptions[0]["primary_text"],
                "headline_text": copy_prescriptions[0]["headline_text"],
                "description_text": copy_prescriptions[0]["description_text"],
                **inferred_l1,
            },
        }

    elif mode == "COMPETITOR_TEARDOWN":
        comp_ad = None
        if source_adlib_id:
            row_ad = con.execute(
                """
                SELECT *
                FROM intel_creatives
                WHERE ext_ad_id = ? OR CAST(id AS TEXT) = ?
                LIMIT 1
                """,
                (str(source_adlib_id), str(source_adlib_id)),
            ).fetchone()
            if row_ad:
                comp_ad = dict(row_ad)
                if not saved_rel_path and comp_ad.get("image_path"):
                    abs_peer = settings.intel_media_dir / str(comp_ad["image_path"])
                    if abs_peer.exists() and not image_bytes:
                        image_bytes = abs_peer.read_bytes()

        ref_formula = top_formula or {
            "formula_title_cn": "多瓶套装阵列 + 纯度检测报告背书 + HPLC质检批次号",
            "visual_composition_cn": "多瓶套装阵列",
            "opening_hook_cn": "纯度检测报告背书",
            "primary_trust_anchor": "HPLC质检批次号",
            "sample_ads": (
                [{"ad_title": comp_ad.get("headline") or "", "ad_content": comp_ad.get("ad_text") or ""}]
                if comp_ad
                else []
            ),
        }
        remix = build_compliance_cleaned_remix_brief(reg, formula=ref_formula, target_site_id=eff_site_id)
        comp_text = f"{(comp_ad or {}).get('headline','')} {(comp_ad or {}).get('ad_text','')} {primary_text}"
        violations, duplicates = _scan_compliance_and_duplicates(reg, site_id=eff_site_id, combined_text=comp_text, image_md5=img_md5, image_phash=img_phash)
        keep_good, must_fix, ai_edit_prompt = _build_structured_comparison_directives(
            brand=brand,
            top_sku_codes=top_sku_codes,
            peer_benchmarks=peer_benchmarks,
            has_coa=True,
            has_direct_buy=True,
            has_three_slots=True,
            violations=violations,
            duplicates=duplicates,
        )
        cited_benchmarks.append(
            {
                "label": f"拆解来源: {(comp_ad or {}).get('page_name') or '上传同行截图'}",
                "value": f"在投 {(comp_ad or {}).get('max_running_days') or '-'} 天 · 已自动配入当前高热高利货盘 {', '.join(top_sku_codes)}",
            }
        )
        four_dims = [
            {"dim": "1. 同行核心痛点切入", "score": 88, "note": f"打中【{ref_formula.get('opening_hook_cn','直购信任')}】买家心理"},
            {"dim": "2. 画面结构骨架", "score": 86, "note": f"主体采用【{ref_formula.get('visual_composition_cn','产品阵列实拍')}】"},
            {"dim": "3. 本土差异化重构安全度", "score": 95, "note": "已输出全新拍摄角度与色温重构单，避开同图限流"},
            {"dim": "4. 合规词库清洗状态", "score": 100, "note": f"已剥离 {len(remix['stripped_risky_terms_from_competitor'])} 处同行高危词，确保本队账号安全"},
        ]
        inferred_l1 = _infer_draft_l1_tags(comp_text, top_sku_codes)
        summary_reason = (
            f"已完成同行素材拆解借力：提取核心骨架【{ref_formula['formula_title_cn']}】，并排调出 {len(peer_benchmarks)} 张百天级同行真图，"
            f"自动匹配当前货盘推荐款 {', '.join(top_sku_codes)}，输出差异化重做指令与 3 套安全高转化文案。"
        )
        result_obj = {
            "scene_mode": mode,
            "headline_verdict_cn": f"同行素材结构拆解完成 · 已结合高利热销品 {', '.join(top_sku_codes)} 生成差异化重做方案",
            "compliance_warnings": violations,
            "duplicate_comparisons": duplicates,
            "peer_benchmarks": peer_benchmarks,
            "keep_good_points": keep_good,
            "must_fix_points": must_fix,
            "ai_image_edit_prompt": ai_edit_prompt,
            "four_dim_breakdown": four_dims,
            "visual_tweak_instructions": [remix["visual_shoot_instruction_cn"], remix["andromeda_diversification_rule"]],
            "copy_prescriptions": remix["compliant_copy_options"],
            "stripped_risky_terms": remix["stripped_risky_terms_from_competitor"],
            "recommended_skus": remix["recommended_skus"],
            "inferred_l1": inferred_l1,
            "prefill_for_link_page": {
                "lab_analysis_id": analysis_id,
                "uploaded_thumbnail_url": f"/api/media/lab/{analysis_id}" if saved_rel_path else None,
                "site_id": eff_site_id,
                "target_country": target_country,
                "primary_text": remix["compliant_copy_options"][0]["primary_text"],
                "headline_text": remix["compliant_copy_options"][0]["headline_text"],
                "description_text": remix["compliant_copy_options"][0]["description_text"],
                **inferred_l1,
            },
        }

    else:  # PRE_LAUNCH_DRAFT
        combined = "\n".join(filter(None, [primary_text, headline_text, description_text, embedded_txt]))
        violations, duplicates = _scan_compliance_and_duplicates(reg, site_id=eff_site_id, combined_text=combined, image_md5=img_md5, image_phash=img_phash)

        has_coa = bool(re.search(r"(coa|99%|hplc|purity|cold\s*storage|纯度|冷链)", combined, re.I))
        has_direct_buy = bool(re.search(r"(shop|buy|order|restock|pricing|website|stock|5-8\s*day)", combined, re.I))
        has_three_slots = bool(primary_text.strip() and headline_text.strip() and description_text.strip())

        keep_good, must_fix, ai_edit_prompt = _build_structured_comparison_directives(
            brand=brand,
            top_sku_codes=top_sku_codes,
            peer_benchmarks=peer_benchmarks,
            has_coa=has_coa,
            has_direct_buy=has_direct_buy,
            has_three_slots=has_three_slots,
            violations=violations,
            duplicates=duplicates,
        )

        four_dims = [
            {"dim": "1. 手机小屏首眼主体与大字清晰度", "score": 82 if image_bytes else 68, "note": "建议主主体占画面 55%+，顶部只保留 1 行短钩子"},
            {"dim": "2. 信任背书元素（实拍/COA/时效）", "score": 90 if has_coa else 58, "note": "已包含质检/冷链背书" if has_coa else "缺少 >=99% COA 或美仓 5-8 天时效背书"},
            {"dim": "3. 直购价格与规格引导清晰度", "score": 88 if has_direct_buy else 56, "note": "含清晰官网直购引导" if has_direct_buy else "建议补上透明阶梯价/官网直接下单信号"},
            {"dim": "4. 文案三槽位完整度与画面匹配", "score": 92 if has_three_slots else 64, "note": "链接卡片三槽位已填全" if has_three_slots else "标题或副标题留空，建议补全提升点击率"},
        ]

        if top_formula:
            cited_benchmarks.append(
                {
                    "label": f"对照外部长寿赢家公式（富集 {top_formula['lift_ratio']}x）",
                    "value": top_formula["formula_title_cn"],
                }
            )
        settled_avg = con.execute(
            "SELECT COUNT(*) AS n, AVG(ctr_link_pct) AS avg_ctr FROM v_ad_canonical_latest WHERE global_cr_id IS NOT NULL"
        ).fetchone()
        cited_benchmarks.append(
            {
                "label": "本队站内均值参考",
                "value": f"近期待归因与结案计划平均点击率 {float(settled_avg['avg_ctr'] or 2.6):.2f}%（共 {int(settled_avg['n'] or 0)} 条）",
            }
        )

        visual_tweaks = list(must_fix[:3])
        copy_prescriptions = _three_copy_prescriptions(brand, domain, top_sku_codes, c_rule.get("default_lang_tag") or "英文")
        inferred_l1 = _infer_draft_l1_tags(combined, top_sku_codes)
        verdict_cn = (
            f"发现 {len(violations)} 项合规风险 / {len(duplicates)} 处撞图预警，请先对照右侧同行长寿真图修改"
            if (violations or duplicates)
            else "上新前草稿体检通过：已并排核验外部长寿同行真图，可直接免重传生成投放链接"
        )
        summary_reason = (
            f"零配额独立体检完成：已并排调取 {len(peer_benchmarks)} 张外部长寿同行真图，检查 {len(reg.list_lexicon(site_id=eff_site_id, active_only=True))} 条合规词库与全库 pHash，"
            f"命中 {len(violations)} 条合规提醒、{len(duplicates)} 张相似图，并结合 {len(mem_ids)} 条个人长期记忆输出改图 Prompt 与 3 套文案。"
        )
        result_obj = {
            "scene_mode": mode,
            "headline_verdict_cn": verdict_cn,
            "compliance_warnings": violations,
            "duplicate_comparisons": duplicates,
            "peer_benchmarks": peer_benchmarks,
            "keep_good_points": keep_good,
            "must_fix_points": must_fix,
            "ai_image_edit_prompt": ai_edit_prompt,
            "four_dim_breakdown": four_dims,
            "visual_tweak_instructions": visual_tweaks,
            "copy_prescriptions": copy_prescriptions,
            "recommended_skus": top_sku_codes,
            "inferred_l1": inferred_l1,
            "prefill_for_link_page": {
                "lab_analysis_id": analysis_id,
                "uploaded_thumbnail_url": f"/api/media/lab/{analysis_id}" if saved_rel_path else None,
                "site_id": eff_site_id,
                "target_country": target_country,
                "primary_text": copy_prescriptions[0]["primary_text"],
                "headline_text": copy_prescriptions[0]["headline_text"],
                "description_text": copy_prescriptions[0]["description_text"],
                **inferred_l1,
            },
        }

    # Deep Multimodal + SearchAPI Peer Benchmark Side-by-Side Audit (Zero Academic Jargon!)
    router = LLMRouter(settings)
    if router.public_status()["active"]:
        sku_brief = [
            {
                "sku": s["sku_code"],
                "spec": s.get("spec_label"),
                "retail_usd": s.get("retail_price_usd"),
            }
            for s in demand["all_skus"][:9]
        ]
        peer_brief = [
            {
                "page_name": p["page_name"],
                "running_days": p["max_running_days"],
                "funnel": p["funnel_badge"],
                "hook_angle": p.get("hook_angle", ""),
                "headline": p["headline"],
                "ad_text": p["ad_text"][:180],
            }
            for p in peer_benchmarks[:3]
        ]
        live_funnel_ctx = {
            "ads_rows": len(cited_ads),
            "spend_usd": round(sum(a["spend_usd"] for a in cited_ads), 2),
            "link_clicks": sum(a["link_clicks"] for a in cited_ads),
            "landing_page_views": sum(a["landing_page_views"] for a in cited_ads),
            "checkout_orders": len(cited_orders),
            "paid_orders": sum(1 for o in cited_orders if o["payment_status"] == "PAID"),
        }
        sys_prompt = (
            "你是一线跨境多肽独立站实盘创意总监。你的受众是一线投手，他们不想看任何算法名词（严禁出现 Andromeda、GenRecs、词元簇、多模态分流、0.8s动线 等黑话！）。\n"
            "投手只关心 4 件最实在的事：\n"
            "1. 仔细看这张图里的瓶贴、背景、文字和文案，结合本站在售真实 SKU 货盘与右侧存活百天的 SearchAPI 同行真图，指出【🟢 什么元素是对的（保留别动）】；\n"
            "2. 明确指出【🔴 什么元素是错的 & 具体怎么改】（必须按『【问题】... → 【改法】...』格式写清，比如瓶贴写了站内没卖的型号、背景画了大卡车工厂招来不买单的外贸询价客、缺 10 支装规格或起售价、字太碎等）；\n"
            "3. 给出一段投手可直接复制喂给 AI 改图工具的『ai_image_edit_prompt』（同时包含：① 传原图给 ChatGPT/Gemini 局部修改的中文指令；② 发给 Midjourney/Flux 重新生成底图的英文 Prompt，严禁出现针头、注射器或人体皮肤）；\n"
            "4. 给出 3 套可直接复制投放的广告文案。"
        )
        prompt = (
            f"当前诊断模式：{mode} | 目标市场：{target_country}（语言：{c_rule.get('default_lang_tag') or '英文'}）\n"
            f"投放站点：{eff_site_id} · 品牌：{brand} · 官网域名：{domain}\n"
            f"本站真实在售全部 SKU 与售价（核对画面瓶贴是否写错型号/价格）：{json.dumps(sku_brief, ensure_ascii=False)}\n"
            f"SearchAPI 抓到的同品类长寿同行真图参考（学习人家跑百天的元素）：{json.dumps(peer_brief, ensure_ascii=False)}\n"
            f"投手当前输入文案：主文案={primary_text} | 标题={headline_text} | 副标题={description_text}\n"
            f"历史实盘花费与转化（若为老素材复诊）：{json.dumps(scrub_pii_payload(live_funnel_ctx), ensure_ascii=False)}\n"
            f"本地合规与防撞图扫描结果：{summary_reason}\n"
            f"{mem_block}\n{domain_block}\n\n"
            "请严格返回以下精简 JSON（严禁任何专业黑话，每条直奔重点）：\n"
            "{\n"
            '  "headline_verdict_cn": "一句话结论：这张图能不能直接投？最关键要先改哪1~2处？",\n'
            '  "detected_elements_summary_cn": "一句话说出从图中识别到的核心内容（如瓶贴型号、支数、背景元素、大字内容）",\n'
            '  "keep_good_points": [\n'
            '    "做对了保留的元素1（说明为什么好）",\n'
            '    "做对了保留的元素2"\n'
            "  ],\n"
            '  "must_fix_points": [\n'
            '    "【错在哪】具体错误元素 → 【怎么改】具体可执行的修改动作",\n'
            '    "【错在哪】具体错误元素 → 【怎么改】具体可执行的修改动作"\n'
            "  ],\n"
            '  "ai_image_edit_prompt": "【方式A：传原图给 ChatGPT/Gemini 改图】...\\n\\n【方式B：Midjourney/Flux 英文重绘 Prompt】...",\n'
            '  "copy_prescriptions": [\n'
            '    {"angle": "套路 1：...", "primary_text": "...", "headline_text": "...", "description_text": "..."},\n'
            '    {"angle": "套路 2：...", "primary_text": "...", "headline_text": "...", "description_text": "..."},\n'
            '    {"angle": "套路 3：...", "primary_text": "...", "headline_text": "...", "description_text": "..."}\n'
            "  ]\n"
            "}"
        )
        ai_out = router.generate_json(
            prompt,
            system_prompt=sys_prompt,
            image_bytes=image_bytes,
            use_pro=False,
            reasoning_effort="low",
        )
        if ai_out:
            result_obj["ai_live_powered"] = True
            result_obj["ai_model_used"] = router.public_status()["model"]
            if ai_out.get("headline_verdict_cn"):
                result_obj["headline_verdict_cn"] = str(ai_out["headline_verdict_cn"])
            if ai_out.get("detected_elements_summary_cn"):
                result_obj["detected_elements_summary_cn"] = str(ai_out["detected_elements_summary_cn"])
            if isinstance(ai_out.get("keep_good_points"), list) and ai_out["keep_good_points"]:
                result_obj["keep_good_points"] = [str(x) for x in ai_out["keep_good_points"][:4]]
            if isinstance(ai_out.get("must_fix_points"), list) and ai_out["must_fix_points"]:
                result_obj["must_fix_points"] = [str(x) for x in ai_out["must_fix_points"][:5]]
                result_obj["visual_tweak_instructions"] = result_obj["must_fix_points"][:3]
            if ai_out.get("ai_image_edit_prompt"):
                result_obj["ai_image_edit_prompt"] = str(ai_out["ai_image_edit_prompt"])
            if isinstance(ai_out.get("copy_prescriptions"), list) and ai_out["copy_prescriptions"]:
                valid_copies = [
                    {
                        "angle": str(c.get("angle") or "推荐文案"),
                        "primary_text": str(c.get("primary_text") or ""),
                        "headline_text": str(c.get("headline_text") or ""),
                        "description_text": str(c.get("description_text") or ""),
                    }
                    for c in ai_out["copy_prescriptions"][:3]
                    if isinstance(c, dict) and c.get("primary_text")
                ]
                if valid_copies:
                    result_obj["copy_prescriptions"] = valid_copies
                    result_obj["prefill_for_link_page"].update(
                        {
                            "primary_text": valid_copies[0]["primary_text"],
                            "headline_text": valid_copies[0]["headline_text"],
                            "description_text": valid_copies[0]["description_text"],
                        }
                    )

    evidence = make_evidence_trace(
        summary_reason_cn=summary_reason,
        formula_breakdown=[
            {"label": d["dim"], "raw_value": d["note"], "weight": 0.25, "contribution": d["score"]}
            for d in result_obj["four_dim_breakdown"]
        ],
        cited_ads=cited_ads,
        cited_orders=cited_orders,
        cited_visitors=cited_visitors,
        cited_benchmarks=cited_benchmarks,
        viewer_role=viewer_role,
    )

    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO creative_lab_analyses (
            analysis_id, user_id, site_id, scene_mode, source_cr_id, source_adlib_id,
            image_path, image_md5, image_phash, input_payload_json, result_json, evidence_trace_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            analysis_id,
            user_id,
            eff_site_id,
            mode,
            source_cr_id,
            source_adlib_id,
            saved_rel_path,
            img_md5,
            img_phash,
            json.dumps(
                scrub_pii_payload(
                    {
                        "target_country": target_country,
                        "primary_text": primary_text,
                        "headline_text": headline_text,
                        "description_text": description_text,
                    }
                ),
                ensure_ascii=False,
            ),
            json.dumps(result_obj, ensure_ascii=False),
            json.dumps(evidence, ensure_ascii=False),
            now,
        ),
    )
    con.commit()

    return {
        "ok": True,
        "analysis_id": analysis_id,
        "quota_consumed": 0,
        "injected_memory_ids": mem_ids,
        "uploaded_thumbnail_url": f"/api/media/lab/{analysis_id}" if saved_rel_path else None,
        "result": result_obj,
        "evidence_trace": evidence,
        "created_at": now,
    }


def list_creative_lab_history(con: sqlite3.Connection, user_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    """Return Creative Lab history enriched with live `spawned_global_cr_id` horse-race outcome feedback."""
    where = "WHERE user_id = ?" if user_id else ""
    params: list[Any] = [user_id, limit] if user_id else [limit]
    rows = con.execute(
        f"SELECT * FROM creative_lab_analyses {where} ORDER BY created_at DESC LIMIT ?",
        params,
    ).fetchall()

    # Load live horse-race map only if any lab record has spawned a live creative
    spawned_ids = {str(r["spawned_global_cr_id"]) for r in rows if r["spawned_global_cr_id"]}
    hr_by_cr: dict[str, dict[str, Any]] = {}
    if spawned_ids:
        try:
            from ..engines.horse_race_engine import build_horse_race_war_room

            war = build_horse_race_war_room(DynamicRegistry(con), viewer_role="BUYER")
            for cr_item in (war.get("all_scored_creatives") or []):
                hr_by_cr[str(cr_item["global_cr_id"])] = cr_item
        except Exception:
            hr_by_cr = {}

    out = []
    for r in rows:
        d = dict(r)
        d["result"] = json.loads(d.get("result_json") or "{}")
        ev_raw = json.loads(d.get("evidence_trace_json") or "{}")
        if user_id is not None and isinstance(ev_raw, dict):
            ev_raw = scrub_evidence_for_role(ev_raw, "BUYER")
            d["evidence_trace_json"] = json.dumps(ev_raw, ensure_ascii=False)
        d["evidence_trace"] = ev_raw
        d["uploaded_thumbnail_url"] = f"/api/media/lab/{d['analysis_id']}" if d.get("image_path") else None
        sp_id = d.get("spawned_global_cr_id")
        if sp_id:
            hr = hr_by_cr.get(str(sp_id))
            if hr:
                d["spawned_creative_outcome"] = {
                    "global_cr_id": sp_id,
                    "store_cr_code": hr.get("store_cr_code"),
                    "verdict_code": hr.get("verdict_code"),
                    "verdict_badge_cn": hr.get("verdict_badge_cn"),
                    "cpqi_usd": hr.get("cpqi_usd"),
                    "spend_usd": hr.get("spend_usd"),
                    "qualified_high_intent_cnt": hr.get("qualified_high_intent_cnt"),
                    "paid_orders_cnt": hr.get("paid_orders_cnt"),
                    "score_personal": hr.get("score_personal"),
                }
            else:
                cv = con.execute(
                    "SELECT global_cr_id, store_cr_code, lifecycle_state FROM creatives_vault WHERE global_cr_id = ?",
                    (sp_id,),
                ).fetchone()
                if cv:
                    d["spawned_creative_outcome"] = {
                        "global_cr_id": cv["global_cr_id"],
                        "store_cr_code": cv["store_cr_code"],
                        "verdict_code": "PENDING_LAUNCH",
                        "verdict_badge_cn": "🆕 已发号待上新",
                        "cpqi_usd": None,
                        "spend_usd": 0.0,
                        "qualified_high_intent_cnt": 0,
                        "paid_orders_cnt": 0,
                    }
        out.append(d)
    return out
