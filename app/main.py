"""FastAPI Application & Role-Scoped Gateway (`app/main.py`).
Peptides Ad Brain V3.1 — Plain-Language UI · Pacific Time Settlement · Dual-Stream Reports
· Double-Helix Persistent SQLite Memory · Standalone Creative Lab · Active Review Hub
· Multi-Tier SKU Cost Basis · External Competitor Ad Library Quant Learning.
"""
from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .ai.buyer_coach import (
    build_buyer_radar_and_coaching,
    evaluate_buyer_growth_contextual,
    get_buyer_growth_history,
)
from .ai.creative_analyzer import analyze_creative_standalone, list_creative_lab_history
from .ai.llm_router import LLMRouter
from .ai.memory_vault import (
    apply_domain_rule_tuning,
    count_settled_clean_abo_creatives,
    delete_playbook_rule,
    list_domain_rules,
    list_personal_memories,
    list_tuning_audit_logs,
    mine_domain_rule_proposals,
    rollback_domain_rule_tuning,
    toggle_personal_memory,
    toggle_playbook_rule,
    upsert_personal_memory,
    upsert_playbook_rule,
)
from .ai.periodic_reporter import (
    check_report_action_commitment,
    generate_periodic_report,
    list_periodic_reports,
)
from .ai.pre_launch_gate import audit_and_prepare_link_package, confirm_and_issue_store_link
from .ai.review_hub import (
    append_review_message,
    build_standup_supervision_radar,
    create_review_session,
    get_presets_for_role,
    get_review_session,
    get_smart_recommendations,
    list_review_sessions,
    prewarm_recommendations_sync,
    stream_review_turn,
    trigger_prewarm_in_background,
)
from .auth import (
    SessionManager,
    enforce_roles,
    enforce_site_scope,
    enforce_user_scope,
    extract_token,
    get_current_user_context,
    hash_password,
    verify_password,
)
from .config.dynamic_registry import DynamicRegistry, utc_now_iso
from .db.schema import connect_db, init_schema
from .db.seed import seed_demo_operational_records, seed_factory_defaults
from .engines.auto_lifecycle import AutoLifecycleController, ensure_buyer_reports_fast
from .engines.cockpit_builder import build_admin_overview_charts, build_buyer_cockpit
from .engines.evidence_builder import SENSITIVE_ORDER_FIELDS
from .engines.competitor_quant_engine import (
    compute_competitor_formula_leaderboard,
    promote_competitor_formula_to_domain_memory,
    sync_external_sku_heat_to_catalog,
    tag_competitor_winners_and_contrast,
)
from .engines.intraday_clinic import diagnose_intraday_diff
from .engines.margin_and_breakeven import (
    compute_dual_roi_ledger,
    compute_simulated_orders_profit_comparison,
    dynamic_breakeven_cpa,
    get_available_cost_basis_keys,
    inspect_sku_catalog_anomalies,
)
from .engines.rubric_calibrator import (
    approve_proposed_weights,
    get_enforcement_phase_status,
    rollback_weights_to_initial,
    run_weekly_rubric_calibration,
)
from .engines.horse_race_engine import (
    build_horse_race_war_room,
    build_site_1600_battle_blueprints,
    build_unified_leaderboard_view,
    confirm_falsified_to_blacklist,
    dispatch_external_peer_imitate_workorders,
    dispatch_heterogeneous_clone_workorders,
    evaluate_running_ads_unified,
    list_clone_workorders,
    promote_creative_to_main,
)
from .engines.sku_market_demand import rank_skus_by_market_demand_and_margin
from .engines.topology_auditor import audit_data_topology_health
from .ingestors.fb_csv_parser import ingest_meta_csv_bytes
from .ingestors.intel_scraper import (
    IntelScraperDaemon,
    get_intel_gallery,
    get_tech_console_overview,
    run_collection_pipeline,
    save_scrapers_config,
    sync_tech_user_to_db,
    synthesize_intel_trends,
    test_scraper_provider,
    toggle_intel_creative_star,
)
from .ingestors.legacy_archive_importer import (
    import_legacy_folder,
    reconcile_and_migrate_workspace_legacy_data,
)
from .ingestors.meta_adlib_ingestor import ingest_adlib_file_bytes
from .ingestors.sku_sheet_importer import (
    confirm_sku_sheet_import,
    export_sku_catalog_csv_bytes,
    extract_spec_from_name,
    list_sku_import_snapshots,
    parse_sku_sheet_preview,
    rollback_sku_snapshot,
)
from .ingestors.store_sync import (
    ingest_store_export_bytes,
    ingest_unified_order,
    ingest_visitor_profile,
    ingest_whatsapp_inquiry,
    reconcile_all_attributions,
    register_creative_wa_leads,
    rescrub_historical_orders,
    summarize_visitor_14d_intelligence,
)
from .integrations.external_bridges import (
    generate_vendor_topup_sheet,
    get_capi_slots_overview,
    sync_from_roxy_vault_if_present,
)
from .integrations.store_link_api import StoreLinkAPIClient
from .settings import load_settings
from .utils.table_reader import TableParseError
from .utils.tz_clock import get_dual_clock_status

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(root_override: str | Path | None = None) -> FastAPI:
    settings = load_settings(root_override)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        con = connect_db(settings.db_path)
        try:
            init_schema(con)
            seed_factory_defaults(con)
            sync_tech_user_to_db(settings, con)
            if settings.seed_demo_records:
                seed_demo_operational_records(settings, con)
            sync_from_roxy_vault_if_present(settings, con)
        finally:
            con.close()
        lifecycle_ctrl = AutoLifecycleController(settings)
        intel_daemon = IntelScraperDaemon(settings)
        _app.state.auto_lifecycle = lifecycle_ctrl
        _app.state.intel_daemon = intel_daemon
        lifecycle_ctrl.start()
        intel_daemon.start()
        if LLMRouter(settings).public_status()["active"]:
            trigger_prewarm_in_background(settings, {"user_id": "u_admin", "role": "ADMIN", "allowed_site_ids": []})
        try:
            yield
        finally:
            intel_daemon.shutdown()
            lifecycle_ctrl.shutdown()

    app = FastAPI(
        title="Peptides Ad Brain V3.1",
        version="3.1.0",
        description="跨境多肽独立站矩阵广告投放工作台（美西统一结算 · 双流周期报告 · 本地双螺旋持久记忆 · 外部长寿素材量化学习）",
        lifespan=lifespan,
    )
    app.state.settings = settings

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.middleware("http")
    async def disable_static_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        return response

    def get_db():
        con = connect_db(app.state.settings.db_path)
        try:
            yield con
        finally:
            con.close()

    def current_user(request: Request, con=Depends(get_db)) -> dict[str, Any]:
        return get_current_user_context(request, app.state.settings, con)

    # ---- Frontend Entry & Health / Clock / Onboarding ----
    @app.get("/", response_class=HTMLResponse)
    def index_page():
        index_html = STATIC_DIR / "index.html"
        if index_html.exists():
            return FileResponse(str(index_html))
        return HTMLResponse("<h1>Peptides Ad Brain V3.1 Ready</h1>")

    @app.get("/api/health")
    def health_check(con=Depends(get_db)):
        tables_cnt = con.execute(
            "SELECT COUNT(*) AS n FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()["n"]
        return {
            "ok": True,
            "version": "3.1.0",
            "tables_count": int(tables_cnt),
            "canonical_timezone": "UTC-8",
        }

    @app.get("/api/clock")
    def api_dual_clock():
        return get_dual_clock_status()

    @app.get("/api/onboarding/guide")
    def api_onboarding_guide():
        guide_path = STATIC_DIR / "onboarding_guide.md"
        md_text = guide_path.read_text(encoding="utf-8") if guide_path.exists() else ""
        steps = [
            {
                "step": 1,
                "title": "认识每天的 4 个标准时间点（为什么按美西 00:00 PT 算一天）",
                "summary": "美区买家主力在当地晚间下单，按美西 00:00 PT（北京 16:00 冬 / 15:00 夏）切日才不会把黄金购物晚高峰拦腰截断。",
                "target_tab": "today_tasks",
                "jump_label": "带我去【今日上传与任务指引】查看时间轴 →",
            },
            {
                "step": 2,
                "title": "上新广告前怎么先审图、再生成带追踪码的专属链接",
                "summary": "先在【素材解析与改优】免费查违规词与撞图（不扣任何名额），定稿后再去【生成投放链接】拿独立站专属追踪链接与标准广告名，并建议排期在 04:00 PT 启动。",
                "target_tab": "creative_lab",
                "jump_label": "带我去【素材解析与改优】试一张图 →",
            },
            {
                "step": 3,
                "title": "去 Meta 后台导出 CSV 报表必勾哪几列（中英文对照）",
                "summary": "每天美西 00:00 PT 后导出「近 7 天按单日细分完整结算表」，务必包含：报告开始/结束日期、广告系列/组/广告编号与名称、国家/地区、花费金额、展示次数、链接点击量、落地页浏览量、网站购物次数。",
                "target_tab": "today_tasks",
                "jump_label": "带我去【今日上传与任务指引】上传报表 →",
            },
            {
                "step": 4,
                "title": "传完表怎么看三色动作建议与点击【查看依据】",
                "summary": "系统按目标国保本线自动标出「稳步加预算 +20% / 保留继续观察 / 立即关停止损」，每条建议旁均可点【查看依据】穿透核对原始花费与订单记录。",
                "target_tab": "campaigns_creatives",
                "jump_label": "带我去【计划与素材表现】看开关建议 →",
            },
            {
                "step": 5,
                "title": "每天下班看 AI 个人日报、用【个人复盘】沉淀长期记忆",
                "summary": "每天导表后自动生成 AI 个人日报并记录明日待办；在【个人复盘与成长诊断】点快捷问题卡，可把你的强项和易错习惯永久存进本地 SQLite 记忆库。",
                "target_tab": "my_review_growth",
                "jump_label": "带我去【个人复盘与成长诊断】问 AI →",
            },
        ]
        return {"ok": True, "markdown": md_text, "steps": steps}

    @app.post("/api/me/onboarding-complete")
    def api_complete_onboarding(user=Depends(current_user), con=Depends(get_db)):
        con.execute("UPDATE users_and_buyers SET onboarding_done = 1 WHERE user_id = ?", (user["user_id"],))
        con.commit()
        return {"ok": True, "onboarding_done": True}

    # ---- Safe Local Media Thumbnails (Role-Scoped) ----
    _safe_media_headers = {
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "X-Content-Type-Options": "nosniff",
    }

    def _is_within_allowed_roots(resolved_target: Path) -> bool:
        s = app.state.settings
        allowed_roots = (
            s.root_dir.resolve(),
            s.data_dir.resolve(),
            s.uploads_dir.resolve(),
            s.intel_media_dir.resolve(),
        )
        return any(resolved_target.is_relative_to(r) for r in allowed_roots)

    @app.get("/api/media/creative/{global_cr_id}")
    def api_creative_thumbnail(global_cr_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        row = con.execute("SELECT site_id, file_path FROM creatives_vault WHERE global_cr_id = ?", (global_cr_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="未找到素材图片")
        enforce_site_scope(user, row["site_id"])
        p = (app.state.settings.root_dir / str(row["file_path"] or "")).resolve()
        if not _is_within_allowed_roots(p) or not p.exists() or not p.is_file():
            raise HTTPException(status_code=404, detail="本地素材文件不存在")
        return FileResponse(str(p), headers=_safe_media_headers)

    @app.get("/api/media/lab/{analysis_id}")
    def api_lab_thumbnail(analysis_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        row = con.execute("SELECT user_id, image_path FROM creative_lab_analyses WHERE analysis_id = ?", (analysis_id,)).fetchone()
        if not row or not row["image_path"]:
            raise HTTPException(status_code=404, detail="未找到解析预览图")
        enforce_user_scope(user, row["user_id"])
        p = (app.state.settings.root_dir / str(row["image_path"])).resolve()
        if not _is_within_allowed_roots(p) or not p.exists() or not p.is_file():
            raise HTTPException(status_code=404, detail="本地预览图文件不存在")
        return FileResponse(str(p), headers=_safe_media_headers)

    @app.get("/api/media/peer-benchmark/{intel_id}")
    def api_peer_benchmark_thumbnail(intel_id: int, user=Depends(current_user), con=Depends(get_db)):
        """Controlled peer benchmark thumbnail for Creative Lab side-by-side comparison & dispatched imitate workorders
        (keeps raw `/intel-media/` strictly `ADMIN`/`TECH` isolated!)."""
        enforce_roles(user, "ADMIN", "BUYER")
        row = con.execute(
            "SELECT image_path FROM intel_creatives WHERE id = ? AND archived = 0",
            (int(intel_id),),
        ).fetchone()
        if not row or not row["image_path"]:
            raise HTTPException(status_code=404, detail="未找到对标同行样本图")
        base_dir = app.state.settings.intel_media_dir.resolve()
        target = (base_dir / str(row["image_path"])).resolve()
        if not target.is_relative_to(base_dir) or not _is_within_allowed_roots(target) or not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="对标同行图片文件不存在")
        return FileResponse(str(target), headers=_safe_media_headers)

    # ---- Authentication (ADMIN / TECH / BUYER) ----
    @app.get("/api/auth/accounts-hint")
    def login_accounts_hint(con=Depends(get_db)):
        sync_tech_user_to_db(app.state.settings, con)
        rows = con.execute(
            "SELECT username, buyer_code, display_name, role FROM users_and_buyers WHERE is_active = 1 AND role IN ('ADMIN','TECH','BUYER') ORDER BY CASE role WHEN 'ADMIN' THEN 0 WHEN 'TECH' THEN 1 ELSE 2 END, buyer_code"
        ).fetchall()
        return {"accounts": [dict(r) for r in rows]}

    @app.post("/api/auth/login")
    async def api_login(request: Request, response: Response, con=Depends(get_db)):
        sync_tech_user_to_db(app.state.settings, con)
        body = await request.json()
        uname = str(body.get("username") or "").strip()
        pwd = str(body.get("password") or "")
        if not uname or not pwd:
            raise HTTPException(status_code=400, detail="请输入登录账号与安全密码")

        row = con.execute(
            """
            SELECT * FROM users_and_buyers
            WHERE is_active = 1
              AND (LOWER(username) = LOWER(?) OR LOWER(buyer_code) = LOWER(?) OR LOWER(user_id) = LOWER(?))
            LIMIT 1
            """,
            (uname, uname, uname),
        ).fetchone()
        if not row or not verify_password(pwd, row["password_hash"]):
            raise HTTPException(status_code=401, detail="账号或密码错误，请核对凭证")

        sm = SessionManager(app.state.settings)
        tok = sm.create_session(row["user_id"])
        reg = DynamicRegistry(con)
        allowed = reg.get_user_active_site_ids(row["user_id"], row["role"])

        response.set_cookie(
            key="pab_v3_session",
            value=tok,
            httponly=True,
            samesite="lax",
            path="/",
        )
        return {
            "ok": True,
            "token": tok,
            "user": {
                "user_id": row["user_id"],
                "username": row["username"],
                "buyer_code": row["buyer_code"],
                "display_name": row["display_name"],
                "role": row["role"],
                "onboarding_done": bool(row["onboarding_done"]) if "onboarding_done" in row.keys() else False,
                "allowed_site_ids": allowed,
            },
        }

    @app.post("/api/auth/logout")
    def api_logout(request: Request, response: Response):
        tok = extract_token(request)
        SessionManager(app.state.settings).revoke_session(tok)
        response.delete_cookie("pab_v3_session", path="/")
        return {"ok": True}

    @app.get("/api/auth/me")
    def api_me(user=Depends(current_user)):
        return {"ok": True, "user": user}

    # ---- Module 5: Buyer Personal Cockpit & Admin 5-Chart Executive Overview ----
    @app.get("/api/me/cockpit")
    def api_me_cockpit(
        range: str = "7d_pt",
        preview_user_id: str | None = None,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        target_uid = user["user_id"]
        if preview_user_id and preview_user_id.strip():
            enforce_user_scope(user, preview_user_id.strip())
            target_uid = preview_user_id.strip()
        elif user["role"] == "ADMIN":
            # Default Admin preview to first active buyer if not specified
            b = con.execute("SELECT user_id FROM users_and_buyers WHERE role = 'BUYER' AND is_active = 1 ORDER BY buyer_code LIMIT 1").fetchone()
            if b:
                target_uid = b["user_id"]
        ensure_buyer_reports_fast(app.state.settings, con, target_uid, viewer_role=user["role"])
        reg = DynamicRegistry(con)
        return build_buyer_cockpit(reg, target_user_id=target_uid, viewer_role=user["role"], range_key=range)

    @app.get("/api/admin/overview-charts")
    def api_admin_overview_charts(days: int = 14, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        return build_admin_overview_charts(DynamicRegistry(con), days=days)

    # ---- Unified Role-Scoped Workbench Snapshot (Clean V3.1 — Zero Rescue / Zero Stock Jargon) ----
    @app.get("/api/workbench")
    def api_workbench(site_id: str | None = None, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        reg = DynamicRegistry(con)
        role = user["role"]
        allowed_sites = user["allowed_site_ids"]

        if site_id:
            enforce_site_scope(user, site_id)
            scoped_sites = [site_id]
        else:
            scoped_sites = None if role == "ADMIN" else allowed_sites

        visible_sites = [
            s for s in reg.list_sites(active_only=(role != "ADMIN"))
            if role == "ADMIN" or s["site_id"] in allowed_sites
        ]
        for s in visible_sites:
            s.pop("store_api_hmac_secret", None)

        channels = reg.list_payment_channels(active_only=False)
        for ch in channels:
            ch.pop("rescue_templates", None)
            ch.pop("rescue_templates_json", None)

        selected_sid = site_id or (visible_sites[0]["site_id"] if visible_sites else None)
        ueval = evaluate_running_ads_unified(reg, site_ids=scoped_sites, viewer_role=role)
        leaderboard = build_unified_leaderboard_view(reg, scoped_sites, viewer_role=role, war_room_cache=ueval["war_room"])
        budget_plans = build_site_1600_battle_blueprints(reg, scoped_sites, viewer_role=role, unified_eval=ueval)
        visitor_intel = summarize_visitor_14d_intelligence(reg, scoped_sites)
        intraday = diagnose_intraday_diff(reg, selected_sid) if selected_sid else {"ready_for_diff": False, "deltas": [], "alerts": []}
        store_opts = StoreLinkAPIClient(app.state.settings, con).get_link_options(selected_sid) if selected_sid else {}
        phase_status = get_enforcement_phase_status(reg)
        # Never expose API key masks or base URLs on business/admin workbench; strictly isolated to `TECH` console
        ai_status = LLMRouter(app.state.settings).public_status(is_admin=False)
        clock_status = get_dual_clock_status()

        breakeven_benchmarks = {
            c["country_code"]: dynamic_breakeven_cpa(reg, c["country_code"], site_id if role == "BUYER" else None)
            for c in reg.list_country_rules(active_only=True)
        }

        creatives_list = [
            dict(r)
            for r in con.execute(
                f"""
                SELECT global_cr_id, site_id, store_cr_code, target_country, post_format,
                       hook_tag, selling_point_tag, landing_type, landing_value,
                       suggested_ad_name, tracking_url, url_needs_meta_sync,
                       ai_pre_score, is_exploration_bypass, alpha_score, lifecycle_state, created_at
                FROM creatives_vault
                {"WHERE site_id IN (" + ",".join("?" * len(scoped_sites)) + ")" if scoped_sites is not None else ""}
                ORDER BY created_at DESC
                LIMIT 60
                """,
                scoped_sites or [],
            ).fetchall()
            if scoped_sites != []
        ]

        out: dict[str, Any] = {
            "user": user,
            "clock": clock_status,
            "ai_status": ai_status,
            "auto_lifecycle_status": reg.get_hyperparam("auto_lifecycle_status_json", {"enabled": True}),
            "sites": visible_sites,
            "selected_site_id": selected_sid,
            "phase_status": phase_status,
            "breakeven_benchmarks": breakeven_benchmarks,
            "budget_plans": budget_plans,
            "battle_blueprints_1600": budget_plans,
            "leaderboard": leaderboard,
            "horse_race": ueval["war_room"],
            "creatives_vault": creatives_list,
            "visitor_intelligence": visitor_intel,
            "intraday_clinic": intraday,
            "store_link_options": store_opts,
            "country_rules": reg.list_country_rules(active_only=(role != "ADMIN")),
            "payment_channels": channels,
            "coaching_cards": build_buyer_radar_and_coaching(
                reg,
                None if role == "ADMIN" else user["user_id"],
                settings=app.state.settings,
                viewer_role=role,
            ),
            "review_presets": get_presets_for_role(role),
            "personal_memories": list_personal_memories(con, user["user_id"]),
        }

        if role == "ADMIN":
            out["dual_roi_ledger"] = compute_dual_roi_ledger(reg, scoped_sites)
            out["capi_slots"] = get_capi_slots_overview(app.state.settings, con, scoped_sites)
            out["vendor_topup_sheet"] = generate_vendor_topup_sheet(con)
            out["sku_catalog"] = inspect_sku_catalog_anomalies(reg)
            out["fx_usd_cny"] = round(reg.get_float("fx_usd_cny", 6.67), 4)
            out["available_cost_basis_keys"] = get_available_cost_basis_keys(reg)
            out["active_cogs_basis_key"] = str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")
            out["simulated_profit_comparison"] = compute_simulated_orders_profit_comparison(reg, scoped_sites)
            out["sku_import_snapshots"] = list_sku_import_snapshots(reg)
            out["sku_market_demand"] = rank_skus_by_market_demand_and_margin(reg, country_code="US", viewer_role="ADMIN")
            out["domain_rules"] = list_domain_rules(con)
            out["standup_radar"] = build_standup_supervision_radar(reg, scoped_sites)
            out["calibration_status"] = count_settled_clean_abo_creatives(con)
            out["tuning_audit_logs"] = list_tuning_audit_logs(con)
            out["team_periodic_reports"] = list_periodic_reports(con, viewer_role="ADMIN", limit=30)
            out["hyperparams"] = reg.list_hyperparams()
            out["lexicon"] = reg.list_lexicon(active_only=False)
            out["rubric_weights"] = [
                dict(r) for r in con.execute("SELECT * FROM scoring_rubric_weights ORDER BY feature_category, feature_key")
            ]
            out["users"] = [
                dict(r)
                for r in con.execute(
                    "SELECT user_id, username, buyer_code, display_name, role, weekly_explore_quota, weekly_explore_used, onboarding_done, is_active FROM users_and_buyers WHERE role IN ('ADMIN','BUYER') ORDER BY role, buyer_code"
                )
            ]
            out["assignments_history"] = [
                dict(r)
                for r in con.execute(
                    """
                    SELECT a.*, s.site_display_name, u.buyer_code, u.display_name
                    FROM site_buyer_assignments a
                    JOIN sites s ON s.site_id = a.site_id
                    JOIN users_and_buyers u ON u.user_id = a.user_id
                    ORDER BY a.effective_to_gmt IS NOT NULL, a.site_id, a.assignment_id DESC
                    LIMIT 50
                    """
                )
            ]
        else:
            raw_roi = compute_dual_roi_ledger(reg, scoped_sites)
            out["site_roi_summary"] = (
                {"empty": True}
                if raw_roi.get("empty")
                else {
                    "store_paid_usd": raw_roi.get("store_paid_usd", 0.0),
                    "wa_paid_usd": raw_roi.get("wa_paid_usd", 0.0),
                    "total_paid_usd": raw_roi.get("total_paid_usd", 0.0),
                    "paid_orders_cnt": raw_roi.get("paid_orders_cnt", 0),
                    "unpaid_checkout_cnt": raw_roi.get("unpaid_checkout_cnt", 0),
                    "active_csv_spend_usd": raw_roi.get("active_csv_spend_usd", 0.0),
                }
            )
            out["skus"] = [
                dict(r)
                for r in con.execute(
                    "SELECT sku_code, COALESCE(NULLIF(product_full_name,''), NULLIF(product_name_en,''), product_name_cn) AS product_full_name, product_name_cn, spec_label, retail_price_usd, external_market_heat FROM sku_catalog_margins ORDER BY sku_code"
                )
            ]

        return out

    # ---- Offline Meta CSV Upload & Full-Status Order / Visitor / Store Bridge Sync ----
    @app.post("/api/csv/upload")
    async def api_upload_meta_csv(
        site_id: str = Form(...),
        snapshot_kind: str = Form("DAILY_CANONICAL"),
        ad_account_id: str = Form(""),
        file: UploadFile = File(...),
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        raw = await file.read()
        try:
            res = ingest_meta_csv_bytes(
                con,
                raw_bytes=raw,
                site_id=site_id,
                ad_account_id=ad_account_id or None,
                snapshot_kind=snapshot_kind,
                filename=file.filename or "export.csv",
            )
            # Iron Law #3: Only DAILY_CANONICAL refreshes leaderboard, daily report, and growth evaluation!
            if res["snapshot_kind"] == "DAILY_CANONICAL":
                reg = DynamicRegistry(con)
                build_unified_leaderboard_view(reg, [site_id], apply_state_transitions=True, viewer_role=user["role"])
                owner_uid = reg.resolve_buyer_at_time(site_id) or (user["user_id"] if user["role"] == "BUYER" else None)
                if owner_uid:
                    latest_pt = res["settlement_dates_pt"][-1] if res.get("settlement_dates_pt") else None
                    rpt = generate_periodic_report(
                        app.state.settings,
                        con,
                        user_id=owner_uid,
                        report_type="DAILY",
                        period_key=latest_pt,
                        viewer_role=user["role"],
                        allow_llm=False,
                    )
                    res["generated_daily_report_id"] = rpt["report_id"]
                    app.state.auto_lifecycle.trigger_event(
                        target_user_id=owner_uid,
                        from_csv_dates=res.get("settlement_dates_pt") or [],
                    )
            return res
        except TableParseError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/orders/ingest")
    async def api_ingest_order(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        sid = str(body.get("site_id") or "").strip()
        if not sid:
            raise HTTPException(status_code=400, detail="缺少 site_id")
        enforce_site_scope(user, sid)
        res = ingest_unified_order(DynamicRegistry(con), body)
        app.state.auto_lifecycle.trigger_event(
            target_user_id=res.get("user_id_at_time"),
            affected_date_pt=res.get("settlement_date_pt"),
        )
        if user["role"] != "ADMIN":
            res = {k: v for k, v in res.items() if k not in SENSITIVE_ORDER_FIELDS}
        return res

    @app.post("/api/visitors/ingest")
    async def api_ingest_visitors(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        items = body if isinstance(body, list) else (body.get("visitors") or [body])
        reg = DynamicRegistry(con)
        out = []
        for it in items:
            sid = str(it.get("site_id") or "").strip()
            enforce_site_scope(user, sid)
            out.append(ingest_visitor_profile(reg, it))
        return {"ok": True, "ingested": len(out), "results": out}

    @app.post("/api/store/{site_id}/pull-bridge")
    async def api_store_pull_bridge(site_id: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        try:
            res = StoreLinkAPIClient(app.state.settings, con).pull_adbrain_bridge(
                site_id,
                override_payload=body.get("bridge_payload") if isinstance(body, dict) else None,
                days=int((body or {}).get("days") or 7),
            )
            app.state.auto_lifecycle.trigger_event()
            return res
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/store/import-export")
    async def api_store_import_export(
        site_id: str = Form(...),
        file: UploadFile = File(...),
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        raw = await file.read()
        try:
            res = ingest_store_export_bytes(con, raw, site_id=site_id, filename=file.filename or "store_export.json")
            app.state.auto_lifecycle.trigger_event()
            return res
        except (TableParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/store/reconcile-attributions")
    async def api_store_reconcile_attributions(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        sid = str((body or {}).get("site_id") or "").strip() or None
        if sid:
            enforce_site_scope(user, sid)
        elif user["role"] != "ADMIN":
            allowed = user.get("allowed_site_ids") or []
            if not allowed:
                raise HTTPException(status_code=403, detail="当前账号未绑定任何站点")
            sid = allowed[0]
        return reconcile_all_attributions(con, site_id=sid)

    # ---- Store Link Options, Compliance Check & Store Link Issuance (Iron Law #2 + Zero-Reupload Lab Bridge) ----
    @app.get("/api/store/{site_id}/link-options")
    def api_store_link_options(site_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        return StoreLinkAPIClient(app.state.settings, con).get_link_options(site_id)

    @app.post("/api/creatives/pre-audit")
    async def api_pre_audit_creative(
        site_id: str = Form(...),
        target_country: str = Form("US"),
        media_type: str = Form("STATIC_IMAGE"),
        post_format: str = Form("LINK_CARD"),
        primary_text: str = Form(...),
        headline_text: str = Form(""),
        description_text: str = Form(""),
        page_name_used: str = Form("Official Research Supply"),
        lab_analysis_id: str = Form(""),
        l1_product_line: str = Form(""),
        l1_offer_structure: str = Form(""),
        l1_target_tier: str = Form(""),
        concept_id: str = Form(""),
        source_clone_order_id: str = Form(""),
        l2b_scene_override: str = Form(""),
        l2b_layout_override: str = Form(""),
        file: UploadFile | None = File(None),
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        raw_img = await file.read() if file is not None else b""
        if file is not None and not raw_img:
            raise HTTPException(status_code=400, detail="上传的图片文件为空")
        if not raw_img and not lab_analysis_id.strip():
            raise HTTPException(status_code=400, detail="请上传待检查的广告图片文件，或携带审图实验室 lab_analysis_id 免重传发号")
        try:
            return audit_and_prepare_link_package(
                app.state.settings,
                con,
                site_id=site_id,
                user_id=user["user_id"],
                target_country=target_country,
                media_type=media_type,
                post_format=post_format,
                primary_text=primary_text,
                headline_text=headline_text,
                description_text=description_text,
                page_name_used=page_name_used,
                image_bytes=raw_img or None,
                filename=(file.filename if file else "creative.png") or "creative.png",
                lab_analysis_id=lab_analysis_id.strip() or None,
                l1_product_line=l1_product_line or None,
                l1_offer_structure=l1_offer_structure or None,
                l1_target_tier=l1_target_tier or None,
                concept_id=concept_id or None,
                source_clone_order_id=source_clone_order_id or None,
                l2b_scene_override=l2b_scene_override or None,
                l2b_layout_override=l2b_layout_override or None,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/creatives/confirm-link")
    async def api_confirm_store_link(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        draft_id = str(body.get("draft_cr_id") or "").strip()
        row = con.execute("SELECT site_id FROM creatives_vault WHERE global_cr_id = ?", (draft_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="未找到待确认的素材记录")
        enforce_site_scope(user, row["site_id"])
        try:
            return confirm_and_issue_store_link(
                app.state.settings,
                con,
                draft_cr_id=draft_id,
                user_id=user["user_id"],
                overrides=body.get("overrides") or {},
                use_exploration_bypass=bool(body.get("use_exploration_bypass")),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.patch("/api/creatives/{site_id}/{cr_code}/landing")
    async def api_update_creative_landing(site_id: str, cr_code: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        body = await request.json()
        return StoreLinkAPIClient(app.state.settings, con).update_creative_landing(
            site_id,
            cr_code.upper(),
            str(body.get("landing_type") or "CATEGORY"),
            str(body.get("landing_value") or "bestselling"),
        )

    @app.post("/api/creatives/{global_cr_id}/ack-url-sync")
    def api_ack_url_sync(global_cr_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        row = con.execute("SELECT site_id FROM creatives_vault WHERE global_cr_id = ?", (global_cr_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="素材不存在")
        enforce_site_scope(user, row["site_id"])
        con.execute("UPDATE creatives_vault SET url_needs_meta_sync = 0 WHERE global_cr_id = ?", (global_cr_id,))
        con.commit()
        return {"ok": True}

    @app.post("/api/creatives/{global_cr_id}/wa-leads")
    async def api_update_wa_leads(global_cr_id: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        row = con.execute("SELECT site_id FROM creatives_vault WHERE global_cr_id = ?", (global_cr_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="素材不存在")
        enforce_site_scope(user, row["site_id"])
        body = await request.json()
        reg = DynamicRegistry(con)
        res = register_creative_wa_leads(reg, global_cr_id, body)
        build_unified_leaderboard_view(reg, [row["site_id"]], apply_state_transitions=True, viewer_role=user["role"])
        app.state.auto_lifecycle.trigger_event(affected_date_pt=res.get("settlement_date_pt"))
        return res

    @app.post("/api/store/{site_id}/reclaim-ads")
    async def api_reclaim_wild_ads(site_id: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        body = await request.json()
        mappings = body.get("mappings") or ([body] if body.get("ad_id") else [])
        res = StoreLinkAPIClient(app.state.settings, con).sync_reclaimed_ads(site_id, mappings)
        app.state.auto_lifecycle.trigger_event()
        return res

    @app.get("/api/intraday/{site_id}")
    def api_intraday_clinic(site_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        return diagnose_intraday_diff(DynamicRegistry(con), site_id)

    # ---- Module 6: Dual-Stream Periodic Reports (DAILY / WEEKLY / MONTHLY) ----
    @app.post("/api/reports/generate")
    async def api_generate_report(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        target_uid = str(body.get("user_id") or user["user_id"]).strip()
        enforce_user_scope(user, target_uid)
        rpt = generate_periodic_report(
            app.state.settings,
            con,
            user_id=target_uid,
            report_type=str(body.get("report_type") or "DAILY"),
            period_key=body.get("period_key"),
            viewer_role=user["role"],
        )
        return {"ok": True, "report": rpt}

    @app.get("/api/reports/list")
    def api_list_reports(
        user_id: str | None = None,
        report_type: str | None = None,
        limit: int = 30,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        if user["role"] != "ADMIN":
            if user_id and user_id != user["user_id"]:
                raise HTTPException(status_code=403, detail="403 越权拦截：仅可查看本人周期报告")
            target_uid = user["user_id"]
        else:
            target_uid = user_id or None
        items = list_periodic_reports(con, user_id=target_uid, report_type=report_type, viewer_role=user["role"], limit=limit)
        return {"ok": True, "reports": items}

    @app.post("/api/reports/{report_id}/check-action")
    async def api_check_report_action(report_id: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        row = con.execute("SELECT user_id, report_type, period_key FROM buyer_periodic_reports WHERE report_id = ?", (report_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="未找到对应报告")
        enforce_user_scope(user, row["user_id"])
        body = await request.json()
        res = check_report_action_commitment(
            con,
            report_id=report_id,
            action_index=int(body.get("action_index", 0)),
            done=bool(body.get("done", True)),
        )
        app.state.auto_lifecycle.trigger_event(
            target_user_id=row["user_id"],
            affected_date_pt=str(row["period_key"])[:10] if row["report_type"] == "DAILY" else None,
        )
        return res

    # ---- Module 7: Double-Helix Local Persistent Memory & Parameter Tuning ----
    @app.get("/api/memory/personal")
    def api_list_personal_memory(user_id: str | None = None, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        target_uid = (user_id or user["user_id"]).strip()
        enforce_user_scope(user, target_uid)
        return {"ok": True, "user_id": target_uid, "memories": list_personal_memories(con, target_uid)}

    @app.post("/api/memory/personal/upsert")
    async def api_upsert_personal_memory(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        target_uid = str(body.get("user_id") or user["user_id"]).strip()
        enforce_user_scope(user, target_uid)
        if not body.get("title_cn") or not body.get("content_cn"):
            raise HTTPException(status_code=400, detail="请填写记忆标题与内容")
        mem = upsert_personal_memory(
            con,
            user_id=target_uid,
            memory_slot=str(body.get("memory_slot") or "STRENGTH_ZONE"),
            title_cn=str(body["title_cn"]),
            content_cn=str(body["content_cn"]),
            source_type=str(body.get("source_type") or "MANUAL"),
            source_ref_id=body.get("source_ref_id"),
            confidence=float(body.get("confidence", 0.88)),
            mem_id=body.get("mem_id"),
        )
        return {"ok": True, "memory": mem}

    @app.post("/api/memory/personal/{mem_id}/toggle")
    async def api_toggle_personal_memory(mem_id: int, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        row = con.execute("SELECT user_id FROM buyer_memory_vault WHERE mem_id = ?", (mem_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="记忆条目不存在")
        enforce_user_scope(user, row["user_id"])
        body = await request.json()
        return {"ok": True, "memory": toggle_personal_memory(con, mem_id, bool(body.get("is_active", True)))}

    @app.get("/api/memory/domain-rules")
    def api_list_domain_rules(status: str | None = None, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        return {
            "ok": True,
            "rules": list_domain_rules(con, status=status),
            "calibration_status": count_settled_clean_abo_creatives(con),
            "standup_radar": build_standup_supervision_radar(DynamicRegistry(con)) if user["role"] == "ADMIN" else None,
            "audit_logs": list_tuning_audit_logs(con) if user["role"] == "ADMIN" else [],
        }

    @app.post("/api/memory/domain-rules/upsert")
    async def api_upsert_playbook_rule(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        try:
            rule = upsert_playbook_rule(
                con,
                title_cn=str(body.get("title_cn") or ""),
                rule_text_cn=str(body.get("rule_text_cn") or ""),
                source_label=str(body.get("source_label") or "主管亲定"),
                rule_id=int(body["rule_id"]) if body.get("rule_id") else None,
            )
            return {"ok": True, "rule": rule, "rules": list_domain_rules(con)}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/memory/domain-rules/{rule_id}/toggle")
    async def api_toggle_playbook_rule(rule_id: int, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        try:
            rule = toggle_playbook_rule(con, rule_id, bool(body.get("is_active", True)))
            return {"ok": True, "rule": rule, "rules": list_domain_rules(con)}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.delete("/api/memory/domain-rules/{rule_id}")
    @app.post("/api/memory/domain-rules/{rule_id}/delete")
    def api_delete_playbook_rule(rule_id: int, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        try:
            res = delete_playbook_rule(con, rule_id)
            res["rules"] = list_domain_rules(con)
            return res
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/memory/domain-rules/mine")
    def api_mine_domain_rules(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        created = mine_domain_rule_proposals(DynamicRegistry(con))
        return {
            "ok": True,
            "proposed_count": len(created),
            "calibration_status": count_settled_clean_abo_creatives(con),
            "rules": list_domain_rules(con),
        }

    @app.post("/api/memory/domain-rules/{rule_id}/apply-tuning")
    def api_apply_domain_rule_tuning(rule_id: int, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        try:
            return apply_domain_rule_tuning(DynamicRegistry(con), rule_id, user["user_id"])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/memory/domain-rules/{rule_id}/rollback")
    def api_rollback_domain_rule_tuning(rule_id: int, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        try:
            return rollback_domain_rule_tuning(DynamicRegistry(con), rule_id, user["user_id"])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # ---- Module 8: Standalone Zero-Quota Creative Analysis & Optimization Lab ----
    @app.post("/api/creative-lab/analyze")
    async def api_creative_lab_analyze(
        scene_mode: str = Form("PRE_LAUNCH_DRAFT"),
        site_id: str = Form(""),
        target_country: str = Form("US"),
        primary_text: str = Form(""),
        headline_text: str = Form(""),
        description_text: str = Form(""),
        source_cr_id: str = Form(""),
        source_adlib_id: str = Form(""),
        file: UploadFile | None = File(None),
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        if site_id.strip():
            enforce_site_scope(user, site_id.strip())
        if source_cr_id.strip():
            r_cr = con.execute("SELECT site_id FROM creatives_vault WHERE global_cr_id = ?", (source_cr_id.strip(),)).fetchone()
            if r_cr:
                enforce_site_scope(user, r_cr["site_id"])
        img_bytes = await file.read() if file is not None else None
        try:
            return analyze_creative_standalone(
                app.state.settings,
                con,
                user_id=user["user_id"],
                viewer_role=user["role"],
                scene_mode=scene_mode,
                site_id=site_id.strip() or None,
                target_country=target_country,
                primary_text=primary_text,
                headline_text=headline_text,
                description_text=description_text,
                source_cr_id=source_cr_id.strip() or None,
                source_adlib_id=source_adlib_id.strip() or None,
                image_bytes=img_bytes,
                filename=(file.filename if file else "draft.png") or "draft.png",
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/creative-lab/history")
    def api_creative_lab_history(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        uid = None if user["role"] == "ADMIN" else user["user_id"]
        return {"ok": True, "history": list_creative_lab_history(con, user_id=uid, limit=25)}

    # ---- Module 9: Active Multi-Turn Review Hub ----
    @app.get("/api/review/presets")
    def api_review_presets(user=Depends(current_user)):
        return {"ok": True, "presets": get_presets_for_role(user["role"])}

    @app.get("/api/review/recommendations")
    def api_review_recommendations(days: int = 7, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        return get_smart_recommendations(app.state.settings, con, user, days=days)

    @app.post("/api/review/recommendations/prewarm")
    async def api_review_prewarm(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        days = int(body.get("days") or 7)
        # Clear existing bucket for this user so background thread regenerates fresh
        cache_p = app.state.settings.data_dir / "pregenerated_review_cache.json"
        if cache_p.exists():
            try:
                all_c = json.loads(cache_p.read_text(encoding="utf-8"))
                all_c.pop(f"{user['role']}:{user['user_id']}:{days}", None)
                cache_p.write_text(json.dumps(all_c, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass
        trigger_prewarm_in_background(app.state.settings, user, days=days)
        return get_smart_recommendations(app.state.settings, con, user, days=days)

    @app.post("/api/review/stream")
    async def api_review_stream(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        gen = stream_review_turn(
            app.state.settings,
            user_ctx=user,
            session_id=body.get("session_id") or None,
            question=str(body.get("question") or ""),
            preset_key=body.get("preset_key") or None,
            site_ids=body.get("site_ids") or None,
            days=int(body.get("days") or 7),
            selected_ad_ids=body.get("selected_ad_ids") or None,
            selected_cr_ids=body.get("selected_cr_ids") or None,
            country_code=body.get("country_code") or None,
            mode=str(body.get("mode") or "deep"),
        )
        return StreamingResponse(
            gen,
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/review/sessions")
    def api_list_review_sessions(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        return {"ok": True, "sessions": list_review_sessions(con, user, limit=25)}

    @app.get("/api/review/sessions/{session_id}")
    def api_get_review_session(session_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return {"ok": True, "session": get_review_session(con, session_id, user)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/review/sessions")
    async def api_create_review_session(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        try:
            sess = create_review_session(
                app.state.settings,
                con,
                user_ctx=user,
                site_ids=body.get("site_ids"),
                days=int(body.get("days") or 7),
                selected_ad_ids=body.get("selected_ad_ids"),
                selected_cr_ids=body.get("selected_cr_ids"),
                preset_key=body.get("preset_key"),
                question=body.get("question"),
                country_code=body.get("country_code"),
                mode=str(body.get("mode") or "deep"),
            )
            return {"ok": True, "session": sess}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))

    @app.post("/api/review/sessions/{session_id}/message")
    async def api_append_review_message(session_id: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        q = str(body.get("question") or "").strip()
        if not q:
            raise HTTPException(status_code=400, detail="请输入追问内容")
        try:
            sess = append_review_message(
                app.state.settings,
                con,
                session_id=session_id,
                user_ctx=user,
                question=q,
                preset_key=body.get("preset_key"),
                mode=str(body.get("mode") or "deep"),
            )
            return {"ok": True, "session": sess}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    # ---- Module 10 & 11: Multi-Tier SKU Price Sheet Importer, Cost Basis Switch & 3-Source Market Demand ----
    @app.post("/api/admin/skus/parse-preview")
    async def api_admin_sku_parse_preview(file: UploadFile = File(...), user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        raw = await file.read()
        fx = DynamicRegistry(con).get_float("fx_usd_cny", 6.67)
        try:
            return parse_sku_sheet_preview(raw, file.filename or "sku_sheet.xlsx", current_fx_usd_cny=fx)
        except TableParseError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/admin/skus/confirm-import")
    async def api_admin_sku_confirm_import(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        try:
            return confirm_sku_sheet_import(
                DynamicRegistry(con),
                rows=body.get("rows") or [],
                mapping=body.get("mapping") or {},
                cost_tier_columns=body.get("cost_tier_columns"),
                import_mode=str(body.get("import_mode") or "INCREMENTAL"),
                import_scope=body.get("import_scope"),
                cost_currency=body.get("cost_currency"),
                retail_currency=body.get("retail_currency"),
                fx_rate=float(body["fx_rate"]) if body.get("fx_rate") not in (None, "") else None,
                persist_fx_rate=bool(body.get("persist_fx_rate", False)),
                unknown_sku_policy=str(body.get("unknown_sku_policy") or "CREATE"),
                filename=str(body.get("filename") or "uploaded_sheet"),
            )
        except TableParseError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/admin/skus/snapshots")
    def api_admin_sku_snapshots(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        return {"ok": True, "snapshots": list_sku_import_snapshots(DynamicRegistry(con))}

    @app.post("/api/admin/skus/rollback")
    async def api_admin_sku_rollback(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        try:
            return rollback_sku_snapshot(DynamicRegistry(con), int(body.get("snapshot_index", 0)))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/admin/skus/export")
    def api_admin_sku_export(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        csv_bytes = export_sku_catalog_csv_bytes(DynamicRegistry(con))
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="sku_catalog_v31.csv"'},
        )

    @app.post("/api/admin/skus/cost-basis")
    async def api_admin_switch_cost_basis(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        reg = DynamicRegistry(con)
        key = str(body.get("active_cogs_basis_key") or "").strip()
        fx_val = body.get("fx_usd_cny")
        if not key and fx_val is None:
            raise HTTPException(status_code=400, detail="请指定 active_cogs_basis_key 或 fx_usd_cny")
        if key:
            reg.set_hyperparam("active_cogs_basis_key", key)
        if fx_val is not None:
            fx_num = float(fx_val)
            if fx_num <= 0:
                raise HTTPException(status_code=400, detail="汇率必须大于 0")
            reg.set_hyperparam("fx_usd_cny", round(fx_num, 4))
        active_key = str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")
        return {
            "ok": True,
            "active_cogs_basis_key": active_key,
            "fx_usd_cny": round(reg.get_float("fx_usd_cny", 6.67), 4),
            "sku_catalog": inspect_sku_catalog_anomalies(reg),
            "breakeven_us": dynamic_breakeven_cpa(reg, "US"),
            "simulated_profit_comparison": compute_simulated_orders_profit_comparison(reg),
        }

    @app.get("/api/skus/market-demand")
    def api_sku_market_demand(country_code: str = "US", days: int = 30, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        return rank_skus_by_market_demand_and_margin(DynamicRegistry(con), country_code=country_code, days=days, viewer_role=user["role"])

    # ---- Module 12: External Competitor Ad Library Quant Engine ----
    @app.post("/api/adlib/import")
    async def api_adlib_import(
        source_tool: str = Form("AUTO"),
        file: UploadFile = File(...),
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN")
        raw = await file.read()
        try:
            return ingest_adlib_file_bytes(app.state.settings, con, raw, filename=file.filename or "ads.json", source_tool=source_tool)
        except TableParseError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/adlib/tag-winners")
    async def api_adlib_tag_winners(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        return tag_competitor_winners_and_contrast(
            app.state.settings,
            con,
            limit=int(body.get("limit") or 60),
            retag_all=bool(body.get("retag_all", False)),
        )

    @app.get("/api/adlib/formulas")
    def api_adlib_formulas(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        return compute_competitor_formula_leaderboard(con)

    @app.post("/api/adlib/sync-sku-heat")
    def api_adlib_sync_sku_heat(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        return sync_external_sku_heat_to_catalog(DynamicRegistry(con))

    @app.post("/api/adlib/promote-formula")
    async def api_adlib_promote_formula(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        try:
            return promote_competitor_formula_to_domain_memory(
                DynamicRegistry(con),
                formula_id=str(body.get("formula_id") or ""),
                target_site_id=body.get("target_site_id"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # ---- Module 13: AI Contextual 5-Dimension Buyer Growth Diagnosis ----
    @app.post("/api/coaching/evaluate/{user_id}")
    def api_coaching_evaluate(user_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_user_scope(user, user_id)
        try:
            return {"ok": True, "evaluation": evaluate_buyer_growth_contextual(app.state.settings, con, user_id=user_id, viewer_role=user["role"])}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.get("/api/coaching/history/{user_id}")
    def api_coaching_history(user_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_user_scope(user, user_id)
        return {"ok": True, "user_id": user_id, "history": get_buyer_growth_history(con, user_id, limit=30, viewer_role=user["role"])}

    # ---- Calibration & Cross-Site Safe Remix ----
    @app.post("/api/admin/calibrate-rubric")
    async def api_admin_calibrate(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        reg = DynamicRegistry(con)
        cal = run_weekly_rubric_calibration(reg, force_settle=bool(body.get("force_settle")))
        return {"ok": True, "calibration": cal}

    @app.post("/api/admin/approve-rubric")
    def api_admin_approve_rubric(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        return approve_proposed_weights(DynamicRegistry(con))

    @app.post("/api/admin/rollback-rubric")
    def api_admin_rollback_rubric(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        return rollback_weights_to_initial(DynamicRegistry(con))

    @app.post("/api/admin/clone-1-to-n")
    async def api_admin_clone_1_to_n(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        seed_id = str(body.get("seed_global_cr_id") or "").strip()
        if not seed_id:
            raise HTTPException(status_code=400, detail="请指定要改款的爆款素材编号")
        try:
            return dispatch_heterogeneous_clone_workorders(
                DynamicRegistry(con),
                seed_id,
                selected_sku_codes=body.get("selected_sku_codes"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # ---- Dual-Leaderboard Horse-Racing Engine, Promotion, Blacklist & Heterogeneous Clone Workorders (`TECH` -> 403) ----
    @app.get("/api/horse-race/war-room")
    def api_horse_race_war_room(
        site_id: str = "",
        country_code: str = "",
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        reg = DynamicRegistry(con)
        if user["role"] == "ADMIN":
            scoped = [site_id.strip()] if site_id.strip() else None
        else:
            allowed = user.get("allowed_site_ids") or []
            if site_id.strip():
                enforce_site_scope(user, site_id.strip())
                scoped = [site_id.strip()]
            else:
                scoped = allowed
        return build_horse_race_war_room(
            reg,
            site_ids=scoped,
            viewer_role=user["role"],
            country_filter=country_code.strip() or None,
        )

    @app.post("/api/horse-race/promote")
    async def api_horse_race_promote(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        cr_id = str(body.get("global_cr_id") or "").strip()
        if not cr_id:
            raise HTTPException(status_code=400, detail="请指定待晋升素材编号")
        row = con.execute("SELECT site_id FROM creatives_vault WHERE global_cr_id = ?", (cr_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="未找到对应素材")
        enforce_site_scope(user, row["site_id"])
        try:
            return promote_creative_to_main(
                DynamicRegistry(con),
                cr_id,
                post_id=str(body.get("post_id") or "").strip(),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/horse-race/blacklist")
    async def api_horse_race_blacklist(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        cr_id = str(body.get("global_cr_id") or "").strip()
        if not cr_id:
            raise HTTPException(status_code=400, detail="请指定已证伪素材编号")
        row = con.execute("SELECT site_id FROM creatives_vault WHERE global_cr_id = ?", (cr_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="未找到对应素材")
        enforce_site_scope(user, row["site_id"])
        try:
            return confirm_falsified_to_blacklist(
                DynamicRegistry(con),
                cr_id,
                reason_cn=str(body.get("reason_cn") or "满窗0意向"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/horse-race/dispatch-clones")
    async def api_horse_race_dispatch_clones(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        seed_id = str(body.get("seed_global_cr_id") or "").strip()
        if not seed_id:
            raise HTTPException(status_code=400, detail="请指定冠军母本素材编号")
        try:
            return dispatch_heterogeneous_clone_workorders(
                DynamicRegistry(con),
                seed_id,
                selected_sku_codes=body.get("selected_sku_codes"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/horse-race/workorders")
    def api_horse_race_workorders(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        scoped = None if user["role"] == "ADMIN" else (user.get("allowed_site_ids") or [])
        return {"ok": True, "workorders": list_clone_workorders(con, site_ids=scoped, viewer_role=user["role"])}

    @app.post("/api/wa-inquiries/ingest")
    async def api_ingest_wa_inquiry(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        sid = str(body.get("site_id") or "").strip()
        if not sid:
            raise HTTPException(status_code=400, detail="缺少 site_id")
        enforce_site_scope(user, sid)
        return ingest_whatsapp_inquiry(DynamicRegistry(con), body)

    @app.post("/api/admin/legacy-migrate")
    async def api_admin_legacy_migrate(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        folder_str = str(body.get("legacy_folder") or "").strip()
        if folder_str:
            p = Path(folder_str)
            if not p.exists():
                raise HTTPException(status_code=400, detail=f"指定的历史导入目录不存在: {folder_str}")
            return import_legacy_folder(app.state.settings, con, p, default_site_id=body.get("default_site_id"))
        return reconcile_and_migrate_workspace_legacy_data(app.state.settings, con)

    # ---- Admin Dynamic Configuration Endpoints ----
    @app.post("/api/admin/hyperparams")
    async def api_admin_set_hyperparam(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        key = str(body.get("config_key") or "").strip()
        if not key or "value" not in body:
            raise HTTPException(status_code=400, detail="缺少 config_key 或 value")
        reg = DynamicRegistry(con)
        reg.set_hyperparam(key, body["value"], body.get("description_cn"))
        rescrubbed = 0
        if key == "test_account_patterns_json":
            rescrubbed = rescrub_historical_orders(reg)
        return {"ok": True, "config_key": key, "rescrubbed_orders": rescrubbed}

    @app.post("/api/admin/country-rules")
    async def api_admin_upsert_country(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        if not body.get("country_code"):
            raise HTTPException(status_code=400, detail="缺少国家代码 country_code")
        return {"ok": True, "rule": DynamicRegistry(con).upsert_country_rule(body)}

    @app.post("/api/admin/payment-channels")
    async def api_admin_upsert_channel(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        if not body.get("channel_code"):
            raise HTTPException(status_code=400, detail="缺少通道代码 channel_code")
        return {"ok": True, "channel": DynamicRegistry(con).upsert_payment_channel(body)}

    @app.post("/api/admin/lexicon")
    async def api_admin_add_lexicon(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        if not body.get("pattern_text") or not body.get("entry_type"):
            raise HTTPException(status_code=400, detail="缺少词条类型或匹配规则")
        entry = DynamicRegistry(con).add_lexicon_entry(
            entry_type=body["entry_type"],
            pattern_text=body["pattern_text"],
            severity=body.get("severity") or "HARD_BLOCK",
            scope_site_id=body.get("scope_site_id"),
            reason_note=body.get("reason_note") or "",
        )
        return {"ok": True, "entry": entry}

    @app.post("/api/admin/lexicon/{lexicon_id}/toggle")
    async def api_admin_toggle_lexicon(lexicon_id: int, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        DynamicRegistry(con).toggle_lexicon_entry(lexicon_id, bool(body.get("is_active", True)))
        return {"ok": True}

    @app.post("/api/admin/sites")
    async def api_admin_upsert_site(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        sid = str(body.get("site_id") or "").strip().lower()
        if not sid:
            rows = con.execute("SELECT site_id FROM sites").fetchall()
            nums = [int(r["site_id"][1:]) for r in rows if r["site_id"].startswith("s") and r["site_id"][1:].isdigit()]
            sid = f"s{(max(nums or [10]) + 1):04d}"

        existing = con.execute("SELECT * FROM sites WHERE site_id = ?", (sid,)).fetchone()
        base = dict(existing) if existing else {
            "site_id": sid,
            "site_display_name": body.get("site_display_name") or f"新站点 · {sid}",
            "current_brand_name": body.get("current_brand_name") or "NewPeptBrand",
            "active_clean_domain": body.get("active_clean_domain") or f"{sid}.example.com",
            "has_cloak_enabled": 1,
            "allowed_devices_json": '["mobile"]',
            "allowed_publishers_json": '["facebook","instagram"]',
            "default_age_range": "30-65+",
            "store_api_base_url": f"local://mock-store/{sid}",
            "store_api_hmac_secret": f"hmac_{sid}_secret",
            "capi_primary_slot": f"{sid}_slot_01",
            "daily_budget_cap_usd": 250.0,
            "secondary_geo_cap_usd": 40.0,
            "active_promos_json": '{"max_equiv_discount_pct":15.0,"allow_free_samples":false}',
            "is_active": 1,
        }
        if "allowed_devices" in body and isinstance(body["allowed_devices"], list):
            body["allowed_devices_json"] = json.dumps(body["allowed_devices"])
        if "active_promos" in body and isinstance(body["active_promos"], dict):
            body["active_promos_json"] = json.dumps(body["active_promos"], ensure_ascii=False)
        merged = {**base, **{k: v for k, v in body.items() if k in base and v is not None}, "site_id": sid, "updated_at": utc_now_iso()}

        con.execute(
            """
            INSERT INTO sites (
                site_id, site_display_name, current_brand_name, active_clean_domain, has_cloak_enabled,
                allowed_devices_json, allowed_publishers_json, default_age_range,
                store_api_base_url, store_api_hmac_secret, capi_primary_slot,
                daily_budget_cap_usd, secondary_geo_cap_usd, active_promos_json, is_active, updated_at
            ) VALUES (
                :site_id, :site_display_name, :current_brand_name, :active_clean_domain, :has_cloak_enabled,
                :allowed_devices_json, :allowed_publishers_json, :default_age_range,
                :store_api_base_url, :store_api_hmac_secret, :capi_primary_slot,
                :daily_budget_cap_usd, :secondary_geo_cap_usd, :active_promos_json, :is_active, :updated_at
            )
            ON CONFLICT(site_id) DO UPDATE SET
                site_display_name = excluded.site_display_name,
                current_brand_name = excluded.current_brand_name,
                active_clean_domain = excluded.active_clean_domain,
                has_cloak_enabled = excluded.has_cloak_enabled,
                allowed_devices_json = excluded.allowed_devices_json,
                store_api_base_url = excluded.store_api_base_url,
                daily_budget_cap_usd = excluded.daily_budget_cap_usd,
                secondary_geo_cap_usd = excluded.secondary_geo_cap_usd,
                active_promos_json = excluded.active_promos_json,
                is_active = excluded.is_active,
                updated_at = excluded.updated_at
            """,
            merged,
        )
        con.commit()
        if body.get("primary_user_id"):
            DynamicRegistry(con).assign_or_handover_site(sid, body["primary_user_id"], "PRIMARY_BUYER", assigned_by=user["user_id"])
        return {"ok": True, "site_id": sid}

    @app.post("/api/admin/users")
    async def api_admin_create_user(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        role = str(body.get("role") or "BUYER").strip().upper()
        if role != "BUYER":
            raise HTTPException(status_code=400, detail="此接口仅允许创建或编辑一线投手(BUYER)账号")
        existing_uid = str(body.get("user_id") or "").strip()
        existing = con.execute("SELECT * FROM users_and_buyers WHERE user_id = ?", (existing_uid,)).fetchone() if existing_uid else None

        if existing:
            prev = dict(existing)
            if str(prev.get("role") or "").upper() != "BUYER":
                raise HTTPException(status_code=400, detail="此接口仅允许创建或编辑一线投手(BUYER)账号")
            bcode = str(body.get("buyer_code") or prev["buyer_code"]).strip().upper()
            dname = str(body.get("display_name") or prev["display_name"]).strip()
            uname = str(body.get("username") or prev["username"]).strip()
            dup_other = con.execute(
                "SELECT user_id FROM users_and_buyers WHERE (LOWER(username) = LOWER(?) OR UPPER(buyer_code) = UPPER(?)) AND user_id != ?",
                (uname, bcode, existing_uid),
            ).fetchone()
            if dup_other:
                raise HTTPException(status_code=400, detail="该投手短码或登录名已存在")
            pwd_raw = str(body.get("password") or "").strip()
            pwd_hash = hash_password(pwd_raw) if pwd_raw else prev["password_hash"]
            quota = int(body["weekly_explore_quota"]) if body.get("weekly_explore_quota") is not None else int(prev["weekly_explore_quota"] or 2)
            is_act = (1 if body["is_active"] else 0) if "is_active" in body else int(prev["is_active"])
            con.execute(
                """
                UPDATE users_and_buyers
                SET username = ?, buyer_code = ?, display_name = ?, password_hash = ?,
                    weekly_explore_quota = ?, is_active = ?
                WHERE user_id = ?
                """,
                (uname, bcode, dname, pwd_hash, quota, is_act, existing_uid),
            )
            con.commit()
            if body.get("site_id"):
                DynamicRegistry(con).assign_or_handover_site(str(body["site_id"]).strip(), existing_uid, "PRIMARY_BUYER", assigned_by=user["user_id"])
            return {"ok": True, "user_id": existing_uid, "buyer_code": bcode, "updated": True}

        bcode = str(body.get("buyer_code") or "").strip().upper()
        if not bcode:
            raise HTTPException(status_code=400, detail="请输入投手短码（如 ZS）")
        dname = str(body.get("display_name") or bcode).strip()
        pwd = str(body.get("password") or "buyer123").strip() or "buyer123"
        uid = existing_uid or f"u_{bcode.lower()}"
        uname = str(body.get("username") or bcode).strip()
        dup = con.execute(
            "SELECT user_id FROM users_and_buyers WHERE user_id = ? OR LOWER(username) = LOWER(?) OR UPPER(buyer_code) = UPPER(?)",
            (uid, uname, bcode),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail="该投手短码或登录名已存在")
        con.execute(
            """
            INSERT INTO users_and_buyers (
                user_id, username, buyer_code, display_name, role, password_hash,
                weekly_explore_quota, weekly_explore_used, shift_schedule_json, persona_tags_json,
                onboarding_done, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, '{}', '[]', 0, 1, ?)
            """,
            (uid, uname, bcode, dname, role, hash_password(pwd), int(body.get("weekly_explore_quota", 2)), utc_now_iso()),
        )
        con.commit()
        if body.get("site_id"):
            DynamicRegistry(con).assign_or_handover_site(str(body["site_id"]).strip(), uid, "PRIMARY_BUYER", assigned_by=user["user_id"])
        if role == "BUYER":
            ensure_buyer_reports_fast(app.state.settings, con, uid, viewer_role="ADMIN")
            app.state.auto_lifecycle.trigger_event(target_user_id=uid)
        return {"ok": True, "user_id": uid, "buyer_code": bcode, "created": True}

    @app.delete("/api/admin/users/{target_user_id}")
    def api_admin_delete_user(target_user_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        uid = target_user_id.strip()
        if uid == "u_admin" or uid == user["user_id"]:
            raise HTTPException(status_code=400, detail="不可删除当前管理员账号")
        has_ads = con.execute("SELECT 1 FROM ad_insights_snapshots WHERE user_id_at_time = ? LIMIT 1", (uid,)).fetchone()
        has_ords = con.execute("SELECT 1 FROM unified_orders WHERE user_id_at_time = ? LIMIT 1", (uid,)).fetchone()
        now = utc_now_iso()
        con.execute("UPDATE site_buyer_assignments SET effective_to_gmt = ? WHERE user_id = ? AND effective_to_gmt IS NULL", (now, uid))
        if has_ads or has_ords:
            # Preserve historical P&L attribution while hiding from active team roster
            con.execute("UPDATE users_and_buyers SET is_active = 0 WHERE user_id = ?", (uid,))
            con.commit()
            return {"ok": True, "user_id": uid, "mode": "ARCHIVED_WITH_HISTORY"}
        for tbl in ("buyer_memory_vault", "buyer_periodic_reports", "buyer_growth_evaluations", "creative_lab_analyses", "site_buyer_assignments"):
            con.execute(f"DELETE FROM {tbl} WHERE user_id = ?", (uid,))
        con.execute("DELETE FROM ai_review_messages WHERE session_id IN (SELECT session_id FROM ai_review_sessions WHERE user_id = ?)", (uid,))
        con.execute("DELETE FROM ai_review_sessions WHERE user_id = ?", (uid,))
        con.execute("UPDATE creatives_vault SET created_by_user_id = NULL WHERE created_by_user_id = ?", (uid,))
        con.execute("DELETE FROM users_and_buyers WHERE user_id = ?", (uid,))
        con.commit()
        return {"ok": True, "user_id": uid, "mode": "DELETED"}

    @app.post("/api/admin/assignments")
    async def api_admin_assign_site(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        sid = str(body.get("site_id") or "").strip()
        uid = str(body.get("user_id") or "").strip()
        arole = str(body.get("assignment_role") or "PRIMARY_BUYER").strip().upper()
        if not sid or not uid:
            raise HTTPException(status_code=400, detail="缺少 site_id 或 user_id")
        rec = DynamicRegistry(con).assign_or_handover_site(
            site_id=sid,
            new_user_id=uid,
            assignment_role=arole,
            roxy_folder_code=str(body.get("roxy_folder_code") or ""),
            assigned_by=user["user_id"],
            at_gmt=body.get("at_gmt"),
        )
        return {"ok": True, "assignment": rec}

    @app.post("/api/admin/accounts-ledger")
    async def api_admin_upsert_ad_account(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        acc_id = str(body.get("ad_account_id") or "").strip()
        sid = str(body.get("site_id") or "").strip()
        if not acc_id or not sid:
            raise HTTPException(status_code=400, detail="缺少 ad_account_id 或 site_id")
        con.execute(
            """
            INSERT INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, total_topup_usd, unexported_burn_usd, refundable_bal_usd, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(ad_account_id) DO UPDATE SET
                site_id = excluded.site_id,
                vendor_code = excluded.vendor_code,
                owner_entity_name = excluded.owner_entity_name,
                topup_fee_rate = excluded.topup_fee_rate,
                account_timezone = excluded.account_timezone,
                account_status = excluded.account_status,
                total_topup_usd = excluded.total_topup_usd,
                unexported_burn_usd = excluded.unexported_burn_usd,
                refundable_bal_usd = excluded.refundable_bal_usd,
                updated_at = excluded.updated_at
            """,
            (
                acc_id,
                sid,
                str(body.get("vendor_code") or "HS1"),
                str(body.get("owner_entity_name") or "Entity LLC"),
                float(body.get("topup_fee_rate", 0.05)),
                str(body.get("account_timezone") or "America/Los_Angeles"),
                str(body.get("account_status") or "ACTIVE").upper(),
                float(body.get("total_topup_usd", 0.0)),
                float(body.get("unexported_burn_usd", 0.0)),
                float(body.get("refundable_bal_usd", 0.0)),
                utc_now_iso(),
            ),
        )
        con.commit()
        return {"ok": True, "ad_account_id": acc_id}

    @app.post("/api/admin/skus")
    async def api_admin_upsert_sku(request: Request, user=Depends(current_user), con=Depends(get_db)):
        """Supports inline spreadsheet editing & creation with unified SKU short code + full name and CNY/USD conversion."""
        enforce_roles(user, "ADMIN")
        body = await request.json()
        code = str(body.get("sku_code") or "").strip().upper()
        if not code:
            raise HTTPException(status_code=400, detail="缺少 SKU 简称 (sku_code)")

        reg = DynamicRegistry(con)
        fx = reg.get_float("fx_usd_cny", 6.67)
        cost_curr_in = str(body.get("cost_currency") or "").strip().upper()
        retail_curr_in = str(body.get("retail_currency") or "").strip().upper()

        existing = con.execute("SELECT * FROM sku_catalog_margins WHERE sku_code = ?", (code,)).fetchone()
        prev = dict(existing) if existing else {}
        tiers: dict[str, float] = {}
        if prev.get("cost_tiers_json"):
            try:
                tiers = json.loads(prev["cost_tiers_json"])
            except ValueError:
                tiers = {}

        def _to_cny(val: Any) -> float:
            fv = float(val)
            return round(fv * fx, 2) if cost_curr_in == "USD" else round(fv, 2)

        if isinstance(body.get("cost_tiers"), dict):
            for tk, tv in body["cost_tiers"].items():
                if tv is not None and str(tv).strip() != "":
                    tiers[str(tk)] = _to_cny(tv)

        for std_col in ("cost_1box_cny", "cost_50box_cny", "cost_100box_cny", "cost_custom_cny"):
            if std_col in body:
                raw_v = body.get(std_col)
                if raw_v is None or str(raw_v).strip() == "":
                    tiers.pop(std_col, None)
                else:
                    fv = _to_cny(raw_v)
                    if fv > 0:
                        tiers[std_col] = fv
                    else:
                        tiers.pop(std_col, None)

        c100 = tiers.get("cost_100box_cny")
        if c100 is None:
            c100 = float(prev["cost_100box_cny"]) if ("cost_100box_cny" not in body and prev.get("cost_100box_cny") is not None) else (min(tiers.values()) if tiers else 0.0)
            if c100 > 0:
                tiers["cost_100box_cny"] = round(c100, 2)
        c1 = tiers.get("cost_1box_cny") if "cost_1box_cny" in tiers else (prev.get("cost_1box_cny") if "cost_1box_cny" not in body else None)
        c50 = tiers.get("cost_50box_cny") if "cost_50box_cny" in tiers else (prev.get("cost_50box_cny") if "cost_50box_cny" not in body else None)
        ccust = tiers.get("cost_custom_cny") if "cost_custom_cny" in tiers else (prev.get("cost_custom_cny") if "cost_custom_cny" not in body else None)
        if c1 is None and tiers:
            c1 = max(tiers.values())
        if c50 is None and c100 > 0:
            c50 = c100

        # Unified Product Full Name (`product_full_name`)
        if "product_full_name" in body and str(body.get("product_full_name") or "").strip():
            full_name = str(body["product_full_name"]).strip()
            name_en = str(body.get("product_name_en") or full_name).strip()
            name_cn = str(body.get("product_name_cn") or full_name).strip()
        elif body.get("product_name_en") or body.get("product_name_cn"):
            name_en = str(body.get("product_name_en") or body.get("product_name_cn") or code).strip()
            name_cn = str(body.get("product_name_cn") or body.get("product_name_en") or code).strip()
            full_name = name_en
        else:
            full_name = str(prev.get("product_full_name") or prev.get("product_name_en") or prev.get("product_name_cn") or code)
            name_en = str(prev.get("product_name_en") or full_name)
            name_cn = str(prev.get("product_name_cn") or full_name)

        raw_spec = str(body.get("spec_label") or "").strip() if "spec_label" in body else ""
        if raw_spec:
            spec_lbl = raw_spec
        elif "spec_label" in body and not raw_spec:
            spec_lbl = extract_spec_from_name(full_name) or "-"
        else:
            spec_lbl = str(prev.get("spec_label") or "") or extract_spec_from_name(full_name) or "-"

        # Retail selling price (`retail_price` or `retail_price_usd`; supports 0 = `待配售价` and CNY -> USD conversion)
        if "retail_price" in body or "retail_price_usd" in body:
            raw_ret = body.get("retail_price") if "retail_price" in body else body.get("retail_price_usd")
            if raw_ret is None or str(raw_ret).strip() == "":
                retail_usd = 0.0
            else:
                rf = float(raw_ret)
                retail_usd = round(rf / max(0.01, fx), 2) if (rf > 0 and retail_curr_in == "CNY") else round(max(0.0, rf), 2)
        else:
            retail_usd = float(prev.get("retail_price_usd") or 0.0)

        saved_cost_curr = cost_curr_in if cost_curr_in in ("CNY", "USD") else str(prev.get("cost_currency") or "CNY")
        saved_ret_curr = retail_curr_in if retail_curr_in in ("USD", "CNY") else str(prev.get("retail_currency") or "USD")

        pref_key = body.get("preferred_cost_key") if "preferred_cost_key" in body else prev.get("preferred_cost_key")
        if pref_key and str(pref_key).upper() == "FOLLOW_GLOBAL":
            pref_key = None

        ext_heat = str(body.get("external_market_heat") or prev.get("external_market_heat") or "NORMAL").upper()
        is_pinned = 1 if (body["is_manual_pinned"] if "is_manual_pinned" in body else prev.get("is_manual_pinned", 0)) else 0
        is_promoted = 1 if (body["is_promoted_focus"] if "is_promoted_focus" in body else prev.get("is_promoted_focus", 1)) else 0

        con.execute(
            """
            INSERT INTO sku_catalog_margins (
                sku_code, product_full_name, product_name_en, product_name_cn, spec_label,
                retail_price_usd, retail_currency, cost_currency,
                cost_1box_cny, cost_50box_cny, cost_100box_cny, cost_custom_cny, cost_tiers_json,
                preferred_cost_key, external_market_heat, is_manual_pinned, pricing_warning_tag, is_promoted_focus, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?)
            ON CONFLICT(sku_code) DO UPDATE SET
                product_full_name = excluded.product_full_name,
                product_name_en = excluded.product_name_en,
                product_name_cn = excluded.product_name_cn,
                spec_label = excluded.spec_label,
                retail_price_usd = excluded.retail_price_usd,
                retail_currency = excluded.retail_currency,
                cost_currency = excluded.cost_currency,
                cost_1box_cny = excluded.cost_1box_cny,
                cost_50box_cny = excluded.cost_50box_cny,
                cost_100box_cny = excluded.cost_100box_cny,
                cost_custom_cny = excluded.cost_custom_cny,
                cost_tiers_json = excluded.cost_tiers_json,
                preferred_cost_key = excluded.preferred_cost_key,
                external_market_heat = excluded.external_market_heat,
                is_manual_pinned = excluded.is_manual_pinned,
                is_promoted_focus = excluded.is_promoted_focus,
                updated_at = excluded.updated_at
            """,
            (
                code,
                full_name,
                name_en,
                name_cn,
                spec_lbl,
                retail_usd,
                saved_ret_curr,
                saved_cost_curr,
                float(c1) if c1 is not None else None,
                float(c50) if c50 is not None else None,
                float(c100 or 0.0),
                float(ccust) if ccust is not None else None,
                json.dumps(tiers, ensure_ascii=False),
                pref_key,
                ext_heat,
                is_pinned,
                is_promoted,
                utc_now_iso(),
            ),
        )
        con.commit()
        return {
            "ok": True,
            "sku_code": code,
            "sku_catalog": inspect_sku_catalog_anomalies(reg),
            "breakeven_us": dynamic_breakeven_cpa(reg, "US"),
        }

    @app.delete("/api/admin/skus/{sku_code}")
    def api_admin_delete_sku(sku_code: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        con.execute("DELETE FROM sku_catalog_margins WHERE sku_code = ?", (sku_code.strip().upper(),))
        con.commit()
        return {"ok": True, "deleted": sku_code.strip().upper()}

    # ---- TECH Exclusive Console: Scrapers, AI Keys & Sanitized Site Health (`TECH` ONLY; `ADMIN` & `BUYER` -> 403) ----
    @app.get("/api/tech/overview")
    def api_tech_overview(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "TECH")
        return get_tech_console_overview(app.state.settings, con)

    @app.get("/api/tech/topology-health")
    def api_tech_topology_health(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "TECH", "ADMIN")
        return audit_data_topology_health(con)

    @app.post("/api/tech/scrapers/config")
    async def api_tech_scrapers_config(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "TECH")
        body = await request.json()
        return {"ok": True, "scrapers": save_scrapers_config(app.state.settings, body, con=con)}

    @app.post("/api/tech/scrapers/test")
    async def api_tech_scrapers_test(request: Request, user=Depends(current_user)):
        enforce_roles(user, "TECH")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        return test_scraper_provider(
            app.state.settings,
            provider=body.get("provider"),
            keyword=str(body.get("keyword") or "Lyophilized Peptides"),
            country=str(body.get("country") or "US"),
            override_config=body.get("override_config"),
        )

    @app.post("/api/tech/scrapers/run")
    async def api_tech_scrapers_run(request: Request, user=Depends(current_user)):
        enforce_roles(user, "TECH")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if body.get("async_bg"):
            started = app.state.intel_daemon.trigger_async(trigger_source="tech_ui")
            return {"ok": True, "async_started": started, "note": "采集与去重AI打标流水线已在后台启动" if started else "当前已有采集任务正在执行"}
        return run_collection_pipeline(
            app.state.settings,
            trigger_source="tech_manual",
            max_keywords_limit=int(body["max_keywords"]) if body.get("max_keywords") else None,
        )

    @app.get("/api/ai/config")
    def api_get_ai_config(user=Depends(current_user)):
        enforce_roles(user, "TECH")
        return {"ok": True, "ai_status": LLMRouter(app.state.settings).public_status(is_admin=True)}

    @app.post("/api/ai/config")
    @app.post("/api/tech/llm-config")
    @app.post("/api/admin/llm-config")
    @app.post("/api/admin/gemini-config")
    async def api_tech_llm_config(request: Request, user=Depends(current_user)):
        enforce_roles(user, "TECH")
        body = await request.json()
        status = LLMRouter(app.state.settings).save_config(body)
        return {"ok": True, "ai_status": status}

    @app.post("/api/ai/test")
    @app.post("/api/tech/llm-test")
    @app.post("/api/admin/llm-test")
    async def api_tech_llm_test(request: Request, user=Depends(current_user)):
        enforce_roles(user, "TECH")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        return LLMRouter(app.state.settings).test_connection(body)

    # ---- ADMIN Exclusive Competitor Original Image Gallery & AI Learning (`ADMIN` ONLY; `TECH` & `BUYER` -> 403) ----
    @app.get("/api/intel/gallery")
    def api_intel_gallery(
        visual_category: str = "",
        funnel_type: str = "",
        country: str = "",
        min_days: int = 0,
        starred_only: bool = False,
        q: str = "",
        sort_by: str = "days",
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN")
        return get_intel_gallery(
            con,
            visual_category=visual_category,
            funnel_type=funnel_type,
            country=country,
            min_days=min_days,
            starred_only=starred_only,
            q=q,
            sort_by=sort_by,
        )

    @app.post("/api/intel/star")
    async def api_intel_star(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        cid = int(body.get("id") or 0)
        if cid <= 0:
            raise HTTPException(status_code=400, detail="缺少有效同行素材 id")
        try:
            return toggle_intel_creative_star(
                con,
                cid,
                starred=body.get("starred"),
                archived=body.get("archived"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/intel/dispatch-imitate")
    async def api_intel_dispatch_imitate(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        intel_id = int(body.get("intel_id") or body.get("id") or 0)
        if intel_id <= 0:
            raise HTTPException(status_code=400, detail="请指定要派发仿拍的外部同行卡片 ID")
        try:
            return dispatch_external_peer_imitate_workorders(
                DynamicRegistry(con),
                intel_id,
                target_site_ids=body.get("target_site_ids"),
                selected_sku_codes=body.get("selected_sku_codes"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/intel/synthesize")
    async def api_intel_synthesize(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        return synthesize_intel_trends(
            app.state.settings,
            con,
            min_days=int(body.get("min_days", 3)),
            save_to_global_memory=bool(body.get("save_to_memory", True)),
        )

    @app.get("/intel-media/{subpath:path}")
    def api_intel_media(subpath: str, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "TECH")
        base_dir = app.state.settings.intel_media_dir.resolve()
        target = (base_dir / subpath).resolve()
        if not target.is_relative_to(base_dir) or not _is_within_allowed_roots(target) or not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="未找到同行原图文件")
        return FileResponse(str(target), headers=_safe_media_headers)

    # ---- Strict RBAC Guards on Financial / Executive Alias Routes (`TECH` strictly 403!) ----
    @app.get("/api/data")
    @app.get("/doc/team")
    @app.get("/api/cap")
    @app.post("/api/cap")
    @app.get("/api/memory/global")
    def api_financial_exec_rbac_guard(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        return {"ok": True, "dual_roi_ledger": compute_dual_roi_ledger(DynamicRegistry(con))}

    @app.get("/api/buyer/report")
    def api_buyer_report_rbac_guard(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        uid = None if user["role"] == "ADMIN" else user["user_id"]
        return {"ok": True, "reports": list_periodic_reports(con, user_id=uid, viewer_role=user["role"], limit=20)}

    return app


app = create_app()
