"""Regression tests for External Ad Library (外部素材库):
1. Strict per-site isolation for favorites, custom folders, notes, hot keywords,
   monitoring baselines, pre-learn/learned states, buyer memory vault, and Creative Lab benchmarks.
   - BUYER strictly locked to own site (`403` on cross-site or `__ADMIN__`).
   - ADMIN defaults to independent `__ADMIN__` space and can switch to any child site (Decision 1.A).
2. Next 09:00 AM BJT (北京时间下一个 09:00 AM) settlement:
   - Before 09:00 BJT -> today 09:00 BJT (`今日 09:00`).
   - At/after 09:00 BJT -> tomorrow 09:00 BJT (`明日 09:00`).
   - Restart-safe overdue check via `scheduled_settle_at` & `_has_due_queued_favorites`.
3. Legacy favorites migration (Decision 2.B):
   - Legacy `intel_creatives.starred=1, learning_status='QUEUED'` saved by `u_gh` migrates
     exclusively to `s0008` with `scheduled_settle_at = next 09:00 AM BJT`.
4. Static frontend contracts: scroll-position restoration on return from 8D & zero hardcoded `次日 09:00`.
"""
from __future__ import annotations

import json
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.ai.creative_analyzer import _query_selected_favorite_benchmarks
from app.db.schema import connect_db, init_schema
from app.engines.auto_lifecycle import _has_due_queued_favorites
from app.ingestors.adlib_monitor_engine import (
    ADMIN_ADLIB_SCOPE,
    process_queued_favorites_learning_batch,
    record_adlib_search_keywords,
    save_external_ad_favorite,
    toggle_favorite_learn_status,
)
from app.main import create_app
from app.settings import load_settings
from app.utils.tz_clock import format_bjt_0900_slot_cn, next_0900_bjt_iso

ROOT = Path(__file__).resolve().parent.parent


def _auth_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _sample_ad(ad_id: str = "9900112233445566", page: str = "Nova Peptides Supply") -> dict:
    return {
        "id": ad_id,
        "ad_archive_id": ad_id,
        "page": page,
        "pageId": "615800991122",
        "body": "Factory direct 99% HPLC lyophilized vials with third-party COA report.",
        "title": "USA Stock Research Vials",
        "cta": "Shop Now",
        "dest": "web",
        "host": "novapeptides-example.com",
        "link": "https://novapeptides-example.com/products/kit",
        "days": 38,
        "variants": 4,
        "country": "US",
        "active": True,
        "start": "2026-10-15",
    }


def test_adlib_per_site_isolation_rbac_and_admin_switcher(tmp_path: Path):
    app = create_app(tmp_path)
    with TestClient(app) as client:
        h_admin = _auth_headers(client, "admin", "peptides888")
        h_gh = _auth_headers(client, "GH", "buyer123")  # s0008
        h_mg = _auth_headers(client, "MG", "buyer123")  # s0010

        ad = _sample_ad()

        # 1. GH (s0008) & MG (s0010) independently star the SAME external ad into different folders with different notes
        r_gh_save = client.post(
            "/api/adlib/favorites/save",
            headers=h_gh,
            json={"ad": ad, "folder": "光辉测图夹", "note": "光辉专属备注-西林瓶"},
        )
        assert r_gh_save.status_code == 200, r_gh_save.text
        intel_id = r_gh_save.json()["id"]

        r_mg_save = client.post(
            "/api/adlib/favorites/save",
            headers=h_mg,
            json={"ad": ad, "folder": "芒果爆款夹", "note": "芒果专属备注-链接卡片"},
        )
        assert r_mg_save.status_code == 200, r_mg_save.text
        assert r_mg_save.json()["id"] == intel_id  # shared underlying media row, isolated site_adlib_favorites rows

        # 2. Strict isolation: GH only sees GH's folder & note; MG only sees MG's; ADMIN default (__ADMIN__) sees 0!
        gh_favs = client.get("/api/adlib/favorites", headers=h_gh).json()
        mg_favs = client.get("/api/adlib/favorites", headers=h_mg).json()
        admin_default_favs = client.get("/api/adlib/favorites", headers=h_admin).json()

        assert gh_favs["site_id"] == "s0008"
        assert gh_favs["favorites_count"] == 1
        assert gh_favs["items"][0]["folder"] == "光辉测图夹"
        assert gh_favs["items"][0]["note"] == "光辉专属备注-西林瓶"
        assert any(f["name"] == "光辉测图夹" for f in gh_favs["folders"])
        assert not any(f["name"] == "芒果爆款夹" for f in gh_favs["folders"])

        assert mg_favs["site_id"] == "s0010"
        assert mg_favs["favorites_count"] == 1
        assert mg_favs["items"][0]["folder"] == "芒果爆款夹"
        assert mg_favs["items"][0]["note"] == "芒果专属备注-链接卡片"
        assert any(f["name"] == "芒果爆款夹" for f in mg_favs["folders"])
        assert not any(f["name"] == "光辉测图夹" for f in mg_favs["folders"])

        assert admin_default_favs["site_id"] == ADMIN_ADLIB_SCOPE
        assert admin_default_favs["favorites_count"] == 0

        # 3. ADMIN can switch site_id to inspect any child site AND save into independent __ADMIN__ space (Decision 1.A)
        admin_s0008 = client.get("/api/adlib/favorites?site_id=s0008", headers=h_admin).json()
        assert admin_s0008["favorites_count"] == 1
        assert admin_s0008["items"][0]["folder"] == "光辉测图夹"

        r_admin_save = client.post(
            "/api/adlib/favorites/save",
            headers=h_admin,
            json={"ad": ad, "folder": "主管标杆夹", "note": "主管独立收藏"},
        )
        assert r_admin_save.status_code == 200
        assert client.get("/api/adlib/favorites", headers=h_admin).json()["favorites_count"] == 1
        assert client.get("/api/adlib/favorites", headers=h_gh).json()["favorites_count"] == 1  # untouched

        # 4. BUYER cross-site / __ADMIN__ attempts MUST return strict HTTP 403 across all endpoints
        for url in (
            "/api/adlib/favorites?site_id=s0010",
            f"/api/adlib/favorites?site_id={ADMIN_ADLIB_SCOPE}",
            "/api/adlib/curated-vault?site_id=s0010",
            "/api/adlib/baselines?site_id=s0010",
            "/api/adlib/hot-keywords?site_id=s0010",
        ):
            assert client.get(url, headers=h_gh).status_code == 403, f"Expected 403 on GET {url}"

        for url, payload in (
            ("/api/adlib/favorites/save", {"ad": ad, "site_id": "s0010", "folder": "hack"}),
            ("/api/adlib/favorites/remove", {"id": intel_id, "site_id": "s0010"}),
            ("/api/adlib/favorites/folders", {"action": "create", "name": "hack", "site_id": "s0010"}),
            (f"/api/adlib/favorites/{intel_id}/toggle-learn", {"enabled": True, "site_id": "s0010"}),
            ("/api/adlib/baselines", {"site_id": "s0010", "mode": "keyword", "query": "Peptides", "ads": [ad]}),
            ("/api/adlib/hot-keywords/remove", {"site_id": "s0010", "keyword": "hackkw"}),
            ("/api/adlib/ingest-to-kb", {"site_id": "s0010", "ad": ad}),
            ("/api/adlib/stage-for-lab", {"site_id": "s0010", "intel_id": intel_id}),
        ):
            assert client.post(url, headers=h_gh, json=payload).status_code == 403, f"Expected 403 on POST {url}"

        # 5. Hot keywords & monitoring baselines are strictly isolated per site
        with closing(connect_db(app.state.settings.db_path)) as con:
            record_adlib_search_keywords(con, "GH_ONLY_KW", site_id="s0008")
        gh_kws = [x["term"] for x in client.get("/api/adlib/hot-keywords", headers=h_gh).json()["keywords"]]
        mg_kws = [x["term"] for x in client.get("/api/adlib/hot-keywords", headers=h_mg).json()["keywords"]]
        assert "GH_ONLY_KW" in gh_kws
        assert "GH_ONLY_KW" not in mg_kws

        assert client.post(
            "/api/adlib/baselines",
            headers=h_gh,
            json={"mode": "keyword", "query": "GH_Peptide_Base", "country": "US", "status": "ACTIVE", "ads": [ad]},
        ).status_code == 200
        assert len(client.get("/api/adlib/baselines", headers=h_gh).json()["baselines"]) == 1
        assert len(client.get("/api/adlib/baselines", headers=h_mg).json()["baselines"]) == 0

        # 6. Pre-learn + batch settlement on s0008 ONLY marks s0008 LEARNED and writes buyer_memory_vault ONLY for u_gh!
        tog = client.post(
            f"/api/adlib/favorites/{intel_id}/toggle-learn",
            headers=h_gh,
            json={"enabled": True},
        )
        assert tog.status_code == 200
        tog_j = tog.json()
        assert tog_j["learning_status"] == "QUEUED"
        assert tog_j["scheduled_settle_at"].endswith("T01:00:00Z")
        assert "次日" not in tog_j["message_cn"]

        # MG's item is still NONE
        assert client.get("/api/adlib/favorites", headers=h_mg).json()["items"][0]["learning_status"] == "NONE"

        # Run batch for s0008 (force now -> due_only=False via admin run-learn-batch scoped to s0008)
        batch_r = client.post(
            "/api/adlib/favorites/run-learn-batch",
            headers=h_admin,
            json={"site_id": "s0008", "limit": 10},
        )
        assert batch_r.status_code == 200, batch_r.text
        assert batch_r.json()["learned_count"] == 1

        # Verify GH is LEARNED (locked with 409), while MG is STILL NONE and can queue independently!
        assert client.get("/api/adlib/favorites", headers=h_gh).json()["items"][0]["learning_status"] == "LEARNED"
        assert client.post(
            f"/api/adlib/favorites/{intel_id}/toggle-learn",
            headers=h_gh,
            json={"enabled": False},
        ).status_code == 409

        assert client.get("/api/adlib/favorites", headers=h_mg).json()["items"][0]["learning_status"] == "NONE"
        assert client.post(
            f"/api/adlib/favorites/{intel_id}/toggle-learn",
            headers=h_mg,
            json={"enabled": True},
        ).status_code == 200

        # Check buyer_memory_vault isolation directly in SQLite: u_gh has memory, u_mg does NOT!
        with closing(connect_db(app.state.settings.db_path)) as con:
            gh_mem = con.execute(
                "SELECT COUNT(*) AS n FROM buyer_memory_vault WHERE user_id = 'u_gh' AND source_type = 'ADLIB_LEARNED_FAV'"
            ).fetchone()["n"]
            mg_mem = con.execute(
                "SELECT COUNT(*) AS n FROM buyer_memory_vault WHERE user_id = 'u_mg' AND source_type = 'ADLIB_LEARNED_FAV'"
            ).fetchone()["n"]
            assert gh_mem >= 1
            assert mg_mem == 0

            # Creative Lab manual benchmark lookup strictly isolates by site_id
            gh_bm = _query_selected_favorite_benchmarks(con, site_id="s0008", selected_folder_name="光辉测图夹")
            mg_bm_wrong = _query_selected_favorite_benchmarks(con, site_id="s0010", selected_folder_name="光辉测图夹")
            mg_bm_right = _query_selected_favorite_benchmarks(con, site_id="s0010", selected_folder_name="芒果爆款夹")
            assert len(gh_bm) == 1
            assert len(mg_bm_wrong) == 0
            assert len(mg_bm_right) == 1

        # 7. GH removing favorite does NOT remove MG's favorite!
        assert client.post("/api/adlib/favorites/remove", headers=h_gh, json={"id": intel_id}).status_code == 200
        assert client.get("/api/adlib/favorites", headers=h_gh).json()["favorites_count"] == 0
        assert client.get("/api/adlib/favorites", headers=h_mg).json()["favorites_count"] == 1


def test_next_0900_bjt_settlement_and_restart_overdue_recovery(tmp_path: Path):
    # Before 09:00 BJT (2026-11-26 02:30 BJT == 2026-11-25 18:30 UTC) -> settles TODAY 09:00 BJT (2026-11-26T01:00:00Z)
    early_morning = datetime(2026, 11, 25, 18, 30, 0, tzinfo=timezone.utc)
    slot_today = next_0900_bjt_iso(early_morning)
    assert slot_today == "2026-11-26T01:00:00Z"
    lbl_today = format_bjt_0900_slot_cn(slot_today, now_utc=early_morning)
    assert "今日 09:00" in lbl_today and "11-26 09:00" in lbl_today

    # After 09:00 BJT (2026-11-26 20:10 BJT == 2026-11-26 12:10 UTC) -> settles TOMORROW 09:00 BJT (2026-11-27T01:00:00Z)
    evening = datetime(2026, 11, 26, 12, 10, 0, tzinfo=timezone.utc)
    slot_tomorrow = next_0900_bjt_iso(evening)
    assert slot_tomorrow == "2026-11-27T01:00:00Z"
    lbl_tomorrow = format_bjt_0900_slot_cn(slot_tomorrow, now_utc=evening)
    assert "明日 09:00" in lbl_tomorrow and "11-27 09:00" in lbl_tomorrow

    # End-to-end DB due_only + restart-safe overdue settlement check
    settings = load_settings(tmp_path)
    with closing(connect_db(settings.db_path)) as con:
        init_schema(con)
        saved = save_external_ad_favorite(
            settings,
            con,
            site_id="s0008",
            ad_payload=_sample_ad("8811223344556677"),
            folder="早班测试",
            user_id="u_gh",
            user_name="光辉",
        )
        iid = saved["id"]
        tog = toggle_favorite_learn_status(con, iid, enabled=True, site_id="s0008", now_utc=early_morning)
        assert tog["scheduled_settle_at"] == "2026-11-26T01:00:00Z"
        assert "今日 09:00" in tog["message_cn"]

        # At 08:59 BJT (00:59 UTC): NOT due yet
        before_0900 = datetime(2026, 11, 26, 0, 59, 0, tzinfo=timezone.utc)
        assert _has_due_queued_favorites(settings, before_0900) is False
        r_early = process_queued_favorites_learning_batch(settings, con, due_only=True, now_utc=before_0900)
        assert r_early["learned_count"] == 0

        # At 09:05 BJT (01:05 UTC) — e.g. after server restart past 09:00 — overdue detector catches it!
        after_0900 = datetime(2026, 11, 26, 1, 5, 0, tzinfo=timezone.utc)
        assert _has_due_queued_favorites(settings, after_0900) is True
        r_due = process_queued_favorites_learning_batch(settings, con, due_only=True, now_utc=after_0900)
        assert r_due["learned_count"] == 1
        assert _has_due_queued_favorites(settings, after_0900) is False


def test_legacy_starred_queued_migration_to_gh_site_and_next_0900_slot(tmp_path: Path):
    """Decision 2.B: legacy starred+QUEUED rows saved by u_gh migrate exclusively to s0008
    with `scheduled_settle_at` reset to the next upcoming 09:00 AM BJT (no accidental instant backfill).
    """
    app = create_app(tmp_path)
    with TestClient(app):
        pass  # initialize schema + seeded users/sites

    with closing(connect_db(app.state.settings.db_path)) as con:
        # Simulate pre-migration DB state: clear migration flag + site_adlib_favorites and insert a legacy row from u_gh
        con.execute("DELETE FROM site_adlib_favorites")
        con.execute("DELETE FROM system_hyperparams_and_dicts WHERE config_key = 'adlib_site_favorites_migrated_v1'")
        meta_json = json.dumps(
            {
                "favorite": {
                    "folder": "默认收藏",
                    "note": "历史光辉收藏",
                    "saved_by_user_id": "u_gh",
                    "saved_by_name": "光辉",
                    "saved_at": "2026-11-24T05:00:00Z",
                }
            },
            ensure_ascii=False,
        )
        con.execute(
            """
            INSERT INTO intel_creatives (
                cluster_key, ext_ad_id, provider, keyword, countries_json,
                page_id, page_name, ad_text, headline, image_path, starred, archived,
                learning_status, queued_for_learn_at, funnel_intel_json,
                first_seen_at, last_seen_at
            ) VALUES (
                'legacy_gh_01', '7766554433221100', 'scrapecreators', 'Peptides', '["US"]',
                '615800991122', 'Legacy Nova', 'Legacy ad copy', 'Legacy title', '', 1, 0,
                'QUEUED', '2026-11-24T05:10:00Z', ?,
                '2026-11-24T05:00:00Z', '2026-11-24T05:00:00Z'
            )
            """,
            (meta_json,),
        )
        con.commit()

        # Re-run init_schema to execute one-time idempotent migration
        init_schema(con)

        rows = [dict(r) for r in con.execute("SELECT * FROM site_adlib_favorites").fetchall()]
        assert len(rows) == 1
        assert rows[0]["site_id"] == "s0008"
        assert rows[0]["starred"] == 1
        assert rows[0]["learning_status"] == "QUEUED"
        assert rows[0]["note"] == "历史光辉收藏"
        assert rows[0]["scheduled_settle_at"] == next_0900_bjt_iso()
        # Must NOT be prematurely due right now
        assert _has_due_queued_favorites(app.state.settings) is False


def test_adlib_frontend_scroll_restore_and_no_hardcoded_next_day_0900():
    app_js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    idx_html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")

    # Issue #1: scroll-position memory + card highlight restore on return from 8D
    assert "_restoreAdlibScrollPosition" in app_js
    assert "adlibScrollBySubview" in app_js
    assert "adlibPendingScrollRestore" in app_js
    assert "data-adlib-card-id" in app_js

    # Issue #2: admin site switcher in favorites
    assert "sel-adlib-vault-site" in app_js
    assert "getActiveAdlibSiteScope" in app_js

    # Issue #3: zero hardcoded misleading "次日 09:00" / "次日北京时间 09:00" copy
    assert "次日 09:00" not in app_js
    assert "次日北京时间 09:00" not in app_js
    assert "formatNextBjt0900Cn" in app_js

    # Cache-buster parity (both CSS and JS share identical ?v=<N> >= 450)
    import re
    css_m = re.search(r"styles\.css\?v=(\d+)", idx_html)
    js_m = re.search(r"app\.js\?v=(\d+)", idx_html)
    assert css_m and js_m and css_m.group(1) == js_m.group(1) and int(css_m.group(1)) >= 450
