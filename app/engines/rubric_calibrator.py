"""72-Hour Attribution Settlement & Smooth Shrinkage Weight Calibrator (`app/engines/rubric_calibrator.py`).
All labels use plain Chinese with zero stock-trading jargon.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..utils.stats_math import spearman_rho
from .horse_race_engine import _aggregate_orders_and_wa_by_creative
from .margin_and_breakeven import dynamic_breakeven_cpa


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def settle_mature_creatives(reg: DynamicRegistry, force_settle_all_for_admin: bool = False) -> int:
    """Mark creatives that have spent >= stage2_spend_usd and aged >= 72h as attribution-settled."""
    settle_hours = reg.get_float("t3_settle_hours", 72.0)
    cutoff_dt = datetime.now(timezone.utc) - timedelta(hours=0 if force_settle_all_for_admin else settle_hours)
    cutoff_iso = cutoff_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    now = utc_now_iso()

    # Hard isolation (`三不用 #3`): `LEGACY_UNBOUND` creatives MUST NEVER settle into the T+3 dynamic calibration pool
    reg.con.execute(
        """
        UPDATE creatives_vault
        SET t3_settled_at = NULL
        WHERE COALESCE(attribution_mode, 'BOUND_VERIFIED') <> 'BOUND_VERIFIED'
          AND t3_settled_at IS NOT NULL
        """
    )

    rows = reg.con.execute(
        """
        SELECT c.global_cr_id, c.target_country, c.created_at, COALESCE(SUM(v.spend_usd), 0) AS sp
        FROM creatives_vault c
        JOIN v_ad_canonical_latest v ON v.global_cr_id = c.global_cr_id
        WHERE c.t3_settled_at IS NULL
          AND COALESCE(c.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
          AND COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
          AND COALESCE(c.cohort_mode, 'standard_abo') <> 'legacy_unverified'
          AND c.created_at <= ?
        GROUP BY c.global_cr_id
        """,
        (cutoff_iso,),
    ).fetchall()

    settled_cnt = 0
    for r in rows:
        c_rule = reg.get_country_rule(r["target_country"] or "US")
        if float(r["sp"] or 0.0) >= float(c_rule["stage2_spend_usd"]):
            reg.con.execute(
                "UPDATE creatives_vault SET t3_settled_at = ? WHERE global_cr_id = ?",
                (now, r["global_cr_id"]),
            )
            settled_cnt += 1
    if settled_cnt:
        reg.con.commit()
    return settled_cnt


def get_enforcement_phase_status(reg: DynamicRegistry) -> dict[str, Any]:
    phase_b_min = reg.get_int("phase_b_min_settled", 50)
    phase_c_min = reg.get_int("phase_c_min_settled", 120)
    min_spearman = reg.get_float("min_backtest_spearman", 0.40)

    settled = reg.con.execute(
        """
        SELECT c.global_cr_id, c.ai_pre_score, c.alpha_score, COALESCE(SUM(v.spend_usd), 0) AS sp
        FROM creatives_vault c
        LEFT JOIN v_ad_canonical_latest v
          ON v.global_cr_id = c.global_cr_id
         AND COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
        WHERE c.t3_settled_at IS NOT NULL
          AND c.ai_pre_score IS NOT NULL
          AND COALESCE(c.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
          AND COALESCE(c.cohort_mode, 'standard_abo') <> 'legacy_unverified'
        GROUP BY c.global_cr_id
        """
    ).fetchall()

    n_settled = len(settled)
    pre_scores = [float(r["ai_pre_score"]) for r in settled]
    perf_scores = [float(r["alpha_score"] or 0.0) for r in settled]
    rho = spearman_rho(pre_scores, perf_scores) if n_settled >= 4 else None

    winner_scores = sorted(float(r["ai_pre_score"]) for r in settled if float(r["alpha_score"] or 0.0) >= 65.0)
    if winner_scores:
        idx = max(0, min(len(winner_scores) - 1, int(len(winner_scores) * 0.45)))
        dynamic_pass_score = round(winner_scores[idx], 1)
    else:
        dynamic_pass_score = 68.0

    cpa_gain_ok = False
    if n_settled >= 6:
        paired = sorted(zip(pre_scores, perf_scores), key=lambda x: x[0])
        mid = len(paired) // 2
        low_mean = sum(x[1] for x in paired[:mid]) / max(1, mid)
        high_mean = sum(x[1] for x in paired[mid:]) / max(1, len(paired) - mid)
        cpa_gain_ok = high_mean >= low_mean * 1.25

    if n_settled < phase_b_min:
        phase = "PHASE_A_ADVISORY"
        phase_label = f"冷启动积累期（已满 72 小时归因稳定 {n_settled}/{phase_b_min} 套 · 效果建议仅提示不卡上新）"
    elif n_settled >= phase_c_min and rho is not None and rho >= min_spearman and cpa_gain_ok:
        phase = "PHASE_C_STRICT"
        phase_label = f"回测严控期（已稳定 {n_settled} 套 · 相关性={rho:.2f} · 动态建议门槛 {dynamic_pass_score} 分）"
    else:
        phase = "PHASE_B_CALIBRATED"
        phase_label = f"数据校准期（已稳定 {n_settled}/{phase_c_min} 套 · 动态门槛 + 每周新创意试错名额）"

    return {
        "phase": phase,
        "phase_label": phase_label,
        "n_settled": n_settled,
        "phase_b_min_settled": phase_b_min,
        "phase_c_min_settled": phase_c_min,
        "spearman_rho": round(rho, 3) if rho is not None else None,
        "min_backtest_spearman": min_spearman,
        "cpa_gain_verified": cpa_gain_ok,
        "dynamic_pass_score": dynamic_pass_score,
        "weekly_explore_ratio": reg.get_float("weekly_explore_ratio", 0.20),
    }


def _extract_creative_features(cv_row: dict[str, Any]) -> set[str]:
    feats: set[str] = set()
    if str(cv_row.get("post_format") or "").upper() == "LINK_CARD" and cv_row.get("headline_text"):
        feats.add("FORMAT_LINK_CARD")
    audit_raw = cv_row.get("ai_audit_json")
    if audit_raw:
        try:
            parsed = json.loads(audit_raw)
            for fk in (parsed.get("detected_features") or []):
                feats.add(str(fk))
        except ValueError:
            pass
    motif = str(cv_row.get("visual_motif") or "").upper()
    if motif in ("KIT_10VIAL", "LAB_VIALS", "CLEANROOM_WAREHOUSE"):
        feats.add("VISUAL_PROVEN_MOTIF")
    if cv_row.get("hook_tag"):
        feats.add(f"STORE_HOOK:{cv_row['hook_tag']}")
    if cv_row.get("selling_point_tag"):
        feats.add(f"STORE_SELL:{cv_row['selling_point_tag']}")
    return feats


def run_weekly_rubric_calibration(reg: DynamicRegistry, force_settle: bool = False) -> dict[str, Any]:
    settle_mature_creatives(reg, force_settle_all_for_admin=force_settle)
    ord_wa_map, _ = _aggregate_orders_and_wa_by_creative(reg)
    be_us = dynamic_breakeven_cpa(reg, "US")["breakeven_cpa_usd"]

    settled_rows = [
        dict(r)
        for r in reg.con.execute(
            """
            SELECT c.*, COALESCE(SUM(v.spend_usd), 0) AS total_spend
            FROM creatives_vault c
            LEFT JOIN v_ad_canonical_latest v
              ON v.global_cr_id = c.global_cr_id
             AND COALESCE(v.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
            WHERE c.t3_settled_at IS NOT NULL
              AND COALESCE(c.attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'
              AND COALESCE(c.cohort_mode, 'standard_abo') <> 'legacy_unverified'
            GROUP BY c.global_cr_id
            """
        ).fetchall()
    ]

    records: list[tuple[set[str], bool]] = []
    for cv in settled_rows:
        cc = cv.get("target_country") or "US"
        be_cpa = dynamic_breakeven_cpa(reg, cc)["breakeven_cpa_usd"] if cc != "US" else be_us
        vstats = ord_wa_map.get(cv["global_cr_id"], {"paid_orders_cnt": 0})
        sp = float(cv["total_spend"] or 0.0)
        is_win = (
            float(cv.get("alpha_score") or 0.0) >= 65.0
            or (vstats["paid_orders_cnt"] > 0 and (sp / vstats["paid_orders_cnt"]) <= be_cpa)
            or cv.get("lifecycle_state") == "TOP10_ACTIVE"
        )
        records.append((_extract_creative_features(cv), is_win))

    now = utc_now_iso()
    rubric_rows = [dict(r) for r in reg.con.execute("SELECT * FROM scoring_rubric_weights ORDER BY feature_category, feature_key").fetchall()]
    proposals: list[dict[str, Any]] = []

    for rw in rubric_rows:
        if rw["rule_tier"] == "HARD_IMMUTABLE":
            continue
        fkey = rw["feature_key"]
        init_w = float(rw["initial_weight"])
        hits = [win for fset, win in records if fkey in fset]
        misses = [win for fset, win in records if fkey not in fset]
        emp_n = len(hits)

        if emp_n < 10 or not records:
            proposed = init_w
            win_hit = (sum(1 for w in hits if w) / emp_n) if emp_n else None
            lift = 1.0
        else:
            win_hit = (sum(1 for w in hits if w) + 0.5) / (emp_n + 1.0)
            win_miss = (sum(1 for w in misses if w) + 0.5) / (len(misses) + 1.0)
            lift = win_hit / max(0.05, win_miss)
            lam = _clamp(emp_n / 40.0, 0.0, 1.0)
            emp_weight = init_w * _clamp(lift, 0.2, 2.2)
            proposed = round((1.0 - lam) * init_w + lam * emp_weight, 2)

        reg.con.execute(
            """
            UPDATE scoring_rubric_weights
            SET proposed_weight = ?, empirical_n = ?, empirical_win_rate = ?, lift_vs_baseline = ?, last_calibrated_at = ?
            WHERE feature_key = ?
            """,
            (proposed, emp_n, round(win_hit, 4) if win_hit is not None else None, round(lift, 3), now, fkey),
        )
        proposals.append(
            {
                "feature_key": fkey,
                "description_cn": rw["description_cn"],
                "initial_weight": init_w,
                "active_weight": float(rw["active_weight"]),
                "proposed_weight": proposed,
                "empirical_n": emp_n,
                "empirical_win_rate": round(win_hit, 3) if win_hit is not None else None,
                "lift_vs_baseline": round(lift, 2),
                "rubric_version": int(rw["rubric_version"] or 1),
            }
        )

    reg.con.commit()
    return {
        "calibrated_at": now,
        "settled_pool_count": len(records),
        "phase_status": get_enforcement_phase_status(reg),
        "proposals": proposals,
    }


def approve_proposed_weights(reg: DynamicRegistry) -> dict[str, Any]:
    now = utc_now_iso()
    reg.con.execute(
        """
        UPDATE scoring_rubric_weights
        SET active_weight = COALESCE(proposed_weight, active_weight),
            rubric_version = rubric_version + 1,
            last_calibrated_at = ?
        WHERE rule_tier = 'SOFT_DYNAMIC'
        """,
        (now,),
    )
    reg.con.commit()
    ver = reg.con.execute("SELECT MAX(rubric_version) AS v FROM scoring_rubric_weights").fetchone()["v"]
    return {"ok": True, "new_rubric_version": int(ver or 1), "approved_at": now}


def rollback_weights_to_initial(reg: DynamicRegistry) -> dict[str, Any]:
    now = utc_now_iso()
    reg.con.execute(
        """
        UPDATE scoring_rubric_weights
        SET active_weight = initial_weight,
            proposed_weight = initial_weight,
            rubric_version = rubric_version + 1,
            last_calibrated_at = ?
        WHERE rule_tier = 'SOFT_DYNAMIC'
        """,
        (now,),
    )
    reg.con.commit()
    ver = reg.con.execute("SELECT MAX(rubric_version) AS v FROM scoring_rubric_weights").fetchone()["v"]
    return {"ok": True, "new_rubric_version": int(ver or 1), "rolled_back_at": now}
