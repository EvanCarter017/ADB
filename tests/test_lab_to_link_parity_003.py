"""Regression & Parity Test Suite for Plan 003 (`tests/test_lab_to_link_parity_003.py`).

Verifies:
1. Unissued pre-audit drafts store `lifecycle_state = 'DRAFT'`, never appear in `/api/workbench` `creatives_vault`,
   allow re-running `POST /api/creatives/pre-audit` with edited copy before link confirmation without self-blocking,
   transition to `TESTING_ABO` (cleaning up stale unissued `DRAFT` rows) on `confirm-link`, and block subsequent
   re-uploads of that issued creative on the same site as `DUPLICATE_VAULT_CREATIVE`.
2. `POST /api/creative-lab/analyze` and `POST /api/creatives/pre-audit` share one deterministic compliance + pHash
   scanner (`50% OFF`, `注射器`, `TRZ30`, cross-site pHash collision with empty cross-site `thumbnail_url`).
3. `inferred_l1` and `prefill_for_link_page` emit 100% canonical `L1_*` and `StoreLinkAPIClient` enum values,
   and `app/static/app.js` preserves `l1_product_line`, `l1_offer_structure`, and `l1_target_tier`.
"""
from __future__ import annotations

import io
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
from app.engines.horse_race_engine import (
    L1_OFFER_STRUCTURES,
    L1_PRODUCT_LINES,
    L1_TARGET_TIERS,
)
from app.integrations.store_link_api import StoreLinkAPIClient
from app.main import create_app


def _make_distinct_png(seed: int) -> bytes:
    im = Image.new("RGB", (320, 320), ((seed * 47) % 180 + 20, (seed * 71) % 160 + 35, (seed * 97) % 170 + 40))
    draw = ImageDraw.Draw(im)
    for gy in range(4):
        for gx in range(4):
            if ((gx * 5 + gy * 3 + seed) % 3) == 0:
                draw.rectangle([gx * 76 + 8, gy * 76 + 8, gx * 76 + 66, gy * 76 + 66], fill=(240, 246, 252))
    draw.ellipse([42 + (seed * 19) % 88, 56, 226, 240], fill=((seed * 107) % 200 + 25, 100, 165))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def parity_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_parity_003.sqlite"))
        monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
        monkeypatch.setenv("ADBRAIN_INTEL_MEDIA_DIR", str(tmp_path / "data" / "intel_media"))
        monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
        monkeypatch.setenv("ADBRAIN_LLM_CONFIG", str(tmp_path / "config" / "ai.local.json"))
        monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
        monkeypatch.setenv("SEED_DEMO_RECORDS", "1")
        app = create_app(tmp_path)
        with TestClient(app) as _:
            yield app, tmp_path


def _login(app, username: str, password: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


def test_1_pre_audit_draft_reaudit_workbench_filter_and_post_issue_block(parity_env):
    app, _ = parity_env
    gh = _login(app, "GH", "buyer123")
    admin = _login(app, "admin", "peptides888")

    img_bytes = _make_distinct_png(901)

    # 1st pre-audit with clean image & copy
    r1 = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "HPLC >=99% Batch COA Verified (RT40 10-Vial Kits). Shop online with pricing on our website.",
            "headline_text": "PureLyo · RT40 Kits v1",
            "description_text": "Cold Storage · 5-8 Days US Delivery",
            "page_name_used": "PureLyo Official Lab",
        },
        files={"file": ("kit_v1.png", img_bytes, "image/png")},
    )
    assert r1.status_code == 200, r1.text
    aud1 = r1.json()
    assert aud1["can_issue_link"] is True
    assert aud1["verdict"] in ("PASS_CLEAN", "PASS_ADVISORY")
    draft1_id = aud1["draft_cr_id"]
    assert draft1_id.startswith("DRAFT_s0008_")

    con = connect_db(app.state.settings.db_path)
    try:
        row1 = con.execute(
            "SELECT lifecycle_state, store_cr_code FROM creatives_vault WHERE global_cr_id = ?",
            (draft1_id,),
        ).fetchone()
        assert row1 is not None
        assert row1["lifecycle_state"] == "DRAFT"
        assert row1["store_cr_code"] is None
    finally:
        con.close()

    # 2nd pre-audit immediately with the SAME image (tweaking headline_text) before issuing a link
    r2 = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "HPLC >=99% Batch COA Verified (RT40 10-Vial Kits). Shop online with pricing on our website.",
            "headline_text": "PureLyo · RT40 10-Vial Kits · Direct Online v2",
            "description_text": "Cold Storage · 5-8 Days US Delivery",
            "page_name_used": "PureLyo Official Lab",
        },
        files={"file": ("kit_v2.png", img_bytes, "image/png")},
    )
    assert r2.status_code == 200, r2.text
    aud2 = r2.json()
    assert aud2["can_issue_link"] is True, aud2
    assert not any(v["code"] == "DUPLICATE_VAULT_CREATIVE" for v in aud2["hard_gate_violations"])
    draft2_id = aud2["draft_cr_id"]
    assert draft2_id != draft1_id

    # `/api/workbench` creatives_vault excludes unissued DRAFT_* / HARD_BLOCKED rows for both BUYER and ADMIN
    for wb_client in (gh, admin):
        wb_crs = wb_client.get("/api/workbench").json()["creatives_vault"]
        wb_ids = {c["global_cr_id"] for c in wb_crs}
        assert draft1_id not in wb_ids
        assert draft2_id not in wb_ids
        assert all(not c["global_cr_id"].startswith("DRAFT_") for c in wb_crs)
        assert all(c["store_cr_code"] is not None for c in wb_crs)
        assert all(c["lifecycle_state"] not in ("DRAFT", "HARD_BLOCKED") for c in wb_crs)

    # Confirm link on 2nd draft -> issues s0008_Cxxxx, transitions to TESTING_ABO, cleans up stale draft1
    conf = gh.post("/api/creatives/confirm-link", json={"draft_cr_id": draft2_id})
    assert conf.status_code == 200, conf.text
    issued = conf.json()
    assert issued["ok"] is True
    issued_id = issued["global_cr_id"]
    assert issued_id.startswith("s0008_C")

    con = connect_db(app.state.settings.db_path)
    try:
        stale = con.execute("SELECT 1 FROM creatives_vault WHERE global_cr_id = ?", (draft1_id,)).fetchone()
        assert stale is None
        live_row = con.execute(
            "SELECT lifecycle_state, store_cr_code FROM creatives_vault WHERE global_cr_id = ?",
            (issued_id,),
        ).fetchone()
        assert live_row is not None
        assert live_row["lifecycle_state"] == "TESTING_ABO"
        assert live_row["store_cr_code"] == issued["store_cr_code"]
    finally:
        con.close()

    gh_wb_after = gh.get("/api/workbench").json()["creatives_vault"]
    assert any(c["global_cr_id"] == issued_id for c in gh_wb_after)

    # 3rd pre-audit of that exact image on the same site IS now blocked as DUPLICATE_VAULT_CREATIVE
    r3 = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": "HPLC >=99% Batch COA Verified (RT40 10-Vial Kits). Shop online with pricing on our website.",
            "headline_text": "PureLyo · RT40 10-Vial Kits v3",
            "description_text": "Cold Storage · 5-8 Days US Delivery",
            "page_name_used": "PureLyo Official Lab",
        },
        files={"file": ("kit_v3.png", img_bytes, "image/png")},
    )
    assert r3.status_code == 200, r3.text
    aud3 = r3.json()
    assert aud3["verdict"] == "HARD_GATE_BLOCK"
    assert aud3["can_issue_link"] is False
    assert any(v["code"] == "DUPLICATE_VAULT_CREATIVE" for v in aud3["hard_gate_violations"])


@pytest.mark.parametrize(
    ("bad_copy", "expected_code"),
    [
        ("Flash sale 50% OFF all RT40 10-vial kits on our website!", "FAKE_DISCOUNT_OVERCLAIM"),
        ("Each lyophilized kit ships with sterile 注射器 ready to use.", "BANNED_SYRINGE_VISUAL_OR_TEXT"),
        ("Fresh batch TRZ30 10-vial kits >=99% HPLC COA verified.", "SKU_SPELLING_TYPO"),
    ],
)
def test_2_creative_lab_and_pre_audit_compliance_parity(parity_env, bad_copy, expected_code):
    app, _ = parity_env
    gh = _login(app, "GH", "buyer123")
    lj = _login(app, "LJ", "buyer123")

    distinct_img = _make_distinct_png(hash(expected_code) % 500 + 200)

    lab_res = gh.post(
        "/api/creative-lab/analyze",
        data={
            "scene_mode": "PRE_LAUNCH_DRAFT",
            "site_id": "s0008",
            "target_country": "US",
            "primary_text": bad_copy,
            "headline_text": "PureLyo Kits",
            "description_text": "5-8 Days Dispatch",
        },
        files={"file": ("bad_draft.png", distinct_img, "image/png")},
    )
    assert lab_res.status_code == 200, lab_res.text
    lab_r = lab_res.json()["result"]

    pre_res = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "post_format": "LINK_CARD",
            "primary_text": bad_copy,
            "headline_text": "PureLyo Kits",
            "description_text": "5-8 Days Dispatch",
            "page_name_used": "PureLyo Official Lab",
        },
        files={"file": ("bad_draft.png", distinct_img, "image/png")},
    )
    assert pre_res.status_code == 200, pre_res.text
    pre_r = pre_res.json()

    assert pre_r["verdict"] == "HARD_GATE_BLOCK"
    assert pre_r["can_issue_link"] is False
    pre_hard_codes = {v["code"] for v in pre_r["hard_gate_violations"]}
    lab_hard_codes = {w["code"] for w in lab_r["compliance_warnings"] if w["severity"] == "必改红线"}

    assert expected_code in pre_hard_codes
    assert lab_hard_codes == pre_hard_codes
    assert "体检通过" not in lab_r["headline_verdict_cn"]
    assert "必改红线" in lab_r["headline_verdict_cn"]
    assert any(pt.startswith("【违规必改】") for pt in lab_r["must_fix_points"])

    # Also verify cross-site duplicate card in Creative Lab omits cross-site thumbnail_url (no 403 broken image)
    if expected_code == "FAKE_DISCOUNT_OVERCLAIM":
        shared_img = _make_distinct_png(774)
        ok_pre = gh.post(
            "/api/creatives/pre-audit",
            data={
                "site_id": "s0008",
                "target_country": "US",
                "post_format": "LINK_CARD",
                "primary_text": "HPLC >=99% COA RT40 10-vial kits in stock. Shop online on our website.",
                "headline_text": "PureLyo · Shop Online",
                "description_text": "5-8 Days US Delivery",
                "page_name_used": "PureLyo Official Lab",
            },
            files={"file": ("s0008_ok.png", shared_img, "image/png")},
        ).json()
        gh.post("/api/creatives/confirm-link", json={"draft_cr_id": ok_pre["draft_cr_id"]})

        cross_lab = lj.post(
            "/api/creative-lab/analyze",
            data={
                "scene_mode": "PRE_LAUNCH_DRAFT",
                "site_id": "s0006",
                "target_country": "US",
                "primary_text": "HPLC >=99% COA RT40 10-vial kits in stock. Shop online on our website.",
                "headline_text": "NovaPept · Shop Online",
                "description_text": "5-8 Days US Delivery",
            },
            files={"file": ("s0006_cross.png", shared_img, "image/png")},
        ).json()["result"]
        assert any(w["code"] == "CROSS_SITE_PHASH_COLLISION" and w["severity"] == "必改红线" for w in cross_lab["compliance_warnings"])
        assert len(cross_lab["duplicate_comparisons"]) >= 1
        assert cross_lab["duplicate_comparisons"][0]["thumbnail_url"] == ""


def test_3_creative_lab_l1_and_store_link_enums_plus_app_js_prefill(parity_env):
    app, _ = parity_env
    gh = _login(app, "GH", "buyer123")

    con = connect_db(app.state.settings.db_path)
    try:
        opts = StoreLinkAPIClient(app.state.settings, con).get_link_options("s0008")
    finally:
        con.close()

    valid_hooks = set(opts["hooks"])
    valid_formats = set(opts["formats"])
    valid_sells = set(opts["selling_points"])

    samples = [
        "RT40 & TR30 10-vial lyophilized kits >=99% HPLC COA verified. Tiered pricing online.",
        "Bulk wholesale custom synthesis peptide catalog direct from manufacturer.",
        "Fast 5-8 day US warehouse dispatch with discreet packaging in stock.",
    ]
    for idx, txt in enumerate(samples):
        res = gh.post(
            "/api/creative-lab/analyze",
            data={
                "scene_mode": "PRE_LAUNCH_DRAFT",
                "site_id": "s0008",
                "target_country": "US",
                "primary_text": txt,
                "headline_text": "PureLyo Direct",
                "description_text": "Shop Online",
            },
            files={"file": (f"sample_{idx}.png", _make_distinct_png(610 + idx), "image/png")},
        ).json()["result"]

        for container_name in ("inferred_l1", "prefill_for_link_page"):
            obj = res[container_name]
            assert obj["l1_product_line"] in L1_PRODUCT_LINES
            assert obj["l1_offer_structure"] in L1_OFFER_STRUCTURES
            assert obj["l1_target_tier"] in L1_TARGET_TIERS
            assert obj["hook_tag"] in valid_hooks
            assert obj["format_tag"] in valid_formats
            assert obj["format_tag"] == "单图"
            assert obj["selling_point_tag"] in valid_sells

    app_js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "inferred_l1?.l1_product_line" in app_js
    assert "inferred_l1?.l1_offer_structure" in app_js
    assert "inferred_l1?.l1_target_tier" in app_js
    assert "inferred_l1?.product_line" not in app_js
