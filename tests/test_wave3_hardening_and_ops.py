"""Wave 3 functional hardening, Phase 3 wiring closure, buyer masking, INV-01 preview sync, and DIR-03 ops tests."""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ai.battle_planner import CHIEF_STRATEGIST_SYSTEM_PROMPT, _enforce_hard_budget_cage
from app.ai.llm_router import LLMRouter
from app.ai.review_hub import _build_9sec_deterministic_diagnosis, _render_clean_chinese_executive_brief
from app.ai.visual_exclusivity_lock import (
    _default_poster_headlines,
    build_english_image_gen_prompt,
    get_occupied_visual_skins,
)
from app.config.dynamic_registry import DynamicRegistry
from app.db.schema import connect_db, init_schema
from app.db.seed import seed_factory_defaults
from app.engines.ai_job_manager import AIJobManager
from app.engines.door_opener_matrix import build_door_opener_matrix
from app.engines.evidence_builder import (
    build_unpaid_three_bucket_radar,
    is_gateway_hard_failure_row,
    resolve_creative_visitor_stats,
)
from app.engines.horse_race_engine import (
    _map_verdict_to_unified_action,
    detect_gateway_outage_shield,
)
from app.engines.intel_cross_analyzer import analyze_external_ad_vs_store
from app.engines.knowledge_calibrator import (
    apply_knowledge_sync_batch,
    ensure_knowledge_vault_initialized,
    rollback_knowledge_sync_batch,
    stage_weekly_knowledge_sync,
)
from app.engines.margin_and_breakeven import recalculate_fallback_orders_costs
from app.engines.sku_market_demand import rank_skus_by_market_demand_and_margin
from app.integrations.spend_webhook_bridge import build_spend_webhook_records
from app.integrations.store_link_api import StoreBridgeError, StoreLinkAPIClient
from app.main import create_app
from app.settings import load_settings
from app.utils.table_reader import read_xlsx_bytes
from app.utils.tz_clock import today_pt_str


@pytest.fixture()
def w3_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    uploads_dir = data_dir / "uploads"
    monkeypatch.setenv("ADBRAIN_DATA_DIR", str(data_dir))
    monkeypatch.setenv("ADBRAIN_DB_PATH", str(data_dir / "w3.sqlite"))
    monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
    monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    app = create_app()
    with TestClient(app):
        yield app, app.state.settings


def _login(app, username: str, password: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


def test_w3_1_phase3_wiring_crashes_and_copy_alignment(w3_env):
    app, settings = w3_env
    today_pt = today_pt_str()

    # 1) `_map_verdict_to_unified_action` handles GATEWAY_HOLD_PROTECT & PENDING_LAUNCH
    act_gw, lbl_gw = _map_verdict_to_unified_action({"verdict_code": "GATEWAY_HOLD_PROTECT"})
    assert act_gw == "HOLD_CHECK_TECH" and "通道" in lbl_gw
    act_p, _ = _map_verdict_to_unified_action({"verdict_code": "PENDING_LAUNCH"})
    assert act_p == "PROTECTED_OBSERVE"

    # 2) Shared `is_gateway_hard_failure_row` recognizes card declines & insufficient funds
    assert is_gateway_hard_failure_row({"failure_reason": "card declined by issuer"}) is True
    assert is_gateway_hard_failure_row({"failure_reason": "insufficient funds"}) is True
    assert is_gateway_hard_failure_row({"payment_status_norm": "CREATED", "failure_reason": ""}) is False

    # 3) PR copy standardized to 7-11 business days (no stale 5-8 PR promises)
    assert "7–11" in CHIEF_STRATEGIST_SYSTEM_PROMPT and "波多黎各 (PR) 主打岛内平价与 `7–11` 个工作日" in CHIEF_STRATEGIST_SYSTEM_PROMPT
    pr_h1, _ = _default_poster_headlines("价格", "纯度", "PR")
    assert "7-11" in pr_h1 and "5-8" not in pr_h1
    pr_prompt = build_english_image_gen_prompt(
        brand_name="VialCove",
        country_code="PR",
        hook_tag="价格",
        selling_point_tag="纯度",
        sku_codes=["NAD100"],
        skin={
            "camera_angle_tag": "MACRO_CLOSEUP",
            "scene_carrier_tag": "LAB_BENCH",
            "vial_arrangement_tag": "TEN_VIAL_TRAY",
            "cap_palette_tag": "MIXED_RAINBOW",
        },
    )
    assert "7-11" in pr_prompt and "5-8" not in pr_prompt

    # 4) `battle_planner._enforce_hard_budget_cage` handles "$30" currency strings without crashing
    ctx = {
        "site_cap": 200.0,
        "sec_cap": 50.0,
        "us_prescriptions": [],
        "pr_prescriptions": [],
        "code_slots": ["C0099"],
        "buyer_code": "GH",
        "site_id": "s0008",
        "site_name": "测试站",
        "site_display_name": "测试站",
        "age_range": "25-65+",
        "mmdd": "1129",
    }
    det_bp = {
        "has_proven_winner": True,
        "protected_abo_running_usd": 0.0,
        "site_daily_budget_cap_usd": 200.0,
        "secondary_geo_cap_usd": 50.0,
        "recommended_abo_daily_usd": 30.0,
        "new_test_quota_usd": 100.0,
        "buckets": [],
    }
    cage_res = _enforce_hard_budget_cage(
        {"main_cbo_usd": "$60", "adset_rows": [{"country_code": "US", "daily_budget_usd": "$35.50"}]},
        ctx=ctx,
        det_bp=det_bp,
        engine_mode="TEST",
        model_used="test",
    )
    assert cage_res["recommended_total_usd"] <= 200.0
    assert cage_res["main_cbo_usd"] == pytest.approx(60.0, abs=0.01)

    # 5) Review Hub deterministic summary guards `effective_cpa_usd=None` and brief renders `unpaid_three_bucket_radar`
    con = connect_db(settings.db_path)
    try:
        reg = DynamicRegistry(con)
        # Insert a TESTING_ABO creative and verify `visual_exclusivity_lock` detects it for sibling sites
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, file_path, file_md5,
                primary_text, hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
                camera_angle_tag, scene_carrier_tag, vial_arrangement_tag, cap_palette_tag,
                lifecycle_state, created_at
            ) VALUES (
                's0009_C7777', 's0009', 'C7777', 'US', 'data/uploads/s0009/x.png', 'md5_c7777',
                '10-vial cold pack kit', '产品矩阵', '实拍静物', '品质', 'EN', 'home', '',
                'OVERHEAD_90', 'THERMAL_COOLER_ICE', 'TEN_KIT_BOX', 'BLUE_SILVER',
                'TESTING_ABO', ?
            )
            """,
            (f"{today_pt}T08:00:00Z",),
        )
        # Insert 0.0 POAS creative vs negative POAS creative for Door-Opener sorting + "$55" price parsing
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, file_path, file_md5,
                primary_text, headline_text, hook_tag, format_tag, selling_point_tag, lang_tag,
                landing_type, landing_value, lifecycle_state, created_at
            ) VALUES
              ('s0008_D0', 's0008', 'D0', 'US', 'x.png', 'm_d0', '10-vial multi color cap kit', 'Color Caps', '产品矩阵', '实拍静物', '品质', 'EN', 'home', '', 'TESTING_ABO', ?),
              ('s0008_DNEG', 's0008', 'DNEG', 'US', 'y.png', 'm_dneg', '99% HPLC COA cold chain verified', 'Batch COA', '专业背书', '实拍静物', '纯度', 'EN', 'home', '', 'TESTING_ABO', ?)
            """,
            (f"{today_pt}T08:00:00Z", f"{today_pt}T08:00:00Z"),
        )
        con.execute(
            """
            INSERT OR IGNORE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, account_status, updated_at
            ) VALUES ('act_w3_1', 's0008', 'V1', 'TestBM', 'ACTIVE', ?)
            """,
            (f"{today_pt}T08:00:00Z",),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                snapshot_kind, ad_account_id, site_id, global_cr_id, country_code,
                campaign_name_raw, base_series_name,
                report_start_date, report_end_date, settlement_date_pt, ad_id, ad_name,
                spend_usd, impressions, link_clicks, imported_at
            ) VALUES
              ('DAILY_CANONICAL', 'act_w3_1', 's0008', 's0008_D0', 'US', 'C_D0', 'C_D0', ?, ?, ?, 'ad_d0', 'D0', 100.0, 1000, 30, ?),
              ('DAILY_CANONICAL', 'act_w3_1', 's0008', 's0008_DNEG', 'US', 'C_DNEG', 'C_DNEG', ?, ?, ?, 'ad_dneg', 'DNEG', 100.0, 1000, 30, ?)
            """,
            (today_pt, today_pt, today_pt, f"{today_pt}T09:00:00Z", today_pt, today_pt, today_pt, f"{today_pt}T09:00:00Z"),
        )
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, attributed_cr_id, customer_hash, country_code,
                payment_status, items_json, subtotal_usd, shipping_paid_usd, gross_paid_usd,
                snapshot_fx_rate, cogs_100box_usd, snapshot_cogs_usd, shipping_cost_usd,
                acct_net_profit_usd, cash_net_profit_usd,
                settlement_date_pt, created_at_gmt, is_internal_test
            ) VALUES
              ('ORD_D0', 'STORE_1ST', 's0008', 's0008_D0', 'c_d0', 'US', 'PAID', '[{"sku":"RT40","qty":1,"price":"$300"}]', 300.0, 0.0, 300.0, 6.66, 80.0, 80.0, 35.0, 10.0, 0.0, ?, ?, 0),
              ('ORD_DNEG', 'STORE_1ST', 's0008', 's0008_DNEG', 'c_dneg', 'US', 'PAID', '[{"sku":"RT40","qty":1,"price":200}]', 200.0, 0.0, 200.0, 6.66, 80.0, 80.0, 35.0, -50.0, -50.0, ?, ?, 0)
            """,
            (today_pt, f"{today_pt}T10:00:00Z", today_pt, f"{today_pt}T10:00:00Z"),
        )
        con.commit()

        lock_mx = get_occupied_visual_skins(con, country_code="US", exclude_site_id="s0008")
        assert ["OVERHEAD_90", "THERMAL_COOLER_ICE"] in lock_mx["sibling_active_pairs"]

        dom = build_door_opener_matrix(reg, site_ids=["s0008"], viewer_role="ADMIN")
        arches = [a["archetype_code"] for a in dom["by_archetype"] if a["paid_orders_cnt"] > 0]
        assert arches[0] == "DOOR_UNLABELED_KIT"  # 0.0 POAS ranks ABOVE negative POAS!

        # Zero-visit date window MUST NOT leak lifetime store_visitors_cnt
        con.execute(
            """
            UPDATE creatives_vault
            SET store_visitors_cnt = 99, store_valid_visitors_cnt = 88,
                store_daily_truth_json = '{"2026-01-01":{"visitors":99,"valid_visitors":88}}'
            WHERE global_cr_id = 's0008_D0'
            """
        )
        con.commit()
        vis_filt = resolve_creative_visitor_stats(con, site_ids=["s0008"], start_date_pt=today_pt, end_date_pt=today_pt)
        assert "s0008_D0" not in vis_filt

        # Brief includes unpaid_three_bucket_radar
        brief = _render_clean_chinese_executive_brief(
            {
                "site_names": ["测试站"],
                "window_pt": f"{today_pt} ~ {today_pt}",
                "breakeven_cpa_usd": 117.0,
                "min_breakeven_roas": 2.5,
                "summary_metrics": {"total_spend_usd": 100.0, "total_impressions": 1000, "overall_cpm_usd": 100.0, "total_clicks": 20, "overall_ctr_pct": 2.0, "paid_orders_cnt": 0, "paid_revenue_usd": 0.0, "overall_roas": 0.0},
                "six_step_funnel": {},
                "cited_ads": [],
                "cited_orders": [],
                "unpaid_three_bucket_radar": {
                    "lookback_days": 7,
                    "fleet_totals": {"paid_cnt": 2, "unpaid_cnt": 5, "bucket1_address_drop_cnt": 10, "bucket2_created_cnt": 2, "bucket3_gateway_fail_cnt": 3},
                    "sites": [
                        {
                            "site_id": "s0008",
                            "site_display_name": "光辉站",
                            "unpaid_cnt": 5,
                            "bucket1_checkout_cnt": 15,
                            "bucket1_address_drop_cnt": 10,
                            "bucket1_address_drop_rate_pct": 66.7,
                            "bucket2_created_cnt": 2,
                            "bucket3_gateway_fail_cnt": 3,
                            "shield_active": True,
                            "error_codes": [{"code": "do_not_honor", "cnt": 3}],
                            "diagnosis_cn": "网关硬拒付重灾区",
                        }
                    ],
                },
            },
            "ADMIN",
        )
        assert "收银台三桶未付丢单雷达" in brief and "do_not_honor" in brief

        # Deterministic review handles win_ads with effective_cpa_usd=None without TypeError
        det_rev_md = _build_9sec_deterministic_diagnosis(
            {
                "site_names": ["测试站"],
                "window_pt": f"{today_pt} ~ {today_pt}",
                "breakeven_cpa_usd": 117.0,
                "min_breakeven_roas": 2.5,
                "summary_metrics": {"total_spend_usd": 0.0, "total_impressions": 0, "overall_cpm_usd": 0.0, "total_clicks": 0, "overall_ctr_pct": 0.0, "paid_orders_cnt": 0, "paid_revenue_usd": 0.0, "overall_roas": 0.0},
                "cited_ads": [
                    {
                        "ad_name": "ZeroSpendWinner",
                        "site_name": "测试站",
                        "spend_usd": 0.0,
                        "impressions": 0,
                        "link_clicks": 0,
                        "ctr_pct": 0.0,
                        "effective_purchases": 0,
                        "effective_cpa_usd": None,
                        "effective_roas": None,
                        "diag_grade_cn": "🏆 胜出",
                        "is_operable": True,
                        "is_already_stopped": False,
                    }
                ],
                "cited_orders": [],
            },
            "BUYER",
        )
        assert "待核算" in det_rev_md
    finally:
        con.close()


def test_w3_2_recalc_guard_kb_stage_readonly_and_delete_transient_safety(w3_env, monkeypatch: pytest.MonkeyPatch):
    app, settings = w3_env
    today_pt = today_pt_str()
    con = connect_db(settings.db_path)
    try:
        reg = DynamicRegistry(con)
        # Seed a genuine catalog SKU whose real COGS is $75.08 (within $0.60 of 37.5% of $200 = $75.00!)
        con.execute(
            """
            INSERT OR REPLACE INTO sku_catalog_margins (
                sku_code, product_name_en, product_name_cn, spec_label, retail_price_usd,
                cost_100box_cny, cost_currency, is_promoted_focus, updated_at
            ) VALUES ('NEAR375', 'Near375', '近375真成本款', '10v', 200.0, 500.0, 'CNY', 1, ?)
            """,
            (f"{today_pt}T08:00:00Z",),
        )
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, customer_hash, country_code, payment_status, payment_channel,
                items_json, subtotal_usd, shipping_paid_usd, gross_paid_usd, snapshot_fx_rate, cogs_basis_key_used,
                snapshot_cogs_usd, cogs_100box_usd, shipping_cost_usd, acct_net_profit_usd, cash_net_profit_usd,
                settlement_date_pt, created_at_gmt, is_internal_test
            ) VALUES
              ('ORD_REAL_NEAR375', 'STORE_1ST', 's0008', 'c1', 'US', 'PAID', 'REPAY_CARD',
               '[{"sku":"NEAR375","qty":1,"price":200.0}]', 200.0, 0.0, 200.0, 6.66, 'cost_100box_cny',
               75.08, 75.08, 55.0, 45.92, 25.92, ?, ?, 0),
              ('ORD_TRUE_FB', 'STORE_1ST', 's0008', 'c2', 'PR', 'PAID', 'REPAY_CARD',
               '[{"sku":"NEAR375","qty":1,"price":200.0}]', 200.0, 0.0, 200.0, 6.66, 'FALLBACK_375',
               75.00, 75.00, 55.0, 46.00, 26.00, ?, ?, 0)
            """,
            (today_pt, f"{today_pt}T09:00:00Z", today_pt, f"{today_pt}T09:05:00Z"),
        )
        # Initialize knowledge vault baseline first (mirrors live server where vault is seeded before new creatives arrive)
        ensure_knowledge_vault_initialized(con)
        # Seed a $0-spend HARD_BLOCKED creative to verify stage captures it WITHOUT mutating `is_censored_early_ban`!
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, file_path, file_md5,
                primary_text, hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
                lifecycle_state, is_censored_early_ban, created_at
            ) VALUES (
                's0008_HB0', 's0008', 'HB0', 'US', 'x.png', 'm_hb0',
                'Cure obesity miracle shot', '价格', '实拍静物', '纯度', 'EN', 'home', '',
                'HARD_BLOCKED', 0, ?
            )
            """,
            (f"{today_pt}T08:00:00Z",),
        )
        con.commit()

        rec = recalculate_fallback_orders_costs(reg)
        assert "ORD_REAL_NEAR375" not in rec["updated_order_ids"]
        assert "ORD_TRUE_FB" in rec["updated_order_ids"]
        fb_ship = con.execute("SELECT shipping_cost_usd FROM unified_orders WHERE order_id = 'ORD_TRUE_FB'").fetchone()[0]
        assert float(fb_ship) == pytest.approx(55.0, abs=0.01)

        # Knowledge stage must be read-only on `creatives_vault.is_censored_early_ban` AND capture $0 HARD_BLOCKED!
        staged = stage_weekly_knowledge_sync(con, settings=settings)
        assert any(c["source_cr_id"] == "s0008_HB0" and c["polarity"] == "COMPLIANCE_REJECTED" for c in staged["distilled_cases_preview"])
        before_apply_flag = con.execute("SELECT is_censored_early_ban FROM creatives_vault WHERE global_cr_id = 's0008_HB0'").fetchone()[0]
        assert int(before_apply_flag or 0) == 0

        # Apply -> flag becomes 1; Rollback -> flag cleanly restored to 0!
        apply_knowledge_sync_batch(con, staged["batch_id"])
        after_apply_flag = con.execute("SELECT is_censored_early_ban FROM creatives_vault WHERE global_cr_id = 's0008_HB0'").fetchone()[0]
        assert int(after_apply_flag or 0) == 1
        rollback_knowledge_sync_batch(con, staged["batch_id"])
        after_rb_flag = con.execute("SELECT is_censored_early_ban FROM creatives_vault WHERE global_cr_id = 's0008_HB0'").fetchone()[0]
        assert int(after_rb_flag or 0) == 0

        # Transient 502 on live WP `delete_creative_link` MUST raise and NEVER purge local creative/image
        con.execute("UPDATE sites SET store_api_base_url = 'https://live.example.com/wp-json/peptide/v1/adbrain/', store_api_hmac_secret = 'sec_123' WHERE site_id = 's0008'")
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, file_path, file_md5,
                primary_text, hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
                lifecycle_state, created_at
            ) VALUES ('s0008_C8888', 's0008', 'C8888', 'US', 'data/uploads/s0008/keep.png', 'm_c8888', 'keep copy', '价格', '实拍静物', '纯度', 'EN', 'home', '', 'TESTING_ABO', ?)
            """,
            (f"{today_pt}T08:00:00Z",),
        )
        con.commit()
        client = StoreLinkAPIClient(settings, con)
        monkeypatch.setattr(client, "_is_mock_for_site", lambda site: False)
        monkeypatch.setattr(
            client,
            "_request_live_bridge",
            lambda *a, **kw: (_ for _ in ()).throw(StoreBridgeError("502 Bad Gateway", status_code=502)),
        )
        with pytest.raises(StoreBridgeError):
            client.delete_creative_link("s0008", "C8888", if_in_use="archive")
        kept = con.execute("SELECT lifecycle_state, file_path FROM creatives_vault WHERE global_cr_id = 's0008_C8888'").fetchone()
        assert kept["lifecycle_state"] == "TESTING_ABO" and kept["file_path"] == "data/uploads/s0008/keep.png"
    finally:
        con.close()


def test_w3_3_xlsx_percent_spend_webhook_aijob_and_llm_guards(w3_env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    app, settings = w3_env
    today_pt = today_pt_str()

    # 1) Minimal synthetic XLSX with `t="n"` Excel date (46000) and percent style (`numFmtId=10`, value `0.025` -> `2.5%`)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "xl/styles.xml",
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<cellXfs count="3"><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="10"/></cellXfs>'
            "</styleSheet>",
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>Date</t></is></c><c r="B1" t="inlineStr"><is><t>CTR</t></is></c></row>'
            '<row r="2"><c r="A2" t="n" s="1"><v>46000</v></c><c r="B2" t="n" s="2"><v>0.025</v></c></row>'
            "</sheetData></worksheet>",
        )
    _, rows, kind = read_xlsx_bytes(buf.getvalue())
    assert kind == "xlsx" and rows[0]["Date"] == "2025-12-09" and rows[0]["CTR"] == "2.5%"

    # 2) Spend Webhook excludes multi-day summary rows (`report_start_date < report_end_date`)
    con = connect_db(settings.db_path)
    try:
        con.execute(
            """
            INSERT OR IGNORE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, account_status, updated_at
            ) VALUES ('act_111', 's0008', 'V1', 'TestBM', 'ACTIVE', ?)
            """,
            (f"{today_pt}T08:00:00Z",),
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                snapshot_kind, ad_account_id, site_id, country_code,
                campaign_name_raw, base_series_name,
                report_start_date, report_end_date, settlement_date_pt, ad_id, ad_name, spend_usd, imported_at
            ) VALUES
              ('DAILY_CANONICAL', 'act_111', 's0008', 'US', 'C_1D', 'C_1D', ?, ?, ?, 'ad_1d', 'SingleDay', 40.0, ?),
              ('DAILY_CANONICAL', 'act_111', 's0008', 'US', 'C_7D', 'C_7D', '2026-01-01', ?, ?, 'ad_7d', 'MultiDay7d', 999.0, ?)
            """,
            (today_pt, today_pt, today_pt, f"{today_pt}T10:00:00Z", today_pt, today_pt, f"{today_pt}T10:05:00Z"),
        )
        con.commit()
        recs = build_spend_webhook_records(con, site_id="s0008")
        assert len(recs) == 1 and recs[0]["spend"] == pytest.approx(40.0, abs=0.01)
    finally:
        con.close()

    # 3) `AIJobManager` isolates `dedup_key` by `(user_id, viewer_role)` so two users never collide
    jm = AIJobManager(max_workers=2)
    try:
        import threading

        gate = threading.Event()
        j_a = jm.submit(user_id="u_gh", viewer_role="BUYER", job_type="T", title_cn="A", fn=lambda: (gate.wait(2), {"u": "a"})[1], dedup_key="rx:s0008:US")
        j_b = jm.submit(user_id="u_admin", viewer_role="ADMIN", job_type="T", title_cn="B", fn=lambda: (gate.wait(2), {"u": "b"})[1], dedup_key="rx:s0008:US")
        assert j_a["job_id"] != j_b["job_id"]
        assert jm.get_job(j_b["job_id"], user_id="u_admin", viewer_role="ADMIN") is not None
        gate.set()
    finally:
        jm.shutdown()

    # 4) `LLMRouter` `clear_key=True` stays cleared even when GEMINI_API_KEY env var is set + never leaks `thought: true`
    monkeypatch.setenv("GEMINI_API_KEY", "env-dummy-key-for-clear-test")
    s2 = load_settings()
    router = LLMRouter(s2)
    st_cleared = router.save_config({"clear_key": True})
    assert st_cleared["configured"] is False
    assert router.load_config()["api_key"] == ""

    class _ThoughtOnlyResp:
        status_code = 200
        def raise_for_status(self):
            return None
        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "internal reasoning", "thought": True}]}}]}

    monkeypatch.setattr("app.ai.llm_router._llm_post", lambda *a, **kw: _ThoughtOnlyResp())
    router.save_config({"api_key": "fake-key-for-thought-test", "provider": "gemini_native"})
    out_txt = router._call_gemini_native(router.load_config(), system_prompt="s", user_prompt="u")
    assert out_txt is None and "EmptyNonThoughtOutput" in router.last_error


def test_w3_4_buyer_masking_inv01_preview_sync_and_dir03_backup_csv_exports(w3_env, tmp_path: Path):
    app, settings = w3_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")
    tech = _login(app, "tech", "tech888")

    # 1) BUYER workbench strips `fee_rate`/`reserve_rate` from `payment_channels` and strips `breakeven_benchmarks`
    wb_gh = gh.get("/api/workbench").json()
    assert wb_gh["breakeven_benchmarks"] == {}
    for ch in wb_gh["payment_channels"]:
        assert "fee_rate" not in ch and "reserve_rate" not in ch and "reserve_days" not in ch

    wb_adm = admin.get("/api/workbench").json()
    assert "US" in wb_adm["breakeven_benchmarks"]

    # SKU market demand hides `composite_score` & `LOW_MARGIN` for BUYER
    con = connect_db(settings.db_path)
    try:
        reg = DynamicRegistry(con)
        sku_b = rank_skus_by_market_demand_and_margin(reg, country_code="US", viewer_role="BUYER")
        for s in sku_b["all_skus"]:
            assert "composite_score" not in s and "margin_score" not in s
            assert "低毛利" not in str(s.get("recommendation_badge_cn") or "")
    finally:
        con.close()

    # 2) INV-01: Admin `preview_user_id=u_gh` scopes `/api/workbench`, `/api/horse-race/board`, and `/api/review/sessions`
    wb_prev = admin.get("/api/workbench?preview_user_id=u_gh").json()
    prev_site_ids = [s["site_id"] for s in wb_prev["sites"]]
    assert prev_site_ids == ["s0008"]
    assert len(wb_prev["users"]) >= 2  # keeps full buyer list so topbar dropdown stays populated!

    hr_prev = admin.get("/api/horse-race/board?preview_user_id=u_gh").json()
    assert hr_prev["ok"] is True

    sess_prev = admin.get("/api/review/sessions?preview_user_id=u_gh").json()
    assert sess_prev["ok"] is True and all(s["user_id"] == "u_gh" for s in sess_prev["sessions"])

    # 3) DIR-03: ADMIN-only CSV exports (200 for ADMIN, 403 for BUYER & TECH)
    for ep in ("/api/admin/export/vendor-topup.csv", "/api/admin/export/dual-roi.csv"):
        r_adm = admin.get(ep)
        assert r_adm.status_code == 200 and r_adm.content.startswith(b"\xef\xbb\xbf")
        assert gh.get(ep).status_code == 403
        assert tech.get(ep).status_code == 403

    # 4) DIR-03: Online WAL backup script runs & verifies `PRAGMA integrity_check == ok`
    from scripts.backup_db import backup_sqlite_online

    bdir = tmp_path / "backups"
    b1 = backup_sqlite_online(settings.db_path, bdir, keep=2, tag="t1")
    assert b1["ok"] is True and b1["integrity_check"] == "ok" and Path(str(b1["backup_path"])).exists()

    # 5) Static UI v480 parity & no font preload
    idx = Path("app/static/index.html").read_text(encoding="utf-8")
    assert "styles.css?v=480" in idx and "app.js?v=480" in idx
    assert 'rel="preload"' not in idx and 'id="admin-preview-banner"' in idx
    ob = admin.get("/api/onboarding/guide").json()
    assert "冬 / 15:00 夏" not in json.dumps(ob, ensure_ascii=False)
