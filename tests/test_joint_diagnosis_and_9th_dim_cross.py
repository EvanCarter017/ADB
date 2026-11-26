"""End-to-End Verification Suite for:
1. Dual-source 14/15-D Visitor Fusion (S/A/B/C tiering + C-tier tech alert isolation);
2. Post-Upload Meta x Independent Store Joint Diagnosis + AI Verdict;
3. 9th-Dimension Enemy-vs-Self Cross-Site Analysis (`adlib_deep_cache` x own store truth) + BUYER RBAC;
4. Data-Fed Creative Lab (`own_data_feedback` + `l2a_objective_features` + 8-dim handoff);
5. Result-to-Process Gene Learning Flywheel (`GET /api/learning/gene-flywheel`) & 36-Table Topology Closure.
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

from app.db.schema import connect_db
from app.engines.evidence_builder import build_cited_visitors
from app.engines.topology_auditor import audit_data_topology_health
from app.main import create_app


def _make_test_png() -> bytes:
    im = Image.new("RGB", (512, 512), (18, 36, 68))
    draw = ImageDraw.Draw(im)
    draw.rectangle([40, 40, 472, 120], fill=(240, 248, 255))
    draw.ellipse([156, 156, 356, 356], fill=(56, 189, 248))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def env_app(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        db_file = tmp_path / "data" / "test_joint_9d.sqlite"
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(db_file))
        monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
        monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
        monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
        monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
        monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
        monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
        app = create_app(tmp_path)
        with TestClient(app) as _:
            yield app, db_file


def _login(app, username: str, password: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


def test_1_dual_source_15d_visitor_fusion_and_tier_c_alert(env_app):
    app, db_file = env_app
    con = connect_db(db_file)
    try:
        # Insert a creative carrying WP peptide-core 15-dim aggregated profile while `visitor_profiles_14d` stays empty (0 rows)
        assert con.execute("SELECT COUNT(*) FROM visitor_profiles_14d").fetchone()[0] == 0
        prof_15d = {
            "tier": {"flagship": 18, "mid": 4, "budget": 2},
            "ip_type": {"residential": 22, "hosting": 2},
            "region": {"California": 10, "Texas": 8},
            "language": {"en-US": 22, "es-US": 2},
            "slice_funnels": {
                "browser": [
                    {"value": "InstagramWebView", "label": "Instagram WebView iOS", "visitors": 16, "carted": 10, "checkout": 0, "paid": 0}
                ]
            },
        }
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, created_by_user_id, target_country,
                file_path, file_md5, primary_text, headline_text, description_text,
                hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
                lifecycle_state, attribution_mode, store_visitors_cnt, store_valid_visitors_cnt,
                store_intent_high, store_intent_mid, store_intent_low, store_intent_invalid,
                store_add_to_cart_cnt, store_checkout_cnt, store_cashier_cnt, store_orders_cnt,
                store_profiles_json, created_at
            ) VALUES (
                's0008_C0901', 's0008', 'C0901', 'u_gh', 'US',
                'data/uploads/test_c0901.png', 'md5_test_c0901', 'RT40 10-Vial COA', 'Direct Supply', '5-8 Days',
                '源头厂家', '静图', '纯度', '英文', 'CATEGORY', 'bestselling',
                'TESTING_ABO', 'BOUND_VERIFIED', 24, 22,
                6, 8, 8, 2,
                10, 4, 4, 2,
                ?, '2026-11-23T10:00:00Z'
            )
            """,
            (json.dumps(prof_15d, ensure_ascii=False),),
        )
        con.commit()

        vis = build_cited_visitors(con, site_ids=["s0008"])
        assert vis["source_mode"] == "STORE_BRIDGE_15D"
        assert vis["total_n"] == 24
        assert vis["valid_n"] == 22
        assert vis["flagship_device_pct"] == 75.0
        assert vis["residential_network_pct"] >= 90.0
        assert vis["tier_s"]["cloak_sentinel_ok"] is True
        assert vis["tier_a"]["intent_high"] == 6
        assert len(vis["tier_b"]["top_regions"]) >= 1
        assert len(vis["tier_c_tech_alerts"]) == 1
        assert vis["tier_c_tech_alerts"][0]["tier"] == "C_TECH_ONLY"
        assert "Instagram WebView" in vis["tier_c_tech_alerts"][0]["message_cn"]
    finally:
        con.close()


def test_2_post_upload_joint_diagnosis_and_ai_verdict(env_app):
    app, _ = env_app
    gh = _login(app, "GH", "buyer123")

    csv_content = (
        "Reporting starts,Reporting ends,Ad account ID,Campaign name,Ad set name,Ad name,Ad ID,"
        "Amount spent (USD),Impressions,Link clicks,CTR (link click-through rate),Landing page views,"
        "Adds to cart,Checkouts initiated,Purchases,Frequency\n"
        "2026-11-22,2026-11-22,act_gh_9001,VialCove_US_ABO_Test,GH_s0008_US_C0001,GH_C0001_COA,99110022001,"
        "42.50,1800,45,2.50,38,8,3,0,1.4\n"
    ).encode("utf-8")

    assert gh.post("/api/ad-accounts/act_gh_9001/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    up = gh.post(
        "/api/csv/upload",
        data={
            "site_id": "s0008",
            "ad_account_id": "act_gh_9001",
            "snapshot_kind": "DAILY_CANONICAL",
            "attribution_mode": "BOUND_VERIFIED",
            "sync_store_bridge": "0",
        },
        files={"file": ("meta_daily.csv", csv_content, "text/csv")},
    )
    assert up.status_code == 200, up.text
    body = up.json()
    assert "upload_joint_diagnosis" in body
    diag = body["upload_joint_diagnosis"]
    assert diag["site_id"] == "s0008"
    assert diag["meta_summary"]["spend_usd"] == 42.5
    assert diag["overall_fault"]["fault_stage_code"] == "CASHIER_DROP_SHIELD"

    ai_resp = gh.post(
        "/api/csv/upload-ai-diagnosis",
        json={"site_id": "s0008", "settlement_dates_pt": body.get("settlement_dates_pt") or []},
    )
    assert ai_resp.status_code == 200, ai_resp.text
    ai_body = ai_resp.json()
    assert ai_body["ok"] is True
    assert "收银台" in ai_body["verdict_md"]


def test_3_ninth_dim_cross_site_analysis_rbac_and_lab_handoff(env_app):
    app, db_file = env_app
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    ad_id = "1448627526678699"
    page_id = "9988776655"
    lp_url = "https://peerlab.example.com/products/rt40-kit"
    con = connect_db(db_file)
    try:
        cache_entries = [
            ("AD_SUMMARY:" + ad_id, "AD_SUMMARY", ad_id, {
                "id": ad_id, "page": "PeerBio Labs", "pageId": page_id, "days": 65, "variants": 4,
                "dest": "web", "host": "peerlab.example.com", "link": lp_url,
                "title": "RT40 10-Vial Research Kits · >=99% HPLC COA",
                "body": "Factory direct RT40 and TR30 10-vial kits with verified COA and 5-8 day US cold-chain delivery.",
            }),
            ("LANDING_INFO:" + lp_url, "LANDING_INFO", lp_url, {
                "title": "RT40 40mg 10-Vial Kit",
                "product": {"title": "RT40 10-Vial Kit", "price": 219.0, "variants": [{"name": "RT40 40mg x10", "price": 219.0}]},
            }),
            ("SITE_RECON:peerlab.example.com", "SITE_RECON", "peerlab.example.com", {
                "rdap": {"created": "2026-06-01"},
                "trancoRank": None,
                "contacts": {"whatsapp": []},
            }),
            (f"COMPANY_ADS:{page_id}:US", "COMPANY_ADS", f"{page_id}:US", {
                "ads": [
                    {"id": ad_id, "days": 65, "title": "RT40 Kit", "body": "RT40 10-vial kit COA"},
                    {"id": "1448627526678700", "days": 40, "title": "TR30 Kit", "body": "TR30 wholesale kit"},
                ]
            }),
            ("TRANSCRIPT:" + ad_id, "TRANSCRIPT", ad_id, {"text": "Stop paying middleman markups for RT40 vials with batch HPLC reports."}),
        ]
        for ck, kind, tid, payload in cache_entries:
            con.execute(
                "INSERT OR REPLACE INTO adlib_deep_cache (cache_key, cache_kind, target_id, payload_json, fetched_at) VALUES (?, ?, ?, ?, '2026-11-23T12:00:00Z')",
                (ck, kind, tid, json.dumps(payload, ensure_ascii=False)),
            )
        con.commit()
    finally:
        con.close()

    # BUYER cross-site analysis on own site s0008: 200 OK, zero COGS/net margin leak
    r_gh = gh.get(f"/api/adlib/ad/{ad_id}/cross-site-analysis?site_id=s0008")
    assert r_gh.status_code == 200, r_gh.text
    d_gh = r_gh.json()
    assert d_gh["ok"] is True
    assert d_gh["loaded_dimensions_count"] >= 4
    assert d_gh["decision_brief"]["verdict_level"] == "RECOMMEND"
    secs = d_gh["decision_brief"].get("board_sections") or []
    assert len(secs) >= 2
    board_blob = json.dumps(secs, ensure_ascii=False)
    for banned_hdr in ("纵向对比", "横向对比", "目标对比", "归因分析"):
        assert banned_hdr not in board_blob
    assert d_gh["funnel_maturity_compatibility"]["compatibility_level"] == "HIGH_COMPATIBLE"
    assert len(d_gh["matrix_and_voc_collision"]["competitor_top_skus"]) >= 1
    assert all("our_net_margin_pct" not in x for x in d_gh["pricing_margin_collision"]["sku_comparisons"])

    # Compliance regex lexicon (`pattern_text`) MUST catch banned medical/prescription terms now!
    r_comp = gh.post(
        "/api/adlib/ad/999900001111/cross-site-analysis",
        json={
            "site_id": "s0008",
            "with_ai": False,
            "ad": {
                "id": "999900001111",
                "page": "RiskyPep",
                "days": 10,
                "dest": "web",
                "host": "riskypep.com",
                "body": "Buy Retatrutide 10-vial lyophilized peptide for weight loss! DM for price.",
            },
        },
    )
    assert r_comp.status_code == 200, r_comp.text
    hits = r_comp.json()["matrix_and_voc_collision"]["compliance_traps_in_competitor_copy"]
    assert len(hits) >= 2, f"Expected real regex lexicon hits, got: {hits}"

    # Async task queue dispatch + `/api/ai-jobs` meta & summary check
    r_async = gh.post(
        f"/api/adlib/ad/{ad_id}/cross-site-analysis",
        json={"site_id": "s0008", "with_ai": False, "async_job": True},
    )
    assert r_async.status_code == 200, r_async.text
    aj = r_async.json()
    assert aj["async_job"] is True and aj["meta"]["source_tab"] == "adlib"
    import time
    for _ in range(30):
        st = gh.get(f"/api/ai-jobs/{aj['job_id']}").json()
        if st["status"] in ("SUCCEEDED", "FAILED"):
            break
        time.sleep(0.05)
    assert st["status"] == "SUCCEEDED" and st["result_summary_cn"]

    # Non-peptide Amazon skincare ad MUST be classified as SKIP (never falsely HIGH_COMPATIBLE or padded with empty prices!)
    r_noise = gh.post(
        "/api/adlib/ad/1109839988365327/cross-site-analysis",
        json={
            "site_id": "s0008",
            "with_ai": False,
            "ad": {
                "id": "1109839988365327",
                "page": "Dr. Angelo Landriscina",
                "days": 55,
                "dest": "platform",
                "host": "amazon.com",
                "link": "https://www.amazon.com/CeraVe-Super-Anti-Aging-Peptides-Hyaluronic/dp/B0GVTLNWXQ",
                "body": "Your barrier SUPER BOOSTED! #CeraVePartner #skincare #dermatologist",
            },
        },
    )
    assert r_noise.status_code == 200, r_noise.text
    d_noise = r_noise.json()
    assert d_noise["decision_brief"]["verdict_level"] == "SKIP"
    assert d_noise["decision_brief"]["board_sections"] == []
    assert set(d_noise["decision_brief"]["visual_teardown"].keys()) >= {"structure_cn", "good_cn", "bad_cn"}
    assert set(d_noise["decision_brief"]["copy_teardown"].keys()) >= {"structure_cn", "good_cn", "bad_cn"}
    assert d_noise["funnel_maturity_compatibility"]["compatibility_level"] == "OFF_TRACK_NOISE"
    assert d_noise["pricing_margin_collision"]["has_competitor_prices"] is False
    assert d_noise["pricing_margin_collision"]["sku_comparisons"] == []

    # BUYER probing another buyer's site s0009 must get 403
    assert gh.get(f"/api/adlib/ad/{ad_id}/cross-site-analysis?site_id=s0009").status_code == 403

    # ADMIN sees margin pct safely
    r_adm = admin.get(f"/api/adlib/ad/{ad_id}/cross-site-analysis?site_id=s0008")
    assert r_adm.status_code == 200
    assert any("our_net_margin_pct" in x for x in r_adm.json()["pricing_margin_collision"]["sku_comparisons"])

    # Stage for lab attaches `cross_site_brief`, and Creative Lab consumes it + emits `own_data_feedback` & `l2a_objective_features`
    st_r = gh.post("/api/adlib/stage-for-lab", json={"site_id": "s0008", "ad": {"id": ad_id, "page": "PeerBio Labs", "body": "RT40 10-Vial COA"}})
    assert st_r.status_code == 200, st_r.text
    staged = st_r.json()
    assert staged["cross_site_brief"] is not None

    lab_r = gh.post(
        "/api/creative-lab/analyze",
        data={
            "scene_mode": "COMPETITOR_TEARDOWN",
            "site_id": "s0008",
            "target_country": "US",
            "primary_text": "RT40 10-Vial Research Kits >=99% HPLC COA 5-8 day US dispatch",
            "external_cross_context_json": json.dumps(staged["cross_site_brief"], ensure_ascii=False),
        },
        files={"file": ("test_ad.png", _make_test_png(), "image/png")},
    )
    assert lab_r.status_code == 200, lab_r.text
    lab_res = lab_r.json()["result"]
    assert "own_data_feedback" in lab_res
    assert lab_res["own_data_feedback"]["external_cross_brief"]["ad_archive_id"] == ad_id
    assert lab_res["l2a_objective_features"]["is_square_1to1"] is True
    assert lab_res["l2a_objective_features"]["has_coa_token"] is True


def test_4_gene_flywheel_and_topology_closure(env_app):
    app, db_file = env_app
    gh = _login(app, "GH", "buyer123")

    gf = gh.get("/api/learning/gene-flywheel")
    assert gf.status_code == 200, gf.text
    body = gf.json()
    assert body["ok"] is True
    assert body["phase_code"] in ("PHASE_A_COLD_START", "PHASE_B_BAYES_CONVERGING", "PHASE_C_ML_RANKING_READY")
    assert "业务工作假设" in body["epistemic_charter_cn"]

    # Verify 38-table topology closure AND verify `adlib_deep_cache` now has real downstream business readers!
    con = connect_db(db_file)
    try:
        topo = audit_data_topology_health(con)
        assert topo["healthy"] is True, topo
        assert topo["active_tables_count"] == 39
        dc_node = next(t for t in topo["tables"] if t["table_name"] == "adlib_deep_cache")
        assert any("intel_cross_analyzer" in r for r in dc_node["downstream_readers"])
        assert any("sku_market_demand" in r for r in dc_node["downstream_readers"])
    finally:
        con.close()
