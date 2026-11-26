"""Unit & integration tests for Cross-Site Ad Copy Anti-Homogenization Engine (`app/ai/copy_diversifier.py`)."""
from __future__ import annotations

import io
import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from app.ai.compliance_scanner import INSTALLMENT_BNPL_RE, URL_OR_DOMAIN_RE, collect_all_site_domains
from app.ai.copy_diversifier import (
    COPY_ANGLE_POOL,
    audit_generated_copies_for_homogenization,
    build_diverse_fallback_prescriptions,
    collect_recent_copy_memory,
    select_diverse_angle_trio,
)
from app.ai.pre_launch_gate import generate_companion_copy_for_creative
from app.db.schema import connect_db
from app.main import create_app


def _make_png(seed: int) -> bytes:
    img = Image.new("RGB", (64, 64), ((seed * 37) % 255, (seed * 73) % 255, (seed * 19) % 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_all_12_fallback_angles_en_and_es_are_clean_and_distinct():
    """Every single one of the 12 EN + 12 ES fallback templates must be distinct,
    have ZERO domains/URLs, ZERO BNPL/installment terms, and Group A must have >= 3 paragraphs."""
    fake_domains = ["dalhoben.com", "sarnovea.com", "lumornea.com", "korgavex.com"]
    for lang_tag, cc in (("英文", "US"), ("西语", "PR")):
        seen_openers: set[str] = set()
        seen_headlines: set[str] = set()
        for angle in COPY_ANGLE_POOL:
            items = build_diverse_fallback_prescriptions(
                brand="VialCove",
                skus=["RT40", "GHK50", "NAD100"],
                lang_tag=lang_tag,
                selected_trio=[angle],
                target_country=cc,
                site_domains=fake_domains,
            )
            assert len(items) == 1
            it = items[0]
            assert it["style_code"] == angle["style_code"]
            pt, hl, ds = it["primary_text"], it["headline_text"], it["description_text"]
            for field_val in (pt, hl, ds):
                assert not URL_OR_DOMAIN_RE.search(field_val), f"Domain leaked in {lang_tag}/{angle['style_code']}: {field_val}"
                assert not INSTALLMENT_BNPL_RE.search(field_val), f"BNPL leaked in {lang_tag}/{angle['style_code']}: {field_val}"
            if angle["group"] == "A":
                paras = [p for p in pt.split("\n\n") if p.strip()]
                assert len(paras) >= 3, f"Group A angle {angle['style_code']} ({lang_tag}) has <3 paragraphs"
            opener = pt.splitlines()[0].strip().lower()
            assert opener not in seen_openers, f"Duplicate fallback opener in {lang_tag}: {opener}"
            assert hl.strip().lower() not in seen_headlines, f"Duplicate fallback headline in {lang_tag}: {hl}"
            seen_openers.add(opener)
            seen_headlines.add(hl.strip().lower())


def test_cross_site_memory_rotates_angles_and_flags_cliches_and_collisions(tmp_path: Path, monkeypatch):
    """2.A: Memory collects previous-self + same-site + cross-site copies, rotates angles away from used ones,
    and flags cliché/opener collisions accurately."""
    db_path = tmp_path / "data" / "diversify_mem.sqlite"
    monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ADBRAIN_DB_PATH", str(db_path))
    monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
    monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
    monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
    monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
    monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
    monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    app = create_app()
    with TestClient(app):
        pass
    con = connect_db(db_path)
    try:
        # Insert 1 same-site creative and 1 peer-site creative with saved copy_suggestions
        con.execute(
            """
            INSERT INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, file_path, file_md5,
                primary_text, headline_text, description_text,
                hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value, ai_audit_json, created_at
            ) VALUES
            ('s0008_C0001', 's0008', 'C0001', 'US', 'STATIC_IMAGE', 'x1.png', 'md5a', '', '', '', 'price', '单图', 'price', '英文', 'CATEGORY', 'bestselling', ?, '2026-11-26T10:00:00Z'),
            ('s0006_C0001', 's0006', 'C0001', 'US', 'STATIC_IMAGE', 'x2.png', 'md5b', '', '', '', 'lab', '单图', 'purity', '英文', 'CATEGORY', 'bestselling', ?, '2026-11-26T10:05:00Z')
            """,
            (
                json.dumps({
                    "copy_suggestions": [{
                        "style_code": "COST_MATH_BREAKDOWN",
                        "angle": "精算对比",
                        "headline_text": "Per-Vial Tier Math · RT40 & TR30",
                        "primary_text": "Run the per-vial math before your next RT40 restock: stepping up cuts unit cost.\n\nDetails here.",
                        "description_text": "Published Volume Breaks",
                    }]
                }),
                json.dumps({
                    "copy_suggestions": [{
                        "style_code": "COA_BATCH_PROOF",
                        "angle": "批次溯源",
                        "headline_text": "Lot-Matched >=99% HPLC COA · NAD100",
                        "primary_text": "Verify the analytical sheet before placing your NAD100 order.\n\nBatch checked.",
                        "description_text": "Verified Inventory",
                    }]
                }),
            ),
        )
        con.commit()

        mem = collect_recent_copy_memory(
            con,
            site_id="s0008",
            exclude_global_cr_id="s0008_C0002",
            previous_copies=[{
                "style_code": "VISUAL_ANCHOR_DEEPDIVE",
                "headline_text": "Closer Look at RT20",
                "primary_text": "Closer look at RT20 lyophilized lineup.",
            }],
        )
        assert len(mem["previous_self"]) == 1
        assert len(mem["same_site"]) == 1
        assert len(mem["cross_site"]) == 1
        assert "VISUAL_ANCHOR_DEEPDIVE" in mem["avoid_self_styles"]

        trio = select_diverse_angle_trio(
            seed_key="s0008_C0002:regen1",
            hook_tag="price",
            selling_point_tag="purity",
            memory=mem,
        )
        assert len(trio) == 3
        assert len({a["style_code"] for a in trio}) == 3
        assert trio[0]["style_code"] != "VISUAL_ANCHOR_DEEPDIVE"  # rotated away from previous self!

        # Cliché & cross-site collision detection
        bad_draft = [
            {
                "style_code": "COST_MATH_BREAKDOWN",
                "angle": "A",
                "headline_text": "Factory-Direct RT Series",
                "primary_text": "Stop paying 300% middleman markups on your lab supplies.",
                "description_text": "Direct",
            },
            {
                "style_code": "COA_BATCH_PROOF",
                "angle": "B",
                "headline_text": "Lot-Matched >=99% HPLC COA · NAD100",
                "primary_text": "Verify the analytical sheet before placing your NAD100 order today.",
                "description_text": "Verified",
            },
        ]
        audit = audit_generated_copies_for_homogenization(bad_draft, mem)
        assert audit["needs_rewrite"] is True
        assert len(audit["flagged"]) == 2
    finally:
        con.close()


def test_companion_copy_regen_triggers_dedup_rewrite_and_passes_direction_hint(tmp_path: Path, monkeypatch):
    """End-to-end test:
    1) Live LLM returning cliché/cloned copy triggers 1 targeted rewrite pass -> clean diversified output saved.
    2) `direction_hint` is passed cleanly through `/api/creatives/{site_id}/{cr_code}/generate-copy` & persisted."""
    db_path = tmp_path / "data" / "ad_brain_div.sqlite"
    monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ADBRAIN_DB_PATH", str(db_path))
    monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
    monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
    monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
    monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
    monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
    monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    app = create_app()
    settings = app.state.settings
    with TestClient(app) as client:
        con = connect_db(settings.db_path)
        try:
            img_rel = "imported_from_csv"
            con.execute(
                """
                INSERT OR REPLACE INTO creatives_vault (
                    global_cr_id, site_id, store_cr_code, target_country, media_type, file_path, file_md5,
                    primary_text, headline_text, description_text,
                    hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value, lifecycle_state, created_at
                ) VALUES (
                    's0008_C0099', 's0008', 'C0099', 'US', 'STATIC_IMAGE', ?, 'md5c0099',
                    '', '', '',
                    'price', '单图', 'price', '英文', 'CATEGORY', 'bestselling', 'ACTIVE', '2026-11-26T12:00:00Z'
                )
                """,
                (img_rel,),
            )
            con.commit()

            prompts_seen: list[str] = []

            def _fake_generate_json(self, prompt, **kwargs):
                prompts_seen.append(prompt)
                if len(prompts_seen) == 1:
                    return {
                        "visual_anchor_cn": "GHK50 蓝色铝盖 10支装吸塑盒实拍",
                        "copy_suggestions": [
                            {
                                "style_code": "COST_MATH_BREAKDOWN",
                                "style_badge": "精算对比·账单拆解体",
                                "angle": "精算对比",
                                "primary_text": "Stop paying 300% middleman markups on your lab supplies.",
                                "headline_text": "Factory-Direct Pricing",
                                "description_text": "Fast US Delivery",
                            },
                            {
                                "style_code": "COA_BATCH_PROOF",
                                "style_badge": "批次溯源·质检铁证体",
                                "angle": "质检铁证",
                                "primary_text": "Every GHK50 vial ships with a lot-matched >=99% HPLC report you can inspect first.",
                                "headline_text": "GHK50 Batch HPLC Verification",
                                "description_text": "Lot-Matched Documentation",
                            },
                            {
                                "style_code": "SPEC_GRID_MICRO",
                                "style_badge": "极简规格·行家暗号体",
                                "angle": "极简规格",
                                "primary_text": "GHK50 · 10-vial tray · >=99% HPLC · tracked US dispatch.",
                                "headline_text": "GHK50 Blue-Cap 10-Pack",
                                "description_text": "VialCove Active Stock",
                            },
                        ],
                    }
                return {
                    "visual_anchor_cn": "GHK50 蓝色铝盖 10支装吸塑盒实拍",
                    "copy_suggestions": [
                        {
                            "style_code": "COST_MATH_BREAKDOWN",
                            "style_badge": "精算对比·账单拆解体",
                            "angle": "精算对比（GHK50 诊所整盒拿货账）",
                            "primary_text": "Compare single-vial replenishment against a 10-vial GHK50 clinic box.\n\nVialCove posts every multi-box tier upfront with lot-matched >=99% HPLC sheets and no quote delays.\n\nTap 'Shop Now' below to review live GHK50 clinic tiers.",
                            "headline_text": "GHK50 10-Vial Clinic Box Math",
                            "description_text": "Published Clinic Tiers · Card & Apple Pay",
                        },
                        {
                            "style_code": "COA_BATCH_PROOF",
                            "style_badge": "批次溯源·质检铁证体",
                            "angle": "批次溯源（GHK50 先查批次报告）",
                            "primary_text": "Every blue-cap GHK50 lot clears independent >=99% HPLC verification before packing.\n\nInspect the exact batch report and ship in thermal-protected trays — tap 'Shop Now' below.",
                            "headline_text": "Inspect GHK50 Lot COA First",
                            "description_text": ">=99% HPLC Verified · 5-8d US Tracked",
                        },
                        {
                            "style_code": "SPEC_GRID_MICRO",
                            "style_badge": "极简规格·行家暗号体",
                            "angle": "极简规格（GHK50 诊所补货短句）",
                            "primary_text": "GHK50 (50mg) · 10-vial clinic box.\nLot COA >=99% | Live multi-box tiers | 5-8d tracked.\nTap 'Shop Now' below.",
                            "headline_text": "GHK50 · 10-Vial Clinic Stock",
                            "description_text": "VialCove Direct · Verified Lots",
                        },
                    ],
                }

            with (
                patch("app.ai.pre_launch_gate.LLMRouter.public_status", return_value={"active": True, "engine_mode": "GEMINI_NATIVE_LIVE", "model": "gemini-4-carbon"}),
                patch("app.ai.pre_launch_gate.LLMRouter.generate_json", _fake_generate_json),
            ):
                res = generate_companion_copy_for_creative(
                    settings,
                    con,
                    site_id="s0008",
                    cr_code="C0099",
                    allow_llm=True,
                    direction_hint="偏向诊所整盒批发补货",
                )

            assert res["ok"] is True
            assert len(prompts_seen) == 2
            assert "偏向诊所整盒批发补货" in prompts_seen[0]
            assert "紧急纠偏重写要求" in prompts_seen[1]
            assert res["diversity_audit"]["rewritten"] is True
            assert res["visual_anchor_cn"] == "GHK50 蓝色铝盖 10支装吸塑盒实拍"
            assert res["direction_hint"] == "偏向诊所整盒批发补货"
            assert len(res["companion_copies"]) == 3
            assert "middleman markups" not in res["companion_copies"][0]["primary_text"].lower()
            assert len({c["style_code"] for c in res["companion_copies"]}) == 3

            login_r = client.post("/api/auth/login", json={"username": "GH", "password": "buyer123"})
            assert login_r.status_code == 200
            wb1 = client.get("/api/workbench").json()
            cv1 = next(x for x in wb1["creatives_vault"] if x["global_cr_id"] == "s0008_C0099")
            assert cv1["companion_visual_anchor"] == "GHK50 蓝色铝盖 10支装吸塑盒实拍"
            assert cv1["companion_direction_hint"] == "偏向诊所整盒批发补货"
            assert all(c.get("style_badge") for c in cv1["companion_copies"])

            http_r = client.post(
                "/api/creatives/s0008/C0099/generate-copy",
                json={"allow_llm": False, "direction_hint": "全用3行极短句"},
            )
            assert http_r.status_code == 200, http_r.text
            hj = http_r.json()
            assert hj["ok"] is True
            assert hj["direction_hint"] == "全用3行极短句"
            assert len(hj["companion_copies"]) == 3
            assert len({c["style_code"] for c in hj["companion_copies"]}) == 3
            wb2 = client.get("/api/workbench").json()
            cv2 = next(x for x in wb2["creatives_vault"] if x["global_cr_id"] == "s0008_C0099")
            assert cv2["companion_direction_hint"] == "全用3行极短句"
            assert all(c.get("style_badge") for c in cv2["companion_copies"])
        finally:
            con.close()


def test_prechecked_upload_skips_duplicate_llm_while_unprechecked_still_runs_llm(tmp_path: Path, monkeypatch):
    """If buyer already ran precheck on the same image MD5, `POST /api/creatives/pre-audit` skips duplicate LLM reasoning;
    if buyer did NOT run precheck (or swapped the file after precheck), it runs normal LLM audit."""
    db_path = tmp_path / "data" / "ad_brain_fasttrack.sqlite"
    monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ADBRAIN_DB_PATH", str(db_path))
    monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
    monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
    monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
    monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
    monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
    monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    app = create_app(tmp_path)
    llm_calls: list[str] = []

    def _counting_llm(self, prompt, **kwargs):
        llm_calls.append(prompt[:40])
        return {"hard_gate_violations": [], "visual_qa_points": ["ok"], "visual_anchor_cn": "RT40 10支装实拍"}

    with (
        patch("app.ai.pre_launch_gate.LLMRouter.public_status", return_value={"active": True, "engine_mode": "GEMINI_NATIVE_LIVE", "model": "gemini-4-carbon"}),
        patch("app.ai.pre_launch_gate.LLMRouter.generate_json", _counting_llm),
        TestClient(app) as client,
    ):
        assert client.post("/api/auth/login", json={"username": "GH", "password": "buyer123"}).status_code == 200
        img_a = _make_png(121)
        img_b = _make_png(122)

        # 1. Run precheck on img_a -> returns file_md5 (1 LLM call)
        pc_r = client.post(
            "/api/creatives/precheck",
            data={"site_id": "s0008", "target_country": "US", "landing_type": "CATEGORY", "landing_value": "bestselling", "allow_llm": "1"},
            files={"file": ("img_a.png", img_a, "image/png")},
        )
        assert pc_r.status_code == 200, pc_r.text
        pc_j = pc_r.json()
        assert pc_j["file_md5"]
        assert len(llm_calls) == 1

        # 2. Submit pre-audit for SAME img_a with precheck_verified_md5 -> ZERO duplicate LLM calls!
        pa_fast = client.post(
            "/api/creatives/pre-audit",
            data={
                "site_id": "s0008",
                "target_country": "US",
                "auto_issue": "1",
                "force_issue": "1",
                "precheck_verified_md5": pc_j["file_md5"],
                "precheck_visual_anchor_cn": pc_j["visual_anchor_cn"],
                "precheck_copy_suggestions_json": json.dumps(pc_j["copy_suggestions"], ensure_ascii=False),
            },
            files={"file": ("img_a.png", img_a, "image/png")},
        )
        assert pa_fast.status_code == 200, pa_fast.text
        assert pa_fast.json()["precheck_reused"] is True
        assert pa_fast.json().get("issued_result", {}).get("store_cr_code")
        assert len(llm_calls) == 1  # Still 1 — duplicate LLM completely skipped!

        # 3. Submit pre-audit for DIFFERENT img_b (swapped file / un-prechecked) -> runs normal LLM audit!
        pa_full = client.post(
            "/api/creatives/pre-audit",
            data={
                "site_id": "s0008",
                "target_country": "US",
                "auto_issue": "1",
                "force_issue": "1",
                "precheck_verified_md5": pc_j["file_md5"],  # stale MD5 from img_a!
            },
            files={"file": ("img_b.png", img_b, "image/png")},
        )
        assert pa_full.status_code == 200, pa_full.text
        assert pa_full.json()["precheck_reused"] is False
        assert len(llm_calls) == 2  # Ran full LLM audit on new image!
