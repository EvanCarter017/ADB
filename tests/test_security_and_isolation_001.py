"""Targeted Security & Tenant/COGS/Upload Isolation Regression Suite (`tests/test_security_and_isolation_001.py`).

Covers Plan 001 acceptance criteria:
1. Default scraper config on disk has empty `providers["searchapi"]["api_key"]` and empty `tech_account["password"]`,
   and `LLMRouter.save_config()` writes only to `settings.ai_runtime_path` without dual-writing `config/ai.local.json`.
2. Creating an unassigned `BUYER` (`site_id=""`) via `POST /api/admin/users` succeeds, returns 0 cross-site ads/orders/visitors/inquiries
   across `build_cited_*` and `/api/review/*`, rejects `/api/store/reconcile-attributions` with 403, and blocks `role="TECH"` / duplicate `buyer_code` with 400.
3. Assigned `BUYER` calling `GET /api/workbench`, `POST /api/orders/ingest`, `/api/skus/market-demand`, `/api/reports/list`, and `/api/coaching/history/{uid}`
   receives zero confidential factory COGS or desk net-profit fields.
4. Uploading `.svg` or `.html` payloads to `/api/creatives/pre-audit` and `/api/creative-lab/analyze` returns HTTP 400,
   while valid PNG media responses carry `X-Content-Type-Options: nosniff` and `Content-Security-Policy: default-src 'none'; sandbox`.
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.llm_router import LLMRouter
from app.db.schema import connect_db
from app.engines.evidence_builder import (
    build_cited_ads,
    build_cited_orders,
    build_cited_visitors,
    build_cited_wa_inquiries,
)
from app.ingestors.intel_scraper import ensure_scrapers_config, get_effective_tech_credentials
from app.main import create_app
from app.settings import load_settings


def _make_valid_png(seed: int = 42) -> bytes:
    im = Image.new("RGB", (280, 280), (25 + (seed * 31) % 140, 55, 105))
    draw = ImageDraw.Draw(im)
    draw.rectangle([32, 32, 248, 248], fill=(236, 242, 250))
    draw.rectangle([64, 96, 216, 184], fill=(37, 99, 235))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def clean_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.delenv("SEARCHAPI_API_KEY", raising=False)
        monkeypatch.delenv("PEPTIDES_TECH_PASS", raising=False)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_sec_001.sqlite"))
        monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
        monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
        monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
        monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "data" / "ai_runtime.json"))
        monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
        monkeypatch.setenv("SEED_DEMO_RECORDS", "1")
        app = create_app(tmp_path)
        with TestClient(app) as _:
            yield app, tmp_path


def _login(app, username: str, password: str) -> TestClient:
    client = TestClient(app)
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return client


def test_1_default_scraper_config_empty_secrets_and_single_path_llm_save(clean_env):
    _, tmp_path = clean_env
    settings = load_settings(tmp_path)
    cfg = ensure_scrapers_config(settings)

    assert cfg["providers"]["searchapi"]["api_key"] == ""
    assert cfg["tech_account"]["password"] == ""

    disk_cfg = json.loads(settings.scrapers_config_path.read_text(encoding="utf-8"))
    assert disk_cfg["providers"]["searchapi"]["api_key"] == ""
    assert disk_cfg["tech_account"]["password"] == ""
    assert get_effective_tech_credentials(settings) == ("tech", "tech888")

    # LLMRouter.save_config writes only to settings.ai_runtime_path, NOT dual-writing root_dir/config/ai.local.json
    alt_cfg_path = tmp_path / "config" / "ai.local.json"
    assert not alt_cfg_path.exists()
    router = LLMRouter(settings)
    router.save_config({"provider": "openai_compatible", "api_key": "sk-test-dummy-001", "enabled": False})
    assert settings.ai_runtime_path.exists()
    assert not alt_cfg_path.exists()


def test_2_unassigned_buyer_zero_cross_site_leak_and_admin_users_role_collision_guards(clean_env):
    app, _ = clean_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # Ensure s0008 also has a qualified WhatsApp inquiry so all 4 cited builders have live company data
    assert gh.post(
        "/api/wa-inquiries/ingest",
        json={"site_id": "s0008", "store_cr_code": "C0005", "is_qualified_wholesale": True, "estimated_order_usd": 480.0},
    ).status_code == 200

    # Role escalation attempts (`TECH` / `ADMIN`) via POST /api/admin/users -> HTTP 400
    r_tech = admin.post("/api/admin/users", json={"buyer_code": "TK1", "role": "TECH", "password": "pw1"})
    assert r_tech.status_code == 400
    r_adm = admin.post("/api/admin/users", json={"buyer_code": "AD1", "role": "ADMIN", "password": "pw1"})
    assert r_adm.status_code == 400

    # Duplicate buyer_code (`GH`) -> HTTP 400 (never overwrites existing user!)
    r_dup = admin.post("/api/admin/users", json={"buyer_code": "GH", "display_name": "Clobber Attempt"})
    assert r_dup.status_code == 400

    # Create a brand-new unassigned BUYER (`site_id=""`)
    r_nb = admin.post(
        "/api/admin/users",
        json={"buyer_code": "NB", "display_name": "新入职未分配投手", "password": "nb_login_123", "site_id": ""},
    )
    assert r_nb.status_code == 200, r_nb.text
    assert r_nb.json()["created"] is True

    con = connect_db(app.state.settings.db_path)
    try:
        # Confirm company DB actually holds seeded ads, orders, visitors, and WA inquiries
        assert len(build_cited_ads(con, site_ids=None)) >= 1
        assert len(build_cited_orders(con, site_ids=None)) >= 1
        assert build_cited_visitors(con, site_ids=None)["total_n"] >= 1
        assert len(build_cited_wa_inquiries(con, site_ids=None)) >= 1

        # Empty `site_ids=[]` MUST return 0 records across all 4 builders
        assert build_cited_ads(con, site_ids=[]) == []
        assert build_cited_orders(con, site_ids=[]) == []
        assert build_cited_visitors(con, site_ids=[])["total_n"] == 0
        assert build_cited_wa_inquiries(con, site_ids=[]) == []
    finally:
        con.close()

    nb = _login(app, "NB", "nb_login_123")
    assert nb.get("/api/auth/me").json()["user"]["allowed_site_ids"] == []

    # Unassigned BUYER calling /api/review/recommendations & /api/review/sessions sees 0 cross-site ads/orders
    rec_resp = nb.get("/api/review/recommendations")
    assert rec_resp.status_code == 200
    sess_resp = nb.post("/api/review/sessions", json={"preset_key": "no_order_bottleneck", "days": 7})
    assert sess_resp.status_code == 200
    mounted = sess_resp.json()["session"]["mounted_context"]
    assert mounted["cited_ads"] == []
    assert mounted["cited_orders"] == []
    assert mounted["cited_visitors"]["total_n"] == 0

    # Unassigned BUYER calling /api/store/reconcile-attributions without site_id -> HTTP 403
    assert nb.post("/api/store/reconcile-attributions", json={}).status_code == 403


def test_3_buyer_workbench_orders_and_traces_scrub_all_cogs_and_desk_profit_keys(clean_env):
    app, _ = clean_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # Seed an ADMIN-evaluated growth snapshot & report first to ensure stored JSON traces are scrubbed on BUYER read
    assert admin.post("/api/coaching/evaluate/u_gh").status_code == 200
    assert admin.post("/api/reports/generate", json={"user_id": "u_gh", "report_type": "DAILY"}).status_code == 200

    wb = gh.get("/api/workbench").json()
    roi = wb["site_roi_summary"]
    forbidden_profit_keys = {
        "snapshot_cogs_usd",
        "cogs_100box_usd",
        "cogs_basis_key_used",
        "acct_net_profit_usd",
        "cash_net_profit_usd",
        "shipping_cost_usd",
        "payment_fee_rate",
        "reserve_rate",
        "net_desk_profit_usd",
        "net_desk_cashflow_usd",
        "acct_profit_before_ads_usd",
        "cash_profit_before_ads_usd",
        "unexported_dead_burn_usd",
        "refundable_dead_bal_usd",
    }
    assert not (set(roi.keys()) & forbidden_profit_keys)
    wb_raw = json.dumps(wb, ensure_ascii=False)
    for k in ("snapshot_cogs_usd", "net_desk_profit_usd", "acct_profit_before_ads_usd", "acct_net_profit_usd"):
        assert k not in wb_raw, f"Confidential key '{k}' leaked in BUYER /api/workbench!"

    ord_resp = gh.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_SEC001_BUYER_INGEST",
            "site_id": "s0008",
            "order_source": "STORE_1ST",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "country_code": "US",
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "gross_paid_usd": 396.0,
        },
    )
    assert ord_resp.status_code == 200, ord_resp.text
    ord_json = ord_resp.json()
    assert not (set(ord_json.keys()) & forbidden_profit_keys)

    # Also verify /api/skus/market-demand, /api/reports/list, and /api/coaching/history/u_gh have zero COGS keys/strings
    demand_raw = json.dumps(gh.get("/api/skus/market-demand?country_code=US").json(), ensure_ascii=False)
    rpts_raw = json.dumps(gh.get("/api/reports/list").json(), ensure_ascii=False)
    hist_raw = json.dumps(gh.get("/api/coaching/history/u_gh").json(), ensure_ascii=False)
    for name, payload_str in (("market-demand", demand_raw), ("reports", rpts_raw), ("coaching-history", hist_raw)):
        for k in ("snapshot_cogs_usd", "acct_net_profit_usd", "est_unit_net_profit_usd", "effective_cost_usd", "单盒净利"):
            assert k not in payload_str, f"Confidential marker '{k}' leaked in BUYER {name}!"


def test_4_svg_html_uploads_blocked_and_media_endpoints_emit_nosniff_csp(clean_env):
    app, _ = clean_env
    gh = _login(app, "GH", "buyer123")
    tech = _login(app, "tech", "tech888")

    svg_xss = b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><rect width="10" height="10"/></svg>'
    html_xss = b"<!doctype html><html><body><script>alert(1)</script></body></html>"
    valid_png = _make_valid_png(17)

    for bad_name, bad_bytes, bad_mime in [
        ("xss.svg", svg_xss, "image/svg+xml"),
        ("xss.html", html_xss, "text/html"),
        ("spoof.png", svg_xss, "image/png"),
        ("disguised.svg", valid_png, "image/svg+xml"),
    ]:
        r_pre = gh.post(
            "/api/creatives/pre-audit",
            data={
                "site_id": "s0008",
                "target_country": "US",
                "post_format": "LINK_CARD",
                "primary_text": "HPLC >=99% COA 10-vial kits in stock — shop online.",
                "headline_text": "PureLyo Kits",
                "description_text": "Fast US Delivery",
            },
            files={"file": (bad_name, bad_bytes, bad_mime)},
        )
        assert r_pre.status_code == 400, f"Expected 400 on pre-audit for {bad_name}, got {r_pre.status_code}"

        r_lab = gh.post(
            "/api/creative-lab/analyze",
            data={
                "scene_mode": "PRE_LAUNCH_DRAFT",
                "site_id": "s0008",
                "target_country": "US",
                "primary_text": "HPLC >=99% COA 10-vial kits in stock — shop online.",
            },
            files={"file": (bad_name, bad_bytes, bad_mime)},
        )
        assert r_lab.status_code == 400, f"Expected 400 on creative-lab for {bad_name}, got {r_lab.status_code}"

    # Valid PNG uploads succeed on both endpoints and return nosniff + sandbox CSP when fetched via /api/media/*
    ok_lab = gh.post(
        "/api/creative-lab/analyze",
        data={
            "scene_mode": "PRE_LAUNCH_DRAFT",
            "site_id": "s0008",
            "target_country": "US",
            "primary_text": "HPLC >=99% COA 10-vial kits in stock — shop online.",
        },
        files={"file": ("good_lab.png", valid_png, "image/png")},
    )
    assert ok_lab.status_code == 200, ok_lab.text
    lab_id = ok_lab.json()["analysis_id"]

    ok_pre = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "HPLC >=99% Batch COA Verified (RT40 10-Vial Kits). Shop online on our website.",
            "headline_text": "PureLyo · 10-Vial Kits · Shop Direct",
            "description_text": "Cold Storage · 5-8 Days US Delivery",
            "page_name_used": "PureLyo Official Supply",
        },
        files={"file": ("good_pre.png", valid_png, "image/png")},
    )
    assert ok_pre.status_code == 200, ok_pre.text
    draft_id = ok_pre.json()["draft_cr_id"]

    m_lab = gh.get(f"/api/media/lab/{lab_id}")
    assert m_lab.status_code == 200
    assert m_lab.headers.get("x-content-type-options") == "nosniff"
    assert "sandbox" in (m_lab.headers.get("content-security-policy") or "")

    m_cr = gh.get(f"/api/media/creative/{draft_id}")
    assert m_cr.status_code == 200
    assert m_cr.headers.get("x-content-type-options") == "nosniff"
    assert "sandbox" in (m_cr.headers.get("content-security-policy") or "")

    # TECH is strictly forbidden from internal creative & lab thumbnails (HTTP 403)
    assert tech.get(f"/api/media/lab/{lab_id}").status_code == 403
    assert tech.get(f"/api/media/creative/{draft_id}").status_code == 403
