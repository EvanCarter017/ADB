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
from pathlib import Path
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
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
    "delivery_status": ["ad delivery", "ad set delivery", "campaign delivery", "delivery status", "delivery", "投放状态", "广告投放状态", "广告组投放状态", "广告系列投放状态", "广告系列投放", "广告组投放", "广告投放"],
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
    "lpv": ["landing page views", "website landing page views", "落地页浏览量", "网站落地页浏览量"],
    "atc": ["adds to cart", "website adds to cart", "actions add to cart", "加入购物车", "网站加入购物车"],
    "ic": ["checkouts initiated", "website checkouts initiated", "actions initiate checkout", "发起结账", "网站发起结账", "结账发起次数", "网站结账发起次数"],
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


def ingest_meta_csv_bytes(
    con: sqlite3.Connection,
    raw_bytes: bytes,
    site_id: str,
    ad_account_id: str | None = None,
    snapshot_kind: str = "DAILY_CANONICAL",
    filename: str = "meta_export.csv",
) -> dict[str, Any]:
    """Parse and store an offline Meta CSV/XLSX export for `site_id` with PT settlement alignment."""
    reg = DynamicRegistry(con)
    site = reg.get_site(site_id)
    if not site:
        raise TableParseError(f"未知站点 {site_id}")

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

    default_acc = clean_meta_id(ad_account_id) if (ad_account_id or "").strip() else ""
    if default_acc and default_acc in account_site_map and account_site_map[default_acc] != site_id:
        ledger_site_id = account_site_map[default_acc]
        raise TableParseError(f"广告账户 {default_acc} 已绑定站点 {ledger_site_id}，禁止错传至 {site_id}")
    if not default_acc:
        site_active_accs = [
            str(r["ad_account_id"])
            for r in ledger_rows
            if str(r["site_id"]) == site_id and str(r["account_status"] or "ACTIVE") == "ACTIVE"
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
        if row_acc not in account_tz_map:
            con.execute(
                """
                INSERT OR IGNORE INTO ad_accounts_ledger (
                    ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                    account_timezone, account_status, updated_at
                ) VALUES (?, ?, 'HS_AUTO', ?, 0.05, ?, 'ACTIVE', ?)
                """,
                (row_acc, site_id, f"{site['current_brand_name']} Ltd", canonical_tz, now),
            )
            account_tz_map[row_acc] = canonical_tz
            account_site_map[row_acc] = site_id
        rep_tz = account_tz_map[row_acc] or canonical_tz
        tz_seen.add(rep_tz)

        camp_id = clean_meta_id(get_val(row, "campaign_id")) or None
        adset_id = clean_meta_id(get_val(row, "adset_id")) or None
        ad_id = clean_meta_id(get_val(row, "ad_id")) or None

        d_start = _norm_iso_date(get_val(row, "date_start"), today_pt)
        d_end = _norm_iso_date(get_val(row, "date_end"), d_start)
        settlement_pt = d_end
        dates_seen.add(settlement_pt)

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
        pur_val = parse_float(get_val(row, "purchase_value"))

        cpm = parse_float(get_val(row, "cpm")) or (round(spend * 1000.0 / impr, 2) if impr > 0 else 0.0)
        cpc = parse_float(get_val(row, "cpc")) or (round(spend / clicks, 2) if clicks > 0 else 0.0)
        ctr = parse_float(get_val(row, "ctr")) or (round(clicks * 100.0 / impr, 2) if impr > 0 else 0.0)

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

        name_blob_low = f"{camp_raw} {adset_name} {ad_name}".lower()
        if is_messaging_ind or is_engagement_ind or (
            any(k in name_blob_low for k in ("互动", "whatsapp", "wa_", "私信", "messag"))
            and lpv == 0
            and ic == 0
            and fb_purchases == 0
        ):
            ad_objective_kind = "MESSAGING"
        else:
            ad_objective_kind = "WEBSITE_CONVERSION"

        daily_budget = parse_float(get_val(row, "daily_budget")) or None
        budget_type = _detect_budget_type(get_val(row, "budget_type"), camp_raw, adset_name)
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
                con.execute(
                    """
                    INSERT OR IGNORE INTO creatives_vault (
                        global_cr_id, site_id, store_cr_code, target_country, media_type, post_format,
                        file_path, file_md5, primary_text, hook_tag, format_tag, selling_point_tag,
                        lang_tag, landing_type, landing_value, lifecycle_state, cohort_mode, created_at
                    ) VALUES (?, ?, ?, ?, 'STATIC_IMAGE', 'LINK_CARD', 'imported_from_csv', ?, '(历史报表自动登记)', '现货库存', '单图', '纯度', '英文', 'CATEGORY', 'bestselling', 'TESTING', 'standard_abo', ?)
                    """,
                    (candidate_id, site_id, cr_code, country, f"csv_auto_{candidate_id}", now),
                )
                known_creatives.add(candidate_id)
                creative_cohorts[candidate_id] = "standard_abo"
                global_cr_id = candidate_id
            matched_creatives.add(global_cr_id)
        elif ad_id and ad_id in reclaimed_map:
            global_cr_id = reclaimed_map[ad_id]
            matched_creatives.add(global_cr_id)
        elif ad_id and ad_id in utm_ad_map:
            global_cr_id = utm_ad_map[ad_id]
            matched_creatives.add(global_cr_id)
        else:
            is_wild = 1
            wild_unregistered_rows += 1

        if country not in allowed_countries and spend > 0:
            off_target_countries.append({"country": country, "spend_usd": spend, "campaign": camp_raw})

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
                last_edit_at, country_code, delivery_status, daily_budget_usd, budget_type,
                spend_usd, impressions, reach, frequency, cpm_usd, link_clicks, cpc_link_usd, ctr_link_pct,
                landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases, fb_purchase_value_usd,
                messaging_conversations, ad_objective_kind
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?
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
                spend,
                impr,
                reach,
                freq,
                cpm,
                clicks,
                cpc,
                ctr,
                lpv,
                atc,
                ic,
                fb_purchases,
                pur_val,
                messaging_convs,
                ad_objective_kind,
            ),
        )
        inserted_rows += 1

    con.commit()
    from .store_sync import reconcile_all_attributions

    rec_summary = reconcile_all_attributions(con, site_id=site_id)
    primary_tz = sorted(tz_seen)[0] if tz_seen else canonical_tz
    return {
        "ok": True,
        "batch_id": batch_id,
        "site_id": site_id,
        "snapshot_kind": snap_kind,
        "snapshot_kind_label_cn": "每日完整结算表" if snap_kind == "DAILY_CANONICAL" else "盘中实时看数表",
        "encoding_detected": encoding_used,
        "reporting_tz": primary_tz,
        "is_legacy_plus8_account": any(is_legacy_plus8_timezone(t) for t in tz_seen),
        "settlement_dates_pt": sorted(dates_seen),
        "inserted_rows": inserted_rows,
        "matched_creatives_count": len(matched_creatives),
        "messaging_conversations_count": messaging_convs_total,
        "dropped_summary_rows": dropped_summary_rows,
        "wild_unregistered_rows": wild_unregistered_rows,
        "countries_detected": sorted(countries_seen),
        "off_target_country_alerts": off_target_countries,
        "reconciliation": rec_summary,
    }
