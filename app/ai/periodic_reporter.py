"""Dual-Stream Map-Reduce Periodic Reporting Engine & Generation Heatmap (`app/ai/periodic_reporter.py`).

Implements V4 On-Demand Periodic Reports (`DAILY` / `WEEKLY` / `MONTHLY`):
- 100% Manual On-Demand Generation (no background/CSV/login auto-generation).
- Deterministic Full-Range SQL Map-Reduce (even with 0 prior daily/weekly reports, Weekly & Monthly
  reports cover 100% of every calendar day, 5-stage funnel including ATC/IC, country breakdown,
  per-creative period-vs-cumulative isolation with 48h protection status, top SKUs, store visitors,
  WhatsApp VoC, fair same-pace previous-period comparison, and weekly rollups for monthly reports).
- Dedicated System + User Prompts per report cadence benchmarked against `upload_diagnoser.py`,
  injecting both `buyer_memory_vault` and active `domain_rule_memory` team iron rules.
- Append-only `periodic_report_generation_logs` powering the UTC-8 Report Generation Calendar Heatmap.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from datetime import date, timedelta
from typing import Any

from ..config.dynamic_registry import (
    OPERABLE_ACCOUNT_STATUSES,
    OPERABLE_SITE_STATUSES,
    DynamicRegistry,
    is_asset_operable,
    normalize_account_status,
    normalize_site_status,
    utc_now_iso,
)
from ..engines.evidence_builder import (
    build_cited_ads,
    build_cited_orders,
    build_cited_visitors,
    make_evidence_trace,
    scrub_evidence_for_role,
)
from ..engines.margin_and_breakeven import dynamic_breakeven_cpa
from ..settings import AppSettings
from ..utils.tz_clock import bjt_date_str, pt_month_bounds, pt_week_bounds, today_pt_str
from .llm_router import LLMRouter, scrub_pii_payload
from .memory_vault import (
    build_domain_rules_prompt_block,
    build_personal_memory_prompt_block,
    upsert_auto_memory_dedup,
)

# Retained verbatim for backward compatibility with `review_hub.py`, `buyer_coach.py` & RBAC tests
LLM_OPERABILITY_AND_LEGACY_GUARDRAILS_CN = (
    "【铁律 1 — 严禁对不可操作死户下达操作指令】：\n"
    "凡是已封禁或历史停用的旧账户/旧站，投手已无法登录后台修改，绝对禁止输出“关停该组”、“调预算”、“改链接”等针对旧死户的执行指令；对旧户赢家只提炼视觉卖点到当前在投活户重做，对旧户亏损只做避坑总结。\n\n"
    "【铁律 2 — 严禁对 legacy_unbound 老站数据妄下转化死刑】：\n"
    "老站未绑追踪探针的历史数据中，前端点击率达标但账面显示 0 成交的广告可能存在私域漏记，严禁直接定性为不转化废片，仅提示可在新活户绑新链接小预算重测。\n\n"
    "【铁律 3 — 全程说人话、严禁泄露代码词或算假 $0 成本，严守成本隔离】：\n"
    "在返回给用户的标题和正文中，绝对禁止出现 `is_operable`、`SQL 准账`、`BANNED`、`LEGACY_UNBOUND`、`BOUND_VERIFIED`、`CPQI`、同步毫秒数（如 `1534ms`）等内部字段名，绝对禁止罗列一长串 18 位广告 ID；"
    "对外统一称呼单均成本阈值为“预警线”（严禁出现“保本线”字样），且严禁在投手报告中提及货值成本、COGS、毛利、账面净利润或现金回报比 POAS，只呈现广告花费、实收总销售额、粗放 ROI 与单均付款成本；"
    "若本期独立站已有实付订单但广告花费为 $0.00（尚未导入在投户 CSV 花费表），必须写明“待导入在投户 CSV 花费表后核算单均成本”，严禁写出“单均 CPA $0.00”或“比预警线省 $XX”；且不要在正文第一行重复打印报告总标题。\n\n"
    "【铁律 4 — 严守 Meta 黑箱与独立站选择偏差边界】：\n"
    "外部报表只观测穿过定向→Andromeda检索→GEM精排→总价值竞价→Pacing后的幸存曝光，严禁把高 CPM 或不起量武断归因为“Andromeda 检索层排斥”；任何涉及平台内部黑箱偏好的推测必须标注【业务工作假设】，一切裁决以端到端实盘成本、站内相对提升度与 30 天现金回报为准。"
)

# Clean, concise V4 base rules dedicated to Daily / Weekly / Monthly periodic report System Prompts
PERIODIC_REPORT_BASE_RULES_CN = (
    "【输出铁律】\n"
    "1. 事实零编造：所有金额、曝光、CPM、点击、LPV、加购、结账、实付单必须 100% 源自输入 JSON；严禁凭空编造未出现在数据或团队铁律里的止损金额、排期时间点或风格词。若出现“有实付单但花费为 $0（待传表）”，须写明“待补传花费表核算单均成本”，严禁写出“单均 $0”。\n"
    "2. 小样本克制与防误吹：外链/链接点击 < 15 或 LPV < 20 时，必须标明“样本偏小、先继续观察”，禁止武断下结论；本期和累计均为 0 实付单的素材，严禁称为“爆款”，严禁直接建议“锁 Post ID 晋升主力 / 加预算”。\n"
    "3. 本期与累计硬隔离 + 48h 新图保护：严禁把累计状态混写成当前账期战绩；标有处于 48 小时保护期的新图，除非有明显链路故障或违规，一律写明“仍在 48 小时保护期（已跑 Xh），先别关、先别动”。\n"
    "4. 活户/死户隔离 + 收银台保护：严禁对已封停/历史死户下达关停、调预算、改链接指令（只提炼经验）；未绑追踪码的历史老站不直接判转化死刑；出现“有结账/进收银台但 0 实付”时，优先排查支付通道，保护前端素材防误杀。\n"
    "5. 全程大白话 + 严格成本隔离：严禁输出任何字母分级（S/A/B/C 级）、自造评分（如 XX 分）、内部字段名（如 is_operable、CPQI、LEGACY_UNBOUND、18 位广告 ID）；单均成本上限统一称“预警线”（严禁提“保本线”、进价、货本、COGS、毛利、净利、POAS）；凡涉及 Meta 算法分发机制推测，必须标注【业务工作假设】。\n"
    "6. 简洁直击要害：不要在正文第一行重复打印报告总标题；不写空泛官话；无紧急动作就如实写“暂保持观察”，绝不硬凑条款。"
)


def compute_commitment_fulfillment_stats(acts: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute commitment fulfillment strictly excluding `EXEMPT_ASSET_DEAD` items from the denominator."""
    valid_items = [a for a in (acts or []) if isinstance(a, dict)]
    exempt_items = [a for a in valid_items if str(a.get("resolution_status") or "").upper() == "EXEMPT_ASSET_DEAD"]
    evaluable = [a for a in valid_items if str(a.get("resolution_status") or "PENDING").upper() != "EXEMPT_ASSET_DEAD"]
    done_cnt = sum(1 for a in evaluable if a.get("done") or str(a.get("resolution_status") or "").upper() == "FULFILLED")
    total_cnt = len(evaluable)
    rate = round(done_cnt / total_cnt, 3) if total_cnt > 0 else None
    if total_cnt == 0 and exempt_items:
        row_status = "EXEMPT_ASSET_DEAD"
        row_exempt_reason = str(exempt_items[0].get("exempt_reason") or "账户已封停/归档，自动豁免执行考核")
    elif total_cnt > 0 and done_cnt >= total_cnt:
        row_status = "FULFILLED"
        row_exempt_reason = None
    else:
        row_status = "PENDING"
        row_exempt_reason = str(exempt_items[0].get("exempt_reason") or "") or None if exempt_items else None
    return {
        "done_cnt": done_cnt,
        "evaluable_total_cnt": total_cnt,
        "exempt_cnt": len(exempt_items),
        "fulfillment_rate": rate,
        "resolution_status": row_status,
        "exempt_reason": row_exempt_reason,
    }


def exempt_dead_asset_commitments(
    con: sqlite3.Connection,
    *,
    ad_account_id: str | None = None,
    site_id: str | None = None,
    reason_cn: str | None = None,
) -> dict[str, Any]:
    """Immediately flip pending daily commitments referencing dead/non-operable accounts or retired sites to
    `EXEMPT_ASSET_DEAD` and recompute `fulfillment_rate` without penalizing the buyer.
    """
    eff_reason = str(reason_cn or "账户已封停/归档，自动豁免执行考核").strip()
    now = utc_now_iso()

    dead_accts = {
        str(r["ad_account_id"])
        for r in con.execute("SELECT ad_account_id, account_status FROM ad_accounts_ledger").fetchall()
        if normalize_account_status(r["account_status"]) not in OPERABLE_ACCOUNT_STATUSES
    }
    if ad_account_id:
        acc_row = con.execute("SELECT account_status FROM ad_accounts_ledger WHERE ad_account_id = ?", (ad_account_id,)).fetchone()
        if not acc_row or normalize_account_status(acc_row["account_status"]) not in OPERABLE_ACCOUNT_STATUSES:
            dead_accts.add(str(ad_account_id).strip())

    dead_sites = {
        str(r["site_id"])
        for r in con.execute("SELECT site_id, site_status, is_active FROM sites").fetchall()
        if normalize_site_status(r["site_status"], is_active=r["is_active"]) not in OPERABLE_SITE_STATUSES
    }
    if site_id:
        s_row = con.execute("SELECT site_status, is_active FROM sites WHERE site_id = ?", (site_id,)).fetchone()
        if not s_row or normalize_site_status(s_row["site_status"], is_active=s_row["is_active"]) not in OPERABLE_SITE_STATUSES:
            dead_sites.add(str(site_id).strip())

    dead_only_crs: set[str] = set()
    if dead_accts or dead_sites:
        for cr_r in con.execute(
            """
            SELECT v.global_cr_id,
                   MAX(CASE
                       WHEN COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
                        AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
                       THEN 1 ELSE 0 END) AS has_live
            FROM v_ad_canonical_latest v
            LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
            LEFT JOIN sites s ON s.site_id = v.site_id
            WHERE v.global_cr_id IS NOT NULL
            GROUP BY v.global_cr_id
            """
        ).fetchall():
            if int(cr_r["has_live"] or 0) == 0:
                dead_only_crs.add(str(cr_r["global_cr_id"]))

    daily_rows = con.execute(
        "SELECT report_id, user_id, period_key, action_commitments_json FROM buyer_periodic_reports WHERE report_type = 'DAILY'"
    ).fetchall()

    exempted_cnt = 0
    affected_users: set[str] = set()
    for r in daily_rows:
        try:
            acts = json.loads(r["action_commitments_json"] or "[]")
        except ValueError:
            acts = []
        changed = False
        for a in acts:
            if not isinstance(a, dict):
                continue
            cur_res = str(a.get("resolution_status") or "PENDING").upper()
            if a.get("done") or cur_res in ("FULFILLED", "EXEMPT_ASSET_DEAD"):
                continue
            a_acc = str(a.get("ad_account_id") or "").strip()
            a_sid = str(a.get("site_id") or "").strip()
            a_cr = str(a.get("global_cr_id") or "").strip()
            a_txt = str(a.get("text") or "")
            hit_dead = (
                (a_acc and a_acc in dead_accts)
                or (a_sid and a_sid in dead_sites)
                or (a_cr and a_cr in dead_only_crs)
                or any(da and da in a_txt for da in dead_accts)
            )
            if hit_dead:
                a["resolution_status"] = "EXEMPT_ASSET_DEAD"
                a["exempt_reason"] = eff_reason
                exempted_cnt += 1
                changed = True
        if changed:
            stats = compute_commitment_fulfillment_stats(acts)
            con.execute(
                """
                UPDATE buyer_periodic_reports
                SET action_commitments_json = ?,
                    fulfillment_rate = ?,
                    resolution_status = ?,
                    exempt_reason = ?,
                    updated_at = ?
                WHERE report_id = ?
                """,
                (
                    json.dumps(acts, ensure_ascii=False),
                    stats["fulfillment_rate"],
                    stats["resolution_status"],
                    stats["exempt_reason"],
                    now,
                    r["report_id"],
                ),
            )
            affected_users.add(str(r["user_id"]))

    for uid in affected_users:
        wk_rows = con.execute(
            "SELECT report_id, period_key FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'WEEKLY'",
            (uid,),
        ).fetchall()
        for wr in wk_rows:
            _, w_s, w_e = pt_week_bounds(wr["period_key"])
            d_in_wk = con.execute(
                "SELECT action_commitments_json FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key BETWEEN ? AND ?",
                (uid, w_s, w_e),
            ).fetchall()
            merged_acts: list[dict[str, Any]] = []
            for dr in d_in_wk:
                try:
                    merged_acts.extend(x for x in json.loads(dr["action_commitments_json"] or "[]") if isinstance(x, dict))
                except ValueError:
                    pass
            w_stats = compute_commitment_fulfillment_stats(merged_acts)
            con.execute(
                "UPDATE buyer_periodic_reports SET fulfillment_rate = ?, resolution_status = ?, exempt_reason = ?, updated_at = ? WHERE report_id = ?",
                (w_stats["fulfillment_rate"], w_stats["resolution_status"], w_stats["exempt_reason"], now, wr["report_id"]),
            )
    con.commit()
    return {"ok": True, "exempted_commitments_count": exempted_cnt, "affected_users": sorted(affected_users)}


def add_or_upsert_daily_commitment(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    user_id: str,
    text: str,
    period_key: str | None = None,
    ad_account_id: str | None = None,
    site_id: str | None = None,
    ad_id: str | None = None,
    global_cr_id: str | None = None,
    commitment_id: str | None = None,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    """Create or append a daily action commitment for `user_id` on `period_key` (`DAILY` report)."""
    pkey = (period_key or today_pt_str())[:10]
    row = con.execute(
        "SELECT report_id, action_commitments_json FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key = ?",
        (user_id, pkey),
    ).fetchone()
    if not row:
        generate_periodic_report(
            settings,
            con,
            user_id=user_id,
            report_type="DAILY",
            period_key=pkey,
            viewer_role=viewer_role,
            allow_llm=False,
            trigger_mode="COMMITMENT_STUB",
        )
        row = con.execute(
            "SELECT report_id, action_commitments_json FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key = ?",
            (user_id, pkey),
        ).fetchone()

    acts: list[dict[str, Any]] = []
    try:
        acts = [a for a in json.loads(row["action_commitments_json"] or "[]") if isinstance(a, dict)]
    except ValueError:
        acts = []

    acc_st = "ACTIVE"
    if ad_account_id:
        ar = con.execute("SELECT account_status, site_id FROM ad_accounts_ledger WHERE ad_account_id = ?", (ad_account_id,)).fetchone()
        if ar:
            acc_st = normalize_account_status(ar["account_status"])
            if not site_id:
                site_id = str(ar["site_id"])
    site_st = "ACTIVE"
    if site_id:
        sr = con.execute("SELECT site_status, is_active FROM sites WHERE site_id = ?", (site_id,)).fetchone()
        if sr:
            site_st = normalize_site_status(sr["site_status"], is_active=sr["is_active"])

    operable = is_asset_operable(acc_st, site_st)
    cid = commitment_id or f"c_{hashlib.md5(f'{user_id}:{pkey}:{ad_account_id}:{ad_id}:{text}'.encode('utf-8')).hexdigest()[:10]}"
    item = {
        "id": cid,
        "text": text.strip(),
        "ad_account_id": ad_account_id,
        "site_id": site_id,
        "ad_id": ad_id,
        "global_cr_id": global_cr_id,
        "done": False,
        "resolution_status": "PENDING" if operable else "EXEMPT_ASSET_DEAD",
        "exempt_reason": None if operable else "账户已封停/归档，自动豁免执行考核",
    }
    replaced = False
    for i, ex in enumerate(acts):
        if ex.get("id") == cid:
            acts[i] = item
            replaced = True
            break
    if not replaced:
        acts.append(item)

    stats = compute_commitment_fulfillment_stats(acts)
    now = utc_now_iso()
    con.execute(
        """
        UPDATE buyer_periodic_reports
        SET action_commitments_json = ?,
            fulfillment_rate = ?,
            resolution_status = ?,
            exempt_reason = ?,
            updated_at = ?
        WHERE report_id = ?
        """,
        (json.dumps(acts, ensure_ascii=False), stats["fulfillment_rate"], stats["resolution_status"], stats["exempt_reason"], now, row["report_id"]),
    )
    con.commit()
    return {"ok": True, "report_id": row["report_id"], "period_key": pkey, "commitment": item, "fulfillment_rate": stats["fulfillment_rate"], "action_commitments": acts}


def compute_period_data_signature(
    con: sqlite3.Connection,
    *,
    user_id: str,
    site_ids: list[str],
    start_pt: str,
    end_pt: str,
    include_daily_checks: bool = False,
) -> str:
    """Fast `<1ms` SQL fingerprint to detect whether a period's ads, orders, or action checkboxes changed."""
    if not site_ids:
        return hashlib.sha1(f"empty:{user_id}:{start_pt}:{end_pt}".encode("utf-8")).hexdigest()[:16]
    ph = ",".join("?" * len(site_ids))
    ad_s = con.execute(
        f"""
        SELECT COUNT(*), COALESCE(ROUND(SUM(spend_usd), 2), 0), COALESCE(MAX(snapshot_id), 0)
        FROM v_ad_canonical_latest
        WHERE (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, report_end_date) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchone()
    ord_s = con.execute(
        f"""
        SELECT COUNT(*), COALESCE(ROUND(SUM(gross_paid_usd), 2), 0),
               SUM(CASE WHEN payment_status = 'PAID' THEN 1 ELSE 0 END)
        FROM unified_orders
        WHERE is_internal_test = 0
          AND (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchone()
    wa_s = con.execute(
        f"""
        SELECT COUNT(*), COALESCE(SUM(COALESCE(qualified_leads_cnt, 1)), 0)
        FROM whatsapp_inquiries_ledger
        WHERE site_id IN ({ph}) AND is_qualified_wholesale = 1
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        [*site_ids, start_pt, end_pt],
    ).fetchone()
    chk_s = ""
    if include_daily_checks:
        c_rows = con.execute(
            "SELECT period_key, fulfillment_rate FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key BETWEEN ? AND ? ORDER BY period_key",
            (user_id, start_pt, end_pt),
        ).fetchall()
        chk_s = "|".join(f"{r[0]}:{r[1]}" for r in c_rows)
    raw = json.dumps([user_id, sorted(site_ids), start_pt, end_pt, list(ad_s or []), list(ord_s or []), list(wa_s or []), chk_s], ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def record_periodic_report_generation(
    con: sqlite3.Connection,
    *,
    report_id: str,
    user_id: str,
    report_type: str,
    period_key: str,
    trigger_mode: str = "MANUAL",
    ai_polished: bool = False,
    created_at: str | None = None,
    generated_date_pt: str | None = None,
    generated_date_bjt: str | None = None,
) -> dict[str, Any]:
    """Append an immutable report generation event row powering the UTC-8 calendar heatmap."""
    now_iso = created_at or utc_now_iso()
    d_pt = (generated_date_pt or today_pt_str())[:10]
    d_bjt = (generated_date_bjt or bjt_date_str())[:10]
    gen_id = f"rgen_{uuid.uuid4().hex[:12]}"
    t_mode = str(trigger_mode or "MANUAL").strip().upper()
    rtype = str(report_type or "DAILY").strip().upper()
    con.execute(
        """
        INSERT INTO periodic_report_generation_logs (
            gen_id, report_id, user_id, report_type, period_key,
            generated_date_pt, generated_date_bjt, trigger_mode, ai_polished, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (gen_id, report_id, user_id, rtype, period_key, d_pt, d_bjt, t_mode, 1 if ai_polished else 0, now_iso),
    )
    return {
        "gen_id": gen_id,
        "report_id": report_id,
        "report_type": rtype,
        "period_key": period_key,
        "generated_date_pt": d_pt,
        "generated_date_bjt": d_bjt,
        "trigger_mode": t_mode,
        "ai_polished": bool(ai_polished),
        "created_at": now_iso,
    }


def _heatmap_level(cnt: int) -> int:
    if cnt <= 0:
        return 0
    if cnt == 1:
        return 1
    if cnt == 2:
        return 2
    if cnt <= 4:
        return 3
    return 4


def build_report_generation_heatmap(
    con: sqlite3.Connection,
    *,
    user_id: str,
    days: int = 112,
    today_pt_override: str | None = None,
) -> dict[str, Any]:
    """Build a GitHub-style UTC-8 calendar heatmap showing which dates generated DAILY/WEEKLY/MONTHLY
    reports and how many times (`trigger_mode = 'MANUAL'` only, keeping historical auto rows out).
    """
    today_pt = (today_pt_override or today_pt_str())[:10]
    today_bjt = bjt_date_str()
    today_d = date.fromisoformat(today_pt)
    span_days = max(28, min(365, int(days or 112)))

    # Align grid start to Monday so columns represent clean Mon..Sun weeks, ending on Sunday of current week
    end_sunday = today_d + timedelta(days=(6 - today_d.weekday()))
    raw_start = end_sunday - timedelta(days=span_days - 1)
    grid_start = raw_start - timedelta(days=raw_start.weekday())
    total_grid_days = (end_sunday - grid_start).days + 1
    start_str = grid_start.isoformat()
    end_str = end_sunday.isoformat()

    rows = con.execute(
        """
        SELECT gen_id, report_id, report_type, period_key, generated_date_pt, generated_date_bjt, ai_polished, created_at
        FROM periodic_report_generation_logs
        WHERE user_id = ?
          AND trigger_mode = 'MANUAL'
          AND generated_date_pt BETWEEN ? AND ?
        ORDER BY created_at DESC
        """,
        (user_id, start_str, end_str),
    ).fetchall()

    by_day: dict[str, dict[str, Any]] = {}
    daily_total = weekly_total = monthly_total = 0
    for r in rows:
        d_pt = str(r["generated_date_pt"])[:10]
        rt = str(r["report_type"] or "DAILY").upper()
        pk = str(r["period_key"] or "")
        rid = str(r["report_id"] or "")
        bucket = by_day.setdefault(
            d_pt,
            {
                "total_count": 0,
                "daily_count": 0,
                "weekly_count": 0,
                "monthly_count": 0,
                "bjt_dates": set(),
                "ev_map": {},
            },
        )
        bucket["total_count"] += 1
        if rt == "DAILY":
            bucket["daily_count"] += 1
            daily_total += 1
        elif rt == "WEEKLY":
            bucket["weekly_count"] += 1
            weekly_total += 1
        elif rt == "MONTHLY":
            bucket["monthly_count"] += 1
            monthly_total += 1
        if r["generated_date_bjt"]:
            bucket["bjt_dates"].add(str(r["generated_date_bjt"])[:10])
        ev_k = (rt, pk)
        if ev_k not in bucket["ev_map"]:
            bucket["ev_map"][ev_k] = {
                "report_type": rt,
                "period_key": pk,
                "report_id": rid,
                "count": 0,
                "ai_polished": bool(r["ai_polished"]),
                "last_at": str(r["created_at"] or ""),
            }
        bucket["ev_map"][ev_k]["count"] += 1

    cells: list[dict[str, Any]] = []
    active_days = 0
    for offset in range(total_grid_days):
        cur_d = grid_start + timedelta(days=offset)
        ds = cur_d.isoformat()
        next_ds = (cur_d + timedelta(days=1)).isoformat()
        b = by_day.get(ds)
        tot = int(b["total_count"]) if b else 0
        if tot > 0:
            active_days += 1
        events = list(b["ev_map"].values()) if b else []
        events.sort(key=lambda x: ({"DAILY": 0, "WEEKLY": 1, "MONTHLY": 2}.get(x["report_type"], 9), x["period_key"]), reverse=False)
        bjt_hint = (
            "/".join(sorted(b["bjt_dates"]))
            if b and b["bjt_dates"]
            else f"{ds[5:]} 16:00~{next_ds[5:]} 16:00"
        )
        cells.append(
            {
                "date_pt": ds,
                "date_bjt_hint": bjt_hint,
                "weekday": cur_d.weekday(),
                "is_today_pt": ds == today_pt,
                "is_future": cur_d > today_d,
                "total_count": tot,
                "daily_count": int(b["daily_count"]) if b else 0,
                "weekly_count": int(b["weekly_count"]) if b else 0,
                "monthly_count": int(b["monthly_count"]) if b else 0,
                "level": _heatmap_level(tot),
                "events": events,
            }
        )

    # Also find latest real data date in UTC-8 so UI manual picker defaults to a meaningful period
    reg = DynamicRegistry(con)
    u_row = con.execute("SELECT role FROM users_and_buyers WHERE user_id = ?", (user_id,)).fetchone()
    sids = reg.get_user_active_site_ids(user_id, (u_row["role"] if u_row else "BUYER"))
    latest_data_pt = today_pt
    if sids:
        ph = ",".join("?" * len(sids))
        r_ad = con.execute(
            f"""
            SELECT MAX(COALESCE(settlement_date_pt, report_end_date)) AS d
            FROM v_ad_canonical_latest
            WHERE (user_id_at_time = ? OR site_id IN ({ph}))
              AND COALESCE(settlement_date_pt, report_end_date) <= ?
            """,
            [user_id, *sids, today_pt],
        ).fetchone()
        r_ord = con.execute(
            f"""
            SELECT MAX(COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10))) AS d
            FROM unified_orders
            WHERE is_internal_test = 0 AND (user_id_at_time = ? OR site_id IN ({ph}))
              AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) <= ?
            """,
            [user_id, *sids, today_pt],
        ).fetchone()
        cand_dates = [str(x["d"])[:10] for x in (r_ad, r_ord) if x and x["d"]]
        if cand_dates:
            latest_data_pt = max(cand_dates)

    wk_def, _, _ = pt_week_bounds(latest_data_pt)
    mo_def, _, _ = pt_month_bounds(latest_data_pt)
    cur_wk_key, _, _ = pt_week_bounds(today_pt)
    cur_mo_key, _, _ = pt_month_bounds(today_pt)

    # Build period-aligned WEEKLY blocks (aligned to the exact weeks in the grid, keyed by report `period_key`)
    weeks_count = total_grid_days // 7
    wk_keys_ordered: list[tuple[str, str, str]] = []
    for wi in range(weeks_count):
        mon_d = grid_start + timedelta(days=wi * 7)
        wk_k, wk_s, wk_e = pt_week_bounds(mon_d.isoformat())
        wk_keys_ordered.append((wk_k, wk_s, wk_e))

    wk_key_list = [x[0] for x in wk_keys_ordered]
    wk_log_map: dict[str, dict[str, Any]] = {}
    if wk_key_list:
        ph_w = ",".join("?" * len(wk_key_list))
        for wr in con.execute(
            f"""
            SELECT period_key,
                   COUNT(*) AS cnt,
                   MAX(generated_date_pt) AS last_pt,
                   MAX(created_at) AS last_at,
                   MAX(COALESCE(ai_polished, 0)) AS ai_p
            FROM periodic_report_generation_logs
            WHERE user_id = ?
              AND trigger_mode = 'MANUAL'
              AND report_type = 'WEEKLY'
              AND period_key IN ({ph_w})
            GROUP BY period_key
            """,
            [user_id, *wk_key_list],
        ).fetchall():
            wk_log_map[str(wr["period_key"])] = dict(wr)
        existing_wk_rpts = {
            str(r["period_key"])
            for r in con.execute(
                f"SELECT period_key FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'WEEKLY' AND period_key IN ({ph_w})",
                [user_id, *wk_key_list],
            ).fetchall()
        }
    else:
        existing_wk_rpts = set()

    week_cells: list[dict[str, Any]] = []
    covered_weeks = 0
    weekly_period_gens = 0
    for wk_k, wk_s, wk_e in wk_keys_ordered:
        wm = wk_log_map.get(wk_k)
        cnt_w = int(wm["cnt"]) if wm else 0
        if cnt_w > 0:
            covered_weeks += 1
            weekly_period_gens += cnt_w
        short_w = wk_k.split("-W", 1)[1] if "-W" in wk_k else wk_k
        week_cells.append(
            {
                "period_key": wk_k,
                "short_label": f"W{short_w}",
                "start_pt": wk_s,
                "end_pt": wk_e,
                "range_label": f"{wk_s[5:]}~{wk_e[5:]}",
                "month_label": f"{int(wk_s[5:7])}月",
                "is_current": wk_k == cur_wk_key,
                "count": cnt_w,
                "has_report": wk_k in existing_wk_rpts,
                "level": _heatmap_level(cnt_w),
                "last_generated_pt": str(wm["last_pt"])[:10] if (wm and wm.get("last_pt")) else None,
                "last_at": str(wm["last_at"]) if (wm and wm.get("last_at")) else None,
            }
        )

    # Build period-aligned MONTHLY blocks (last 12 calendar months ending on current PT month)
    mo_keys_ordered: list[tuple[str, str, str, int, int]] = []
    cur_ym_idx = today_d.year * 12 + (today_d.month - 1)
    for offset in range(11, -1, -1):
        ym_idx = cur_ym_idx - offset
        yr_m, mo_m = divmod(ym_idx, 12)
        mo_m += 1
        mo_k, mo_s, mo_e = pt_month_bounds(f"{yr_m:04d}-{mo_m:02d}")
        mo_keys_ordered.append((mo_k, mo_s, mo_e, yr_m, mo_m))

    mo_key_list = [x[0] for x in mo_keys_ordered]
    mo_log_map: dict[str, dict[str, Any]] = {}
    ph_m = ",".join("?" * len(mo_key_list))
    for mr in con.execute(
        f"""
        SELECT period_key,
               COUNT(*) AS cnt,
               MAX(generated_date_pt) AS last_pt,
               MAX(created_at) AS last_at,
               MAX(COALESCE(ai_polished, 0)) AS ai_p
        FROM periodic_report_generation_logs
        WHERE user_id = ?
          AND trigger_mode = 'MANUAL'
          AND report_type = 'MONTHLY'
          AND period_key IN ({ph_m})
        GROUP BY period_key
        """,
        [user_id, *mo_key_list],
    ).fetchall():
        mo_log_map[str(mr["period_key"])] = dict(mr)
    existing_mo_rpts = {
        str(r["period_key"])
        for r in con.execute(
            f"SELECT period_key FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'MONTHLY' AND period_key IN ({ph_m})",
            [user_id, *mo_key_list],
        ).fetchall()
    }

    month_cells: list[dict[str, Any]] = []
    covered_months = 0
    monthly_period_gens = 0
    for mo_k, mo_s, mo_e, yr_m, mo_m in mo_keys_ordered:
        mm = mo_log_map.get(mo_k)
        cnt_m = int(mm["cnt"]) if mm else 0
        if cnt_m > 0:
            covered_months += 1
            monthly_period_gens += cnt_m
        # Partition calendar weeks belonging to this month via ISO-8601 Thursday ownership (always 4~5 disjoint weeks)
        ms_d = date.fromisoformat(mo_s)
        me_d = date.fromisoformat(mo_e)
        week_dots: list[dict[str, Any]] = []
        cur_th = ms_d + timedelta(days=(3 - ms_d.weekday()) % 7)
        while cur_th <= me_d:
            wk_k_m, wk_s_m, wk_e_m = pt_week_bounds(cur_th.isoformat())
            wk_mon_d = date.fromisoformat(wk_s_m)
            week_dots.append(
                {
                    "week_key": wk_k_m,
                    "short_label": f"W{wk_k_m.split('-W', 1)[1]}" if "-W" in wk_k_m else wk_k_m,
                    "start_pt": wk_s_m,
                    "end_pt": wk_e_m,
                    "range_label": f"{wk_s_m[5:]}~{wk_e_m[5:]}",
                    "is_current_week": wk_k_m == cur_wk_key,
                    "is_future": wk_mon_d > today_d,
                }
            )
            cur_th += timedelta(days=7)
        month_cells.append(
            {
                "period_key": mo_k,
                "short_label": f"{mo_m}月",
                "year_label": f"{yr_m}",
                "start_pt": mo_s,
                "end_pt": mo_e,
                "range_label": f"{mo_s[5:]}~{mo_e[5:]}",
                "is_current": mo_k == cur_mo_key,
                "count": cnt_m,
                "has_report": mo_k in existing_mo_rpts,
                "level": _heatmap_level(cnt_m),
                "week_dots": week_dots,
                "last_generated_pt": str(mm["last_pt"])[:10] if (mm and mm.get("last_pt")) else None,
                "last_at": str(mm["last_at"]) if (mm and mm.get("last_at")) else None,
            }
        )

    return {
        "timezone": "UTC-8",
        "start_date_pt": start_str,
        "end_date_pt": end_str,
        "today_pt": today_pt,
        "today_bjt": today_bjt,
        "weeks_count": weeks_count,
        "months_count": len(month_cells),
        "cells": cells,
        "week_cells": week_cells,
        "month_cells": month_cells,
        "summary": {
            "total_generations": daily_total + weekly_total + monthly_total,
            "active_days": active_days,
            "daily_total": daily_total,
            "weekly_total": weekly_total,
            "monthly_total": monthly_total,
            "covered_weeks": covered_weeks,
            "weekly_period_generations": weekly_period_gens,
            "covered_months": covered_months,
            "monthly_period_generations": monthly_period_gens,
        },
        "default_periods": {
            "daily": latest_data_pt,
            "weekly": wk_def,
            "monthly": mo_def,
        },
    }


def _query_period_summary_scalar(
    con: sqlite3.Connection,
    *,
    user_id: str,
    site_ids: list[str],
    start_pt: str,
    end_pt: str,
) -> dict[str, Any]:
    """Compact deterministic scalar summary for a comparison baseline window `[start_pt, end_pt]`."""
    if not site_ids or start_pt > end_pt:
        return {
            "start_date_pt": start_pt,
            "end_date_pt": end_pt,
            "spend_usd": 0.0,
            "impressions": 0,
            "cpm_usd": None,
            "clicks": 0,
            "ctr_pct": None,
            "lpv": 0,
            "adds_to_cart": 0,
            "checkouts_initiated": 0,
            "paid_orders_cnt": 0,
            "paid_revenue_usd": 0.0,
            "avg_paid_cpa_usd": None,
            "rough_roi": None,
        }
    ph = ",".join("?" * len(site_ids))
    ar = con.execute(
        f"""
        SELECT COALESCE(SUM(spend_usd), 0) AS sp,
               COALESCE(SUM(impressions), 0) AS impr,
               COALESCE(SUM(link_clicks), 0) AS lc,
               COALESCE(SUM(outbound_clicks), 0) AS oc,
               COALESCE(SUM(landing_page_views), 0) AS lpv,
               COALESCE(SUM(adds_to_cart), 0) AS atc,
               COALESCE(SUM(checkouts_initiated), 0) AS ic,
               COUNT(DISTINCT COALESCE(settlement_date_pt, report_end_date)) AS active_days
        FROM v_ad_canonical_latest
        WHERE (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, report_end_date) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchone()
    orr = con.execute(
        f"""
        SELECT COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid_n,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN gross_paid_usd ELSE 0 END), 0) AS rev
        FROM unified_orders
        WHERE is_internal_test = 0
          AND (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchone()
    sp = round(float(ar["sp"] or 0.0), 2)
    impr = int(ar["impr"] or 0)
    oc = int(ar["oc"] or 0)
    lc = int(ar["lc"] or 0)
    eff_clicks = oc if oc > 0 else lc
    paid_n = int(orr["paid_n"] or 0)
    rev = round(float(orr["rev"] or 0.0), 2)
    return {
        "start_date_pt": start_pt,
        "end_date_pt": end_pt,
        "active_days": int(ar["active_days"] or 0),
        "spend_usd": sp,
        "impressions": impr,
        "cpm_usd": round(sp * 1000.0 / impr, 2) if impr > 0 else None,
        "clicks": eff_clicks,
        "ctr_pct": round(eff_clicks * 100.0 / impr, 2) if impr > 0 else None,
        "lpv": int(ar["lpv"] or 0),
        "adds_to_cart": int(ar["atc"] or 0),
        "checkouts_initiated": int(ar["ic"] or 0),
        "paid_orders_cnt": paid_n,
        "paid_revenue_usd": rev,
        "avg_paid_cpa_usd": round(sp / paid_n, 2) if (paid_n > 0 and sp > 0) else None,
        "rough_roi": round(rev / sp, 2) if sp > 0 else None,
    }


def _query_daily_series(
    con: sqlite3.Connection,
    *,
    user_id: str,
    site_ids: list[str],
    start_pt: str,
    end_pt: str,
) -> list[dict[str, Any]]:
    """Deterministic day-by-day series across `[start_pt, end_pt]` directly from SQL (never skips days without daily reports)."""
    if not site_ids:
        return []
    ph = ",".join("?" * len(site_ids))
    ad_by_day: dict[str, dict[str, Any]] = {}
    for r in con.execute(
        f"""
        SELECT COALESCE(settlement_date_pt, report_end_date) AS d,
               COALESCE(SUM(spend_usd), 0) AS sp,
               COALESCE(SUM(impressions), 0) AS impr,
               COALESCE(SUM(link_clicks), 0) AS lc,
               COALESCE(SUM(outbound_clicks), 0) AS oc,
               COALESCE(SUM(landing_page_views), 0) AS lpv,
               COALESCE(SUM(adds_to_cart), 0) AS atc,
               COALESCE(SUM(checkouts_initiated), 0) AS ic
        FROM v_ad_canonical_latest
        WHERE (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, report_end_date) BETWEEN ? AND ?
        GROUP BY d ORDER BY d ASC
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchall():
        if r["d"]:
            ad_by_day[str(r["d"])[:10]] = dict(r)

    ord_by_day: dict[str, dict[str, Any]] = {}
    for r in con.execute(
        f"""
        SELECT COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) AS d,
               COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid_n,
               COUNT(DISTINCT customer_hash) AS chk_u,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN gross_paid_usd ELSE 0 END), 0) AS rev
        FROM unified_orders
        WHERE is_internal_test = 0
          AND (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        GROUP BY d ORDER BY d ASC
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchall():
        if r["d"]:
            ord_by_day[str(r["d"])[:10]] = dict(r)

    s_d = date.fromisoformat(start_pt)
    e_d = date.fromisoformat(end_pt)
    today_d = date.fromisoformat(today_pt_str())
    cap_d = min(e_d, today_d) if s_d <= today_d else e_d
    series: list[dict[str, Any]] = []
    cur = s_d
    while cur <= cap_d:
        ds = cur.isoformat()
        a = ad_by_day.get(ds) or {}
        o = ord_by_day.get(ds) or {}
        sp = round(float(a.get("sp") or 0.0), 2)
        oc = int(a.get("oc") or 0)
        lc = int(a.get("lc") or 0)
        eff_c = oc if oc > 0 else lc
        paid_n = int(o.get("paid_n") or 0)
        rev = round(float(o.get("rev") or 0.0), 2)
        series.append(
            {
                "date_pt": ds,
                "spend_usd": sp,
                "impressions": int(a.get("impr") or 0),
                "clicks": eff_c,
                "lpv": int(a.get("lpv") or 0),
                "adds_to_cart": int(a.get("atc") or 0),
                "checkouts_initiated": int(a.get("ic") or 0),
                "store_checkout_users": int(o.get("chk_u") or 0),
                "paid_orders_cnt": paid_n,
                "paid_revenue_usd": rev,
            }
        )
        cur += timedelta(days=1)
    return series


def _build_weekly_rollups_from_daily(daily_series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministic Map-Reduce: compress a month's daily series into 4~5 calendar-week structured rollups."""
    buckets: dict[str, dict[str, Any]] = {}
    for row in daily_series:
        ds = str(row["date_pt"])
        wk_key, wk_s, wk_e = pt_week_bounds(ds)
        b = buckets.setdefault(
            wk_key,
            {
                "week_key": wk_key,
                "start_pt": ds,
                "end_pt": ds,
                "days_covered": 0,
                "spend_usd": 0.0,
                "impressions": 0,
                "clicks": 0,
                "lpv": 0,
                "adds_to_cart": 0,
                "checkouts_initiated": 0,
                "paid_orders_cnt": 0,
                "paid_revenue_usd": 0.0,
            },
        )
        b["start_pt"] = min(b["start_pt"], ds)
        b["end_pt"] = max(b["end_pt"], ds)
        b["days_covered"] += 1
        b["spend_usd"] = round(b["spend_usd"] + float(row["spend_usd"]), 2)
        b["impressions"] += int(row["impressions"])
        b["clicks"] += int(row["clicks"])
        b["lpv"] += int(row["lpv"])
        b["adds_to_cart"] += int(row["adds_to_cart"])
        b["checkouts_initiated"] += int(row["checkouts_initiated"])
        b["paid_orders_cnt"] += int(row["paid_orders_cnt"])
        b["paid_revenue_usd"] = round(b["paid_revenue_usd"] + float(row["paid_revenue_usd"]), 2)

    out: list[dict[str, Any]] = []
    for wk_key in sorted(buckets.keys()):
        b = buckets[wk_key]
        sp = b["spend_usd"]
        impr = b["impressions"]
        paid_n = b["paid_orders_cnt"]
        b["cpm_usd"] = round(sp * 1000.0 / impr, 2) if impr > 0 else None
        b["ctr_pct"] = round(b["clicks"] * 100.0 / impr, 2) if impr > 0 else None
        b["avg_paid_cpa_usd"] = round(sp / paid_n, 2) if (paid_n > 0 and sp > 0) else None
        b["rough_roi"] = round(b["paid_revenue_usd"] / sp, 2) if sp > 0 else None
        out.append(b)
    return out


def _query_country_breakdown(
    con: sqlite3.Connection,
    *,
    user_id: str,
    site_ids: list[str],
    start_pt: str,
    end_pt: str,
) -> list[dict[str, Any]]:
    if not site_ids:
        return []
    ph = ",".join("?" * len(site_ids))
    ad_rows = con.execute(
        f"""
        SELECT COALESCE(NULLIF(TRIM(UPPER(country_code)), ''), 'US') AS cc,
               COALESCE(SUM(spend_usd), 0) AS sp,
               COALESCE(SUM(impressions), 0) AS impr,
               COALESCE(SUM(link_clicks), 0) AS lc,
               COALESCE(SUM(outbound_clicks), 0) AS oc,
               COALESCE(SUM(landing_page_views), 0) AS lpv,
               COALESCE(SUM(adds_to_cart), 0) AS atc,
               COALESCE(SUM(checkouts_initiated), 0) AS ic
        FROM v_ad_canonical_latest
        WHERE (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, report_end_date) BETWEEN ? AND ?
        GROUP BY cc
        ORDER BY sp DESC
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchall()
    ord_map: dict[str, dict[str, Any]] = {}
    for r in con.execute(
        f"""
        SELECT COALESCE(NULLIF(TRIM(UPPER(country_code)), ''), 'US') AS cc,
               COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid_n,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN gross_paid_usd ELSE 0 END), 0) AS rev
        FROM unified_orders
        WHERE is_internal_test = 0
          AND (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        GROUP BY cc
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchall():
        ord_map[str(r["cc"])] = dict(r)

    out: list[dict[str, Any]] = []
    seen_cc: set[str] = set()
    for r in ad_rows:
        cc = str(r["cc"])
        seen_cc.add(cc)
        sp = round(float(r["sp"] or 0.0), 2)
        impr = int(r["impr"] or 0)
        oc = int(r["oc"] or 0)
        lc = int(r["lc"] or 0)
        eff_c = oc if oc > 0 else lc
        lpv = int(r["lpv"] or 0)
        om = ord_map.get(cc) or {}
        paid_n = int(om.get("paid_n") or 0)
        rev = round(float(om.get("rev") or 0.0), 2)
        out.append(
            {
                "country_code": cc,
                "spend_usd": sp,
                "impressions": impr,
                "cpm_usd": round(sp * 1000.0 / impr, 2) if impr > 0 else None,
                "clicks": eff_c,
                "ctr_pct": round(eff_c * 100.0 / impr, 2) if impr > 0 else None,
                "lpv": lpv,
                "open_rate_pct": min(100.0, round(lpv * 100.0 / eff_c, 1)) if eff_c > 0 else None,
                "adds_to_cart": int(r["atc"] or 0),
                "checkouts_initiated": int(r["ic"] or 0),
                "paid_orders_cnt": paid_n,
                "paid_revenue_usd": rev,
            }
        )
    for cc, om in ord_map.items():
        if cc not in seen_cc and int(om.get("paid_n") or 0) > 0:
            out.append(
                {
                    "country_code": cc,
                    "spend_usd": 0.0,
                    "impressions": 0,
                    "cpm_usd": None,
                    "clicks": 0,
                    "ctr_pct": None,
                    "lpv": 0,
                    "open_rate_pct": None,
                    "adds_to_cart": 0,
                    "checkouts_initiated": 0,
                    "paid_orders_cnt": int(om["paid_n"]),
                    "paid_revenue_usd": round(float(om["rev"] or 0.0), 2),
                }
            )
    return out[:6]


def _query_top_skus(
    con: sqlite3.Connection,
    *,
    user_id: str,
    site_ids: list[str],
    start_pt: str,
    end_pt: str,
) -> list[dict[str, Any]]:
    if not site_ids:
        return []
    ph = ",".join("?" * len(site_ids))
    rows = con.execute(
        f"""
        SELECT payment_status, items_json
        FROM unified_orders
        WHERE is_internal_test = 0
          AND (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchall()
    sku_agg: dict[str, dict[str, int]] = {}
    for r in rows:
        is_paid = str(r["payment_status"] or "").upper() == "PAID"
        try:
            items = json.loads(r["items_json"] or "[]")
        except ValueError:
            items = []
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            code = str(it.get("sku") or it.get("sku_code") or it.get("name") or "").strip().upper()
            if not code:
                continue
            qty = max(1, int(it.get("qty") or it.get("quantity") or 1))
            b = sku_agg.setdefault(code, {"paid_qty": 0, "checkout_hits": 0})
            b["checkout_hits"] += 1
            if is_paid:
                b["paid_qty"] += qty
    ranked = sorted(sku_agg.items(), key=lambda kv: (kv[1]["paid_qty"], kv[1]["checkout_hits"]), reverse=True)[:5]
    return [{"sku": k, **v} for k, v in ranked]


def _query_visitor_and_voc_summary(
    con: sqlite3.Connection,
    *,
    user_id: str,
    site_ids: list[str],
    start_pt: str,
    end_pt: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], int, list[str]]:
    """Aggregate store clean visitors (zero grades/scores), recent WhatsApp VoC, lab count, and review topics."""
    if not site_ids:
        return {"total_clean_visits": 0}, [], 0, []
    ph = ",".join("?" * len(site_ids))
    from ..engines.evidence_builder import resolve_creative_visitor_stats

    uni_v = resolve_creative_visitor_stats(con, site_ids=site_ids, start_date_pt=start_pt, end_date_pt=end_pt)
    if not uni_v:
        uni_v = resolve_creative_visitor_stats(con, site_ids=site_ids)
    sv = uni_v.get("__SITE_TOTAL__") or {}
    tot_v = int(sv.get("valid_visitors_n") or sv.get("visitors_n") or 0)
    visitor_summary: dict[str, Any] = {"total_clean_visits": tot_v}
    if tot_v > 0:
        deep_pct = float(sv.get("deep_browse_pct") or 0.0)
        mp_v = int(round(tot_v * deep_pct / 100.0))
        visitor_summary.update(
            {
                "multi_page_visits": mp_v,
                "multi_page_share_pct": round(deep_pct, 1),
                "cart_or_deeper_visits": int(sv.get("cart_or_deeper_n") or 0),
                "checkout_stage_visits": int(sv.get("checkout_stage_n") or 0),
                "mobile_share_pct": round(float(sv.get("mobile_share_pct") or 0.0), 1),
                "flagship_ios_pct": round(float(sv.get("flagship_ios_pct") or 0.0), 1),
                "source_mode": sv.get("source_mode") or "UNIFIED_BRIDGE_15D",
            }
        )

    # Convert UTC-8 settlement date bounds `[start_pt, end_pt]` into exact UTC ISO bounds
    # (`start_pt 00:00:00-08:00` = `start_pt T08:00:00Z`, `end_pt 23:59:59-08:00` = `(end_pt+1d) T07:59:59Z`)
    from datetime import date as _date, timedelta as _td

    try:
        _utc_lo = f"{start_pt[:10]}T08:00:00Z"
        _utc_hi = f"{(_date.fromisoformat(end_pt[:10]) + _td(days=1)).isoformat()}T07:59:59Z"
    except ValueError:
        _utc_lo = f"{start_pt[:10]}T00:00:00Z"
        _utc_hi = f"{end_pt[:10]}T23:59:59Z"

    voc_rows = con.execute(
        f"""
        SELECT objection_category, customer_raw_quote, winning_rebuttal_text
        FROM whatsapp_voc_insights
        WHERE (site_id IN ({ph}) OR site_id IS NULL)
          AND created_at >= ? AND created_at <= ?
        ORDER BY voc_id DESC LIMIT 5
        """,
        [*site_ids, _utc_lo, _utc_hi],
    ).fetchall()
    voc_list = [
        {
            "category": str(r["objection_category"] or ""),
            "quote": str(r["customer_raw_quote"] or "")[:120],
            "rebuttal": str(r["winning_rebuttal_text"] or "")[:100],
        }
        for r in voc_rows
        if r["customer_raw_quote"]
    ]

    lab_cnt = int(
        con.execute(
            """
            SELECT COUNT(*) AS n FROM creative_lab_analyses
            WHERE user_id = ? AND created_at >= ? AND created_at <= ?
            """,
            (user_id, _utc_lo, _utc_hi),
        ).fetchone()["n"]
        or 0
    )

    rev_rows = con.execute(
        """
        SELECT title_cn FROM ai_review_sessions
        WHERE user_id = ? AND updated_at >= ? AND updated_at <= ?
        ORDER BY updated_at DESC LIMIT 4
        """,
        (user_id, _utc_lo, _utc_hi),
    ).fetchall()
    rev_topics = [str(r["title_cn"])[:60] for r in rev_rows if r["title_cn"]]
    return visitor_summary, voc_list, lab_cnt, rev_topics


def _query_sql_truth_window(
    reg: DynamicRegistry,
    *,
    user_id: str,
    site_ids: list[str],
    start_pt: str,
    end_pt: str,
) -> dict[str, Any]:
    """Stream A: Deterministic SQL re-aggregation across `[start_pt, end_pt]` in PT."""
    con = reg.con
    if not site_ids:
        return {
            "start_date_pt": start_pt,
            "end_date_pt": end_pt,
            "spend_usd": 0.0,
            "operable_spend_usd": 0.0,
            "dead_sunk_spend_usd": 0.0,
            "impressions": 0,
            "cpm_usd": None,
            "link_clicks": 0,
            "outbound_clicks": 0,
            "ctr_pct": None,
            "cpc_usd": None,
            "landing_page_views": 0,
            "click_to_visit_pct": None,
            "adds_to_cart": 0,
            "meta_checkouts_initiated": 0,
            "meta_purchases": 0,
            "avg_frequency": None,
            "wild_unregistered_cnt": 0,
            "paid_orders_cnt": 0,
            "paid_revenue_usd": 0.0,
            "store_revenue_usd": 0.0,
            "wa_revenue_usd": 0.0,
            "checkout_users_cnt": 0,
            "wa_qualified_leads_cnt": 0,
            "qualified_intent_cnt": 0,
            "avg_paid_cpa_usd": None,
            "net_roi": None,
            "rough_roi": None,
            "acct_net_profit_usd": 0.0,
            "new_creatives_cnt": 0,
            "lab_analyses_cnt": 0,
            "winning_creatives_cnt": 0,
            "top_creatives": [],
            "weak_creatives": [],
            "active_creatives": [],
            "country_breakdown": [],
            "top_skus": [],
            "visitor_quality_summary": {"total_clean_visits": 0},
            "voc_highlights": [],
            "review_topics": [],
            "operable_stop_ads": [],
            "dead_account_resurrections": [],
            "cashier_bottleneck_alerts": [],
            "bridge_alerts": {},
            "creative_verdicts": {},
        }

    ph = ",".join("?" * len(site_ids))
    ad_row = con.execute(
        f"""
        SELECT COALESCE(SUM(v.spend_usd), 0) AS sp,
               COALESCE(SUM(CASE
                   WHEN COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
                    AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
                   THEN v.spend_usd ELSE 0 END), 0) AS operable_sp,
               COALESCE(SUM(CASE
                   WHEN COALESCE(l.account_status, 'ACTIVE') NOT IN ('ACTIVE', 'PAUSED_OPERABLE')
                     OR COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) NOT IN ('ACTIVE', 'WARMING')
                   THEN v.spend_usd ELSE 0 END), 0) AS dead_sp,
               COALESCE(SUM(v.impressions), 0) AS impr,
               COALESCE(SUM(v.link_clicks), 0) AS clicks,
               COALESCE(SUM(v.outbound_clicks), 0) AS out_clicks,
               COALESCE(SUM(v.adds_to_cart), 0) AS atc,
               COALESCE(SUM(v.checkouts_initiated), 0) AS meta_ic,
               COALESCE(SUM(v.fb_purchases), 0) AS meta_purch,
               AVG(CASE WHEN COALESCE(v.frequency, 0) > 0 THEN v.frequency END) AS avg_freq,
               COALESCE(SUM(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR v.landing_page_views > 0 THEN v.link_clicks ELSE 0 END), 0) AS probe_clicks,
               COALESCE(SUM(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR v.landing_page_views > 0 THEN v.outbound_clicks ELSE 0 END), 0) AS probe_out_clicks,
               COALESCE(SUM(CASE WHEN COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED' OR v.landing_page_views > 0 THEN v.landing_page_views ELSE 0 END), 0) AS lpv,
               SUM(CASE
                   WHEN v.is_unregistered_wild = 1
                    AND COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
                    AND COALESCE(l.account_status, 'ACTIVE') IN ('ACTIVE', 'PAUSED_OPERABLE')
                    AND COALESCE(s.site_status, CASE WHEN COALESCE(s.is_active, 1) = 0 THEN 'RETIRED_LEGACY' ELSE 'ACTIVE' END) IN ('ACTIVE', 'WARMING')
                   THEN 1 ELSE 0 END) AS wild_cnt
        FROM v_ad_canonical_latest v
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
        LEFT JOIN sites s ON s.site_id = v.site_id
        WHERE (v.user_id_at_time = ? OR v.site_id IN ({ph}))
          AND COALESCE(v.settlement_date_pt, v.report_end_date) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchone()

    ord_row = con.execute(
        f"""
        SELECT COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid_n,
               COUNT(DISTINCT customer_hash) AS chk_users,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN gross_paid_usd ELSE 0 END), 0) AS total_rev,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' AND order_source IN ('STORE_1ST','STORE_REPEAT') THEN gross_paid_usd ELSE 0 END), 0) AS store_rev,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' AND order_source IN ('WHATSAPP_RESCUE','WHATSAPP_REPEAT') THEN gross_paid_usd ELSE 0 END), 0) AS wa_rev,
               COALESCE(SUM(CASE WHEN payment_status = 'PAID' THEN acct_net_profit_usd ELSE 0 END), 0) AS acct_profit
        FROM unified_orders
        WHERE is_internal_test = 0
          AND (user_id_at_time = ? OR site_id IN ({ph}))
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        [user_id, *site_ids, start_pt, end_pt],
    ).fetchone()

    cr_perf = con.execute(
        f"""
        SELECT v.global_cr_id,
               MAX(v.ad_name) AS ad_name,
               MAX(COALESCE(NULLIF(TRIM(UPPER(v.country_code)), ''), 'US')) AS country_code,
               SUM(v.spend_usd) AS sp,
               SUM(v.impressions) AS impr,
               SUM(v.link_clicks) AS clicks,
               SUM(v.outbound_clicks) AS out_clicks,
               SUM(v.landing_page_views) AS lpv,
               SUM(v.adds_to_cart) AS atc,
               SUM(v.checkouts_initiated) AS meta_ic,
               SUM(v.fb_purchases) AS meta_purch,
               (SELECT COUNT(*) FROM unified_orders o
                WHERE o.attributed_cr_id = v.global_cr_id AND o.is_internal_test = 0 AND o.payment_status = 'PAID'
                  AND COALESCE(o.settlement_date_pt, substr(o.created_at_gmt,1,10)) BETWEEN ? AND ?) AS paid_n,
               (SELECT COUNT(DISTINCT o.customer_hash) FROM unified_orders o
                WHERE o.attributed_cr_id = v.global_cr_id AND o.is_internal_test = 0
                  AND COALESCE(o.settlement_date_pt, substr(o.created_at_gmt,1,10)) BETWEEN ? AND ?) AS chk_n
        FROM v_ad_canonical_latest v
        WHERE v.global_cr_id IS NOT NULL
          AND (v.user_id_at_time = ? OR v.site_id IN ({ph}))
          AND COALESCE(v.settlement_date_pt, v.report_end_date) BETWEEN ? AND ?
        GROUP BY v.global_cr_id
        ORDER BY paid_n DESC, sp DESC
        """,
        [start_pt, end_pt, start_pt, end_pt, user_id, *site_ids, start_pt, end_pt],
    ).fetchall()

    from datetime import date as _date2, timedelta as _td2

    try:
        _cr_utc_lo = f"{start_pt[:10]}T08:00:00Z"
        _cr_utc_hi = f"{(_date2.fromisoformat(end_pt[:10]) + _td2(days=1)).isoformat()}T07:59:59Z"
    except ValueError:
        _cr_utc_lo = f"{start_pt[:10]}T00:00:00Z"
        _cr_utc_hi = f"{end_pt[:10]}T23:59:59Z"

    new_cr_cnt = int(
        con.execute(
            """
            SELECT COUNT(*) AS n FROM creatives_vault
            WHERE created_by_user_id = ? AND created_at >= ? AND created_at <= ?
            """,
            (user_id, _cr_utc_lo, _cr_utc_hi),
        ).fetchone()["n"]
        or 0
    )
    from ..engines.horse_race_engine import evaluate_running_ads_unified, load_site_bridge_alerts

    wa_row = con.execute(
        f"""
        SELECT COALESCE(SUM(COALESCE(qualified_leads_cnt, 1)), 0) AS wa_leads
        FROM whatsapp_inquiries_ledger
        WHERE site_id IN ({ph}) AND is_qualified_wholesale = 1
          AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) BETWEEN ? AND ?
        """,
        [*site_ids, start_pt, end_pt],
    ).fetchone()
    ueval = evaluate_running_ads_unified(reg, site_ids=site_ids, viewer_role="BUYER")
    cr_by_id = ueval["creatives_by_id"]

    winners_cnt = sum(
        1
        for c in cr_by_id.values()
        if c["verdict_code"] in ("CHAMPION_PROMOTE", "MAIN_SERVING") and int(c.get("paid_orders_cnt") or 0) > 0
    )

    spend = round(float(ad_row["sp"] or 0.0), 2)
    operable_spend = round(float(ad_row["operable_sp"] or 0.0), 2)
    dead_spend = round(float(ad_row["dead_sp"] or 0.0), 2)
    impr = int(ad_row["impr"] or 0)
    clicks = int(ad_row["clicks"] or 0)
    out_clicks = int(ad_row["out_clicks"] or 0)
    eff_clicks = out_clicks if out_clicks > 0 else clicks
    probe_clicks = int(ad_row["probe_out_clicks"] or 0) or int(ad_row["probe_clicks"] or 0)
    raw_lpv = int(ad_row["lpv"] or 0)
    clean_lpv = min(probe_clicks, raw_lpv) if probe_clicks > 0 else (raw_lpv if raw_lpv > 0 else None)
    visit_pct: float | None = min(100.0, round(int(clean_lpv or 0) * 100.0 / probe_clicks, 1)) if probe_clicks > 0 else None
    atc_cnt = int(ad_row["atc"] or 0)
    meta_ic_cnt = int(ad_row["meta_ic"] or 0)
    meta_purch_cnt = int(ad_row["meta_purch"] or 0)
    avg_freq = round(float(ad_row["avg_freq"]), 2) if ad_row["avg_freq"] is not None else None
    cpm_usd = round(spend * 1000.0 / impr, 2) if impr > 0 else None
    ctr_pct = round(eff_clicks * 100.0 / impr, 2) if impr > 0 else None
    cpc_usd = round(spend / eff_clicks, 2) if eff_clicks > 0 else None

    paid_n = int(ord_row["paid_n"] or 0)
    chk_users = int(ord_row["chk_users"] or 0)
    wa_leads = int((wa_row["wa_leads"] if wa_row else 0) or 0)
    total_rev = round(float(ord_row["total_rev"] or 0.0), 2)
    avg_cpa = round(spend / paid_n, 2) if (paid_n > 0 and spend > 0.0) else None
    net_roi = round(total_rev / spend, 2) if spend > 0.0 else None

    enriched_crs: list[dict[str, Any]] = []
    active_creatives: list[dict[str, Any]] = []
    for r in cr_perf:
        d = dict(r)
        cid = str(d["global_cr_id"])
        hr = cr_by_id.get(cid)
        p_sp = round(float(d.get("sp") or 0.0), 2)
        p_impr = int(d.get("impr") or 0)
        p_oc = int(d.get("out_clicks") or 0)
        p_lc = int(d.get("clicks") or 0)
        p_eff_c = p_oc if p_oc > 0 else p_lc
        p_lpv = int(d.get("lpv") or 0)
        p_atc = int(d.get("atc") or 0)
        p_ic = int(d.get("meta_ic") or 0)
        p_paid = int(d.get("paid_n") or 0)
        p_chk = int(d.get("chk_n") or 0)

        if hr:
            d["verdict_code"] = hr["verdict_code"]
            d["verdict_badge_cn"] = hr["verdict_badge_cn"]
            d["cpqi_usd"] = hr["cpqi_usd"]
            d["qualified_intent_cnt"] = hr["qualified_intent_cnt"]
            d["action_code"] = hr["unified_action_code"]
            d["action_label_cn"] = hr["unified_action_label_cn"]
            d["is_operable"] = bool(hr.get("is_operable", True))
            d["ad_account_id"] = hr.get("ad_account_id")
            d["site_id"] = hr.get("site_id")
            d["attribution_mode"] = hr.get("attribution_mode", "BOUND_VERIFIED")
            cum_spend = round(float(hr.get("spend_usd") or p_sp), 2)
            cum_paid = int(hr.get("paid_orders_cnt") or p_paid)
            hours_run = hr.get("hours_since_launch")
            if hours_run is None:
                m_h = re.search(r"\((\d+)h\)", str(hr.get("verdict_badge_cn") or ""))
                hours_run = int(m_h.group(1)) if m_h else None
            in_48h = hr["verdict_code"] == "PROTECTED_48H" or (hours_run is not None and float(hours_run) < 48.0)
        else:
            d["verdict_code"] = "PROTECTED_48H"
            d["verdict_badge_cn"] = "🛡️ 保护期观察中"
            d["cpqi_usd"] = None
            d["qualified_intent_cnt"] = p_chk
            d["action_code"] = "PROTECTED_OBSERVE"
            d["action_label_cn"] = "🛡️ 保护期观察中"
            d["is_operable"] = True
            d["ad_account_id"] = None
            d["site_id"] = site_ids[0] if site_ids else None
            d["attribution_mode"] = "BOUND_VERIFIED"
            cum_spend = p_sp
            cum_paid = p_paid
            hours_run = None
            in_48h = True
        enriched_crs.append(d)

        is_stopped_cr = bool(hr and (hr.get("is_delivery_stopped") or hr.get("verdict_code") == "ALREADY_STOPPED"))
        # Clean strictly separated period vs cumulative payload for LLM consumption
        active_creatives.append(
            {
                "creative_code": cid,
                "ad_name": str(d.get("ad_name") or cid)[:60],
                "country_code": str(d.get("country_code") or "US"),
                "is_operable_account": bool(d["is_operable"]),
                "is_delivery_stopped": is_stopped_cr,
                "delivery_status": "PAUSED" if is_stopped_cr else "ACTIVE",
                "period_metrics": {
                    "spend_usd": p_sp,
                    "impressions": p_impr,
                    "cpm_usd": round(p_sp * 1000.0 / p_impr, 2) if p_impr > 0 else None,
                    "clicks": p_eff_c,
                    "ctr_pct": round(p_eff_c * 100.0 / p_impr, 2) if p_impr > 0 else None,
                    "lpv": p_lpv,
                    "adds_to_cart": p_atc,
                    "meta_checkouts": p_ic,
                    "store_checkouts": p_chk,
                    "paid_orders": p_paid,
                },
                "cumulative_status": {
                    "in_48h_protection": bool(in_48h and not is_stopped_cr),
                    "is_delivery_stopped": is_stopped_cr,
                    "hours_running": hours_run,
                    "cumulative_spend_usd": cum_spend,
                    "cumulative_paid_orders": cum_paid,
                    "has_real_paid_orders": bool(p_paid > 0 or cum_paid > 0),
                    "status_label_cn": (
                        "⏹️ 已关停·留底复盘（严禁重复建议关停）"
                        if is_stopped_cr
                        else (
                            "🛡️ 48h保护期观察中"
                            if in_48h
                            else (
                                str(d["verdict_badge_cn"])
                                if (p_paid > 0 or cum_paid > 0 or d["verdict_code"] != "CHAMPION_PROMOTE")
                                else "有早期意向信号（尚未出实付单，严禁称爆款或盲目加预算）"
                            )
                        )
                    ),
                },
            }
        )

    # Top creatives MUST have real paid orders to qualify as proven winners (never mislabel 0-order ads!)
    top_crs = [d for d in enriched_crs if int(d.get("paid_n") or 0) > 0][:3]
    weak_crs = [
        d for d in enriched_crs
        if d["verdict_code"] in ("FALSIFIED_STOP", "EARLY_LOW_CTR_FUSE") and d.get("is_operable", True)
    ][:3]
    operable_stop_ads = [a for a in (ueval.get("operable_ads") or []) if a.get("action_code") == "STOP_NOW"][:3]
    dead_resurrections = list(ueval.get("dead_account_resurrections") or [])[:4]
    cashier_bottlenecks = [
        {
            "global_cr_id": cid,
            "site_id": c.get("site_id"),
            **c["cashier_diagnosis"],
        }
        for cid, c in cr_by_id.items()
        if isinstance(c.get("cashier_diagnosis"), dict)
        and not c.get("is_delivery_stopped")
        and c.get("verdict_code") != "ALREADY_STOPPED"
    ]
    bridge_alerts = load_site_bridge_alerts(con, site_ids)
    creative_verdicts = {
        d["global_cr_id"]: {
            "verdict_code": d["verdict_code"],
            "verdict_badge_cn": d["verdict_badge_cn"],
            "cpqi_usd": d["cpqi_usd"],
            "spend_usd": round(float(d["sp"] or 0.0), 2),
            "qualified_intent_cnt": d["qualified_intent_cnt"],
            "paid_orders_cnt": int(d["paid_n"] or 0),
            "action_code": d["action_code"],
            "action_label_cn": d["action_label_cn"],
            "is_operable": d["is_operable"],
            "attribution_mode": d["attribution_mode"],
        }
        for d in enriched_crs
    }

    country_breakdown = _query_country_breakdown(con, user_id=user_id, site_ids=site_ids, start_pt=start_pt, end_pt=end_pt)
    top_skus = _query_top_skus(con, user_id=user_id, site_ids=site_ids, start_pt=start_pt, end_pt=end_pt)
    visitor_summary, voc_highlights, lab_cnt, rev_topics = _query_visitor_and_voc_summary(
        con, user_id=user_id, site_ids=site_ids, start_pt=start_pt, end_pt=end_pt
    )

    return {
        "start_date_pt": start_pt,
        "end_date_pt": end_pt,
        "spend_usd": spend,
        "operable_spend_usd": operable_spend,
        "dead_sunk_spend_usd": dead_spend,
        "impressions": impr,
        "cpm_usd": cpm_usd,
        "link_clicks": clicks,
        "outbound_clicks": out_clicks,
        "ctr_pct": ctr_pct,
        "cpc_usd": cpc_usd,
        "landing_page_views": clean_lpv,
        "click_to_visit_pct": visit_pct,
        "adds_to_cart": atc_cnt,
        "meta_checkouts_initiated": meta_ic_cnt,
        "meta_purchases": meta_purch_cnt,
        "avg_frequency": avg_freq,
        "wild_unregistered_cnt": int(ad_row["wild_cnt"] or 0),
        "paid_orders_cnt": paid_n,
        "checkout_users_cnt": chk_users,
        "wa_qualified_leads_cnt": wa_leads,
        "qualified_intent_cnt": chk_users + wa_leads,
        "paid_revenue_usd": total_rev,
        "store_revenue_usd": round(float(ord_row["store_rev"] or 0.0), 2),
        "wa_revenue_usd": round(float(ord_row["wa_rev"] or 0.0), 2),
        "acct_net_profit_usd": round(float(ord_row["acct_profit"] or 0.0), 2),
        "avg_paid_cpa_usd": avg_cpa,
        "net_roi": net_roi,
        "rough_roi": net_roi,
        "new_creatives_cnt": new_cr_cnt,
        "lab_analyses_cnt": lab_cnt,
        "winning_creatives_cnt": winners_cnt,
        "top_creatives": top_crs,
        "weak_creatives": weak_crs,
        "active_creatives": active_creatives[:12],
        "country_breakdown": country_breakdown,
        "top_skus": top_skus,
        "visitor_quality_summary": visitor_summary,
        "voc_highlights": voc_highlights,
        "review_topics": rev_topics,
        "operable_stop_ads": [
            {
                "ad_account_id": a.get("ad_account_id"),
                "site_id": a.get("site_id"),
                "ad_id": a.get("ad_id"),
                "ad_name": a.get("ad_name"),
                "global_cr_id": a.get("global_cr_id"),
                "spend_usd": a.get("spend_usd"),
            }
            for a in operable_stop_ads
        ],
        "dead_account_resurrections": dead_resurrections,
        "cashier_bottleneck_alerts": cashier_bottlenecks,
        "bridge_alerts": bridge_alerts,
        "creative_verdicts": creative_verdicts,
    }


def _sanitize_buyer_report_markdown(text: str) -> str:
    """Ensure BUYER-visible periodic reports never display `保本线`, profit/COGS figures, or A/B/S/C grade jargon."""
    if not text:
        return text
    cleaned = text.replace("保本线", "预警线")
    cleaned = re.sub(
        r"[，,]\s*(?:当前)?(?:账面)?(?:净)?(?:毛利|净利润|利润|货值成本|COGS)\s*(?:约|为)?\s*`?\$?-?[0-9][0-9,]*(?:\.[0-9]+)?`?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(?:当前)?(?:账面)?(?:净)?(?:毛利|净利润|货值成本|COGS)\s*(?:约|为)?\s*`?\$?-?[0-9][0-9,]*(?:\.[0-9]+)?`?",
        "（仅展示销售额与粗放 ROI）",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = cleaned.replace("净 ROI", "粗放 ROI").replace("净ROI", "粗放 ROI")
    cleaned = re.sub(r"\b[SABC]\s*级(?:主力|稳健|观察|风险)?投手", "在岗投手", cleaned)
    return cleaned


def _parse_report_row(r: sqlite3.Row, viewer_role: str = "BUYER") -> dict[str, Any]:
    d = dict(r)
    for col in ("site_ids_json", "sql_truth_json", "digest_json", "action_commitments_json", "evidence_trace_json"):
        try:
            d[col.replace("_json", "")] = json.loads(d.get(col) or "{}")
        except ValueError:
            d[col.replace("_json", "")] = [] if col in ("site_ids_json", "action_commitments_json") else {}
    if str(viewer_role or "").upper() != "ADMIN":
        if isinstance(d.get("sql_truth"), dict):
            d["sql_truth"] = {
                k: v
                for k, v in d["sql_truth"].items()
                if k not in ("acct_net_profit_usd", "cogs_usd", "net_profit_usd", "cash_poas_ratio")
            }
            d["sql_truth_json"] = json.dumps(d["sql_truth"], ensure_ascii=False)
        if isinstance(d.get("evidence_trace"), dict):
            d["evidence_trace"] = scrub_evidence_for_role(d["evidence_trace"], viewer_role)
            d["evidence_trace_json"] = json.dumps(d["evidence_trace"], ensure_ascii=False)
        if isinstance(d.get("markdown_body"), str):
            d["markdown_body"] = _sanitize_buyer_report_markdown(d["markdown_body"])
        if isinstance(d.get("title_cn"), str):
            d["title_cn"] = d["title_cn"].replace("保本线", "预警线")
    return d


def _build_periodic_report_prompts(
    rtype: str,
    *,
    buyer_name: str,
    period_key: str,
    start_pt: str,
    end_pt: str,
    clean_payload: dict[str, Any],
    mem_block: str,
    domain_rule_block: str,
) -> tuple[str, str]:
    """Build dedicated separated `(system_prompt, user_prompt)` for DAILY / WEEKLY / MONTHLY reports."""
    json_schema_hint = (
        '严格返回 JSON（不要 Markdown 代码块包裹外的多余解释）：\n'
        '{\n'
        '  "markdown_body": "### 一、...\\n...",\n'
        '  "digest_summary": {"headline_cn": "一句话纯事实总评", "key_wins": ["仅写真正出单赢家，无则空数组"], "bottlenecks": ["基于足够样本定位的卡点"]},\n'
        '  "action_commitments": [{"text": "具体可执行动作（0~3条，仅活户、不违背48h保护期）", "global_cr_id": null, "ad_account_id": null}]\n'
        '}'
    )

    if rtype == "DAILY":
        sys_p = (
            f"你是跨境多肽独立站投放总监，正在审阅投手【{buyer_name}】在美西日期 {period_key} 的单日实盘数据，请输出一份精炼、直击要害、可直接照做的中文日报（约 300~480 字）。\n\n"
            f"{PERIODIC_REPORT_BASE_RULES_CN}\n\n"
            "固定按以下 4 个小节输出 Markdown：\n"
            "### 一、 本日盘面与漏斗拆解\n"
            "- 一句话交代当日总花费（区分活户/死户）、实付单与实收，对比昨日与近 7 日日均变化；\n"
            "- 串读五段漏斗（点击 → LPV 打开率 → 加购 ATC → 发起结账 IC → 实付），点出最明显断层（小样本须克制提醒）；\n"
            "- 若当日覆盖多个国家/地区（如 US 与 PR），必须分国对比 CPM、CTR 与加购表现。\n\n"
            "### 二、 在跑素材逐条盘点\n"
            "- 按 `active_creatives` 逐条给 1 句明确判断：写清本期花费/点击/加购/实付，明确标出 48h 保护期已跑小时数（禁动）或具体建议（继续观察 / 查收银台 / 达标止损 / 真出单才考虑小步加预算）。\n\n"
            "### 三、 明日优先动作（1~3 条）\n"
            "- 只写当前活户可执行的动作（落到具体素材短码、国家或独立站页面环节）；无紧急动作直接写“保持现有在跑测试跑满保护期，次日按时传表”。\n\n"
            "### 四、 复盘提醒\n"
            "- 用 1~2 句提示样本边界、未绑码提醒、收银台异常或死户历史经验。\n\n"
            f"{json_schema_hint}"
        )
    elif rtype == "WEEKLY":
        sys_p = (
            f"你是跨境多肽独立站投放总监，正在为投手【{buyer_name}】做 {period_key}（{start_pt} ~ {end_pt}）全周复盘（约 450~680 字）。"
            "输入数据已直接基于全周原始库表逐日重算，完全不依赖本周是否每天手动生成过日报。\n\n"
            f"{PERIODIC_REPORT_BASE_RULES_CN}\n\n"
            "固定按以下 4 个小节输出 Markdown：\n"
            "### 一、 本周真值结算与环比\n"
            "- 给出全周花费（区分活户/死户）、实付单、实收、粗放 ROI、单均成本对比预警线；若本周未完结（`is_partial_period = true`），必须按已过天数与上周同期做公平环比；如有 24~72h 延迟回填单须标出；\n"
            "- 结合 `daily_series` 点出本周哪一天放量或掉量最明显。\n\n"
            "### 二、 漏斗瓶颈、分国与货盘复盘\n"
            "- 拆解全周五段漏斗最大掉人环节，结合独立站一方访客深度与私域询盘/客户原声指出根因；\n"
            "- 对比主要国家（如 US / PR）单价与加购/成交效率，点出本周出单或加购最集中的 SKU。\n\n"
            "### 三、 素材梯队与本周执行\n"
            "- 总结本周上新素材数、审图次数、真出单赢家与止损数，以及已有日报待办兑现情况（已豁免死户不扣分）；若本周未手动生成过日报，直接说明本次已按全周原始账目重算。\n\n"
            "### 四、 下周操盘重心（2~3 条）\n"
            "- 聚焦下周拍图方向、重点主推 SKU、国家预算配比与优先要堵住的转化卡点。\n\n"
            f"{json_schema_hint}"
        )
    else:  # MONTHLY
        sys_p = (
            f"你是跨境多肽独立站投放总监，正在为投手【{buyer_name}】做 {period_key}（{start_pt} ~ {end_pt}）月度复盘（约 550~800 字）。"
            "输入数据已由系统按自然周完成全月确定性归约，覆盖全月每一天真实账目。\n\n"
            f"{PERIODIC_REPORT_BASE_RULES_CN}\n\n"
            "固定按以下 4 个小节输出 Markdown：\n"
            "### 一、 本月核心产出与环比\n"
            "- 汇总全月花费（活户/死户）、实付单、总实收、粗放 ROI、单均成本对比预警线、真出单主力素材数；未满月时按同进度与上月公平对比。\n\n"
            "### 二、 跨周走势与结构演变\n"
            "- 依据 `weekly_rollups` 复盘 W1 至月末各周的放量/回落节奏，判断波动主因在前端拿量（CPM/CTR）、分国结构变化还是后端站内转化/收银台。\n\n"
            "### 三、 跑通打法与反复踩坑沉淀\n"
            "- 提炼本月真正出单赢家素材的共性，对比高频亏损/空烧坑点，结合投手个人长期习惯记忆与客户原声给出具体纠偏（严禁输出任何 A/B 级评级或百分制打分）。\n\n"
            "### 四、 下月突破重点（2~3 条）\n"
            "- 给出可量化的下月业务指标重心（单均成本、测试上新节奏、转化短板攻克与货盘主推方向）。\n\n"
            f"{json_schema_hint}"
        )

    user_p = (
        f"{domain_rule_block}\n\n"
        f"{mem_block}\n\n"
        f"本期全量确定性业务数据 JSON：\n{json.dumps(scrub_pii_payload(clean_payload), ensure_ascii=False)}"
    )
    return sys_p, user_p


def _validate_and_merge_llm_actions(
    raw_llm_actions: Any,
    *,
    con: sqlite3.Connection,
    site_ids: list[str],
    active_creatives: list[dict[str, Any]],
    fallback_actions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Guardrail over LLM-proposed commitments: reject dead accounts & 0-order '爆款/加预算' hallucinations."""
    if not isinstance(raw_llm_actions, list) or not raw_llm_actions:
        return fallback_actions

    dead_accts = {
        str(r["ad_account_id"])
        for r in con.execute("SELECT ad_account_id, account_status FROM ad_accounts_ledger").fetchall()
        if normalize_account_status(r["account_status"]) not in OPERABLE_ACCOUNT_STATUSES
    }
    cr_info = {str(c["creative_code"]): c for c in active_creatives}
    zero_order_crs = {
        cid
        for cid, c in cr_info.items()
        if not bool((c.get("cumulative_status") or {}).get("has_real_paid_orders"))
    }
    in_48h_crs = {
        cid
        for cid, c in cr_info.items()
        if bool((c.get("cumulative_status") or {}).get("in_48h_protection"))
    }
    stopped_crs = {
        cid
        for cid, c in cr_info.items()
        if bool(c.get("is_delivery_stopped") or (c.get("cumulative_status") or {}).get("is_delivery_stopped"))
    }

    accepted: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_llm_actions[:4]):
        if not isinstance(item, dict):
            continue
        txt = _sanitize_buyer_report_markdown(str(item.get("text") or "").strip())
        if len(txt) < 6:
            continue
        acc_id = str(item.get("ad_account_id") or "").strip() or None
        cr_id = str(item.get("global_cr_id") or "").strip() or None
        if acc_id and acc_id in dead_accts:
            continue
        if any(da and da in txt for da in dead_accts):
            continue
        # Reject hallucinating "爆款 / 晋升 / 加预算" on 0-paid-order creatives
        if re.search(r"(爆款|锁\s*Post\s*ID|晋升主力|加预算)", txt, re.IGNORECASE):
            ref_zero = (cr_id and cr_id in zero_order_crs) or any(zc in txt for zc in zero_order_crs)
            if ref_zero:
                continue
        # Reject telling buyer/admin to pause a 48h-protected or ALREADY-STOPPED creative
        if re.search(r"(关停|止损关)", txt):
            ref_48h = (cr_id and cr_id in in_48h_crs) or any(pc in txt for pc in in_48h_crs)
            ref_stopped = (cr_id and cr_id in stopped_crs) or any(sc in txt for sc in stopped_crs)
            if ref_48h or ref_stopped:
                continue

        aid = f"act_ai_{idx}_{hashlib.md5(txt.encode('utf-8')).hexdigest()[:8]}"
        accepted.append(
            {
                "id": aid,
                "ad_account_id": acc_id,
                "site_id": site_ids[0] if site_ids else None,
                "global_cr_id": cr_id,
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": txt[:220],
                "done": False,
            }
        )
        if len(accepted) >= 3:
            break
    return accepted if accepted else fallback_actions


def generate_periodic_report(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    user_id: str,
    report_type: str = "DAILY",
    period_key: str | None = None,
    viewer_role: str = "BUYER",
    allow_llm: bool = True,
    trigger_mode: str = "MANUAL",
) -> dict[str, Any]:
    """Generate & persist an on-demand Dual-Stream DAILY / WEEKLY / MONTHLY report for `user_id`."""
    reg = DynamicRegistry(con)
    u_row = con.execute("SELECT * FROM users_and_buyers WHERE user_id = ?", (user_id,)).fetchone()
    if not u_row:
        raise ValueError(f"未找到用户: {user_id}")

    rtype = str(report_type or "DAILY").strip().upper()
    if rtype not in ("DAILY", "WEEKLY", "MONTHLY"):
        rtype = "DAILY"

    site_ids = reg.get_user_active_site_ids(user_id, u_row["role"])
    be_us = dynamic_breakeven_cpa(reg, "US")
    be_cpa = float(be_us["breakeven_cpa_usd"])
    mem_block, _ = build_personal_memory_prompt_block(con, user_id, limit=6)
    domain_rule_block = build_domain_rules_prompt_block(con, limit=12)

    today_pt = today_pt_str()
    today_d = date.fromisoformat(today_pt)

    if rtype == "DAILY":
        pkey = (period_key or today_pt)[:10]
        start_pt, end_pt = pkey, pkey
    elif rtype == "WEEKLY":
        pkey, start_pt, end_pt = pt_week_bounds(period_key)
    else:
        pkey, start_pt, end_pt = pt_month_bounds(period_key)

    # Stream A: Deterministic SQL re-aggregation across the exact PT period
    sql_truth = _query_sql_truth_window(reg, user_id=user_id, site_ids=site_ids, start_pt=start_pt, end_pt=end_pt)
    sql_truth["breakeven_cpa_usd"] = be_cpa

    # Stream B: Full-range series, fair same-pace previous-period comparison, and existing manual digests
    prior_digests: list[dict[str, Any]] = []
    fulfillment_rate: float | None = None
    fulfilled_cnt = 0
    total_actions_cnt = 0
    delayed_backfill_orders = 0

    start_d = date.fromisoformat(start_pt)
    end_d = date.fromisoformat(end_pt)
    total_period_days = (end_d - start_d).days + 1
    is_partial_period = bool(start_d <= today_d < end_d)
    elapsed_days = ((min(today_d, end_d) - start_d).days + 1) if start_d <= today_d else total_period_days
    sql_truth["total_period_days"] = total_period_days
    sql_truth["elapsed_days"] = elapsed_days
    sql_truth["is_partial_period"] = is_partial_period

    if rtype == "DAILY":
        prev_day = (start_d - timedelta(days=1)).isoformat()
        t7_start = (start_d - timedelta(days=7)).isoformat()
        sql_truth["prev_day_baseline"] = _query_period_summary_scalar(
            con, user_id=user_id, site_ids=site_ids, start_pt=prev_day, end_pt=prev_day
        )
        t7 = _query_period_summary_scalar(con, user_id=user_id, site_ids=site_ids, start_pt=t7_start, end_pt=prev_day)
        denom = max(1, int(t7.get("active_days") or 7))
        sql_truth["trailing_7d_daily_avg"] = {
            "window": f"{t7_start} ~ {prev_day}",
            "active_days": int(t7.get("active_days") or 0),
            "avg_spend_usd": round(float(t7["spend_usd"]) / denom, 2),
            "avg_clicks": round(float(t7["clicks"]) / denom, 1),
            "avg_lpv": round(float(t7["lpv"]) / denom, 1),
            "avg_adds_to_cart": round(float(t7["adds_to_cart"]) / denom, 1),
            "avg_paid_orders": round(float(t7["paid_orders_cnt"]) / denom, 2),
        }
        prev_row = con.execute(
            "SELECT period_key, digest_json, action_commitments_json FROM buyer_periodic_reports WHERE user_id = ? AND report_type = 'DAILY' AND period_key = ?",
            (user_id, prev_day),
        ).fetchone()
        if prev_row:
            prev_acts = json.loads(prev_row["action_commitments_json"] or "[]")
            p_stats = compute_commitment_fulfillment_stats(prev_acts)
            total_actions_cnt = p_stats["evaluable_total_cnt"]
            fulfilled_cnt = p_stats["done_cnt"]
            fulfillment_rate = p_stats["fulfillment_rate"]
            prior_digests.append({"period_key": prev_day, "digest": json.loads(prev_row["digest_json"] or "{}"), "actions": prev_acts})
    elif rtype == "WEEKLY":
        daily_series = _query_daily_series(con, user_id=user_id, site_ids=site_ids, start_pt=start_pt, end_pt=end_pt)
        sql_truth["daily_series"] = daily_series
        prev_w_start = (start_d - timedelta(days=7)).isoformat()
        prev_w_end = (start_d - timedelta(days=7) + timedelta(days=max(0, elapsed_days - 1))).isoformat()
        sql_truth["prev_period_baseline"] = _query_period_summary_scalar(
            con, user_id=user_id, site_ids=site_ids, start_pt=prev_w_start, end_pt=prev_w_end
        )

        day_rows = con.execute(
            """
            SELECT period_key, sql_truth_json, digest_json, action_commitments_json
            FROM buyer_periodic_reports
            WHERE user_id = ? AND report_type = 'DAILY' AND period_key BETWEEN ? AND ?
            ORDER BY period_key ASC
            """,
            (user_id, start_pt, end_pt),
        ).fetchall()
        daily_instant_paid_sum = 0
        reported_day_keys: list[str] = []
        all_wk_acts: list[dict[str, Any]] = []
        for dr in day_rows:
            d_truth = json.loads(dr["sql_truth_json"] or "{}")
            daily_instant_paid_sum += int(d_truth.get("paid_orders_cnt") or 0)
            reported_day_keys.append(str(dr["period_key"])[:10])
            acts = json.loads(dr["action_commitments_json"] or "[]")
            all_wk_acts.extend(a for a in acts if isinstance(a, dict))
            prior_digests.append(
                {"period_key": dr["period_key"], "digest": json.loads(dr["digest_json"] or "{}"), "instant_paid": int(d_truth.get("paid_orders_cnt") or 0)}
            )
        w_stats = compute_commitment_fulfillment_stats(all_wk_acts)
        total_actions_cnt = w_stats["evaluable_total_cnt"]
        fulfilled_cnt = w_stats["done_cnt"]
        fulfillment_rate = w_stats["fulfillment_rate"]

        # Exact delayed backfill check ONLY across dates that actually had a saved prior DAILY report
        if reported_day_keys and site_ids:
            ph_s = ",".join("?" * len(site_ids))
            ph_d = ",".join("?" * len(reported_day_keys))
            cur_paid_on_reported_days = int(
                con.execute(
                    f"""
                    SELECT COUNT(*) AS n FROM unified_orders
                    WHERE is_internal_test = 0 AND payment_status = 'PAID'
                      AND (user_id_at_time = ? OR site_id IN ({ph_s}))
                      AND COALESCE(settlement_date_pt, substr(created_at_gmt, 1, 10)) IN ({ph_d})
                    """,
                    [user_id, *site_ids, *reported_day_keys],
                ).fetchone()["n"]
                or 0
            )
            delayed_backfill_orders = max(0, cur_paid_on_reported_days - daily_instant_paid_sum)
        else:
            delayed_backfill_orders = 0

        sql_truth["manual_daily_reports_count"] = len(day_rows)
        sql_truth["daily_instant_paid_sum"] = daily_instant_paid_sum
        sql_truth["delayed_backfill_orders"] = delayed_backfill_orders
        sql_truth["action_fulfilled_cnt"] = fulfilled_cnt
        sql_truth["action_total_cnt"] = total_actions_cnt
        sql_truth["action_exempt_dead_cnt"] = w_stats["exempt_cnt"]
    else:  # MONTHLY
        daily_series = _query_daily_series(con, user_id=user_id, site_ids=site_ids, start_pt=start_pt, end_pt=end_pt)
        sql_truth["weekly_rollups"] = _build_weekly_rollups_from_daily(daily_series)
        prev_mo_end_d = start_d - timedelta(days=1)
        prev_mo_start_d = prev_mo_end_d.replace(day=1)
        prev_mo_cap_d = min(prev_mo_end_d, prev_mo_start_d + timedelta(days=max(0, elapsed_days - 1)))
        sql_truth["prev_period_baseline"] = _query_period_summary_scalar(
            con,
            user_id=user_id,
            site_ids=site_ids,
            start_pt=prev_mo_start_d.isoformat(),
            end_pt=prev_mo_cap_d.isoformat(),
        )

        wk_rows = con.execute(
            """
            SELECT period_key, sql_truth_json, digest_json, fulfillment_rate
            FROM buyer_periodic_reports
            WHERE user_id = ? AND report_type = 'WEEKLY'
            ORDER BY period_key DESC LIMIT 6
            """,
            (user_id,),
        ).fetchall()
        in_month_wks = []
        for wr in reversed(wk_rows):
            _, ws, we = pt_week_bounds(wr["period_key"])
            if we >= start_pt and ws <= end_pt:
                in_month_wks.append(wr)
                prior_digests.append(
                    {
                        "period_key": wr["period_key"],
                        "digest": json.loads(wr["digest_json"] or "{}"),
                        "fulfillment_rate": wr["fulfillment_rate"],
                    }
                )
        sql_truth["manual_weekly_reports_count"] = len(in_month_wks)
        rates = [float(w["fulfillment_rate"]) for w in in_month_wks if w["fulfillment_rate"] is not None]
        fulfillment_rate = round(sum(rates) / len(rates), 3) if rates else None

    # Build clean deterministic fallback action commitments (ONLY operable assets; zero 0-order "爆款" hallucinations!)
    has_operable_site = bool(reg.get_user_active_site_ids(user_id, u_row["role"], operable_only=True))
    operable_accts_exist = bool(
        site_ids
        and con.execute(
            f"SELECT 1 FROM ad_accounts_ledger WHERE site_id IN ({','.join('?' * len(site_ids))}) AND account_status IN ('ACTIVE', 'PAUSED_OPERABLE') LIMIT 1",
            site_ids,
        ).fetchone()
    )
    actions: list[dict[str, Any]] = []
    if sql_truth.get("cashier_bottleneck_alerts"):
        ca0 = sql_truth["cashier_bottleneck_alerts"][0]
        actions.append(
            {
                "id": f"act_cashier_{ca0.get('global_cr_id') or 'store'}",
                "site_id": ca0.get("site_id") or (site_ids[0] if site_ids else None),
                "global_cr_id": ca0.get("global_cr_id"),
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": f"优先排查独立站收银台与支付通道（素材 {ca0.get('global_cr_id')} 出现结账/收银台掉单，暂保护素材勿误杀）",
                "done": False,
            }
        )
    if sql_truth.get("operable_stop_ads"):
        st_ad = sql_truth["operable_stop_ads"][0]
        actions.append(
            {
                "id": f"act_stop_{st_ad.get('global_cr_id') or st_ad.get('ad_id') or 'ad'}",
                "ad_account_id": st_ad.get("ad_account_id"),
                "site_id": st_ad.get("site_id"),
                "ad_id": st_ad.get("ad_id"),
                "global_cr_id": st_ad.get("global_cr_id"),
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": f"在活户关停超标空烧计划 {st_ad.get('ad_name') or st_ad.get('global_cr_id')}（已花 ${float(st_ad.get('spend_usd') or 0):.1f} 零转化）",
                "done": False,
            }
        )
    elif sql_truth["weak_creatives"]:
        wk_cr = sql_truth["weak_creatives"][0]
        actions.append(
            {
                "id": f"act_stop_{wk_cr['global_cr_id']}",
                "ad_account_id": wk_cr.get("ad_account_id"),
                "site_id": wk_cr.get("site_id"),
                "global_cr_id": wk_cr["global_cr_id"],
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": f"及时关停已满观察窗仍零结账的在投空烧素材 {wk_cr['global_cr_id']}（本期花费 ${wk_cr['sp']:.1f}）",
                "done": False,
            }
        )
    operable_paid_winners = [c for c in sql_truth["top_creatives"] if c.get("is_operable", True) and int(c.get("paid_n") or 0) > 0]
    if operable_paid_winners:
        top_cr = operable_paid_winners[0]
        actions.append(
            {
                "id": f"act_scale_{top_cr['global_cr_id']}",
                "ad_account_id": top_cr.get("ad_account_id"),
                "site_id": top_cr.get("site_id"),
                "global_cr_id": top_cr["global_cr_id"],
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": f"围绕已出实付单素材 {top_cr['global_cr_id']}（本期 {top_cr['paid_n']} 单）延续核心卖点并做差异化新图测试",
                "done": False,
            }
        )
    if sql_truth["wild_unregistered_cnt"] > 0:
        actions.append(
            {
                "id": "act_reclaim_wild",
                "site_id": site_ids[0] if site_ids else None,
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": f"把当前活户中 {sql_truth['wild_unregistered_cnt']} 条未绑定追踪码的在投计划全部归位绑定 Cxxxx，杜绝丢单",
                "done": False,
            }
        )
    # High ATC -> 0 IC concrete diagnostic action
    if sql_truth["adds_to_cart"] >= 4 and sql_truth["meta_checkouts_initiated"] == 0 and sql_truth["checkout_users_cnt"] == 0:
        actions.append(
            {
                "id": "act_check_cart_to_ic",
                "site_id": site_ids[0] if site_ids else None,
                "is_operable": True,
                "resolution_status": "PENDING",
                "exempt_reason": None,
                "text": f"用无痕手机自测独立站从加购到发起结账链路（本期 {sql_truth['adds_to_cart']} 次加购但 0 结账，核查按钮、运费提示与结账跳转）",
                "done": False,
            }
        )
    if not actions and has_operable_site and operable_accts_exist:
        in_48h_cnt = sum(1 for c in sql_truth["active_creatives"] if (c.get("cumulative_status") or {}).get("in_48h_protection"))
        if in_48h_cnt > 0:
            actions.append(
                {
                    "id": "act_observe_48h",
                    "site_id": site_ids[0] if site_ids else None,
                    "is_operable": True,
                    "resolution_status": "PENDING",
                    "exempt_reason": None,
                    "text": f"当前有 {in_48h_cnt} 条在投新图处于 48 小时保护期，继续保持观察勿误关，次日按时上传完整结算表",
                    "done": False,
                }
            )
        else:
            actions.append(
                {
                    "id": "act_standard_test",
                    "site_id": site_ids[0] if site_ids else None,
                    "is_operable": True,
                    "resolution_status": "PENDING",
                    "exempt_reason": None,
                    "text": "按先领 Cxxxx 追踪链接规范推进新图测试，并在次日 16:00 北京时间（美西切日）后上传完整结算表",
                    "done": False,
                }
            )

    # Clean deterministic fallback Markdown & digest (zero A/B grades, zero X分, zero 0-order 爆款!)
    cpa_str = (
        f"${sql_truth['avg_paid_cpa_usd']:.2f}"
        if sql_truth["avg_paid_cpa_usd"] is not None
        else ("待补传花费表核算单均成本" if int(sql_truth["paid_orders_cnt"] or 0) > 0 else "暂无实付单")
    )
    visit_str = f"{sql_truth['click_to_visit_pct']}%" if sql_truth.get("click_to_visit_pct") is not None else "待导入点击数据"
    be_cmp = (
        f"低于预警线 ${be_cpa:.0f}（单均省 ${be_cpa - sql_truth['avg_paid_cpa_usd']:.1f}）"
        if sql_truth["avg_paid_cpa_usd"] is not None and sql_truth["avg_paid_cpa_usd"] <= be_cpa
        else (
            f"高于预警线 ${be_cpa:.0f}"
            if sql_truth["avg_paid_cpa_usd"] is not None
            else (
                f"补传花费后对比预警线 ${be_cpa:.0f}"
                if int(sql_truth["paid_orders_cnt"] or 0) > 0
                else f"预警线 ${be_cpa:.0f}"
            )
        )
    )
    eff_clicks_tot = sql_truth["outbound_clicks"] if sql_truth["outbound_clicks"] > 0 else sql_truth["link_clicks"]
    cpm_str = f"${sql_truth['cpm_usd']:.2f}" if sql_truth["cpm_usd"] is not None else "-"
    country_line = (
        "；".join(
            f"{c['country_code']} 花 `${c['spend_usd']:.2f}`（CPM `{'$' + format(c['cpm_usd'], '.1f') if c['cpm_usd'] is not None else '-'}` / 点击 {c['clicks']} / 加购 {c['adds_to_cart']} / 实付 {c['paid_orders_cnt']}）"
            for c in sql_truth["country_breakdown"][:3]
        )
        if sql_truth["country_breakdown"]
        else ""
    )
    dead_res_list = sql_truth.get("dead_account_resurrections") or []
    cashier_alerts = sql_truth.get("cashier_bottleneck_alerts") or []
    cashier_alert_line = (
        "；".join(f"【{x.get('global_cr_id')}】{x.get('label_cn')}" for x in cashier_alerts[:3])
        if cashier_alerts
        else ""
    )
    dead_sunk_val = float(sql_truth.get("dead_sunk_spend_usd") or 0.0)
    dead_review_line = (
        (f"历史停用账户累计花费 `${dead_sunk_val:.2f}`（仅留账复盘，无需操作）；" if dead_sunk_val > 0 else "")
        + (
            f"历史老户曾跑出 **{len(dead_res_list)} 套低成本出单图**（如 `{dead_res_list[0]['ad_name']}` 单均 `${dead_res_list[0]['realized_cpa_usd']:.2f}`），可换构图与本站品牌后在活户重测。"
            if dead_res_list
            else "已停用旧账户待办已自动豁免，不计入执行考核。"
        )
    )

    if rtype == "DAILY":
        title_cn = f"{pkey} 个人日报 · {u_row['display_name']}"
        top_txt = (
            f"实付赢家 {operable_paid_winners[0]['global_cr_id']} 本期产出 {operable_paid_winners[0]['paid_n']} 笔实付单"
            if operable_paid_winners
            else f"当日尚无实付单（花费 ${sql_truth['spend_usd']:.2f}，加购 {sql_truth['adds_to_cart']} 次，发起结账 {sql_truth['checkout_users_cnt']} 人）"
        )
        weak_txt = (
            f"在投素材 {sql_truth['weak_creatives'][0]['global_cr_id']} 花费 ${sql_truth['weak_creatives'][0]['sp']:.1f} 仍零结账，建议及时止损"
            if sql_truth["weak_creatives"]
            else "当前在投账户无超标空烧素材"
        )
        cr_bullets = "\n".join(
            f"- `{c['creative_code']}`（{c['country_code']}）：本期花 `${c['period_metrics']['spend_usd']:.2f}` / 点击 {c['period_metrics']['clicks']} / 加购 {c['period_metrics']['adds_to_cart']} / 实付 {c['period_metrics']['paid_orders']} 单 — {c['cumulative_status']['status_label_cn']}"
            for c in sql_truth["active_creatives"][:6]
        ) or "- 当日无活跃在投素材明细。"
        live_todo_line = "\n".join(f"{i + 1}. {a['text']}" for i, a in enumerate(actions[:3])) if actions else "1. 当前在投账户暂无紧急待办动作。"
        small_sample_note = "（当前进站样本偏小，暂不下草率定论）" if (sql_truth.get("landing_page_views") or 0) < 20 and sql_truth["spend_usd"] > 0 else ""
        md_body = (
            f"### 一、 本日盘面与漏斗拆解\n"
            f"- 广告花费 **`${sql_truth['spend_usd']:.2f}`**（活户 `${sql_truth['operable_spend_usd']:.2f}`） · 曝光 {sql_truth['impressions']}（CPM `{cpm_str}`） · 点击 {eff_clicks_tot} → LPV {sql_truth['landing_page_views'] or 0}（进站率 `{visit_str}`） → 加购 **{sql_truth['adds_to_cart']}** → 结账 **{sql_truth['checkout_users_cnt']}** → 实付 **{sql_truth['paid_orders_cnt']} 单**（实收 **`${sql_truth['paid_revenue_usd']:.2f}`**，单均 `{cpa_str}`，{be_cmp}）{small_sample_note}。\n"
            + (f"- 分国表现：{country_line}。\n" if country_line else "")
            + f"\n### 二、 在跑素材逐条盘点\n{cr_bullets}\n\n"
            f"### 三、 明日优先动作\n{live_todo_line}\n\n"
            f"### 四、 复盘提醒\n"
            + (f"- 收银台提醒：{cashier_alert_line}。\n" if cashier_alert_line else "")
            + f"- {dead_review_line}"
        )
        digest: dict[str, Any] = {
            "headline_cn": top_txt,
            "key_wins": [top_txt] if operable_paid_winners else [],
            "funnel_bottlenecks": ([cashier_alert_line] if cashier_alert_line else []) + ([weak_txt] if sql_truth["weak_creatives"] else []),
            "prev_action_fulfilled_rate": fulfillment_rate,
            "action_commitments_count": len(actions),
        }
    elif rtype == "WEEKLY":
        title_cn = f"{pkey} 个人周报 · {u_row['display_name']}"
        backfill_note = f"（含隔日延迟付款回填 **{delayed_backfill_orders} 单**）" if delayed_backfill_orders > 0 else ""
        pace_note = f"（本周已过 {elapsed_days}/7 天）" if is_partial_period else ""
        exempt_wk = int(sql_truth.get("action_exempt_dead_cnt") or 0)
        exempt_suffix = f"（另有 {exempt_wk} 项因封户已豁免）" if exempt_wk > 0 else ""
        rate_str = f"{fulfillment_rate*100:.1f}%（{fulfilled_cnt}/{total_actions_cnt} 项已落实）{exempt_suffix}" if fulfillment_rate is not None else f"暂无待考核项{exempt_suffix}"
        md_body = (
            f"### 一、 本周真值结算与环比（{start_pt} ~ {end_pt}）{pace_note}\n"
            f"- 已录入花费 **`${sql_truth['spend_usd']:.2f}`** · 点击 {eff_clicks_tot} → LPV {sql_truth['landing_page_views'] or 0} → 加购 **{sql_truth['adds_to_cart']}** → 结账 **{sql_truth['checkout_users_cnt']}** → 实付 **{sql_truth['paid_orders_cnt']} 单**{backfill_note} · 实收 **`${sql_truth['paid_revenue_usd']:.2f}`** · 单均成本 `{cpa_str}`（{be_cmp}）。\n\n"
            f"### 二、 漏斗瓶颈、分国与货盘复盘\n"
            + (f"- 分国汇总：{country_line}。\n" if country_line else "- 本周暂无分国广告明细。\n")
            + (f"- 收银台提醒：{cashier_alert_line}。\n" if cashier_alert_line else "")
            + f"\n### 三、 素材梯队与本周执行\n"
            f"- 本周新领码上新 **{sql_truth['new_creatives_cnt']} 条**，审图 **{sql_truth['lab_analyses_cnt']} 次**，真出单主力素材 **{sql_truth['winning_creatives_cnt']} 套**；已有日报待办落实率：`{rate_str}`（基于全周原始账目直接重算）。\n\n"
            f"### 四、 下周操盘重心\n"
            f"- {dead_review_line}"
        )
        digest = {
            "headline_cn": f"本周花费 ${sql_truth['spend_usd']:.2f}，实付 {sql_truth['paid_orders_cnt']} 单（单均 {cpa_str}）",
            "key_wins": [f"本周实付 {sql_truth['paid_orders_cnt']} 单（单均 {cpa_str}）"] if sql_truth["paid_orders_cnt"] > 0 else [],
            "delayed_backfill_orders": delayed_backfill_orders,
            "action_fulfillment_rate": fulfillment_rate,
            "next_week_focus": "基于全周分国单价与五段漏斗卡点推进新图测试与结账优化",
        }
        upsert_auto_memory_dedup(
            con,
            user_id=user_id,
            memory_slot="ACTIVE_GOAL",
            title_cn=f"{pkey} 周报核心目标",
            content_cn=f"本周花费 ${sql_truth['spend_usd']:.2f}，实付 {sql_truth['paid_orders_cnt']} 单（单均 {cpa_str}），待办落实率 {rate_str}。",
            source_type="PERIODIC_REPORT",
            source_ref_id=f"WEEKLY_{pkey}",
            confidence=0.88,
        )
    else:  # MONTHLY
        title_cn = f"{pkey} 月度总结 · {u_row['display_name']}"
        roi_str = f"{sql_truth['net_roi']:.2f}x" if sql_truth["net_roi"] is not None else "待补传花费后计算"
        pace_note = f"（本月已过 {elapsed_days}/{total_period_days} 天）" if is_partial_period else ""
        wk_lines = "\n".join(
            f"- `{w['week_key']}`（{w['start_pt'][5:]}~{w['end_pt'][5:]}）：花 `${w['spend_usd']:.2f}` · 加购 {w['adds_to_cart']} · 实付 {w['paid_orders_cnt']} 单 · 实收 `${w['paid_revenue_usd']:.2f}`"
            for w in (sql_truth.get("weekly_rollups") or [])
        ) or "- 本月暂无按周花费流水。"
        summary_verdict = (
            f"本月单均付款成本 `{cpa_str}` 稳居预警线（`${be_cpa:.0f}`）以内，可在控制新图测试节奏的同时稳步扩量。"
            if (sql_truth["avg_paid_cpa_usd"] is not None and float(sql_truth["spend_usd"] or 0) > 0 and sql_truth["avg_paid_cpa_usd"] <= be_cpa)
            else "本月仍处测试验证与转化打磨期，重点补齐每日结算表、紧盯高加购低结账卡点并持续用小预算跑出真出单主力图。"
        )
        md_body = (
            f"### 一、 本月核心产出与环比（{start_pt} ~ {end_pt}）{pace_note}\n"
            f"- 累计花费 **`${sql_truth['spend_usd']:.2f}`**（活户 `${sql_truth['operable_spend_usd']:.2f}`） · 总实收 **`${sql_truth['paid_revenue_usd']:.2f}`**（粗放 ROI `{roi_str}`） · 实付 **{sql_truth['paid_orders_cnt']} 单**（单均 `{cpa_str}`，{be_cmp}） · 真出单主力素材 **{sql_truth['winning_creatives_cnt']} 套**。\n\n"
            f"### 二、 跨周走势与结构演变\n{wk_lines}\n\n"
            f"### 三、 跑通打法与反复踩坑沉淀\n"
            f"- {summary_verdict}\n"
            f"- {dead_review_line}\n\n"
            f"### 四、 下月突破重点\n"
            f"- 围绕已验证出单或高加购规格做异构新图迭代，严守 48 小时新图保护与收银台掉单排查纪律。"
        )
        digest = {
            "headline_cn": f"本月花费 ${sql_truth['spend_usd']:.2f}，实付 {sql_truth['paid_orders_cnt']} 单（粗放 ROI {roi_str}）",
            "rough_roi": sql_truth["net_roi"],
            "winning_creatives_cnt": sql_truth["winning_creatives_cnt"],
            "weekly_rollups_count": len(sql_truth.get("weekly_rollups") or []),
        }

    data_sig = compute_period_data_signature(
        con,
        user_id=user_id,
        site_ids=site_ids,
        start_pt=start_pt,
        end_pt=end_pt,
        include_daily_checks=(rtype != "DAILY"),
    )
    ai_polished = False
    has_activity = float(sql_truth["spend_usd"] or 0.0) > 0 or int(sql_truth["paid_orders_cnt"] or 0) > 0

    router = LLMRouter(settings)
    if allow_llm and has_activity and router.public_status()["active"]:
        br_raw = sql_truth.get("bridge_alerts") or {}
        clean_truth_for_llm = {
            k: v
            for k, v in sql_truth.items()
            if k
            not in (
                "bridge_alerts",
                "creative_verdicts",
                "top_creatives",
                "weak_creatives",
                "acct_net_profit_usd",
                "cogs_usd",
                "net_profit_usd",
                "cash_poas_ratio",
                "net_roi",
            )
        }
        clean_truth_for_llm["warning_line_cpa_usd"] = clean_truth_for_llm.pop("breakeven_cpa_usd", be_cpa)
        clean_truth_for_llm["untagged_bridge_summary"] = {
            "unregistered_ads_count": int(br_raw.get("total_actionable_unreg_ads", br_raw.get("total_unreg_ads")) or 0),
            "missing_param_ads_count": int(br_raw.get("total_actionable_missing_param_ads", br_raw.get("total_missing_param_ads")) or 0),
        }
        if prior_digests:
            clean_truth_for_llm["prior_manual_reports"] = prior_digests[-5:]

        sys_prompt, user_prompt = _build_periodic_report_prompts(
            rtype,
            buyer_name=str(u_row["display_name"]),
            period_key=pkey,
            start_pt=start_pt,
            end_pt=end_pt,
            clean_payload=clean_truth_for_llm,
            mem_block=mem_block,
            domain_rule_block=domain_rule_block,
        )
        ai_res = (
            router.generate_json(user_prompt, system_prompt=sys_prompt, use_pro=False, reasoning_effort="low")
            if rtype == "DAILY"
            else router.generate_json(user_prompt, system_prompt=sys_prompt, use_pro=True, reasoning_effort="medium")
        )
        if isinstance(ai_res, dict) and ai_res.get("markdown_body"):
            cleaned_md = _sanitize_buyer_report_markdown(str(ai_res["markdown_body"]).strip())
            md_lines = cleaned_md.splitlines()
            if md_lines and (title_cn[:10] in md_lines[0] or "汇总周报" in md_lines[0] or "月度总评" in md_lines[0] or md_lines[0].startswith("# ")):
                md_lines = md_lines[1:]
                while md_lines and not md_lines[0].strip():
                    md_lines = md_lines[1:]
                cleaned_md = "\n".join(md_lines).strip()
            if cleaned_md:
                md_body = cleaned_md
                ai_polished = True
                if isinstance(ai_res.get("digest_summary"), dict):
                    ds_ai = ai_res["digest_summary"]
                    if ds_ai.get("headline_cn"):
                        digest["headline_cn"] = _sanitize_buyer_report_markdown(str(ds_ai["headline_cn"])[:180])
                    if isinstance(ds_ai.get("key_wins"), list):
                        digest["key_wins"] = [_sanitize_buyer_report_markdown(str(x)[:140]) for x in ds_ai["key_wins"][:3] if str(x).strip()]
                    if isinstance(ds_ai.get("bottlenecks"), list):
                        digest["funnel_bottlenecks"] = [_sanitize_buyer_report_markdown(str(x)[:140]) for x in ds_ai["bottlenecks"][:3] if str(x).strip()]
                if rtype == "DAILY" and isinstance(ai_res.get("action_commitments"), list):
                    actions = _validate_and_merge_llm_actions(
                        ai_res["action_commitments"],
                        con=con,
                        site_ids=site_ids,
                        active_creatives=sql_truth["active_creatives"],
                        fallback_actions=actions,
                    )

    digest["data_signature"] = data_sig
    digest["ai_polished"] = ai_polished
    digest["auto_generated"] = (str(trigger_mode or "MANUAL").upper() != "MANUAL")

    cited_ads = build_cited_ads(con, site_ids=site_ids, start_date_pt=start_pt, end_date_pt=end_pt, limit=8)
    cited_orders = build_cited_orders(con, viewer_role=viewer_role, site_ids=site_ids, start_date_pt=start_pt, end_date_pt=end_pt, breakeven_cpa_usd=be_cpa, limit=10)
    cited_visitors = build_cited_visitors(con, site_ids=site_ids, start_date_pt=start_pt, end_date_pt=end_pt)
    evidence = make_evidence_trace(
        summary_reason_cn=f"{title_cn}：SQL 按美西账期 {start_pt} ~ {end_pt} 重新聚合，花费 ${sql_truth['spend_usd']:.2f}，实际付款 {sql_truth['paid_orders_cnt']} 单。",
        formula_breakdown=[
            {"label": "SQL 区间总花费", "raw_value": f"${sql_truth['spend_usd']:.2f}", "weight": 1.0, "contribution": sql_truth["spend_usd"]},
            {"label": "SQL 实际付款单数（含延迟回传）", "raw_value": f"{sql_truth['paid_orders_cnt']} 单", "weight": 1.0, "contribution": sql_truth["paid_orders_cnt"]},
            {"label": "历史日报待办兑现率", "raw_value": f"{fulfillment_rate*100:.1f}%" if fulfillment_rate is not None else "N/A", "weight": 1.0, "contribution": (fulfillment_rate or 0) * 100},
        ],
        cited_ads=cited_ads,
        cited_orders=cited_orders,
        cited_visitors=cited_visitors,
        viewer_role=viewer_role,
    )

    report_id = f"RPT_{user_id}_{rtype}_{pkey}"
    now = utc_now_iso()
    existing = con.execute(
        "SELECT action_commitments_json, fulfillment_rate, resolution_status, exempt_reason FROM buyer_periodic_reports WHERE report_id = ?",
        (report_id,),
    ).fetchone()
    if existing and rtype == "DAILY":
        try:
            old_list = [a for a in json.loads(existing["action_commitments_json"] or "[]") if isinstance(a, dict) and a.get("id")]
            old_by_id = {a["id"]: a for a in old_list}
            new_ids = {a["id"] for a in actions}
            for a in actions:
                prev_a = old_by_id.get(a["id"])
                if prev_a:
                    a["done"] = bool(prev_a.get("done"))
                    if prev_a.get("resolution_status"):
                        a["resolution_status"] = prev_a["resolution_status"]
                    if prev_a.get("exempt_reason"):
                        a["exempt_reason"] = prev_a["exempt_reason"]
            for prev_a in old_list:
                if prev_a["id"] not in new_ids and (str(prev_a["id"]).startswith("c_") or prev_a.get("resolution_status") == "EXEMPT_ASSET_DEAD"):
                    actions.append(prev_a)
        except ValueError:
            pass

    own_stats = compute_commitment_fulfillment_stats(actions) if rtype == "DAILY" else {
        "fulfillment_rate": fulfillment_rate,
        "resolution_status": "PENDING",
        "exempt_reason": None,
    }
    eff_fulfillment_rate = own_stats["fulfillment_rate"] if (rtype == "DAILY" and existing and own_stats["fulfillment_rate"] is not None) else fulfillment_rate

    con.execute(
        """
        INSERT INTO buyer_periodic_reports (
            report_id, user_id, report_type, period_key, site_ids_json, title_cn, markdown_body,
            sql_truth_json, digest_json, action_commitments_json, fulfillment_rate, resolution_status, exempt_reason, evidence_trace_json,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id, report_type, period_key) DO UPDATE SET
            site_ids_json = excluded.site_ids_json,
            title_cn = excluded.title_cn,
            markdown_body = excluded.markdown_body,
            sql_truth_json = excluded.sql_truth_json,
            digest_json = excluded.digest_json,
            action_commitments_json = excluded.action_commitments_json,
            fulfillment_rate = excluded.fulfillment_rate,
            resolution_status = excluded.resolution_status,
            exempt_reason = excluded.exempt_reason,
            evidence_trace_json = excluded.evidence_trace_json,
            updated_at = excluded.updated_at
        """,
        (
            report_id,
            user_id,
            rtype,
            pkey,
            json.dumps(site_ids, ensure_ascii=False),
            title_cn,
            md_body,
            json.dumps(sql_truth, ensure_ascii=False),
            json.dumps(digest, ensure_ascii=False),
            json.dumps(actions, ensure_ascii=False),
            eff_fulfillment_rate,
            own_stats["resolution_status"],
            own_stats["exempt_reason"],
            json.dumps(evidence, ensure_ascii=False),
            now,
            now,
        ),
    )
    gen_event = record_periodic_report_generation(
        con,
        report_id=report_id,
        user_id=user_id,
        report_type=rtype,
        period_key=pkey,
        trigger_mode=trigger_mode,
        ai_polished=ai_polished,
        created_at=now,
    )
    con.commit()
    row = con.execute("SELECT * FROM buyer_periodic_reports WHERE user_id = ? AND report_type = ? AND period_key = ?", (user_id, rtype, pkey)).fetchone()
    parsed = _parse_report_row(row, viewer_role=viewer_role)
    parsed["generation_event"] = gen_event
    return parsed


def list_periodic_reports(
    con: sqlite3.Connection,
    *,
    user_id: str | None = None,
    report_type: str | None = None,
    viewer_role: str = "BUYER",
    limit: int = 30,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if user_id:
        clauses.append("r.user_id = ?")
        params.append(user_id)
    if report_type:
        clauses.append("r.report_type = ?")
        params.append(report_type.upper())
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = con.execute(
        f"""
        SELECT r.*, u.display_name AS buyer_name, u.buyer_code
        FROM buyer_periodic_reports r
        JOIN users_and_buyers u ON u.user_id = r.user_id
        {where_sql}
        ORDER BY r.period_key DESC, r.updated_at DESC
        LIMIT ?
        """,
        [*params, limit],
    ).fetchall()
    return [_parse_report_row(r, viewer_role=viewer_role) for r in rows]


def check_report_action_commitment(
    con: sqlite3.Connection,
    *,
    report_id: str,
    action_index: int,
    done: bool,
) -> dict[str, Any]:
    row = con.execute("SELECT * FROM buyer_periodic_reports WHERE report_id = ?", (report_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到报告: {report_id}")
    acts = json.loads(row["action_commitments_json"] or "[]")
    if action_index < 0 or action_index >= len(acts):
        raise ValueError("待办项序号超出范围")
    if str(acts[action_index].get("resolution_status") or "").upper() != "EXEMPT_ASSET_DEAD":
        acts[action_index]["done"] = bool(done)
        acts[action_index]["resolution_status"] = "FULFILLED" if done else "PENDING"
    stats = compute_commitment_fulfillment_stats(acts)
    con.execute(
        "UPDATE buyer_periodic_reports SET action_commitments_json = ?, fulfillment_rate = ?, resolution_status = ?, exempt_reason = ?, updated_at = ? WHERE report_id = ?",
        (json.dumps(acts, ensure_ascii=False), stats["fulfillment_rate"], stats["resolution_status"], stats["exempt_reason"], utc_now_iso(), report_id),
    )
    con.commit()
    return {
        "ok": True,
        "report_id": report_id,
        "action_commitments": acts,
        "fulfillment_rate": stats["fulfillment_rate"],
        "resolution_status": stats["resolution_status"],
        "exempt_reason": stats["exempt_reason"],
    }
