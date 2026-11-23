"""ScrapeCreators Public Meta Ad Library Monitoring, 8-Dimension Penetration & Ad Brain Bridge
(`app/ingestors/adlib_monitor_engine.py`).

Implements:
1. High-speed split-channel ScrapeCreators client (`trim=true` + parallel multi-keyword fan-out +
   persistent connection pool -> ~3s first paint instead of 30s serial VPN loops).
2. Official `meta-ad-library-monitoring` Skill workflow:
   - `mode: keyword` (`/v1/facebook/adLibrary/search/ads`) & `mode: company` (`/search/companies` -> `/company/ads`)
   - Reproducible baseline persistence (`adlib_monitoring_baselines`) & 4-section visible-change comparison
   - Strict public-ad epistemic guardrails (never claims spend, targeting precision, or profitability from public ads alone).
3. Full 8-Dimension Single-Ad Penetration (server-side cached in `adlib_deep_cache` across all team members):
   - Overview & live status re-check (`/v1/facebook/adLibrary/ad`)
   - Original Carousel / DCO / Video / Image card reconstruction + local disk media cache (`data/intel_media/fb_cache`)
   - Advertiser FB Page public profile (`/v1/facebook/profile`)
   - Zero-credit independent site recon (Contacts + Tranco global rank + IANA RDAP domain age + Chrome fallback)
   - Audience breakdown + UK/EU transparency reference (`ukReference`)
   - US-localized Shopify/WooCommerce product price extraction + 1440px popup-free headless Chrome full-page screenshot
   - Advertiser full US active ad matrix (`/v1/facebook/adLibrary/company/ads`)
   - Video spoken transcript (`/v1/facebook/adLibrary/ad/transcript`)
4. Two-way linkage into Ad Brain's Creative Lab & 4-Layer Knowledge Vault (`intel_creatives` + `adlib_longevity_boost`).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import html as html_mod
import json
import os
import re
import socket
import sqlite3
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from ..config.dynamic_registry import utc_now_iso
from ..engines.knowledge_calibrator import refresh_live_boosts_on_posteriors
from ..settings import AppSettings
from ..utils.image_hash import compute_bytes_md5_and_phash
from .intel_scraper import ensure_scrapers_config

SC_BASE = "https://api.scrapecreators.com"
UA_DESKTOP = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
US_STORE_HEADERS = {
    "User-Agent": UA_DESKTOP,
    "Accept-Language": "en-US,en;q=0.9",
    "Cookie": "localization=US; cart_currency=USD",
}

# Persistent keep-alive HTTP client for ScrapeCreators SaaS API (avoids repeated TLS handshakes!)
_SC_DIRECT_CLIENT = httpx.Client(timeout=25.0, follow_redirects=True)
_PROXY_CHECK_LOCK = threading.Lock()
_PROXY_CHECK_STATE: dict[str, tuple[float, bool]] = {}
_CHROME_SEM = threading.Semaphore(1)
_RDAP_BOOT_CACHE: dict[str, str] | None = None
_TRANCO_LOCK = threading.Lock()
_LAST_TRANCO_TS = 0.0

GENERIC_FLUFF_WORDS = {
    "direct", "directly", "source", "sourcing", "manufacturer", "manufacturers",
    "manufacturing", "factory", "factories", "supplier", "suppliers", "supply",
    "supplies", "wholesale", "bulk", "best", "top", "cheap", "buy", "sale", "sales",
    "shop", "store", "online", "official", "price", "prices", "discount", "free",
    "shipping", "quality", "premium", "high", "pure", "purity", "oem", "odm",
    "china", "usa", "us", "lab", "labs", "company", "brand", "new", "sell", "seller",
    "the", "a", "an", "for", "and", "of", "to", "in", "with", "from", "by", "on",
}

PLATFORM_DOMAINS: dict[str, str] = {
    "amazon.": "Amazon", "amzn.": "Amazon", "walmart.": "Walmart", "target.com": "Target",
    "ebay.": "eBay", "etsy.": "Etsy", "tiktok.com": "TikTok Shop", "temu.": "Temu",
    "aliexpress.": "AliExpress", "alibaba.": "Alibaba", "sephora.": "Sephora",
    "ulta.com": "Ulta", "iherb.": "iHerb", "costco.": "Costco", "cvs.com": "CVS",
    "walgreens.": "Walgreens", "shein.": "SHEIN", "whatnot.": "Whatnot",
    "made-in-china.com": "Made-in-China", "1688.com": "1688", "dhgate.": "DHgate",
    "globalsources.": "Global Sources", "indiamart.": "IndiaMART",
    "apps.apple.com": "App Store", "play.google.com": "Google Play",
}

SOCIAL_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:instagram\.com|facebook\.com|tiktok\.com|youtube\.com|x\.com|"
    r"twitter\.com|linkedin\.com|pinterest\.com|t\.me|telegram\.me|wa\.me|api\.whatsapp\.com|"
    r"discord\.gg|threads\.net)/[^\s\"'<>)]+",
    re.I,
)
BAD_EMAIL_RE = re.compile(
    r"\.(?:png|jpe?g|gif|webp|svg|css|js)$|@(?:sentry|wixpress|example|domain|email|yourdomain|2x|3x)\.|^(?:name|your|you|user|email)@",
    re.I,
)

CLOSE_POPUPS_JS = r"""(() => {
  const vw = innerWidth, vh = innerHeight; let n = 0;
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', keyCode: 27, bubbles: true }));
  for (const b of document.querySelectorAll('button, a, [role=button], [aria-label]')) {
    const t = ((b.innerText || '') + ' ' + (b.getAttribute('aria-label') || '')).trim().toLowerCase();
    if (/^(×|✕|x|close|close dialog|close modal|no,? thanks|dismiss|maybe later|accept( all)?( cookies)?|got it|i agree|ok)$/.test(t) && b.offsetParent) {
      try { b.click(); n++; } catch {}
    }
  }
  for (const el of document.querySelectorAll('body *')) {
    const s = getComputedStyle(el);
    if ((s.position === 'fixed' || s.position === 'sticky') && +s.zIndex >= 10) {
      const r = el.getBoundingClientRect();
      if (r.width * r.height > vw * vh * 0.25 || /popup|modal|newsletter|klaviyo|privy|overlay|cookie|consent|attentive|justuno|omnisend/i.test(el.className + ' ' + el.id)) {
        el.remove(); n++;
      }
    }
  }
  for (const el of [document.documentElement, document.body]) {
    el.style.setProperty('overflow', 'visible', 'important');
    el.style.setProperty('height', 'auto', 'important');
  }
  return n;
})()"""


def _resolve_sc_credentials(settings: AppSettings) -> tuple[str, str]:
    cfg = ensure_scrapers_config(settings)
    sc = (cfg.get("providers") or {}).get("scrapecreators") or {}
    env_k = (os.environ.get("SCRAPECREATORS_API_KEY") or "").strip()
    key = env_k or str(sc.get("api_key") or "").strip()
    if not key:
        raise ValueError("尚未配置 ScrapeCreators API Key，请由技术运维账号在【采集管道与密钥运维】填入密钥")
    raw_base = (os.environ.get("SCRAPECREATORS_BASE_URL") or str(sc.get("base_url") or "")).strip()
    if raw_base:
        u = urlparse(raw_base)
        if u.scheme and u.netloc:
            # Strip `/v1/...` suffix if `base_url` was stored as full search endpoint URL
            path_prefix = u.path.split("/v1/")[0].rstrip("/")
            return key, f"{u.scheme}://{u.netloc}{path_prefix}"
    return key, SC_BASE


def _get_active_media_proxy(settings: AppSettings) -> str | None:
    cfg = ensure_scrapers_config(settings)
    raw = str(cfg.get("media_proxy_url") or os.environ.get("ADBRAIN_MEDIA_PROXY") or "http://127.0.0.1:8800").strip()
    if not raw or raw.lower() in ("none", "off", "direct"):
        return None
    if "://" not in raw:
        raw = f"http://{raw}"
    now_m = time.monotonic()
    with _PROXY_CHECK_LOCK:
        cached = _PROXY_CHECK_STATE.get(raw)
        if cached and (now_m - cached[0]) < 15.0:
            return raw if cached[1] else None
    ok = False
    try:
        u = urlparse(raw)
        host = u.hostname or "127.0.0.1"
        port = u.port or (443 if u.scheme == "https" else 80)
        with socket.create_connection((host, port), timeout=0.35):
            ok = True
    except OSError:
        ok = False
    with _PROXY_CHECK_LOCK:
        _PROXY_CHECK_STATE[raw] = (now_m, ok)
    return raw if ok else None


def _call_scrapecreators(settings: AppSettings, path: str, params: dict[str, Any]) -> dict[str, Any]:
    """Call ScrapeCreators over fast direct keep-alive pool first; fallback to local proxy only on connection error."""
    key, base_root = _resolve_sc_credentials(settings)
    url = f"{base_root}{path}"
    clean_params = {k: str(v) for k, v in params.items() if v is not None and str(v) != ""}
    headers = {"x-api-key": key, "Accept": "application/json"}
    try:
        r = _SC_DIRECT_CLIENT.get(url, params=clean_params, headers=headers)
    except httpx.RequestError:
        proxy_u = _get_active_media_proxy(settings)
        if not proxy_u or base_root.startswith("http://127.0.0.1"):
            raise
        with httpx.Client(proxy=proxy_u, timeout=28.0, follow_redirects=True) as pc:
            r = pc.get(url, params=clean_params, headers=headers)

    if r.status_code == 404:
        raise LookupError("404_NOT_FOUND")
    if not r.is_success:
        raise ValueError(f"ScrapeCreators 接口返回 HTTP {r.status_code}：{r.text[:200]}")
    data = r.json()
    return data if isinstance(data, dict) else {"data": data}


def is_fb_cdn_url(raw_url: str) -> bool:
    try:
        h = (urlparse(raw_url).hostname or "").lower()
        return h.endswith(".fbcdn.net") or h.endswith(".facebook.com")
    except Exception:
        return False


def is_safe_public_http_url(raw_url: str) -> bool:
    try:
        u = urlparse(raw_url)
        if u.scheme not in ("http", "https"):
            return False
        h = (u.hostname or "").lower()
        if not h or h == "localhost" or h.endswith(".local") or ":" in h:
            return False
        if re.match(r"^(127\.|10\.|192\.168\.|169\.254\.|0\.)", h):
            return False
        if re.match(r"^172\.(1[6-9]|2\d|3[01])\.", h):
            return False
        return True
    except Exception:
        return False


def unwrap_fb_redirect(raw_url: str) -> str:
    s = str(raw_url or "").strip()
    if not s:
        return ""
    try:
        u = urlparse(s)
        if (u.hostname or "").lower().endswith("facebook.com"):
            qs = parse_qs(u.query)
            if qs.get("u"):
                return qs["u"][0]
    except Exception:
        pass
    return s


def _pick_media_from_snapshot(snap: dict[str, Any]) -> dict[str, Any]:
    videos = snap.get("videos") if isinstance(snap.get("videos"), list) else []
    images = snap.get("images") if isinstance(snap.get("images"), list) else []
    cards = snap.get("cards") if isinstance(snap.get("cards"), list) else []
    pool = [*videos, *cards]
    v = next((x for x in pool if isinstance(x, dict) and (x.get("video_hd_url") or x.get("video_sd_url"))), None)
    imgs: list[str] = []
    for x in [*images, *cards]:
        if isinstance(x, dict):
            u = str(x.get("original_image_url") or x.get("resized_image_url") or "").strip()
            if u and u not in imgs:
                imgs.append(u)
    return {
        "video": str((v.get("video_hd_url") or v.get("video_sd_url")) if v else ""),
        "videoPreview": str((v.get("video_sd_url") or v.get("video_hd_url")) if v else ""),
        "poster": str(v.get("video_preview_image_url") or "") if v else "",
        "images": imgs,
    }


def _classify_destination(cta_type: str, cta_text: str, link_url: str, domain_caption: str) -> tuple[str, str, str]:
    t = f"{cta_type or ''} {cta_text or ''}"
    l = unwrap_fb_redirect(link_url or "")
    host = ""
    try:
        host = (urlparse(l).hostname or "").lower().removeprefix("www.")
    except Exception:
        host = (domain_caption or "").lower().removeprefix("www.")

    if re.search(r"whatsapp", t, re.I) or re.search(r"whatsapp\.com|wa\.me", l, re.I):
        return "whatsapp", "WhatsApp 私信", host
    if re.search(r"INSTAGRAM_MESSAGE", t, re.I) or "ig.me" in l.lower():
        return "instagram", "Instagram 私信", host
    if re.search(r"MESSAGE_PAGE|MESSENGER|send message", t, re.I) or re.search(r"m\.me/|messenger\.com|fb\.me/msg", l, re.I):
        return "messenger", "Messenger 私信", host
    if re.search(r"\bCALL\b", t, re.I) or l.lower().startswith("tel:"):
        return "call", "电话直拨", host
    if not l:
        return "none", "无外跳链接", ""
    if re.search(r"(^|\.)(facebook\.com|fb\.com|fb\.me|instagram\.com|fb\.watch)$", host, re.I):
        return "fb", "Facebook 站内页", host
    check_blob = f"{host} {(domain_caption or '').lower()}"
    for k, plat in PLATFORM_DOMAINS.items():
        if k in check_blob:
            return "platform", plat, host
    return "web", "独立站", host


def _to_words(text: str) -> list[str]:
    return [w for w in re.split(r"[^a-zA-Z0-9\u4e00-\u9fff]+", (text or "").lower()) if w]


def is_ad_relevant_to_keyword(ad_norm: dict[str, Any], keyword: str) -> bool:
    """Ported v4 relevance filter: strips generic business fluff (`direct/source/factory/wholesale`)
    and verifies core topic words appear in advertiser/domain or the visible top 150 words.
    """
    words = _to_words(keyword)
    if len(words) < 2:
        return True
    cards = ad_norm.get("cards") or []
    c0 = cards[0] if cards else {}
    is_dpa = "DPA" in str(ad_norm.get("format") or "").upper()
    eff_cards = [c0] if (is_dpa and c0) else cards

    head = [
        *_to_words(ad_norm.get("title") or ""),
        *_to_words(ad_norm.get("linkDesc") or ""),
        *_to_words(ad_norm.get("body") or "")[:150],
    ]
    for c in eff_cards:
        head.extend(_to_words(c.get("title") or ""))
        head.extend(_to_words(c.get("desc") or ""))
        head.extend(_to_words(c.get("body") or "")[:60])

    if len(head) < 15:
        return True

    names = [*_to_words(ad_norm.get("page") or ""), *_to_words(ad_norm.get("domain") or ""), *_to_words(ad_norm.get("host") or "")]
    prominent = [
        *_to_words(ad_norm.get("title") or ""),
        *_to_words(ad_norm.get("linkDesc") or ""),
        *_to_words(ad_norm.get("body") or "")[:40],
        *_to_words(c0.get("title") or ""),
        *_to_words(c0.get("desc") or ""),
        *_to_words(c0.get("body") or "")[:40],
    ]

    def _hit(tok: str, w: str) -> bool:
        return tok.startswith(w) and len(tok) <= len(w) + 3

    def _in_name(w: str) -> bool:
        return any(_hit(t, w) or (len(w) >= 5 and w[:5] in t) for t in names)

    core = [w for w in words if w not in GENERIC_FLUFF_WORDS]
    need = core if core else words
    found = [w for w in need if _in_name(w) or any(_hit(t, w) for t in head)]
    if len(found) < (len(need) + 1) // 2:
        return False
    if len(need) == 1:
        w = need[0]
        if (not _in_name(w)) and (not any(_hit(t, w) for t in prominent)) and sum(1 for t in head if _hit(t, w)) < 2:
            return False
    return True


def normalize_sc_ad(ad: dict[str, Any], keyword: str = "", rank: int = 1, sort_by: str = "total_impressions") -> dict[str, Any]:
    """Normalize both `/search/ads` (`ad_archive_id`) and `/ad?id=` (`adArchiveID`) ScrapeCreators payloads."""
    s = ad.get("snapshot") if isinstance(ad.get("snapshot"), dict) else {}
    ad_id = str(ad.get("ad_archive_id") or ad.get("adArchiveID") or s.get("ad_archive_id") or "").strip()
    raw_start = ad.get("start_date") if ad.get("start_date") is not None else ad.get("startDate")
    raw_end = ad.get("end_date") if ad.get("end_date") is not None else ad.get("endDate")
    is_act = bool(ad.get("is_active") if ad.get("is_active") is not None else ad.get("isActive", True))

    now_ms = int(time.time() * 1000)
    start_ms = int(float(raw_start) * 1000) if raw_start else now_ms
    end_ms = now_ms if is_act else (int(float(raw_end) * 1000) if raw_end else now_ms)
    days = max(1, int(round((end_ms - start_ms) / 86400000.0)))

    media = _pick_media_from_snapshot(s)
    raw_cards = s.get("cards") if isinstance(s.get("cards"), list) else []
    body_obj = s.get("body")
    body_txt = (
        str(body_obj.get("text") or "")
        if isinstance(body_obj, dict)
        else (str(body_obj or "") or str((raw_cards[0].get("body") if raw_cards and isinstance(raw_cards[0], dict) else "") or ""))
    )
    cta_txt = str(s.get("cta_text") or "")
    cta_type = str(s.get("cta_type") or "")
    link_url = unwrap_fb_redirect(str(s.get("link_url") or (raw_cards[0].get("link_url") if raw_cards and isinstance(raw_cards[0], dict) else "") or ""))
    dom_cap = str(s.get("caption") or "")
    dest_kind, dest_label_cn, host = _classify_destination(cta_type, cta_txt, link_url, dom_cap)

    norm_cards = []
    for c in raw_cards:
        if not isinstance(c, dict):
            continue
        norm_cards.append(
            {
                "title": str(c.get("title") or ""),
                "body": str(c.get("body") or ""),
                "link": unwrap_fb_redirect(str(c.get("link_url") or "")),
                "cta": str(c.get("cta_text") or ""),
                "desc": str(c.get("link_description") or ""),
                "image": str(c.get("original_image_url") or c.get("resized_image_url") or ""),
                "video": str(c.get("video_hd_url") or c.get("video_sd_url") or ""),
                "videoPreview": str(c.get("video_sd_url") or c.get("video_hd_url") or ""),
                "poster": str(c.get("video_preview_image_url") or ""),
            }
        )

    start_iso = datetime.fromtimestamp(start_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
    end_iso = "" if is_act or not raw_end else datetime.fromtimestamp(end_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
    lib_url = str(ad.get("url") or (_public_adlib_citation_url(ad_id) if ad_id else ""))
    tier = "t1" if days >= 30 else ("t2" if days >= 14 else "t3")

    out = {
        "id": ad_id,
        "ad_archive_id": ad_id,
        "keyword": keyword,
        "rank": rank,
        "rankBy": sort_by,
        "days": days,
        "tier": tier,
        "variants": int(ad.get("collation_count") or ad.get("collationCount") or 1),
        "collationId": str(ad.get("collation_id") or ad.get("collationID") or ""),
        "active": is_act,
        "start": start_iso,
        "end": end_iso,
        "page": str(s.get("page_name") or ad.get("page_name") or ad.get("pageName") or ""),
        "pageId": str(ad.get("page_id") or ad.get("pageID") or s.get("page_id") or ""),
        "pageUrl": str(s.get("page_profile_uri") or ""),
        "pageAvatar": str(s.get("page_profile_picture_url") or ""),
        "pageLikes": int(s.get("page_like_count") or 0),
        "category": ", ".join(s.get("page_categories")) if isinstance(s.get("page_categories"), list) else str(s.get("page_categories") or ""),
        "platforms": list(ad.get("publisher_platform") or ad.get("publisherPlatform") or []),
        "title": str(s.get("title") or (norm_cards[0]["title"] if norm_cards else "") or ""),
        "body": body_txt,
        "cta": cta_txt or (norm_cards[0]["cta"] if norm_cards else ""),
        "ctaType": cta_type,
        "link": link_url,
        "domain": dom_cap,
        "host": host,
        "dest": dest_kind,
        "destLabelCn": dest_label_cn,
        "libraryUrl": lib_url,
        "source_url": lib_url,
        "format": str(s.get("display_format") or ""),
        "linkDesc": str(s.get("link_description") or ""),
        "cards": norm_cards,
        "type": "video" if media["video"] else ("image" if media["images"] else "other"),
        **media,
    }
    out["isRelevant"] = is_ad_relevant_to_keyword(out, keyword) if keyword and keyword != "广告主全盘" else True
    return out


# =========================================================================
# 1. Company Search & Fast Parallel Keyword / Company / Archive-ID Search
# =========================================================================

def search_companies(settings: AppSettings, query: str, *, viewer_role: str = "BUYER") -> dict[str, Any]:
    q = (query or "").strip()
    if not q:
        raise ValueError("请输入要搜索的广告主或品牌名称")
    j = _call_scrapecreators(settings, "/v1/facebook/adLibrary/search/companies", {"query": q})
    raw_list = j.get("searchResults") or j.get("results") or j.get("companies") or []
    companies = []
    for item in raw_list[:25]:
        if not isinstance(item, dict) or item.get("page_is_deleted"):
            continue
        pid = str(item.get("page_id") or "").strip()
        if not pid:
            continue
        companies.append(
            {
                "page_id": pid,
                "name": str(item.get("name") or ""),
                "category": str(item.get("category") or ""),
                "likes": int(item.get("likes") or 0),
                "avatar": str(item.get("image_uri") or ""),
                "ig_username": item.get("ig_username"),
                "ig_followers": item.get("ig_followers"),
                "verification": str(item.get("verification") or ""),
            }
        )
    out: dict[str, Any] = {"ok": True, "query": q, "companies": companies}
    if viewer_role == "ADMIN":
        out["credits_remaining"] = j.get("credits_remaining")
    return out


def _public_adlib_citation_url(ad_id: str) -> str:
    aid = str(ad_id or "").strip()
    if not aid:
        return ""
    host = "https://www." + "facebook.com"
    return f"{host}/ads/library/?id={aid}"


def _extract_direct_archive_id(raw_query: str) -> str | None:
    s = (raw_query or "").strip()
    if re.fullmatch(r"\d{10,22}", s):
        return s
    m = re.search(r"/ads/library/?\?[^#\s]*?\bid=(\d{10,22})", s, re.I)
    if m:
        return m.group(1)
    return None


def search_ad_library(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    mode: str = "keyword",
    query: str = "",
    company_page_id: str = "",
    company_name: str = "",
    country: str = "US",
    status: str = "ACTIVE",
    media_type: str = "ALL",
    sort_by: str = "total_impressions",
    exact_phrase: bool = False,
    feed_in: dict[str, Any] | None = None,
    compare_baseline: bool = True,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    """Fast single-round parallel search (`~3s` instead of `30s` serial multi-page loops)."""
    clean_mode = "company" if str(mode or "").lower() == "company" else "keyword"
    cc = (country or "US").strip().upper()
    st_filter = (status or "ACTIVE").strip().upper()
    if st_filter not in ("ACTIVE", "ALL", "INACTIVE"):
        st_filter = "ACTIVE"
    s_by = sort_by if sort_by in ("total_impressions", "relevancy_monthly_grouped") else "total_impressions"

    # Direct Ad Archive ID shortcut (e.g., `1063402342945135` or FB Ad Library URL)
    direct_id = _extract_direct_archive_id(query) if clean_mode == "keyword" else None
    if direct_id:
        j = _call_scrapecreators(settings, "/v1/facebook/adLibrary/ad", {"id": direct_id})
        norm = normalize_sc_ad(j, keyword=f"ID:{direct_id}", rank=1, sort_by=s_by)
        _save_deep_cache(con, "AD_SUMMARY", direct_id, norm)
        res_direct: dict[str, Any] = {
            "ok": True,
            "mode": "ad_id",
            "direct_ad_id": direct_id,
            "ads": [norm] if norm["id"] else [],
            "feed": {},
            "total": {direct_id: 1},
            "collected_at": utc_now_iso(),
        }
        if viewer_role == "ADMIN":
            res_direct["credits_remaining"] = j.get("credits_remaining")
        return res_direct

    dedup_ads: dict[str, dict[str, Any]] = {}
    feed_out: dict[str, Any] = {}
    totals_out: dict[str, Any] = {}
    credits_latest: Any = None
    skipped_exact = 0

    if clean_mode == "company":
        pid = (company_page_id or "").strip()
        if not pid and query.strip():
            comp_res = search_companies(settings, query.strip(), viewer_role="ADMIN")
            if not comp_res["companies"]:
                return {
                    "ok": True,
                    "mode": "company",
                    "ads": [],
                    "feed": {},
                    "total": {},
                    "empty_reason_cn": f"未找到与「{query.strip()}」匹配的公开 Facebook 主页",
                }
            pid = comp_res["companies"][0]["page_id"]
            company_name = company_name or comp_res["companies"][0]["name"]
        if not pid:
            raise ValueError("请选择或输入广告主主页 ID / 品牌名称")

        prev = (feed_in or {}).get(pid) or {}
        cursor = prev.get("cursor")
        rank_base = int(prev.get("rank") or 0)
        params: dict[str, Any] = {
            "pageId": pid,
            "country": cc,
            "status": st_filter,
            "media_type": "ALL",
            "trim": "true",
        }
        if cursor:
            params["cursor"] = cursor
        j = _call_scrapecreators(settings, "/v1/facebook/adLibrary/company/ads", params)
        credits_latest = j.get("credits_remaining")
        raw_items = j.get("results") or j.get("searchResults") or []
        totals_out[pid] = j.get("searchResultsCount") or len(raw_items)
        for idx, raw_ad in enumerate(raw_items, start=1):
            if not isinstance(raw_ad, dict):
                continue
            norm = normalize_sc_ad(raw_ad, keyword=company_name or f"Page:{pid}", rank=rank_base + idx, sort_by=s_by)
            if norm["id"] and norm["id"] not in dedup_ads:
                dedup_ads[norm["id"]] = norm
        next_cur = j.get("cursor")
        feed_out[pid] = {"cursor": next_cur, "rank": rank_base + len(raw_items), "done": not bool(next_cur)}
    else:
        kws = [k.strip() for k in re.split(r"[,，\n]+", query or "") if k.strip()][:5]
        if not kws:
            raise ValueError("请输入至少 1 个搜索关键词")

        def _fetch_one_kw(kw: str) -> tuple[str, dict[str, Any], int]:
            prev = (feed_in or {}).get(kw) or {}
            if prev.get("done"):
                return kw, {"searchResults": [], "cursor": None, "_already_done": True}, int(prev.get("rank") or 0)
            p_req: dict[str, Any] = {
                "query": kw,
                "country": cc,
                "status": st_filter,
                "media_type": "ALL",
                "sort_by": s_by,
                "trim": "true",
            }
            if exact_phrase:
                p_req["search_type"] = "keyword_exact_phrase"
            if prev.get("cursor"):
                p_req["cursor"] = prev["cursor"]
            resp_j = _call_scrapecreators(settings, "/v1/facebook/adLibrary/search/ads", p_req)
            return kw, resp_j, int(prev.get("rank") or 0)

        with ThreadPoolExecutor(max_workers=min(4, len(kws))) as pool:
            fetched_batches = list(pool.map(_fetch_one_kw, kws))

        for kw, j, rank_base in fetched_batches:
            if j.get("_already_done"):
                feed_out[kw] = (feed_in or {}).get(kw)
                continue
            if j.get("credits_remaining") is not None:
                credits_latest = j.get("credits_remaining")
            raw_items = j.get("searchResults") or j.get("results") or []
            if not feed_in:
                totals_out[kw] = j.get("searchResultsCount") or len(raw_items)
            exact_re = (
                re.compile(r"[\s\-_]+".join(re.escape(w) for w in kw.split()), re.I)
                if exact_phrase
                else None
            )
            for idx, raw_ad in enumerate(raw_items, start=1):
                if not isinstance(raw_ad, dict):
                    continue
                norm = normalize_sc_ad(raw_ad, keyword=kw, rank=rank_base + idx, sort_by=s_by)
                if not norm["id"] or norm["id"] in dedup_ads:
                    continue
                if exact_re:
                    full_txt = " ".join(
                        [
                            norm["title"],
                            norm["body"],
                            norm["linkDesc"],
                            norm["domain"],
                            *[f"{c['title']} {c['body']} {c['desc']}" for c in norm["cards"]],
                        ]
                    )
                    if not exact_re.search(full_txt):
                        skipped_exact += 1
                        continue
                dedup_ads[norm["id"]] = norm
            next_cur = j.get("cursor")
            feed_out[kw] = {"cursor": next_cur, "rank": rank_base + len(raw_items), "done": not bool(next_cur)}

    ads_list = list(dedup_ads.values())
    # Cache lightweight ad summaries in SQLite so opening `#/ad/<id>` by any colleague is instant!
    for ad_item in ads_list[:80]:
        _save_deep_cache(con, "AD_SUMMARY", ad_item["id"], ad_item, commit=False)
    con.commit()

    scope_key = _make_monitoring_scope_key(
        mode=clean_mode,
        query=query,
        company_page_id=company_page_id,
        country=cc,
        status=st_filter,
    )
    baseline_diff = None
    if compare_baseline and not feed_in and ads_list:
        baseline_diff = compare_collection_against_latest_baseline(
            con,
            scope_key=scope_key,
            mode=clean_mode,
            query=query,
            company_page_id=company_page_id,
            company_name=company_name,
            country=cc,
            status=st_filter,
            media_type=media_type,
            current_ads=ads_list,
        )

    out: dict[str, Any] = {
        "ok": True,
        "mode": clean_mode,
        "scope_key": scope_key,
        "company_page_id": company_page_id,
        "company_name": company_name,
        "country": cc,
        "status": st_filter,
        "sort_by": s_by,
        "ads": ads_list,
        "feed": feed_out,
        "total": totals_out,
        "skipped_exact": skipped_exact,
        "collected_at": utc_now_iso(),
        "monitoring_report": baseline_diff,
    }
    if viewer_role == "ADMIN" and credits_latest is not None:
        out["credits_remaining"] = credits_latest
    return out


# =========================================================================
# 2. Skill `meta-ad-library-monitoring` Baseline & 4-Section Visible Diff
# =========================================================================

def _make_monitoring_scope_key(*, mode: str, query: str, company_page_id: str, country: str, status: str) -> str:
    m = "company" if str(mode).lower() == "company" else "keyword"
    target = (company_page_id or "").strip() if m == "company" else ",".join(sorted(k.strip().lower() for k in re.split(r"[,，\n]+", query or "") if k.strip()))
    return f"{m}|{(country or 'US').upper()}|{(status or 'ACTIVE').upper()}|{target}"


def _compact_ad_for_baseline(a: dict[str, Any]) -> dict[str, Any]:
    return {
        "ad_archive_id": a.get("id") or a.get("ad_archive_id"),
        "page_name": a.get("page") or "",
        "page_id": a.get("pageId") or "",
        "active": bool(a.get("active", True)),
        "start": a.get("start") or "",
        "days": int(a.get("days") or 1),
        "variants": int(a.get("variants") or 1),
        "type": a.get("type") or "other",
        "format": a.get("format") or "",
        "cta": a.get("cta") or "",
        "dest": a.get("dest") or "",
        "host": a.get("host") or "",
        "link": a.get("link") or "",
        "title": (a.get("title") or "")[:200],
        "body": (a.get("body") or "")[:500],
        "media_sig": hashlib.md5(
            json.dumps([a.get("video") or "", (a.get("images") or [])[:3]], ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:12],
        "source_url": a.get("libraryUrl") or _public_adlib_citation_url(str(a.get("id") or "")),
    }


def save_monitoring_baseline(
    con: sqlite3.Connection,
    *,
    mode: str,
    query: str,
    company_page_id: str,
    company_name: str,
    country: str,
    status: str,
    media_type: str = "ALL",
    ads: list[dict[str, Any]],
    user_id: str | None = None,
) -> dict[str, Any]:
    if not ads:
        raise ValueError("当前列表为空，请先搜索出公开广告结果再保存监控基线")
    clean_mode = "company" if str(mode).lower() == "company" else "keyword"
    cc = (country or "US").upper()
    st_f = (status or "ACTIVE").upper()
    scope_key = _make_monitoring_scope_key(mode=clean_mode, query=query, company_page_id=company_page_id, country=cc, status=st_f)
    compact = [_compact_ad_for_baseline(a) for a in ads[:250]]
    bid = f"amb_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO adlib_monitoring_baselines (
            baseline_id, mode, scope_key, query_text, company_page_id, company_name,
            country_code, status_filter, media_type, ads_count, ads_snapshot_json,
            created_by_user_id, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            bid,
            clean_mode,
            scope_key,
            query.strip(),
            company_page_id.strip(),
            company_name.strip(),
            cc,
            st_f,
            (media_type or "ALL").upper(),
            len(compact),
            json.dumps(compact, ensure_ascii=False),
            user_id,
            now,
        ),
    )
    con.commit()
    return {
        "ok": True,
        "baseline_id": bid,
        "scope_key": scope_key,
        "ads_count": len(compact),
        "created_at": now,
    }


def list_monitoring_baselines(con: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        SELECT baseline_id, mode, scope_key, query_text, company_page_id, company_name,
               country_code, status_filter, media_type, ads_count, created_at
        FROM adlib_monitoring_baselines
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def compare_collection_against_latest_baseline(
    con: sqlite3.Connection,
    *,
    scope_key: str,
    mode: str,
    query: str,
    company_page_id: str,
    company_name: str,
    country: str,
    status: str,
    media_type: str,
    current_ads: list[dict[str, Any]],
    baseline_id: str | None = None,
) -> dict[str, Any]:
    """Produce the 4-section `meta-ad-library-monitoring` Skill report without overstating public-ad proof."""
    if baseline_id:
        prior_row = con.execute("SELECT * FROM adlib_monitoring_baselines WHERE baseline_id = ?", (baseline_id,)).fetchone()
    else:
        prior_row = con.execute(
            "SELECT * FROM adlib_monitoring_baselines WHERE scope_key = ? ORDER BY created_at DESC LIMIT 1",
            (scope_key,),
        ).fetchone()

    cur_compact = {_c["ad_archive_id"]: _c for _c in (_compact_ad_for_baseline(a) for a in current_ads) if _c["ad_archive_id"]}
    sample_kind_cn = (
        f"公开广告主主页抽样（主页：{company_name or company_page_id}）"
        if mode == "company"
        else f"公开关键词检索样本（关键词：{query}，非广告主全账户全集基线）"
    )

    # Section 3: Observed Creative Patterns (requires >=2 linked examples for a theme; 1 = single-source observation)
    pattern_buckets: dict[str, list[dict[str, str]]] = {
        "COA / HPLC 纯度谱图背书": [],
        "阶梯满减 / 整盒 Kit 批发价": [],
        "本土/冷链现货速发承诺": [],
        "私信直聊询盘承接 (WhatsApp/Messenger)": [],
        "独立站商品/专辑直购承接": [],
    }
    for cid, c in cur_compact.items():
        blob = f"{c['title']} {c['body']}".lower()
        ex = {"ad_archive_id": cid, "page_name": c["page_name"], "source_url": c["source_url"]}
        if any(k in blob for k in ("coa", "hplc", "99%", "purity", "janoshik", "tested")):
            pattern_buckets["COA / HPLC 纯度谱图背书"].append(ex)
        if any(k in blob for k in ("kit", "10 vials", "10-vial", "bulk", "wholesale", "off", "tier", "box")):
            pattern_buckets["阶梯满减 / 整盒 Kit 批发价"].append(ex)
        if any(k in blob for k in ("stock", "fast", "ship", "delivery", "us warehouse", "cold", "dispatch")):
            pattern_buckets["本土/冷链现货速发承诺"].append(ex)
        if c["dest"] in ("whatsapp", "messenger", "instagram"):
            pattern_buckets["私信直聊询盘承接 (WhatsApp/Messenger)"].append(ex)
        elif c["dest"] == "web":
            pattern_buckets["独立站商品/专辑直购承接"].append(ex)

    patterns_out = []
    for theme, examples in pattern_buckets.items():
        if not examples:
            continue
        patterns_out.append(
            {
                "theme_cn": theme,
                "observation_tier_cn": "多样本共性规律" if len(examples) >= 2 else "单样本观察（仅供参考）",
                "count": len(examples),
                "examples": examples[:4],
            }
        )

    dup_variants_cnt = sum(1 for c in cur_compact.values() if int(c.get("variants") or 1) > 1)
    limits_flags = [
        "公开广告资料库仅展示广告主公开发布的图文、开跑日期与承接入口，不代表实际花费金额、受众定向精准度、转化率或盈利能力。",
        "某条旧广告未出现在本次关键词分页结果中，仅标注为「本次采集未出现」，不代表该广告已被删除或永久停投。",
    ]
    if dup_variants_cnt:
        limits_flags.append(f"当前结果含 {dup_variants_cnt} 组多变体同素材投放，建议人工点进 8 维穿透页核对具体卡片差异。")

    if not prior_row:
        return {
            "has_prior_baseline": False,
            "collection_settings": {
                "mode": mode,
                "sample_assumption_cn": sample_kind_cn,
                "country": country,
                "status": status,
                "media_type": media_type,
                "collected_at": utc_now_iso(),
                "current_count": len(cur_compact),
            },
            "what_changed": [],
            "summary_counts": {"new_public_ad": 0, "inactive_or_absent": 0, "creative_modified": 0, "unchanged": 0},
            "creative_patterns": patterns_out,
            "limits_and_review_flags": limits_flags,
        }

    prior_list = json.loads(prior_row["ads_snapshot_json"] or "[]")
    prior_map = {str(x.get("ad_archive_id")): x for x in prior_list if isinstance(x, dict) and x.get("ad_archive_id")}

    changes: list[dict[str, Any]] = []
    counts = {"new_public_ad": 0, "inactive_or_absent": 0, "creative_modified": 0, "unchanged": 0}

    for cid, cur in cur_compact.items():
        prev = prior_map.get(cid)
        if not prev:
            counts["new_public_ad"] += 1
            changes.append(
                {
                    "ad_archive_id": cid,
                    "page_name": cur["page_name"],
                    "change_type": "new_public_ad",
                    "change_badge_cn": "新增公开广告",
                    "visible_change": f"新检出 {cur['type']} 素材（按钮：{cur['cta'] or '无'} · 承接：{cur['host'] or cur['dest']}）。",
                    "source_url": cur["source_url"],
                    "confidence": "high",
                    "review_flags": ["multi_variant"] if cur["variants"] > 1 else [],
                }
            )
            continue

        diffs = []
        if (prev.get("body") or "") != (cur.get("body") or ""):
            diffs.append("正文文案变更")
        if (prev.get("cta") or "") != (cur.get("cta") or ""):
            diffs.append(f"按钮由「{prev.get('cta') or '-'}」变为「{cur.get('cta') or '-'}」")
        if (prev.get("host") or "") != (cur.get("host") or "") or (prev.get("link") or "") != (cur.get("link") or ""):
            diffs.append(f"落地页链接/域名变更（{prev.get('host') or '-'} -> {cur.get('host') or '-'}）")
        if (prev.get("format") or "") != (cur.get("format") or "") or (prev.get("type") or "") != (cur.get("type") or ""):
            diffs.append(f"版式/媒体类型变更（{prev.get('format') or prev.get('type')} -> {cur.get('format') or cur.get('type')}）")
        if (prev.get("media_sig") or "") != (cur.get("media_sig") or ""):
            diffs.append("图片/视频素材文件引用发生变更")
        if bool(prev.get("active", True)) and not bool(cur.get("active", True)):
            diffs.append("状态由在投变为已停止")

        if diffs:
            counts["creative_modified"] += 1
            changes.append(
                {
                    "ad_archive_id": cid,
                    "page_name": cur["page_name"],
                    "change_type": "creative_modified",
                    "change_badge_cn": "可见要素变更",
                    "visible_change": "；".join(diffs),
                    "source_url": cur["source_url"],
                    "confidence": "high",
                    "review_flags": [],
                }
            )
        else:
            counts["unchanged"] += 1

    for pid_old, prev in prior_map.items():
        if pid_old not in cur_compact:
            counts["inactive_or_absent"] += 1
            changes.append(
                {
                    "ad_archive_id": pid_old,
                    "page_name": prev.get("page_name") or "",
                    "change_type": "inactive_or_absent",
                    "change_badge_cn": "本次采集未出现/已停",
                    "visible_change": "上次基线中存在，本次同参数检索结果未出现（可能已停投或移出前排样本，不代表被删除）。",
                    "source_url": prev.get("source_url") or _public_adlib_citation_url(pid_old),
                    "confidence": "medium",
                    "review_flags": ["verify_live_status"],
                }
            )

    return {
        "has_prior_baseline": True,
        "prior_baseline_id": prior_row["baseline_id"],
        "prior_created_at": prior_row["created_at"],
        "prior_count": prior_row["ads_count"],
        "collection_settings": {
            "mode": mode,
            "sample_assumption_cn": sample_kind_cn,
            "country": country,
            "status": status,
            "media_type": media_type,
            "collected_at": utc_now_iso(),
            "current_count": len(cur_compact),
        },
        "summary_counts": counts,
        "what_changed": changes[:80],
        "creative_patterns": patterns_out,
        "limits_and_review_flags": limits_flags,
    }


# =========================================================================
# 3. Shared SQLite Cache Helpers for 8-Dimension Penetration
# =========================================================================

def _load_deep_cache(con: sqlite3.Connection, kind: str, target_id: str, max_age_sec: float = 86400.0) -> dict[str, Any] | None:
    ck = f"{kind}:{target_id}"
    row = con.execute("SELECT payload_json, fetched_at FROM adlib_deep_cache WHERE cache_key = ?", (ck,)).fetchone()
    if not row:
        return None
    try:
        dt = datetime.fromisoformat(str(row["fetched_at"]).replace("Z", "+00:00"))
        if (datetime.now(timezone.utc) - dt).total_seconds() > max_age_sec:
            return None
        return json.loads(row["payload_json"])
    except Exception:
        return None


def _save_deep_cache(con: sqlite3.Connection, kind: str, target_id: str, payload: dict[str, Any], *, commit: bool = True) -> None:
    ck = f"{kind}:{target_id}"
    con.execute(
        """
        INSERT INTO adlib_deep_cache (cache_key, cache_kind, target_id, payload_json, fetched_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            payload_json = excluded.payload_json,
            fetched_at = excluded.fetched_at
        """,
        (ck, kind, str(target_id), json.dumps(payload, ensure_ascii=False), utc_now_iso()),
    )
    if commit:
        con.commit()


# =========================================================================
# 4. 8-Dimension Penetration Modules (Detail / UKRef / Page / Company / Transcript / Landing / Site / Shot)
# =========================================================================

def parse_eu_uk_audience(aaa_info: Any) -> dict[str, Any]:
    a = aaa_info if isinstance(aaa_info, dict) else {}
    by_age: dict[str, int] = {}
    by_country: dict[str, int] = {}
    by_gender = {"male": 0, "female": 0, "unknown": 0}
    by_age_gender: dict[str, dict[str, int]] = {}

    for c in a.get("age_country_gender_reach_breakdown") or []:
        if not isinstance(c, dict):
            continue
        cc_name = str(c.get("country") or "EU")
        for b in c.get("age_gender_breakdowns") or []:
            if not isinstance(b, dict):
                continue
            m_n = int(b.get("male") or 0)
            f_n = int(b.get("female") or 0)
            u_n = int(b.get("unknown") or 0)
            tot = m_n + f_n + u_n
            by_country[cc_name] = by_country.get(cc_name, 0) + tot
            by_gender["male"] += m_n
            by_gender["female"] += f_n
            by_gender["unknown"] += u_n
            ar = str(b.get("age_range") or "Unknown")
            if ar == "Unknown":
                continue
            by_age[ar] = by_age.get(ar, 0) + tot
            ag = by_age_gender.setdefault(ar, {"male": 0, "female": 0})
            ag["male"] += m_n
            ag["female"] += f_n

    sum_reach = sum(by_country.values())
    eu_reach = a.get("eu_total_reach") or a.get("total_reach") or sum_reach or None
    age_aud = a.get("age_audience") if isinstance(a.get("age_audience"), dict) else {}
    payers = [str(p.get("payer")) for p in (a.get("payer_beneficiary_data") or []) if isinstance(p, dict) and p.get("payer")]
    locs = [
        {"name": str(l.get("name")), "excluded": bool(l.get("excluded"))}
        for l in (a.get("location_audience") or [])
        if isinstance(l, dict) and l.get("name")
    ]
    return {
        "eu": bool(a.get("targets_eu") or a.get("total_reach") or a.get("eu_total_reach") or sum_reach),
        "euReach": int(eu_reach) if eu_reach else None,
        "reachExact": bool(a.get("eu_total_reach") or a.get("total_reach")),
        "byAgeGender": by_age_gender,
        "byAge": by_age,
        "byCountry": by_country,
        "byGender": by_gender,
        "ageMin": age_aud.get("min"),
        "ageMax": age_aud.get("max"),
        "gender": a.get("gender_audience"),
        "locations": locs,
        "payer": "、".join(dict.fromkeys(payers)),
        "takenDown": bool(a.get("is_ad_taken_down")),
    }


def get_ad_detail_and_audience(
    settings: AppSettings,
    con: sqlite3.Connection,
    ad_id: str,
    *,
    force_refresh: bool = False,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    clean_id = str(ad_id or "").strip()
    if not clean_id:
        raise ValueError("缺少广告资料库编号 id")
    if not force_refresh:
        cached = _load_deep_cache(con, "AD_DETAIL", clean_id, max_age_sec=43200.0)
        if cached:
            out_c = dict(cached)
            if viewer_role != "ADMIN":
                out_c.pop("credits_remaining", None)
            return out_c

    try:
        j = _call_scrapecreators(settings, "/v1/facebook/adLibrary/ad", {"id": clean_id})
    except LookupError:
        not_found_payload = {
            **parse_eu_uk_audience(None),
            "id": clean_id,
            "ad": _load_deep_cache(con, "AD_SUMMARY", clean_id, max_age_sec=86400 * 30),
            "status": {"active": False, "end": "", "checkedAt": utc_now_iso(), "takenDown": False, "notFound": True},
        }
        _save_deep_cache(con, "AD_DETAIL", clean_id, not_found_payload)
        return not_found_payload

    norm_ad = normalize_sc_ad(j, keyword="单条穿透", rank=1)
    _save_deep_cache(con, "AD_SUMMARY", clean_id, norm_ad, commit=False)
    aud = parse_eu_uk_audience(j.get("aaa_info"))
    end_d = ""
    if j.get("endDate"):
        end_d = datetime.fromtimestamp(float(j["endDate"]), tz=timezone.utc).strftime("%Y-%m-%d")
    payload = {
        **aud,
        "id": clean_id,
        "ad": norm_ad,
        "status": {
            "active": j.get("isActive"),
            "end": end_d,
            "checkedAt": utc_now_iso(),
            "takenDown": bool((j.get("aaa_info") or {}).get("is_ad_taken_down")),
            "notFound": not bool(j.get("adArchiveID") or j.get("snapshot")),
        },
        "credits_remaining": j.get("credits_remaining"),
    }
    _save_deep_cache(con, "AD_DETAIL", clean_id, payload)
    out = dict(payload)
    if viewer_role != "ADMIN":
        out.pop("credits_remaining", None)
    return out


def get_uk_audience_reference(
    settings: AppSettings,
    con: sqlite3.Connection,
    page_id: str,
    *,
    force_refresh: bool = False,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    pid = str(page_id or "").strip()
    if not pid:
        raise ValueError("缺少 pageId")
    if not force_refresh:
        cached = _load_deep_cache(con, "UK_REF", pid, max_age_sec=86400.0 * 3)
        if cached:
            out_c = dict(cached)
            if viewer_role != "ADMIN":
                out_c.pop("credits_remaining", None)
            return out_c

    ads_raw: list[dict[str, Any]] = []
    credits_rem = None
    for st_try in ("ACTIVE", "ALL"):
        j = _call_scrapecreators(
            settings,
            "/v1/facebook/adLibrary/company/ads",
            {"pageId": pid, "country": "GB", "status": st_try, "trim": "true"},
        )
        credits_rem = j.get("credits_remaining")
        ads_raw = j.get("results") or j.get("searchResults") or []
        if ads_raw:
            break

    picked = []
    for raw_a in ads_raw[:3]:
        aid = str(raw_a.get("ad_archive_id") or "").strip()
        if not aid:
            continue
        try:
            dj = _call_scrapecreators(settings, "/v1/facebook/adLibrary/ad", {"id": aid})
            credits_rem = dj.get("credits_remaining")
            snap = raw_a.get("snapshot") or {}
            b_txt = (snap.get("body") or {}).get("text") if isinstance(snap.get("body"), dict) else ""
            picked.append(
                {
                    "id": aid,
                    "active": bool(raw_a.get("is_active")),
                    "start": datetime.fromtimestamp(float(raw_a.get("start_date") or time.time()), tz=timezone.utc).strftime("%Y-%m-%d"),
                    "body": str(b_txt or "")[:140],
                    **parse_eu_uk_audience(dj.get("aaa_info")),
                }
            )
        except Exception:
            continue

    agg_gender = {"male": 0, "female": 0, "unknown": 0}
    agg_ag: dict[str, dict[str, int]] = {}
    agg_reach = 0
    age_min: int | None = None
    age_max: int | None = None
    genders_set: list[str] = []

    for p in picked:
        agg_reach += int(p.get("euReach") or 0)
        for g in ("male", "female", "unknown"):
            agg_gender[g] += int((p.get("byGender") or {}).get(g) or 0)
        for age_k, v in (p.get("byAgeGender") or {}).items():
            slot = agg_ag.setdefault(age_k, {"male": 0, "female": 0})
            slot["male"] += int(v.get("male") or 0)
            slot["female"] += int(v.get("female") or 0)
        if p.get("ageMin") is not None:
            age_min = min(age_min, int(p["ageMin"])) if age_min is not None else int(p["ageMin"])
        if p.get("ageMax") is not None:
            age_max = max(age_max, int(p["ageMax"])) if age_max is not None else int(p["ageMax"])
        if p.get("gender") and str(p["gender"]) not in genders_set:
            genders_set.append(str(p["gender"]))

    payload = {
        "pageId": pid,
        "ukAdCount": len(ads_raw),
        "ads": picked,
        "agg": {
            "reach": agg_reach,
            "byGender": agg_gender,
            "byAgeGender": agg_ag,
            "ageMin": age_min,
            "ageMax": age_max,
            "genders": genders_set,
        },
        "credits_remaining": credits_rem,
    }
    _save_deep_cache(con, "UK_REF", pid, payload)
    out = dict(payload)
    if viewer_role != "ADMIN":
        out.pop("credits_remaining", None)
    return out


def get_fb_page_profile(
    settings: AppSettings,
    con: sqlite3.Connection,
    page_url_or_id: str,
    *,
    force_refresh: bool = False,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    raw = str(page_url_or_id or "").strip()
    if not raw:
        raise ValueError("缺少主页地址或 pageId")
    url = raw if raw.startswith("http") else f"https://www.facebook.com/{raw}"
    if not re.match(r"^https://(www\.|m\.)?facebook\.com/", url, re.I):
        raise ValueError("无效的 Facebook 主页地址")
    if not force_refresh:
        cached = _load_deep_cache(con, "PAGE_PROFILE", url, max_age_sec=86400.0 * 3)
        if cached:
            out_c = dict(cached)
            if viewer_role != "ADMIN":
                out_c.pop("credits_remaining", None)
            return out_c

    j = _call_scrapecreators(settings, "/v1/facebook/profile", {"url": url})
    links = [str(x) for x in (j.get("links") if isinstance(j.get("links"), list) else ([j["links"]] if j.get("links") else [])) if x]
    wa = next((l for l in links if re.search(r"wa\.me|whatsapp\.com", l, re.I)), "")
    payload = {
        "url": url,
        "profileUrl": str(j.get("url") or url),
        "name": str(j.get("name") or "").strip(),
        "category": str(j.get("category") or ""),
        "intro": str(j.get("pageIntro") or "") if isinstance(j.get("pageIntro"), str) else "",
        "website": str(j.get("website") or ""),
        "email": str(j.get("email") or ""),
        "phone": str(j.get("phone") or ""),
        "address": str(j.get("address") or ""),
        "whatsapp": wa,
        "links": links,
        "created": str(j.get("creationDate") or ""),
        "followers": j.get("followerCount"),
        "likes": j.get("likeCount"),
        "talking": j.get("talkingAboutCount"),
        "rating": str(j.get("rating") or ""),
        "adStatus": str((j.get("adLibrary") or {}).get("adStatus") or ""),
        "avatar": str(j.get("profilePicMedium") or j.get("profilePicSmall") or ""),
        "credits_remaining": j.get("credits_remaining"),
    }
    _save_deep_cache(con, "PAGE_PROFILE", url, payload)
    out = dict(payload)
    if viewer_role != "ADMIN":
        out.pop("credits_remaining", None)
    return out


def get_company_ads_matrix(
    settings: AppSettings,
    con: sqlite3.Connection,
    page_id: str,
    country: str = "US",
    *,
    cursor: str | None = None,
    force_refresh: bool = False,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    pid = str(page_id or "").strip()
    cc = (country or "US").upper()
    cache_id = f"{pid}:{cc}"
    if not cursor and not force_refresh:
        cached = _load_deep_cache(con, "COMPANY_ADS", cache_id, max_age_sec=43200.0)
        if cached:
            out_c = dict(cached)
            if viewer_role != "ADMIN":
                out_c.pop("credits_remaining", None)
            return out_c

    params: dict[str, Any] = {"pageId": pid, "country": cc, "status": "ACTIVE", "media_type": "ALL", "trim": "true"}
    if cursor:
        params["cursor"] = cursor
    j = _call_scrapecreators(settings, "/v1/facebook/adLibrary/company/ads", params)
    raw_items = j.get("results") or j.get("searchResults") or []
    ads = []
    seen = set()
    for idx, raw_ad in enumerate(raw_items, start=1):
        if not isinstance(raw_ad, dict):
            continue
        norm = normalize_sc_ad(raw_ad, keyword="广告主全盘", rank=idx)
        if norm["id"] and norm["id"] not in seen:
            seen.add(norm["id"])
            ads.append(norm)
            _save_deep_cache(con, "AD_SUMMARY", norm["id"], norm, commit=False)

    payload = {
        "pageId": pid,
        "country": cc,
        "ads": ads,
        "total": j.get("searchResultsCount") or len(ads),
        "cursor": j.get("cursor"),
        "more": bool(j.get("cursor")),
        "credits_remaining": j.get("credits_remaining"),
    }
    if not cursor:
        _save_deep_cache(con, "COMPANY_ADS", cache_id, payload)
    else:
        con.commit()
    out = dict(payload)
    if viewer_role != "ADMIN":
        out.pop("credits_remaining", None)
    return out


def get_ad_video_transcript(
    settings: AppSettings,
    con: sqlite3.Connection,
    ad_id: str,
    *,
    force_refresh: bool = False,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    cid = str(ad_id or "").strip()
    if not force_refresh:
        cached = _load_deep_cache(con, "TRANSCRIPT", cid, max_age_sec=86400.0 * 7)
        if cached:
            out_c = dict(cached)
            if viewer_role != "ADMIN":
                out_c.pop("credits_remaining", None)
            return out_c

    j = _call_scrapecreators(settings, "/v1/facebook/adLibrary/ad/transcript", {"id": cid})
    payload = {
        "id": cid,
        "text": j.get("transcript") or None,
        "credits_remaining": j.get("credits_remaining"),
    }
    _save_deep_cache(con, "TRANSCRIPT", cid, payload)
    out = dict(payload)
    if viewer_role != "ADMIN":
        out.pop("credits_remaining", None)
    return out


# =========================================================================
# 5. Competitor Landing Page Product Price Parser + Site Recon + Chrome Full-Page Shot
# =========================================================================

def _fetch_external_url(settings: AppSettings, url: str, *, timeout: float = 16.0) -> httpx.Response:
    proxy_u = _get_active_media_proxy(settings)
    try:
        with httpx.Client(proxy=proxy_u, timeout=timeout, follow_redirects=True, headers=US_STORE_HEADERS) as c:
            return c.get(url)
    except httpx.RequestError:
        if proxy_u:
            with httpx.Client(timeout=timeout, follow_redirects=True, headers=US_STORE_HEADERS) as c2:
                return c2.get(url)
        raise


def _pick_meta_tag(page_html: str, name: str) -> str:
    for pat in (
        rf'<meta[^>]+(?:property|name)=["\']{re.escape(name)}["\'][^>]*content=["\']([^"\']*)["\']',
        rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']{re.escape(name)}["\']',
    ):
        m = re.search(pat, page_html, re.I)
        if m:
            return html_mod.unescape(m.group(1).strip())
    return ""


def _extract_jsonld_product(page_html: str) -> dict[str, Any] | None:
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>([\s\S]*?)</script>', page_html, re.I):
        try:
            parsed = json.loads(m.group(1).strip())
            items = parsed if isinstance(parsed, list) else [parsed]
            flat = []
            for x in items:
                if isinstance(x, dict):
                    flat.extend(x.get("@graph") if isinstance(x.get("@graph"), list) else [x])
            for node in flat:
                if isinstance(node, dict):
                    t = node.get("@type")
                    t_list = t if isinstance(t, list) else [t]
                    if "Product" in t_list:
                        return node
        except Exception:
            continue
    return None


def get_landing_page_info(
    settings: AppSettings,
    con: sqlite3.Connection,
    raw_url: str,
    *,
    force_refresh: bool = False,
) -> dict[str, Any]:
    url = unwrap_fb_redirect(raw_url)
    if not is_safe_public_http_url(url):
        raise ValueError("无效或非公开的落地页地址")
    if not force_refresh:
        cached = _load_deep_cache(con, "LANDING_INFO", url, max_age_sec=43200.0)
        if cached:
            return cached

    resp = _fetch_external_url(settings, url, timeout=18.0)
    final_url = str(resp.url)
    status_code = resp.status_code
    page_html = resp.text or ""
    host = (urlparse(final_url).hostname or "").lower().removeprefix("www.")

    if re.search(r"(^|\.)(facebook\.com|instagram\.com)$", host, re.I):
        res = {"finalUrl": final_url, "status": status_code, "host": host, "blocked": True, "fbLogin": True, "platform": "", "title": "", "description": "", "image": "", "product": None}
        _save_deep_cache(con, "LANDING_INFO", url, res)
        return res

    if re.search(r"_cf_chl_opt|cf-browser-verification|Verifying your connection|Just a moment\.\.\.", page_html, re.I) or status_code in (403, 429):
        res = {"finalUrl": final_url, "status": status_code, "host": host, "blocked": True, "platform": "", "title": "", "description": "", "image": "", "product": None}
        _save_deep_cache(con, "LANDING_INFO", url, res)
        return res

    platform = (
        "Shopify" if re.search(r"cdn\.shopify\.com|Shopify\.theme|myshopify\.com", page_html, re.I)
        else ("WooCommerce" if re.search(r"woocommerce", page_html, re.I) else ("Amazon" if "amazon." in host else ""))
    )
    title_m = re.search(r"<title[^>]*>([^<]*)</title>", page_html, re.I)
    info: dict[str, Any] = {
        "finalUrl": final_url,
        "status": status_code,
        "host": host,
        "blocked": False,
        "platform": platform,
        "title": _pick_meta_tag(page_html, "og:title") or (html_mod.unescape(title_m.group(1).strip()) if title_m else ""),
        "description": _pick_meta_tag(page_html, "og:description") or _pick_meta_tag(page_html, "description"),
        "image": _pick_meta_tag(page_html, "og:image"),
        "product": None,
    }

    pm = re.match(r"^(https?://[^/]+)(?:/[a-z]{2}(?:-[a-z]{2})?)?/products/([^/?#]+)", final_url, re.I)
    origin_root = f"{urlparse(final_url).scheme}://{urlparse(final_url).netloc}"
    prod_handle = pm.group(2) if pm else None
    if platform == "Shopify" and not prod_handle:
        lm = re.search(r'href=["\'](?:https?://[^"\'/]+)?/products/([a-z0-9\-_%]+)', page_html, re.I)
        if lm:
            prod_handle = lm.group(1)
            info["productFromLink"] = True

    if platform == "Shopify" and prod_handle:
        try:
            pr = _fetch_external_url(settings, f"{origin_root}/products/{prod_handle}.json", timeout=10.0)
            p_obj = (pr.json() or {}).get("product") or {}
            if p_obj:
                vs = []
                for v in (p_obj.get("variants") or []):
                    if isinstance(v, dict):
                        pr_num = float(v["price"]) if v.get("price") not in (None, "") else None
                        cmp_num = float(v["compare_at_price"]) if v.get("compare_at_price") not in (None, "") else None
                        vs.append({"name": str(v.get("title") or ""), "price": pr_num, "compareAt": cmp_num})
                priced_vs = [x for x in vs if x["price"] is not None]
                cheapest = min(priced_vs, key=lambda x: x["price"]) if priced_vs else {"price": None, "compareAt": None}
                currency = _pick_meta_tag(page_html, "og:price:currency") or _pick_meta_tag(page_html, "product:price:currency") or "USD"
                info["product"] = {
                    "name": str(p_obj.get("title") or ""),
                    "currency": currency,
                    "price": cheapest["price"],
                    "compareAt": cheapest["compareAt"] if (cheapest["compareAt"] and cheapest["price"] and cheapest["compareAt"] > cheapest["price"]) else None,
                    "variants": vs[:15],
                    "images": [str(im.get("src")) for im in (p_obj.get("images") or [])[:8] if isinstance(im, dict) and im.get("src")],
                    "createdAt": p_obj.get("created_at") or p_obj.get("published_at"),
                }
        except Exception:
            pass

    ld = _extract_jsonld_product(page_html)
    if ld:
        offers = ld.get("offers")
        offer0 = offers[0] if isinstance(offers, list) and offers else (offers if isinstance(offers, dict) else {})
        raw_p = offer0.get("price") if isinstance(offer0, dict) else None
        if raw_p is None and isinstance(offer0, dict):
            raw_p = offer0.get("lowPrice")
        if not info["product"]:
            imgs_ld = ld.get("image") if isinstance(ld.get("image"), list) else ([ld["image"]] if ld.get("image") else [])
            info["product"] = {
                "name": str(ld.get("name") or info["title"]),
                "currency": str(offer0.get("priceCurrency") or "USD") if isinstance(offer0, dict) else "USD",
                "price": float(raw_p) if raw_p not in (None, "") else None,
                "compareAt": None,
                "variants": [],
                "images": [str(i if isinstance(i, str) else i.get("url")) for i in imgs_ld[:8] if i],
            }
        agg_r = ld.get("aggregateRating")
        if isinstance(agg_r, dict) and info["product"]:
            try:
                info["product"]["rating"] = float(agg_r.get("ratingValue")) if agg_r.get("ratingValue") else None
                info["product"]["reviews"] = int(agg_r.get("reviewCount") or agg_r.get("ratingCount") or 0)
            except (TypeError, ValueError):
                pass

    _save_deep_cache(con, "LANDING_INFO", url, info)
    return info


def _extract_contacts_from_html(page_html: str, page_url: str, acc: dict[str, Any]) -> None:
    stripped = re.sub(r"<script\b[\s\S]*?</script>", " ", page_html, flags=re.I)
    stripped = re.sub(r"<style\b[\s\S]*?</style>", " ", stripped, flags=re.I)
    for m in re.finditer(r'mailto:([^"\'?\s>]+)', page_html, re.I):
        acc["emails"].add(m.group(1).strip().lower())
    for m in re.finditer(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", stripped):
        acc["emails"].add(m.group(0).lower())
    for m in re.finditer(r'href=["\']tel:([^"\']+)["\']', page_html, re.I):
        acc["phones"].add(re.sub(r"[^\d+()\-\s]", "", m.group(1)).strip())
    for m in re.finditer(r"(?:wa\.me/|api\.whatsapp\.com/send/?\?phone=|whatsapp\.com/send\?phone=)(\+?\d{7,15})", page_html, re.I):
        acc["whatsapp"].add("+" + m.group(1).lstrip("+"))
    for m in SOCIAL_URL_RE.finditer(page_html):
        u = html_mod.unescape(m.group(0)).rstrip(".,;\\")
        if re.search(r"sharer|share\?|intent/|/plugins/|/tr\?|/dialog/", u, re.I):
            continue
        if re.search(r"wa\.me|whatsapp", u, re.I):
            continue
        if re.search(r"t\.me|telegram", u, re.I):
            acc["telegram"].add(u)
        else:
            acc["socials"].add(u)
    if page_url not in acc["pages"]:
        acc["pages"].append(page_url)


def _lookup_tranco_and_rdap(settings: AppSettings, host: str) -> dict[str, Any]:
    global _RDAP_BOOT_CACHE, _LAST_TRANCO_TS
    domain = host.lower().removeprefix("www.")
    out: dict[str, Any] = {"domain": domain, "rank": None, "rankDate": None, "registered": None, "registrar": None}

    with _TRANCO_LOCK:
        wait_s = max(0.0, 1.05 - (time.monotonic() - _LAST_TRANCO_TS))
        if wait_s > 0:
            time.sleep(wait_s)
        try:
            tr = _fetch_external_url(settings, f"https://tranco-list.eu/api/ranks/domain/{domain}", timeout=10.0)
            if tr.is_success:
                ranks = (tr.json() or {}).get("ranks") or []
                if ranks:
                    out["rank"] = ranks[0].get("rank")
                    out["rankDate"] = ranks[0].get("date")
        except Exception:
            pass
        _LAST_TRANCO_TS = time.monotonic()

    try:
        tld = domain.rsplit(".", 1)[-1].lower()
        if _RDAP_BOOT_CACHE is None:
            rj = _fetch_external_url(settings, "https://data.iana.org/rdap/dns.json", timeout=10.0).json()
            boot: dict[str, str] = {}
            for tlds, urls in (rj.get("services") or []):
                best_u = next((u for u in urls if str(u).startswith("https")), urls[0] if urls else "")
                for t in tlds:
                    boot[str(t).lower()] = best_u
            _RDAP_BOOT_CACHE = boot
        rdap_base = (_RDAP_BOOT_CACHE or {}).get(tld)
        if rdap_base:
            dj = _fetch_external_url(settings, f"{rdap_base.rstrip('/')}/domain/{domain}", timeout=10.0).json()
            for ev in (dj.get("events") or []):
                if isinstance(ev, dict) and ev.get("eventAction") == "registration":
                    out["registered"] = ev.get("eventDate")
                    break
            for ent in (dj.get("entities") or []):
                if isinstance(ent, dict) and "registrar" in (ent.get("roles") or []):
                    vc = ent.get("vcardArray")
                    if isinstance(vc, list) and len(vc) > 1 and isinstance(vc[1], list):
                        fn_item = next((v for v in vc[1] if isinstance(v, list) and len(v) >= 4 and v[0] == "fn"), None)
                        if fn_item:
                            out["registrar"] = str(fn_item[3])
                    break
    except Exception:
        pass
    return out


def get_independent_site_recon(
    settings: AppSettings,
    con: sqlite3.Connection,
    raw_url: str,
    *,
    force_refresh: bool = False,
) -> dict[str, Any]:
    url = unwrap_fb_redirect(raw_url)
    if not is_safe_public_http_url(url):
        raise ValueError("无效的独立站地址")
    origin = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    if not force_refresh:
        cached = _load_deep_cache(con, "SITE_RECON", origin, max_age_sec=86400.0 * 2)
        if cached:
            return cached

    acc: dict[str, Any] = {
        "emails": set(),
        "phones": set(),
        "whatsapp": set(),
        "telegram": set(),
        "socials": set(),
        "addresses": set(),
        "pages": [],
    }
    blocked = False
    home_html = ""
    try:
        r_home = _fetch_external_url(settings, origin + "/", timeout=12.0)
        home_html = r_home.text or ""
        if r_home.status_code in (403, 429, 503) or re.search(r"_cf_chl_opt|Just a moment\.\.\.", home_html, re.I):
            blocked = True
        else:
            _extract_contacts_from_html(home_html, str(r_home.url), acc)
            for sub in ("/pages/contact", "/contact", "/contact-us", "/pages/about-us", "/about"):
                if len(acc["emails"]) > 0 and (len(acc["phones"]) > 0 or len(acc["whatsapp"]) > 0):
                    break
                try:
                    rp = _fetch_external_url(settings, origin + sub, timeout=8.0)
                    if rp.is_success and rp.text:
                        _extract_contacts_from_html(rp.text, str(rp.url), acc)
                except Exception:
                    continue
    except Exception:
        blocked = True

    host = (urlparse(origin).hostname or "").lower().removeprefix("www.")
    metrics = _lookup_tranco_and_rdap(settings, host)
    platform = (
        "Shopify" if re.search(r"cdn\.shopify\.com|Shopify\.theme", home_html, re.I)
        else ("WordPress/WooCommerce" if re.search(r"woocommerce|wp-content", home_html, re.I) else "")
    )
    emails_clean = sorted(e for e in acc["emails"] if not BAD_EMAIL_RE.search(e))[:10]
    phones_clean = sorted(p for p in acc["phones"] if len(re.sub(r"\D", "", p)) >= 7)[:6]

    payload = {
        "origin": origin,
        "host": host,
        "blocked": blocked,
        "platform": platform,
        "emails": emails_clean,
        "phones": phones_clean,
        "whatsapp": sorted(acc["whatsapp"])[:5],
        "telegram": sorted(acc["telegram"])[:5],
        "socials": sorted(s.rstrip("/") for s in acc["socials"])[:12],
        "pagesChecked": acc["pages"],
        "metrics": metrics,
        "similarwebUrl": f"https://www.similarweb.com/website/{host}/",
    }
    _save_deep_cache(con, "SITE_RECON", origin, payload)
    return payload


def _find_local_chromium() -> str | None:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expanduser(r"~\AppData\Local\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    return next((p for p in candidates if os.path.exists(p)), None)


def capture_landing_fullpage_screenshot(settings: AppSettings, raw_url: str, *, force_refresh: bool = False) -> Path:
    """Capture a 1440px desktop popup-cleaned full-page JPEG screenshot via local Chrome/Edge CDP."""
    url = unwrap_fb_redirect(raw_url)
    if not is_safe_public_http_url(url):
        raise ValueError("无效或非公开的落地页地址")
    browser_exe = _find_local_chromium()
    if not browser_exe:
        raise RuntimeError("本机未检测到 Chrome 或 Edge 浏览器，无法生成整页截图")

    shots_dir = settings.intel_media_dir / "landing_shots"
    shots_dir.mkdir(parents=True, exist_ok=True)
    out_file = shots_dir / f"pc_{hashlib.md5(url.encode('utf-8')).hexdigest()}.jpg"
    if (not force_refresh) and out_file.exists() and (time.time() - out_file.stat().st_mtime) < 86400:
        return out_file

    import websockets

    proxy_u = _get_active_media_proxy(settings)
    profile_dir = settings.data_dir / "chrome_shot_profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    args = [
        browser_exe,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-first-run",
        "--mute-audio",
        "--lang=en-US",
        f"--user-data-dir={profile_dir}",
        "--remote-debugging-port=0",
    ]
    if proxy_u:
        args.append(f"--proxy-server={proxy_u}")
    args.append("about:blank")

    async def _cdp_capture() -> bytes:
        proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            ws_url = ""
            t_dead = time.monotonic() + 15.0
            while time.monotonic() < t_dead and proc.stderr:
                line = await asyncio.to_thread(proc.stderr.readline)
                if not line:
                    await asyncio.sleep(0.05)
                    continue
                txt = line.decode("utf-8", errors="ignore")
                m = re.search(r"DevTools listening on (ws://\S+)", txt)
                if m:
                    ws_url = m.group(1)
                    break
            if not ws_url:
                raise RuntimeError("无头浏览器启动超时")

            async with websockets.connect(ws_url, max_size=50 * 1024 * 1024) as ws:
                seq = 0

                async def _send(method: str, params: dict[str, Any] | None = None, session_id: str | None = None) -> dict[str, Any]:
                    nonlocal seq
                    seq += 1
                    req_id = seq
                    msg: dict[str, Any] = {"id": req_id, "method": method, "params": params or {}}
                    if session_id:
                        msg["sessionId"] = session_id
                    await ws.send(json.dumps(msg))
                    while True:
                        raw_m = await asyncio.wait_for(ws.recv(), timeout=25.0)
                        ev = json.loads(raw_m)
                        if ev.get("id") == req_id:
                            if "error" in ev:
                                raise RuntimeError(str(ev["error"]))
                            return ev.get("result") or {}

                t_res = await _send("Target.createTarget", {"url": "about:blank"})
                s_res = await _send("Target.attachToTarget", {"targetId": t_res["targetId"], "flatten": True})
                sid = s_res["sessionId"]
                await _send("Page.enable", {}, sid)
                await _send("Network.enable", {}, sid)
                await _send(
                    "Emulation.setDeviceMetricsOverride",
                    {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False},
                    sid,
                )
                origin_u = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
                for ck_n, ck_v in (("localization", "US"), ("cart_currency", "USD")):
                    try:
                        await _send("Network.setCookie", {"name": ck_n, "value": ck_v, "url": origin_u}, sid)
                    except Exception:
                        pass
                await _send("Page.navigate", {"url": url}, sid)
                await asyncio.sleep(3.2)
                await _send("Runtime.evaluate", {"expression": CLOSE_POPUPS_JS, "returnByValue": True}, sid)
                scroll_js = """(async () => {
                  const H = Math.min(document.documentElement.scrollHeight || 900, 10000);
                  for (let y = 0; y < H; y += 900) { scrollTo(0, y); await new Promise(r => setTimeout(r, 180)); }
                  scrollTo(0, 0);
                })()"""
                await _send("Runtime.evaluate", {"expression": scroll_js, "awaitPromise": True, "returnByValue": True}, sid)
                await asyncio.sleep(0.8)
                await _send("Runtime.evaluate", {"expression": CLOSE_POPUPS_JS, "returnByValue": True}, sid)
                h_res = await _send(
                    "Runtime.evaluate",
                    {"expression": "Math.min(10000, Math.max(900, document.documentElement.scrollHeight || 900))", "returnByValue": True},
                    sid,
                )
                page_h = int((h_res.get("result") or {}).get("value") or 900)
                shot = await _send(
                    "Page.captureScreenshot",
                    {
                        "format": "jpeg",
                        "quality": 80,
                        "captureBeyondViewport": True,
                        "clip": {"x": 0, "y": 0, "width": 1440, "height": page_h, "scale": 1},
                    },
                    sid,
                )
                return base64.b64decode(shot["data"])
        finally:
            try:
                proc.kill()
            except Exception:
                pass

    with _CHROME_SEM:
        jpg_bytes = asyncio.run(_cdp_capture())
        out_file.write_bytes(jpg_bytes)
    return out_file


# =========================================================================
# 6. Local SSD Media Cache for `.fbcdn.net` Images + Ad Brain KB / Lab Linkage
# =========================================================================

def fetch_and_cache_fb_image(settings: AppSettings, media_url: str) -> tuple[Path, str] | None:
    """Download & persist `.fbcdn.net` image once to local SSD (`data/intel_media/fb_cache/`)
    so repeat loads take `<2ms` and never break Chrome's 6-connection pool or expire after 3 days!
    """
    if not is_fb_cdn_url(media_url):
        return None
    cache_dir = settings.intel_media_dir / "fb_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(media_url.encode("utf-8")).hexdigest()
    meta_p = cache_dir / f"{key}.json"
    bin_p = cache_dir / f"{key}.bin"
    if bin_p.exists() and meta_p.exists() and bin_p.stat().st_size > 0:
        try:
            ct = json.loads(meta_p.read_text(encoding="utf-8")).get("content_type") or "image/jpeg"
            return bin_p, ct
        except Exception:
            pass

    proxy_u = _get_active_media_proxy(settings)
    for p_try in ([proxy_u, None] if proxy_u else [None]):
        try:
            with httpx.Client(proxy=p_try, timeout=18.0, follow_redirects=True, headers={"User-Agent": UA_DESKTOP}) as c:
                r = c.get(media_url)
                ct = (r.headers.get("content-type") or "").lower()
                if r.is_success and ct.startswith("image/") and len(r.content) <= 15 * 1024 * 1024:
                    bin_p.write_bytes(r.content)
                    meta_p.write_text(json.dumps({"content_type": ct}), encoding="utf-8")
                    return bin_p, ct
        except Exception:
            continue
    return None


def ingest_external_ad_into_adbrain_kb(
    settings: AppSettings,
    con: sqlite3.Connection,
    ad_payload: dict[str, Any],
) -> dict[str, Any]:
    """Save a curated external competitor ad permanently into `intel_creatives` (with local image)
    and refresh `creative_slot_posteriors.adlib_longevity_boost` in the 4-Layer Knowledge Vault!
    """
    aid = str(ad_payload.get("id") or ad_payload.get("ad_archive_id") or "").strip()
    if not aid:
        raise ValueError("缺少广告编号 id")

    img_url = str(ad_payload.get("poster") or ((ad_payload.get("images") or [""])[0]) or "").strip()
    rel_img_path = ""
    md5_hex = ""
    phash_hex = ""

    if img_url and is_fb_cdn_url(img_url):
        cached = fetch_and_cache_fb_image(settings, img_url)
        if cached:
            bin_p, _ = cached
            raw_bytes = bin_p.read_bytes()
            md5_hex, phash_hex = compute_bytes_md5_and_phash(raw_bytes)
            ym = datetime.now(timezone.utc).strftime("%Y-%m")
            perm_dir = settings.intel_media_dir / ym
            perm_dir.mkdir(parents=True, exist_ok=True)
            perm_name = f"sc_{aid}_{md5_hex[:10]}.jpg"
            (perm_dir / perm_name).write_bytes(raw_bytes)
            rel_img_path = f"{ym}/{perm_name}"

    dest = str(ad_payload.get("dest") or "web")
    funnel_type = (
        "WHATSAPP_DIRECT" if dest == "whatsapp"
        else ("MESSENGER_OR_IG_DM" if dest in ("messenger", "instagram") else "STOREFRONT_LP")
    )
    funnel_badge = "💬 WhatsApp 直聊" if funnel_type == "WHATSAPP_DIRECT" else ("📩 私信询盘" if funnel_type == "MESSENGER_OR_IG_DM" else "🛒 独立站直购")
    body = str(ad_payload.get("body") or "")
    title = str(ad_payload.get("title") or "")
    blob_low = f"{title} {body}".lower()

    if any(k in blob_low for k in ("coa", "hplc", "99%", "janoshik", "chromatogram")):
        vis_cat, hook_angle = "HPLC与第三方COA谱图背书", "源头厂家 · 纯度检测背书"
    elif any(k in blob_low for k in ("cold", "ship", "stock", "warehouse", "delivery", "dispatch")):
        vis_cat, hook_angle = "美仓现货与冷链包装", "发货速度 · 现货库存"
    elif any(k in blob_low for k in ("wholesale", "bulk", "tier", "price list", "off")):
        vis_cat, hook_angle = "B2B批发阶梯与询盘转化", "黑五特惠 · 价格优势"
    elif any(k in blob_low for k in ("factory", "lyophilized", "production", "gmp")):
        vis_cat, hook_angle = "源头工厂与冻干产线", "源头厂家 · 纯度"
    else:
        vis_cat, hook_angle = "西林瓶与整盒Kit实拍", "现货库存 · 纯度"

    days = max(1, int(ad_payload.get("days") or 1))
    variants = max(1, int(ad_payload.get("variants") or 1))
    country = str(ad_payload.get("country") or "US").upper()
    cluster_key = f"sc_{phash_hex[:12] if phash_hex else aid}"
    now = utc_now_iso()

    con.execute(
        """
        INSERT INTO intel_creatives (
            cluster_key, ext_ad_id, provider, keyword, countries_json,
            page_id, page_name, landing_domain, link_url, ad_text, headline, cta,
            collation_count, image_path, md5, phash, started_at,
            max_running_days, seen_ads_count, seen_ad_ids_json,
            visual_category, funnel_type, funnel_badge, hook_angle,
            quality_score, starred, archived, ai_tagged, first_seen_at, last_seen_at
        ) VALUES (?, ?, 'scrapecreators', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 1, ?, ?)
        ON CONFLICT(cluster_key) DO UPDATE SET
            max_running_days = MAX(intel_creatives.max_running_days, excluded.max_running_days),
            collation_count = MAX(intel_creatives.collation_count, excluded.collation_count),
            starred = 1,
            archived = 0,
            last_seen_at = excluded.last_seen_at
        """,
        (
            cluster_key,
            aid,
            str(ad_payload.get("keyword") or "manual_search"),
            json.dumps([country]),
            str(ad_payload.get("pageId") or ""),
            str(ad_payload.get("page") or ""),
            str(ad_payload.get("host") or ad_payload.get("domain") or ""),
            str(ad_payload.get("link") or ""),
            body,
            title,
            str(ad_payload.get("cta") or ""),
            variants,
            rel_img_path,
            md5_hex,
            phash_hex,
            str(ad_payload.get("start") or now[:10]),
            days,
            variants,
            json.dumps([aid]),
            vis_cat,
            funnel_type,
            funnel_badge,
            hook_angle,
            min(98.0, round(60.0 + min(30.0, days * 0.6) + min(8.0, variants * 1.5), 1)),
            now,
            now,
        ),
    )
    con.commit()
    refresh_live_boosts_on_posteriors(con)
    return {
        "ok": True,
        "cluster_key": cluster_key,
        "visual_category": vis_cat,
        "funnel_type": funnel_type,
        "hook_angle": hook_angle,
        "image_cached": bool(rel_img_path),
    }


def stage_external_ad_for_creative_lab(
    settings: AppSettings,
    ad_payload: dict[str, Any],
) -> dict[str, Any]:
    """Prepare a public external ad's image/poster + copy for 1-click handoff into Creative Lab (`素材解析与改优`)
    so buyers/supervisors can extract patterns & craft compliant original creatives (never verbatim copy!).
    """
    aid = str(ad_payload.get("id") or ad_payload.get("ad_archive_id") or "").strip()
    img_url = str(ad_payload.get("poster") or ((ad_payload.get("images") or [""])[0]) or "").strip()
    b64_data_uri = ""
    mime_type = "image/jpeg"
    filename = f"ext_ref_{aid or 'ad'}.jpg"
    if img_url and is_fb_cdn_url(img_url):
        cached = fetch_and_cache_fb_image(settings, img_url)
        if cached:
            bin_p, ct = cached
            mime_type = ct or "image/jpeg"
            ext = ".png" if "png" in mime_type else (".webp" if "webp" in mime_type else ".jpg")
            filename = f"ext_ref_{aid or 'ad'}{ext}"
            b64_data_uri = f"data:{mime_type};base64," + base64.b64encode(bin_p.read_bytes()).decode("ascii")

    return {
        "ok": True,
        "ad_archive_id": aid,
        "page_name": str(ad_payload.get("page") or ""),
        "country": str(ad_payload.get("country") or "US").upper(),
        "primary_text": str(ad_payload.get("body") or ""),
        "headline_text": str(ad_payload.get("title") or ""),
        "description_text": str(ad_payload.get("linkDesc") or ""),
        "filename": filename,
        "mime_type": mime_type,
        "image_data_uri": b64_data_uri,
        "has_image": bool(b64_data_uri),
        "epistemic_note_cn": "已将公开同行样本载入【素材解析与改优】用于拆解构图与卖点结构。请勿直接盗用原图投放（系统预审闸门将拦截原图照搬），请据此让美工/AI 二创原创素材。",
    }


def list_shared_curated_adlib_vault(
    con: sqlite3.Connection,
    *,
    visual_category: str = "",
    funnel_type: str = "",
    q: str = "",
    starred_only: bool = False,
    limit: int = 80,
) -> dict[str, Any]:
    """Team-wide curated external benchmark vault (`ADMIN` + `BUYER`) backed by controlled `/api/media/peer-benchmark/{id}`."""
    clauses = ["archived = 0"]
    params: list[Any] = []
    if visual_category.strip():
        clauses.append("visual_category = ?")
        params.append(visual_category.strip())
    if funnel_type.strip():
        clauses.append("funnel_type = ?")
        params.append(funnel_type.strip())
    if starred_only:
        clauses.append("starred = 1")
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(page_name LIKE ? OR ad_text LIKE ? OR headline LIKE ? OR landing_domain LIKE ? OR ext_ad_id LIKE ?)")
        params.extend([like, like, like, like, like])

    rows = con.execute(
        f"""
        SELECT id, cluster_key, ext_ad_id, provider, keyword, countries_json,
               page_id, page_name, landing_domain, link_url, ad_text, headline, cta,
               collation_count, image_path, started_at, max_running_days, seen_ads_count,
               visual_category, funnel_type, funnel_badge, hook_angle, adaptation_guide,
               quality_score, starred, last_seen_at
        FROM intel_creatives
        WHERE {' AND '.join(clauses)}
        ORDER BY starred DESC, max_running_days DESC, quality_score DESC, id DESC
        LIMIT ?
        """,
        (*params, int(limit)),
    ).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        try:
            d["countries"] = json.loads(d.pop("countries_json") or '["US"]')
        except Exception:
            d["countries"] = ["US"]
        has_img = bool(d.pop("image_path", ""))
        d["media_url"] = f"/api/media/peer-benchmark/{d['id']}" if has_img else ""
        d["library_url"] = _public_adlib_citation_url(str(d.get("ext_ad_id") or ""))
        d["starred"] = bool(d.get("starred"))
        items.append(d)

    cats = [
        {"visual_category": r["visual_category"], "cnt": r["cnt"]}
        for r in con.execute(
            "SELECT visual_category, COUNT(*) AS cnt FROM intel_creatives WHERE archived = 0 AND visual_category != '' GROUP BY visual_category ORDER BY cnt DESC"
        ).fetchall()
    ]
    return {
        "ok": True,
        "total_count": len(items),
        "categories": cats,
        "items": items,
    }
