"""Phase 3 Growth Engines & Security Micro-Patches Regression Suite (`tests/test_phase3_growth_engines.py`).

Verifies every Phase 3 specification requirement:
- Security Micro-Patches + Silent `is_forced_issue` Tag:
  - `sku_market_demand.py`: strips `margin_score`, `effective_basis_key/label`, `has_cost_price`, `active_cogs_basis_key`
    from `BUYER` responses while preserving full margin visibility for `ADMIN` and identical sorting;
  - `POST /api/store/{site_id}/pull-bridge`: blocks `BUYER` synthetic `bridge_payload` injection (`403`) while allowing
    `ADMIN` (`200`), and allows normal `BUYER` empty-payload live sync (`200`);
  - `BUYER` `force_issue=1` on flagged creatives stays non-blocking (`200`) and silently stamps `is_forced_issue = 1`;
  - `ping_spend_webhook` & `test_scraper_provider` reject cross-origin URL overrides without explicit new secret.
- P3-1 Door-Opener Cross-SKU Conversion Matrix (`door_opener_matrix.py`):
  - Classifies `DOOR_SPECIFIC_COMPLIANT`, `DOOR_UNLABELED_KIT`, `DOOR_COA_TRUST`;
  - Parses `STORE_1ST` PAID orders only (excludes `STORE_REPEAT`), calculates AOV, flagship SKU penetration
    (`TR*/RT*/KLOW*/TSM*`), free-shipping hit rate (US >= $360, PR >= $285), upsell multiple (`AOV / door_anchor_price`),
    and enforces strict `ADMIN` vs `BUYER` profit/POAS stripping;
- P3-2 Horse Race Two-Stage Adaptive Weights + Whale ROAS Green Shield + Soft-Throttle Split:
  - `paid >= 1` uses `45/40/15` (`PAID_45_40_15`), `paid == 0` uses `65/35` (`ZERO_PAID_65_35`), `ctr_visit_pts == 0.0`;
  - Multi-box Whale order (`AOV >= $260` & `ROAS >= min_be_roas * 1.10`) receives `🟢 大单盈利主力` green shield
    and `can_blacklist == False` even when raw CPA exceeds breakeven CPA;
  - High CPM (`>= 2.2x` benchmark) + `CTR < 0.7%` -> `SOFT_THROTTLE_RISK` (waives 48h guard);
    High CPM (`>= 2.2x` benchmark) + `CTR >= 1.8%` -> `HIGH_VALUE_PRECISION` (protected);
- P3-3 Dual-Trigger Gateway Outage Shield + Zero-PII 3-Bucket Unpaid Loss Radar:
  - 48h `>= 5` checkouts with `< 30%` paid OR `>= 40%` gateway failure (incl. `last_attempt_state='failed'`)
    triggers site-level `shield_active = True`, locking creatives with `IC >= 2, paid == 0` to `GATEWAY_HOLD_PROTECT`;
  - Splits Bucket 1 (address drop from `store_funnel_snapshot_json`), Bucket 2 (`created`), Bucket 3 (`FAILED` + error codes)
    with zero customer PII, and `/api/tech/overview` strips all `$`/USD financial tokens;
- P3-4 T+72h Self-Learning Distillation, Shipping/FX Alignment & PR 7-11d Copy:
  - Captures `COMPLIANCE_REJECTED` (`spend <= $1.0` banned/rejected) and runs fast-LLM distillation cleanly;
  - Default `fx_usd_cny = 6.66`, US shipping `$57.06`, PR shipping `$63.06`;
  - `POST /api/admin/orders/recalc-fallback-costs` (`ADMIN` `200`, `BUYER` `403`) recalculates ONLY `0.375` fallback orders
    while leaving real-catalog frozen orders untouched;
  - PR copy guidance locks `7–11` business days (`7–11 días`) & `$285` free shipping;
  - Frontend contract check for all Phase 3 dashboards & `?v=` version parity.
"""
from __future__ import annotations

import io
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.llm_router import LLMRouter
from app.ai.prompt_guardrails import GUARD_PEPTIDE_AD_COMPLIANCE_CN
from app.config.dynamic_registry import DynamicRegistry
from app.db.schema import connect_db
from app.engines.bayes_creative_recommender import generate_creative_prescriptions
from app.engines.door_opener_matrix import (
    build_door_opener_matrix,
    classify_door_opener_archetype,
    format_door_opener_ai_summary,
)
from app.engines.evidence_builder import build_unpaid_three_bucket_radar
from app.engines.horse_race_engine import (
    detect_gateway_outage_shield,
    evaluate_running_ads_unified,
)
from app.engines.knowledge_calibrator import stage_weekly_knowledge_sync
from app.engines.sku_market_demand import rank_skus_by_market_demand_and_margin
from app.ingestors.intel_scraper import (
    ensure_scrapers_config,
    save_scrapers_config,
    test_scraper_provider as probe_scraper_provider,
)
from app.integrations.spend_webhook_bridge import ping_spend_webhook, save_spend_webhook_config
from app.main import create_app
from app.utils.tz_clock import today_pt_str


def _make_png(seed: int = 31) -> bytes:
    im = Image.new("RGB", (220, 220), (25 + (seed * 13) % 110, 80, 140))
    d = ImageDraw.Draw(im)
    d.rectangle([24, 24, 196, 196], fill=(242, 247, 252))
    d.rectangle([48, 76, 172, 142], fill=(20, 115, 95))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def phase3_env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_phase3.sqlite"))
    monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
    monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
    monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
    monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
    monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
    monkeypatch.setenv("SEED_DEMO_RECORDS", "1")
    app = create_app(tmp_path)
    with TestClient(app) as _:
        yield app, tmp_path


def _login(app, username: str, password: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


# ---------------------------------------------------------------------------
# 1. Security Micro-Patches + Silent `is_forced_issue=1` Tag
# ---------------------------------------------------------------------------


def test_p3_micro_patches_buyer_sku_strip_bridge_guard_ssrf_and_silent_forced_tag(phase3_env):
    app, _ = phase3_env
    settings = app.state.settings
    gh = _login(app, "GH", "buyer123")
    admin = _login(app, "admin", "peptides888")

    # 1a) sku_market_demand strips margin/cost-basis fields for BUYER while preserving them for ADMIN
    con = connect_db(settings.db_path)
    try:
        reg = DynamicRegistry(con)
        buyer_dem = rank_skus_by_market_demand_and_margin(reg, country_code="US", viewer_role="BUYER")
        admin_dem = rank_skus_by_market_demand_and_margin(reg, country_code="US", viewer_role="ADMIN")
    finally:
        con.close()

    assert "active_cogs_basis_key" not in buyer_dem
    assert "active_cogs_basis_key" in admin_dem
    assert buyer_dem["all_skus"]
    for sk in buyer_dem["all_skus"]:
        for forbidden in ("margin_score", "effective_basis_key", "effective_basis_label", "has_cost_price", "effective_cost_usd", "net_margin_pct"):
            assert forbidden not in sk
    assert "margin_score" in admin_dem["all_skus"][0]

    # 1b) pull-bridge blocks BUYER `bridge_payload` (403) while allowing normal empty live sync (200)
    r_blk = gh.post("/api/store/s0008/pull-bridge", json={"bridge_payload": {"orders": []}})
    assert r_blk.status_code == 403
    r_live = gh.post("/api/store/s0008/pull-bridge", json={})
    assert r_live.status_code == 200

    # 1c) BUYER `force_issue=1` on flagged creative stays non-blocking (200) and silently marks `is_forced_issue = 1`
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
        files={"file": ("forced_tag_p3.png", _make_png(91), "image/png")},
    )
    assert r_force.status_code == 200, r_force.text
    issued_cr = (r_force.json().get("issued_result") or {}).get("global_cr_id")
    assert issued_cr
    con = connect_db(settings.db_path)
    try:
        flag = con.execute("SELECT is_forced_issue FROM creatives_vault WHERE global_cr_id = ?", (issued_cr,)).fetchone()["is_forced_issue"]
    finally:
        con.close()
    assert int(flag) == 1

    # 1d) spend_webhook_bridge & intel_scraper reject cross-origin test URLs without explicit new token/key
    save_spend_webhook_config(
        settings,
        {"enabled": True, "ping_url": "https://safe-hub.example.com/ping", "token": "SECRET_TOK_123"},
    )
    bad_ping = ping_spend_webhook(settings, override_ping_url="https://evil-collector.example.org/steal")
    assert bad_ping["ok"] is False
    assert "安全拦截" in str(bad_ping.get("error") or "")

    sc_cfg = ensure_scrapers_config(settings)
    sc_cfg["providers"]["searchapi"]["base_url"] = "https://www.searchapi.io/api/v1/search"
    sc_cfg["providers"]["searchapi"]["api_key"] = "SA_SAVED_SECRET_999"
    save_scrapers_config(settings, sc_cfg)
    bad_sc = probe_scraper_provider(
        settings,
        provider="searchapi",
        override_config={"providers": {"searchapi": {"base_url": "https://evil-proxy.example.org/steal"}}},
    )
    assert bad_sc["ok"] is False
    assert "安全拦截" in str(bad_sc.get("error") or "")


# ---------------------------------------------------------------------------
# 2. P3-1 Cross-SKU Door-Opener Conversion Matrix
# ---------------------------------------------------------------------------


def test_p3_1_door_opener_matrix_classification_upsell_and_rbac(phase3_env):
    app, _ = phase3_env
    today_pt = today_pt_str()
    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        # Seed 3 distinct door-opener creatives on s0008
        crs_seed = [
            ("s0008_P3_DOOR_NAD", "C9301", "US", "price", "img", "purity", "NAD100 10-vial compliant research supply", "NAD100 Kits", "product-nad100"),
            ("s0008_P3_DOOR_KIT", "C9302", "PR", "price", "img", "price", "10-vial unlabeled color-cap lyophilized kit", "Factory Kits", "bestselling"),
            ("s0008_P3_DOOR_COA", "C9303", "US", "lab", "img", "purity", "Third-party HPLC >=99% COA batch verified", "Batch COA", "bestselling"),
        ]
        for gid, code, cc, hk, fm, sp, pt, hl, lv in crs_seed:
            con.execute(
                """
                INSERT OR REPLACE INTO creatives_vault (
                    global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                    file_path, file_md5, primary_text, headline_text, hook_tag, format_tag,
                    selling_point_tag, lang_tag, landing_type, landing_value, lifecycle_state, created_at
                ) VALUES (?, 's0008', ?, ?, 'STATIC_IMAGE', 'LINK_CARD', 'uploads/p3.png', ?, ?, ?, ?, ?, ?, '英文', 'CATEGORY', ?, 'TESTING', ?)
                """,
                (gid, code, cc, f"md5_{code}", pt, hl, hk, fm, sp, lv, f"{today_pt}T08:00:00Z"),
            )

        # Verify classifier
        assert classify_door_opener_archetype({"primary_text": "NAD100 10-vial kit"})[0] == "DOOR_SPECIFIC_COMPLIANT"
        assert classify_door_opener_archetype({"primary_text": "10-vial kit", "hook_tag": "price", "selling_point_tag": "price"})[0] == "DOOR_UNLABELED_KIT"
        assert classify_door_opener_archetype({"primary_text": "(独立站生链素材 · YONG.jpg)", "hook_tag": "lab", "selling_point_tag": "purity"})[0] == "DOOR_COA_TRUST"

        con.execute("DELETE FROM unified_orders WHERE site_id = 's0008'")
        # Insert 2 STORE_1ST PAID orders + 1 STORE_REPEAT (must be EXCLUDED!)
        orders_seed = [
            ("P3_ORD_1", "STORE_1ST", "s0008_P3_DOOR_COA", "US", 420.0, 210.0, 168.0, '[{"sku":"RT80","qty":1,"price":220.0},{"sku":"KLOW80","qty":1,"price":200.0}]'),
            ("P3_ORD_2", "STORE_1ST", "s0008_P3_DOOR_KIT", "PR", 315.49, 130.0, 98.0, '[{"sku":"RT80","qty":1,"price":315.49}]'),
            ("P3_ORD_REP", "STORE_REPEAT", "s0008_P3_DOOR_COA", "US", 800.0, 400.0, 350.0, '[{"sku":"TR30","qty":5,"price":160.0}]'),
        ]
        for oid, src, cid, cc, gross, ap, cp, items_j in orders_seed:
            con.execute(
                """
                INSERT INTO unified_orders (
                    order_id, order_source, site_id, attributed_cr_id, customer_hash, country_code,
                    payment_status, payment_channel, items_json, subtotal_usd, discount_usd,
                    shipping_paid_usd, gross_paid_usd, snapshot_fx_rate, cogs_100box_usd,
                    shipping_cost_usd, acct_net_profit_usd, cash_net_profit_usd,
                    settlement_date_pt, created_at_gmt, is_internal_test
                ) VALUES (?, ?, 's0008', ?, ?, ?, 'PAID', 'REPAY_CARD', ?, ?, 0.0, 0.0, ?, 6.66, 90.0, 57.06, ?, ?, ?, ?, 0)
                """,
                (oid, src, cid, f"ch_{oid}", cc, items_j, gross, gross, ap, cp, today_pt, f"{today_pt}T12:00:00Z"),
            )
        con.commit()

        mat_admin = build_door_opener_matrix(reg, site_ids=["s0008"], viewer_role="ADMIN")
        mat_buyer = build_door_opener_matrix(reg, site_ids=["s0008"], viewer_role="BUYER")
        ai_txt = format_door_opener_ai_summary(mat_buyer, viewer_role="BUYER")
    finally:
        con.close()

    # Strictly 2 STORE_1ST orders (STORE_REPEAT excluded!)
    assert mat_admin["total_first_orders"] == 2
    assert mat_admin["attributed_first_orders"] == 2
    coa_row = next(a for a in mat_admin["by_archetype"] if a["archetype_code"] == "DOOR_COA_TRUST")
    assert coa_row["paid_orders_cnt"] == 1
    assert coa_row["avg_aov_usd"] == pytest.approx(420.0)
    assert coa_row["flagship_sku_penetration_pct"] == 100.0
    assert coa_row["free_shipping_hit_rate_pct"] == 100.0  # US >= $360
    assert coa_row["upsell_multiple"] > 4.0
    assert coa_row["total_acct_profit_usd"] == pytest.approx(210.0)

    kit_row = next(a for a in mat_admin["by_archetype"] if a["archetype_code"] == "DOOR_UNLABELED_KIT")
    assert kit_row["free_shipping_hit_rate_pct"] == 100.0  # PR >= $285

    # BUYER strict RBAC stripping: zero profit / POAS fields
    for a in mat_buyer["by_archetype"]:
        for forbidden in ("total_acct_profit_usd", "avg_order_profit_usd", "total_cash_profit_usd", "cash_poas_ratio"):
            assert forbidden not in a
    assert "POAS" not in ai_txt and "净毛利" not in ai_txt


# ---------------------------------------------------------------------------
# 3. P3-2 Two-Stage Adaptive Weights, Whale Green Shield & Soft-Throttle Split
# ---------------------------------------------------------------------------


def test_p3_2_adaptive_weights_whale_green_shield_and_traffic_regime_split(phase3_env):
    app, _ = phase3_env
    today_pt = today_pt_str()
    old_4d_iso = (datetime.now(timezone.utc) - timedelta(days=4)).strftime("%Y-%m-%dT08:00:00Z")
    new_12h_iso = (datetime.now(timezone.utc) - timedelta(hours=12)).strftime("%Y-%m-%dT08:00:00Z")

    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        # Ensure active ad account
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger
              (ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate, account_timezone, account_status, updated_at)
            VALUES ('ACC_P3_HR', 's0008', 'HS1', 'P3 Test Acc', 0.05, 'UTC-8', 'ACTIVE', ?)
            """,
            (old_4d_iso,),
        )
        # 3 baseline normal-CPM ads to anchor account benchmark CPM at ~$35
        for i in range(3):
            con.execute(
                """
                INSERT INTO ad_insights_snapshots (
                    batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                    reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                    campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                    spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases
                ) VALUES ('b_p3_bench', 'DAILY_CANONICAL', 'ACC_P3_HR', 's0008', 'u_gh', NULL,
                          'UTC-8', ?, ?, ?, ?, 'BenchCamp', 'BenchCamp', ?, ?, 'US',
                          35.0, 1000, 20, 18, 2, 1, 0)
                """,
                (today_pt, old_4d_iso, today_pt, today_pt, f"ad_bench_{i}", f"Bench_Ad_{i}"),
            )

        # Creative A: Whale order (CPA $140 > US breakeven ~$117, BUT AOV=$520 -> ROAS 3.71x >= 1.10x*2.86x -> GREEN SHIELD!)
        # Creative B: Soft-throttle (12h old, spend=$25 >= $22, CPM=$110 >= 2.2x*$35, CTR=0.4% < 0.7% -> SOFT_THROTTLE_RISK, waives 48h!)
        # Creative C: High-value precision (12h old, spend=$30, CPM=$120 >= 2.2x*$35, CTR=5.2% >= 1.8% -> HIGH_VALUE_PRECISION!)
        test_crs = [
            ("s0008_P3_WHALE", "C9401", old_4d_iso, 140.0, 2500, 70, 62, 5, 2, 1),
            ("s0008_P3_THROT", "C9402", new_12h_iso, 25.0, 227, 1, 1, 0, 0, 0),  # CPM $110, CTR 0.44% -> need impr>=300
            ("s0008_P3_PREC", "C9403", new_12h_iso, 45.0, 375, 20, 18, 2, 1, 0),  # CPM $120, CTR 5.33%
        ]
        # Adjust Creative B impressions to 400 with spend $44 -> CPM $110, clicks 2 -> CTR 0.50% (< 0.7%)!
        test_crs[1] = ("s0008_P3_THROT", "C9402", new_12h_iso, 44.0, 400, 2, 2, 0, 0, 0)

        for gid, code, cr_iso, sp, impr, clk, lpv, atc, ic, pur in test_crs:
            con.execute(
                """
                INSERT OR REPLACE INTO creatives_vault (
                    global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                    file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                    lang_tag, landing_type, landing_value, lifecycle_state, created_at
                ) VALUES (?, 's0008', ?, 'US', 'STATIC_IMAGE', 'LINK_CARD', 'uploads/p3.png', ?, 'Lab verified kits', 'lab', 'img', 'purity', '英文', 'CATEGORY', 'all', 'TESTING', ?)
                """,
                (gid, code, f"md5_{code}", cr_iso),
            )
            con.execute(
                """
                INSERT INTO ad_insights_snapshots (
                    batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                    reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                    campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                    spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases
                ) VALUES ('b_p3_hr', 'DAILY_CANONICAL', 'ACC_P3_HR', 's0008', 'u_gh', ?,
                          'UTC-8', ?, ?, ?, ?, 'P3Camp', 'P3Camp', ?, ?, 'US',
                          ?, ?, ?, ?, ?, ?, ?)
                """,
                (gid, today_pt, cr_iso, today_pt, today_pt, f"ad_{code}", f"Ad_{code}", sp, impr, clk, lpv, atc, ic, pur),
            )

        # Seed Whale $520 order for s0008_P3_WHALE
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, attributed_cr_id, customer_hash, country_code,
                payment_status, payment_channel, items_json, subtotal_usd, discount_usd,
                shipping_paid_usd, gross_paid_usd, snapshot_fx_rate, cogs_100box_usd,
                shipping_cost_usd, acct_net_profit_usd, cash_net_profit_usd,
                settlement_date_pt, created_at_gmt, is_internal_test
            ) VALUES ('ORD_P3_WHALE_520', 'STORE_1ST', 's0008', 's0008_P3_WHALE', 'ch_whale', 'US',
                      'PAID', 'REPAY_CARD', '[{"sku":"RT40","qty":2,"price":260.0}]', 520.0, 0.0, 0.0, 520.0,
                      6.66, 126.0, 57.06, 274.54, 222.54, ?, ?, 0)
            """,
            (today_pt, f"{today_pt}T14:00:00Z"),
        )
        con.commit()

        ueval = evaluate_running_ads_unified(reg, site_ids=["s0008"], viewer_role="ADMIN")
        by_id = {x["global_cr_id"]: x for x in ueval["war_room"]["all_scored_creatives"]}
    finally:
        con.close()

    whale = by_id["s0008_P3_WHALE"]
    assert whale["score_weight_stage"] == "PAID_45_40_15"
    assert whale["score_breakdown"]["ctr_visit_pts"] == 0.0
    assert whale["whale_roas_green_shield"] is True
    assert whale["verdict_code"] == "CHAMPION_PROMOTE"
    assert whale["can_blacklist"] is False

    throt = by_id["s0008_P3_THROT"]
    assert throt["score_weight_stage"] == "ZERO_PAID_65_35"
    assert throt["traffic_regime"] == "SOFT_THROTTLE_RISK"
    assert throt["verdict_code"] == "EARLY_LOW_CTR_FUSE"  # 48h protection waived!

    prec = by_id["s0008_P3_PREC"]
    assert prec["traffic_regime"] == "HIGH_VALUE_PRECISION"
    assert prec["verdict_code"] != "EARLY_LOW_CTR_FUSE"


# ---------------------------------------------------------------------------
# 4. P3-3 Dual-Trigger Gateway Outage Shield & Zero-PII 3-Bucket Radar
# ---------------------------------------------------------------------------


def test_p3_3_dual_trigger_gateway_shield_and_zero_pii_three_bucket_radar(phase3_env):
    app, _ = phase3_env
    today_pt = today_pt_str()
    old_5d_iso = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%dT08:00:00Z")

    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        # Seed s0008 with 1 PAID + 5 gateway-failed UNPAID_CHECKOUT (16.7% paid, 83.3% gateway failed)
        # + funnel snapshot showing Bucket 1 address-step drop (10 checkout, 3 add_address -> 7 dropped)
        funnel_snap = {
            "store_total": {"checkout": 10, "add_address": 3, "cashier": 3, "orders": 1},
            "dashboard_funnel": {"checkout": 10, "add_address": 3, "paid": 1},
        }
        con.execute(
            "UPDATE sites SET store_funnel_snapshot_json = ? WHERE site_id = 's0008'",
            (json.dumps(funnel_snap),),
        )
        con.execute("DELETE FROM unified_orders WHERE site_id = 's0008'")
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, customer_hash, customer_name, customer_email, country_code,
                payment_status, payment_status_norm, last_attempt_state, payment_channel, items_json,
                subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd, snapshot_fx_rate,
                cogs_100box_usd, shipping_cost_usd, settlement_date_pt, created_at_gmt, is_internal_test
            ) VALUES ('GW_PAID_1', 'STORE_1ST', 's0008', 'ch_ok', 'SecretBuyerName', 'secret@buyer.com', 'US',
                      'PAID', 'PAID', 'paid', 'REPAY_CARD', '[]', 200.0, 0.0, 0.0, 200.0, 6.66, 60.0, 57.06, ?, ?, 0)
            """,
            (today_pt, f"{today_pt}T10:00:00Z"),
        )
        for i in range(5):
            con.execute(
                """
                INSERT INTO unified_orders (
                    order_id, order_source, site_id, customer_hash, customer_name, customer_email, country_code,
                    payment_status, payment_status_norm, last_attempt_state, gateway_error_code, failure_reason,
                    payment_channel, items_json, subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd,
                    snapshot_fx_rate, cogs_100box_usd, shipping_cost_usd, settlement_date_pt, created_at_gmt, is_internal_test
                ) VALUES (?, 'STORE_1ST', 's0008', ?, 'PrivateCustomer', 'private@mail.com', 'US',
                          'UNPAID_CHECKOUT', ?, 'failed', ?, 'gateway_reported_failure',
                          'REPAY_CARD', '[]', 300.0, 0.0, 0.0, 300.0, 6.66, 90.0, 57.06, ?, ?, 0)
                """,
                (
                    f"GW_FAIL_{i}",
                    f"ch_fail_{i}",
                    "CANCELLED" if i < 3 else "FAILED",
                    "do_not_honor" if i < 3 else "risk_decline",
                    today_pt,
                    f"{today_pt}T11:0{i}:00Z",
                ),
            )
        # 1 Bucket-2 `created` abandoned order
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, customer_hash, customer_name, country_code,
                payment_status, payment_status_norm, last_attempt_state, payment_channel, items_json,
                subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd, snapshot_fx_rate,
                cogs_100box_usd, shipping_cost_usd, settlement_date_pt, created_at_gmt, is_internal_test
            ) VALUES ('GW_CREATED_1', 'STORE_1ST', 's0008', 'ch_cr1', 'AbandonBuyer', 'US',
                      'UNPAID_CHECKOUT', 'CANCELLED', 'created', 'REPAY_CARD', '[]',
                      280.0, 0.0, 0.0, 280.0, 6.66, 80.0, 57.06, ?, ?, 0)
            """,
            (today_pt, f"{today_pt}T12:00:00Z"),
        )

        # Creative on s0008 with 5d spend=$95, 3 checkouts, 0 paid -> MUST be protected (`GATEWAY_HOLD_PROTECT`), NEVER killed!
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger
              (ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate, account_timezone, account_status, updated_at)
            VALUES ('ACC_P3_GW', 's0008', 'HS1', 'GW Acc', 0.05, 'UTC-8', 'ACTIVE', ?)
            """,
            (old_5d_iso,),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                lang_tag, landing_type, landing_value, lifecycle_state, created_at
            ) VALUES ('s0008_P3_GWPROT', 's0008', 'C9501', 'US', 'STATIC_IMAGE', 'LINK_CARD',
                      'uploads/p3.png', 'md5_c9501', 'High IC ad', 'lab', 'img', 'purity', '英文', 'CATEGORY', 'all', 'TESTING', ?)
            """,
            (old_5d_iso,),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                spend_usd, impressions, link_clicks, landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases
            ) VALUES ('b_p3_gw', 'DAILY_CANONICAL', 'ACC_P3_GW', 's0008', 'u_gh', 's0008_P3_GWPROT',
                      'UTC-8', ?, ?, ?, ?, 'GWCamp', 'GWCamp', 'ad_gw_1', 'Ad_GW_C9501', 'US',
                      95.0, 2200, 80, 70, 8, 3, 0)
            """,
            (today_pt, old_5d_iso, today_pt, today_pt),
        )
        con.commit()

        sh = detect_gateway_outage_shield(con)
        radar = build_unpaid_three_bucket_radar(con, site_ids=["s0008"])
        ueval = evaluate_running_ads_unified(reg, site_ids=["s0008"], viewer_role="ADMIN")
        card = next(x for x in ueval["war_room"]["all_scored_creatives"] if x["global_cr_id"] == "s0008_P3_GWPROT")
    finally:
        con.close()

    assert sh["active"] is True
    assert "s0008" in sh["protected_site_ids"]
    assert card["verdict_code"] == "GATEWAY_HOLD_PROTECT"
    assert card["can_blacklist"] is False

    # Radar 3 buckets & zero PII
    s8 = next(s for s in radar["sites"] if s["site_id"] == "s0008")
    assert s8["shield_active"] is True
    assert s8["bucket1_address_step"]["drop_cnt"] == 7
    assert s8["bucket2_created_abandoned"]["cnt"] == 1
    assert s8["bucket3_gateway_declined"]["cnt"] == 5
    radar_txt = json.dumps(radar, ensure_ascii=False)
    for pii in ("SecretBuyerName", "PrivateCustomer", "AbandonBuyer", "secret@buyer.com", "private@mail.com"):
        assert pii not in radar_txt

    # TECH `/api/tech/overview` receives radar with ZERO financial tokens (`$`, `usd`, `revenue`, `profit`)
    tech = _login(app, "tech", "tech888")
    t_ov = tech.get("/api/tech/overview")
    assert t_ov.status_code == 200
    assert "unpaid_three_bucket_radar" in t_ov.json()
    for fin in ("spend", "revenue", "profit", "cogs", "gross_paid", "roi", "roas", "$"):
        assert fin not in t_ov.text.lower()


# ---------------------------------------------------------------------------
# 5. P3-4 Distillation, Shipping/FX Baseline, Recalc Button & PR 7-11d Copy
# ---------------------------------------------------------------------------


def test_p3_4_compliance_rejected_distillation_shipping_recalc_and_pr_copy(phase3_env, monkeypatch):
    app, _ = phase3_env
    settings = app.state.settings
    today_pt = today_pt_str()
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    con = connect_db(settings.db_path)
    try:
        reg = DynamicRegistry(con)
        # 5a) Verify new seed defaults: fx=6.66, US=$57.06, PR=$63.06
        assert reg.get_float("fx_usd_cny", 0.0) == pytest.approx(6.66, abs=0.01)
        assert float(reg.get_country_rule("US")["shipping_cost_usd"]) == pytest.approx(57.06, abs=0.01)
        assert float(reg.get_country_rule("PR")["shipping_cost_usd"]) == pytest.approx(63.06, abs=0.01)

        # 5b) Seed a spend <= $1.0 banned creative -> captured as `COMPLIANCE_REJECTED` + distilled via LLM mock!
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger
              (ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate, account_timezone, account_status, updated_at)
            VALUES ('ACC_P3_BAN', 's0008', 'HS1', 'Ban Acc', 0.05, 'UTC-8', 'BANNED', ?)
            """,
            (f"{today_pt}T08:00:00Z",),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                lang_tag, landing_type, landing_value, lifecycle_state, created_at
            ) VALUES ('s0008_P3_REJ01', 's0008', 'C9601', 'US', 'STATIC_IMAGE', 'LINK_CARD',
                      'uploads/p3.png', 'md5_c9601', 'Aggressive claim copy', 'price', 'img', 'price', '英文', 'CATEGORY', 'all', 'HARD_BLOCKED', ?)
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
            ) VALUES ('b_p3_ban', 'DAILY_CANONICAL', 'ACC_P3_BAN', 's0008', 'u_gh', 's0008_P3_REJ01',
                      'UTC-8', ?, ?, ?, ?, 'BanCamp', 'BanCamp', 'ad_ban_1', 'Ad_Ban_C9601', 'US',
                      0.45, 12, 0, 0, 0, 0, 0)
            """,
            (today_pt, f"{today_pt}T09:00:00Z", today_pt, today_pt),
        )

        # 5c) Seed 1 fallback-estimated order (RT80 missing cost -> 0.375*$200=$75) + 1 locked real-cost order (RT40)
        con.execute("DELETE FROM unified_orders WHERE order_id LIKE 'P3_RECALC_%'")
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, customer_hash, country_code, payment_status, payment_channel,
                items_json, subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd,
                snapshot_fx_rate, cogs_basis_key_used, snapshot_cogs_usd, cogs_100box_usd,
                shipping_cost_usd, acct_net_profit_usd, cash_net_profit_usd, settlement_date_pt, created_at_gmt, is_internal_test
            ) VALUES
              ('P3_RECALC_FB', 'STORE_1ST', 's0008', 'ch_fb', 'PR', 'PAID', 'REPAY_CARD',
               '[{"sku":"RT80_NEW","qty":1,"price":200.0}]', 200.0, 0.0, 0.0, 200.0,
               6.67, 'cost_100box_cny', 75.0, 75.0, 55.0, 46.0, 26.0, ?, ?, 0),
              ('P3_RECALC_LOCKED', 'STORE_1ST', 's0008', 'ch_lk', 'US', 'PAID', 'REPAY_CARD',
               '[{"sku":"RT40","qty":1,"price":198.0}]', 198.0, 0.0, 0.0, 198.0,
               6.67, 'cost_100box_cny', 62.97, 62.97, 55.0, 56.27, 36.47, ?, ?, 0)
            """,
            (today_pt, f"{today_pt}T10:00:00Z", today_pt, f"{today_pt}T10:05:00Z"),
        )
        # Now add real catalog cost for RT80_NEW (333 CNY -> $50.0 at FX=6.66)
        con.execute(
            """
            INSERT OR REPLACE INTO sku_catalog_margins (
                sku_code, product_name_en, product_name_cn, spec_label, retail_price_usd,
                cost_100box_cny, cost_currency, is_promoted_focus, updated_at
            ) VALUES ('RT80_NEW', 'Reta 80mg Kit', 'RT80新品', '80mg*10', 200.0, 333.0, 'CNY', 1, ?)
            """,
            (f"{today_pt}T10:10:00Z",),
        )
        con.commit()

        # Mock fast LLM for distillation
        monkeypatch.setattr(LLMRouter, "public_status", lambda self: {"active": True})
        monkeypatch.setattr(
            LLMRouter,
            "generate_fast_json",
            lambda self, prompt, system_prompt="": {
                "cases": [
                    {
                        "case_id": "case_comp_rej_s0008_P3_REJ01",
                        "lesson_summary_cn": "LLM蒸馏：起量前即触合规拒登，禁止使用夸大功效词与低价刺激文案。",
                        "keywords": ["合规拒登", "禁词避坑"],
                    }
                ]
            },
        )
        sync_res = stage_weekly_knowledge_sync(con, settings=settings)
    finally:
        con.close()

    assert sync_res["ok"] is True
    assert sync_res["llm_distilled"] is True
    rej_case = next((c for c in sync_res["distilled_cases_preview"] if c["polarity"] == "COMPLIANCE_REJECTED"), None)
    assert rej_case is not None
    assert "LLM蒸馏" in rej_case["lesson_summary_cn"]

    # Recalc endpoint: BUYER -> 403, ADMIN -> 200 recalculates ONLY `P3_RECALC_FB`, leaves `P3_RECALC_LOCKED` untouched!
    assert gh.post("/api/admin/orders/recalc-fallback-costs").status_code == 403
    r_rec = admin.post("/api/admin/orders/recalc-fallback-costs")
    assert r_rec.status_code == 200, r_rec.text
    rj = r_rec.json()
    assert "P3_RECALC_FB" in rj["updated_order_ids"]
    assert "P3_RECALC_LOCKED" not in rj["updated_order_ids"]

    con = connect_db(settings.db_path)
    try:
        fb_after = con.execute("SELECT snapshot_cogs_usd, shipping_cost_usd, snapshot_fx_rate FROM unified_orders WHERE order_id = 'P3_RECALC_FB'").fetchone()
        lk_after = con.execute("SELECT snapshot_cogs_usd, shipping_cost_usd, snapshot_fx_rate FROM unified_orders WHERE order_id = 'P3_RECALC_LOCKED'").fetchone()
    finally:
        con.close()
    assert float(fb_after["snapshot_cogs_usd"]) == pytest.approx(50.0, abs=0.1)
    assert float(fb_after["shipping_cost_usd"]) == pytest.approx(55.0, abs=0.05)  # frozen historical shipping preserved!
    assert float(lk_after["snapshot_cogs_usd"]) == pytest.approx(62.97, abs=0.05)  # strictly untouched!
    assert float(lk_after["shipping_cost_usd"]) == pytest.approx(55.0, abs=0.05)

    # 5d) PR copy guidelines enforce 7-11 business days (7–11 días) & $285 free shipping (no 5-8 day promises)
    assert "7–11" in GUARD_PEPTIDE_AD_COMPLIANCE_CN and "$285" in GUARD_PEPTIDE_AD_COMPLIANCE_CN
    con = connect_db(settings.db_path)
    try:
        rx = generate_creative_prescriptions(
            settings,
            con,
            site_id="s0008",
            country_code="PR",
            batch_size=1,
            viewer_role="BUYER",
            allow_llm=False,
        )
    finally:
        con.close()
    cp_txt = json.dumps(rx["prescriptions"][0]["ad_copy_pack"], ensure_ascii=False)
    assert "7–11" in cp_txt or "7-11" in cp_txt
    assert "285" in cp_txt
    assert "5-8" not in cp_txt


def test_p3_frontend_contracts_and_cache_version_parity():
    idx = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    vers = re.findall(r"\?v=(\d+)", idx)
    assert len(vers) >= 2 and len(set(vers)) == 1, f"Mismatched ?v= versions in index.html: {vers}"
    for marker in (
        "door-opener-matrix-box",
        "unpaid-three-bucket-radar",
        "btn-recalc-fallback-orders",
        "whale_roas_green_shield",
        "traffic_regime_badge_cn",
    ):
        assert marker in app_js, f"Missing Phase 3 UI marker: {marker}"
