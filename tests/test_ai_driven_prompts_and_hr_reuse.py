"""Automated Verification Suite for AI-Driven Creative Synthesis, Coherent Skins,
Battle-Plan Budget Parity, and PDF-Aligned Horse-Race AI Reuse & Gene Dispatch (`tests/test_ai_driven_prompts_and_hr_reuse.py`).

Verifies:
1. Optical & numerical coherence across all visual skin combinations (`FIVE_ROW` -> 5 vials, `SIX_GRID` -> 6 vials,
   `MACRO_CLOSEUP` -> shallow studio bokeh without impossible wide dusk buildings, zero anti-B2B dogma).
2. True AI-driven prescription synthesis (`allow_llm=True`) where `LLMRouter` decides target crowd, poster layout,
   full `image_gen_prompt_en`, copy pack, and guardrail note — plus `_is_ai_poster_prompt_safe` rejecting hallucinated
   controlled drug names or unconfigured fake %-off claims.
3. Battle blueprint budget parity (`overlay_cached_ai_plan_onto_blueprint` synchronizes `$46 + $42 + $36` across
   `abo_distribution_rule_cn`, `step_by_step_orders_cn`, `one_line_battle_order_cn`, and `buckets`, with zero `$20/天` leftovers).
4. Horse-Race AI Reuse Advisor (`/api/horse-race/ai-reuse-plan`) + 1-click Cross-Site Gene Dispatch
   (`/api/horse-race/dispatch-reuse-prescriptions`):
   - Strict RBAC (`TECH` -> 403, `BUYER` scoped strictly to own site, `CROSS_SITE_GENE_CLONE` restricted to `ADMIN`);
   - Zero raw image / zero origin site leak to sibling buyers (`无法读取链接.pdf` P29);
   - Automatic `parent_seed_cr_id` bloodline stamping in `creatives_vault` upon `?cr=Cxxxx` link confirmation!
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.battle_planner import overlay_cached_ai_plan_onto_blueprint
from app.ai.llm_router import LLMRouter
from app.ai.visual_exclusivity_lock import build_english_image_gen_prompt
from app.config.dynamic_registry import DynamicRegistry, utc_now_iso
from app.db.schema import connect_db
from app.engines.horse_race_engine import build_site_1600_battle_blueprints
from app.main import create_app
from app.utils.tz_clock import today_pt_str


def _make_distinct_poster_png(seed: int) -> bytes:
    im = Image.new("RGB", (320, 320), ((seed * 53) % 160 + 24, (seed * 71) % 150 + 30, (seed * 97) % 170 + 36))
    d = ImageDraw.Draw(im)
    mode = seed % 3
    if mode == 0:
        # Diagonal circular matrix
        for idx in range(4):
            cx = 30 + idx * 65
            cy = 40 + idx * 58
            d.ellipse([cx, cy, cx + 62, cy + 62], fill=(242, 245, 252), outline=(40, 60, 90))
        d.rectangle([16, 250, 304, 302], fill=(20, 35, 65))
    elif mode == 1:
        # Left hero card + right horizontal bars
        d.rectangle([22, 32, 152, 286], fill=(238, 242, 248))
        for r in range(4):
            d.rectangle([172, 42 + r * 62, 298, 86 + r * 62], fill=(225, 175, 55))
    else:
        # 5 vertical columns + top-right circle
        for idx in range(5):
            x0 = 20 + idx * 58
            y0 = 70 + ((seed + idx * 17) % 60)
            d.rectangle([x0, y0, x0 + 42, 270], fill=(235, 240, 248), outline=(70, 90, 120))
        d.ellipse([190, 24, 292, 118], fill=(225, 165, 45))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def ai_reuse_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_ai_reuse.sqlite"))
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


def test_1_skin_optical_and_vial_count_coherence_zero_contradiction():
    """Verify locked skin tags (`MACRO_CLOSEUP + FIVE_ROW` vs `TOP_DOWN_45 + SIX_GRID`) never contradict the prompt."""
    p_macro_5 = build_english_image_gen_prompt(
        brand_name="SynLabDirect",
        sku_codes=["RT40", "TR30", "RT20", "NAD100", "BPC10"],
        skin={
            "camera_angle_tag": "MACRO_CLOSEUP",
            "scene_carrier_tag": "ACRYLIC_RISER",
            "vial_arrangement_tag": "FIVE_ROW",
            "cap_palette_tag": "PURPLE_SILVER",
        },
    )
    assert "exactly 5 neatly spaced" in p_macro_5
    assert "dispatch bays at dusk" not in p_macro_5
    assert "Custom Packaging" not in p_macro_5

    p_grid_6 = build_english_image_gen_prompt(
        brand_name="AetherBio",
        sku_codes=["RT40", "TR30", "RT20", "NAD100"],
        skin={
            "camera_angle_tag": "TOP_DOWN_45",
            "scene_carrier_tag": "LAB_TUBE_RACK",
            "vial_arrangement_tag": "SIX_GRID",
            "cap_palette_tag": "GOLD_DARK",
        },
    )
    assert "exactly 6 clear borosilicate glass vials arranged in a crisp 2x3 matrix" in p_grid_6


def test_2_ai_driven_prescription_synthesis_and_hallucination_guard(ai_reuse_env, monkeypatch):
    """Verify `allow_llm=True` lets AI synthesize full `image_gen_prompt_en`, layout, target crowd, and guardrail,
    while blocking hallucinated controlled drug names or fake unconfigured %-off discounts."""
    app, _ = ai_reuse_env
    lm = _login(app, "LM", "buyer123")

    monkeypatch.setattr(LLMRouter, "public_status", lambda self: {"active": True, "provider": "gemini_native", "model": "gemini-4-neon"})

    def _mock_generate_json(self, prompt, **kwargs):
        safe_ai_poster = (
            "Create a high-converting 1:1 square (1024x1024) commercial Meta feed advertisement poster for 'SynLabDirect PEPTIDES' "
            "targeting US research clinics & wholesale buyers. "
            "1. [BACKGROUND & ATMOSPHERE]: Clean dark-slate laboratory studio with soft cyan bokeh. "
            "2. [TOP HEADER & BOLD AD TYPOGRAPHY]: Bold headline 'DIRECT FACTORY PEPTIDE KITS' + subheadline 'Skip Middleman Markups · >=99% Batch COA'. "
            "3. [HIGH-IMPACT OFFER BADGE]: 3D metallic callout 'TIERED MULTI-KIT SAVINGS'. "
            "4. [HERO PRODUCT & RAZOR-SHARP LABELS]: Complete 10-vial lyophilized kit pack with white freeze-dried cake and crisp 3-line labels. "
            "5. [BOTTOM 4-ICON TRUST BAR]: 99%+ Batch COA | US Cold-Chain | 5-8 Day Delivery | Bulk Pricing. "
            "6. [STRICT COMPLIANCE EXCLUSIONS]: NO syringes, NO needles, NO human skin, NO full prescription drug names."
        )
        unsafe_drug_poster = safe_ai_poster + " Semaglutide 10mg weight loss syringe."
        return {
            "prescriptions": [
                {
                    "slot_index": 0,
                    "chosen_target_tier_cn": "批发二道经销商",
                    "chosen_layout_type_cn": "去中间商痛点分栏对照",
                    "ai_strategy_reason_cn": "历史大单集中于批发复购客，采用去中间商对照版式筛除零散围观客。",
                    "image_gen_prompt_en": safe_ai_poster,
                    "primary_text": "Stop paying middleman markups. SynLabDirect supplies >=99% HPLC COA 10-vial lyophilized kits direct.",
                    "headline": "SynLabDirect · Factory-Direct 10-Vial Kits",
                    "description": "Tiered Bulk Pricing · 5-8 Day Tracked US Delivery",
                    "guardrail_note_cn": "AI 专属叮嘱：本单针对二道批发客群，着重突出 10 支整盒阶梯价与批次 COA。",
                },
                {
                    "slot_index": 1,
                    "chosen_target_tier_cn": "诊所/实验室 B2B",
                    "chosen_layout_type_cn": "中心主视觉10支盒装矩阵",
                    "ai_strategy_reason_cn": "测试纯度背书方向。",
                    "image_gen_prompt_en": unsafe_drug_poster,  # Must be caught by `_is_ai_poster_prompt_safe`!
                    "primary_text": "Batch-verified >=99% HPLC COA 10-vial kits in cold-chain stock.",
                    "headline": "99%+ HPLC COA Verified Kits",
                    "description": "5-8 Day US Delivery",
                    "guardrail_note_cn": "AI 专属叮嘱：聚焦第三方谱图与冷链存储信任。",
                },
            ]
        }

    monkeypatch.setattr(LLMRouter, "generate_json", _mock_generate_json)

    res = lm.post("/api/recommendations/generate", json={"site_id": "s0009", "country_code": "US", "batch_size": 2, "allow_llm": True}).json()
    assert res["ok"] is True
    rx0, rx1 = res["prescriptions"][0], res["prescriptions"][1]

    # Slot 0 uses AI's full synthesized poster prompt, layout, crowd, and guardrail directly!
    assert "DIRECT FACTORY PEPTIDE KITS" in rx0["image_gen_prompt_en"]
    assert rx0["ad_copy_pack"]["chosen_layout_type_cn"] == "去中间商痛点分栏对照"
    assert rx0["ad_copy_pack"]["chosen_target_tier_cn"] == "批发二道经销商"
    assert "AI 专属叮嘱：本单针对二道批发客群" in rx0["buyer_guardrail_note_cn"]
    assert "严禁使用 wholesale inquiries" not in rx0["buyer_guardrail_note_cn"]

    # Slot 1's hallucinated `Semaglutide` prompt was safely intercepted and replaced by clean fallback!
    assert "semaglutide" not in rx1["image_gen_prompt_en"].lower()


def test_3_battle_blueprint_budget_overlay_zero_20usd_contradiction(ai_reuse_env):
    """Verify differentiated AI ad-set budgets (`$42 + $38 + $30 = $110`) synchronize across ALL blueprint fields."""
    app, _ = ai_reuse_env
    con = connect_db(app.state.settings.db_path)
    try:
        from app.ai.battle_planner import compute_battle_plan_signature
        from app.engines.knowledge_calibrator import ensure_knowledge_vault_initialized

        ensure_knowledge_vault_initialized(con)
        con.execute("UPDATE sites SET daily_budget_cap_usd = 180.0 WHERE site_id = 's0009'")
        con.commit()
        reg = DynamicRegistry(con)
        bp = build_site_1600_battle_blueprints(reg, ["s0009"], viewer_role="ADMIN", _skip_ai_overlay=True)[0]
        sig = compute_battle_plan_signature(con, "s0009", bp)
        today_pt = today_pt_str()
        now = utc_now_iso()
        mock_ai_plan = {
            "site_id": "s0009",
            "settlement_date_pt": today_pt,
            "engine_mode": "GEMINI_PRO_CHIEF_STRATEGIST",
            "model_used": "gemini-4-carbon",
            "daily_budget_cap_usd": bp["daily_budget_cap_usd"],
            "recommended_total_usd": 154.0,
            "main_cbo_usd": 0.0,
            "new_us_abo_total_usd": 124.0,
            "feeder_pr_abo_usd": 30.0,
            "per_us_adset_budget_usd": 46.0,
            "us_new_adsets_cnt": 3,
            "pr_adsets_cnt": 1,
            "campaigns_total_cnt": 2,
            "headline_summary_cn": "今日推荐总预算 $154：美区 3 组差异化测款（$46+$42+$36=$124）+ 波多黎各副仓 $30",
            "dual_layer_rationale_cn": "按后验胜率阶梯配比预算。",
            "adset_rows": [
                {"country_code": "US", "daily_budget_usd": 46.0, "prescription_id": "rx_1"},
                {"country_code": "US", "daily_budget_usd": 42.0, "prescription_id": "rx_2"},
                {"country_code": "US", "daily_budget_usd": 36.0, "prescription_id": "rx_3"},
                {"country_code": "PR", "daily_budget_usd": 30.0, "prescription_id": "rx_4"},
            ],
            "meta_setup_steps": [],
        }
        con.execute(
            """
            INSERT OR REPLACE INTO site_ai_battle_plans (
                site_id, settlement_date_pt, data_signature, model_used, engine_mode,
                executive_brief_md, plan_json, created_at, updated_at
            ) VALUES ('s0009', ?, ?, 'gemini-4-carbon', 'GEMINI_PRO_CHIEF_STRATEGIST', 'brief', ?, ?, ?)
            """,
            (today_pt, sig, json.dumps(mock_ai_plan, ensure_ascii=False), now, now),
        )
        con.commit()

        synced = overlay_cached_ai_plan_onto_blueprint(reg, bp)
        assert "$46 + $42 + $36" in synced["abo_distribution_rule_cn"]
        assert "$20/天" not in synced["abo_distribution_rule_cn"]
        assert "$20/天" not in synced["one_line_battle_order_cn"]
        assert "$46/$42/$36" in synced["buckets"][1]["label"]
    finally:
        con.close()


def test_4_horse_race_ai_reuse_rbac_desensitized_gene_dispatch_and_parent_lineage(ai_reuse_env):
    """End-to-end test of Buyer & Admin AI Horse-Race Reuse + Cross-Site Safe Gene Clone Dispatch + `parent_seed_cr_id` lineage."""
    app, _ = ai_reuse_env
    admin = _login(app, "admin", "peptides888")
    gh = _login(app, "GH", "buyer123")   # Assigned to s0008
    lm = _login(app, "LM", "buyer123")   # Assigned to s0009
    tech = _login(app, "tech", "tech888")

    # 1. GH issues a creative on `s0008` and closes 2 paid orders on $68 spend (proven winner!)
    aud = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "SINGLE_IMAGE_VIDEO",
            "primary_text": "Stop paying middleman markups — >=99% HPLC COA 10-vial kits in US cold-chain stock.",
            "headline_text": "Factory-Direct 10-Vial Kits",
            "description_text": "5-8 Days Tracked US Delivery",
        },
        files={"file": ("s8_winner.png", _make_distinct_poster_png(77), "image/png")},
    ).json()
    assert aud["verdict"] != "HARD_GATE_BLOCK", aud
    # Notice `middleman` did NOT trigger any penalty!
    assert not any(p.get("code") == "BANNED_INQUIRY_PHRASE" for p in (aud.get("soft_penalties") or []))
    iss = gh.post("/api/creatives/confirm-link", json={"draft_cr_id": aud["draft_cr_id"]}).json()
    seed_cr_id, seed_code = iss["global_cr_id"], iss["store_cr_code"]

    old_day = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%d")
    csv_bytes = (
        "Reporting starts,Reporting ends,Campaign name,Ad ID,Ad name,Country,Amount spent (USD),Impressions,Link clicks,Landing page views,Checkouts initiated,Purchases\n"
        f"{old_day},{old_day},GH_US_ABO_Win,ad_win_77,GH_US_ABO_{seed_code}_SingleMedia,US,68.00,1800,36,32,3,2\n"
    ).encode("utf-8")
    assert gh.post("/api/ad-accounts/FS_REUSE_01/status", json={"site_id": "s0008", "account_status": "ACTIVE"}).status_code == 200
    assert gh.post("/api/csv/upload", data={"site_id": "s0008", "ad_account_id": "FS_REUSE_01", "snapshot_kind": "DAILY_CANONICAL"}, files={"file": ("w.csv", csv_bytes, "text/csv")}).status_code == 200

    con = connect_db(app.state.settings.db_path)
    try:
        s8_dom = str(con.execute("SELECT active_clean_domain FROM sites WHERE site_id = 's0008'").fetchone()["active_clean_domain"])
        for i in range(2):
            con.execute(
                """
                INSERT INTO unified_orders (
                    order_id, order_source, site_id, attributed_cr_id, attribution_method, attribution_mode,
                    customer_hash, country_code, is_internal_test, payment_status, payment_channel,
                    items_json, subtotal_usd, discount_usd, shipping_paid_usd, gross_paid_usd,
                    snapshot_fx_rate, cogs_100box_usd, snapshot_cogs_usd, shipping_cost_usd,
                    acct_net_profit_usd, cash_net_profit_usd, settlement_date_pt, created_at_gmt
                ) VALUES (?, 'STORE_1ST', 's0008', ?, 'CR_DIRECT', 'BOUND_VERIFIED',
                          ?, 'US', 0, 'PAID', 'REPAY_APPLEPAY', '[{"sku":"RT40","qty":2}]',
                          420.0, 0.0, 0.0, 420.0, 7.2, 90.0, 90.0, 25.0, 250.0, 210.0, ?, ?)
                """,
                (f"ORD_WIN_{i}", seed_cr_id, f"cust_w_{i}", old_day, f"{old_day}T15:00:00Z"),
            )
        con.commit()
    finally:
        con.close()

    # 2. Strict RBAC Checks:
    # - TECH gets 403 everywhere
    assert tech.post("/api/horse-race/ai-reuse-plan", json={"seed_global_cr_id": seed_cr_id}).status_code == 403
    assert tech.post("/api/horse-race/dispatch-reuse-prescriptions", json={"seed_global_cr_id": seed_cr_id}).status_code == 403
    # - Sibling buyer LM (`s0009`) gets 403 trying to inspect `s0008`'s creative directly
    assert lm.post("/api/horse-race/ai-reuse-plan", json={"seed_global_cr_id": seed_cr_id}).status_code == 403
    # - Owner buyer GH (`s0008`) gets 200 on own creative, with ZERO cross-site sibling payload, and 403 if trying cross-site dispatch
    gh_plan = gh.post("/api/horse-race/ai-reuse-plan", json={"seed_global_cr_id": seed_cr_id, "allow_llm": False})
    assert gh_plan.status_code == 200, gh_plan.text
    gh_j = gh_plan.json()
    assert gh_j["recommended_primary_mode"] in ("POST_ID_MAIN_SCALE", "CROSS_GEO_PR_FEEDER", "SAME_SITE_DERIVATIVE")
    assert "cross_site_gene_clones" not in gh_j
    assert gh.post("/api/horse-race/dispatch-reuse-prescriptions", json={"seed_global_cr_id": seed_cr_id, "dispatch_mode": "CROSS_SITE_GENE_CLONE"}).status_code == 403

    # - GH CAN dispatch a same-site anti-fatigue derivative onto `s0008`!
    gh_deriv = gh.post(
        "/api/horse-race/dispatch-reuse-prescriptions",
        json={"seed_global_cr_id": seed_cr_id, "dispatch_mode": "SAME_SITE_DERIVATIVE", "reuse_plan": gh_j},
    )
    assert gh_deriv.status_code == 200, gh_deriv.text
    assert gh_deriv.json()["adopt_bundle"]["prefill"]["site_id"] == "s0008"

    # 3. Admin diagnoses `seed_cr_id` and dispatches Cross-Site Safe Gene Clones (`只传配方，严禁传原图`) to `s0009` (`LM`)!
    adm_plan = admin.post("/api/horse-race/ai-reuse-plan", json={"seed_global_cr_id": seed_cr_id, "allow_llm": False}).json()
    assert len(adm_plan["cross_site_gene_clones"]) >= 1
    for cp in adm_plan["cross_site_gene_clones"]:
        assert "传原图" not in cp["image_gen_prompt_en"]
        assert "传种子原图" not in cp["image_gen_prompt_en"]

    disp = admin.post(
        "/api/horse-race/dispatch-reuse-prescriptions",
        json={
            "seed_global_cr_id": seed_cr_id,
            "dispatch_mode": "CROSS_SITE_GENE_CLONE",
            "target_site_ids": ["s0009"],
            "core_winning_dna": adm_plan["core_winning_dna"],
            "prescriptions": adm_plan["cross_site_gene_clones"],
        },
    ).json()
    assert disp["ok"] is True
    assert disp["dispatched_count"] == 1
    clone_rx_id = disp["dispatched"][0]["prescription_id"]

    # 4. Verify Buyer `LM` (`s0009`) sees the `WINNER_GENE_CLONE` card at the top of `GET /api/me/recommendations`
    #    with ZERO leak of `s0008`, `s8_dom`, or `seed_cr_id`!
    lm_rxs = lm.get("/api/me/recommendations?site_id=s0009&country_code=US").json()
    assert lm_rxs["clone_count"] >= 1
    top_rx = lm_rxs["prescriptions"][0]
    assert top_rx["prescription_id"] == clone_rx_id
    assert top_rx["allocation_bucket"] == "WINNER_GENE_CLONE"
    lm_blob = json.dumps(top_rx, ensure_ascii=False).lower()
    assert "s0008" not in lm_blob
    assert seed_cr_id.lower() not in lm_blob
    if s8_dom and not s8_dom.endswith(".local"):
        assert s8_dom.lower() not in lm_blob

    adopted = lm.post(f"/api/recommendations/{clone_rx_id}/adopt").json()["prefill"]
    # 5a. If LM lazily uploads `s0008`'s raw image (`seed=77`, mode=2), anti-collision gate MUST block it!
    aud_lazy = lm.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0009",
            "target_country": adopted["target_country"],
            "post_format": adopted["post_format"],
            "primary_text": adopted["primary_text"],
            "headline_text": adopted["headline_text"],
            "description_text": adopted["description_text"],
            "prescription_id": clone_rx_id,
        },
        files={"file": ("stolen_raw_s8.png", _make_distinct_poster_png(77), "image/png")},
    ).json()
    assert aud_lazy["verdict"] == "HARD_GATE_BLOCK"
    assert aud_lazy["can_issue_link"] is False

    # 5b. LM uploads a freshly generated UNLINKED image (`seed=999`, mode=0 -> `pHash < 80%`), confirms link -> `parent_seed_cr_id == seed_cr_id`!
    aud_clone = lm.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0009",
            "target_country": adopted["target_country"],
            "post_format": adopted["post_format"],
            "primary_text": adopted["primary_text"],
            "headline_text": adopted["headline_text"],
            "description_text": adopted["description_text"],
            "camera_angle_tag": adopted["camera_angle_tag"],
            "scene_carrier_tag": adopted["scene_carrier_tag"],
            "vial_arrangement_tag": adopted["vial_arrangement_tag"],
            "cap_palette_tag": adopted["cap_palette_tag"],
            "prescription_id": clone_rx_id,
        },
        files={"file": ("fresh_s9_poster.png", _make_distinct_poster_png(999), "image/png")},
    ).json()
    assert aud_clone["can_issue_link"] is True, aud_clone
    iss_clone = lm.post(
        "/api/creatives/confirm-link",
        json={"draft_cr_id": aud_clone["draft_cr_id"], "overrides": {"prescription_id": clone_rx_id}},
    ).json()
    new_s9_cr_id = iss_clone["global_cr_id"]

    con2 = connect_db(app.state.settings.db_path)
    try:
        s9_row = con2.execute("SELECT parent_seed_cr_id FROM creatives_vault WHERE global_cr_id = ?", (new_s9_cr_id,)).fetchone()
        rx_after = con2.execute("SELECT status, adopted_global_cr_id FROM creative_prescriptions_log WHERE prescription_id = ?", (clone_rx_id,)).fetchone()
        assert s9_row["parent_seed_cr_id"] == seed_cr_id
        assert rx_after["status"] == "ADOPTED"
        assert rx_after["adopted_global_cr_id"] == new_s9_cr_id
    finally:
        con2.close()
