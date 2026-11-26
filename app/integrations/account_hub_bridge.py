"""External Unified Account Management System Bridge (`app/integrations/account_hub_bridge.py`).
Iron Law #1 Compliant: Strictly communicates ONLY with internal Unified Account Hub (`ACCOUNT_HUB_BASE_URL`),
never with any official ad platform API.
- Periodically (every `ACCOUNT_HUB_AUTO_SYNC_MINUTES`) or manually pulls buyer-assigned ad accounts
  and idempotently upserts them into `ad_accounts_ledger` with cursor tracking in `external_sync_cursors`.
- Gracefully falls back to local `ad_accounts_ledger` when `ACCOUNT_HUB_BASE_URL` is unconfigured.
- Enforces strict RBAC scoping for `GET /api/ad-accounts/available` and mandatory `ad_account_id`
  site + buyer ownership validation on `POST /api/csv/upload`.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

import httpx

from ..ai.llm_router import mask_api_key
from ..config.dynamic_registry import (
    ACCOUNT_STATUS_LABELS_CN,
    OPERABLE_ACCOUNT_STATUSES,
    DynamicRegistry,
    normalize_account_status,
    utc_now_iso,
)
from ..settings import AppSettings


def _load_integrations_runtime(settings: AppSettings) -> dict[str, Any]:
    p = settings.integrations_runtime_path.resolve()
    if not p.is_relative_to(settings.data_dir.resolve()):
        return {}
    if not p.exists():
        return {}
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except (ValueError, OSError):
        return {}


def _save_integrations_runtime(settings: AppSettings, updates: dict[str, Any]) -> dict[str, Any]:
    p = settings.integrations_runtime_path.resolve()
    base_dir = settings.data_dir.resolve()
    if not p.is_relative_to(base_dir):
        raise ValueError("配置文件路径越界，已拦截写入")
    cur = _load_integrations_runtime(settings)
    cur.update(updates)
    cur["updated_at"] = utc_now_iso()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    return cur


def load_account_hub_config(settings: AppSettings) -> dict[str, Any]:
    saved = _load_integrations_runtime(settings).get("account_hub") or {}
    if not isinstance(saved, dict):
        saved = {}
    base_url = str(saved.get("base_url") if saved.get("base_url") is not None else settings.account_hub_base_url).strip().rstrip("/")
    api_key = str(saved.get("api_key") if saved.get("api_key") is not None else settings.account_hub_api_key).strip()
    try:
        interval = max(5, int(saved.get("auto_sync_minutes") or settings.account_hub_auto_sync_minutes or 30))
    except (TypeError, ValueError):
        interval = 30
    return {
        "base_url": base_url,
        "api_key": api_key,
        "auto_sync_minutes": interval,
        "updated_at": str(saved.get("updated_at") or ""),
    }


def save_account_hub_config(settings: AppSettings, payload: dict[str, Any]) -> dict[str, Any]:
    cur = load_account_hub_config(settings)
    if "base_url" in payload and payload["base_url"] is not None:
        cur["base_url"] = str(payload["base_url"]).strip().rstrip("/")
    if payload.get("clear_key"):
        cur["api_key"] = ""
    elif "api_key" in payload and str(payload["api_key"]).strip():
        cur["api_key"] = str(payload["api_key"]).strip()
    if "auto_sync_minutes" in payload and payload["auto_sync_minutes"] is not None:
        try:
            cur["auto_sync_minutes"] = max(5, min(1440, int(payload["auto_sync_minutes"])))
        except (TypeError, ValueError):
            pass
    cur["updated_at"] = utc_now_iso()
    _save_integrations_runtime(settings, {"account_hub": cur})
    return get_account_hub_public_config(settings)


def get_account_hub_public_config(settings: AppSettings) -> dict[str, Any]:
    """Masked config view for TECH console (strictly zero financial fields)."""
    cfg = load_account_hub_config(settings)
    return {
        "configured": bool(cfg["base_url"]),
        "base_url": cfg["base_url"],
        "has_api_key": bool(cfg["api_key"]),
        "masked_api_key": mask_api_key(cfg["api_key"]),
        "auto_sync_minutes": cfg["auto_sync_minutes"],
        "updated_at": cfg["updated_at"],
    }


def _read_cursor(con: sqlite3.Connection, scope_key: str = "global") -> dict[str, Any]:
    row = con.execute(
        "SELECT cursor_token, last_sync_at, last_status_json FROM external_sync_cursors WHERE bridge_name = 'account_hub' AND scope_key = ?",
        (scope_key,),
    ).fetchone()
    if not row:
        return {"cursor_token": "", "last_sync_at": None, "last_status": {}}
    try:
        st = json.loads(row["last_status_json"] or "{}")
    except ValueError:
        st = {}
    return {
        "cursor_token": str(row["cursor_token"] or ""),
        "last_sync_at": row["last_sync_at"],
        "last_status": st if isinstance(st, dict) else {},
    }


def _write_cursor(
    con: sqlite3.Connection,
    *,
    scope_key: str,
    cursor_token: str,
    status_obj: dict[str, Any],
) -> None:
    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO external_sync_cursors (bridge_name, scope_key, cursor_token, last_sync_at, last_status_json)
        VALUES ('account_hub', ?, ?, ?, ?)
        ON CONFLICT(bridge_name, scope_key) DO UPDATE SET
            cursor_token = excluded.cursor_token,
            last_sync_at = excluded.last_sync_at,
            last_status_json = excluded.last_status_json
        """,
        (scope_key, cursor_token, now, json.dumps(status_obj, ensure_ascii=False)),
    )
    con.commit()


def sync_accounts_from_hub(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    site_id: str | None = None,
    trigger_source: str = "manual",
) -> dict[str, Any]:
    """Pull buyer-assigned ad accounts from external Account Hub into `ad_accounts_ledger`.
    Gracefully degrades to local `ad_accounts_ledger` when `ACCOUNT_HUB_BASE_URL` is unconfigured.
    """
    cfg = load_account_hub_config(settings)
    scope_key = (site_id or "global").strip() or "global"
    now = utc_now_iso()

    if not cfg["base_url"]:
        local_cnt = int(
            con.execute(
                "SELECT COUNT(*) AS n FROM ad_accounts_ledger" + (" WHERE site_id = ?" if site_id else ""),
                ([site_id] if site_id else []),
            ).fetchone()["n"]
            or 0
        )
        status_obj = {
            "mode": "LOCAL_FALLBACK",
            "trigger_source": trigger_source,
            "synced_count": 0,
            "local_accounts_count": local_cnt,
            "message_cn": "未配置外部统一账号管理系统地址，已平滑读取本地已登记广告账户",
        }
        _write_cursor(con, scope_key=scope_key, cursor_token="", status_obj=status_obj)
        return {"ok": True, "configured": False, **status_obj, "synced_at": now}

    cur_state = _read_cursor(con, scope_key)
    cursor = cur_state["cursor_token"]
    headers = {"Accept": "application/json"}
    if cfg["api_key"]:
        headers["Authorization"] = f"Bearer {cfg['api_key']}"
        headers["x-api-key"] = cfg["api_key"]

    params: dict[str, str] = {}
    if site_id:
        params["site_id"] = site_id
    if cursor:
        params["cursor"] = cursor

    endpoint = f"{cfg['base_url']}/api/v1/ad-accounts"
    try:
        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            resp = client.get(endpoint, params=params, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        err_msg = f"外部统一账号系统连接失败：{type(exc).__name__}: {str(exc)[:180]}"
        status_obj = {
            "mode": "REMOTE_ERROR_FALLBACK",
            "trigger_source": trigger_source,
            "synced_count": 0,
            "error": err_msg,
        }
        _write_cursor(con, scope_key=scope_key, cursor_token=cursor, status_obj=status_obj)
        return {"ok": False, "configured": True, **status_obj, "synced_at": now}

    items = payload.get("accounts") if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
    if not isinstance(items, list):
        items = []
    next_cursor = str((payload.get("next_cursor") if isinstance(payload, dict) else "") or cursor)

    reg = DynamicRegistry(con)
    valid_sites = {s["site_id"]: s for s in reg.list_sites(active_only=False)}
    buyer_code_to_site: dict[str, str] = {}
    for s in valid_sites.values():
        bc = str(s.get("primary_buyer_code") or "").strip().upper()
        if bc and bc not in buyer_code_to_site:
            buyer_code_to_site[bc] = s["site_id"]
    uid_to_site: dict[str, str] = {}
    for r in con.execute(
        "SELECT user_id, site_id FROM site_buyer_assignments WHERE effective_to_gmt IS NULL ORDER BY assignment_id ASC"
    ).fetchall():
        uid_to_site.setdefault(str(r["user_id"]), str(r["site_id"]))

    upserted = 0
    skipped = 0
    for it in items:
        if not isinstance(it, dict):
            continue
        acc_id = str(it.get("ad_account_id") or it.get("account_id") or it.get("id") or "").strip()
        if not acc_id:
            skipped += 1
            continue
        target_sid = str(it.get("site_id") or "").strip()
        if target_sid not in valid_sites:
            bc = str(it.get("buyer_code") or "").strip().upper()
            uid = str(it.get("user_id") or "").strip()
            target_sid = buyer_code_to_site.get(bc) or uid_to_site.get(uid) or ""
        if target_sid not in valid_sites:
            skipped += 1
            continue

        acc_status = normalize_account_status(str(it.get("account_status") or it.get("status") or "ACTIVE"))
        acc_tz = str(it.get("account_timezone") or it.get("timezone") or "America/Los_Angeles").strip() or "America/Los_Angeles"
        vendor = str(it.get("vendor_code") or "HUB_SYNC").strip() or "HUB_SYNC"
        entity = str(it.get("owner_entity_name") or it.get("account_name") or valid_sites[target_sid].get("current_brand_name") or "AccountHub").strip()
        status_reason = str(it.get("status_reason") or "").strip() or None

        existing = con.execute("SELECT ad_account_id FROM ad_accounts_ledger WHERE ad_account_id = ?", (acc_id,)).fetchone()
        if existing:
            con.execute(
                """
                UPDATE ad_accounts_ledger
                SET site_id = ?, account_timezone = ?, account_status = ?,
                    status_reason = COALESCE(?, status_reason), updated_at = ?
                WHERE ad_account_id = ?
                """,
                (target_sid, acc_tz, acc_status, status_reason, now, acc_id),
            )
        else:
            con.execute(
                """
                INSERT INTO ad_accounts_ledger (
                    ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                    account_timezone, account_status, status_reason, updated_at
                ) VALUES (?, ?, ?, ?, 0.05, ?, ?, ?, ?)
                """,
                (acc_id, target_sid, vendor, entity, acc_tz, acc_status, status_reason, now),
            )
        upserted += 1

    con.commit()
    status_obj = {
        "mode": "REMOTE_SYNCED",
        "trigger_source": trigger_source,
        "synced_count": upserted,
        "skipped_count": skipped,
        "message_cn": f"已从统一账号管理系统同步 {upserted} 个广告账户",
    }
    _write_cursor(con, scope_key=scope_key, cursor_token=next_cursor, status_obj=status_obj)
    return {
        "ok": True,
        "configured": True,
        "next_cursor": next_cursor,
        "synced_at": now,
        **status_obj,
    }


def list_available_ad_accounts_for_user(
    con: sqlite3.Connection,
    user: dict[str, Any],
    *,
    site_id: str | None = None,
    include_non_operable: bool = False,
) -> dict[str, Any]:
    """Return RBAC-scoped, cost-sanitized ad accounts available to the current user for CSV upload binding."""
    role = str(user.get("role") or "BUYER").upper()
    allowed_sites = list(user.get("allowed_site_ids") or [])
    if role == "ADMIN":
        if site_id:
            target_sites = [site_id.strip()]
        else:
            target_sites = [r["site_id"] for r in con.execute("SELECT site_id FROM sites ORDER BY site_id").fetchall()]
    else:
        if site_id:
            sid = site_id.strip()
            if sid not in allowed_sites:
                raise PermissionError(f"无权查看或操作站点 {sid} 的广告账户")
            target_sites = [sid]
        else:
            target_sites = allowed_sites

    if not target_sites:
        return {"ok": True, "items": [], "accounts": [], "sync_cursor": _read_cursor(con, site_id or "global")}

    ph = ",".join("?" * len(target_sites))
    rows = con.execute(
        f"""
        SELECT l.ad_account_id, l.site_id, l.account_name, l.owner_entity_name,
               l.bm_note, l.market_note, l.account_timezone, l.account_status, l.status_reason, l.updated_at,
               s.site_display_name
        FROM ad_accounts_ledger l
        LEFT JOIN sites s ON s.site_id = l.site_id
        WHERE l.site_id IN ({ph})
        ORDER BY CASE WHEN l.account_status = 'ACTIVE' THEN 0 WHEN l.account_status = 'PAUSED_OPERABLE' THEN 1 ELSE 2 END,
                 l.site_id, l.ad_account_id
        """,
        target_sites,
    ).fetchall()

    items: list[dict[str, Any]] = []
    for r in rows:
        st = normalize_account_status(r["account_status"])
        if not include_non_operable and st not in OPERABLE_ACCOUNT_STATUSES:
            continue
        disp_name = str(r["account_name"] or "").strip() or str(r["owner_entity_name"] or "").strip()
        items.append(
            {
                "ad_account_id": str(r["ad_account_id"]),
                "site_id": str(r["site_id"]),
                "site_display_name": str(r["site_display_name"] or r["site_id"]),
                "account_name": disp_name,
                "bm_note": str(r["bm_note"] or "").strip(),
                "market_note": str(r["market_note"] or "").strip(),
                "account_timezone": str(r["account_timezone"] or "America/Los_Angeles"),
                "account_status": st,
                "account_status_cn": ACCOUNT_STATUS_LABELS_CN.get(st, st),
                "status_reason": str(r["status_reason"] or "").strip(),
                "is_operable": st in OPERABLE_ACCOUNT_STATUSES,
                "account_is_operable": st in OPERABLE_ACCOUNT_STATUSES,
                "updated_at": r["updated_at"],
            }
        )

    return {
        "ok": True,
        "items": items,
        "accounts": items,
        "manual_mode": True,
    }


def upsert_manual_ad_account(
    con: sqlite3.Connection,
    user: dict[str, Any],
    *,
    site_id: str,
    ad_account_id: str = "",
    account_name: str = "",
    bm_note: str = "",
    market_note: str = "",
    account_status: str = "ACTIVE",
    account_timezone: str = "UTC-8",
) -> dict[str, Any]:
    """Manually create or update a site-scoped ad account in `ad_accounts_ledger` (pure in-app management).
    Enforces strict site ownership (`BUYER` may only manage assigned sites; cannot hijack another site's `ad_account_id`).
    When `ad_account_id` is omitted, auto-generates a clean internal key (`ACC_<site_id>_<hex6>`) from `account_name`.
    """
    role = str(user.get("role") or "BUYER").upper()
    allowed_sites = list(user.get("allowed_site_ids") or [])
    sid = str(site_id or "").strip()
    acc_id = str(ad_account_id or "").strip()
    raw_name = str(account_name or "").strip()
    if not sid:
        raise ValueError("请选择所属站点 site_id")
    if role != "ADMIN" and sid not in allowed_sites:
        raise PermissionError(f"无权为未分配站点 {sid} 添加或修改广告账户")
    if not acc_id and not raw_name:
        raise ValueError("请填写账户名称")
    if not acc_id:
        acc_id = f"ACC_{sid}_{uuid.uuid4().hex[:6].upper()}"
    acc_name = raw_name or acc_id
    if len(acc_id) > 80:
        raise ValueError("广告账户编号长度不能超过 80 个字符")
    if len(acc_name) > 80:
        raise ValueError("广告账户名称长度不能超过 80 个字符")

    site_row = con.execute("SELECT site_id, site_display_name FROM sites WHERE site_id = ?", (sid,)).fetchone()
    if not site_row:
        raise ValueError(f"站点 {sid} 不存在")

    norm_st = normalize_account_status(account_status, default="ACTIVE")
    tz_clean = str(account_timezone or "UTC-8").strip() or "UTC-8"
    bm_clean = str(bm_note or "").strip()[:100]
    mkt_clean = str(market_note or "").strip()[:80]
    now = utc_now_iso()
    disabled_at = None if norm_st in OPERABLE_ACCOUNT_STATUSES else now

    existing = con.execute(
        "SELECT ad_account_id, site_id FROM ad_accounts_ledger WHERE ad_account_id = ?",
        (acc_id,),
    ).fetchone()
    created = existing is None
    if existing:
        existing_site = str(existing["site_id"] or "").strip()
        if existing_site != sid and role != "ADMIN":
            raise PermissionError(f"越权冲突：广告账户 '{acc_id}' 已归属于其他站点 ({existing_site})，禁止跨站覆盖")
        con.execute(
            """
            UPDATE ad_accounts_ledger
            SET site_id = ?,
                account_name = ?,
                owner_entity_name = ?,
                bm_note = ?,
                market_note = ?,
                account_timezone = ?,
                account_status = ?,
                disabled_at = CASE WHEN ? IS NULL THEN NULL ELSE COALESCE(disabled_at, ?) END,
                updated_at = ?
            WHERE ad_account_id = ?
            """,
            (sid, acc_name, acc_name, bm_clean, mkt_clean, tz_clean, norm_st, disabled_at, disabled_at, now, acc_id),
        )
    else:
        con.execute(
            """
            INSERT INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, account_name,
                bm_note, market_note, topup_fee_rate, account_timezone, account_status,
                disabled_at, updated_at
            ) VALUES (?, ?, 'MANUAL', ?, ?, ?, ?, 0.05, ?, ?, ?, ?)
            """,
            (acc_id, sid, acc_name, acc_name, bm_clean, mkt_clean, tz_clean, norm_st, disabled_at, now),
        )
    con.commit()

    return {
        "ok": True,
        "created": created,
        "ad_account_id": acc_id,
        "site_id": sid,
        "account_name": acc_name,
        "bm_note": bm_clean,
        "market_note": mkt_clean,
        "account_status": norm_st,
        "account_status_cn": ACCOUNT_STATUS_LABELS_CN.get(norm_st, norm_st),
        "account": {
            "ad_account_id": acc_id,
            "site_id": sid,
            "site_display_name": str(site_row["site_display_name"] or sid),
            "account_name": acc_name,
            "bm_note": bm_clean,
            "market_note": mkt_clean,
            "account_timezone": tz_clean,
            "account_status": norm_st,
            "account_status_cn": ACCOUNT_STATUS_LABELS_CN.get(norm_st, norm_st),
            "is_operable": norm_st in OPERABLE_ACCOUNT_STATUSES,
            "account_is_operable": norm_st in OPERABLE_ACCOUNT_STATUSES,
            "updated_at": now,
        },
        "note_cn": f"已{'新增' if created else '更新'}广告账户：{acc_name} ({acc_id})",
    }


def validate_csv_upload_ad_account(
    con: sqlite3.Connection,
    user: dict[str, Any],
    *,
    site_id: str,
    ad_account_id: str | None,
) -> str:
    """Enforce mandatory `ad_account_id` binding & strict site/buyer ownership on `POST /api/csv/upload`.
    Raises:
    - `ValueError` (HTTP 400): when `ad_account_id` is missing/blank or not registered under `site_id`.
    - `PermissionError` (HTTP 403): when `ad_account_id` belongs to another site or unauthorized buyer scope.
    """
    acc = str(ad_account_id or "").strip()
    if not acc:
        raise ValueError("请先在表单中选择具体广告账户（ad_account_id 为必填项，若列表为空请点「+ 手动添加账户」）")

    role = str(user.get("role") or "BUYER").upper()
    allowed_sites = list(user.get("allowed_site_ids") or [])
    if role != "ADMIN" and site_id not in allowed_sites:
        raise PermissionError(f"无权向未分配站点 {site_id} 上传报表")

    row = con.execute(
        "SELECT ad_account_id, site_id, account_status FROM ad_accounts_ledger WHERE ad_account_id = ?",
        (acc,),
    ).fetchone()
    if not row:
        raise PermissionError(
            f"广告账户 '{acc}' 未在当前站点 {site_id} 中登记，请先点击「+ 手动添加账户」录入该账户后再上传报表"
        )
    owner_site = str(row["site_id"] or "").strip()
    if owner_site != site_id:
        raise PermissionError(
            f"越权或跨站冲突：广告账户 '{acc}' 归属于站点 {owner_site}，禁止伪造上传至 {site_id}"
        )
    return acc
