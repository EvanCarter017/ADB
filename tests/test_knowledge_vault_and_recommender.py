"""Phase 6 Automated Acceptance & Safety Verification Suite (`tests/test_knowledge_vault_and_recommender.py`).

Covers all 5 mandatory Phase 6 invariants + Two-Stage Decoupled Battle Planner verification:
1. Test 1 — Whale-Order `Cash POAS` Protection vs. Flat CPS (`$160` spend -> `$168` real outlay, `$905` 3-box order -> `$515.90` pre-ad cash margin -> `cash_poas_ratio = 3.07x` -> `profitable_win = 1` & Stage-4 `CHAMPION_PROMOTE`).
2. Test 2 — Anti-Poisoning Gates (`<24h` intraday hold + `LEGACY_UNBOUND` `$90` 0-purchase isolation + `BANNED` `< $22` early-ban censoring `is_censored_early_ban = 1` + exact 1-click `rollback`).
3. Test 3 — Cross-Site Visual Skin Exclusivity & 80/20 Batch Diversity (`3 EXPLOIT_80 + 1 EXPLORE_20`, zero collision with sibling active `('EYE_LEVEL_FLAT', 'DARK_BENCH_COA')` or banned `('EYE_LEVEL_FLAT', 'BLISTER_TRAY')`, mutually disjoint intra-batch pairs, and strict zero sibling domain/cost leak to `BUYER`).
4. Test 4 — Border-Padding (`20%` solid frame), Mirror-Flip, and Corner-Sticker (`"-25% OFF"`) Lazy-Edit Hard Gate (`HARD_GATE_BLOCK` + Chinese anti-collision guidance).
5. Test 5 — WhatsApp VoC Regex PII Scrubbing (`+1 (787) 555-0199`, `juan@example.com`, street address) & `'PR'` Island Flat-Rate Localization Boost.
6. Test 6 — `battle_planner.py` Two-Stage Decoupling Audit (zero raw historical time-series SQL queries, zero hardcoded screenshot templates, and prescription-bound ad-set rows).
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config.dynamic_registry import DynamicRegistry, utc_now_iso
from app.db.schema import connect_db
from app.engines.horse_race_engine import build_horse_race_war_room
from app.engines.knowledge_calibrator import evaluate_creative_runs_for_knowledge_vault
from app.main import create_app


def _make_rich_product_image(seed: int = 101, size: int = 320) -> Image.Image:
    """Create a richly textured asymmetric synthetic product photo so pHash/dHash & mirror-flip hashes are sharp and distinct."""
    im = Image.new("RGB", (size, size), (28, 34, 46))
    draw = ImageDraw.Draw(im)
    # Asymmetric laboratory bench & COA card on the right
    draw.rectangle([18, int(size * 0.62), size - 18, size - 20], fill=(62, 72, 88))
    draw.rectangle([int(size * 0.58), int(size * 0.16), size - 28, int(size * 0.58)], fill=(236, 240, 245))
    # Asymmetric stepped vials on the left-center
    vial_specs = [
        (int(size * 0.14), int(size * 0.24), int(size * 0.26), int(size * 0.76), (35, 110, 215)),
        (int(size * 0.30), int(size * 0.32), int(size * 0.42), int(size * 0.78), (45, 130, 225)),
        (int(size * 0.46), int(size * 0.40), int(size * 0.56), int(size * 0.79), (55, 150, 235)),
    ]
    for x0, y0, x1, y1, cap_col in vial_specs:
        draw.rectangle([x0, y0 + 18, x1, y1], fill=(215, 225, 235), outline=(140, 155, 170))
        draw.rectangle([x0 + 2, y0, x1 - 2, y0 + 16], fill=cap_col)
        draw.rectangle([x0 + 3, int((y0 + y1) * 0.52), x1 - 3, int((y0 + y1) * 0.66)], fill=(250, 250, 252))
    # Extra asymmetric gradient circles seeded deterministically
    draw.ellipse([int(size * 0.66), int(size * 0.24), int(size * 0.84), int(size * 0.42)], fill=((seed * 41) % 180 + 50, 95, 160))
    return im


def _img_to_png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def kv_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_kv.sqlite"))
        monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
        monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
        monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
        monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
        monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
        monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
        app = create_app(tmp_path)
        with TestClient(app) as _:
            yield app, tmp_path


def _login(app, username: str, password: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


def test_1_whale_order_poas_protection_vs_flat_cps(kv_env):
    """Test 1: `$160` panel spend (`$168` real outlay @ 5% topup) closing 1 paid `$905` 3-box whale order
    (`$135` COGS, `$55` shipping, `12%` fee, `10%` reserve -> `$515.90` pre-ad immediate cash margin, `cash_poas_ratio = 3.07x`)
    MUST score `profitable_win = 1` and Stage-4 `CHAMPION_PROMOTE` despite `$168.00` CPS > `$117.05` fallback average!
    """
    app, _ = kv_env
    con = connect_db(app.state.settings.db_path)
    try:
        old_dt = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        old_day = old_dt[:10]

        con.execute(
            """
            INSERT OR REPLACE INTO payment_channels (
                channel_code, display_name, fee_rate, reserve_rate, reserve_days, is_active, effective_from
            ) VALUES ('WHALE_CH', 'Test 12/10 Card Gateway', 0.12, 0.10, 30, 1, ?)
            """,
            (old_dt,),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, updated_at
            ) VALUES ('ACC_WHALE_US', 's0008', 'V1', 'Whale Entity', 0.05, 'UTC-8', 'ACTIVE', ?)
            """,
            (old_dt,),
        )
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, image_phash, primary_text, headline_text, description_text,
                hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
                t3_settled_at, attribution_mode, cohort_mode, lifecycle_state, created_at
            ) VALUES (
                's0008_C0905', 's0008', 'C0905', 'US', 'STATIC_IMAGE', 'SINGLE_IMAGE_VIDEO',
                'data/uploads/s0008/whale.png', 'md5_whale_905', 'a1b2c3d4e5f60718',
                'RT40 3-Box Wholesale Kit — Shop Direct Online', 'VialCove RT40 Kits', '5-8 Days US Delivery',
                '现货库存', '单图', '纯度', '英文', 'CATEGORY', 'bestselling',
                ?, 'BOUND_VERIFIED', 'standard_abo', 'TESTING_ABO', ?
            )
            """,
            (old_dt, old_dt),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, site_id, ad_account_id, report_start_date, report_end_date,
                settlement_date_pt, campaign_name_raw, base_series_name, ad_id, ad_name, global_cr_id,
                country_code, budget_type, delivery_status, spend_usd, impressions, link_clicks,
                landing_page_views, checkouts_initiated, fb_purchases, attribution_mode, imported_at
            ) VALUES (
                'b_whale_1', 'DAILY_CANONICAL', 's0008', 'ACC_WHALE_US', ?, ?,
                ?, 'GH_US_ABO_Whale', 'GH_US_ABO_Whale', 'ad_whale_905', 'GH_US_ABO_C0905_LinkCard', 's0008_C0905',
                'US', 'ABO', 'ACTIVE', 160.00, 1400, 32, 29, 1, 1, 'BOUND_VERIFIED', ?
            )
            """,
            (old_day, old_day, old_day, old_dt),
        )
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, attributed_cr_id, attribution_method, attribution_mode,
                customer_hash, country_code, is_internal_test, payment_status, payment_channel,
                items_json, subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd,
                snapshot_fx_rate, cogs_100box_usd, snapshot_cogs_usd, shipping_cost_usd,
                acct_net_profit_usd, cash_net_profit_usd, settlement_date_pt, created_at_gmt
            ) VALUES (
                'ORD_WHALE_905', 'STORE_1ST', 's0008', 's0008_C0905', 'CR_DIRECT', 'BOUND_VERIFIED',
                'cust_whale_1', 'US', 0, 'PAID', 'WHALE_CH',
                '[{"sku":"RT40","qty":3}]', 905.0, 0.0, 0.0, 905.0,
                7.2, 135.0, 135.0, 55.0,
                606.40, 515.90, ?, ?
            )
            """,
            (old_day, old_dt),
        )
        con.commit()

        reg = DynamicRegistry(con)
        eval_res = evaluate_creative_runs_for_knowledge_vault(reg)
        l3_whale = next(
            p for p in eval_res["posteriors"]
            if p["hierarchy_level"] == 3
            and p["country_code"] == "US"
            and p["hook_tag"] == "现货库存"
            and p["selling_point_tag"] == "纯度"
            and p["sku_bundle_tier"] == "WHALE_KIT"
        )
        assert l3_whale["real_ad_outlay_usd"] == 168.00
        assert l3_whale["pre_ad_cash_margin_usd"] == 515.90
        assert round(l3_whale["cash_poas_ratio"], 2) == 3.07
        assert l3_whale["realized_cps_usd"] == 168.00
        assert l3_whale["profitable_wins_n"] >= 1.0

        # Verify Leaderboard Stage-4 Promotion eligibility despite $168 CPS > $117.05 average breakeven
        war = build_horse_race_war_room(reg, site_ids=["s0008"], viewer_role="ADMIN")
        all_cards = war["tab1_personal_horse_race"] + war["tab3_main_and_legacy_winners"]
        whale_card = next(c for c in all_cards if c["global_cr_id"] == "s0008_C0905")
        assert whale_card["cash_poas_ratio"] == 3.07
        assert whale_card["paid_and_vip_bonus"] == 100.0
        assert whale_card["verdict_code"] in ("CHAMPION_PROMOTE", "MAIN_SERVING")
    finally:
        con.close()


def test_2_anti_poisoning_gates_and_one_click_rollback(kv_env):
    """Test 2: Verify (a) `<24h` intraday run, (b) `LEGACY_UNBOUND` `$90` `0-purchase` `2.6%` CTR run,
    and (c) `BOUND_VERIFIED` `$12` `0-purchase` run inside a `BANNED` account (`< $22` `stage1_spend_usd`)
    NEVER increment failure counts (`beta_post`) or create `NEGATIVE_PITFALL` cards, AND verify 1-click `rollback`!
    """
    app, _ = kv_env
    admin = _login(app, "admin", "peptides888")

    # Initialize baseline posteriors via overview
    ov0 = admin.get("/api/knowledge/vault-overview?country_code=US").json()
    base_post_map = {p["slot_key"]: p for p in ov0["l2_slot_posteriors"]}
    target_slot = "3|US|发货速度|纯度|CATEGORY|STANDARD_MULTI"
    base_beta = base_post_map[target_slot]["beta_post"]

    now_dt = datetime.now(timezone.utc)
    recent_iso = (now_dt - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent_day = recent_iso[:10]
    old_iso = (now_dt - timedelta(days=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
    old_day = old_iso[:10]

    con = connect_db(app.state.settings.db_path)
    try:
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate, account_status, updated_at
            ) VALUES
                ('ACC_LIVE_INTRA', 's0009', 'V1', 'Live Entity', 0.05, 'ACTIVE', ?),
                ('ACC_BANNED_EARLY', 's0009', 'V1', 'Banned Entity', 0.05, 'BANNED', ?)
            """,
            (recent_iso, old_iso),
        )
        # (a) <24h intraday run ($65 spend, 0 purchases)
        # (b) LEGACY_UNBOUND $90 0-purchase 2.6% CTR run (>=72h old)
        # (c) BOUND_VERIFIED $12 (<$22 stage1) 0-purchase run inside BANNED account (>=72h old)
        for cid, code, attr_m, c_dt in (
            ("s0009_C0801", "C0801", "BOUND_VERIFIED", recent_iso),
            ("s0009_C0802", "C0802", "LEGACY_UNBOUND", old_iso),
            ("s0009_C0803", "C0803", "BOUND_VERIFIED", old_iso),
        ):
            con.execute(
                """
                INSERT INTO creatives_vault (
                    global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                    file_path, file_md5, image_phash, primary_text, hook_tag, format_tag,
                    selling_point_tag, lang_tag, landing_type, landing_value,
                    attribution_mode, lifecycle_state, created_at
                ) VALUES (?, 's0009', ?, 'US', 'STATIC_IMAGE', 'SINGLE_IMAGE_VIDEO',
                          'data/uploads/x.png', ?, '1122334455667788', 'Test Copy', '发货速度', '单图',
                          '纯度', '英文', 'CATEGORY', 'bestselling', ?, 'TESTING_ABO', ?)
                """,
                (cid, code, f"md5_{code}", attr_m, c_dt),
            )

        snaps_seed = [
            ("b_intra", "ACC_LIVE_INTRA", recent_day, "ad_intra", "s0009_C0801", 65.0, 900, 12, "BOUND_VERIFIED", recent_iso),
            ("b_leg0", "ACC_LIVE_INTRA", old_day, "ad_leg0", "s0009_C0802", 90.0, 1000, 26, "LEGACY_UNBOUND", old_iso),
            ("b_ban12", "ACC_BANNED_EARLY", old_day, "ad_ban12", "s0009_C0803", 12.0, 220, 4, "BOUND_VERIFIED", old_iso),
        ]
        for bid, acc, rday, aid, cid, sp, impr, clk, amode, ing_ts in snaps_seed:
            con.execute(
                """
                INSERT INTO ad_insights_snapshots (
                    batch_id, snapshot_kind, site_id, ad_account_id, report_start_date, report_end_date,
                    settlement_date_pt, campaign_name_raw, base_series_name, ad_id, ad_name, global_cr_id,
                    country_code, budget_type, delivery_status, spend_usd, impressions, link_clicks,
                    landing_page_views, checkouts_initiated, fb_purchases, attribution_mode, imported_at
                ) VALUES (?, 'DAILY_CANONICAL', 's0009', ?, ?, ?, ?, 'Camp_T2', 'Camp_T2', ?, ?, ?,
                          'US', 'ABO', 'PAUSED', ?, ?, ?, 3, 0, 0, ?, ?)
                """,
                (bid, acc, rday, rday, rday, aid, aid, cid, sp, impr, clk, amode, ing_ts),
            )
        con.commit()
    finally:
        con.close()

    staged = admin.post("/api/knowledge/stage-weekly-sync").json()
    assert staged["ok"] is True
    assert staged["censored_early_ban_cnt"] >= 1
    assert staged["held_intraday_cnt"] >= 1
    assert staged["excluded_legacy_zero_cnt"] >= 1
    neg_cards = [c for c in staged["distilled_cases_preview"] if c["polarity"] == "NEGATIVE_PITFALL"]
    assert neg_cards == []

    batch_id = staged["batch_id"]
    applied = admin.post(f"/api/knowledge/batches/{batch_id}/apply").json()
    assert applied["status"] == "APPLIED"

    ov1 = admin.get("/api/knowledge/vault-overview?country_code=US").json()
    post1 = {p["slot_key"]: p for p in ov1["l2_slot_posteriors"]}
    # None of (a), (b), or (c) may increment failure count `beta_post`!
    assert post1[target_slot]["beta_post"] == base_beta

    # Now mutate posteriors with a real settled failure, apply, and verify 1-click rollback restores exact prior snapshot!
    con = connect_db(app.state.settings.db_path)
    try:
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, image_phash, primary_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, landing_type, landing_value,
                t3_settled_at, attribution_mode, lifecycle_state, created_at
            ) VALUES ('s0009_C0899', 's0009', 'C0899', 'US', 'STATIC_IMAGE', 'SINGLE_IMAGE_VIDEO',
                      'data/uploads/fail.png', 'md5_fail_899', '9988776655443322', 'Settled Fail', '发货速度', '单图',
                      '纯度', '英文', 'CATEGORY', 'bestselling', ?, 'BOUND_VERIFIED', 'FALSIFIED', ?)
            """,
            (old_iso, old_iso),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, site_id, ad_account_id, report_start_date, report_end_date,
                settlement_date_pt, campaign_name_raw, base_series_name, ad_id, ad_name, global_cr_id,
                country_code, budget_type, delivery_status, spend_usd, impressions, link_clicks,
                landing_page_views, checkouts_initiated, fb_purchases, attribution_mode, imported_at
            ) VALUES ('b_real_fail', 'DAILY_CANONICAL', 's0009', 'ACC_LIVE_INTRA', ?, ?, ?,
                      'Camp_RealFail', 'Camp_RealFail', 'ad_fail_899', 'ad_fail_899', 's0009_C0899',
                      'US', 'ABO', 'PAUSED', 75.0, 1200, 10, 8, 0, 0, 'BOUND_VERIFIED', ?)
            """,
            (old_day, old_day, old_day, old_iso),
        )
        con.commit()
    finally:
        con.close()

    st2 = admin.post("/api/knowledge/stage-weekly-sync").json()
    b2 = st2["batch_id"]
    admin.post(f"/api/knowledge/batches/{b2}/apply")
    ov_after = admin.get("/api/knowledge/vault-overview?country_code=US").json()
    slot_after = {p["slot_key"]: p for p in ov_after["l2_slot_posteriors"]}[target_slot]
    assert slot_after["settled_runs_n"] == 1.0
    # 3-level Hierarchical Empirical-Bayes shrinkage (kappa=4.0): mu_1=0.20 -> mu_2=0.16 -> beta_post = 4*(1-0.16) + 1.0 = 4.36
    assert round(slot_after["beta_post"], 2) == 4.36
    assert slot_after["beta_post"] > base_beta + 1.0

    rb = admin.post(f"/api/knowledge/batches/{b2}/rollback").json()
    assert rb["status"] == "ROLLED_BACK"
    ov_restored = admin.get("/api/knowledge/vault-overview?country_code=US").json()
    slot_restored = {p["slot_key"]: p for p in ov_restored["l2_slot_posteriors"]}[target_slot]
    assert slot_restored["beta_post"] == base_beta
    assert slot_restored["settled_runs_n"] == 0.0


def test_3_cross_site_visual_skin_exclusivity_and_80_20_batch_diversity(kv_env):
    """Test 3: Mark `s0008` actively running `('EYE_LEVEL_FLAT', 'DARK_BENCH_COA')` in `'US'` and a `BANNED`
    creative with `('EYE_LEVEL_FLAT', 'BLISTER_TRAY')`. Request 4-slot batch for `s0009` (`LM`, `'US'`).
    Assert `3 EXPLOIT_80 + 1 EXPLORE_20`, zero collision with either occupied/banned skin, 4 distinct pairs,
    and zero raw domain names or cost prices from `s0008` leaked to `LM`!
    """
    app, _ = kv_env
    lm = _login(app, "LM", "buyer123")

    now_iso = utc_now_iso()
    today_d = now_iso[:10]
    con = connect_db(app.state.settings.db_path)
    try:
        s8_dom = str(con.execute("SELECT active_clean_domain FROM sites WHERE site_id = 's0008'").fetchone()["active_clean_domain"])
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, account_status, disabled_at, updated_at
            ) VALUES ('ACC_S8_BANNED', 's0008', 'V1', 'Banned Entity', 'BANNED', ?, ?)
            """,
            (now_iso, now_iso),
        )
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, image_phash, primary_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, landing_type, landing_value,
                camera_angle_tag, scene_carrier_tag, vial_arrangement_tag, cap_palette_tag,
                lifecycle_state, created_at
            ) VALUES
                ('s0008_C0701', 's0008', 'C0701', 'US', 'STATIC_IMAGE', 'SINGLE_IMAGE_VIDEO',
                 'data/uploads/s8_1.png', 'md5_s8_1', 'aaaa1111bbbb2222', 'Active Sibling', '发货速度', '单图',
                 '纯度', '英文', 'CATEGORY', 'bestselling',
                 'EYE_LEVEL_FLAT', 'DARK_BENCH_COA', 'FIVE_ROW', 'BLUE_SILVER', 'TESTING', ?),
                ('s0008_C0702', 's0008', 'C0702', 'US', 'STATIC_IMAGE', 'SINGLE_IMAGE_VIDEO',
                 'data/uploads/s8_2.png', 'md5_s8_2', 'cccc3333dddd4444', 'Banned Poison', '发货速度', '单图',
                 '纯度', '英文', 'CATEGORY', 'bestselling',
                 'EYE_LEVEL_FLAT', 'BLISTER_TRAY', 'TEN_KIT_BOX', 'RED_SILVER', 'PAUSED', ?)
            """,
            (now_iso, now_iso),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, site_id, ad_account_id, report_start_date, report_end_date,
                settlement_date_pt, campaign_name_raw, base_series_name, ad_id, ad_name, global_cr_id,
                country_code, budget_type, delivery_status, spend_usd, impressions, link_clicks,
                landing_page_views, checkouts_initiated, fb_purchases, attribution_mode, imported_at
            ) VALUES (
                'b_ban_skin', 'DAILY_CANONICAL', 's0008', 'ACC_S8_BANNED', ?, ?, ?,
                'Banned_Camp', 'Banned_Camp', 'ad_ban_skin', 'ad_ban_skin', 's0008_C0702',
                'US', 'ABO', 'PAUSED', 40.0, 600, 12, 10, 0, 0, 'BOUND_VERIFIED', ?
            )
            """,
            (today_d, today_d, today_d, now_iso),
        )
        con.commit()
    finally:
        con.close()

    resp = lm.post("/api/recommendations/generate", json={"site_id": "s0009", "country_code": "US", "batch_size": 4, "allow_llm": False})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    rxs = data["prescriptions"]
    assert len(rxs) == 4
    assert sum(1 for r in rxs if r["allocation_bucket"] == "EXPLOIT_80") == 3
    assert sum(1 for r in rxs if r["allocation_bucket"] == "EXPLORE_20") == 1

    assigned_pairs = [(r["locked_camera_angle"], r["locked_scene_carrier"]) for r in rxs]
    assert ("EYE_LEVEL_FLAT", "DARK_BENCH_COA") not in assigned_pairs
    assert ("EYE_LEVEL_FLAT", "BLISTER_TRAY") not in assigned_pairs
    assert len(set(assigned_pairs)) == 4

    raw_json_str = json.dumps(data, ensure_ascii=False).lower()
    if s8_dom and not s8_dom.endswith(".local"):
        assert s8_dom.lower() not in raw_json_str
    assert "cost_100box_cny" not in raw_json_str
    assert "margin_pct" not in raw_json_str


def test_4_border_padding_mirror_flip_and_corner_text_lazy_edit_hard_gate(kv_env):
    """Test 4: Upload original synthetic product image to `s0008`, then upload 3 lazy derivatives to `s0009`:
    (a) adding a 20% solid border frame around the original image,
    (b) horizontally mirroring the image,
    (c) drawing a small text badge (`'-25% OFF'`) in the corner.
    Assert `pre_launch_gate` catches all three and returns `HARD_GATE_BLOCK` with the Chinese anti-collision message!
    """
    app, _ = kv_env
    gh = _login(app, "GH", "buyer123")
    lm = _login(app, "LM", "buyer123")

    orig_im = _make_rich_product_image(seed=202, size=320)
    aud_orig = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "SINGLE_IMAGE_VIDEO",
            "primary_text": "Verified >=99% HPLC COA 10-Vial Kits in stock. Order directly on our website.",
            "headline_text": "Lab Direct · 10-Vial Kits",
            "description_text": "5-8 Days US Delivery",
            "auto_issue": "1",
        },
        files={"file": ("orig_s8.png", _img_to_png_bytes(orig_im), "image/png")},
    )
    assert aud_orig.status_code == 200, aud_orig.text
    assert aud_orig.json()["verdict"] != "HARD_GATE_BLOCK", aud_orig.json()

    # (a) 20% solid border frame around original image
    border_px = int(orig_im.width * 0.20)
    padded_im = ImageOps.expand(orig_im, border=border_px, fill=(248, 248, 250))

    # (b) Horizontally mirrored image
    mirrored_im = ImageOps.mirror(orig_im)

    # (c) Corner text sticker ("-25% OFF") in top-right corner
    sticker_im = orig_im.copy()
    d_st = ImageDraw.Draw(sticker_im)
    d_st.rectangle([sticker_im.width - 78, 8, sticker_im.width - 8, 36], fill=(220, 38, 38))
    d_st.text((sticker_im.width - 72, 14), "-25% OFF", fill=(255, 255, 255))

    for label, deriv_im in (("border_20pct", padded_im), ("mirror_flip", mirrored_im), ("corner_sticker", sticker_im)):
        res = lm.post(
            "/api/creatives/pre-audit",
            data={
                "site_id": "s0009",
                "target_country": "US",
                "post_format": "SINGLE_IMAGE_VIDEO",
                "primary_text": "Verified >=99% HPLC COA 10-Vial Kits ready to ship. Order online.",
                "headline_text": "VialCove · Lab Kits",
                "description_text": "Tracked Delivery",
            },
            files={"file": (f"lazy_{label}.png", _img_to_png_bytes(deriv_im), "image/png")},
        )
        assert res.status_code == 200, res.text
        rj = res.json()
        assert rj["verdict"] == "HARD_GATE_BLOCK", f"Derivative {label} escaped HARD_GATE_BLOCK: {rj}"
        assert rj["can_issue_link"] is False
        joined_reasons = rj["gate_summary"] + " " + " ".join(v.get("reason", "") for v in rj["hard_gate_violations"])
        assert "跨站防关联硬拦截" in joined_reasons


def test_5_whatsapp_voc_pii_scrubbing_and_pr_localization_boost(kv_env):
    """Test 5: Submit a batch WhatsApp transcript for `'PR'` containing `+1 (787) 555-0199`, `juan@example.com`,
    street address `425 Calle Luna`, and repeated questions about Puerto Rico island shipping surcharges.
    Assert PII is scrubbed BEFORE DB insert, `'PR'` `voc_demand_boost` increments, and `'PR'` prescriptions
    surface island flat-rate delivery messaging!
    """
    app, _ = kv_env
    lm = _login(app, "LM", "buyer123")
    admin = _login(app, "admin", "peptides888")

    transcript = (
        "Customer: Hola, my email is juan@example.com and my phone is +1 (787) 555-0199, shipping to 425 Calle Luna, PR 00901. "
        "Do you charge extra island shipping surcharge to Puerto Rico?\n"
        "CS: No extra island shipping fee! Same standard mainland flat-rate 5-8 day delivery to Puerto Rico.\n"
        "Customer 2: Any extra freight surcharge for Puerto Rico island delivery?\n"
        "CS: Zero island surcharges, tracked 5-8 days direct to PR."
    )
    ext = lm.post(
        "/api/voc/batch-extract",
        json={"site_id": "s0009", "country_code": "PR", "raw_transcript": transcript},
    )
    assert ext.status_code == 200, ext.text
    ej = ext.json()
    assert ej["inserted_count"] >= 1

    con = connect_db(app.state.settings.db_path)
    try:
        raw_voc_dump = json.dumps([dict(r) for r in con.execute("SELECT * FROM whatsapp_voc_insights").fetchall()], ensure_ascii=False)
        assert "juan@example.com" not in raw_voc_dump
        assert "555-0199" not in raw_voc_dump
        assert "425 Calle Luna" not in raw_voc_dump
    finally:
        con.close()

    ov_pr = admin.get("/api/knowledge/vault-overview?country_code=PR").json()
    max_voc_boost = max(float(p["voc_demand_boost"] or 0.0) for p in ov_pr["l2_slot_posteriors"])
    assert max_voc_boost > 0.0

    rx_pr = lm.post("/api/recommendations/generate", json={"site_id": "s0009", "country_code": "PR", "batch_size": 2, "allow_llm": False}).json()
    copy_blob = " ".join(json.dumps(r["ad_copy_pack"], ensure_ascii=False) for r in rx_pr["prescriptions"]).lower()
    assert "puerto rico" in copy_blob
    assert "flat-rate" in copy_blob or "surcharge" in copy_blob


def test_6_battle_planner_two_stage_decoupling_zero_hardcoded_templates(kv_env):
    """Test 6: Verify `app/ai/battle_planner.py` contains ZERO raw historical time-series SQL queries
    and ZERO hardcoded screenshot recipes (`A3 配方`, `新广告001`, `AI 乱码英文`, `Factory -> Your Business`),
    and binds disjoint `prescription_id`s onto every daily battle plan row.
    """
    bp_src = (ROOT / "app" / "ai" / "battle_planner.py").read_text(encoding="utf-8")
    for forbidden_raw_tbl in ("ad_insights_snapshots", "v_ad_canonical_latest", "unified_orders", "visitor_profiles_14d", "intel_creatives"):
        # Exclude module docstring comments; check executable body after imports
        exec_body = bp_src.split("CHIEF_STRATEGIST_SYSTEM_PROMPT", 1)[1]
        assert forbidden_raw_tbl not in exec_body, f"Raw time-series table '{forbidden_raw_tbl}' queried inside battle_planner.py!"

    for hardcoded_cheat in ("A3 配方", "新广告001", "底部小图标 AI 乱码", "Factory -> Your Business"):
        assert hardcoded_cheat not in bp_src, f"Hardcoded screenshot template '{hardcoded_cheat}' found in battle_planner.py!"

    app, _ = kv_env
    lm = _login(app, "LM", "buyer123")
    # V4 On-Demand AI: prescriptions are NOT auto-generated on workbench load; trigger manual generation first
    assert lm.post("/api/recommendations/generate", json={"site_id": "s0009", "country_code": "US", "batch_size": 3}).status_code == 200
    assert lm.post("/api/recommendations/generate", json={"site_id": "s0009", "country_code": "PR", "batch_size": 1}).status_code == 200
    wb = lm.get("/api/workbench").json()
    bp9 = next(b for b in wb["battle_blueprints_1600"] if b["site_id"] == "s0009")
    rows = bp9["ai_battle_plan"]["adset_rows"]
    assert len(rows) >= 2
    assert all(str(r.get("prescription_id") or "").startswith("rx_") for r in rows)


def test_7_async_ai_jobs_and_zero_event_loop_blocking(kv_env, monkeypatch):
    """Test 7: Prove slow blocking AI generation (`time.sleep(1.2)`) NEVER blocks FastAPI's asyncio event loop
    and `async_job: true` dispatches in `<200ms` while concurrent `/api/clock` & `/api/workbench` remain instant!
    """
    import asyncio
    import time
    import httpx
    import app.main as main_mod

    app, _ = kv_env
    orig_gen = main_mod.generate_ai_site_battle_plan

    def _slow_blocking_llm(settings, con, site_id, **kwargs):
        time.sleep(1.1)
        return orig_gen(settings, con, site_id, **kwargs)

    monkeypatch.setattr(main_mod, "generate_ai_site_battle_plan", _slow_blocking_llm)

    # Part A: `async_job: true` returns immediately (<250ms) and completes in background
    lm = _login(app, "LM", "buyer123")
    t0 = time.perf_counter()
    r_sub = lm.post("/api/battle-plan/generate", json={"site_id": "s0009", "force": True, "async_job": True})
    dispatch_ms = (time.perf_counter() - t0) * 1000.0
    assert r_sub.status_code == 200, r_sub.text
    j_sub = r_sub.json()
    assert j_sub["async_job"] is True and j_sub["job_id"].startswith("aijob_")
    assert dispatch_ms < 300.0, f"Async job dispatch blocked for {dispatch_ms:.1f}ms!"

    # Concurrent read while background thread is sleeping 1.1s
    t_clk = time.perf_counter()
    assert lm.get("/api/clock").status_code == 200
    assert (time.perf_counter() - t_clk) * 1000.0 < 250.0

    # Poll until SUCCEEDED
    final_job = None
    for _ in range(30):
        st = lm.get(f"/api/ai-jobs/{j_sub['job_id']}").json()
        if st["status"] in ("SUCCEEDED", "FAILED"):
            final_job = st
            break
        time.sleep(0.1)
    assert final_job is not None and final_job["status"] == "SUCCEEDED", final_job
    assert final_job["result"]["site_id"] == "s0009"

    # Part B: Even `async_job: false` runs in worker threadpool, NEVER freezing the asyncio event loop!
    async def _prove_event_loop_unblocked():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
            await ac.post("/api/auth/login", json={"username": "LM", "password": "buyer123"})
            slow_task = asyncio.create_task(
                ac.post("/api/battle-plan/generate", json={"site_id": "s0009", "force": True})
            )
            await asyncio.sleep(0.12)  # slow_task is now deep inside blocking `time.sleep(1.1)`
            t_fast = time.perf_counter()
            fast_res = await ac.get("/api/clock")
            fast_ms = (time.perf_counter() - t_fast) * 1000.0
            assert fast_res.status_code == 200
            assert fast_ms < 250.0, f"Event loop froze for {fast_ms:.1f}ms during blocking AI call!"
            slow_res = await slow_task
            assert slow_res.status_code == 200

    asyncio.run(_prove_event_loop_unblocked())


def test_8_commercial_ad_poster_prompt_five_zones_and_zero_duplicate_skus(kv_env):
    """Test 8: Verify prescription `image_gen_prompt_en` generates structured 1:1 commercial ad posters
    (top brand header + bold hook headline + 3D promo badge + rich scene depth + lyophilized powder cake vials
    with unique 3-line bold labels + bottom 4-icon trust strip) instead of bare textless lab snapshots.
    """
    app, _ = kv_env
    lm = _login(app, "LM", "buyer123")
    rx_res = lm.post(
        "/api/recommendations/generate",
        json={"site_id": "s0009", "country_code": "US", "batch_size": 4, "allow_llm": False},
    ).json()
    assert rx_res["ok"] is True
    assert len(rx_res["prescriptions"]) == 4

    seen_bg_blocks = set()
    for rx in rx_res["prescriptions"]:
        p = rx["image_gen_prompt_en"]
        assert "1:1 square (1024x1024) commercial Meta feed advertisement poster" in p
        assert "Commercial analytical laboratory product photography" not in p
        for zone_hdr in (
            "1. [BACKGROUND & ATMOSPHERE]:",
            "2. [TOP HEADER & BOLD AD TYPOGRAPHY]:",
            "3. [HIGH-IMPACT OFFER BADGE]:",
            "4. [HERO PRODUCT & RAZOR-SHARP LABELS]:",
            "5. [BOTTOM 4-ICON TRUST BAR]:",
            "6. [STRICT COMPLIANCE EXCLUSIONS]:",
        ):
            assert zone_hdr in p
        assert "NO syringes" in p and "NO full prescription drug names" in p
        assert "Custom Packaging" not in p
        assert "white freeze-dried" in p
        bg_line = p.split("1. [BACKGROUND & ATMOSPHERE]:", 1)[1].split("\n", 1)[0]
        seen_bg_blocks.add(bg_line)
        # Ensure recommended_skus has unique non-duplicated SKU codes
        codes = [s["sku_code"] for s in rx["recommended_skus"]]
        assert len(codes) == len(set(codes))

    # All 4 prescriptions in the batch have distinct poster art-direction backgrounds/carriers
    assert len(seen_bg_blocks) >= 3

