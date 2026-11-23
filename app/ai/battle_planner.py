"""AI Chief Media-Buying Strategist & Daily Budget/Creative Battle Planner (`app/ai/battle_planner.py`).

Architecture (aligned with REA FBADSMentor reverse-engineering + 2026.10 Meta Andromeda/GenRecs):
1. SQL Deterministic Truth & Hard Safety Cage:
   - Compiles a clean, zero-DB-jargon Chinese Executive Brief (`_build_clean_chinese_site_brief`) separating
     pure US vs pure PR historical market watermarks, unit economics, dynamic CPA ratio ladder (`0.5x / 1.0x-1.5x / 2.0x`),
     top in-stock high-demand SKUs, proven fleet winner seeds (`#old_account_assets` equivalent), and live operable ads.
   - Enforces ironclad post-LLM invariants: total recommended daily budget `<= daily_budget_cap_usd`,
     `main_cbo_70pct_usd == 0` when no proven winner exists, and zero commands on dead/non-operable accounts.
2. AI Chief Strategist (`use_pro=True, reasoning_effort="high"`):
   - Sits in the primary driver's seat to make contextual budget allocation, campaign/ad-set structure,
     and concrete creative remake prescriptions (`6-column Battle Table` + `Dual-Layer Attribution`).
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.margin_and_breakeven import dynamic_breakeven_cpa
from ..engines.sku_market_demand import rank_skus_by_market_demand_and_margin
from ..settings import AppSettings
from ..utils.tz_clock import today_pt_str
from .llm_router import LLMRouter

CHIEF_STRATEGIST_SYSTEM_PROMPT = """你是跨境科研多肽（Research Peptides）独立站矩阵的【首席投放操盘官（CMO × CFO × Meta 竞价架构师）】。
你的唯一终极目标：在严守「防封存活底线」与「站点单日总预算硬上限」两条铁律的前提下，让烧出去的每一美金换回最高的真实成交净利，并把跨维度的竞价策略转化为一线投手零脑力照抄即可执行的《今日建组、预算与图文作战表》。

【核心平台机制与投放准则（2026.10–2026.11 实战铁律）】：
1. 竞价与冷启动破冰原理（Meta Andromeda 检索级 MoE + GenRecs 多模态语义词元）：
   - 美国本土（US）高购买力直购池千次展示成本（CPM）普遍在 $90–$165，外链点击单价较高。若单组日预算被切得过碎（如 $15–$20），全天买不到十几个点击，永远卡死在学习期门外。
   - 动态 CPA 比例尺法则：美区单组 ABO 测试日预算应锚定在「目标 CPA 的 0.4x–0.6x」（在 $180 日上限站点通常为 $35–$45/组/天，低上限站点按上限等比收敛），确保 48 小时跑满 1.0x–1.2x 目标 CPA 的完整验证窗口。
   - 三段式止损与留观标尺：花满 0.5x 目标 CPA 仅核查前端点击率（<1.0%–1.2% 或进站率异常才排查）；花满 1.0x–1.5x 目标 CPA 若 0 加购/0 发起结账/0 询盘果断关停，若已有明确加购/填卡/高净值苹果旗舰机深浏览则多给 24 小时缓冲；花满 2.0x 目标 CPA 仍 0 成交无条件硬止损。
2. 仓位结构与美/波物理拆仓铁律：
   - 当本站【尚无已验证达标赢家】处于冷启动破冰期时：严禁空开主力 CBO（主力 CBO 必须为 $0）！切勿机械锁死 70% 预算空置不用，应主动动用站点日上限的 75%–88%（留 10%–20% 安全余量），排布 2 个独立 ABO 系列：
     * 系列 1（美区新图赛马仓，关 CBO 开 ABO）：下设 3 个独立广告组（严格 1 组 = 1 张异构图文广告，拒绝同组多图被多臂老虎机饿死高客单好图），每组等额赋予充足破冰预算（如 $35–$40/组）；
     * 系列 2（波多黎各引流副仓，关 CBO 开 ABO，当站点上限 >= $120 时配置）：单独新建 1 个仅投波多黎各（PR）的 ABO 广告组（预算 $25–$35/天，严禁超过站点副仓上限），直接复用系列 1 中最具潜力的同一条 ?cr=C000x 探针链接（靠 URL 后半段 utm_campaign 与 utm_content 自动隔离美区与 PR 数据），利用 PR 低至 1/4 的 CPM 快速出单喂热新像素！
   - 当本站【已有跑赢保本线的验证赢家】时：切入「主力销量仓（占 60%–70%，锁原帖 Post ID 保留互动，稳产单次加预算不超过 20%） + 独立 ABO 测新仓（2–3 组，占 25%–35%）」。
3. 图文异构与防封合规天条：
   - 严禁跨站点直接发原图（防跨绿盾 BM 图像指纹关联）；必须基于全队已验证冠军母版做「构图色调重做 + 替换本站在售真实热销规格代号」，且 3 个美区测试组必须在视觉母题上拉开差距（例如：① 深色实验台多瓶规格排阵 + 官网明码标价；② 10 支透明吸塑整盒 Kit 微距实拍 + 阶梯满减；③ 无菌冷库现货质检打包 + 5-8 天极速达）。
   - 瓶贴与文案严禁出现完整受控处方药名（如 Semaglutide/Tirzepatide）、针头注射器、量腰软尺、胖瘦剪影、减肥增肌医疗词，以及招白嫖询盘的 B2B 定制贴牌词（wholesale inquiries / custom packaging）；只用行家缩写代号（如 RT40 / TR30 / NAD100 / GHK50）+ RESEARCH USE ONLY + >=99% HPLC COA + 官网透明直购引导（Browse transparent pricing and order directly on our website），强制挂原生网站链接大卡片（Website Link Card）。
   - 促销数字必须 100% 匹配简报中的【本站真实生效满减规则】，严禁编造站内不存在的 30% OFF / 40% OFF / Free Samples！

【表达规范】：
- 全程使用一线投手一眼能懂的实战大白话中文（英文仅用于广告组命名与英文广告文案/瓶贴字样）。
- 严禁出现任何股市炒股黑话（如选股仓、吃肉仓、龙虎榜、次新股等），严禁泄露任何数据库字段名。
- 必须严格输出合法 JSON 对象，结构完全符合用户提示词要求。"""


def _query_split_geo_watermarks(con: sqlite3.Connection, site_id: str) -> dict[str, dict[str, Any]]:
    """Query strictly separated US vs PR historical auction watermarks (fleet-wide + site-specific) so PR never dilutes US CPC!"""
    out: dict[str, dict[str, Any]] = {}
    for geo in ("US", "PR"):
        fleet = con.execute(
            """
            SELECT COALESCE(SUM(spend_usd), 0) AS sp,
                   COALESCE(SUM(impressions), 0) AS impr,
                   COALESCE(SUM(link_clicks), 0) AS clk,
                   COALESCE(SUM(fb_purchases), 0) AS pur
            FROM v_ad_canonical_latest
            WHERE country_code = ?
              AND COALESCE(ad_objective_kind, 'WEBSITE_CONVERSION') != 'MESSAGING'
            """,
            (geo,),
        ).fetchone()
        site_r = con.execute(
            """
            SELECT COALESCE(SUM(spend_usd), 0) AS sp,
                   COALESCE(SUM(impressions), 0) AS impr,
                   COALESCE(SUM(link_clicks), 0) AS clk,
                   COALESCE(SUM(fb_purchases), 0) AS pur
            FROM v_ad_canonical_latest
            WHERE site_id = ? AND country_code = ?
              AND COALESCE(ad_objective_kind, 'WEBSITE_CONVERSION') != 'MESSAGING'
            """,
            (site_id, geo),
        ).fetchone()
        f_sp, f_impr, f_clk, f_pur = float(fleet["sp"] or 0), int(fleet["impr"] or 0), int(fleet["clk"] or 0), int(fleet["pur"] or 0)
        s_sp, s_impr, s_clk, s_pur = float(site_r["sp"] or 0), int(site_r["impr"] or 0), int(site_r["clk"] or 0), int(site_r["pur"] or 0)
        out[geo] = {
            "fleet_spend_usd": round(f_sp, 2),
            "fleet_cpm_usd": round(f_sp * 1000.0 / f_impr, 2) if f_impr > 0 else None,
            "fleet_cpc_usd": round(f_sp / f_clk, 2) if f_clk > 0 else None,
            "fleet_ctr_pct": round(f_clk * 100.0 / f_impr, 2) if f_impr > 0 else None,
            "fleet_cpa_usd": round(f_sp / f_pur, 2) if f_pur > 0 else None,
            "site_spend_usd": round(s_sp, 2),
            "site_cpm_usd": round(s_sp * 1000.0 / s_impr, 2) if s_impr > 0 else None,
            "site_cpc_usd": round(s_sp / s_clk, 2) if s_clk > 0 else None,
            "site_cpa_usd": round(s_sp / s_pur, 2) if s_pur > 0 else None,
        }
    return out


def compute_battle_plan_signature(
    con: sqlite3.Connection,
    site_id: str,
    det_bp: dict[str, Any],
) -> str:
    """Compute a fast deterministic signature of all inputs that should trigger an AI Battle Plan refresh."""
    sig_payload = {
        "v": "v35_ai_chief_v1",
        "site_id": site_id,
        "cap": det_bp.get("daily_budget_cap_usd"),
        "sec_cap": det_bp.get("secondary_geo_cap_usd"),
        "be_cpa": det_bp.get("breakeven_cpa_usd"),
        "has_win": det_bp.get("has_proven_winner"),
        "occ_slots": det_bp.get("occupied_abo_slots"),
        "pause_n": len(det_bp.get("pause_immediately_ads") or []),
        "scale_n": len(det_bp.get("scale_plus20_winners") or []),
        "prot_n": len(det_bp.get("protected_surviving_ads") or []),
    }
    snap_stat = con.execute(
        "SELECT COUNT(*) AS n, ROUND(COALESCE(SUM(spend_usd), 0), 2) AS sp FROM ad_insights_snapshots WHERE site_id = ? AND COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'",
        (site_id,),
    ).fetchone()
    ord_stat = con.execute(
        "SELECT COUNT(*) AS n, ROUND(COALESCE(SUM(gross_paid_usd), 0), 2) AS rev FROM unified_orders WHERE site_id = ? AND is_internal_test = 0 AND COALESCE(attribution_mode, 'BOUND_VERIFIED') = 'BOUND_VERIFIED'",
        (site_id,),
    ).fetchone()
    sig_payload["live_snaps"] = [int(snap_stat["n"] or 0), float(snap_stat["sp"] or 0.0)]
    sig_payload["live_orders"] = [int(ord_stat["n"] or 0), float(ord_stat["rev"] or 0.0)]
    raw = json.dumps(sig_payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _build_clean_chinese_site_brief(
    reg: DynamicRegistry,
    site_obj: dict[str, Any],
    det_bp: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Assemble a clean, zero-DB-jargon Chinese Executive Brief (FBADSMentor REA Law #1)."""
    con = reg.con
    sid = str(site_obj["site_id"])
    buyer_code = str(det_bp.get("primary_buyer_code") or site_obj.get("primary_buyer_code") or "BY").strip()
    buyer_name = str(det_bp.get("primary_buyer_name") or site_obj.get("primary_buyer_name") or "投手").strip()
    site_name = str(site_obj.get("site_display_name") or sid)
    brand = str(site_obj.get("current_brand_name") or "VialCove")
    domain = str(site_obj.get("active_clean_domain") or "")
    site_cap = float(site_obj.get("daily_budget_cap_usd") or 180.0)
    sec_cap = float(site_obj.get("secondary_geo_cap_usd") or 35.0)
    mmdd = today_pt_str()[5:].replace("-", "")

    be_us_site = float(dynamic_breakeven_cpa(reg, "US", sid)["breakeven_cpa_usd"])
    be_us_fleet = float(dynamic_breakeven_cpa(reg, "US", None)["breakeven_cpa_usd"])
    be_pr = float(dynamic_breakeven_cpa(reg, "PR", sid)["breakeven_cpa_usd"])
    eff_target_us = round(max(be_us_site, be_us_fleet) * 0.85, 2)

    geo_wm = _query_split_geo_watermarks(con, sid)
    us_wm, pr_wm = geo_wm["US"], geo_wm["PR"]

    # Active promos on site
    promos_txt = "满 $300 减 $25 · 满 $500 减 $55 · 满 $1000 减 $120（Save Up to $120 on Bulk Kits，严禁写假 30% OFF 或 Free Samples）"
    raw_promos = site_obj.get("active_promos_json")
    if raw_promos:
        try:
            p_obj = json.loads(raw_promos) if isinstance(raw_promos, str) else raw_promos
            if isinstance(p_obj, dict) and p_obj.get("tiers"):
                tiers_str = " / ".join(str(x) for x in p_obj["tiers"])
                promos_txt = f"阶梯满减 {tiers_str}（严禁出现未配置的百分比假折扣或免费小样）"
        except ValueError:
            pass

    # Top in-stock high-demand SKUs
    sku_rank = rank_skus_by_market_demand_and_margin(reg, country_code="US", viewer_role="ADMIN")
    top_skus = [x["sku_code"] for x in (sku_rank.get("recommended_top_skus") or [])[:5]] or ["RT40", "TR30", "NAD100", "GHK50"]
    sku_lines = []
    for x in (sku_rank.get("recommended_top_skus") or [])[:5]:
        sku_lines.append(
            f"{x['sku_code']}（售价 ${x.get('retail_price_usd', 0):g} · 单盒净毛利 ${x.get('net_margin_usd', 0):.1f} · 需求标签: {x.get('heat_label_cn', '主力款')}）"
        )

    # Proven fleet winners & site's own historical seeds
    site_hist_rows = con.execute(
        """
        SELECT store_cr_code, substr(primary_text, 1, 140) AS ptxt, lifecycle_state, cohort_mode
        FROM creatives_vault
        WHERE site_id = ? AND attribution_mode = 'LEGACY_UNBOUND' AND store_cr_code IS NOT NULL
        ORDER BY store_cr_code ASC LIMIT 6
        """,
        (sid,),
    ).fetchall()
    site_seed_lines = [
        f"- 本站历史样本 {r['store_cr_code']}：{r['ptxt']}"
        for r in site_hist_rows
        if r["ptxt"] and not str(r["ptxt"]).startswith("(老站")
    ]

    # Payment gateway pass rate baseline
    ord_gw = con.execute(
        """
        SELECT COUNT(CASE WHEN payment_status='PAID' THEN 1 END) AS paid_n,
               COUNT(*) AS tot_n,
               ROUND(AVG(CASE WHEN payment_status='PAID' THEN gross_paid_usd END), 2) AS avg_aov
        FROM unified_orders
        WHERE is_internal_test = 0
        """
    ).fetchone()
    paid_n_all = int(ord_gw["paid_n"] or 0)
    tot_n_all = int(ord_gw["tot_n"] or 0)
    pass_rate_pct = round(paid_n_all * 100.0 / tot_n_all, 1) if tot_n_all > 0 else 65.0
    fleet_aov = float(ord_gw["avg_aov"] or 310.0)

    # Next available Cxxxx codes hint
    existing_codes = [
        str(r["store_cr_code"])
        for r in con.execute(
            "SELECT store_cr_code FROM creatives_vault WHERE site_id = ? AND store_cr_code LIKE 'C00%' AND attribution_mode != 'LEGACY_UNBOUND'",
            (sid,),
        ).fetchall()
        if r["store_cr_code"]
    ]
    next_idx = len(existing_codes) + 1
    code_slots = [f"C{next_idx + i:04d}" for i in range(3)]

    # Live running ads summary
    live_lines: list[str] = []
    for w in det_bp.get("scale_plus20_winners") or []:
        live_lines.append(
            f"- 【已验证赢家】{w['global_cr_id']}：已花费 ${w['spend_usd']:.2f}，实付 {w['paid_orders_cnt']} 单（单均 ${w.get('realized_cpa_usd')} <= 保本线）"
        )
    for p in det_bp.get("protected_surviving_ads") or []:
        live_lines.append(
            f"- 【48h保护期在跑测试组】{p['global_cr_id']}：当前日预算 ${p['daily_budget_usd']}/天，已花费 ${p['spend_usd']:.2f}（剩余保护时间 {p['hours_left_48h']}h，严禁中途改预算）"
        )
    for s in det_bp.get("pause_immediately_ads") or []:
        live_lines.append(
            f"- 【超标待关停止损】{s['ad_name']}（账户 {s['ad_account_id']}）：已花 ${s['spend_usd']:.2f} · {s['verdict_badge_cn']}"
        )

    brief_md = f"""### 一、站点身份与刚性护栏
- 站点名称：{site_name}（站点编号：{sid}）
- 负责投手：{buyer_name}（投手短码：{buyer_code}，日期后缀：{mmdd}）
- 对客品牌：{brand} | Meta 过审安全域名：{domain}
- 今日站点总日预算硬上限：${site_cap:.2f}/天（所有主力+测试+波多黎各副仓日预算之和严禁超过 ${site_cap:.2f}）
- 波多黎各（PR）引流副仓单日限额：不超过 ${sec_cap:.2f}/天
- 版位与定向铁律：开启斗篷防审，100% 锁死仅移动设备（Mobile Only）+ Facebook & Instagram + 年龄 {site_obj.get('default_age_range') or '30-65+'} 宽放；三四手收银台依赖手机端 Apple Pay 过卡（全盘结账实付率 {pass_rate_pct}%，平均客单价 ${fleet_aov:.0f}）。

### 二、单位经济模型与动态 CPA 比例尺
- 美区（US）保本 CPA 标尺：全盘美区基准保本线 ${be_us_fleet:.2f}（本站历史客单折算保本线 ${be_us_site:.2f}），建议目标 CPA 锚点 ${eff_target_us:.2f}
- 波多黎各（PR）保本 CPA 标尺：${be_pr:.2f}
- 动态 CPA 比例尺（测图与止损铁律）：
  * 美区单组 ABO 日预算锚点 = 0.45x–0.55x 目标 CPA（在 $180 日上限下建议 $35–$40/组/天，保证 48h 跑满 1.0x–1.2x CPA 验证窗）
  * 0.5x CPA 前端体检线 -> 1.0x–1.5x CPA 意向留观线 -> 2.0x CPA 零单硬止损线

### 三、美区（US）与波多黎各（PR）物理拆分的历史真实竞价水位
- 纯美区（US）历史基线：累计花费 ${us_wm['fleet_spend_usd']:.2f} · 千展 CPM ${us_wm['fleet_cpm_usd'] or 115.0} · 外链点击单价 CPC ${us_wm['fleet_cpc_usd'] or 2.85} · 外链点击率 {us_wm['fleet_ctr_pct'] or 2.1}% · 历史出单均价 ${us_wm['fleet_cpa_usd'] or 76.0}
- 纯波多黎各（PR）历史基线：累计花费 ${pr_wm['fleet_spend_usd']:.2f} · 千展 CPM ${pr_wm['fleet_cpm_usd'] or 26.5} · 外链点击单价 CPC ${pr_wm['fleet_cpc_usd'] or 0.72} · 外链点击率 {pr_wm['fleet_ctr_pct'] or 3.1}% · 历史出单均价 ${pr_wm['fleet_cpa_usd'] or 39.8}
（注：PR 流量成本仅为美区约 1/4，混投必然抢光美区预算，必须拆成两个独立 ABO 系列！）

### 四、本站在售高需求×高毛利推荐主推货盘与真实促销
- 推荐优先上图的在售商品代号：{'；'.join(sku_lines)}
- 本站真实生效促销规则：{promos_txt}

### 五、全队已验证冠军母版基因库与本站历史底胚（严禁原图照搬，必须换色调构图脱敏重做）
1. 【全队 S 级冠军母版 #1 · 光辉 A3 配方】：美区实盘 $35.65 CPA（不到保本线 1/3）！核心基因 = 原生网站链接大卡片（Website Link Card） + 深色/冷调实验台 5 瓶真实规格排阵 + 信任词（RESEARCH USE ONLY · >=99% Purity COA · 5-8 Day Express） + 外围文案点明官网明码标价直购（Browse transparent pricing and order directly on our website）。
2. 【全队 S 级冠军母版 #2 · 光辉 新广告001 配方】：美区 $77.42 CPA、波多黎各 $25.46 CPA 连出 3 单！核心基因 = 无菌防护服冷库现货质检打包实景 + COLD STORAGE · REAL STOCK · 5-8 DAY DELIVERY + 原生网站链接大卡片（注意修掉底部小图标 AI 乱码英文）。
3. 【高潜吸塑整盒母版 #3 · 10 支透明吸塑盒 Kit 微距实拍】：美国与 PR 老买家最认的 10-Vial Blister Kit 彩盖实拍母题！必避历史坑点：严禁印 Factory -> Your Business / Custom packaging 等贴牌询盘词，严禁写假 30% OFF，改为站内真实阶梯满减（Save Up to $120 on Bulk Kits）+ Cold-Chain Stock · COA Verified。
{chr(10).join(site_seed_lines)}

### 六、本站当前在跑活户计划与槽位状态
- 是否有已验证达标网站赢家：{'是（可开主力销量仓）' if det_bp.get('has_proven_winner') else '否（当前处于 0 赢家冷启动破冰期，严禁空开主力 CBO，请释放日上限排布美区 ABO 测图系列 + 波多黎各 ABO 引流副仓！）'}
- 当前保护期已占测试槽位：{det_bp.get('occupied_abo_slots', 0)} / {det_bp.get('max_abo_slots', 3)} 组（今日可新建美区测试组槽位：{det_bp.get('freed_abo_slots', 3)} 组，建议探针编号依次使用 {', '.join(code_slots[:max(1, int(det_bp.get('freed_abo_slots', 3)))])}）
- 在跑计划明细：
{chr(10).join(live_lines) if live_lines else '- 当前无在跑活户计划，今日从 0/3 干净槽位正式按新方法论建组起跑。'}
"""
    ctx_meta = {
        "site_id": sid,
        "site_display_name": site_name,
        "buyer_code": buyer_code,
        "buyer_name": buyer_name,
        "brand": brand,
        "domain": domain,
        "mmdd": mmdd,
        "site_cap": site_cap,
        "sec_cap": sec_cap,
        "be_us_fleet": be_us_fleet,
        "be_us_site": be_us_site,
        "be_pr": be_pr,
        "eff_target_us": eff_target_us,
        "top_skus": top_skus,
        "code_slots": code_slots,
        "promos_txt": promos_txt,
    }
    return brief_md, ctx_meta


def build_meta_202611_four_step_sop(
    *,
    buyer_name: str,
    site_display_name: str,
    domain: str,
    age_range: str,
    us_per_set_usd: float,
    pr_budget_usd: float,
    campaigns_summary_cn: str,
) -> list[dict[str, str]]:
    """Return the exact 4-step 2026.11 Meta Ads Manager parameter & hidden-trap checklist (Screenshots 2 & 3)."""
    has_pr = pr_budget_usd > 0
    return [
        {
            "step_no": "①",
            "title_cn": "广告系列层 (Campaign)：选销量，关目录与系列预算",
            "sub_badge_cn": campaigns_summary_cn,
            "body_cn": (
                "点击 **创建 (+ Create)** → 购买类型选 `竞拍 (Auction)` → 广告目标选 `销量 (Sales)`（若弹窗选手动销量广告系列）。"
                "进入设置页后：① `特殊广告类别 (Special Ad Categories)` 保持关闭不选；"
                "② `进阶赋能型目录广告 (Advantage+ catalog ads)` 必须设为 **关闭 (Off)**；"
                "③ 测图与副仓系列的 `赋能型广告系列预算 (Advantage+ campaign budget / CBO)` 设为 **关闭 (Off)**，把预算控制权放到下一层的广告组；"
                "④ `A/B 测试` 保持关闭。"
            ),
        },
        {
            "step_no": "②",
            "title_cn": "广告组层上半区（转化、归因与排期防半夜突击烧光）",
            "sub_badge_cn": "重点核对账户时区，距午夜不足 5 小时切勿立即开跑",
            "body_cn": (
                f"① 转化发生的位置：选 `网站 (Website)`（别误选“网站和店铺”）；"
                f"② 成效目标：选 `转化量最大化 (Maximize number of conversions)`；"
                f"③ 数据集（像素）与转化事件：选本 BM 唯一原生像素，事件选 **`购物 (Purchase)`**；"
                f"④ 单次成效费用目标 (Cost per result goal)：**留空不填**（新像素填控成本上限会直接不出展示）；"
                f"⑤ 归因设置：展开确认是 `点击后 7 天或浏览后 1 天 (7-day click or 1-day view)`；"
                f"⑥ **预算与排期（防半夜突击烧光暗坑！）**：美区组填 **`${us_per_set_usd:g}`**"
                + (f"（波多黎各组填 **`${pr_budget_usd:g}`**）" if has_pr else "")
                + "；看一眼广告户时区！如果当前时间距离该账户时区的 **午夜 `23:59` 不足 5 小时**，不要立即启动，把开始时间设为 **账户时区次日凌晨 `00:05`**，否则系统会在睡前两小时把整日预算硬砸光！"
            ),
        },
        {
            "step_no": "③",
            "title_cn": "广告组层下半区（受众硬边界与手动移动端版位锁死）",
            "sub_badge_cn": "必须点开隐藏菜单关掉 5% 排除版位偷跑开关",
            "body_cn": (
                f"① **受众设置（2026 新版双层受众规则）**：在上方 `受众控制 (Audience controls 硬限制)` 里，地点选 **`美国`**"
                + ("（系列 2 单独选 **`波多黎各`**，切勿同组混选）" if has_pr else "")
                + "，如果出现地点扩展勾选框请取消勾选，语言不限；点击下方的 `进一步限制广告覆盖范围 (Further limit the reach of your ads)` **并取消勾选 `用作建议 (Use as a suggestion)`**，"
                f"将年龄硬锁在 **`{age_range}`**、性别 `全部`、细分定位（兴趣词）**100% 留空不填**！\n"
                "② **版位设置**：切换为 **`手动版位 (Manual placements)`** → 点开 `设备 (Devices)` **只勾 `移动设备 (Mobile)`，取消勾选 `桌面设备 (Desktop)`** → "
                "平台只勾 **`Facebook` 和 `Instagram`**（彻底取消 `Audience Network`、`Messenger`、`Threads`）→ 下方子列表取消勾选 `Facebook Marketplace` → "
                "最后点开底下折叠的 `管理已排除版位 (Manage excluded placements)`，**取消勾选“允许将最多 5% 预算分配给已排除版位”**！"
            ),
        },
        {
            "step_no": "④",
            "title_cn": "广告层 (Ad)：挂原生链接大卡片，彻底关死 AI 自动改图与网站精选",
            "sub_badge_cn": "最致命防封细节：必须进右上角高级预览关掉网站精选，防爬斗篷家居白页穿帮！",
            "body_cn": (
                f"① 公共主页：选干净英文实验室/供应链机构名主页（严禁用个人外文名或键盘乱码主页）；"
                f"② 广告设置：选 `手动上传` → `单图片或视频` → **务必取消勾选下方的 `多广告主广告 (Multi-advertiser ads)`**（2026 默认开启，不关会把你和杂牌塞一起招举报）；"
                f"③ 素材与三槽位文案：传洗好指纹的 `1:1` 或 `4:5` 图，填好正文、**必填粗体标题 (Headline) 与描述 (Description)** 以撑起灰底网站链接大卡片，行动号召选 **`去逛逛 / 立即购买 (Shop Now)`**；"
                f"④ **保命动作（必看 2026 默认增强排雷）**：点开右上角 `查看默认设置 / 高级预览 (Advanced preview)` → `进阶赋能型创意 (Advantage+ creative)`，"
                f"**把 `网站精选 (Website highlights / Ad sources)`、`文本改写`、`文字叠层`、`AI扩图润色`、`自动配乐` 全部关成 Off**（不关 `网站精选` 的话，Meta 会去爬 `{domain}` 的斗篷家居白页，把枕头毛巾链接挂在多肽广告底下当场穿帮！）；"
                f"⑤ 目标网址：在 `网站网址 (Website URL)` 粘贴【生成投放链接】签发的完整 `?cr=C0001&utm_source=...` 链接，同时确保底下的 `网址参数 (URL parameters)` 框**留空**，防止重复拼接弄丢 `cr` 探针！"
            ),
        },
    ]


def _build_fallback_strategic_plan(
    ctx: dict[str, Any],
    det_bp: dict[str, Any],
) -> dict[str, Any]:
    """High-intelligence CPA-ratio fallback plan when external LLM is unreachable or unconfigured."""
    site_cap = float(ctx["site_cap"])
    sec_cap = float(ctx["sec_cap"])
    has_win = bool(det_bp.get("has_proven_winner"))
    prot_usd = float(det_bp.get("protected_abo_running_usd") or 0.0)
    freed_slots = max(0, int(det_bp.get("freed_abo_slots") or 0))
    bcode = ctx["buyer_code"]
    mmdd = ctx["mmdd"]
    sname = ctx["site_display_name"].split("·")[0].strip()
    skus = ctx["top_skus"][:4]
    sku_slash = " / ".join(skus)
    codes = ctx["code_slots"]

    main_cbo_usd = float(det_bp.get("main_cbo_70pct_usd") or 0.0) if has_win else 0.0
    rem = max(0.0, site_cap - main_cbo_usd - prot_usd)

    pr_usd = 0.0
    if not has_win and site_cap >= 120.0 and sec_cap >= 20.0 and rem >= 90.0:
        pr_usd = float(min(30.0, sec_cap, math.floor(rem * 0.22)))
        if pr_usd < 20.0:
            pr_usd = 0.0

    avail_us = max(0.0, rem - pr_usd)
    us_per_set = 0.0
    us_sets_cnt = freed_slots
    if us_sets_cnt > 0 and avail_us >= 10.0:
        # Target ~80-85% utilization on cold start (e.g. $40 x 3 + $30 PR = $150 on $180 cap)
        target_pool = min(avail_us, site_cap * 0.68) if not has_win else avail_us
        raw_per = math.floor(target_pool / us_sets_cnt / 5.0) * 5.0
        if raw_per < 10.0:
            raw_per = math.floor(avail_us / us_sets_cnt)
        us_per_set = float(max(5.0, min(45.0, raw_per)))
        while us_sets_cnt > 0 and (us_sets_cnt * us_per_set + pr_usd + main_cbo_usd + prot_usd) > site_cap:
            us_sets_cnt -= 1

    us_series = f"{bcode}_US_ABO_Launch_{mmdd}"
    pr_series = f"{bcode}_PR_ABO_Launch_{mmdd}"
    motifs = [
        (
            f"{sname} {codes[0]}：深色实验台 5 瓶规格排阵图（脱敏重做冠军 A3 配方）",
            f"瓶贴印 `{sku_slash}` 本站在售真实规格，顶挂 `RESEARCH USE ONLY`、`>=99% Purity COA`、`5-8 Day Express`；外围文案写明 `Browse transparent pricing and order directly on our website`，必填粗体标题撑起网站链接大卡片",
        ),
        (
            f"{sname} {codes[1]}：10 支彩盖透明吸塑整盒 Kit 微距实拍图",
            f"正中摆放 `{skus[0]} + {skus[1] if len(skus) > 1 else 'TR30'}` 十支装透明吸塑托盘；严禁出现 `Custom packaging / wholesale inquiries` 询盘词与假折扣，挂本站真实满减 `Save Up to $120 on Bulk Kits` 与 `Cold-Chain Stock · COA Verified` 徽章",
        ),
        (
            f"{sname} {codes[2]}：无菌防护服冷库现货质检打包图（脱敏重做 新广告001 配方）",
            "换色调与构图视角防跨站撞指纹，突出 `COLD STORAGE · REAL STOCK · 5-8 DAY DELIVERY` 与批次 HPLC 检测背书，仔细检查修掉底部小图标 AI 乱码英文，挂原生网站链接大卡片",
        ),
    ]

    rows: list[dict[str, Any]] = []
    for i in range(us_sets_cnt):
        m_lbl, m_req = motifs[i % len(motifs)]
        c_tok = codes[i] if i < len(codes) else f"C000{i+1}"
        rows.append(
            {
                "series_and_budget_type": f"系列 1: {us_series}（关 CBO，开 ABO）",
                "adset_standard_name": f"{bcode}_US_ABO_{c_tok}_LinkCard_{mmdd}",
                "daily_budget_usd": us_per_set,
                "country_code": "US",
                "target_geo_cn": "仅美国 (US)",
                "creative_and_probe_cn": m_lbl,
                "visual_and_copy_mandate_cn": m_req,
            }
        )
    if pr_usd > 0 and us_sets_cnt > 0:
        reuse_code = codes[min(1, us_sets_cnt - 1)]
        rows.append(
            {
                "series_and_budget_type": f"系列 2: {pr_series}（关 CBO，开 ABO）",
                "adset_standard_name": f"{bcode}_PR_ABO_{reuse_code}_LinkCard_{mmdd}",
                "daily_budget_usd": pr_usd,
                "country_code": "PR",
                "target_geo_cn": "仅波多黎各 (PR)",
                "creative_and_probe_cn": f"直接复用 {sname} {reuse_code} 同一条探针链接",
                "visual_and_copy_mandate_cn": f"同一站点同素材共用一条 `?cr={reuse_code}` 链接，靠后面的 `utm_campaign` 与 `utm_content` 自动隔离美区和 PR 访客画像与成交归因",
            }
        )

    tot_usd = round(main_cbo_usd + prot_usd + us_sets_cnt * us_per_set + pr_usd, 2)
    return {
        "headline_summary_cn": (
            f"冷启动破冰期不开主力 CBO（$0），动用 ${tot_usd:g}/${site_cap:g} 排布 "
            + (f"2 个 ABO 系列：美区 {us_sets_cnt} 组 × ${us_per_set:g} 打穿高 CPM 直购池 + 波多黎各 1 组 × ${pr_usd:g} 低成本破冰喂像素" if pr_usd > 0 else f"1 个美区 ABO 系列：{us_sets_cnt} 组 × ${us_per_set:g} 独立测款")
            if not has_win
            else f"主力赢家仓 ${main_cbo_usd:g}/天稳产放量 + 独立 ABO 测图仓 {us_sets_cnt} 组 × ${us_per_set:g}/天持续补血（合计 ${tot_usd:g}/${site_cap:g}）"
        ),
        "dual_layer_rationale_cn": (
            f"【底层竞价与像素逻辑】：纯美区直购高净值人群千展成本（CPM）高达 $100–$165，若沿用 $20 碎预算每天仅能买到零星点击，永远卡在学习期外；按动态 CPA 比例尺（约 0.4x–0.5x 目标 CPA）赋予美区每组 ${us_per_set:g}/天，确保 48 小时跑够完整转化验证样本，且严格 1 组 1 图杜绝多臂老虎机偏心。"
            + (f" 同时波多黎各 CPM 仅为美区 1/4，单独拆分系列 2 投入 ${pr_usd:g}/天（严禁与美区混投防抢预算），用低单价转化信号加速喂热本站像素。" if pr_usd > 0 else "")
            + "\n【风控与止损标尺】：新组开启后前 24h 锁手严禁看高 CPM 乱关组；花满 0.5x 目标 CPA 核查点击与进站率，花满 1.0x–1.5x 目标 CPA 无加购/结账/询盘再果断止损腾槽。"
        ),
        "main_cbo_usd": main_cbo_usd,
        "adset_rows": rows,
    }


def _enforce_hard_budget_cage(
    raw_plan: dict[str, Any],
    *,
    ctx: dict[str, Any],
    det_bp: dict[str, Any],
    engine_mode: str,
    model_used: str,
) -> dict[str, Any]:
    """Enforce unbreakable budget cap (`<= daily_budget_cap_usd`), no-winner `$0` CBO rule, and complete SOP fields."""
    site_cap = float(ctx["site_cap"])
    sec_cap = float(ctx["sec_cap"])
    has_win = bool(det_bp.get("has_proven_winner"))
    prot_usd = round(float(det_bp.get("protected_abo_running_usd") or 0.0), 2)

    main_cbo = round(max(0.0, float(raw_plan.get("main_cbo_usd") or 0.0)), 2) if has_win else 0.0
    if main_cbo + prot_usd > site_cap:
        main_cbo = round(max(0.0, site_cap - prot_usd), 2)

    raw_rows = raw_plan.get("adset_rows")
    if not isinstance(raw_rows, list):
        raw_rows = []

    clean_rows: list[dict[str, Any]] = []
    for idx, r in enumerate(raw_rows[:6]):
        if not isinstance(r, dict):
            continue
        cc = str(r.get("country_code") or ("PR" if "PR" in str(r.get("target_geo_cn") or "").upper() or "波多黎各" in str(r.get("target_geo_cn") or "") else "US")).strip().upper()
        cc = "PR" if cc == "PR" else "US"
        bgt = round(max(0.0, float(r.get("daily_budget_usd") or 0.0)), 2)
        if cc == "PR" and sec_cap > 0:
            bgt = min(bgt, sec_cap)
        if bgt <= 0:
            continue
        clean_rows.append(
            {
                "series_and_budget_type": str(r.get("series_and_budget_type") or f"系列 {1 if cc == 'US' else 2}: {ctx['buyer_code']}_{cc}_ABO_Launch_{ctx['mmdd']}（关 CBO，开 ABO）").strip(),
                "adset_standard_name": str(r.get("adset_standard_name") or f"{ctx['buyer_code']}_{cc}_ABO_C000{idx+1}_LinkCard_{ctx['mmdd']}").strip(),
                "daily_budget_usd": bgt,
                "country_code": cc,
                "target_geo_cn": str(r.get("target_geo_cn") or ("仅波多黎各 (PR)" if cc == "PR" else "仅美国 (US)")).strip(),
                "creative_and_probe_cn": str(
                    r.get("creative_and_probe_cn")
                    or r.get("creative_and_probe_label")
                    or r.get("creative_label")
                    or f"{ctx['site_display_name'].split('·')[0].strip()} · 探针 C000{idx+1}"
                ).strip(),
                "visual_and_copy_mandate_cn": str(r.get("visual_and_copy_mandate_cn") or r.get("visual_and_copy_mandate") or "").strip(),
            }
        )

    avail_new = round(max(0.0, site_cap - main_cbo - prot_usd), 2)
    sum_new = round(sum(x["daily_budget_usd"] for x in clean_rows), 2)
    if sum_new > avail_new and sum_new > 0:
        ratio = avail_new / sum_new
        for x in clean_rows:
            x["daily_budget_usd"] = float(max(0.0, math.floor(x["daily_budget_usd"] * ratio)))
        clean_rows = [x for x in clean_rows if x["daily_budget_usd"] >= 5.0]

    us_rows = [x for x in clean_rows if x["country_code"] == "US"]
    pr_rows = [x for x in clean_rows if x["country_code"] == "PR"]
    new_us_total = round(sum(x["daily_budget_usd"] for x in us_rows), 2)
    pr_total = round(sum(x["daily_budget_usd"] for x in pr_rows), 2)
    us_per_set = round(us_rows[0]["daily_budget_usd"], 2) if us_rows else float(det_bp.get("per_abo_adset_budget_usd") or 35.0)
    total_rec = round(main_cbo + prot_usd + new_us_total + pr_total, 2)

    distinct_series = list(dict.fromkeys(x["series_and_budget_type"].split("（")[0].strip() for x in clean_rows))
    camp_cnt = (1 if main_cbo > 0 else 0) + max(len(distinct_series), (1 if us_rows else 0) + (1 if pr_rows else 0))
    camp_summary = (
        f"共新建 {len(distinct_series)} 个系列（{'1 个美区、1 个波多黎各，切勿混建' if (us_rows and pr_rows) else '纯美区独立 ABO 测图'}）"
        if distinct_series
        else "保持在跑保护期系列稳定，不乱改结构"
    )

    four_step_sop = build_meta_202611_four_step_sop(
        buyer_name=ctx["buyer_name"],
        site_display_name=ctx["site_display_name"],
        domain=ctx["domain"],
        age_range=str(det_bp.get("default_age_range") or "30-65+"),
        us_per_set_usd=us_per_set,
        pr_budget_usd=pr_total,
        campaigns_summary_cn=camp_summary,
    )

    return {
        "engine_mode": engine_mode,
        "model_used": model_used,
        "generated_at": utc_now_iso(),
        "headline_summary_cn": str(raw_plan.get("headline_summary_cn") or "").strip(),
        "dual_layer_rationale_cn": str(raw_plan.get("dual_layer_rationale_cn") or "").strip(),
        "main_cbo_usd": main_cbo,
        "protected_abo_running_usd": prot_usd,
        "new_us_abo_total_usd": new_us_total,
        "feeder_pr_abo_usd": pr_total,
        "per_us_adset_budget_usd": us_per_set,
        "us_new_adsets_cnt": len(us_rows),
        "pr_adsets_cnt": len(pr_rows),
        "campaigns_total_cnt": camp_cnt,
        "recommended_total_usd": total_rec,
        "daily_budget_cap_usd": site_cap,
        "unallocated_buffer_usd": round(max(0.0, site_cap - total_rec), 2),
        "adset_rows": clean_rows,
        "four_step_meta_sop": four_step_sop,
    }


def generate_ai_site_battle_plan(
    settings: AppSettings,
    con: sqlite3.Connection,
    site_id: str,
    *,
    det_bp: dict[str, Any] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Generate (or return up-to-date cached) Pro-level AI Chief Strategist Daily Battle Plan for `site_id`."""
    reg = DynamicRegistry(con)
    site_obj = reg.get_site(site_id)
    if not site_obj:
        raise ValueError(f"未知站点: {site_id}")

    if det_bp is None:
        from ..engines.horse_race_engine import build_site_1600_battle_blueprints

        bps = build_site_1600_battle_blueprints(reg, [site_id], viewer_role="ADMIN", _skip_ai_overlay=True)
        if not bps:
            raise ValueError(f"站点 {site_id} 当前不可操作或未启用")
        det_bp = bps[0]

    today_pt = today_pt_str()
    sig = compute_battle_plan_signature(con, site_id, det_bp)

    if not force:
        cached = con.execute(
            "SELECT plan_json, data_signature, engine_mode FROM site_ai_battle_plans WHERE site_id = ? AND settlement_date_pt = ?",
            (site_id, today_pt),
        ).fetchone()
        if cached and cached["data_signature"] == sig and cached["engine_mode"] == "GEMINI_PRO_CHIEF_STRATEGIST":
            try:
                return json.loads(cached["plan_json"])
            except ValueError:
                pass

    brief_md, ctx = _build_clean_chinese_site_brief(reg, site_obj, det_bp)
    router = LLMRouter(settings)
    st = router.public_status()

    ai_raw: dict[str, Any] | None = None
    engine_mode = "BASELINE_CPA_RATIO_FALLBACK"
    model_used = "local-cpa-ratio"

    if st["active"]:
        user_prompt = f"""请仔细研读以下《{ctx['site_display_name']} 实时经营与竞价真账简报》，以首席投放操盘官身份拍板该站点今日的预算分配、系列/广告组排布及每组挂载的具体图文改款要求：

{brief_md}

请严格按以下 JSON 结构输出（不要包含多余包裹说明）：
{{
  "headline_summary_cn": "一句话拍板今日总预算、系列结构与各组金额（必须点明为什么这样分仓，金额之和不超过 ${ctx['site_cap']:.0f}）",
  "dual_layer_rationale_cn": "分两段写透：①【底层竞价与像素逻辑】：结合纯美区 vs 波多黎各真实 CPM/CPC 价差、动态 CPA 比例尺与 Andromeda 1组1图机制，讲透今日为何定这个单组预算及为何拆/不拆 PR 副仓；②【风控与止损标尺】：写清首日锁手纪律及 0.5x / 1.0x-1.5x / 2.0x 目标 CPA 观察止损节点。",
  "main_cbo_usd": {0 if not det_bp.get('has_proven_winner') else det_bp.get('main_cbo_70pct_usd', 0)},
  "adset_rows": [
    {{
      "series_and_budget_type": "如 系列 1: {ctx['buyer_code']}_US_ABO_Launch_{ctx['mmdd']}（关 CBO，开 ABO）",
      "adset_standard_name": "如 {ctx['buyer_code']}_US_ABO_{ctx['code_slots'][0]}_LinkCard_{ctx['mmdd']}",
      "daily_budget_usd": 40.0,
      "country_code": "US",
      "target_geo_cn": "仅美国 (US)",
      "creative_and_probe_cn": "写明站点名 + 探针编号（如 {ctx['code_slots'][0]}）+ 对应脱敏复刻或改造的具体母版主题（若是系列 2 波多黎各副仓，明确写『直接复用本站 C000x 同一条探针链接』）",
      "visual_and_copy_mandate_cn": "极具体可执行的画面与文案要求（1组只放1条广告）：必须点明瓶贴印哪几个本站在售真实 SKU 代号、顶部/角落挂什么信任词（RESEARCH USE ONLY / >=99% Purity COA / 5-8 Day Express）、删掉哪些违规/询盘词、挂什么真实阶梯满减（严禁假折扣）以及英文直购文案关键句"
    }}
  ]
}}"""
        ai_raw = router.generate_json(
            user_prompt,
            system_prompt=CHIEF_STRATEGIST_SYSTEM_PROMPT,
            use_pro=True,
            reasoning_effort=None,
        )
        if ai_raw and isinstance(ai_raw.get("adset_rows"), list) and len(ai_raw["adset_rows"]) > 0:
            engine_mode = "GEMINI_PRO_CHIEF_STRATEGIST"
            model_used = str(st.get("pro_model") or st.get("model") or "gemini-4-carbon")
        else:
            # Fast fallback at low effort if medium effort ever hits transient network hiccup
            ai_raw = router.generate_json(
                user_prompt,
                system_prompt=CHIEF_STRATEGIST_SYSTEM_PROMPT,
                use_pro=True,
                reasoning_effort="low",
            )
            if ai_raw and isinstance(ai_raw.get("adset_rows"), list) and len(ai_raw["adset_rows"]) > 0:
                engine_mode = "GEMINI_PRO_CHIEF_STRATEGIST"
                model_used = str(st.get("pro_model") or st.get("model") or "gemini-4-carbon")

    if not ai_raw or not isinstance(ai_raw.get("adset_rows"), list):
        ai_raw = _build_fallback_strategic_plan(ctx, det_bp)

    final_plan = _enforce_hard_budget_cage(
        ai_raw,
        ctx=ctx,
        det_bp=det_bp,
        engine_mode=engine_mode,
        model_used=model_used,
    )
    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO site_ai_battle_plans (
            site_id, settlement_date_pt, data_signature, model_used, engine_mode,
            executive_brief_md, plan_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(site_id, settlement_date_pt) DO UPDATE SET
            data_signature = excluded.data_signature,
            model_used = excluded.model_used,
            engine_mode = excluded.engine_mode,
            executive_brief_md = excluded.executive_brief_md,
            plan_json = excluded.plan_json,
            updated_at = excluded.updated_at
        """,
        (
            site_id,
            today_pt,
            sig,
            model_used,
            engine_mode,
            brief_md,
            json.dumps(final_plan, ensure_ascii=False),
            now,
            now,
        ),
    )
    con.commit()
    return final_plan


def overlay_cached_ai_plan_onto_blueprint(
    reg: DynamicRegistry,
    bp: dict[str, Any],
) -> dict[str, Any]:
    """Overlay persisted AI Chief Strategist plan (if present & signature-fresh) onto `bp`, or attach clean SOP metadata."""
    con = reg.con
    sid = str(bp["site_id"])
    today_pt = today_pt_str()

    plan_obj: dict[str, Any] | None = None
    try:
        row = con.execute(
            "SELECT plan_json, data_signature, engine_mode FROM site_ai_battle_plans WHERE site_id = ? AND settlement_date_pt = ?",
            (sid, today_pt),
        ).fetchone()
        if row and row["plan_json"]:
            cur_sig = compute_battle_plan_signature(con, sid, bp)
            loaded = json.loads(row["plan_json"])
            if isinstance(loaded, dict) and row["data_signature"] == cur_sig:
                plan_obj = loaded
    except (sqlite3.Error, ValueError):
        plan_obj = None

    if plan_obj and plan_obj.get("engine_mode") == "GEMINI_PRO_CHIEF_STRATEGIST":
        site_cap = float(bp["daily_budget_cap_usd"])
        main_cbo = round(float(plan_obj.get("main_cbo_usd") or 0.0), 2) if bp.get("has_proven_winner") else 0.0
        prot_abo = round(float(bp.get("protected_abo_running_usd") or 0.0), 2)
        new_us = round(float(plan_obj.get("new_us_abo_total_usd") or 0.0), 2)
        pr_bgt = round(float(plan_obj.get("feeder_pr_abo_usd") or 0.0), 2)

        # Guarantee strict cent-level invariant even if protected_abo changed slightly
        if round(main_cbo + prot_abo + new_us + pr_bgt, 2) <= site_cap + 1e-6:
            tot = round(main_cbo + prot_abo + new_us + pr_bgt, 2)
            bp["main_cbo_70pct_usd"] = main_cbo
            bp["new_abo_total_usd"] = new_us
            bp["feeder_pr_abo_usd"] = pr_bgt
            bp["test_abo_30pct_usd"] = round(prot_abo + new_us, 2)
            bp["recommended_total_usd"] = tot
            bp["unallocated_buffer_usd"] = round(max(0.0, site_cap - tot), 2)
            if plan_obj.get("per_us_adset_budget_usd"):
                bp["per_abo_adset_budget_usd"] = float(plan_obj["per_us_adset_budget_usd"])
            if plan_obj.get("us_new_adsets_cnt") is not None:
                bp["new_abo_adsets_to_create"] = int(plan_obj["us_new_adsets_cnt"])
                bp["new_ads_to_create"] = int(plan_obj["us_new_adsets_cnt"]) + int(plan_obj.get("pr_adsets_cnt") or 0)
            bp["pr_campaigns_cnt"] = 1 if pr_bgt > 0 else 0
            bp["campaigns_total_cnt"] = int(plan_obj.get("campaigns_total_cnt") or bp.get("campaigns_total_cnt") or 2)
            if plan_obj.get("headline_summary_cn"):
                bp["structure_mode_cn"] = plan_obj["headline_summary_cn"]
                bp["cbo_vs_abo_answer_cn"] = plan_obj["headline_summary_cn"]
            if plan_obj.get("dual_layer_rationale_cn"):
                bp["structure_decision_reason_cn"] = plan_obj["dual_layer_rationale_cn"]
                bp["abo_budget_basis_cn"] = f"AI 首席操盘官拍板（{plan_obj.get('model_used')} 深度推演 · 已过日上限硬校验）"
        bp["buckets"] = [
            {
                "bucket": "PRIMARY_US_CBO",
                "label": "1. 主力赢家系列（仅放跑赢保本线的网站验证赢家）",
                "current_usd": 0,
                "recommended_usd": bp["main_cbo_70pct_usd"],
                "rule_note": "有达标网站赢家时稳产扩量（单次<=20%）；无赢家时严格锁 $0 不空开 CBO",
            },
            {
                "bucket": "TEST_US_ABO",
                "label": f"2. 美区新图赛马 ABO 系列（1组=1图 · ${bp['per_abo_adset_budget_usd']:g}/组）",
                "current_usd": bp["protected_abo_running_usd"],
                "recommended_usd": round(float(bp["protected_abo_running_usd"]) + float(bp["new_abo_total_usd"]), 2),
                "rule_note": f"AI 首席操盘官拍板：在跑保护期 ${bp['protected_abo_running_usd']:g} + 今日新建 {bp['new_abo_adsets_to_create']} 组（合计 ${bp['new_abo_total_usd']:g}）",
            },
        ] + (
            [
                {
                    "bucket": "FEEDER_PR_ABO",
                    "label": "3. 波多黎各（PR）独立 ABO 引流副仓",
                    "current_usd": 0,
                    "recommended_usd": bp["feeder_pr_abo_usd"],
                    "rule_note": f"单独建系列仅投波多黎各（${bp['feeder_pr_abo_usd']:g}/天），复用同站探针链低成本喂热像素",
                }
            ]
            if float(bp["feeder_pr_abo_usd"] or 0) > 0
            else []
        )
        bp["ai_battle_plan"] = plan_obj
    else:
        # Attach clean 4-step SOP & template table without altering offline deterministic unit-test numbers
        site_obj = reg.get_site(sid) or bp
        _, ctx = _build_clean_chinese_site_brief(reg, site_obj, bp)
        tpl = _enforce_hard_budget_cage(
            _build_fallback_strategic_plan(ctx, bp),
            ctx=ctx,
            det_bp=bp,
            engine_mode="OFFLINE_TEMPLATE_PREVIEW",
            model_used="offline-preview",
        )
        bp["ai_battle_plan"] = tpl

    return bp
