"""Meta Offline Multi-Encoding CSV/XLSX Parser (`app/ingestors/fb_csv_parser.py`).
Iron Law #1 (Zero Meta API): Strictly offline CSV/XLSX import only.
V3.1 Timezone Upgrade:
- Reads `ad_accounts_ledger.account_timezone` (default `America/Los_Angeles`) and stamps `reporting_tz` + `settlement_date_pt`.
- Smoothly supports legacy `Asia/Shanghai` (+8) accounts, marking them for `[存量+8时区户]` badge display and UTC-window order matching.
- Returns rich plain-language receipt stats (`matched_creatives_count`, `reporting_tz`, `is_legacy_plus8`, `settlement_dates_pt`).
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
import uuid
from datetime import date
from pathlib import Path
from typing import Any

from ..config.dynamic_registry import (
    ALL_ACCOUNT_STATUSES,
    NON_OPERABLE_ACCOUNT_STATUSES,
    OPERABLE_ACCOUNT_STATUSES,
    DynamicRegistry,
    is_asset_operable,
    normalize_account_status,
    normalize_site_status,
    utc_now_iso,
)
from ..utils.table_reader import (
    TableParseError,
    clean_meta_id,
    is_scientific_corrupted_id,
    norm_header,
    parse_float,
    read_any_table,
)
from ..utils.tz_clock import is_legacy_plus8_timezone, today_pt_str

CR_CODE_RE = re.compile(r"(?<![A-Za-z0-9])(C\d{4,})(?![A-Za-z0-9])", re.IGNORECASE)
COPY_SUFFIX_RE = re.compile(r"\s*[-–—]\s*(广告)?副本(\s*\d+)?$|\s*[-–—]\s*copy(\s*\d+)?$", re.IGNORECASE)

META_COLUMN_ALIASES: dict[str, list[str]] = {
    "date_start": ["reporting starts", "报告开始日期", "统计开始日期", "day", "date", "单日", "日期"],
    "date_end": ["reporting ends", "报告结束日期", "统计结束日期", "day", "date", "单日", "日期"],
    "ad_account_id": ["account id", "ad account id", "广告账户编号", "账户编号", "账户 id"],
    "campaign_id": ["campaign id", "广告系列编号", "广告系列 id", "系列编号"],
    "campaign_name": ["campaign name", "广告系列名称", "系列名称"],
    "adset_id": ["ad set id", "adset id", "广告组编号", "广告组 id"],
    "adset_name": ["ad set name", "adset name", "广告组名称"],
    "ad_id": ["ad id", "广告编号", "广告 id"],
    "ad_name": ["ad name", "广告名称"],
    "country": ["country", "region", "国家 地区", "国家或地区", "地区"],
    "delivery_status": ["ad delivery", "ad set delivery", "campaign delivery", "delivery status", "delivery", "ads", "投放状态", "广告投放状态", "广告组投放状态", "广告系列投放状态", "广告系列投放", "广告组投放", "广告投放"],
    "campaign_budget": ["campaign budget", "广告系列预算"],
    "campaign_budget_type": ["campaign budget type", "广告系列预算类型"],
    "adset_budget": ["ad set budget", "adset budget", "广告组预算"],
    "adset_budget_type": ["ad set budget type", "adset budget type", "广告组预算类型"],
    "daily_budget": ["ad set budget", "campaign budget", "daily budget", "广告组预算", "广告系列预算", "日预算", "预算"],
    "budget_type": ["ad set budget type", "campaign budget type", "budget type", "广告组预算类型", "广告系列预算类型", "预算类型"],
    "end_schedule": ["ends", "schedule end", "结束日期", "排期结束"],
    "last_edit": ["last significant edit", "上次重要编辑", "最近重大编辑"],
    "reach": ["reach", "覆盖人数", "触达人数"],
    "frequency": ["frequency", "频次", "展示频次"],
    "spend": ["amount spent", "spend", "花费金额", "已花费金额", "消耗", "花费"],
    "impressions": ["impressions", "展示次数", "曝光量", "曝光次数"],
    "cpm": ["cpm cost per 1 000 impressions", "cpm", "千次展示费用", "千展费用"],
    "link_clicks": ["link clicks", "outbound clicks", "链接点击量", "外链点击量", "出站点击量"],
    "all_clicks": ["clicks all", "点击量 全部", "全部点击量"],
    "cpc": ["cpc cost per link click", "cpc", "单次链接点击费用"],
    "ctr": ["ctr link click through rate", "outbound ctr", "ctr", "链接点击率"],
    "hook_rate": ["hook rate", "thumbstop rate", "3秒播放率", "前3秒完播率", "视频前3秒播放率"],
    "video_3s": ["3 second video plays", "video plays at 3 seconds", "3秒视频播放次数", "视频3秒播放量"],
    "post_engagements": ["post engagements", "post engagement", "帖子互动", "帖子参与度", "贴文互动次数"],
    "lpv": ["landing page views", "website landing page views", "落地页浏览量", "网站落地页浏览量"],
    "lpv_purchase_rate": ["purchases rate per landing page views", "落地页购买转化率"],
    "atc": ["adds to cart", "website adds to cart", "actions add to cart", "加入购物车", "网站加入购物车"],
    "ic": ["checkouts initiated", "website checkouts initiated", "actions initiate checkout", "发起结账", "网站发起结账", "结账发起次数", "网站结账发起次数"],
    "payment_info": ["adds of payment info", "website adds of payment info", "actions add payment info", "添加支付信息", "网站添加支付信息", "填卡数", "支付信息添加次数"],
    "pay_to_pur_pct": ["支付 购买比例", "支付购买比例", "payment to purchase rate"],
    "image_name": ["image name", "图片名称"],
    "video_name": ["video name", "视频名称"],
    "video_id": ["video id", "视频编号", "视频 id"],
    "objective": ["objective", "广告目标", "营销目标"],
    "purchase_value": ["purchases conversion value", "website purchases conversion value", "action values omni purchase", "购物转化价值", "网站购物转化价值"],
    "results": ["results", "成效"],
    "result_indicator": ["result indicator", "成效指标"],
    "cost_per_result": ["cost per results", "cost per result", "单次成效费用"],
    "initial_results": ["initial results", "结果 初始"],
    "initial_result_indicator": ["initial result indicator", "成效 初始 指标"],
}

PURCHASE_HEADER_PATTERNS = (
    "actions purchase",
    "actions offsite conversion fb pixel purchase",
    "offsite conversion fb pixel purchase",
    "website purchases",
    "purchases",
    "omni purchase",
    "网站购物",
    "购物次数",
    "购买次数",
    "购物",
)


def normalize_country_code(raw: str) -> str:
    s = (raw or "").strip()
    if not s or s.lower() in {"all", "-", "total", "汇总", "全部"}:
        return "US"
    low = s.lower()
    if low in {"pr", "pri", "puerto rico", "波多黎各"}:
        return "PR"
    if low in {"us", "usa", "united states", "united states of america", "美国", "美区"}:
        return "US"
    if low in {"hk", "hong kong", "中国香港", "香港"}:
        return "HK"
    if low in {"ca", "can", "canada", "加拿大"}:
        return "CA"
    if low in {"au", "aus", "australia", "澳大利亚", "澳洲"}:
        return "AU"
    if low in {"gb", "uk", "united kingdom", "英国"}:
        return "GB"
    if low in {"de", "deu", "germany", "德国"}:
        return "DE"
    if low in {"ae", "uae", "阿联酋", "迪拜"}:
        return "AE"
    return s.upper()[:4]


def strip_copy_suffix(series_name: str) -> str:
    cleaned = (series_name or "").strip()
    while True:
        nxt = COPY_SUFFIX_RE.sub("", cleaned).strip()
        if nxt == cleaned:
            break
        cleaned = nxt
    return cleaned or series_name.strip()


def _map_columns(headers: list[str]) -> tuple[dict[str, str], list[str]]:
    normed = {norm_header(h): h for h in headers}
    fmap: dict[str, str] = {}
    for field, aliases in META_COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normed:
                fmap[field] = normed[alias]
                break
            hit = next((orig for nh, orig in normed.items() if nh.startswith(alias + " ") or nh == alias), None)
            if hit:
                fmap[field] = hit
                break

    purchase_cols: list[str] = []
    for nh, orig in normed.items():
        if "value" in nh or "价值" in nh or "cost" in nh or "费用" in nh or "roas" in nh:
            continue
        if any(nh == p or nh.startswith(p + " ") for p in PURCHASE_HEADER_PATTERNS):
            purchase_cols.append(orig)
    return fmap, purchase_cols


def _extract_cr_code(*texts: str) -> str | None:
    for t in texts:
        if not t:
            continue
        m = CR_CODE_RE.search(t)
        if m:
            return m.group(1).upper()
    return None


def _has_lexicon_violation(reg: DynamicRegistry, site_id: str, text_blob: str) -> bool:
    blob = (text_blob or "").strip()
    if not blob:
        return False
    for lx in reg.list_lexicon(site_id=site_id, active_only=True):
        etype = str(lx.get("entry_type") or "").upper()
        if etype not in ("BANNED_MEDICAL_TERM", "DEPRECATED_BRAND_WORD", "BANNED_INQUIRY_PHRASE"):
            continue
        pat = str(lx.get("pattern_text") or "").strip()
        if not pat:
            continue
        try:
            if re.search(pat, blob, re.IGNORECASE):
                return True
        except re.error:
            if pat.lower() in blob.lower():
                return True
    return False


def sync_legacy_unbound_creatives(con: sqlite3.Connection, *, site_id: str | None = None) -> dict[str, int]:
    """Apply Phase 4 80/20 (`三用三不用`) classification to all `LEGACY_UNBOUND` creatives without ever auto-blacklisting 0-purchase rows."""
    from ..engines.margin_and_breakeven import dynamic_breakeven_cpa

    reg = DynamicRegistry(con)
    where_s = "AND c.site_id = ?" if site_id else ""
    params: list[Any] = [site_id] if site_id else []
    rows = con.execute(
        f"""
        SELECT c.global_cr_id, c.site_id, c.target_country, c.primary_text, c.headline_text,
               c.lifecycle_state, c.cohort_mode,
               COALESCE(SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.spend_usd ELSE 0 END), 0) AS sp,
               COALESCE(SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.impressions ELSE 0 END), 0) AS impr,
               COALESCE(SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.link_clicks ELSE 0 END), 0) AS clk,
               COALESCE(SUM(CASE WHEN v.country_code IN ('US','PR') THEN v.fb_purchases ELSE 0 END), 0) AS fb_pur,
               (SELECT COUNT(*) FROM unified_orders o
                WHERE o.attributed_cr_id = c.global_cr_id AND o.is_internal_test = 0 AND o.payment_status = 'PAID') AS ord_paid
        FROM creatives_vault c
        LEFT JOIN v_ad_canonical_latest v ON v.global_cr_id = c.global_cr_id
        WHERE COALESCE(c.attribution_mode, 'BOUND_VERIFIED') = 'LEGACY_UNBOUND'
          {where_s}
        GROUP BY c.global_cr_id
        """,
        params,
    ).fetchall()

    be_cache: dict[tuple[str, str], float] = {}
    rule_cache: dict[str, dict[str, Any]] = {}
    counts = {"positive_seeds": 0, "potential_retest": 0, "frontend_failed": 0, "unverified_other": 0, "reverted_blacklisted": 0}

    for r in rows:
        cid = str(r["global_cr_id"])
        sid = str(r["site_id"])
        cc = str(r["target_country"] or "US").upper()
        eff_cc = cc if cc in ("US", "PR") else "US"
        if (sid, eff_cc) not in be_cache:
            be_cache[(sid, eff_cc)] = float(dynamic_breakeven_cpa(reg, eff_cc, sid)["breakeven_cpa_usd"])
        if eff_cc not in rule_cache:
            rule_cache[eff_cc] = reg.get_country_rule(eff_cc)

        be_cpa = be_cache[(sid, eff_cc)]
        min_ctr = float(rule_cache[eff_cc].get("stage1_min_ctr_pct") or 1.5)

        sp = float(r["sp"] or 0.0)
        impr = int(r["impr"] or 0)
        clk = int(r["clk"] or 0)
        paid_cnt = max(int(r["fb_pur"] or 0), int(r["ord_paid"] or 0))
        ctr_pct = round(clk * 100.0 / impr, 2) if impr > 0 else 0.0
        realized_cpa = round(sp / paid_cnt, 2) if paid_cnt > 0 else None
        was_blacklisted = str(r["lifecycle_state"] or "") == "BLACKLISTED" or str(r["cohort_mode"] or "") == "legacy_falsified"

        if paid_cnt >= 2 and realized_cpa is not None and realized_cpa <= be_cpa:
            new_cohort = "legacy_winner"
            new_lc = "TOP10_ACTIVE"
            f_reason = None
            counts["positive_seeds"] += 1
        elif paid_cnt == 0:
            if impr >= 500 and ctr_pct < min_ctr:
                new_cohort = "legacy_unbound"
                new_lc = "LEGACY_FRONTEND_FAILED"
                f_reason = f"前端钩子不及格(CTR {ctr_pct:.2f}% < {min_ctr:g}%)"
                counts["frontend_failed"] += 1
            elif ctr_pct >= min_ctr and not _has_lexicon_violation(reg, sid, f"{r['primary_text'] or ''} {r['headline_text'] or ''}"):
                new_cohort = "legacy_unbound"
                new_lc = "LEGACY_UNVERIFIED_POTENTIAL"
                f_reason = None
                counts["potential_retest"] += 1
            else:
                new_cohort = "legacy_unbound"
                new_lc = "LEGACY_UNVERIFIED"
                f_reason = None
                counts["unverified_other"] += 1
            if was_blacklisted:
                counts["reverted_blacklisted"] += 1
        else:
            new_cohort = "legacy_unbound"
            new_lc = "LEGACY_UNVERIFIED"
            f_reason = None
            counts["unverified_other"] += 1
            if was_blacklisted:
                counts["reverted_blacklisted"] += 1

        # Hard guarantee: `LEGACY_UNBOUND` creatives NEVER retain `t3_settled_at` so `rubric_calibrator` counts 0 rows!
        con.execute(
            """
            UPDATE creatives_vault
            SET cohort_mode = ?,
                lifecycle_state = ?,
                falsified_reason = ?,
                t3_settled_at = NULL
            WHERE global_cr_id = ?
            """,
            (new_cohort, new_lc, f_reason, cid),
        )
        con.execute(
            "UPDATE ad_insights_snapshots SET cohort_mode = ? WHERE global_cr_id = ? AND attribution_mode = 'LEGACY_UNBOUND'",
            (new_cohort, cid),
        )
    con.commit()
    return counts


def ingest_meta_csv_bytes(
    con: sqlite3.Connection,
    raw_bytes: bytes,
    site_id: str,
    ad_account_id: str | None = None,
    snapshot_kind: str = "DAILY_CANONICAL",
    filename: str = "meta_export.csv",
    attribution_mode: str | None = None,
    account_status_override: str | None = None,
) -> dict[str, Any]:
    """Parse and store an offline Meta CSV/XLSX export for `site_id` with PT settlement alignment, operability & attribution mode."""
    reg = DynamicRegistry(con)
    site = reg.get_site(site_id)
    if not site:
        raise TableParseError(f"未知站点 {site_id}")
    site_status = normalize_site_status(site.get("site_status"), is_active=site.get("is_active", 1))

    raw_attr = str(attribution_mode or "").strip().upper()
    if raw_attr in ("LEGACY_UNBOUND", "BOUND_VERIFIED"):
        eff_attr_mode = raw_attr
    elif site_status == "RETIRED_LEGACY":
        eff_attr_mode = "LEGACY_UNBOUND"
    else:
        eff_attr_mode = "BOUND_VERIFIED"

    raw_acc_st_override = str(account_status_override or "").strip().upper()

    headers, rows, encoding_used = read_any_table(raw_bytes, filename)
    fmap, purchase_cols = _map_columns(headers)
    if "spend" not in fmap or ("campaign_name" not in fmap and "ad_name" not in fmap):
        raise TableParseError(
            f"未能识别为 Meta 广告导出表（需包含【广告系列名称/Campaign name】与【花费金额/Amount spent】列）。当前表头: {', '.join(headers[:10])}"
        )

    snap_kind = "INTRADAY_DIFF" if str(snapshot_kind).upper() == "INTRADAY_DIFF" else "DAILY_CANONICAL"
    now = utc_now_iso()
    today_pt = today_pt_str()
    batch_id = f"b_{uuid.uuid4().hex[:10]}"

    ledger_rows = con.execute(
        "SELECT ad_account_id, site_id, account_timezone, account_status FROM ad_accounts_ledger ORDER BY ad_account_id ASC"
    ).fetchall()
    account_site_map = {str(r["ad_account_id"]): str(r["site_id"]) for r in ledger_rows}
    account_tz_map = {
        str(r["ad_account_id"]): (r["account_timezone"] or "America/Los_Angeles")
        for r in ledger_rows
    }
    account_status_map = {
        str(r["ad_account_id"]): normalize_account_status(r["account_status"])
        for r in ledger_rows
    }

    default_acc = clean_meta_id(ad_account_id) if (ad_account_id or "").strip() else ""
    if default_acc and default_acc in account_site_map and account_site_map[default_acc] != site_id:
        ledger_site_id = account_site_map[default_acc]
        raise TableParseError(f"广告账户 {default_acc} 已绑定站点 {ledger_site_id}，禁止错传至 {site_id}")
    if not default_acc:
        site_active_accs = [
            str(r["ad_account_id"])
            for r in ledger_rows
            if str(r["site_id"]) == site_id and normalize_account_status(r["account_status"]) in OPERABLE_ACCOUNT_STATUSES
        ]
        site_all_accs = [str(r["ad_account_id"]) for r in ledger_rows if str(r["site_id"]) == site_id]
        cands = site_active_accs or site_all_accs
        fname_stem = Path(filename or "").stem.strip().lower()
        matched_acc = next(
            (
                acc
                for acc in sorted(cands, key=lambda x: (-len(x), x))
                if fname_stem and fname_stem.startswith(acc.lower())
            ),
            None,
        )
        if matched_acc:
            default_acc = matched_acc
        elif cands:
            default_acc = cands[0]
        else:
            default_acc = f"{site_id.upper()}_ACC_01"

    reclaimed_map = {
        r["meta_ad_id"]: r["global_cr_id"]
        for r in con.execute("SELECT meta_ad_id, global_cr_id FROM store_reclaimed_ads_map WHERE site_id = ?", (site_id,))
    }
    utm_ad_map = {
        r["utm_content"]: r["global_cr_id"]
        for r in con.execute(
            "SELECT utm_content, global_cr_id FROM visitor_profiles_14d WHERE site_id = ? AND utm_content IS NOT NULL AND global_cr_id IS NOT NULL",
            (site_id,),
        )
    }
    creative_cohorts = {
        r["global_cr_id"]: (r["cohort_mode"] or "standard_abo")
        for r in con.execute("SELECT global_cr_id, cohort_mode FROM creatives_vault WHERE site_id = ?", (site_id,))
    }
    known_creatives = set(creative_cohorts.keys())

    dropped_summary_rows = 0
    inserted_rows = 0
    wild_unregistered_rows = 0
    matched_creatives: set[str] = set()
    countries_seen: set[str] = set()
    tz_seen: set[str] = set()
    dates_seen: set[str] = set()
    off_target_countries: list[dict[str, Any]] = []
    allowed_countries = {r["country_code"] for r in reg.list_country_rules(active_only=True)}
    canonical_tz = str(reg.get_hyperparam("canonical_settlement_timezone", "America/Los_Angeles") or "America/Los_Angeles")

    def get_val(row: dict[str, str], fld: str) -> str:
        h = fmap.get(fld)
        return row.get(h, "").strip() if h else ""

    def _norm_iso_date(raw_d: str, fallback_d: str) -> str:
        s = (raw_d or "").strip()
        m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
        if m:
            return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        return (s or fallback_d)[:10]

    def _norm_delivery_status(raw_st: str, end_sched: str, report_end_iso: str) -> str:
        low = (raw_st or "").strip().lower()
        if low in {"deleted", "已删除"}:
            return "DELETED"
        if low in {"0", "off"} or low.startswith(("off_", "off ")) or any(
            tok in low
            for tok in (
                "已关闭",
                "关闭",
                "paused",
                "inactive",
                "not_delivering",
                "not delivering",
                "archived",
                "completed",
                "disabled",
                "_off",
                " off",
                "未投放",
                "已暂停",
                "暂停",
                "已归档",
                "已完成",
                "未获批",
                "disapproved",
                "rejected",
                "error",
            )
        ):
            return "PAUSED"
        sched_s = (end_sched or "").strip()
        if sched_s and sched_s.lower() not in {"ongoing", "进行中", "-", "0"}:
            m_end = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", sched_s)
            if m_end:
                end_iso = f"{int(m_end.group(1)):04d}-{int(m_end.group(2)):02d}-{int(m_end.group(3)):02d}"
                if end_iso < report_end_iso:
                    return "PAUSED"
        return "ACTIVE"

    def _detect_budget_type(btype_col: str, camp_s: str, adset_s: str) -> str:
        bt = (btype_col or "").strip().lower()
        if bt and bt != "0":
            if any(k in bt for k in ("使用广告系列预算", "广告系列预算", "using campaign budget", "campaign budget")):
                return "CBO"
            if any(k in bt for k in ("单日预算", "总预算", "daily", "lifetime", "ad set budget", "广告组预算")):
                return "ABO"
        if re.search(r"\bCBO\b", f"{camp_s} {adset_s}", re.I):
            return "CBO"
        return "ABO"

    MESSAGING_IND_TOKENS = (
        "messaging_conversation",
        "total_messaging_connection",
        "onsite_conversion.messaging",
        "messaging_first_reply",
        "whatsapp",
        "消息对话",
        "消息联系",
        "开始消息对话",
    )

    entity_occ_counter: dict[tuple[str, str, str, str, str, str], int] = {}
    messaging_convs_total = 0
    atc_total = 0
    payment_info_total = 0
    cbo_rows_total = 0
    abo_rows_total = 0

    for row_idx, row in enumerate(rows, start=1):
        camp_raw = get_val(row, "campaign_name")
        ad_name = get_val(row, "ad_name")
        adset_name = get_val(row, "adset_name")

        if (not camp_raw and not ad_name and not adset_name) or camp_raw.lower() in {
            "total",
            "summary",
            "account total",
            "总计",
            "汇总",
            "结果汇总",
        }:
            dropped_summary_rows += 1
            continue

        for id_fld in ("campaign_id", "adset_id", "ad_id", "ad_account_id"):
            raw_id = get_val(row, id_fld)
            if is_scientific_corrupted_id(raw_id):
                con.rollback()
                raise TableParseError(
                    f"检测到被 Excel 损坏为科学计数法的编号 '{raw_id}'（字段 {id_fld}）！请上传从 Meta 直接下载的原始 CSV，切勿用 Excel 打开后覆盖保存。"
                )

        row_acc = clean_meta_id(get_val(row, "ad_account_id")) or default_acc
        ledger_site_id = account_site_map.get(row_acc)
        if ledger_site_id is not None and ledger_site_id != site_id:
            con.rollback()
            raise TableParseError(f"广告账户 {row_acc} 已绑定站点 {ledger_site_id}，禁止错传至 {site_id}")

        d_start = _norm_iso_date(get_val(row, "date_start"), today_pt)
        d_end = _norm_iso_date(get_val(row, "date_end"), d_start)
        settlement_pt = d_end
        dates_seen.add(settlement_pt)

        is_stale_unrecorded = False
        try:
            is_stale_unrecorded = (date.fromisoformat(today_pt) - date.fromisoformat(d_end)).days > 5
        except ValueError:
            is_stale_unrecorded = False

        if raw_acc_st_override in ALL_ACCOUNT_STATUSES:
            resolved_acc_st = raw_acc_st_override
            dis_at = now if resolved_acc_st in NON_OPERABLE_ACCOUNT_STATUSES else None
            st_reason = "导表时指定广告户状态"
            if row_acc not in account_tz_map:
                con.execute(
                    """
                    INSERT OR IGNORE INTO ad_accounts_ledger (
                        ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                        account_timezone, account_status, status_reason, disabled_at, updated_at
                    ) VALUES (?, ?, 'HS_AUTO', ?, 0.05, ?, ?, ?, ?, ?)
                    """,
                    (row_acc, site_id, f"{site['current_brand_name']} Ltd", canonical_tz, resolved_acc_st, st_reason, dis_at, now),
                )
                account_tz_map[row_acc] = canonical_tz
                account_site_map[row_acc] = site_id
            elif account_status_map.get(row_acc) != resolved_acc_st:
                con.execute(
                    """
                    UPDATE ad_accounts_ledger
                    SET account_status = ?, status_reason = COALESCE(status_reason, ?), disabled_at = COALESCE(disabled_at, ?), updated_at = ?
                    WHERE ad_account_id = ?
                    """,
                    (resolved_acc_st, st_reason, dis_at, now, row_acc),
                )
            account_status_map[row_acc] = resolved_acc_st
        elif row_acc not in account_tz_map:
            auto_check = raw_acc_st_override == "AUTO" or eff_attr_mode == "LEGACY_UNBOUND" or site_status == "RETIRED_LEGACY"
            init_acc_st = "LEGACY_READONLY" if (auto_check and (is_stale_unrecorded or site_status == "RETIRED_LEGACY")) else "ACTIVE"
            init_dis_at = now if init_acc_st in NON_OPERABLE_ACCOUNT_STATUSES else None
            init_reason = "历史陈旧报表(>5天)/老站导表自动标为历史只读户" if init_acc_st == "LEGACY_READONLY" else None
            con.execute(
                """
                INSERT OR IGNORE INTO ad_accounts_ledger (
                    ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                    account_timezone, account_status, status_reason, disabled_at, updated_at
                ) VALUES (?, ?, 'HS_AUTO', ?, 0.05, ?, ?, ?, ?, ?)
                """,
                (row_acc, site_id, f"{site['current_brand_name']} Ltd", canonical_tz, init_acc_st, init_reason, init_dis_at, now),
            )
            account_tz_map[row_acc] = canonical_tz
            account_site_map[row_acc] = site_id
            account_status_map[row_acc] = init_acc_st

        eff_acc_status = account_status_map.get(row_acc, "ACTIVE")
        ad_operable_hint = 1 if is_asset_operable(eff_acc_status, site_status) else 0
        rep_tz = account_tz_map[row_acc] or canonical_tz
        tz_seen.add(rep_tz)

        camp_id = clean_meta_id(get_val(row, "campaign_id")) or None
        adset_id = clean_meta_id(get_val(row, "adset_id")) or None
        ad_id = clean_meta_id(get_val(row, "ad_id")) or None

        country = normalize_country_code(get_val(row, "country"))
        if country == "US" and re.search(r"\b(PR|Puerto[-_ ]?Rico|波多黎各)\b", f"{camp_raw} {adset_name} {ad_name}", re.I):
            country = "PR"
        countries_seen.add(country)

        if not ad_id:
            # Deterministic hierarchy-preserving synthetic ad_id across Campaign/AdSet/Ad exports lacking an explicit Ad ID
            camp_tok = camp_id or camp_raw or ""
            adset_tok = adset_id or adset_name or ""
            ad_tok = ad_name or ""
            occ_key = (row_acc, camp_tok, adset_tok, ad_tok, country, f"{d_start}_{d_end}")
            occ_n = entity_occ_counter.get(occ_key, 0) + 1
            entity_occ_counter[occ_key] = occ_n
            hier_parts = [p for p in (camp_tok, adset_tok, ad_tok) if p]
            slug = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff@_-]+", "_", "_".join(hier_parts))[:28]
            h8 = hashlib.sha1(f"{row_acc}|{camp_tok}|{adset_tok}|{ad_tok}|{country}|{occ_n}".encode("utf-8")).hexdigest()[:8]
            ad_id = (
                f"{row_acc}_{slug}_h{h8}_{country}"
                if occ_n == 1
                else f"{row_acc}_{slug}_{occ_n}_h{h8}_{country}"
            )

        spend = parse_float(get_val(row, "spend"))
        impr = int(round(parse_float(get_val(row, "impressions"))))
        reach = int(round(parse_float(get_val(row, "reach"))))
        freq = parse_float(get_val(row, "frequency")) or (round(impr / reach, 2) if reach > 0 else 0.0)
        clicks = int(round(parse_float(get_val(row, "link_clicks"))))
        lpv = int(round(parse_float(get_val(row, "lpv"))))
        atc = int(round(parse_float(get_val(row, "atc"))))
        ic = int(round(parse_float(get_val(row, "ic"))))
        payment_info = int(round(parse_float(get_val(row, "payment_info"))))
        video_3s = int(round(parse_float(get_val(row, "video_3s"))))
        post_eng = int(round(parse_float(get_val(row, "post_engagements"))))
        pur_val = parse_float(get_val(row, "purchase_value"))

        cpm = parse_float(get_val(row, "cpm")) or (round(spend * 1000.0 / impr, 2) if impr > 0 else 0.0)
        cpc = parse_float(get_val(row, "cpc")) or (round(spend / clicks, 2) if clicks > 0 else 0.0)
        ctr = parse_float(get_val(row, "ctr")) or (round(clicks * 100.0 / impr, 2) if impr > 0 else 0.0)
        if clicks <= 0 and ctr > 0 and impr > 0:
            clicks = int(round(impr * ctr / 100.0))

        raw_hook = get_val(row, "hook_rate")
        hook_rate_pct: float | None = None
        if raw_hook:
            hv = parse_float(raw_hook)
            if hv > 0:
                hook_rate_pct = round(hv, 2)
        elif video_3s > 0 and impr > 0:
            hook_rate_pct = round(video_3s * 100.0 / impr, 2)

        vid_name = get_val(row, "video_name")
        vid_id = clean_meta_id(get_val(row, "video_id"))
        img_name = get_val(row, "image_name")
        if vid_name or (vid_id and vid_id != "0") or (hook_rate_pct is not None and not img_name):
            media_hint = "VIDEO"
        elif img_name:
            media_hint = "STATIC_IMAGE"
        else:
            media_hint = None

        lpv_pur_rate = parse_float(get_val(row, "lpv_purchase_rate"))

        res_raw = get_val(row, "results")
        ind_raw = get_val(row, "result_indicator").lower()
        if not res_raw and get_val(row, "initial_results"):
            res_raw = get_val(row, "initial_results")
            ind_raw = get_val(row, "initial_result_indicator").lower()

        messaging_convs = 0
        is_messaging_ind = bool(ind_raw and any(tok in ind_raw for tok in MESSAGING_IND_TOKENS))
        is_engagement_ind = bool(ind_raw and ("post_engagement" in ind_raw or "page_engagement" in ind_raw))
        is_ic_ind = bool(ind_raw and ("initiate_checkout" in ind_raw or "initiated_checkout" in ind_raw or "结账" in ind_raw))
        is_pur_ind = bool(ind_raw and ("purchase" in ind_raw or "购物" in ind_raw))
        is_lead_ind = bool(ind_raw and ("fb_pixel_lead" in ind_raw or "fb_pixel_contact" in ind_raw or "潜在客户" in ind_raw or "联络" in ind_raw))

        if is_messaging_ind and res_raw:
            messaging_convs = int(round(parse_float(res_raw)))
        elif is_lead_ind and res_raw and ic == 0:
            messaging_convs = int(round(parse_float(res_raw)))
        elif is_ic_ind and ic == 0 and res_raw:
            ic = int(round(parse_float(res_raw)))

        messaging_convs_total += messaging_convs

        fb_purchases = 0
        if purchase_cols:
            fb_purchases = max(int(round(parse_float(row.get(pc, "0")))) for pc in purchase_cols)
        if fb_purchases == 0 and res_raw:
            if is_pur_ind:
                fb_purchases = int(round(parse_float(res_raw)))
        if lpv <= 0 and fb_purchases > 0 and lpv_pur_rate > 0:
            lpv = max(fb_purchases, int(round(fb_purchases * 100.0 / lpv_pur_rate)))
        has_lpv_metric = 1 if ("lpv" in fmap or lpv > 0) else 0

        raw_p2p = get_val(row, "pay_to_pur_pct")
        pay_to_pur_pct: float | None = None
        if raw_p2p:
            pay_to_pur_pct = round(parse_float(raw_p2p), 2)
        elif payment_info > 0:
            pay_to_pur_pct = round(fb_purchases * 100.0 / payment_info, 2)

        atc_total += atc
        payment_info_total += payment_info

        obj_raw = get_val(row, "objective").lower()
        name_blob_low = f"{camp_raw} {adset_name} {ad_name}".lower()
        if is_messaging_ind or is_engagement_ind or "engagement" in obj_raw or "messages" in obj_raw or (
            any(k in name_blob_low for k in ("互动", "whatsapp", "wa_", "私信", "messag"))
            and lpv == 0
            and ic == 0
            and fb_purchases == 0
        ):
            ad_objective_kind = "MESSAGING"
        else:
            ad_objective_kind = "WEBSITE_CONVERSION"

        camp_bgt = parse_float(get_val(row, "campaign_budget")) or None
        adset_bgt = parse_float(get_val(row, "adset_budget")) or None
        camp_bt_raw = get_val(row, "campaign_budget_type")
        adset_bt_raw = get_val(row, "adset_budget_type")

        if adset_bgt and adset_bgt > 0:
            budget_type = "ABO"
            daily_budget = adset_bgt
        elif camp_bgt and camp_bgt > 0 and (not adset_bgt or adset_bgt <= 0):
            budget_type = "CBO"
            daily_budget = camp_bgt
        elif camp_bt_raw and not adset_bt_raw:
            budget_type = "CBO"
            daily_budget = camp_bgt or parse_float(get_val(row, "daily_budget")) or None
        else:
            daily_budget = parse_float(get_val(row, "daily_budget")) or None
            budget_type = _detect_budget_type(adset_bt_raw or camp_bt_raw or get_val(row, "budget_type"), camp_raw, adset_name)

        if budget_type == "CBO":
            cbo_rows_total += 1
        else:
            abo_rows_total += 1
        norm_status = _norm_delivery_status(get_val(row, "delivery_status"), get_val(row, "end_schedule"), d_end)

        base_series = strip_copy_suffix(camp_raw or ad_name or adset_name)

        cr_code = _extract_cr_code(ad_name, adset_name, camp_raw)
        global_cr_id: str | None = None
        is_wild = 0
        if cr_code:
            candidate_id = f"{site_id}_{cr_code}"
            if candidate_id in known_creatives:
                global_cr_id = candidate_id
            else:
                init_cohort = "legacy_unbound" if eff_attr_mode == "LEGACY_UNBOUND" else "standard_abo"
                init_lc = "LEGACY_UNVERIFIED" if eff_attr_mode == "LEGACY_UNBOUND" else "TESTING"
                con.execute(
                    """
                    INSERT OR IGNORE INTO creatives_vault (
                        global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                        file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                        lang_tag, landing_type, landing_value, attribution_mode, lifecycle_state, cohort_mode, created_at
                    ) VALUES (?, ?, ?, ?, 'STATIC_IMAGE', 'LINK_CARD', 'imported_from_csv', ?, '(历史报表自动登记)', '现货库存', '单图', '纯度', '英文', 'CATEGORY', 'bestselling', ?, ?, ?, ?)
                    """,
                    (candidate_id, site_id, cr_code, country, f"csv_auto_{candidate_id}", eff_attr_mode, init_lc, init_cohort, now),
                )
                known_creatives.add(candidate_id)
                creative_cohorts[candidate_id] = init_cohort
                global_cr_id = candidate_id
            matched_creatives.add(global_cr_id)
        elif ad_id and ad_id in reclaimed_map:
            global_cr_id = reclaimed_map[ad_id]
            matched_creatives.add(global_cr_id)
        elif ad_id and ad_id in utm_ad_map:
            global_cr_id = utm_ad_map[ad_id]
            matched_creatives.add(global_cr_id)
        elif eff_attr_mode == "LEGACY_UNBOUND":
            # Phase 2.1 + Phase 4: In `LEGACY_UNBOUND` mode, do NOT trigger missing-Cxxxx wild alarms (`is_wild = 0`);
            # bind to a deterministic `LEGACY_UNBOUND` creative archive entry (`store_cr_code = NULL`) for 80/20 seed/potential classification.
            leg_label = strip_copy_suffix(ad_name or adset_name or camp_raw or ad_id or "LegacyAd")
            h6 = hashlib.sha1(f"{site_id}|LEGACY_UNBOUND|{leg_label}|{country}".encode("utf-8")).hexdigest()[:6].upper()
            leg_gid = f"{site_id}_LEG_{h6}"
            if leg_gid not in known_creatives:
                con.execute(
                    """
                    INSERT OR IGNORE INTO creatives_vault (
                        global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                        file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                        lang_tag, landing_type, landing_value, attribution_mode, lifecycle_state, cohort_mode, created_at
                    ) VALUES (?, ?, NULL, ?, 'STATIC_IMAGE', 'SINGLE_IMAGE_VIDEO', 'imported_from_csv', ?, ?, '现货库存', '单图', '纯度', '英文', 'CATEGORY', 'bestselling', 'LEGACY_UNBOUND', 'LEGACY_UNVERIFIED', 'legacy_unbound', ?)
                    """,
                    (leg_gid, site_id, country, f"legacy_unbound_{leg_gid}", leg_label, now),
                )
                known_creatives.add(leg_gid)
                creative_cohorts[leg_gid] = "legacy_unbound"
            global_cr_id = leg_gid
            is_wild = 0
        else:
            is_wild = 1
            wild_unregistered_rows += 1

        if country not in allowed_countries and spend > 0:
            off_target_countries.append({"country": country, "spend_usd": spend, "campaign": camp_raw})

        if eff_attr_mode == "LEGACY_UNBOUND":
            row_cohort = "legacy_unverified" if country not in ("US", "PR") else creative_cohorts.get(global_cr_id or "", "legacy_unbound")
        else:
            row_cohort = (
                "legacy_unverified"
                if (is_wild == 1 or country not in ("US", "PR") or not global_cr_id)
                else creative_cohorts.get(global_cr_id, "standard_abo")
            )

        user_at_time = reg.resolve_buyer_at_time(site_id, f"{d_end}T23:59:59Z")

        # Upsert canonical daily rows AND prevent overlapping multi-day summary exports from multiplying spend!
        if snap_kind == "DAILY_CANONICAL":
            dedup_entity = ad_id or f"{camp_id or camp_raw or ''}::{adset_id or adset_name or ''}::{ad_name or ''}"
            if d_start < d_end:
                # Multi-day cumulative summary export: supersede prior overlapping range rows for the same entity
                con.execute(
                    """
                    DELETE FROM ad_insights_snapshots
                    WHERE snapshot_kind = 'DAILY_CANONICAL'
                      AND ad_account_id = ?
                      AND COALESCE(
                          NULLIF(ad_id, ''),
                          COALESCE(NULLIF(campaign_id, ''), campaign_name_raw, '')
                          || '::' || COALESCE(NULLIF(adset_id, ''), adset_name, '')
                          || '::' || COALESCE(ad_name, '')
                      ) = ?
                      AND country_code = ?
                      AND report_start_date <= ?
                      AND report_end_date >= ?
                    """,
                    (row_acc, dedup_entity, country, d_end, d_start),
                )
            else:
                con.execute(
                    """
                    DELETE FROM ad_insights_snapshots
                    WHERE snapshot_kind = 'DAILY_CANONICAL'
                      AND ad_account_id = ?
                      AND COALESCE(
                          NULLIF(ad_id, ''),
                          COALESCE(NULLIF(campaign_id, ''), campaign_name_raw, '')
                          || '::' || COALESCE(NULLIF(adset_id, ''), adset_name, '')
                          || '::' || COALESCE(ad_name, '')
                      ) = ?
                      AND country_code = ?
                      AND report_start_date = ?
                      AND report_end_date = ?
                    """,
                    (row_acc, dedup_entity, country, d_start, d_end),
                )

        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, cohort_mode, ad_account_id, site_id, user_id_at_time, global_cr_id,
                is_unregistered_wild, reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_id, campaign_name_raw, base_series_name, adset_id, adset_name, ad_id, ad_name,
                last_edit_at, country_code, delivery_status, daily_budget_usd, budget_type, campaign_budget_usd, adset_budget_usd,
                spend_usd, impressions, reach, frequency, cpm_usd, link_clicks, cpc_link_usd, ctr_link_pct,
                hook_rate_pct, video_3s_views, post_engagements,
                landing_page_views, has_lpv_metric, adds_to_cart, checkouts_initiated, adds_of_payment_info, payment_to_purchase_pct,
                fb_purchases, fb_purchase_value_usd,
                messaging_conversations, ad_objective_kind, creative_media_hint, attribution_mode, ad_is_operable_hint
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?, ?, ?,
                ?, ?,
                ?, ?, ?, ?, ?
            )
            """,
            (
                batch_id,
                snap_kind,
                row_cohort,
                row_acc,
                site_id,
                user_at_time,
                global_cr_id,
                is_wild,
                rep_tz,
                settlement_pt,
                now,
                d_start,
                d_end,
                camp_id,
                camp_raw or ad_name or adset_name,
                base_series,
                adset_id,
                adset_name or None,
                ad_id,
                ad_name or None,
                get_val(row, "last_edit") or None,
                country,
                norm_status,
                daily_budget,
                budget_type,
                camp_bgt,
                adset_bgt,
                spend,
                impr,
                reach,
                freq,
                cpm,
                clicks,
                cpc,
                ctr,
                hook_rate_pct,
                video_3s,
                post_eng,
                lpv,
                has_lpv_metric,
                atc,
                ic,
                payment_info,
                pay_to_pur_pct,
                fb_purchases,
                pur_val,
                messaging_convs,
                ad_objective_kind,
                media_hint,
                eff_attr_mode,
                ad_operable_hint,
            ),
        )
        inserted_rows += 1

    con.commit()
    from .store_sync import reconcile_all_attributions

    rec_summary = reconcile_all_attributions(con, site_id=site_id)
    legacy_cls_summary = sync_legacy_unbound_creatives(con, site_id=site_id) if eff_attr_mode == "LEGACY_UNBOUND" else {}

    for acc_seen, st_seen in account_status_map.items():
        if account_site_map.get(acc_seen) == site_id and st_seen in NON_OPERABLE_ACCOUNT_STATUSES:
            from ..ai.periodic_reporter import exempt_dead_asset_commitments

            exempt_dead_asset_commitments(con, ad_account_id=acc_seen)

    primary_tz = sorted(tz_seen)[0] if tz_seen else canonical_tz
    return {
        "ok": True,
        "batch_id": batch_id,
        "site_id": site_id,
        "site_status": site_status,
        "attribution_mode": eff_attr_mode,
        "snapshot_kind": snap_kind,
        "snapshot_kind_label_cn": "每日完整结算表" if snap_kind == "DAILY_CANONICAL" else "盘中实时看数表",
        "encoding_detected": encoding_used,
        "reporting_tz": primary_tz,
        "is_legacy_plus8_account": any(is_legacy_plus8_timezone(t) for t in tz_seen),
        "settlement_dates_pt": sorted(dates_seen),
        "inserted_rows": inserted_rows,
        "matched_creatives_count": len(matched_creatives),
        "messaging_conversations_count": messaging_convs_total,
        "adds_to_cart_count": atc_total,
        "adds_of_payment_info_count": payment_info_total,
        "cbo_rows_count": cbo_rows_total,
        "abo_rows_count": abo_rows_total,
        "dropped_summary_rows": dropped_summary_rows,
        "wild_unregistered_rows": wild_unregistered_rows,
        "countries_detected": sorted(countries_seen),
        "off_target_country_alerts": off_target_countries,
        "legacy_classification": legacy_cls_summary,
        "reconciliation": rec_summary,
    }
