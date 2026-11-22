"""Comprehensive V3.1 Refactor Automated Verification Suite (`tests/test_v31_refactor.py`).
Covers all 8 acceptance criteria from Module 15 of `ad_brain_v3_1_refactor_prompt.md`:
1. Zero Meta API & zero legacy jargon/rescue static + live API scan + Onboarding manual & completion.
2. Pacific Time (`America/Los_Angeles`) PST winter & PDT summer exact cutoff + legacy `Asia/Shanghai` (+8) compatibility.
3. Buyer Personal Cockpit (`GET /api/me/cockpit`) 6 sections + COGS scrubbing + strict RBAC 403 isolation.
4. Dual-Stream Daily -> Weekly -> Monthly report anti-hallucination (delayed backfill + action commitment fulfillment rate).
5. Double-Helix Persistent SQLite Memory across API Key switch + atomic Admin `apply-tuning` & `rollback`.
6. Evidence trace penetration across campaign actions, creative leaderboard, review hub, standalone zero-quota Creative Lab & AI 5-dim buyer growth diagnosis (`why_high_analysis`, `why_low_analysis`, `actionable_next_steps`).
7. Multi-tier SKU price sheet (`1盒 / 20盒 / 50盒 / 100盒`) import + inline edit + global/per-SKU cost basis switch + frozen historical order profit protection + snapshot rollback.
8. Offline External Ad Library import (Apify JSON + Klipio CSV), longevity tiering, 5-enum tagging, `lift_ratio` modeling, SKU external heat sync & compliance-scrubbed remix brief.
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config.dynamic_registry import DynamicRegistry
from app.db.schema import connect_db
from app.engines.horse_race_engine import count_orders_in_account_tz_window
from app.main import create_app
from app.utils.tz_clock import account_day_utc_window, get_dual_clock_status, to_settlement_date_pt


def _make_png(seed: int) -> bytes:
    im = Image.new("RGB", (240, 240), (30 + (seed * 19) % 120, 60, 110))
    d = ImageDraw.Draw(im)
    d.rectangle([40, 40, 200, 200], fill=(235, 242, 250))
    d.rectangle([60, 90, 180, 150], fill=(37, 99, 235))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def v31_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_v31.sqlite"))
        monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
        monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
        monkeypatch.setenv("SEED_DEMO_RECORDS", "1")
        app = create_app(tmp_path)
        with TestClient(app) as client:
            yield app, tmp_path


def _login(app, username: str, password: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


# ---- 1. Zero Meta API, Zero Jargon/Rescue Static + Live API Scan & Onboarding Drawer ----
def test_v31_1_zero_meta_api_zero_jargon_and_onboarding(v31_env):
    app, _ = v31_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # Static scan across app/ for forbidden Meta API calls
    app_dir = ROOT / "app"
    for py in app_dir.rglob("*.py"):
        src = py.read_text(encoding="utf-8")
        assert "graph.facebook.com" not in src, f"Forbidden Meta Graph API in {py}"
        assert "facebook_business" not in src, f"Forbidden Meta SDK in {py}"
        assert "facebook.com/ads/library" not in src, f"Forbidden live scraping URL in {py}"

    # Static scan across static frontend files & live API payloads for zero legacy jargon / rescue leftovers
    forbidden_terms = [
        "60 秒大单拒付黄金抢救",
        "60秒大单拒付黄金抢救",
        "/api/orders/recover",
        "whale_rescue_alerts",
        "自营交易室",
        "Prop-Trading Desk",
        "投资总监",
        "一线交易员",
        "吃肉仓",
        "选股仓",
        "苗子仓",
        "股票池",
        "龙虎榜",
        "次新股",
        "早盘止损",
        "终审裁决",
        "T+3结案",
        "T+3 结案",
        "Alpha分",
        "Alpha 分",
        "Creative Alpha Score",
        "双轨安检门",
        "免死探索签",
        "1变N脱敏克隆",
        "1 变 N 脱敏克隆",
        "LPV到达率",
        "LPV 到达率",
    ]
    static_dir = app_dir / "static"
    for fname in ("index.html", "styles.css", "app.js", "onboarding_guide.md"):
        content = (static_dir / fname).read_text(encoding="utf-8")
        for term in forbidden_terms:
            assert term not in content, f"Forbidden legacy term '{term}' found in app/static/{fname}"

    # Live API response scan
    admin_wb_txt = json.dumps(admin.get("/api/workbench").json(), ensure_ascii=False)
    gh_wb_txt = json.dumps(gh.get("/api/workbench").json(), ensure_ascii=False)
    gh_cp_txt = json.dumps(gh.get("/api/me/cockpit").json(), ensure_ascii=False)
    for blob_name, blob in (("admin_wb", admin_wb_txt), ("gh_wb", gh_wb_txt), ("gh_cockpit", gh_cp_txt)):
        for term in forbidden_terms:
            assert term not in blob, f"Forbidden legacy term '{term}' found in live API {blob_name}"

    assert admin.post("/api/orders/recover", json={"order_id": "x"}).status_code == 404

    # Onboarding manual drawer API + mark complete
    guide = gh.get("/api/onboarding/guide").json()
    assert guide["ok"] is True
    assert len(guide["steps"]) == 5
    assert "00:00 PT" in guide["markdown"]
    assert gh.get("/api/auth/me").json()["user"]["onboarding_done"] is False
    assert gh.post("/api/me/onboarding-complete").json()["onboarding_done"] is True
    assert gh.get("/api/auth/me").json()["user"]["onboarding_done"] is True


# ---- 2. Pacific Time PST/PDT Exact Cutoff & Legacy +8 Account Compatibility ----
def test_v31_2_pacific_time_dst_cutoff_and_legacy_plus8(v31_env):
    app, tmp_path = v31_env
    admin = _login(app, "admin", "peptides888")

    # Constant Fixed UTC-8 (Zero DST!): BOTH winter (Nov) AND summer (Jul) cut off at fixed 16:00 BJT (00:00 UTC-8)!
    assert to_settlement_date_pt("2026-11-20T15:30:00+08:00") == "2026-11-19"
    assert to_settlement_date_pt("2026-11-20T16:30:00+08:00") == "2026-11-20"
    assert to_settlement_date_pt("2026-07-15T15:30:00+08:00") == "2026-07-14"
    assert to_settlement_date_pt("2026-07-15T16:30:00+08:00") == "2026-07-15"

    winter_clk = get_dual_clock_status("2026-11-20T10:00:00Z")
    summer_clk = get_dual_clock_status("2026-07-15T10:00:00Z")
    assert winter_clk["pt_tz_abbr"] == "UTC-8" and winter_clk["cutoff_bjt_time"] == "16:00"
    assert summer_clk["pt_tz_abbr"] == "UTC-8" and summer_clk["cutoff_bjt_time"] == "16:00"
    assert winter_clk["is_dst"] is False and summer_clk["is_dst"] is False

    # Also verify full Team Member add / edit / delete sync lifecycle
    r_new_u = admin.post("/api/admin/users", json={"buyer_code": "ZS", "display_name": "张三", "password": "zs123", "site_id": "s0008"}).json()
    assert r_new_u["ok"] is True and r_new_u["buyer_code"] == "ZS"
    wb_users = admin.get("/api/workbench").json()["users"]
    assert any(u["buyer_code"] == "ZS" and u["is_active"] == 1 for u in wb_users)
    r_del_u = admin.delete(f"/api/admin/users/{r_new_u['user_id']}").json()
    assert r_del_u["ok"] is True and r_del_u["mode"] == "DELETED"

    # Ingest winter boundary orders via API and assert exact settlement_date_pt
    r_before = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_PST_BEFORE",
            "site_id": "s0008",
            "payment_status": "PAID",
            "country_code": "US",
            "items": [{"sku": "RT40", "qty": 1, "price": 198.0}],
            "gross_paid_usd": 253.0,
            "created_at_gmt": "2026-11-20T07:30:00Z",  # 15:30 BJT = 23:30 PST Nov 19
        },
    ).json()
    r_after = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_PST_AFTER",
            "site_id": "s0008",
            "payment_status": "PAID",
            "country_code": "US",
            "items": [{"sku": "RT40", "qty": 1, "price": 198.0}],
            "gross_paid_usd": 253.0,
            "created_at_gmt": "2026-11-20T08:30:00Z",  # 16:30 BJT = 00:30 PST Nov 20
        },
    ).json()
    assert r_before["settlement_date_pt"] == "2026-11-19"
    assert r_after["settlement_date_pt"] == "2026-11-20"

    # Verify Asia/Shanghai (+8) legacy account UTC window matches Beijing day cleanly without mixing PT day
    start_bjt_utc, end_bjt_utc = account_day_utc_window("2026-11-20", "Asia/Shanghai")
    assert start_bjt_utc == "2026-11-19T16:00:00Z"
    assert end_bjt_utc == "2026-11-20T15:59:59Z"

    con = connect_db(tmp_path / "data" / "test_v31.sqlite")
    try:
        reg = DynamicRegistry(con)
        # Both 07:30Z and 08:30Z fall on 2026-11-20 in Asia/Shanghai, while only 08:30Z falls on 2026-11-20 in America/Los_Angeles!
        bjt_win = count_orders_in_account_tz_window(reg, site_id="s0008", local_date="2026-11-20", account_tz="Asia/Shanghai")
        pt_win = count_orders_in_account_tz_window(reg, site_id="s0008", local_date="2026-11-20", account_tz="America/Los_Angeles")
        assert "ORD_PST_BEFORE" in bjt_win["order_ids"] and "ORD_PST_AFTER" in bjt_win["order_ids"]
        assert "ORD_PST_BEFORE" not in pt_win["order_ids"] and "ORD_PST_AFTER" in pt_win["order_ids"]
    finally:
        con.close()


# ---- 3. Buyer Personal Cockpit 6 Sections + COGS Scrubbing + Strict RBAC 403 ----
def test_v31_3_buyer_cockpit_and_strict_403_isolation(v31_env):
    app, _ = v31_env
    gh = _login(app, "GH", "buyer123")
    admin = _login(app, "admin", "peptides888")

    cp = gh.get("/api/me/cockpit?range=7d_pt").json()
    for sec in ("header", "kpis", "cpa_trend", "four_step_funnel", "active_campaign_actions", "periodic_reports"):
        assert sec in cp, f"Missing cockpit section: {sec}"
    assert len(cp["kpis"]) == 4
    assert len(cp["four_step_funnel"]) == 4
    assert cp["header"]["user_id"] == "u_gh"

    # Confidential COGS fields MUST NOT leak to BUYER inside cited_orders!
    for act in cp["active_campaign_actions"]:
        for ord_row in act["evidence_trace"].get("cited_orders", []):
            assert "snapshot_cogs_usd" not in ord_row
            assert "acct_net_profit_usd" not in ord_row
            assert "cogs_basis_key_used" not in ord_row

    # Strict 403 when BUYER tries to preview another buyer's cockpit, reports, memory, coaching, or unauthorized site
    assert gh.get("/api/me/cockpit?preview_user_id=u_mg").status_code == 403
    assert gh.get("/api/reports/list?user_id=u_mg").status_code == 403
    assert gh.get("/api/memory/personal?user_id=u_mg").status_code == 403
    assert gh.post("/api/coaching/evaluate/u_mg").status_code == 403
    assert gh.post("/api/review/sessions", json={"site_ids": ["s0010"], "question": "看芒果数据"}).status_code == 403

    # Admin CAN preview any buyer cockpit and sees admin charts
    assert admin.get("/api/me/cockpit?preview_user_id=u_gh").status_code == 200
    charts = admin.get("/api/admin/overview-charts?days=14").json()
    for k in ("chart1_daily_trend", "chart2_site_cpa", "chart3_funnel_waterfall", "chart4_sku_quadrant", "chart5_creative_concentration"):
        assert k in charts


# ---- 4. Dual-Stream Periodic Reports Anti-Hallucination (Delayed Backfill + Fulfillment Rate) ----
def test_v31_4_dual_stream_weekly_report_backfill_and_fulfillment(v31_env):
    app, _ = v31_env
    gh = _login(app, "GH", "buyer123")
    admin = _login(app, "admin", "peptides888")

    # Tuesday (2026-10-13 PT, ISO week 2026-W42): Upload Tuesday spend with 0 paid orders initially
    tue_csv = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Purchases\n"
        "2026-10-13,2026-10-13,GH_US_CBO_W42,ad_w42_1,GH_US_CBO_C0005_LinkCard_1013,US,95.00,900,32,28,0\n"
    ).encode("utf-8")
    r_up = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("tue_w42.csv", tue_csv, "text/csv")},
    )
    assert r_up.status_code == 200

    # Generate Tuesday daily report while Tuesday still has 0 paid orders
    r_tue = gh.post("/api/reports/generate", json={"report_type": "DAILY", "period_key": "2026-10-13"}).json()["report"]
    assert r_tue["sql_truth"]["paid_orders_cnt"] == 0
    assert len(r_tue["action_commitments"]) >= 1

    # Buyer checks off the first action commitment on Tuesday's daily report
    chk = gh.post(
        f"/api/reports/{r_tue['report_id']}/check-action",
        json={"action_index": 0, "done": True},
    ).json()
    assert chk["fulfillment_rate"] > 0

    # Thursday delayed attribution backfill: 2 paid orders arrive attributed to Tuesday 2026-10-13 PT!
    for idx in (1, 2):
        admin.post(
            "/api/orders/ingest",
            json={
                "order_id": f"ORD_W42_BACKFILL_{idx}",
                "site_id": "s0008",
                "store_cr_code": "C0005",
                "user_id_at_time": "u_gh",
                "customer_name": f"Delayed Buyer {idx}",
                "customer_email": f"delay{idx}@lab.org",
                "country_code": "US",
                "payment_status": "PAID",
                "payment_channel": "REPAY_APPLEPAY",
                "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
                "gross_paid_usd": 426.0,
                "settlement_date_pt": "2026-10-13",
                "created_at_gmt": "2026-10-13T21:00:00Z",
            },
        )

    # Generate Weekly report for 2026-W42: Stream A MUST find 2 paid orders & delayed_backfill_orders == 2!
    r_wk = gh.post("/api/reports/generate", json={"report_type": "WEEKLY", "period_key": "2026-W42"}).json()["report"]
    assert r_wk["sql_truth"]["paid_orders_cnt"] == 2
    assert r_wk["sql_truth"]["daily_instant_paid_sum"] == 0
    assert r_wk["sql_truth"]["delayed_backfill_orders"] == 2
    assert r_wk["fulfillment_rate"] is not None and r_wk["fulfillment_rate"] > 0


# ---- 5. Double-Helix Persistent Memory Across API Key Switch + Atomic Tuning & Rollback ----
def test_v31_5_double_helix_memory_key_switch_and_tuning_rollback(v31_env):
    app, _ = v31_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # 1. Save a unique personal memory for GH
    unique_phrase = "美东早八点半调整预算后单均成本稳定下降18%"
    r_mem = gh.post(
        "/api/memory/personal/upsert",
        json={
            "memory_slot": "PREFERENCE_STYLE",
            "title_cn": "独有预算微调黄金点",
            "content_cn": unique_phrase,
            "confidence": 0.99,
        },
    ).json()
    assert r_mem["ok"] is True
    mem_id = r_mem["memory"]["mem_id"]

    # 2. Switch LLM provider & API key via isolated TECH role (mock key swap) — local SQLite memory MUST survive!
    tech = _login(app, "tech", "tech888")
    r_cfg = tech.post(
        "/api/ai/config",
        json={
            "provider": "openai_compatible",
            "base_url": "http://127.0.0.1:9/v1",  # unreachable mock endpoint -> clean local fallback
            "api_key": "sk-rotated-new-key-9999",
            "model": "gpt-4o-mini",
            "enabled": False,  # deterministic test without external network wait
        },
    ).json()
    assert r_cfg["ai_status"]["provider"] == "openai_compatible"

    # 3. GH starts a brand new review session -> personal memory MUST be injected into prompt!
    sess = gh.post(
        "/api/review/sessions",
        json={"preset_key": "today_switch_budget", "days": 7},
    ).json()["session"]
    assert mem_id in sess["injected_memory_ids"]
    assistant_msg = next(m for m in sess["messages"] if m["sender_role"] == "ASSISTANT")
    assert unique_phrase in assistant_msg["prompt_snapshot_text"]

    # 4. Honest `<30` Sample Iron Law: when settled clean ABO creatives < 30, ZERO fake `PROPOSED` cards exist!
    dr_init = admin.get("/api/memory/domain-rules").json()
    assert dr_init["calibration_status"]["settled_count"] < 30
    assert dr_init["calibration_status"]["ready_for_auto_tuning"] is False
    assert not any(r["status"] == "PROPOSED" for r in dr_init["rules"])
    assert not any(r["rule_code"] in ("R_AUTO_LIVE_TOP_SKUS", "AUTO_EXTERNAL_INTEL_SUMMARY") for r in dr_init["rules"])
    assert admin.post("/api/memory/domain-rules/mine").json()["proposed_count"] == 0

    # Once `>= 30` genuine 72h-settled clean `standard_abo` creatives accumulate, `mine` proposes calibration with real N >= 30,
    # and `apply-tuning` + `rollback` work atomically!
    from app.db.schema import connect_db

    con_t = connect_db(app.state.settings.db_path)
    try:
        for idx in range(31):
            con_t.execute(
                """
                INSERT INTO creatives_vault (
                    global_cr_id, site_id, store_cr_code, created_by_user_id, target_country,
                    post_format, file_path, file_md5, primary_text, hook_tag, format_tag,
                    selling_point_tag, lang_tag, landing_type, landing_value,
                    lifecycle_state, cohort_mode, t3_settled_at, created_at
                ) VALUES (
                    ?, 's0008', ?, 'u_gh', 'US',
                    'LINK_CARD', ?, ?, '99% HPLC Tested Lyophilized Vials', 'COA背书', '西林瓶实拍',
                    '现货直发', '英文', 'PRODUCT', '/products/tr-30',
                    'RETIRED', 'standard_abo', '2026-11-20T00:00:00Z', '2026-11-15T00:00:00Z'
                )
                """,
                (f"CR_SETTLED_{idx:02d}", f"CS{idx:02d}", f"uploads/settled_{idx:02d}.jpg", f"md5_settled_{idx:02d}"),
            )
        con_t.commit()
    finally:
        con_t.close()

    mined = admin.post("/api/memory/domain-rules/mine").json()
    assert mined["calibration_status"]["settled_count"] >= 30
    assert mined["calibration_status"]["ready_for_auto_tuning"] is True
    assert mined["proposed_count"] >= 1
    ctr_rule = next(r for r in mined["rules"] if r["rule_code"] == "R_TUNE_US_CTR")
    assert ctr_rule["empirical_n"] >= 30

    us_before = next(c for c in admin.get("/api/workbench").json()["country_rules"] if c["country_code"] == "US")
    assert us_before["stage1_min_ctr_pct"] == 1.5

    applied = admin.post(f"/api/memory/domain-rules/{ctr_rule['rule_id']}/apply-tuning").json()
    assert applied["ok"] is True
    assert applied["old_value"] == 1.5
    assert applied["new_value"] == 1.3
    us_mid = next(c for c in admin.get("/api/workbench").json()["country_rules"] if c["country_code"] == "US")
    assert us_mid["stage1_min_ctr_pct"] == 1.3

    rolled = admin.post(f"/api/memory/domain-rules/{ctr_rule['rule_id']}/rollback").json()
    assert rolled["ok"] is True
    assert rolled["restored_value"] == 1.5
    us_after = next(c for c in admin.get("/api/workbench").json()["country_rules"] if c["country_code"] == "US")
    assert us_after["stage1_min_ctr_pct"] == 1.5


# ---- 6. Evidence Trace Penetration, Zero-Quota Creative Lab & Contextual 5-Dim Growth Diagnosis ----
def test_v31_6_evidence_trace_creative_lab_and_contextual_growth(v31_env):
    app, _ = v31_env
    gh = _login(app, "GH", "buyer123")

    # 1. Zero-quota standalone Creative Lab across all 3 scenes (NEVER consumes weekly_explore_used!)
    quota_before = gh.get("/api/auth/me").json()["user"]["weekly_explore_used"]
    lab1 = gh.post(
        "/api/creative-lab/analyze",
        data={
            "scene_mode": "PRE_LAUNCH_DRAFT",
            "site_id": "s0008",
            "target_country": "US",
            "primary_text": "RT40 10-vial kits >=99% HPLC COA verified. Shop direct online.",
            "headline_text": "PureLyo Direct Kits",
            "description_text": "5-8 Days US Dispatch",
        },
        files={"file": ("draft.png", _make_png(11), "image/png")},
    ).json()
    assert lab1["ok"] is True and lab1["quota_consumed"] == 0
    assert len(lab1["result"]["copy_prescriptions"]) == 3
    assert lab1["evidence_trace"]["summary_reason_cn"]

    lab2 = gh.post(
        "/api/creative-lab/analyze",
        data={"scene_mode": "LIVE_CREATIVE_DIAGNOSIS", "source_cr_id": "s0008_C0011"},
    ).json()
    assert lab2["ok"] is True
    assert len(lab2["evidence_trace"]["cited_ads"]) >= 1

    lab3 = gh.post(
        "/api/creative-lab/analyze",
        data={"scene_mode": "COMPETITOR_TEARDOWN", "site_id": "s0008", "source_adlib_id": "comp_ev_101"},
    ).json()
    assert lab3["ok"] is True
    assert len(lab3["result"]["copy_prescriptions"]) == 3
    assert gh.get("/api/auth/me").json()["user"]["weekly_explore_used"] == quota_before

    # 2. Creative leaderboard & Review Hub carry traceable evidence_trace citing ad_id / global_cr_id / order_id
    lb = gh.get("/api/workbench").json()["leaderboard"]
    winner = next(x for x in lb["items"] if x["global_cr_id"] == "s0008_C0005")
    ev = winner["evidence_trace"]
    assert ev["summary_reason_cn"]
    assert any(a["ad_id"] == "ad_8001" for a in ev["cited_ads"])
    assert any(o["order_id"].startswith("ORD_800") for o in ev["cited_orders"])

    # 3. AI Contextual 5-Dimension Growth Diagnosis
    ev_res = gh.post("/api/coaching/evaluate/u_gh").json()["evaluation"]
    assert len(ev_res["dimensions"]) == 5
    for dim in ev_res["dimensions"]:
        assert dim["why_high_analysis"]
        assert dim["why_low_analysis"]
        assert len(dim["actionable_next_steps"]) >= 1
        assert dim["evidence_trace"]["summary_reason_cn"]
    hist = gh.get("/api/coaching/history/u_gh").json()["history"]
    assert len(hist) >= 1


# ---- 7. Multi-Tier SKU Price Sheet Import + Cost Basis Switching + Historical Freeze Protection ----
def test_v31_7_multi_tier_sku_import_cost_basis_and_historical_freeze(v31_env):
    app, _ = v31_env
    admin = _login(app, "admin", "peptides888")

    # 1. Create a historical paid order under default `cost_100box_cny`
    hist_ord = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_HIST_BASIS_LOCK",
            "site_id": "s0008",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "country_code": "US",
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "gross_paid_usd": 426.0,
        },
    ).json()
    frozen_profit_100 = hist_ord["acct_net_profit_usd"]
    assert hist_ord["cogs_basis_key_used"] == "cost_100box_cny"

    # 2. Upload 4-tier price sheet CSV (`1盒拿货价 / 20盒拿货价 / 50盒拿货价 / 100盒拿货价`)
    sku_csv = (
        "SKU代号,商品英文名,商品中文名,规格说明,前端美金售价,1盒拿货价,20盒拿货价,50盒拿货价,100盒拿货价\n"
        "RT40,GLP-3 Reta 40mg,瑞他鲁肽40mg,40mg*10vials,198,600,520,460,420\n"
        "NEW99,New Test Peptide 99,新品测试肽99,99mg*10vials,220,700,620,560,500\n"
    ).encode("utf-8-sig")
    prev = admin.post(
        "/api/admin/skus/parse-preview",
        files={"file": ("price_4tier.csv", sku_csv, "text/csv")},
    ).json()
    assert prev["ok"] is True
    tier_keys = {c["tier_key"] for c in prev["detected_cost_tier_columns"]}
    assert {"cost_1box_cny", "cost_20box_cny", "cost_50box_cny", "cost_100box_cny"}.issubset(tier_keys)

    conf = admin.post(
        "/api/admin/skus/confirm-import",
        json={
            "filename": "price_4tier.csv",
            "rows": prev["all_rows"],
            "mapping": prev["suggested_mapping"],
            "cost_tier_columns": prev["detected_cost_tier_columns"],
            "import_mode": "INCREMENTAL",
        },
    ).json()
    assert conf["ok"] is True
    assert conf["imported_count"] == 2
    rt40_100 = next(s for s in conf["sku_catalog"] if s["sku_code"] == "RT40")
    be_100 = admin.get("/api/workbench").json()["breakeven_benchmarks"]["US"]["breakeven_cpa_usd"]

    # 3. Switch global cost basis key to `cost_20box_cny` -> live margin & breakeven CPA change immediately!
    sw = admin.post("/api/admin/skus/cost-basis", json={"active_cogs_basis_key": "cost_20box_cny"}).json()
    rt40_20 = next(s for s in sw["sku_catalog"] if s["sku_code"] == "RT40")
    assert rt40_20["effective_basis_key"] == "cost_20box_cny"
    assert rt40_20["est_unit_net_profit_usd"] < rt40_100["est_unit_net_profit_usd"]
    assert sw["breakeven_us"]["breakeven_cpa_usd"] != be_100

    # 4. Per-SKU `preferred_cost_key` override on RT40 -> locks RT40 back to `cost_100box_cny` while global stays `cost_20box_cny`
    ov = admin.post("/api/admin/skus", json={"sku_code": "RT40", "preferred_cost_key": "cost_100box_cny"}).json()
    rt40_ov = next(s for s in ov["sku_catalog"] if s["sku_code"] == "RT40")
    assert rt40_ov["effective_basis_key"] == "cost_100box_cny"
    assert rt40_ov["est_unit_net_profit_usd"] == rt40_100["est_unit_net_profit_usd"]

    # 5. Historical order `ORD_HIST_BASIS_LOCK` frozen profit MUST NOT budge!
    recheck = admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_HIST_BASIS_LOCK",
            "site_id": "s0008",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "country_code": "US",
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "gross_paid_usd": 426.0,
        },
    ).json()
    assert recheck["acct_net_profit_usd"] == frozen_profit_100

    # 6. Rollback SKU sheet snapshot cleanly removes NEW99
    rb = admin.post("/api/admin/skus/rollback", json={"snapshot_index": 0}).json()
    assert rb["ok"] is True
    assert not any(s["sku_code"] == "NEW99" for s in rb["sku_catalog"])


def test_v31_9_decoupled_cost_retail_short_full_name_and_dual_currency(v31_env):
    """Verifies real factory cost-only sheets (`简称 + 产品名称 + 单价(元/盒)`), separate retail price sheets, and CNY/USD normalization."""
    app, _ = v31_env
    admin = _login(app, "admin", "peptides888")

    # 1. Set unified FX rate to 7.20 CNY/USD
    fx_res = admin.post("/api/admin/skus/cost-basis", json={"fx_usd_cny": 7.20}).json()
    assert fx_res["ok"] is True and fx_res["fx_usd_cny"] == 7.2

    # 2. Upload real factory cost-only sheet (`简称, 产品名称, 单价(元/盒), 单品50盒单价(元/盒), 单品100盒单价(元/盒)`) — NO retail column!
    factory_csv = (
        "简称,产品名称,单价(元/盒),单品50盒单价(元/盒),单品100盒单价(元/盒)\n"
        "RT40,Retatrutide 40mg*10vials,460,395,355\n"
        "SS31,SS-31 Elamipretide 10mg*10vials,360,310,288\n"
    ).encode("utf-8-sig")
    prev_cost = admin.post(
        "/api/admin/skus/parse-preview",
        files={"file": ("2026年11月工厂批发价格.csv", factory_csv, "text/csv")},
    ).json()
    assert prev_cost["suggested_import_scope"] == "COST_ONLY"
    assert prev_cost["suggested_mapping"]["sku_code"] == "简称"
    assert prev_cost["suggested_mapping"]["product_full_name"] == "产品名称"
    assert prev_cost["detected_cost_currency"] == "CNY"
    tmap = {c["source_column"]: c["tier_key"] for c in prev_cost["detected_cost_tier_columns"]}
    assert tmap["单价(元/盒)"] == "cost_1box_cny"
    assert tmap["单品50盒单价(元/盒)"] == "cost_50box_cny"
    assert tmap["单品100盒单价(元/盒)"] == "cost_100box_cny"

    imp_cost = admin.post(
        "/api/admin/skus/confirm-import",
        json={
            "filename": "2026年11月工厂批发价格.csv",
            "rows": prev_cost["all_rows"],
            "import_scope": "COST_ONLY",
            "cost_currency": "CNY",
            "mapping": prev_cost["suggested_mapping"],
            "cost_tier_columns": prev_cost["detected_cost_tier_columns"],
            "import_mode": "INCREMENTAL",
        },
    ).json()
    assert imp_cost["ok"] is True
    cat_after_cost = {s["sku_code"]: s for s in imp_cost["sku_catalog"]}
    # Existing RT40 keeps its existing retail price ($198 in seed), while new SS31 is marked `UNPRICED_RETAIL` (0.0, NEVER fake $99!)
    assert cat_after_cost["RT40"]["retail_price_usd"] == 198.0
    assert cat_after_cost["SS31"]["product_full_name"] == "SS-31 Elamipretide 10mg*10vials"
    assert cat_after_cost["SS31"]["spec_label"] == "10mg*10vials"
    assert cat_after_cost["SS31"]["retail_price_usd"] == 0.0
    assert cat_after_cost["SS31"]["has_retail_price"] is False
    assert cat_after_cost["SS31"]["pricing_status"] == "UNPRICED_RETAIL"
    assert cat_after_cost["SS31"]["low_margin_warning"] is False

    # 3. Upload a SEPARATE Retail Price Sheet in CNY (`简称, 前端售价(元)`) -> converts to USD via 7.20 without touching factory costs!
    retail_cny_csv = (
        "简称,前端售价(元)\n"
        "SS31,720\n"
    ).encode("utf-8-sig")
    prev_ret = admin.post(
        "/api/admin/skus/parse-preview",
        files={"file": ("store_retail_cny.csv", retail_cny_csv, "text/csv")},
    ).json()
    assert prev_ret["suggested_import_scope"] == "RETAIL_ONLY"
    assert prev_ret["detected_retail_currency"] == "CNY"

    imp_ret = admin.post(
        "/api/admin/skus/confirm-import",
        json={
            "filename": "store_retail_cny.csv",
            "rows": prev_ret["all_rows"],
            "import_scope": "RETAIL_ONLY",
            "retail_currency": "CNY",
            "fx_rate": 7.20,
            "mapping": prev_ret["suggested_mapping"],
        },
    ).json()
    ss31_priced = next(s for s in imp_ret["sku_catalog"] if s["sku_code"] == "SS31")
    assert ss31_priced["retail_price_usd"] == 100.0  # 720 CNY / 7.20 = $100.00 USD
    assert ss31_priced["retail_price_cny"] == 720.0
    assert ss31_priced["cost_tiers"]["cost_100box_cny"] == 288.0  # Factory cost preserved untouched!
    assert ss31_priced["effective_cost_usd"] == 40.0  # 288 CNY / 7.20 = $40.00 USD
    assert ss31_priced["has_retail_price"] is True and ss31_priced["pricing_status"] == "READY"

    # 4. Upload a USD-denominated Cost Sheet (`简称, 产品名称, Unit Price ($), 100 Kits (USD)`)
    usd_cost_csv = (
        "简称,产品名称,Unit Price ($),100 Kits (USD)\n"
        "KPV10,KPV Tripeptide 10mg*10vials,$35,$25\n"
    ).encode("utf-8-sig")
    prev_usd = admin.post(
        "/api/admin/skus/parse-preview",
        files={"file": ("overseas_usd_cost.csv", usd_cost_csv, "text/csv")},
    ).json()
    assert prev_usd["detected_cost_currency"] == "USD"
    imp_usd = admin.post(
        "/api/admin/skus/confirm-import",
        json={
            "filename": "overseas_usd_cost.csv",
            "rows": prev_usd["all_rows"],
            "import_scope": "COST_ONLY",
            "cost_currency": "USD",
            "fx_rate": 7.20,
            "mapping": prev_usd["suggested_mapping"],
            "cost_tier_columns": prev_usd["detected_cost_tier_columns"],
        },
    ).json()
    kpv = next(s for s in imp_usd["sku_catalog"] if s["sku_code"] == "KPV10")
    assert kpv["effective_cost_usd"] == 25.0
    assert kpv["effective_cost_cny"] == 180.0  # $25 * 7.20 = 180 CNY


# ---- 8. Offline External Ad Library Import, Longevity Tiering, Lift Ratio, SKU Heat Sync & Compliance Remix ----
def test_v31_8_external_adlib_offline_import_quant_lift_and_feedback(v31_env):
    app, _ = v31_env
    admin = _login(app, "admin", "peptides888")

    # 1. Import Apify JSON (35-day 5-collation evergreen winner with risky competitor medical word + 3-day inactive churn)
    apify_payload = [
        {
            "adArchiveId": "apify_win_9001",
            "pageName": "UltraBioDirect",
            "country": "US",
            "adContent": "RT60 & CGL10 10-Vial Blister Kits in US warehouse. >=99% HPLC COA batch verified, 5-8 days fast shipping. Slimming research supply.",
            "adTitle": "RT60 & CGL10 10-Vial Kits · >=99% COA",
            "adDescription": "US Warehouse · 5-8 Days Delivery",
            "adCallToActionType": "SHOP_NOW",
            "isActive": True,
            "daysRunning": 35,
            "collationCount": 5,
        },
        {
            "adArchiveId": "apify_churn_9002",
            "pageName": "SpamFlashShop",
            "country": "US",
            "adContent": "Flash promo bundle 60% off today only!",
            "adTitle": "Promo Bundle Sale",
            "isActive": False,
            "daysRunning": 3,
            "collationCount": 1,
        },
        {
            "adArchiveId": "apify_obs_9003",
            "pageName": "BrandNewTest",
            "country": "US",
            "adContent": "Just launched testing.",
            "adTitle": "New Test",
            "isActive": True,
            "daysRunning": 4,
            "collationCount": 1,
        },
    ]
    r_apify = admin.post(
        "/api/adlib/import",
        data={"source_tool": "APIFY"},
        files={"file": ("apify_batch.json", json.dumps(apify_payload).encode("utf-8"), "application/json")},
    ).json()
    assert r_apify["ok"] is True
    assert r_apify["tier_breakdown"]["EVERGREEN_WINNER"] == 1
    assert r_apify["tier_breakdown"]["SHORT_LIVED_CHURN"] == 1
    assert r_apify["tier_breakdown"]["OBSERVING"] == 1

    # 2. Import Klipio CSV batch
    klipio_csv = (
        "ad_archive_id,page_name,body,title,is_active,days_running,collation_count\n"
        "klipio_win_9010,BioVialLab,CGL10 10-vial kits >=99% HPLC COA verified ships from US warehouse in 5-8 days.,CGL10 10-Vial Kits COA,true,32,4\n"
    ).encode("utf-8")
    r_klipio = admin.post(
        "/api/adlib/import",
        data={"source_tool": "KLIPIO"},
        files={"file": ("klipio_meta.csv", klipio_csv, "text/csv")},
    ).json()
    assert r_klipio["ok"] is True
    assert r_klipio["tier_breakdown"]["EVERGREEN_WINNER"] == 1

    # 3. Trigger 5-enum tagging (skips OBSERVING noise)
    r_tag = admin.post("/api/adlib/tag-winners", json={"limit": 50}).json()
    assert r_tag["ok"] is True
    assert r_tag["tagged_count"] >= 3
    assert r_tag["skipped_observing_count"] >= 2

    # 4. Query Lift Ratio Formula Leaderboard
    board = admin.get("/api/adlib/formulas").json()
    assert len(board["formulas"]) >= 1
    top_f = board["formulas"][0]
    assert top_f["lift_ratio"] > 1.0
    assert top_f["evidence_trace"]["summary_reason_cn"]

    # 5. Feedback Pathway ①: Sync Top Evergreen SKU heat back to `sku_catalog_margins.external_market_heat`
    sync_r = admin.post("/api/adlib/sync-sku-heat").json()
    assert sync_r["ok"] is True
    assert sync_r["updated_count"] >= 1
    cgl = next(s for s in admin.get("/api/workbench").json()["sku_catalog"] if s["sku_code"] == "CGL10")
    assert cgl["external_market_heat"] in ("HOT_EXPLOSIVE", "RISING")

    # 6. Feedback Pathway ②: Promote formula -> domain_rule_memory + compliance-scrubbed remix brief (no "slimming"!)
    promo = admin.post("/api/adlib/promote-formula", json={"formula_id": top_f["formula_id"], "target_site_id": "s0008"}).json()
    assert promo["ok"] is True
    assert promo["domain_rule"]["status"] == "ACTIVE"
    brief_txt = json.dumps(promo["differentiated_remix_brief"]["compliant_copy_options"], ensure_ascii=False).lower()
    assert "slimming" not in brief_txt
    assert "weight loss" not in brief_txt


def test_v31_10_zero_touch_auto_reports_and_auto_memory_archiving(v31_env):
    """Verifies Daily/Weekly/Monthly reports and Personal/Domain Memory Vault run 100% automatically without manual generate/save calls."""
    app, _ = v31_env
    admin = _login(app, "admin", "peptides888")

    # 1. Create a brand-new site & brand-new buyer -> cockpit IMMEDIATELY has DAILY, WEEKLY, MONTHLY reports & auto rhythm memory!
    s_new = admin.post(
        "/api/admin/sites",
        json={"site_display_name": "阿凯自动站", "current_brand_name": "VialCove", "active_clean_domain": "ak.vialcove.com", "daily_budget_cap_usd": 200.0},
    ).json()["site_id"]
    u_new = admin.post(
        "/api/admin/users",
        json={"buyer_code": "AK", "display_name": "阿凯", "password": "ak123", "site_id": s_new},
    ).json()["user_id"]

    ak = _login(app, "AK", "ak123")
    cp0 = ak.get("/api/me/cockpit").json()
    assert len(cp0["periodic_reports"]["daily"]) >= 1
    assert len(cp0["periodic_reports"]["weekly"]) >= 1
    assert len(cp0["periodic_reports"]["monthly"]) >= 1

    # 2. Upload canonical CSV for 2026-10-06 (2026-W41 / 2026-10) -> auto-generates DAILY, WEEKLY, MONTHLY without calling /api/reports/generate!
    csv_ak = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Purchases\n"
        "2026-10-06,2026-10-06,AK_US_CBO_1006,ad_ak_01,AK_US_LinkCard_1006,US,68.00,800,30,26,0\n"
    ).encode("utf-8")
    assert ak.post("/api/csv/upload", data={"site_id": s_new, "snapshot_kind": "DAILY_CANONICAL"}, files={"file": ("ak_1006.csv", csv_ak, "text/csv")}).status_code == 200

    rpts_after_csv = ak.get("/api/reports/list").json()["reports"]
    assert any(r["report_type"] == "DAILY" and r["period_key"] == "2026-10-06" for r in rpts_after_csv)
    assert any(r["report_type"] == "WEEKLY" and r["period_key"] == "2026-W41" for r in rpts_after_csv)
    assert any(r["report_type"] == "MONTHLY" and r["period_key"] == "2026-10" for r in rpts_after_csv)

    # 3. Delayed order arrives via /api/orders/ingest for 2026-10-06 -> WEEKLY & MONTHLY auto-update (`delayed_backfill_orders == 1`) + AUTO_SQL memory!
    assert admin.post(
        "/api/orders/ingest",
        json={
            "order_id": "ORD_AK_AUTO_1",
            "site_id": s_new,
            "user_id_at_time": u_new,
            "customer_name": "Auto Sync Buyer",
            "customer_email": "auto.sync@lab.org",
            "country_code": "US",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            "gross_paid_usd": 396.0,
            "settlement_date_pt": "2026-10-06",
            "created_at_gmt": "2026-10-06T20:00:00Z",
        },
    ).status_code == 200

    rpts_after_ord = ak.get("/api/reports/list").json()["reports"]
    wk_41 = next(r for r in rpts_after_ord if r["report_type"] == "WEEKLY" and r["period_key"] == "2026-W41")
    mo_10 = next(r for r in rpts_after_ord if r["report_type"] == "MONTHLY" and r["period_key"] == "2026-10")
    assert wk_41["sql_truth"]["paid_orders_cnt"] == 1
    assert wk_41["sql_truth"]["delayed_backfill_orders"] == 1
    assert mo_10["sql_truth"]["paid_orders_cnt"] == 1

    mems_sql = ak.get("/api/memory/personal").json()["memories"]
    assert any(m["source_type"] == "AUTO_SQL" and m["memory_slot"] == "STRENGTH_ZONE" for m in mems_sql)

    # 4. Ask a question in Review Hub -> personal memory is AUTO-SAVED (`AUTO_REVIEW`) without calling /api/memory/personal/upsert!
    sess = ak.post("/api/review/sessions", json={"preset_key": "no_order_bottleneck", "days": 7}).json()["session"]
    last_ai = [m for m in sess["messages"] if m["sender_role"] == "ASSISTANT"][-1]
    assert last_ai["memory_proposal"]["auto_saved"] is True
    mems_after_chat = ak.get("/api/memory/personal").json()["memories"]
    assert any(m["source_type"] == "AUTO_REVIEW" for m in mems_after_chat)


def test_v31_11_standup_radar_playbook_crud_and_zero_jargon_closed_loop(v31_env):
    """Verifies V3.2 Review & Playbook Hub:
    1) Real-time Standup Radar (`UNBOUND_TRACKING`, `OVERSPEND_NO_INTENT`, `LOW_VISIT_RATE`) & 1-click chat prompt linkage;
    2) Real buyer daily todo fulfillment rate mounted into `team_buyer_execution` & zero DB column jargon in replies;
    3) Team Playbook Iron Laws CRUD (`upsert` / `toggle` / `delete`) persisted in SQLite & injected into AI prompts.
    """
    app, _ = v31_env
    admin = _login(app, "admin", "peptides888")
    tech = _login(app, "tech", "tech888")
    # Disable external LLM for deterministic fast verification
    tech.post("/api/ai/config", json={"enabled": False})

    # Upload an un-bound, overspending ($68), low-visit-rate (10 LPV / 20 clicks = 50% < 75%) ad on s0008
    bad_csv = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery status,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Purchases\n"
        "2026-11-19,2026-11-19,GH_US_TEST_1119,ad_bleed_99,GH_Wild_Bleeder_Ad,ACTIVE,US,68.00,1200,20,10,0\n"
    ).encode("utf-8")
    gh = _login(app, "GH", "buyer123")
    assert gh.post("/api/csv/upload", data={"site_id": "s0008", "snapshot_kind": "DAILY_CANONICAL"}, files={"file": ("bleed.csv", bad_csv, "text/csv")}).status_code == 200

    wb = admin.get("/api/workbench").json()
    radar = wb["standup_radar"]
    assert radar["all_clear"] is False
    cats = {it["category"] for it in radar["items"]}
    assert "UNBOUND_TRACKING" in cats
    assert "OVERSPEND_NO_INTENT" in cats
    assert "LOW_VISIT_RATE" in cats
    assert all(it.get("ask_prompt") for it in radar["items"])

    # Run `buyer_shortcoming_compare` -> mounts `team_buyer_execution` with real `日报待办兑现率` and zero internal jargon
    sess_cmp = admin.post("/api/review/sessions", json={"preset_key": "buyer_shortcoming_compare", "days": 7}).json()["session"]
    exec_mounted = sess_cmp["mounted_context"].get("team_buyer_execution") or []
    assert len(exec_mounted) >= 1
    assert all("日报待办兑现率" in row for row in exec_mounted)
    ai_reply = [m for m in sess_cmp["messages"] if m["sender_role"] == "ASSISTANT"][-1]["content_md"]
    assert "待办兑现率" in ai_reply
    for forbidden_jargon in ("global_cr_id", "UNATTRIBUTED", "UNREGISTERED", "judgment_baselines", "AUTO_SQL"):
        assert forbidden_jargon not in ai_reply

    # Team Playbook CRUD: create -> verify injected into prompt -> pause -> verify NOT injected -> delete!
    custom_rule_phrase = "凡单盒毛利低于22美元的引流款严禁单独投冷流广告，必须绑定两盒阶梯装"
    up_res = admin.post(
        "/api/memory/domain-rules/upsert",
        json={
            "title_cn": "低毛利引流款阶梯捆绑铁律",
            "rule_text_cn": custom_rule_phrase,
            "source_label": "复盘提炼",
        },
    ).json()
    assert up_res["ok"] is True
    rid = up_res["rule"]["rule_id"]
    assert up_res["rule"]["source_label_cn"] == "复盘提炼"

    sess_with_rule = admin.post("/api/review/sessions", json={"question": "检查当前主推配品策略", "days": 7}).json()["session"]
    prompt_snap = [m for m in sess_with_rule["messages"] if m["sender_role"] == "ASSISTANT"][-1]["prompt_snapshot_text"]
    assert custom_rule_phrase in prompt_snap
    assert "R_PLAYBOOK_" not in prompt_snap  # Zero internal rule_code leaked into prompt!

    # Pause rule -> no longer injected
    tog_res = admin.post(f"/api/memory/domain-rules/{rid}/toggle", json={"is_active": False}).json()
    assert tog_res["rule"]["status"] == "PAUSED"
    sess_paused = admin.post("/api/review/sessions", json={"question": "再次检查配品", "days": 7}).json()["session"]
    prompt_paused = [m for m in sess_paused["messages"] if m["sender_role"] == "ASSISTANT"][-1]["prompt_snapshot_text"]
    assert custom_rule_phrase not in prompt_paused

    # Delete rule -> permanently removed
    del_res = admin.post(f"/api/memory/domain-rules/{rid}/delete").json()
    assert del_res["ok"] is True
    assert not any(r["rule_id"] == rid for r in del_res["rules"])

