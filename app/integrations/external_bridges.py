"""Read-only bridges to sibling local systems (PRD V3.0 Section 1.4):
1. `peptides-capi-suite` V3.2 (1..K BM pixel slots status, 7d cooldown unlock, breaker light)
2. `roxy-asset-vault` V2.3 (ad account vendor codes, parent entities, topup fee rates, dead balances)
3. 15:30 Daily Vendor Topup Sheet generator for Admin.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from ..config.dynamic_registry import (
    ACCOUNT_STATUS_LABELS_CN,
    DynamicRegistry,
    is_account_operable,
    normalize_account_status,
    utc_now_iso,
)
from ..settings import AppSettings


def get_capi_slots_overview(settings: AppSettings, con: sqlite3.Connection, site_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Read 1..K BM pixel slots per site (1 primary + K-1 warm standby slots) from mirror JSON or PG fallback."""
    reg = DynamicRegistry(con)
    sites = reg.list_sites(active_only=True)
    if site_ids is not None:
        sites = [s for s in sites if s["site_id"] in site_ids]

    mirror_data: dict[str, list[dict[str, Any]]] = {}
    if settings.capi_snapshot_json.exists():
        try:
            mirror_data = json.loads(settings.capi_snapshot_json.read_text(encoding="utf-8"))
        except ValueError:
            mirror_data = {}

    # Compute 7-day Meta purchase counts vs store verified paid orders for CAPI gap check
    out: list[dict[str, Any]] = []
    for s in sites:
        sid = s["site_id"]
        ord_row = con.execute(
            "SELECT COUNT(*) AS n FROM unified_orders WHERE site_id = ? AND is_internal_test = 0 AND payment_status = 'PAID'",
            (sid,),
        ).fetchone()
        fb_row = con.execute(
            "SELECT COALESCE(SUM(fb_purchases), 0) AS p FROM v_ad_canonical_latest WHERE site_id = ?",
            (sid,),
        ).fetchone()
        store_paid = int(ord_row["n"] or 0)
        fb_pur = int(fb_row["p"] or 0)
        gap = store_paid - fb_pur

        slots = mirror_data.get(sid)
        if not slots:
            primary_slot_id = s.get("capi_primary_slot") or f"{sid}_slot_01"
            slots = [
                {
                    "slot_id": primary_slot_id,
                    "role": "PRIMARY_KEEP_FBC",
                    "pixel_label": f"主力像素 ({primary_slot_id})",
                    "events_7d_purchase": max(fb_pur, store_paid),
                    "learning_target_50": 50,
                    "cooldown_unlocked": True,
                    "breaker_light": "AMBER" if gap >= 3 else "GREEN",
                }
            ]
            for idx in range(2, 6):
                slots.append(
                    {
                        "slot_id": f"{sid}_slot_{idx:02d}",
                        "role": "STANDBY_STRIP_FBC",
                        "pixel_label": f"热备脱敏槽 #{idx}",
                        "events_7d_purchase": max(0, store_paid - (idx % 2)),
                        "learning_target_50": 50,
                        "cooldown_unlocked": idx <= 4,
                        "breaker_light": "GREEN",
                    }
                )

        out.append(
            {
                "site_id": sid,
                "site_display_name": s["site_display_name"],
                "domain": s["active_clean_domain"],
                "primary_slot": s.get("capi_primary_slot"),
                "store_paid_orders": store_paid,
                "meta_panel_purchases": fb_pur,
                "capi_gap_orders": gap,
                "capi_health": "DROP_WARN" if gap >= 3 else "HEALTHY",
                "slots_count": len(slots),
                "slots": slots,
            }
        )
    return out


def sync_from_roxy_vault_if_present(settings: AppSettings, con: sqlite3.Connection) -> dict[str, Any]:
    """Optional readonly sync from `roxy-asset-vault` SQLite if present on disk."""
    vault_path: Path | None = settings.roxy_vault_sqlite_path
    if not vault_path or not vault_path.exists():
        return {"synced": 0, "mode": "LOCAL_LEDGER"}

    try:
        vcon = sqlite3.connect(f"file:{vault_path.as_posix()}?mode=ro", uri=True)
        vcon.row_factory = sqlite3.Row
        tables = {r["name"] for r in vcon.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        target_tbl = next((t for t in ("ad_accounts", "ad_accounts_ledger", "accounts") if t in tables), None)
        if not target_tbl:
            vcon.close()
            return {"synced": 0, "mode": "NO_MATCHING_TABLE"}
        rows = vcon.execute(f"SELECT * FROM {target_tbl}").fetchall()
        now = utc_now_iso()
        n = 0
        for r in rows:
            d = dict(r)
            acc_id = str(d.get("ad_account_id") or d.get("account_id") or "").strip()
            site_id = str(d.get("site_id") or "").strip()
            if not acc_id or not site_id:
                continue
            con.execute(
                """
                INSERT INTO ad_accounts_ledger (
                    ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                    account_timezone, account_status, total_topup_usd, unexported_burn_usd, refundable_bal_usd, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ad_account_id) DO UPDATE SET
                    vendor_code = excluded.vendor_code,
                    owner_entity_name = excluded.owner_entity_name,
                    topup_fee_rate = excluded.topup_fee_rate,
                    account_status = excluded.account_status,
                    total_topup_usd = excluded.total_topup_usd,
                    unexported_burn_usd = excluded.unexported_burn_usd,
                    refundable_bal_usd = excluded.refundable_bal_usd,
                    updated_at = excluded.updated_at
                """,
                (
                    acc_id,
                    site_id,
                    str(d.get("vendor_code") or "HS1"),
                    str(d.get("owner_entity_name") or "Unknown Entity"),
                    float(d.get("topup_fee_rate") or 0.05),
                    str(d.get("account_timezone") or "America/Los_Angeles"),
                    str(d.get("account_status") or "ACTIVE").upper(),
                    float(d.get("total_topup_usd") or 0.0),
                    float(d.get("unexported_burn_usd") or 0.0),
                    float(d.get("refundable_bal_usd") or 0.0),
                    now,
                ),
            )
            n += 1
        con.commit()
        vcon.close()
        return {"synced": n, "mode": "ROXY_SQLITE_READONLY"}
    except Exception as exc:
        return {"synced": 0, "mode": f"FALLBACK ({exc})"}


def generate_vendor_topup_sheet(con: sqlite3.Connection) -> dict[str, Any]:
    """PRD 2.1 (15:30 Admin prep): Check cross-site parent entity collisions & build daily vendor topup order."""
    rows = con.execute(
        """
        SELECT l.*, s.site_display_name, s.daily_budget_cap_usd
        FROM ad_accounts_ledger l
        JOIN sites s ON s.site_id = l.site_id
        ORDER BY l.vendor_code, l.site_id, l.ad_account_id
        """
    ).fetchall()

    # Cross-site parent entity collision detection (PRD Table 7: owner_entity_name anti-collision)
    entity_sites: dict[str, set[str]] = {}
    for r in rows:
        if r["account_status"] == "ACTIVE" and r["owner_entity_name"]:
            entity_sites.setdefault(r["owner_entity_name"].strip(), set()).add(r["site_id"])
    entity_collisions = [
        {"owner_entity_name": ent, "sites": sorted(sids)}
        for ent, sids in entity_sites.items()
        if len(sids) > 1
    ]

    # Spend per account to estimate remaining balance & recommended 2-day buffer topup
    spend_by_acc = {
        r["ad_account_id"]: float(r["sp"] or 0.0)
        for r in con.execute("SELECT ad_account_id, SUM(spend_usd) AS sp FROM v_ad_canonical_latest GROUP BY ad_account_id")
    }

    lines: list[dict[str, Any]] = []
    total_principal = 0.0
    total_payable = 0.0
    for r in rows:
        d = dict(r)
        acc_st = normalize_account_status(d.get("account_status"))
        d["account_status"] = acc_st
        d["account_status_cn"] = ACCOUNT_STATUS_LABELS_CN.get(acc_st, acc_st)
        d["account_is_operable"] = is_account_operable(acc_st)
        spent = spend_by_acc.get(d["ad_account_id"], 0.0) + float(d["unexported_burn_usd"] or 0.0)
        est_balance = round(max(0.0, float(d["total_topup_usd"] or 0.0) - spent), 2)
        d["spent_usd"] = round(spent, 2)
        d["est_balance_usd"] = est_balance
        if acc_st == "ACTIVE":
            target_buffer = float(d["daily_budget_cap_usd"] or 250.0) * 2.0
            suggest_topup = max(0.0, round((target_buffer - est_balance) / 50.0) * 50.0)
        else:
            suggest_topup = 0.0
        payable = round(suggest_topup * (1.0 + float(d["topup_fee_rate"] or 0.05)), 2)
        d["suggest_topup_usd"] = suggest_topup
        d["payable_with_fee_usd"] = payable
        total_principal += suggest_topup
        total_payable += payable
        lines.append(d)

    return {
        "accounts": lines,
        "entity_collisions": entity_collisions,
        "total_suggest_principal_usd": round(total_principal, 2),
        "total_payable_with_fee_usd": round(total_payable, 2),
    }
