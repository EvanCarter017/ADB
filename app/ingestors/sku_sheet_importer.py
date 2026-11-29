"""Flexible SKU Cost & Retail Sheet Importer, Multi-Currency Normalizer & 5-Snapshot Rollback (`app/ingestors/sku_sheet_importer.py`).
Implements V3.1 Module 10 (Upgraded for Decoupled Cost/Retail Sheets, Unified SKU Short Code + Full Name, and CNY/USD Dual Currency):
- Supports 3 real-world sheet types seamlessly:
  1. `COST_ONLY` (Factory wholesale cost sheet, e.g. `简称 + 产品名称 + 单价(元/盒) + 50盒 + 100盒`, without retail prices;
     existing SKUs keep retail prices, new SKUs are marked `retail_price_usd = 0` -> `待配售价`, never fake `$99`).
  2. `RETAIL_ONLY` (Store / ops retail price sheet, e.g. `简称 + 前端售价($ or ¥)`, updating retail prices by SKU code without touching factory costs).
  3. `BOTH` (Combined sheet containing both wholesale cost tiers and retail selling prices).
- Unifies naming into `SKU 简称` (`sku_code`) + `产品全称` (`product_full_name`) + auto-extracted `规格` (`spec_label`).
- Auto-detects `CNY (¥/元)` vs `USD ($/美金)` per column/cell and normalizes into canonical storage via `fx_usd_cny`.
"""
from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.margin_and_breakeven import (
    format_cost_key_label,
    get_available_cost_basis_keys,
    inspect_sku_catalog_anomalies,
    parse_cost_tiers,
)
from ..utils.table_reader import TableParseError, norm_header, parse_float, read_any_table

SKU_CODE_ALIASES: list[str] = [
    "简称",
    "sku简称",
    "产品简称",
    "商品简称",
    "sku",
    "sku code",
    "variant sku",
    "sku代号",
    "商品代号",
    "产品代号",
    "代号",
    "编码",
    "货号",
    "型号",
    "code",
]

FULL_NAME_ALIASES: list[str] = [
    "产品全称",
    "产品名称",
    "商品全称",
    "商品名称",
    "品名",
    "名称",
    "product full name",
    "product name",
    "full name",
    "item name",
    "title",
    "name",
    "product name en",
    "english name",
    "商品英文名",
    "英文名",
    "product name cn",
    "chinese name",
    "商品中文名",
    "中文名",
]

LEGACY_NAME_ALIASES: set[str] = {
    "product name en",
    "english name",
    "商品英文名",
    "英文名",
    "name en",
    "product name cn",
    "chinese name",
    "商品中文名",
    "中文名",
}

SPEC_ALIASES: list[str] = [
    "规格",
    "规格说明",
    "包装规格",
    "含量规格",
    "含量",
    "spec",
    "spec label",
    "specification",
    "pack size",
]

RETAIL_PRICE_ALIASES: list[str] = [
    "前端售价",
    "零售价",
    "售价",
    "销售价",
    "官网价",
    "官网售价",
    "独立站售价",
    "美金售价",
    "前端美金售价",
    "retail price",
    "retail price usd",
    "regular price",
    "sale price",
    "variant price",
    "selling price",
    "retail",
    "price usd",
]

GENERIC_PRICE_ALIASES: list[str] = ["价格", "price", "标价"]

NON_COST_HEADER_RE = re.compile(
    r"(序号|编号|cas|纯度|purity|备注|remark|note|说明|分类|category|状态|status|库存|stock|起订|moq|图片|image|url|链接|条码|重量)",
    re.IGNORECASE,
)
BOX_TIER_RE = re.compile(r"(\d+)\s*(?:盒|box|boxes|kit|kits|套)", re.IGNORECASE)
CUSTOM_TIER_RE = re.compile(r"(协议|特批|定制|大客户|vip|custom|special)", re.IGNORECASE)
SINGLE_BOX_COST_RE = re.compile(
    r"(单价|散拿|样品|一盒|单盒|拿货|批发|成本|出厂|进货|进价|报价|unit\s*cost|unit\s*price|wholesale|cost)",
    re.IGNORECASE,
)

USD_HEADER_RE = re.compile(r"(?:\busd\b|\$|美金|美元|刀)", re.IGNORECASE)
CNY_HEADER_RE = re.compile(r"(?:\bcny\b|\brmb\b|[¥￥]|人民币|[(（]\s*元|元\s*[/／)）]|单价\s*元|^元$)", re.IGNORECASE)

SPEC_EXTRACT_RE = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:mg|mcg|ug|iu|ml|g)"
    r"(?:\s*[+/]\s*\d+(?:\.\d+)?\s*(?:mg|mcg|ug|iu|ml|g))?"
    r"(?:\s*[*×xX]\s*\d+\s*(?:vials?|支|瓶|kits?|盒|caps?|tabs?))?)",
    re.IGNORECASE,
)


def extract_spec_from_name(full_name: str) -> str:
    """Extract dosage & pack specification (e.g. `20mg*10vials`, `10mg*10支`, `50mg`) from product full name."""
    s = str(full_name or "").strip()
    if not s:
        return ""
    m = SPEC_EXTRACT_RE.search(s)
    if not m:
        return ""
    raw = re.sub(r"\s+", "", m.group(1))
    raw = raw.replace("×", "*")
    return raw


def detect_column_currency(header: str, rows: list[dict[str, Any]], default_currency: str = "CNY") -> tuple[str, bool]:
    """Detect `CNY` vs `USD` from raw column header or sample cell prefixes (`$` vs `¥/元`)."""
    h = str(header or "").strip()
    if USD_HEADER_RE.search(h) and not CNY_HEADER_RE.search(h):
        return "USD", True
    if CNY_HEADER_RE.search(h) and not USD_HEADER_RE.search(h):
        return "CNY", True

    usd_hits = 0
    cny_hits = 0
    for r in rows[:30]:
        v = str(r.get(header) or "").strip()
        if not v:
            continue
        if "$" in v or re.search(r"\busd\b", v, re.I):
            usd_hits += 1
        elif "¥" in v or "￥" in v or "元" in v or re.search(r"\b(?:cny|rmb)\b", v, re.I):
            cny_hits += 1
    if usd_hits > cny_hits and usd_hits > 0:
        return "USD", True
    if cny_hits > usd_hits and cny_hits > 0:
        return "CNY", True
    return default_currency.upper(), False


def _cell_currency_hint(val: Any) -> str | None:
    if val is None or isinstance(val, (int, float)):
        return None
    s = str(val).strip()
    if "$" in s or re.search(r"\busd\b", s, re.I):
        return "USD"
    if "¥" in s or "￥" in s or re.search(r"\b(?:cny|rmb)\b", s, re.I):
        return "CNY"
    return None


def _column_has_positive_number(header: str, rows: list[dict[str, Any]]) -> bool:
    for r in rows[:40]:
        if parse_float(r.get(header), default=-1.0) > 0:
            return True
    return False


def _canonical_tier_key(header: str) -> str:
    """Map factory wholesale column headers cleanly to canonical cost basis keys."""
    h = str(header or "").strip()
    m = BOX_TIER_RE.search(h)
    if m:
        return f"cost_{int(m.group(1))}box_cny"
    if CUSTOM_TIER_RE.search(h):
        return "cost_custom_cny"
    if SINGLE_BOX_COST_RE.search(h):
        return "cost_1box_cny"
    slug = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "_", h).strip("_")
    return f"cost_{slug}_cny" if slug else "cost_1box_cny"


def _match_header(aliases: list[str], normed: dict[str, str], used: set[str], exact_first: bool = True) -> str | None:
    for alias in aliases:
        if alias in normed and normed[alias] not in used:
            return normed[alias]
    if not exact_first:
        return None
    for alias in aliases:
        hit = next(
            (
                orig
                for nh, orig in normed.items()
                if orig not in used and (nh == alias or nh.startswith(alias + " ") or (len(alias) >= 2 and alias in nh))
            ),
            None,
        )
        if hit:
            return hit
    return None


def parse_sku_sheet_preview(
    raw_bytes: bytes,
    filename: str = "sku_prices.xlsx",
    current_fx_usd_cny: float = 6.67,
) -> dict[str, Any]:
    """Parse uploaded `.xlsx` / `.csv` cost or retail sheet and return smart column/currency/scope mapping."""
    headers, rows, enc = read_any_table(raw_bytes, filename)
    if not rows:
        raise TableParseError("上传的表格没有有效数据行")

    normed = {norm_header(h): h for h in headers}
    base_map: dict[str, str] = {}
    used_headers: set[str] = set()

    # 1. SKU Short Code (`SKU 简称`)
    sku_hit = _match_header(SKU_CODE_ALIASES, normed, used_headers)
    if sku_hit:
        base_map["sku_code"] = sku_hit
        used_headers.add(sku_hit)

    # 2. Product Full Name (`产品全称`) + consume any secondary legacy EN/CN name columns so they aren't treated as cost columns
    name_hit = _match_header(FULL_NAME_ALIASES, normed, used_headers)
    if name_hit:
        base_map["product_full_name"] = name_hit
        used_headers.add(name_hit)
    for nh, orig in normed.items():
        if nh in LEGACY_NAME_ALIASES:
            used_headers.add(orig)
            if "英文" in nh or "en" in nh.split():
                base_map.setdefault("product_name_en", orig)
            if "中文" in nh or "cn" in nh.split():
                base_map.setdefault("product_name_cn", orig)

    # 3. Specification (`规格`, optional — auto-extracted from `产品全称` if absent)
    spec_hit = _match_header(SPEC_ALIASES, normed, used_headers)
    if spec_hit:
        base_map["spec_label"] = spec_hit
        used_headers.add(spec_hit)

    # 4. Retail Selling Price (`前端售价`, optional — often in a separate sheet!)
    retail_hit = _match_header(RETAIL_PRICE_ALIASES, normed, used_headers)
    if retail_hit and _column_has_positive_number(retail_hit, rows):
        base_map["retail_price"] = retail_hit
        base_map["retail_price_usd"] = retail_hit  # Backward-compatible alias key
        used_headers.add(retail_hit)

    # 5. Wholesale Cost Tier Columns (`1盒 / 20盒 / 50盒 / 100盒 / 协议价`)
    cost_tier_columns: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for h in headers:
        if h in used_headers or NON_COST_HEADER_RE.search(h):
            continue
        if BOX_TIER_RE.search(h) or CUSTOM_TIER_RE.search(h) or SINGLE_BOX_COST_RE.search(h):
            if not _column_has_positive_number(h, rows):
                continue
            ck = _canonical_tier_key(h)
            if ck in seen_keys:
                ck = f"cost_custom_{len(seen_keys)+1}_cny"
            seen_keys.add(ck)
            col_curr, col_auto = detect_column_currency(h, rows, default_currency="CNY")
            cost_tier_columns.append(
                {
                    "source_column": h,
                    "tier_key": ck,
                    "tier_label": format_cost_key_label(ck),
                    "currency": col_curr,
                    "currency_auto_detected": col_auto,
                }
            )
            used_headers.add(h)

    # 6. Fallback for minimal 2/3-column retail price sheet (`简称 + 价格/Price`)
    if "retail_price" not in base_map and not cost_tier_columns:
        gen_price = _match_header(GENERIC_PRICE_ALIASES, normed, used_headers)
        if gen_price and _column_has_positive_number(gen_price, rows):
            base_map["retail_price"] = gen_price
            base_map["retail_price_usd"] = gen_price
            used_headers.add(gen_price)

    if "sku_code" not in base_map and headers:
        base_map["sku_code"] = headers[0]

    # 7. Auto-infer sheet import scope & currencies
    has_retail_col = bool(base_map.get("retail_price"))
    has_cost_cols = len(cost_tier_columns) > 0
    if has_retail_col and has_cost_cols:
        suggested_scope = "BOTH"
    elif has_retail_col and not has_cost_cols:
        suggested_scope = "RETAIL_ONLY"
    else:
        suggested_scope = "COST_ONLY"

    if has_retail_col:
        ret_curr, ret_auto = detect_column_currency(base_map["retail_price"], rows, default_currency="USD")
    else:
        ret_curr, ret_auto = "USD", False

    if has_cost_cols:
        usd_cols = sum(1 for c in cost_tier_columns if c.get("currency") == "USD")
        cost_curr = "USD" if usd_cols > len(cost_tier_columns) / 2 else "CNY"
        cost_auto = any(bool(c.get("currency_auto_detected")) for c in cost_tier_columns)
    else:
        cost_curr, cost_auto = "CNY", False

    return {
        "ok": True,
        "filename": filename,
        "encoding_detected": enc,
        "headers": headers,
        "total_rows": len(rows),
        "suggested_import_scope": suggested_scope,
        "suggested_mapping": base_map,
        "detected_cost_currency": cost_curr,
        "cost_currency_auto_detected": cost_auto,
        "detected_retail_currency": ret_curr,
        "retail_currency_auto_detected": ret_auto,
        "current_fx_usd_cny": round(float(current_fx_usd_cny or 6.67), 4),
        "detected_cost_tier_columns": cost_tier_columns,
        "preview_rows": rows[:25],
        "all_rows": rows,
    }


def _snapshot_current_catalog(reg: DynamicRegistry, reason: str) -> None:
    """Persist current `sku_catalog_margins` snapshot in `sku_import_snapshots_json` (max 5 kept)."""
    cur_rows = [dict(r) for r in reg.con.execute("SELECT * FROM sku_catalog_margins ORDER BY sku_code").fetchall()]
    snaps = reg.get_hyperparam("sku_import_snapshots_json", [])
    if not isinstance(snaps, list):
        snaps = []
    snaps.insert(
        0,
        {
            "saved_at": utc_now_iso(),
            "reason": reason,
            "sku_count": len(cur_rows),
            "rows": cur_rows,
        },
    )
    snaps = snaps[:5]
    reg.set_hyperparam("sku_import_snapshots_json", snaps)


def confirm_sku_sheet_import(
    reg: DynamicRegistry,
    *,
    rows: list[dict[str, Any]],
    mapping: dict[str, Any],
    cost_tier_columns: list[dict[str, Any]] | None = None,
    import_mode: str = "INCREMENTAL",
    import_scope: str | None = None,
    cost_currency: str | None = None,
    retail_currency: str | None = None,
    fx_rate: float | None = None,
    persist_fx_rate: bool = False,
    unknown_sku_policy: str = "CREATE",
    filename: str = "uploaded_sheet",
) -> dict[str, Any]:
    """Commit parsed cost sheet, retail price sheet, or combined sheet into `sku_catalog_margins`."""
    if not rows:
        raise TableParseError("缺少待导入的商品行数据")

    sku_col = str(mapping.get("sku_code") or "").strip()
    if not sku_col:
        raise TableParseError("请先指定【SKU 简称】对应列")

    fx = float(fx_rate) if (fx_rate is not None and float(fx_rate) > 0) else reg.get_float("fx_usd_cny", 6.66)

    retail_col = str(mapping.get("retail_price") or mapping.get("retail_price_usd") or "").strip()
    full_name_col = str(mapping.get("product_full_name") or "").strip()
    legacy_en_col = str(mapping.get("product_name_en") or "").strip()
    legacy_cn_col = str(mapping.get("product_name_cn") or "").strip()
    spec_col = str(mapping.get("spec_label") or "").strip()

    tier_cols = list(cost_tier_columns or [])
    if not tier_cols and rows and str(import_scope or "").upper() != "RETAIL_ONLY":
        sample_headers = list(rows[0].keys())
        used = {x for x in (sku_col, retail_col, full_name_col, legacy_en_col, legacy_cn_col, spec_col) if x}
        for h in sample_headers:
            if h in used or NON_COST_HEADER_RE.search(h):
                continue
            if (BOX_TIER_RE.search(h) or CUSTOM_TIER_RE.search(h) or SINGLE_BOX_COST_RE.search(h)) and _column_has_positive_number(h, rows):
                c_curr, _ = detect_column_currency(h, rows, default_currency="CNY")
                tier_cols.append({"source_column": h, "tier_key": _canonical_tier_key(h), "tier_label": h, "currency": c_curr})

    scope = str(import_scope or "").strip().upper()
    if scope not in ("COST_ONLY", "RETAIL_ONLY", "BOTH"):
        if retail_col and tier_cols:
            scope = "BOTH"
        elif retail_col and not tier_cols:
            scope = "RETAIL_ONLY"
        else:
            scope = "COST_ONLY"

    if scope == "RETAIL_ONLY" and not retail_col:
        raise TableParseError("导入前端售价表时，请指定【前端售价列】")
    if scope == "COST_ONLY" and not tier_cols:
        raise TableParseError("未识别到有效的拿货成本列，请检查表头或选择对应价格列")

    valid_sku_rows = [
        r for r in rows
        if str(r.get(sku_col) or "").strip().upper() not in {"", "SKU", "简称", "产品简称", "总计", "合计", "TOTAL", "NAN", "NONE"}
    ]
    if not valid_sku_rows:
        raise TableParseError("表格内未检测到任何有效 SKU 数据行，已取消导入以保护现有货盘")

    if persist_fx_rate and fx > 0:
        reg.set_hyperparam("fx_usd_cny", round(fx, 4))

    eff_cost_curr = str(cost_currency or "").strip().upper()
    if eff_cost_curr not in ("CNY", "USD"):
        eff_cost_curr = "CNY"

    eff_retail_curr = str(retail_currency or "").strip().upper()
    if eff_retail_curr not in ("USD", "CNY"):
        eff_retail_curr = detect_column_currency(retail_col, rows, default_currency="USD")[0] if retail_col else "USD"

    mode = "OVERWRITE" if (str(import_mode or "").upper() == "OVERWRITE" and scope != "RETAIL_ONLY") else "INCREMENTAL"
    _snapshot_current_catalog(reg, f"导入前自动备份 ({filename} · {scope} · {mode})")

    existing_map = {
        r["sku_code"].upper(): dict(r)
        for r in reg.con.execute("SELECT * FROM sku_catalog_margins").fetchall()
    }
    if mode == "OVERWRITE":
        reg.con.execute("DELETE FROM sku_catalog_margins")

    now = utc_now_iso()
    imported = 0
    updated = 0
    created = 0
    skipped_unknown = 0
    unpriced_retail_cnt = 0

    for row in rows:
        raw_sku = str(row.get(sku_col) or "").strip().upper()
        if not raw_sku or raw_sku in {"SKU", "简称", "产品简称", "总计", "合计", "TOTAL", "NAN", "NONE"}:
            continue
        prev = existing_map.get(raw_sku) if mode == "INCREMENTAL" else None

        if scope == "RETAIL_ONLY" and prev is None and str(unknown_sku_policy or "CREATE").upper() == "SKIP":
            skipped_unknown += 1
            continue

        # 1. Unified Product Full Name & Spec Resolution
        raw_full = str(row.get(full_name_col) or "").strip() if full_name_col else ""
        raw_en = str(row.get(legacy_en_col) or "").strip() if legacy_en_col else ""
        raw_cn = str(row.get(legacy_cn_col) or "").strip() if legacy_cn_col else ""

        if raw_full:
            full_name = raw_full
            name_en = raw_en or full_name
            name_cn = raw_cn or full_name
        elif raw_en or raw_cn:
            full_name = raw_en or raw_cn
            name_en = raw_en or full_name
            name_cn = raw_cn or full_name
        elif prev:
            full_name = str(prev.get("product_full_name") or prev.get("product_name_en") or prev.get("product_name_cn") or raw_sku)
            name_en = str(prev.get("product_name_en") or full_name)
            name_cn = str(prev.get("product_name_cn") or full_name)
        else:
            full_name = raw_sku
            name_en = raw_sku
            name_cn = raw_sku

        raw_spec = str(row.get(spec_col) or "").strip() if spec_col else ""
        if raw_spec:
            spec_lbl = raw_spec
        else:
            extracted_spec = extract_spec_from_name(full_name)
            if extracted_spec:
                spec_lbl = extracted_spec
            elif prev and prev.get("spec_label"):
                spec_lbl = str(prev["spec_label"])
            else:
                spec_lbl = "-"

        # 2. Retail Selling Price Resolution (Decoupled from Cost Sheet; NEVER invents $99!)
        if scope in ("RETAIL_ONLY", "BOTH") and retail_col:
            cell_raw = row.get(retail_col)
            retail_num = parse_float(cell_raw, default=-1.0)
            if retail_num > 0:
                row_ret_curr = eff_retail_curr if retail_currency else (_cell_currency_hint(cell_raw) or eff_retail_curr)
                retail_usd = round(retail_num / max(0.01, fx), 2) if row_ret_curr == "CNY" else round(retail_num, 2)
                saved_retail_curr = row_ret_curr
            else:
                retail_usd = float(prev["retail_price_usd"]) if prev else 0.0
                saved_retail_curr = str(prev.get("retail_currency") or "USD") if prev else eff_retail_curr
        else:
            # COST_ONLY: keep existing SKU retail price untouched; brand-new SKUs default to 0.0 (`待配售价`)
            retail_usd = float(prev["retail_price_usd"]) if prev else 0.0
            saved_retail_curr = str(prev.get("retail_currency") or "USD") if prev else "USD"

        if retail_usd <= 0:
            unpriced_retail_cnt += 1

        # 3. Wholesale Cost Tiers Resolution (Supports CNY or USD -> Canonical CNY)
        if scope == "RETAIL_ONLY":
            tiers = parse_cost_tiers(prev) if prev else {}
            c1 = float(prev["cost_1box_cny"]) if (prev and prev.get("cost_1box_cny") is not None) else None
            c50 = float(prev["cost_50box_cny"]) if (prev and prev.get("cost_50box_cny") is not None) else None
            c100 = float(prev["cost_100box_cny"]) if (prev and prev.get("cost_100box_cny") is not None) else 0.0
            ccust = float(prev["cost_custom_cny"]) if (prev and prev.get("cost_custom_cny") is not None) else None
            saved_cost_curr = str(prev.get("cost_currency") or "CNY") if prev else "CNY"
        else:
            tiers = parse_cost_tiers(prev) if prev else {}
            for tc in tier_cols:
                scol = str(tc.get("source_column") or "")
                tkey = str(tc.get("tier_key") or _canonical_tier_key(scol))
                cell_val = row.get(scol)
                raw_num = parse_float(cell_val, default=0.0)
                if raw_num > 0:
                    col_c = eff_cost_curr if cost_currency else (_cell_currency_hint(cell_val) or str(tc.get("currency") or eff_cost_curr).upper())
                    val_cny = round(raw_num * fx, 2) if col_c == "USD" else round(raw_num, 2)
                    tiers[tkey] = val_cny

            c1 = tiers.get("cost_1box_cny") if "cost_1box_cny" in tiers else (float(prev["cost_1box_cny"]) if prev and prev.get("cost_1box_cny") else None)
            c50 = tiers.get("cost_50box_cny") if "cost_50box_cny" in tiers else (float(prev["cost_50box_cny"]) if prev and prev.get("cost_50box_cny") else None)
            c100 = tiers.get("cost_100box_cny") if "cost_100box_cny" in tiers else (float(prev["cost_100box_cny"]) if prev and prev.get("cost_100box_cny") else None)
            ccust = tiers.get("cost_custom_cny") if "cost_custom_cny" in tiers else (float(prev["cost_custom_cny"]) if prev and prev.get("cost_custom_cny") else None)

            if c100 is None:
                c100 = min(tiers.values()) if tiers else 0.0
                if c100 > 0:
                    tiers.setdefault("cost_100box_cny", round(c100, 2))
            if c1 is None and tiers:
                c1 = max(tiers.values())
            if c50 is None and c100 and c100 > 0:
                c50 = c100
            saved_cost_curr = eff_cost_curr

        is_promoted = int(prev["is_promoted_focus"]) if prev else 1
        ext_heat = str(prev.get("external_market_heat") or "NORMAL") if prev else "NORMAL"
        pinned = int(prev.get("is_manual_pinned") or 0) if prev else 0
        pref_key = prev.get("preferred_cost_key") if prev else None

        reg.con.execute(
            """
            INSERT INTO sku_catalog_margins (
                sku_code, product_full_name, product_name_en, product_name_cn, spec_label,
                retail_price_usd, retail_currency, cost_currency,
                cost_1box_cny, cost_50box_cny, cost_100box_cny, cost_custom_cny,
                cost_tiers_json, preferred_cost_key, external_market_heat, is_manual_pinned,
                pricing_warning_tag, is_promoted_focus, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?)
            ON CONFLICT(sku_code) DO UPDATE SET
                product_full_name = excluded.product_full_name,
                product_name_en = excluded.product_name_en,
                product_name_cn = excluded.product_name_cn,
                spec_label = excluded.spec_label,
                retail_price_usd = excluded.retail_price_usd,
                retail_currency = excluded.retail_currency,
                cost_currency = excluded.cost_currency,
                cost_1box_cny = excluded.cost_1box_cny,
                cost_50box_cny = excluded.cost_50box_cny,
                cost_100box_cny = excluded.cost_100box_cny,
                cost_custom_cny = excluded.cost_custom_cny,
                cost_tiers_json = excluded.cost_tiers_json,
                preferred_cost_key = excluded.preferred_cost_key,
                external_market_heat = excluded.external_market_heat,
                is_manual_pinned = excluded.is_manual_pinned,
                is_promoted_focus = excluded.is_promoted_focus,
                updated_at = excluded.updated_at
            """,
            (
                raw_sku,
                full_name,
                name_en,
                name_cn,
                spec_lbl,
                round(retail_usd, 2),
                saved_retail_curr,
                saved_cost_curr,
                round(c1, 2) if c1 is not None else None,
                round(c50, 2) if c50 is not None else None,
                round(float(c100 or 0.0), 2),
                round(ccust, 2) if ccust is not None else None,
                json.dumps(tiers, ensure_ascii=False),
                pref_key,
                ext_heat,
                pinned,
                is_promoted,
                now,
            ),
        )
        imported += 1
        if prev:
            updated += 1
        else:
            created += 1

    reg.con.commit()
    return {
        "ok": True,
        "import_scope": scope,
        "import_mode": mode,
        "fx_rate_used": round(fx, 4),
        "cost_currency": eff_cost_curr,
        "retail_currency": eff_retail_curr,
        "imported_count": imported,
        "created_count": created,
        "updated_count": updated,
        "skipped_unknown_count": skipped_unknown,
        "unpriced_retail_count": unpriced_retail_cnt,
        "available_cost_basis_keys": get_available_cost_basis_keys(reg),
        "sku_catalog": inspect_sku_catalog_anomalies(reg),
    }


def list_sku_import_snapshots(reg: DynamicRegistry) -> list[dict[str, Any]]:
    snaps = reg.get_hyperparam("sku_import_snapshots_json", []) or []
    out = []
    for idx, s in enumerate(snaps):
        if isinstance(s, dict):
            out.append(
                {
                    "index": idx,
                    "saved_at": s.get("saved_at"),
                    "reason": s.get("reason"),
                    "sku_count": s.get("sku_count", len(s.get("rows") or [])),
                }
            )
    return out


def rollback_sku_snapshot(reg: DynamicRegistry, snapshot_index: int = 0) -> dict[str, Any]:
    snaps = reg.get_hyperparam("sku_import_snapshots_json", []) or []
    if not snaps or snapshot_index < 0 or snapshot_index >= len(snaps):
        raise ValueError("未找到可回滚的历史货盘快照")
    target = snaps[snapshot_index]
    rows = target.get("rows") or []
    now = utc_now_iso()
    reg.con.execute("DELETE FROM sku_catalog_margins")
    for r in rows:
        full_name = r.get("product_full_name") or r.get("product_name_en") or r.get("product_name_cn") or r["sku_code"]
        reg.con.execute(
            """
            INSERT INTO sku_catalog_margins (
                sku_code, product_full_name, product_name_en, product_name_cn, spec_label,
                retail_price_usd, retail_currency, cost_currency,
                cost_1box_cny, cost_50box_cny, cost_100box_cny, cost_custom_cny,
                cost_tiers_json, preferred_cost_key, external_market_heat, is_manual_pinned,
                pricing_warning_tag, is_promoted_focus, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                r["sku_code"],
                full_name,
                r.get("product_name_en") or full_name,
                r.get("product_name_cn") or full_name,
                r.get("spec_label") or "-",
                float(r.get("retail_price_usd") or 0.0),
                r.get("retail_currency") or "USD",
                r.get("cost_currency") or "CNY",
                r.get("cost_1box_cny"),
                r.get("cost_50box_cny"),
                float(r.get("cost_100box_cny") or 0.0),
                r.get("cost_custom_cny"),
                r.get("cost_tiers_json"),
                r.get("preferred_cost_key"),
                r.get("external_market_heat") or "NORMAL",
                int(r.get("is_manual_pinned") or 0),
                r.get("pricing_warning_tag") or "",
                1 if r.get("is_promoted_focus") is None else int(r["is_promoted_focus"]),
                now,
            ),
        )
    reg.con.commit()
    return {
        "ok": True,
        "restored_from": target.get("saved_at"),
        "restored_sku_count": len(rows),
        "sku_catalog": inspect_sku_catalog_anomalies(reg),
    }


def export_sku_catalog_csv_bytes(reg: DynamicRegistry) -> bytes:
    """Export current online SKU table (unified SKU short code + full name + dual-currency prices) as UTF-8 BOM CSV."""
    skus = inspect_sku_catalog_anomalies(reg)
    basis_keys = [k["key"] for k in get_available_cost_basis_keys(reg)]
    buf = io.StringIO()
    writer = csv.writer(buf)
    header = [
        "SKU简称",
        "产品全称",
        "规格",
        "前端售价(USD)",
        "前端售价折算(CNY)",
        *[format_cost_key_label(k) + "(CNY)" for k in basis_keys],
        "指定成本档",
        "生效货本(USD)",
        "生效货本(CNY)",
        "单盒净利(USD)",
        "净毛利率(%)",
        "定价状态",
        "外部热度",
        "置顶",
        "主推",
    ]
    writer.writerow(header)
    for s in skus:
        tiers = s.get("cost_tiers") or {}
        has_ret = bool(s.get("has_retail_price", True))
        writer.writerow(
            [
                s["sku_code"],
                s.get("product_full_name") or s["product_name_en"],
                s["spec_label"],
                s["retail_price_usd"] if has_ret else "",
                s.get("retail_price_cny", "") if has_ret else "",
                *[tiers.get(k, "") for k in basis_keys],
                s.get("preferred_cost_key") or "跟随全局",
                s["effective_cost_usd"] if s.get("has_cost_price", True) else "",
                s["effective_cost_cny"] if s.get("has_cost_price", True) else "",
                s["est_unit_net_profit_usd"] if (has_ret and s.get("has_cost_price", True)) else "",
                round(s["net_margin_pct"] * 100, 1) if (has_ret and s.get("has_cost_price", True)) else "",
                "已就绪" if s.get("pricing_status") == "READY" else ("待配售价" if not has_ret else "待配成本"),
                s["external_market_heat"],
                "是" if s["is_manual_pinned"] else "否",
                "是" if s["is_promoted_focus"] else "否",
            ]
        )
    return buf.getvalue().encode("utf-8-sig")
