"""External Competitor Ad Library Quant Engine (`app/engines/competitor_quant_engine.py`).
100% Unified onto `intel_creatives` (Single External Competitor Table — zero legacy dead tables):
1. AI Multimodal (with deterministic rule fallback) 5-enum structured tagging stored inside `intel_creatives`
   (`visual_category`, `hook_angle`, `sku_match_plan`, and `funnel_intel_json.quant_tags`), skipping `OBSERVING` noise.
2. Deterministic smoothed `lift_ratio = P(feature | winner) / P(feature | churn)` formula leaderboard.
3. Two-way feedback loop:
   - Pathway ①: Sync Top Evergreen SKU mentions -> `sku_catalog_margins.external_market_heat` via `sku_market_demand`.
   - Pathway ②: Promote high-lift formula -> `domain_rule_memory` + generate compliance-scrubbed remix brief.
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from ..ai.llm_router import LLMRouter
from ..ai.memory_vault import create_domain_rule_proposal
from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..ingestors.meta_adlib_ingestor import classify_longevity_tier
from ..settings import AppSettings
from .evidence_builder import make_evidence_trace
from .sku_market_demand import rank_skus_by_market_demand_and_margin, sync_external_sku_heat_from_intel

VISUAL_COMP_LABELS = {
    "VIAL_MACRO": "西林瓶微距实拍",
    "KIT_MATRIX": "多瓶套装阵列",
    "COA_REPORT_FOCUS": "第三方质检报告特写",
    "LAB_SCENE": "科研实验场景",
    "TEXT_COMPARISON_CARD": "参数对比字报",
    "OTHER": "其他画面形式",
}

VISUAL_COMP_TO_GALLERY_CAT = {
    "VIAL_MACRO": "西林瓶与整盒Kit实拍",
    "KIT_MATRIX": "西林瓶与整盒Kit实拍",
    "COA_REPORT_FOCUS": "HPLC与第三方COA谱图背书",
    "LAB_SCENE": "源头工厂与冻干产线",
    "TEXT_COMPARISON_CARD": "B2B批发阶梯与询盘转化",
    "OTHER": "西林瓶与整盒Kit实拍",
}

HOOK_TYPE_LABELS = {
    "TIERED_BULK_PRICE": "阶梯批发价直击",
    "PURITY_COA_99": "纯度检测报告背书",
    "US_LOCAL_FAST_SHIP": "美仓现货极速达",
    "RESEARCH_DIRECT": "科研直采省中间商",
    "PROMO_BUNDLE": "满赠限时优惠",
}

SKU_PATTERN_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2,5}\d{1,3})(?![A-Za-z0-9])")


def _extract_intel_funnel_and_tier(row: dict[str, Any]) -> tuple[dict[str, Any], str]:
    try:
        fi = json.loads(row.get("funnel_intel_json") or "{}")
        if not isinstance(fi, dict):
            fi = {}
    except ValueError:
        fi = {}
    explicit_tier = str(fi.get("longevity_tier") or "").upper()
    if explicit_tier in ("EVERGREEN_WINNER", "SCALING_POTENTIAL", "SHORT_LIVED_CHURN", "OBSERVING"):
        return fi, explicit_tier
    is_active = int(fi.get("is_active", 1 if int(row.get("archived") or 0) == 0 else 0))
    tier = classify_longevity_tier(
        is_active=is_active,
        days_running=int(row.get("max_running_days") or 0),
        collation_count=int(row.get("collation_count") or 1),
    )
    return fi, tier


def _rule_tag_ad(ad: dict[str, Any], known_skus: set[str]) -> dict[str, Any]:
    text = f"{ad.get('headline') or ''}\n{ad.get('ad_text') or ''}\n{ad.get('ad_description') or ''}\n{ad.get('sku_match_plan') or ''}"
    low = text.lower()

    if re.search(r"(coa|hplc|janoshik|certificate|purity\s*report|质检报告)", low):
        vcomp = "COA_REPORT_FOCUS"
    elif re.search(r"(10[\s\-]?vial|blister|kit\s*box|multi[\s\-]?pack|matrix|阵列|多瓶|套装)", low):
        vcomp = "KIT_MATRIX"
    elif re.search(r"(vial|lyophilized|macro|bottle|西林瓶|微距)", low):
        vcomp = "VIAL_MACRO"
    elif re.search(r"(lab|cleanroom|cold\s*storage|cold\s*chain|warehouse|实验室|冷库)", low):
        vcomp = "LAB_SCENE"
    elif re.search(r"(vs\.?|compare|table|chart|对比|参数)", low):
        vcomp = "TEXT_COMPARISON_CARD"
    else:
        vcomp = "OTHER"

    if vcomp in ("COA_REPORT_FOCUS", "LAB_SCENE"):
        tone = "冷白医疗"
    elif vcomp == "TEXT_COMPARISON_CARD":
        tone = "深黑科技"
    else:
        tone = "自然实景"
    overlay = (
        "多角标贴纸"
        if re.search(r"(off|sale|promo|free\s*ship|discount|满减)", low)
        else ("顶部单行钩子" if len(ad.get("headline") or "") >= 8 else "纯图无字")
    )

    if re.search(r"(us\s*warehouse|ships?\s*from\s*us|5[\-\s]8\s*day|fast\s*us|same[\s\-]day\s*dispatch|美仓|本土仓)", low):
        hook = "US_LOCAL_FAST_SHIP"
    elif re.search(r"(99%|hplc|coa|third[\s\-]party\s*test|lab\s*tested|纯度)", low):
        hook = "PURITY_COA_99"
    elif re.search(r"(tier|bulk|10[\s\-]?kit|wholesale\s*price|per\s*kit|阶梯)", low):
        hook = "TIERED_BULK_PRICE"
    elif re.search(r"(bundle|%\s*off|save\s*\$|promo|coupon|满赠|折扣)", low):
        hook = "PROMO_BUNDLE"
    else:
        hook = "RESEARCH_DIRECT"

    anchors: list[str] = []
    if re.search(r"(hplc|coa|batch|99%|janoshik)", low):
        anchors.append("HPLC质检批次号")
    if re.search(r"(us\s*warehouse|tracking|5[\-\s]8\s*day|cold[\s\-]chain|fast\s*ship)", low):
        anchors.append("本土仓物流时效")
    if re.search(r"(free\s*ship|免运费)", low):
        anchors.append("免运费门槛")
    if re.search(r"(whatsapp|concierge|support|客服)", low):
        anchors.append("WhatsApp客服引导")
    if re.search(r"(\$\d+\s*off|tier|save|多买|阶梯)", low):
        anchors.append("多买立减阶梯")
    if not anchors:
        anchors.append("明码标价直购")

    found_skus = sorted({m.group(1).upper() for m in SKU_PATTERN_RE.finditer(text.upper()) if m.group(1).upper() in known_skus})
    alias_map = [
        ("reta", "RT40"),
        ("tirz", "TR30"),
        ("sema", "SM10"),
        ("bpc", "BB20"),
        ("cagri", "CGL10"),
        ("ghk", "GHK50"),
        ("nad+", "NAD100"),
        ("lipo-c", "LIPOC"),
        ("mots", "MOTS10"),
    ]
    for kw, sku in alias_map:
        if kw in low and sku in known_skus and sku not in found_skus:
            found_skus.append(sku)

    return {
        "visual_composition": vcomp,
        "color_tone": tone,
        "overlay_density": overlay,
        "opening_hook_type": hook,
        "trust_anchors": anchors,
        "detected_sku_codes": sorted(set(found_skus)),
    }


def tag_competitor_winners_and_contrast(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    limit: int = 60,
    retag_all: bool = False,
) -> dict[str, Any]:
    """Tag `EVERGREEN_WINNER`, `SCALING_POTENTIAL`, and contrast `SHORT_LIVED_CHURN` rows directly in `intel_creatives`."""
    known_skus = {
        r["sku_code"].upper()
        for r in con.execute("SELECT sku_code FROM sku_catalog_margins").fetchall()
    }
    all_rows = [
        dict(r)
        for r in con.execute(
            """
            SELECT *
            FROM intel_creatives
            WHERE archived = 0 OR funnel_intel_json LIKE '%SHORT_LIVED_CHURN%'
            ORDER BY max_running_days DESC, collation_count DESC, id DESC
            """
        ).fetchall()
    ]

    targets: list[tuple[dict[str, Any], dict[str, Any], str]] = []
    skipped_obs = 0
    for r in all_rows:
        fi, tier = _extract_intel_funnel_and_tier(r)
        if tier == "OBSERVING":
            skipped_obs += 1
            continue
        if tier not in ("EVERGREEN_WINNER", "SCALING_POTENTIAL", "SHORT_LIVED_CHURN"):
            continue
        has_quant = isinstance(fi.get("quant_tags"), dict) and bool(fi["quant_tags"].get("visual_composition"))
        if not retag_all and has_quant:
            continue
        targets.append((r, fi, tier))

    tier_rank = {"EVERGREEN_WINNER": 0, "SCALING_POTENTIAL": 1, "SHORT_LIVED_CHURN": 2}
    targets.sort(key=lambda item: (tier_rank.get(item[2], 9), -int(item[0].get("max_running_days") or 0)))
    targets = targets[:limit]

    router = LLMRouter(settings)
    now = utc_now_iso()
    tagged_cnt = 0
    llm_used_cnt = 0

    for row, fi, tier in targets:
        img_bytes = None
        rel_p = str(row.get("image_path") or "")
        if rel_p:
            p = settings.intel_media_dir / rel_p
            if p.exists():
                img_bytes = p.read_bytes()

        ad_ctx = {
            "page_name": row.get("page_name") or "",
            "headline": row.get("headline") or "",
            "ad_text": row.get("ad_text") or "",
            "ad_description": fi.get("ad_description") or "",
            "sku_match_plan": row.get("sku_match_plan") or "",
            "days_running": int(row.get("max_running_days") or 0),
            "collation_count": int(row.get("collation_count") or 1),
        }

        ai_tags = None
        if router.public_status()["active"]:
            prompt = (
                "请对这条跨境多肽同行广告执行严格枚举量化打标，输出纯 JSON（不要写散文）：\n"
                f"品牌主页: {ad_ctx['page_name']} | 存活天数: {ad_ctx['days_running']}天 | 并发组数: {ad_ctx['collation_count']}\n"
                f"标题: {ad_ctx['headline']}\n正文: {ad_ctx['ad_text']}\n副标题: {ad_ctx['ad_description']}\n"
                f"已知商品代号字典: {sorted(known_skus)}\n"
                "JSON Schema: {\"visual_composition\": \"VIAL_MACRO|KIT_MATRIX|COA_REPORT_FOCUS|LAB_SCENE|TEXT_COMPARISON_CARD|OTHER\", "
                "\"color_tone\": \"冷白医疗|深黑科技|自然实景\", \"overlay_density\": \"纯图无字|顶部单行钩子|多角标贴纸\", "
                "\"opening_hook_type\": \"TIERED_BULK_PRICE|PURITY_COA_99|US_LOCAL_FAST_SHIP|RESEARCH_DIRECT|PROMO_BUNDLE\", "
                "\"trust_anchors\": [\"HPLC质检批次号\", ...], \"detected_sku_codes\": [\"RT40\", ...]}"
            )
            ai_tags = router.generate_json(prompt, image_bytes=img_bytes, reasoning_effort="low")

        rule_tags = _rule_tag_ad(ad_ctx, known_skus)
        if ai_tags and isinstance(ai_tags, dict):
            llm_used_cnt += 1
            vcomp = ai_tags.get("visual_composition") if ai_tags.get("visual_composition") in VISUAL_COMP_LABELS else rule_tags["visual_composition"]
            hook = ai_tags.get("opening_hook_type") if ai_tags.get("opening_hook_type") in HOOK_TYPE_LABELS else rule_tags["opening_hook_type"]
            tone = str(ai_tags.get("color_tone") or rule_tags["color_tone"])
            overlay = str(ai_tags.get("overlay_density") or rule_tags["overlay_density"])
            anchors = ai_tags.get("trust_anchors") if isinstance(ai_tags.get("trust_anchors"), list) and ai_tags["trust_anchors"] else rule_tags["trust_anchors"]
            skus = sorted(set((ai_tags.get("detected_sku_codes") or []) + rule_tags["detected_sku_codes"]))
            engine_lbl = "LLM_MULTIMODAL"
        else:
            vcomp = rule_tags["visual_composition"]
            hook = rule_tags["opening_hook_type"]
            tone = rule_tags["color_tone"]
            overlay = rule_tags["overlay_density"]
            anchors = rule_tags["trust_anchors"]
            skus = rule_tags["detected_sku_codes"]
            engine_lbl = "RULE_FALLBACK"

        fi["longevity_tier"] = tier
        fi["quant_tags"] = {
            "visual_composition": vcomp,
            "color_tone": tone,
            "overlay_density": overlay,
            "opening_hook_type": hook,
            "trust_anchors": anchors,
            "detected_sku_codes": skus,
            "tagging_engine": engine_lbl,
            "tagged_at": now,
        }
        vcat = row.get("visual_category") or VISUAL_COMP_TO_GALLERY_CAT.get(vcomp, "西林瓶与整盒Kit实拍")
        hook_cn = row.get("hook_angle") or f"{HOOK_TYPE_LABELS.get(hook, hook)} · {'/'.join(anchors[:2])}"
        sku_plan = row.get("sku_match_plan") or (", ".join(skus) if skus else "")

        con.execute(
            """
            UPDATE intel_creatives
            SET visual_category = ?,
                hook_angle = ?,
                sku_match_plan = ?,
                funnel_intel_json = ?,
                ai_tagged = 1,
                last_seen_at = ?
            WHERE id = ?
            """,
            (
                vcat,
                hook_cn,
                sku_plan,
                json.dumps(fi, ensure_ascii=False),
                now,
                int(row["id"]),
            ),
        )
        tagged_cnt += 1

    con.commit()
    return {
        "ok": True,
        "tagged_count": tagged_cnt,
        "llm_multimodal_count": llm_used_cnt,
        "skipped_observing_count": skipped_obs,
    }


def compute_competitor_formula_leaderboard(con: sqlite3.Connection) -> dict[str, Any]:
    """Compute deterministic Lift Ratio (`P(feat|winner) / P(feat|churn)`) directly over `intel_creatives`."""
    known_skus = {
        r["sku_code"].upper()
        for r in con.execute("SELECT sku_code FROM sku_catalog_margins").fetchall()
    }
    raw_rows = [
        dict(r)
        for r in con.execute(
            """
            SELECT *
            FROM intel_creatives
            WHERE archived = 0 OR funnel_intel_json LIKE '%SHORT_LIVED_CHURN%'
            ORDER BY max_running_days DESC, collation_count DESC, id DESC
            """
        ).fetchall()
    ]

    tier_counts = {"EVERGREEN_WINNER": 0, "SCALING_POTENTIAL": 0, "SHORT_LIVED_CHURN": 0, "OBSERVING": 0}
    winners: list[dict[str, Any]] = []
    churns: list[dict[str, Any]] = []
    sku_mentions: dict[str, int] = {}
    normalized_rows: list[dict[str, Any]] = []

    for r in raw_rows:
        fi, tier = _extract_intel_funnel_and_tier(r)
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        q_tags = fi.get("quant_tags") if isinstance(fi.get("quant_tags"), dict) else None
        if not q_tags and tier in ("EVERGREEN_WINNER", "SCALING_POTENTIAL") and int(r.get("ai_tagged") or 0) == 1:
            q_tags = _rule_tag_ad(
                {
                    "headline": r.get("headline") or "",
                    "ad_text": r.get("ad_text") or "",
                    "ad_description": fi.get("ad_description") or "",
                    "sku_match_plan": r.get("sku_match_plan") or "",
                },
                known_skus,
            )

        try:
            countries = json.loads(r.get("countries_json") or '["US"]')
            cc = str(countries[0]) if isinstance(countries, list) and countries else "US"
        except ValueError:
            cc = "US"

        norm = {
            "intel_id": int(r["id"]),
            "ad_archive_id": str(r.get("ext_ad_id") or f"intel_{r['id']}"),
            "source_tool": str(r.get("provider") or "SEARCHAPI"),
            "page_name": str(r.get("page_name") or ""),
            "country_code": cc,
            "ad_title": str(r.get("headline") or ""),
            "ad_content": str(r.get("ad_text") or ""),
            "days_running": int(r.get("max_running_days") or 0),
            "collation_count": int(r.get("collation_count") or 1),
            "is_active": int(fi.get("is_active", 1 if int(r.get("archived") or 0) == 0 else 0)),
            "longevity_tier": tier,
            "visual_composition": (q_tags or {}).get("visual_composition"),
            "opening_hook_type": (q_tags or {}).get("opening_hook_type"),
            "trust_anchors": list((q_tags or {}).get("trust_anchors") or []),
            "detected_sku_codes": list((q_tags or {}).get("detected_sku_codes") or []),
        }
        normalized_rows.append(norm)

        if norm.get("visual_composition"):
            if tier in ("EVERGREEN_WINNER", "SCALING_POTENTIAL"):
                winners.append(norm)
                for sk in norm["detected_sku_codes"]:
                    sku_mentions[sk] = sku_mentions.get(sk, 0) + 1
            elif tier == "SHORT_LIVED_CHURN":
                churns.append(norm)

    n_win = len(winners)
    n_churn = len(churns)

    def _smoothed_lift(w_hits: int, c_hits: int) -> tuple[float, float, float]:
        p_w = (w_hits + 0.5) / (n_win + 1.0)
        p_c = (c_hits + 0.5) / (n_churn + 1.0)
        return round(p_w / max(0.02, p_c), 2), round(p_w * 100.0, 1), round(p_c * 100.0, 1)

    combo_win: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    combo_churn: dict[tuple[str, str, str], int] = {}
    for w in winners:
        top_anchor = (w["trust_anchors"] or ["明码标价直购"])[0]
        key = (w["visual_composition"], w["opening_hook_type"], top_anchor)
        combo_win.setdefault(key, []).append(w)
    for c in churns:
        top_anchor = (c["trust_anchors"] or ["明码标价直购"])[0]
        key = (c["visual_composition"], c["opening_hook_type"], top_anchor)
        combo_churn[key] = combo_churn.get(key, 0) + 1

    formulas: list[dict[str, Any]] = []
    for (vcomp, hook, anchor), w_samples in combo_win.items():
        w_n = len(w_samples)
        c_n = combo_churn.get((vcomp, hook, anchor), 0)
        lift, win_pct, churn_pct = _smoothed_lift(w_n, c_n)
        v_cn = VISUAL_COMP_LABELS.get(vcomp, vcomp)
        h_cn = HOOK_TYPE_LABELS.get(hook, hook)
        formula_title = f"{v_cn} + {h_cn} + {anchor}"
        avg_days = round(sum(int(x["days_running"] or 0) for x in w_samples) / w_n, 1)
        avg_coll = round(sum(int(x["collation_count"] or 1) for x in w_samples) / w_n, 1)

        trace = make_evidence_trace(
            summary_reason_cn=(
                f"组合公式【{formula_title}】在长寿赢家组出现 {w_n}/{n_win} 次（平滑占比 {win_pct}%），"
                f"在短命淘汰组仅出现 {c_n}/{n_churn} 次（平滑占比 {churn_pct}%），富集倍数 {lift}x，平均连续在投 {avg_days} 天。"
            ),
            formula_breakdown=[
                {"label": "长寿赢家组命中率", "raw_value": f"{w_n}/{n_win} ({win_pct}%)", "weight": 1.0, "contribution": win_pct},
                {"label": "短命淘汰组命中率", "raw_value": f"{c_n}/{n_churn} ({churn_pct}%)", "weight": 1.0, "contribution": churn_pct},
                {"label": "平滑富集倍数 (Lift Ratio)", "raw_value": f"{lift}x", "weight": 1.0, "contribution": lift},
            ],
            cited_benchmarks=[
                {"label": f"案例 #{s['ad_archive_id']} ({s['page_name']})", "value": f"在投 {s['days_running']}天 · 并发 {s['collation_count']}组 · {s['ad_title'][:40]}"}
                for s in w_samples[:5]
            ],
            viewer_role="ADMIN",
        )
        formulas.append(
            {
                "formula_id": f"{vcomp}__{hook}__{anchor}",
                "formula_title_cn": formula_title,
                "visual_composition": vcomp,
                "visual_composition_cn": v_cn,
                "opening_hook_type": hook,
                "opening_hook_cn": h_cn,
                "primary_trust_anchor": anchor,
                "winner_n": w_n,
                "churn_n": c_n,
                "winner_rate_pct": win_pct,
                "churn_rate_pct": churn_pct,
                "lift_ratio": lift,
                "avg_days_running": avg_days,
                "avg_collation_count": avg_coll,
                "sample_ads": [
                    {
                        "intel_id": s["intel_id"],
                        "ad_archive_id": s["ad_archive_id"],
                        "page_name": s["page_name"],
                        "ad_title": s["ad_title"],
                        "ad_content": s["ad_content"],
                        "days_running": s["days_running"],
                        "collation_count": s["collation_count"],
                        "longevity_tier": s["longevity_tier"],
                        "detected_sku_codes": s["detected_sku_codes"],
                    }
                    for s in w_samples[:5]
                ],
                "evidence_trace": trace,
            }
        )

    formulas.sort(key=lambda x: (-x["lift_ratio"], -x["winner_n"], -x["avg_days_running"]))

    single_lifts: list[dict[str, Any]] = []
    for dim_name, field, labels in (
        ("视觉构图", "visual_composition", VISUAL_COMP_LABELS),
        ("首行钩子", "opening_hook_type", HOOK_TYPE_LABELS),
    ):
        for code, cn in labels.items():
            wn = sum(1 for w in winners if w.get(field) == code)
            cn_cnt = sum(1 for c in churns if c.get(field) == code)
            if wn == 0 and cn_cnt == 0:
                continue
            lift, wp, cp = _smoothed_lift(wn, cn_cnt)
            single_lifts.append(
                {
                    "dimension_cn": dim_name,
                    "code": code,
                    "label_cn": cn,
                    "winner_n": wn,
                    "churn_n": cn_cnt,
                    "winner_rate_pct": wp,
                    "churn_rate_pct": cp,
                    "lift_ratio": lift,
                }
            )
    single_lifts.sort(key=lambda x: (-x["lift_ratio"], -x["winner_n"]))

    top_external_skus = [
        {"sku_code": k, "evergreen_mentions": v}
        for k, v in sorted(sku_mentions.items(), key=lambda kv: (-kv[1], kv[0]))[:12]
    ]

    return {
        "total_ads": len(normalized_rows),
        "tier_counts": tier_counts,
        "tagged_winners_n": n_win,
        "tagged_churns_n": n_churn,
        "formulas": formulas,
        "single_feature_lifts": single_lifts,
        "top_external_skus": top_external_skus,
        "ads_list": [
            {
                "intel_id": r["intel_id"],
                "ad_archive_id": r["ad_archive_id"],
                "source_tool": r["source_tool"],
                "page_name": r["page_name"],
                "country_code": r["country_code"],
                "ad_title": r["ad_title"],
                "ad_content": r["ad_content"],
                "days_running": r["days_running"],
                "collation_count": r["collation_count"],
                "is_active": bool(r["is_active"]),
                "longevity_tier": r["longevity_tier"],
                "visual_composition": r.get("visual_composition"),
                "visual_composition_cn": VISUAL_COMP_LABELS.get(r.get("visual_composition") or "", "未打标"),
                "opening_hook_type": r.get("opening_hook_type"),
                "opening_hook_cn": HOOK_TYPE_LABELS.get(r.get("opening_hook_type") or "", "未打标"),
                "trust_anchors": r.get("trust_anchors") or [],
                "detected_sku_codes": r.get("detected_sku_codes") or [],
            }
            for r in normalized_rows[:80]
        ],
    }


def sync_external_sku_heat_to_catalog(reg: DynamicRegistry) -> dict[str, Any]:
    """Feedback Pathway ①: Sync `intel_creatives` peer demand directly to `sku_catalog_margins.external_market_heat`."""
    return sync_external_sku_heat_from_intel(reg)


def promote_competitor_formula_to_domain_memory(
    reg: DynamicRegistry,
    *,
    formula_id: str,
    target_site_id: str | None = None,
) -> dict[str, Any]:
    """Feedback Pathway ②: Save high-lift competitor formula into `domain_rule_memory` + produce compliance-cleaned remix brief."""
    board = compute_competitor_formula_leaderboard(reg.con)
    formula = next((f for f in board["formulas"] if f["formula_id"] == formula_id), None)
    if not formula and board["formulas"]:
        formula = board["formulas"][0]
    if not formula:
        raise ValueError("尚未找到可写入的外部高胜率素材公式，请先采集或导入同行广告并执行打标")

    rule = create_domain_rule_proposal(
        reg.con,
        rule_code=f"EXT_{re.sub(r'[^A-Z0-9]+', '_', formula['visual_composition'])}_{re.sub(r'[^A-Z0-9]+', '_', formula['opening_hook_type'])}"[:32],
        category="CREATIVE_FORMULA",
        title_cn=f"外部长寿高胜率公式：{formula['formula_title_cn']}",
        rule_text_cn=(
            f"外部同行情报库量化验证（长寿赢家 {formula['winner_n']} 例 vs 短命淘汰 {formula['churn_n']} 例，富集倍数 {formula['lift_ratio']}x，"
            f"平均在投 {formula['avg_days_running']} 天）：采用【{formula['visual_composition_cn']}】搭配【{formula['opening_hook_cn']}】"
            f"及【{formula['primary_trust_anchor']}】结构显著提高广告存活率。本土重构时必须换拍摄视角与色温，严禁照搬原图。"
        ),
        empirical_n=max(1, formula["winner_n"] + formula["churn_n"]),
        gain_metric_cn=f"富集倍数 {formula['lift_ratio']}x · 平均在投 {formula['avg_days_running']} 天",
        status="ACTIVE",
        evidence_trace=formula["evidence_trace"],
    )

    remix_brief = build_compliance_cleaned_remix_brief(reg, formula=formula, target_site_id=target_site_id)
    return {
        "ok": True,
        "domain_rule": rule,
        "differentiated_remix_brief": remix_brief,
    }


def _scrub_with_compliance_lexicon(reg: DynamicRegistry, text: str, site_id: str | None = None) -> tuple[str, list[str]]:
    """Strip any banned medical/brand words from competitor reference copy using `compliance_and_brand_lexicon`."""
    lexicon = reg.list_lexicon(site_id=site_id, active_only=True)
    cleaned = text
    removed: list[str] = []
    for entry in lexicon:
        if entry["entry_type"] in ("BANNED_MEDICAL_TERM", "DEPRECATED_BRAND_WORD", "BANNED_INQUIRY_PHRASE"):
            pat = entry["pattern_text"]
            try:
                found = re.findall(pat, cleaned, flags=re.IGNORECASE)
                if found:
                    removed.extend(str(x if isinstance(x, str) else x[0]) for x in found)
                    cleaned = re.sub(pat, "[已合规清洗]", cleaned, flags=re.IGNORECASE)
            except re.error:
                pass
    return cleaned, sorted(set(removed))


def build_compliance_cleaned_remix_brief(
    reg: DynamicRegistry,
    *,
    formula: dict[str, Any],
    target_site_id: str | None = None,
) -> dict[str, Any]:
    """Generate a compliance-scrubbed, Andromeda-diversified production brief & 3 copy options."""
    sites = reg.list_sites(active_only=True)
    site = reg.get_site(target_site_id) if target_site_id else (sites[0] if sites else None)
    brand = site["current_brand_name"] if site else "Our Lab Brand"
    domain = site["active_clean_domain"] if site else "store-domain.com"
    sid = site["site_id"] if site else None

    demand = rank_skus_by_market_demand_and_margin(reg, country_code="US", viewer_role="ADMIN")
    top_skus = demand["recommended_top_skus"][:3]
    sku_codes = [s["sku_code"] for s in top_skus] or ["RT40", "TR30", "BB20"]
    sku_labels = [f"{s['sku_code']} ({s['spec_label']})" for s in top_skus] or ["RT40 (40mg*10vials)"]

    sample_text = "\n".join(f"{a.get('ad_title','')} {a.get('ad_content','')}" for a in (formula.get("sample_ads") or [])[:2])
    _, stripped_words = _scrub_with_compliance_lexicon(reg, sample_text, site_id=sid)

    raw_copies = [
        {
            "angle": "美仓现货 + 质检直购型",
            "primary_text": f"[{brand}] {', '.join(sku_codes)} 10-Vial Lyophilized Kits in stock — >=99% Batch HPLC COA verified. Transparent tiered pricing on our website ({domain}), cold-chain packed & dispatched in 5-8 days.",
            "headline_text": f"{brand} · {' / '.join(sku_codes[:2])} 10-Vial Kits · Shop Direct",
            "description_text": ">=99% Purity COA · Fast US Delivery · Apple Pay & Klarna",
        },
        {
            "angle": "科研直采 + 透明阶梯价型",
            "primary_text": f"Restock {', '.join(sku_codes)} directly online at {domain}. Every 10-vial blister box ships with batch HPLC verification and discreet tracked delivery. Check live stock & multi-box tiers on our website.",
            "headline_text": f"Direct Online Restock · {', '.join(sku_codes)} (>=99% COA)",
            "description_text": "No Middleman · Cold-Storage Verified · Tracked 5-8 Days",
        },
        {
            "angle": "多瓶实拍 + 放心付款体验型",
            "primary_text": f"Consistent batch quality on {', '.join(sku_codes)} ({brand}). View full specs, COA reports, and tiered bundles on {domain} — fast checkout with Apple Pay or 4 interest-free installments.",
            "headline_text": f"{brand} Verified Kits · Check Live Stock Online",
            "description_text": "HPLC Verified · Discreet Packaging · Instant Order Confirmation",
        },
    ]

    safe_copies = []
    for c in raw_copies:
        p_clean, p_rem = _scrub_with_compliance_lexicon(reg, c["primary_text"], site_id=sid)
        h_clean, h_rem = _scrub_with_compliance_lexicon(reg, c["headline_text"], site_id=sid)
        d_clean, d_rem = _scrub_with_compliance_lexicon(reg, c["description_text"], site_id=sid)
        stripped_words = sorted(set(stripped_words + p_rem + h_rem + d_rem))
        safe_copies.append(
            {
                "angle": c["angle"],
                "primary_text": p_clean,
                "headline_text": h_clean,
                "description_text": d_clean,
            }
        )

    return {
        "formula_title_cn": formula["formula_title_cn"],
        "target_site_id": sid,
        "target_brand": brand,
        "recommended_skus": sku_labels,
        "andromeda_diversification_rule": "严禁复用同行原图或微调裁边；保留赢家结构骨架，但必须重新拍摄视角、更换桌面背景材质与主色温，确保画面语义特征完全独立。",
        "visual_shoot_instruction_cn": (
            f"1) 保留结构骨架：{formula['visual_composition_cn']} + {formula['primary_trust_anchor']}；"
            f"2) 差异化重构：改用 45° 俯拍冷灰金属台面 + 侧逆光突出西林瓶铝塑盖质感，仅印本站品牌「{brand}」与高利热销品 {', '.join(sku_labels)}；"
            f"3) 信息排版：画面顶部仅放 1 行大字钩子（≤6 个英文词），右下角放置 >=99% COA 质检小标签，留白 ≥30% 保证手机端一眼看清。"
        ),
        "stripped_risky_terms_from_competitor": stripped_words,
        "compliant_copy_options": safe_copies,
    }
