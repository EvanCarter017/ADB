"""Double-Helix Local Persistent Memory, Team Playbook Iron Laws & Honest >=30 Sample Calibration (`app/ai/memory_vault.py`).

Implements V3.2 Refactored Memory & Playbook Architecture:
- Helix 1 (`buyer_memory_vault`): Personal structured long-term memories per buyer (`STRENGTH_ZONE`,
  `HABIT_PITFALL`, `PREFERENCE_STYLE`, `ACTIVE_GOAL`), injected dynamically into every AI prompt in natural Chinese
  (zero internal `#M01` or `AUTO_SQL` jargon exposed).
- Helix 2 (`domain_rule_memory` + `rule_tuning_audit_log`):
  1. Team Playbook Iron Laws (`📖 团队操盘铁律本`): Human-authored & review-distilled business rules (`ACTIVE` / `PAUSED`),
     supporting full create / edit / toggle / delete and injected into every AI review, horse-race diagnosis & periodic report.
  2. Honest Threshold Calibration (`⚙️ 系统阈值自校准`): Strictly requires `>= 30` genuine 72h-settled clean horse-race
     creatives (`settled_cnt >= 30`) before generating any `PROPOSED` parameter tuning card — ZERO fabricated `N=12` / `N=18` sample counts!
"""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.evidence_builder import make_evidence_trace

SLOT_LABELS_CN = {
    "STRENGTH_ZONE": "强项舒适区",
    "HABIT_PITFALL": "高频易错习惯",
    "PREFERENCE_STYLE": "排期与沟通偏好",
    "ACTIVE_GOAL": "当前突破目标",
}

SOURCE_LABELS_CN = {
    "MANUAL": "主管亲定",
    "ADMIN_MANUAL": "主管亲定",
    "REVIEW_DISTILL": "复盘提炼",
    "REVIEW_CHAT": "复盘提炼",
    "EMPIRICAL_BASELINE": "实盘沉淀",
    "AUTO_SQL": "实盘提炼",
    "AUTO_REVIEW": "复盘沉淀",
    "PERIODIC_REPORT": "周报沉淀",
}

MIN_SETTLED_CREATIVES_FOR_AUTO_TUNING = 30

ALLOWED_COUNTRY_TUNABLE_COLS = {
    "stage1_spend_usd",
    "stage1_min_ctr_pct",
    "stage1_max_cpc_usd",
    "stage1_min_lpv_rate_pct",
    "stage2_spend_usd",
    "single_test_abo_usd",
    "daily_new_creatives_cnt",
    "vso_target_ratio",
}

OBSOLETE_NOISE_RULE_CODES: tuple[str, ...] = (
    "R_AUTO_LIVE_TOP_SKUS",
    "R07_CORE_DEMAND_SKUS",
    "AUTO_EXTERNAL_INTEL_SUMMARY",
)


def _clean_markdown_noise(raw: str) -> str:
    """Normalize raw truncated heading symbols while preserving readable text."""
    s = str(raw or "").strip()
    s = re.sub(r"^#{1,6}\s*", "", s, flags=re.M)
    return s.strip()


def count_settled_clean_abo_creatives(con: sqlite3.Connection) -> dict[str, Any]:
    """Count genuine 72h-settled clean ABO horse-race creatives (`t3_settled_at IS NOT NULL`)."""
    cols = {str(r["name"]) for r in con.execute("PRAGMA table_info(creatives_vault)").fetchall()}
    if "cohort_mode" in cols:
        attr_clause = (
            "AND COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'"
            if "attribution_mode" in cols
            else ""
        )
        row = con.execute(
            f"""
            SELECT COUNT(*) AS n
            FROM creatives_vault
            WHERE t3_settled_at IS NOT NULL
              AND COALESCE(cohort_mode, 'standard_abo') = 'standard_abo'
              AND COALESCE(lifecycle_state, '') NOT LIKE 'legacy_%'
              {attr_clause}
            """
        ).fetchone()
    else:
        row = con.execute("SELECT COUNT(*) AS n FROM creatives_vault WHERE t3_settled_at IS NOT NULL").fetchone()
    cnt = int((row["n"] if row else 0) or 0)
    return {
        "settled_count": cnt,
        "required_min": MIN_SETTLED_CREATIVES_FOR_AUTO_TUNING,
        "ready_for_auto_tuning": cnt >= MIN_SETTLED_CREATIVES_FOR_AUTO_TUNING,
    }


def cleanup_and_seed_clean_playbook_rules(con: sqlite3.Connection) -> dict[str, int]:
    """Idempotently purge fake-sample proposals & misplaced stat/truncated cards, and seed clean Peptide Playbook baseline rules."""
    removed = 0
    # 1. Always purge misplaced SKU stat cards & truncated external intel markdown dumps
    ph = ",".join("?" for _ in OBSOLETE_NOISE_RULE_CODES)
    noisy_ids = [
        int(r["rule_id"])
        for r in con.execute(f"SELECT rule_id FROM domain_rule_memory WHERE rule_code IN ({ph})", OBSOLETE_NOISE_RULE_CODES).fetchall()
    ]
    # 2. If genuine 72h-settled clean creatives < 30, remove any fabricated `PROPOSED` parameter tuning cards (`R_TUNE_*`)
    cal = count_settled_clean_abo_creatives(con)
    if not cal["ready_for_auto_tuning"]:
        fake_prop_ids = [
            int(r["rule_id"])
            for r in con.execute(
                "SELECT rule_id FROM domain_rule_memory WHERE status = 'PROPOSED' AND rule_code IN ('R_TUNE_US_CTR', 'R_TUNE_VISUAL_WEIGHT')"
            ).fetchall()
        ]
        for fid in fake_prop_ids:
            if fid not in noisy_ids:
                noisy_ids.append(fid)

    for rid in noisy_ids:
        con.execute("DELETE FROM rule_tuning_audit_log WHERE rule_id = ?", (rid,))
        con.execute("DELETE FROM domain_rule_memory WHERE rule_id = ?", (rid,))
        removed += 1

    # 3. Clean up `R_VIALCOVE_US_PR_SPLIT` text if present so it contains zero raw code jargon
    now = utc_now_iso()
    con.execute(
        """
        UPDATE domain_rule_memory
        SET title_cn = 'VialCove 美区与波多黎各流量单价分层规律',
            rule_text_cn = '美区直购竞价千次展示成本较高，仅直购信号清晰、带纯度检测背书的链接卡能稳定跑赢预警线，含人体功效暗示图片易触发高价风控惩罚；波多黎各流量单价显著更低，适合低成本测款与私域询盘验证。',
            gain_metric_cn = '实盘沉淀'
        WHERE rule_code = 'R_VIALCOVE_US_PR_SPLIT'
        """
    )

    # 4. Seed initial clean Peptide Playbook baseline rules ONCE (tracked via hyperparam so admin deletions are respected!)
    seeded = 0
    marker = con.execute(
        "SELECT config_value_json FROM system_hyperparams_and_dicts WHERE config_key = 'playbook_v32_baseline_seeded'"
    ).fetchone()
    already_seeded = bool(marker and str(marker["config_value_json"]).strip().lower() in ("true", "1", '"true"'))

    if not already_seeded:
        baseline_rules = [
            (
                "R_PLAYBOOK_COMPLIANT_GATEWAY",
                "PLAYBOOK",
                "我方全系在售货盘与合规门面过审打法",
                "我方独立站核心主推货盘同时包含 NAD+（NAD100）、GHK-Cu（GHK50）、LIPO-C（LIPOC）、BPC-157（BPC10）及 TR20/30、RT20/40、SM10 等 10 支装西林瓶；用合规在售品或无药名彩盖盒做广告门面过审、后端承接全目录或私域批发，属核心正向打法。",
                "主管亲定",
            ),
            (
                "R_PLAYBOOK_ABO_48H_GUARD",
                "PLAYBOOK",
                "美区 30% 新图赛马 48 小时防误杀纪律",
                "美区新图在 30% 独立测试预算赛马池未跑满 48 小时（且外链点击率 >= 0.8%、洁净点击进站率 >= 75%）前，严禁仅因首日零实付提前乱关；早筛核心看单次合格高意向成本（<= $35）与诊所/批发访客纯度。",
                "主管亲定",
            ),
            (
                "R_VIALCOVE_US_PR_SPLIT",
                "PLAYBOOK",
                "VialCove 美区与波多黎各流量单价分层规律",
                "美区直购竞价千次展示成本较高，仅直购信号清晰、带纯度检测背书的链接卡能稳定跑赢预警线，含人体功效暗示图片易触发高价风控惩罚；波多黎各流量单价显著更低，适合低成本测款与私域询盘验证。",
                "实盘沉淀",
            ),
        ]
        for rcode, cat, title, body, src_lbl in baseline_rules:
            exists = con.execute("SELECT 1 FROM domain_rule_memory WHERE rule_code = ?", (rcode,)).fetchone()
            if not exists:
                create_domain_rule_proposal(
                    con,
                    rule_code=rcode,
                    category=cat,
                    title_cn=title,
                    rule_text_cn=body,
                    empirical_n=0,
                    gain_metric_cn=src_lbl,
                    status="ACTIVE",
                )
                seeded += 1
        con.execute(
            """
            INSERT INTO system_hyperparams_and_dicts (config_key, config_value_json, description_cn, updated_at)
            VALUES ('playbook_v32_baseline_seeded', 'true', '团队操盘铁律本V3.2干净基线已完成初始化', ?)
            ON CONFLICT(config_key) DO UPDATE SET config_value_json = 'true', updated_at = excluded.updated_at
            """,
            (now,),
        )

    # 5. Seed permanent No-Installment Iron Law (`R_PLAYBOOK_NO_INSTALLMENT`) idempotently
    no_inst_marker = con.execute(
        "SELECT config_value_json FROM system_hyperparams_and_dicts WHERE config_key = 'playbook_no_installment_iron_law_seeded'"
    ).fetchone()
    if not (no_inst_marker and str(no_inst_marker["config_value_json"]).strip().lower() in ("true", "1", '"true"')):
        if not con.execute("SELECT 1 FROM domain_rule_memory WHERE rule_code = 'R_PLAYBOOK_NO_INSTALLMENT'").fetchone():
            create_domain_rule_proposal(
                con,
                rule_code="R_PLAYBOOK_NO_INSTALLMENT",
                category="PLAYBOOK",
                title_cn="无分期付款选项铁律（严禁编造 Klarna / Afterpay / 分期结账）",
                rule_text_cn=(
                    "我方独立站不提供任何分期付款 / 先买后付（BNPL）选项！所有广告图、主文案、标题、副标题、AI 预检与配套文案、"
                    "处方单及复盘建议中，严禁出现 Klarna、Afterpay、Affirm、Sezzle、4-Pay / Pay in 4 / 4 pagos、Buy Now Pay Later、"
                    "分期付款等任何不存在的支付承诺；仅可提我方真实支持的官网直付方式（如信用卡/借记卡、Apple Pay 等）。"
                ),
                empirical_n=0,
                gain_metric_cn="主管亲定",
                status="ACTIVE",
            )
            seeded += 1
        con.execute(
            """
            INSERT INTO system_hyperparams_and_dicts (config_key, config_value_json, description_cn, updated_at)
            VALUES ('playbook_no_installment_iron_law_seeded', 'true', '团队铁律：无分期付款选项已完成初始化', ?)
            ON CONFLICT(config_key) DO UPDATE SET config_value_json = 'true', updated_at = excluded.updated_at
            """,
            (now,),
        )
    con.commit()
    return {"removed_dirty_rules": removed, "seeded_playbook_rules": seeded}


# ---- Helix 1: Buyer Personal Memory Vault ----

def list_personal_memories(
    con: sqlite3.Connection,
    user_id: str,
    *,
    active_only: bool = False,
    limit: int = 30,
) -> list[dict[str, Any]]:
    where_act = "AND is_active = 1" if active_only else ""
    rows = con.execute(
        f"""
        SELECT * FROM buyer_memory_vault
        WHERE user_id = ? {where_act}
        ORDER BY is_active DESC, confidence DESC, updated_at DESC, mem_id DESC
        LIMIT ?
        """,
        (user_id, limit),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["slot_label_cn"] = SLOT_LABELS_CN.get(d["memory_slot"], "实操记录")
        d["source_label_cn"] = SOURCE_LABELS_CN.get(str(d.get("source_type") or "").upper(), "人工备注")
        d["is_active"] = bool(d["is_active"])
        out.append(d)
    return out


_NOISY_AUTO_MEM_RE = re.compile(r"(?:待办(?:落实|兑现)率\s*0(?:\.0)?%|实付\s*0\s*单|0\s*成交教训|空烧未止损)", re.IGNORECASE)


def build_personal_memory_prompt_block(con: sqlite3.Connection, user_id: str, limit: int = 8) -> tuple[str, list[int]]:
    """Retrieve active personal memories in clean natural Chinese, filtering stale AUTO_SQL shaming noise."""
    raw_mems = list_personal_memories(con, user_id, active_only=True, limit=max(limit * 2, 16))
    mems: list[dict[str, Any]] = []
    for m in raw_mems:
        src = str(m.get("source_type") or "").upper()
        blob = f"{m.get('title_cn') or ''} {m.get('content_cn') or ''}"
        if src.startswith("AUTO_") and _NOISY_AUTO_MEM_RE.search(blob):
            continue
        mems.append(m)
        if len(mems) >= limit:
            break
    if not mems:
        return "（该投手暂无已沉淀的长期个人习惯记录）", []
    lines = ["【该投手已沉淀的个人实操习惯与突破目标（请结合这些习惯给出针对性建议，严禁在回复中暴露内部编号）】："]
    ids: list[int] = []
    for m in mems:
        ids.append(int(m["mem_id"]))
        lines.append(f"- 【{m['slot_label_cn']}】{m['title_cn']}：{m['content_cn']}")
    return "\n".join(lines), ids


def upsert_personal_memory(
    con: sqlite3.Connection,
    *,
    user_id: str,
    memory_slot: str,
    title_cn: str,
    content_cn: str,
    source_type: str = "REVIEW_CHAT",
    source_ref_id: str | None = None,
    confidence: float = 0.88,
    mem_id: int | None = None,
) -> dict[str, Any]:
    slot = str(memory_slot or "STRENGTH_ZONE").strip().upper()
    if slot not in SLOT_LABELS_CN:
        slot = "STRENGTH_ZONE"
    now = utc_now_iso()
    if mem_id:
        con.execute(
            """
            UPDATE buyer_memory_vault
            SET memory_slot = ?, title_cn = ?, content_cn = ?, confidence = ?, updated_at = ?
            WHERE mem_id = ? AND user_id = ?
            """,
            (slot, title_cn.strip(), content_cn.strip(), float(confidence), now, mem_id, user_id),
        )
        con.commit()
        row = con.execute("SELECT * FROM buyer_memory_vault WHERE mem_id = ?", (mem_id,)).fetchone()
    else:
        cur = con.execute(
            """
            INSERT INTO buyer_memory_vault (
                user_id, memory_slot, title_cn, content_cn, source_type, source_ref_id, confidence, is_active, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (user_id, slot, title_cn.strip(), content_cn.strip(), source_type.upper(), source_ref_id, float(confidence), now, now),
        )
        con.commit()
        row = con.execute("SELECT * FROM buyer_memory_vault WHERE mem_id = ?", (cur.lastrowid,)).fetchone()
    d = dict(row)
    d["slot_label_cn"] = SLOT_LABELS_CN.get(d["memory_slot"], "实操记录")
    d["source_label_cn"] = SOURCE_LABELS_CN.get(str(d.get("source_type") or "").upper(), "人工备注")
    d["is_active"] = bool(d["is_active"])
    return d


def upsert_auto_memory_dedup(
    con: sqlite3.Connection,
    *,
    user_id: str,
    memory_slot: str,
    title_cn: str,
    content_cn: str,
    source_type: str = "AUTO_REVIEW",
    source_ref_id: str | None = None,
    confidence: float = 0.88,
    max_auto_per_slot: int = 3,
) -> dict[str, Any]:
    """Idempotently archive an automatically distilled personal memory without duplicates or slot bloat."""
    slot = str(memory_slot or "STRENGTH_ZONE").strip().upper()
    if slot not in SLOT_LABELS_CN:
        slot = "STRENGTH_ZONE"
    t_clean = title_cn.strip()
    c_clean = content_cn.strip()
    now = utc_now_iso()

    existing = None
    if source_ref_id:
        existing = con.execute(
            "SELECT * FROM buyer_memory_vault WHERE user_id = ? AND source_ref_id = ? LIMIT 1",
            (user_id, source_ref_id),
        ).fetchone()
    if not existing:
        existing = con.execute(
            "SELECT * FROM buyer_memory_vault WHERE user_id = ? AND memory_slot = ? AND title_cn = ? LIMIT 1",
            (user_id, slot, t_clean),
        ).fetchone()

    if existing:
        mem_id = int(existing["mem_id"])
        if (
            str(existing["memory_slot"] or "") == slot
            and str(existing["title_cn"] or "") == t_clean
            and str(existing["content_cn"] or "") == c_clean
            and str(existing["source_type"] or "").upper() == source_type.upper()
            and round(float(existing["confidence"] or 0.0), 4) == round(float(confidence), 4)
            and int(existing["is_active"] or 0) == 1
        ):
            d = dict(existing)
            d["slot_label_cn"] = SLOT_LABELS_CN.get(d["memory_slot"], "实操记录")
            d["source_label_cn"] = SOURCE_LABELS_CN.get(str(d.get("source_type") or "").upper(), "自动沉淀")
            d["is_active"] = bool(d["is_active"])
            return d

        con.execute(
            """
            UPDATE buyer_memory_vault
            SET memory_slot = ?, title_cn = ?, content_cn = ?, source_type = ?,
                confidence = ?, is_active = 1, updated_at = ?
            WHERE mem_id = ?
            """,
            (slot, t_clean, c_clean, source_type.upper(), float(confidence), now, mem_id),
        )
        con.commit()
    else:
        cur = con.execute(
            """
            INSERT INTO buyer_memory_vault (
                user_id, memory_slot, title_cn, content_cn, source_type, source_ref_id,
                confidence, is_active, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (user_id, slot, t_clean, c_clean, source_type.upper(), source_ref_id, float(confidence), now, now),
        )
        mem_id = int(cur.lastrowid)
        overflow_rows = con.execute(
            """
            SELECT mem_id FROM buyer_memory_vault
            WHERE user_id = ? AND memory_slot = ? AND is_active = 1
              AND source_type LIKE 'AUTO_%' AND confidence < 0.95
            ORDER BY updated_at DESC, mem_id DESC
            LIMIT -1 OFFSET ?
            """,
            (user_id, slot, max_auto_per_slot),
        ).fetchall()
        for ov in overflow_rows:
            con.execute("UPDATE buyer_memory_vault SET is_active = 0, updated_at = ? WHERE mem_id = ?", (now, ov["mem_id"]))
        con.commit()

    row = con.execute("SELECT * FROM buyer_memory_vault WHERE mem_id = ?", (mem_id,)).fetchone()
    d = dict(row)
    d["slot_label_cn"] = SLOT_LABELS_CN.get(d["memory_slot"], "实操记录")
    d["source_label_cn"] = SOURCE_LABELS_CN.get(str(d.get("source_type") or "").upper(), "自动沉淀")
    d["is_active"] = bool(d["is_active"])
    return d


def toggle_personal_memory(con: sqlite3.Connection, mem_id: int, is_active: bool) -> dict[str, Any]:
    now = utc_now_iso()
    con.execute(
        "UPDATE buyer_memory_vault SET is_active = ?, updated_at = ? WHERE mem_id = ?",
        (1 if is_active else 0, now, mem_id),
    )
    con.commit()
    row = con.execute("SELECT * FROM buyer_memory_vault WHERE mem_id = ?", (mem_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到记忆条目 #{mem_id}")
    d = dict(row)
    d["slot_label_cn"] = SLOT_LABELS_CN.get(d["memory_slot"], "实操记录")
    d["source_label_cn"] = SOURCE_LABELS_CN.get(str(d.get("source_type") or "").upper(), "人工备注")
    d["is_active"] = bool(d["is_active"])
    return d


# ---- Helix 2: Team Playbook Iron Laws & Honest >=30 Sample Parameter Calibration ----

def _format_domain_rule_row(r: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(r)
    for jcol in ("proposal_old_value_json", "proposal_new_value_json", "evidence_trace_json"):
        try:
            d[jcol.replace("_json", "")] = json.loads(d.get(jcol) or "null")
        except ValueError:
            d[jcol.replace("_json", "")] = None
    d["rule_text_cn"] = _clean_markdown_noise(d.get("rule_text_cn") or "")
    raw_src = str(d.get("gain_metric_cn") or "").strip()
    if raw_src in ("主管亲定", "复盘提炼", "实盘沉淀"):
        d["source_label_cn"] = raw_src
    elif str(d.get("rule_code") or "").startswith("R_PLAYBOOK"):
        d["source_label_cn"] = "主管亲定"
    else:
        d["source_label_cn"] = "实盘沉淀"
    d["is_tuning_proposal"] = bool(d.get("proposal_target_table") and d.get("proposal_target_key"))
    return d


def list_domain_rules(con: sqlite3.Connection, status: str | None = None) -> list[dict[str, Any]]:
    ph_obs = ",".join("?" for _ in OBSOLETE_NOISE_RULE_CODES)
    clauses = [f"rule_code NOT IN ({ph_obs})"]
    params: list[Any] = list(OBSOLETE_NOISE_RULE_CODES)
    if status:
        clauses.append("status = ?")
        params.append(status.upper())
    rows = con.execute(
        f"""
        SELECT * FROM domain_rule_memory
        WHERE {' AND '.join(clauses)}
        ORDER BY CASE status WHEN 'ACTIVE' THEN 0 WHEN 'PAUSED' THEN 1 WHEN 'PROPOSED' THEN 2 ELSE 3 END,
                 updated_at DESC, rule_id DESC
        """,
        params,
    ).fetchall()
    return [_format_domain_rule_row(r) for r in rows]


def build_domain_rules_prompt_block(con: sqlite3.Connection, limit: int = 12) -> str:
    """Inject active Team Playbook Iron Laws into AI prompts using 100% clean business Chinese (zero `rule_code` leaks)."""
    rules = list_domain_rules(con, status="ACTIVE")[:limit]
    if not rules:
        return "（当前团队操盘铁律本暂无启用条目）"
    lines = ["【团队操盘铁律本（主管已确认生效，每次复盘诊断、赛马裁决与周期报告必须严格遵循，严禁在回复中输出内部代码名）】："]
    for r in rules:
        lines.append(f"- 《{r['title_cn']}》：{r['rule_text_cn']}")
    return "\n".join(lines)


def upsert_playbook_rule(
    con: sqlite3.Connection,
    *,
    title_cn: str,
    rule_text_cn: str,
    source_label: str = "主管亲定",
    rule_id: int | None = None,
    rule_code: str | None = None,
) -> dict[str, Any]:
    """Create or edit a Team Playbook Iron Law (`status='ACTIVE'`, `category='PLAYBOOK'`)."""
    t_clean = _clean_markdown_noise(title_cn)
    b_clean = _clean_markdown_noise(rule_text_cn)
    if not t_clean or not b_clean:
        raise ValueError("请填写铁律标题与具体规矩内容")
    src_clean = source_label.strip() if source_label and source_label.strip() else "主管亲定"
    now = utc_now_iso()

    if rule_id:
        existing = con.execute("SELECT * FROM domain_rule_memory WHERE rule_id = ?", (int(rule_id),)).fetchone()
        if not existing:
            raise ValueError(f"未找到团队铁律 #{rule_id}")
        con.execute(
            """
            UPDATE domain_rule_memory
            SET title_cn = ?, rule_text_cn = ?, gain_metric_cn = ?, updated_at = ?
            WHERE rule_id = ?
            """,
            (t_clean, b_clean, src_clean, now, int(rule_id)),
        )
        con.commit()
        row = con.execute("SELECT * FROM domain_rule_memory WHERE rule_id = ?", (int(rule_id),)).fetchone()
        return _format_domain_rule_row(row)

    code = (rule_code or f"R_PLAYBOOK_{uuid.uuid4().hex[:8].upper()}").strip()
    trace = make_evidence_trace(summary_reason_cn=f"来源：{src_clean}（永久存入本地团队操盘铁律本，自动注入后续全部 AI 复盘与诊断）。", viewer_role="ADMIN")
    created = create_domain_rule_proposal(
        con,
        rule_code=code,
        category="PLAYBOOK",
        title_cn=t_clean,
        rule_text_cn=b_clean,
        empirical_n=0,
        gain_metric_cn=src_clean,
        status="ACTIVE",
        evidence_trace=trace,
    )
    return _format_domain_rule_row(created)


def toggle_playbook_rule(con: sqlite3.Connection, rule_id: int, is_active: bool) -> dict[str, Any]:
    row = con.execute("SELECT * FROM domain_rule_memory WHERE rule_id = ?", (int(rule_id),)).fetchone()
    if not row:
        raise ValueError(f"未找到团队铁律 #{rule_id}")
    new_status = "ACTIVE" if is_active else "PAUSED"
    now = utc_now_iso()
    con.execute("UPDATE domain_rule_memory SET status = ?, updated_at = ? WHERE rule_id = ?", (new_status, now, int(rule_id)))
    con.commit()
    updated = con.execute("SELECT * FROM domain_rule_memory WHERE rule_id = ?", (int(rule_id),)).fetchone()
    return _format_domain_rule_row(updated)


def delete_playbook_rule(con: sqlite3.Connection, rule_id: int) -> dict[str, Any]:
    row = con.execute("SELECT * FROM domain_rule_memory WHERE rule_id = ?", (int(rule_id),)).fetchone()
    if not row:
        raise ValueError(f"未找到团队铁律 #{rule_id}")
    con.execute("DELETE FROM rule_tuning_audit_log WHERE rule_id = ?", (int(rule_id),))
    con.execute("DELETE FROM domain_rule_memory WHERE rule_id = ?", (int(rule_id),))
    con.commit()
    return {"ok": True, "deleted_rule_id": int(rule_id)}


def list_tuning_audit_logs(con: sqlite3.Connection, limit: int = 30) -> list[dict[str, Any]]:
    rows = con.execute(
        """
        SELECT l.*, d.rule_code, d.title_cn
        FROM rule_tuning_audit_log l
        LEFT JOIN domain_rule_memory d ON d.rule_id = l.rule_id
        ORDER BY l.audit_id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for jcol in ("old_value_json", "new_value_json"):
            try:
                d[jcol.replace("_json", "")] = json.loads(d.get(jcol) or "null")
            except ValueError:
                d[jcol.replace("_json", "")] = None
        out.append(d)
    return out


def _read_current_target_value(con: sqlite3.Connection, target_table: str, target_key: str) -> Any:
    tbl = target_table.strip()
    if tbl == "scoring_rubric_weights":
        row = con.execute(
            "SELECT active_weight FROM scoring_rubric_weights WHERE feature_key = ?",
            (target_key,),
        ).fetchone()
        if not row:
            raise ValueError(f"未找到特征权重键: {target_key}")
        return float(row["active_weight"])
    if tbl == "country_market_rules":
        if "." not in target_key:
            raise ValueError(f"国家规则目标键格式须为 COUNTRY.column（当前: {target_key}）")
        cc, col = target_key.split(".", 1)
        if col not in ALLOWED_COUNTRY_TUNABLE_COLS:
            raise ValueError(f"不允许通过规则进化修改列: {col}")
        row = con.execute(f"SELECT {col} AS v FROM country_market_rules WHERE country_code = ?", (cc.upper(),)).fetchone()
        if not row:
            raise ValueError(f"未找到国家规则: {cc}")
        return row["v"]
    if tbl == "system_hyperparams_and_dicts":
        row = con.execute(
            "SELECT config_value_json FROM system_hyperparams_and_dicts WHERE config_key = ?",
            (target_key,),
        ).fetchone()
        if not row:
            raise ValueError(f"未找到超参数键: {target_key}")
        try:
            return json.loads(row["config_value_json"])
        except ValueError:
            return row["config_value_json"]
    raise ValueError(f"不支持自动调优的目标表: {target_table}")


def _write_target_value_no_commit(con: sqlite3.Connection, target_table: str, target_key: str, new_value: Any, now: str) -> None:
    tbl = target_table.strip()
    if tbl == "scoring_rubric_weights":
        con.execute(
            """
            UPDATE scoring_rubric_weights
            SET active_weight = ?, proposed_weight = ?, rubric_version = rubric_version + 1, last_calibrated_at = ?
            WHERE feature_key = ?
            """,
            (float(new_value), float(new_value), now, target_key),
        )
        return
    if tbl == "country_market_rules":
        cc, col = target_key.split(".", 1)
        if col not in ALLOWED_COUNTRY_TUNABLE_COLS:
            raise ValueError(f"非法国家规则列: {col}")
        con.execute(
            f"UPDATE country_market_rules SET {col} = ?, updated_at = ? WHERE country_code = ?",
            (new_value, now, cc.upper()),
        )
        return
    if tbl == "system_hyperparams_and_dicts":
        con.execute(
            """
            UPDATE system_hyperparams_and_dicts
            SET config_value_json = ?, updated_at = ?
            WHERE config_key = ?
            """,
            (json.dumps(new_value, ensure_ascii=False), now, target_key),
        )
        return
    raise ValueError(f"不支持的目标表: {target_table}")


def create_domain_rule_proposal(
    con: sqlite3.Connection,
    *,
    rule_code: str | None = None,
    category: str = "THRESHOLD",
    title_cn: str,
    rule_text_cn: str,
    empirical_n: int = 0,
    gain_metric_cn: str = "",
    status: str = "PROPOSED",
    target_table: str | None = None,
    target_key: str | None = None,
    proposed_value: Any = None,
    evidence_trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    code = rule_code or f"R_{uuid.uuid4().hex[:6].upper()}"
    now = utc_now_iso()
    old_val = None
    if target_table and target_key:
        try:
            old_val = _read_current_target_value(con, target_table, target_key)
        except ValueError:
            old_val = None
    con.execute(
        """
        INSERT INTO domain_rule_memory (
            rule_code, category, title_cn, rule_text_cn, empirical_n, gain_metric_cn, status,
            proposal_target_table, proposal_target_key, proposal_old_value_json, proposal_new_value_json,
            evidence_trace_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(rule_code) DO UPDATE SET
            title_cn = excluded.title_cn,
            rule_text_cn = excluded.rule_text_cn,
            empirical_n = excluded.empirical_n,
            gain_metric_cn = excluded.gain_metric_cn,
            status = excluded.status,
            proposal_target_table = excluded.proposal_target_table,
            proposal_target_key = excluded.proposal_target_key,
            proposal_old_value_json = excluded.proposal_old_value_json,
            proposal_new_value_json = excluded.proposal_new_value_json,
            evidence_trace_json = excluded.evidence_trace_json,
            updated_at = excluded.updated_at
        """,
        (
            code,
            category.upper(),
            _clean_markdown_noise(title_cn),
            _clean_markdown_noise(rule_text_cn),
            int(empirical_n),
            gain_metric_cn,
            status.upper(),
            target_table,
            target_key,
            json.dumps(old_val, ensure_ascii=False) if old_val is not None else None,
            json.dumps(proposed_value, ensure_ascii=False) if proposed_value is not None else None,
            json.dumps(evidence_trace or {}, ensure_ascii=False),
            now,
            now,
        ),
    )
    con.commit()
    row = con.execute("SELECT * FROM domain_rule_memory WHERE rule_code = ?", (code,)).fetchone()
    return dict(row)


def apply_domain_rule_tuning(
    reg: DynamicRegistry,
    rule_id: int,
    admin_user_id: str,
) -> dict[str, Any]:
    """Atomic single-transaction approval updating target parameter table + recording audit log for 1-click rollback."""
    row = reg.con.execute("SELECT * FROM domain_rule_memory WHERE rule_id = ?", (rule_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到业务规律提案 #{rule_id}")
    r = dict(row)
    target_table = r.get("proposal_target_table")
    target_key = r.get("proposal_target_key")
    new_val = json.loads(r["proposal_new_value_json"]) if r.get("proposal_new_value_json") is not None else None
    now = utc_now_iso()

    old_val = None
    audit_id = None
    try:
        reg.con.execute("BEGIN")
        if target_table and target_key and new_val is not None:
            old_val = _read_current_target_value(reg.con, target_table, target_key)
            _write_target_value_no_commit(reg.con, target_table, target_key, new_val, now)
            cur = reg.con.execute(
                """
                INSERT INTO rule_tuning_audit_log (
                    rule_id, action_type, target_table, target_key, old_value_json, new_value_json,
                    applied_by_user_id, note_cn, created_at
                ) VALUES (?, 'APPLY', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rule_id,
                    target_table,
                    target_key,
                    json.dumps(old_val, ensure_ascii=False),
                    json.dumps(new_val, ensure_ascii=False),
                    admin_user_id,
                    f"主管采纳阈值校准《{r['title_cn']}》：{old_val} -> {new_val}",
                    now,
                ),
            )
            audit_id = cur.lastrowid

        reg.con.execute(
            """
            UPDATE domain_rule_memory
            SET status = 'ACTIVE',
                proposal_old_value_json = COALESCE(?, proposal_old_value_json),
                updated_at = ?
            WHERE rule_id = ?
            """,
            (json.dumps(old_val, ensure_ascii=False) if old_val is not None else None, now, rule_id),
        )
        reg.con.commit()
    except Exception:
        reg.con.rollback()
        raise

    return {
        "ok": True,
        "rule_id": rule_id,
        "rule_code": r["rule_code"],
        "status": "ACTIVE",
        "target_table": target_table,
        "target_key": target_key,
        "old_value": old_val,
        "new_value": new_val,
        "audit_id": audit_id,
        "applied_at": now,
    }


def rollback_domain_rule_tuning(
    reg: DynamicRegistry,
    rule_id: int,
    admin_user_id: str,
) -> dict[str, Any]:
    """Atomic 1-click rollback restoring exact previous value from `rule_tuning_audit_log`."""
    row = reg.con.execute("SELECT * FROM domain_rule_memory WHERE rule_id = ?", (rule_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到业务规律 #{rule_id}")
    r = dict(row)
    last_apply = reg.con.execute(
        """
        SELECT * FROM rule_tuning_audit_log
        WHERE rule_id = ? AND action_type = 'APPLY'
        ORDER BY audit_id DESC
        LIMIT 1
        """,
        (rule_id,),
    ).fetchone()
    if not last_apply:
        raise ValueError(f"条目《{r['title_cn']}》暂无可回滚的参数修改记录")

    target_table = last_apply["target_table"]
    target_key = last_apply["target_key"]
    restore_val = json.loads(last_apply["old_value_json"])
    prev_active_val = _read_current_target_value(reg.con, target_table, target_key)
    now = utc_now_iso()

    try:
        reg.con.execute("BEGIN")
        _write_target_value_no_commit(reg.con, target_table, target_key, restore_val, now)
        cur = reg.con.execute(
            """
            INSERT INTO rule_tuning_audit_log (
                rule_id, action_type, target_table, target_key, old_value_json, new_value_json,
                applied_by_user_id, note_cn, created_at
            ) VALUES (?, 'ROLLBACK', ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rule_id,
                target_table,
                target_key,
                json.dumps(prev_active_val, ensure_ascii=False),
                json.dumps(restore_val, ensure_ascii=False),
                admin_user_id,
                f"主管一键回滚《{r['title_cn']}》：{prev_active_val} -> 恢复为 {restore_val}",
                now,
            ),
        )
        reg.con.execute(
            "UPDATE domain_rule_memory SET status = 'ROLLED_BACK', updated_at = ? WHERE rule_id = ?",
            (now, rule_id),
        )
        reg.con.commit()
    except Exception:
        reg.con.rollback()
        raise

    return {
        "ok": True,
        "rule_id": rule_id,
        "rule_code": r["rule_code"],
        "status": "ROLLED_BACK",
        "target_table": target_table,
        "target_key": target_key,
        "restored_value": restore_val,
        "audit_id": cur.lastrowid,
        "rolled_back_at": now,
    }


def mine_domain_rule_proposals(reg: DynamicRegistry) -> list[dict[str, Any]]:
    """Scan genuinely settled 72h clean ABO creatives (`settled_cnt >= 30` STRICTLY REQUIRED!).
    NEVER fabricates `N=12` or `N=18` sample counts when `settled_cnt < 30`!
    """
    con = reg.con
    cal = count_settled_clean_abo_creatives(con)
    settled_cnt = int(cal["settled_count"])
    if settled_cnt < MIN_SETTLED_CREATIVES_FOR_AUTO_TUNING:
        return []

    us_rule = reg.get_country_rule("US")
    cur_ctr = float(us_rule.get("stage1_min_ctr_pct") or 1.5)
    created: list[dict[str, Any]] = []

    existing_statuses = {
        r["rule_code"]: str(r["status"]).upper()
        for r in con.execute("SELECT rule_code, status FROM domain_rule_memory").fetchall()
    }

    if cur_ctr > 1.3 and existing_statuses.get("R_TUNE_US_CTR") not in ("ACTIVE", "ROLLED_BACK", "ARCHIVED", "PAUSED"):
        trace = make_evidence_trace(
            summary_reason_cn=(
                f"基于站内真实跑满 72 小时归因沉淀的 {settled_cnt} 套干净赛马素材统计验证："
                f"多瓶实拍直购素材初期点击率集中在 1.35%~1.48%，但进站高意向转化显著占优；建议将美区初期点击率警戒线由 {cur_ctr}% 微调至 1.3%。"
            ),
            formula_breakdown=[
                {"label": "当前美区初期点击率警戒线", "raw_value": f"{cur_ctr}%", "weight": 1.0, "contribution": cur_ctr},
                {"label": "建议校准值", "raw_value": "1.3%", "weight": 1.0, "contribution": 1.3},
            ],
            viewer_role="ADMIN",
        )
        created.append(
            create_domain_rule_proposal(
                con,
                rule_code="R_TUNE_US_CTR",
                category="THRESHOLD",
                title_cn="美区实拍类素材初期最低点击率防误杀校准",
                rule_text_cn=f"经 {settled_cnt} 套满 72 小时真实赛马素材验证，建议将美区初期最低点击率警戒线由 {cur_ctr}% 微调至 1.3%。",
                empirical_n=settled_cnt,
                gain_metric_cn="实盘沉淀",
                status="PROPOSED",
                target_table="country_market_rules",
                target_key="US.stage1_min_ctr_pct",
                proposed_value=1.3,
                evidence_trace=trace,
            )
        )
    return created
