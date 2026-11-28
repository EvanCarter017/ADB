"""Environment-driven settings for Peptides Ad Brain V3.1 (zero hardcoded paths/ports)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_SERVER_BIND_HOST = "0.0.0.0"
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def normalize_server_bind_host(raw: str | None) -> str:
    """Enforce non-loopback bind host (`0.0.0.0`) so LAN buyers can always reach the server."""
    val = str(raw or "").strip()
    if not val or val.lower() in _LOOPBACK_HOSTS:
        return DEFAULT_SERVER_BIND_HOST
    return val


@dataclass
class AppSettings:
    root_dir: Path
    host: str
    port: int
    data_dir: Path
    db_path: Path
    uploads_dir: Path
    session_secret: str
    llm_provider: str
    gemini_api_key: str
    gemini_model: str
    gemini_pro_model: str
    gemini_image_model: str
    gemini_base_url: str
    openai_api_key: str
    openai_model: str
    openai_base_url: str
    store_link_api_mode: str
    store_link_api_timeout: int
    capi_pg_dsn: str
    capi_snapshot_json: Path
    roxy_vault_sqlite_path: Path | None
    seed_demo_records: bool
    account_hub_base_url: str = ""
    account_hub_api_key: str = ""
    account_hub_auto_sync_minutes: int = 30
    scrm_base_url: str = ""
    scrm_api_key: str = ""
    scrm_hmac_secret: str = ""
    scrm_auto_pull_minutes: int = 30
    spend_webhook_url: str = "https://vialcoveresearch.com/index.php?rest_route=/ad-asset-brain/v1/webhook/spend"
    spend_webhook_ping_url: str = "https://vialcoveresearch.com/index.php?rest_route=/ad-asset-brain/v1/webhook/ping"
    spend_webhook_token: str = ""
    spend_webhook_enabled: bool = False
    spend_webhook_enforce_hmac: bool = False

    @property
    def ai_runtime_path(self) -> Path:
        return self.data_dir / "ai_runtime.json"

    @property
    def integrations_runtime_path(self) -> Path:
        return self.data_dir / "integrations_runtime.json"

    @property
    def scrapers_config_path(self) -> Path:
        override = (os.environ.get("ADBRAIN_SCRAPERS_CONFIG") or "").strip()
        if override:
            p = Path(override)
            return p.resolve() if p.is_absolute() else (self.root_dir / p).resolve()
        return self.root_dir / "config" / "scrapers.local.json"

    @property
    def intel_media_dir(self) -> Path:
        d = self.data_dir / "intel_media"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def sessions_path(self) -> Path:
        return self.data_dir / "sessions_v3.json"


def load_settings(root_override: str | Path | None = None) -> AppSettings:
    root = Path(root_override).resolve() if root_override else Path(os.environ.get("ADBRAIN_ROOT") or Path(__file__).resolve().parent.parent).resolve()
    env_file = root / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=False)

    def _resolve_path(raw: str, default_rel: str) -> Path:
        val = (raw or "").strip() or default_rel
        p = Path(val)
        return p.resolve() if p.is_absolute() else (root / p).resolve()

    data_dir = _resolve_path(os.environ.get("ADBRAIN_DATA_DIR", ""), "./data")
    db_path = _resolve_path(os.environ.get("ADBRAIN_DB_PATH", ""), "./data/ad_brain_v3.sqlite")
    uploads_dir = _resolve_path(os.environ.get("ADBRAIN_UPLOADS_DIR", ""), "./data/uploads")
    capi_json = _resolve_path(os.environ.get("CAPI_SUITE_SNAPSHOT_JSON", ""), "./data/capi_slots_mirror.json")

    roxy_raw = (os.environ.get("ROXY_VAULT_SQLITE_PATH") or "").strip()
    roxy_path = _resolve_path(roxy_raw, "") if roxy_raw else None

    data_dir.mkdir(parents=True, exist_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    uploads_dir.mkdir(parents=True, exist_ok=True)

    return AppSettings(
        root_dir=root,
        host=normalize_server_bind_host(os.environ.get("ADBRAIN_HOST", DEFAULT_SERVER_BIND_HOST)),
        port=int(os.environ.get("ADBRAIN_PORT", "8890")),
        data_dir=data_dir,
        db_path=db_path,
        uploads_dir=uploads_dir,
        session_secret=os.environ.get("ADBRAIN_SESSION_SECRET", "pab-v31-local-secret"),
        llm_provider=os.environ.get("LLM_PROVIDER", "gemini_native").strip().lower() or "gemini_native",
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-4-neon").strip() or "gemini-4-neon",
        gemini_pro_model=os.environ.get("GEMINI_PRO_MODEL", "gemini-4-carbon").strip() or "gemini-4-carbon",
        gemini_image_model=os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip() or "gemini-2.5-flash-image",
        gemini_base_url=os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com").strip().rstrip("/"),
        openai_api_key=os.environ.get("OPENAI_API_KEY", "").strip(),
        openai_model=os.environ.get("OPENAI_MODEL", "gpt-6.2-astra").strip() or "gpt-6.2-astra",
        openai_base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
        store_link_api_mode=os.environ.get("STORE_LINK_API_MODE", "auto").strip().lower() or "auto",
        store_link_api_timeout=max(3, int(os.environ.get("STORE_LINK_API_TIMEOUT_SEC", "15"))),
        capi_pg_dsn=os.environ.get("CAPI_SUITE_PG_DSN", "").strip(),
        capi_snapshot_json=capi_json,
        roxy_vault_sqlite_path=roxy_path,
        seed_demo_records=os.environ.get("SEED_DEMO_RECORDS", "1").strip() not in ("0", "false", "no"),
        account_hub_base_url=os.environ.get("ACCOUNT_HUB_BASE_URL", "").strip().rstrip("/"),
        account_hub_api_key=os.environ.get("ACCOUNT_HUB_API_KEY", "").strip(),
        account_hub_auto_sync_minutes=max(5, int(os.environ.get("ACCOUNT_HUB_AUTO_SYNC_MINUTES", "30"))),
        scrm_base_url=os.environ.get("SCRM_BASE_URL", "").strip().rstrip("/"),
        scrm_api_key=os.environ.get("SCRM_API_KEY", "").strip(),
        scrm_hmac_secret=os.environ.get("SCRM_HMAC_SECRET", "").strip(),
        scrm_auto_pull_minutes=max(5, int(os.environ.get("SCRM_AUTO_PULL_MINUTES", "30"))),
        spend_webhook_url=(
            os.environ.get(
                "SPEND_WEBHOOK_URL",
                "https://vialcoveresearch.com/index.php?rest_route=/ad-asset-brain/v1/webhook/spend",
            ).strip()
        ),
        spend_webhook_ping_url=(
            os.environ.get(
                "SPEND_WEBHOOK_PING_URL",
                "https://vialcoveresearch.com/index.php?rest_route=/ad-asset-brain/v1/webhook/ping",
            ).strip()
        ),
        spend_webhook_token=os.environ.get("SPEND_WEBHOOK_TOKEN", "").strip(),
        spend_webhook_enabled=os.environ.get("SPEND_WEBHOOK_ENABLED", "0").strip().lower() in ("1", "true", "yes", "on"),
        spend_webhook_enforce_hmac=os.environ.get("SPEND_WEBHOOK_ENFORCE_HMAC", "0").strip().lower() in ("1", "true", "yes", "on"),
    )
