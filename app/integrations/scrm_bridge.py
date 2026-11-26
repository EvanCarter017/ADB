"""External SCRM Platform Buffer Bridge (`app/integrations/scrm_bridge.py`).
Supports both periodic background pulls (`AutoLifecycleController` every `SCRM_AUTO_PULL_MINUTES`)
and manual 1-click pulls (`POST /api/voc/scrm-pull`):
- Reads incremental buffer messages from `SCRM_BASE_URL` using `external_sync_cursors` (`bridge_name = 'scrm_buffer'`).
- Supports optional HMAC-SHA256 signature header (`SCRM_HMAC_SECRET`) + `x-api-key` (`SCRM_API_KEY`).
- Gracefully degrades when unconfigured (returns friendly `"待配置 SCRM 接口地址"` status, NEVER HTTP 500).
- Strictly scrubs customer PII (`scrub_pii_text`) BEFORE inserting idempotently into `whatsapp_inquiries_ledger`,
  then triggers AI VoC extraction into `whatsapp_voc_insights`.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import time
from typing import Any

import httpx

from ..ai.llm_router import mask_api_key, scrub_pii_text
from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.knowledge_calibrator import extract_voc_from_chat_batch
from ..settings import AppSettings
from ..utils.tz_clock import to_settlement_date_pt
from .account_hub_bridge import _load_integrations_runtime, _save_integrations_runtime


def load_scrm_config(settings: AppSettings) -> dict[str, Any]:
    saved = _load_integrations_runtime(settings).get("scrm") or {}
    if not isinstance(saved, dict):
        saved = {}
    base_url = str(saved.get("base_url") if saved.get("base_url") is not None else settings.scrm_base_url).strip().rstrip("/")
    api_key = str(saved.get("api_key") if saved.get("api_key") is not None else settings.scrm_api_key).strip()
    hmac_secret = str(saved.get("hmac_secret") if saved.get("hmac_secret") is not None else settings.scrm_hmac_secret).strip()
    try:
        interval = max(5, int(saved.get("auto_pull_minutes") or settings.scrm_auto_pull_minutes or 30))
    except (TypeError, ValueError):
        interval = 30
    return {
        "base_url": base_url,
        "api_key": api_key,
        "hmac_secret": hmac_secret,
        "auto_pull_minutes": interval,
        "updated_at": str(saved.get("updated_at") or ""),
    }


def save_scrm_config(settings: AppSettings, payload: dict[str, Any]) -> dict[str, Any]:
    cur = load_scrm_config(settings)
    if "base_url" in payload and payload["base_url"] is not None:
        cur["base_url"] = str(payload["base_url"]).strip().rstrip("/")
    if payload.get("clear_key"):
        cur["api_key"] = ""
    elif "api_key" in payload and str(payload["api_key"]).strip():
        cur["api_key"] = str(payload["api_key"]).strip()
    if payload.get("clear_hmac"):
        cur["hmac_secret"] = ""
    elif "hmac_secret" in payload and str(payload["hmac_secret"]).strip():
        cur["hmac_secret"] = str(payload["hmac_secret"]).strip()
    if "auto_pull_minutes" in payload and payload["auto_pull_minutes"] is not None:
        try:
            cur["auto_pull_minutes"] = max(5, min(1440, int(payload["auto_pull_minutes"])))
        except (TypeError, ValueError):
            pass
    cur["updated_at"] = utc_now_iso()
    _save_integrations_runtime(settings, {"scrm": cur})
    return get_scrm_public_config(settings)


def get_scrm_public_config(settings: AppSettings) -> dict[str, Any]:
    """Masked SCRM config view for TECH console (strictly zero financial fields)."""
    cfg = load_scrm_config(settings)
    return {
        "configured": bool(cfg["base_url"]),
        "base_url": cfg["base_url"],
        "has_api_key": bool(cfg["api_key"]),
        "masked_api_key": mask_api_key(cfg["api_key"]),
        "has_hmac_secret": bool(cfg["hmac_secret"]),
        "masked_hmac_secret": mask_api_key(cfg["hmac_secret"]),
        "auto_pull_minutes": cfg["auto_pull_minutes"],
        "updated_at": cfg["updated_at"],
    }


def _read_scrm_cursor(con: sqlite3.Connection, scope_key: str = "global") -> dict[str, Any]:
    row = con.execute(
        "SELECT cursor_token, last_sync_at, last_status_json FROM external_sync_cursors WHERE bridge_name = 'scrm_buffer' AND scope_key = ?",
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


def _write_scrm_cursor(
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
        VALUES ('scrm_buffer', ?, ?, ?, ?)
        ON CONFLICT(bridge_name, scope_key) DO UPDATE SET
            cursor_token = excluded.cursor_token,
            last_sync_at = excluded.last_sync_at,
            last_status_json = excluded.last_status_json
        """,
        (scope_key, cursor_token, now, json.dumps(status_obj, ensure_ascii=False)),
    )
    con.commit()


def get_scrm_sync_status(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    site_id: str | None = None,
) -> dict[str, Any]:
    cfg = load_scrm_config(settings)
    scope_key = (site_id or "global").strip() or "global"
    cur = _read_scrm_cursor(con, scope_key)
    inquiries_cnt = int(
        con.execute(
            "SELECT COUNT(*) AS n FROM whatsapp_inquiries_ledger WHERE inquiry_id LIKE 'SCRM_%'"
            + (" AND site_id = ?" if site_id else ""),
            ([site_id] if site_id else []),
        ).fetchone()["n"]
        or 0
    )
    voc_cnt = int(
        con.execute(
            "SELECT COUNT(*) AS n FROM whatsapp_voc_insights WHERE status = 'APPROVED_ACTIVE'"
            + (" AND (site_id IS NULL OR site_id = ?)" if site_id else ""),
            ([site_id] if site_id else []),
        ).fetchone()["n"]
        or 0
    )
    configured = bool(cfg["base_url"])
    msg_cn = (
        f"SCRM 缓冲区已连接（每 {cfg['auto_pull_minutes']} 分钟自动拉取）"
        if configured
        else "待配置 SCRM 接口地址（请联系技术运维在【外部桥接配置】填写 SCRM_BASE_URL 与密钥）"
    )
    return {
        "ok": True,
        "configured": configured,
        "status_code": "READY" if configured else "UNCONFIGURED",
        "message_cn": msg_cn,
        "status_cn": msg_cn,
        "auto_pull_minutes": cfg["auto_pull_minutes"],
        "scope_key": scope_key,
        "cursor_token": cur["cursor_token"],
        "last_sync_at": cur["last_sync_at"],
        "last_status": cur["last_status"],
        "scrm_inquiries_total": inquiries_cnt,
        "ingested_total_count": inquiries_cnt,
        "active_voc_total": voc_cnt,
    }


def _build_hmac_headers(cfg: dict[str, Any], canonical_payload: str) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if cfg["api_key"]:
        headers["x-api-key"] = cfg["api_key"]
        headers["Authorization"] = f"Bearer {cfg['api_key']}"
    if cfg["hmac_secret"]:
        ts = str(int(time.time()))
        sig = hmac.new(
            cfg["hmac_secret"].encode("utf-8"),
            f"{ts}.{canonical_payload}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        headers["X-SCRM-Timestamp"] = ts
        headers["X-SCRM-Signature"] = sig
    return headers


def pull_scrm_buffer(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    site_id: str | None = None,
    user_id: str = "u_admin",
    trigger_source: str = "manual",
    allow_llm: bool = True,
) -> dict[str, Any]:
    """Incrementally consume SCRM buffer conversations -> scrub PII -> idempotent write to
    `whatsapp_inquiries_ledger` -> trigger AI VoC extraction into `whatsapp_voc_insights`.
    """
    cfg = load_scrm_config(settings)
    scope_key = (site_id or "global").strip() or "global"
    now = utc_now_iso()

    if not cfg["base_url"]:
        unconf_msg = "待配置 SCRM 接口地址（请联系技术运维填写 SCRM_BASE_URL 与密钥后再拉取）"
        return {
            "ok": True,
            "configured": False,
            "status_code": "UNCONFIGURED",
            "status": "UNCONFIGURED",
            "message_cn": unconf_msg,
            "note_cn": unconf_msg,
            "pulled_count": 0,
            "ingested_inquiries": 0,
            "inserted_messages": 0,
            "duplicate_skipped": 0,
            "voc_extracted": 0,
            "voc_extracted_count": 0,
            "cursor_token": "",
            "synced_at": now,
        }

    cur = _read_scrm_cursor(con, scope_key)
    cursor_token = cur["cursor_token"]
    params: dict[str, str] = {}
    if site_id:
        params["site_id"] = site_id
    if cursor_token:
        params["cursor"] = cursor_token

    canonical_qs = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
    headers = _build_hmac_headers(cfg, canonical_qs)
    endpoint = f"{cfg['base_url']}/api/v1/buffer/messages"

    try:
        with httpx.Client(timeout=18.0, follow_redirects=True) as client:
            resp = client.get(endpoint, params=params, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        err_msg = f"SCRM 缓冲区拉取失败：{type(exc).__name__}: {str(exc)[:180]}"
        status_obj = {
            "status_code": "PULL_ERROR",
            "trigger_source": trigger_source,
            "error": err_msg,
        }
        _write_scrm_cursor(con, scope_key=scope_key, cursor_token=cursor_token, status_obj=status_obj)
        return {
            "ok": False,
            "configured": True,
            "status_code": "PULL_ERROR",
            "message_cn": err_msg,
            "pulled_count": 0,
            "ingested_inquiries": 0,
            "duplicate_skipped": 0,
            "voc_extracted": 0,
            "cursor_token": cursor_token,
            "synced_at": now,
        }

    raw_msgs = payload.get("messages") if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
    if not isinstance(raw_msgs, list):
        raw_msgs = []
    next_cursor = str((payload.get("next_cursor") if isinstance(payload, dict) else "") or cursor_token)

    reg = DynamicRegistry(con)
    valid_sites = [s["site_id"] for s in reg.list_sites(active_only=False)]
    fallback_site = site_id if (site_id and site_id in valid_sites) else (valid_sites[0] if valid_sites else "s0008")

    ingested = 0
    dup_skipped = 0
    transcript_by_scope: dict[tuple[str, str], list[str]] = {}

    for idx, msg in enumerate(raw_msgs):
        if not isinstance(msg, dict):
            continue
        raw_id = str(msg.get("message_id") or msg.get("id") or msg.get("conversation_id") or "").strip()
        msg_site = str(msg.get("site_id") or fallback_site).strip()
        if msg_site not in valid_sites:
            msg_site = fallback_site
        cc = str(msg.get("country_code") or "US").strip().upper() or "US"
        created_gmt = str(msg.get("created_at_gmt") or msg.get("created_at") or now).strip() or now
        settlement_pt = to_settlement_date_pt(created_gmt)

        customer_text = scrub_pii_text(
            str(msg.get("customer_message") or msg.get("customer_text") or msg.get("text") or msg.get("content") or "").strip()
        )
        agent_reply = scrub_pii_text(str(msg.get("agent_reply") or msg.get("reply") or "").strip())
        if not customer_text and not agent_reply:
            continue

        if not raw_id:
            raw_id = hashlib.sha1(f"{msg_site}|{created_gmt}|{customer_text}".encode("utf-8")).hexdigest()[:16]
        inquiry_id = f"SCRM_{raw_id}"

        note_parts = [f"客户: {customer_text}"] if customer_text else []
        if agent_reply:
            note_parts.append(f"客服: {agent_reply}")
        clean_note = " | ".join(note_parts)[:900]

        is_qual = 1 if bool(msg.get("is_qualified_wholesale", True)) else 0
        est_usd = 0.0
        try:
            est_usd = max(0.0, float(msg.get("estimated_order_usd") or 0.0))
        except (TypeError, ValueError):
            est_usd = 0.0

        cur_exec = con.execute(
            """
            INSERT OR IGNORE INTO whatsapp_inquiries_ledger (
                inquiry_id, site_id, global_cr_id, ad_id, click_session_id,
                country_code, is_qualified_wholesale, qualified_leads_cnt,
                estimated_order_usd, customer_tag, note_text, created_at_gmt, settlement_date_pt
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, 'SCRM_BUFFER', ?, ?, ?)
            """,
            (
                inquiry_id,
                msg_site,
                str(msg.get("global_cr_id") or "").strip() or None,
                str(msg.get("ad_id") or "").strip() or None,
                str(msg.get("click_session_id") or "").strip() or None,
                cc,
                is_qual,
                est_usd,
                clean_note,
                created_gmt,
                settlement_pt,
            ),
        )
        if cur_exec.rowcount > 0:
            ingested += 1
            transcript_by_scope.setdefault((msg_site, cc), []).append(
                f"Customer: {customer_text}\nAgent: {agent_reply}" if agent_reply else f"Customer: {customer_text}"
            )
        else:
            dup_skipped += 1

    con.commit()

    voc_extracted = 0
    extracted_items: list[dict[str, Any]] = []
    for (t_site, t_cc), lines in transcript_by_scope.items():
        raw_transcript = "\n---\n".join(lines)
        if len(raw_transcript.strip()) < 10:
            continue
        try:
            res_voc = extract_voc_from_chat_batch(
                settings if allow_llm else None,
                con,
                raw_transcript=raw_transcript,
                country_code=t_cc,
                site_id=t_site,
                user_id=user_id,
                auto_approve=True,
            )
            items = res_voc.get("items") or []
            voc_extracted += len(items)
            extracted_items.extend(items)
        except Exception:
            pass

    status_obj = {
        "status_code": "OK",
        "status": "OK",
        "trigger_source": trigger_source,
        "pulled_count": len(raw_msgs),
        "ingested_inquiries": ingested,
        "inserted_messages": ingested,
        "duplicate_skipped": dup_skipped,
        "voc_extracted": voc_extracted,
        "voc_extracted_count": voc_extracted,
        "message_cn": (
            f"本次拉取 {len(raw_msgs)} 条 SCRM 缓冲区对话：新入账 {ingested} 条（去重跳过 {dup_skipped} 条），AI 提炼原声 {voc_extracted} 条"
        ),
        "note_cn": (
            f"本次拉取 {len(raw_msgs)} 条 SCRM 缓冲区对话：新入账 {ingested} 条（去重跳过 {dup_skipped} 条），AI 提炼原声 {voc_extracted} 条"
        ),
    }
    _write_scrm_cursor(con, scope_key=scope_key, cursor_token=next_cursor, status_obj=status_obj)
    return {
        "ok": True,
        "configured": True,
        "cursor_token": next_cursor,
        "synced_at": now,
        "extracted_voc_items": extracted_items,
        **status_obj,
    }
