"""V4 Round-2 Refinement Regression Suite (`tests/test_v4_round2_refinement_suite.py`).

Covers all 6 Round-2 code modification modules + §2.5 read-only integrity guard:
1. §2.1 Pure in-app manual ad-account management (`manual-save`, `PATCH /status`, strict RBAC, `sync-external` 410).
2. §2.2 Removal of AdLib 9th-dim cross-site AI block & auto-calls in frontend (while backend stays intact).
3. §2.3 Favorites `预备学习` 1:1 dark hover popover tooltip markup & CSS overflow safety.
4. §2.4 Multi-timezone live clock (`/api/clock` `market_zones` BJT/PT/MT/CT/ET/PR + constant `UTC-8` cutoff).
5. §2.5 Read-only guard: `"同行百天长寿西林瓶广告"` fallback in `creative_analyzer.py` remains untouched.
6. §2.6 Permanent removal of in-app AI image generation (Nano Banana): 410 Gone + retired router + zero UI buttons.
7. §2.7 Dual Ad-Copy Prohibitions: zero site domains/URLs and zero installment/BNPL terms across all generators,
   deterministic sanitizer, and compliance scanner.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.ai.compliance_scanner import (
    INSTALLMENT_BNPL_RE,
    URL_OR_DOMAIN_RE,
    collect_all_site_domains,
    sanitize_ad_copy_prohibitions,
    scan_deterministic_compliance_and_duplicates,
)
from app.ai.creative_analyzer import _build_default_20dim_and_strategy_pack, _three_copy_prescriptions
from app.ai.horse_race_reuse_advisor import diagnose_horse_race_reuse_plan
from app.ai.llm_router import LLMRouter
from app.config.dynamic_registry import DynamicRegistry
from app.db.schema import connect_db
from app.engines.bayes_creative_recommender import generate_creative_prescriptions
from app.main import create_app
from app.utils.tz_clock import get_dual_clock_status, today_pt_str

ROOT = Path(__file__).resolve().parents[1]


def _make_png(seed: int = 11) -> bytes:
    img = Image.new("RGB", (320, 320), (14, 24 + (seed * 7) % 40, 44))
    draw = ImageDraw.Draw(img)
    draw.rectangle([50, 50, 270, 270], fill=(235, 240, 248))
    draw.text((70, 120), f"10-Vial Kit #{seed}", fill=(15, 23, 42))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def r2_app(tmp_path: Path, monkeypatch):
    import gc

    db_path = tmp_path / "data" / "ad_brain_r2.sqlite"
    monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ADBRAIN_DB_PATH", str(db_path))
    monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
    monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
    monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
    monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
    monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
    monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("LLM_API_KEY", "")
    app = create_app(tmp_path)
    with TestClient(app) as _:
        yield app, db_path
    gc.collect()


def _login(app, username: str, password: str) -> TestClient:
    cli = TestClient(app)
    r = cli.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return cli


# -----------------------------------------------------------------------------
# §2.1 Pure Manual Ad Account Management + Strict Site RBAC
# -----------------------------------------------------------------------------
def test_r2_manual_ad_accounts_crud_rbac_and_sync_retired(r2_app):
    app, db_path = r2_app
    gh = _login(app, "GH", "buyer123")
    mg = _login(app, "MG", "buyer123")
    today_pt = today_pt_str()

    # 1. External sync retired -> 410 Gone
    assert gh.post("/api/ad-accounts/sync-external", json={}).status_code == 410

    # 2. BUYER (GH -> s0008) manually adds own ad account
    add_r = gh.post(
        "/api/ad-accounts/manual-save",
        json={
            "site_id": "s0008",
            "ad_account_id": "act_8800112233",
            "account_name": "GH 美区主力户 01",
            "bm_note": "三不限 BM-01",
            "market_note": "US / PR",
            "account_status": "ACTIVE",
            "account_timezone": "UTC-8",
        },
    )
    assert add_r.status_code == 200, add_r.text
    add_j = add_r.json()
    assert add_j["ok"] is True
    assert add_j["ad_account_id"] == "act_8800112233"
    assert add_j["account_name"] == "GH 美区主力户 01"
    assert add_j["bm_note"] == "三不限 BM-01"
    assert add_j["market_note"] == "US / PR"

    # 2b. Streamlined 3-field create (site_id + account_name + bm_note only, no ad_account_id) auto-generates ID
    simple_r = gh.post(
        "/api/ad-accounts/manual-save",
        json={"site_id": "s0008", "account_name": "GH 极简主力户", "bm_note": "日常测图专用"},
    )
    assert simple_r.status_code == 200, simple_r.text
    simple_j = simple_r.json()
    assert simple_j["ad_account_id"].startswith("ACC_s0008_")
    assert simple_j["account_name"] == "GH 极简主力户"
    assert simple_j["bm_note"] == "日常测图专用"
    assert simple_j["account_status"] == "ACTIVE"

    # 3. Cross-site manual-save by GH onto MG's site (s0010) -> 403 Forbidden
    assert (
        gh.post(
            "/api/ad-accounts/manual-save",
            json={"site_id": "s0010", "ad_account_id": "act_hack_999", "account_status": "ACTIVE"},
        ).status_code
        == 403
    )

    # 4. Cross-site hijack: MG tries to overwrite GH's existing account ID under s0010 -> 403 Forbidden
    assert (
        mg.post(
            "/api/ad-accounts/manual-save",
            json={"site_id": "s0010", "ad_account_id": "act_8800112233", "account_status": "ACTIVE"},
        ).status_code
        == 403
    )

    # 5. PATCH /api/ad-accounts/{id}/status supports STANDBY / DISABLED / ACTIVE + blocks cross-site PATCH
    assert (
        mg.patch("/api/ad-accounts/act_8800112233/status", json={"account_status": "BANNED"}).status_code == 403
    )
    p_standby = gh.patch("/api/ad-accounts/act_8800112233/status", json={"account_status": "STANDBY"})
    assert p_standby.status_code == 200 and p_standby.json()["account_status"] == "PAUSED_OPERABLE"

    p_dis = gh.patch("/api/ad-accounts/act_8800112233/status", json={"account_status": "RETIRED"})
    assert p_dis.status_code == 200 and p_dis.json()["account_status"] == "RETIRED"
    # Retired account excluded from default operable list, included when include_non_operable=1
    av_op = {a["ad_account_id"] for a in gh.get("/api/ad-accounts/available").json()["accounts"]}
    av_all = {a["ad_account_id"] for a in gh.get("/api/ad-accounts/available?include_non_operable=1").json()["accounts"]}
    assert "act_8800112233" not in av_op
    assert "act_8800112233" in av_all

    # Re-activate and upload CSV cleanly bound to manual account
    assert gh.patch("/api/ad-accounts/act_8800112233/status", json={"account_status": "ACTIVE"}).status_code == 200
    csv_bytes = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Delivery,Country,Amount spent (USD),Impressions,Link clicks,Landing page views\n"
        f"{today_pt},{today_pt},GH_Manual_Camp,ad_manual_1,GH_Manual_Ad,ACTIVE,US,28.50,800,22,18\n"
    ).encode("utf-8")
    up_r = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": "act_8800112233", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("manual.csv", csv_bytes, "text/csv")},
    )
    assert up_r.status_code == 200, up_r.text
    con = connect_db(db_path)
    try:
        row = con.execute("SELECT ad_account_id FROM ad_insights_snapshots WHERE ad_id = 'ad_manual_1'").fetchone()
        assert row and row["ad_account_id"] == "act_8800112233"
    finally:
        con.close()


# -----------------------------------------------------------------------------
# §2.4 Multi-Timezone Live Clock + Constant UTC-8 Cutoff Integrity
# -----------------------------------------------------------------------------
def test_r2_multi_timezone_clock_and_constant_utc8(r2_app):
    app, _ = r2_app
    gh = _login(app, "GH", "buyer123")
    r = gh.get("/api/clock")
    assert r.status_code == 200
    c = r.json()
    # Financial settlement clock MUST remain locked to constant UTC-8
    assert c["canonical_timezone"] == "UTC-8"
    assert c["pt_utc_offset_hours"] == -8
    assert c["is_dst"] is False
    assert c["cutoff_bjt_time"] == "16:00"
    assert isinstance(c["utc_epoch_ms"], int) and c["utc_epoch_ms"] > 1_700_000_000_000

    # Display matrix covers BJT + 4 US mainland zones + Puerto Rico (AST UTC-4 constant)
    zones = {z["code"]: z for z in c.get("market_zones") or []}
    assert set(zones.keys()) >= {"BJT", "PT", "MT", "CT", "ET", "PR"}
    assert zones["BJT"]["utc_offset_hours"] == 8
    assert zones["PR"]["utc_offset_hours"] == -4
    assert zones["PR"]["is_dst"] is False
    assert zones["PR"]["dst_label_cn"] == "全年恒定"
    for z in zones.values():
        assert re.match(r"^\d{2}:\d{2}$", z["hhmm"])
        assert re.match(r"^\d{2}:\d{2}:\d{2}$", z["time"])
        assert z["buyer_phase_cn"]

    # Also verify get_dual_clock_status directly
    c2 = get_dual_clock_status()
    assert len(c2["market_zones"]) == 6


# -----------------------------------------------------------------------------
# §2.6 Permanent Removal of In-App AI Image Generation (Nano Banana)
# -----------------------------------------------------------------------------
def test_r2_nano_banana_permanently_retired(r2_app):
    app, db_path = r2_app
    gh = _login(app, "GH", "buyer123")
    r = gh.post("/api/creative-lab/generate-image", json={"site_id": "s0008", "edit_prompt": "test"})
    assert r.status_code == 410

    con = connect_db(db_path)
    try:
        router = LLMRouter(con)
        res = router.generate_image_nano_banana(prompt="test")
        assert res["ok"] is False
        assert res.get("retired") is True
    finally:
        con.close()


# -----------------------------------------------------------------------------
# §2.7 Dual Ad-Copy Prohibitions (Zero Domains/URLs + Zero Installment/BNPL)
# -----------------------------------------------------------------------------
def _assert_clean_copy_text(text: str, extra_domains: list[str], label: str) -> None:
    assert not URL_OR_DOMAIN_RE.search(text), f"[{label}] leaked URL/domain: {text!r}"
    assert not INSTALLMENT_BNPL_RE.search(text), f"[{label}] leaked installment/BNPL term: {text!r}"
    low = text.lower()
    for dom in extra_domains:
        assert dom.lower() not in low, f"[{label}] leaked site domain {dom!r}: {text!r}"


def test_r2_dual_ad_copy_prohibitions_end_to_end(r2_app):
    app, db_path = r2_app
    con = connect_db(db_path)
    try:
        reg = DynamicRegistry(con)
        all_domains = collect_all_site_domains(con)
        assert len(all_domains) >= 1

        # 1. Compliance scanner MUST hard-block site domain / URL AND installment / BNPL terms
        dirty_domain_scan = scan_deterministic_compliance_and_duplicates(
            reg,
            site_id="s0008",
            combined_text="Order 10-vial kits directly at dalhoben.com or https://lumornea.com today! Visit www.peptidefactory.shop",
        )
        codes_d = {v["code"] for v in dirty_domain_scan["hard_violations"]}
        assert "BANNED_DOMAIN_OR_URL_IN_COPY" in codes_d

        for bnpl_sample in [
            "Split into 4 interest-free payments with Klarna today!",
            "Pay in 4 with Afterpay or Affirm at checkout.",
            "Disponible en 4 pagos sin intereses con Sezzle.",
            "支持分期付款与先买后付，免息分期无压力。",
            "Use Zip Pay or PayPal Pay Later or Clearpay BNPL installment plan.",
        ]:
            scan_b = scan_deterministic_compliance_and_duplicates(
                reg,
                site_id="s0008",
                combined_text=bnpl_sample,
            )
            codes_b = {v["code"] for v in scan_b["hard_violations"]}
            assert "BANNED_FAKE_PAYMENT_CLAIM" in codes_b, f"Missed BNPL sample: {bnpl_sample}"

        # 2. Deterministic sanitizer strips domains/URLs AND installment/BNPL cleanly
        raw_dirty = (
            "Order direct at dalhoben.com or https://www.lumornea.com/shop! "
            "Pay in 4 interest-free installments with Klarna, Afterpay, Affirm, Sezzle, Zip Pay, PayPal Pay Later. "
            "支持分期付款 / 先买后付。Direct card & Apple Pay checkout."
        )
        cleaned = sanitize_ad_copy_prohibitions(raw_dirty, all_domains, is_spanish=False)
        _assert_clean_copy_text(cleaned, all_domains, "sanitizer_en")

        cleaned_es = sanitize_ad_copy_prohibitions(
            "Compra en dalhoben.com con 4 pagos de Klarna.",
            all_domains,
            is_spanish=True,
        )
        _assert_clean_copy_text(cleaned_es, all_domains, "sanitizer_es")

        # 3. Verify ALL real ad-copy generation pipelines across Creative Lab, Pre-Launch Gate,
        #    Bayes Recommender, and Horse-Race Reuse Advisor emit ZERO domains & ZERO BNPL
        for lang_tag in ("英文", "西语"):
            presc = _three_copy_prescriptions(
                brand="VialCove",
                domain="dalhoben.com",
                skus=["RT40", "TR30"],
                lang_tag=lang_tag,
                intensity="AGGRESSIVE",
            )
            for idx, p in enumerate(presc):
                for k in ("primary_text", "headline_text", "description_text"):
                    _assert_clean_copy_text(str(p.get(k) or ""), all_domains, f"creative_analyzer_{lang_tag}_{idx}_{k}")

        pack = _build_default_20dim_and_strategy_pack(
            brand="VialCove",
            domain="dalhoben.com",
            top_sku_codes=["RT40", "TR30"],
            has_coa=True,
            has_direct_buy=True,
            combined_text="10-vial kits >=99% HPLC COA",
            peer_benchmarks=[],
        )
        for k in ("primary_text", "headline_text", "description_text"):
            _assert_clean_copy_text(str(pack.get("optimized_copy_en", {}).get(k) or ""), all_domains, f"default_pack_{k}")

        # Bayes Creative Recommender (US + PR)
        for cc in ("US", "PR"):
            bx = generate_creative_prescriptions(
                app.state.settings,
                con,
                site_id="s0008",
                country_code=cc,
                batch_size=2,
                allow_llm=False,
                rng_seed=42,
            )
            for idx, rx in enumerate(bx.get("prescriptions") or []):
                cp = rx.get("copy_pack") or {}
                for k in ("primary_text", "headline_text", "description_text"):
                    _assert_clean_copy_text(str(cp.get(k) or ""), all_domains, f"bayes_{cc}_{idx}_{k}")

        # Pre-Launch Gate (`/api/creatives/precheck`) + Creative Lab (`/api/creative-lab/analyze`)
        gh = _login(app, "GH", "buyer123")
        pre_r = gh.post(
            "/api/creatives/precheck",
            data={
                "site_id": "s0008",
                "target_country": "US",
                "media_type": "IMAGE",
                "hook_type": "COA检验报告",
                "core_angle": "纯度质量",
                "landing_path": "/bestselling/",
                "primary_text": "10-vial lyophilized kits with >=99% HPLC COA.",
                "headline_text": "Factory Direct 10-Vial Kits",
                "description_text": "5-8 Day US Tracked",
            },
            files={"file": ("pre_r2.png", _make_png(17), "image/png")},
        )
        assert pre_r.status_code == 200, pre_r.text
        pre_j = pre_r.json()
        for idx, s_item in enumerate(pre_j.get("copy_suggestions") or []):
            for k in ("primary_text", "headline_text", "description_text"):
                _assert_clean_copy_text(str(s_item.get(k) or ""), all_domains, f"precheck_sug_{idx}_{k}")

        lab_r = gh.post(
            "/api/creative-lab/analyze",
            data={"site_id": "s0008", "target_country": "US", "scene_mode": "PRE_LAUNCH_DRAFT"},
            files={"file": ("lab_r2.png", _make_png(19), "image/png")},
        )
        assert lab_r.status_code == 200, lab_r.text
        lab_res = lab_r.json().get("result") or {}
        for idx, p in enumerate(lab_res.get("copy_prescriptions") or []):
            for k in ("primary_text", "headline_text", "description_text"):
                _assert_clean_copy_text(str(p.get(k) or ""), all_domains, f"lab_api_{idx}_{k}")

        # Horse-Race Reuse Advisor (`diagnose_horse_race_reuse_plan`)
        con.execute(
            """
            INSERT OR REPLACE INTO creatives_vault (
                global_cr_id, site_id, media_type, target_country, file_path, file_md5,
                primary_text, headline_text, description_text, hook_tag, format_tag,
                selling_point_tag, lang_tag, landing_type, landing_value, lifecycle_state,
                cohort_mode, created_at
            ) VALUES (
                'CR_R2_SEED', 's0008', 'STATIC_IMAGE', 'US', 'seed_r2.png', 'deadbeef00001111',
                '10-vial kits >=99% HPLC COA', 'Factory Direct Kits', '5-8 Day US Tracked',
                'COA检验报告', '单图', '纯度质量', '英文', 'collection', '/bestselling/',
                'ACTIVE', 'verified_bound', datetime('now')
            )
            """
        )
        con.commit()
        hr_plan = diagnose_horse_race_reuse_plan(
            app.state.settings,
            con,
            "CR_R2_SEED",
            viewer_role="ADMIN",
            allow_llm=False,
        )
        pr_pack = hr_plan.get("pr_localization_pack") or {}
        for k in ("primary_text", "headline_text", "description_text"):
            _assert_clean_copy_text(str(pr_pack.get(k) or ""), all_domains, f"hr_pr_{k}")
        deriv_cp = (hr_plan.get("derivative_test_pack") or {}).get("ad_copy_pack") or {}
        for k in ("primary_text", "headline_text", "description_text"):
            _assert_clean_copy_text(str(deriv_cp.get(k) or ""), all_domains, f"hr_deriv_{k}")
        for idx, c_item in enumerate(hr_plan.get("cross_site_prescriptions") or []):
            for k in ("primary_text", "headline_text", "description_text"):
                _assert_clean_copy_text(str(c_item.get(k) or ""), all_domains, f"hr_cross_{idx}_{k}")
    finally:
        con.close()


# -----------------------------------------------------------------------------
# §2.2 / §2.3 / §2.5 / §2.6 Static Frontend & Read-Only Integrity Guards
# -----------------------------------------------------------------------------
def test_r2_static_frontend_and_fig6_readonly_guards():
    app_js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    idx_html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "app" / "static" / "styles.css").read_text(encoding="utf-8")
    analyzer_py = (ROOT / "app" / "ai" / "creative_analyzer.py").read_text(encoding="utf-8")

    # §2.1 Manual accounts UI present, external sync UI removed
    assert "/api/ad-accounts/manual-save" in app_js
    assert "btn-manual-add-account" in app_js
    assert "btn-manage-ad-accounts" in app_js
    assert "/api/ad-accounts/sync-external" not in app_js
    assert "ACCOUNT_HUB_BASE_URL" not in app_js

    # §2.2 9th-dim cross-site block & auto-calls removed from frontend
    assert "/cross-site-analysis" not in app_js
    assert "sec-pen-cross" not in app_js
    assert "hydrateCrossSite9thDim" not in app_js

    # §2.3 Favorites `预备学习` hover popover tooltip & overflow: visible
    assert "什么是「预备学习」？" in app_js
    assert "每日北京时间 09:00 自动触发" in app_js
    assert ".adlib-card[data-fav-card-id]" in css and "overflow: visible" in css

    # §2.4 Multi-timezone clock HTML/CSS/JS
    assert 'id="clock-zones-inline"' in idx_html
    assert 'id="clock-tz-pop"' in idx_html
    assert "America/Puerto_Rico" in app_js
    assert "America/New_York" in app_js
    assert re.search(r"app\.js\?v=(429|4[3-9]\d|[5-9]\d\d)", idx_html)

    # §2.5 STRICT READ-ONLY GUARD: Fig 6 fallback string in creative_analyzer.py MUST NOT be altered
    assert 'else "同行百天长寿西林瓶广告"' in analyzer_py
    assert "都在画面角落放了纯度验证" in analyzer_py

    # §2.6 Nano Banana completely removed from frontend
    assert "/api/creative-lab/generate-image" not in app_js
    assert "btn-lab-nano-banana" not in app_js
    assert "GEMINI_IMAGE_MODEL" not in app_js
    assert "Nano Banana" not in app_js


def test_r2_universal_meta_csv_adset_campaign_and_tchinese_exports(r2_app):
    """Verify strict mandatory field blocking + seamless EN/CN/TC header equivalence + same-day dedup."""
    app, db_path = r2_app
    gh = _login(app, "GH", "buyer123")
    today_pt = today_pt_str()

    # Create a streamlined 3-field account
    acc = gh.post(
        "/api/ad-accounts/manual-save",
        json={"site_id": "s0008", "account_name": "在投1", "bm_note": "通用表头测试"},
    ).json()
    acc_id = acc["ad_account_id"]

    # 1. Incomplete default Ad-Set-only export (missing Impressions & Link/Outbound clicks) -> MUST be hard-blocked (400)!
    incomplete_csv = (
        "Reporting starts,Reporting ends,Ad set name,Ad set delivery,Attribution setting,Results,Result indicator,Reach,Frequency,Cost per results,Amount spent (USD)\n"
        f"{today_pt},{today_pt},MG_US_ABO_C0004_1125,active,7-day click or 1-day view,1,actions:offsite_conversion.fb_pixel_purchase,400,1.25,12.50,12.50\n"
    ).encode("utf-8")
    r_blk = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": acc_id, "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("ZHT11231706-Ad-sets-incomplete.csv", incomplete_csv, "text/csv")},
    )
    assert r_blk.status_code == 400
    assert "展示次数" in r_blk.text and "点击量" in r_blk.text

    # 1b. Same incomplete Ad-Set CSV with opt-in `allow_incomplete_columns=1` -> 200 OK,
    #     and when later replaced by a real Ad-level export for the same date & Ad set name -> auto-supersedes with ZERO doubling!
    r_bypass = gh.post(
        "/api/csv/upload",
        data={
            "site_id": "s0008",
            "ad_account_id": acc_id,
            "snapshot_kind": "DAILY_CANONICAL",
            "allow_incomplete_columns": "1",
        },
        files={"file": ("ZHT11231706-Ad-sets-incomplete.csv", incomplete_csv, "text/csv")},
    )
    assert r_bypass.status_code == 200, r_bypass.text
    assert r_bypass.json()["inserted_rows"] == 1

    # Upgrade same date & same Ad set to a full Ad-level export with real Ad ID -> supersedes Ad-Set placeholder!
    ad_upgrade_csv = (
        "Reporting starts,Reporting ends,Campaign name,Ad set name,Ad ID,Ad name,Delivery,Amount spent (USD),Impressions,Outbound clicks,Landing page views,Purchases\n"
        f"{today_pt},{today_pt},MG_US_Camp,MG_US_ABO_C0004_1125,1202199887766,MG_Ad_C0004,active,26.00,1100,28,22,2\n"
    ).encode("utf-8")
    r_upg = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": acc_id, "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("ads_upgrade.csv", ad_upgrade_csv, "text/csv")},
    )
    assert r_upg.status_code == 200, r_upg.text
    con_u = connect_db(db_path)
    try:
        u_rows = con_u.execute(
            "SELECT ad_id, spend_usd FROM v_ad_canonical_latest WHERE ad_account_id = ? AND adset_name = 'MG_US_ABO_C0004_1125'",
            (acc_id,),
        ).fetchall()
        assert len(u_rows) == 1
        assert u_rows[0]["ad_id"] == "1202199887766"
        assert float(u_rows[0]["spend_usd"]) == pytest.approx(26.0)
    finally:
        con_u.close()

    # 2. Missing Amount spent -> MUST be hard-blocked (400)!
    no_spend_csv = (
        "Reporting starts,Reporting ends,Ad name,Impressions,Link clicks,Landing page views\n"
        f"{today_pt},{today_pt},MG_US_ABO_C0004_1125,800,20,16\n"
    ).encode("utf-8")
    r_nosp = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": acc_id, "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("no_spend.csv", no_spend_csv, "text/csv")},
    )
    assert r_nosp.status_code == 400 and "已花费金额" in r_nosp.text

    # 3. Complete English Ad-Set export -> 200 OK + re-upload same day overwrites cleanly without doubling spend!
    adset_csv_v1 = (
        "Reporting starts,Reporting ends,Ad set name,Ad set delivery,Amount spent (USD),Impressions,Outbound clicks,Landing page views,Results,Result indicator\n"
        f"{today_pt},{today_pt},MG_US_ABO_C0005_1125,active,12.50,500,15,12,1,actions:offsite_conversion.fb_pixel_purchase\n"
        f"{today_pt},{today_pt},Total,,12.50,500,15,12,1,\n"
    ).encode("utf-8")
    r1 = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": acc_id, "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("ZHT11231706-Ad-sets-v1.csv", adset_csv_v1, "text/csv")},
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["inserted_rows"] == 1
    assert any("Ad name" in x for x in r1.json().get("missing_recommended_columns") or [])

    adset_csv_v2 = (
        "Reporting starts,Reporting ends,Ad set name,Ad set delivery,Amount spent (USD),Impressions,Outbound clicks,Landing page views,Results,Result indicator\n"
        f"{today_pt},{today_pt},MG_US_ABO_C0005_1125,active,28.00,1200,32,26,2,actions:offsite_conversion.fb_pixel_purchase\n"
    ).encode("utf-8")
    r2 = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": acc_id, "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("ZHT11231706-Ad-sets-full.csv", adset_csv_v2, "text/csv")},
    )
    assert r2.status_code == 200, r2.text

    con = connect_db(db_path)
    try:
        rows = con.execute(
            "SELECT spend_usd, impressions, fb_purchases, ad_name FROM v_ad_canonical_latest WHERE ad_account_id = ? AND adset_name = 'MG_US_ABO_C0005_1125'",
            (acc_id,),
        ).fetchall()
        assert len(rows) == 1
        assert float(rows[0]["spend_usd"]) == pytest.approx(28.0)
        assert int(rows[0]["impressions"]) == 1200
        assert int(rows[0]["fb_purchases"]) == 2
        assert rows[0]["ad_name"] == "MG_US_ABO_C0005_1125"
    finally:
        con.close()

    # 4. Complete Traditional Chinese CSV + English date format (`"Nov 25, 2026"`) -> 200 OK (language-agnostic!)
    tc_csv = (
        "報告開始日期,報告結束日期,廣告名稱,廣告投遞狀態,已花費金額 (USD),曝光次數,連結點擊次數,著陸頁瀏覽次數,成果,成果指標\n"
        '"Nov 25, 2026","Nov 25, 2026",TC_PR_ABO_C0009,active,19.00,360,12,9,2,actions:offsite_conversion.fb_pixel_purchase\n'
    ).encode("utf-8-sig")
    r3 = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "ad_account_id": acc_id, "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("tc_ads.csv", tc_csv, "text/csv")},
    )
    assert r3.status_code == 200, r3.text
    assert r3.json()["inserted_rows"] == 1
    con2 = connect_db(db_path)
    try:
        r_tc = con2.execute("SELECT settlement_date_pt, country_code, spend_usd, impressions FROM v_ad_canonical_latest WHERE ad_name = 'TC_PR_ABO_C0009'").fetchone()
        assert r_tc and r_tc["settlement_date_pt"] == "2026-11-25"
        assert r_tc["country_code"] == "PR"
        assert float(r_tc["spend_usd"]) == pytest.approx(19.0)
        assert int(r_tc["impressions"]) == 360
    finally:
        con2.close()


def test_r2_active_zero_spend_abo_slots_and_budget_single_source_of_truth(r2_app):
    """Verify 0-spend ACTIVE ABO ad sets occupy protection slots & top-level `bp` ALWAYS matches `ai_battle_plan`."""
    app, _ = r2_app
    admin = _login(app, "admin", "peptides888")
    mg = _login(app, "MG", "buyer123")
    today_pt = today_pt_str()

    # Override MG site (s0010) daily cap to $110
    assert admin.patch("/api/admin/sites/s0010/budget-cap", json={"admin_override_budget_cap_usd": 110.0}).status_code == 200
    acc = mg.post("/api/ad-accounts/manual-save", json={"site_id": "s0010", "account_name": "在投1"}).json()
    acc_id = acc["ad_account_id"]

    # Upload 3 active ABO ad sets ($40 + $40 + $30 = $110), two with $0 spend so far and one with $8.77
    csv_live = (
        "Reporting starts,Reporting ends,Ad set name,Ad set delivery,Ad set budget,Ad set budget type,Amount spent (USD),Impressions,Outbound clicks,Landing page views,Purchases\n"
        f"{today_pt},{today_pt},MG_US_ABO_C0004_SingleMedia_1125,active,40,Daily,0,0,0,0,0\n"
        f"{today_pt},{today_pt},MG_US_ABO_C0005_SingleMedia_1125,active,40,Daily,0,0,0,0,0\n"
        f"{today_pt},{today_pt},MG_PR_ABO_C0006_SingleMedia_1125,active,30,Daily,8.77,729,4,1,0\n"
    ).encode("utf-8")
    up = mg.post(
        "/api/csv/upload",
        data={"site_id": "s0010", "ad_account_id": acc_id, "snapshot_kind": "DAILY_CANONICAL", "allow_incomplete_columns": "1"},
        files={"file": ("mg_live.csv", csv_live, "text/csv")},
    )
    assert up.status_code == 200, up.text

    wb = mg.get("/api/workbench").json()
    bp = next(b for b in wb["battle_blueprints_1600"] if b["site_id"] == "s0010")
    ap = bp["ai_battle_plan"]
    # All 3 ACTIVE ABO ad sets ($40 + $40 + $30 = $110) must be counted in protected_abo_running_usd -> 0 new ad sets!
    assert bp["occupied_abo_slots"] == 3
    assert bp["freed_abo_slots"] == 0
    assert bp["protected_abo_running_usd"] == 110.0
    assert bp["new_abo_adsets_to_create"] == 0
    assert len(ap["adset_rows"]) == 0
    # Single Source of Truth: top-level `bp` MUST equal `ai_battle_plan` to the cent!
    assert bp["recommended_total_usd"] == ap["recommended_total_usd"] == 110.0
    assert bp["new_abo_total_usd"] == ap["new_us_abo_total_usd"] == 0.0

    # Verify post-upload joint diagnosis & AI verdict persist cleanly across reloads (GET /api/workbench) + site RBAC!
    verdict_r = mg.post(
        "/api/csv/upload-ai-diagnosis",
        json={"site_id": "s0010", "batch_id": up.json().get("batch_id"), "settlement_dates_pt": [today_pt]},
    )
    assert verdict_r.status_code == 200, verdict_r.text
    wb_after = mg.get("/api/workbench").json()
    p_map = wb_after.get("persisted_upload_diagnoses") or {}
    assert "s0010" in p_map
    assert p_map["s0010"]["upload_joint_diagnosis"]["site_id"] == "s0010"
    assert p_map["s0010"]["ai_verdict"]["verdict_md"]
    # Strict RBAC: GH must NOT see MG's persisted diagnosis
    gh = _login(app, "GH", "buyer123")
    assert "s0010" not in (gh.get("/api/workbench").json().get("persisted_upload_diagnoses") or {})

    # Verify 30-second live Store Bridge sync telemetry on /api/clock & AB logo ring markup
    clk = mg.get("/api/clock").json()
    ss = clk.get("store_sync_status") or {}
    assert ss.get("interval_sec") == 30
    assert isinstance(ss.get("next_sync_epoch_ms"), int)
    idx_html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    assert 'id="logo-sync-ring"' in idx_html and 'id="logo-sync-progress"' in idx_html

    # Never fabricate fake "Average" rankings when an Ad-Set CSV (>=500 impressions) omits ranking columns
    pb = mg.get("/api/cockpit/period-board?period_type=daily").json()
    m14 = {m["key"]: m for m in (pb.get("metrics_14d") or [])}
    assert m14["quality_ranking"]["display_value"] == "—"
    assert m14["conversion_rate_ranking"]["display_value"] == "—"
    assert "仅 Ads 广告层提供" in m14["quality_ranking"]["sub_note"]


def test_r2_review_session_persists_immediately_and_survives_client_disconnect(r2_app, monkeypatch):
    """Verify Review Hub sessions are written to SQLite IMMEDIATELY when sent, keep running in a
    detached server-side task even if the client disconnects (`gen.aclose()` = Ctrl+F5 / tab switch),
    support SSE re-attach via `attach_review_session_stream` & `GET /api/review/sessions/{sid}/stream`,
    and enforce strict owner RBAC.
    """
    import asyncio
    import json as _json
    from app.ai.review_hub import (
        REVIEW_RUN_MANAGER,
        attach_review_session_stream,
        get_review_session,
        list_review_sessions,
        stream_review_turn,
    )

    app, db_path = r2_app
    mg = _login(app, "MG", "buyer123")
    gh = _login(app, "GH", "buyer123")
    mg_user = mg.get("/api/auth/me").json()["user"]

    # Simulate a slow real LLM stream (3 chunks over ~0.36s)
    monkeypatch.setattr(
        LLMRouter,
        "public_status",
        lambda self: {"active": True, "model": "mock-pro", "pro_model": "mock-pro", "fast_model": "mock-fast"},
    )

    async def _slow_stream(self, prompt, *, system_prompt="", history=None, mode="deep"):
        for chunk in [
            "第一段：芒果站前端诊断结论。",
            "第二段：建议先观察满 48 小时再决定止损。",
            "第三段：下一轮素材换西语强钩子首帧。",
        ]:
            await asyncio.sleep(0.12)
            yield chunk

    monkeypatch.setattr(LLMRouter, "astream_text", _slow_stream)

    async def _run_true_disconnect_scenario() -> str:
        # 1. Start stream_review_turn and SIMULATE Ctrl+F5 DISCONNECT (`aclose()`) immediately after `session_created`!
        gen = stream_review_turn(
            app.state.settings,
            user_ctx=mg_user,
            question="请诊断芒果站今天点击率低的原因",
            days=7,
            mode="deep",
        )
        first_raw = await anext(gen)
        assert first_raw.startswith("data: ")
        first_evt = _json.loads(first_raw[6:])
        assert first_evt["type"] == "session_created"
        created_sid = first_evt["session_id"]
        assert created_sid.startswith("REV_")
        assert first_evt["session"]["is_running"] is True
        # Browser hits Ctrl+F5 -> Starlette/Uvicorn closes the SSE generator immediately!
        await gen.aclose()

        # 2. Immediately after disconnect, session MUST ALREADY exist in SQLite & report `is_running=True`!
        con_chk = connect_db(db_path)
        try:
            listed = list_review_sessions(con_chk, mg_user, limit=20)
            found = next((s for s in listed if s["session_id"] == created_sid), None)
            assert found is not None
            assert found["is_running"] is True
            snap_sess = get_review_session(con_chk, created_sid, mg_user)
            assert snap_sess["is_running"] is True
            assert snap_sess["messages"][0]["sender_role"] == "USER"
            assert snap_sess["messages"][1]["msg_status"] == "STREAMING"
        finally:
            con_chk.close()

        # 3. Simulate returning after Ctrl+F5: re-attach via `attach_review_session_stream`!
        saw_snapshot = False
        live_deltas: list[str] = []
        done_sess = None
        async for raw_evt in attach_review_session_stream(
            app.state.settings,
            session_id=created_sid,
            user_ctx=mg_user,
        ):
            if not raw_evt.startswith("data: "):
                continue
            evt = _json.loads(raw_evt[6:])
            if evt["type"] == "snapshot":
                saw_snapshot = True
            elif evt["type"] == "delta":
                live_deltas.append(evt["text"])
            elif evt["type"] == "done":
                done_sess = evt["session"]

        assert saw_snapshot is True
        assert len(live_deltas) >= 1
        assert done_sess is not None
        assert done_sess["session_id"] == created_sid
        assert done_sess["is_running"] is False
        msgs = done_sess["messages"]
        assert len(msgs) == 2
        assert msgs[0]["sender_role"] == "USER"
        assert "点击率低" in msgs[0]["content_md"]
        assert msgs[1]["sender_role"] == "ASSISTANT"
        assert msgs[1]["msg_status"] == "DONE"
        assert "第一段：芒果站前端诊断结论" in msgs[1]["content_md"]
        assert "第三段：下一轮素材换西语强钩子首帧" in msgs[1]["content_md"]
        assert REVIEW_RUN_MANAGER.is_running(created_sid) is False
        return created_sid

    created_sid = asyncio.run(_run_true_disconnect_scenario())

    # 4. Strict HTTP endpoint verification: MG sees completed session via HTTP & `/stream`, GH gets 403!
    assert any(s["session_id"] == created_sid for s in mg.get("/api/review/sessions").json()["sessions"])
    assert gh.get(f"/api/review/sessions/{created_sid}").status_code == 403
    assert gh.get(f"/api/review/sessions/{created_sid}/stream").status_code == 403
    re_done = mg.get(f"/api/review/sessions/{created_sid}/stream")
    assert re_done.status_code == 200
    assert '"type": "done"' in re_done.text

    # Verify Asia/Shanghai (UTC+8) store daily_rows do NOT lose 00:00~15:59 BJT (08:00~23:59 PT) live visitors
    from datetime import datetime, timezone
    from app.utils.tz_clock import expand_store_daily_end_date

    # 2026-11-26 03:47 BJT == 2026-11-25 19:47 UTC == 2026-11-25 11:47 UTC-8 (still 11-25 in PT, already 11-26 in BJT!)
    now_sample = datetime(2026, 11, 25, 19, 47, 0, tzinfo=timezone.utc)
    assert expand_store_daily_end_date("2026-11-25", "Asia/Shanghai", now_utc=now_sample) == "2026-11-26"
    # Closed historical day strictly before PT today stays unchanged
    assert expand_store_daily_end_date("2026-11-20", "Asia/Shanghai", now_utc=now_sample) == "2026-11-20"
    # Store already in America/Los_Angeles (UTC-8) stays unchanged
    assert expand_store_daily_end_date("2026-11-25", "America/Los_Angeles", now_utc=now_sample) == "2026-11-25"

    # Verify global plain-language glossary tooltip engine is wired in app.js & styles.css
    app_js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    styles_css = (ROOT / "app" / "static" / "styles.css").read_text(encoding="utf-8")
    assert "ADTECH_GLOSSARY_LIST" in app_js and "decorateGlossaryTerms" in app_js
    assert ".gloss-term" in styles_css and ".gloss-tooltip" in styles_css


def test_r2_unreg_ad_noise_triage_and_persistent_ignore_rbac(r2_app):
    """Verify unregistered ad pool classifies 0-visit random crawler probes as `SUSPECTED_NOISE` vs real
    missing-param ads as `ACTION_REQUIRED`, supports persistent per-site ignore/restore across syncs,
    and enforces strict site RBAC.
    """
    from app.ingestors.store_sync import ingest_store_bridge_payload

    app, db_path = r2_app
    lj = _login(app, "LJ", "buyer123")
    gh = _login(app, "GH", "buyer123")
    tech = _login(app, "tech", "tech888")

    # Phase 1: ONLY a 0-traffic crawler probe (and untagged share <= 10%) -> MUST NOT fire red alerts anywhere!
    con = connect_db(db_path)
    try:
        reg = DynamicRegistry(con)
        ingest_store_bridge_payload(
            reg,
            "s0006",
            {
                "store_timezone": "Asia/Shanghai",
                "ads_map": [
                    {
                        "ad_id": "194379092631774779",
                        "code": "",
                        "ad_name": "dHG_YD_LKJ_W4152_rAInAtZrmNH_2550",
                        "first_seen_ms": 1795627318940,
                        "last_seen_ms": 1795627318940,
                    }
                ],
                "unregistered_ads": [
                    {
                        "ad_id": "194379092631774779",
                        "code": "",
                        "ad_name": "dHG_YD_LKJ_W4152_rAInAtZrmNH_2550",
                        "first_seen_ms": 1795627318940,
                        "spend_cents": 0,
                    },
                ],
                "range_board": {"rows": [], "profiles": {}, "untagged_visitors": 0, "paid_visitors": 10},
            },
        )
    finally:
        con.close()

    wb_noise = lj.get("/api/workbench").json()
    assert wb_noise["bridge_alerts"]["has_any_alert"] is False
    assert wb_noise["bridge_alerts"]["has_actionable_alert"] is False
    assert wb_noise["bridge_alerts"]["total_unreg_ads"] == 0
    assert wb_noise["bridge_alerts"]["total_actionable_unreg_ads"] == 0
    assert wb_noise["bridge_alerts"]["total_noise_unreg_ads"] == 1
    war_noise = lj.get("/api/horse-race/war-room").json()
    assert war_noise["bridge_alerts"]["has_any_alert"] is False
    assert war_noise["bridge_alerts"]["total_actionable_unreg_ads"] == 0
    tech_console = tech.get("/api/tech/overview").json()
    s6_tech = next(s for s in tech_console["sites_tech_health"] if s["site_id"] == "s0006")
    assert s6_tech["unreg_ads_count"] == 0
    assert s6_tech["noise_unreg_count"] == 1
    assert "漏参报警" not in s6_tech["diagnostic_note"]

    # Phase 2: Add a real traffic unregistered ad alongside the crawler probe -> red alert fires with count 1 (NOT 2!)
    con = connect_db(db_path)
    try:
        reg = DynamicRegistry(con)
        ingest_store_bridge_payload(
            reg,
            "s0006",
            {
                "store_timezone": "Asia/Shanghai",
                "ads_map": [
                    {
                        "ad_id": "194379092631774779",
                        "code": "",
                        "ad_name": "dHG_YD_LKJ_W4152_rAInAtZrmNH_2550",
                        "first_seen_ms": 1795627318940,
                        "last_seen_ms": 1795627318940,
                    }
                ],
                "unregistered_ads": [
                    {
                        "ad_id": "194379092631774779",
                        "code": "",
                        "ad_name": "dHG_YD_LKJ_W4152_rAInAtZrmNH_2550",
                        "first_seen_ms": 1795627318940,
                        "spend_cents": 0,
                    },
                    {
                        "ad_id": "120254699999990782",
                        "code": "",
                        "ad_name": "JUN_US_ABO_ForgotParam_1126",
                        "visitors": 6,
                        "clicks": 9,
                        "first_seen_ms": 1795627318940,
                    },
                ],
                "range_board": {"rows": [], "profiles": {}, "untagged_visitors": 1, "paid_visitors": 10},
            },
        )
    finally:
        con.close()

    wb1 = lj.get("/api/workbench").json()
    assert wb1["bridge_alerts"]["has_any_alert"] is True
    assert wb1["bridge_alerts"]["has_actionable_alert"] is True
    assert wb1["bridge_alerts"]["total_unreg_ads"] == 1
    assert wb1["bridge_alerts"]["total_actionable_unreg_ads"] == 1
    assert wb1["bridge_alerts"]["total_noise_unreg_ads"] == 1
    s6 = next(s for s in wb1["sites"] if s["site_id"] == "s0006")
    unregs = {u["ad_id"]: u for u in s6["bridge_alerts"]["unregistered_ads"]}
    assert unregs["194379092631774779"]["triage_level"] == "SUSPECTED_NOISE"
    assert "爬虫" in unregs["194379092631774779"]["triage_badge_cn"]
    assert unregs["120254699999990782"]["triage_level"] == "ACTION_REQUIRED"
    assert s6["bridge_alerts"]["actionable_unreg_count"] == 1
    assert s6["bridge_alerts"]["noise_unreg_count"] == 1

    # Strict RBAC: GH cannot ignore or restore s0006 ads!
    assert gh.post("/api/store/s0006/ignore-unreg-ad", json={"ad_id": "194379092631774779"}).status_code == 403
    assert gh.post("/api/store/s0006/restore-unreg-ad", json={"ad_id": "194379092631774779"}).status_code == 403

    # JUN ignores the bot probe -> disappears immediately & stays ignored even after fresh sync!
    ig_r = lj.post(
        "/api/store/s0006/ignore-unreg-ad",
        json={"ad_id": "194379092631774779", "ad_name": "dHG_YD_LKJ_W4152_rAInAtZrmNH_2550"},
    )
    assert ig_r.status_code == 200, ig_r.text
    wb2 = lj.get("/api/workbench").json()
    s6_after = next(s for s in wb2["sites"] if s["site_id"] == "s0006")
    assert all(u["ad_id"] != "194379092631774779" for u in s6_after["bridge_alerts"]["unregistered_ads"])
    assert any(x["ad_id"] == "194379092631774779" for x in s6_after["bridge_alerts"]["ignored_unreg_ads"])

    # Restore works cleanly
    res_r = lj.post("/api/store/s0006/restore-unreg-ad", json={"ad_id": "194379092631774779"})
    assert res_r.status_code == 200, res_r.text
    wb3 = lj.get("/api/workbench").json()
    s6_restored = next(s for s in wb3["sites"] if s["site_id"] == "s0006")
    assert any(u["ad_id"] == "194379092631774779" for u in s6_restored["bridge_alerts"]["unregistered_ads"])
    assert s6_restored["bridge_alerts"]["ignored_unreg_ads"] == []


def test_r2_cockpit_14d_period_board_unified_with_top_range(r2_app):
    """Verify `/api/me/cockpit` `period_board` stays 1:1 locked to the top date range (`today_pt`, `7d_pt`,
    `month_pt`, `custom`) with matching `window_pt`, `period_label_cn`, and spend totals, and `app.js`
    has no conflicting duplicate `data-period-tab` switcher inside `#buyer-period-board-box`.
    """
    from app.utils.tz_clock import today_pt_str
    from datetime import date, timedelta

    app, db_path = r2_app
    mg = _login(app, "MG", "buyer123")
    today_d = date.fromisoformat(today_pt_str())
    yday = (today_d - timedelta(days=1)).isoformat() if today_d.day > 1 else today_d.isoformat()

    con = connect_db(db_path)
    try:
        acct = con.execute("SELECT ad_account_id FROM ad_accounts_ledger WHERE site_id = 's0010' LIMIT 1").fetchone()
        if acct:
            acct_id = acct["ad_account_id"]
        else:
            acct_id = "act_mg_test_01"
            con.execute(
                "INSERT INTO ad_accounts_ledger (ad_account_id, site_id, vendor_code, owner_entity_name, updated_at) VALUES (?, 's0010', 'V_TEST', 'MG Entity', '2026-11-20T00:00:00Z')",
                (acct_id,),
            )
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                site_id, user_id_at_time, ad_account_id,
                campaign_name_raw, base_series_name, adset_name, ad_name, ad_id,
                country_code, snapshot_kind, settlement_date_pt,
                report_start_date, report_end_date,
                spend_usd, impressions, reach, link_clicks, outbound_clicks, landing_page_views,
                imported_at
            ) VALUES (
                's0010', 'u_mg', ?,
                'MG_US_ABO_C0006', 'MG_US_ABO_C0006', 'adset_1', 'ad_1', '1202546999000001',
                'US', 'DAILY_CANONICAL', ?, ?, ?,
                94.57, 2320, 1800, 47, 47, 35,
                '2026-11-26T08:00:00Z'
            )
            """,
            (acct_id, yday, yday, yday),
        )
        con.commit()
    finally:
        con.close()

    expected_today = 94.57 if yday == today_d.isoformat() else 0.0
    expected_yday_spend = 94.57 if yday != today_d.isoformat() else 0.0
    for rk, expected_lbl, expect_spend in (
        ("today_pt", "今日（美西）", expected_today),
        ("yesterday_pt", "昨日（美西）", expected_yday_spend),
        ("7d_pt", "近 7 天", 94.57),
        ("month_pt", "本月", 94.57),
    ):
        cp = mg.get(f"/api/me/cockpit?range={rk}").json()
        pb = cp["period_board"]
        assert pb["window_pt"] == cp["header"]["window_pt"]
        assert pb["period_label_cn"] == expected_lbl
        assert round(float(pb["summary"]["spend_usd"]), 2) == expect_spend
        if rk == "yesterday_pt":
            assert cp["kpis"][0]["label"] == "昨日广告花费"

    cp_custom = mg.get(f"/api/me/cockpit?range=custom&start_date={yday}&end_date={yday}").json()
    assert cp_custom["period_board"]["period_label_cn"] == "自定义区间"
    assert cp_custom["period_board"]["window_pt"] == f"{yday} ~ {yday}"
    assert round(float(cp_custom["period_board"]["summary"]["spend_usd"]), 2) == 94.57
    m_map = {m["key"]: m for m in cp_custom["period_board"]["metrics_14d"]}
    assert m_map["unique_outbound_ctr"]["en_name"] == "CTR (link)"
    assert m_map["unique_outbound_ctr"]["raw_value"] == round(47 * 100.0 / 2320, 2)
    assert "唯一出站" in m_map["unique_outbound_ctr"]["sub_text"]
    assert cp_custom["period_board"]["rows"][0]["link_ctr_pct"] == round(47 * 100.0 / 2320, 2)

    app_js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "data-period-tab=" not in app_js
    assert '["yesterday_pt", "昨日"]' in app_js
    assert "STATE.cockpitPeriodBoard = nextCp?.period_board || null;" in app_js


def test_r2_issued_links_always_appear_on_horse_race_board(r2_app):
    """Verify ANY link-issued `standard_abo` creative immediately appears on `tab1_personal_horse_race`
    even with $0 spend and 0 store visitors (without falsely inflating live `active_abo_count`).
    """
    from app.ingestors.store_sync import ingest_store_bridge_payload

    app, db_path = r2_app
    lm = _login(app, "LM", "buyer123")
    con = connect_db(db_path)
    try:
        reg = DynamicRegistry(con)
        ingest_store_bridge_payload(
            reg,
            "s0009",
            {
                "store_timezone": "Asia/Shanghai",
                "creatives_catalog": {
                    "C0091": {"note": "新签发未开跑", "created_at": "2026-11-26T01:00:00Z"},
                },
                "range_board": {"rows": {}, "profiles": {}},
            },
        )
    finally:
        con.close()

    war = lm.get("/api/horse-race/war-room").json()
    tab1_ids = [x["global_cr_id"] for x in war["tab1_personal_horse_race"]]
    assert "s0009_C0091" in tab1_ids
    c91 = next(x for x in war["tab1_personal_horse_race"] if x["global_cr_id"] == "s0009_C0091")
    assert c91["verdict_code"] == "PENDING_LAUNCH"
    assert c91["has_csv_snapshot"] is False
    # Live ABO slot count still excludes $0/0-visit pending links while exposing `pending_launch_count`
    assert war["summary_cards"]["abo_slots"]["active_abo_count"] == 0
    assert war["summary_cards"]["abo_slots"]["pending_launch_count"] >= 1


def test_r2_link_anomaly_hold_calibrated_1a_zero_false_positives(r2_app):
    """Verify calibrated 1.A real page-load sentinel:
    1) Healthy ad with Meta LPV 16/19 = 84.2% (even when deduped store valid visitors = 9/19 = 47.4%) -> NO false alarm!
    2) Small-sample ad (<15 clicks) -> NO false alarm!
    3) Genuine broken-link ad (>=15 clicks, real load rate <50%, 0 ATC/IC/Paid) -> STILL triggers `LINK_ANOMALY_HOLD`!
    """
    from app.ingestors.store_sync import ingest_store_bridge_payload
    from app.utils.tz_clock import today_pt_str

    app, db_path = r2_app
    mg = _login(app, "MG", "buyer123")
    admin = _login(app, "admin", "peptides888")
    today_pt = today_pt_str()

    con = connect_db(db_path)
    try:
        reg = DynamicRegistry(con)
        ingest_store_bridge_payload(
            reg,
            "s0010",
            {
                "store_timezone": "Asia/Shanghai",
                "creatives_catalog": {
                    "C0077": {"note": "正常健康图", "created_at": f"{today_pt}T08:00:00Z"},
                    "C0078": {"note": "小样本图", "created_at": f"{today_pt}T08:00:00Z"},
                    "C0079": {"note": "真实断链图", "created_at": f"{today_pt}T08:00:00Z"},
                },
                "range_board": {
                    "rows": {
                        "C0077": {"visitors": 10, "valid_visitors": 9, "orders": 0},
                        "C0078": {"visitors": 3, "valid_visitors": 3, "orders": 0},
                        "C0079": {"visitors": 2, "valid_visitors": 2, "orders": 0},
                    },
                    "profiles": {},
                },
            },
        )
        acct_id = "act_mg_link_test"
        con.execute(
            "INSERT OR IGNORE INTO ad_accounts_ledger (ad_account_id, site_id, vendor_code, owner_entity_name, updated_at) VALUES (?, 's0010', 'V_TEST', 'MG Entity', '2026-11-26T00:00:00Z')",
            (acct_id,),
        )
        rows_to_ins = [
            # Healthy ad: 16/19 LPV (84.2%) + 8 ATC -> MUST NOT alarm even though store valid visitors 9/19 = 47.4%
            ("s0010_C0077", "MG_US_ABO_C0077", "1202546999000077", 33.59, 300, 19, 16, 8),
            # Small-sample ad: only 7 clicks (<15) -> MUST NOT alarm
            ("s0010_C0078", "MG_US_ABO_C0078", "1202546999000078", 27.80, 400, 7, 3, 0),
            # Real broken link: 20 clicks (>=15), 2 LPV (10% < 50%), 2 visitors (10% < 50%), 0 ATC -> MUST alarm!
            ("s0010_C0079", "MG_US_ABO_C0079", "1202546999000079", 25.00, 500, 20, 2, 0),
        ]
        for cr_id, nm, aid, sp, imp, clk, lpv, atc in rows_to_ins:
            con.execute(
                """
                INSERT INTO ad_insights_snapshots (
                    site_id, user_id_at_time, ad_account_id, global_cr_id,
                    campaign_name_raw, base_series_name, adset_name, ad_name, ad_id,
                    country_code, snapshot_kind, settlement_date_pt,
                    report_start_date, report_end_date,
                    spend_usd, impressions, reach, link_clicks, outbound_clicks, landing_page_views, adds_to_cart,
                    imported_at
                ) VALUES (
                    's0010', 'u_mg', ?, ?,
                    ?, ?, ?, ?, ?,
                    'US', 'DAILY_CANONICAL', ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?,
                    '2026-11-26T08:00:00Z'
                )
                """,
                (acct_id, cr_id, nm, nm, nm, nm, aid, today_pt, today_pt, today_pt, sp, imp, imp, clk, clk, lpv, atc),
            )
        con.commit()
    finally:
        con.close()

    war = mg.get("/api/horse-race/war-room").json()
    by_id = {x["global_cr_id"]: x for x in war["tab1_personal_horse_race"]}
    assert by_id["s0010_C0077"]["verdict_code"] != "LINK_ANOMALY_HOLD"
    assert by_id["s0010_C0077"]["effective_load_rate_pct"] == 84.2
    assert by_id["s0010_C0078"]["verdict_code"] != "LINK_ANOMALY_HOLD"
    assert by_id["s0010_C0079"]["verdict_code"] == "LINK_ANOMALY_HOLD"

    ov = admin.get("/api/admin/overview-charts?days=14").json()
    top3_ids = {m["global_cr_id"] for m in ov["top3_must_do"]}
    assert "s0010_C0077" not in top3_ids and "s0010_C0078" not in top3_ids
    assert "s0010_C0079" in top3_ids

    from app.ai.review_hub import build_standup_supervision_radar

    con_r = connect_db(db_path)
    try:
        radar = build_standup_supervision_radar(DynamicRegistry(con_r))
    finally:
        con_r.close()
    low_rad = [r for r in (radar.get("items") or []) if r.get("category") == "LOW_VISIT_RATE"]
    assert len(low_rad) == 1 and low_rad[0]["global_cr_id"] == "s0010_C0079"





