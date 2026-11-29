"""Financial Actuary, Multi-Tier Cost Basis Key Engine & SKU Margin Inspector (`app/engines/margin_and_breakeven.py`).
Implements V3.1 Module 10 + Iron Law #4:
1. Global `active_cogs_basis_key` + per-SKU `preferred_cost_key` override resolving from `cost_tiers_json` / standard columns.
2. Static order-time snapshot freeze of `snapshot_fx_rate`, `cogs_basis_key_used`, `snapshot_cogs_usd`, and `shipping_cost_usd`.
3. Rolling 30-day PT `dynamic_breakeven_cpa` & instant live recalculation when switching cost basis key.
4. Admin simulated profit comparison (frozen historical ledger vs current selected cost basis key).
5. Dual-ROI Ledger & SKU Margin Anomaly Inspector.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from typing import Any

from ..config.dynamic_registry import (
    NON_OPERABLE_ACCOUNT_STATUSES,
    OPERABLE_ACCOUNT_STATUSES,
    DynamicRegistry,
    is_asset_operable,
    normalize_account_status,
    normalize_site_status,
)
from ..utils.tz_clock import pt_date_range

STANDARD_COST_KEY_LABELS: dict[str, str] = {
    "cost_1box_cny": "1盒拿货价",
    "cost_10box_cny": "10盒拿货价",
    "cost_20box_cny": "20盒拿货价",
    "cost_50box_cny": "50盒拿货价",
    "cost_100box_cny": "100盒拿货价",
    "cost_custom_cny": "自定义协议价",
}


def format_cost_key_label(key: str) -> str:
    k = str(key or "").strip()
    if k in STANDARD_COST_KEY_LABELS:
        return STANDARD_COST_KEY_LABELS[k]
    m = re.match(r"cost_(\d+)box_cny", k, re.I)
    if m:
        return f"{m.group(1)}盒拿货价"
    return k or "100盒拿货价"


def parse_cost_tiers(sku_row: dict[str, Any]) -> dict[str, float]:
    """Return all available CNY cost tiers for a SKU row, merging `cost_tiers_json` and standard columns."""
    tiers: dict[str, float] = {}
    raw_json = sku_row.get("cost_tiers_json")
    if raw_json:
        try:
            parsed = json.loads(raw_json) if isinstance(raw_json, str) else raw_json
            if isinstance(parsed, dict):
                for k, v in parsed.items():
                    if v is not None and str(v).strip() != "":
                        try:
                            fv = float(v)
                            if fv > 0:
                                tiers[str(k)] = round(fv, 2)
                        except (TypeError, ValueError):
                            pass
        except ValueError:
            pass
    for col in ("cost_1box_cny", "cost_50box_cny", "cost_100box_cny", "cost_custom_cny"):
        val = sku_row.get(col)
        if val is not None:
            try:
                fv = float(val)
                if fv > 0 and col not in tiers:
                    tiers[col] = round(fv, 2)
            except (TypeError, ValueError):
                pass
    return tiers


def get_available_cost_basis_keys(reg: DynamicRegistry) -> list[dict[str, str]]:
    """Collect every cost tier key present across `sku_catalog_margins` for the global & per-SKU selectors."""
    keys_seen: set[str] = {"cost_1box_cny", "cost_50box_cny", "cost_100box_cny", "cost_custom_cny"}
    rows = reg.con.execute("SELECT cost_tiers_json FROM sku_catalog_margins WHERE cost_tiers_json IS NOT NULL").fetchall()
    for r in rows:
        try:
            d = json.loads(r["cost_tiers_json"] or "{}")
            if isinstance(d, dict):
                for k, v in d.items():
                    if v is not None and float(v) > 0:
                        keys_seen.add(str(k))
        except (ValueError, TypeError):
            pass

    def _sort_key(k: str) -> tuple[int, int, str]:
        m = re.match(r"cost_(\d+)box_cny", k, re.I)
        if m:
            return (0, int(m.group(1)), k)
        if k == "cost_custom_cny":
            return (2, 0, k)
        return (1, 0, k)

    return [{"key": k, "label": format_cost_key_label(k)} for k in sorted(keys_seen, key=_sort_key)]


def resolve_sku_effective_cost_cny(
    sku_row: dict[str, Any],
    global_basis_key: str = "cost_100box_cny",
) -> tuple[float, str]:
    """Resolve effective CNY unit cost using per-SKU `preferred_cost_key` override -> global `active_cogs_basis_key` -> fallback."""
    tiers = parse_cost_tiers(sku_row)
    pref = str(sku_row.get("preferred_cost_key") or "").strip()
    candidates = []
    if pref and pref.upper() != "FOLLOW_GLOBAL":
        candidates.append(pref)
    if global_basis_key:
        candidates.append(global_basis_key)
    candidates.extend(["cost_100box_cny", "cost_50box_cny", "cost_1box_cny", "cost_custom_cny"])

    for ck in candidates:
        if ck in tiers and tiers[ck] > 0:
            return tiers[ck], ck
        val = sku_row.get(ck)
        if val is not None:
            try:
                fv = float(val)
                if fv > 0:
                    return round(fv, 2), ck
            except (TypeError, ValueError):
                pass
    # Ultimate fallback
    if tiers:
        first_k = next(iter(tiers))
        return tiers[first_k], first_k
    return float(sku_row.get("cost_100box_cny") or 0.0), "cost_100box_cny"


def compute_items_cogs_usd(
    con: sqlite3.Connection,
    items: list[dict[str, Any]],
    snapshot_fx_rate: float,
    global_basis_key: str = "cost_100box_cny",
    sku_rows_cache: dict[str, dict[str, Any]] | None = None,
) -> tuple[float, str]:
    """Compute USD COGS for line items under the active global/per-SKU cost basis key."""
    if snapshot_fx_rate <= 0:
        snapshot_fx_rate = 6.66
    if sku_rows_cache is not None:
        sku_rows = sku_rows_cache
    else:
        sku_rows = {
            r["sku_code"].upper(): dict(r)
            for r in con.execute(
                "SELECT sku_code, retail_price_usd, cost_1box_cny, cost_50box_cny, cost_100box_cny, cost_custom_cny, cost_tiers_json, preferred_cost_key FROM sku_catalog_margins"
            ).fetchall()
        }
    total_cogs_usd = 0.0
    keys_used: set[str] = set()
    for it in items or []:
        sku = str(it.get("sku") or "").strip().upper()
        qty = float(it.get("qty") or 1.0)
        line_price = float(it.get("price") or 0.0)
        spec = sku_rows.get(sku)
        if spec:
            cost_cny, key_used = resolve_sku_effective_cost_cny(spec, global_basis_key)
            if cost_cny > 0:
                keys_used.add(key_used)
                total_cogs_usd += (cost_cny / snapshot_fx_rate) * qty
            else:
                keys_used.add("FALLBACK_375")
                total_cogs_usd += (line_price * qty) * 0.375
        else:
            keys_used.add("FALLBACK_375")
            total_cogs_usd += (line_price * qty) * 0.375
    basis_summary = sorted(keys_used)[0] if len(keys_used) == 1 else ("MIXED:" + ",".join(sorted(keys_used)) if keys_used else global_basis_key)
    return round(total_cogs_usd, 2), basis_summary


def compute_items_cogs_100box_usd(
    con: sqlite3.Connection,
    items: list[dict[str, Any]],
    snapshot_fx_rate: float,
) -> float:
    """Backward-compatible helper computing 100-box USD COGS."""
    cogs, _ = compute_items_cogs_usd(con, items, snapshot_fx_rate, global_basis_key="cost_100box_cny")
    return cogs


def compute_order_profits(
    reg: DynamicRegistry,
    items: list[dict[str, Any]],
    gross_paid_usd: float,
    country_code: str,
    payment_channel: str,
    snapshot_fx_rate: float | None = None,
    shipping_cost_override: float | None = None,
    cogs_basis_key_override: str | None = None,
    frozen_cogs_usd_override: float | None = None,
    sku_rows_cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Freeze snapshot FX, effective basis COGS, and country shipping, then compute Acct_Profit & Cash_Profit."""
    fx = float(snapshot_fx_rate) if snapshot_fx_rate and snapshot_fx_rate > 0 else reg.get_float("fx_usd_cny", 6.66)
    c_rule = reg.get_country_rule(country_code)
    ship_cost = float(shipping_cost_override) if shipping_cost_override is not None else float(c_rule["shipping_cost_usd"])
    ch = reg.get_payment_channel(payment_channel)
    fee_rate = float(ch.get("fee_rate") or 0.0)
    reserve_rate = float(ch.get("reserve_rate") or 0.0)

    active_basis = cogs_basis_key_override or str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")
    if frozen_cogs_usd_override is not None:
        cogs_usd = round(float(frozen_cogs_usd_override), 2)
        basis_used = active_basis
    else:
        cogs_usd, basis_used = compute_items_cogs_usd(reg.con, items, fx, global_basis_key=active_basis, sku_rows_cache=sku_rows_cache)

    acct_profit = round(gross_paid_usd * (1.0 - fee_rate) - cogs_usd - ship_cost, 2)
    cash_profit = round(acct_profit - gross_paid_usd * reserve_rate, 2)
    return {
        "snapshot_fx_rate": round(fx, 4),
        "cogs_basis_key_used": basis_used,
        "snapshot_cogs_usd": cogs_usd,
        "cogs_100box_usd": cogs_usd,
        "shipping_cost_usd": round(ship_cost, 2),
        "fee_rate_used": fee_rate,
        "reserve_rate_used": reserve_rate,
        "acct_net_profit_usd": acct_profit,
        "cash_net_profit_usd": cash_profit,
    }


def average_site_topup_fee_rate(con: sqlite3.Connection, site_id: str | None = None) -> float:
    if site_id:
        row = con.execute(
            "SELECT AVG(topup_fee_rate) AS r FROM ad_accounts_ledger WHERE site_id = ? AND account_status IN ('ACTIVE', 'PAUSED_OPERABLE')",
            (site_id,),
        ).fetchone()
        if row and row["r"] is not None:
            return float(row["r"])
    row_all = con.execute("SELECT AVG(topup_fee_rate) AS r FROM ad_accounts_ledger").fetchone()
    return float(row_all["r"]) if (row_all and row_all["r"] is not None) else 0.05


def _basis_cost_delta_ratio(reg: DynamicRegistry, basis_key: str) -> float:
    """Measure average COGS delta vs `cost_100box_cny` across promoted SKUs to adjust reference breakeven CPA live."""
    rows = reg.con.execute(
        "SELECT sku_code, retail_price_usd, cost_1box_cny, cost_50box_cny, cost_100box_cny, cost_custom_cny, cost_tiers_json, preferred_cost_key FROM sku_catalog_margins WHERE is_promoted_focus = 1"
    ).fetchall()
    if not rows:
        return 0.0
    fx = reg.get_float("fx_usd_cny", 6.67)
    deltas = []
    for r in rows:
        d = dict(r)
        eff_cny, _ = resolve_sku_effective_cost_cny(d, basis_key)
        base_cny = float(d["cost_100box_cny"] or eff_cny)
        if eff_cny > 0 and base_cny > 0:
            deltas.append((eff_cny - base_cny) / max(1.0, fx))
    if not deltas:
        return 0.0
    # Typical order averages ~2 boxes
    return round((sum(deltas) / len(deltas)) * 2.0, 2)


def dynamic_breakeven_cpa(
    reg: DynamicRegistry,
    country_code: str = "US",
    site_id: str | None = None,
    basis_key_override: str | None = None,
) -> dict[str, Any]:
    """Rolling 30-day PT empirical breakeven CPA (reflecting active cost basis key for live planning)."""
    cc = (country_code or "US").strip().upper()
    c_rule = reg.get_country_rule(cc)
    start_pt, _ = pt_date_range(30)
    min_orders = reg.get_int("breakeven_min_empirical_orders", 10)
    topup_fee = average_site_topup_fee_rate(reg.con, site_id)
    active_basis = basis_key_override or str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")
    fx = reg.get_float("fx_usd_cny", 6.67)

    where_site = "AND site_id = ?" if site_id else ""
    params: list[Any] = [cc, start_pt]
    if site_id:
        params.append(site_id)

    rows = reg.con.execute(
        f"""
        SELECT items_json, payment_channel, acct_net_profit_usd, cash_net_profit_usd, gross_paid_usd
        FROM unified_orders
        WHERE country_code = ?
          AND is_internal_test = 0
          AND payment_status = 'PAID'
          AND COALESCE(order_source, 'STORE_1ST') = 'STORE_1ST'
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) >= ?
          {where_site}
        """,
        params,
    ).fetchall()

    n = len(rows)
    fallback_cpa = float(c_rule["fallback_breakeven_cpa"])
    if n >= min_orders:
        # Simulate forward-looking profit under active_basis so switching cost basis immediately updates breakeven CPA
        sim_profits = []
        sim_cash = []
        for r in rows:
            try:
                items = json.loads(r["items_json"] or "[]")
            except ValueError:
                items = []
            fin = compute_order_profits(
                reg,
                items=items,
                gross_paid_usd=float(r["gross_paid_usd"] or 0.0),
                country_code=cc,
                payment_channel=r["payment_channel"] or "REPAY_CARD",
                snapshot_fx_rate=fx,
                cogs_basis_key_override=active_basis,
            )
            sim_profits.append(fin["acct_net_profit_usd"])
            sim_cash.append(fin["cash_net_profit_usd"])
        avg_acct_profit = sum(sim_profits) / n
        avg_cash_profit = sum(sim_cash) / n
        avg_aov = sum(float(r["gross_paid_usd"] or 0.0) for r in rows) / n
        panel_be_cpa = round(max(10.0, avg_acct_profit / (1.0 + topup_fee)), 2)
        cash_be_cpa = round(max(5.0, avg_cash_profit / (1.0 + topup_fee)), 2)
        source = "EMPIRICAL_30D_PT"
        min_be_roas = round(avg_aov / panel_be_cpa, 2) if panel_be_cpa > 0 else 2.82
    else:
        delta_usd = _basis_cost_delta_ratio(reg, active_basis)
        adjusted_fallback = max(15.0, fallback_cpa - delta_usd / (1.0 + topup_fee))
        panel_be_cpa = round(adjusted_fallback, 2)
        cash_be_cpa = round(adjusted_fallback * 0.72, 2)
        default_aov = 330.0 if cc == "US" else 185.75
        if n > 0:
            avg_aov = round(sum(float(r["gross_paid_usd"] or 0.0) for r in rows) / n, 2)
            # Small-sample ROAS anchor: derive `min_breakeven_roas` from the SAME batch's simulated margin ratio
            # instead of dividing an outlier high-ticket order AOV by a low preset fallback CPA (prevents PR 7.55x distortion).
            batch_profits = []
            for r in rows:
                try:
                    b_items = json.loads(r["items_json"] or "[]")
                except ValueError:
                    b_items = []
                b_fin = compute_order_profits(
                    reg,
                    items=b_items,
                    gross_paid_usd=float(r["gross_paid_usd"] or 0.0),
                    country_code=cc,
                    payment_channel=r["payment_channel"] or "REPAY_CARD",
                    snapshot_fx_rate=fx,
                    cogs_basis_key_override=active_basis,
                )
                batch_profits.append(float(b_fin["acct_net_profit_usd"] or 0.0))
            avg_batch_profit = sum(batch_profits) / n
            if avg_batch_profit > 5.0 and avg_aov > 0:
                batch_be_cpa = max(10.0, avg_batch_profit / (1.0 + topup_fee))
                min_be_roas = round(max(1.20, min(6.00, avg_aov / batch_be_cpa)), 2)
            else:
                min_be_roas = round(default_aov / panel_be_cpa, 2) if panel_be_cpa > 0 else 2.82
        else:
            avg_aov = default_aov
            min_be_roas = round(avg_aov / panel_be_cpa, 2) if panel_be_cpa > 0 else 2.82
        source = "FALLBACK_ACTIVE_BASIS"

    checkout_target_cpa = round(panel_be_cpa * float(c_rule.get("vso_target_ratio") or 0.65), 2)
    return {
        "country_code": cc,
        "country_name_cn": c_rule.get("country_name_cn", cc),
        "market_tier": c_rule.get("market_tier", "TIER_1_PRIMARY"),
        "active_cogs_basis_key": active_basis,
        "active_cogs_basis_label": format_cost_key_label(active_basis),
        "sample_paid_orders_30d": n,
        "min_orders_required": min_orders,
        "source": source,
        "topup_fee_rate": round(topup_fee, 4),
        "breakeven_cpa_usd": panel_be_cpa,
        "cash_breakeven_cpa_usd": cash_be_cpa,
        "checkout_target_cpa_usd": checkout_target_cpa,
        "vso_target_cpa_usd": checkout_target_cpa,
        "avg_aov_usd": avg_aov,
        "min_breakeven_roas": min_be_roas,
    }


def compute_simulated_orders_profit_comparison(reg: DynamicRegistry, site_ids: list[str] | None = None) -> dict[str, Any]:
    """Admin view: compare frozen historical order profit vs simulated profit under current `active_cogs_basis_key`."""
    active_basis = str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")
    fx = reg.get_float("fx_usd_cny", 6.67)
    where_site = ""
    params: list[Any] = []
    if site_ids is not None:
        if not site_ids:
            return {"active_basis_key": active_basis, "orders_count": 0, "frozen_profit_usd": 0.0, "simulated_profit_usd": 0.0, "delta_usd": 0.0}
        where_site = f"AND site_id IN ({','.join('?' * len(site_ids))})"
        params.extend(site_ids)

    rows = reg.con.execute(
        f"""
        SELECT order_id, country_code, payment_channel, items_json, gross_paid_usd,
               acct_net_profit_usd, cogs_basis_key_used, COALESCE(snapshot_cogs_usd, cogs_100box_usd) AS snap_cogs
        FROM unified_orders
        WHERE is_internal_test = 0 AND payment_status = 'PAID' {where_site}
        """,
        params,
    ).fetchall()

    frozen_total = 0.0
    sim_total = 0.0
    for r in rows:
        frozen_total += float(r["acct_net_profit_usd"] or 0.0)
        try:
            items = json.loads(r["items_json"] or "[]")
        except ValueError:
            items = []
        sim = compute_order_profits(
            reg,
            items=items,
            gross_paid_usd=float(r["gross_paid_usd"] or 0.0),
            country_code=r["country_code"] or "US",
            payment_channel=r["payment_channel"] or "REPAY_CARD",
            snapshot_fx_rate=fx,
            cogs_basis_key_override=active_basis,
        )
        sim_total += sim["acct_net_profit_usd"]

    return {
        "active_basis_key": active_basis,
        "active_basis_label": format_cost_key_label(active_basis),
        "orders_count": len(rows),
        "frozen_profit_usd": round(frozen_total, 2),
        "simulated_profit_usd": round(sim_total, 2),
        "delta_usd": round(sim_total - frozen_total, 2),
        "note_cn": "历史已入库订单利润保持成单当时快照纹丝不动；模拟利润用于评估切换当前拿货档位后的预期盈利变化。",
    }


def compute_dual_roi_ledger(reg: DynamicRegistry, site_ids: list[str] | None = None) -> dict[str, Any]:
    """Active Exported ROI vs Full True Burn ROI (including banned/unexported burn + vendor topup fees)."""
    site_filter = ""
    params: tuple[Any, ...] = ()
    if site_ids is not None:
        if not site_ids:
            return {"empty": True}
        placeholders = ",".join("?" * len(site_ids))
        site_filter = f"WHERE site_id IN ({placeholders})"
        params = tuple(site_ids)

    ord_sql = f"""
        SELECT
            SUM(CASE WHEN order_source IN ('STORE_1ST','STORE_REPEAT') AND payment_status='PAID' THEN gross_paid_usd ELSE 0 END) AS store_paid_usd,
            SUM(CASE WHEN order_source IN ('WHATSAPP_RESCUE','WHATSAPP_REPEAT') AND payment_status='PAID' THEN gross_paid_usd ELSE 0 END) AS wa_paid_usd,
            SUM(CASE WHEN payment_status='PAID' THEN gross_paid_usd ELSE 0 END) AS total_paid_usd,
            SUM(CASE WHEN payment_status='PAID' THEN acct_net_profit_usd ELSE 0 END) AS total_acct_profit_usd,
            SUM(CASE WHEN payment_status='PAID' THEN cash_net_profit_usd ELSE 0 END) AS total_cash_profit_usd,
            SUM(CASE WHEN payment_status IN ('FAILED', 'CANCELLED', 'PENDING', 'UNPAID_CHECKOUT', 'CHECKOUT_UNPAID') THEN gross_paid_usd ELSE 0 END) AS unpaid_checkout_usd,
            COUNT(CASE WHEN payment_status='PAID' THEN 1 END) AS paid_orders_cnt,
            COUNT(CASE WHEN payment_status IN ('FAILED', 'CANCELLED', 'PENDING', 'UNPAID_CHECKOUT', 'CHECKOUT_UNPAID') THEN 1 END) AS unpaid_checkout_cnt
        FROM unified_orders
        {"WHERE is_internal_test = 0 AND site_id IN (" + ",".join("?" * len(site_ids)) + ")" if site_ids is not None else "WHERE is_internal_test = 0"}
    """
    orow = reg.con.execute(ord_sql, params).fetchone()

    exp_sql = f"""
        SELECT
            v.site_id,
            v.ad_account_id,
            SUM(v.spend_usd) AS csv_spend_usd,
            COALESCE(l.topup_fee_rate, 0.05) AS topup_fee_rate,
            COALESCE(l.account_status, 'ACTIVE') AS account_status,
            COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) AS site_status
        FROM v_ad_canonical_latest v
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
        LEFT JOIN sites s ON s.site_id = v.site_id
        {"WHERE v.site_id IN (" + ",".join("?" * len(site_ids)) + ")" if site_ids is not None else ""}
        GROUP BY v.site_id, v.ad_account_id
    """
    exp_rows = reg.con.execute(exp_sql, params).fetchall()
    active_csv_spend = sum(
        float(r["csv_spend_usd"] or 0.0)
        for r in exp_rows
        if is_asset_operable(r["account_status"], r["site_status"])
    )
    dead_csv_spend = sum(
        float(r["csv_spend_usd"] or 0.0)
        for r in exp_rows
        if not is_asset_operable(r["account_status"], r["site_status"])
    )
    all_csv_spend_with_fee = sum(
        float(r["csv_spend_usd"] or 0.0) * (1.0 + float(r["topup_fee_rate"] or 0.05))
        for r in exp_rows
    )

    led_rows = reg.con.execute(f"SELECT * FROM ad_accounts_ledger {site_filter}", params).fetchall()
    unexported_burn_raw = sum(float(r["unexported_burn_usd"] or 0.0) for r in led_rows)
    unexported_burn_with_fee = sum(
        float(r["unexported_burn_usd"] or 0.0) * (1.0 + float(r["topup_fee_rate"] or 0.05))
        for r in led_rows
    )
    refundable_bal = sum(float(r["refundable_bal_usd"] or 0.0) for r in led_rows)
    banned_cnt = sum(1 for r in led_rows if normalize_account_status(r["account_status"]) == "BANNED")
    non_operable_cnt = sum(1 for r in led_rows if normalize_account_status(r["account_status"]) in NON_OPERABLE_ACCOUNT_STATUSES)
    active_acc_cnt = sum(1 for r in led_rows if normalize_account_status(r["account_status"]) in OPERABLE_ACCOUNT_STATUSES)

    total_paid = float(orow["total_paid_usd"] or 0.0)
    store_paid = float(orow["store_paid_usd"] or 0.0)
    wa_paid = float(orow["wa_paid_usd"] or 0.0)
    acct_profit_before_ads = float(orow["total_acct_profit_usd"] or 0.0)
    cash_profit_before_ads = float(orow["total_cash_profit_usd"] or 0.0)

    true_full_ad_burn = round(all_csv_spend_with_fee + unexported_burn_with_fee, 2)
    partial_active_roi = round(total_paid / active_csv_spend, 2) if active_csv_spend > 0 else None
    true_global_roi = round(total_paid / true_full_ad_burn, 2) if true_full_ad_burn > 0 else None
    net_desk_profit = round(acct_profit_before_ads - true_full_ad_burn, 2)
    net_desk_cashflow = round(cash_profit_before_ads - true_full_ad_burn, 2)

    return {
        "store_paid_usd": round(store_paid, 2),
        "wa_paid_usd": round(wa_paid, 2),
        "total_paid_usd": round(total_paid, 2),
        "paid_orders_cnt": int(orow["paid_orders_cnt"] or 0),
        "unpaid_checkout_cnt": int(orow["unpaid_checkout_cnt"] or 0),
        "unpaid_checkout_usd": round(float(orow["unpaid_checkout_usd"] or 0.0), 2),
        "active_csv_spend_usd": round(active_csv_spend, 2),
        "dead_csv_spend_usd": round(dead_csv_spend, 2),
        "unexported_dead_burn_usd": round(unexported_burn_raw, 2),
        "true_full_ad_burn_usd": true_full_ad_burn,
        "refundable_dead_bal_usd": round(refundable_bal, 2),
        "active_accounts_cnt": active_acc_cnt,
        "banned_accounts_cnt": banned_cnt,
        "non_operable_accounts_cnt": non_operable_cnt,
        "partial_active_roi": partial_active_roi,
        "true_global_roi": true_global_roi,
        "target_roi_benchmark": 4.0,
        "acct_profit_before_ads_usd": round(acct_profit_before_ads, 2),
        "net_desk_profit_usd": net_desk_profit,
        "net_desk_cashflow_usd": net_desk_cashflow,
    }


def compute_payment_gateway_baselines(reg: DynamicRegistry, site_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Aggregate payment-channel success & card-decline baselines across BOTH `BOUND_VERIFIED` and `LEGACY_UNBOUND` orders (`三用 #3`)."""
    where_sql = "WHERE is_internal_test = 0"
    params: list[Any] = []
    if site_ids is not None:
        if not site_ids:
            return []
        where_sql += f" AND site_id IN ({','.join('?' * len(site_ids))})"
        params.extend(site_ids)

    rows = reg.con.execute(
        f"""
        SELECT COALESCE(payment_channel, 'REPAY_CARD') AS channel_code,
               COUNT(*) AS total_attempts,
               SUM(CASE WHEN payment_status = 'PAID' THEN 1 ELSE 0 END) AS paid_cnt,
               SUM(CASE WHEN payment_status <> 'PAID' THEN 1 ELSE 0 END) AS declined_cnt,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN gross_paid_usd ELSE 0 END), 0) AS paid_usd,
               SUM(CASE WHEN COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'LEGACY_UNBOUND' THEN 1 ELSE 0 END) AS legacy_orders_cnt
        FROM unified_orders
        {where_sql}
        GROUP BY COALESCE(payment_channel, 'REPAY_CARD')
        ORDER BY total_attempts DESC
        """,
        params,
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        tot = int(r["total_attempts"] or 0)
        paid = int(r["paid_cnt"] or 0)
        dec = int(r["declined_cnt"] or 0)
        ch_meta = reg.get_payment_channel(str(r["channel_code"]))
        out.append(
            {
                "channel_code": r["channel_code"],
                "channel_name_cn": ch_meta.get("channel_name_cn") or r["channel_code"],
                "total_attempts": tot,
                "paid_cnt": paid,
                "declined_cnt": dec,
                "success_rate_pct": round(paid * 100.0 / tot, 1) if tot > 0 else 0.0,
                "decline_rate_pct": round(dec * 100.0 / tot, 1) if tot > 0 else 0.0,
                "paid_usd": round(float(r["paid_usd"] or 0.0), 2),
                "legacy_orders_cnt": int(r["legacy_orders_cnt"] or 0),
            }
        )
    return out


_SKU_PREFIX_NUM = re.compile(r"^([A-Z]+)(\d+)$")


def inspect_sku_catalog_anomalies(
    reg: DynamicRegistry,
    country_code: str = "US",
    basis_key_override: str | None = None,
) -> list[dict[str, Any]]:
    """Inspect all SKUs using global `active_cogs_basis_key` + per-SKU `preferred_cost_key` override."""
    fx = reg.get_float("fx_usd_cny", 6.67)
    warn_margin_pct = reg.get_float("sku_low_margin_warn_pct", 0.32)
    default_fee = float(reg.get_payment_channel("REPAY_CARD").get("fee_rate") or 0.12)
    c_rule = reg.get_country_rule(country_code)
    ship_per_order = float(c_rule.get("shipping_cost_usd") or 55.0)
    # Typical US parcel amortizes shipping across ~2 boxes (customer also pays $55 shipping on standalone 1-box order)
    net_ship_drag_per_box = round(max(0.0, ship_per_order - 55.0) / 2.0, 2)
    global_basis = basis_key_override or str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")

    rows = [dict(r) for r in reg.con.execute("SELECT * FROM sku_catalog_margins ORDER BY is_manual_pinned DESC, sku_code").fetchall()]
    by_family: dict[str, list[dict[str, Any]]] = {}
    enriched: list[dict[str, Any]] = []

    for r in rows:
        tiers = parse_cost_tiers(r)
        eff_cny, eff_key = resolve_sku_effective_cost_cny(r, global_basis)
        eff_usd = round(eff_cny / max(0.01, fx), 2) if eff_cny > 0 else 0.0
        retail = round(float(r["retail_price_usd"] or 0.0), 2)
        retail_cny = round(retail * fx, 2)
        has_retail = retail > 0
        has_cost = eff_cny > 0

        if has_retail and has_cost:
            est_unit_net_profit = round(retail * (1.0 - default_fee) - eff_usd - net_ship_drag_per_box, 2)
            est_unit_net_profit_cny = round(est_unit_net_profit * fx, 2)
            net_margin_pct = round(est_unit_net_profit / retail, 4)
            low_margin_warn = net_margin_pct < warn_margin_pct
            pricing_status = "READY"
        elif not has_retail:
            est_unit_net_profit = 0.0
            est_unit_net_profit_cny = 0.0
            net_margin_pct = 0.0
            low_margin_warn = False
            pricing_status = "UNPRICED_RETAIL"
        else:
            est_unit_net_profit = 0.0
            est_unit_net_profit_cny = 0.0
            net_margin_pct = 0.0
            low_margin_warn = False
            pricing_status = "UNPRICED_COST"

        cost_100_usd = round(float(r["cost_100box_cny"] or eff_cny) / max(0.01, fx), 2) if has_cost else 0.0
        full_name = (
            str(r.get("product_full_name") or "").strip()
            or str(r.get("product_name_en") or "").strip()
            or str(r.get("product_name_cn") or "").strip()
            or r["sku_code"]
        )

        r["product_full_name"] = full_name
        r["fx_usd_cny"] = round(fx, 4)
        r["cost_currency"] = str(r.get("cost_currency") or "CNY").upper()
        r["retail_currency"] = str(r.get("retail_currency") or "USD").upper()
        r["has_retail_price"] = has_retail
        r["has_cost_price"] = has_cost
        r["pricing_status"] = pricing_status
        r["retail_price_usd"] = retail
        r["retail_price_cny"] = retail_cny
        r["cost_tiers"] = tiers
        r["cost_tiers_usd"] = {k: round(v / max(0.01, fx), 2) for k, v in tiers.items()}
        r["effective_basis_key"] = eff_key
        r["effective_basis_label"] = format_cost_key_label(eff_key)
        r["is_sku_override"] = bool((r.get("preferred_cost_key") or "").strip() and str(r.get("preferred_cost_key")).upper() != "FOLLOW_GLOBAL")
        r["effective_cost_cny"] = round(eff_cny, 2)
        r["effective_cost_usd"] = eff_usd
        r["cost_100box_usd"] = cost_100_usd
        r["est_unit_net_profit_usd"] = est_unit_net_profit
        r["est_unit_net_profit_cny"] = est_unit_net_profit_cny
        r["net_margin_pct"] = net_margin_pct
        r["low_margin_warning"] = low_margin_warn
        r["external_market_heat"] = str(r.get("external_market_heat") or "NORMAL").upper()
        r["is_manual_pinned"] = bool(r.get("is_manual_pinned"))
        r["detected_warnings"] = []

        if has_retail and has_cost and low_margin_warn:
            r["detected_warnings"].append(
                f"低毛利预警（按{format_cost_key_label(eff_key)}扣通道费后净毛利率 {net_margin_pct*100:.1f}% < {warn_margin_pct*100:.0f}%）"
            )
        m = _SKU_PREFIX_NUM.match(r["sku_code"].upper())
        if m and has_retail and has_cost:
            r["_family"], r["_spec_num"] = m.group(1), int(m.group(2))
            by_family.setdefault(m.group(1), []).append(r)
        enriched.append(r)

    for _, items in by_family.items():
        items.sort(key=lambda x: x["_spec_num"])
        for i in range(1, len(items)):
            lo, hi = items[i - 1], items[i]
            price_diff = hi["retail_price_usd"] - lo["retail_price_usd"]
            cost_diff = hi["effective_cost_usd"] - lo["effective_cost_usd"]
            if price_diff < 0:
                hi["detected_warnings"].append(
                    f"规格倒挂（{hi['sku_code']} 售价 ${hi['retail_price_usd']:g} 低于 {lo['sku_code']} ${lo['retail_price_usd']:g}）"
                )
                lo["detected_warnings"].append(
                    f"规格倒挂（{lo['sku_code']} 售价高于高规格 {hi['sku_code']}）"
                )
            elif price_diff == 0 or (cost_diff > 0 and price_diff < cost_diff * 0.85):
                hi["detected_warnings"].append(
                    f"阶梯定价偏低（{hi['sku_code']} 仅比 {lo['sku_code']} 贵 ${price_diff:g}，但货本贵 ${cost_diff:.2f}）"
                )

    for r in enriched:
        r.pop("_family", None)
        r.pop("_spec_num", None)
        tag = " | ".join(r["detected_warnings"]) if r["detected_warnings"] else r.get("pricing_warning_tag") or ""
        r["pricing_warning_tag"] = tag
    return enriched


def compute_company_scaling_roas_sandbox(
    reg: DynamicRegistry,
    *,
    monthly_fixed_cost_usd: float | None = None,
    monthly_ad_spend_usd: float | None = None,
    current_roas: float | None = None,
    new_hire_monthly_cny: float | None = None,
    aov_override_usd: float | None = None,
    country_code: str = "US",
    site_ids: list[str] | None = None,
    basis_key_override: str | None = None,
    dual_roi_cache: dict[str, Any] | None = None,
    be_cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Company-Level Overhead Breakeven ROAS, 1.5x–5x Budget Scaling Floor Table, Hiring Seat ROI Translator
    & 12-Month New-Site Cold-Start Capital Reserve Simulator (grounded in real Ad Brain SKU COGS & payment fees).
    """
    fx = max(0.1, reg.get_float("fx_usd_cny", 6.66))
    be = be_cache if (be_cache is not None and not basis_key_override) else dynamic_breakeven_cpa(reg, country_code=country_code, basis_key_override=basis_key_override)
    dual = dual_roi_cache if dual_roi_cache is not None else compute_dual_roi_ledger(reg, site_ids)

    aov_usd = round(float(aov_override_usd), 2) if (aov_override_usd and aov_override_usd > 0) else round(float(be["avg_aov_usd"] or 330.0), 2)
    panel_be_cpa = max(10.0, float(be["breakeven_cpa_usd"] or 110.0))
    roas_be = round(max(1.05, aov_usd / panel_be_cpa), 2)
    effective_gm_pct = round(1.0 / roas_be, 4)

    persisted_fixed = max(0.0, reg.get_float("executive_monthly_fixed_cost_usd", 4500.0))
    fixed_usd = round(max(0.0, float(monthly_fixed_cost_usd)) if monthly_fixed_cost_usd is not None else persisted_fixed, 2)

    persisted_seat_cny = max(1000.0, reg.get_float("executive_seat_monthly_cost_cny", 15000.0))
    seat_cny = round(max(1000.0, float(new_hire_monthly_cny)) if new_hire_monthly_cny is not None else persisted_seat_cny, 2)
    seat_usd = round(seat_cny / fx, 2)

    # Derive live 30d operable spend & ROAS when not explicitly overridden
    start_30d, _ = pt_date_range(30)
    sp_30d_row = reg.con.execute(
        """
        SELECT COALESCE(SUM(v.spend_usd), 0) AS sp
        FROM v_ad_canonical_latest v
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
        LEFT JOIN sites s ON s.site_id = v.site_id
        WHERE COALESCE(v.settlement_date_pt, v.report_end_date) >= ?
          AND COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
          AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
        """,
        (start_30d,),
    ).fetchone()
    emp_30d_spend = float(sp_30d_row["sp"] or 0.0) if sp_30d_row else 0.0
    if monthly_ad_spend_usd is not None and float(monthly_ad_spend_usd) > 0:
        spend_m = round(float(monthly_ad_spend_usd), 2)
        spend_source = "MANUAL_SIMULATION"
    elif emp_30d_spend >= 1500.0:
        spend_m = round(emp_30d_spend, 2)
        spend_source = "EMPIRICAL_30D_OPERABLE"
    else:
        active_sites = reg.list_sites(active_only=True)
        cap_sum = sum(float(s.get("daily_budget_cap_usd") or 250.0) for s in active_sites if is_asset_operable("ACTIVE", s.get("site_status") or "ACTIVE"))
        spend_m = round(max(6000.0, cap_sum * 30.0 * 0.65), 2)
        spend_source = "SITE_CAP_PROJECTION"

    emp_roas = dual.get("partial_active_roi") if isinstance(dual, dict) else None
    if current_roas is not None and float(current_roas) > 0:
        cur_r = round(float(current_roas), 2)
        roas_source = "MANUAL_SIMULATION"
    elif emp_roas and float(emp_roas) > 0:
        cur_r = round(float(emp_roas), 2)
        roas_source = "LIVE_ACTIVE_LEDGER"
    else:
        cur_r = round(max(2.5, roas_be * 1.35), 2)
        roas_source = "BENCHMARK_DEFAULT"

    # 1. Company Full-Cost Breakeven ROAS: ROAS_CoBE(S) = ROAS_BE * (1 + Fixed_USD / S)
    company_be_roas = round(roas_be * (1.0 + (fixed_usd / max(1.0, spend_m))), 2)
    ad_contribution_usd = round(spend_m * ((cur_r / roas_be) - 1.0), 2)
    company_net_profit_usd = round(ad_contribution_usd - fixed_usd, 2)

    # 2. 1.5x / 2x / 3x / 5x Scaling Floor Table
    scaling_table: list[dict[str, Any]] = []
    for mult in (1.5, 2.0, 3.0, 5.0):
        scaled_s = round(spend_m * mult, 2)
        zero_loss_roas = round(roas_be * (1.0 + (fixed_usd / max(1.0, scaled_s))), 2)
        if cur_r > roas_be:
            keep_profit_roas = round(roas_be * (1.0 + ((cur_r / roas_be) - 1.0) / mult), 2)
            allowed_drop_pct = round(max(0.0, (cur_r - keep_profit_roas) * 100.0 / cur_r), 1)
        else:
            keep_profit_roas = zero_loss_roas
            allowed_drop_pct = 0.0
        proj_profit_hold_r = round(scaled_s * ((cur_r / roas_be) - 1.0) - fixed_usd, 2)
        scaling_table.append(
            {
                "multiplier": mult,
                "label": f"{mult:g}x 扩量",
                "scaled_monthly_spend_usd": scaled_s,
                "scaled_daily_spend_usd": round(scaled_s / 30.0, 2),
                "keep_current_profit_min_roas": keep_profit_roas,
                "company_zero_loss_min_roas": zero_loss_roas,
                "allowed_roas_drop_pct": allowed_drop_pct,
                "projected_net_profit_if_roas_holds_usd": proj_profit_hold_r,
            }
        )

    # 3. Hiring / Fixed-Seat ROI Translator
    pre_hire_cov = round(ad_contribution_usd / max(1.0, fixed_usd), 2) if fixed_usd > 0 else 99.0
    post_hire_cov = round(ad_contribution_usd / max(1.0, fixed_usd + seat_usd), 2)
    if cur_r > roas_be:
        inc_monthly_spend = round(seat_usd / ((cur_r / roas_be) - 1.0), 2)
        inc_daily_spend = round(inc_monthly_spend / 30.0, 2)
        inc_orders = int(math.ceil((inc_monthly_spend * cur_r) / max(1.0, aov_usd)))
        can_hire = pre_hire_cov >= 1.5 and post_hire_cov >= 1.2
        hire_verdict_cn = (
            f"🟢 财务安全垫充足（加人前广告毛利覆盖固定开支 {pre_hire_cov:.2f}x >= 1.5x，加人后 {post_hire_cov:.2f}x >= 1.2x）："
            f"按当前 ROAS {cur_r:.2f}，新投手每月只需跑出 ${inc_monthly_spend:,.0f} 达标消耗（日均 ${inc_daily_spend:,.0f} · 约 {inc_orders} 单）即可完全养活工位。"
            if can_hire
            else f"🟡 建议先提效再扩编（当前广告毛利覆盖比 {pre_hire_cov:.2f}x，加人后降至 {post_hire_cov:.2f}x < 1.2x 安全线）："
            f"若强行扩招 ¥{seat_cny:,.0f}/月工位，需额外净增 ${inc_monthly_spend:,.0f}/月有效消耗（约 {inc_orders} 单）才不摊薄公司净利。"
        )
    else:
        inc_monthly_spend = None
        inc_daily_spend = None
        inc_orders = None
        can_hire = False
        hire_verdict_cn = f"🔴 当前 ROAS ({cur_r:.2f}) 尚未跑过单品盈亏平衡点 ({roas_be:.2f})，每多烧 1 美元都在亏毛利，严禁在跑通正毛利赢家前盲目加人！"

    # 4. 12-Month New-Site Cold-Start Capital Reserve Simulator (探测 -> 调优 -> 放量)
    cum_cash = 0.0
    min_cum_cash = 0.0
    payback_month: int | None = None
    monthly_curve: list[dict[str, Any]] = []
    site_fixed_share = round(min(1200.0, fixed_usd * 0.20), 2)
    for m_idx in range(1, 13):
        if m_idx <= 2:
            stage_cn, d_sp, m_roas = "探测测图期", 80.0, round(roas_be * 0.72, 2)
        elif m_idx <= 4:
            stage_cn, d_sp, m_roas = "赢家验证期", 165.0, round(roas_be * 1.08, 2)
        else:
            stage_cn, d_sp, m_roas = "CBO稳产放量期", 320.0, round(max(cur_r, roas_be * 1.35), 2)
        m_sp = round(d_sp * 30.0, 2)
        m_net = round(m_sp * ((m_roas / roas_be) - 1.0) - site_fixed_share, 2)
        prev_cum = cum_cash
        cum_cash = round(cum_cash + m_net, 2)
        min_cum_cash = min(min_cum_cash, cum_cash)
        if payback_month is None and m_idx > 2 and prev_cum < 0 and cum_cash >= 0:
            payback_month = m_idx
        monthly_curve.append(
            {
                "month": m_idx,
                "stage_cn": stage_cn,
                "monthly_spend_usd": m_sp,
                "assumed_roas": m_roas,
                "monthly_net_usd": m_net,
                "cumulative_net_usd": cum_cash,
            }
        )
    max_drawdown_usd = round(abs(min_cum_cash), 2)
    working_cap_buffer_usd = round(80.0 * 30.0 * 1.5, 2)
    recommended_capital_usd = round(max_drawdown_usd + working_cap_buffer_usd, 2)

    return {
        "country_code": country_code,
        "fx_usd_cny": round(fx, 4),
        "active_cogs_basis_key": be["active_cogs_basis_key"],
        "active_cogs_basis_label": be["active_cogs_basis_label"],
        "aov_usd": aov_usd,
        "breakeven_cpa_usd": round(panel_be_cpa, 2),
        "effective_contribution_margin_pct": round(effective_gm_pct * 100.0, 1),
        "product_breakeven_roas": roas_be,
        "monthly_fixed_cost_usd": fixed_usd,
        "monthly_fixed_cost_cny": round(fixed_usd * fx, 0),
        "monthly_ad_spend_usd": spend_m,
        "daily_ad_spend_usd": round(spend_m / 30.0, 2),
        "spend_source": spend_source,
        "current_roas": cur_r,
        "roas_source": roas_source,
        "company_breakeven_roas": company_be_roas,
        "ad_gross_contribution_monthly_usd": ad_contribution_usd,
        "company_net_profit_monthly_usd": company_net_profit_usd,
        "company_net_profit_monthly_cny": round(company_net_profit_usd * fx, 0),
        "scaling_table": scaling_table,
        "hiring_translator": {
            "new_hire_monthly_cny": seat_cny,
            "new_hire_monthly_usd": seat_usd,
            "pre_hire_coverage_ratio": pre_hire_cov,
            "post_hire_coverage_ratio": post_hire_cov,
            "incremental_monthly_spend_usd": inc_monthly_spend,
            "incremental_daily_spend_usd": inc_daily_spend,
            "incremental_monthly_orders_needed": inc_orders,
            "ready_to_hire": can_hire,
            "verdict_cn": hire_verdict_cn,
        },
        "cold_start_reserve": {
            "max_cumulative_drawdown_usd": max_drawdown_usd,
            "working_capital_buffer_usd": working_cap_buffer_usd,
            "recommended_startup_capital_usd": recommended_capital_usd,
            "recommended_startup_capital_cny": round(recommended_capital_usd * fx, 0),
            "estimated_payback_month": payback_month,
            "monthly_curve": monthly_curve,
        },
    }


def recalculate_fallback_orders_costs(reg: DynamicRegistry) -> dict[str, Any]:
    """P3-4 ADMIN-only action: recalculate ONLY historical orders that previously fell back to `0.375` COGS estimation.

    Orders whose original snapshot already locked real catalog SKU costs (non-fallback) are strictly untouched!
    """
    con = reg.con
    fx = reg.get_float("fx_usd_cny", 6.66)
    active_basis = str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")

    rows = con.execute(
        """
        SELECT order_id, country_code, payment_channel, gross_paid_usd, items_json,
               snapshot_fx_rate, cogs_basis_key_used, snapshot_cogs_usd, cogs_100box_usd, shipping_cost_usd,
               acct_net_profit_usd, cash_net_profit_usd
        FROM unified_orders
        WHERE is_internal_test = 0 AND payment_status = 'PAID'
        """
    ).fetchall()
    sku_rows_cache = {
        r["sku_code"].upper(): dict(r)
        for r in con.execute(
            "SELECT sku_code, retail_price_usd, cost_1box_cny, cost_50box_cny, cost_100box_cny, cost_custom_cny, cost_tiers_json, preferred_cost_key FROM sku_catalog_margins"
        ).fetchall()
    }

    scanned = len(rows)
    recalculated_ids: list[str] = []
    skipped_locked = 0
    delta_acct_profit = 0.0

    try:
        for r in rows:
            oid = str(r["order_id"])
            basis_old = str(r["cogs_basis_key_used"] or "").strip()
            old_fx = float(r["snapshot_fx_rate"] or fx or 6.66)
            old_cogs = float(r["snapshot_cogs_usd"] if r["snapshot_cogs_usd"] is not None else (r["cogs_100box_usd"] or 0.0))
            try:
                items = json.loads(r["items_json"] or "[]")
                if not isinstance(items, list):
                    items = []
            except ValueError:
                items = []

            raw_items_gross = 0.0
            for it in items:
                if not isinstance(it, dict):
                    continue
                try:
                    raw_items_gross += float(it.get("price") or 0.0) * float(it.get("qty") or 1.0)
                except (TypeError, ValueError):
                    pass
            est_375_full = round(raw_items_gross * 0.375, 2)
            is_explicit_fallback = (not basis_old) or ("FALLBACK" in basis_old.upper())
            # Guard against genuine locked catalog orders whose real SKU cost happens to sit within $0.60 of 37.5%:
            # Only treat a legacy-labeled order matching 37.5% as fallback if its real catalog COGS at old_fx differs!
            is_legacy_375_fallback = False
            if not is_explicit_fallback and raw_items_gross > 0 and abs(old_cogs - est_375_full) <= 0.60:
                cur_cogs_at_old_fx, cur_basis_check = compute_items_cogs_usd(
                    con, items, old_fx, global_basis_key=basis_old or active_basis, sku_rows_cache=sku_rows_cache
                )
                if "FALLBACK" not in cur_basis_check.upper() and abs(old_cogs - cur_cogs_at_old_fx) > 0.60:
                    is_legacy_375_fallback = True
            if not (is_explicit_fallback or is_legacy_375_fallback):
                skipped_locked += 1
                continue

            # Preserve frozen historical `shipping_cost_usd` (Iron Law #4: never retroactively overwrite order shipping!)
            frozen_ship = float(r["shipping_cost_usd"]) if r["shipping_cost_usd"] is not None else None
            new_fin = compute_order_profits(
                reg,
                items=items,
                gross_paid_usd=float(r["gross_paid_usd"] or 0.0),
                country_code=str(r["country_code"] or "US"),
                payment_channel=str(r["payment_channel"] or "REPAY_CARD"),
                snapshot_fx_rate=fx,
                shipping_cost_override=frozen_ship,
                cogs_basis_key_override=active_basis,
                sku_rows_cache=sku_rows_cache,
            )
            old_acct = float(r["acct_net_profit_usd"] or 0.0)
            con.execute(
                """
                UPDATE unified_orders
                SET snapshot_fx_rate = ?,
                    cogs_basis_key_used = ?,
                    snapshot_cogs_usd = ?,
                    cogs_100box_usd = ?,
                    shipping_cost_usd = ?,
                    acct_net_profit_usd = ?,
                    cash_net_profit_usd = ?
                WHERE order_id = ?
                """,
                (
                    new_fin["snapshot_fx_rate"],
                    new_fin["cogs_basis_key_used"],
                    new_fin["snapshot_cogs_usd"],
                    new_fin["cogs_100box_usd"],
                    new_fin["shipping_cost_usd"],
                    new_fin["acct_net_profit_usd"],
                    new_fin["cash_net_profit_usd"],
                    oid,
                ),
            )
            recalculated_ids.append(oid)
            delta_acct_profit += float(new_fin["acct_net_profit_usd"]) - old_acct

        con.commit()
    except Exception:
        con.rollback()
        raise
    return {
        "ok": True,
        "scanned_orders_cnt": scanned,
        "recalculated_orders_cnt": len(recalculated_ids),
        "skipped_locked_orders_cnt": skipped_locked,
        "fx_usd_cny": round(fx, 4),
        "active_cogs_basis_key": active_basis,
        "delta_acct_profit_usd": round(delta_acct_profit, 2),
        "updated_order_ids": recalculated_ids[:50],
    }
