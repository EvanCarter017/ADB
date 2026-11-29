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

from ..config.dynamic_registry import (
    ACCOUNT_STATUS_LABELS_CN,
    OPERABLE_ACCOUNT_STATUSES,
    OPERABLE_SITE_STATUSES,
    SITE_STATUS_LABELS_CN,
    DynamicRegistry,
    is_asset_operable,
    normalize_account_status,
    normalize_attribution_mode,
    normalize_site_status,
    utc_now_iso,
)
from ..ingestors.store_sync import is_bot_or_datacenter_visit
from ..utils.image_hash import compute_bytes_md5_and_phash, phash_similarity, resolve_creative_media_urls
from ..utils.tz_clock import account_day_utc_window, expand_store_daily_end_date, is_legacy_plus8_timezone, pt_settled_date_range, today_pt_str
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
                "persona_badge_cn": "",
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

        if n < 8:
            badge = f"访客样本少（{n}人）"
        elif persona_score >= 65.0:
            badge = f"🟢 画像健康（美东白天{w_pct:.0f}% · PC/iOS {o_pct:.0f}%）"
        elif persona_score < 40.0:
            badge = f"🟡 低潜偏多（白天仅{w_pct:.0f}%）"
        else:
            badge = f"🔵 画像常规（白天{w_pct:.0f}% · PC/iOS {o_pct:.0f}%）"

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


NA_CORE_TIMEZONE_TOKENS = (
    "america/new_york",
    "america/chicago",
    "america/denver",
    "america/los_angeles",
    "america/phoenix",
    "america/detroit",
    "america/toronto",
    "america/vancouver",
    "us/eastern",
    "us/central",
    "us/mountain",
    "us/pacific",
    "est",
    "edt",
    "cst",
    "cdt",
    "mst",
    "mdt",
    "pst",
    "pdt",
    "utc-5",
    "utc-6",
    "utc-7",
    "utc-8",
    "美东",
    "美中",
    "美西",
    "北美",
)


def _dist_share(dist: Any, match_tokens: tuple[str, ...]) -> float:
    """Compute share (`0.0..1.0`) of keys matching `match_tokens` inside a `{label: count_or_share}` distribution."""
    if not isinstance(dist, dict) or not dist:
        return 0.0
    total = 0.0
    matched = 0.0
    for k, v in dist.items():
        try:
            fv = max(0.0, float(v or 0.0))
        except (TypeError, ValueError):
            fv = 0.0
        total += fv
        kl = str(k or "").strip().lower()
        if any(tok in kl for tok in match_tokens):
            matched += fv
    if total <= 0:
        return 0.0
    return min(1.0, matched / total)


def _extract_store_bridge_truth_for_creative(
    cv: dict[str, Any],
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
) -> dict[str, Any] | None:
    """Extract WordPress `AdBrain_Bridge` aggregated funnel truth & 15-dim `profiles` for one creative."""
    has_agg = any(
        cv.get(col) is not None
        for col in (
            "store_valid_visitors_cnt",
            "store_visitors_cnt",
            "store_view_content_cnt",
            "store_checkout_cnt",
            "store_add_address_cnt",
            "store_add_shipping_cnt",
            "store_add_payment_info_cnt",
            "store_cashier_cnt",
            "store_orders_cnt",
            "store_sales_usd",
            "store_spend_usd",
            "store_events_json",
            "store_profiles_json",
            "store_daily_truth_json",
        )
    )
    if not has_agg:
        return None

    profiles_15d: dict[str, Any] = {}
    if cv.get("store_profiles_json"):
        try:
            p_raw = json.loads(cv["store_profiles_json"])
            if isinstance(p_raw, dict):
                profiles_15d = p_raw
        except ValueError:
            profiles_15d = {}

    used_daily = False
    daily_acc = {
        "visitors": 0,
        "valid_visitors": 0,
        "intent_high": 0,
        "intent_mid": 0,
        "intent_low": 0,
        "intent_invalid": 0,
        "view_content": 0,
        "add_to_cart": 0,
        "checkout": 0,
        "add_address": 0,
        "add_shipping": 0,
        "add_payment_info": 0,
        "cashier": 0,
        "orders": 0,
        "clicks": 0,
        "spend_usd": 0.0,
        "sales_usd": 0.0,
    }
    daily_events: dict[str, int] = {}
    has_date_bounds = bool(start_date_pt or end_date_pt)
    if cv.get("store_daily_truth_json"):
        try:
            d_map = json.loads(cv["store_daily_truth_json"])
            if isinstance(d_map, dict) and d_map:
                meta_tz = str(d_map.get("_meta_tz") or "").strip()
                if not meta_tz:
                    for dv_probe in d_map.values():
                        if isinstance(dv_probe, dict) and dv_probe.get("_tz"):
                            meta_tz = str(dv_probe.get("_tz")).strip()
                            break
                eff_end_store = expand_store_daily_end_date(end_date_pt, meta_tz or cv.get("store_timezone")) if has_date_bounds else None
                day_entries = [(str(dk)[:10], dv) for dk, dv in d_map.items() if isinstance(dv, dict)]
                if day_entries:
                    used_daily = True
                    for d_norm, dv in day_entries:
                        if start_date_pt and d_norm < start_date_pt:
                            continue
                        if eff_end_store and d_norm > eff_end_store:
                            continue
                        for ik in (
                            "visitors",
                            "valid_visitors",
                            "intent_high",
                            "intent_mid",
                            "intent_low",
                            "intent_invalid",
                            "view_content",
                            "add_to_cart",
                            "checkout",
                            "add_address",
                            "add_shipping",
                            "add_payment_info",
                            "cashier",
                            "orders",
                            "clicks",
                        ):
                            daily_acc[ik] += max(0, int(dv.get(ik) or 0))
                        daily_acc["spend_usd"] = round(daily_acc["spend_usd"] + float(dv.get("spend_usd") or 0.0), 2)
                        daily_acc["sales_usd"] = round(daily_acc["sales_usd"] + float(dv.get("sales_usd") or 0.0), 2)
                        if isinstance(dv.get("events"), dict):
                            for ek, ev_v in dv["events"].items():
                                daily_events[ek] = daily_events.get(ek, 0) + max(0, int(ev_v or 0))
        except ValueError:
            pass

    if used_daily:
        # Unbounded cumulative call (`war-room`): guard with max(daily_sum, scalar) in case legacy rows lack daily breakdown for some fields
        if not has_date_bounds:
            visitors = max(daily_acc["visitors"], max(0, int(cv.get("store_visitors_cnt") or 0)))
            valid_visitors = max(daily_acc["valid_visitors"], max(0, int(cv.get("store_valid_visitors_cnt") or 0)))
            intent_high = max(daily_acc["intent_high"], max(0, int(cv.get("store_intent_high") or 0)))
            intent_mid = max(daily_acc["intent_mid"], max(0, int(cv.get("store_intent_mid") or 0)))
            intent_low = max(daily_acc["intent_low"], max(0, int(cv.get("store_intent_low") or 0)))
            intent_invalid = max(daily_acc["intent_invalid"], max(0, int(cv.get("store_intent_invalid") or 0)))
            view_content = max(daily_acc["view_content"], max(0, int(cv.get("store_view_content_cnt") or 0)))
            add_to_cart = max(daily_acc["add_to_cart"], max(0, int(cv.get("store_add_to_cart_cnt") or 0)))
            checkout = max(daily_acc["checkout"], max(0, int(cv.get("store_checkout_cnt") or 0)))
            add_address = max(daily_acc["add_address"], max(0, int(cv.get("store_add_address_cnt") or 0)))
            add_shipping = max(daily_acc["add_shipping"], max(0, int(cv.get("store_add_shipping_cnt") or 0)))
            add_payment_info = max(daily_acc["add_payment_info"], max(0, int(cv.get("store_add_payment_info_cnt") or 0)))
            cashier = max(daily_acc["cashier"], max(0, int(cv.get("store_cashier_cnt") or 0)))
            orders = max(daily_acc["orders"], max(0, int(cv.get("store_orders_cnt") or 0)))
            clicks = max(daily_acc["clicks"], max(0, int(cv.get("store_clicks_cnt") or 0)))
            spend_usd = round(max(daily_acc["spend_usd"], float(cv.get("store_spend_usd") or 0.0)), 2)
            sales_usd = round(max(daily_acc["sales_usd"], float(cv.get("store_sales_usd") or 0.0)), 2)
        else:
            visitors = daily_acc["visitors"]
            valid_visitors = daily_acc["valid_visitors"]
            intent_high = daily_acc["intent_high"]
            intent_mid = daily_acc["intent_mid"]
            intent_low = daily_acc["intent_low"]
            intent_invalid = daily_acc["intent_invalid"]
            view_content = daily_acc["view_content"]
            add_to_cart = daily_acc["add_to_cart"]
            checkout = daily_acc["checkout"]
            add_address = daily_acc["add_address"]
            add_shipping = daily_acc["add_shipping"]
            add_payment_info = daily_acc["add_payment_info"]
            cashier = daily_acc["cashier"]
            orders = daily_acc["orders"]
            clicks = daily_acc["clicks"]
            spend_usd = daily_acc["spend_usd"]
            sales_usd = daily_acc["sales_usd"]
        events_map = daily_events
    else:
        visitors = max(0, int(cv.get("store_visitors_cnt") or 0))
        valid_visitors = max(0, int(cv.get("store_valid_visitors_cnt") or 0))
        intent_high = max(0, int(cv.get("store_intent_high") or 0))
        intent_mid = max(0, int(cv.get("store_intent_mid") or 0))
        intent_low = max(0, int(cv.get("store_intent_low") or 0))
        intent_invalid = max(0, int(cv.get("store_intent_invalid") or 0))
        view_content = max(0, int(cv.get("store_view_content_cnt") or 0))
        add_to_cart = max(0, int(cv.get("store_add_to_cart_cnt") or 0))
        checkout = max(0, int(cv.get("store_checkout_cnt") or 0))
        add_address = max(0, int(cv.get("store_add_address_cnt") or 0))
        add_shipping = max(0, int(cv.get("store_add_shipping_cnt") or 0))
        add_payment_info = max(0, int(cv.get("store_add_payment_info_cnt") or 0))
        cashier = max(0, int(cv.get("store_cashier_cnt") or 0))
        orders = max(0, int(cv.get("store_orders_cnt") or 0))
        clicks = max(0, int(cv.get("store_clicks_cnt") or 0))
        spend_usd = round(float(cv.get("store_spend_usd") or 0.0), 2)
        sales_usd = round(float(cv.get("store_sales_usd") or 0.0), 2)
        events_map = {}
        if cv.get("store_events_json"):
            try:
                raw_ev = json.loads(cv["store_events_json"])
                if isinstance(raw_ev, dict):
                    events_map = {str(k): max(0, int(v or 0)) for k, v in raw_ev.items()}
            except ValueError:
                events_map = {}

    return {
        "has_store_truth": True,
        "visitors": visitors,
        "valid_visitors": valid_visitors,
        "intent": {
            "high": intent_high,
            "mid": intent_mid,
            "low": intent_low,
            "invalid": intent_invalid,
        },
        "view_content": view_content,
        "add_to_cart": add_to_cart,
        "checkout": checkout,
        "add_address": add_address,
        "add_shipping": add_shipping,
        "add_payment_info": add_payment_info,
        "cashier": cashier,
        "orders": orders,
        "events": events_map,
        "clicks": clicks,
        "spend_usd": spend_usd,
        "sales_usd": sales_usd,
        "profiles_15d": profiles_15d,
        "updated_at": cv.get("store_truth_updated_at"),
    }


def _compute_store_bridge_persona_score(
    store_truth: dict[str, Any],
    profiles_15d: dict[str, Any],
) -> dict[str, Any]:
    """Compute upgraded A-tier 0-order `B2B_Persona_Score` (`0~100`) from WP 4-tier `intent` + 15-dim `profiles`:
    1) High-value research/wholesale on-site behavior (40 pts): `(intent_high*1.0 + intent_mid*0.7) / max(valid_visitors, 1)`
    2) Terminal & hardware tier fit (35 pts): `desktop` + `高端/旗舰` flagship share
    3) North America core timezone & dwell/scroll depth (25 pts): `timezone` + `scroll_75_share` / `avg_dwell_s`
    """
    raw_valid_v = max(0, int(store_truth.get("valid_visitors") or 0))
    valid_v = max(1, raw_valid_v)
    intent = store_truth.get("intent") or {}
    i_high = int(intent.get("high") or 0)
    i_mid = int(intent.get("mid") or 0)

    # 1) Behavior score (40 pts): >=45% weighted high/mid intent achieves full 40 pts
    weighted_intent_ratio = (i_high * 1.0 + i_mid * 0.7) / valid_v
    behavior_pts = min(40.0, (weighted_intent_ratio / 0.45) * 40.0)

    # 2) Terminal & hardware tier fit (35 pts): desktop + flagship mobile
    prof = profiles_15d if isinstance(profiles_15d, dict) else {}
    desktop_share = _dist_share(prof.get("device"), ("desktop", "pc", "电脑", "mac", "windows"))
    flagship_share = _dist_share(prof.get("tier"), ("高端", "旗舰", "tier_1", "tier1", "flagship", "high"))
    if desktop_share == 0.0 and flagship_share == 0.0 and not prof.get("device") and not prof.get("tier"):
        combined_term = 0.40  # neutral prior when profile buckets not yet populated
    else:
        combined_term = min(1.0, desktop_share + flagship_share * (1.0 - desktop_share))
    terminal_pts = min(35.0, (combined_term / 0.70) * 35.0)

    # 3) North America core timezone (13 pts) + dwell/scroll depth (12 pts) = 25 pts
    na_tz_share = _dist_share(prof.get("timezone"), NA_CORE_TIMEZONE_TOKENS)
    if na_tz_share == 0.0 and not prof.get("timezone"):
        na_tz_share = 0.50
    tz_pts = min(13.0, (na_tz_share / 0.75) * 13.0)

    depth_parts: list[float] = []
    if prof.get("scroll_75_share") is not None:
        s75 = float(prof.get("scroll_75_share") or 0.0)
        if s75 > 1.0:
            s75 = s75 / 100.0
        depth_parts.append(min(1.0, max(0.0, s75) / 0.50))
    if prof.get("avg_dwell_s") is not None:
        dwell_s = max(0.0, float(prof.get("avg_dwell_s") or 0.0))
        depth_parts.append(min(1.0, dwell_s / 60.0))
    depth_ratio = (sum(depth_parts) / len(depth_parts)) if depth_parts else 0.50
    depth_pts = depth_ratio * 12.0
    tz_depth_pts = tz_pts + depth_pts

    persona_score = round(_clamp(behavior_pts + terminal_pts + tz_depth_pts, 0.0, 100.0), 1)
    hm_pct = round(min(100.0, weighted_intent_ratio * 100.0), 1)
    term_pct = round(min(100.0, combined_term * 100.0), 1)
    tz_pct = round(min(100.0, na_tz_share * 100.0), 1)

    if raw_valid_v < 8:
        badge = f"访客样本少（{raw_valid_v}人）"
    elif persona_score >= 65.0:
        badge = f"🟢 画像健康（高/中意向{hm_pct:.0f}% · PC/高端{term_pct:.0f}%）"
    elif persona_score < 40.0:
        badge = f"🟡 低潜偏多（高/中意向仅{hm_pct:.0f}%）"
    else:
        badge = f"🔵 画像常规（高/中意向{hm_pct:.0f}% · PC/高端{term_pct:.0f}%）"

    return {
        "b2b_persona_score": persona_score,
        "persona_badge_cn": badge,
        "behavior_pts": round(behavior_pts, 1),
        "terminal_pts": round(terminal_pts, 1),
        "tz_depth_pts": round(tz_depth_pts, 1),
        "high_mid_intent_pct": hm_pct,
        "office_flagship_pct": term_pct,
        "na_timezone_pct": tz_pct,
    }


def load_site_bridge_alerts(
    con: sqlite3.Connection,
    site_ids: list[str] | None = None,
    enriched_alerts_by_site: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Load sanitized missing-param / UNREG / untagged visitor alarms from `sites.bridge_alerts_json`."""
    clauses = ["bridge_alerts_json IS NOT NULL", "TRIM(bridge_alerts_json) != ''"]
    params: list[Any] = []
    if site_ids is not None:
        if not site_ids:
            return {
                "by_site": {},
                "total_unreg_ads": 0,
                "total_missing_param_ads": 0,
                "total_actionable_unreg_ads": 0,
                "total_actionable_missing_param_ads": 0,
                "total_noise_unreg_ads": 0,
                "untagged_alert_sites": [],
                "unregistered_ads": [],
                "missing_param_ads": [],
                "has_any_alert": False,
                "has_actionable_alert": False,
            }
        clauses.append(f"site_id IN ({','.join('?' * len(site_ids))})")
        params.extend(site_ids)
    rows = con.execute(
        f"SELECT site_id, site_display_name, bridge_last_sync_at, bridge_last_status, bridge_last_latency_ms, bridge_alerts_json FROM sites WHERE {' AND '.join(clauses)} ORDER BY site_id",
        params,
    ).fetchall()
    by_site: dict[str, dict[str, Any]] = {}
    all_unreg: list[dict[str, Any]] = []
    all_missing: list[dict[str, Any]] = []
    untagged_sites: list[dict[str, Any]] = []
    total_unreg = 0
    total_missing = 0
    total_noise = 0
    from ..ingestors.store_sync import enrich_site_bridge_alerts

    for r in rows:
        sid = str(r["site_id"])
        if enriched_alerts_by_site and isinstance(enriched_alerts_by_site.get(sid), dict):
            obj = dict(enriched_alerts_by_site[sid])
        else:
            try:
                obj = json.loads(r["bridge_alerts_json"] or "{}")
            except ValueError:
                obj = {}
            if not isinstance(obj, dict):
                continue
            obj = enrich_site_bridge_alerts(con, sid, obj)
        obj["site_id"] = sid
        obj["site_display_name"] = r["site_display_name"]
        obj["bridge_last_sync_at"] = r["bridge_last_sync_at"]
        obj["bridge_last_status"] = r["bridge_last_status"]
        obj["bridge_last_latency_ms"] = r["bridge_last_latency_ms"]
        by_site[sid] = obj
        total_unreg += int(obj.get("actionable_unreg_ads_count") or 0)
        total_missing += int(obj.get("actionable_missing_param_ads_count") or 0)
        total_noise += int(obj.get("noise_unreg_count") or 0)
        for u in (obj.get("unregistered_ads") or []):
            if isinstance(u, dict):
                all_unreg.append({**u, "site_id": sid, "site_display_name": r["site_display_name"]})
        for m in (obj.get("missing_param_ads") or []):
            if isinstance(m, dict):
                all_missing.append({**m, "site_id": sid, "site_display_name": r["site_display_name"]})
        if obj.get("untagged_alert"):
            untagged_sites.append(
                {
                    "site_id": sid,
                    "site_display_name": r["site_display_name"],
                    "untagged_visitors": int(obj.get("untagged_visitors") or 0),
                    "total_fb_visitors": int(obj.get("total_fb_visitors") or 0),
                    "untagged_share_pct": float(obj.get("untagged_share_pct") or 0.0),
                }
            )
    has_actionable = bool(total_unreg > 0 or total_missing > 0 or untagged_sites)
    return {
        "by_site": by_site,
        "total_unreg_ads": total_unreg,
        "total_missing_param_ads": total_missing,
        "total_actionable_unreg_ads": total_unreg,
        "total_actionable_missing_param_ads": total_missing,
        "total_noise_unreg_ads": total_noise,
        "untagged_alert_sites": untagged_sites,
        "unregistered_ads": all_unreg[:40],
        "missing_param_ads": all_missing[:40],
        "has_any_alert": has_actionable,
        "has_actionable_alert": has_actionable,
    }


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

    ch_rates: dict[str, tuple[float, float]] = {}
    for ch_r in reg.con.execute("SELECT channel_code, fee_rate, reserve_rate FROM payment_channels").fetchall():
        fee_v = float(ch_r["fee_rate"]) if ch_r["fee_rate"] is not None else 0.12
        res_v = float(ch_r["reserve_rate"]) if ch_r["reserve_rate"] is not None else 0.10
        ch_rates[str(ch_r["channel_code"]).upper()] = (fee_v, res_v)
    def_fee, def_res = next(iter(ch_rates.values()), (0.12, 0.10))

    ord_rows = reg.con.execute(
        f"""
        SELECT order_id, site_id, attributed_cr_id, customer_hash, country_code,
               payment_status, payment_channel, gross_paid_usd, cogs_100box_usd, snapshot_cogs_usd,
               shipping_cost_usd, acct_net_profit_usd, created_at_gmt, settlement_date_pt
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
                "pre_ad_acct_margin_usd": 0.0,
                "pre_ad_cash_margin_usd": 0.0,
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
            ch_k = str(r["payment_channel"] or "").upper()
            fee_r, res_r = ch_rates.get(ch_k, (def_fee, def_res))
            cogs_u = float(r["snapshot_cogs_usd"] if r["snapshot_cogs_usd"] is not None else (r["cogs_100box_usd"] or 0.0))
            ship_u = float(r["shipping_cost_usd"] or 0.0)
            pre_acct_m = amt * (1.0 - fee_r) - cogs_u - ship_u
            pre_cash_m = pre_acct_m - amt * res_r
            b["paid_revenue_usd"] += amt
            b["paid_profit_usd"] += float(r["acct_net_profit_usd"] if r["acct_net_profit_usd"] is not None else pre_acct_m)
            b["pre_ad_acct_margin_usd"] += pre_acct_m
            b["pre_ad_cash_margin_usd"] += pre_cash_m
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
    sentinel_min_pct = reg.get_float("clean_visit_sentinel_min_pct", 50.0)
    link_sentinel_enabled = reg.get_bool("link_anomaly_sentinel_enabled", True)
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
               MAX(COALESCE(v.has_lpv_metric, 1)) AS has_lpv_m,
               SUM(v.checkouts_initiated) AS csv_ic,
               SUM(v.fb_purchases) AS csv_pur,
               COALESCE(c.cohort_mode, 'standard_abo') AS cr_cohort,
               COALESCE(c.wa_high_intent_leads, 0) AS cr_wa,
               c.store_valid_visitors_cnt AS st_valid_v,
               COALESCE(c.store_checkout_cnt, 0) AS st_ic,
               COALESCE(c.store_cashier_cnt, 0) AS st_cashier,
               COALESCE(c.store_orders_cnt, 0) AS st_orders
        FROM v_ad_canonical_latest v
        JOIN creatives_vault c ON c.global_cr_id = v.global_cr_id
        WHERE v.is_unregistered_wild = 0
          AND COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
          AND COALESCE(c.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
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
        if r["st_valid_v"] is not None:
            clean_v = int(r["st_valid_v"] or 0)
        elif v_info and v_info["has_probe_data"]:
            clean_v = v_info["clean_visits"]
        else:
            clean_v = min(clk, lpv)
        clean_v_pct = min(100.0, (clean_v * 100.0 / clk)) if clk > 0 else 100.0
        meta_lpv_pct = min(100.0, (lpv * 100.0 / clk)) if (clk > 0 and lpv > 0) else None
        eff_load_pct = max(meta_lpv_pct, clean_v_pct) if meta_lpv_pct is not None else clean_v_pct

        ow = ord_wa_14d.get(cr_id, {})
        probe_ic = v_info["probe_checkout_sessions"] if v_info else 0
        first_party_ic = max(
            int(ow.get("dedup_ic_cnt") or 0),
            int(ow.get("paid_orders_cnt") or 0),
            probe_ic,
            int(r["st_ic"] or 0),
            int(r["st_cashier"] or 0),
            int(r["st_orders"] or 0),
        )
        dedup_ic = first_party_ic if first_party_ic > 0 else max(int(r["csv_ic"] or 0), int(r["csv_pur"] or 0))
        qual_wa = max(int(ow.get("qualified_wa_cnt") or 0), int(r["cr_wa"] or 0))
        intent_cnt = dedup_ic + qual_wa

        # Exclude genuine broken-link anomalies from contaminating site baseline `mu_s` (calibrated 1.A rule)
        has_lpv_signal = (r["st_valid_v"] is not None) or bool(v_info and v_info["has_probe_data"]) or int(r["has_lpv_m"] or 1) == 1
        if (
            link_sentinel_enabled
            and has_lpv_signal
            and intent_cnt == 0
            and sp >= 15.0
            and ((clk >= 15 and eff_load_pct < sentinel_min_pct) or (clk >= 5 and lpv == 0 and clean_v == 0))
        ):
            site_excluded_link_faults[sid] = site_excluded_link_faults.get(sid, 0) + 1
            continue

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
    """Dual-trigger Payment Gateway Outage Shield (P3-3):
    1) Relative drop trigger: fleet-wide checkout-to-paid drop > 50% vs prior 7d average;
    2) Absolute site-level trigger: per-site latest 48h real checkout orders (`PAID + UNPAID_CHECKOUT`) >= 5
       AND (`paid_completion_rate < 30%` OR `gateway_failure_rate >= 40%`).
    """
    latest_row = con.execute(
        "SELECT MAX(COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10))) AS d FROM unified_orders WHERE is_internal_test = 0 AND payment_status IN ('PAID', 'UNPAID_CHECKOUT')"
    ).fetchone()
    latest_d = latest_row["d"] if (latest_row and latest_row["d"]) else None
    if not latest_d:
        return {
            "active": False,
            "fleet_active": False,
            "today_rate": None,
            "prior_7d_rate": None,
            "site_shields": {},
            "protected_site_ids": [],
            "note": "收银台转化率正常",
        }

    from .evidence_builder import is_gateway_hard_failure_row
    from ..utils.tz_clock import today_pt_str

    today_pt_anchor = _parse_iso_utc(today_pt_str())
    s_cut_48h_today = (today_pt_anchor - timedelta(days=1)).strftime("%Y-%m-%d")

    # 1. Per-site 48h absolute low-completion / high-gateway-failure shield (anchored to today_pt, website orders only)
    site_shields: dict[str, dict[str, Any]] = {}
    protected_site_ids: list[str] = []
    per_site_rows = con.execute(
        """
        SELECT site_id,
               payment_status,
               payment_status_norm,
               last_attempt_state,
               gateway_error_code,
               failure_reason,
               COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) AS d_pt
        FROM unified_orders
        WHERE is_internal_test = 0
          AND payment_status IN ('PAID', 'UNPAID_CHECKOUT')
          AND COALESCE(order_source, 'STORE_1ST') IN ('STORE_1ST', 'STORE_REPEAT')
        """
    ).fetchall()
    by_sid: dict[str, list[dict[str, Any]]] = {}
    for r in per_site_rows:
        by_sid.setdefault(str(r["site_id"]), []).append(dict(r))

    for sid, s_ords in by_sid.items():
        recent_48h = [o for o in s_ords if o.get("d_pt") and str(o["d_pt"])[:10] >= s_cut_48h_today]
        tot_48 = len(recent_48h)
        paid_48 = sum(1 for o in recent_48h if str(o.get("payment_status") or "").upper() == "PAID")
        fail_48 = sum(
            1
            for o in recent_48h
            if str(o.get("payment_status") or "").upper() != "PAID"
            and is_gateway_hard_failure_row(o)
        )
        paid_rate_48 = round(paid_48 * 100.0 / tot_48, 1) if tot_48 > 0 else None
        fail_rate_48 = round(fail_48 * 100.0 / tot_48, 1) if tot_48 > 0 else None
        s_active = bool(tot_48 >= 5 and ((paid_rate_48 is not None and paid_rate_48 < 30.0) or (fail_rate_48 is not None and fail_rate_48 >= 40.0)))
        if s_active:
            protected_site_ids.append(sid)
            s_note = (
                f"🛡️ 站点 {sid} 触发收银台通道异常保护态：近48h共 {tot_48} 笔结账单，实付率仅 {paid_rate_48:.1f}%"
                f"（网关失败 {fail_48} 笔 / {fail_rate_48:.1f}%），已有结账新图一律留观禁砍！"
            )
        else:
            s_note = "收银台转化率正常"
        site_shields[sid] = {
            "active": s_active,
            "trigger_mode": "ABSOLUTE_48H_SHIELD" if s_active else "NONE",
            "orders_48h_total": tot_48,
            "paid_48h_cnt": paid_48,
            "gateway_fail_48h_cnt": fail_48,
            "paid_rate_48h_pct": paid_rate_48,
            "gateway_fail_rate_48h_pct": fail_rate_48,
            "note": s_note,
        }

    # 2. Fleet-wide relative 7-day drop > 50% trigger (backward-compatible)
    d0 = _parse_iso_utc(latest_d)
    d_prev_start = (d0 - timedelta(days=7)).strftime("%Y-%m-%d")
    d_prev_end = (d0 - timedelta(days=1)).strftime("%Y-%m-%d")

    cur = con.execute(
        """
        SELECT COUNT(DISTINCT customer_hash) AS ic_n,
               COUNT(DISTINCT CASE WHEN payment_status = 'PAID' THEN customer_hash END) AS paid_n
        FROM unified_orders
        WHERE is_internal_test = 0 AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) = ?
        """,
        (latest_d,),
    ).fetchone()
    prev = con.execute(
        """
        SELECT COUNT(DISTINCT customer_hash) AS ic_n,
               COUNT(DISTINCT CASE WHEN payment_status = 'PAID' THEN customer_hash END) AS paid_n
        FROM unified_orders
        WHERE is_internal_test = 0 AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        (d_prev_start, d_prev_end),
    ).fetchone()

    cur_ic = int(cur["ic_n"] or 0)
    cur_paid = int(cur["paid_n"] or 0)
    prev_ic = int(prev["ic_n"] or 0)
    prev_paid = int(prev["paid_n"] or 0)

    fleet_active = False
    today_rate_out: float | None = None
    prior_7d_rate_out: float | None = None
    rel_note = ""
    if cur_ic >= 3 and prev_ic >= 4 and prev_paid > 0:
        cur_rate = cur_paid / cur_ic
        prev_rate = prev_paid / prev_ic
        if cur_rate < prev_rate * 0.50:
            fleet_active = True
            today_rate_out = round(cur_rate * 100, 1)
            prior_7d_rate_out = round(prev_rate * 100, 1)
            rel_note = f"检测到当日全盘结账转实付率 ({cur_rate*100:.0f}%) 较近7日均值 ({prev_rate*100:.0f}%) 暴跌超 50%，已激活外部收银台抽风保护（今日不因 0 实付扣减有结账新图分）"

    if fleet_active:
        final_note = rel_note
    elif protected_site_ids:
        final_note = "；".join(site_shields[s]["note"] for s in protected_site_ids[:3])
    else:
        final_note = "收银台转化率稳定"

    return {
        "active": bool(fleet_active or bool(protected_site_ids)),
        "fleet_active": fleet_active,
        "date_pt": latest_d,
        "today_rate": today_rate_out,
        "prior_7d_rate": prior_7d_rate_out,
        "site_shields": site_shields,
        "protected_site_ids": sorted(protected_site_ids),
        "note": final_note,
    }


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


def compute_country_market_watermarks(
    reg: DynamicRegistry,
    site_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Compute country-level CPM / CPC / CTR market watermarks, US-vs-PR cannibalization alerts,
    and cold-start per-adset budget baselines across BOTH `BOUND_VERIFIED` and `LEGACY_UNBOUND` rows (`三用 #1`).
    """
    where_sql = ""
    params: list[Any] = []
    if site_ids is not None:
        if not site_ids:
            return {"countries": {}, "by_country_list": [], "us_vs_pr_cannibalization_alert": False, "cannibalization_note_cn": ""}
        where_sql = f"WHERE v.site_id IN ({','.join('?' * len(site_ids))})"
        params.extend(site_ids)

    rows = reg.con.execute(
        f"""
        SELECT UPPER(COALESCE(v.country_code, 'US')) AS cc,
               COUNT(*) AS rows_cnt,
               COALESCE(SUM(v.spend_usd), 0) AS spend_usd,
               COALESCE(SUM(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'LEGACY_UNBOUND' THEN v.spend_usd ELSE 0 END), 0) AS legacy_spend_usd,
               COALESCE(SUM(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' THEN v.spend_usd ELSE 0 END), 0) AS bound_spend_usd,
               COALESCE(SUM(v.impressions), 0) AS impr,
               COALESCE(SUM(v.link_clicks), 0) AS clk,
               COALESCE(SUM(v.fb_purchases), 0) AS fb_pur,
               COALESCE(SUM(CASE WHEN COALESCE(v.ad_objective_kind, 'WEBSITE_CONVERSION') != 'MESSAGING' THEN v.spend_usd ELSE 0 END), 0) AS web_sp,
               COALESCE(SUM(CASE WHEN COALESCE(v.ad_objective_kind, 'WEBSITE_CONVERSION') != 'MESSAGING' THEN v.link_clicks ELSE 0 END), 0) AS web_clk
        FROM v_ad_canonical_latest v
        {where_sql}
        GROUP BY UPPER(COALESCE(v.country_code, 'US'))
        ORDER BY spend_usd DESC
        """,
        params,
    ).fetchall()

    by_cc: dict[str, dict[str, Any]] = {}
    for r in rows:
        cc = str(r["cc"] or "US").upper()
        sp = round(float(r["spend_usd"] or 0.0), 2)
        impr = int(r["impr"] or 0)
        clk = int(r["clk"] or 0)
        web_sp = float(r["web_sp"] or 0.0)
        web_clk = int(r["web_clk"] or 0)
        cpm = round(sp * 1000.0 / impr, 2) if impr > 0 else 0.0
        cpc = round(sp / clk, 2) if clk > 0 else 0.0
        ctr = round(clk * 100.0 / impr, 2) if impr > 0 else 0.0
        web_cpc = round(web_sp / web_clk, 2) if web_clk > 0 else cpc
        cold_abo = float(max(15, min(35, int(round(18.0 * web_cpc))))) if web_clk >= 5 and web_cpc > 0 else (18.0 if cc == "PR" else 25.0)
        c_rule = reg.get_country_rule(cc)
        by_cc[cc] = {
            "country_code": cc,
            "country_name_cn": c_rule.get("country_name_cn", cc),
            "rows_cnt": int(r["rows_cnt"] or 0),
            "spend_usd": sp,
            "bound_spend_usd": round(float(r["bound_spend_usd"] or 0.0), 2),
            "legacy_unbound_spend_usd": round(float(r["legacy_spend_usd"] or 0.0), 2),
            "impressions": impr,
            "link_clicks": clk,
            "fb_purchases": int(r["fb_pur"] or 0),
            "cpm_usd": cpm,
            "cpc_usd": cpc,
            "web_cpc_usd": web_cpc,
            "ctr_pct": ctr,
            "recommended_cold_start_abo_usd": cold_abo,
        }

    us_sp = float((by_cc.get("US") or {}).get("spend_usd") or 0.0)
    pr_sp = float((by_cc.get("PR") or {}).get("spend_usd") or 0.0)
    us_pr_tot = us_sp + pr_sp
    pr_share_pct = round(pr_sp * 100.0 / us_pr_tot, 1) if us_pr_tot > 0 else 0.0
    cannibal_alert = us_pr_tot >= 40.0 and pr_share_pct > 30.0
    cannibal_note = (
        f"美属波多黎各(PR)因低CPM虹吸了 {pr_share_pct:.1f}% 的美区总消耗（>${pr_sp:.2f}/${us_pr_tot:.2f}），严禁美区与PR混放同一广告组，必须物理拆组限额！"
        if cannibal_alert
        else "美区(US)与波多黎各(PR)预算配比正常"
    )
    return {
        "countries": by_cc,
        "by_country_list": list(by_cc.values()),
        "us_pr_spend_share_pr_pct": pr_share_pct,
        "us_vs_pr_cannibalization_alert": cannibal_alert,
        "cannibalization_note_cn": cannibal_note,
    }


def build_dynamic_target_cpa_ladder(breakeven_cpa_usd: float, target_ratio: float = 0.85) -> dict[str, float]:
    """Compute proportional Target-CPA budget & 3-tier stop-loss ladder (`0.5x -> 1.0~1.5x -> 2.0x CPA`)."""
    target_cpa = round(max(20.0, float(breakeven_cpa_usd or 110.0) * target_ratio), 2)
    return {
        "breakeven_cpa_usd": round(float(breakeven_cpa_usd or 110.0), 2),
        "target_cpa_usd": target_cpa,
        "abo_daily_test_rec_usd": round(0.55 * target_cpa, 2),
        "tier1_05x_frontend_check_usd": round(0.50 * target_cpa, 2),
        "tier2_10x_zero_intent_stop_usd": round(1.00 * target_cpa, 2),
        "tier2_15x_high_intent_buffer_usd": round(1.50 * target_cpa, 2),
        "tier3_20x_hard_stop_usd": round(2.00 * target_cpa, 2),
    }


def detect_cbo_fatigue_cannibals(
    reg: DynamicRegistry,
    site_ids: list[str] | None = None,
    *,
    start_date_pt: str | None = None,
    end_date_pt: str | None = None,
) -> list[dict[str, Any]]:
    """Detect fatigued high-frequency ads inside CBO campaigns that cannibalize >=25% of campaign budget while exceeding breakeven CPA."""
    clauses = [
        "COALESCE(v.budget_type, 'ABO') = 'CBO'",
        "v.country_code IN ('US', 'PR')",
        "UPPER(COALESCE(v.delivery_status, 'ACTIVE')) NOT IN ('PAUSED', 'INACTIVE', 'ARCHIVED', 'DELETED', 'COMPLETED', 'OFF', 'NOT_DELIVERING', '0')",
        "COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')",
    ]
    params: list[Any] = []
    if site_ids is not None:
        if not site_ids:
            return []
        clauses.append(f"v.site_id IN ({','.join('?' * len(site_ids))})")
        params.extend(site_ids)
    if start_date_pt:
        clauses.append("COALESCE(v.settlement_date_pt, v.report_end_date) >= ?")
        params.append(start_date_pt)
    if end_date_pt:
        clauses.append("COALESCE(v.settlement_date_pt, v.report_end_date) <= ?")
        params.append(end_date_pt)

    rows = reg.con.execute(
        f"""
        SELECT v.site_id, v.ad_account_id, v.campaign_name_raw,
               COALESCE(NULLIF(v.ad_id, ''), v.ad_name, v.campaign_name_raw) AS ad_key,
               COALESCE(v.ad_name, v.campaign_name_raw) AS ad_name,
               v.global_cr_id, v.country_code,
               SUM(v.spend_usd) AS sp,
               SUM(v.impressions) AS impr,
               SUM(v.link_clicks) AS clk,
               MAX(v.frequency) AS freq,
               MAX(v.hook_rate_pct) AS hook_rate_pct,
               SUM(v.adds_to_cart) AS atc,
               SUM(COALESCE(v.adds_of_payment_info, 0)) AS pay_info,
               SUM(v.fb_purchases) AS fb_pur
        FROM v_ad_canonical_latest v
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
        WHERE {' AND '.join(clauses)}
        GROUP BY v.site_id, v.ad_account_id, v.campaign_name_raw, ad_key
        """,
        params,
    ).fetchall()

    by_camp: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for r in rows:
        d = dict(r)
        key = (str(d["site_id"]), str(d["ad_account_id"]), str(d["campaign_name_raw"]))
        by_camp.setdefault(key, []).append(d)

    be_map: dict[tuple[str, str], float] = {}
    alerts: list[dict[str, Any]] = []
    for (sid, acc_id, camp_name), camp_ads in by_camp.items():
        if len(camp_ads) < 2:
            continue
        camp_sp = sum(float(a["sp"] or 0.0) for a in camp_ads)
        if camp_sp < 60.0:
            continue
        for a in camp_ads:
            cc = str(a["country_code"] or "US").upper()
            eff_cc = cc if cc in ("US", "PR") else "US"
            if (sid, eff_cc) not in be_map:
                be_map[(sid, eff_cc)] = float(dynamic_breakeven_cpa(reg, eff_cc, sid)["breakeven_cpa_usd"])
            b_cpa = be_map[(sid, eff_cc)]

            sp = float(a["sp"] or 0.0)
            freq = float(a["freq"] or 0.0)
            impr = int(a["impr"] or 0)
            clk = int(a["clk"] or 0)
            ctr = round(clk * 100.0 / impr, 2) if impr > 0 else 0.0
            fb_pur = int(a["fb_pur"] or 0)
            cid = a.get("global_cr_id")
            ord_paid = 0
            if cid:
                orow = reg.con.execute(
                    "SELECT COUNT(*) AS c FROM unified_orders WHERE attributed_cr_id = ? AND is_internal_test = 0 AND payment_status = 'PAID'",
                    (cid,),
                ).fetchone()
                ord_paid = int(orow["c"] or 0) if orow else 0
            paid_n = max(fb_pur, ord_paid)
            cpa = round(sp / paid_n, 2) if paid_n > 0 else None
            share_pct = round(sp * 100.0 / camp_sp, 1) if camp_sp > 0 else 0.0

            is_over_cpa = (paid_n == 0 and sp >= 0.5 * b_cpa) or (cpa is not None and cpa > b_cpa)
            if freq >= 3.5 and share_pct >= 25.0 and is_over_cpa:
                peer_winners = [
                    p["ad_name"]
                    for p in camp_ads
                    if p["ad_key"] != a["ad_key"]
                    and int(p["fb_pur"] or 0) > 0
                    and (float(p["sp"] or 0.0) / max(1, int(p["fb_pur"] or 0))) <= b_cpa
                ]
                peer_hint = f"释放给同组赢家 {peer_winners[0]}" if peer_winners else "释放给同组高效素材"
                hook_val = round(float(a["hook_rate_pct"]), 2) if a["hook_rate_pct"] is not None else None
                hook_txt = f"，前3秒完播率跌至 {hook_val:.1f}%（优秀线 20%-25%）" if (hook_val is not None and hook_val < 20.0) else ""
                cpa_txt = f"单均成本飙至 ${cpa:.2f}（超预警线 ${b_cpa:.0f}）" if cpa is not None else f"空烧 ${sp:.2f} 零成交"
                alerts.append(
                    {
                        "site_id": sid,
                        "ad_account_id": acc_id,
                        "campaign_name": camp_name,
                        "ad_id": a["ad_key"],
                        "ad_name": a["ad_name"],
                        "global_cr_id": cid,
                        "spend_usd": round(sp, 2),
                        "campaign_spend_usd": round(camp_sp, 2),
                        "spend_share_pct": share_pct,
                        "frequency": round(freq, 2),
                        "ctr_pct": ctr,
                        "hook_rate_pct": hook_val,
                        "paid_orders_cnt": paid_n,
                        "realized_cpa_usd": cpa,
                        "breakeven_cpa_usd": round(b_cpa, 2),
                        "winner_peer_ad_name": peer_winners[0] if peer_winners else None,
                        "action_cn": (
                            f"CBO 疲劳虹吸预警：{camp_name} 内广告 {a['ad_name']} 频次高达 {freq:.2f}{hook_txt}，"
                            f"{cpa_txt}，却吞掉该 CBO 系列 {share_pct:.1f}% 预算（${sp:.2f}/${camp_sp:.2f}）——建议立即关停该疲劳素材，将预算{peer_hint}！"
                        ),
                    }
                )
    alerts.sort(key=lambda x: (-x["spend_usd"], -x["frequency"]))
    return alerts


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
    _include_team_ref: bool = True,
) -> dict[str, Any]:
    """Compute the complete Dual-Leaderboard Horse-Racing Engine & 4-Tab War Room payload."""
    ref_now = now_utc or datetime.now(timezone.utc)
    cpqi_target = reg.get_float("cpqi_target_usd", 35.0)
    tau_cr = reg.get_float("creative_prior_tau_usd", 50.0)
    sentinel_min_pct = reg.get_float("clean_visit_sentinel_min_pct", 50.0)
    link_sentinel_enabled = reg.get_bool("link_anomaly_sentinel_enabled", True)
    low_ctr_fuse_pct = reg.get_float("early_low_ctr_fuse_pct", 0.8)
    mu_0 = 100.0 / max(1.0, cpqi_target)

    # Compute site priors across ALL active sites so `Score_Global` (`Lift_i`) is calibrated even if Admin filters view
    all_site_priors = compute_site_dynamic_priors(reg, None)
    gateway_shield = detect_gateway_outage_shield(reg.con)

    # Load all creatives in scope (excluding transient DRAFT / HARD_BLOCKED / ARCHIVED_DUP / LEGACY_ARCHIVED)
    cv_clauses = ["c.lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED')"]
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
        SELECT c.*, s.site_display_name, s.daily_budget_cap_usd, s.site_status, s.is_active AS site_is_active,
               s.store_timezone, u.display_name AS creator_name, u.buyer_code
        FROM creatives_vault c
        JOIN sites s ON s.site_id = c.site_id
        LEFT JOIN users_and_buyers u ON u.user_id = c.created_by_user_id
        WHERE {' AND '.join(cv_clauses)}
        ORDER BY c.created_at DESC
        """,
        cv_params,
    ).fetchall()

    # Fallback site -> primary assigned buyer map (so WP-synced creatives show real buyer name instead of '—')
    site_owner_map: dict[str, dict[str, str]] = {}
    for sba in reg.con.execute(
        """
        SELECT sba.site_id, u.display_name, u.buyer_code
        FROM site_buyer_assignments sba
        JOIN users_and_buyers u ON u.user_id = sba.user_id
        WHERE sba.effective_to_gmt IS NULL AND u.is_active = 1
        ORDER BY CASE WHEN sba.assignment_role = 'PRIMARY_BUYER' THEN 0 ELSE 1 END
        """
    ).fetchall():
        if sba["site_id"] not in site_owner_map:
            site_owner_map[sba["site_id"]] = {
                "display_name": str(sba["display_name"] or ""),
                "buyer_code": str(sba["buyer_code"] or ""),
            }

    # Pre-scan cross-site exact MD5 / pHash (>80%) collisions across active non-legacy creatives
    cross_site_dup_peers: dict[str, list[str]] = {}
    cross_site_dup_map: dict[str, str] = {}
    all_active_peer_crs = reg.con.execute(
        """
        SELECT c.global_cr_id, c.site_id, s.site_display_name, c.file_md5, c.image_phash
        FROM creatives_vault c
        JOIN sites s ON s.site_id = c.site_id
        WHERE c.store_cr_code IS NOT NULL
          AND c.lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED', 'BLACKLISTED')
          AND COALESCE(c.attribution_mode, 'BOUND_VERIFIED') != 'LEGACY_UNBOUND'
          AND COALESCE(s.is_active, 1) = 1
        """
    ).fetchall()
    for i_a, r_a in enumerate(all_active_peer_crs):
        md5_a = str(r_a["file_md5"] or "")
        ph_a = str(r_a["image_phash"] or "")
        if md5_a.startswith(("wp_catalog_", "legacy_")):
            md5_a = ""
        for r_b in all_active_peer_crs[i_a + 1 :]:
            if r_a["site_id"] == r_b["site_id"]:
                continue
            md5_b = str(r_b["file_md5"] or "")
            ph_b = str(r_b["image_phash"] or "")
            if md5_b.startswith(("wp_catalog_", "legacy_")):
                md5_b = ""
            same_img = bool(md5_a and md5_b and md5_a == md5_b) or (
                bool(ph_a and ph_b) and phash_similarity(ph_a, ph_b) > 0.80
            )
            if same_img:
                short_a = str(r_a["site_display_name"] or r_a["site_id"]).split("·")[0].strip()
                short_b = str(r_b["site_display_name"] or r_b["site_id"]).split("·")[0].strip()
                peers_a = cross_site_dup_peers.setdefault(r_a["global_cr_id"], [])
                if short_b not in peers_a:
                    peers_a.append(short_b)
                peers_b = cross_site_dup_peers.setdefault(r_b["global_cr_id"], [])
                if short_a not in peers_b:
                    peers_b.append(short_a)
    for cid_k, p_list in cross_site_dup_peers.items():
        cross_site_dup_map[cid_k] = f"与{'/'.join(p_list)}共用同张原图（防关联）"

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
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.spend_usd * (1.0 + COALESCE(l.topup_fee_rate, 0.05)) ELSE 0 END) AS real_outlay_usd,
               SUM(v.spend_usd) AS all_spend_usd,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.impressions ELSE 0 END) AS impr,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.link_clicks ELSE 0 END) AS clk,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.landing_page_views ELSE 0 END) AS lpv,
               MAX(COALESCE(v.has_lpv_metric, 1)) AS has_lpv_m,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.adds_to_cart ELSE 0 END) AS atc,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.checkouts_initiated ELSE 0 END) AS csv_ic,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN COALESCE(v.adds_of_payment_info, 0) ELSE 0 END) AS csv_pay_info,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.fb_purchases ELSE 0 END) AS csv_pur,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN COALESCE(v.post_engagements, 0) ELSE 0 END) AS post_eng,
               MAX(v.hook_rate_pct) AS max_hook_rate_pct,
               MAX(CASE WHEN COALESCE(v.budget_type, 'ABO') = 'CBO' THEN 1 ELSE 0 END) AS has_cbo_ad,
               SUM(CASE WHEN v.country_code IN ('US','PR') THEN COALESCE(v.messaging_conversations, 0) ELSE 0 END) AS csv_msg,
               MAX(CASE WHEN COALESCE(v.ad_objective_kind, 'WEBSITE_CONVERSION') = 'MESSAGING' THEN 1 ELSE 0 END) AS is_msg_obj,
               MAX(CASE
                   WHEN COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
                    AND COALESCE(s2.site_status, CASE WHEN COALESCE(s2.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
                   THEN 1 ELSE 0 END) AS has_operable_ad,
               MAX(v.ad_account_id) AS primary_ad_account_id,
               MAX(COALESCE(l.account_status, 'ACTIVE')) AS primary_account_status,
               MAX(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'LEGACY_UNBOUND' THEN 1 ELSE 0 END) AS has_legacy_unbound_snap,
               MAX(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' THEN 1 ELSE 0 END) AS has_bound_verified_snap,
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
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
        LEFT JOIN sites s2 ON s2.site_id = v.site_id
        WHERE {' AND '.join(ais_clauses)}
        GROUP BY v.global_cr_id
        """,
        ais_params,
    ).fetchall():
        spend_by_cr[sr["global_cr_id"]] = dict(sr)

    # Authoritative live delivery state per creative (unbounded across all canonical snapshots so
    # already-paused ads or ads missing from their ad account's newer DAILY_CANONICAL day auto-retire!)
    INACTIVE_DELIV_SET = {"PAUSED", "INACTIVE", "ARCHIVED", "DELETED", "COMPLETED", "OFF", "NOT_DELIVERING", "0"}
    acct_max_pt_map: dict[str, str] = {}
    for amr in reg.con.execute(
        """
        SELECT ad_account_id, MAX(COALESCE(settlement_date_pt, report_end_date)) AS max_pt
        FROM v_ad_canonical_latest
        WHERE COALESCE(spend_usd, 0) > 0
          AND COALESCE(snapshot_kind, 'DAILY_CANONICAL') = 'DAILY_CANONICAL'
          AND LOWER(TRIM(COALESCE(ad_name, ''))) NOT IN ('no data available.', 'no data available')
        GROUP BY ad_account_id
        """
    ).fetchall():
        if amr["ad_account_id"] and amr["max_pt"]:
            acct_max_pt_map[str(amr["ad_account_id"])] = str(amr["max_pt"])[:10]

    cr_delivery_state: dict[str, dict[str, Any]] = {}
    deliv_clauses = ["global_cr_id IS NOT NULL"]
    deliv_params: list[Any] = []
    if site_ids is not None and site_ids:
        deliv_clauses.append(f"site_id IN ({','.join('?' * len(site_ids))})")
        deliv_params.extend(site_ids)
    inst_by_cr: dict[str, list[dict[str, Any]]] = {}
    for dr in reg.con.execute(
        f"""
        WITH ranked AS (
            SELECT global_cr_id,
                   ad_account_id,
                   COALESCE(
                       NULLIF(ad_id, ''),
                       COALESCE(NULLIF(campaign_id, ''), campaign_name_raw, '')
                       || '::' || COALESCE(NULLIF(adset_id, ''), adset_name, '')
                       || '::' || COALESCE(ad_name, '')
                   ) AS ad_key,
                   UPPER(TRIM(COALESCE(delivery_status, 'ACTIVE'))) AS deliv_st,
                   COALESCE(settlement_date_pt, report_end_date) AS last_pt,
                   COALESCE(snapshot_kind, 'DAILY_CANONICAL') AS snap_kind,
                   ROW_NUMBER() OVER (
                       PARTITION BY global_cr_id, ad_account_id,
                       COALESCE(
                           NULLIF(ad_id, ''),
                           COALESCE(NULLIF(campaign_id, ''), campaign_name_raw, '')
                           || '::' || COALESCE(NULLIF(adset_id, ''), adset_name, '')
                           || '::' || COALESCE(ad_name, '')
                       )
                       ORDER BY COALESCE(settlement_date_pt, report_end_date) DESC, imported_at DESC, batch_id DESC
                   ) AS rn
            FROM v_ad_canonical_latest
            WHERE {' AND '.join(deliv_clauses)}
        )
        SELECT global_cr_id, ad_account_id, ad_key, deliv_st, last_pt, snap_kind
        FROM ranked
        WHERE rn = 1
        """,
        deliv_params,
    ).fetchall():
        inst_by_cr.setdefault(str(dr["global_cr_id"]), []).append(dict(dr))

    for cid_k, insts in inst_by_cr.items():
        any_active = False
        has_explicit_paused = False
        newer_acct_pt = ""
        for inst in insts:
            st_up = str(inst["deliv_st"] or "ACTIVE").upper()
            l_pt = str(inst["last_pt"] or "")[:10]
            acc_id = str(inst["ad_account_id"] or "")
            acc_max = acct_max_pt_map.get(acc_id, "")
            is_paused_flag = st_up in INACTIVE_DELIV_SET
            is_absent_on_newer_day = bool(acc_max and l_pt and l_pt < acc_max)
            if is_paused_flag:
                has_explicit_paused = True
            if is_absent_on_newer_day and acc_max > newer_acct_pt:
                newer_acct_pt = acc_max
            if (not is_paused_flag) and (not is_absent_on_newer_day):
                any_active = True
        if not any_active and insts:
            reason_cn = (
                "Meta 报表最新投放状态已关闭 (PAUSED)"
                if has_explicit_paused
                else f"该广告户已导 {newer_acct_pt} 日结表，本素材当日 0 消耗已停投"
            )
            cr_delivery_state[cid_k] = {
                "delivery_status": "PAUSED",
                "is_auto_stopped": True,
                "stopped_reason_cn": reason_cn,
            }
        else:
            cr_delivery_state[cid_k] = {
                "delivery_status": "ACTIVE",
                "is_auto_stopped": False,
                "stopped_reason_cn": "",
            }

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
    cbo_cannibals = detect_cbo_fatigue_cannibals(reg, site_ids, start_date_pt=start_date_pt, end_date_pt=end_date_pt)
    cbo_cannibal_by_cr = {x["global_cr_id"]: x for x in cbo_cannibals if x.get("global_cr_id")}
    be_cache: dict[tuple[str, str], dict[str, Any]] = {}
    rule_cache: dict[str, dict[str, Any]] = {}

    # P3-2: Per-(account, country) & country-level robust MEDIAN benchmark CPM for soft-throttle vs high-value precision split
    acct_cc_cpm_samples: dict[tuple[str, str], list[float]] = {}
    cc_cpm_samples: dict[str, list[float]] = {}
    for br in reg.con.execute(
        """
        SELECT ad_account_id, UPPER(COALESCE(country_code, 'US')) AS cc,
               COALESCE(NULLIF(ad_id,''), ad_name) AS ad_key,
               SUM(spend_usd) AS sp, SUM(impressions) AS impr
        FROM v_ad_canonical_latest
        WHERE impressions >= 300 AND spend_usd > 0 AND country_code IN ('US', 'PR')
        GROUP BY ad_account_id, UPPER(COALESCE(country_code, 'US')), COALESCE(NULLIF(ad_id,''), ad_name)
        """
    ).fetchall():
        impr_v = int(br["impr"] or 0)
        sp_v = float(br["sp"] or 0.0)
        if impr_v >= 300 and sp_v > 0:
            ad_cpm = round(sp_v * 1000.0 / impr_v, 2)
            acc_k = (str(br["ad_account_id"] or ""), str(br["cc"]))
            acct_cc_cpm_samples.setdefault(acc_k, []).append(ad_cpm)
            cc_cpm_samples.setdefault(str(br["cc"]), []).append(ad_cpm)

    def _median_cpm(vals: list[float]) -> float:
        sv = sorted(vals)
        n = len(sv)
        if n == 0:
            return 0.0
        mid = n // 2
        return round(sv[mid] if (n % 2 == 1) else (sv[mid - 1] + sv[mid]) / 2.0, 2)

    acct_cc_cpm_bench: dict[tuple[str, str], float] = {
        k: _median_cpm(vs) for k, vs in acct_cc_cpm_samples.items() if len(vs) >= 2
    }
    cc_cpm_bench: dict[str, float] = {
        k: _median_cpm(vs) for k, vs in cc_cpm_samples.items() if vs
    }

    all_evaluated: list[dict[str, Any]] = []
    tab1_personal: list[dict[str, Any]] = []
    tab2_candidates: list[dict[str, Any]] = []
    tab3_winners: list[dict[str, Any]] = []
    tab4_falsified: list[dict[str, Any]] = []
    tab4_unverified_creatives: list[dict[str, Any]] = []
    legacy_potential_creatives: list[dict[str, Any]] = []
    pending_launch_creatives: list[dict[str, Any]] = []
    from ..ingestors.fb_csv_parser import _has_lexicon_violation

    for cv_row in cv_rows:
        cv = dict(cv_row)
        cr_id = cv["global_cr_id"]
        sid = cv["site_id"]
        cc = str(cv.get("target_country") or "US").upper()
        cohort = str(cv.get("cohort_mode") or "standard_abo")
        lc_state = str(cv.get("lifecycle_state") or "TESTING")
        site_st = normalize_site_status(cv.get("site_status"), is_active=cv.get("site_is_active", 1))

        eff_cc = cc if cc in ("US", "PR") else "US"
        if (sid, eff_cc) not in be_cache:
            be_cache[(sid, eff_cc)] = dynamic_breakeven_cpa(reg, eff_cc, sid)
        b_cpa = float(be_cache[(sid, eff_cc)]["breakeven_cpa_usd"])
        cpa_ladder = build_dynamic_target_cpa_ladder(b_cpa)
        if eff_cc not in rule_cache:
            rule_cache[eff_cc] = reg.get_country_rule(eff_cc)
        s1_spend = float(rule_cache[eff_cc].get("stage1_spend_usd") or (18.0 if eff_cc == "PR" else 22.0))
        s2_spend = float(rule_cache[eff_cc].get("stage2_spend_usd") or (35.0 if eff_cc == "PR" else 45.0))
        min_stage1_ctr = float(rule_cache[eff_cc].get("stage1_min_ctr_pct") or 1.5)
        min_be_roas = float(be_cache[(sid, eff_cc)].get("min_breakeven_roas") or 2.82)

        sp_info = spend_by_cr.get(cr_id, {})
        cv_attr_raw = normalize_attribution_mode(cv.get("attribution_mode"))
        has_leg_snap = bool(int(sp_info.get("has_legacy_unbound_snap") or 0) == 1)
        has_bnd_snap = bool(int(sp_info.get("has_bound_verified_snap") or 0) == 1)
        if cv_attr_raw == "LEGACY_UNBOUND" or cohort == "legacy_unbound" or lc_state in ("LEGACY_UNVERIFIED_POTENTIAL", "LEGACY_FRONTEND_FAILED", "LEGACY_UNVERIFIED") or (has_leg_snap and not has_bnd_snap):
            attr_mode = "LEGACY_UNBOUND"
        else:
            attr_mode = "BOUND_VERIFIED"

        acc_st = normalize_account_status(sp_info.get("primary_account_status") or "ACTIVE")
        cr_is_operable = bool(int(sp_info.get("has_operable_ad") or 0) == 1) if sp_info else is_asset_operable("ACTIVE", site_st)
        st = _extract_store_bridge_truth_for_creative(cv, start_date_pt=start_date_pt, end_date_pt=end_date_pt)

        spend = float(sp_info.get("target_spend_usd") or 0.0)
        all_spend = float(sp_info.get("all_spend_usd") or 0.0)
        if spend <= 0.0 and st and float(st.get("spend_usd") or 0.0) > 0.0:
            spend = float(st["spend_usd"])
            all_spend = max(all_spend, spend)
        impr = int(sp_info.get("impr") or 0)
        clicks = int(sp_info.get("clk") or 0)
        if clicks <= 0 and st:
            clicks = int(st.get("clicks") or 0) or int(st.get("visitors") or 0)
        raw_lpv = int(sp_info.get("lpv") or 0)
        raw_atc = int(sp_info.get("atc") or 0)
        csv_ic = int(sp_info.get("csv_ic") or 0)
        csv_pay_info = int(sp_info.get("csv_pay_info") or 0)
        csv_pur = int(sp_info.get("csv_pur") or 0)
        post_engagements = int(sp_info.get("post_eng") or 0)
        hook_rate_pct = round(float(sp_info["max_hook_rate_pct"]), 2) if sp_info.get("max_hook_rate_pct") is not None else None
        csv_msg = int(sp_info.get("csv_msg") or 0)
        is_msg_obj = bool(int(sp_info.get("is_msg_obj") or 0) == 1)
        freq = round(float(sp_info.get("max_freq") or 0.0), 2)
        rep_tz = str(sp_info.get("reporting_tz") or "America/Los_Angeles")
        is_plus8 = is_legacy_plus8_timezone(rep_tz)

        cpm = round(spend * 1000.0 / impr, 2) if impr > 0 else 0.0
        cpc = round(spend / clicks, 2) if clicks > 0 else 0.0
        ctr_pct = round(clicks * 100.0 / impr, 2) if impr > 0 else 0.0

        # S-tier Clean Visits & Upgraded A-tier B2B Persona Score (priority: WP Store Bridge valid_visitors + 4-tier intent + 15-dim profiles!)
        v_sa = vis_sa_map.get(cr_id)
        st_persona_detail: dict[str, Any] | None = None
        if st and (int(st.get("valid_visitors") or 0) > 0 or int(st.get("visitors") or 0) > 0 or bool(st.get("profiles_15d"))):
            clean_visits = int(st.get("valid_visitors") or 0)
            raw_visit_numer = int(st.get("visitors") or clean_visits)
            st_persona_detail = _compute_store_bridge_persona_score(st, st.get("profiles_15d") or {})
            b2b_persona = float(st_persona_detail["b2b_persona_score"])
            persona_badge = st_persona_detail["persona_badge_cn"]
            persona_status = "STORE_BRIDGE_15D"
            probe_ic = max(int(st.get("checkout") or 0), int(st.get("cashier") or 0))
            has_real_probe = True
        elif v_sa and v_sa["has_probe_data"]:
            clean_visits = int(v_sa["clean_visits"])
            raw_visit_numer = int(v_sa["raw_hits"])
            b2b_persona = float(v_sa["b2b_persona_score"])
            persona_badge = v_sa["persona_badge_cn"]
            persona_status = v_sa["persona_status"]
            probe_ic = int(v_sa["probe_checkout_sessions"])
            has_real_probe = True
        else:
            clean_visits = min(clicks, raw_lpv) if clicks > 0 else raw_lpv
            raw_visit_numer = raw_lpv
            b2b_persona = 50.0
            persona_badge = "画像待接入 (默认50分)"
            persona_status = "PENDING_PROBE"
            probe_ic = 0
            has_real_probe = False

        # Qualified High-Intent Actions `I_i = max(checkout, cashier) + qualified_wa` (NEVER add raw CSV messaging_conversations onto Website CPQI!)
        ow = ord_wa_map.get(cr_id, {})
        store_atc = int(st.get("add_to_cart") or 0) if st else 0
        store_checkout = int(st.get("checkout") or 0) if st else 0
        store_cashier = int(st.get("cashier") or 0) if st else 0
        store_orders_bridge = int(st.get("orders") or 0) if st else 0
        store_sales_bridge = float(st.get("sales_usd") or 0.0) if st else 0.0

        ord_paid_ledger = int(ow.get("paid_orders_cnt") or 0)
        store_paid = max(ord_paid_ledger, store_orders_bridge)
        paid_cnt = store_paid if (int(ow.get("dedup_ic_cnt") or 0) > 0 or store_orders_bridge > 0) else max(store_paid, csv_pur)
        first_party_ic = max(int(ow.get("dedup_ic_cnt") or 0), store_paid, probe_ic, store_checkout, store_cashier)
        dedup_ic = first_party_ic if first_party_ic > 0 else max(csv_ic, csv_pur)
        qual_wa = max(int(ow.get("qualified_wa_cnt") or 0), int(cv.get("wa_high_intent_leads") or 0))
        intent_cnt = dedup_ic + qual_wa

        # Two-stage Cashier Bottleneck Diagnosis (`checkout -> cashier -> orders`)
        eff_checkout_funnel = max(store_checkout, int(ow.get("dedup_ic_cnt") or 0)) if st is not None else dedup_ic
        eff_cashier_funnel = store_cashier
        cashier_rate_pct: float | None = (
            round(min(100.0, eff_cashier_funnel * 100.0 / eff_checkout_funnel), 1)
            if (st is not None and eff_checkout_funnel > 0)
            else None
        )
        cashier_diagnosis: dict[str, Any] | None = None
        if st is not None and eff_checkout_funnel >= 5 and (eff_cashier_funnel / max(eff_checkout_funnel, 1)) < 0.50:
            cashier_diagnosis = {
                "code": "CHECKOUT_TO_CASHIER_DROP",
                "severity": "warn",
                "label_cn": "站内结账页跳收银台桥接流失（查跳转插件/脚本）",
                "checkout": eff_checkout_funnel,
                "cashier": eff_cashier_funnel,
                "orders": paid_cnt,
                "cashier_rate_pct": cashier_rate_pct,
            }
        elif st is not None and eff_cashier_funnel >= 5 and paid_cnt == 0:
            cashier_diagnosis = {
                "code": "CASHIER_TO_PAID_DROP",
                "severity": "warn",
                "label_cn": "客户已进收银台但未付成（查三四手收银台通道风控拒付/卡顿，严禁误杀好素材！）",
                "checkout": eff_checkout_funnel,
                "cashier": eff_cashier_funnel,
                "orders": paid_cnt,
                "cashier_rate_pct": cashier_rate_pct,
            }
        elif csv_pay_info >= 3 and (paid_cnt / max(csv_pay_info, 1)) < 0.45:
            p2p_conv = round(paid_cnt * 100.0 / csv_pay_info, 1)
            cashier_diagnosis = {
                "code": "PAYMENT_INFO_TO_PURCHASE_DROP",
                "severity": "warn",
                "label_cn": f"填卡末端流失预警：{csv_pay_info}次填卡仅成交{paid_cnt}单（填卡→购买率 {p2p_conv}% < 70%正常线），阻力在结账运费/税费/支付风控或B2B对公凭证，非素材定向问题！",
                "checkout": max(dedup_ic, csv_pay_info),
                "cashier": csv_pay_info,
                "orders": paid_cnt,
                "cashier_rate_pct": p2p_conv,
            }

        is_pure_messaging = bool((is_msg_obj or csv_msg > 0) and store_paid == 0 and first_party_ic == 0 and csv_pur == 0)
        ad_objective_kind = "MESSAGING" if is_pure_messaging else "WEBSITE_CONVERSION"
        msg_conv_cnt = csv_msg + qual_wa
        msg_cpr_usd = round(spend / msg_conv_cnt, 2) if (is_pure_messaging and msg_conv_cnt > 0 and spend > 0) else (0.0 if (is_pure_messaging and msg_conv_cnt > 0) else None)
        msg_cpr_beaten = bool(is_pure_messaging and msg_cpr_usd is not None and msg_cpr_usd <= 15.0)

        is_legacy_missing_probe = (attr_mode == "LEGACY_UNBOUND") and (not has_real_probe) and (raw_lpv == 0)
        is_csv_missing_lpv = (not has_real_probe) and (int(sp_info.get("has_lpv_m", 1) if sp_info else 1) == 0) and (raw_lpv == 0)

        if is_legacy_missing_probe or is_csv_missing_lpv:
            # Phase 4.B.2 (`三不用 #2`): Never coerce missing storefront probe / unexported LPV column to 0.0%!
            clean_visits_out: int | None = None
            raw_visit_rate_pct: float | None = None
            clean_visit_rate_pct: float | None = None
            probe_visitors: int | None = None
            probe_atc_rate: float | None = None
            probe_ic_rate: float | None = None
            click_to_visit_loss_pct: float | None = None
            probe_status_label_cn = "未绑探针（老站基线）" if is_legacy_missing_probe else "报表未含落地页浏览列"
            if is_legacy_missing_probe:
                persona_badge = "未绑探针（老站基线）"
                persona_status = "LEGACY_NO_PROBE"
        else:
            clean_visits_out = clean_visits
            raw_visit_rate_pct = round(raw_visit_numer * 100.0 / clicks, 1) if clicks > 0 else 0.0
            clean_visit_rate_pct = (
                100.0
                if ((is_msg_obj or is_pure_messaging) and raw_lpv == 0 and not has_real_probe)
                else (min(100.0, round(clean_visits * 100.0 / clicks, 1)) if clicks > 0 else 0.0)
            )
            probe_visitors = clean_visits
            eff_atc = max(raw_atc, store_atc, dedup_ic)
            probe_atc_rate = round(min(100.0, eff_atc * 100.0 / clean_visits), 1) if clean_visits > 0 else (0.0 if clicks > 0 else None)
            probe_ic_rate = round(min(100.0, dedup_ic * 100.0 / clean_visits), 1) if clean_visits > 0 else (0.0 if clicks > 0 else None)
            click_to_visit_loss_pct = round(max(0.0, 100.0 - float(clean_visit_rate_pct)), 1) if clicks > 0 else None
            probe_status_label_cn = (
                "已接入独立站双桥S级真值" if (st is not None and has_real_probe) else ("已接入探针闭环" if has_real_probe else "按广告进站回传")
            )

        paid_rev = round(float(ow.get("paid_revenue_usd") or 0.0), 2) if ord_paid_ledger > 0 else round(store_sales_bridge, 2)
        paid_profit = round(float(ow.get("paid_profit_usd") or 0.0), 2)
        pre_ad_acct_margin = round(float(ow.get("pre_ad_acct_margin_usd") or 0.0), 2)
        pre_ad_cash_margin = round(float(ow.get("pre_ad_cash_margin_usd") or 0.0), 2)
        real_ad_outlay = round(float(sp_info.get("real_outlay_usd") or (spend * 1.05)), 2) if spend > 0 else 0.0
        cash_poas_ratio = round(pre_ad_cash_margin / real_ad_outlay, 2) if (real_ad_outlay > 0 and ord_paid_ledger > 0) else None
        realized_cps = round(real_ad_outlay / paid_cnt, 2) if (paid_cnt > 0 and real_ad_outlay > 0) else None
        net_poas = round(paid_profit / spend, 2) if (spend > 0 and ord_paid_ledger > 0) else (round((paid_cnt * b_cpa) / spend, 2) if (spend > 0 and paid_cnt > 0) else 0.0)

        vip_400 = int(ow.get("vip_400_orders_cnt") or 0)
        vip_600 = int(ow.get("vip_600_orders_cnt") or 0)
        vip_wa = int(ow.get("vip_wa_cnt") or 0)
        has_vip_signal = (vip_400 > 0) or (vip_600 > 0) or (vip_wa > 0)

        cpqi_usd = round(spend / intent_cnt, 2) if (intent_cnt > 0 and spend > 0.0) else None
        realized_cpa = round(spend / paid_cnt, 2) if (paid_cnt > 0 and spend > 0.0) else None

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

        # P3-2: Whale ROAS Green Shield + Two-Stage Adaptive Weights (45/40/15 for paid>=1; 65/35 for paid==0; 0% CTR/Visit!)
        avg_aov_cr = round(paid_rev / paid_cnt, 2) if (paid_cnt > 0 and paid_rev > 0.0) else 0.0
        book_roas = round(paid_rev / spend, 2) if (spend > 0.0 and paid_rev > 0.0) else 0.0
        whale_roas_threshold = round(min_be_roas * 1.10, 2)
        whale_roas_green_shield = bool(
            paid_cnt >= 1 and avg_aov_cr >= 260.0 and book_roas >= whale_roas_threshold
        )

        # Site-level or fleet-level payment gateway protection status (P3-3)
        site_gw_info = (gateway_shield.get("site_shields") or {}).get(sid) or {}
        site_gw_shield_active = bool(site_gw_info.get("active") or gateway_shield.get("fleet_active"))

        # `Paid_And_VIP_Bonus_i` (`0~100`) combining CPA efficiency & book ROAS efficiency
        is_window_mature = (hours_elapsed >= 48.0) or (spend >= 50.0)
        if whale_roas_green_shield or has_vip_signal or (qual_wa >= 2) or (cash_poas_ratio is not None and cash_poas_ratio >= 1.0):
            paid_vip_bonus = 100.0
        elif paid_cnt >= 1 and (realized_cpa is None or realized_cpa <= b_cpa):
            roas_lift = min(15.0, max(0.0, (book_roas / max(0.5, min_be_roas) - 0.8) * 15.0)) if book_roas > 0 else 0.0
            paid_vip_bonus = min(98.0, round(78.0 + 4.0 * max(0, paid_cnt - 1) + roas_lift, 1))
        elif paid_cnt >= 1:
            roas_ratio = (book_roas / max(0.5, min_be_roas)) if book_roas > 0 else 0.5
            paid_vip_bonus = round(_clamp(45.0 + 35.0 * min(1.0, roas_ratio), 40.0, 80.0), 1)
        elif site_gw_shield_active and intent_cnt >= 1:
            paid_vip_bonus = 60.0
        elif is_window_mature and intent_cnt == 0:
            paid_vip_bonus = 0.0
        else:
            paid_vip_bonus = 30.0

        eff_cpqi_target = round(min(cpqi_target, max(10.0, b_cpa * 0.30)), 2)

        # `Wholesale_VIP_Weight_i` (`0~100`) for Cross-Site `Score_Global`
        if whale_roas_green_shield or vip_600 >= 1 or (vip_400 + vip_wa) >= 2:
            wholesale_vip_weight = 100.0
        elif vip_400 >= 1 or vip_wa >= 1 or qual_wa >= 1:
            wholesale_vip_weight = 90.0
        elif paid_cnt >= 1 and (realized_cpa is None or realized_cpa <= b_cpa):
            wholesale_vip_weight = 75.0
        elif intent_cnt >= 2 and cpqi_usd is not None and cpqi_usd <= eff_cpqi_target:
            wholesale_vip_weight = 58.0
        else:
            wholesale_vip_weight = 30.0

        # Two-stage adaptive Personal Score (`paid>=1`: 45% paid/ROAS + 40% intent + 15% 15-D purity; `paid==0`: 65% intent + 35% 15-D purity)
        if paid_cnt >= 1:
            score_weight_stage = "PAID_45_40_15"
            paid_vip_pts = round(0.45 * paid_vip_bonus, 1)
            intent_pts = round(0.40 * intent_score_i, 1)
            persona_pts = round(0.15 * b2b_persona, 1)
        else:
            score_weight_stage = "ZERO_PAID_65_35"
            paid_vip_pts = 0.0
            intent_pts = round(0.65 * intent_score_i, 1)
            persona_pts = round(0.35 * b2b_persona, 1)
        score_personal = round(intent_pts + persona_pts + paid_vip_pts, 1)

        lift_pts = round(0.55 * lift_norm_score, 1)
        vip_global_pts = round(0.25 * wholesale_vip_weight, 1)
        score_global = round(lift_pts + round(0.20 * b2b_persona, 1) + vip_global_pts, 1)

        # P3-2: Soft-Throttle High-CPM vs High-Value Precision Traffic Split
        primary_acc_id = str(sp_info.get("primary_ad_account_id") or "")
        bench_cpm = (
            acct_cc_cpm_bench.get((primary_acc_id, eff_cc))
            or cc_cpm_bench.get(eff_cc)
            or (18.0 if eff_cc == "PR" else 42.0)
        )
        is_high_cpm_22x = bool(spend >= s1_spend and impr >= 300 and bench_cpm > 0 and cpm >= bench_cpm * 2.2)
        soft_throttle_risk = bool(
            attr_mode != "LEGACY_UNBOUND"
            and is_high_cpm_22x
            and ctr_pct < 0.7
            and paid_cnt == 0
            and intent_cnt == 0
            and (not is_pure_messaging or msg_conv_cnt == 0)
        )
        high_value_precision = bool(is_high_cpm_22x and ctr_pct >= 1.8)
        if soft_throttle_risk:
            traffic_regime = "SOFT_THROTTLE_RISK"
            traffic_regime_badge_cn = "🟠 疑似擦边软降权"
        elif high_value_precision:
            traffic_regime = "HIGH_VALUE_PRECISION"
            traffic_regime_badge_cn = "🟢 高净值精准竞价"
        else:
            traffic_regime = "NORMAL"
            traffic_regime_badge_cn = ""

        # ---- Verdict State Machine (with calibrated 1.A Real Page-Load Sentinel, Breakeven/CPQI Guardrails & Legacy Isolation) ----
        meta_lpv_pct = min(100.0, round(raw_lpv * 100.0 / clicks, 1)) if (clicks > 0 and raw_lpv > 0) else None
        store_raw_pct = min(100.0, round(raw_visit_numer * 100.0 / clicks, 1)) if (clicks > 0 and raw_visit_numer > 0) else None
        load_rate_candidates = [x for x in (meta_lpv_pct, store_raw_pct) if x is not None]
        effective_load_rate_pct = max(load_rate_candidates) if load_rate_candidates else clean_visit_rate_pct
        has_page_open_proof = (max(raw_atc, store_atc) >= 2) or (intent_cnt >= 1) or (paid_cnt >= 1)

        sentinel_link_anomaly = (
            link_sentinel_enabled
            and (not is_legacy_missing_probe)
            and (not is_msg_obj and not is_pure_messaging)
            and (not has_page_open_proof)
            and effective_load_rate_pct is not None
            and (
                (spend >= 15.0 and clicks >= 15 and effective_load_rate_pct < sentinel_min_pct)
                or (spend >= 15.0 and clicks >= 30 and clean_visit_rate_pct is not None and clean_visit_rate_pct < 20.0)
                or (
                    spend >= 15.0
                    and impr >= 300
                    and clicks >= 5
                    and raw_lpv == 0
                    and (raw_visit_numer or 0) == 0
                    and (clean_visits_out or 0) == 0
                )
            )
        )
        early_low_ctr = (
            attr_mode != "LEGACY_UNBOUND"
            and spend >= 25.0
            and impr >= 400
            and ctr_pct < low_ctr_fuse_pct
            and intent_cnt == 0
            and paid_cnt == 0
            and (not is_pure_messaging or msg_conv_cnt == 0)
        )
        profitable_paid = paid_cnt >= 1 and (
            (realized_cpa is not None and realized_cpa <= b_cpa)
            or (cash_poas_ratio is not None and cash_poas_ratio >= 1.0)
            or whale_roas_green_shield
        )
        cpqi_beaten = cpqi_usd is not None and cpqi_usd <= eff_cpqi_target
        has_any_delivery_or_traffic = bool(
            spend > 0.0
            or all_spend > 0.0
            or impr > 0
            or clicks > 0
            or raw_lpv > 0
            or (clean_visits_out is not None and clean_visits_out > 0)
            or (
                st is not None
                and (
                    int(st.get("visitors") or 0) > 0
                    or int(st.get("valid_visitors") or 0) > 0
                    or int(st.get("orders") or 0) > 0
                )
            )
            or (v_sa is not None and v_sa["has_probe_data"])
            or intent_cnt > 0
            or paid_cnt > 0
            or msg_conv_cnt > 0
        )

        verdict_code = "PROTECTED_48H"
        verdict_badge_cn = f"🛡️ 48h 赛马保护期（余 {hours_left_48}h）"
        verdict_sub_tag = ""
        verdict_style = "tag"
        action_guide_cn = "保护锁生效中：耐心跑满 48 小时，严禁手痒提前乱调预算重置学习期"
        falsified_tag = cv.get("falsified_reason") or ""

        has_csv_snap = bool(sp_info)
        if (
            attr_mode != "LEGACY_UNBOUND"
            and cohort == "standard_abo"
            and lc_state not in ("TOP10_ACTIVE", "BLACKLISTED", "RETIRED")
            and not has_any_delivery_or_traffic
        ):
            verdict_code = "PENDING_LAUNCH"
            if has_csv_snap:
                verdict_badge_cn = "⏳ 0 消耗冷启动"
                verdict_style = "tag"
                action_guide_cn = "已从 Meta CSV 同步到该计划，当前 0 消耗/0 曝光，正在等 Meta 分配流量；起量后自动进入 48h 赛马保护期"
            else:
                verdict_badge_cn = "⏸️ 已领链·待开跑"
                verdict_style = "muted"
                action_guide_cn = "专属追踪链接已创建，尚无广告消耗与进站访客；开跑起量或上传 Meta CSV 后自动开始核算数据"
            score_personal = 0.0
            score_global = 0.0
        elif (
            attr_mode != "LEGACY_UNBOUND"
            and cohort == "standard_abo"
            and lc_state not in ("TOP10_ACTIVE", "BLACKLISTED", "RETIRED")
            and spend <= 0.0
            and has_any_delivery_or_traffic
        ):
            is_unsettled_intraday = bool(start_date_pt and start_date_pt >= today_pt_str())
            if is_unsettled_intraday:
                verdict_code = "INTRADAY_PENDING_CSV"
                verdict_badge_cn = "🕒 今日盘中·待日结导表"
                verdict_style = "tag"
                if paid_cnt > 0:
                    action_guide_cn = f"今日盘中实时已实付 {paid_cnt} 单（${paid_rev:.2f}），今日尚未日结，待次日 16:00 结算导表后核算当日成本"
                elif dedup_ic > 0:
                    action_guide_cn = f"今日盘中实时已有 {clean_visits_out or 0} 人进站、{dedup_ic} 人结账，今日尚未日结，不计入缺失报警"
                else:
                    action_guide_cn = f"今日盘中实时已有 {clean_visits_out or 0} 人有效进站，今日尚未日结，待日结导表后核算当日成本"
            else:
                verdict_code = "AWAITING_CSV_SPEND"
                verdict_badge_cn = "⏳ 待传在投户 CSV"
                verdict_style = "warn"
                if paid_cnt > 0:
                    action_guide_cn = f"独立站已实付 {paid_cnt} 单（${paid_rev:.2f}），请上传在投广告户 CSV 后核算真实单均成本"
                elif dedup_ic > 0:
                    action_guide_cn = f"独立站已有 {clean_visits_out or 0} 人进站、{dedup_ic} 人结账，请上传在投户 CSV 核算成本"
                else:
                    action_guide_cn = f"独立站已有 {clean_visits_out or 0} 人有效进站，上传在投户 CSV 后自动计算成本与去留"
        elif attr_mode == "LEGACY_UNBOUND":
            # Phase 4 (`三用 #2` + `三不用 #1`): One-sided positive winner discovery + NEVER auto-blacklist 0-purchase high-CTR legacy ads!
            has_lex_viol = _has_lexicon_violation(reg, sid, f"{cv.get('primary_text') or ''} {cv.get('headline_text') or ''}")
            if paid_cnt >= 2 and realized_cpa is not None and realized_cpa <= b_cpa:
                cohort = "legacy_winner"
                lc_state = "TOP10_ACTIVE"
                verdict_code = "MAIN_SERVING"
                verdict_badge_cn = "🏆 已验证好出单"
                verdict_style = "ok"
                falsified_tag = ""
                action_guide_cn = f"每单成本约 ${realized_cpa:.0f}，点右侧按钮翻拍新图"
            elif paid_cnt == 0:
                if impr >= 500 and ctr_pct < min_stage1_ctr:
                    cohort = "legacy_unbound"
                    lc_state = "LEGACY_FRONTEND_FAILED"
                    verdict_code = "LEGACY_LOW_CTR_FAILED"
                    falsified_tag = f"点击率偏低 ({ctr_pct:.1f}%)"
                    verdict_badge_cn = f"📉 点广告的人少 ({ctr_pct:.1f}%)"
                    verdict_style = "muted"
                    action_guide_cn = "图片吸引力不够，不建议照搬"
                elif ctr_pct >= min_stage1_ctr and not has_lex_viol:
                    cohort = "legacy_unbound"
                    lc_state = "LEGACY_UNVERIFIED_POTENTIAL"
                    verdict_code = "LEGACY_UNVERIFIED_POTENTIAL"
                    falsified_tag = ""
                    verdict_badge_cn = "🧪 高点击潜力老图"
                    verdict_style = "tag"
                    verdict_sub_tag = f"点击率 {ctr_pct:.1f}% · 可小预算重测"
                    action_guide_cn = "以前点击率不错，可以换新图领链接小预算重测"
                else:
                    cohort = "legacy_unbound"
                    lc_state = "LEGACY_UNVERIFIED"
                    verdict_code = "LEGACY_UNVERIFIED"
                    falsified_tag = ""
                    verdict_badge_cn = "📦 以前的老广告"
                    verdict_style = "muted"
                    action_guide_cn = "旧记录留底参考，不用操作"
            else:
                cohort = "legacy_unbound"
                lc_state = "LEGACY_UNVERIFIED"
                verdict_code = "LEGACY_UNVERIFIED"
                falsified_tag = ""
                verdict_badge_cn = f"📦 以前的老广告 ({paid_cnt}单)"
                verdict_style = "muted"
                action_guide_cn = "旧记录留底参考，不用操作"
        elif cohort == "legacy_winner" or lc_state == "TOP10_ACTIVE":
            if is_pure_messaging:
                over_breakeven = spend >= 25.0 and (msg_cpr_usd is None or msg_cpr_usd > 15.0 * 1.25)
            else:
                over_breakeven = spend >= s2_spend and (
                    (paid_cnt > 0 and realized_cpa is not None and realized_cpa > b_cpa)
                    or (paid_cnt == 0 and (cpqi_usd is None or cpqi_usd > eff_cpqi_target * 1.25))
                )
            if over_breakeven:
                verdict_code = "COST_OVER_CAP_TRIM"
                cost_txt = (
                    f"单次咨询 ${msg_cpr_usd:.2f} 偏贵"
                    if (is_pure_messaging and msg_cpr_usd is not None)
                    else (
                        f"每单 ${realized_cpa:.2f} 超预警线"
                        if (paid_cnt > 0 and realized_cpa is not None)
                        else "成本偏贵"
                    )
                )
                verdict_badge_cn = f"⚠️ 成本偏贵 ({cost_txt})"
                verdict_style = "warn"
                action_guide_cn = "别加预算，建议先降预算或换新图"
            else:
                verdict_code = "MAIN_SERVING"
                verdict_badge_cn = "💬 私信稳跑中" if is_pure_messaging else ("🚀 主力稳跑中" if lc_state == "TOP10_ACTIVE" else "🏆 已验证好出单")
                verdict_style = "ok"
                action_guide_cn = "私信成本健康，保持单独继续跑" if is_pure_messaging else "每单成本健康，保持预算稳跑"
        elif cohort == "legacy_falsified" or lc_state == "BLACKLISTED":
            verdict_code = "FALSIFIED_STOP"
            falsified_tag = falsified_tag or ("几乎没人点" if ctr_pct < low_ctr_fuse_pct else ("不精准散客" if (v_sa and v_sa["has_probe_data"] and b2b_persona < 40) else "测完不出单"))
            verdict_badge_cn = f"🛑 已淘汰 · {falsified_tag}"
            verdict_style = "err"
            action_guide_cn = "已避坑，别再用类似画面重投"
        elif cohort == "legacy_unverified":
            verdict_code = "LEGACY_UNVERIFIED"
            verdict_badge_cn = "📦 以前的老广告"
            verdict_style = "muted"
            action_guide_cn = "旧记录留底参考，不用操作"
        elif sentinel_link_anomaly:
            verdict_code = "LINK_ANOMALY_HOLD"
            verdict_badge_cn = "⚡ 网页打不开·先别关"
            verdict_style = "warn"
            action_guide_cn = f"真实加载率仅 {effective_load_rate_pct:.0f}%，先找技术排查网页速度"
        elif soft_throttle_risk:
            verdict_code = "EARLY_LOW_CTR_FUSE"
            verdict_badge_cn = "🟠 疑似擦边软降权·建议换图"
            verdict_style = "warn"
            falsified_tag = "疑似擦边软降权"
            action_guide_cn = (
                f"千展 ${cpm:.1f} 已飙至同国基准 ${bench_cpm:.1f} 的 {cpm / max(1.0, bench_cpm):.1f} 倍且点击率仅 {ctr_pct:.2f}%（<0.7%），"
                "已豁免 48h 保护，建议立即更换合规门面图"
            )
        elif early_low_ctr:
            verdict_code = "EARLY_LOW_CTR_FUSE"
            verdict_badge_cn = "🛑 几乎没人点·关停"
            verdict_style = "err"
            falsified_tag = "几乎没人点"
            action_guide_cn = f"点击率仅 {ctr_pct:.1f}%，建议直接关掉换新图"
        elif is_pure_messaging:
            if hours_elapsed < 48.0 and (spend < 25.0 or msg_conv_cnt > 0):
                verdict_code = "PROTECTED_48H"
                verdict_badge_cn = f"🛡️ 刚上新·先别动 ({int(hours_elapsed)}h)"
                verdict_style = "tag"
                verdict_sub_tag = "⏳ 跑满 2 天再看"
                action_guide_cn = "刚上新未满 48 小时，先稳住观察别急着调预算"
            elif (hours_elapsed >= 72.0 or (hours_elapsed >= 48.0 and spend >= 25.0 and msg_conv_cnt >= 2)) and msg_cpr_beaten:
                verdict_code = "CHAMPION_PROMOTE"
                verdict_badge_cn = f"🏆 咨询达标 (${msg_cpr_usd:.0f}/人)"
                verdict_style = "ok"
                action_guide_cn = "咨询成本划算，保持单独广告继续跑"
            elif hours_elapsed >= 72.0 and spend >= 20.0 and not msg_cpr_beaten:
                if msg_conv_cnt >= 1:
                    verdict_code = "COST_OVER_CAP_TRIM"
                    verdict_badge_cn = f"⚠️ 咨询偏贵 (${msg_cpr_usd:.0f}/人)"
                    verdict_style = "warn"
                    action_guide_cn = "别加预算，先降预算或换新图"
                else:
                    verdict_code = "FALSIFIED_STOP"
                    falsified_tag = "没人发消息"
                    verdict_badge_cn = "🛑 没人咨询·建议关停"
                    verdict_style = "err"
                    action_guide_cn = f"已花 ${spend:.0f} 还没人问，建议关掉"
            elif spend >= 25.0 and msg_conv_cnt == 0:
                verdict_code = "FALSIFIED_STOP"
                falsified_tag = "没人发消息"
                verdict_badge_cn = "🛑 没人咨询·建议关停"
                verdict_style = "err"
                action_guide_cn = f"已花 ${spend:.0f} 还没人问，建议关掉"
            else:
                verdict_code = "SETTLING_72H"
                verdict_badge_cn = "⏳ 跑满 2 天·再观察 1 天"
                verdict_style = "tag"
                action_guide_cn = "等客户延迟回传后再决定去留"
        elif whale_roas_green_shield and (realized_cpa is not None and realized_cpa > b_cpa):
            verdict_code = "CHAMPION_PROMOTE"
            verdict_badge_cn = "🟢 大单盈利主力·绿灯保护"
            verdict_style = "ok"
            verdict_sub_tag = f"均单 ${avg_aov_cr:.0f} · 账面ROAS {book_roas:.2f}x"
            action_guide_cn = (
                f"首单实收均单 ${avg_aov_cr:.0f} 且账面 ROAS {book_roas:.2f}x 跑赢保护线 {whale_roas_threshold:.2f}x，"
                "属多盒大单主力，禁止因表层单均成本误砍！"
            )
        elif profitable_paid:
            verdict_code = "CHAMPION_PROMOTE"
            verdict_badge_cn = "🟢 大单盈利主力·可加预算" if whale_roas_green_shield else "🏆 跑出来了·可加预算"
            verdict_style = "ok"
            action_guide_cn = "已出盈利实付单且成本达标，可升为主力广告或翻拍新图"
        elif hours_elapsed < 48.0 and (spend < 50.0 or intent_cnt > 0 or has_vip_signal):
            verdict_code = "PROTECTED_48H"
            hrs_int = int(hours_elapsed)
            verdict_badge_cn = f"🛡️ 刚上新·先别动 ({hrs_int}h)"
            verdict_style = "tag"
            if paid_cnt >= 1:
                cpa_str = f"${realized_cpa:.2f}" if realized_cpa is not None else "待核算"
                verdict_sub_tag = f"🟢 已实付 {paid_cnt} 单（单均 {cpa_str}）·满 48h 再定去留"
                action_guide_cn = f"刚跑 {hrs_int}h（未满 48h 保护期），已实付 {paid_cnt} 单（单均 {cpa_str} 略超预警线 ${b_cpa:.2f}），满 2 天前先别乱动预算"
            elif intent_cnt >= 1 and cpqi_beaten:
                verdict_sub_tag = f"🟢 已有 {intent_cnt} 次结账/询盘意向·满 48h 再定去留"
                action_guide_cn = f"刚跑 {hrs_int}h（未满 48h 保护期），已有结账/询盘信号但暂未出单，先别乱动预算"
            elif b2b_persona >= 65.0 and v_sa and v_sa["has_probe_data"]:
                verdict_sub_tag = "🟢 访客质量好·放心跑满 2 天"
                action_guide_cn = "进站访客质量不错，跑满 2 天前别动预算"
            elif b2b_persona < 40.0 and ctr_pct > 2.5 and v_sa and v_sa["has_probe_data"]:
                verdict_sub_tag = "🟡 散客偏多·满2天不出单就关"
                action_guide_cn = "点的人多但不精准，跑满 2 天没结账就关"
            else:
                verdict_sub_tag = "⏳ 刚跑不久，满 2 天再判断"
                action_guide_cn = "刚上新不久，跑满 2 天前先别动预算"
        elif (
            hours_elapsed >= 48.0
            and (hours_elapsed >= 72.0 or (spend >= s2_spend and intent_cnt >= 2))
            and cpqi_beaten
            and (
                (paid_cnt >= 1 and (realized_cpa is None or realized_cpa <= b_cpa))
                or (paid_cnt == 0 and (qual_wa >= 1 or has_vip_signal))
            )
        ):
            verdict_code = "CHAMPION_PROMOTE"
            verdict_badge_cn = "🏆 跑出来了·可加预算"
            verdict_style = "ok"
            action_guide_cn = "跑满保护期且转化成本达标，可升为主力广告或翻拍新图"
        elif (
            hours_elapsed >= 48.0
            and paid_cnt >= 1
            and realized_cpa is not None
            and realized_cpa > b_cpa
            and not profitable_paid
        ):
            verdict_code = "COST_OVER_CAP_TRIM"
            verdict_badge_cn = f"⚠️ 成本偏贵 (每单 ${realized_cpa:.2f} 超预警线)"
            verdict_style = "warn"
            action_guide_cn = f"已出 {paid_cnt} 单但单均 ${realized_cpa:.2f} 超预警线 ${b_cpa:.2f}，先别加预算，建议控本观察或换新图优化"
        elif hours_elapsed >= 72.0 and spend >= s2_spend and not cpqi_beaten and not profitable_paid:
            if paid_cnt >= 1 or (has_vip_signal and hours_elapsed < 120.0):
                verdict_code = "COST_OVER_CAP_TRIM"
                cost_txt = (
                    f"每单 ${realized_cpa:.2f} 超预警线"
                    if (paid_cnt > 0 and realized_cpa is not None)
                    else "大客询价待成交"
                )
                verdict_badge_cn = f"⚠️ 成本偏贵 ({cost_txt})"
                verdict_style = "warn"
                action_guide_cn = "先别加预算，建议下调预算或换新图"
            else:
                verdict_code = "FALSIFIED_STOP"
                falsified_tag = (
                    "询盘超期未付款"
                    if has_vip_signal
                    else ("不精准散客" if (v_sa and v_sa["has_probe_data"] and b2b_persona < 40.0) else "测完不出单")
                )
                verdict_badge_cn = f"🛑 不出单·建议关停 ({falsified_tag})"
                verdict_style = "err"
                action_guide_cn = f"已花 ${spend:.2f} 没出单，建议关掉省预算"
        elif (
            (
                (hours_elapsed >= 72.0 or spend >= 55.0 or (spend >= 50.0 and intent_cnt == 0))
                and not cpqi_beaten
            )
            or (hours_elapsed >= 72.0 and spend >= cpa_ladder["tier3_20x_hard_stop_usd"] and qual_wa == 0)
        ) and paid_cnt == 0 and not has_vip_signal:
            verdict_code = "FALSIFIED_STOP"
            falsified_tag = "不精准散客" if (v_sa and v_sa["has_probe_data"] and b2b_persona < 40.0) else "测完不出单"
            verdict_badge_cn = f"🛑 不出单·建议关停 ({falsified_tag})"
            verdict_style = "err"
            action_guide_cn = f"已花 ${spend:.2f} 没出单，建议关掉省预算"
        else:
            verdict_code = "SETTLING_72H"
            if cpqi_beaten and paid_cnt == 0 and qual_wa == 0 and dedup_ic > 0:
                verdict_badge_cn = "⏳ 有进结账·待出单验证"
                verdict_style = "tag"
                action_guide_cn = f"站端已有 {dedup_ic} 人进结账页（单次意向 ${cpqi_usd:.2f}），但暂未付款出单，继续观察别急着升主力"
            else:
                verdict_badge_cn = "⏳ 跑满 2 天·再观察 1 天"
                verdict_style = "tag"
                action_guide_cn = "等客户延迟付款回传后再决定去留"

        # P3-2: Protect High-Value Precision (`CPM >= 2.2x bench` + `CTR >= 1.8%`) from premature kill
        if high_value_precision and verdict_code not in ("CHAMPION_PROMOTE", "MAIN_SERVING"):
            if verdict_code == "FALSIFIED_STOP" and (hours_elapsed < 72.0 or intent_cnt >= 1):
                verdict_code = "SETTLING_72H"
                verdict_badge_cn = "🟢 高净值精准竞价·重点保护"
                verdict_style = "ok"
                falsified_tag = ""
                action_guide_cn = f"高千展但点击率高达 {ctr_pct:.2f}%，属精准高净值人群正常竞价，严禁早砍，留观至满 72h！"
            verdict_sub_tag = f"🟢 高净值精准竞价（千展 ${cpm:.0f} · 点击率 {ctr_pct:.2f}%）"

        # P3-3: Site-Level / Fleet Payment Gateway Outage Shield: NEVER tell buyer to kill creatives with `IC >= 2` on a gateway-broken site!
        if site_gw_shield_active and dedup_ic >= 2 and paid_cnt == 0 and verdict_code in ("FALSIFIED_STOP", "COST_OVER_CAP_TRIM", "SETTLING_72H"):
            verdict_code = "GATEWAY_HOLD_PROTECT"
            verdict_badge_cn = "🛡️ 收银台通道异常保护·严禁砍图"
            verdict_style = "warn"
            falsified_tag = ""
            gw_note = str(site_gw_info.get("note") or gateway_shield.get("note") or "本站收银台通道异常")
            verdict_sub_tag = f"已有 {dedup_ic} 次发起结账 · 优先排障通道"
            action_guide_cn = f"保留观察并优先排障通道：{gw_note}（本计划已有 {dedup_ic} 次发起结账，严禁催投手砍图！）"

        # Two-stage Cashier & Card-Step Bottleneck Shield: NEVER blacklist a creative with high cashier/payment-info drop-off below 2.0x Target CPA!
        if cashier_diagnosis:
            verdict_sub_tag = cashier_diagnosis["label_cn"]
            if (
                cashier_diagnosis["code"] in ("CASHIER_TO_PAID_DROP", "PAYMENT_INFO_TO_PURCHASE_DROP")
                and verdict_code == "FALSIFIED_STOP"
                and (
                    cashier_diagnosis["code"] == "CASHIER_TO_PAID_DROP"
                    or spend < cpa_ladder["tier3_20x_hard_stop_usd"]
                )
            ):
                verdict_code = "GATEWAY_HOLD_PROTECT"
                verdict_badge_cn = (
                    "🛡️ 收银台异常保护·严禁误杀"
                    if cashier_diagnosis["code"] == "CASHIER_TO_PAID_DROP"
                    else "🛡️ 高填卡末端受阻·留观禁误杀"
                )
                verdict_style = "warn"
                falsified_tag = ""
                action_guide_cn = cashier_diagnosis["label_cn"]
            elif cashier_diagnosis["label_cn"] not in action_guide_cn:
                action_guide_cn = f"{action_guide_cn}；{cashier_diagnosis['label_cn']}"

        # Whale ROAS Green Shield final lock: NEVER allow whale-shielded winner into FALSIFIED_STOP or COST_OVER_CAP_TRIM!
        if whale_roas_green_shield and verdict_code in ("FALSIFIED_STOP", "COST_OVER_CAP_TRIM"):
            verdict_code = "MAIN_SERVING" if lc_state == "TOP10_ACTIVE" else "CHAMPION_PROMOTE"
            verdict_badge_cn = "🟢 大单盈利主力·绿灯保护"
            verdict_style = "ok"
            falsified_tag = ""
            action_guide_cn = f"实付均单 ${avg_aov_cr:.0f}（账面 ROAS {book_roas:.2f}x >= {whale_roas_threshold:.2f}x），大单绿灯保护严禁误砍！"

        cbo_cannibal_alert = cbo_cannibal_by_cr.get(cr_id)
        if cbo_cannibal_alert and verdict_code in ("MAIN_SERVING", "COST_OVER_CAP_TRIM", "SETTLING_72H"):
            verdict_sub_tag = f"🔥 CBO疲劳抢量 ({cbo_cannibal_alert['spend_share_pct']}%预算 · 频次{cbo_cannibal_alert['frequency']})"
            if "CBO 疲劳虹吸预警" not in action_guide_cn:
                action_guide_cn = f"{cbo_cannibal_alert['action_cn']}；{action_guide_cn}"

        # Auto-Stopped Detection: if ALL ads for this standard_abo creative are PAUSED in latest CSV
        # OR absent on their ad account's newer DAILY_CANONICAL day (0 spend), retire from active race!
        deliv_info = cr_delivery_state.get(cr_id) or {"delivery_status": "ACTIVE", "is_auto_stopped": False, "stopped_reason_cn": ""}
        latest_deliv_st = str(deliv_info.get("delivery_status") or "ACTIVE")
        is_auto_stopped = bool(
            deliv_info.get("is_auto_stopped")
            and cohort == "standard_abo"
            and lc_state not in ("BLACKLISTED", "TOP10_ACTIVE", "LEGACY_ARCHIVED")
        )
        stopped_reason_cn = str(deliv_info.get("stopped_reason_cn") or "") if is_auto_stopped else ""
        if is_auto_stopped:
            verdict_code = "ALREADY_STOPPED"
            verdict_badge_cn = "⏹️ 已关停·留底复盘"
            verdict_style = "muted"
            verdict_sub_tag = stopped_reason_cn
            falsified_tag = ""
            action_guide_cn = f"该计划已在 Meta 后台关停（累计花费 ${spend:.2f}，实付 {paid_cnt} 单），仅作复盘留底，无需再操作"

        # Strict `can_remix` & `can_promote` & `can_blacklist` button permissions (Section 1.5 + Phase 4!)
        can_promote = verdict_code == "CHAMPION_PROMOTE" and cr_is_operable and not is_auto_stopped
        can_blacklist = (
            attr_mode == "BOUND_VERIFIED"
            and verdict_code in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE")
            and lc_state != "BLACKLISTED"
            and cohort == "standard_abo"
            and not is_auto_stopped
            and not whale_roas_green_shield
            and not (site_gw_shield_active and dedup_ic >= 2 and paid_cnt == 0)
            and not (cashier_diagnosis and cashier_diagnosis["code"] in ("CASHIER_TO_PAID_DROP", "PAYMENT_INFO_TO_PURCHASE_DROP") and spend < cpa_ladder["tier3_20x_hard_stop_usd"])
        )
        can_retest_with_probe = verdict_code == "LEGACY_UNVERIFIED_POTENTIAL"
        is_positive_seed = bool(verdict_code in ("CHAMPION_PROMOTE", "MAIN_SERVING") or cohort == "legacy_winner")
        seed_type = (
            "LEGACY_PROVEN_SEED"
            if (attr_mode == "LEGACY_UNBOUND" and cohort == "legacy_winner")
            else ("BOUND_PROVEN_SEED" if is_positive_seed else None)
        )
        can_remix = (verdict_code in ("CHAMPION_PROMOTE", "MAIN_SERVING", "LEGACY_UNVERIFIED_POTENTIAL") or cohort == "legacy_winner") and (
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
        visit_txt_ev = "未绑探针（老站基线）" if clean_visit_rate_pct is None else f"{clean_visit_rate_pct}%"
        evidence = make_evidence_trace(
            summary_reason_cn=(
                f"{cr_id}（归因：{attr_mode} · 分仓：{cohort}）站内赛马分 {score_personal} 分 · 跨站增益 {lift_i}x（总榜分 {score_global}）："
                f"目标国花费 ${spend:.2f}，合格高意向 {intent_cnt} 人（去重结账 {dedup_ic} + 批发WA {qual_wa}，"
                f"CPQI {'—' if cpqi_usd is None else '$'+str(cpqi_usd)} vs 目标线 ${eff_cpqi_target:g}），"
                f"实付 {paid_cnt} 单，洁净进站率 {visit_txt_ev}（外链CTR与进站率正向加分严格=0%）。"
            ),
            formula_breakdown=(
                [
                    {"label": "实付成本与账面ROAS效率 (45%)", "raw_value": f"实付{paid_cnt}单 / 均单${avg_aov_cr:.0f} / 账面ROAS {book_roas:.2f}x", "weight": 0.45, "contribution": paid_vip_pts},
                    {"label": "站内高意向与私域效率 (40%)", "raw_value": f"I={intent_cnt} / CPQI={'—' if cpqi_usd is None else '$'+str(cpqi_usd)}", "weight": 0.40, "contribution": intent_pts},
                    {"label": "15维真实客群纯度 (15%)", "raw_value": persona_badge, "weight": 0.15, "contribution": persona_pts},
                    {"label": "外链CTR与进站率加分 (硬锁0%)", "raw_value": f"CTR {ctr_pct}% · 洁净进站 {visit_txt_ev}（仅作熔断/软风控门禁）", "weight": 0.0, "contribution": 0.0},
                ]
                if score_weight_stage == "PAID_45_40_15"
                else [
                    {"label": "站内高意向与私域效率 (65%)", "raw_value": f"I={intent_cnt} / CPQI={'—' if cpqi_usd is None else '$'+str(cpqi_usd)}", "weight": 0.65, "contribution": intent_pts},
                    {"label": "15维真实客群纯度 (35%)", "raw_value": persona_badge, "weight": 0.35, "contribution": persona_pts},
                    {"label": "外链CTR与进站率加分 (硬锁0%)", "raw_value": f"CTR {ctr_pct}% · 洁净进站 {visit_txt_ev}（仅作熔断/软风控门禁）", "weight": 0.0, "contribution": 0.0},
                ]
            ),
            cited_ads=cited_ads,
            cited_orders=cited_orders,
            cited_visitors=cited_visitors,
            cited_wa_inquiries=cited_wa,
            cited_benchmarks=[
                {"label": f"{cc} 合格高意向生死线 (CPQI_target)", "value": f"${eff_cpqi_target:.2f} / 人"},
                {"label": f"本站动态先验基线 μ_s ({sid})", "value": f"{mu_s:.2f} 意向/$100（等效 CPQI ${s_prior['equiv_baseline_cpqi_usd']}）"},
                {"label": f"{cc} 实付参考预警线", "value": f"${b_cpa:.2f} / 单"},
            ],
            viewer_role=viewer_role,
        )

        # Backward-compatible fields alongside new Dual-Leaderboard fields
        legacy_action_tag = "SCALE_UP" if can_promote or verdict_code == "MAIN_SERVING" else ("STOP_NOW" if verdict_code in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE") else "OBSERVE")

        primary_media_url, fallback_thumb_url = resolve_creative_media_urls(
            cr_id,
            cv.get("file_path"),
            cv.get("thumb_url"),
        )
        owner_fb = site_owner_map.get(sid) or {}
        eff_creator_name = str(cv.get("creator_name") or owner_fb.get("display_name") or "—")
        eff_buyer_code = str(cv.get("buyer_code") or owner_fb.get("buyer_code") or "—")
        card = {
            "global_cr_id": cr_id,
            "store_cr_code": cv.get("store_cr_code"),
            "site_id": sid,
            "site_display_name": cv.get("site_display_name"),
            "buyer_code": eff_buyer_code,
            "creator_name": eff_creator_name,
            "cross_site_dup_warning": cross_site_dup_map.get(cr_id) or "",
            "country_code": cc,
            "ad_objective_kind": ad_objective_kind,
            "cohort_mode": cohort,
            "attribution_mode": attr_mode,
            "site_status": site_st,
            "account_status": acc_st,
            "ad_account_id": sp_info.get("primary_ad_account_id"),
            "is_operable": cr_is_operable,
            "is_positive_seed": is_positive_seed,
            "seed_type": seed_type,
            "reporting_tz": rep_tz,
            "is_legacy_plus8_tz": is_plus8,
            "thumbnail_url": primary_media_url,
            "full_image_url": primary_media_url,
            "thumb_url": fallback_thumb_url,
            "download_url": f"/api/media/creative/{cr_id}?download=1",
            "lp_ver": cv.get("lp_ver") or "",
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
            "score_weight_stage": score_weight_stage,
            "avg_aov_usd": avg_aov_cr,
            "book_roas": book_roas,
            "whale_roas_green_shield": whale_roas_green_shield,
            "traffic_regime": traffic_regime,
            "traffic_regime_badge_cn": traffic_regime_badge_cn,
            "benchmark_cpm_usd": bench_cpm,
            "site_gateway_shield_active": site_gw_shield_active,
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
                "weight_stage": score_weight_stage,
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
            "cpqi_target_usd": eff_cpqi_target,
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
            "hook_rate_pct": hook_rate_pct,
            "post_engagements": post_engagements,
            "adds_to_cart_cnt": max(raw_atc, store_atc),
            "adds_of_payment_info_cnt": max(csv_pay_info, store_cashier),
            "payment_to_purchase_pct": round(paid_cnt * 100.0 / max(csv_pay_info, store_cashier), 1) if max(csv_pay_info, store_cashier) > 0 else None,
            "dynamic_cpa_ladder": cpa_ladder,
            "cbo_fatigue_alert": cbo_cannibal_alert,
            "outbound_clicks": clicks,
            "clean_visits": clean_visits_out,
            "clean_visit_rate_pct": clean_visit_rate_pct,
            "effective_load_rate_pct": effective_load_rate_pct,
            "raw_visit_rate_pct": raw_visit_rate_pct,
            "click_to_visit_pct": clean_visit_rate_pct,
            "lpv_rate_pct": clean_visit_rate_pct,
            "probe_visitors": probe_visitors,
            "probe_atc_rate": probe_atc_rate,
            "probe_ic_rate": probe_ic_rate,
            "click_to_visit_loss_pct": click_to_visit_loss_pct,
            "probe_status_label_cn": probe_status_label_cn,
            # Store `AdBrain_Bridge` Full Funnel & 15-Dim Profiles Truth
            "has_csv_snapshot": has_csv_snap,
            "has_store_bridge_truth": bool(st is not None),
            "store_visitors": int(st["visitors"]) if st else None,
            "store_valid_visitors": int(st["valid_visitors"]) if st else None,
            "store_intent": st["intent"] if st else None,
            "store_view_content": int(st.get("view_content") or 0) if st else None,
            "store_add_to_cart": store_atc if st else None,
            "store_checkout": store_checkout if st else None,
            "store_add_address": int(st.get("add_address") or 0) if st else None,
            "store_add_shipping": int(st.get("add_shipping") or 0) if st else None,
            "store_add_payment_info": int(st.get("add_payment_info") or 0) if st else None,
            "store_cashier": store_cashier if st else None,
            "store_orders": store_orders_bridge if st else None,
            "store_events": st.get("events") if st else None,
            "store_sales_usd": round(store_sales_bridge, 2) if st else None,
            "cashier_rate_pct": cashier_rate_pct,
            "cashier_diagnosis": cashier_diagnosis,
            "store_profiles_15d": st["profiles_15d"] if st else None,
            "persona_bridge_breakdown": st_persona_detail,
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
            "gross_roi": round(paid_rev / spend, 2) if spend > 0 else None,
            **(
                {
                    "paid_profit_usd": paid_profit,
                    "pre_ad_acct_margin_usd": pre_ad_acct_margin,
                    "pre_ad_cash_margin_usd": pre_ad_cash_margin,
                    "real_ad_outlay_usd": real_ad_outlay,
                    "cash_poas_ratio": cash_poas_ratio,
                    "net_poas": net_poas,
                }
                if str(viewer_role or "").upper() == "ADMIN"
                else {}
            ),
            "realized_cps_usd": realized_cps,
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
            "can_retest_with_probe": can_retest_with_probe,
            "can_remix": can_remix,
            # Legacy compatibility fields
            "lifecycle_state": lc_state,
            "lifecycle_label_cn": verdict_badge_cn,
            "action_tag": legacy_action_tag,
            "action_label_cn": verdict_badge_cn,
            "command_banner": action_guide_cn,
            "delivery_status": latest_deliv_st,
            "is_delivery_stopped": is_auto_stopped,
            "stopped_reason_cn": stopped_reason_cn,
            "latest_date_pt": sp_info.get("latest_date_pt"),
            "evidence_trace": evidence,
        }
        all_evaluated.append(card)

        # ---- Strict Routing (Zero Broken Legacy Corpses or Stopped Ads in Active Race!) ----
        if cohort == "legacy_winner" or lc_state == "TOP10_ACTIVE":
            tab3_winners.append(card)
        elif verdict_code == "LEGACY_UNVERIFIED_POTENTIAL":
            legacy_potential_creatives.append(card)
            tab4_unverified_creatives.append(card)
        elif attr_mode == "LEGACY_UNBOUND" or cohort in ("legacy_unverified", "legacy_unbound"):
            tab4_unverified_creatives.append(card)
        elif cohort == "legacy_falsified" or lc_state == "BLACKLISTED" or verdict_code == "ALREADY_STOPPED":
            tab4_falsified.append(card)
        else:
            # `standard_abo`: EVERY link-issued active creative enters `tab1_personal` immediately (even $0 / 0-visit),
            # while `pending_launch_creatives` still tracks $0/0-traffic items so live ABO slot counters stay accurate.
            if lc_state == "RETIRED" and verdict_code in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE"):
                tab4_falsified.append(card)
            else:
                if verdict_code == "PENDING_LAUNCH":
                    pending_launch_creatives.append(card)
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

    # Sort Tab 1 strictly by real business output first (Paid Orders -> Paid Revenue -> Cashier/Checkout Intent -> Funnel Activity -> Spend),
    # never letting a $0.12 zero-order CSV row outrank a creative that already generated real paid orders on the storefront!
    def _hr_has_signal(item: dict[str, Any]) -> bool:
        return bool(
            int(item.get("paid_orders_cnt") or 0) > 0
            or float(item.get("paid_revenue_usd") or 0.0) > 0.0
            or int(item.get("qualified_intent_cnt") or 0) > 0
            or int(item.get("store_cashier") or 0) > 0
            or int(item.get("store_checkout") or 0) > 0
            or int(item.get("store_add_to_cart") or 0) > 0
            or int(item.get("store_valid_visitors") or 0) > 0
            or float(item.get("spend_usd") or 0.0) > 0.0
        )

    tab1_personal.sort(
        key=lambda x: (
            0
            if int(x.get("paid_orders_cnt") or 0) > 0
            else (1 if _hr_has_signal(x) else (2 if x.get("has_csv_snapshot") else 3)),
            -int(x.get("paid_orders_cnt") or 0),
            -float(x.get("paid_revenue_usd") or 0.0),
            -int(x.get("store_cashier") or 0),
            -int(x.get("qualified_intent_cnt") or 0),
            -int(x.get("store_add_to_cart") or 0),
            -int(x.get("store_valid_visitors") or 0),
            -float(x.get("score_personal") or 0.0),
            -float(x.get("spend_usd") or 0.0),
        )
    )
    tab2_candidates.sort(key=lambda x: (-x["score_global"], -x["lift_vs_site"], -x["paid_orders_cnt"]))
    # Best-of-Family deduplication on Cross-Site Top 10: 1 slot per `concept_id` showing strongest representative + validated site count
    seen_families: dict[str, dict[str, Any]] = {}
    family_sites: dict[str, set[str]] = {}
    family_orders: dict[str, int] = {}
    for cand in tab2_candidates:
        fam_key = str((cand.get("l1") or {}).get("concept_id") or cand["global_cr_id"])
        family_sites.setdefault(fam_key, set()).add(cand["site_id"])
        family_orders[fam_key] = family_orders.get(fam_key, 0) + int(cand.get("paid_orders_cnt") or 0)
        if fam_key not in seen_families:
            seen_families[fam_key] = cand
    tab2_top10: list[dict[str, Any]] = []
    for fam_key, best_cand in list(seen_families.items())[:10]:
        best_cand["family_validated_sites_cnt"] = len(family_sites.get(fam_key, {best_cand["site_id"]}))
        best_cand["family_total_orders_cnt"] = family_orders.get(fam_key, int(best_cand.get("paid_orders_cnt") or 0))
        tab2_top10.append(best_cand)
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
        "SELECT concept_id, site_id FROM creatives_vault WHERE cohort_mode = 'standard_abo' AND lifecycle_state NOT IN ('DRAFT','HARD_BLOCKED','ARCHIVED_DUP','LEGACY_ARCHIVED') AND concept_id IS NOT NULL"
    ).fetchall():
        concept_sites_map.setdefault(r_orth["concept_id"], set()).add(r_orth["site_id"])

    std_abo_all = [x for x in all_evaluated if x["cohort_mode"] == "standard_abo"]
    orth_hits = sum(1 for x in std_abo_all if len(concept_sites_map.get(x["l1"]["concept_id"], set())) >= min_orth_sites)
    orth_pct = round((orth_hits * 100.0 / len(std_abo_all)), 1) if std_abo_all else 0.0

    # Top 4 Command Summary Metrics
    active_sites_in_scope = [s for s in active_sites_all if (site_ids is None or s["site_id"] in site_ids)]
    max_safe_abo_slots = max(3, len(active_sites_in_scope) * 3)
    in_race_cnt = sum(1 for x in tab1_personal if x["verdict_code"] != "PENDING_LAUNCH")
    pending_launch_cnt = len(pending_launch_creatives)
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
            "pending_launch_count": pending_launch_cnt,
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

    # Phase 4.B.2 (`三不用 #2`): Funnel averages strictly ignore `NULL` probe metrics from `LEGACY_UNBOUND` rows!
    probe_visit_rates = [float(x["clean_visit_rate_pct"]) for x in all_evaluated if x.get("clean_visit_rate_pct") is not None and x.get("outbound_clicks", 0) > 0]
    probe_loss_rates = [float(x["click_to_visit_loss_pct"]) for x in all_evaluated if x.get("click_to_visit_loss_pct") is not None]
    probe_atc_rates = [float(x["probe_atc_rate"]) for x in all_evaluated if x.get("probe_atc_rate") is not None]
    probe_ic_rates = [float(x["probe_ic_rate"]) for x in all_evaluated if x.get("probe_ic_rate") is not None]
    probe_funnel_averages = {
        "bound_sample_count": len(probe_visit_rates),
        "excluded_legacy_null_count": sum(1 for x in all_evaluated if x.get("probe_visitors") is None),
        "avg_clean_visit_rate_pct": round(sum(probe_visit_rates) / len(probe_visit_rates), 1) if probe_visit_rates else None,
        "avg_click_to_visit_loss_pct": round(sum(probe_loss_rates) / len(probe_loss_rates), 1) if probe_loss_rates else None,
        "avg_probe_atc_rate_pct": round(sum(probe_atc_rates) / len(probe_atc_rates), 1) if probe_atc_rates else None,
        "avg_probe_ic_rate_pct": round(sum(probe_ic_rates) / len(probe_ic_rates), 1) if probe_ic_rates else None,
    }
    country_watermarks = compute_country_market_watermarks(reg, site_ids)
    bridge_alerts = load_site_bridge_alerts(reg.con, site_ids)
    cashier_bottleneck_alerts = [
        {
            "global_cr_id": x["global_cr_id"],
            "store_cr_code": x.get("store_cr_code"),
            "site_id": x["site_id"],
            **x["cashier_diagnosis"],
        }
        for x in all_evaluated
        if x.get("cashier_diagnosis")
        and x.get("verdict_code") != "ALREADY_STOPPED"
        and x.get("lifecycle_state") != "BLACKLISTED"
    ]

    # Attach canonical 4-stage funnel fault locator to every evaluated creative & build joint Meta x Store summary
    from .upload_diagnoser import classify_4stage_fault

    fault_dist: dict[str, int] = {}
    for x in all_evaluated:
        p_bd = x.get("persona_bridge_breakdown") if isinstance(x.get("persona_bridge_breakdown"), dict) else {}
        flag_v = x.get("office_flagship_pct") if x.get("office_flagship_pct") is not None else p_bd.get("flagship_pct")
        f4 = classify_4stage_fault(
            spend_usd=float(x.get("spend_usd") or 0.0),
            impressions=int(x.get("impressions") or 0),
            link_clicks=int(x.get("outbound_clicks") or 0),
            ctr_pct=float(x.get("ctr_pct") or 0.0),
            clean_visit_rate_pct=x.get("clean_visit_rate_pct"),
            flagship_pct=flag_v,
            b2b_score=x.get("b2b_persona_score"),
            checkouts=max(int(x.get("dedup_ic_cnt") or 0), int(x.get("store_checkout") or 0)),
            cashier_entries=max(int(x.get("adds_of_payment_info_cnt") or 0), int(x.get("store_cashier") or 0)),
            paid_orders=max(int(x.get("paid_orders_cnt") or 0), int(x.get("store_orders") or 0)),
            stage1_spend_usd=22.0,
            breakeven_cpa_usd=float(x.get("breakeven_cpa_usd") or 100.0),
        )
        x["fault_stage_code"] = f4["fault_stage_code"]
        x["fault_stage_cn"] = f4["fault_stage_cn"]
        x["fault_stage_detail_cn"] = f4["fault_stage_detail_cn"]
        if x.get("cohort_mode") != "legacy_unverified":
            fault_dist[f4["fault_stage_code"]] = fault_dist.get(f4["fault_stage_code"], 0) + 1

    joint_vis = build_cited_visitors(reg.con, site_ids=site_ids, start_date_pt=start_date_pt, end_date_pt=end_date_pt)
    if joint_vis["total_n"] == 0 and (start_date_pt or end_date_pt):
        joint_vis = build_cited_visitors(reg.con, site_ids=site_ids)
    ord_scope_sql = f"AND site_id IN ({','.join('?' * len(site_ids))})" if site_ids else ""
    ord_scope_params = list(site_ids) if site_ids else []
    ord_agg = reg.con.execute(
        f"""
        SELECT COUNT(*) AS tot_ord,
               COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid_ord,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN gross_paid_usd ELSE 0 END), 0) AS paid_rev
        FROM unified_orders
        WHERE is_internal_test = 0 {ord_scope_sql}
        """,
        ord_scope_params,
    ).fetchone()
    fb_agg = reg.con.execute(
        f"""
        SELECT COALESCE(SUM(spend_usd), 0) AS sp,
               COALESCE(SUM(impressions), 0) AS impr,
               COALESCE(SUM(link_clicks), 0) AS clk,
               COALESCE(SUM(fb_purchases), 0) AS fb_pur
        FROM v_ad_canonical_latest
        WHERE 1=1 {ord_scope_sql}
        """,
        ord_scope_params,
    ).fetchone()
    tot_ord_n = int(ord_agg["tot_ord"] or 0) if ord_agg else 0
    paid_ord_n = int(ord_agg["paid_ord"] or 0) if ord_agg else 0
    fb_pur_n = int(fb_agg["fb_pur"] or 0) if fb_agg else 0
    joint_meta_store_summary = {
        "meta_spend_usd": round(float(fb_agg["sp"] or 0.0), 2) if fb_agg else 0.0,
        "meta_impressions": int(fb_agg["impr"] or 0) if fb_agg else 0,
        "meta_link_clicks": int(fb_agg["clk"] or 0) if fb_agg else 0,
        "meta_fb_purchases": fb_pur_n,
        "store_total_orders": tot_ord_n,
        "store_paid_orders": paid_ord_n,
        "store_unpaid_checkouts": max(0, tot_ord_n - paid_ord_n),
        "store_paid_revenue_usd": round(float(ord_agg["paid_rev"] or 0.0), 2) if ord_agg else 0.0,
        "cashier_pay_rate_pct": round(paid_ord_n * 100.0 / tot_ord_n, 1) if tot_ord_n > 0 else None,
        "capi_gap_orders": paid_ord_n - fb_pur_n,
        "visitors_tiered": joint_vis,
        "fault_stage_distribution": fault_dist,
    }

    team_winners_ref: list[dict[str, Any]] = []
    if _include_team_ref and viewer_role != "ADMIN":
        team_winners_ref = build_team_winner_ref_pool(
            reg,
            exclude_site_ids=list(site_ids) if site_ids else [],
            country_filter=country_filter,
        )

    return {
        "ok": True,
        "cpqi_target_usd": cpqi_target,
        "gateway_outage_shield": gateway_shield,
        "bridge_alerts": bridge_alerts,
        "cashier_bottleneck_alerts": cashier_bottleneck_alerts,
        "joint_meta_store_summary": joint_meta_store_summary,
        "cbo_fatigue_cannibals": cbo_cannibals,
        "country_market_watermarks": country_watermarks,
        "probe_funnel_averages": probe_funnel_averages,
        "site_priors": {k: v for k, v in all_site_priors.items() if (site_ids is None or k in site_ids)},
        "summary_cards": summary_cards,
        "staging_slots_by_site": staging_by_site,
        "tab1_personal_horse_race": tab1_personal,
        "tab2_global_top10": tab2_top10 if viewer_role == "ADMIN" else [],
        "tab_team_winners_ref": team_winners_ref,
        "tab3_main_and_legacy_winners": tab3_winners,
        "legacy_unverified_potential_creatives": legacy_potential_creatives,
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
        "pending_launch_creatives": pending_launch_creatives,
        "all_verified_items": [x for x in all_evaluated if x["cohort_mode"] != "legacy_unverified"],
        "all_scored_creatives": all_evaluated,
    }


def _is_card_eligible_team_winner_ref(card: dict[str, Any]) -> bool:
    """Strict quality gate for the sanitized cross-site colleague winner reference pool."""
    lc = str(card.get("lifecycle_state") or "").upper()
    if lc in ("DRAFT", "HARD_BLOCKED", "BLACKLISTED", "ARCHIVED_DUP", "LEGACY_ARCHIVED"):
        return False
    vc = str(card.get("verdict_code") or "").upper()
    paid_n = int(card.get("paid_orders_cnt") or 0)
    intent_n = int(card.get("qualified_intent_cnt") or 0)
    cohort = str(card.get("cohort_mode") or "")
    if vc in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE", "ALREADY_STOPPED") and paid_n <= 0:
        return False
    return bool(
        paid_n >= 1
        or vc in ("CHAMPION_PROMOTE", "MAIN_SERVING")
        or cohort == "legacy_winner"
        or (intent_n >= 5 and vc in ("SETTLING_72H", "GATEWAY_HOLD_PROTECT", "PROTECTED_48H"))
    )


def build_team_winner_ref_pool(
    reg: DynamicRegistry,
    *,
    exclude_site_ids: list[str] | None = None,
    country_filter: str | None = None,
) -> list[dict[str, Any]]:
    """Build sanitized colleague winning/high-intent creative reference cards for BUYER remixing.
    Strictly strips colleague spend, revenue, CPA, ROAS, order counts, site domain, ad accounts, tracking URLs, and creator names.
    """
    war_all = build_horse_race_war_room(
        reg,
        site_ids=None,
        viewer_role="ADMIN",
        country_filter=country_filter,
        _include_team_ref=False,
    )
    excl = set(exclude_site_ids or [])
    eligible_pairs: list[tuple[tuple[int, int, int, float], dict[str, Any]]] = []
    for c in (war_all.get("all_scored_creatives") or []):
        sid = str(c.get("site_id") or "")
        if sid in excl:
            continue
        if not _is_card_eligible_team_winner_ref(c):
            continue
        cid = str(c.get("global_cr_id") or "")
        if not cid:
            continue
        cc = str(c.get("country_code") or "US").upper()
        paid_n = int(c.get("paid_orders_cnt") or 0)
        intent_n = int(c.get("qualified_intent_cnt") or 0)
        ctr_v = float(c.get("ctr_pct") or 0.0)
        vc = str(c.get("verdict_code") or "").upper()
        is_paid_proven = bool(paid_n >= 1 or vc in ("CHAMPION_PROMOTE", "MAIN_SERVING") or c.get("cohort_mode") == "legacy_winner")
        store_code = str(c.get("store_cr_code") or cid.split("_")[-1] or cid).strip()
        ref_code = f"REF-{cc}-{store_code}"
        ctr_hint_cn = (
            f"前端点击率 {ctr_v:.2f}%（高吸睛）"
            if ctr_v >= 2.5
            else (f"前端点击率 {ctr_v:.2f}%" if ctr_v > 0 else "实盘验证潜力素材")
        )
        sanitized = {
            "global_cr_id": cid,
            "ref_code": ref_code,
            "country_code": cc,
            "is_team_winner_ref": True,
            "proof_tier": "PAID_PROVEN" if is_paid_proven else "HIGH_INTENT",
            "proof_badge_cn": "🏆 团队出单验证好图" if is_paid_proven else "🔥 团队高意向验证好图",
            "ctr_hint_cn": ctr_hint_cn,
            "hook_tag": c.get("hook_tag") or "",
            "selling_point_tag": c.get("selling_point_tag") or "",
            "format_tag": c.get("format_tag") or "",
            "post_format": c.get("post_format") or "",
            "landing_value": c.get("landing_value") or "",
            "primary_text": c.get("primary_text") or "",
            "headline_text": c.get("headline_text") or "",
            "description_text": c.get("description_text") or "",
            "thumbnail_url": f"/api/media/team-winner/{cid}",
            "full_image_url": f"/api/media/team-winner/{cid}",
            "thumb_url": f"/api/media/team-winner/{cid}",
            "download_url": f"/api/media/team-winner/{cid}?download=1",
            "anti_assoc_note_cn": "⚠️ 仅作改图参考，严禁原图直传！下载后请更换拍摄机位、前景载体或瓶盖/背景配色再上新防关联。",
        }
        eligible_pairs.append(((1 if is_paid_proven else 0, paid_n, intent_n, ctr_v), sanitized))
    eligible_pairs.sort(key=lambda kv: kv[0], reverse=True)
    return [item for _, item in eligible_pairs[:24]]


def is_eligible_team_winner_ref(reg: DynamicRegistry, global_cr_id: str) -> bool:
    """Authoritative check used by `GET /api/media/team-winner/{global_cr_id}` to enforce cross-site RBAC."""
    cid = str(global_cr_id or "").strip()
    if not cid:
        return False
    row = reg.con.execute("SELECT site_id FROM creatives_vault WHERE global_cr_id = ?", (cid,)).fetchone()
    if not row:
        return False
    war_site = build_horse_race_war_room(
        reg,
        site_ids=[str(row["site_id"])],
        viewer_role="ADMIN",
        _include_team_ref=False,
    )
    for c in (war_site.get("all_scored_creatives") or []):
        if str(c.get("global_cr_id") or "") == cid:
            return _is_card_eligible_team_winner_ref(c)
    return False


def _empty_war_room_payload(cpqi_target: float, gateway_shield: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": True,
        "cpqi_target_usd": cpqi_target,
        "gateway_outage_shield": gateway_shield,
        "bridge_alerts": {
            "by_site": {},
            "total_unreg_ads": 0,
            "total_missing_param_ads": 0,
            "total_actionable_unreg_ads": 0,
            "total_actionable_missing_param_ads": 0,
            "total_noise_unreg_ads": 0,
            "untagged_alert_sites": [],
            "unregistered_ads": [],
            "missing_param_ads": [],
            "has_any_alert": False,
            "has_actionable_alert": False,
        },
        "cashier_bottleneck_alerts": [],
        "cbo_fatigue_cannibals": [],
        "country_market_watermarks": {"countries": {}, "by_country_list": [], "us_vs_pr_cannibalization_alert": False, "cannibalization_note_cn": ""},
        "probe_funnel_averages": {
            "bound_sample_count": 0,
            "excluded_legacy_null_count": 0,
            "avg_clean_visit_rate_pct": None,
            "avg_click_to_visit_loss_pct": None,
            "avg_probe_atc_rate_pct": None,
            "avg_probe_ic_rate_pct": None,
        },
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
        "tab_team_winners_ref": [],
        "tab3_main_and_legacy_winners": [],
        "legacy_unverified_potential_creatives": [],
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
    if normalize_attribution_mode(dict(cv).get("attribution_mode")) == "LEGACY_UNBOUND":
        raise ValueError("老站未绑码（LEGACY_UNBOUND）历史数据因私域漏记归因不全，严禁打入转化废片黑名单！")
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


def archive_creative_slot(
    reg: DynamicRegistry,
    global_cr_id: str,
    *,
    reason_cn: str = "停投归档（释放测试槽位）",
) -> dict[str, Any]:
    """Archive an unspent / retired creative out of active testing slots without blacklisting its image fingerprint."""
    cv = reg.con.execute("SELECT * FROM creatives_vault WHERE global_cr_id = ?", (global_cr_id,)).fetchone()
    if not cv:
        raise ValueError(f"未找到素材: {global_cr_id}")
    clean_reason = str(reason_cn or "停投归档（释放测试槽位）").strip()[:60]
    now = utc_now_iso()
    reg.con.execute(
        """
        UPDATE creatives_vault
        SET lifecycle_state = 'LEGACY_ARCHIVED',
            store_remark = COALESCE(NULLIF(?, ''), store_remark)
        WHERE global_cr_id = ?
        """,
        (clean_reason, global_cr_id),
    )
    reg.con.execute("DELETE FROM site_winner_staging_slots WHERE global_cr_id = ?", (global_cr_id,))
    # Persist into `methodology_cutover_json.archived_cr_ids` so future WP bridge syncs never revive it into active slots
    cutover_obj = reg.get_hyperparam("methodology_cutover_json", {})
    if not isinstance(cutover_obj, dict):
        cutover_obj = {}
    arch_list = [str(x).strip() for x in (cutover_obj.get("archived_cr_ids") or []) if str(x).strip()]
    if global_cr_id not in arch_list:
        arch_list.append(global_cr_id)
    cutover_obj["archived_cr_ids"] = arch_list
    reg.set_hyperparam("methodology_cutover_json", cutover_obj)
    reg.con.commit()
    return {
        "ok": True,
        "global_cr_id": global_cr_id,
        "site_id": cv["site_id"],
        "lifecycle_state": "LEGACY_ARCHIVED",
        "archived_at": now,
        "reason_cn": clean_reason,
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
    sentinel_min_pct = reg.get_float("clean_visit_sentinel_min_pct", 50.0)
    be_us = float(dynamic_breakeven_cpa(reg, "US")["breakeven_cpa_usd"])
    be_pr = float(dynamic_breakeven_cpa(reg, "PR")["breakeven_cpa_usd"])

    # 1. Isolate ALL unbound wild snapshots AND non-target-geo (`HK`, etc.) snapshots to `legacy_unverified` (preserving `LEGACY_UNBOUND`)
    reg.con.execute(
        """
        UPDATE ad_insights_snapshots
        SET cohort_mode = 'legacy_unverified'
        WHERE COALESCE(attribution_mode, 'BOUND_VERIFIED') <> 'LEGACY_UNBOUND'
          AND (
              is_unregistered_wild = 1
              OR global_cr_id IS NULL
              OR country_code NOT IN ('US', 'PR')
          )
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

    cutover_obj = reg.get_hyperparam("methodology_cutover_json", {})
    archived_cutover_ids = {
        str(x).strip()
        for x in ((cutover_obj.get("archived_cr_ids") if isinstance(cutover_obj, dict) else None) or [])
        if str(x).strip()
    }

    for r in all_cvs:
        cr_id = r["global_cr_id"]
        if cr_id not in target_set:
            continue
        if str(r["lifecycle_state"] or "").upper() in ("LEGACY_ARCHIVED", "ARCHIVED_DUP") or cr_id in archived_cutover_ids:
            continue
        if normalize_attribution_mode(dict(r).get("attribution_mode")) == "LEGACY_UNBOUND":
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

    from ..ingestors.fb_csv_parser import sync_legacy_unbound_creatives

    sync_legacy_unbound_creatives(reg.con)
    reg.con.commit()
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
    if vcode == "GATEWAY_HOLD_PROTECT":
        return "HOLD_CHECK_TECH", "🛡️ 收银台通道保护观察（严禁砍图·优先排障通道）"
    if vcode in ("PENDING_LAUNCH", "INTRADAY_PENDING_CSV", "AWAITING_CSV_SPEND"):
        return "PROTECTED_OBSERVE", str(card.get("verdict_badge_cn") or "⏳ 待起跑/待导表观察")
    if vcode == "EARLY_LOW_CTR_FUSE":
        return "STOP_NOW", "🛑 24h极低CTR熔断·立即关停"
    if vcode == "FALSIFIED_STOP":
        return "STOP_NOW", "❌ 满窗证伪·立即关停止损"
    if vcode == "COST_OVER_CAP_TRIM":
        return "TRIM_COST", "⚠️ 成本超预警线·严禁加预算（下调预算或换新图）"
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
    if vcode == "ALREADY_STOPPED":
        return "ALREADY_STOPPED_ARCHIVE", "⏹️ 已关停·留底复盘（无需重复操作）"
    if vcode == "LEGACY_UNVERIFIED_POTENTIAL":
        return "RETEST_WITH_PROBE", "🧪 老站高点击潜力图·可绑新站Cxxxx小预算重测"
    if vcode == "LEGACY_LOW_CTR_FAILED":
        return "ISOLATED_LEGACY", "📉 老站前端钩子不及格·仅作基线"
    return "ISOLATED_LEGACY", "📦 历史未确权隔离"


MUTATING_ACTION_CODES: set[str] = {
    "STOP_NOW",
    "TRIM_COST",
    "SCALE_UP",
    "REFRESH_CREATIVE",
    "RECLAIM_CODE",
    "HOLD_CHECK_TECH",
}


def evaluate_running_ads_unified(
    reg: DynamicRegistry,
    *,
    site_ids: list[str] | None = None,
    viewer_role: str = "ADMIN",
    war_room_cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate EVERY creative and EVERY canonical running ad under ONE unified verdict engine
    with Phase 3 Non-Operable Asset Circuit-Breaker & Dead-Account Winner Resurrection routing.
    """
    if site_ids is not None and not site_ids:
        return {
            "war_room": _empty_war_room_payload(35.0, {"active": False}),
            "ads": [],
            "operable_ads": [],
            "dead_account_resurrections": [],
            "creatives_by_id": {},
        }

    war = war_room_cache or build_horse_race_war_room(reg, site_ids=site_ids, viewer_role=viewer_role)
    cpqi_target = float(war.get("cpqi_target_usd") or reg.get_float("cpqi_target_usd", 35.0))
    sentinel_min_pct = reg.get_float("clean_visit_sentinel_min_pct", 50.0)
    link_sentinel_enabled = reg.get_bool("link_anomaly_sentinel_enabled", True)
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
                   ) AS rn,
                   ROW_NUMBER() OVER (
                       PARTITION BY v.ad_account_id, v.country_code
                       ORDER BY COALESCE(v.settlement_date_pt, v.report_end_date) DESC, v.snapshot_id DESC
                   ) AS acct_rn
            FROM v_ad_canonical_latest v
            {where_site}
        ),
        acct_latest AS (
            SELECT s_top.ad_account_id,
                   s_top.country_code,
                   COALESCE(s_top.settlement_date_pt, s_top.report_end_date) AS acct_latest_date_pt,
                   COALESCE(s_top.batch_id, '') AS acct_latest_batch_id,
                   s_top.snapshot_id AS acct_latest_snap_id,
                   (SELECT COUNT(DISTINCT s2.ent_key)
                    FROM scoped s2
                    WHERE s2.ad_account_id = s_top.ad_account_id
                      AND s2.country_code = s_top.country_code
                      AND COALESCE(s2.batch_id, '') = COALESCE(s_top.batch_id, '')) AS acct_latest_batch_ads_cnt
            FROM scoped s_top
            WHERE s_top.acct_rn = 1
        )
        SELECT v.site_id,
               s.site_display_name,
               COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) AS site_status,
               COALESCE(l.account_status, 'ACTIVE') AS account_status,
               COALESCE(u.display_name, '未指派') AS buyer_name,
               COALESCE(u.buyer_code, '—') AS buyer_code,
               v.ad_account_id,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.reporting_tz, 'America/Los_Angeles') END) AS reporting_tz,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') END) AS attribution_mode,
               MAX(CASE WHEN v.rn = 1 THEN COALESCE(v.batch_id, '') END) AS latest_batch_id,
               MAX(CASE WHEN v.rn = 1 THEN v.snapshot_id END) AS latest_snap_id,
               MAX(al.acct_latest_date_pt) AS acct_latest_date_pt,
               MAX(al.acct_latest_batch_id) AS acct_latest_batch_id,
               MAX(al.acct_latest_snap_id) AS acct_latest_snap_id,
               MAX(al.acct_latest_batch_ads_cnt) AS acct_latest_batch_ads_cnt,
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
               SUM(COALESCE(v.adds_to_cart, 0)) AS ad_atc,
               MAX(COALESCE(v.has_lpv_metric, 1)) AS has_lpv_m,
               SUM(v.checkouts_initiated) AS ad_ic,
               SUM(v.fb_purchases) AS ad_pur,
               SUM(COALESCE(v.messaging_conversations, 0)) AS ad_msg
        FROM scoped v
        LEFT JOIN acct_latest al ON al.ad_account_id = v.ad_account_id AND al.country_code = v.country_code
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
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

    INACTIVE_DELIVERY = {
        "PAUSED",
        "INACTIVE",
        "ARCHIVED",
        "DELETED",
        "COMPLETED",
        "OFF",
        "NOT_DELIVERING",
        "ADSET_PAUSED",
        "CAMPAIGN_PAUSED",
        "DISAPPROVED",
        "0",
        "未投放",
        "已暂停",
        "已关闭",
        "已归档",
        "已完成",
        "非活跃",
    }
    eval_be_cache: dict[tuple[str, str], float] = {}
    eval_rule_cache: dict[str, dict[str, Any]] = {}
    evaluated_ads: list[dict[str, Any]] = []
    resurrection_by_key: dict[tuple[str, str], dict[str, Any]] = {}

    for r in ad_rows:
        sid = str(r["site_id"])
        cc = str(r["country_code"] or "US").upper()
        cr_id = str(r["global_cr_id"]) if r["global_cr_id"] else None
        acc_id = str(r["ad_account_id"] or "")
        acc_st = normalize_account_status(r["account_status"])
        acc_st_cn = ACCOUNT_STATUS_LABELS_CN.get(acc_st, acc_st)
        site_st = normalize_site_status(r["site_status"])
        site_st_cn = SITE_STATUS_LABELS_CN.get(site_st, site_st)
        attr_mode = normalize_attribution_mode(r["attribution_mode"])
        is_operable = is_asset_operable(acc_st, site_st)

        deliv_st = str(r["delivery_status"] or "ACTIVE").strip().upper()
        latest_d_pt = str(r["latest_date_pt"] or "")[:10]
        acct_latest_d_pt = str(r["acct_latest_date_pt"] or "")[:10]
        gap_days = 0
        if len(latest_d_pt) == 10 and len(acct_latest_d_pt) == 10 and latest_d_pt < acct_latest_d_pt:
            try:
                gap_days = (datetime.fromisoformat(acct_latest_d_pt) - datetime.fromisoformat(latest_d_pt)).days
            except ValueError:
                gap_days = 0
        newer_batch_supersedes = (
            int(r["acct_latest_snap_id"] or 0) > int(r["latest_snap_id"] or 0)
            and str(r["latest_batch_id"] or "") != str(r["acct_latest_batch_id"] or "")
            and ((gap_days >= 1 and int(r["acct_latest_batch_ads_cnt"] or 0) >= 2) or gap_days >= 4)
        )
        is_already_stopped = (deliv_st in INACTIVE_DELIVERY) or newer_batch_supersedes

        ad_sp = float(r["ad_spend_usd"] or 0.0)
        ad_impr = int(r["ad_impressions"] or 0)
        ad_clk = int(r["ad_clicks"] or 0)
        raw_ad_nm_l = str(r["ad_name"] or "").strip().lower()
        raw_cmp_nm_l = str(r["campaign_name_raw"] or "").strip().lower()
        if ad_sp <= 0.0 and ad_impr == 0 and ad_clk == 0 and (
            raw_ad_nm_l in ("no data available.", "no data available")
            or raw_cmp_nm_l in ("no data available.", "no data available")
        ):
            continue

        is_wild = bool(attr_mode != "LEGACY_UNBOUND" and (int(r["is_wild"] or 0) == 1 or not cr_id))
        ad_lpv = int(r["ad_lpv"] or 0)
        ad_atc = int(r["ad_atc"] or 0)
        ad_ic = int(r["ad_ic"] or 0)
        ad_pur = int(r["ad_pur"] or 0)
        ad_msg = int(r["ad_msg"] or 0)
        ad_obj_kind = str(r["ad_objective_kind"] or "WEBSITE_CONVERSION").upper()
        is_msg_ad = ad_obj_kind == "MESSAGING"
        ad_ctr = round(ad_clk * 100.0 / ad_impr, 2) if ad_impr > 0 else 0.0
        ad_clean_v = min(ad_clk, ad_lpv) if ad_clk > 0 else ad_lpv
        ad_visit_pct: float | None = (
            None
            if ((attr_mode == "LEGACY_UNBOUND" or int(r["has_lpv_m"] or 0) == 0) and ad_lpv == 0)
            else (100.0 if (is_msg_ad and ad_lpv == 0) else (min(100.0, round(ad_clean_v * 100.0 / ad_clk, 1)) if ad_clk > 0 else 100.0))
        )
        rep_tz = str(r["reporting_tz"] or "America/Los_Angeles")
        eff_cc = cc if cc in ("US", "PR") else "US"
        if (sid, eff_cc) not in eval_be_cache:
            eval_be_cache[(sid, eff_cc)] = float(dynamic_breakeven_cpa(reg, eff_cc, sid)["breakeven_cpa_usd"])
        if eff_cc not in eval_rule_cache:
            eval_rule_cache[eff_cc] = reg.get_country_rule(eff_cc)
        b_cpa = eval_be_cache[(sid, eff_cc)]
        min_ctr_rule = float(eval_rule_cache[eff_cc].get("stage1_min_ctr_pct") or 1.5)

        if cr_id and cr_id in creatives_by_id and not is_wild:
            cr = creatives_by_id[cr_id]
            verdict_code = str(cr["verdict_code"])
            verdict_badge_cn = str(cr["verdict_badge_cn"])
            action_code = str(cr["unified_action_code"])
            action_label_cn = str(cr["unified_action_label_cn"])
            reason_cn = str(cr["action_guide_cn"])
            cpqi_usd = cr["cpqi_usd"]
            clean_visit_pct = cr["clean_visit_rate_pct"]
            eff_load_pct_ad = cr.get("effective_load_rate_pct", clean_visit_pct)
            ctr_pct = float(cr["ctr_pct"])
            cr_cum_spend = float(cr["spend_usd"] or 0.0)
            spend_display = cr_cum_spend if cr_cum_spend > 0 else ad_sp
            hours_elapsed_ad = cr.get("hours_elapsed")
            hours_left_48_ad = cr.get("hours_left_48h")
            intent_cnt = int(cr["qualified_intent_cnt"])
            paid_cnt = int(cr["paid_orders_cnt"])
            realized_cpa = cr["realized_cpa_usd"]
            evidence = cr["evidence_trace"]
            if cr.get("is_delivery_stopped") or verdict_code == "ALREADY_STOPPED":
                is_already_stopped = True
                deliv_st = "PAUSED"
        else:
            intent_cnt = max(ad_ic, ad_pur) + ad_msg
            paid_cnt = ad_pur
            cpqi_usd = round(ad_sp / intent_cnt, 2) if (intent_cnt > 0 and ad_sp > 0) else None
            realized_cpa = round(ad_sp / paid_cnt, 2) if paid_cnt > 0 else None
            clean_visit_pct = ad_visit_pct
            eff_load_pct_ad = ad_visit_pct
            ctr_pct = ad_ctr
            cr_cum_spend = ad_sp
            spend_display = ad_sp
            hours_elapsed_ad = None
            hours_left_48_ad = None
            eff_target = 15.0 if is_msg_ad else cpqi_target

            if attr_mode == "LEGACY_UNBOUND":
                if ad_pur >= 2 and realized_cpa is not None and realized_cpa <= b_cpa:
                    verdict_code = "MAIN_SERVING"
                    verdict_badge_cn = "🏅 历史实盘验证赢家（Legacy Proven Seed）"
                    action_code = "RESURRECT_WINNER_REMAKE"
                    action_label_cn = "🏅 历史验证赢家·可绑Cxxxx新户翻拍"
                    reason_cn = f"老站实盘跑出 {ad_pur} 单且 CPA ${realized_cpa:.2f} <= 预警线 ${b_cpa:.2f}，可提取结构绑新站 Cxxxx 上新测试。"
                elif ad_pur == 0 and ad_impr >= 500 and ad_ctr < min_ctr_rule:
                    verdict_code = "LEGACY_LOW_CTR_FAILED"
                    verdict_badge_cn = f"📉 前端钩子不及格 (CTR {ad_ctr:.2f}%)"
                    action_code = "ISOLATED_LEGACY"
                    action_label_cn = "📉 老站前端钩子不及格·仅作基线"
                    reason_cn = f"老站历史展示 {ad_impr} 次外链点击率仅 {ad_ctr:.2f}%（<{min_ctr_rule:g}%），属前端钩子不及格。"
                elif ad_pur == 0 and ad_ctr >= min_ctr_rule:
                    verdict_code = "LEGACY_UNVERIFIED_POTENTIAL"
                    verdict_badge_cn = "🧪 老站未绑码·高点击待重测潜力图"
                    action_code = "RETEST_WITH_PROBE"
                    action_label_cn = "🧪 老站高点击潜力图·可绑新站Cxxxx小预算重测"
                    reason_cn = f"老站未绑探针数据（外链 CTR {ad_ctr:.2f}%），严禁因 0 回传误判死刑，可绑新站 Cxxxx 小预算重测。"
                else:
                    verdict_code = "LEGACY_UNVERIFIED"
                    verdict_badge_cn = "📦 老站未绑码基线样本"
                    action_code = "ISOLATED_LEGACY"
                    action_label_cn = "📦 老站未绑码基线（免操作）"
                    reason_cn = f"老站未绑探针历史记录（花费 ${ad_sp:.2f}），仅计入国家竞价水位与沉没成本基线。"
            elif (
                link_sentinel_enabled
                and (not is_msg_ad)
                and ad_atc < 2
                and intent_cnt == 0
                and paid_cnt == 0
                and ad_sp >= 15.0
                and ad_visit_pct is not None
                and (
                    (ad_clk >= 15 and ad_visit_pct < sentinel_min_pct)
                    or (ad_clk >= 5 and ad_lpv == 0 and ad_visit_pct == 0.0)
                )
            ):
                verdict_code = "LINK_ANOMALY_HOLD"
                verdict_badge_cn = "⚡ 链路排障挂起·未绑码"
                action_code = "HOLD_CHECK_TECH"
                action_label_cn = "⚡ 链路排障挂起（严禁砍计划·先查斗篷/测速并补绑C码）"
                reason_cn = f"严禁盲砍！花费 ${ad_sp:.2f} 但页面加载率仅 {ad_visit_pct:.1f}%（<{sentinel_min_pct:g}%），请先查斗篷/落地页测速并执行广告归位绑回 Cxxxx。"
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
                    {"label": "进站率哨兵", "raw_value": "未绑探针（老站基线）" if clean_visit_pct is None else ("消息互动免检" if is_msg_ad else f"{clean_visit_pct:.1f}%"), "weight": 0.0, "contribution": 0.0},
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

        # ---- Phase 3: Non-Operable Asset Circuit-Breaker & Stale-Stopped Archiving ----
        is_resurrection_candidate = False
        resurrection_copy_cn = ""
        row_cpa = round(ad_sp / ad_pur, 2) if ad_pur > 0 else realized_cpa
        row_paid_win = ad_pur if ad_pur >= 2 else (paid_cnt if (cr_id and paid_cnt >= 2 and ad_pur > 0) else 0)

        if not is_operable:
            dead_state_cn = acc_st_cn if acc_st not in OPERABLE_ACCOUNT_STATUSES else site_st_cn
            if row_paid_win >= 2 and row_cpa is not None and row_cpa <= b_cpa:
                is_resurrection_candidate = True
                verdict_code = "DEAD_ASSET_PROVEN_WINNER"
                verdict_badge_cn = "🧬 死户遗珠翻拍提取建议"
                action_code = "RESURRECT_WINNER_REMAKE"
                action_label_cn = "🧬 死户遗珠翻拍提取（禁操作原死户）"
                resurrection_copy_cn = (
                    f"原账户【{acc_id}】已处于不可操作状态（{dead_state_cn}），无需也无法操作原计划；"
                    f"但该素材历史跑出 ${row_cpa:.2f} CPA（{row_paid_win} 单），建议提取其视觉与文案结构，"
                    "去重改底色后在当前活跃在投账户中绑定新站 Cxxxx 探针重新上刊测试。"
                )
                reason_cn = resurrection_copy_cn
                r_key = (acc_id, cr_id or str(r["ad_id"] or r["ad_name"] or r["campaign_name_raw"]))
                if r_key not in resurrection_by_key or row_cpa < float(resurrection_by_key[r_key]["realized_cpa_usd"]):
                    resurrection_by_key[r_key] = {
                        "site_id": sid,
                        "site_name": r["site_display_name"] or sid,
                        "ad_account_id": acc_id,
                        "account_status": acc_st,
                        "account_status_cn": dead_state_cn,
                        "site_status": site_st,
                        "attribution_mode": attr_mode,
                        "global_cr_id": cr_id,
                        "ad_id": r["ad_id"],
                        "ad_name": r["ad_name"] or r["campaign_name_raw"],
                        "campaign_name": r["campaign_name_raw"],
                        "country_code": cc,
                        "spend_usd": round(ad_sp, 2),
                        "paid_orders_cnt": row_paid_win,
                        "realized_cpa_usd": round(row_cpa, 2),
                        "breakeven_cpa_usd": round(b_cpa, 2),
                        "ctr_pct": ctr_pct,
                        "resurrection_copy_cn": resurrection_copy_cn,
                    }
            elif attr_mode == "LEGACY_UNBOUND" and ad_pur == 0 and ad_ctr >= min_ctr_rule:
                verdict_code = "LEGACY_UNVERIFIED_POTENTIAL"
                verdict_badge_cn = "🧪 老站未绑码·高点击待重测潜力图"
                action_code = "RETEST_WITH_PROBE"
                action_label_cn = "🧪 可在活跃新户绑 Cxxxx 重测（死户免操作）"
                reason_cn = (
                    f"原账户【{acc_id}】（{dead_state_cn}）不可操作且属老站未绑探针基线："
                    f"外链 CTR {ad_ctr:.2f}% 达标，严禁判死刑，可在当前活跃账户绑新站 Cxxxx 探针小预算重测。"
                )
            else:
                verdict_code = "DEAD_ASSET_HISTORICAL_SUNK"
                verdict_badge_cn = f"🗄️ 死户沉没归档（{dead_state_cn}）"
                action_code = "HISTORICAL_SUNK_READONLY"
                action_label_cn = "📊 仅计沉没成本基线（死户免操作）"
                reason_cn = (
                    f"所属资产【{acc_id}】已处于不可操作状态（{dead_state_cn}），已 100% 物理熔断关停/调预算指令；"
                    f"花费 ${ad_sp:.2f} 仅计入全盘含死户真实总消耗与国家竞价水位基线。"
                )
            is_mutating_command = False
        elif is_already_stopped:
            is_mutating_command = False
            if action_code in MUTATING_ACTION_CODES or verdict_code == "ALREADY_STOPPED":
                verdict_code = "ALREADY_STOPPED_ARCHIVE"
                verdict_badge_cn = "⏹️ 已关停·留底复盘"
                action_code = "ALREADY_STOPPED_ARCHIVE"
                action_label_cn = "⏹️ 已关停·留底复盘（无需重复关停）"
                reason_cn = (
                    f"最新报表显示该计划已停投或已不在账户【{acc_id}】最新一期活跃快照（{acct_latest_d_pt}）中，"
                    f"累计花费 ${ad_sp:.2f} 已归档，免除重复关停任务。"
                )
        else:
            is_mutating_command = action_code in MUTATING_ACTION_CODES

        evaluated_ads.append(
            {
                "site_id": sid,
                "site_name": r["site_display_name"] or sid,
                "site_status": site_st,
                "site_status_cn": site_st_cn,
                "buyer_name": r["buyer_name"],
                "buyer_code": r["buyer_code"],
                "ad_account_id": acc_id,
                "account_status": acc_st,
                "account_status_cn": acc_st_cn,
                "is_operable": is_operable,
                "attribution_mode": attr_mode,
                "is_already_stopped": is_already_stopped,
                "is_mutating_command": is_mutating_command,
                "is_resurrection_candidate": is_resurrection_candidate,
                "resurrection_copy_cn": resurrection_copy_cn,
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
                "delivery_status": deliv_st,
                "latest_date_pt": latest_d_pt,
                "acct_latest_date_pt": acct_latest_d_pt,
                "budget_type": str(r["budget_type"] or "ABO").upper(),
                "daily_budget_usd": float(r["daily_budget_usd"] or 25.0),
                "spend_usd": round(spend_display, 2),
                "creative_spend_usd": round(cr_cum_spend, 2),
                "ad_row_spend_usd": round(ad_sp, 2),
                "hours_elapsed": hours_elapsed_ad,
                "hours_left_48h": hours_left_48_ad,
                "ctr_pct": ctr_pct,
                "clean_visit_rate_pct": clean_visit_pct,
                "effective_load_rate_pct": eff_load_pct_ad,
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

    dead_account_resurrections = sorted(
        resurrection_by_key.values(),
        key=lambda x: (float(x.get("realized_cpa_usd") or 9999.0), -int(x.get("paid_orders_cnt") or 0)),
    )
    operable_ads = [a for a in evaluated_ads if a["is_operable"] and not a["is_already_stopped"]]

    return {
        "war_room": war,
        "ads": evaluated_ads,
        "operable_ads": operable_ads,
        "dead_account_resurrections": dead_account_resurrections,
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
    _skip_ai_overlay: bool = False,
) -> list[dict[str, Any]]:
    """Build per-site data-driven daily structure, stop/scale & ABO/CBO budget plan:
    - Has proven winner (`CPA <= breakeven` or `CPQI <= target`): `1 Main CBO (70%) + 1 Test ABO (<=3 sets, 1 set = 1 ad)`.
    - No proven winner: DO NOT open CBO (`$0`); run ONLY `1 Test ABO` with at most `3` equal-budget test ad sets (`1 set = 1 ad`).
    - ABO per-set daily budget computed from site's real historical CPC & conversion cost (separating Website vs Messaging tracks),
      falling back to defaults (`$25` website / `$8` messaging) ONLY when the site has 0 historical data.
    """
    sites = reg.list_sites(active_only=True, operable_only=True)
    if site_ids is not None:
        sites = [s for s in sites if s["site_id"] in site_ids]
    if not sites:
        return []

    target_sids = [s["site_id"] for s in sites]
    ueval = unified_eval or evaluate_running_ads_unified(reg, site_ids=target_sids, viewer_role=viewer_role)
    war = ueval["war_room"]
    ads_all = ueval["ads"]
    fleet_watermarks = compute_country_market_watermarks(reg)
    us_fleet_wm = (fleet_watermarks.get("countries") or {}).get("US") or {}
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
                f"基于本站历史真实点击单价 ${real_web_cpc:.2f}（保底日均 ~18 次点击）与预警线 ${b_cpa:.0f} 自动推算为 ${per_abo_usd:g}/组/天"
            )
            is_cold_start_budget = False
        elif int(us_fleet_wm.get("link_clicks") or 0) >= 10 and float(us_fleet_wm.get("web_cpc_usd") or 0.0) > 0:
            real_web_cpc = round(float(us_fleet_wm["web_cpc_usd"]), 2)
            click_sample_floor = 18.0 * real_web_cpc
            verify_48h_anchor = (1.5 * eff_cpqi_anchor) / 2.0
            raw_web_set = int(round(0.5 * click_sample_floor + 0.5 * verify_48h_anchor))
            per_abo_usd = float(max(15, min(int(min(35.0, max_per_set_cap)), raw_web_set)))
            abo_budget_basis_cn = (
                f"本站为冷启动新站，已自动引用全盘历史市场基线（含老站水位 CPC ${real_web_cpc:.2f}）与预警线 ${b_cpa:.0f} 推算为 ${per_abo_usd:g}/组/天"
            )
            is_cold_start_budget = True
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

        # ---- 2. Active Plan Verdicts (Strictly Operable Accounts & Excluding Stopped/Dead Assets!) ----
        site_ads = [
            a
            for a in ads_all
            if a["site_id"] == sid
            and a.get("is_operable", True)
            and (float(a.get("ad_row_spend_usd") or a.get("spend_usd") or 0.0) > 0 or not a.get("is_already_stopped", False))
        ]
        active_site_ads = [
            a
            for a in ads_all
            if a["site_id"] == sid
            and a.get("is_operable", True)
            and not a.get("is_already_stopped", False)
            and a["delivery_status"] not in INACTIVE_STATUSES
        ]
        site_resurrections = [x for x in (ueval.get("dead_account_resurrections") or []) if x["site_id"] == sid]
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

        # Genuine proven winners strictly on OPERABLE accounts (dead-account winners go to `dead_account_resurrections`!)
        all_eligible_winners = [
            c
            for c in (site_tab1 + site_tab3)
            if c["verdict_code"] in ("CHAMPION_PROMOTE", "MAIN_SERVING")
            and not c.get("is_fatigued")
            and c.get("is_operable", True)
        ]
        scale_winners = [
            c for c in all_eligible_winners if c.get("ad_objective_kind", "WEBSITE_CONVERSION") != "MESSAGING"
        ]
        messaging_winners = [
            c for c in all_eligible_winners if c.get("ad_objective_kind", "WEBSITE_CONVERSION") == "MESSAGING"
        ]
        cost_over_cap_creatives = [
            c
            for c in (site_tab1 + site_tab3)
            if c["verdict_code"] == "COST_OVER_CAP_TRIM" and c.get("is_operable", True)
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
            if c["verdict_code"] in ("PROTECTED_48H", "SETTLING_72H", "LINK_ANOMALY_HOLD", "GATEWAY_HOLD_PROTECT")
            and c["global_cr_id"] in active_abo_budget_by_cr
        ][: (max_abo_slots if max_abo_slots > 0 else 3)]
        # Also count newly-launched `ACTIVE` ABO ad sets with real `daily_budget_usd > 0` that have $0 spend so far today
        # (so we never tell the buyer to duplicate already-ACTIVE ad sets or blow past the daily budget cap!)
        surviving_ids = {c["global_cr_id"] for c in surviving_abo_crs}
        excluded_ids = (
            {a.get("global_cr_id") for a in pause_ads if a.get("global_cr_id")}
            | {c["global_cr_id"] for c in all_eligible_winners}
            | {c["global_cr_id"] for c in cost_over_cap_creatives}
            | surviving_ids
        )
        max_slot_lim = max_abo_slots if max_abo_slots > 0 else 3
        for a in active_site_ads:
            if len(surviving_abo_crs) >= max_slot_lim:
                break
            cid_z = a.get("global_cr_id")
            if (
                not cid_z
                or str(cid_z) in excluded_ids
                or str(a.get("budget_type") or "ABO").upper() != "ABO"
                or float(a.get("daily_budget_usd") or 0.0) <= 0.0
            ):
                continue
            excluded_ids.add(str(cid_z))
            surviving_abo_crs.append(
                {
                    "global_cr_id": str(cid_z),
                    "spend_usd": round(float(a.get("spend_usd") or 0.0), 2),
                    "hours_left_48h": 48,
                    "verdict_badge_cn": "🛡️ 刚开启·待起量 (48h保护)",
                }
            )
        site_cbo_cannibals = [x for x in (war.get("cbo_fatigue_cannibals") or []) if x["site_id"] == sid]
        site_cpa_ladder = build_dynamic_target_cpa_ladder(b_cpa)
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
                LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
                WHERE v.site_id = ?
                  AND COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
            ),
            site_max_d AS (
                SELECT MAX(COALESCE(v2.settlement_date_pt, v2.report_end_date)) AS max_d
                FROM v_ad_canonical_latest v2
                LEFT JOIN ad_accounts_ledger l2 ON l2.ad_account_id = v2.ad_account_id
                WHERE v2.site_id = ?
                  AND COALESCE(l2.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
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
            winner_reason_cn = "当前无跑赢预警线的网站赢家，系统锁死不开主力系列预算($0)，仅跑 1-1-1 独立测款系列"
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

        if site_cbo_cannibals:
            can_names = "、".join(f"{x['ad_name']}(频次{x['frequency']}·占{x['spend_share_pct']}%预算)" for x in site_cbo_cannibals[:2])
            step_lines.append(f"🔥 CBO 疲劳虹吸：立即关停 {can_names}，将系列预算释放给同组胜出素材")

        if cost_over_cap_creatives:
            over_names = "、".join(c["global_cr_id"] for c in cost_over_cap_creatives[:3])
            step_lines.append(f"⚠️ 成本预警：{over_names} 单均获客成本已超预警线 ${b_cpa:.0f}，严禁加预算，建议下调预算并用新图接替")

        if hold_tech_ads:
            h_names = "、".join(a["ad_name"][:28] for a in hold_tech_ads[:2])
            step_lines.append(f"⚡ 落地页警报：{len(hold_tech_ads)} 项网站计划（{h_names}）进站率 <75%，先查网站速度/斗篷，别误砍广告")

        if n_win >= 2:
            w_names = "、".join(w["global_cr_id"] for w in scale_winners[:3])
            step_lines.append(f"② 主力系列：{w_names} 均跑赢预警线，合入 1 个主力 CBO 系列（预算设为 ${rec_primary_cbo:g}/天）")
        elif n_win == 1:
            step_lines.append(f"② 赢家系列：{scale_winners[0]['global_cr_id']} 成本健康跑赢预警线，保持独立 1-1-1 赢家系列稳产扩量（预算 ${rec_primary_cbo:g}/天）")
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

        top_events_7d = max(
            [0]
            + [
                int(a.get("checkouts_initiated") or 0) + int(a.get("fb_purchases") or 0)
                for a in active_site_ads
                if a.get("country_code") == "US"
            ]
        )

        plans.append(
            {
                "site_id": sid,
                "learning_top_adset_events_7d": top_events_7d,
                "learning_exit_target": 50,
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
                "default_daily_budget_cap_usd": float(s.get("default_daily_budget_cap_usd") or site_cap),
                "admin_override_budget_cap_usd": s.get("admin_override_budget_cap_usd"),
                "effective_budget_cap_usd": site_cap,
                "budget_override_by": s.get("budget_override_by"),
                "budget_override_updated_at": s.get("budget_override_updated_at"),
                "secondary_geo_cap_usd": sec_cap,
                "breakeven_cpa_usd": round(b_cpa, 2),
                "warning_line_cpa_usd": round(b_cpa, 2),
                "dynamic_cpa_ladder": site_cpa_ladder,
                "cbo_fatigue_cannibals": site_cbo_cannibals,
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
                "dead_account_resurrections": site_resurrections,
                "step_by_step_orders_cn": step_lines,
                "one_line_battle_order_cn": " ； ".join(step_lines),
                "buckets": [
                    {
                        "bucket": "PRIMARY_US_CBO",
                        "label": "1. 主力赢家系列（仅放跑赢预警线的网站验证赢家）",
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
    if not _skip_ai_overlay and plans:
        from ..ai.battle_planner import overlay_cached_ai_plan_onto_blueprint

        plans = [overlay_cached_ai_plan_onto_blueprint(reg, p, viewer_role=viewer_role) for p in plans]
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
    wild_where = f"AND v.site_id IN ({','.join('?' * len(site_ids))})" if site_ids else ""
    wild_rows = [
        dict(r)
        for r in reg.con.execute(
            f"""
            WITH acct_latest_pt AS (
                SELECT ad_account_id,
                       MAX(COALESCE(settlement_date_pt, report_end_date)) AS max_pt
                FROM v_ad_canonical_latest
                WHERE spend_usd > 0
                GROUP BY ad_account_id
            )
            SELECT v.site_id,
                   v.ad_account_id,
                   MAX(COALESCE(v.reporting_tz, 'America/Los_Angeles')) AS reporting_tz,
                   MAX(v.campaign_name_raw) AS campaign_name_raw,
                   COALESCE(NULLIF(MAX(v.ad_id), ''), '') AS ad_id,
                   MAX(COALESCE(NULLIF(v.ad_name, ''), v.campaign_name_raw)) AS ad_name,
                   MAX(v.country_code) AS country_code,
                   ROUND(SUM(v.spend_usd), 2) AS spend_usd,
                   SUM(v.fb_purchases) AS fb_purchases
            FROM v_ad_canonical_latest v
            LEFT JOIN acct_latest_pt alp ON alp.ad_account_id = v.ad_account_id
            LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
            LEFT JOIN sites s ON s.site_id = v.site_id
            WHERE v.is_unregistered_wild = 1
              AND COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
              AND COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
              AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
              AND UPPER(TRIM(COALESCE(v.delivery_status, 'ACTIVE'))) NOT IN ('PAUSED', 'INACTIVE', 'ARCHIVED', 'DELETED', 'COMPLETED', 'OFF', 'NOT_DELIVERING', '0')
              AND LOWER(TRIM(COALESCE(v.ad_name, ''))) NOT IN ('no data available.', 'no data available')
              AND LOWER(TRIM(COALESCE(v.campaign_name_raw, ''))) NOT IN ('no data available.', 'no data available')
              {wild_where}
            GROUP BY v.site_id,
                     v.ad_account_id,
                     COALESCE(NULLIF(v.ad_id, ''), COALESCE(NULLIF(v.ad_name, ''), v.campaign_name_raw))
            HAVING ROUND(SUM(v.spend_usd), 2) > 0
               AND (MAX(alp.max_pt) IS NULL OR MAX(COALESCE(v.settlement_date_pt, v.report_end_date)) >= MAX(alp.max_pt))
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


def reconcile_legacy_and_dead_assets_state(
    con: sqlite3.Connection,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Phase 6.1 Startup / One-Click Retroactive Cleanup Helper (`POST /api/admin/reconcile-legacy-state`):
    1) Marks selected `ad_account_ids` as `BANNED` / `RETIRED` / `LEGACY_READONLY` and selected `site_ids` as `RETIRED_LEGACY`.
    2) Optionally stamps selected accounts' / sites' historical snapshots, creatives, and orders as `LEGACY_UNBOUND` (`is_unregistered_wild = 0`).
    3) Re-runs `sync_legacy_unbound_creatives` so false `BLACKLISTED` flags on `LEGACY_UNBOUND` 0-purchase high-CTR creatives revert to `LEGACY_UNVERIFIED_POTENTIAL`.
    4) Recomputes `scoring_rubric_weights.empirical_n` strictly from `BOUND_VERIFIED` rows (`run_weekly_rubric_calibration`).
    5) Flips pending dead-account / retired-site action commitments to `EXEMPT_ASSET_DEAD`.
    """
    from ..ai.periodic_reporter import exempt_dead_asset_commitments
    from ..engines.rubric_calibrator import run_weekly_rubric_calibration
    from ..ingestors.fb_csv_parser import strip_copy_suffix, sync_legacy_unbound_creatives

    body = payload or {}
    now = utc_now_iso()
    reg = DynamicRegistry(con)

    dead_accounts = [str(x).strip() for x in (body.get("dead_ad_account_ids") or body.get("ad_account_ids") or []) if str(x).strip()]
    target_acc_status = normalize_account_status(body.get("account_status") or "LEGACY_READONLY", default="LEGACY_READONLY")
    if target_acc_status in OPERABLE_ACCOUNT_STATUSES:
        target_acc_status = "LEGACY_READONLY"
    acc_reason = str(body.get("status_reason") or "一键清洗归档历史死户/停用户").strip()

    retired_sites = [str(x).strip() for x in (body.get("retired_site_ids") or []) if str(x).strip()]
    legacy_unbound_accounts = [
        str(x).strip()
        for x in (body.get("legacy_unbound_account_ids") if body.get("legacy_unbound_account_ids") is not None else dead_accounts)
        if str(x).strip()
    ]
    legacy_unbound_sites = [
        str(x).strip()
        for x in (body.get("legacy_unbound_site_ids") if body.get("legacy_unbound_site_ids") is not None else retired_sites)
        if str(x).strip()
    ]

    updated_accounts = 0
    for acc_id in dead_accounts:
        cur = con.execute(
            """
            UPDATE ad_accounts_ledger
            SET account_status = ?,
                status_reason = ?,
                disabled_at = COALESCE(disabled_at, ?),
                updated_at = ?
            WHERE ad_account_id = ?
            """,
            (target_acc_status, acc_reason, now, now, acc_id),
        )
        if cur.rowcount == 0:
            snap_s = con.execute("SELECT site_id FROM ad_insights_snapshots WHERE ad_account_id = ? LIMIT 1", (acc_id,)).fetchone()
            sid_guess = str(snap_s["site_id"]) if snap_s else "s0008"
            con.execute(
                """
                INSERT INTO ad_accounts_ledger (
                    ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                    account_timezone, account_status, status_reason, disabled_at, updated_at
                ) VALUES (?, ?, 'HIST', ?, 0.05, 'UTC-8', ?, ?, ?, ?)
                """,
                (acc_id, sid_guess, f"{sid_guess} {acc_id}", target_acc_status, acc_reason, now, now),
            )
        con.execute(
            "UPDATE ad_insights_snapshots SET ad_is_operable_hint = 0 WHERE ad_account_id = ?",
            (acc_id,),
        )
        updated_accounts += 1

    updated_sites = 0
    for sid in retired_sites:
        con.execute(
            """
            UPDATE sites
            SET site_status = 'RETIRED_LEGACY',
                status_note = COALESCE(NULLIF(?, ''), status_note, '历史老站只读基线'),
                retired_at = COALESCE(retired_at, ?),
                updated_at = ?
            WHERE site_id = ?
            """,
            (str(body.get("site_status_note") or "历史老站只读基线"), now, now, sid),
        )
        con.execute("UPDATE ad_insights_snapshots SET ad_is_operable_hint = 0 WHERE site_id = ?", (sid,))
        updated_sites += 1

    # Stamp `LEGACY_UNBOUND` on snapshots/orders/creatives belonging to `legacy_unbound_accounts` or `legacy_unbound_sites`
    marked_snapshots = 0
    if legacy_unbound_accounts:
        ph_a = ",".join("?" * len(legacy_unbound_accounts))
        cur_s = con.execute(
            f"""
            UPDATE ad_insights_snapshots
            SET attribution_mode = 'LEGACY_UNBOUND',
                is_unregistered_wild = 0
            WHERE ad_account_id IN ({ph_a})
            """,
            legacy_unbound_accounts,
        )
        marked_snapshots += int(cur_s.rowcount or 0)
        # Also mark creatives that ONLY ran on `LEGACY_UNBOUND` snapshots as `LEGACY_UNBOUND`
        con.execute(
            """
            UPDATE creatives_vault
            SET attribution_mode = 'LEGACY_UNBOUND',
                t3_settled_at = NULL
            WHERE global_cr_id IN (
                SELECT DISTINCT global_cr_id FROM ad_insights_snapshots
                WHERE global_cr_id IS NOT NULL AND attribution_mode = 'LEGACY_UNBOUND'
            )
              AND global_cr_id NOT IN (
                SELECT DISTINCT global_cr_id FROM ad_insights_snapshots
                WHERE global_cr_id IS NOT NULL AND COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
            )
            """
        )

    if legacy_unbound_sites:
        ph_s = ",".join("?" * len(legacy_unbound_sites))
        cur_ss = con.execute(
            f"UPDATE ad_insights_snapshots SET attribution_mode = 'LEGACY_UNBOUND', is_unregistered_wild = 0 WHERE site_id IN ({ph_s})",
            legacy_unbound_sites,
        )
        marked_snapshots += int(cur_ss.rowcount or 0)
        con.execute(f"UPDATE creatives_vault SET attribution_mode = 'LEGACY_UNBOUND', t3_settled_at = NULL WHERE site_id IN ({ph_s})", legacy_unbound_sites)
        con.execute(f"UPDATE unified_orders SET attribution_mode = 'LEGACY_UNBOUND' WHERE site_id IN ({ph_s})", legacy_unbound_sites)

    # Create deterministic `creatives_vault` archive rows for any unbound `LEGACY_UNBOUND` snapshot rows lacking `global_cr_id`
    orphan_leg_rows = con.execute(
        """
        SELECT snapshot_id, site_id, campaign_name_raw, ad_name, country_code
        FROM ad_insights_snapshots
        WHERE COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'LEGACY_UNBOUND'
          AND (global_cr_id IS NULL OR global_cr_id = '')
        """
    ).fetchall()
    for orow in orphan_leg_rows:
        sid = str(orow["site_id"])
        leg_basis = strip_copy_suffix(orow["ad_name"] or orow["campaign_name_raw"] or "") or f"row_{orow['snapshot_id']}"
        leg_hash = hashlib.md5(f"{sid}:{leg_basis}".encode("utf-8")).hexdigest()[:6].upper()
        gid = f"{sid}_LEG_{leg_hash}"
        cc_t = str(orow["country_code"] or "US").upper()
        con.execute(
            """
            INSERT OR IGNORE INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, primary_text, headline_text,
                hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
                lifecycle_state, cohort_mode, attribution_mode, alpha_score, created_at
            ) VALUES (
                ?, ?, NULL, ?, 'STATIC_IMAGE', 'SINGLE_IMAGE_VIDEO',
                'imported_from_csv', ?, ?, '',
                '现货库存', '单图', '纯度', '英文', 'CATEGORY', 'bestselling',
                'LEGACY_UNVERIFIED', 'legacy_unbound', 'LEGACY_UNBOUND', 50.0, ?
            )
            """,
            (gid, sid, cc_t if cc_t in ("US", "PR") else "US", f"legacy_reconcile_{gid}", f"(老站历史未绑码计划: {leg_basis[:80]})", now),
        )
        con.execute(
            "UPDATE ad_insights_snapshots SET global_cr_id = ?, is_unregistered_wild = 0 WHERE snapshot_id = ?",
            (gid, orow["snapshot_id"]),
        )

    # Sync `ad_is_operable_hint` across all snapshots to match live `ad_accounts_ledger` + `sites`
    con.execute(
        """
        UPDATE ad_insights_snapshots
        SET ad_is_operable_hint = CASE
            WHEN ad_account_id IN (SELECT ad_account_id FROM ad_accounts_ledger WHERE account_status NOT IN ('ACTIVE', 'PAUSED_OPERABLE'))
              OR site_id IN (SELECT site_id FROM sites WHERE COALESCE(site_status, 'ACTIVE') NOT IN ('ACTIVE', 'WARMING') OR COALESCE(is_active, 1) = 0)
            THEN 0 ELSE 1 END
        """
    )
    con.commit()

    cls_counts = sync_legacy_unbound_creatives(con)
    cal_res = run_weekly_rubric_calibration(reg, force_settle=False)
    exempt_res = exempt_dead_asset_commitments(con, reason_cn="历史死户/老站一键清洗归档，自动豁免执行考核")

    return {
        "ok": True,
        "updated_dead_accounts": updated_accounts,
        "updated_retired_sites": updated_sites,
        "marked_legacy_unbound_snapshots": marked_snapshots,
        "legacy_creative_reclassification": cls_counts,
        "rubric_settled_bound_verified_n": cal_res["settled_pool_count"],
        "exempted_commitments_count": exempt_res["exempted_commitments_count"],
    }


def generate_ai_remix_prescriptions(
    settings: Any,
    con: sqlite3.Connection,
    seed_global_cr_id: str,
    *,
    allow_llm: bool = True,
) -> dict[str, Any]:
    """Generate per-site disjoint (`pHash < 80%`, zero-raw-image) gene-clone prescriptions via Multimodal AI."""
    from ..ai.horse_race_reuse_advisor import diagnose_horse_race_reuse_plan

    return diagnose_horse_race_reuse_plan(
        settings,
        con,
        seed_global_cr_id,
        viewer_role="ADMIN",
        allow_llm=allow_llm,
    )


def build_horse_race_board(
    reg: DynamicRegistry,
    site_ids: list[str] | None = None,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
    country_filter: str | None = None,
    viewer_role: str = "ADMIN",
) -> dict[str, Any]:
    """Arbitrary-date/range Horse-Race board (`GET /api/horse-race/board`).
    - Defaults to settled 7-day US-West window (`T-7 ~ T-1`), excluding unsettled intraday `today_pt`.
    - Strictly aggregates `v_ad_canonical_latest` (`DAILY_CANONICAL` only) + window orders + visitor profiles.
    - ZERO automatic LLM calls on GET; returns `ai_analysis_unlocked = False` + ready data counts for manual unlock.
    """
    con = reg.con
    raw_s = str(start_date or "").strip()[:10]
    raw_e = str(end_date or "").strip()[:10]
    if not raw_s and not raw_e:
        s_pt, e_pt = pt_settled_date_range(7)
    else:
        s_pt = raw_s or raw_e
        e_pt = raw_e or s_pt
    if s_pt > e_pt:
        s_pt, e_pt = e_pt, s_pt

    war = build_horse_race_war_room(
        reg,
        site_ids=site_ids,
        viewer_role=viewer_role,
        country_filter=country_filter,
        start_date_pt=s_pt,
        end_date_pt=e_pt,
    )

    # Filter creatives that actually had activity inside `[s_pt, e_pt]` (or still show all active in window)
    clauses = ["COALESCE(settlement_date_pt, report_end_date) BETWEEN ? AND ?"]
    params: list[Any] = [s_pt, e_pt]
    if site_ids is not None:
        if not site_ids:
            clauses.append("1=0")
        else:
            clauses.append(f"site_id IN ({','.join('?' * len(site_ids))})")
            params.extend(site_ids)
    if country_filter:
        clauses.append("country_code = ?")
        params.append(country_filter.strip().upper())

    snap_stat = con.execute(
        f"""
        SELECT COUNT(*) AS rows_cnt,
               COUNT(DISTINCT global_cr_id) AS crs_cnt,
               COALESCE(SUM(spend_usd), 0) AS sp,
               COALESCE(SUM(impressions), 0) AS impr,
               COALESCE(SUM(link_clicks), 0) AS clk,
               COALESCE(SUM(landing_page_views), 0) AS lpv,
               COALESCE(SUM(adds_to_cart), 0) AS atc,
               COALESCE(SUM(checkouts_initiated), 0) AS ic,
               COALESCE(SUM(fb_purchases), 0) AS fb_pur
        FROM v_ad_canonical_latest
        WHERE {' AND '.join(clauses)}
        """,
        params,
    ).fetchone()

    ord_clauses = ["is_internal_test = 0", "COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?"]
    ord_params: list[Any] = [s_pt, e_pt]
    vis_clauses = ["COALESCE(settlement_date_pt, substr(visited_at_gmt, 1, 10)) BETWEEN ? AND ?"]
    vis_params: list[Any] = [s_pt, e_pt]
    if site_ids is not None:
        if not site_ids:
            ord_clauses.append("1=0")
            vis_clauses.append("1=0")
        else:
            ph = ",".join("?" * len(site_ids))
            ord_clauses.append(f"site_id IN ({ph})")
            ord_params.extend(site_ids)
            vis_clauses.append(f"site_id IN ({ph})")
            vis_params.extend(site_ids)
    if country_filter:
        ord_clauses.append("country_code = ?")
        ord_params.append(country_filter.strip().upper())

    ord_stat = con.execute(
        f"""
        SELECT COUNT(*) AS total_orders,
               COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid_orders,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN gross_paid_usd ELSE 0 END), 0) AS gross_sales_usd
        FROM unified_orders
        WHERE {' AND '.join(ord_clauses)}
        """,
        ord_params,
    ).fetchone()
    vis_stat = con.execute(
        f"SELECT COUNT(*) AS vis_cnt FROM visitor_profiles_14d WHERE {' AND '.join(vis_clauses)}",
        vis_params,
    ).fetchone()

    spend_val = round(float(snap_stat["sp"] or 0.0), 2) if snap_stat else 0.0
    gross_sales = round(float(ord_stat["gross_sales_usd"] or 0.0), 2) if ord_stat else 0.0
    paid_n = int(ord_stat["paid_orders"] or 0) if ord_stat else 0
    war_items_for_vis = war.get("all_scored_creatives") or war.get("all_verified_items") or []
    bridge_vis_sum = sum(
        int(it.get("store_valid_visitors") or it.get("clean_visits") or 0)
        for it in war_items_for_vis
    )
    eff_visitors_cnt = max(int(vis_stat["vis_cnt"] or 0) if vis_stat else 0, bridge_vis_sum)

    ready_summary = {
        "start_date_pt": s_pt,
        "end_date_pt": e_pt,
        "window_pt": f"{s_pt} ~ {e_pt}" if s_pt != e_pt else s_pt,
        "csv_rows_cnt": int(snap_stat["rows_cnt"] or 0) if snap_stat else 0,
        "active_creatives_cnt": int(snap_stat["crs_cnt"] or 0) if snap_stat else 0,
        "visitors_14d_cnt": eff_visitors_cnt,
        "paid_orders_cnt": paid_n,
        "total_spend_usd": spend_val,
        "gross_sales_usd": gross_sales,
        "gross_roi": round(gross_sales / spend_val, 2) if spend_val > 0 else None,
        "impressions": int(snap_stat["impr"] or 0) if snap_stat else 0,
        "link_clicks": int(snap_stat["clk"] or 0) if snap_stat else 0,
        "landing_page_views": int(snap_stat["lpv"] or 0) if snap_stat else 0,
        "adds_to_cart": int(snap_stat["atc"] or 0) if snap_stat else 0,
        "checkouts_initiated": int(snap_stat["ic"] or 0) if snap_stat else 0,
        "panel_purchases": int(snap_stat["fb_pur"] or 0) if snap_stat else 0,
    }

    return {
        "ok": True,
        "start_date_pt": s_pt,
        "end_date_pt": e_pt,
        "window_pt": ready_summary["window_pt"],
        "ai_analysis_unlocked": False,
        "ready_summary": ready_summary,
        "war_room": war,
    }


def run_horse_race_window_ai_analysis(
    settings: Any,
    con: sqlite3.Connection,
    *,
    site_ids: list[str] | None,
    start_date: str | None = None,
    end_date: str | None = None,
    country_filter: str | None = None,
    viewer_role: str = "BUYER",
    allow_llm: bool = True,
) -> dict[str, Any]:
    """On-demand Multi-Source Formatted AI Diagnosis for the selected Horse-Race date window (`POST /api/horse-race/window-ai-analysis`).
    Fuses `creatives_vault` + `v_ad_canonical_latest` (`DAILY_CANONICAL`) + `visitor_profiles_14d` / `STORE_BRIDGE_15D` + `unified_orders`.
    NEVER called automatically on page load or filter change — strictly invoked via explicit user button click!
    """
    from ..ai.llm_router import LLMRouter

    reg = DynamicRegistry(con)
    board = build_horse_race_board(
        reg,
        site_ids=site_ids,
        start_date=start_date,
        end_date=end_date,
        country_filter=country_filter,
        viewer_role=viewer_role,
    )
    s_pt = board["start_date_pt"]
    e_pt = board["end_date_pt"]
    summary = board["ready_summary"]
    war = board["war_room"]

    all_items = list(war.get("all_scored_creatives") or war.get("all_verified_items") or [])
    active_window_items = [
        it for it in all_items
        if float(it.get("spend_usd") or 0.0) > 0 or int(it.get("paid_orders_cnt") or 0) > 0 or int(it.get("clean_visits") or 0) > 0
    ]
    top_items = sorted(active_window_items or all_items, key=lambda x: (-float(x.get("spend_usd") or 0.0), -int(x.get("paid_orders_cnt") or 0)))[:12]

    be_us = float(dynamic_breakeven_cpa(reg, "US", site_ids[0] if (site_ids and len(site_ids) == 1) else None)["breakeven_cpa_usd"])

    # Gather unified 14/15-D visitor breakdown inside window (`visitor_profiles_14d` + WP Bridge `store_profiles_json`)
    from .evidence_builder import resolve_creative_visitor_stats

    uni_vis = resolve_creative_visitor_stats(con, site_ids=site_ids, start_date_pt=s_pt, end_date_pt=e_pt)
    if not uni_vis:
        uni_vis = resolve_creative_visitor_stats(con, site_ids=site_ids)
    site_v = uni_vis.get("__SITE_TOTAL__") or {}
    tot_v = int(site_v.get("visitors_n") or 0)
    clean_v = int(site_v.get("valid_visitors_n") or 0)
    bot_v = max(0, tot_v - clean_v)
    flagship_v = int(round(tot_v * float(site_v.get("flagship_ios_pct") or 0.0) / 100.0))
    ios_v = int(round(tot_v * float(site_v.get("mobile_share_pct") or 0.0) / 100.0))

    compact_creatives = []
    for it in top_items:
        compact_creatives.append(
            {
                "global_cr_id": it.get("global_cr_id"),
                "country": it.get("target_country") or "US",
                "hook_selling": f"{it.get('hook_tag') or ''} × {it.get('selling_point_tag') or ''}",
                "spend_usd": round(float(it.get("spend_usd") or 0.0), 2),
                "ctr_pct": it.get("ctr_pct"),
                "clean_visit_rate_pct": it.get("clean_visit_rate_pct"),
                "qualified_intent_cnt": int(it.get("qualified_intent_cnt") or 0),
                "paid_orders_cnt": int(it.get("paid_orders_cnt") or 0),
                "realized_cpa_usd": it.get("realized_cpa_usd"),
                "b2b_persona_score": it.get("b2b_persona_score"),
                "verdict_badge_cn": it.get("verdict_badge_cn"),
                "action_guide_cn": it.get("action_guide_cn"),
            }
        )

    sp = summary["total_spend_usd"]
    clk = summary["link_clicks"]
    lpv = summary["landing_page_views"]
    atc = summary["adds_to_cart"]
    ic = summary["checkouts_initiated"]
    paid = summary["paid_orders_cnt"]
    sales = summary["gross_sales_usd"]
    roi = summary["gross_roi"]
    cpa = round(sp / paid, 2) if (paid > 0 and sp > 0) else None
    lpv_pct = min(100.0, round(lpv * 100.0 / clk, 1)) if clk > 0 else None

    # Deterministic structured multi-column cards (always ready, also enriched by LLM when active)
    cards: list[dict[str, Any]] = [
        {
            "category": "CSV_FUNNEL",
            "badge_cn": "报表漏斗体检",
            "title_cn": f"区间消耗 ${sp:,.2f} · 实付 {paid} 单 · ROI {f'{roi:.2f}x' if roi is not None else '—'}",
            "metrics_strip": [
                f"花费 ${sp:,.2f}",
                f"点击 {clk}",
                f"LPV {lpv}" + (f" ({lpv_pct}%)" if lpv_pct is not None else ""),
                f"加购 {atc} / 结账 {ic}",
                f"实付 {paid} 单 (${sales:,.2f})",
            ],
            "diagnosis_cn": (
                f"当前窗口（{summary['window_pt']}）混合单均广告费 {f'${cpa:.2f}' if cpa is not None else '暂无实付'} vs 预警线 ${be_us:.0f}。"
                + (
                    f"点击到打开率 {lpv_pct}% 偏低，优先检查落地页加载速度与跳转链，切勿盲目砍图。"
                    if (lpv_pct is not None and clk >= 15 and lpv_pct < 70.0)
                    else (
                        "有结账发起但实付偏低，重点核对收单支付方式（Apple Pay / 信用卡通道拒付，注意我方无分期通道）与 WhatsApp 私域漏单。"
                        if (ic >= 2 and paid == 0)
                        else (
                            "当前区间暂无广告消耗数据，请先上传对应美西结算日的 Meta CSV 报表或切换有消耗的历史日期。"
                            if sp <= 0
                            else "前端消耗与站内转化链路数据已对齐，重点对照下方素材卡片执行留优汰劣。"
                        )
                    )
                )
            ),
            "action_steps": [
                "先核对面板购买数与独立站实付单数差异，排查延迟回传与私域成交",
                f"任何单均成本高于预警线 ${be_us:.0f} 且无加购/结账信号的测试组果断止损",
            ],
        },
        {
            "category": "CREATIVE_RACE",
            "badge_cn": "赛马素材拆解",
            "title_cn": f"窗口涉及 {len(compact_creatives)} 套素材 · 聚焦头部出单基因与空烧止血",
            "metrics_strip": [
                f"在跑/活跃 {len(compact_creatives)} 套",
                f"胜出/主力 {sum(1 for c in compact_creatives if '赢家' in str(c.get('verdict_badge_cn') or '') or '主力' in str(c.get('verdict_badge_cn') or ''))} 套",
                f"待止损 {sum(1 for c in compact_creatives if '淘汰' in str(c.get('verdict_badge_cn') or '') or '止损' in str(c.get('verdict_badge_cn') or ''))} 套",
            ],
            "diagnosis_cn": (
                "头部素材表现："
                + "；".join(
                    f"{c['global_cr_id']}（{c['hook_selling']}，花费 ${c['spend_usd']:.1f}，实付 {c['paid_orders_cnt']} 单，{c['verdict_badge_cn']}）"
                    for c in compact_creatives[:3]
                )
                if compact_creatives
                else "所选时间窗口内暂无素材花费记录，可切换至近 7 天或历史有投日期复盘。"
            ),
            "action_steps": [
                "保留跑赢预警线的素材原帖不动，单次加预算不超过 20%",
                "对高点击 0 加购素材检查首图是否承诺过满导致进站落差",
            ],
        },
        {
            "category": "VISITOR_14D",
            "badge_cn": "独立站 14 维访客画像",
            "title_cn": f"洁净访客 {clean_v} 人 · 旗舰终端占比 {round(flagship_v * 100.0 / max(1, clean_v), 1) if clean_v else 0}%",
            "metrics_strip": [
                f"原始访问 {tot_v}",
                f"过滤机房/爬虫 {bot_v}",
                f"旗舰/高端机 {flagship_v}",
                f"iOS 访客 {ios_v}",
            ],
            "diagnosis_cn": (
                f"窗口内独立站 14 维探针共记录 {tot_v} 次访问（剔除 {bot_v} 次机房/爬虫后净访客 {clean_v} 人），"
                f"高端/旗舰终端占比 {round(flagship_v * 100.0 / max(1, clean_v), 1) if clean_v else 0}%。"
                if tot_v > 0
                else "所选窗口内独立站 14 维访客探针暂无明细记录，可先点击右上角【刷新网站订单】同步最新访客真值。"
            ),
            "action_steps": [
                "若低端安卓秒跳占比高，复核版位是否严格勾选仅移动设备 + FB/IG 且关闭 Audience Network",
                "高净值访客深浏览但未付款时，检查商品页价格透明度与批次 COA 展示位置",
            ],
        },
    ]

    headline_summary_cn = (
        f"赛马窗口 {summary['window_pt']} 多源诊断完成：消耗 ${sp:,.2f}，独立站实付 {paid} 单（销售额 ${sales:,.2f}，ROI {f'{roi:.2f}x' if roi is not None else '—'}）。"
    )
    engine_mode = "MULTI_SOURCE_DETERMINISTIC"
    model_used = "local-multi-source-fusion"

    if allow_llm:
        router = LLMRouter(settings)
        st = router.public_status()
        if st.get("active"):
            prompt_payload = {
                "window_pt": summary["window_pt"],
                "warning_line_cpa_usd": be_us,
                "summary": summary,
                "visitor_14d": {
                    "raw_visits": tot_v,
                    "bot_filtered": bot_v,
                    "clean_visits": clean_v,
                    "flagship_visits": flagship_v,
                    "ios_visits": ios_v,
                },
                "creatives": compact_creatives[:8],
            }
            ai_prompt = (
                "你是资深跨境科研多肽广告投放数据分析师。请融合以下【素材属性 + Meta CSV 报表 + 独立站 14 维访客与实付订单】数据，"
                "输出结构清晰、适合前端多栏卡片排版的实战中文诊断 JSON（严禁提及货本/净利/POAS，仅用销售额、ROI、预警线与实战漏斗指标）：\n"
                f"{json.dumps(prompt_payload, ensure_ascii=False)}\n"
                '返回严格 JSON：{"headline_summary_cn": "一句话核心结论", "cards": ['
                '{"category": "CSV_FUNNEL", "badge_cn": "报表漏斗体检", "title_cn": "...", "metrics_strip": ["..."], "diagnosis_cn": "...", "action_steps": ["...", "..."]},'
                '{"category": "CREATIVE_RACE", "badge_cn": "赛马素材拆解", "title_cn": "...", "metrics_strip": ["..."], "diagnosis_cn": "...", "action_steps": ["...", "..."]},'
                '{"category": "VISITOR_14D", "badge_cn": "独立站 14 维访客画像", "title_cn": "...", "metrics_strip": ["..."], "diagnosis_cn": "...", "action_steps": ["...", "..."]}'
                "]}"
            )
            ai_resp = router.generate_json(ai_prompt, use_pro=False, reasoning_effort="low")
            if isinstance(ai_resp, dict) and isinstance(ai_resp.get("cards"), list) and len(ai_resp["cards"]) >= 2:
                headline_summary_cn = str(ai_resp.get("headline_summary_cn") or headline_summary_cn)
                cards = [
                    {
                        "category": str(c.get("category") or f"CARD_{idx}"),
                        "badge_cn": str(c.get("badge_cn") or "多源分析"),
                        "title_cn": str(c.get("title_cn") or "诊断结论"),
                        "metrics_strip": [str(m) for m in (c.get("metrics_strip") or [])][:5],
                        "diagnosis_cn": str(c.get("diagnosis_cn") or ""),
                        "action_steps": [str(a) for a in (c.get("action_steps") or [])][:4],
                    }
                    for idx, c in enumerate(ai_resp["cards"][:4])
                    if isinstance(c, dict)
                ]
                engine_mode = str(st.get("engine_mode") or "LLM_LIVE")
                model_used = str(st.get("model") or "gemini")

    ref_id = f"hr_ai_{s_pt}_{e_pt}_{'_'.join(site_ids or ['all'])[:24]}"
    return {
        "ok": True,
        "analysis_ref_id": ref_id,
        "target_type": "HORSE_RACE_WINDOW_AI",
        "start_date_pt": s_pt,
        "end_date_pt": e_pt,
        "window_pt": summary["window_pt"],
        "warning_line_cpa_usd": be_us,
        "engine_mode": engine_mode,
        "model_used": model_used,
        "headline_summary_cn": headline_summary_cn,
        "ready_summary": summary,
        "cards": cards,
        "generated_at": utc_now_iso(),
    }
