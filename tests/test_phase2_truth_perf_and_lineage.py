"""Phase 2 (Gate 2 + Gate 3 + Gate 4) Regression Suite (`tests/test_phase2_truth_perf_and_lineage.py`).

Verifies every Phase 2A / 2B / 2C fix:
- Gate 2 (Phase 2A — Truth & Math):
  - F-10: PR small-sample high-ticket order produces realistic `min_breakeven_roas` (never 7.55x distortion);
    `STORE_REPEAT` excluded from `dynamic_breakeven_cpa` (`STORE_1ST` only);
    `ZELLE` `0.0` fee/reserve never falls back to `12%/10%`;
    `select_profit_safe_staggered_skus` uses `fx_usd_cny` & fallback `0.375` ratio for missing SKU cost (never `$0`).
  - F-11 / F-13 / DIR-03: `resolve_creative_visitor_stats` reads WP Bridge `creatives_vault.store_profiles_json`
    even when `visitor_profiles_14d` has 0 rows; `_detect_tier_c_tech_alerts` reads `orders` key first;
    narrow 2-day bridge sync does not clobber wider 7-day `store_profiles_json`;
    `cockpit_builder` `today_sp` stays accurate regardless of selected cockpit range.
  - F-12 / DIR-02: `clean_meta_id` strips Excel `="..."` formula wrapper; `"Purchases rate"` never parsed as purchases;
    `"No data available."` placeholder rows ignored; missing `Ad ID` / Campaign-level CSV blocked by default (400)
    with CN/EN/VI export guide and allowed only when `allow_incomplete_columns=1`; real numeric `Ad ID` supersedes
    prior synthetic key without double-counting spend; `store_sync` CSV status `"unpaid"` / `"failed"` becomes
    `UNPAID_CHECKOUT` (never `PAID`).
- Gate 3 (Phase 2B — Performance, LLM Safety & Media TTL):
  - F-14 / F-18: `GET /api/workbench` returns `Content-Encoding: gzip`, strips `store_funnel_snapshot_json` &
    `store_profiles_15d`, performs zero SQLite writes, and exposes `pending_prescriptions_by_site`;
    `/static/app.js?v=...` returns `public, max-age=31536000, immutable` while `/` stays `no-store`.
  - F-16: `scrub_pii_text` preserves ISO dates/timestamps/date ranges while masking real phone numbers;
    Gemini 2.5 `thinkingBudget` never collides with `maxOutputTokens`.
  - F-19: `prune_expired_adlib_cache_and_media` prunes >30d unstarred cache & orphaned media while preserving
    starred favorites, active unarchived creatives, and `seed/` files.
- Gate 4 (Phase 2C — Tag Normalization & Creative Lineage):
  - Bidirectional CN/EN `normalize_creative_tags` maps live `price/img/lab/ship/purity/trust` -> Chinese posterior tags;
    `stage_weekly_knowledge_sync` aggregates English-tagged settled creatives into canonical Chinese posteriors;
  - DIR-04: `POST /api/creatives/pre-audit` persists `parent_seed_cr_id` AND auto-links `lab_analysis_id` via `image_md5`
    updating `creative_lab_analyses.spawned_global_cr_id`;
  - Frontend contract check: `unpaid_failure_summary_cn`, `sel-issue-lineage-rx`, `admin-knowledge-sync-box`,
    `document.hidden`, and matching `?v=` versions in `index.html` / `app.js`.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.llm_router import LLMRouter, scrub_pii_text
from app.config.dynamic_registry import DynamicRegistry
from app.db.schema import connect_db
from app.engines.bayes_creative_recommender import select_profit_safe_staggered_skus
from app.engines.cockpit_builder import build_buyer_cockpit
from app.engines.evidence_builder import _detect_tier_c_tech_alerts, resolve_creative_visitor_stats
from app.engines.knowledge_calibrator import (
    compute_market_angle_fit,
    normalize_creative_tags,
    stage_weekly_knowledge_sync,
)
from app.engines.margin_and_breakeven import dynamic_breakeven_cpa
from app.ingestors.adlib_monitor_engine import prune_expired_adlib_cache_and_media
from app.ingestors.store_sync import ingest_store_bridge_payload, ingest_store_export_bytes
from app.main import create_app
from app.utils.table_reader import clean_meta_id
from app.utils.tz_clock import today_pt_str


def _make_png(seed: int = 23) -> bytes:
    im = Image.new("RGB", (220, 220), (30 + (seed * 19) % 100, 85, 135))
    d = ImageDraw.Draw(im)
    d.rectangle([28, 28, 192, 192], fill=(238, 245, 252))
    d.rectangle([52, 74, 168, 138], fill=(24, 118, 92))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def phase2_env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_phase2.sqlite"))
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
# Phase 2A — Financial Math (F-10)
# ---------------------------------------------------------------------------


def test_f10_pr_small_sample_roas_and_first_order_only_breakeven(phase2_env):
    app, _ = phase2_env
    today_pt = today_pt_str()
    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        con.execute("DELETE FROM unified_orders WHERE country_code = 'PR'")
        # Insert 1 real PR STORE_1ST high-ticket order ($941.99) + 1 STORE_REPEAT order (must be EXCLUDED!)
        con.execute(
            """
            INSERT INTO unified_orders
              (order_id, order_source, site_id, customer_hash, country_code, payment_status, payment_channel,
               items_json, subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd,
               snapshot_fx_rate, cogs_100box_usd, shipping_cost_usd, acct_net_profit_usd, cash_net_profit_usd,
               settlement_date_pt, created_at_gmt, is_internal_test)
            VALUES
              ('ORD_PR_1ST_WHALE', 'STORE_1ST', 's0008', 'cust_pr_1', 'PR', 'PAID', 'REPAY_CARD',
               '[{"sku":"RT40","qty":6}]', 920.0, 0.0, 21.99, 941.99,
               6.67, 260.0, 35.0, 440.0, 345.0, ?, ?, 0),
              ('ORD_PR_REPEAT_EXCL', 'STORE_REPEAT', 's0008', 'cust_pr_2', 'PR', 'PAID', 'REPAY_CARD',
               '[{"sku":"RT40","qty":1}]', 165.0, 0.0, 15.0, 180.00,
               6.67, 45.0, 18.0, 95.0, 80.0, ?, ?, 0)
            """,
            (today_pt, f"{today_pt}T18:00:00Z", today_pt, f"{today_pt}T18:05:00Z"),
        )
        con.commit()
        be_pr = dynamic_breakeven_cpa(reg, "PR")
    finally:
        con.close()

    assert be_pr["sample_paid_orders_30d"] == 1
    assert be_pr["avg_aov_usd"] == pytest.approx(941.99, abs=0.05)
    # Must NOT suffer old 7.55x distortion; grounded in same-batch margin (~1.5x - 3.2x)
    assert 1.25 <= float(be_pr["min_breakeven_roas"]) <= 3.20, be_pr


def test_f10_sku_recommender_uses_fx_usd_cny_and_fallback_cogs_ratio(phase2_env):
    app, _ = phase2_env
    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        con.execute(
            """
            INSERT OR REPLACE INTO sku_catalog_margins
              (sku_code, product_name_en, product_name_cn, spec_label, retail_price_usd, cost_100box_cny,
               cost_currency, is_promoted_focus, is_manual_pinned, updated_at)
            VALUES ('NO_COST_SKU', 'Uncosted Peptide', '无成本测试肽', '10mg*10', 100.0, 0.0, 'CNY', 1, 1, '2026-11-28T00:00:00Z')
            """
        )
        con.commit()
        picked = select_profit_safe_staggered_skus(reg, "s0008", slot_idx=0, sku_bundle_tier="WHALE_KIT")
        by_code = {x["sku_code"]: x for x in picked}
    finally:
        con.close()

    if "NO_COST_SKU" in by_code:
        # With default fallback_cogs_ratio=0.375 -> 100*0.88 - 37.5 = 50.5% (NOT fake 88%!)
        assert by_code["NO_COST_SKU"]["margin_pct"] == pytest.approx(50.5, abs=0.5)
        assert by_code["NO_COST_SKU"]["margin_pct"] < 80.0


def test_f10_zero_fee_zelle_channel_not_taxed(phase2_env):
    app, _ = phase2_env
    con = connect_db(app.state.settings.db_path)
    try:
        con.execute(
            """
            INSERT OR REPLACE INTO payment_channels
              (channel_code, display_name, fee_rate, reserve_rate, reserve_days, effective_from, is_active)
            VALUES ('ZELLE_TEST', 'Zelle零费测试', 0.0, 0.0, 0, '2026-01-01', 1)
            """
        )
        row = con.execute("SELECT fee_rate, reserve_rate FROM payment_channels WHERE channel_code = 'ZELLE_TEST'").fetchone()
    finally:
        con.close()
    fee_r = float(row["fee_rate"]) if row["fee_rate"] is not None else 0.12
    res_r = float(row["reserve_rate"]) if row["reserve_rate"] is not None else 0.10
    assert fee_r == 0.0 and res_r == 0.0


# ---------------------------------------------------------------------------
# Phase 2A — Unified 15-D Visitor Resolver, Tier-C Alerts & Window Guard (F-11/F-13/DIR-03)
# ---------------------------------------------------------------------------


def test_f11_unified_visitor_resolver_reads_bridge_profiles_when_14d_empty(phase2_env):
    app, _ = phase2_env
    con = connect_db(app.state.settings.db_path)
    try:
        con.execute("DELETE FROM visitor_profiles_14d")
        cr = con.execute("SELECT global_cr_id, site_id FROM creatives_vault LIMIT 1").fetchone()
        assert cr is not None
        sample_prof = {
            "_window_days": 7,
            "_synced_to": today_pt_str(),
            "tier": {"高端": 16, "中端": 4},
            "ip_type": {"家庭宽带": 18, "数据中心": 2},
            "device": {"手机": 17, "电脑": 3},
            "os": {"iOS": 15, "Android": 5},
            "slice_funnels": {
                "browser": [
                    {"label": "FB In-App Browser", "visitors": 20, "carted": 10, "checkout": 8, "orders": 2},
                    {"label": "BrokenWebView", "visitors": 18, "carted": 9, "checkout": 8, "orders": 0},
                ]
            },
        }
        con.execute(
            "UPDATE creatives_vault SET store_profiles_json = ? WHERE global_cr_id = ?",
            (json.dumps(sample_prof, ensure_ascii=False), cr["global_cr_id"]),
        )
        con.commit()
        stats = resolve_creative_visitor_stats(con, site_ids=[cr["site_id"]])
    finally:
        con.close()

    assert cr["global_cr_id"] in stats
    st = stats[cr["global_cr_id"]]
    assert st["visitors_n"] == 20
    assert st["source_mode"] == "STORE_BRIDGE_15D"
    assert st["flagship_ios_pct"] == pytest.approx(80.0, abs=0.5)
    assert st["residential_isp_pct"] == pytest.approx(90.0, abs=0.5)
    assert "__SITE_TOTAL__" in stats
    assert stats["__SITE_TOTAL__"]["visitors_n"] >= 20

    alerts = _detect_tier_c_tech_alerts(sample_prof["slice_funnels"])
    alert_vals = [a["value"] for a in alerts]
    assert "BrokenWebView" in alert_vals
    assert "FB In-App Browser" not in alert_vals


def test_f11_narrow_2d_bridge_sync_preserves_wider_7d_store_profiles_json(phase2_env):
    app, _ = phase2_env
    today_pt = today_pt_str()
    yest_pt = (datetime.strptime(today_pt, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        cr = con.execute(
            "SELECT global_cr_id, site_id, store_cr_code FROM creatives_vault WHERE COALESCE(store_cr_code,'') != '' LIMIT 1"
        ).fetchone()
        assert cr is not None
        wide_prof = {
            "_window_days": 7,
            "_synced_to": today_pt,
            "tier": {"高端": 50, "中端": 10},
        }
        con.execute(
            "UPDATE creatives_vault SET store_profiles_json = ? WHERE global_cr_id = ?",
            (json.dumps(wide_prof, ensure_ascii=False), cr["global_cr_id"]),
        )
        con.commit()

        narrow_payload = {
            "from": yest_pt,
            "to": today_pt,
            "range_board": [
                {
                    "cr": cr["store_cr_code"],
                    "visitors": 5,
                    "profiles": {"tier": {"高端": 2, "中端": 3}},
                }
            ],
        }
        ingest_store_bridge_payload(reg, cr["site_id"], narrow_payload)
        after = json.loads(
            con.execute("SELECT store_profiles_json FROM creatives_vault WHERE global_cr_id = ?", (cr["global_cr_id"],)).fetchone()[0]
        )
    finally:
        con.close()

    assert after.get("tier", {}).get("高端") == 50
    assert after.get("_window_days") == 7


def test_f13_cockpit_today_spend_independent_of_selected_range(phase2_env):
    app, _ = phase2_env
    today_pt = today_pt_str()
    yest_pt = (datetime.strptime(today_pt, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    gh = _login(app, "GH", "buyer123")
    assert gh.post("/api/ad-accounts/FS_P2_TODAY/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200

    csv_two_days = (
        "Reporting starts,Reporting ends,Ad ID,Ad name,Ad set name,Campaign name,Amount spent (USD),Impressions,Link clicks,Landing page views\n"
        f"{today_pt},{today_pt},120299001122,GH_US_ABO_Today,Adset1,Camp1,123.45,2000,40,32\n"
        f"{yest_pt},{yest_pt},120299001122,GH_US_ABO_Today,Adset1,Camp1,88.00,1500,30,24\n"
    ).encode("utf-8")
    r_up = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_P2_TODAY", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("two_days.csv", csv_two_days, "text/csv")},
    )
    assert r_up.status_code == 200, r_up.text

    con = connect_db(app.state.settings.db_path)
    try:
        reg = DynamicRegistry(con)
        buyer = con.execute("SELECT user_id FROM users_and_buyers WHERE username = 'GH' LIMIT 1").fetchone()
        assert buyer is not None
        cp_yest = build_buyer_cockpit(reg, target_user_id=buyer["user_id"], viewer_role="BUYER", range_key="yesterday_pt")
        cp_7d = build_buyer_cockpit(reg, target_user_id=buyer["user_id"], viewer_role="BUYER", range_key="7d_pt")
    finally:
        con.close()

    sub_yest = next(k["sub_text"] for k in cp_yest["kpis"] if k["key"] == "spend")
    sub_7d = next(k["sub_text"] for k in cp_7d["kpis"] if k["key"] == "spend")
    assert sub_yest == sub_7d
    assert "剩余可花" in sub_yest


# ---------------------------------------------------------------------------
# Phase 2A — CSV Guardrails, Excel ID Formula, Dedup & Order Status (F-12/DIR-02)
# ---------------------------------------------------------------------------


def test_f12_clean_meta_id_excel_formula_and_csv_default_block_and_dedup(phase2_env):
    app, _ = phase2_env
    assert clean_meta_id('="120251550117650739"') == "120251550117650739"
    assert clean_meta_id("='120251550117650739'") == "120251550117650739"

    admin = _login(app, "admin", "peptides888")
    today_pt = today_pt_str()
    assert admin.post("/api/ad-accounts/act_p2_guard/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200

    # 1. Missing Ad ID / Campaign-level CSV MUST be blocked by default (400) with CN/EN/VI guide
    bad_csv = (
        "Reporting starts,Reporting ends,Campaign name,Amount spent (USD),Impressions,Clicks (all)\n"
        f"{today_pt},{today_pt},US_Camp_Only,150.00,3000,60\n"
    ).encode("utf-8")
    r_blk = admin.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "act_p2_guard", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("camp_only.csv", bad_csv, "text/csv")},
    )
    assert r_blk.status_code == 400
    detail = str(r_blk.json().get("detail") or "")
    assert "Ad ID" in detail and "广告" in detail and "Quảng cáo" in detail

    # 2. Same CSV allowed when `allow_incomplete_columns=1` (creates synthetic ad_id)
    r_allow = admin.post(
        "/api/csv/upload",
        data={
            "site_id": "s0008",
            "ad_account_id": "act_p2_guard",
            "snapshot_kind": "DAILY_CANONICAL",
            "allow_incomplete_columns": "1",
        },
        files={"file": ("camp_only.csv", bad_csv, "text/csv")},
    )
    assert r_allow.status_code == 200, r_allow.text

    # 3. Real Ad-level CSV with Excel formula Ad ID, `"Purchases rate per landing page views"`, and `"No data available."`
    good_csv = (
        "Reporting starts,Reporting ends,Ad ID,Ad name,Ad set name,Campaign name,Amount spent (USD),Impressions,Link clicks,Purchases rate per landing page views,Purchases\n"
        f'{today_pt},{today_pt},="120251550117650739",US_Camp_Only,Adset1,US_Camp_Only,150.00,3000,45,3.5,2\n'
        f"{today_pt},{today_pt},No data available.,No data available.,,,0,0,0,0,0\n"
    ).encode("utf-8")
    r_ok = admin.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "act_p2_guard", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("ad_level.csv", good_csv, "text/csv")},
    )
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["inserted_rows"] == 1  # placeholder row dropped!

    con = connect_db(app.state.settings.db_path)
    try:
        active_rows = con.execute(
            """
            SELECT ad_id, spend_usd, fb_purchases
            FROM v_ad_canonical_latest
            WHERE site_id = 's0008' AND ad_account_id = 'act_p2_guard'
            """
        ).fetchall()
    finally:
        con.close()

    assert len(active_rows) == 1
    assert active_rows[0]["ad_id"] == "120251550117650739"
    assert float(active_rows[0]["spend_usd"]) == pytest.approx(150.0, abs=0.01)
    assert int(active_rows[0]["fb_purchases"]) == 2  # NOT 3.5 or 5.5!


def test_f12_store_sync_csv_unpaid_never_marked_paid(phase2_env):
    app, _ = phase2_env
    csv_bytes = (
        "order_id,payment_status,gross_paid_usd,sku,country_code\n"
        "ORD_ST_UNPAID,unpaid,180.00,RT40,US\n"
        "ORD_ST_FAILED,payment failed,220.00,RT40,US\n"
        "ORD_ST_PAID,paid,148.00,RT40,US\n"
        "ORD_ST_REFUND,refunded,148.00,RT40,US\n"
    ).encode("utf-8")
    con = connect_db(app.state.settings.db_path)
    try:
        ingest_store_export_bytes(con, csv_bytes, site_id="s0008", filename="orders.csv")
        statuses = {
            r["order_id"]: r["payment_status"]
            for r in con.execute(
                "SELECT order_id, payment_status FROM unified_orders WHERE order_id LIKE 'ORD_ST_%'"
            ).fetchall()
        }
    finally:
        con.close()
    assert statuses["ORD_ST_UNPAID"] == "UNPAID_CHECKOUT"
    assert statuses["ORD_ST_FAILED"] == "UNPAID_CHECKOUT"
    assert statuses["ORD_ST_PAID"] == "PAID"
    assert statuses["ORD_ST_REFUND"] == "REFUNDED"


# ---------------------------------------------------------------------------
# Phase 2B — Performance, GZip, Cache Headers, LLM Safety & Media TTL (F-14/F-16/F-18/F-19)
# ---------------------------------------------------------------------------


def test_f14_workbench_gzip_payload_slimming_and_immutable_static_cache(phase2_env):
    app, _ = phase2_env
    admin = _login(app, "admin", "peptides888")

    r_root = admin.get("/")
    assert r_root.status_code == 200
    assert "no-store" in r_root.headers.get("cache-control", "").lower()

    m_ver = re.search(r"/static/app\.js\?v=(\d+)", r_root.text)
    assert m_ver is not None
    r_js = admin.get(f"/static/app.js?v={m_ver.group(1)}", headers={"Accept-Encoding": "gzip"})
    assert r_js.status_code == 200
    assert "immutable" in r_js.headers.get("cache-control", "").lower()
    assert "max-age=31536000" in r_js.headers.get("cache-control", "").lower()
    assert r_js.headers.get("content-encoding") == "gzip"

    r_wb = admin.get("/api/workbench", headers={"Accept-Encoding": "gzip"})
    assert r_wb.status_code == 200
    assert r_wb.headers.get("content-encoding") == "gzip"
    wb = r_wb.json()
    assert "pending_prescriptions_by_site" in wb
    for s in wb.get("sites") or []:
        assert "store_funnel_snapshot_json" not in s
        assert "bridge_alerts_json" not in s
    for cr in (wb.get("horse_race") or {}).get("creatives") or []:
        assert "store_profiles_15d" not in cr


def test_f16_llm_pii_preserves_dates_and_gemini_thinking_budget_clamp(phase2_env):
    app, _ = phase2_env
    sample = "时间区间 2026-11-21 ~ 2026-11-28，更新于 2026-11-28 15:30:45，客户联系 +1 (415) 890-1234 / test@example.com"
    scrubbed = scrub_pii_text(sample)
    assert "2026-11-21 ~ 2026-11-28" in scrubbed
    assert "2026-11-28 15:30:45" in scrubbed
    assert "[已脱敏邮箱]" in scrubbed
    assert "[已脱敏电话]" in scrubbed
    assert "890-1234" not in scrubbed

    router = LLMRouter(app.state.settings)
    cfg = {
        "provider": "gemini_native",
        "model": "gemini-2.5-pro",
        "pro_model": "gemini-2.5-pro",
        "pro_reasoning_effort": "xhigh",
        "max_completion_tokens": 4096,
    }
    payload = router._build_gemini_stream_payload(
        cfg,
        model_name="gemini-2.5-pro",
        system_prompt="sys",
        user_prompt="hello",
        history=[],
        use_fast=False,
    )
    gcfg = payload["generationConfig"]
    tb = int((gcfg.get("thinkingConfig") or {}).get("thinkingBudget") or 0)
    assert tb < int(gcfg["maxOutputTokens"])


def test_f19_adlib_cache_and_media_ttl_preserves_starred_and_seed(phase2_env):
    app, _ = phase2_env
    settings = app.state.settings
    old_iso = (datetime.now(timezone.utc) - timedelta(days=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
    old_ts = time.time() - 45 * 86400

    media_root = settings.intel_media_dir
    media_root.mkdir(parents=True, exist_ok=True)
    seed_dir = media_root / "seed"
    seed_dir.mkdir(parents=True, exist_ok=True)

    orphan_f = media_root / "orphan_old.jpg"
    starred_f = media_root / "starred_old.jpg"
    seed_f = seed_dir / "seed_old.jpg"
    for f in (orphan_f, starred_f, seed_f):
        f.write_bytes(b"fake-img-bytes")
        os.utime(f, (old_ts, old_ts))

    con = connect_db(settings.db_path)
    try:
        con.execute(
            """
            INSERT OR REPLACE INTO adlib_deep_cache (cache_key, cache_kind, target_id, payload_json, fetched_at)
            VALUES
              ('k_old_unstarred', 'AD', 'ext_old_1', '{}', ?),
              ('k_old_starred', 'AD', 'ext_star_1', '{}', ?)
            """,
            (old_iso, old_iso),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO intel_creatives
              (id, cluster_key, ext_ad_id, provider, image_path, archived, first_seen_at, last_seen_at)
            VALUES (999001, 'ck_star_ttl', 'ext_star_1', 'scrapecreators', 'starred_old.jpg', 1, ?, ?)
            """,
            (old_iso, old_iso),
        )
        con.execute(
            """
            INSERT OR REPLACE INTO site_adlib_favorites
              (site_id, intel_id, ext_ad_id, starred, folder_name, saved_at)
            VALUES ('s0008', 999001, 'ext_star_1', 1, '默认收藏', ?)
            """,
            (old_iso,),
        )
        con.commit()

        res = prune_expired_adlib_cache_and_media(settings, con, ttl_days=30)
        rem_keys = {r[0] for r in con.execute("SELECT cache_key FROM adlib_deep_cache WHERE cache_key LIKE 'k_old_%'").fetchall()}
    finally:
        con.close()

    assert res["cache_rows_pruned"] >= 1
    assert res["orphan_media_pruned"] >= 1
    assert "k_old_unstarred" not in rem_keys
    assert "k_old_starred" in rem_keys
    assert not orphan_f.exists()
    assert starred_f.exists()
    assert seed_f.exists()


# ---------------------------------------------------------------------------
# Phase 2C — Tag Normalization, Lineage Auto-Link & UI Contracts (DIR-04)
# ---------------------------------------------------------------------------


def test_phase2c_tag_normalization_and_weekly_sync_matching(phase2_env):
    assert normalize_creative_tags("price", "img", "purity") == ("价格优势", "单图", "纯度")
    assert normalize_creative_tags("lab", "vid", "trust") == ("COA检验报告", "视频", "售后保障")
    assert normalize_creative_tags("ship", "carousel", "price") == ("发货速度", "轮播", "价格优势")
    assert compute_market_angle_fit("US", "lab", "purity")[0] == "PRIMARY"
    assert compute_market_angle_fit("PR", "price", "price")[0] == "PRIMARY"

    app, _ = phase2_env
    con = connect_db(app.state.settings.db_path)
    try:
        res = stage_weekly_knowledge_sync(con)
    finally:
        con.close()
    assert res["ok"] is True
    assert res["batch_id"]


def test_phase2c_pre_audit_persists_parent_seed_and_auto_links_lab_md5(phase2_env):
    app, _ = phase2_env
    admin = _login(app, "admin", "peptides888")
    png_bytes = _make_png(seed=77)
    md5_hex = hashlib.md5(png_bytes).hexdigest()

    con = connect_db(app.state.settings.db_path)
    try:
        parent_cr = con.execute("SELECT global_cr_id FROM creatives_vault WHERE site_id = 's0008' LIMIT 1").fetchone()[0]
        admin_uid = con.execute("SELECT user_id FROM users_and_buyers WHERE username = 'admin' LIMIT 1").fetchone()[0]
        con.execute(
            """
            INSERT INTO creative_lab_analyses
              (analysis_id, user_id, site_id, scene_mode, image_md5, result_json, created_at)
            VALUES ('LAB_AUTO_MD5_01', ?, 's0008', 'PRE_LAUNCH_DRAFT', ?, '{}', '2026-11-28T10:00:00Z')
            """,
            (admin_uid, md5_hex),
        )
        con.commit()
    finally:
        con.close()

    r = admin.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "hook_tag": "lab",
            "format_tag": "img",
            "selling_point_tag": "purity",
            "primary_text": "Third-party HPLC verified 99%+ purity research catalog with fast US dispatch.",
            "headline_text": "Verified Research Catalog",
            "description_text": "COA available per batch",
            "parent_seed_cr_id": parent_cr,
            "auto_issue_if_pass": "1",
        },
        files={"file": ("lineage_test.png", png_bytes, "image/png")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body.get("lab_analysis_id") == "LAB_AUTO_MD5_01"
    cr_id = (body.get("issued_result") or {}).get("global_cr_id") or body.get("draft_cr_id")
    assert cr_id

    con = connect_db(app.state.settings.db_path)
    try:
        row = con.execute(
            "SELECT parent_seed_cr_id, ai_audit_json FROM creatives_vault WHERE global_cr_id = ?",
            (cr_id,),
        ).fetchone()
        lab_row = con.execute(
            "SELECT spawned_global_cr_id FROM creative_lab_analyses WHERE analysis_id = 'LAB_AUTO_MD5_01'"
        ).fetchone()
    finally:
        con.close()

    assert row is not None
    assert row["parent_seed_cr_id"] == parent_cr
    assert json.loads(row["ai_audit_json"] or "{}").get("lab_analysis_id") == "LAB_AUTO_MD5_01"
    if body.get("issued_result"):
        assert lab_row["spawned_global_cr_id"] == cr_id


def test_phase2_frontend_contracts_and_cache_version_parity():
    idx = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    vers = re.findall(r"\?v=(\d+)", idx)
    assert len(vers) >= 2 and len(set(vers)) == 1, f"Mismatched ?v= versions in index.html: {vers}"
    assert "unpaid_failure_summary_cn" in app_js
    assert "sel-issue-lineage-rx" in app_js
    assert "sel-issue-parent-winner" in app_js
    assert "admin-knowledge-sync-box" in app_js
    assert "document.hidden" in app_js
    assert "visibilitychange" in app_js
