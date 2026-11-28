"""Automated Verification Suite for Non-Operable Asset Circuit-Breaker & `LEGACY_UNBOUND` 80/20 Isolation
(`tests/test_operability_and_legacy_isolation.py`).

Covers all 6 refactor phases:
- Test 1: Dead-Account Action Suppression & Dead-Account Winner Resurrection (`BANNED` / `LEGACY_READONLY`).
- Test 2: Mid-Day Ban Commitment Exemption (`EXEMPT_ASSET_DEAD`) & RBAC isolation.
- Test 3: `LEGACY_UNBOUND` 80/20 Split (`三用三不用`: watermarks, positive seeds, gateway baselines,
  `LEGACY_UNVERIFIED_POTENTIAL` protection, `NULL` probe metrics excluded from averages, `0` `empirical_n` in rubric calibrator).
- Test 4: Stale/Stopped Campaign Archiving (`已停投归档`), Retroactive `POST /api/admin/reconcile-legacy-state`,
  and Phase 5 LLM Prompt Guardrails & serialized record metadata.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.periodic_reporter import LLM_OPERABILITY_AND_LEGACY_GUARDRAILS_CN
from app.ai.review_hub import _assemble_mounted_context, _build_strategist_prompts
from app.config.dynamic_registry import DynamicRegistry, is_asset_operable
from app.db.schema import connect_db
from app.engines.rubric_calibrator import run_weekly_rubric_calibration
from app.main import create_app


@pytest.fixture()
def iso_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_operability_legacy.sqlite"))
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


def test_1_dead_account_action_suppression_and_winner_resurrection(iso_env):
    """Test 1: Import a CSV with 1 winning ad ($35.65 CPA, 2 purchases) and losing ads ($173.47 CPA)
    under an account with `account_status = 'BANNED'`. Assert `/api/me/cockpit` active execution list
    contains 0 pause/budget-edit commands for that account, while the Dead-Account Resurrection panel
    surfaces the $35.65 winner as a remake candidate for active sites.
    """
    app, _ = iso_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    assert is_asset_operable("ACTIVE", "ACTIVE") is True
    assert is_asset_operable("PAUSED_OPERABLE", "WARMING") is True
    assert is_asset_operable("BANNED", "ACTIVE") is False
    assert is_asset_operable("LEGACY_READONLY", "ACTIVE") is False
    assert is_asset_operable("ACTIVE", "RETIRED_LEGACY") is False

    # Register `DEAD_BM_01` on s0008 and mark it `BANNED`
    r_st = gh.post(
        "/api/ad-accounts/DEAD_BM_01/status",
        json={"account_status": "BANNED", "site_id": "s0008", "status_reason": "历史封户测试"},
    )
    assert r_st.status_code == 200, r_st.text
    assert r_st.json()["is_operable"] is False

    csv_dead = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery status,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Purchases\n"
        "2026-11-20,2026-11-20,GH_WIN_SERIES,ad_dead_win,Dead_Win_3565,ACTIVE,US,71.30,1800,62,54,2\n"
        "2026-11-20,2026-11-20,GH_LOSE_HIGH_CPA,ad_dead_lose1,Dead_Lose_17347,ACTIVE,US,173.47,3100,85,72,1\n"
        "2026-11-20,2026-11-20,GH_LOSE_ZERO,ad_dead_lose0,Dead_Lose_Zero,ACTIVE,US,92.00,1900,45,38,0\n"
    ).encode("utf-8")

    up = gh.post(
        "/api/csv/upload",
        data={
            "site_id": "s0008",
            "ad_account_id": "DEAD_BM_01",
            "snapshot_kind": "DAILY_CANONICAL",
            "attribution_mode": "LEGACY_UNBOUND",
            "account_status": "BANNED",
        },
        files={"file": ("dead_bm.csv", csv_dead, "text/csv")},
    )
    assert up.status_code == 200, up.text

    # 1. Buyer Cockpit active execution queue MUST have 0 commands for `DEAD_BM_01`
    cp = gh.get("/api/me/cockpit?range=30d_pt").json()
    dead_in_active = [a for a in cp["active_campaign_actions"] if a["ad_account_id"] == "DEAD_BM_01"]
    assert dead_in_active == []

    # 2. Today's 16:00 Battle Blueprint on s0008 MUST have 0 pause/scale/trim commands for `DEAD_BM_01`
    bp_s0008 = next(b for b in cp["battle_blueprints_1600"] if b["site_id"] == "s0008")
    assert bp_s0008["pause_immediately_ads"] == []
    assert bp_s0008["scale_plus20_winners"] == []
    assert bp_s0008["cost_over_cap_ads"] == []
    assert bp_s0008["main_cbo_70pct_usd"] == 0.0

    # 3. Dead-Account Winner Resurrection panel surfaces ONLY the $35.65 CPA (2 purchases) winner with exact Chinese copy
    resurrections = cp["dead_account_resurrections"]
    assert len(resurrections) == 1
    win_card = resurrections[0]
    assert win_card["ad_account_id"] == "DEAD_BM_01"
    assert win_card["realized_cpa_usd"] == 35.65
    assert win_card["paid_orders_cnt"] == 2
    assert "原账户【DEAD_BM_01】已处于不可操作状态" in win_card["resurrection_copy_cn"]
    assert "$35.65 CPA（2 单）" in win_card["resurrection_copy_cn"]
    assert "绑定新站 Cxxxx 探针重新上刊测试" in win_card["resurrection_copy_cn"]

    # 4. Admin Overview `top3_must_do` also contains 0 dead-account commands, while Dual-ROI counts sunk burn
    ov = admin.get("/api/admin/overview-charts?days=14").json()
    assert all(m.get("ad_account_id") != "DEAD_BM_01" for m in ov["top3_must_do"])
    assert ov["dual_roi_ledger"]["active_csv_spend_usd"] == 0.0
    assert ov["dual_roi_ledger"]["dead_csv_spend_usd"] == pytest.approx(336.77, abs=0.02)
    assert ov["dual_roi_ledger"]["true_full_ad_burn_usd"] > 336.77


def test_2_mid_day_ban_commitment_exemption_and_rbac(iso_env):
    """Test 2: Create a morning stop-loss commitment on an `ACTIVE` account, then call
    `POST /api/ad-accounts/{id}/status` to set `account_status = 'BANNED'`. Assert the commitment
    automatically flips to `EXEMPT_ASSET_DEAD` and the buyer's daily fulfillment percentage is not penalized.
    """
    app, _ = iso_env
    gh = _login(app, "GH", "buyer123")
    lm = _login(app, "LM", "buyer123")
    tech = _login(app, "tech", "tech888")

    # Ensure two ACTIVE accounts on s0008
    assert gh.post("/api/ad-accounts/ACT_LIVE_01/status", json={"account_status": "ACTIVE", "site_id": "s0008"}).status_code == 200
    assert gh.post("/api/ad-accounts/ACT_SOON_DEAD/status", json={"account_status": "ACTIVE", "site_id": "s0008"}).status_code == 200

    pkey = gh.get("/api/clock").json()["pt_date"]

    # Add 1 commitment on ACT_LIVE_01 (and complete it) + 1 stop-loss commitment on ACT_SOON_DEAD (left pending)
    c1 = gh.post(
        "/api/reports/commitments",
        json={
            "period_key": pkey,
            "ad_account_id": "ACT_LIVE_01",
            "site_id": "s0008",
            "commitment_id": "c_live_done",
            "text": "00:15 PT 给活户 ACT_LIVE_01 上新 2 组 ABO 测试",
        },
    ).json()
    c2 = gh.post(
        "/api/reports/commitments",
        json={
            "period_key": pkey,
            "ad_account_id": "ACT_SOON_DEAD",
            "site_id": "s0008",
            "commitment_id": "c_morning_stoploss",
            "text": "00:15 PT 在账户 ACT_SOON_DEAD 关停超支广告组",
        },
    ).json()
    rpt_id = c2["report_id"]
    done_idx = next(i for i, a in enumerate(c2["action_commitments"]) if a["id"] == "c_live_done")
    chk_res = gh.post(f"/api/reports/{rpt_id}/check-action", json={"action_index": done_idx, "done": True}).json()
    # Before ban: 1 of 2 commitments (or 1 of N) fulfilled -> < 1.0
    assert chk_res["fulfillment_rate"] < 1.0

    # RBAC checks: TECH -> 403; cross-site buyer LM (s0009) -> 403 on s0008 account!
    assert tech.post("/api/ad-accounts/ACT_SOON_DEAD/status", json={"account_status": "BANNED"}).status_code == 403
    assert lm.post("/api/ad-accounts/ACT_SOON_DEAD/status", json={"account_status": "BANNED"}).status_code == 403

    # Mid-day ban by assigned buyer GH!
    ban_res = gh.post(
        "/api/ad-accounts/ACT_SOON_DEAD/status",
        json={"account_status": "BANNED", "status_reason": "盘中BM封停"},
    )
    assert ban_res.status_code == 200, ban_res.text
    assert ban_res.json()["exempted_commitments_count"] >= 1

    # Verify commitment flipped to `EXEMPT_ASSET_DEAD` and fulfillment_rate is NOT penalized by it!
    rpts = gh.get("/api/reports/list?report_type=DAILY").json()["reports"]
    today_rpt = next(r for r in rpts if r["report_id"] == rpt_id)
    acts_after = {a["id"]: a for a in today_rpt["action_commitments"]}
    assert acts_after["c_morning_stoploss"]["resolution_status"] == "EXEMPT_ASSET_DEAD"
    assert "自动豁免" in (acts_after["c_morning_stoploss"]["exempt_reason"] or "")

    # Mark any remaining live auto-generated commitment done and verify 100% (1.0) fulfillment despite uncompleted dead-account item
    for idx, item in enumerate(today_rpt["action_commitments"]):
        if item.get("resolution_status") != "EXEMPT_ASSET_DEAD" and not item.get("done"):
            gh.post(f"/api/reports/{rpt_id}/check-action", json={"action_index": idx, "done": True})

    rpts_final = gh.get("/api/reports/list?report_type=DAILY").json()["reports"]
    final_rpt = next(r for r in rpts_final if r["report_id"] == rpt_id)
    assert final_rpt["fulfillment_rate"] == 1.0

    eval_res = gh.post("/api/coaching/evaluate/u_gh").json()["evaluation"]
    assert eval_res["overall_score"] > 0


def test_3_legacy_unbound_80_20_isolation_three_uses_three_blocks(iso_env):
    """Test 3: Import a `LEGACY_UNBOUND` CSV containing a 2.8% CTR, $90 spend, 0 FB purchase ad
    alongside a $35 CPA, 2 FB purchase ad. Assert:
    (a) country CPM/CPC baselines include both rows;
    (b) the $35 ad is marked as a positive seed (`LEGACY_PROVEN_SEED`);
    (c) the 2.8% CTR 0-purchase ad is tagged `LEGACY_UNVERIFIED_POTENTIAL` (NOT `BLACKLISTED`), while low-CTR >=500 impr is `LEGACY_LOW_CTR_FAILED`;
    (d) probe funnel averages ignore `NULL` probe metrics;
    (e) `rubric_calibrator` counts `0` `LEGACY_UNBOUND` rows toward `empirical_n`.
    """
    app, _ = iso_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    leg_csv = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery status,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Purchases\n"
        "2026-11-05,2026-11-10,OLD_STORE_HIGH_CTR,ad_leg_pot,Legacy_28CTR_ZeroPur,INACTIVE,US,90.00,2000,56,0,0\n"
        "2026-11-05,2026-11-10,OLD_STORE_PROVEN_WIN,ad_leg_win,Legacy_35CPA_TwoPur,INACTIVE,US,70.00,1600,48,0,2\n"
        "2026-11-05,2026-11-10,OLD_STORE_WEAK_HOOK,ad_leg_low,Legacy_06CTR_WeakHook,INACTIVE,US,30.00,1000,6,0,0\n"
    ).encode("utf-8")

    assert gh.post("/api/ad-accounts/FS_OLD_01/status", json={"site_id": "s0008", "account_status": "LEGACY_READONLY"}).status_code == 200
    up_leg = gh.post(
        "/api/csv/upload",
        data={
            "site_id": "s0008",
            "ad_account_id": "FS_OLD_01",
            "snapshot_kind": "DAILY_CANONICAL",
            "attribution_mode": "LEGACY_UNBOUND",
            "account_status": "LEGACY_READONLY",
        },
        files={"file": ("legacy_unbound.csv", leg_csv, "text/csv")},
    )
    assert up_leg.status_code == 200, up_leg.text
    assert up_leg.json()["attribution_mode"] == "LEGACY_UNBOUND"
    assert up_leg.json()["wild_unregistered_rows"] == 0

    # Verify rubric_calibrator counts STRICTLY 0 rows toward `empirical_n` when only `LEGACY_UNBOUND` creatives exist!
    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        cal_only_legacy = run_weekly_rubric_calibration(reg, force_settle=True)
        assert cal_only_legacy["settled_pool_count"] == 0
        assert all(p["empirical_n"] == 0 for p in cal_only_legacy["proposals"])
    finally:
        con.close()

    # Also ingest 1 `LEGACY_UNBOUND` paid order + 1 `LEGACY_UNBOUND` declined order (`三用 #3`),
    # plus 1 genuine `BOUND_VERIFIED` creative with 85.0% visit rate (`85 / 100`) to test funnel average isolation!
    assert admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_LEG_PAID_1",
            "site_id": "s0008",
            "attribution_mode": "LEGACY_UNBOUND",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "country_code": "US",
            "gross_paid_usd": 360.0,
            "items": [{"sku": "RT40", "qty": 2, "price": 180.0}],
        },
    ).status_code == 200
    assert admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_LEG_FAIL_1",
            "site_id": "s0008",
            "attribution_mode": "LEGACY_UNBOUND",
            "payment_status": "FAILED",
            "payment_channel": "REPAY_CARD",
            "country_code": "US",
            "gross_paid_usd": 310.0,
            "items": [{"sku": "RT40", "qty": 2, "price": 155.0}],
        },
    ).status_code == 200

    con = connect_db(app.state.settings.db_path)
    try:
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, primary_text, headline_text,
                hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
                lifecycle_state, cohort_mode, attribution_mode, created_at
            ) VALUES ('s0008_C7701', 's0008', 'C7701', 'US', 'STATIC_IMAGE', 'LINK_CARD', 'csv', 'md5_7701',
                      'Verified >=99% Purity Research Supply', 'US Stock Direct',
                      '纯度', '单图', '纯度', '英文', 'CATEGORY', 'bestselling',
                      'TESTING', 'standard_abo', 'BOUND_VERIFIED', '2026-11-15T00:00:00Z')
            """
        )
        con.commit()
    finally:
        con.close()

    bound_csv = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery status,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Purchases\n"
        "2026-11-21,2026-11-21,NEW_BOUND_ABO_C7701,ad_bnd_7701,ABO_US_C7701,ACTIVE,US,50.00,1400,100,85,1\n"
    ).encode("utf-8")
    assert gh.post("/api/ad-accounts/ACT_NEW_01/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "ACT_NEW_01", "attribution_mode": "BOUND_VERIFIED", "account_status": "ACTIVE"},
        files={"file": ("bound.csv", bound_csv, "text/csv")},
    ).status_code == 200

    war = gh.get("/api/horse-race/war-room?site_id=s0008").json()
    all_crs = war["all_scored_creatives"]

    # (a) Country CPM/CPC watermarks include BOTH `LEGACY_UNBOUND` ($190) and `BOUND_VERIFIED` ($50) = $240!
    us_wm = war["country_market_watermarks"]["countries"]["US"]
    assert us_wm["legacy_unbound_spend_usd"] == 190.0
    assert us_wm["bound_spend_usd"] == 50.0
    assert us_wm["spend_usd"] == 240.0
    assert us_wm["impressions"] == 6000
    assert us_wm["cpm_usd"] == 40.0

    # (b) $35 CPA (2 purchases) `LEGACY_UNBOUND` ad is recognized as a positive seed (`LEGACY_PROVEN_SEED`)
    leg_win = next(c for c in all_crs if c["attribution_mode"] == "LEGACY_UNBOUND" and c["paid_orders_cnt"] == 2)
    assert leg_win["is_positive_seed"] is True
    assert leg_win["seed_type"] == "LEGACY_PROVEN_SEED"
    assert leg_win["cohort_mode"] == "legacy_winner"
    assert "已验证好出单" in leg_win["verdict_badge_cn"]

    # (c) 2.8% CTR $90 0-purchase `LEGACY_UNBOUND` ad is `LEGACY_UNVERIFIED_POTENTIAL` (NOT `BLACKLISTED`!)
    leg_pot = next(c for c in all_crs if c["attribution_mode"] == "LEGACY_UNBOUND" and c["spend_usd"] == 90.0)
    assert leg_pot["ctr_pct"] == 2.8
    assert leg_pot["verdict_code"] == "LEGACY_UNVERIFIED_POTENTIAL"
    assert leg_pot["lifecycle_state"] == "LEGACY_UNVERIFIED_POTENTIAL"
    assert "高点击潜力老图" in leg_pot["verdict_badge_cn"]
    assert leg_pot["can_blacklist"] is False
    assert leg_pot["global_cr_id"] not in {x["global_cr_id"] for x in war["tab4_falsified_and_archive"]["falsified_blacklist"]}
    # Hard API guard blocks manual blacklisting of `LEGACY_UNBOUND` creative
    blk_attempt = gh.post("/api/horse-race/blacklist", json={"global_cr_id": leg_pot["global_cr_id"]})
    assert blk_attempt.status_code == 400

    # Meanwhile >=500 impr + 0.6% CTR (< 1.5%) IS classified as frontend hook failure (`点广告的人少`)
    leg_low = next(c for c in all_crs if c["attribution_mode"] == "LEGACY_UNBOUND" and c["spend_usd"] == 30.0)
    assert leg_low["verdict_code"] == "LEGACY_LOW_CTR_FAILED"
    assert "点广告的人少" in leg_low["verdict_badge_cn"]

    # (d) Probe metrics on `LEGACY_UNBOUND` rows remain `None` (`null`), and funnel average stays strictly 85.0%!
    for leg_c in (leg_pot, leg_win, leg_low):
        assert leg_c["probe_visitors"] is None
        assert leg_c["probe_atc_rate"] is None
        assert leg_c["probe_ic_rate"] is None
        assert leg_c["click_to_visit_loss_pct"] is None
        assert leg_c["clean_visit_rate_pct"] is None
        assert leg_c["probe_status_label_cn"] == "未绑探针（老站基线）"

    favg = war["probe_funnel_averages"]
    assert favg["bound_sample_count"] == 1
    assert favg["excluded_legacy_null_count"] == 3
    assert favg["avg_clean_visit_rate_pct"] == 85.0

    # (e) Gateway baselines include `LEGACY_UNBOUND` orders (`三用 #3`), and rubric calibrator counts ONLY the 1 `BOUND_VERIFIED` creative!
    wb_admin = admin.get("/api/workbench").json()
    gw_base = next(g for g in wb_admin["payment_gateway_baselines"] if g["channel_code"] == "REPAY_CARD")
    assert gw_base["total_attempts"] == 2
    assert gw_base["decline_rate_pct"] == 50.0
    assert gw_base["legacy_orders_cnt"] == 2

    cal_res = admin.post("/api/admin/calibrate-rubric", json={"force_settle": True}).json()["calibration"]
    assert cal_res["settled_pool_count"] == 1


def test_4_stale_stopped_campaign_archiving_reconcile_helper_and_llm_guardrails(iso_env):
    """Test 4:
    1) Operable account (`ACTIVE`) with a campaign absent from a newer multi-ad snapshot is archived (`已停投归档`) instead of emitting redundant `STOP_NOW`.
    2) `POST /api/admin/reconcile-legacy-state` reverts falsely `BLACKLISTED` legacy high-CTR creatives to `LEGACY_UNVERIFIED_POTENTIAL` and clears `t3_settled_at`.
    3) LLM context records include `account_status`, `site_status`, `is_operable`, `attribution_mode` and system prompt contains Iron Laws 1 & 2.
    """
    app, _ = iso_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # 1. Day 1 CSV on operable account `ACT_OPER_01` has an unpaused bleeder `Old_Stopped_Ad`
    assert gh.post("/api/ad-accounts/ACT_OPER_01/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    d1_csv = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery status,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Purchases\n"
        "2026-11-18,2026-11-18,CAMP_OLD_BLEED,ad_old_1,Old_Stopped_Bleeder,ACTIVE,US,65.00,1300,32,28,0\n"
    ).encode("utf-8")
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "ACT_OPER_01", "account_status": "ACTIVE"},
        files={"file": ("d1.csv", d1_csv, "text/csv")},
    ).status_code == 200

    # Day 2 full CSV on `ACT_OPER_01` (2 active ads, omitting `ad_old_1` because it was turned off)
    d2_csv = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery status,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Purchases\n"
        "2026-11-20,2026-11-20,CAMP_NEW_1,ad_new_1,New_Test_A,ACTIVE,US,18.00,450,15,13,0\n"
        "2026-11-20,2026-11-20,CAMP_NEW_2,ad_new_2,New_Test_B,ACTIVE,US,19.00,470,16,14,0\n"
    ).encode("utf-8")
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "ACT_OPER_01", "account_status": "ACTIVE"},
        files={"file": ("d2.csv", d2_csv, "text/csv")},
    ).status_code == 200

    cp = gh.get("/api/me/cockpit?range=30d_pt").json()
    bp = next(b for b in cp["battle_blueprints_1600"] if b["site_id"] == "s0008")
    assert all("Old_Stopped_Bleeder" not in a["ad_name"] for a in bp["pause_immediately_ads"])

    # 2. Seed a falsely `BLACKLISTED` + `t3_settled_at`-polluted creative on `OLD_DEAD_ACCT`, then run `/api/admin/reconcile-legacy-state`
    con = connect_db(app.state.settings.db_path)
    try:
        con.execute(
            """
            INSERT INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, account_timezone, account_status, updated_at
            ) VALUES ('OLD_DEAD_ACCT', 's0008', 'HIST', 's0008 OLD_DEAD_ACCT', 'America/Los_Angeles', 'ACTIVE', '2026-11-12T00:00:00Z')
            """
        )
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, primary_text, headline_text,
                hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
                lifecycle_state, cohort_mode, falsified_reason, t3_settled_at, created_at
            ) VALUES ('s0008_C9901', 's0008', 'C9901', 'US', 'STATIC_IMAGE', 'LINK_CARD', 'csv', 'md5_9901',
                      'Clean Direct Factory Kit', 'Research Supply',
                      '现货库存', '单图', '纯度', '英文', 'CATEGORY', 'bestselling',
                      'BLACKLISTED', 'legacy_falsified', '满窗0意向', '2026-11-15T00:00:00Z', '2026-11-01T00:00:00Z')
            """
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, site_id, ad_account_id, reporting_tz, settlement_date_pt,
                report_start_date, report_end_date, campaign_name_raw, base_series_name, ad_id, ad_name,
                global_cr_id, is_unregistered_wild, country_code, delivery_status, budget_type, daily_budget_usd,
                spend_usd, impressions, link_clicks, ctr_link_pct, landing_page_views, fb_purchases, imported_at
            ) VALUES ('b_dirty', 'DAILY_CANONICAL', 's0008', 'OLD_DEAD_ACCT', 'UTC-8', '2026-11-12',
                      '2026-11-12', '2026-11-12', 'Dirty_Legacy_C9901', 'Dirty_Legacy_C9901', 'ad_dirty_9901', 'Dirty_C9901',
                      's0008_C9901', 0, 'US', 'ACTIVE', 'ABO', 25.0, 88.0, 2000, 60, 3.0, 0, 0, '2026-11-13T00:00:00Z'),
                     ('b_dirty', 'DAILY_CANONICAL', 's0008', 'OLD_DEAD_ACCT', 'UTC-8', '2026-11-12',
                      '2026-11-12', '2026-11-12', '001_Orphan_Unbound', '001', 'ad_orphan_001', '001 - 广告副本',
                      NULL, 1, 'US', 'ACTIVE', 'ABO', 25.0, 125.49, 1524, 101, 6.62, 0, 0, '2026-11-13T00:00:00Z')
            """
        )
        con.commit()
    finally:
        con.close()

    rec_res = admin.post(
        "/api/admin/reconcile-legacy-state",
        json={"dead_ad_account_ids": ["OLD_DEAD_ACCT"], "account_status": "LEGACY_READONLY"},
    )
    assert rec_res.status_code == 200, rec_res.text
    rj = rec_res.json()
    assert rj["updated_dead_accounts"] == 1
    assert rj["legacy_creative_reclassification"]["reverted_blacklisted"] >= 1
    assert rj["legacy_creative_reclassification"]["potential_retest"] >= 1

    con = connect_db(app.state.settings.db_path)
    try:
        cv_after = con.execute("SELECT lifecycle_state, attribution_mode, t3_settled_at FROM creatives_vault WHERE global_cr_id = 's0008_C9901'").fetchone()
        assert cv_after["lifecycle_state"] == "LEGACY_UNVERIFIED_POTENTIAL"
        assert cv_after["attribution_mode"] == "LEGACY_UNBOUND"
        assert cv_after["t3_settled_at"] is None

        # 3. Verify LLM mounted context records & prompt guardrails
        reg = DynamicRegistry(con)
        m_ctx = _assemble_mounted_context(
            reg,
            user_ctx={"user_id": "u_admin", "role": "ADMIN"},
            site_ids=["s0008"],
            days=30,
        )
        assert len(m_ctx["cited_ads"]) >= 1
        for ad_rec in m_ctx["cited_ads"]:
            assert "account_status" in ad_rec
            assert "site_status" in ad_rec
            assert "is_operable" in ad_rec
            assert "attribution_mode" in ad_rec

        from app.ai.prompt_guardrails import GUARD_OPERABILITY_AND_48H_CN, build_role_finance_guard

        sys_p, _ = _build_strategist_prompts(
            role="BUYER",
            personal_mem_block="",
            domain_rule_block="",
            mounted_ctx=m_ctx,
            question="帮我看看哪些计划要关停",
            preset_key=None,
        )
        assert "死户防鞭尸" in sys_p
        assert "老站防误杀" in sys_p
        assert GUARD_OPERABILITY_AND_48H_CN in sys_p
        assert build_role_finance_guard("BUYER") in sys_p

        sys_admin, _ = _build_strategist_prompts(
            role="ADMIN",
            personal_mem_block="",
            domain_rule_block="",
            mounted_ctx=m_ctx,
            question="帮我看全盘毛利",
            preset_key=None,
        )
        assert build_role_finance_guard("ADMIN") in sys_admin
        assert "严禁在任何文字或表格中提及工厂进货成本" not in sys_admin
    finally:
        con.close()
