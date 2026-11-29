"""P3-1 Cross-SKU Door-Opener Conversion Matrix (`app/engines/door_opener_matrix.py`).

Bridges front-end compliant door-opener creatives (`NAD100 / GHK50 / LIPOC`, unlabeled 10-vial kits,
and COA/cold-chain trust creatives) to actual paid first-order high-ticket flagship SKUs
(`TR*`, `RT*`, `KLOW*`, `TSM*`).

Key invariants:
- Strictly parses `unified_orders.items_json` for `is_internal_test = 0 AND payment_status = 'PAID'
  AND COALESCE(order_source, 'STORE_1ST') = 'STORE_1ST'` (first-order only, zero repeats).
- `upsell_multiple = avg_aov_usd / archetype_door_anchor_price_usd` (confirmed A3 formula).
- Strict RBAC isolation: `ADMIN` sees true post-fee `total_acct_profit_usd`, `avg_order_profit_usd`,
  `total_cash_profit_usd`, and `cash_poas_ratio`; `BUYER` sees only desensitized AOV, flagship SKU
  penetration, free-shipping hit rate, upsell multiple, and top sold SKUs (zero COGS/POAS/profit).
"""
from __future__ import annotations

import json
import re
from typing import Any

from ..config.dynamic_registry import DynamicRegistry
from .knowledge_calibrator import normalize_creative_tags

ARCHETYPE_META: dict[str, dict[str, str]] = {
    "DOOR_SPECIFIC_COMPLIANT": {
        "code": "DOOR_SPECIFIC_COMPLIANT",
        "label_cn": "具象合规引流品门面",
        "short_cn": "合规门面瓶 (NAD/GHK/LIPOC)",
        "desc_cn": "以 NAD100 / GHK50 / LIPOC / BPC10 等合规具象单品或产品页引流过审，后端转化主力整盒",
    },
    "DOOR_UNLABELED_KIT": {
        "code": "DOOR_UNLABELED_KIT",
        "label_cn": "无药名彩盖 10 支盒 / 冻干阵列暗号门面",
        "short_cn": "无标彩盖 10 支盒阵列",
        "desc_cn": "以无药名彩盖西林瓶 10 支装整盒矩阵、价格优势与热销目录暗号招揽批发/复购老手",
    },
    "DOOR_COA_TRUST": {
        "code": "DOOR_COA_TRUST",
        "label_cn": "批次检测报告与冷链履约直购门面",
        "short_cn": "COA 检测报告与冷链背书",
        "desc_cn": "主打第三方 HPLC >=99% 批次纯度检验报告、冷链直发与源头履约实力建立高客单信任",
    },
}

COMPLIANT_DOOR_SKU_RE = re.compile(
    r"\b(NAD\d*|NJ\d+|GHK\d*|CU\d+|LIPO[- ]?C?|LC\d+|BPC[- ]?\d*|TB[- ]?\d+|KPV\d*|GLOW\d*|SNAP\d*|WA\d+|MOTS[- ]?C)\b",
    re.I,
)
COMPLIANT_DOOR_CANON_KEYS = ("NAD100", "GHK50", "LIPOC", "BPC10")
FLAGSHIP_SKU_RE = re.compile(r"^(TR\d+|RT\d+|KLOW\d*|TSM\d+|SM\d+)$", re.I)

FREE_SHIPPING_THRESHOLD_USD: dict[str, float] = {
    "US": 360.0,
    "PR": 285.0,
}


def is_flagship_sku(sku_code: str | None) -> bool:
    s = str(sku_code or "").strip().upper()
    if not s:
        return False
    return bool(FLAGSHIP_SKU_RE.match(s))


def classify_door_opener_archetype(creative_row: dict[str, Any]) -> tuple[str, list[str]]:
    """Classify a `creatives_vault` row into one of the 3 door-opener archetypes.

    Returns `(archetype_code, matched_door_skus)`.
    """
    primary = str(creative_row.get("primary_text") or "")
    headline = str(creative_row.get("headline_text") or "")
    remark = str(creative_row.get("store_remark") or "")
    landing_val = str(creative_row.get("landing_value") or "")
    l1_line = str(creative_row.get("l1_product_line") or "")
    l2b_disp = str(creative_row.get("l2b_product_display") or "")
    audit_raw = str(creative_row.get("ai_audit_json") or "")

    hk_norm, _, sp_norm = normalize_creative_tags(
        creative_row.get("hook_tag"),
        creative_row.get("format_tag"),
        creative_row.get("selling_point_tag"),
    )

    text_blob = f"{primary} {headline} {remark} {landing_val} {l1_line} {l2b_disp}"
    matched_door_skus = sorted({m.group(1).upper().replace(" ", "").replace("-", "") for m in COMPLIANT_DOOR_SKU_RE.finditer(text_blob)})
    low_blob = text_blob.lower()

    # 1. Explicit compliant door-opener SKU mentioned in copy, remark, landing slug, or visual audit
    if matched_door_skus or any(k in low_blob for k in ("nad+", "ghk-cu", "lipo-c", "bpc-157", "copper peptide", "bacteriostatic")):
        return "DOOR_SPECIFIC_COMPLIANT", matched_door_skus

    # Check ai_audit_json detected_features / visual_anchor for explicit compliant door mentions
    if audit_raw:
        aud_hits = sorted({m.group(1).upper().replace(" ", "").replace("-", "") for m in COMPLIANT_DOOR_SKU_RE.finditer(audit_raw)})
        if aud_hits:
            return "DOOR_SPECIFIC_COMPLIANT", aud_hits

    # 2. COA / Lab report / Cold-chain fulfillment trust door-opener
    coa_signals = (
        hk_norm in ("COA检验报告", "发货速度")
        or sp_norm in ("COA检验报告", "纯度", "发货速度")
        and hk_norm not in ("价格优势",)
        or any(
            tok in low_blob
            for tok in ("coa", "hplc", "janoshik", "purity", "lab report", "检测报告", "冷链", "cold chain", "batch test", "third-party")
        )
    )
    if coa_signals:
        return "DOOR_COA_TRUST", []

    # 3. Default / unlabeled colored-cap 10-vial kits & price/catalog door-opener
    return "DOOR_UNLABELED_KIT", []


def _compute_door_anchor_price(
    sku_prices: dict[str, float],
    archetype_code: str,
    matched_door_skus: list[str] | None = None,
) -> float:
    """Compute reference door-opener entry price (USD) for `upsell_multiple = avg_aov / door_anchor_price`."""
    if archetype_code == "DOOR_SPECIFIC_COMPLIANT" and matched_door_skus:
        found = [sku_prices[k] for k in matched_door_skus if k in sku_prices and sku_prices[k] > 0]
        if found:
            return round(sum(found) / len(found), 2)
    # Standard entry-tier compliant door SKU basket average (NAD100 / GHK50 / LIPOC / BPC10)
    canon_prices = [sku_prices[k] for k in COMPLIANT_DOOR_CANON_KEYS if k in sku_prices and sku_prices[k] > 0]
    if canon_prices:
        return round(sum(canon_prices) / len(canon_prices), 2)
    return 42.0


def build_door_opener_matrix(
    reg: DynamicRegistry,
    *,
    site_ids: list[str] | None = None,
    viewer_role: str = "ADMIN",
) -> dict[str, Any]:
    """Build cross-SKU Door-Opener Conversion Matrix across creatives and archetypes.

    Strictly limits orders to `order_source = 'STORE_1ST' AND payment_status = 'PAID' AND is_internal_test = 0`.
    """
    con = reg.con
    is_admin = str(viewer_role or "").strip().upper() == "ADMIN"

    if site_ids is not None and not site_ids:
        return {
            "viewer_role": "ADMIN" if is_admin else "BUYER",
            "total_first_orders": 0,
            "attributed_first_orders": 0,
            "unattributed_first_orders": 0,
            "by_archetype": [],
            "by_creative": [],
            "best_archetype_code": None,
            "summary_cn": "暂无有效站点实付首单数据。",
        }

    # Load retail prices from sku_catalog_margins for anchor price reference
    sku_prices: dict[str, float] = {}
    for sr in con.execute("SELECT sku_code, retail_price_usd FROM sku_catalog_margins WHERE retail_price_usd > 0").fetchall():
        sku_prices[str(sr["sku_code"]).strip().upper()] = float(sr["retail_price_usd"])

    # Load creatives in scope
    cv_where = "WHERE COALESCE(lifecycle_state, '') != 'LEGACY_ARCHIVED'"
    cv_params: list[Any] = []
    if site_ids is not None:
        cv_where += f" AND site_id IN ({','.join('?' * len(site_ids))})"
        cv_params.extend(site_ids)

    creatives_map: dict[str, dict[str, Any]] = {}
    for r in con.execute(
        f"""
        SELECT global_cr_id, site_id, store_cr_code, target_country, hook_tag, format_tag,
               selling_point_tag, primary_text, headline_text, landing_value, store_remark,
               l1_product_line, l2b_product_display, ai_audit_json
        FROM creatives_vault
        {cv_where}
        """,
        cv_params,
    ).fetchall():
        d = dict(r)
        arch, door_skus = classify_door_opener_archetype(d)
        d["_archetype"] = arch
        d["_door_skus"] = door_skus
        creatives_map[str(d["global_cr_id"])] = d

    # Load attributed spend per creative (for book ROAS / cash POAS)
    sp_where = "WHERE v.global_cr_id IS NOT NULL"
    sp_params: list[Any] = []
    if site_ids is not None:
        sp_where += f" AND v.site_id IN ({','.join('?' * len(site_ids))})"
        sp_params.extend(site_ids)
    spend_by_cr: dict[str, float] = {}
    real_outlay_by_cr: dict[str, float] = {}
    for sr in con.execute(
        f"""
        SELECT v.global_cr_id,
               COALESCE(SUM(v.spend_usd), 0) AS sp,
               COALESCE(SUM(v.spend_usd * (1.0 + COALESCE(a.topup_fee_rate, 0.05))), 0) AS outlay
        FROM v_ad_canonical_latest v
        LEFT JOIN ad_accounts_ledger a ON a.ad_account_id = v.ad_account_id
        {sp_where}
        GROUP BY v.global_cr_id
        """,
        sp_params,
    ).fetchall():
        cid = str(sr["global_cr_id"])
        spend_by_cr[cid] = round(float(sr["sp"] or 0.0), 2)
        real_outlay_by_cr[cid] = round(float(sr["outlay"] or 0.0), 2)

    # Load paid FIRST orders only (`STORE_1ST`)
    ord_where = (
        "WHERE is_internal_test = 0 "
        "AND payment_status = 'PAID' "
        "AND COALESCE(order_source, 'STORE_1ST') = 'STORE_1ST'"
    )
    ord_params: list[Any] = []
    if site_ids is not None:
        ord_where += f" AND site_id IN ({','.join('?' * len(site_ids))})"
        ord_params.extend(site_ids)

    orders = con.execute(
        f"""
        SELECT order_id, site_id, attributed_cr_id, country_code, gross_paid_usd,
               acct_net_profit_usd, cash_net_profit_usd, items_json
        FROM unified_orders
        {ord_where}
        """,
        ord_params,
    ).fetchall()

    def _new_bucket() -> dict[str, Any]:
        return {
            "paid_orders_cnt": 0,
            "gross_revenue_usd": 0.0,
            "flagship_orders_cnt": 0,
            "free_shipping_hit_cnt": 0,
            "acct_profit_usd": 0.0,
            "cash_profit_usd": 0.0,
            "sku_stats": {},
            "creative_ids": set(),
            "door_skus_union": set(),
        }

    arch_buckets: dict[str, dict[str, Any]] = {k: _new_bucket() for k in ARCHETYPE_META}
    cr_buckets: dict[str, dict[str, Any]] = {}
    total_first_orders = 0
    attributed_first_orders = 0
    unattributed_first_orders = 0
    unattributed_rev = 0.0

    for o in orders:
        total_first_orders += 1
        cid = str(o["attributed_cr_id"] or "").strip()
        gross = float(o["gross_paid_usd"] or 0.0)
        acct_p = float(o["acct_net_profit_usd"] or 0.0)
        cash_p = float(o["cash_net_profit_usd"] or 0.0)
        cc = str(o["country_code"] or "US").strip().upper()
        fs_thresh = FREE_SHIPPING_THRESHOLD_USD.get(cc, 360.0)
        hit_free_ship = gross >= fs_thresh

        try:
            items = json.loads(o["items_json"] or "[]")
            if not isinstance(items, list):
                items = []
        except ValueError:
            items = []

        order_has_flagship = False
        parsed_items: list[tuple[str, int, float, bool]] = []
        for it in items:
            if not isinstance(it, dict):
                continue
            sc = str(it.get("sku") or "").strip().upper()
            if not sc:
                continue
            try:
                qty = max(1, int(float(str(it.get("qty") or 1).replace(",", "").strip())))
            except (TypeError, ValueError):
                qty = 1
            try:
                price = float(re.sub(r"[^0-9.\-]", "", str(it.get("price") or 0.0)) or 0.0)
            except (TypeError, ValueError):
                price = 0.0
            is_fl = is_flagship_sku(sc)
            if is_fl:
                order_has_flagship = True
            parsed_items.append((sc, qty, round(price * qty, 2), is_fl))

        if not cid or cid not in creatives_map:
            unattributed_first_orders += 1
            unattributed_rev += gross
            continue

        attributed_first_orders += 1
        cv = creatives_map[cid]
        arch = cv["_archetype"]
        door_skus = cv["_door_skus"]

        for b in (arch_buckets[arch], cr_buckets.setdefault(cid, _new_bucket())):
            b["paid_orders_cnt"] += 1
            b["gross_revenue_usd"] += gross
            if order_has_flagship:
                b["flagship_orders_cnt"] += 1
            if hit_free_ship:
                b["free_shipping_hit_cnt"] += 1
            b["acct_profit_usd"] += acct_p
            b["cash_profit_usd"] += cash_p
            b["creative_ids"].add(cid)
            b["door_skus_union"].update(door_skus)
            for sc, qty, line_rev, is_fl in parsed_items:
                st = b["sku_stats"].setdefault(sc, {"sku": sc, "qty": 0, "revenue_usd": 0.0, "is_flagship": is_fl})
                st["qty"] += qty
                st["revenue_usd"] = round(st["revenue_usd"] + line_rev, 2)

    def _finalize_row(
        *,
        bucket: dict[str, Any],
        archetype_code: str,
        spend_usd: float,
        real_outlay_usd: float,
        door_skus: list[str],
    ) -> dict[str, Any]:
        n = int(bucket["paid_orders_cnt"])
        rev = round(bucket["gross_revenue_usd"], 2)
        aov = round(rev / n, 2) if n > 0 else 0.0
        fl_pct = round(bucket["flagship_orders_cnt"] * 100.0 / n, 1) if n > 0 else 0.0
        fs_pct = round(bucket["free_shipping_hit_cnt"] * 100.0 / n, 1) if n > 0 else 0.0
        anchor_px = _compute_door_anchor_price(sku_prices, archetype_code, door_skus)
        upsell_mult = round(aov / anchor_px, 2) if (n > 0 and anchor_px > 0) else 0.0
        book_roas = round(rev / spend_usd, 2) if (spend_usd > 0 and rev > 0) else None
        top_skus = sorted(
            bucket["sku_stats"].values(),
            key=lambda x: (-int(x["is_flagship"]), -float(x["revenue_usd"]), -int(x["qty"])),
        )[:5]

        row: dict[str, Any] = {
            "archetype_code": archetype_code,
            "archetype_label_cn": ARCHETYPE_META[archetype_code]["label_cn"],
            "archetype_short_cn": ARCHETYPE_META[archetype_code]["short_cn"],
            "paid_orders_cnt": n,
            "gross_revenue_usd": rev,
            "avg_aov_usd": aov,
            "flagship_orders_cnt": int(bucket["flagship_orders_cnt"]),
            "flagship_sku_penetration_pct": fl_pct,
            "free_shipping_hit_cnt": int(bucket["free_shipping_hit_cnt"]),
            "free_shipping_hit_rate_pct": fs_pct,
            "door_anchor_price_usd": anchor_px,
            "upsell_multiple": upsell_mult,
            "spend_usd": round(spend_usd, 2),
            "book_roas": book_roas,
            "top_sold_skus": top_skus,
        }
        if is_admin:
            acct_p = round(bucket["acct_profit_usd"], 2)
            cash_p = round(bucket["cash_profit_usd"], 2)
            row["total_acct_profit_usd"] = acct_p
            row["avg_order_profit_usd"] = round(acct_p / n, 2) if n > 0 else 0.0
            row["total_cash_profit_usd"] = cash_p
            row["cash_poas_ratio"] = round(cash_p / real_outlay_usd, 2) if (real_outlay_usd > 0 and n > 0) else None
        return row

    # Build archetype rollup (include total creatives count in each archetype even if 0 orders)
    arch_creatives_cnt: dict[str, int] = {k: 0 for k in ARCHETYPE_META}
    arch_spend: dict[str, float] = {k: 0.0 for k in ARCHETYPE_META}
    arch_outlay: dict[str, float] = {k: 0.0 for k in ARCHETYPE_META}
    for cid, cv in creatives_map.items():
        ac = cv["_archetype"]
        arch_creatives_cnt[ac] += 1
        arch_spend[ac] += spend_by_cr.get(cid, 0.0)
        arch_outlay[ac] += real_outlay_by_cr.get(cid, 0.0)

    by_archetype: list[dict[str, Any]] = []
    for ac in ARCHETYPE_META:
        b = arch_buckets[ac]
        row = _finalize_row(
            bucket=b,
            archetype_code=ac,
            spend_usd=arch_spend[ac],
            real_outlay_usd=arch_outlay[ac],
            door_skus=sorted(b["door_skus_union"]),
        )
        row["creatives_cnt"] = arch_creatives_cnt[ac]
        row["winning_creatives_cnt"] = len(b["creative_ids"])
        row["desc_cn"] = ARCHETYPE_META[ac]["desc_cn"]
        by_archetype.append(row)

    if is_admin:
        by_archetype.sort(
            key=lambda x: (
                -int(x["paid_orders_cnt"] > 0),
                -(float(x["cash_poas_ratio"]) if x.get("cash_poas_ratio") is not None else -999.0),
                -float(x.get("total_acct_profit_usd") or 0.0),
                -int(x["paid_orders_cnt"]),
            )
        )
    else:
        by_archetype.sort(
            key=lambda x: (
                -int(x["paid_orders_cnt"] > 0),
                -float(x["avg_aov_usd"]),
                -float(x["flagship_sku_penetration_pct"]),
                -int(x["paid_orders_cnt"]),
            )
        )

    by_creative: list[dict[str, Any]] = []
    for cid, b in cr_buckets.items():
        cv = creatives_map[cid]
        row = _finalize_row(
            bucket=b,
            archetype_code=cv["_archetype"],
            spend_usd=spend_by_cr.get(cid, 0.0),
            real_outlay_usd=real_outlay_by_cr.get(cid, 0.0),
            door_skus=cv["_door_skus"],
        )
        row["global_cr_id"] = cid
        row["site_id"] = cv["site_id"]
        row["store_cr_code"] = cv.get("store_cr_code") or ""
        row["target_country"] = cv.get("target_country") or "US"
        row["door_skus"] = cv["_door_skus"]
        by_creative.append(row)

    by_creative.sort(key=lambda x: (-int(x["paid_orders_cnt"]), -float(x["gross_revenue_usd"]), x["global_cr_id"]))

    best_arch = next((a for a in by_archetype if a["paid_orders_cnt"] > 0), None)
    if best_arch:
        if is_admin:
            poas_txt = f"、现金 POAS {best_arch['cash_poas_ratio']:.2f}x" if best_arch.get("cash_poas_ratio") is not None else ""
            summary_cn = (
                f"实盘最优门面流派为「{best_arch['archetype_short_cn']}」：首单 {best_arch['paid_orders_cnt']} 笔、"
                f"均单 ${best_arch['avg_aov_usd']:.2f}（升单 {best_arch['upsell_multiple']:.1f}x）、"
                f"主力品渗透率 {best_arch['flagship_sku_penetration_pct']:.0f}%、"
                f"扣费后净毛利 ${best_arch.get('total_acct_profit_usd', 0.0):.2f}{poas_txt}。"
            )
        else:
            summary_cn = (
                f"实盘最优门面流派为「{best_arch['archetype_short_cn']}」：首单 {best_arch['paid_orders_cnt']} 笔、"
                f"平均实收客单 ${best_arch['avg_aov_usd']:.2f}（升单 {best_arch['upsell_multiple']:.1f}x）、"
                f"王牌主力大盒连带率 {best_arch['flagship_sku_penetration_pct']:.0f}%、"
                f"免邮大单达标率 {best_arch['free_shipping_hit_rate_pct']:.0f}%。"
            )
    else:
        summary_cn = (
            f"当前实付首单共 {total_first_orders} 笔（其中 {unattributed_first_orders} 笔暂未关联到具体素材追踪码），"
            "待广告级追踪码回流后自动生成各门面流派升单对比。"
        )

    return {
        "viewer_role": "ADMIN" if is_admin else "BUYER",
        "total_first_orders": total_first_orders,
        "attributed_first_orders": attributed_first_orders,
        "unattributed_first_orders": unattributed_first_orders,
        "unattributed_revenue_usd": round(unattributed_rev, 2),
        "by_archetype": by_archetype,
        "by_creative": by_creative,
        "best_archetype_code": best_arch["archetype_code"] if best_arch else None,
        "summary_cn": summary_cn,
    }


def format_door_opener_ai_summary(matrix: dict[str, Any], *, viewer_role: str = "BUYER") -> str:
    """Compact plain-Chinese summary for injection into `bayes_creative_recommender` & `review_hub`."""
    if not matrix:
        return ""
    is_admin = str(viewer_role or "").strip().upper() == "ADMIN"
    lines = [f"【门面品 → 主力品跨 SKU 实盘转化矩阵（仅首单实付）】{matrix.get('summary_cn') or ''}"]
    for a in matrix.get("by_archetype") or []:
        if int(a.get("paid_orders_cnt") or 0) <= 0:
            continue
        top_s = ", ".join(f"{x['sku']}×{x['qty']}" for x in (a.get("top_sold_skus") or [])[:3]) or "-"
        extra = ""
        if is_admin and a.get("total_acct_profit_usd") is not None:
            poas_s = f" | 现金POAS {a['cash_poas_ratio']:.2f}x" if a.get("cash_poas_ratio") is not None else ""
            extra = f" | 扣费后净毛利 ${a['total_acct_profit_usd']:.2f}{poas_s}"
        lines.append(
            f"- {a['archetype_short_cn']}：首单 {a['paid_orders_cnt']} 笔 | 均单 ${a['avg_aov_usd']:.2f} "
            f"(升单 {a['upsell_multiple']:.1f}x) | 主力大盒渗透 {a['flagship_sku_penetration_pct']:.0f}% | "
            f"免邮大单 {a['free_shipping_hit_rate_pct']:.0f}% | 主销 {top_s}{extra}"
        )
    if len(lines) == 1:
        return lines[0]
    return "\n".join(lines)
