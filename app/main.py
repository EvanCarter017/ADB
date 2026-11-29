"""FastAPI Application & Role-Scoped Gateway (`app/main.py`).
Peptides Ad Brain V3.1 — Plain-Language UI · Pacific Time Settlement · Dual-Stream Reports
· Double-Helix Persistent SQLite Memory · Standalone Creative Lab · Active Review Hub
· Multi-Tier SKU Cost Basis · External Competitor Ad Library Quant Learning.
"""
from __future__ import annotations

import asyncio
import json
import re
import weakref
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

_ASYNC_MEDIA_POOLS: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()

from .ai.battle_planner import generate_ai_site_battle_plan
from .engines.ai_job_manager import AIJobManager
from .ai.buyer_coach import (
    build_buyer_radar_and_coaching,
    evaluate_buyer_growth_contextual,
    get_buyer_growth_history,
)
from .ai.creative_analyzer import (
    analyze_creative_standalone,
    generate_creative_lab_image,
    list_creative_lab_history,
)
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
    add_or_upsert_daily_commitment,
    build_report_generation_heatmap,
    check_report_action_commitment,
    exempt_dead_asset_commitments,
    generate_periodic_report,
    list_periodic_reports,
)
from .ai.horse_race_reuse_advisor import (
    diagnose_horse_race_reuse_plan,
    dispatch_reuse_prescriptions_to_buyers,
)
from .ai.pre_launch_gate import (
    audit_and_prepare_link_package,
    confirm_and_issue_store_link,
    generate_companion_copy_for_creative,
    run_creative_precheck,
)
from .ai.visual_exclusivity_lock import build_admin_skin_heatmap_matrix, get_occupied_visual_skins
from .ai.review_hub import (
    append_review_message,
    attach_review_session_stream,
    build_standup_supervision_radar,
    create_review_session,
    delete_review_session,
    get_presets_for_role,
    get_review_session,
    get_smart_recommendations,
    list_review_sessions,
    prewarm_recommendations_sync,
    rename_review_session,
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
from .config.dynamic_registry import (
    ACCOUNT_STATUS_LABELS_CN,
    OPERABLE_ACCOUNT_STATUSES,
    OPERABLE_SITE_STATUSES,
    SITE_STATUS_LABELS_CN,
    DynamicRegistry,
    is_account_operable,
    is_site_operable,
    normalize_account_status,
    normalize_site_status,
    utc_now_iso,
)
from .db.schema import connect_db, init_schema
from .db.seed import seed_demo_operational_records, seed_factory_defaults
from .engines.auto_lifecycle import AutoLifecycleController, ensure_buyer_reports_fast
from .engines.intel_cross_analyzer import analyze_external_ad_vs_store
from .engines.upload_diagnoser import (
    build_gene_learning_flywheel_summary,
    build_post_upload_joint_diagnosis,
    generate_post_upload_ai_verdict,
)
from .engines.bayes_creative_recommender import (
    adopt_prescription_for_link_studio,
    dismiss_prescription,
    generate_creative_prescriptions,
    list_site_prescriptions,
)
from .engines.cockpit_builder import (
    build_admin_overview_charts,
    build_buyer_cockpit,
    build_cockpit_period_board,
)
from .engines.evidence_builder import SENSITIVE_ORDER_FIELDS
from .engines.intraday_clinic import diagnose_intraday_diff
from .engines.knowledge_calibrator import (
    OBJECTION_CATEGORY_META,
    apply_knowledge_sync_batch,
    ensure_knowledge_vault_initialized,
    extract_voc_from_chat_batch,
    increment_voc_hit,
    rollback_knowledge_sync_batch,
    stage_weekly_knowledge_sync,
    submit_voc_quick_tag,
)
from .engines.door_opener_matrix import build_door_opener_matrix
from .engines.evidence_builder import build_unpaid_three_bucket_radar
from .engines.margin_and_breakeven import (
    compute_company_scaling_roas_sandbox,
    compute_dual_roi_ledger,
    compute_payment_gateway_baselines,
    compute_simulated_orders_profit_comparison,
    dynamic_breakeven_cpa,
    get_available_cost_basis_keys,
    inspect_sku_catalog_anomalies,
    recalculate_fallback_orders_costs,
)
from .engines.rubric_calibrator import (
    approve_proposed_weights,
    get_enforcement_phase_status,
    rollback_weights_to_initial,
    run_weekly_rubric_calibration,
)
from .engines.horse_race_engine import (
    archive_creative_slot,
    build_horse_race_board,
    build_horse_race_war_room,
    build_site_1600_battle_blueprints,
    build_unified_leaderboard_view,
    confirm_falsified_to_blacklist,
    evaluate_running_ads_unified,
    generate_ai_remix_prescriptions,
    load_site_bridge_alerts,
    promote_creative_to_main,
    reconcile_legacy_and_dead_assets_state,
    run_horse_race_window_ai_analysis,
)
from .engines.sku_market_demand import rank_skus_by_market_demand_and_margin
from .engines.topology_auditor import audit_data_topology_health
from .ingestors.adlib_monitor_engine import (
    AlreadyLearnedError,
    UA_DESKTOP,
    _HTTP2_AVAILABLE,
    _get_active_media_proxy,
    _make_monitoring_scope_key,
    capture_landing_fullpage_screenshot,
    compare_collection_against_latest_baseline,
    fetch_and_cache_ext_image,
    fetch_and_cache_fb_image,
    get_ad_detail_and_audience,
    get_ad_video_transcript,
    get_company_ads_matrix,
    get_fb_page_profile,
    get_independent_site_recon,
    get_landing_page_info,
    get_media_proxy_pool_epoch,
    get_uk_audience_reference,
    ingest_external_ad_into_adbrain_kb,
    invalidate_media_proxy_cache,
    is_fb_cdn_url,
    is_safe_public_http_url,
    list_adlib_favorites,
    list_adlib_hot_keywords,
    list_monitoring_baselines,
    list_shared_curated_adlib_vault,
    manage_adlib_favorite_folders,
    process_queued_favorites_learning_batch,
    remove_adlib_hot_keyword,
    remove_external_ad_favorite,
    save_external_ad_favorite,
    save_monitoring_baseline,
    search_ad_library,
    search_companies,
    stage_external_ad_for_creative_lab,
    test_media_proxy_fbcdn,
    toggle_favorite_learn_status,
)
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
from .ingestors.sku_sheet_importer import (
    confirm_sku_sheet_import,
    export_sku_catalog_csv_bytes,
    extract_spec_from_name,
    list_sku_import_snapshots,
    parse_sku_sheet_preview,
    rollback_sku_snapshot,
)
from .ingestors.store_sync import (
    enrich_site_bridge_alerts,
    ignore_unreg_ad,
    ingest_store_export_bytes,
    ingest_unified_order,
    ingest_visitor_profile,
    ingest_whatsapp_inquiry,
    reconcile_all_attributions,
    register_creative_wa_leads,
    rescrub_historical_orders,
    restore_ignored_unreg_ad,
    summarize_visitor_14d_intelligence,
)
from .integrations.account_hub_bridge import (
    get_account_hub_public_config,
    list_available_ad_accounts_for_user,
    save_account_hub_config,
    sync_accounts_from_hub,
    upsert_manual_ad_account,
    validate_csv_upload_ad_account,
)
from .integrations.external_bridges import (
    generate_vendor_topup_sheet,
    get_capi_slots_overview,
    sync_from_roxy_vault_if_present,
)
from .integrations.scrm_bridge import (
    get_scrm_public_config,
    get_scrm_sync_status,
    pull_scrm_buffer,
    save_scrm_config,
)
from .integrations.spend_webhook_bridge import (
    build_spend_webhook_records,
    get_spend_webhook_public_config,
    list_spend_webhook_logs,
    ping_spend_webhook,
    push_spend_backfill,
    retry_spend_webhook_log,
    save_spend_webhook_config,
    trigger_spend_webhook_after_csv_upload_bg,
)
from .integrations.store_link_api import (
    StoreBridgeError,
    StoreLinkAPIClient,
    extract_clean_domain_key,
)
from .utils.image_hash import resolve_creative_media_urls
from .settings import load_settings
from .utils.table_reader import TableParseError
from .utils.tz_clock import get_dual_clock_status, today_pt_str

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _persist_upload_joint_diagnosis(
    con: Any,
    *,
    site_id: str,
    batch_id: str | None,
    settlement_dates_pt: list[str],
    receipt_summary: dict[str, Any],
    joint_diagnosis: dict[str, Any],
    user_id: str | None = None,
) -> None:
    """Persist the latest post-upload Meta x Store joint diagnosis per site so page reloads keep it."""
    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO site_upload_ai_diagnoses (
            site_id, batch_id, settlement_dates_json, receipt_summary_json,
            joint_diagnosis_json, ai_verdict_json, updated_by_user_id, updated_at
        ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?)
        ON CONFLICT(site_id) DO UPDATE SET
            batch_id = excluded.batch_id,
            settlement_dates_json = excluded.settlement_dates_json,
            receipt_summary_json = excluded.receipt_summary_json,
            joint_diagnosis_json = excluded.joint_diagnosis_json,
            ai_verdict_json = NULL,
            updated_by_user_id = excluded.updated_by_user_id,
            updated_at = excluded.updated_at
        """,
        (
            site_id,
            batch_id,
            json.dumps(settlement_dates_pt or [], ensure_ascii=False),
            json.dumps(receipt_summary or {}, ensure_ascii=False),
            json.dumps(joint_diagnosis or {}, ensure_ascii=False),
            user_id,
            now,
        ),
    )
    con.commit()


def _persist_upload_ai_verdict(
    con: Any,
    *,
    site_id: str,
    batch_id: str | None,
    settlement_dates_pt: list[str],
    ai_verdict: dict[str, Any],
    user_id: str | None = None,
) -> None:
    """Persist the latest AI verdict for a site's post-upload joint diagnosis."""
    now = utc_now_iso()
    verdict_json = json.dumps(ai_verdict or {}, ensure_ascii=False)
    existing = con.execute(
        "SELECT site_id FROM site_upload_ai_diagnoses WHERE site_id = ?",
        (site_id,),
    ).fetchone()
    if existing:
        con.execute(
            """
            UPDATE site_upload_ai_diagnoses
               SET ai_verdict_json = ?,
                   batch_id = COALESCE(?, batch_id),
                   updated_by_user_id = COALESCE(?, updated_by_user_id),
                   updated_at = ?
             WHERE site_id = ?
            """,
            (verdict_json, batch_id, user_id, now, site_id),
        )
    else:
        diag_obj = (
            ai_verdict.get("joint_diagnosis")
            if isinstance(ai_verdict, dict) and isinstance(ai_verdict.get("joint_diagnosis"), dict)
            else build_post_upload_joint_diagnosis(
                con,
                site_id=site_id,
                batch_id=batch_id,
                settlement_dates_pt=settlement_dates_pt or [],
            )
        )
        con.execute(
            """
            INSERT INTO site_upload_ai_diagnoses (
                site_id, batch_id, settlement_dates_json, receipt_summary_json,
                joint_diagnosis_json, ai_verdict_json, updated_by_user_id, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id,
                batch_id,
                json.dumps(settlement_dates_pt or [], ensure_ascii=False),
                json.dumps(
                    {
                        "site_id": site_id,
                        "batch_id": batch_id,
                        "settlement_dates_pt": settlement_dates_pt or [],
                    },
                    ensure_ascii=False,
                ),
                json.dumps(diag_obj or {}, ensure_ascii=False),
                verdict_json,
                user_id,
                now,
            ),
        )
    con.commit()


def _load_persisted_upload_diagnoses(con: Any, scoped_sites: list[str] | None) -> dict[str, Any]:
    """Load persisted post-upload joint diagnoses & AI verdicts strictly within the user's site scope."""
    if scoped_sites is not None and len(scoped_sites) == 0:
        return {}
    if scoped_sites is None:
        rows = con.execute(
            "SELECT * FROM site_upload_ai_diagnoses ORDER BY updated_at DESC"
        ).fetchall()
    else:
        ph = ",".join("?" * len(scoped_sites))
        rows = con.execute(
            f"SELECT * FROM site_upload_ai_diagnoses WHERE site_id IN ({ph}) ORDER BY updated_at DESC",
            list(scoped_sites),
        ).fetchall()

    def _safe_json(raw: Any, default: Any) -> Any:
        if not raw:
            return default
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return default

    out: dict[str, Any] = {}
    for r in rows:
        sid = str(r["site_id"])
        joint_diag = _safe_json(r["joint_diagnosis_json"], None)
        if not isinstance(joint_diag, dict) or not joint_diag:
            continue
        out[sid] = {
            "site_id": sid,
            "batch_id": r["batch_id"],
            "settlement_dates_pt": _safe_json(r["settlement_dates_json"], []),
            "receipt_summary": _safe_json(r["receipt_summary_json"], {}),
            "upload_joint_diagnosis": joint_diag,
            "ai_verdict": _safe_json(r["ai_verdict_json"], None),
            "updated_at": r["updated_at"],
        }
    return out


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
        lifecycle_ctrl = AutoLifecycleController(settings, job_manager=_app.state.ai_jobs)
        intel_daemon = IntelScraperDaemon(settings)
        _app.state.auto_lifecycle = lifecycle_ctrl
        _app.state.intel_daemon = intel_daemon
        lifecycle_ctrl.start()
        # V4 On-Demand Paradigm: Passive background external intel auto-learning & silent startup AI prewarm DISABLED.
        try:
            yield
        finally:
            _app.state.ai_jobs.shutdown()
            intel_daemon.shutdown()
            lifecycle_ctrl.shutdown()

    app = FastAPI(
        title="Peptides Ad Brain V3.1",
        version="3.1.0",
        description="跨境多肽独立站矩阵广告投放工作台（美西统一结算 · 双流周期报告 · 本地双螺旋持久记忆 · 外部长寿素材量化学习）",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.ai_jobs = AIJobManager(max_workers=6)

    app.add_middleware(GZipMiddleware, minimum_size=1024)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.middleware("http")
    async def disable_static_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/static/fonts/") or (
            request.url.path.startswith("/static/") and bool(request.query_params.get("v"))
        ):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif request.url.path == "/" or request.url.path.startswith("/static/"):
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

    async def _run_db_worker(fn):
        """Run blocking LLM / HTTP / SQLite work in AnyIO worker threadpool with a dedicated thread-local DB connection."""
        def _task():
            wcon = connect_db(app.state.settings.db_path)
            try:
                return fn(wcon)
            finally:
                wcon.close()

        return await run_in_threadpool(_task)

    def _submit_db_ai_job(
        user: dict[str, Any],
        *,
        job_type: str,
        title_cn: str,
        fn,
        dedup_key: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Enqueue long-running AI work on `app.state.ai_jobs` with its own isolated SQLite connection (`<2ms` dispatch)."""
        def _bg():
            wcon = connect_db(app.state.settings.db_path)
            try:
                return fn(wcon)
            finally:
                wcon.close()

        return app.state.ai_jobs.submit(
            user_id=user["user_id"],
            viewer_role=user["role"],
            job_type=job_type,
            title_cn=title_cn,
            fn=_bg,
            dedup_key=dedup_key,
            meta=meta,
        )

    @app.get("/api/ai-jobs")
    def api_list_ai_jobs(active_only: bool = False, user=Depends(current_user)):
        return {
            "ok": True,
            "jobs": app.state.ai_jobs.list_jobs(
                user_id=user["user_id"],
                viewer_role=user["role"],
                active_only=active_only,
            ),
        }

    @app.get("/api/ai-jobs/{job_id}")
    def api_get_ai_job(job_id: str, user=Depends(current_user)):
        job = app.state.ai_jobs.get_job(job_id, user_id=user["user_id"], viewer_role=user["role"])
        if not job:
            raise HTTPException(status_code=404, detail=f"未找到后台任务: {job_id}")
        return job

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
        clk = get_dual_clock_status()
        clk["store_sync_status"] = app.state.auto_lifecycle.get_store_sync_status()
        return clk

    @app.get("/api/onboarding/guide")
    def api_onboarding_guide():
        guide_path = STATIC_DIR / "onboarding_guide.md"
        md_text = guide_path.read_text(encoding="utf-8") if guide_path.exists() else ""
        steps = [
            {
                "step": 1,
                "title": "认识每天的 4 个标准时间点（为什么按美西固定 UTC-8 切日）",
                "summary": "美区买家主力在当地晚间下单，系统全年固定按美西 UTC-8（北京时间每天 16:00，不搞冬夏令时跳变）切日，避免把晚高峰成交拦腰截断。",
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
                "title": "按需生成 AI 个人日报、用【个人复盘】沉淀长期记忆",
                "summary": "导表后可随时在驾驶舱按需点击生成 AI 个人日报并记录明日待办；在【个人复盘与成长诊断】提问后，系统会自动把你的有效经验沉淀进本地 SQLite 记忆库。",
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

    def _build_media_file_response(p: Path, *, download: bool, ascii_stem: str, utf8_stem: str) -> FileResponse:
        from urllib.parse import quote as _url_quote

        headers = dict(_safe_media_headers)
        if download:
            ext = p.suffix.lower() if p.suffix else ".jpg"
            ascii_fn = re.sub(r"[^A-Za-z0-9._-]+", "_", f"{ascii_stem}{ext}")
            utf8_fn = f"{utf8_stem}{ext}"
            headers["Content-Disposition"] = f'attachment; filename="{ascii_fn}"; filename*=UTF-8\'\'{_url_quote(utf8_fn)}'
        return FileResponse(str(p), headers=headers)

    @app.get("/api/media/creative/{global_cr_id}")
    def api_creative_thumbnail(
        global_cr_id: str,
        download: bool = False,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        row = con.execute("SELECT site_id, file_path FROM creatives_vault WHERE global_cr_id = ?", (global_cr_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="未找到素材图片")
        enforce_site_scope(user, row["site_id"])
        fp_norm = str(row["file_path"] or "").strip().replace("\\", "/")
        p = (app.state.settings.root_dir / fp_norm).resolve()
        if not _is_within_allowed_roots(p) or not p.exists() or not p.is_file():
            raise HTTPException(status_code=404, detail="本地素材文件不存在")
        return _build_media_file_response(
            p,
            download=download,
            ascii_stem=f"{global_cr_id}_original",
            utf8_stem=f"{global_cr_id}_原图",
        )

    @app.get("/api/media/team-winner/{global_cr_id}")
    def api_team_winner_media(
        global_cr_id: str,
        download: bool = False,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        """Controlled cross-site original media preview/download strictly limited to verified team winner reference creatives."""
        from .engines.horse_race_engine import is_eligible_team_winner_ref

        enforce_roles(user, "ADMIN", "BUYER")
        row = con.execute(
            "SELECT site_id, store_cr_code, target_country, file_path FROM creatives_vault WHERE global_cr_id = ?",
            (global_cr_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="未找到素材图片")
        if user["role"] != "ADMIN" and row["site_id"] not in user["allowed_site_ids"]:
            if not is_eligible_team_winner_ref(DynamicRegistry(con), global_cr_id):
                raise HTTPException(status_code=403, detail="403 越权拦截：仅允许查看与下载团队已验证好图")
        fp_norm = str(row["file_path"] or "").strip().replace("\\", "/")
        p = (app.state.settings.root_dir / fp_norm).resolve()
        if not _is_within_allowed_roots(p) or not p.exists() or not p.is_file():
            raise HTTPException(status_code=404, detail="本地素材文件不存在")
        cc = str(row["target_country"] or "US").upper()
        code = str(row["store_cr_code"] or global_cr_id.split("_")[-1] or "ref").strip()
        return _build_media_file_response(
            p,
            download=download,
            ascii_stem=f"team_ref_{cc}_{code}",
            utf8_stem=f"团队好图参考_{cc}_{code}_原图",
        )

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

    # ---- Module 5: Buyer Personal Cockpit, 14-Dim Period Board, AI Feedback & Admin Overview ----
    @app.get("/api/me/cockpit")
    def api_me_cockpit(
        range: str = "7d_pt",
        start_date: str | None = None,
        end_date: str | None = None,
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
            b = con.execute("SELECT user_id FROM users_and_buyers WHERE role = 'BUYER' AND is_active = 1 ORDER BY buyer_code LIMIT 1").fetchone()
            if b:
                target_uid = b["user_id"]
        reg = DynamicRegistry(con)
        return build_buyer_cockpit(
            reg,
            target_user_id=target_uid,
            viewer_role=user["role"],
            range_key=range,
            start_date=start_date,
            end_date=end_date,
        )

    @app.get("/api/cockpit/period-board")
    def api_cockpit_period_board(
        period: str = "daily",
        start_date: str | None = None,
        end_date: str | None = None,
        site_id: str | None = None,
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
            b = con.execute("SELECT user_id FROM users_and_buyers WHERE role = 'BUYER' AND is_active = 1 ORDER BY buyer_code LIMIT 1").fetchone()
            if b:
                target_uid = b["user_id"]
        if site_id and site_id.strip() and user["role"] == "BUYER":
            enforce_site_scope(user, site_id.strip())
        try:
            return build_cockpit_period_board(
                DynamicRegistry(con),
                target_user_id=target_uid,
                viewer_role=user["role"],
                period=period,
                start_date=start_date,
                end_date=end_date,
                site_id=site_id,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/ai/feedback")
    def api_get_ai_feedback(target_type: str = "", user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        clauses = ["user_id = ?"]
        params: list[Any] = [user["user_id"]]
        if target_type.strip():
            clauses.append("target_type = ?")
            params.append(target_type.strip().upper())
        rows = con.execute(
            f"SELECT feedback_id, site_id, target_type, target_ref_id, rating, comment_text, created_at, updated_at FROM ai_content_feedback WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC LIMIT 200",
            params,
        ).fetchall()
        items = [dict(r) for r in rows]
        fb_map = {f"{it['target_type']}::{it['target_ref_id']}": {"rating": it["rating"], "comment_text": it["comment_text"] or ""} for it in items}
        return {"ok": True, "items": items, "feedback_map": fb_map}

    @app.post("/api/ai/feedback")
    async def api_submit_ai_feedback(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        t_type = str(body.get("target_type") or "").strip().upper()
        t_ref = str(body.get("target_ref_id") or "").strip()
        rating = str(body.get("rating") or "").strip().upper()
        sid = str(body.get("site_id") or "").strip() or None
        comment = str(body.get("comment_text") or "").strip()[:500]
        if not t_type or not t_ref:
            raise HTTPException(status_code=400, detail="缺少 target_type 或 target_ref_id")
        if rating not in ("LIKE", "DISLIKE", "NONE"):
            raise HTTPException(status_code=400, detail="rating 必须为 LIKE / DISLIKE / NONE")
        if sid and user["role"] == "BUYER":
            enforce_site_scope(user, sid)

        def _fb_work(wcon):
            import uuid as _uuid

            now = utc_now_iso()
            if rating == "NONE":
                wcon.execute(
                    "DELETE FROM ai_content_feedback WHERE user_id = ? AND target_type = ? AND target_ref_id = ?",
                    (user["user_id"], t_type, t_ref),
                )
                wcon.commit()
                return {
                    "ok": True,
                    "target_type": t_type,
                    "target_ref_id": t_ref,
                    "rating": "NONE",
                    "comment_text": "",
                    "updated_at": now,
                }
            fb_id = f"fb_{_uuid.uuid4().hex[:12]}"
            wcon.execute(
                """
                INSERT INTO ai_content_feedback (
                    feedback_id, user_id, site_id, target_type, target_ref_id, rating, comment_text, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, target_type, target_ref_id) DO UPDATE SET
                    site_id = COALESCE(excluded.site_id, ai_content_feedback.site_id),
                    rating = excluded.rating,
                    comment_text = excluded.comment_text,
                    updated_at = excluded.updated_at
                """,
                (fb_id, user["user_id"], sid, t_type, t_ref, rating, comment, now, now),
            )
            wcon.commit()
            row = wcon.execute(
                "SELECT feedback_id, site_id, target_type, target_ref_id, rating, comment_text, created_at, updated_at FROM ai_content_feedback WHERE user_id = ? AND target_type = ? AND target_ref_id = ?",
                (user["user_id"], t_type, t_ref),
            ).fetchone()
            return {"ok": True, **(dict(row) if row else {"rating": rating})}

        return await _run_db_worker(_fb_work)

    @app.get("/api/admin/overview-charts")
    def api_admin_overview_charts(
        days: int = 14,
        range_key: str | None = None,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN")
        return build_admin_overview_charts(DynamicRegistry(con), days=days, range_key=range_key)

    @app.get("/api/admin/overview-14d-board")
    def api_admin_overview_14d_board(
        range_key: str = "14d",
        start_date: str | None = None,
        end_date: str | None = None,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN")
        from .engines.cockpit_builder import build_admin_14d_board

        return build_admin_14d_board(
            DynamicRegistry(con),
            start_pt=start_date,
            end_pt=end_date,
            range_key=range_key,
        )

    # ---- Unified Role-Scoped Workbench Snapshot (Clean V3.1 — Zero Rescue / Zero Stock Jargon) ----
    @app.get("/api/workbench")
    def api_workbench(
        site_id: str | None = None,
        preview_user_id: str | None = None,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        reg = DynamicRegistry(con)
        role = user["role"]
        allowed_sites = user["allowed_site_ids"]

        eff_preview_uid = (preview_user_id or "").strip() if role == "ADMIN" else ""
        preview_sites: list[str] | None = None
        if eff_preview_uid:
            p_row = con.execute(
                "SELECT user_id, role FROM users_and_buyers WHERE user_id = ? AND is_active = 1",
                (eff_preview_uid,),
            ).fetchone()
            if p_row and str(p_row["role"]).upper() == "BUYER":
                preview_sites = reg.get_user_active_site_ids(eff_preview_uid, "BUYER")
            else:
                eff_preview_uid = ""

        if site_id:
            enforce_site_scope(user, site_id)
            scoped_sites = [site_id]
        elif preview_sites is not None:
            scoped_sites = preview_sites
        else:
            scoped_sites = None if role == "ADMIN" else allowed_sites

        visible_sites = [
            s for s in reg.list_sites(active_only=(role != "ADMIN" or preview_sites is not None))
            if (preview_sites is not None and s["site_id"] in preview_sites)
            or (preview_sites is None and (role == "ADMIN" or s["site_id"] in allowed_sites))
        ]
        for s in visible_sites:
            s.pop("store_api_hmac_secret", None)
            raw_alerts_str = s.pop("bridge_alerts_json", None)
            s.pop("store_funnel_snapshot_json", None)
            try:
                raw_alerts = json.loads(raw_alerts_str or "{}") if raw_alerts_str else {}
            except ValueError:
                raw_alerts = {}
            s["bridge_alerts"] = enrich_site_bridge_alerts(con, s["site_id"], raw_alerts)

        channels = reg.list_payment_channels(active_only=False)
        for ch in channels:
            ch.pop("rescue_templates", None)
            ch.pop("rescue_templates_json", None)
        channels_out = (
            channels
            if role == "ADMIN"
            else [
                {
                    "channel_code": ch.get("channel_code"),
                    "display_name": ch.get("display_name"),
                    "is_active": ch.get("is_active"),
                }
                for ch in channels
            ]
        )

        selected_sid = site_id or (visible_sites[0]["site_id"] if visible_sites else None)
        ueval = evaluate_running_ads_unified(reg, site_ids=scoped_sites, viewer_role=role)
        # Read-only GET /api/workbench must NOT trigger 32+ SQLite UPDATE write locks per request!
        leaderboard = build_unified_leaderboard_view(
            reg,
            scoped_sites,
            apply_state_transitions=False,
            viewer_role=role,
            war_room_cache=ueval["war_room"],
        )
        budget_plans = build_site_1600_battle_blueprints(reg, scoped_sites, viewer_role=role, unified_eval=ueval)
        visitor_intel = summarize_visitor_14d_intelligence(reg, scoped_sites)
        intraday = diagnose_intraday_diff(reg, selected_sid) if selected_sid else {"ready_for_diff": False, "deltas": [], "alerts": []}
        store_opts: dict[str, Any] = {}
        if selected_sid:
            s_client = StoreLinkAPIClient(app.state.settings, con)
            try:
                store_opts = s_client.get_link_options(selected_sid, use_cache=True)
            except StoreBridgeError as exc:
                sel_site_obj = reg.get_site(selected_sid) or {"site_id": selected_sid, "active_clean_domain": ""}
                store_opts = s_client._default_mock_options(sel_site_obj)
                store_opts["mode"] = "LIVE_BRIDGE_UNAVAILABLE"
                store_opts["bridge_error_cn"] = str(exc)
        phase_status = get_enforcement_phase_status(reg)
        # Never expose API key masks or base URLs on business/admin workbench; strictly isolated to `TECH` console
        ai_status = LLMRouter(app.state.settings).public_status(is_admin=False)
        clock_status = get_dual_clock_status()

        breakeven_benchmarks = (
            {
                c["country_code"]: dynamic_breakeven_cpa(reg, c["country_code"], None)
                for c in reg.list_country_rules(active_only=True)
            }
            if role == "ADMIN"
            else {}
        )

        if scoped_sites == []:
            creatives_list = []
            ad_accounts_list = []
            ad_accounts_all = []
        else:
            cv_where = "WHERE store_cr_code IS NOT NULL AND lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED')"
            acct_where = "WHERE account_status = 'ACTIVE'"
            acct_all_where = ""
            if scoped_sites is not None:
                ph_sites = ",".join("?" * len(scoped_sites))
                cv_where += f" AND site_id IN ({ph_sites})"
                acct_where += f" AND site_id IN ({ph_sites})"
                acct_all_where = f"WHERE site_id IN ({ph_sites})"
            def _extract_upload_filename(fp: Any, tu: Any, audit_raw: Any) -> str:
                if audit_raw:
                    try:
                        ao = json.loads(audit_raw) if isinstance(audit_raw, str) else audit_raw
                        if isinstance(ao, dict):
                            orig_fn = str(ao.get("original_filename") or "").strip()
                            if orig_fn:
                                return Path(orig_fn).name
                    except ValueError:
                        pass
                fp_s = str(fp or "").strip().replace("\\", "/")
                if fp_s and fp_s not in ("imported_from_csv", "cleared_legacy_image", "deleted_by_user"):
                    base = fp_s.rsplit("/", 1)[-1]
                    base = re.sub(r"^[0-9a-fA-F]{8}_", "", base)
                    if base:
                        return base
                tu_s = str(tu or "").strip().split("?", 1)[0]
                if tu_s and "/" in tu_s:
                    t_base = tu_s.rsplit("/", 1)[-1]
                    t_base = re.sub(r"-\d+x\d+(?=\.[A-Za-z0-9]+$)", "", t_base)
                    t_base = re.sub(r"^[0-9a-fA-F]{8}_", "", t_base)
                    if t_base:
                        return t_base
                return ""

            def _extract_companion_meta(audit_raw: Any) -> tuple[list[dict[str, str]], str, str]:
                if not audit_raw:
                    return [], "", ""
                try:
                    ao = json.loads(audit_raw) if isinstance(audit_raw, str) else audit_raw
                except ValueError:
                    return [], "", ""
                if not isinstance(ao, dict):
                    return [], "", ""
                v_anchor = str(ao.get("copy_visual_anchor_cn") or "").strip()
                d_hint = str(ao.get("copy_direction_hint") or "").strip()
                raw_sugs = ao.get("copy_suggestions")
                if not isinstance(raw_sugs, list):
                    return [], v_anchor, d_hint
                out_sugs: list[dict[str, str]] = []
                for s in raw_sugs[:6]:
                    if isinstance(s, dict) and (str(s.get("primary_text") or "").strip() or str(s.get("headline_text") or "").strip()):
                        out_sugs.append(
                            {
                                "style_code": str(s.get("style_code") or "").strip().upper(),
                                "style_badge": str(s.get("style_badge") or "").strip(),
                                "angle": str(s.get("angle") or f"配套文案 {len(out_sugs) + 1}").strip(),
                                "primary_text": str(s.get("primary_text") or "").strip(),
                                "headline_text": str(s.get("headline_text") or "").strip(),
                                "description_text": str(s.get("description_text") or "").strip(),
                            }
                        )
                return out_sugs, v_anchor, d_hint

            creatives_list = []
            for r in con.execute(
                f"""
                SELECT global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                       hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
                       store_remark, suggested_ad_name, tracking_url, lp_ver, thumb_url, file_path, ai_audit_json, url_needs_meta_sync,
                       primary_text, headline_text, description_text,
                       store_visitors_cnt, store_valid_visitors_cnt, store_orders_cnt, store_spend_usd,
                       ai_pre_score, is_exploration_bypass, alpha_score, lifecycle_state,
                       COALESCE(links_vault_archived, 0) AS links_vault_archived,
                       COALESCE(attribution_mode, 'BOUND_VERIFIED') AS attribution_mode, created_at
                FROM creatives_vault
                {cv_where}
                ORDER BY created_at DESC, store_cr_code DESC
                LIMIT 200
                """,
                scoped_sites or [],
            ).fetchall():
                d_cv = dict(r)
                prim_u, fb_u = resolve_creative_media_urls(
                    str(d_cv["global_cr_id"]),
                    d_cv.get("file_path"),
                    d_cv.get("thumb_url"),
                )
                d_cv["preview_url"] = prim_u or fb_u
                d_cv["links_vault_archived"] = bool(d_cv.get("links_vault_archived"))
                d_cv["upload_filename"] = _extract_upload_filename(
                    d_cv.get("file_path"),
                    d_cv.get("thumb_url"),
                    d_cv.get("ai_audit_json"),
                )
                comp_sugs, comp_anchor, comp_hint = _extract_companion_meta(d_cv.get("ai_audit_json"))
                d_cv["companion_copies"] = comp_sugs
                d_cv["companion_visual_anchor"] = comp_anchor
                d_cv["companion_direction_hint"] = comp_hint
                raw_pt = str(d_cv.get("primary_text") or "").strip()
                raw_hl = str(d_cv.get("headline_text") or "").strip()
                raw_ds = str(d_cv.get("description_text") or "").strip()
                if raw_pt.startswith("(独立站生链素材"):
                    raw_pt = ""
                d_cv["saved_copy"] = (
                    {"primary_text": raw_pt, "headline_text": raw_hl, "description_text": raw_ds}
                    if (raw_pt or raw_hl or raw_ds)
                    else None
                )
                d_cv.pop("primary_text", None)
                d_cv.pop("headline_text", None)
                d_cv.pop("description_text", None)
                d_cv.pop("file_path", None)
                d_cv.pop("ai_audit_json", None)
                creatives_list.append(d_cv)
            ad_accounts_list = []
            for r in con.execute(
                f"""
                SELECT ad_account_id, site_id, account_name, owner_entity_name, bm_note, market_note, account_timezone, account_status
                FROM ad_accounts_ledger
                {acct_where}
                ORDER BY site_id, ad_account_id
                """,
                scoped_sites or [],
            ).fetchall():
                d_op = dict(r)
                d_op["account_name"] = str(d_op.get("account_name") or "").strip() or str(d_op.get("owner_entity_name") or "").strip()
                d_op.pop("owner_entity_name", None)
                ad_accounts_list.append(d_op)
            ad_accounts_all = []
            for r in con.execute(
                f"""
                SELECT ad_account_id, site_id, account_name, owner_entity_name, bm_note, market_note, account_timezone, account_status, status_reason, disabled_at
                FROM ad_accounts_ledger
                {acct_all_where}
                ORDER BY site_id, ad_account_id
                """,
                scoped_sites or [],
            ).fetchall():
                d_acc = dict(r)
                acc_st = normalize_account_status(d_acc.get("account_status"))
                d_acc["account_name"] = str(d_acc.get("account_name") or "").strip() or str(d_acc.get("owner_entity_name") or "").strip()
                d_acc.pop("owner_entity_name", None)
                d_acc["account_status"] = acc_st
                d_acc["account_status_cn"] = ACCOUNT_STATUS_LABELS_CN.get(acc_st, acc_st)
                d_acc["account_is_operable"] = is_account_operable(acc_st)
                ad_accounts_all.append(d_acc)

        def _slim_hr_list(items_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
            return [{k: v for k, v in it.items() if k != "store_profiles_15d"} for it in (items_list or [])]

        war_slim = dict(ueval["war_room"])
        for _lk in (
            "tab1_personal_horse_race",
            "tab2_global_top10",
            "tab3_main_and_legacy_winners",
            "legacy_unverified_potential_creatives",
            "pending_launch_creatives",
            "all_verified_items",
            "all_scored_creatives",
        ):
            if isinstance(war_slim.get(_lk), list):
                war_slim[_lk] = _slim_hr_list(war_slim[_lk])
        if isinstance(war_slim.get("tab4_falsified_and_archive"), dict):
            t4 = dict(war_slim["tab4_falsified_and_archive"])
            for _tk in ("falsified_blacklist", "legacy_unverified_creatives"):
                if isinstance(t4.get(_tk), list):
                    t4[_tk] = _slim_hr_list(t4[_tk])
            war_slim["tab4_falsified_and_archive"] = t4

        lb_slim = dict(leaderboard)
        if isinstance(lb_slim.get("items"), list):
            lb_slim["items"] = _slim_hr_list(lb_slim["items"])
        if isinstance(lb_slim.get("top_winners"), list):
            lb_slim["top_winners"] = _slim_hr_list(lb_slim["top_winners"])
        if isinstance(lb_slim.get("top_stock_pool"), list):
            lb_slim["top_stock_pool"] = lb_slim.get("top_winners") or _slim_hr_list(lb_slim["top_stock_pool"])
        if "horse_race" in lb_slim:
            lb_slim["horse_race"] = war_slim

        # Lightweight pending prescriptions grouped by site for Link Studio optional lineage binding (DIR-04)
        pending_rx_by_site: dict[str, list[dict[str, Any]]] = {}
        if scoped_sites != []:
            rx_where = "WHERE status IN ('ISSUED', 'PENDING') AND adopted_global_cr_id IS NULL"
            rx_params: list[Any] = []
            if scoped_sites is not None:
                rx_where += f" AND site_id IN ({','.join('?' * len(scoped_sites))})"
                rx_params.extend(scoped_sites)
            for rxr in con.execute(
                f"""
                SELECT prescription_id, site_id, country_code, allocation_bucket,
                       recommended_hook_tag, recommended_selling_tag,
                       locked_camera_angle AS camera_angle_tag,
                       locked_scene_carrier AS scene_carrier_tag,
                       locked_vial_arrangement AS vial_arrangement_tag,
                       locked_cap_palette AS cap_palette_tag,
                       created_at
                FROM creative_prescriptions_log
                {rx_where}
                ORDER BY created_at DESC
                LIMIT 60
                """,
                rx_params,
            ).fetchall():
                d_rx = dict(rxr)
                s_list = pending_rx_by_site.setdefault(str(d_rx["site_id"]), [])
                if len(s_list) < 8:
                    s_list.append(d_rx)

        out: dict[str, Any] = {
            "user": user,
            "clock": clock_status,
            "ai_status": ai_status,
            "auto_lifecycle_status": reg.get_hyperparam("auto_lifecycle_status_json", {"enabled": True}),
            "sites": visible_sites,
            "ad_accounts": ad_accounts_list,
            "ad_accounts_all": ad_accounts_all,
            "selected_site_id": selected_sid,
            "phase_status": phase_status,
            "breakeven_benchmarks": breakeven_benchmarks,
            "country_market_watermarks": war_slim.get("country_market_watermarks"),
            "dead_account_resurrections": ueval.get("dead_account_resurrections") or [],
            "payment_gateway_baselines": compute_payment_gateway_baselines(reg, scoped_sites),
            "budget_plans": budget_plans,
            "battle_blueprints_1600": budget_plans,
            "leaderboard": lb_slim,
            "horse_race": war_slim,
            "creatives_vault": creatives_list,
            "pending_prescriptions_by_site": pending_rx_by_site,
            "visitor_intelligence": visitor_intel,
            "intraday_clinic": intraday,
            "store_link_options": store_opts,
            "country_rules": reg.list_country_rules(active_only=(role != "ADMIN")),
            "payment_channels": channels_out,
            "coaching_cards": build_buyer_radar_and_coaching(
                reg,
                eff_preview_uid if eff_preview_uid else (None if role == "ADMIN" else user["user_id"]),
                settings=app.state.settings,
                viewer_role=role,
            ),
            "review_presets": get_presets_for_role(role),
            "personal_memories": list_personal_memories(con, user["user_id"]),
            "bridge_alerts": load_site_bridge_alerts(
                con,
                scoped_sites,
                enriched_alerts_by_site={s["site_id"]: s["bridge_alerts"] for s in visible_sites if isinstance(s.get("bridge_alerts"), dict)},
            ),
            "store_sync_status": app.state.auto_lifecycle.get_store_sync_status(),
            "persisted_upload_diagnoses": _load_persisted_upload_diagnoses(con, scoped_sites),
            "door_opener_matrix": build_door_opener_matrix(reg, site_ids=scoped_sites, viewer_role=role),
            "unpaid_three_bucket_radar": build_unpaid_three_bucket_radar(con, site_ids=scoped_sites),
        }

        if role == "ADMIN":
            dual_roi_cached = compute_dual_roi_ledger(reg, scoped_sites)
            sku_cat_cached = inspect_sku_catalog_anomalies(reg)
            out["dual_roi_ledger"] = dual_roi_cached
            out["roas_sandbox"] = compute_company_scaling_roas_sandbox(
                reg,
                site_ids=scoped_sites,
                dual_roi_cache=dual_roi_cached,
                be_cache=breakeven_benchmarks.get("US"),
            )
            out["capi_slots"] = get_capi_slots_overview(app.state.settings, con, scoped_sites)
            out["vendor_topup_sheet"] = generate_vendor_topup_sheet(con)
            out["sku_catalog"] = sku_cat_cached
            out["fx_usd_cny"] = round(reg.get_float("fx_usd_cny", 6.66), 4)
            out["available_cost_basis_keys"] = get_available_cost_basis_keys(reg)
            out["active_cogs_basis_key"] = str(reg.get_hyperparam("active_cogs_basis_key", "cost_100box_cny") or "cost_100box_cny")
            out["simulated_profit_comparison"] = compute_simulated_orders_profit_comparison(reg, scoped_sites)
            out["sku_import_snapshots"] = list_sku_import_snapshots(reg)
            out["sku_market_demand"] = rank_skus_by_market_demand_and_margin(
                reg,
                country_code="US",
                viewer_role="ADMIN",
                sku_catalog_cache=sku_cat_cached,
            )
            out["domain_rules"] = list_domain_rules(con)
            out["standup_radar"] = build_standup_supervision_radar(reg, scoped_sites, unified_eval=ueval)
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
            out["spend_webhook"] = {
                "config": get_spend_webhook_public_config(app.state.settings),
                "recent_logs": list_spend_webhook_logs(con, limit=15),
            }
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

    # ---- External Unified Account Hub & Offline Meta CSV Upload (Mandatory Account Binding) ----
    @app.get("/api/ad-accounts/available")
    def api_ad_accounts_available(
        site_id: str = "",
        include_non_operable: bool = False,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        if site_id.strip() and user["role"] == "BUYER":
            enforce_site_scope(user, site_id.strip())
        try:
            return list_available_ad_accounts_for_user(
                con,
                user,
                site_id=site_id.strip() or None,
                include_non_operable=bool(include_non_operable),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))

    @app.post("/api/ad-accounts/manual-save")
    async def api_ad_accounts_manual_save(request: Request, user=Depends(current_user)):
        """Pure in-app manual ad account create/update (`ad_accounts_ledger`), strictly enforcing site RBAC."""
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="无效的请求格式")
        sid = str(body.get("site_id") or "").strip()
        if not sid and user["role"] == "BUYER" and (user.get("allowed_site_ids") or []):
            sid = str(user["allowed_site_ids"][0])
        if sid:
            enforce_site_scope(user, sid)

        def _save_work(wcon):
            res = upsert_manual_ad_account(
                wcon,
                user,
                site_id=sid,
                ad_account_id=str(body.get("ad_account_id") or ""),
                account_name=str(body.get("account_name") or ""),
                bm_note=str(body.get("bm_note") or ""),
                market_note=str(body.get("market_note") or ""),
                account_status=str(body.get("account_status") or "ACTIVE"),
                account_timezone=str(body.get("account_timezone") or "America/Los_Angeles"),
            )
            avail = list_available_ad_accounts_for_user(wcon, user, site_id=sid, include_non_operable=True)
            res["accounts"] = avail.get("accounts") or []
            return res

        try:
            return await _run_db_worker(_save_work)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/ad-accounts/sync-external")
    async def api_ad_accounts_sync_external(request: Request, user=Depends(current_user)):
        """RETIRED (V4 Round-2 §2.1): External ad account hub sync has been disabled in favor of pure manual management."""
        enforce_roles(user, "ADMIN", "BUYER", "TECH")
        raise HTTPException(
            status_code=410,
            detail="外部广告账号同步接口已下线，请直接使用「+ 手动添加账户」在站内维护广告账户",
        )

    @app.post("/api/csv/upload")
    async def api_upload_meta_csv(
        site_id: str = Form(...),
        snapshot_kind: str = Form("DAILY_CANONICAL"),
        ad_account_id: str = Form(""),
        attribution_mode: str = Form(""),
        account_status: str = Form(""),
        sync_store_bridge: str = Form("0"),
        allow_incomplete_columns: str = Form("0"),
        file: UploadFile = File(...),
        user=Depends(current_user),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        raw = await file.read()
        fname = file.filename or "export.csv"
        want_bridge_sync = str(sync_store_bridge or "").strip().lower() in ("1", "true", "yes", "on")
        allow_incomplete = str(allow_incomplete_columns or "").strip().lower() in ("1", "true", "yes", "on")

        def _work(wcon):
            bound_acc_id = validate_csv_upload_ad_account(
                wcon,
                user,
                site_id=site_id,
                ad_account_id=ad_account_id,
            )
            res = ingest_meta_csv_bytes(
                wcon,
                raw_bytes=raw,
                site_id=site_id,
                ad_account_id=bound_acc_id,
                snapshot_kind=snapshot_kind,
                filename=fname,
                attribution_mode=attribution_mode.strip() or None,
                account_status_override=account_status.strip() or None,
                allow_incomplete_columns=allow_incomplete,
            )
            bridge_sync_info: dict[str, Any] | None = None
            if want_bridge_sync:
                try:
                    br = StoreLinkAPIClient(app.state.settings, wcon).pull_adbrain_bridge(site_id, days=7, mode="last")
                    bridge_sync_info = {
                        "ok": True,
                        "orders_ingested": int(br.get("orders_ingested") or 0),
                        "truth_creatives_synced": int(br.get("truth_creatives_synced") or 0),
                        "bridge_mode": br.get("bridge_mode") or "OK",
                    }
                except Exception as br_exc:
                    bridge_sync_info = {"ok": False, "error": str(br_exc)[:180]}
            res["store_bridge_sync"] = bridge_sync_info

            # Iron Law #3: DAILY_CANONICAL refreshes leaderboard & posterior/memory distillation (periodic reports are manual-only!)
            if res["snapshot_kind"] == "DAILY_CANONICAL":
                reg = DynamicRegistry(wcon)
                build_unified_leaderboard_view(reg, [site_id], apply_state_transitions=True, viewer_role=user["role"])
                owner_uid = reg.resolve_buyer_at_time(site_id) or (user["user_id"] if user["role"] == "BUYER" else None)
                if owner_uid:
                    app.state.auto_lifecycle.trigger_event(
                        target_user_id=owner_uid,
                        from_csv_dates=res.get("settlement_dates_pt") or [],
                    )

            res["upload_joint_diagnosis"] = build_post_upload_joint_diagnosis(
                wcon,
                site_id=site_id,
                batch_id=res.get("batch_id"),
                settlement_dates_pt=res.get("settlement_dates_pt") or [],
                viewer_role=user["role"],
                inserted_rows=int(res.get("inserted_rows") or 0),
                matched_creatives_count=int(res.get("matched_creatives_count") or 0),
                store_bridge_sync=bridge_sync_info,
            )
            _persist_upload_joint_diagnosis(
                wcon,
                site_id=site_id,
                batch_id=res.get("batch_id"),
                settlement_dates_pt=res.get("settlement_dates_pt") or [],
                receipt_summary={
                    "site_id": site_id,
                    "batch_id": res.get("batch_id"),
                    "settlement_dates_pt": res.get("settlement_dates_pt") or [],
                    "inserted_rows": int(res.get("inserted_rows") or 0),
                    "matched_creatives_count": int(res.get("matched_creatives_count") or 0),
                    "missing_recommended_columns": res.get("missing_recommended_columns") or [],
                    "store_bridge_sync": bridge_sync_info,
                },
                joint_diagnosis=res["upload_joint_diagnosis"],
                user_id=user.get("user_id"),
            )
            res["bound_ad_account_id"] = bound_acc_id
            return res

        try:
            out_res = await _run_db_worker(_work)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except (TableParseError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        out_res["spend_webhook"] = trigger_spend_webhook_after_csv_upload_bg(
            app.state.settings,
            site_id=site_id,
            ad_account_id=str(out_res.get("bound_ad_account_id") or ad_account_id or ""),
            batch_id=out_res.get("batch_id"),
            snapshot_kind=str(out_res.get("snapshot_kind") or snapshot_kind or "DAILY_CANONICAL"),
            settlement_dates_pt=out_res.get("settlement_dates_pt") or [],
        )
        return out_res

    @app.post("/api/csv/upload-ai-diagnosis")
    async def api_upload_ai_diagnosis(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        sid = str(body.get("site_id") or "").strip()
        if not sid:
            raise HTTPException(status_code=400, detail="缺少 site_id")
        enforce_site_scope(user, sid)
        dates = body.get("settlement_dates_pt") if isinstance(body.get("settlement_dates_pt"), list) else []
        batch_id = str(body.get("batch_id") or "").strip() or None

        def _ai_diag_work(wcon):
            out = generate_post_upload_ai_verdict(
                app.state.settings,
                wcon,
                site_id=sid,
                batch_id=batch_id,
                settlement_dates_pt=dates,
                viewer_role=user["role"],
            )
            _persist_upload_ai_verdict(
                wcon,
                site_id=sid,
                batch_id=batch_id,
                settlement_dates_pt=dates,
                ai_verdict=out,
                user_id=user.get("user_id"),
            )
            return out

        return await _run_db_worker(_ai_diag_work)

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
    async def api_store_pull_bridge(site_id: str, request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if not isinstance(body, dict):
            body = {}
        if body.get("bridge_payload") is not None and user["role"] != "ADMIN":
            raise HTTPException(
                status_code=403,
                detail="仅主管可注入自定义桥接同步数据；一线投手请直接触发正常独立站同步",
            )
        try:
            res = await _run_db_worker(
                lambda wcon: StoreLinkAPIClient(app.state.settings, wcon).pull_adbrain_bridge(
                    site_id,
                    override_payload=body.get("bridge_payload"),
                    days=int(body.get("days") or 7),
                    date_from=body.get("from") or body.get("date_from"),
                    date_to=body.get("to") or body.get("date_to"),
                    mode=str(body.get("mode") or "last"),
                )
            )
            app.state.auto_lifecycle.record_manual_sync(
                synced_sites_count=1,
                orders_ingested=int(res.get("orders_ingested") or 0),
                visitors_ingested=int(res.get("visitors_ingested") or 0),
            )
            app.state.auto_lifecycle.trigger_event()
            return res
        except StoreBridgeError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/store/sync-all")
    async def api_store_sync_all(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if not isinstance(body, dict):
            body = {}

        def _sync_work(wcon):
            reg = DynamicRegistry(wcon)
            target_sites = reg.get_user_active_site_ids(user["user_id"], user["role"], operable_only=True)
            client = StoreLinkAPIClient(app.state.settings, wcon)
            results = []
            errors = []
            for sid in target_sites:
                try:
                    r = client.pull_adbrain_bridge(
                        sid,
                        days=int(body.get("days") or 7),
                        date_from=body.get("from") or body.get("date_from"),
                        date_to=body.get("to") or body.get("date_to"),
                        mode=str(body.get("mode") or "last"),
                    )
                    results.append(r)
                except (StoreBridgeError, ValueError) as exc:
                    errors.append({"site_id": sid, "error": str(exc)})
            return results, errors

        results, errors = await _run_db_worker(_sync_work)
        app.state.auto_lifecycle.record_manual_sync(
            synced_sites_count=len(results),
            orders_ingested=sum(int(r.get("orders_ingested") or 0) for r in results),
            visitors_ingested=sum(int(r.get("visitors_ingested") or 0) for r in results),
            error=(errors[0].get("error") if errors else None),
        )
        app.state.auto_lifecycle.trigger_event()
        return {
            "ok": len(errors) == 0,
            "synced_count": len(results),
            "error_count": len(errors),
            "results": results,
            "errors": errors,
            "store_sync_status": app.state.auto_lifecycle.get_store_sync_status(),
        }

    @app.post("/api/store/import-export")
    async def api_store_import_export(
        site_id: str = Form(...),
        attribution_mode: str = Form(""),
        file: UploadFile = File(...),
        user=Depends(current_user),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        raw = await file.read()
        fname = file.filename or "store_export.json"
        try:
            res = await _run_db_worker(
                lambda wcon: ingest_store_export_bytes(
                    wcon,
                    raw,
                    site_id=site_id,
                    filename=fname,
                    attribution_mode=attribution_mode.strip() or None,
                )
            )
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
        try:
            return StoreLinkAPIClient(app.state.settings, con).get_link_options(site_id)
        except StoreBridgeError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/creatives/precheck")
    async def api_creatives_precheck(
        site_id: str = Form(...),
        target_country: str = Form("US"),
        media_type: str = Form("STATIC_IMAGE"),
        hook_tag: str = Form(""),
        selling_point_tag: str = Form(""),
        landing_type: str = Form("CATEGORY"),
        landing_value: str = Form(""),
        primary_text: str = Form(""),
        headline_text: str = Form(""),
        description_text: str = Form(""),
        lab_analysis_id: str = Form(""),
        allow_llm: str = Form("1"),
        file: UploadFile | None = File(None),
        user=Depends(current_user),
    ):
        """Strictly READ-ONLY inline Pre-Check for 【生成投放链接】 (Section 2.6 图 8). ZERO Cxxxx issuance side effects."""
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        img_bytes = await file.read() if file is not None else None
        fname = (file.filename if file else "creative.png") or "creative.png"
        use_llm = str(allow_llm or "1").strip().lower() not in ("0", "false", "no")

        def _precheck_work(wcon):
            return run_creative_precheck(
                app.state.settings,
                wcon,
                site_id=site_id,
                user_id=user["user_id"],
                target_country=target_country,
                media_type=media_type,
                hook_tag=hook_tag,
                selling_point_tag=selling_point_tag,
                landing_type=landing_type,
                landing_value=landing_value,
                primary_text=primary_text,
                headline_text=headline_text,
                description_text=description_text,
                image_bytes=img_bytes,
                filename=fname,
                lab_analysis_id=lab_analysis_id.strip() or None,
                allow_llm=use_llm,
            )

        try:
            return await _run_db_worker(_precheck_work)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/creatives/pre-audit")
    async def api_pre_audit_creative(
        site_id: str = Form(...),
        target_country: str = Form("US"),
        media_type: str = Form("STATIC_IMAGE"),
        post_format: str = Form("LINK_CARD"),
        primary_text: str = Form(""),
        headline_text: str = Form(""),
        description_text: str = Form(""),
        page_name_used: str = Form("Official Research Supply"),
        lab_analysis_id: str = Form(""),
        l1_product_line: str = Form(""),
        l1_offer_structure: str = Form(""),
        l1_target_tier: str = Form(""),
        concept_id: str = Form(""),
        l2b_scene_override: str = Form(""),
        l2b_layout_override: str = Form(""),
        camera_angle_tag: str = Form(""),
        scene_carrier_tag: str = Form(""),
        vial_arrangement_tag: str = Form(""),
        cap_palette_tag: str = Form(""),
        prescription_id: str = Form(""),
        parent_seed_cr_id: str = Form(""),
        hook_tag: str = Form(""),
        format_tag: str = Form(""),
        selling_point_tag: str = Form(""),
        lang_tag: str = Form(""),
        landing_url: str = Form(""),
        lp_ver: str = Form(""),
        store_remark: str = Form(""),
        from_ad_id: str = Form(""),
        call_to_action: str = Form("SHOP_NOW"),
        auto_issue: str = Form(""),
        force_issue: str = Form(""),
        precheck_copy_suggestions_json: str = Form(""),
        precheck_verified_md5: str = Form(""),
        precheck_hard_violations_json: str = Form(""),
        precheck_visual_anchor_cn: str = Form(""),
        async_job: str = Form(""),
        file: UploadFile | None = File(None),
        user=Depends(current_user),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        raw_img = await file.read() if file is not None else b""
        if file is not None and not raw_img and not lab_analysis_id.strip():
            raise HTTPException(status_code=400, detail="上传的图片/封面图文件为空")
        if not raw_img and not lab_analysis_id.strip():
            raise HTTPException(status_code=400, detail="请选择素材图片（视频素材请上传视频封面图），或从审图实验室一键挂载原图")
        fname = (file.filename if file else "creative.png") or "creative.png"

        parsed_precheck_copies: list[dict[str, Any]] | None = None
        if precheck_copy_suggestions_json.strip():
            try:
                raw_pc = json.loads(precheck_copy_suggestions_json)
                if isinstance(raw_pc, list):
                    parsed_precheck_copies = raw_pc
            except ValueError:
                parsed_precheck_copies = None

        parsed_precheck_hv: list[dict[str, Any]] | None = None
        if precheck_hard_violations_json.strip():
            try:
                raw_hv = json.loads(precheck_hard_violations_json)
                if isinstance(raw_hv, list):
                    parsed_precheck_hv = raw_hv
            except ValueError:
                parsed_precheck_hv = None

        def _audit_work(wcon):
            audit_res = audit_and_prepare_link_package(
                app.state.settings,
                wcon,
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
                filename=fname,
                lab_analysis_id=lab_analysis_id.strip() or None,
                l1_product_line=l1_product_line or None,
                l1_offer_structure=l1_offer_structure or None,
                l1_target_tier=l1_target_tier or None,
                concept_id=concept_id or None,
                l2b_scene_override=l2b_scene_override or None,
                l2b_layout_override=l2b_layout_override or None,
                camera_angle_tag=camera_angle_tag.strip() or None,
                scene_carrier_tag=scene_carrier_tag.strip() or None,
                vial_arrangement_tag=vial_arrangement_tag.strip() or None,
                cap_palette_tag=cap_palette_tag.strip() or None,
                prescription_id=prescription_id.strip() or None,
                parent_seed_cr_id=parent_seed_cr_id.strip() or None,
                precheck_copy_suggestions=parsed_precheck_copies,
                precheck_verified_md5=precheck_verified_md5.strip(),
                precheck_hard_violations=parsed_precheck_hv,
                precheck_visual_anchor_cn=precheck_visual_anchor_cn.strip(),
            )
            want_auto = auto_issue.strip().lower() in ("1", "true", "yes")
            want_force = force_issue.strip().lower() in ("1", "true", "yes")
            if want_auto and (want_force or (audit_res.get("verdict") != "HARD_GATE_BLOCK" and audit_res.get("can_issue_link"))):
                issued_res = confirm_and_issue_store_link(
                    app.state.settings,
                    wcon,
                    draft_cr_id=audit_res["draft_cr_id"],
                    user_id=user["user_id"],
                    overrides={
                        "hook_tag": hook_tag.strip() or str(audit_res.get("prefilled_link_package", {}).get("hook_tag") or ""),
                        "format_tag": format_tag.strip() or str(audit_res.get("prefilled_link_package", {}).get("format_tag") or ""),
                        "selling_point_tag": selling_point_tag.strip() or str(audit_res.get("prefilled_link_package", {}).get("selling_point_tag") or ""),
                        "lang_tag": lang_tag.strip(),
                        "landing_url": landing_url.strip() or str(audit_res.get("prefilled_link_package", {}).get("landing_url") or ""),
                        "lp_ver": lp_ver.strip(),
                        "remark": store_remark.strip(),
                        "from_ad_id": from_ad_id.strip(),
                        "call_to_action": call_to_action.strip() or "SHOP_NOW",
                    },
                    use_exploration_bypass=False,
                    force_issue=want_force,
                )
                audit_res["issued_result"] = issued_res
            return audit_res

        if async_job.strip().lower() in ("1", "true", "yes"):
            return _submit_db_ai_job(
                user,
                job_type="PRE_AUDIT_LINK",
                title_cn=f"{site_id} 上线前预审与签发链接",
                fn=_audit_work,
                meta={"source_tab": "issue_link", "site_id": site_id},
            )
        try:
            return await _run_db_worker(_audit_work)
        except StoreBridgeError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc))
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
            return await _run_db_worker(
                lambda wcon: confirm_and_issue_store_link(
                    app.state.settings,
                    wcon,
                    draft_cr_id=draft_id,
                    user_id=user["user_id"],
                    overrides=body.get("overrides") or {},
                    use_exploration_bypass=bool(body.get("use_exploration_bypass")),
                    force_issue=bool(body.get("force_issue")),
                )
            )
        except StoreBridgeError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc))
        except (PermissionError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.patch("/api/creatives/{site_id}/{cr_code}/landing")
    async def api_update_creative_landing(site_id: str, cr_code: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        body = await request.json()
        try:
            return StoreLinkAPIClient(app.state.settings, con).update_creative_landing(
                site_id,
                cr_code.upper(),
                str(body.get("landing_type") or "CATEGORY"),
                str(body.get("landing_value") or ""),
                landing_url=body.get("landing_url"),
                lp_ver=body.get("lp_ver"),
            )
        except StoreBridgeError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    def _set_creative_link_archive_flag(wcon, site_id: str, cr_code: str, archived: bool) -> dict[str, Any]:
        """Lossless UI-only archive toggle on `creatives_vault.links_vault_archived`.
        Preserves lifecycle_state, tracking_url, local files, hashes, orders, visitors, horse-race scoring & sync 100% intact.
        """
        code_up = cr_code.strip().upper()
        row = wcon.execute(
            """
            SELECT global_cr_id, site_id, store_cr_code
            FROM creatives_vault
            WHERE site_id = ? AND (UPPER(COALESCE(store_cr_code, '')) = ? OR global_cr_id = ?)
            LIMIT 1
            """,
            (site_id, code_up, f"{site_id}_{code_up}"),
        ).fetchone()
        if not row:
            raise KeyError(f"未找到素材链接 {site_id}_{code_up}")
        gid = str(row["global_cr_id"])
        real_code = str(row["store_cr_code"] or code_up)
        flag_val = 1 if archived else 0
        wcon.execute(
            "UPDATE creatives_vault SET links_vault_archived = ? WHERE global_cr_id = ?",
            (flag_val, gid),
        )
        wcon.commit()
        return {
            "ok": True,
            "site_id": site_id,
            "store_cr_code": real_code,
            "global_cr_id": gid,
            "links_vault_archived": bool(flag_val),
            "note_cn": (
                f"已归档 {real_code}（仅从「我的素材链接」列表隐藏，订单/访客/赛马与同步数据全部照常保留，可随时恢复显示）"
                if flag_val
                else f"已将 {real_code} 恢复显示在「我的素材链接」列表中"
            ),
        }

    @app.post("/api/creatives/{site_id}/{cr_code}/archive")
    async def api_archive_creative_link(site_id: str, cr_code: str, request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        archived = True if (body is None or "archived" not in body) else bool(body.get("archived"))
        try:
            return await _run_db_worker(lambda wcon: _set_creative_link_archive_flag(wcon, site_id, cr_code, archived))
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/creatives/{site_id}/{cr_code}/generate-copy")
    async def api_generate_creative_companion_copy(site_id: str, cr_code: str, request: Request, user=Depends(current_user)):
        """On-demand companion ad copy generator for already-issued creative links (persisted in `ai_audit_json`)."""
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        use_llm = True if (body is None or "allow_llm" not in body) else bool(body.get("allow_llm"))
        direction_hint = str((body or {}).get("direction_hint") or "").strip()[:160]
        try:
            return await _run_db_worker(
                lambda wcon: generate_companion_copy_for_creative(
                    app.state.settings,
                    wcon,
                    site_id=site_id,
                    cr_code=cr_code,
                    allow_llm=use_llm,
                    direction_hint=direction_hint,
                )
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    async def _run_delete_creative_link(site_id: str, cr_code: str, if_in_use: str = "archive") -> dict[str, Any]:
        try:
            return await _run_db_worker(
                lambda wcon: StoreLinkAPIClient(app.state.settings, wcon).delete_creative_link(
                    site_id,
                    cr_code,
                    if_in_use=if_in_use,
                )
            )
        except StoreBridgeError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={
                    "message": str(exc),
                    "code": exc.error_code or "bridge_error",
                    "reason": exc.reason or "",
                } if exc.error_code in ("creative_in_use", "route_not_deployed") else str(exc),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/creatives/{site_id}/{cr_code}/delete")
    async def api_post_delete_creative_link(site_id: str, cr_code: str, request: Request, user=Depends(current_user)):
        """Call WP bridge §5 `POST /peptide/v1/adbrain/creatives/delete` (with pre-deploy local archive fallback)."""
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if_in_use = str((body or {}).get("if_in_use") or request.query_params.get("if_in_use") or "archive").strip().lower()
        return await _run_delete_creative_link(site_id, cr_code, if_in_use=if_in_use)

    @app.delete("/api/creatives/{site_id}/{cr_code}")
    async def api_delete_creative_link(
        site_id: str,
        cr_code: str,
        if_in_use: str = "archive",
        user=Depends(current_user),
    ):
        """Call WP bridge §5 `POST /peptide/v1/adbrain/creatives/delete` (unused -> delete, in-use -> archive or 409 fail)."""
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        return await _run_delete_creative_link(site_id, cr_code, if_in_use=if_in_use)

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
        mappings = body.get("mappings") or (
            [body] if (body.get("ad_id") or body.get("ad_name") or body.get("campaign_name_raw")) else []
        )
        try:
            res = StoreLinkAPIClient(app.state.settings, con).sync_reclaimed_ads(site_id, mappings)
        except StoreBridgeError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        app.state.auto_lifecycle.trigger_event()
        return res

    @app.post("/api/store/{site_id}/ignore-unreg-ad")
    async def api_ignore_unreg_ad(site_id: str, request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        body = await request.json()
        ad_id = str((body or {}).get("ad_id") or "").strip()
        ad_name = str((body or {}).get("ad_name") or "").strip()
        reason_cn = str((body or {}).get("reason_cn") or "用户标记为爬虫/探测噪音忽略").strip()
        if not ad_id:
            raise HTTPException(status_code=400, detail="缺少要忽略的广告编号 ad_id")
        try:
            return await _run_db_worker(
                lambda wcon: ignore_unreg_ad(
                    wcon,
                    site_id=site_id,
                    ad_id=ad_id,
                    ad_name=ad_name,
                    reason_cn=reason_cn,
                    user_id=user.get("user_id"),
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/store/{site_id}/restore-unreg-ad")
    async def api_restore_unreg_ad(site_id: str, request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        body = await request.json()
        ad_id = str((body or {}).get("ad_id") or "").strip()
        if not ad_id:
            raise HTTPException(status_code=400, detail="缺少要恢复的广告编号 ad_id")
        try:
            return await _run_db_worker(
                lambda wcon: restore_ignored_unreg_ad(wcon, site_id=site_id, ad_id=ad_id)
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/intraday/{site_id}")
    def api_intraday_clinic(site_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_site_scope(user, site_id)
        return diagnose_intraday_diff(DynamicRegistry(con), site_id)

    # ---- Module 6: Dual-Stream Periodic Reports (DAILY / WEEKLY / MONTHLY) ----
    @app.post("/api/reports/generate")
    async def api_generate_report(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        target_uid = str(body.get("user_id") or user["user_id"]).strip()
        enforce_user_scope(user, target_uid)
        rtype = str(body.get("report_type") or "DAILY")
        pkey = body.get("period_key")

        def _rpt_work(wcon):
            rpt = generate_periodic_report(
                app.state.settings,
                wcon,
                user_id=target_uid,
                report_type=rtype,
                period_key=pkey,
                viewer_role=user["role"],
                trigger_mode="MANUAL",
            )
            hm = build_report_generation_heatmap(wcon, user_id=target_uid, days=112)
            return {"ok": True, "report": rpt, "heatmap": hm}

        if body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="GENERATE_REPORT",
                title_cn=f"生成 {rtype} 周期报告 ({target_uid})",
                fn=_rpt_work,
                dedup_key=f"rpt:{target_uid}:{rtype}:{pkey or ''}",
                meta={"source_tab": "overview" if user["role"] == "ADMIN" else "my_cockpit", "report_type": rtype, "user_id": target_uid},
            )
        return await _run_db_worker(_rpt_work)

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

    @app.get("/api/reports/heatmap")
    def api_reports_heatmap(
        user_id: str | None = None,
        days: int = 112,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        target_uid = str(user_id or user["user_id"]).strip()
        enforce_user_scope(user, target_uid)
        hm = build_report_generation_heatmap(con, user_id=target_uid, days=days)
        return {"ok": True, "user_id": target_uid, "heatmap": hm}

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

    @app.post("/api/reports/commitments")
    async def api_add_daily_commitment(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        target_uid = str(body.get("user_id") or user["user_id"]).strip()
        enforce_user_scope(user, target_uid)
        text = str(body.get("text") or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="请填写待办承诺内容")
        sid = str(body.get("site_id") or "").strip() or None
        if sid:
            enforce_site_scope(user, sid)
        return add_or_upsert_daily_commitment(
            app.state.settings,
            con,
            user_id=target_uid,
            text=text,
            period_key=body.get("period_key"),
            ad_account_id=str(body.get("ad_account_id") or "").strip() or None,
            site_id=sid,
            ad_id=str(body.get("ad_id") or "").strip() or None,
            global_cr_id=str(body.get("global_cr_id") or "").strip() or None,
            commitment_id=str(body.get("commitment_id") or "").strip() or None,
            viewer_role=user["role"],
        )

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
        external_cross_context_json: str = Form(""),
        selected_folder_name: str = Form(""),
        selected_intel_ids_json: str = Form(""),
        copy_intensity: str = Form("AGGRESSIVE"),
        async_job: str = Form(""),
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
        fname = (file.filename if file else "draft.png") or "draft.png"
        ext_cross_ctx: dict[str, Any] | None = None
        if external_cross_context_json.strip():
            try:
                parsed_ctx = json.loads(external_cross_context_json)
                if isinstance(parsed_ctx, dict):
                    ext_cross_ctx = parsed_ctx
            except ValueError:
                ext_cross_ctx = None
        sel_ids: list[int | str] | None = None
        if selected_intel_ids_json.strip():
            try:
                parsed_ids = json.loads(selected_intel_ids_json)
                if isinstance(parsed_ids, list):
                    sel_ids = [x for x in parsed_ids if str(x).strip()]
            except ValueError:
                sel_ids = [x.strip() for x in selected_intel_ids_json.split(",") if x.strip()]

        def _lab_work(wcon):
            return analyze_creative_standalone(
                app.state.settings,
                wcon,
                user_id=user["user_id"],
                viewer_role=user["role"],
                scene_mode=scene_mode,
                site_id=site_id.strip() or None,
                target_country=target_country,
                primary_text=primary_text,
                headline_text=headline_text,
                description_text=description_text,
                source_cr_id=source_cr_id.strip() or None,
                image_bytes=img_bytes,
                filename=fname,
                external_cross_context=ext_cross_ctx,
                selected_folder_name=selected_folder_name.strip() or None,
                selected_intel_ids=sel_ids,
                copy_intensity=copy_intensity.strip() or "AGGRESSIVE",
            )

        if async_job.strip().lower() in ("1", "true", "yes"):
            mode_lbl = {
                "PRE_LAUNCH_DRAFT": "审新图",
                "LIVE_CREATIVE_DIAGNOSIS": "老图诊病",
                "COMPETITOR_TEARDOWN": "拆解同行",
            }.get(str(scene_mode or "").upper(), "素材解析")
            subject_lbl = source_cr_id.strip() or (ext_cross_ctx.get("competitor_page") if isinstance(ext_cross_ctx, dict) else "") or fname
            site_tag = f" · {site_id.strip()}" if site_id.strip() else ""
            return _submit_db_ai_job(
                user,
                job_type="CREATIVE_LAB_ANALYZE",
                title_cn=f"{mode_lbl}：{str(subject_lbl)[:26]}{site_tag}",
                fn=_lab_work,
                meta={
                    "source_tab": "creative_lab",
                    "scene_mode": str(scene_mode or "PRE_LAUNCH_DRAFT").upper(),
                    "site_id": site_id.strip(),
                    "source_cr_id": source_cr_id.strip(),
                    "filename": fname,
                },
            )
        try:
            return await _run_db_worker(_lab_work)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/creative-lab/generate-image")
    async def api_creative_lab_generate_image(request: Request, user=Depends(current_user)):
        """RETIRED (V4 Round-2 §2.6): In-app Nano Banana AI image generation has been permanently removed."""
        enforce_roles(user, "ADMIN", "BUYER")
        raise HTTPException(
            status_code=410,
            detail="站内 AI 生图功能已下线，请复制纯文本改图提示词至外部绘图工具使用",
        )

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
    def api_list_review_sessions(preview_user_id: str | None = None, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        return {"ok": True, "sessions": list_review_sessions(con, user, limit=50, filter_user_id=preview_user_id)}

    @app.get("/api/review/sessions/{session_id}")
    def api_get_review_session(session_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return {"ok": True, "session": get_review_session(con, session_id, user)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.get("/api/review/sessions/{session_id}/stream")
    async def api_attach_review_session_stream(session_id: str, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        con = connect_db(app.state.settings.db_path)
        try:
            get_review_session(con, session_id, user)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        finally:
            con.close()
        gen = attach_review_session_stream(
            app.state.settings,
            session_id=session_id,
            user_ctx=user,
        )
        return StreamingResponse(
            gen,
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.patch("/api/review/sessions/{session_id}")
    async def api_rename_review_session(session_id: str, request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        title_cn = str((body or {}).get("title_cn") or "").strip()
        try:
            return await _run_db_worker(lambda wcon: rename_review_session(wcon, session_id, user, title_cn))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400 if "不能为空" in str(exc) else 404, detail=str(exc))

    @app.delete("/api/review/sessions/{session_id}")
    async def api_delete_review_session(session_id: str, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return await _run_db_worker(lambda wcon: delete_review_session(wcon, session_id, user))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/review/sessions")
    async def api_create_review_session(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        try:
            sess = await _run_db_worker(
                lambda wcon: create_review_session(
                    app.state.settings,
                    wcon,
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
            )
            return {"ok": True, "session": sess}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))

    @app.post("/api/review/sessions/{session_id}/message")
    async def api_append_review_message(session_id: str, request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        q = str(body.get("question") or "").strip()
        if not q:
            raise HTTPException(status_code=400, detail="请输入追问内容")
        try:
            sess = await _run_db_worker(
                lambda wcon: append_review_message(
                    app.state.settings,
                    wcon,
                    session_id=session_id,
                    user_ctx=user,
                    question=q,
                    preset_key=body.get("preset_key"),
                    mode=str(body.get("mode") or "deep"),
                )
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
        fname = file.filename or "sku_sheet.xlsx"
        try:
            return await run_in_threadpool(parse_sku_sheet_preview, raw, fname, fx)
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

    @app.get("/api/admin/export/vendor-topup.csv")
    def api_admin_export_vendor_topup_csv(user=Depends(current_user), con=Depends(get_db)):
        import csv as _csv
        import io as _io

        enforce_roles(user, "ADMIN")
        sheet = generate_vendor_topup_sheet(con)
        buf = _io.StringIO()
        w = _csv.writer(buf)
        w.writerow([
            "号商代码", "站点ID", "站点名称", "广告账户ID", "母主体", "账户状态",
            "充值点位", "累计充值(USD)", "累计消耗(USD)", "估算余额(USD)",
            "建议补充本金(USD)", "含点位应付总额(USD)",
        ])
        for a in sheet.get("accounts") or []:
            w.writerow([
                a.get("vendor_code") or "",
                a.get("site_id") or "",
                a.get("site_display_name") or "",
                a.get("ad_account_id") or "",
                a.get("owner_entity_name") or "",
                a.get("account_status_cn") or a.get("account_status") or "",
                f"{float(a.get('topup_fee_rate') or 0.0) * 100:.2f}%",
                a.get("total_topup_usd") or 0.0,
                a.get("spent_usd") or 0.0,
                a.get("est_balance_usd") or 0.0,
                a.get("suggest_topup_usd") or 0.0,
                a.get("payable_with_fee_usd") or 0.0,
            ])
        w.writerow([
            "合计", "", "", "", "", "", "", "", "", "",
            sheet.get("total_suggest_principal_usd") or 0.0,
            sheet.get("total_payable_with_fee_usd") or 0.0,
        ])
        csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="vendor_topup_{today_pt_str()}.csv"'},
        )

    @app.get("/api/admin/export/dual-roi.csv")
    def api_admin_export_dual_roi_csv(user=Depends(current_user), con=Depends(get_db)):
        import csv as _csv
        import io as _io

        enforce_roles(user, "ADMIN")
        reg = DynamicRegistry(con)
        fleet = compute_dual_roi_ledger(reg, None)
        sites = reg.list_sites(active_only=False)
        buf = _io.StringIO()
        w = _csv.writer(buf)
        w.writerow([
            "范围", "站点名称", "站内实收(USD)", "私域实收(USD)", "总实收(USD)",
            "实付单数", "未付结账单", "活跃导表花费(USD)", "死户导表花费(USD)",
            "死户未导出烧毁(USD)", "真实含点位总烧毁(USD)", "活跃户表面ROI",
            "全盘真实ROI", "广告前账面毛利(USD)", "账面净利润(USD)", "现金流净盈亏(USD)",
        ])

        def _row(scope_lbl: str, name_lbl: str, d: dict[str, Any]) -> list[Any]:
            return [
                scope_lbl,
                name_lbl,
                d.get("store_paid_usd") or 0.0,
                d.get("wa_paid_usd") or 0.0,
                d.get("total_paid_usd") or 0.0,
                d.get("paid_orders_cnt") or 0,
                d.get("unpaid_checkout_cnt") or 0,
                d.get("active_csv_spend_usd") or 0.0,
                d.get("dead_csv_spend_usd") or 0.0,
                d.get("unexported_dead_burn_usd") or 0.0,
                d.get("true_full_ad_burn_usd") or 0.0,
                d.get("partial_active_roi") if d.get("partial_active_roi") is not None else "",
                d.get("true_global_roi") if d.get("true_global_roi") is not None else "",
                d.get("acct_profit_before_ads_usd") or 0.0,
                d.get("net_desk_profit_usd") or 0.0,
                d.get("net_desk_cashflow_usd") or 0.0,
            ]

        w.writerow(_row("ALL_FLEET", "全盘合计", fleet))
        for s in sites:
            sid = str(s["site_id"])
            sd = compute_dual_roi_ledger(reg, [sid])
            w.writerow(_row(sid, str(s.get("site_display_name") or sid), sd))
        csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="dual_roi_ledger_{today_pt_str()}.csv"'},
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
            "roas_sandbox": compute_company_scaling_roas_sandbox(reg),
        }

    @app.get("/api/admin/roas-sandbox")
    def api_admin_get_roas_sandbox(
        country_code: str = "US",
        monthly_fixed_cost_usd: float | None = None,
        monthly_ad_spend_usd: float | None = None,
        current_roas: float | None = None,
        new_hire_monthly_cny: float | None = None,
        aov_override_usd: float | None = None,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN")
        reg = DynamicRegistry(con)
        return {
            "ok": True,
            "roas_sandbox": compute_company_scaling_roas_sandbox(
                reg,
                monthly_fixed_cost_usd=monthly_fixed_cost_usd,
                monthly_ad_spend_usd=monthly_ad_spend_usd,
                current_roas=current_roas,
                new_hire_monthly_cny=new_hire_monthly_cny,
                aov_override_usd=aov_override_usd,
                country_code=country_code,
            ),
        }

    @app.post("/api/admin/roas-sandbox")
    async def api_admin_post_roas_sandbox(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        reg = DynamicRegistry(con)
        persist = bool(body.get("persist", True))
        fixed_val = body.get("monthly_fixed_cost_usd")
        seat_val = body.get("new_hire_monthly_cny")
        if persist:
            if fixed_val is not None and str(fixed_val).strip() != "":
                reg.set_hyperparam("executive_monthly_fixed_cost_usd", round(max(0.0, float(fixed_val)), 2))
            if seat_val is not None and str(seat_val).strip() != "":
                reg.set_hyperparam("executive_seat_monthly_cost_cny", round(max(1000.0, float(seat_val)), 2))

        def _opt_float(k: str) -> float | None:
            v = body.get(k)
            if v is None or str(v).strip() == "":
                return None
            return float(v)

        return {
            "ok": True,
            "roas_sandbox": compute_company_scaling_roas_sandbox(
                reg,
                monthly_fixed_cost_usd=_opt_float("monthly_fixed_cost_usd"),
                monthly_ad_spend_usd=_opt_float("monthly_ad_spend_usd"),
                current_roas=_opt_float("current_roas"),
                new_hire_monthly_cny=_opt_float("new_hire_monthly_cny"),
                aov_override_usd=_opt_float("aov_override_usd"),
                country_code=str(body.get("country_code") or "US"),
            ),
        }

    @app.get("/api/skus/market-demand")
    def api_sku_market_demand(country_code: str = "US", days: int = 30, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        return rank_skus_by_market_demand_and_margin(DynamicRegistry(con), country_code=country_code, days=days, viewer_role=user["role"])

    # ---- Module 13: AI Contextual 5-Dimension Buyer Growth Diagnosis ----
    @app.post("/api/coaching/evaluate/{user_id}")
    async def api_coaching_evaluate(user_id: str, request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        enforce_user_scope(user, user_id)
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}

        def _eval_work(wcon):
            return {
                "ok": True,
                "evaluation": evaluate_buyer_growth_contextual(
                    app.state.settings,
                    wcon,
                    user_id=user_id,
                    viewer_role=user["role"],
                ),
            }

        if isinstance(body, dict) and body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="COACHING_EVAL",
                title_cn=f"五维能力重评 ({user_id})",
                fn=_eval_work,
                dedup_key=f"coach:{user_id}",
                meta={"source_tab": "review_rules" if user["role"] == "ADMIN" else "my_review_growth"},
            )
        try:
            return await _run_db_worker(_eval_work)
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

    # ---- Dual-Leaderboard Horse-Racing Engine, Promotion & Blacklist (`TECH` -> 403) ----
    @app.get("/api/horse-race/board")
    def api_horse_race_board(
        site_id: str = "",
        country_code: str = "",
        start_date: str | None = None,
        end_date: str | None = None,
        preview_user_id: str | None = None,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        """Arbitrary-date Horse-Race board (Section 2.2 图 2 红框 1). ZERO automatic AI calls."""
        enforce_roles(user, "ADMIN", "BUYER")
        reg = DynamicRegistry(con)
        if user["role"] == "ADMIN":
            if site_id.strip():
                scoped = [site_id.strip()]
            elif preview_user_id and preview_user_id.strip():
                scoped = reg.get_user_active_site_ids(preview_user_id.strip(), "BUYER")
            else:
                scoped = None
        else:
            allowed = user.get("allowed_site_ids") or []
            if site_id.strip():
                enforce_site_scope(user, site_id.strip())
                scoped = [site_id.strip()]
            else:
                scoped = allowed
        return build_horse_race_board(
            reg,
            site_ids=scoped,
            start_date=start_date,
            end_date=end_date,
            country_filter=country_code.strip() or None,
            viewer_role=user["role"],
        )

    @app.post("/api/horse-race/window-ai-analysis")
    async def api_horse_race_window_ai_analysis(request: Request, user=Depends(current_user)):
        """Manual-click multi-source AI analysis for selected Horse-Race date window (Section 2.2 图 2 红框 2)."""
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        sid = str((body or {}).get("site_id") or "").strip()
        if user["role"] == "ADMIN":
            scoped = [sid] if sid else None
        else:
            allowed = user.get("allowed_site_ids") or []
            if sid:
                enforce_site_scope(user, sid)
                scoped = [sid]
            else:
                scoped = allowed
        s_date = (body or {}).get("start_date")
        e_date = (body or {}).get("end_date")
        cc = str((body or {}).get("country_code") or "").strip() or None
        allow_llm = bool((body or {}).get("allow_llm", True))

        def _hr_ai_work(wcon):
            return run_horse_race_window_ai_analysis(
                app.state.settings,
                wcon,
                site_ids=scoped,
                start_date=s_date,
                end_date=e_date,
                country_filter=cc,
                viewer_role=user["role"],
                allow_llm=allow_llm,
            )

        if isinstance(body, dict) and body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="HORSE_RACE_WINDOW_AI",
                title_cn=f"赛马窗口 AI 多源分析 ({s_date or '今日'}~{e_date or s_date or '今日'})",
                fn=_hr_ai_work,
                meta={"source_tab": "campaigns_creatives", "site_id": sid},
            )
        return await _run_db_worker(_hr_ai_work)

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

    @app.post("/api/horse-race/ai-remix-prescriptions")
    async def api_horse_race_ai_remix_prescriptions(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        seed_id = str((body or {}).get("seed_global_cr_id") or "").strip()
        if not seed_id:
            raise HTTPException(status_code=400, detail="缺少种子素材编号 seed_global_cr_id")
        allow_llm = bool((body or {}).get("allow_llm", True))
        if isinstance(body, dict) and body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="AI_REMIX_RX",
                title_cn=f"跨站爆款基因配方 ({seed_id})",
                fn=lambda wcon: generate_ai_remix_prescriptions(app.state.settings, wcon, seed_id, allow_llm=allow_llm),
                dedup_key=f"remix:{seed_id}",
            )
        try:
            return await _run_db_worker(
                lambda wcon: generate_ai_remix_prescriptions(app.state.settings, wcon, seed_id, allow_llm=allow_llm)
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/horse-race/ai-reuse-plan")
    async def api_horse_race_ai_reuse_plan(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        seed_id = str((body or {}).get("seed_global_cr_id") or (body or {}).get("global_cr_id") or "").strip()
        if not seed_id:
            raise HTTPException(status_code=400, detail="缺少待诊断素材编号 seed_global_cr_id")
        row = con.execute("SELECT site_id FROM creatives_vault WHERE global_cr_id = ?", (seed_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"未找到对应素材: {seed_id}")
        enforce_site_scope(user, row["site_id"])
        allow_llm = bool((body or {}).get("allow_llm", True))

        def _reuse_work(wcon):
            return diagnose_horse_race_reuse_plan(
                app.state.settings,
                wcon,
                seed_id,
                viewer_role=user["role"],
                viewer_user_id=user["user_id"],
                allow_llm=allow_llm,
            )

        if isinstance(body, dict) and body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="AI_REUSE_PLAN",
                title_cn=f"AI 赛马复用诊断 ({seed_id})",
                fn=_reuse_work,
                dedup_key=f"reuse:{user['role']}:{seed_id}",
            )
        try:
            return await _run_db_worker(_reuse_work)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/horse-race/dispatch-reuse-prescriptions")
    async def api_horse_race_dispatch_reuse_prescriptions(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        seed_id = str((body or {}).get("seed_global_cr_id") or "").strip()
        if not seed_id:
            raise HTTPException(status_code=400, detail="缺少种子素材编号 seed_global_cr_id")
        mode = str((body or {}).get("dispatch_mode") or "CROSS_SITE_GENE_CLONE").strip().upper()
        if mode == "CROSS_SITE_GENE_CLONE":
            enforce_roles(user, "ADMIN")
        else:
            row = con.execute("SELECT site_id FROM creatives_vault WHERE global_cr_id = ?", (seed_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail=f"未找到对应素材: {seed_id}")
            enforce_site_scope(user, row["site_id"])

        def _dispatch_work(wcon):
            return dispatch_reuse_prescriptions_to_buyers(
                app.state.settings,
                wcon,
                dict(body or {}),
                actor_user=user,
            )

        if isinstance(body, dict) and body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="DISPATCH_REUSE_RX",
                title_cn=f"派发爆款基因复用任务 ({seed_id})",
                fn=_dispatch_work,
                dedup_key=f"dispatch_reuse:{mode}:{seed_id}",
            )
        try:
            return await _run_db_worker(_dispatch_work)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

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

    @app.post("/api/horse-race/archive")
    async def api_horse_race_archive(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        cr_id = str(body.get("global_cr_id") or "").strip()
        if not cr_id:
            raise HTTPException(status_code=400, detail="请指定待归档素材编号")
        row = con.execute("SELECT site_id FROM creatives_vault WHERE global_cr_id = ?", (cr_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="未找到对应素材")
        enforce_site_scope(user, row["site_id"])
        try:
            return archive_creative_slot(
                DynamicRegistry(con),
                cr_id,
                reason_cn=str(body.get("reason_cn") or "停投归档（释放测试槽位）"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/battle-plan/generate")
    async def api_battle_plan_generate(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        sid = str(body.get("site_id") or "").strip()
        if not sid:
            raise HTTPException(status_code=400, detail="请指定站点编号 site_id")
        enforce_site_scope(user, sid)
        force_flag = bool(body.get("force", True))

        def _bp_work(wcon):
            plan = generate_ai_site_battle_plan(app.state.settings, wcon, sid, force=force_flag, viewer_role=user["role"])
            return {"ok": True, "site_id": sid, "plan": plan}

        if body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="BATTLE_PLAN_GENERATE",
                title_cn=f"{sid} 首席操盘官作战方案",
                fn=_bp_work,
                dedup_key=f"bp:{sid}",
                meta={"source_tab": "overview" if user["role"] == "ADMIN" else "my_cockpit", "site_id": sid},
            )
        try:
            return await _run_db_worker(_bp_work)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/battle-plan/generate-all")
    async def api_battle_plan_generate_all(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}

        def _bp_all_work(wcon):
            reg = DynamicRegistry(wcon)
            results: dict[str, Any] = {}
            for s in reg.list_sites(active_only=True, operable_only=True):
                sid = s["site_id"]
                if str(s.get("active_clean_domain") or "").endswith(".local"):
                    continue
                results[sid] = generate_ai_site_battle_plan(app.state.settings, wcon, sid, force=True)
            return {"ok": True, "count": len(results), "plans": results}

        if isinstance(body, dict) and body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="BATTLE_PLAN_ALL",
                title_cn="全站在投作战方案重算",
                fn=_bp_all_work,
                dedup_key="bp:ALL",
            )
        return await _run_db_worker(_bp_all_work)

    @app.post("/api/wa-inquiries/ingest")
    async def api_ingest_wa_inquiry(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER", "CS")
        body = await request.json()
        sid = str(body.get("site_id") or "").strip()
        if not sid:
            raise HTTPException(status_code=400, detail="缺少 site_id")
        if user["role"] == "BUYER":
            enforce_site_scope(user, sid)
        return ingest_whatsapp_inquiry(DynamicRegistry(con), body)

    # ---- Phase 4 & 5: 4-Layer Hybrid Knowledge Vault, 80/20 Recommender & WhatsApp VoC Goldmine ----
    @app.get("/api/me/recommendations")
    def api_get_me_recommendations(
        site_id: str = "",
        country_code: str = "US",
        auto_init: bool = False,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        sid = site_id.strip()
        if not sid:
            allowed = user.get("allowed_site_ids") or []
            if allowed:
                sid = str(allowed[0])
            else:
                first_s = con.execute("SELECT site_id FROM sites WHERE is_active = 1 ORDER BY site_id LIMIT 1").fetchone()
                sid = str(first_s["site_id"]) if first_s else "s0008"
        enforce_site_scope(user, sid)
        try:
            return list_site_prescriptions(
                app.state.settings,
                con,
                site_id=sid,
                user_id=user["user_id"],
                country_code=country_code,
                viewer_role=user["role"],
                auto_generate_if_empty=bool(auto_init),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/recommendations/generate")
    async def api_generate_recommendations(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        sid = str(body.get("site_id") or "").strip()
        if not sid:
            allowed = user.get("allowed_site_ids") or []
            if not allowed:
                raise HTTPException(status_code=400, detail="请指定站点编号 site_id")
            sid = str(allowed[0])
        enforce_site_scope(user, sid)
        cc = str(body.get("country_code") or "US").strip().upper()
        b_size = int(body.get("batch_size") or 4)
        allow_llm = bool(body.get("allow_llm", True))
        target_uid = str(body.get("user_id") or user["user_id"])

        def _rx_work(wcon):
            return generate_creative_prescriptions(
                app.state.settings,
                wcon,
                site_id=sid,
                user_id=target_uid,
                country_code=cc,
                batch_size=b_size,
                viewer_role=user["role"],
                allow_llm=allow_llm,
            )

        if body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="GENERATE_RX_BATCH",
                title_cn=f"{sid} ({cc}) 80/20 防撞处方单",
                fn=_rx_work,
                dedup_key=f"rx:{sid}:{cc}",
                meta={"source_tab": "today_tasks", "site_id": sid},
            )
        try:
            return await _run_db_worker(_rx_work)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/recommendations/{prescription_id}/adopt")
    def api_adopt_recommendation(prescription_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        rx_row = con.execute("SELECT site_id FROM creative_prescriptions_log WHERE prescription_id = ?", (prescription_id,)).fetchone()
        if not rx_row:
            raise HTTPException(status_code=404, detail="未找到对应素材处方单")
        enforce_site_scope(user, rx_row["site_id"])
        return adopt_prescription_for_link_studio(con, prescription_id, viewer_role=user["role"])

    @app.post("/api/recommendations/{prescription_id}/dismiss")
    def api_dismiss_recommendation(prescription_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        rx_row = con.execute("SELECT site_id FROM creative_prescriptions_log WHERE prescription_id = ?", (prescription_id,)).fetchone()
        if not rx_row:
            raise HTTPException(status_code=404, detail="未找到对应素材处方单")
        enforce_site_scope(user, rx_row["site_id"])
        return dismiss_prescription(con, prescription_id)

    @app.get("/api/voc/scrm-status")
    def api_voc_scrm_status(site_id: str = "", user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER", "CS")
        sid = site_id.strip() or None
        if sid and user["role"] == "BUYER":
            enforce_site_scope(user, sid)
        return get_scrm_sync_status(app.state.settings, con, site_id=sid)

    @app.post("/api/voc/scrm-pull")
    async def api_voc_scrm_pull(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER", "CS")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        sid = str((body or {}).get("site_id") or "").strip() or None
        if sid and user["role"] == "BUYER":
            enforce_site_scope(user, sid)
        allow_llm = bool((body or {}).get("allow_llm", True))

        def _scrm_work(wcon):
            return pull_scrm_buffer(
                app.state.settings,
                wcon,
                site_id=sid,
                user_id=user["user_id"],
                trigger_source="manual",
                allow_llm=allow_llm,
            )

        if isinstance(body, dict) and body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="SCRM_BUFFER_PULL",
                title_cn=f"SCRM 缓冲区客户对话拉取与 AI 原声分析{(' · ' + sid) if sid else ''}",
                fn=_scrm_work,
                meta={"source_tab": "today_tasks", "site_id": sid or ""},
            )
        return await _run_db_worker(_scrm_work)

    @app.get("/api/voc/insights")
    def api_list_voc_insights(country_code: str = "", status: str = "APPROVED_ACTIVE", user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER", "CS")
        clauses = ["1=1"]
        params: list[Any] = []
        if country_code.strip():
            clauses.append("country_code = ?")
            params.append(country_code.strip().upper())
        if status.strip() and status.strip().upper() != "ALL":
            clauses.append("status = ?")
            params.append(status.strip().upper())
        rows = [
            dict(r)
            for r in con.execute(
                f"SELECT * FROM whatsapp_voc_insights WHERE {' AND '.join(clauses)} ORDER BY hit_count DESC, updated_at DESC, voc_id DESC LIMIT 60",
                params,
            ).fetchall()
        ]
        for r in rows:
            meta = OBJECTION_CATEGORY_META.get(str(r.get("objection_category") or "").upper(), {})
            r["category_label_cn"] = meta.get("label_cn") or r.get("objection_category")
            # Buyers never see sibling site_id
            if user["role"] != "ADMIN":
                r.pop("site_id", None)
        return {
            "ok": True,
            "categories": [{"code": k, "label_cn": v["label_cn"]} for k, v in OBJECTION_CATEGORY_META.items()],
            "items": rows,
        }

    @app.post("/api/voc/quick-tag")
    async def api_voc_quick_tag(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER", "CS")
        body = await request.json()
        sid = str(body.get("site_id") or "").strip() or None
        if sid and user["role"] == "BUYER":
            enforce_site_scope(user, sid)
        try:
            item = submit_voc_quick_tag(
                con,
                site_id=sid,
                country_code=str(body.get("country_code") or "US"),
                user_id=user["user_id"],
                objection_category=str(body.get("objection_category") or "SHIPPING_CUSTOMS"),
                customer_raw_quote=str(body.get("customer_raw_quote") or ""),
                winning_rebuttal_text=str(body.get("winning_rebuttal_text") or ""),
                rescued_paid_orders_cnt=int(body.get("rescued_paid_orders_cnt") or 0),
            )
            return {"ok": True, "item": item}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/voc/{voc_id}/hit")
    async def api_voc_increment_hit(voc_id: int, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER", "CS")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        try:
            item = increment_voc_hit(con, voc_id, add_rescued_order=int(body.get("add_rescued_order") or 0))
            return {"ok": True, "item": item}
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/voc/batch-extract")
    async def api_voc_batch_extract(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER", "CS")
        body = await request.json()
        sid = str(body.get("site_id") or "").strip() or None
        if sid and user["role"] == "BUYER":
            enforce_site_scope(user, sid)
        raw_tr = str(body.get("raw_transcript") or "")
        cc = str(body.get("country_code") or "US")
        auto_app = bool(body.get("auto_approve", True))

        def _voc_work(wcon):
            return extract_voc_from_chat_batch(
                app.state.settings,
                wcon,
                raw_transcript=raw_tr,
                country_code=cc,
                site_id=sid,
                user_id=user["user_id"],
                auto_approve=auto_app,
            )

        if body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="VOC_BATCH_EXTRACT",
                title_cn=f"WhatsApp 原声脱敏提炼 ({cc})",
                fn=_voc_work,
            )
        try:
            return await _run_db_worker(_voc_work)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/voc/{voc_id}/status")
    async def api_voc_update_status(voc_id: int, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json()
        new_st = str(body.get("status") or "APPROVED_ACTIVE").strip().upper()
        if new_st not in ("PENDING_REVIEW", "APPROVED_ACTIVE", "ARCHIVED"):
            raise HTTPException(status_code=400, detail="状态无效")
        con.execute("UPDATE whatsapp_voc_insights SET status = ?, updated_at = ? WHERE voc_id = ?", (new_st, utc_now_iso(), int(voc_id)))
        con.commit()
        return {"ok": True, "voc_id": voc_id, "status": new_st}

    @app.get("/api/knowledge/vault-overview")
    def api_admin_knowledge_vault_overview(country_code: str = "US", user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        ensure_knowledge_vault_initialized(con)
        cc = (country_code or "US").strip().upper()
        l1_heatmap = build_admin_skin_heatmap_matrix(con, country_code=cc)
        posteriors = [
            {
                **dict(r),
                "posterior_win_rate_pct": round(float(r["alpha_post"]) / max(0.01, float(r["alpha_post"]) + float(r["beta_post"])) * 100.0, 1),
                "vso_cpa_usd": round(float(r["real_ad_outlay_usd"]) / int(r["vso_total_cnt"]), 2) if int(r["vso_total_cnt"] or 0) > 0 else None,
            }
            for r in con.execute(
                "SELECT * FROM creative_slot_posteriors WHERE country_code = ? ORDER BY hierarchy_level DESC, (alpha_post / (alpha_post + beta_post)) DESC",
                (cc,),
            ).fetchall()
        ]
        cases = [dict(r) for r in con.execute("SELECT * FROM contrastive_case_vault ORDER BY updated_at DESC LIMIT 40").fetchall()]
        voc_items = [dict(r) for r in con.execute("SELECT * FROM whatsapp_voc_insights ORDER BY hit_count DESC, updated_at DESC LIMIT 40").fetchall()]
        batches = [
            {
                "batch_id": r["batch_id"],
                "created_at": r["created_at"],
                "status": r["status"],
                "settled_creatives_cnt": r["settled_creatives_cnt"],
                "censored_early_ban_cnt": r["censored_early_ban_cnt"],
                "approved_by": r["approved_by"],
                "applied_at": r["applied_at"],
                "proposed_summary": (json.loads(r["proposed_diff_json"] or "{}").get("summary_stats") or {}),
                "slot_diffs_cn": (json.loads(r["proposed_diff_json"] or "{}").get("slot_diffs_cn") or []),
            }
            for r in con.execute("SELECT * FROM knowledge_sync_staging ORDER BY created_at DESC LIMIT 12").fetchall()
        ]
        censored_creatives = [
            dict(r)
            for r in con.execute(
                "SELECT global_cr_id, site_id, target_country, hook_tag, selling_point_tag, created_at FROM creatives_vault WHERE is_censored_early_ban = 1 ORDER BY created_at DESC LIMIT 20"
            ).fetchall()
        ]
        return {
            "ok": True,
            "country_code": cc,
            "l1_skin_heatmap": l1_heatmap,
            "l2_slot_posteriors": posteriors,
            "l3_contrastive_cases": cases,
            "l3_voc_insights": voc_items,
            "l4_sync_batches": batches,
            "l4_censored_early_ban_creatives": censored_creatives,
        }

    @app.post("/api/knowledge/stage-weekly-sync")
    def api_stage_weekly_sync(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        return stage_weekly_knowledge_sync(con, settings=app.state.settings)

    @app.post("/api/admin/orders/recalc-fallback-costs")
    def api_admin_recalc_fallback_orders(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        return recalculate_fallback_orders_costs(DynamicRegistry(con))

    @app.post("/api/knowledge/batches/{batch_id}/apply")
    def api_apply_knowledge_batch(batch_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        try:
            return apply_knowledge_sync_batch(con, batch_id, approved_by=user["username"])
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/knowledge/batches/{batch_id}/rollback")
    def api_rollback_knowledge_batch(batch_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        try:
            return rollback_knowledge_sync_batch(con, batch_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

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

    @app.post("/api/admin/reconcile-legacy-state")
    async def api_admin_reconcile_legacy_state(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        res = reconcile_legacy_and_dead_assets_state(con, body if isinstance(body, dict) else {})
        app.state.auto_lifecycle.trigger_event()
        return res

    # ---- Phase 2: One-Click Asset Status Controls (`ADMIN` & Scoped `BUYER`; `TECH` -> 403) ----
    def _apply_single_account_status_change(
        con,
        *,
        user: dict[str, Any],
        acc_id: str,
        raw_status: str,
        status_reason: str = "",
        site_id_hint: str | None = None,
        mark_legacy_unbound: bool = False,
    ) -> dict[str, Any]:
        from .ingestors.fb_csv_parser import sync_legacy_unbound_creatives

        clean_acc = str(acc_id or "").strip()
        if not clean_acc:
            raise HTTPException(status_code=400, detail="缺少广告账户编号 ad_account_id")
        existing = con.execute("SELECT * FROM ad_accounts_ledger WHERE ad_account_id = ?", (clean_acc,)).fetchone()
        if existing:
            sid = str(existing["site_id"])
        else:
            snap = con.execute("SELECT site_id FROM ad_insights_snapshots WHERE ad_account_id = ? LIMIT 1", (clean_acc,)).fetchone()
            sid = str((snap["site_id"] if snap else "") or site_id_hint or "").strip()
            if not sid:
                if user["role"] == "BUYER" and user.get("allowed_site_ids"):
                    sid = str(user["allowed_site_ids"][0])
                else:
                    raise HTTPException(status_code=404, detail=f"未找到广告账户 {clean_acc} 的归属站点")
        enforce_site_scope(user, sid)

        new_st = normalize_account_status(raw_status, default="BANNED")
        operable = is_account_operable(new_st)
        now = utc_now_iso()
        reason = str(status_reason or ("恢复正常在投" if operable else "一线/主管一键标记封停或停用")).strip()
        disabled_val = None if operable else now

        if existing:
            con.execute(
                """
                UPDATE ad_accounts_ledger
                SET account_status = ?,
                    status_reason = ?,
                    disabled_at = CASE WHEN ? IS NULL THEN NULL ELSE COALESCE(disabled_at, ?) END,
                    updated_at = ?
                WHERE ad_account_id = ?
                """,
                (new_st, reason, disabled_val, disabled_val, now, clean_acc),
            )
        else:
            con.execute(
                """
                INSERT INTO ad_accounts_ledger (
                    ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                    account_timezone, account_status, status_reason, disabled_at, updated_at
                ) VALUES (?, ?, 'MANUAL', ?, 0.05, 'UTC-8', ?, ?, ?, ?)
                """,
                (clean_acc, sid, f"{sid} {clean_acc}", new_st, reason, disabled_val, now),
            )

        site_row = con.execute("SELECT site_status, is_active FROM sites WHERE site_id = ?", (sid,)).fetchone()
        site_op = is_site_operable(normalize_site_status(site_row["site_status"], is_active=site_row["is_active"])) if site_row else True
        con.execute(
            "UPDATE ad_insights_snapshots SET ad_is_operable_hint = ? WHERE ad_account_id = ? AND site_id = ?",
            (1 if (operable and site_op) else 0, clean_acc, sid),
        )

        if mark_legacy_unbound:
            con.execute(
                "UPDATE ad_insights_snapshots SET attribution_mode = 'LEGACY_UNBOUND', is_unregistered_wild = 0 WHERE ad_account_id = ? AND site_id = ?",
                (clean_acc, sid),
            )
            con.execute(
                """
                UPDATE creatives_vault
                SET attribution_mode = 'LEGACY_UNBOUND',
                    t3_settled_at = NULL
                WHERE global_cr_id IN (
                    SELECT DISTINCT global_cr_id FROM ad_insights_snapshots
                    WHERE ad_account_id = ? AND global_cr_id IS NOT NULL
                )
                  AND global_cr_id NOT IN (
                    SELECT DISTINCT global_cr_id FROM ad_insights_snapshots
                    WHERE global_cr_id IS NOT NULL AND COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
                )
                """,
                (clean_acc,),
            )
            con.commit()
            sync_legacy_unbound_creatives(con, site_id=sid)
        else:
            con.commit()

        exempt_cnt = 0
        if not operable:
            ex_res = exempt_dead_asset_commitments(
                con,
                ad_account_id=clean_acc,
                reason_cn="账户已封停/归档，自动豁免执行考核",
            )
            exempt_cnt = int(ex_res.get("exempted_commitments_count") or 0)

        return {
            "ok": True,
            "ad_account_id": clean_acc,
            "site_id": sid,
            "account_status": new_st,
            "account_status_cn": ACCOUNT_STATUS_LABELS_CN.get(new_st, new_st),
            "is_operable": operable,
            "status_reason": reason,
            "disabled_at": disabled_val,
            "marked_legacy_unbound": bool(mark_legacy_unbound),
            "exempted_commitments_count": exempt_cnt,
        }

    @app.post("/api/ad-accounts/batch-status")
    async def api_batch_update_ad_account_status(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        acc_ids = [str(x).strip() for x in (body.get("ad_account_ids") or []) if str(x).strip()]
        if not acc_ids:
            raise HTTPException(status_code=400, detail="请至少勾选一个广告账户")
        raw_status = str(body.get("account_status") or "LEGACY_READONLY").strip().upper()
        reason = str(body.get("status_reason") or "批量归档历史死户/停用户").strip()
        mark_leg = bool(body.get("mark_legacy_unbound", False))
        results = []
        total_exempt = 0
        for aid in acc_ids:
            r_one = _apply_single_account_status_change(
                con,
                user=user,
                acc_id=aid,
                raw_status=raw_status,
                status_reason=reason,
                mark_legacy_unbound=mark_leg,
            )
            total_exempt += int(r_one.get("exempted_commitments_count") or 0)
            results.append(r_one)
        app.state.auto_lifecycle.trigger_event()
        return {
            "ok": True,
            "updated_count": len(results),
            "account_status": normalize_account_status(raw_status, default="LEGACY_READONLY"),
            "marked_legacy_unbound": mark_leg,
            "exempted_commitments_count": total_exempt,
            "results": results,
        }

    @app.post("/api/ad-accounts/{ad_account_id}/status")
    @app.patch("/api/ad-accounts/{ad_account_id}/status")
    async def api_update_ad_account_status(ad_account_id: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        raw_status = str(body.get("account_status") or "BANNED").strip().upper()
        res = _apply_single_account_status_change(
            con,
            user=user,
            acc_id=ad_account_id,
            raw_status=raw_status,
            status_reason=str(body.get("status_reason") or ""),
            site_id_hint=body.get("site_id"),
            mark_legacy_unbound=bool(body.get("mark_legacy_unbound", False)),
        )
        app.state.auto_lifecycle.trigger_event()
        return res

    @app.post("/api/sites/{site_id}/status")
    async def api_update_site_status(site_id: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        sid = str(site_id or "").strip()
        row = con.execute("SELECT * FROM sites WHERE site_id = ?", (sid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"未找到站点 {sid}")
        new_st = normalize_site_status(body.get("site_status") or "RETIRED_LEGACY", is_active=1)
        note = str(body.get("status_note") or "").strip() or None
        now = utc_now_iso()
        operable = is_site_operable(new_st)
        retired_val = None if operable else now
        con.execute(
            """
            UPDATE sites
            SET site_status = ?,
                status_note = COALESCE(?, status_note),
                retired_at = CASE WHEN ? IS NULL THEN NULL ELSE COALESCE(retired_at, ?) END,
                updated_at = ?
            WHERE site_id = ?
            """,
            (new_st, note, retired_val, retired_val, now, sid),
        )
        con.execute(
            """
            UPDATE ad_insights_snapshots
            SET ad_is_operable_hint = CASE
                WHEN ? = 1 AND ad_account_id NOT IN (SELECT ad_account_id FROM ad_accounts_ledger WHERE account_status NOT IN ('ACTIVE', 'PAUSED_OPERABLE'))
                THEN 1 ELSE 0 END
            WHERE site_id = ?
            """,
            (1 if operable else 0, sid),
        )
        con.commit()
        exempt_cnt = 0
        if not operable:
            ex_res = exempt_dead_asset_commitments(con, site_id=sid, reason_cn="所属站点已归档为历史老站，自动豁免执行考核")
            exempt_cnt = int(ex_res.get("exempted_commitments_count") or 0)
        app.state.auto_lifecycle.trigger_event()
        return {
            "ok": True,
            "site_id": sid,
            "site_status": new_st,
            "site_status_cn": SITE_STATUS_LABELS_CN.get(new_st, new_st),
            "is_operable": operable,
            "exempted_commitments_count": exempt_cnt,
        }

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

    @app.patch("/api/admin/sites/{site_id}/budget-cap")
    async def api_admin_patch_site_budget_cap(site_id: str, request: Request, user=Depends(current_user)):
        """ADMIN-only dual-layer budget cap override (BUYER -> HTTP 403). Triggers immediate deterministic budget plan recalculation."""
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="请求体必须为 JSON 对象")

        reset_override = bool(body.get("reset_override"))
        raw_ov = None if reset_override else body.get("admin_override_budget_cap_usd")
        raw_def = body.get("default_daily_budget_cap_usd")

        def _cap_work(wcon):
            reg = DynamicRegistry(wcon)
            updated_site = reg.set_site_budget_cap_override(
                site_id,
                admin_override_budget_cap_usd=(float(raw_ov) if (raw_ov is not None and str(raw_ov).strip() != "") else None),
                default_daily_budget_cap_usd=(float(raw_def) if (raw_def is not None and str(raw_def).strip() != "") else None),
                updated_by=str(user.get("display_name") or user.get("username") or user.get("user_id") or "ADMIN"),
            )
            # Invalidate today's cached AI battle plan so recomputed budget immediately respects new effective cap
            wcon.execute("DELETE FROM site_ai_battle_plans WHERE site_id = ?", (site_id,))
            wcon.commit()
            bps = build_site_1600_battle_blueprints(reg, [site_id], viewer_role="ADMIN")
            updated_site.pop("store_api_hmac_secret", None)
            return {
                "ok": True,
                "site": updated_site,
                "battle_blueprint": bps[0] if bps else None,
            }

        try:
            return await _run_db_worker(_cap_work)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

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
            "current_brand_name": str(body.get("current_brand_name") or "VialCove").strip() or "VialCove",
            "enforce_exclusive_brand": 0,
            "active_clean_domain": str(body.get("active_clean_domain") or f"{sid}.example.com").strip(),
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
            "site_status": "ACTIVE",
            "status_note": None,
            "retired_at": None,
            "is_active": 1,
        }
        if "current_brand_name" in body and body["current_brand_name"] is not None:
            body["current_brand_name"] = str(body["current_brand_name"]).strip() or base.get("current_brand_name") or "VialCove"
        if "active_clean_domain" in body and body["active_clean_domain"] is not None:
            raw_dom = str(body["active_clean_domain"]).strip().lower()
            raw_dom = raw_dom.replace("https://", "").replace("http://", "").split("/", 1)[0]
            if raw_dom.startswith("www."):
                raw_dom = raw_dom[4:]
            body["active_clean_domain"] = raw_dom or base.get("active_clean_domain") or f"{sid}.example.com"
        if "enforce_exclusive_brand" in body and body["enforce_exclusive_brand"] is not None:
            body["enforce_exclusive_brand"] = 1 if body["enforce_exclusive_brand"] else 0
        if "allowed_devices" in body and isinstance(body["allowed_devices"], list):
            body["allowed_devices_json"] = json.dumps(body["allowed_devices"])
        if "allowed_publishers" in body and isinstance(body["allowed_publishers"], list):
            body["allowed_publishers_json"] = json.dumps(body["allowed_publishers"])
        if "active_promos" in body and isinstance(body["active_promos"], dict):
            body["active_promos_json"] = json.dumps(body["active_promos"], ensure_ascii=False)
        if "has_cloak_enabled" in body and body["has_cloak_enabled"] is not None:
            body["has_cloak_enabled"] = 1 if body["has_cloak_enabled"] else 0
        if "is_active" in body and body["is_active"] is not None:
            body["is_active"] = 1 if body["is_active"] else 0
        if "default_age_range" in body and body["default_age_range"] is not None:
            body["default_age_range"] = str(body["default_age_range"]).strip() or "30-65+"
        if "site_status" in body and body["site_status"] is not None:
            body["site_status"] = normalize_site_status(body["site_status"], is_active=body.get("is_active", base.get("is_active", 1)))
            if body["site_status"] == "RETIRED_LEGACY":
                body["retired_at"] = base.get("retired_at") or utc_now_iso()
            else:
                body["retired_at"] = None
        merged = {**base, **{k: v for k, v in body.items() if k in base and v is not None}, "site_id": sid, "updated_at": utc_now_iso()}
        if merged.get("site_status") in OPERABLE_SITE_STATUSES:
            merged["retired_at"] = None
        if merged.get("default_daily_budget_cap_usd") is None:
            merged["default_daily_budget_cap_usd"] = float(merged.get("daily_budget_cap_usd") or 250.0)
        elif "daily_budget_cap_usd" in body and "default_daily_budget_cap_usd" not in body and merged.get("admin_override_budget_cap_usd") is None:
            merged["default_daily_budget_cap_usd"] = float(merged["daily_budget_cap_usd"])

        con.execute(
            """
            INSERT INTO sites (
                site_id, site_display_name, current_brand_name, enforce_exclusive_brand, active_clean_domain, has_cloak_enabled,
                allowed_devices_json, allowed_publishers_json, default_age_range,
                store_api_base_url, store_api_hmac_secret, capi_primary_slot,
                daily_budget_cap_usd, default_daily_budget_cap_usd, secondary_geo_cap_usd, active_promos_json,
                site_status, status_note, retired_at, is_active, updated_at
            ) VALUES (
                :site_id, :site_display_name, :current_brand_name, :enforce_exclusive_brand, :active_clean_domain, :has_cloak_enabled,
                :allowed_devices_json, :allowed_publishers_json, :default_age_range,
                :store_api_base_url, :store_api_hmac_secret, :capi_primary_slot,
                :daily_budget_cap_usd, :default_daily_budget_cap_usd, :secondary_geo_cap_usd, :active_promos_json,
                :site_status, :status_note, :retired_at, :is_active, :updated_at
            )
            ON CONFLICT(site_id) DO UPDATE SET
                site_display_name = excluded.site_display_name,
                current_brand_name = excluded.current_brand_name,
                enforce_exclusive_brand = excluded.enforce_exclusive_brand,
                active_clean_domain = excluded.active_clean_domain,
                has_cloak_enabled = excluded.has_cloak_enabled,
                allowed_devices_json = excluded.allowed_devices_json,
                allowed_publishers_json = excluded.allowed_publishers_json,
                default_age_range = excluded.default_age_range,
                store_api_base_url = excluded.store_api_base_url,
                capi_primary_slot = excluded.capi_primary_slot,
                daily_budget_cap_usd = excluded.daily_budget_cap_usd,
                default_daily_budget_cap_usd = excluded.default_daily_budget_cap_usd,
                secondary_geo_cap_usd = excluded.secondary_geo_cap_usd,
                active_promos_json = excluded.active_promos_json,
                site_status = excluded.site_status,
                status_note = excluded.status_note,
                retired_at = excluded.retired_at,
                is_active = excluded.is_active,
                updated_at = excluded.updated_at
            """,
            merged,
        )
        con.commit()
        if merged.get("site_status") not in OPERABLE_SITE_STATUSES or not merged.get("is_active"):
            exempt_dead_asset_commitments(con, site_id=sid, reason_cn="所属站点已停用或归档为历史老站，自动豁免执行考核")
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
        for tbl in (
            "buyer_memory_vault",
            "buyer_periodic_reports",
            "periodic_report_generation_logs",
            "buyer_growth_evaluations",
            "creative_lab_analyses",
            "ai_content_feedback",
            "site_buyer_assignments",
        ):
            con.execute(f"DELETE FROM {tbl} WHERE user_id = ?", (uid,))
        con.execute("DELETE FROM creative_prescriptions_log WHERE target_user_id = ?", (uid,))
        con.execute("UPDATE whatsapp_voc_insights SET submitted_by_user_id = NULL WHERE submitted_by_user_id = ?", (uid,))
        con.execute("UPDATE adlib_monitoring_baselines SET created_by_user_id = NULL WHERE created_by_user_id = ?", (uid,))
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
        acc_st = normalize_account_status(body.get("account_status") or "ACTIVE")
        operable = is_account_operable(acc_st)
        now = utc_now_iso()
        reason = str(body.get("status_reason") or "").strip() or None
        disabled_val = None if operable else now
        con.execute(
            """
            INSERT INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, status_reason, disabled_at,
                total_topup_usd, unexported_burn_usd, refundable_bal_usd, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(ad_account_id) DO UPDATE SET
                site_id = excluded.site_id,
                vendor_code = excluded.vendor_code,
                owner_entity_name = excluded.owner_entity_name,
                topup_fee_rate = excluded.topup_fee_rate,
                account_timezone = excluded.account_timezone,
                account_status = excluded.account_status,
                status_reason = COALESCE(excluded.status_reason, ad_accounts_ledger.status_reason),
                disabled_at = CASE WHEN excluded.disabled_at IS NULL THEN NULL ELSE COALESCE(ad_accounts_ledger.disabled_at, excluded.disabled_at) END,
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
                acc_st,
                reason,
                disabled_val,
                float(body.get("total_topup_usd", 0.0)),
                float(body.get("unexported_burn_usd", 0.0)),
                float(body.get("refundable_bal_usd", 0.0)),
                now,
            ),
        )
        con.execute(
            "UPDATE ad_insights_snapshots SET ad_is_operable_hint = ? WHERE ad_account_id = ?",
            (1 if operable else 0, acc_id),
        )
        con.commit()
        if not operable:
            exempt_dead_asset_commitments(con, ad_account_id=acc_id, reason_cn=reason or "账户已封停/归档，自动豁免执行考核")
        return {"ok": True, "ad_account_id": acc_id, "account_status": acc_st, "is_operable": operable}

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

    # ---- Outbound Spend Webhook Bridge (VialCove V3.4.0) ----
    @app.get("/api/admin/spend-webhook/status")
    def api_admin_spend_webhook_status(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN")
        cfg = get_spend_webhook_public_config(app.state.settings)
        preview_recs = build_spend_webhook_records(
            con,
            skip_zero_spend=bool(cfg.get("skip_zero_spend", True)),
            site_code_map=cfg.get("site_code_map"),
            include_intraday_fallback=True,
        )
        return {
            "ok": True,
            "config": cfg,
            "recent_logs": list_spend_webhook_logs(con, limit=25),
            "ready_records_count": len(preview_recs),
            "ready_total_spend_usd": round(sum(float(r.get("spend") or 0.0) for r in preview_recs), 2),
        }

    @app.post("/api/admin/spend-webhook/config")
    async def api_admin_spend_webhook_save_config(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "TECH")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="无效配置请求")
        return {"ok": True, "config": save_spend_webhook_config(app.state.settings, body)}

    @app.post("/api/admin/spend-webhook/ping")
    async def api_admin_spend_webhook_ping(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "TECH")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if not isinstance(body, dict):
            body = {}
        return await run_in_threadpool(
            ping_spend_webhook,
            app.state.settings,
            override_ping_url=(body.get("ping_url") or None),
            override_token=(body.get("token") or None),
        )

    @app.post("/api/admin/spend-webhook/push")
    async def api_admin_spend_webhook_push(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if not isinstance(body, dict):
            body = {}
        dry_run = bool(body.get("dry_run", False))
        allow_zero = bool(body.get("allow_zero_overwrite", False))
        sid = str(body.get("site_id") or "").strip().lower() or None
        d_from = str(body.get("date_from") or "").strip() or None
        d_to = str(body.get("date_to") or "").strip() or None
        return await _run_db_worker(
            lambda wcon: push_spend_backfill(
                app.state.settings,
                wcon,
                site_id=sid,
                date_from=d_from,
                date_to=d_to,
                dry_run=dry_run,
                allow_zero_overwrite=allow_zero,
            )
        )

    @app.post("/api/admin/spend-webhook/retry/{log_id}")
    async def api_admin_spend_webhook_retry(log_id: str, request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        dry_run = bool(body.get("dry_run", False)) if isinstance(body, dict) else False
        try:
            return await _run_db_worker(
                lambda wcon: retry_spend_webhook_log(
                    app.state.settings,
                    wcon,
                    log_id,
                    dry_run=dry_run,
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    # ---- TECH Exclusive Console: Scrapers, AI Keys, External Bridges & Sanitized Site Health (`TECH` ONLY; `ADMIN` & `BUYER` -> 403) ----
    @app.get("/api/tech/overview")
    def api_tech_overview(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "TECH")
        data = get_tech_console_overview(app.state.settings, con)
        data["external_bridges"] = {
            "account_hub": get_account_hub_public_config(app.state.settings),
            "scrm": get_scrm_public_config(app.state.settings),
        }
        data["unpaid_three_bucket_radar"] = build_unpaid_three_bucket_radar(con, include_financials=False)
        return data

    @app.get("/api/tech/integrations-config")
    def api_tech_get_integrations_config(user=Depends(current_user)):
        enforce_roles(user, "TECH")
        return {
            "ok": True,
            "account_hub": get_account_hub_public_config(app.state.settings),
            "scrm": get_scrm_public_config(app.state.settings),
        }

    @app.post("/api/tech/integrations-config")
    async def api_tech_save_integrations_config(request: Request, user=Depends(current_user)):
        enforce_roles(user, "TECH")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="无效配置请求")
        ah_out = get_account_hub_public_config(app.state.settings)
        scrm_out = get_scrm_public_config(app.state.settings)
        if isinstance(body.get("account_hub"), dict):
            ah_out = save_account_hub_config(app.state.settings, body["account_hub"])
        if isinstance(body.get("scrm"), dict):
            scrm_out = save_scrm_config(app.state.settings, body["scrm"])
        return {"ok": True, "account_hub": ah_out, "scrm": scrm_out}

    @app.get("/api/tech/topology-health")
    @app.get("/api/admin/topology-audit")
    def api_tech_topology_health(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "TECH", "ADMIN")
        return audit_data_topology_health(con)

    @app.post("/api/tech/sites")
    async def api_tech_upsert_site(request: Request, user=Depends(current_user), con=Depends(get_db)):
        """TECH-owned site registry, customer brand (Blue-V), Meta clean domain, cloak placement & primary buyer assignment.
        Strictly zero financial/budget fields accepted or returned (budgets remain ADMIN-only).
        """
        enforce_roles(user, "TECH", "ADMIN")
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
            "current_brand_name": str(body.get("current_brand_name") or "VialCove").strip() or "VialCove",
            "enforce_exclusive_brand": 0,
            "active_clean_domain": str(body.get("active_clean_domain") or f"{sid}.example.com").strip(),
            "has_cloak_enabled": 1,
            "allowed_devices_json": '["mobile"]',
            "allowed_publishers_json": '["facebook","instagram"]',
            "default_age_range": "30-65+",
            "store_api_base_url": f"local://mock-store/{sid}",
            "store_api_hmac_secret": f"hmac_{sid}_secret",
            "capi_primary_slot": f"{sid}_slot_01",
            "daily_budget_cap_usd": 250.0,
            "default_daily_budget_cap_usd": 250.0,
            "secondary_geo_cap_usd": 40.0,
            "active_promos_json": '{"max_equiv_discount_pct":15.0,"allow_free_samples":false}',
            "site_status": "ACTIVE",
            "status_note": None,
            "retired_at": None,
            "is_active": 1,
        }

        allowed_tech_keys = {
            "site_display_name",
            "current_brand_name",
            "enforce_exclusive_brand",
            "active_clean_domain",
            "has_cloak_enabled",
            "allowed_devices_json",
            "allowed_publishers_json",
            "default_age_range",
            "site_status",
            "status_note",
            "retired_at",
            "is_active",
        }
        patch: dict[str, Any] = {}
        if body.get("site_display_name") is not None:
            patch["site_display_name"] = str(body["site_display_name"]).strip() or base["site_display_name"]
        if body.get("current_brand_name") is not None:
            patch["current_brand_name"] = str(body["current_brand_name"]).strip() or base.get("current_brand_name") or "VialCove"
        if body.get("active_clean_domain") is not None:
            raw_dom = str(body["active_clean_domain"]).strip().lower()
            raw_dom = raw_dom.replace("https://", "").replace("http://", "").split("/", 1)[0]
            if raw_dom.startswith("www."):
                raw_dom = raw_dom[4:]
            patch["active_clean_domain"] = raw_dom or base.get("active_clean_domain") or f"{sid}.example.com"
        if "enforce_exclusive_brand" in body and body["enforce_exclusive_brand"] is not None:
            patch["enforce_exclusive_brand"] = 1 if body["enforce_exclusive_brand"] else 0
        if "has_cloak_enabled" in body and body["has_cloak_enabled"] is not None:
            patch["has_cloak_enabled"] = 1 if body["has_cloak_enabled"] else 0
        if "is_active" in body and body["is_active"] is not None:
            patch["is_active"] = 1 if body["is_active"] else 0
        if "default_age_range" in body and body["default_age_range"] is not None:
            patch["default_age_range"] = str(body["default_age_range"]).strip() or "30-65+"
        if "allowed_devices" in body and isinstance(body["allowed_devices"], list):
            patch["allowed_devices_json"] = json.dumps(body["allowed_devices"])
        if "allowed_publishers" in body and isinstance(body["allowed_publishers"], list):
            patch["allowed_publishers_json"] = json.dumps(body["allowed_publishers"])
        if "site_status" in body and body["site_status"] is not None:
            norm_st = normalize_site_status(body["site_status"], is_active=patch.get("is_active", base.get("is_active", 1)))
            patch["site_status"] = norm_st
            patch["retired_at"] = (base.get("retired_at") or utc_now_iso()) if norm_st == "RETIRED_LEGACY" else None

        merged = {**base, **{k: v for k, v in patch.items() if k in allowed_tech_keys}, "site_id": sid, "updated_at": utc_now_iso()}
        if merged.get("site_status") in OPERABLE_SITE_STATUSES:
            merged["retired_at"] = None
        if merged.get("default_daily_budget_cap_usd") is None:
            merged["default_daily_budget_cap_usd"] = float(merged.get("daily_budget_cap_usd") or 250.0)

        con.execute(
            """
            INSERT INTO sites (
                site_id, site_display_name, current_brand_name, enforce_exclusive_brand, active_clean_domain, has_cloak_enabled,
                allowed_devices_json, allowed_publishers_json, default_age_range,
                store_api_base_url, store_api_hmac_secret, capi_primary_slot,
                daily_budget_cap_usd, default_daily_budget_cap_usd, secondary_geo_cap_usd, active_promos_json,
                site_status, status_note, retired_at, is_active, updated_at
            ) VALUES (
                :site_id, :site_display_name, :current_brand_name, :enforce_exclusive_brand, :active_clean_domain, :has_cloak_enabled,
                :allowed_devices_json, :allowed_publishers_json, :default_age_range,
                :store_api_base_url, :store_api_hmac_secret, :capi_primary_slot,
                :daily_budget_cap_usd, :default_daily_budget_cap_usd, :secondary_geo_cap_usd, :active_promos_json,
                :site_status, :status_note, :retired_at, :is_active, :updated_at
            )
            ON CONFLICT(site_id) DO UPDATE SET
                site_display_name = excluded.site_display_name,
                current_brand_name = excluded.current_brand_name,
                enforce_exclusive_brand = excluded.enforce_exclusive_brand,
                active_clean_domain = excluded.active_clean_domain,
                has_cloak_enabled = excluded.has_cloak_enabled,
                allowed_devices_json = excluded.allowed_devices_json,
                allowed_publishers_json = excluded.allowed_publishers_json,
                default_age_range = excluded.default_age_range,
                site_status = excluded.site_status,
                status_note = excluded.status_note,
                retired_at = excluded.retired_at,
                is_active = excluded.is_active,
                updated_at = excluded.updated_at
            """,
            merged,
        )
        con.commit()
        if merged.get("site_status") not in OPERABLE_SITE_STATUSES or not merged.get("is_active"):
            exempt_dead_asset_commitments(con, site_id=sid, reason_cn="所属站点已停用或归档为历史老站，自动豁免执行考核")
        if "primary_user_id" in body:
            p_uid = str(body.get("primary_user_id") or "").strip()
            if p_uid:
                DynamicRegistry(con).assign_or_handover_site(sid, p_uid, "PRIMARY_BUYER", assigned_by=user["user_id"])
            else:
                con.execute(
                    """
                    UPDATE site_buyer_assignments
                    SET effective_to_gmt = ?
                    WHERE site_id = ? AND assignment_role = 'PRIMARY_BUYER' AND effective_to_gmt IS NULL
                    """,
                    (utc_now_iso(), sid),
                )
                con.commit()
        return {"ok": True, "site_id": sid}

    @app.post("/api/tech/sites/{site_id}/bridge-config")
    async def api_tech_site_bridge_config(site_id: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "TECH", "ADMIN")
        sid = str(site_id or "").strip()
        row = con.execute(
            "SELECT site_id, active_clean_domain, store_api_base_url, bridge_site_key, capi_primary_slot, has_cloak_enabled FROM sites WHERE site_id = ?",
            (sid,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"未找到站点 {sid}")
        body = await request.json()
        new_url = str(body.get("store_api_base_url") if body.get("store_api_base_url") is not None else row["store_api_base_url"]).strip()
        new_dom = str(body.get("active_clean_domain") if body.get("active_clean_domain") is not None else row["active_clean_domain"]).strip()
        raw_site_key = body.get("bridge_site_key") if body.get("bridge_site_key") is not None else body.get("site")
        if raw_site_key is not None:
            new_site_key = str(raw_site_key).strip()[:128] or None
        else:
            new_site_key = str(row["bridge_site_key"] or "").strip() or None
            if not new_site_key and "/peptide/v1/adbrain" in new_url.lower():
                new_site_key = extract_clean_domain_key(new_url) or extract_clean_domain_key(new_dom) or None
        new_secret = str(body.get("store_api_hmac_secret") or body.get("secret") or "").strip()
        new_capi = str(body.get("capi_primary_slot") if body.get("capi_primary_slot") is not None else (row["capi_primary_slot"] or "")).strip()
        new_cloak = int(bool(body.get("has_cloak_enabled"))) if "has_cloak_enabled" in body else int(row["has_cloak_enabled"] or 0)
        now = utc_now_iso()
        if new_secret:
            con.execute(
                """
                UPDATE sites
                SET active_clean_domain = ?,
                    store_api_base_url = ?,
                    bridge_site_key = ?,
                    store_api_hmac_secret = ?,
                    capi_primary_slot = ?,
                    has_cloak_enabled = ?,
                    updated_at = ?
                WHERE site_id = ?
                """,
                (new_dom, new_url, new_site_key, new_secret, new_capi, new_cloak, now, sid),
            )
        else:
            con.execute(
                """
                UPDATE sites
                SET active_clean_domain = ?,
                    store_api_base_url = ?,
                    bridge_site_key = ?,
                    capi_primary_slot = ?,
                    has_cloak_enabled = ?,
                    updated_at = ?
                WHERE site_id = ?
                """,
                (new_dom, new_url, new_site_key, new_capi, new_cloak, now, sid),
            )
        con.commit()
        return {
            "ok": True,
            "site_id": sid,
            "domain": new_dom,
            "bridge_site_key": new_site_key or "",
            "store_api_base_url": new_url,
            "secret_updated": bool(new_secret),
            "capi_slot": new_capi,
            "cloak_status": "ok" if new_cloak else "warn",
        }

    @app.post("/api/tech/bridge/import-stores-json")
    async def api_tech_import_stores_json(request: Request, user=Depends(current_user), con=Depends(get_db)):
        """One-click importer for VialCove HQ `复制整份配置` JSON (`{"stores": [{"store", "site", "base_url", "secret"}]}`)."""
        enforce_roles(user, "TECH", "ADMIN")
        body = await request.json()
        parsed_obj: Any = body
        if isinstance(body, dict) and isinstance(body.get("raw_json"), str):
            raw_txt = body["raw_json"].strip()
            if not raw_txt:
                raise HTTPException(status_code=400, detail="粘贴的 JSON 内容为空")
            try:
                parsed_obj = json.loads(raw_txt)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=f"JSON 解析失败：{exc}")

        auto_create = bool(body.get("auto_create_missing", True)) if isinstance(body, dict) else True
        auto_test = bool(body.get("auto_test", False)) if isinstance(body, dict) else False

        if isinstance(parsed_obj, dict) and isinstance(parsed_obj.get("stores"), list):
            store_entries = parsed_obj["stores"]
        elif isinstance(parsed_obj, list):
            store_entries = parsed_obj
        elif isinstance(parsed_obj, dict) and (parsed_obj.get("base_url") or parsed_obj.get("site")):
            store_entries = [parsed_obj]
        else:
            raise HTTPException(status_code=400, detail="未识别的配置格式：请粘贴包含 stores 数组的整份配置 JSON")

        existing_rows = [
            dict(r)
            for r in con.execute(
                """
                SELECT s.site_id, s.site_display_name, s.current_brand_name, s.active_clean_domain,
                       s.bridge_site_key, s.store_api_base_url,
                       u.display_name AS buyer_display_name, u.username AS buyer_username, u.buyer_code AS buyer_code
                FROM sites s
                LEFT JOIN site_buyer_assignments a
                  ON a.site_id = s.site_id AND a.effective_to_gmt IS NULL AND a.assignment_role = 'PRIMARY_BUYER'
                LEFT JOIN users_and_buyers u
                  ON u.user_id = a.user_id
                ORDER BY s.site_id
                """
            ).fetchall()
        ]
        max_num = 0
        for r in existing_rows:
            s_code = str(r["site_id"] or "")
            if s_code.lower().startswith("s") and s_code[1:].isdigit():
                max_num = max(max_num, int(s_code[1:]))

        now = utc_now_iso()
        imported_items: list[dict[str, Any]] = []
        client = StoreLinkAPIClient(app.state.settings, con)

        for entry in store_entries:
            if not isinstance(entry, dict):
                continue
            store_label = str(entry.get("store") or "").strip()
            site_key = str(entry.get("site") or "").strip()[:128]
            base_url = str(entry.get("base_url") or entry.get("store_api_base_url") or "").strip()
            secret = str(entry.get("secret") or entry.get("store_api_hmac_secret") or "").strip()
            explicit_sid = str(entry.get("site_id") or "").strip()
            clean_dom = extract_clean_domain_key(site_key) or extract_clean_domain_key(base_url)
            if not site_key and clean_dom:
                site_key = clean_dom
            if not base_url or not site_key:
                continue

            matched: dict[str, Any] | None = None
            if explicit_sid:
                matched = next((r for r in existing_rows if r["site_id"] == explicit_sid), None)
            if not matched and site_key:
                matched = next(
                    (r for r in existing_rows if str(r.get("bridge_site_key") or "").strip().lower() == site_key.lower()),
                    None,
                )
            if not matched and clean_dom:
                matched = next(
                    (r for r in existing_rows if extract_clean_domain_key(r.get("active_clean_domain")) == clean_dom),
                    None,
                )
            if not matched and store_label:
                sl_low = store_label.lower()
                sl_aliases = {sl_low}
                if sl_low in ("李军", "军"):
                    sl_aliases.update({"李军", "军", "lj", "jun"})
                matched = next(
                    (
                        r
                        for r in existing_rows
                        if (
                            not str(r.get("bridge_site_key") or "").strip()
                            or str(r.get("store_api_base_url") or "").lower().startswith("local://")
                        )
                        and (
                            str(r.get("site_display_name") or "").strip().lower() in sl_aliases
                            or str(r.get("current_brand_name") or "").strip().lower() in sl_aliases
                            or str(r.get("buyer_display_name") or "").strip().lower() in sl_aliases
                            or str(r.get("buyer_username") or "").strip().lower() in sl_aliases
                            or str(r.get("buyer_code") or "").strip().lower() in sl_aliases
                            or any(str(r.get("site_display_name") or "").strip().lower().startswith(a + "站") for a in sl_aliases)
                        )
                    ),
                    None,
                )

            action_kind = "updated"
            if matched:
                sid = str(matched["site_id"])
                upd_dom = clean_dom or str(matched["active_clean_domain"])
                if secret:
                    con.execute(
                        """
                        UPDATE sites
                        SET active_clean_domain = ?,
                            bridge_site_key = ?,
                            store_api_base_url = ?,
                            store_api_hmac_secret = ?,
                            updated_at = ?
                        WHERE site_id = ?
                        """,
                        (upd_dom, site_key, base_url, secret, now, sid),
                    )
                else:
                    con.execute(
                        """
                        UPDATE sites
                        SET active_clean_domain = ?,
                            bridge_site_key = ?,
                            store_api_base_url = ?,
                            updated_at = ?
                        WHERE site_id = ?
                        """,
                        (upd_dom, site_key, base_url, now, sid),
                    )
                matched["active_clean_domain"] = upd_dom
                matched["bridge_site_key"] = site_key
                matched["store_api_base_url"] = base_url
            elif auto_create:
                max_num += 1
                sid = f"s{max_num:04d}"
                disp_name = f"{store_label}站 · VialCove ({clean_dom})" if (store_label and clean_dom) else (store_label or clean_dom or sid)
                brand_name = str(entry.get("brand") or "VialCove").strip() or "VialCove"
                con.execute(
                    """
                    INSERT INTO sites (
                        site_id, site_display_name, current_brand_name, active_clean_domain,
                        has_cloak_enabled, store_api_base_url, store_api_hmac_secret, bridge_site_key,
                        site_status, is_active, updated_at
                    ) VALUES (?, ?, ?, ?, 1, ?, ?, ?, 'ACTIVE', 1, ?)
                    """,
                    (sid, disp_name, brand_name, clean_dom or site_key, base_url, secret or f"unset_{sid}", site_key, now),
                )
                if store_label:
                    buyer_hit = con.execute(
                        """
                        SELECT user_id FROM users_and_buyers
                        WHERE is_active = 1 AND role = 'BUYER'
                          AND (LOWER(TRIM(display_name)) = LOWER(?) OR LOWER(TRIM(username)) = LOWER(?) OR LOWER(TRIM(buyer_code)) = LOWER(?))
                        LIMIT 1
                        """,
                        (store_label, store_label, store_label),
                    ).fetchone()
                    if buyer_hit:
                        con.execute(
                            """
                            INSERT OR IGNORE INTO site_buyer_assignments (
                                site_id, user_id, assignment_role, effective_from_gmt, assigned_by
                            ) VALUES (?, ?, 'PRIMARY_BUYER', ?, ?)
                            """,
                            (sid, buyer_hit["user_id"], now, user["user_id"]),
                        )
                new_rec = {
                    "site_id": sid,
                    "site_display_name": disp_name,
                    "current_brand_name": brand_name,
                    "active_clean_domain": clean_dom or site_key,
                    "bridge_site_key": site_key,
                }
                existing_rows.append(new_rec)
                action_kind = "created"
            else:
                imported_items.append(
                    {
                        "store": store_label,
                        "site": site_key,
                        "action": "skipped_unmatched",
                    }
                )
                continue

            con.commit()
            item_res: dict[str, Any] = {
                "site_id": sid,
                "store": store_label or sid,
                "site": site_key,
                "store_api_base_url": base_url,
                "secret_updated": bool(secret),
                "action": action_kind,
            }
            if auto_test:
                t_res = client.test_bridge_connection(sid)
                item_res["test_ok"] = bool(t_res.get("ok"))
                item_res["test_note_cn"] = t_res.get("message_cn") or t_res.get("error_cn") or ""
            imported_items.append(item_res)

        if not imported_items:
            raise HTTPException(status_code=400, detail="未找到任何有效的店铺配置项（需包含 site 与 base_url）")

        return {
            "ok": True,
            "imported_count": len(imported_items),
            "items": imported_items,
        }

    @app.post("/api/tech/sites/{site_id}/bridge-test")
    def api_tech_site_bridge_test(site_id: str, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "TECH", "ADMIN")
        try:
            return StoreLinkAPIClient(app.state.settings, con).test_bridge_connection(site_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/tech/sites/{site_id}/bridge-sync")
    async def api_tech_site_bridge_sync(site_id: str, request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "TECH", "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if not isinstance(body, dict):
            body = {}
        try:
            res = StoreLinkAPIClient(app.state.settings, con).pull_adbrain_bridge(
                site_id,
                days=int(body.get("days") or 7),
                date_from=body.get("from") or body.get("date_from"),
                date_to=body.get("to") or body.get("date_to"),
                mode=str(body.get("mode") or "last"),
            )
            alerts = res.get("bridge_alerts") or {}
            # Strict TECH RBAC: zero financial tokens (`$`, `spend`, `sales`, `revenue`, `profit`, `cogs`, `roas`, `roi`)!
            return {
                "ok": True,
                "site_id": site_id,
                "bridge_mode": res.get("bridge_mode"),
                "latency_ms": res.get("latency_ms"),
                "catalog_creatives_synced": int(res.get("catalog_creatives_synced") or 0),
                "truth_creatives_synced": int(res.get("truth_creatives_synced") or 0),
                "reclaimed_ads_synced": int(res.get("reclaimed_ads_synced") or 0),
                "unreg_ads_count": int(alerts.get("actionable_unreg_ads_count", alerts.get("unreg_ads_count")) or 0),
                "missing_param_ads_count": int(alerts.get("actionable_missing_param_ads_count", alerts.get("missing_param_ads_count")) or 0),
                "noise_unreg_count": int(alerts.get("noise_unreg_count") or 0),
                "untagged_share_pct": float(alerts.get("untagged_share_pct") or 0.0),
                "untagged_alert": bool(alerts.get("untagged_alert")),
                "partial": bool(res.get("partial")),
                "orders_truncated": bool(res.get("orders_truncated")),
            }
        except StoreBridgeError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/tech/scrapers/config")
    async def api_tech_scrapers_config(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "TECH")
        body = await request.json()
        out_sc = save_scrapers_config(app.state.settings, body, con=con)
        invalidate_media_proxy_cache()
        return {"ok": True, "scrapers": out_sc}

    @app.post("/api/tech/scrapers/test-proxy")
    async def api_tech_scrapers_test_proxy(request: Request, user=Depends(current_user)):
        enforce_roles(user, "TECH")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        ov = body.get("media_proxy_url") if isinstance(body, dict) and "media_proxy_url" in body else None
        return await run_in_threadpool(lambda: test_media_proxy_fbcdn(app.state.settings, override_proxy_url=ov))

    @app.post("/api/tech/scrapers/test")
    async def api_tech_scrapers_test(request: Request, user=Depends(current_user)):
        enforce_roles(user, "TECH")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        return await run_in_threadpool(
            lambda: test_scraper_provider(
                app.state.settings,
                provider=body.get("provider"),
                keyword=str(body.get("keyword") or "Lyophilized Peptides"),
                country=str(body.get("country") or "US"),
                override_config=body.get("override_config"),
            )
        )

    @app.post("/api/tech/scrapers/run")
    async def api_tech_scrapers_run(request: Request, user=Depends(current_user)):
        enforce_roles(user, "TECH")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if body.get("async_bg"):
            started = app.state.intel_daemon.trigger_async(trigger_source="tech_ui")
            return {"ok": True, "async_started": started, "note": "采集与去重AI打标流水线已在后台启动" if started else "当前已有采集任务正在执行"}
        return await run_in_threadpool(
            lambda: run_collection_pipeline(
                app.state.settings,
                trigger_source="tech_manual",
                max_keywords_limit=int(body["max_keywords"]) if body.get("max_keywords") else None,
            )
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
        status = await run_in_threadpool(LLMRouter(app.state.settings).save_config, body)
        return {"ok": True, "ai_status": status}

    @app.post("/api/ai/test")
    @app.post("/api/tech/llm-test")
    @app.post("/api/admin/llm-test")
    async def api_tech_llm_test(request: Request, user=Depends(current_user)):
        enforce_roles(user, "TECH")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        return await run_in_threadpool(LLMRouter(app.state.settings).test_connection, body)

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

    @app.post("/api/intel/synthesize")
    async def api_intel_synthesize(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        min_d = int(body.get("min_days", 3))
        save_mem = bool(body.get("save_to_memory", True))

        def _syn_work(wcon):
            return synthesize_intel_trends(
                app.state.settings,
                wcon,
                min_days=min_d,
                save_to_global_memory=save_mem,
            )

        if body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="INTEL_SYNTHESIZE",
                title_cn="外部爆款趋势 AI 总结",
                fn=_syn_work,
                dedup_key=f"intel_syn:{min_d}:{int(save_mem)}",
            )
        return await _run_db_worker(_syn_work)

    @app.get("/intel-media/{subpath:path}")
    def api_intel_media(subpath: str, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "TECH")
        base_dir = app.state.settings.intel_media_dir.resolve()
        target = (base_dir / subpath).resolve()
        if not target.is_relative_to(base_dir) or not _is_within_allowed_roots(target) or not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="未找到同行原图文件")
        return FileResponse(str(target), headers=_safe_media_headers)

    # ---- Team-Wide External Meta Ad Library Monitoring & 8-Dimension Penetration (`ADMIN` + `BUYER`; `TECH` -> 403) ----
    @app.get("/api/adlib/companies")
    async def api_adlib_companies(q: str = "", user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return await run_in_threadpool(
                lambda: search_companies(app.state.settings, q, viewer_role=user["role"])
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    def _resolve_adlib_site_scope(user: dict[str, Any], requested_site_id: str | None = None) -> str:
        """Strictly isolate per-site AdLib favorites, learning, hot keywords & baselines.
        - BUYER: locked to own allowed_site_ids (403 on any other site or `__ADMIN__`).
        - ADMIN: defaults to `__ADMIN__` (independent admin space) and may switch to any site_id (1.A).
        """
        req = str(requested_site_id or "").strip()
        role = str(user.get("role") or "").upper()
        if role == "ADMIN":
            if not req or req.upper() in ("ADMIN", "__ADMIN__", "ALL"):
                return "__ADMIN__"
            return req
        allowed = [str(s) for s in (user.get("allowed_site_ids") or []) if str(s).strip()]
        personal_fallback = f"__USER__:{user.get('user_id') or 'anon'}"
        if req:
            if req.upper() in ("ADMIN", "__ADMIN__", "ALL"):
                raise HTTPException(status_code=403, detail=f"越权拦截：仅允许操作本人负责站点的外部素材库（拒绝访问 {req}）")
            if allowed:
                if req not in allowed:
                    raise HTTPException(status_code=403, detail=f"越权拦截：仅允许操作本人负责站点的外部素材库（拒绝访问 {req}）")
                return req
            if req != personal_fallback:
                raise HTTPException(status_code=403, detail=f"越权拦截：仅允许操作本人专属外部素材库（拒绝访问 {req}）")
            return req
        if not allowed:
            return personal_fallback
        return allowed[0]

    @app.post("/api/adlib/search")
    async def api_adlib_search(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        eff_scope = _resolve_adlib_site_scope(user, body.get("site_id"))

        def _search_work(wcon):
            return search_ad_library(
                app.state.settings,
                wcon,
                mode=str(body.get("mode") or "keyword"),
                query=str(body.get("query") or body.get("q") or ""),
                company_page_id=str(body.get("companyPageId") or body.get("company_page_id") or ""),
                company_name=str(body.get("companyName") or body.get("company_name") or ""),
                country=str(body.get("country") or "US"),
                status=str(body.get("status") or "ACTIVE"),
                media_type=str(body.get("media_type") or "ALL"),
                sort_by=str(body.get("sortBy") or body.get("sort_by") or "total_impressions"),
                exact_phrase=bool(body.get("exact")),
                feed_in=body.get("feed") if isinstance(body.get("feed"), dict) else None,
                compare_baseline=bool(body.get("compare_baseline", True)),
                viewer_role=user["role"],
                site_id=eff_scope,
            )

        if body.get("async_job"):
            return _submit_db_ai_job(
                user,
                job_type="ADLIB_LIVE_SEARCH",
                title_cn="外部素材库实时检索",
                fn=_search_work,
            )
        try:
            return await _run_db_worker(_search_work)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/hot-keywords")
    def api_adlib_hot_keywords(site_id: str = "", user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        eff_scope = _resolve_adlib_site_scope(user, site_id)
        return {"ok": True, "site_id": eff_scope, "keywords": list_adlib_hot_keywords(con, site_id=eff_scope)}

    @app.post("/api/adlib/hot-keywords/remove")
    async def api_adlib_hot_keywords_remove(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        eff_scope = _resolve_adlib_site_scope(user, body.get("site_id"))
        try:
            kws = await _run_db_worker(lambda wcon: remove_adlib_hot_keyword(wcon, str(body.get("term") or ""), site_id=eff_scope))
            return {"ok": True, "site_id": eff_scope, "keywords": kws}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/baselines")
    def api_adlib_list_baselines(site_id: str = "", user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        eff_scope = _resolve_adlib_site_scope(user, site_id)
        return {"ok": True, "site_id": eff_scope, "baselines": list_monitoring_baselines(con, limit=25, site_id=eff_scope)}

    @app.post("/api/adlib/baselines")
    async def api_adlib_save_baseline(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        eff_scope = _resolve_adlib_site_scope(user, body.get("site_id"))
        try:
            return await _run_db_worker(
                lambda wcon: save_monitoring_baseline(
                    wcon,
                    mode=str(body.get("mode") or "keyword"),
                    query=str(body.get("query") or ""),
                    company_page_id=str(body.get("companyPageId") or body.get("company_page_id") or ""),
                    company_name=str(body.get("companyName") or body.get("company_name") or ""),
                    country=str(body.get("country") or "US"),
                    status=str(body.get("status") or "ACTIVE"),
                    media_type=str(body.get("media_type") or "ALL"),
                    ads=body.get("ads") or [],
                    user_id=user["user_id"],
                    site_id=eff_scope,
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/adlib/baselines/compare")
    async def api_adlib_compare_baseline(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        eff_scope = _resolve_adlib_site_scope(user, body.get("site_id"))
        mode = str(body.get("mode") or "keyword")
        query = str(body.get("query") or "")
        pid = str(body.get("companyPageId") or body.get("company_page_id") or "")
        cname = str(body.get("companyName") or body.get("company_name") or "")
        cc = str(body.get("country") or "US")
        st_f = str(body.get("status") or "ACTIVE")
        m_type = str(body.get("media_type") or "ALL")
        s_key = _make_monitoring_scope_key(mode=mode, query=query, company_page_id=pid, country=cc, status=st_f)
        return await _run_db_worker(
            lambda wcon: {
                "ok": True,
                "site_id": eff_scope,
                "report": compare_collection_against_latest_baseline(
                    wcon,
                    scope_key=s_key,
                    mode=mode,
                    query=query,
                    company_page_id=pid,
                    company_name=cname,
                    country=cc,
                    status=st_f,
                    media_type=m_type,
                    current_ads=body.get("ads") or [],
                    baseline_id=body.get("baseline_id"),
                    site_id=eff_scope,
                ),
            }
        )

    @app.get("/api/adlib/detail")
    async def api_adlib_detail(id: str = "", refresh: int = 0, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return await _run_db_worker(
                lambda wcon: get_ad_detail_and_audience(
                    app.state.settings,
                    wcon,
                    id,
                    force_refresh=bool(refresh),
                    viewer_role=user["role"],
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/ukref")
    async def api_adlib_ukref(pageId: str = "", refresh: int = 0, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return await _run_db_worker(
                lambda wcon: get_uk_audience_reference(
                    app.state.settings,
                    wcon,
                    pageId,
                    force_refresh=bool(refresh),
                    viewer_role=user["role"],
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/page")
    async def api_adlib_page(url: str = "", pageId: str = "", refresh: int = 0, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return await _run_db_worker(
                lambda wcon: get_fb_page_profile(
                    app.state.settings,
                    wcon,
                    url or pageId,
                    force_refresh=bool(refresh),
                    viewer_role=user["role"],
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/company")
    async def api_adlib_company(
        pageId: str = "",
        country: str = "US",
        cursor: str = "",
        refresh: int = 0,
        user=Depends(current_user),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return await _run_db_worker(
                lambda wcon: get_company_ads_matrix(
                    app.state.settings,
                    wcon,
                    pageId,
                    country=country,
                    cursor=cursor or None,
                    force_refresh=bool(refresh),
                    viewer_role=user["role"],
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/transcript")
    async def api_adlib_transcript(id: str = "", refresh: int = 0, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return await _run_db_worker(
                lambda wcon: get_ad_video_transcript(
                    app.state.settings,
                    wcon,
                    id,
                    force_refresh=bool(refresh),
                    viewer_role=user["role"],
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/landing")
    async def api_adlib_landing(url: str = "", refresh: int = 0, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return await _run_db_worker(
                lambda wcon: get_landing_page_info(
                    app.state.settings,
                    wcon,
                    url,
                    force_refresh=bool(refresh),
                )
            )
        except (ValueError, httpx.HTTPError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/site")
    async def api_adlib_site(url: str = "", refresh: int = 0, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            return await _run_db_worker(
                lambda wcon: get_independent_site_recon(
                    app.state.settings,
                    wcon,
                    url,
                    force_refresh=bool(refresh),
                )
            )
        except (ValueError, httpx.HTTPError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/landing-shot")
    async def api_adlib_landing_shot(url: str = "", refresh: int = 0, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        try:
            shot_p = await run_in_threadpool(
                lambda: capture_landing_fullpage_screenshot(
                    app.state.settings,
                    url,
                    force_refresh=bool(refresh),
                )
            )
            return FileResponse(
                str(shot_p),
                media_type="image/jpeg",
                headers={**_safe_media_headers, "Cache-Control": "private, max-age=86400"},
            )
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/media")
    async def api_adlib_media(
        request: Request,
        u: str = "",
        dl: int = 0,
        name: str = "",
        w: int = 0,
        user=Depends(current_user),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        if not u or not is_fb_cdn_url(u):
            raise HTTPException(status_code=400, detail="仅支持公开 Meta CDN 媒体代理")

        range_hdr = request.headers.get("range")
        looks_video = bool(re.search(r"\.(mp4|mov|webm|m4v)(\?|$)", u, re.I))
        if not dl and not range_hdr and not looks_video:
            eff_w = max(200, min(960, int(w))) if w and int(w) > 0 else 0
            cached = await run_in_threadpool(fetch_and_cache_fb_image, app.state.settings, u, max_width=eff_w)
            if cached:
                bin_p, ct = cached
                return FileResponse(
                    str(bin_p),
                    media_type=ct,
                    headers={**_safe_media_headers, "Cache-Control": "private, max-age=86400"},
                )
            raise HTTPException(status_code=502, detail="海外图片加载超时或链接已失效，请点击重试")

        proxy_u = await run_in_threadpool(_get_active_media_proxy, app.state.settings)
        req_headers = {"User-Agent": UA_DESKTOP}
        if range_hdr:
            req_headers["Range"] = range_hdr

        loop = asyncio.get_running_loop()
        loop_pools: dict[tuple[str, int], httpx.AsyncClient] = _ASYNC_MEDIA_POOLS.setdefault(loop, {})
        pool_epoch = get_media_proxy_pool_epoch()
        stale_keys = [k for k in loop_pools if k[1] != pool_epoch]
        for sk in stale_keys:
            old_cli = loop_pools.pop(sk, None)
            if old_cli is not None and not old_cli.is_closed:
                asyncio.create_task(old_cli.aclose())

        def _get_pooled_stream_client(p_try: str | None) -> httpx.AsyncClient:
            pkey = (p_try or "__DIRECT__", pool_epoch)
            cli = loop_pools.get(pkey)
            if cli is None or cli.is_closed:
                cli = httpx.AsyncClient(
                    proxy=p_try,
                    http2=_HTTP2_AVAILABLE,
                    timeout=httpx.Timeout(22.0, connect=4.5),
                    follow_redirects=True,
                    limits=httpx.Limits(max_connections=24, max_keepalive_connections=16, keepalive_expiry=120.0),
                )
                loop_pools[pkey] = cli
            return cli

        upstream = None
        attempts = [proxy_u, proxy_u] if proxy_u else [None]
        for idx, p_try in enumerate(attempts):
            client = _get_pooled_stream_client(p_try)
            try:
                upstream = await client.send(client.build_request("GET", u, headers=req_headers), stream=True)
                break
            except httpx.HTTPError:
                upstream = None
                if idx == 0 and len(attempts) > 1:
                    await asyncio.sleep(0.2)
                continue
        if upstream is None:
            raise HTTPException(status_code=502, detail="海外 CDN 媒体拉取超时，请确认本机代理可用")

        media_ct = upstream.headers.get("content-type") or "application/octet-stream"
        out_headers: dict[str, str] = {"Cache-Control": "private, max-age=3600"}
        for hk in ("content-length", "content-range", "accept-ranges"):
            if upstream.headers.get(hk):
                out_headers[hk.title()] = upstream.headers[hk]
        if dl:
            ext = ".mp4" if "video" in media_ct else (".png" if "png" in media_ct else (".webp" if "webp" in media_ct else ".jpg"))
            safe_stem = re.sub(r"[^\w\-]+", "_", name or "fb_ad")[:60]
            out_headers["Content-Disposition"] = f'attachment; filename="{safe_stem}{ext}"'

        async def _stream_chunks():
            try:
                async for chunk in upstream.aiter_bytes(65536):
                    yield chunk
            except httpx.HTTPError:
                return
            finally:
                await upstream.aclose()

        return StreamingResponse(_stream_chunks(), status_code=upstream.status_code, media_type=media_ct, headers=out_headers)

    @app.get("/api/adlib/ext-img")
    async def api_adlib_ext_img(u: str = "", user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        if not u or not is_safe_public_http_url(u):
            raise HTTPException(status_code=400, detail="无效的公开商品图地址")
        cached = await run_in_threadpool(fetch_and_cache_ext_image, app.state.settings, u)
        if cached:
            bin_p, ct = cached
            return FileResponse(
                str(bin_p),
                media_type=ct,
                headers={**_safe_media_headers, "Cache-Control": "private, max-age=86400"},
            )
        raise HTTPException(status_code=502, detail="外部商品图加载失败")

    @app.post("/api/adlib/ingest-to-kb")
    async def api_adlib_ingest_to_kb(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        ad_obj = body.get("ad") if isinstance(body.get("ad"), dict) else body
        eff_scope = _resolve_adlib_site_scope(user, str(body.get("site_id") or ""))
        try:
            return await _run_db_worker(
                lambda wcon: ingest_external_ad_into_adbrain_kb(
                    app.state.settings,
                    wcon,
                    ad_obj,
                    site_id=eff_scope,
                    user_id=user["user_id"],
                    user_name=user["display_name"],
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/learning/gene-flywheel")
    def api_learning_gene_flywheel(user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        site_ids = None if user["role"] == "ADMIN" else (user.get("allowed_site_ids") or [])
        return build_gene_learning_flywheel_summary(con, site_ids=site_ids, viewer_role=user["role"])

    @app.get("/api/adlib/ad/{ad_id}/cross-site-analysis")
    async def api_adlib_cross_site_analysis_get(
        ad_id: str,
        site_id: str = "",
        with_ai: bool = False,
        user=Depends(current_user),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        eff_sid = site_id.strip() or None
        if eff_sid:
            enforce_site_scope(user, eff_sid)
        elif user["role"] != "ADMIN":
            allowed = user.get("allowed_site_ids") or []
            eff_sid = allowed[0] if allowed else None
        return await _run_db_worker(
            lambda wcon: analyze_external_ad_vs_store(
                app.state.settings,
                wcon,
                ad_id=ad_id,
                site_id=eff_sid,
                viewer_role=user["role"],
                allow_llm=with_ai,
            )
        )

    @app.post("/api/adlib/ad/{ad_id}/cross-site-analysis")
    async def api_adlib_cross_site_analysis_post(
        ad_id: str,
        request: Request,
        user=Depends(current_user),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        if not isinstance(body, dict):
            body = {}
        eff_sid = str(body.get("site_id") or "").strip() or None
        if eff_sid:
            enforce_site_scope(user, eff_sid)
        elif user["role"] != "ADMIN":
            allowed = user.get("allowed_site_ids") or []
            eff_sid = allowed[0] if allowed else None
        ad_seed = body.get("ad") if isinstance(body.get("ad"), dict) else None
        with_ai = True if "with_ai" not in body else bool(body.get("with_ai"))
        force_ai_refresh = bool(body.get("force_refresh"))
        def _cross_work(wcon):
            return analyze_external_ad_vs_store(
                app.state.settings,
                wcon,
                ad_id=ad_id,
                site_id=eff_sid,
                viewer_role=user["role"],
                ad_seed=ad_seed,
                allow_llm=with_ai,
                force_ai_refresh=force_ai_refresh,
            )
        if body.get("async_job"):
            page_lbl = str((ad_seed or {}).get("page") or f"#{ad_id[-6:]}")[:24]
            return _submit_db_ai_job(
                user,
                job_type="ADLIB_CROSS_ANALYSIS",
                title_cn=f"外图对撞分析：{page_lbl}",
                fn=_cross_work,
                dedup_key=None if force_ai_refresh else f"adlib_cross:{ad_id}:{eff_sid or ''}",
                meta={"source_tab": "adlib", "ad_id": ad_id, "site_id": eff_sid or ""},
            )
        return await _run_db_worker(_cross_work)

    @app.post("/api/adlib/stage-for-lab")
    async def api_adlib_stage_for_lab(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        intel_id_raw = body.get("intel_id") or body.get("id")
        intel_id = int(intel_id_raw) if str(intel_id_raw or "").isdigit() and not isinstance(body.get("ad"), dict) else (
            int(body["intel_id"]) if body.get("intel_id") and str(body.get("intel_id")).isdigit() else None
        )
        ad_obj = body.get("ad") if isinstance(body.get("ad"), dict) else (body if intel_id is None else {})
        eff_sid = _resolve_adlib_site_scope(user, str(body.get("site_id") or ""))
        return await _run_db_worker(
            lambda wcon: stage_external_ad_for_creative_lab(
                app.state.settings,
                ad_obj,
                con=wcon,
                site_id=eff_sid,
                viewer_role=user["role"],
                intel_id=intel_id,
            )
        )

    @app.get("/api/adlib/favorites")
    def api_adlib_favorites_list(
        site_id: str = "",
        folder: str = "",
        q: str = "",
        mine_only: bool = False,
        include_unstarred: bool = False,
        limit: int = 120,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        eff_scope = _resolve_adlib_site_scope(user, site_id)
        return list_adlib_favorites(
            con,
            site_id=eff_scope,
            folder=folder,
            q=q,
            mine_only=mine_only,
            user_id=str(user.get("user_id") or ""),
            include_unstarred=include_unstarred,
            limit=limit,
        )

    @app.post("/api/adlib/favorites/save")
    async def api_adlib_favorites_save(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        eff_scope = _resolve_adlib_site_scope(user, body.get("site_id"))
        intel_id = int(body.get("id") or body.get("intel_id") or 0) or None
        ad_obj = body.get("ad") if isinstance(body.get("ad"), dict) else None
        folder = str(body.get("folder") or "默认收藏").strip() or "默认收藏"
        note = body.get("note") if "note" in body else None
        try:
            return await _run_db_worker(
                lambda wcon: save_external_ad_favorite(
                    app.state.settings,
                    wcon,
                    site_id=eff_scope,
                    intel_id=intel_id,
                    ad_payload=ad_obj,
                    folder=folder,
                    note=note,
                    user_id=str(user.get("user_id") or ""),
                    user_name=str(user.get("display_name") or user.get("username") or ""),
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/adlib/favorites/remove")
    async def api_adlib_favorites_remove(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        eff_scope = _resolve_adlib_site_scope(user, body.get("site_id"))
        intel_id = int(body.get("id") or body.get("intel_id") or 0) or None
        ext_ad_id = str(body.get("ext_ad_id") or body.get("ad_id") or "").strip()
        try:
            return await _run_db_worker(
                lambda wcon: remove_external_ad_favorite(
                    wcon,
                    site_id=eff_scope,
                    intel_id=intel_id,
                    ext_ad_id=ext_ad_id,
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/adlib/favorites/{ad_id}/toggle-learn")
    async def api_adlib_favorite_toggle_learn(ad_id: str, request: Request, user=Depends(current_user)):
        """Toggle `NONE <-> QUEUED` on THIS site's starred favorite card (scheduled for next 09:00 AM BJT). Returns HTTP 409 if already `LEARNED`."""
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        eff_scope = _resolve_adlib_site_scope(user, body.get("site_id") if isinstance(body, dict) else None)
        enabled = body.get("enabled") if (isinstance(body, dict) and "enabled" in body) else None
        try:
            return await _run_db_worker(
                lambda wcon: toggle_favorite_learn_status(wcon, ad_id, site_id=eff_scope, enabled=enabled)
            )
        except AlreadyLearnedError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/adlib/favorites/run-learn-batch")
    async def api_adlib_favorites_run_learn_batch(request: Request, user=Depends(current_user)):
        """ADMIN-only trigger for testing/ops execution of the 09:00 AM BJT queued favorites learning batch."""
        enforce_roles(user, "ADMIN")
        body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
        allow_llm = bool((body or {}).get("allow_llm", True)) if isinstance(body, dict) else True
        target_sid = str((body or {}).get("site_id") or "").strip() or None if isinstance(body, dict) else None
        due_only = bool((body or {}).get("due_only", False)) if isinstance(body, dict) else False
        return await _run_db_worker(
            lambda wcon: process_queued_favorites_learning_batch(
                app.state.settings,
                wcon,
                allow_llm=allow_llm,
                site_id=target_sid,
                due_only=due_only,
            )
        )

    @app.post("/api/adlib/favorites/folders")
    async def api_adlib_favorites_folders(request: Request, user=Depends(current_user)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        eff_scope = _resolve_adlib_site_scope(user, body.get("site_id"))
        try:
            return await _run_db_worker(
                lambda wcon: manage_adlib_favorite_folders(
                    wcon,
                    site_id=eff_scope,
                    action=str(body.get("action") or ""),
                    name=str(body.get("name") or ""),
                    new_name=str(body.get("new_name") or ""),
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/adlib/curated-vault")
    def api_adlib_curated_vault(
        site_id: str = "",
        visual_category: str = "",
        funnel_type: str = "",
        q: str = "",
        starred_only: bool = False,
        user=Depends(current_user),
        con=Depends(get_db),
    ):
        enforce_roles(user, "ADMIN", "BUYER")
        eff_scope = _resolve_adlib_site_scope(user, site_id)
        return list_shared_curated_adlib_vault(
            con,
            site_id=eff_scope,
            visual_category=visual_category,
            funnel_type=funnel_type,
            q=q,
            starred_only=starred_only,
        )

    @app.post("/api/adlib/curated-vault/star")
    async def api_adlib_curated_vault_star(request: Request, user=Depends(current_user), con=Depends(get_db)):
        enforce_roles(user, "ADMIN", "BUYER")
        body = await request.json()
        eff_scope = _resolve_adlib_site_scope(user, body.get("site_id"))
        cid = int(body.get("id") or 0)
        if cid <= 0:
            raise HTTPException(status_code=400, detail="缺少有效标杆素材 id")
        try:
            want_star = body.get("starred")
            if want_star is False:
                return remove_external_ad_favorite(con, site_id=eff_scope, intel_id=cid)
            return save_external_ad_favorite(
                app.state.settings,
                con,
                site_id=eff_scope,
                intel_id=cid,
                folder=str(body.get("folder") or "默认收藏"),
                user_id=str(user.get("user_id") or ""),
                user_name=str(user.get("display_name") or user.get("username") or ""),
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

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
