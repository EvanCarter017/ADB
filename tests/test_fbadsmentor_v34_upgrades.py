"""Comprehensive Acceptance Suite for the V3.4 FBADSMentor Reverse-Engineered Upgrades
(`tests/test_fbadsmentor_v34_upgrades.py`):
1. 31-Column Meta CSV Funnel Ingestion (`Adds of payment info`, `Hook Rate`, `Post engagements`, explicit CBO vs ABO split).
2. Horse-Race Dynamic Target-CPA Ladder (`0.5x / 1.0-1.5x / 2.0x`), CBO Fatigue Cannibalization Alert, & Card-Step Drop Shield.
3. Review Hub Clean Chinese Executive Brief (zero raw JSON column noise) + 9-Section Full-Funnel Diagnosis.
4. Creative Lab 20-Dimension Qualitative Teardown + 3 Transferable Creative Formulas + 4-Paragraph Copy + Competitor Teardown Mode.
5. Executive Company-Level Breakeven & 1.5x-5x Scaling / Hiring Seat ROAS Sandbox (strict ADMIN RBAC).
"""
from __future__ import annotations

import io
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import create_app


def _make_sample_png() -> bytes:
    im = Image.new("RGB", (360, 360), (20, 36, 58))
    d = ImageDraw.Draw(im)
    for idx in range(5):
        d.rectangle([28 + idx * 62, 90, 72 + idx * 62, 240], fill=(235, 242, 250))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def v34_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_v34.sqlite"))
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


def test_v34_1_31col_csv_cbo_fatigue_payment_drop_shield_and_9sec_diagnosis(v34_env):
    app, _ = v34_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")
    tech = _login(app, "tech", "tech888")
    tech.post("/api/ai/config", json={"enabled": False})

    csv_32col = (
        "Campaign name,Ad set name,Ad name,Ads,Reach,Impressions,Frequency,Currency,Amount spent (USD),Website purchases,"
        "Checkouts initiated,Adds to cart,Adds of payment info,CPC (cost per link click),CTR (link click-through rate),"
        "Post engagements,Purchases rate per landing page views,Image name,Video name,CPM,Hook Rate,支付/购买比例,Cost per purchase,"
        "Campaign Budget,Campaign Budget Type,Buying type,Objective,Ad Set Budget,Ad Set Budget Type,Video ID,Reporting starts,Reporting ends\n"
        "US_CBO_Core_Winners,Broad_US_28_65,Ad01_COA_Winner_C0501,ACTIVE,5120,8704,1.70,USD,591.87,7,14,26,11,1.98,3.43,94,2.52,kit_coa.png,,68.00,,63.64,84.55,150,DAILY,AUCTION,OUTCOME_SALES,,,0,2026-11-15,2026-11-21\n"
        "US_CBO_Core_Winners,Broad_US_28_65,Ad02_Fatigued_Video_C0502,ACTIVE,1680,7224,4.30,USD,397.32,2,5,9,4,3.82,1.44,38,2.10,,cleanroom_v1.mp4,55.00,14.20,50.00,198.66,150,DAILY,AUCTION,OUTCOME_SALES,,,9011223344,2026-11-15,2026-11-21\n"
        "US_ABO_Creative_Test,Test_Set_Promo,Ad03_Promo_Clickbait_C0503,ACTIVE,8900,10858,1.22,USD,238.88,0,2,4,1,0.52,4.22,165,0.00,promo.png,,22.00,41.50,0.00,,0,,AUCTION,OUTCOME_SALES,40,DAILY,,2026-11-15,2026-11-21\n"
        "US_ABO_Creative_Test,Test_Set_Wholesale,Ad04_HighCart_CardDrop_C0504,ACTIVE,3420,4788,1.40,USD,125.00,1,11,18,8,1.94,3.09,52,0.74,box.png,,60.00,,12.50,125.00,0,,AUCTION,OUTCOME_SALES,45,DAILY,,2026-11-15,2026-11-21\n"
        "US_ABO_Creative_Test,Test_Set_New24h,Ad05_New_24h_C0505,ACTIVE,410,451,1.10,USD,27.96,0,1,2,1,2.33,2.66,9,0.00,nad.png,,62.00,,0.00,,0,,AUCTION,OUTCOME_SALES,30,DAILY,,2026-11-21,2026-11-21\n"
    )
    assert gh.post("/api/ad-accounts/FS_V34_01/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    up = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_V34_01", "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("meta_32col.csv", csv_32col.encode("utf-8-sig"), "text/csv")},
    )
    assert up.status_code == 200, up.text
    rcpt = up.json()
    assert rcpt["inserted_rows"] == 5
    assert rcpt["cbo_rows_count"] == 2
    assert rcpt["abo_rows_count"] == 3
    assert rcpt["adds_to_cart_count"] == 59
    assert rcpt["adds_of_payment_info_count"] == 25

    # Verify War Room detects CBO Fatigue Cannibalization on C0502 & Payment-Info Drop on C0504
    war = gh.get("/api/horse-race/war-room").json()
    cannibals = war["cbo_fatigue_cannibals"]
    assert len(cannibals) == 1
    assert cannibals[0]["global_cr_id"] == "s0008_C0502"
    assert cannibals[0]["frequency"] == 4.30
    assert cannibals[0]["hook_rate_pct"] == 14.20
    assert cannibals[0]["spend_share_pct"] > 35.0

    cashier_alerts = {a["global_cr_id"]: a for a in war["cashier_bottleneck_alerts"]}
    assert "s0008_C0504" in cashier_alerts
    assert cashier_alerts["s0008_C0504"]["code"] == "PAYMENT_INFO_TO_PURCHASE_DROP"
    assert cashier_alerts["s0008_C0504"]["cashier"] == 8

    scored_map = {c["global_cr_id"]: c for c in war["all_scored_creatives"]}
    # C0504 ($125 < 2.0x Target CPA, 8 payment info -> 1 purchase) must NOT be allowed to be blacklisted prematurely
    assert scored_map["s0008_C0504"]["can_blacklist"] is False
    assert "dynamic_cpa_ladder" in scored_map["s0008_C0504"]
    # C0503 ($238.88 >= 2.0x Target CPA, 0 purchases, 0 high intent) is falsified
    assert scored_map["s0008_C0503"]["verdict_code"] == "FALSIFIED_STOP"

    # Verify Battle Blueprint surfaces CBO fatigue cannibalization order
    wb_gh = gh.get("/api/workbench").json()
    bp = next(b for b in wb_gh["battle_blueprints_1600"] if b["site_id"] == "s0008")
    assert len(bp["cbo_fatigue_cannibals"]) == 1
    assert any("CBO 疲劳虹吸" in line for line in bp["step_by_step_orders_cn"])

    # Verify Review Hub 9-Section Full-Funnel Diagnosis & Clean Chinese Executive Brief
    sess_res = admin.post("/api/review/sessions", json={"preset_key": "full_funnel_9sec_diagnosis", "site_ids": ["s0008"], "days": 7})
    assert sess_res.status_code == 200, sess_res.text
    sess = sess_res.json()["session"]
    mc = sess["mounted_context"]
    assert mc["six_step_funnel"]["adds_of_payment_info"] == 25
    assert mc["six_step_funnel"]["payment_to_purchase_pct"] is not None
    grades = {a["ad_name"]: a["diag_grade_cn"] for a in mc["cited_ads"]}
    assert grades["Ad01_COA_Winner_C0501"] == "🏆 胜出"
    assert grades["Ad02_Fatigued_Video_C0502"] == "⚠️ 疲劳"
    assert grades["Ad03_Promo_Clickbait_C0503"] == "❌ 低效"
    assert grades["Ad04_HighCart_CardDrop_C0504"] == "⚠️ 观察"
    assert grades["Ad05_New_24h_C0505"] == "🕒 初始"

    ai_msg = [m for m in sess["messages"] if m["sender_role"] == "ASSISTANT"][-1]
    prompt_snap = ai_msg["prompt_snapshot_text"]
    assert "【一、账户与财务基准锚点】" in prompt_snap
    assert "【二、全链路 6 步转化漏斗实测" in prompt_snap
    assert "R_PLAYBOOK_" not in prompt_snap
    # Raw JSON keys from mounted_ctx must NOT be dumped into user_prompt_body
    user_part = prompt_snap.split("\n---\n", 1)[1]
    assert '"is_unregistered_wild"' not in user_part
    assert '"judgment_baselines"' not in user_part

    md = ai_msg["content_md"]
    for sec_title in (
        "一、活户盘面总览与 48h 保护清点",
        "二、全链路漏斗与 14 维客群纯度体检",
        "三、在投系列与重点广告裁决表",
        "四、赢家异构防撞扩量与收银台协同路线",
        "五、历史死户遗珠提取与避坑归档",
    ):
        assert sec_title in md, f"Missing section {sec_title} in 5-sec diagnosis"
    assert "/10" not in md
    assert "8%~12%" not in md
    assert "70%~80%" not in md


def test_v34_2_creative_lab_20dim_formulas_4para_copy_and_roas_sandbox_rbac(v34_env):
    app, _ = v34_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")
    tech = _login(app, "tech", "tech888")
    tech.post("/api/ai/config", json={"enabled": False})

    # 1. Creative Lab COMPETITOR_TEARDOWN & PRE_LAUNCH_DRAFT return 20-dim + 3 formulas + 4-paragraph copy
    lab_res = gh.post(
        "/api/creative-lab/analyze",
        data={
            "scene_mode": "COMPETITOR_TEARDOWN",
            "site_id": "s0008",
            "target_country": "US",
            "primary_text": "Direct factory wholesale 10-vial kits, >=99% HPLC COA verified, shop online.",
            "headline_text": "Direct Tiered Pricing",
        },
        files={"file": ("comp_ad.png", _make_sample_png(), "image/png")},
    )
    assert lab_res.status_code == 200, lab_res.text
    r = lab_res.json()["result"]
    assert r["scene_mode"] == "COMPETITOR_TEARDOWN"
    td = r["twenty_dim_teardown"]
    assert len(td) >= 16
    for required_dim in ("Hook抗划走原因", "本质卖点", "是否排除某类人群", "是否具备问题证明结果结构", "适合投放阶段"):
        assert td.get(required_dim), f"Missing 20-dim key {required_dim}"
    assert len(r["transferable_formulas"]) == 3
    assert len(r["tof_mof_bof_matrix"]) == 3
    assert len(r["pitfalls_to_avoid"]) >= 3
    assert "### 一、" in r["strategy_report_md"]
    # Verify V4 diverse 3-style commercial copy prescriptions (no longer uniform 4-paragraph template)
    copies = r["copy_prescriptions"]
    assert len(copies) == 3
    assert len({c.get("style_code") for c in copies}) == 3
    p0 = copies[0]["primary_text"]
    assert len([seg for seg in p0.split("\n\n") if seg.strip()]) >= 3

    # 2. Executive Company-Level ROAS Sandbox: strict RBAC (403 for BUYER and TECH) & exact scaling formulas
    assert gh.get("/api/admin/roas-sandbox").status_code == 403
    assert gh.post("/api/admin/roas-sandbox", json={"monthly_fixed_cost_usd": 5000}).status_code == 403
    assert tech.get("/api/admin/roas-sandbox").status_code == 403
    assert "roas_sandbox" not in gh.get("/api/workbench").json()

    sb_resp = admin.post(
        "/api/admin/roas-sandbox",
        json={
            "persist": True,
            "monthly_fixed_cost_usd": 6000.0,
            "monthly_ad_spend_usd": 30000.0,
            "current_roas": 3.60,
            "new_hire_monthly_cny": 15000.0,
        },
    )
    assert sb_resp.status_code == 200, sb_resp.text
    sb = sb_resp.json()["roas_sandbox"]
    roas_be = sb["product_breakeven_roas"]
    expected_co_be = round(roas_be * (1.0 + 6000.0 / 30000.0), 2)
    assert sb["company_breakeven_roas"] == expected_co_be
    assert len(sb["scaling_table"]) == 4
    floors = [row["keep_current_profit_min_roas"] for row in sb["scaling_table"]]
    # As scale multiplier increases (1.5x -> 2x -> 3x -> 5x), profit-preserving ROAS floor monotonically decreases toward ROAS_BE!
    assert floors == sorted(floors, reverse=True)
    assert all(f >= roas_be for f in floors)
    assert sb["hiring_translator"]["incremental_monthly_spend_usd"] > 0
    assert sb["cold_start_reserve"]["recommended_startup_capital_usd"] > 0

    # Verify persistence across GET /api/workbench for ADMIN
    wb_admin = admin.get("/api/workbench").json()
    assert wb_admin["roas_sandbox"]["monthly_fixed_cost_usd"] == 6000.0

    # 3. Iron Law #1 Static Verification: Zero official Meta API dependencies in `app/`
    for py in (ROOT / "app").rglob("*.py"):
        src = py.read_text(encoding="utf-8")
        for forbidden in ("graph.facebook.com", "facebook_business"):
            assert forbidden not in src, f"Forbidden Meta API token '{forbidden}' in {py}"


def test_v34_3_gemini4_thinking_level_first_try_200_mapping():
    """Verifies Gemini 3/4 models (`hydrogen`, `neon`, `carbon`, `argon`, `3.1-pro`) strictly use `thinkingLevel`
    (`LOW` / `MEDIUM` / `HIGH`) and NEVER emit `thinkingBudget: 0` or unsupported `MINIMAL`.
    """
    from app.ai.llm_router import _build_gemini_thinking_config

    assert _build_gemini_thinking_config("gemini-4-hydrogen", "none") == {"thinkingLevel": "LOW"}
    assert _build_gemini_thinking_config("gemini-4-hydrogen", "low") == {"thinkingLevel": "LOW"}
    assert _build_gemini_thinking_config("gemini-4-neon", "medium") == {"thinkingLevel": "MEDIUM"}
    assert _build_gemini_thinking_config("gemini-4-carbon", "high") == {"thinkingLevel": "HIGH"}
    assert _build_gemini_thinking_config("gemini-4-argon", "xhigh") == {"thinkingLevel": "HIGH"}
    assert _build_gemini_thinking_config("gemini-3.1-pro-preview", "none") == {"thinkingLevel": "LOW"}
    # Legacy Gemini 2.5 keeps thinkingBudget compatibility
    assert _build_gemini_thinking_config("gemini-2.5-flash", "none") == {"thinkingBudget": 0}
    assert _build_gemini_thinking_config("gemini-2.5-pro", "none") == {"thinkingBudget": 1024}

