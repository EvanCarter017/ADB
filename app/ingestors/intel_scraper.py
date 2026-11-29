"""Automated Third-Party Competitor Ad Scraper V2: Global `ALL` Recall, Funnel Penetration & SKU-Bound AI Playbooks (`app/ingestors/intel_scraper.py`).

Physical Anti-Association Iron Law:
- Strictly ZERO direct connections to official ad platform endpoints.
- 100% isolated third-party proxy adapters (`SearchAPI.io` / `ScrapeCreators` / `Apify`).
- Stores downloaded competitor images strictly under `data/intel_media/<YYYY-MM>/<sha256[:16]>.jpg`,
  physically isolated from internal ad creatives (`data/uploads/`).
- V2 Upgrades:
  1. High-recall `countries: ["ALL"]` global retrieval + multi-image/carousel card extraction + Latin/English script check.
  2. First-party `sku_catalog_margins` awareness (`NAD100`, `LIPOC`, `GHK50`, `BPC10`, `TR20/30`, `RT20/40`, `SM10`), rewarding compliant front-door hero strategies (`NAD+` / `GHK-Cu` / `LIPO-C` / blind codename vials) and allowing genuine source factory/lab/cold-chain/price-list creatives.
  3. Competitor Funnel Penetration Probe (`WHATSAPP_DIRECT` / `STOREFRONT_LP` / `MESSENGER_OR_IG_DM`) + 8s read-only external LP ground-truth extraction.
  4. Zero legalistic preaching — pure Growth Director actionable outputs across 4 card dimensions + 4-part Supervisor Playbook.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from ..ai.llm_router import LLMRouter
from ..ai.memory_vault import create_domain_rule_proposal
from ..config.dynamic_registry import utc_now_iso
from ..db.schema import connect_db, init_schema
from ..engines.evidence_builder import make_evidence_trace
from ..settings import AppSettings
from ..utils.image_hash import compute_bytes_md5_and_phash, phash_similarity
from .funnel_probe import (
    load_our_sku_catalog_prompt_block,
    probe_competitor_funnel,
    strip_preachy_boilerplate,
)

_INTEL_RUN_LOCK = threading.Lock()

VISUAL_CATEGORIES: list[str] = [
    "源头工厂与冻干产线",
    "西林瓶与整盒Kit实拍",
    "HPLC与第三方COA谱图背书",
    "美仓现货与冷链包装",
    "B2B批发阶梯与询盘转化",
]

# 100% One-Vote Veto Blacklist (scans `headline + ad_text + landing_domain`; NEVER rescued by `factory`/`kit`!)
HARD_VETO_BLACKLIST: tuple[str, ...] = (
    "neck cream",
    "neck creams",
    "eye cream",
    "face cream",
    "anti-aging cream",
    "bee venom",
    "menopause",
    "wrinkle",
    "skin diary",
    "lip peptide",
    "lip treatment",
    "lip gloss",
    "face serum",
    "peptide serum",
    "peptide cream",
    "moisturizer",
    "lotion",
    "hair lotion",
    "hair care",
    "cleanser",
    "shampoo",
    "skincare",
    "for your dog",
    "dog's",
    "holistic vet",
    "shophealthypetz",
    "kushibeauty",
    "trynavaro",
    "bone broth",
    "gummies",
    "collagen powder",
    "hair growth",
    "lash",
    "mascara",
    "toothpaste",
    "perfume",
    "alibaba.com",
    "aliexpress.com",
    "pepticool",
    "protocolcase",
    "protocol case",
    "vial case",
    "vial holder",
    "peptide case",
    "storage case",
    "insulin cooler",
    "peptide cooler",
    "travel cooler",
    "cooler bag",
    "ice brick",
    "botulinum",
    "botox",
    "nabota",
    "dermal filler",
    "hyaluronic filler",
)

# Hard physical peptide & pan-peptide vial anchors required if `len(ad_text) > 2200`
HARD_PEPTIDE_PHYSICAL_ANCHORS: tuple[str, ...] = (
    "lyophilized",
    "vial",
    "vials",
    "10 vials",
    "hplc",
    "janoshik",
    "99% purity",
    "freeze-dried",
    "bacteriostatic",
    "nad+",
    "ghk-cu",
    "lipo-c",
    "bpc-157",
    "glutathione",
    "mg",
)

COUNTRY_NAME_TO_ISO: dict[str, str] = {
    "united states": "US",
    "usa": "US",
    "canada": "CA",
    "united kingdom": "GB",
    "uk": "GB",
    "great britain": "GB",
    "australia": "AU",
    "new zealand": "NZ",
    "germany": "DE",
    "france": "FR",
    "netherlands": "NL",
    "ireland": "IE",
    "spain": "ES",
    "italy": "IT",
    "switzerland": "CH",
    "sweden": "SE",
    "poland": "PL",
    "brazil": "BR",
    "mexico": "MX",
    "united arab emirates": "AE",
    "south africa": "ZA",
}

DEFAULT_SCRAPERS_CONFIG: dict[str, Any] = {
    "default_provider": "scrapecreators",
    "auto_fallback": False,
    "media_proxy_url": os.environ.get("ADBRAIN_MEDIA_PROXY", "http://127.0.0.1:8800"),
    "providers": {
        "scrapecreators": {
            "enabled": True,
            "api_key": os.environ.get("SCRAPECREATORS_API_KEY", ""),
            "base_url": "https://api.scrapecreators.com/v1/facebook/adLibrary/search/ads",
        },
        "searchapi": {
            "enabled": False,
            "api_key": "",
            "base_url": "https://www.searchapi.io/api/v1/search",
            "engine": "meta_ad_library",
        },
        "apify": {
            "enabled": False,
            "api_token": "",
            "actor_id": "apify/facebook-ads-scraper",
            "base_url": "https://api.apify.com/v2",
        },
    },
    "collection_plan": {
        "schedule_enabled": False,
        "interval_hours": 12,
        "countries": ["ALL"],
        "active_status": "active",
        "media_type": "all",
        "max_ads_per_keyword": 80,
        "min_running_days": 3,
        "phash_dedup_threshold": 0.90,
        "ai_auto_tag": True,
        "watch_keywords": [
            "Lyophilized Peptides",
            "Peptide Vials",
            "10 Vials Peptides",
            "Wholesale Peptides",
            "Bulk Peptides",
            "Research Peptides",
            "Peptide Supplier",
            "Peptide Manufacturer",
            "Peptides HPLC COA",
            "NAD+ Vials",
            "GHK-Cu Vials",
            "Peptide Price List",
        ],
        "exclude_noise_keywords": list(HARD_VETO_BLACKLIST),
        "positive_anchor_terms": [
            "vial",
            "vials",
            "lyophilized",
            "hplc",
            "janoshik",
            "99% purity",
            "freeze-dried",
            "bacteriostatic",
            "coa",
            "nad+",
            "ghk-cu",
            "lipo-c",
            "bpc-157",
        ],
        "watch_page_ids_or_urls": [],
    },
    "tech_account": {
        "username": "tech",
        "password": "",
    },
}

_NON_LATIN_REGIONAL_RE = re.compile(
    r"[\u0590-\u05FF\u0600-\u06FF\u0750-\u077F\u0900-\u0DFF\u0E00-\u0E7F\u0400-\u04FF\uAC00-\uD7AF]"
)
_LATIN_LETTER_RE = re.compile(r"[A-Za-z]")


def mask_secret(val: str) -> str:
    s = (val or "").strip()
    if not s:
        return ""
    if len(s) <= 10:
        return s[:2] + "****" + s[-2:]
    return f"{s[:6]}...{s[-5:]}"


def _deep_merge_defaults(default: dict[str, Any], saved: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(default)
    for k, v in (saved or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge_defaults(out[k], v)
        else:
            out[k] = v
    return out


def ensure_scrapers_config(settings: AppSettings) -> dict[str, Any]:
    """Load or initialize `config/scrapers.local.json` with V2 production defaults."""
    p = settings.scrapers_config_path
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        cfg = copy.deepcopy(DEFAULT_SCRAPERS_CONFIG)
        p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        return cfg
    try:
        saved = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            return _deep_merge_defaults(DEFAULT_SCRAPERS_CONFIG, saved)
    except Exception:
        pass
    cfg = copy.deepcopy(DEFAULT_SCRAPERS_CONFIG)
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return cfg


def get_effective_tech_credentials(settings: AppSettings) -> tuple[str, str]:
    cfg = ensure_scrapers_config(settings)
    ta = cfg.get("tech_account") or {}
    uname = str(ta.get("username") or "tech").strip() or "tech"
    env_pwd = (os.environ.get("PEPTIDES_TECH_PASS") or "").strip()
    pwd = env_pwd or str(ta.get("password") or "tech888").strip() or "tech888"
    return uname, pwd


def sync_tech_user_to_db(settings: AppSettings, con: sqlite3.Connection) -> None:
    """Ensure `u_tech` (`role='TECH'`) exists in `users_and_buyers` with current `tech_account` password."""
    from ..auth import hash_password

    uname, pwd = get_effective_tech_credentials(settings)
    expected_hash = hash_password(pwd)
    existing = con.execute(
        "SELECT username, role, password_hash, is_active FROM users_and_buyers WHERE user_id = 'u_tech'"
    ).fetchone()
    if (
        existing
        and str(existing["username"]) == uname
        and str(existing["role"]).upper() == "TECH"
        and str(existing["password_hash"]) == expected_hash
        and int(existing["is_active"] or 0) == 1
    ):
        return
    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO users_and_buyers (
            user_id, username, buyer_code, display_name, role, password_hash,
            weekly_explore_quota, weekly_explore_used, shift_schedule_json, persona_tags_json,
            onboarding_done, is_active, created_at
        ) VALUES ('u_tech', ?, 'TECH', '技术运维专员', 'TECH', ?, 0, 0, '{}', '[]', 1, 1, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            username = excluded.username,
            role = 'TECH',
            password_hash = excluded.password_hash,
            is_active = 1
        """,
        (uname, expected_hash, now),
    )
    con.commit()


def mask_proxy_url(raw_url: str) -> str:
    """Mask embedded username:password inside http(s)/socks5 proxy URLs before returning to UI."""
    s = str(raw_url or "").strip()
    if not s or "@" not in s:
        return s
    try:
        u = urlparse(s)
        if u.username or u.password:
            hostport = u.hostname or ""
            if u.port:
                hostport = f"{hostport}:{u.port}"
            scheme = u.scheme or "http"
            return f"{scheme}://***:***@{hostport}{u.path or ''}"
    except Exception:
        pass
    return re.sub(r"://[^/@]+@", "://***:***@", s)


def get_masked_scrapers_config(settings: AppSettings) -> dict[str, Any]:
    """Return `scrapers.local.json` with all secrets masked (strictly for `TECH` console only)."""
    cfg = ensure_scrapers_config(settings)
    provs = cfg.get("providers") or {}
    sc = provs.get("scrapecreators") or {}
    sa = provs.get("searchapi") or {}
    ap = provs.get("apify") or {}
    ta = cfg.get("tech_account") or {}
    raw_proxy = str(cfg.get("media_proxy_url") if cfg.get("media_proxy_url") is not None else "http://127.0.0.1:8800").strip()
    return {
        "default_provider": cfg.get("default_provider", "scrapecreators"),
        "auto_fallback": bool(cfg.get("auto_fallback", False)),
        "media_proxy_url": mask_proxy_url(raw_proxy),
        "media_proxy_has_auth": bool("@" in raw_proxy),
        "providers": {
            "scrapecreators": {
                "enabled": bool(sc.get("enabled", True)),
                "has_key": bool((sc.get("api_key") or "").strip()),
                "masked_key": mask_secret(sc.get("api_key") or ""),
                "base_url": sc.get("base_url") or DEFAULT_SCRAPERS_CONFIG["providers"]["scrapecreators"]["base_url"],
            },
            "searchapi": {
                "enabled": False,
                "has_key": False,
                "masked_key": "",
                "base_url": sa.get("base_url") or DEFAULT_SCRAPERS_CONFIG["providers"]["searchapi"]["base_url"],
                "engine": sa.get("engine") or "meta_ad_library",
            },
            "apify": {
                "enabled": bool(ap.get("enabled", False)),
                "has_key": bool((ap.get("api_token") or "").strip()),
                "masked_key": mask_secret(ap.get("api_token") or ""),
                "actor_id": ap.get("actor_id") or "apify/facebook-ads-scraper",
                "base_url": ap.get("base_url") or DEFAULT_SCRAPERS_CONFIG["providers"]["apify"]["base_url"],
            },
        },
        "collection_plan": copy.deepcopy(cfg.get("collection_plan") or DEFAULT_SCRAPERS_CONFIG["collection_plan"]),
        "tech_account": {
            "username": str(ta.get("username") or "tech"),
            "has_password": True,
        },
    }


def save_scrapers_config(settings: AppSettings, updates: dict[str, Any], con: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Update `config/scrapers.local.json` without clobbering existing secrets when input fields are left blank."""
    cur = ensure_scrapers_config(settings)
    if updates.get("default_provider") in ("scrapecreators", "apify", "searchapi"):
        cur["default_provider"] = str(updates["default_provider"])
    if "media_proxy_url" in updates and updates["media_proxy_url"] is not None:
        new_p = str(updates["media_proxy_url"]).strip()
        cur_p = str(cur.get("media_proxy_url") or "").strip()
        # Preserve stored credentials when UI submits unchanged masked placeholder (`scheme://***:***@host:port`)
        if new_p and "***:***@" in new_p and cur_p and new_p == mask_proxy_url(cur_p):
            pass
        else:
            cur["media_proxy_url"] = new_p
    if "auto_fallback" in updates:
        cur["auto_fallback"] = bool(updates["auto_fallback"])

    u_provs = updates.get("providers") or {}
    for pname in ("searchapi", "scrapecreators", "apify"):
        if pname in u_provs and isinstance(u_provs[pname], dict):
            src = u_provs[pname]
            dst = cur["providers"].setdefault(pname, {})
            if "enabled" in src:
                dst["enabled"] = bool(src["enabled"])
            for field in ("base_url", "engine", "actor_id"):
                if src.get(field) and str(src[field]).strip():
                    dst[field] = str(src[field]).strip()
            secret_field = "api_token" if pname == "apify" else "api_key"
            if src.get("clear_key"):
                dst[secret_field] = ""
            elif src.get(secret_field) and str(src[secret_field]).strip():
                dst[secret_field] = str(src[secret_field]).strip()
            elif src.get("api_key") and str(src["api_key"]).strip() and pname == "apify":
                dst["api_token"] = str(src["api_key"]).strip()

    u_plan = updates.get("collection_plan") or {}
    if isinstance(u_plan, dict):
        plan = cur["collection_plan"]
        for bk in ("schedule_enabled", "ai_auto_tag"):
            if bk in u_plan:
                plan[bk] = bool(u_plan[bk])
        for ik in ("interval_hours", "max_ads_per_keyword", "min_running_days"):
            if u_plan.get(ik) is not None and str(u_plan[ik]).strip() != "":
                plan[ik] = max(1, int(float(u_plan[ik])))
        if u_plan.get("phash_dedup_threshold") is not None and str(u_plan["phash_dedup_threshold"]).strip() != "":
            plan["phash_dedup_threshold"] = round(max(0.5, min(1.0, float(u_plan["phash_dedup_threshold"]))), 3)
        for sk in ("active_status", "media_type"):
            if u_plan.get(sk) and str(u_plan[sk]).strip():
                plan[sk] = str(u_plan[sk]).strip()
        for lk in ("countries", "watch_keywords", "exclude_noise_keywords", "positive_anchor_terms", "watch_page_ids_or_urls"):
            if lk in u_plan:
                raw_l = u_plan[lk]
                if isinstance(raw_l, str):
                    items = [x.strip() for x in re.split(r"[\r\n,;，；]+", raw_l) if x.strip()]
                elif isinstance(raw_l, list):
                    items = [str(x).strip() for x in raw_l if str(x).strip()]
                else:
                    items = plan.get(lk, [])
                if lk == "countries":
                    items = [x.upper() for x in items] or ["ALL"]
                plan[lk] = items

    u_tech = updates.get("tech_account") or {}
    if isinstance(u_tech, dict):
        if u_tech.get("username") and str(u_tech["username"]).strip():
            cur["tech_account"]["username"] = str(u_tech["username"]).strip()
        if u_tech.get("password") and str(u_tech["password"]).strip():
            cur["tech_account"]["password"] = str(u_tech["password"]).strip()

    p = settings.scrapers_config_path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")

    if con is not None:
        sync_tech_user_to_db(settings, con)
    return get_masked_scrapers_config(settings)


# ---- Normalization, Global Reach & Noise Filter Helpers ----

def _extract_domain(url_str: str) -> str:
    s = str(url_str or "").strip()
    if not s:
        return ""
    try:
        if "://" not in s:
            s = "https://" + s
        host = (urlparse(s).hostname or "").lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def _parse_start_date_and_days(started_raw: Any, explicit_days: Any = None, today_ref: date | None = None) -> tuple[str, int | None]:
    """Parse `started_at` (ISO string or Unix epoch) and return `(iso_date_str, running_days_or_None)`."""
    ref = today_ref or datetime.now(timezone.utc).date()
    exp_d: int | None = None
    if explicit_days is not None and str(explicit_days).strip() != "":
        try:
            exp_d = max(0, int(float(explicit_days)))
        except (TypeError, ValueError):
            exp_d = None

    if started_raw is None or str(started_raw).strip() == "":
        return "", exp_d

    dt_d: date | None = None
    if isinstance(started_raw, (int, float)) or re.fullmatch(r"\d{9,13}", str(started_raw).strip()):
        ts = float(started_raw)
        if ts > 1e11:
            ts /= 1000.0
        try:
            dt_d = datetime.fromtimestamp(ts, tz=timezone.utc).date()
        except Exception:
            dt_d = None
    else:
        s = str(started_raw).strip()
        m = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
        if m:
            try:
                dt_d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                dt_d = None
        else:
            for fmt in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y"):
                try:
                    dt_d = datetime.strptime(s[:20].strip(), fmt).date()
                    break
                except ValueError:
                    continue

    if dt_d is not None:
        calc_days = max(0, (ref - dt_d).days)
        return dt_d.isoformat(), (max(calc_days, exp_d) if exp_d is not None else calc_days)
    return str(started_raw).strip()[:24], exp_d


def _extract_reached_countries(item: dict[str, Any], query_country: str) -> list[str]:
    """Extract real `targeted_or_reached_countries` ISO list; default to `['GLOBAL']` when queried with `ALL`."""
    snap = item.get("snapshot") if isinstance(item.get("snapshot"), dict) else {}
    raw_c = (
        item.get("targeted_or_reached_countries")
        or item.get("reached_countries")
        or item.get("countries")
        or snap.get("targeted_or_reached_countries")
        or []
    )
    codes: list[str] = []
    if isinstance(raw_c, list):
        for entry in raw_c:
            val = ""
            if isinstance(entry, str):
                val = entry.strip()
            elif isinstance(entry, dict):
                val = str(entry.get("iso_code") or entry.get("country_code") or entry.get("code") or entry.get("name") or "").strip()
            if not val:
                continue
            if len(val) == 2 and val.isalpha():
                iso = val.upper()
            else:
                iso = COUNTRY_NAME_TO_ISO.get(val.lower(), val.upper()[:6])
            if iso and iso != "ALL" and iso not in codes:
                codes.append(iso)

    if codes:
        tier1_order = {"US": 0, "CA": 1, "GB": 2, "AU": 3, "NZ": 4, "DE": 5, "FR": 6, "NL": 7, "IE": 8}
        codes.sort(key=lambda c: (tier1_order.get(c, 50), c))
        return codes[:8]

    qc = str(query_country or "ALL").strip().upper()
    return ["GLOBAL"] if qc == "ALL" else [qc]


def _collect_image_urls(item: dict[str, Any]) -> list[str]:
    """Collect high-quality single images + carousel/multi-image cards while skipping tiny 60x60 avatars."""
    urls: list[str] = []

    def _add(u: Any) -> None:
        if isinstance(u, str):
            su = u.strip()
            if not su.startswith(("http://", "https://")):
                return
            if "s60x60" in su or "p50x50" in su or "s40x40" in su:
                return
            if su not in urls:
                urls.append(su)

    for k in ("original_image_url", "image_url", "resized_image_url", "thumbnail_url"):
        _add(item.get(k))
    for lk in ("image_urls", "images"):
        val = item.get(lk)
        if isinstance(val, list):
            for entry in val:
                if isinstance(entry, str):
                    _add(entry)
                elif isinstance(entry, dict):
                    _add(entry.get("original_image_url") or entry.get("resized_image_url") or entry.get("url") or entry.get("src"))

    snap = item.get("snapshot")
    if isinstance(snap, dict):
        for img in snap.get("images") or []:
            if isinstance(img, dict):
                _add(img.get("original_image_url") or img.get("resized_image_url") or img.get("url"))
            elif isinstance(img, str):
                _add(img)
        for card in snap.get("cards") or []:
            if isinstance(card, dict):
                _add(card.get("original_image_url") or card.get("resized_image_url") or card.get("url"))
        for ex in snap.get("extra_images") or []:
            if isinstance(ex, dict):
                _add(ex.get("original_image_url") or ex.get("resized_image_url") or ex.get("url"))
            elif isinstance(ex, str):
                _add(ex)
    return urls


def _normalize_raw_ad(item: dict[str, Any], *, provider: str, keyword: str, country: str) -> dict[str, Any] | None:
    snap = item.get("snapshot") if isinstance(item.get("snapshot"), dict) else {}
    ext_id = str(
        item.get("ad_archive_id")
        or item.get("adArchiveId")
        or item.get("archive_id")
        or item.get("id")
        or snap.get("ad_archive_id")
        or ""
    ).strip()

    body_val = item.get("ad_text") or item.get("adContent") or item.get("body") or snap.get("body") or ""
    if isinstance(body_val, dict):
        body_val = body_val.get("text") or body_val.get("markup") or ""
    ad_text = str(body_val or "").strip()

    headline = str(
        item.get("headline")
        or item.get("adTitle")
        or item.get("title")
        or snap.get("title")
        or ""
    ).strip()

    cards = snap.get("cards") if isinstance(snap.get("cards"), list) else []
    if cards and isinstance(cards[0], dict):
        c0 = cards[0]
        if not headline:
            headline = str(c0.get("title") or "").strip()
        if not ad_text:
            ad_text = str(c0.get("body") or "").strip()

    cta = str(
        item.get("cta")
        or item.get("cta_text")
        or item.get("adCallToActionType")
        or snap.get("cta_text")
        or snap.get("cta_type")
        or (cards[0].get("cta_text") if cards and isinstance(cards[0], dict) else "")
        or ""
    ).strip()

    link_url = str(
        item.get("link_url")
        or item.get("linkUrl")
        or item.get("landing_url")
        or snap.get("link_url")
        or (cards[0].get("link_url") if cards and isinstance(cards[0], dict) else "")
        or ""
    ).strip()
    if not link_url and isinstance(snap.get("extra_links"), list) and snap["extra_links"]:
        first_ex = snap["extra_links"][0]
        if isinstance(first_ex, str):
            link_url = first_ex.strip()

    caption_dom = _extract_domain(str(snap.get("caption") or ""))
    landing_domain = str(item.get("landing_domain") or "").strip() or _extract_domain(link_url) or caption_dom

    page_id = str(item.get("page_id") or item.get("pageId") or snap.get("page_id") or "").strip()
    page_name = str(item.get("page_name") or item.get("pageName") or snap.get("page_name") or "").strip()

    started_raw = (
        item.get("started_at")
        or item.get("start_date")
        or item.get("startDate")
        or item.get("start_date_formatted")
        or snap.get("start_date")
    )
    explicit_days = item.get("running_days") if item.get("running_days") is not None else item.get("daysRunning")
    started_iso, running_days = _parse_start_date_and_days(started_raw, explicit_days)
    image_urls = _collect_image_urls(item)
    reached_countries = _extract_reached_countries(item, country)
    display_format = str(snap.get("display_format") or item.get("display_format") or "IMAGE").upper()
    try:
        collation_count = max(1, int(item.get("collation_count") or 1))
    except (TypeError, ValueError):
        collation_count = 1

    if not ext_id:
        seed = f"{provider}:{page_name}:{headline}:{ad_text[:80]}:{image_urls[0] if image_urls else ''}"
        ext_id = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:16]

    return {
        "ext_ad_id": ext_id,
        "provider": provider,
        "keyword": keyword,
        "country": reached_countries[0],
        "countries": reached_countries,
        "page_id": page_id,
        "page_name": page_name,
        "ad_text": ad_text,
        "headline": headline,
        "cta": cta,
        "link_url": link_url,
        "landing_domain": landing_domain,
        "collation_count": collation_count,
        "display_format": display_format,
        "started_at": started_iso,
        "running_days": running_days,
        "image_urls": image_urls,
        "raw_json": json.dumps(item, ensure_ascii=False),
    }


def is_non_latin_script_noise(ad_text: str, headline: str = "") -> bool:
    """Reject non-Latin regional beauty/supplement scripts (Arabic, Thai, Indic, Cyrillic, Hebrew, Hangul)
    while preserving English, Western European Latin, and bilingual English-Chinese B2B factory ads."""
    blob = f"{headline or ''} {ad_text or ''}".strip()
    if not blob:
        return False
    non_latin_cnt = len(_NON_LATIN_REGIONAL_RE.findall(blob))
    latin_cnt = len(_LATIN_LETTER_RE.findall(blob))
    if non_latin_cnt >= 6 and latin_cnt < non_latin_cnt * 3:
        return True
    if len(blob) >= 18 and latin_cnt < 5:
        return True
    return False


def is_long_story_soft_sell(ad_text: str, headline: str = "") -> bool:
    """Return True if `len(ad_text) > 2200` AND copy lacks ALL hard physical peptide/pan-peptide vial anchors."""
    txt = str(ad_text or "")
    if len(txt) <= 2200:
        return False
    blob = f"{headline or ''} {txt}".lower()
    for anchor in HARD_PEPTIDE_PHYSICAL_ANCHORS:
        if anchor == "mg":
            if re.search(r"\b\d*\s*mg\b", blob):
                return False
        elif any(ch in anchor for ch in (" ", "%", "-", "+")):
            if anchor in blob:
                return False
        else:
            if re.search(rf"\b{re.escape(anchor)}\b", blob):
                return False
    return True


def is_cosmetic_or_supplement_noise(
    ad_text: str,
    headline: str,
    exclude_noise_keywords: list[str] | None = None,
    positive_anchor_terms: list[str] | None = None,
    *,
    landing_domain: str = "",
    page_name: str = "",  # retained for compatibility, intentionally NOT used to veto disguised peptide white-pages
) -> bool:
    """Strict noise filter:
    1. Rejects non-Latin regional scripts (Arabic/Thai/Indic/Cyrillic) & >2200-char C-end soft-sell stories.
    2. Scans ONLY `headline + ad_text + landing_domain` against `HARD_VETO_BLACKLIST` (100% One-Vote Veto).
    """
    _ = (positive_anchor_terms, page_name)
    if is_non_latin_script_noise(ad_text, headline):
        return True
    if is_long_story_soft_sell(ad_text, headline):
        return True

    raw_blob = f"{headline or ''} {ad_text or ''} {landing_domain or ''}".lower()
    blob = raw_blob.replace("\u2019", "'").replace("\u2018", "'")

    combined_blacklist = list(HARD_VETO_BLACKLIST)
    if exclude_noise_keywords:
        for kw in exclude_noise_keywords:
            k = str(kw or "").strip().lower().replace("\u2019", "'")
            if k and k not in combined_blacklist:
                combined_blacklist.append(k)

    for term in combined_blacklist:
        t = term.strip().lower()
        if not t:
            continue
        if t == "lash":
            if re.search(r"\blash(es)?\b", blob):
                return True
        elif t in blob:
            return True
    return False


# ---- Three Third-Party Provider Adapters ----

def _fetch_searchapi(
    prov_cfg: dict[str, Any],
    *,
    keyword: str,
    country: str,
    active_status: str,
    media_type: str,
    max_ads: int,
    timeout_sec: float = 30.0,
) -> list[dict[str, Any]]:
    api_key = str(prov_cfg.get("api_key") or "").strip()
    if not api_key:
        raise RuntimeError("SearchAPI.io 未配置 api_key")
    base_url = str(prov_cfg.get("base_url") or "https://www.searchapi.io/api/v1/search").strip()
    engine = str(prov_cfg.get("engine") or "meta_ad_library").strip()

    collected: list[dict[str, Any]] = []
    next_token: str | None = None
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    kw_clean = keyword.strip()
    mtype_clean = str(media_type or "all").strip().lower()

    with httpx.Client(timeout=timeout_sec, follow_redirects=False) as client:
        while len(collected) < max_ads:
            params: dict[str, Any] = {
                "engine": engine,
                "q": kw_clean,
                "country": country.upper(),
                "active_status": active_status,
                "api_key": api_key,
            }
            # V2 High-Recall Upgrade: DO NOT lock `keyword_exact_phrase` on multi-word queries;
            # allow `all` media_type so single images, multi-image grids, and carousels are all captured!
            if mtype_clean not in ("", "all"):
                params["media_type"] = mtype_clean
            if next_token:
                params["next_page_token"] = next_token

            if next_token and len(next_token) > 1200:
                resp = client.post(base_url, headers=headers, data=params)
            else:
                resp = client.get(base_url, headers=headers, params=params)

            if resp.status_code != 200:
                raise RuntimeError(f"SearchAPI HTTP {resp.status_code}: {resp.text[:240]}")
            data = resp.json()
            raw_ads = data.get("ads") or data.get("ad_results") or data.get("results") or []
            if not isinstance(raw_ads, list) or not raw_ads:
                break
            for item in raw_ads:
                if isinstance(item, dict):
                    norm = _normalize_raw_ad(item, provider="searchapi", keyword=keyword, country=country)
                    if norm:
                        collected.append(norm)
                        if len(collected) >= max_ads:
                            break
            pag = data.get("pagination") if isinstance(data.get("pagination"), dict) else {}
            next_token = data.get("next_page_token") or pag.get("next_page_token")
            if not next_token:
                break
    return collected[:max_ads]


def _fetch_scrapecreators(
    prov_cfg: dict[str, Any],
    *,
    keyword: str,
    country: str,
    active_status: str,
    media_type: str,
    max_ads: int,
    timeout_sec: float = 30.0,
) -> list[dict[str, Any]]:
    api_key = str(prov_cfg.get("api_key") or "").strip()
    if not api_key:
        raise RuntimeError("ScrapeCreators 未配置 api_key")
    base_url = str(prov_cfg.get("base_url") or "https://api.scrapecreators.com/v1/facebook/adLibrary/search/ads").strip()
    headers = {"x-api-key": api_key, "Accept": "application/json"}
    collected: list[dict[str, Any]] = []
    cursor: str | None = None

    with httpx.Client(timeout=timeout_sec, follow_redirects=False) as client:
        while len(collected) < max_ads:
            params: dict[str, Any] = {
                "query": keyword,
                "country": country.upper(),
                "status": "ACTIVE" if active_status.lower() == "active" else active_status.upper(),
                "media_type": media_type.upper(),
            }
            if cursor:
                params["cursor"] = cursor
            resp = client.get(base_url, headers=headers, params=params)
            if resp.status_code != 200:
                raise RuntimeError(f"ScrapeCreators HTTP {resp.status_code}: {resp.text[:240]}")
            data = resp.json()
            raw_ads = data.get("searchResults") or data.get("ads") or data.get("results") or data.get("data") or []
            if not isinstance(raw_ads, list) or not raw_ads:
                break
            for item in raw_ads:
                if isinstance(item, dict):
                    norm = _normalize_raw_ad(item, provider="scrapecreators", keyword=keyword, country=country)
                    if norm:
                        collected.append(norm)
                        if len(collected) >= max_ads:
                            break
            cursor = data.get("cursor") or data.get("nextCursor")
            if not cursor:
                break
    return collected[:max_ads]


def _fetch_apify(
    prov_cfg: dict[str, Any],
    *,
    keyword: str,
    country: str,
    active_status: str,
    media_type: str,
    max_ads: int,
    timeout_sec: float = 60.0,
) -> list[dict[str, Any]]:
    api_token = str(prov_cfg.get("api_token") or "").strip()
    if not api_token:
        raise RuntimeError("Apify 未配置 api_token")
    base_url = str(prov_cfg.get("base_url") or "https://api.apify.com/v2").strip().rstrip("/")
    actor_tilde = str(prov_cfg.get("actor_id") or "apify/facebook-ads-scraper").strip().replace("/", "~")
    url = f"{base_url}/acts/{actor_tilde}/run-sync-get-dataset-items"
    body = {
        "searchQueries": [keyword],
        "country": country.upper(),
        "activeStatus": active_status,
        "mediaType": media_type,
        "resultsLimit": max_ads,
    }
    with httpx.Client(timeout=timeout_sec, follow_redirects=False) as client:
        resp = client.post(url, params={"token": api_token}, json=body)
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Apify HTTP {resp.status_code}: {resp.text[:240]}")
        raw_ads = resp.json()
    out: list[dict[str, Any]] = []
    if isinstance(raw_ads, list):
        for item in raw_ads:
            if isinstance(item, dict):
                norm = _normalize_raw_ad(item, provider="apify", keyword=keyword, country=country)
                if norm:
                    out.append(norm)
    return out[:max_ads]


def fetch_from_configured_provider(
    cfg: dict[str, Any],
    *,
    keyword: str,
    country: str,
    max_ads_override: int | None = None,
    provider_override: str | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Dispatch keyword query honoring `default_provider` and strict `auto_fallback` semantics."""
    plan = cfg.get("collection_plan") or {}
    provs = cfg.get("providers") or {}
    primary = str(provider_override or cfg.get("default_provider") or "searchapi").strip().lower()
    auto_fb = bool(cfg.get("auto_fallback", False)) and not provider_override

    candidates = [primary]
    if auto_fb:
        for p in ("searchapi", "scrapecreators", "apify"):
            if p != primary and bool((provs.get(p) or {}).get("enabled")):
                candidates.append(p)

    max_ads = int(max_ads_override or plan.get("max_ads_per_keyword") or 80)
    active_st = str(plan.get("active_status") or "active")
    mtype = str(plan.get("media_type") or "all")

    last_err: Exception | None = None
    for pname in candidates:
        pcfg = provs.get(pname) or {}
        try:
            if pname == "searchapi":
                return pname, _fetch_searchapi(pcfg, keyword=keyword, country=country, active_status=active_st, media_type=mtype, max_ads=max_ads)
            if pname == "scrapecreators":
                return pname, _fetch_scrapecreators(pcfg, keyword=keyword, country=country, active_status=active_st, media_type=mtype, max_ads=max_ads)
            if pname == "apify":
                return pname, _fetch_apify(pcfg, keyword=keyword, country=country, active_status=active_st, media_type=mtype, max_ads=max_ads)
            raise RuntimeError(f"未知采集通道: {pname}")
        except Exception as exc:
            last_err = exc
            if not auto_fb:
                raise
    raise RuntimeError(str(last_err) if last_err else "无可用外部采集通道")


def test_scraper_provider(
    settings: AppSettings,
    *,
    provider: str | None = None,
    keyword: str = "Lyophilized Peptides",
    country: str = "ALL",
    override_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run minimal 1-item connectivity test on `provider` for the `TECH` console."""
    saved_cfg = ensure_scrapers_config(settings)
    cfg = _deep_merge_defaults(saved_cfg, override_config) if override_config else saved_cfg
    prov = str(provider or cfg.get("default_provider") or "searchapi").strip().lower()
    if override_config and isinstance(override_config.get("providers"), dict):
        ov_p = override_config["providers"].get(prov)
        sv_p = (saved_cfg.get("providers") or {}).get(prov) or {}
        if isinstance(ov_p, dict):
            ov_url = str(ov_p.get("base_url") or "").strip()
            sv_url = str(sv_p.get("base_url") or "").strip()
            ov_secret = str(ov_p.get("api_key") or ov_p.get("api_token") or "").strip()
            sv_secret = str(sv_p.get("api_key") or sv_p.get("api_token") or "").strip()
            if ov_url:
                ou = urlparse(ov_url)
                if ou.scheme.lower() not in ("http", "https") or not ou.netloc:
                    return {"ok": False, "provider": prov, "latency_ms": 0, "error": "采集通道测试 URL 仅支持有效的 http/https 地址"}
                su = urlparse(sv_url) if sv_url else None
                host_changed = (su is None) or ((ou.scheme.lower(), ou.netloc.lower()) != (su.scheme.lower(), su.netloc.lower()))
                if host_changed and not ov_secret and sv_secret:
                    return {
                        "ok": False,
                        "provider": prov,
                        "latency_ms": 0,
                        "error": "安全拦截：测试域名与已保存采集通道不一致，禁止自动携带已存密钥，请显式提供新 API Key/Token 后重试",
                    }
    t0 = time.perf_counter()
    try:
        used_prov, items = fetch_from_configured_provider(cfg, keyword=keyword, country=country, max_ads_override=1, provider_override=prov)
        ms = int(round((time.perf_counter() - t0) * 1000))
        sample = items[0] if items else None
        return {
            "ok": True,
            "provider": used_prov,
            "latency_ms": ms,
            "fetched_count": len(items),
            "sample_page_name": sample.get("page_name") if sample else "",
            "sample_headline": sample.get("headline") if sample else "",
        }
    except Exception as exc:
        ms = int(round((time.perf_counter() - t0) * 1000))
        return {"ok": False, "provider": prov, "latency_ms": ms, "error": str(exc)[:300]}


# ---- V2 Heuristic & Multimodal SKU-Bound Funnel Playbook Engine ----

def _heuristic_sku_match(ad: dict[str, Any], funnel_intel: dict[str, Any] | None = None) -> str:
    blob = f"{ad.get('headline') or ''} {ad.get('ad_text') or ''} {json.dumps(funnel_intel or {}, ensure_ascii=False)}".lower()
    if "nad" in blob:
        return "直接套用我方在售主推款 `NAD100 (NAD+ 100mg*10vials, $35)` 作前台合规过审门面图，进站落地页挂 10-Vial Kits 阶梯合集并联动私域承接 `TR20 / RT20` 整盒大单。"
    if "ghk" in blob or "copper" in blob:
        return "直接用我方在售款 `GHK50 (GHK-Cu 50mg*10vials, $45)` 蓝紫冻干瓶实拍作合规替身门面过审，站内捆绑 `BPC10` 科研修复套盒提升客单。"
    if "lipo" in blob or "b12" in blob:
        return "拿我方主推款 `LIPOC (LIPO-C Blend 10ml*10vials, $48)` + `NAD100` 作合规门面引流，承接页用简写代号目录转化 `TR20 / SM10`。"
    if "bpc" in blob:
        return "对标我方在售 `BPC10 (BPC-157 10mg*10vials, $39)` 10支装吸塑盒打头阵引流，复购与私域顺带推 `TR20 / RT20` 高毛利主推款。"
    return "前台用我方 `NAD100 / GHK50` 合规瓶贴或无药名彩盖 10-Vial Kit 门面图过审，落地页/WhatsApp 承接高毛利爆款 `RT20 ($86.3) / TR20 ($55) / RT40 ($148)` 阶梯批发。"


def _heuristic_tag_creative(ad: dict[str, Any], funnel_intel: dict[str, Any] | None = None) -> dict[str, Any]:
    blob = f"{ad.get('headline') or ''} {ad.get('ad_text') or ''}".lower()
    f_intel = funnel_intel or probe_competitor_funnel(ad, enable_network_lp_probe=False)
    if any(k in blob for k in ("hplc", "coa", "janoshik", "chromatogram", "99%", "purity")):
        cat = "HPLC与第三方COA谱图背书"
        hook = "用 >=99% HPLC/COA 纯度核验与科研试剂中性口径做门面，稳过风控同时精准吸纳诊所与批发买家。"
    elif any(k in blob for k in ("factory", "manufacturer", "synthesis", "gmp", "production", "lyophilized", "compound")):
        cat = "源头工厂与冻干产线"
        hook = "主打源头工厂去中间商直供与 OEM 实力，唤醒大额 B2B 拿货询盘。"
    elif any(k in blob for k in ("us warehouse", "domestic", "fast shipping", "cold chain", "delivery", "fedex")):
        cat = "美仓现货与冷链包装"
        hook = "强调现货极速直发与防震冷链整箱交付，打消买家断货与扣关顾虑。"
    elif any(k in blob for k in ("wholesale", "bulk", "moq", "tier", "price list", "distributor")):
        cat = "B2B批发阶梯与询盘转化"
        hook = "以整盒多档批发价目表做钩子，筛除散客直抓高频采购商。"
    else:
        cat = "西林瓶与整盒Kit实拍"
        hook = "以 10 支装吸塑盒/彩盖西林瓶或合规替身瓶门面过审，后端全目录转化高客单品。"

    days = int(ad.get("running_days") or 3)
    base_score = 8.4 if days >= 90 else (7.6 + min(1.4, days / 45.0))
    score = round(min(9.6, base_score), 1)
    return {
        "is_valid_peptide_ad": True,
        "reject_reason": "",
        "visual_category": cat,
        "funnel_summary": f_intel.get("deterministic_funnel_summary") or "",
        "hook_angle": hook,
        "compliance_tactic": hook,
        "sku_match_plan": _heuristic_sku_match(ad, f_intel),
        "adaptation_guide": "45°俯拍我方自有盲标/合规门面 10支装吸塑盒配同批遮敏检测卡，首句主打源头直供与现货速发（重排构图光影确保 pHash <= 85%）。",
        "quality_score": score,
    }


def _vision_tag_creative(
    settings: AppSettings,
    img_bytes: bytes,
    ad: dict[str, Any],
    *,
    funnel_intel: dict[str, Any] | None = None,
    sku_prompt_block: str = "",
) -> tuple[dict[str, Any], int, str]:
    """V2 Multimodal Growth Director Engine:
    Simultaneously consumes: ① Competitor Image + ② Ad Copy/CTA/Longevity + ③ Funnel Penetration Intel + ④ Our `sku_catalog_margins`."""
    f_intel = funnel_intel or probe_competitor_funnel(ad, enable_network_lp_probe=False)
    router = LLMRouter(settings)
    st = router.public_status()
    if not st.get("active"):
        return _heuristic_tag_creative(ad, f_intel), 0, ""

    sku_ctx = sku_prompt_block or (
        "我方独立站核心在售货盘：TR20 (Tirzepatide 20mg*10vials $55), TR30 ($82), RT20 (Retatrutide 20mg*10vials $86.3), "
        "RT40 ($148), SM10 (Semaglutide 10mg*10vials $42), NAD100 (NAD+ 100mg*10vials $35), "
        "LIPOC (LIPO-C Blend 10ml*10vials $48), GHK50 (GHK-Cu 50mg*10vials $45), BPC10 (BPC-157 10mg*10vials $39)。"
    )

    sys_p = (
        "你是【我方跨境多肽与科研西林瓶独立站增长操盘总监】（绝非平台审核员，严禁站在法务视角说教！）。\n"
        "请结合同行广告原图、文案、落地页穿透探针数据与我方真实在售货盘，完成【1. 真伪准入判别】与【2. 四维实战操盘拆解】：\n\n"
        "### 一、真伪准入标准（`is_valid_peptide_ad`）\n"
        "- **必须放行 `true`（高价值目标同行）**：\n"
        "  1) 冻干粉/水剂玻璃西林瓶（Vials）、10支吸塑盒 Kit、彩盖盲标瓶或简写代号瓶（如 TR-20 / RT / GLP）；\n"
        "  2) **`NAD+`、`GHK-Cu`、`LIPO-C`、`B12`、`Glutathione`、`BPC-157` 等泛肽/辅酶注射级科研西林瓶**——注意：这些正是我方核心主推在售品！用 `NAD+` / `GHK-Cu` / `LIPO-C` 作前台合规门面过审、后端全目录或 WhatsApp 转化全系多肽是行业顶级高分打法（若存活 >60 天应给 `8.2 ~ 9.5` 高分，严禁以“NAD+不是多肽”为由降权扣分！）；\n"
        "  3) **多肽/科研化合物源头工厂大楼招牌、GMP无菌车间、冻干机/合成实验室实景、打包冷链泡沫箱、HPLC/Janoshik/COA检测图谱、批发价目表**（即使画面是厂房门头招牌而非微距瓶子，只要主体是多肽/化合物供应链就必须放行 `true`！）。\n"
        "- **必须拦截 `false`（异业噪音）**：\n"
        "  1) 涂抹式面霜/颈霜/眼霜/精华乳液、洗发护发水/生发液、猫狗宠物粮与保健品、普通罐装口服胶原蛋白粉/软糖、服装百货；\n"
        "  2) **只卖空收纳盒/3D打印战术盒/便携胰岛素冷藏包/冰袋配件、本身不卖多肽冻干瓶的周边配件商（如 Protocol Case / PeptiCool）**；\n"
        "  3) **肉毒素（Botulinum Toxin / Nabota / Botox）或玻尿酸水光医美填充针剂**。\n\n"
        "### 二、铁律禁令（零废话 · 零编造赠品 · 零重复前缀！）\n"
        "- **严禁输出**任何“图片不能证明纯度”、“在投天数不代表平台合规”等法务免责废话！\n"
        "- **严禁虚构**我方 `sku_catalog_margins` 里没有卖的周边或赠品（严禁编造“满额送冷藏盒/送收纳盒/送冰砖”等不存在的促销）！\n"
        "- **严禁在字段值开头写标签名或 Emoji**（UI 已自带标题，值里直接写干货，每项 50~110 字讲透底层逻辑）！\n\n"
        "请严格返回以下 JSON 对象（高密度中文操盘干货）：\n"
        "{\n"
        '  "is_valid_peptide_ad": true,\n'
        '  "reject_reason": "若为 false 简述异业噪音类型；若为 true 填空字符串",\n'
        f'  "visual_category": "若为 true，从以下五项选一：{" / ".join(VISUAL_CATEGORIES)}",\n'
        '  "funnel_summary": "讲透对方承接链路与漏斗策略（如 BOF批发报价前置至TOF过滤散客 / 独立站代号盘标价直购 / WhatsApp工厂直聊发价目表）",\n'
        '  "hook_angle": "拆解抗划走心理机制 + 过审巧思 + 是否排除低预算散客（如价格锚定+无药名10支吸塑盒+批次COA权威背书）",\n'
        '  "sku_match_plan": "直接点名我方真实在售 SKU 代码（如 NAD100 / GHK50 / LIPOC / BPC10 / TR20 / RT20 / SM10）给出门面引流与后端高毛利承接组合",\n'
        '  "adaptation_guide": "给出美工重拍景别/光影结构公式（确保 pHash <= 85%）+ 四段式英文文案首句痛点/利益 Hook + 底部明确视觉 CTA",\n'
        '  "quality_score": 8.8\n'
        "}"
    )

    usr_p = (
        f"【我方货盘】{sku_ctx}\n\n"
        f"【同行基础面】主页: {ad.get('page_name') or '-'} · 投放地区: {'/'.join(ad.get('countries') or [ad.get('country') or 'GLOBAL'])}\n"
        f"已存活: {ad.get('running_days') or 0} 天 · 同主页关联在投数: {ad.get('collation_count') or 1} · CTA按钮: {ad.get('cta') or '-'}\n"
        f"标题: {ad.get('headline') or '-'}\n"
        f"正文: {str(ad.get('ad_text') or '')[:900]}\n\n"
        f"【落地页与转化链路穿透实测 `funnel_intel`】\n{json.dumps(f_intel, ensure_ascii=False)}"
    )

    def _strip_dup_label(txt: str) -> str:
        return re.sub(
            r"^[🔗🎯💰🎨\s]*(?:变现链路与落地页穿透|过审巧思与吸睛钩子|对标我方货盘落地打法|美工/投手执行指令|美工指令)\s*[：:]\s*",
            "",
            str(txt or "").strip(),
        )

    res = router.generate_json(usr_p, system_prompt=sys_p, image_bytes=img_bytes, reasoning_effort=None)
    if isinstance(res, dict) and ("is_valid_peptide_ad" in res or res.get("hook_angle")):
        raw_valid = res.get("is_valid_peptide_ad", True)
        is_valid = raw_valid is True or (isinstance(raw_valid, str) and raw_valid.strip().lower() == "true")
        rej_reason = str(res.get("reject_reason") or "").strip()
        if not is_valid:
            return (
                {
                    "is_valid_peptide_ad": False,
                    "reject_reason": rej_reason or "多模态门神判定非多肽/泛肽科研供应链素材",
                    "visual_category": "非多肽噪音已拦截",
                    "funnel_summary": "",
                    "hook_angle": f"[AI门神拦截] {rej_reason or '异业非多肽噪音'}",
                    "compliance_tactic": "",
                    "sku_match_plan": "",
                    "adaptation_guide": "",
                    "quality_score": 0.0,
                },
                1,
                str(st.get("model") or "vision_llm"),
            )

        cat = str(res.get("visual_category") or "").strip()
        if cat not in VISUAL_CATEGORIES:
            cat = _heuristic_tag_creative(ad, f_intel)["visual_category"]

        funnel_sum = _strip_dup_label(strip_preachy_boilerplate(str(res.get("funnel_summary") or ""))) or f_intel.get("deterministic_funnel_summary", "")
        hook_clean = _strip_dup_label(strip_preachy_boilerplate(str(res.get("hook_angle") or res.get("compliance_tactic") or "")))
        comp_clean = _strip_dup_label(strip_preachy_boilerplate(str(res.get("compliance_tactic") or hook_clean)))
        sku_plan = _strip_dup_label(strip_preachy_boilerplate(str(res.get("sku_match_plan") or ""))) or _heuristic_sku_match(ad, f_intel)
        guide = _strip_dup_label(strip_preachy_boilerplate(str(res.get("adaptation_guide") or "")))
        if not guide:
            guide = _heuristic_tag_creative(ad, f_intel)["adaptation_guide"]
        elif "85%" not in guide and "phash" not in guide.lower():
            guide = f"{guide}（调整景别与光影布局，确保重拍后 pHash <= 85%）"

        days = int(ad.get("running_days") or 0)
        try:
            qscore = float(res.get("quality_score") or 8.2)
        except (TypeError, ValueError):
            qscore = 8.2
        if days >= 90 and qscore < 8.0:
            qscore = 8.4
        qscore = round(max(1.0, min(9.8, qscore)), 1)

        return (
            {
                "is_valid_peptide_ad": True,
                "reject_reason": "",
                "visual_category": cat,
                "funnel_summary": funnel_sum,
                "hook_angle": hook_clean or _heuristic_tag_creative(ad, f_intel)["hook_angle"],
                "compliance_tactic": comp_clean or hook_clean,
                "sku_match_plan": sku_plan,
                "adaptation_guide": guide,
                "quality_score": qscore,
            },
            1,
            str(st.get("model") or "vision_llm"),
        )
    return _heuristic_tag_creative(ad, f_intel), 0, ""


def _download_image_bytes(url: str, timeout_sec: float = 18.0) -> bytes | None:
    try:
        with httpx.Client(timeout=timeout_sec, follow_redirects=True) as client:
            r = client.get(url)
            if r.status_code == 200 and r.content and len(r.content) >= 256:
                return r.content
    except Exception:
        return None
    return None


def synthesize_intel_trends(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    min_days: int = 3,
    save_to_global_memory: bool = False,
) -> dict[str, Any]:
    """Synthesize V2 4-Part Growth Director Playbook from `intel_creatives` + `sku_catalog_margins`."""
    rows = con.execute(
        """
        SELECT * FROM intel_creatives
        WHERE archived = 0 AND max_running_days >= ?
        ORDER BY max_running_days DESC, seen_ads_count DESC, quality_score DESC
        LIMIT 40
        """,
        (min_days,),
    ).fetchall()
    if not rows:
        rows = con.execute(
            "SELECT * FROM intel_creatives WHERE archived = 0 ORDER BY max_running_days DESC, seen_ads_count DESC LIMIT 25"
        ).fetchall()

    now = utc_now_iso()
    if not rows:
        md = "当前同行原图库暂无已入库样本；待自动采集任务完成后，将自动生成全球承接链路占比与 5 站赛马选题简报。"
        con.execute(
            "INSERT INTO intel_ai_summaries (sample_count, markdown, model, created_at) VALUES (0, ?, 'local_rule', ?)",
            (md, now),
        )
        con.commit()
        return {"ok": True, "sample_count": 0, "markdown": md, "model": "local_rule", "created_at": now}

    total_n = len(rows)
    funnel_counts: dict[str, int] = {"STOREFRONT_LP": 0, "WHATSAPP_DIRECT": 0, "MESSENGER_OR_IG_DM": 0}
    cat_stats: dict[str, dict[str, Any]] = {}
    for r in rows:
        ft = str(r["funnel_type"] or "WHATSAPP_DIRECT")
        funnel_counts[ft] = funnel_counts.get(ft, 0) + 1
        cat = r["visual_category"] or "西林瓶与整盒Kit实拍"
        s = cat_stats.setdefault(cat, {"cnt": 0, "max_days": 0, "seen_sum": 0})
        s["cnt"] += 1
        s["max_days"] = max(s["max_days"], int(r["max_running_days"] or 0))
        s["seen_sum"] += int(r["seen_ads_count"] or 1)

    ranked_cats = sorted(cat_stats.items(), key=lambda kv: (-kv[1]["cnt"], -kv[1]["max_days"]))
    lp_pct = round(funnel_counts.get("STOREFRONT_LP", 0) * 100.0 / total_n)
    wa_pct = round(funnel_counts.get("WHATSAPP_DIRECT", 0) * 100.0 / total_n)
    dm_pct = max(0, 100 - lp_pct - wa_pct)

    lines = [
        f"1. **全球长寿同行主流承接链路占比（样本 `{total_n}` 组去重爆款）**：独立站直购落地页占 `{lp_pct}%`、WhatsApp 工厂/批发直聊占 `{wa_pct}%`、主页私信报价占 `{dm_pct}%`。",
        f"2. **最稳过审门面策略**：以 `{ranked_cats[0][0]}`（最长存活 `{ranked_cats[0][1]['max_days']}` 天）结合 `NAD+ / GHK-Cu / LIPO-C` 合规替身瓶或无药名彩盖 10-Vial Kit 打头阵过审。",
        "3. **同行价格带与转化钩子**：独立站多采用简写代号盘或合规门面目录承接，叠加整盒多档批发阶梯价与页内悬浮 WhatsApp 承接大单。",
        "4. **本周 5 站 `30% ABO 赛马池` 直发选题**：① `NAD100 + GHK50` 双拼合规门面图跳 10-Vial Kits 专辑页；② 彩盖盲标 10支装吸塑盒 + 遮敏 HPLC 谱图卡引流 `RT20 / TR20`；③ 冷链整箱现货打包实拍配阶梯报价钩子测 B2B 批发询盘（美工重拍确保 `pHash <= 85%`）。",
    ]
    md = "\n".join(lines)
    model_used = "local_quant"

    sku_ctx = load_our_sku_catalog_prompt_block(con)
    router = LLMRouter(settings)
    if router.public_status()["active"]:
        digest_items = [
            {
                "page": r["page_name"],
                "countries": json.loads(r["countries_json"] or '["GLOBAL"]'),
                "running_days": r["max_running_days"],
                "seen_ads": r["seen_ads_count"],
                "category": r["visual_category"],
                "funnel_type": r["funnel_type"],
                "funnel_badge": r["funnel_badge"],
                "funnel_summary": r["funnel_summary"],
                "hook_angle": r["hook_angle"],
                "sku_match": r["sku_match_plan"],
            }
            for r in rows[:28]
        ]
        sys_p = (
            "你是我方多肽与科研西林瓶独立站首席创意策略总监。请基于已抓取的长寿同行样本与我方真实在售货盘，撰写一份高含金量《全球同行广告策略洞察与可迁移创意报告》（结构化 Markdown，约 600~1100 字，零法务废话）：\n"
            "### 一、竞品整体策略与漏斗前置洞察\n"
            "- 量化承接链路占比，拆解长寿同行如何通过『BOF 批发/纯度强卖点前置至 TOF』主动排除个人低预算散客、精准喂养像素，以及主流过审门面打法。\n"
            "### 二、3 套可迁移创意公式\n"
            "- 每套含：`📐 结构公式` + `🎯 适用阶段` + `✅ 抗划走与高转化原因` + `💬 结合我方真实在售 SKU 代码的实拍与首句英文 Hook 示例`（确保构图重排 `pHash <= 85%`，严禁编造冷藏盒/冰袋等我方未售赠品）。\n"
            "### 三、本周 5 站 TOF / MOF / BOF 赛马排布表\n"
            "- 用简洁 Markdown 表格给出顶层筛客、中层 COA 建信、底层阶梯收割的具体素材形式与 CTA 建议。"
        )
        usr_p = (
            f"{sku_ctx}\n"
            f"链路统计：独立站 {funnel_counts.get('STOREFRONT_LP', 0)} 组 ({lp_pct}%)，"
            f"WhatsApp 直聊 {funnel_counts.get('WHATSAPP_DIRECT', 0)} 组 ({wa_pct}%)，"
            f"主页私信 {funnel_counts.get('MESSENGER_OR_IG_DM', 0)} 组 ({dm_pct}%)。\n"
            f"去重长寿样本明细：\n{json.dumps(digest_items[:20], ensure_ascii=False)}"
        )
        ai_txt = router.generate_text(usr_p, system_prompt=sys_p, use_pro=False, reasoning_effort="low")
        if not ai_txt or len(ai_txt.strip()) < 30:
            ai_txt = router.generate_text(usr_p, system_prompt=sys_p, use_pro=True, reasoning_effort="low")
        if ai_txt and len(ai_txt.strip()) >= 30:
            cleaned_md = strip_preachy_boilerplate(ai_txt.strip())
            # Collapse accidental `-\n**①` onto one line, then split inline bullets cleanly
            cleaned_md = re.sub(r"(?m)^([-*])\s*\r?\n\s*", r"\1 ", cleaned_md)
            cleaned_md = re.sub(r"(?<!\n)\s+(?=[-*]\s+\**[①②③④1-4])", "\n", cleaned_md)
            md = cleaned_md
            model_used = str(router.public_status().get("model") or "llm")

    con.execute(
        "INSERT INTO intel_ai_summaries (sample_count, markdown, model, created_at) VALUES (?, ?, ?, ?)",
        (len(rows), md, model_used, now),
    )
    con.commit()

    if save_to_global_memory:
        from ..ai.memory_vault import upsert_playbook_rule

        top_cat = ranked_cats[0][0] if ranked_cats else "西林瓶与整盒Kit实拍"
        clean_rule_body = (
            f"全球长寿同行承接链路以独立站直购（{lp_pct}%）与 WhatsApp 直聊（{wa_pct}%）为主，主导视觉流派为「{top_cat}」；"
            f"新测素材优先采用我方 NAD100 / GHK50 / LIPOC 合规门面瓶或彩盖无标 10 支盒过审，后端转化 TR20 / RT20 主力款。"
        )
        upsert_playbook_rule(
            con,
            title_cn=f"外部长寿同行过审与承接共识（主导流派：{top_cat}）",
            rule_text_cn=clean_rule_body,
            source_label="复盘提炼",
            rule_code="R_PLAYBOOK_INTEL_CONSENSUS",
        )

    return {"ok": True, "sample_count": len(rows), "markdown": md, "model": model_used, "created_at": now}


def reanalyze_existing_intel_creatives(settings: AppSettings, con: sqlite3.Connection) -> dict[str, Any]:
    """Re-run V2 Funnel Penetration Probe + SKU-bound Gemini 4 Vision breakdown on all active `intel_creatives`."""
    init_schema(con)
    sku_block = load_our_sku_catalog_prompt_block(con)
    lp_cache: dict[str, dict[str, Any]] = {}
    rows = con.execute("SELECT * FROM intel_creatives WHERE archived = 0 ORDER BY id ASC").fetchall()
    updated_ids: list[int] = []

    for r in rows:
        cid = int(r["id"])
        abs_img = settings.intel_media_dir / str(r["image_path"] or "")
        if not abs_img.exists():
            continue
        try:
            countries_list = json.loads(r["countries_json"] or '["US"]')
        except ValueError:
            countries_list = ["US"]
        ad_stub = {
            "ext_ad_id": r["ext_ad_id"],
            "page_name": r["page_name"],
            "landing_domain": r["landing_domain"],
            "link_url": r["link_url"] or (f"https://{r['landing_domain']}" if r["landing_domain"] else ""),
            "cta": r["cta"],
            "collation_count": r["collation_count"] or 1,
            "country": countries_list[0] if countries_list else "GLOBAL",
            "countries": countries_list,
            "running_days": r["max_running_days"],
            "headline": r["headline"],
            "ad_text": r["ad_text"],
        }
        f_intel = probe_competitor_funnel(ad_stub, lp_cache=lp_cache, enable_network_lp_probe=True)
        tag_info, ai_flag, ai_mod = _vision_tag_creative(
            settings,
            abs_img.read_bytes(),
            ad_stub,
            funnel_intel=f_intel,
            sku_prompt_block=sku_block,
        )
        if not tag_info.get("is_valid_peptide_ad", True):
            con.execute("UPDATE intel_creatives SET archived = 1 WHERE id = ?", (cid,))
            continue
        con.execute(
            """
            UPDATE intel_creatives
            SET link_url = ?,
                funnel_type = ?,
                funnel_badge = ?,
                funnel_summary = ?,
                visual_category = ?,
                hook_angle = ?,
                compliance_tactic = ?,
                sku_match_plan = ?,
                adaptation_guide = ?,
                funnel_intel_json = ?,
                quality_score = ?,
                ai_tagged = ?,
                ai_model = ?
            WHERE id = ?
            """,
            (
                f_intel.get("link_url") or "",
                f_intel["funnel_type"],
                f_intel["funnel_badge"],
                tag_info["funnel_summary"],
                tag_info["visual_category"],
                tag_info["hook_angle"],
                tag_info["compliance_tactic"],
                tag_info["sku_match_plan"],
                tag_info["adaptation_guide"],
                json.dumps(f_intel, ensure_ascii=False),
                tag_info["quality_score"],
                ai_flag,
                ai_mod,
                cid,
            ),
        )
        updated_ids.append(cid)
    con.commit()
    if updated_ids:
        synthesize_intel_trends(settings, con, min_days=3, save_to_global_memory=False)
    return {"ok": True, "reanalyzed_count": len(updated_ids), "updated_ids": updated_ids}


# ---- Main V2 Automated Pipeline (Fetch -> Noise/Script Filter -> Parallel Download & Dedup -> Funnel Probe + SKU Vision) ----

def run_collection_pipeline(
    settings: AppSettings,
    *,
    trigger_source: str = "manual",
    max_keywords_limit: int | None = None,
    max_ads_override: int | None = None,
) -> dict[str, Any]:
    """Execute full V2 pipeline with global `ALL` recall, multi-card extraction, 64-bit pHash dedup, Funnel Probe & SKU-aware Vision."""
    if not _INTEL_RUN_LOCK.acquire(blocking=False):
        return {"ok": False, "error": "已有采集流水线正在运行中，请稍候查看日志"}

    try:
        cfg = ensure_scrapers_config(settings)
        plan = cfg.get("collection_plan") or {}
        provider_primary = str(cfg.get("default_provider") or "searchapi").strip().lower()
        countries = [str(c).strip().upper() for c in (plan.get("countries") or ["ALL"]) if str(c).strip()] or ["ALL"]
        keywords = [str(k).strip() for k in (plan.get("watch_keywords") or []) if str(k).strip()]
        for pg in plan.get("watch_page_ids_or_urls") or []:
            if str(pg).strip():
                keywords.append(str(pg).strip())
        if max_keywords_limit and max_keywords_limit > 0:
            keywords = keywords[:max_keywords_limit]

        min_days = int(plan.get("min_running_days") or 3)
        phash_thresh = float(plan.get("phash_dedup_threshold") or 0.90)
        ai_auto = bool(plan.get("ai_auto_tag", True))
        neg_words = list(plan.get("exclude_noise_keywords") or [])
        pos_words = list(plan.get("positive_anchor_terms") or [])

        started_at = utc_now_iso()
        con = connect_db(settings.db_path)
        init_schema(con)
        try:
            sku_prompt_block = load_our_sku_catalog_prompt_block(con)
            cur = con.execute(
                """
                INSERT INTO intel_runs (provider, trigger_source, status, keywords_count, started_at)
                VALUES (?, ?, 'running', ?, ?)
                """,
                (provider_primary, trigger_source, len(keywords) * len(countries), started_at),
            )
            run_id = int(cur.lastrowid)
            con.commit()

            fetched_count = 0
            filtered_short_lived = 0
            filtered_noise = 0
            dedup_merged_count = 0
            downloaded_new_count = 0
            ai_tagged_count = 0
            provider_used = provider_primary
            errors: list[str] = []

            # Preload ALL existing clusters (INCLUDING `archived = 1` blacklisted/rejected items!)
            existing_clusters: list[dict[str, Any]] = []
            known_cluster_keys: set[str] = set()
            for r in con.execute(
                "SELECT id, cluster_key, sha256, md5, phash, countries_json, seen_ad_ids_json, max_running_days, seen_ads_count, collation_count, archived FROM intel_creatives"
            ).fetchall():
                d = dict(r)
                known_cluster_keys.add(str(d["cluster_key"]))
                try:
                    d["_countries"] = set(json.loads(d.get("countries_json") or '["GLOBAL"]'))
                except ValueError:
                    d["_countries"] = {"GLOBAL"}
                try:
                    d["_seen_ids"] = set(json.loads(d.get("seen_ad_ids_json") or "[]"))
                except ValueError:
                    d["_seen_ids"] = set()
                existing_clusters.append(d)

            # Step 1: Fetch across countries × keywords
            all_fetched: list[dict[str, Any]] = []
            for cc in countries:
                for kw in keywords:
                    try:
                        used_p, batch = fetch_from_configured_provider(
                            cfg,
                            keyword=kw,
                            country=cc,
                            max_ads_override=max_ads_override,
                        )
                        provider_used = used_p
                        all_fetched.extend(batch)
                    except Exception as exc:
                        errors.append(f"[{cc}/{kw}] {str(exc)[:180]}")
                        if not cfg.get("auto_fallback", False) and not all_fetched:
                            raise RuntimeError(errors[-1]) from exc

            fetched_count = len(all_fetched)
            ym_folder = datetime.now(timezone.utc).strftime("%Y-%m")
            target_dir = settings.intel_media_dir / ym_folder
            target_dir.mkdir(parents=True, exist_ok=True)

            # Step 2: Fast text/longevity filter & expand multi-card / carousel candidate image tasks
            candidate_img_jobs: list[tuple[dict[str, Any], list[str]]] = []
            for ad in all_fetched:
                rdays = ad.get("running_days")
                if rdays is not None and int(rdays) < min_days:
                    filtered_short_lived += 1
                    continue
                if is_cosmetic_or_supplement_noise(
                    ad.get("ad_text") or "",
                    ad.get("headline") or "",
                    neg_words,
                    pos_words,
                    landing_domain=ad.get("landing_domain") or "",
                ):
                    filtered_noise += 1
                    continue
                img_urls = ad.get("image_urls") or []
                if not img_urls:
                    continue
                fmt = str(ad.get("display_format") or "IMAGE").upper()
                if fmt in ("CAROUSEL", "MULTI_IMAGES", "DCO") and len(img_urls) > 1:
                    # Extract up to 3 distinct cards from carousels/multi-image sets
                    for card_idx, u in enumerate(img_urls[:3]):
                        ad_card = dict(ad)
                        if card_idx > 0:
                            ad_card["ext_ad_id"] = f"{ad['ext_ad_id']}_c{card_idx + 1}"
                        candidate_img_jobs.append((ad_card, [u]))
                else:
                    candidate_img_jobs.append((ad, img_urls[:2]))

            # Step 3: Download candidate images in parallel (`max_workers=8`)
            def _dl_job(job: tuple[dict[str, Any], list[str]]) -> tuple[dict[str, Any], bytes | None]:
                ad_item, urls = job
                for u in urls:
                    b = _download_image_bytes(u)
                    if b:
                        return ad_item, b
                return ad_item, None

            downloaded_pairs: list[tuple[dict[str, Any], bytes]] = []
            if candidate_img_jobs:
                with ThreadPoolExecutor(max_workers=min(8, len(candidate_img_jobs))) as dl_pool:
                    for ad_item, b in dl_pool.map(_dl_job, candidate_img_jobs):
                        if b:
                            downloaded_pairs.append((ad_item, b))

            # Step 4: Sequential exact + 64-bit `pHash >= 0.90` dedup against DB & current-batch clusters!
            pending_new_clusters: list[dict[str, Any]] = []
            touched_existing_ids: set[int] = set()

            for ad, img_bytes in downloaded_pairs:
                try:
                    sha256_hex = hashlib.sha256(img_bytes).hexdigest()
                    md5_hex, phash_hex = compute_bytes_md5_and_phash(img_bytes)
                    rdays = ad.get("running_days")
                    eff_days = int(rdays) if rdays is not None else min_days
                    ad_countries = set(ad.get("countries") or [ad.get("country") or "GLOBAL"])

                    matched_cluster = None
                    for cl in existing_clusters:
                        if sha256_hex == cl.get("sha256") or md5_hex == cl.get("md5"):
                            matched_cluster = cl
                            break
                        if phash_hex and cl.get("phash") and phash_similarity(phash_hex, cl["phash"]) >= phash_thresh:
                            matched_cluster = cl
                            break

                    if matched_cluster is not None:
                        if int(matched_cluster.get("archived") or 0) == 1:
                            filtered_noise += 1
                            continue
                        dedup_merged_count += 1
                        base_ext_id = str(ad["ext_ad_id"]).split("_c")[0]
                        if base_ext_id not in matched_cluster["_seen_ids"]:
                            matched_cluster["_seen_ids"].add(base_ext_id)
                            matched_cluster["seen_ads_count"] = int(matched_cluster["seen_ads_count"] or 1) + 1
                        if ad_countries != {"GLOBAL"} and matched_cluster["_countries"] == {"GLOBAL"}:
                            matched_cluster["_countries"] = set(ad_countries)
                        elif ad_countries != {"GLOBAL"}:
                            matched_cluster["_countries"].discard("GLOBAL")
                            matched_cluster["_countries"].update(ad_countries)
                        matched_cluster["max_running_days"] = max(int(matched_cluster["max_running_days"] or 0), eff_days)
                        matched_cluster["collation_count"] = max(
                            int(matched_cluster.get("collation_count") or 1), int(ad.get("collation_count") or 1)
                        )
                        if matched_cluster.get("id"):
                            touched_existing_ids.add(int(matched_cluster["id"]))
                        continue

                    cluster_key = f"cl_{phash_hex or sha256_hex[:16]}"
                    if cluster_key in known_cluster_keys:
                        cluster_key = f"cl_{sha256_hex[:16]}"
                    if cluster_key in known_cluster_keys:
                        cluster_key = f"cl_{sha256_hex[:24]}"
                    known_cluster_keys.add(cluster_key)

                    base_ext_id = str(ad["ext_ad_id"]).split("_c")[0]
                    new_cl = {
                        "id": 0,
                        "cluster_key": cluster_key,
                        "ad": ad,
                        "img_bytes": img_bytes,
                        "sha256": sha256_hex,
                        "md5": md5_hex,
                        "phash": phash_hex,
                        "archived": 0,
                        "seen_ads_count": 1,
                        "max_running_days": eff_days,
                        "collation_count": max(1, int(ad.get("collation_count") or 1)),
                        "_countries": set(ad_countries),
                        "_seen_ids": {base_ext_id},
                    }
                    existing_clusters.append(new_cl)
                    pending_new_clusters.append(new_cl)
                except Exception as dedup_exc:
                    errors.append(f"[dedup:{ad.get('ext_ad_id')}] {str(dedup_exc)[:140]}")

            # Flush merged updates on pre-existing DB rows
            now_ts = utc_now_iso()
            for cl in existing_clusters:
                cid = int(cl.get("id") or 0)
                if cid and cid in touched_existing_ids:
                    con.execute(
                        """
                        UPDATE intel_creatives
                        SET seen_ads_count = ?,
                            seen_ad_ids_json = ?,
                            max_running_days = ?,
                            collation_count = ?,
                            countries_json = ?,
                            last_seen_at = ?
                        WHERE id = ?
                        """,
                        (
                            cl["seen_ads_count"],
                            json.dumps(sorted(cl["_seen_ids"]), ensure_ascii=False),
                            cl["max_running_days"],
                            cl.get("collation_count") or 1,
                            json.dumps(sorted(cl["_countries"]), ensure_ascii=False),
                            now_ts,
                            cid,
                        ),
                    )
            con.commit()

            # Step 5: Concurrent Funnel Penetration Probe + SKU-Bound Multimodal Vision (`max_workers=6`)
            lp_cache: dict[str, dict[str, Any]] = {}
            lp_lock = threading.Lock()

            def _analyze_new_cluster(cl_item: dict[str, Any]) -> dict[str, Any]:
                ad_obj = dict(cl_item["ad"])
                ad_obj["running_days"] = cl_item["max_running_days"]
                ad_obj["countries"] = sorted(cl_item["_countries"])
                ad_obj["collation_count"] = cl_item["collation_count"]

                # Thread-safe LP cache lookup
                dom_key = str(ad_obj.get("link_url") or ad_obj.get("landing_domain") or "")
                cached_lp = None
                with lp_lock:
                    if dom_key and dom_key in lp_cache:
                        cached_lp = lp_cache[dom_key]
                local_cache = {dom_key: cached_lp} if cached_lp is not None else {}
                f_intel = probe_competitor_funnel(ad_obj, lp_cache=local_cache, enable_network_lp_probe=True)
                if local_cache:
                    with lp_lock:
                        lp_cache.update(local_cache)

                if ai_auto:
                    tag_info, ai_flag, ai_mod = _vision_tag_creative(
                        settings,
                        cl_item["img_bytes"],
                        ad_obj,
                        funnel_intel=f_intel,
                        sku_prompt_block=sku_prompt_block,
                    )
                else:
                    tag_info, ai_flag, ai_mod = _heuristic_tag_creative(ad_obj, f_intel), 0, ""

                cl_item["f_intel"] = f_intel
                cl_item["tag_info"] = tag_info
                cl_item["ai_flag"] = ai_flag
                cl_item["ai_mod"] = ai_mod
                return cl_item

            analyzed_clusters: list[dict[str, Any]] = []
            if pending_new_clusters:
                with ThreadPoolExecutor(max_workers=min(6, len(pending_new_clusters))) as ai_pool:
                    for res_cl in ai_pool.map(_analyze_new_cluster, pending_new_clusters):
                        analyzed_clusters.append(res_cl)

            # Persist analyzed clusters cleanly on the main SQLite connection
            for cl_item in analyzed_clusters:
                try:
                    ad = cl_item["ad"]
                    f_intel = cl_item["f_intel"]
                    tag_info = cl_item["tag_info"]
                    ai_flag = cl_item["ai_flag"]
                    ai_mod = cl_item["ai_mod"]
                    sha256_hex = cl_item["sha256"]

                    is_valid_peptide = bool(tag_info.get("is_valid_peptide_ad", True))
                    archived_init = 0 if is_valid_peptide else 1
                    rel_img_path = f"{ym_folder}/{sha256_hex[:16]}.jpg"

                    if is_valid_peptide:
                        abs_img_path = settings.intel_media_dir / rel_img_path
                        abs_img_path.parent.mkdir(parents=True, exist_ok=True)
                        if not abs_img_path.exists():
                            abs_img_path.write_bytes(cl_item["img_bytes"])
                        downloaded_new_count += 1
                        if ai_flag:
                            ai_tagged_count += 1
                    else:
                        filtered_noise += 1

                    now_row = utc_now_iso()
                    con.execute(
                        """
                        INSERT INTO intel_creatives (
                            cluster_key, ext_ad_id, provider, keyword, countries_json,
                            page_id, page_name, landing_domain, link_url, ad_text, headline, cta, collation_count,
                            image_path, sha256, md5, phash, started_at, max_running_days,
                            seen_ads_count, seen_ad_ids_json, visual_category,
                            funnel_type, funnel_badge, funnel_summary,
                            hook_angle, compliance_tactic, sku_match_plan, adaptation_guide, funnel_intel_json,
                            quality_score, ai_tagged, ai_model, starred, archived, first_seen_at, last_seen_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                        ON CONFLICT(cluster_key) DO UPDATE SET
                            seen_ads_count = CASE WHEN intel_creatives.archived = 0 THEN MAX(intel_creatives.seen_ads_count, excluded.seen_ads_count) ELSE intel_creatives.seen_ads_count END,
                            max_running_days = MAX(intel_creatives.max_running_days, excluded.max_running_days),
                            collation_count = MAX(intel_creatives.collation_count, excluded.collation_count),
                            last_seen_at = excluded.last_seen_at
                        """,
                        (
                            cl_item["cluster_key"],
                            str(ad["ext_ad_id"]).split("_c")[0],
                            ad["provider"],
                            ad["keyword"],
                            json.dumps(sorted(cl_item["_countries"]), ensure_ascii=False),
                            ad["page_id"],
                            ad["page_name"],
                            ad["landing_domain"],
                            f_intel.get("link_url") or ad.get("link_url") or "",
                            ad["ad_text"],
                            ad["headline"],
                            ad["cta"],
                            cl_item["collation_count"],
                            rel_img_path,
                            sha256_hex,
                            cl_item["md5"],
                            cl_item["phash"],
                            ad["started_at"],
                            cl_item["max_running_days"],
                            cl_item["seen_ads_count"],
                            json.dumps(sorted(cl_item["_seen_ids"]), ensure_ascii=False),
                            tag_info["visual_category"],
                            f_intel["funnel_type"],
                            f_intel["funnel_badge"],
                            tag_info["funnel_summary"],
                            tag_info["hook_angle"],
                            tag_info["compliance_tactic"],
                            tag_info["sku_match_plan"],
                            tag_info["adaptation_guide"],
                            json.dumps(f_intel, ensure_ascii=False),
                            tag_info["quality_score"],
                            ai_flag,
                            ai_mod,
                            archived_init,
                            now_row,
                            now_row,
                        ),
                    )
                except Exception as ins_exc:
                    errors.append(f"[insert:{cl_item.get('cluster_key')}] {str(ins_exc)[:160]}")
            con.commit()

            if downloaded_new_count > 0 or dedup_merged_count > 0:
                synthesize_intel_trends(settings, con, min_days=3, save_to_global_memory=False)
                try:
                    from ..config.dynamic_registry import DynamicRegistry
                    from ..engines.sku_market_demand import sync_external_sku_heat_from_intel

                    sync_external_sku_heat_from_intel(DynamicRegistry(con))
                except Exception:
                    pass

            finished_at = utc_now_iso()
            err_msg = "; ".join(errors[:3]) if errors else ""
            final_status = "ok" if (fetched_count > 0 or not errors) else "warn"
            con.execute(
                """
                UPDATE intel_runs
                SET provider = ?, status = ?, fetched_count = ?, filtered_short_lived = ?,
                    filtered_noise = ?, dedup_merged_count = ?, downloaded_new_count = ?,
                    ai_tagged_count = ?, error_message = ?, finished_at = ?
                WHERE id = ?
                """,
                (
                    provider_used,
                    final_status,
                    fetched_count,
                    filtered_short_lived,
                    filtered_noise,
                    dedup_merged_count,
                    downloaded_new_count,
                    ai_tagged_count,
                    err_msg,
                    finished_at,
                    run_id,
                ),
            )
            con.commit()
            run_row = dict(con.execute("SELECT * FROM intel_runs WHERE id = ?", (run_id,)).fetchone())
            return {"ok": True, "run": run_row}
        except Exception as exc:
            finished_at = utc_now_iso()
            con.execute(
                "UPDATE intel_runs SET status = 'error', error_message = ?, finished_at = ? WHERE id = ?",
                (str(exc)[:400], finished_at, run_id),
            )
            con.commit()
            run_row = dict(con.execute("SELECT * FROM intel_runs WHERE id = ?", (run_id,)).fetchone())
            return {"ok": False, "error": str(exc)[:400], "run": run_row}
        finally:
            con.close()
    finally:
        _INTEL_RUN_LOCK.release()


# ---- Read Views for TECH Console (Zero Financial Data) & ADMIN Gallery (Zero Secrets) ----

def get_tech_console_overview(settings: AppSettings, con: sqlite3.Connection) -> dict[str, Any]:
    """Build `GET /api/tech/overview` response: masked configs, `intel_runs` logs, and 100% zero-financial site health."""
    scrapers_masked = get_masked_scrapers_config(settings)
    llm_status = LLMRouter(settings).public_status(is_admin=True)
    runs = [
        dict(r)
        for r in con.execute("SELECT * FROM intel_runs ORDER BY id DESC LIMIT 20").fetchall()
    ]
    last_ok = con.execute("SELECT finished_at FROM intel_runs WHERE status IN ('ok','warn') ORDER BY id DESC LIMIT 1").fetchone()
    last_ok_at = last_ok["finished_at"] if last_ok else None
    interval_h = int((scrapers_masked.get("collection_plan") or {}).get("interval_hours") or 12)
    sched_on = bool((scrapers_masked.get("collection_plan") or {}).get("schedule_enabled", True))
    next_due_at = None
    if sched_on and last_ok_at:
        try:
            dt = datetime.fromisoformat(str(last_ok_at).replace("Z", "+00:00"))
            next_due_at = datetime.fromtimestamp(dt.timestamp() + interval_h * 3600, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            next_due_at = None

    total_creatives = int(
        con.execute("SELECT COUNT(*) AS n FROM intel_creatives WHERE archived = 0 AND COALESCE(provider, '') != 'SEED_DEMO'").fetchone()["n"] or 0
    )

    from ..engines.topology_auditor import _scrub_tech_safe_text, audit_data_topology_health

    primary_by_site = {
        str(r["site_id"]): str(r["user_id"])
        for r in con.execute(
            """
            SELECT site_id, user_id
            FROM site_buyer_assignments
            WHERE effective_to_gmt IS NULL AND assignment_role = 'PRIMARY_BUYER'
            """
        ).fetchall()
    }
    active_buyers = [
        {
            "user_id": str(r["user_id"]),
            "buyer_code": str(r["buyer_code"] or ""),
            "display_name": _scrub_tech_safe_text(str(r["display_name"] or "")),
        }
        for r in con.execute(
            """
            SELECT user_id, buyer_code, display_name
            FROM users_and_buyers
            WHERE role = 'BUYER' AND is_active = 1
            ORDER BY buyer_code ASC, user_id ASC
            """
        ).fetchall()
    ]

    site_health: list[dict[str, Any]] = []
    for s in con.execute(
        """
        SELECT site_id, site_display_name, current_brand_name, enforce_exclusive_brand,
               active_clean_domain, capi_primary_slot, has_cloak_enabled, default_age_range,
               store_api_base_url, store_api_hmac_secret, bridge_site_key, store_timezone,
               bridge_last_sync_at, bridge_last_status, bridge_last_latency_ms, bridge_last_error, bridge_alerts_json,
               site_status, is_active, updated_at
        FROM sites ORDER BY site_id
        """
    ).fetchall():
        sid = s["site_id"]
        last_csv = con.execute(
            "SELECT MAX(imported_at) AS last_imp, snapshot_kind FROM ad_insights_snapshots WHERE site_id = ?",
            (sid,),
        ).fetchone()
        last_vis = con.execute(
            "SELECT MAX(visited_at_gmt) AS last_v FROM visitor_profiles_14d WHERE site_id = ?",
            (sid,),
        ).fetchone()
        has_csv = bool(last_csv and last_csv["last_imp"])
        has_vis = bool(last_vis and last_vis["last_v"])
        base_url = str(s["store_api_base_url"] or "").strip()
        is_live_bridge = bool(base_url and not base_url.lower().startswith("local://") and "mock" not in base_url.lower())
        alerts_obj: dict[str, Any] = {}
        try:
            alerts_obj = json.loads(s["bridge_alerts_json"] or "{}") if s["bridge_alerts_json"] else {}
        except ValueError:
            alerts_obj = {}
        from .store_sync import enrich_site_bridge_alerts

        alerts_obj = enrich_site_bridge_alerts(con, sid, alerts_obj)
        unreg_cnt = int(alerts_obj.get("actionable_unreg_ads_count") or 0)
        miss_cnt = int(alerts_obj.get("actionable_missing_param_ads_count") or 0)
        noise_cnt = int(alerts_obj.get("noise_unreg_count") or 0)
        untagged_pct = float(alerts_obj.get("untagged_share_pct") or 0.0)
        untagged_alert = bool(alerts_obj.get("untagged_alert"))
        is_partial = bool(alerts_obj.get("partial"))
        is_truncated = bool(alerts_obj.get("orders_truncated"))
        b_status = str(s["bridge_last_status"] or ("NEVER" if is_live_bridge else "MOCK"))
        b_err_safe = _scrub_tech_safe_text(str(s["bridge_last_error"] or "")) or None

        diag_parts = []
        if is_live_bridge:
            if b_status == "OK":
                diag_parts.append(f"双桥连通正常({s['bridge_last_latency_ms'] or 0}ms)")
            elif b_status == "ERROR":
                diag_parts.append(f"双桥异常：{b_err_safe or '请排查连通性与密钥'}")
            else:
                diag_parts.append("双桥尚未同步")
        else:
            diag_parts.append("本地模拟站点(local://)")
        if is_partial:
            diag_parts.append("最近拉取部分分段告警(partial)")
        if is_truncated:
            diag_parts.append("区间单量超5000条已截断(建议按周拉)")
        if unreg_cnt > 0 or miss_cnt > 0 or untagged_alert:
            diag_parts.append(f"漏参报警：未登记{unreg_cnt}条 / 漏参{miss_cnt}条 / 未带参占比{untagged_pct:.1f}%")
        elif noise_cnt > 0:
            diag_parts.append(f"已过滤爬虫/0流量噪音{noise_cnt}条")
        elif has_csv and has_vis:
            diag_parts.append("离线报表与进站探针正常")
        elif has_csv:
            diag_parts.append("可点击同步独立站真值或核查前端探针")

        site_health.append(
            {
                "site_id": sid,
                "site_display_name": _scrub_tech_safe_text(s["site_display_name"]),
                "current_brand_name": _scrub_tech_safe_text(str(s["current_brand_name"] or "VialCove")),
                "enforce_exclusive_brand": bool(s["enforce_exclusive_brand"]),
                "domain": s["active_clean_domain"],
                "default_age_range": str(s["default_age_range"] or "30-65+"),
                "has_cloak_enabled": bool(s["has_cloak_enabled"]),
                "site_status": str(s["site_status"] or "ACTIVE"),
                "primary_user_id": primary_by_site.get(sid, ""),
                "bridge_site_key": str(s["bridge_site_key"] or ""),
                "store_timezone": str(s["store_timezone"] or alerts_obj.get("store_timezone") or ""),
                "store_api_base_url": base_url,
                "has_bridge_secret": bool(str(s["store_api_hmac_secret"] or "").strip()),
                "bridge_mode": "LIVE_BRIDGE" if is_live_bridge else "LOCAL_MOCK",
                "bridge_last_sync_at": s["bridge_last_sync_at"],
                "bridge_last_status": b_status,
                "bridge_last_latency_ms": s["bridge_last_latency_ms"],
                "bridge_last_error": b_err_safe,
                "partial": is_partial,
                "orders_truncated": is_truncated,
                "unreg_ads_count": unreg_cnt,
                "missing_param_ads_count": miss_cnt,
                "noise_unreg_count": noise_cnt,
                "untagged_share_pct": untagged_pct,
                "untagged_alert": untagged_alert,
                "capi_slot": s["capi_primary_slot"] or "-",
                "cloak_status": "ok" if s["has_cloak_enabled"] else "warn",
                "csv_ingest_status": "ok" if has_csv else "warn",
                "last_csv_imported_at": last_csv["last_imp"] if has_csv else None,
                "last_csv_kind": last_csv["snapshot_kind"] if has_csv else None,
                "pixel_probe_status": "ok" if (has_vis or b_status == "OK") else "warn",
                "last_visitor_ping_at": last_vis["last_v"] if has_vis else s["bridge_last_sync_at"],
                "diagnostic_note": " · ".join(diag_parts),
                "is_active": bool(s["is_active"]),
            }
        )

    return {
        "ok": True,
        "scrapers": scrapers_masked,
        "ai_engine": llm_status,
        "pipeline_status": {
            "schedule_enabled": sched_on,
            "interval_hours": interval_h,
            "last_ok_finished_at": last_ok_at,
            "next_scheduled_at": next_due_at,
            "total_creatives_in_vault": total_creatives,
            "is_running_now": _INTEL_RUN_LOCK.locked(),
        },
        "recent_runs": runs,
        "sites_tech_health": site_health,
        "active_buyers": active_buyers,
        "topology_health": audit_data_topology_health(con),
    }


def get_intel_gallery(
    con: sqlite3.Connection,
    *,
    visual_category: str = "",
    funnel_type: str = "",
    country: str = "",
    min_days: int = 0,
    starred_only: bool = False,
    q: str = "",
    sort_by: str = "days",
    limit: int = 180,
) -> dict[str, Any]:
    """Build `GET /api/intel/gallery` for `ADMIN` — V2 global competitor gallery with funnel penetration & SKU playbooks."""
    base_filter = "archived = 0 AND COALESCE(provider, '') != 'SEED_DEMO'"
    clauses = [base_filter]
    params: list[Any] = []
    if visual_category.strip():
        clauses.append("visual_category = ?")
        params.append(visual_category.strip())
    if funnel_type.strip():
        clauses.append("funnel_type = ?")
        params.append(funnel_type.strip().upper())
    if country.strip():
        clauses.append("countries_json LIKE ?")
        params.append(f'%"{country.strip().upper()}"%')
    if min_days > 0:
        clauses.append("max_running_days >= ?")
        params.append(int(min_days))
    if starred_only:
        clauses.append("starred = 1")
    if q.strip():
        kw = f"%{q.strip()}%"
        clauses.append(
            "(page_name LIKE ? OR keyword LIKE ? OR headline LIKE ? OR ad_text LIKE ? OR hook_angle LIKE ? OR funnel_summary LIKE ? OR sku_match_plan LIKE ? OR landing_domain LIKE ?)"
        )
        params.extend([kw, kw, kw, kw, kw, kw, kw, kw])

    order_sql = "starred DESC, max_running_days DESC, seen_ads_count DESC, id DESC"
    if sort_by == "seen":
        order_sql = "starred DESC, seen_ads_count DESC, max_running_days DESC, id DESC"
    elif sort_by == "score":
        order_sql = "starred DESC, quality_score DESC, max_running_days DESC, id DESC"
    elif sort_by == "recent":
        order_sql = "starred DESC, last_seen_at DESC, id DESC"

    rows = con.execute(
        f"SELECT * FROM intel_creatives WHERE {' AND '.join(clauses)} ORDER BY {order_sql} LIMIT ?",
        [*params, limit],
    ).fetchall()

    _dup_lbl_re = re.compile(
        r"^[🔗🎯💰🎨\s]*(?:变现链路与落地页穿透|过审巧思与吸睛钩子|对标我方货盘落地打法|美工/投手执行指令|美工指令)\s*[：:]\s*"
    )

    items: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        d.pop("seen_ad_ids_json", None)
        try:
            d["countries"] = json.loads(d.pop("countries_json", '["GLOBAL"]') or '["GLOBAL"]')
        except ValueError:
            d["countries"] = ["GLOBAL"]
        try:
            d["funnel_intel"] = json.loads(d.pop("funnel_intel_json", "{}") or "{}")
        except ValueError:
            d["funnel_intel"] = {}
        lp_p = (d["funnel_intel"] or {}).get("lp_probe") or {}
        if int(lp_p.get("http_status") or 0) == 429 and "已穿透" in str(d.get("funnel_badge") or ""):
            d["funnel_badge"] = "🛡️ 跳独立站（防爬限流未穿透）"
        for fld in ("funnel_summary", "hook_angle", "compliance_tactic", "sku_match_plan", "adaptation_guide"):
            if d.get(fld):
                d[fld] = _dup_lbl_re.sub("", str(d[fld])).strip()
        d["starred"] = bool(d["starred"])
        d["ai_tagged"] = bool(d["ai_tagged"])
        d["media_url"] = f"/intel-media/{d['image_path']}"
        items.append(d)

    cat_rows = con.execute(
        f"SELECT visual_category, COUNT(*) AS n FROM intel_creatives WHERE {base_filter} GROUP BY visual_category"
    ).fetchall()
    cat_counts = {r["visual_category"] or "未分类": int(r["n"]) for r in cat_rows}

    funnel_rows = con.execute(
        f"SELECT funnel_type, COUNT(*) AS n FROM intel_creatives WHERE {base_filter} GROUP BY funnel_type"
    ).fetchall()
    funnel_counts = {r["funnel_type"] or "UNKNOWN": int(r["n"]) for r in funnel_rows}

    all_country_tags: set[str] = set()
    for cr in con.execute(f"SELECT countries_json FROM intel_creatives WHERE {base_filter}").fetchall():
        try:
            for code in json.loads(cr["countries_json"] or "[]"):
                if code:
                    all_country_tags.add(str(code).upper())
        except ValueError:
            pass

    total_cnt = int(con.execute(f"SELECT COUNT(*) AS n FROM intel_creatives WHERE {base_filter}").fetchone()["n"] or 0)
    starred_cnt = int(con.execute(f"SELECT COUNT(*) AS n FROM intel_creatives WHERE {base_filter} AND starred = 1").fetchone()["n"] or 0)

    last_run = con.execute(
        "SELECT status, finished_at, started_at, downloaded_new_count, dedup_merged_count FROM intel_runs ORDER BY id DESC LIMIT 1"
    ).fetchone()
    latest_summary = con.execute("SELECT * FROM intel_ai_summaries ORDER BY id DESC LIMIT 1").fetchone()

    return {
        "ok": True,
        "total_count": total_cnt,
        "starred_count": starred_cnt,
        "visual_categories": VISUAL_CATEGORIES,
        "category_counts": cat_counts,
        "funnel_counts": funnel_counts,
        "available_countries": sorted(all_country_tags) or ["GLOBAL", "US"],
        "sync_health": {
            "healthy": (last_run["status"] in ("ok", "warn", "running")) if last_run else True,
            "last_synced_at": (last_run["finished_at"] or last_run["started_at"]) if last_run else None,
            "covered_countries": ["ALL"],
        },
        "ai_summary": dict(latest_summary) if latest_summary else None,
        "items": items,
    }


def toggle_intel_creative_star(
    con: sqlite3.Connection,
    creative_id: int,
    *,
    starred: bool | None = None,
    archived: bool | None = None,
) -> dict[str, Any]:
    row = con.execute("SELECT * FROM intel_creatives WHERE id = ?", (creative_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到同行素材 #{creative_id}")
    new_star = int(bool(starred)) if starred is not None else int(row["starred"])
    new_arch = int(bool(archived)) if archived is not None else int(row["archived"])
    con.execute(
        "UPDATE intel_creatives SET starred = ?, archived = ? WHERE id = ?",
        (new_star, new_arch, creative_id),
    )
    con.commit()
    return {"ok": True, "id": creative_id, "starred": bool(new_star), "archived": bool(new_arch)}


def purge_dirty_intel_records(settings: AppSettings, con: sqlite3.Connection) -> dict[str, Any]:
    """Clean skincare/pet/Alibaba noise (`archived = 1`) and restore genuine peptide/compound factory ads (including `Vertex Compounds USA`)."""
    cfg = ensure_scrapers_config(settings)
    neg_words = list((cfg.get("collection_plan") or {}).get("exclude_noise_keywords") or [])
    sku_block = load_our_sku_catalog_prompt_block(con)
    rows = con.execute("SELECT * FROM intel_creatives").fetchall()
    blacklisted_ids: list[int] = []
    restored_ids: list[int] = []

    for r in rows:
        cid = int(r["id"])
        dom = str(r["landing_domain"] or "").lower()
        h = str(r["headline"] or "")
        txt = str(r["ad_text"] or "")
        pg = str(r["page_name"] or "")
        is_noise = is_cosmetic_or_supplement_noise(txt, h, neg_words, landing_domain=dom)

        if is_noise:
            if int(r["archived"] or 0) == 0:
                con.execute("UPDATE intel_creatives SET archived = 1 WHERE id = ?", (cid,))
            blacklisted_ids.append(cid)
        else:
            blob_low = f"{pg} {h} {txt}".lower()
            if int(r["archived"] or 0) == 1 and any(k in blob_low for k in ("peptide", "vial", "lyophilized", "hplc", "coa", "compounds")):
                abs_img = settings.intel_media_dir / str(r["image_path"] or "")
                if abs_img.exists():
                    ad_stub = {
                        "page_name": pg,
                        "landing_domain": dom,
                        "link_url": r["link_url"] or "",
                        "cta": r["cta"] or "",
                        "country": "GLOBAL",
                        "running_days": r["max_running_days"],
                        "headline": h,
                        "ad_text": txt,
                    }
                    f_intel = probe_competitor_funnel(ad_stub, enable_network_lp_probe=True)
                    tag_info, ai_flag, ai_mod = _vision_tag_creative(
                        settings,
                        abs_img.read_bytes(),
                        ad_stub,
                        funnel_intel=f_intel,
                        sku_prompt_block=sku_block,
                    )
                    if bool(tag_info.get("is_valid_peptide_ad", True)):
                        con.execute(
                            """
                            UPDATE intel_creatives
                            SET archived = 0,
                                visual_category = ?,
                                funnel_type = ?,
                                funnel_badge = ?,
                                funnel_summary = ?,
                                hook_angle = ?,
                                compliance_tactic = ?,
                                sku_match_plan = ?,
                                adaptation_guide = ?,
                                funnel_intel_json = ?,
                                quality_score = ?,
                                ai_tagged = ?,
                                ai_model = ?
                            WHERE id = ?
                            """,
                            (
                                tag_info["visual_category"],
                                f_intel["funnel_type"],
                                f_intel["funnel_badge"],
                                tag_info["funnel_summary"],
                                tag_info["hook_angle"],
                                tag_info["compliance_tactic"],
                                tag_info["sku_match_plan"],
                                tag_info["adaptation_guide"],
                                json.dumps(f_intel, ensure_ascii=False),
                                tag_info["quality_score"],
                                ai_flag,
                                ai_mod,
                                cid,
                            ),
                        )
                        restored_ids.append(cid)
                else:
                    # Allow previously un-saved genuine factory ad (e.g. Vertex Compounds USA) to be cleanly re-downloaded in next run!
                    if "vertex compounds" in blob_low:
                        con.execute("DELETE FROM intel_creatives WHERE id = ?", (cid,))
                        restored_ids.append(cid)

    deleted_summaries = con.execute("DELETE FROM intel_ai_summaries").rowcount
    con.commit()
    return {
        "ok": True,
        "blacklisted_ids": blacklisted_ids,
        "restored_ids": restored_ids,
        "deleted_dirty_summaries": deleted_summaries,
    }


class IntelScraperDaemon:
    """Background 12-hour scheduled competitor scraper daemon tied to FastAPI `lifespan`."""

    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings
        self.stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Automatic scheduled background polling is disabled by design; interactive search & manual triggers only."""
        ensure_scrapers_config(self.settings)
        return

    def _loop(self) -> None:
        while not self.stop_event.wait(60.0):
            try:
                cfg = ensure_scrapers_config(self.settings)
                plan = cfg.get("collection_plan") or {}
                if not plan.get("schedule_enabled", True):
                    continue
                interval_sec = max(1, int(plan.get("interval_hours") or 12)) * 3600
                con = connect_db(self.settings.db_path)
                try:
                    running_now = con.execute(
                        "SELECT id, started_at FROM intel_runs WHERE status = 'running' ORDER BY id DESC LIMIT 1"
                    ).fetchone()
                    if running_now and running_now["started_at"]:
                        dt_run = datetime.fromisoformat(str(running_now["started_at"]).replace("Z", "+00:00"))
                        if (datetime.now(timezone.utc) - dt_run).total_seconds() < 1800:
                            continue
                    last_ok = con.execute(
                        "SELECT finished_at FROM intel_runs WHERE status IN ('ok','warn') ORDER BY id DESC LIMIT 1"
                    ).fetchone()
                finally:
                    con.close()

                due = False
                if not last_ok or not last_ok["finished_at"]:
                    due = True
                else:
                    dt = datetime.fromisoformat(str(last_ok["finished_at"]).replace("Z", "+00:00"))
                    if (datetime.now(timezone.utc) - dt).total_seconds() >= interval_sec:
                        due = True
                if due:
                    run_collection_pipeline(self.settings, trigger_source="schedule")
            except Exception:
                pass

    def trigger_async(self, trigger_source: str = "manual_ui") -> bool:
        if _INTEL_RUN_LOCK.locked():
            return False
        t = threading.Thread(
            target=run_collection_pipeline,
            kwargs={"settings": self.settings, "trigger_source": trigger_source},
            name="adbrain-intel-manual",
            daemon=True,
        )
        t.start()
        return True

    def shutdown(self) -> None:
        self.stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
