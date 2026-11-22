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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.margin_and_breakeven import compute_order_profits
from ..utils.table_reader import decode_bytes_robust, norm_header, parse_float, read_any_table
from ..utils.tz_clock import parse_iso_to_utc, today_pt_str, to_settlement_date_pt

WA_REF_RE = re.compile(r"\[?\s*Ref\s*:\s*([a-z0-9_]+)\s*[-_]\s*(C\d{4,})\s*\]?", re.IGNORECASE)
CR_CODE_FIND_RE = re.compile(r"(?<![A-Za-z0-9])(C\d{4,})(?![A-Za-z0-9])", re.IGNORECASE)
CR_QUERY_FIND_RE = re.compile(r"(?:[?&]cr=|\bcr[:=]\s*)(C\d{4,})\b", re.IGNORECASE)
DIGITS_ONLY_RE = re.compile(r"\D+")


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
        "SELECT order_id, customer_email, customer_phone, customer_name, is_internal_test FROM unified_orders"
    ).fetchall()
    changed = 0
    for r in rows:
        flag = 1 if is_internal_test_order(reg, r["customer_email"], r["customer_phone"], r["customer_name"]) else 0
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
    is_pr_zip = bool(re.match(r"^00[6789]\d{2}", zp))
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
    store_cr_code = cr_raw or "UNREGISTERED"
    if cr_raw and cr_raw != "UNREGISTERED":
        global_cr_id = f"{site_id}_{cr_raw}"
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
    payment_status = str(payload.get("payment_status") or "PAID").strip().upper()
    payment_channel = str(payload.get("payment_channel") or "REPAY_CARD").strip().upper()

    email = str(payload.get("customer_email") or "").strip() or None
    phone = str(payload.get("customer_phone") or "").strip() or None
    cname = str(payload.get("customer_name") or "").strip() or None

    country_norm, avs_conflict = detect_pr_avs_conflict(
        payload.get("country_code"),
        payload.get("state_code"),
        payload.get("zip_code"),
    )

    fp = str(payload.get("prob_fingerprint") or "").strip() or compute_prob_fingerprint(
        payload.get("city_name"),
        payload.get("isp_name"),
        payload.get("os_version"),
        payload.get("screen_resolution"),
        payload.get("browser_lang"),
    )
    cust_hash = compute_customer_hash(email, phone, fp, order_id=order_id)
    is_test = 1 if is_internal_test_order(reg, email, phone, cname) else 0

    attributed_cr_id = payload.get("attributed_cr_id")
    attributed_ad_id = str(payload.get("attributed_ad_id") or payload.get("utm_content") or "").strip() or None
    attribution_method = "UNATTRIBUTED_LEGACY"

    cr_short = str(payload.get("store_cr_code") or payload.get("cr") or "").strip().upper()
    if not cr_short and payload.get("landing_url"):
        m_q = CR_QUERY_FIND_RE.search(str(payload["landing_url"]))
        if m_q:
            cr_short = m_q.group(1).upper()
    if attributed_cr_id:
        attribution_method = payload.get("attribution_method") or "EXACT_PROBE"
    elif cr_short and cr_short != "UNREGISTERED":
        attributed_cr_id = f"{site_id}_{cr_short}"
        attribution_method = "EXACT_PROBE"
    else:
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

    items = payload.get("items")
    if isinstance(items, str):
        items = json.loads(items)
    items = list(items or [])

    subtotal = float(payload.get("subtotal_usd") or sum(float(i.get("price", 0)) * float(i.get("qty", 1)) for i in items))
    discount = float(payload.get("discount_usd") or 0.0)
    ship_paid = float(payload.get("shipping_paid_usd") if payload.get("shipping_paid_usd") is not None else 55.0)
    gross_paid = float(payload.get("gross_paid_usd") if payload.get("gross_paid_usd") is not None else max(0.0, subtotal - discount + ship_paid))

    # Iron Law #4: Preserve frozen FX, COGS basis key, COGS USD, and shipping cost for existing historical orders!
    existing = reg.con.execute(
        "SELECT snapshot_fx_rate, cogs_basis_key_used, COALESCE(snapshot_cogs_usd, cogs_100box_usd) AS snap_cogs, shipping_cost_usd FROM unified_orders WHERE order_id = ?",
        (order_id,),
    ).fetchone()
    frozen_fx = float(existing["snapshot_fx_rate"]) if existing else payload.get("snapshot_fx_rate")
    frozen_ship = float(existing["shipping_cost_usd"]) if existing else payload.get("shipping_cost_usd")
    frozen_basis = existing["cogs_basis_key_used"] if existing else payload.get("cogs_basis_key_used")
    frozen_cogs = float(existing["snap_cogs"]) if existing and existing["snap_cogs"] is not None else None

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

    reg.con.execute(
        """
        INSERT OR REPLACE INTO unified_orders (
            order_id, order_source, site_id, user_id_at_time, attributed_cr_id, attributed_ad_id, attribution_method,
            customer_hash, customer_name, customer_email, customer_phone, country_code, state_code, zip_code,
            browser_lang, prob_fingerprint, avs_conflict_flag, is_internal_test, payment_status, payment_channel,
            items_json, subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd,
            snapshot_fx_rate, cogs_100box_usd, cogs_basis_key_used, snapshot_cogs_usd, shipping_cost_usd,
            acct_net_profit_usd, cash_net_profit_usd, rescue_status, rescue_note, settlement_date_pt, created_at_gmt
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, 'NONE', ?, ?, ?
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
            cust_hash,
            cname,
            email,
            phone,
            country_norm,
            payload.get("state_code"),
            payload.get("zip_code"),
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

        if off_geo:
            alerts.append(
                {
                    "level": "WARN",
                    "global_cr_id": cr_id,
                    "title": f"误跑非目标地区流量 ({', '.join(sorted(set(off_geo)))})",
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
    for r in con.execute("SELECT global_cr_id, site_id, store_cr_code FROM creatives_vault").fetchall():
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

    stitched_ads = 0
    ad_candidates = con.execute(
        f"""
        SELECT snapshot_id, site_id, ad_id, ad_name, adset_name, campaign_name_raw, country_code, cohort_mode
        FROM ad_insights_snapshots
        WHERE (global_cr_id IS NULL OR is_unregistered_wild = 1) {site_clause}
        """,
        site_params,
    ).fetchall()
    for ar in ad_candidates:
        sid = str(ar["site_id"])
        aid = str(ar["ad_id"] or "").strip()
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
        WHERE (global_cr_id IS NULL OR store_cr_code IS NULL OR store_cr_code = 'UNREGISTERED') {site_clause}
        """,
        site_params,
    ).fetchall()
    for vr in vis_candidates:
        sid = str(vr["site_id"])
        c_short = str(vr["store_cr_code"] or "").strip().upper()
        u_ad = str(vr["utm_content"] or "").strip()
        matched_gid = None
        matched_code = c_short

        if c_short and c_short != "UNREGISTERED":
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


def ingest_store_bridge_payload(reg: DynamicRegistry, site_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Ingest `AdBrain_Bridge` checkpoint JSON (`ads_map`, `valid_visitors`/`profiles`, 4-tier `intent`, `cashier`, `orders`, `wa_inquiries`)
    and run `reconcile_all_attributions(con)` automatically!
    """
    sid = str(site_id).strip()
    now = utc_now_iso()

    # 1) `ads_map` / `reclaimed_ads`
    ads_map = payload.get("ads_map") or payload.get("reclaimed_ads") or []
    reclaimed_cnt = 0
    if isinstance(ads_map, dict):
        ads_map = [{"ad_id": k, "cr_code": v} for k, v in ads_map.items()]
    for am in (ads_map if isinstance(ads_map, list) else []):
        if not isinstance(am, dict):
            continue
        ad_id = str(am.get("ad_id") or am.get("meta_ad_id") or "").strip()
        cr_code = str(am.get("cr_code") or am.get("cr") or am.get("reclaimed_cr_code") or "").strip().upper()
        if not ad_id or not cr_code:
            continue
        gid = f"{sid}_{cr_code}"
        if reg.con.execute("SELECT 1 FROM creatives_vault WHERE global_cr_id = ?", (gid,)).fetchone():
            reg.con.execute(
                """
                INSERT INTO store_reclaimed_ads_map (site_id, meta_ad_id, meta_ad_name, reclaimed_cr_code, global_cr_id, synced_at_gmt)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(site_id, meta_ad_id) DO UPDATE SET
                    reclaimed_cr_code = excluded.reclaimed_cr_code,
                    global_cr_id = excluded.global_cr_id,
                    synced_at_gmt = excluded.synced_at_gmt
                """,
                (sid, ad_id, str(am.get("ad_name") or ""), cr_code, gid, now),
            )
            reclaimed_cnt += 1

    # 2) `valid_visitors` / 15-dim `profiles` / `visitors`
    visitors_raw: list[dict[str, Any]] = []
    for k_vis in ("profiles", "valid_visitors", "visitors"):
        v_part = payload.get(k_vis)
        if isinstance(v_part, list):
            visitors_raw.extend(x for x in v_part if isinstance(x, dict))

    # Merge 4-tier `intent` & `cashier` signals onto sessions or create intent sessions
    intent_block = payload.get("intent")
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

    cashier_block = payload.get("cashier")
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

    # 3) `wa_inquiries` / `whatsapp_leads`
    wa_ingested = 0
    wa_list = payload.get("wa_inquiries") or payload.get("whatsapp_leads") or []
    if isinstance(wa_list, list):
        for wi in wa_list:
            if isinstance(wi, dict):
                wi_in = dict(wi)
                wi_in["site_id"] = sid
                ingest_whatsapp_inquiry(reg, wi_in, run_reconcile=False)
                wa_ingested += 1

    # 4) `orders`
    ord_ingested = 0
    ord_list = payload.get("orders") or []
    if isinstance(ord_list, list):
        for od in ord_list:
            if isinstance(od, dict) and od.get("order_id"):
                od_in = dict(od)
                od_in["site_id"] = sid
                ingest_unified_order(reg, od_in, run_reconcile=False)
                ord_ingested += 1

    rec_summary = reconcile_all_attributions(reg.con, site_id=sid)
    return {
        "ok": True,
        "site_id": sid,
        "reclaimed_ads_synced": reclaimed_cnt,
        "visitors_ingested": vis_ingested,
        "wa_inquiries_ingested": wa_ingested,
        "orders_ingested": ord_ingested,
        "reconciliation": rec_summary,
    }


def ingest_store_export_bytes(
    con: sqlite3.Connection,
    raw_bytes: bytes,
    *,
    site_id: str,
    filename: str = "store_export.json",
) -> dict[str, Any]:
    """Offline importer for Store `AdBrain_Bridge` Export JSON or WooCommerce HQ Orders/Visitors CSV/XLSX."""
    reg = DynamicRegistry(con)
    sid = str(site_id).strip()
    ext = Path(filename or "export.json").suffix.lower()

    if ext == ".json" or raw_bytes.lstrip().startswith((b"{", b"[")):
        txt, _ = decode_bytes_robust(raw_bytes)
        parsed = json.loads(txt)
        if isinstance(parsed, dict):
            inner = parsed.get("data") if isinstance(parsed.get("data"), dict) else parsed
            return ingest_store_bridge_payload(reg, sid, inner)
        if isinstance(parsed, list):
            # Auto-detect list of orders vs list of visitors
            if parsed and isinstance(parsed[0], dict) and ("order_id" in parsed[0] or "gross_paid_usd" in parsed[0]):
                return ingest_store_bridge_payload(reg, sid, {"orders": parsed})
            return ingest_store_bridge_payload(reg, sid, {"profiles": parsed})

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
        status_raw = _pick(r, "payment_status", "order status", "status", "状态").lower()
        p_status = "PAID" if any(k in status_raw for k in ("paid", "processing", "completed", "已支付", "已完成")) or not status_raw else "UNPAID_CHECKOUT"
        gross = parse_float(_pick(r, "gross_paid_usd", "order total", "total", "实付金额", "订单总额"), default=0.0)
        sku_raw = _pick(r, "sku", "sku_code", "item_sku", "商品编码") or "RT40"
        qty_raw = max(1, int(parse_float(_pick(r, "qty", "quantity", "数量"), default=1.0)))
        cr_val = _pick(r, "cr", "store_cr_code", "meta_cr", "cr_code")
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
                "zip_code": _pick(r, "zip_code", "billing postcode", "zip") or None,
                "customer_email": _pick(r, "customer_email", "billing email", "email") or None,
                "customer_phone": _pick(r, "customer_phone", "billing phone", "phone") or None,
                "customer_name": _pick(r, "customer_name", "billing name", "name") or None,
                "cr": cr_val or None,
                "landing_url": landing_u or None,
                "utm_content": _pick(r, "utm_content", "ad_id") or None,
                "note": _pick(r, "note", "customer_note", "备注") or None,
                "items": [{"sku": sku_raw.upper(), "qty": qty_raw, "price": gross / max(1, qty_raw)}],
                "created_at_gmt": _pick(r, "created_at_gmt", "order date", "date", "下单时间") or utc_now_iso(),
            }
        )
    return ingest_store_bridge_payload(reg, sid, {"orders": orders})

