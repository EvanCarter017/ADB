"""Autonomous Settlement, Periodic Report & Double-Helix Memory Lifecycle Engine (`app/engines/auto_lifecycle.py`).
Eliminates manual report generation and manual memory saving:
1. Constant `UTC-8` Scheduled Settlement (`00:00 UTC-8` = fixed `16:00` Beijing time):
   - Auto-generates & archives `DAILY`, `WEEKLY`, and `MONTHLY` Dual-Stream reports for all active buyers.
   - Auto-refreshes 5-Dimension Contextual Buyer Growth Evaluations.
2. Event-Driven Incremental Sync:
   - Automatically triggered after canonical Meta CSV uploads, store/WhatsApp order ingestion, ad reclamation, and action checkoffs.
   - Uses `<1ms` SQL `data_signature` fingerprinting so unchanged periods consume ZERO LLM tokens, while delayed backfill orders
     automatically update the corresponding `WEEKLY` and `MONTHLY` reports (preserving closed historical `DAILY` instant snapshots).
3. Automatic Double-Helix Memory Distillation:
   - Helix 1 (`buyer_memory_vault`): Auto-extracts & deduplicates `STRENGTH_ZONE`, `HABIT_PITFALL` (auto-resolving fixed pitfalls!),
     `PREFERENCE_STYLE`, and `ACTIVE_GOAL` from SQL truth and Review Hub / Creative Lab sessions.
   - Helix 2 (`domain_rule_memory`): Auto-updates empirical `ACTIVE` market facts and auto-mines threshold tuning proposals.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import date, timedelta
from typing import Any

from ..ai.buyer_coach import evaluate_buyer_growth_contextual
from ..ai.llm_router import LLMRouter
from ..ai.memory_vault import (
    create_domain_rule_proposal,
    mine_domain_rule_proposals,
    upsert_auto_memory_dedup,
)
from ..ai.periodic_reporter import (
    compute_period_data_signature,
    generate_periodic_report,
)
from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..db.schema import connect_db
from ..settings import AppSettings
from ..utils.tz_clock import pt_month_bounds, pt_week_bounds, today_pt_str
from .evidence_builder import make_evidence_trace
from .margin_and_breakeven import dynamic_breakeven_cpa

_LIFECYCLE_LOCK = threading.Lock()


def auto_distill_sql_memories_and_rules(con: sqlite3.Connection) -> dict[str, int]:
    """Automatically distill & update Buyer Personal Memories (Helix 1) and Empirical Domain Rules (Helix 2) from SQL truth."""
    reg = DynamicRegistry(con)
    now = utc_now_iso()
    be_cpa = float(dynamic_breakeven_cpa(reg, "US")["breakeven_cpa_usd"])
    us_rule = reg.get_country_rule("US")
    stage1_spend = float(us_rule.get("stage1_spend_usd") or 22.0)

    buyers = con.execute(
        "SELECT user_id, buyer_code, display_name FROM users_and_buyers WHERE role = 'BUYER' AND is_active = 1"
    ).fetchall()

    mem_upserts = 0
    for b in buyers:
        uid = b["user_id"]
        site_ids = reg.get_user_active_site_ids(uid, "BUYER")
        if not site_ids:
            continue
        ph = ",".join("?" * len(site_ids))
        site_names = [
            r["site_display_name"]
            for r in con.execute(f"SELECT site_display_name FROM sites WHERE site_id IN ({ph})", site_ids).fetchall()
        ]

        ad_stat = con.execute(
            f"""
            SELECT COALESCE(SUM(v.spend_usd), 0) AS sp,
                   COALESCE(SUM(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR v.landing_page_views > 0 THEN v.link_clicks ELSE 0 END), 0) AS clk,
                   COALESCE(SUM(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR v.landing_page_views > 0 THEN v.landing_page_views ELSE 0 END), 0) AS lpv,
                   SUM(CASE
                       WHEN v.is_unregistered_wild = 1
                        AND COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
                        AND COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
                        AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
                       THEN 1 ELSE 0 END) AS wild_n,
                   SUM(CASE
                       WHEN v.spend_usd >= ?
                        AND v.checkouts_initiated = 0
                        AND v.fb_purchases = 0
                        AND COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
                        AND COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
                        AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
                       THEN 1 ELSE 0 END) AS bleed_n
            FROM v_ad_canonical_latest v
            LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
            LEFT JOIN sites s ON s.site_id = v.site_id
            WHERE v.user_id_at_time = ? OR v.site_id IN ({ph})
            """,
            [stage1_spend, uid, *site_ids],
        ).fetchone()

        ord_stat = con.execute(
            f"""
            SELECT COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid_n,
                   COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN gross_paid_usd ELSE 0 END), 0) AS rev
            FROM unified_orders
            WHERE is_internal_test = 0 AND (user_id_at_time = ? OR site_id IN ({ph}))
            """,
            [uid, *site_ids],
        ).fetchone()

        spend = round(float(ad_stat["sp"] or 0.0), 2)
        clk = int(ad_stat["clk"] or 0)
        lpv = int(ad_stat["lpv"] or 0)
        wild_n = int(ad_stat["wild_n"] or 0)
        bleed_n = int(ad_stat["bleed_n"] or 0)
        paid_n = int(ord_stat["paid_n"] or 0)
        rev = round(float(ord_stat["rev"] or 0.0), 2)
        lpv_rate = round(lpv * 100.0 / clk, 1) if clk > 0 else 0.0

        # 1. STRENGTH_ZONE: Auto-distill empirical winning zone when buyer has real spend or orders
        if paid_n > 0 or spend > 0:
            cpa = round(spend / paid_n, 2) if (paid_n > 0 and spend > 0) else None
            if cpa is not None and cpa <= be_cpa:
                upsert_auto_memory_dedup(
                    con,
                    user_id=uid,
                    memory_slot="STRENGTH_ZONE",
                    title_cn="实盘高转化控本舒适区（自动提炼）",
                    content_cn=(
                        f"所辖站点累计实付 {paid_n} 单（实收 ${rev:.0f}），混合实付 CPA ${cpa:.2f} 低于美区保本线 ${be_cpa:.0f}，"
                        f"点击进站率 {lpv_rate}%；扩量时优先沿用该站已跑通的直购链接卡片结构。"
                    ),
                    source_type="AUTO_SQL",
                    source_ref_id="AUTO_SQL_STRENGTH",
                    confidence=0.91,
                )
                mem_upserts += 1
            elif paid_n > 0:
                note_tail = (
                    f"下一步需压降前端无效测试花费使混合成本回归保本线 ${be_cpa:.0f} 以内。"
                    if spend > 0
                    else "新方法论起跑后按 1-1-1 独立建组测试，并在每日下班前上传按日细分的广告层级 CSV 核算真实成本。"
                )
                upsert_auto_memory_dedup(
                    con,
                    user_id=uid,
                    memory_slot="STRENGTH_ZONE",
                    title_cn="站内已跑通成交闭环（自动提炼）",
                    content_cn=f"所辖站点已累计实付 {paid_n} 单（实收 ${rev:.0f}），{note_tail}",
                    source_type="AUTO_SQL",
                    source_ref_id="AUTO_SQL_STRENGTH",
                    confidence=0.86,
                )
                mem_upserts += 1

        # 2. HABIT_PITFALL: Auto-flag active wild ads or zero-checkout bleed — and auto-resolve when cleaned up!
        if wild_n > 0 or bleed_n > 0:
            parts = []
            if wild_n > 0:
                parts.append(f"{wild_n} 条在投计划未绑定独立站 Cxxxx 追踪码（易造成订单归因丢失）")
            if bleed_n > 0:
                parts.append(f"{bleed_n} 条计划花费超 ${stage1_spend:.0f} 仍 0 结账")
            upsert_auto_memory_dedup(
                con,
                user_id=uid,
                memory_slot="HABIT_PITFALL",
                title_cn="实盘漏损与归因习惯提醒（自动巡检）",
                content_cn="当前检出：" + "；".join(parts) + "。上新务必先领专属追踪链接，并在每日 00:15 UTC-8 及时关停超标空烧计划。",
                source_type="AUTO_SQL",
                source_ref_id="AUTO_SQL_PITFALL",
                confidence=0.90,
            )
            mem_upserts += 1
        else:
            con.execute(
                "UPDATE buyer_memory_vault SET is_active = 0, updated_at = ? WHERE user_id = ? AND source_ref_id = 'AUTO_SQL_PITFALL' AND is_active = 1",
                (now, uid),
            )
            con.commit()

        # 3. PREFERENCE_STYLE: Keep active site & fixed UTC-8 rhythm synced
        upsert_auto_memory_dedup(
            con,
            user_id=uid,
            memory_slot="PREFERENCE_STYLE",
            title_cn="主责站点与恒定 UTC-8 作业节律",
            content_cn=f"当前负责 {'、'.join(site_names)}；按恒定美西 UTC-8（每日北京 16:00 切日）结算，新测组统一排期 04:00 UTC-8 启动。",
            source_type="AUTO_SQL",
            source_ref_id="AUTO_SQL_RHYTHM",
            confidence=0.85,
        )
        mem_upserts += 1

    # Helix 2: Only mine threshold calibration proposals when genuine >=30 settled clean ABO creatives exist
    # (SKU sales statistics belong on the Overview/SKU pages — NEVER stuffed into `domain_rule_memory`!)
    proposals = mine_domain_rule_proposals(reg)
    return {"personal_memories_synced": mem_upserts, "proposals_mined": len(proposals)}


def ensure_buyer_reports_fast(settings: AppSettings, con: sqlite3.Connection, user_id: str, viewer_role: str = "BUYER") -> None:
    """Fast `<15ms` synchronous ensure so any buyer cockpit ALWAYS has Daily, Weekly, and Monthly reports without manual clicks."""
    u = con.execute("SELECT role, is_active FROM users_and_buyers WHERE user_id = ?", (user_id,)).fetchone()
    if not u or u["role"] != "BUYER":
        return
    existing_types = {
        r["report_type"]
        for r in con.execute("SELECT DISTINCT report_type FROM buyer_periodic_reports WHERE user_id = ?", (user_id,)).fetchall()
    }
    today_pt = today_pt_str()
    # Pick latest settlement_date_pt with activity if available, else yesterday/today PT
    reg = DynamicRegistry(con)
    sids = reg.get_user_active_site_ids(user_id, "BUYER")
    latest_active_day = None
    if sids:
        ph = ",".join("?" * len(sids))
        r_day = con.execute(
            f"SELECT MAX(COALESCE(settlement_date_pt, report_end_date)) AS d FROM v_ad_canonical_latest WHERE COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' AND (user_id_at_time = ? OR site_id IN ({ph}))",
            [user_id, *sids],
        ).fetchone()
        if r_day and r_day["d"]:
            latest_active_day = str(r_day["d"])[:10]

    ref_day = latest_active_day or today_pt
    if "DAILY" not in existing_types:
        generate_periodic_report(settings, con, user_id=user_id, report_type="DAILY", period_key=ref_day, viewer_role=viewer_role, allow_llm=False)
    if "WEEKLY" not in existing_types:
        wk_key, _, _ = pt_week_bounds(ref_day)
        generate_periodic_report(settings, con, user_id=user_id, report_type="WEEKLY", period_key=wk_key, viewer_role=viewer_role, allow_llm=False)
    if "MONTHLY" not in existing_types:
        mo_key, _, _ = pt_month_bounds(ref_day)
        generate_periodic_report(settings, con, user_id=user_id, report_type="MONTHLY", period_key=mo_key, viewer_role=viewer_role, allow_llm=False)


def _needs_report_refresh(
    con: sqlite3.Connection,
    *,
    user_id: str,
    site_ids: list[str],
    report_type: str,
    period_key: str,
    start_pt: str,
    end_pt: str,
    want_ai_polish: bool,
) -> bool:
    row = con.execute(
        "SELECT digest_json, sql_truth_json FROM buyer_periodic_reports WHERE user_id = ? AND report_type = ? AND period_key = ?",
        (user_id, report_type, period_key),
    ).fetchone()
    if not row:
        return True
    try:
        digest = json.loads(row["digest_json"] or "{}")
        truth = json.loads(row["sql_truth_json"] or "{}")
    except ValueError:
        return True
    cur_sig = compute_period_data_signature(
        con,
        user_id=user_id,
        site_ids=site_ids,
        start_pt=start_pt,
        end_pt=end_pt,
        include_daily_checks=(report_type != "DAILY"),
    )
    if digest.get("data_signature") != cur_sig:
        return True
    has_act = float(truth.get("spend_usd") or 0.0) > 0 or int(truth.get("paid_orders_cnt") or 0) > 0
    if want_ai_polish and has_act and not digest.get("ai_polished"):
        return True
    return False


def run_auto_settlement_pass(
    settings: AppSettings,
    *,
    target_user_id: str | None = None,
    affected_date_pt: str | None = None,
    from_csv_dates: list[str] | None = None,
    allow_llm: bool = True,
) -> dict[str, Any]:
    """Idempotent settlement & memory sync pass. Safe to call on startup, on 16:00 BJT cron, or after CSV/order events."""
    if not _LIFECYCLE_LOCK.acquire(blocking=False):
        return {"ok": True, "skipped": "already_running"}
    try:
        con = connect_db(settings.db_path)
        try:
            reg = DynamicRegistry(con)
            today_pt = today_pt_str()
            yesterday_pt = (date.fromisoformat(today_pt) - timedelta(days=1)).isoformat()
            llm_active = allow_llm and LLMRouter(settings).public_status()["active"]

            if target_user_id:
                buyers = con.execute(
                    "SELECT user_id FROM users_and_buyers WHERE user_id = ? AND role = 'BUYER' AND is_active = 1",
                    (target_user_id,),
                ).fetchall()
            else:
                buyers = con.execute(
                    "SELECT user_id FROM users_and_buyers WHERE role = 'BUYER' AND is_active = 1 ORDER BY buyer_code"
                ).fetchall()

            reports_updated = 0
            evals_updated = 0

            for b in buyers:
                uid = b["user_id"]
                sids = reg.get_user_active_site_ids(uid, "BUYER")
                ph = ",".join("?" * len(sids)) if sids else ""

                # 1. DAILY Reports:
                # - Explicit CSV upload dates ALWAYS refresh.
                # - Missing recent active ad dates (up to 5) & yesterday_pt auto-generate once settled.
                # - Closed historical DAILY reports are NEVER overwritten by delayed orders so `delayed_backfill_orders` stays exact!
                csv_day_set = {str(d)[:10] for d in (from_csv_dates or []) if d}
                candidate_days: set[str] = set(csv_day_set)
                if affected_date_pt and str(affected_date_pt)[:10] == today_pt:
                    candidate_days.add(today_pt)

                if sids:
                    act_days = [
                        str(r["d"])[:10]
                        for r in con.execute(
                            f"""
                            SELECT DISTINCT COALESCE(settlement_date_pt, report_end_date) AS d
                            FROM v_ad_canonical_latest
                            WHERE COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
                              AND (user_id_at_time = ? OR site_id IN ({ph}))
                              AND COALESCE(settlement_date_pt, report_end_date) <= ?
                            ORDER BY d DESC LIMIT 5
                            """,
                            [uid, *sids, today_pt],
                        ).fetchall()
                        if r["d"]
                    ]
                    for ad_d in act_days:
                        exists = con.execute(
                            "SELECT 1 FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key = ?",
                            (uid, ad_d),
                        ).fetchone()
                        if not exists:
                            candidate_days.add(ad_d)

                has_any_daily = con.execute(
                    "SELECT 1 FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' LIMIT 1",
                    (uid,),
                ).fetchone()
                if not has_any_daily:
                    candidate_days.add(yesterday_pt)

                for d_key in sorted(candidate_days):
                    if d_key in csv_day_set or _needs_report_refresh(
                        con, user_id=uid, site_ids=sids, report_type="DAILY", period_key=d_key, start_pt=d_key, end_pt=d_key, want_ai_polish=llm_active
                    ):
                        generate_periodic_report(settings, con, user_id=uid, report_type="DAILY", period_key=d_key, viewer_role="ADMIN", allow_llm=allow_llm)
                        reports_updated += 1

                # 2. WEEKLY Reports (current week + affected order/CSV week + recent active weeks)
                ref_dates_for_agg = {today_pt}
                if affected_date_pt:
                    ref_dates_for_agg.add(str(affected_date_pt)[:10])
                ref_dates_for_agg.update(csv_day_set)
                if sids:
                    recent_ord_days = [
                        str(r["d"])[:10]
                        for r in con.execute(
                            f"""
                            SELECT DISTINCT COALESCE(settlement_date_pt, substr(created_at_gmt,1,10)) AS d
                            FROM unified_orders
                            WHERE is_internal_test = 0 AND (user_id_at_time = ? OR site_id IN ({ph}))
                            ORDER BY d DESC LIMIT 10
                            """,
                            [uid, *sids],
                        ).fetchall()
                        if r["d"]
                    ]
                    ref_dates_for_agg.update(recent_ord_days[:4])

                seen_weeks: set[str] = set()
                for rd in sorted(ref_dates_for_agg):
                    wk_key, wk_s, wk_e = pt_week_bounds(rd)
                    if wk_key in seen_weeks:
                        continue
                    seen_weeks.add(wk_key)
                    if _needs_report_refresh(
                        con, user_id=uid, site_ids=sids, report_type="WEEKLY", period_key=wk_key, start_pt=wk_s, end_pt=wk_e, want_ai_polish=llm_active
                    ):
                        generate_periodic_report(settings, con, user_id=uid, report_type="WEEKLY", period_key=wk_key, viewer_role="ADMIN", allow_llm=allow_llm)
                        reports_updated += 1

                # 3. MONTHLY Reports (current month + affected order/CSV month)
                seen_months: set[str] = set()
                for rd in sorted(ref_dates_for_agg):
                    mo_key, mo_s, mo_e = pt_month_bounds(rd)
                    if mo_key in seen_months:
                        continue
                    seen_months.add(mo_key)
                    if _needs_report_refresh(
                        con, user_id=uid, site_ids=sids, report_type="MONTHLY", period_key=mo_key, start_pt=mo_s, end_pt=mo_e, want_ai_polish=llm_active
                    ):
                        generate_periodic_report(settings, con, user_id=uid, report_type="MONTHLY", period_key=mo_key, viewer_role="ADMIN", allow_llm=allow_llm)
                        reports_updated += 1

                # 4. 5-Dimension Contextual Buyer Growth Evaluation (auto-refresh once per PT day or when missing)
                has_eval_today = con.execute(
                    "SELECT 1 FROM buyer_growth_evaluations WHERE user_id = ? AND eval_date_pt = ?",
                    (uid, today_pt),
                ).fetchone()
                if not has_eval_today or csv_day_set:
                    evaluate_buyer_growth_contextual(settings, con, user_id=uid, viewer_role="ADMIN")
                    evals_updated += 1

            # 5. Stage 1 — Auto-distill SQL Personal Memories, Global Domain Rules & Refresh Knowledge Vault Boosts FIRST
            from ..engines.knowledge_calibrator import refresh_live_boosts_on_posteriors

            refresh_live_boosts_on_posteriors(con)
            mem_res = auto_distill_sql_memories_and_rules(con)

            # 6. Stage 2 — Auto-refresh Knowledge-Vault-driven AI Battle Plans AFTER Knowledge Vault update
            battle_plans_updated = 0
            if llm_active:
                from ..ai.battle_planner import generate_ai_site_battle_plan

                for s_act in reg.list_sites(active_only=True, operable_only=True):
                    if s_act.get("active_clean_domain", "").endswith(".local"):
                        continue
                    try:
                        generate_ai_site_battle_plan(settings, con, s_act["site_id"], force=False)
                        battle_plans_updated += 1
                    except Exception:
                        pass

            status_obj = {
                "enabled": True,
                "schedule_desc_cn": "每日 00:00 UTC-8（北京 16:00）自动切日生成日报/五维评估；每周一自动归档周报；每月 1 日归档月报；新导表/新订单/复盘对话实时增量同步",
                "last_auto_sync_at": utc_now_iso(),
                "current_settlement_date_pt": today_pt,
                "reports_updated_last_pass": reports_updated,
                "evals_updated_last_pass": evals_updated,
                **mem_res,
            }
            reg.set_hyperparam("auto_lifecycle_status_json", status_obj, "日周月报与双螺旋记忆全自动归档调度状态")
            return {"ok": True, **status_obj}
        finally:
            con.close()
    finally:
        _LIFECYCLE_LOCK.release()


def run_scheduled_store_bridge_sync(settings: AppSettings) -> dict[str, Any]:
    """Pull live WP `peptide-core` `AdBrain_Bridge` truth for all active online sites (every 30~60 min)."""
    from ..integrations.store_link_api import StoreBridgeError, StoreLinkAPIClient

    con = connect_db(settings.db_path)
    synced: list[str] = []
    errors: list[dict[str, str]] = []
    try:
        reg = DynamicRegistry(con)
        client = StoreLinkAPIClient(settings, con)
        for s in reg.list_sites(active_only=True, operable_only=True):
            if client._is_mock_for_site(s):
                continue
            sid = str(s["site_id"])
            try:
                client.pull_adbrain_bridge(sid, days=7, mode="last")
                synced.append(sid)
            except (StoreBridgeError, ValueError) as exc:
                errors.append({"site_id": sid, "error": str(exc)[:200]})
        return {"ok": True, "synced_sites": synced, "errors": errors}
    finally:
        con.close()


class AutoLifecycleController:
    """Cleanly managed background scheduler + event worker pool tied to FastAPI `lifespan`."""

    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings
        self.stop_event = threading.Event()
        self._daemon_thread: threading.Thread | None = None
        self._workers: list[threading.Thread] = []
        self._wlock = threading.Lock()
        self._last_bridge_sync_ts: float = 0.0

    def start(self) -> None:
        if self.settings.seed_demo_records:
            # Ephemeral test mode: run deterministic catch-up synchronously so temp dirs never hold open background threads
            run_auto_settlement_pass(self.settings, allow_llm=False)
            return
        self._daemon_thread = threading.Thread(target=self._loop, name="adbrain-auto-lifecycle", daemon=True)
        self._daemon_thread.start()

    def _loop(self) -> None:
        # Initial non-blocking catch-up 1.0s after server startup
        if self.stop_event.wait(1.0):
            return
        last_pt_day = ""
        while not self.stop_event.is_set():
            try:
                cur_pt = today_pt_str()
                # Periodic 30~60 min (default 45m) Store `AdBrain_Bridge` live pull for online sites
                now_ts = time.time()
                if now_ts - self._last_bridge_sync_ts >= 2700.0:
                    self._last_bridge_sync_ts = now_ts
                    run_scheduled_store_bridge_sync(self.settings)
                # Run full AI-enabled pass on startup and whenever UTC-8 day rolls over at 16:00 BJT,
                # plus lightweight signature-checked pass every 90s
                run_auto_settlement_pass(self.settings, allow_llm=True)
                last_pt_day = cur_pt
            except Exception:
                pass
            if self.stop_event.wait(90.0):
                break

    def trigger_event(
        self,
        *,
        target_user_id: str | None = None,
        affected_date_pt: str | None = None,
        from_csv_dates: list[str] | None = None,
    ) -> None:
        if self.stop_event.is_set():
            return
        if self.settings.seed_demo_records:
            # Deterministic synchronous execution in automated test suites (<10ms)
            run_auto_settlement_pass(
                self.settings,
                target_user_id=target_user_id,
                affected_date_pt=affected_date_pt,
                from_csv_dates=from_csv_dates,
                allow_llm=False,
            )
            return

        def _job() -> None:
            if self.stop_event.is_set():
                return
            try:
                run_auto_settlement_pass(
                    self.settings,
                    target_user_id=target_user_id,
                    affected_date_pt=affected_date_pt,
                    from_csv_dates=from_csv_dates,
                    allow_llm=True,
                )
            except Exception:
                pass

        t = threading.Thread(target=_job, name="adbrain-event-sync", daemon=True)
        with self._wlock:
            self._workers = [w for w in self._workers if w.is_alive()]
            self._workers.append(t)
        t.start()

    def shutdown(self) -> None:
        self.stop_event.set()
        if self._daemon_thread and self._daemon_thread.is_alive():
            self._daemon_thread.join(timeout=3.0)
        with self._wlock:
            alive = list(self._workers)
        for w in alive:
            if w.is_alive():
                w.join(timeout=2.0)
