"""Layer 2 & Layer 3 Profit-Adjusted `Cash POAS` Calibrator, Hierarchical Empirical-Bayes
Slot-Posterior Matrix, WhatsApp VoC Pipeline & 4-Gate Anti-Poisoning Engine (`app/engines/knowledge_calibrator.py`).

Implements Phase 2 & Phase 5 backend logic:
1. Order-level pre-ad accounting & immediate cash margin (`cash_poas_ratio`) solving the Whale-Order CPS trap.
2. Strict 4 Anti-Poisoning Gates:
   - Gate 1: `T+72h` attribution settlement lock (with fast-track only for >=2 paid orders & Cash POAS >= 1.5x)
   - Gate 2: `LEGACY_UNBOUND` one-way filter (0-purchase legacy rows 100% excluded; >=2-order winners get 0.5x positive seed)
   - Gate 3: `is_censored_early_ban` for `< stage1_spend_usd` runs inside `BANNED`/`DISABLED` accounts
   - Gate 4: Staged weekly sync preview (`knowledge_sync_staging`), atomic apply, and 1-click exact rollback.
3. 3-Level Hierarchical Empirical-Bayes Shrinkage (`kappa = 4.0`) + `intel_creatives` longevity boost + WhatsApp VoC boost.
4. Strict regex PII scrubbing (emails, phones, street addresses) on all WhatsApp VoC inputs prior to storage or LLM calls.
"""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from ..ai.llm_router import LLMRouter
from ..config.dynamic_registry import DynamicRegistry, utc_now_iso

VOC_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
VOC_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.\-]?)?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}\b|(?:\+\d[\d\s.\-()]{8,16}\d)")
VOC_ADDR_RE = re.compile(
    r"(?:\b\d{1,5}\s+(?:Calle|Avenida|Urb\.?|Carr\.?|Camino|Paseo)\s+[A-Za-z0-9.\-]+(?:\s+[A-Za-z0-9.\-]+){0,2}\b)"
    r"|(?:\b\d{1,5}\s+[A-Za-z0-9.\-\s]{2,32}\b(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Court|Ct|Way|Apt|Suite|Ste)\b\.?)",
    re.IGNORECASE,
)
VOC_ZIP_RE = re.compile(r"\b(?:PR|US|FL|TX|CA|NY)\s+\d{5}(?:-\d{4})?\b")

OBJECTION_CATEGORY_META: dict[str, dict[str, str]] = {
    "SHIPPING_CUSTOMS": {
        "label_cn": "清关与物流时效顾虑",
        "hook_tag": "发货速度",
        "selling_point_tag": "现货库存",
        "default_hook_cn": "首屏直给本土/专线免清关焦虑与 5-8 天可追踪妥投承诺",
        "us_copy": "Tracked 5-8 Day Express Dispatch — No customs hassle, cold-chain packed & ready to ship.",
        "pr_copy": "Puerto Rico Island Flat-Rate 5-8 Day Delivery — Zero island surcharges, zero customs hold.",
    },
    "SHIPPING_FEE": {
        "label_cn": "运费与附加费顾虑",
        "hook_tag": "发货速度",
        "selling_point_tag": "价格优势",
        "default_hook_cn": "明确标注统一平价运费（波多黎各无额外附加费）与满额减免",
        "us_copy": "Flat-Rate Tracked US Shipping — Transparent checkout totals with zero hidden handling fees.",
        "pr_copy": "Ship Direct to Puerto Rico at Standard Mainland Flat Rate — No extra island shipping surcharge!",
    },
    "PURITY_COA": {
        "label_cn": "纯度真伪与冻干活性顾虑",
        "hook_tag": "源头厂家",
        "selling_point_tag": "纯度",
        "default_hook_cn": "展示同批次 >=99% HPLC COA 谱图编码与冻干粉饼实拍背书",
        "us_copy": "Batch-Verified >=99% HPLC Purity — View full COA chromatogram & lyophilized kit specs online.",
        "pr_copy": "Verified >=99% HPLC Purity Kits — Batch COA inspected, sealed for tropical transit to PR.",
    },
    "PAYMENT_DECLINE_TRUST": {
        "label_cn": "刷卡拒付或收银台信任顾虑",
        "hook_tag": "源头厂家",
        "selling_point_tag": "售后保障",
        "default_hook_cn": "强调支持 Apple Pay / 主流卡快捷直付及丢件补发保障",
        "us_copy": "Instant Encrypted Checkout (Apple Pay & Cards) — Backed by our 100% delivery reship guarantee.",
        "pr_copy": "Smooth Apple Pay & Card Checkout for PR Buyers — Full tracking & guaranteed delivery protection.",
    },
    "PRICE_BUNDLE": {
        "label_cn": "多盒阶梯批发价与凑单门槛",
        "hook_tag": "黑五特惠",
        "selling_point_tag": "价格优势",
        "default_hook_cn": "清晰拆解 3 盒 / 5 盒阶梯立减金额，算清每支折合单价",
        "us_copy": "Automatic Multi-Kit Cart Relief: Save $25 on $300+, $55 on $500+, or $120 on $1000+ orders.",
        "pr_copy": "Bulk 10-Vial Kit Savings for PR Labs — Instant $25 / $55 / $120 tiered cart discounts online.",
    },
    "SPEC_PACKAGING": {
        "label_cn": "整盒支数规格与防碎包装顾虑",
        "hook_tag": "现货库存",
        "selling_point_tag": "纯度",
        "default_hook_cn": "实拍 10 支防震吸塑内托整盒结构，消除散装破损顾虑",
        "us_copy": "10-Vial Shockproof Blister Kits — Clearly labeled mg specs, sealed in protective trays.",
        "pr_copy": "10-Vial Shockproof Blister Trays — Discreet insulated packaging built safe for PR delivery.",
    },
}

ENTRY_GATEWAY_SKUS = {"NAD100", "GHK50", "BPC10", "LIPOC", "SM10", "TB10"}

# ---- Market-Specific Angle Focus Rules (US: Quality/COA/Lab Report | PR: Price/Low-Barrier/Logistics/Timeliness | Common: FastShip/Stock/Factory) ----
US_PRIMARY_TOKENS = ("coa", "检验", "检测", "报告", "质量", "质谱", "纯度质量", "批次")
PR_PRIMARY_TOKENS = ("价格", "低价", "特惠", "海岛", "物流", "时效", "直发", "防热")
UNIVERSAL_TOKENS = ("发货速度", "现货库存", "源头厂家", "冷链", "售后保障", "纯度")

DEFAULT_MARKET_ARMS: dict[str, list[tuple[str, str, str, str]]] = {
    "US": [
        ("COA检验报告", "纯度质量", "CATEGORY", "WHALE_KIT"),
        ("质量背书", "现货库存", "CATEGORY", "STANDARD_MULTI"),
        ("源头厂家", "COA检验报告", "CATEGORY", "STANDARD_MULTI"),
        ("发货速度", "纯度", "CATEGORY", "STANDARD_MULTI"),
        ("现货库存", "纯度", "CATEGORY", "WHALE_KIT"),
        ("源头厂家", "售后保障", "CATEGORY", "STANDARD_MULTI"),
    ],
    "PR": [
        ("价格优势", "物流时效", "CATEGORY", "ENTRY_SINGLE"),
        ("物流时效", "低价门槛", "CATEGORY", "ENTRY_SINGLE"),
        ("发货速度", "价格优势", "CATEGORY", "STANDARD_MULTI"),
        ("物流时效", "保温防热", "CATEGORY", "STANDARD_MULTI"),
        ("现货库存", "价格优势", "CATEGORY", "ENTRY_SINGLE"),
        ("源头厂家", "低价门槛", "CATEGORY", "STANDARD_MULTI"),
    ],
}


_HOOK_TAG_CANON_MAP: dict[str, str] = {
    "price": "价格优势",
    "pricing": "价格优势",
    "cost": "价格优势",
    "价格": "价格优势",
    "价格优势": "价格优势",
    "低价": "价格优势",
    "lab": "COA检验报告",
    "coa": "COA检验报告",
    "hplc": "COA检验报告",
    "purity": "COA检验报告",
    "检测报告": "COA检验报告",
    "纯度检测": "COA检验报告",
    "纯度": "COA检验报告",
    "coa检验报告": "COA检验报告",
    "ship": "发货速度",
    "shipping": "发货速度",
    "delivery": "发货速度",
    "logistics": "发货速度",
    "物流": "发货速度",
    "发货速度": "发货速度",
    "物流时效": "物流时效",
    "stock": "现货库存",
    "inventory": "现货库存",
    "现货库存": "现货库存",
    "factory": "源头厂家",
    "direct": "源头厂家",
    "源头厂家": "源头厂家",
    "promo": "黑五特惠",
    "discount": "黑五特惠",
    "黑五特惠": "黑五特惠",
    "trust": "质量背书",
    "信任": "质量背书",
    "质量背书": "质量背书",
}

_SELLING_POINT_CANON_MAP: dict[str, str] = {
    "price": "价格优势",
    "pricing": "价格优势",
    "cost": "价格优势",
    "价格": "价格优势",
    "价格优势": "价格优势",
    "purity": "纯度",
    "lab": "纯度",
    "coa": "纯度",
    "纯度": "纯度",
    "纯度质量": "纯度",
    "trust": "售后保障",
    "service": "售后保障",
    "support": "售后保障",
    "信任": "售后保障",
    "售后保障": "售后保障",
    "质量背书": "售后保障",
    "ship": "物流时效",
    "shipping": "物流时效",
    "delivery": "物流时效",
    "物流时效": "物流时效",
    "发货速度": "物流时效",
    "stock": "现货库存",
    "现货库存": "现货库存",
    "catalog": "品类齐全",
    "品类齐全": "品类齐全",
}

_FORMAT_TAG_CANON_MAP: dict[str, str] = {
    "img": "单图",
    "image": "单图",
    "static_image": "单图",
    "单图": "单图",
    "vid": "视频",
    "video": "视频",
    "视频": "视频",
    "carousel": "轮播",
    "轮播": "轮播",
    "ugc": "用户视角",
    "用户视角": "用户视角",
}


def normalize_hook_tag(raw: str | None, default: str = "发货速度") -> str:
    s = str(raw or "").strip()
    if not s:
        return default
    return _HOOK_TAG_CANON_MAP.get(s.lower(), s)


def normalize_selling_point_tag(raw: str | None, default: str = "纯度") -> str:
    s = str(raw or "").strip()
    if not s:
        return default
    return _SELLING_POINT_CANON_MAP.get(s.lower(), s)


def normalize_format_tag(raw: str | None, default: str = "单图") -> str:
    s = str(raw or "").strip()
    if not s:
        return default
    return _FORMAT_TAG_CANON_MAP.get(s.lower(), s)


def normalize_creative_tags(
    hook_tag: str | None,
    format_tag: str | None,
    selling_point_tag: str | None,
) -> tuple[str, str, str]:
    """Bidirectional CN/EN tag normalizer uniting `creatives_vault` (`img/price/lab/ship`) with `creative_slot_posteriors`."""
    return (
        normalize_hook_tag(hook_tag),
        normalize_format_tag(format_tag),
        normalize_selling_point_tag(selling_point_tag),
    )


def compute_market_angle_fit(country_code: str, hook_tag: str, selling_point_tag: str) -> tuple[str, float]:
    """Classify `(hook_tag, selling_point_tag)` affinity for `country_code`:
    - US primary: Quality / COA / Lab Report (paired with universal FastShip/Stock/Factory)
    - PR primary: Price Advantage / Low Barrier / Island Logistics & Timeliness (paired with universal FastShip/Stock/Factory)
    Returns `(tier, fit_delta)` where tier in `('PRIMARY', 'UNIVERSAL', 'MISMATCH')`.
    """
    cc = str(country_code or "US").upper()
    hk_norm = normalize_hook_tag(hook_tag, "")
    sp_norm = normalize_selling_point_tag(selling_point_tag, "")
    blob = f"{hook_tag or ''} {selling_point_tag or ''} {hk_norm} {sp_norm}".lower()
    has_us_primary = any(t in blob for t in US_PRIMARY_TOKENS)
    has_pr_primary = any(t in blob for t in PR_PRIMARY_TOKENS)
    has_pr_price = any(t in blob for t in ("价格", "低价", "特惠"))
    has_universal = any(t in blob for t in UNIVERSAL_TOKENS)

    if cc == "PR":
        if has_pr_primary:
            return "PRIMARY", 0.16
        if has_us_primary and not has_pr_primary:
            return "MISMATCH", -0.12
        return ("UNIVERSAL", 0.04) if has_universal else ("UNIVERSAL", 0.0)

    # US & Tier-1 English markets
    if has_us_primary and not has_pr_price:
        return "PRIMARY", 0.16
    if has_pr_price:
        return "MISMATCH", -0.16
    return ("UNIVERSAL", 0.05) if has_universal else ("UNIVERSAL", 0.0)


def scrub_voc_pii(text: str | None) -> str:
    """Strictly scrub customer emails, phone numbers, and street addresses before DB persistence or LLM calls."""
    s = str(text or "").strip()
    if not s:
        return ""
    s = VOC_EMAIL_RE.sub("[已脱敏邮箱]", s)
    s = VOC_PHONE_RE.sub("[已脱敏电话]", s)
    s = VOC_ADDR_RE.sub("[已脱敏地址]", s)
    s = VOC_ZIP_RE.sub("[已脱敏邮编]", s)
    return s


def _parse_utc_dt(raw: str | None) -> datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            return datetime.fromisoformat(s + "T23:59:59+00:00")
        if s.endswith("Z"):
            return datetime.fromisoformat(s[:-1] + "+00:00")
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _tokenize_keywords(text: str) -> list[str]:
    toks = re.findall(r"[A-Za-z0-9_>=%+]{2,}|[\u4e00-\u9fff]{2,6}", str(text or ""))
    seen: list[str] = []
    for t in toks:
        tl = t.lower()
        if tl not in seen:
            seen.append(tl)
        if len(seen) >= 24:
            break
    return seen


def infer_sku_bundle_tier(featured_skus: list[str], avg_paid_aov_usd: float, paid_orders_cnt: int) -> str:
    if paid_orders_cnt > 0 and avg_paid_aov_usd >= 450.0:
        return "WHALE_KIT"
    clean_skus = [str(x).upper() for x in (featured_skus or []) if x]
    if len(clean_skus) >= 4:
        return "WHALE_KIT"
    if len(clean_skus) == 1 and clean_skus[0] in ENTRY_GATEWAY_SKUS and (paid_orders_cnt == 0 or avg_paid_aov_usd < 180.0):
        return "ENTRY_SINGLE"
    return "STANDARD_MULTI"


def compute_order_margins_by_creative(con: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """Compute exact pre-ad accounting margin and immediate pre-ad cash margin per `attributed_cr_id`."""
    ch_map: dict[str, tuple[float, float]] = {}
    for ch in con.execute("SELECT channel_code, fee_rate, reserve_rate FROM payment_channels").fetchall():
        fee_v = float(ch["fee_rate"]) if ch["fee_rate"] is not None else 0.12
        res_v = float(ch["reserve_rate"]) if ch["reserve_rate"] is not None else 0.10
        ch_map[str(ch["channel_code"]).upper()] = (fee_v, res_v)

    default_fee, default_res = 0.12, 0.10
    if ch_map:
        # Use weighted/median active channel if order's payment_channel is unspecified
        first_ch = next(iter(ch_map.values()))
        default_fee, default_res = first_ch

    rows = con.execute(
        """
        SELECT order_id, attributed_cr_id, customer_hash, payment_status, payment_channel,
               gross_paid_usd, cogs_100box_usd, snapshot_cogs_usd, shipping_cost_usd, created_at_gmt
        FROM unified_orders
        WHERE is_internal_test = 0 AND attributed_cr_id IS NOT NULL
        ORDER BY created_at_gmt ASC
        """
    ).fetchall()

    out: dict[str, dict[str, Any]] = {}
    last_vso_dt: dict[tuple[str, str], datetime] = {}

    for r in rows:
        cr_id = str(r["attributed_cr_id"])
        rec = out.setdefault(
            cr_id,
            {
                "vso_cnt": 0,
                "paid_orders_cnt": 0,
                "gross_paid_usd": 0.0,
                "pre_ad_acct_margin_usd": 0.0,
                "pre_ad_cash_margin_usd": 0.0,
            },
        )
        chash = str(r["customer_hash"] or r["order_id"])
        dt = _parse_utc_dt(r["created_at_gmt"]) or datetime.now(timezone.utc)
        prev = last_vso_dt.get((cr_id, chash))
        if prev is None or (dt - prev).total_seconds() >= 86400:
            rec["vso_cnt"] += 1
            last_vso_dt[(cr_id, chash)] = dt

        if str(r["payment_status"] or "").upper() == "PAID":
            ch_key = str(r["payment_channel"] or "").upper()
            fee_r, res_r = ch_map.get(ch_key, (default_fee, default_res))
            gross = float(r["gross_paid_usd"] or 0.0)
            cogs = float(r["snapshot_cogs_usd"] if r["snapshot_cogs_usd"] is not None else (r["cogs_100box_usd"] or 0.0))
            ship = float(r["shipping_cost_usd"] or 0.0)
            acct_m = gross * (1.0 - fee_r) - cogs - ship
            cash_m = acct_m - gross * res_r
            rec["paid_orders_cnt"] += 1
            rec["gross_paid_usd"] += gross
            rec["pre_ad_acct_margin_usd"] += acct_m
            rec["pre_ad_cash_margin_usd"] += cash_m

    # Also add qualified WhatsApp wholesale inquiries to `vso_cnt`
    wa_rows = con.execute(
        """
        SELECT global_cr_id, COALESCE(SUM(COALESCE(qualified_leads_cnt, 1)), 0) AS q_cnt
        FROM whatsapp_inquiries_ledger
        WHERE is_qualified_wholesale = 1 AND global_cr_id IS NOT NULL
        GROUP BY global_cr_id
        """
    ).fetchall()
    for wr in wa_rows:
        cid = str(wr["global_cr_id"])
        rec = out.setdefault(
            cid,
            {
                "vso_cnt": 0,
                "paid_orders_cnt": 0,
                "gross_paid_usd": 0.0,
                "pre_ad_acct_margin_usd": 0.0,
                "pre_ad_cash_margin_usd": 0.0,
            },
        )
        rec["vso_cnt"] += int(wr["q_cnt"] or 0)

    return out


def compute_external_and_voc_boosts(con: sqlite3.Connection) -> tuple[dict[tuple[str, str, str], float], dict[tuple[str, str, str], float]]:
    """Compute normalized [0.0, 0.25] `adlib_longevity_boost` (from `intel_creatives`) and `voc_demand_boost` (`whatsapp_voc_insights`).
    Filters out zombie page-like posts and down-weights WhatsApp inquiry funnels when boosting Website Purchase hooks!
    """
    adlib_raw: dict[tuple[str, str, str], float] = {}
    intel_rows = con.execute(
        """
        SELECT ic.visual_category, ic.funnel_type, ic.cta, ic.max_running_days,
               ic.collation_count, ic.seen_ads_count, ic.countries_json
        FROM site_adlib_favorites sf
        JOIN intel_creatives ic ON ic.id = sf.intel_id
        WHERE ic.archived = 0
          AND sf.starred = 1
          AND COALESCE(sf.learning_status, 'NONE') = 'LEARNED'
          AND ic.visual_category != '非多肽噪音已拦截'
          AND COALESCE(ic.max_running_days, 0) >= 30
        """
    ).fetchall()

    for r in intel_rows:
        days = int(r["max_running_days"] or 0)
        variants = max(int(r["collation_count"] or 1), int(r["seen_ads_count"] or 1))
        if variants < 2 and days < 45:
            continue
        cta_low = str(r["cta"] or "").lower()
        if any(z in cta_low for z in ("like page", "follow", "visit profile", "点赞")):
            continue
        funnel = str(r["funnel_type"] or "").upper()
        # Website direct-buy funnels get 1.0x weight; WhatsApp/DM funnels get 0.35x visual-only transfer weight
        funnel_w = 1.0 if ("SITE" in funnel or "WEB" in funnel or "SHOP" in cta_low or "LEARN" in cta_low) else 0.35
        longevity_w = (1.5 if days >= 60 else 1.0) * funnel_w

        vcat = str(r["visual_category"] or "")
        if "冷链" in vcat or "美仓" in vcat:
            mapped_pairs = [("发货速度", "现货库存"), ("现货库存", "发货速度")]
        elif "COA" in vcat or "HPLC" in vcat or "源头" in vcat:
            mapped_pairs = [("源头厂家", "纯度"), ("现货库存", "纯度")]
        elif "批发" in vcat:
            mapped_pairs = [("黑五特惠", "价格优势"), ("源头厂家", "价格优势")]
        else:
            mapped_pairs = [("发货速度", "纯度"), ("现货库存", "纯度")]

        try:
            c_list = json.loads(r["countries_json"] or '["US"]')
        except ValueError:
            c_list = ["US"]
        target_countries = ["US", "PR"] if ("GLOBAL" in c_list or "ALL" in c_list or not c_list) else [str(c).upper() for c in c_list]

        for cc in target_countries:
            if cc == "PR":
                if "批发" in vcat:
                    cc_pairs = [("价格优势", "物流时效"), ("发货速度", "价格优势")]
                elif "冷链" in vcat or "美仓" in vcat:
                    cc_pairs = [("物流时效", "保温防热"), ("物流时效", "低价门槛")]
                else:
                    cc_pairs = [("价格优势", "物流时效"), ("物流时效", "低价门槛")]
            else:
                if "COA" in vcat or "HPLC" in vcat or "源头" in vcat:
                    cc_pairs = [("COA检验报告", "纯度质量"), ("源头厂家", "COA检验报告")]
                elif "冷链" in vcat or "美仓" in vcat:
                    cc_pairs = [("质量背书", "现货库存"), ("发货速度", "纯度")]
                else:
                    cc_pairs = [("COA检验报告", "纯度质量"), ("发货速度", "纯度")]
            for hk, sp in cc_pairs:
                adlib_raw[(cc, hk, sp)] = adlib_raw.get((cc, hk, sp), 0.0) + longevity_w * 0.04

    adlib_boost = {k: round(min(0.25, v), 4) for k, v in adlib_raw.items()}

    voc_raw: dict[tuple[str, str, str], float] = {}
    voc_rows = con.execute(
        """
        SELECT country_code, objection_category, mapped_hook_tag, mapped_selling_point_tag,
               hit_count, rescued_paid_orders_cnt
        FROM whatsapp_voc_insights
        WHERE status = 'APPROVED_ACTIVE'
        """
    ).fetchall()
    for vr in voc_rows:
        cc = str(vr["country_code"] or "US").upper()
        cat_meta = OBJECTION_CATEGORY_META.get(str(vr["objection_category"] or "").upper(), OBJECTION_CATEGORY_META["SHIPPING_CUSTOMS"])
        hk = str(vr["mapped_hook_tag"] or cat_meta["hook_tag"])
        sp = str(vr["mapped_selling_point_tag"] or cat_meta["selling_point_tag"])
        hits = max(1, int(vr["hit_count"] or 1))
        rescued = max(0, int(vr["rescued_paid_orders_cnt"] or 0))
        pts = min(0.25, 0.045 * hits + 0.06 * rescued)
        voc_raw[(cc, hk, sp)] = min(0.25, voc_raw.get((cc, hk, sp), 0.0) + pts)
        voc_raw[(cc, hk, "*")] = min(0.25, voc_raw.get((cc, hk, "*"), 0.0) + pts * 0.8)

    voc_boost = {k: round(min(0.25, v), 4) for k, v in voc_raw.items()}
    return adlib_boost, voc_boost


def evaluate_creative_runs_for_knowledge_vault(
    reg: DynamicRegistry,
    *,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate all creatives & ad snapshots through the 4 Anti-Poisoning Gates and compute proposed L2 Posteriors + L3 Cases."""
    con = reg.con
    now_dt = now_utc or datetime.now(timezone.utc)
    settle_hours = reg.get_float("t3_settle_hours", 72.0)
    target_vso_cpa_default = reg.get_float("cpqi_target_usd", 35.0)
    ord_margins = compute_order_margins_by_creative(con)
    adlib_boost_map, voc_boost_map = compute_external_and_voc_boosts(con)

    c_rules: dict[str, dict[str, Any]] = {}
    for cr_row in con.execute("SELECT * FROM country_market_rules WHERE is_active = 1").fetchall():
        c_rules[str(cr_row["country_code"]).upper()] = dict(cr_row)

    # Aggregate ad spend, real outlay (with account topup_fee_rate), clicks, impr, latest snapshot age & banned status per creative
    ad_rows = con.execute(
        """
        SELECT COALESCE(v.global_cr_id, '') AS global_cr_id,
               v.site_id,
               v.country_code,
               COALESCE(v.attribution_mode, 'BOUND_VERIFIED') AS snap_attr_mode,
               COALESCE(l.topup_fee_rate, 0.05) AS topup_fee_rate,
               COALESCE(l.account_status, 'ACTIVE') AS account_status,
               SUM(v.spend_usd) AS panel_spend,
               SUM(v.spend_usd * (1.0 + COALESCE(l.topup_fee_rate, 0.05))) AS real_outlay,
               SUM(v.impressions) AS impr,
               SUM(v.link_clicks) AS clk,
               SUM(v.landing_page_views) AS lpv,
               SUM(v.checkouts_initiated) AS ic,
               SUM(v.fb_purchases) AS fb_pur,
               MAX(COALESCE(v.imported_at, v.report_end_date)) AS latest_ts,
               MAX(v.report_end_date) AS latest_report_date
        FROM v_ad_canonical_latest v
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
        WHERE COALESCE(v.ad_objective_kind, 'WEBSITE_CONVERSION') != 'MESSAGING'
        GROUP BY COALESCE(NULLIF(v.global_cr_id, ''), v.ad_id || ':' || v.country_code), v.country_code, COALESCE(l.account_status, 'ACTIVE')
        """
    ).fetchall()

    cv_map: dict[str, dict[str, Any]] = {
        str(r["global_cr_id"]): dict(r)
        for r in con.execute(
            "SELECT * FROM creatives_vault WHERE lifecycle_state NOT IN ('DRAFT', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED')"
        ).fetchall()
    }

    censored_early_ban_ids: list[str] = []
    held_intraday_cnt = 0
    excluded_legacy_zero_cnt = 0
    settled_bound_cnt = 0
    seeded_legacy_winners_cnt = 0

    # Slot accumulators keyed by (country_code, hook_tag, selling_point_tag, landing_type, sku_bundle_tier)
    slot_stats: dict[tuple[str, str, str, str, str], dict[str, float]] = {}
    distilled_cases: list[dict[str, Any]] = []

    def _add_to_slot(
        cc: str,
        hk: str,
        sp_tag: str,
        ltype: str,
        stier: str,
        *,
        run_w: float,
        win_w: float,
        vso_n: int,
        paid_n: int,
        outlay: float,
        acct_m: float,
        cash_m: float,
    ) -> None:
        key = (cc, hk or "发货速度", sp_tag or "纯度", ltype or "CATEGORY", stier or "STANDARD_MULTI")
        s = slot_stats.setdefault(
            key,
            {
                "runs": 0.0,
                "wins": 0.0,
                "vso_cnt": 0,
                "paid_cnt": 0,
                "outlay": 0.0,
                "acct_margin": 0.0,
                "cash_margin": 0.0,
            },
        )
        s["runs"] += run_w
        s["wins"] += win_w
        s["vso_cnt"] += int(vso_n)
        s["paid_cnt"] += int(paid_n)
        s["outlay"] += float(outlay)
        s["acct_margin"] += float(acct_m)
        s["cash_margin"] += float(cash_m)

    # Group ad_rows by global_cr_id when bound, else handle unbound legacy snapshots
    by_bound_cr: dict[str, list[dict[str, Any]]] = {}
    unbound_legacy_snaps: list[dict[str, Any]] = []
    for ar in ad_rows:
        d = dict(ar)
        cid = str(d["global_cr_id"] or "").strip()
        if cid and cid in cv_map:
            by_bound_cr.setdefault(cid, []).append(d)
        else:
            unbound_legacy_snaps.append(d)

    # Capture $0-spend HARD_BLOCKED / REJECTED creatives directly from `creatives_vault` even before any CSV snapshot exists
    for cid, cv in cv_map.items():
        if cid in by_bound_cr:
            continue
        lc_u0 = str(cv.get("lifecycle_state") or "").upper()
        if lc_u0 in ("HARD_BLOCKED", "REJECTED", "DISAPPROVED"):
            censored_early_ban_ids.append(cid)
            cc0 = str(cv.get("target_country") or "US").upper()
            norm_hk0 = normalize_hook_tag(cv.get("hook_tag"), "价格优势")
            norm_sp0 = normalize_selling_point_tag(cv.get("selling_point_tag"), "纯度")
            distilled_cases.append(
                {
                    "case_id": f"case_comp_rej_{cid}",
                    "source_cr_id": cid,
                    "site_id": cv.get("site_id"),
                    "country_code": cc0,
                    "polarity": "COMPLIANCE_REJECTED",
                    "hook_tag": norm_hk0,
                    "selling_point_tag": norm_sp0,
                    "camera_angle_tag": str(cv.get("camera_angle_tag") or "UNKNOWN"),
                    "scene_carrier_tag": str(cv.get("scene_carrier_tag") or "UNKNOWN"),
                    "cash_poas_ratio": None,
                    "realized_cps_usd": None,
                    "failure_stage": "COMPLIANCE_PRE_DELIVERY",
                    "attribution_mode": str(cv.get("attribution_mode") or "BOUND_VERIFIED").strip().upper(),
                    "title_cn": f"零花费前置拒登/拦截合规负样本 ({cc0})",
                    "lesson_summary_cn": "该素材尚未产生消耗即在前置审图或平台初审被硬拒/封停，已豁免后验胜率惩罚并记入合规避坑负样本库，后续严禁复用其违禁文案与画面元素。",
                    "copy_snippet": str(cv.get("primary_text") or "")[:160],
                    "keyword_tokens_json": json.dumps(_tokenize_keywords(f"拒登 拦截 合规 {norm_hk0} {norm_sp0} {cv.get('primary_text')}"), ensure_ascii=False),
                }
            )

    for cid, snaps in by_bound_cr.items():
        cv = cv_map[cid]
        cc = str(cv.get("target_country") or snaps[0].get("country_code") or "US").upper()
        c_rule = c_rules.get(cc) or c_rules.get("US") or {"stage1_spend_usd": 22.0, "stage2_spend_usd": 45.0, "fallback_breakeven_cpa": 117.05}
        stage1_spend = float(c_rule.get("stage1_spend_usd") or 22.0)
        fb_be_cpa = float(c_rule.get("fallback_breakeven_cpa") or 117.05)

        panel_sp = sum(float(x["panel_spend"] or 0.0) for x in snaps)
        real_outlay = sum(float(x["real_outlay"] or 0.0) for x in snaps)
        impr = sum(int(x["impr"] or 0) for x in snaps)
        clk = sum(int(x["clk"] or 0) for x in snaps)
        lpv = sum(int(x["lpv"] or 0) for x in snaps)
        fb_ic = sum(int(x["ic"] or 0) for x in snaps)
        fb_pur = sum(int(x["fb_pur"] or 0) for x in snaps)

        attr_mode = str(cv.get("attribution_mode") or "BOUND_VERIFIED").upper()
        if any(str(x["snap_attr_mode"] or "").upper() == "LEGACY_UNBOUND" for x in snaps):
            attr_mode = "LEGACY_UNBOUND"

        all_in_banned_or_disabled = all(str(x["account_status"] or "ACTIVE").upper() in ("BANNED", "DISABLED") for x in snaps)

        om = ord_margins.get(cid, {"vso_cnt": 0, "paid_orders_cnt": 0, "gross_paid_usd": 0.0, "pre_ad_acct_margin_usd": 0.0, "pre_ad_cash_margin_usd": 0.0})
        paid_n = max(int(om["paid_orders_cnt"]), fb_pur if attr_mode == "LEGACY_UNBOUND" else 0)
        if attr_mode != "LEGACY_UNBOUND":
            paid_n = int(om["paid_orders_cnt"]) or fb_pur
        vso_n = max(int(om["vso_cnt"]), fb_ic)

        acct_margin = float(om["pre_ad_acct_margin_usd"])
        cash_margin = float(om["pre_ad_cash_margin_usd"])
        if paid_n > 0 and int(om["paid_orders_cnt"]) == 0 and fb_pur > 0:
            # Estimate conservative pre-ad margin when only Meta pixel purchase count is present on legacy seed
            acct_margin = fb_pur * fb_be_cpa * 1.08
            cash_margin = fb_pur * fb_be_cpa

        cash_poas = round(cash_margin / real_outlay, 4) if real_outlay > 0 else None
        realized_cps = round(real_outlay / paid_n, 2) if paid_n > 0 else None
        vso_cpa = round(real_outlay / vso_n, 2) if vso_n > 0 else None
        avg_aov = (float(om["gross_paid_usd"]) / int(om["paid_orders_cnt"])) if int(om["paid_orders_cnt"]) > 0 else 0.0

        try:
            f_skus = json.loads(cv.get("featured_skus_json") or "[]")
        except ValueError:
            f_skus = []
        sku_tier = infer_sku_bundle_tier(f_skus, avg_aov, paid_n)

        # ---- GATE 3: Early Account-Ban Censoring & P3-4 `COMPLIANCE_REJECTED` Capture ----
        lc_upper = str(cv.get("lifecycle_state") or "").upper()
        is_compliance_rejected = bool(
            panel_sp <= 1.0
            and paid_n == 0
            and vso_n == 0
            and (
                all_in_banned_or_disabled
                or lc_upper in ("HARD_BLOCKED", "REJECTED", "DISAPPROVED")
            )
        )
        if is_compliance_rejected:
            censored_early_ban_ids.append(cid)
            norm_hk_rej = normalize_hook_tag(cv.get("hook_tag"), "价格优势")
            norm_sp_rej = normalize_selling_point_tag(cv.get("selling_point_tag"), "纯度")
            distilled_cases.append(
                {
                    "case_id": f"case_comp_rej_{cid}",
                    "source_cr_id": cid,
                    "site_id": cv.get("site_id"),
                    "country_code": cc,
                    "polarity": "COMPLIANCE_REJECTED",
                    "hook_tag": norm_hk_rej,
                    "selling_point_tag": norm_sp_rej,
                    "camera_angle_tag": str(cv.get("camera_angle_tag") or "UNKNOWN"),
                    "scene_carrier_tag": str(cv.get("scene_carrier_tag") or "UNKNOWN"),
                    "cash_poas_ratio": None,
                    "realized_cps_usd": None,
                    "failure_stage": "COMPLIANCE_PRE_DELIVERY",
                    "attribution_mode": attr_mode,
                    "title_cn": f"极速拒登/封停合规负样本 ({cc} · 花费 ${panel_sp:.2f})",
                    "lesson_summary_cn": f"该素材起量前花费 <= $1.00（${panel_sp:.2f}）即触发封停或合规拒登，已豁免后验胜率惩罚并记入合规避坑负样本库，后续严禁复用其文案与画面元素。",
                    "copy_snippet": str(cv.get("primary_text") or "")[:160],
                    "keyword_tokens_json": json.dumps(_tokenize_keywords(f"拒登 合规 {norm_hk_rej} {norm_sp_rej} {cv.get('primary_text')}"), ensure_ascii=False),
                }
            )
            continue

        if lc_upper == "HARD_BLOCKED":
            continue

        if all_in_banned_or_disabled and panel_sp < stage1_spend and paid_n == 0 and vso_n == 0:
            censored_early_ban_ids.append(cid)
            continue

        # ---- GATE 2: `LEGACY_UNBOUND` One-Way Filter ----
        if attr_mode == "LEGACY_UNBOUND":
            cpa_panel = (panel_sp / paid_n) if paid_n > 0 else None
            raw_ptxt = str(cv.get("primary_text") or "").strip()
            is_csv_placeholder_tag = (
                (not raw_ptxt or raw_ptxt.startswith("(老站历史未绑码计划"))
                and str(cv.get("hook_tag") or "") == "现货库存"
                and str(cv.get("selling_point_tag") or "") == "纯度"
            )
            if paid_n >= 2 and cpa_panel is not None and cpa_panel <= fb_be_cpa:
                seeded_legacy_winners_cnt += 1
                # Do NOT let hardcoded CSV import placeholder ('现货库存' x '纯度' on unbound legacy campaigns like PR B2)
                # poison country-specific Bayes angle ranking!
                norm_hk = normalize_hook_tag(cv.get("hook_tag"), "发货速度")
                norm_sp = normalize_selling_point_tag(cv.get("selling_point_tag"), "纯度")
                if not is_csv_placeholder_tag:
                    _add_to_slot(
                        cc,
                        norm_hk,
                        norm_sp,
                        str(cv.get("landing_type") or "CATEGORY"),
                        sku_tier,
                        run_w=0.5,
                        win_w=0.5,
                        vso_n=vso_n,
                        paid_n=paid_n,
                        outlay=real_outlay * 0.5,
                        acct_m=acct_margin * 0.5,
                        cash_m=cash_margin * 0.5,
                    )
                distilled_cases.append(
                    {
                        "case_id": f"case_leg_win_{cid}",
                        "source_cr_id": cid,
                        "site_id": cv.get("site_id"),
                        "country_code": cc,
                        "polarity": "POSITIVE_WINNER",
                        "hook_tag": norm_hk,
                        "selling_point_tag": norm_sp,
                        "camera_angle_tag": str(cv.get("camera_angle_tag") or "UNKNOWN"),
                        "scene_carrier_tag": str(cv.get("scene_carrier_tag") or "UNKNOWN"),
                        "cash_poas_ratio": round(cash_poas, 2) if cash_poas is not None else 1.25,
                        "realized_cps_usd": realized_cps,
                        "failure_stage": "NONE",
                        "attribution_mode": "LEGACY_UNBOUND",
                        "title_cn": f"历史验证赢家种子 ({cc} · {norm_hk}+{norm_sp})",
                        "lesson_summary_cn": f"历史实盘跑出 {paid_n} 单（实收单均 CPS ${realized_cps or cpa_panel:.2f} <= 预警线），以 0.5 保守正样本权重注入先验。",
                        "copy_snippet": str(cv.get("primary_text") or "")[:160],
                        "keyword_tokens_json": json.dumps(_tokenize_keywords(f"{norm_hk} {norm_sp} {cv.get('primary_text')}"), ensure_ascii=False),
                    }
                )
            else:
                excluded_legacy_zero_cnt += 1
            continue

        # ---- GATE 1: `T+72h` Settlement Lock ----
        is_explicitly_settled = bool(cv.get("t3_settled_at"))
        latest_snap_dt = max(
            filter(
                None,
                [
                    _parse_utc_dt(x["latest_report_date"] + "T00:00:00Z" if x.get("latest_report_date") and len(str(x["latest_report_date"])) == 10 else x.get("latest_ts"))
                    for x in snaps
                ],
            ),
            default=_parse_utc_dt(cv.get("created_at")),
        )
        # Also inspect actual wall-clock ingestion recency when report_end_date is today
        latest_ingested_dt = max(filter(None, [_parse_utc_dt(x.get("latest_ts")) for x in snaps]), default=None)
        age_hours_report = ((now_dt - latest_snap_dt).total_seconds() / 3600.0) if latest_snap_dt else 0.0
        age_hours_ingest = ((now_dt - latest_ingested_dt).total_seconds() / 3600.0) if latest_ingested_dt else age_hours_report

        fast_track_whale = bool(cash_poas is not None and cash_poas >= 1.5 and paid_n >= 2)
        if (not is_explicitly_settled) and (not fast_track_whale):
            # If both report date AND ingestion timestamp are newer than settle_hours, hold out as intraday/unsettled!
            if age_hours_report < settle_hours and age_hours_ingest < settle_hours:
                held_intraday_cnt += 1
                continue

        if panel_sp < stage1_spend and paid_n == 0 and vso_n < 2:
            held_intraday_cnt += 1
            continue

        settled_bound_cnt += 1
        is_profitable_win = bool(
            (cash_poas is not None and cash_poas >= 1.0)
            or (paid_n >= 1 and realized_cps is not None and realized_cps <= fb_be_cpa)
            or (vso_n >= 2 and vso_cpa is not None and vso_cpa <= target_vso_cpa_default)
        )
        win_val = 1.0 if is_profitable_win else 0.0

        norm_hk = normalize_hook_tag(cv.get("hook_tag"), "发货速度")
        norm_sp = normalize_selling_point_tag(cv.get("selling_point_tag"), "纯度")
        _add_to_slot(
            cc,
            norm_hk,
            norm_sp,
            str(cv.get("landing_type") or "CATEGORY"),
            sku_tier,
            run_w=1.0,
            win_w=win_val,
            vso_n=vso_n,
            paid_n=paid_n,
            outlay=real_outlay,
            acct_m=acct_margin,
            cash_m=cash_margin,
        )

        ctr_pct = (clk * 100.0 / impr) if impr > 0 else 0.0
        if all_in_banned_or_disabled and is_profitable_win:
            polarity = "DEAD_ACCOUNT_GEM"
            f_stage = "NONE"
            title = f"封禁户遗珠赢家 ({cc} · 现金毛利回报比 {cash_poas or 1.2:.2f}x)"
            lesson = (
                f"该素材在账户封停前已跑出 {paid_n} 笔实付单（现金毛利回报比 POAS {cash_poas or 1.2:.2f}x），"
                "属高转化好钩子但原图已染封禁户指纹，严禁原图直发，必须执行跨站三必改重拍复用文案骨架。"
            )
        elif is_profitable_win:
            polarity = "POSITIVE_WINNER"
            f_stage = "NONE"
            poas_txt = f"现金毛利回报比 POAS {cash_poas:.2f}x" if cash_poas is not None else f"高意向提交 CPA ${vso_cpa:.2f}"
            cps_txt = f"，实收单均 CPS ${realized_cps:.2f}" if realized_cps is not None else ""
            title = f"T+72h 结案验证赢家 ({cc} · {norm_hk}+{norm_sp})"
            lesson = f"真实投入 ${real_outlay:.2f} 达成盈利胜出（{poas_txt}{cps_txt}），直购链路与规格组合已验证有效。"
        else:
            if panel_sp < 50.0 and paid_n == 0:
                continue
            # Cashier Shield Gate: if creative drove >=2 checkouts with 0 paid orders while site cashier pay rate collapsed (<30%),
            # do NOT mislabel it as a creative `NEGATIVE_PITFALL` — protect creative from payment gateway outages!
            if vso_n >= 2 and paid_n == 0:
                gw_r = con.execute(
                    "SELECT COUNT(*) AS tot, COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid FROM unified_orders WHERE site_id = ? AND is_internal_test = 0",
                    (cv.get("site_id"),),
                ).fetchone()
                if gw_r and int(gw_r["tot"] or 0) >= 5 and (int(gw_r["paid"] or 0) / max(1, int(gw_r["tot"] or 1))) < 0.30:
                    continue
            polarity = "NEGATIVE_PITFALL"
            if ctr_pct < 1.0:
                f_stage = "FRONTEND_CTR_DEAD"
                stage_cn = f"首屏点击率低迷 ({ctr_pct:.2f}%)"
            elif vso_n == 0:
                f_stage = "LP_DROP"
                stage_cn = "进站后零加购/零结账流失"
            else:
                f_stage = "CHECKOUT_UNCONVERTED"
                stage_cn = f"有 {vso_n} 次结账提交但未完成实付或毛利不足"
            title = f"实盘证伪避坑案例 ({cc} · 折损在{stage_cn})"
            lesson = f"累计真实投入 ${real_outlay:.2f} 未达盈利线（{stage_cn}），后续同市场处方应规避该卖点/文案组合。"

        distilled_cases.append(
            {
                "case_id": f"case_{cid}",
                "source_cr_id": cid,
                "site_id": cv.get("site_id"),
                "country_code": cc,
                "polarity": polarity,
                "hook_tag": norm_hk,
                "selling_point_tag": norm_sp,
                "camera_angle_tag": str(cv.get("camera_angle_tag") or "UNKNOWN"),
                "scene_carrier_tag": str(cv.get("scene_carrier_tag") or "UNKNOWN"),
                "cash_poas_ratio": round(cash_poas, 2) if cash_poas is not None else None,
                "realized_cps_usd": realized_cps,
                "failure_stage": f_stage,
                "attribution_mode": "BOUND_VERIFIED",
                "title_cn": title,
                "lesson_summary_cn": lesson,
                "copy_snippet": str(cv.get("primary_text") or "")[:160],
                "keyword_tokens_json": json.dumps(_tokenize_keywords(f"{norm_hk} {norm_sp} {cv.get('primary_text')}"), ensure_ascii=False),
            }
        )

    # Also seed proven unbound legacy multi-purchase country winners (0.5 weight) if no bound creative matched them
    for usnap in unbound_legacy_snaps:
        cc = str(usnap.get("country_code") or "US").upper()
        c_rule = c_rules.get(cc) or c_rules.get("US") or {"fallback_breakeven_cpa": 117.05}
        fb_be = float(c_rule.get("fallback_breakeven_cpa") or 117.05)
        pur = int(usnap.get("fb_pur") or 0)
        sp = float(usnap.get("panel_spend") or 0.0)
        outlay = float(usnap.get("real_outlay") or sp * 1.05)
        if pur >= 2 and sp > 0 and (sp / pur) <= fb_be:
            seeded_legacy_winners_cnt += 1
            est_cash_m = pur * fb_be * 1.05
            _add_to_slot(
                cc,
                "发货速度",
                "纯度",
                "CATEGORY",
                "STANDARD_MULTI",
                run_w=0.5,
                win_w=0.5,
                vso_n=max(pur, int(usnap.get("ic") or 0)),
                paid_n=pur,
                outlay=outlay * 0.5,
                acct_m=est_cash_m * 1.08 * 0.5,
                cash_m=est_cash_m * 0.5,
            )
        else:
            excluded_legacy_zero_cnt += 1

    # Ensure market-differentiated baseline arms exist for active markets ('US', 'PR')
    for cc in ("US", "PR"):
        for hk, sp_t, lt, st in DEFAULT_MARKET_ARMS.get(cc, DEFAULT_MARKET_ARMS["US"]):
            slot_stats.setdefault(
                (cc, hk, sp_t, lt, st),
                {"runs": 0.0, "wins": 0.0, "vso_cnt": 0, "paid_cnt": 0, "outlay": 0.0, "acct_margin": 0.0, "cash_margin": 0.0},
            )

    # ---- 3-Level Hierarchical Empirical-Bayes Shrinkage (`kappa = 4.0`) ----
    kappa = 4.0
    now_iso = utc_now_iso()
    posteriors: list[dict[str, Any]] = []

    countries_all = sorted({k[0] for k in slot_stats.keys()})
    for cc in countries_all:
        cc_items = [(k, v) for k, v in slot_stats.items() if k[0] == cc]
        tot_runs_cc = sum(v["runs"] for _, v in cc_items)
        tot_wins_cc = sum(v["wins"] for _, v in cc_items)
        mu_0 = 0.25 if tot_runs_cc < 5.0 else max(0.05, min(0.90, tot_wins_cc / tot_runs_cc))

        # Level 1: Country + Hook
        hooks_cc = sorted({k[1] for k, _ in cc_items})
        mu_1_map: dict[str, float] = {}
        for hk in hooks_cc:
            l1_Group = [v for k, v in cc_items if k[1] == hk]
            r1 = sum(x["runs"] for x in l1_Group)
            w1 = sum(x["wins"] for x in l1_Group)
            out1 = sum(x["outlay"] for x in l1_Group)
            paid1 = sum(int(x["paid_cnt"]) for x in l1_Group)
            vso1 = sum(int(x["vso_cnt"]) for x in l1_Group)
            acct1 = sum(x["acct_margin"] for x in l1_Group)
            cash1 = sum(x["cash_margin"] for x in l1_Group)
            mu_1 = (kappa * mu_0 + w1) / (kappa + r1)
            mu_1_map[hk] = mu_1
            v_boost1 = voc_boost_map.get((cc, hk, "*"), 0.0)
            posteriors.append(
                {
                    "slot_key": f"1|{cc}|{hk}|*|*|*",
                    "hierarchy_level": 1,
                    "country_code": cc,
                    "hook_tag": hk,
                    "selling_point_tag": "*",
                    "landing_type": "*",
                    "sku_bundle_tier": "*",
                    "settled_runs_n": round(r1, 3),
                    "profitable_wins_n": round(w1, 3),
                    "vso_total_cnt": vso1,
                    "paid_orders_cnt": paid1,
                    "real_ad_outlay_usd": round(out1, 2),
                    "pre_ad_acct_margin_usd": round(acct1, 2),
                    "pre_ad_cash_margin_usd": round(cash1, 2),
                    "realized_cps_usd": round(out1 / paid1, 2) if paid1 > 0 else None,
                    "cash_poas_ratio": round(cash1 / out1, 3) if out1 > 0 else None,
                    "prior_mean": round(mu_0, 4),
                    "prior_strength_kappa": kappa,
                    "alpha_post": round(kappa * mu_0 + w1 + v_boost1, 4),
                    "beta_post": round(kappa * (1.0 - mu_0) + max(0.0, r1 - w1), 4),
                    "adlib_longevity_boost": 0.0,
                    "voc_demand_boost": v_boost1,
                    "last_recomputed_at": now_iso,
                }
            )

        # Level 2: Country + Hook + SellingPoint
        l2_pairs = sorted({(k[1], k[2]) for k, _ in cc_items})
        mu_2_map: dict[tuple[str, str], float] = {}
        for hk, sp_t in l2_pairs:
            l2_group = [v for k, v in cc_items if k[1] == hk and k[2] == sp_t]
            r2 = sum(x["runs"] for x in l2_group)
            w2 = sum(x["wins"] for x in l2_group)
            out2 = sum(x["outlay"] for x in l2_group)
            paid2 = sum(int(x["paid_cnt"]) for x in l2_group)
            vso2 = sum(int(x["vso_cnt"]) for x in l2_group)
            acct2 = sum(x["acct_margin"] for x in l2_group)
            cash2 = sum(x["cash_margin"] for x in l2_group)
            mu_1_parent = mu_1_map[hk]
            mu_2 = (kappa * mu_1_parent + w2) / (kappa + r2)
            mu_2_map[(hk, sp_t)] = mu_2
            a_boost2 = adlib_boost_map.get((cc, hk, sp_t), 0.0)
            v_boost2 = voc_boost_map.get((cc, hk, sp_t), voc_boost_map.get((cc, hk, "*"), 0.0))
            posteriors.append(
                {
                    "slot_key": f"2|{cc}|{hk}|{sp_t}|*|*",
                    "hierarchy_level": 2,
                    "country_code": cc,
                    "hook_tag": hk,
                    "selling_point_tag": sp_t,
                    "landing_type": "*",
                    "sku_bundle_tier": "*",
                    "settled_runs_n": round(r2, 3),
                    "profitable_wins_n": round(w2, 3),
                    "vso_total_cnt": vso2,
                    "paid_orders_cnt": paid2,
                    "real_ad_outlay_usd": round(out2, 2),
                    "pre_ad_acct_margin_usd": round(acct2, 2),
                    "pre_ad_cash_margin_usd": round(cash2, 2),
                    "realized_cps_usd": round(out2 / paid2, 2) if paid2 > 0 else None,
                    "cash_poas_ratio": round(cash2 / out2, 3) if out2 > 0 else None,
                    "prior_mean": round(mu_1_parent, 4),
                    "prior_strength_kappa": kappa,
                    "alpha_post": round(kappa * mu_1_parent + w2 + a_boost2 + v_boost2, 4),
                    "beta_post": round(kappa * (1.0 - mu_1_parent) + max(0.0, r2 - w2), 4),
                    "adlib_longevity_boost": a_boost2,
                    "voc_demand_boost": v_boost2,
                    "last_recomputed_at": now_iso,
                }
            )

        # Level 3: Full Slot (Country + Hook + SellingPoint + LandingType + SKUBundleTier)
        for ( _cc, hk, sp_t, lt, st ), v in sorted(cc_items, key=lambda x: x[0]):
            r3 = v["runs"]
            w3 = v["wins"]
            out3 = v["outlay"]
            paid3 = int(v["paid_cnt"])
            vso3 = int(v["vso_cnt"])
            acct3 = v["acct_margin"]
            cash3 = v["cash_margin"]
            mu_2_parent = mu_2_map[(hk, sp_t)]
            if r3 < 0.5:
                fit_tier, _ = compute_market_angle_fit(cc, hk, sp_t)
                if fit_tier == "PRIMARY":
                    mu_2_parent = max(mu_2_parent, 0.38)
                elif fit_tier == "MISMATCH":
                    mu_2_parent = min(mu_2_parent, 0.16)
            a_boost3 = adlib_boost_map.get((cc, hk, sp_t), 0.0)
            v_boost3 = voc_boost_map.get((cc, hk, sp_t), voc_boost_map.get((cc, hk, "*"), 0.0))
            alpha_p = kappa * mu_2_parent + w3 + a_boost3 + v_boost3
            beta_p = kappa * (1.0 - mu_2_parent) + max(0.0, r3 - w3)
            posteriors.append(
                {
                    "slot_key": f"3|{cc}|{hk}|{sp_t}|{lt}|{st}",
                    "hierarchy_level": 3,
                    "country_code": cc,
                    "hook_tag": hk,
                    "selling_point_tag": sp_t,
                    "landing_type": lt,
                    "sku_bundle_tier": st,
                    "settled_runs_n": round(r3, 3),
                    "profitable_wins_n": round(w3, 3),
                    "vso_total_cnt": vso3,
                    "paid_orders_cnt": paid3,
                    "real_ad_outlay_usd": round(out3, 2),
                    "pre_ad_acct_margin_usd": round(acct3, 2),
                    "pre_ad_cash_margin_usd": round(cash3, 2),
                    "realized_cps_usd": round(out3 / paid3, 2) if paid3 > 0 else None,
                    "cash_poas_ratio": round(cash3 / out3, 3) if out3 > 0 else None,
                    "prior_mean": round(mu_2_parent, 4),
                    "prior_strength_kappa": kappa,
                    "alpha_post": round(alpha_p, 4),
                    "beta_post": round(beta_p, 4),
                    "adlib_longevity_boost": a_boost3,
                    "voc_demand_boost": v_boost3,
                    "last_recomputed_at": now_iso,
                }
            )

    return {
        "posteriors": posteriors,
        "cases": distilled_cases,
        "censored_early_ban_ids": censored_early_ban_ids,
        "censored_early_ban_cnt": len(censored_early_ban_ids),
        "held_intraday_cnt": held_intraday_cnt,
        "excluded_legacy_zero_cnt": excluded_legacy_zero_cnt,
        "settled_bound_cnt": settled_bound_cnt,
        "seeded_legacy_winners_cnt": seeded_legacy_winners_cnt,
    }


def _snapshot_current_knowledge_tables(con: sqlite3.Connection) -> dict[str, Any]:
    return {
        "creative_slot_posteriors": [dict(r) for r in con.execute("SELECT * FROM creative_slot_posteriors ORDER BY slot_key").fetchall()],
        "contrastive_case_vault": [dict(r) for r in con.execute("SELECT * FROM contrastive_case_vault ORDER BY case_id").fetchall()],
        "scoring_rubric_weights": [dict(r) for r in con.execute("SELECT * FROM scoring_rubric_weights ORDER BY feature_key").fetchall()],
        "censored_ids": [
            str(r["global_cr_id"])
            for r in con.execute("SELECT global_cr_id FROM creatives_vault WHERE is_censored_early_ban = 1").fetchall()
        ],
    }


def _write_posteriors_and_cases_tx(con: sqlite3.Connection, posteriors: list[dict[str, Any]], cases: list[dict[str, Any]], censored_ids: list[str]) -> None:
    now_iso = utc_now_iso()
    con.execute("UPDATE creatives_vault SET is_censored_early_ban = 0 WHERE is_censored_early_ban = 1")
    for cid in censored_ids:
        con.execute("UPDATE creatives_vault SET is_censored_early_ban = 1 WHERE global_cr_id = ?", (cid,))

    con.execute("DELETE FROM creative_slot_posteriors")
    for p in posteriors:
        con.execute(
            """
            INSERT INTO creative_slot_posteriors (
                slot_key, hierarchy_level, country_code, hook_tag, selling_point_tag,
                landing_type, sku_bundle_tier, settled_runs_n, profitable_wins_n,
                vso_total_cnt, paid_orders_cnt, real_ad_outlay_usd,
                pre_ad_acct_margin_usd, pre_ad_cash_margin_usd,
                realized_cps_usd, cash_poas_ratio, prior_mean, prior_strength_kappa,
                alpha_post, beta_post, adlib_longevity_boost, voc_demand_boost, last_recomputed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                p["slot_key"],
                p["hierarchy_level"],
                p["country_code"],
                p["hook_tag"],
                p["selling_point_tag"],
                p["landing_type"],
                p["sku_bundle_tier"],
                p["settled_runs_n"],
                p["profitable_wins_n"],
                p["vso_total_cnt"],
                p["paid_orders_cnt"],
                p["real_ad_outlay_usd"],
                p["pre_ad_acct_margin_usd"],
                p["pre_ad_cash_margin_usd"],
                p["realized_cps_usd"],
                p["cash_poas_ratio"],
                p["prior_mean"],
                p["prior_strength_kappa"],
                p["alpha_post"],
                p["beta_post"],
                p["adlib_longevity_boost"],
                p["voc_demand_boost"],
                p["last_recomputed_at"],
            ),
        )

    for c in cases:
        con.execute(
            """
            INSERT INTO contrastive_case_vault (
                case_id, source_cr_id, site_id, country_code, polarity,
                hook_tag, selling_point_tag, camera_angle_tag, scene_carrier_tag,
                cash_poas_ratio, realized_cps_usd, failure_stage, attribution_mode,
                title_cn, lesson_summary_cn, copy_snippet, keyword_tokens_json,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(case_id) DO UPDATE SET
                polarity = excluded.polarity,
                cash_poas_ratio = excluded.cash_poas_ratio,
                realized_cps_usd = excluded.realized_cps_usd,
                failure_stage = excluded.failure_stage,
                title_cn = excluded.title_cn,
                lesson_summary_cn = excluded.lesson_summary_cn,
                copy_snippet = excluded.copy_snippet,
                keyword_tokens_json = excluded.keyword_tokens_json,
                updated_at = excluded.updated_at
            """,
            (
                c["case_id"],
                c.get("source_cr_id"),
                c.get("site_id"),
                c["country_code"],
                c["polarity"],
                c.get("hook_tag") or "",
                c.get("selling_point_tag") or "",
                c.get("camera_angle_tag") or "UNKNOWN",
                c.get("scene_carrier_tag") or "UNKNOWN",
                c.get("cash_poas_ratio"),
                c.get("realized_cps_usd"),
                c.get("failure_stage") or "NONE",
                c.get("attribution_mode") or "BOUND_VERIFIED",
                c["title_cn"],
                c["lesson_summary_cn"],
                c.get("copy_snippet") or "",
                c.get("keyword_tokens_json") or "[]",
                now_iso,
                now_iso,
            ),
        )


def ensure_knowledge_vault_initialized(con: sqlite3.Connection) -> None:
    """Idempotently bootstrap `creative_slot_posteriors` on cold start if empty."""
    cnt = int(con.execute("SELECT COUNT(*) AS n FROM creative_slot_posteriors").fetchone()["n"] or 0)
    if cnt > 0:
        return
    eval_res = evaluate_creative_runs_for_knowledge_vault(DynamicRegistry(con))
    if not con.in_transaction:
        con.execute("BEGIN")
    try:
        _write_posteriors_and_cases_tx(con, eval_res["posteriors"], eval_res["cases"], eval_res["censored_early_ban_ids"])
        con.commit()
    except Exception:
        con.rollback()
        raise


def refresh_live_boosts_on_posteriors(con: sqlite3.Connection) -> None:
    """Incrementally update `voc_demand_boost` & `adlib_longevity_boost` on existing posteriors without altering empirical run counts."""
    ensure_knowledge_vault_initialized(con)
    adlib_map, voc_map = compute_external_and_voc_boosts(con)
    rows = con.execute("SELECT * FROM creative_slot_posteriors").fetchall()
    now_iso = utc_now_iso()
    for r in rows:
        cc = str(r["country_code"])
        hk = str(r["hook_tag"])
        sp_t = str(r["selling_point_tag"])
        lvl = int(r["hierarchy_level"])
        old_a = float(r["adlib_longevity_boost"] or 0.0)
        old_v = float(r["voc_demand_boost"] or 0.0)
        base_alpha = max(0.01, float(r["alpha_post"]) - old_a - old_v)
        new_a = 0.0 if lvl == 1 else adlib_map.get((cc, hk, sp_t), 0.0)
        new_v = voc_map.get((cc, hk, "*"), 0.0) if lvl == 1 else voc_map.get((cc, hk, sp_t), voc_map.get((cc, hk, "*"), 0.0))
        if abs(new_a - old_a) > 1e-6 or abs(new_v - old_v) > 1e-6:
            con.execute(
                """
                UPDATE creative_slot_posteriors
                SET adlib_longevity_boost = ?, voc_demand_boost = ?, alpha_post = ?, last_recomputed_at = ?
                WHERE slot_key = ?
                """,
                (new_a, new_v, round(base_alpha + new_a + new_v, 4), now_iso, r["slot_key"]),
            )
    con.commit()


def _distill_cases_with_fast_llm(
    settings: Any | None,
    cases: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], bool]:
    """P3-4 Controlled Fast-LLM distillation for `POSITIVE_WINNER` / `NEGATIVE_PITFALL` / `COMPLIANCE_REJECTED` cases.

    Gracefully falls back to deterministic Python templates when `settings` is absent or LLM is disabled/unconfigured.
    """
    if not settings or not cases:
        return cases, False
    try:
        from ..ai.llm_router import LLMRouter

        router = LLMRouter(settings)
        if not router.public_status().get("active"):
            return cases, False

        subset = cases[:12]
        brief = [
            {
                "case_id": c["case_id"],
                "polarity": c["polarity"],
                "country_code": c["country_code"],
                "hook_tag": c["hook_tag"],
                "selling_point_tag": c["selling_point_tag"],
                "failure_stage": c["failure_stage"],
                "cash_poas_ratio": c.get("cash_poas_ratio"),
                "realized_cps_usd": c.get("realized_cps_usd"),
                "fallback_lesson_cn": c["lesson_summary_cn"],
                "copy_snippet": str(c.get("copy_snippet") or "")[:140],
            }
            for c in subset
        ]
        prompt = (
            "请为以下已通过防污染门控的多肽投放正负案例提炼高信息密度经验，每条 1-2 句直白中文（<=65字）并给出 3-6 个检索词元。\n"
            f"输入案例：{json.dumps(brief, ensure_ascii=False)}\n"
            '严格输出 JSON：{"cases":[{"case_id":"...","lesson_summary_cn":"...","keywords":["词1","词2"]}]}'
        )
        llm_res = router.generate_fast_json(
            prompt,
            system_prompt="你是跨境多肽投放知识库蒸馏专家，仅输出精准 JSON，不编造输入中没有的数字。",
        )
        if not isinstance(llm_res, dict) or not isinstance(llm_res.get("cases"), list):
            return cases, False
        by_id = {str(x.get("case_id") or ""): x for x in llm_res["cases"] if isinstance(x, dict)}
        enriched = False
        for c in subset:
            hit = by_id.get(c["case_id"])
            if not hit:
                continue
            new_lesson = str(hit.get("lesson_summary_cn") or "").strip()
            if len(new_lesson) >= 12:
                c["lesson_summary_cn"] = new_lesson[:180]
                enriched = True
            kws = hit.get("keywords")
            if isinstance(kws, list) and kws:
                merged_toks = list(dict.fromkeys([str(k).strip() for k in kws if str(k).strip()] + json.loads(c.get("keyword_tokens_json") or "[]")))[:16]
                c["keyword_tokens_json"] = json.dumps(merged_toks, ensure_ascii=False)
        return cases, enriched
    except Exception:
        return cases, False


def stage_weekly_knowledge_sync(
    con: sqlite3.Connection,
    *,
    now_utc: datetime | None = None,
    settings: Any | None = None,
) -> dict[str, Any]:
    """Generate a Gate-4 `PENDING_APPROVAL` staging batch with readable Chinese diffs without mutating live posteriors."""
    ensure_knowledge_vault_initialized(con)
    reg = DynamicRegistry(con)
    prev_snap = _snapshot_current_knowledge_tables(con)
    eval_res = evaluate_creative_runs_for_knowledge_vault(reg, now_utc=now_utc)
    eval_res["cases"], llm_distilled = _distill_cases_with_fast_llm(settings, eval_res["cases"])

    old_post_map = {p["slot_key"]: p for p in prev_snap["creative_slot_posteriors"]}
    slot_diffs_cn: list[dict[str, Any]] = []
    for np in eval_res["posteriors"]:
        if np["hierarchy_level"] != 3:
            continue
        sk = np["slot_key"]
        op = old_post_map.get(sk)
        new_mean = round(np["alpha_post"] / (np["alpha_post"] + np["beta_post"]), 4)
        old_mean = round(op["alpha_post"] / (op["alpha_post"] + op["beta_post"]), 4) if op else round(np["prior_mean"], 4)
        old_runs = float(op["settled_runs_n"]) if op else 0.0
        if abs(new_mean - old_mean) >= 0.005 or abs(np["settled_runs_n"] - old_runs) >= 0.1:
            slot_diffs_cn.append(
                {
                    "slot_key": sk,
                    "country_code": np["country_code"],
                    "hook_tag": np["hook_tag"],
                    "selling_point_tag": np["selling_point_tag"],
                    "sku_bundle_tier": np["sku_bundle_tier"],
                    "old_runs_n": old_runs,
                    "new_runs_n": np["settled_runs_n"],
                    "old_win_rate_pct": round(old_mean * 100.0, 1),
                    "new_win_rate_pct": round(new_mean * 100.0, 1),
                    "cash_poas_ratio": np["cash_poas_ratio"],
                    "realized_cps_usd": np["realized_cps_usd"],
                }
            )

    batch_id = f"ksync_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    now_iso = utc_now_iso()
    proposed_payload = {
        "posteriors": eval_res["posteriors"],
        "cases": eval_res["cases"],
        "censored_early_ban_ids": eval_res["censored_early_ban_ids"],
        "summary_stats": {
            "settled_bound_cnt": eval_res["settled_bound_cnt"],
            "seeded_legacy_winners_cnt": eval_res["seeded_legacy_winners_cnt"],
            "censored_early_ban_cnt": eval_res["censored_early_ban_cnt"],
            "held_intraday_cnt": eval_res["held_intraday_cnt"],
            "excluded_legacy_zero_cnt": eval_res["excluded_legacy_zero_cnt"],
        },
        "slot_diffs_cn": slot_diffs_cn,
    }

    # Staging preview is strictly side-effect-free on `creatives_vault` so 1-click rollback restores exact pre-apply state;
    # `is_censored_early_ban = 1` is written only when Admin clicks Apply (`apply_knowledge_sync_batch`).
    con.execute(
        """
        INSERT INTO knowledge_sync_staging (
            batch_id, created_at, status, settled_creatives_cnt, censored_early_ban_cnt,
            proposed_diff_json, previous_snapshot_json
        ) VALUES (?, ?, 'PENDING_APPROVAL', ?, ?, ?, ?)
        """,
        (
            batch_id,
            now_iso,
            int(eval_res["settled_bound_cnt"]),
            int(eval_res["censored_early_ban_cnt"]),
            json.dumps(proposed_payload, ensure_ascii=False),
            json.dumps(prev_snap, ensure_ascii=False),
        ),
    )
    con.commit()
    return {
        "ok": True,
        "batch_id": batch_id,
        "status": "PENDING_APPROVAL",
        "settled_creatives_cnt": eval_res["settled_bound_cnt"],
        "seeded_legacy_winners_cnt": eval_res["seeded_legacy_winners_cnt"],
        "censored_early_ban_cnt": eval_res["censored_early_ban_cnt"],
        "held_intraday_cnt": eval_res["held_intraday_cnt"],
        "excluded_legacy_zero_cnt": eval_res["excluded_legacy_zero_cnt"],
        "slot_diffs_cn": slot_diffs_cn,
        "llm_distilled": llm_distilled,
        "distilled_cases_preview": eval_res["cases"][:20],
    }


def apply_knowledge_sync_batch(con: sqlite3.Connection, batch_id: str, approved_by: str = "admin") -> dict[str, Any]:
    """Atomically apply a staged `knowledge_sync_staging` batch into Layer 2 & Layer 3 tables."""
    row = con.execute("SELECT * FROM knowledge_sync_staging WHERE batch_id = ?", (batch_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到知识库同步批次: {batch_id}")
    if str(row["status"]) == "APPLIED":
        return {"ok": True, "batch_id": batch_id, "status": "APPLIED", "idempotent": True}

    # Refresh exact pre-apply snapshot right before applying so 1-click rollback is 100% lossless
    exact_prev = _snapshot_current_knowledge_tables(con)
    proposed = json.loads(row["proposed_diff_json"] or "{}")
    now_iso = utc_now_iso()

    if not con.in_transaction:
        con.execute("BEGIN")
    try:
        con.execute(
            "UPDATE knowledge_sync_staging SET previous_snapshot_json = ? WHERE batch_id = ?",
            (json.dumps(exact_prev, ensure_ascii=False), batch_id),
        )
        _write_posteriors_and_cases_tx(
            con,
            proposed.get("posteriors") or [],
            proposed.get("cases") or [],
            proposed.get("censored_early_ban_ids") or [],
        )
        con.execute(
            "UPDATE knowledge_sync_staging SET status = 'APPLIED', approved_by = ?, applied_at = ? WHERE batch_id = ?",
            (approved_by, now_iso, batch_id),
        )
        con.commit()
    except Exception:
        con.rollback()
        raise

    return {
        "ok": True,
        "batch_id": batch_id,
        "status": "APPLIED",
        "applied_at": now_iso,
        "posteriors_written": len(proposed.get("posteriors") or []),
        "cases_written": len(proposed.get("cases") or []),
    }


def rollback_knowledge_sync_batch(con: sqlite3.Connection, batch_id: str) -> dict[str, Any]:
    """Atomically restore the exact pre-apply snapshot of `creative_slot_posteriors`, `contrastive_case_vault`, and `scoring_rubric_weights`."""
    row = con.execute("SELECT * FROM knowledge_sync_staging WHERE batch_id = ?", (batch_id,)).fetchone()
    if not row:
        raise ValueError(f"未找到知识库同步批次: {batch_id}")
    if str(row["status"] or "").upper() != "APPLIED":
        raise ValueError(f"批次 {batch_id} 当前状态为 {row['status']}，仅已审批写入（APPLIED）的批次允许回滚")
    prev = json.loads(row["previous_snapshot_json"] or "{}")
    now_iso = utc_now_iso()

    if not con.in_transaction:
        con.execute("BEGIN")
    try:
        con.execute("DELETE FROM contrastive_case_vault")
        _write_posteriors_and_cases_tx(
            con,
            prev.get("creative_slot_posteriors") or [],
            prev.get("contrastive_case_vault") or [],
            prev.get("censored_ids") or [],
        )
        for rw in prev.get("scoring_rubric_weights") or []:
            con.execute(
                """
                UPDATE scoring_rubric_weights
                SET active_weight = ?, proposed_weight = ?, rubric_version = ?
                WHERE feature_key = ?
                """,
                (rw["active_weight"], rw.get("proposed_weight"), rw.get("rubric_version", 1), rw["feature_key"]),
            )
        con.execute(
            "UPDATE knowledge_sync_staging SET status = 'ROLLED_BACK', applied_at = ? WHERE batch_id = ?",
            (now_iso, batch_id),
        )
        con.commit()
    except Exception:
        con.rollback()
        raise

    return {
        "ok": True,
        "batch_id": batch_id,
        "status": "ROLLED_BACK",
        "rolled_back_at": now_iso,
        "restored_posteriors_cnt": len(prev.get("creative_slot_posteriors") or []),
        "restored_cases_cnt": len(prev.get("contrastive_case_vault") or []),
    }


# ---- WhatsApp Voice-of-Customer (`VoC`) Goldmine Pipeline ----

def _infer_objection_category(text: str) -> str:
    low = str(text or "").lower()
    if any(k in low for k in ("surcharge", "shipping fee", "extra fee", "freight", "附加费", "海岛运费", "邮费贵", "运费多少")):
        return "SHIPPING_FEE"
    if any(k in low for k in ("customs", "seize", "how many days", "delivery", "island", "puerto rico", "清关", "时效", "几天到", "波多黎各")):
        return "SHIPPING_CUSTOMS"
    if any(k in low for k in ("coa", "hplc", "purity", "lab test", "fake", "纯度", "检测", "谱图", "真假")):
        return "PURITY_COA"
    if any(k in low for k in ("decline", "card", "apple pay", "payment", "failed", "拒付", "刷不过", "付不了")):
        return "PAYMENT_DECLINE_TRUST"
    if any(k in low for k in ("discount", "bulk", "wholesale", "price", "3 boxes", "折扣", "满减", "批发价", "便宜")):
        return "PRICE_BUNDLE"
    return "SPEC_PACKAGING"


def submit_voc_quick_tag(
    con: sqlite3.Connection,
    *,
    site_id: str | None,
    country_code: str,
    user_id: str,
    objection_category: str,
    customer_raw_quote: str,
    winning_rebuttal_text: str = "",
    rescued_paid_orders_cnt: int = 0,
    source_type: str = "QUICK_TAG",
    status: str = "APPROVED_ACTIVE",
) -> dict[str, Any]:
    cc = (country_code or "US").strip().upper()
    cat = (objection_category or "").strip().upper()
    if cat not in OBJECTION_CATEGORY_META:
        cat = _infer_objection_category(customer_raw_quote)
    meta = OBJECTION_CATEGORY_META[cat]

    clean_quote = scrub_voc_pii(customer_raw_quote)
    clean_rebuttal = scrub_voc_pii(winning_rebuttal_text)
    if not clean_quote:
        raise ValueError("请填写客户原话或常见顾虑内容")

    local_copy = meta["pr_copy"] if cc == "PR" else meta["us_copy"]
    hook_cn = meta["default_hook_cn"] + ("（针对波多黎各价格与物流时效定向强化）" if cc == "PR" else "")
    now_iso = utc_now_iso()

    cur = con.execute(
        """
        INSERT INTO whatsapp_voc_insights (
            site_id, country_code, submitted_by_user_id, source_type, objection_category,
            customer_raw_quote, winning_rebuttal_text, distilled_ad_hook_cn, suggested_ad_copy_local,
            mapped_hook_tag, mapped_selling_point_tag, hit_count, rescued_paid_orders_cnt, status,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
        """,
        (
            site_id,
            cc,
            user_id,
            source_type,
            cat,
            clean_quote,
            clean_rebuttal,
            hook_cn,
            local_copy,
            meta["hook_tag"],
            meta["selling_point_tag"],
            max(0, int(rescued_paid_orders_cnt or 0)),
            status,
            now_iso,
            now_iso,
        ),
    )
    voc_id = int(cur.lastrowid)
    con.commit()
    refresh_live_boosts_on_posteriors(con)
    row = con.execute("SELECT * FROM whatsapp_voc_insights WHERE voc_id = ?", (voc_id,)).fetchone()
    return dict(row)


def increment_voc_hit(con: sqlite3.Connection, voc_id: int, *, add_rescued_order: int = 0) -> dict[str, Any]:
    row = con.execute("SELECT * FROM whatsapp_voc_insights WHERE voc_id = ?", (int(voc_id),)).fetchone()
    if not row:
        raise ValueError(f"未找到客服原声记录 #{voc_id}")
    now_iso = utc_now_iso()
    con.execute(
        """
        UPDATE whatsapp_voc_insights
        SET hit_count = hit_count + 1,
            rescued_paid_orders_cnt = rescued_paid_orders_cnt + ?,
            updated_at = ?
        WHERE voc_id = ?
        """,
        (max(0, int(add_rescued_order or 0)), now_iso, int(voc_id)),
    )
    con.commit()
    refresh_live_boosts_on_posteriors(con)
    return dict(con.execute("SELECT * FROM whatsapp_voc_insights WHERE voc_id = ?", (int(voc_id),)).fetchone())


def extract_voc_from_chat_batch(
    settings: Any,
    con: sqlite3.Connection,
    *,
    raw_transcript: str,
    country_code: str = "US",
    site_id: str | None = None,
    user_id: str,
    auto_approve: bool = True,
) -> dict[str, Any]:
    """Scrub PII via regex FIRST, then extract structured VoC insights (via LLM when active, or deterministic grouping)."""
    cc = (country_code or "US").strip().upper()
    scrubbed = scrub_voc_pii(raw_transcript)
    if not scrubbed:
        raise ValueError("粘贴的聊天记录为空")

    router = LLMRouter(settings) if settings is not None else None
    extracted_items: list[dict[str, Any]] = []

    if router and router.public_status()["active"]:
        prompt = (
            f"请从以下已脱敏的跨境多肽 WhatsApp 客服聊天记录（市场：{cc}）中提炼客户高频下单顾虑与成交回复话术。\n"
            "可选顾虑分类枚举：SHIPPING_CUSTOMS / SHIPPING_FEE / PURITY_COA / PAYMENT_DECLINE_TRUST / PRICE_BUNDLE / SPEC_PACKAGING。\n"
            f"聊天记录：\n{scrubbed[:4000]}\n\n"
            "严格输出 JSON：{\"items\": [{\"objection_category\": \"...\", \"customer_raw_quote\": \"...\", "
            "\"winning_rebuttal_text\": \"...\", \"hit_count\": 2}]}"
        )
        ai_res = router.generate_json(prompt, reasoning_effort="low")
        if ai_res and isinstance(ai_res.get("items"), list):
            extracted_items = [x for x in ai_res["items"] if isinstance(x, dict) and x.get("customer_raw_quote")]

    if not extracted_items:
        # Clean deterministic transcript grouping by objection category so offline / no-LLM environments work 100%
        buckets: dict[str, dict[str, Any]] = {}
        lines = [ln.strip() for ln in re.split(r"[\r\n]+", scrubbed) if ln.strip()]
        last_cat: str | None = None
        for ln in lines:
            is_agent = bool(re.match(r"^(?:cs|agent|support|sales|客服|回复|小雅|us)\s*[:：]", ln, re.I))
            clean_ln = re.sub(r"^[A-Za-z0-9_\u4e00-\u9fff\s]{1,14}[:：]\s*", "", ln).strip()
            if not clean_ln:
                continue
            if is_agent and last_cat and last_cat in buckets:
                if not buckets[last_cat]["winning_rebuttal_text"]:
                    buckets[last_cat]["winning_rebuttal_text"] = clean_ln[:220]
            else:
                cat = _infer_objection_category(clean_ln)
                last_cat = cat
                b = buckets.setdefault(
                    cat,
                    {"objection_category": cat, "customer_raw_quote": clean_ln[:220], "winning_rebuttal_text": "", "hit_count": 0},
                )
                b["hit_count"] += 1
        extracted_items = list(buckets.values()) or [
            {"objection_category": _infer_objection_category(scrubbed), "customer_raw_quote": scrubbed[:220], "winning_rebuttal_text": "", "hit_count": 1}
        ]

    created_rows: list[dict[str, Any]] = []
    st = "APPROVED_ACTIVE" if auto_approve else "PENDING_REVIEW"
    now_iso = utc_now_iso()
    for it in extracted_items[:6]:
        cat = str(it.get("objection_category") or "").upper()
        if cat not in OBJECTION_CATEGORY_META:
            cat = _infer_objection_category(str(it.get("customer_raw_quote") or ""))
        meta = OBJECTION_CATEGORY_META[cat]
        q_clean = scrub_voc_pii(it.get("customer_raw_quote"))
        r_clean = scrub_voc_pii(it.get("winning_rebuttal_text"))
        hits = max(1, int(it.get("hit_count") or 1))
        local_copy = meta["pr_copy"] if cc == "PR" else meta["us_copy"]
        hook_cn = meta["default_hook_cn"] + ("（波多黎各价格与物流时效重点回应）" if cc == "PR" else "")
        cur = con.execute(
            """
            INSERT INTO whatsapp_voc_insights (
                site_id, country_code, submitted_by_user_id, source_type, objection_category,
                customer_raw_quote, winning_rebuttal_text, distilled_ad_hook_cn, suggested_ad_copy_local,
                mapped_hook_tag, mapped_selling_point_tag, hit_count, rescued_paid_orders_cnt, status,
                created_at, updated_at
            ) VALUES (?, ?, ?, 'CHAT_BATCH_EXTRACT', ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                site_id,
                cc,
                user_id,
                cat,
                q_clean,
                r_clean,
                hook_cn,
                local_copy,
                meta["hook_tag"],
                meta["selling_point_tag"],
                hits,
                st,
                now_iso,
                now_iso,
            ),
        )
        created_rows.append(dict(con.execute("SELECT * FROM whatsapp_voc_insights WHERE voc_id = ?", (cur.lastrowid,)).fetchone()))
    con.commit()
    refresh_live_boosts_on_posteriors(con)
    return {
        "ok": True,
        "scrubbed_preview": scrubbed[:600],
        "inserted_count": len(created_rows),
        "items": created_rows,
    }
