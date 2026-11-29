"""Post-Upload Meta x Independent Store Joint Diagnosis, L2A Objective Feature Extractor
& Result-to-Process Gene Learning Flywheel Engine (`app/engines/upload_diagnoser.py`).

Implements:
1. Instant post-CSV-upload Meta + Independent Store N-Dim (S/A/B/C) + Orders + CAPI Gap joint diagnosis
   with canonical 4-stage funnel fault locator (`HOOK_WEAK` / `CLOAK_OR_BOT` / `TRAFFIC_MISALIGNED` /
   `CASHIER_DROP_SHIELD` / `HEALTHY_SCALING` / `WARMING_OBSERVE`).
2. Multi-dimensional LLM verdict over the newly uploaded Meta + Store joint package with explicit
   Andromeda epistemic guardrail (`【业务工作假设】` for black-box internal layers).
3. Deterministic L2A objective pixel/text feature extraction (`extract_l2a_objective_features`).
4. Result-to-Process Gene Learning Flywheel telemetry (`build_gene_learning_flywheel_summary`):
   Phase A (<50) / Phase B (50~119) / Phase C (>=120/150+), Empirical Bayes slot posteriors,
   Positive vs Negative contrastive cases, Rubric calibration weights & scientific causal charter.
"""
from __future__ import annotations

import io
import json
import math
import re
import sqlite3
from typing import Any

from PIL import Image, ImageFilter, ImageStat

from ..ai.llm_router import LLMRouter, scrub_pii_payload
from ..config.dynamic_registry import DynamicRegistry, normalize_attribution_mode
from ..settings import AppSettings
from .evidence_builder import build_cited_ads, build_cited_orders, build_cited_visitors
from .margin_and_breakeven import dynamic_breakeven_cpa

ANDROMEDA_EPISTEMIC_CHARTER_CN = (
    "科学边界声明（遵循 Ad Brain 架构规范）：外部观测到的永远是穿过 Meta 定向 → Andromeda 检索 → GEM 精排 → 总价值竞价 → Pacing 后的曝光幸存样本，"
    "因此外部 AI 无法单独逆向证明 Andromeda 检索层权重（任何涉及黑箱单层的解读一律标注【业务工作假设】）。"
    "AI 真正通过数据反馈学习的是「Meta 全链路 × 自家独立站」的端到端素材基因胜率（Within-Site Lift 与 30 天现金 POAS），"
    "并结合 GenRecs 语义分群原理用 L2B + pHash + 色彩签名强制真异构多样性探索。"
)


def extract_l2a_objective_features(
    image_bytes: bytes | None,
    combined_text: str = "",
) -> dict[str, Any]:
    """Extract deterministic L2A objective visual & text-anchor features (`Ad Brain.pdf` P13–P14)."""
    txt = str(combined_text or "")
    out: dict[str, Any] = {
        "has_image": bool(image_bytes),
        "width_px": None,
        "height_px": None,
        "aspect_ratio": None,
        "is_square_1to1": None,
        "mean_luminance": None,
        "contrast_std": None,
        "edge_density_proxy_pct": None,
        "tone_class": "UNKNOWN",
        "text_word_count": len(re.findall(r"[A-Za-z0-9]+", txt)),
        "has_coa_token": bool(re.search(r"\b(coa|hplc|99%|99\.|janoshik|purity)\b", txt, re.I)),
        "has_price_anchor": bool(re.search(r"(\$\s*\d{2,4}|\b\d{1,2}%\s*off\b|tiered\s+pric|wholesale\s+pric)", txt, re.I)),
        "has_kit_spec_token": bool(re.search(r"\b(10[\s\-]?vial|10\s*vials|kit|kits|box|lyophilized|mg)\b", txt, re.I)),
        "has_shipping_token": bool(re.search(r"(5[\s\-]?8\s*day|us\s*warehouse|cold[\s\-]?chain|fast\s*dispatch|tracked)", txt, re.I)),
        "has_direct_buy_cta": bool(re.search(r"\b(shop\s*now|order\s*online|buy\s*direct|view\s*pricing|direct\s*checkout)\b", txt, re.I)),
    }
    if not image_bytes:
        return out
    try:
        with Image.open(io.BytesIO(image_bytes)) as im:
            w, h = im.size
            gray = im.convert("L").resize((128, 128), Image.Resampling.BILINEAR)
            stat = ImageStat.Stat(gray)
            mean_lum = float(stat.mean[0] or 0.0)
            std_lum = float(stat.stddev[0] or 0.0)
            edges = gray.filter(ImageFilter.FIND_EDGES)
            e_hist = edges.histogram()
            strong_edges = sum(e_hist[40:])
            edge_pct = round(strong_edges * 100.0 / max(1, sum(e_hist)), 1)
            ratio = round(w / max(1, h), 2)
            tone = "DARK_TECH" if mean_lum < 95 else ("CLEAN_BRIGHT" if mean_lum > 165 else "BALANCED_STUDIO")
            out.update(
                {
                    "width_px": w,
                    "height_px": h,
                    "aspect_ratio": ratio,
                    "is_square_1to1": abs(ratio - 1.0) <= 0.08,
                    "mean_luminance": round(mean_lum, 1),
                    "contrast_std": round(std_lum, 1),
                    "edge_density_proxy_pct": edge_pct,
                    "tone_class": tone,
                }
            )
    except Exception:
        pass
    return out


def classify_4stage_fault(
    *,
    spend_usd: float,
    impressions: int,
    link_clicks: int,
    ctr_pct: float,
    clean_visit_rate_pct: float | None,
    flagship_pct: float | None,
    b2b_score: float | None,
    checkouts: int,
    cashier_entries: int,
    paid_orders: int,
    stage1_spend_usd: float = 22.0,
    breakeven_cpa_usd: float = 100.0,
) -> dict[str, str]:
    """Canonical 4-stage funnel fault locator (`无法读取链接.pdf` P27 + `Ad Brain.pdf` P17–P20)."""
    # Stage 4: Cashier / payment drop shield (checkout/cashier present, payment conversion collapsed)
    chk_base = max(checkouts, cashier_entries)
    if chk_base >= 2 and paid_orders == 0:
        return {
            "fault_stage_code": "CASHIER_DROP_SHIELD",
            "fault_stage_cn": "④ 收银台掉单·勿杀素材",
            "fault_stage_detail_cn": f"已有 {chk_base} 次发起结账/进收银台但 0 笔实付，高度疑似支付通道风控或收银台体验掉单，严禁直接归咎素材关停。",
        }
    if paid_orders > 0:
        cpa = spend_usd / max(1, paid_orders)
        if cpa <= breakeven_cpa_usd:
            return {
                "fault_stage_code": "HEALTHY_SCALING",
                "fault_stage_cn": "✅ 漏斗健康·达标放量",
                "fault_stage_detail_cn": f"已出实付 {paid_orders} 单，单均实付成本 ${cpa:.1f} 低于预警线 ${breakeven_cpa_usd:.0f}，可保留核心基因稳步放量。",
            }
        return {
            "fault_stage_code": "PROFIT_PRESSURE",
            "fault_stage_cn": "⚠️ 有单超本·控本优化",
            "fault_stage_detail_cn": f"已出实付 {paid_orders} 单，但单均成本 ${cpa:.1f} 高于预警线 ${breakeven_cpa_usd:.0f}，需排查前端点击成本或客单阶梯。",
        }

    # Stage 2: Click -> Clean Visit drop (cloak / speed / bot traffic)
    if link_clicks >= 15 and clean_visit_rate_pct is not None and clean_visit_rate_pct < 75.0:
        return {
            "fault_stage_code": "CLOAK_OR_BOT",
            "fault_stage_cn": "② 进站损耗/斗篷异常",
            "fault_stage_detail_cn": f"点击进站洁净率仅 {clean_visit_rate_pct:.1f}%（<75% 红线），优先排查斗篷误杀、落地页测速或机房假点击。",
        }

    # Stage 1: Impression -> Click weak hook
    if impressions >= 400 and ctr_pct < 0.8:
        return {
            "fault_stage_code": "HOOK_WEAK",
            "fault_stage_cn": "① 前端钩子弱·低点击",
            "fault_stage_detail_cn": f"曝光 {impressions} 次但外链点击率仅 {ctr_pct:.2f}%（<0.8% 熔断线），首屏视觉主体与顶部痛点钩子未抓人。",
        }

    # Stage 3: High click / spend >= stage1 with 0 checkout (creative-to-store mismatch or low-tier traffic)
    if spend_usd >= stage1_spend_usd and chk_base == 0:
        persona_hint = ""
        if flagship_pct is not None and flagship_pct < 50.0:
            persona_hint = f"（高端设备仅占 {flagship_pct:.0f}%，偏低净值人群）"
        return {
            "fault_stage_code": "TRAFFIC_MISALIGNED",
            "fault_stage_cn": "③ 图站割裂/引流偏低质",
            "fault_stage_detail_cn": f"已花费 ${spend_usd:.2f} 且 0 结账{persona_hint}，需在素材首屏补齐 10-Vial 整盒规格、透明阶梯价与 99% COA 前置筛客。",
        }

    return {
        "fault_stage_code": "WARMING_OBSERVE",
        "fault_stage_cn": "⏳ 冷启动观察期",
        "fault_stage_detail_cn": f"当前累计花费 ${spend_usd:.2f}，样本尚未跑满止损/结算门槛，继续观察 48h 赛马与 24h 归因窗口。",
    }


def build_post_upload_joint_diagnosis(
    con: sqlite3.Connection,
    *,
    site_id: str,
    batch_id: str | None = None,
    settlement_dates_pt: list[str] | None = None,
    viewer_role: str = "BUYER",
    inserted_rows: int = 0,
    matched_creatives_count: int = 0,
    store_bridge_sync: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build instant deterministic Meta CSV x Independent Store N-Dim joint diagnosis right after upload."""
    reg = DynamicRegistry(con)
    site = reg.get_site(site_id) or {"site_id": site_id, "site_display_name": site_id}
    us_rule = reg.get_country_rule("US")
    stage1_spend = float(us_rule.get("stage1_spend_usd") or 22.0)
    be_cpa = float(dynamic_breakeven_cpa(reg, "US")["breakeven_cpa_usd"])

    dates = sorted([str(d)[:10] for d in (settlement_dates_pt or []) if d])
    start_pt = dates[0] if dates else None
    end_pt = dates[-1] if dates else None

    cited_ads = build_cited_ads(
        con,
        site_ids=[site_id],
        start_date_pt=start_pt,
        end_date_pt=end_pt,
        limit=60,
    )
    if not cited_ads:
        cited_ads = build_cited_ads(con, site_ids=[site_id], limit=40)

    cited_orders = build_cited_orders(
        con,
        viewer_role=viewer_role,
        site_ids=[site_id],
        start_date_pt=start_pt,
        end_date_pt=end_pt,
        breakeven_cpa_usd=be_cpa,
        limit=60,
    )
    if not cited_orders and not (start_pt or end_pt):
        cited_orders = build_cited_orders(con, viewer_role=viewer_role, site_ids=[site_id], breakeven_cpa_usd=be_cpa, limit=40)

    visitors = build_cited_visitors(con, site_ids=[site_id], start_date_pt=start_pt, end_date_pt=end_pt)
    if visitors["total_n"] == 0 and not (start_pt or end_pt):
        visitors = build_cited_visitors(con, site_ids=[site_id])

    # Aggregate Meta front-end metrics & attribution coverage
    tot_spend = round(sum(float(a["spend_usd"] or 0.0) for a in cited_ads), 2)
    tot_impr = sum(int(a["impressions"] or 0) for a in cited_ads)
    tot_clicks = sum(int(a["link_clicks"] or 0) for a in cited_ads)
    tot_lpv = sum(int(a["landing_page_views"] or 0) for a in cited_ads)
    tot_fb_ic = sum(int(a["checkouts_initiated"] or 0) for a in cited_ads)
    tot_fb_pur = sum(int(a["fb_purchases"] or 0) for a in cited_ads)
    avg_ctr = round(tot_clicks * 100.0 / tot_impr, 2) if tot_impr > 0 else 0.0
    avg_cpm = round(tot_spend * 1000.0 / tot_impr, 2) if tot_impr > 0 else 0.0
    bound_rows = sum(1 for a in cited_ads if normalize_attribution_mode(a.get("attribution_mode")) == "BOUND_VERIFIED")
    legacy_rows = len(cited_ads) - bound_rows

    # Aggregate Store back-end truth
    store_paid_orders = [o for o in cited_orders if str(o.get("payment_status") or "").upper() == "PAID"]
    store_unpaid_orders = [o for o in cited_orders if str(o.get("payment_status") or "").upper() != "PAID"]
    store_paid_cnt = len(store_paid_orders)
    store_paid_rev = round(sum(float(o.get("gross_paid_usd") or 0.0) for o in store_paid_orders), 2)
    capi_gap = store_paid_cnt - tot_fb_pur

    sf = visitors.get("store_funnel") or {}
    eff_clean_visits = int(sf.get("valid_visitors") or 0) or tot_lpv
    clean_visit_rate = (
        min(100.0, round(eff_clean_visits * 100.0 / tot_clicks, 1))
        if (tot_clicks > 0 and eff_clean_visits > 0)
        else None
    )
    eff_checkouts = max(tot_fb_ic, int(sf.get("checkout") or 0), len(cited_orders))
    eff_cashier = max(int(sf.get("cashier") or 0), len(cited_orders))
    cashier_pay_rate = round(store_paid_cnt * 100.0 / eff_cashier, 1) if eff_cashier > 0 else None

    overall_fault = classify_4stage_fault(
        spend_usd=tot_spend,
        impressions=tot_impr,
        link_clicks=tot_clicks,
        ctr_pct=avg_ctr,
        clean_visit_rate_pct=clean_visit_rate,
        flagship_pct=visitors.get("flagship_device_pct") if visitors["total_n"] > 0 else None,
        b2b_score=(visitors.get("tier_a") or {}).get("b2b_persona_score") if visitors["total_n"] > 0 else None,
        checkouts=eff_checkouts,
        cashier_entries=eff_cashier,
        paid_orders=store_paid_cnt,
        stage1_spend_usd=stage1_spend,
        breakeven_cpa_usd=be_cpa,
    )

    # Single-Source-of-Truth authoritative cumulative horse-race verdicts (prevents same-page contradiction!)
    from .horse_race_engine import build_horse_race_war_room

    war_cum = build_horse_race_war_room(reg, site_ids=[site_id], viewer_role=viewer_role)
    hr_by_cr: dict[str, dict[str, Any]] = {}
    for x in (
        (war_cum.get("tab1_personal_horse_race") or [])
        + (war_cum.get("tab3_main_and_legacy_winners") or [])
        + ((war_cum.get("tab4_falsified_and_archive") or {}).get("falsified_blacklist") or [])
    ):
        cid_k = x.get("global_cr_id")
        if cid_k and cid_k not in hr_by_cr:
            hr_by_cr[str(cid_k)] = x

    # Per-ad/creative actionable breakdown (top 10 by spend, day metrics aligned to [start_pt..end_pt], verdicts unified with horse_race_engine!)
    ad_diagnostics: list[dict[str, Any]] = []
    action_counts = {"STOP_BLEED": 0, "CASHIER_SHIELD": 0, "SCALE_WINNER": 0, "BIND_PROBE": 0}
    for a in cited_ads[:10]:
        cr_id = a.get("global_cr_id")
        cr_orders = [o for o in cited_orders if cr_id and o.get("global_cr_id") == cr_id]
        cr_paid = sum(1 for o in cr_orders if str(o.get("payment_status") or "").upper() == "PAID")
        cr_vis = (
            build_cited_visitors(con, global_cr_ids=[cr_id], start_date_pt=start_pt, end_date_pt=end_pt)
            if cr_id
            else None
        )
        cr_sf = (cr_vis or {}).get("store_funnel") or {}
        cr_clicks = int(a.get("link_clicks") or 0)
        cr_lpv = int(cr_sf.get("valid_visitors") or 0) or int(a.get("landing_page_views") or 0)
        cr_cvr_visit = min(100.0, round(cr_lpv * 100.0 / cr_clicks, 1)) if (cr_clicks > 0 and cr_lpv > 0) else None
        cr_chk = max(int(a.get("checkouts_initiated") or 0), int(cr_sf.get("checkout") or 0), len(cr_orders))
        cr_cash = max(int(cr_sf.get("cashier") or 0), len(cr_orders))
        cr_tot_paid = max(cr_paid, int(a.get("fb_purchases") or 0), int(cr_sf.get("orders") or 0))
        hr_card = hr_by_cr.get(str(cr_id)) if cr_id else None
        eff_be_cpa = float(hr_card.get("breakeven_cpa_usd") or be_cpa) if hr_card else be_cpa
        f = classify_4stage_fault(
            spend_usd=float(hr_card["spend_usd"]) if hr_card else float(a.get("spend_usd") or 0.0),
            impressions=int(a.get("impressions") or 0),
            link_clicks=cr_clicks,
            ctr_pct=float(a.get("ctr_pct") or 0.0),
            clean_visit_rate_pct=cr_cvr_visit,
            flagship_pct=(cr_vis or {}).get("flagship_device_pct") if (cr_vis and cr_vis["total_n"] > 0) else None,
            b2b_score=((cr_vis or {}).get("tier_a") or {}).get("b2b_persona_score") if (cr_vis and cr_vis["total_n"] > 0) else None,
            checkouts=int(hr_card.get("store_checkout") or cr_chk) if hr_card else cr_chk,
            cashier_entries=int(hr_card.get("store_cashier") or cr_cash) if hr_card else cr_cash,
            paid_orders=int(hr_card.get("paid_orders_cnt") or cr_tot_paid) if hr_card else cr_tot_paid,
            stage1_spend_usd=stage1_spend,
            breakeven_cpa_usd=eff_be_cpa,
        )
        is_operable = bool(a.get("is_operable", True))
        is_legacy = normalize_attribution_mode(a.get("attribution_mode")) == "LEGACY_UNBOUND"
        hr_verdict_code = str(hr_card.get("verdict_code") or "") if hr_card else ""
        hr_verdict_badge = str(hr_card.get("verdict_badge_cn") or "") if hr_card else ""
        hr_verdict_style = str(hr_card.get("verdict_style") or "") if hr_card else ""
        if not is_operable:
            next_act = "历史死户只读（仅提炼经验，勿操作）"
        elif is_legacy:
            next_act = "老站未绑码记录（新开计划请先领 ?cr=Cxxxx 链接）"
            action_counts["BIND_PROBE"] += 1
        elif hr_card:
            # 100% single-source-of-truth verdict synced with `老广告需要处理` & `计划与赛马表现`!
            next_act = str(hr_card.get("action_guide_cn") or hr_verdict_badge or "继续观察")
            if hr_verdict_code in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE"):
                action_counts["STOP_BLEED"] += 1
            elif hr_verdict_code == "GATEWAY_HOLD_PROTECT":
                action_counts["CASHIER_SHIELD"] += 1
            elif hr_verdict_code in ("CHAMPION_PROMOTE", "MAIN_SERVING"):
                action_counts["SCALE_WINNER"] += 1
        elif f["fault_stage_code"] == "CASHIER_DROP_SHIELD":
            next_act = "暂缓关停 · 优先排查收银台通道"
            action_counts["CASHIER_SHIELD"] += 1
        elif f["fault_stage_code"] in ("HOOK_WEAK", "TRAFFIC_MISALIGNED") and float(a.get("spend_usd") or 0.0) >= stage1_spend:
            next_act = "建议 00:15 PT 止损关停并进素材解析改优"
            action_counts["STOP_BLEED"] += 1
        elif f["fault_stage_code"] == "HEALTHY_SCALING":
            next_act = "达标赢家 · 保持或小步 +20% 扩量"
            action_counts["SCALE_WINNER"] += 1
        else:
            next_act = "继续观察跑满 48h 赛马窗"

        ad_diagnostics.append(
            {
                "ad_name": a.get("ad_name") or a.get("campaign_name") or "-",
                "global_cr_id": cr_id,
                "is_operable": is_operable,
                "attribution_mode": a.get("attribution_mode"),
                "spend_usd": a.get("spend_usd"),
                "cum_spend_usd": hr_card.get("spend_usd") if hr_card else a.get("spend_usd"),
                "cum_paid_orders": hr_card.get("paid_orders_cnt") if hr_card else cr_tot_paid,
                "cum_checkouts": hr_card.get("store_checkout") if hr_card else cr_chk,
                "hours_elapsed": hr_card.get("hours_elapsed") if hr_card else None,
                "breakeven_cpa_usd": eff_be_cpa,
                "cpm_usd": round(float(a["spend_usd"]) * 1000.0 / int(a["impressions"]), 2) if int(a.get("impressions") or 0) > 0 else 0.0,
                "ctr_pct": a.get("ctr_pct"),
                "frequency": a.get("frequency"),
                "clean_visits": cr_lpv,
                "clean_visit_rate_pct": cr_cvr_visit,
                "b2b_persona_score": ((cr_vis or {}).get("tier_a") or {}).get("b2b_persona_score") if (cr_vis and cr_vis["total_n"] > 0) else None,
                "checkouts": cr_chk,
                "paid_orders": cr_tot_paid,
                "fault_stage_code": f["fault_stage_code"],
                "fault_stage_cn": f["fault_stage_cn"],
                "verdict_code": hr_verdict_code or f["fault_stage_code"],
                "verdict_badge_cn": hr_verdict_badge or f["fault_stage_cn"],
                "verdict_style": hr_verdict_style,
                "next_action_cn": next_act,
            }
        )

    attribution_warning_cn = ""
    if cited_ads and bound_rows == 0:
        attribution_warning_cn = (
            f"本次导入的 {len(cited_ads)} 条广告均属于「老站未绑 ?cr=Cxxxx 追踪码」历史数据，无法逐图精确穿透到独立站 15 维访客与实付订单；"
            "接下来新开 1-1-1 ABO 测试组请务必先在【生成投放链接】领取专属链接，即可自动激活逐图联合归因与 AI 基因学习。"
        )
    elif legacy_rows > 0:
        attribution_warning_cn = f"当前窗口含 {bound_rows} 条精确归因计划与 {legacy_rows} 条老站未绑码记录（已自动隔离防污染）。"

    return {
        "site_id": site_id,
        "site_display_name": site.get("site_display_name") or site_id,
        "batch_id": batch_id,
        "date_range_pt": f"{start_pt} ~ {end_pt}" if (start_pt and end_pt) else "最近导入窗口",
        "inserted_rows": inserted_rows,
        "matched_creatives_count": matched_creatives_count,
        "store_bridge_sync": store_bridge_sync,
        "meta_summary": {
            "ads_count": len(cited_ads),
            "bound_verified_count": bound_rows,
            "legacy_unbound_count": legacy_rows,
            "spend_usd": tot_spend,
            "impressions": tot_impr,
            "cpm_usd": avg_cpm,
            "link_clicks": tot_clicks,
            "ctr_pct": avg_ctr,
            "fb_checkouts": tot_fb_ic,
            "fb_purchases": tot_fb_pur,
        },
        "store_summary": {
            "visitors_source_mode": visitors.get("source_mode"),
            "clean_visits": eff_clean_visits,
            "clean_visit_rate_pct": clean_visit_rate,
            "tier_s": visitors.get("tier_s"),
            "tier_a": visitors.get("tier_a"),
            "tier_b": visitors.get("tier_b"),
            "tier_c_tech_alerts": visitors.get("tier_c_tech_alerts") or [],
            "store_funnel": sf,
            "store_paid_orders": store_paid_cnt,
            "store_unpaid_checkouts": len(store_unpaid_orders),
            "store_paid_revenue_usd": store_paid_rev,
            "cashier_pay_rate_pct": cashier_pay_rate,
            "capi_gap_orders": capi_gap,
            "visitors_note_cn": visitors.get("note_cn"),
        },
        "overall_fault": overall_fault,
        "action_counts": action_counts,
        "attribution_warning_cn": attribution_warning_cn,
        "ad_diagnostics": ad_diagnostics,
        "breakeven_cpa_usd": round(be_cpa, 2),
        "epistemic_note_cn": ANDROMEDA_EPISTEMIC_CHARTER_CN,
    }


def generate_post_upload_ai_verdict(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    site_id: str,
    batch_id: str | None = None,
    settlement_dates_pt: list[str] | None = None,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    """Generate real LLM multi-dimensional Meta x Store AI verdict right after CSV upload (graceful deterministic fallback)."""
    diag = build_post_upload_joint_diagnosis(
        con,
        site_id=site_id,
        batch_id=batch_id,
        settlement_dates_pt=settlement_dates_pt,
        viewer_role=viewer_role,
    )
    ms = diag["meta_summary"]
    ss = diag["store_summary"]
    fault = diag["overall_fault"]

    # Deterministic baseline markdown (always ready even without LLM key)
    lines = [
        f"### 1. 联合体检总判定：{fault['fault_stage_cn']}",
        f"- **Meta 前端**：共 {ms['ads_count']} 条记录，花费 `${ms['spend_usd']:.2f}`，CPM `${ms['cpm_usd']:.2f}`，外链点击 `{ms['link_clicks']}`（CTR `{ms['ctr_pct']}%`）。",
        f"- **独立站后端**：实付 `{ss['store_paid_orders']}` 单（实收 `${ss['store_paid_revenue_usd']:.2f}`），未付结账 `{ss['store_unpaid_checkouts']}` 笔，CAPI 实付差值 `{ss['capi_gap_orders']:+d}` 单；访客画像：{ss['visitors_note_cn']}。",
        f"- **核心瓶颈定位**：{fault['fault_stage_detail_cn']}",
    ]
    if diag["attribution_warning_cn"]:
        lines.append(f"- **归因完备度提醒**：{diag['attribution_warning_cn']}")
    if ss["tier_c_tech_alerts"]:
        lines.append("- **独立站前端兼容报警（请技术排查，勿误杀素材）**：" + "；".join(a["message_cn"] for a in ss["tier_c_tech_alerts"][:2]))
    lines.append("### 2. 立刻可执行的 3 个动作")
    if diag["action_counts"]["CASHIER_SHIELD"] > 0:
        lines.append(f"1. **先保素材查通道**：有 {diag['action_counts']['CASHIER_SHIELD']} 条计划有结账 0 实付，先排查收银台支付成功率，不要误杀。")
    if diag["action_counts"]["STOP_BLEED"] > 0:
        lines.append(f"2. **及时止血改图**：有 {diag['action_counts']['STOP_BLEED']} 条计划超标空烧，建议在 00:15 PT 关停并送入【素材解析与改优】对照赢家改图。")
    if diag["action_counts"]["SCALE_WINNER"] > 0:
        lines.append(f"3. **稳步扩量赢家**：有 {diag['action_counts']['SCALE_WINNER']} 条达标赢家计划，可小步 +20% 预算或做异构新拍防衰减。")
    if sum(diag["action_counts"].values()) == 0:
        lines.append("1. 当前无触发硬止损的在投活户计划；如准备上新测试，请严格按 **1 组 = 1 图等预算 ABO** 并先领 `?cr=Cxxxx` 追踪链接，跑满 48h 赛马窗后再结算。")
    fallback_md = "\n".join(lines)

    router = LLMRouter(settings)
    if router.public_status()["active"]:
        sys_p = (
            "你是跨境多肽独立站投放总监。用户刚刚上传了最新 Meta 广告报表并同步了独立站真值。\n"
            "请结合【Meta 前端指标 + 独立站真实访客质量（设备/地区/语言/浏览深度） + 站内实付/收银台掉单/CAPI 差值】输出一份精炼、直击要害的中文研判（Markdown，约 300~450 字）：\n"
            "1. **四段式核心病灶定位**（明确指出卡在①钩子、②进站/斗篷、③图站/客群错配、还是④收银台掉单）；\n"
            "2. **具体计划处理建议**（严禁对已封禁/停用的历史死户下达关停或调预算指令）；\n"
            "3. **给下一轮素材拍摄与选品的 2 条反哺建议**。\n"
            "【单一真值一致性铁律（最高优先级）】`ad_diagnostics` 中每条素材的 `verdict_badge_cn`、`cum_spend_usd`（累计花费）、`hours_elapsed`（真实跑龄）、`breakeven_cpa_usd`（该素材所属国家预警线）与 `next_action_cn` 均来自系统唯一权威赛马引擎（与同页上方「老广告需要处理」和「计划与赛马表现」100% 同源）。你的处理建议**必须严格服从每条素材的 `verdict_badge_cn` 与 `next_action_cn`**：严禁对已判「建议关停」的老图改口说「继续观察/跑满48h」，也严禁对「48h 保护期 / 有进结账待出单 / 成本偏贵」的计划擅自喊「立即关停」或「立即扩量」；引用花费时须明确区分「当日花费」与「累计花费」。\n"
            "文案铁律：全程说人话，严禁输出任何抽象字母分级（如 S级/A级/B级/C级）或自造评分（如 B2B 50分、纯度 22.5分），只用真实业务数字说话（金额保留两位小数）；不泄露字段名；如推断涉及 Meta 算法检索/精排黑箱机制，必须标注【业务工作假设】；绝不伪造数据。"
        )
        ai_txt = router.generate_text(
            f"请对以下【Meta × 独立站】刚上传的联合数据做多维研判：\n{json.dumps(scrub_pii_payload(diag), ensure_ascii=False)}",
            system_prompt=sys_p,
            use_pro=False,
            reasoning_effort=None,
        )
        if ai_txt and len(ai_txt.strip()) >= 50:
            return {
                "ok": True,
                "ai_powered": True,
                "model_used": router.public_status().get("model"),
                "verdict_md": ai_txt.strip(),
                "diagnosis": diag,
            }

    return {
        "ok": True,
        "ai_powered": False,
        "model_used": "deterministic_joint_engine",
        "verdict_md": fallback_md,
        "diagnosis": diag,
    }


def build_gene_learning_flywheel_summary(
    con: sqlite3.Connection,
    *,
    site_ids: list[str] | None = None,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    """Build transparent Result-to-Process Gene Learning Flywheel dashboard payload (`Ad Brain.pdf` P10–P22)."""
    is_admin = str(viewer_role or "").upper() == "ADMIN"

    # 1. Empirical Bayes Slot Posteriors (`creative_slot_posteriors`)
    post_rows = con.execute(
        """
        SELECT slot_key, hierarchy_level, country_code, hook_tag, selling_point_tag,
               landing_type, sku_bundle_tier, settled_runs_n, profitable_wins_n,
               vso_total_cnt, paid_orders_cnt, realized_cps_usd, cash_poas_ratio,
               prior_mean, alpha_post, beta_post, adlib_longevity_boost, voc_demand_boost,
               last_recomputed_at
        FROM creative_slot_posteriors
        WHERE hierarchy_level IN (1, 2)
        ORDER BY settled_runs_n DESC, cash_poas_ratio DESC, (alpha_post / (alpha_post + beta_post)) DESC
        """
    ).fetchall()

    # Compute baseline mean win rate across slots for Within-Site/Global Lift display
    lvl1_settled = sum(float(r["settled_runs_n"] or 0.0) for r in post_rows if int(r["hierarchy_level"] or 1) == 1)
    lvl2_settled = sum(float(r["settled_runs_n"] or 0.0) for r in post_rows if int(r["hierarchy_level"] or 1) == 2)
    effective_settled_runs = round(max(lvl1_settled, lvl2_settled), 1)

    baseline_win_rate = 0.30
    slots_out: list[dict[str, Any]] = []
    for r in post_rows:
        a = float(r["alpha_post"] or 1.5)
        b = float(r["beta_post"] or 3.5)
        post_mean = a / max(0.01, a + b)
        lift = round(post_mean / max(0.05, baseline_win_rate), 2)
        item = {
            "slot_key": r["slot_key"],
            "hierarchy_level": int(r["hierarchy_level"] or 1),
            "country_code": r["country_code"],
            "hook_tag": r["hook_tag"],
            "selling_point_tag": r["selling_point_tag"],
            "settled_runs_n": round(float(r["settled_runs_n"] or 0.0), 1),
            "profitable_wins_n": round(float(r["profitable_wins_n"] or 0.0), 1),
            "paid_orders_cnt": int(r["paid_orders_cnt"] or 0),
            "shrunk_win_rate_pct": round(post_mean * 100.0, 1),
            "relative_lift": lift,
            **({"cash_poas_ratio": round(float(r["cash_poas_ratio"] or 0.0), 2)} if is_admin else {}),
            "realized_cps_usd": round(float(r["realized_cps_usd"]), 2) if r["realized_cps_usd"] is not None else None,
            "adlib_longevity_boost": round(float(r["adlib_longevity_boost"] or 0.0), 3),
            "voc_demand_boost": round(float(r["voc_demand_boost"] or 0.0), 3),
        }
        slots_out.append(item)

    # 2. Contrastive Winner vs Pitfall Vault (`contrastive_case_vault`)
    case_clauses: list[str] = []
    case_params: list[Any] = []
    if not is_admin and site_ids is not None:
        if site_ids:
            case_clauses.append(f"site_id IN ({','.join('?' * len(site_ids))})")
            case_params.extend(site_ids)
        else:
            case_clauses.append("1 = 0")
    case_where = ("WHERE " + " AND ".join(case_clauses)) if case_clauses else ""
    case_rows = con.execute(
        f"""
        SELECT case_id, source_cr_id, site_id, country_code, polarity, hook_tag, selling_point_tag,
               camera_angle_tag, scene_carrier_tag, cash_poas_ratio, realized_cps_usd,
               failure_stage, attribution_mode, title_cn, lesson_summary_cn, updated_at
        FROM contrastive_case_vault
        {case_where}
        ORDER BY polarity DESC, cash_poas_ratio DESC, updated_at DESC
        LIMIT 24
        """,
        case_params,
    ).fetchall()
    def _scrub_case(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        if not is_admin:
            item.pop("cash_poas_ratio", None)
        return item

    winners = [_scrub_case(r) for r in case_rows if str(r["polarity"] or "").upper() == "POSITIVE_WINNER"]
    pitfalls = [_scrub_case(r) for r in case_rows if str(r["polarity"] or "").upper() != "POSITIVE_WINNER"]

    # 3. Pre-Launch Rubric Calibration Weights (`scoring_rubric_weights`)
    rubric_rows = [
        {
            "feature_key": r["feature_key"],
            "feature_category": r["feature_category"],
            "description_cn": r["description_cn"],
            "initial_weight": round(float(r["initial_weight"] or 0.0), 1),
            "active_weight": round(float(r["active_weight"] or 0.0), 1),
            "proposed_weight": round(float(r["proposed_weight"] or 0.0), 1),
            "empirical_n": int(r["empirical_n"] or 0),
            "empirical_win_rate": round(float(r["empirical_win_rate"]) * 100.0, 1) if r["empirical_win_rate"] is not None else None,
            "lift_vs_baseline": round(float(r["lift_vs_baseline"] or 1.0), 2),
        }
        for r in con.execute(
            "SELECT * FROM scoring_rubric_weights ORDER BY active_weight DESC, feature_key ASC"
        ).fetchall()
    ]

    # 4. Learning Phase Milestone (`Ad Brain.pdf` P12–P16)
    if effective_settled_runs >= 150:
        phase_code = "PHASE_C_ML_RANKING_READY"
        phase_label_cn = "Phase C · 可解释排序模型就绪（≥150 套干净异构样本）"
        phase_desc_cn = "已跨过 150 套干净异构样本门槛，支持 Union-Find 防泄漏分组 + Walk-Forward 时序交叉验证的轻量排序模型与自动打分卡重校准。"
        next_milestone = 200
    elif effective_settled_runs >= 50:
        phase_code = "PHASE_B_BAYES_CONVERGING"
        phase_label_cn = "Phase B · 贝叶斯后验收敛与半自动校准期（50~149 套）"
        phase_desc_cn = "L1 × L2B 经验贝叶斯槽位后验开始稳定分化，支持结合 Spearman 相关性审批微调打分卡权重；继续累积异构样本冲刺 150 套统计排序线。"
        next_milestone = 150
    else:
        phase_code = "PHASE_A_COLD_START"
        phase_label_cn = f"Phase A · 冷启动积累期（当前 {effective_settled_runs:.0f}/50 套干净结算）"
        phase_desc_cn = "干净结算样本尚不足 50 套，人工先验权重处于防过拟合冻结保护状态；系统当前依靠合规硬门禁 + 外部长寿库先验 + S/A 级访客防骗筛客 + 80/20 探索积累样本。"
        next_milestone = 50

    progress_pct = round(min(100.0, effective_settled_runs * 100.0 / max(1, next_milestone)), 1)

    return {
        "ok": True,
        "phase_code": phase_code,
        "phase_label_cn": phase_label_cn,
        "phase_desc_cn": phase_desc_cn,
        "effective_settled_runs": effective_settled_runs,
        "next_milestone_runs": next_milestone,
        "progress_pct": progress_pct,
        "winners_cases_count": len(winners),
        "pitfalls_cases_count": len(pitfalls),
        "slot_posteriors": [s for s in slots_out if s["hierarchy_level"] == 2][:16] or slots_out[:12],
        "level1_hook_posteriors": [s for s in slots_out if s["hierarchy_level"] == 1][:10],
        "contrastive_winners": winners[:6],
        "contrastive_pitfalls": pitfalls[:6],
        "rubric_weights": rubric_rows,
        "epistemic_charter_cn": ANDROMEDA_EPISTEMIC_CHARTER_CN,
    }
