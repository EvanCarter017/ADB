"""VialCove Outbound Spend Webhook Bridge (V3.4.0) (`app/integrations/spend_webhook_bridge.py`).

Pushes aggregated daily ad-account spend from Ad Brain to VialCove Asset & Finance Hub:
- Aggregates Ad-level rows in `ad_insights_snapshots` into 1 cumulative record per
  `(site_id, ad_account_id, settlement_date_pt)` (matching VialCove's per-account-day MAX dedup).
- Maps local manual account IDs (`ACC_s00xx_...`) to `ad_accounts_ledger.owner_entity_name`
  (e.g., `ZHT11231710`) while preserving numeric/Meta IDs directly.
- Maps `buyer` to canonical Chinese buyer name (`display_name`) with configurable `site_code_map`
  defaulting `s0011 -> s0001` (地瓜).
- Supports standard `X-AAB-Token` + optional `HMAC-SHA256` anti-replay headers
  (`X-AAB-Timestamp` + `X-AAB-Signature: sha256=...`).
- Non-blocking background execution on CSV upload (`DAILY_CANONICAL` & `INTRADAY_DIFF`),
  retry on transient network/5xx/429 errors, and full audit logging in `spend_webhook_push_logs`.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import hmac
import json
import re
import sqlite3
import time
import uuid
from typing import Any

import httpx

from ..ai.llm_router import mask_api_key
from ..config.dynamic_registry import utc_now_iso
from ..db.schema import connect_db
from ..settings import AppSettings
from .account_hub_bridge import _load_integrations_runtime, _save_integrations_runtime

DEFAULT_SPEND_WEBHOOK_URL = "https://vialcoveresearch.com/index.php?rest_route=/ad-asset-brain/v1/webhook/spend"
DEFAULT_SPEND_PING_URL = "https://vialcoveresearch.com/index.php?rest_route=/ad-asset-brain/v1/webhook/ping"
DEFAULT_SITE_CODE_MAP: dict[str, str] = {"s0011": "s0001"}
MAX_RECORDS_PER_BATCH = 1500

_SPEND_WEBHOOK_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="spend-wh")


def _clean_site_code_map(raw: Any) -> dict[str, str]:
    out = dict(DEFAULT_SITE_CODE_MAP)
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            ks = str(k or "").strip().lower()
            vs = str(v or "").strip().lower()
            if ks and vs:
                out[ks] = vs
            elif ks and not vs:
                out.pop(ks, None)
    return out


def _bool_val(v: Any, default: bool = False) -> bool:
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def load_spend_webhook_config(settings: AppSettings) -> dict[str, Any]:
    saved = _load_integrations_runtime(settings).get("spend_webhook") or {}
    if not isinstance(saved, dict):
        saved = {}
    endpoint_url = str(
        saved.get("endpoint_url")
        if saved.get("endpoint_url") is not None
        else (settings.spend_webhook_url or DEFAULT_SPEND_WEBHOOK_URL)
    ).strip()
    ping_url = str(
        saved.get("ping_url")
        if saved.get("ping_url") is not None
        else (settings.spend_webhook_ping_url or DEFAULT_SPEND_PING_URL)
    ).strip()
    token = str(
        saved.get("token")
        if saved.get("token") is not None
        else (settings.spend_webhook_token or "")
    ).strip()
    enabled = _bool_val(saved.get("enabled"), default=bool(settings.spend_webhook_enabled))
    enforce_hmac = _bool_val(saved.get("enforce_hmac"), default=bool(settings.spend_webhook_enforce_hmac))
    skip_zero_spend = _bool_val(saved.get("skip_zero_spend"), default=True)
    source_name = str(saved.get("source_name") or "ad_brain_local").strip() or "ad_brain_local"
    try:
        timeout_sec = max(3, min(60, int(saved.get("timeout_sec") or 12)))
    except (TypeError, ValueError):
        timeout_sec = 12
    try:
        max_retries = max(0, min(5, int(saved.get("max_retries") if saved.get("max_retries") is not None else 2)))
    except (TypeError, ValueError):
        max_retries = 2
    site_code_map = _clean_site_code_map(saved.get("site_code_map"))
    return {
        "enabled": enabled,
        "endpoint_url": endpoint_url,
        "ping_url": ping_url,
        "token": token,
        "enforce_hmac": enforce_hmac,
        "skip_zero_spend": skip_zero_spend,
        "source_name": source_name,
        "timeout_sec": timeout_sec,
        "max_retries": max_retries,
        "site_code_map": site_code_map,
        "updated_at": str(saved.get("updated_at") or ""),
    }


def save_spend_webhook_config(settings: AppSettings, payload: dict[str, Any]) -> dict[str, Any]:
    cur = load_spend_webhook_config(settings)
    if "endpoint_url" in payload and payload["endpoint_url"] is not None:
        cur["endpoint_url"] = str(payload["endpoint_url"]).strip() or DEFAULT_SPEND_WEBHOOK_URL
    if "ping_url" in payload and payload["ping_url"] is not None:
        cur["ping_url"] = str(payload["ping_url"]).strip() or DEFAULT_SPEND_PING_URL
    if payload.get("clear_token"):
        cur["token"] = ""
    elif "token" in payload and str(payload["token"]).strip():
        cur["token"] = str(payload["token"]).strip()
    if "enabled" in payload:
        cur["enabled"] = _bool_val(payload.get("enabled"), default=cur["enabled"])
    if "enforce_hmac" in payload:
        cur["enforce_hmac"] = _bool_val(payload.get("enforce_hmac"), default=cur["enforce_hmac"])
    if "skip_zero_spend" in payload:
        cur["skip_zero_spend"] = _bool_val(payload.get("skip_zero_spend"), default=cur["skip_zero_spend"])
    if "source_name" in payload and str(payload.get("source_name") or "").strip():
        cur["source_name"] = str(payload["source_name"]).strip()[:60]
    if "timeout_sec" in payload and payload["timeout_sec"] is not None:
        try:
            cur["timeout_sec"] = max(3, min(60, int(payload["timeout_sec"])))
        except (TypeError, ValueError):
            pass
    if "max_retries" in payload and payload["max_retries"] is not None:
        try:
            cur["max_retries"] = max(0, min(5, int(payload["max_retries"])))
        except (TypeError, ValueError):
            pass
    if "site_code_map" in payload and payload["site_code_map"] is not None:
        cur["site_code_map"] = _clean_site_code_map(payload["site_code_map"])
    cur["updated_at"] = utc_now_iso()
    _save_integrations_runtime(settings, {"spend_webhook": cur})
    return get_spend_webhook_public_config(settings)


def get_spend_webhook_public_config(settings: AppSettings) -> dict[str, Any]:
    cfg = load_spend_webhook_config(settings)
    configured = bool(cfg["endpoint_url"] and cfg["token"])
    return {
        "enabled": cfg["enabled"],
        "configured": configured,
        "ready_to_push": bool(cfg["enabled"] and configured),
        "endpoint_url": cfg["endpoint_url"],
        "ping_url": cfg["ping_url"],
        "has_token": bool(cfg["token"]),
        "masked_token": mask_api_key(cfg["token"]),
        "enforce_hmac": cfg["enforce_hmac"],
        "skip_zero_spend": cfg["skip_zero_spend"],
        "source_name": cfg["source_name"],
        "timeout_sec": cfg["timeout_sec"],
        "max_retries": cfg["max_retries"],
        "site_code_map": cfg["site_code_map"],
        "updated_at": cfg["updated_at"],
    }


def resolve_account_fields(ad_account_id: str, owner_entity_name: str | None) -> tuple[str, str]:
    """Resolve V3.4.0 `account` and `account_name` fields per confirmed 2.A rule:
    - Real numeric / `act_...` Meta IDs are sent directly as `account`, with `owner_entity_name` as `account_name`.
    - Local auto-generated IDs (`ACC_s00xx_...`) send `owner_entity_name` (e.g. `ZHT11231710`) as `account`.
    """
    raw_id = str(ad_account_id or "").strip()
    owner = str(owner_entity_name or "").strip()
    owner_clean = "" if owner.upper() in ("", "-", "MANUAL", "UNKNOWN", "DEFAULT") else owner
    stripped_num = re.sub(r"[\s\-]+", "", re.sub(r"^act_", "", raw_id, flags=re.I))
    if stripped_num.isdigit() and len(stripped_num) >= 6:
        return raw_id, owner_clean
    if owner_clean:
        return owner_clean, owner_clean
    return raw_id, ""


def _load_buyer_and_account_maps(
    con: sqlite3.Connection,
) -> tuple[dict[str, str], dict[str, str], dict[str, dict[str, Any]]]:
    site_primary_buyer: dict[str, str] = {}
    for r in con.execute(
        """
        SELECT a.site_id, u.display_name
        FROM site_buyer_assignments a
        JOIN users_and_buyers u ON u.user_id = a.user_id
        WHERE a.effective_to_gmt IS NULL AND a.assignment_role = 'PRIMARY_BUYER'
        """
    ).fetchall():
        sid = str(r["site_id"] or "").strip().lower()
        name = str(r["display_name"] or "").strip()
        if sid and name:
            site_primary_buyer[sid] = name

    user_names: dict[str, str] = {}
    for r in con.execute("SELECT user_id, display_name FROM users_and_buyers").fetchall():
        uid = str(r["user_id"] or "").strip()
        name = str(r["display_name"] or "").strip()
        if uid and name:
            user_names[uid] = name

    acct_map: dict[str, dict[str, Any]] = {}
    for r in con.execute(
        "SELECT ad_account_id, site_id, owner_entity_name, account_status FROM ad_accounts_ledger"
    ).fetchall():
        acct_map[str(r["ad_account_id"])] = dict(r)
    return site_primary_buyer, user_names, acct_map


def build_spend_webhook_records(
    con: sqlite3.Connection,
    *,
    site_id: str | None = None,
    ad_account_id: str | None = None,
    batch_id: str | None = None,
    snapshot_kind: str | None = None,
    settlement_dates_pt: list[str] | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    skip_zero_spend: bool = True,
    site_code_map: dict[str, str] | None = None,
    include_intraday_fallback: bool = True,
) -> list[dict[str, Any]]:
    """Aggregate `ad_insights_snapshots` into 1 cumulative V3.4.0 record per `(site_id, ad_account_id, date)`.

    Deduplication rules:
    - For `INTRADAY_DIFF` triggered by a single CSV upload (`batch_id` provided): sums ONLY that `batch_id`
      (because intraday snapshots append rows per upload and each upload already holds day-to-date totals).
    - For `DAILY_CANONICAL`: sums all `DAILY_CANONICAL` rows for the scoped `(ad_account_id, settlement_date_pt)`
      (already entity-deduped on ingest by `fb_csv_parser.py`).
    - For multi-day backfill: uses `DAILY_CANONICAL`, plus optionally falls back to the latest `INTRADAY_DIFF`
      `batch_id` ONLY for `(ad_account_id, settlement_date_pt)` buckets that lack `DAILY_CANONICAL`.
    """
    code_map = _clean_site_code_map(site_code_map)
    site_primary_buyer, user_names, acct_map = _load_buyer_and_account_maps(con)
    eff_kind = str(snapshot_kind or "").strip().upper()

    agg_rows: list[dict[str, Any]] = []
    if eff_kind == "INTRADAY_DIFF" and batch_id:
        sql = """
            SELECT
                site_id,
                ad_account_id,
                COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) AS day_pt,
                MAX(user_id_at_time) AS user_id_at_time,
                SUM(COALESCE(spend_usd, 0.0)) AS spend_usd,
                SUM(COALESCE(fb_purchases, 0)) AS purchases,
                SUM(COALESCE(fb_purchase_value_usd, 0.0)) AS purchase_value,
                SUM(COALESCE(impressions, 0)) AS impressions,
                SUM(COALESCE(link_clicks, 0)) AS clicks
            FROM ad_insights_snapshots
            WHERE batch_id = ?
              AND COALESCE(NULLIF(report_start_date, ''), report_end_date) = report_end_date
            GROUP BY site_id, ad_account_id, day_pt
            ORDER BY day_pt ASC, site_id ASC, ad_account_id ASC
        """
        agg_rows = [dict(r) for r in con.execute(sql, (batch_id,)).fetchall()]
    else:
        where = [
            "snapshot_kind = 'DAILY_CANONICAL'",
            "COALESCE(NULLIF(report_start_date, ''), report_end_date) = report_end_date",
        ]
        params: list[Any] = []
        if site_id:
            where.append("site_id = ?")
            params.append(site_id.strip().lower())
        if ad_account_id:
            where.append("ad_account_id = ?")
            params.append(ad_account_id.strip())
        clean_dates = [str(d).strip() for d in (settlement_dates_pt or []) if re.match(r"^\d{4}-\d{2}-\d{2}$", str(d).strip())]
        if clean_dates:
            ph = ",".join("?" for _ in clean_dates)
            where.append(f"COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) IN ({ph})")
            params.extend(clean_dates)
        if date_from:
            where.append("COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) >= ?")
            params.append(date_from.strip())
        if date_to:
            where.append("COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) <= ?")
            params.append(date_to.strip())

        sql = f"""
            SELECT
                site_id,
                ad_account_id,
                COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) AS day_pt,
                MAX(user_id_at_time) AS user_id_at_time,
                SUM(COALESCE(spend_usd, 0.0)) AS spend_usd,
                SUM(COALESCE(fb_purchases, 0)) AS purchases,
                SUM(COALESCE(fb_purchase_value_usd, 0.0)) AS purchase_value,
                SUM(COALESCE(impressions, 0)) AS impressions,
                SUM(COALESCE(link_clicks, 0)) AS clicks
            FROM ad_insights_snapshots
            WHERE {' AND '.join(where)}
            GROUP BY site_id, ad_account_id, day_pt
            ORDER BY day_pt ASC, site_id ASC, ad_account_id ASC
        """
        agg_rows = [dict(r) for r in con.execute(sql, params).fetchall()]

        if include_intraday_fallback and not eff_kind:
            covered = {(str(r["ad_account_id"]), str(r["day_pt"])) for r in agg_rows}
            i_where = [
                "snapshot_kind = 'INTRADAY_DIFF'",
                "COALESCE(NULLIF(report_start_date, ''), report_end_date) = report_end_date",
            ]
            i_params: list[Any] = []
            if site_id:
                i_where.append("site_id = ?")
                i_params.append(site_id.strip().lower())
            if ad_account_id:
                i_where.append("ad_account_id = ?")
                i_params.append(ad_account_id.strip())
            if clean_dates:
                ph_i = ",".join("?" for _ in clean_dates)
                i_where.append(f"COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) IN ({ph_i})")
                i_params.extend(clean_dates)
            if date_from:
                i_where.append("COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) >= ?")
                i_params.append(date_from.strip())
            if date_to:
                i_where.append("COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) <= ?")
                i_params.append(date_to.strip())
            latest_batches = con.execute(
                f"""
                SELECT ad_account_id,
                       COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) AS day_pt,
                       batch_id
                FROM ad_insights_snapshots
                WHERE {' AND '.join(i_where)}
                ORDER BY snapshot_id DESC
                """,
                i_params,
            ).fetchall()
            chosen_batches: dict[tuple[str, str], str] = {}
            for lb in latest_batches:
                k = (str(lb["ad_account_id"]), str(lb["day_pt"]))
                if k not in covered and k not in chosen_batches and lb["batch_id"]:
                    chosen_batches[k] = str(lb["batch_id"])
            for (acc_k, day_k), b_id in chosen_batches.items():
                r_int = con.execute(
                    """
                    SELECT
                        site_id,
                        ad_account_id,
                        COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) AS day_pt,
                        MAX(user_id_at_time) AS user_id_at_time,
                        SUM(COALESCE(spend_usd, 0.0)) AS spend_usd,
                        SUM(COALESCE(fb_purchases, 0)) AS purchases,
                        SUM(COALESCE(fb_purchase_value_usd, 0.0)) AS purchase_value,
                        SUM(COALESCE(impressions, 0)) AS impressions,
                        SUM(COALESCE(link_clicks, 0)) AS clicks
                    FROM ad_insights_snapshots
                    WHERE batch_id = ? AND ad_account_id = ?
                      AND COALESCE(NULLIF(settlement_date_pt, ''), report_end_date) = ?
                    GROUP BY site_id, ad_account_id, day_pt
                    """,
                    (b_id, acc_k, day_k),
                ).fetchone()
                if r_int:
                    agg_rows.append(dict(r_int))

    records: list[dict[str, Any]] = []
    for row in agg_rows:
        day_pt = str(row.get("day_pt") or "").strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", day_pt):
            continue
        spend_val = round(float(row.get("spend_usd") or 0.0), 2)
        purchases_val = int(row.get("purchases") or 0)
        if skip_zero_spend and spend_val <= 0.0 and purchases_val <= 0:
            continue
        sid = str(row.get("site_id") or "").strip().lower()
        mapped_code = code_map.get(sid, sid)
        buyer_name = (
            site_primary_buyer.get(sid)
            or user_names.get(str(row.get("user_id_at_time") or "").strip())
            or mapped_code
        )
        raw_acc_id = str(row.get("ad_account_id") or "").strip()
        owner_name = (acct_map.get(raw_acc_id) or {}).get("owner_entity_name")
        acc_code, acc_name = resolve_account_fields(raw_acc_id, owner_name)
        if not acc_code:
            continue
        rec: dict[str, Any] = {
            "buyer": buyer_name,
            "store_code": mapped_code,
            "account": acc_code,
            "date": day_pt,
            "spend": spend_val,
            "purchases": purchases_val,
            "purchase_value": round(float(row.get("purchase_value") or 0.0), 2),
            "impressions": int(row.get("impressions") or 0),
            "clicks": int(row.get("clicks") or 0),
        }
        if acc_name:
            rec["account_name"] = acc_name
        records.append(rec)

    # Merge any duplicate (store_code, account, date) keys after store_code / owner mapping before pushing to MAX-dedup remote
    merged_map: dict[tuple[str, str, str], dict[str, Any]] = {}
    for rec in records:
        mk = (rec["store_code"], rec["account"], rec["date"])
        if mk not in merged_map:
            merged_map[mk] = dict(rec)
        else:
            prev = merged_map[mk]
            prev["spend"] = round(float(prev["spend"]) + float(rec["spend"]), 2)
            prev["purchases"] = int(prev["purchases"]) + int(rec["purchases"])
            prev["purchase_value"] = round(float(prev["purchase_value"]) + float(rec["purchase_value"]), 2)
            prev["impressions"] = int(prev["impressions"]) + int(rec["impressions"])
            prev["clicks"] = int(prev["clicks"]) + int(rec["clicks"])
    merged_records = sorted(merged_map.values(), key=lambda x: (x["date"], x["store_code"], x["account"]))
    return merged_records


def build_spend_webhook_headers(
    token: str,
    raw_body: bytes,
    *,
    enforce_hmac: bool = False,
    timestamp: int | None = None,
) -> dict[str, str]:
    headers: dict[str, str] = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json",
        "X-AAB-Token": token,
    }
    if enforce_hmac and token:
        ts_str = str(int(timestamp if timestamp is not None else time.time()))
        msg = f"{ts_str}.".encode("utf-8") + raw_body
        sig = "sha256=" + hmac.new(token.encode("utf-8"), msg, hashlib.sha256).hexdigest()
        headers["X-AAB-Timestamp"] = ts_str
        headers["X-AAB-Signature"] = sig
    return headers


def _http_request_with_optional_proxy(
    settings: AppSettings,
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    content: bytes | None = None,
    timeout_sec: int = 12,
    client: httpx.Client | None = None,
) -> httpx.Response:
    if client is not None:
        return client.request(method, url, headers=headers, content=content, timeout=float(timeout_sec))
    try:
        with httpx.Client(timeout=float(timeout_sec), follow_redirects=False) as c:
            return c.request(method, url, headers=headers, content=content)
    except httpx.RequestError:
        if "127.0.0.1" in url or "localhost" in url:
            raise
        try:
            from ..ingestors.adlib_monitor_engine import _get_active_media_proxy

            proxy_u = _get_active_media_proxy(settings)
        except Exception:
            proxy_u = None
        if not proxy_u:
            raise
        with httpx.Client(proxy=proxy_u, timeout=float(timeout_sec), follow_redirects=False) as pc:
            return pc.request(method, url, headers=headers, content=content)


def ping_spend_webhook(
    settings: AppSettings,
    *,
    override_ping_url: str | None = None,
    override_token: str | None = None,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    from urllib.parse import urlparse

    cfg = load_spend_webhook_config(settings)
    saved_url = str(cfg["ping_url"] or DEFAULT_SPEND_PING_URL).strip()
    ping_url = str(override_ping_url or saved_url).strip()
    if not ping_url:
        return {"ok": False, "error": "未配置 Ping 自检地址"}
    pu = urlparse(ping_url)
    su = urlparse(saved_url)
    if pu.scheme.lower() not in ("http", "https") or not pu.netloc:
        return {"ok": False, "error": "Ping 自检地址仅支持有效的 http/https 链接"}
    has_explicit_token = bool(override_token is not None and str(override_token).strip())
    if override_ping_url and (pu.scheme.lower(), pu.netloc.lower()) != (su.scheme.lower(), su.netloc.lower()) and not has_explicit_token and str(cfg.get("token") or "").strip():
        return {
            "ok": False,
            "http_status": None,
            "latency_ms": 0,
            "ping_url": ping_url,
            "response": None,
            "error": "安全拦截：测试地址域名与已保存配置不一致，禁止自动携带库内旧 Token，请显式输入新 Token 后重试",
        }
    token = str(override_token if has_explicit_token else cfg["token"]).strip()
    headers = {"Accept": "application/json"}
    if token:
        headers["X-AAB-Token"] = token
    t0 = time.monotonic()
    try:
        resp = _http_request_with_optional_proxy(
            settings,
            "GET",
            ping_url,
            headers=headers,
            timeout_sec=min(10, cfg["timeout_sec"]),
            client=client,
        )
        latency_ms = int((time.monotonic() - t0) * 1000)
        try:
            body = resp.json()
        except ValueError:
            body = {"raw_text": resp.text[:300]}
        ok = bool(resp.is_success and (not isinstance(body, dict) or body.get("ok", True) is not False))
        return {
            "ok": ok,
            "http_status": resp.status_code,
            "latency_ms": latency_ms,
            "ping_url": ping_url,
            "response": body,
            "error": None if ok else f"HTTP {resp.status_code}: {str(body)[:220]}",
        }
    except Exception as exc:
        return {
            "ok": False,
            "http_status": None,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "ping_url": ping_url,
            "response": None,
            "error": f"{type(exc).__name__}: {str(exc)[:220]}",
        }


def _insert_push_log(con: sqlite3.Connection, row: dict[str, Any]) -> None:
    con.execute(
        """
        INSERT INTO spend_webhook_push_logs (
            log_id, trigger_source, site_id, batch_id, snapshot_kind, dry_run, endpoint_url,
            records_count, total_spend_usd, http_status, remote_status, remote_request_id,
            inserted_count, updated_count, unchanged_skipped, matched_rows,
            unmatched_accounts, unmatched_buyers, warnings_json,
            payload_preview_json, response_preview_json, error_message, latency_ms, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["log_id"],
            row["trigger_source"],
            row.get("site_id"),
            row.get("batch_id"),
            row.get("snapshot_kind"),
            1 if row.get("dry_run") else 0,
            row["endpoint_url"],
            int(row.get("records_count") or 0),
            round(float(row.get("total_spend_usd") or 0.0), 2),
            row.get("http_status"),
            row.get("remote_status"),
            row.get("remote_request_id"),
            int(row.get("inserted_count") or 0),
            int(row.get("updated_count") or 0),
            int(row.get("unchanged_skipped") or 0),
            int(row.get("matched_rows") or 0),
            int(row.get("unmatched_accounts") or 0),
            int(row.get("unmatched_buyers") or 0),
            json.dumps(row.get("warnings") or [], ensure_ascii=False),
            json.dumps(row.get("payload_preview") or [], ensure_ascii=False),
            json.dumps(row.get("response_preview") or {}, ensure_ascii=False),
            row.get("error_message"),
            row.get("latency_ms"),
            row["created_at"],
        ),
    )
    con.commit()


def push_spend_records(
    settings: AppSettings,
    con: sqlite3.Connection,
    records: list[dict[str, Any]],
    *,
    trigger_source: str,
    site_id: str | None = None,
    batch_id: str | None = None,
    snapshot_kind: str | None = None,
    dry_run: bool = False,
    allow_zero_overwrite: bool = False,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    cfg = load_spend_webhook_config(settings)
    endpoint_url = cfg["endpoint_url"]
    token = cfg["token"]
    now = utc_now_iso()
    total_spend = round(sum(float(r.get("spend") or 0.0) for r in records), 2)

    if not endpoint_url or not token:
        return {
            "ok": False,
            "skipped": True,
            "remote_status": "SKIPPED",
            "records_count": len(records),
            "total_spend_usd": total_spend,
            "error": "尚未配置总后台消耗 Webhook 地址或 Token",
        }
    if not records:
        return {
            "ok": True,
            "skipped": True,
            "remote_status": "SKIPPED",
            "records_count": 0,
            "total_spend_usd": 0.0,
            "warnings": [],
            "resolved_preview": [],
            "message_cn": "本次无可推送的非零消耗记录（已自动跳过）",
        }

    chunks = [records[i : i + MAX_RECORDS_PER_BATCH] for i in range(0, len(records), MAX_RECORDS_PER_BATCH)]
    agg_inserted = agg_updated = agg_skipped = 0
    agg_matched = agg_unmatched_acct = agg_unmatched_buyer = 0
    agg_warnings: list[str] = []
    agg_preview: list[dict[str, Any]] = []
    last_http: int | None = None
    last_req_id: str | None = None
    last_remote_status = "OK"
    last_error: str | None = None
    t0 = time.monotonic()

    for chunk in chunks:
        body_obj: dict[str, Any] = {
            "dry_run": bool(dry_run),
            "source": cfg["source_name"],
            "records": chunk,
        }
        if allow_zero_overwrite:
            body_obj["allow_zero_overwrite"] = True
        raw_body = json.dumps(body_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

        chunk_ok = False
        attempts = 1 + int(cfg["max_retries"] or 0)
        for attempt in range(attempts):
            headers = build_spend_webhook_headers(token, raw_body, enforce_hmac=bool(cfg["enforce_hmac"]))
            try:
                resp = _http_request_with_optional_proxy(
                    settings,
                    "POST",
                    endpoint_url,
                    headers=headers,
                    content=raw_body,
                    timeout_sec=int(cfg["timeout_sec"] or 12),
                    client=client,
                )
                last_http = resp.status_code
                try:
                    rj = resp.json()
                except ValueError:
                    rj = {"raw_text": resp.text[:300]}

                if resp.is_success and isinstance(rj, dict) and rj.get("ok") is not False:
                    last_req_id = str(rj.get("request_id") or "") or last_req_id
                    if str(rj.get("status") or "OK").upper() == "WARN" and last_remote_status == "OK":
                        last_remote_status = "WARN"
                    agg_inserted += int(rj.get("inserted") or 0)
                    agg_updated += int(rj.get("updated") or 0)
                    agg_skipped += int(rj.get("unchanged_skipped") or 0)
                    agg_matched += int(rj.get("matched_rows") or 0)
                    agg_unmatched_acct += int(rj.get("unmatched_accounts") or 0)
                    agg_unmatched_buyer += int(rj.get("unmatched_buyers") or 0)
                    for w in (rj.get("warnings") or []):
                        agg_warnings.append(str(w))
                    for pv in (rj.get("resolved_preview") or []):
                        if isinstance(pv, dict) and len(agg_preview) < 80:
                            agg_preview.append(pv)
                    chunk_ok = True
                    break

                last_error = f"HTTP {resp.status_code}: {str(rj)[:260]}"
                if resp.status_code in (400, 401, 403, 404, 422):
                    break
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {str(exc)[:240]}"

            if attempt + 1 < attempts:
                time.sleep(min(2.5, 0.8 * (attempt + 1)))

        if not chunk_ok:
            last_remote_status = "ERROR"
            break

    latency_ms = int((time.monotonic() - t0) * 1000)
    ok_final = last_remote_status in ("OK", "WARN")
    log_id = f"swh_{uuid.uuid4().hex[:12]}"
    _insert_push_log(
        con,
        {
            "log_id": log_id,
            "trigger_source": trigger_source,
            "site_id": site_id,
            "batch_id": batch_id,
            "snapshot_kind": snapshot_kind,
            "dry_run": bool(dry_run),
            "endpoint_url": endpoint_url,
            "records_count": len(records),
            "total_spend_usd": total_spend,
            "http_status": last_http,
            "remote_status": last_remote_status,
            "remote_request_id": last_req_id,
            "inserted_count": agg_inserted,
            "updated_count": agg_updated,
            "unchanged_skipped": agg_skipped,
            "matched_rows": agg_matched,
            "unmatched_accounts": agg_unmatched_acct,
            "unmatched_buyers": agg_unmatched_buyer,
            "warnings": agg_warnings[:40],
            "payload_preview": records[:1500],
            "response_preview": {"resolved_preview": agg_preview[:50]},
            "error_message": None if ok_final else last_error,
            "latency_ms": latency_ms,
            "created_at": now,
        },
    )
    return {
        "ok": ok_final,
        "log_id": log_id,
        "dry_run": bool(dry_run),
        "remote_status": last_remote_status,
        "http_status": last_http,
        "request_id": last_req_id,
        "records_count": len(records),
        "total_spend_usd": total_spend,
        "inserted": agg_inserted,
        "updated": agg_updated,
        "unchanged_skipped": agg_skipped,
        "matched_rows": agg_matched,
        "unmatched_accounts": agg_unmatched_acct,
        "unmatched_buyers": agg_unmatched_buyer,
        "warnings": agg_warnings[:40],
        "resolved_preview": agg_preview[:50],
        "records_sent_preview": records[:50],
        "error": None if ok_final else last_error,
        "latency_ms": latency_ms,
        "created_at": now,
    }


def push_spend_backfill(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    site_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    dry_run: bool = False,
    allow_zero_overwrite: bool = False,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    cfg = load_spend_webhook_config(settings)
    records = build_spend_webhook_records(
        con,
        site_id=site_id,
        date_from=date_from,
        date_to=date_to,
        skip_zero_spend=(False if allow_zero_overwrite else bool(cfg["skip_zero_spend"])),
        site_code_map=cfg["site_code_map"],
        include_intraday_fallback=True,
    )
    return push_spend_records(
        settings,
        con,
        records,
        trigger_source="DRY_RUN" if dry_run else "MANUAL_BACKFILL",
        site_id=(site_id.strip().lower() if site_id else None),
        dry_run=dry_run,
        allow_zero_overwrite=allow_zero_overwrite,
        client=client,
    )


def list_spend_webhook_logs(con: sqlite3.Connection, *, limit: int = 25) -> list[dict[str, Any]]:
    rows = con.execute(
        "SELECT * FROM spend_webhook_push_logs ORDER BY created_at DESC, rowid DESC LIMIT ?",
        (max(1, min(100, int(limit or 25))),),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        for k, dst in (
            ("warnings_json", "warnings"),
            ("payload_preview_json", "payload_preview"),
            ("response_preview_json", "response_preview"),
        ):
            raw = d.pop(k, None)
            try:
                d[dst] = json.loads(raw) if raw else ([] if dst != "response_preview" else {})
            except ValueError:
                d[dst] = [] if dst != "response_preview" else {}
        d["dry_run"] = bool(d.get("dry_run"))
        out.append(d)
    return out


def retry_spend_webhook_log(
    settings: AppSettings,
    con: sqlite3.Connection,
    log_id: str,
    *,
    dry_run: bool = False,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    row = con.execute("SELECT * FROM spend_webhook_push_logs WHERE log_id = ?", (log_id,)).fetchone()
    if not row:
        raise ValueError("未找到对应的 Webhook 推送日志")
    try:
        recs = json.loads(row["payload_preview_json"] or "[]")
    except ValueError:
        recs = []
    if not isinstance(recs, list) or not recs:
        raise ValueError("该条推送日志没有可重放的消耗记录")
    return push_spend_records(
        settings,
        con,
        recs,
        trigger_source="MANUAL_RETRY",
        site_id=row["site_id"],
        batch_id=row["batch_id"],
        snapshot_kind=row["snapshot_kind"],
        dry_run=dry_run,
        client=client,
    )


def trigger_spend_webhook_after_csv_upload_bg(
    settings: AppSettings,
    *,
    site_id: str,
    ad_account_id: str,
    batch_id: str | None,
    snapshot_kind: str,
    settlement_dates_pt: list[str],
) -> dict[str, Any]:
    """Non-blocking background dispatch right after `POST /api/csv/upload` commits."""
    cfg = load_spend_webhook_config(settings)
    if not cfg["enabled"]:
        return {"scheduled": False, "reason": "disabled"}
    if not cfg["endpoint_url"] or not cfg["token"]:
        return {"scheduled": False, "reason": "unconfigured"}

    def _worker() -> None:
        con = connect_db(settings.db_path)
        try:
            records = build_spend_webhook_records(
                con,
                site_id=site_id,
                ad_account_id=ad_account_id,
                batch_id=batch_id,
                snapshot_kind=snapshot_kind,
                settlement_dates_pt=settlement_dates_pt,
                skip_zero_spend=bool(cfg["skip_zero_spend"]),
                site_code_map=cfg["site_code_map"],
                include_intraday_fallback=False,
            )
            push_spend_records(
                settings,
                con,
                records,
                trigger_source="CSV_UPLOAD",
                site_id=site_id,
                batch_id=batch_id,
                snapshot_kind=snapshot_kind,
                dry_run=False,
            )
        except Exception:
            pass
        finally:
            con.close()

    try:
        _SPEND_WEBHOOK_POOL.submit(_worker)
        return {"scheduled": True, "reason": "queued_bg"}
    except Exception as exc:
        return {"scheduled": False, "reason": f"queue_error:{type(exc).__name__}"}
