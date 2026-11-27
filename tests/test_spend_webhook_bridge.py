"""Automated verification suite for VialCove V3.4.0 Outbound Spend Webhook Bridge."""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db.schema import connect_db, init_schema
from app.db.seed import seed_factory_defaults
from app.integrations.spend_webhook_bridge import (
    build_spend_webhook_headers,
    build_spend_webhook_records,
    list_spend_webhook_logs,
    ping_spend_webhook,
    push_spend_backfill,
    resolve_account_fields,
    retry_spend_webhook_log,
    save_spend_webhook_config,
)
from app.main import create_app
from app.settings import load_settings


@pytest.fixture()
def swh_env(tmp_path: Path, monkeypatch):
    data_dir = tmp_path / "data"
    uploads_dir = data_dir / "uploads"
    db_path = data_dir / "test_swh.sqlite"
    monkeypatch.setenv("ADBRAIN_DATA_DIR", str(data_dir))
    monkeypatch.setenv("ADBRAIN_DB_PATH", str(db_path))
    monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
    monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
    monkeypatch.setenv("SPEND_WEBHOOK_TOKEN", "")
    monkeypatch.setenv("SPEND_WEBHOOK_ENABLED", "0")
    settings = load_settings(tmp_path)
    app = create_app(tmp_path)
    con = connect_db(settings.db_path)
    init_schema(con)
    seed_factory_defaults(con)
    con.close()
    with TestClient(app):
        yield app, settings


def _login(app, username: str, password: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


def test_1_account_identity_and_cumulative_aggregation(swh_env):
    _, settings = swh_env
    assert resolve_account_fields("1122609993898122", "ZHT11231710") == ("1122609993898122", "ZHT11231710")
    assert resolve_account_fields("act_29215217651474027", "ZHT11231706") == ("act_29215217651474027", "ZHT11231706")
    assert resolve_account_fields("ACC_s0009_F5399B", "ZHT11231710") == ("ZHT11231710", "ZHT11231710")
    assert resolve_account_fields("ACC_s0010_CFDC38", "MANUAL") == ("ACC_s0010_CFDC38", "")

    con = connect_db(settings.db_path)
    try:
        # Ensure s0011 + buyer 地瓜 (u_dg) exist in test DB to test s0011 -> s0001 mapping
        con.execute(
            """
            INSERT OR IGNORE INTO sites (
                site_id, site_display_name, current_brand_name, active_clean_domain,
                store_api_base_url, store_api_hmac_secret, updated_at
            ) VALUES ('s0011', '地瓜站', 'VialCove', 'pending-s0011.local', 'mock://s0011', 'sec', '2026-11-26T00:00:00Z')
            """
        )
        con.execute(
            """
            INSERT OR IGNORE INTO users_and_buyers (
                user_id, username, buyer_code, display_name, role, password_hash, created_at
            ) VALUES ('u_dg', 'DG', 'DG', '地瓜', 'BUYER', 'hash', '2026-11-26T00:00:00Z')
            """
        )
        con.execute(
            """
            INSERT OR IGNORE INTO site_buyer_assignments (
                site_id, user_id, assignment_role, effective_from_gmt
            ) VALUES ('s0011', 'u_dg', 'PRIMARY_BUYER', '2026-11-26T00:00:00Z')
            """
        )
        # Insert 2 accounts: manual ACC_... with owner name ZHT11231710 on s0009, and numeric ID on s0011 (地瓜)
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger
            (ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate, account_timezone, account_status, updated_at)
            VALUES
            ('ACC_s0009_F5399B', 's0009', 'MANUAL', 'ZHT11231710', 0.05, 'UTC-8', 'ACTIVE', '2026-11-26T00:00:00Z'),
            ('1122609993898122', 's0011', 'V1', 'DG_Main_01', 0.05, 'UTC-8', 'ACTIVE', '2026-11-26T00:00:00Z')
            """
        )
        # Insert 3 ad-level DAILY_CANONICAL rows for same account+date on s0009 (must sum to $94.57 in 1 record!)
        for idx, (sp, pur, val, imp, clk) in enumerate(
            [(35.0, 1, 200.0, 1000, 20), (30.0, 0, 0.0, 800, 15), (29.57, 1, 150.0, 520, 12)], 1
        ):
            con.execute(
                """
                INSERT INTO ad_insights_snapshots (
                    batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time,
                    reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                    campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                    spend_usd, impressions, link_clicks, fb_purchases, fb_purchase_value_usd
                ) VALUES (?, 'DAILY_CANONICAL', 'ACC_s0009_F5399B', 's0009', 'u_lm',
                          'UTC-8', '2026-11-25', '2026-11-26T01:00:00Z', '2026-11-25', '2026-11-25',
                          'Camp1', 'Camp1', ?, ?, 'US', ?, ?, ?, ?, ?)
                """,
                ("b_daily_1", f"ad_{idx}", f"Ad {idx}", sp, imp, clk, pur, val),
            )
        # Insert 1 zero-spend row on s0009 for 2026-11-24 (must be skipped by default)
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                spend_usd, impressions, link_clicks, fb_purchases, fb_purchase_value_usd
            ) VALUES ('b_zero', 'DAILY_CANONICAL', 'ACC_s0009_F5399B', 's0009', 'u_lm',
                      'UTC-8', '2026-11-24', '2026-11-26T01:00:00Z', '2026-11-24', '2026-11-24',
                      'Camp0', 'Camp0', 'ad_z', 'Zero Ad', 'US', 0.0, 0, 0, 0, 0.0)
            """
        )
        # Insert 2 INTRADAY_DIFF batches for same account+date on s0011 (must NOT double-count!)
        for bid, sp1, sp2 in [("b_int_1", 10.0, 5.0), ("b_int_2", 25.0, 17.5)]:
            for k, sp in enumerate((sp1, sp2), 1):
                con.execute(
                    """
                    INSERT INTO ad_insights_snapshots (
                        batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time,
                        reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                        campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                        spend_usd, impressions, link_clicks, fb_purchases, fb_purchase_value_usd
                    ) VALUES (?, 'INTRADAY_DIFF', '1122609993898122', 's0011', 'u_dg',
                              'UTC-8', '2026-11-26', '2026-11-26T10:00:00Z', '2026-11-26', '2026-11-26',
                              'CampDG', 'CampDG', ?, ?, 'US', ?, 100, 5, 0, 0.0)
                    """,
                    (bid, f"dg_{k}", f"DG Ad {k}", sp),
                )
        con.commit()

        recs = build_spend_webhook_records(con, skip_zero_spend=True, include_intraday_fallback=True)
        assert len(recs) == 2

        r_lm = next(r for r in recs if r["date"] == "2026-11-25")
        assert r_lm["buyer"] == "老毛"
        assert r_lm["store_code"] == "s0009"
        assert r_lm["account"] == "ZHT11231710"
        assert r_lm["account_name"] == "ZHT11231710"
        assert r_lm["spend"] == 94.57
        assert r_lm["purchases"] == 2
        assert r_lm["purchase_value"] == 350.0
        assert r_lm["impressions"] == 2320
        assert r_lm["clicks"] == 47

        r_dg = next(r for r in recs if r["date"] == "2026-11-26")
        assert r_dg["buyer"] == "地瓜"
        assert r_dg["store_code"] == "s0001"
        assert r_dg["account"] == "1122609993898122"
        assert r_dg["account_name"] == "DG_Main_01"
        # Only latest intraday batch b_int_2 (25.0 + 17.5 = 42.5), NOT b_int_1 + b_int_2!
        assert r_dg["spend"] == 42.5

        # Scoped INTRADAY_DIFF batch query returns only that exact batch
        r_batch = build_spend_webhook_records(
            con,
            site_id="s0011",
            ad_account_id="1122609993898122",
            batch_id="b_int_1",
            snapshot_kind="INTRADAY_DIFF",
        )
        assert len(r_batch) == 1 and r_batch[0]["spend"] == 15.0
    finally:
        con.close()


def test_2_hmac_signature_ping_retry_and_audit_log(swh_env):
    _, settings = swh_env
    tok = "secret_aab_token_12345"
    raw = b'{"dry_run":true,"records":[]}'

    h_std = build_spend_webhook_headers(tok, raw, enforce_hmac=False)
    assert h_std["X-AAB-Token"] == tok
    assert "X-AAB-Signature" not in h_std

    h_hmac = build_spend_webhook_headers(tok, raw, enforce_hmac=True, timestamp=1795708800)
    expected = "sha256=" + hmac.new(tok.encode(), b"1795708800." + raw, hashlib.sha256).hexdigest()
    assert h_hmac["X-AAB-Timestamp"] == "1795708800"
    assert h_hmac["X-AAB-Signature"] == expected

    save_spend_webhook_config(
        settings,
        {
            "enabled": True,
            "endpoint_url": "https://mock.vialcove.test/webhook/spend",
            "ping_url": "https://mock.vialcove.test/webhook/ping",
            "token": tok,
            "enforce_hmac": True,
            "max_retries": 2,
        },
    )

    con = connect_db(settings.db_path)
    try:
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger
            (ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate, account_timezone, account_status, updated_at)
            VALUES ('ACC_s0009_F5399B', 's0009', 'MANUAL', 'ZHT11231710', 0.05, 'UTC-8', 'ACTIVE', '2026-11-26T00:00:00Z')
            """
        )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_name_raw, base_series_name, ad_id, ad_name, country_code,
                spend_usd, impressions, link_clicks, fb_purchases, fb_purchase_value_usd
            ) VALUES ('b_t2', 'DAILY_CANONICAL', 'ACC_s0009_F5399B', 's0009', 'u_lm',
                      'UTC-8', '2026-11-26', '2026-11-26T01:00:00Z', '2026-11-26', '2026-11-26',
                      'Camp', 'Camp', 'ad_1', 'Ad 1', 'US', 128.50, 4200, 115, 3, 450.0)
            """
        )
        con.commit()

        calls: list[dict] = []

        def _handler(request: httpx.Request) -> httpx.Response:
            calls.append({"url": str(request.url), "headers": dict(request.headers), "body": request.content})
            if request.url.path.endswith("/ping"):
                assert request.headers.get("x-aab-token") == tok
                return httpx.Response(200, json={"ok": True, "service": "vialcove-aab"})
            # Verify HMAC header on POST
            ts = request.headers["x-aab-timestamp"]
            exp_sig = "sha256=" + hmac.new(tok.encode(), f"{ts}.".encode() + request.content, hashlib.sha256).hexdigest()
            assert request.headers["x-aab-signature"] == exp_sig
            # First POST simulates transient 502 -> should auto-retry and succeed on 2nd call
            post_cnt = sum(1 for c in calls if c["url"].endswith("/spend"))
            if post_cnt == 1:
                return httpx.Response(502, json={"ok": False, "error": "temporary_gateway"})
            body = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "request_id": "wh_test_001",
                    "dry_run": body["dry_run"],
                    "status": "OK",
                    "inserted": 1,
                    "updated": 0,
                    "unchanged_skipped": 0,
                    "matched_rows": 1,
                    "unmatched_accounts": 0,
                    "unmatched_buyers": 0,
                    "warnings": [],
                    "resolved_preview": [
                        {
                            "input_buyer": body["records"][0]["buyer"],
                            "input_account": body["records"][0]["account"],
                            "resolved_code": "1122609993898122",
                            "match_type": "exact_name",
                            "day_pst": "2026-11-26",
                            "spend_usd": 128.5,
                        }
                    ],
                },
            )

        with httpx.Client(transport=httpx.MockTransport(_handler)) as mock_cli:
            p = ping_spend_webhook(settings, client=mock_cli)
            assert p["ok"] is True and p["http_status"] == 200

            res = push_spend_backfill(settings, con, dry_run=True, client=mock_cli)
            assert res["ok"] is True
            assert res["remote_status"] == "OK"
            assert res["records_count"] == 1
            assert res["total_spend_usd"] == 128.5
            assert res["matched_rows"] == 1
            assert len(res["resolved_preview"]) == 1

            logs = list_spend_webhook_logs(con, limit=10)
            assert len(logs) == 1
            assert logs[0]["dry_run"] is True
            assert logs[0]["remote_request_id"] == "wh_test_001"

            # Replay via retry_spend_webhook_log
            r_retry = retry_spend_webhook_log(settings, con, logs[0]["log_id"], dry_run=False, client=mock_cli)
            assert r_retry["ok"] is True
            assert len(list_spend_webhook_logs(con, limit=10)) == 2
    finally:
        con.close()


def test_3_api_rbac_isolation_and_csv_upload_bg_trigger(swh_env, monkeypatch):
    app, settings = swh_env
    admin = _login(app, "admin", "peptides888")
    tech = _login(app, "tech", "tech888")
    buyer = _login(app, "MG", "buyer123")

    # BUYER must be strictly 403 on all spend webhook endpoints
    assert buyer.get("/api/admin/spend-webhook/status").status_code == 403
    assert buyer.post("/api/admin/spend-webhook/config", json={"enabled": True}).status_code == 403
    assert buyer.post("/api/admin/spend-webhook/ping", json={}).status_code == 403
    assert buyer.post("/api/admin/spend-webhook/push", json={"dry_run": True}).status_code == 403
    assert buyer.post("/api/admin/spend-webhook/retry/swh_fake", json={}).status_code == 403

    # TECH can configure URL/Token/HMAC (zero financial totals), but gets 403 on financial status/push/retry
    r_tcfg = tech.post(
        "/api/admin/spend-webhook/config",
        json={"enabled": True, "token": "tok_rbac_test_9999", "enforce_hmac": False},
    )
    assert r_tcfg.status_code == 200
    assert r_tcfg.json()["config"]["ready_to_push"] is True
    assert "tok_rbac_test_9999" not in json.dumps(r_tcfg.json())
    assert tech.get("/api/admin/spend-webhook/status").status_code == 403
    assert tech.post("/api/admin/spend-webhook/push", json={"dry_run": True}).status_code == 403

    # ADMIN can view status and sees spend_webhook in /api/workbench
    r_st = admin.get("/api/admin/spend-webhook/status")
    assert r_st.status_code == 200
    assert r_st.json()["config"]["ready_to_push"] is True
    wb = admin.get("/api/workbench").json()
    assert wb["spend_webhook"]["config"]["ready_to_push"] is True

    # CSV upload by BUYER schedules background spend webhook without blocking
    triggered: list[dict] = []

    def _fake_trigger(s, **kw):
        triggered.append(kw)
        return {"scheduled": True, "reason": "queued_bg"}

    monkeypatch.setattr("app.main.trigger_spend_webhook_after_csv_upload_bg", _fake_trigger)
    # Seed an active manual account for s0010 so upload validation passes
    r_acc = buyer.post(
        "/api/ad-accounts/manual-save",
        json={"site_id": "s0010", "account_name": "ZHT11231706", "account_timezone": "UTC-8"},
    )
    assert r_acc.status_code == 200, r_acc.text
    acc_id = r_acc.json()["account"]["ad_account_id"]

    csv_bytes = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery status,Country,"
        "Amount spent (USD),Impressions,Link clicks,Landing page views,Purchases\n"
        "2026-11-26,2026-11-26,MG_US_TEST,12029990001,MG_US_ABO_C0001,ACTIVE,US,45.20,1200,30,25,1\n"
    ).encode("utf-8")
    r_up = buyer.post(
        "/api/csv/upload",
        data={"site_id": "s0010", "ad_account_id": acc_id, "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("mg.csv", csv_bytes, "text/csv")},
    )
    assert r_up.status_code == 200, r_up.text
    assert r_up.json()["spend_webhook"] == {"scheduled": True, "reason": "queued_bg"}
    assert len(triggered) == 1
    assert triggered[0]["site_id"] == "s0010"
    assert triggered[0]["ad_account_id"] == acc_id
    assert triggered[0]["snapshot_kind"] == "DAILY_CANONICAL"



def test_4_media_proxy_masking_socks5_and_test_proxy_rbac(swh_env):
    from app.ingestors.intel_scraper import ensure_scrapers_config, get_masked_scrapers_config, mask_proxy_url, save_scrapers_config

    app, settings = swh_env
    tech = _login(app, "tech", "tech888")
    admin = _login(app, "admin", "peptides888")
    buyer = _login(app, "MG", "buyer123")

    assert mask_proxy_url("socks5://myuser:s3cr3t@1.2.3.4:1080") == "socks5://***:***@1.2.3.4:1080"
    assert mask_proxy_url("http://127.0.0.1:8800") == "http://127.0.0.1:8800"

    # Save authenticated socks5 proxy -> masked in public view, preserved when saving masked string back
    r_save = tech.post(
        "/api/tech/scrapers/config",
        json={"media_proxy_url": "socks5://proxyu:proxyp@10.20.30.40:1080"},
    )
    assert r_save.status_code == 200
    assert r_save.json()["scrapers"]["media_proxy_url"] == "socks5://***:***@10.20.30.40:1080"
    assert "proxyp" not in json.dumps(r_save.json())

    # Re-saving unchanged masked string MUST preserve real credentials on disk!
    r_resave = tech.post(
        "/api/tech/scrapers/config",
        json={"media_proxy_url": "socks5://***:***@10.20.30.40:1080"},
    )
    assert r_resave.status_code == 200
    assert ensure_scrapers_config(settings)["media_proxy_url"] == "socks5://proxyu:proxyp@10.20.30.40:1080"

    # RBAC: only TECH can call /api/tech/scrapers/test-proxy
    assert buyer.post("/api/tech/scrapers/test-proxy", json={}).status_code == 403
    assert admin.post("/api/tech/scrapers/test-proxy", json={}).status_code == 403
    r_tp = tech.post("/api/tech/scrapers/test-proxy", json={"media_proxy_url": "http://127.0.0.1:1"})
    assert r_tp.status_code == 200
    assert r_tp.json()["ok"] is False
    assert "不可达" in r_tp.json()["error"]
