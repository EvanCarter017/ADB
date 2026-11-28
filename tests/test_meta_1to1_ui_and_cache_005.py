"""Regression Suite for Plan 005 (`tests/test_meta_1to1_ui_and_cache_005.py`).

Verifies:
1. `app/static/app.js` passes `node --check`, contains zero occurrences of `"creatives_skus"`,
   `"原生网站链接大卡片"`, or `"普通单图贴"`, and contains 1:1 official Meta Ads Manager (`广告管理工具`)
   Simplified Chinese labels (`"赋能型广告系列预算"`, `"切换到原始受众选项"`, `"手动版位"`,
   `"进阶赋能型创意"`, `"多广告主广告"`, `"去逛逛"`).
2. `POST /api/admin/sites` persists `default_age_range`, `allowed_publishers`, `has_cloak_enabled`,
   and `capi_primary_slot` across `GET /api/workbench` (`sites` + `battle_blueprints_1600`) and
   `pre-audit` / `confirm-link` `meta_ads_setup_card` (with `"SINGLE_IMAGE_VIDEO"` parity).
3. `BUYER` `GET /api/workbench` exposes sanitized `ad_accounts` (zero financial/vendor keys) and
   `pause_immediately_ads` + `/api/me/cockpit` `active_campaign_actions` expose `ad_account_id`.
4. Multi-day wild ads with blank `ad_id == ""` deduplicate in `leaderboard.wild_ads` and reclaim
   cleanly by `ad_name` via `POST /api/store/{site_id}/reclaim-ads` (`reclaimed_count >= 1`).
5. Calling `upsert_auto_memory_dedup` twice with identical inputs leaves `updated_at` unchanged on
   the 2nd call, and `list_creative_lab_history` scopes `build_horse_race_war_room` to spawned sites.
"""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.creative_analyzer import list_creative_lab_history
from app.ai.memory_vault import upsert_auto_memory_dedup
from app.db.schema import connect_db
from app.main import create_app


def _make_distinct_png(seed: int) -> bytes:
    im = Image.new("RGB", (260, 260), color=((seed * 37) % 200 + 30, (seed * 73) % 200 + 30, 140))
    draw = ImageDraw.Draw(im)
    draw.rectangle([20, 24, 240, 118], fill=(245, 245, 245))
    draw.ellipse([40 + (seed * 17) % 80, 60, 220, 235], fill=((seed * 97) % 200 + 25, 110, 175))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def env_005(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_005.sqlite"))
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


def test_1_app_js_syntax_zero_fake_labels_and_meta_1to1_terminology():
    js_path = ROOT / "app" / "static" / "app.js"
    js_src = js_path.read_text(encoding="utf-8")

    fallback_node = Path(
        r"C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe"
    )
    node_bin = shutil.which("node") or (str(fallback_node) if fallback_node.exists() else None)
    assert node_bin is not None, "Node binary required to validate app.js syntax"
    chk = subprocess.run([node_bin, "--check", str(js_path)], capture_output=True, text=True)
    assert chk.returncode == 0, f"app.js syntax error: {chk.stderr}"

    for legacy_fake in ("creatives_skus", "原生网站链接大卡片", "普通单图贴", 'id="rec-sel-'):
        assert legacy_fake not in js_src, f"Legacy fake UI token '{legacy_fake}' still in app.js"

    for real_meta_label in (
        "赋能型广告系列预算",
        "转化发生的位置",
        "成效目标",
        "切换到原始受众选项",
        "手动版位",
        "进阶赋能型创意",
        "多广告主广告",
        "去逛逛",
        "SINGLE_IMAGE_VIDEO",
        'name="ad_account_id"',
    ):
        assert real_meta_label in js_src, f"Expected 1:1 Meta label '{real_meta_label}' missing in app.js"


def test_2_admin_site_upsert_persists_targeting_and_meta_ads_setup_card(env_005):
    app, _ = env_005
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    up_resp = admin.post(
        "/api/admin/sites",
        json={
            "site_id": "s0008",
            "default_age_range": "35-65+",
            "allowed_publishers": ["facebook"],
            "allowed_devices": ["mobile"],
            "has_cloak_enabled": 1,
            "capi_primary_slot": "s0008_slot_99",
        },
    )
    assert up_resp.status_code == 200, up_resp.text

    wb = gh.get("/api/workbench").json()
    s8 = next(s for s in wb["sites"] if s["site_id"] == "s0008")
    bp8 = next(b for b in wb["battle_blueprints_1600"] if b["site_id"] == "s0008")

    assert s8["default_age_range"] == "35-65+"
    assert s8["allowed_publishers"] == ["facebook"]
    assert s8["capi_primary_slot"] == "s0008_slot_99"
    assert bp8["default_age_range"] == "35-65+"
    assert bp8["allowed_publishers"] == ["facebook"]
    assert bp8["has_cloak_enabled"] is True

    aud = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "SINGLE_IMAGE_VIDEO",
            "primary_text": "HPLC >=99% Batch COA Verified (RT40 10-Vial Kits). Shop online with pricing on our website.",
            "headline_text": "PureLyo · RT40 10-Vial Kits",
            "description_text": "Cold Storage · 5-8 Days US Delivery",
            "page_name_used": "PureLyo Official Supply",
        },
        files={"file": ("single_meta.png", _make_distinct_png(505), "image/png")},
    )
    assert aud.status_code == 200, aud.text
    aud_j = aud.json()
    assert "FORMAT_LINK_CARD" in aud_j["detected_features"]
    card = aud_j["meta_ads_setup_card"]
    assert card["default_age_range"] == "35-65+"
    assert card["allowed_publishers"] == ["facebook"]
    assert card["has_cloak_enabled"] is True
    assert "35-65+" in card["layer2_adset"]["audience_cn"]
    assert "手动版位" in card["layer2_adset"]["placements_cn"]
    assert "进阶赋能型创意" in card["layer3_ad"]["advantage_plus_creative_cn"]

    iss = gh.post("/api/creatives/confirm-link", json={"draft_cr_id": aud_j["draft_cr_id"]})
    assert iss.status_code == 200, iss.text
    iss_j = iss.json()
    assert iss_j["ok"] is True
    assert iss_j["meta_ads_setup_card"]["default_age_range"] == "35-65+"
    assert "去逛逛" in iss_j["call_to_action"]


def test_3_buyer_workbench_sanitized_ad_accounts_and_stop_loss_account_id(env_005):
    app, _ = env_005
    gh = _login(app, "GH", "buyer123")

    con = connect_db(app.state.settings.db_path)
    try:
        for acc_id, sid, status, bal in (
            ("FS_S0008_01", "s0008", "ACTIVE", 520.0),
            ("FS_S0008_02", "s0008", "ACTIVE", 310.0),
            ("GH_DEAD_BAN_09", "s0008", "BANNED", 95.0),
            ("MG_S0010_01", "s0010", "ACTIVE", 880.0),
        ):
            con.execute(
                """
                INSERT OR REPLACE INTO ad_accounts_ledger (
                    ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                    account_timezone, account_status, total_topup_usd, unexported_burn_usd,
                    refundable_bal_usd, updated_at
                ) VALUES (?, ?, 'V_SEC', 'EntitySecret', 0.06, 'America/Los_Angeles', ?, 2000.0, 40.0, ?, '2026-11-22T00:00:00Z')
                """,
                (acc_id, sid, status, bal),
            )
        con.execute(
            """
            INSERT OR REPLACE INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                lang_tag, landing_type, landing_value, lifecycle_state, cohort_mode, created_at
            ) VALUES (
                's0008_C0508', 's0008', 'C0508', 'US', 'STATIC_IMAGE', 'SINGLE_IMAGE_VIDEO',
                'csv', 'md5_c0508', 'RT40 kits', '纯度', '单图', '纯度',
                '英文', 'CATEGORY', 'all', 'TESTING_ABO', 'standard_abo', '2025-11-15T00:00:00Z'
            )
            """
        )
        con.commit()
    finally:
        con.close()

    csv_stop = (
        "报告开始日期,报告结束日期,广告系列名称,广告组名称,广告名称,国家/地区,投放状态,已花费金额 (USD),展示次数,链接点击量,落地页浏览量,发起结账次数,购物次数\n"
        "2025-11-18,2025-11-21,ABO_US_001_C0508,Set_01,Ad_001_C0508,US,active,68.00,1900,32,29,0,0\n"
    )
    up = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "snapshot_kind": "DAILY_CANONICAL", "ad_account_id": "FS_S0008_02", "allow_incomplete_columns": "1"},
        files={"file": ("s0008_a2.csv", csv_stop.encode("utf-8"), "text/csv")},
    )
    assert up.status_code == 200, up.text

    wb = gh.get("/api/workbench").json()
    accts = wb["ad_accounts"]
    acct_ids = {a["ad_account_id"] for a in accts}
    assert {"FS_S0008_01", "FS_S0008_02"}.issubset(acct_ids)
    assert "GH_DEAD_BAN_09" not in acct_ids
    assert "MG_S0010_01" not in acct_ids

    forbidden_acct_keys = {
        "topup_fee_rate",
        "refundable_bal_usd",
        "total_topup_usd",
        "unexported_burn_usd",
        "vendor_code",
        "owner_entity_name",
    }
    for a in accts:
        assert not (set(a.keys()) & forbidden_acct_keys)
        assert set(a.keys()) == {
            "ad_account_id",
            "site_id",
            "account_timezone",
            "account_status",
            "account_name",
            "bm_note",
            "market_note",
        }

    bp8 = next(b for b in wb["battle_blueprints_1600"] if b["site_id"] == "s0008")
    pause_rows = bp8["pause_immediately_ads"]
    assert any(p["ad_account_id"] == "FS_S0008_02" and "C0508" in p["ad_name"] for p in pause_rows)

    cp = gh.get("/api/me/cockpit").json()
    assert any(a["ad_account_id"] == "FS_S0008_02" for a in cp["active_campaign_actions"])


def test_4_wild_ad_blank_ad_id_dedup_and_reclaim_by_ad_name(env_005):
    app, _ = env_005
    gh = _login(app, "GH", "buyer123")

    con = connect_db(app.state.settings.db_path)
    try:
        con.execute(
            """
            INSERT OR REPLACE INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                lang_tag, landing_type, landing_value, lifecycle_state, cohort_mode, created_at
            ) VALUES (
                's0008_C0599', 's0008', 'C0599', 'US', 'STATIC_IMAGE', 'SINGLE_IMAGE_VIDEO',
                'csv', 'md5_c0599', 'BB20 kits', '发货速度', '单图', '纯度',
                '英文', 'CATEGORY', 'all', 'TESTING_ABO', 'standard_abo', '2025-11-20T00:00:00Z'
            )
            """
        )
        acct_id = "FS_S0008_WILD"
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, updated_at
            ) VALUES (?, 's0008', 'HS1', 'Wild Test Entity', 0.05, 'America/Los_Angeles', 'ACTIVE', '2026-03-20T00:00:00Z')
            """,
            (acct_id,),
        )
        for d_str, sp_val, pur_val in (("2026-03-20", 18.50, 0), ("2026-03-21", 21.50, 1)):
            con.execute(
                """
                INSERT INTO ad_insights_snapshots (
                    batch_id, snapshot_kind, ad_account_id, site_id, global_cr_id, is_unregistered_wild,
                    reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                    campaign_name_raw, base_series_name, adset_name, ad_id, ad_name,
                    country_code, delivery_status, daily_budget_usd, budget_type,
                    spend_usd, impressions, link_clicks, landing_page_views, fb_purchases
                ) VALUES (
                    'B_WILD_005', 'DAILY_CANONICAL', ?, 's0008', NULL, 1,
                    'America/Los_Angeles', ?, '2026-03-22T00:00:00Z', ?, ?,
                    '001_Wild_NoCode_Campaign', '001_Wild_NoCode_Campaign', '', '', '001_Wild_NoCode_Campaign',
                    'US', 'ACTIVE', 25.0, 'ABO',
                    ?, 650, 16, 14, ?
                )
                """,
                (acct_id, d_str, d_str, d_str, sp_val, pur_val),
            )
        con.commit()
    finally:
        con.close()

    wb_before = gh.get("/api/workbench").json()
    wild_matches = [
        w for w in wb_before["leaderboard"]["wild_ads"]
        if (w.get("ad_name") or w.get("campaign_name_raw")) == "001_Wild_NoCode_Campaign"
    ]
    assert len(wild_matches) == 1
    assert wild_matches[0]["ad_id"] == ""
    assert wild_matches[0]["spend_usd"] == 40.0
    assert wild_matches[0]["fb_purchases"] == 1

    rec = gh.post(
        "/api/store/s0008/reclaim-ads",
        json={"ad_id": "", "ad_name": "001_Wild_NoCode_Campaign", "cr_code": "C0599"},
    )
    assert rec.status_code == 200, rec.text
    rec_j = rec.json()
    assert rec_j["reclaimed_count"] >= 2
    assert rec_j["backfilled_ad_snapshots"] >= 2

    wb_after = gh.get("/api/workbench").json()
    assert not any(
        (w.get("ad_name") or w.get("campaign_name_raw")) == "001_Wild_NoCode_Campaign"
        for w in wb_after["leaderboard"]["wild_ads"]
    )
    c0599 = next(it for it in wb_after["leaderboard"]["items"] if it["global_cr_id"] == "s0008_C0599")
    assert c0599["spend_usd"] == 40.0


def test_5_upsert_auto_memory_dedup_preserves_updated_at_and_scoped_lab_history(env_005):
    app, _ = env_005
    con = connect_db(app.state.settings.db_path)
    try:
        m1 = upsert_auto_memory_dedup(
            con,
            user_id="u_gh",
            memory_slot="STRENGTH_ZONE",
            title_cn="擅长 10 支套盒实拍",
            content_cn="10 支冻干套盒 + COA 角标在美区点击进站率稳定高于 82%。",
            source_type="AUTO_LIFECYCLE",
            source_ref_id="AUTO_TEST_005",
            confidence=0.88,
        )
        frozen_ts = "2026-11-19T08:00:00Z"
        con.execute("UPDATE buyer_memory_vault SET updated_at = ? WHERE mem_id = ?", (frozen_ts, m1["mem_id"]))
        con.commit()

        m2 = upsert_auto_memory_dedup(
            con,
            user_id="u_gh",
            memory_slot="STRENGTH_ZONE",
            title_cn="擅长 10 支套盒实拍",
            content_cn="10 支冻干套盒 + COA 角标在美区点击进站率稳定高于 82%。",
            source_type="AUTO_LIFECYCLE",
            source_ref_id="AUTO_TEST_005",
            confidence=0.88,
        )
        assert m2["mem_id"] == m1["mem_id"]
        assert m2["updated_at"] == frozen_ts
        db_ts = con.execute("SELECT updated_at FROM buyer_memory_vault WHERE mem_id = ?", (m1["mem_id"],)).fetchone()["updated_at"]
        assert db_ts == frozen_ts

        m3 = upsert_auto_memory_dedup(
            con,
            user_id="u_gh",
            memory_slot="STRENGTH_ZONE",
            title_cn="擅长 10 支套盒实拍",
            content_cn="更新内容：新增阶梯批发价签后高意向成本进一步下降。",
            source_type="AUTO_LIFECYCLE",
            source_ref_id="AUTO_TEST_005",
            confidence=0.88,
        )
        assert m3["mem_id"] == m1["mem_id"]
        assert m3["updated_at"] != frozen_ts

        # Verify list_creative_lab_history scopes build_horse_race_war_room to spawned site_ids
        con.execute(
            """
            INSERT INTO creative_lab_analyses (
                analysis_id, user_id, site_id, scene_mode,
                input_payload_json, result_json, evidence_trace_json, spawned_global_cr_id, created_at
            ) VALUES (
                'LAB_005_SCOPE', 'u_gh', 's0008', 'PRE_LAUNCH_DRAFT',
                '{}', '{}', '{}', 's0008_C0508', '2026-03-22T01:00:00Z'
            )
            """
        )
        con.commit()

        captured_site_ids: list[list[str] | None] = []
        import app.engines.horse_race_engine as hre

        orig_fn = hre.build_horse_race_war_room

        def _spy_war_room(reg, *args, **kwargs):
            captured_site_ids.append(kwargs.get("site_ids"))
            return orig_fn(reg, *args, **kwargs)

        with patch.object(hre, "build_horse_race_war_room", side_effect=_spy_war_room):
            hist = list_creative_lab_history(con, user_id="u_gh", limit=10)
        assert len(hist) >= 1
        assert captured_site_ids == [["s0008"]]
    finally:
        con.close()
