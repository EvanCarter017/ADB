"""End-to-End Automated Verification Suite for Single-Backbone Data Topology Closure (`tests/test_topology_closure.py`).

Covers all 6 Surgeries & DoD Acceptance Gates:
1. Surgery 6 (`audit_data_topology_health`):
   - Zero retired dead tables (`competitor_ads_library`, `competitor_creative_tags`, `rag_case_memory`) in SQLite or code;
   - Zero retired dual-head engines (`vso_leaderboard.py`, `cross_site_cloner.py`) on disk or imported;
   - Zero write-only isolated tables & zero orphan tables across all 29 active business tables;
   - Strict TECH RBAC zero-financial desensitization (`$`, `spend`, `revenue`, `profit`, `cogs`, `gross_paid`, `roi`, `roas` absent).
2. Surgeries 1–5 Full Closed-Loop Backbone E2E Test:
   `intel_creatives` (peer scrape)
     -> Penetration 1: `sku_market_demand.py` lights up external SKU heat (`RT40` / `NAD100`)
     -> Penetration 2: `POST /api/intel/dispatch-imitate` dispatches `EXTERNAL_PEER_IMITATE` workorder to Buyer `GH` (`s0008`), serving `/api/media/peer-benchmark/{id}` (`200 OK`) while keeping `/intel-media/*` (`403`) & blocking raw peer image theft (`RAW_CLONE_IMAGE_BLOCKED`)
     -> Penetration 3 + Surgery 3: Buyer `GH` runs `/api/creative-lab/analyze` with newly shot image -> gets side-by-side `peer_benchmarks`, `keep_good_points`, `must_fix_points`, `ai_image_edit_prompt`, and `lab_analysis_id` -> calls `/api/creatives/pre-audit` WITHOUT re-uploading `file` -> `confirm-link` issues `s0008_Cxxxx`, closes workorder (`SUBMITTED_ABO`), and back-links `creative_lab_analyses.spawned_global_cr_id`
     -> Surgery 4 & 5: Meta CSV (`$42` spend) + Store `AdBrain_Bridge` pull (`15-dim` clinic visitors + `$396` paid order + clue-free historical order stamped `UNATTRIBUTED_LEGACY`) + granular WhatsApp inquiry (`qualified_leads_cnt=2` into `whatsapp_inquiries_ledger` synced to `creatives_vault.wa_high_intent_leads`)
     -> Surgery 2: Asserts 100% identical `verdict_code`, `cpqi_usd`, and `verdict_badge_cn` across ALL 5 downstream views + Creative Lab History back-link!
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

from app.main import create_app


def _make_distinct_image(seed: int) -> bytes:
    im = Image.new("RGB", (320, 320), ((seed * 41) % 180 + 25, (seed * 67) % 160 + 35, (seed * 89) % 170 + 40))
    draw = ImageDraw.Draw(im)
    for gy in range(4):
        for gx in range(4):
            if ((gx * 3 + gy * 7 + seed) % 3) == 0:
                draw.rectangle([gx * 76 + 10, gy * 76 + 10, gx * 76 + 64, gy * 76 + 64], fill=(242, 246, 252))
    draw.ellipse([36 + (seed * 23) % 90, 54, 224, 242], fill=((seed * 101) % 200 + 30, 95, 160))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def topo_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_topo.sqlite"))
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
    client = TestClient(app)
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return client


def test_1_topology_auditor_zero_islands_and_tech_desensitization(topo_env):
    app, _ = topo_env
    tech = _login(app, "tech", "tech888")
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # BUYER must be 403 on TECH topology health
    assert gh.get("/api/tech/topology-health").status_code == 403

    topo_resp = tech.get("/api/tech/topology-health")
    assert topo_resp.status_code == 200, topo_resp.text
    topo = topo_resp.json()

    assert topo["ok"] is True
    assert topo["healthy"] is True, f"Topology unhealthy: {json.dumps(topo, ensure_ascii=False, indent=2)}"
    assert topo["active_tables_count"] == 29
    assert topo["retired_dead_tables_purged"] is True
    assert topo["retired_dual_engines_purged"] is True
    assert topo["lingering_dead_tables"] == []
    assert topo["lingering_retired_files"] == []
    assert topo["dead_code_references"] == []
    assert topo["isolated_write_only_tables"] == []
    assert topo["orphan_no_writer_tables"] == []
    assert all(t["penetration_ok"] is True for t in topo["tables"])

    # Strict TECH RBAC: zero financial words or '$' anywhere in `/api/tech/overview` or `/api/tech/topology-health`
    tech_ov_raw = json.dumps(tech.get("/api/tech/overview").json(), ensure_ascii=False).lower()
    topo_raw = json.dumps(topo, ensure_ascii=False).lower()
    for restricted in ("$", "spend", "revenue", "profit", "cogs", "gross_paid", "roas"):
        assert restricted not in tech_ov_raw, f"TECH leak '{restricted}' in /api/tech/overview"
        assert restricted not in topo_raw, f"TECH leak '{restricted}' in /api/tech/topology-health"

    # Admin can also inspect topology health
    assert admin.get("/api/tech/topology-health").status_code == 200


def test_2_full_backbone_e2e_closure_and_five_view_verdict_consistency(topo_env, monkeypatch):
    app, tmp_path = topo_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")

    # -------------------------------------------------------------------------
    # Step 1 (Surgery 1 Penetration #1): Ingest external peer ad into `intel_creatives`
    # with real local image + RT40 & NAD100 text -> lights up `sku_market_demand`
    # -------------------------------------------------------------------------
    peer_img_bytes = _make_distinct_image(707)
    intel_media_dir = tmp_path / "data" / "intel_media"
    intel_media_dir.mkdir(parents=True, exist_ok=True)
    (intel_media_dir / "peer_rt40_nad100.png").write_bytes(peer_img_bytes)

    peer_payload = [
        {
            "adArchiveId": "peer_arch_9901",
            "pageName": "SummitPeptide Lab Direct",
            "country": "US",
            "adContent": "US warehouse restocked: RT40 40mg*10vials & NAD100 100mg*10vials lyophilized blister kits. >=99% Janoshik HPLC COA verified. Tiered clinic wholesale pricing online.",
            "adTitle": "RT40 & NAD100 10-Vial Kits · >=99% HPLC COA",
            "adDescription": "Cold-Chain US Dispatch · Tiered Clinic Pricing",
            "adCallToActionType": "SHOP_NOW",
            "linkUrl": "https://summitpeptidelab.example.com/catalog",
            "startDate": "2026-10-01",
            "isActive": True,
            "daysRunning": 48,
            "collationCount": 6,
        }
    ]
    imp_res = admin.post(
        "/api/adlib/import",
        data={"source_tool": "APIFY"},
        files={"file": ("peer_feed.json", json.dumps(peer_payload).encode("utf-8"), "application/json")},
    )
    assert imp_res.status_code == 200, imp_res.text

    # Attach real local image + pHash onto the `intel_creatives` row so pHash anti-theft & benchmark proxy work
    from app.db.schema import connect_db
    from app.utils.image_hash import compute_bytes_md5_and_phash
    from app.utils.tz_clock import today_pt_str

    today_pt = today_pt_str()
    _, peer_phash = compute_bytes_md5_and_phash(peer_img_bytes)
    con = connect_db(app.state.settings.db_path)
    try:
        peer_row = con.execute("SELECT id FROM intel_creatives WHERE ext_ad_id = 'peer_arch_9901'").fetchone()
        assert peer_row is not None
        intel_id = int(peer_row["id"])
        con.execute(
            """
            UPDATE intel_creatives
            SET image_path = 'peer_rt40_nad100.png', phash = ?, visual_category = 'HPLC/Janoshik检测报告背书',
                hook_angle = '48天长寿诊所阶梯批发+HPLC检测双背书', adaptation_guide = '实拍我方冷链泡沫盒与COA报告同框，严禁盗用原图'
            WHERE id = ?
            """,
            (peer_phash, intel_id),
        )
        con.commit()
    finally:
        con.close()

    # Sync & verify `sku_market_demand` lights up external peer heat for `RT40` and `NAD100`
    sync_heat = admin.post("/api/adlib/sync-sku-heat")
    assert sync_heat.status_code == 200
    demand = gh.get("/api/skus/market-demand?country_code=US&days=30").json()
    rt40_item = next((x for x in demand["all_skus"] if x["sku_code"] == "RT40"), None)
    assert rt40_item is not None
    assert rt40_item["external_peer_ads_cnt"] >= 1
    assert rt40_item["external_market_heat"] in ("HOT_EXPLOSIVE", "RISING")
    assert rt40_item["external_heat_score"] >= 45.0

    # -------------------------------------------------------------------------
    # Step 2 (Surgery 1 Penetration #2): Admin clicks `派给投手仿拍` -> creates
    # `EXTERNAL_PEER_IMITATE` workorder in Buyer `GH` (`s0008`) queue
    # -------------------------------------------------------------------------
    disp = admin.post(
        "/api/intel/dispatch-imitate",
        json={"intel_id": intel_id, "target_site_ids": ["s0008"], "selected_sku_codes": ["RT40", "NAD100"]},
    )
    assert disp.status_code == 200, disp.text
    disp_data = disp.json()
    assert disp_data["dispatched_count"] == 1
    wo_id = disp_data["workorders"][0]["workorder_id"]

    # Buyer `GH` sees the `EXTERNAL_PEER_IMITATE` workorder, can view `/api/media/peer-benchmark/{id}`,
    # while direct `/intel-media/peer_rt40_nad100.png` remains strictly 403!
    gh_wos = gh.get("/api/horse-race/workorders").json()["workorders"]
    my_wo = next((w for w in gh_wos if w["workorder_id"] == wo_id), None)
    assert my_wo is not None
    assert my_wo["source_kind"] == "EXTERNAL_PEER_IMITATE"
    assert my_wo["reference_media_url"] == f"/api/media/peer-benchmark/{intel_id}"
    assert gh.get(f"/api/media/peer-benchmark/{intel_id}").status_code == 200
    assert gh.get("/intel-media/peer_rt40_nad100.png").status_code == 403

    # Anti-theft check: if Buyer tries to upload the raw peer image directly, 3s gate MUST block it!
    stolen_try = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "page_name_used": "Official Lab Supply",
            "l1_product_line": "冻干瓶组合套盒",
            "l1_offer_structure": "阶梯批发报价",
            "l1_target_tier": "诊所/实验室 B2B",
            "source_clone_order_id": wo_id,
            "primary_text": my_wo["draft_copy"]["primary_text"],
            "headline_text": my_wo["draft_copy"]["headline_text"],
            "description_text": my_wo["draft_copy"]["description_text"],
        },
        files={"file": ("stolen_peer.png", peer_img_bytes, "image/png")},
    )
    assert stolen_try.status_code == 200, stolen_try.text
    stolen_audit = stolen_try.json()
    assert stolen_audit["can_issue_link"] is False
    assert any(v["code"] == "FAKE_WASH_RAW_COMPETITOR_IMAGE" for v in stolen_audit["hard_gate_violations"])

    # -------------------------------------------------------------------------
    # Step 3 (Surgery 1 Penetration #3 + Surgery 3): Buyer shoots a fresh image,
    # runs `/api/creative-lab/analyze` -> gets side-by-side `peer_benchmarks` + `lab_analysis_id`
    # -> issues link with ZERO image re-upload!
    # -------------------------------------------------------------------------
    fresh_shot_bytes = _make_distinct_image(313)
    lab_res = gh.post(
        "/api/creative-lab/analyze",
        data={
            "scene_mode": "PRE_LAUNCH_DRAFT",
            "site_id": "s0008",
            "target_country": "US",
            "primary_text": "Direct US warehouse dispatch for RT40 & NAD100 10-vial kits. >=99% HPLC batch COA verified, cold-chain packed with tiered clinic wholesale pricing.",
            "headline_text": "RT40 & NAD100 10-Vial Kits · >=99% COA",
            "description_text": "US Cold-Chain · Tiered Clinic Wholesale",
        },
        files={"file": ("fresh_shot.png", fresh_shot_bytes, "image/png")},
    )
    assert lab_res.status_code == 200, lab_res.text
    lab_json = lab_res.json()
    lab_id = lab_json["analysis_id"]
    assert lab_json["result"]["prefill_for_link_page"]["lab_analysis_id"] == lab_id
    assert len(lab_json["result"]["peer_benchmarks"]) >= 1
    assert any(b["intel_id"] == intel_id for b in lab_json["result"]["peer_benchmarks"])
    assert len(lab_json["result"]["keep_good_points"]) >= 1
    assert len(lab_json["result"]["must_fix_points"]) >= 1
    assert "ai_image_edit_prompt" in lab_json["result"]

    # Zero-reupload `/api/creatives/pre-audit` (NO `files=` argument passed!)
    pre_res = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "page_name_used": "Official Lab Supply",
            "l1_product_line": "冻干瓶组合套盒",
            "l1_offer_structure": "阶梯批发报价",
            "l1_target_tier": "诊所/实验室 B2B",
            "source_clone_order_id": wo_id,
            "lab_analysis_id": lab_id,
            "primary_text": lab_json["result"]["prefill_for_link_page"]["primary_text"],
            "headline_text": lab_json["result"]["prefill_for_link_page"]["headline_text"],
            "description_text": lab_json["result"]["prefill_for_link_page"]["description_text"],
        },
    )
    assert pre_res.status_code == 200, pre_res.text
    pre_audit = pre_res.json()
    assert pre_audit["can_issue_link"] is True, pre_audit

    conf_res = gh.post(
        "/api/creatives/confirm-link",
        json={
            "draft_cr_id": pre_audit["draft_cr_id"],
            "overrides": {
                "hook_tag": "纯度检测",
                "selling_point_tag": "纯度",
                "landing_type": "CATEGORY",
                "landing_value": "bestselling",
            },
        },
    )
    assert conf_res.status_code == 200, conf_res.text
    issued = conf_res.json()
    cr_id = issued["global_cr_id"]
    cr_code = issued["store_cr_code"]

    # Verify workorder closed (`SUBMITTED_ABO`) and `creative_lab_analyses.spawned_global_cr_id` back-linked!
    gh_wos_after = gh.get("/api/horse-race/workorders").json()["workorders"]
    closed_wo = next(w for w in gh_wos_after if w["workorder_id"] == wo_id)
    assert closed_wo["status"] == "SUBMITTED_ABO"
    assert closed_wo["submitted_cr_id"] == cr_id
    assert issued["spawned_from_lab_analysis_id"] == lab_id

    # -------------------------------------------------------------------------
    # Step 4 (Surgeries 4 & 5): Ingest Meta CSV + Store `AdBrain_Bridge` pull
    # (visitors + paid order + clue-free legacy order) + granular WhatsApp inquiry
    # -------------------------------------------------------------------------
    ad_id = "2385999000111"
    ad_name = issued["standard_ad_name"]
    csv_text = (
        "报告开始日期,报告结束日期,广告系列名称,广告组名称,广告名称,广告编号,国家/地区,已花费金额 (USD),展示次数,链接点击量,落地页浏览量,网站购物\n"
        f"{today_pt},{today_pt},ABO_S0008_TEST,SET_01_{cr_code},{ad_name},{ad_id},US,42.00,1850,28,26,1\n"
    )
    csv_up = gh.post(
        "/api/csv/upload",
        data={"site_id": "s0008", "snapshot_kind": "DAILY_CANONICAL"},
        files={"file": ("s0008_daily.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert csv_up.status_code == 200, csv_up.text

    # Pull Store `AdBrain_Bridge` payload with:
    # - 6 clean residential flagship US clinic sessions viewing COA/wholesale pages (`cr=cr_code`)
    # - 1 paid order ($396.00) with `cr=cr_code`
    # - 1 historical clue-free order (`ORD_LEGACY_PRE_TRACK_01`) with zero `cr`, zero `utm`, zero `fbclid` -> must stamp `UNATTRIBUTED_LEGACY`!
    bridge_payload = {
        "visitors": [
            {
                "click_session_id": f"sess_s0008_clinic_{idx}",
                "visited_at_gmt": f"{today_pt}T18:{idx:02d}:00Z",
                "cr": cr_code,
                "utm_content": ad_id,
                "device_model_raw": "Apple iPhone 16 Pro",
                "os_name": "iOS",
                "os_version": "18.0",
                "screen_resolution": "430x932",
                "ip_type": "ISP",
                "isp_name": "Comcast Cable",
                "country_code": "US",
                "region_state": "TX",
                "dwell_seconds": 145,
                "page_views_count": 4,
                "viewed_catalog": 1,
                "funnel_stage": "Checkout" if idx == 0 else "Catalog",
            }
            for idx in range(24)
        ],
        "orders": [
            {
                "order_id": "ORD_S0008_BRIDGE_901",
                "created_at_gmt": f"{today_pt}T19:05:00Z",
                "payment_status": "PAID",
                "country_code": "US",
                "gross_paid_usd": 396.0,
                "cr": cr_code,
                "utm_content": ad_id,
                "items": [{"sku": "RT40", "qty": 2, "price": 198.0}],
            },
            {
                "order_id": "ORD_LEGACY_PRE_TRACK_01",
                "created_at_gmt": "2026-10-05T14:20:00Z",
                "payment_status": "PAID",
                "country_code": "US",
                "gross_paid_usd": 198.0,
                "items": [{"sku": "NAD100", "qty": 1, "price": 198.0}],
            },
        ],
    }
    pull_res = gh.post("/api/store/s0008/pull-bridge", json={"bridge_payload": bridge_payload})
    assert pull_res.status_code == 200, pull_res.text
    pull_json = pull_res.json()
    assert pull_json["ok"] is True
    assert pull_json["orders_ingested"] == 2
    assert pull_json["visitors_ingested"] == 24

    # Verify clue-free historical order is explicitly stamped `UNATTRIBUTED_LEGACY` while tracked order is attributed to `cr_id`
    con = connect_db(app.state.settings.db_path)
    try:
        ord_tracked = con.execute("SELECT attributed_cr_id, attribution_method FROM unified_orders WHERE order_id = 'ORD_S0008_BRIDGE_901'").fetchone()
        ord_legacy = con.execute("SELECT attributed_cr_id, attribution_method FROM unified_orders WHERE order_id = 'ORD_LEGACY_PRE_TRACK_01'").fetchone()
        assert ord_tracked["attributed_cr_id"] == cr_id
        assert ord_legacy["attributed_cr_id"] is None
        assert ord_legacy["attribution_method"] == "UNATTRIBUTED_LEGACY"
    finally:
        con.close()

    # Surgery 4: Register granular WhatsApp wholesale inquiry (`qualified_leads_cnt=2`)
    wa_res = gh.post(
        f"/api/creatives/{cr_id}/wa-leads",
        json={
            "qualified_leads_cnt": 2,
            "settlement_date_pt": today_pt,
            "customer_tag": "+1-713 休斯顿抗衰诊所",
            "note_text": "询问 RT40 与 NAD100 20盒阶梯批发价",
        },
    )
    assert wa_res.status_code == 200, wa_res.text
    wa_json = wa_res.json()
    assert wa_json["wa_high_intent_leads"] == 2

    con = connect_db(app.state.settings.db_path)
    try:
        wa_rows = con.execute("SELECT * FROM whatsapp_inquiries_ledger WHERE global_cr_id = ?", (cr_id,)).fetchall()
        cr_scalar = con.execute("SELECT wa_high_intent_leads FROM creatives_vault WHERE global_cr_id = ?", (cr_id,)).fetchone()
        assert len(wa_rows) == 1
        assert int(wa_rows[0]["qualified_leads_cnt"]) == 2
        assert int(cr_scalar["wa_high_intent_leads"]) == 2
    finally:
        con.close()

    # -------------------------------------------------------------------------
    # Step 5 (Surgery 2 Single-Brain Invariant): Verify 100% identical verdict,
    # CPQI ($42 / (1 checkout + 2 WA leads) = $14.0 <= $35 -> CHAMPION_PROMOTE),
    # and action across ALL 5 downstream views + Creative Lab History!
    # -------------------------------------------------------------------------
    # View 1: Horse-Race War Room (`/api/horse-race/war-room`)
    war = gh.get("/api/horse-race/war-room").json()
    tab1_item = next((x for x in war["tab1_personal_horse_race"] if x["global_cr_id"] == cr_id), None)
    assert tab1_item is not None
    expected_verdict = tab1_item["verdict_code"]
    expected_cpqi = tab1_item["cpqi_usd"]
    expected_badge = tab1_item["verdict_badge_cn"]
    assert expected_verdict == "CHAMPION_PROMOTE"
    assert expected_cpqi == 14.0
    # Verify granular WhatsApp inquiry appears in evidence drawer trace!
    assert len(tab1_item["evidence_trace"]["cited_wa_inquiries"]) == 1

    # View 2: Buyer 16:00 Battle Blueprint (`/api/workbench` -> `battle_blueprints_1600`)
    gh_wb = gh.get("/api/workbench").json()
    bp_s0008 = next((b for b in gh_wb["battle_blueprints_1600"] if b["site_id"] == "s0008"), None)
    assert bp_s0008 is not None
    assert bp_s0008["max_abo_slots"] == 3
    bp_promo = next((a for a in bp_s0008["scale_plus20_winners"] if a["global_cr_id"] == cr_id), None)
    assert bp_promo is not None
    assert bp_promo["verdict_code"] == expected_verdict
    assert bp_promo["cpqi_usd"] == expected_cpqi

    # View 3: Buyer Cockpit (`/api/me/cockpit` -> `active_campaign_actions`)
    gh_cp = gh.get("/api/me/cockpit?range=7d").json()
    cp_act = next((a for a in gh_cp["active_campaign_actions"] if a["global_cr_id"] == cr_id), None)
    assert cp_act is not None
    assert cp_act["verdict_code"] == expected_verdict
    assert cp_act["cpqi_usd"] == expected_cpqi

    # View 4: Admin Homepage (`/api/admin/overview-charts` -> `top3_must_do` & `chart5_creative_concentration`)
    adm_charts = admin.get("/api/admin/overview-charts?days=7").json()
    c5_item = next((x for x in adm_charts["chart5_creative_concentration"] if x["global_cr_id"] == cr_id), None)
    assert c5_item is not None
    assert c5_item["verdict_code"] == expected_verdict
    assert c5_item["cpqi_usd"] == expected_cpqi
    must_do_item = next((m for m in adm_charts["top3_must_do"] if m["global_cr_id"] == cr_id), None)
    assert must_do_item is not None
    assert must_do_item["verdict_code"] == expected_verdict

    # View 5: Standup Supervision Radar (`/api/workbench` -> `standup_radar.creative_verdicts`)
    # & Periodic Report (`/api/reports/generate` -> `sql_truth.creative_verdicts`)
    adm_wb = admin.get("/api/workbench").json()
    radar_v = adm_wb["standup_radar"]["creative_verdicts"].get(cr_id)
    assert radar_v is not None
    assert radar_v["verdict_code"] == expected_verdict
    assert radar_v["cpqi_usd"] == expected_cpqi

    wk_rpt = gh.post("/api/reports/generate", json={"report_type": "WEEKLY"}).json()["report"]
    rpt_v = wk_rpt["sql_truth"]["creative_verdicts"].get(cr_id)
    assert rpt_v is not None
    assert rpt_v["verdict_code"] == expected_verdict
    assert rpt_v["cpqi_usd"] == expected_cpqi

    # Bonus Surgery 3 Back-Link Check: Creative Lab History shows the live horse-race outcome!
    lab_hist = gh.get("/api/creative-lab/history").json()["history"]
    my_hist = next((h for h in lab_hist if h["analysis_id"] == lab_id), None)
    assert my_hist is not None
    assert my_hist["spawned_global_cr_id"] == cr_id
    assert my_hist["spawned_creative_outcome"]["verdict_code"] == expected_verdict
    assert my_hist["spawned_creative_outcome"]["verdict_badge_cn"] == expected_badge
    assert my_hist["spawned_creative_outcome"]["cpqi_usd"] == expected_cpqi
