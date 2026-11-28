"""Targeted Regression Suite for Real Meta CSV Parsing, Data-Driven ABO/CBO Planning,
Over-Breakeven Guardrails & Deduplicated Daily Action Lists (`tests/test_real_csv_and_daily_plan.py`).
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.schema import connect_db
from app.main import create_app


@pytest.fixture()
def clean_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_real_csv.sqlite"))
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


def test_real_meta_csv_messaging_inactive_abo_and_no_false_cloak_alert(clean_env):
    """Verifies exact user-supplied 27-col Meta CSV:
    1) Summary row (`广告系列名称=''`, `广告系列投放=0`) dropped;
    2) `新互动广告系列` + `单日预算` classified as `ABO` (not `CBO`);
    3) `inactive` normalized to `PAUSED` and excluded from `pause_immediately_ads`;
    4) `actions:onsite_conversion.messaging_conversation_started_7d` parsed into `messaging_conversations=1`,
       `ad_objective_kind='MESSAGING'`, and active messaging ad with empty LPV never triggers `LINK_ANOMALY_HOLD`.
    """
    app, _ = clean_env
    gh = _login(app, "GH", "buyer123")

    real_csv = (
        '报告开始日期,报告结束日期,广告系列名称,广告系列投放,归因设置,成效,成效指标,覆盖人数,频次,单次成效费用,广告组预算,广告组预算类型,"已花费金额 (USD)",结束日期,展示次数,"CPM（千次展示费用） (USD)",链接点击量,shop_clicks,"单次链接点击费用 (USD)",链接点击率,点击量（全部）,点击率（全部）,"单次点击费用（全部） (USD)",落地页浏览量,"落地页单次浏览费用 (USD)",结果（初始）,成效（初始）指标\n'
        '2026-10-24,2026-11-21,,0,"点击后 7 天内或浏览后 1 天内",,,211,1.189573,,0,0,5.06,,251,20.159363,,,,,6,2.390438,0.843333,,,,\n'
        '2026-10-24,2026-11-21,新互动广告系列,inactive,"点击后 7 天内或浏览后 1 天内",1,actions:onsite_conversion.messaging_conversation_started_7d,211,1.189573,5.06,5,单日预算,5.06,进行中,251,20.159363,4,,1.265,1.593626,6,2.390438,0.843333,,,,\n'
        '2026-11-21,2026-11-21,在跑互动系列_C0201,active,"点击后 7 天内或浏览后 1 天内",4,actions:onsite_conversion.messaging_conversation_started_7d,620,1.12,4.50,10,单日预算,18.00,进行中,820,21.95,12,,1.50,1.46,16,1.95,1.12,,,,\n'
        '2026-10-24,2026-11-21,005@01,inactive,"点击后 7 天内或浏览后 1 天内",,,0,0,,5,单日预算,0,进行中,0,0,,,,,0,0,0,,,,\n'
    )
    assert gh.post("/api/ad-accounts/FS_REAL_01/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    resp = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_REAL_01", "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("meta_real.csv", real_csv.encode("utf-8-sig"), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    receipt = resp.json()
    assert receipt["dropped_summary_rows"] == 1
    assert receipt["inserted_rows"] == 3
    assert receipt["messaging_conversations_count"] == 5

    con = connect_db(app.state.settings.db_path)
    try:
        r_inact = con.execute(
            "SELECT delivery_status, budget_type, messaging_conversations, ad_objective_kind FROM v_ad_canonical_latest WHERE campaign_name_raw = '新互动广告系列'"
        ).fetchone()
        assert r_inact["delivery_status"] == "PAUSED"
        assert r_inact["budget_type"] == "ABO"
        assert r_inact["messaging_conversations"] == 1
        assert r_inact["ad_objective_kind"] == "MESSAGING"
    finally:
        con.close()

    wb = gh.get("/api/workbench").json()
    bp = next(b for b in wb["battle_blueprints_1600"] if b["site_id"] == "s0008")
    # Inactive plans must NEVER appear in `pause_immediately_ads`, and active messaging ad with 0 LPV must NOT trigger cloak hold!
    assert all("新互动广告系列" not in a["ad_name"] for a in bp["pause_immediately_ads"])
    assert bp["hold_check_tech_ads"] == []


def test_no_winner_holds_cbo_over_breakeven_blocks_scale_and_dedups_copies(clean_env):
    """Verifies:
    1) When no proven winner exists, `main_cbo_70pct_usd == 0.0` (does NOT fabricate CBO);
    2) Over-breakeven legacy creative (`$220 / 2 orders = $110 > breakeven`) gets `COST_OVER_CAP_TRIM` instead of `🚀 晋升/加预算`;
    3) 4 duplicate active dead ad copies (`1 - 广告副本`) collapse into 1 deduplicated item in `pause_immediately_ads`;
    4) Overlapping cumulative exports supersede rather than multiply spend.
    """
    app, _ = clean_env
    gh = _login(app, "GH", "buyer123")

    # 1. Brand-new site with 0 winners -> must NOT open CBO!
    wb0 = gh.get("/api/workbench").json()
    bp0 = next(b for b in wb0["battle_blueprints_1600"] if b["site_id"] == "s0008")
    assert bp0["has_proven_winner"] is False
    assert bp0["main_cbo_70pct_usd"] == 0.0
    assert bp0["new_test_campaigns_to_create"] == 3
    assert bp0["new_abo_adsets_to_create"] == 3
    assert bp0["campaigns_total_cnt"] == 3 + int(bp0.get("pr_campaigns_cnt") or 0)
    assert bp0["new_ads_to_create"] == 3 + int(bp0.get("pr_campaigns_cnt") or 0)

    # 2. Seed an over-breakeven legacy creative `s0008_C0901` (`$220` spend, `2` purchases -> CPA `$110 > breakeven`)
    #    plus 4 active dead copies named `1 - 广告副本`
    con = connect_db(app.state.settings.db_path)
    try:
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                lang_tag, landing_type, landing_value, lifecycle_state, cohort_mode, created_at
            ) VALUES ('s0008_C0901', 's0008', 'C0901', 'US', 'STATIC_IMAGE', 'LINK_CARD', 'csv', 'md5_c0901', 'Test', '纯度', '单图', '纯度', '英文', 'CATEGORY', 'all', 'TOP10_ACTIVE', 'legacy_winner', '2026-11-01T00:00:00Z')
            """
        )
        con.commit()
    finally:
        con.close()

    csv_batch_1 = (
        "报告开始日期,报告结束日期,广告系列名称,广告系列投放,已花费金额 (USD),展示次数,链接点击量,落地页浏览量,成效,成效指标\n"
        "2026-11-01,2026-11-20,老系列_C0901,active,240.00,4000,120,105,2,actions:purchase\n"
        "2026-11-18,2026-11-20,1 - 广告副本,active,55.00,1200,40,36,0,\n"
        "2026-11-18,2026-11-20,1 - 广告副本,active,52.00,1100,38,34,0,\n"
        "2026-11-18,2026-11-20,1 - 广告副本,active,51.00,1050,35,31,0,\n"
    )
    assert gh.post("/api/ad-accounts/FS_REAL_02/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_REAL_02", "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("b1.csv", csv_batch_1.encode("utf-8"), "text/csv")},
    ).status_code == 200

    # Upload extended cumulative range `2026-11-01 ~ 2026-11-21` ($260) -> must supersede `$240`, NOT sum to `$500`!
    csv_batch_2 = (
        "报告开始日期,报告结束日期,广告系列名称,广告系列投放,已花费金额 (USD),展示次数,链接点击量,落地页浏览量,成效,成效指标\n"
        "2026-11-01,2026-11-21,老系列_C0901,active,260.00,4400,135,118,2,actions:purchase\n"
    )
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_REAL_02", "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("b2.csv", csv_batch_2.encode("utf-8"), "text/csv")},
    ).status_code == 200

    wb1 = gh.get("/api/workbench").json()
    bp1 = next(b for b in wb1["battle_blueprints_1600"] if b["site_id"] == "s0008")

    # Over-breakeven `s0008_C0901` ($260 / 2 = $130 CPA > fallback breakeven $117.05) MUST NOT be in `scale_plus20_winners`!
    assert all(w["global_cr_id"] != "s0008_C0901" for w in bp1["scale_plus20_winners"])
    over_item = next((c for c in bp1["cost_over_cap_ads"] if c["global_cr_id"] == "s0008_C0901"), None)
    assert over_item is not None
    assert over_item["spend_usd"] == 260.0

    # Duplicate `1 - 广告副本` rows must be collapsed into a SINGLE entry in `pause_immediately_ads`!
    pause_matches = [a for a in bp1["pause_immediately_ads"] if "1 - 广告副本" in a["ad_name"]]
    assert len(pause_matches) == 1
    assert pause_matches[0]["spend_usd"] == 158.0

    # Historical CPC drives data-driven ABO budget (`is_cold_start_budget == False`)
    assert bp1["is_cold_start_budget"] is False
    assert 15.0 <= bp1["per_abo_adset_budget_usd"] <= 50.0


def test_frontend_js_syntax_and_zero_oa_dispatch_buttons():
    """Verify `app/static/app.js` has valid JS syntax and zero OA dispatch / Andromeda jargon wall."""
    import shutil

    js_path = ROOT / "app" / "static" / "app.js"
    js_src = js_path.read_text(encoding="utf-8")
    assert "派给投手仿拍" not in js_src
    assert "openSkuConfirmAndRemixModal" not in js_src
    assert "GenRecs 语义词元簇" not in js_src
    assert "卡片 3：登记有效批发 WhatsApp" not in js_src

    node_bin = shutil.which("node")
    if node_bin:
        chk = subprocess.run([node_bin, "--check", str(js_path)], capture_output=True, text=True)
        assert chk.returncode == 0, f"JS syntax error: {chk.stderr}"
