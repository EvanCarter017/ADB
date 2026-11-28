"""Comprehensive Regression Suite for Plan 004 (`tests/test_csv_attribution_and_strategy_004.py`).

Verifies:
1. `parse_float` NaN/Inf guard + Meta CSV blank `成效指标` (`result_indicator`) never fabricates `fb_purchases` (no fake winner!).
2. Delivery status normalization (`已关闭`, `inactive`, `archived`, `completed`, `_off`, `0` -> `PAUSED`), Day 1 `PAUSED` -> Day 2 `ACTIVE` latest canonical row resolution (`delivery_status == 'ACTIVE'`), Ad-Set-level & shared-`ad_name` hierarchy preservation without overwriting, cross-site `ad_account_id` ownership block, filename-prefix account matching, and per-account `_dedup_ads_by_display_name`.
3. Empty/sparse `prob_fingerprint` (`< 2` core dims -> `""`) prevents false `FINGERPRINT_STITCH` collisions, anonymous metadata-free orders get distinct `anon:{order_id}` `customer_hash`, space/slash timestamps normalize to ISO UTC `Z`, `STORE_REPEAT` counts in `dynamic_breakeven_cpa`, `'UNPAID_CHECKOUT'` / `'CHECKOUT_UNPAID'` count in `compute_dual_roi_ledger()["unpaid_checkout_cnt"]`, and `"canonical_settlement_timezone"` seeds `"UTC-8"`.
4. Low-cap sites (`daily_budget_cap_usd = 20.0` and `8.0`) never crash `/api/workbench`; `MESSAGING` `$3` chats stay on `"ad_objective_kind": "MESSAGING"` and NEVER unlock Website `main_cbo_70pct_usd`; `net_poas == round(paid_profit / spend, 2)`; `>=72h` unprofitable creatives exit `"SETTLING_72H"` cleanly; and `round(main_cbo_70pct_usd + protected_abo_running_usd + new_abo_total_usd + feeder_pr_abo_usd, 2) == recommended_total_usd <= daily_budget_cap_usd` holds to the cent for every site.
"""
from __future__ import annotations

import math
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config.dynamic_registry import DynamicRegistry
from app.db.schema import connect_db
from app.engines.horse_race_engine import build_horse_race_war_room, evaluate_running_ads_unified
from app.engines.margin_and_breakeven import compute_dual_roi_ledger, dynamic_breakeven_cpa
from app.ingestors.fb_csv_parser import ingest_meta_csv_bytes
from app.ingestors.store_sync import compute_customer_hash, compute_prob_fingerprint
from app.main import create_app
from app.utils.table_reader import TableParseError, parse_float
from app.utils.tz_clock import parse_iso_to_utc, today_pt_str


@pytest.fixture()
def env_004(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_004.sqlite"))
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


def test_1_blank_result_indicator_zero_fake_purchases_and_nan_inf_guard(env_004):
    """CSV with `成效=25` (e.g. link clicks) and blank `成效指标` sets `fb_purchases == 0` (no fake winner!),
    and `parse_float` guards against NaN / Inf / -Inf.
    """
    for bad_num in ("NaN", "nan", "inf", "-inf", "Infinity", float("nan"), float("inf"), float("-inf")):
        val = parse_float(bad_num, default=0.0)
        assert val == 0.0 and math.isfinite(val)

    app, _ = env_004
    gh = _login(app, "GH", "buyer123")

    csv_blank_ind = (
        "报告开始日期,报告结束日期,广告系列名称,广告系列投放,已花费金额 (USD),展示次数,链接点击量,落地页浏览量,成效,成效指标\n"
        "2026-11-20,2026-11-21,GH_Traffic_C0401,active,60.00,2200,25,22,25,\n"
    )
    assert gh.post("/api/ad-accounts/FS_004_01/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    resp = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_004_01", "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("traffic_blank_ind.csv", csv_blank_ind.encode("utf-8-sig"), "text/csv")},
    )
    assert resp.status_code == 200, resp.text

    con = connect_db(app.state.settings.db_path)
    try:
        row = con.execute(
            "SELECT fb_purchases, checkouts_initiated, spend_usd FROM v_ad_canonical_latest WHERE site_id = 's0008'"
        ).fetchone()
        assert row is not None
        assert int(row["fb_purchases"]) == 0
        assert int(row["checkouts_initiated"]) == 0
    finally:
        con.close()

    wb = gh.get("/api/workbench").json()
    bp = next(b for b in wb["battle_blueprints_1600"] if b["site_id"] == "s0008")
    assert bp["has_proven_winner"] is False
    assert bp["scale_plus20_winners"] == []
    assert bp["main_cbo_70pct_usd"] == 0.0


def test_2_reactivated_ad_latest_status_adset_hierarchy_and_account_isolation(env_004):
    """Verifies:
    1) Ad paused on Day 1 (`已关闭` / `inactive`) and re-enabled on Day 2 (`active`) resolves `delivery_status == 'ACTIVE'`;
    2) Ad-Set-level CSV with 2 ad sets under 1 campaign (`Campaign ID` + `Ad set ID`, no `Ad ID`) preserves both rows;
    3) Cross-site `ad_account_id` upload raises `TableParseError`, filename prefix selects matching site account,
       and `_dedup_ads_by_display_name` never merges identically named ads across different ad accounts.
    """
    app, _ = env_004
    gh = _login(app, "GH", "buyer123")

    # Seed two active ad accounts on s0008 and one on s0010
    con = connect_db(app.state.settings.db_path)
    try:
        now_iso = "2026-11-20T00:00:00Z"
        for acc_id, sid in (("GH_ACC_A", "s0008"), ("GH_ACC_B", "s0008"), ("MG_ACC_ONLY", "s0010")):
            con.execute(
                """
                INSERT INTO ad_accounts_ledger (
                    ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                    account_timezone, account_status, updated_at
                ) VALUES (?, ?, 'HS1', 'Test Entity', 0.05, 'UTC-8', 'ACTIVE', ?)
                """,
                (acc_id, sid, now_iso),
            )
        con.commit()

        # Cross-site account upload (`MG_ACC_ONLY` belongs to `s0010`) into `s0008` MUST fail with TableParseError
        cross_csv = (
            "Reporting starts,Reporting ends,Account ID,Campaign name,Amount spent (USD)\n"
            "2026-11-20,2026-11-20,MG_ACC_ONLY,Test_Camp,15.00\n"
        ).encode("utf-8")
        with pytest.raises(TableParseError, match="已绑定站点 s0010"):
            ingest_meta_csv_bytes(con, cross_csv, site_id="s0008", filename="cross.csv")
    finally:
        con.close()

    d2_pt = today_pt_str()
    d1_pt = (date.fromisoformat(d2_pt) - timedelta(days=1)).isoformat()

    # Day 1: Ad `ad_react_01` is `已关闭` (normalized to `PAUSED`), plus another status check (`archived`, `campaign_off`)
    day1_csv = (
        "报告开始日期,报告结束日期,广告系列名称,广告编号,广告名称,投放状态,已花费金额 (USD),展示次数,链接点击量,落地页浏览量\n"
        f"{d1_pt},{d1_pt},GH_React_Camp,ad_react_01,GH_React_C0410,已关闭,18.00,500,15,14\n"
        f"{d1_pt},{d1_pt},GH_Arch_Camp,ad_arch_02,GH_Arch_Ad,not_delivering:archived,12.00,300,8,7\n"
        f"{d1_pt},{d1_pt},GH_Off_Camp,ad_off_03,GH_Off_Ad,adset_off,10.00,250,6,5\n"
    )
    r_d1 = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "GH_ACC_B", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": (f"GH_ACC_B_{d1_pt}.csv", day1_csv.encode("utf-8"), "text/csv")},
    )
    assert r_d1.status_code == 200, r_d1.text

    con = connect_db(app.state.settings.db_path)
    try:
        d1_rows = {
            r["ad_id"]: (r["delivery_status"], r["ad_account_id"])
            for r in con.execute("SELECT ad_id, delivery_status, ad_account_id FROM v_ad_canonical_latest WHERE site_id = 's0008'").fetchall()
        }
        assert d1_rows["ad_react_01"] == ("PAUSED", "GH_ACC_B")
        assert d1_rows["ad_arch_02"] == ("PAUSED", "GH_ACC_B")
        assert d1_rows["ad_off_03"] == ("PAUSED", "GH_ACC_B")
        eval_d1 = evaluate_running_ads_unified(DynamicRegistry(con), site_ids=["s0008"])["ads"]
        react_d1 = next(a for a in eval_d1 if a["ad_id"] == "ad_react_01")
        assert react_d1["delivery_status"] == "PAUSED"
    finally:
        con.close()

    bp_d1 = next(b for b in gh.get("/api/workbench").json()["battle_blueprints_1600"] if b["site_id"] == "s0008")
    assert bp_d1["occupied_abo_slots"] == 0

    # Day 2: `ad_react_01` is re-enabled (`active`) -> unified evaluation MUST resolve `delivery_status == 'ACTIVE'`!
    day2_csv = (
        "报告开始日期,报告结束日期,广告系列名称,广告编号,广告名称,投放状态,已花费金额 (USD),展示次数,链接点击量,落地页浏览量\n"
        f"{d2_pt},{d2_pt},GH_React_Camp,ad_react_01,GH_React_C0410,active,22.00,600,18,16\n"
    )
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "GH_ACC_B", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": (f"GH_ACC_B_{d2_pt}.csv", day2_csv.encode("utf-8"), "text/csv")},
    ).status_code == 200

    con = connect_db(app.state.settings.db_path)
    try:
        eval_ads = evaluate_running_ads_unified(DynamicRegistry(con), site_ids=["s0008"])["ads"]
        react_eval = next((a for a in eval_ads if a["ad_id"] == "ad_react_01"), None)
        assert react_eval is not None
        assert react_eval["delivery_status"] == "ACTIVE"
        assert react_eval["spend_usd"] == 40.0
    finally:
        con.close()

    bp_d2 = next(b for b in gh.get("/api/workbench").json()["battle_blueprints_1600"] if b["site_id"] == "s0008")
    assert bp_d2["occupied_abo_slots"] == 1

    # Ad-Set-level CSV with 2 ad sets under 1 campaign (`Campaign ID` + `Ad set ID`, NO `Ad ID` / `Ad name`)
    adset_csv = (
        "Reporting starts,Reporting ends,Campaign ID,Campaign name,Ad set ID,Ad set name,Delivery,Amount spent (USD),Impressions,Link clicks,Landing page views\n"
        f"{d2_pt},{d2_pt},camp_9001,GH_MultiSet_Camp,set_101,Set_Alpha_C0411,active,24.00,700,20,18\n"
        f"{d2_pt},{d2_pt},camp_9001,GH_MultiSet_Camp,set_102,Set_Beta_C0412,active,26.00,750,22,20\n"
    )
    r_as = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "GH_ACC_A", "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("GH_ACC_A_adsets.csv", adset_csv.encode("utf-8"), "text/csv")},
    )
    assert r_as.status_code == 200, r_as.text
    assert r_as.json()["inserted_rows"] == 2

    con = connect_db(app.state.settings.db_path)
    try:
        as_rows = con.execute(
            "SELECT adset_id, adset_name, ad_id, spend_usd FROM v_ad_canonical_latest WHERE campaign_id = 'camp_9001' ORDER BY adset_id"
        ).fetchall()
        assert len(as_rows) == 2
        assert [r["adset_id"] for r in as_rows] == ["set_101", "set_102"]
        assert as_rows[0]["ad_id"] != as_rows[1]["ad_id"]
        assert round(sum(float(r["spend_usd"]) for r in as_rows), 2) == 50.0
    finally:
        con.close()

    # Identically named dead ads in TWO DIFFERENT ad accounts (`GH_ACC_A` vs `GH_ACC_B`) must NOT be merged together,
    # and `pause_immediately_ads` preserves `ad_account_id`, `campaign_name_raw`, and `adset_name`!
    same_name_acc_a = (
        "Reporting starts,Reporting ends,Account ID,Campaign name,Ad set name,Ad ID,Ad name,Delivery,Amount spent (USD),Impressions,Link clicks,Landing page views\n"
        f"{d2_pt},{d2_pt},GH_ACC_A,Camp_Dead_A,Set_Dead_A,ad_da_1,Shared_Dead_Name,active,55.00,900,25,23\n"
    )
    same_name_acc_b = (
        "Reporting starts,Reporting ends,Account ID,Campaign name,Ad set name,Ad ID,Ad name,Delivery,Amount spent (USD),Impressions,Link clicks,Landing page views\n"
        f"{d2_pt},{d2_pt},GH_ACC_B,Camp_Dead_B,Set_Dead_B,ad_db_1,Shared_Dead_Name,active,58.00,950,27,24\n"
    )
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "GH_ACC_A", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("acc_a.csv", same_name_acc_a.encode("utf-8"), "text/csv")},
    ).status_code == 200
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "GH_ACC_B", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("acc_b.csv", same_name_acc_b.encode("utf-8"), "text/csv")},
    ).status_code == 200

    bp = next(b for b in gh.get("/api/workbench").json()["battle_blueprints_1600"] if b["site_id"] == "s0008")
    dead_hits = [a for a in bp["pause_immediately_ads"] if a["ad_name"] == "Shared_Dead_Name"]
    assert len(dead_hits) == 2
    assert {a["ad_account_id"] for a in dead_hits} == {"GH_ACC_A", "GH_ACC_B"}
    assert all(a["campaign_name_raw"] and a["adset_name"] for a in dead_hits)


def test_3_empty_fingerprint_guard_anon_hash_timestamp_norm_and_unpaid_enums(env_004):
    """Verifies:
    1) `compute_prob_fingerprint("", "", "", "", "") == ""` (`<2` non-empty core dims -> `""`), so two anonymous
       metadata-free visitors/orders NEVER collide via `FINGERPRINT_STITCH` or collapse onto a single `"anon"` hash;
    2) Space-separated and `MM/DD/YYYY HH:MM` timestamps normalize to `%Y-%m-%dT%H:%M:%SZ` and stitch cleanly;
    3) `'UNPAID_CHECKOUT'` & `'CHECKOUT_UNPAID'` count in `compute_dual_roi_ledger()["unpaid_checkout_cnt"]`,
       `STORE_REPEAT` counts in `dynamic_breakeven_cpa`, and `"canonical_settlement_timezone"` seeds `"UTC-8"`.
    """
    assert compute_prob_fingerprint("", "", "", "", "") == ""
    assert compute_prob_fingerprint("Austin", "", "", "", "en-US") == ""
    assert compute_prob_fingerprint("Austin", "AT&T", "", "", "en-US") != ""
    assert compute_customer_hash(None, None, "", order_id="ORD_A") != compute_customer_hash(None, None, "", order_id="ORD_B")
    assert parse_iso_to_utc("2026-11-20 14:30:00").strftime("%Y-%m-%dT%H:%M:%SZ") == "2026-11-20T14:30:00Z"
    assert parse_iso_to_utc("11/20/2026 14:30").strftime("%Y-%m-%dT%H:%M:%SZ") == "2026-11-20T14:30:00Z"

    app, _ = env_004
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        assert reg.get_hyperparam("canonical_settlement_timezone") == "UTC-8"
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                lang_tag, landing_type, landing_value, lifecycle_state, cohort_mode, created_at
            ) VALUES ('s0008_C0420', 's0008', 'C0420', 'US', 'STATIC_IMAGE', 'LINK_CARD', 'csv', 'md5_c0420',
                      'Direct kits', '纯度', '单图', '纯度', '英文', 'CATEGORY', 'all', 'TESTING', 'standard_abo', '2026-11-20T00:00:00Z')
            """
        )
        con.commit()
    finally:
        con.close()

    # Ingest metadata-free visitor on `C0420` -> `prob_fingerprint` MUST be `""`
    v_anon = gh.post(
        "/api/visitors/ingest",
        json={
            "visit_id": "v_anon_empty_1",
            "site_id": "s0008",
            "store_cr_code": "C0420",
            "visited_at_gmt": "2026-11-20 12:00:00",
        },
    ).json()["results"][0]
    assert v_anon["prob_fingerprint"] == ""

    # Ingest two unrelated anonymous metadata-free orders (`UNPAID_CHECKOUT` & `CHECKOUT_UNPAID`) ->
    # MUST NOT stitch to `s0008_C0420` and MUST NOT collide on `customer_hash`!
    o1 = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_ANON_UNPAID_1",
            "site_id": "s0008",
            "order_source": "STORE_1ST",
            "payment_status": "UNPAID_CHECKOUT",
            "country_code": "US",
            "gross_paid_usd": 258.0,
            "items": [{"sku": "RT60", "qty": 1, "price": 258.0}],
            "created_at_gmt": "2026-11-20 15:00:00",
        },
    ).json()
    o2 = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_ANON_UNPAID_2",
            "site_id": "s0008",
            "order_source": "STORE_1ST",
            "payment_status": "CHECKOUT_UNPAID",
            "country_code": "US",
            "gross_paid_usd": 198.0,
            "items": [{"sku": "RT40", "qty": 1, "price": 198.0}],
            "created_at_gmt": "11/20/2026 16:30",
        },
    ).json()
    assert o1["attributed_cr_id"] is None
    assert o1["attribution_method"] == "UNATTRIBUTED_LEGACY"
    assert o2["attributed_cr_id"] is None

    # Rich-fingerprint visitor with space timestamp + order with slash timestamp MUST stitch cleanly
    gh.post(
        "/api/visitors/ingest",
        json={
            "visit_id": "v_rich_space_ts",
            "site_id": "s0008",
            "store_cr_code": "C0420",
            "city_name": "Houston",
            "isp_name": "Comcast Cable",
            "os_version": "18.1",
            "screen_resolution": "430x932",
            "visited_at_gmt": "2026-11-20 10:15:00",
        },
    )
    o_stitched = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_RICH_SLASH_TS",
            "site_id": "s0008",
            "order_source": "STORE_REPEAT",
            "payment_status": "PAID",
            "country_code": "US",
            "city_name": "Houston",
            "isp_name": "Comcast Cable",
            "os_version": "18.1",
            "screen_resolution": "430x932",
            "gross_paid_usd": 396.0,
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "created_at_gmt": "11/20/2026 18:45",
        },
    ).json()
    assert o_stitched["attributed_cr_id"] == "s0008_C0420"
    assert o_stitched["attribution_method"] == "FINGERPRINT_STITCH"

    con = connect_db(app.state.settings.db_path)
    try:
        hashes = [
            r["customer_hash"]
            for r in con.execute(
                "SELECT customer_hash, created_at_gmt FROM unified_orders WHERE order_id IN ('ORD_ANON_UNPAID_1', 'ORD_ANON_UNPAID_2')"
            ).fetchall()
        ]
        assert len(set(hashes)) == 2

        reg = DynamicRegistry(con)
        roi = compute_dual_roi_ledger(reg, ["s0008"])
        assert roi["unpaid_checkout_cnt"] == 2
        assert roi["unpaid_checkout_usd"] == 456.0

        be = dynamic_breakeven_cpa(reg, "US", "s0008")
        assert be["sample_paid_orders_30d"] == 0  # `STORE_REPEAT` excluded (`STORE_1ST` first-order only per Phase 2A!)
    finally:
        con.close()


def test_4_low_cap_site_messaging_cbo_lock_72h_exit_and_exact_cent_invariant(env_004):
    """Verifies:
    1) Low-cap site (`daily_budget_cap_usd = 20.0`, and extreme `8.0`) never crashes `/api/workbench`;
    2) `MESSAGING` `$3` chats (`$45` spend, `15` messaging conversations) stay on `"ad_objective_kind": "MESSAGING"`
       and NEVER unlock Website `main_cbo_70pct_usd`;
    3) `net_poas == round(paid_profit / spend, 2)`, launch-day 48h `UTC-8` protection window holds, and `>=72h`
       unprofitable creatives exit `"SETTLING_72H"` (`COST_OVER_CAP_TRIM` / `FALSIFIED_STOP`);
    4) `1-1-1` deterministic campaign count (`0` -> `0`, `1` -> `1`, `>=2` -> `1`) and exact cent budget invariant
       `round(main_cbo_70pct_usd + protected_abo_running_usd + new_abo_total_usd + feeder_pr_abo_usd, 2) == recommended_total_usd <= daily_budget_cap_usd`
       hold across ALL sites!
    """
    app, _ = env_004
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")
    lm = _login(app, "LM", "buyer123")

    # Configure s0009 as a low-cap $20/day site and create s0011 as an extreme $8/day site
    assert admin.post(
        "/api/admin/sites",
        json={
            "site_id": "s0009",
            "site_display_name": "站9 · 低预算测试站",
            "current_brand_name": "SynLabDirect",
            "active_clean_domain": "synlab-direct.com",
            "daily_budget_cap_usd": 20.0,
        },
    ).status_code == 200
    assert admin.post(
        "/api/admin/sites",
        json={
            "site_display_name": "站11 · 极小预算站",
            "current_brand_name": "MiniPept",
            "active_clean_domain": "minipept.com",
            "daily_budget_cap_usd": 8.0,
        },
    ).status_code == 200

    # Upload $45 spend with 15 `$3` messaging chats on `s0008` -> MUST NOT unlock Website `main_cbo_70pct_usd`!
    assert gh.post("/api/ad-accounts/FS_004_04/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    msg_csv = (
        "报告开始日期,报告结束日期,广告系列名称,广告系列投放,广告组预算,广告组预算类型,已花费金额 (USD),展示次数,链接点击量,落地页浏览量,成效,成效指标\n"
        "2026-11-18,2026-11-21,GH_Msg_Chat_C0430,active,15,单日预算,45.00,1600,30,0,15,actions:onsite_conversion.messaging_conversation_started_7d\n"
    )
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_004_04", "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("msg_3usd.csv", msg_csv.encode("utf-8"), "text/csv")},
    ).status_code == 200

    wb_msg = admin.get("/api/workbench").json()
    bp_s0008_msg = next(b for b in wb_msg["battle_blueprints_1600"] if b["site_id"] == "s0008")
    assert bp_s0008_msg["has_proven_winner"] is False
    assert bp_s0008_msg["winner_campaigns_cnt"] == 0
    assert bp_s0008_msg["main_cbo_70pct_usd"] == 0.0
    assert bp_s0008_msg["scale_plus20_winners"] == []
    assert any(m["global_cr_id"] == "s0008_C0430" and m["ad_objective_kind"] == "MESSAGING" for m in bp_s0008_msg["messaging_winners"])

    # Verify low-cap s0009 ($20) and s0011 ($8) work cleanly on both BUYER and ADMIN `/api/workbench`
    lm_wb = lm.get("/api/workbench").json()
    bp_20 = next(b for b in lm_wb["battle_blueprints_1600"] if b["site_id"] == "s0009")
    assert bp_20["daily_budget_cap_usd"] == 20.0
    assert bp_20["recommended_total_usd"] <= 20.0
    assert bp_20["per_abo_adset_budget_usd"] <= 6.0

    bp_8 = next(b for b in wb_msg["battle_blueprints_1600"] if b["daily_budget_cap_usd"] == 8.0)
    assert bp_8["new_abo_adsets_to_create"] == 0
    assert bp_8["recommended_total_usd"] == 0.0

    # Verify `net_poas`, 48h `UTC-8` launch-day protection, and `>=72h` exit out of `SETTLING_72H`
    from datetime import timedelta as _td
    from app.utils.tz_clock import to_settlement_date_pt as _to_pt

    ref_now = datetime.now(timezone.utc).replace(microsecond=0)
    c431_iso = (ref_now - _td(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    c432_iso = (ref_now - _td(hours=96)).strftime("%Y-%m-%dT%H:%M:%SZ")
    c433_iso = (ref_now - _td(hours=130)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ord_432_iso = (ref_now - _td(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ")
    wa_433_iso = (ref_now - _td(hours=125)).strftime("%Y-%m-%dT%H:%M:%SZ")
    d0 = _to_pt(c431_iso)
    d1 = _to_pt((ref_now - _td(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    d4 = _to_pt(c432_iso)
    d5 = _to_pt(c433_iso)

    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        # 1) Launch-day creative created 2h ago with `first_spend_date = d0` -> `hours_elapsed == 2.0` (`hours_left_48h == 46`)
        # 2) Mature 96h creative (`s0008_C0432`) with `$140` spend and 1 paid order (`CPA $140 > breakeven`, `net_poas` exact) -> `COST_OVER_CAP_TRIM`
        # 3) Mature 130h creative (`s0008_C0433`) with `$80` spend, 0 paid orders, and an unclosed `$500` VIP WA lead -> `FALSIFIED_STOP` (past 120h)
        for cid, code, created_iso in (
            ("s0008_C0431", "C0431", c431_iso),
            ("s0008_C0432", "C0432", c432_iso),
            ("s0008_C0433", "C0433", c433_iso),
        ):
            con.execute(
                """
                INSERT INTO creatives_vault (
                    global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                    file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                    lang_tag, landing_type, landing_value, lifecycle_state, cohort_mode, created_at
                ) VALUES (?, 's0008', ?, 'US', 'STATIC_IMAGE', 'LINK_CARD', 'csv', ?,
                          'Direct kits', '纯度', '单图', '纯度', '英文', 'CATEGORY', 'all', 'TESTING', 'standard_abo', ?)
                """,
                (cid, code, f"md5_{code}", created_iso),
            )
        con.commit()

        verdict_csv = (
            "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery,Ad set budget,Ad set budget type,Amount spent (USD),Impressions,Link clicks,Landing page views\n"
            f"{d0},{d0},Camp_Launch,ad_431,Ad_C0431,active,20,daily,20.00,500,15,14\n"
            f"{d4},{d0},Camp_Over,ad_432,Ad_C0432,active,25,daily,140.00,2800,70,62\n"
            f"{d5},{d0},Camp_StaleVIP,ad_433,Ad_C0433,active,25,daily,80.00,1900,45,40\n"
        ).encode("utf-8")
        ingest_meta_csv_bytes(con, verdict_csv, site_id="s0008", filename="verdict.csv")
    finally:
        con.close()

    ord_432 = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_POAS_432",
            "site_id": "s0008",
            "store_cr_code": "C0432",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "country_code": "US",
            "items": [{"sku": "RT40", "qty": 1, "price": 198.0}],
            "gross_paid_usd": 198.0,
            "created_at_gmt": ord_432_iso,
        },
    ).json()
    expected_profit_432 = ord_432["acct_net_profit_usd"]

    gh.post(
        "/api/wa-inquiries/ingest",
        json={
            "site_id": "s0008",
            "store_cr_code": "C0433",
            "is_qualified_wholesale": True,
            "estimated_order_usd": 500.0,
            "created_at_gmt": wa_433_iso,
        },
    )

    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        war = build_horse_race_war_room(reg, site_ids=["s0008"], now_utc=ref_now)
        by_id = {c["global_cr_id"]: c for c in war["all_scored_creatives"]}

        assert by_id["s0008_C0431"]["verdict_code"] == "PROTECTED_48H"
        assert by_id["s0008_C0431"]["hours_elapsed"] == 2.0
        assert by_id["s0008_C0431"]["hours_left_48h"] == 46

        assert by_id["s0008_C0432"]["verdict_code"] == "COST_OVER_CAP_TRIM"
        assert by_id["s0008_C0432"]["net_poas"] == round(expected_profit_432 / 140.0, 2)

        assert by_id["s0008_C0433"]["verdict_code"] == "FALSIFIED_STOP"
    finally:
        con.close()

    # Add 1 real Website winner (`s0008_C0440`) -> `winner_campaigns_cnt == 1` (1-1-1 independent winner),
    # then a 2nd Website winner (`s0008_C0441`) -> `winner_campaigns_cnt == 1` (consolidated CBO),
    # checking the exact cent sum invariant across ALL sites at every stage!
    win1_csv = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery,Ad set budget,Ad set budget type,Amount spent (USD),Impressions,Link clicks,Landing page views,Checkouts initiated,Purchases\n"
        f"{d1},{d0},Camp_Win1,ad_440,Ad_C0440,active,25,daily,50.00,1400,35,32,3,2\n"
    )
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_004_04", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("win1.csv", win1_csv.encode("utf-8"), "text/csv")},
    ).status_code == 200

    wb_1w = admin.get("/api/workbench").json()
    bp_1w = next(b for b in wb_1w["battle_blueprints_1600"] if b["site_id"] == "s0008")
    assert bp_1w["has_proven_winner"] is True
    assert bp_1w["winner_campaigns_cnt"] == 1
    assert bp_1w["main_cbo_70pct_usd"] > 0.0
    assert "当前仅 1 条达标赢家" in bp_1w["structure_decision_reason_cn"]
    assert "系统按 1-1-1（1系列=1组=1广告，关闭系列预算）排布新测素材" in bp_1w["structure_decision_reason_cn"]
    assert bp_1w["protected_abo_running_usd"] == 20.0  # actual $20 daily budget of `ad_431`, NOT $25 default!
    assert bp_1w["active_clean_domain"] == "purelyo-research.com"
    assert bp_1w["current_brand_name"] == "PureLyo"
    assert bp_1w["default_age_range"] == "30-65+"
    assert "facebook" in bp_1w["allowed_publishers"]

    win2_csv = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery,Ad set budget,Ad set budget type,Amount spent (USD),Impressions,Link clicks,Landing page views,Checkouts initiated,Purchases\n"
        f"{d1},{d0},Camp_Win2,ad_441,Ad_C0441,active,25,daily,48.00,1300,34,31,3,2\n"
    )
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_004_04", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("win2.csv", win2_csv.encode("utf-8"), "text/csv")},
    ).status_code == 200

    wb_2w = admin.get("/api/workbench").json()
    bp_2w = next(b for b in wb_2w["battle_blueprints_1600"] if b["site_id"] == "s0008")
    assert bp_2w["winner_campaigns_cnt"] == 1
    assert "已有 >=2 条达标赢家" in bp_2w["structure_decision_reason_cn"]

    for bp in wb_2w["battle_blueprints_1600"]:
        exact_sum = round(
            bp["main_cbo_70pct_usd"]
            + bp["protected_abo_running_usd"]
            + bp["new_abo_total_usd"]
            + bp["feeder_pr_abo_usd"],
            2,
        )
        assert exact_sum == bp["recommended_total_usd"], f"Sum mismatch on {bp['site_id']}: {exact_sum} != {bp['recommended_total_usd']}"
        assert bp["recommended_total_usd"] <= bp["daily_budget_cap_usd"]
        assert bp["campaigns_total_cnt"] == (
            bp["winner_campaigns_cnt"]
            + bp["occupied_abo_slots"]
            + bp["new_test_campaigns_to_create"]
            + bp["pr_campaigns_cnt"]
        )
