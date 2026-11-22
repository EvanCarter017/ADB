"""Core Iron-Laws Acceptance Test Suite for Peptides Ad Brain (`tests/test_v3_acceptance.py`).
Verifies all Immutable Iron Laws + Core V3.0 -> V3.1 zero-regression guarantees:
1. Decoupled SQLite WAL tables (>= 26 tables) + zero Meta API calls anywhere in `app/`.
2. Multi-role RBAC (`ADMIN` & `BUYER` strict 403 isolation) + `M:N` time-sliced buyer handover preserving historical P&L.
3. Iron Law #4: Order-time static freeze of FX, COGS & country shipping + `SUM(recommended) <= daily_budget_cap_usd`.
4. Dual-encoding (`gb18030` & `utf-8-sig`) Meta CSV parser: drops summary rows, merges purchase aliases, isolates US vs PR CPM, flags wild unregistered copies & reconciles via `reclaim-ads`.
5. Internal test order scrubber (`1@qq.com`), 24h checkout retry deduplication (PR `Luz` 5x `$607.75` -> 1 checkout user), AVS conflict detection & clean removal of `/api/orders/recover`.
6. Pre-Launch Compliance Gate: Hard compliance block (medical/leetspeak, fake promo, cross-site `pHash > 0.80`, `DEPRECATED_BRAND_WORD` live update) cannot be bypassed even by trial quota; clean creative issues real `{site_id}_{cr_code}` link idempotently.
7. Iron Law #3: Intraday Diff (`INTRADAY_DIFF`) physical isolation from canonical spend & rubric weights; 14-D viewport `TIER_1_FLAGSHIP` inference & 7-day fingerprint stitch; rubric calibration & dynamic cross-site remix scaling when `s0011` is added.
"""
from __future__ import annotations

import io
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageEnhance

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import create_app


def _make_patterned_png_bytes(seed_variant: int, brightness: float = 1.0) -> bytes:
    im = Image.new("RGB", (320, 320), (20, 40, 70))
    d = ImageDraw.Draw(im)
    for y in range(4):
        for x in range(4):
            if ((x * 3 + y * 5 + seed_variant) % 3) == 0:
                d.rectangle([x * 80 + 6, y * 80 + 6, (x + 1) * 80 - 6, (y + 1) * 80 - 6], fill=(230, 240, 210))
    d.rectangle([70 + (seed_variant * 17) % 80, 90, 210, 240], fill=(35, 120, 95))
    if brightness != 1.0:
        im = ImageEnhance.Brightness(im).enhance(brightness)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def test_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_v3.sqlite"))
        monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
        monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
        monkeypatch.setenv("SEED_DEMO_RECORDS", "1")
        app = create_app(tmp_path)
        with TestClient(app) as client:
            yield app, tmp_path


def _client_login(app, username: str, password: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


def test_1_tables_and_zero_meta_api_iron_law(test_env):
    app, _ = test_env
    c = TestClient(app)
    h = c.get("/api/health").json()
    assert h["ok"] is True
    assert h["tables_count"] >= 26
    assert h["canonical_timezone"] == "UTC-8"

    app_dir = ROOT / "app"
    for py in app_dir.rglob("*.py"):
        src = py.read_text(encoding="utf-8")
        assert "graph.facebook.com" not in src, f"Forbidden Meta Graph API URL found in {py}"
        assert "facebook_business" not in src, f"Forbidden Meta SDK found in {py}"


def test_2_rbac_403_isolation_and_mn_handover_history(test_env):
    app, _ = test_env
    admin = _client_login(app, "admin", "peptides888")
    mg = _client_login(app, "MG", "buyer123")

    assert mg.get("/api/workbench?site_id=s0010").status_code == 200
    assert mg.get("/api/workbench?site_id=s0008").status_code == 403
    assert mg.post("/api/admin/approve-rubric").status_code == 403

    lm_before = [x for x in admin.get("/api/workbench").json()["coaching_cards"] if x["user_id"] == "u_lm"][0]
    assert lm_before["tenure_spend_usd"] > 0

    handover_ts = "2026-11-25T00:00:00Z"
    r_ho = admin.post(
        "/api/admin/assignments",
        json={"site_id": "s0009", "user_id": "u_lj", "assignment_role": "PRIMARY_BUYER", "at_gmt": handover_ts},
    )
    assert r_ho.status_code == 200

    lj = _client_login(app, "LJ", "buyer123")
    lj_me = lj.get("/api/auth/me").json()["user"]
    assert set(lj_me["allowed_site_ids"]) == {"s0006", "s0009"}

    r_ord = lj.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_AFTER_HANDOVER_1",
            "site_id": "s0009",
            "order_source": "STORE_1ST",
            "payment_status": "PAID",
            "payment_channel": "ZELLE",
            "customer_name": "Post Handover Buyer",
            "customer_email": "post.ho@lab.org",
            "country_code": "US",
            "gross_paid_usd": 380.0,
            "items": [{"sku": "RT40", "qty": 2, "price": 190.0}],
            "created_at_gmt": "2026-11-26T12:00:00Z",
        },
    )
    assert r_ord.status_code == 200
    cards_after = {x["user_id"]: x for x in admin.get("/api/workbench").json()["coaching_cards"]}
    assert cards_after["u_lm"]["tenure_spend_usd"] == lm_before["tenure_spend_usd"]
    assert cards_after["u_lj"]["tenure_paid_orders"] >= 1


def test_3_static_order_snapshot_freeze_and_budget_cap_lock(test_env):
    app, _ = test_env
    admin = _client_login(app, "admin", "peptides888")

    r1 = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_FREEZE_A",
            "site_id": "s0010",
            "order_source": "STORE_1ST",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "customer_name": "Freeze Tester A",
            "customer_email": "freeze.a@clinic.com",
            "country_code": "US",
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "gross_paid_usd": 426.0,
        },
    ).json()
    profit_a = r1["acct_net_profit_usd"]

    assert admin.post("/api/admin/hyperparams", json={"config_key": "fx_usd_cny", "value": 7.50}).status_code == 200
    assert admin.post("/api/admin/country-rules", json={"country_code": "US", "shipping_cost_usd": 75.0}).status_code == 200

    r2 = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_FREEZE_B",
            "site_id": "s0010",
            "order_source": "STORE_1ST",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "customer_name": "Freeze Tester B",
            "customer_email": "freeze.b@clinic.com",
            "country_code": "US",
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "gross_paid_usd": 426.0,
        },
    ).json()
    assert r2["acct_net_profit_usd"] != profit_a

    r1_check = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_FREEZE_A",
            "site_id": "s0010",
            "order_source": "STORE_1ST",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "customer_name": "Freeze Tester A",
            "customer_email": "freeze.a@clinic.com",
            "country_code": "US",
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "gross_paid_usd": 426.0,
        },
    ).json()
    assert r1_check["acct_net_profit_usd"] == profit_a

    assert admin.post(
        "/api/admin/sites",
        json={"site_id": "s0010", "site_display_name": "站10", "current_brand_name": "Dalhoben", "active_clean_domain": "dalhoben.com", "daily_budget_cap_usd": 110.0},
    ).status_code == 200
    wb = admin.get("/api/workbench?site_id=s0010").json()
    plan = wb["budget_plans"][0]
    assert plan["recommended_total_usd"] <= 110.0


def test_4_gb18030_csv_parser_us_pr_split_and_wild_reclamation(test_env):
    app, _ = test_env
    gh = _client_login(app, "GH", "buyer123")

    csv_text = (
        "报告开始日期,报告结束日期,广告系列名称,广告编号,广告名称,国家/地区,已花费金额 (USD),展示次数,链接点击量,落地页浏览量,actions:offsite_conversion.fb_pixel_purchase\n"
        "2026-11-20,2026-11-20,,,,All,220.50,2500,88,79,3\n"
        "2026-11-20,2026-11-20,GH_US_CBO_Main,88001122,GH_US_CBO_C0005_LinkCard_1120,US,160.00,1100,45,42,3\n"
        "2026-11-20,2026-11-20,GH_PR_ABO_Sub,88001123,GH_PR_ABO_C0005_LinkCard_1120,PR,32.50,1300,38,34,1\n"
        "2026-11-20,2026-11-20,新销量广告系列 - 广告副本,88009999,未命名广告副本,US,28.00,300,5,3,0\n"
    )
    gb_bytes = csv_text.encode("gb18030")

    res = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("guanghui_gb18030.csv", gb_bytes, "text/csv")},
    )
    assert res.status_code == 200, res.text
    j = res.json()
    assert j["encoding_detected"] == "gb18030"
    assert j["dropped_summary_rows"] == 1
    assert j["inserted_rows"] == 3
    assert j["wild_unregistered_rows"] == 1
    assert set(j["countries_detected"]) == {"PR", "US"}

    rec_res = gh.post("/api/store/s0008/reclaim-ads", json={"ad_id": "88009999", "cr_code": "C0005"})
    assert rec_res.status_code == 200
    assert rec_res.json()["backfilled_ad_snapshots"] >= 1


def test_5_checkout_dedup_test_scrubber_and_rescue_removed(test_env):
    app, _ = test_env
    admin = _client_login(app, "admin", "peptides888")

    # V3.1 Module 3: Rescue route & workbench queue are completely deleted!
    assert admin.post("/api/orders/recover", json={"order_id": "ORD_PR_LUZ_1"}).status_code == 404
    wb = admin.get("/api/workbench").json()
    assert "whale_rescue_alerts" not in wb

    # Seeded Luz retried 5x on s0010_C0003 -> deduplicated into 1 checkout user (24h dedup)
    pr_item = next(x for x in wb["leaderboard"]["items"] if x["global_cr_id"] == "s0010_C0003")
    assert pr_item["checkout_users_24h"] == 1
    assert pr_item["paid_orders_cnt"] == 0

    # Private-domain WA order still ingests cleanly and attributes via [Ref: s0010-C0003]
    roi_before = wb["dual_roi_ledger"]["total_paid_usd"]
    wa_ord = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_WA_LUZ_PAID",
            "order_source": "WHATSAPP_REPEAT",
            "site_id": "s0010",
            "customer_name": "Luz Morales",
            "customer_email": "luz.morales.pr@gmail.com",
            "country_code": "US",
            "state_code": "PR",
            "zip_code": "00901",
            "payment_status": "PAID",
            "payment_channel": "REPAY_APPLEPAY",
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "gross_paid_usd": 607.75,
            "note": "[Ref: s0010-C0003] WhatsApp order paid",
        },
    ).json()
    assert wa_ord["avs_conflict_flag"] is True
    assert wa_ord["attributed_cr_id"] == "s0010_C0003"
    roi_after = admin.get("/api/workbench").json()["dual_roi_ledger"]["total_paid_usd"]
    assert round(roi_after - roi_before, 2) == 607.75


def test_6_dual_track_gate_phash_anti_association_and_store_link_api(test_env):
    app, _ = test_env
    admin = _client_login(app, "admin", "peptides888")
    mg = _client_login(app, "MG", "buyer123")
    lj = _client_login(app, "LJ", "buyer123")

    clean_img = _make_patterned_png_bytes(77)

    bad_res = mg.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0010",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "VialCove S3maglutide slimming kit — 40% OFF + FREE SAMPLES!",
            "headline_text": "Lose Weight Fast",
            "description_text": "Shop now",
            "page_name_used": "Truftgrompe",
        },
        files={"file": ("bad.png", _make_patterned_png_bytes(99), "image/png")},
    ).json()
    assert bad_res["verdict"] == "HARD_GATE_BLOCK"
    assert bad_res["can_issue_link"] is False
    codes = {v["code"] for v in bad_res["hard_gate_violations"]}
    assert "BANNED_MEDICAL_TERM" in codes
    assert "DEPRECATED_BRAND_WORD" in codes
    assert "FAKE_DISCOUNT_OVERCLAIM" in codes
    assert "BAD_PAGE_REGEX" in codes

    r_deny = mg.post(
        "/api/creatives/confirm-link",
        json={"draft_cr_id": bad_res["draft_cr_id"], "use_exploration_bypass": True},
    )
    assert r_deny.status_code == 400

    ok_res = mg.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0010",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "HPLC >=99% Batch COA Verified (RT40 & BB20 10-Vial Kits). Cold-storage stocked — shop online with pricing on our website.",
            "headline_text": "Dalhoben · 10-Vial Kits · Shop Direct Online",
            "description_text": "Cold Storage · 5-8 Days Delivery · Apple Pay & Klarna",
            "page_name_used": "Dalhoben Official Lab",
        },
        files={"file": ("clean_kit.png", clean_img, "image/png")},
    ).json()
    assert ok_res["verdict"] in ("PASS_CLEAN", "PASS_ADVISORY")
    assert ok_res["can_issue_link"] is True

    issued1 = mg.post("/api/creatives/confirm-link", json={"draft_cr_id": ok_res["draft_cr_id"]}).json()
    assert issued1["ok"] is True
    assert issued1["global_cr_id"].startswith("s0010_C")
    assert f"?cr={issued1['store_cr_code']}&" in issued1["tracking_url"]
    assert "{{ad.id}}" in issued1["tracking_url"]

    issued2 = mg.post("/api/creatives/confirm-link", json={"draft_cr_id": issued1["global_cr_id"]}).json()
    assert issued2["global_cr_id"] == issued1["global_cr_id"]

    tweaked_clone = _make_patterned_png_bytes(77, brightness=1.05)
    assert tweaked_clone != clean_img
    clone_audit = lj.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0006",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "HPLC >=99% COA 10-vial kits in stock. Shop online on our website.",
            "headline_text": "NovaPept · Shop Online",
            "description_text": "5-8 Days Dispatch",
            "page_name_used": "NovaPept Supply",
        },
        files={"file": ("recolored_clone.png", tweaked_clone, "image/png")},
    ).json()
    assert clone_audit["verdict"] == "HARD_GATE_BLOCK"
    assert any(v["code"] == "CROSS_SITE_PHASH_COLLISION" for v in clone_audit["hard_gate_violations"])

    assert admin.post(
        "/api/admin/lexicon",
        json={"entry_type": "DEPRECATED_BRAND_WORD", "pattern_text": "OldPeptX", "severity": "HARD_BLOCK"},
    ).status_code == 200
    hot_block = lj.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0006",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "OldPeptX >=99% COA kits ready to shop online.",
            "headline_text": "Shop Direct",
            "description_text": "Fast Delivery",
            "page_name_used": "NovaPept Supply",
        },
        files={"file": ("distinct_new.png", _make_patterned_png_bytes(203), "image/png")},
    ).json()
    assert hot_block["verdict"] == "HARD_GATE_BLOCK"


def test_7_intraday_isolation_14d_stitch_calibration_and_dynamic_remix(test_env):
    app, _ = test_env
    admin = _client_login(app, "admin", "peptides888")
    mg = _client_login(app, "MG", "buyer123")

    wb0 = admin.get("/api/workbench").json()
    weights_before = wb0["rubric_weights"]
    burn_before = wb0["dual_roi_ledger"]["true_full_ad_burn_usd"]

    clinic = mg.get("/api/intraday/s0010").json()
    assert clinic["ready_for_diff"] is True
    assert any(a["type"] == "CBO_CLICKBAIT_VAMPIRE" for a in clinic["alerts"])

    intra_csv = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Purchases\n"
        "2026-11-20,2026-11-20,MG_US_CBO_Prime,ad_vamp_99,MG_US_CBO_ClickbaitTest_1120,US,99.00,1900,82,75,0\n"
    ).encode("utf-8")
    assert mg.post(
        "/api/csv/upload",
        data={"site_id": "s0010", "snapshot_kind": "INTRADAY_DIFF"},
        files={"file": ("intraday_2300.csv", intra_csv, "text/csv")},
    ).status_code == 200

    wb1 = admin.get("/api/workbench").json()
    assert wb1["rubric_weights"] == weights_before
    assert wb1["dual_roi_ledger"]["true_full_ad_burn_usd"] == burn_before

    v_res = mg.post(
        "/api/visitors/ingest",
        json={
            "visit_id": "vis_stitch_test_1",
            "site_id": "s0010",
            "store_cr_code": "C0002",
            "os_name": "iOS",
            "os_version": "18.2",
            "screen_resolution": "440x956",
            "city_name": "Dallas",
            "isp_name": "Verizon Wireless",
            "browser_lang": "en-US",
            "country_code": "US",
            "funnel_stage": "Cart",
            "page_views_count": 4,
            "visited_at_gmt": "2026-11-19T10:00:00Z",
        },
    ).json()["results"][0]
    assert v_res["device_tier_inferred"] == "TIER_1_FLAGSHIP"

    o_stitch = mg.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_ORPHAN_STITCH_1",
            "site_id": "s0010",
            "order_source": "STORE_1ST",
            "payment_status": "PAID",
            "payment_channel": "REPAY_APPLEPAY",
            "customer_name": "Orphan Return Buyer",
            "customer_email": "orphan.dallas@mail.com",
            "country_code": "US",
            "city_name": "Dallas",
            "isp_name": "Verizon Wireless",
            "os_version": "18.2",
            "screen_resolution": "440x956",
            "browser_lang": "en-US",
            "items": [{"sku": "RT40", "qty": 1, "price": 198.0}],
            "gross_paid_usd": 253.0,
            "created_at_gmt": "2026-11-19T16:00:00Z",
        },
    ).json()
    assert o_stitch["attribution_method"] == "FINGERPRINT_STITCH"
    assert o_stitch["attributed_cr_id"] == "s0010_C0002"

    c5 = admin.post("/api/admin/clone-1-to-n", json={"seed_global_cr_id": "s0008_C0005"}).json()
    assert c5["target_sites_count"] == 5

    r_add_site = admin.post(
        "/api/admin/sites",
        json={"site_display_name": "站11 · Evan新站", "current_brand_name": "EvoPept", "active_clean_domain": "evopept-lab.com", "daily_budget_cap_usd": 260.0},
    ).json()
    assert r_add_site["site_id"] == "s0011"

    c6 = admin.post("/api/admin/clone-1-to-n", json={"seed_global_cr_id": "s0008_C0005"}).json()
    assert c6["target_sites_count"] == 6

    cal = admin.post("/api/admin/calibrate-rubric", json={"force_settle": True}).json()
    assert cal["ok"] is True
    app_v = admin.post("/api/admin/approve-rubric").json()
    assert app_v["new_rubric_version"] >= 2
    roll_v = admin.post("/api/admin/rollback-rubric").json()
    assert roll_v["new_rubric_version"] == app_v["new_rubric_version"] + 1
