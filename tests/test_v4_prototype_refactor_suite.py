"""Comprehensive V4 Prototype Refactor Acceptance Suite (`tests/test_v4_prototype_refactor_suite.py`).

Verifies all 6 mandatory acceptance gates from Section 4 of the V4 Gemini 4 Refactor Spec
(with all test dates strictly derived relative to `today_pt_str()`):
1. BUYER cockpit 5 KPIs (no `growth_score`), Gross Sales & ROI, `预警线` red alert, 14-dim period board
   (with `<500` impressions guard & `INTRADAY_DIFF` isolation), `ai_content_feedback` idempotency,
   and ZERO COGS / net-profit / `cash_poas_ratio` leaks.
2. Strict On-Demand AI: ZERO automatic LLM / Nano-Banana / prescription / peer-match / horse-race AI calls
   on page loads or unselected lab runs; manual unlock & Nano Banana generation use `x-goog-api-key`
   header (NEVER `?key=` query param) with `Path.resolve().is_relative_to(...)` path safety.
3. Dual-layer budget cap: `ADMIN` `PATCH /api/admin/sites/{site_id}/budget-cap` overrides & recalculates
   battle plan strictly `<= effective_budget_cap_usd`, reset restores default cap, and `BUYER` receives 403.
4. Mandatory CSV `ad_account_id` (400 missing, 403 cross-site/unregistered), external Account Hub sync,
   and SCRM buffer pull (graceful unconfigured mode, PII scrubbing, cursor advancement, 100% idempotency,
   and TECH config secret masking with zero financial leakage).
5. Favorites 09:00 BJT (`UTC+8`) learning state machine: `next_0900_bjt_utc()` unit tests,
   `NONE <-> QUEUED` toggle, batch execution -> `LEARNED` + `learned_summary_json`, and HTTP 409 lock.
6. Strictly read-only `POST /api/creatives/precheck`: compliance/pHash/landing check + 3 copy suggestions
   with ZERO `Cxxxx` issuance and ZERO `creatives_vault` writes, plus `index.html` / `app.js` hygiene.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import sys
import tempfile
import threading
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.llm_router import LLMRouter
from app.db.schema import connect_db
from app.integrations.store_link_api import StoreLinkAPIClient
from app.main import create_app
from app.utils.tz_clock import next_0900_bjt_utc, today_pt_str


def _make_png(seed: int = 17) -> bytes:
    im = Image.new("RGB", (256, 256), ((seed * 37) % 180 + 30, (seed * 59) % 170 + 35, (seed * 83) % 180 + 25))
    draw = ImageDraw.Draw(im)
    draw.rectangle([28, 28, 228, 228], outline=(245, 248, 255), width=6)
    draw.ellipse([64, 64, 192, 192], fill=(42, 110, 210))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def v4_env(monkeypatch):
    import gc
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_v4.sqlite"))
        monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
        monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
        monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
        monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
        monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
        monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
        app = create_app(tmp_path)
        with TestClient(app) as _:
            yield app, tmp_path
        gc.collect()


def _login(app, username: str, password: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


# =============================================================================
# GATE 1: BUYER Cockpit 5 KPIs, Gross Sales & ROI, 预警线 Red Alert,
#         14-Dim Period Board, Feedback Idempotency & ZERO COGS/Profit Leaks
# =============================================================================
def test_gate_1_buyer_cockpit_5_kpis_14d_board_warning_line_red_feedback_and_zero_cogs_leak(v4_env):
    app, _ = v4_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")
    today_pt = today_pt_str()

    # Register an active account for GH on s0008
    assert gh.post("/api/ad-accounts/FS_V4_01/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200

    # Upload DAILY_CANONICAL CSV with $180 spend and <500 impressions (420) so:
    # - 1 paid order -> CPA = $180 > warning line (~$117) -> RED alert!
    # - impressions = 420 < 500 -> quality_ranking & conversion_rate_ranking MUST show "未满 500 曝光"!
    csv_daily = (
        "Reporting starts,Reporting ends,Campaign name,Ad set name,Ad ID,Ad name,Delivery,Country,"
        "Amount spent (USD),Impressions,Reach,Outbound clicks,Unique outbound clicks,Link clicks,"
        "Landing page views,Adds to cart,Checkouts initiated,Purchases,Purchase conversion value,"
        "Quality ranking,Conversion rate ranking\n"
        f"{today_pt},{today_pt},V4_US_ABO,V4_Set_1,ad_v4_1,GH_US_C0001_V4,ACTIVE,US,"
        "180.00,420,350,24,20,24,18,6,3,1,396.00,Above average,Average\n"
    ).encode("utf-8")
    up_d = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_V4_01", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("v4_daily.csv", csv_daily, "text/csv")},
    )
    assert up_d.status_code == 200, up_d.text

    # Also upload an INTRADAY_DIFF row ($999) on the same day -> MUST be strictly isolated from period boards & KPIs!
    csv_intra = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery,Country,Amount spent (USD),Impressions,Link clicks,Landing page views\n"
        f"{today_pt},{today_pt},V4_INTRA_NOISE,ad_v4_intra,Intra_Noise,ACTIVE,US,999.00,9000,300,250\n"
    ).encode("utf-8")
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_V4_01", "snapshot_kind": "INTRADAY_DIFF"},
        files={"file": ("v4_intra.csv", csv_intra, "text/csv")},
    ).status_code == 200

    # Ingest 1 real PAID store order ($396 gross paid) on today_pt
    assert admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_V4_001",
            "site_id": "s0008",
            "user_id_at_time": "u_gh",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "country_code": "US",
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "gross_paid_usd": 396.0,
            "settlement_date_pt": today_pt,
            "created_at_gmt": f"{today_pt}T18:00:00Z",
        },
    ).status_code == 200

    # 1. Verify BUYER /api/me/cockpit
    cp = gh.get(f"/api/me/cockpit?range=custom&start_date={today_pt}&end_date={today_pt}").json()
    kpis = {k["key"]: k for k in cp["kpis"]}
    assert list(kpis.keys()) == ["spend", "paid_orders", "gross_sales", "roi", "avg_cpa"]
    assert "growth_score" not in kpis
    assert kpis["spend"]["raw_value"] == 180.0  # INTRADAY_DIFF $999 strictly excluded!
    assert kpis["gross_sales"]["raw_value"] == 396.0
    assert kpis["roi"]["raw_value"] == round(396.0 / 180.0, 2)  # 2.20x
    assert kpis["roi"]["value"] == "2.20x"
    assert kpis["avg_cpa"]["is_over_warning_line"] is True
    assert kpis["avg_cpa"]["status"] == "err"
    assert "预警线" in kpis["avg_cpa"]["sub_text"]
    assert "保本线" not in json.dumps(cp["kpis"], ensure_ascii=False)

    # 2. Verify BUYER 14-Dim Period Board (`daily`, `weekly`, `monthly`)
    pb = gh.get(f"/api/cockpit/period-board?period=daily").json()
    assert pb["ok"] is True
    assert len(pb["metrics_14d"]) == 14
    m_map = {m["key"]: m for m in pb["metrics_14d"]}
    assert m_map["amount_spent"]["raw_value"] == 180.0
    assert m_map["cost_per_purchase"]["is_over_warning_line"] is True
    assert m_map["quality_ranking"]["value"] == "未满 500 曝光"
    assert m_map["conversion_rate_ranking"]["value"] == "未满 500 曝光"
    assert all(m.get("tooltip_cn") and m.get("formula_cn") for m in pb["metrics_14d"])
    assert pb["summary"]["gross_sales_usd"] == 396.0
    assert pb["summary"]["gross_roi"] == 2.2

    # 3. Strict RBAC: ZERO COGS / net_profit / cash_poas_ratio leaks to BUYER + cross-site 403
    for payload_name, payload_obj in (("cockpit", cp), ("period_board", pb)):
        blob = json.dumps(payload_obj, ensure_ascii=False).lower()
        for forbidden_key in ("snapshot_cogs_usd", "cogs_100box_usd", "acct_net_profit_usd", "cash_net_profit_usd", "cash_poas_ratio", "net_profit_usd"):
            assert forbidden_key not in blob, f"RBAC financial leak '{forbidden_key}' in BUYER {payload_name}"
    assert gh.get("/api/cockpit/period-board?period=daily&site_id=s0010").status_code == 403

    # 4. Verify `POST /api/ai/feedback` idempotency (`LIKE` -> `DISLIKE` -> `NONE`)
    f1 = gh.post(
        "/api/ai/feedback",
        json={"site_id": "s0008", "target_type": "COCKPIT_CHAT", "target_ref_id": "msg_101", "rating": "LIKE"},
    )
    assert f1.status_code == 200 and f1.json()["rating"] == "LIKE"

    f2 = gh.post(
        "/api/ai/feedback",
        json={
            "site_id": "s0008",
            "target_type": "COCKPIT_CHAT",
            "target_ref_id": "msg_101",
            "rating": "DISLIKE",
            "comment_text": "口径偏保守",
        },
    )
    assert f2.status_code == 200 and f2.json()["rating"] == "DISLIKE"
    fb_list = gh.get("/api/ai/feedback?target_type=COCKPIT_CHAT").json()
    assert len(fb_list["items"]) == 1
    assert fb_list["feedback_map"]["COCKPIT_CHAT::msg_101"]["rating"] == "DISLIKE"
    assert fb_list["feedback_map"]["COCKPIT_CHAT::msg_101"]["comment_text"] == "口径偏保守"

    f3 = gh.post(
        "/api/ai/feedback",
        json={"site_id": "s0008", "target_type": "COCKPIT_CHAT", "target_ref_id": "msg_101", "rating": "NONE"},
    )
    assert f3.status_code == 200 and f3.json()["rating"] == "NONE"
    assert gh.get("/api/ai/feedback?target_type=COCKPIT_CHAT").json()["items"] == []


# =============================================================================
# GATE 2: Strict On-Demand AI (ZERO Auto-Triggers) + Nano Banana x-goog-api-key
# =============================================================================
def test_gate_2_strict_on_demand_ai_zero_auto_triggers_and_nano_banana_header_auth(v4_env, monkeypatch):
    app, tmp_path = v4_env
    gh = _login(app, "GH", "buyer123")
    tech = _login(app, "tech", "tech888")
    today_pt = today_pt_str()

    # Static code hygiene check: ZERO API key query params (`?key=` / `params={"key"`) in llm_router.py!
    router_src = (ROOT / "app" / "ai" / "llm_router.py").read_text(encoding="utf-8")
    assert 'params={"key"' not in router_src
    assert "?key=" not in router_src
    assert "x-goog-api-key" in router_src

    llm_calls: list[str] = []
    img_calls: list[str] = []

    def _spy_json(self, *args, **kwargs):
        llm_calls.append("generate_json")
        return None

    def _spy_text(self, *args, **kwargs):
        llm_calls.append("generate_text")
        return None

    def _spy_img(self, *args, **kwargs):
        img_calls.append("nano_banana")
        return {"ok": False, "error": "spy"}

    monkeypatch.setattr(LLMRouter, "generate_json", _spy_json)
    monkeypatch.setattr(LLMRouter, "generate_text", _spy_text)
    monkeypatch.setattr(LLMRouter, "generate_image_nano_banana", _spy_img)

    # 1. Passive loads MUST make ZERO LLM / Nano Banana / prescription / horse-race AI calls!
    wb = gh.get("/api/workbench").json()
    assert "sites" in wb and len(wb["sites"]) >= 1
    rx0 = gh.get("/api/me/recommendations?site_id=s0008&country_code=US").json()
    assert rx0["prescriptions"] == []
    hr_board = gh.get(f"/api/horse-race/board?start_date={today_pt}&end_date={today_pt}").json()
    assert hr_board["ok"] is True
    assert hr_board["ai_analysis_unlocked"] is False
    assert llm_calls == []
    assert img_calls == []

    # 2. Creative Lab without manual favorite selection -> ZERO peer_benchmarks, ZERO Nano Banana calls!
    lab_resp = gh.post(
        "/api/creative-lab/analyze",
        data={
            "scene_mode": "PRE_LAUNCH_DRAFT",
            "site_id": "s0008",
            "target_country": "US",
            "copy_intensity": "BLITZ",
            "primary_text": "Direct factory 10-vial RT40 kits, >=99% HPLC COA.",
        },
        files={"file": ("draft.png", _make_png(21), "image/png")},
    )
    assert lab_resp.status_code == 200, lab_resp.text
    lab_j = lab_resp.json()
    assert lab_j["result"]["peer_benchmarks"] == []
    assert len(lab_j["result"]["copy_prescriptions"]) == 3
    assert len({c["style_code"] for c in lab_j["result"]["copy_prescriptions"]}) == 3
    assert img_calls == []

    # 3. Manual unlock on Horse-Race window AI analysis -> returns formatted multi-column cards!
    hr_ai = gh.post(
        "/api/horse-race/window-ai-analysis",
        json={"site_id": "s0008", "start_date": today_pt, "end_date": today_pt, "allow_llm": False},
    )
    assert hr_ai.status_code == 200, hr_ai.text
    hr_ai_j = hr_ai.json()
    assert hr_ai_j["ok"] is True
    assert len(hr_ai_j["cards"]) == 3
    assert {c["category"] for c in hr_ai_j["cards"]} == {"CSV_FUNNEL", "CREATIVE_RACE", "VISITOR_14D"}

    # 4. Manual Nano Banana generation against a local mock Gemini server -> verifies `x-goog-api-key` header & NO `?key=`!
    monkeypatch.undo()
    sample_png_b64 = base64.b64encode(_make_png(88)).decode("ascii")
    captured_req: dict[str, Any] = {}

    class _MockGeminiHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            ln = int(self.headers.get("Content-Length") or 0)
            _ = self.rfile.read(ln)
            captured_req["path"] = self.path
            captured_req["x_goog_api_key"] = self.headers.get("x-goog-api-key")
            payload = {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"inlineData": {"mimeType": "image/png", "data": sample_png_b64}},
                            ]
                        }
                    }
                ]
            }
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format, *args):
            return

    srv = HTTPServer(("127.0.0.1", 0), _MockGeminiHandler)
    port = srv.server_port
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        cfg_r = tech.post(
            "/api/ai/config",
            json={
                "provider": "gemini_native",
                "base_url": f"http://127.0.0.1:{port}",
                "api_key": "test_gemini_secret_key_999",
                "image_model": "gemini-2.5-flash-image",
                "enabled": True,
            },
        )
        assert cfg_r.status_code == 200, cfg_r.text

        # Round-2 §2.6: In-app AI image generation (Nano Banana) is permanently retired -> 410 Gone, 0 calls
        gen_r = gh.post(
            "/api/creative-lab/generate-image",
            json={
                "site_id": "s0008",
                "edit_prompt": "Keep 10-vial lyophilized kit crisp with >=99% COA trust bar.",
                "lab_analysis_id": lab_j["analysis_id"],
                "target_country": "US",
            },
        )
        assert gen_r.status_code == 410, gen_r.text
        assert not captured_req
    finally:
        srv.shutdown()
        srv.server_close()


# =============================================================================
# GATE 3: Dual-Layer Budget Cap (ADMIN Override + Recalc, BUYER 403)
# =============================================================================
def test_gate_3_dual_layer_budget_cap_admin_override_and_buyer_403(v4_env):
    app, _ = v4_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # BUYER strictly forbidden (403)
    assert gh.patch("/api/admin/sites/s0008/budget-cap", json={"admin_override_budget_cap_usd": 100.0}).status_code == 403

    # Read initial default cap on s0008
    wb0 = admin.get("/api/workbench").json()
    s8_before = next(s for s in wb0["sites"] if s["site_id"] == "s0008")
    orig_default = float(s8_before["default_daily_budget_cap_usd"])
    assert s8_before["admin_override_budget_cap_usd"] is None
    assert s8_before["effective_budget_cap_usd"] == orig_default

    # ADMIN sets override cap to $90 -> effective cap = $90, blueprint total strictly <= $90!
    r_ov = admin.patch("/api/admin/sites/s0008/budget-cap", json={"admin_override_budget_cap_usd": 90.0})
    assert r_ov.status_code == 200, r_ov.text
    ov_j = r_ov.json()
    assert ov_j["site"]["default_daily_budget_cap_usd"] == orig_default
    assert ov_j["site"]["admin_override_budget_cap_usd"] == 90.0
    assert ov_j["site"]["effective_budget_cap_usd"] == 90.0
    bp = ov_j["battle_blueprint"]
    assert bp["effective_budget_cap_usd"] == 90.0
    assert bp["recommended_total_usd"] <= 90.0

    # ADMIN resets override -> falls back cleanly to orig_default
    r_rst = admin.patch("/api/admin/sites/s0008/budget-cap", json={"reset_override": True})
    assert r_rst.status_code == 200, r_rst.text
    rst_j = r_rst.json()
    assert rst_j["site"]["admin_override_budget_cap_usd"] is None
    assert rst_j["site"]["effective_budget_cap_usd"] == orig_default
    assert rst_j["battle_blueprint"]["recommended_total_usd"] <= orig_default


# =============================================================================
# GATE 4: Mandatory CSV ad_account_id, Account Hub Sync & SCRM Cursor Idempotency
# =============================================================================
def test_gate_4_mandatory_csv_ad_account_account_hub_sync_and_scrm_cursor_idempotency(v4_env):
    app, _ = v4_env
    gh = _login(app, "GH", "buyer123")
    tech = _login(app, "tech", "tech888")
    today_pt = today_pt_str()

    # 1. Unconfigured SCRM degrades gracefully (HTTP 200, NEVER 500!)
    st0 = gh.get("/api/voc/scrm-status?site_id=s0008")
    assert st0.status_code == 200
    assert st0.json()["configured"] is False
    assert "待配置" in st0.json()["status_cn"]
    pull0 = gh.post("/api/voc/scrm-pull", json={"site_id": "s0008", "allow_llm": False})
    assert pull0.status_code == 200
    assert pull0.json()["status"] == "UNCONFIGURED"

    # 2. Spin up local mock Account Hub + SCRM Buffer HTTP server
    hmac_secret = "scrm_test_hmac_secret_xyz"
    scrm_calls: list[str] = []

    class _MockExtHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            from urllib.parse import parse_qsl, urlparse

            parsed = urlparse(self.path)
            if parsed.path == "/api/v1/ad-accounts":
                if self.headers.get("x-api-key") != "ah_key_123":
                    self.send_response(401)
                    self.end_headers()
                    return
                payload = {
                    "next_cursor": "ah_cur_002",
                    "accounts": [
                        {
                            "ad_account_id": "HUB_GH_01",
                            "site_id": "s0008",
                            "account_name": "GH Primary Hub Acct",
                            "account_timezone": "UTC-8",
                            "account_status": "ACTIVE",
                        },
                        {
                            "ad_account_id": "HUB_MG_01",
                            "site_id": "s0010",
                            "account_name": "MG Primary Hub Acct",
                            "account_timezone": "UTC-8",
                            "account_status": "ACTIVE",
                        },
                    ],
                }
            elif parsed.path == "/api/v1/buffer/messages":
                scrm_calls.append(self.path)
                ts = self.headers.get("X-SCRM-Timestamp") or ""
                sig = self.headers.get("X-SCRM-Signature") or ""
                qs_pairs = sorted(parse_qsl(parsed.query))
                canonical_qs = "&".join(f"{k}={v}" for k, v in qs_pairs)
                exp = hmac.new(hmac_secret.encode("utf-8"), f"{ts}.{canonical_qs}".encode("utf-8"), hashlib.sha256).hexdigest()
                assert sig == exp, f"SCRM HMAC mismatch: {sig} != {exp}"
                # Return 2 messages on first cursor; empty on second cursor
                if "cursor=scrm_cur_002" in self.path:
                    payload = {"next_cursor": "scrm_cur_002", "messages": []}
                else:
                    payload = {
                        "next_cursor": "scrm_cur_002",
                        "messages": [
                            {
                                "msg_id": "m_9001",
                                "site_id": "s0008",
                                "country_code": "US",
                                "customer_text": "Hi I am dr.john@clinic-test.org phone +1 415-555-0199, do you have >=99% HPLC batch COA for 10-vial RT40 wholesale?",
                                "agent_reply": "Yes! Every batch ships with Janoshik HPLC COA and 5-8 day tracked US delivery.",
                                "is_qualified_wholesale": True,
                                "created_at": f"{today_pt}T19:00:00Z",
                            },
                            {
                                "msg_id": "m_9002",
                                "site_id": "s0008",
                                "country_code": "PR",
                                "customer_text": "Does shipping to Puerto Rico have customs fee? My email is maria@prlab.net.",
                                "agent_reply": "Flat-rate US domestic shipping to PR with zero island surcharge.",
                                "is_qualified_wholesale": True,
                                "created_at": f"{today_pt}T19:05:00Z",
                            },
                        ],
                    }
            else:
                self.send_response(404)
                self.end_headers()
                return

            raw = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format, *args):
            return

    srv = HTTPServer(("127.0.0.1", 0), _MockExtHandler)
    port = srv.server_port
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        # Configure bridges via TECH console & verify masked secrets + zero financials
        cfg = tech.post(
            "/api/tech/integrations-config",
            json={
                "account_hub": {
                    "base_url": f"http://127.0.0.1:{port}",
                    "api_key": "ah_key_123",
                    "auto_sync_minutes": 15,
                },
                "scrm": {
                    "base_url": f"http://127.0.0.1:{port}",
                    "api_key": "scrm_key_456",
                    "hmac_secret": hmac_secret,
                    "auto_pull_minutes": 15,
                },
            },
        )
        assert cfg.status_code == 200, cfg.text
        cfg_blob = json.dumps(cfg.json(), ensure_ascii=False)
        assert "ah_key_123" not in cfg_blob
        assert hmac_secret not in cfg_blob
        assert "$" not in cfg_blob

        # Round-2 §2.1: External Account Hub sync is retired (410 Gone); manage accounts manually via /manual-save
        sync_r = gh.post("/api/ad-accounts/sync-external", json={})
        assert sync_r.status_code == 410, sync_r.text
        ms1 = gh.post(
            "/api/ad-accounts/manual-save",
            json={"site_id": "s0008", "ad_account_id": "HUB_GH_01", "account_name": "GH US Primary", "account_status": "ACTIVE"},
        )
        assert ms1.status_code == 200, ms1.text
        admin_cli = _login(app, "admin", "peptides888")
        ms2 = admin_cli.post(
            "/api/ad-accounts/manual-save",
            json={"site_id": "s0010", "ad_account_id": "HUB_MG_01", "account_name": "MG US Primary", "account_status": "ACTIVE"},
        )
        assert ms2.status_code == 200, ms2.text
        avail_gh = gh.get("/api/ad-accounts/available").json()
        gh_ids = {a["ad_account_id"] for a in avail_gh["accounts"]}
        assert "HUB_GH_01" in gh_ids
        assert "HUB_MG_01" not in gh_ids

        # Mandatory `ad_account_id` enforcement on CSV upload:
        sample_csv = (
            "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery,Country,Amount spent (USD),Impressions,Link clicks,Landing page views\n"
            f"{today_pt},{today_pt},GH_Hub_Camp,ad_hub_1,GH_Hub_Ad,ACTIVE,US,35.00,900,25,20\n"
        ).encode("utf-8")
        # Missing -> 400
        assert gh.post(
            "/api/csv/upload",
            data={"site_id": "s0008", "snapshot_kind": "DAILY_CANONICAL"},
            files={"file": ("a.csv", sample_csv, "text/csv")},
        ).status_code == 400
        # Cross-site account (`HUB_MG_01` belongs to `s0010`) -> 403
        assert gh.post(
            "/api/csv/upload",
            data={"site_id": "s0008", "ad_account_id": "HUB_MG_01", "snapshot_kind": "DAILY_CANONICAL"},
            files={"file": ("b.csv", sample_csv, "text/csv")},
        ).status_code == 403
        # Unregistered forged account -> 403
        assert gh.post(
            "/api/csv/upload",
            data={"site_id": "s0008", "ad_account_id": "FORGED_999", "snapshot_kind": "DAILY_CANONICAL"},
            files={"file": ("c.csv", sample_csv, "text/csv")},
        ).status_code == 403
        # Valid account -> 200 and strictly bound in SQLite!
        ok_up = gh.post(
            "/api/csv/upload",
            data={"site_id": "s0008", "ad_account_id": "HUB_GH_01", "snapshot_kind": "DAILY_CANONICAL"},
            files={"file": ("ok.csv", sample_csv, "text/csv")},
        )
        assert ok_up.status_code == 200, ok_up.text
        con = connect_db(app.state.settings.db_path)
        try:
            row = con.execute("SELECT ad_account_id FROM ad_insights_snapshots WHERE ad_id = 'ad_hub_1'").fetchone()
            assert row is not None and row["ad_account_id"] == "HUB_GH_01"
        finally:
            con.close()

        # SCRM Buffer pull #1: PII scrubbed, rows inserted, VoC extracted, cursor advanced!
        p1 = gh.post("/api/voc/scrm-pull", json={"site_id": "s0008", "allow_llm": False}).json()
        assert p1["ok"] is True
        assert p1["inserted_messages"] == 2
        assert p1["cursor_token"] == "scrm_cur_002"
        assert p1["voc_extracted_count"] >= 1

        # Verify PII scrubbed in DB (`dr.john@clinic-test.org`, `415-555-0199`, `maria@prlab.net` MUST NOT exist!)
        con = connect_db(app.state.settings.db_path)
        try:
            wa_rows = [dict(r) for r in con.execute("SELECT * FROM whatsapp_inquiries_ledger WHERE inquiry_id LIKE 'SCRM_%'").fetchall()]
            assert len(wa_rows) == 2
            wa_blob = json.dumps(wa_rows, ensure_ascii=False)
            assert "dr.john@clinic-test.org" not in wa_blob
            assert "415-555-0199" not in wa_blob
            assert "maria@prlab.net" not in wa_blob
            cur_row = con.execute("SELECT cursor_token FROM external_sync_cursors WHERE bridge_name = 'scrm_buffer' AND scope_key = 's0008'").fetchone()
            assert cur_row and cur_row["cursor_token"] == "scrm_cur_002"
        finally:
            con.close()

        # SCRM Buffer pull #2: idempotent -> 0 new messages, still 2 rows total!
        p2 = gh.post("/api/voc/scrm-pull", json={"site_id": "s0008", "allow_llm": False}).json()
        assert p2["ok"] is True
        assert p2["inserted_messages"] == 0
    finally:
        srv.shutdown()
        srv.server_close()


# =============================================================================
# GATE 5: Favorites 09:00 BJT Clock & One-Way LEARNED (HTTP 409) Lock
# =============================================================================
def test_gate_5_favorites_0900_bjt_clock_and_one_way_learned_409_lock(v4_env):
    app, _ = v4_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # 1. Pure UTC+8 (`09:00 BJT == 01:00 UTC`) unit tests independent of host timezone
    t_before = datetime(2026, 11, 25, 0, 30, 0, tzinfo=timezone.utc)  # 08:30 BJT
    assert next_0900_bjt_utc(t_before) == datetime(2026, 11, 25, 1, 0, 0, tzinfo=timezone.utc)

    t_exact = datetime(2026, 11, 25, 1, 0, 0, tzinfo=timezone.utc)  # 09:00 BJT
    assert next_0900_bjt_utc(t_exact) == datetime(2026, 11, 26, 1, 0, 0, tzinfo=timezone.utc)

    t_after = datetime(2026, 11, 25, 10, 15, 0, tzinfo=timezone.utc)  # 18:15 BJT
    assert next_0900_bjt_utc(t_after) == datetime(2026, 11, 26, 1, 0, 0, tzinfo=timezone.utc)

    # 2. Save a starred favorite ad
    fav_r = gh.post(
        "/api/adlib/favorites/save",
        json={
            "ad": {
                "id": "998877665544",
                "page": "Apex Bio Factory",
                "title": "RT40 10-Vial Kits · >=99% HPLC COA",
                "body": "Factory direct 10-vial lyophilized kits, 5-8 days US warehouse delivery.",
                "domain": "apexbio.example.com",
                "country": "US",
            },
            "folder": "美区质检参考",
        },
    )
    assert fav_r.status_code == 200, fav_r.text
    fav_id = fav_r.json()["id"]

    # 3. Toggle NONE -> QUEUED -> NONE -> QUEUED
    t1 = gh.post(f"/api/adlib/favorites/{fav_id}/toggle-learn", json={"enabled": True})
    assert t1.status_code == 200 and t1.json()["learning_status"] == "QUEUED"
    assert t1.json()["next_learn_run_utc_iso"].endswith("T01:00:00Z")

    t2 = gh.post(f"/api/adlib/favorites/{fav_id}/toggle-learn", json={"enabled": False})
    assert t2.status_code == 200 and t2.json()["learning_status"] == "NONE"

    t3 = gh.post(f"/api/adlib/favorites/{fav_id}/toggle-learn", json={"enabled": True})
    assert t3.status_code == 200 and t3.json()["learning_status"] == "QUEUED"

    # 4. BUYER cannot force-run batch (403); ADMIN runs batch -> transitions QUEUED -> LEARNED!
    assert gh.post("/api/adlib/favorites/run-learn-batch", json={"allow_llm": False}).status_code == 403
    batch = admin.post("/api/adlib/favorites/run-learn-batch", json={"allow_llm": False})
    assert batch.status_code == 200, batch.text
    bj = batch.json()
    assert bj["learned_count"] == 1

    # Verify serialized favorite shows LEARNED + learned_at + learned_summary
    favs = gh.get("/api/adlib/favorites").json()["items"]
    item = next(x for x in favs if x["id"] == fav_id)
    assert item["learning_status"] == "LEARNED"
    assert item["is_learned"] is True
    assert item["learned_at"]
    assert item["learned_summary"]

    # 5. Repeat toggle on LEARNED item MUST return HTTP 409!
    re_try = gh.post(f"/api/adlib/favorites/{fav_id}/toggle-learn", json={"enabled": True})
    assert re_try.status_code == 409, re_try.text
    re_off = gh.post(f"/api/adlib/favorites/{fav_id}/toggle-learn", json={"enabled": False})
    assert re_off.status_code == 409, re_off.text


# =============================================================================
# GATE 6: Strictly Read-Only POST /api/creatives/precheck (ZERO Cxxxx Issuance)
#         & Static Frontend Hygiene (`index.html` / `app.js`)
# =============================================================================
def test_gate_6_creatives_precheck_strictly_readonly_zero_cxxxx_and_static_hygiene(v4_env, monkeypatch):
    app, _ = v4_env
    gh = _login(app, "GH", "buyer123")

    def _forbid_issue(*args, **kwargs):
        raise AssertionError("Iron Law #2 VIOLATION: precheck MUST NEVER issue Cxxxx via StoreLinkAPIClient!")

    monkeypatch.setattr(StoreLinkAPIClient, "register_creative_link", _forbid_issue)

    con = connect_db(app.state.settings.db_path)
    try:
        cnt_before = int(con.execute("SELECT COUNT(*) AS n FROM creatives_vault").fetchone()["n"])
    finally:
        con.close()

    # 1. Clean creative with full copy -> PASS
    r_ok = gh.post(
        "/api/creatives/precheck",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "hook_tag": "纯度",
            "selling_point_tag": "价格",
            "landing_type": "CATEGORY",
            "landing_value": "bestselling",
            "primary_text": "Direct factory 10-vial RT40 kits with >=99% Janoshik HPLC COA and 5-8 day US cold-chain stock.",
            "headline_text": "PureLyo · >=99% COA 10-Vial Kits",
            "description_text": "Secure Card & Apple Pay · Tracked Delivery",
            "allow_llm": "0",
        },
        files={"file": ("clean_v4.png", _make_png(41), "image/png")},
    )
    assert r_ok.status_code == 200, r_ok.text
    ok_j = r_ok.json()
    assert ok_j["ok"] is True
    assert ok_j["zero_side_effects"] is True
    assert ok_j["issued_store_code"] is None
    assert ok_j["verdict"] == "PASS"
    assert len(ok_j["copy_suggestions"]) >= 3

    # 2. Hard compliance violation (syringe / weight loss) -> BLOCK
    r_blk = gh.post(
        "/api/creatives/precheck",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "landing_type": "CATEGORY",
            "landing_value": "bestselling",
            "primary_text": "Fast weight loss subcutaneous injection syringe kit!",
            "headline_text": "Lose Weight Fast",
            "allow_llm": "0",
        },
        files={"file": ("bad_v4.png", _make_png(42), "image/png")},
    )
    assert r_blk.status_code == 200, r_blk.text
    blk_j = r_blk.json()
    assert blk_j["verdict"] == "BLOCK"
    assert blk_j["can_proceed_to_issue"] is False
    assert len(blk_j["hard_gate_violations"]) >= 1

    # 2b. Self-defined promo/campaign banner (e.g. Black Friday / PROMO_SEASON_CHECK) from LLM MUST NOT hard-block
    from app.ai.llm_router import LLMRouter

    monkeypatch.setattr(LLMRouter, "public_status", lambda self: {"active": True, "engine_mode": "LLM_MOCK", "model": "mock-vision"})
    monkeypatch.setattr(
        LLMRouter,
        "generate_json",
        lambda self, prompt, image_bytes=None, reasoning_effort="low", **_kwargs: {
            "hard_gate_violations": [
                {
                    "code": "PROMO_SEASON_CHECK",
                    "match": "BLACK FRIDAY - SPECIAL OFFERS LIVE NOW",
                    "reason": "画面顶部横幅强绑定黑五节点 (Black Friday)，若当前非11月黑五促销期直接投放，会导致严重的时效穿帮与虚假促销感。",
                }
            ],
            "visual_qa_points": ["品牌与规格合规"],
            "landing_match_note": "落地页匹配正常",
        },
    )
    r_promo = gh.post(
        "/api/creatives/precheck",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "landing_type": "CATEGORY",
            "landing_value": "bestselling",
            "primary_text": "PureLyo Black Friday Special Offers Live Now on RT40 & TR20 10-vial kits.",
            "headline_text": "Factory Direct 10-Vial Kits · >=99% COA",
            "allow_llm": "1",
        },
        files={"file": ("promo_ok_v4.png", _make_png(77), "image/png")},
    )
    assert r_promo.status_code == 200, r_promo.text
    promo_j = r_promo.json()
    assert promo_j["verdict"] != "BLOCK"
    assert promo_j["can_proceed_to_issue"] is True
    assert not any(v.get("code") == "PROMO_SEASON_CHECK" for v in promo_j["hard_gate_violations"])

    # 3. Verify ZERO rows inserted into `creatives_vault` (strictly read-only!)
    con = connect_db(app.state.settings.db_path)
    try:
        cnt_after = int(con.execute("SELECT COUNT(*) AS n FROM creatives_vault").fetchone()["n"])
    finally:
        con.close()
    assert cnt_after == cnt_before

    # 3b. Verify non-blocking `force_issue=1` allows BUYER to upload & issue link even when risk warnings fire
    monkeypatch.undo()
    r_force = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "primary_text": "Fast weight loss subcutaneous injection syringe kit!",
            "headline_text": "Lose Weight Fast",
            "auto_issue": "1",
            "force_issue": "1",
        },
        files={"file": ("force_ok_v4.png", _make_png(88), "image/png")},
    )
    assert r_force.status_code == 200, r_force.text
    force_j = r_force.json()
    assert force_j.get("issued_result") and force_j["issued_result"].get("ok") is True
    issued_code = force_j["issued_result"].get("store_cr_code")
    assert issued_code
    assert force_j["issued_result"].get("forced_override") is True

    # 3c. Verify `upload_filename` appears in `/api/workbench` (without leaking `file_path`)
    #     and lossless `POST /api/creatives/{site_id}/{cr_code}/archive` hides from list while preserving all data
    wb_after_force = gh.get("/api/workbench").json()
    found_cv = next((c for c in wb_after_force.get("creatives_vault", []) if c.get("store_cr_code") == issued_code), None)
    assert found_cv is not None
    assert found_cv.get("upload_filename") == "force_ok_v4.png"
    assert found_cv.get("links_vault_archived") is False
    assert "file_path" not in found_cv

    mg = _login(app, "MG", "buyer123")
    assert mg.post(f"/api/creatives/s0008/{issued_code}/archive", json={"archived": True}).status_code == 403

    r_arch = gh.post(f"/api/creatives/s0008/{issued_code}/archive", json={"archived": True})
    assert r_arch.status_code == 200, r_arch.text
    assert r_arch.json()["ok"] is True
    assert r_arch.json()["links_vault_archived"] is True

    wb_after_arch = gh.get("/api/workbench").json()
    arch_cv = next((c for c in wb_after_arch.get("creatives_vault", []) if c.get("store_cr_code") == issued_code), None)
    assert arch_cv is not None
    assert arch_cv.get("links_vault_archived") is True
    assert arch_cv.get("lifecycle_state") == "TESTING_ABO"
    assert arch_cv.get("tracking_url")

    r_unarch = gh.post(f"/api/creatives/s0008/{issued_code}/archive", json={"archived": False})
    assert r_unarch.status_code == 200 and r_unarch.json()["links_vault_archived"] is False

    # 3d. Verify companion copy persistence:
    #     (i) on-demand `POST /api/creatives/{site_id}/{cr_code}/generate-copy` for non-prechecked links + 403 RBAC
    assert mg.post(f"/api/creatives/s0008/{issued_code}/generate-copy", json={"allow_llm": False}).status_code == 403
    r_gen = gh.post(f"/api/creatives/s0008/{issued_code}/generate-copy", json={"allow_llm": False})
    assert r_gen.status_code == 200, r_gen.text
    gen_j = r_gen.json()
    assert gen_j["ok"] is True and len(gen_j["companion_copies"]) == 3
    wb_after_gen = gh.get("/api/workbench").json()
    gen_cv = next((c for c in wb_after_gen.get("creatives_vault", []) if c.get("store_cr_code") == issued_code), None)
    assert gen_cv is not None and len(gen_cv.get("companion_copies") or []) == 3

    #     (ii) precheck copy suggestions passed during `POST /api/creatives/pre-audit` are persisted verbatim
    pc_sugs_payload = [
        {"angle": "预检风格1", "primary_text": "Direct factory RT40 10-vial kits with HPLC COA.", "headline_text": "PureLyo >=99% COA", "description_text": "5-8 Day US Tracked"},
        {"angle": "预检风格2", "primary_text": "US cold-chain stock TR30 & RT40 ready to ship.", "headline_text": "In Stock · Factory Direct", "description_text": "Secure Card & Apple Pay"},
    ]
    r_with_pc = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "auto_issue": "1",
            "force_issue": "1",
            "precheck_copy_suggestions_json": json.dumps(pc_sugs_payload, ensure_ascii=False),
        },
        files={"file": ("prechecked_v4.png", _make_png(89), "image/png")},
    )
    assert r_with_pc.status_code == 200, r_with_pc.text
    pc_code = r_with_pc.json()["issued_result"]["store_cr_code"]
    wb_after_pc = gh.get("/api/workbench").json()
    pc_cv = next((c for c in wb_after_pc.get("creatives_vault", []) if c.get("store_cr_code") == pc_code), None)
    assert pc_cv is not None and len(pc_cv.get("companion_copies") or []) == 2
    assert pc_cv["companion_copies"][0]["angle"] == "预检风格1"

    # 3e. Verify No-Installment Iron Law: Klarna/Afterpay/Pay in 4/分期 flagged by lexicon & absent from generated copy
    for sg in gen_cv.get("companion_copies") or []:
        blob_sg = f"{sg.get('primary_text','')} {sg.get('headline_text','')} {sg.get('description_text','')}".lower()
        for bad_pay in ("klarna", "afterpay", "affirm", "4-pay", "4 pagos", "pay in 4", "分期"):
            assert bad_pay not in blob_sg, f"Installment word {bad_pay} leaked into companion copy: {sg}"
    r_inst = gh.post(
        "/api/creatives/precheck",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "landing_type": "CATEGORY",
            "landing_value": "bestselling",
            "primary_text": "Direct factory RT40 10-vial kits with Klarna Pay in 4 installments!",
            "headline_text": "PureLyo >=99% COA",
            "allow_llm": "0",
        },
        files={"file": ("inst_v4.png", _make_png(91), "image/png")},
    )
    assert r_inst.status_code == 200
    assert any(v.get("code") == "BANNED_FAKE_PAYMENT_CLAIM" for v in r_inst.json().get("hard_gate_violations", []))

    # 4. Static frontend hygiene checks (`index.html` line 125 duplicate `</script></script>` fixed + bumped `?v=`)
    import re
    idx_html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    assert "</script></script>" not in idx_html
    m_css = re.search(r"styles\.css\?v=(\d+)", idx_html)
    m_js = re.search(r"app\.js\?v=(\d+)", idx_html)
    assert m_css and int(m_css.group(1)) >= 400, f"Expected styles.css?v>=400 in index.html, got {m_css}"
    assert m_js and int(m_js.group(1)) >= 400, f"Expected app.js?v>=400 in index.html, got {m_js}"

    app_js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "保本线" not in app_js
    assert "全部已入库" not in app_js
    assert "auto_init=true" not in app_js
    assert "/api/cockpit/period-board" in app_js
    assert "/api/horse-race/window-ai-analysis" in app_js
    assert "/api/creative-lab/generate-image" not in app_js
    assert "/api/ad-accounts/manual-save" in app_js
    assert "/cross-site-analysis" not in app_js
    assert "/api/creatives/precheck" in app_js
    assert "/api/voc/scrm-pull" in app_js
    assert "/api/admin/sites/" in app_js and "/budget-cap" in app_js
    assert "/toggle-learn" in app_js
