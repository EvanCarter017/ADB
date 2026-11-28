"""Day 1 Factory Seeds & Realistic V3.1 Operational Demo Dataset (`app/db/seed.py`).
100% plain-language labels (zero stock-trading jargon, zero 60s whale rescue templates).
Includes `seed_v31_demo_enhancements` so existing V3.0 databases also receive V3.1 memories,
domain tuning rules, competitor ad-library samples, periodic reports, and growth evaluations.
"""
from __future__ import annotations

import json
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw

from ..ai.buyer_coach import evaluate_buyer_growth_contextual
from ..ai.memory_vault import create_domain_rule_proposal, upsert_personal_memory
from ..ai.periodic_reporter import generate_periodic_report
from ..auth import hash_password
from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.evidence_builder import make_evidence_trace
from ..ingestors.store_sync import ingest_unified_order, ingest_visitor_profile
from ..settings import AppSettings
from ..utils.image_hash import compute_bytes_md5_and_phash
from ..utils.tz_clock import pt_now, to_settlement_date_pt


def _make_demo_png(path: Path, variant: int, title_code: str) -> tuple[str, str]:
    size = 512
    rng = random.Random(variant * 9173 + 31)
    palettes = [
        ((14, 34, 58), (228, 240, 252)),
        ((246, 248, 244), (20, 78, 62)),
        ((38, 28, 56), (242, 212, 148)),
        ((24, 54, 48), (218, 244, 232)),
        ((58, 22, 28), (252, 224, 220)),
    ]
    bg, fg = palettes[variant % len(palettes)]
    im = Image.new("RGB", (size, size), bg)
    draw = ImageDraw.Draw(im)
    cell = size // 4
    for gy in range(4):
        for gx in range(4):
            if rng.random() < 0.52:
                c = tuple(max(0, min(255, ch + rng.randint(-45, 45))) for ch in fg)
                draw.rectangle([gx * cell + 8, gy * cell + 8, (gx + 1) * cell - 8, (gy + 1) * cell - 8], fill=c)
    draw.rectangle([140, 150, 372, 350], fill=(248, 250, 252), outline=(40, 68, 98), width=5)
    draw.rectangle([156, 210, 356, 280], fill=(26, 106, 77))
    draw.text((172, 238), title_code, fill=(255, 255, 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, format="PNG")
    md5_hex, phash_hex = compute_bytes_md5_and_phash(path.read_bytes())
    return md5_hex, phash_hex or "0000000000000000"


def seed_factory_defaults(con: sqlite3.Connection) -> None:
    """Seed core tables with Day 1 V3.1 factory rules if empty."""
    has_sites = con.execute("SELECT 1 FROM sites LIMIT 1").fetchone()
    if has_sites:
        return

    now = utc_now_iso()
    default_promos = json.dumps(
        {
            "campaign_name": "Black Friday Tiered Relief",
            "tiers": ["$300-$25", "$500-$55", "$1000-$120"],
            "coupons": ["WELCOME5"],
            "max_equiv_discount_pct": 15.0,
            "allow_free_samples": False,
        },
        ensure_ascii=False,
    )

    # 1. Active Sites
    sites_seed = [
        ("s0001", "站1 · 地瓜主站", "AetherBio", "aetherbiolab.com", 1, "local://mock-store/s0001", "hmac_s0001_sec", "s0001_slot_01", 260.0, 40.0),
        ("s0006", "站6 · 李军独立站", "NovaPept", "novapept-supply.com", 1, "local://mock-store/s0006", "hmac_s0006_sec", "s0006_slot_01", 250.0, 35.0),
        ("s0007", "站7 · 阳独立站", "ApexVial", "apexvial-direct.com", 1, "local://mock-store/s0007", "hmac_s0007_sec", "s0007_slot_01", 250.0, 35.0),
        ("s0008", "站8 · 光辉主力站", "PureLyo", "purelyo-research.com", 1, "local://mock-store/s0008", "hmac_s0008_sec", "s0008_slot_01", 300.0, 50.0),
        ("s0009", "站9 · 老毛测试站", "SynLabDirect", "synlab-direct.com", 1, "local://mock-store/s0009", "hmac_s0009_sec", "s0009_slot_01", 220.0, 30.0),
        ("s0010", "站10 · 芒果标杆站", "Dalhoben", "dalhoben.com", 1, "local://mock-store/s0010", "hmac_s0010_sec", "s0010_slot_01", 280.0, 45.0),
    ]
    for sid, sname, brand, dom, cloak, api_url, sec, slot, cap, pr_cap in sites_seed:
        con.execute(
            """
            INSERT INTO sites (
                site_id, site_display_name, current_brand_name, active_clean_domain, has_cloak_enabled,
                allowed_devices_json, allowed_publishers_json, default_age_range,
                store_api_base_url, store_api_hmac_secret, capi_primary_slot,
                daily_budget_cap_usd, secondary_geo_cap_usd, active_promos_json, is_active, updated_at
            ) VALUES (?, ?, ?, ?, ?, '["mobile"]', '["facebook","instagram"]', '30-65+', ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (sid, sname, brand, dom, cloak, api_url, sec, slot, cap, pr_cap, default_promos, now),
        )

    # 2. Users & Buyers (Plain-language role display names)
    default_shift = json.dumps(
        {"pt_cutoff": "00:00 PT", "golden_action": "00:15-01:00 PT", "new_test_schedule": "04:00 PT", "intraday_check": "09:30-10:30 PT"},
        ensure_ascii=False,
    )
    users_seed = [
        ("u_admin", "admin", "ADM", "投放主管 (管理员)", "ADMIN", hash_password("peptides888"), 99, 1, ["全局统筹"]),
        ("u_dg", "DG", "DG", "地瓜", "BUYER", hash_password("buyer123"), 2, 0, ["稳健基本功", "主站看护"]),
        ("u_lj", "LJ", "LJ", "李军", "BUYER", hash_password("buyer123"), 2, 0, ["执行规范", "测图稳定"]),
        ("u_yang", "YANG", "YANG", "阳", "BUYER", hash_password("buyer123"), 2, 0, ["成长型投手"]),
        ("u_gh", "GH", "GH", "光辉", "BUYER", hash_password("buyer123"), 2, 0, ["实拍直购强项", "注意防标题噱头"]),
        ("u_lm", "LM", "LM", "老毛", "BUYER", hash_password("buyer123"), 2, 0, ["需坚持绑定追踪码", "强化新图产出"]),
        ("u_mg", "MG", "MG", "芒果", "BUYER", hash_password("buyer123"), 2, 0, ["链接卡片直购标杆", "波多黎各高转化"]),
    ]
    for uid, uname, bcode, dname, role, pw, quota, ob_done, ptags in users_seed:
        con.execute(
            """
            INSERT INTO users_and_buyers (
                user_id, username, buyer_code, display_name, role, password_hash,
                weekly_explore_quota, weekly_explore_used, shift_schedule_json, persona_tags_json,
                onboarding_done, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, 1, ?)
            """,
            (uid, uname, bcode, dname, role, pw, quota, default_shift, json.dumps(ptags, ensure_ascii=False), ob_done, "2026-11-01T00:00:00Z"),
        )

    # 3. Site-Buyer Time-Sliced Assignments
    assignments = [
        ("s0001", "u_dg", "PRIMARY_BUYER", "01-在投-站1-地瓜"),
        ("s0006", "u_lj", "PRIMARY_BUYER", "06-在投-站6-李军"),
        ("s0007", "u_yang", "PRIMARY_BUYER", "07-在投-站7-阳"),
        ("s0008", "u_gh", "PRIMARY_BUYER", "08-在投-站8-光辉"),
        ("s0009", "u_lm", "PRIMARY_BUYER", "09-在投-站9-老毛"),
        ("s0010", "u_mg", "PRIMARY_BUYER", "10-在投-站10-芒果"),
    ]
    for sid, uid, arole, folder in assignments:
        con.execute(
            """
            INSERT INTO site_buyer_assignments (
                site_id, user_id, assignment_role, roxy_folder_code, effective_from_gmt, effective_to_gmt, assigned_by
            ) VALUES (?, ?, ?, ?, '2026-11-01T00:00:00Z', NULL, 'u_admin')
            """,
            (sid, uid, arole, folder),
        )

    # 4. Country Market Rules
    countries = [
        ("US", "美国本土（主力市场）", "TIER_1_PRIMARY", "英文", 57.06, 117.05, 0.65, 25.0, 2, 22.0, 1.5, 4.5, 55.0, 45.0, 250.0, 1),
        ("PR", "波多黎各（低成本引流市场）", "LOW_CPM_FEEDER", "西班牙语", 63.06, 56.87, 0.65, 20.0, 1, 18.0, 1.5, 3.2, 55.0, 35.0, 180.0, 1),
        ("CA", "加拿大（扩展预备）", "TIER_1_PRIMARY", "英文", 62.0, 110.00, 0.65, 25.0, 2, 22.0, 1.5, 4.2, 55.0, 45.0, 250.0, 0),
        ("AU", "澳大利亚（扩展预备）", "TIER_1_PRIMARY", "英文", 68.0, 115.00, 0.65, 25.0, 2, 22.0, 1.5, 4.2, 55.0, 45.0, 260.0, 0),
        ("GB", "英国（扩展预备）", "TIER_1_PRIMARY", "英文", 58.0, 102.00, 0.65, 25.0, 2, 20.0, 1.5, 4.0, 55.0, 42.0, 240.0, 0),
        ("AE", "阿联酋（高客单预备）", "TIER_1_PRIMARY", "阿拉伯语", 70.0, 128.00, 0.65, 30.0, 2, 25.0, 1.3, 5.0, 55.0, 50.0, 300.0, 0),
    ]
    for c in countries:
        con.execute(
            """
            INSERT INTO country_market_rules (
                country_code, country_name_cn, market_tier, default_lang_tag, shipping_cost_usd,
                fallback_breakeven_cpa, vso_target_ratio, single_test_abo_usd, daily_new_creatives_cnt,
                stage1_spend_usd, stage1_min_ctr_pct, stage1_max_cpc_usd, stage1_min_lpv_rate_pct,
                stage2_spend_usd, whale_cart_threshold_usd, is_active, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (*c, now),
        )

    # 5. Multi-Tier SKU Catalog with External Heat & Pinned flags
    skus = [
        ("RT60", "GLP-3 Reta 60mg Kit", "瑞他鲁肽 60mg×10支", "60mg*10vials", 258.0, 680.0, 610.0, 560.0, 540.0, "HOT_EXPLOSIVE", 1, "", 1),
        ("RT40", "GLP-3 Reta 40mg Kit", "瑞他鲁肽 40mg×10支", "40mg*10vials", 198.0, 510.0, 460.0, 420.0, 405.0, "HOT_EXPLOSIVE", 1, "", 1),
        ("RT30", "GLP-3 Reta 30mg Kit", "瑞他鲁肽 30mg×10支", "30mg*10vials", 158.0, 410.0, 370.0, 335.0, 320.0, "RISING", 0, "", 1),
        ("RT20", "GLP-3 Reta 20mg Kit", "瑞他鲁肽 20mg×10支", "20mg*10vials", 122.0, 320.0, 285.0, 255.0, None, "NORMAL", 0, "", 1),
        ("TR40", "GLP-2 Tirz 40mg Kit", "替尔泊肽 40mg×10支", "40mg*10vials", 95.0, 310.0, 275.0, 248.0, None, "RISING", 0, "", 1),
        ("TR50", "GLP-2 Tirz 50mg Kit", "替尔泊肽 50mg×10支", "50mg*10vials", 102.0, 420.0, 380.0, 346.0, None, "NORMAL", 0, "LOW_MARGIN", 0),
        ("TR30", "GLP-2 Tirz 30mg Kit", "替尔泊肽 30mg×10支", "30mg*10vials", 82.0, 250.0, 220.0, 198.0, 188.0, "HOT_EXPLOSIVE", 0, "", 1),
        ("TR20", "GLP-2 Tirz 20mg Kit", "替尔泊肽 20mg×10支", "20mg*10vials", 68.0, 200.0, 175.0, 158.0, None, "NORMAL", 0, "", 1),
        ("SM5", "GLP-1 Sema 5mg Kit", "司美格鲁肽 5mg×10支", "5mg*10vials", 42.0, 120.0, 102.0, 92.0, None, "NORMAL", 0, "", 1),
        ("SM10", "GLP-1 Sema 10mg Kit", "司美格鲁肽 10mg×10支", "10mg*10vials", 42.0, 155.0, 138.0, 124.0, None, "COLD", 0, "STEP_ANOMALY", 0),
        ("BB20", "Repair Blend BPC+TB 20mg Kit", "双效修复组合 20mg×10支", "20mg*10vials", 136.0, 350.0, 315.0, 285.0, 270.0, "RISING", 0, "", 1),
        ("BB10", "Repair Blend BPC+TB 10mg Kit", "双效修复组合 10mg×10支", "10mg*10vials", 88.0, 225.0, 200.0, 180.0, None, "NORMAL", 0, "", 1),
        ("CGL10", "Cagri 10mg Kit", "卡格列肽 10mg×10支", "10mg*10vials", 145.0, 370.0, 330.0, 300.0, None, "RISING", 0, "", 1),
        ("MOTS10", "MOTS-c 10mg Kit", "线粒体肽 10mg×10支", "10mg*10vials", 78.0, 210.0, 188.0, 170.0, None, "NORMAL", 0, "", 1),
        ("GHK50", "GHK-Cu 50mg Kit", "蓝铜胜肽 50mg×10支", "50mg*10vials", 58.0, 145.0, 128.0, 115.0, None, "RISING", 0, "", 1),
        ("CND10", "NAD+ 1000mg Kit", "辅酶 NAD+ 1000mg×10支", "1000mg*10vials", 64.0, 340.0, 315.0, 298.0, None, "COLD", 0, "LOW_MARGIN", 0),
        ("CND5", "NAD+ 500mg Kit", "辅酶 NAD+ 500mg×10支", "500mg*10vials", 48.0, 235.0, 215.0, 202.0, None, "COLD", 0, "LOW_MARGIN", 0),
        ("CD10", "DSIP 10mg Kit", "促眠肽 10mg×10支", "10mg*10vials", 52.0, 245.0, 225.0, 212.0, None, "COLD", 0, "LOW_MARGIN", 0),
        ("VP10", "VIP 10mg Kit", "血管活性肠肽 10mg×10支", "10mg*10vials", 74.0, 325.0, 300.0, 282.0, None, "COLD", 0, "LOW_MARGIN", 0),
        ("LC120", "Lipo-C 120ml Set", "代谢复合液 120ml", "120ml*1set", 86.0, 210.0, 190.0, 175.0, None, "NORMAL", 0, "SPEC_INVERTED", 0),
        ("LC216", "Lipo-C 216ml Set", "代谢复合液 216ml", "216ml*1set", 52.0, 260.0, 240.0, 222.0, None, "COLD", 0, "SPEC_INVERTED", 0),
    ]
    for code, en, cn, spec, ret, c1, c50, c100, ccust, heat, pin, wtag, prom in skus:
        tiers = {"cost_1box_cny": c1, "cost_50box_cny": c50, "cost_100box_cny": c100}
        if ccust is not None:
            tiers["cost_custom_cny"] = ccust
        con.execute(
            """
            INSERT INTO sku_catalog_margins (
                sku_code, product_name_en, product_name_cn, spec_label, retail_price_usd,
                cost_1box_cny, cost_50box_cny, cost_100box_cny, cost_custom_cny, cost_tiers_json,
                preferred_cost_key, external_market_heat, is_manual_pinned, pricing_warning_tag, is_promoted_focus, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?)
            """,
            (code, en, cn, spec, ret, c1, c50, c100, ccust, json.dumps(tiers, ensure_ascii=False), heat, pin, wtag, prom, now),
        )

    # 6. Payment Channels (clean fee & reserve config only; installment/BNPL channels disabled per No-Installment Iron Law)
    channels_seed = [
        ("REPAY_CARD", "repay.global · 信用卡/借记卡", 0.12, 0.10, 180, 0, 1),
        ("REPAY_APPLEPAY", "repay.global · Apple Pay", 0.12, 0.10, 180, 0, 1),
        ("REPAY_AFTERPAY", "repay.global · Afterpay（已停用/无分期）", 0.12, 0.10, 180, 0, 0),
        ("REPAY_KLARNA", "repay.global · Klarna（已停用/无分期）", 0.12, 0.10, 180, 0, 0),
        ("REPAY_CASHAPP", "repay.global · Cash App", 0.12, 0.10, 180, 0, 1),
        ("ZELLE", "Zelle 美区直转", 0.03, 0.00, 0, 1, 1),
        ("PAYPAL", "PayPal 收款通道", 0.06, 0.05, 90, 1, 1),
    ]
    for code, dname, fee, res_r, res_d, prov, act in channels_seed:
        con.execute(
            """
            INSERT INTO payment_channels (
                channel_code, display_name, fee_rate, reserve_rate, reserve_days,
                is_rate_provisional, rescue_templates_json, is_active, effective_from
            ) VALUES (?, ?, ?, ?, ?, ?, '{}', ?, '2026-11-01')
            """,
            (code, dname, fee, res_r, res_d, prov, act),
        )

    # 8. Dynamic Compliance & Deprecated Brand Lexicon (focused strictly on genuine Meta ban triggers & business iron laws)
    lexicon_seed = [
        ("BANNED_MEDICAL_TERM", None, r"\b(slimming|weight[\s\-_]*loss|lose\s+weight|fat\s+burn|burn\s+fat|obesity\s+cure)\b", "HARD_BLOCK", "直白减肥/治病药理词，极易触发封号"),
        ("BANNED_MEDICAL_TERM", None, r"(s[e3]m[a4]?glut[i1]d|t[i1]rz[e3]p[a4]?t[i1]d|r[e3]t[a4]?trut[i1]d|[o0]z[e3]mp[i1]c|w[e3]g[o0]vy|m[o0]unj[a4]r[o0]|z[e3]pb[o0]und)", "HARD_BLOCK", "受控GLP处方药全称或数字谐音变体，请改用 RT30/TR20 等规范缩写"),
        ("BANNED_MEDICAL_TERM", None, r"\b(subcutan[e3][o0]us|[i1]nj[e3]ct(?:[i1][o0]ns?)?|syr[i1]ng[e3]s?|n[e3][e3]dl[e3]s?)\b", "HARD_BLOCK", "人体皮下注射/针管器械红线词"),
        ("BANNED_VISUAL_RULE", None, r"(waist[\s_\-]*tape|软尺量腰|软尺勒腰|胖瘦剪影|before[\s/_&-]*after|身材对比|shirtless\s+muscle|赤裸肌肉|胰岛素笔)", "HARD_BLOCK", "高危封号视觉特征（软尺量腰/身材对比/赤裸肌肉/针头）"),
        ("BANNED_FAKE_PAYMENT_CLAIM", None, r"(\b(?:klarna|afterpay|affirm|sezzle|zip\s*pay|bnpl|buy\s+now\s+pay\s+later|pay\s+in\s+4|4[\s\-]*pay|4\s+pagos|installments?|split\s+pay(?:ments?)?)\b|分期付款|支持分期|分期结账|先买后付)", "HARD_BLOCK", "铁律禁词：我方独立站无分期付款选项，严禁出现 Klarna / Afterpay / Affirm / Pay in 4 / 分期等虚假支付承诺，请改为官网安全直付（信用卡/借记卡、Apple Pay）"),
        ("DEPRECATED_BRAND_WORD", None, r"\bvialcove(?:plus)?\b", "HARD_BLOCK", "已停用旧品牌词 VialCove 残留拦截，请替换为本站当前品牌"),
        ("BAD_PAGE_REGEX", None, r"(truftgrompe|poradond|[\u0e00-\u0e7f]{2,})", "HARD_BLOCK", "发帖主页名称异常乱码，严重拉低客户信任度"),
        ("BANNED_INQUIRY_PHRASE", None, r"\b(dm\s+for\s+price|inbox\s+for\s+price|message\s+us\s+for\s+price)\b", "SOFT_PENALTY", "纯私信问价无官网价格引导词，易招只聊不付白嫖客"),
    ]
    for etype, scope_sid, pat, sev, rnote in lexicon_seed:
        con.execute(
            """
            INSERT INTO compliance_and_brand_lexicon (
                entry_type, scope_site_id, pattern_text, severity, reason_note, is_active, updated_at
            ) VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (etype, scope_sid, pat, sev, rnote, now),
        )

    # 9. System Hyperparameters & Dicts (V3.1 Plain-Language)
    hyperparams = [
        ("canonical_settlement_timezone", "UTC-8", "全系统唯一官方自然日结算时区（恒定美西标准时 UTC-8，全年固定北京 16:00 切日）"),
        ("recommended_ad_schedule_start_pt", "04:00", "新测广告计划默认推荐排期起跑时刻（美西 PT，对应美东清晨 07:00）"),
        ("active_cogs_basis_key", "cost_100box_cny", "当前全局核算与 AI 分析使用的默认商品拿货成本基键"),
        ("sku_import_snapshots_json", [], "货盘报价表导入历史快照队列（自动保留最近 5 版支持一键回滚）"),
        ("fx_usd_cny", 6.66, "当前全局结汇汇率基准 (1 USD = X CNY，新单入库静态冻结)"),
        ("top_k_stock_pool_size", 10, "全队爆款素材榜展示名额上限 (Top K)"),
        ("cbo_max_scale_step_pct", 0.25, "主力放量计划盈利期单次加预算最大步幅上限 (默认 25%)"),
        ("min_visitor_sample_n", 30, "14维访客画像触发自动诊断策略的最小会话样本门槛 (N >= 30)"),
        ("datacenter_ip_alert_pct", 0.25, "异常机房 IP 单页跳出占比告警红线"),
        ("fingerprint_stitch_window_days", 7, "跨会话无追踪参数订单 14维指纹归因找回窗口 (天)"),
        ("t3_settle_hours", 72, "测试素材满额后进入满 72 小时归因稳定复盘池的静置小时数"),
        ("phase_b_min_settled", 50, "效果优化建议从冷启动切换至数据校准期的满 72 小时稳定素材门槛"),
        ("phase_c_min_settled", 120, "效果优化建议切换至严控期的满 72 小时稳定素材门槛"),
        ("min_backtest_spearman", 0.40, "严控期启用所需的最低历史回测相关性系数"),
        ("feature_min_n_calibrate", 20, "单特征实测胜率接管初始权重所需的最小样本数"),
        ("weekly_explore_ratio", 0.20, "每位投手每周新创意试错名额比例 (默认 20%)"),
        ("blacklist_min_runs", 2, "归入已证伪停用废图库所需的最少独立测试次数"),
        ("blacklist_min_spend_usd", 85.0, "归入已证伪停用废图库的累计空烧金额门槛 ($)"),
        ("phash_cross_site_max_sim", 0.80, "跨站点同图防关联最大允许画面相似度"),
        ("phash_blacklist_min_sim", 0.85, "与已证伪停用废图库比对拦截相似度阈值"),
        ("sku_low_margin_warn_pct", 0.32, "货盘巡检扣除通道费后的低净毛利率标黄警戒线"),
        ("ad_naming_template", "{buyer_code}_{country}_{bucket}_{cr_code}_{post_format}_{mmdd}", "生成投放链接后一键复制的标准广告命名模板"),
        (
            "test_account_patterns_json",
            {
                "emails": [
                    "1@qq.com",
                    "sun463592510@gmail.com",
                    "a3363698991@gmail.com",
                    "sun1111111111@qq.com",
                ],
                "phones": ["18761388693"],
                "email_prefixes": ["test-order@", "mode-test-", "qa-test@"],
                "name_keywords": ["test", "测试单", "内部测试"],
            },
            "内部测试单强制剥离规则库（命中自动标记为测试单，永不计入转化与发起结账人数）",
        ),
        (
            "device_screen_tiers_json",
            {
                "min_ios_flagship_version": 17.0,
                "flagship_resolutions": ["440x956", "430x932", "402x874", "428x926", "412x915", "384x854"],
                "mainstream_resolutions": ["390x844", "393x852", "393x873", "360x800"],
                "budget_resolutions": ["375x667", "320x568", "360x640", "360x720"],
            },
            "屏幕逻辑视口分辨率 + 系统版本反推真实机型档次映射字典",
        ),
    ]
    for key, val, desc in hyperparams:
        con.execute(
            "INSERT OR IGNORE INTO system_hyperparams_and_dicts (config_key, config_value_json, description_cn, updated_at) VALUES (?, ?, ?, ?)",
            (key, json.dumps(val, ensure_ascii=False), desc, now),
        )

    # 12. Effect Optimization Weights
    rubrics = [
        ("FORMAT_LINK_CARD", "FORMAT", "SOFT_DYNAMIC", "采用原生网站链接大卡片 (LINK_CARD) 并填满三槽位", 25.0),
        ("COPY_DIRECT_BUY_VS_INQUIRY", "COPY", "SOFT_DYNAMIC", "文案含清晰官网直购信号且无批发询盘词", 25.0),
        ("VISUAL_PROVEN_MOTIF", "VISUAL", "SOFT_DYNAMIC", "命中 10支彩盖吸塑盒/多规格排阵/冷链现货实拍 + >=99% COA 质检", 35.0),
        ("COPY_CLEAN_CLARITY", "COPY", "SOFT_DYNAMIC", "文案清晰流畅、无贴牌劝退词", 15.0),
        ("STORE_HOOK:发货速度", "STORE_HOOK", "SOFT_DYNAMIC", "独立站钩子标签：发货速度 (5-8 Days)", 8.0),
        ("STORE_HOOK:现货库存", "STORE_HOOK", "SOFT_DYNAMIC", "独立站钩子标签：现货库存", 8.0),
        ("STORE_SELL:纯度", "STORE_HOOK", "SOFT_DYNAMIC", "独立站卖点标签：>=99% COA 纯度", 8.0),
    ]
    for fkey, fcat, rtier, desc, init_w in rubrics:
        con.execute(
            """
            INSERT INTO scoring_rubric_weights (
                feature_key, feature_category, rule_tier, description_cn,
                initial_weight, active_weight, proposed_weight, empirical_n, rubric_version, last_calibrated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 1, ?)
            """,
            (fkey, fcat, rtier, desc, init_w, init_w, init_w, now),
        )

    con.commit()


def seed_demo_operational_records(settings: AppSettings, con: sqlite3.Connection) -> None:
    """Seed realistic multi-site PT-aligned operational demo data."""
    already = con.execute("SELECT 1 FROM creatives_vault LIMIT 1").fetchone()
    if already:
        seed_v31_demo_enhancements(settings, con)
        return

    reg = DynamicRegistry(con)
    now_dt = datetime.now(timezone.utc)
    dt_pt_today = pt_now(now_dt).date()
    d0 = dt_pt_today.isoformat()
    d1 = (dt_pt_today - timedelta(days=1)).isoformat()
    d2 = (dt_pt_today - timedelta(days=2)).isoformat()
    d3 = (dt_pt_today - timedelta(days=3)).isoformat()
    d4 = (dt_pt_today - timedelta(days=4)).isoformat()

    t_settled_iso = (now_dt - timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    t_recent_iso = (now_dt - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 7. Ad Accounts Ledger (including PT accounts + 1 legacy Asia/Shanghai account + 1 banned account for Dual-ROI)
    accounts = [
        ("FS_-_2", "s0008", "HS1", "Apex Horizon Trading LLC", 0.05, "America/Los_Angeles", "ACTIVE", 1500.0, 0.0, 0.0),
        ("CL26_1028-12", "s0009", "HS2", "BluePeak Bio Supply Ltd", 0.06, "Asia/Shanghai", "ACTIVE", 900.0, 0.0, 0.0),
        ("MG_US_PRIME_01", "s0010", "HS1", "Dalhoben Wellness Inc", 0.04, "America/Los_Angeles", "ACTIVE", 1800.0, 0.0, 0.0),
        ("DG_MAIN_01", "s0001", "HS1", "Aether Research Corp", 0.05, "America/Los_Angeles", "ACTIVE", 1200.0, 0.0, 0.0),
        ("GH_DEAD_BAN_09", "s0008", "HS2", "Legacy Health Group LLC", 0.06, "America/Los_Angeles", "BANNED", 600.0, 420.0, 180.0),
    ]
    for acc in accounts:
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                account_timezone, account_status, total_topup_usd, unexported_burn_usd, refundable_bal_usd, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (*acc, utc_now_iso()),
        )

    # 10. Creatives
    demo_creatives = [
        (
            "s0008_C0005", "s0008", "u_gh", "C0005", "US", "LINK_CARD", 1, "PureLyo_RT40_Kit",
            "HPLC >=99% Batch COA Verified (RT40 / TR30 10-Vial Blister Kits). Cold-storage stocked — shop online with transparent pricing on our website.",
            "PureLyo · RT40 & TR30 10-Vial Kits · Shop Direct",
            ">=99% COA · 5-8 Days Delivery · Secure Card & Apple Pay",
            "发货速度", "单图", "纯度", "英文", "CATEGORY", "bestselling", "KIT_10VIAL", 92.0, 2, "TOP10_ACTIVE", t_settled_iso,
        ),
        (
            "s0008_C0011", "s0008", "u_gh", "C0011", "US", "LINK_CARD", 5, "PureLyo_Promo_Hook",
            "Huge limited seasonal clearance deal on research vials! Tap now to check surprise offers.",
            "PureLyo · Flash Offers Inside",
            "Check website for deals",
            "价格阶梯", "单图", "性价比", "英文", "CATEGORY", "bestselling", "EXPLORE_NEW", 54.0, 0, "TESTING", None,
        ),
        (
            "s0010_C0002", "s0010", "u_mg", "C0002", "US", "LINK_CARD", 2, "Dalhoben_C0002_Winner",
            "Direct online restock for RT30, TR40 & BB20 10-vial kits. Check live inventory & tiered pricing on our website (dalhoben.com).",
            "Dalhoben · 10-Vial Research Kits · Order Online",
            "Cold Storage Verified · Discreet 5-8 Day Dispatch",
            "现货库存", "单图", "信任", "英文", "CATEGORY", "bestselling", "CLEANROOM_WAREHOUSE", 88.0, 1, "TOP10_ACTIVE", t_settled_iso,
        ),
        (
            "s0010_C0003", "s0010", "u_mg", "C0003", "PR", "LINK_CARD", 3, "Dalhoben_PR_Observe",
            "Stock disponible para envío rápido a Puerto Rico y EE.UU. Kits de 10 viales >=99% COA — precios directos en dalhoben.com.",
            "Dalhoben · Envío Directo a Puerto Rico · Kits 10 Viales",
            "Pago Seguro con Tarjeta y Apple Pay · Pureza >=99% COA",
            "发货速度", "单图", "冷链", "西班牙语", "CATEGORY", "bestselling", "KIT_10VIAL", 86.0, 3, "OBSERVE", None,
        ),
        (
            "s0009_C0004", "s0009", "u_lm", "C0004", "US", "PHOTO_POST", 4, "GreenLeaf_Tea_Waste",
            "Contact us for wholesale inquiries and custom OEM peptide packaging solutions.",
            "", "",
            "价格阶梯", "单图", "性价比", "英文", "CATEGORY", "bestselling", "EXPLORE_NEW", 38.0, 0, "BLACKLISTED", t_settled_iso,
        ),
    ]

    for (
        g_id, sid, uid, cr_code, cc, pfmt, v_idx, label, ptxt, htxt, dtxt,
        hook, fmt, sell, lang, ltype, lval, motif, pre_s, wa_leads, state, settled
    ) in demo_creatives:
        img_p = settings.uploads_dir / sid / f"seed_{cr_code}.png"
        md5_hex, phash_hex = _make_demo_png(img_p, v_idx, label)
        site_dom = reg.get_site(sid)["active_clean_domain"]
        t_url = f"https://www.{site_dom}/product-category/{lval}/?cr={cr_code}&utm_source={{site_source_name}}&utm_medium=paid&utm_campaign={{campaign.id}}&utm_term={{adset.id}}&utm_content={{ad.id}}&placement={{placement}}&ad_name={{ad.name}}"
        con.execute(
            """
            INSERT OR REPLACE INTO creatives_vault (
                global_cr_id, site_id, created_by_user_id, store_cr_code, target_country, media_type, post_format,
                file_path, file_md5, image_phash, primary_text, headline_text, description_text, page_name_used,
                hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value, store_remark,
                suggested_ad_name, tracking_url, visual_motif, featured_skus_json, trust_badges_json,
                ai_pre_score, ai_audit_json, independent_runs_cnt, wa_high_intent_leads, t3_settled_at, lifecycle_state, created_at
            ) VALUES (
                ?, ?, ?, ?, ?, 'STATIC_IMAGE', ?,
                ?, ?, ?, ?, ?, ?, 'Official Lab Supply',
                ?, ?, ?, ?, ?, ?, '出厂实战演示样本',
                ?, ?, ?, '["RT40","TR30"]', '["COA","COLD_STORAGE"]',
                ?, '{"detected_features":["FORMAT_LINK_CARD","COPY_DIRECT_BUY_VS_INQUIRY","VISUAL_PROVEN_MOTIF","COPY_CLEAN_CLARITY"]}',
                ?, ?, ?, ?, ?
            )
            """,
            (
                g_id, sid, uid, cr_code, cc, pfmt,
                str(img_p.relative_to(settings.root_dir)), md5_hex, phash_hex, ptxt, htxt, dtxt,
                hook, fmt, sell, lang, ltype, lval,
                f"{uid.split('_')[1].upper()}_{cc}_ABO_{cr_code}_LinkCard_1119", t_url, motif,
                pre_s, 3 if state == "BLACKLISTED" else 1, wa_leads, settled, state,
                settled or t_recent_iso,
            ),
        )
        if int(wa_leads or 0) > 0:
            con.execute(
                """
                INSERT OR REPLACE INTO whatsapp_inquiries_ledger (
                    inquiry_id, site_id, global_cr_id, country_code, is_qualified_wholesale,
                    qualified_leads_cnt, estimated_order_usd, customer_tag, note_text,
                    created_at_gmt, settlement_date_pt
                ) VALUES (?, ?, ?, ?, 1, ?, 0.0, 'SEED_WA', '演示样本有效批发询盘登记', ?, ?)
                """,
                (f"WA_SEED_{g_id}", sid, g_id, cc, int(wa_leads), settled or t_recent_iso, d1),
            )

    # 13. Multi-day PT Ad Insights Snapshots so Trend Charts & Buyer Cockpits look vivid immediately!
    snaps = [
        # s0008 (光辉) multi-day canonical performance
        ("b_seed_1", "DAILY_CANONICAL", "FS_-_2", "s0008", "u_gh", "s0008_C0005", 0, "America/Los_Angeles", d3, t_settled_iso, d3, d3, "c_801", "GH_US_CBO_Main_Winners", "GH_US_CBO_Main_Winners", "as_801", "US_Mobile_Broad_30_65", "ad_8001", "GH_US_CBO_C0005_LinkCard_1118", "US", "ACTIVE", 180.0, "CBO", 96.20, 620, 155.16, 26, 3.70, 4.19, 23, 7, 4, 1, 426.0),
        ("b_seed_1", "DAILY_CANONICAL", "FS_-_2", "s0008", "u_gh", "s0008_C0005", 0, "America/Los_Angeles", d2, t_settled_iso, d2, d2, "c_801", "GH_US_CBO_Main_Winners", "GH_US_CBO_Main_Winners", "as_801", "US_Mobile_Broad_30_65", "ad_8001", "GH_US_CBO_C0005_LinkCard_1118", "US", "ACTIVE", 190.0, "CBO", 88.50, 590, 150.00, 24, 3.69, 4.07, 21, 6, 3, 1, 346.0),
        ("b_seed_1", "DAILY_CANONICAL", "FS_-_2", "s0008", "u_gh", "s0008_C0005", 0, "America/Los_Angeles", d1, t_recent_iso, d1, d1, "c_801", "GH_US_CBO_Main_Winners", "GH_US_CBO_Main_Winners", "as_801", "US_Mobile_Broad_30_65", "ad_8001", "GH_US_CBO_C0005_LinkCard_1118", "US", "ACTIVE", 200.0, "CBO", 142.60, 862, 165.43, 38, 3.75, 4.41, 35, 11, 6, 2, 1235.0),
        ("b_seed_1", "DAILY_CANONICAL", "FS_-_2", "s0008", "u_gh", "s0008_C0011", 0, "America/Los_Angeles", d0, t_recent_iso, d0, d0, "c_802", "GH_US_ABO_Test_Promo", "GH_US_ABO_Test_Promo", "as_802", "US_Test_C0011", "ad_8011", "GH_US_ABO_C0011_LinkCard_1120", "US", "ACTIVE", 25.0, "ABO", 48.20, 895, 53.85, 26, 1.85, 2.91, 21, 0, 0, 0, 0.0),
        # s0010 (芒果) US + PR
        ("b_seed_2", "DAILY_CANONICAL", "MG_US_PRIME_01", "s0010", "u_mg", "s0010_C0002", 0, "America/Los_Angeles", d2, t_settled_iso, d2, d2, "c_101", "MG_US_CBO_Prime", "MG_US_CBO_Prime", "as_101", "US_Mobile_Winners", "ad_1002", "MG_US_CBO_C0002_LinkCard_1118", "US", "ACTIVE", 185.0, "CBO", 154.84, 1520, 101.87, 58, 2.67, 3.82, 54, 14, 7, 2, 880.0),
        ("b_seed_2", "DAILY_CANONICAL", "MG_US_PRIME_01", "s0010", "u_mg", "s0010_C0003", 0, "America/Los_Angeles", d1, t_recent_iso, d1, d1, "c_102", "MG_PR_ABO_Feeder", "MG_PR_ABO_Feeder", "as_102", "PR_Mobile_Only", "ad_1003", "MG_PR_ABO_C0003_LinkCard_1119", "PR", "ACTIVE", 45.0, "ABO", 44.10, 1800, 24.50, 64, 0.69, 3.56, 58, 9, 5, 0, 0.0),
        # s0009 (老毛) legacy +8 account + wild unregistered ad
        ("b_seed_3", "DAILY_CANONICAL", "CL26_1028-12", "s0009", "u_lm", "s0009_C0004", 0, "Asia/Shanghai", d3, t_settled_iso, d3, d3, "c_901", "LM_US_ABO_Test", "LM_US_ABO_Test", "as_901", "US_Test_01", "ad_9004", "LM_US_ABO_C0004_Photo_1116", "US", "PAUSED", 25.0, "ABO", 92.40, 1650, 56.00, 19, 4.86, 1.15, 12, 0, 0, 0, 0.0),
        ("b_seed_3", "DAILY_CANONICAL", "CL26_1028-12", "s0009", "u_lm", None, 1, "Asia/Shanghai", d1, t_recent_iso, d1, d1, "c_999", "新销量广告系列 - 广告副本", "新销量广告系列", "as_999", "默认广告组 - 副本", "2385999000111", "新销量广告 - 副本", "US", "ACTIVE", 25.0, "ABO", 31.50, 410, 76.83, 12, 2.63, 2.93, 9, 1, 0, 0, 0.0),
        # Intraday Diff pair on s0010 (physically isolated from v_ad_canonical_latest!)
        ("b_intra_a", "INTRADAY_DIFF", "MG_US_PRIME_01", "s0010", "u_mg", None, 0, "America/Los_Angeles", d0, (now_dt - timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ"), d0, d0, "c_101", "MG_US_CBO_Prime", "MG_US_CBO_Prime", "as_101", "US_Mobile_Winners", "ad_vamp_99", "MG_US_CBO_ClickbaitTest_1120", "US", "ACTIVE", 185.0, "CBO", 18.00, 320, 56.25, 14, 1.29, 4.38, 12, 0, 0, 0, 0.0),
        ("b_intra_b", "INTRADAY_DIFF", "MG_US_PRIME_01", "s0010", "u_mg", None, 0, "America/Los_Angeles", d0, (now_dt - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), d0, d0, "c_101", "MG_US_CBO_Prime", "MG_US_CBO_Prime", "as_101", "US_Mobile_Winners", "ad_vamp_99", "MG_US_CBO_ClickbaitTest_1120", "US", "ACTIVE", 185.0, "CBO", 64.50, 1180, 54.66, 49, 1.32, 4.15, 44, 0, 0, 0, 0.0),
    ]
    for s in snaps:
        con.execute(
            """
            INSERT INTO ad_insights_snapshots (
                batch_id, snapshot_kind, ad_account_id, site_id, user_id_at_time, global_cr_id, is_unregistered_wild,
                reporting_tz, settlement_date_pt, imported_at, report_start_date, report_end_date,
                campaign_id, campaign_name_raw, base_series_name, adset_id, adset_name, ad_id, ad_name,
                country_code, delivery_status, daily_budget_usd, budget_type,
                spend_usd, impressions, cpm_usd, link_clicks, cpc_link_usd, ctr_link_pct,
                landing_page_views, adds_to_cart, checkouts_initiated, fb_purchases, fb_purchase_value_usd
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            s,
        )
    con.commit()

    # 14. Seed 34 Visitor 14-D Profiles
    us_states = ["TX", "FL", "CA", "AZ", "OK", "TX", "FL"]
    for i in range(34):
        is_flagship = i < 27
        ingest_visitor_profile(
            reg,
            {
                "visit_id": f"vis_s0010_{i:03d}",
                "site_id": "s0010",
                "store_cr_code": "C0002",
                "utm_campaign": "c_101",
                "utm_term": "as_101",
                "utm_content": "ad_1002",
                "placement": "Instagram_Feed",
                "visited_at_gmt": (now_dt - timedelta(hours=12 - (i % 8))).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "os_name": "iOS",
                "device_model_raw": "iPhone",
                "browser_name": "Mobile Safari",
                "region_state": us_states[i % len(us_states)],
                "city_name": "Austin" if i % 2 == 0 else "Miami",
                "timezone_str": "America/Chicago",
                "os_version": "18.1" if is_flagship else "16.5",
                "device_type": "mobile",
                "screen_resolution": "440x956" if is_flagship else "390x844",
                "country_code": "US",
                "isp_name": "AT&T Mobility",
                "ip_type": "ISP",
                "browser_lang": "en-US",
                "funnel_stage": "Checkout" if i < 6 else ("Cart" if i < 14 else "Browse"),
                "page_views_count": 5 if i < 14 else 2,
            },
        )
    for i in range(18):
        ingest_visitor_profile(
            reg,
            {
                "visit_id": f"vis_s0008_{i:03d}",
                "site_id": "s0008",
                "store_cr_code": "C0005" if i < 12 else "C0011",
                "utm_content": "ad_8001" if i < 12 else "ad_8011",
                "visited_at_gmt": (now_dt - timedelta(hours=6 + i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "os_name": "iOS",
                "device_model_raw": "iPhone",
                "region_state": us_states[i % len(us_states)],
                "os_version": "18.1" if i < 12 else "15.4",
                "screen_resolution": "440x956" if i < 12 else "375x667",
                "country_code": "US",
                "ip_type": "ISP",
                "funnel_stage": "Checkout" if i < 5 else "Browse",
                "page_views_count": 5 if i < 12 else 1,
            },
        )

    # 15. Seed Orders: internal test order + verified paid orders + unpaid checkout attempts (for accurate funnel & demand!)
    ingest_unified_order(
        reg,
        {
            "order_id": "ORD_TEST_9001",
            "order_source": "STORE_1ST",
            "site_id": "s0010",
            "store_cr_code": "C0002",
            "customer_name": "Internal QA Test",
            "customer_email": "1@qq.com",
            "customer_phone": "18761388693",
            "country_code": "US",
            "state_code": "CA",
            "zip_code": "90001",
            "payment_status": "PAID",
            "payment_channel": "REPAY_CARD",
            "items": [{"sku": "RT60", "qty": 5, "price": 258.0}],
            "gross_paid_usd": 1290.0,
        },
    )

    paid_orders = [
        ("ORD_8001", "STORE_1ST", "s0008", "C0005", "Marcus Vance", "mvance@clinicmail.org", "5125550192", "US", "TX", "78701", "REPAY_APPLEPAY", [{"sku": "RT40", "qty": 2, "price": 198.0}], 396.0, 25.0, 55.0, 426.0, d3, (now_dt - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("ORD_8002", "STORE_1ST", "s0008", "C0005", "Elena Rostova", "elena.r@wellness.io", "3055550148", "US", "FL", "33101", "REPAY_CARD", [{"sku": "RT30", "qty": 2, "price": 158.0}], 316.0, 25.0, 55.0, 346.0, d2, (now_dt - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("ORD_8003", "STORE_1ST", "s0008", "C0005", "Devon Brooks", "dbrooks@texasmed.net", "2145550177", "US", "TX", "75201", "REPAY_AFTERPAY", [{"sku": "RT60", "qty": 2, "price": 258.0}], 516.0, 55.0, 55.0, 516.0, d1, (now_dt - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("ORD_8004", "WHATSAPP_REPEAT", "s0008", "C0005", "Marcus Vance", "mvance@clinicmail.org", "5125550192", "US", "TX", "78701", "ZELLE", [{"sku": "RT60", "qty": 3, "price": 258.0}], 774.0, 55.0, 0.0, 719.0, d1, (now_dt - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("ORD_1001", "STORE_1ST", "s0010", "C0002", "Rachel Holloway", "rachel.h@azhealth.com", "6025550183", "US", "AZ", "85001", "REPAY_APPLEPAY", [{"sku": "RT40", "qty": 1, "price": 198.0}, {"sku": "BB20", "qty": 1, "price": 136.0}], 334.0, 25.0, 55.0, 364.0, d2, (now_dt - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("ORD_1002", "STORE_1ST", "s0010", "C0002", "Grant Mercer", "gmercer@oklab.org", "4055550164", "US", "OK", "73102", "REPAY_KLARNA", [{"sku": "RT60", "qty": 2, "price": 258.0}], 516.0, 55.0, 55.0, 516.0, d2, (now_dt - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")),
    ]
    for oid, osrc, sid, crc, nm, em, ph, cc, st, zp, pch, items, sub, disc, ship, gross, s_pt, c_gmt in paid_orders:
        ingest_unified_order(
            reg,
            {
                "order_id": oid,
                "order_source": osrc,
                "site_id": sid,
                "store_cr_code": crc,
                "customer_name": nm,
                "customer_email": em,
                "customer_phone": ph,
                "country_code": cc,
                "state_code": st,
                "zip_code": zp,
                "payment_status": "PAID",
                "payment_channel": pch,
                "items": items,
                "subtotal_usd": sub,
                "discount_usd": disc,
                "shipping_paid_usd": ship,
                "gross_paid_usd": gross,
                "settlement_date_pt": s_pt,
                "created_at_gmt": c_gmt,
            },
        )

    # Unpaid checkout attempts (for accurate 24h checkout deduplication & hot SKU cart demand tracking)
    for attempt in range(1, 6):
        ingest_unified_order(
            reg,
            {
                "order_id": f"ORD_PR_LUZ_{attempt}",
                "order_source": "STORE_1ST",
                "site_id": "s0010",
                "store_cr_code": "C0003",
                "customer_name": "Luz Morales",
                "customer_email": "luz.morales.pr@gmail.com",
                "customer_phone": "7875550199",
                "country_code": "US",
                "state_code": "PR",
                "zip_code": "00901",
                "browser_lang": "es-PR",
                "payment_status": "FAILED",
                "payment_channel": "REPAY_CARD",
                "items": [{"sku": "RT40", "qty": 2, "price": 198.0}, {"sku": "TR40", "qty": 2, "price": 95.0}],
                "subtotal_usd": 586.0,
                "discount_usd": 33.25,
                "shipping_paid_usd": 55.0,
                "gross_paid_usd": 607.75,
                "settlement_date_pt": d1,
                "created_at_gmt": (now_dt - timedelta(minutes=25 - attempt * 3)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )

    ingest_unified_order(
        reg,
        {
            "order_id": "ORD_US_CHK_89",
            "order_source": "STORE_1ST",
            "site_id": "s0008",
            "store_cr_code": "C0005",
            "customer_name": "Dr. Caleb Thornton",
            "customer_email": "cthornton@longevitytx.com",
            "customer_phone": "8325550144",
            "country_code": "US",
            "state_code": "TX",
            "zip_code": "77002",
            "browser_lang": "en-US",
            "payment_status": "FAILED",
            "payment_channel": "REPAY_CARD",
            "items": [{"sku": "RT60", "qty": 1, "price": 258.0}, {"sku": "RT40", "qty": 1, "price": 198.0}],
            "subtotal_usd": 456.0,
            "discount_usd": 22.0,
            "shipping_paid_usd": 55.0,
            "gross_paid_usd": 489.0,
            "settlement_date_pt": d1,
            "created_at_gmt": (now_dt - timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
    )
    con.commit()
    seed_v31_demo_enhancements(settings, con)


def seed_v31_demo_enhancements(settings: AppSettings, con: sqlite3.Connection) -> None:
    """Idempotently seed V3.1 personal memories, domain rules, competitor ad-library samples, periodic reports & growth evaluations."""
    now = utc_now_iso()

    # 1. Seed Personal Memories (`buyer_memory_vault`) if empty
    if not con.execute("SELECT 1 FROM buyer_memory_vault LIMIT 1").fetchone():
        personal_seeds = [
            ("u_gh", "STRENGTH_ZONE", "多瓶实拍 + 质检标签舒适区", "制作「10支装实拍 + >=99% COA 质检标签 + 美仓 5-8 天直达」链接大卡片点击进站率稳定在 80% 以上。", "MANUAL", "INIT_GH_1", 0.92),
            ("u_gh", "HABIT_PITFALL", "警惕促销噱头标题导致零结账", "测试组若采用夸张折扣噱头词易出现高点击（2.9%+）但 0 发起结账；超 $45 零结账须在美西 00:15 PT 第一时间关停。", "REVIEW_CHAT", "INIT_GH_2", 0.90),
            ("u_gh", "PREFERENCE_STYLE", "美西 00:15 PT 调预算节奏", "盈利主力计划习惯在美西日切后 15 分钟顺势上调 +20% 预算，让新预算平稳分摊到全美新一天。", "PERIODIC_REPORT", "INIT_GH_3", 0.88),
            ("u_mg", "STRENGTH_ZONE", "直购三槽位链接大卡片标杆", "擅长美区与波多黎各双语直购文案，链接卡片三槽位完整填满且点击进站率保持在 88% 以上。", "MANUAL", "INIT_MG_1", 0.92),
            ("u_lm", "HABIT_PITFALL", "禁止复制无追踪码广告副本", "曾出现直接复制默认系列名副本导致访客掉入未登记列表，须坚持先在【生成投放链接】拿专属短码再建组。", "COACHING", "INIT_LM_1", 0.91),
        ]
        for uid, slot, title, content, stype, sref, conf in personal_seeds:
            if con.execute("SELECT 1 FROM users_and_buyers WHERE user_id = ?", (uid,)).fetchone():
                upsert_personal_memory(con, user_id=uid, memory_slot=slot, title_cn=title, content_cn=content, source_type=stype, source_ref_id=sref, confidence=conf)

    # 2. Seed Clean Team Playbook Baseline Rules (`domain_rule_memory` — zero fake N=12/N=18 PROPOSED tuning cards!)
    from ..ai.memory_vault import cleanup_and_seed_clean_playbook_rules

    cleanup_and_seed_clean_playbook_rules(con)

    # 3. Seed Sample External Peer Ads directly into `intel_creatives` (Single External Competitor Table) if empty
    if not con.execute("SELECT 1 FROM intel_creatives LIMIT 1").fetchone():
        seed_media_dir = settings.intel_media_dir / "seed"
        seed_media_dir.mkdir(parents=True, exist_ok=True)
        peer_samples = [
            ("comp_ev_101", "ApexBioLabs Direct", "apexbiolabs.example.com", "https://apexbiolabs.example.com/shop", "RT40 & TR30 10-Vial Blister Kits back in US warehouse. >=99% HPLC COA batch verified, 5-8 days discreet tracked shipping. View tiered multi-kit pricing online.", "RT40 & TR30 10-Vial Kits · >=99% COA", "SHOP_NOW", 6, "2026-10-08", 44, "HPLC与第三方COA谱图背书", "STOREFRONT_LP", "独立站直购", "纯度检测报告背书 · 本土仓物流时效", "RT40, TR30", 0, "EVERGREEN_WINNER"),
            ("comp_ev_102", "NorthStar Peptide Supply", "northstarpep.example.com", "https://northstarpep.example.com/kits", "Fresh batch RT60 & RT40 10-vial kits in cold storage. Download batch HPLC COA report right on our website. Fast 5-8 day US dispatch.", "NorthStar · >=99% Purity Verified Kits", "SHOP_NOW", 5, "2026-10-12", 40, "HPLC与第三方COA谱图背书", "STOREFRONT_LP", "独立站直购", "美仓现货极速达 · HPLC质检批次号", "RT40, RT60", 0, "EVERGREEN_WINNER"),
            ("comp_ev_103", "LabCore Direct", "labcoredirect.example.com", "https://labcoredirect.example.com/products", "Skip middleman markups on BB20 & TR30 10-vial kits. Every batch third-party HPLC tested >=99% purity. Ships from US warehouse with tracking.", "LabCore · Direct Research Restock", "SHOP_NOW", 4, "2026-10-22", 30, "HPLC与第三方COA谱图背书", "STOREFRONT_LP", "独立站直购", "科研直采省中间商 · 免运费门槛", "BB20, TR30", 0, "EVERGREEN_WINNER"),
            ("comp_sc_201", "HelixVial Research", "helixvial.example.com", "https://helixvial.example.com/catalog", "New RT40 & CGL10 10-vial kits available with batch COA and tiered bulk discounts online. 5-8 day delivery.", "HelixVial · Batch Tested 10-Vial Kits", "SHOP_NOW", 3, "2026-11-02", 19, "西林瓶与整盒Kit实拍", "STOREFRONT_LP", "独立站直购", "阶梯批发价直击 · 本土仓物流时效", "CGL10, RT40", 0, "SCALING_POTENTIAL"),
            ("comp_ch_301", "QuickFlash Deals", "", "", "50% OFF flash promo bundle! Amazing low price deals today only, hurry before sold out!", "Flash Promo Bundle 50% OFF", "LEARN_MORE", 1, "2026-11-10", 3, "其他画面形式", "INQUIRY_FORM", "外部导入样本", "满赠限时优惠", "", 1, "SHORT_LIVED_CHURN"),
            ("comp_ch_302", "GenericVial Shop", "", "", "Compare our generic vials vs others. Big promo sale bundle this weekend!", "Compare & Save Bundle", "LEARN_MORE", 1, "2026-11-11", 3, "B2B批发阶梯与询盘转化", "INQUIRY_FORM", "外部导入样本", "满赠限时优惠", "", 1, "SHORT_LIVED_CHURN"),
            ("comp_ob_401", "NewBrand Test", "", "", "Just launched testing new GHK50 vial kit in US.", "New GHK50 Kit", "SHOP_NOW", 1, "2026-11-18", 3, "西林瓶与整盒Kit实拍", "INQUIRY_FORM", "外部导入样本", "新上架测试", "GHK50", 0, "OBSERVING"),
        ]
        for idx, (ext_id, page_name, domain, link_url, ad_text, headline, cta, coll_cnt, started_at, days_run, vis_cat, f_type, f_badge, hook_ang, sku_plan, archived, tier) in enumerate(peer_samples, start=1):
            abs_img = seed_media_dir / f"{ext_id}.png"
            im = Image.new("RGB", (360, 360), (18 + idx * 23, 42 + idx * 17, 78 + idx * 13))
            draw = ImageDraw.Draw(im)
            for gy in range(8):
                for gx in range(8):
                    if ((gx * 5 + gy * 11 + idx * 7) % 3) == 0:
                        draw.polygon([(gx * 45, gy * 45), (gx * 45 + 42, gy * 45 + 10), (gx * 45 + 14, gy * 45 + 42)], fill=(232, 240, 248))
            draw.ellipse([220 - idx * 18, 30 + idx * 15, 330 - idx * 10, 140 + idx * 15], fill=(40 + idx * 25, 165, 130))
            im.save(abs_img, format="PNG")
            md5_hex, phash_hex = compute_bytes_md5_and_phash(abs_img.read_bytes())
            funnel_meta = json.dumps({"longevity_tier": tier, "is_active": 0 if archived else 1, "funnel_type": f_type, "funnel_badge": f_badge}, ensure_ascii=False)
            con.execute(
                """
                INSERT OR IGNORE INTO intel_creatives (
                    cluster_key, ext_ad_id, provider, keyword, countries_json, page_name, landing_domain, link_url,
                    ad_text, headline, cta, collation_count, image_path, md5, phash, started_at, max_running_days,
                    seen_ads_count, seen_ad_ids_json, visual_category, funnel_type, funnel_badge, hook_angle,
                    sku_match_plan, funnel_intel_json, ai_tagged, archived, first_seen_at, last_seen_at
                ) VALUES (?, ?, 'SEED_DEMO', 'Lyophilized Peptides', '["US"]', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (f"seed:{ext_id}", ext_id, page_name, domain, link_url, ad_text, headline, cta, coll_cnt, f"seed/{ext_id}.png", md5_hex, phash_hex, started_at, days_run, json.dumps([ext_id]), vis_cat, f_type, f_badge, hook_ang, sku_plan, funnel_meta, archived, now, now),
            )

    # 4. Seed Initial Growth Evaluations & Periodic Reports for demo buyers if empty
    if not con.execute("SELECT 1 FROM buyer_growth_evaluations LIMIT 1").fetchone():
        for uid in ("u_gh", "u_mg", "u_lm"):
            if con.execute("SELECT 1 FROM users_and_buyers WHERE user_id = ?", (uid,)).fetchone():
                evaluate_buyer_growth_contextual(settings, con, user_id=uid, viewer_role="ADMIN")

    if not con.execute("SELECT 1 FROM buyer_periodic_reports LIMIT 1").fetchone():
        for uid in ("u_gh", "u_mg"):
            if con.execute("SELECT 1 FROM users_and_buyers WHERE user_id = ?", (uid,)).fetchone():
                generate_periodic_report(settings, con, user_id=uid, report_type="DAILY", viewer_role="BUYER")
                generate_periodic_report(settings, con, user_id=uid, report_type="WEEKLY", viewer_role="BUYER")
                generate_periodic_report(settings, con, user_id=uid, report_type="MONTHLY", viewer_role="BUYER")
    con.commit()
