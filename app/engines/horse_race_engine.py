"""Dual-Leaderboard Creative Horse-Racing Engine, Cold-Start/Legacy Cohort Isolation Protocol,
14-D Visitor S/A-Tier Purification & Promotion State Machine (`app/engines/horse_race_engine.py`).

Core Guarantees:
1. Outbound CTR & Click-to-Visit Rate have STRICTLY 0% positive weight in both `Score_Personal` and `Score_Global`
   (used solely as `<0.8%` 24h early fuse and `<75%` cloak/link speed sentinel).
2. Session-deduplicated `Clean_Visits` with S-tier datacenter/proxy/bot scrubbing; displayed `clean_visit_rate_pct`
   is strictly capped at `<= 100.0%` (`raw_visit_rate_pct` retained only for diagnostic hover tooltip).
3. Qualified high-intent actions `I_i = dedup_ic + qualified_wholesale_wa`, `CPQI = spend / I_i` (target `$35`),
   site dynamic prior `mu_s` (`tau_site = $300`, cold-start anchor `mu_0 = 100 / 35 = 2.857`), and empirical Bayes
   shrinkage `lambda_hat_i` (`tau = $50`) + A-tier 14-D `B2B_Persona_Score` (`25%` weight).
4. Strict 4-cohort isolation (`standard_abo` | `legacy_winner` | `legacy_falsified` | `legacy_unverified`):
   `legacy_unverified` (unbound wild ads, off-target geos like `HK`, `< $25` early stops) NEVER contaminates `mu_s` or AI win rates.
5. Falsified / blacklisted creatives (`FALSIFIED_STOP`, `EARLY_LOW_CTR_FUSE`, `legacy_falsified`, `BLACKLISTED`)
   strictly forbid `can_remix` both in UI and backend API (`HTTP 400`).
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..ingestors.store_sync import is_bot_or_datacenter_visit
from ..utils.image_hash import compute_bytes_md5_and_phash
from ..utils.tz_clock import account_day_utc_window, is_legacy_plus8_timezone, today_pt_str
from .evidence_builder import (
    build_cited_ads,
    build_cited_orders,
    build_cited_visitors,
    build_cited_wa_inquiries,
    make_evidence_trace,
)
from .margin_and_breakeven import dynamic_breakeven_cpa

# ---- L1 & L2B Canonical Peptide Feature Dictionaries ----

L1_PRODUCT_LINES = [
    "多肽工厂全目录",
    "冻干瓶组合套盒",
    "高纯度定制批发",
    "代谢与修复专项",
]

L1_OFFER_STRUCTURES = [
    "阶梯批发报价",
    "首单试样包",
    "免邮/包清关门槛",
    "纯工厂实力背书",
]

L1_TARGET_TIERS = [
    "诊所/实验室 B2B",
    "批发二道经销商",
    "C端零售自用",
]

L2B_PRODUCT_DISPLAYS = [
    "单瓶特写",
    "10支盒装矩阵",
    "仓库整箱货架",
    "纯文字信息卡",
]

L2B_SCENE_SETTINGS = [
    "无菌实验室台",
    "美仓打包物流箱",
    "HPLC-COA检测谱图",
    "纯色科技底",
]

L2B_LAYOUT_TYPES = [
    "中心主视觉",
    "上下背书条",
    "阶梯价目表",
    "痛点分栏对照",
]

L2B_SELLING_POINTS = [
    "美仓隔日达",
    "99%+纯度COA",
    "免海关扣货",
    "批量阶梯返点",
    "WhatsApp直连",
]


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, val))


def _parse_iso_utc(ts: str | None) -> datetime:
    if not ts:
        return datetime.now(timezone.utc)
    s = str(ts).strip()
    try:
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            return datetime.fromisoformat(s + "T00:00:00+00:00")
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def compute_image_color_signature(image_bytes: bytes) -> list[float]:
    """Compute a normalized 48-float quadrant RGB signature to detect trivial 2% color-temp/crop fake washes."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as im:
            rgb = im.convert("RGB").resize((32, 32), Image.Resampling.BILINEAR)
            vec: list[float] = []
            for qy in (0, 16):
                for qx in (0, 16):
                    sub = rgb.crop((qx, qy, qx + 16, qy + 16))
                    hist = sub.histogram()  # 768 bins (256 R + 256 G + 256 B)
                    for ch in range(3):
                        ch_bins = hist[ch * 256 : (ch + 1) * 256]
                        for b in range(4):
                            vec.append(sum(ch_bins[b * 64 : (b + 1) * 64]) / 256.0)
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            return [round(v / norm, 5) for v in vec]
    except Exception:
        return []


def color_signature_similarity(sig_a: list[float] | None, sig_b: list[float] | None) -> float:
    if not sig_a or not sig_b or len(sig_a) != len(sig_b):
        return 0.0
    dot = sum(a * b for a, b in zip(sig_a, sig_b))
    na = math.sqrt(sum(a * a for a in sig_a)) or 1.0
    nb = math.sqrt(sum(b * b for b in sig_b)) or 1.0
    return round(max(0.0, min(1.0, dot / (na * nb))), 4)


def infer_l1_and_l2b_features(
    primary_text: str,
    headline_text: str = "",
    *,
    l1_overrides: dict[str, str | None] | None = None,
    ai_l2b: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Infer deterministic or AI-assisted L1 business truth + L2B 4-slot visual structure."""
    blob = f"{primary_text or ''} {headline_text or ''}".lower()
    ov = l1_overrides or {}
    ai = ai_l2b or {}

    # L1 defaults if not explicitly chosen by buyer
    if ov.get("l1_product_line") in L1_PRODUCT_LINES:
        prod_line = str(ov["l1_product_line"])
    elif any(k in blob for k in ("custom", "synthesis", "bulk", "wholesale")):
        prod_line = "高纯度定制批发"
    elif any(k in blob for k in ("kit", "10-vial", "10 vials", "10vials")):
        prod_line = "冻干瓶组合套盒"
    elif any(k in blob for k in ("wide range", "catalog", "selection", "manufacturer", "factory")):
        prod_line = "多肽工厂全目录"
    else:
        prod_line = "代谢与修复专项"

    if ov.get("l1_offer_structure") in L1_OFFER_STRUCTURES:
        offer_struct = str(ov["l1_offer_structure"])
    elif any(k in blob for k in ("tier", "wholesale", "% off", "save ", "bulk")):
        offer_struct = "阶梯批发报价"
    elif any(k in blob for k in ("free shipping", "customs", "delivery", "5-8 day")):
        offer_struct = "免邮/包清关门槛"
    elif any(k in blob for k in ("starter", "trial", "sample")):
        offer_struct = "首单试样包"
    else:
        offer_struct = "纯工厂实力背书"

    if ov.get("l1_target_tier") in L1_TARGET_TIERS:
        target_tier = str(ov["l1_target_tier"])
    elif any(k in blob for k in ("wholesale", "distributor", "resell", "layers between you and the manufacturer")):
        target_tier = "批发二道经销商"
    elif any(k in blob for k in ("research", "lab", "clinic", "coa", "hplc")):
        target_tier = "诊所/实验室 B2B"
    else:
        target_tier = "诊所/实验室 B2B"

    concept_id = str(ov.get("concept_id") or "").strip()
    if not concept_id:
        slug = hashlib.md5(f"{prod_line}|{offer_struct}|{target_tier}".encode("utf-8")).hexdigest()[:6].upper()
        concept_id = f"CPT_{slug}"

    # L2B 4 slots
    p_disp = ai.get("product_display") if ai.get("product_display") in L2B_PRODUCT_DISPLAYS else None
    if not p_disp:
        if any(k in blob for k in ("warehouse", "stock", "bulk", "layers")):
            p_disp = "仓库整箱货架"
        elif any(k in blob for k in ("10-vial", "10 vials", "kit", "selection", "range")):
            p_disp = "10支盒装矩阵"
        else:
            p_disp = "单瓶特写"

    scene = ai.get("scene_setting") if ai.get("scene_setting") in L2B_SCENE_SETTINGS else None
    if not scene:
        if any(k in blob for k in ("hplc", "coa", "99%", "verified")):
            scene = "HPLC-COA检测谱图"
        elif any(k in blob for k in ("cold", "warehouse", "delivery", "dispatch")):
            scene = "美仓打包物流箱"
        elif any(k in blob for k in ("factory", "lab", "research", "manufacturer")):
            scene = "无菌实验室台"
        else:
            scene = "纯色科技底"

    layout = ai.get("layout_type") if ai.get("layout_type") in L2B_LAYOUT_TYPES else None
    if not layout:
        if any(k in blob for k in ("% off", "save", "pricing", "tier")):
            layout = "阶梯价目表"
        elif any(k in blob for k in ("layers", "stop paying", "vs")):
            layout = "痛点分栏对照"
        elif any(k in blob for k in ("coa", "hplc", "verified")):
            layout = "上下背书条"
        else:
            layout = "中心主视觉"

    ai_pts = [p for p in (ai.get("selling_points") or []) if p in L2B_SELLING_POINTS]
    if not ai_pts:
        if any(k in blob for k in ("5-8 day", "us warehouse", "fast", "delivery", "dispatch")):
            ai_pts.append("美仓隔日达")
        if any(k in blob for k in ("99%", "coa", "hplc", "purity")):
            ai_pts.append("99%+纯度COA")
        if any(k in blob for k in ("discreet", "customs", "direct")):
            ai_pts.append("免海关扣货")
        if any(k in blob for k in ("wholesale", "% off", "save", "bulk")):
            ai_pts.append("批量阶梯返点")
        if any(k in blob for k in ("whatsapp", "connect directly", "inquiries")):
            ai_pts.append("WhatsApp直连")
        if not ai_pts:
            ai_pts = ["99%+纯度COA", "美仓隔日达"]

    return {
        "concept_id": concept_id,
        "l1_product_line": prod_line,
        "l1_offer_structure": offer_struct,
        "l1_target_tier": target_tier,
        "l2b_product_display": p_disp,
        "l2b_scene_setting": scene,
        "l2b_layout_type": layout,
        "l2b_selling_points": ai_pts[:4],
    }


# ---- S-Tier & A-Tier 14-D Visitor Persona Purifier ----

def _visitor_local_hour(visited_at_gmt: str | None, timezone_str: str | None) -> int:
    dt_utc = _parse_iso_utc(visited_at_gmt)
    tz_name = str(timezone_str or "").strip()
    if tz_name:
        try:
            return dt_utc.astimezone(ZoneInfo(tz_name)).hour
        except Exception:
            pass
    # Default fold to US Eastern Standard Time (`UTC-5`, EST 08:00-18:00 clinic/lab business hours)
    return dt_utc.astimezone(timezone(timedelta(hours=-5))).hour


def compute_visitor_sa_by_creative(
    con: sqlite3.Connection,
    site_ids: list[str] | None = None,
    *,
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Compute S-tier session-deduplicated `clean_visits` + A-tier `B2B_Persona_Score` (`0~100`) per `global_cr_id`."""
    clauses = ["global_cr_id IS NOT NULL"]
    params: list[Any] = []
    if site_ids is not None:
        if not site_ids:
            return {}
        clauses.append(f"site_id IN ({','.join('?' * len(site_ids))})")
        params.extend(site_ids)
    if start_date_pt:
        clauses.append("COALESCE(settlement_date_pt, substr(visited_at_gmt, 1, 10)) >= ?")
        params.append(start_date_pt)
    if end_date_pt:
        clauses.append("COALESCE(settlement_date_pt, substr(visited_at_gmt, 1, 10)) <= ?")
        params.append(end_date_pt)

    rows = con.execute(
        f"""
        SELECT visit_id, click_session_id, site_id, global_cr_id, visited_at_gmt, timezone_str,
               os_name, device_model_raw, browser_name, device_tier_inferred, device_type,
               country_code, isp_name, ip_type, funnel_stage, page_views_count,
               dwell_seconds, viewed_catalog, is_bot_or_datacenter
        FROM visitor_profiles_14d
        WHERE {' AND '.join(clauses)}
        ORDER BY visited_at_gmt ASC
        """,
        params,
    ).fetchall()

    by_cr: dict[str, dict[str, Any]] = {}
    for r in rows:
        cr_id = r["global_cr_id"]
        sess_key = str(r["click_session_id"] or r["visit_id"]).strip()
        b = by_cr.setdefault(
            cr_id,
            {
                "raw_hits": 0,
                "bot_filtered_hits": 0,
                "sessions": {},
                "checkout_sessions": set(),
            },
        )
        b["raw_hits"] += 1
        is_bot = bool(r["is_bot_or_datacenter"]) or is_bot_or_datacenter_visit(
            r["ip_type"], r["isp_name"], r["browser_name"]
        )
        if is_bot:
            b["bot_filtered_hits"] += 1
            continue

        stage = str(r["funnel_stage"] or "Browse")
        if stage in ("Checkout", "Paid"):
            b["checkout_sessions"].add(sess_key)

        prev = b["sessions"].get(sess_key)
        pv = int(r["page_views_count"] or 1)
        dwell = int(r["dwell_seconds"] if r["dwell_seconds"] is not None else (25 if pv >= 2 else 6))
        vcat = bool(r["viewed_catalog"]) if r["viewed_catalog"] is not None else (pv >= 2 or stage in ("ViewContent", "Catalog", "Cart", "Checkout", "Paid"))
        if prev is None:
            b["sessions"][sess_key] = {
                "visited_at_gmt": r["visited_at_gmt"],
                "timezone_str": r["timezone_str"],
                "os_name": str(r["os_name"] or ""),
                "device_model_raw": str(r["device_model_raw"] or ""),
                "device_tier": str(r["device_tier_inferred"] or ""),
                "device_type": str(r["device_type"] or ""),
                "funnel_stage": stage,
                "page_views": pv,
                "dwell_seconds": dwell,
                "viewed_catalog": vcat,
            }
        else:
            prev["page_views"] = max(prev["page_views"], pv)
            prev["dwell_seconds"] = max(prev["dwell_seconds"], dwell)
            prev["viewed_catalog"] = prev["viewed_catalog"] or vcat
            if stage in ("Cart", "Checkout", "Paid"):
                prev["funnel_stage"] = stage

    out: dict[str, dict[str, Any]] = {}
    for cr_id, b in by_cr.items():
        sess_list = list(b["sessions"].values())
        n = len(sess_list)
        if n == 0:
            out[cr_id] = {
                "has_probe_data": False,
                "raw_hits": b["raw_hits"],
                "bot_filtered_hits": b["bot_filtered_hits"],
                "clean_visits": 0,
                "probe_checkout_sessions": 0,
                "b2b_persona_score": 50.0,
                "work_hours_pct": None,
                "office_flagship_pct": None,
                "catalog_dwell_pct": None,
                "persona_status": "PENDING_PROBE",
                "persona_badge_cn": "画像待接入 (默认50分)",
            }
            continue

        work_n = 0
        high_term_n = 0
        cheap_android_bounce_n = 0
        catalog_n = 0

        for s in sess_list:
            hr = _visitor_local_hour(s["visited_at_gmt"], s["timezone_str"])
            if 8 <= hr < 18:
                work_n += 1

            os_low = s["os_name"].lower()
            dtype_low = s["device_type"].lower()
            model_low = s["device_model_raw"].lower()
            tier = s["device_tier"]

            is_desktop_office = any(k in os_low for k in ("windows", "mac", "macos", "os x")) or dtype_low in ("desktop", "pc")
            is_ios_flagship = ("ios" in os_low or "iphone" in model_low or "ipad" in model_low) and (
                tier == "TIER_1_FLAGSHIP" or any(k in model_low for k in ("pro", "15", "16", "ipad"))
            )
            if is_desktop_office or is_ios_flagship:
                high_term_n += 1

            is_bounce = s["dwell_seconds"] < 8 or (s["page_views"] <= 1 and not s["viewed_catalog"] and s["funnel_stage"] in ("Browse", "Bounce"))
            if "android" in os_low and tier in ("TIER_3_BUDGET", "LOW_END") and is_bounce:
                cheap_android_bounce_n += 1

            if not is_bounce and (s["viewed_catalog"] or s["page_views"] >= 2 or s["funnel_stage"] in ("ViewContent", "Catalog", "Cart", "Checkout", "Paid")):
                catalog_n += 1

        work_ratio = work_n / n
        office_ratio = high_term_n / n
        cheap_bounce_ratio = cheap_android_bounce_n / n
        catalog_ratio = catalog_n / n

        # 1) US clinic/lab daytime alignment: >=65% gets full 40 pts
        work_pts = min(40.0, (work_ratio / 0.65) * 40.0)
        # 2) Office PC/Mac + iOS flagship share: >=70% gets full 40 pts, cheap Android bounce penalized
        office_pts = max(0.0, min(40.0, (office_ratio / 0.70) * 40.0 - cheap_bounce_ratio * 14.0))
        # 3) Catalog ViewContent & non-bounce dwell: >=60% gets full 20 pts
        cat_pts = min(20.0, (catalog_ratio / 0.60) * 20.0)

        persona_score = round(_clamp(work_pts + office_pts + cat_pts, 0.0, 100.0), 1)
        w_pct = round(work_ratio * 100.0, 1)
        o_pct = round(office_ratio * 100.0, 1)
        c_pct = round(catalog_ratio * 100.0, 1)

        if persona_score >= 65.0:
            badge = f"🟢 画像 {persona_score:.0f}分（美东白天{w_pct:.0f}% · PC/iOS {o_pct:.0f}%）"
        elif persona_score < 40.0:
            badge = f"🟡 画像 {persona_score:.0f}分（夜间/低潜偏高 · 白天仅{w_pct:.0f}%）"
        else:
            badge = f"🔵 画像 {persona_score:.0f}分（白天{w_pct:.0f}% · PC/iOS {o_pct:.0f}%）"

        out[cr_id] = {
            "has_probe_data": True,
            "raw_hits": b["raw_hits"],
            "bot_filtered_hits": b["bot_filtered_hits"],
            "clean_visits": n,
            "probe_checkout_sessions": len(b["checkout_sessions"]),
            "b2b_persona_score": persona_score,
            "work_hours_pct": w_pct,
            "office_flagship_pct": o_pct,
            "catalog_dwell_pct": c_pct,
            "persona_status": "ACTIVE",
            "persona_badge_cn": badge,
        }
    return out


# ---- High-Intent Aggregator (`I_i = dedup_ic + qualified_wholesale_wa`) & Orders ----

def _aggregate_orders_and_wa_by_creative(
    reg: DynamicRegistry,
    site_ids: list[str] | None = None,
    *,
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return `(by_creative_map, by_site_14d_clean_map)` for 24h-deduped checkouts, paid orders, VIP orders, and qualified WA."""
    ord_clauses = ["is_internal_test = 0", "attributed_cr_id IS NOT NULL"]
    ord_params: list[Any] = []
    if site_ids is not None:
        if site_ids:
            ord_clauses.append(f"site_id IN ({','.join('?' * len(site_ids))})")
            ord_params.extend(site_ids)
        else:
            return {}, {}
    if start_date_pt:
        ord_clauses.append("COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) >= ?")
        ord_params.append(start_date_pt)
    if end_date_pt:
        ord_clauses.append("COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) <= ?")
        ord_params.append(end_date_pt)

    ord_rows = reg.con.execute(
        f"""
        SELECT order_id, site_id, attributed_cr_id, customer_hash, country_code,
               payment_status, gross_paid_usd, acct_net_profit_usd, created_at_gmt, settlement_date_pt
        FROM unified_orders
        WHERE {' AND '.join(ord_clauses)}
        ORDER BY created_at_gmt ASC
        """,
        ord_params,
    ).fetchall()

    last_chk_dt: dict[tuple[str, str], datetime] = {}
    paid_seen: set[tuple[str, str]] = set()
    by_cr: dict[str, dict[str, Any]] = {}

    for r in ord_rows:
        cr_id = r["attributed_cr_id"]
        chash = r["customer_hash"]
        dt = _parse_iso_utc(r["created_at_gmt"])
        amt = float(r["gross_paid_usd"] or 0.0)
        b = by_cr.setdefault(
            cr_id,
            {
                "dedup_ic_cnt": 0,
                "paid_orders_cnt": 0,
                "paid_revenue_usd": 0.0,
                "paid_profit_usd": 0.0,
                "max_single_order_usd": 0.0,
                "vip_400_orders_cnt": 0,
                "vip_600_orders_cnt": 0,
                "qualified_wa_cnt": 0,
                "vip_wa_cnt": 0,
            },
        )
        dk = (cr_id, chash)
        prev = last_chk_dt.get(dk)
        is_new_24h = prev is None or (dt - prev).total_seconds() >= 86400
        if is_new_24h:
            b["dedup_ic_cnt"] += 1
            last_chk_dt[dk] = dt

        if r["payment_status"] == "PAID":
            if dk not in paid_seen or is_new_24h:
                b["paid_orders_cnt"] += 1
                paid_seen.add(dk)
            b["paid_revenue_usd"] += amt
            b["paid_profit_usd"] += float(r["acct_net_profit_usd"] or 0.0)
            b["max_single_order_usd"] = max(b["max_single_order_usd"], amt)
            if amt >= 400.0:
                b["vip_400_orders_cnt"] += 1
            if amt >= 600.0:
                b["vip_600_orders_cnt"] += 1

    # Merge granular `whatsapp_inquiries_ledger`
    wa_clauses = ["is_qualified_wholesale = 1", "global_cr_id IS NOT NULL"]
    wa_params: list[Any] = []
    if site_ids is not None and site_ids:
        wa_clauses.append(f"site_id IN ({','.join('?' * len(site_ids))})")
        wa_params.extend(site_ids)
    if start_date_pt:
        wa_clauses.append("COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) >= ?")
        wa_params.append(start_date_pt)
    if end_date_pt:
        wa_clauses.append("COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) <= ?")
        wa_params.append(end_date_pt)

    for wr in reg.con.execute(
        f"""
        SELECT global_cr_id,
               COALESCE(SUM(COALESCE(qualified_leads_cnt, 1)), 0) AS wa_n,
               COALESCE(SUM(CASE WHEN estimated_order_usd >= 400 THEN COALESCE(qualified_leads_cnt, 1) ELSE 0 END), 0) AS vip_n
        FROM whatsapp_inquiries_ledger
        WHERE {' AND '.join(wa_clauses)}
        GROUP BY global_cr_id
        """,
        wa_params,
    ).fetchall():
        cr_id = wr["global_cr_id"]
        b = by_cr.setdefault(
            cr_id,
            {
                "dedup_ic_cnt": 0,
                "paid_orders_cnt": 0,
                "paid_revenue_usd": 0.0,
                "paid_profit_usd": 0.0,
                "max_single_order_usd": 0.0,
                "vip_400_orders_cnt": 0,
                "vip_600_orders_cnt": 0,
                "qualified_wa_cnt": 0,
                "vip_wa_cnt": 0,
            },
        )
        b["qualified_wa_cnt"] = int(wr["wa_n"] or 0)
        b["vip_wa_cnt"] = int(wr["vip_n"] or 0)

    return by_cr, {}


# ---- Site Dynamic Prior Baseline `mu_s` & Gateway Outage Protection ----

def compute_site_dynamic_priors(reg: DynamicRegistry, site_ids: list[str] | None = None) -> dict[str, dict[str, Any]]:
    """Compute per-site dynamic prior `mu_s` (qualified high-intent per $100 spend) over clean 14d verified samples.
    Strictly excludes `legacy_unverified` rows and link-broken days (`spend >= $15` & `clean_visit_rate < 75%`).
    """
    cpqi_target = reg.get_float("cpqi_target_usd", 35.0)
    tau_site = reg.get_float("site_prior_tau_usd", 300.0)
    sentinel_min_pct = reg.get_float("clean_visit_sentinel_min_pct", 75.0)
    mu_0 = 100.0 / max(1.0, cpqi_target)

    sites = reg.list_sites(active_only=False)
    if site_ids is not None:
        sites = [s for s in sites if s["site_id"] in site_ids]

    # Reference 14-day window anchored to latest canonical date in DB (or today PT if empty)
    max_d_row = reg.con.execute(
        "SELECT MAX(COALESCE(settlement_date_pt, report_end_date)) AS md FROM v_ad_canonical_latest"
    ).fetchone()
    anchor_str = (max_d_row["md"] if (max_d_row and max_d_row["md"]) else today_pt_str())[:10]
    anchor_dt = _parse_iso_utc(anchor_str)
    cutoff_14d = (anchor_dt - timedelta(days=14)).strftime("%Y-%m-%d")

    ord_wa_14d, _ = _aggregate_orders_and_wa_by_creative(reg, site_ids, start_date_pt=cutoff_14d, end_date_pt=anchor_str)
    vis_14d = compute_visitor_sa_by_creative(reg.con, site_ids, start_date_pt=cutoff_14d, end_date_pt=anchor_str)

    # Creative-level 14d clean verified spend (strictly excluding `legacy_unverified` and wild rows!)
    cr_rows_14d = reg.con.execute(
        """
        SELECT v.site_id,
               v.global_cr_id,
               SUM(v.spend_usd) AS sp,
               SUM(v.link_clicks) AS clk,
               SUM(v.landing_page_views) AS lpv,
               SUM(v.checkouts_initiated) AS csv_ic,
               SUM(v.fb_purchases) AS csv_pur,
               COALESCE(c.cohort_mode, 'standard_abo') AS cr_cohort,
               COALESCE(c.wa_high_intent_leads, 0) AS cr_wa
        FROM v_ad_canonical_latest v
        JOIN creatives_vault c ON c.global_cr_id = v.global_cr_id
        WHERE v.is_unregistered_wild = 0
          AND COALESCE(v.cohort_mode, 'standard_abo') <> 'legacy_unverified'
          AND COALESCE(c.cohort_mode, 'standard_abo') <> 'legacy_unverified'
          AND COALESCE(v.ad_objective_kind, 'WEBSITE_CONVERSION') <> 'MESSAGING'
          AND v.country_code IN ('US', 'PR')
          AND COALESCE(v.settlement_date_pt, v.report_end_date) >= ?
        GROUP BY v.site_id, v.global_cr_id
        """,
        (cutoff_14d,),
    ).fetchall()

    site_clean_spend: dict[str, float] = {}
    site_clean_intent: dict[str, int] = {}
    site_excluded_link_faults: dict[str, int] = {}

    for r in cr_rows_14d:
        sid = r["site_id"]
        cr_id = r["global_cr_id"]
        sp = float(r["sp"] or 0.0)
        clk = int(r["clk"] or 0)
        lpv = int(r["lpv"] or 0)
        v_info = vis_14d.get(cr_id)
        clean_v = v_info["clean_visits"] if (v_info and v_info["has_probe_data"]) else min(clk, lpv)
        clean_v_pct = min(100.0, (clean_v * 100.0 / clk)) if clk > 0 else 100.0

        # Exclude link-fault / cloak-misblock anomalies from contaminating site baseline `mu_s`!
        if sp >= 15.0 and clk > 0 and clean_v_pct < sentinel_min_pct:
            site_excluded_link_faults[sid] = site_excluded_link_faults.get(sid, 0) + 1
            continue

        ow = ord_wa_14d.get(cr_id, {})
        probe_ic = v_info["probe_checkout_sessions"] if v_info else 0
        first_party_ic = max(int(ow.get("dedup_ic_cnt") or 0), int(ow.get("paid_orders_cnt") or 0), probe_ic)
        dedup_ic = first_party_ic if first_party_ic > 0 else max(int(r["csv_ic"] or 0), int(r["csv_pur"] or 0))
        qual_wa = max(int(ow.get("qualified_wa_cnt") or 0), int(r["cr_wa"] or 0))
        intent_cnt = dedup_ic + qual_wa

        site_clean_spend[sid] = site_clean_spend.get(sid, 0.0) + sp
        site_clean_intent[sid] = site_clean_intent.get(sid, 0) + intent_cnt

    priors: dict[str, dict[str, Any]] = {}
    tau_hundreds = tau_site / 100.0
    for s in sites:
        sid = s["site_id"]
        s_14d = round(site_clean_spend.get(sid, 0.0), 2)
        i_14d = int(site_clean_intent.get(sid, 0))
        mu_s = (i_14d + mu_0 * tau_hundreds) / ((s_14d / 100.0) + tau_hundreds)
        equiv_cpqi = round(100.0 / mu_s, 2) if mu_s > 0 else cpqi_target
        priors[sid] = {
            "site_id": sid,
            "site_display_name": s["site_display_name"],
            "clean_spend_14d_usd": s_14d,
            "clean_intent_14d_cnt": i_14d,
            "excluded_link_fault_creatives": site_excluded_link_faults.get(sid, 0),
            "mu_0": round(mu_0, 4),
            "mu_s": round(mu_s, 4),
            "equiv_baseline_cpqi_usd": equiv_cpqi,
            "is_cold_start": s_14d < 1.0,
            "tau_site_usd": tau_site,
        }
    return priors


def detect_gateway_outage_shield(con: sqlite3.Connection) -> dict[str, Any]:
    """Detect fleet-wide checkout-to-paid drop > 50% vs prior 7d average (3rd/4th-hand gateway风控波动保护)."""
    latest_row = con.execute(
        "SELECT MAX(settlement_date_pt) AS d FROM unified_orders WHERE is_internal_test = 0"
    ).fetchone()
    latest_d = latest_row["d"] if (latest_row and latest_row["d"]) else None
    if not latest_d:
        return {"active": False, "today_rate": None, "prior_7d_rate": None, "note": "收银台转化率正常"}

    d0 = _parse_iso_utc(latest_d)
    d_prev_start = (d0 - timedelta(days=7)).strftime("%Y-%m-%d")
    d_prev_end = (d0 - timedelta(days=1)).strftime("%Y-%m-%d")

    cur = con.execute(
        """
        SELECT COUNT(DISTINCT customer_hash) AS ic_n,
               COUNT(DISTINCT CASE WHEN payment_status = 'PAID' THEN customer_hash END) AS paid_n
        FROM unified_orders
        WHERE is_internal_test = 0 AND settlement_date_pt = ?
        """,
        (latest_d,),
    ).fetchone()
    prev = con.execute(
        """
        SELECT COUNT(DISTINCT customer_hash) AS ic_n,
               COUNT(DISTINCT CASE WHEN payment_status = 'PAID' THEN customer_hash END) AS paid_n
        FROM unified_orders
        WHERE is_internal_test = 0 AND settlement_date_pt BETWEEN ? AND ?
        """,
        (d_prev_start, d_prev_end),
    ).fetchone()

    cur_ic = int(cur["ic_n"] or 0)
    cur_paid = int(cur["paid_n"] or 0)
    prev_ic = int(prev["ic_n"] or 0)
    prev_paid = int(prev["paid_n"] or 0)

    if cur_ic >= 3 and prev_ic >= 4 and prev_paid > 0:
        cur_rate = cur_paid / cur_ic
        prev_rate = prev_paid / prev_ic
        if cur_rate < prev_rate * 0.50:
            return {
                "active": True,
                "date_pt": latest_d,
                "today_rate": round(cur_rate * 100, 1),
                "prior_7d_rate": round(prev_rate * 100, 1),
                "note": f"检测到当日全盘结账转实付率 ({cur_rate*100:.0f}%) 较近7日均值 ({prev_rate*100:.0f}%) 暴跌超 50%，已激活外部收银台抽风保护（今日不因 0 实付扣减有结账新图分）",
            }
    return {"active": False, "today_rate": None, "prior_7d_rate": None, "note": "收银台转化率稳定"}


def _intent_score_from_shrunk_lambda(lambda_hat: float, mu_0: float) -> float:
    """Map shrunk `lambda_hat` (high-intent per $100) to `0~100` `Intent_Score_i`:
    - `lambda_hat == mu_0` (`CPQI == $35`) -> `60.0` (breakeven pass line)
    - `lambda_hat >= 2 * mu_0` (`CPQI <= $17.5`) -> `100.0` (capped)
    - `lambda_hat -> 0` -> smoothly approaches `0` (`0~20` tail).
    """
    if lambda_hat <= 0 or mu_0 <= 0:
        return 0.0
    ratio = lambda_hat / mu_0
    if ratio >= 1.0:
        return round(_clamp(60.0 + 40.0 * min(1.0, math.log2(ratio)), 60.0, 100.0), 1)
    return round(_clamp(60.0 * (ratio ** 0.85), 0.0, 59.9), 1)


def _lift_normalized_score(lift: float) -> float:
    """Map in-site relative gain `Lift_i = lambda_hat_i / mu_s` to `0~100`:
    - `Lift == 1.0x` -> `60.0`
    - `Lift >= 2.0x` -> `100.0`
    """
    if lift <= 0:
        return 0.0
    if lift >= 1.0:
        return round(_clamp(60.0 + 40.0 * (lift - 1.0), 60.0, 100.0), 1)
    return round(_clamp(60.0 * lift, 0.0, 59.9), 1)


# ---- Main Dual-Leaderboard & 4-Tab War Room Builder ----

def build_horse_race_war_room(
    reg: DynamicRegistry,
    site_ids: list[str] | None = None,
    *,
    viewer_role: str = "ADMIN",
    country_filter: str | None = None,
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Compute the complete Dual-Leaderboard Horse-Racing Engine & 4-Tab War Room payload."""
    ref_now = now_utc or datetime.now(timezone.utc)
    cpqi_target = reg.get_float("cpqi_target_usd", 35.0)
    tau_cr = reg.get_float("creative_prior_tau_usd", 50.0)
    sentinel_min_pct = reg.get_float("clean_visit_sentinel_min_pct", 75.0)
    low_ctr_fuse_pct = reg.get_float("early_low_ctr_fuse_pct", 0.8)
    mu_0 = 100.0 / max(1.0, cpqi_target)

    # Compute site priors across ALL active sites so `Score_Global` (`Lift_i`) is calibrated even if Admin filters view
    all_site_priors = compute_site_dynamic_priors(reg, None)
    gateway_shield = detect_gateway_outage_shield(reg.con)

    # Load all creatives in scope (excluding transient DRAFT / HARD_BLOCKED)
    cv_clauses = ["c.lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED')"]
    cv_params: list[Any] = []
    if site_ids is not None:
        if not site_ids:
            return _empty_war_room_payload(cpqi_target, gateway_shield)
        cv_clauses.append(f"c.site_id IN ({','.join('?' * len(site_ids))})")
        cv_params.extend(site_ids)
    if country_filter:
        cv_clauses.append("c.target_country = ?")
        cv_params.append(country_filter.strip().upper())

    cv_rows = reg.con.execute(
        f"""
        SELECT c.*, s.site_display_name, s.daily_budget_cap_usd,
               u.display_name AS creator_name, u.buyer_code
        FROM creatives_vault c
        JOIN sites s ON s.site_id = c.site_id
        LEFT JOIN users_and_buyers u ON u.user_id = c.created_by_user_id
        WHERE {' AND '.join(cv_clauses)}
        ORDER BY c.created_at DESC
        """,
        cv_params,
    ).fetchall()

    # Aggregate canonical ad spend per creative (separating target-geo verified rows vs off-geo/unverified rows!)
    ais_clauses = ["v.global_cr_id IS NOT NULL"]
    ais_params: list[Any] = []
    if site_ids is not None and site_ids:
        ais_clauses.append(f"v.site_id IN ({','.join('?' * len(site_ids))})")
        ais_params.extend(site_ids)
    if start_date_pt:
        ais_clauses.append("COALESCE(v.settlement_date_pt, v.report_end_date) >= ?")
        ais_params.append(start_date_pt)
    if end_date_pt:
        ais_clauses.append("COALESCE(v.settlement_date_pt, v.report_end_date) <= ?")
        ais_params.append(end_date_pt)

    spend_by_cr: dict[str, dict[str, Any]] = {}
    for sr in reg.con.execute(
        f"""
        SELECT v.global_cr_id,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.spend_usd ELSE 0 END) AS target_spend_usd,
               SUM(v.spend_usd) AS all_spend_usd,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.impressions ELSE 0 END) AS impr,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.link_clicks ELSE 0 END) AS clk,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.landing_page_views ELSE 0 END) AS lpv,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.adds_to_cart ELSE 0 END) AS atc,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.checkouts_initiated ELSE 0 END) AS csv_ic,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.fb_purchases ELSE 0 END) AS csv_pur,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN COALESCE(v.messaging_conversations, 0) ELSE 0 END) AS csv_msg,
               MAX(CASE WHEN COALESCE(v.ad_objective_kind, 'WEBSITE_CONVERSION') = 'MESSAGING' THEN 1 ELSE 0 END) AS is_msg_obj,
               MAX(v.frequency) AS max_freq,
               COUNT(DISTINCT COALESCE(
                   NULLIF(v.ad_id, ''),
                   COALESCE(NULLIF(v.campaign_id, ''), v.campaign_name_raw, '')
                   || '::' || COALESCE(NULLIF(v.adset_id, ''), v.adset_name, '')
                   || '::' || COALESCE(v.ad_name, '')
               )) AS linked_ads_cnt,
               COUNT(DISTINCT COALESCE(NULLIF(v.adset_id,''), v.base_series_name)) AS distinct_runs,
               MIN(v.report_start_date) AS first_spend_date,
               MAX(COALESCE(v.settlement_date_pt, v.report_end_date)) AS latest_date_pt,
               MAX(COALESCE(v.reporting_tz, 'America/Los_Angeles')) AS reporting_tz
        FROM v_ad_canonical_latest v
        WHERE {' AND '.join(ais_clauses)}
        GROUP BY v.global_cr_id
        """,
        ais_params,
    ).fetchall():
        spend_by_cr[sr["global_cr_id"]] = dict(sr)

    # Recent 3-day marginal spend & IC per creative for Tab 3 `FATIGUED` warning
    max_d_row = reg.con.execute(
        "SELECT MAX(COALESCE(settlement_date_pt, report_end_date)) AS md FROM v_ad_canonical_latest"
    ).fetchone()
    latest_global_d = (max_d_row["md"] if (max_d_row and max_d_row["md"]) else today_pt_str())[:10]
    d3_cutoff = (_parse_iso_utc(latest_global_d) - timedelta(days=2)).strftime("%Y-%m-%d")
    marginal_3d_map: dict[str, dict[str, float]] = {}
    for mr in reg.con.execute(
        """
        SELECT global_cr_id,
               SUM(spend_usd) AS sp_3d,
               SUM(checkouts_initiated + fb_purchases) AS intent_3d,
               MAX(frequency) AS freq_3d
        FROM v_ad_canonical_latest
        WHERE global_cr_id IS NOT NULL
          AND country_code IN ('US','PR')
          AND COALESCE(settlement_date_pt, report_end_date) >= ?
        GROUP BY global_cr_id
        """,
        (d3_cutoff,),
    ).fetchall():
        marginal_3d_map[mr["global_cr_id"]] = {
            "sp_3d": float(mr["sp_3d"] or 0.0),
            "intent_3d": float(mr["intent_3d"] or 0.0),
            "freq_3d": float(mr["freq_3d"] or 0.0),
        }

    ord_wa_map, _ = _aggregate_orders_and_wa_by_creative(reg, site_ids, start_date_pt=start_date_pt, end_date_pt=end_date_pt)
    vis_sa_map = compute_visitor_sa_by_creative(reg.con, site_ids, start_date_pt=start_date_pt, end_date_pt=end_date_pt)
    be_cache: dict[tuple[str, str], dict[str, Any]] = {}
    rule_cache: dict[str, dict[str, Any]] = {}

    all_evaluated: list[dict[str, Any]] = []
    tab1_personal: list[dict[str, Any]] = []
    tab2_candidates: list[dict[str, Any]] = []
    tab3_winners: list[dict[str, Any]] = []
    tab4_falsified: list[dict[str, Any]] = []
    tab4_unverified_creatives: list[dict[str, Any]] = []

    for cv_row in cv_rows:
        cv = dict(cv_row)
        cr_id = cv["global_cr_id"]
        sid = cv["site_id"]
        cc = str(cv.get("target_country") or "US").upper()
        cohort = str(cv.get("cohort_mode") or "standard_abo")
        lc_state = str(cv.get("lifecycle_state") or "TESTING")

        eff_cc = cc if cc in ("US", "PR") else "US"
        if (sid, eff_cc) not in be_cache:
            be_cache[(sid, eff_cc)] = dynamic_breakeven_cpa(reg, eff_cc, sid)
        b_cpa = float(be_cache[(sid, eff_cc)]["breakeven_cpa_usd"])
        if eff_cc not in rule_cache:
            rule_cache[eff_cc] = reg.get_country_rule(eff_cc)
        s2_spend = float(rule_cache[eff_cc].get("stage2_spend_usd") or (35.0 if eff_cc == "PR" else 45.0))

        sp_info = spend_by_cr.get(cr_id, {})
        spend = float(sp_info.get("target_spend_usd") or 0.0)
        all_spend = float(sp_info.get("all_spend_usd") or 0.0)
        impr = int(sp_info.get("impr") or 0)
        clicks = int(sp_info.get("clk") or 0)
        raw_lpv = int(sp_info.get("lpv") or 0)
        csv_ic = int(sp_info.get("csv_ic") or 0)
        csv_pur = int(sp_info.get("csv_pur") or 0)
        csv_msg = int(sp_info.get("csv_msg") or 0)
        is_msg_obj = bool(int(sp_info.get("is_msg_obj") or 0) == 1)
        freq = round(float(sp_info.get("max_freq") or 0.0), 2)
        rep_tz = str(sp_info.get("reporting_tz") or "America/Los_Angeles")
        is_plus8 = is_legacy_plus8_timezone(rep_tz)

        cpm = round(spend * 1000.0 / impr, 2) if impr > 0 else 0.0
        cpc = round(spend / clicks, 2) if clicks > 0 else 0.0
        ctr_pct = round(clicks * 100.0 / impr, 2) if impr > 0 else 0.0

        # S-tier Clean Visits & Capped `<= 100%` Clean Visit Rate!
        v_sa = vis_sa_map.get(cr_id)
        if v_sa and v_sa["has_probe_data"]:
            clean_visits = int(v_sa["clean_visits"])
            raw_visit_numer = int(v_sa["raw_hits"])
            b2b_persona = float(v_sa["b2b_persona_score"])
            persona_badge = v_sa["persona_badge_cn"]
            persona_status = v_sa["persona_status"]
            probe_ic = int(v_sa["probe_checkout_sessions"])
        else:
            clean_visits = min(clicks, raw_lpv) if clicks > 0 else raw_lpv
            raw_visit_numer = raw_lpv
            b2b_persona = 50.0
            persona_badge = "画像待接入 (默认50分)"
            persona_status = "PENDING_PROBE"
            probe_ic = 0

        # Qualified High-Intent Actions `I_i = dedup_ic + qualified_wa` (NEVER add raw CSV messaging_conversations onto Website CPQI!)
        ow = ord_wa_map.get(cr_id, {})
        store_paid = int(ow.get("paid_orders_cnt") or 0)
        paid_cnt = store_paid if int(ow.get("dedup_ic_cnt") or 0) > 0 else max(store_paid, csv_pur)
        first_party_ic = max(int(ow.get("dedup_ic_cnt") or 0), store_paid, probe_ic)
        dedup_ic = first_party_ic if first_party_ic > 0 else max(csv_ic, csv_pur)
        qual_wa = max(int(ow.get("qualified_wa_cnt") or 0), int(cv.get("wa_high_intent_leads") or 0))
        intent_cnt = dedup_ic + qual_wa

        is_pure_messaging = bool((is_msg_obj or csv_msg > 0) and store_paid == 0 and first_party_ic == 0 and csv_pur == 0)
        ad_objective_kind = "MESSAGING" if is_pure_messaging else "WEBSITE_CONVERSION"
        msg_conv_cnt = csv_msg + qual_wa
        msg_cpr_usd = round(spend / msg_conv_cnt, 2) if (is_pure_messaging and msg_conv_cnt > 0 and spend > 0) else (0.0 if (is_pure_messaging and msg_conv_cnt > 0) else None)
        msg_cpr_beaten = bool(is_pure_messaging and msg_cpr_usd is not None and msg_cpr_usd <= 15.0)

        raw_visit_rate_pct = round(raw_visit_numer * 100.0 / clicks, 1) if clicks > 0 else 0.0
        clean_visit_rate_pct = 100.0 if ((is_msg_obj or is_pure_messaging) and raw_lpv == 0) else (min(100.0, round(clean_visits * 100.0 / clicks, 1)) if clicks > 0 else 0.0)

        paid_rev = round(float(ow.get("paid_revenue_usd") or 0.0), 2)
        paid_profit = round(float(ow.get("paid_profit_usd") or 0.0), 2)
        net_poas = round(paid_profit / spend, 2) if (spend > 0 and store_paid > 0) else (round((paid_cnt * b_cpa) / spend, 2) if (spend > 0 and paid_cnt > 0) else 0.0)

        vip_400 = int(ow.get("vip_400_orders_cnt") or 0)
        vip_600 = int(ow.get("vip_600_orders_cnt") or 0)
        vip_wa = int(ow.get("vip_wa_cnt") or 0)
        has_vip_signal = (vip_400 > 0) or (vip_600 > 0) or (vip_wa > 0)

        cpqi_usd = round(spend / intent_cnt, 2) if (intent_cnt > 0 and spend > 0) else (0.0 if intent_cnt > 0 else None)
        realized_cpa = round(spend / paid_cnt, 2) if paid_cnt > 0 else None

        # Elapsed hours since launch (`created_at`, or `first_spend_date` at 00:00 UTC-8 ONLY for true historical backfill >24h earlier)
        created_dt = _parse_iso_utc(cv.get("created_at"))
        raw_fsd = str(sp_info.get("first_spend_date") or "").strip()
        if raw_fsd:
            if len(raw_fsd) == 10 and raw_fsd[4] == "-" and raw_fsd[7] == "-":
                try:
                    f_dt = datetime.fromisoformat(raw_fsd + "T08:00:00+00:00")
                except ValueError:
                    f_dt = _parse_iso_utc(raw_fsd)
            else:
                f_dt = _parse_iso_utc(raw_fsd)
            if f_dt + timedelta(hours=24) < created_dt:
                created_dt = f_dt
        hours_elapsed = max(0.0, round((ref_now - created_dt).total_seconds() / 3600.0, 1))
        hours_left_48 = max(0, int(math.ceil(48.0 - hours_elapsed)))

        # Site prior `mu_s` & Empirical Bayes Shrinkage `lambda_hat_i`
        s_prior = all_site_priors.get(sid) or {
            "mu_s": mu_0,
            "mu_0": mu_0,
            "equiv_baseline_cpqi_usd": cpqi_target,
            "is_cold_start": True,
        }
        mu_s = float(s_prior["mu_s"])
        tau_h = tau_cr / 100.0
        lambda_hat_i = (intent_cnt + mu_s * tau_h) / ((spend / 100.0) + tau_h)
        intent_score_i = _intent_score_from_shrunk_lambda(lambda_hat_i, mu_0)
        lift_i = round(lambda_hat_i / mu_s, 2) if mu_s > 0 else 1.0
        lift_norm_score = _lift_normalized_score(lift_i)

        # `Paid_And_VIP_Bonus_i` (`0~100`) — STRICTLY 0% CTR/Visit Weight!
        is_window_mature = (hours_elapsed >= 48.0) or (spend >= 50.0)
        if has_vip_signal or (qual_wa >= 2):
            paid_vip_bonus = 100.0
        elif paid_cnt >= 1 and (realized_cpa is None or realized_cpa <= b_cpa):
            paid_vip_bonus = min(95.0, 75.0 + 5.0 * max(0, paid_cnt - 1))
        elif paid_cnt >= 1:
            paid_vip_bonus = 55.0
        elif gateway_shield["active"] and intent_cnt >= 1:
            paid_vip_bonus = 60.0
        elif is_window_mature and intent_cnt == 0:
            paid_vip_bonus = 0.0
        else:
            paid_vip_bonus = 30.0

        # `Wholesale_VIP_Weight_i` (`0~100`) for Cross-Site `Score_Global`
        if vip_600 >= 1 or (vip_400 + vip_wa) >= 2:
            wholesale_vip_weight = 100.0
        elif vip_400 >= 1 or vip_wa >= 1 or qual_wa >= 1:
            wholesale_vip_weight = 90.0
        elif paid_cnt >= 1 and (realized_cpa is None or realized_cpa <= b_cpa):
            wholesale_vip_weight = 75.0
        elif intent_cnt >= 2 and cpqi_usd is not None and cpqi_usd <= cpqi_target:
            wholesale_vip_weight = 58.0
        else:
            wholesale_vip_weight = 30.0

        # Personal Score & Global Score (0.55 + 0.25 + 0.20; 0% CTR / 0% Visit Rate!)
        intent_pts = round(0.55 * intent_score_i, 1)
        persona_pts = round(0.25 * b2b_persona, 1)
        paid_vip_pts = round(0.20 * paid_vip_bonus, 1)
        score_personal = round(intent_pts + persona_pts + paid_vip_pts, 1)

        lift_pts = round(0.55 * lift_norm_score, 1)
        vip_global_pts = round(0.20 * wholesale_vip_weight, 1)
        score_global = round(lift_pts + persona_pts + vip_global_pts, 1)

        # ---- Verdict State Machine (with strict Breakeven / CPQI Guardrails & Messaging Objective Track) ----
        sentinel_link_anomaly = (not is_msg_obj and not is_pure_messaging) and (
            (spend >= 15.0 and clicks > 0 and clean_visit_rate_pct < sentinel_min_pct)
            or (spend >= 15.0 and impr >= 300 and clicks >= 5 and clean_visits == 0)
        )
        early_low_ctr = (
            spend >= 25.0
            and impr >= 400
            and ctr_pct < low_ctr_fuse_pct
            and intent_cnt == 0
            and paid_cnt == 0
            and (not is_pure_messaging or msg_conv_cnt == 0)
        )
        profitable_paid = paid_cnt >= 1 and realized_cpa is not None and realized_cpa <= b_cpa
        cpqi_beaten = cpqi_usd is not None and cpqi_usd <= cpqi_target

        verdict_code = "PROTECTED_48H"
        verdict_badge_cn = f"🛡️ 48h 赛马保护期（余 {hours_left_48}h）"
        verdict_sub_tag = ""
        verdict_style = "tag"
        action_guide_cn = "保护锁生效中：耐心跑满 48 小时，严禁手痒提前乱调预算重置学习期"
        falsified_tag = cv.get("falsified_reason") or ""

        if cohort == "legacy_winner" or lc_state == "TOP10_ACTIVE":
            if is_pure_messaging:
                over_breakeven = spend >= 25.0 and (msg_cpr_usd is None or msg_cpr_usd > 15.0 * 1.25)
            else:
                over_breakeven = spend >= s2_spend and (
                    (paid_cnt > 0 and realized_cpa is not None and realized_cpa > b_cpa)
                    or (paid_cnt == 0 and (cpqi_usd is None or cpqi_usd > cpqi_target * 1.25))
                )
            if over_breakeven:
                verdict_code = "COST_OVER_CAP_TRIM"
                cost_txt = (
                    f"单次对话 ${msg_cpr_usd:.2f} > $15"
                    if (is_pure_messaging and msg_cpr_usd is not None)
                    else (
                        f"单均成交 ${realized_cpa:.2f} > 保本线 ${b_cpa:.2f}"
                        if (paid_cnt > 0 and realized_cpa is not None)
                        else (f"CPQI ${cpqi_usd:.2f} 超标" if cpqi_usd is not None else "高花费0转化")
                    )
                )
                verdict_badge_cn = f"⚠️ 成本超标 ({cost_txt})"
                verdict_style = "warn"
                action_guide_cn = f"虽有历史表现但当前{cost_txt}，严禁继续加预算，建议下调预算或上新图接替"
            else:
                verdict_code = "MAIN_SERVING"
                verdict_badge_cn = "💬 互动稳投素材" if is_pure_messaging else ("🚀 主力服役赢家" if lc_state == "TOP10_ACTIVE" else "🏅 历史验证赢家")
                verdict_style = "ok"
                action_guide_cn = "独立互动轨道成本达标（严禁并入网站销量CBO）" if is_pure_messaging else "单均成本稳定跑赢保本线，在主力池稳产服役"
        elif cohort == "legacy_falsified" or lc_state == "BLACKLISTED":
            verdict_code = "FALSIFIED_STOP"
            falsified_tag = falsified_tag or ("24h低CTR熔断" if ctr_pct < low_ctr_fuse_pct else ("C端夜间泛流" if (v_sa and v_sa["has_probe_data"] and b2b_persona < 40) else "满窗0意向"))
            verdict_badge_cn = f"🪦 已证伪避坑 · {falsified_tag}"
            verdict_style = "err"
            action_guide_cn = "已确认空烧证伪并锁定指纹避坑，严禁改款复用"
        elif cohort == "legacy_unverified":
            verdict_code = "LEGACY_UNVERIFIED"
            verdict_badge_cn = "📦 历史未确权隔离"
            verdict_style = "muted"
            action_guide_cn = "历史缺追踪归因/非美小额测试，已物理隔离不参与站点基线 μ_s"
        elif sentinel_link_anomaly:
            verdict_code = "LINK_ANOMALY_HOLD"
            verdict_badge_cn = "⚡ 链路异常挂起"
            verdict_style = "warn"
            action_guide_cn = f"严禁砍计划！花费 ${spend:.1f} 但洁净进站率仅 {clean_visit_rate_pct:.1f}%（<75%），请先通知技术排查斗篷误拦或落地页测速"
        elif early_low_ctr:
            verdict_code = "EARLY_LOW_CTR_FUSE"
            verdict_badge_cn = "🛑 24h 极低点击熔断"
            verdict_style = "err"
            falsified_tag = "24h低CTR熔断"
            action_guide_cn = f"首屏钩子失效（花费 ${spend:.1f}，外链 CTR {ctr_pct:.2f}% < 0.8%），建议立即关停归入避坑库"
        elif is_pure_messaging:
            if (hours_elapsed >= 72.0 or (spend >= 25.0 and msg_conv_cnt >= 2)) and msg_cpr_beaten:
                verdict_code = "CHAMPION_PROMOTE"
                verdict_badge_cn = f"🏆 互动达标 (${msg_cpr_usd:.1f}/对话 <= $15)"
                verdict_style = "ok"
                action_guide_cn = f"消息对话成本 ${msg_cpr_usd:.2f} <= $15，保持独立互动广告组稳投（严禁并入网站销量CBO）"
            elif hours_elapsed < 48.0 and spend < 25.0:
                verdict_code = "PROTECTED_48H"
                verdict_badge_cn = f"🛡️ 保护期 {int(hours_elapsed)}h/48h"
                verdict_style = "tag"
                verdict_sub_tag = "⏳ 互动测款采样中"
            elif hours_elapsed >= 72.0 and spend >= 20.0 and not msg_cpr_beaten:
                if msg_conv_cnt >= 1:
                    verdict_code = "COST_OVER_CAP_TRIM"
                    verdict_badge_cn = f"⚠️ 互动成本超标 (${msg_cpr_usd:.2f} > $15)"
                    verdict_style = "warn"
                    action_guide_cn = f"消息对话单次成本 ${msg_cpr_usd:.2f} > $15，禁止扩量，建议降预算或替换钩子"
                else:
                    verdict_code = "FALSIFIED_STOP"
                    falsified_tag = "互动满窗0对话"
                    verdict_badge_cn = f"❌ 满窗证伪·关停止损 ({falsified_tag})"
                    verdict_style = "err"
                    action_guide_cn = f"互动计划已花费 ${spend:.1f} 仍 0 对话，建议立即关停止损"
            elif spend >= 25.0 and msg_conv_cnt == 0:
                verdict_code = "FALSIFIED_STOP"
                falsified_tag = "互动满额0对话"
                verdict_badge_cn = f"❌ 满窗证伪·关停止损 ({falsified_tag})"
                verdict_style = "err"
                action_guide_cn = f"互动计划花费 ${spend:.1f} 仍 0 对话，建议立即关停止损"
            else:
                verdict_code = "SETTLING_72H"
                verdict_badge_cn = "⏳ 满48h·等24h归因落袋"
                verdict_style = "tag"
                action_guide_cn = "已过 48h 投放窗，正等待延迟对话与私域询盘落袋后终裁"
        elif ((hours_elapsed >= 72.0 or (spend >= s2_spend and intent_cnt >= 2) or profitable_paid) and (cpqi_beaten or profitable_paid)):
            verdict_code = "CHAMPION_PROMOTE"
            verdict_badge_cn = "🏆 赛马胜出·准予晋升"
            verdict_style = "ok"
            action_guide_cn = f"CPQI ${cpqi_usd:.1f} 达标（<=${cpqi_target:g}），请锁 Post ID 晋升本站主力并可加入跨站克隆候选" if cpqi_usd is not None else "实付 CPA 跑赢保本线，准予锁 Post ID 晋升主力"
        elif hours_elapsed < 48.0 and spend < 50.0:
            verdict_code = "PROTECTED_48H"
            verdict_badge_cn = f"🛡️ 保护期 {int(hours_elapsed)}h/48h"
            verdict_style = "tag"
            if b2b_persona >= 65.0 and v_sa and v_sa["has_probe_data"]:
                verdict_sub_tag = "🟢 B2B高潜苗子·耐心跑满48h"
                action_guide_cn = "A级画像显示美东办公时段与PC/iOS高净值终端占比优异，严禁因首日 0 单误杀"
            elif b2b_persona < 40.0 and ctr_pct > 2.5 and v_sa and v_sa["has_probe_data"]:
                verdict_sub_tag = "🟡 C端标题党嫌疑·满窗无结账必砍"
                action_guide_cn = "外链点击率虽高但多为夜间廉价机型秒退泛流量（CTR 加分为 0），满窗无结账立即止损"
            else:
                verdict_sub_tag = "⏳ 保护期采样中"
        elif hours_elapsed >= 72.0 and spend >= s2_spend and not cpqi_beaten and not profitable_paid:
            if paid_cnt >= 1 or (has_vip_signal and hours_elapsed < 120.0):
                verdict_code = "COST_OVER_CAP_TRIM"
                cost_txt = (
                    f"单均成交 ${realized_cpa:.2f} > 保本线 ${b_cpa:.2f}"
                    if (paid_cnt > 0 and realized_cpa is not None)
                    else (f"CPQI ${cpqi_usd:.2f} 超标·大客询盘待落袋" if cpqi_usd is not None else "大客询盘暂未实付")
                )
                verdict_badge_cn = f"⚠️ 成本超标 ({cost_txt})"
                verdict_style = "warn"
                action_guide_cn = f"已过 72h 结算窗但{cost_txt}，严禁加预算，建议下调预算或上新图接替"
            else:
                verdict_code = "FALSIFIED_STOP"
                falsified_tag = (
                    "大客询盘超120h未转化"
                    if has_vip_signal
                    else ("C端夜间泛流" if (v_sa and v_sa["has_probe_data"] and b2b_persona < 40.0) else "满窗0意向")
                )
                verdict_badge_cn = f"❌ 满窗证伪·关停止损 ({falsified_tag})"
                verdict_style = "err"
                action_guide_cn = f"已跑满观察窗（花费 ${spend:.1f}，CPQI {'无意向' if cpqi_usd is None else '$'+str(cpqi_usd)} > ${cpqi_target:g} 且 0 实付），请确认关停移入避坑库（禁改款）"
        elif (hours_elapsed >= 72.0 or spend >= 55.0 or (spend >= 50.0 and intent_cnt == 0)) and not cpqi_beaten and paid_cnt == 0 and not has_vip_signal:
            verdict_code = "FALSIFIED_STOP"
            falsified_tag = "C端夜间泛流" if (v_sa and v_sa["has_probe_data"] and b2b_persona < 40.0) else "满窗0意向"
            verdict_badge_cn = f"❌ 满窗证伪·关停止损 ({falsified_tag})"
            verdict_style = "err"
            action_guide_cn = f"已跑满观察窗（花费 ${spend:.1f}，CPQI {'无意向' if cpqi_usd is None else '$'+str(cpqi_usd)} > ${cpqi_target:g} 且 0 实付），请确认关停移入避坑库（禁改款）"
        else:
            verdict_code = "SETTLING_72H"
            verdict_badge_cn = "⏳ 满48h·等24h归因落袋"
            verdict_style = "tag"
            action_guide_cn = "已过 48h 投放窗，正等待最后 24h 延迟回传与私域询盘落袋后终裁"

        # Strict `can_remix` & `can_promote` & `can_blacklist` button permissions (Section 1.5!)
        can_promote = verdict_code == "CHAMPION_PROMOTE"
        can_blacklist = verdict_code in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE") and lc_state != "BLACKLISTED" and cohort == "standard_abo"
        can_remix = (verdict_code in ("CHAMPION_PROMOTE", "MAIN_SERVING") or cohort == "legacy_winner") and (
            lc_state != "BLACKLISTED" and cohort not in ("legacy_falsified", "legacy_unverified")
        )

        # Tab 3 `FATIGUED` check: recent 3d marginal CPQI > overall CPQI * 1.35 AND Frequency > 2.8
        m3 = marginal_3d_map.get(cr_id)
        marginal_3d_cpqi: float | None = None
        is_fatigued = False
        if m3 and m3["sp_3d"] >= 25.0:
            marginal_3d_cpqi = round(m3["sp_3d"] / m3["intent_3d"], 2) if m3["intent_3d"] > 0 else round(m3["sp_3d"] * 1.5, 2)
            eff_freq = max(freq, m3["freq_3d"])
            freq = round(eff_freq, 2)
            base_cpqi_ref = cpqi_usd if (cpqi_usd and cpqi_usd > 0) else cpqi_target
            if eff_freq > 2.8 and marginal_3d_cpqi > base_cpqi_ref * 1.35:
                is_fatigued = True

        # Parse structured L1 & L2B features (backfill on the fly if empty)
        try:
            l2b_pts = json.loads(cv.get("l2b_selling_points_json") or "[]")
        except ValueError:
            l2b_pts = []
        inferred = infer_l1_and_l2b_features(cv.get("primary_text") or "", cv.get("headline_text") or "")
        l1_info = {
            "concept_id": cv.get("concept_id") or inferred["concept_id"],
            "product_line": cv.get("l1_product_line") or inferred["l1_product_line"],
            "offer_structure": cv.get("l1_offer_structure") or inferred["l1_offer_structure"],
            "target_tier": cv.get("l1_target_tier") or inferred["l1_target_tier"],
        }
        l2b_info = {
            "product_display": cv.get("l2b_product_display") or inferred["l2b_product_display"],
            "scene_setting": cv.get("l2b_scene_setting") or inferred["l2b_scene_setting"],
            "layout_type": cv.get("l2b_layout_type") or inferred["l2b_layout_type"],
            "selling_points": l2b_pts if l2b_pts else inferred["l2b_selling_points"],
        }

        try:
            featured_skus = json.loads(cv.get("featured_skus_json") or "[]")
        except ValueError:
            featured_skus = []

        # Traceable Evidence Object (`cited_ads`, `cited_orders`, `cited_visitors`)
        cited_ads = build_cited_ads(reg.con, global_cr_ids=[cr_id], start_date_pt=start_date_pt, end_date_pt=end_date_pt, limit=6)
        cited_orders = build_cited_orders(
            reg.con,
            viewer_role=viewer_role,
            global_cr_ids=[cr_id],
            start_date_pt=start_date_pt,
            end_date_pt=end_date_pt,
            breakeven_cpa_usd=b_cpa,
            limit=6,
        )
        cited_visitors = build_cited_visitors(reg.con, global_cr_ids=[cr_id], start_date_pt=start_date_pt, end_date_pt=end_date_pt)
        cited_wa = build_cited_wa_inquiries(reg.con, global_cr_ids=[cr_id], start_date_pt=start_date_pt, end_date_pt=end_date_pt)
        evidence = make_evidence_trace(
            summary_reason_cn=(
                f"{cr_id}（分仓：{cohort}）站内赛马分 {score_personal} 分 · 跨站增益 {lift_i}x（总榜分 {score_global}）："
                f"目标国花费 ${spend:.2f}，合格高意向 {intent_cnt} 人（去重结账 {dedup_ic} + 批发WA {qual_wa}，"
                f"CPQI {'—' if cpqi_usd is None else '$'+str(cpqi_usd)} vs 目标线 ${cpqi_target:g}），"
                f"实付 {paid_cnt} 单，A级B2B画像 {b2b_persona} 分，洁净进站率 {clean_visit_rate_pct}%（外链CTR与进站率正向加分严格=0%）。"
            ),
            formula_breakdown=[
                {"label": "收缩高意向效率 (55%)", "raw_value": f"I={intent_cnt} / CPQI={'—' if cpqi_usd is None else '$'+str(cpqi_usd)} / λ̂={lambda_hat_i:.2f}", "weight": 0.55, "contribution": intent_pts},
                {"label": "A级14维B2B画像 (25%)", "raw_value": persona_badge, "weight": 0.25, "contribution": persona_pts},
                {"label": "实付转化与大客奖励 (20%)", "raw_value": f"实付{paid_cnt}单 / 大客信号={'是' if has_vip_signal else '否'}", "weight": 0.20, "contribution": paid_vip_pts},
                {"label": "外链CTR与进站率加分 (硬锁0%)", "raw_value": f"CTR {ctr_pct}% · 洁净进站 {clean_visit_rate_pct}%（仅作熔断/哨兵门禁）", "weight": 0.0, "contribution": 0.0},
            ],
            cited_ads=cited_ads,
            cited_orders=cited_orders,
            cited_visitors=cited_visitors,
            cited_wa_inquiries=cited_wa,
            cited_benchmarks=[
                {"label": "合格高意向生死线 (CPQI_target)", "value": f"${cpqi_target:.2f} / 人"},
                {"label": f"本站动态先验基线 μ_s ({sid})", "value": f"{mu_s:.2f} 意向/$100（等效 CPQI ${s_prior['equiv_baseline_cpqi_usd']}）"},
                {"label": f"{cc} 实付参考保本线", "value": f"${b_cpa:.2f} / 单"},
            ],
            viewer_role=viewer_role,
        )

        # Backward-compatible fields alongside new Dual-Leaderboard fields
        legacy_action_tag = "SCALE_UP" if can_promote or verdict_code == "MAIN_SERVING" else ("STOP_NOW" if verdict_code in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE") else "OBSERVE")

        card = {
            "global_cr_id": cr_id,
            "store_cr_code": cv.get("store_cr_code"),
            "site_id": sid,
            "site_display_name": cv.get("site_display_name"),
            "buyer_code": cv.get("buyer_code") or "—",
            "creator_name": cv.get("creator_name") or "—",
            "country_code": cc,
            "ad_objective_kind": ad_objective_kind,
            "cohort_mode": cohort,
            "reporting_tz": rep_tz,
            "is_legacy_plus8_tz": is_plus8,
            "thumbnail_url": f"/api/media/creative/{cr_id}",
            "primary_text": cv.get("primary_text") or "",
            "headline_text": cv.get("headline_text") or "",
            "description_text": cv.get("description_text") or "",
            "tracking_url": cv.get("tracking_url") or "",
            "post_id_locked": cv.get("post_id_locked") or "",
            "featured_skus": featured_skus,
            "linked_ads_cnt": int(sp_info.get("linked_ads_cnt") or 1),
            "runs_cnt": max(int(cv.get("independent_runs_cnt") or 0), int(sp_info.get("distinct_runs") or 1)),
            "post_format": cv.get("post_format"),
            "hook_tag": cv.get("hook_tag"),
            "selling_point_tag": cv.get("selling_point_tag"),
            "landing_value": cv.get("landing_value"),
            "l1": l1_info,
            "l2b": l2b_info,
            # Scores (`0%` CTR / Visit Rate positive weight!)
            "score_personal": score_personal,
            "score_global": score_global,
            "performance_score": score_personal,
            "alpha_score": score_personal,
            "intent_score": intent_score_i,
            "b2b_persona_score": b2b_persona,
            "paid_and_vip_bonus": paid_vip_bonus,
            "wholesale_vip_weight": wholesale_vip_weight,
            "score_breakdown": {
                "intent_pts": intent_pts,
                "persona_pts": persona_pts,
                "paid_vip_pts": paid_vip_pts,
                "ctr_visit_pts": 0.0,
                # Legacy alias keys for backward-compatible callers
                "paid_pts": paid_vip_pts,
                "checkout_pts": intent_pts,
                "inquiry_pts": persona_pts,
                "health_pts": 0.0,
            },
            "global_breakdown": {
                "lift_pts": lift_pts,
                "persona_pts": persona_pts,
                "vip_pts": vip_global_pts,
            },
            # Shrinkage & Lift metrics
            "mu_s": mu_s,
            "lambda_hat": round(lambda_hat_i, 3),
            "lift_vs_site": lift_i,
            "cpqi_usd": cpqi_usd,
            "cpqi_target_usd": cpqi_target,
            "messaging_conversations_cnt": csv_msg,
            "msg_cpr_usd": msg_cpr_usd,
            # Spend, Intent & Order metrics
            "spend_usd": round(spend, 2),
            "all_geo_spend_usd": round(all_spend, 2),
            "impressions": impr,
            "frequency": freq,
            "cpm_usd": cpm,
            "ctr_pct": ctr_pct,
            "cpc_usd": cpc,
            "outbound_clicks": clicks,
            "clean_visits": clean_visits,
            "clean_visit_rate_pct": clean_visit_rate_pct,
            "raw_visit_rate_pct": raw_visit_rate_pct,
            "click_to_visit_pct": clean_visit_rate_pct,
            "lpv_rate_pct": clean_visit_rate_pct,
            "qualified_intent_cnt": intent_cnt,
            "qualified_high_intent_cnt": intent_cnt,
            "dedup_ic_cnt": dedup_ic,
            "qualified_wa_cnt": qual_wa,
            "checkout_users_24h": dedup_ic,
            "vso_count": dedup_ic,
            "paid_orders_cnt": paid_cnt,
            "vpo_count": paid_cnt,
            "wa_high_intent_leads": qual_wa,
            "paid_revenue_usd": paid_rev,
            "paid_profit_usd": paid_profit,
            "net_poas": net_poas,
            "realized_cpa_usd": realized_cpa,
            "checkout_cpa_usd": cpqi_usd,
            "vso_cpa_usd": cpqi_usd,
            "breakeven_cpa_usd": b_cpa,
            "has_vip_wholesale_signal": has_vip_signal,
            "vip_400_orders_cnt": vip_400,
            "vip_600_orders_cnt": vip_600,
            # Persona & Fatigue & State Machine
            "persona_status": persona_status,
            "persona_badge_cn": persona_badge,
            "work_hours_pct": v_sa["work_hours_pct"] if v_sa else None,
            "office_flagship_pct": v_sa["office_flagship_pct"] if v_sa else None,
            "catalog_dwell_pct": v_sa["catalog_dwell_pct"] if v_sa else None,
            "hours_elapsed": hours_elapsed,
            "hours_left_48h": hours_left_48,
            "sentinel_link_anomaly": sentinel_link_anomaly,
            "verdict_code": verdict_code,
            "verdict_badge_cn": verdict_badge_cn,
            "verdict_sub_tag": verdict_sub_tag,
            "verdict_style": verdict_style,
            "action_guide_cn": action_guide_cn,
            "falsified_reason": falsified_tag,
            "is_fatigued": is_fatigued,
            "marginal_3d_cpqi_usd": marginal_3d_cpqi,
            "can_promote": can_promote,
            "can_blacklist": can_blacklist,
            "can_remix": can_remix,
            # Legacy compatibility fields
            "lifecycle_state": lc_state,
            "lifecycle_label_cn": verdict_badge_cn,
            "action_tag": legacy_action_tag,
            "action_label_cn": verdict_badge_cn,
            "command_banner": action_guide_cn,
            "latest_date_pt": sp_info.get("latest_date_pt"),
            "evidence_trace": evidence,
        }
        all_evaluated.append(card)

        # ---- Strict 4-Tab Routing (Zero Soup Mixing!) ----
        if cohort == "legacy_unverified":
            tab4_unverified_creatives.append(card)
        elif cohort == "legacy_falsified" or lc_state == "BLACKLISTED":
            tab4_falsified.append(card)
        elif cohort == "legacy_winner" or lc_state == "TOP10_ACTIVE":
            tab3_winners.append(card)
        else:
            # `standard_abo`
            if lc_state == "RETIRED" and verdict_code in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE"):
                tab4_falsified.append(card)
            else:
                tab1_personal.append(card)

        # ---- Cross-Site Top 10 Candidate Gate (Section 4.4) ----
        if (
            cohort in ("standard_abo", "legacy_winner")
            and lc_state != "BLACKLISTED"
            and ad_objective_kind != "MESSAGING"
            and spend >= 40.0
            and not sentinel_link_anomaly
            and (lift_i >= 1.10 or cpqi_beaten or profitable_paid)
        ):
            tab2_candidates.append(card)

    # Sort all tabs strictly by Horse-Race Score / Lift / Paid Profit — NEVER by visit rate!
    tab1_personal.sort(key=lambda x: (-x["score_personal"], -(x["qualified_intent_cnt"] * 10 + x["paid_orders_cnt"])))
    tab2_candidates.sort(key=lambda x: (-x["score_global"], -x["lift_vs_site"], -x["paid_orders_cnt"]))
    tab2_top10 = tab2_candidates[:10]
    tab3_winners.sort(key=lambda x: (-x["paid_orders_cnt"], -x["score_personal"], -x["spend_usd"]))
    tab4_falsified.sort(key=lambda x: (-x["spend_usd"], x["global_cr_id"]))
    tab4_unverified_creatives.sort(key=lambda x: (-x["all_geo_spend_usd"], x["global_cr_id"]))

    # Summarize isolated `legacy_unverified` snapshot rows (unbound wild campaigns + non-US/PR like `HK`)
    unv_where = ["(v.is_unregistered_wild = 1 OR v.country_code NOT IN ('US','PR') OR COALESCE(v.cohort_mode,'') = 'legacy_unverified')"]
    unv_params: list[Any] = []
    if site_ids is not None and site_ids:
        unv_where.append(f"v.site_id IN ({','.join('?' * len(site_ids))})")
        unv_params.extend(site_ids)
    unv_snapshots = [
        dict(r)
        for r in reg.con.execute(
            f"""
            SELECT v.site_id, v.ad_account_id, v.campaign_name_raw, v.country_code,
                   COUNT(*) AS rows_cnt,
                   ROUND(SUM(v.spend_usd), 2) AS spend_usd,
                   SUM(v.link_clicks) AS link_clicks,
                   SUM(v.fb_purchases) AS fb_purchases,
                   CASE
                       WHEN v.country_code NOT IN ('US','PR') THEN '非目标测试地区 (' || v.country_code || ')'
                       WHEN v.is_unregistered_wild = 1 THEN '未绑定追踪码历史计划'
                       ELSE '未满额关停/归因不全历史记录'
                   END AS quarantine_reason
            FROM v_ad_canonical_latest v
            WHERE {' AND '.join(unv_where)}
            GROUP BY v.site_id, v.ad_account_id, v.campaign_name_raw, v.country_code
            ORDER BY spend_usd DESC
            LIMIT 60
            """,
            unv_params,
        ).fetchall()
    ]
    unv_total_spend = round(sum(float(r["spend_usd"] or 0.0) for r in unv_snapshots), 2)

    # Weekly 30% Cross-Site Orthogonal Exploration Rate
    # Orthogonal exploration: share of `standard_abo` creatives whose `concept_id` spans >= 3 distinct sites (or >= total_active_sites if <3)
    active_sites_all = reg.list_sites(active_only=True)
    min_orth_sites = min(3, max(2, len(active_sites_all)))
    concept_sites_map: dict[str, set[str]] = {}
    for r_orth in reg.con.execute(
        "SELECT concept_id, site_id FROM creatives_vault WHERE cohort_mode = 'standard_abo' AND lifecycle_state NOT IN ('DRAFT','HARD_BLOCKED') AND concept_id IS NOT NULL"
    ).fetchall():
        concept_sites_map.setdefault(r_orth["concept_id"], set()).add(r_orth["site_id"])

    std_abo_all = [x for x in all_evaluated if x["cohort_mode"] == "standard_abo"]
    orth_hits = sum(1 for x in std_abo_all if len(concept_sites_map.get(x["l1"]["concept_id"], set())) >= min_orth_sites)
    orth_pct = round((orth_hits * 100.0 / len(std_abo_all)), 1) if std_abo_all else 0.0

    # Top 4 Command Summary Metrics
    active_sites_in_scope = [s for s in active_sites_all if (site_ids is None or s["site_id"] in site_ids)]
    max_safe_abo_slots = max(3, len(active_sites_in_scope) * 3)
    in_race_cnt = len(tab1_personal)
    protected_cnt = sum(1 for x in tab1_personal if x["verdict_code"] == "PROTECTED_48H")
    b2b_seed_cnt = sum(1 for x in tab1_personal if "B2B高潜苗子" in (x.get("verdict_sub_tag") or ""))
    link_hold_cnt = sum(1 for x in tab1_personal if x["verdict_code"] == "LINK_ANOMALY_HOLD")
    ready_promote_cnt = sum(1 for x in tab1_personal if x["verdict_code"] == "CHAMPION_PROMOTE")

    abo_spend_sum = sum(x["spend_usd"] for x in tab1_personal)
    main_spend_sum = sum(x["spend_usd"] for x in tab3_winners)
    active_spend_denom = abo_spend_sum + main_spend_sum
    abo_budget_share_pct = round(abo_spend_sum * 100.0 / active_spend_denom, 1) if active_spend_denom > 0 else 25.0

    # Staging slots (`X/3` for Stage B/C sites)
    staging_by_site: dict[str, list[dict[str, Any]]] = {}
    for sr_slot in reg.con.execute(
        "SELECT * FROM site_winner_staging_slots WHERE slot_status = 'WAITING_3_PACK' ORDER BY staged_at_gmt ASC"
    ).fetchall():
        if site_ids is None or sr_slot["site_id"] in site_ids:
            staging_by_site.setdefault(sr_slot["site_id"], []).append(dict(sr_slot))

    summary_cards = {
        "abo_slots": {
            "active_abo_count": in_race_cnt,
            "max_safe_slots": max_safe_abo_slots,
            "within_per_site_limit": in_race_cnt <= max_safe_abo_slots,
            "abo_budget_share_pct": abo_budget_share_pct,
            "target_share_range": "20%~30%",
        },
        "seed_radar": {
            "protected_48h_count": protected_cnt,
            "b2b_high_potential_count": b2b_seed_cnt,
            "link_anomaly_hold_count": link_hold_cnt,
        },
        "ready_to_promote": {
            "winner_count": ready_promote_cnt,
            "cpqi_target_usd": cpqi_target,
        },
        "clone_and_orthogonal": {
            "orthogonal_explore_pct": orth_pct,
            "orthogonal_target_pct": 30.0,
            "needs_new_external_concepts": orth_pct < 30.0,
        },
    }

    return {
        "ok": True,
        "cpqi_target_usd": cpqi_target,
        "gateway_outage_shield": gateway_shield,
        "site_priors": {k: v for k, v in all_site_priors.items() if (site_ids is None or k in site_ids)},
        "summary_cards": summary_cards,
        "staging_slots_by_site": staging_by_site,
        "tab1_personal_horse_race": tab1_personal,
        "tab2_global_top10": tab2_top10 if viewer_role == "ADMIN" else [],
        "tab3_main_and_legacy_winners": tab3_winners,
        "tab4_falsified_and_archive": {
            "falsified_blacklist": tab4_falsified,
            "legacy_unverified_creatives": tab4_unverified_creatives,
            "legacy_unverified_snapshots": unv_snapshots,
            "legacy_unverified_total_spend_usd": unv_total_spend,
        },
        "feature_enums": {
            "l1_product_lines": L1_PRODUCT_LINES,
            "l1_offer_structures": L1_OFFER_STRUCTURES,
            "l1_target_tiers": L1_TARGET_TIERS,
            "l2b_product_displays": L2B_PRODUCT_DISPLAYS,
            "l2b_scene_settings": L2B_SCENE_SETTINGS,
            "l2b_layout_types": L2B_LAYOUT_TYPES,
            "l2b_selling_points": L2B_SELLING_POINTS,
        },
        # All verified items (`standard_abo` + `legacy_winner` + `legacy_falsified`) for legacy callers
        "all_verified_items": [x for x in all_evaluated if x["cohort_mode"] != "legacy_unverified"],
        "all_scored_creatives": all_evaluated,
    }


def _empty_war_room_payload(cpqi_target: float, gateway_shield: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": True,
        "cpqi_target_usd": cpqi_target,
        "gateway_outage_shield": gateway_shield,
        "site_priors": {},
        "summary_cards": {
            "abo_slots": {"active_abo_count": 0, "max_safe_slots": 3, "within_per_site_limit": True, "abo_budget_share_pct": 0.0, "target_share_range": "20%~30%"},
            "seed_radar": {"protected_48h_count": 0, "b2b_high_potential_count": 0, "link_anomaly_hold_count": 0},
            "ready_to_promote": {"winner_count": 0, "cpqi_target_usd": cpqi_target},
            "clone_and_orthogonal": {"orthogonal_explore_pct": 0.0, "orthogonal_target_pct": 30.0, "needs_new_external_concepts": True},
        },
        "staging_slots_by_site": {},
        "tab1_personal_horse_race": [],
        "tab2_global_top10": [],
        "tab3_main_and_legacy_winners": [],
        "tab4_falsified_and_archive": {
            "falsified_blacklist": [],
            "legacy_unverified_creatives": [],
            "legacy_unverified_snapshots": [],
            "legacy_unverified_total_spend_usd": 0.0,
        },
        "feature_enums": {
            "l1_product_lines": L1_PRODUCT_LINES,
            "l1_offer_structures": L1_OFFER_STRUCTURES,
            "l1_target_tiers": L1_TARGET_TIERS,
            "l2b_product_displays": L2B_PRODUCT_DISPLAYS,
            "l2b_scene_settings": L2B_SCENE_SETTINGS,
            "l2b_layout_types": L2B_LAYOUT_TYPES,
            "l2b_selling_points": L2B_SELLING_POINTS,
        },
        "all_verified_items": [],
        "all_scored_creatives": [],
    }


# ---- Promotion State Machine (`Stage A` vs `Stage B/C`) & Blacklist ----

def promote_creative_to_main(
    reg: DynamicRegistry,
    global_cr_id: str,
    *,
    post_id: str = "",
) -> dict[str, Any]:
    """Lock `Post ID` and promote a winning creative to the site's 70% Main Pool with Stage A vs Stage B/C guidance."""
    cv = reg.con.execute("SELECT * FROM creatives_vault WHERE global_cr_id = ?", (global_cr_id,)).fetchone()
    if not cv:
        raise ValueError(f"未找到素材: {global_cr_id}")
    if cv["lifecycle_state"] == "BLACKLISTED" or cv["cohort_mode"] in ("legacy_falsified", "legacy_unverified"):
        raise ValueError("已证伪或未确权素材严禁晋升主力库")

    sid = cv["site_id"]
    now = utc_now_iso()
    locked_pid = (post_id or cv["post_id_locked"] or f"POST_{global_cr_id}").strip()

    # Check site's rolling 7-day optimization events (IC + Paid) to determine Stage A vs Stage B/C
    max_d_row = reg.con.execute(
        "SELECT MAX(COALESCE(settlement_date_pt, report_end_date)) AS md FROM v_ad_canonical_latest WHERE site_id = ?",
        (sid,),
    ).fetchone()
    anchor_d = (max_d_row["md"] if (max_d_row and max_d_row["md"]) else today_pt_str())[:10]
    d7_start = (_parse_iso_utc(anchor_d) - timedelta(days=6)).strftime("%Y-%m-%d")

    ev_7d = reg.con.execute(
        """
        SELECT COALESCE(SUM(checkouts_initiated), 0) AS ic_7d,
               COALESCE(SUM(fb_purchases), 0) AS pur_7d
        FROM v_ad_canonical_latest
        WHERE site_id = ? AND country_code IN ('US','PR')
          AND COALESCE(settlement_date_pt, report_end_date) >= ?
        """,
        (sid, d7_start),
    ).fetchone()
    ord_7d = reg.con.execute(
        """
        SELECT COUNT(DISTINCT customer_hash) AS ord_ic_7d,
               COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS ord_paid_7d
        FROM unified_orders
        WHERE site_id = ? AND is_internal_test = 0 AND settlement_date_pt >= ?
        """,
        (sid, d7_start),
    ).fetchone()

    ic_7d = max(int(ev_7d["ic_7d"] or 0), int(ord_7d["ord_ic_7d"] or 0))
    paid_7d = max(int(ev_7d["pur_7d"] or 0), int(ord_7d["ord_paid_7d"] or 0))

    reg.con.execute(
        """
        UPDATE creatives_vault
        SET lifecycle_state = 'TOP10_ACTIVE',
            post_id_locked = ?,
            promoted_at_gmt = ?
        WHERE global_cr_id = ?
        """,
        (locked_pid, now, global_cr_id),
    )

    if ic_7d < 50 and paid_7d < 10:
        stage = "STAGE_A_SHALLOW_ICEBREAK"
        title = "阶段 A（浅层破冰期 · 近7天结账事件 < 50）晋升指令"
        instruction = (
            f"已锁定原帖社交证明 Post ID `{locked_pid}` 并移入本站 70% 主力库。"
            f"当前本站近 7 天累计结账事件 `{ic_7d}/50`：请**仅在每周固定维护窗口（美东凌晨低谷期，每周最多 1 次）**引用该 Post ID 替换掉主力组内垫底废图，严禁高频编辑重置学习期！"
        )
        staging_count = 0
        ready_new_cbo = False
    else:
        stage = "STAGE_BC_STEADY_SCALE"
        reg.con.execute(
            """
            INSERT OR IGNORE INTO site_winner_staging_slots (site_id, global_cr_id, post_id_locked, slot_status, staged_at_gmt)
            VALUES (?, ?, ?, 'WAITING_3_PACK', ?)
            """,
            (sid, global_cr_id, locked_pid, now),
        )
        waiting = reg.con.execute(
            "SELECT global_cr_id FROM site_winner_staging_slots WHERE site_id = ? AND slot_status = 'WAITING_3_PACK' ORDER BY staged_at_gmt ASC",
            (sid,),
        ).fetchall()
        staging_count = len(waiting)
        ready_new_cbo = staging_count >= 3
        title = "阶段 B/C（稳产扩量期）防重置保护指令"
        if ready_new_cbo:
            batch_code = f"Winner_Scale_CBO_{sid}_{datetime.now(timezone.utc).strftime('%m%d')}"
            instruction = (
                f"🎉 本站【待组队胜图槽】已攒满 `{staging_count}/3` 张胜图（{', '.join(r['global_cr_id'] for r in waiting[:3])}）！"
                f"**严禁触碰正在稳定出单的老 Purchase 广告组**，请立即用这 3 张胜图引用各自 Post ID 新建独立 `{batch_code}`，后续每 48h 达标阶梯扩量 `+20%`。"
            )
        else:
            instruction = (
                f"**严禁触碰正在稳定出单的老 Purchase 广告组！** 系统已将 `{global_cr_id}`（Post ID `{locked_pid}`）放入本站【待组队胜图槽（当前 `{staging_count}/3` 张）】；"
                f"待再跑出 `{3 - staging_count}` 张胜图凑齐 3 张后，再新建独立 `Winner_Scale_CBO`（每 48h 达标扩量 +20%）。"
            )

    reg.con.commit()
    return {
        "ok": True,
        "global_cr_id": global_cr_id,
        "site_id": sid,
        "post_id_locked": locked_pid,
        "pixel_stage": stage,
        "ic_7d": ic_7d,
        "paid_7d": paid_7d,
        "staging_slot_count": staging_count,
        "ready_for_new_winner_cbo": ready_new_cbo,
        "title_cn": title,
        "instruction_cn": instruction,
    }


def confirm_falsified_to_blacklist(
    reg: DynamicRegistry,
    global_cr_id: str,
    *,
    reason_cn: str = "满窗0意向",
) -> dict[str, Any]:
    """Confirm stop on a falsified creative and lock its MD5 + pHash into Tab 4 Blacklist (`can_remix = False`)."""
    cv = reg.con.execute("SELECT * FROM creatives_vault WHERE global_cr_id = ?", (global_cr_id,)).fetchone()
    if not cv:
        raise ValueError(f"未找到素材: {global_cr_id}")
    clean_reason = str(reason_cn or "满窗0意向").strip()[:40]
    reg.con.execute(
        """
        UPDATE creatives_vault
        SET lifecycle_state = 'BLACKLISTED',
            falsified_reason = ?,
            t3_settled_at = COALESCE(t3_settled_at, ?)
        WHERE global_cr_id = ?
        """,
        (clean_reason, utc_now_iso(), global_cr_id),
    )
    reg.con.commit()
    return {
        "ok": True,
        "global_cr_id": global_cr_id,
        "lifecycle_state": "BLACKLISTED",
        "falsified_reason": clean_reason,
        "can_remix": False,
        "note": f"已归入【Tab 4 已证伪避坑黑名单（{clean_reason}）】，全库 MD5 + pHash >85% 防复投锁已激活，永久禁用改款。",
    }


# ---- Lossless Legacy Cohort Reclassification & `legacy_import/` Folder Importer ----

def reclassify_legacy_cohorts_and_audit(
    reg: DynamicRegistry,
    *,
    treat_all_existing_as_legacy: bool = False,
    legacy_cr_ids: list[str] | None = None,
    root_dir: Path | None = None,
) -> dict[str, Any]:
    """Losslessly reclassify historical records into the 4 PRD Chapter 二 cohorts (`legacy_winner`,
    `legacy_falsified`, `legacy_unverified`, `standard_abo`), compute missing MD5/pHash/L1/L2B fingerprints,
    and return the structured human-readable 《存量数据分仓体检清单》.
    """
    sentinel_min_pct = reg.get_float("clean_visit_sentinel_min_pct", 75.0)
    be_us = float(dynamic_breakeven_cpa(reg, "US")["breakeven_cpa_usd"])
    be_pr = float(dynamic_breakeven_cpa(reg, "PR")["breakeven_cpa_usd"])

    # 1. Isolate ALL unbound wild snapshots AND non-target-geo (`HK`, etc.) snapshots to `legacy_unverified`
    reg.con.execute(
        """
        UPDATE ad_insights_snapshots
        SET cohort_mode = 'legacy_unverified'
        WHERE is_unregistered_wild = 1
           OR global_cr_id IS NULL
           OR country_code NOT IN ('US', 'PR')
        """
    )

    # 2. Ensure 100% of creatives in `creatives_vault` have `file_md5`, `image_phash`, `color_signature_json`, and L1/L2B slots
    all_cvs = reg.con.execute("SELECT * FROM creatives_vault WHERE lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED')").fetchall()
    fingerprinted_images_count = 0
    for r in all_cvs:
        cv = dict(r)
        cr_id = cv["global_cr_id"]
        fp_rel = cv.get("file_path") or ""
        ph = cv.get("image_phash") or ""
        md5_h = cv.get("file_md5") or ""
        csig = cv.get("color_signature_json") or ""

        if root_dir and fp_rel and fp_rel != "imported_from_csv":
            abs_p = (root_dir / fp_rel) if not Path(fp_rel).is_absolute() else Path(fp_rel)
            if abs_p.exists() and abs_p.is_file():
                raw_b = abs_p.read_bytes()
                calc_md5, calc_ph = compute_bytes_md5_and_phash(raw_b)
                md5_h = calc_md5 or md5_h
                ph = calc_ph or ph
                if not csig:
                    csig = json.dumps(compute_image_color_signature(raw_b))

        if ph and ph != "0000000000000000":
            fingerprinted_images_count += 1

        inferred = infer_l1_and_l2b_features(cv.get("primary_text") or "", cv.get("headline_text") or "")
        reg.con.execute(
            """
            UPDATE creatives_vault
            SET file_md5 = ?,
                image_phash = ?,
                color_signature_json = COALESCE(NULLIF(?, ''), color_signature_json),
                concept_id = COALESCE(NULLIF(concept_id, ''), ?),
                l1_product_line = COALESCE(NULLIF(l1_product_line, ''), ?),
                l1_offer_structure = COALESCE(NULLIF(l1_offer_structure, ''), ?),
                l1_target_tier = COALESCE(NULLIF(l1_target_tier, ''), ?),
                l2b_product_display = COALESCE(NULLIF(l2b_product_display, ''), ?),
                l2b_scene_setting = COALESCE(NULLIF(l2b_scene_setting, ''), ?),
                l2b_layout_type = COALESCE(NULLIF(l2b_layout_type, ''), ?),
                l2b_selling_points_json = CASE
                    WHEN l2b_selling_points_json IS NULL OR l2b_selling_points_json IN ('', '[]') THEN ?
                    ELSE l2b_selling_points_json
                END
            WHERE global_cr_id = ?
            """,
            (
                md5_h,
                ph,
                csig,
                inferred["concept_id"],
                inferred["l1_product_line"],
                inferred["l1_offer_structure"],
                inferred["l1_target_tier"],
                inferred["l2b_product_display"],
                inferred["l2b_scene_setting"],
                inferred["l2b_layout_type"],
                json.dumps(inferred["l2b_selling_points"], ensure_ascii=False),
                cr_id,
            ),
        )

    # 3. Classify target legacy creatives according to PRD Chapter 二
    ord_wa_all, _ = _aggregate_orders_and_wa_by_creative(reg, None)
    vis_all = compute_visitor_sa_by_creative(reg.con, None)

    target_set = set(legacy_cr_ids) if legacy_cr_ids is not None else (
        {r["global_cr_id"] for r in all_cvs} if treat_all_existing_as_legacy else {r["global_cr_id"] for r in all_cvs if r["cohort_mode"] != "standard_abo"}
    )

    winners_list: list[dict[str, Any]] = []
    falsified_list: list[dict[str, Any]] = []
    unverified_cr_list: list[dict[str, Any]] = []

    for r in all_cvs:
        cr_id = r["global_cr_id"]
        if cr_id not in target_set:
            continue
        sid = r["site_id"]
        cc = str(r["target_country"] or "US").upper()
        be_ref = be_pr if cc == "PR" else be_us

        sp_row = reg.con.execute(
            """
            SELECT COALESCE(SUM(CASE WHEN country_code IN ('US','PR') THEN spend_usd ELSE 0 END), 0) AS target_sp,
                   COALESCE(SUM(CASE WHEN country_code NOT IN ('US','PR') THEN spend_usd ELSE 0 END), 0) AS off_sp,
                   COALESCE(SUM(CASE WHEN country_code IN ('US','PR') THEN link_clicks ELSE 0 END), 0) AS clk,
                   COALESCE(SUM(CASE WHEN country_code IN ('US','PR') THEN landing_page_views ELSE 0 END), 0) AS lpv,
                   COALESCE(SUM(CASE WHEN country_code IN ('US','PR') THEN checkouts_initiated ELSE 0 END), 0) AS csv_ic,
                   COALESCE(SUM(CASE WHEN country_code IN ('US','PR') THEN fb_purchases ELSE 0 END), 0) AS csv_pur
            FROM v_ad_canonical_latest
            WHERE global_cr_id = ? AND is_unregistered_wild = 0
            """,
            (cr_id,),
        ).fetchone()

        target_sp = round(float(sp_row["target_sp"] or 0.0), 2)
        off_sp = round(float(sp_row["off_sp"] or 0.0), 2)
        clk = int(sp_row["clk"] or 0)
        lpv = int(sp_row["lpv"] or 0)
        csv_ic = int(sp_row["csv_ic"] or 0)
        csv_pur = int(sp_row["csv_pur"] or 0)

        ow = ord_wa_all.get(cr_id, {})
        v_sa = vis_all.get(cr_id)
        clean_v = v_sa["clean_visits"] if (v_sa and v_sa["has_probe_data"]) else min(clk, lpv)
        clean_v_pct = min(100.0, round(clean_v * 100.0 / clk, 1)) if clk > 0 else 0.0

        first_party_ic = max(int(ow.get("dedup_ic_cnt") or 0), int(ow.get("paid_orders_cnt") or 0), int(v_sa["probe_checkout_sessions"]) if v_sa else 0)
        paid_cnt = int(ow.get("paid_orders_cnt") or 0) if first_party_ic > 0 else max(int(ow.get("paid_orders_cnt") or 0), csv_pur)
        dedup_ic = first_party_ic if first_party_ic > 0 else max(csv_ic, csv_pur)
        qual_wa = max(int(ow.get("qualified_wa_cnt") or 0), int(r["wa_high_intent_leads"] or 0))
        blended_cpa = round(target_sp / paid_cnt, 2) if paid_cnt > 0 else None

        # Four-Way Cohort Split Rules (PRD Section 二.2):
        # 1) `legacy_winner`: paid_cnt >= 2 OR (paid_cnt >= 1 AND blended_cpa <= breakeven * 0.85)
        if paid_cnt >= 2 or (paid_cnt >= 1 and blended_cpa is not None and blended_cpa <= be_ref * 0.85):
            new_cohort = "legacy_winner"
            new_lc = "TOP10_ACTIVE"
            f_reason = None
            winners_list.append(
                {
                    "global_cr_id": cr_id,
                    "site_id": sid,
                    "file_path": r["file_path"],
                    "spend_usd": target_sp,
                    "paid_cnt": paid_cnt,
                    "blended_cpa_usd": blended_cpa,
                    "breakeven_85pct_usd": round(be_ref * 0.85, 2),
                }
            )
        # 2) `legacy_falsified`: bound + US/PR spend >= $50 + clean_visit_rate >= 75% + 0 IC & 0 WA & 0 Paid
        elif target_sp >= 50.0 and clean_v_pct >= sentinel_min_pct and dedup_ic == 0 and qual_wa == 0 and paid_cnt == 0:
            new_cohort = "legacy_falsified"
            new_lc = "BLACKLISTED"
            f_reason = "历史满额0转化"
            falsified_list.append(
                {
                    "global_cr_id": cr_id,
                    "site_id": sid,
                    "file_path": r["file_path"],
                    "spend_usd": target_sp,
                    "clean_visit_rate_pct": clean_v_pct,
                    "reason": f_reason,
                }
            )
        # 3) `legacy_unverified`: < $25 premature stop, off-target geo, link broken, or ambiguous 1-order high-CPA historical record
        else:
            new_cohort = "legacy_unverified"
            new_lc = "RETIRED"
            f_reason = None
            if target_sp < 25.0:
                u_reason = f"未跑满 $25 提前关停 (${target_sp:.2f})"
            elif paid_cnt == 1 and blended_cpa and blended_cpa > be_ref * 0.85:
                u_reason = f"单笔孤立转化 CPA 偏高 (${blended_cpa:.2f} > 保本85%线 ${be_ref*0.85:.2f})·历史归档不计胜负"
            elif clean_v_pct < sentinel_min_pct:
                u_reason = f"历史洁净进站率偏低 ({clean_v_pct:.1f}% < 75%)·疑似断链"
            else:
                u_reason = f"花费未满 $50 提前停投 (${target_sp:.2f})"
            unverified_cr_list.append(
                {
                    "global_cr_id": cr_id,
                    "site_id": sid,
                    "file_path": r["file_path"],
                    "spend_usd": target_sp,
                    "off_geo_spend_usd": off_sp,
                    "paid_cnt": paid_cnt,
                    "reason": u_reason,
                }
            )

        reg.con.execute(
            """
            UPDATE creatives_vault
            SET cohort_mode = ?,
                lifecycle_state = ?,
                falsified_reason = COALESCE(?, falsified_reason)
            WHERE global_cr_id = ?
            """,
            (new_cohort, new_lc, f_reason, cr_id),
        )
        reg.con.execute(
            """
            UPDATE ad_insights_snapshots
            SET cohort_mode = CASE
                WHEN country_code NOT IN ('US', 'PR') OR is_unregistered_wild = 1 THEN 'legacy_unverified'
                ELSE ?
            END
            WHERE global_cr_id = ?
            """,
            (new_cohort, cr_id),
        )

    reg.con.commit()

    # Summarize quarantined `legacy_unverified` ad snapshot rows
    quarantined_rows = reg.con.execute(
        """
        SELECT COUNT(*) AS row_cnt,
               COALESCE(ROUND(SUM(spend_usd), 2), 0.0) AS spend_sum,
               SUM(CASE WHEN is_unregistered_wild = 1 THEN 1 ELSE 0 END) AS wild_rows,
               SUM(CASE WHEN country_code NOT IN ('US', 'PR') THEN 1 ELSE 0 END) AS off_geo_rows,
               SUM(CASE WHEN is_unregistered_wild = 0 AND country_code IN ('US', 'PR') THEN 1 ELSE 0 END) AS premature_or_ambig_rows
        FROM v_ad_canonical_latest
        WHERE cohort_mode = 'legacy_unverified'
        """
    ).fetchone()

    priors_after = compute_site_dynamic_priors(reg, None)
    return {
        "ok": True,
        "fingerprinted_creatives_total": fingerprinted_images_count,
        "tab3_legacy_winners_count": len(winners_list),
        "tab3_legacy_winners": winners_list,
        "tab4_legacy_falsified_count": len(falsified_list),
        "tab4_legacy_falsified": falsified_list,
        "legacy_unverified_creatives_count": len(unverified_cr_list),
        "legacy_unverified_creatives": unverified_cr_list,
        "legacy_unverified_snapshot_rows": int(quarantined_rows["row_cnt"] or 0),
        "legacy_unverified_spend_usd": float(quarantined_rows["spend_sum"] or 0.0),
        "legacy_unverified_breakdown": {
            "unbound_wild_rows": int(quarantined_rows["wild_rows"] or 0),
            "off_target_geo_rows": int(quarantined_rows["off_geo_rows"] or 0),
            "premature_or_ambiguous_bound_rows": int(quarantined_rows["premature_or_ambig_rows"] or 0),
        },
        "site_priors_after_clean_isolation": priors_after,
    }


# =========================================================================
# Single Source of Truth Brain (Unified Horse-Race Verdict & Blueprint Core)
# Powers ALL 5 Downstream Views with 0 Custom If-Else Forks:
# 1) Admin Homepage (`top3_must_do` + Chart 5)
# 2) Buyer Cockpit (`active_campaign_actions`)
# 3) Buyer Today Tasks (`《16:00 投手一条龙作战蓝图》`)
# 4) Admin & Buyer 4-Tab Horse Race War Room
# 5) Review Hub Standup Radar & Daily/Weekly/Monthly Periodic Reports
# =========================================================================


def count_orders_in_account_tz_window(
    reg: DynamicRegistry,
    *,
    site_id: str,
    local_date: str,
    account_tz: str,
    global_cr_id: str | None = None,
) -> dict[str, Any]:
    """Match orders to a specific ad account calendar date using its true UTC window (supports legacy `Asia/Shanghai` +8 accounts)."""
    start_utc, end_utc = account_day_utc_window(local_date, account_tz)
    clauses = [
        "site_id = ?",
        "is_internal_test = 0",
        "created_at_gmt >= ?",
        "created_at_gmt <= ?",
    ]
    params: list[Any] = [site_id, start_utc, end_utc]
    if global_cr_id:
        clauses.append("attributed_cr_id = ?")
        params.append(global_cr_id)

    rows = reg.con.execute(
        f"""
        SELECT order_id, customer_hash, payment_status, gross_paid_usd
        FROM unified_orders
        WHERE {' AND '.join(clauses)}
        """,
        params,
    ).fetchall()
    paid_n = sum(1 for r in rows if r["payment_status"] == "PAID")
    paid_rev = round(sum(float(r["gross_paid_usd"] or 0.0) for r in rows if r["payment_status"] == "PAID"), 2)
    uniq_checkouts = len({r["customer_hash"] for r in rows})
    return {
        "local_date": local_date,
        "account_tz": account_tz,
        "utc_window": [start_utc, end_utc],
        "paid_orders": paid_n,
        "paid_revenue_usd": paid_rev,
        "checkout_users": uniq_checkouts,
        "order_ids": [r["order_id"] for r in rows],
    }


def _map_verdict_to_unified_action(card: dict[str, Any]) -> tuple[str, str]:
    """Deterministically map a creative's verdict to a single operational action label."""
    vcode = str(card.get("verdict_code") or "PROTECTED_48H")
    if vcode == "LINK_ANOMALY_HOLD":
        return "HOLD_CHECK_TECH", "⚡ 链路排障挂起（严禁砍计划·先查斗篷/测速）"
    if vcode == "EARLY_LOW_CTR_FUSE":
        return "STOP_NOW", "🛑 24h极低CTR熔断·立即关停"
    if vcode == "FALSIFIED_STOP":
        return "STOP_NOW", "❌ 满窗证伪·立即关停止损"
    if vcode == "COST_OVER_CAP_TRIM":
        return "TRIM_COST", "⚠️ 成本超保本线·严禁加预算（下调预算或换新图）"
    if vcode == "CHAMPION_PROMOTE":
        return "SCALE_UP", "🏆 胜出待晋升·锁Post ID入主力(+20%)"
    if vcode == "MAIN_SERVING":
        if card.get("is_fatigued"):
            return "REFRESH_CREATIVE", "⚠️ 主力频次疲劳·建议补新图轮换"
        return "SCALE_UP", "🚀 主力稳产服役·顺势扩量(+20%)"
    if vcode == "PROTECTED_48H":
        return "PROTECTED_OBSERVE", str(card.get("verdict_badge_cn") or "🛡️ 48h保护期·严禁早砍")
    if vcode == "SETTLING_72H":
        return "SETTLING_OBSERVE", "⏳ 满48h等归因落袋"
    return "ISOLATED_LEGACY", "📦 历史未确权隔离"


def evaluate_running_ads_unified(
    reg: DynamicRegistry,
    *,
    site_ids: list[str] | None = None,
    viewer_role: str = "ADMIN",
    war_room_cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate EVERY creative and EVERY canonical running ad under ONE unified verdict engine."""
    if site_ids is not None and not site_ids:
        return {"war_room": _empty_war_room_payload(35.0, {"active": False}), "ads": [], "creatives_by_id": {}}

    war = war_room_cache or build_horse_race_war_room(reg, site_ids=site_ids, viewer_role=viewer_role)
    cpqi_target = float(war.get("cpqi_target_usd") or reg.get_float("cpqi_target_usd", 35.0))
    sentinel_min_pct = reg.get_float("clean_visit_sentinel_min_pct", 75.0)
    low_ctr_fuse_pct = reg.get_float("early_low_ctr_fuse_pct", 0.8)

    creatives_by_id: dict[str, dict[str, Any]] = {}
    for c in (war.get("all_scored_creatives") or []):
        act_code, act_lbl = _map_verdict_to_unified_action(c)
        c["unified_action_code"] = act_code
        c["unified_action_label_cn"] = act_lbl
        creatives_by_id[str(c["global_cr_id"])] = c

    where_site = f"WHERE v.site_id IN ({','.join('?' * len(site_ids))})" if site_ids else ""
    ad_rows = reg.con.execute(
        f"""
        WITH scoped AS (
            SELECT v.*,
                   COALESCE(
                       NULLIF(v.ad_id, ''),
                       COALESCE(NULLIF(v.campaign_id, ''), v.campaign_name_raw, '')
                       || '::' || COALESCE(NULLIF(v.adset_id, ''), v.adset_name, '')
                       || '::' || COALESCE(v.ad_name, '')
                   ) AS ent_key,
                   ROW_NUMBER() OVER (
                       PARTITION BY v.site_id,
                                    v.ad_account_id,
                                    COALESCE(
                                        NULLIF(v.ad_id, ''),
                                        COALESCE(NULLIF(v.campaign_id, ''), v.campaign_name_raw, '')
                                        || '::' || COALESCE(NULLIF(v.adset_id, ''), v.adset_name, '')
                                        || '::' || COALESCE(v.ad_name, '')
                                    ),
                                    v.country_code
                       ORDER BY COALESCE(v.settlement_date_pt, v.report_end_date) DESC, v.snapshot_id DESC
                   ) AS rn
            FROM v_ad_canonical_latest v
            {where_site}
        )
        SELECT v.site_id,
               s.site_display_name,
               COALESCE(u.display_name, '未指派') AS buyer_name,
               COALESCE(u.buyer_code, '—') AS buyer_code,
               v.ad_account_id,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.reporting_tz, 'America/Los_Angeles') END) AS reporting_tz,
               MAX(CASE WHEN v.rn = 1 THEN v.campaign_name_raw END) AS campaign_name_raw,
               MAX(CASE WHEN v.rn = 1 THEN v.base_series_name END) AS base_series_name,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.adset_id, '') END) AS adset_id,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.adset_name, v.base_series_name) END) AS adset_name,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.ad_id, '') END) AS ad_id,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.ad_name, v.campaign_name_raw) END) AS ad_name,
               COALESCE(MAX(CASE WHEN v.rn = 1 THEN v.global_cr_id END), MAX(v.global_cr_id)) AS global_cr_id,
               MAX(CASE WHEN v.rn = 1 THEN v.is_unregistered_wild END) AS is_wild,
               v.country_code,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.delivery_status, 'ACTIVE') END) AS delivery_status,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.budget_type, 'ABO') END) AS budget_type,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.daily_budget_usd, 25.0) END) AS daily_budget_usd,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.ad_objective_kind, 'WEBSITE_CONVERSION') END) AS ad_objective_kind,
               MAX(COALESCE(v.settlement_date_pt, v.report_end_date)) AS latest_date_pt,
               ROUND(SUM(v.spend_usd), 2) AS ad_spend_usd,
               SUM(v.impressions) AS ad_impressions,
               SUM(v.link_clicks) AS ad_clicks,
               SUM(v.landing_page_views) AS ad_lpv,
               SUM(v.checkouts_initiated) AS ad_ic,
               SUM(v.fb_purchases) AS ad_pur,
               SUM(COALESCE(v.messaging_conversations, 0)) AS ad_msg
        FROM scoped v
        LEFT JOIN sites s ON s.site_id = v.site_id
        LEFT JOIN site_buyer_assignments sba
               ON sba.site_id = v.site_id AND sba.effective_to_gmt IS NULL AND sba.assignment_role = 'PRIMARY_BUYER'
        LEFT JOIN users_and_buyers u ON u.user_id = sba.user_id
        GROUP BY v.site_id,
                 v.ad_account_id,
                 v.ent_key,
                 v.country_code
        ORDER BY ad_spend_usd DESC
        """,
        site_ids or [],
    ).fetchall()

    eval_be_cache: dict[tuple[str, str], float] = {}
    evaluated_ads: list[dict[str, Any]] = []
    for r in ad_rows:
        sid = str(r["site_id"])
        cc = str(r["country_code"] or "US").upper()
        cr_id = str(r["global_cr_id"]) if r["global_cr_id"] else None
        is_wild = bool(int(r["is_wild"] or 0) == 1 or not cr_id)
        ad_sp = float(r["ad_spend_usd"] or 0.0)
        ad_impr = int(r["ad_impressions"] or 0)
        ad_clk = int(r["ad_clicks"] or 0)
        ad_lpv = int(r["ad_lpv"] or 0)
        ad_ic = int(r["ad_ic"] or 0)
        ad_pur = int(r["ad_pur"] or 0)
        ad_msg = int(r["ad_msg"] or 0)
        ad_obj_kind = str(r["ad_objective_kind"] or "WEBSITE_CONVERSION").upper()
        is_msg_ad = ad_obj_kind == "MESSAGING"
        ad_ctr = round(ad_clk * 100.0 / ad_impr, 2) if ad_impr > 0 else 0.0
        ad_clean_v = min(ad_clk, ad_lpv) if ad_clk > 0 else ad_lpv
        ad_visit_pct = 100.0 if (is_msg_ad and ad_lpv == 0) else (min(100.0, round(ad_clean_v * 100.0 / ad_clk, 1)) if ad_clk > 0 else 100.0)
        rep_tz = str(r["reporting_tz"] or "America/Los_Angeles")
        eff_cc = cc if cc in ("US", "PR") else "US"
        if (sid, eff_cc) not in eval_be_cache:
            eval_be_cache[(sid, eff_cc)] = float(dynamic_breakeven_cpa(reg, eff_cc, sid)["breakeven_cpa_usd"])
        b_cpa = eval_be_cache[(sid, eff_cc)]

        if cr_id and cr_id in creatives_by_id and not is_wild:
            cr = creatives_by_id[cr_id]
            verdict_code = str(cr["verdict_code"])
            verdict_badge_cn = str(cr["verdict_badge_cn"])
            action_code = str(cr["unified_action_code"])
            action_label_cn = str(cr["unified_action_label_cn"])
            reason_cn = str(cr["action_guide_cn"])
            cpqi_usd = cr["cpqi_usd"]
            clean_visit_pct = float(cr["clean_visit_rate_pct"])
            ctr_pct = float(cr["ctr_pct"])
            spend_display = ad_sp if ad_sp > 0 else float(cr["spend_usd"])
            intent_cnt = int(cr["qualified_intent_cnt"])
            paid_cnt = int(cr["paid_orders_cnt"])
            realized_cpa = cr["realized_cpa_usd"]
            evidence = cr["evidence_trace"]
        else:
            intent_cnt = max(ad_ic, ad_pur) + ad_msg
            paid_cnt = ad_pur
            cpqi_usd = round(ad_sp / intent_cnt, 2) if (intent_cnt > 0 and ad_sp > 0) else None
            realized_cpa = round(ad_sp / paid_cnt, 2) if paid_cnt > 0 else None
            clean_visit_pct = ad_visit_pct
            ctr_pct = ad_ctr
            spend_display = ad_sp
            eff_target = 15.0 if is_msg_ad else cpqi_target

            if (not is_msg_ad) and ad_sp >= 15.0 and ad_clk > 0 and ad_visit_pct < sentinel_min_pct:
                verdict_code = "LINK_ANOMALY_HOLD"
                verdict_badge_cn = "⚡ 链路排障挂起·未绑码"
                action_code = "HOLD_CHECK_TECH"
                action_label_cn = "⚡ 链路排障挂起（严禁砍计划·先查斗篷/测速并补绑C码）"
                reason_cn = f"严禁盲砍！花费 ${ad_sp:.2f} 但洁净进站率仅 {ad_visit_pct:.1f}%（<{sentinel_min_pct:g}%），请先查斗篷/落地页测速并执行广告归位绑回 Cxxxx。"
            elif ad_sp >= 25.0 and ad_impr >= 400 and ad_ctr < low_ctr_fuse_pct and intent_cnt == 0:
                verdict_code = "EARLY_LOW_CTR_FUSE"
                verdict_badge_cn = "🛑 24h极低CTR熔断·未绑码"
                action_code = "STOP_NOW"
                action_label_cn = "🛑 24h极低CTR熔断·立即关停"
                reason_cn = f"未绑追踪码且外链点击率仅 {ad_ctr:.2f}%（<{low_ctr_fuse_pct:g}%），花费 ${ad_sp:.2f} 零意向，请立即关停。"
            elif (ad_sp >= (20.0 if is_msg_ad else 50.0)) and intent_cnt == 0 and paid_cnt == 0:
                verdict_code = "FALSIFIED_STOP"
                verdict_badge_cn = "❌ 满窗证伪关停·未绑码"
                action_code = "STOP_NOW"
                action_label_cn = "❌ 满窗证伪·立即关停止损"
                reason_cn = f"未绑追踪码且累计花费 ${ad_sp:.2f} 仍 0 转化，请立即关停止损并杜绝无码裸奔。"
            else:
                verdict_code = "UNBOUND_WILD"
                verdict_badge_cn = "🔗 未绑追踪码裸奔"
                action_code = "RECLAIM_CODE"
                action_label_cn = "🔗 立即归位绑回 Cxxxx 追踪码"
                reason_cn = f"该在跑广告（花费 ${ad_sp:.2f}）缺少独立站 Cxxxx 追踪短码，请在名称中补写 Cxxxx 或在【生成投放链接】归位。"

            cited_ads = build_cited_ads(
                reg.con,
                site_ids=[sid],
                campaign_name=str(r["campaign_name_raw"]),
                limit=4,
            )
            evidence = make_evidence_trace(
                summary_reason_cn=reason_cn,
                formula_breakdown=[
                    {"label": "广告花费", "raw_value": f"${ad_sp:.2f}", "weight": 1.0, "contribution": ad_sp},
                    {"label": "有效成效 / 单次成本", "raw_value": f"{intent_cnt}次 / {'—' if cpqi_usd is None else '$'+str(cpqi_usd)}", "weight": 0.55, "contribution": intent_cnt},
                    {"label": "进站率哨兵", "raw_value": "消息互动免检" if is_msg_ad else f"{clean_visit_pct:.1f}%", "weight": 0.0, "contribution": 0.0},
                ],
                cited_ads=cited_ads,
                cited_orders=[],
                cited_visitors={"total_n": 0, "flagship_device_pct": 0.0, "residential_network_pct": 0.0, "deep_browse_pct": 0.0},
                cited_benchmarks=[
                    {"label": "目标单次成效成本", "value": f"${eff_target:.2f}"},
                    {"label": "落地页进站率下限", "value": f"{sentinel_min_pct:.0f}%"},
                ],
                viewer_role=viewer_role,
            )

        evaluated_ads.append(
            {
                "site_id": sid,
                "site_name": r["site_display_name"] or sid,
                "buyer_name": r["buyer_name"],
                "buyer_code": r["buyer_code"],
                "ad_account_id": r["ad_account_id"],
                "reporting_tz": rep_tz,
                "is_legacy_plus8_tz": is_legacy_plus8_timezone(rep_tz),
                "campaign_name": r["campaign_name_raw"],
                "campaign_name_raw": r["campaign_name_raw"],
                "adset_id": r["adset_id"],
                "adset_name": r["adset_name"],
                "ad_id": r["ad_id"],
                "ad_name": r["ad_name"],
                "global_cr_id": cr_id,
                "is_unbound_wild": is_wild,
                "country_code": cc,
                "ad_objective_kind": ad_obj_kind,
                "delivery_status": str(r["delivery_status"] or "ACTIVE").upper(),
                "budget_type": str(r["budget_type"] or "ABO").upper(),
                "daily_budget_usd": float(r["daily_budget_usd"] or 25.0),
                "spend_usd": round(spend_display, 2),
                "ad_row_spend_usd": round(ad_sp, 2),
                "ctr_pct": ctr_pct,
                "clean_visit_rate_pct": clean_visit_pct,
                "click_to_visit_pct": clean_visit_pct,
                "qualified_intent_cnt": intent_cnt,
                "messaging_conversations_cnt": ad_msg,
                "checkout_users_cnt": intent_cnt,
                "paid_orders_cnt": paid_cnt,
                "cpqi_usd": cpqi_usd,
                "cpqi_target_usd": cpqi_target,
                "realized_cpa_usd": realized_cpa,
                "breakeven_cpa_usd": b_cpa,
                "verdict_code": verdict_code,
                "verdict_badge_cn": verdict_badge_cn,
                "action_code": action_code,
                "action_label_cn": action_label_cn,
                "reason_cn": reason_cn,
                "evidence_trace": evidence,
            }
        )

    return {
        "war_room": war,
        "ads": evaluated_ads,
        "creatives_by_id": creatives_by_id,
    }


def _dedup_ads_by_display_name(ads_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse duplicate copies sharing the exact same ad account, display name & verdict so the UI never prints 8 identical pills."""
    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    for a in ads_list:
        acc_id = str(a.get("ad_account_id") or "").strip()
        raw_name = str(a.get("ad_name") or a.get("campaign_name_raw") or a.get("campaign_name") or a.get("ad_id") or "未命名计划").strip()
        key = (acc_id, raw_name, str(a.get("verdict_code") or ""))
        if key not in grouped:
            grouped[key] = {**a, "ad_name": raw_name, "merged_count": 1}
        else:
            g = grouped[key]
            g["merged_count"] = int(g["merged_count"]) + 1
            g["spend_usd"] = round(float(g["spend_usd"] or 0.0) + float(a.get("ad_row_spend_usd") or a.get("spend_usd") or 0.0), 2)
            g["ad_row_spend_usd"] = g["spend_usd"]
    out = list(grouped.values())
    for item in out:
        if item["merged_count"] > 1:
            item["ad_name"] = f"{item['ad_name']} (共{item['merged_count']}条同名副本)"
    out.sort(key=lambda x: -float(x.get("spend_usd") or 0.0))
    return out


def build_site_1600_battle_blueprints(
    reg: DynamicRegistry,
    site_ids: list[str] | None = None,
    *,
    viewer_role: str = "ADMIN",
    unified_eval: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build per-site data-driven daily structure, stop/scale & ABO/CBO budget plan:
    - Has proven winner (`CPA <= breakeven` or `CPQI <= target`): `1 Main CBO (70%) + 1 Test ABO (<=3 sets, 1 set = 1 ad)`.
    - No proven winner: DO NOT open CBO (`$0`); run ONLY `1 Test ABO` with at most `3` equal-budget test ad sets (`1 set = 1 ad`).
    - ABO per-set daily budget computed from site's real historical CPC & conversion cost (separating Website vs Messaging tracks),
      falling back to defaults (`$25` website / `$8` messaging) ONLY when the site has 0 historical data.
    """
    sites = reg.list_sites(active_only=True)
    if site_ids is not None:
        sites = [s for s in sites if s["site_id"] in site_ids]
    if not sites:
        return []

    target_sids = [s["site_id"] for s in sites]
    ueval = unified_eval or evaluate_running_ads_unified(reg, site_ids=target_sids, viewer_role=viewer_role)
    war = ueval["war_room"]
    ads_all = ueval["ads"]
    schedule_pt = str(reg.get_hyperparam("recommended_ad_schedule_start_pt", "04:00") or "04:00").strip('"')
    max_cbo_step = reg.get_float("cbo_max_scale_step_pct", 0.20)
    cpqi_target = float(war.get("cpqi_target_usd") or reg.get_float("cpqi_target_usd", 35.0))
    mmdd = today_pt_str()[5:].replace("-", "")

    INACTIVE_STATUSES = {"PAUSED", "INACTIVE", "ARCHIVED", "DELETED", "COMPLETED", "OFF", "NOT_DELIVERING", "0"}

    plans: list[dict[str, Any]] = []
    for s in sites:
        sid = s["site_id"]
        site_cap = max(0.0, float(s["daily_budget_cap_usd"] or 250.0))
        sec_cap = max(0.0, float(s["secondary_geo_cap_usd"] or 40.0))
        max_abo_slots = 3
        b_cpa = float(dynamic_breakeven_cpa(reg, "US", sid)["breakeven_cpa_usd"])

        # ---- 1. Data-Driven Historical CPC & Cost-Per-Result Calculation (Website vs Messaging) ----
        hist_row = reg.con.execute(
            """
            SELECT
                SUM(CASE WHEN COALESCE(ad_objective_kind, 'WEBSITE_CONVERSION') != 'MESSAGING' THEN spend_usd ELSE 0 END) AS web_sp,
                SUM(CASE WHEN COALESCE(ad_objective_kind, 'WEBSITE_CONVERSION') != 'MESSAGING' THEN link_clicks ELSE 0 END) AS web_clk,
                SUM(CASE WHEN COALESCE(ad_objective_kind, 'WEBSITE_CONVERSION') != 'MESSAGING' THEN (checkouts_initiated + fb_purchases) ELSE 0 END) AS web_conv,
                SUM(CASE WHEN COALESCE(ad_objective_kind, 'WEBSITE_CONVERSION') = 'MESSAGING' THEN spend_usd ELSE 0 END) AS msg_sp,
                SUM(CASE WHEN COALESCE(ad_objective_kind, 'WEBSITE_CONVERSION') = 'MESSAGING' THEN link_clicks ELSE 0 END) AS msg_clk,
                SUM(CASE WHEN COALESCE(ad_objective_kind, 'WEBSITE_CONVERSION') = 'MESSAGING' THEN COALESCE(messaging_conversations, 0) ELSE 0 END) AS msg_conv
            FROM v_ad_canonical_latest
            WHERE site_id = ? AND country_code IN ('US', 'PR')
            """,
            (sid,),
        ).fetchone()

        web_sp = float(hist_row["web_sp"] or 0.0) if hist_row else 0.0
        web_clk = int(hist_row["web_clk"] or 0) if hist_row else 0
        msg_sp = float(hist_row["msg_sp"] or 0.0) if hist_row else 0.0
        msg_clk = int(hist_row["msg_clk"] or 0) if hist_row else 0
        msg_conv = int(hist_row["msg_conv"] or 0) if hist_row else 0

        eff_cpqi_anchor = min(cpqi_target, round(b_cpa * 0.38, 2))
        max_per_set_cap = max(10.0, math.floor((site_cap * 0.35) / max_abo_slots))

        if web_clk >= 10 and web_sp > 0:
            real_web_cpc = round(web_sp / web_clk, 2)
            click_sample_floor = 18.0 * real_web_cpc
            verify_48h_anchor = (1.5 * eff_cpqi_anchor) / 2.0
            raw_web_set = int(round(0.5 * click_sample_floor + 0.5 * verify_48h_anchor))
            per_abo_usd = float(max(15, min(int(min(35.0, max_per_set_cap)), raw_web_set)))
            abo_budget_basis_cn = (
                f"基于本站历史真实点击单价 ${real_web_cpc:.2f}（保底日均 ~18 次点击）与保本线 ${b_cpa:.0f} 自动推算为 ${per_abo_usd:g}/组/天"
            )
            is_cold_start_budget = False
        else:
            real_web_cpc = None
            per_abo_usd = float(min(25.0, max_per_set_cap))
            abo_budget_basis_cn = f"本站暂无足够历史点击样本，按冷启动默认 ${per_abo_usd:g}/组/天兜底（上传 CSV 后自动按真实 CPC 校准）"
            is_cold_start_budget = True

        if site_cap < 45.0:
            max_abo_slots = min(max_abo_slots, max(1, int(site_cap // 5.0))) if site_cap >= 10.0 else 0
            per_abo_usd = float(min(per_abo_usd, max(5.0, math.floor(site_cap / max(1, max_abo_slots)))))
            if is_cold_start_budget:
                abo_budget_basis_cn = f"按本站低日预算上限 ${site_cap:g} 自适应收敛为 ${per_abo_usd:g}/组/天"

        if (msg_clk >= 4 or msg_conv >= 1) and msg_sp > 0:
            real_msg_cpc = round(msg_sp / max(1, msg_clk), 2)
            real_msg_cpr = round(msg_sp / msg_conv, 2) if msg_conv > 0 else round(real_msg_cpc * 4.5, 2)
            raw_msg_set = int(round(max(8.0 * real_msg_cpc, 1.25 * min(16.0, real_msg_cpr))))
            per_abo_msg_usd = float(max(5, min(20, raw_msg_set)))
            msg_budget_basis_cn = f"若上【消息互动/WA】目标：按本站历史单次对话成本 ${real_msg_cpr:.2f} 自动推算为 ${per_abo_msg_usd:g}/组/天"
        else:
            real_msg_cpr = None
            per_abo_msg_usd = 8.0
            msg_budget_basis_cn = "若上【消息互动/WA】目标：暂无互动历史样本时默认起步 $8/组/天"
        if site_cap > 0 and per_abo_msg_usd > site_cap:
            per_abo_msg_usd = round(max(5.0, math.floor(site_cap)) if site_cap >= 5.0 else site_cap, 2)

        # ---- 2. Active Plan Verdicts (Strictly Excluding `PAUSED/INACTIVE` & Deduplicating Copy Rows) ----
        site_ads = [
            a
            for a in ads_all
            if a["site_id"] == sid
            and (float(a.get("ad_row_spend_usd") or a.get("spend_usd") or 0.0) > 0 or a["delivery_status"] not in INACTIVE_STATUSES)
        ]
        active_site_ads = [a for a in ads_all if a["site_id"] == sid and a["delivery_status"] not in INACTIVE_STATUSES]
        site_tab1 = [c for c in (war.get("tab1_personal_horse_race") or []) if c["site_id"] == sid]
        site_tab3 = [c for c in (war.get("tab3_main_and_legacy_winners") or []) if c["site_id"] == sid]

        pause_ads = _dedup_ads_by_display_name(
            [a for a in active_site_ads if a["verdict_code"] in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE") and a["country_code"] in ("US", "PR")]
        )
        hold_tech_ads = _dedup_ads_by_display_name(
            [a for a in active_site_ads if a["verdict_code"] == "LINK_ANOMALY_HOLD" and a["country_code"] in ("US", "PR")]
        )
        unbound_ads = _dedup_ads_by_display_name(
            [a for a in active_site_ads if a["verdict_code"] == "UNBOUND_WILD" and a["country_code"] in ("US", "PR") and float(a.get("spend_usd") or 0) > 0]
        )

        # Genuine proven winners strictly separated into Website Conversion vs Messaging tracks!
        all_eligible_winners = [
            c
            for c in (site_tab1 + site_tab3)
            if c["verdict_code"] in ("CHAMPION_PROMOTE", "MAIN_SERVING") and not c.get("is_fatigued")
        ]
        scale_winners = [
            c for c in all_eligible_winners if c.get("ad_objective_kind", "WEBSITE_CONVERSION") != "MESSAGING"
        ]
        messaging_winners = [
            c for c in all_eligible_winners if c.get("ad_objective_kind", "WEBSITE_CONVERSION") == "MESSAGING"
        ]
        cost_over_cap_creatives = [
            c for c in (site_tab1 + site_tab3) if c["verdict_code"] == "COST_OVER_CAP_TRIM"
        ]

        # Surviving ABO test slots: count ONLY creatives that currently have an active running ABO ad in `active_site_ads`!
        active_abo_budget_by_cr: dict[str, float] = {}
        seen_abo_sets: set[tuple[str, str, str]] = set()
        acct_sets_by_cr: dict[str, set[str]] = {}
        for a in site_ads:
            cid_any = a.get("global_cr_id")
            acc_any = str(a.get("ad_account_id") or "").strip()
            if cid_any and acc_any:
                acct_sets_by_cr.setdefault(str(cid_any), set()).add(acc_any)
        accts_by_cr = {cid_k: " / ".join(sorted(vals)) for cid_k, vals in acct_sets_by_cr.items()}

        for a in active_site_ads:
            cid = a.get("global_cr_id")
            if not cid or str(a.get("budget_type") or "ABO").upper() != "ABO":
                continue
            set_key = (
                str(cid),
                str(a.get("ad_account_id") or ""),
                str(a.get("adset_id") or a.get("adset_name") or a.get("campaign_name_raw") or a.get("ad_id") or ""),
            )
            if set_key not in seen_abo_sets:
                seen_abo_sets.add(set_key)
                active_abo_budget_by_cr[str(cid)] = round(
                    active_abo_budget_by_cr.get(str(cid), 0.0) + float(a.get("daily_budget_usd") or per_abo_usd),
                    2,
                )

        surviving_abo_crs = [
            c
            for c in site_tab1
            if c["verdict_code"] in ("PROTECTED_48H", "SETTLING_72H", "LINK_ANOMALY_HOLD")
            and c["global_cr_id"] in active_abo_budget_by_cr
        ][: (max_abo_slots if max_abo_slots > 0 else 3)]
        occupied_slots = len(surviving_abo_crs)
        raw_protected_abo_usd = round(sum(active_abo_budget_by_cr[c["global_cr_id"]] for c in surviving_abo_crs), 2)
        protected_abo_running_usd = round(min(site_cap, raw_protected_abo_usd), 2)

        freed_slots = max(0, max_abo_slots - occupied_slots)
        new_abo_adsets_cnt = 0 if site_cap < 10.0 else freed_slots

        n_win = len(scale_winners)
        has_proven_winner = n_win > 0

        # Ensure new ABO slots fit cleanly within remaining daily cap (and leave room for proven winner on low-cap sites)
        rem_after_protected = round(max(0.0, site_cap - protected_abo_running_usd), 2)
        avail_for_new_abo = rem_after_protected
        if has_proven_winner and site_cap < 45.0 and rem_after_protected >= 10.0:
            avail_for_new_abo = round(max(0.0, rem_after_protected - round(site_cap * 0.50, 2)), 2)
        if per_abo_usd > 0:
            new_abo_adsets_cnt = min(new_abo_adsets_cnt, int(math.floor((avail_for_new_abo + 1e-9) / per_abo_usd)))
        else:
            new_abo_adsets_cnt = 0
        new_abo_total_usd = round(new_abo_adsets_cnt * per_abo_usd, 2)
        active_abo_today_usd = round(protected_abo_running_usd + new_abo_total_usd, 2)

        # ---- 3. System-Determined `1-1-1` / CBO Campaign Structure & Exact Cent Budget Invariant ----
        rem_after_abo = round(max(0.0, site_cap - active_abo_today_usd), 2)
        has_active_pr = any(a["country_code"] == "PR" and a["delivery_status"] not in INACTIVE_STATUSES for a in site_ads)
        if has_proven_winner and has_active_pr and rem_after_abo >= 15.0:
            feeder_pr_budget = round(min(sec_cap, rem_after_abo, float(math.floor(rem_after_abo * 0.15))), 2)
            if feeder_pr_budget < 5.0:
                feeder_pr_budget = 0.0
        else:
            feeder_pr_budget = 0.0

        max_cbo_room = round(max(0.0, site_cap - active_abo_today_usd - feeder_pr_budget), 2)

        cbo_row = reg.con.execute(
            """
            WITH entity_latest AS (
                SELECT v.*,
                       ROW_NUMBER() OVER (
                           PARTITION BY v.ad_account_id,
                                        COALESCE(
                                            NULLIF(v.ad_id, ''),
                                            COALESCE(NULLIF(v.campaign_id, ''), v.campaign_name_raw, '')
                                            || '::' || COALESCE(NULLIF(v.adset_id, ''), v.adset_name, '')
                                            || '::' || COALESCE(v.ad_name, '')
                                        ),
                                        v.country_code
                           ORDER BY COALESCE(v.settlement_date_pt, v.report_end_date) DESC, v.snapshot_id DESC
                       ) AS rn
                FROM v_ad_canonical_latest v
                WHERE v.site_id = ?
            ),
            site_max_d AS (
                SELECT MAX(COALESCE(settlement_date_pt, report_end_date)) AS max_d
                FROM v_ad_canonical_latest
                WHERE site_id = ?
            )
            SELECT COALESCE(MAX(e.daily_budget_usd), 0) AS cur_b
            FROM entity_latest e
            JOIN site_max_d m ON COALESCE(e.settlement_date_pt, e.report_end_date) = m.max_d
            WHERE e.rn = 1
              AND e.country_code = 'US'
              AND e.budget_type = 'CBO'
              AND COALESCE(e.ad_objective_kind, 'WEBSITE_CONVERSION') != 'MESSAGING'
              AND UPPER(COALESCE(e.delivery_status, 'ACTIVE')) NOT IN ('PAUSED', 'INACTIVE', 'ARCHIVED', 'DELETED', 'COMPLETED', 'OFF', 'NOT_DELIVERING', '0')
            """,
            (sid, sid),
        ).fetchone()
        cur_cbo = float(cbo_row["cur_b"] or 0.0) if cbo_row else 0.0

        test_111_reason_cn = "系统按 1-1-1（1系列=1组=1广告，关闭系列预算）排布新测素材：确保系列层级导表保留单组预算与 Cxxxx 归因，关停废图互不干扰。"

        if n_win == 0:
            rec_primary_cbo = 0.0
            winner_campaigns_cnt = 0
            cbo_action = "NO_WINNER_DO_NOT_OPEN_CBO"
            winner_reason_cn = "当前无跑赢保本线的网站赢家，系统锁死不开主力系列预算($0)，仅跑 1-1-1 独立测款系列"
        elif n_win == 1:
            base_cbo = cur_cbo if cur_cbo > 0 else min(round(site_cap * 0.70, 2), max_cbo_room)
            scaled_cbo = float(math.floor(base_cbo * (1.0 + min(0.20, max_cbo_step))))
            rec_primary_cbo = round(min(max_cbo_room, max(min(base_cbo, max_cbo_room), scaled_cbo)), 2)
            winner_campaigns_cnt = 1
            cbo_action = "SCALE_UP_20PCT" if rec_primary_cbo > cur_cbo else "STEADY_70PCT_MAIN"
            winner_reason_cn = "当前仅 1 条达标赢家，保持独立 1-1-1 赢家系列稳产扩量 +20%（满 2 条赢家再合入系列预算池防偏心）"
        else:
            base_cbo = cur_cbo if cur_cbo > 0 else min(round(site_cap * 0.70, 2), max_cbo_room)
            scaled_cbo = float(math.floor(base_cbo * (1.0 + min(0.20, max_cbo_step))))
            rec_primary_cbo = round(min(max_cbo_room, max(min(base_cbo, max_cbo_room), scaled_cbo)), 2)
            winner_campaigns_cnt = 1
            cbo_action = "SCALE_UP_20PCT" if rec_primary_cbo > cur_cbo else "STEADY_70PCT_MAIN"
            winner_reason_cn = "已有 >=2 条达标赢家，合入 1 个主力销量系列（开启赋能型广告系列预算=开 On · 最高数量竞价）自动择优放量"

        feeder_pr_abo_usd = round(feeder_pr_budget, 2)
        total_recommended = round(rec_primary_cbo + protected_abo_running_usd + new_abo_total_usd + feeder_pr_abo_usd, 2)
        if total_recommended > site_cap:
            overflow = round(total_recommended - site_cap, 2)
            if rec_primary_cbo >= overflow:
                rec_primary_cbo = round(rec_primary_cbo - overflow, 2)
            elif feeder_pr_abo_usd >= overflow:
                feeder_pr_abo_usd = round(feeder_pr_abo_usd - overflow, 2)
                feeder_pr_budget = feeder_pr_abo_usd
            elif new_abo_adsets_cnt > 0 and per_abo_usd > 0:
                while new_abo_adsets_cnt > 0 and round(rec_primary_cbo + protected_abo_running_usd + round(new_abo_adsets_cnt * per_abo_usd, 2) + feeder_pr_abo_usd, 2) > site_cap:
                    new_abo_adsets_cnt -= 1
                new_abo_total_usd = round(new_abo_adsets_cnt * per_abo_usd, 2)
            total_recommended = round(rec_primary_cbo + protected_abo_running_usd + new_abo_total_usd + feeder_pr_abo_usd, 2)

        new_ads_cnt = new_abo_adsets_cnt
        new_test_campaigns_cnt = new_abo_adsets_cnt
        pr_campaigns_cnt = 1 if feeder_pr_abo_usd > 0 else 0
        campaigns_total_cnt = winner_campaigns_cnt + occupied_slots + new_test_campaigns_cnt + pr_campaigns_cnt
        active_abo_today_usd = round(protected_abo_running_usd + new_abo_total_usd, 2)
        abo_pool_cap_usd = active_abo_today_usd

        assert (
            round(rec_primary_cbo + protected_abo_running_usd + new_abo_total_usd + feeder_pr_abo_usd, 2) == total_recommended
            and total_recommended <= site_cap + 1e-6
        ), f"Budget invariant violated on {sid}: {rec_primary_cbo}+{protected_abo_running_usd}+{new_abo_total_usd}+{feeder_pr_abo_usd}={total_recommended} (cap {site_cap})"

        structure_decision_reason_cn = f"{winner_reason_cn}；{test_111_reason_cn}"
        if n_win == 0:
            structure_mode_cn = f"{occupied_slots + new_test_campaigns_cnt} 个 1-1-1 独立测款系列（当前无达标网站赢家，锁死不开主力系列预算 $0）"
            cbo_vs_abo_answer_cn = winner_reason_cn
        elif n_win == 1:
            structure_mode_cn = f"1 个独立 1-1-1 赢家扩量系列（${rec_primary_cbo:g}/天） + {occupied_slots + new_test_campaigns_cnt} 个 1-1-1 独立测款系列"
            cbo_vs_abo_answer_cn = f"{winner_reason_cn}；今日新上素材一律按 1-1-1（1系列=1组=1广告，关闭系列预算）排布"
        else:
            structure_mode_cn = f"1 个主力 CBO 销量系列（${rec_primary_cbo:g}/天） + {occupied_slots + new_test_campaigns_cnt} 个 1-1-1 独立测款系列"
            cbo_vs_abo_answer_cn = f"{winner_reason_cn}；今日新上素材一律按 1-1-1（1系列=1组=1广告，关闭系列预算）排布"

        abo_distribution_rule_cn = (
            f"新建的 {new_test_campaigns_cnt} 个 1-1-1 独立测款系列按等额起步：网站转化填 ${per_abo_usd:g}/组/天（消息互动填 ${per_abo_msg_usd:g}/组/天）；"
            + (
                f"已在跑保护期的 {occupied_slots} 个组保持原预算（合计 ${protected_abo_running_usd:g}/天）不动，严禁中途改预算重置学习期。"
                if occupied_slots > 0
                else "1 系列 = 1 组 = 1 条广告（关闭系列预算），跑满 48 小时再看去留。"
            )
        )

        # ---- 4. Plain-Chinese Step-by-Step Instructions (Zero OA Workorder Clutter!) ----
        step_lines: list[str] = []
        if pause_ads:
            names = "、".join(a["ad_name"][:32] for a in pause_ads[:3])
            step_lines.append(f"① 先关停止损：立即关掉 {len(pause_ads)} 项已证伪计划（{names}）")
        else:
            step_lines.append("① 存量检查：当前无满窗空烧计划需关停（未满 48h 的新测试组保持不动）")

        if cost_over_cap_creatives:
            over_names = "、".join(c["global_cr_id"] for c in cost_over_cap_creatives[:3])
            step_lines.append(f"⚠️ 成本预警：{over_names} 单均获客成本已超保本线 ${b_cpa:.0f}，严禁加预算，建议下调预算并用新图接替")

        if hold_tech_ads:
            h_names = "、".join(a["ad_name"][:28] for a in hold_tech_ads[:2])
            step_lines.append(f"⚡ 落地页警报：{len(hold_tech_ads)} 项网站计划（{h_names}）进站率 <75%，先查网站速度/斗篷，别误砍广告")

        if n_win >= 2:
            w_names = "、".join(w["global_cr_id"] for w in scale_winners[:3])
            step_lines.append(f"② 主力系列：{w_names} 均跑赢保本线，合入 1 个主力 CBO 系列（预算设为 ${rec_primary_cbo:g}/天）")
        elif n_win == 1:
            step_lines.append(f"② 赢家系列：{scale_winners[0]['global_cr_id']} 成本健康跑赢保本线，保持独立 1-1-1 赢家系列稳产扩量（预算 ${rec_primary_cbo:g}/天）")
        else:
            step_lines.append("② 主力 CBO：本站当前无达标网站赢家，今日不开 CBO（$0）")

        if new_abo_adsets_cnt > 0:
            step_lines.append(
                f"③ 今日上新：新建 {new_test_campaigns_cnt} 个独立 1-1-1 测款系列（共 {new_abo_adsets_cnt} 组、{new_ads_cnt} 条新广告，关闭系列预算），"
                f"网站转化每组等额填 ${per_abo_usd:g}/天（消息互动 ${per_abo_msg_usd:g}/天），排期美西 {schedule_pt} PT 启动"
            )
        elif site_cap < 10.0:
            step_lines.append(f"③ 今日上新：本站日预算上限仅 ${site_cap:g}（<$10），今日暂不新建测试系列")
        else:
            step_lines.append(f"③ 今日上新：本站 {occupied_slots}/{max(occupied_slots, max_abo_slots)} 个在跑 ABO 测试组均在保护期内，今日不新建测试系列")

        plans.append(
            {
                "site_id": sid,
                "site_display_name": s["site_display_name"],
                "current_brand_name": s.get("current_brand_name") or "",
                "active_clean_domain": s.get("active_clean_domain") or "",
                "primary_buyer_name": s.get("primary_buyer_name") or "未指派",
                "primary_buyer_code": s.get("primary_buyer_code") or "—",
                "allowed_devices": s.get("allowed_devices") or ["mobile"],
                "allowed_publishers": s.get("allowed_publishers") or ["facebook", "instagram"],
                "default_age_range": s.get("default_age_range") or "30-65+",
                "has_cloak_enabled": bool(s.get("has_cloak_enabled", 1)),
                "daily_budget_cap_usd": site_cap,
                "breakeven_cpa_usd": round(b_cpa, 2),
                "historical_web_cpc_usd": real_web_cpc,
                "historical_msg_cpr_usd": real_msg_cpr,
                "is_cold_start_budget": is_cold_start_budget,
                "has_proven_winner": has_proven_winner,
                "winner_campaigns_cnt": winner_campaigns_cnt,
                "new_test_campaigns_to_create": new_test_campaigns_cnt,
                "pr_campaigns_cnt": pr_campaigns_cnt,
                "campaigns_total_cnt": campaigns_total_cnt,
                "structure_mode_cn": structure_mode_cn,
                "structure_decision_reason_cn": structure_decision_reason_cn,
                "cbo_vs_abo_answer_cn": cbo_vs_abo_answer_cn,
                "abo_budget_basis_cn": abo_budget_basis_cn,
                "msg_budget_basis_cn": msg_budget_basis_cn,
                "abo_distribution_rule_cn": abo_distribution_rule_cn,
                "naming_template_cn": f"ABO_US_{mmdd}_Cxxxx（把生成的 Cxxxx 追踪码写进广告名或系列名即可自动归因）",
                "recommended_total_usd": total_recommended,
                "unallocated_buffer_usd": round(max(0.0, site_cap - total_recommended), 2),
                "cbo_action": cbo_action,
                "main_cbo_70pct_usd": rec_primary_cbo,
                "protected_abo_running_usd": protected_abo_running_usd,
                "new_abo_total_usd": new_abo_total_usd,
                "feeder_pr_abo_usd": feeder_pr_abo_usd,
                "test_abo_30pct_usd": abo_pool_cap_usd,
                "max_abo_slots": max_abo_slots,
                "occupied_abo_slots": occupied_slots,
                "freed_abo_slots": freed_slots,
                "new_abo_adsets_to_create": new_abo_adsets_cnt,
                "new_ads_to_create": new_ads_cnt,
                "per_abo_adset_budget_usd": per_abo_usd,
                "per_abo_messaging_budget_usd": per_abo_msg_usd,
                "scheduled_start_time_pt": f"{schedule_pt} PT",
                "pause_immediately_ads": [
                    {
                        "ad_account_id": a.get("ad_account_id") or "",
                        "campaign_name_raw": a.get("campaign_name_raw") or a.get("campaign_name") or "",
                        "adset_name": a.get("adset_name") or "",
                        "ad_id": a["ad_id"],
                        "ad_name": a["ad_name"],
                        "global_cr_id": a["global_cr_id"],
                        "spend_usd": a["spend_usd"],
                        "cpqi_usd": a["cpqi_usd"],
                        "verdict_badge_cn": a["verdict_badge_cn"],
                        "action_label_cn": a["action_label_cn"],
                    }
                    for a in pause_ads
                ],
                "hold_check_tech_ads": [
                    {
                        "ad_account_id": a.get("ad_account_id") or "",
                        "campaign_name_raw": a.get("campaign_name_raw") or a.get("campaign_name") or "",
                        "adset_name": a.get("adset_name") or "",
                        "ad_id": a["ad_id"],
                        "ad_name": a["ad_name"],
                        "global_cr_id": a["global_cr_id"],
                        "spend_usd": a["spend_usd"],
                        "clean_visit_rate_pct": a["clean_visit_rate_pct"],
                        "verdict_badge_cn": a["verdict_badge_cn"],
                        "action_label_cn": a["action_label_cn"],
                    }
                    for a in hold_tech_ads
                ],
                "unbound_reclaim_ads": [
                    {
                        "ad_account_id": a.get("ad_account_id") or "",
                        "campaign_name_raw": a.get("campaign_name_raw") or a.get("campaign_name") or "",
                        "adset_name": a.get("adset_name") or "",
                        "ad_id": a["ad_id"],
                        "ad_name": a["ad_name"],
                        "spend_usd": a["spend_usd"],
                        "verdict_badge_cn": a["verdict_badge_cn"],
                        "action_label_cn": a["action_label_cn"],
                    }
                    for a in unbound_ads
                ],
                "cost_over_cap_ads": [
                    {
                        "ad_account_id": accts_by_cr.get(c["global_cr_id"], ""),
                        "global_cr_id": c["global_cr_id"],
                        "spend_usd": c["spend_usd"],
                        "realized_cpa_usd": c["realized_cpa_usd"],
                        "breakeven_cpa_usd": c["breakeven_cpa_usd"],
                        "cpqi_usd": c["cpqi_usd"],
                        "paid_orders_cnt": c["paid_orders_cnt"],
                        "verdict_badge_cn": c["verdict_badge_cn"],
                        "action_label_cn": c["unified_action_label_cn"],
                    }
                    for c in cost_over_cap_creatives
                ],
                "protected_surviving_ads": [
                    {
                        "ad_account_id": accts_by_cr.get(c["global_cr_id"], ""),
                        "global_cr_id": c["global_cr_id"],
                        "spend_usd": c["spend_usd"],
                        "daily_budget_usd": active_abo_budget_by_cr.get(c["global_cr_id"], per_abo_usd),
                        "hours_left_48h": c["hours_left_48h"],
                        "verdict_badge_cn": c["verdict_badge_cn"],
                    }
                    for c in surviving_abo_crs
                ],
                "scale_plus20_winners": [
                    {
                        "ad_account_id": accts_by_cr.get(w["global_cr_id"], ""),
                        "global_cr_id": w["global_cr_id"],
                        "store_cr_code": w["store_cr_code"],
                        "ad_objective_kind": w.get("ad_objective_kind", "WEBSITE_CONVERSION"),
                        "spend_usd": w["spend_usd"],
                        "cpqi_usd": w["cpqi_usd"],
                        "realized_cpa_usd": w["realized_cpa_usd"],
                        "breakeven_cpa_usd": w["breakeven_cpa_usd"],
                        "paid_orders_cnt": w["paid_orders_cnt"],
                        "verdict_code": w["verdict_code"],
                        "verdict_badge_cn": w["verdict_badge_cn"],
                        "action_label_cn": w["unified_action_label_cn"],
                    }
                    for w in scale_winners
                ],
                "messaging_winners": [
                    {
                        "ad_account_id": accts_by_cr.get(w["global_cr_id"], ""),
                        "global_cr_id": w["global_cr_id"],
                        "store_cr_code": w["store_cr_code"],
                        "ad_objective_kind": "MESSAGING",
                        "spend_usd": w["spend_usd"],
                        "msg_cpr_usd": w.get("msg_cpr_usd"),
                        "messaging_conversations_cnt": w.get("messaging_conversations_cnt", 0),
                        "verdict_code": w["verdict_code"],
                        "verdict_badge_cn": w["verdict_badge_cn"],
                        "action_label_cn": w["unified_action_label_cn"],
                    }
                    for w in messaging_winners
                ],
                "step_by_step_orders_cn": step_lines,
                "one_line_battle_order_cn": " ； ".join(step_lines),
                "buckets": [
                    {
                        "bucket": "PRIMARY_US_CBO",
                        "label": "1. 主力赢家系列（仅放跑赢保本线的网站验证赢家）",
                        "current_usd": round(cur_cbo, 2),
                        "recommended_usd": rec_primary_cbo,
                        "rule_note": "有达标网站赢家时稳产扩量(+20%)；无赢家时严格为 $0 不硬开 CBO",
                    },
                    {
                        "bucket": "TEST_US_ABO",
                        "label": f"2. 1-1-1 独立测款系列池（最多 {max_abo_slots} 组 · 1系列=1组=1广告 · ${per_abo_usd:g}/组）",
                        "current_usd": protected_abo_running_usd,
                        "recommended_usd": active_abo_today_usd,
                        "rule_note": f"{abo_budget_basis_cn}；今日新建 {new_test_campaigns_cnt} 个 1-1-1 系列，美西 {schedule_pt} PT 启动",
                    },
                ]
                + (
                    [
                        {
                            "bucket": "FEEDER_PR_ABO",
                            "label": "3. 次级区域补充引流池（波多黎各 ABO）",
                            "current_usd": feeder_pr_abo_usd,
                            "recommended_usd": feeder_pr_abo_usd,
                            "rule_note": "仅复用美区已验证胜图，严守次级预算上限",
                        }
                    ]
                    if feeder_pr_abo_usd > 0
                    else []
                ),
            }
        )
    return plans


def build_unified_leaderboard_view(
    reg: DynamicRegistry,
    site_ids: list[str] | None = None,
    country_filter: str | None = None,
    apply_state_transitions: bool = True,
    viewer_role: str = "ADMIN",
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
    war_room_cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Single-brain leaderboard wrapper replacing retired `build_creative_leaderboard`."""
    top_k = reg.get_int("top_k_stock_pool_size", 10)
    if site_ids is not None and not site_ids:
        return {"top_k": top_k, "items": [], "top_winners": [], "top_stock_pool": [], "wild_ads": []}

    war = war_room_cache or build_horse_race_war_room(
        reg,
        site_ids=site_ids,
        viewer_role=viewer_role,
        country_filter=country_filter,
        start_date_pt=start_date_pt,
        end_date_pt=end_date_pt,
    )
    items = list(war["all_verified_items"])
    for it in items:
        act_code, act_lbl = _map_verdict_to_unified_action(it)
        it["unified_action_code"] = act_code
        it["unified_action_label_cn"] = act_lbl
        it["action_label_cn"] = act_lbl
    items.sort(key=lambda x: (-x["score_personal"], -(x["paid_orders_cnt"] * 10 + x["qualified_intent_cnt"])))

    if apply_state_transitions:
        for it in items:
            reg.con.execute(
                """
                UPDATE creatives_vault
                SET alpha_score = ?, independent_runs_cnt = ?
                WHERE global_cr_id = ? AND lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED')
                """,
                (it["score_personal"], it["runs_cnt"], it["global_cr_id"]),
            )
        reg.con.commit()

    top_winners = list(war["tab2_global_top10"] if viewer_role == "ADMIN" else war["tab3_main_and_legacy_winners"])[:top_k]
    wild_where = f"AND site_id IN ({','.join('?' * len(site_ids))})" if site_ids else ""
    wild_rows = [
        dict(r)
        for r in reg.con.execute(
            f"""
            SELECT site_id,
                   ad_account_id,
                   MAX(COALESCE(reporting_tz, 'America/Los_Angeles')) AS reporting_tz,
                   MAX(campaign_name_raw) AS campaign_name_raw,
                   COALESCE(NULLIF(MAX(ad_id), ''), '') AS ad_id,
                   MAX(COALESCE(NULLIF(ad_name, ''), campaign_name_raw)) AS ad_name,
                   MAX(country_code) AS country_code,
                   ROUND(SUM(spend_usd), 2) AS spend_usd,
                   SUM(fb_purchases) AS fb_purchases
            FROM v_ad_canonical_latest
            WHERE is_unregistered_wild = 1 {wild_where}
            GROUP BY site_id,
                     ad_account_id,
                     COALESCE(NULLIF(ad_id, ''), COALESCE(NULLIF(ad_name, ''), campaign_name_raw))
            ORDER BY spend_usd DESC
            """,
            site_ids or [],
        ).fetchall()
    ]

    return {
        "top_k": top_k,
        "items": items,
        "top_winners": top_winners,
        "top_stock_pool": top_winners,
        "wild_ads": wild_rows,
        "horse_race": war,
    }
