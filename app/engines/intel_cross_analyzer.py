"""9th-Dimension Enemy-vs-Self Cross-Site Intelligence Engine (`app/engines/intel_cross_analyzer.py`).

Terminates the `adlib_deep_cache` data island by reading all 8 cached public Meta Ad Library dimensions
and turning them into a 3-second beginner-friendly **Decision Brief ("值不值得借鉴？怎么借？")** grounded
strictly in:
1) THIS ad's actual copy, headline, transcript, media format, and destination track (strictly filtering out
   non-peptide skincare/cosmetic/Amazon/Target/iHerb noise instead of mislabeling them as direct-buy peers);
2) Our Peptides direct-buy methodology (BOF selling-points upfront to filter B2B/high-AOV buyers,
   10-vial kit anchoring, >=99% HPLC COA proof, compliant shorthand codes, 1-AdSet-1-Creative ABO testing);
3) Our own site's real internal tables (`sku_catalog_margins`, `sites`, `creative_slot_posteriors`,
   `contrastive_case_vault`, `build_cited_visitors()`, `whatsapp_voc_insights`, `compliance_and_brand_lexicon`).

Strict Guardrails:
- Zero boilerplate filler: if competitor price wasn't genuinely scraped, NEVER pad with repeated "未抓到标价" rows.
- Strict BUYER RBAC: buyers NEVER see internal factory COGS or raw net-profit USD.
- Strict Epistemic Guardrail (`Ad Brain.pdf` P6–P7, P20–P22): public ads never prove competitor spend or profit;
  external intelligence is strictly prior reference subordinate to our own settled CPQI and 30-day Cash POAS.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

from ..ai.llm_router import LLMRouter, scrub_pii_payload
from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..settings import AppSettings
from .evidence_builder import build_cited_visitors
from .sku_market_demand import _build_sku_matchers

_PRICE_RE = re.compile(r"\$\s*(\d{2,4}(?:\.\d{1,2})?)")
_DPA_MACRO_RE = re.compile(r"\{\{\s*product\.[^}]+\}\}", re.IGNORECASE)

_NON_PEPTIDE_NOISE_RE = re.compile(
    r"\b(cerave|olay|neutrogena|loreal|l'oreal|skincare|skin\s*care|skin\s*barrier|serum|moisturizer|cleanser|"
    r"shampoo|conditioner|hair\s*loss|thinning\s*hair|collagen\s*(?:powder|capsules|gummies|peptides?)|"
    r"hyaluronic|retinol|niacinamide|wrinkle|anti[\s\-]?aging|pore\s*minimizer|face\s*mask|eye\s*cream|"
    r"lip\s*balm|lash\s*serum|sunscreen|spf\s*\d+|exfoliat|acne|dermatologist|k[\s\-]?beauty|cosmetic|"
    r"makeup|foundation|mascara|softgels?|gummies|multivitamin|probiotic|biotin|saw\s*palmetto|pumpkin\s*seed)\b",
    re.IGNORECASE,
)

_RESEARCH_PEPTIDE_RE = re.compile(
    r"\b(lyophilized|vial|vials|10[\s\-]?vial|research\s*peptide|research\s*compound|janoshik|hplc|"
    r"batch\s*coa|certificate\s*of\s*analysis|retatrutide|tirzepatide|semaglutide|cagrilintide|"
    r"bpc[\s\-]?157|tb[\s\-]?500|ghk[\s\-]?cu|mots[\s\-]?c|ss[\s\-]?31|ipamorelin|cjc[\s\-]?1295|"
    r"tesamorelin|epitalon|nad\+?\s*(?:100|500|1000)|lipo[\s\-]?c|rt\d{2}|tr\d{2}|sm\d{2}|glp[\s\-]?[123]|"
    r"reconstitution|bacteriostatic\s*water|peptide\s*factory|peptide\s*wholesale|peptide\s*supplier)\b",
    re.IGNORECASE,
)

_THIRD_PARTY_PLATFORMS = (
    "amazon.", "target.", "iherb.", "sephora.", "kohls.", "walmart.", "ulta.", "ebay.", "etsy.", "tiktok.com", "shop.app",
)


def _load_cache_entry(con: sqlite3.Connection, kind: str, target_id: str) -> dict[str, Any] | None:
    if not target_id:
        return None
    row = con.execute(
        "SELECT payload_json, fetched_at FROM adlib_deep_cache WHERE cache_key = ?",
        (f"{kind}:{target_id}",),
    ).fetchone()
    if not row or not row["payload_json"]:
        return None
    try:
        data = json.loads(row["payload_json"])
        return data if isinstance(data, dict) else None
    except ValueError:
        return None


def _load_first_cache(con: sqlite3.Connection, candidates: list[tuple[str, str]]) -> dict[str, Any] | None:
    for kind, tid in candidates:
        if tid:
            hit = _load_cache_entry(con, kind, tid)
            if hit is not None:
                return hit
    return None


def _resolve_ad_visual_bytes(
    settings: AppSettings,
    ad_obj: dict[str, Any],
    intel_row: sqlite3.Row | None,
) -> bytes | None:
    """Resolve the ad's actual creative image (or video poster frame) bytes from local SSD cache for multimodal vision."""
    # 1. Local permanent `intel_creatives` image if available
    if intel_row and intel_row["image_path"]:
        p = settings.intel_media_dir / str(intel_row["image_path"])
        if p.exists() and p.is_file():
            try:
                raw = p.read_bytes()
                if 512 <= len(raw) <= 8 * 1024 * 1024:
                    return raw
            except OSError:
                pass

    # 2. Pick primary image or video poster URL from `ad_obj` or `cards[0]`
    cards = ad_obj.get("cards") if isinstance(ad_obj.get("cards"), list) else []
    c0 = cards[0] if cards and isinstance(cards[0], dict) else {}
    img_url = str(
        ad_obj.get("poster")
        or ((ad_obj.get("images") or [""])[0] if isinstance(ad_obj.get("images"), list) and ad_obj.get("images") else "")
        or c0.get("poster")
        or c0.get("image")
        or ""
    ).strip()
    if not img_url:
        return None
    try:
        from ..ingestors.adlib_monitor_engine import fetch_and_cache_fb_image, is_fb_cdn_url

        if is_fb_cdn_url(img_url):
            cached = fetch_and_cache_fb_image(settings, img_url)
            if cached:
                raw = cached[0].read_bytes()
                if 512 <= len(raw) <= 8 * 1024 * 1024:
                    return raw
    except Exception:
        return None
    return None


def _save_cross_cache(con: sqlite3.Connection, cache_key: str, target_id: str, payload: dict[str, Any]) -> None:
    kind = cache_key.split(":", 1)[0] if ":" in cache_key else "CROSS_VERDICT_V6"
    try:
        con.execute(
            """
            INSERT INTO adlib_deep_cache (cache_key, cache_kind, target_id, payload_json, fetched_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                cache_kind = excluded.cache_kind,
                payload_json = excluded.payload_json,
                fetched_at = excluded.fetched_at
            """,
            (cache_key, kind, target_id, json.dumps(payload, ensure_ascii=False), utc_now_iso()),
        )
        con.commit()
    except sqlite3.Error:
        pass


def _resolve_clean_ad_copy(ad_obj: dict[str, Any]) -> tuple[str, str]:
    """Resolve real title & body from `ad_obj`, falling back to `cards[]` if top-level is `{{product.*}}`."""
    cards = ad_obj.get("cards") if isinstance(ad_obj.get("cards"), list) else []

    def _is_macro(val: str) -> bool:
        s = str(val or "").strip()
        if not s or "{{" not in s:
            return False
        return not re.sub(r"[\s·\-|,.;:/()\[\]—–]+", "", _DPA_MACRO_RE.sub("", s))

    def _pick(field: str, card_key: str) -> str:
        raw = str(ad_obj.get(field) or "").strip()
        if raw and not _is_macro(raw):
            return _DPA_MACRO_RE.sub("", raw).strip(" ·-|—")
        for c in cards:
            if not isinstance(c, dict):
                continue
            cand = str(c.get(card_key) or "").strip()
            if cand and not _is_macro(cand):
                return _DPA_MACRO_RE.sub("", cand).strip(" ·-|—")
        return ""

    return _pick("title", "title"), _pick("body", "body")


def _infer_competitor_hook_and_sp(text_blob: str) -> tuple[str, str, str]:
    """Map external ad text/title/transcript into our canonical `(hook_tag, selling_point_tag, angle_cn)`."""
    low = (text_blob or "").lower()
    if any(k in low for k in ("coa", "hplc", "99%", "janoshik", "purity", "third-party", "lab tested")):
        return "源头厂家", "纯度", "第三方纯度 / COA 权威背书"
    if any(k in low for k in ("warehouse", "fast", "dispatch", "5-8 day", "us stock", "cold chain", "in stock", "delivery")):
        return "发货速度", "现货库存", "美仓现货 / 冷链极速达"
    if any(k in low for k in ("wholesale", "bulk", "tier", "% off", "save ", "price list", "factory direct", "middleman")):
        return "价格优势", "价格优势", "去中间商 / 整盒阶梯价"
    if any(k in low for k in ("factory", "manufacturer", "gmp", "lyophilized", "synthesis")):
        return "源头厂家", "纯度", "源头工厂 / 冻干产线实力"
    if any(k in low for k in ("dr.", "doctor", "dermatologist", "clinic", "physician", "md", "scientist")):
        return "源头厂家", "纯度", "医生 / 专家权威口播背书"
    return "现货库存", "纯度", "产品实拍 / 成分卖点展示"


def _detect_real_content_hooks(text_blob: str, media_type: str, is_peptide: bool) -> list[str]:
    """Extract specific, plain-Chinese hook tactics genuinely observed in THIS ad's copy/transcript."""
    low = (text_blob or "").lower()
    hooks: list[str] = []
    if any(k in low for k in ("dr.", "doctor", "dermatologist", "physician", "clinic", "expert")):
        hooks.append("专家/医生身份背书（前3秒快速建信）")
    if any(k in low for k in ("coa", "hplc", "99%", "janoshik", "purity", "lab test", "third-party")):
        hooks.append("亮出 >=99% HPLC / COA 第三方质检证明")
    if any(k in low for k in ("middleman", "factory direct", "wholesale", "bulk", "tier", "10-vial", "10 vials", "kit")):
        hooks.append("整盒批发/去中间商前置筛高客单买家")
    if any(k in low for k in ("us warehouse", "cold chain", "5-8 day", "fast ship", "in stock", "discreet")):
        hooks.append("美仓现货/冷链快发消除跨境等待顾虑")
    if any(k in low for k in ("save ", "% off", "code:", "promo", "discount", "bundle")):
        hooks.append("明确折扣码/组合立减价格锚点")
    if any(k in low for k in ("stop ", "tired of", "why ", "problem", "transformation", "before")):
        hooks.append("痛点提问/前后对比强钩子拉停留")
    if not hooks:
        if media_type == "video":
            hooks.append("口播/实拍演示型视频结构")
        else:
            hooks.append("静态产品主视觉直展（文案信息较简略）" if is_peptide else "泛内容种草卡片")
    return hooks[:3]


def _match_skus_in_text(text_blob: str, skus: list[dict[str, Any]]) -> list[str]:
    matchers = _build_sku_matchers(skus)
    low = (text_blob or "").lower()
    hits: list[str] = []
    for code, m in matchers.items():
        if m["code_re"].search(text_blob or ""):
            hits.append(code)
            continue
        for term in m["terms"]:
            if (" " in term or "+" in term or "-" in term) and term in low:
                hits.append(code)
                break
            if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", low):
                hits.append(code)
                break
    return hits


def _extract_competitor_prices(
    landing_data: dict[str, Any] | None,
    text_blob: str,
) -> list[dict[str, Any]]:
    """Extract structured US competitor SKU prices from cached `LANDING_INFO` + fallback regex in ad copy."""
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, float]] = set()
    prod = (landing_data or {}).get("product") if isinstance((landing_data or {}).get("product"), dict) else {}
    prod_title = str(prod.get("title") or (landing_data or {}).get("title") or "").strip()

    variants = prod.get("variants") if isinstance(prod.get("variants"), list) else []
    for v in variants[:12]:
        if not isinstance(v, dict):
            continue
        try:
            p = float(v.get("price")) if v.get("price") is not None else None
        except (TypeError, ValueError):
            p = None
        if p is None or p <= 0:
            continue
        name = str(v.get("name") or prod_title or "规格项").strip()
        key = (name.lower(), round(p, 2))
        if key not in seen:
            seen.add(key)
            out.append({"name": name, "price_usd": round(p, 2), "source": "LANDING_VARIANT"})

    if not out and prod.get("price") is not None:
        try:
            p = float(prod.get("price"))
            if p > 0:
                out.append({"name": prod_title or "主商品", "price_usd": round(p, 2), "source": "LANDING_MAIN"})
        except (TypeError, ValueError):
            pass

    if not out and text_blob:
        for m in _PRICE_RE.finditer(text_blob):
            try:
                p = float(m.group(1))
            except ValueError:
                continue
            if 15.0 <= p <= 3000.0:
                key = ("copy_price", round(p, 2))
                if key not in seen:
                    seen.add(key)
                    out.append({"name": "广告文案标价", "price_usd": round(p, 2), "source": "AD_COPY"})
            if len(out) >= 4:
                break
    return out


def _domain_age_days(created_iso: str | None) -> int | None:
    if not created_iso:
        return None
    s = str(created_iso).strip()[:10]
    try:
        dt = datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
        return max(0, (datetime.now(timezone.utc) - dt).days)
    except ValueError:
        return None


def analyze_external_ad_vs_store(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    ad_id: str,
    site_id: str | None = None,
    viewer_role: str = "BUYER",
    ad_seed: dict[str, Any] | None = None,
    allow_llm: bool = False,
    force_ai_refresh: bool = False,
) -> dict[str, Any]:
    """Perform 9th-Dimension Beginner-Friendly Decision Brief + Structured Cross-Site Intelligence."""
    reg = DynamicRegistry(con)
    is_admin = str(viewer_role or "").upper() == "ADMIN"

    site: dict[str, Any] | None = reg.get_site(site_id) if site_id else None
    if not site:
        all_sites = reg.list_sites(active_only=True)
        site = all_sites[0] if all_sites else None
    eff_site_id = site["site_id"] if site else (site_id or "s0008")
    site_name = site["site_display_name"] if site else eff_site_id
    site_brand = site["current_brand_name"] if site else "VialCove"
    site_age_range = str((site or {}).get("default_age_range") or "30-65+")

    clean_ad_id = str(ad_id or "").strip()

    # ---- 1. Gather all 8 cached external dimensions using exact cache_kind keys ----
    summary_cache = _load_cache_entry(con, "AD_SUMMARY", clean_ad_id) or {}
    detail_cache = _load_first_cache(con, [("AD_DETAIL", clean_ad_id), ("DETAIL", clean_ad_id)]) or {}
    ad_obj: dict[str, Any] = {}
    if isinstance(ad_seed, dict):
        ad_obj.update(ad_seed)
    if isinstance(summary_cache, dict):
        ad_obj.update({k: v for k, v in summary_cache.items() if v not in (None, "", [])})
    if isinstance(detail_cache.get("ad"), dict):
        ad_obj.update({k: v for k, v in detail_cache["ad"].items() if v not in (None, "", [])})

    intel_row = con.execute(
        "SELECT * FROM intel_creatives WHERE ext_ad_id = ? ORDER BY id DESC LIMIT 1",
        (clean_ad_id,),
    ).fetchone()
    if intel_row:
        ad_obj.setdefault("page", intel_row["page_name"])
        ad_obj.setdefault("pageId", intel_row["page_id"])
        ad_obj.setdefault("host", intel_row["landing_domain"])
        ad_obj.setdefault("link", intel_row["link_url"])
        ad_obj.setdefault("body", intel_row["ad_text"])
        ad_obj.setdefault("title", intel_row["headline"])
        ad_obj.setdefault("cta", intel_row["cta"])
        ad_obj.setdefault("days", int(intel_row["max_running_days"] or 1))
        ad_obj.setdefault("variants", int(intel_row["collation_count"] or 1))
        ad_obj.setdefault("dest", "whatsapp" if str(intel_row["funnel_type"] or "") == "WHATSAPP_DIRECT" else "web")

    page_id = str(ad_obj.get("pageId") or "").strip()
    page_url = str(ad_obj.get("pageUrl") or "").strip()
    host = str(ad_obj.get("host") or ad_obj.get("domain") or "").strip().lower()
    link_url = str(ad_obj.get("link") or "").strip()

    ukref_cache = _load_first_cache(con, [("UK_REF", page_id), ("UKREF", page_id)]) if page_id else None
    page_cache = _load_first_cache(con, [("PAGE_PROFILE", page_url), ("PAGE", page_id)])
    company_cache = _load_cache_entry(con, "COMPANY_ADS", f"{page_id}:US") if page_id else None
    transcript_cache = _load_cache_entry(con, "TRANSCRIPT", clean_ad_id)
    landing_cache = _load_cache_entry(con, "LANDING_INFO", link_url) if link_url else None
    site_recon_cache = _load_first_cache(
        con,
        [
            ("SITE_RECON", f"https://{host}" if host else ""),
            ("SITE_RECON", f"https://www.{host}" if host and not host.startswith("www.") else ""),
            ("SITE_RECON", host),
        ],
    )

    loaded_dims: list[str] = []
    if ad_obj:
        loaded_dims.append("概览")
    if ad_obj.get("body") or ad_obj.get("title") or ad_obj.get("images") or ad_obj.get("cards"):
        loaded_dims.append("图文")
    if page_cache:
        loaded_dims.append("主页")
    if site_recon_cache:
        loaded_dims.append("网站")
    if detail_cache.get("eu") or detail_cache.get("audience") or ukref_cache:
        loaded_dims.append("受众")
    if landing_cache:
        loaded_dims.append("落地页")
    if company_cache:
        loaded_dims.append("全盘矩阵")
    if transcript_cache and transcript_cache.get("text"):
        loaded_dims.append("口播稿")

    comp_title, comp_body = _resolve_clean_ad_copy(ad_obj)
    comp_page = str(ad_obj.get("page") or "")
    comp_transcript = str((transcript_cache or {}).get("text") or "")
    comp_lp_title = str(((landing_cache or {}).get("product") or {}).get("title") or (landing_cache or {}).get("title") or "")
    comp_blob = "\n".join(filter(None, [comp_page, comp_title, comp_body, comp_lp_title, comp_transcript, link_url]))
    comp_days = int(ad_obj.get("days") or 1)
    comp_variants = int(ad_obj.get("variants") or 1)
    comp_dest = str(ad_obj.get("dest") or "web").lower()
    comp_media_type = "video" if (ad_obj.get("video") or str(ad_obj.get("type") or "").lower() == "video") else "image"

    # ---- 2. Accurate Track & Category Classification (NEVER mistake Amazon skincare for peptide direct-buy!) ----
    is_third_party_platform = (
        comp_dest == "platform"
        or any(p in host for p in _THIRD_PARTY_PLATFORMS)
        or any(p in link_url.lower() for p in _THIRD_PARTY_PLATFORMS)
    )
    has_research_peptide_signal = bool(_RESEARCH_PEPTIDE_RE.search(comp_blob))
    has_non_peptide_noise = bool(_NON_PEPTIDE_NOISE_RE.search(comp_blob))
    is_non_peptide_noise = (has_non_peptide_noise and not has_research_peptide_signal) or (
        is_third_party_platform and not has_research_peptide_signal
    )

    rdap = (site_recon_cache or {}).get("rdap") if isinstance((site_recon_cache or {}).get("rdap"), dict) else {}
    tranco_rank = (site_recon_cache or {}).get("trancoRank")
    dom_age_days = _domain_age_days(rdap.get("created"))
    comp_wa_contacts = ((site_recon_cache or {}).get("contacts") or {}).get("whatsapp") or []

    # ---- 3. Internal Store Data Lookup ----
    from .margin_and_breakeven import resolve_sku_effective_cost_cny

    fx = reg.get_float("fx_usd_cny", 6.66)
    basis_key = str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")
    sku_rows = [dict(r) for r in con.execute("SELECT * FROM sku_catalog_margins ORDER BY is_manual_pinned DESC, retail_price_usd DESC").fetchall()]
    comp_matched_skus = [] if is_non_peptide_noise else _match_skus_in_text(comp_blob, sku_rows)
    comp_prices = [] if is_non_peptide_noise else _extract_competitor_prices(landing_cache, comp_blob)

    sku_comparisons: list[dict[str, Any]] = []
    comp_min_price = min((p["price_usd"] for p in comp_prices), default=None)
    comp_max_price = max((p["price_usd"] for p in comp_prices), default=None)
    if comp_prices:
        target_sku_rows = [s for s in sku_rows if str(s["sku_code"]).upper() in comp_matched_skus] if comp_matched_skus else sku_rows[:3]
        for s in target_sku_rows[:4]:
            code = str(s["sku_code"]).upper()
            retail = round(float(s.get("retail_price_usd") or 0.0), 2)
            if retail <= 0:
                continue
            eff_cost_raw, _ = resolve_sku_effective_cost_cny(s, basis_key)
            cost_curr = str(s.get("cost_currency") or "CNY").upper()
            if eff_cost_raw > 0:
                cogs_usd = (eff_cost_raw / fx) if (cost_curr == "CNY" and fx > 0) else eff_cost_raw
            else:
                cogs_usd = round(retail * 0.375, 2)
            net_margin_pct = round(((retail * 0.88 - cogs_usd) / retail) * 100.0, 1) if retail > 0 else 0.0
            margin_safe = net_margin_pct >= 32.0
            matched_cp = next((cp["price_usd"] for cp in comp_prices if code.lower() in cp["name"].lower()), comp_min_price)
            price_gap_pct = round(((retail - matched_cp) / matched_cp) * 100.0, 1) if (matched_cp and matched_cp > 0) else None
            if is_admin:
                tactic = (
                    "我方价优且毛利够 → 可直接亮价碾压"
                    if (price_gap_pct is not None and price_gap_pct <= -8.0 and margin_safe)
                    else ("我方偏贵 → 禁打价格战，改打纯度与时效" if (price_gap_pct is not None and price_gap_pct >= 8.0) else "价位接近 → 拼纯度背书与直购体验")
                )
            else:
                tactic = (
                    "我方前台价更有优势 → 可突出满额直购性价比"
                    if (price_gap_pct is not None and price_gap_pct <= -8.0)
                    else ("我方前台偏贵 → 禁打价格战，改打纯度与时效" if (price_gap_pct is not None and price_gap_pct >= 8.0) else "价位接近 → 拼纯度背书与直购体验")
                )
            item: dict[str, Any] = {
                "sku_code": code,
                "our_retail_usd": retail,
                "competitor_price_usd": matched_cp,
                "price_gap_pct": price_gap_pct,
                "tactic_cn": tactic,
            }
            if is_admin:
                item["margin_safe_for_price_anchor"] = margin_safe
                item["our_net_margin_pct"] = net_margin_pct
            sku_comparisons.append(item)

    our_orders_row = con.execute(
        "SELECT COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid_n, COUNT(*) AS tot_n FROM unified_orders WHERE site_id = ? AND is_internal_test = 0",
        (eff_site_id,),
    ).fetchone()
    our_paid_n = int(our_orders_row["paid_n"] or 0) if our_orders_row else 0
    our_tot_ord = int(our_orders_row["tot_n"] or 0) if our_orders_row else 0
    our_pay_rate = round(our_paid_n * 100.0 / our_tot_ord, 1) if our_tot_ord > 0 else None

    comp_hook, comp_sp, comp_angle_cn = _infer_competitor_hook_and_sp(comp_blob)
    post_row = con.execute(
        """
        SELECT settled_runs_n, profitable_wins_n, cash_poas_ratio, alpha_post, beta_post
        FROM creative_slot_posteriors
        WHERE country_code = 'US' AND hook_tag = ? AND (selling_point_tag = ? OR selling_point_tag = '*')
        ORDER BY hierarchy_level DESC, settled_runs_n DESC
        LIMIT 1
        """,
        (comp_hook, comp_sp),
    ).fetchone()
    slot_n = round(float(post_row["settled_runs_n"] or 0.0), 1) if post_row else 0.0
    a_post = float(post_row["alpha_post"] or 1.5) if post_row else 1.5
    b_post = float(post_row["beta_post"] or 3.5) if post_row else 3.5
    shrunk_win_pct = round((a_post / max(0.01, a_post + b_post)) * 100.0, 1)
    slot_poas = round(float(post_row["cash_poas_ratio"] or 0.0), 2) if post_row else 0.0

    # Compliance check against our real banned regex lexicon (`pattern_text`)
    lex_rows = reg.list_lexicon(site_id=eff_site_id, active_only=True)
    active_text_lex_cnt = 0
    comp_compliance_hits: list[str] = []
    comp_compliance_notes: list[str] = []
    for lx in lex_rows:
        etype = str(lx.get("entry_type") or "").upper()
        if etype in ("BAD_PAGE_REGEX", "DEPRECATED_BRAND_WORD"):
            continue
        pat = str(lx.get("pattern_text") or lx.get("term") or "").strip()
        if not pat:
            continue
        active_text_lex_cnt += 1
        try:
            matches = list(re.finditer(pat, comp_blob, re.IGNORECASE))
        except re.error:
            matches = list(re.finditer(re.escape(pat), comp_blob, re.IGNORECASE))
        m = next(
            (
                mx for mx in matches
                if not re.search(
                    r"(?:\b(?:not\s+for|not\s+intended\s+for|non[\-\s]|no|zero|without|never)\s*$|非|无|不含|严禁)\s*$",
                    comp_blob[max(0, mx.start() - 28):mx.start()],
                    re.IGNORECASE,
                )
            ),
            None,
        )
        if m:
            matched_txt = m.group(0).strip()
            if matched_txt and matched_txt.lower() not in {x.lower() for x in comp_compliance_hits}:
                comp_compliance_hits.append(matched_txt)
            note = str(lx.get("reason_note") or "").strip()
            if note and note not in comp_compliance_notes:
                comp_compliance_notes.append(note)

    # Own verified winner / pitfall cases from `contrastive_case_vault`
    own_cases_rows = [
        dict(r)
        for r in con.execute(
            """
            SELECT case_id, polarity, hook_tag, selling_point_tag, scene_carrier_tag,
                   title_cn, lesson_summary_cn, copy_snippet
            FROM contrastive_case_vault
            WHERE site_id = ? OR country_code = 'US'
            ORDER BY CASE WHEN site_id = ? THEN 0 ELSE 1 END, updated_at DESC
            LIMIT 6
            """,
            (eff_site_id, eff_site_id),
        ).fetchall()
    ]
    own_winner_cases = [c for c in own_cases_rows if str(c.get("polarity") or "") == "POSITIVE_WINNER"]
    own_pitfall_cases = [c for c in own_cases_rows if str(c.get("polarity") or "") == "NEGATIVE_PITFALL"]

    # Competitor matrix SKUs (only meaningful for peptide advertisers)
    matrix_ads = (company_cache or {}).get("ads") if isinstance((company_cache or {}).get("ads"), list) else []
    matrix_sku_counts: dict[str, int] = {}
    if not is_non_peptide_noise:
        for ma in matrix_ads[:40]:
            if not isinstance(ma, dict):
                continue
            m_blob = f"{ma.get('title') or ''} {ma.get('body') or ''}"
            for code in _match_skus_in_text(m_blob, sku_rows):
                matrix_sku_counts[code] = matrix_sku_counts.get(code, 0) + 1
    top_matrix_skus = [
        {"sku_code": k, "competitor_active_ads": v}
        for k, v in sorted(matrix_sku_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:4]
    ]

    voc_rows = [
        dict(r)
        for r in con.execute(
            """
            SELECT objection_category, mapped_hook_tag, mapped_selling_point_tag,
                   customer_raw_quote, winning_rebuttal_text, distilled_ad_hook_cn, hit_count
            FROM whatsapp_voc_insights
            WHERE status = 'APPROVED_ACTIVE'
            ORDER BY hit_count DESC
            LIMIT 6
            """
        ).fetchall()
    ]
    matched_voc = [v for v in voc_rows if v.get("mapped_hook_tag") == comp_hook or v.get("mapped_selling_point_tag") == comp_sp][:2]
    our_visitors = build_cited_visitors(con, site_ids=[eff_site_id])
    detected_hooks = _detect_real_content_hooks(comp_blob, comp_media_type, not is_non_peptide_noise)

    # ---- 4. Deterministic "总—分—总" Analysis Board (Zero fabricated data · Plain buyer language) ----
    if is_non_peptide_noise:
        compat_level = "OFF_TRACK_NOISE"
        compat_badge = "🔴 错类 · 美妆护肤/第三方平台"
        verdict_level = "SKIP"
        verdict_badge = "🔴 不建议借鉴 · 直接跳过"
        track_tag = "美妆护肤 / 第三方平台零售"
        verdict_title = "品类与承接完全不对口，直接跳过"
        why_verdict = (
            f"这是「{comp_page or '第三方平台'}」在 {host or '电商平台'} 卖护肤/日常保健品的 C 端种草广告，"
            "客单价和受众跟我方高客单科研冻干多肽直购站完全不同。"
        )
        borrow_points = [f"仅作泛灵感：{detected_hooks[0]}"] if detected_hooks else []
        avoid_points = [
            "严禁照搬美妆/C端零售画风，进站全是低意向散客",
            f"对方走 {host or '第三方平台'} 承接，跟我方独立站直购不是同一套逻辑",
        ]
        site_action = "直接跳过这条，回列表筛真同行，或搜 Lyophilized Peptides / Retatrutide。"
    elif comp_dest in ("whatsapp", "messenger", "instagram") or (comp_wa_contacts and comp_dest != "web"):
        compat_level = "ADAPT_FOR_DIRECT_BUY"
        compat_badge = "🟡 私域聊单盘 · 需大改"
        verdict_level = "PARTIAL_BORROW"
        verdict_badge = "🟡 只借 1 招 · 必须改成直购版"
        track_tag = "多肽同品类 · 私域聊单承接"
        verdict_title = f"同行在跑多肽（在投 {comp_days} 天），但承接是私域聊单"
        why_verdict = f"卖点和品类对口，但对方拉去 {ad_obj.get('destLabelCn') or '私域'} 靠人工谈单，照搬到直购站会招来问价散客。"
        borrow_points = [
            f"可借切入：{'；'.join(detected_hooks[:2])}",
            "可借主视觉清晰度与信任元素排布",
        ]
        avoid_points = [
            "禁放绿条 WhatsApp 或“私信询价”，会把只问不买的散客招进站",
            *( [f"删掉对方违规敏感词：{', '.join(comp_compliance_hits[:3])}"] if comp_compliance_hits else ["首屏必须补 10 支整盒规格与官网阶梯价"] ),
        ]
        site_action = f"只借主视觉版式，进审图室改成【{site_brand}】10支整盒 + 99% COA 官网直购版。"
    elif (dom_age_days is not None and dom_age_days >= 540) or (isinstance(tranco_rank, int) and tranco_rank <= 250000):
        compat_level = "HIGH_RISK_MATURE_BRAND"
        compat_badge = "🟡 老牌大站 · 需补信任锚点"
        verdict_level = "PARTIAL_BORROW"
        verdict_badge = "🟡 只借 1 招 · 新站不能抄极简图"
        track_tag = "多肽独立站 · 老牌成熟站"
        verdict_title = f"老牌成熟大站（在投 {comp_days} 天），借结构别抄极简"
        why_verdict = "对方靠多年品牌口碑就能出单；我方独立站必须把规格、纯度证明和发货时效直接写透在首屏。"
        borrow_points = [
            f"可借切入：{'；'.join(detected_hooks[:2])}",
            *( [f"同卖热款：{', '.join(comp_matched_skus[:3])}，与本站货盘重合"] if comp_matched_skus else ["参考其专业科研视觉质感与留白层次"] ),
        ]
        avoid_points = [
            "别照抄光秃秃没文字的纯品牌图，新站缺信任容易高点击零结账",
            *( [f"剔除对方违规词：{', '.join(comp_compliance_hits[:3])}"] if comp_compliance_hits else ["首屏补齐 >=99% COA 角标与美仓 5-8 天达"] ),
        ]
        site_action = f"保留版式骨架，进审图室补上【{site_brand}】COA 角标与真实阶梯价。"
    else:
        compat_level = "HIGH_COMPATIBLE"
        compat_badge = "🟢 多肽直购同赛道 · 高度可借"
        verdict_level = "RECOMMEND" if (comp_days >= 14 or comp_variants >= 2) else "PARTIAL_BORROW"
        verdict_badge = "🟢 值得借鉴 · 同赛道直购好样本" if verdict_level == "RECOMMEND" else "🟡 同赛道新图 · 可借结构试水"
        track_tag = "科研多肽 · 独立站直购同赛道"
        verdict_title = f"同赛道直购同行（在投 {comp_days} 天 · {comp_variants} 组），值得拆解二创"
        why_verdict = f"与【{site_name}】同属科研多肽独立站直购赛道，可借鉴视觉版式与卖点节奏做成我方原创图。"
        borrow_points = [
            f"可借切入：{'；'.join(detected_hooks[:2])}",
            *( [f"匹配本站主推款：{', '.join(comp_matched_skus[:3])}"] if comp_matched_skus else ["把整盒规格、纯度证明和快发时效前置到首屏筛客"] ),
        ]
        avoid_points = [
            "严禁盗用原图（会被撞图拦截），必须换实拍场景与我方产品图",
            *( [f"删掉对方违规敏感词：{', '.join(comp_compliance_hits[:3])}"] if comp_compliance_hits else ["核对画面规格与时效，只写本站 10 支整盒与真实美仓天数"] ),
        ]
        site_action = f"按【{site_brand}】真实货盘二创 1 张原创图，去审图室体检后领专属链接小预算试水。"

    # Real external market facts check (宁缺毋滥: only emit peer_market card when real evidence exists!)
    has_peer_market_facts = bool(
        sku_comparisons
        or dom_age_days is not None
        or isinstance(tranco_rank, int)
        or top_matrix_skus
        or comp_dest in ("whatsapp", "messenger", "instagram")
    )
    has_own_history_facts = bool(slot_n >= 1.0 or own_winner_cases or own_pitfall_cases)

    # Compact optional factual pills (kept for API backwards compatibility)
    fact_pills: list[dict[str, str]] = []
    if comp_prices and sku_comparisons:
        first_sc = sku_comparisons[0]
        gap = first_sc.get("price_gap_pct")
        if gap is not None:
            fact_pills.append(
                {
                    "tone": "ok" if gap <= -8 else ("warn" if gap >= 8 else "tag"),
                    "text": f"💰 价盘：{first_sc['sku_code']} 我方 ${first_sc['our_retail_usd']} vs 对方 ${first_sc['competitor_price_usd']}（{first_sc['tactic_cn']}）",
                }
            )
    if not is_non_peptide_noise:
        if slot_n >= 1.0:
            fact_pills.append({"tone": "ok" if shrunk_win_pct >= 45 else "warn", "text": f"🧬 同角度实盘：已跑 {slot_n:.0f} 轮，参考胜率 {shrunk_win_pct}%"})
        elif own_winner_cases:
            fact_pills.append({"tone": "tag", "text": f"🧬 尚未测过「{comp_hook}×{comp_sp}」· 已对照 {len(own_winner_cases)} 条自家赢家"})
    if top_matrix_skus:
        fact_pills.append({"tone": "tag", "text": f"📦 对手重仓款：{', '.join(x['sku_code'] for x in top_matrix_skus[:3])}"})
    if comp_compliance_hits:
        fact_pills.append({"tone": "err", "text": f"🚨 命中禁词：{', '.join(comp_compliance_hits[:3])}（二创必删）"})

    def _build_board_sections(
        *,
        lvl_now: str,
        own_pts: list[str],
        market_pts: list[str],
        fit_pts: list[str],
        mech_good: str,
        mech_bad: str,
    ) -> list[dict[str, Any]]:
        """Assemble clean 2x2 plain-Chinese sections strictly obeying 宁缺毋滥 (no empty/fake boxes)."""
        if lvl_now == "SKIP":
            return []
        secs: list[dict[str, Any]] = []
        # 1. Own history & winner comparison (only if real data exists)
        clean_own = [str(x).strip() for x in own_pts if str(x).strip()][:2]
        if has_own_history_facts and clean_own:
            if slot_n >= 1.0:
                o_badge = f"同角度跑过 {slot_n:.0f} 轮 · 胜率 {shrunk_win_pct}%"
                o_tone = "ok" if shrunk_win_pct >= 45 else "warn"
            else:
                o_badge = f"蓝海未测 · 对照 {len(own_winner_cases)} 条实单赢家"
                o_tone = "tag"
            secs.append({"key": "own_history", "icon": "🧭", "title_cn": "对照自家实盘", "badge_cn": o_badge, "badge_tone": o_tone, "points": clean_own})

        # 2. Peer price / domain / matrix comparison (only if genuine scraped peer facts exist!)
        clean_mkt = [str(x).strip() for x in market_pts if str(x).strip()][:2]
        if has_peer_market_facts and clean_mkt:
            if sku_comparisons and sku_comparisons[0].get("price_gap_pct") is not None:
                sc0 = sku_comparisons[0]
                g0 = sc0["price_gap_pct"]
                m_badge = f"{sc0['sku_code']} 我方 ${sc0['our_retail_usd']} vs 对方 ${sc0['competitor_price_usd']}"
                m_tone = "ok" if g0 <= -8 else ("warn" if g0 >= 8 else "tag")
            elif dom_age_days is not None:
                m_badge = f"对手站龄 {round(dom_age_days / 365.0, 1)} 年" if dom_age_days >= 365 else f"对手新站 {dom_age_days} 天"
                m_tone = "warn" if dom_age_days >= 540 else "tag"
            elif top_matrix_skus:
                m_badge = f"重仓 {', '.join(x['sku_code'] for x in top_matrix_skus[:2])}"
                m_tone = "tag"
            else:
                m_badge = f"承接：{ad_obj.get('destLabelCn') or comp_dest}"
                m_tone = "warn"
            secs.append({"key": "peer_market", "icon": "⚖️", "title_cn": "价盘与对手底细", "badge_cn": m_badge, "badge_tone": m_tone, "points": clean_mkt})

        # 3. Fit against our site methodology & real compliance lexicon
        clean_fit = [str(x).strip() for x in fit_pts if str(x).strip()][:2]
        if clean_fit:
            if comp_compliance_hits:
                f_badge = f"🚨 命中 {len(comp_compliance_hits)} 条站内禁词"
                f_tone = "err"
            else:
                f_badge = "✅ 未触站内禁词"
                f_tone = "ok"
            secs.append({"key": "site_fit", "icon": "🎯", "title_cn": "贴不贴我方打法", "badge_cn": f_badge, "badge_tone": f_tone, "points": clean_fit})

        # 4. Why it works / where copying breaks (mechanism)
        mech_pts: list[str] = []
        if str(mech_good or "").strip():
            clean_good = re.sub(r"^(?:✅\s*)?(?:可取)[：:\s]*", "", str(mech_good).strip())
            mech_pts.append(f"✅ 可取：{clean_good}")
        if str(mech_bad or "").strip():
            clean_bad = re.sub(r"^(?:⛔\s*)?(?:不可取|避坑)[：:\s]*", "", str(mech_bad).strip())
            mech_pts.append(f"⛔ 避坑：{clean_bad}")
        if mech_pts:
            m_life = f"在投 {comp_days} 天" + (f" · {comp_variants} 组" if comp_variants > 1 else "")
            secs.append({"key": "mechanism", "icon": "💡", "title_cn": "为啥有效 & 照抄避坑", "badge_cn": m_life, "badge_tone": "ok" if comp_days >= 14 else "tag", "points": mech_pts[:2]})
        return secs

    # Deterministic separated visual & copy summaries + deterministic board defaults
    if is_non_peptide_noise:
        visual_td = {
            "structure_cn": "美妆护肤/C端零售种草画风（与科研冻干瓶无关）",
            "good_cn": "无直接可借构图",
            "bad_cn": "严禁照抄护肤种草与第三方平台零售视觉",
        }
        copy_td = {
            "structure_cn": f"C端成分种草/平台促销写法（跳向 {host or '第三方平台'}）",
            "good_cn": detected_hooks[0] if detected_hooks else "无直接可借点",
            "bad_cn": "受众和客单价与我方整盒直购完全不搭",
        }
        det_board = []
    else:
        visual_td = {
            "structure_cn": "多肽商业海报/实拍展示（支持多模态读图更新）",
            "good_cn": "主体清晰聚焦产品与科研信任元素，首眼识别快",
            "bad_cn": "照搬易缺我方 10 支整盒、99% COA 与美仓快发锚点",
        }
        copy_td = {
            "structure_cn": f"卖点切入：{'；'.join(detected_hooks[:2])}",
            "good_cn": borrow_points[0] if borrow_points else "卖点集中直切采购关切",
            "bad_cn": avoid_points[-1] if avoid_points else "需补齐 10 支整盒规格与美仓 5-8 天直发",
        }
        det_own_pts: list[str] = []
        if slot_n >= 1.0:
            det_own_pts.append(f"同「{comp_hook}×{comp_sp}」角度我方跑过 {slot_n:.0f} 轮，胜率 {shrunk_win_pct}%。")
        elif own_winner_cases:
            w0 = own_winner_cases[0]
            det_own_pts.append(f"该「{comp_hook}×{comp_sp}」角度自家尚未实测，可作蓝海试水。")
            det_own_pts.append(f"自家实单赢家主要靠「{w0.get('hook_tag')}+{w0.get('selling_point_tag')}」出单，二创可叠加。")
        det_mkt_pts: list[str] = []
        if sku_comparisons:
            sc0 = sku_comparisons[0]
            det_mkt_pts.append(f"{sc0['sku_code']} 价盘对照：{sc0['tactic_cn']}。")
        if dom_age_days is not None:
            det_mkt_pts.append(f"对方域名已建约 {dom_age_days} 天" + (f"（Tranco #{tranco_rank}）" if isinstance(tranco_rank, int) else "") + "。")
        elif top_matrix_skus:
            det_mkt_pts.append(f"对方美区在投矩阵重推 {', '.join(x['sku_code'] for x in top_matrix_skus[:3])}。")
        elif comp_dest in ("whatsapp", "messenger", "instagram"):
            det_mkt_pts.append(f"对方走 {ad_obj.get('destLabelCn') or '私域聊单'}，与我方官网直购承接不同。")
        det_fit_pts = [
            f"命中站内禁词（{', '.join(comp_compliance_hits[:3])}），二创必须全删替换。" if comp_compliance_hits else f"已核查 {active_text_lex_cnt} 条站内合规词，正文未触发硬拦截。",
            f"需按【{site_brand}】标准补全 10 支整盒、99% COA 与美仓 5-8 天达。",
        ]
        det_board = _build_board_sections(
            lvl_now=verdict_level,
            own_pts=det_own_pts,
            market_pts=det_mkt_pts,
            fit_pts=det_fit_pts,
            mech_good=visual_td["good_cn"],
            mech_bad=visual_td["bad_cn"],
        )

    ev_parts = [f"{len(loaded_dims)} 维公开情报"]
    if sku_rows:
        ev_parts.append(f"本站 {len(sku_rows)} 款货盘")
    if own_winner_cases:
        ev_parts.append(f"{len(own_winner_cases)} 条实单赢家")
    if active_text_lex_cnt:
        ev_parts.append(f"{active_text_lex_cnt} 条合规红线")
    evidence_footer_cn = "已核对：" + " · ".join(ev_parts)

    decision_brief: dict[str, Any] = {
        "verdict_level": verdict_level,
        "verdict_badge_cn": verdict_badge,
        "track_tag_cn": track_tag,
        "verdict_title_cn": verdict_title,
        "why_verdict_cn": why_verdict,
        "creative_summary": {"visual_brief_cn": visual_td["structure_cn"], "copy_brief_cn": copy_td["structure_cn"]},
        "board_sections": det_board,
        "visual_note_cn": visual_td["structure_cn"],
        "visual_teardown": visual_td,
        "copy_teardown": copy_td,
        "borrow_points": borrow_points[:2],
        "avoid_points": avoid_points[:2],
        "site_action_cn": site_action,
        "evidence_footer_cn": evidence_footer_cn,
        "fact_pills": fact_pills[:4],
        "ai_powered": False,
        "vision_used": False,
    }

    # ---- 5. Fast Cached Multimodal "总—分—总" Analysis Board (V6) ----
    ai_cross_verdict_md = ""
    ai_powered = False
    ad_image_bytes = _resolve_ad_visual_bytes(settings, ad_obj, intel_row) if allow_llm else None
    has_img_flag = int(ad_image_bytes is not None)
    cv_cache_id = f"{clean_ad_id}:{eff_site_id}:{len(loaded_dims)}:{int(bool(comp_transcript))}:{has_img_flag}:{len(comp_compliance_hits)}"
    cv_cache_key = f"CROSS_VERDICT_V6:{cv_cache_id}"
    cached_ai = None if force_ai_refresh else _load_cache_entry(con, "CROSS_VERDICT_V6", cv_cache_id)
    if cached_ai and isinstance(cached_ai.get("decision_brief"), dict):
        decision_brief = cached_ai["decision_brief"]
        ai_cross_verdict_md = str(cached_ai.get("ai_cross_verdict_md") or "")
        ai_powered = bool(decision_brief.get("ai_powered"))
    elif allow_llm:
        router = LLMRouter(settings)
        if router.public_status()["active"]:
            sys_p = (
                "你是跨境科研多肽独立站的一线投放总监，帮新手投手用 5 秒看懂一条外部广告值不值得借。\n"
                "说话必须极简大白话、按「总—分—总」输出结构化要点，绝不堆段落！\n"
                "【绝对红线（违者作废）】：\n"
                "1) 宁缺毋滥，严禁硬造任何数据！输入 JSON 里没给价格就绝不提价格，没给站龄/矩阵就留空数组，绝不写“未抓到/暂无数据”凑数；\n"
                "2) 严禁出现学术词与缩写黑话：禁止出现「纵向对比」「横向对比」「目标对比」「归因分析」「BOF」「TOF」「CPQI」「POAS」「Lift」「ABO」「VoC」「Dim」；\n"
                "3) 画面与文案拆解尺度从宽：二创必然换我方实拍产品，**严禁**挑刺对手瓶贴小字、畸变字符或常规科研免责句/创意引用表达（如 Not for human consumption / Research only）；只看版式骨架、极端封号大雷（真实针头扎皮肤/直白减肥治病）、劝退视觉信息（如慢物流）与首屏转化锚点；\n"
                "4) 外部公开库看不到对手真实花费和利润，不得把投放天数吹成“对方赚了大钱”，只分析视觉停留与直购转化机制；\n"
                "5) 若对方实际是美妆护肤、胶原蛋白、洗发水或跳 Amazon/Target/iHerb 的普通零售品，果断判 SKIP，且所有分析数组返回空数组 []。\n\n"
                "我方业务基准：高客单科研冻干多肽 10 支装整盒，独立站官网直购；首屏主打 10 支整盒规格 + >=99% COA 纯度证明 + 美仓 5-8 天直发筛掉散客；红线禁针头注射器、皮肤注射、绿条 WhatsApp 询价、医疗疗效对比、处方药全称。\n\n"
                "请你同时亲眼看附带素材原图 + 读文案/口播 + 对照传入的站内真实数据，严格返回 JSON（每条短句 <= 28 字）：\n"
                "{\n"
                '  "verdict_level": "RECOMMEND 或 PARTIAL_BORROW 或 SKIP",\n'
                '  "verdict_badge_cn": "🟢 值得借鉴 或 🟡 只借1招·需改造 或 🔴 不建议借鉴·直接跳过",\n'
                '  "track_tag_cn": "6~12字赛道定性",\n'
                '  "verdict_title_cn": "1句核心拍板（<=22字）",\n'
                '  "why_verdict_cn": "1句大白话总评（<=44字）",\n'
                '  "visual_brief_cn": "1短句总结画面版式骨架与视觉风格（不提瓶身小字，<=34字）",\n'
                '  "copy_brief_cn": "1短句总结文案/口播骨架（开头→卖点→引导，<=34字）",\n'
                '  "own_history_points": ["对照我方历史同角度或实单赢家样本的短句1（<=28字）", "短句2（没有站内数据则直接返回空数组[]）"],\n'
                '  "peer_market_points": ["仅基于已给的真实价盘/对手站龄/对手重仓SKU/私域承接写1~2句短话（未提供这些事实时必须返回[]）"],\n'
                '  "site_fit_points": ["贴合我方直购打法的点（<=28字）", "偏离我方打法或命中合规禁词的点（命中禁词必点名，<=28字）"],\n'
                '  "mechanism_good_cn": "为什么能吸引停留或建信的1个核心原因（<=30字）",\n'
                '  "mechanism_bad_cn": "照搬到我方直购站最容易踩雷或流失的1个原因（<=30字）",\n'
                '  "site_action_cn": "给当前站点的1句具体落地建议（<=44字）"\n'
                "}"
            )
            usr_payload: dict[str, Any] = {
                "our_site": {"name": site_name, "brand": site_brand, "age_range": site_age_range, "paid_orders": our_paid_n},
                "our_top_skus": [{"sku": s["sku_code"], "retail_usd": s["retail_price_usd"]} for s in sku_rows[:6]],
                "external_ad": {
                    "page": comp_page,
                    "days_running": comp_days,
                    "variants": comp_variants,
                    "media_type": comp_media_type,
                    "has_attached_image": bool(ad_image_bytes),
                    "destination_type": comp_dest,
                    "host": host,
                    "link": link_url[:160],
                    "headline": comp_title[:140],
                    "body": comp_body[:500],
                    "video_transcript": comp_transcript[:500],
                    "landing_title": comp_lp_title[:120],
                },
            }
            if sku_comparisons:
                usr_payload["price_collision_facts"] = [
                    {
                        "sku": sc["sku_code"],
                        "our_retail_usd": sc["our_retail_usd"],
                        "competitor_price_usd": sc["competitor_price_usd"],
                        "tactic_cn": sc["tactic_cn"],
                    }
                    for sc in sku_comparisons[:3]
                ]
            if dom_age_days is not None or isinstance(tranco_rank, int) or comp_wa_contacts:
                recon_ctx: dict[str, Any] = {}
                if dom_age_days is not None:
                    recon_ctx["domain_age_days"] = dom_age_days
                if isinstance(tranco_rank, int):
                    recon_ctx["tranco_rank"] = tranco_rank
                if comp_wa_contacts:
                    recon_ctx["site_has_whatsapp"] = True
                usr_payload["competitor_site_recon"] = recon_ctx
            if top_matrix_skus:
                usr_payload["competitor_matrix_top_skus"] = top_matrix_skus[:3]
            if not is_non_peptide_noise and slot_n >= 1.0:
                usr_payload["our_same_angle_history"] = {"angle": f"{comp_hook}×{comp_sp}", "tested_runs": slot_n, "win_rate_pct": shrunk_win_pct}
            if not is_non_peptide_noise and own_winner_cases:
                usr_payload["our_verified_winner_samples"] = [
                    {
                        "angle": f"{w.get('hook_tag')}+{w.get('selling_point_tag')}",
                        "scene": w.get("scene_carrier_tag") or "",
                        "summary": str(w.get("title_cn") or "")[:40],
                    }
                    for w in own_winner_cases[:3]
                ]
            if not is_non_peptide_noise and own_pitfall_cases:
                usr_payload["our_verified_pitfall_samples"] = [
                    {"angle": f"{p.get('hook_tag')}+{p.get('selling_point_tag')}", "summary": str(p.get("lesson_summary_cn") or "")[:60]}
                    for p in own_pitfall_cases[:2]
                ]
            if comp_compliance_hits:
                usr_payload["compliance_traps_hit"] = [
                    {"matched": h, "reason": comp_compliance_notes[i] if i < len(comp_compliance_notes) else "命中站内违禁词"}
                    for i, h in enumerate(comp_compliance_hits[:4])
                ]

            usr_ctx = scrub_pii_payload(usr_payload)
            ai_json = router.generate_json(
                f"请结合附带的素材画面与以下真实数据输出「总—分—总」研判 JSON（无据项必须留空数组）：\n{json.dumps(usr_ctx, ensure_ascii=False)}",
                system_prompt=sys_p,
                image_bytes=ad_image_bytes,
                use_pro=False,
                reasoning_effort=None,
            )
            if isinstance(ai_json, dict) and ai_json.get("verdict_title_cn"):
                lvl = str(ai_json.get("verdict_level") or verdict_level).upper()
                if lvl not in ("RECOMMEND", "PARTIAL_BORROW", "SKIP"):
                    lvl = verdict_level
                v_brief = str(ai_json.get("visual_brief_cn") or visual_td["structure_cn"]).strip()
                c_brief = str(ai_json.get("copy_brief_cn") or copy_td["structure_cn"]).strip()
                m_good = str(ai_json.get("mechanism_good_cn") or visual_td["good_cn"]).strip()
                m_bad = str(ai_json.get("mechanism_bad_cn") or visual_td["bad_cn"]).strip()
                ai_own_pts = ai_json.get("own_history_points") if isinstance(ai_json.get("own_history_points"), list) else []
                ai_mkt_pts = ai_json.get("peer_market_points") if isinstance(ai_json.get("peer_market_points"), list) else []
                ai_fit_pts = ai_json.get("site_fit_points") if isinstance(ai_json.get("site_fit_points"), list) else []
                if comp_compliance_hits and not any(any(h.lower() in str(x).lower() for h in comp_compliance_hits) for x in ai_fit_pts):
                    ai_fit_pts = [*ai_fit_pts[:1], f"对方含禁词（{', '.join(comp_compliance_hits[:3])}），二创必删。"]
                board_secs = _build_board_sections(
                    lvl_now=lvl,
                    own_pts=ai_own_pts,
                    market_pts=ai_mkt_pts,
                    fit_pts=ai_fit_pts,
                    mech_good=m_good,
                    mech_bad=m_bad,
                )
                decision_brief = {
                    "verdict_level": lvl,
                    "verdict_badge_cn": str(ai_json.get("verdict_badge_cn") or verdict_badge),
                    "track_tag_cn": str(ai_json.get("track_tag_cn") or track_tag),
                    "verdict_title_cn": str(ai_json.get("verdict_title_cn") or verdict_title),
                    "why_verdict_cn": str(ai_json.get("why_verdict_cn") or why_verdict),
                    "creative_summary": {"visual_brief_cn": v_brief, "copy_brief_cn": c_brief},
                    "board_sections": board_secs,
                    "visual_note_cn": v_brief,
                    "visual_teardown": {"structure_cn": v_brief, "good_cn": m_good, "bad_cn": m_bad},
                    "copy_teardown": {"structure_cn": c_brief, "good_cn": m_good, "bad_cn": m_bad},
                    "borrow_points": [m_good] if m_good else [],
                    "avoid_points": [m_bad] if m_bad else [],
                    "site_action_cn": str(ai_json.get("site_action_cn") or site_action),
                    "evidence_footer_cn": evidence_footer_cn,
                    "fact_pills": fact_pills[:4],
                    "ai_powered": True,
                    "vision_used": bool(ad_image_bytes),
                }
                ai_powered = True
                _save_cross_cache(
                    con,
                    cv_cache_key,
                    cv_cache_id,
                    {"decision_brief": decision_brief, "ai_cross_verdict_md": ""},
                )

    # Preserve structured legacy sub-blocks for API compatibility & Creative Lab handoff
    pricing_collision = {
        "has_competitor_prices": bool(comp_prices),
        "headline_cn": (f"抓到竞品价带 ${comp_min_price:.0f}–${comp_max_price:.0f}" if comp_prices else ""),
        "competitor_prices": comp_prices[:6],
        "matched_sku_codes": comp_matched_skus,
        "sku_comparisons": sku_comparisons,
    }
    funnel_compatibility = {
        "compatibility_level": compat_level,
        "badge_cn": compat_badge,
        "reason_cn": why_verdict,
        "competitor_dest": comp_dest,
        "competitor_domain_age_days": dom_age_days,
        "competitor_tranco_rank": tranco_rank,
        "competitor_has_wa": bool(comp_wa_contacts or comp_dest == "whatsapp"),
        "our_site_paid_orders": our_paid_n,
        "our_site_checkout_pay_rate_pct": our_pay_rate,
    }
    gene_and_audience_collision = {
        "competitor_inferred_hook": comp_hook,
        "competitor_inferred_sp": comp_sp,
        "competitor_angle_cn": comp_angle_cn,
        "gene_status": "OFF_TRACK" if is_non_peptide_noise else ("BLUE_OCEAN_UNTESTED" if slot_n < 1.0 else ("PROVEN_WINNER_SLOT" if shrunk_win_pct >= 45.0 else "FALSIFIED_MINEFIELD")),
        "gene_badge_cn": track_tag,
        "gene_note_cn": why_verdict,
        "our_slot_settled_n": slot_n,
        "our_slot_shrunk_win_pct": shrunk_win_pct,
        "our_visitor_snapshot": our_visitors,
    }
    if is_admin:
        gene_and_audience_collision["our_slot_cash_poas"] = slot_poas
    matrix_and_voc_collision = {
        "competitor_matrix_total_ads": len(matrix_ads),
        "competitor_top_skus": top_matrix_skus,
        "matched_voc_objections": matched_voc,
        "has_transcript": bool(comp_transcript.strip()),
        "transcript_excerpt": comp_transcript.strip()[:260] if comp_transcript.strip() else "",
        "compliance_traps_in_competitor_copy": comp_compliance_hits[:5],
        "action_summary_cn": site_action,
    }

    creative_lab_cross_brief = {
        "ad_archive_id": clean_ad_id,
        "competitor_page": comp_page,
        "competitor_days": comp_days,
        "competitor_variants": comp_variants,
        "loaded_dimensions": loaded_dims,
        "verdict_level": decision_brief["verdict_level"],
        "verdict_title_cn": decision_brief["verdict_title_cn"],
        "why_verdict_cn": decision_brief["why_verdict_cn"],
        "visual_teardown": decision_brief.get("visual_teardown") or {},
        "copy_teardown": decision_brief.get("copy_teardown") or {},
        "borrow_points": decision_brief["borrow_points"],
        "avoid_points": decision_brief["avoid_points"],
        "pricing_verdict_cn": pricing_collision["headline_cn"],
        "competitor_prices": comp_prices[:4],
        "compatibility_badge_cn": decision_brief["verdict_badge_cn"],
        "gene_badge_cn": decision_brief["track_tag_cn"],
        "competitor_top_skus": top_matrix_skus[:4],
        "compliance_traps": comp_compliance_hits[:4],
        "transcript_excerpt": comp_transcript.strip()[:260] if comp_transcript.strip() else "",
    }

    return {
        "ok": True,
        "ad_id": clean_ad_id,
        "site_id": eff_site_id,
        "site_display_name": site_name,
        "loaded_dimensions": loaded_dims,
        "loaded_dimensions_count": len(loaded_dims),
        "decision_brief": decision_brief,
        "pricing_margin_collision": pricing_collision,
        "funnel_maturity_compatibility": funnel_compatibility,
        "gene_and_audience_collision": gene_and_audience_collision,
        "matrix_and_voc_collision": matrix_and_voc_collision,
        "ai_cross_verdict_md": ai_cross_verdict_md,
        "ai_powered": ai_powered,
        "creative_lab_cross_brief": creative_lab_cross_brief,
        "epistemic_guardrail_cn": "提示：外部公开库看不到对手真实花费和利润，本结论只帮你快速判断“值不值得借、怎么按我方打法改”，最终胜负以我方实测数据为准。",
    }


def get_peer_8d_context_for_internal_engines(
    con: sqlite3.Connection,
    *,
    sku_codes: list[str] | None = None,
    limit: int = 4,
) -> dict[str, Any]:
    """Lightweight read-only summary over `adlib_deep_cache` for internal engines
    (`sku_market_demand.py`, `creative_analyzer.py`, `review_hub.py`) — permanently ends the data island.
    """
    rows = con.execute(
        """
        SELECT cache_key, cache_kind, target_id, payload_json, fetched_at
        FROM adlib_deep_cache
        WHERE cache_kind IN ('LANDING_INFO', 'COMPANY_ADS', 'SITE_RECON', 'AD_SUMMARY')
        ORDER BY fetched_at DESC
        LIMIT 80
        """
    ).fetchall()

    skus = [dict(r) for r in con.execute("SELECT sku_code, product_name_en, retail_price_usd FROM sku_catalog_margins").fetchall()]
    filter_set = {str(c).upper() for c in (sku_codes or []) if c}

    sku_matrix_hits: dict[str, int] = {}
    landing_price_samples: list[dict[str, Any]] = []
    site_maturity_samples: list[dict[str, Any]] = []

    for r in rows:
        kind = str(r["cache_kind"] or "")
        try:
            payload = json.loads(r["payload_json"] or "{}")
        except ValueError:
            continue
        if not isinstance(payload, dict):
            continue

        if kind == "COMPANY_ADS":
            ads_list = payload.get("ads") if isinstance(payload.get("ads"), list) else []
            for ma in ads_list[:25]:
                if not isinstance(ma, dict):
                    continue
                blob = f"{ma.get('title') or ''} {ma.get('body') or ''}"
                for code in _match_skus_in_text(blob, skus):
                    sku_matrix_hits[code] = sku_matrix_hits.get(code, 0) + 1

        elif kind == "LANDING_INFO" and len(landing_price_samples) < limit:
            prices = _extract_competitor_prices(payload, "")
            if prices:
                prod_title = str(((payload.get("product") or {}).get("title") or payload.get("title") or r["target_id"])[:80])
                matched = _match_skus_in_text(prod_title + " " + " ".join(p["name"] for p in prices), skus)
                if not filter_set or not matched or any(m in filter_set for m in matched):
                    landing_price_samples.append(
                        {
                            "url": str(r["target_id"])[:90],
                            "title": prod_title,
                            "matched_skus": matched[:4],
                            "min_price_usd": min(p["price_usd"] for p in prices),
                            "max_price_usd": max(p["price_usd"] for p in prices),
                            "variants_cnt": len(prices),
                        }
                    )

        elif kind == "SITE_RECON" and len(site_maturity_samples) < limit:
            rdap = payload.get("rdap") if isinstance(payload.get("rdap"), dict) else {}
            age_d = _domain_age_days(rdap.get("created"))
            rank = payload.get("trancoRank")
            if age_d is not None or rank is not None:
                site_maturity_samples.append(
                    {
                        "host": str(r["target_id"]),
                        "domain_age_days": age_d,
                        "tranco_rank": rank,
                    }
                )

    return {
        "deep_cache_entries_scanned": len(rows),
        "sku_matrix_hits": sku_matrix_hits,
        "landing_price_samples": landing_price_samples,
        "site_maturity_samples": site_maturity_samples,
    }
