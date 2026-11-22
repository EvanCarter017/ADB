"""Automated Acceptance Test Suite for External Competitor Scraper, 5-Step Vision Learning Pipeline,
and Strict `TECH` vs `ADMIN` vs `BUYER` RBAC Isolation (`tests/test_intel_and_tech_rbac.py`).

Covers all requirements of PRD Section 0–7:
1. Production `config/scrapers.local.json` initialization + zero official Meta API static scan (`graph.facebook.com`, `facebook_business`, `Marketing API`).
2. 5-step pipeline (`Fetch` -> `<3d` & Cosmetic Noise Filter with Positive Peptide Anchor Rescue -> Isolated Download to `data/intel_media/<YYYY-MM>/<sha256[:16]>.jpg` -> `64-bit pHash >= 0.90` Cluster Dedup -> Multimodal Vision AI Tagging & `domain_rule_memory` Sync).
3. All 3 third-party proxy adapters (`SearchAPI.io`, `ScrapeCreators`, `Apify`) + strict `auto_fallback = False` non-fallback guarantee.
4. Strict server-side HTTP `403` RBAC matrix across `TECH`, `ADMIN`, and `BUYER`, zero financial fields in `TECH` payloads, and zero API keys in `ADMIN` payloads.
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageEnhance

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.schema import connect_db
from app.ingestors.intel_scraper import (
    ensure_scrapers_config,
    fetch_from_configured_provider,
    get_effective_tech_credentials,
    is_cosmetic_or_supplement_noise,
    run_collection_pipeline,
)
from app.main import create_app
from app.settings import load_settings
from app.utils.image_hash import compute_bytes_md5_and_phash, phash_similarity


def _make_vial_creative_jpeg(brightness: float = 1.0) -> bytes:
    """Generate a structured synthetic peptide vial kit image whose minor brightness shift preserves `pHash >= 0.90`."""
    im = Image.new("RGB", (360, 360), (24, 38, 66))
    d = ImageDraw.Draw(im)
    for row in range(2):
        for col in range(5):
            x0 = 28 + col * 62
            y0 = 50 + row * 135
            d.rectangle([x0, y0, x0 + 44, y0 + 105], fill=(232, 240, 248), outline=(90, 130, 185), width=2)
            d.rectangle([x0 + 8, y0 - 12, x0 + 36, y0], fill=(37, 99, 235))
            d.rectangle([x0 + 6, y0 + 36, x0 + 38, y0 + 72], fill=(210, 225, 245))
    d.rectangle([28, 315, 332, 344], fill=(16, 185, 129))
    if brightness != 1.0:
        im = ImageEnhance.Brightness(im).enhance(brightness)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


class _MockExternalServices:
    """Thread-safe local HTTP server mocking SearchAPI, ScrapeCreators, Apify, CDN images, and OpenAI Vision."""

    def __init__(self) -> None:
        self.img_original = _make_vial_creative_jpeg(1.0)
        self.img_slight_shift = _make_vial_creative_jpeg(1.04)
        self.vision_calls = 0
        self.text_llm_calls = 0
        self.searchapi_calls = 0
        self.searchapi_queries: list[dict[str, list[str]]] = []
        self.scrapecreators_calls = 0
        self.apify_calls = 0
        self.image_downloads: list[str] = []
        self.force_searchapi_500 = False
        self._lock = threading.Lock()

        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args) -> None:  # silence test stdout noise
                return

            def _send_json(self, code: int, payload: object) -> None:
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                qs = parse_qs(parsed.query)
                base = f"http://127.0.0.1:{parent.port}"
                today = datetime.now(timezone.utc).date()

                if parsed.path == "/searchapi":
                    with parent._lock:
                        parent.searchapi_calls += 1
                        parent.searchapi_queries.append(qs)
                    if parent.force_searchapi_500:
                        self._send_json(500, {"error": "Simulated upstream SearchAPI outage"})
                        return
                    country = (qs.get("country") or ["US"])[0].upper()
                    kw_q = (qs.get("q") or [""])[0]
                    if kw_q == "BulkDyeTest":
                        ads = [
                            {
                                "ad_archive_id": "ext_dye_901",
                                "page_id": "pg_dye",
                                "page_name": "BulkDyeChem Industrial",
                                "headline": "Industrial Blue Chemical Powder",
                                "ad_text": "Bulk industrial pigment powder wholesale",
                                "start_date": (today - timedelta(days=14)).isoformat(),
                                "image_url": f"{base}/img/vial_orig.jpg",
                                "link_url": "https://bulkdye.example/powder",
                            }
                        ]
                        self._send_json(200, {"ads": ads})
                        return
                    if country == "US":
                        ads = [
                            {
                                "ad_archive_id": "ext_short_001",
                                "page_id": "pg_1",
                                "page_name": "Flash Lab",
                                "headline": "Lyophilized Peptides 10 Vials",
                                "ad_text": "Research vials purity 99% HPLC tested",
                                "start_date": (today - timedelta(days=1)).isoformat(),
                                "image_url": f"{base}/img/short.jpg",
                                "link_url": "https://flash-peptides.example/shop",
                            },
                            {
                                "ad_archive_id": "ext_cosmetic_002",
                                "page_id": "pg_2",
                                "page_name": "Glow Beauty Skincare",
                                "headline": "Luxury Lip Peptide & Eye Cream",
                                "ad_text": "Daily face serum and moisturizer with collagen powder for glowing skincare.",
                                "start_date": (today - timedelta(days=20)).isoformat(),
                                "image_url": f"{base}/img/cosmetic.jpg",
                                "link_url": "https://glow-beauty.example/lip",
                            },
                            {
                                "ad_archive_id": "ext_peptide_win_003",
                                "page_id": "pg_3",
                                "page_name": "Apex Peptide Synthesis",
                                "headline": "99% Purity Lyophilized Peptide Kit - 10 Vials",
                                "ad_text": "Direct GMP factory synthesis. Third-party HPLC & COA verified. US warehouse wholesale.",
                                "cta_text": "Learn More",
                                "start_date": (today - timedelta(days=18)).isoformat(),
                                "image_url": f"{base}/img/vial_orig.jpg",
                                "link_url": "https://apex-synthesis.example/catalog",
                            },
                        ]
                    else:
                        # PR returns the same visual creative (slight brightness tweak, pHash >= 0.90) under a new ad ID & 26 days!
                        ads = [
                            {
                                "ad_archive_id": "ext_peptide_dup_004",
                                "page_id": "pg_3",
                                "page_name": "Apex Peptide Synthesis",
                                "headline": "Wholesale Lyophilized Vials - PR Fast Delivery",
                                "ad_text": "99% Purity Peptides Kit with COA & HPLC report.",
                                "cta_text": "Send Message",
                                "start_date": (today - timedelta(days=26)).isoformat(),
                                "image_url": f"{base}/img/vial_shift.jpg",
                                "link_url": "https://apex-synthesis.example/pr",
                            }
                        ]
                    self._send_json(200, {"ads": ads})
                    return

                if parsed.path == "/scrapecreators":
                    with parent._lock:
                        parent.scrapecreators_calls += 1
                    self._send_json(
                        200,
                        {
                            "searchResults": [
                                {
                                    "adArchiveId": "sc_ad_101",
                                    "pageName": "BioVial Factory",
                                    "adTitle": "Custom Peptide Synthesis Factory",
                                    "adContent": "Lyophilized vials wholesale 99% purity HPLC",
                                    "startDate": (today - timedelta(days=12)).isoformat(),
                                    "image_urls": [f"{base}/img/vial_orig.jpg"],
                                }
                            ]
                        },
                    )
                    return

                if parsed.path == "/mock-lp/codename-shop":
                    html_doc = (
                        "<html><head><title>Apex Lab Research - TR-20 & NAD+ Vials</title></head>"
                        "<body><h1>10 Vials Blister Kits</h1><h2>Buy 2 Get 1 Free · Free Shipping over $200</h2>"
                        "<p>TR-20 20mg*10vials $55 · RT-20 $86 · NAD+ 100mg $35 · Janoshik HPLC COA verified. "
                        "Pay via Zelle, Crypto USDT or Visa. Contact https://wa.me/13055550199</p></body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html_doc)))
                    self.end_headers()
                    self.wfile.write(html_doc)
                    return

                if parsed.path == "/mock-lp/cloak-whitepage":
                    html_doc = (
                        "<html><head><title>Minimalist Cotton Tote Bags Studio</title></head>"
                        "<body><h1>Handmade Canvas Accessories</h1><p>Everyday eco tote bags $29.</p></body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html_doc)))
                    self.end_headers()
                    self.wfile.write(html_doc)
                    return

                if parsed.path.startswith("/img/"):
                    with parent._lock:
                        parent.image_downloads.append(parsed.path)
                    blob = parent.img_slight_shift if "shift" in parsed.path else parent.img_original
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(blob)))
                    self.end_headers()
                    self.wfile.write(blob)
                    return

                self._send_json(404, {"error": "not found"})

            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                length = int(self.headers.get("Content-Length") or 0)
                raw_body = self.rfile.read(length) if length > 0 else b""
                body_txt = raw_body.decode("utf-8", errors="ignore")
                base = f"http://127.0.0.1:{parent.port}"
                today = datetime.now(timezone.utc).date()

                if "/acts/apify~facebook-ads-scraper/run-sync-get-dataset-items" in parsed.path:
                    with parent._lock:
                        parent.apify_calls += 1
                    self._send_json(
                        200,
                        [
                            {
                                "adArchiveId": "apify_ad_201",
                                "pageName": "PurePeptide Lab",
                                "title": "HPLC Tested Research Peptides",
                                "body": "10 vials kit lyophilized 99% purity",
                                "startDate": (today - timedelta(days=9)).isoformat(),
                                "images": [{"original_image_url": f"{base}/img/vial_orig.jpg"}],
                            }
                        ],
                    )
                    return

                if parsed.path in ("/v1/chat/completions", "/v1/responses"):
                    is_vision = ("image_url" in body_txt) or ("input_image" in body_txt)
                    with parent._lock:
                        if is_vision:
                            parent.vision_calls += 1
                        else:
                            parent.text_llm_calls += 1
                    if is_vision:
                        is_fake_powder = "BulkDyeChem" in body_txt
                        if is_fake_powder:
                            reply_txt = json.dumps(
                                {
                                    "is_valid_peptide_ad": False,
                                    "reject_reason": "画面为泛化工散装蓝色染料粉末，与多肽西林瓶无关",
                                },
                                ensure_ascii=False,
                            )
                        else:
                            reply_txt = json.dumps(
                                {
                                    "is_valid_peptide_ad": True,
                                    "reject_reason": "",
                                    "visual_category": "HPLC与第三方COA谱图背书",
                                    "hook_angle": "10支装冻干西林瓶实拍叠加99% HPLC纯度图谱，直击海外科研大客户信任痛点",
                                    "compliance_tactic": "全篇采用Lyophilized/HPLC/COA科研试剂客观术语，瓶身盲标无医疗减肥词",
                                    "adaptation_guide": "改为45度冷色调实验台微距实拍本站在售RT/TR吸塑盒，附模糊批次COA角标（重构构图确保 pHash <= 85%）",
                                    "quality_score": 9.2,
                                },
                                ensure_ascii=False,
                            )
                    else:
                        reply_txt = "- **主导视觉流派**：HPLC与第三方COA谱图背书存活最久（26天，复投2条）。\n- **我方差异化重拍**：重构45度实验台构图使 `pHash <= 85%`。"
                    if parsed.path == "/v1/responses":
                        self._send_json(200, {"output_text": reply_txt})
                    else:
                        self._send_json(200, {"choices": [{"message": {"content": reply_txt}}]})
                    return

                self._send_json(404, {"error": "unknown post path"})

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture()
def mock_services():
    srv = _MockExternalServices()
    try:
        yield srv
    finally:
        srv.close()


@pytest.fixture()
def intel_env(monkeypatch, mock_services):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_intel.sqlite"))
        monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
        monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
        monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
        monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
        monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
        monkeypatch.setenv("SEED_DEMO_RECORDS", "1")
        monkeypatch.delenv("PEPTIDES_TECH_PASS", raising=False)
        app = create_app(tmp_path)
        with TestClient(app) as _:
            yield app, tmp_path, mock_services


def _login(app, username: str, password: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, f"Login failed for {username}: {r.text}"
    return c


# ---- 1. Production Config Initialization & Zero Official Meta API Static Scan ----
def test_1_scrapers_config_defaults_and_static_anti_association_scan(intel_env):
    _, tmp_path, _ = intel_env
    settings = load_settings(tmp_path)
    cfg = ensure_scrapers_config(settings)

    assert cfg["default_provider"] == "searchapi"
    assert cfg["auto_fallback"] is False
    assert cfg["providers"]["searchapi"]["enabled"] is True
    assert cfg["providers"]["searchapi"]["engine"] == "meta_ad_library"
    assert cfg["providers"]["scrapecreators"]["enabled"] is False
    assert cfg["providers"]["apify"]["enabled"] is False

    plan = cfg["collection_plan"]
    assert plan["schedule_enabled"] is True
    assert plan["interval_hours"] == 12
    assert plan["countries"] == ["ALL"]
    assert plan["media_type"] == "all"
    assert plan["max_ads_per_keyword"] == 80
    assert plan["min_running_days"] == 3
    assert plan["phash_dedup_threshold"] == 0.90
    assert plan["ai_auto_tag"] is True
    assert len(plan["watch_keywords"]) == 12
    assert "Lyophilized Peptides" in plan["watch_keywords"]
    assert "Peptide Vials" in plan["watch_keywords"]
    assert "10 Vials Peptides" in plan["watch_keywords"]
    assert "Peptides HPLC COA" in plan["watch_keywords"]
    assert "NAD+ Vials" in plan["watch_keywords"]
    assert "GHK-Cu Vials" in plan["watch_keywords"]
    assert "Peptide Price List" in plan["watch_keywords"]
    assert len(plan["exclude_noise_keywords"]) >= 10
    assert "lip peptide" in plan["exclude_noise_keywords"]
    assert "lyophilized" in plan["positive_anchor_terms"]
    assert "nad+" in plan["positive_anchor_terms"]
    assert "ghk-cu" in plan["positive_anchor_terms"]
    assert "lipo-c" in plan["positive_anchor_terms"]
    assert "factory" not in plan["positive_anchor_terms"]
    assert "kit" not in plan["positive_anchor_terms"]
    assert cfg["tech_account"]["username"] == "tech"
    assert cfg["tech_account"]["password"] == ""
    assert get_effective_tech_credentials(settings) == ("tech", "tech888")

    # Also verify initialized `scrapers_config_path` exists and `config/scrapers.local.json` is gitignored
    assert settings.scrapers_config_path.exists()
    gitignore_txt = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "scrapers.local.json" in gitignore_txt or "/config/" in gitignore_txt

    # Strict static anti-association scan across all backend & frontend source files
    forbidden = ("graph.facebook.com", "facebook_business", "Marketing API", "facebook.com/ads/library")
    src_files = [
        p
        for p in list((ROOT / "app").rglob("*"))
        if p.is_file() and p.suffix.lower() in (".py", ".js", ".css", ".html")
    ]
    assert len(src_files) >= 20
    for p in src_files:
        txt = p.read_text(encoding="utf-8")
        for term in forbidden:
            assert term not in txt, f"Forbidden official Meta identifier '{term}' found in {p}"


# ---- 2. 5-Step Pipeline: Noise Filter, Isolated Storage, pHash >= 0.90 Dedup & Single Vision Call ----
def test_2_five_step_pipeline_noise_filter_phash_dedup_and_memory_sync(intel_env):
    app, tmp_path, srv = intel_env
    tech = _login(app, "tech", "tech888")
    admin = _login(app, "admin", "peptides888")

    # Sanity-check our synthetic brightness-shifted JPEG pair has pHash similarity >= 0.90
    _, ph1 = compute_bytes_md5_and_phash(srv.img_original)
    _, ph2 = compute_bytes_md5_and_phash(srv.img_slight_shift)
    assert phash_similarity(ph1, ph2) >= 0.90

    # Verify 100% hard-veto blacklist (NEVER rescued by `factory` or `kit`), >2200-char story veto, and neutral `page_name` protection!
    neg_words = ["skincare", "neck cream", "bee venom", "for your dog", "alibaba.com"]
    pos_words = ["vial", "vials", "lyophilized", "hplc", "coa"]
    assert is_cosmetic_or_supplement_noise("Luxury neck cream bee venom factory kit", "Glow", neg_words, pos_words) is True
    assert is_cosmetic_or_supplement_noise("Stop buying collagen for your dog’s allergies", "Vet", neg_words, pos_words, landing_domain="shophealthypetz.com") is True
    assert is_cosmetic_or_supplement_noise("Source Chemicals factory kit", "B2B", neg_words, pos_words, landing_domain="m.alibaba.com") is True
    # Long >2200-char C-end story without physical peptide anchors -> vetoed!
    assert is_cosmetic_or_supplement_noise("My 61st birthday farm story... " * 90, "Rich women in 1895", neg_words, pos_words) is True
    # Disguised neutral `page_name` ("Beauty and Body Sculpting") with genuine peptide wholesale copy -> NOT vetoed!
    assert is_cosmetic_or_supplement_noise(
        "high quality Peptide factory, spot stock, safe delivery, contact me for price list",
        "Beauty and Body Sculpting",
        neg_words,
        pos_words,
        page_name="Beauty and Body Sculpting",
    ) is False

    # Configure TECH scraper & OpenAI Vision to point at local mock HTTP server (`1` watch keyword across `US` + `PR`)
    base = f"http://127.0.0.1:{srv.port}"
    r_sc = tech.post(
        "/api/tech/scrapers/config",
        json={
            "default_provider": "searchapi",
            "auto_fallback": False,
            "providers": {
                "searchapi": {
                    "enabled": True,
                    "api_key": "sa_mock_secret_key_1234567890",
                    "base_url": f"{base}/searchapi",
                    "engine": "meta_ad_library",
                }
            },
            "collection_plan": {
                "countries": ["US", "PR"],
                "watch_keywords": ["Lyophilized Peptides"],
                "min_running_days": 3,
                "phash_dedup_threshold": 0.90,
                "ai_auto_tag": True,
            },
        },
    )
    assert r_sc.status_code == 200

    r_ai = tech.post(
        "/api/ai/config",
        json={
            "provider": "openai_compatible",
            "base_url": f"{base}/v1",
            "api_key": "sk-mock-secret-openai-9876543210",
            "model": "gpt-6.2-astra",
            "wire_api": "chat_completions",
            "enabled": True,
        },
    )
    assert r_ai.status_code == 200

    # Snapshot internal uploads folder before external scrape
    uploads_dir = tmp_path / "data" / "uploads"
    uploads_before = set(uploads_dir.rglob("*")) if uploads_dir.exists() else set()

    # Trigger full 5-step pipeline synchronously via TECH endpoint
    run_res = tech.post("/api/tech/scrapers/run", json={}).json()
    assert run_res["ok"] is True
    run = run_res["run"]
    assert run["status"] == "ok"
    assert run["fetched_count"] == 4  # 3 from US + 1 from PR
    assert run["filtered_short_lived"] == 1  # ext_short_001 (1 day < 3 days)
    assert run["filtered_noise"] == 1  # ext_cosmetic_002 (lip peptide / eye cream / face serum)
    assert run["downloaded_new_count"] == 1  # ext_peptide_win_003 saved to data/intel_media/<YYYY-MM>/<sha256[:16]>.jpg
    assert run["dedup_merged_count"] == 1  # ext_peptide_dup_004 merged via 64-bit pHash >= 0.90!
    assert run["ai_tagged_count"] == 1

    # Short-lived & cosmetic noise images were NEVER downloaded; Vision LLM was called ONLY ONCE; V2 high-recall omits `keyword_exact_phrase`!
    assert "/img/short.jpg" not in srv.image_downloads
    assert "/img/cosmetic.jpg" not in srv.image_downloads
    assert srv.vision_calls == 1
    assert all("search_type" not in q for q in srv.searchapi_queries)

    # Internal `data/uploads/` creative folder is 100% untouched; `data/intel_media/<YYYY-MM>/*.jpg` holds the 1 unique image
    uploads_after = set(uploads_dir.rglob("*")) if uploads_dir.exists() else set()
    assert uploads_after == uploads_before
    intel_files = list((tmp_path / "data" / "intel_media").rglob("*.jpg"))
    assert len(intel_files) == 1
    assert len(intel_files[0].stem) == 16  # <sha256[:16]>.jpg

    # Verify ADMIN gallery view: 1 deduplicated creative cluster with `seen_ads_count == 2`, `max_running_days == 26`, `countries == ["PR", "US"]`
    gal = admin.get("/api/intel/gallery").json()
    assert gal["ok"] is True
    assert gal["total_count"] == 1
    item = gal["items"][0]
    assert item["seen_ads_count"] == 2
    assert item["max_running_days"] == 26
    assert sorted(item["countries"]) == ["PR", "US"]
    assert item["visual_category"] == "HPLC与第三方COA谱图背书"
    assert "pHash <= 85%" in item["adaptation_guide"]
    assert item["ai_tagged"] is True

    # Verify ADMIN can load the downloaded competitor original image via `/intel-media/...`
    img_resp = admin.get(item["media_url"])
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"].startswith("image/")

    # Verify ADMIN star/unstar & AI trend synthesis + automatic sync into `domain_rule_memory`
    st_resp = admin.post("/api/intel/star", json={"id": item["id"], "starred": True}).json()
    assert st_resp["ok"] is True and st_resp["starred"] is True
    assert admin.get("/api/intel/gallery?starred_only=true").json()["total_count"] == 1

    # Automatic scraper pipeline MUST NOT stuff truncated `AUTO_EXTERNAL_INTEL_SUMMARY` into `domain_rule_memory`!
    rules_auto = admin.get("/api/memory/domain-rules").json()["rules"]
    assert not any(r["rule_code"] == "AUTO_EXTERNAL_INTEL_SUMMARY" for r in rules_auto)

    # Explicit supervisor pin (`save_to_memory=True`) writes a clean playbook rule without raw `###` headers
    pin_res = admin.post("/api/intel/synthesize", json={"min_days": 3, "save_to_memory": True}).json()
    assert pin_res["ok"] is True
    rules_pinned = admin.get("/api/memory/domain-rules").json()["rules"]
    pinned = next(r for r in rules_pinned if r["rule_code"] == "R_PLAYBOOK_INTEL_CONSENSUS")
    assert "##" not in pinned["rule_text_cn"]


# ---- 3. Three Provider Adapters & Strict `auto_fallback = False` Non-Fallback Guarantee ----
def test_3_three_adapters_and_auto_fallback_false_guarantee(intel_env):
    _, tmp_path, srv = intel_env
    settings = load_settings(tmp_path)
    base = f"http://127.0.0.1:{srv.port}"

    cfg = {
        "default_provider": "searchapi",
        "auto_fallback": False,
        "providers": {
            "searchapi": {"enabled": True, "api_key": "k_sa", "base_url": f"{base}/searchapi", "engine": "meta_ad_library"},
            "scrapecreators": {"enabled": True, "api_key": "k_sc", "base_url": f"{base}/scrapecreators"},
            "apify": {
                "enabled": True,
                "api_token": "k_ap",
                "actor_id": "apify/facebook-ads-scraper",
                "base_url": base,
            },
        },
        "collection_plan": {"active_status": "active", "media_type": "image", "max_ads_per_keyword": 5},
    }

    # Test ScrapeCreators & Apify normalization contracts directly
    prov_sc, items_sc = fetch_from_configured_provider(cfg, keyword="Peptide Factory", country="US", provider_override="scrapecreators")
    assert prov_sc == "scrapecreators" and len(items_sc) == 1 and items_sc[0]["ext_ad_id"] == "sc_ad_101"

    prov_ap, items_ap = fetch_from_configured_provider(cfg, keyword="Research Peptides", country="US", provider_override="apify")
    assert prov_ap == "apify" and len(items_ap) == 1 and items_ap[0]["ext_ad_id"] == "apify_ad_201"

    # When `auto_fallback` is False and SearchAPI fails, ScrapeCreators & Apify MUST NOT be called silently!
    sc_before = srv.scrapecreators_calls
    ap_before = srv.apify_calls
    srv.force_searchapi_500 = True
    try:
        with pytest.raises(RuntimeError, match="SearchAPI HTTP 500"):
            fetch_from_configured_provider(cfg, keyword="Peptide Factory", country="US")
        assert srv.scrapecreators_calls == sc_before
        assert srv.apify_calls == ap_before

        # When `auto_fallback` is explicitly enabled by TECH (`True`), it falls back cleanly to `scrapecreators`
        cfg["auto_fallback"] = True
        used_p, fb_items = fetch_from_configured_provider(cfg, keyword="Peptide Factory", country="US")
        assert used_p == "scrapecreators"
        assert len(fb_items) == 1
    finally:
        srv.force_searchapi_500 = False


# ---- 4. Strict 4-Role RBAC Matrix (`TECH` vs `ADMIN` vs `BUYER`) & Zero Secret / Financial Leakage ----
def test_4_strict_rbac_isolation_zero_financials_in_tech_and_zero_keys_in_admin(intel_env):
    app, _, srv = intel_env
    tech = _login(app, "tech", "tech888")
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # Configure distinct secret markers via TECH so we can scan every ADMIN/BUYER payload for zero leakage
    raw_sa_secret = "sa_TOPSECRET_KEY_888999000"
    raw_ai_secret = "sk-TOPSECRET-OPENAI-KEY-777666555"
    assert tech.post(
        "/api/tech/scrapers/config",
        json={"providers": {"searchapi": {"api_key": raw_sa_secret, "base_url": f"http://127.0.0.1:{srv.port}/searchapi"}}},
    ).status_code == 200
    assert tech.post(
        "/api/ai/config",
        json={"provider": "openai_compatible", "api_key": raw_ai_secret, "base_url": f"http://127.0.0.1:{srv.port}/v1", "enabled": False},
    ).status_code == 200

    # A) TECH allowed endpoints -> 200, with masked keys and ZERO financial/business data
    ov_resp = tech.get("/api/tech/overview")
    assert ov_resp.status_code == 200
    ov_txt = ov_resp.text
    assert raw_sa_secret not in ov_txt  # Even TECH overview receives masked keys (`sa_TOP...99000`), never raw plaintext
    assert raw_ai_secret not in ov_txt
    for forbidden_fin in ("spend", "revenue", "profit", "cogs", "gross_paid", "roi", "roas", "$"):
        assert forbidden_fin not in ov_txt.lower(), f"Financial term '{forbidden_fin}' leaked into TECH overview!"

    assert tech.get("/api/ai/config").status_code == 200
    assert tech.post("/api/tech/scrapers/test", json={"provider": "searchapi"}).status_code == 200

    # B) TECH forbidden business / financial / SKU / report / memory / gallery endpoints -> ALL strictly HTTP 403!
    tech_forbidden_gets = [
        "/api/workbench",
        "/api/data",
        "/doc/team",
        "/api/cap",
        "/api/memory/global",
        "/api/memory/domain-rules",
        "/api/memory/personal",
        "/api/buyer/report",
        "/api/reports/list",
        "/api/me/cockpit",
        "/api/admin/skus/export",
        "/api/intel/gallery",
    ]
    for ep in tech_forbidden_gets:
        r = tech.get(ep)
        assert r.status_code == 403, f"TECH must get 403 on {ep}, got {r.status_code}"

    assert tech.post("/api/cap", json={}).status_code == 403
    assert tech.post("/api/intel/star", json={"id": 1, "starred": True}).status_code == 403
    assert tech.post("/api/intel/synthesize", json={}).status_code == 403

    # C) ADMIN forbidden technical / API-key / scraper config endpoints -> ALL strictly HTTP 403!
    admin_forbidden = [
        ("GET", "/api/tech/overview"),
        ("POST", "/api/tech/scrapers/config"),
        ("POST", "/api/tech/scrapers/test"),
        ("POST", "/api/tech/scrapers/run"),
        ("GET", "/api/ai/config"),
        ("POST", "/api/ai/config"),
        ("POST", "/api/ai/test"),
        ("POST", "/api/admin/llm-config"),
        ("POST", "/api/admin/llm-test"),
    ]
    for method, ep in admin_forbidden:
        r = admin.get(ep) if method == "GET" else admin.post(ep, json={})
        assert r.status_code == 403, f"ADMIN must get 403 on {method} {ep}, got {r.status_code}"

    # Verify zero secret or masked-key leakage in ADMIN `/api/workbench` and `/api/intel/gallery`
    wb_txt = admin.get("/api/workbench").text
    gal_txt = admin.get("/api/intel/gallery").text
    for payload_txt in (wb_txt, gal_txt):
        assert raw_sa_secret not in payload_txt
        assert raw_ai_secret not in payload_txt
        assert "sa_TOP" not in payload_txt
        assert "sk-TOP" not in payload_txt
        assert "masked_key" not in payload_txt

    # D) BUYER (`GH`) forbidden from BOTH `/api/tech/*`, `/api/ai/config`, AND `/api/intel/*` -> ALL HTTP 403!
    for method, ep in [
        ("GET", "/api/tech/overview"),
        ("POST", "/api/tech/scrapers/config"),
        ("GET", "/api/ai/config"),
        ("POST", "/api/ai/config"),
        ("GET", "/api/intel/gallery"),
        ("POST", "/api/intel/star"),
        ("POST", "/api/intel/synthesize"),
        ("GET", "/intel-media/2026-11/nonexistent.jpg"),
    ]:
        r = gh.get(ep) if method == "GET" else gh.post(ep, json={})
        assert r.status_code == 403, f"BUYER must get 403 on {method} {ep}, got {r.status_code}"

    # E) Path traversal protection on `/intel-media/`
    assert admin.get("/intel-media/../../config/scrapers.local.json").status_code in (400, 404)


# ---- 5. Vision AI Gatekeeper Rejection (`is_valid_peptide_ad: false`) & `archived=1` Cluster Idempotency ----
def test_5_vision_gatekeeper_rejection_and_archived_cluster_fast_drop(intel_env):
    app, _, srv = intel_env
    tech = _login(app, "tech", "tech888")
    admin = _login(app, "admin", "peptides888")
    base = f"http://127.0.0.1:{srv.port}"

    assert tech.post(
        "/api/tech/scrapers/config",
        json={
            "default_provider": "searchapi",
            "providers": {"searchapi": {"enabled": True, "api_key": "k_gate", "base_url": f"{base}/searchapi"}},
            "collection_plan": {"countries": ["US"], "watch_keywords": ["BulkDyeTest"], "ai_auto_tag": True},
        },
    ).status_code == 200
    assert tech.post(
        "/api/ai/config",
        json={"provider": "openai_compatible", "base_url": f"{base}/v1", "api_key": "sk-gate", "model": "gpt-6.2-astra", "enabled": True},
    ).status_code == 200

    v_before = srv.vision_calls
    r1 = tech.post("/api/tech/scrapers/run", json={}).json()
    assert r1["ok"] is True
    assert r1["run"]["downloaded_new_count"] == 0  # Rejected by Vision Gatekeeper!
    assert r1["run"]["filtered_noise"] == 1
    assert srv.vision_calls == v_before + 1

    # Supervisor gallery MUST remain 0 (rejected dye powder hidden via `archived = 1`)
    gal = admin.get("/api/intel/gallery").json()
    assert gal["total_count"] == 0

    # Second run against the exact same image/cluster_key: MUST NOT crash with UNIQUE constraint AND MUST NOT call Vision AI again!
    r2 = tech.post("/api/tech/scrapers/run", json={}).json()
    assert r2["ok"] is True
    assert r2["run"]["status"] == "ok"
    assert r2["run"]["filtered_noise"] == 1
    assert srv.vision_calls == v_before + 1


# ---- 6. V2 Funnel Penetration Probe, Non-Latin Noise Filter, SKU Catalog Awareness & Anti-Preach Scrubber ----
def test_6_v2_funnel_penetration_sku_awareness_and_anti_preach(intel_env):
    from app.db.schema import connect_db
    from app.ingestors.funnel_probe import (
        is_safe_external_storefront_url,
        load_our_sku_catalog_prompt_block,
        probe_competitor_funnel,
        strip_preachy_boilerplate,
    )

    _, tmp_path, srv = intel_env
    base = f"http://127.0.0.1:{srv.port}"

    # 1) Arabic / non-Latin regional hair care ads from `ALL` countries are immediately blocked
    assert is_cosmetic_or_supplement_noise(
        "اول لوشن يساعد علي وقف تساقط الشعر ويعيد انبات الشعر",
        "Hair vials",
    ) is True

    # 2) Social platform URLs are strictly blocked by `is_safe_external_storefront_url`
    assert is_safe_external_storefront_url("https://www.fb.com/page/123") is False
    assert is_safe_external_storefront_url("https://api.whatsapp.com/send?phone=8613800138000") is False
    assert is_safe_external_storefront_url("https://instagram.com/peptide_shop") is False

    # 3) WhatsApp Direct funnel extracts `+86` region & URL-decoded `text=` inquiry code
    wa_funnel = probe_competitor_funnel(
        {
            "link_url": "https://api.whatsapp.com/send?phone=8613312261998&text=Send+10vials+NAD%2B+price+list",
            "landing_domain": "api.whatsapp.com",
            "cta": "Send WhatsApp message",
            "headline": "Factory Direct",
            "ad_text": "99% purity lyophilized vials",
        }
    )
    assert wa_funnel["funnel_type"] == "WHATSAPP_DIRECT"
    assert "+86" in wa_funnel["whatsapp"]["wa_region"]
    assert "NAD+" in wa_funnel["whatsapp"]["wa_preset_text"]
    assert "💬" in wa_funnel["funnel_badge"]

    # 4) Storefront LP Probe extracts codename catalog, price band, promos, Janoshik/HPLC, and payment methods
    lp_funnel = probe_competitor_funnel(
        {
            "link_url": f"{base}/mock-lp/codename-shop?fbclid=IwAR_test_strip&utm_source=ig",
            "landing_domain": "127.0.0.1",
            "cta": "Shop Now",
            "headline": "NAD+ & Research Vials",
            "ad_text": "10 Vials Kits ready to ship",
        }
    )
    assert lp_funnel["funnel_type"] == "STOREFRONT_LP"
    assert "fbclid" not in lp_funnel["link_url"]
    probe_ok = lp_funnel["lp_probe"]
    assert probe_ok["probed"] is True
    assert probe_ok["lp_cloak_or_naming_style"] == "CODENAME_CATALOG"
    assert probe_ok["is_cloaked"] is False
    assert "$35 - $86" in probe_ok["lp_price_band"]
    assert any("Buy" in p for p in probe_ok["lp_promos"])
    assert any("Janoshik" in t for t in probe_ok["lp_trust_badges"])
    assert "Zelle" in probe_ok["lp_payment_hints"]
    assert "🛒" in lp_funnel["funnel_badge"]

    # 5) Storefront LP Cloak Whitepage detection (`🛡️ 落地页带斗篷`)
    cloak_funnel = probe_competitor_funnel(
        {
            "link_url": f"{base}/mock-lp/cloak-whitepage",
            "landing_domain": "127.0.0.1",
            "cta": "Shop Now",
            "headline": "Research Peptides 10 Vials",
            "ad_text": "99% purity",
        }
    )
    assert cloak_funnel["lp_probe"]["is_cloaked"] is True
    assert "斗篷" in cloak_funnel["funnel_badge"]

    # 6) First-party `sku_catalog_margins` awareness includes NAD+, Lipo-C, GHK-Cu, BPC, TR20, RT20
    con = connect_db(tmp_path / "data" / "test_intel.sqlite")
    try:
        sku_block = load_our_sku_catalog_prompt_block(con)
    finally:
        con.close()
    for term in ("NAD+", "GHK-Cu", "BPC", "TR20", "RT20"):
        assert term in sku_block
    assert ("Lipo-C" in sku_block) or ("LIPO-C" in sku_block)

    # 7) Deterministic anti-preaching scrubber removes legalistic scolding
    dirty_ai_txt = "前台用 NAD100 10支装门面引流转化极佳。图片不能证明纯度，投放191天不代表平台合规，NAD+不是多肽。建议重拍使 pHash <= 85%。"
    cleaned_txt = strip_preachy_boilerplate(dirty_ai_txt)
    assert "不代表平台合规" not in cleaned_txt
    assert "图片不能证明纯度" not in cleaned_txt
    assert "NAD+不是多肽" not in cleaned_txt
    assert "NAD100" in cleaned_txt
    assert "pHash <= 85%" in cleaned_txt


