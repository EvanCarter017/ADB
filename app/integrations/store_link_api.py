"""Store Bilateral Probe & Link Registration API Client (`app/integrations/store_link_api.py`).

Implements WordPress `peptide-core >= 0.34.13` (`Creatives\\AdBrain_Bridge`) byte-exact dual-bridge protocol:
- Multi-store independent configuration (`{"stores": [{"store", "site", "base_url", "secret"}]}`):
  - `X-AdBrain-Site`: config `site` (e.g. `korgavex.com`, 1..128 chars)
  - `X-AdBrain-Time`: current Unix timestamp in seconds (`±300s` skew window)
  - `X-AdBrain-Nonce`: 16..64 chars `[A-Za-z0-9_-]` (`secrets.token_urlsafe(18)`), non-reusable within `600s`
  - `X-AdBrain-Sign`: lowercase hex `HMAC-SHA256(secret, canonical)`
  with 5-line canonical string:
    "{METHOD}\\n/peptide/v1/adbrain/{subpath}\\n{ts_str}\\n{nonce_str}\\n{sha256_hex(raw_body)}"
- Supports both official `base_url` (`https://www.<domain>/wp-json/peptide/v1/adbrain/`) AND
  `/?rest_route=/peptide/v1/adbrain/...` (with automatic signed fallback when `/wp-json/` is blocked by rewrite/CDN):
    1. GET  /peptide/v1/adbrain/options
    2. POST /peptide/v1/adbrain/creatives/issue
    3. POST /peptide/v1/adbrain/creatives/update-landing
    4. POST /peptide/v1/adbrain/creatives/relink-ad
    5. GET  /peptide/v1/adbrain/pull?from=...&to=...&mode=last  (120s timeout, <=62 days per window)
- Anti-Collision Iron Law: When a site configures a real `store_api_base_url` (non-empty and not `local://` / `mock`),
  network timeouts, HTTP errors, or signature failures MUST raise `StoreBridgeError` and NEVER silently fall back to
  `MOCK_STORE_ISSUER` local fake `Cxxxx` numbering!
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import io
import json
import re
import secrets
import sqlite3
import threading
import time
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

try:
    import h2 as _h2_mod  # noqa: F401
    _HTTP2_AVAILABLE = True
except ImportError:
    _HTTP2_AVAILABLE = False

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..settings import AppSettings
from ..utils.tz_clock import today_pt_str

_ORIG_HTTPX_REQUEST = httpx.request
_BRIDGE_HTTP_LOCK = threading.Lock()
_BRIDGE_HTTP_CLIENT: httpx.Client | None = None


def _get_bridge_http_client() -> httpx.Client:
    global _BRIDGE_HTTP_CLIENT
    with _BRIDGE_HTTP_LOCK:
        if _BRIDGE_HTTP_CLIENT is None or _BRIDGE_HTTP_CLIENT.is_closed:
            _BRIDGE_HTTP_CLIENT = httpx.Client(
                http2=_HTTP2_AVAILABLE,
                follow_redirects=False,
                limits=httpx.Limits(max_connections=24, max_keepalive_connections=16, keepalive_expiry=90.0),
            )
        return _BRIDGE_HTTP_CLIENT

ADBRAIN_ROUTE_PREFIX = "/peptide/v1/adbrain/"
ROUTE_OPTIONS = "/peptide/v1/adbrain/options"
ROUTE_ISSUE = "/peptide/v1/adbrain/creatives/issue"
ROUTE_UPDATE_LANDING = "/peptide/v1/adbrain/creatives/update-landing"
ROUTE_RELINK_AD = "/peptide/v1/adbrain/creatives/relink-ad"
ROUTE_DELETE = "/peptide/v1/adbrain/creatives/delete"
ROUTE_PULL = "/peptide/v1/adbrain/pull"

PULL_TIMEOUT_SECONDS = 120.0
PULL_MAX_DAYS_PER_WINDOW = 62

LP_VER_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,32}$")
AD_ID_DIGITS_RE = re.compile(r"^\d{6,25}$")
WANT_CODE_RE = re.compile(r"^C\d{4,9}$", re.IGNORECASE)
NONCE_VALID_RE = re.compile(r"^[A-Za-z0-9_\-]{16,64}$")

UTM_MACRO_SUFFIX = (
    "utm_source={{site_source_name}}&utm_medium=paid&utm_campaign={{campaign.id}}"
    "&utm_term={{adset.id}}&utm_content={{ad.id}}&placement={{placement}}&ad_name={{ad.name}}"
)

BRIDGE_ERROR_HINTS_CN: dict[str, str] = {
    "bridge_not_configured": "这家店尚未开启 Ad Brain 接口或已关闭（请在总后台「Ad Brain 接口」开启并更新密钥）",
    "bad_site": "请求头缺少或未识别 X-AdBrain-Site（请核对站点标识 site 字段）",
    "bad_time": "服务器时钟与独立站相差超过 ±300 秒（请校准 NTP 系统时钟）",
    "bad_nonce": "X-AdBrain-Nonce 格式不合法（需 16–64 位字母数字或 _ -）",
    "bad_sign": "HMAC 签名校验失败（请确认密钥是否已在总后台重新生成、路由是否为 /peptide/v1/adbrain/...）",
    "replay": "X-AdBrain-Nonce 在 600 秒内重复使用（防重放拦截）",
    "bad_idempotency_key": "幂等键 idempotency_key 格式不合法（需 1–128 位可见 ASCII 字符）",
    "bad_attrs": "素材属性 attrs 参数格式不合法",
    "landing_url_not_allowed": "所选落地页不在该店允许的 landing_pages 列表中",
    "lp_ver_invalid": "落地页版本名 lp_ver 格式不合法（仅限 1–32 位字母数字及 _ . -）",
    "bad_ad_id": "Meta 广告编号 ad_id 必须是 6–25 位纯数字",
    "bad_range": "拉取日期区间 from/to 格式不合法（需 YYYY-MM-DD）",
    "range_too_long": "单次 pull 日期跨度超过 62 天上限，请按周或分段拉取",
    "bad_mode": "归因模式 mode 仅支持 last 或 first",
    "creative_not_found": "独立站不存在该素材编号",
    "creative_in_use": "该素材链接已有访客、花费或绑定广告，无法直接删除（请改用归档，保留全部历史数据）",
    "bad_if_in_use": "参数 if_in_use 仅支持 archive（默认，已有数据时改为归档）或 fail（已有数据时返回 409）",
    "in_progress": "同一幂等键的请求正在处理中，请稍后重试",
    "issue_failed": "独立站内部发号失败，可稍后重试",
    "relink_failed": "独立站内部广告归位失败，可稍后重试",
    "delete_failed": "独立站内部删除/归档写库失败，可稍后重试",
}


class StoreBridgeError(RuntimeError):
    """Explicit bridge error raised for online sites — never silently falls back to local mock numbering."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 502,
        route_path: str = "",
        error_code: str = "",
        reason: str = "",
    ):
        super().__init__(message)
        self.status_code = status_code
        self.route_path = route_path
        self.error_code = error_code
        self.reason = reason


def validate_lp_ver(lp_ver: str | None) -> str:
    val = str(lp_ver or "").strip()
    if not val:
        return ""
    if not LP_VER_RE.match(val):
        raise ValueError("落地页版本名 lp_ver 格式不合法：仅允许 1~32 位字母、数字、下划线、点或短横线")
    return val


def sanitize_idempotency_key(raw_key: str) -> str:
    """Ensure `idempotency_key` strictly obeys `peptide-core` rule: 1–128 visible ASCII (`0x21..0x7E`)."""
    raw = str(raw_key or "").strip()
    if not raw:
        raise ValueError("缺少 idempotency_key 幂等键，拒绝请求独立站生链 API")
    if len(raw) <= 128 and all(0x21 <= ord(ch) <= 0x7E for ch in raw):
        return raw
    ascii_prefix = re.sub(r"[^!-~]+", "-", raw).strip("-")[:72] or "adbrain-job"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return f"{ascii_prefix}-{digest}"[:128]


def normalize_canonical_adbrain_route(route_path: str) -> str:
    """Normalize any subpath or `/wp-json/peptide/v1/adbrain/...` to canonical `/peptide/v1/adbrain/...` (no query)."""
    raw = str(route_path or "").split("?", 1)[0].strip()
    idx = raw.find(ADBRAIN_ROUTE_PREFIX)
    if idx >= 0:
        sub = raw[idx + len(ADBRAIN_ROUTE_PREFIX) :].strip("/")
        return f"{ADBRAIN_ROUTE_PREFIX}{sub}" if sub else ADBRAIN_ROUTE_PREFIX.rstrip("/")
    clean = "/" + raw.lstrip("/")
    if clean.startswith("/peptide/v1/adbrain"):
        return clean
    return f"{ADBRAIN_ROUTE_PREFIX}{raw.strip('/')}"


def extract_clean_domain_key(raw_domain_or_url: str | None) -> str:
    """Extract bare domain like `korgavex.com` from `https://www.korgavex.com/wp-json/...` or `www.korgavex.com`."""
    txt = str(raw_domain_or_url or "").strip()
    if not txt:
        return ""
    if "://" in txt:
        parsed = urllib.parse.urlparse(txt)
        host = (parsed.hostname or "").strip().lower()
    else:
        host = txt.split("/", 1)[0].split("?", 1)[0].strip().lower()
    if host.startswith("www."):
        host = host[4:]
    return host[:128]


def resolve_x_adbrain_site(site: dict[str, Any]) -> str:
    """Resolve `X-AdBrain-Site` header value per `peptide-core 0.34.13`:
    1) Explicit `sites.bridge_site_key` (from `stores[].site`, e.g. `korgavex.com`);
    2) Clean domain (`korgavex.com`) when `store_api_base_url` uses `/peptide/v1/adbrain`;
    3) Fallback `site_id` for bare-origin legacy/test fixtures.
    """
    explicit_key = str(site.get("bridge_site_key") or "").strip()
    if explicit_key:
        return explicit_key[:128]
    base_url = str(site.get("store_api_base_url") or "").strip()
    if "/peptide/v1/adbrain" in base_url.lower():
        dom_key = extract_clean_domain_key(site.get("active_clean_domain")) or extract_clean_domain_key(base_url)
        if dom_key:
            return dom_key
    return str(site.get("site_id") or "").strip()[:128]


def build_adbrain_bridge_headers(
    site_id: str,
    secret: str,
    method: str,
    route_path: str,
    raw_body: bytes = b"",
    *,
    timestamp: int | str | None = None,
    nonce: str | None = None,
) -> dict[str, str]:
    """Compute WordPress `peptide-core 0.34.13` byte-exact 4-header HMAC-SHA256 anti-replay signature."""
    ts_str = str(int(time.time())) if timestamp is None else str(timestamp)
    nonce_str = str(nonce) if nonce is not None else secrets.token_urlsafe(18)
    clean_route = normalize_canonical_adbrain_route(route_path)
    body_bytes = bytes(raw_body) if isinstance(raw_body, (bytes, bytearray)) else str(raw_body or "").encode("utf-8")
    body_sha256 = hashlib.sha256(body_bytes).hexdigest()
    canonical = f"{str(method or 'GET').upper()}\n{clean_route}\n{ts_str}\n{nonce_str}\n{body_sha256}"
    sign = hmac.new((secret or "").encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    return {
        "X-AdBrain-Site": str(site_id)[:128],
        "X-AdBrain-Time": ts_str,
        "X-AdBrain-Nonce": nonce_str,
        "X-AdBrain-Sign": sign,
    }


def compute_hmac_signature(secret: str, raw_body: bytes) -> str:
    """Legacy helper retained for unit helpers; live requests always use `build_adbrain_bridge_headers`."""
    return hmac.new((secret or "local-hmac-secret").encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def build_rest_route_url(base_url: str, route_path: str, query_params: dict[str, Any] | None = None) -> str:
    """Build live endpoint URL supporting both:
    - Official `peptide-core 0.34.13` `base_url`: `https://www.korgavex.com/wp-json/peptide/v1/adbrain/` -> `{base_url}{subpath}`
    - Explicit `?rest_route=` base URL -> `https://www.korgavex.com/?rest_route=/peptide/v1/adbrain/{subpath}`
    - Bare storefront origin `https://www.korgavex.com` -> `/?rest_route=/peptide/v1/adbrain/{subpath}`
    """
    base_raw = str(base_url or "").strip()
    clean_route = normalize_canonical_adbrain_route(route_path)
    subpath = clean_route[len(ADBRAIN_ROUTE_PREFIX) :].lstrip("/") if clean_route.startswith(ADBRAIN_ROUTE_PREFIX) else clean_route.lstrip("/")
    filtered_q = {k: str(v) for k, v in (query_params or {}).items() if v is not None and str(v) != ""}
    qs_encoded = urllib.parse.urlencode(filtered_q) if filtered_q else ""

    low_base = base_raw.lower()
    if "/wp-json/peptide/v1/adbrain" in low_base or low_base.rstrip("/").endswith("/peptide/v1/adbrain"):
        root = base_raw.split("?", 1)[0].rstrip("/") + "/"
        url = f"{root}{subpath}"
        if qs_encoded:
            url = f"{url}?{qs_encoded}"
        return url

    if "rest_route=" in low_base:
        parsed = urllib.parse.urlparse(base_raw)
        origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else base_raw.split("?", 1)[0].rstrip("/")
        url = f"{origin}/?rest_route={clean_route}"
        if qs_encoded:
            url = f"{url}&{qs_encoded}"
        return url

    base = base_raw.rstrip("/")
    sep = "&" if "?" in base else "/?"
    url = f"{base}{sep}rest_route={clean_route}"
    if qs_encoded:
        url = f"{url}&{qs_encoded}"
    return url


def build_fallback_rest_route_url(base_url: str, route_path: str, query_params: dict[str, Any] | None = None) -> str | None:
    """When `base_url` uses `/wp-json/peptide/v1/adbrain/` and `/wp-json/` is intercepted by Nginx/CDN,
    produce the official §1 equivalent `https://www.domain/?rest_route=/peptide/v1/adbrain/...` URL.
    """
    base_raw = str(base_url or "").strip()
    if "/wp-json/" not in base_raw.lower():
        return None
    parsed = urllib.parse.urlparse(base_raw)
    if not parsed.scheme or not parsed.netloc:
        return None
    clean_route = normalize_canonical_adbrain_route(route_path)
    filtered_q = {k: str(v) for k, v in (query_params or {}).items() if v is not None and str(v) != ""}
    url = f"{parsed.scheme}://{parsed.netloc}/?rest_route={clean_route}"
    if filtered_q:
        url = f"{url}&{urllib.parse.urlencode(filtered_q)}"
    return url


def _today_in_store_tz(tz_name: str | None) -> str:
    tz_str = str(tz_name or "").strip()
    if tz_str:
        try:
            return datetime.now(ZoneInfo(tz_str)).date().isoformat()
        except Exception:
            # Windows fallback without tzdata for common store timezones
            fixed_offsets = {
                "Asia/Shanghai": 8,
                "Asia/Chongqing": 8,
                "Asia/Hong_Kong": 8,
                "Asia/Singapore": 8,
                "Asia/Tokyo": 9,
                "Europe/London": 0,
                "America/New_York": -5,
                "America/Detroit": -5,
                "America/Chicago": -6,
                "America/Denver": -7,
                "America/Phoenix": -7,
                "America/Los_Angeles": -8,
                "UTC": 0,
            }
            if tz_str in fixed_offsets:
                return datetime.now(timezone(timedelta(hours=fixed_offsets[tz_str]))).date().isoformat()
    return today_pt_str()


def compress_image_to_base64_thumb(image_bytes: bytes, *, max_dim: int = 480, quality: int = 78) -> str:
    """Resize creative image into a lightweight JPEG thumbnail base64 for WP `/creatives/issue` (<=10MB limit)."""
    if not image_bytes:
        return ""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(image_bytes)) as im:
            im = im.convert("RGB")
            im.thumbnail((max_dim, max_dim))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=quality, optimize=True)
            return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return base64.b64encode(image_bytes[:512_000]).decode("ascii")


def build_canonical_landing_url(
    domain: str,
    landing_type: str = "CATEGORY",
    landing_value: str = "bestselling",
    explicit_landing_url: str | None = None,
) -> str:
    """Build canonical landing URL supporting Home, `?vc_catalog_category=...`, `/product/...`, or explicit URL."""
    exp = str(explicit_landing_url or "").strip()
    if exp.startswith(("http://", "https://")):
        return exp
    clean_dom = extract_clean_domain_key(domain)
    if exp.startswith("/"):
        return f"https://www.{clean_dom}{exp}"
    lt = str(landing_type or "CATEGORY").strip().upper()
    val = str(landing_value or "").strip().strip("/")
    if lt == "HOME" or (not val and lt != "PRODUCT"):
        return f"https://www.{clean_dom}/"
    if lt == "PRODUCT":
        return f"https://www.{clean_dom}/product/{val or 'bestselling'}/"
    if val.startswith("?"):
        return f"https://www.{clean_dom}/{val}"
    return f"https://www.{clean_dom}/?vc_catalog_category={urllib.parse.quote(val or 'bestselling')}"


def _extract_error_info(resp: httpx.Response) -> tuple[str, str, bool]:
    """Return `(detail_str, error_code, is_structured_json)` from a bridge error response."""
    try:
        j = resp.json()
        if isinstance(j, dict):
            msg = str(j.get("message") or j.get("error") or j.get("detail") or "").strip()
            code = str(j.get("code") or "").strip()
            hint = BRIDGE_ERROR_HINTS_CN.get(code, "")
            parts = []
            if code:
                parts.append(f"[{code}]")
            if hint:
                parts.append(hint)
            if msg and msg not in hint:
                parts.append(f"({msg})" if hint else msg)
            if parts:
                return " ".join(parts), code, True
    except Exception:
        pass
    txt = (resp.text or "").strip().replace("\n", " ")[:180]
    return f"HTTP {resp.status_code}" + (f": {txt}" if txt else ""), "", False


_OPTIONS_CACHE_LOCK = threading.Lock()
_OPTIONS_TTL_CACHE: dict[tuple[str, str, str], tuple[float, dict[str, Any]]] = {}
_OPTIONS_BG_INFLIGHT: set[tuple[str, str, str]] = set()
_OPTIONS_TTL_SEC = 300.0
_OPTIONS_DISK_STALE_SEC = 86400.0


def _read_disk_options_cache(data_dir: Path, disk_key: str) -> tuple[float, dict[str, Any]] | None:
    p = data_dir / "bridge_options_cache.json"
    if not p.exists():
        return None
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        ent = raw.get(disk_key) if isinstance(raw, dict) else None
        if isinstance(ent, dict) and isinstance(ent.get("data"), dict):
            return float(ent.get("saved_epoch") or 0.0), dict(ent["data"])
    except (ValueError, OSError):
        pass
    return None


def _write_disk_options_cache(data_dir: Path, disk_key: str, norm_data: dict[str, Any]) -> None:
    p = data_dir / "bridge_options_cache.json"
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        existing: dict[str, Any] = {}
        if p.exists():
            try:
                loaded = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    existing = loaded
            except (ValueError, OSError):
                existing = {}
        existing[disk_key] = {"saved_epoch": time.time(), "data": norm_data}
        p.write_text(json.dumps(existing, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


class StoreLinkAPIClient:
    def __init__(self, settings: AppSettings, con: sqlite3.Connection):
        self.settings = settings
        self.con = con
        self.reg = DynamicRegistry(con)
        self._mock_file: Path = settings.data_dir / "mock_store_backend.json"

    def _load_mock_state(self) -> dict[str, Any]:
        if self._mock_file.exists():
            try:
                return json.loads(self._mock_file.read_text(encoding="utf-8"))
            except ValueError:
                pass
        return {"sites": {}, "idempotency": {}}

    def _save_mock_state(self, state: dict[str, Any]) -> None:
        self._mock_file.parent.mkdir(parents=True, exist_ok=True)
        self._mock_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    def _is_mock_for_site(self, site: dict[str, Any]) -> bool:
        """Online sites with a real `http(s)://` non-mock URL NEVER fall back to local mock numbering."""
        base_url = str(site.get("store_api_base_url") or "").strip()
        if not base_url:
            return True
        low = base_url.lower()
        if low.startswith("local://") or "mock" in low:
            return True
        return False

    def _persist_store_timezone(self, site_id: str, store_timezone: Any) -> None:
        tz_val = str(store_timezone or "").strip()
        if not tz_val:
            return
        try:
            self.con.execute(
                "UPDATE sites SET store_timezone = ? WHERE site_id = ? AND COALESCE(store_timezone, '') != ?",
                (tz_val[:64], site_id, tz_val[:64]),
            )
            self.con.commit()
        except sqlite3.Error:
            pass

    def _prune_relinked_ads_from_site_alerts(self, site_id: str, ad_ids: set[str]) -> None:
        if not ad_ids:
            return
        try:
            row = self.con.execute("SELECT bridge_alerts_json FROM sites WHERE site_id = ?", (site_id,)).fetchone()
            if not row or not row["bridge_alerts_json"]:
                return
            alerts = json.loads(row["bridge_alerts_json"])
            if not isinstance(alerts, dict):
                return
            old_unreg = alerts.get("unregistered_ads") or []
            removed_unreg = [x for x in old_unreg if str((x or {}).get("ad_id") or "") in ad_ids]
            new_unreg = [x for x in old_unreg if str((x or {}).get("ad_id") or "") not in ad_ids]
            old_missing = alerts.get("missing_param_ads") or []
            new_missing = [x for x in old_missing if str((x or {}).get("ad_id") or "") not in ad_ids]
            if len(new_unreg) != len(old_unreg) or len(new_missing) != len(old_missing):
                from ..ingestors.store_sync import enrich_site_bridge_alerts

                alerts["unregistered_ads"] = new_unreg
                alerts["missing_param_ads"] = new_missing
                if removed_unreg:
                    removed_vis = sum(max(0, int((x or {}).get("visitors") or 0)) for x in removed_unreg)
                    cur_unreg_vis = max(0, int(alerts.get("unreg_visitors") or 0))
                    if not new_unreg and removed_vis == 0:
                        alerts["unreg_visitors"] = 0
                    else:
                        alerts["unreg_visitors"] = max(0, cur_unreg_vis - removed_vis)
                alerts = enrich_site_bridge_alerts(self.con, site_id, alerts)
                self.con.execute(
                    "UPDATE sites SET bridge_alerts_json = ? WHERE site_id = ?",
                    (json.dumps(alerts, ensure_ascii=False), site_id),
                )
        except Exception:
            pass

    def _record_bridge_telemetry(
        self,
        site_id: str,
        *,
        status: str,
        latency_ms: int | None = None,
        error_msg: str | None = None,
    ) -> None:
        now = utc_now_iso()
        err_clean = (str(error_msg or "").strip()[:240]) or None
        self.con.execute(
            """
            UPDATE sites
            SET bridge_last_sync_at = ?,
                bridge_last_status = ?,
                bridge_last_latency_ms = COALESCE(?, bridge_last_latency_ms),
                bridge_last_error = ?
            WHERE site_id = ?
            """,
            (now, status, latency_ms, err_clean, site_id),
        )
        self.con.commit()

    def _request_live_bridge(
        self,
        site: dict[str, Any],
        method: str,
        route_path: str,
        *,
        query_params: dict[str, Any] | None = None,
        json_payload: dict[str, Any] | None = None,
        record_telemetry: bool = True,
        timeout_override: float | None = None,
    ) -> tuple[dict[str, Any], int]:
        """Execute a signed HTTP request against WP `peptide-core >= 0.34.13` `AdBrain_Bridge`."""
        sid = str(site["site_id"])
        x_site = resolve_x_adbrain_site(site)
        secret = str(site.get("store_api_hmac_secret") or "").strip()
        clean_route = normalize_canonical_adbrain_route(route_path)
        primary_url = build_rest_route_url(site["store_api_base_url"], clean_route, query_params=query_params)
        fallback_url = build_fallback_rest_route_url(site["store_api_base_url"], clean_route, query_params=query_params)
        raw_body = (
            json.dumps(json_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            if json_payload is not None
            else b""
        )
        req_timeout = float(timeout_override) if timeout_override is not None else float(self.settings.store_link_api_timeout)

        def _send_signed_once(target_url: str) -> tuple[httpx.Response, int]:
            hdrs = build_adbrain_bridge_headers(x_site, secret, method, clean_route, raw_body)
            if json_payload is not None:
                hdrs["Content-Type"] = "application/json"
            hdrs["Accept"] = "application/json"
            hdrs["User-Agent"] = "AdBrain-Bridge/1.0"
            t_start = time.perf_counter()
            if httpx.request is not _ORIG_HTTPX_REQUEST:
                r = httpx.request(
                    method.upper(),
                    target_url,
                    content=raw_body if json_payload is not None else None,
                    headers=hdrs,
                    timeout=req_timeout,
                )
            else:
                r = _get_bridge_http_client().request(
                    method.upper(),
                    target_url,
                    content=raw_body if json_payload is not None else None,
                    headers=hdrs,
                    timeout=req_timeout,
                )
            elapsed = max(1, int(round((time.perf_counter() - t_start) * 1000)))
            return r, elapsed

        active_url = primary_url
        resp: httpx.Response | None = None
        latency_ms = 1

        # Handle transient cross-border TLS/TCP handshake drops (`ConnectError` / `RemoteProtocolError` / `ReadError`)
        # and `409 in_progress` idempotency locks with up to 2 short retries using fresh nonces
        is_get = method.upper() == "GET"
        for attempt in range(3):
            t0 = time.perf_counter()
            try:
                resp, latency_ms = _send_signed_once(active_url)
            except httpx.ConnectTimeout as exc:
                if attempt < 2:
                    time.sleep(0.35 * (attempt + 1))
                    continue
                latency_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
                msg = f"独立站双桥接口连接超时（{clean_route}，耗时 {latency_ms}ms）：请检查跨境网络或稍后重试"
                if record_telemetry:
                    self._record_bridge_telemetry(sid, status="ERROR", latency_ms=latency_ms, error_msg=msg)
                raise StoreBridgeError(msg, status_code=504, route_path=clean_route, error_code="timeout") from exc
            except httpx.TimeoutException as exc:
                latency_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
                msg = f"独立站双桥接口请求超时（{clean_route}，耗时 {latency_ms}ms）：区间较长时建议按周分段拉取并检查独立站防火墙放行"
                if record_telemetry:
                    self._record_bridge_telemetry(sid, status="ERROR", latency_ms=latency_ms, error_msg=msg)
                raise StoreBridgeError(msg, status_code=504, route_path=clean_route, error_code="timeout") from exc
            except httpx.HTTPError as exc:
                # `ConnectError` fails during TCP/TLS handshake before any request bytes reach WP (safe for GET & POST);
                # `RemoteProtocolError` / `ReadError` are safe to retry for idempotent GET requests.
                retryable_net = isinstance(exc, httpx.ConnectError) or (
                    is_get and isinstance(exc, (httpx.RemoteProtocolError, httpx.ReadError))
                )
                if retryable_net and attempt < 2:
                    time.sleep(0.35 * (attempt + 1))
                    continue
                latency_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
                msg = f"独立站双桥连接失败（{clean_route}）：{exc.__class__.__name__}"
                if record_telemetry:
                    self._record_bridge_telemetry(sid, status="ERROR", latency_ms=latency_ms, error_msg=msg)
                raise StoreBridgeError(msg, status_code=502, route_path=clean_route, error_code="network_error") from exc

            # Automatic §1 equivalent `/?rest_route=` fallback if `/wp-json/` returned HTML or WP `rest_no_route`
            if fallback_url and active_url != fallback_url:
                detail_tmp, err_code_tmp, is_json_tmp = _extract_error_info(resp)
                if (resp.status_code == 404 and (not is_json_tmp or err_code_tmp == "rest_no_route")) or (
                    resp.status_code == 200 and not resp.text.lstrip().startswith("{")
                ):
                    active_url = fallback_url
                    continue

            # Retry HTTP 409 ONLY for `in_progress` idempotency locks — NEVER retry `creative_in_use`!
            if resp.status_code == 409 and attempt < 2:
                _, err_code_409, _ = _extract_error_info(resp)
                if err_code_409 in ("in_progress", ""):
                    time.sleep(0.8 * (attempt + 1))
                    continue
            break

        assert resp is not None
        if resp.status_code >= 400:
            detail, err_code, _ = _extract_error_info(resp)
            err_reason = ""
            try:
                j_err = resp.json()
                if isinstance(j_err, dict):
                    err_reason = str(j_err.get("reason") or "").strip()
            except Exception:
                pass
            if resp.status_code == 503 or err_code == "bridge_not_configured":
                msg = f"独立站双桥未开启（{clean_route}，{detail}）"
                out_status = 503
            elif resp.status_code in (401, 403):
                msg = f"独立站双桥 HMAC 验签被拒绝（{clean_route}，{detail}）"
                out_status = resp.status_code
            else:
                msg = f"独立站双桥返回错误（{clean_route}，{detail}）"
                out_status = 502 if resp.status_code >= 500 else resp.status_code
            if record_telemetry:
                self._record_bridge_telemetry(sid, status="ERROR", latency_ms=latency_ms, error_msg=msg)
            raise StoreBridgeError(
                msg,
                status_code=out_status,
                route_path=clean_route,
                error_code=err_code,
                reason=err_reason,
            )

        try:
            body = resp.json()
        except ValueError as exc:
            msg = f"独立站双桥返回非 JSON 响应（{clean_route}，可能被缓存插件或防爬页拦截，请核对 base_url）"
            if record_telemetry:
                self._record_bridge_telemetry(sid, status="ERROR", latency_ms=latency_ms, error_msg=msg)
            raise StoreBridgeError(msg, status_code=502, route_path=clean_route, error_code="non_json") from exc

        if isinstance(body, dict) and body.get("ok") is False:
            err_code = str(body.get("code") or "bridge_error").strip()
            err_reason = str(body.get("reason") or "").strip()
            raw_msg = str(body.get("message") or "").strip()
            hint = BRIDGE_ERROR_HINTS_CN.get(err_code, raw_msg or "独立站返回失败")
            msg = f"独立站双桥返回失败（{clean_route}，[{err_code}] {hint}）"
            if record_telemetry:
                self._record_bridge_telemetry(sid, status="ERROR", latency_ms=latency_ms, error_msg=msg)
            raise StoreBridgeError(
                msg,
                status_code=409 if err_code == "creative_in_use" else 400,
                route_path=clean_route,
                error_code=err_code,
                reason=err_reason,
            )

        data = body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else body
        if not isinstance(data, dict):
            data = {"raw": data}
        if data.get("store_timezone"):
            self._persist_store_timezone(sid, data.get("store_timezone"))
        if record_telemetry:
            self._record_bridge_telemetry(sid, status="OK", latency_ms=latency_ms, error_msg=None)
        return data, latency_ms

    def _default_mock_options(self, site: dict[str, Any]) -> dict[str, Any]:
        clean_dom = extract_clean_domain_key(site.get("active_clean_domain"))
        skus = [
            {
                "value": r["sku_code"].lower(),
                "label": (
                    f"单品页: {r['sku_code']} ({r['spec_label']}) — ${r['retail_price_usd']:g}"
                    if float(r["retail_price_usd"] or 0.0) > 0
                    else f"单品页: {r['sku_code']} ({r['spec_label']}) — 待配售价"
                ),
                "url": f"https://www.{clean_dom}/product/{r['sku_code'].lower()}/",
            }
            for r in self.con.execute(
                "SELECT sku_code, spec_label, retail_price_usd FROM sku_catalog_margins WHERE is_promoted_focus = 1 ORDER BY (retail_price_usd > 0) DESC, sku_code LIMIT 20"
            ).fetchall()
        ]
        categories = [
            {"value": "bestselling", "label": "专辑页: Bestselling (全站热销合集)", "url": f"https://www.{clean_dom}/?vc_catalog_category=bestselling"},
            {"value": "glp-research-series", "label": "专辑页: GLP Research Series (核心代谢系列)", "url": f"https://www.{clean_dom}/?vc_catalog_category=glp-research-series"},
            {"value": "repair-recovery-kits", "label": "专辑页: Repair & Recovery Kits (修复组合专辑)", "url": f"https://www.{clean_dom}/?vc_catalog_category=repair-recovery-kits"},
            {"value": "wholesale-10vial-kits", "label": "专辑页: 10-Vial Blister Kits (10支吸塑盒专区)", "url": f"https://www.{clean_dom}/?vc_catalog_category=wholesale-10vial-kits"},
        ]
        landing_pages = [
            {"type": "HOME", "value": "", "label": f"首页: https://www.{clean_dom}/", "url": f"https://www.{clean_dom}/", "group": "home"},
            *[{"type": "CATEGORY", "value": c["value"], "label": c["label"], "url": c["url"], "group": "category"} for c in categories],
            *[{"type": "PRODUCT", "value": p["value"], "label": p["label"], "url": p["url"], "group": "product"} for p in skus],
        ]
        hooks = ["发货速度", "现货库存", "工厂源头", "价格阶梯", "冷链纯度"]
        formats = ["单图", "轮播图", "视频"]
        angles = ["纯度", "信任", "性价比", "冷链", "隐私包装"]
        langs = ["英文", "西班牙语", "法语", "德语", "阿拉伯语"]
        return {
            "site_id": site["site_id"],
            "domain": site["active_clean_domain"],
            "store_timezone": site.get("store_timezone") or "America/Los_Angeles",
            "home_url": f"https://www.{clean_dom}/",
            "url_template": UTM_MACRO_SUFFIX,
            "hooks": hooks,
            "formats": formats,
            "selling_points": angles,
            "languages": langs,
            "vocab": {"hook": hooks, "fmt": formats, "angle": angles, "lang": langs},
            "vocab_catalog": {
                "hook": [{"attr": "hook", "value": x, "label": x, "required": True} for x in hooks],
                "fmt": [{"attr": "fmt", "value": x, "label": x, "required": True} for x in formats],
                "angle": [{"attr": "angle", "value": x, "label": x, "required": True} for x in angles],
                "lang": [{"attr": "lang", "value": x, "label": x, "required": False} for x in langs],
            },
            "categories": categories,
            "products": skus,
            "landing_pages": landing_pages,
            "supports_lp_ver": True,
            "mode": "MOCK_STORE_ISSUER",
        }

    def _normalize_live_options(self, site: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Normalize WP `/peptide/v1/adbrain/options` supporting both:
        - Official `peptide-core 0.34.13` list `vocab`: `[{"attr": "hook", "value": "lab", "label": "检测报告", "required": true}, ...]`
        - Dict `vocab`: `{"hook": [...], "fmt": [...], "angle": [...], "lang": [...]}`
        while preserving `store_timezone`, `home_url`, `url_template`, and `landing_pages` whitelist.
        """
        raw_vocab = payload.get("vocab")
        vocab_catalog: dict[str, list[dict[str, Any]]] = {"hook": [], "fmt": [], "angle": [], "lang": []}

        attr_alias = {
            "hook": "hook",
            "hooks": "hook",
            "fmt": "fmt",
            "format": "fmt",
            "formats": "fmt",
            "angle": "angle",
            "angles": "angle",
            "selling_point": "angle",
            "selling_points": "angle",
            "lang": "lang",
            "langs": "lang",
            "language": "lang",
            "languages": "lang",
        }

        if isinstance(raw_vocab, list):
            for entry in raw_vocab:
                if not isinstance(entry, dict):
                    continue
                ak = attr_alias.get(str(entry.get("attr") or "").strip().lower())
                if not ak:
                    continue
                val = str(entry.get("value") or entry.get("label") or "").strip()
                lbl = html.unescape(str(entry.get("label") or entry.get("value") or "").strip())
                if val or lbl:
                    vocab_catalog[ak].append(
                        {
                            "attr": ak,
                            "value": val or lbl,
                            "label": lbl or val,
                            "required": bool(entry.get("required", ak != "lang")),
                        }
                    )
        elif isinstance(raw_vocab, dict):
            for raw_k, raw_items in raw_vocab.items():
                ak = attr_alias.get(str(raw_k or "").strip().lower())
                if not ak:
                    continue
                if isinstance(raw_items, dict):
                    for k, v in raw_items.items():
                        val = str(k or v).strip()
                        lbl = str(v or k).strip()
                        if val:
                            vocab_catalog[ak].append({"attr": ak, "value": val, "label": lbl, "required": ak != "lang"})
                elif isinstance(raw_items, list):
                    for it in raw_items:
                        if isinstance(it, dict):
                            val = str(it.get("value") or it.get("label") or it.get("name") or "").strip()
                            lbl = str(it.get("label") or it.get("value") or it.get("name") or "").strip()
                        else:
                            val = lbl = str(it or "").strip()
                        if val:
                            vocab_catalog[ak].append({"attr": ak, "value": val, "label": lbl, "required": ak != "lang"})

        def _labels_from_catalog(attr_key: str, top_key: str, fallback: list[str]) -> list[str]:
            if vocab_catalog.get(attr_key):
                seen: list[str] = []
                for item in vocab_catalog[attr_key]:
                    disp = str(item.get("label") or item.get("value") or "").strip()
                    if disp and disp not in seen:
                        seen.append(disp)
                if seen:
                    return seen
            top_raw = payload.get(top_key)
            if isinstance(top_raw, list):
                out = [str(x.get("label") or x.get("value") if isinstance(x, dict) else x).strip() for x in top_raw]
                out = [x for x in out if x]
                if out:
                    return out
            return fallback

        hooks = _labels_from_catalog("hook", "hooks", ["发货速度", "现货库存", "工厂源头"])
        formats = _labels_from_catalog("fmt", "formats", ["单图", "轮播图", "视频"])
        angles = _labels_from_catalog("angle", "selling_points", ["纯度", "信任", "性价比"])
        langs = _labels_from_catalog("lang", "languages", ["英文", "西班牙语"])

        clean_dom = extract_clean_domain_key(site.get("active_clean_domain"))
        home_url = str(payload.get("home_url") or (f"https://www.{clean_dom}/" if clean_dom else "")).strip()
        store_tz = str(payload.get("store_timezone") or site.get("store_timezone") or "America/New_York").strip()
        url_template = str(payload.get("url_template") or UTM_MACRO_SUFFIX).strip()

        raw_lps = payload.get("landing_pages") if isinstance(payload.get("landing_pages"), list) else []
        landing_pages: list[dict[str, Any]] = []
        categories: list[dict[str, Any]] = []
        products: list[dict[str, Any]] = []
        for lp in raw_lps:
            if not isinstance(lp, dict):
                continue
            lp_url = str(lp.get("url") or lp.get("landing_url") or "").strip()
            if not lp_url:
                continue
            lp_label = html.unescape(str(lp.get("label") or lp.get("title") or lp_url).strip())
            lp_group = html.unescape(str(lp.get("group") or "").strip())
            lp_type_raw = str(lp.get("type") or lp.get("kind") or "").strip().upper()
            parsed = urllib.parse.urlparse(lp_url)
            path_clean = parsed.path.strip("/")
            if not lp_type_raw:
                if "/product/" in parsed.path or lp_group.lower() in ("product", "products", "单品", "商品页"):
                    lp_type_raw = "PRODUCT"
                elif (
                    "vc_catalog_category=" in lp_url
                    or "/product-category/" in parsed.path
                    or path_clean in ("shop", "products", "catalog", "collections")
                    or lp_group.lower() in ("category", "categories", "catalog", "shop", "分类", "专辑", "专辑页")
                ):
                    lp_type_raw = "CATEGORY"
                elif not path_clean and not parsed.query:
                    lp_type_raw = "HOME"
                else:
                    lp_type_raw = "CATEGORY"
            lp_val = str(lp.get("value") or lp.get("slug") or "").strip()
            if not lp_val and lp_url:
                qs = urllib.parse.parse_qs(parsed.query)
                if "vc_catalog_category" in qs and qs["vc_catalog_category"]:
                    lp_val = qs["vc_catalog_category"][0]
                elif "/product-category/" in parsed.path:
                    lp_val = parsed.path.split("/product-category/", 1)[1].strip("/")
                elif "/product/" in parsed.path:
                    lp_val = parsed.path.split("/product/", 1)[1].strip("/")
                elif path_clean:
                    lp_val = path_clean
            item = {
                "type": lp_type_raw,
                "value": lp_val,
                "label": lp_label,
                "url": lp_url,
                "group": lp_group or ("首页" if lp_type_raw == "HOME" else ("专辑页" if lp_type_raw == "CATEGORY" else "商品页")),
            }
            landing_pages.append(item)
            if lp_type_raw == "CATEGORY":
                categories.append(item)
            elif lp_type_raw == "PRODUCT":
                products.append(item)

        bestselling_lp = next(
            (
                c["url"]
                for c in categories
                if c.get("value", "").lower() == "bestselling"
                or "bestselling" in str(c.get("url") or "").lower()
                or "bestselling" in str(c.get("label") or "").lower()
            ),
            None,
        )
        default_landing_url = bestselling_lp or (categories[0]["url"] if categories else (home_url or (landing_pages[0]["url"] if landing_pages else "")))

        return {
            "site_id": site["site_id"],
            "domain": site["active_clean_domain"],
            "store_timezone": store_tz,
            "home_url": home_url,
            "default_landing_url": default_landing_url,
            "url_template": url_template,
            "hooks": hooks,
            "formats": formats,
            "selling_points": angles,
            "languages": langs,
            "vocab": {"hook": hooks, "fmt": formats, "angle": angles, "lang": langs},
            "vocab_catalog": vocab_catalog,
            "categories": categories,
            "products": products,
            "landing_pages": landing_pages,
            "supports_lp_ver": True,
            "mode": "LIVE_STORE_API",
        }

    # 1. GET /peptide/v1/adbrain/options
    def _spawn_bg_options_refresh(self, site: dict[str, Any], cache_key: tuple[str, str, str], disk_key: str) -> None:
        with _OPTIONS_CACHE_LOCK:
            if cache_key in _OPTIONS_BG_INFLIGHT:
                return
            _OPTIONS_BG_INFLIGHT.add(cache_key)
        site_snap = dict(site)
        settings_ref = self.settings

        def _bg():
            from ..db.schema import connect_db

            wcon = None
            try:
                wcon = connect_db(settings_ref.db_path)
                cli = StoreLinkAPIClient(settings_ref, wcon)
                data, _ = cli._request_live_bridge(site_snap, "GET", ROUTE_OPTIONS, record_telemetry=False)
                norm = cli._normalize_live_options(site_snap, data)
                with _OPTIONS_CACHE_LOCK:
                    _OPTIONS_TTL_CACHE[cache_key] = (time.monotonic(), dict(norm))
                _write_disk_options_cache(settings_ref.data_dir, disk_key, norm)
            except Exception:
                pass
            finally:
                if wcon is not None:
                    try:
                        wcon.close()
                    except Exception:
                        pass
                with _OPTIONS_CACHE_LOCK:
                    _OPTIONS_BG_INFLIGHT.discard(cache_key)

        threading.Thread(target=_bg, daemon=True, name=f"wp-opts-{site_snap.get('site_id', 'x')}").start()

    def get_link_options(self, site_id: str, *, use_cache: bool = False) -> dict[str, Any]:
        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")
        if not self._is_mock_for_site(site):
            base_u = str(site.get("store_api_base_url") or "")
            cache_key = (str(self.settings.db_path), str(site_id), base_u)
            disk_key = f"{site_id}::{base_u}"
            stale_hit = None
            if use_cache:
                with _OPTIONS_CACHE_LOCK:
                    hit = _OPTIONS_TTL_CACHE.get(cache_key)
                    if hit:
                        age = time.monotonic() - hit[0]
                        if age < _OPTIONS_TTL_SEC:
                            return dict(hit[1])
                        if age < 21600.0:
                            stale_hit = dict(hit[1])
                if stale_hit is not None:
                    self._spawn_bg_options_refresh(site, cache_key, disk_key)
                    return stale_hit
                disk_hit = _read_disk_options_cache(self.settings.data_dir, disk_key)
                if disk_hit is not None:
                    saved_ep, saved_data = disk_hit
                    disk_age = max(0.0, time.time() - saved_ep)
                    if disk_age < _OPTIONS_DISK_STALE_SEC:
                        with _OPTIONS_CACHE_LOCK:
                            _OPTIONS_TTL_CACHE[cache_key] = (
                                time.monotonic() - min(disk_age, _OPTIONS_TTL_SEC),
                                dict(saved_data),
                            )
                        if disk_age >= _OPTIONS_TTL_SEC:
                            self._spawn_bg_options_refresh(site, cache_key, disk_key)
                        return dict(saved_data)
            try:
                data, _ = self._request_live_bridge(site, "GET", ROUTE_OPTIONS, record_telemetry=False)
            except StoreBridgeError:
                if use_cache and stale_hit is not None:
                    return stale_hit
                raise
            norm = self._normalize_live_options(site, data)
            with _OPTIONS_CACHE_LOCK:
                _OPTIONS_TTL_CACHE[cache_key] = (time.monotonic(), dict(norm))
            _write_disk_options_cache(self.settings.data_dir, disk_key, norm)
            return norm
        return self._default_mock_options(site)

    def _build_tracking_url(
        self,
        domain: str,
        landing_type: str,
        landing_value: str,
        cr_code: str,
        *,
        explicit_landing_url: str | None = None,
        lp_ver: str = "",
    ) -> str:
        base_lp = build_canonical_landing_url(domain, landing_type, landing_value, explicit_landing_url=explicit_landing_url)
        ver_part = f"&lp_ver={urllib.parse.quote(lp_ver)}" if lp_ver else ""
        if "?" in base_lp:
            path_part, qs_part = base_lp.split("?", 1)
            return f"{path_part}?cr={cr_code}&{qs_part}{ver_part}&{UTM_MACRO_SUFFIX}"
        return f"{base_lp}?cr={cr_code}{ver_part}&{UTM_MACRO_SUFFIX}"

    # 2. POST /peptide/v1/adbrain/creatives/issue
    def register_creative_link(self, site_id: str, request_payload: dict[str, Any]) -> dict[str, Any]:
        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")
        idem_key = sanitize_idempotency_key(str(request_payload.get("idempotency_key") or ""))

        lp_ver = validate_lp_ver(request_payload.get("lp_ver"))
        l_type = str(request_payload.get("landing_type") or "CATEGORY").strip().upper()
        l_val = str(request_payload.get("landing_value") or "").strip()
        landing_url = build_canonical_landing_url(
            site["active_clean_domain"],
            l_type,
            l_val or ("bestselling" if l_type != "HOME" else ""),
            explicit_landing_url=request_payload.get("landing_url"),
        )

        # Build compressed thumbnail base64 for WP `/creatives/issue` (<= 10 MB decoded)
        thumb_b64 = str(request_payload.get("image_base64") or "").strip()
        image_filename = str(request_payload.get("image_filename") or "").strip()
        if not thumb_b64:
            assets = request_payload.get("assets") or []
            if isinstance(assets, list) and assets and isinstance(assets[0], dict) and assets[0].get("content_base64"):
                if not image_filename:
                    image_filename = str(assets[0].get("filename") or "creative.jpg").strip()
                try:
                    raw_img = base64.b64decode(assets[0]["content_base64"])
                    thumb_b64 = compress_image_to_base64_thumb(raw_img)
                except Exception:
                    thumb_b64 = str(assets[0]["content_base64"])

        attrs_in = request_payload.get("attrs") if isinstance(request_payload.get("attrs"), dict) else {}
        attrs_obj: dict[str, str] = {
            "hook": str(attrs_in.get("hook") or request_payload.get("hook_tag") or "").strip(),
            "fmt": str(attrs_in.get("fmt") or request_payload.get("format_tag") or "").strip(),
            "angle": str(attrs_in.get("angle") or request_payload.get("selling_point_tag") or "").strip(),
        }
        lang_val = str(attrs_in.get("lang") or request_payload.get("lang_tag") or "").strip()
        if lang_val:
            attrs_obj["lang"] = lang_val

        wp_payload: dict[str, Any] = {
            "idempotency_key": idem_key,
            "attrs": attrs_obj,
            "landing_url": landing_url,
        }
        if lp_ver:
            wp_payload["lp_ver"] = lp_ver
        note_str = str(request_payload.get("note") or request_payload.get("remark") or "").strip()
        if note_str:
            wp_payload["note"] = note_str
        want_code = str(request_payload.get("want_code") or "").strip().upper()
        if want_code and WANT_CODE_RE.match(want_code):
            wp_payload["want_code"] = want_code
        from_ad_id = str(request_payload.get("from_ad_id") or "").strip()
        if from_ad_id and AD_ID_DIGITS_RE.match(from_ad_id):
            wp_payload["from_ad_id"] = from_ad_id
        if thumb_b64:
            wp_payload["image_base64"] = thumb_b64
            if image_filename:
                wp_payload["image_filename"] = image_filename[:96]

        # IRON LAW: Online sites MUST call real WP `/peptide/v1/adbrain/creatives/issue` and NEVER silently mock!
        if not self._is_mock_for_site(site):
            try:
                out, latency_ms = self._request_live_bridge(site, "POST", ROUTE_ISSUE, json_payload=wp_payload, record_telemetry=True)
            except StoreBridgeError as exc:
                raise StoreBridgeError(
                    f"线上独立站发号失败（{exc}），已严禁本地伪造 Cxxxx 编号以防撞号成 UNREG，请先排查独立站双桥连接后重试。",
                    status_code=exc.status_code,
                    route_path=ROUTE_ISSUE,
                    error_code=exc.error_code,
                ) from exc

            cr_code = str(out.get("code") or out.get("cr_code") or out.get("cr") or "").strip().upper()
            tracking_url = str(out.get("tracking_url") or out.get("url") or out.get("track_url") or "").strip()
            if not cr_code or not tracking_url:
                raise StoreBridgeError(
                    "独立站发号接口返回缺少 code 或 tracking_url，已中止签发，请核对独立站 peptide-core 版本（需 >= 0.34.13）。",
                    status_code=502,
                    route_path=ROUTE_ISSUE,
                )
            if from_ad_id and bool(out.get("relinked")):
                self._prune_relinked_ads_from_site_alerts(site_id, {from_ad_id})
            return {
                "site_id": site_id,
                "code": cr_code,
                "cr_code": cr_code,
                "landing_type": l_type,
                "landing_value": l_val,
                "landing_url": str(out.get("landing_url") or landing_url),
                "landing_label": str(out.get("landing_label") or ""),
                "lp_ver": str(out.get("lp_ver") if out.get("lp_ver") is not None else lp_ver),
                "thumb_url": str(out.get("thumb_url") or ""),
                "tracking_url": tracking_url,
                "suggested_ad_name": str(out.get("suggested_ad_name") or ""),
                "attrs": out.get("attrs") if isinstance(out.get("attrs"), dict) else attrs_obj,
                "attr_notes": out.get("attr_notes") if isinstance(out.get("attr_notes"), list) else [],
                "warnings": out.get("warnings") if isinstance(out.get("warnings"), list) else [],
                "from_ad_id": str(out.get("from_ad_id") or from_ad_id or ""),
                "relinked": bool(out.get("relinked")),
                "idempotent_replay": bool(out.get("idempotent_replay") or out.get("replayed")),
                "created_at_gmt": str(out.get("created_at") or out.get("created_at_gmt") or utc_now_iso()),
                "issuer_mode": "LIVE_STORE_API",
                "latency_ms": latency_ms,
                "signature_verified": True,
            }

        # Local deterministic Store Simulator (strictly restricted to `local://` / `mock` demo & test sites!)
        state = self._load_mock_state()
        if idem_key in state["idempotency"]:
            cached = dict(state["idempotency"][idem_key])
            cached["idempotent_replay"] = True
            return cached

        existing_max = 0
        for r in self.con.execute(
            "SELECT store_cr_code FROM creatives_vault WHERE site_id = ? AND store_cr_code IS NOT NULL",
            (site_id,),
        ).fetchall():
            code_str = str(r["store_cr_code"] or "")
            if code_str.upper().startswith("C") and code_str[1:].isdigit():
                existing_max = max(existing_max, int(code_str[1:]))

        site_bucket = state["sites"].setdefault(site_id, {"seq": existing_max, "links": {}, "reclaimed": []})
        if want_code and WANT_CODE_RE.match(want_code) and want_code not in site_bucket["links"]:
            cr_code = want_code
        else:
            site_bucket["seq"] = max(int(site_bucket.get("seq") or 0), existing_max) + 1
            cr_code = f"C{site_bucket['seq']:04d}"

        tracking_url = self._build_tracking_url(
            site["active_clean_domain"],
            l_type,
            l_val or ("bestselling" if l_type != "HOME" else ""),
            cr_code,
            explicit_landing_url=request_payload.get("landing_url"),
            lp_ver=lp_ver,
        )
        now = utc_now_iso()
        hdrs = build_adbrain_bridge_headers(
            resolve_x_adbrain_site(site),
            site.get("store_api_hmac_secret") or "local-hmac-secret",
            "POST",
            ROUTE_ISSUE,
            json.dumps(wp_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
        )

        issued = {
            "site_id": site_id,
            "code": cr_code,
            "cr_code": cr_code,
            "landing_type": l_type,
            "landing_value": l_val or ("bestselling" if l_type != "HOME" else ""),
            "landing_url": landing_url,
            "lp_ver": lp_ver,
            "landing_label": f"{'首页' if l_type == 'HOME' else ('单品页' if l_type == 'PRODUCT' else '专辑页')}: {l_val or '/'}",
            "tracking_url": tracking_url,
            "suggested_ad_name": f"{cr_code}_hook-{attrs_obj.get('hook','lab')}_fmt-{attrs_obj.get('fmt','image')}",
            "attrs": attrs_obj,
            "attr_notes": [],
            "warnings": [],
            "created_at_gmt": now,
            "issuer_mode": "MOCK_STORE_ISSUER",
            "signature_verified": bool(hdrs.get("X-AdBrain-Sign")),
        }
        site_bucket["links"][cr_code] = issued
        state["idempotency"][idem_key] = issued
        self._save_mock_state(state)
        return issued

    # 3. POST /peptide/v1/adbrain/creatives/update-landing
    def update_creative_landing(
        self,
        site_id: str,
        cr_code: str,
        landing_type: str | None = "CATEGORY",
        landing_value: str | None = "",
        *,
        landing_url: str | None = None,
        lp_ver: str | None = None,
    ) -> dict[str, Any]:
        """Update creative landing page &/or `lp_ver` per `peptide-core 0.34.13` §6:
        Request JSON: `{"code": "C0123", "landing_url": "...", "lp_ver": "v3"}` (only sends modified fields;
        `landing_url: ""` resets to home; `lp_ver: ""` removes version).
        """
        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")
        clean_code = str(cr_code or "").strip().upper()
        if not clean_code:
            raise ValueError("缺少素材编号 code")
        clean_lp_ver = validate_lp_ver(lp_ver) if lp_ver is not None else None
        lt = str(landing_type or "CATEGORY").strip().upper()
        lv = str(landing_value or "").strip()

        # Respect `landing_url == ""` ("空串 = 改回首页") vs explicit URL vs type/value builder
        reset_to_home = landing_url is not None and str(landing_url).strip() == "" and lt == "HOME"
        if landing_url is not None and str(landing_url).strip() == "" and landing_type is None:
            reset_to_home = True

        if reset_to_home:
            target_lp_url = build_canonical_landing_url(site["active_clean_domain"], "HOME", "")
            wp_landing_arg: str | None = ""
        elif landing_url is not None and str(landing_url).strip():
            target_lp_url = build_canonical_landing_url(site["active_clean_domain"], lt, lv, explicit_landing_url=landing_url)
            wp_landing_arg = target_lp_url
        elif landing_type is not None or landing_value is not None:
            target_lp_url = build_canonical_landing_url(
                site["active_clean_domain"],
                lt,
                lv or ("bestselling" if lt != "HOME" else ""),
            )
            wp_landing_arg = "" if lt == "HOME" and landing_url == "" else target_lp_url
        else:
            target_lp_url = ""
            wp_landing_arg = None

        new_url = None
        landing_label = ""
        resolved_lp_ver = clean_lp_ver if clean_lp_ver is not None else ""
        if not self._is_mock_for_site(site):
            wp_payload: dict[str, Any] = {"code": clean_code}
            if wp_landing_arg is not None:
                wp_payload["landing_url"] = wp_landing_arg
            if clean_lp_ver is not None:
                wp_payload["lp_ver"] = clean_lp_ver
            data, _ = self._request_live_bridge(site, "POST", ROUTE_UPDATE_LANDING, json_payload=wp_payload, record_telemetry=True)
            new_url = str(data.get("tracking_url") or data.get("url") or "").strip() or None
            if data.get("landing_url"):
                target_lp_url = str(data["landing_url"]).strip()
            landing_label = str(data.get("landing_label") or "").strip()
            if data.get("lp_ver") is not None:
                resolved_lp_ver = str(data.get("lp_ver") or "").strip()

        global_cr_id = f"{site_id}_{clean_code}"
        if clean_lp_ver is None:
            cur_row = self.con.execute("SELECT lp_ver FROM creatives_vault WHERE global_cr_id = ?", (global_cr_id,)).fetchone()
            if cur_row and not resolved_lp_ver:
                resolved_lp_ver = str(cur_row["lp_ver"] or "")

        if not new_url:
            new_url = self._build_tracking_url(
                site["active_clean_domain"],
                lt,
                lv or ("bestselling" if lt != "HOME" else ""),
                clean_code,
                explicit_landing_url=target_lp_url or landing_url,
                lp_ver=resolved_lp_ver,
            )

        if clean_lp_ver is not None:
            self.con.execute(
                """
                UPDATE creatives_vault
                SET landing_type = ?,
                    landing_value = ?,
                    lp_ver = NULLIF(?, ''),
                    tracking_url = ?,
                    url_needs_meta_sync = 1
                WHERE global_cr_id = ?
                """,
                (lt, lv, resolved_lp_ver, new_url, global_cr_id),
            )
        else:
            self.con.execute(
                """
                UPDATE creatives_vault
                SET landing_type = ?,
                    landing_value = ?,
                    tracking_url = ?,
                    url_needs_meta_sync = 1
                WHERE global_cr_id = ?
                """,
                (lt, lv, new_url, global_cr_id),
            )
        self.con.commit()
        return {
            "ok": True,
            "global_cr_id": global_cr_id,
            "code": clean_code,
            "cr_code": clean_code,
            "landing_type": lt,
            "landing_value": lv,
            "landing_url": target_lp_url,
            "landing_label": landing_label,
            "lp_ver": resolved_lp_ver,
            "tracking_url": new_url,
            "url_needs_meta_sync": 1,
            "alert_banner": "⚠️ 落地页已变更！请立即复制新的 tracking_url 前往 Meta 广告后台替换所有在投旧链接！",
        }

    # 4. POST /peptide/v1/adbrain/creatives/relink-ad
    def sync_reclaimed_ads(self, site_id: str, manual_items: list[dict[str, str]] | None = None) -> dict[str, Any]:
        """Push manual '去素材库归位' (`{"ad_id": "<6-25 digits>", "code": "C0123"}`) to WP `/creatives/relink-ad`
        on live sites & backfill local DB. Non-numeric local CSV rows skip remote call safely without 400 `bad_ad_id`.
        """
        from ..ingestors.store_sync import _ensure_catalog_creative_row, reconcile_all_attributions

        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")

        items = list(manual_items or [])
        is_live = not self._is_mock_for_site(site)

        now = utc_now_iso()
        synced_count = 0
        remote_relinked = 0
        direct_backfilled = 0
        skipped_remote_non_numeric: list[str] = []

        for it in items:
            ad_id = str(it.get("ad_id") or it.get("meta_ad_id") or "").strip()
            cr_code = str(it.get("code") or it.get("cr_code") or it.get("reclaimed_cr_code") or "").strip().upper()
            ad_name = str(it.get("ad_name") or it.get("meta_ad_name") or it.get("campaign_name_raw") or "").strip()
            if (not ad_id and not ad_name) or not cr_code or cr_code in ("UNREG", "UNREGISTERED", "*"):
                continue

            if is_live:
                if AD_ID_DIGITS_RE.match(ad_id):
                    self._request_live_bridge(
                        site,
                        "POST",
                        ROUTE_RELINK_AD,
                        json_payload={"ad_id": ad_id, "code": cr_code},
                        record_telemetry=True,
                    )
                    remote_relinked += 1
                    _ensure_catalog_creative_row(self.con, site_id, cr_code)
                else:
                    skipped_remote_non_numeric.append(ad_id or ad_name)

            global_cr_id = f"{site_id}_{cr_code}"
            exists = self.con.execute("SELECT 1 FROM creatives_vault WHERE global_cr_id = ?", (global_cr_id,)).fetchone()
            if not exists:
                continue
            synthetic_key = ad_id or f"NAME::{ad_name}"
            self.con.execute(
                """
                INSERT INTO store_reclaimed_ads_map (site_id, meta_ad_id, meta_ad_name, reclaimed_cr_code, global_cr_id, synced_at_gmt)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(site_id, meta_ad_id) DO UPDATE SET
                    meta_ad_name = COALESCE(NULLIF(excluded.meta_ad_name,''), meta_ad_name),
                    reclaimed_cr_code = excluded.reclaimed_cr_code,
                    global_cr_id = excluded.global_cr_id,
                    synced_at_gmt = excluded.synced_at_gmt
                """,
                (site_id, synthetic_key, ad_name, cr_code, global_cr_id, now),
            )
            synced_count += 1
            cur = self.con.execute(
                """
                UPDATE ad_insights_snapshots
                SET global_cr_id = ?,
                    is_unregistered_wild = 0,
                    cohort_mode = CASE
                        WHEN COALESCE(cohort_mode, '') = 'legacy_unverified' AND UPPER(COALESCE(country_code, 'US')) IN ('US', 'PR') THEN 'standard_abo'
                        ELSE COALESCE(NULLIF(cohort_mode, ''), 'standard_abo')
                    END
                WHERE site_id = ?
                  AND (
                      (? != '' AND ad_id = ?)
                      OR (
                          ? = ''
                          AND ? != ''
                          AND (COALESCE(ad_id, '') = '' OR is_unregistered_wild = 1)
                          AND COALESCE(NULLIF(ad_name, ''), campaign_name_raw) = ?
                      )
                  )
                  AND (COALESCE(global_cr_id, '') != ? OR is_unregistered_wild = 1)
                """,
                (global_cr_id, site_id, ad_id, ad_id, ad_id, ad_name, ad_name, global_cr_id),
            )
            direct_backfilled += max(0, int(cur.rowcount or 0))

        relinked_ids = {str(it.get("ad_id") or it.get("meta_ad_id") or "").strip() for it in items if str(it.get("ad_id") or it.get("meta_ad_id") or "").strip()}
        if relinked_ids:
            self._prune_relinked_ads_from_site_alerts(site_id, relinked_ids)
        self.con.commit()
        rec = reconcile_all_attributions(self.con, site_id=site_id)
        backfilled_ads = direct_backfilled + int(rec.get("stitched_ad_snapshots") or 0)
        backfilled_orders = int(rec.get("stitched_orders") or 0)
        return {
            "ok": True,
            "site_id": site_id,
            "synced_mappings": synced_count,
            "remote_relinked": remote_relinked,
            "skipped_remote_non_numeric": skipped_remote_non_numeric,
            "reclaimed_count": backfilled_ads,
            "backfilled_ad_snapshots": backfilled_ads,
            "backfilled_orders": backfilled_orders,
            "reconciliation": rec,
        }

    # 5. POST /peptide/v1/adbrain/creatives/delete
    def _apply_local_creative_deleted(self, gid: str, file_path: str | None = None) -> dict[str, int]:
        """Purge all in-site associations for `gid`, clear image dedup fingerprints & local file,
        and keep a lightweight `deleted_by_user` tombstone in `creatives_vault` so future WP store sync
        cannot resurrect the link while it disappears completely from active & archived UI lists.
        """
        counts: dict[str, int] = {}
        counts["reclaimed_ads"] = self.con.execute(
            "DELETE FROM store_reclaimed_ads_map WHERE global_cr_id = ?",
            (gid,),
        ).rowcount
        counts["winner_slots"] = self.con.execute(
            "DELETE FROM site_winner_staging_slots WHERE global_cr_id = ?",
            (gid,),
        ).rowcount
        counts["ad_snapshots_detached"] = self.con.execute(
            "UPDATE ad_insights_snapshots SET global_cr_id = NULL WHERE global_cr_id = ?",
            (gid,),
        ).rowcount
        counts["visitors_detached"] = self.con.execute(
            "UPDATE visitor_profiles_14d SET global_cr_id = NULL, store_cr_code = NULL WHERE global_cr_id = ?",
            (gid,),
        ).rowcount
        counts["orders_detached"] = self.con.execute(
            "UPDATE unified_orders SET attributed_cr_id = NULL WHERE attributed_cr_id = ?",
            (gid,),
        ).rowcount
        counts["wa_inquiries_detached"] = self.con.execute(
            "UPDATE whatsapp_inquiries_ledger SET global_cr_id = NULL WHERE global_cr_id = ?",
            (gid,),
        ).rowcount
        lab_a = self.con.execute(
            "UPDATE creative_lab_analyses SET spawned_global_cr_id = NULL WHERE spawned_global_cr_id = ?",
            (gid,),
        ).rowcount
        lab_b = self.con.execute(
            "UPDATE creative_lab_analyses SET source_cr_id = NULL WHERE source_cr_id = ?",
            (gid,),
        ).rowcount
        counts["lab_refs_detached"] = lab_a + lab_b
        counts["prescriptions_detached"] = self.con.execute(
            "UPDATE creative_prescriptions_log SET adopted_global_cr_id = NULL WHERE adopted_global_cr_id = ?",
            (gid,),
        ).rowcount
        counts["cases_detached"] = self.con.execute(
            "UPDATE contrastive_case_vault SET source_cr_id = NULL WHERE source_cr_id = ?",
            (gid,),
        ).rowcount

        self.con.execute(
            """
            UPDATE creatives_vault
            SET lifecycle_state = 'LEGACY_ARCHIVED',
                links_vault_archived = 1,
                tracking_url = NULL,
                thumb_url = NULL,
                file_path = 'deleted_by_user',
                file_md5 = ?,
                image_phash = NULL,
                center_crop_dhash = NULL,
                flipped_phash = NULL,
                store_visitors_cnt = 0,
                store_valid_visitors_cnt = 0,
                store_orders_cnt = 0,
                store_spend_usd = 0.0,
                wa_high_intent_leads = 0,
                ai_audit_json = NULL,
                suggested_ad_name = NULL,
                store_remark = NULL,
                url_needs_meta_sync = 0
            WHERE global_cr_id = ?
            """,
            (f"deleted_{gid}", gid),
        )
        self.con.commit()
        fp_clean = str(file_path or "").strip()
        if fp_clean and fp_clean not in ("imported_from_csv", "cleared_legacy_image", "deleted_by_user", "store_catalog"):
            ref_cnt = self.con.execute(
                "SELECT COUNT(*) AS n FROM creatives_vault WHERE file_path = ? AND global_cr_id != ?",
                (fp_clean, gid),
            ).fetchone()
            if not ref_cnt or int(ref_cnt["n"] or 0) == 0:
                try:
                    p_obj = Path(fp_clean)
                    if not p_obj.is_absolute():
                        p_obj = (self.settings.root_dir / fp_clean).resolve()
                    uploads_root = self.settings.uploads_dir.resolve()
                    if p_obj.exists() and p_obj.is_file() and (uploads_root in p_obj.parents):
                        p_obj.unlink(missing_ok=True)
                except Exception:
                    pass
        return counts

    def _apply_local_creative_archived(self, gid: str) -> None:
        """Lossless UI archive: hides from link list while preserving lifecycle_state, tracking_url, orders, visitors & sync."""
        self.con.execute(
            "UPDATE creatives_vault SET links_vault_archived = 1 WHERE global_cr_id = ?",
            (gid,),
        )
        self.con.commit()

    def _delete_result_note_cn(self, code: str, result: str, reason: str) -> str:
        reason_cn = (
            "已有访客或花费数据"
            if reason == "has_data"
            else ("已被 Meta 广告引用" if reason == "used_by_ads" else "已有历史数据")
        )
        if result == "deleted":
            return f"已在独立站永久删除未使用的链接 {code}（编号作废，本地图片指纹已同步清理；如曾建过 Meta 广告请同步在 Meta 关停）"
        if result == "already_deleted":
            return f"{code} 此前已在独立站删除，本地已同步清理"
        if result == "archived":
            return f"{code} {reason_cn}，不能硬删，已在独立站与本地同步改为「归档」（历史访客、订单、花费照常保留；不会自动停掉 Meta 广告）"
        if result == "already_archived":
            return f"{code} 此前已在独立站归档（{reason_cn}），本地已同步归档隐藏"
        return f"已完成 {code} 的清理操作（{result}）"

    def delete_creative_link(
        self,
        site_id: str,
        cr_code: str,
        *,
        if_in_use: str = "archive",
    ) -> dict[str, Any]:
        """Call §5 `POST /peptide/v1/adbrain/creatives/delete` (idempotent, no idempotency_key required).

        - Unused creative -> store returns `deleted` -> permanently voids code & clears local hashes/file.
        - In-use creative -> store returns `archived` (when `if_in_use='archive'`) -> lossless local archive only,
          preserving all visitors, orders, spend, horse-race scoring & sync; or raises 409 `creative_in_use`
          (when `if_in_use='fail'`).
        - Pre-deployment graceful fallback: if live store has not yet deployed `creatives/delete` (`404 rest_no_route`),
          `if_in_use='archive'` falls back to lossless local archive (`remote_supported=False`), while `if_in_use='fail'`
          raises 501 `route_not_deployed`.
        """
        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")
        mode_in_use = str(if_in_use or "archive").strip().lower()
        if mode_in_use not in ("archive", "fail"):
            raise ValueError("参数 if_in_use 仅支持 archive 或 fail")
        code_up = str(cr_code or "").strip().upper()
        if not code_up:
            raise ValueError("请提供要删除的素材编号 code")

        row = self.con.execute(
            """
            SELECT global_cr_id, site_id, store_cr_code, file_path, lifecycle_state,
                   COALESCE(links_vault_archived, 0) AS links_vault_archived,
                   COALESCE(store_visitors_cnt, 0) AS store_visitors_cnt,
                   COALESCE(store_orders_cnt, 0) AS store_orders_cnt,
                   COALESCE(store_spend_usd, 0.0) AS store_spend_usd
            FROM creatives_vault
            WHERE site_id = ? AND (UPPER(COALESCE(store_cr_code, '')) = ? OR global_cr_id = ?)
            LIMIT 1
            """,
            (site_id, code_up, f"{site_id}_{code_up}"),
        ).fetchone()
        gid = str(row["global_cr_id"]) if row else f"{site_id}_{code_up}"
        real_code = str(row["store_cr_code"] or code_up) if row else code_up

        if not self._is_mock_for_site(site):
            # Local financial ledger guard: never let a live WP delete void/wipe a creative that already has
            # real local Meta CSV spend, non-test orders, or WhatsApp wholesale inquiries in Ad Brain!
            has_local_ledger = bool(
                row
                and (
                    self.con.execute(
                        "SELECT 1 FROM ad_insights_snapshots WHERE global_cr_id = ? AND COALESCE(spend_usd, 0) > 0 LIMIT 1",
                        (gid,),
                    ).fetchone()
                    or self.con.execute(
                        "SELECT 1 FROM unified_orders WHERE attributed_cr_id = ? AND COALESCE(is_internal_test, 0) = 0 LIMIT 1",
                        (gid,),
                    ).fetchone()
                    or self.con.execute(
                        "SELECT 1 FROM whatsapp_inquiries_ledger WHERE global_cr_id = ? LIMIT 1",
                        (gid,),
                    ).fetchone()
                )
            )
            if has_local_ledger:
                if mode_in_use == "fail":
                    raise StoreBridgeError(
                        f"本地账本拦截删除（{ROUTE_DELETE}，[creative_in_use] 该素材在 Ad Brain 已有真实花费、订单或询盘记录，禁止硬删）",
                        status_code=409,
                        route_path=ROUTE_DELETE,
                        error_code="creative_in_use",
                        reason="has_local_ledger_data",
                    )
                self._apply_local_creative_archived(gid)
                return {
                    "ok": True,
                    "mode": "LOCAL_LEDGER_GUARD",
                    "remote_supported": True,
                    "site_id": site_id,
                    "store_cr_code": real_code,
                    "global_cr_id": gid,
                    "result": "archived",
                    "reason": "has_local_ledger_data",
                    "links_vault_archived": True,
                    "note_cn": (
                        f"{real_code} 在 Ad Brain 已有本地真实广告花费、实付订单或询盘记录，不能硬删，"
                        "已拦截远端硬删并改为本地无损「归档」（历史账目与原图完整保留）"
                    ),
                }

            wp_payload: dict[str, Any] = {"code": real_code, "if_in_use": mode_in_use}
            try:
                data, latency_ms = self._request_live_bridge(
                    site,
                    "POST",
                    ROUTE_DELETE,
                    json_payload=wp_payload,
                    record_telemetry=True,
                )
            except StoreBridgeError as exc:
                # 409 (`creative_in_use`) is an explicit live-store business decision -> NEVER degrade!
                if exc.status_code == 409:
                    raise
                is_unrouted = exc.status_code == 404 and exc.error_code in ("rest_no_route", "")
                is_not_found = exc.status_code == 404 and exc.error_code == "creative_not_found"
                if mode_in_use == "fail":
                    if is_unrouted:
                        raise StoreBridgeError(
                            "独立站尚未上线删除接口（/peptide/v1/adbrain/creatives/delete），上线后即可执行严格删除",
                            status_code=501,
                            route_path=ROUTE_DELETE,
                            error_code="route_not_deployed",
                            reason="store_route_not_deployed",
                        ) from exc
                    raise
                # Transient remote errors (5xx, network/timeout, 401/403 HMAC issues) MUST NEVER destructively purge local records/images!
                if not (is_unrouted or is_not_found):
                    raise
                # Only confirmed pre-deployment `404 rest_no_route` or remote `404 creative_not_found` degrades locally
                if not row:
                    raise KeyError(f"未找到素材链接 {site_id}_{code_up}") from exc
                purged_counts = self._apply_local_creative_deleted(gid, row["file_path"])
                if is_unrouted:
                    remote_reason_cn = "独立站尚未上线删除接口（creatives/delete）"
                    degrade_reason = "store_route_not_deployed"
                else:
                    remote_reason_cn = "独立站未查到该编号（creative_not_found）"
                    degrade_reason = "creative_not_found"
                return {
                    "ok": True,
                    "mode": "LOCAL_PURGE_DEGRADED",
                    "remote_supported": False,
                    "site_id": site_id,
                    "store_cr_code": real_code,
                    "global_cr_id": gid,
                    "result": "local_purged_degraded",
                    "reason": degrade_reason,
                    "links_vault_archived": True,
                    "purged_associations": purged_counts,
                    "note_cn": (
                        f"{remote_reason_cn}，已降级清除 {real_code} 在本系统的全部关联与图片查重指纹"
                        "（已从当前及归档列表彻底移除，后续同步不会复活）"
                    ),
                }

            res_code = str(data.get("code") or real_code).strip().upper()
            res_status = str(data.get("result") or "deleted").strip().lower()
            reason = str(data.get("reason") or "").strip().lower()
            if row:
                if res_status in ("deleted", "already_deleted"):
                    self._apply_local_creative_deleted(gid, row["file_path"])
                else:
                    self._apply_local_creative_archived(gid)
            return {
                "ok": True,
                "mode": "LIVE_STORE_API",
                "remote_supported": True,
                "site_id": site_id,
                "store_cr_code": res_code,
                "global_cr_id": gid,
                "result": res_status,
                "reason": reason,
                "latency_ms": latency_ms,
                "links_vault_archived": True,
                "note_cn": self._delete_result_note_cn(res_code, res_status, reason),
            }

        # Mock / local offline store simulation mirroring §5 contract identically
        if not row:
            raise StoreBridgeError(
                f"未找到素材编号 {real_code}（creative_not_found）",
                status_code=404,
                route_path=ROUTE_DELETE,
                error_code="creative_not_found",
            )
        if str(row["lifecycle_state"] or "").upper() == "LEGACY_ARCHIVED" and str(row["file_path"] or "") == "deleted_by_user":
            return {
                "ok": True,
                "mode": "MOCK_STORE_ISSUER",
                "remote_supported": True,
                "site_id": site_id,
                "store_cr_code": real_code,
                "global_cr_id": gid,
                "result": "already_deleted",
                "reason": "",
                "links_vault_archived": True,
                "note_cn": self._delete_result_note_cn(real_code, "already_deleted", ""),
            }

        has_data = (
            int(row["store_visitors_cnt"] or 0) > 0
            or int(row["store_orders_cnt"] or 0) > 0
            or float(row["store_spend_usd"] or 0.0) > 0.0
        )
        if not has_data:
            snap_row = self.con.execute(
                "SELECT 1 FROM ad_insights_snapshots WHERE global_cr_id = ? AND spend_usd > 0 LIMIT 1",
                (gid,),
            ).fetchone()
            if snap_row:
                has_data = True
        used_by_ads = False
        if not has_data:
            ad_ref = self.con.execute(
                """
                SELECT 1 FROM ad_insights_snapshots WHERE global_cr_id = ? LIMIT 1
                """,
                (gid,),
            ).fetchone()
            recl_ref = self.con.execute(
                "SELECT 1 FROM store_reclaimed_ads_map WHERE global_cr_id = ? LIMIT 1",
                (gid,),
            ).fetchone()
            used_by_ads = bool(ad_ref or recl_ref)

        if has_data or used_by_ads:
            reason = "has_data" if has_data else "used_by_ads"
            if mode_in_use == "fail":
                raise StoreBridgeError(
                    f"独立站双桥返回错误（{ROUTE_DELETE}，[creative_in_use] {BRIDGE_ERROR_HINTS_CN['creative_in_use']}）",
                    status_code=409,
                    route_path=ROUTE_DELETE,
                    error_code="creative_in_use",
                    reason=reason,
                )
            already_arch = bool(int(row["links_vault_archived"] or 0))
            self._apply_local_creative_archived(gid)
            res_status = "already_archived" if already_arch else "archived"
            return {
                "ok": True,
                "mode": "MOCK_STORE_ISSUER",
                "remote_supported": True,
                "site_id": site_id,
                "store_cr_code": real_code,
                "global_cr_id": gid,
                "result": res_status,
                "reason": reason,
                "links_vault_archived": True,
                "note_cn": self._delete_result_note_cn(real_code, res_status, reason),
            }

        self._apply_local_creative_deleted(gid, row["file_path"])
        return {
            "ok": True,
            "mode": "MOCK_STORE_ISSUER",
            "remote_supported": True,
            "site_id": site_id,
            "store_cr_code": real_code,
            "global_cr_id": gid,
            "result": "deleted",
            "reason": "",
            "links_vault_archived": True,
            "note_cn": self._delete_result_note_cn(real_code, "deleted", ""),
        }

    # 6. GET /peptide/v1/adbrain/pull?from=...&to=...&mode=last&tz=UTC-8
    def pull_adbrain_bridge(
        self,
        site_id: str,
        *,
        override_payload: dict[str, Any] | None = None,
        days: int = 7,
        date_from: str | None = None,
        date_to: str | None = None,
        mode: str = "last",
        tz: str | None = "UTC-8",
    ) -> dict[str, Any]:
        """Pull live `AdBrain_Bridge` truth (`creatives_catalog`, `ads_map`, `range_board`, `daily_rows`,
        `daily_totals`, `orders_ledger`, `unregistered_ads`) from WordPress `peptide-core >= 0.34.13`
        (`0.34.17+` supports `tz=UTC-8` native US-West bucketing; `120s` timeout, auto-chunked to `<= 62` days).
        """
        from ..ingestors.store_sync import ingest_store_bridge_payload

        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")

        tz_req = str(tz or "").strip() or None
        if tz_req and tz_req.upper() in ("UTC-8", "UTC-08", "UTC-08:00", "AMERICA/LOS_ANGELES", "PT"):
            default_today = today_pt_str()
        elif tz_req:
            default_today = _today_in_store_tz(tz_req)
        else:
            default_today = _today_in_store_tz(site.get("store_timezone"))
        to_str = str(date_to or "").strip() or default_today
        if str(date_from or "").strip():
            from_str = str(date_from).strip()
        else:
            try:
                d_to = date.fromisoformat(to_str)
                from_str = (d_to - timedelta(days=max(1, int(days or 7)) - 1)).isoformat()
            except ValueError:
                from_str = to_str

        mode_norm = str(mode or "last").strip().lower()
        if mode_norm not in ("last", "first"):
            mode_norm = "last"

        if override_payload is not None:
            res = ingest_store_bridge_payload(self.reg, site_id, override_payload)
            res["bridge_mode"] = "DIRECT_PAYLOAD"
            res["range_from"] = res.get("range_from") or from_str
            res["range_to"] = res.get("range_to") or to_str
            res["mode"] = mode_norm
            self._record_bridge_telemetry(site_id, status="OK", latency_ms=1, error_msg=None)
            return res

        if not self._is_mock_for_site(site):
            # Split ranges > 62 days into sequential <=62-day windows so WP never rejects with `400 range_too_long`
            windows: list[tuple[str, str]] = []
            try:
                d_start = date.fromisoformat(from_str)
                d_end = date.fromisoformat(to_str)
                if d_start > d_end:
                    d_start, d_end = d_end, d_start
                    from_str, to_str = d_start.isoformat(), d_end.isoformat()
                cur_start = d_start
                while cur_start <= d_end:
                    cur_end = min(d_end, cur_start + timedelta(days=PULL_MAX_DAYS_PER_WINDOW - 1))
                    windows.append((cur_start.isoformat(), cur_end.isoformat()))
                    cur_start = cur_end + timedelta(days=1)
            except ValueError:
                windows = [(from_str, to_str)]

            pull_timeout = max(PULL_TIMEOUT_SECONDS, float(self.settings.store_link_api_timeout or 15.0))
            total_latency_ms = 0
            last_res: dict[str, Any] = {}
            agg_orders = 0
            agg_catalog = 0
            agg_truth = 0
            agg_reclaimed = 0
            any_partial = False
            any_truncated = False

            for w_from, w_to in windows:
                q_params: dict[str, Any] = {"from": w_from, "to": w_to, "mode": mode_norm}
                if tz_req:
                    q_params["tz"] = tz_req
                try:
                    data, latency_ms = self._request_live_bridge(
                        site,
                        "GET",
                        ROUTE_PULL,
                        query_params=q_params,
                        record_telemetry=True,
                        timeout_override=pull_timeout,
                    )
                except RuntimeError as exc:
                    if tz_req and ("bad_timezone" in str(exc).lower() or "400" in str(exc)):
                        q_params.pop("tz", None)
                        tz_req = None
                        data, latency_ms = self._request_live_bridge(
                            site,
                            "GET",
                            ROUTE_PULL,
                            query_params=q_params,
                            record_telemetry=True,
                            timeout_override=pull_timeout,
                        )
                    else:
                        raise
                total_latency_ms += latency_ms
                last_res = ingest_store_bridge_payload(self.reg, site_id, data)
                agg_orders += int(last_res.get("orders_ingested") or 0)
                agg_catalog = max(agg_catalog, int(last_res.get("catalog_creatives_synced") or 0))
                agg_truth = max(agg_truth, int(last_res.get("truth_creatives_synced") or 0))
                agg_reclaimed = max(agg_reclaimed, int(last_res.get("reclaimed_ads_synced") or 0))
                any_partial = any_partial or bool(last_res.get("partial"))
                any_truncated = any_truncated or bool(last_res.get("orders_truncated"))

            from ..ingestors.store_sync import backfill_wp_catalog_hashes_and_hd_media

            media_sync = backfill_wp_catalog_hashes_and_hd_media(
                self.con,
                self.settings.root_dir,
                site_id=site_id,
            )
            last_res["bridge_mode"] = "LIVE_STORE_BRIDGE"
            last_res["media_hashes_upgraded"] = media_sync["upgraded"]
            last_res["duplicate_codes_archived"] = media_sync["deduped"]
            last_res["latency_ms"] = total_latency_ms
            last_res["range_from"] = from_str
            last_res["range_to"] = to_str
            last_res["mode"] = mode_norm
            last_res["requested_tz"] = tz_req
            last_res["windows_pulled"] = len(windows)
            last_res["orders_ingested"] = agg_orders
            last_res["catalog_creatives_synced"] = agg_catalog
            last_res["truth_creatives_synced"] = agg_truth
            last_res["reclaimed_ads_synced"] = agg_reclaimed
            last_res["partial"] = any_partial
            last_res["orders_truncated"] = any_truncated
            return last_res

        # Mock / offline mode (strictly for `local://` demo/test sites)
        state = self._load_mock_state()
        mock_bridge = (state.get("sites", {}).get(site_id) or {}).get("bridge_snapshot") or {}
        res = ingest_store_bridge_payload(self.reg, site_id, mock_bridge if isinstance(mock_bridge, dict) else {})
        res["bridge_mode"] = "MOCK_BRIDGE_RECONCILE"
        res["range_from"] = from_str
        res["range_to"] = to_str
        res["mode"] = mode_norm
        self._record_bridge_telemetry(site_id, status="MOCK", latency_ms=1, error_msg=None)
        return res

    # 6. Zero-financial TECH connectivity test (`GET /peptide/v1/adbrain/options`)
    def test_bridge_connection(self, site_id: str) -> dict[str, Any]:
        """Test live HMAC-SHA256 bridge connectivity & signature verification (strictly zero financial data)."""
        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")
        if self._is_mock_for_site(site):
            opts = self._default_mock_options(site)
            self._record_bridge_telemetry(site_id, status="MOCK", latency_ms=1, error_msg=None)
            return {
                "ok": True,
                "site_id": site_id,
                "x_adbrain_site": resolve_x_adbrain_site(site),
                "bridge_mode": "LOCAL_MOCK",
                "latency_ms": 1,
                "landing_pages_count": len(opts.get("landing_pages") or []),
                "vocab_hooks_count": len(opts.get("hooks") or []),
                "message_cn": "当前站点配置为本地模拟地址（local://），粘贴总后台配置或填入独立站 base_url 与密钥后即可实测双桥验签。",
            }
        try:
            data, latency_ms = self._request_live_bridge(site, "GET", ROUTE_OPTIONS, record_telemetry=True)
            norm = self._normalize_live_options(site, data)
            tz_info = norm.get("store_timezone") or ""
            return {
                "ok": True,
                "site_id": site_id,
                "x_adbrain_site": resolve_x_adbrain_site(site),
                "store_timezone": tz_info,
                "bridge_mode": "LIVE_BRIDGE",
                "latency_ms": latency_ms,
                "landing_pages_count": len(norm.get("landing_pages") or []),
                "vocab_hooks_count": len(norm.get("hooks") or []),
                "message_cn": (
                    f"双桥 HMAC 验签与选项拉取成功（耗时 {latency_ms}ms · 时区 {tz_info or '-'} · "
                    f"可选落地页 {len(norm.get('landing_pages') or [])} 个 · 词表卖点 {len(norm.get('hooks') or [])} 项）"
                ),
            }
        except StoreBridgeError as exc:
            return {
                "ok": False,
                "site_id": site_id,
                "x_adbrain_site": resolve_x_adbrain_site(site),
                "bridge_mode": "LIVE_BRIDGE",
                "latency_ms": None,
                "error_code": exc.error_code,
                "error_cn": str(exc),
            }
