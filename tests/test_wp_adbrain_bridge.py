"""Automated Verification Suite for WordPress `peptide-core` `AdBrain_Bridge` Dual-Bridge Protocol,
Offline Checkpoint Package Compatibility, Horse-Race Truth Injection & TECH Zero-Financial RBAC
(`tests/test_wp_adbrain_bridge.py`).
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.schema import connect_db
from app.integrations.store_link_api import (
    ROUTE_ISSUE,
    ROUTE_OPTIONS,
    ROUTE_PULL,
    build_adbrain_bridge_headers,
    build_rest_route_url,
    validate_lp_ver,
)
from app.main import create_app


def _make_png(seed: int) -> bytes:
    im = Image.new("RGB", (320, 320), ((seed * 37) % 180 + 30, (seed * 53) % 170 + 35, (seed * 71) % 180 + 30))
    draw = ImageDraw.Draw(im)
    draw.rectangle([28, 28, 280, 280], outline=(245, 245, 250), width=6)
    draw.ellipse([80, 90, 240, 250], fill=(20, 120, 195))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def bridge_env(monkeypatch):
    import gc
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_wp_bridge.sqlite"))
        monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
        monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
        monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
        monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
        monkeypatch.setenv("STORE_LINK_API_MODE", "auto")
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


def test_1_hmac_signature_php_byte_parity_and_no_silent_mock_fallback(bridge_env, monkeypatch):
    """DoD #1:
    - Exact byte-for-byte HMAC-SHA256 parity with WP PHP `AdBrain_Bridge` on GET (empty body) & POST (UTF-8 Chinese JSON).
    - `?rest_route=/peptide/v1/adbrain/...` routing; query string excluded from canonical `route_path`.
    - Online site NEVER falls back to `MOCK_STORE_ISSUER` local fake `C0001` when network fails!
    - Live issue succeeds when WP responds, carrying compressed `image_base64`, `attrs`, `landing_url`, and validated `lp_ver`.
    """
    app, _ = bridge_env
    secret = "wp_bridge_secret_2026_test"

    # 1) GET signature parity (empty body SHA256)
    h_get = build_adbrain_bridge_headers("s0008", secret, "GET", ROUTE_PULL, b"", timestamp=1795350000, nonce="abc123nonce")
    expected_empty_sha = hashlib.sha256(b"").hexdigest()
    expected_canonical_get = f"GET\n/peptide/v1/adbrain/pull\n1795350000\nabc123nonce\n{expected_empty_sha}"
    expected_sign_get = hmac.new(secret.encode("utf-8"), expected_canonical_get.encode("utf-8"), hashlib.sha256).hexdigest()
    assert h_get["X-AdBrain-Site"] == "s0008"
    assert h_get["X-AdBrain-Time"] == "1795350000"
    assert h_get["X-AdBrain-Nonce"] == "abc123nonce"
    assert h_get["X-AdBrain-Sign"] == expected_sign_get

    # 2) POST signature parity with UTF-8 Chinese JSON body
    cn_body = json.dumps({"attrs": {"hook": "冷链纯度", "angle": "真实COA检测"}, "lp_ver": "v2_coa"}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    h_post = build_adbrain_bridge_headers("s0008", secret, "POST", ROUTE_ISSUE, cn_body, timestamp=1795350123, nonce="post999")
    expected_canonical_post = f"POST\n/peptide/v1/adbrain/creatives/issue\n1795350123\npost999\n{hashlib.sha256(cn_body).hexdigest()}"
    expected_sign_post = hmac.new(secret.encode("utf-8"), expected_canonical_post.encode("utf-8"), hashlib.sha256).hexdigest()
    assert h_post["X-AdBrain-Sign"] == expected_sign_post

    # 3) `?rest_route=` URL builder & `lp_ver` validation
    url = build_rest_route_url("https://vialcove.example.com/", ROUTE_PULL, {"from": "2026-11-15", "to": "2026-11-22", "mode": "last"})
    assert url.startswith("https://vialcove.example.com/?rest_route=/peptide/v1/adbrain/pull&")
    assert "from=2026-11-15" in url and "mode=last" in url
    assert validate_lp_ver("v2_coa-1.0") == "v2_coa-1.0"
    with pytest.raises(ValueError):
        validate_lp_ver("bad ver with spaces!")

    # 4) Configure `s0008` as a real online site via TECH endpoint
    tech = _login(app, "tech", "tech888")
    gh = _login(app, "GH", "buyer123")
    cfg_r = tech.post(
        "/api/tech/sites/s0008/bridge-config",
        json={"store_api_base_url": "https://vialcove.example.com", "store_api_hmac_secret": secret},
    )
    assert cfg_r.status_code == 200, cfg_r.text
    assert secret not in cfg_r.text  # Never echo secret!

    # Simulate timeout on live site -> MUST fail loudly (504) and NEVER fabricate fake `C0001`!
    def _boom_timeout(method, url, **kwargs):
        raise httpx.ConnectTimeout("simulated timeout")

    monkeypatch.setattr(httpx, "request", _boom_timeout)

    pre = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "page_name_used": "VialCove Research Supply",
            "l1_product_line": "冻干瓶组合套盒",
            "l1_offer_structure": "阶梯批发报价",
            "l1_target_tier": "诊所/实验室 B2B",
            "primary_text": "US cold-chain warehouse RT40 10-vial kits with >=99% HPLC COA verified. Transparent pricing online.",
            "headline_text": "RT40 10-Vial Kits · >=99% HPLC COA",
            "description_text": "5-8 Day Tracked Delivery · US Stock",
        },
        files={"file": ("online_fail.png", _make_png(11), "image/png")},
    )
    assert pre.status_code == 200, pre.text
    pre_j = pre.json()
    assert pre_j["link_options"]["mode"] == "LIVE_BRIDGE_UNAVAILABLE"

    # Attempt confirm-link -> MUST return 504 and zero local Cxxxx rows in DB!
    fail_issue = gh.post(
        "/api/creatives/confirm-link",
        json={
            "draft_cr_id": pre_j["draft_cr_id"],
            "overrides": {
                "hook_tag": "冷链纯度",
                "selling_point_tag": "纯度",
                "landing_type": "CATEGORY",
                "landing_value": "bestselling",
                "lp_ver": "v2_coa",
            },
        },
    )
    assert fail_issue.status_code == 504, fail_issue.text
    assert "UNREG" in fail_issue.json()["detail"]

    con = connect_db(app.state.settings.db_path)
    try:
        cnt_fake = con.execute("SELECT COUNT(*) FROM creatives_vault WHERE site_id = 's0008' AND store_cr_code IS NOT NULL").fetchone()[0]
        assert cnt_fake == 0, "Online site MUST NEVER silently fabricate local Cxxxx codes!"
    finally:
        con.close()

    # 5) Now simulate live WP returning valid `C0888` -> verify signed headers & payload contract!
    captured: dict[str, Any] = {}

    def _ok_wp(method, url, content=None, headers=None, timeout=None, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["content"] = content or b""
        captured["headers"] = dict(headers or {})
        req = httpx.Request(method, url)
        return httpx.Response(
            200,
            request=req,
            json={
                "ok": True,
                "data": {
                    "cr_code": "C0888",
                    "tracking_url": "https://www.vialcove.com/?vc_catalog_category=bestselling&cr=C0888&lp_ver=v2_coa",
                    "landing_url": "https://www.vialcove.com/?vc_catalog_category=bestselling",
                    "lp_ver": "v2_coa",
                    "thumb_url": "https://www.vialcove.com/wp-content/uploads/c0888.jpg",
                },
            },
        )

    monkeypatch.setattr(httpx, "request", _ok_wp)

    ok_issue = gh.post(
        "/api/creatives/confirm-link",
        json={
            "draft_cr_id": pre_j["draft_cr_id"],
            "overrides": {
                "hook_tag": "冷链纯度",
                "selling_point_tag": "纯度",
                "landing_type": "CATEGORY",
                "landing_value": "bestselling",
                "lp_ver": "v2_coa",
            },
        },
    )
    assert ok_issue.status_code == 200, ok_issue.text
    ok_j = ok_issue.json()
    assert ok_j["issuer_mode"] == "LIVE_STORE_API"
    assert ok_j["store_cr_code"] == "C0888"
    assert ok_j["lp_ver"] == "v2_coa"
    assert captured["url"] == "https://vialcove.example.com/?rest_route=/peptide/v1/adbrain/creatives/issue"

    # Recompute signature independently on captured request bytes to prove 100% parity!
    ch = captured["headers"]
    recomputed = build_adbrain_bridge_headers(
        ch["X-AdBrain-Site"],
        secret,
        captured["method"],
        ROUTE_ISSUE,
        captured["content"],
        timestamp=ch["X-AdBrain-Time"],
        nonce=ch["X-AdBrain-Nonce"],
    )
    assert ch["X-AdBrain-Sign"] == recomputed["X-AdBrain-Sign"]
    sent_json = json.loads(captured["content"].decode("utf-8"))
    assert sent_json["attrs"]["hook"] == "冷链纯度"
    assert sent_json["lp_ver"] == "v2_coa"
    assert "?vc_catalog_category=bestselling" in sent_json["landing_url"]
    assert len(sent_json["image_base64"]) > 50


def test_2_report_sample_and_pull_cents_unreg_persona_and_cashier_diagnosis(bridge_env):
    """DoD #2:
    Feed WP `pull` / `report-sample.json` payload with integer cents (`spend_cents: 2350`, `sales_cents: 15900`),
    `UNREG`, `valid_visitors: 35`, `intent: {high:3, mid:9, low:23, invalid:5}`, `cashier: 2`, 15-dim `profiles`,
    and two-stage cashier drop scenarios (`CHECKOUT_TO_CASHIER_DROP` & `CASHIER_TO_PAID_DROP`).
    """
    app, _ = bridge_env
    gh = _login(app, "GH", "buyer123")

    sample_pull_payload = {
        "from": "2026-11-16",
        "to": "2026-11-22",
        "mode": "last",
        "creatives_catalog": [
            {
                "cr_code": "C0301",
                "attrs": {"hook": "冷链纯度", "fmt": "单图", "angle": "纯度", "lang": "英文"},
                "landing_url": "https://www.vialcove.com/?vc_catalog_category=bestselling",
                "lp_ver": "v1_coa",
                "thumb_url": "https://www.vialcove.com/uploads/c0301.jpg",
                "note": "瓶阵 COA 首图",
            },
            {
                "cr_code": "C0302",
                "attrs": {"hook": "现货库存", "fmt": "单图", "angle": "信任", "lang": "英文"},
                "landing_url": "https://www.vialcove.com/product/rt40/",
                "note": "结账跳转断层测试图",
            },
            {
                "cr_code": "C0303",
                "attrs": {"hook": "工厂源头", "fmt": "单图", "angle": "性价比", "lang": "英文"},
                "landing_url": "https://www.vialcove.com/product/tr30/",
                "note": "收银台通道拒付保护测试图",
            },
        ],
        "range_board": [
            {
                "cr_code": "C0301",
                "spend_cents": 2350,
                "sales_cents": 15900,
                "clicks": 42,
                "visitors": 40,
                "valid_visitors": 35,
                "intent": {"high": 3, "mid": 9, "low": 23, "invalid": 5},
                "add_to_cart": 6,
                "checkout": 4,
                "cashier": 2,
                "orders": 1,
            },
            {
                "cr_code": "C0302",
                "spend_cents": 4500,
                "sales_cents": 0,
                "clicks": 58,
                "visitors": 55,
                "valid_visitors": 50,
                "intent": {"high": 2, "mid": 8, "low": 40, "invalid": 5},
                "add_to_cart": 10,
                "checkout": 8,
                "cashier": 2,
                "orders": 0,
            },
            {
                "cr_code": "C0303",
                "spend_cents": 6500,
                "sales_cents": 0,
                "clicks": 62,
                "visitors": 60,
                "valid_visitors": 58,
                "intent": {"high": 4, "mid": 10, "low": 44, "invalid": 2},
                "add_to_cart": 9,
                "checkout": 7,
                "cashier": 6,
                "orders": 0,
            },
            {
                "cr_code": "UNREG",
                "spend_cents": 1200,
                "sales_cents": 0,
                "clicks": 20,
                "visitors": 18,
                "valid_visitors": 15,
                "intent": {"high": 0, "mid": 1, "low": 14, "invalid": 3},
                "add_to_cart": 0,
                "checkout": 0,
                "cashier": 0,
                "orders": 0,
            },
        ],
        "profiles": {
            "C0301": {
                "os": {"iOS": 22, "Windows": 9, "Android": 4},
                "model": {"iPhone 16 Pro": 14, "Desktop": 9},
                "browser": {"Safari": 22, "Chrome": 13},
                "region": {"TX": 10, "CA": 9, "NY": 8, "FL": 8},
                "city": {"Houston": 6, "Austin": 4},
                "timezone": {"America/New_York": 14, "America/Chicago": 12, "America/Los_Angeles": 6, "UTC": 3},
                "tier": {"高端": 21, "主流": 11, "低端": 3},
                "os_version": {"18.1": 18},
                "device": {"mobile": 26, "desktop": 9},
                "screen": {"430x932": 15, "1920x1080": 9},
                "country": {"US": 34, "PR": 1},
                "isp": {"Comcast": 15, "AT&T": 12},
                "ip_type": {"ISP": 31, "BUSINESS": 4},
                "language": {"en-US": 35},
                "placement": {"Facebook_Feed": 25, "Instagram_Feed": 10},
                "avg_dwell_s": 78.5,
                "scroll_75_share": 0.62,
            }
        },
        "unregistered_ads": [{"ad_id": "ad_unreg_01", "ad_name": "Wild_NoCode_Ad", "clicks": 20, "visitors": 18}],
        "missing_param_ads": [{"ad_id": "ad_miss_02", "ad_name": "Broken_UTM_Ad", "clicks": 16, "visitors": 0}],
        "untagged_visitors": {"count": 15, "total_fb_visitors": 100},
        "orders_ledger": [
            {
                "order_id": "WP_ORD_301",
                "created_at_gmt": "2026-11-21T19:00:00Z",
                "status": "processing",
                "country": "US",
                "state": "TX",
                "zip_prefix": "770",
                "subtotal_cents": 14900,
                "shipping_cents": 1000,
                "total_cents": 15900,
                "attributed_cr_code": "C0301",
                "is_test_hint": False,
                "items": [{"sku": "RT40", "qty": 1, "price_cents": 14900}],
            },
            {
                "order_id": "WP_ORD_TEST_999",
                "created_at_gmt": "2026-11-21T19:10:00Z",
                "status": "completed",
                "country": "US",
                "total_cents": 100,
                "attributed_cr_code": "UNREG",
                "is_test_hint": True,
                "items": [{"sku": "RT40", "qty": 1, "price_cents": 100}],
            },
        ],
    }

    # Phase 3 micro-patch: BUYER cannot inject synthetic `bridge_payload` overrides (403); ADMIN can!
    assert gh.post("/api/store/s0008/pull-bridge", json={"bridge_payload": sample_pull_payload}).status_code == 403
    admin = _login(app, "admin", "peptides888")
    r_pull = admin.post("/api/store/s0008/pull-bridge", json={"bridge_payload": sample_pull_payload})
    assert r_pull.status_code == 200, r_pull.text
    pj = r_pull.json()
    assert pj["catalog_creatives_synced"] == 3
    assert pj["truth_creatives_synced"] == 3
    assert pj["orders_ingested"] == 2
    assert pj["bridge_alerts"]["untagged_alert"] is True
    assert pj["bridge_alerts"]["untagged_share_pct"] == 15.0

    # Verify DB invariants: no fake `s0008_UNREG` row, test order scrubbed, cents converted accurately
    con = connect_db(app.state.settings.db_path)
    try:
        assert con.execute("SELECT 1 FROM creatives_vault WHERE global_cr_id LIKE '%UNREG%'").fetchone() is None
        o_real = con.execute("SELECT gross_paid_usd, attributed_cr_id, is_internal_test FROM unified_orders WHERE order_id = 'WP_ORD_301'").fetchone()
        o_test = con.execute("SELECT attributed_cr_id, is_internal_test FROM unified_orders WHERE order_id = 'WP_ORD_TEST_999'").fetchone()
        assert float(o_real["gross_paid_usd"]) == 159.0
        assert o_real["attributed_cr_id"] == "s0008_C0301"
        assert int(o_real["is_internal_test"]) == 0
        assert o_test["attributed_cr_id"] is None
        assert int(o_test["is_internal_test"]) == 1
    finally:
        con.close()

    # Check Horse-Race War Room rendering & exact formulas
    war = gh.get("/api/horse-race/war-room").json()
    by_id = {x["global_cr_id"]: x for x in war["all_scored_creatives"]}

    c301 = by_id["s0008_C0301"]
    assert c301["spend_usd"] == 23.5
    assert c301["paid_revenue_usd"] == 159.0
    assert c301["store_valid_visitors"] == 35
    assert c301["store_intent"] == {"high": 3, "mid": 9, "low": 23, "invalid": 5}
    assert c301["store_checkout"] == 4
    assert c301["store_cashier"] == 2
    assert c301["store_orders"] == 1
    assert c301["clean_visit_rate_pct"] == 83.3  # 35 / 42 * 100
    assert c301["b2b_persona_score"] >= 65.0
    assert c301["cpqi_usd"] == round(23.5 / 4, 2)  # $23.50 / 4 checkout = $5.88
    assert c301["lift_vs_site"] > 1.0
    assert c301["store_profiles_15d"]["avg_dwell_s"] == 78.5

    # Two-stage cashier diagnosis: C0302 (`checkout=8, cashier=2 -> 25% < 50%`)
    c302 = by_id["s0008_C0302"]
    assert c302["cashier_diagnosis"] is not None
    assert c302["cashier_diagnosis"]["code"] == "CHECKOUT_TO_CASHIER_DROP"
    assert "站内结账页跳收银台桥接流失" in c302["cashier_diagnosis"]["label_cn"]

    # Two-stage cashier diagnosis + shield: C0303 (`cashier=6, orders=0 -> MUST NOT blacklist!`)
    c303 = by_id["s0008_C0303"]
    assert c303["cashier_diagnosis"] is not None
    assert c303["cashier_diagnosis"]["code"] == "CASHIER_TO_PAID_DROP"
    assert "严禁误杀好素材" in c303["cashier_diagnosis"]["label_cn"]
    assert c303["can_blacklist"] is False

    # Missing-param / UNREG alerts & periodic report bottleneck injection
    assert war["bridge_alerts"]["has_any_alert"] is True
    assert war["bridge_alerts"]["total_unreg_ads"] >= 1
    assert war["bridge_alerts"]["total_missing_param_ads"] == 1
    assert len(war["cashier_bottleneck_alerts"]) == 2

    rpt = gh.post("/api/reports/generate", json={"report_type": "DAILY"}).json()["report"]
    assert len(rpt["sql_truth"]["cashier_bottleneck_alerts"]) == 2
    assert "站内结账页跳收银台桥接流失" in rpt["markdown_body"] or "客户已进收银台但未付成" in rpt["markdown_body"]


def test_3_offline_checkpoint_export_v1_and_peptide_hq_csv(bridge_env):
    """Offline fallback: `Creatives\\Export` (`format: 1`, `range`/`all`/`current_version`) JSON & `peptide-hq` cross-store CSV."""
    app, _ = bridge_env
    gh = _login(app, "GH", "buyer123")

    # 1) `Creatives\Export` v1 JSON
    export_v1 = {
        "format": 1,
        "site": "s0008",
        "range": {
            "from": "2026-11-18",
            "to": "2026-11-22",
            "rows": [
                {
                    "cr_code": "C0401",
                    "spend_cents": 3100,
                    "sales_cents": 21900,
                    "clicks": 30,
                    "visitors": 28,
                    "valid_visitors": 26,
                    "intent": {"high": 4, "mid": 6, "low": 16, "invalid": 2},
                    "add_to_cart": 5,
                    "checkout": 3,
                    "cashier": 2,
                    "orders": 1,
                }
            ],
            "profiles": {
                "C0401": {
                    "device": {"desktop": 12, "mobile": 14},
                    "tier": {"高端": 16, "主流": 10},
                    "timezone": {"America/New_York": 20, "America/Chicago": 6},
                    "avg_dwell_s": 92.0,
                    "scroll_75_share": 0.70,
                }
            },
        },
        "all": {"rows": []},
        "current_version": {"rows": []},
    }
    up_json = gh.post(
        "/api/store/import-export",
        data={"site_id": "s0008"},
        files={"file": ("checkpoint_export_v1.json", json.dumps(export_v1).encode("utf-8"), "application/json")},
    )
    assert up_json.status_code == 200, up_json.text
    assert up_json.json()["truth_creatives_synced"] == 1

    # 2) `peptide-hq` cross-store CSV (contains s0008 + s0009; only s0008 imported when site_id=s0008)
    hq_csv = (
        "site_id,cr_code,visitors,valid_visitors,intent_high,intent_mid,add_to_cart,checkout,cashier,orders,spend_cents,sales_cents\n"
        "s0008,C0402,44,39,5,8,7,5,4,2,5200,39800\n"
        "s0009,C0999,20,18,1,2,1,1,0,0,1500,0\n"
    ).encode("utf-8")
    up_csv = gh.post(
        "/api/store/import-export",
        data={"site_id": "s0008"},
        files={"file": ("peptide_hq_board.csv", hq_csv, "text/csv")},
    )
    assert up_csv.status_code == 200, up_csv.text

    con = connect_db(app.state.settings.db_path)
    try:
        c401 = con.execute("SELECT store_spend_usd, store_sales_usd, store_valid_visitors_cnt FROM creatives_vault WHERE global_cr_id = 's0008_C0401'").fetchone()
        c402 = con.execute("SELECT store_spend_usd, store_sales_usd, store_cashier_cnt, store_orders_cnt FROM creatives_vault WHERE global_cr_id = 's0008_C0402'").fetchone()
        c999 = con.execute("SELECT 1 FROM creatives_vault WHERE global_cr_id = 's0008_C0999'").fetchone()
        assert float(c401["store_spend_usd"]) == 31.0 and float(c401["store_sales_usd"]) == 219.0 and int(c401["store_valid_visitors_cnt"]) == 26
        assert float(c402["store_spend_usd"]) == 52.0 and float(c402["store_sales_usd"]) == 398.0 and int(c402["store_cashier_cnt"]) == 4 and int(c402["store_orders_cnt"]) == 2
        assert c999 is None
    finally:
        con.close()


def test_4_tech_bridge_config_health_and_strict_zero_financial_rbac(bridge_env, monkeypatch):
    """DoD #2 (TECH RBAC):
    - TECH configures site URL & rotates secret, tests live HMAC connectivity, triggers sync, and views health + leak counts.
    - ZERO financial tokens (`$`, `spend`, `sales`, `revenue`, `profit`, `cogs`, `gross_paid`, `roas`) anywhere in TECH responses!
    - TECH gets 403 on all business/financial endpoints; BUYER gets 403 on TECH bridge config endpoints!
    """
    app, _ = bridge_env
    tech = _login(app, "tech", "tech888")
    gh = _login(app, "GH", "buyer123")

    # BUYER must be 403 on TECH bridge config/test/sync
    assert gh.post("/api/tech/sites/s0008/bridge-config", json={"store_api_base_url": "https://x.test"}).status_code == 403
    assert gh.post("/api/tech/sites/s0008/bridge-test").status_code == 403
    assert gh.post("/api/tech/sites/s0008/bridge-sync").status_code == 403

    # TECH must be 403 on all financial / business routes
    assert tech.get("/api/workbench").status_code == 403
    assert tech.get("/api/horse-race/war-room").status_code == 403
    assert tech.post("/api/store/s0008/pull-bridge", json={}).status_code == 403
    assert tech.get("/api/admin/overview-charts").status_code == 403

    # TECH updates site bridge URL + secret
    secret = "rotated_secret_xyz"
    r_cfg = tech.post(
        "/api/tech/sites/s0008/bridge-config",
        json={"store_api_base_url": "https://vialcove.example.com", "store_api_hmac_secret": secret},
    )
    assert r_cfg.status_code == 200
    assert r_cfg.json()["secret_updated"] is True
    assert secret not in r_cfg.text

    def _mock_live(method, url, **kwargs):
        req = httpx.Request(method, url)
        if ROUTE_OPTIONS in url:
            return httpx.Response(
                200,
                request=req,
                json={"vocab": {"hook": ["冷链纯度"], "fmt": ["单图"], "angle": ["纯度"], "lang": ["英文"]}, "landing_pages": [{"type": "HOME", "url": "https://www.vialcove.com/", "label": "首页"}]},
            )
        return httpx.Response(
            200,
            request=req,
            json={
                "range_board": [{"cr_code": "C0501", "spend_cents": 9900, "sales_cents": 49900, "visitors": 30, "valid_visitors": 28}],
                "unregistered_ads": [{"ad_id": "ad_x", "ad_name": "Wild", "clicks": 10, "visitors": 8}],
                "missing_param_ads": [{"ad_id": "ad_y", "ad_name": "Miss", "clicks": 12, "visitors": 0}],
                "untagged_visitors": {"count": 12, "total_fb_visitors": 80},
            },
        )

    monkeypatch.setattr(httpx, "request", _mock_live)

    r_test = tech.post("/api/tech/sites/s0008/bridge-test")
    assert r_test.status_code == 200 and r_test.json()["ok"] is True

    r_sync = tech.post("/api/tech/sites/s0008/bridge-sync", json={"days": 7})
    assert r_sync.status_code == 200 and r_sync.json()["ok"] is True
    assert r_sync.json()["missing_param_ads_count"] == 1
    assert r_sync.json()["untagged_alert"] is True

    r_ov = tech.get("/api/tech/overview")
    assert r_ov.status_code == 200
    ov = r_ov.json()
    s8_health = next(s for s in ov["sites_tech_health"] if s["site_id"] == "s0008")
    assert s8_health["bridge_mode"] == "LIVE_BRIDGE"
    assert s8_health["bridge_last_status"] == "OK"
    assert s8_health["bridge_last_latency_ms"] is not None
    assert s8_health["missing_param_ads_count"] == 1
    assert s8_health["untagged_alert"] is True

    # Strict zero-financial guarantee across EVERY TECH endpoint response!
    for resp_obj in (r_cfg.json(), r_test.json(), r_sync.json(), ov):
        raw_low = json.dumps(resp_obj, ensure_ascii=False).lower()
        assert secret not in raw_low
        for restricted in ("$", "spend", "sales", "revenue", "profit", "cogs", "gross_paid", "roas"):
            assert restricted not in raw_low, f"TECH leak '{restricted}' in response!"


def test_5_peptide_core_0_34_13_verbatim_spec_parity(bridge_env, monkeypatch):
    """End-to-end verbatim contract test against official `peptide-core 0.34.13` (`AdBrain接口文档.html` §1–§9):
    1) One-click `{"stores": [...]}` JSON import + `X-AdBrain-Site: korgavex.com` + `/wp-json/peptide/v1/adbrain/` URL + `?rest_route=` fallback;
    2) `GET options` list `vocab` + `store_timezone` + `landing_pages` whitelist;
    3) `POST creatives/issue` with `409 in_progress` retry, `code`, `suggested_ad_name`, `warnings`;
    4) `POST creatives/update-landing` (`{"code": ...}`) + `lp_ver: ""` clearing;
    5) `POST creatives/relink-ad` (`{"ad_id": "120211234567890123", "code": "C0123"}`) + non-numeric `ad_id` guard;
    6) `GET pull` (`120s` timeout, >62d chunking, `ads_map[].code`, nested `range_board.{rows,total,profiles,untagged_visitors,paid_visitors,missing_param_ads}`, `behavior`, `orders_ledger[].{customer_hash,postcode_prefix,line_total_cents,is_test_hint}`).
    """
    app, _ = bridge_env
    tech = _login(app, "tech", "tech888")
    admin = _login(app, "admin", "peptides888")
    lm = _login(app, "LM", "buyer123")

    secret_hex = "9f8e7d6c5b4a39281706f5e4d3c2b1a09f8e7d6c5b4a39281706f5e4d3c2b1a0"
    hq_config_json = json.dumps(
        {
            "stores": [
                {
                    "store": "老毛",
                    "site": "korgavex.com",
                    "base_url": "https://www.korgavex.com/wp-json/peptide/v1/adbrain/",
                    "secret": secret_hex,
                }
            ]
        },
        ensure_ascii=False,
    )

    seen_calls: list[dict[str, Any]] = []
    issue_attempts = {"n": 0}
    simulate_wpjson_html_block = {"on": True}

    def _verbatim_wp_03413(method, url, content=None, headers=None, timeout=None, **kwargs):
        hdrs = dict(headers or {})
        raw_bytes = content or b""
        seen_calls.append(
            {
                "method": method,
                "url": url,
                "content": raw_bytes,
                "headers": hdrs,
                "timeout": timeout,
            }
        )
        req = httpx.Request(method, url)

        # Simulate §10 Nginx blocking `/wp-json/` with HTML 404 on the very first call -> client must fallback to `/?rest_route=`!
        if simulate_wpjson_html_block["on"] and "/wp-json/" in url:
            simulate_wpjson_html_block["on"] = False
            return httpx.Response(404, request=req, text="<html><body>404 Not Found</body></html>", headers={"Content-Type": "text/html"})

        # Verify exact §2 & §9 HMAC signature on the server side!
        assert hdrs["X-AdBrain-Site"] == "korgavex.com"
        assert 16 <= len(hdrs["X-AdBrain-Nonce"]) <= 64
        # Determine canonical route `/peptide/v1/adbrain/{path}` (without domain, `/wp-json`, or query!)
        if "rest_route=" in url:
            route_part = url.split("rest_route=", 1)[1].split("&", 1)[0]
        else:
            sub = url.split("/wp-json/peptide/v1/adbrain/", 1)[1].split("?", 1)[0]
            route_part = "/peptide/v1/adbrain/" + sub
        canonical = "\n".join(
            [
                method.upper(),
                route_part,
                hdrs["X-AdBrain-Time"],
                hdrs["X-AdBrain-Nonce"],
                hashlib.sha256(raw_bytes).hexdigest(),
            ]
        )
        expected_sig = hmac.new(secret_hex.encode(), canonical.encode(), hashlib.sha256).hexdigest()
        assert hdrs["X-AdBrain-Sign"] == expected_sig, f"Bad HMAC on {url}: route={route_part}"

        if route_part.endswith("/options"):
            return httpx.Response(
                200,
                request=req,
                json={
                    "ok": True,
                    "store_timezone": "America/New_York",
                    "home_url": "https://www.korgavex.com/",
                    "url_template": "utm_source={{site_source_name}}&utm_medium=paid&utm_campaign={{campaign.id}}&utm_term={{adset.id}}&utm_content={{ad.id}}&placement={{placement}}&ad_name={{ad.name}}",
                    "vocab": [
                        {"attr": "hook", "value": "lab", "label": "检测报告", "required": True},
                        {"attr": "fmt", "value": "image", "label": "单图", "required": True},
                        {"attr": "angle", "value": "trust", "label": "信任", "required": True},
                        {"attr": "lang", "value": "en", "label": "英文", "required": False},
                    ],
                    "landing_pages": [
                        {"url": "https://www.korgavex.com/", "label": "首页", "group": "home"},
                        {"url": "https://www.korgavex.com/shop/", "label": "商店列表", "group": "shop"},
                    ],
                },
            )

        if route_part.endswith("/creatives/issue"):
            issue_attempts["n"] += 1
            body_j = json.loads(raw_bytes.decode("utf-8"))
            assert 1 <= len(body_j["idempotency_key"]) <= 128
            if issue_attempts["n"] == 1:
                return httpx.Response(409, request=req, json={"ok": False, "code": "in_progress", "message": "Idempotency key in progress"})
            return httpx.Response(
                200,
                request=req,
                json={
                    "idempotent_replay": False,
                    "ok": True,
                    "code": "C0123",
                    "tracking_url": "https://www.korgavex.com/shop/?cr=C0123&utm_source={{site_source_name}}&lp_ver=v2",
                    "suggested_ad_name": "C0123_hook-lab_fmt-image_angle-trust_lang-en",
                    "landing_url": "https://www.korgavex.com/shop/",
                    "landing_label": "商店列表",
                    "lp_ver": "v2",
                    "attrs": {"hook": "lab", "fmt": "image", "angle": "trust", "lang": "en"},
                    "attr_notes": [{"attr": "hook", "given": "检测报告", "used": "lab", "how": "label"}],
                    "thumb_url": "https://www.korgavex.com/wp-content/uploads/c0123-150x150.jpg",
                    "warnings": ["want_code_taken"],
                },
            )

        if route_part.endswith("/creatives/update-landing"):
            body_j = json.loads(raw_bytes.decode("utf-8"))
            assert body_j.get("code") == "C0123", f"Expected 'code' in update-landing, got {body_j}"
            assert "cr_code" not in body_j
            lp_v = body_j.get("lp_ver", "v2")
            return httpx.Response(
                200,
                request=req,
                json={
                    "ok": True,
                    "code": "C0123",
                    "landing_url": body_j.get("landing_url") or "https://www.korgavex.com/",
                    "landing_label": "首页" if not body_j.get("landing_url") else "商店列表",
                    "lp_ver": lp_v,
                    "tracking_url": f"https://www.korgavex.com/shop/?cr=C0123{('&lp_ver=' + lp_v) if lp_v else ''}",
                },
            )

        if route_part.endswith("/creatives/relink-ad"):
            body_j = json.loads(raw_bytes.decode("utf-8"))
            assert body_j == {"ad_id": "120211234567890123", "code": "C0123"}
            return httpx.Response(200, request=req, json={"ok": True, "ad_id": "120211234567890123", "code": "C0123"})

        if route_part.endswith("/pull"):
            assert timeout is not None and float(timeout) >= 120.0
            return httpx.Response(
                200,
                request=req,
                json={
                    "ok": True,
                    "store_timezone": "America/New_York",
                    "from": "2026-11-01",
                    "to": "2026-11-21",
                    "mode": "last",
                    "partial": False,
                    "creatives_catalog": [
                        {
                            "code": "C0123",
                            "status": "active",
                            "attrs": {"hook": "lab", "fmt": "image", "angle": "trust", "lang": "en"},
                            "note": "Korgavex 主推图",
                            "thumb_url": "https://www.korgavex.com/wp-content/uploads/c0123-150x150.jpg",
                            "landing_url": "https://www.korgavex.com/shop/",
                            "lp_ver": "v2",
                            "created_at": "2026-11-01T12:00:00Z",
                        }
                    ],
                    "ads_map": [
                        {
                            "ad_id": "120211234567890123",
                            "code": "C0123",
                            "ad_name": "C0123_hook-lab",
                            "adset_id": "1202100001",
                            "campaign_id": "1202100002",
                            "first_seen_ms": 1795000000000,
                            "last_seen_ms": 1795300000000,
                        }
                    ],
                    "unregistered_ads": [
                        {"ad_id": "120299999999999999", "code": "UNREG", "ad_name": "Wild_Ad", "spend_cents": 1800, "link_clicks": 15}
                    ],
                    "range_board": {
                        "rows": [
                            {
                                "code": "C0123",
                                "visitors": 80,
                                "valid_visitors": 72,
                                "intent": {"high": 10, "mid": 22, "low": 40, "invalid": 8},
                                "add_to_cart": 14,
                                "checkout": 9,
                                "cashier": 7,
                                "orders": 3,
                                "sales_cents": 29397,
                                "spend_cents": 8500,
                                "impressions": 4200,
                                "link_clicks": 88,
                                "behavior": {"avg_dwell_s": 84.2, "avg_pv": 3.1, "scroll_75_share": 0.68},
                            },
                            {
                                "code": "UNREG",
                                "visitors": 12,
                                "valid_visitors": 10,
                                "intent": {"high": 0, "mid": 2, "low": 8, "invalid": 2},
                                "add_to_cart": 1,
                                "checkout": 0,
                                "cashier": 0,
                                "orders": 0,
                                "sales_cents": 0,
                                "spend_cents": 1800,
                                "impressions": 900,
                                "link_clicks": 15,
                                "behavior": {"avg_dwell_s": 19.0, "avg_pv": 1.2, "scroll_75_share": 0.15},
                            },
                        ],
                        "total": {
                            "code": "*",
                            "visitors": 92,
                            "valid_visitors": 82,
                            "intent": {"high": 10, "mid": 24, "low": 48, "invalid": 10},
                            "add_to_cart": 15,
                            "checkout": 9,
                            "cashier": 7,
                            "orders": 3,
                            "sales_cents": 29397,
                            "spend_cents": 10300,
                        },
                        "profiles": {
                            "C0123": {
                                "region": {"TX": 24, "FL": 18, "CA": 16},
                                "device": {"mobile": 52, "desktop": 20},
                                "source": {"fb": 50, "ig": 22},
                            },
                            "total": {"region": {"TX": 28, "FL": 20}},
                        },
                        "untagged_visitors": 18,
                        "paid_visitors": 120,
                        "missing_param_ads": [{"ad_id": "120288888888888888", "ad_name": "Missing_Param_Ad", "link_clicks": 25, "visitors": 0}],
                    },
                    "daily_rows": [
                        {
                            "day": "2026-11-21",
                            "code": "C0123",
                            "visitors": 40,
                            "valid_visitors": 36,
                            "intent": {"high": 5, "mid": 11, "low": 20, "invalid": 4},
                            "add_to_cart": 7,
                            "checkout": 5,
                            "cashier": 4,
                            "orders": 2,
                            "sales_cents": 19598,
                            "spend_cents": 4200,
                            "impressions": 2100,
                            "link_clicks": 44,
                        }
                    ],
                    "orders_ledger": [
                        {
                            "order_id": 11902,
                            "created_at_gmt": "2026-11-22T16:29:00Z",
                            "day_store_tz": "2026-11-22",
                            "status": "processing",
                            "currency": "USD",
                            "subtotal_cents": 9799,
                            "discount_cents": 0,
                            "shipping_cents": 0,
                            "total_cents": 9799,
                            "refunded_cents": 0,
                            "payment_method": "repay_card",
                            "country_code": "US",
                            "state_code": "TX",
                            "postcode_prefix": "750",
                            "customer_hash": "3f1c0a9b7e2d4c6a8b0e1f23",
                            "is_test_hint": False,
                            "attributed_cr_code": "C0123",
                            "attributed_ad_id": "120211234567890123",
                            "items": [{"sku": "RT40", "product_id": 123, "name": "RT40 Kit", "qty": 1, "line_total_cents": 9799}],
                        },
                        {
                            "order_id": 11903,
                            "created_at_gmt": "2026-11-22T18:00:00Z",
                            "day_store_tz": "2026-11-22",
                            "status": "completed",
                            "currency": "USD",
                            "subtotal_cents": 9799,
                            "discount_cents": 0,
                            "shipping_cents": 0,
                            "total_cents": 9799,
                            "refunded_cents": 0,
                            "payment_method": "repay_card",
                            "country_code": "US",
                            "state_code": "FL",
                            "postcode_prefix": "009",
                            "customer_hash": "3f1c0a9b7e2d4c6a8b0e1f23",
                            "is_test_hint": False,
                            "attributed_cr_code": "",
                            "attributed_ad_id": "120211234567890123",
                            "items": [{"sku": "", "product_id": 555, "name": "Unlabeled Vial", "qty": 1, "line_total_cents": 9799}],
                        },
                    ],
                    "orders_truncated": False,
                },
            )

        raise AssertionError(f"Unexpected route {route_part}")

    monkeypatch.setattr(httpx, "request", _verbatim_wp_03413)

    # 1) Import `stores` JSON via TECH endpoint (with auto_test=True -> triggers `/wp-json/` HTML 404 fallback to `/?rest_route=`!)
    imp = tech.post("/api/tech/bridge/import-stores-json", json={"raw_json": hq_config_json, "auto_create_missing": True, "auto_test": True})
    assert imp.status_code == 200, imp.text
    imp_j = imp.json()
    assert secret_hex not in imp.text
    assert imp_j["imported_count"] == 1
    new_sid = imp_j["items"][0]["site_id"]
    assert imp_j["items"][0]["site"] == "korgavex.com"
    assert imp_j["items"][0]["test_ok"] is True

    # Subsequent calls go straight to `/wp-json/peptide/v1/adbrain/...` cleanly (and buyer `LM` ("老毛") was auto-bound!)
    opts = lm.get(f"/api/store/{new_sid}/link-options")
    assert opts.status_code == 200, opts.text
    opts_j = opts.json()
    assert opts_j["hooks"] == ["检测报告"]
    assert opts_j["store_timezone"] == "America/New_York"
    assert any(lp["url"] == "https://www.korgavex.com/shop/" for lp in opts_j["landing_pages"])
    assert seen_calls[-1]["url"] == "https://www.korgavex.com/wp-json/peptide/v1/adbrain/options"

    # 2) Pre-audit + Confirm-link (`409 in_progress` retried automatically -> `C0123`)
    pre = admin.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": new_sid,
            "target_country": "US",
            "post_format": "LINK_CARD",
            "page_name_used": "Korgavex Supply",
            "l1_product_line": "冻干瓶组合套盒",
            "l1_offer_structure": "阶梯批发报价",
            "l1_target_tier": "诊所/实验室 B2B",
            "primary_text": "US warehouse lyophilized kits with >=99% HPLC COA verified. Transparent pricing online.",
            "headline_text": "Lyophilized Kits · >=99% HPLC COA",
            "description_text": "Tracked Delivery",
        },
        files={"file": ("korgavex_ad.png", _make_png(22), "image/png")},
    )
    assert pre.status_code == 200, pre.text
    draft_id = pre.json()["draft_cr_id"]

    iss = admin.post(
        "/api/creatives/confirm-link",
        json={
            "draft_cr_id": draft_id,
            "overrides": {
                "hook_tag": "检测报告",
                "selling_point_tag": "信任",
                "landing_url": "https://www.korgavex.com/shop/",
                "lp_ver": "v2",
                "want_code": "C0500",
            },
        },
    )
    assert iss.status_code == 200, iss.text
    iss_j = iss.json()
    assert issue_attempts["n"] == 2  # Retried 409 in_progress with fresh nonce!
    assert iss_j["store_cr_code"] == "C0123"
    assert iss_j["wp_suggested_ad_name"] == "C0123_hook-lab_fmt-image_angle-trust_lang-en"
    assert iss_j["warnings"] == ["want_code_taken"]

    # 3) Update landing (`{"code": "C0123", ...}` and `lp_ver: ""` clearing)
    upd = admin.patch(
        f"/api/creatives/{new_sid}/C0123/landing",
        json={"landing_url": "https://www.korgavex.com/shop/", "lp_ver": ""},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["lp_ver"] == ""

    # 4) Relink ad (`{"ad_id": "120211234567890123", "code": "C0123"}` + non-numeric local CSV row skipped remotely)
    rel = admin.post(
        f"/api/store/{new_sid}/reclaim-ads",
        json={
            "mappings": [
                {"ad_id": "120211234567890123", "cr_code": "C0123"},
                {"ad_id": "", "ad_name": "Local_CSV_Campaign_Only", "cr_code": "C0123"},
            ]
        },
    )
    assert rel.status_code == 200, rel.text
    assert rel.json()["remote_relinked"] == 1
    assert rel.json()["skipped_remote_non_numeric"] == ["Local_CSV_Campaign_Only"]

    # 5) Pull >62 days (e.g. days=70 -> auto-chunked into 2 windows <=62d, timeout >=120s)
    pull_r = tech.post(f"/api/tech/sites/{new_sid}/bridge-sync", json={"days": 70, "mode": "last"})
    assert pull_r.status_code == 200, pull_r.text
    pj = pull_r.json()
    assert pj["catalog_creatives_synced"] == 1
    assert pj["reclaimed_ads_synced"] == 1
    assert pj["missing_param_ads_count"] == 1
    assert pj["untagged_share_pct"] == 15.0  # 18 / 120 * 100
    assert pj["untagged_alert"] is True

    con = connect_db(app.state.settings.db_path)
    try:
        # Ensure `total` (`*`) NEVER created a fake creative row!
        bad_star = con.execute(
            "SELECT global_cr_id FROM creatives_vault WHERE site_id = ? AND (store_cr_code IN ('*', 'TOTAL', 'UNREG') OR global_cr_id LIKE '%*%')",
            (new_sid,),
        ).fetchall()
        assert bad_star == []

        cv_row = con.execute(
            "SELECT store_visitors_cnt, store_valid_visitors_cnt, store_cashier_cnt, store_orders_cnt, store_sales_usd, store_spend_usd, store_profiles_json FROM creatives_vault WHERE global_cr_id = ?",
            (f"{new_sid}_C0123",),
        ).fetchone()
        assert int(cv_row["store_visitors_cnt"]) == 80
        assert int(cv_row["store_valid_visitors_cnt"]) == 72
        assert int(cv_row["store_cashier_cnt"]) == 7
        assert int(cv_row["store_orders_cnt"]) == 3
        assert float(cv_row["store_sales_usd"]) == 293.97
        assert float(cv_row["store_spend_usd"]) == 85.0
        prof_j = json.loads(cv_row["store_profiles_json"])
        assert prof_j["avg_dwell_s"] == 84.2
        assert prof_j["avg_pv"] == 3.1
        assert prof_j["scroll_75_share"] == 0.68
        assert prof_j["region"]["TX"] == 24.0

        # Verify `orders_ledger` repeat-customer `customer_hash`, `postcode_prefix`, PR AVS detection, and `ad_id` attribution!
        o1 = con.execute("SELECT customer_hash, zip_code, gross_paid_usd, attributed_cr_id FROM unified_orders WHERE order_id = '11902'").fetchone()
        o2 = con.execute("SELECT customer_hash, country_code, avs_conflict_flag, attributed_cr_id, items_json FROM unified_orders WHERE order_id = '11903'").fetchone()
        assert o1["customer_hash"] == "3f1c0a9b7e2d4c6a8b0e1f23"
        assert o1["zip_code"] == "750"
        assert float(o1["gross_paid_usd"]) == 97.99
        assert o1["attributed_cr_id"] == f"{new_sid}_C0123"

        # Same customer repeat order stitched via `ads_map` (`120211234567890123 -> C0123`) + PR 3-digit prefix `009`!
        assert o2["customer_hash"] == "3f1c0a9b7e2d4c6a8b0e1f23"
        assert o2["country_code"] == "PR"
        assert int(o2["avs_conflict_flag"]) == 1
        assert o2["attributed_cr_id"] == f"{new_sid}_C0123"
        assert json.loads(o2["items_json"])[0]["sku"] == "PID_555"
    finally:
        con.close()


def test_6_pc_buyer_ads_1to1_direct_issue_and_links_vault(bridge_env, monkeypatch):
    """Verify 1:1 `pc-buyer-ads` workflow:
    - Image/video-cover upload with empty `primary_text` + `auto_issue=1` issues WP `Cxxxx` in 1 step;
    - Decodes `&amp;` in `landing_pages`, defaults to `/product-category/bestselling/`, sends `hook/fmt/angle/lang/note/from_ad_id`;
    - Hard-gate banned word still blocks auto-issuance (`issued_result` absent);
    - `/api/workbench` returns `creatives_vault` with synthesized `tracking_url` on catalog-synced creatives & `bridge_alerts.unregistered_ads` (pruned upon relink).
    """
    app, _ = bridge_env
    tech = _login(app, "tech", "tech888")
    mg = _login(app, "MG", "buyer123")

    secret = "f76d00d1878d2fe799fc23a68e0ba028a0c6e6b669a1459d3949c456861e7758"
    tech.post(
        "/api/tech/sites/s0010/bridge-config",
        json={
            "active_clean_domain": "dalhoben.com",
            "bridge_site_key": "dalhoben.com",
            "store_api_base_url": "https://www.dalhoben.com/wp-json/peptide/v1/adbrain/",
            "store_api_hmac_secret": secret,
        },
    )

    last_issue_body: dict[str, Any] = {}

    def _mock_dalhoben(method, url, content=None, **kwargs):
        req = httpx.Request(method, url)
        if url.endswith("/options"):
            return httpx.Response(
                200,
                request=req,
                json={
                    "ok": True,
                    "store_timezone": "Asia/Shanghai",
                    "home_url": "https://www.dalhoben.com/",
                    "vocab": [
                        {"attr": "hook", "value": "price", "label": "价格", "required": True},
                        {"attr": "fmt", "value": "vid", "label": "视频", "required": True},
                        {"attr": "fmt", "value": "img", "label": "单图", "required": True},
                        {"attr": "angle", "value": "trust", "label": "信任", "required": True},
                        {"attr": "lang", "value": "en", "label": "英文", "required": False},
                    ],
                    "landing_pages": [
                        {"url": "https://www.dalhoben.com/", "label": "首页", "group": ""},
                        {"url": "https://www.dalhoben.com/product-category/anti-aging-longevity/", "label": "Anti-Aging &amp; Longevity", "group": "专辑页"},
                        {"url": "https://www.dalhoben.com/product-category/bestselling/", "label": "Bestselling", "group": "专辑页"},
                    ],
                },
            )
        if url.endswith("/creatives/issue"):
            last_issue_body.update(json.loads((content or b"{}").decode("utf-8")))
            return httpx.Response(
                200,
                request=req,
                json={
                    "ok": True,
                    "code": "C0009",
                    "tracking_url": "https://www.dalhoben.com/product-category/bestselling/?cr=C0009&utm_source={{site_source_name}}",
                    "suggested_ad_name": "C0009_hook-price_fmt-vid_angle-trust_lang-en",
                    "landing_url": "https://www.dalhoben.com/product-category/bestselling/",
                    "landing_label": "专辑页：Bestselling",
                    "lp_ver": "",
                    "relinked": True,
                    "from_ad_id": last_issue_body.get("from_ad_id") or "",
                    "warnings": [],
                },
            )
        if "/pull" in url:
            return httpx.Response(
                200,
                request=req,
                json={
                    "ok": True,
                    "store_timezone": "Asia/Shanghai",
                    "creatives_catalog": [
                        {
                            "code": "C0002",
                            "attrs": {"hook": "price", "fmt": "img", "angle": "trust", "lang": "en"},
                            "landing_url": "https://www.dalhoben.com/product-category/bestselling/",
                            "lp_ver": "",
                            "thumb_url": "https://www.dalhoben.com/wp-content/uploads/c0002.png",
                            "note": "黑五主图",
                            "created_at": 1794581063,
                        }
                    ],
                    "unregistered_ads": [
                        {"ad_id": "120252510998640294", "code": "", "ad_name": "", "first_seen_ms": 1794689515258, "spend_cents": 0}
                    ],
                    "range_board": {"rows": [], "profiles": {}, "untagged_visitors": 0, "paid_visitors": 10, "missing_param_ads": []},
                },
            )
        raise AssertionError(f"Unexpected {url}")

    monkeypatch.setattr(httpx, "request", _mock_dalhoben)

    # Pull catalog + 1 unregistered ad
    mg.post("/api/store/s0010/pull-bridge", json={"days": 7})
    wb1 = mg.get("/api/workbench?site_id=s0010").json()
    assert wb1["store_link_options"]["default_landing_url"] == "https://www.dalhoben.com/product-category/bestselling/"
    assert any(lp["label"] == "Anti-Aging & Longevity" for lp in wb1["store_link_options"]["landing_pages"])
    c0002 = next(c for c in wb1["creatives_vault"] if c["store_cr_code"] == "C0002")
    assert c0002["hook_tag"] == "价格" and c0002["format_tag"] == "单图" and c0002["selling_point_tag"] == "信任"
    assert c0002["tracking_url"].startswith("https://www.dalhoben.com/product-category/bestselling/?cr=C0002&")
    s10_obj = next(s for s in wb1["sites"] if s["site_id"] == "s0010")
    assert len(s10_obj["bridge_alerts"]["unregistered_ads"]) == 1

    # 1-click direct issue with video cover + empty primary_text + `from_ad_id` backfill!
    r_one = mg.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0010",
            "media_type": "VIDEO",
            "primary_text": "",
            "hook_tag": "price",
            "format_tag": "vid",
            "selling_point_tag": "trust",
            "lang_tag": "en",
            "landing_url": "https://www.dalhoben.com/product-category/bestselling/",
            "store_remark": "视频封面直出",
            "from_ad_id": "120252510998640294",
            "auto_issue": "1",
        },
        files={"file": ("cover.png", _make_png(55), "image/png")},
    )
    assert r_one.status_code == 200, r_one.text
    rj = r_one.json()
    assert rj["issued_result"]["store_cr_code"] == "C0009"
    assert last_issue_body["attrs"] == {"hook": "price", "fmt": "vid", "angle": "trust", "lang": "en"}
    assert last_issue_body["landing_url"] == "https://www.dalhoben.com/product-category/bestselling/"
    assert last_issue_body["note"] == "视频封面直出"
    assert last_issue_body["from_ad_id"] == "120252510998640294"

    # Unregistered ad `120252510998640294` was pruned automatically after `relinked: True`!
    wb2 = mg.get("/api/workbench?site_id=s0010").json()
    s10_after = next(s for s in wb2["sites"] if s["site_id"] == "s0010")
    assert s10_after["bridge_alerts"]["unregistered_ads"] == []


def test_two_stage_configurable_brand_and_blue_v_exclusivity(bridge_env, monkeypatch):
    """Verify both Stage 1 (multi-store shared `VialCove` brand across distinct Meta domains)
    and Stage 2 (per-buyer configurable Blue-V brand with `enforce_exclusive_brand=1`).
    """
    from app.ai.llm_router import LLMRouter

    app, _ = bridge_env
    adm = _login(app, "admin", "peptides888")
    mg = _login(app, "MG", "buyer123")
    gh = _login(app, "GH", "buyer123")

    # Stage 1: Admin configures all sites to shared customer brand `VialCove` (`enforce_exclusive_brand=0`),
    # while Meta cloak domains differ (`dalhoben.com` vs `lumornea.com`).
    for sid, dom in [
        ("s0001", "vialcove-main.com"),
        ("s0006", "sarnovea.com"),
        ("s0007", "rovkazar.com"),
        ("s0008", "lumornea.com"),
        ("s0009", "korgavex.com"),
        ("s0010", "dalhoben.com"),
    ]:
        r_cfg = adm.post(
            "/api/admin/sites",
            json={
                "site_id": sid,
                "current_brand_name": "VialCove",
                "active_clean_domain": f"https://www.{dom}/",
                "enforce_exclusive_brand": 0,
            },
        )
        assert r_cfg.status_code == 200, r_cfg.text

    wb_shared = mg.get("/api/workbench?site_id=s0010").json()
    s10_shared = next(s for s in wb_shared["sites"] if s["site_id"] == "s0010")
    assert s10_shared["current_brand_name"] == "VialCove"
    assert s10_shared["active_clean_domain"] == "dalhoben.com"
    assert s10_shared["enforce_exclusive_brand"] == 0

    # Even if Vision LLM tries to compare creative Logo against domain `Dalhoben`, pre-audit suppresses it!
    monkeypatch.setattr(LLMRouter, "public_status", lambda self, is_admin=False: {"active": True, "provider": "mock"})
    monkeypatch.setattr(
        LLMRouter,
        "generate_json",
        lambda self, prompt, image_bytes=None, reasoning_effort="low", **_kwargs: {
            "hard_gate_violations": [
                {
                    "code": "BRAND_MISMATCH",
                    "match": "VialCove PEPTIDES",
                    "reason": "图片大桶上的品牌Logo写的是 VialCove PEPTIDES，但当前站点域名是 Dalhoben (dalhoben.com)",
                }
            ],
            "detected_features": ["FORMAT_LINK_CARD"],
            "visual_motif": "KIT_10VIAL",
        },
    )

    r_pass_shared = mg.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0010",
            "primary_text": "VialCove 10-Vial Lyophilized Kit · >=99% HPLC COA · Shop Direct",
            "headline_text": "VialCove Lab Supply",
        },
        files={"file": ("vialcove_kit.png", _make_png(71), "image/png")},
    )
    assert r_pass_shared.status_code == 200, r_pass_shared.text
    assert r_pass_shared.json()["verdict"] != "HARD_GATE_BLOCK"
    assert r_pass_shared.json()["hard_gate_violations"] == []

    # Stage 2: Admin switches `s0010` (MG) to dedicated Blue-V brand `AuraPept` (`enforce_exclusive_brand=1`),
    # while `s0008` (GH) stays on `VialCove`.
    r_bluev = adm.post(
        "/api/admin/sites",
        json={
            "site_id": "s0010",
            "current_brand_name": "AuraPept",
            "active_clean_domain": "dalhoben.com",
            "enforce_exclusive_brand": 1,
        },
    )
    assert r_bluev.status_code == 200

    # Also test when `DEPRECATED_BRAND_WORD` lexicon rule is toggled OFF (just like live co-brand transition DB):
    con = connect_db(app.state.settings.db_path)
    try:
        con.execute("UPDATE compliance_and_brand_lexicon SET is_active = 0 WHERE entry_type = 'DEPRECATED_BRAND_WORD'")
        con.commit()
    finally:
        con.close()

    # Reset mock LLM to return no vision errors so we test deterministic lexicon/brand governance cleanly
    monkeypatch.setattr(
        LLMRouter,
        "generate_json",
        lambda self, prompt, image_bytes=None, reasoning_effort="low", **_kwargs: {"hard_gate_violations": []},
    )

    # 2a) `s0010` uploading `AuraPept` creative on `dalhoben.com` -> PASSES!
    r_aura_ok = mg.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0010",
            "primary_text": "AuraPept 10-Vial Lyophilized Kit · >=99% HPLC COA · Shop Direct",
            "headline_text": "AuraPept Official",
        },
        files={"file": ("aurapept_ok.png", _make_png(72), "image/png")},
    )
    assert r_aura_ok.status_code == 200
    assert r_aura_ok.json()["verdict"] != "HARD_GATE_BLOCK"

    # 2b) `s0010` accidentally uploading leftover `VialCove` creative -> HARD BLOCKED (`BRAND_MISMATCH`)!
    r_leftover_vc = mg.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0010",
            "primary_text": "VialCove 10-Vial Kit · >=99% HPLC COA",
            "headline_text": "VialCove Supply",
        },
        files={"file": ("leftover_vc.png", _make_png(73), "image/png")},
    )
    assert r_leftover_vc.status_code == 200
    vc_viols = r_leftover_vc.json()["hard_gate_violations"]
    assert r_leftover_vc.json()["verdict"] == "HARD_GATE_BLOCK"
    assert len(vc_viols) == 1 and vc_viols[0]["code"] == "BRAND_MISMATCH"

    # 2c) `s0008` (GH, still on `VialCove`) accidentally using MG's `AuraPept` creative -> HARD BLOCKED (`CROSS_SITE_BRAND_LEAK`)!
    r_cross_leak = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "primary_text": "AuraPept 10-Vial Kit · >=99% HPLC COA",
            "headline_text": "Direct Lab Supply",
        },
        files={"file": ("cross_aura.png", _make_png(74), "image/png")},
    )
    assert r_cross_leak.status_code == 200
    leak_viols = r_cross_leak.json()["hard_gate_violations"]
    assert r_cross_leak.json()["verdict"] == "HARD_GATE_BLOCK"
    assert any(v["code"] == "CROSS_SITE_BRAND_LEAK" and v["match"].lower() == "aurapept" for v in leak_viols)


def test_7_wp_creatives_delete_bridge_all_outcomes_and_pending_deploy_fallback(bridge_env, monkeypatch):
    """DoD #7 (2026-11-25 §5 `POST /peptide/v1/adbrain/creatives/delete`):
    Verify:
      1) Exact HMAC-SHA256 signing & raw-body parity for `/peptide/v1/adbrain/creatives/delete`.
      2) Live `result=deleted` & `already_deleted` void local code and clear hashes/tracking_url.
      3) Live `result=archived` (`reason=has_data` / `used_by_ads`) & `already_archived` preserve all local data
         and only set `links_vault_archived=True`.
      4) Live `if_in_use=fail` returning `409 creative_in_use` MUST NOT retry (exactly 1 HTTP attempt) and returns 409.
      5) Pre-deployment `404 rest_no_route` gracefully falls back to lossless local archive for `if_in_use=archive`,
         and returns 501 `route_not_deployed` for `if_in_use=fail`.
      6) `GET pull` `creatives_catalog[].status == 'archived'` syncs `links_vault_archived=True` losslessly.
      7) Cross-buyer RBAC (`MG` cannot delete `GH`'s `s0008` creative -> 403).
    """
    from app.integrations.store_link_api import ROUTE_DELETE

    app, _ = bridge_env
    tech = _login(app, "tech", "tech888")
    gh = _login(app, "GH", "buyer123")
    mg = _login(app, "MG", "buyer123")

    secret = "del_hmac_secret_20261125_abcdef1234567890"
    cfg_r = tech.post(
        "/api/tech/sites/s0008/bridge-config",
        json={
            "store_api_base_url": "https://vialcove.example.com/wp-json/peptide/v1/adbrain/",
            "store_api_hmac_secret": secret,
        },
    )
    assert cfg_r.status_code == 200, cfg_r.text

    # Seed 4 creatives via `pull` (including 1 already `status: archived` from store!)
    con = connect_db(app.state.settings.db_path)
    try:
        from app.config.dynamic_registry import DynamicRegistry
        from app.ingestors.store_sync import ingest_store_bridge_payload

        ingest_store_bridge_payload(
            DynamicRegistry(con),
            "s0008",
            {
                "from": "2026-11-25",
                "to": "2026-11-25",
                "mode": "last",
                "creatives_catalog": [
                    {"code": "C0901", "status": "active", "landing_url": "https://www.vialcove.com/"},
                    {"code": "C0902", "status": "active", "landing_url": "https://www.vialcove.com/"},
                    {"code": "C0903", "status": "active", "landing_url": "https://www.vialcove.com/"},
                    {"code": "C0904", "status": "archived", "landing_url": "https://www.vialcove.com/"},
                ],
                "range_board": {
                    "rows": [
                        {"code": "C0902", "visitors": 42, "valid_visitors": 30, "orders": 2, "sales_cents": 24000, "spend_cents": 5000},
                        {"code": "C0904", "visitors": 15, "valid_visitors": 11, "orders": 1, "sales_cents": 12000, "spend_cents": 2000},
                    ]
                },
            },
        )
    finally:
        con.close()

    calls: list[dict] = []

    def _mock_delete_wp(method, url, content=None, headers=None, timeout=None, **kwargs):
        raw_body = content or b""
        hdrs = dict(headers or {})
        calls.append({"method": method, "url": url, "content": raw_body, "headers": hdrs})
        req = httpx.Request(method, url)
        if url.endswith("/options") or "route=/peptide/v1/adbrain/options" in url:
            return httpx.Response(200, request=req, json={"ok": True, "home_url": "https://www.vialcove.com/", "vocab": [], "landing_pages": []})

        # Verify exact HMAC-SHA256 signature on every `creatives/delete` call
        recomputed = build_adbrain_bridge_headers(
            hdrs["X-AdBrain-Site"],
            secret,
            method,
            ROUTE_DELETE,
            raw_body,
            timestamp=hdrs["X-AdBrain-Time"],
            nonce=hdrs["X-AdBrain-Nonce"],
        )
        assert hdrs["X-AdBrain-Sign"] == recomputed["X-AdBrain-Sign"]
        payload = json.loads(raw_body.decode("utf-8"))
        code = payload["code"]
        if_in_use = payload.get("if_in_use", "archive")

        if code == "C0901":
            return httpx.Response(200, request=req, json={"ok": True, "code": "C0901", "result": "deleted", "reason": ""})
        if code == "C0902" and if_in_use == "fail":
            return httpx.Response(
                409,
                request=req,
                json={"ok": False, "code": "creative_in_use", "message": "This creative already has visitors or spend.", "reason": "has_data"},
            )
        if code == "C0902" and if_in_use == "archive":
            return httpx.Response(200, request=req, json={"ok": True, "code": "C0902", "result": "archived", "reason": "has_data"})
        if code == "C0903":
            return httpx.Response(404, request=req, json={"code": "rest_no_route", "message": "No route was found matching the URL and request method."})
        return httpx.Response(404, request=req, json={"ok": False, "code": "creative_not_found", "message": "Creative not found."})

    monkeypatch.setattr(httpx, "request", _mock_delete_wp)

    # Verify `status: archived` from pull synced `links_vault_archived=True` while preserving visitors & orders
    wb0 = gh.get("/api/workbench").json()
    c904 = next(c for c in wb0["creatives_vault"] if c["store_cr_code"] == "C0904")
    assert c904["links_vault_archived"] is True
    assert c904["store_visitors_cnt"] == 15 and c904["store_orders_cnt"] == 1

    # Cross-buyer RBAC: MG cannot delete GH's s0008 link
    assert mg.post("/api/creatives/s0008/C0901/delete", json={"if_in_use": "archive"}).status_code == 403
    assert mg.delete("/api/creatives/s0008/C0901").status_code == 403

    # 1) Unused creative C0901 -> live `result=deleted` -> permanently removed from active workbench & hashes cleared
    r_del = gh.post("/api/creatives/s0008/C0901/delete", json={"if_in_use": "archive"})
    assert r_del.status_code == 200, r_del.text
    j_del = r_del.json()
    assert j_del["ok"] is True and j_del["result"] == "deleted" and j_del["remote_supported"] is True
    wb1 = gh.get("/api/workbench").json()
    assert all(c["store_cr_code"] != "C0901" for c in wb1["creatives_vault"])

    # 2) In-use creative C0902 with `if_in_use=fail` -> 409 `creative_in_use` with ZERO retries!
    calls_before_409 = len([c for c in calls if "creatives/delete" in c["url"]])
    r_409 = gh.delete("/api/creatives/s0008/C0902?if_in_use=fail")
    assert r_409.status_code == 409, r_409.text
    calls_after_409 = len([c for c in calls if "creatives/delete" in c["url"]])
    assert calls_after_409 - calls_before_409 == 1, "409 creative_in_use MUST NEVER be retried!"
    assert r_409.json()["detail"]["code"] == "creative_in_use"
    assert r_409.json()["detail"]["reason"] == "has_data"

    # 3) In-use creative C0902 with default `if_in_use=archive` -> live `result=archived`, data 100% preserved
    r_arc = gh.delete("/api/creatives/s0008/C0902")
    assert r_arc.status_code == 200, r_arc.text
    assert r_arc.json()["result"] == "archived" and r_arc.json()["reason"] == "has_data"
    wb2 = gh.get("/api/workbench").json()
    c902 = next(c for c in wb2["creatives_vault"] if c["store_cr_code"] == "C0902")
    assert c902["links_vault_archived"] is True
    assert c902["lifecycle_state"] == "TESTING_ABO"
    assert c902["store_visitors_cnt"] == 42 and c902["store_orders_cnt"] == 2

    # 4) Pre-deployment `404 rest_no_route` on C0903:
    #    - `if_in_use=fail` -> 501 `route_not_deployed`
    r_501 = gh.post("/api/creatives/s0008/C0903/delete", json={"if_in_use": "fail"})
    assert r_501.status_code == 501, r_501.text

    # Seed local associations for C0903 (reclaimed map, winner slot, visitor, order, snapshot) to prove full local purge!
    with connect_db(app.state.settings.db_path) as con:
        con.execute(
            "INSERT OR REPLACE INTO store_reclaimed_ads_map (site_id, meta_ad_id, meta_ad_name, reclaimed_cr_code, global_cr_id, synced_at_gmt) "
            "VALUES ('s0008', 'ad_c0903_test', 'C0903_Test', 'C0903', 's0008_C0903', '2026-11-26T00:00:00Z')"
        )
        con.execute(
            "INSERT OR REPLACE INTO site_winner_staging_slots (site_id, global_cr_id, slot_status, staged_at_gmt) "
            "VALUES ('s0008', 's0008_C0903', 'WAITING_3_PACK', '2026-11-26T00:00:00Z')"
        )
        con.execute(
            "INSERT OR REPLACE INTO visitor_profiles_14d (visit_id, site_id, store_cr_code, global_cr_id, country_code, visited_at_gmt) "
            "VALUES ('vis_c0903_test', 's0008', 'C0903', 's0008_C0903', 'US', '2026-11-26T00:00:00Z')"
        )
        con.commit()

    #    - `if_in_use=archive` -> live-first attempted, then degrades cleanly to purging ALL local associations!
    r_fb = gh.post("/api/creatives/s0008/C0903/delete", json={"if_in_use": "archive"})
    assert r_fb.status_code == 200, r_fb.text
    fb_j = r_fb.json()
    assert fb_j["ok"] is True and fb_j["remote_supported"] is False and fb_j["result"] == "local_purged_degraded"
    assert fb_j["purged_associations"]["reclaimed_ads"] == 1
    assert fb_j["purged_associations"]["winner_slots"] == 1
    assert fb_j["purged_associations"]["visitors_detached"] == 1

    # C0903 is completely gone from workbench (both active and archived lists!)
    wb3 = gh.get("/api/workbench").json()
    assert all(c["store_cr_code"] != "C0903" for c in wb3["creatives_vault"])

    # Verify DB associations are fully cleared & tombstone prevents resurrection on subsequent WP bridge sync!
    with connect_db(app.state.settings.db_path) as con:
        assert con.execute("SELECT COUNT(*) FROM store_reclaimed_ads_map WHERE global_cr_id = 's0008_C0903'").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM site_winner_staging_slots WHERE global_cr_id = 's0008_C0903'").fetchone()[0] == 0
        assert con.execute("SELECT global_cr_id FROM visitor_profiles_14d WHERE visit_id = 'vis_c0903_test'").fetchone()[0] is None
        cv3 = con.execute("SELECT lifecycle_state, file_path, image_phash FROM creatives_vault WHERE global_cr_id = 's0008_C0903'").fetchone()
        assert cv3["lifecycle_state"] == "LEGACY_ARCHIVED" and cv3["file_path"] == "deleted_by_user" and cv3["image_phash"] is None

    # Re-sync from live WP store (which still advertises C0903 in creatives_catalog, ads_map & range_board): MUST NOT resurrect!
    with connect_db(app.state.settings.db_path) as con:
        from app.config.dynamic_registry import DynamicRegistry
        from app.ingestors.store_sync import ingest_store_bridge_payload, reconcile_all_attributions

        ingest_store_bridge_payload(
            DynamicRegistry(con),
            "s0008",
            {
                "from": "2026-11-26",
                "to": "2026-11-26",
                "mode": "last",
                "creatives_catalog": [
                    {"code": "C0903", "status": "active", "landing_url": "https://www.vialcove.com/"},
                ],
                "ads_map": [
                    {"ad_id": "ad_c0903_resync", "ad_name": "C0903_Resync", "code": "C0903"},
                ],
                "range_board": {
                    "rows": [
                        {"code": "C0903", "visitors": 5, "valid_visitors": 4, "orders": 0, "sales_cents": 0, "spend_cents": 0},
                    ]
                },
            },
        )
        reconcile_all_attributions(con, site_id="s0008")
        assert con.execute("SELECT COUNT(*) FROM store_reclaimed_ads_map WHERE global_cr_id = 's0008_C0903'").fetchone()[0] == 0
        cv4 = con.execute("SELECT lifecycle_state, file_path, store_visitors_cnt FROM creatives_vault WHERE global_cr_id = 's0008_C0903'").fetchone()
        assert cv4["lifecycle_state"] == "LEGACY_ARCHIVED" and cv4["file_path"] == "deleted_by_user" and int(cv4["store_visitors_cnt"] or 0) == 0

    wb4 = gh.get("/api/workbench").json()
    assert all(c["store_cr_code"] != "C0903" for c in wb4["creatives_vault"])


def test_8_reupload_same_image_after_degraded_delete_with_new_country_reactivates(bridge_env, monkeypatch):
    """Deleting a wrong-country link via degraded local purge and re-uploading the SAME image for another country:
    1) Sends a distinct `idempotency_key` (including target_country + reissue counter), so WP can issue a new code;
    2) Even if WP still replays the previous code (`C0909`), `confirm_and_issue_store_link` reactivates it
       (`lifecycle_state='TESTING_ABO'`, `links_vault_archived=0`) so it immediately appears in workbench!
    """
    app, _ = bridge_env
    tech = _login(app, "tech", "tech888")
    gh = _login(app, "GH", "buyer123")
    assert tech.post(
        "/api/tech/sites/s0008/bridge-config",
        json={
            "store_api_base_url": "https://vialcove.example.com/wp-json/peptide/v1/adbrain/",
            "store_api_hmac_secret": "reissue_test_secret_20261126",
        },
    ).status_code == 200

    issue_keys: list[str] = []

    def _mock_wp_issue_and_404_delete(method, url, content=None, headers=None, timeout=None, **kwargs):
        req = httpx.Request(method, url)
        if url.endswith("/options") or "route=/peptide/v1/adbrain/options" in url:
            return httpx.Response(200, request=req, json={"ok": True, "home_url": "https://www.vialcove.com/", "vocab": [], "landing_pages": []})
        if "creatives/delete" in url:
            return httpx.Response(404, request=req, json={"code": "rest_no_route", "message": "Not deployed"})
        if "creatives/issue" in url:
            body = json.loads((content or b"{}").decode("utf-8"))
            issue_keys.append(str(body.get("idempotency_key") or ""))
            # Simulate WP returning the SAME code C0909 on replay to test tombstone reactivation too!
            return httpx.Response(
                200,
                request=req,
                json={
                    "ok": True,
                    "code": "C0909",
                    "tracking_url": "https://www.vialcove.com/product-category/bestselling/?cr=C0909",
                    "landing_url": "https://www.vialcove.com/product-category/bestselling/",
                },
            )
        return httpx.Response(404, request=req, json={"code": "rest_no_route"})

    monkeypatch.setattr(httpx, "request", _mock_wp_issue_and_404_delete)

    from io import BytesIO
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (64, 64), (40, 120, 200)).save(buf, format="PNG")
    img_bytes = buf.getvalue()

    # Step 1: Upload as US -> confirm-link -> issued C0909
    r1 = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "media_type": "STATIC_IMAGE",
            "hook_tag": "lab",
            "selling_point_tag": "purity",
            "landing_type": "CATEGORY",
            "landing_value": "bestselling",
        },
        files={"file": ("same_creative.png", img_bytes, "image/png")},
    )
    assert r1.status_code == 200, r1.text
    c1 = gh.post("/api/creatives/confirm-link", json={"draft_cr_id": r1.json()["draft_cr_id"], "force_issue": True})
    assert c1.status_code == 200, c1.text
    assert c1.json()["store_cr_code"] == "C0909"

    # Step 2: Degraded delete C0909 (WP 404 -> local purge tombstone)
    rd = gh.post("/api/creatives/s0008/C0909/delete", json={"if_in_use": "archive"})
    assert rd.status_code == 200 and rd.json()["result"] == "local_purged_degraded"
    assert all(c["store_cr_code"] != "C0909" for c in gh.get("/api/workbench").json()["creatives_vault"])

    # Step 3: Re-upload the EXACT SAME image for PR!
    r2 = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "PR",
            "media_type": "STATIC_IMAGE",
            "hook_tag": "lab",
            "selling_point_tag": "purity",
            "landing_type": "CATEGORY",
            "landing_value": "bestselling",
        },
        files={"file": ("same_creative.png", img_bytes, "image/png")},
    )
    assert r2.status_code == 200, r2.text
    c2 = gh.post("/api/creatives/confirm-link", json={"draft_cr_id": r2.json()["draft_cr_id"], "force_issue": True})
    assert c2.status_code == 200, c2.text
    assert len(issue_keys) == 2
    assert issue_keys[0] != issue_keys[1], "Re-upload for new country MUST send a distinct idempotency_key!"
    assert "_pr_" in issue_keys[1]

    # Even when WP replayed C0909, it MUST be reactivated and visible as PR in workbench!
    wb = gh.get("/api/workbench").json()
    c909 = next((c for c in wb["creatives_vault"] if c["store_cr_code"] == "C0909"), None)
    assert c909 is not None, "Reactivated link MUST be visible in workbench!"
    assert c909["target_country"] == "PR"
    assert c909["links_vault_archived"] is False
    assert c909["lifecycle_state"] == "TESTING_ABO"









def test_9_live_delete_local_ledger_guard_protects_spend_and_orders(bridge_env, monkeypatch):
    """When a creative has real local Meta CSV spend or non-test orders in Ad Brain, live `creatives/delete`
    MUST NEVER let WP hard-delete it (0 remote delete calls):
      - `if_in_use=fail` -> 409 `creative_in_use` (`reason=has_local_ledger_data`);
      - `if_in_use=archive` -> 200 `LOCAL_LEDGER_GUARD` lossless local archive preserving hashes/file/spend!
    """
    app, _ = bridge_env
    tech = _login(app, "tech", "tech888")
    gh = _login(app, "GH", "buyer123")
    assert tech.post(
        "/api/tech/sites/s0008/bridge-config",
        json={
            "store_api_base_url": "https://vialcove.example.com/wp-json/peptide/v1/adbrain/",
            "store_api_hmac_secret": "guard_test_secret_20261127",
        },
    ).status_code == 200

    con = connect_db(app.state.settings.db_path)
    try:
        con.execute(
            """
            INSERT OR REPLACE INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country,
                media_type, file_path, file_md5, image_phash,
                primary_text, hook_tag, format_tag, selling_point_tag, lang_tag,
                landing_type, landing_value, lifecycle_state, links_vault_archived, created_at
            ) VALUES (
                's0008_C0950', 's0008', 'u_gh', 'C0950', 'US',
                'STATIC_IMAGE', 'uploads/c0950.png', 'md5_c0950_guard_test', 'abcdef0123456789',
                'Research purity COA verified', 'LAB_COA', 'SINGLE_IMG', 'PURITY', 'EN',
                'PRODUCT_SLUG', 'rt40', 'TESTING_ABO', 0, '2026-11-26T00:00:00Z'
            )
            """
        )
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, updated_at
            ) VALUES ('ACC_s0008_GUARD', 's0008', 'MANUAL', 'GuardAcc', 0.05, 'UTC-8', 'ACTIVE', '2026-11-26T00:00:00Z')
            """
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                spend_usd, impressions, link_clicks, fb_purchases, fb_purchase_value_usd
            ) VALUES (
                'b_guard_1', 'DAILY_CANONICAL', 'ACC_s0008_GUARD', 's0008', 'u_gh', 's0008_C0950',
                'UTC-8', '2026-11-26', '2026-11-26T01:00:00Z', '2026-11-26', '2026-11-26',
                'Camp', 'Camp', 'ad_g1', 'GH_US_ABO_C0950', 'US', 48.50, 1200, 22, 1, 180.0
            )
            """
        )
        con.commit()
    finally:
        con.close()

    remote_delete_calls: list[str] = []

    def _mock_wp(method, url, **kwargs):
        req = httpx.Request(method, url)
        if "creatives/delete" in url:
            remote_delete_calls.append(url)
            return httpx.Response(200, request=req, json={"ok": True, "code": "C0950", "result": "deleted"})
        return httpx.Response(200, request=req, json={"ok": True})

    monkeypatch.setattr(httpx, "request", _mock_wp)

    # 1) Strict fail -> 409 creative_in_use, 0 remote WP delete calls
    r_fail = gh.delete("/api/creatives/s0008/C0950?if_in_use=fail")
    assert r_fail.status_code == 409, r_fail.text
    assert r_fail.json()["detail"]["code"] == "creative_in_use"
    assert r_fail.json()["detail"]["reason"] == "has_local_ledger_data"
    assert len(remote_delete_calls) == 0

    # 2) Default archive -> lossless LOCAL_LEDGER_GUARD archive, 0 remote WP delete calls, file & hash preserved
    r_arc = gh.delete("/api/creatives/s0008/C0950")
    assert r_arc.status_code == 200, r_arc.text
    j = r_arc.json()
    assert j["mode"] == "LOCAL_LEDGER_GUARD"
    assert j["result"] == "archived"
    assert j["reason"] == "has_local_ledger_data"
    assert len(remote_delete_calls) == 0

    with connect_db(app.state.settings.db_path) as con:
        cv = con.execute(
            "SELECT lifecycle_state, links_vault_archived, file_path, image_phash FROM creatives_vault WHERE global_cr_id = 's0008_C0950'"
        ).fetchone()
        assert cv["lifecycle_state"] == "TESTING_ABO"
        assert int(cv["links_vault_archived"]) == 1
        assert cv["file_path"] == "uploads/c0950.png"
        assert cv["image_phash"] == "abcdef0123456789"


def test_14_bridge_03417_utc8_8step_funnel_full_status_orders_and_test_order_preserve(bridge_env, monkeypatch):
    """Verify peptide-core 0.34.17 upgrade:
    - `pull_adbrain_bridge` requests `tz=UTC-8` on the wire.
    - 8-step funnel + `events` + `daily_totals` + `store_total` + `dashboard_funnel` persist cleanly.
    - Stale pre-migration Asia/Shanghai future-day key in `store_daily_truth_json` is pruned on UTC-8 sync.
    - Full-status `orders_ledger` stores `payment_status_norm`/`failure_reason`/`payment_attempts`/`day_applied_tz`
      while strictly preserving existing local `is_internal_test = 1`.
    - Buyer Cockpit Step 3 & 14-dim `IC`/`ATC` cards surface live bridge checkout/mid-funnel & failure reasons.
    """
    from datetime import date, timedelta
    from app.utils.tz_clock import today_pt_str

    app, _ = bridge_env
    tech = _login(app, "tech", "tech888")
    gh = _login(app, "GH", "buyer123")
    today_pt = today_pt_str()
    tomorrow_pt = (date.fromisoformat(today_pt) + timedelta(days=1)).isoformat()

    cfg = tech.post(
        "/api/tech/sites/s0008/bridge-config",
        json={"store_api_base_url": "https://vialcove.example.com", "store_api_hmac_secret": "sec_03417"},
    )
    assert cfg.status_code == 200, cfg.text

    # Seed pre-existing creative with stale Asia/Shanghai tomorrow key + pre-marked test order `99102`
    with connect_db(app.state.settings.db_path) as con:
        con.execute("UPDATE sites SET store_timezone = 'Asia/Shanghai' WHERE site_id = 's0008'")
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country,
                media_type, file_path, file_md5, primary_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, post_format, landing_type, landing_value,
                lifecycle_state, store_daily_truth_json, created_at
            ) VALUES (
                's0008_C0960', 's0008', 'u_gh', 'C0960', 'US',
                'STATIC_IMAGE', 'uploads/c0960.png', 'md5_c0960', 'COA verified RT40', 'LAB_COA', 'SINGLE_IMG',
                'PURITY', 'EN', 'LINK_CARD', 'PRODUCT', 'rt40',
                'TESTING_ABO', ?, ?
            )
            """,
            (
                json.dumps({tomorrow_pt: {"visitors": 99, "checkout": 9}}),
                f"{today_pt}T08:00:00Z",
            ),
        )
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, user_id_at_time, customer_hash, country_code,
                is_internal_test, payment_status, items_json, subtotal_usd, discount_usd,
                shipping_paid_usd, gross_paid_usd, snapshot_fx_rate, cogs_100box_usd,
                shipping_cost_usd, settlement_date_pt, created_at_gmt
            ) VALUES (
                '99102', 'STORE_1ST', 's0008', 'u_gh', 'hash_test_order', 'US',
                1, 'UNPAID_CHECKOUT', '[]', 140.0, 0.0, 0.0, 140.0, 7.2, 20.0, 15.0, ?, ?
            )
            """,
            (today_pt, f"{today_pt}T18:00:00Z"),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, updated_at
            ) VALUES ('ACC_s0008_03417', 's0008', 'MANUAL', 'Acc', 0.05, 'UTC-8', 'ACTIVE', ?)
            """,
            (f"{today_pt}T08:00:00Z",),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases
            ) VALUES (
                'b_03417', 'DAILY_CANONICAL', 'ACC_s0008_03417', 's0008', 'u_gh', 's0008_C0960',
                'UTC-8', ?, ?, ?, ?, 'Camp_03417', 'Camp_03417', 'ad_03417', 'GH_US_ABO_C0960', 'US',
                28.5, 900, 35, 30, 8, 0, 0
            )
            """,
            (today_pt, f"{today_pt}T19:00:00Z", today_pt, today_pt),
        )
        con.commit()

    captured_urls: list[str] = []

    def _mock_pull(method, url, **kwargs):
        captured_urls.append(url)
        req = httpx.Request(method, url)
        return httpx.Response(
            200,
            request=req,
            json={
                "ok": True,
                "version": "0.34.17",
                "store_timezone": "Asia/Shanghai",
                "applied_timezone": "UTC-08:00",
                "from": today_pt,
                "to": today_pt,
                "mode": "last",
                "range_board": {
                    "rows": [
                        {
                            "code": "C0960",
                            "visitors": 30,
                            "valid_visitors": 28,
                            "intent": {"high": 6, "mid": 10, "low": 12, "invalid": 2},
                            "view_content": 18,
                            "add_to_cart": 11,
                            "checkout": 6,
                            "add_address": 3,
                            "add_shipping": 2,
                            "add_payment_info": 2,
                            "cashier": 1,
                            "orders": 0,
                            "events": {"view_content": 25, "add_to_cart": 19, "checkout": 10, "add_address": 4, "add_shipping": 2, "add_payment_info": 2, "cashier": 1, "orders": 0},
                        }
                    ],
                    "total": {
                        "code": "*",
                        "visitors": 30,
                        "valid_visitors": 28,
                        "view_content": 18,
                        "add_to_cart": 11,
                        "checkout": 6,
                        "add_address": 3,
                        "add_shipping": 2,
                        "add_payment_info": 2,
                        "cashier": 1,
                        "orders": 0,
                        "events": {"add_to_cart": 19, "checkout": 10},
                    },
                    "unattributed": {"code": "UNATTRIBUTED", "visitors": 5, "valid_visitors": 5, "checkout": 2, "returning_from_ad": 1},
                    "store_total": {"code": "ALL", "visitors": 35, "valid_visitors": 33, "view_content": 20, "add_to_cart": 13, "checkout": 8, "add_address": 4, "add_shipping": 3, "add_payment_info": 2, "cashier": 1, "orders": 0},
                    "dashboard_funnel": {"visitors": 36, "view_content": 21, "add_to_cart": 13, "checkout": 8, "add_address": 4, "add_shipping": 3, "add_payment_info": 2, "paid": 0},
                },
                "daily_rows": [
                    {
                        "day": today_pt,
                        "code": "C0960",
                        "visitors": 30,
                        "valid_visitors": 28,
                        "view_content": 18,
                        "add_to_cart": 11,
                        "checkout": 6,
                        "add_address": 3,
                        "add_shipping": 2,
                        "add_payment_info": 2,
                        "cashier": 1,
                        "orders": 0,
                        "events": {"add_to_cart": 19, "checkout": 10},
                    }
                ],
                "daily_totals": [
                    {
                        "day": today_pt,
                        "total": {
                            "visitors": 30,
                            "valid_visitors": 28,
                            "view_content": 18,
                            "add_to_cart": 11,
                            "checkout": 6,
                            "add_address": 3,
                            "add_shipping": 2,
                            "add_payment_info": 2,
                            "cashier": 1,
                            "orders": 0,
                            "events": {"add_to_cart": 19, "checkout": 10},
                        },
                        "unattributed": {"visitors": 5, "checkout": 2},
                        "store_total": {"visitors": 35, "checkout": 8, "add_to_cart": 13},
                    }
                ],
                "orders_ledger": [
                    {
                        "order_id": 99101,
                        "created_at_gmt": f"{today_pt}T18:30:00Z",
                        "day_store_tz": tomorrow_pt,
                        "day_applied_tz": today_pt,
                        "status": "failed",
                        "payment_status_norm": "FAILED",
                        "failure_reason": "gateway_reported_failure",
                        "gateway_error_code": None,
                        "payment_attempts": 2,
                        "last_attempt_state": "failed",
                        "subtotal_cents": 19800,
                        "total_cents": 19800,
                        "country_code": "US",
                        "customer_hash": "hash_fail_99101",
                        "is_test_hint": False,
                        "attributed_cr_code": "C0960",
                        "items": [{"sku": "RT40", "qty": 1, "line_total_cents": 19800}],
                    },
                    {
                        "order_id": 99102,
                        "created_at_gmt": f"{today_pt}T18:00:00Z",
                        "day_store_tz": tomorrow_pt,
                        "day_applied_tz": today_pt,
                        "status": "cancelled",
                        "payment_status_norm": "CANCELLED",
                        "failure_reason": None,
                        "payment_attempts": 0,
                        "last_attempt_state": None,
                        "subtotal_cents": 14000,
                        "total_cents": 14000,
                        "country_code": "US",
                        "customer_hash": "hash_test_order",
                        "is_test_hint": False,
                        "attributed_cr_code": "C0960",
                        "items": [{"sku": "RT40", "qty": 1, "line_total_cents": 14000}],
                    },
                ],
            },
        )

    monkeypatch.setattr(httpx, "request", _mock_pull)
    res = gh.post("/api/store/s0008/pull-bridge", json={"date_from": today_pt, "date_to": today_pt})
    assert res.status_code == 200, res.text
    rj = res.json()
    assert rj["applied_timezone"] == "UTC-08:00"
    assert any("tz=UTC-8" in u for u in captured_urls), captured_urls

    with connect_db(app.state.settings.db_path) as con:
        cv = con.execute(
            "SELECT store_view_content_cnt, store_add_address_cnt, store_add_shipping_cnt, store_add_payment_info_cnt, store_checkout_cnt, store_events_json, store_daily_truth_json FROM creatives_vault WHERE global_cr_id = 's0008_C0960'"
        ).fetchone()
        assert int(cv["store_view_content_cnt"]) == 18
        assert int(cv["store_add_address_cnt"]) == 3
        assert int(cv["store_add_shipping_cnt"]) == 2
        assert int(cv["store_add_payment_info_cnt"]) == 2
        assert int(cv["store_checkout_cnt"]) == 6
        assert json.loads(cv["store_events_json"])["checkout"] == 10
        dmap = json.loads(cv["store_daily_truth_json"])
        assert dmap["_meta_tz"] == "UTC-08:00"
        assert today_pt in dmap
        assert tomorrow_pt not in dmap, "Stale Asia/Shanghai tomorrow key must be pruned after UTC-8 sync!"

        o_fail = con.execute(
            "SELECT payment_status, payment_status_norm, failure_reason, payment_attempts, last_attempt_state, day_applied_tz, attributed_cr_id, is_internal_test FROM unified_orders WHERE order_id = '99101'"
        ).fetchone()
        assert o_fail["payment_status"] == "UNPAID_CHECKOUT"
        assert o_fail["payment_status_norm"] == "FAILED"
        assert o_fail["failure_reason"] == "gateway_reported_failure"
        assert int(o_fail["payment_attempts"]) == 2
        assert o_fail["day_applied_tz"] == today_pt
        assert o_fail["attributed_cr_id"] == "s0008_C0960"
        assert int(o_fail["is_internal_test"]) == 0

        o_test = con.execute("SELECT is_internal_test, payment_status_norm FROM unified_orders WHERE order_id = '99102'").fetchone()
        assert int(o_test["is_internal_test"]) == 1, "Pre-marked local test order flag MUST be preserved!"
        assert o_test["payment_status_norm"] == "CANCELLED"

    # Verify Buyer Cockpit surfaces bridge checkout, mid-funnel detail, failure summary & 14d IC subtext
    cp = gh.get("/api/me/cockpit?range=today_pt").json()
    f3 = cp["four_step_funnel"][2]
    f4 = cp["four_step_funnel"][3]
    assert f3["count"] == 6
    assert "填地址 3 → 选物流 2 → 选支付 2 → 收银台 1" in f3["detail_cn"]
    assert "通道拒付/报错 1" in f4["detail_cn"]
    ic_card = next(m for m in cp["period_board"]["metrics_14d"] if m["key"] == "checkouts_initiated")
    assert "独立站进结账：6 人（10 次）" in ic_card["sub_text"]


def test_15_48h_lock_blocks_premature_promote_and_aligns_cumulative_spend(bridge_env):
    """Regression test for the <48h premature CHAMPION_PROMOTE bug (s0010_C0004 scenario):
    - At 29h elapsed, cumulative spend $45.47 ($33.59 + $11.88), store_checkout=2, 0 paid orders, 0 WA leads:
      MUST stay `PROTECTED_48H`, and `active_campaign_actions` MUST display cumulative `spend_usd = 45.47`
      alongside `ad_row_spend_usd = 11.88` and `hours_elapsed ~ 29`.
    - At 75h elapsed with 2 checkouts, 0 paid orders, 0 WA leads: MUST land in `SETTLING_72H`, NOT `CHAMPION_PROMOTE`.
    - Once 1 profitable paid order lands: MUST promote to `CHAMPION_PROMOTE`.
    """
    from datetime import date, datetime, timedelta, timezone
    from app.utils.tz_clock import today_pt_str

    app, _ = bridge_env
    gh = _login(app, "GH", "buyer123")
    today_pt = today_pt_str()
    yday_pt = (date.fromisoformat(today_pt) - timedelta(days=1)).isoformat()
    created_29h_ago = (datetime.now(timezone.utc) - timedelta(hours=29)).strftime("%Y-%m-%dT%H:%M:%SZ")

    with connect_db(app.state.settings.db_path) as con:
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country,
                media_type, file_path, file_md5, primary_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, post_format, landing_type, landing_value,
                lifecycle_state, store_visitors_cnt, store_valid_visitors_cnt,
                store_checkout_cnt, store_cashier_cnt, store_orders_cnt, created_at
            ) VALUES (
                's0008_C0970', 's0008', 'u_gh', 'C0970', 'US',
                'STATIC_IMAGE', 'uploads/c0970.png', 'md5_c0970', 'COA verified RT40', 'LAB_COA', 'SINGLE_IMG',
                'PURITY', 'EN', 'LINK_CARD', 'PRODUCT', 'rt40',
                'TESTING_ABO', 22, 20, 2, 0, 0, ?
            )
            """,
            (created_29h_ago,),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, updated_at
            ) VALUES ('ACC_s0008_48H', 's0008', 'MANUAL', 'Acc48h', 0.05, 'UTC-8', 'ACTIVE', ?)
            """,
            (created_29h_ago,),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases
            ) VALUES
            ('b_48h_1', 'DAILY_CANONICAL', 'ACC_s0008_48H', 's0008', 'u_gh', 's0008_C0970',
             'UTC-8', ?, ?, ?, ?, 'Camp_48h', 'Camp_48h', 'ad_48h_1', 'GH_US_ABO_C0970_A', 'US',
             33.59, 900, 25, 22, 5, 0, 0),
            ('b_48h_2', 'DAILY_CANONICAL', 'ACC_s0008_48H', 's0008', 'u_gh', 's0008_C0970',
             'UTC-8', ?, ?, ?, ?, 'Camp_48h', 'Camp_48h', 'ad_48h_2', 'GH_US_ABO_C0970_B', 'US',
             11.88, 400, 12, 10, 2, 0, 0)
            """,
            (yday_pt, f"{yday_pt}T20:00:00Z", yday_pt, yday_pt, today_pt, f"{today_pt}T19:00:00Z", today_pt, today_pt),
        )
        con.commit()

    # 1) At 29h elapsed -> strictly PROTECTED_48H with aligned cumulative spend
    cp1 = gh.get("/api/me/cockpit?range=7d_pt").json()
    act1 = next(a for a in cp1["active_campaign_actions"] if a["ad_id"] == "ad_48h_2")
    assert act1["verdict_code"] == "PROTECTED_48H", act1
    assert abs(float(act1["spend_usd"]) - 45.47) < 0.02
    assert abs(float(act1["ad_row_spend_usd"]) - 11.88) < 0.02
    assert 28.0 <= float(act1["hours_elapsed"]) <= 30.0

    # 2) Shift created_at to 75h ago, still 0 paid & 0 WA -> SETTLING_72H (NOT CHAMPION_PROMOTE!)
    created_75h_ago = (datetime.now(timezone.utc) - timedelta(hours=75)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with connect_db(app.state.settings.db_path) as con:
        con.execute("UPDATE creatives_vault SET created_at = ? WHERE global_cr_id = 's0008_C0970'", (created_75h_ago,))
        con.commit()

    war2 = gh.get("/api/horse-race/war-room").json()
    card2 = next(x for x in war2["tab1_personal_horse_race"] if x["global_cr_id"] == "s0008_C0970")
    assert card2["verdict_code"] == "SETTLING_72H", card2
    assert "待出单验证" in card2["verdict_badge_cn"]

    # 3) Add 1 profitable paid order -> CHAMPION_PROMOTE (even if back at 29h!)
    with connect_db(app.state.settings.db_path) as con:
        con.execute("UPDATE creatives_vault SET created_at = ? WHERE global_cr_id = 's0008_C0970'", (created_29h_ago,))
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, user_id_at_time, attributed_cr_id, attribution_method,
                customer_hash, country_code, is_internal_test, payment_status, items_json,
                subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd, snapshot_fx_rate,
                cogs_100box_usd, shipping_cost_usd, acct_net_profit_usd, cash_net_profit_usd,
                settlement_date_pt, created_at_gmt
            ) VALUES (
                'ORD_48H_PAID_1', 'STORE_1ST', 's0008', 'u_gh', 's0008_C0970', 'EXACT_PROBE',
                'hash_paid_48h', 'US', 0, 'PAID', '[{"sku":"RT40","qty":1,"price":240}]',
                240.0, 0.0, 0.0, 240.0, 7.2, 40.0, 15.0, 140.0, 130.0, ?, ?
            )
            """,
            (today_pt, f"{today_pt}T19:30:00Z"),
        )
        con.commit()

    war3 = gh.get("/api/horse-race/war-room").json()
    card3 = next(x for x in war3["tab1_personal_horse_race"] if x["global_cr_id"] == "s0008_C0970")
    assert card3["verdict_code"] == "CHAMPION_PROMOTE", card3


def test_16_daily_store_truth_no_cross_day_bleed(bridge_env):
    """Regression test: when `store_daily_truth_json` has per-day buckets (e.g. only 2026-11-25),
    querying a different day (2026-11-27) MUST return 0 visitors (NOT fall back to 7d aggregate
    `store_visitors_cnt` and falsely trigger `AWAITING_CSV_SPEND`)."""
    from app.engines.evidence_builder import build_cited_visitors
    from app.engines.horse_race_engine import _extract_store_bridge_truth_for_creative

    app, _ = bridge_env
    gh = _login(app, "GH", "buyer123")
    daily_json = json.dumps(
        {
            "_meta_tz": "UTC-08:00",
            "2026-11-25": {
                "visitors": 5,
                "valid_visitors": 4,
                "add_to_cart": 1,
                "checkout": 0,
                "cashier": 0,
                "orders": 0,
            },
        }
    )

    with connect_db(app.state.settings.db_path) as con:
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country,
                media_type, file_path, file_md5, primary_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, post_format, landing_type, landing_value,
                lifecycle_state, store_visitors_cnt, store_valid_visitors_cnt,
                store_add_to_cart_cnt, store_checkout_cnt, store_cashier_cnt, store_orders_cnt,
                store_daily_truth_json, created_at
            ) VALUES (
                's0008_C0980', 's0008', 'u_gh', 'C0980', 'US',
                'STATIC_IMAGE', 'uploads/c0980.png', 'md5_c0980', 'Lab verified', 'LAB_COA', 'SINGLE_IMG',
                'PURITY', 'EN', 'LINK_CARD', 'PRODUCT', 'rt40',
                'TESTING_ABO', 5, 4, 1, 0, 0, 0, ?, '2026-11-25T11:00:00Z'
            )
            """,
            (daily_json,),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, updated_at
            ) VALUES ('ACC_s0008_BLEED', 's0008', 'MANUAL', 'AccBleed', 0.05, 'UTC-8', 'ACTIVE', '2026-11-27T08:00:00Z')
            """
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases
            ) VALUES (
                'b_bleed_27', 'DAILY_CANONICAL', 'ACC_s0008_BLEED', 's0008', 'u_gh', 's0008_C0980',
                'UTC-8', '2026-11-27', '2026-11-27T08:52:00Z', '2026-11-27', '2026-11-27',
                'Camp_Bleed', 'Camp_Bleed', 'ad_bleed_1', 'GH_US_ABO_C0980', 'US',
                0.0, 0, 0, 0, 0, 0, 0
            )
            """
        )
        con.commit()

        cv_row = dict(con.execute("SELECT * FROM creatives_vault WHERE global_cr_id = 's0008_C0980'").fetchone())
        st_27 = _extract_store_bridge_truth_for_creative(cv_row, start_date_pt="2026-11-27", end_date_pt="2026-11-27")
        assert st_27["visitors"] == 0 and st_27["valid_visitors"] == 0 and st_27["add_to_cart"] == 0
        st_25 = _extract_store_bridge_truth_for_creative(cv_row, start_date_pt="2026-11-25", end_date_pt="2026-11-25")
        assert st_25["visitors"] == 5 and st_25["valid_visitors"] == 4 and st_25["add_to_cart"] == 1
        st_all = _extract_store_bridge_truth_for_creative(cv_row)
        assert st_all["visitors"] == 5 and st_all["valid_visitors"] == 4

        ev_27 = build_cited_visitors(con, global_cr_ids=["s0008_C0980"], start_date_pt="2026-11-27", end_date_pt="2026-11-27")
        assert ev_27["store_funnel"]["visitors"] == 0 and ev_27["store_funnel"]["valid_visitors"] == 0
        ev_25 = build_cited_visitors(con, global_cr_ids=["s0008_C0980"], start_date_pt="2026-11-25", end_date_pt="2026-11-25")
        assert ev_25["store_funnel"]["visitors"] == 5 and ev_25["store_funnel"]["valid_visitors"] == 4

    # Full API check on /api/horse-race/board for 2026-11-27: must NOT bleed 11-25 visitors or say AWAITING_CSV_SPEND
    board_27 = gh.get("/api/horse-race/board?start_date=2026-11-27&end_date=2026-11-27").json()
    card_27 = next(x for x in board_27["war_room"]["tab1_personal_horse_race"] if x["global_cr_id"] == "s0008_C0980")
    assert card_27["store_visitors"] == 0 and card_27["store_valid_visitors"] == 0
    assert card_27["verdict_code"] == "PENDING_LAUNCH", card_27


def test_17_settled_t_minus_1_alignment_and_intraday_no_false_alarm(bridge_env):
    """Option A closure test:
    - Default windows (`7d_pt`, admin `overview-charts`, default `/api/horse-race/board`) strictly end on
      `yesterday_pt` (`T-1`), keeping ad spend numerator and store traffic denominator on identical settled days.
    - Explicit intraday `today_pt` with real-time store visitors and `$0` CSV spend yields `INTRADAY_PENDING_CSV`
      (calm intraday state, NOT orange `AWAITING_CSV_SPEND`), while settled `yesterday_pt` with visitors and `$0`
      spend still triggers `AWAITING_CSV_SPEND`.
    """
    from app.utils.tz_clock import pt_settled_date_range, today_pt_str, yesterday_pt_str

    app, _ = bridge_env
    gh = _login(app, "GH", "buyer123")
    admin = _login(app, "admin", "peptides888")
    today_pt = today_pt_str()
    yday_pt = yesterday_pt_str()
    s7_settled, e7_settled = pt_settled_date_range(7)
    assert e7_settled == yday_pt

    daily_today_only = json.dumps(
        {
            "_meta_tz": "UTC-08:00",
            today_pt: {"visitors": 9, "valid_visitors": 7, "add_to_cart": 2, "checkout": 1, "cashier": 0, "orders": 0},
        }
    )
    daily_yday_only = json.dumps(
        {
            "_meta_tz": "UTC-08:00",
            yday_pt: {"visitors": 6, "valid_visitors": 5, "add_to_cart": 1, "checkout": 1, "cashier": 0, "orders": 0},
        }
    )

    with connect_db(app.state.settings.db_path) as con:
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country,
                media_type, file_path, file_md5, primary_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, post_format, landing_type, landing_value,
                lifecycle_state, store_visitors_cnt, store_valid_visitors_cnt,
                store_add_to_cart_cnt, store_checkout_cnt, store_cashier_cnt, store_orders_cnt,
                store_daily_truth_json, created_at
            ) VALUES
            ('s0008_C0991', 's0008', 'u_gh', 'C0991', 'US',
             'STATIC_IMAGE', 'uploads/c0991.png', 'md5_c0991', 'Intraday test', 'LAB_COA', 'SINGLE_IMG',
             'PURITY', 'EN', 'LINK_CARD', 'PRODUCT', 'rt40',
             'TESTING_ABO', 9, 7, 2, 1, 0, 0, ?, ?),
            ('s0008_C0992', 's0008', 'u_gh', 'C0992', 'US',
             'STATIC_IMAGE', 'uploads/c0992.png', 'md5_c0992', 'Settled missing CSV', 'LAB_COA', 'SINGLE_IMG',
             'PURITY', 'EN', 'LINK_CARD', 'PRODUCT', 'rt40',
             'TESTING_ABO', 6, 5, 1, 1, 0, 0, ?, ?)
            """,
            (daily_today_only, f"{today_pt}T12:00:00Z", daily_yday_only, f"{yday_pt}T12:00:00Z"),
        )
        con.commit()

    # 1. Default `/api/horse-race/board` (no dates) -> T-7 ~ T-1 settled window
    b_def = gh.get("/api/horse-race/board").json()
    assert b_def["start_date_pt"] == s7_settled and b_def["end_date_pt"] == yday_pt
    c_today_in_def = next(x for x in b_def["war_room"]["tab1_personal_horse_race"] if x["global_cr_id"] == "s0008_C0991")
    c_yday_in_def = next(x for x in b_def["war_room"]["tab1_personal_horse_race"] if x["global_cr_id"] == "s0008_C0992")
    assert c_today_in_def["store_visitors"] == 0 and c_today_in_def["verdict_code"] == "PENDING_LAUNCH"
    assert c_yday_in_def["store_visitors"] == 6 and c_yday_in_def["verdict_code"] == "AWAITING_CSV_SPEND"

    # 2. Explicit intraday `today_pt` -> calm INTRADAY_PENDING_CSV (NOT AWAITING_CSV_SPEND!)
    b_today = gh.get(f"/api/horse-race/board?start_date={today_pt}&end_date={today_pt}").json()
    c_today = next(x for x in b_today["war_room"]["tab1_personal_horse_race"] if x["global_cr_id"] == "s0008_C0991")
    assert c_today["store_valid_visitors"] == 7
    assert c_today["verdict_code"] == "INTRADAY_PENDING_CSV", c_today

    # 3. Buyer Cockpit default `7d_pt` & Admin Overview default `14d` both end on `yesterday_pt` (T-1)
    cp7 = gh.get("/api/me/cockpit?range=7d_pt").json()
    assert cp7["period_board"]["end_date_pt"] == yday_pt
    assert cp7["period_board"]["start_date_pt"] == s7_settled
    ov14 = admin.get("/api/admin/overview-charts?days=14").json()
    assert ov14["window_pt"].endswith(f"~ {yday_pt}"), ov14["window_pt"]
    assert ov14["admin_14d_board"]["end_date_pt"] == yday_pt
    assert ov14["chart1_daily_trend"][-1]["date_pt"] == yday_pt


def test_18_single_truth_no_rollup_truncation_or_verdict_conflict(bridge_env):
    """Regression test for the 3-way contradiction closure:
    1) Unbounded `war-room` MUST sum all days in `store_daily_truth_json` even if scalar `store_checkout_cnt`
       was from a narrower 2-day incremental sync (prevents false `FALSIFIED_STOP` on `s0006_C0005` / `s0010_C0005`).
    2) `build_post_upload_joint_diagnosis` MUST reuse authoritative `horse_race_engine` verdicts (`verdict_code`,
       `next_action_cn`) and align single-day visitors strictly to the uploaded date window.
    3) Paid order at >=48h with `realized_cpa > breakeven_cpa` MUST land in `COST_OVER_CAP_TRIM`, NOT `CHAMPION_PROMOTE`.
    """
    from datetime import date, datetime, timedelta, timezone
    from app.engines.upload_diagnoser import build_post_upload_joint_diagnosis
    from app.utils.tz_clock import today_pt_str

    app, _ = bridge_env
    gh = _login(app, "GH", "buyer123")
    today_pt = today_pt_str()
    d_m1 = (date.fromisoformat(today_pt) - timedelta(days=1)).isoformat()
    d_m3 = (date.fromisoformat(today_pt) - timedelta(days=3)).isoformat()
    created_70h = (datetime.now(timezone.utc) - timedelta(hours=70)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Creative A (`C0995`): 3 days total 6 checkouts (`d_m3`: 5, `d_m1`: 1), scalar column truncated to 1 -> must NOT STOP!
    daily_c995 = json.dumps(
        {
            "_meta_tz": "UTC-08:00",
            d_m3: {"visitors": 40, "valid_visitors": 30, "add_to_cart": 7, "checkout": 5, "cashier": 0, "orders": 0},
            d_m1: {"visitors": 20, "valid_visitors": 15, "add_to_cart": 2, "checkout": 1, "cashier": 1, "orders": 0},
        }
    )
    # Creative B (`C0996`): 70h, cumulative $130.00 spend, 1 paid order ($130 > breakeven $117) -> COST_OVER_CAP_TRIM (NOT promote!)
    daily_c996 = json.dumps(
        {
            "_meta_tz": "UTC-08:00",
            d_m1: {"visitors": 20, "valid_visitors": 18, "add_to_cart": 6, "checkout": 4, "cashier": 1, "orders": 1, "sales_usd": 127.99},
        }
    )

    with connect_db(app.state.settings.db_path) as con:
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country,
                media_type, file_path, file_md5, primary_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, post_format, landing_type, landing_value,
                lifecycle_state, store_visitors_cnt, store_valid_visitors_cnt,
                store_add_to_cart_cnt, store_checkout_cnt, store_cashier_cnt, store_orders_cnt,
                store_daily_truth_json, created_at
            ) VALUES
            ('s0008_C0995', 's0008', 'u_gh', 'C0995', 'US',
             'STATIC_IMAGE', 'uploads/c0995.png', 'md5_c0995', 'COA kit', 'LAB_COA', 'SINGLE_IMG',
             'PURITY', 'EN', 'LINK_CARD', 'PRODUCT', 'rt40',
             'TESTING_ABO', 20, 15, 2, 1, 1, 0, ?, ?),
            ('s0008_C0996', 's0008', 'u_gh', 'C0996', 'US',
             'STATIC_IMAGE', 'uploads/c0996.png', 'md5_c0996', 'Over cap kit', 'LAB_COA', 'SINGLE_IMG',
             'PURITY', 'EN', 'LINK_CARD', 'PRODUCT', 'rt40',
             'TESTING_ABO', 20, 18, 6, 4, 1, 1, ?, ?)
            """,
            (daily_c995, created_70h, daily_c996, created_70h),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, updated_at
            ) VALUES ('ACC_s0008_ST18', 's0008', 'MANUAL', 'AccST18', 0.05, 'UTC-8', 'ACTIVE', ?)
            """,
            (created_70h,),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases
            ) VALUES
            ('b_st18_1', 'DAILY_CANONICAL', 'ACC_s0008_ST18', 's0008', 'u_gh', 's0008_C0995',
             'UTC-8', ?, ?, ?, ?, 'Camp_ST18', 'Camp_ST18', 'ad_st18_995', 'GH_US_ABO_C0995', 'US',
             28.55, 1000, 30, 28, 7, 5, 0),
            ('b_st18_2', 'DAILY_CANONICAL', 'ACC_s0008_ST18', 's0008', 'u_gh', 's0008_C0995',
             'UTC-8', ?, ?, ?, ?, 'Camp_ST18', 'Camp_ST18', 'ad_st18_995', 'GH_US_ABO_C0995', 'US',
             43.01, 1200, 32, 20, 2, 1, 0),
            ('b_st18_3', 'DAILY_CANONICAL', 'ACC_s0008_ST18', 's0008', 'u_gh', 's0008_C0996',
             'UTC-8', ?, ?, ?, ?, 'Camp_ST18', 'Camp_ST18', 'ad_st18_996', 'GH_US_ABO_C0996', 'US',
             130.00, 2400, 60, 50, 6, 4, 1)
            """,
            (
                d_m3, f"{d_m3}T20:00:00Z", d_m3, d_m3,
                d_m1, f"{d_m1}T20:00:00Z", d_m1, d_m1,
                d_m1, f"{d_m1}T20:00:00Z", d_m1, d_m1,
            ),
        )
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, user_id_at_time, attributed_cr_id, attribution_method,
                customer_hash, country_code, is_internal_test, payment_status, items_json,
                subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd, snapshot_fx_rate,
                cogs_100box_usd, shipping_cost_usd, acct_net_profit_usd, cash_net_profit_usd,
                settlement_date_pt, created_at_gmt
            ) VALUES (
                'ORD_ST18_OVERCAP', 'STORE_1ST', 's0008', 'u_gh', 's0008_C0996', 'EXACT_PROBE',
                'hash_st18_oc', 'US', 0, 'PAID', '[{"sku":"RT40","qty":1,"price":127.99}]',
                127.99, 0.0, 0.0, 127.99, 7.2, 40.0, 15.0, 65.0, 60.0, ?, ?
            )
            """,
            (d_m1, f"{d_m1}T19:00:00Z"),
        )
        con.commit()

        diag_d1 = build_post_upload_joint_diagnosis(con, site_id="s0008", settlement_dates_pt=[d_m1], viewer_role="BUYER")

    war = gh.get("/api/horse-race/war-room").json()
    c995_w = next(x for x in war["tab1_personal_horse_race"] if x["global_cr_id"] == "s0008_C0995")
    c996_w = next(x for x in war["tab1_personal_horse_race"] if x["global_cr_id"] == "s0008_C0996")

    # 1. C0995 must sum all 6 checkouts across d_m3 + d_m1 (NOT truncated to 1!) -> SETTLING_72H
    assert c995_w["store_checkout"] == 6, c995_w
    assert c995_w["verdict_code"] == "SETTLING_72H", c995_w

    # 2. C0996 has CPA $130 > breakeven -> COST_OVER_CAP_TRIM (NOT CHAMPION_PROMOTE!)
    assert c996_w["verdict_code"] == "COST_OVER_CAP_TRIM", c996_w
    assert c996_w["can_promote"] is False

    # 3. Upload diagnosis MUST match war-room authoritative verdict 1:1 AND keep single-day visitors (15, NOT 45!)
    d995 = next(x for x in diag_d1["ad_diagnostics"] if x["global_cr_id"] == "s0008_C0995")
    d996 = next(x for x in diag_d1["ad_diagnostics"] if x["global_cr_id"] == "s0008_C0996")
    assert d995["verdict_code"] == c995_w["verdict_code"]
    assert d995["next_action_cn"] == c995_w["action_guide_cn"]
    assert d995["clean_visits"] == 15, d995
    assert d996["verdict_code"] == "COST_OVER_CAP_TRIM"
    assert d996["next_action_cn"] == c996_w["action_guide_cn"]


def test_19_pr_cpqi_scaling_and_review_hub_single_truth(bridge_env):
    """Regression test:
    1) PR creative uses country-scaled `cpqi_target_usd = min($35, b_cpa * 0.30)`: spending $81.86 with 3 checkouts
       ($27.29 > ~$17 PR target) at 72h & 0 paid MUST trigger `FALSIFIED_STOP`.
    2) `<48h` creative with 1 paid order slightly above PR breakeven stays `PROTECTED_48H` and MUST say `已实付 1 单`,
       NEVER `暂未出单`.
    3) `review_hub._collect_review_context` MUST cap `click_to_visit_pct <= 100.0` (when lpv > clicks), MUST read
       storefront bridge `store_checkout_cum` (NOT report 0 when CSV pixel missed checkout), and MUST surface the
       authoritative `hr_verdict_code` and `hours_elapsed`.
    """
    from datetime import date, datetime, timedelta, timezone
    from app.ai.review_hub import _assemble_mounted_context, _render_clean_chinese_executive_brief
    from app.config.dynamic_registry import DynamicRegistry
    from app.utils.tz_clock import today_pt_str

    app, _ = bridge_env
    gh = _login(app, "GH", "buyer123")
    today_pt = today_pt_str()
    yday_pt = (date.fromisoformat(today_pt) - timedelta(days=1)).isoformat()
    created_72h = (datetime.now(timezone.utc) - timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ")
    created_44h = (datetime.now(timezone.utc) - timedelta(hours=44)).strftime("%Y-%m-%dT%H:%M:%SZ")

    d_pr_stop = json.dumps({"_meta_tz": "UTC-08:00", yday_pt: {"visitors": 41, "valid_visitors": 38, "add_to_cart": 15, "checkout": 3, "cashier": 0, "orders": 0}})
    d_pr_paid44 = json.dumps({"_meta_tz": "UTC-08:00", yday_pt: {"visitors": 30, "valid_visitors": 22, "add_to_cart": 8, "checkout": 4, "cashier": 2, "orders": 1, "sales_usd": 220.13}})

    with connect_db(app.state.settings.db_path) as con:
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country,
                media_type, file_path, file_md5, primary_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, post_format, landing_type, landing_value,
                lifecycle_state, store_visitors_cnt, store_valid_visitors_cnt,
                store_add_to_cart_cnt, store_checkout_cnt, store_cashier_cnt, store_orders_cnt,
                store_daily_truth_json, created_at
            ) VALUES
            ('s0008_C0997', 's0008', 'u_gh', 'C0997', 'PR',
             'STATIC_IMAGE', 'uploads/c0997.png', 'md5_c0997', 'PR test stop', 'LAB_COA', 'SINGLE_IMG',
             'PURITY', 'ES', 'LINK_CARD', 'PRODUCT', 'rt40',
             'TESTING_ABO', 41, 38, 15, 3, 0, 0, ?, ?),
            ('s0008_C0998', 's0008', 'u_gh', 'C0998', 'PR',
             'STATIC_IMAGE', 'uploads/c0998.png', 'md5_c0998', 'PR 44h paid', 'LAB_COA', 'SINGLE_IMG',
             'PURITY', 'ES', 'LINK_CARD', 'PRODUCT', 'rt40',
             'TESTING_ABO', 30, 22, 8, 4, 2, 1, ?, ?)
            """,
            (d_pr_stop, created_72h, d_pr_paid44, created_44h),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, updated_at
            ) VALUES ('ACC_s0008_ST19', 's0008', 'MANUAL', 'AccST19', 0.05, 'UTC-8', 'ACTIVE', ?)
            """,
            (created_72h,),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases
            ) VALUES
            ('b_st19_1', 'DAILY_CANONICAL', 'ACC_s0008_ST19', 's0008', 'u_gh', 's0008_C0997',
             'UTC-8', ?, ?, ?, ?, 'Camp_PR', 'Camp_PR', 'ad_st19_997', 'GH_PR_ABO_C0997', 'PR',
             81.86, 3000, 16, 17, 44, 0, 0),
            ('b_st19_2', 'DAILY_CANONICAL', 'ACC_s0008_ST19', 's0008', 'u_gh', 's0008_C0998',
             'UTC-8', ?, ?, ?, ?, 'Camp_PR', 'Camp_PR', 'ad_st19_998', 'GH_PR_ABO_C0998', 'PR',
             95.00, 2000, 30, 25, 10, 2, 1)
            """,
            (
                yday_pt, f"{yday_pt}T20:00:00Z", yday_pt, yday_pt,
                yday_pt, f"{yday_pt}T20:00:00Z", yday_pt, yday_pt,
            ),
        )
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, user_id_at_time, attributed_cr_id, attribution_method,
                customer_hash, country_code, is_internal_test, payment_status, items_json,
                subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd, snapshot_fx_rate,
                cogs_100box_usd, shipping_cost_usd, acct_net_profit_usd, cash_net_profit_usd,
                settlement_date_pt, created_at_gmt
            ) VALUES (
                'ORD_ST19_PR44', 'STORE_1ST', 's0008', 'u_gh', 's0008_C0998', 'EXACT_PROBE',
                'hash_st19_pr', 'PR', 0, 'PAID', '[{"sku":"RT40","qty":1,"price":110.00}]',
                110.00, 0.0, 0.0, 110.00, 7.2, 45.0, 15.0, 20.0, 15.0, ?, ?
            )
            """,
            (yday_pt, f"{yday_pt}T19:00:00Z"),
        )
        con.commit()

        war = gh.get("/api/horse-race/war-room").json()
        c997 = next(x for x in war["tab1_personal_horse_race"] if x["global_cr_id"] == "s0008_C0997")
        c998 = next(x for x in war["tab1_personal_horse_race"] if x["global_cr_id"] == "s0008_C0998")
        assert c997["cpqi_target_usd"] < 25.0, c997
        assert c997["verdict_code"] == "FALSIFIED_STOP", c997
        assert c998["verdict_code"] == "PROTECTED_48H", c998
        assert "已实付 1 单" in c998["action_guide_cn"] and "暂未出单" not in c998["action_guide_cn"], c998

        ctx = _assemble_mounted_context(
            DynamicRegistry(con),
            user_ctx={"user_id": "u_gh", "role": "BUYER", "display_name": "光辉"},
            site_ids=["s0008"],
            days=7,
        )
        ad997 = next(a for a in ctx["cited_ads"] if a.get("global_cr_id") == "s0008_C0997")
        assert ad997["click_to_visit_pct"] == 100.0, ad997  # 17/16 capped at 100.0%!
        assert ad997["store_checkout_cum"] == 3 and ctx["six_step_funnel"]["checkouts_initiated"] >= 7, (ad997, ctx["six_step_funnel"])
        assert ad997["hr_verdict_code"] == "FALSIFIED_STOP", ad997
        brief = _render_clean_chinese_executive_brief(ctx, "BUYER")
        assert "站内双桥累计(进站38/加购15/结账3/收银台0)" in brief
        assert "已跑:44h" in brief


def test_20_auto_stopped_paused_and_absent_ads_and_review_pt_anchor(bridge_env):
    """Regression test:
    1) Creative paused on latest day (T-1 PAUSED $3.66 vs T-2 ACTIVE $39.80) MUST move out of `tab1_personal_horse_race`
       into `tab4_falsified_and_archive['falsified_blacklist']` with `verdict_code == 'ALREADY_STOPPED'` & `can_blacklist == False`.
    2) Creative active on T-2 ($42.33) but absent on T-1 when its ad account uploaded a newer T-1 canonical day MUST ALSO
       auto-retire as `ALREADY_STOPPED`.
    3) `review_hub` MUST keep T-1 `PAUSED` (never let T-2 high-spend `ACTIVE` overwrite it), inject the dual-clock PT anchor
       (`【零、当前统一时钟与美西结算日锚点】`), and render `【三B、美西昨日（T-1）单日逐计划明细】`.
    """
    from datetime import date, datetime, timedelta, timezone
    from app.ai.review_hub import _assemble_mounted_context, _render_clean_chinese_executive_brief
    from app.config.dynamic_registry import DynamicRegistry
    from app.utils.tz_clock import today_pt_str

    app, _ = bridge_env
    gh = _login(app, "GH", "buyer123")
    today_pt = today_pt_str()
    yday_pt = (date.fromisoformat(today_pt) - timedelta(days=1)).isoformat()
    day2_pt = (date.fromisoformat(today_pt) - timedelta(days=2)).isoformat()
    created_72h = (datetime.now(timezone.utc) - timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ")

    with connect_db(app.state.settings.db_path) as con:
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, updated_at
            ) VALUES ('ACC_s0008_ST20', 's0008', 'MANUAL', 'AccST20', 0.05, 'UTC-8', 'ACTIVE', ?)
            """,
            (created_72h,),
        )
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country,
                media_type, file_path, file_md5, primary_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, post_format, landing_type, landing_value,
                lifecycle_state, created_at
            ) VALUES
            ('s0008_C0920', 's0008', 'u_gh', 'C0920', 'PR', 'STATIC_IMAGE', 'uploads/c920.png', 'md5_c920', 'Paused T-1', 'LAB_COA', 'SINGLE_IMG', 'PURITY', 'ES', 'LINK_CARD', 'PRODUCT', 'rt40', 'TESTING_ABO', ?),
            ('s0008_C0921', 's0008', 'u_gh', 'C0921', 'US', 'STATIC_IMAGE', 'uploads/c921.png', 'md5_c921', 'Absent T-1', 'LAB_COA', 'SINGLE_IMG', 'PURITY', 'EN', 'LINK_CARD', 'PRODUCT', 'rt40', 'TESTING_ABO', ?),
            ('s0008_C0922', 's0008', 'u_gh', 'C0922', 'US', 'STATIC_IMAGE', 'uploads/c922.png', 'md5_c922', 'Active T-1', 'LAB_COA', 'SINGLE_IMG', 'PURITY', 'EN', 'LINK_CARD', 'PRODUCT', 'rt40', 'TESTING_ABO', ?)
            """,
            (created_72h, created_72h, created_72h),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code, delivery_status,
                spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases
            ) VALUES
            ('b_st20_d2', 'DAILY_CANONICAL', 'ACC_s0008_ST20', 's0008', 'u_gh', 's0008_C0920',
             'UTC-8', ?, ?, ?, ?, 'Camp20', 'Camp20', 'ad_st20_920', 'GH_PR_ABO_C0920', 'PR', 'ACTIVE',
             39.80, 2000, 30, 26, 8, 0, 0),
            ('b_st20_d1', 'DAILY_CANONICAL', 'ACC_s0008_ST20', 's0008', 'u_gh', 's0008_C0920',
             'UTC-8', ?, ?, ?, ?, 'Camp20', 'Camp20', 'ad_st20_920', 'GH_PR_ABO_C0920', 'PR', 'PAUSED',
             3.66, 200, 3, 3, 1, 0, 0),
            ('b_st20_d2', 'DAILY_CANONICAL', 'ACC_s0008_ST20', 's0008', 'u_gh', 's0008_C0921',
             'UTC-8', ?, ?, ?, ?, 'Camp20', 'Camp20', 'ad_st20_921', 'GH_US_ABO_C0921', 'US', 'ACTIVE',
             42.33, 500, 12, 10, 4, 0, 0),
            ('b_st20_d1', 'DAILY_CANONICAL', 'ACC_s0008_ST20', 's0008', 'u_gh', 's0008_C0922',
             'UTC-8', ?, ?, ?, ?, 'Camp20', 'Camp20', 'ad_st20_922', 'GH_US_ABO_C0922', 'US', 'ACTIVE',
             31.25, 450, 14, 12, 5, 1, 0)
            """,
            (
                day2_pt, f"{day2_pt}T20:00:00Z", day2_pt, day2_pt,
                yday_pt, f"{yday_pt}T20:00:00Z", yday_pt, yday_pt,
                day2_pt, f"{day2_pt}T20:00:00Z", day2_pt, day2_pt,
                yday_pt, f"{yday_pt}T20:00:00Z", yday_pt, yday_pt,
            ),
        )
        con.commit()

        war = gh.get("/api/horse-race/war-room").json()
        tab1_ids = {x["global_cr_id"] for x in war["tab1_personal_horse_race"]}
        tab4_map = {x["global_cr_id"]: x for x in war["tab4_falsified_and_archive"]["falsified_blacklist"]}
        assert "s0008_C0922" in tab1_ids
        assert "s0008_C0920" not in tab1_ids and "s0008_C0921" not in tab1_ids
        assert tab4_map["s0008_C0920"]["verdict_code"] == "ALREADY_STOPPED"
        assert tab4_map["s0008_C0920"]["can_blacklist"] is False
        assert tab4_map["s0008_C0921"]["verdict_code"] == "ALREADY_STOPPED"
        assert yday_pt in tab4_map["s0008_C0921"]["stopped_reason_cn"]

        ctx = _assemble_mounted_context(
            DynamicRegistry(con),
            user_ctx={"user_id": "u_gh", "role": "BUYER", "display_name": "光辉"},
            site_ids=["s0008"],
            days=7,
        )
        ad920 = next(a for a in ctx["cited_ads"] if a.get("global_cr_id") == "s0008_C0920")
        ad921 = next(a for a in ctx["cited_ads"] if a.get("global_cr_id") == "s0008_C0921")
        assert ad920["delivery_status"] == "PAUSED" and ad920["is_delivery_stopped"] is True
        assert ad921["delivery_status"] == "PAUSED" and ad921["is_delivery_stopped"] is True
        assert ctx["yesterday_pt_date"] == yday_pt
        assert any(y["global_cr_id"] == "s0008_C0920" and y["spend_usd"] == 3.66 for y in ctx["yesterday_pt_ads"])

        brief = _render_clean_chinese_executive_brief(ctx, "BUYER")
        assert "【零、当前统一时钟与美西结算日锚点" in brief
        assert f"美西刚日结「昨天」= `{yday_pt}`" in brief
        assert f"【三B、美西昨日（{yday_pt}）单日逐计划明细" in brief
        assert "⏹️已关停(PAUSED·严禁重复喊关停)" in brief

        # Admin Overview Top Switcher: yesterday_pt & today_pt single-day truth
        admin = _login(app, "admin", "peptides888")
        ov_yday = admin.get("/api/admin/overview-charts?range_key=yesterday_pt").json()
        assert ov_yday["range_key"] == "yesterday_pt"
        assert ov_yday["start_date_pt"] == yday_pt and ov_yday["end_date_pt"] == yday_pt
        assert ov_yday["window_kpi_ledger"]["total_csv_spend_usd"] >= 27.66
        assert ov_yday["admin_14d_board"]["start_date_pt"] == yday_pt
        ov_today = admin.get("/api/admin/overview-charts?range_key=today_pt").json()
        assert ov_today["range_key"] == "today_pt"
        assert ov_today["start_date_pt"] == today_pt and ov_today["end_date_pt"] == today_pt

        # Follow-up turn in an existing Review Hub session MUST auto-refresh live DB (including newly uploaded today_pt CSV!)
        r_s0 = gh.post(
            "/api/review/sessions",
            json={"site_ids": ["s0008"], "days": 7, "question": "先看下昨天的数据", "mode": "fast"},
        )
        assert r_s0.status_code == 200, r_s0.text
        sess0 = r_s0.json()["session"]
        assert float((sess0["mounted_context"].get("today_pt_summary") or {}).get("total_spend_usd") or 0.0) == 0.0

        # Now upload a fresh today_pt intraday snapshot and follow up in the SAME session!
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                is_unregistered_wild, reporting_tz, settlement_date_pt, campaign_name_raw, base_series_name,
                ad_id, ad_name, country_code, delivery_status, budget_type, daily_budget_usd,
                spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated,
                fb_purchases, report_start_date, report_end_date, imported_at
            ) VALUES (
                'b_t20_today', 'DAILY_CANONICAL', 'ACC_s0008_ST20', 's0008', 'u_gh', 's0008_C0922',
                0, 'America/Los_Angeles', ?, 'GH_US_ABO_C0922', 'GH_US_ABO_C0922',
                'ad_st20_922', 'GH_US_ABO_C0922', 'US', 'ACTIVE', 'ABO', 40.0,
                10.00, 67, 1, 1, 0, 0, 0, ?, ?, ?
            )
            """,
            (today_pt, today_pt, today_pt, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
        )
        con.commit()
        r_s1 = gh.post(
            f"/api/review/sessions/{sess0['session_id']}/message",
            json={"question": "我刚刚传了今日盘中表，C0922 今天 CPC 怎么 $10 了？", "mode": "fast"},
        )
        assert r_s1.status_code == 200, r_s1.text
        sess1 = r_s1.json()["session"]
        assert float((sess1["mounted_context"].get("today_pt_summary") or {}).get("total_spend_usd") or 0.0) == 10.0
        t_ads = sess1["mounted_context"].get("today_pt_ads") or []
        assert any(a["global_cr_id"] == "s0008_C0922" and a["spend_usd"] == 10.0 and a["cpc_usd"] == 10.0 for a in t_ads)
        brief_today = _render_clean_chinese_executive_brief(sess1["mounted_context"], "BUYER")
        assert f"今日盘中({today_pt})" in brief_today
        assert "单次点击CPC:$10.00" in brief_today


def test_21_horse_race_original_download_and_team_winner_ref_rbac(bridge_env):
    """Verify Option B original image download & sanitized cross-site colleague winner reference pool with strict RBAC:
    1. Own-site BUYER & ADMIN can download full original image via `/api/media/creative/{id}?download=1`.
    2. BUYER sees colleague's proven winner in `tab_team_winners_ref` (while `tab2_global_top10 == []`) with ZERO financial/domain fields,
       and can preview + download via `/api/media/team-winner/{id}?download=1`.
    3. BUYER gets 403 on colleague's non-winner/draft creative via `/api/media/team-winner/{id}` AND 403 on `/api/media/creative/{colleague_id}`.
    4. TECH role gets 403 on both creative & team-winner media endpoints.
    """
    from datetime import date, datetime, timedelta, timezone
    from app.db.schema import connect_db
    from app.utils.tz_clock import today_pt_str

    app, _ = bridge_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")      # s0008
    mg = _login(app, "MG", "buyer123")      # s0010
    tech = _login(app, "tech", "tech888")

    # Write two real PNG files under app uploads_dir so FileResponse serves exact original bytes
    uploads_s0008 = app.state.settings.uploads_dir / "s0008"
    uploads_s0008.mkdir(parents=True, exist_ok=True)
    win_bytes = b"\x89PNG\r\n\x1a\nWIN_ORIG_BYTES_930"
    draft_bytes = b"\x89PNG\r\n\x1a\nDRAFT_SECRET_931"
    win_file = uploads_s0008 / "c930_win.png"
    draft_file = uploads_s0008 / "c931_draft.png"
    win_file.write_bytes(win_bytes)
    draft_file.write_bytes(draft_bytes)
    rel_win = str(win_file.relative_to(app.state.settings.root_dir))
    rel_draft = str(draft_file.relative_to(app.state.settings.root_dir))

    today_pt = today_pt_str()
    yday_pt = (date.fromisoformat(today_pt) - timedelta(days=1)).isoformat()
    created_72h = (datetime.now(timezone.utc) - timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ")

    with connect_db(app.state.settings.db_path) as con:
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, updated_at
            ) VALUES ('ACC_s0008_DL21', 's0008', 'MANUAL', 'AccDL21', 0.05, 'UTC-8', 'ACTIVE', ?)
            """,
            (created_72h,),
        )
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country,
                media_type, file_path, file_md5, primary_text, headline_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, post_format, landing_type, landing_value,
                lifecycle_state, created_at
            ) VALUES
            ('s0008_C0930', 's0008', 'u_gh', 'C0930', 'US', 'STATIC_IMAGE', ?, 'md5_c930',
             'Winning copy skeleton 930', 'Batch COA 99%', 'LAB_COA', 'SINGLE_IMG', 'PURITY', 'EN',
             'LINK_CARD', 'PRODUCT', 'rt40', 'TESTING_ABO', ?),
            ('s0008_C0931', 's0008', 'u_gh', 'C0931', 'US', 'STATIC_IMAGE', ?, 'md5_c931',
             'Private draft copy 931', 'Draft', 'LAB_COA', 'SINGLE_IMG', 'PURITY', 'EN',
             'LINK_CARD', 'PRODUCT', 'rt40', 'DRAFT', ?)
            """,
            (rel_win, created_72h, rel_draft, created_72h),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code, delivery_status,
                spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases
            ) VALUES (
                'b_dl21', 'DAILY_CANONICAL', 'ACC_s0008_DL21', 's0008', 'u_gh', 's0008_C0930',
                'UTC-8', ?, ?, ?, ?, 'CampDL21', 'CampDL21', 'ad_dl21_930', 'GH_US_ABO_C0930', 'US', 'ACTIVE',
                60.0, 2000, 70, 64, 12, 5, 2
            )
            """,
            (yday_pt, created_72h, yday_pt, yday_pt),
        )
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, user_id_at_time, attributed_cr_id, attribution_method,
                customer_hash, country_code, is_internal_test, payment_status, items_json,
                subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd, snapshot_fx_rate,
                cogs_100box_usd, shipping_cost_usd, acct_net_profit_usd, cash_net_profit_usd,
                settlement_date_pt, created_at_gmt
            ) VALUES (
                'ORD_DL21_1', 'STORE_1ST', 's0008', 'u_gh', 's0008_C0930', 'EXACT_PROBE',
                'cust_dl21_1', 'US', 0, 'PAID', '[]',
                295.0, 0.0, 0.0, 295.0, 7.2, 40.0, 15.0, 210.0, 210.0, ?, ?
            )
            """,
            (yday_pt, created_72h),
        )
        con.commit()

    # 1. Own-site BUYER & ADMIN download original bytes via /api/media/creative/{id}?download=1
    r_own = gh.get("/api/media/creative/s0008_C0930?download=1")
    assert r_own.status_code == 200 and r_own.content == win_bytes
    assert "attachment" in (r_own.headers.get("content-disposition") or "").lower()
    assert r_own.headers.get("x-content-type-options") == "nosniff"
    r_adm = admin.get("/api/media/creative/s0008_C0930?download=1")
    assert r_adm.status_code == 200 and r_adm.content == win_bytes

    # 2. Cross-site BUYER (MG/s0010) sees s0008_C0930 in sanitized `tab_team_winners_ref` (and NOT in `tab2_global_top10`)
    war_mg = mg.get("/api/horse-race/war-room").json()
    assert war_mg["tab2_global_top10"] == []
    refs = war_mg["tab_team_winners_ref"]
    ref_930 = next((x for x in refs if x["global_cr_id"] == "s0008_C0930"), None)
    assert ref_930 is not None, refs
    assert ref_930["proof_tier"] == "PAID_PROVEN"
    assert ref_930["primary_text"] == "Winning copy skeleton 930"
    for forbidden in ("spend_usd", "paid_revenue_usd", "paid_orders_cnt", "realized_cpa_usd", "site_display_name", "creator_name", "tracking_url", "ad_account_id"):
        assert forbidden not in ref_930, f"Leaked field {forbidden} in team winner ref!"
    assert not any(x["global_cr_id"] == "s0008_C0931" for x in refs)

    # 3. Cross-site BUYER can preview & download verified colleague winner via `/api/media/team-winner/{id}`
    r_tw = mg.get("/api/media/team-winner/s0008_C0930?download=1")
    assert r_tw.status_code == 200 and r_tw.content == win_bytes
    assert "attachment" in (r_tw.headers.get("content-disposition") or "").lower()
    assert "s0008" not in (r_tw.headers.get("content-disposition") or "").lower()

    # 4. Strict RBAC: cross-site BUYER gets 403 on colleague's DRAFT/non-winner AND 403 on raw `/api/media/creative/{colleague}`
    assert mg.get("/api/media/team-winner/s0008_C0931?download=1").status_code == 403
    assert mg.get("/api/media/creative/s0008_C0930?download=1").status_code == 403

    # 5. TECH role remains 403 blocked on both endpoints
    assert tech.get("/api/media/creative/s0008_C0930?download=1").status_code == 403
    assert tech.get("/api/media/team-winner/s0008_C0930?download=1").status_code == 403


def test_reclaim_and_ignore_prune_unreg_visitors_clears_alert_immediately(bridge_env):
    """Relinking or ignoring the last unregistered ad must immediately deduct its `unreg_visitors` so the banner clears before next WP sync."""
    from app.engines.horse_race_engine import load_site_bridge_alerts
    from app.ingestors.store_sync import enrich_site_bridge_alerts, ignore_unreg_ad
    from app.integrations.store_link_api import StoreLinkAPIClient

    app, _ = bridge_env
    con = connect_db(app.state.settings.db_path)
    try:
        raw_alerts = {
            "unregistered_ads": [
                {"ad_id": "120256648052750285", "ad_name": "120256648052750285", "clicks": 0, "visitors": 5}
            ],
            "missing_param_ads": [],
            "unreg_visitors": 5,
            "untagged_visitors": 0,
            "total_fb_visitors": 89,
            "untagged_share_pct": 0.0,
            "untagged_alert": False,
        }
        enriched_init = enrich_site_bridge_alerts(con, "s0010", raw_alerts)
        assert enriched_init["actionable_unreg_ads_count"] == 1
        assert enriched_init["has_actionable_alert"] is True
        con.execute(
            "UPDATE sites SET bridge_alerts_json = ? WHERE site_id = 's0010'",
            (json.dumps(enriched_init, ensure_ascii=False),),
        )
        con.commit()

        # Case 1: Relink prune clears both unregistered_ads and unreg_visitors immediately
        client = StoreLinkAPIClient(app.state.settings, con)
        client._prune_relinked_ads_from_site_alerts("s0010", {"120256648052750285"})
        con.commit()

        summary = load_site_bridge_alerts(con, ["s0010"])
        assert summary["total_actionable_unreg_ads"] == 0
        assert summary["has_actionable_alert"] is False
        assert summary["by_site"]["s0010"]["unreg_visitors"] == 0

        # Case 2: Ignoring the sole unregistered ad also clears unreg_visitors immediately and stays idempotent
        con.execute(
            "UPDATE sites SET bridge_alerts_json = ? WHERE site_id = 's0010'",
            (json.dumps(enriched_init, ensure_ascii=False),),
        )
        con.commit()
        ignore_unreg_ad(con, site_id="s0010", ad_id="120256648052750285", user_id="u_mg")

        summary_after_ignore = load_site_bridge_alerts(con, ["s0010"])
        assert summary_after_ignore["total_actionable_unreg_ads"] == 0
        assert summary_after_ignore["has_actionable_alert"] is False
        assert summary_after_ignore["by_site"]["s0010"]["unreg_visitors"] == 0
    finally:
        con.close()






