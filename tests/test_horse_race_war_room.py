"""Automated Acceptance Test Suite for the Dual-Leaderboard Horse-Racing Engine,
Cold-Start/Legacy 4-Cohort Isolation Protocol, S/A-Tier 14-D Visitor Purification,
and 4-Tab War Room (`tests/test_horse_race_war_room.py`).

Verifies all DoD requirements in PRD Sections 一 through 七:
1. Legacy import (`legacy_winner`, `legacy_falsified`, `legacy_unverified`) + 0% `mu_s` contamination + <3s `MD5 + pHash >85%` block + 400 remix block on falsified creatives.
2. `0-Data` brand-new site cold-start (`CPQI_target = $35`, `mu_0 ≈ 2.857`), strict `0%` CTR/Visit positive weight, session-deduplicated `clean_visit_rate_pct <= 100%` (eliminating `114.3%` bug), S-tier bot scrubbing, `<75%` cloak sentinel, `<0.8%` 24h CTR fuse, and A-tier `B2B_Persona_Score` daytime clinic vs nighttime Android differentiation.
3. Stage A vs Stage B/C promotion (`X/3` staging slots), Cross-Site Top 10 `Lift_i = lambda_hat_i / mu_s`, non-image-leaking heterogeneous clone workorders + anti-fake-wash gate, and strict `TECH` HTTP `403` isolation.
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageEnhance

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import create_app
from app.utils.tz_clock import today_pt_str


def _make_distinct_img(seed: int, brightness: float = 1.0) -> bytes:
    im = Image.new("RGB", (320, 320), ((seed * 37) % 180 + 20, (seed * 59) % 160 + 30, (seed * 83) % 170 + 40))
    d = ImageDraw.Draw(im)
    for y in range(4):
        for x in range(4):
            if ((x * 5 + y * 7 + seed) % 3) == 0:
                d.rectangle([x * 78 + 8, y * 78 + 8, x * 78 + 66, y * 78 + 66], fill=(240, 245, 250))
    d.ellipse([40 + (seed * 19) % 90, 60, 220, 240], fill=((seed * 97) % 200 + 30, 90, 150))
    if brightness != 1.0:
        im = ImageEnhance.Brightness(im).enhance(brightness)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def hr_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_hr.sqlite"))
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


# ---- DoD #1: Legacy Import, 4-Cohort Split, Zero `mu_s` Contamination & <3s pHash >85% Gate ----
def test_dod_1_legacy_cohort_isolation_zero_prior_pollution_and_3s_phash_gate(hr_env):
    app, tmp_path = hr_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # Build a legacy_import/{creatives,csv} folder containing:
    # 1) Unbound wild campaign (`老计划_无码01`, $260 spend, 0 orders) -> `legacy_unverified`
    # 2) HK off-target small test (`C8801`, HK, $6.80, 8 LPV / 7 Clicks = 114.3% dirty rate!) -> `legacy_unverified`
    # 3) Proven 14-order legacy winner (`C8801` in US, $420 spend, 14 purchases -> CPA $30.00) -> `legacy_winner` (Tab 3)
    # 4) Proven $150 0-order US dead creative (`C8802` in US, $150 spend, 90 LPV / 100 Clicks = 90% >= 75%, 0 IC, 0 pur) -> `legacy_falsified` (Tab 4)
    # 5) Prematurely stopped $18 creative (`C8803` in US, $18 spend < $25) -> `legacy_unverified`
    leg_dir = tmp_path / "legacy_import"
    (leg_dir / "creatives").mkdir(parents=True, exist_ok=True)
    (leg_dir / "csv").mkdir(parents=True, exist_ok=True)

    img_win14 = _make_distinct_img(101)
    img_dead150 = _make_distinct_img(202)
    img_early18 = _make_distinct_img(303)
    (leg_dir / "creatives" / "s0008_C8801_win14.png").write_bytes(img_win14)
    (leg_dir / "creatives" / "s0008_C8802_dead150.png").write_bytes(img_dead150)
    (leg_dir / "creatives" / "s0008_C8803_early18.png").write_bytes(img_early18)

    csv_txt = (
        "报告开始日期,报告结束日期,广告系列名称,国家/地区,已花费金额 (USD),展示次数,链接点击量,落地页浏览量,结账发起次数,成效,成效指标\n"
        "2026-11-10,2026-11-19,老计划_无码混跑01,US,260.00,4500,130,115,0,0,\n"
        "2026-11-10,2026-11-19,GH_HK_Test_C8801,HK,6.80,120,7,8,0,0,\n"
        "2026-11-10,2026-11-19,GH_US_Win_C8801,US,420.00,8200,240,218,16,14,actions:purchase\n"
        "2026-11-10,2026-11-19,GH_US_Dead_C8802,US,150.00,3600,100,90,0,0,\n"
        "2026-11-10,2026-11-19,GH_US_Early_C8803,US,18.00,410,12,11,0,0,\n"
    )
    (leg_dir / "csv" / "s0008_legacy_nov.csv").write_bytes(csv_txt.encode("utf-8-sig"))

    mig = admin.post("/api/admin/legacy-migrate", json={"legacy_folder": str(leg_dir), "default_site_id": "s0008"}).json()
    assert mig["ok"] is True
    assert mig["fingerprinted_creatives_total"] >= 3
    assert mig["tab3_legacy_winners_count"] == 1
    assert mig["tab3_legacy_winners"][0]["global_cr_id"] == "s0008_C8801"
    assert mig["tab4_legacy_falsified_count"] == 1
    assert mig["tab4_legacy_falsified"][0]["global_cr_id"] == "s0008_C8802"
    assert mig["legacy_unverified_creatives_count"] == 1
    assert mig["legacy_unverified_creatives"][0]["global_cr_id"] == "s0008_C8803"
    assert mig["legacy_unverified_breakdown"]["unbound_wild_rows"] == 1
    assert mig["legacy_unverified_breakdown"]["off_target_geo_rows"] == 1

    # Verify site prior `mu_s` on `s0008` ONLY reflects clean verified `C8801` ($420, 16 IC) + `C8802` ($150, 0 IC) = $570,
    # and strictly EXCLUDES the $260 unbound wild row, $6.80 HK row, and $18 premature `C8803`!
    prior_s0008 = mig["site_priors_after_clean_isolation"]["s0008"]
    assert prior_s0008["clean_spend_14d_usd"] == 570.0
    assert prior_s0008["clean_intent_14d_cnt"] == 16

    # Verify War Room Tab routing & `can_remix = False` on Tab 4 dead creative
    war = admin.get("/api/horse-race/war-room?site_id=s0008").json()
    assert len(war["tab1_personal_horse_race"]) == 0  # Zero legacy pollution in Tab 1!
    assert [x["global_cr_id"] for x in war["tab3_main_and_legacy_winners"]] == ["s0008_C8801"]
    tab4_bl = war["tab4_falsified_and_archive"]["falsified_blacklist"]
    assert [x["global_cr_id"] for x in tab4_bl] == ["s0008_C8802"]
    assert tab4_bl[0]["can_remix"] is False

    # Retired OA clone workorder routes return 404
    assert admin.post("/api/horse-race/dispatch-clones", json={"seed_global_cr_id": "s0008_C8802"}).status_code == 404
    assert admin.post("/api/admin/clone-1-to-n", json={"seed_global_cr_id": "s0008_C8802"}).status_code == 404

    # 3-Second Vault MD5 + pHash (>85%) block when buyer tries re-uploading tweaked version of dead/old image
    t0 = time.perf_counter()
    dup_res = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "Direct peptide kits >=99% HPLC COA verified, shop online.",
            "headline_text": "Shop Direct",
            "description_text": "Fast US Delivery",
        },
        files={"file": ("reupload_dead.png", _make_distinct_img(202, brightness=1.03), "image/png")},
    ).json()
    elapsed = time.perf_counter() - t0
    assert elapsed < 3.0
    assert dup_res["verdict"] == "HARD_GATE_BLOCK"
    assert any(v["code"] in ("BLACKLISTED_WASTE_CREATIVE", "DUPLICATE_VAULT_CREATIVE") for v in dup_res["hard_gate_violations"])


# ---- DoD #2: `0-Data` Brand-New Site Cold-Start, 0% CTR/Visit Weight, <=100% Visit Cap & A-Tier Persona ----
def test_dod_2_cold_start_zero_ctr_weight_clean_visit_cap_and_persona_ranking(hr_env):
    app, _ = hr_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # 1. Verify brand-new `s0008` with 0 spend anchors cleanly at `CPQI_target = $35` (`mu_0 ≈ 2.8571`)
    war0 = gh.get("/api/horse-race/war-room").json()
    p0 = war0["site_priors"]["s0008"]
    assert p0["is_cold_start"] is True
    assert p0["equiv_baseline_cpqi_usd"] == 35.0
    assert abs(p0["mu_s"] - (100.0 / 35.0)) < 1e-3

    # 2. Issue 2 standard_abo creatives on `s0008`
    def _issue_cr(seed_n: int, title: str) -> tuple[str, str]:
        aud = gh.post(
            "/api/creatives/pre-audit",
            data={
                "site_id": "s0008",
                "target_country": "US",
                "post_format": "LINK_CARD",
                "primary_text": "HPLC >=99% COA 10-vial kits in stock — shop online on our website.",
                "headline_text": title,
                "description_text": "5-8 Days US Delivery",
                "l1_product_line": "冻干瓶组合套盒",
                "l1_offer_structure": "阶梯批发报价",
                "l1_target_tier": "诊所/实验室 B2B",
            },
            files={"file": (f"new_{seed_n}.png", _make_distinct_img(seed_n), "image/png")},
        ).json()
        assert aud["can_issue_link"] is True
        iss = gh.post("/api/creatives/confirm-link", json={"draft_cr_id": aud["draft_cr_id"]}).json()
        return iss["global_cr_id"], iss["store_cr_code"]

    cr_clickbait, code_cb = _issue_cr(501, "Clickbait C-End Ad")
    cr_b2b_seed, code_b2b = _issue_cr(502, "Clinic B2B Seed Ad")

    cur_pt = today_pt_str()
    # Both spend exact same $20.00 on Day 1 with `0` Purchases and `0` Checkouts!
    # `cr_clickbait` has HUGE CTR (5.0%, 50 clicks / 1000 impr) and raw dirty LPV = 58 (116.0% > 100%!)
    # `cr_b2b_seed` has modest CTR (1.4%, 14 clicks / 1000 impr) and 12 LPV (85.7%)
    day1_csv = (
        f"Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Checkouts initiated,Purchases\n"
        f"{cur_pt},{cur_pt},GH_ABO_1,ad_cb_1,GH_US_ABO_{code_cb}_LinkCard_1121,US,20.00,1000,50,58,0,0\n"
        f"{cur_pt},{cur_pt},GH_ABO_2,ad_b2b_2,GH_US_ABO_{code_b2b}_LinkCard_1121,US,20.00,1000,14,12,0,0\n"
    ).encode("utf-8")
    assert gh.post("/api/ad-accounts/FS_HR_01/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    assert gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "FS_HR_01", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("day1.csv", day1_csv, "text/csv")},
    ).status_code == 200

    # Feed 14-D visitor logs:
    # - `cr_clickbait`: 55 duplicate/bot hits (including AWS datacenter bots + same `click_session_id` reloads) + nighttime 02:30 EST cheap Android bounces!
    cb_visitors = []
    for i in range(8):
        cb_visitors.append(
            {
                "visit_id": f"v_bot_{i}",
                "click_session_id": f"sess_bot_{i}",
                "site_id": "s0008",
                "store_cr_code": code_cb,
                "visited_at_gmt": f"{cur_pt}T07:30:00Z",  # 02:30 EST
                "ip_type": "DATACENTER",
                "isp_name": "Amazon AWS EC2",
                "os_name": "Linux",
                "device_type": "desktop",
            }
        )
    for i in range(10):
        # Duplicate page reloads sharing `sess_cb_night` + low-end Android 3s bounce at 02:30 EST
        cb_visitors.append(
            {
                "visit_id": f"v_cb_{i}",
                "click_session_id": f"sess_cb_{i // 2}",  # 10 raw hits -> only 5 unique sessions!
                "site_id": "s0008",
                "store_cr_code": code_cb,
                "visited_at_gmt": f"{cur_pt}T07:30:00Z",  # 02:30 EST (dead of night)
                "os_name": "Android",
                "os_version": "9.0",
                "screen_resolution": "360x640",
                "device_type": "mobile",
                "funnel_stage": "Browse",
                "page_views_count": 1,
                "dwell_seconds": 3,
                "viewed_catalog": 0,
            }
        )

    # - `cr_b2b_seed`: 12 clean daytime (10:30 EST = 15:30 UTC) Windows/macOS & iOS 18 Pro sessions viewing wholesale catalog!
    b2b_visitors = []
    for i in range(12):
        b2b_visitors.append(
            {
                "visit_id": f"v_b2b_{i}",
                "click_session_id": f"sess_b2b_{i}",
                "site_id": "s0008",
                "store_cr_code": code_b2b,
                "visited_at_gmt": f"{cur_pt}T15:30:00Z",  # 10:30 EST clinic working hours!
                "os_name": "Windows" if i % 2 == 0 else "iOS",
                "os_version": "11" if i % 2 == 0 else "18.2",
                "device_type": "desktop" if i % 2 == 0 else "mobile",
                "device_model_raw": "PC" if i % 2 == 0 else "iPhone 16 Pro",
                "screen_resolution": "1920x1080" if i % 2 == 0 else "440x956",
                "funnel_stage": "ViewContent",
                "page_views_count": 4,
                "dwell_seconds": 65,
                "viewed_catalog": 1,
            }
        )
    assert gh.post("/api/visitors/ingest", json={"visitors": cb_visitors + b2b_visitors}).status_code == 200

    war = gh.get("/api/horse-race/war-room").json()
    tab1 = war["tab1_personal_horse_race"]
    assert len(tab1) == 2

    # B2B daytime clinic creative MUST rank #1 above C-end clickbait despite 1.4% vs 5.0% CTR!
    assert tab1[0]["global_cr_id"] == cr_b2b_seed
    assert tab1[1]["global_cr_id"] == cr_clickbait
    b2b_card, cb_card = tab1[0], tab1[1]

    assert b2b_card["score_breakdown"]["ctr_visit_pts"] == 0.0
    assert cb_card["score_breakdown"]["ctr_visit_pts"] == 0.0
    assert b2b_card["clean_visit_rate_pct"] <= 100.0
    assert cb_card["clean_visit_rate_pct"] <= 100.0
    assert b2b_card["b2b_persona_score"] >= 85.0
    assert cb_card["b2b_persona_score"] < 25.0
    assert b2b_card["score_personal"] > cb_card["score_personal"] + 15.0
    assert "访客质量好" in b2b_card["verdict_sub_tag"]
    # Genuine broken-link/bot outage (`cb_card`: 50 clicks >= 15, 0 LPV, 18 raw hits = 36% < 50%, 0 ATC/IC/Paid) triggers `LINK_ANOMALY_HOLD`!
    assert cb_card["verdict_code"] == "LINK_ANOMALY_HOLD"

    # Verify Admin-only Tab 2 is empty for Buyer role (`GH`) and accessible to `ADMIN`
    assert war["tab2_global_top10"] == []
    assert admin.get("/api/horse-race/war-room").status_code == 200


# ---- DoD #3: Promotion, Cross-Site Lift Top 10, Cross-Site pHash Anti-Collision & TECH 403 ----
def test_dod_3_promotion_lift_top10_cross_site_phash_and_tech_403(hr_env):
    app, _ = hr_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")
    lm = _login(app, "LM", "buyer123")
    tech = _login(app, "tech", "tech888")

    # 1. TECH strictly receives HTTP 403 on ALL financial & horse-race endpoints, and retired OA endpoints return 404!
    for method, ep in [
        ("GET", "/api/horse-race/war-room"),
        ("POST", "/api/horse-race/promote"),
        ("POST", "/api/horse-race/blacklist"),
        ("POST", "/api/wa-inquiries/ingest"),
        ("POST", "/api/admin/legacy-migrate"),
    ]:
        r = tech.get(ep) if method == "GET" else tech.post(ep, json={})
        assert r.status_code == 403, f"TECH must receive 403 on {method} {ep}, got {r.status_code}"

    assert admin.post("/api/horse-race/dispatch-clones", json={}).status_code == 404
    assert admin.get("/api/horse-race/workorders").status_code == 404
    assert admin.post("/api/admin/clone-1-to-n", json={}).status_code == 404

    # 2. Create a winning creative on `s0008` ($60 spend, 2 checkouts + 1 wholesale $500 WA inquiry -> I=3, CPQI=$20 <= $35!)
    seed_img = _make_distinct_img(707)
    aud = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "HPLC >=99% COA 10-vial kits wholesale tiered pricing on our website.",
            "headline_text": "Direct Lab Kits",
            "description_text": "Cold Chain US Stock",
            "l1_product_line": "冻干瓶组合套盒",
            "l1_offer_structure": "阶梯批发报价",
            "l1_target_tier": "诊所/实验室 B2B",
            "concept_id": "CPT_WIN_707",
        },
        files={"file": ("win707.png", seed_img, "image/png")},
    ).json()
    iss = gh.post("/api/creatives/confirm-link", json={"draft_cr_id": aud["draft_cr_id"]}).json()
    win_cr_id, win_code = iss["global_cr_id"], iss["store_cr_code"]

    win_csv = (
        f"Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Checkouts initiated,Purchases\n"
        f"2026-11-20,2026-11-21,GH_ABO_Win,ad_w707,GH_US_ABO_{win_code}_LinkCard_1120,US,60.00,1500,32,29,2,1\n"
    ).encode("utf-8")
    assert gh.post("/api/ad-accounts/FS_HR_02/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    assert gh.post("/api/csv/upload", data={"site_id": "s0008", "ad_account_id": "FS_HR_02"}, files={"file": ("w.csv", win_csv, "text/csv")}).status_code == 200
    assert gh.post(
        "/api/wa-inquiries/ingest",
        json={"site_id": "s0008", "store_cr_code": win_code, "is_qualified_wholesale": True, "estimated_order_usd": 520.0},
    ).status_code == 200

    war_admin = admin.get("/api/horse-race/war-room").json()
    assert "clone_workorders" not in war_admin
    top10 = war_admin["tab2_global_top10"]
    assert any(x["global_cr_id"] == win_cr_id for x in top10)
    win_entry = next(x for x in top10 if x["global_cr_id"] == win_cr_id)
    assert win_entry["cpqi_usd"] == 20.0  # $60 / (2 IC + 1 WA) = $20.00 <= $35!
    assert win_entry["lift_vs_site"] >= 1.10
    assert win_entry["can_promote"] is True
    assert win_entry["can_remix"] is True

    # 3. Promote `win_cr_id` to `s0008` Main Pool (Stage A since 7d IC < 50)
    prom = gh.post("/api/horse-race/promote", json={"global_cr_id": win_cr_id, "post_id": "122099_887766"}).json()
    assert prom["ok"] is True
    assert prom["pixel_stage"] == "STAGE_A_SHALLOW_ICEBREAK"
    assert prom["post_id_locked"] == "122099_887766"

    # 4. Cross-site pHash collision gate: LM (`s0009`) tries submitting a 2% brightness copy of `s0008` image -> HARD BLOCK!
    fake_wash_img = _make_distinct_img(707, brightness=1.02)
    bad_sub = lm.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0009",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "HPLC >=99% COA 10-vial kits wholesale tiered pricing on our website.",
            "headline_text": "Shop Direct",
            "description_text": "Fast Dispatch",
        },
        files={"file": ("fake_wash.png", fake_wash_img, "image/png")},
    ).json()
    assert bad_sub["verdict"] == "HARD_GATE_BLOCK"
    assert any(v["code"] == "CROSS_SITE_PHASH_COLLISION" for v in bad_sub["hard_gate_violations"])

    # 5. LM uploads a genuinely distinct creative (`pHash <= 80%`) -> PASSES & issues store link!
    genuinely_new_img = _make_distinct_img(919)
    ok_sub = lm.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0009",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "Cold-chain US warehouse packed 10-vial kits — shop online with fast dispatch.",
            "headline_text": "Cold Chain Stock",
            "description_text": "Tracked Delivery",
        },
        files={"file": ("hetero_new.png", genuinely_new_img, "image/png")},
    ).json()
    assert ok_sub["can_issue_link"] is True
    lm_iss = lm.post("/api/creatives/confirm-link", json={"draft_cr_id": ok_sub["draft_cr_id"]}).json()
    assert lm_iss["ok"] is True


# ---- DoD #4: Zero-Spend CSV Guard, Small-Sample Persona Guard, Cross-Site Dup Warning & AI Remix Prescriptions ----
def test_dod_4_zero_spend_csv_guard_small_sample_dup_warning_and_ai_remix_prescriptions(hr_env):
    import sqlite3

    app, tmp_path = hr_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")
    tech = _login(app, "tech", "tech888")

    # 1. Issue a creative on `s0008` and ingest 2 visitors + 1 paid order BEFORE uploading any CSV spend
    aud = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "Direct factory 10-vial lyophilized kits >=99% HPLC COA verified.",
            "headline_text": "Factory Direct Kits",
            "description_text": "Fast US Shipping",
            "hook_tag": "工厂直供",
            "selling_point_tag": "99%COA认证",
            "landing_value": "bestselling",
        },
        files={"file": ("zero_spend_seed.png", _make_distinct_img(818), "image/png")},
    ).json()
    assert aud["can_issue_link"] is True
    iss = gh.post("/api/creatives/confirm-link", json={"draft_cr_id": aud["draft_cr_id"]}).json()
    cr_id, cr_code = iss["global_cr_id"], iss["store_cr_code"]

    # Simulate WP-synced `created_by_user_id = NULL` + cross-site duplicate image on `s0009`
    from contextlib import closing

    with closing(sqlite3.connect(tmp_path / "data" / "test_hr.sqlite")) as con:
        con.row_factory = sqlite3.Row
        con.execute("UPDATE creatives_vault SET created_by_user_id = NULL WHERE global_cr_id = ?", (cr_id,))
        src_row = dict(con.execute("SELECT * FROM creatives_vault WHERE global_cr_id = ?", (cr_id,)).fetchone())
        src_row["global_cr_id"] = "s0009_C9901"
        src_row["site_id"] = "s0009"
        src_row["store_cr_code"] = "C9901"
        cols = list(src_row.keys())
        con.execute(
            f"INSERT INTO creatives_vault ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            [src_row[k] for k in cols],
        )
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, attributed_cr_id, customer_hash, country_code,
                payment_status, items_json, subtotal_usd, shipping_paid_usd, gross_paid_usd,
                snapshot_fx_rate, cogs_100box_usd, shipping_cost_usd, acct_net_profit_usd,
                is_internal_test, created_at_gmt, settlement_date_pt
            ) VALUES (
                'ORD_ZS_1', 'WOOCOMMERCE', 's0008', ?, 'cust_zs_1', 'US',
                'PAID', '[]', 325.0, 0.0, 325.0,
                7.2, 85.0, 20.0, 180.0,
                0, '2026-11-21T16:00:00Z', '2026-11-21'
            )
            """,
            (cr_id,),
        )
        con.commit()

    assert gh.post(
        "/api/visitors/ingest",
        json={
            "visitors": [
                {
                    "visit_id": "v_zs_1",
                    "click_session_id": "sess_zs_1",
                    "site_id": "s0008",
                    "store_cr_code": cr_code,
                    "visited_at_gmt": "2026-11-21T07:30:00Z",
                    "os_name": "Android",
                    "device_type": "mobile",
                    "dwell_seconds": 4,
                },
                {
                    "visit_id": "v_zs_2",
                    "click_session_id": "sess_zs_2",
                    "site_id": "s0008",
                    "store_cr_code": cr_code,
                    "visited_at_gmt": "2026-11-21T07:35:00Z",
                    "os_name": "Android",
                    "device_type": "mobile",
                    "dwell_seconds": 5,
                },
            ]
        },
    ).status_code == 200

    war = admin.get("/api/horse-race/war-room").json()
    card = next(x for x in war["tab1_personal_horse_race"] if x["global_cr_id"] == cr_id)
    assert card["spend_usd"] == 0.0
    assert card["paid_orders_cnt"] == 1
    assert card["cpqi_usd"] is None
    assert card["realized_cpa_usd"] is None
    assert card["verdict_code"] == "AWAITING_CSV_SPEND"
    assert card["can_promote"] is False
    assert card["can_blacklist"] is False
    assert card["creator_name"] != "—"  # Resolved via `site_buyer_assignments`!
    assert "访客样本少" in card["persona_badge_cn"]
    assert "共用同张原图" in card["cross_site_dup_warning"]

    # 2. RBAC & Blacklist check on `/api/horse-race/ai-remix-prescriptions`
    assert tech.post("/api/horse-race/ai-remix-prescriptions", json={"seed_global_cr_id": cr_id}).status_code == 403
    assert gh.post("/api/horse-race/ai-remix-prescriptions", json={"seed_global_cr_id": cr_id}).status_code == 403

    rx = admin.post("/api/horse-race/ai-remix-prescriptions", json={"seed_global_cr_id": cr_id})
    assert rx.status_code == 200, rx.text
    rx_json = rx.json()
    assert rx_json["ok"] is True
    assert len(rx_json["core_winning_dna"]) == 3
    assert len(rx_json["prescriptions"]) >= 1
    first_p = rx_json["prescriptions"][0]
    assert first_p["site_id"] != "s0008"
    assert first_p["brand_name"] in first_p["image_prompt"]
    assert first_p["brand_name"] in first_p["ad_copy"]
    # Round-2 §2.7: Ad copy MUST NOT expose site domains or URLs
    assert first_p["domain"] not in first_p["ad_copy"]

    # Blacklisted creative must be rejected with HTTP 400
    with closing(sqlite3.connect(tmp_path / "data" / "test_hr.sqlite")) as con2:
        con2.execute("UPDATE creatives_vault SET lifecycle_state = 'BLACKLISTED' WHERE global_cr_id = 's0009_C9901'")
        con2.commit()
    assert admin.post("/api/horse-race/ai-remix-prescriptions", json={"seed_global_cr_id": "s0009_C9901"}).status_code == 400


def test_dod_5_methodology_cutover_shield_and_archive_slot(hr_env):
    """Verify 1-click slot archive (`POST /api/horse-race/archive`), `methodology_cutover_json` WP sync shield, and blueprint learning fields."""
    from contextlib import closing
    import sqlite3
    from app.config.dynamic_registry import DynamicRegistry
    from app.ingestors.store_sync import ingest_store_bridge_payload

    app, tmp_path = hr_env
    lj = _login(app, "LJ", "buyer123")

    with closing(sqlite3.connect(tmp_path / "data" / "test_hr.sqlite")) as con:
        con.row_factory = sqlite3.Row
        reg = DynamicRegistry(con)
        ingest_store_bridge_payload(
            reg,
            "s0006",
            {
                "from": "2026-11-17",
                "to": "2026-11-23",
                "creatives_catalog": {"C8801": {"note": "旧打法残留", "created_at": "2026-11-19T10:00:00Z"}},
                "range_board": {
                    "rows": {"C8801": {"visitors": 3, "valid_visitors": 3, "orders": 0}},
                    "untagged_visitors": {"count": 1, "total_fb_visitors": 2, "share_pct": 50.0},
                },
                "unregistered_ads": [
                    {"ad_id": "120252999702890076", "ad_name": "old_unreg", "clicks": 0, "visitors": 0, "first_seen_ms": 1794584485353}
                ],
            },
        )

    wb_before = lj.get("/api/workbench").json()
    assert any(c["global_cr_id"] == "s0006_C8801" for c in wb_before["horse_race"]["tab1_personal_horse_race"])
    assert wb_before["bridge_alerts"]["has_any_alert"] is True
    for bp in wb_before["budget_plans"]:
        assert bp["learning_top_adset_events_7d"] is not None
        assert bp["learning_exit_target"] == 50

    # Buyer archives the dead-account pre-CSV creative via `POST /api/horse-race/archive`
    arch_res = lj.post("/api/horse-race/archive", json={"global_cr_id": "s0006_C8801"})
    assert arch_res.status_code == 200, arch_res.text
    assert arch_res.json()["lifecycle_state"] == "LEGACY_ARCHIVED"

    # Stamp pre-cutover shield for unregistered ads + untagged offset, then re-run WP bridge sync
    with closing(sqlite3.connect(tmp_path / "data" / "test_hr.sqlite")) as con:
        con.row_factory = sqlite3.Row
        reg = DynamicRegistry(con)
        cut_cfg = reg.get_hyperparam("methodology_cutover_json", {})
        cut_cfg["cutover_at_gmt"] = "2026-11-22T22:45:00Z"
        cut_cfg["cutover_epoch_ms"] = 1795387500000
        cut_cfg["cutover_date_shanghai"] = "2026-11-23"
        cut_cfg["ignored_ad_ids"] = ["120252999702890076"]
        cut_cfg["untagged_offset_by_site"] = {"s0006": {"untagged": 1, "total_fb": 2}}
        reg.set_hyperparam("methodology_cutover_json", cut_cfg)

        # Re-syncing the exact same WP 7-day rolling payload MUST NOT revive `s0006_C8801` or old alerts
        res_sync = ingest_store_bridge_payload(
            reg,
            "s0006",
            {
                "from": "2026-11-17",
                "to": "2026-11-23",
                "creatives_catalog": {"C8801": {"note": "旧打法残留", "created_at": "2026-11-19T10:00:00Z"}},
                "range_board": {
                    "rows": {"C8801": {"visitors": 3, "valid_visitors": 3, "orders": 0}},
                    "untagged_visitors": {"count": 1, "total_fb_visitors": 2, "share_pct": 50.0},
                },
                "unregistered_ads": [
                    {"ad_id": "120252999702890076", "ad_name": "old_unreg", "clicks": 0, "visitors": 0, "first_seen_ms": 1794584485353}
                ],
            },
        )
        assert res_sync["bridge_alerts"]["unreg_ads_count"] == 0
        assert res_sync["bridge_alerts"]["untagged_alert"] is False

    wb_after = lj.get("/api/workbench").json()
    assert not any(c["global_cr_id"] == "s0006_C8801" for c in wb_after["horse_race"]["tab1_personal_horse_race"])
    assert wb_after["bridge_alerts"]["has_any_alert"] is False


def test_dod_6_ai_chief_strategist_battle_planner_and_hard_cage(hr_env):
    """Verify AI Chief Strategist clean Chinese brief, 4-step 2026.11 Meta SOP, RBAC, and hard budget cap cage."""
    from contextlib import closing
    import sqlite3
    from app.ai.battle_planner import _build_clean_chinese_site_brief, _enforce_hard_budget_cage
    from app.config.dynamic_registry import DynamicRegistry
    from app.engines.horse_race_engine import build_site_1600_battle_blueprints

    app, tmp_path = hr_env
    lj = _login(app, "LJ", "buyer123")

    # Cross-site RBAC: LJ (`s0006`) cannot trigger AI battle plan for `s0009`
    assert lj.post("/api/battle-plan/generate", json={"site_id": "s0009"}).status_code == 403

    # Own site (`s0006`) succeeds and returns 6-column adset_rows + 4-step 2026.11 Meta hidden-trap SOP
    r_gen = lj.post("/api/battle-plan/generate", json={"site_id": "s0006", "force": True})
    assert r_gen.status_code == 200, r_gen.text
    plan = r_gen.json()["plan"]
    assert plan["recommended_total_usd"] <= plan["daily_budget_cap_usd"]
    assert plan["main_cbo_usd"] == 0.0
    assert len(plan["adset_rows"]) >= 3
    assert len(plan["four_step_meta_sop"]) == 4
    sop_blob = " ".join(s["body_cn"] for s in plan["four_step_meta_sop"])
    assert "网站精选" in sop_blob
    assert "00:05" in sop_blob
    assert "5%" in sop_blob

    # Verify clean Chinese brief has zero raw DB identifiers and hard cage clamps wild LLM budgets <= cap
    with closing(sqlite3.connect(tmp_path / "data" / "test_hr.sqlite")) as con:
        con.row_factory = sqlite3.Row
        reg = DynamicRegistry(con)
        site_obj = reg.get_site("s0006")
        det_bp = build_site_1600_battle_blueprints(reg, ["s0006"], _skip_ai_overlay=True)[0]
        brief_md, ctx = _build_clean_chinese_site_brief(reg, site_obj, det_bp, viewer_role="ADMIN")
        assert "L2 分层经验贝叶斯槽位后验矩阵" in brief_md
        assert "美区（US）保本单均线" in brief_md
        assert "波多黎各（PR）保本单均线" in brief_md
        assert "is_operable" not in brief_md
        assert "global_cr_id" not in brief_md
        buyer_brief, _ = _build_clean_chinese_site_brief(reg, site_obj, det_bp, viewer_role="BUYER")
        assert "保本单均线" not in buyer_brief
        assert "POAS" not in buyer_brief

        # Simulate an LLM hallucinating $999 CBO + 3 x $120 adsets on a $180 cap cold-start site
        clamped = _enforce_hard_budget_cage(
            {
                "headline_summary_cn": "测试超额拦截",
                "dual_layer_rationale_cn": "双层归因",
                "main_cbo_usd": 999.0,
                "adset_rows": [
                    {"country_code": "US", "daily_budget_usd": 120.0},
                    {"country_code": "US", "daily_budget_usd": 120.0},
                    {"country_code": "PR", "daily_budget_usd": 90.0},
                ],
            },
            ctx=ctx,
            det_bp=det_bp,
            engine_mode="GEMINI_PRO_CHIEF_STRATEGIST",
            model_used="gemini-4-carbon",
        )
        assert clamped["main_cbo_usd"] == 0.0
        assert clamped["recommended_total_usd"] <= ctx["site_cap"]
        assert clamped["feeder_pr_abo_usd"] <= ctx["sec_cap"]



