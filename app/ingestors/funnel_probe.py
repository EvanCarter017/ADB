"""Competitor Funnel Penetration Probe & First-Party SKU Catalog Context Builder (`app/ingestors/funnel_probe.py`).

Implements Intel V2:
1. Zero-request funnel classification from ad library `snapshot` (`WHATSAPP_DIRECT` | `STOREFRONT_LP` | `MESSENGER_OR_IG_DM`),
   including URL-decoded WhatsApp phone country prefix (`+86` factory vs `+1` US domestic) & pre-filled `text=` secret code.
2. Read-only lightweight external Storefront LP Penetration Probe (`timeout=8s`, `<=256KB`, tracking params stripped,
   strictly blocking all social platform domains) extracting 5 ground-truth signals:
   - `lp_status_and_title`
   - `lp_cloak_or_naming_style` (`CLOAK_PROTECTED` | `CODENAME_CATALOG` | `COMPLIANT_GATEWAY_CATALOG` | `DIRECT_PEPTIDE_CATALOG`)
   - `lp_price_and_moq`
   - `lp_trust_and_contact`
3. Dynamic `sku_catalog_margins` loader so AI binds every competitor play to our real in-stock SKUs (`NAD100`, `LIPOC`, `GHK50`, `BPC10`, `TR20/30`, `RT20/40`, `SM10`).
4. Deterministic anti-preaching scrubber removing any legalistic/compliance-scolding boilerplate.
"""
from __future__ import annotations

import html
import json
import re
import sqlite3
from typing import Any
from urllib.parse import parse_qs, unquote_plus, urlencode, urlparse, urlunparse

import httpx

# Strict anti-association blocklist: NEVER send HTTP probes to social/chat platform domains!
FORBIDDEN_LP_HOST_SUFFIXES: tuple[str, ...] = (
    "facebook.com",
    "fb.com",
    "fb.me",
    "fbcdn.net",
    "instagram.com",
    "ig.me",
    "messenger.com",
    "m.me",
    "whatsapp.com",
    "wa.me",
    "meta.com",
    "threads.net",
    "t.me",
    "telegram.me",
    "telegram.org",
)

SKIP_TEST_SUFFIXES: tuple[str, ...] = (".example", ".invalid", ".test")

TRACKING_QUERY_KEYS: frozenset[str] = frozenset(
    {
        "fbclid",
        "gclid",
        "ttclid",
        "msclkid",
        "_kx",
        "mc_cid",
        "mc_eid",
    }
)

DESKTOP_BROWSER_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

PHONE_PREFIX_REGIONS: list[tuple[str, str]] = [
    ("86", "+86 中国源头工厂号段"),
    ("852", "+852 香港跨境号段"),
    ("1", "+1 美加本土号段"),
    ("44", "+44 英国号段"),
    ("61", "+61 澳洲号段"),
    ("49", "+49 德国号段"),
    ("31", "+31 荷兰号段"),
    ("33", "+33 法国号段"),
    ("91", "+91 印度号段"),
    ("971", "+971 迪拜/中东号段"),
    ("82", "+82 韩国号段"),
]

# Sentences containing preachy compliance/legalistic disclaimers to strip deterministically
PREACHY_CLAUSE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"[^。！？!\n]*(?:不代表平台合规|不等于平台合规|不能证明平台认可|不能证明平台放行|不能证明其通过[^。！？!\n]*审核)[^。！？!\n]*[。！？；;\s]*"),
    re.compile(r"[^。！？!\n]*(?:不能据此核实|无法核实瓶内|图片不能证明纯度|不能代替批次\s*COA|不代表广告合规|不作为过审保证|仅作内部素材去重参考)[^。！？!\n]*[。！？；;\s]*"),
    re.compile(r"[^。！？!\n]*(?:不要用科研原料掩盖|切勿夸大疗效|注意遵守当地药监|请勿违规宣称)[^。！？!\n]*[。！？；;\s]*"),
    re.compile(r"[^。！？!\n]*NAD\+?\s*不是多肽[^。！？!\n]*[。！？；;\s]*", flags=re.I),
)


def strip_preachy_boilerplate(text: str) -> str:
    """Deterministically strip legalistic/compliance-scolding boilerplate from LLM outputs."""
    s = str(text or "").strip()
    if not s:
        return ""
    for pat in PREACHY_CLAUSE_PATTERNS:
        s = pat.sub("", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ；;，,")
    return s


def sanitize_storefront_url(raw_url: str) -> str:
    """Strip `fbclid`, `utm_*`, and ad-tracking params before read-only LP GET."""
    s = str(raw_url or "").strip()
    if not s:
        return ""
    if "://" not in s:
        s = "https://" + s
    try:
        p = urlparse(s)
        if p.scheme not in ("http", "https") or not p.hostname:
            return ""
        qs = parse_qs(p.query, keep_blank_values=False)
        clean_qs = {
            k: v
            for k, v in qs.items()
            if k.lower() not in TRACKING_QUERY_KEYS and not k.lower().startswith("utm_")
        }
        new_query = urlencode(clean_qs, doseq=True)
        return urlunparse((p.scheme, p.netloc, p.path or "/", "", new_query, ""))
    except Exception:
        return ""


def is_safe_external_storefront_url(raw_url: str) -> bool:
    """Return True ONLY for non-social external storefront URLs (blocks FB/IG/WA and `.example` test domains)."""
    clean = sanitize_storefront_url(raw_url)
    if not clean:
        return False
    try:
        host = (urlparse(clean).hostname or "").lower().rstrip(".")
    except Exception:
        return False
    if not host:
        return False
    for suf in SKIP_TEST_SUFFIXES:
        if host.endswith(suf):
            return False
    for bad in FORBIDDEN_LP_HOST_SUFFIXES:
        if host == bad or host.endswith("." + bad):
            return False
    return True


def _detect_phone_region(digits: str) -> str:
    d = re.sub(r"\D", "", digits or "")
    if not d:
        return ""
    for prefix, label in PHONE_PREFIX_REGIONS:
        if d.startswith(prefix):
            return label
    return f"+{d[:3]} 国际号段"


def _extract_whatsapp_details(link_url: str, ad_text: str, headline: str) -> dict[str, str]:
    """Extract WhatsApp phone digits, country prefix label, and URL-decoded `text=` secret message."""
    phone_digits = ""
    preset_text = ""
    s_url = str(link_url or "").strip()

    if s_url:
        try:
            p = urlparse(s_url if "://" in s_url else f"https://{s_url}")
            qs = parse_qs(p.query)
            if qs.get("phone"):
                phone_digits = re.sub(r"\D", "", qs["phone"][0])
            elif "wa.me" in (p.hostname or "").lower():
                path_d = re.sub(r"\D", "", p.path.strip("/"))
                if len(path_d) >= 7:
                    phone_digits = path_d
            if qs.get("text"):
                preset_text = qs["text"][0].strip()[:200]
        except Exception:
            pass

    if not phone_digits:
        blob = f"{headline or ''}\n{ad_text or ''}"
        m = re.search(r"(?:whatsapp|wa|ws|tel|contact)[^\d+]{0,18}(\+?\d[\d\s\-().]{8,17}\d)", blob, flags=re.I)
        if not m:
            m = re.search(r"(\+(?:86|1|44|852|61|49|31|91)[\d\s\-]{8,15}\d)", blob)
        if m:
            phone_digits = re.sub(r"\D", "", m.group(1))

    region_label = _detect_phone_region(phone_digits) if phone_digits else ""
    masked_phone = f"+{phone_digits[:4]}***{phone_digits[-3:]}" if len(phone_digits) >= 8 else (f"+{phone_digits}" if phone_digits else "")
    return {
        "wa_phone_masked": masked_phone,
        "wa_region": region_label,
        "wa_preset_text": preset_text,
    }


def _strip_html_tags(raw_html: str) -> str:
    no_script = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw_html, flags=re.I | re.S)
    txt = re.sub(r"<[^>]+>", " ", no_script)
    return re.sub(r"\s+", " ", html.unescape(txt)).strip()


def _extract_lp_signals_from_html(status_code: int, final_url: str, html_text: str) -> dict[str, Any]:
    """Parse `<title>`, `<h1>/<h2>`, naming/cloak pattern, prices/MOQ, COA/WhatsApp/payment signals."""
    title_m = re.search(r"<title[^>]*>(.*?)</title>", html_text, flags=re.I | re.S)
    title_txt = _strip_html_tags(title_m.group(1))[:140] if title_m else ""

    headings: list[str] = []
    for hm in re.finditer(r"<h[12][^>]*>(.*?)</h[12]>", html_text, flags=re.I | re.S):
        ht = _strip_html_tags(hm.group(1))[:100]
        if ht and ht not in headings:
            headings.append(ht)
        if len(headings) >= 4:
            break

    visible_txt = _strip_html_tags(html_text)[:30000]
    low_txt = visible_txt.lower()
    low_html = html_text.lower()

    # 1. Detect naming style vs cloak white-page
    has_direct_rx = bool(
        re.search(r"\b(tirzepatide|retatrutide|semaglutide|cagrilintide|tesamorelin|ipamorelin)\b", low_txt)
    )
    has_codename = bool(
        re.search(r"\b(tr-?\d{1,2}|rt-?\d{1,2}|sm-?\d{1,2}|glp-?[123]|tirz|reta|sema|cagri)\b", low_txt)
    )
    has_compliant_gateway = bool(
        re.search(r"\b(nad\+|ghk-?cu|bpc-?157|tb-?500|lipo-?c|glutathione|mots-?c|epitalon|semax|selank)\b", low_txt)
    )
    has_peptide_core = bool(
        re.search(r"\b(peptide|peptides|lyophilized|vial|vials|research\s+compounds?|bacteriostatic|hplc)\b", low_txt)
    )
    is_cf_or_forbidden = status_code in (401, 403, 451, 503) or (
        "just a moment" in title_txt.lower() or "attention required" in title_txt.lower() or "access denied" in low_txt[:600]
    )

    is_cloaked = False
    if is_cf_or_forbidden:
        naming_style = "CLOAK_OR_WAF_BLOCKED"
        naming_label_cn = f"落地页开启斗篷/风控拦截 (HTTP {status_code})"
        is_cloaked = True
    elif status_code >= 400:
        naming_style = f"HTTP_{status_code}"
        naming_label_cn = f"落地页异常或已下架 (HTTP {status_code})"
    elif not (has_direct_rx or has_codename or has_compliant_gateway or has_peptide_core):
        naming_style = "CLOAK_WHITEPAGE"
        naming_label_cn = "疑似斗篷白页伪装（外部直访显示非多肽常规商品/资讯页）"
        is_cloaked = True
    elif has_codename and not has_direct_rx:
        naming_style = "CODENAME_CATALOG"
        naming_label_cn = "简写代号盘（如 TR/RT/SM/GLP 代号防扫目录）"
    elif has_compliant_gateway and not has_direct_rx:
        naming_style = "COMPLIANT_GATEWAY_CATALOG"
        naming_label_cn = "合规门面目录盘（主展 NAD+/GHK-Cu/BPC-157 等合规科研瓶）"
    elif has_direct_rx:
        naming_style = "DIRECT_PEPTIDE_CATALOG"
        naming_label_cn = "直标全系科研多肽独立站目录（明盘展示全品名）"
    else:
        naming_style = "RESEARCH_SUPPLY_LP"
        naming_label_cn = "科研试剂/源头供应链展示落地页"

    # 2. Extract prices (excluding 'free shipping over $X' thresholds), specs, and promo tiers
    price_scan_txt = re.sub(r"(?:over|above|orders)\s*\$\s?\d+(?:\.\d{1,2})?", " ", visible_txt, flags=re.I)
    raw_prices: list[float] = []
    for pm in re.finditer(r"\$\s?(\d{2,4}(?:\.\d{1,2})?)\b", price_scan_txt):
        try:
            val = float(pm.group(1))
            if 12.0 <= val <= 3500.0:
                raw_prices.append(val)
        except ValueError:
            continue
    price_band = ""
    if raw_prices:
        lo, hi = min(raw_prices), max(raw_prices)
        price_band = f"${lo:g}" if abs(hi - lo) < 1.0 else f"${lo:g} - ${hi:g}"

    specs_found = sorted(
        set(
            m.group(0).lower().replace(" ", "")
            for m in re.finditer(r"\b(?:\d{1,3}\s*(?:mg|ml|iu)|10\s*vials?|kit(?:s)?)\b", low_txt)
        )
    )[:6]
    promos_found: list[str] = []
    for pat, label in (
        (r"buy\s*\d+\s*get\s*\d+", "买赠阶梯(Buy X Get Y)"),
        (r"\b\d{1,2}%\s*off\b", "折扣码/满减(% OFF)"),
        (r"free\s+shipping", "满额包邮(Free Shipping)"),
        (r"\b(?:bulk|wholesale|tier\s+pricing|moq)\b", "批发阶梯价(Bulk/MOQ)"),
    ):
        if re.search(pat, low_txt):
            promos_found.append(label)

    # 3. Trust anchors, private domain widgets & payment hints
    trust_badges: list[str] = []
    for kw, lb in (
        ("janoshik", "Janoshik第三方盲测"),
        ("hplc", "HPLC纯度谱图"),
        ("coa", "批次COA证书"),
        ("mass spec", "质谱核验"),
        ("99%", ">=99%纯度标示"),
        ("usa warehouse", "美仓现货标识"),
        ("us warehouse", "美仓现货标识"),
    ):
        if kw in low_txt and lb not in trust_badges:
            trust_badges.append(lb)

    private_channels: list[str] = []
    if "wa.me/" in low_html or "api.whatsapp.com" in low_html or "whatsapp" in low_txt:
        private_channels.append("页内挂载WhatsApp导流")
    if "t.me/" in low_html or "telegram" in low_txt:
        private_channels.append("页内挂载Telegram导流")

    pay_methods: list[str] = []
    for kw, lb in (
        ("zelle", "Zelle"),
        ("crypto", "Crypto"),
        ("bitcoin", "BTC"),
        ("usdt", "USDT"),
        ("cashapp", "CashApp"),
        ("cash app", "CashApp"),
        ("venmo", "Venmo"),
        ("apple pay", "ApplePay"),
        ("visa", "卡付(Visa/MC)"),
        ("mastercard", "卡付(Visa/MC)"),
    ):
        if kw in low_txt and lb not in pay_methods:
            pay_methods.append(lb)

    return {
        "probed": True,
        "http_status": status_code,
        "final_url": final_url,
        "lp_title": title_txt,
        "lp_headings": headings,
        "lp_cloak_or_naming_style": naming_style,
        "lp_naming_label_cn": naming_label_cn,
        "is_cloaked": is_cloaked,
        "lp_price_band": price_band,
        "lp_specs": specs_found,
        "lp_promos": promos_found,
        "lp_trust_badges": trust_badges,
        "lp_private_channels": private_channels,
        "lp_payment_hints": pay_methods,
    }


def probe_external_storefront_lp(raw_url: str, timeout_sec: float = 8.0) -> dict[str, Any]:
    """Perform a single safe read-only GET (`<=256KB`, `8s` timeout) against an external storefront URL."""
    if not is_safe_external_storefront_url(raw_url):
        return {"probed": False, "reason": "skipped_non_storefront_or_test_domain"}
    clean_url = sanitize_storefront_url(raw_url)
    if not clean_url:
        return {"probed": False, "reason": "invalid_url"}

    try:
        with httpx.Client(timeout=timeout_sec, follow_redirects=True, headers=DESKTOP_BROWSER_HEADERS) as client:
            with client.stream("GET", clean_url) as resp:
                # Re-verify final redirected host never lands on social platforms
                final_host = (resp.url.host or "").lower()
                if any(final_host == b or final_host.endswith("." + b) for b in FORBIDDEN_LP_HOST_SUFFIXES):
                    return {"probed": False, "reason": "redirected_to_social_domain"}
                chunks: list[bytes] = []
                total = 0
                for chunk in resp.iter_bytes():
                    chunks.append(chunk)
                    total += len(chunk)
                    if total >= 262_144:
                        break
                raw_bytes = b"".join(chunks)
                html_txt = raw_bytes.decode("utf-8", errors="ignore")
                return _extract_lp_signals_from_html(resp.status_code, str(resp.url), html_txt)
    except Exception as exc:
        return {
            "probed": False,
            "error": f"{type(exc).__name__}: {str(exc)[:120]}",
        }


def probe_competitor_funnel(
    ad: dict[str, Any],
    *,
    lp_cache: dict[str, dict[str, Any]] | None = None,
    enable_network_lp_probe: bool = True,
) -> dict[str, Any]:
    """Build complete `funnel_intel` dict combining zero-request snapshot parsing + 8s storefront LP probe."""
    link_url = str(ad.get("link_url") or "").strip()
    dom = str(ad.get("landing_domain") or "").lower().strip()
    cta = str(ad.get("cta") or "").strip()
    cta_low = cta.lower()
    ad_text = str(ad.get("ad_text") or "")
    headline = str(ad.get("headline") or "")
    collation_cnt = max(1, int(ad.get("collation_count") or 1))

    wa_info = _extract_whatsapp_details(link_url, ad_text, headline)
    is_wa_url = any(k in link_url.lower() for k in ("whatsapp.com", "wa.me")) or any(k in dom for k in ("whatsapp.com", "wa.me"))
    is_wa_cta = "whatsapp" in cta_low
    is_social_dom = (not dom) or any(dom == b or dom.endswith("." + b) for b in FORBIDDEN_LP_HOST_SUFFIXES)

    if is_wa_url or is_wa_cta or (is_social_dom and wa_info["wa_phone_masked"]):
        funnel_type = "WHATSAPP_DIRECT"
        reg_short = wa_info["wa_region"].split(" ")[0] if wa_info["wa_region"] else ""
        funnel_badge = f"💬 跳 WhatsApp 询盘 {f'({reg_short})' if reg_short else ''}".strip()
        preset_part = f"，预设询盘暗语：「{wa_info['wa_preset_text'][:60]}」" if wa_info["wa_preset_text"] else ""
        reg_part = f"（{wa_info['wa_region']} {wa_info['wa_phone_masked']}）" if wa_info["wa_region"] else ""
        deterministic_summary = f"WhatsApp 私域直聊盘{reg_part}，按钮「{cta or 'Send WhatsApp Message'}」直接跳过繁琐收银台拉群/发批发价目表{preset_part}。"
        lp_data: dict[str, Any] = {"probed": False}
    elif not is_social_dom and link_url:
        funnel_type = "STOREFRONT_LP"
        cache_key = sanitize_storefront_url(link_url) or dom
        if lp_cache is not None and cache_key in lp_cache:
            lp_data = lp_cache[cache_key]
        elif enable_network_lp_probe:
            lp_data = probe_external_storefront_lp(link_url)
            if lp_cache is not None and cache_key:
                lp_cache[cache_key] = lp_data
        else:
            lp_data = {"probed": False}

        http_st = int(lp_data.get("http_status") or 0)
        if lp_data.get("is_cloaked"):
            funnel_badge = "🛡️ 落地页带斗篷"
        elif lp_data.get("probed") and http_st == 429:
            funnel_badge = "🛡️ 跳独立站（防爬限流未穿透）"
        elif lp_data.get("probed") and 200 <= http_st < 400:
            funnel_badge = "🛒 跳独立站落地页（已穿透）"
        else:
            funnel_badge = "🛒 跳独立站落地页"

        if lp_data.get("probed"):
            parts = [f"独立站承接（{dom}）：{lp_data.get('lp_naming_label_cn') or '在线商城'}"]
            if lp_data.get("lp_title"):
                parts.append(f"标题「{lp_data['lp_title'][:55]}」")
            if lp_data.get("lp_price_band"):
                parts.append(f"页面可见价格带 {lp_data['lp_price_band']}")
            if lp_data.get("lp_promos"):
                parts.append(f"促销：{', '.join(lp_data['lp_promos'][:2])}")
            if lp_data.get("lp_trust_badges"):
                parts.append(f"信任背书：{', '.join(lp_data['lp_trust_badges'][:3])}")
            if lp_data.get("lp_private_channels"):
                parts.append(f"{', '.join(lp_data['lp_private_channels'])}")
            if lp_data.get("lp_payment_hints"):
                parts.append(f"支付提示：{', '.join(lp_data['lp_payment_hints'][:3])}")
            deterministic_summary = "；".join(parts) + "。"
        else:
            deterministic_summary = f"独立站落地页承接（{dom}，CTA：{cta or 'Shop Now'}），引导访客进入外部站点选购目录。"
    else:
        funnel_type = "MESSENGER_OR_IG_DM"
        funnel_badge = "📩 跳主页私信询盘"
        wa_note = f"（正文同步留有 {wa_info['wa_region']} WhatsApp）" if wa_info["wa_region"] else ""
        deterministic_summary = f"FB/IG 主页私信询价盘（CTA：{cta or 'Send Message'}）{wa_note}，零外链落地页规避域名风控，私信发报价单成交。"
        lp_data = {"probed": False}

    return {
        "funnel_type": funnel_type,
        "funnel_badge": funnel_badge,
        "link_url": sanitize_storefront_url(link_url) if funnel_type == "STOREFRONT_LP" else link_url[:300],
        "landing_domain": dom,
        "cta": cta,
        "collation_count": collation_cnt,
        "whatsapp": wa_info,
        "lp_probe": lp_data,
        "deterministic_funnel_summary": deterministic_summary,
    }


def load_our_sku_catalog_prompt_block(con: sqlite3.Connection) -> str:
    """Load our real `sku_catalog_margins` table into a compact prompt block for SKU-bound competitor playbooks."""
    try:
        rows = con.execute(
            """
            SELECT sku_code, COALESCE(NULLIF(product_full_name, ''), NULLIF(product_name_en, ''), product_name_cn) AS name,
                   spec_label, retail_price_usd, cost_100box_cny, external_market_heat, is_promoted_focus, is_manual_pinned
            FROM sku_catalog_margins
            ORDER BY is_manual_pinned DESC,
                     CASE
                         WHEN UPPER(sku_code || ' ' || COALESCE(product_name_en, '') || ' ' || COALESCE(product_full_name, ''))
                              GLOB '*NAD*'
                           OR UPPER(sku_code || ' ' || COALESCE(product_name_en, '') || ' ' || COALESCE(product_full_name, ''))
                              GLOB '*GHK*'
                           OR UPPER(sku_code || ' ' || COALESCE(product_name_en, '') || ' ' || COALESCE(product_full_name, ''))
                              GLOB '*LIPO*'
                           OR UPPER(sku_code || ' ' || COALESCE(product_name_en, '') || ' ' || COALESCE(product_full_name, ''))
                              GLOB '*BPC*'
                         THEN 1 ELSE 0
                     END DESC,
                     is_promoted_focus DESC,
                     retail_price_usd DESC
            LIMIT 40
            """
        ).fetchall()
    except sqlite3.Error:
        rows = []

    if not rows:
        return (
            "我方核心在售货盘：TR20 (Tirzepatide 20mg*10vials $55), TR30 ($82), RT20 (Retatrutide 20mg*10vials $86.3), "
            "RT40 ($148), SM10 (Semaglutide 10mg*10vials $42), NAD100 (NAD+ 100mg*10vials $35), "
            "LIPOC (LIPO-C Blend 10ml*10vials $48), GHK50 (GHK-Cu 50mg*10vials $45), BPC10 (BPC-157 10mg*10vials $39)。"
        )

    items: list[str] = []
    for r in rows:
        code = str(r["sku_code"] or "").strip()
        name = str(r["name"] or code).strip()
        price = r["retail_price_usd"]
        price_str = f"${float(price):g}" if price is not None else "待定"
        tag = "【主推】" if (r["is_manual_pinned"] or r["is_promoted_focus"]) else ""
        items.append(f"{code}{tag}: {name} (站内标价 {price_str})")
    return "我方独立站当前真实在售货盘（`sku_catalog_margins`）：" + "；".join(items) + "。"
