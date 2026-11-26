"""Tests for ScrapeCreators Meta Ad Library Monitoring Skill, 8-Dimension Penetration,
Team-Wide RBAC (`ADMIN` + ALL `BUYER`s; `credits_remaining` stripped for `BUYER`; `TECH` -> 403),
and Two-Way Ad Brain Linkage (`ingest-to-kb` + `stage-for-lab`).
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


class _MockScrapeCreatorsHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def _send_json(self, code: int, obj: dict) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        api_key = self.headers.get("x-api-key") or ""
        if api_key != "sc_mock_key_999":
            return self._send_json(401, {"error": "invalid api key"})

        if u.path == "/v1/facebook/adLibrary/search/companies":
            return self._send_json(
                200,
                {
                    "searchResults": [
                        {
                            "page_id": "615800991122",
                            "name": "Nova Peptides Factory Supply",
                            "category": "Biotechnology Company",
                            "likes": 4280,
                            "image_uri": "https://scontent.fbcdn.net/v/t39.30808-1/nova_avatar.jpg",
                            "verification": "BLUE_VERIFIED",
                        }
                    ],
                    "credits_remaining": 1288,
                },
            )

        if u.path == "/v1/facebook/adLibrary/search/ads":
            q = (qs.get("query") or [""])[0]
            return self._send_json(
                200,
                {
                    "searchResultsCount": 2,
                    "cursor": None,
                    "credits_remaining": 1287,
                    "searchResults": [
                        {
                            "ad_archive_id": "1063402342945135",
                            "page_id": "615800991122",
                            "page_name": "Nova Peptides Factory Supply",
                            "is_active": True,
                            "start_date": int(time.time()) - 42 * 86400,
                            "collation_count": 4,
                            "publisher_platform": ["FACEBOOK", "INSTAGRAM"],
                            "snapshot": {
                                "page_name": "Nova Peptides Factory Supply",
                                "page_profile_uri": "https://www.facebook.com/615800991122",
                                "display_format": "VIDEO",
                                "cta_type": "SHOP_NOW",
                                "cta_text": "Shop Now",
                                "link_url": "https://novapeptides-example.com/products/retatrutide-10mg-kit",
                                "caption": "novapeptides-example.com",
                                "title": f"{q} >=99% HPLC Janoshik Verified 10-Vial Kit",
                                "body": {"text": "US warehouse cold-chain dispatch. >=99% HPLC COA verified lyophilized 10 vials wholesale tier pricing."},
                                "videos": [
                                    {
                                        "video_hd_url": "https://video.fbcdn.net/v/nova_hd.mp4",
                                        "video_sd_url": "https://video.fbcdn.net/v/nova_sd.mp4",
                                        "video_preview_image_url": "https://scontent.fbcdn.net/v/nova_poster.jpg",
                                    }
                                ],
                                "images": [],
                                "cards": [],
                            },
                        },
                        {
                            "ad_archive_id": "1063402342945999",
                            "page_id": "615800991188",
                            "page_name": "Apex Lab Direct",
                            "is_active": True,
                            "start_date": int(time.time()) - 18 * 86400,
                            "collation_count": 2,
                            "publisher_platform": ["FACEBOOK"],
                            "snapshot": {
                                "page_name": "Apex Lab Direct",
                                "display_format": "IMAGE",
                                "cta_type": "WHATSAPP_MESSAGE",
                                "cta_text": "Send WhatsApp message",
                                "link_url": "https://api.whatsapp.com/send?phone=13025550199",
                                "title": "Direct Peptide Price List",
                                "body": {"text": "Contact us on WhatsApp for 10 vials bulk kit price list and Janoshik COA."},
                                "images": [{"original_image_url": "https://scontent.fbcdn.net/v/apex_img.jpg"}],
                                "videos": [],
                                "cards": [],
                            },
                        },
                    ],
                },
            )

        if u.path == "/v1/facebook/adLibrary/company/ads":
            cc = (qs.get("country") or ["US"])[0]
            return self._send_json(
                200,
                {
                    "searchResultsCount": 1,
                    "cursor": None,
                    "credits_remaining": 1286,
                    "results": [
                        {
                            "ad_archive_id": "1063402342945135" if cc == "US" else "9988776655443322",
                            "page_id": "615800991122",
                            "page_name": "Nova Peptides Factory Supply",
                            "is_active": True,
                            "start_date": int(time.time()) - 42 * 86400,
                            "collation_count": 4,
                            "snapshot": {
                                "page_name": "Nova Peptides Factory Supply",
                                "display_format": "IMAGE",
                                "cta_text": "Shop Now",
                                "link_url": "https://novapeptides-example.com/products/retatrutide-10mg-kit",
                                "title": "Nova 10-Vial Lyophilized Kit",
                                "body": {"text": "99% HPLC COA verified lyophilized vials."},
                                "images": [{"original_image_url": "https://scontent.fbcdn.net/v/nova_poster.jpg"}],
                            },
                        }
                    ],
                },
            )

        if u.path == "/v1/facebook/adLibrary/ad":
            aid = (qs.get("id") or [""])[0]
            has_eu = aid == "9988776655443322"
            return self._send_json(
                200,
                {
                    "adArchiveID": aid,
                    "pageID": "615800991122",
                    "pageName": "Nova Peptides Factory Supply",
                    "isActive": True,
                    "startDate": int(time.time()) - 42 * 86400,
                    "collationCount": 4,
                    "publisherPlatform": ["FACEBOOK", "INSTAGRAM"],
                    "credits_remaining": 1285,
                    "aaa_info": (
                        {
                            "targets_eu": True,
                            "eu_total_reach": 18400,
                            "age_audience": {"min": 25, "max": 65},
                            "gender_audience": "All",
                            "payer_beneficiary_data": [{"payer": "Nova Bio LLC"}],
                            "age_country_gender_reach_breakdown": [
                                {
                                    "country": "GB",
                                    "age_gender_breakdowns": [
                                        {"age_range": "25-34", "male": 3200, "female": 2800, "unknown": 0},
                                        {"age_range": "35-44", "male": 4600, "female": 4100, "unknown": 0},
                                    ],
                                }
                            ],
                        }
                        if has_eu
                        else {}
                    ),
                    "snapshot": {
                        "page_name": "Nova Peptides Factory Supply",
                        "page_profile_uri": "https://www.facebook.com/615800991122",
                        "display_format": "VIDEO",
                        "cta_type": "SHOP_NOW",
                        "cta_text": "Shop Now",
                        "link_url": "https://novapeptides-example.com/products/retatrutide-10mg-kit",
                        "caption": "novapeptides-example.com",
                        "title": "Nova >=99% HPLC 10-Vial Kit",
                        "body": {"text": "US warehouse dispatch. >=99% HPLC COA verified 10 vials."},
                        "videos": [
                            {
                                "video_hd_url": "https://video.fbcdn.net/v/nova_hd.mp4",
                                "video_sd_url": "https://video.fbcdn.net/v/nova_sd.mp4",
                                "video_preview_image_url": "https://scontent.fbcdn.net/v/nova_poster.jpg",
                            }
                        ],
                    },
                },
            )

        if u.path == "/v1/facebook/profile":
            return self._send_json(
                200,
                {
                    "name": "Nova Peptides Factory Supply",
                    "category": "Biotechnology Company",
                    "followerCount": 9850,
                    "likeCount": 4280,
                    "email": "sales@novapeptides-example.com",
                    "phone": "+1-302-555-0188",
                    "website": "https://novapeptides-example.com",
                    "creationDate": "2024-03-15",
                    "credits_remaining": 1284,
                },
            )

        if u.path == "/v1/facebook/adLibrary/ad/transcript":
            return self._send_json(
                200,
                {
                    "transcript": "Every 10-vial lyophilized batch is third-party HPLC tested above 99 percent purity with fast US dispatch.",
                    "credits_remaining": 1283,
                },
            )

        return self._send_json(404, {"error": "not found"})


@pytest.fixture()
def adlib_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    srv = HTTPServer(("127.0.0.1", 0), _MockScrapeCreatorsHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_adlib.sqlite"))
    monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
    monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
    monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
    monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai_engine.local.json"))
    monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
    monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
    monkeypatch.setenv("ADBRAIN_MEDIA_PROXY", "none")

    app = create_app(tmp_path)
    with TestClient(app) as client:
        r_tech_login = client.post("/api/auth/login", json={"username": "tech", "password": "tech888"})
        assert r_tech_login.status_code == 200
        r_cfg = client.post(
            "/api/tech/scrapers/config",
            json={
                "default_provider": "scrapecreators",
                "media_proxy_url": "none",
                "providers": {
                    "scrapecreators": {
                        "enabled": True,
                        "api_key": "sc_mock_key_999",
                        "base_url": f"http://127.0.0.1:{port}/v1/facebook/adLibrary/search/ads",
                    }
                },
            },
        )
        assert r_cfg.status_code == 200
        client.cookies.clear()
        yield client, port
    srv.shutdown()


def _auth_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    tok = r.json()["token"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {tok}"}


def test_adlib_team_wide_rbac_credit_masking_and_8d_penetration(adlib_env):
    client, _ = adlib_env
    h_admin = _auth_headers(client, "admin", "peptides888")
    h_buyer = _auth_headers(client, "GH", "buyer123")
    h_tech = _auth_headers(client, "tech", "tech888")

    # 1. Topology closure remains 100% healthy with 40 active tables (including site_adlib_favorites per-site isolation table)
    topo = client.get("/api/admin/topology-audit", headers=h_admin).json()
    assert topo["healthy"] is True
    assert topo["active_tables_count"] == 40

    # 2. TECH is strictly blocked (403) from business/creative External Ad Library endpoints
    assert client.post("/api/adlib/search", headers=h_tech, json={"query": "Peptides"}).status_code == 403
    assert client.get("/api/adlib/detail?id=1063402342945135", headers=h_tech).status_code == 403

    # 3. BUYER (`GH`) has full access to keyword search, company search, direct ID & 8D penetration,
    #    while `credits_remaining` and API keys NEVER leak to BUYER!
    r_buyer_search = client.post(
        "/api/adlib/search",
        headers=h_buyer,
        json={"mode": "keyword", "query": "Peptides", "country": "US", "status": "ACTIVE"},
    )
    assert r_buyer_search.status_code == 200
    b_data = r_buyer_search.json()
    assert b_data["ok"] is True
    assert len(b_data["ads"]) == 2
    assert "credits_remaining" not in b_data
    assert "sc_mock_key_999" not in r_buyer_search.text

    # ADMIN sees `credits_remaining`
    r_admin_search = client.post(
        "/api/adlib/search",
        headers=h_admin,
        json={"mode": "keyword", "query": "Peptides", "country": "US", "status": "ACTIVE"},
    ).json()
    assert r_admin_search["credits_remaining"] == 1287

    # Company mode (`search/companies` -> `company/ads`) works for BUYER without credit leakage
    r_comp = client.get("/api/adlib/companies?q=Nova", headers=h_buyer).json()
    assert r_comp["companies"][0]["page_id"] == "615800991122"
    assert "credits_remaining" not in r_comp

    # Direct Ad Archive ID (`1063402342945135`) & 8-Dimension Penetration endpoints
    r_direct = client.post(
        "/api/adlib/search",
        headers=h_buyer,
        json={"mode": "keyword", "query": "1063402342945135", "country": "US"},
    ).json()
    assert r_direct["mode"] == "ad_id"
    assert r_direct["ads"][0]["page"] == "Nova Peptides Factory Supply"

    det = client.get("/api/adlib/detail?id=1063402342945135", headers=h_buyer).json()
    assert det["status"]["active"] is True
    assert "credits_remaining" not in det

    uk = client.get("/api/adlib/ukref?pageId=615800991122", headers=h_buyer).json()
    assert uk["ukAdCount"] == 1
    assert uk["agg"]["reach"] == 18400
    assert "credits_remaining" not in uk

    pg = client.get("/api/adlib/page?pageId=615800991122", headers=h_buyer).json()
    assert pg["email"] == "sales@novapeptides-example.com"
    assert "credits_remaining" not in pg

    mat = client.get("/api/adlib/company?pageId=615800991122&country=US", headers=h_buyer).json()
    assert len(mat["ads"]) == 1
    assert "credits_remaining" not in mat

    tr = client.get("/api/adlib/transcript?id=1063402342945135", headers=h_buyer).json()
    assert "99 percent purity" in tr["text"]
    assert "credits_remaining" not in tr


def test_skill_monitoring_baseline_diff_and_kb_linkage(adlib_env):
    client, _ = adlib_env
    h_buyer = _auth_headers(client, "GH", "buyer123")
    h_admin = _auth_headers(client, "admin", "peptides888")

    s_res = client.post(
        "/api/adlib/search",
        headers=h_buyer,
        json={"mode": "keyword", "query": "Peptides", "country": "US", "status": "ACTIVE"},
    ).json()
    base_ads = s_res["ads"]

    # Save baseline as BUYER
    save_r = client.post(
        "/api/adlib/baselines",
        headers=h_buyer,
        json={"mode": "keyword", "query": "Peptides", "country": "US", "status": "ACTIVE", "ads": base_ads},
    ).json()
    assert save_r["ok"] is True
    assert save_r["ads_count"] == 2

    # Simulate next weekly scan: 1 modified CTA/body, 1 absent, 1 brand-new ad
    mutated_first = {**base_ads[0], "cta": "Learn More", "body": "Updated winter cold-chain batch COA text."}
    brand_new = {
        **base_ads[1],
        "id": "2099887766554433",
        "ad_archive_id": "2099887766554433",
        "page": "BioPure US Lab",
    }
    cmp_r = client.post(
        "/api/adlib/baselines/compare",
        headers=h_buyer,
        json={
            "mode": "keyword",
            "query": "Peptides",
            "country": "US",
            "status": "ACTIVE",
            "ads": [mutated_first, brand_new],
        },
    ).json()
    rpt = cmp_r["report"]
    assert rpt["has_prior_baseline"] is True
    assert rpt["summary_counts"]["new_public_ad"] == 1
    assert rpt["summary_counts"]["creative_modified"] == 1
    assert rpt["summary_counts"]["inactive_or_absent"] == 1
    # Verify epistemic guardrails: absent ad is NOT claimed deleted, and public limits are stated
    absent_row = next(x for x in rpt["what_changed"] if x["change_type"] == "inactive_or_absent")
    assert "不代表被删除" in absent_row["visible_change"]
    assert any("不代表实际花费金额" in lim for lim in rpt["limits_and_review_flags"])

    # Ingest external ad into shared curated vault & 4-Layer Knowledge Vault
    ing = client.post("/api/adlib/ingest-to-kb", headers=h_buyer, json={"ad": base_ads[0]}).json()
    assert ing["ok"] is True
    assert ing["visual_category"] == "HPLC与第三方COA谱图背书"

    vault = client.get("/api/adlib/curated-vault", headers=h_buyer).json()
    assert vault["ok"] is True
    assert any(it["ext_ad_id"] == "1063402342945135" for it in vault["items"])

    # Stage for Creative Lab
    staged = client.post("/api/adlib/stage-for-lab", headers=h_buyer, json={"ad": base_ads[0]}).json()
    assert staged["ok"] is True
    assert staged["ad_archive_id"] == "1063402342945135"
    assert "HPLC" in staged["primary_text"]

    # Create a temporary buyer who saves a baseline, then delete that buyer -> zero FK error!
    cr_u = client.post("/api/admin/users", headers=h_admin, json={"buyer_code": "TMPB", "display_name": "临时投手", "password": "p123"}).json()
    h_tmp = _auth_headers(client, "TMPB", "p123")
    assert client.post(
        "/api/adlib/baselines",
        headers=h_tmp,
        json={"mode": "keyword", "query": "GHK-Cu", "country": "US", "status": "ACTIVE", "ads": base_ads},
    ).status_code == 200
    del_r = client.delete(f"/api/admin/users/{cr_u['user_id']}", headers=h_admin)
    assert del_r.status_code == 200


def test_adlib_favorites_folders_and_creative_lab_quick_stage(adlib_env):
    client, _ = adlib_env
    h_buyer = _auth_headers(client, "GH", "buyer123")
    h_tech = _auth_headers(client, "tech", "tech888")

    # TECH strictly forbidden on all favorites endpoints
    assert client.get("/api/adlib/favorites", headers=h_tech).status_code == 403
    assert client.post("/api/adlib/favorites/save", headers=h_tech, json={"id": 1}).status_code == 403
    assert client.post("/api/adlib/favorites/remove", headers=h_tech, json={"id": 1}).status_code == 403
    assert client.post("/api/adlib/favorites/folders", headers=h_tech, json={"action": "create", "name": "X"}).status_code == 403

    # Create a custom folder
    f_create = client.post("/api/adlib/favorites/folders", headers=h_buyer, json={"action": "create", "name": "美区瓶拍精选"})
    assert f_create.status_code == 200
    assert "美区瓶拍精选" in f_create.json()["folders"]

    # Fetch live search ads and bookmark the first ad into the custom folder with a note
    s_r = client.post("/api/adlib/search", headers=h_buyer, json={"mode": "keyword", "query": "Peptides", "country": "US"}).json()
    sample_ad = s_r["ads"][0]
    save_r = client.post(
        "/api/adlib/favorites/save",
        headers=h_buyer,
        json={"ad": sample_ad, "folder": "美区瓶拍精选", "note": "右下角COA构图干净，适合改TR20"},
    )
    assert save_r.status_code == 200
    saved = save_r.json()
    assert saved["ok"] is True
    assert saved["folder"] == "美区瓶拍精选"
    assert saved["favorites_count"] >= 1
    intel_id = saved["id"]

    # List favorites filtered by folder and search note
    fav_list = client.get("/api/adlib/favorites?folder=美区瓶拍精选&q=TR20", headers=h_buyer).json()
    assert fav_list["ok"] is True
    assert len(fav_list["items"]) == 1
    assert fav_list["items"][0]["id"] == intel_id
    assert fav_list["items"][0]["folder"] == "美区瓶拍精选"
    assert "TR20" in fav_list["items"][0]["note"]
    assert sample_ad["id"] in fav_list["starred_folder_map"]

    # Quick-pick stage directly by intel_id into Creative Lab
    staged = client.post("/api/adlib/stage-for-lab", headers=h_buyer, json={"intel_id": intel_id}).json()
    assert staged["ok"] is True
    assert staged["intel_id"] == intel_id
    assert staged["ad_archive_id"] == sample_ad["id"]
    assert staged["favorite_folder"] == "美区瓶拍精选"
    assert "TR20" in staged["favorite_note"]
    assert "HPLC" in staged["primary_text"]

    # Delete custom folder -> item safely moves back to 默认收藏
    f_del = client.post("/api/adlib/favorites/folders", headers=h_buyer, json={"action": "delete", "name": "美区瓶拍精选"})
    assert f_del.status_code == 200
    after_del = client.get("/api/adlib/favorites", headers=h_buyer).json()
    moved = next(it for it in after_del["items"] if it["id"] == intel_id)
    assert moved["folder"] == "默认收藏"

    # Remove from favorites -> starred=False, still preserved when include_unstarred=true
    rem = client.post("/api/adlib/favorites/remove", headers=h_buyer, json={"id": intel_id}).json()
    assert rem["ok"] is True
    fav_after_rem = client.get("/api/adlib/favorites", headers=h_buyer).json()
    assert all(it["id"] != intel_id for it in fav_after_rem["items"])
    all_after_rem = client.get("/api/adlib/favorites?include_unstarred=true", headers=h_buyer).json()
    assert any(it["id"] == intel_id and it["starred"] is False for it in all_after_rem["items"])

    # Hot keywords: 4 starter defaults + auto-added from search history + removable custom term
    assert client.get("/api/adlib/hot-keywords", headers=h_tech).status_code == 403
    hk0 = client.get("/api/adlib/hot-keywords", headers=h_buyer).json()["keywords"]
    assert [x["term"] for x in hk0[:4]] == ["Peptides", "Peptide Vials", "Peptide distributor", "Peptide Factory"]
    s_custom = client.post("/api/adlib/search", headers=h_buyer, json={"mode": "keyword", "query": "BPC-157 Kit", "country": "US"}).json()
    assert any(x["term"] == "BPC-157 Kit" and not x["is_default"] for x in s_custom["hot_keywords"])
    rem_hk = client.post("/api/adlib/hot-keywords/remove", headers=h_buyer, json={"term": "BPC-157 Kit"}).json()
    assert all(x["term"] != "BPC-157 Kit" for x in rem_hk["keywords"])
