"""Automated verification suite for V4 On-Demand Periodic Reports, Generation Heatmap & Prompt Upgrades."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.llm_router import LLMRouter
from app.ai.periodic_reporter import PERIODIC_REPORT_BASE_RULES_CN
from app.db.schema import connect_db
from app.engines.auto_lifecycle import run_auto_settlement_pass
from app.main import create_app


@pytest.fixture()
def rpt_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_periodic_v4.sqlite"))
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


def test_1_zero_auto_generation_across_cockpit_csv_and_lifecycle(rpt_env):
    """Cockpit visits, buyer creation, CSV upload, and auto_lifecycle pass MUST NOT auto-generate reports."""
    app, _ = rpt_env
    admin = _login(app, "admin", "peptides888")
    mg = _login(app, "MG", "buyer123")

    cp = mg.get("/api/me/cockpit").json()
    assert cp["periodic_reports"]["daily"] == []
    assert cp["periodic_reports"]["weekly"] == []
    assert cp["periodic_reports"]["monthly"] == []
    assert cp["periodic_reports"]["heatmap"]["summary"]["total_generations"] == 0

    csv_bytes = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Country,Amount spent (USD),Impressions,Link clicks,Outbound clicks,Landing page views,Adds to cart,Checkouts initiated,Purchases\n"
        "2026-11-26,2026-11-26,MG_US_C0004,ad_mg_1,MG_US_ABO_C0004_1125,US,11.88,70,2,2,2,3,0,0\n"
        "2026-11-26,2026-11-26,MG_PR_C0006,ad_mg_2,MG_PR_ABO_C0006_1125,PR,8.31,252,12,12,8,5,0,0\n"
    ).encode("utf-8")
    assert mg.post("/api/ad-accounts/MG_LIVE_01/status", json={"site_id": "s0010", "account_status": "ACTIVE"}).status_code == 200
    up = mg.post(
        "/api/csv/upload",
        data={"site_id": "s0010", "ad_account_id": "MG_LIVE_01", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("mg_1126.csv", csv_bytes, "text/csv")},
    )
    assert up.status_code == 200, up.text
    assert "generated_daily_report_id" not in up.json()

    st = run_auto_settlement_pass(app.state.settings, target_user_id="u_mg", allow_llm=False)
    assert st.get("ok") is True
    assert int(st.get("reports_updated_last_pass", 0)) == 0

    assert mg.get("/api/reports/list").json()["reports"] == []
    assert mg.get("/api/reports/heatmap").json()["heatmap"]["summary"]["total_generations"] == 0

    # Brand new buyer also starts with 0 auto-generated reports
    s_new = admin.post("/api/admin/sites", json={"site_display_name": "测试新站", "current_brand_name": "VialCove", "active_clean_domain": "tnew.vialcove.com", "daily_budget_cap_usd": 150.0}).json()["site_id"]
    admin.post("/api/admin/users", json={"buyer_code": "TNEW", "display_name": "新投手", "password": "buyer123", "site_id": s_new})
    tnew = _login(app, "TNEW", "buyer123")
    assert tnew.get("/api/me/cockpit").json()["periodic_reports"]["daily"] == []


def test_2_manual_generation_heatmap_counts_and_rbac(rpt_env):
    """Manual generations log immutable events in UTC-8 heatmap (exact daily/weekly/monthly counts) & enforce RBAC."""
    app, _ = rpt_env
    mg = _login(app, "MG", "buyer123")
    gh = _login(app, "GH", "buyer123")
    tech = _login(app, "tech", "tech888")
    admin = _login(app, "admin", "peptides888")

    # Generate DAILY twice (re-run), WEEKLY once, MONTHLY once
    assert mg.post("/api/reports/generate", json={"report_type": "DAILY", "period_key": "2026-11-26"}).status_code == 200
    assert mg.post("/api/reports/generate", json={"report_type": "DAILY", "period_key": "2026-11-26"}).status_code == 200
    assert mg.post("/api/reports/generate", json={"report_type": "WEEKLY", "period_key": "2026-W48"}).status_code == 200
    r_mo = mg.post("/api/reports/generate", json={"report_type": "MONTHLY", "period_key": "2026-11"})
    assert r_mo.status_code == 200

    hm = mg.get("/api/reports/heatmap").json()["heatmap"]
    assert hm["timezone"] == "UTC-8"
    assert hm["summary"]["total_generations"] == 4
    assert hm["summary"]["active_days"] == 1
    assert hm["summary"]["daily_total"] == 2
    assert hm["summary"]["weekly_total"] == 1
    assert hm["summary"]["monthly_total"] == 1

    today_cell = next(c for c in hm["cells"] if c["date_pt"] == hm["today_pt"])
    assert today_cell["total_count"] == 4
    assert today_cell["daily_count"] == 2
    assert today_cell["weekly_count"] == 1
    assert today_cell["monthly_count"] == 1
    assert today_cell["level"] == 3
    ev_map = {(e["report_type"], e["period_key"]): e["count"] for e in today_cell["events"]}
    assert ev_map[("DAILY", "2026-11-26")] == 2
    assert ev_map[("WEEKLY", "2026-W48")] == 1
    assert ev_map[("MONTHLY", "2026-11")] == 1

    # RBAC: GH cannot view MG's heatmap, TECH is 403, ADMIN can view MG's heatmap
    assert gh.get("/api/reports/heatmap?user_id=u_mg").status_code == 403
    assert tech.get("/api/reports/heatmap").status_code == 403
    assert admin.get("/api/reports/heatmap?user_id=u_mg").json()["heatmap"]["summary"]["total_generations"] == 4


def test_3_weekly_and_monthly_full_range_without_prior_daily_reports(rpt_env):
    """Even with ZERO daily reports generated, WEEKLY and MONTHLY rollups capture 100% of multi-day,
    multi-country (US/PR), ATC/IC funnel, orders, weekly_rollups, and emit zero A/B grades or X分 jargon.
    """
    app, _ = rpt_env
    admin = _login(app, "admin", "peptides888")
    mg = _login(app, "MG", "buyer123")

    assert mg.post("/api/ad-accounts/MG_ACC_FULL/status", json={"site_id": "s0010", "account_status": "ACTIVE"}).status_code == 200
    csv_multi = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Country,Amount spent (USD),Impressions,Link clicks,Outbound clicks,Landing page views,Adds to cart,Checkouts initiated,Purchases\n"
        "2026-11-18,2026-11-18,MG_W47_US,ad_w47_1,MG_US_ABO_W47,US,40.00,400,10,10,8,4,1,1\n"
        "2026-11-25,2026-11-25,MG_W48_US,ad_w48_1,MG_US_ABO_C0004,US,11.88,70,2,2,2,3,0,0\n"
        "2026-11-26,2026-11-26,MG_W48_PR,ad_w48_2,MG_PR_ABO_C0006,PR,8.31,252,12,12,8,5,0,0\n"
    ).encode("utf-8")
    assert mg.post(
        "/api/csv/upload",
        data={"site_id": "s0010", "ad_account_id": "MG_ACC_FULL", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("multi_wk.csv", csv_multi, "text/csv")},
    ).status_code == 200

    assert admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_MG_NOV_1",
            "site_id": "s0010",
            "user_id_at_time": "u_mg",
            "customer_name": "Lab Buyer",
            "customer_email": "lab@example.org",
            "country_code": "US",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "gross_paid_usd": 396.0,
            "settlement_date_pt": "2026-11-18",
            "created_at_gmt": "2026-11-18T19:00:00Z",
        },
    ).status_code == 200

    # Directly generate WEEKLY (2026-W48) and MONTHLY (2026-11) with ZERO prior daily reports!
    wk = mg.post("/api/reports/generate", json={"report_type": "WEEKLY", "period_key": "2026-W48"}).json()["report"]
    st_wk = wk["sql_truth"]
    assert st_wk["spend_usd"] == pytest.approx(20.19, abs=0.01)
    assert st_wk["adds_to_cart"] == 8
    assert st_wk["manual_daily_reports_count"] == 0
    assert st_wk["delayed_backfill_orders"] == 0
    assert len(st_wk["daily_series"]) >= 2
    cc_map = {c["country_code"]: c for c in st_wk["country_breakdown"]}
    assert "US" in cc_map and "PR" in cc_map
    assert cc_map["US"]["cpm_usd"] > cc_map["PR"]["cpm_usd"]

    mo = mg.post("/api/reports/generate", json={"report_type": "MONTHLY", "period_key": "2026-11"}).json()["report"]
    st_mo = mo["sql_truth"]
    assert st_mo["spend_usd"] == pytest.approx(60.19, abs=0.01)
    assert st_mo["paid_orders_cnt"] == 1
    assert len(st_mo["weekly_rollups"]) >= 2
    assert any(s["sku"] == "RT40" for s in st_mo["top_skus"])
    assert "A 级" not in mo["markdown_body"] and "B 级" not in mo["markdown_body"]
    assert "保本线" not in mo["markdown_body"]


def test_4_prompts_guardrails_and_zero_order_winner_rejection(rpt_env, monkeypatch):
    """Verify separated System/User prompts inject team iron rules, separate period vs cumulative status,
    scrub financial secrets, and reject hallucinated 0-order '爆款加预算' or dead-account actions.
    """
    app, _ = rpt_env
    mg = _login(app, "MG", "buyer123")

    con = connect_db(app.state.settings.db_path)
    try:
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, account_timezone, account_status, updated_at
            ) VALUES ('MG_LIVE_P4', 's0010', 'MANUAL', '在投1', 'UTC-8', 'ACTIVE', '2026-11-26T00:00:00Z'),
                     ('MG_DEAD_P4', 's0010', 'MANUAL', '已封户', 'UTC-8', 'BANNED', '2026-11-20T00:00:00Z')
            """
        )
        con.execute(
            """
            INSERT OR REPLACE INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country,
                media_type, file_path, file_md5, primary_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, landing_type, landing_value, lifecycle_state, created_at
            ) VALUES (
                's0010_C0004', 's0010', 'u_mg', 'C0004', 'US',
                'STATIC_IMAGE', 'uploads/c4.png', 'md5_c4_p4', 'Clean peptide', 'LAB', 'SINGLE',
                'PURITY', 'EN', 'PRODUCT_SLUG', 'rt40', 'TESTING_ABO', '2026-11-25T10:00:00Z'
            )
            """
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                spend_usd, impressions, link_clicks, outbound_clicks, landing_page_views, adds_to_cart
            ) VALUES (
                'b_p4', 'DAILY_CANONICAL', 'MG_LIVE_P4', 's0010', 'u_mg', 's0010_C0004',
                'UTC-8', '2026-11-26', '2026-11-26T02:00:00Z', '2026-11-26', '2026-11-26',
                'Camp4', 'Camp4', 'ad_p4', 'MG_US_ABO_C0004', 'US', 11.88, 70, 2, 2, 2, 3
            )
            """
        )
        con.commit()
    finally:
        con.close()

    captured: list[dict] = []

    def _fake_status(self):
        return {"active": True, "model": "mock-model"}

    def _fake_gen_json(self, prompt: str, *, system_prompt: str = "", use_pro: bool = False, reasoning_effort=None, **kw):
        captured.append({"prompt": prompt, "system_prompt": system_prompt, "use_pro": use_pro, "reasoning_effort": reasoning_effort})
        return {
            "markdown_body": "### 一、 本日盘面与漏斗拆解\n本日总花费 $11.88，曝光 70，进站 2 次但加购 3 次，样本偏小先观察。\n### 二、 在跑素材逐条盘点\n- s0010_C0004 仍在 48 小时保护期，先别动。\n### 三、 明日优先动作\n1. 用手机自测加购到结账跳转。\n### 四、 复盘提醒\n- 样本偏小，暂不下定论。",
            "digest_summary": {"headline_cn": "样本偏小、加购活跃，保护期观察中", "key_wins": [], "bottlenecks": ["加购到结账待自测"]},
            "action_commitments": [
                {"text": "把活户爆款 s0010_C0004 锁 Post ID 晋升主力加预算 20%", "global_cr_id": "s0010_C0004", "ad_account_id": "MG_LIVE_P4"},
                {"text": "关停死户 MG_DEAD_P4 里的旧广告", "ad_account_id": "MG_DEAD_P4"},
                {"text": "用无痕手机自测独立站从加购弹窗跳转发起结账是否顺畅", "global_cr_id": None, "ad_account_id": "MG_LIVE_P4"},
            ],
        }

    monkeypatch.setattr(LLMRouter, "public_status", _fake_status)
    monkeypatch.setattr(LLMRouter, "generate_json", _fake_gen_json)

    res = mg.post("/api/reports/generate", json={"report_type": "DAILY", "period_key": "2026-11-26"}).json()["report"]
    assert len(captured) == 1
    sys_p = captured[0]["system_prompt"]
    usr_p = captured[0]["prompt"]
    assert captured[0]["use_pro"] is False
    assert PERIODIC_REPORT_BASE_RULES_CN in sys_p
    assert "团队操盘铁律本" in usr_p
    assert "period_metrics" in usr_p and "cumulative_status" in usr_p
    assert "country_breakdown" in usr_p and "warning_line_cpa_usd" in usr_p
    assert "acct_net_profit_usd" not in usr_p and "cogs_usd" not in usr_p

    # Guardrail MUST strip both the 0-order "爆款/加预算" hallucination AND the dead-account command!
    act_texts = [a["text"] for a in res["action_commitments"]]
    assert all("爆款" not in t and "加预算" not in t for t in act_texts)
    assert all("MG_DEAD_P4" not in t for t in act_texts)
    assert any("无痕手机自测" in t for t in act_texts)

    # Weekly uses use_pro=True and reasoning_effort="medium"
    mg.post("/api/reports/generate", json={"report_type": "WEEKLY", "period_key": "2026-W48"})
    assert captured[-1]["use_pro"] is True
    assert captured[-1]["reasoning_effort"] == "medium"


def test_5_heatmap_week_and_month_period_buckets_attribute_by_period_key(rpt_env):
    """Verify adaptive heatmap period buckets:
    - Generating a prior week's WEEKLY report (e.g. W47 generated today) lights up `2026-W47` in `week_cells`
      (`count=1, has_report=True`) while keeping daily `cells` keyed on today's activity date.
    - Generating a prior month's MONTHLY report lights up that month in `month_cells` (`count=1, has_report=True`).
    """
    from datetime import date, timedelta
    from app.utils.tz_clock import pt_month_bounds, pt_week_bounds, today_pt_str

    app, _ = rpt_env
    mg = _login(app, "MG", "buyer123")
    today_d = date.fromisoformat(today_pt_str())
    prev_wk_key, _, _ = pt_week_bounds((today_d - timedelta(days=7)).isoformat())
    prev_mo_d = today_d.replace(day=1) - timedelta(days=1)
    prev_mo_key, _, _ = pt_month_bounds(prev_mo_d.isoformat())

    r_w = mg.post("/api/reports/generate", json={"report_type": "WEEKLY", "period_key": prev_wk_key})
    assert r_w.status_code == 200, r_w.text
    r_m = mg.post("/api/reports/generate", json={"report_type": "MONTHLY", "period_key": prev_mo_key})
    assert r_m.status_code == 200, r_m.text

    hm = mg.get("/api/me/cockpit?range=7d_pt").json()["periodic_reports"]["heatmap"]
    assert len(hm["week_cells"]) == hm["weeks_count"]
    assert len(hm["month_cells"]) == 12
    assert hm["summary"]["covered_weeks"] == 1
    assert hm["summary"]["covered_months"] == 1

    wk_hit = next(w for w in hm["week_cells"] if w["period_key"] == prev_wk_key)
    assert wk_hit["count"] == 1 and wk_hit["has_report"] is True and wk_hit["level"] == 1
    mo_hit = next(m for m in hm["month_cells"] if m["period_key"] == prev_mo_key)
    assert mo_hit["count"] == 1 and mo_hit["has_report"] is True and mo_hit["level"] == 1
    assert 4 <= len(mo_hit["week_dots"]) <= 5
    all_mo_wk_keys = [wd["week_key"] for m in hm["month_cells"] for wd in m["week_dots"]]
    assert len(all_mo_wk_keys) == len(set(all_mo_wk_keys)), "ISO Thursday week dots across months must be disjoint!"

    today_cell = next(c for c in hm["cells"] if c["date_pt"] == today_d.isoformat())
    assert today_cell["total_count"] == 2
    assert today_cell["weekly_count"] == 1 and today_cell["monthly_count"] == 1
