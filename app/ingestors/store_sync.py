"""Store Orders, 14-D Visitor Profiles & Internal Test Scrubber (`app/ingestors/store_sync.py`).
V3.1 Clean Refactor (Module 1, Module 3, Module 10):
- Completely removed 60s declined whale rescue queue/templates/recovery workflows.
- Pure full-status store order (paid + unpaid checkout attempts) & private-domain order ingestion.
- Stamps official `America/Los_Angeles` `settlement_date_pt` on every order & visitor session.
- Freezes `snapshot_fx_rate`, `cogs_basis_key_used`, `snapshot_cogs_usd`, and `shipping_cost_usd` at order creation (Iron Law #4).
- Retains dynamic `test_account_patterns_json` scrubbing, 14-D hardware tier inference, PR AVS detection, and 7-day fingerprint stitching.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, normalize_attribution_mode, normalize_site_status, utc_now_iso
from ..engines.margin_and_breakeven import compute_order_profits
from ..utils.image_hash import (
    compute_bytes_md5_and_phash,
    upgrade_wp_thumb_to_full_url,
    validate_raster_image_upload,
)
from ..utils.table_reader import decode_bytes_robust, norm_header, parse_float, read_any_table
from ..utils.tz_clock import parse_iso_to_utc, today_pt_str, to_settlement_date_pt

WA_REF_RE = re.compile(r"\[?\s*Ref\s*:\s*([a-z0-9_]+)\s*[-_]\s*(C\d{4,})\s*\]?", re.IGNORECASE)
CR_CODE_FIND_RE = re.compile(r"(?<![A-Za-z0-9])(C\d{4,})(?![A-Za-z0-9])", re.IGNORECASE)
CR_QUERY_FIND_RE = re.compile(r"(?:[?&]cr=|\bcr[:=]\s*)(C\d{4,})\b", re.IGNORECASE)
DIGITS_ONLY_RE = re.compile(r"\D+")

UNREGISTERED_CR_TOKENS = frozenset({"", "UNREG", "UNREGISTERED", "NONE", "NULL", "N/A", "-"})
AGGREGATE_TOTAL_TOKENS = frozenset({"*", "TOTAL", "ALL", "__TOTAL__"})


def is_aggregate_total_token(raw: Any) -> bool:
    return str(raw or "").strip().upper() in AGGREGATE_TOTAL_TOKENS


def is_unregistered_cr_code(raw: Any) -> bool:
    return str(raw or "").strip().upper() in UNREGISTERED_CR_TOKENS


def normalize_cr_code_or_unreg(raw: Any) -> str:
    val = str(raw or "").strip().upper()
    if val in UNREGISTERED_CR_TOKENS:
        return "UNREG"
    return val


def _cents_or_usd(obj: dict[str, Any], cents_keys: tuple[str, ...], usd_keys: tuple[str, ...], default: float = 0.0) -> float:
    for ck in cents_keys:
        if ck in obj and obj[ck] is not None and str(obj[ck]).strip() != "":
            return round(parse_float(obj[ck], default=0.0) / 100.0, 2)
    for uk in usd_keys:
        if uk in obj and obj[uk] is not None and str(obj[uk]).strip() != "":
            return round(parse_float(obj[uk], default=0.0), 2)
    return round(float(default), 2)


def normalize_phone_10(phone: str | None) -> str:
    digits = DIGITS_ONLY_RE.sub("", str(phone or ""))
    if len(digits) >= 10:
        return digits[-10:]
    return digits


def compute_customer_hash(
    email: str | None,
    phone: str | None,
    fallback_fp: str | None = None,
    order_id: str | None = None,
) -> str:
    em = str(email or "").strip().lower()
    ph = normalize_phone_10(phone)
    fp = str(fallback_fp or "").strip()
    oid = str(order_id or "").strip()
    key = em or ph or fp or (f"anon:{oid}" if oid else "anon")
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


def compute_prob_fingerprint(
    city: str | None,
    isp: str | None,
    os_version: str | None,
    screen_resolution: str | None,
    browser_lang: str | None,
) -> str:
    core_dims = [str(x or "").strip().lower() for x in (city, isp, os_version, screen_resolution)]
    if sum(1 for d in core_dims if d) < 2:
        return ""
    raw = "|".join([*core_dims, str(browser_lang or "").strip().lower()])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def is_internal_test_order(
    reg: DynamicRegistry,
    email: str | None,
    phone: str | None,
    customer_name: str | None,
) -> bool:
    patterns = reg.get_hyperparam("test_account_patterns_json", {}) or {}
    exact_emails = {str(x).strip().lower() for x in (patterns.get("emails") or [])}
    exact_phones = {normalize_phone_10(x) for x in (patterns.get("phones") or []) if normalize_phone_10(x)}
    email_prefixes = [str(x).strip().lower() for x in (patterns.get("email_prefixes") or [])]
    name_keywords = [str(x).strip().lower() for x in (patterns.get("name_keywords") or ["test"])]

    em = str(email or "").strip().lower()
    ph = normalize_phone_10(phone)
    nm = str(customer_name or "").strip().lower()

    if em and em in exact_emails:
        return True
    if ph and ph in exact_phones:
        return True
    if em and any(em.startswith(pref) for pref in email_prefixes if pref):
        return True
    if nm and any(kw in nm for kw in name_keywords if kw):
        return True
    return False


def rescrub_historical_orders(reg: DynamicRegistry) -> int:
    rows = reg.con.execute(
        "SELECT order_id, customer_email, customer_phone, customer_name, payment_status, gross_paid_usd, is_internal_test FROM unified_orders"
    ).fetchall()
    changed = 0
    for r in rows:
        is_zero_paid = str(r["payment_status"] or "").upper() != "REFUNDED" and float(r["gross_paid_usd"] or 0.0) <= 0.0
        flag = 1 if (
            int(r["is_internal_test"] or 0) == 1
            or is_zero_paid
            or is_internal_test_order(reg, r["customer_email"], r["customer_phone"], r["customer_name"])
        ) else 0
        if flag != int(r["is_internal_test"] or 0):
            reg.con.execute("UPDATE unified_orders SET is_internal_test = ? WHERE order_id = ?", (flag, r["order_id"]))
            changed += 1
    reg.con.commit()
    return changed


def infer_device_tier(
    reg: DynamicRegistry,
    os_name: str | None,
    os_version: str | None,
    screen_resolution: str | None,
    device_model_raw: str | None = None,
) -> str:
    tiers_cfg = reg.get_hyperparam("device_screen_tiers_json", {}) or {}
    flagship_screens = set(tiers_cfg.get("flagship_resolutions") or ["440x956", "430x932", "402x874", "428x926", "412x915", "384x854"])
    mainstream_screens = set(tiers_cfg.get("mainstream_resolutions") or ["390x844", "393x852", "393x873", "360x800"])
    budget_screens = set(tiers_cfg.get("budget_resolutions") or ["375x667", "320x568", "360x640", "360x720"])
    min_ios_flagship = float(tiers_cfg.get("min_ios_flagship_version") or 17.0)

    res = str(screen_resolution or "").strip().lower().replace(" ", "").replace("×", "x")
    if "x" in res:
        parts = res.split("x", 1)
        if parts[0].isdigit() and parts[1].isdigit():
            w, h = sorted((int(parts[0]), int(parts[1])))
            res = f"{w}x{h}"

    os_low = str(os_name or "").lower()
    model_low = str(device_model_raw or "").lower()
    ver_num = 0.0
    m = re.search(r"(\d+(?:\.\d+)?)", str(os_version or ""))
    if m:
        try:
            ver_num = float(m.group(1))
        except ValueError:
            ver_num = 0.0

    if res in budget_screens or ("ios" in os_low and 0 < ver_num < 15.0) or ("android" in os_low and 0 < ver_num <= 10.0):
        return "TIER_3_BUDGET"
    if ("ios" in os_low or "iphone" in model_low) and ver_num >= min_ios_flagship and res in flagship_screens:
        return "TIER_1_FLAGSHIP"
    if any(k in model_low for k in ("s23 ultra", "s24 ultra", "s25 ultra", "pro max", "16 pro", "15 pro")):
        return "TIER_1_FLAGSHIP"
    if res in flagship_screens and ver_num >= 13.0:
        return "TIER_1_FLAGSHIP"
    if res in mainstream_screens:
        return "TIER_2_MAINSTREAM"
    return "TIER_2_MAINSTREAM"


def detect_pr_avs_conflict(country_code: str | None, state_code: str | None, zip_code: str | None) -> tuple[str, int]:
    cc = str(country_code or "US").strip().upper()
    st = str(state_code or "").strip().upper()
    zp = str(zip_code or "").strip()
    is_pr_zip = bool(re.match(r"^00[6789](?:\d{0,2})?$", zp))
    if is_pr_zip or cc == "PR" or st == "PR":
        conflict = 1 if ((cc == "US" and st == "PR") or (cc == "PR" and not st) or (is_pr_zip and cc == "US" and st != "PR")) else 0
        return "PR", conflict
    return cc, 0


def is_bot_or_datacenter_visit(ip_type: str | None, isp_name: str | None, browser_name: str | None = None) -> bool:
    ipt = str(ip_type or "").strip().upper()
    if ipt in {"DATACENTER", "HOSTING", "PROXY", "VPN", "BOT", "TOR", "CRAWLER"}:
        return True
    isp_low = str(isp_name or "").strip().lower()
    if any(
        kw in isp_low
        for kw in (
            "amazon",
            "aws",
            "digitalocean",
            "google cloud",
            "microsoft corporation",
            "linode",
            "choopa",
            "vultr",
            "hetzner",
            "ovh",
            "datacenter",
            "cloudflare",
            "m247",
            "tzulo",
        )
    ):
        return True
    br_low = str(browser_name or "").strip().lower()
    if any(kw in br_low for kw in ("headless", "phantom", "spider", "crawler", "bot", "selenium", "puppeteer")):
        return True
    return False


def ingest_visitor_profile(reg: DynamicRegistry, payload: dict[str, Any], *, run_reconcile: bool = True) -> dict[str, Any]:
    """Insert or update a 14/15-dimension first-party visitor session profile with `settlement_date_pt` & S-tier bot flag."""
    site_id = str(payload["site_id"]).strip()
    visit_id = str(payload.get("visit_id") or f"v_{hashlib.md5(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:12]}")
    click_session_id = str(payload.get("click_session_id") or payload.get("session_id") or visit_id).strip()
    cr_raw = str(payload.get("store_cr_code") or payload.get("cr") or "").strip().upper()
    utm_content = str(payload.get("utm_content") or "").strip() or None

    global_cr_id = None
    store_cr_code = normalize_cr_code_or_unreg(cr_raw)
    if not is_unregistered_cr_code(cr_raw):
        global_cr_id = f"{site_id}_{store_cr_code}"
    elif utm_content:
        rec = reg.con.execute(
            "SELECT reclaimed_cr_code, global_cr_id FROM store_reclaimed_ads_map WHERE site_id = ? AND meta_ad_id = ?",
            (site_id, utm_content),
        ).fetchone()
        if rec:
            store_cr_code = rec["reclaimed_cr_code"]
            global_cr_id = rec["global_cr_id"]
        else:
            m_code = re.search(r"(?<![A-Za-z0-9])(C\d{4,})(?![A-Za-z0-9])", utm_content, re.I)
            if m_code:
                store_cr_code = m_code.group(1).upper()
                global_cr_id = f"{site_id}_{store_cr_code}"

    tier = infer_device_tier(
        reg,
        payload.get("os_name"),
        payload.get("os_version"),
        payload.get("screen_resolution"),
        payload.get("device_model_raw"),
    )
    fp = compute_prob_fingerprint(
        payload.get("city_name"),
        payload.get("isp_name"),
        payload.get("os_version"),
        payload.get("screen_resolution"),
        payload.get("browser_lang"),
    )
    raw_visited_at = payload.get("visited_at_gmt")
    visited_at = parse_iso_to_utc(raw_visited_at).strftime("%Y-%m-%dT%H:%M:%SZ") if raw_visited_at else utc_now_iso()
    settlement_pt = str(payload.get("settlement_date_pt") or to_settlement_date_pt(raw_visited_at or visited_at))
    pv_cnt = int(payload.get("page_views_count") if payload.get("page_views_count") is not None else 1)
    dwell_sec = int(payload.get("dwell_seconds") if payload.get("dwell_seconds") is not None else (25 if pv_cnt >= 2 else 6))
    stage = str(payload.get("funnel_stage") or "Browse")
    viewed_cat = int(
        payload.get("viewed_catalog")
        if payload.get("viewed_catalog") is not None
        else (1 if (pv_cnt >= 2 or stage in ("ViewContent", "Catalog", "Cart", "Checkout", "Paid")) else 0)
    )
    bot_flag = (
        int(bool(payload["is_bot_or_datacenter"]))
        if payload.get("is_bot_or_datacenter") is not None
        else int(is_bot_or_datacenter_visit(payload.get("ip_type"), payload.get("isp_name"), payload.get("browser_name")))
    )

    reg.con.execute(
        """
        INSERT OR REPLACE INTO visitor_profiles_14d (
            visit_id, click_session_id, site_id, store_cr_code, global_cr_id, utm_campaign, utm_term, utm_content, placement,
            visited_at_gmt, settlement_date_pt, os_name, device_model_raw, browser_name, region_state, city_name, timezone_str,
            device_tier_inferred, os_version, device_type, screen_resolution, country_code, isp_name,
            ip_type, browser_lang, funnel_stage, page_views_count, dwell_seconds, viewed_catalog, is_bot_or_datacenter, prob_fingerprint
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            visit_id,
            click_session_id,
            site_id,
            store_cr_code,
            global_cr_id,
            payload.get("utm_campaign"),
            payload.get("utm_term"),
            utm_content,
            payload.get("placement"),
            visited_at,
            settlement_pt,
            payload.get("os_name") or "iOS",
            payload.get("device_model_raw") or "iPhone",
            payload.get("browser_name") or "Mobile Safari",
            payload.get("region_state"),
            payload.get("city_name"),
            payload.get("timezone_str"),
            tier,
            payload.get("os_version"),
            payload.get("device_type") or "mobile",
            payload.get("screen_resolution"),
            str(payload.get("country_code") or "US").upper(),
            payload.get("isp_name"),
            payload.get("ip_type") or "ISP",
            payload.get("browser_lang") or "en-US",
            stage,
            pv_cnt,
            dwell_sec,
            viewed_cat,
            bot_flag,
            fp,
        ),
    )
    reg.con.commit()
    if run_reconcile:
        reconcile_all_attributions(reg.con, site_id=site_id)
        row_v = reg.con.execute("SELECT global_cr_id FROM visitor_profiles_14d WHERE visit_id = ?", (visit_id,)).fetchone()
        if row_v and row_v["global_cr_id"]:
            global_cr_id = row_v["global_cr_id"]
    return {
        "visit_id": visit_id,
        "click_session_id": click_session_id,
        "settlement_date_pt": settlement_pt,
        "device_tier_inferred": tier,
        "is_bot_or_datacenter": bool(bot_flag),
        "prob_fingerprint": fp,
        "global_cr_id": global_cr_id,
    }


def ingest_unified_order(reg: DynamicRegistry, payload: dict[str, Any], *, run_reconcile: bool = True) -> dict[str, Any]:
    """Ingest full-status Store or WhatsApp order with PT settlement date, static FX/COGS/Shipping freeze & fingerprint stitching."""
    site_id = str(payload["site_id"]).strip()
    order_id = str(payload["order_id"]).strip()
    raw_created_at = payload.get("created_at_gmt")
    created_at = parse_iso_to_utc(raw_created_at).strftime("%Y-%m-%dT%H:%M:%SZ") if raw_created_at else utc_now_iso()
    settlement_pt = str(payload.get("settlement_date_pt") or to_settlement_date_pt(raw_created_at or created_at))
    order_source = str(payload.get("order_source") or "STORE_1ST").strip().upper()
    payment_status_raw = str(payload.get("payment_status") or payload.get("status") or "PAID").strip().upper()
    raw_norm = str(payload.get("payment_status_norm") or "").strip().upper()
    if payment_status_raw in ("COMPLETED", "PROCESSING", "PAID", "SUCCEEDED") or raw_norm == "PAID":
        payment_status = "PAID"
        payment_status_norm = raw_norm or "PAID"
    elif payment_status_raw in ("REFUNDED", "CHARGEBACK") or raw_norm == "REFUNDED":
        payment_status = "REFUNDED"
        payment_status_norm = raw_norm or "REFUNDED"
    elif payment_status_raw in ("UNPAID_CHECKOUT", "PENDING", "FAILED", "CANCELLED", "ON-HOLD", "ON_HOLD") or raw_norm in ("UNPAID_CHECKOUT", "FAILED", "CANCELLED"):
        payment_status = "UNPAID_CHECKOUT"
        if raw_norm:
            payment_status_norm = raw_norm
        elif payment_status_raw in ("FAILED", "CANCELLED"):
            payment_status_norm = payment_status_raw
        else:
            payment_status_norm = "UNPAID_CHECKOUT"
    else:
        payment_status = payment_status_raw or "PAID"
        payment_status_norm = raw_norm or (payment_status if payment_status in ("PAID", "REFUNDED", "UNPAID_CHECKOUT") else "OTHER")
    failure_reason = str(payload.get("failure_reason") or "").strip() or None
    gateway_error_code = str(payload.get("gateway_error_code") or "").strip() or None
    raw_attempts = payload.get("payment_attempts")
    payment_attempts = max(0, int(round(parse_float(raw_attempts, default=0.0)))) if (raw_attempts is not None and str(raw_attempts).strip() != "") else None
    last_attempt_state = str(payload.get("last_attempt_state") or "").strip() or None
    day_applied_tz = str(payload.get("day_applied_tz") or "").strip()[:10] or None
    raw_pm = str(
        payload.get("payment_channel") or payload.get("payment_method") or payload.get("gateway") or "REPAY_CARD"
    ).strip().upper()
    if "APPLE" in raw_pm and raw_pm != "REPAY_APPLEPAY":
        cand_pm = "REPAY_APPLEPAY"
    elif "AFTERPAY" in raw_pm and raw_pm != "REPAY_AFTERPAY":
        cand_pm = "REPAY_AFTERPAY"
    elif "KLARNA" in raw_pm and raw_pm != "REPAY_KLARNA":
        cand_pm = "REPAY_KLARNA"
    elif ("CASHAPP" in raw_pm or "CASH_APP" in raw_pm) and raw_pm != "REPAY_CASHAPP":
        cand_pm = "REPAY_CASHAPP"
    elif ("PAYPAL" in raw_pm or "PPCP" in raw_pm) and raw_pm != "PAYPAL":
        cand_pm = "PAYPAL"
    elif "ZELLE" in raw_pm and raw_pm != "ZELLE":
        cand_pm = "ZELLE"
    else:
        cand_pm = raw_pm or "REPAY_CARD"
    pm_row = reg.con.execute("SELECT channel_code FROM payment_channels WHERE channel_code = ?", (cand_pm,)).fetchone()
    if not pm_row:
        pm_row = reg.con.execute("SELECT channel_code FROM payment_channels WHERE channel_code = 'REPAY_CARD'").fetchone()
    if not pm_row:
        pm_row = reg.con.execute("SELECT channel_code FROM payment_channels LIMIT 1").fetchone()
    payment_channel = str(pm_row["channel_code"]) if pm_row else None

    email = str(payload.get("customer_email") or "").strip() or None
    phone = str(payload.get("customer_phone") or "").strip() or None
    cname = str(payload.get("customer_name") or "").strip() or None
    zip_val = (
        str(
            payload.get("zip_code")
            or payload.get("postcode_prefix")
            or payload.get("zip_prefix")
            or payload.get("postcode")
            or ""
        ).strip()
        or None
    )

    country_norm, avs_conflict = detect_pr_avs_conflict(
        payload.get("country_code") or payload.get("country"),
        payload.get("state_code") or payload.get("state"),
        zip_val,
    )

    fp = str(payload.get("prob_fingerprint") or "").strip() or compute_prob_fingerprint(
        payload.get("city_name"),
        payload.get("isp_name"),
        payload.get("os_version"),
        payload.get("screen_resolution"),
        payload.get("browser_lang"),
    )
    raw_customer_hash = str(payload.get("customer_hash") or "").strip().lower()
    cust_hash = raw_customer_hash[:64] if raw_customer_hash else compute_customer_hash(email, phone, fp, order_id=order_id)
    is_test = 1 if (bool(payload.get("is_test_hint")) or is_internal_test_order(reg, email, phone, cname)) else 0

    attributed_cr_id = payload.get("attributed_cr_id")
    attributed_ad_id = str(payload.get("attributed_ad_id") or payload.get("utm_content") or payload.get("ad_id") or "").strip() or None
    attribution_method = "UNATTRIBUTED_LEGACY"

    cr_short = str(
        payload.get("attributed_cr_code")
        or payload.get("store_cr_code")
        or payload.get("cr_code")
        or payload.get("cr")
        or ""
    ).strip().upper()
    if not cr_short and payload.get("landing_url"):
        m_q = CR_QUERY_FIND_RE.search(str(payload["landing_url"]))
        if m_q:
            cr_short = m_q.group(1).upper()
    if attributed_cr_id and not is_unregistered_cr_code(str(attributed_cr_id).split("_")[-1]):
        attribution_method = payload.get("attribution_method") or "EXACT_PROBE"
    elif not is_unregistered_cr_code(cr_short):
        attributed_cr_id = f"{site_id}_{cr_short}"
        attribution_method = "EXACT_PROBE"
    else:
        attributed_cr_id = None
        note_text = str(payload.get("note") or payload.get("rescue_note") or "")
        m_ref = WA_REF_RE.search(note_text)
        if m_ref:
            attributed_cr_id = f"{m_ref.group(1)}_{m_ref.group(2).upper()}"
            attribution_method = "WA_REF_CODE"
        elif attributed_ad_id:
            rec = reg.con.execute(
                "SELECT global_cr_id FROM store_reclaimed_ads_map WHERE site_id = ? AND meta_ad_id = ?",
                (site_id, attributed_ad_id),
            ).fetchone()
            if rec:
                attributed_cr_id = rec["global_cr_id"]
                attribution_method = "RECLAIMED_AD"

    if not attributed_cr_id and fp:
        stitch_days = reg.get_int("fingerprint_stitch_window_days", 7)
        dt_ord = parse_iso_to_utc(created_at)
        cutoff_fp = (dt_ord - timedelta(days=stitch_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        v_hit = reg.con.execute(
            """
            SELECT global_cr_id, utm_content
            FROM visitor_profiles_14d
            WHERE site_id = ?
              AND prob_fingerprint = ?
              AND prob_fingerprint != ''
              AND global_cr_id IS NOT NULL
              AND visited_at_gmt BETWEEN ? AND ?
            ORDER BY visited_at_gmt DESC
            LIMIT 1
            """,
            (site_id, fp, cutoff_fp, created_at),
        ).fetchone()
        if v_hit:
            attributed_cr_id = v_hit["global_cr_id"]
            attributed_ad_id = attributed_ad_id or v_hit["utm_content"]
            attribution_method = "FINGERPRINT_STITCH"

    items_raw = payload.get("items")
    if isinstance(items_raw, str):
        items_raw = json.loads(items_raw)
    items: list[dict[str, Any]] = []
    for it in (items_raw or []):
        if not isinstance(it, dict):
            continue
        it_qty = max(1, int(parse_float(it.get("qty") or it.get("quantity"), default=1.0)))
        it_price = _cents_or_usd(
            it,
            ("price_cents", "unit_price_cents"),
            ("price", "unit_price", "price_usd"),
            default=0.0,
        )
        if it_price <= 0 and ("subtotal_cents" in it or "line_total_cents" in it):
            it_price = round(_cents_or_usd(it, ("subtotal_cents", "line_total_cents"), (), default=0.0) / it_qty, 2)
        raw_sku = str(it.get("sku") or it.get("sku_code") or "").strip().upper()
        it_name = str(it.get("name") or it.get("title") or "").strip()
        # Map WooCommerce numeric supplier barcode SKUs (e.g. `659707591220002818-...` with `name: "Retatrutide - 40mg*10vials"`) to canonical `sku_catalog_margins.sku_code`
        if (not raw_sku or len(raw_sku) > 20 or raw_sku.replace("-", "").isdigit()) and it_name:
            name_low = it_name.lower()
            mg_m = re.search(r"(\d+(?:\.\d+)?)\s*mg", name_low)
            mg_str = mg_m.group(1).replace(".0", "") if mg_m else ""
            prefix_map = (
                ("retatrutide", "RT"),
                ("tirzepatide", "TR"),
                ("semaglutide", "SM"),
                ("cagrilintide", "CG"),
                ("mazdutide", "MZ"),
                ("survodutide", "SV"),
                ("bpc-157", "BPC"),
                ("bpc157", "BPC"),
                ("tb-500", "TB"),
                ("tb500", "TB"),
                ("ghk-cu", "GHK"),
                ("nad+", "NAD"),
                ("mots-c", "MOTS"),
                ("tesamorelin", "TSM"),
                ("ipamorelin", "IPA"),
                ("cjc-1295", "CJC"),
            )
            for kw, pref in prefix_map:
                if kw in name_low:
                    cand_code = f"{pref}{mg_str}" if mg_str else pref
                    hit_sku = reg.con.execute("SELECT sku_code FROM sku_catalog_margins WHERE UPPER(sku_code) = ?", (cand_code,)).fetchone()
                    raw_sku = str(hit_sku["sku_code"]) if hit_sku else cand_code
                    break
        if not raw_sku and it.get("product_id") is not None:
            raw_sku = f"PID_{it['product_id']}"
        items.append(
            {
                "sku": raw_sku,
                "name": it_name,
                "qty": it_qty,
                "price": it_price,
            }
        )

    items_sum = round(sum(float(i.get("price", 0)) * float(i.get("qty", 1)) for i in items), 2)
    subtotal = _cents_or_usd(payload, ("subtotal_cents",), ("subtotal_usd", "subtotal"), default=items_sum)
    discount = _cents_or_usd(payload, ("discount_cents",), ("discount_usd", "discount"), default=0.0)
    has_explicit_ship = any(k in payload and payload[k] is not None for k in ("shipping_cents", "shipping_paid_usd", "shipping_usd"))
    ship_paid = (
        _cents_or_usd(payload, ("shipping_cents",), ("shipping_paid_usd", "shipping_usd"), default=0.0)
        if has_explicit_ship
        else 55.0
    )
    refund_usd = _cents_or_usd(payload, ("refund_cents", "refunded_cents"), ("refund_usd", "refunded_usd"), default=0.0)
    has_explicit_gross = any(k in payload and payload[k] is not None for k in ("gross_cents", "total_cents", "sales_cents", "gross_paid_usd", "total_usd", "sales_usd"))
    gross_before_refund = (
        _cents_or_usd(payload, ("gross_cents", "total_cents", "sales_cents"), ("gross_paid_usd", "total_usd", "sales_usd"), default=0.0)
        if has_explicit_gross
        else max(0.0, round(subtotal - discount + ship_paid, 2))
    )
    if refund_usd > 0 and gross_before_refund > 0 and refund_usd >= gross_before_refund:
        payment_status = "REFUNDED"
        payment_status_norm = "REFUNDED"
    gross_paid = round(max(0.0, gross_before_refund - refund_usd), 2) if (refund_usd > 0 and payment_status != "REFUNDED") else gross_before_refund

    # Iron Law #4: Preserve frozen FX, COGS basis key, COGS USD, shipping cost, LEGACY_UNBOUND baseline & manual test flag for existing historical orders!
    existing = reg.con.execute(
        "SELECT snapshot_fx_rate, cogs_basis_key_used, COALESCE(snapshot_cogs_usd, cogs_100box_usd) AS snap_cogs, shipping_cost_usd, attribution_mode, is_internal_test FROM unified_orders WHERE order_id = ?",
        (order_id,),
    ).fetchone()
    frozen_fx = float(existing["snapshot_fx_rate"]) if existing else payload.get("snapshot_fx_rate")
    frozen_ship = float(existing["shipping_cost_usd"]) if existing else payload.get("shipping_cost_usd")
    frozen_basis = existing["cogs_basis_key_used"] if existing else payload.get("cogs_basis_key_used")
    frozen_cogs = float(existing["snap_cogs"]) if existing and existing["snap_cogs"] is not None else None
    existing_attr = str(existing["attribution_mode"] or "").strip().upper() if existing else ""
    if (existing and int(existing["is_internal_test"] or 0) == 1) or (payment_status != "REFUNDED" and gross_before_refund <= 0.0):
        is_test = 1

    fin = compute_order_profits(
        reg,
        items=items,
        gross_paid_usd=gross_paid,
        country_code=country_norm,
        payment_channel=payment_channel,
        snapshot_fx_rate=frozen_fx,
        shipping_cost_override=frozen_ship,
        cogs_basis_key_override=frozen_basis,
        frozen_cogs_usd_override=frozen_cogs,
    )

    user_at_time = payload.get("user_id_at_time") or reg.resolve_buyer_at_time(site_id, created_at)
    if user_at_time:
        u_exists = reg.con.execute("SELECT 1 FROM users_and_buyers WHERE user_id = ?", (user_at_time,)).fetchone()
        if not u_exists:
            user_at_time = None
    site_row = reg.get_site(site_id) or {}
    site_st = normalize_site_status(site_row.get("site_status"), is_active=site_row.get("is_active", 1))
    cutover_cfg = load_methodology_cutover_cfg(reg.con)
    cutover_iso = cutover_cfg["cutover_at_gmt"]
    raw_attr_mode = str(payload.get("attribution_mode") or "").strip().upper()
    if existing_attr == "LEGACY_UNBOUND":
        eff_attr_mode = "LEGACY_UNBOUND"
    elif cutover_iso and created_at < cutover_iso and raw_attr_mode != "BOUND_VERIFIED":
        eff_attr_mode = "LEGACY_UNBOUND"
    elif raw_attr_mode in ("LEGACY_UNBOUND", "BOUND_VERIFIED"):
        eff_attr_mode = raw_attr_mode
    elif site_st == "RETIRED_LEGACY":
        eff_attr_mode = "LEGACY_UNBOUND"
    else:
        eff_attr_mode = normalize_attribution_mode(None, default="BOUND_VERIFIED")

    reg.con.execute(
        """
        INSERT OR REPLACE INTO unified_orders (
            order_id, order_source, site_id, user_id_at_time, attributed_cr_id, attributed_ad_id, attribution_method, attribution_mode,
            customer_hash, customer_name, customer_email, customer_phone, country_code, state_code, zip_code,
            browser_lang, prob_fingerprint, avs_conflict_flag, is_internal_test, payment_status, payment_channel,
            items_json, subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd,
            snapshot_fx_rate, cogs_100box_usd, cogs_basis_key_used, snapshot_cogs_usd, shipping_cost_usd,
            acct_net_profit_usd, cash_net_profit_usd, rescue_status, rescue_note,
            payment_status_norm, failure_reason, gateway_error_code, payment_attempts, last_attempt_state, day_applied_tz,
            settlement_date_pt, created_at_gmt
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, 'NONE', ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?
        )
        """,
        (
            order_id,
            order_source,
            site_id,
            user_at_time,
            attributed_cr_id,
            attributed_ad_id,
            attribution_method,
            eff_attr_mode,
            cust_hash,
            cname,
            email,
            phone,
            country_norm,
            payload.get("state_code") or payload.get("state"),
            zip_val,
            payload.get("browser_lang") or ("es" if country_norm == "PR" else "en"),
            fp,
            avs_conflict,
            is_test,
            payment_status,
            payment_channel,
            json.dumps(items, ensure_ascii=False),
            round(subtotal, 2),
            round(discount, 2),
            round(ship_paid, 2),
            round(gross_paid, 2),
            fin["snapshot_fx_rate"],
            fin["snapshot_cogs_usd"],
            fin["cogs_basis_key_used"],
            fin["snapshot_cogs_usd"],
            fin["shipping_cost_usd"],
            fin["acct_net_profit_usd"] if payment_status == "PAID" else 0.0,
            fin["cash_net_profit_usd"] if payment_status == "PAID" else 0.0,
            payload.get("note") or payload.get("rescue_note"),
            payment_status_norm,
            failure_reason,
            gateway_error_code,
            payment_attempts,
            last_attempt_state,
            day_applied_tz,
            settlement_pt,
            created_at,
        ),
    )
    reg.con.commit()
    if run_reconcile:
        reconcile_all_attributions(reg.con, site_id=site_id)
        row_o = reg.con.execute(
            "SELECT attributed_cr_id, attribution_method FROM unified_orders WHERE order_id = ?",
            (order_id,),
        ).fetchone()
        if row_o:
            attributed_cr_id = row_o["attributed_cr_id"]
            attribution_method = row_o["attribution_method"]
    return {
        "order_id": order_id,
        "settlement_date_pt": settlement_pt,
        "is_internal_test": bool(is_test),
        "country_code": country_norm,
        "avs_conflict_flag": bool(avs_conflict),
        "attributed_cr_id": attributed_cr_id,
        "attribution_method": attribution_method,
        "attribution_mode": eff_attr_mode,
        "cogs_basis_key_used": fin["cogs_basis_key_used"],
        "snapshot_cogs_usd": fin["snapshot_cogs_usd"],
        "acct_net_profit_usd": fin["acct_net_profit_usd"] if payment_status == "PAID" else 0.0,
    }


def summarize_visitor_14d_intelligence(reg: DynamicRegistry, site_ids: list[str] | None = None) -> dict[str, Any]:
    """Summarize 14-dimension visitor quality with min-sample protection."""
    min_n = reg.get_int("min_visitor_sample_n", 30)
    dc_alert_pct = reg.get_float("datacenter_ip_alert_pct", 0.25)

    where_site = ""
    params: list[Any] = []
    if site_ids is not None:
        if not site_ids:
            return {"min_sample_n": min_n, "total_sessions": 0, "by_creative": [], "top_us_states": [], "alerts": []}
        where_site = f"WHERE site_id IN ({','.join('?' * len(site_ids))})"
        params.extend(site_ids)

    rows = reg.con.execute(f"SELECT * FROM visitor_profiles_14d {where_site}", params).fetchall()
    by_cr: dict[str, list[sqlite3.Row]] = {}
    state_counts: dict[str, int] = {}

    for r in rows:
        cr_key = r["global_cr_id"] or f"{r['site_id']}_UNREGISTERED"
        by_cr.setdefault(cr_key, []).append(r)
        if r["country_code"] == "US" and r["region_state"] and r["funnel_stage"] in ("Cart", "Checkout", "Paid"):
            st = str(r["region_state"]).upper()
            state_counts[st] = state_counts.get(st, 0) + 1

    creative_profiles: list[dict[str, Any]] = []
    alerts: list[dict[str, Any]] = []

    for cr_id, vlist in by_cr.items():
        n = len(vlist)
        enough = n >= min_n
        dc_hits = sum(
            1 for v in vlist
            if str(v["ip_type"] or "").lower() in ("hosting", "datacenter", "机房") and int(v["page_views_count"] or 1) <= 1
        )
        flagship_ios = sum(
            1 for v in vlist
            if v["device_tier_inferred"] == "TIER_1_FLAGSHIP" and "ios" in str(v["os_name"] or "").lower()
        )
        deep_views = sum(1 for v in vlist if int(v["page_views_count"] or 1) >= 3 or v["funnel_stage"] in ("Cart", "Checkout", "Paid"))
        cart_or_deeper = sum(1 for v in vlist if v["funnel_stage"] in ("Cart", "Checkout", "Paid"))
        off_geo = [v["country_code"] for v in vlist if v["country_code"] not in ("US", "PR")]

        dc_share = round(dc_hits / n, 3) if n else 0.0
        flagship_share = round(flagship_ios / n, 3) if n else 0.0
        deep_share = round(deep_views / n, 3) if n else 0.0

        verdict = "SAMPLE_COLLECTING"
        if enough:
            if dc_share >= dc_alert_pct:
                verdict = "BOT_DATACENTER_ALERT"
                alerts.append(
                    {
                        "level": "HIGH",
                        "global_cr_id": cr_id,
                        "title": f"异常机房/爬虫点击预警 ({dc_share*100:.0f}% > {dc_alert_pct*100:.0f}%)",
                        "detail": f"{cr_id} 在 {n} 次进站中有 {dc_hits} 次为机房 IP 单页秒退，请核查版位设置或遭遇异常点击。",
                    }
                )
            elif flagship_share >= 0.65 and cart_or_deeper >= 2:
                verdict = "HIGH_PURITY_PROTECT"
            elif flagship_share < 0.25 and deep_share < 0.20:
                verdict = "LOW_QUALITY_AUDIENCE"
            else:
                verdict = "NORMAL_AUDIENCE"

        clean_off_geo = sorted({str(x) for x in off_geo if x})
        if clean_off_geo:
            alerts.append(
                {
                    "level": "WARN",
                    "global_cr_id": cr_id,
                    "title": f"误跑非目标地区流量 ({', '.join(clean_off_geo)})",
                    "detail": f"{cr_id} 捕获到 {len(off_geo)} 次非目标市场访客，请立即核查广告组国家定向。",
                }
            )

        creative_profiles.append(
            {
                "global_cr_id": cr_id,
                "sessions_n": n,
                "sample_sufficient": enough,
                "flagship_ios_share": flagship_share,
                "deep_engagement_share": deep_share,
                "datacenter_bounce_share": dc_share,
                "cart_or_checkout_cnt": cart_or_deeper,
                "audience_verdict": verdict,
            }
        )

    creative_profiles.sort(key=lambda x: -x["sessions_n"])
    top_states = [{"state": k, "high_intent_sessions": v} for k, v in sorted(state_counts.items(), key=lambda kv: -kv[1])[:8]]

    return {
        "min_sample_n": min_n,
        "total_sessions": len(rows),
        "by_creative": creative_profiles,
        "top_us_states": top_states,
        "alerts": alerts,
    }


def sync_creative_wa_scalar_from_ledger(con: sqlite3.Connection, global_cr_id: str | None) -> int:
    """Recalculate `SUM(qualified_leads_cnt)` from `whatsapp_inquiries_ledger` and sync `creatives_vault.wa_high_intent_leads`."""
    if not global_cr_id:
        return 0
    row = con.execute(
        """
        SELECT COALESCE(SUM(COALESCE(qualified_leads_cnt, 1)), 0) AS total_wa
        FROM whatsapp_inquiries_ledger
        WHERE global_cr_id = ? AND is_qualified_wholesale = 1
        """,
        (global_cr_id,),
    ).fetchone()
    total_wa = int((row["total_wa"] if row else 0) or 0)
    con.execute(
        "UPDATE creatives_vault SET wa_high_intent_leads = ? WHERE global_cr_id = ?",
        (total_wa, global_cr_id),
    )
    return total_wa


def ingest_whatsapp_inquiry(reg: DynamicRegistry, payload: dict[str, Any], *, run_reconcile: bool = True) -> dict[str, Any]:
    """Record a qualified wholesale WhatsApp Contact inquiry into `whatsapp_inquiries_ledger` & immediately sync `creatives_vault`."""
    site_id = str(payload["site_id"]).strip()
    inq_id = str(payload.get("inquiry_id") or f"wa_{uuid.uuid4().hex[:12]}").strip()
    raw_created_at = payload.get("created_at_gmt")
    created_at = parse_iso_to_utc(raw_created_at).strftime("%Y-%m-%dT%H:%M:%SZ") if raw_created_at else utc_now_iso()
    settlement_pt = str(payload.get("settlement_date_pt") or to_settlement_date_pt(raw_created_at or created_at))
    global_cr_id = payload.get("global_cr_id")
    if not global_cr_id and payload.get("store_cr_code"):
        global_cr_id = f"{site_id}_{str(payload['store_cr_code']).strip().upper()}"
    elif not global_cr_id and payload.get("note_text"):
        m_ref = WA_REF_RE.search(str(payload["note_text"]))
        if m_ref:
            global_cr_id = f"{m_ref.group(1)}_{m_ref.group(2).upper()}"
    is_qual = int(bool(payload.get("is_qualified_wholesale", True)))
    leads_cnt = max(1, int(float(payload.get("qualified_leads_cnt") or payload.get("add_leads") or 1)))
    est_usd = float(payload.get("estimated_order_usd") or 0.0)
    cc = str(payload.get("country_code") or "US").strip().upper()

    reg.con.execute(
        """
        INSERT OR REPLACE INTO whatsapp_inquiries_ledger (
            inquiry_id, site_id, global_cr_id, ad_id, click_session_id, country_code,
            is_qualified_wholesale, qualified_leads_cnt, estimated_order_usd,
            customer_tag, note_text, created_at_gmt, settlement_date_pt
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            inq_id,
            site_id,
            global_cr_id,
            payload.get("ad_id"),
            payload.get("click_session_id"),
            cc,
            is_qual,
            leads_cnt,
            est_usd,
            payload.get("customer_tag") or ("批发大客询盘" if est_usd >= 400 else "批发向询盘"),
            payload.get("note_text"),
            created_at,
            settlement_pt,
        ),
    )
    total_wa = sync_creative_wa_scalar_from_ledger(reg.con, global_cr_id)
    reg.con.commit()
    if run_reconcile:
        reconcile_all_attributions(reg.con, site_id=site_id)
    return {
        "ok": True,
        "inquiry_id": inq_id,
        "site_id": site_id,
        "global_cr_id": global_cr_id,
        "qualified_leads_cnt": leads_cnt,
        "wa_high_intent_leads": total_wa,
        "is_qualified_wholesale": bool(is_qual),
        "estimated_order_usd": est_usd,
        "settlement_date_pt": settlement_pt,
    }


def register_creative_wa_leads(reg: DynamicRegistry, global_cr_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Unified handler for `POST /api/creatives/{global_cr_id}/wa-leads`:
    Always writes granular rows into `whatsapp_inquiries_ledger` and refreshes `creatives_vault.wa_high_intent_leads` via SUM!
    """
    cv = reg.con.execute(
        "SELECT global_cr_id, site_id, target_country FROM creatives_vault WHERE global_cr_id = ?",
        (global_cr_id,),
    ).fetchone()
    if not cv:
        raise ValueError(f"未找到素材: {global_cr_id}")

    sid = str(cv["site_id"])
    cc = str(body.get("country_code") or cv["target_country"] or "US").upper()
    settlement_pt = str(body.get("settlement_date_pt") or today_pt_str())[:10]
    customer_tag = str(body.get("customer_tag") or body.get("customer_tail") or "有效批发询盘").strip()
    note_text = str(body.get("note_text") or body.get("note") or "").strip()
    est_usd = float(body.get("estimated_order_usd") or 0.0)

    # Support both incremental (`qualified_leads_cnt` / `add_leads`) and legacy absolute (`wa_high_intent_leads`) modes
    if body.get("qualified_leads_cnt") is not None or body.get("add_leads") is not None:
        add_cnt = max(1, int(float(body.get("qualified_leads_cnt") or body.get("add_leads") or 1)))
        res = ingest_whatsapp_inquiry(
            reg,
            {
                "site_id": sid,
                "global_cr_id": global_cr_id,
                "country_code": cc,
                "qualified_leads_cnt": add_cnt,
                "estimated_order_usd": est_usd,
                "customer_tag": customer_tag,
                "note_text": note_text or "界面登记有效批发询盘",
                "settlement_date_pt": settlement_pt,
            },
        )
        return {
            "ok": True,
            "inquiry_id": res["inquiry_id"],
            "added_leads_cnt": add_cnt,
            "wa_high_intent_leads": res["wa_high_intent_leads"],
            "settlement_date_pt": settlement_pt,
        }

    # Legacy scalar mode (`{"wa_high_intent_leads": N}`): keep `whatsapp_inquiries_ledger` 100% equal to N!
    target_total = max(0, int(float(body.get("wa_high_intent_leads") or 0)))
    cur_sum = sync_creative_wa_scalar_from_ledger(reg.con, global_cr_id)
    if target_total > cur_sum:
        diff = target_total - cur_sum
        res = ingest_whatsapp_inquiry(
            reg,
            {
                "site_id": sid,
                "global_cr_id": global_cr_id,
                "country_code": cc,
                "qualified_leads_cnt": diff,
                "estimated_order_usd": est_usd,
                "customer_tag": customer_tag,
                "note_text": note_text or "界面同步有效批发询盘人数",
                "settlement_date_pt": settlement_pt,
            },
        )
        return {"ok": True, "inquiry_id": res["inquiry_id"], "wa_high_intent_leads": res["wa_high_intent_leads"], "settlement_date_pt": settlement_pt}
    if target_total < cur_sum:
        reg.con.execute("DELETE FROM whatsapp_inquiries_ledger WHERE global_cr_id = ?", (global_cr_id,))
        if target_total > 0:
            ingest_whatsapp_inquiry(
                reg,
                {
                    "site_id": sid,
                    "global_cr_id": global_cr_id,
                    "country_code": cc,
                    "qualified_leads_cnt": target_total,
                    "estimated_order_usd": est_usd,
                    "customer_tag": customer_tag,
                    "note_text": note_text or "校准有效批发询盘总数",
                    "settlement_date_pt": settlement_pt,
                },
            )
        else:
            sync_creative_wa_scalar_from_ledger(reg.con, global_cr_id)
            reg.con.commit()
    return {"ok": True, "wa_high_intent_leads": target_total, "settlement_date_pt": settlement_pt}


def reconcile_all_attributions(con: sqlite3.Connection, *, site_id: str | None = None) -> dict[str, Any]:
    """Automatic Full-Database Attribution Stitcher (Surgery 5):
    1) Stitch `ad_insights_snapshots.global_cr_id` via `store_reclaimed_ads_map` -> `Cxxxx` in ad/adset/campaign names -> `visitor_profiles_14d.utm_content`.
    2) Stitch `visitor_profiles_14d.global_cr_id` via `store_cr_code` -> `store_reclaimed_ads_map` -> `ad_insights_snapshots.ad_id`.
    3) Stitch `unified_orders.attributed_cr_id` via `cr=Cxxxx` -> WhatsApp `[Ref: site_Cxxxx]` -> `attributed_ad_id` -> 7-day `prob_fingerprint` match;
       genuinely clue-free historical legacy orders are explicitly stamped `UNATTRIBUTED_LEGACY`.
    """
    site_clause = "AND site_id = ?" if site_id else ""
    site_params = [site_id] if site_id else []

    vault_by_site_code: dict[tuple[str, str], str] = {}
    known_global_ids: set[str] = set()
    for r in con.execute(
        """
        SELECT global_cr_id, site_id, store_cr_code
        FROM creatives_vault
        WHERE NOT (lifecycle_state = 'LEGACY_ARCHIVED' AND COALESCE(file_path, '') = 'deleted_by_user')
        """
    ).fetchall():
        gid = str(r["global_cr_id"])
        known_global_ids.add(gid)
        if r["store_cr_code"]:
            vault_by_site_code[(str(r["site_id"]), str(r["store_cr_code"]).upper())] = gid

    reclaimed_map: dict[tuple[str, str], tuple[str, str]] = {}
    for r in con.execute("SELECT site_id, meta_ad_id, reclaimed_cr_code, global_cr_id FROM store_reclaimed_ads_map").fetchall():
        reclaimed_map[(str(r["site_id"]), str(r["meta_ad_id"]).strip())] = (
            str(r["reclaimed_cr_code"]).upper(),
            str(r["global_cr_id"]),
        )

    vis_ad_map: dict[tuple[str, str], str] = {}
    for r in con.execute(
        "SELECT site_id, utm_content, global_cr_id FROM visitor_profiles_14d WHERE utm_content IS NOT NULL AND global_cr_id IS NOT NULL"
    ).fetchall():
        u_ad = str(r["utm_content"]).strip()
        if u_ad and str(r["global_cr_id"]) in known_global_ids:
            vis_ad_map[(str(r["site_id"]), u_ad)] = str(r["global_cr_id"])

    # Ensure `LEGACY_UNBOUND` snapshots never raise missing-Cxxxx wild alarms
    con.execute(
        f"UPDATE ad_insights_snapshots SET is_unregistered_wild = 0 WHERE COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'LEGACY_UNBOUND' AND is_unregistered_wild = 1 {site_clause}",
        site_params,
    )

    stitched_ads = 0
    ad_candidates = con.execute(
        f"""
        SELECT snapshot_id, site_id, ad_id, ad_name, adset_name, campaign_name_raw, country_code, cohort_mode,
               COALESCE(attribution_mode, 'BOUND_VERIFIED') AS attribution_mode
        FROM ad_insights_snapshots
        WHERE (global_cr_id IS NULL OR is_unregistered_wild = 1) {site_clause}
        """,
        site_params,
    ).fetchall()
    for ar in ad_candidates:
        sid = str(ar["site_id"])
        aid = str(ar["ad_id"] or "").strip()
        attr_m = str(ar["attribution_mode"] or "BOUND_VERIFIED").upper()
        matched_gid: str | None = None

        if aid and (sid, aid) in reclaimed_map:
            matched_gid = reclaimed_map[(sid, aid)][1]
        if not matched_gid:
            for txt_field in (ar["ad_name"], ar["adset_name"], ar["campaign_name_raw"]):
                m_c = CR_CODE_FIND_RE.search(str(txt_field or ""))
                if m_c:
                    cand_code = m_c.group(1).upper()
                    if (sid, cand_code) in vault_by_site_code:
                        matched_gid = vault_by_site_code[(sid, cand_code)]
                        break
        if not matched_gid and aid and (sid, aid) in vis_ad_map:
            matched_gid = vis_ad_map[(sid, aid)]

        if matched_gid and matched_gid in known_global_ids:
            if attr_m == "LEGACY_UNBOUND":
                restore_cohort = ar["cohort_mode"] or "legacy_unbound"
            else:
                restore_cohort = (
                    "standard_abo"
                    if (str(ar["cohort_mode"] or "") == "legacy_unverified" and str(ar["country_code"] or "US").upper() in ("US", "PR"))
                    else (ar["cohort_mode"] or "standard_abo")
                )
            con.execute(
                """
                UPDATE ad_insights_snapshots
                SET global_cr_id = ?, is_unregistered_wild = 0, cohort_mode = ?
                WHERE snapshot_id = ?
                """,
                (matched_gid, restore_cohort, ar["snapshot_id"]),
            )
            stitched_ads += 1

    # Build fresh `ad_id -> global_cr_id` lookup from `ad_insights_snapshots`
    snap_ad_map: dict[tuple[str, str], str] = {}
    for r in con.execute(
        "SELECT site_id, ad_id, global_cr_id FROM ad_insights_snapshots WHERE ad_id IS NOT NULL AND ad_id != '' AND global_cr_id IS NOT NULL"
    ).fetchall():
        snap_ad_map[(str(r["site_id"]), str(r["ad_id"]).strip())] = str(r["global_cr_id"])

    stitched_visitors = 0
    vis_candidates = con.execute(
        f"""
        SELECT visit_id, site_id, store_cr_code, utm_content
        FROM visitor_profiles_14d
        WHERE (global_cr_id IS NULL OR store_cr_code IS NULL OR UPPER(store_cr_code) IN ('UNREG', 'UNREGISTERED')) {site_clause}
        """,
        site_params,
    ).fetchall()
    for vr in vis_candidates:
        sid = str(vr["site_id"])
        c_short = str(vr["store_cr_code"] or "").strip().upper()
        u_ad = str(vr["utm_content"] or "").strip()
        matched_gid = None
        matched_code = c_short

        if not is_unregistered_cr_code(c_short):
            matched_gid = vault_by_site_code.get((sid, c_short)) or f"{sid}_{c_short}"
        elif u_ad:
            if (sid, u_ad) in reclaimed_map:
                matched_code, matched_gid = reclaimed_map[(sid, u_ad)]
            elif (sid, u_ad) in snap_ad_map:
                matched_gid = snap_ad_map[(sid, u_ad)]
                matched_code = matched_gid.split("_", 1)[-1]
            else:
                m_c = CR_CODE_FIND_RE.search(u_ad)
                if m_c:
                    matched_code = m_c.group(1).upper()
                    matched_gid = vault_by_site_code.get((sid, matched_code)) or f"{sid}_{matched_code}"

        if matched_gid:
            con.execute(
                "UPDATE visitor_profiles_14d SET store_cr_code = ?, global_cr_id = ? WHERE visit_id = ?",
                (matched_code or matched_gid.split("_", 1)[-1], matched_gid, vr["visit_id"]),
            )
            stitched_visitors += 1

    # Stitch `unified_orders` (`EXACT_PROBE` -> `WA_REF_CODE` -> `RECLAIMED_AD` -> `FINGERPRINT_STITCH` -> `UNATTRIBUTED_LEGACY`)
    stitched_orders = 0
    legacy_marked_orders = 0
    ord_candidates = con.execute(
        f"""
        SELECT order_id, site_id, attributed_cr_id, attributed_ad_id, attribution_method,
               prob_fingerprint, rescue_note, created_at_gmt
        FROM unified_orders
        WHERE (attributed_cr_id IS NULL OR attribution_method IS NULL OR attribution_method IN ('', 'UNATTRIBUTED', 'UNATTRIBUTED_LEGACY'))
          {site_clause}
        """,
        site_params,
    ).fetchall()
    for orow in ord_candidates:
        sid = str(orow["site_id"])
        cur_cid = str(orow["attributed_cr_id"] or "").strip() or None
        aid = str(orow["attributed_ad_id"] or "").strip()
        note = str(orow["rescue_note"] or "")
        fp = str(orow["prob_fingerprint"] or "").strip()
        created_gmt = (
            parse_iso_to_utc(orow["created_at_gmt"]).strftime("%Y-%m-%dT%H:%M:%SZ")
            if orow["created_at_gmt"]
            else utc_now_iso()
        )

        new_cid: str | None = cur_cid
        new_aid: str | None = aid or None
        new_method: str | None = None

        if new_cid:
            new_method = "EXACT_PROBE"
        if not new_cid and note:
            m_q = CR_QUERY_FIND_RE.search(note)
            if m_q:
                ccode = m_q.group(1).upper()
                new_cid = vault_by_site_code.get((sid, ccode)) or f"{sid}_{ccode}"
                new_method = "EXACT_PROBE"
            else:
                m_wa = WA_REF_RE.search(note)
                if m_wa:
                    new_cid = f"{m_wa.group(1)}_{m_wa.group(2).upper()}"
                    new_method = "WA_REF_CODE"
        if not new_cid and aid:
            if (sid, aid) in reclaimed_map:
                new_cid = reclaimed_map[(sid, aid)][1]
                new_method = "RECLAIMED_AD"
            elif (sid, aid) in snap_ad_map:
                new_cid = snap_ad_map[(sid, aid)]
                new_method = "RECLAIMED_AD"
            else:
                m_c = CR_CODE_FIND_RE.search(aid)
                if m_c:
                    ccode = m_c.group(1).upper()
                    new_cid = vault_by_site_code.get((sid, ccode)) or f"{sid}_{ccode}"
                    new_method = "EXACT_PROBE"
        if not new_cid and fp:
            dt_ord = parse_iso_to_utc(created_gmt)
            cutoff_fp = (dt_ord - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
            v_hit = con.execute(
                """
                SELECT global_cr_id, utm_content
                FROM visitor_profiles_14d
                WHERE site_id = ?
                  AND prob_fingerprint = ?
                  AND prob_fingerprint != ''
                  AND global_cr_id IS NOT NULL
                  AND visited_at_gmt BETWEEN ? AND ?
                ORDER BY visited_at_gmt DESC
                LIMIT 1
                """,
                (sid, fp, cutoff_fp, created_gmt),
            ).fetchone()
            if v_hit:
                new_cid = str(v_hit["global_cr_id"])
                new_aid = new_aid or (str(v_hit["utm_content"]) if v_hit["utm_content"] else None)
                new_method = "FINGERPRINT_STITCH"

        if new_cid and new_method:
            if new_cid != cur_cid or new_method != orow["attribution_method"]:
                con.execute(
                    "UPDATE unified_orders SET attributed_cr_id = ?, attributed_ad_id = COALESCE(?, attributed_ad_id), attribution_method = ? WHERE order_id = ?",
                    (new_cid, new_aid, new_method, orow["order_id"]),
                )
                stitched_orders += 1
        else:
            if orow["attribution_method"] != "UNATTRIBUTED_LEGACY":
                con.execute(
                    "UPDATE unified_orders SET attributed_cr_id = NULL, attribution_method = 'UNATTRIBUTED_LEGACY' WHERE order_id = ?",
                    (orow["order_id"],),
                )
                legacy_marked_orders += 1

    # Sync all WA scalars just in case new WA rows arrived
    for r_wa in con.execute("SELECT DISTINCT global_cr_id FROM whatsapp_inquiries_ledger WHERE global_cr_id IS NOT NULL").fetchall():
        sync_creative_wa_scalar_from_ledger(con, str(r_wa["global_cr_id"]))

    con.commit()
    return {
        "ok": True,
        "site_id": site_id,
        "stitched_ad_snapshots": stitched_ads,
        "stitched_visitors": stitched_visitors,
        "stitched_orders": stitched_orders,
        "marked_unattributed_legacy_orders": legacy_marked_orders,
    }


PROFILE_15D_KEYS = (
    "os",
    "model",
    "browser",
    "region",
    "city",
    "timezone",
    "tier",
    "os_version",
    "device",
    "screen",
    "country",
    "isp",
    "ip_type",
    "language",
    "placement",
)


_WP_ATTR_LABELS: dict[str, dict[str, str]] = {
    "hook": {"lab": "检测报告", "price": "价格", "ship": "发货速度", "q": "提问式"},
    "fmt": {"vid": "视频", "video": "视频", "img": "单图", "image": "单图", "car": "轮播", "carousel": "轮播", "ugc": "用户视角"},
    "angle": {"purity": "纯度", "price": "价格", "trust": "信任", "range": "品类齐全"},
    "lang": {"en": "英文", "es": "西班牙文"},
}
_WP_UTM_TEMPLATE = (
    "utm_source={{site_source_name}}&utm_medium=paid&utm_campaign={{campaign.id}}"
    "&utm_term={{adset.id}}&utm_content={{ad.id}}&placement={{placement}}&ad_name={{ad.name}}"
)


def load_methodology_cutover_cfg(con: sqlite3.Connection) -> dict[str, Any]:
    """Load persistent methodology cutover baseline guardrails so retired pre-cutover WP residuals never re-pollute active slots."""
    raw: dict[str, Any] = {}
    try:
        parsed = DynamicRegistry(con).get_hyperparam("methodology_cutover_json", {})
        if isinstance(parsed, dict):
            raw = parsed
    except (sqlite3.Error, ValueError, TypeError):
        raw = {}
    return {
        "cutover_at_gmt": str(raw.get("cutover_at_gmt") or "").strip(),
        "cutover_epoch_ms": int(raw.get("cutover_epoch_ms") or 0),
        "cutover_date_shanghai": str(raw.get("cutover_date_shanghai") or "").strip()[:10],
        "archived_cr_ids": {str(x).strip() for x in (raw.get("archived_cr_ids") or []) if str(x).strip()},
        "ignored_ad_ids": {str(x).strip() for x in (raw.get("ignored_ad_ids") or []) if str(x).strip()},
        "untagged_offset_by_site": raw.get("untagged_offset_by_site") if isinstance(raw.get("untagged_offset_by_site"), dict) else {},
    }


def _ensure_catalog_creative_row(
    con: sqlite3.Connection,
    site_id: str,
    cr_code: str,
    *,
    meta: dict[str, Any] | None = None,
    attribution_mode: str = "BOUND_VERIFIED",
) -> str:
    """Ensure a valid `Cxxxx` creative from WP `creatives_catalog` / `range_board` exists in `creatives_vault`."""
    code = normalize_cr_code_or_unreg(cr_code)
    gid = f"{site_id}_{code}"
    m = meta or {}
    attrs = m.get("attrs") if isinstance(m.get("attrs"), dict) else {}
    raw_hook = str(attrs.get("hook") or m.get("hook_tag") or m.get("hook") or "").strip()
    raw_fmt = str(attrs.get("fmt") or m.get("format_tag") or m.get("fmt") or "").strip()
    raw_angle = str(attrs.get("angle") or m.get("selling_point_tag") or m.get("angle") or "").strip()
    raw_lang = str(attrs.get("lang") or m.get("lang_tag") or m.get("lang") or "").strip()

    hook_t = _WP_ATTR_LABELS["hook"].get(raw_hook.lower(), raw_hook) or "现货库存"
    fmt_t = _WP_ATTR_LABELS["fmt"].get(raw_fmt.lower(), raw_fmt) or "单图"
    angle_t = _WP_ATTR_LABELS["angle"].get(raw_angle.lower(), raw_angle) or "纯度"
    lang_t = _WP_ATTR_LABELS["lang"].get(raw_lang.lower(), raw_lang) or "英文"

    lp_url = str(m.get("landing_url") or "").strip()
    lp_ver = str(m.get("lp_ver") or "").strip()
    raw_thumb_url = str(m.get("thumb_url") or m.get("thumbnail_url") or m.get("image_url") or "").strip()
    thumb_url = upgrade_wp_thumb_to_full_url(raw_thumb_url) or raw_thumb_url
    track_url = str(m.get("tracking_url") or m.get("url") or "").strip()
    note_txt = str(m.get("note") or m.get("store_remark") or "").strip()
    sug_name = str(m.get("suggested_ad_name") or "").strip()
    if not sug_name and (raw_hook or raw_fmt or raw_angle):
        parts_n = [code]
        if raw_hook:
            parts_n.append(f"hook-{raw_hook}")
        if raw_fmt:
            parts_n.append(f"fmt-{raw_fmt}")
        if raw_angle:
            parts_n.append(f"angle-{raw_angle}")
        if raw_lang:
            parts_n.append(f"lang-{raw_lang}")
        sug_name = "_".join(parts_n)

    landing_type = "CATEGORY"
    landing_value = "bestselling"
    if lp_url:
        if "/product/" in lp_url:
            landing_type = "PRODUCT"
            landing_value = lp_url.split("/product/", 1)[1].split("?", 1)[0].strip("/") or "bestselling"
        elif "/product-category/" in lp_url:
            landing_type = "CATEGORY"
            landing_value = lp_url.split("/product-category/", 1)[1].split("?", 1)[0].strip("/") or "bestselling"
        elif "vc_catalog_category=" in lp_url:
            landing_type = "CATEGORY"
            landing_value = lp_url.split("vc_catalog_category=", 1)[1].split("&", 1)[0].strip() or "bestselling"
        elif lp_url.rstrip("/").count("/") <= 2:
            landing_type = "HOME"
            landing_value = ""
        if not track_url:
            ver_q = f"&lp_ver={lp_ver}" if lp_ver else ""
            if "?" in lp_url:
                base_p, qs_p = lp_url.split("?", 1)
                track_url = f"{base_p}?cr={code}&{qs_p}{ver_q}&{_WP_UTM_TEMPLATE}"
            else:
                track_url = f"{lp_url}?cr={code}{ver_q}&{_WP_UTM_TEMPLATE}"

    raw_created = m.get("created_at")
    now = utc_now_iso()
    created_iso = now
    if isinstance(raw_created, (int, float)) and raw_created > 1_000_000_000:
        ts_sec = raw_created / 1000.0 if raw_created > 10_000_000_000 else float(raw_created)
        created_iso = datetime.fromtimestamp(ts_sec, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    elif isinstance(raw_created, str) and raw_created.strip():
        if raw_created.strip().isdigit():
            ts_sec = float(raw_created.strip())
            if ts_sec > 10_000_000_000:
                ts_sec /= 1000.0
            created_iso = datetime.fromtimestamp(ts_sec, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            created_iso = raw_created.strip()

    cutover = load_methodology_cutover_cfg(con)
    is_archived_cutover = gid in cutover["archived_cr_ids"] or (
        bool(cutover["cutover_at_gmt"]) and raw_created is not None and created_iso < cutover["cutover_at_gmt"]
    )

    cat_status = str(m.get("status") or "").strip().lower()
    is_remote_archived = cat_status == "archived"

    existing = con.execute("SELECT global_cr_id, file_md5, lifecycle_state FROM creatives_vault WHERE global_cr_id = ?", (gid,)).fetchone()
    if existing:
        if str(existing["lifecycle_state"] or "").upper() == "LEGACY_ARCHIVED" or gid in cutover["archived_cr_ids"]:
            return gid
        is_catalog_stub = str(existing["file_md5"] or "").startswith("wp_catalog_")
        con.execute(
            """
            UPDATE creatives_vault
            SET hook_tag = CASE WHEN ? = 1 AND ? != '' THEN ? ELSE hook_tag END,
                format_tag = CASE WHEN ? = 1 AND ? != '' THEN ? ELSE format_tag END,
                selling_point_tag = CASE WHEN ? = 1 AND ? != '' THEN ? ELSE selling_point_tag END,
                lang_tag = CASE WHEN ? = 1 AND ? != '' THEN ? ELSE lang_tag END,
                landing_type = CASE WHEN ? = 1 AND ? != '' THEN ? ELSE landing_type END,
                landing_value = CASE WHEN ? = 1 AND ? != '' THEN ? ELSE landing_value END,
                lp_ver = COALESCE(NULLIF(?, ''), lp_ver),
                thumb_url = COALESCE(NULLIF(?, ''), thumb_url),
                tracking_url = COALESCE(NULLIF(tracking_url, ''), NULLIF(?, '')),
                suggested_ad_name = COALESCE(NULLIF(suggested_ad_name, ''), NULLIF(?, '')),
                store_remark = COALESCE(NULLIF(?, ''), store_remark),
                links_vault_archived = CASE WHEN ? = 1 THEN 1 ELSE COALESCE(links_vault_archived, 0) END
            WHERE global_cr_id = ?
            """,
            (
                1 if is_catalog_stub else 0, raw_hook, hook_t,
                1 if is_catalog_stub else 0, raw_fmt, fmt_t,
                1 if is_catalog_stub else 0, raw_angle, angle_t,
                1 if is_catalog_stub else 0, raw_lang, lang_t,
                1 if is_catalog_stub else 0, lp_url, landing_type,
                1 if is_catalog_stub else 0, lp_url, landing_value,
                lp_ver,
                thumb_url,
                track_url,
                sug_name,
                note_txt,
                1 if is_remote_archived else 0,
                gid,
            ),
        )
        return gid

    media_kind = "VIDEO" if raw_fmt.lower() in ("vid", "video") else ("CAROUSEL" if raw_fmt.lower() in ("car", "carousel") else "STATIC_IMAGE")
    init_lc = "LEGACY_ARCHIVED" if is_archived_cutover else "TESTING_ABO"
    init_cohort = "legacy_unbound" if is_archived_cutover else "standard_abo"
    init_attr = "LEGACY_UNBOUND" if is_archived_cutover else normalize_attribution_mode(attribution_mode, default="BOUND_VERIFIED")
    con.execute(
        """
        INSERT OR IGNORE INTO creatives_vault (
            global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
            file_path, file_md5, primary_text, headline_text,
            hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
            store_remark, suggested_ad_name, tracking_url, lp_ver, thumb_url,
            lifecycle_state, cohort_mode, attribution_mode, alpha_score, links_vault_archived, created_at
        ) VALUES (
            ?, ?, ?, 'US', ?, 'SINGLE_IMAGE_VIDEO',
            ?, ?, ?, '',
            ?, ?, ?, ?, ?, ?,
            ?, NULLIF(?, ''), ?, NULLIF(?, ''), NULLIF(?, ''),
            ?, ?, ?, 50.0, ?, ?
        )
        """,
        (
            gid,
            site_id,
            code,
            media_kind,
            thumb_url or "store_catalog",
            f"wp_catalog_{gid}",
            note_txt or f"(独立站同步素材 {code})",
            hook_t,
            fmt_t,
            angle_t,
            lang_t,
            landing_type,
            landing_value,
            note_txt or None,
            sug_name,
            track_url or None,
            lp_ver,
            thumb_url,
            init_lc,
            init_cohort,
            init_attr,
            1 if is_remote_archived else 0,
            created_iso,
        ),
    )
    return gid


def backfill_wp_catalog_hashes_and_hd_media(
    con: sqlite3.Connection,
    root_dir: Path,
    *,
    site_id: str | None = None,
    timeout_sec: float = 8.0,
) -> dict[str, int]:
    """Download full-resolution WP catalog images, compute real MD5 + pHash, and deduplicate exact zero-traffic twins."""
    import httpx

    # Unique index `ux_cv_site_md5_landing` is owned by `app/db/schema.py:init_schema`;
    # never execute live `DROP/CREATE INDEX` DDL inside a 30s WP bridge sync!

    where_sql = "WHERE (file_md5 LIKE 'wp_catalog_%' OR image_phash IS NULL) AND COALESCE(thumb_url, '') LIKE 'http%'"
    params: list[Any] = []
    if site_id:
        where_sql += " AND site_id = ?"
        params.append(site_id)

    rows = con.execute(
        f"""
        SELECT global_cr_id, site_id, store_cr_code, file_path, file_md5, image_phash, thumb_url,
               landing_type, landing_value, lifecycle_state,
               COALESCE(store_visitors_cnt, 0) AS vis_cnt,
               COALESCE(store_valid_visitors_cnt, 0) AS val_vis_cnt,
               COALESCE(store_orders_cnt, 0) AS ord_cnt,
               COALESCE(store_spend_usd, 0.0) AS st_sp
        FROM creatives_vault
        {where_sql}
        ORDER BY COALESCE(store_valid_visitors_cnt, 0) DESC, COALESCE(store_visitors_cnt, 0) DESC, store_cr_code ASC
        """,
        params,
    ).fetchall()

    upgraded = 0
    deduped = 0
    if not rows:
        return {"upgraded": 0, "deduped": 0}

    with httpx.Client(timeout=timeout_sec, follow_redirects=True, headers={"User-Agent": "AdBrainMediaSync/3.4"}) as client:
        for r in rows:
            raw_tu = str(r["thumb_url"] or "").strip()
            low_tu = raw_tu.lower()
            if any(skip_dom in low_tu for skip_dom in (".example.com", ".invalid", ".test", "localhost", "127.0.0.1")):
                continue
            full_tu = upgrade_wp_thumb_to_full_url(raw_tu)
            img_bytes: bytes | None = None
            chosen_url = full_tu
            for cand_u in ([full_tu, raw_tu] if full_tu != raw_tu else [raw_tu]):
                if not cand_u:
                    continue
                try:
                    resp = client.get(cand_u)
                    if resp.status_code == 200 and resp.content:
                        img_bytes = resp.content
                        chosen_url = cand_u
                        break
                except Exception:
                    continue
            if not img_bytes:
                continue
            try:
                ext = validate_raster_image_upload(img_bytes, Path(chosen_url.split("?", 1)[0]).name)
            except ValueError:
                continue

            md5_hex, phash_hex = compute_bytes_md5_and_phash(img_bytes)
            sid = str(r["site_id"])
            code = str(r["store_cr_code"] or r["global_cr_id"]).strip()
            rel_path = Path("data") / "uploads" / sid / f"wp_{code}_{md5_hex[:8]}{ext}"
            abs_path = (root_dir / rel_path).resolve()
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            if not abs_path.exists():
                abs_path.write_bytes(img_bytes)

            # Check if another active creative on the same site already holds `(site_id, md5_hex, landing_type, landing_value)`
            gid = str(r["global_cr_id"])
            my_activity = float(r["val_vis_cnt"] or 0) + float(r["vis_cnt"] or 0) + float(r["ord_cnt"] or 0) * 20.0 + float(r["st_sp"] or 0.0)
            sp_row = con.execute("SELECT COALESCE(SUM(spend_usd), 0) AS s FROM ad_insights_snapshots WHERE global_cr_id = ?", (gid,)).fetchone()
            my_activity += float(sp_row["s"] or 0.0) if sp_row else 0.0

            clash_rows = con.execute(
                """
                SELECT global_cr_id, lifecycle_state,
                       COALESCE(store_visitors_cnt, 0) AS vis_cnt,
                       COALESCE(store_valid_visitors_cnt, 0) AS val_vis_cnt,
                       COALESCE(store_orders_cnt, 0) AS ord_cnt,
                       COALESCE(store_spend_usd, 0.0) AS st_sp
                FROM creatives_vault
                WHERE site_id = ? AND file_md5 = ? AND landing_type = ? AND landing_value = ?
                  AND global_cr_id <> ?
                  AND lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED')
                """,
                (sid, md5_hex, r["landing_type"], r["landing_value"], gid),
            ).fetchall()

            target_state = str(r["lifecycle_state"] or "TESTING_ABO")
            for cr_clash in clash_rows:
                c_gid = str(cr_clash["global_cr_id"])
                c_sp_row = con.execute("SELECT COALESCE(SUM(spend_usd), 0) AS s FROM ad_insights_snapshots WHERE global_cr_id = ?", (c_gid,)).fetchone()
                c_act = (
                    float(cr_clash["val_vis_cnt"] or 0)
                    + float(cr_clash["vis_cnt"] or 0)
                    + float(cr_clash["ord_cnt"] or 0) * 20.0
                    + float(cr_clash["st_sp"] or 0.0)
                    + (float(c_sp_row["s"] or 0.0) if c_sp_row else 0.0)
                )
                if my_activity > c_act:
                    con.execute("UPDATE creatives_vault SET lifecycle_state = 'ARCHIVED_DUP' WHERE global_cr_id = ?", (c_gid,))
                    deduped += 1
                else:
                    target_state = "ARCHIVED_DUP"
                    deduped += 1

            con.execute(
                """
                UPDATE creatives_vault
                SET file_path = ?,
                    file_md5 = ?,
                    image_phash = ?,
                    thumb_url = ?,
                    lifecycle_state = ?
                WHERE global_cr_id = ?
                """,
                (str(rel_path).replace("\\", "/"), md5_hex, phash_hex, chosen_url, target_state, gid),
            )
            upgraded += 1

    if upgraded or deduped:
        con.commit()
    return {"upgraded": upgraded, "deduped": deduped}


def _parse_bridge_board_row(raw: dict[str, Any], *, cr_hint: str = "") -> dict[str, Any]:
    """Normalize one `range_board` / `rows` / `daily_rows` entry from WP `AdBrain_Bridge` or `Creatives\\Export`."""
    cr_raw = cr_hint or raw.get("cr_code") or raw.get("cr") or raw.get("code") or raw.get("store_cr_code") or ""
    cr_norm = normalize_cr_code_or_unreg(cr_raw)
    intent_obj = raw.get("intent") if isinstance(raw.get("intent"), dict) else {}

    def _int_any(*keys: str, sub: dict[str, Any] | None = None) -> int:
        src = sub if sub is not None else raw
        for k in keys:
            if k in src and src[k] is not None and str(src[k]).strip() != "":
                return max(0, int(round(parse_float(src[k], default=0.0))))
        return 0

    intent_high = _int_any("high", "intent_high", sub=intent_obj) if intent_obj else _int_any("intent_high", "high_intent")
    intent_mid = _int_any("mid", "medium", "intent_mid", sub=intent_obj) if intent_obj else _int_any("intent_mid", "mid_intent")
    intent_low = _int_any("low", "intent_low", sub=intent_obj) if intent_obj else _int_any("intent_low", "low_intent")
    intent_invalid = _int_any("invalid", "intent_invalid", sub=intent_obj) if intent_obj else _int_any("intent_invalid", "invalid_intent")

    visitors = _int_any("visitors", "paid_visitors", "total_visitors")
    valid_visitors = _int_any("valid_visitors", "clean_visitors", "valid_visits")
    if valid_visitors == 0 and visitors > 0 and "valid_visitors" not in raw and "clean_visitors" not in raw:
        valid_visitors = max(0, visitors - intent_invalid)
    if visitors == 0 and valid_visitors > 0:
        visitors = valid_visitors + intent_invalid

    view_content = _int_any("view_content", "vc", "product_views")
    add_to_cart = _int_any("add_to_cart", "atc", "cart", "adds_to_cart")
    checkout = _int_any("checkout", "checkouts", "ic", "initiate_checkout", "checkouts_initiated")
    add_address = _int_any("add_address", "address", "shipping_address")
    add_shipping = _int_any("add_shipping", "shipping", "shipping_method")
    add_payment_info = _int_any("add_payment_info", "payment_info", "add_payment")
    cashier = _int_any("cashier", "cashier_count", "stage4", "stage_4", "entered_cashier")
    orders = _int_any("orders", "paid_orders", "purchases", "orders_count")
    clicks = _int_any("clicks", "link_clicks", "outbound_clicks")
    impressions = _int_any("impressions", "impr")

    raw_events = raw.get("events") if isinstance(raw.get("events"), dict) else {}
    events: dict[str, int] = {}
    if raw_events:
        for ek in ("view_content", "add_to_cart", "checkout", "add_address", "add_shipping", "add_payment_info", "cashier", "orders"):
            if ek in raw_events and raw_events[ek] is not None and str(raw_events[ek]).strip() != "":
                events[ek] = max(0, int(round(parse_float(raw_events[ek], default=0.0))))

    spend_usd = _cents_or_usd(raw, ("spend_cents", "ad_spend_cents"), ("spend_usd", "spend"), default=0.0)
    sales_usd = _cents_or_usd(raw, ("sales_cents", "revenue_cents", "subtotal_cents", "net_sales_cents"), ("sales_usd", "sales", "revenue_usd"), default=0.0)
    date_str = str(raw.get("date") or raw.get("day") or raw.get("settlement_date_pt") or "").strip()[:10]
    lp_ver = str(raw.get("lp_ver") or "").strip()

    beh_raw = raw.get("behavior") if isinstance(raw.get("behavior"), dict) else {}
    behavior: dict[str, float] = {}
    if beh_raw.get("avg_dwell_s") is not None:
        behavior["avg_dwell_s"] = round(max(0.0, parse_float(beh_raw.get("avg_dwell_s"), default=0.0)), 1)
    if beh_raw.get("avg_pv") is not None:
        behavior["avg_pv"] = round(max(0.0, parse_float(beh_raw.get("avg_pv"), default=0.0)), 2)
    if beh_raw.get("scroll_75_share") is not None:
        s75 = parse_float(beh_raw.get("scroll_75_share"), default=0.0)
        behavior["scroll_75_share"] = round(s75 / 100.0 if s75 > 1.0 else max(0.0, s75), 4)

    return {
        "cr_code": cr_norm,
        "date": date_str,
        "lp_ver": lp_ver,
        "visitors": visitors,
        "valid_visitors": valid_visitors,
        "intent_high": intent_high,
        "intent_mid": intent_mid,
        "intent_low": intent_low,
        "intent_invalid": intent_invalid,
        "view_content": view_content,
        "add_to_cart": add_to_cart,
        "checkout": checkout,
        "add_address": add_address,
        "add_shipping": add_shipping,
        "add_payment_info": add_payment_info,
        "cashier": cashier,
        "orders": orders,
        "events": events,
        "clicks": clicks,
        "impressions": impressions,
        "spend_usd": spend_usd,
        "sales_usd": sales_usd,
        "behavior": behavior,
    }


def _normalize_profile_15d(raw_prof: dict[str, Any]) -> dict[str, Any]:
    """Normalize a per-creative 15-dim aggregated profile object from WP `peptide-core 0.34.13`
    (supporting both `{total: {...}, dims: {os: [{value, label, visitors, share, mid_high, carted, checkout, paid, ...}]}}`
    and flat `{os: {...}}` checkpoints).
    """
    out: dict[str, Any] = {}
    dim_src = raw_prof.get("dims") if isinstance(raw_prof.get("dims"), dict) else raw_prof
    tot_src = raw_prof.get("total") if isinstance(raw_prof.get("total"), dict) else {}

    alias_map = {
        "os": ("os", "os_name"),
        "model": ("model", "device_model"),
        "browser": ("browser", "browser_name"),
        "region": ("region", "state", "region_state"),
        "city": ("city", "city_name"),
        "timezone": ("timezone", "tz", "timezone_str"),
        "tier": ("tier", "device_tier", "hardware_tier"),
        "os_version": ("os_version", "os_ver"),
        "device": ("device", "device_type"),
        "screen": ("screen", "screen_resolution"),
        "country": ("country", "country_code"),
        "isp": ("isp", "isp_name"),
        "ip_type": ("ip_type",),
        "language": ("language", "lang", "browser_lang"),
        "placement": ("placement",),
        "source": ("source", "utm_source"),
        "hour": ("hour", "hours"),
    }
    slice_funnels: dict[str, list[dict[str, Any]]] = {}
    for key, cands in alias_map.items():
        val = None
        for c in cands:
            if c in dim_src and dim_src[c] is not None:
                val = dim_src[c]
                break
        if isinstance(val, dict):
            out[key] = {str(k): round(parse_float(v, default=0.0), 4) for k, v in val.items() if str(k).strip()}
        elif isinstance(val, list):
            dist: dict[str, float] = {}
            rich_list: list[dict[str, Any]] = []
            for item in val:
                if isinstance(item, dict):
                    lbl = str(item.get("label") or item.get("value") or item.get("name") or item.get("key") or "").strip()
                    cnt_raw = (
                        item.get("visitors")
                        if item.get("visitors") is not None
                        else (item.get("count") if item.get("count") is not None else item.get("share"))
                    )
                    cnt = parse_float(cnt_raw, default=0.0)
                    if lbl:
                        dist[lbl] = round(cnt, 4)
                    if "visitors" in item and ("mid_high" in item or "carted" in item or "checkout" in item):
                        rich_list.append(
                            {
                                "value": str(item.get("value") or lbl),
                                "label": lbl,
                                "visitors": int(parse_float(item.get("visitors"), default=0.0)),
                                "valid": int(parse_float(item.get("valid"), default=0.0)),
                                "mid_high": int(parse_float(item.get("mid_high"), default=0.0)),
                                "carted": int(parse_float(item.get("carted"), default=0.0)),
                                "checkout": int(parse_float(item.get("checkout"), default=0.0)),
                                "orders": int(parse_float(item.get("orders"), default=0.0)),
                                "dwell_s": round(parse_float(item.get("dwell_s"), default=0.0), 1),
                                "bad_ip_rate": round(parse_float(item.get("bad_ip_rate"), default=0.0), 4),
                            }
                        )
            if dist:
                out[key] = dist
            if rich_list:
                slice_funnels[key] = rich_list[:12]

    if slice_funnels:
        out["slice_funnels"] = slice_funnels

    beh_sub = raw_prof.get("behavior") if isinstance(raw_prof.get("behavior"), dict) else {}
    dwell = raw_prof.get("avg_dwell_s")
    if dwell is None:
        for cand_d in (raw_prof.get("avg_dwell_sec"), raw_prof.get("dwell_avg_s"), beh_sub.get("avg_dwell_s"), tot_src.get("dwell_s")):
            if cand_d is not None:
                dwell = cand_d
                break
    if dwell is not None:
        out["avg_dwell_s"] = round(max(0.0, parse_float(dwell, default=0.0)), 1)

    avg_pv = raw_prof.get("avg_pv")
    if avg_pv is None:
        for cand_p in (raw_prof.get("avg_page_views"), beh_sub.get("avg_pv"), tot_src.get("pv_avg")):
            if cand_p is not None:
                avg_pv = cand_p
                break
    if avg_pv is not None:
        out["avg_pv"] = round(max(0.0, parse_float(avg_pv, default=0.0)), 2)

    scroll75 = raw_prof.get("scroll_75_share")
    if scroll75 is None:
        for cand_s in (raw_prof.get("scroll75_share"), raw_prof.get("deep_scroll_share"), beh_sub.get("scroll_75_share"), tot_src.get("scroll75_rate")):
            if cand_s is not None:
                scroll75 = cand_s
                break
    if scroll75 is not None:
        s_val = parse_float(scroll75, default=0.0)
        out["scroll_75_share"] = round(s_val / 100.0 if s_val > 1.0 else max(0.0, s_val), 4)

    if tot_src.get("bad_ip_rate") is not None:
        out["bad_ip_rate"] = round(max(0.0, parse_float(tot_src.get("bad_ip_rate"), default=0.0)), 4)
    if tot_src.get("invalid_rate") is not None:
        out["invalid_rate"] = round(max(0.0, parse_float(tot_src.get("invalid_rate"), default=0.0)), 4)
    return out


IGNORED_UNREG_ADS_PARAM_KEY = "ignored_unreg_ads_by_site"

_CAMPAIGN_KNOWN_TOKENS = (
    "abo", "cbo", "single", "video", "carousel", "sales", "catalog",
    "test", "scale", "winner", "copy", "retarget", "broad", "us_", "pr_",
    "_us", "_pr", "c00", "c01", "c02", "c03", "c04", "c05",
)


def load_ignored_unreg_ads_map(con: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    raw = DynamicRegistry(con).get_hyperparam(IGNORED_UNREG_ADS_PARAM_KEY, {})
    if not isinstance(raw, dict):
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    for sid, items in raw.items():
        if not isinstance(items, list):
            continue
        clean_list: list[dict[str, Any]] = []
        seen: set[str] = set()
        for it in items:
            if not isinstance(it, dict):
                continue
            aid = str(it.get("ad_id") or "").strip()
            if not aid or aid in seen:
                continue
            seen.add(aid)
            clean_list.append(
                {
                    "ad_id": aid,
                    "ad_name": str(it.get("ad_name") or "").strip()[:160],
                    "reason_cn": str(it.get("reason_cn") or "用户标记为爬虫/噪音忽略").strip()[:160],
                    "ignored_by": str(it.get("ignored_by") or "").strip(),
                    "ignored_at": str(it.get("ignored_at") or "").strip(),
                }
            )
        if clean_list:
            out[str(sid)] = clean_list
    return out


def classify_unreg_ad_signal(
    item: dict[str, Any],
    *,
    csv_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify an unregistered/missing-param ad into `ACTION_REQUIRED` vs `SUSPECTED_NOISE`
    using objective traffic/spend/CSV/ID signals so buyers immediately know what to do.
    """
    ad_id = str(item.get("ad_id") or "").strip()
    ad_name = str(item.get("ad_name") or "").strip()
    in_meta_csv = bool(csv_meta)
    csv_spend = round(float(csv_meta.get("spend_usd") or 0.0), 2) if csv_meta else 0.0
    csv_clicks = int(csv_meta.get("clicks") or 0) if csv_meta else 0
    item_spend = round(float(item.get("spend_usd") or 0.0), 2)
    eff_spend = max(item_spend, csv_spend)
    eff_clicks = max(int(item.get("clicks") or 0), csv_clicks)
    eff_visitors = int(item.get("visitors") or 0)

    fs_ms = int(item.get("first_seen_ms") or 0)
    ls_ms = int(item.get("last_seen_ms") or 0)
    seen_span_sec = max(0, (ls_ms - fs_ms) // 1000) if (fs_ms > 0 and ls_ms >= fs_ms) else 0
    is_meta_prefix = bool(re.match(r"^(1202|238|6\d{2})\d{10,18}$", ad_id))

    # Detect random high-entropy bot/crawler probe strings like `dHG_YD_LKJ_W4152_rAInAtZrmNH_2550`
    name_low = ad_name.lower()
    has_cjk = bool(re.search(r"[\u4e00-\u9fff]", ad_name))
    has_known_tok = any(tok in name_low for tok in _CAMPAIGN_KNOWN_TOKENS)
    parts = [p for p in ad_name.split("_") if p]
    mixed_case_parts = sum(1 for p in parts if any(c.islower() for c in p) and any(c.isupper() for c in p))
    looks_gibberish = bool(
        ad_name
        and not has_cjk
        and not has_known_tok
        and len(parts) >= 4
        and mixed_case_parts >= 2
    )

    if in_meta_csv or eff_spend > 0 or eff_visitors >= 1 or eff_clicks >= 1 or seen_span_sec >= 60:
        triage_level = "ACTION_REQUIRED"
        triage_badge = "⚠️ 真实漏参·待归位"
        if eff_spend > 0:
            triage_reason = f"已在 Meta 产生花费 ${eff_spend:.2f}（点击 {eff_clicks}），但落地页缺少 ?cr=Cxxxx 编号；请立即点「归到这个素材」或「补传素材」找回归因"
        elif eff_visitors >= 1:
            triage_reason = f"已带来 {eff_visitors} 位真实进站访客，但链接缺少 ?cr=Cxxxx 编号；请立即归位以免后续订单无法归因到素材"
        elif eff_clicks >= 1:
            triage_reason = f"已产生 {eff_clicks} 次点击但未识别素材编号；请核对落地页链接并归位到对应素材"
        else:
            triage_reason = "多次持续捕获到该广告访问且缺少 ?cr= 编号，请核对是否为在投广告后归位"
    else:
        triage_level = "SUSPECTED_NOISE"
        if (ad_id.isdigit() and len(ad_id) >= 12 and not is_meta_prefix) or looks_gibberish:
            triage_badge = "🤖 疑似审核爬虫/探测噪音"
            triage_reason = "0 花费、0 有效访客、未出现在 Meta 报表，且仅单次触发非 Meta 常规 ID/乱码广告名（常见于审核爬虫或反斗篷探测）；切勿误绑到真素材，建议直接点「忽略噪音」"
        else:
            triage_badge = "⚪ 0 流量一次性记录"
            triage_reason = "0 花费、0 有效访客、未在 Meta 报表出现，仅单次捕获到该 ID；暂无需归位，可直接忽略"

    enriched = dict(item)
    enriched["clicks"] = eff_clicks
    enriched["visitors"] = eff_visitors
    enriched["spend_usd"] = eff_spend if eff_spend > 0 else item.get("spend_usd")
    enriched["in_meta_csv"] = in_meta_csv
    enriched["csv_spend_usd"] = csv_spend
    enriched["csv_clicks"] = csv_clicks
    enriched["seen_span_sec"] = seen_span_sec
    enriched["triage_level"] = triage_level
    enriched["triage_badge_cn"] = triage_badge
    enriched["triage_reason_cn"] = triage_reason
    return enriched


def enrich_site_bridge_alerts(con: sqlite3.Connection, site_id: str, alerts_obj: dict[str, Any] | None) -> dict[str, Any]:
    """Enrich a site's `bridge_alerts` object with CSV cross-checks, noise triage labels, and persistent user-ignored filtering."""
    out = dict(alerts_obj) if isinstance(alerts_obj, dict) else {}
    ignored_map = load_ignored_unreg_ads_map(con)
    site_ignored = ignored_map.get(site_id, [])
    ignored_id_set = {x["ad_id"] for x in site_ignored if x.get("ad_id")}

    # Collect candidate ad_ids to cross-check against local canonical Meta CSV snapshots
    raw_unreg = [dict(x) for x in (out.get("unregistered_ads") or []) if isinstance(x, dict)]
    raw_missing = [dict(x) for x in (out.get("missing_param_ads") or []) if isinstance(x, dict)]
    cand_ids = sorted(
        {
            str(x.get("ad_id") or "").strip()
            for x in (raw_unreg + raw_missing)
            if str(x.get("ad_id") or "").strip()
        }
    )
    csv_lookup: dict[str, dict[str, Any]] = {}
    if cand_ids:
        ph = ",".join("?" * len(cand_ids))
        for r in con.execute(
            f"""
            SELECT ad_id,
                   COALESCE(SUM(spend_usd), 0) AS sp,
                   COALESCE(SUM(COALESCE(outbound_clicks, link_clicks, 0)), 0) AS clk
            FROM v_ad_canonical_latest
            WHERE site_id = ? AND ad_id IN ({ph})
            GROUP BY ad_id
            """,
            [site_id, *cand_ids],
        ).fetchall():
            csv_lookup[str(r["ad_id"])] = {
                "spend_usd": float(r["sp"] or 0.0),
                "clicks": int(r["clk"] or 0),
            }

    ignored_unreg_visitors = 0
    clean_unreg: list[dict[str, Any]] = []
    for it in raw_unreg:
        aid = str(it.get("ad_id") or "").strip()
        if aid and aid in ignored_id_set:
            ignored_unreg_visitors += max(0, int(it.get("visitors") or 0))
            continue
        clean_unreg.append(classify_unreg_ad_signal(it, csv_meta=csv_lookup.get(aid)))

    if ignored_unreg_visitors > 0:
        out["unreg_visitors"] = max(0, int(out.get("unreg_visitors") or 0) - ignored_unreg_visitors)

    clean_missing: list[dict[str, Any]] = []
    for it in raw_missing:
        aid = str(it.get("ad_id") or "").strip()
        if aid and aid in ignored_id_set:
            continue
        clean_missing.append(classify_unreg_ad_signal(it, csv_meta=csv_lookup.get(aid)))

    actionable_unreg_only = sum(1 for x in clean_unreg if x.get("triage_level") == "ACTION_REQUIRED") + (
        1 if (int(out.get("unreg_visitors") or 0) > 0 and not clean_unreg) else 0
    )
    actionable_missing_only = sum(1 for x in clean_missing if x.get("triage_level") == "ACTION_REQUIRED")
    noise_unreg_only = sum(1 for x in clean_unreg if x.get("triage_level") != "ACTION_REQUIRED")
    noise_missing_only = sum(1 for x in clean_missing if x.get("triage_level") != "ACTION_REQUIRED")
    actionable_cnt = actionable_unreg_only + actionable_missing_only
    noise_cnt = noise_unreg_only + noise_missing_only

    out["unregistered_ads"] = clean_unreg
    out["missing_param_ads"] = clean_missing
    out["raw_unreg_ads_count"] = len(clean_unreg) + (1 if (int(out.get("unreg_visitors") or 0) > 0 and not clean_unreg) else 0)
    out["unreg_ads_count"] = actionable_unreg_only
    out["missing_param_ads_count"] = actionable_missing_only
    out["actionable_unreg_ads_count"] = actionable_unreg_only
    out["actionable_missing_param_ads_count"] = actionable_missing_only
    out["actionable_unreg_count"] = actionable_cnt
    out["noise_unreg_count"] = noise_cnt
    out["has_actionable_alert"] = bool(
        actionable_unreg_only > 0 or actionable_missing_only > 0 or bool(out.get("untagged_alert"))
    )
    out["ignored_unreg_ads"] = site_ignored
    return out


def ignore_unreg_ad(
    con: sqlite3.Connection,
    *,
    site_id: str,
    ad_id: str,
    ad_name: str = "",
    reason_cn: str = "用户标记为爬虫/探测噪音忽略",
    user_id: str | None = None,
) -> dict[str, Any]:
    clean_aid = str(ad_id or "").strip()
    if not clean_aid:
        raise ValueError("缺少要忽略的广告编号 ad_id")
    reg = DynamicRegistry(con)
    ignored_map = load_ignored_unreg_ads_map(con)
    cur_list = [x for x in ignored_map.get(site_id, []) if x.get("ad_id") != clean_aid]
    cur_list.insert(
        0,
        {
            "ad_id": clean_aid,
            "ad_name": str(ad_name or "").strip()[:160],
            "reason_cn": str(reason_cn or "用户标记为爬虫/探测噪音忽略").strip()[:160],
            "ignored_by": str(user_id or "").strip(),
            "ignored_at": utc_now_iso(),
        },
    )
    ignored_map[site_id] = cur_list[:200]
    reg.set_hyperparam(
        IGNORED_UNREG_ADS_PARAM_KEY,
        ignored_map,
        "各站点用户主动忽略的爬虫/噪音未登记广告名单",
    )
    # Immediately prune from cached `sites.bridge_alerts_json` so UI reflects instantly
    row = con.execute("SELECT bridge_alerts_json FROM sites WHERE site_id = ?", (site_id,)).fetchone()
    if row and row["bridge_alerts_json"]:
        try:
            alerts = json.loads(row["bridge_alerts_json"])
            if isinstance(alerts, dict):
                enriched = enrich_site_bridge_alerts(con, site_id, alerts)
                con.execute(
                    "UPDATE sites SET bridge_alerts_json = ? WHERE site_id = ?",
                    (json.dumps(enriched, ensure_ascii=False), site_id),
                )
        except ValueError:
            pass
    con.commit()
    return {"ok": True, "site_id": site_id, "ignored_ad_id": clean_aid, "ignored_unreg_ads": ignored_map[site_id]}


def restore_ignored_unreg_ad(
    con: sqlite3.Connection,
    *,
    site_id: str,
    ad_id: str,
) -> dict[str, Any]:
    clean_aid = str(ad_id or "").strip()
    if not clean_aid:
        raise ValueError("缺少要恢复的广告编号 ad_id")
    reg = DynamicRegistry(con)
    ignored_map = load_ignored_unreg_ads_map(con)
    cur_list = ignored_map.get(site_id, [])
    restored_entry = next((x for x in cur_list if x.get("ad_id") == clean_aid), None)
    next_list = [x for x in cur_list if x.get("ad_id") != clean_aid]
    if next_list:
        ignored_map[site_id] = next_list
    else:
        ignored_map.pop(site_id, None)
    reg.set_hyperparam(
        IGNORED_UNREG_ADS_PARAM_KEY,
        ignored_map,
        "各站点用户主动忽略的爬虫/噪音未登记广告名单",
    )
    # Also re-insert into cached `sites.bridge_alerts_json` if restored so it reappears immediately before next pull
    if restored_entry:
        row = con.execute("SELECT bridge_alerts_json FROM sites WHERE site_id = ?", (site_id,)).fetchone()
        if row and row["bridge_alerts_json"]:
            try:
                alerts = json.loads(row["bridge_alerts_json"])
                if isinstance(alerts, dict):
                    u_list = [x for x in (alerts.get("unregistered_ads") or []) if isinstance(x, dict)]
                    if not any(str(x.get("ad_id") or "") == clean_aid for x in u_list):
                        u_list.insert(
                            0,
                            {
                                "ad_id": clean_aid,
                                "ad_name": restored_entry.get("ad_name") or clean_aid,
                                "clicks": 0,
                                "visitors": 0,
                                "first_seen_ms": None,
                                "last_seen_ms": None,
                                "reason_cn": "已从忽略列表恢复",
                            },
                        )
                    alerts["unregistered_ads"] = u_list
                    enriched = enrich_site_bridge_alerts(con, site_id, alerts)
                    con.execute(
                        "UPDATE sites SET bridge_alerts_json = ? WHERE site_id = ?",
                        (json.dumps(enriched, ensure_ascii=False), site_id),
                    )
            except ValueError:
                pass
    con.commit()
    return {"ok": True, "site_id": site_id, "restored_ad_id": clean_aid, "ignored_unreg_ads": next_list}


def _sanitize_alert_ad_item(it: Any) -> dict[str, Any] | None:
    """Keep strictly technical/non-financial fields on missing-param/UNREG alerts (safe for TECH RBAC)."""
    if isinstance(it, str):
        s = it.strip()
        return {"ad_id": s, "ad_name": s} if s else None
    if not isinstance(it, dict):
        return None
    ad_id = str(it.get("ad_id") or it.get("meta_ad_id") or it.get("utm_content") or "").strip()
    ad_name = str(it.get("ad_name") or it.get("meta_ad_name") or it.get("campaign_name") or ad_id).strip()
    if not ad_id and not ad_name:
        return None
    first_ms = int(parse_float(it.get("first_seen_ms") or 0, default=0.0))
    last_ms = int(parse_float(it.get("last_seen_ms") or 0, default=0.0))
    spend_cents = parse_float(it.get("spend_cents"), default=0.0)
    spend_usd = round(spend_cents / 100.0, 2) if spend_cents > 0 else round(parse_float(it.get("spend_usd"), default=0.0), 2)
    return {
        "ad_id": ad_id,
        "ad_name": ad_name,
        "clicks": max(0, int(parse_float(it.get("clicks") or it.get("link_clicks"), default=0.0))),
        "visitors": max(0, int(parse_float(it.get("visitors") or it.get("tagged_visitors"), default=0.0))),
        "spend_usd": spend_usd if spend_usd > 0 else None,
        "first_seen_ms": first_ms if first_ms > 0 else None,
        "last_seen_ms": last_ms if last_ms > 0 else (first_ms if first_ms > 0 else None),
        "reason_cn": str(it.get("reason") or it.get("reason_cn") or "未带参或未登记素材").strip()[:120],
    }


def _unwrap_checkpoint_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Unwrap `Creatives\\Export` (`format: 1`, `range`/`current_version`/`all`) or `Daily_Report` JSON into unified keys."""
    if not isinstance(payload, dict):
        return {}
    out = dict(payload)
    # Detect `Creatives\Export` checkpoint format (`format == 1` or nested `range`/`current_version`/`all` scopes)
    scope_block: dict[str, Any] | None = None
    for scope_key in ("range", "current_version", "all"):
        cand = payload.get(scope_key)
        if isinstance(cand, dict) and any(k in cand for k in ("rows", "range_board", "daily_rows", "profiles", "creatives")):
            scope_block = cand
            break
    if scope_block:
        for k in ("rows", "range_board", "daily_rows", "profiles", "creatives_catalog", "ads_map", "orders_ledger", "orders", "unregistered_ads", "missing_param_ads", "untagged_visitors", "from", "to", "mode"):
            if k not in out or not out.get(k):
                if k in scope_block and scope_block[k] is not None:
                    out[k] = scope_block[k]
    return out


def ingest_store_bridge_payload(
    reg: DynamicRegistry,
    site_id: str,
    payload: dict[str, Any],
    *,
    attribution_mode: str | None = None,
) -> dict[str, Any]:
    """Ingest WordPress `peptide-core` `AdBrain_Bridge` `/pull` JSON, `Creatives\\Export` v1 JSON,
    `Daily_Report` (`report-sample.json`), or legacy session lists, then run `reconcile_all_attributions(con)`.
    """
    sid = str(site_id).strip()
    now = utc_now_iso()
    norm_payload = _unwrap_checkpoint_payload(payload if isinstance(payload, dict) else {})
    eff_bridge_attr = normalize_attribution_mode(attribution_mode or norm_payload.get("attribution_mode"), default="BOUND_VERIFIED")
    store_tz = str(norm_payload.get("store_timezone") or "").strip()
    applied_tz = str(norm_payload.get("applied_timezone") or "").strip()
    eff_daily_tz = applied_tz or store_tz or ""
    if store_tz:
        try:
            reg.con.execute(
                "UPDATE sites SET store_timezone = ? WHERE site_id = ? AND COALESCE(store_timezone, '') != ?",
                (store_tz[:64], sid, store_tz[:64]),
            )
        except sqlite3.Error:
            pass

    # 0) `creatives_catalog` -> auto-align & backfill WP-created `Cxxxx` creatives (zero orphan codes!)
    catalog_synced = 0
    raw_catalog = norm_payload.get("creatives_catalog") or norm_payload.get("catalog") or []
    catalog_items: list[tuple[str, dict[str, Any]]] = []
    if isinstance(raw_catalog, dict):
        for k, v in raw_catalog.items():
            if isinstance(v, dict):
                catalog_items.append((str(k), v))
    elif isinstance(raw_catalog, list):
        for v in raw_catalog:
            if isinstance(v, dict):
                c = str(v.get("code") or v.get("cr_code") or v.get("cr") or "").strip()
                if c:
                    catalog_items.append((c, v))
    for c_code, c_meta in catalog_items:
        if is_unregistered_cr_code(c_code) or is_aggregate_total_token(c_code):
            continue
        _ensure_catalog_creative_row(reg.con, sid, c_code, meta=c_meta, attribution_mode=eff_bridge_attr)
        catalog_synced += 1

    cutover = load_methodology_cutover_cfg(reg.con)
    archived_crs = cutover["archived_cr_ids"]
    ignored_ads = cutover["ignored_ad_ids"]
    cutover_ms = cutover["cutover_epoch_ms"]
    cutover_sh_date = cutover["cutover_date_shanghai"]

    # 1) `ads_map` / `reclaimed_ads` (`peptide-core 0.34.13` uses `"code": "C0123"`)
    ads_map = norm_payload.get("ads_map") or norm_payload.get("reclaimed_ads") or []
    reclaimed_cnt = 0
    if isinstance(ads_map, dict):
        ads_map = [
            {
                "ad_id": k,
                "code": v if isinstance(v, str) else ((v.get("code") or v.get("cr_code")) if isinstance(v, dict) else ""),
            }
            for k, v in ads_map.items()
        ]
    for am in (ads_map if isinstance(ads_map, list) else []):
        if not isinstance(am, dict):
            continue
        ad_id = str(am.get("ad_id") or am.get("meta_ad_id") or "").strip()
        cr_code = normalize_cr_code_or_unreg(
            am.get("code") or am.get("cr_code") or am.get("cr") or am.get("reclaimed_cr_code") or ""
        )
        if not ad_id or is_unregistered_cr_code(cr_code) or is_aggregate_total_token(cr_code):
            continue
        if ad_id in ignored_ads or f"{sid}_{cr_code}" in archived_crs:
            continue
        gid = _ensure_catalog_creative_row(reg.con, sid, cr_code, attribution_mode=eff_bridge_attr)
        tomb_chk = reg.con.execute(
            "SELECT 1 FROM creatives_vault WHERE global_cr_id = ? AND lifecycle_state = 'LEGACY_ARCHIVED' AND COALESCE(file_path, '') = 'deleted_by_user'",
            (gid,),
        ).fetchone()
        if tomb_chk:
            continue
        reg.con.execute(
            """
            INSERT INTO store_reclaimed_ads_map (site_id, meta_ad_id, meta_ad_name, reclaimed_cr_code, global_cr_id, synced_at_gmt)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(site_id, meta_ad_id) DO UPDATE SET
                meta_ad_name = COALESCE(NULLIF(excluded.meta_ad_name,''), meta_ad_name),
                reclaimed_cr_code = excluded.reclaimed_cr_code,
                global_cr_id = excluded.global_cr_id,
                synced_at_gmt = excluded.synced_at_gmt
            """,
            (sid, ad_id, str(am.get("ad_name") or ""), cr_code, gid, now),
        )
        reclaimed_cnt += 1

    # 2) `range_board` (`peptide-core 0.34.13` object `{rows, total, profiles, untagged_visitors, paid_visitors, missing_param_ads}`
    #    OR flat list/dict) + `daily_rows`
    board_rows_raw = (
        norm_payload.get("range_board")
        if norm_payload.get("range_board") is not None
        else (norm_payload.get("rows") if norm_payload.get("rows") is not None else norm_payload.get("creatives"))
    )
    rb_envelope: dict[str, Any] = {}
    if isinstance(board_rows_raw, dict) and any(
        k in board_rows_raw
        for k in ("rows", "total", "profiles", "untagged_visitors", "paid_visitors", "missing_param_ads")
    ):
        rb_envelope = board_rows_raw
        board_rows_iter: Any = board_rows_raw.get("rows") or []
    else:
        board_rows_iter = board_rows_raw

    parsed_board: dict[str, dict[str, Any]] = {}
    unreg_board_summary: dict[str, Any] = {}
    board_behavior_by_cr: dict[str, dict[str, float]] = {}

    def _ingest_board_entry(item_dict: dict[str, Any], cr_hint: str = "") -> None:
        raw_token = cr_hint or item_dict.get("code") or item_dict.get("cr_code") or item_dict.get("cr") or ""
        if is_aggregate_total_token(raw_token):
            return
        rec = _parse_bridge_board_row(item_dict, cr_hint=cr_hint)
        if is_aggregate_total_token(rec["cr_code"]):
            return
        if is_unregistered_cr_code(rec["cr_code"]):
            unreg_board_summary["visitors"] = int(unreg_board_summary.get("visitors") or 0) + rec["visitors"]
            unreg_board_summary["valid_visitors"] = int(unreg_board_summary.get("valid_visitors") or 0) + rec["valid_visitors"]
            unreg_board_summary["clicks"] = int(unreg_board_summary.get("clicks") or 0) + rec["clicks"]
            unreg_board_summary["orders"] = int(unreg_board_summary.get("orders") or 0) + rec["orders"]
            unreg_board_summary["spend_usd"] = round(float(unreg_board_summary.get("spend_usd") or 0.0) + rec["spend_usd"], 2)
            unreg_board_summary["sales_usd"] = round(float(unreg_board_summary.get("sales_usd") or 0.0) + rec["sales_usd"], 2)
            return
        parsed_board[rec["cr_code"]] = rec
        if rec.get("behavior"):
            board_behavior_by_cr[rec["cr_code"]] = dict(rec["behavior"])

    if isinstance(board_rows_iter, dict):
        for k, v in board_rows_iter.items():
            if is_aggregate_total_token(k) or str(k) in ("profiles", "missing_param_ads", "untagged_visitors", "paid_visitors"):
                continue
            if isinstance(v, dict):
                _ingest_board_entry(v, cr_hint=str(k))
    elif isinstance(board_rows_iter, list):
        for v in board_rows_iter:
            if isinstance(v, dict):
                _ingest_board_entry(v)

    daily_by_cr: dict[str, dict[str, dict[str, Any]]] = {}
    raw_daily = norm_payload.get("daily_rows") or []
    if isinstance(raw_daily, list):
        for drow in raw_daily:
            if not isinstance(drow, dict):
                continue
            rec = _parse_bridge_board_row(drow)
            if is_unregistered_cr_code(rec["cr_code"]) or is_aggregate_total_token(rec["cr_code"]):
                continue
            d_key = rec["date"] or today_pt_str()
            d_entry: dict[str, Any] = {
                "visitors": rec["visitors"],
                "valid_visitors": rec["valid_visitors"],
                "intent_high": rec["intent_high"],
                "intent_mid": rec["intent_mid"],
                "intent_low": rec["intent_low"],
                "intent_invalid": rec["intent_invalid"],
                "view_content": rec["view_content"],
                "add_to_cart": rec["add_to_cart"],
                "checkout": rec["checkout"],
                "add_address": rec["add_address"],
                "add_shipping": rec["add_shipping"],
                "add_payment_info": rec["add_payment_info"],
                "cashier": rec["cashier"],
                "orders": rec["orders"],
                "clicks": rec["clicks"],
                "spend_usd": rec["spend_usd"],
                "sales_usd": rec["sales_usd"],
            }
            if rec.get("events"):
                d_entry["events"] = rec["events"]
            if eff_daily_tz:
                d_entry["_tz"] = eff_daily_tz
            daily_by_cr.setdefault(rec["cr_code"], {})[d_key] = d_entry

    # Derive range aggregates from `daily_rows` if a creative appeared only in `daily_rows`
    for c_code, day_map in daily_by_cr.items():
        if c_code not in parsed_board:
            ev_sum: dict[str, int] = {}
            for x in day_map.values():
                if isinstance(x.get("events"), dict):
                    for ek, ev_v in x["events"].items():
                        ev_sum[ek] = ev_sum.get(ek, 0) + max(0, int(ev_v or 0))
            agg = {
                "cr_code": c_code,
                "date": "",
                "lp_ver": "",
                "visitors": sum(x["visitors"] for x in day_map.values()),
                "valid_visitors": sum(x["valid_visitors"] for x in day_map.values()),
                "intent_high": sum(x["intent_high"] for x in day_map.values()),
                "intent_mid": sum(x["intent_mid"] for x in day_map.values()),
                "intent_low": sum(x["intent_low"] for x in day_map.values()),
                "intent_invalid": sum(x["intent_invalid"] for x in day_map.values()),
                "view_content": sum(x.get("view_content", 0) for x in day_map.values()),
                "add_to_cart": sum(x["add_to_cart"] for x in day_map.values()),
                "checkout": sum(x["checkout"] for x in day_map.values()),
                "add_address": sum(x.get("add_address", 0) for x in day_map.values()),
                "add_shipping": sum(x.get("add_shipping", 0) for x in day_map.values()),
                "add_payment_info": sum(x.get("add_payment_info", 0) for x in day_map.values()),
                "cashier": sum(x["cashier"] for x in day_map.values()),
                "orders": sum(x["orders"] for x in day_map.values()),
                "events": ev_sum,
                "clicks": sum(x["clicks"] for x in day_map.values()),
                "impressions": 0,
                "spend_usd": round(sum(x["spend_usd"] for x in day_map.values()), 2),
                "sales_usd": round(sum(x["sales_usd"] for x in day_map.values()), 2),
            }
            parsed_board[c_code] = agg

    # 3) 15-dim aggregated `profiles` dict (from `range_board.profiles` or top-level `profiles`, plus `row.behavior`)
    profiles_map: dict[str, dict[str, Any]] = {}
    merged_raw_profiles: dict[str, Any] = {}
    if isinstance(rb_envelope.get("profiles"), dict):
        rb_p = rb_envelope["profiles"]
        merged_raw_profiles.update(rb_p.get("by_creative") if isinstance(rb_p.get("by_creative"), dict) else rb_p)
    raw_profiles = norm_payload.get("profiles")
    if isinstance(raw_profiles, dict):
        prof_src = raw_profiles.get("by_creative") if isinstance(raw_profiles.get("by_creative"), dict) else raw_profiles
        merged_raw_profiles.update(prof_src)

    for pk, pv in merged_raw_profiles.items():
        if not isinstance(pv, dict) or is_aggregate_total_token(pk):
            continue
        p_code = normalize_cr_code_or_unreg(pk)
        if is_unregistered_cr_code(p_code) or is_aggregate_total_token(p_code):
            continue
        profiles_map[p_code] = _normalize_profile_15d(pv)

    for b_code, beh_dict in board_behavior_by_cr.items():
        if not beh_dict:
            continue
        prof_entry = profiles_map.setdefault(b_code, {})
        for bk, bv in beh_dict.items():
            prof_entry.setdefault(bk, bv)

    range_from = str(norm_payload.get("from") or norm_payload.get("date_from") or "").strip()[:10] or None
    range_to = str(norm_payload.get("to") or norm_payload.get("date_to") or "").strip()[:10] or None
    incoming_span_days: int | None = None
    if range_from and range_to:
        try:
            incoming_span_days = max(1, (date.fromisoformat(range_to) - date.fromisoformat(range_from)).days + 1)
        except ValueError:
            incoming_span_days = None

    truth_creatives_synced = 0
    all_truth_codes = sorted(set(parsed_board.keys()) | set(profiles_map.keys()))
    for c_code in all_truth_codes:
        gid = _ensure_catalog_creative_row(reg.con, sid, c_code, attribution_mode=eff_bridge_attr)
        if gid in archived_crs:
            continue
        b_rec = parsed_board.get(c_code)
        p_rec = profiles_map.get(c_code)
        new_days = daily_by_cr.get(c_code) or {}

        existing_row = reg.con.execute(
            "SELECT store_daily_truth_json, store_profiles_json, store_events_json, lifecycle_state FROM creatives_vault WHERE global_cr_id = ?",
            (gid,),
        ).fetchone()
        if existing_row and str(existing_row["lifecycle_state"] or "").upper() == "LEGACY_ARCHIVED":
            continue
        merged_days: dict[str, Any] = {}
        if existing_row and existing_row["store_daily_truth_json"]:
            try:
                old_d = json.loads(existing_row["store_daily_truth_json"])
                if isinstance(old_d, dict):
                    old_meta_tz = str(old_d.get("_meta_tz") or "")
                    for ok_d, ov_d in old_d.items():
                        if ok_d == "_meta_tz":
                            continue
                        if not isinstance(ov_d, dict):
                            continue
                        row_tz = str(ov_d.get("_tz") or old_meta_tz or "")
                        # When migrating to explicit `applied_timezone` (e.g. `UTC-08:00`), prune stale keys >= `range_from` from a different timezone
                        if applied_tz and row_tz != applied_tz and range_from and str(ok_d)[:10] >= range_from:
                            continue
                        merged_days[ok_d] = ov_d
            except ValueError:
                pass
        merged_days.update(new_days)
        if eff_daily_tz and merged_days:
            merged_days["_meta_tz"] = eff_daily_tz
        days_json = json.dumps(merged_days, ensure_ascii=False) if merged_days else (existing_row["store_daily_truth_json"] if existing_row else None)

        # Window-protection guard: never let a narrow 2-day 30s incremental sync clobber a rich 7-day `store_profiles_json`!
        existing_prof_raw = existing_row["store_profiles_json"] if existing_row else None
        if p_rec:
            keep_wider_existing = False
            if existing_prof_raw and incoming_span_days is not None and incoming_span_days <= 3:
                try:
                    old_p = json.loads(existing_prof_raw)
                except ValueError:
                    old_p = None
                if isinstance(old_p, dict) and old_p:
                    old_span = int(old_p.get("_window_days") or 0)
                    old_to = str(old_p.get("_synced_to") or "")[:10]
                    if old_span >= 5 and (not range_from or not old_to or old_to >= range_from):
                        keep_wider_existing = True
            if keep_wider_existing:
                prof_json = existing_prof_raw
            else:
                p_to_store = dict(p_rec)
                if incoming_span_days is not None:
                    p_to_store["_window_days"] = incoming_span_days
                if range_to:
                    p_to_store["_synced_to"] = range_to
                prof_json = json.dumps(p_to_store, ensure_ascii=False)
        else:
            prof_json = existing_prof_raw

        if b_rec is not None:
            # Recompute cumulative rollup across ALL merged daily buckets so 2-day incremental syncs
            # NEVER overwrite historical totals (`store_checkout_cnt`, `store_visitors_cnt`, etc.)!
            day_pairs = [
                (str(dk)[:10], dv)
                for dk, dv in merged_days.items()
                if dk != "_meta_tz" and isinstance(dv, dict)
            ]
            if day_pairs:
                day_pairs.sort(key=lambda x: x[0])
                eff_from_date = day_pairs[0][0]
                eff_to_date = max(day_pairs[-1][0], str(range_to or "")) or range_to
                day_dicts = [dv for _, dv in day_pairs]
                cum_vis = max(sum(max(0, int(dv.get("visitors") or 0)) for dv in day_dicts), int(b_rec["visitors"]))
                cum_val = max(sum(max(0, int(dv.get("valid_visitors") or 0)) for dv in day_dicts), int(b_rec["valid_visitors"]))
                cum_clk = max(sum(max(0, int(dv.get("clicks") or 0)) for dv in day_dicts), int(b_rec["clicks"]))
                cum_ih = max(sum(max(0, int(dv.get("intent_high") or 0)) for dv in day_dicts), int(b_rec["intent_high"]))
                cum_im = max(sum(max(0, int(dv.get("intent_mid") or 0)) for dv in day_dicts), int(b_rec["intent_mid"]))
                cum_il = max(sum(max(0, int(dv.get("intent_low") or 0)) for dv in day_dicts), int(b_rec["intent_low"]))
                cum_iinv = max(sum(max(0, int(dv.get("intent_invalid") or 0)) for dv in day_dicts), int(b_rec["intent_invalid"]))
                cum_vc = max(sum(max(0, int(dv.get("view_content") or 0)) for dv in day_dicts), int(b_rec.get("view_content", 0)))
                cum_atc = max(sum(max(0, int(dv.get("add_to_cart") or 0)) for dv in day_dicts), int(b_rec["add_to_cart"]))
                cum_chk = max(sum(max(0, int(dv.get("checkout") or 0)) for dv in day_dicts), int(b_rec["checkout"]))
                cum_addr = max(sum(max(0, int(dv.get("add_address") or 0)) for dv in day_dicts), int(b_rec.get("add_address", 0)))
                cum_ship = max(sum(max(0, int(dv.get("add_shipping") or 0)) for dv in day_dicts), int(b_rec.get("add_shipping", 0)))
                cum_pay = max(sum(max(0, int(dv.get("add_payment_info") or 0)) for dv in day_dicts), int(b_rec.get("add_payment_info", 0)))
                cum_cash = max(sum(max(0, int(dv.get("cashier") or 0)) for dv in day_dicts), int(b_rec["cashier"]))
                cum_ord = max(sum(max(0, int(dv.get("orders") or 0)) for dv in day_dicts), int(b_rec["orders"]))
                cum_sales = round(max(sum(float(dv.get("sales_usd") or 0.0) for dv in day_dicts), float(b_rec["sales_usd"])), 2)
                cum_spend = round(max(sum(float(dv.get("spend_usd") or 0.0) for dv in day_dicts), float(b_rec["spend_usd"])), 2)
                cum_events: dict[str, int] = {}
                for dv in day_dicts:
                    if isinstance(dv.get("events"), dict):
                        for ek, ev_v in dv["events"].items():
                            cum_events[ek] = cum_events.get(ek, 0) + max(0, int(ev_v or 0))
                if not cum_events and b_rec.get("events"):
                    cum_events = dict(b_rec["events"])
                events_json = json.dumps(cum_events, ensure_ascii=False) if cum_events else (existing_row["store_events_json"] if existing_row else None)
            else:
                eff_from_date = range_from
                eff_to_date = range_to
                cum_vis = int(b_rec["visitors"])
                cum_val = int(b_rec["valid_visitors"])
                cum_clk = int(b_rec["clicks"])
                cum_ih = int(b_rec["intent_high"])
                cum_im = int(b_rec["intent_mid"])
                cum_il = int(b_rec["intent_low"])
                cum_iinv = int(b_rec["intent_invalid"])
                cum_vc = int(b_rec.get("view_content", 0))
                cum_atc = int(b_rec["add_to_cart"])
                cum_chk = int(b_rec["checkout"])
                cum_addr = int(b_rec.get("add_address", 0))
                cum_ship = int(b_rec.get("add_shipping", 0))
                cum_pay = int(b_rec.get("add_payment_info", 0))
                cum_cash = int(b_rec["cashier"])
                cum_ord = int(b_rec["orders"])
                cum_sales = float(b_rec["sales_usd"])
                cum_spend = float(b_rec["spend_usd"])
                events_json = json.dumps(b_rec["events"], ensure_ascii=False) if b_rec.get("events") else (existing_row["store_events_json"] if existing_row else None)

            reg.con.execute(
                """
                UPDATE creatives_vault
                SET lp_ver = COALESCE(NULLIF(?, ''), lp_ver),
                    store_truth_updated_at = ?,
                    store_truth_from_date = COALESCE(?, store_truth_from_date),
                    store_truth_to_date = COALESCE(?, store_truth_to_date),
                    store_visitors_cnt = ?,
                    store_valid_visitors_cnt = ?,
                    store_clicks_cnt = ?,
                    store_intent_high = ?,
                    store_intent_mid = ?,
                    store_intent_low = ?,
                    store_intent_invalid = ?,
                    store_view_content_cnt = ?,
                    store_add_to_cart_cnt = ?,
                    store_checkout_cnt = ?,
                    store_add_address_cnt = ?,
                    store_add_shipping_cnt = ?,
                    store_add_payment_info_cnt = ?,
                    store_cashier_cnt = ?,
                    store_orders_cnt = ?,
                    store_sales_usd = ?,
                    store_spend_usd = ?,
                    store_events_json = ?,
                    store_profiles_json = ?,
                    store_daily_truth_json = ?
                WHERE global_cr_id = ?
                """,
                (
                    b_rec.get("lp_ver") or "",
                    now,
                    eff_from_date,
                    eff_to_date,
                    cum_vis,
                    cum_val,
                    cum_clk,
                    cum_ih,
                    cum_im,
                    cum_il,
                    cum_iinv,
                    cum_vc,
                    cum_atc,
                    cum_chk,
                    cum_addr,
                    cum_ship,
                    cum_pay,
                    cum_cash,
                    cum_ord,
                    cum_sales,
                    cum_spend,
                    events_json,
                    prof_json,
                    days_json,
                    gid,
                ),
            )
        elif prof_json is not None:
            reg.con.execute(
                "UPDATE creatives_vault SET store_truth_updated_at = ?, store_profiles_json = ? WHERE global_cr_id = ?",
                (now, prof_json, gid),
            )
        truth_creatives_synced += 1

    # 4) Sanitized Missing-Param / UNREG / Untagged Visitors Alerts (stored onto `sites.bridge_alerts_json`, zero financial tokens!)
    site_user_ignored_ids = {
        str(x.get("ad_id") or "").strip()
        for x in load_ignored_unreg_ads_map(reg.con).get(sid, [])
        if str(x.get("ad_id") or "").strip()
    }
    ads_map_times: dict[str, tuple[int, int]] = {}
    for am in (ads_map if isinstance(ads_map, list) else []):
        if not isinstance(am, dict):
            continue
        aid_t = str(am.get("ad_id") or am.get("meta_ad_id") or "").strip()
        if not aid_t:
            continue
        f_t = int(parse_float(am.get("first_seen_ms") or 0, default=0.0))
        l_t = int(parse_float(am.get("last_seen_ms") or f_t, default=0.0))
        if f_t > 0 or l_t > 0:
            ads_map_times[aid_t] = (f_t, max(f_t, l_t))

    def _is_pre_cutover_alert_ad(san_item: dict[str, Any]) -> bool:
        aid = str(san_item.get("ad_id") or "").strip()
        if aid and (aid in ignored_ads or aid in site_user_ignored_ids):
            return True
        fs_ms = int(san_item.get("first_seen_ms") or 0)
        if cutover_ms > 0 and fs_ms > 0 and fs_ms <= cutover_ms:
            return True
        return False

    unreg_ads_clean: list[dict[str, Any]] = []
    for item in (norm_payload.get("unregistered_ads") or []):
        san = _sanitize_alert_ad_item(item)
        if san:
            aid_k = str(san.get("ad_id") or "").strip()
            if aid_k in ads_map_times:
                f_t, l_t = ads_map_times[aid_k]
                if f_t > 0 and not san.get("first_seen_ms"):
                    san["first_seen_ms"] = f_t
                if l_t > 0:
                    san["last_seen_ms"] = l_t
            if not _is_pre_cutover_alert_ad(san):
                unreg_ads_clean.append(san)
    raw_missing_ads = (
        norm_payload.get("missing_param_ads")
        if norm_payload.get("missing_param_ads") is not None
        else rb_envelope.get("missing_param_ads")
    ) or []
    missing_ads_clean: list[dict[str, Any]] = []
    for item in raw_missing_ads:
        san = _sanitize_alert_ad_item(item)
        if san and not _is_pre_cutover_alert_ad(san):
            missing_ads_clean.append(san)

    ut_raw = (
        norm_payload.get("untagged_visitors")
        if norm_payload.get("untagged_visitors") is not None
        else rb_envelope.get("untagged_visitors")
    )
    paid_vis_raw = (
        norm_payload.get("paid_visitors")
        if norm_payload.get("paid_visitors") is not None
        else rb_envelope.get("paid_visitors")
    )
    untagged_cnt = 0
    total_fb_vis = 0
    untagged_share_pct = 0.0
    if isinstance(ut_raw, dict):
        untagged_cnt = max(0, int(parse_float(ut_raw.get("count") or ut_raw.get("fb_untagged") or ut_raw.get("visitors"), default=0.0)))
        total_fb_vis = max(0, int(parse_float(ut_raw.get("total_fb_visitors") or ut_raw.get("total") or ut_raw.get("fb_total"), default=0.0)))
        if ut_raw.get("share_pct") is not None:
            untagged_share_pct = round(parse_float(ut_raw.get("share_pct"), default=0.0), 1)
        elif ut_raw.get("share") is not None:
            s_tmp = parse_float(ut_raw.get("share"), default=0.0)
            untagged_share_pct = round(s_tmp * 100.0 if s_tmp <= 1.0 else s_tmp, 1)
        elif total_fb_vis > 0:
            untagged_share_pct = round(untagged_cnt * 100.0 / total_fb_vis, 1)
    elif ut_raw is not None:
        untagged_cnt = max(0, int(parse_float(ut_raw, default=0.0)))
        if paid_vis_raw is not None and parse_float(paid_vis_raw, default=0.0) > 0:
            total_fb_vis = max(untagged_cnt, int(parse_float(paid_vis_raw, default=0.0)))
        else:
            board_vis_sum = sum(x["visitors"] for k_cr, x in parsed_board.items() if f"{sid}_{k_cr}" not in archived_crs) + int(unreg_board_summary.get("visitors") or 0)
            total_fb_vis = max(untagged_cnt, board_vis_sum + untagged_cnt)
        untagged_share_pct = round(untagged_cnt * 100.0 / total_fb_vis, 1) if total_fb_vis > 0 else 0.0

    site_ut_off = cutover["untagged_offset_by_site"].get(sid)
    if isinstance(site_ut_off, dict) and (not cutover_sh_date or not range_from or range_from < cutover_sh_date):
        off_u = max(0, int(site_ut_off.get("untagged") or 0))
        off_t = max(0, int(site_ut_off.get("total_fb") or 0))
        untagged_cnt = max(0, untagged_cnt - off_u)
        total_fb_vis = max(untagged_cnt, total_fb_vis - off_t)
        untagged_share_pct = round(untagged_cnt * 100.0 / total_fb_vis, 1) if total_fb_vis > 0 else 0.0
        off_unreg_vis = max(0, int(site_ut_off.get("unreg_visitors") or 0))
        if unreg_board_summary.get("visitors"):
            unreg_board_summary["visitors"] = max(0, int(unreg_board_summary["visitors"]) - off_unreg_vis)

    is_partial = bool(norm_payload.get("partial"))
    is_orders_truncated = bool(norm_payload.get("orders_truncated"))

    has_bridge_alert_payload = any(
        k in norm_payload for k in ("unregistered_ads", "missing_param_ads", "untagged_visitors", "range_board", "rows", "creatives_catalog")
    ) or bool(unreg_board_summary)
    bridge_alerts_obj: dict[str, Any] = enrich_site_bridge_alerts(
        reg.con,
        sid,
        {
            "synced_at": now,
            "store_timezone": store_tz or None,
            "applied_timezone": applied_tz or store_tz or None,
            "range_from": range_from,
            "range_to": range_to,
            "mode": str(norm_payload.get("mode") or "last"),
            "partial": is_partial,
            "orders_truncated": is_orders_truncated,
            "unregistered_ads": unreg_ads_clean[:50],
            "missing_param_ads": missing_ads_clean[:50],
            "unreg_ads_count": len(unreg_ads_clean) + (1 if (unreg_board_summary.get("visitors", 0) > 0 and not unreg_ads_clean) else 0),
            "unreg_visitors": int(unreg_board_summary.get("visitors") or 0),
            "missing_param_ads_count": len(missing_ads_clean),
            "untagged_visitors": untagged_cnt,
            "total_fb_visitors": total_fb_vis,
            "untagged_share_pct": untagged_share_pct,
            "untagged_alert": bool(untagged_share_pct > 10.0),
        },
    )
    if has_bridge_alert_payload:
        reg.con.execute(
            "UPDATE sites SET bridge_alerts_json = ? WHERE site_id = ?",
            (json.dumps(bridge_alerts_obj, ensure_ascii=False), sid),
        )

    # 4.5) Site-level 0.34.17 8-step funnel snapshot (`total`, `unattributed`, `store_total`, `dashboard_funnel`, `daily_totals`)
    raw_daily_totals = norm_payload.get("daily_totals")
    has_site_funnel_snap = bool(
        isinstance(rb_envelope.get("total"), dict)
        or isinstance(rb_envelope.get("unattributed"), dict)
        or isinstance(rb_envelope.get("store_total"), dict)
        or isinstance(rb_envelope.get("dashboard_funnel"), dict)
        or (isinstance(raw_daily_totals, list) and len(raw_daily_totals) > 0)
    )
    if has_site_funnel_snap:
        prev_snap_row = reg.con.execute(
            "SELECT store_funnel_snapshot_json FROM sites WHERE site_id = ?",
            (sid,),
        ).fetchone()
        prev_daily_totals: dict[str, Any] = {}
        prev_snap_tz = ""
        if prev_snap_row and prev_snap_row["store_funnel_snapshot_json"]:
            try:
                prev_obj = json.loads(prev_snap_row["store_funnel_snapshot_json"])
                if isinstance(prev_obj, dict):
                    prev_snap_tz = str(prev_obj.get("applied_timezone") or prev_obj.get("store_timezone") or "")
                    if isinstance(prev_obj.get("daily_totals_by_day"), dict):
                        for dk_p, dv_p in prev_obj["daily_totals_by_day"].items():
                            if not isinstance(dv_p, dict):
                                continue
                            row_tz_p = str(dv_p.get("_tz") or prev_snap_tz or "")
                            if applied_tz and row_tz_p != applied_tz and range_from and str(dk_p)[:10] >= range_from:
                                continue
                            prev_daily_totals[str(dk_p)[:10]] = dv_p
            except ValueError:
                pass
        if isinstance(raw_daily_totals, list):
            for dt_item in raw_daily_totals:
                if not isinstance(dt_item, dict):
                    continue
                d_k = str(dt_item.get("day") or dt_item.get("date") or "").strip()[:10]
                if not d_k:
                    continue
                dt_clean = {
                    "day": d_k,
                    "total": dt_item.get("total") if isinstance(dt_item.get("total"), dict) else {},
                    "unattributed": dt_item.get("unattributed") if isinstance(dt_item.get("unattributed"), dict) else {},
                    "store_total": dt_item.get("store_total") if isinstance(dt_item.get("store_total"), dict) else {},
                }
                if eff_daily_tz:
                    dt_clean["_tz"] = eff_daily_tz
                prev_daily_totals[d_k] = dt_clean
        # Keep most recent 90 days in `daily_totals_by_day` to keep JSON compact
        if len(prev_daily_totals) > 90:
            keep_days = sorted(prev_daily_totals.keys())[-90:]
            prev_daily_totals = {k: prev_daily_totals[k] for k in keep_days}

        site_funnel_snap = {
            "synced_at": now,
            "range_from": range_from,
            "range_to": range_to,
            "mode": str(norm_payload.get("mode") or "last"),
            "store_timezone": store_tz or None,
            "applied_timezone": applied_tz or store_tz or None,
            "total": rb_envelope.get("total") if isinstance(rb_envelope.get("total"), dict) else None,
            "unattributed": rb_envelope.get("unattributed") if isinstance(rb_envelope.get("unattributed"), dict) else None,
            "store_total": rb_envelope.get("store_total") if isinstance(rb_envelope.get("store_total"), dict) else None,
            "dashboard_funnel": rb_envelope.get("dashboard_funnel") if isinstance(rb_envelope.get("dashboard_funnel"), dict) else None,
            "daily_totals_by_day": prev_daily_totals,
        }
        reg.con.execute(
            "UPDATE sites SET store_funnel_snapshot_json = ? WHERE site_id = ?",
            (json.dumps(site_funnel_snap, ensure_ascii=False), sid),
        )

    # 5) Legacy session-level `visitors` / list `profiles` / `valid_visitors` (100% backward compatible!)
    visitors_raw: list[dict[str, Any]] = []
    for k_vis in ("profiles", "valid_visitors", "visitors"):
        v_part = norm_payload.get(k_vis)
        if isinstance(v_part, list):
            visitors_raw.extend(x for x in v_part if isinstance(x, dict))

    intent_block = norm_payload.get("intent")
    if isinstance(intent_block, list):
        for ev in intent_block:
            if isinstance(ev, dict):
                ev_copy = dict(ev)
                ev_copy.setdefault("funnel_stage", ev.get("intent_stage") or "Catalog")
                ev_copy.setdefault("viewed_catalog", 1)
                visitors_raw.append(ev_copy)
    elif isinstance(intent_block, dict):
        for stage_key, stage_list in intent_block.items():
            if isinstance(stage_list, list):
                mapped_stage = "Checkout" if "checkout" in stage_key.lower() else ("Cart" if "cart" in stage_key.lower() else "Catalog")
                for ev in stage_list:
                    if isinstance(ev, dict):
                        ev_copy = dict(ev)
                        ev_copy.setdefault("funnel_stage", mapped_stage)
                        ev_copy.setdefault("viewed_catalog", 1)
                        visitors_raw.append(ev_copy)

    cashier_block = norm_payload.get("cashier")
    if isinstance(cashier_block, list):
        for cs in cashier_block:
            if isinstance(cs, dict):
                cs_copy = dict(cs)
                cs_copy["funnel_stage"] = "Checkout"
                cs_copy["viewed_catalog"] = 1
                visitors_raw.append(cs_copy)

    vis_ingested = 0
    for vp in visitors_raw:
        vp_in = dict(vp)
        vp_in["site_id"] = sid
        if vp_in.get("viewed_coa") or vp_in.get("coa_clicked"):
            vp_in["viewed_catalog"] = 1
        ingest_visitor_profile(reg, vp_in, run_reconcile=False)
        vis_ingested += 1

    # 6) `wa_inquiries` / `whatsapp_leads`
    wa_ingested = 0
    wa_list = norm_payload.get("wa_inquiries") or norm_payload.get("whatsapp_leads") or []
    if isinstance(wa_list, list):
        for wi in wa_list:
            if isinstance(wi, dict):
                wi_in = dict(wi)
                wi_in["site_id"] = sid
                ingest_whatsapp_inquiry(reg, wi_in, run_reconcile=False)
                wa_ingested += 1

    # 7) `orders_ledger` + `orders` (cents -> USD + POAS profit freeze + strict `order_id` dedup!)
    ord_ingested = 0
    ord_list: list[Any] = []
    if isinstance(norm_payload.get("orders_ledger"), list):
        ord_list.extend(norm_payload["orders_ledger"])
    if isinstance(norm_payload.get("orders"), list):
        ord_list.extend(norm_payload["orders"])
    cutover_iso_pull = cutover["cutover_at_gmt"]
    seen_order_ids: set[str] = set()
    for od in ord_list:
        if not isinstance(od, dict):
            continue
        oid_raw = str(od.get("order_id") or od.get("order_number") or od.get("id") or "").strip()
        if not oid_raw:
            continue
        # Respect methodology cutover shield: skip pre-cutover historical orders during regular WP bridge syncs
        if cutover_iso_pull and str(attribution_mode or "").strip().upper() != "LEGACY_UNBOUND":
            raw_od_ts = od.get("created_at_gmt") or od.get("created_at")
            if raw_od_ts:
                try:
                    od_iso = parse_iso_to_utc(raw_od_ts).strftime("%Y-%m-%dT%H:%M:%SZ")
                    if od_iso < cutover_iso_pull:
                        continue
                except (ValueError, TypeError):
                    pass
        # Guard against multi-store numeric WooCommerce order_id collision across different `site_id`s
        owner_row = reg.con.execute("SELECT site_id FROM unified_orders WHERE order_id = ?", (oid_raw,)).fetchone()
        oid_val = f"{sid}_{oid_raw}" if (owner_row and str(owner_row["site_id"]) != sid) else oid_raw
        if oid_val in seen_order_ids:
            continue
        seen_order_ids.add(oid_val)
        od_in = dict(od)
        od_in["order_id"] = oid_val
        od_in["site_id"] = sid
        od_in.setdefault("order_source", "STORE_1ST")
        if attribution_mode and not od_in.get("attribution_mode"):
            od_in["attribution_mode"] = eff_bridge_attr
        ingest_unified_order(reg, od_in, run_reconcile=False)
        ord_ingested += 1

    reg.con.commit()
    rec_summary = reconcile_all_attributions(reg.con, site_id=sid)
    return {
        "ok": True,
        "site_id": sid,
        "store_timezone": store_tz or None,
        "applied_timezone": applied_tz or store_tz or None,
        "range_from": range_from,
        "range_to": range_to,
        "partial": is_partial,
        "orders_truncated": is_orders_truncated,
        "catalog_creatives_synced": catalog_synced,
        "truth_creatives_synced": truth_creatives_synced,
        "reclaimed_ads_synced": reclaimed_cnt,
        "visitors_ingested": vis_ingested,
        "wa_inquiries_ingested": wa_ingested,
        "orders_ingested": ord_ingested,
        "unreg_summary": unreg_board_summary,
        "bridge_alerts": bridge_alerts_obj,
        "reconciliation": rec_summary,
    }


def ingest_store_export_bytes(
    con: sqlite3.Connection,
    raw_bytes: bytes,
    *,
    site_id: str,
    filename: str = "store_export.json",
    attribution_mode: str | None = None,
) -> dict[str, Any]:
    """Offline importer supporting:
    1) WP `Creatives\\Export` v1 checkpoint JSON (`format: 1`, `range`/`all`/`current_version`, `rows`, `profiles`);
    2) WP `Daily_Report` (`report-sample.json`) & `AdBrain_Bridge` `/pull` JSON;
    3) `peptide-hq` cross-store creative board CSV;
    4) WooCommerce Orders CSV/XLSX & 14-D Visitors CSV/XLSX.
    """
    reg = DynamicRegistry(con)
    sid = str(site_id).strip()
    ext = Path(filename or "export.json").suffix.lower()

    if ext == ".json" or raw_bytes.lstrip().startswith((b"{", b"[")):
        txt, _ = decode_bytes_robust(raw_bytes)
        parsed = json.loads(txt)
        if isinstance(parsed, dict):
            inner = parsed.get("data") if isinstance(parsed.get("data"), dict) else parsed
            return ingest_store_bridge_payload(reg, sid, inner, attribution_mode=attribution_mode)
        if isinstance(parsed, list):
            if parsed and isinstance(parsed[0], dict) and ("order_id" in parsed[0] or "gross_paid_usd" in parsed[0] or "total_cents" in parsed[0]):
                return ingest_store_bridge_payload(reg, sid, {"orders": parsed}, attribution_mode=attribution_mode)
            if parsed and isinstance(parsed[0], dict) and ("valid_visitors" in parsed[0] or "cashier" in parsed[0] or "spend_cents" in parsed[0]):
                return ingest_store_bridge_payload(reg, sid, {"range_board": parsed}, attribution_mode=attribution_mode)
            return ingest_store_bridge_payload(reg, sid, {"profiles": parsed}, attribution_mode=attribution_mode)

    headers, rows, _ = read_any_table(raw_bytes, filename)
    norm_map = {norm_header(h): h for h in headers}

    def _pick(row: dict[str, Any], *cands: str) -> str:
        for c in cands:
            nc = norm_header(c)
            if nc in norm_map:
                v = row.get(norm_map[nc])
                if v is not None and str(v).strip() != "":
                    return str(v).strip()
        return ""

    # Detect `peptide-hq` cross-store creative board CSV
    is_hq_creative_board = any(
        norm_header(k) in norm_map
        for k in ("valid_visitors", "intent_high", "cashier", "spend_cents", "sales_cents")
    ) or (
        any(norm_header(k) in norm_map for k in ("cr_code", "cr", "creative_code"))
        and any(norm_header(k) in norm_map for k in ("visitors", "checkout", "add_to_cart"))
        and not any(norm_header(k) in norm_map for k in ("order_id", "order_number", "visit_id"))
    )
    if is_hq_creative_board:
        board_rows: list[dict[str, Any]] = []
        daily_rows: list[dict[str, Any]] = []
        site_obj = reg.get_site(sid) or {}
        site_dom = str(site_obj.get("active_clean_domain") or "").lower().removeprefix("www.")
        for r in rows:
            row_site = _pick(r, "site_id", "store_id", "site").strip()
            row_dom = _pick(r, "domain", "store_domain").strip().lower().removeprefix("www.")
            if row_site and row_site.lower() != sid.lower():
                continue
            if not row_site and row_dom and site_dom and row_dom != site_dom:
                continue
            item: dict[str, Any] = {
                "cr_code": _pick(r, "cr_code", "cr", "creative_code", "code") or "UNREG",
                "date": _pick(r, "date", "day", "report_date"),
                "lp_ver": _pick(r, "lp_ver", "landing_ver"),
                "visitors": _pick(r, "visitors", "paid_visitors") or "0",
                "valid_visitors": _pick(r, "valid_visitors", "clean_visitors") or "0",
                "intent_high": _pick(r, "intent_high", "high_intent") or "0",
                "intent_mid": _pick(r, "intent_mid", "mid_intent") or "0",
                "intent_low": _pick(r, "intent_low", "low_intent") or "0",
                "intent_invalid": _pick(r, "intent_invalid", "invalid_intent") or "0",
                "add_to_cart": _pick(r, "add_to_cart", "atc") or "0",
                "checkout": _pick(r, "checkout", "checkouts", "ic") or "0",
                "cashier": _pick(r, "cashier", "cashier_count", "stage4") or "0",
                "orders": _pick(r, "orders", "paid_orders") or "0",
                "clicks": _pick(r, "clicks", "link_clicks") or "0",
            }
            if _pick(r, "spend_cents"):
                item["spend_cents"] = _pick(r, "spend_cents")
            elif _pick(r, "spend_usd", "spend"):
                item["spend_usd"] = _pick(r, "spend_usd", "spend")
            if _pick(r, "sales_cents", "revenue_cents"):
                item["sales_cents"] = _pick(r, "sales_cents", "revenue_cents")
            elif _pick(r, "sales_usd", "sales", "revenue"):
                item["sales_usd"] = _pick(r, "sales_usd", "sales", "revenue")
            if item["date"]:
                daily_rows.append(item)
            else:
                board_rows.append(item)
        return ingest_store_bridge_payload(
            reg,
            sid,
            {"range_board": board_rows, "daily_rows": daily_rows},
            attribution_mode=attribution_mode,
        )

    # Detect visitor CSV vs order CSV
    is_visitor_table = any(norm_header(k) in norm_map for k in ("visit_id", "click_session_id", "screen_resolution", "dwell_seconds"))
    if is_visitor_table:
        profiles = []
        for r in rows:
            profiles.append(
                {
                    "visit_id": _pick(r, "visit_id", "id") or None,
                    "click_session_id": _pick(r, "click_session_id", "session_id") or None,
                    "cr": _pick(r, "cr", "store_cr_code", "cr_code") or None,
                    "utm_content": _pick(r, "utm_content", "ad_id") or None,
                    "visited_at_gmt": _pick(r, "visited_at_gmt", "visited_at", "timestamp", "created_at") or utc_now_iso(),
                    "os_name": _pick(r, "os_name", "os") or "iOS",
                    "os_version": _pick(r, "os_version") or "17.4",
                    "device_model_raw": _pick(r, "device_model_raw", "device_model", "model") or "iPhone",
                    "screen_resolution": _pick(r, "screen_resolution", "screen", "resolution") or "430x932",
                    "city_name": _pick(r, "city_name", "city") or None,
                    "region_state": _pick(r, "region_state", "state") or None,
                    "country_code": _pick(r, "country_code", "country") or "US",
                    "isp_name": _pick(r, "isp_name", "isp") or "Comcast Cable",
                    "ip_type": _pick(r, "ip_type") or "ISP",
                    "browser_lang": _pick(r, "browser_lang", "lang") or "en-US",
                    "funnel_stage": _pick(r, "funnel_stage", "stage") or "Catalog",
                    "page_views_count": int(parse_float(_pick(r, "page_views_count", "pv"), default=2.0)),
                    "dwell_seconds": int(parse_float(_pick(r, "dwell_seconds", "dwell"), default=35.0)),
                    "viewed_catalog": 1,
                }
            )
        return ingest_store_bridge_payload(reg, sid, {"profiles": profiles})

    orders = []
    for idx, r in enumerate(rows):
        oid = _pick(r, "order_id", "order number", "order_number", "订单号", "id") or f"EXP_{sid}_{idx+1}"
        status_raw = _pick(r, "payment_status", "order status", "status", "状态").strip().lower()
        if not status_raw:
            p_status = "PAID"
        elif any(neg in status_raw for neg in ("unpaid", "not paid", "failed", "cancel", "pending", "on-hold", "on_hold", "未付", "失败", "取消", "待付", "待支付")):
            p_status = "UNPAID_CHECKOUT"
        elif any(ref in status_raw for ref in ("refund", "chargeback", "退款", "拒付")):
            p_status = "REFUNDED"
        elif status_raw in ("paid", "processing", "completed", "succeeded", "已支付", "已完成") or re.search(
            r"\b(?:paid|processing|completed|succeeded)\b", status_raw
        ):
            p_status = "PAID"
        else:
            p_status = "UNPAID_CHECKOUT"
        gross_cents_raw = _pick(r, "gross_cents", "total_cents", "sales_cents")
        gross = round(parse_float(gross_cents_raw, default=0.0) / 100.0, 2) if gross_cents_raw else parse_float(_pick(r, "gross_paid_usd", "order total", "total", "实付金额", "订单总额"), default=0.0)
        sku_raw = _pick(r, "sku", "sku_code", "item_sku", "商品编码").strip()
        qty_raw = max(1, int(parse_float(_pick(r, "qty", "quantity", "数量"), default=1.0)))
        cr_val = _pick(r, "cr", "store_cr_code", "meta_cr", "cr_code", "attributed_cr_code")
        landing_u = _pick(r, "landing_url", "landing_page", "source_url", "来源链接")
        orders.append(
            {
                "order_id": oid,
                "payment_status": p_status,
                "gross_paid_usd": gross,
                "subtotal_usd": gross,
                "shipping_paid_usd": 0.0,
                "country_code": _pick(r, "country_code", "billing country", "country", "国家") or "US",
                "state_code": _pick(r, "state_code", "billing state", "state") or None,
                "zip_code": _pick(r, "zip_code", "billing postcode", "zip", "zip_prefix") or None,
                "customer_email": _pick(r, "customer_email", "billing email", "email") or None,
                "customer_phone": _pick(r, "customer_phone", "billing phone", "phone") or None,
                "customer_name": _pick(r, "customer_name", "billing name", "name") or None,
                "cr": cr_val or None,
                "landing_url": landing_u or None,
                "utm_content": _pick(r, "utm_content", "ad_id") or None,
                "note": _pick(r, "note", "customer_note", "备注") or None,
                "items": [{"sku": sku_raw.upper() if sku_raw else "UNKNOWN_SKU", "qty": qty_raw, "price": gross / max(1, qty_raw)}],
                "created_at_gmt": _pick(r, "created_at_gmt", "order date", "date", "下单时间") or utc_now_iso(),
            }
        )
    return ingest_store_bridge_payload(reg, sid, {"orders": orders}, attribution_mode=attribution_mode)

