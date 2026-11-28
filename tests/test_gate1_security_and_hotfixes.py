"""Regression tests for P0 crash hotfixes (F-01..F-03), buyer non-blocking link issuance, and review stream timeout fallback."""
from __future__ import annotations

import asyncio
import io
import json
import re
import sys
import tempfile
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.copy_diversifier import (
    build_lightweight_opener_fingerprint_block,
    build_targeted_dedup_rewrite_prompt,
)
from app.ai.horse_race_reuse_advisor import diagnose_horse_race_reuse_plan
from app.ai.llm_router import LLMRouter
from app.auth import SessionManager, hash_password, verify_password
from app.db.schema import connect_db
from app.engines.ai_job_manager import AIJobManager
from app.engines.auto_lifecycle import AutoLifecycleController
from app.main import create_app


def _make_png(seed: int = 11) -> bytes:
    im = Image.new("RGB", (200, 200), (20 + (seed * 17) % 100, 70, 120))
    d = ImageDraw.Draw(im)
    d.rectangle([30, 30, 170, 170], fill=(240, 246, 252))
    d.rectangle([50, 80, 150, 130], fill=(30, 110, 85))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def gate1_env(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("ADBRAIN_DB_PATH", str(tmp_path / "data" / "test_gate1.sqlite"))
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


def test_f01_horse_race_reuse_advisor_no_origin_site_id_nameerror(gate1_env, monkeypatch):
    app, _ = gate1_env
    monkeypatch.setattr(
        LLMRouter,
        "public_status",
        lambda self, is_admin=False: {"active": True, "provider": "mock", "model": "mock-pro"},
    )
    monkeypatch.setattr(
        LLMRouter,
        "generate_json",
        lambda self, prompt, **kwargs: {
            "overall_verdict_cn": "跨站安全基因异构迁移可执行",
            "reuse_mode_recommendation": "异构翻拍同核心卖点",
            "recommended_target_sites": [
                {"site_id": "s0010", "reason_cn": "美区主战场尚未投放同类HPLC卖点"}
            ],
            "keep_genes_cn": ["HPLC >=99% COA 纯度背书"],
            "mutate_requirements_cn": ["更换瓶阵构图与开篇前12词"],
            "risk_guardrails_cn": ["严禁跨站复用原图"],
            "next_3_steps_cn": ["选品确认", "异构拍图", "预检领链"],
        },
    )
    con = connect_db(app.state.settings.db_path)
    try:
        row = con.execute(
            "SELECT global_cr_id FROM creatives_vault WHERE site_id = 's0008' AND lifecycle_state != 'BLACKLISTED' LIMIT 1"
        ).fetchone()
        assert row is not None
        res = diagnose_horse_race_reuse_plan(
            app.state.settings,
            con,
            str(row["global_cr_id"]),
            viewer_role="ADMIN",
            allow_llm=True,
        )
        assert res["ok"] is True
        assert isinstance(res.get("cross_site_gene_clones"), list)
    finally:
        con.close()


def test_f02_copy_diversifier_memory_fetch_and_tail_schema_preservation(gate1_env):
    app, _ = gate1_env
    from app.config.dynamic_registry import utc_now_iso

    con = connect_db(app.state.settings.db_path)
    try:
        con.execute(
            """
            INSERT OR REPLACE INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, primary_text, headline_text, ai_audit_json,
                hook_tag, format_tag, selling_point_tag,
                lang_tag, landing_type, landing_value, lifecycle_state, cohort_mode, created_at
            ) VALUES (
                's0008_C9902', 's0008', 'C9902', 'US', 'STATIC_IMAGE', 'LINK_CARD',
                'csv', 'md5_c9902',
                'Cold-chain US warehouse RT40 10-vial kits verified >=99% HPLC COA ready for dispatch.',
                'PureLyo RT40 Kits', ?,
                '纯度', '单图', '纯度', '英文', 'CATEGORY', 'all',
                'TESTING', 'standard_abo', ?
            )
            """,
            (
                json.dumps(
                    {
                        "copy_suggestions": [
                            {
                                "angle": "纯度实测",
                                "primary_text": "Cold-chain US warehouse RT40 10-vial kits verified >=99% HPLC COA ready for dispatch.",
                                "headline_text": "PureLyo RT40 Kits",
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                utc_now_iso(),
            ),
        )
        con.commit()
        block = build_lightweight_opener_fingerprint_block(con, "s0008", max_items=5)
        assert block.strip() != ""
        assert "Cold-chain US warehouse" in block
    finally:
        con.close()

    head_marker = "HEAD_TASK_CONTEXT_START " + ("A" * 1000)
    tail_schema = 'TAIL_JSON_SCHEMA_LOCK: {"copy_suggestions": [{"primary_text": "string", "headline_text": "string"}]}'
    long_prompt = f"{head_marker}\n{tail_schema}"
    rewritten = build_targeted_dedup_rewrite_prompt(
        original_prompt=long_prompt,
        draft_copies=[{"style_code": "A1", "angle": "角度1", "primary_text": "Duplicate opener sentence here", "headline_text": "Dup"}],
        audit_report={"flagged": [{"index": 0, "angle": "角度1", "reasons": ["开篇与历史素材重叠"]}]},
        selected_trio=[{"style_code": "A1", "style_badge": "看图主推"}],
    )
    assert "紧急纠偏重写要求" in rewritten
    assert "HEAD_TASK_CONTEXT_START" in rewritten
    assert "TAIL_JSON_SCHEMA_LOCK" in rewritten


def test_f03_auto_lifecycle_0900_job_submit_and_step_isolation(gate1_env, monkeypatch):
    app, _ = gate1_env
    jm = AIJobManager(max_workers=2)
    ctrl = AutoLifecycleController(app.state.settings, job_manager=jm)
    con = connect_db(app.state.settings.db_path)
    try:
        iid = int(con.execute("SELECT id FROM intel_creatives WHERE archived = 0 LIMIT 1").fetchone()["id"])
        con.execute(
            """
            INSERT OR REPLACE INTO site_adlib_favorites (
                site_id, intel_id, ext_ad_id, starred, folder_name, saved_at, learning_status, scheduled_settle_at
            ) VALUES ('s0008', ?, 'ext_f03_01', 1, '默认收藏', '2026-01-01T00:00:00Z', 'QUEUED', '2026-01-01T01:00:00Z')
            """,
            (iid,),
        )
        con.commit()
    finally:
        con.close()

    captured_submit: list[dict] = []
    orig_submit = jm.submit

    def _spy_submit(**kwargs):
        captured_submit.append(dict(kwargs))
        kwargs["fn"] = lambda: {"ok": True}
        return orig_submit(**kwargs)

    step5_calls = {"n": 0}
    monkeypatch.setattr(jm, "submit", _spy_submit)
    monkeypatch.setattr("app.engines.auto_lifecycle.run_scheduled_store_bridge_sync", lambda settings, days=2: {"ok": True})
    monkeypatch.setattr("app.engines.auto_lifecycle.run_scheduled_scrm_pull", lambda settings: {"ok": True})
    monkeypatch.setattr(
        "app.engines.auto_lifecycle.run_auto_settlement_pass",
        lambda settings, **kw: step5_calls.__setitem__("n", step5_calls["n"] + 1) or {"ok": True},
    )
    monkeypatch.setattr(ctrl.stop_event, "wait", lambda timeout=None: bool(timeout is not None and float(timeout) >= 30.0))

    ctrl._loop()
    assert step5_calls["n"] == 1
    assert any(
        c.get("viewer_role") == "ADMIN" and c.get("job_type") == "BJT_0900_FAVORITES_LEARN"
        for c in captured_submit
    )

    # Even if step #4 raises an unexpected error, step #5 MUST still run!
    step5_calls["n"] = 0
    monkeypatch.setattr(jm, "submit", lambda **kwargs: (_ for _ in ()).throw(RuntimeError("boom")))
    ctrl._loop()
    assert step5_calls["n"] == 1


def test_buyer_force_issue_not_hard_blocked_and_static_parity(gate1_env):
    """User explicitly forbids hard-blocking buyers on link issuance: warnings stay visible, force_issue=1 succeeds (200)."""
    app, _ = gate1_env
    gh = _login(app, "GH", "buyer123")

    # 1. BUYER pre-audit + auto_issue=1 + force_issue=1 on flagged text MUST succeed (200) and issue a link
    auto_res = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "primary_text": "Fast weight loss subcutaneous injection syringe kit!",
            "headline_text": "Lose Weight Fast",
            "auto_issue": "1",
            "force_issue": "1",
        },
        files={"file": ("warn_ok.png", _make_png(55), "image/png")},
    )
    assert auto_res.status_code == 200, auto_res.text
    auto_j = auto_res.json()
    assert auto_j.get("issued_result", {}).get("store_cr_code"), auto_j

    # 2. BUYER confirm-link force_issue=True on HARD_BLOCKED draft MUST return 200 (not 403)
    bad_audit = gh.post(
        "/api/creatives/pre-audit",
        data={
            "site_id": "s0008",
            "target_country": "US",
            "primary_text": "Fast weight loss subcutaneous injection syringe kit!",
            "headline_text": "Lose Weight Fast",
            "auto_issue": "0",
            "force_issue": "0",
        },
        files={"file": ("warn_ok2.png", _make_png(56), "image/png")},
    ).json()
    assert bad_audit["verdict"] == "HARD_GATE_BLOCK"
    conf = gh.post("/api/creatives/confirm-link", json={"draft_cr_id": bad_audit["draft_cr_id"], "force_issue": True})
    assert conf.status_code == 200, conf.text

    # 3. SessionManager backward-compatible loading of both dict & flat string entries + static ?v= parity
    sm = SessionManager(app.state.settings)
    sm.path.parent.mkdir(parents=True, exist_ok=True)
    sm.path.write_text(
        json.dumps({"tok_flat": "u_gh", "tok_dict": {"user_id": "u_mg", "expires_at": 9999999999}}),
        encoding="utf-8",
    )
    assert sm.resolve_user_id("tok_flat") == "u_gh"
    assert sm.resolve_user_id("tok_dict") == "u_mg"
    assert verify_password("buyer123", hash_password("buyer123")) is True

    idx_html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    vers = re.findall(r"(?:styles\.css|app\.js)\?v=(\d+)", idx_html)
    assert len(vers) == 2 and vers[0] == vers[1], f"Mismatched ?v= versions in index.html: {vers}"


def test_review_stream_timeout_fast_fallback_and_no_silent_template(gate1_env, monkeypatch):
    """Verify:
    1) `LLMRouter.astream_text` falls back from `pro_model` to `fast_model` when primary times out with 0 chunks;
    2) When active LLM fails completely, `review_hub` surfaces an explicit timeout/error message instead of
       silently pasting the 3-line unrelated deterministic fallback template.
    """
    app, _ = gate1_env
    router = LLMRouter(app.state.settings)
    router.save_config(
        {
            "enabled": True,
            "provider": "gemini_native",
            "base_url": "https://generativelanguage.googleapis.com",
            "api_key": "test-fake-key-123",
            "model": "gemini-4-carbon",
            "pro_model": "gemini-4-carbon",
            "fast_model": "gemini-4-hydrogen",
            "timeout_sec": 60,
        }
    )

    attempted_urls: list[str] = []
    seen_read_timeouts: list[float] = []

    class _FakeResp:
        def __init__(self, lines):
            self.status_code = 200
            self._lines = lines

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def aiter_lines(self):
            for ln in self._lines:
                yield ln

    class _TimeoutResp:
        async def __aenter__(self):
            raise httpx.ReadTimeout("timed out waiting for pro reasoning")

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class _FakeAsyncClient:
        def stream(self, method, url, **kwargs):
            attempted_urls.append(url)
            to = kwargs.get("timeout")
            if isinstance(to, httpx.Timeout) and to.read is not None:
                seen_read_timeouts.append(float(to.read))
            if "gemini-4-carbon" in url:
                return _TimeoutResp()
            payload_line = 'data: {"candidates":[{"content":{"parts":[{"text":"快速模型接力分析成功，波多黎各与美国预算已给出。"}]}}]}'
            return _FakeResp([payload_line])

    monkeypatch.setattr("app.ai.llm_router._get_llm_async_client", lambda: _FakeAsyncClient())

    async def _collect():
        out = []
        async for chunk in router.astream_text("测试问题", system_prompt="sys", mode="deep"):
            out.append(chunk)
        return "".join(out)

    got = asyncio.run(_collect())
    assert "快速模型接力分析成功" in got, got
    assert len(attempted_urls) == 2 and "gemini-4-carbon" in attempted_urls[0] and "gemini-4-hydrogen" in attempted_urls[1]
    assert seen_read_timeouts[0] >= 150.0, seen_read_timeouts

    # Part 2: If BOTH primary and fast fail while active=True, review_hub MUST NOT silently substitute 3-line fallback
    async def _empty_fail(self, prompt, **kwargs):
        self.last_error = "ReadTimeout(gemini-4-hydrogen): upstream timeout"
        if False:
            yield ""

    monkeypatch.setattr(LLMRouter, "astream_text", _empty_fail)
    gh = _login(app, "GH", "buyer123")
    st_res = gh.post(
        "/api/review/stream",
        json={"question": "波多黎各和美国分别怎么投？", "site_ids": ["s0008"], "mode": "deep"},
    )
    assert st_res.status_code == 200, st_res.text
    body_txt = st_res.text
    assert "本次 AI 深度分析请求超时或波动" in body_txt, body_txt
    assert "1. **实盘核心诊断**" not in body_txt, body_txt
