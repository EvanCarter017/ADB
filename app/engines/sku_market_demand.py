"""Three-Source Market Demand & Active-Basis Margin SKU Selection Engine (`app/engines/sku_market_demand.py`).
Welded directly onto `intel_creatives` (Single External Competitor Source of Truth):
- Source 1 (50% weight): Internal store real buying demand across ALL active sites (7d/30d PT):
  paid order box qty + repeat buyer mentions + unpaid checkout cart appearances.
- Source 2 (25% weight): Real-time external peer longevity & frequency from `intel_creatives WHERE archived = 0`
  (`external_peer_ads_cnt`, `max_peer_running_days`) + Admin manual pin boost.
- Source 3 (25% weight): Net margin score under the currently active global/per-SKU cost basis key.
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..utils.tz_clock import pt_date_range
from .evidence_builder import make_evidence_trace, scrub_evidence_for_role
from .margin_and_breakeven import inspect_sku_catalog_anomalies

HEAT_SCORE_MAP = {
    "HOT_EXPLOSIVE": (100.0, "全网爆款"),
    "RISING": (80.0, "上升趋势"),
    "NORMAL": (50.0, "常规款"),
    "COLD": (15.0, "冷门款"),
}

HEAT_PRIORITY = {"COLD": 0, "NORMAL": 1, "RISING": 2, "HOT_EXPLOSIVE": 3}

GENERIC_NAME_STOPWORDS = {
    "peptide",
    "peptides",
    "vial",
    "vials",
    "kit",
    "kits",
    "box",
    "boxes",
    "blend",
    "complex",
    "research",
    "lyophilized",
    "powder",
    "pure",
    "grade",
    "compound",
    "compounds",
    "solution",
    "water",
    "bacteriostatic",
}

COMPOUND_STEM_PREFIXES: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (("retatrutide", "reta ", "reta-", "glp-3", "glp3"), ("RT",)),
    (("tirzepatide", "tirz ", "tirz-", "glp-2", "glp2"), ("TR", "TZ")),
    (("semaglutide", "sema ", "sema-"), ("SM", "SG")),
    (("cagrilintide", "cagri"), ("CGL", "CAG")),
    (("nad+", "nad +", "nad 100", "nad 500", "nad500", "nad100"), ("NAD",)),
    (("lipo-c", "lipoc", "lipo c", "mic+b12"), ("LIPO",)),
    (("ghk-cu", "ghk cu", "ghkcu", "copper peptide"), ("GHK",)),
    (("bpc-157", "bpc157", "bpc 157"), ("BPC", "BB")),
    (("tb-500", "tb500", "tb 500"), ("TB", "BB")),
    (("glutathione",), ("GLU", "GSH")),
    (("mots-c", "motsc", "mots c"), ("MOTS",)),
    (("ss-31", "ss31", "elamipretide"), ("SS31",)),
    (("kpv",), ("KPV",)),
    (("ipamorelin",), ("IPA",)),
    (("cjc-1295", "cjc1295"), ("CJC",)),
    (("tesamorelin",), ("TESA",)),
    (("epitalon", "epithalon"), ("EP",)),
]


def _build_sku_matchers(skus: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Build deterministic code + product-name + stem matchers for every catalog SKU."""
    by_code: dict[str, dict[str, Any]] = {}
    all_codes = [str(s["sku_code"]).strip().upper() for s in skus if s.get("sku_code")]
    for s in skus:
        code = str(s["sku_code"]).strip().upper()
        if not code:
            continue
        code_re = re.compile(rf"(?<![A-Za-z0-9]){re.escape(code)}(?![A-Za-z0-9])", re.IGNORECASE)
        name_en = str(s.get("product_name_en") or s.get("product_full_name") or "").lower()
        # Extract distinctive compound tokens (len >= 4, non-numeric, not generic)
        raw_tokens = re.findall(r"[a-z][a-z0-9\-\+]{2,}", name_en)
        distinctive_terms: set[str] = set()
        for tok in raw_tokens:
            clean_tok = tok.strip("-+")
            if len(clean_tok) < 4 or clean_tok in GENERIC_NAME_STOPWORDS:
                continue
            if re.fullmatch(r"\d+(mg|mcg|iu|ml|vials?|kits?)", clean_tok):
                continue
            distinctive_terms.add(clean_tok)

        for phrases, prefixes in COMPOUND_STEM_PREFIXES:
            if any(code.startswith(pfx) for pfx in prefixes):
                distinctive_terms.update(phrases)

        by_code[code] = {
            "code_re": code_re,
            "terms": sorted(distinctive_terms),
            "all_codes_with_same_prefix": [c for c in all_codes if c[:2] == code[:2]],
        }
    return by_code


def scan_intel_creatives_for_catalog_skus(
    con: sqlite3.Connection,
    skus: list[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Scan `intel_creatives WHERE archived = 0` against `sku_catalog_margins` (`sku_code`, `product_name_en`,
    compound aliases, `sku_match_plan`, and `funnel_intel_json`) to compute real external peer demand."""
    if skus is None:
        skus = [dict(r) for r in con.execute("SELECT * FROM sku_catalog_margins").fetchall()]
    matchers = _build_sku_matchers(skus)
    stats: dict[str, dict[str, Any]] = {
        code: {
            "external_peer_ads_cnt": 0,
            "long_lived_peer_ads_cnt": 0,
            "max_peer_running_days": 0,
            "intel_ids": [],
            "sample_peer_pages": [],
        }
        for code in matchers
    }
    if not matchers:
        return stats

    intel_rows = con.execute(
        """
        SELECT id, ext_ad_id, page_name, headline, ad_text, funnel_summary,
               sku_match_plan, funnel_intel_json, max_running_days, collation_count
        FROM intel_creatives
        WHERE archived = 0
        ORDER BY max_running_days DESC, collation_count DESC, id DESC
        """
    ).fetchall()

    for r in intel_rows:
        try:
            f_intel = json.loads(r["funnel_intel_json"] or "{}")
            if not isinstance(f_intel, dict):
                f_intel = {}
        except ValueError:
            f_intel = {}

        # Exclude explicit short-lived offline contrast churn samples from positive market heat counts
        longevity_tier = str(f_intel.get("longevity_tier") or "").upper()
        if longevity_tier == "SHORT_LIVED_CHURN":
            continue

        q_tags = f_intel.get("quant_tags") if isinstance(f_intel.get("quant_tags"), dict) else {}
        explicit_skus = {
            str(x).strip().upper()
            for x in (q_tags.get("detected_sku_codes") or f_intel.get("detected_sku_codes") or [])
            if str(x).strip()
        }
        lp_products = " ".join(str(x) for x in (f_intel.get("detected_lp_products") or []))
        blob = " \n ".join(
            [
                str(r["headline"] or ""),
                str(r["ad_text"] or ""),
                str(r["funnel_summary"] or ""),
                str(r["sku_match_plan"] or ""),
                lp_products,
            ]
        )
        blob_low = blob.lower()
        days_run = int(r["max_running_days"] or 0)
        collation = int(r["collation_count"] or 1)
        is_long_lived = days_run >= 14 or collation >= 3 or longevity_tier in ("EVERGREEN_WINNER", "SCALING_POTENTIAL")

        matched_codes: set[str] = set()
        # 1) Direct SKU code match or explicit quant tag match
        for code, m in matchers.items():
            if code in explicit_skus or m["code_re"].search(blob):
                matched_codes.add(code)

        # 2) Compound / product name stem match (when ad writes full name like "Retatrutide" or "NAD+" instead of internal code)
        for code, m in matchers.items():
            if code in matched_codes:
                continue
            for term in m["terms"]:
                if (" " in term or "+" in term or "-" in term) and term in blob_low:
                    matched_codes.add(code)
                    break
                if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", blob_low):
                    matched_codes.add(code)
                    break

        for code in matched_codes:
            st = stats[code]
            st["external_peer_ads_cnt"] += 1
            if is_long_lived:
                st["long_lived_peer_ads_cnt"] += 1
            if days_run > st["max_peer_running_days"]:
                st["max_peer_running_days"] = days_run
            st["intel_ids"].append(int(r["id"]))
            if len(st["sample_peer_pages"]) < 3:
                pg = str(r["page_name"] or r["ext_ad_id"] or f"#{r['id']}")
                st["sample_peer_pages"].append(f"{pg} ({days_run}d)")

    # Also fuse 8-dim `adlib_deep_cache` (`COMPANY_ADS` full US active matrices & `LANDING_INFO` scraped prices)
    try:
        deep_rows = con.execute(
            """
            SELECT cache_kind, target_id, payload_json
            FROM adlib_deep_cache
            WHERE cache_kind IN ('COMPANY_ADS', 'LANDING_INFO')
            ORDER BY fetched_at DESC
            LIMIT 60
            """
        ).fetchall()
    except sqlite3.Error:
        deep_rows = []

    for dr in deep_rows:
        try:
            payload = json.loads(dr["payload_json"] or "{}")
        except ValueError:
            continue
        if not isinstance(payload, dict):
            continue
        kind = str(dr["cache_kind"] or "")
        if kind == "COMPANY_ADS":
            c_ads = payload.get("ads") if isinstance(payload.get("ads"), list) else []
            for ma in c_ads[:30]:
                if not isinstance(ma, dict):
                    continue
                m_blob = f"{ma.get('title') or ''} {ma.get('body') or ''}"
                m_low = m_blob.lower()
                m_days = int(ma.get("days") or 0)
                for code, m in matchers.items():
                    hit = bool(m["code_re"].search(m_blob)) or any(
                        (term in m_low if (" " in term or "+" in term or "-" in term) else bool(re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", m_low)))
                        for term in m["terms"]
                    )
                    if hit:
                        st = stats[code]
                        st["deep_matrix_ads_cnt"] = int(st.get("deep_matrix_ads_cnt") or 0) + 1
                        if m_days >= 14:
                            st["long_lived_peer_ads_cnt"] += 1
                        if m_days > st["max_peer_running_days"]:
                            st["max_peer_running_days"] = m_days
        elif kind == "LANDING_INFO":
            prod = payload.get("product") if isinstance(payload.get("product"), dict) else {}
            p_title = str(prod.get("title") or payload.get("title") or "")
            p_vars = prod.get("variants") if isinstance(prod.get("variants"), list) else []
            var_blob = p_title + " " + " ".join(str(v.get("name") or "") for v in p_vars[:10] if isinstance(v, dict))
            var_low = var_blob.lower()
            var_prices = [
                float(v["price"])
                for v in p_vars[:10]
                if isinstance(v, dict) and v.get("price") is not None and str(v["price"]).replace(".", "", 1).isdigit()
            ]
            if not var_prices and prod.get("price") is not None:
                try:
                    var_prices = [float(prod["price"])]
                except (TypeError, ValueError):
                    var_prices = []
            if var_prices:
                for code, m in matchers.items():
                    hit = bool(m["code_re"].search(var_blob)) or any(
                        (term in var_low if (" " in term or "+" in term or "-" in term) else bool(re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", var_low)))
                        for term in m["terms"]
                    )
                    if hit:
                        st = stats[code]
                        bucket = st.setdefault("competitor_scraped_prices_usd", [])
                        if len(bucket) < 8:
                            bucket.append(round(min(var_prices), 2))

    return stats


def infer_dynamic_heat_from_peer_stats(
    current_heat: str,
    *,
    is_manual_pinned: bool,
    peer_ads_cnt: int,
    long_lived_cnt: int,
    max_days: int,
) -> str:
    """Compute effective external heat when not manually locked by Admin."""
    cur = str(current_heat or "NORMAL").upper()
    if cur not in HEAT_PRIORITY:
        cur = "NORMAL"
    if is_manual_pinned:
        return cur

    inferred = "NORMAL"
    if long_lived_cnt >= 2 or (peer_ads_cnt >= 2 and max_days >= 21) or (peer_ads_cnt >= 1 and max_days >= 30):
        inferred = "HOT_EXPLOSIVE"
    elif peer_ads_cnt >= 1 and (max_days >= 7 or long_lived_cnt >= 1):
        inferred = "RISING"

    return inferred if HEAT_PRIORITY[inferred] > HEAT_PRIORITY[cur] else cur


def sync_external_sku_heat_from_intel(reg: DynamicRegistry) -> dict[str, Any]:
    """Persistently sync `intel_creatives` peer demand back to `sku_catalog_margins.external_market_heat`
    for all unpinned SKUs (`is_manual_pinned = 0`)."""
    sku_rows = [dict(r) for r in reg.con.execute("SELECT * FROM sku_catalog_margins").fetchall()]
    peer_map = scan_intel_creatives_for_catalog_skus(reg.con, sku_rows)
    now = utc_now_iso()
    updated: list[dict[str, Any]] = []

    for s in sku_rows:
        code = str(s["sku_code"]).strip().upper()
        is_pinned = bool(s.get("is_manual_pinned"))
        if is_pinned:
            continue
        p = peer_map.get(code) or {}
        peer_cnt = int(p.get("external_peer_ads_cnt") or 0)
        long_cnt = int(p.get("long_lived_peer_ads_cnt") or 0)
        max_days = int(p.get("max_peer_running_days") or 0)
        if peer_cnt <= 0:
            continue

        cur_heat = str(s.get("external_market_heat") or "NORMAL").upper()
        target_heat = infer_dynamic_heat_from_peer_stats(
            "NORMAL",
            is_manual_pinned=False,
            peer_ads_cnt=peer_cnt,
            long_lived_cnt=long_cnt,
            max_days=max_days,
        )
        if target_heat != cur_heat or target_heat in ("HOT_EXPLOSIVE", "RISING"):
            reg.con.execute(
                "UPDATE sku_catalog_margins SET external_market_heat = ?, updated_at = ? WHERE sku_code = ? AND is_manual_pinned = 0",
                (target_heat, now, code),
            )
            updated.append(
                {
                    "sku_code": code,
                    "evergreen_mentions": peer_cnt,
                    "external_peer_ads_cnt": peer_cnt,
                    "max_peer_running_days": max_days,
                    "new_external_market_heat": target_heat,
                }
            )

    reg.con.commit()
    return {
        "ok": True,
        "updated_count": len(updated),
        "updated_skus": updated,
    }


def rank_skus_by_market_demand_and_margin(
    reg: DynamicRegistry,
    *,
    country_code: str = "US",
    days: int = 30,
    viewer_role: str = "ADMIN",
    sku_catalog_cache: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute composite recommendation score for every SKU combining internal demand (50%),
    real `intel_creatives` external peer heat (25%), and active-basis margin (25%)."""
    skus = sku_catalog_cache if sku_catalog_cache is not None else inspect_sku_catalog_anomalies(reg, country_code=country_code)
    start_pt, end_pt = pt_date_range(days)
    start_7d, _ = pt_date_range(7)

    # 1. Source 1: Internal real buying demand across ALL active sites
    ord_rows = reg.con.execute(
        """
        SELECT order_id, site_id, order_source, payment_status, items_json, settlement_date_pt, gross_paid_usd
        FROM unified_orders
        WHERE is_internal_test = 0
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) >= ?
        """,
        (start_pt,),
    ).fetchall()

    paid_qty: dict[str, int] = {}
    paid_qty_7d: dict[str, int] = {}
    repeat_mentions: dict[str, int] = {}
    checkout_cart_hits: dict[str, int] = {}
    order_ids_by_sku: dict[str, list[str]] = {}

    for r in ord_rows:
        try:
            items = json.loads(r["items_json"] or "[]")
        except ValueError:
            items = []
        sdate = str(r["settlement_date_pt"] or "")
        is_paid = r["payment_status"] == "PAID"
        is_repeat = str(r["order_source"] or "").upper() in ("STORE_REPEAT", "WHATSAPP_REPEAT")
        for it in items:
            code = str(it.get("sku") or "").strip().upper()
            if not code:
                continue
            qty = max(1, int(float(it.get("qty") or 1)))
            order_ids_by_sku.setdefault(code, []).append(r["order_id"])
            if is_paid:
                paid_qty[code] = paid_qty.get(code, 0) + qty
                if sdate >= start_7d:
                    paid_qty_7d[code] = paid_qty_7d.get(code, 0) + qty
                if is_repeat:
                    repeat_mentions[code] = repeat_mentions.get(code, 0) + 1
            else:
                checkout_cart_hits[code] = checkout_cart_hits.get(code, 0) + 1

    # 2. Source 2: Real-time scan of `intel_creatives WHERE archived = 0`
    peer_stats_by_sku = scan_intel_creatives_for_catalog_skus(reg.con, skus)
    now_iso = utc_now_iso()
    heat_dirty = False

    # Raw internal demand points per SKU
    raw_internal: dict[str, float] = {}
    for s in skus:
        code = s["sku_code"].upper()
        pts = paid_qty.get(code, 0) * 3.0 + repeat_mentions.get(code, 0) * 4.0 + checkout_cart_hits.get(code, 0) * 1.5
        raw_internal[code] = pts
    max_internal = max(raw_internal.values(), default=1.0) or 1.0

    max_unit_profit = max(
        (max(0.0, float(s["est_unit_net_profit_usd"])) for s in skus if s.get("has_retail_price", True)),
        default=100.0,
    ) or 100.0

    ranked: list[dict[str, Any]] = []
    for s in skus:
        code = s["sku_code"].upper()
        internal_raw = raw_internal.get(code, 0.0)
        internal_score = round(min(100.0, (internal_raw / max_internal) * 100.0), 1) if internal_raw > 0 else 10.0

        p_stat = peer_stats_by_sku.get(code) or {}
        ext_ad_cnt = int(p_stat.get("external_peer_ads_cnt") or 0)
        long_peer_cnt = int(p_stat.get("long_lived_peer_ads_cnt") or 0)
        max_peer_days = int(p_stat.get("max_peer_running_days") or 0)
        peer_samples = p_stat.get("sample_peer_pages") or []

        is_pinned = bool(s.get("is_manual_pinned"))
        stored_heat = str(s.get("external_market_heat") or "NORMAL").upper()
        heat_key = infer_dynamic_heat_from_peer_stats(
            stored_heat,
            is_manual_pinned=is_pinned,
            peer_ads_cnt=ext_ad_cnt,
            long_lived_cnt=long_peer_cnt,
            max_days=max_peer_days,
        )
        # Read-only ranking path: do NOT mutate `sku_catalog_margins` inside GET requests!
        # External heat persistence happens strictly inside explicit sync jobs (`sync_external_sku_heat_from_intel`).

        ext_base, heat_label_cn = HEAT_SCORE_MAP.get(heat_key, (50.0, "常规款"))
        peer_longevity_bonus = min(15.0, ext_ad_cnt * 2.5 + (6.0 if max_peer_days >= 30 else (3.0 if max_peer_days >= 14 else 0.0)))
        external_score = min(100.0, ext_base + (15.0 if is_pinned else peer_longevity_bonus))

        has_retail = bool(s.get("has_retail_price", True))
        has_cost = bool(s.get("has_cost_price", True))
        margin_pct = float(s.get("net_margin_pct") or 0.0)
        unit_profit = float(s.get("est_unit_net_profit_usd") or 0.0)
        if has_retail and has_cost:
            profit_abs_score = min(100.0, max(0.0, (unit_profit / max_unit_profit) * 100.0))
            margin_rate_score = min(100.0, max(0.0, (margin_pct / 0.65) * 100.0))
            margin_score = round(0.5 * profit_abs_score + 0.5 * margin_rate_score, 1)
        else:
            margin_score = 0.0

        composite = round(
            0.50 * internal_score + 0.25 * external_score + 0.25 * margin_score + (8.0 if is_pinned else 0.0),
            1,
        )

        p_qty = paid_qty.get(code, 0)
        p_qty_7d = paid_qty_7d.get(code, 0)
        chk_hits = checkout_cart_hits.get(code, 0)
        rep_cnt = repeat_mentions.get(code, 0)

        is_admin = str(viewer_role or "").upper() == "ADMIN"
        low_margin = bool(s.get("low_margin_warning"))
        if not has_retail:
            badge_cn = "待配前端售价"
        elif not has_cost:
            badge_cn = "待配拿货成本" if is_admin else "常规在售款"
        elif is_pinned:
            badge_cn = "主管当期必推置顶"
        elif low_margin and (p_qty >= 2 or chk_hits >= 2):
            badge_cn = "高需求引流款（毛利偏低需搭配主推）" if is_admin else "高需求引流款（建议搭配主推）"
        elif composite >= 72.0 and not low_margin:
            badge_cn = "核心高利热销推荐" if is_admin else "核心热销推荐"
        elif low_margin:
            badge_cn = "低毛利谨慎推" if is_admin else "备选常规款"
        else:
            badge_cn = "备选常规款"

        margin_desc = (
            f"按当前【{s['effective_basis_label']}】单盒净利 ${unit_profit:.2f}（净毛利率 {margin_pct*100:.1f}%）得 {margin_score} 分×25%。"
            if (has_retail and has_cost)
            else ("前端售价尚未导入/配置，净利项暂计 0 分。" if not has_retail else "拿货成本尚未导入/配置，净利项暂计 0 分。")
        )
        margin_raw_val = (
            f"净利 ${unit_profit:.2f} / 毛利率 {margin_pct*100:.1f}%"
            if (has_retail and has_cost)
            else ("待配售价" if not has_retail else "待配成本")
        )

        peer_raw_desc = (
            f"{heat_label_cn} (同行在投 {ext_ad_cnt} 条 · 最长 {max_peer_days} 天)"
            if ext_ad_cnt > 0
            else f"{heat_label_cn} (同行在投 0 条)"
        )

        is_admin = str(viewer_role or "").upper() == "ADMIN"
        summary_margin_part = margin_desc if is_admin else "结合站内实销买盘与外部同行热度综合排序。"
        trace = make_evidence_trace(
            summary_reason_cn=(
                f"{code} 综合选品分 {composite} 分：站内近{days}天实销 {p_qty} 盒（发起结账加购 {chk_hits} 次、复购 {rep_cnt} 次）得 {internal_score} 分×50%；"
                f"外部热度【{heat_label_cn}】（同行在投 {ext_ad_cnt} 条，最长存活 {max_peer_days} 天）得 {external_score:.0f} 分×25%；"
                f"{summary_margin_part}"
            ),
            formula_breakdown=[
                {"label": "站内全盘买盘热度 (50%)", "raw_value": f"实销{p_qty}盒 / 结账加购{chk_hits}次 / 复购{rep_cnt}次", "weight": 0.50, "contribution": round(0.50 * internal_score, 1)},
                {"label": "外部同行情报热度 (25%)", "raw_value": peer_raw_desc, "weight": 0.25, "contribution": round(0.25 * external_score, 1)},
                {"label": f"当前档位净毛利分 (25% · {s['effective_basis_label']})", "raw_value": margin_raw_val, "weight": 0.25, "contribution": round(0.25 * margin_score, 1)},
            ],
            cited_benchmarks=[
                {"label": "统计账期 (PT)", "value": f"{start_pt} ~ {end_pt}"},
                {"label": "关联订单样本", "value": ", ".join(order_ids_by_sku.get(code, [])[:6]) or "暂无近期订单"},
                {"label": "外部同行样本", "value": ", ".join(peer_samples) or "暂无同行直接命中样本"},
            ],
            viewer_role=viewer_role,
        )
        trace = scrub_evidence_for_role(trace, viewer_role)
        if not is_admin:
            _cogs_terms = ("净利", "毛利", "成本", "拿货", "cogs", "profit", "cost")
            trace["formula_breakdown"] = [
                fb
                for fb in (trace.get("formula_breakdown") or [])
                if not any(
                    term in f"{fb.get('label', '')} {fb.get('raw_value', '')}".lower()
                    for term in _cogs_terms
                )
            ]

        raw_warn_tag = str(s.get("pricing_warning_tag") or "")
        safe_warn_tag = raw_warn_tag if is_admin else ("" if "MARGIN" in raw_warn_tag.upper() or "COST" in raw_warn_tag.upper() else raw_warn_tag)
        full_name = s.get("product_full_name") or s.get("product_name_en") or s.get("product_name_cn") or code
        item_out = {
            "sku_code": code,
            "product_full_name": full_name,
            "product_name_en": s["product_name_en"],
            "product_name_cn": s.get("product_name_cn") or full_name,
            "spec_label": s["spec_label"],
            "retail_price_usd": float(s["retail_price_usd"]),
            "retail_price_cny": float(s.get("retail_price_cny") or 0.0),
            "has_retail_price": has_retail,
            "has_cost_price": has_cost,
            "pricing_status": s.get("pricing_status") or "READY",
            "is_promoted_focus": bool(s["is_promoted_focus"]),
            "is_manual_pinned": is_pinned,
            "external_market_heat": heat_key,
            "external_heat_label_cn": heat_label_cn,
            "external_peer_ads_cnt": ext_ad_cnt,
            "max_peer_running_days": max_peer_days,
            "external_competitor_mentions": ext_ad_cnt,
            "internal_paid_qty": p_qty,
            "internal_paid_qty_7d": p_qty_7d,
            "internal_checkout_cart_hits": chk_hits,
            "internal_repeat_mentions": rep_cnt,
            "internal_demand_score": internal_score,
            "external_heat_score": round(external_score, 1),
            "pricing_warning_tag": safe_warn_tag,
            "recommendation_badge_cn": badge_cn,
            "evidence_trace": trace,
        }
        if is_admin:
            item_out["composite_score"] = composite
            item_out["has_cost_price"] = has_cost
            item_out["margin_score"] = margin_score
            item_out["low_margin_warning"] = low_margin
            item_out["effective_basis_key"] = s["effective_basis_key"]
            item_out["effective_basis_label"] = s["effective_basis_label"]
            item_out["effective_cost_usd"] = s["effective_cost_usd"]
            item_out["effective_cost_cny"] = s["effective_cost_cny"]
            item_out["est_unit_net_profit_usd"] = unit_profit if (has_retail and has_cost) else None
            item_out["est_unit_net_profit_cny"] = s.get("est_unit_net_profit_cny") if (has_retail and has_cost) else None
            item_out["net_margin_pct"] = margin_pct
        else:
            item_out.pop("has_cost_price", None)
        item_out["_internal_low_margin"] = low_margin
        item_out["_internal_composite_score"] = composite
        ranked.append(item_out)

    ranked.sort(
        key=lambda x: (
            -int(x["is_manual_pinned"]),
            -int(x["has_retail_price"]),
            -int(x["is_promoted_focus"]),
            -x["_internal_composite_score"],
        )
    )
    recommended_top = [
        x for x in ranked if x["is_promoted_focus"] and x["has_retail_price"] and not x.get("_internal_low_margin")
    ][:6]
    if len(recommended_top) < 4:
        recommended_top = [x for x in ranked if x["is_promoted_focus"] and x["has_retail_price"]][:6]
    if not recommended_top:
        recommended_top = [x for x in ranked if x["is_promoted_focus"]][:6]

    for x in ranked:
        x.pop("_internal_low_margin", None)
        x.pop("_internal_composite_score", None)

    is_admin_viewer = str(viewer_role or "").upper() == "ADMIN"
    res_out: dict[str, Any] = {
        "country_code": country_code,
        "window_pt": f"{start_pt} ~ {end_pt}",
        "recommended_top_skus": recommended_top,
        "all_skus": ranked,
    }
    if is_admin_viewer:
        res_out["active_cogs_basis_key"] = str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")
    return res_out
