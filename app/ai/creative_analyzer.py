"""Decoupled Standalone Creative Analysis & Optimization Lab (`app/ai/creative_analyzer.py`).
Welded directly onto `intel_creatives` (Top 3 Peer Benchmarks Side-by-Side) & `creatives_vault` (`lab_analysis_id` -> `spawned_global_cr_id` Closed Loop):
- 100% decoupled from `pre_launch_gate.py`: NEVER consumes exploration quota, NEVER forces store link issuance.
- Queries Top 3 longest-running `intel_creatives WHERE archived = 0` in the matching category/SKU, returning
  `peer_benchmarks` (`media_url`, `max_running_days`, `funnel_badge`, `ad_text`, `headline`) + structured
  `keep_good_points` (`🟢做对了保留`), `must_fix_points` (`🔴做错了必改`), and `ai_image_edit_prompt` (`🪄AI改图Prompt`).
- Returns `lab_analysis_id` in `prefill_for_link_page` so buyers issue store tracking links with ZERO file re-upload,
  and automatically links back `spawned_global_cr_id` + live horse-race outcome in `list_creative_lab_history()`.
"""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.evidence_builder import (
    build_cited_ads,
    build_cited_orders,
    build_cited_visitors,
    make_evidence_trace,
    scrub_evidence_for_role,
)
from ..engines.horse_race_engine import infer_l1_and_l2b_features
from ..engines.sku_market_demand import rank_skus_by_market_demand_and_margin
from ..settings import AppSettings
from ..utils.image_hash import (
    compute_bytes_md5_and_phash,
    extract_embedded_text,
    validate_raster_image_upload,
)
from .compliance_scanner import (
    DUAL_COPY_PROHIBITION_PROMPT_CN,
    collect_all_site_domains,
    sanitize_ad_copy_prohibitions,
    sanitize_copy_dict_prohibitions,
    scan_deterministic_compliance_and_duplicates,
)
from .prompt_guardrails import (
    GUARD_EPISTEMIC_HONESTY_CN,
    GUARD_PEPTIDE_AD_COMPLIANCE_CN,
    GUARD_PLAIN_CHINESE_CN,
    build_role_finance_guard,
)
from .copy_diversifier import (
    ANGLE_BY_CODE,
    audit_generated_copies_for_homogenization,
    build_anti_homogenization_prompt_block,
    build_diverse_fallback_prescriptions,
    build_targeted_dedup_rewrite_prompt,
    collect_recent_copy_memory,
    select_diverse_angle_trio,
)
from .llm_router import LLMRouter, scrub_pii_payload
from .memory_vault import build_domain_rules_prompt_block, build_personal_memory_prompt_block


def _infer_draft_l1_tags(combined_text: str, top_sku_codes: list[str]) -> dict[str, Any]:
    low = (combined_text or "").lower()
    l1_features = infer_l1_and_l2b_features(combined_text or "", "")

    if re.search(r"coa|99%|hplc|cold|冷链|纯度", low):
        hook_tag = "冷链纯度"
    elif re.search(r"ship|dispatch|5-8\s*day|fast|warehouse|发货", low):
        hook_tag = "发货速度"
    elif re.search(r"tier|wholesale|bulk|save|阶梯", low):
        hook_tag = "价格阶梯"
    elif re.search(r"stock|restock|inventory|现货", low):
        hook_tag = "现货库存"
    else:
        hook_tag = "工厂源头"

    if re.search(r"coa|99%|hplc|purity|纯度", low):
        selling_point_tag = "纯度"
    elif re.search(r"cold|lyophilized|冷链", low):
        selling_point_tag = "冷链"
    elif re.search(r"discreet|privacy|隐私", low):
        selling_point_tag = "隐私包装"
    elif re.search(r"tier|save|wholesale|price|性价比", low):
        selling_point_tag = "性价比"
    else:
        selling_point_tag = "信任"

    return {
        "concept_id": l1_features["concept_id"],
        "l1_product_line": l1_features["l1_product_line"],
        "l1_offer_structure": l1_features["l1_offer_structure"],
        "l1_target_tier": l1_features["l1_target_tier"],
        "hook_tag": hook_tag,
        "format_tag": "单图",
        "selling_point_tag": selling_point_tag,
        "featured_skus": top_sku_codes[:3] or ["RT40", "TR30"],
    }


def _query_selected_favorite_benchmarks(
    con: sqlite3.Connection,
    *,
    site_id: str | None = None,
    selected_folder_name: str | None = None,
    selected_intel_ids: list[int | str] | None = None,
) -> list[dict[str, Any]]:
    """Fetch ONLY user-selected starred favorites strictly isolated to `site_id` (`site_adlib_favorites`).
    V4 On-Demand Paradigm (Section 2.4): NEVER auto-fetches unrequested peer ads when no folder or IDs are specified!
    """
    folder_clean = str(selected_folder_name or "").strip()
    ids_raw = [str(x).strip() for x in (selected_intel_ids or []) if str(x).strip()]
    if not folder_clean and not ids_raw:
        return []

    eff_scope = str(site_id or "__ADMIN__").strip() or "__ADMIN__"
    rows = [
        dict(r)
        for r in con.execute(
            """
            SELECT ic.id, ic.ext_ad_id, ic.page_name, ic.landing_domain, ic.headline, ic.ad_text, ic.cta,
                   ic.max_running_days, ic.collation_count, ic.visual_category, ic.funnel_type,
                   ic.funnel_badge, ic.funnel_summary, ic.hook_angle, ic.sku_match_plan, ic.adaptation_guide,
                   ic.funnel_intel_json,
                   sf.folder_name AS fav_folder, sf.learning_status AS learning_status
            FROM site_adlib_favorites sf
            JOIN intel_creatives ic ON ic.id = sf.intel_id
            WHERE sf.site_id = ? AND sf.starred = 1 AND ic.archived = 0
            ORDER BY ic.max_running_days DESC, ic.collation_count DESC, ic.id DESC
            LIMIT 120
            """,
            (eff_scope,),
        ).fetchall()
    ]
    if not rows:
        return []

    id_set = set(ids_raw)
    selected: list[dict[str, Any]] = []
    for r in rows:
        iid_str = str(r["id"])
        ext_str = str(r.get("ext_ad_id") or "").strip()
        fav_folder = str(r.get("fav_folder") or "默认收藏").strip() or "默认收藏"

        hit_by_id = bool(id_set and (iid_str in id_set or (ext_str and ext_str in id_set)))
        hit_by_folder = bool(folder_clean and (folder_clean in ("__ALL__", "全部收藏") or fav_folder == folder_clean))
        if id_set and folder_clean:
            if not (hit_by_id or hit_by_folder):
                continue
        elif id_set:
            if not hit_by_id:
                continue
        elif folder_clean:
            if not hit_by_folder:
                continue
        selected.append({**r, "_fav_folder": fav_folder})

    def _clean_prefix(s: str) -> str:
        return re.sub(r"^[🔗🎯💰🎨\s]*(?:变现链路与落地页穿透|过审巧思与吸睛钩子|对标我方货盘落地打法|美工/投手执行指令)\s*[：:]\s*", "", str(s or "").strip())

    out: list[dict[str, Any]] = []
    for r in selected[:6]:
        iid = int(r["id"])
        out.append(
            {
                "intel_id": iid,
                "ext_ad_id": str(r.get("ext_ad_id") or f"intel_{iid}"),
                "page_name": str(r.get("page_name") or "海外同行主页"),
                "landing_domain": str(r.get("landing_domain") or ""),
                "folder": r.get("_fav_folder") or "默认收藏",
                "learning_status": str(r.get("learning_status") or "NONE"),
                "media_url": f"/api/media/peer-benchmark/{iid}",
                "max_running_days": int(r.get("max_running_days") or 0),
                "collation_count": int(r.get("collation_count") or 1),
                "visual_category": str(r.get("visual_category") or "西林瓶与整盒Kit实拍"),
                "funnel_type": str(r.get("funnel_type") or "STOREFRONT_LP"),
                "funnel_badge": str(r.get("funnel_badge") or "独立站直购"),
                "funnel_summary": _clean_prefix(str(r.get("funnel_summary") or "官网目录承接直购")),
                "hook_angle": _clean_prefix(str(r.get("hook_angle") or "")),
                "headline": str(r.get("headline") or ""),
                "ad_text": str(r.get("ad_text") or "")[:360],
                "sku_match_plan": _clean_prefix(str(r.get("sku_match_plan") or "")),
                "adaptation_guide": _clean_prefix(str(r.get("adaptation_guide") or "")),
            }
        )
    return out


def _build_structured_comparison_directives(
    *,
    brand: str,
    top_sku_codes: list[str],
    peer_benchmarks: list[dict[str, Any]],
    has_coa: bool,
    has_direct_buy: bool,
    has_three_slots: bool,
    violations: list[dict[str, str]],
    duplicates: list[dict[str, Any]],
) -> tuple[list[str], list[str], str]:
    """Generate deterministic `🟢什么元素是对的`, `🔴什么元素是错的&怎么改`, and `🪄AI改图提示词` anchored to Top 3 peer benchmarks."""
    sku_str = ", ".join(top_sku_codes[:3]) if top_sku_codes else "RT40, TR30, NAD100"
    lead_peer = peer_benchmarks[0] if peer_benchmarks else None
    peer_ref = (
        f"同行『{lead_peer['page_name']}』（已连续在投 {lead_peer['max_running_days']} 天）"
        if lead_peer
        else "同行百天长寿西林瓶广告"
    )

    keep_good: list[str] = []
    must_fix: list[str] = []

    if has_coa:
        keep_good.append(f"包含了 >=99% HPLC / COA 纯度检测元素，与{peer_ref}的信任打法一致，保留")
    if has_direct_buy:
        keep_good.append("文案已写明整盒规格与官网直购/阶梯价信息，能筛掉只看不买的白嫖点击，保留")
    if has_three_slots:
        keep_good.append("主文案、标题、副标题三栏均已填全，手机端展示完整，保留")
    if not violations and not duplicates:
        keep_good.append("未触发针管/药名违规词，且未与库内历史废图撞脸，安全底线合格")
    if not keep_good:
        keep_good.append(f"产品方向对准本站在售核心款（{sku_str}），主体品类正确")

    hard_vs = [v for v in violations if v.get("severity") == "必改红线"]
    soft_vs = [v for v in violations if v.get("severity") != "必改红线"]
    for v in hard_vs[:4]:
        must_fix.append(f"【违规必改】出现「{v['match']}」（{v['reason']}）→ 直接删掉或换成规范表达")
    for v in soft_vs[:2]:
        must_fix.append(f"【文案参考】出现「{v['match']}」（{v['reason']}）→ 如非免责声明可酌情微调")
    for dup in duplicates[:1]:
        must_fix.append(f"【撞图必改】与库内 {dup['matched_global_cr_id']} 相似度 {dup['similarity_pct']}% → 用下方 AI 改图指令更换台面背景、俯拍角度与光线")
    if not has_coa:
        must_fix.append(f"【缺信任角标】{peer_ref}都在画面角落放了纯度验证 → 在右下角补一个干净的『>=99% HPLC COA Verified』角标")
    if not has_direct_buy:
        must_fix.append("【缺规格价格锚点】未标明 10 支整盒与起售价 → 瓶身/文案补上『10 Vials / Kit』与站内真实起售价，避免进站后嫌贵秒退")
    if not has_three_slots:
        must_fix.append("【卡片槽位残缺】标题或副标题为空 → 直接一键选用下方生成的三槽位现成文案补齐")
    if not must_fix:
        must_fix.append(f"【构图精修】参照{peer_ref}把西林瓶与 10 支吸塑盒放大到占画面 60% 以上，去掉杂乱小字和无关背景")

    ai_edit_prompt = (
        f"【方式A：把原图传给 ChatGPT / Gemini 改图（保持 1:1 高转化商业广告海报构图）】\n"
        f"请保持 1:1 正方形 (1024x1024) 商业信息流广告海报质感：\n"
        f"1) 顶部保留/强化 '{brand} PEPTIDES' 分子标识与醒目无衬线英文主标题（如 'FACTORY-DIRECT PEPTIDE SUPPLY' 或 'US COLD-CHAIN STOCK READY'）及站内真实优惠角标（严禁虚构不存在的折扣或 Free Samples）；\n"
        f"2) 中景更换光影色调与景深环境（如深海蓝现代生科基地 / 日光蓝天洁净厂区 / 冰蓝冷链恒温仓 / 阳光玻璃分析实验室，防跨站撞脸）；\n"
        f"3) 前景展示透明玻璃冻干西林瓶（底部 1/3 清晰可见白色冻干粉饼）或 10 支装透明吸塑内托，瓶贴仅印 3 行极简清晰粗体字：'{brand}' + 本站真实代号（{sku_str}，每瓶代号不重复）+ 毫克规格，严禁印处方药全称或挤成乱码的微缩长句；\n"
        f"4) 底部保留干净的四宫格信任图标栏（'99%+ Batch COA | Cold-Chain Stock | 5-8 Day US Delivery | Direct Online Order'），彻底去掉招白嫖的绿色 WhatsApp 询价条、针头、注射器与人体皮肤。\n\n"
        f"【方式B：直接发给 ChatGPT / Gemini 生成全新 1:1 商业广告海报（英文高精版）】\n"
        f"Create a high-converting 1:1 square (1024x1024) commercial Meta feed advertisement poster for '{brand} PEPTIDES' "
        f"(bold graphic ad poster layout + photorealistic 3D studio product rendering, rich depth — NOT a bare empty product snapshot). "
        f"1. [BACKGROUND]: Deep electric-navy modern illuminated '{brand} PEPTIDES' biotech facility in background depth with crisp cyan rim lighting. "
        f"2. [TOP HEADER & HEADLINE]: Molecular node icon + '{brand} PEPTIDES', bold sans-serif headline \"FACTORY-DIRECT PEPTIDE SUPPLY\" and subheadline \"99%+ Batch HPLC Purity · Ready for Fast US Dispatch\", plus a 3D metallic badge \"SAVE UP TO $120 · TIERED KITS\". "
        f"3. [HERO PRODUCT]: Foreground glowing acrylic display stage holding distinct clear glass vials 1/3 filled with white freeze-dried lyophilized powder cake, cobalt-blue flip-off caps with silver crimp collars, crisp 3-line white labels strictly reading '{brand}' / '{sku_str}' (one unique code + mg spec per vial, zero cramped micro-text). "
        f"4. [BOTTOM 4-ICON BAR]: Framed horizontal strip reading \"99%+ Batch COA\" | \"Cold-Chain Stock\" | \"5-8 Day US Shipping\" | \"Direct Online Order\". "
        f"5. [EXCLUSIONS]: NO green WhatsApp inquiry bar, NO full prescription drug names, NO syringes, NO needles, NO human skin."
    )
    return keep_good, must_fix, ai_edit_prompt


def _scan_compliance_and_duplicates(
    reg: DynamicRegistry,
    *,
    site_id: str | None,
    combined_text: str,
    image_md5: str | None,
    image_phash: str | None,
    page_name_used: str = "",
    is_competitor_teardown: bool = False,
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    scan = scan_deterministic_compliance_and_duplicates(
        reg,
        site_id=site_id,
        combined_text=combined_text,
        page_name_used=page_name_used,
        md5_hex=image_md5,
        phash_hex=image_phash,
        is_competitor_teardown=is_competitor_teardown,
    )
    violations: list[dict[str, str]] = [
        {
            "severity": "参考提示" if is_competitor_teardown else "必改红线",
            "code": hv["code"],
            "match": hv["match"],
            "reason": hv["reason"],
        }
        for hv in scan["hard_violations"]
    ] + [
        {
            "severity": "参考提示",
            "code": sp["code"],
            "match": sp["match"],
            "reason": sp["reason"],
        }
        for sp in scan["soft_penalties"]
    ]
    return violations, list(scan["duplicates"])


def _three_copy_prescriptions(
    brand: str,
    domain: str,
    skus: list[str],
    lang_tag: str = "英文",
    intensity: str = "AGGRESSIVE",
    *,
    selected_trio: list[dict[str, Any]] | None = None,
    seed_key: str = "",
    hook_tag: str = "",
    selling_point_tag: str = "",
    landing_type: str = "",
    landing_value: str = "",
    direction_hint: str = "",
    target_country: str = "US",
    memory: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Generate 3 dynamically diversified, compliance-safe fallback ad copies across 12 distinct archetypes."""
    _ = domain  # Never embed site domains into ad copy (Dual-Prohibition Iron Law)
    return build_diverse_fallback_prescriptions(
        brand=brand,
        skus=skus,
        lang_tag=lang_tag,
        intensity=intensity,
        selected_trio=selected_trio,
        seed_key=seed_key,
        hook_tag=hook_tag,
        selling_point_tag=selling_point_tag,
        landing_type=landing_type,
        landing_value=landing_value,
        direction_hint=direction_hint,
        target_country=target_country,
        memory=memory,
    )


def _build_default_20dim_and_strategy_pack(
    *,
    brand: str,
    domain: str,
    top_sku_codes: list[str],
    has_coa: bool,
    has_direct_buy: bool,
    combined_text: str,
    peer_benchmarks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build deterministic 20-dimension qualitative teardown + 3 transferable creative formulas + TOF/MOF/BOF matrix."""
    sku_txt = ", ".join(top_sku_codes[:3]) if top_sku_codes else "RT40, TR30, NAD100"
    has_cta = bool(re.search(r"(click|tap|shop|order|get quote|catalog|website|点击|下单)", combined_text, re.I))
    has_problem = bool(re.search(r"(stop|tired|overpay|delay|middleman|inconsistent|痛点|中间商)", combined_text, re.I))
    ppr_status = (
        "完整（痛点引入 + COA证明 + 交付结果齐全）"
        if (has_problem and has_coa and has_direct_buy)
        else ("部分（缺少：痛点问题引入段）" if (has_coa and not has_problem) else "部分（缺少：第三方COA证明段与明确结果承诺）")
    )
    twenty_dims: dict[str, str] = {
        "素材编号": "素材01",
        "素材类型": "静态单图 / 信息图",
        "素材形式": "10支吸塑盒实物陈列 + 信任背书卡",
        "素材时长": "0s（静态图）",
        "Hook类型": "利益锚定 + 权威纯度背书型" if has_coa else "产品直展型",
        "Hook具体表达方式": f"主视觉聚焦 {sku_txt} 10支装冻干瓶矩阵，配合去中间商直供/纯度标签快速锁定买盘视线。",
        "Hook抗划走原因": "利用『整盒批发价格锚定 + 实验室级高纯度背书』双重心理刺激，0.8秒内降低B端与高净值买家的信任防线。",
        "Hook对应Persona": "28-55岁诊所采购主管、科研实验室负责人、小B批发商及高频复购直购客户。",
        "投放意图": "BOF强转化卖点前置至TOF冷启动筛客",
        "核心信息主张": f"{brand} 源头直供 >=99% 纯度 {sku_txt} 10支装套盒，支持官网透明阶梯价与 5-8 天极速达。",
        "主张类型": "品质背书 + 阶梯直购型",
        "本质卖点": "砍掉中间商溢价的同时零品质妥协（批次COA可查 + 履约确定性）。",
        "主要Persona": "痛点为中间商加价高、纯度不稳缺COA、跨国清关慢的专业买家；核心动机是寻找长期稳定合规货源。",
        "是否具备问题证明结果结构": ppr_status,
        "是否包含社会证明": "是（第三方 HPLC/COA 纯度检测背书）" if has_coa else "否（建议补齐 >=99% COA 质检角标）",
        "是否排除某类人群": "是（通过 10 支整盒规格与透明起步价，前置排除只问不买的低预算零散围观党）" if has_direct_buy else "否（未标整盒规格易招来低意向散客白点广告费）",
        "是否前三秒出现产品": "是（首眼直出西林瓶与套盒主体）",
        "广告感判断": "清晰商业直购信息图（对B端与复购客转化效率高于泛娱乐原生图）",
        "CTA类型": "明确行动指引" if has_cta else "无明显视觉CTA（建议底部补 'Shop Tiered Kits Online' 按钮条）",
        "适合投放阶段": "TOF 冷启动精准筛客 + BOF 再营销收割双栖",
    }
    formulas = [
        {
            "title": "公式 1：BOF 批发信任前置筛客法（去中间商流程图 + 10支盒实拍）",
            "structure_formula": "顶部去中间商粗体大字 Hook + 中部『源头实验室 ➔ 你的诊所/仓库』极简路径 + 10支盒微距与 >=99% COA 角标 + 底部明确报价/直购 CTA",
            "funnel_stage": "TOF 冷启动拉新（前置过滤低净值散客）",
            "why_it_works": "直接用整盒批发与纯度硬指标帮像素做前置人群筛选，虽然千展略高但点击进站全是高客单精准买盘。",
            "our_script_example": f"顶部大字『DIRECT 10-VIAL KIT SUPPLY』，中部摆放 {brand} {sku_txt} 吸塑盒与 HPLC 谱图卡，底部亮色条『Tap Shop Now · Direct Tiered Pricing』。",
        },
        {
            "title": "公式 2：痛点对比 + 批次 COA 铁证拆解法",
            "structure_formula": "左栏行业乱象（溢价高/无质检/慢清关） vs 右栏我方标准（直供阶梯价 / >=99% 批次 COA / 5-8天追踪达）",
            "funnel_stage": "MOF 信任强化与高加购人群转化",
            "why_it_works": "正面击穿 `$295+` 高客单买家在填卡前的品质与履约顾虑，显著抬升加购→填卡→实付转化率。",
            "our_script_example": f"双栏冷白实验台对比卡，右侧突出 {brand} 同批次遮敏检测报告与美仓打包实景。",
        },
        {
            "title": "公式 3：合规门面替身瓶 + 全目录阶梯返点收割法",
            "structure_formula": "前台展示 NAD+ / GHK-Cu / LIPO-C 合规科研瓶组合 + 阶梯多盒立减标签 + 官网全系目录承接",
            "funnel_stage": "TOF 稳过审扩量 + BOF 多盒连带提客单",
            "why_it_works": "规避敏感词拒审风险，账号存活周期拉长至 60-100+ 天，靠多盒阶梯折扣把客单价拉升至 `$300+`。",
            "our_script_example": f"45° 俯拍 NAD100 + GHK50 彩盖套盒，角标『Multi-Kit Tiered Savings · Ships in 5-8 Days』。",
        },
    ]
    matrix = [
        {"stage": "TOF 顶层拉新", "goal": "前置筛选B端与高净值整盒买家", "format": "去中间商对比单图 / 合规门面套盒实拍", "messaging": f"源头直供 {sku_txt} 10支装 + 5-8天稳定达", "cta": "Learn More / View Catalog"},
        {"stage": "MOF 中层建信", "goal": "打消纯度与跨境履约顾虑", "format": "HPLC/COA 批次报告微距图 / 冷链打包实拍", "messaging": ">=99% 第三方纯度核验 + 损坏包赔保障", "cta": "Check Batch COA / Shop Now"},
        {"stage": "BOF 底层收割", "goal": "临门一脚促成多盒首单与大额复购", "format": "阶梯批发价目卡 / 限时多盒免邮海报", "messaging": "3盒/5盒/10盒自动阶梯立减 + 对公/快捷支付", "cta": "Shop Tiered Pricing Now"},
    ]
    pitfalls = [
        "切忌缺少明确视觉 CTA：信息图哪怕产品拍得再好，底部不放『Shop Direct / Get Tiered Pricing』按钮条也会损失 20%+ 有效点击。",
        "切忌用夸张低价噱头吸引零散白嫖客：不标『10-Vial Kit』整盒门槛会把像素训练向买不起高客单的低质围观池，导致高 CTR 零成交。",
        "切忌背景出现大卡车/粗糙厂房外景或针管元素：粗糙厂房易招纯询价不付钱的外贸散客，针管/注射器/人体皮肤必触发拒审封户。",
    ]
    lead_peer_txt = (
        f"对标存活 `{peer_benchmarks[0]['max_running_days']}` 天的长寿同行『{peer_benchmarks[0]['page_name']}』，"
        if peer_benchmarks
        else "结合跨境多肽百天长寿广告共性，"
    )
    strategy_md = (
        f"### 一、整体策略与漏斗前置洞察\n"
        f"- **核心打法判断**：{lead_peer_txt}高胜率多肽广告普遍采用 **「BOF 强转化批发与纯度卖点前置至 TOF」** 策略——在首屏直接亮出 `10-Vial Kit` 整盒规格、`>=99% COA` 证书与源头直供定位，主动过滤个人低预算散客，让广告算法从第 1 天就围绕高客单精准买盘建模。\n"
        f"- **结构完整度诊断**：当前素材「问题-证明-结果」结构为 **{ppr_status}**；受众过滤能力：**{twenty_dims['是否排除某类人群']}**。\n\n"
        f"### 二、3 套可直接迁移的创意公式\n"
        + "\n".join(
            f"- **{f['title']}**（适用：{f['funnel_stage']}）\n  - 📐 结构：`{f['structure_formula']}`\n  - ✅ 有效原因：{f['why_it_works']}\n  - 💬 本站拍法：{f['our_script_example']}"
            for f in formulas
        )
        + "\n\n### 三、TOF / MOF / BOF 分阶段落地矩阵与避坑指南\n"
        "| 阶段 | 核心目标 | 推荐素材形式 | 核心卖点主张 | CTA 建议 |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        + "\n".join(f"| {r['stage']} | {r['goal']} | {r['format']} | {r['messaging']} | {r['cta']} |" for r in matrix)
        + "\n\n**必避三大创意误区：**\n"
        + "\n".join(f"- ⚠️ {p}" for p in pitfalls)
    )
    return {
        "twenty_dim_teardown": twenty_dims,
        "transferable_formulas": formulas,
        "tof_mof_bof_matrix": matrix,
        "pitfalls_to_avoid": pitfalls,
        "strategy_report_md": strategy_md,
    }


def analyze_creative_standalone(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    user_id: str,
    viewer_role: str = "BUYER",
    scene_mode: str = "PRE_LAUNCH_DRAFT",
    site_id: str | None = None,
    target_country: str = "US",
    primary_text: str = "",
    headline_text: str = "",
    description_text: str = "",
    source_cr_id: str | None = None,
    image_bytes: bytes | None = None,
    filename: str = "draft.png",
    external_cross_context: dict[str, Any] | None = None,
    selected_folder_name: str | None = None,
    selected_intel_ids: list[int | str] | None = None,
    copy_intensity: str = "AGGRESSIVE",
) -> dict[str, Any]:
    """Run zero-quota creative diagnosis with strictly manual favorite benchmark selection (zero auto peer fetch, zero passive KB learning)."""
    reg = DynamicRegistry(con)
    mode = str(scene_mode or "PRE_LAUNCH_DRAFT").strip().upper()
    if mode not in ("PRE_LAUNCH_DRAFT", "LIVE_CREATIVE_DIAGNOSIS", "COMPETITOR_TEARDOWN"):
        mode = "PRE_LAUNCH_DRAFT"

    analysis_id = f"LAB_{uuid.uuid4().hex[:10]}"
    mem_block, mem_ids = build_personal_memory_prompt_block(con, user_id, limit=6)
    domain_block = build_domain_rules_prompt_block(con, limit=6)

    site = reg.get_site(site_id) if site_id else None
    if not site:
        allowed = reg.get_user_active_site_ids(user_id, viewer_role)
        if allowed:
            site = reg.get_site(allowed[0])
        elif str(viewer_role or "").upper() == "ADMIN":
            all_active = reg.list_sites(active_only=True)
            site = all_active[0] if all_active else None
        else:
            raise PermissionError("当前账号尚未分配负责站点，无法读取他站素材基线进行分析")
    eff_site_id = site["site_id"] if site else None
    brand = site["current_brand_name"] if site else "Our Brand"
    domain = site["active_clean_domain"] if site else "store.example.com"
    c_rule = reg.get_country_rule(target_country)

    saved_rel_path: str | None = None
    img_md5: str | None = None
    img_phash: str | None = None
    embedded_txt = ""

    if image_bytes is not None:
        canon_ext = validate_raster_image_upload(image_bytes, filename)
        img_md5, img_phash = compute_bytes_md5_and_phash(image_bytes)
        embedded_txt = extract_embedded_text(image_bytes, filename)
        base_up = settings.uploads_dir.resolve()
        lab_dir = (base_up / "creative_lab").resolve()
        if not lab_dir.is_relative_to(base_up):
            raise ValueError("上传目录路径越界")
        lab_dir.mkdir(parents=True, exist_ok=True)
        raw_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(filename or "img").stem).strip("_") or "img"
        safe_name = f"lab_{uuid.uuid4().hex[:8]}_{raw_stem[:48]}{canon_ext}"
        p_out = (lab_dir / safe_name).resolve()
        if not p_out.is_relative_to(base_up):
            raise ValueError("上传文件路径越界")
        p_out.write_bytes(image_bytes)
        saved_rel_path = str(p_out.relative_to(settings.root_dir.resolve())).replace("\\", "/")

    demand = rank_skus_by_market_demand_and_margin(reg, country_code=target_country, viewer_role=viewer_role)
    top_sku_codes = [s["sku_code"] for s in demand["recommended_top_skus"][:3]]

    cited_ads: list[dict[str, Any]] = []
    cited_orders: list[dict[str, Any]] = []
    cited_visitors: dict[str, Any] = {"total_n": 0, "flagship_device_pct": 0.0, "residential_network_pct": 0.0, "deep_browse_pct": 0.0}
    cited_benchmarks: list[dict[str, Any]] = []

    # V4 Section 2.4 (图 4 红框): Strictly manual peer benchmark comparison isolated to current site!
    peer_benchmarks = _query_selected_favorite_benchmarks(
        con,
        site_id=eff_site_id,
        selected_folder_name=selected_folder_name,
        selected_intel_ids=selected_intel_ids,
    )
    manual_peer_enabled = bool(str(selected_folder_name or "").strip() or (selected_intel_ids and len(selected_intel_ids) > 0))
    for pb in peer_benchmarks[:6]:
        cited_benchmarks.append(
            {
                "label": f"手动所选收藏样本 #{pb['intel_id']} · {pb['page_name']}（{pb.get('folder', '默认收藏')}）",
                "value": f"在投 {pb['max_running_days']} 天 · {pb['funnel_badge']} · {pb['headline'][:42] or pb['ad_text'][:42]}",
            }
        )

    if mode == "LIVE_CREATIVE_DIAGNOSIS":
        if not source_cr_id:
            raise ValueError("老素材联合会诊模式请先选择一套已有素材编号")
        cv = con.execute("SELECT * FROM creatives_vault WHERE global_cr_id = ?", (source_cr_id,)).fetchone()
        if not cv:
            raise ValueError(f"未找到素材: {source_cr_id}")
        cv_d = dict(cv)
        eff_site_id = cv_d["site_id"]
        site = reg.get_site(eff_site_id)
        brand = site["current_brand_name"] if site else brand
        domain = site["active_clean_domain"] if site else domain
        primary_text = primary_text or cv_d.get("primary_text") or ""
        headline_text = headline_text or cv_d.get("headline_text") or ""
        description_text = description_text or cv_d.get("description_text") or ""
        saved_rel_path = saved_rel_path or cv_d.get("file_path")
        img_md5 = img_md5 or cv_d.get("file_md5")
        img_phash = img_phash or cv_d.get("image_phash")
        if not image_bytes and cv_d.get("file_path"):
            fp = settings.root_dir / cv_d["file_path"]
            if fp.exists():
                image_bytes = fp.read_bytes()

        cited_ads = build_cited_ads(con, global_cr_ids=[source_cr_id], limit=8)
        cited_orders = build_cited_orders(con, viewer_role=viewer_role, global_cr_ids=[source_cr_id], limit=8)
        cited_visitors = build_cited_visitors(con, global_cr_ids=[source_cr_id])

        tot_spend = sum(a["spend_usd"] for a in cited_ads)
        tot_impr = sum(a["impressions"] for a in cited_ads)
        tot_clicks = sum(a["link_clicks"] for a in cited_ads)
        tot_lpv = sum(int(a.get("landing_page_views") or 0) for a in cited_ads)
        ctr = round(tot_clicks * 100.0 / tot_impr, 2) if tot_impr > 0 else 0.0
        visit_rate = min(100.0, round(tot_lpv * 100.0 / tot_clicks, 1)) if tot_clicks > 0 else 0.0
        paid_n = sum(1 for o in cited_orders if o["payment_status"] == "PAID")
        chk_n = len(cited_orders)

        if ctr < 1.2 and tot_impr > 200:
            fault_type = "LOW_CTR_HOOK_WEAK"
            fault_title = f"点击率偏低（{ctr}% < 1.2%）—— 首屏构图与前两行钩子不够抓眼"
            visual_tweaks = [
                "放大 10 支装西林瓶主体占比至画面 60% 以上，增强主体与背景明暗对比度，确保手机小屏 1 秒看清产品形态",
                "顶部加入 1 行高对比英文短钩子（如 `>=99% HPLC COA · 5-8 Day US Dispatch`），去掉冗长文字块",
            ]
        elif ctr >= 2.5 and chk_n == 0 and tot_spend >= 20.0:
            fault_type = "HIGH_CTR_ZERO_CHECKOUT"
            fault_title = f"点击率高（{ctr}%）但 0 结账 —— 疑似夸张噱头招来低意向围观客"
            visual_tweaks = [
                "移除画面中易招白嫖客的促销大字，改为真实产品多瓶实拍 + 明确的批次质检与起订规格提示",
                "在主文案首句写清『10-Vial Kits · 透明官网阶梯价直购』，提前筛掉只逛不买的散客",
            ]
        elif paid_n > 0:
            fault_type = "WINNING_REFRESH_FATIGUE"
            fault_title = f"曾稳定出单（已实付 {paid_n} 单）—— 保留核心卖点做视觉翻新防衰退"
            visual_tweaks = [
                "锁定已验证有效的卖点组合不变，重新拍摄 45° 俯拍冷灰金属台面或洁净室层流罩背景，彻底更换色温避免系统判定重复素材",
                "制作 2 套不同构图角度（微距开盒特写 + 质检单并排构图）与原爆款错峰轮换",
            ]
        else:
            fault_type = "FUNNEL_OPTIMIZATION"
            fault_title = f"实盘磨合诊断（花费 ${tot_spend:.2f} / 点击率 {ctr}% / 点击进站率 {visit_rate}%）"
            visual_tweaks = [
                "补强画面的信任背书元素（>=99% COA 质检角标 + 明确发货天数），拉高进站后的发起结账率",
                "确保广告格式选「单图片或视频」并完整填满正文、标题与描述三槽位（行动号召选去逛逛 Shop Now）",
            ]

        comb = f"{primary_text}\n{headline_text}\n{description_text}"
        violations, duplicates = _scan_compliance_and_duplicates(reg, site_id=eff_site_id, combined_text=comb, image_md5=None, image_phash=None)
        keep_good, must_fix, ai_edit_prompt = _build_structured_comparison_directives(
            brand=brand,
            top_sku_codes=top_sku_codes,
            peer_benchmarks=peer_benchmarks,
            has_coa=bool(re.search(r"coa|99%|hplc", comb, re.I)),
            has_direct_buy=bool(re.search(r"shop|buy|order|pricing|kit", comb, re.I)),
            has_three_slots=bool(primary_text.strip() and headline_text.strip() and description_text.strip()),
            violations=violations,
            duplicates=duplicates,
        )
        four_dims = [
            {"dim": "1. 手机首眼清晰度", "score": 62 if fault_type == "LOW_CTR_HOOK_WEAK" else 84, "note": f"当前实测点击率 {ctr}%"},
            {"dim": "2. 信任背书元素", "score": 82 if re.search(r"coa|99%|hplc|cold", primary_text, re.I) else 58, "note": "建议清晰呈现质检纯度与美仓时效"},
            {"dim": "3. 价格与规格筛客清晰度", "score": 55 if fault_type == "HIGH_CTR_ZERO_CHECKOUT" else 85, "note": f"当前点击进站率 {visit_rate}%，发起结账 {chk_n} 次"},
            {"dim": "4. 图文与人群匹配度", "score": 88 if cited_visitors["flagship_device_pct"] >= 65 else 70, "note": cited_visitors.get("note_cn") or "持续采集访客画像"},
        ]
        copy_memory = collect_recent_copy_memory(con, site_id=eff_site_id, exclude_global_cr_id=source_cr_id)
        selected_trio = select_diverse_angle_trio(
            seed_key=f"lab-live:{eff_site_id}:{analysis_id}:{source_cr_id}:{img_md5 or ''}:{target_country}",
            hook_tag=str(cv_d.get("hook_tag") or ""),
            selling_point_tag=str(cv_d.get("selling_point_tag") or ""),
            landing_type=str(cv_d.get("landing_type") or ""),
            landing_value=str(cv_d.get("landing_value") or ""),
            memory=copy_memory,
        )
        copy_prescriptions = _three_copy_prescriptions(
            brand,
            domain,
            top_sku_codes,
            c_rule.get("default_lang_tag") or "英文",
            intensity=copy_intensity,
            selected_trio=selected_trio,
            target_country=target_country,
            memory=copy_memory,
        )
        inferred_l1 = _infer_draft_l1_tags(comb, top_sku_codes)
        hard_cnt = sum(1 for v in violations if v.get("severity") == "必改红线")
        live_verdict_cn = f"触发 {hard_cnt} 项必改红线 · {fault_title}" if hard_cnt > 0 else fault_title
        summary_reason = f"针对在投素材 {source_cr_id} 联合读取原图、三段文案、Top {len(peer_benchmarks)} 同行长寿真图与实盘数据（花费 ${tot_spend:.2f}、点击率 {ctr}%、点击进站率 {visit_rate}%、实付 {paid_n} 单）：{live_verdict_cn}。"
        result_obj: dict[str, Any] = {
            "scene_mode": mode,
            "headline_verdict_cn": live_verdict_cn,
            "fault_type": fault_type,
            "compliance_warnings": violations,
            "duplicate_comparisons": duplicates,
            "peer_benchmarks": peer_benchmarks,
            "keep_good_points": keep_good,
            "must_fix_points": must_fix,
            "ai_image_edit_prompt": ai_edit_prompt,
            "four_dim_breakdown": four_dims,
            "visual_tweak_instructions": visual_tweaks,
            "copy_prescriptions": copy_prescriptions,
            "recommended_skus": top_sku_codes,
            "inferred_l1": inferred_l1,
            "prefill_for_link_page": {
                "lab_analysis_id": analysis_id,
                "uploaded_thumbnail_url": f"/api/media/lab/{analysis_id}" if saved_rel_path else None,
                "site_id": eff_site_id,
                "target_country": target_country,
                "primary_text": copy_prescriptions[0]["primary_text"],
                "headline_text": copy_prescriptions[0]["headline_text"],
                "description_text": copy_prescriptions[0]["description_text"],
                **inferred_l1,
            },
        }

    else:  # PRE_LAUNCH_DRAFT or COMPETITOR_TEARDOWN
        combined = "\n".join(filter(None, [primary_text, headline_text, description_text, embedded_txt]))
        violations, duplicates = _scan_compliance_and_duplicates(
            reg,
            site_id=eff_site_id,
            combined_text=combined,
            image_md5=img_md5,
            image_phash=img_phash,
            is_competitor_teardown=(mode == "COMPETITOR_TEARDOWN"),
        )

        has_coa = bool(re.search(r"(coa|99%|hplc|purity|cold\s*storage|纯度|冷链)", combined, re.I))
        has_direct_buy = bool(re.search(r"(shop|buy|order|restock|pricing|website|stock|5-8\s*day)", combined, re.I))
        has_three_slots = bool(primary_text.strip() and headline_text.strip() and description_text.strip())

        keep_good, must_fix, ai_edit_prompt = _build_structured_comparison_directives(
            brand=brand,
            top_sku_codes=top_sku_codes,
            peer_benchmarks=peer_benchmarks,
            has_coa=has_coa,
            has_direct_buy=has_direct_buy,
            has_three_slots=has_three_slots,
            violations=violations,
            duplicates=duplicates,
        )

        four_dims = [
            {"dim": "1. 手机小屏首眼主体与大字清晰度", "score": 82 if image_bytes else 68, "note": "建议主主体占画面 55%+，顶部只保留 1 行短钩子"},
            {"dim": "2. 信任背书元素（实拍/COA/时效）", "score": 90 if has_coa else 58, "note": "已包含质检/冷链背书" if has_coa else "缺少 >=99% COA 或美仓 5-8 天时效背书"},
            {"dim": "3. 直购价格与规格引导清晰度", "score": 88 if has_direct_buy else 56, "note": "含清晰官网直购引导" if has_direct_buy else "建议补上透明阶梯价/官网直接下单信号"},
            {"dim": "4. 文案三槽位完整度与画面匹配", "score": 92 if has_three_slots else 64, "note": "链接卡片三槽位已填全" if has_three_slots else "标题或副标题留空，建议补全提升点击率"},
        ]

        settled_avg = con.execute(
            "SELECT COUNT(*) AS n, AVG(ctr_link_pct) AS avg_ctr FROM v_ad_canonical_latest WHERE global_cr_id IS NOT NULL"
        ).fetchone()
        cited_benchmarks.append(
            {
                "label": "本队站内均值参考",
                "value": f"近期待归因与结案计划平均点击率 {float(settled_avg['avg_ctr'] or 2.6):.2f}%（共 {int(settled_avg['n'] or 0)} 条）",
            }
        )

        visual_tweaks = list(must_fix[:3])
        copy_memory = collect_recent_copy_memory(con, site_id=eff_site_id, exclude_global_cr_id=source_cr_id)
        selected_trio = select_diverse_angle_trio(
            seed_key=f"lab-draft:{eff_site_id}:{analysis_id}:{img_md5 or filename}:{target_country}",
            hook_tag=str(primary_text[:80]),
            selling_point_tag=str(headline_text[:80]),
            memory=copy_memory,
        )
        copy_prescriptions = _three_copy_prescriptions(
            brand,
            domain,
            top_sku_codes,
            c_rule.get("default_lang_tag") or "英文",
            intensity=copy_intensity,
            selected_trio=selected_trio,
            target_country=target_country,
            memory=copy_memory,
        )
        inferred_l1 = _infer_draft_l1_tags(combined, top_sku_codes)
        hard_cnt = sum(1 for v in violations if v.get("severity") == "必改红线")
        if hard_cnt > 0:
            verdict_cn = f"触发 {hard_cnt} 项必改红线（共 {len(violations)} 项预警 / {len(duplicates)} 处撞图），请先按必改清单修正"
        elif mode == "COMPETITOR_TEARDOWN":
            verdict_cn = "同行素材拆解完成：重点看下方可借结构与二创改法"
        elif violations:
            verdict_cn = f"草稿整体可用（含 {len(violations)} 条文案小提醒，可按需微调），可直接领链接"
        else:
            verdict_cn = (
                "上新前草稿体检通过：已对照你手动指定的收藏同行样本完成核验，可直接免重传生成投放链接"
                if peer_benchmarks
                else "上新前草稿体检通过：合规与视觉体检已完成，可直接免重传生成投放链接"
            )
        summary_reason = (
            f"零配额独立体检完成：{'已按你手动指定的收藏样本比对 ' + str(len(peer_benchmarks)) + ' 条同行素材，' if peer_benchmarks else '未选择收藏夹比对（仅做本站独立质检），'}"
            f"检查 {len(reg.list_lexicon(site_id=eff_site_id, active_only=True))} 条合规词库与全库 pHash，"
            f"命中 {len(violations)} 条合规提醒、{len(duplicates)} 张相似图，并输出改图 Prompt 与 3 套差异化高转化文案。"
        )
        result_obj = {
            "scene_mode": mode,
            "headline_verdict_cn": verdict_cn,
            "compliance_warnings": violations,
            "duplicate_comparisons": duplicates,
            "peer_benchmarks": peer_benchmarks,
            "keep_good_points": keep_good,
            "must_fix_points": must_fix,
            "ai_image_edit_prompt": ai_edit_prompt,
            "four_dim_breakdown": four_dims,
            "visual_tweak_instructions": visual_tweaks,
            "copy_prescriptions": copy_prescriptions,
            "recommended_skus": top_sku_codes,
            "inferred_l1": inferred_l1,
            "prefill_for_link_page": {
                "lab_analysis_id": analysis_id,
                "uploaded_thumbnail_url": f"/api/media/lab/{analysis_id}" if saved_rel_path else None,
                "site_id": eff_site_id,
                "target_country": target_country,
                "primary_text": copy_prescriptions[0]["primary_text"],
                "headline_text": copy_prescriptions[0]["headline_text"],
                "description_text": copy_prescriptions[0]["description_text"],
                **inferred_l1,
            },
        }

    # Attach deterministic 20-Dimension Qualitative Teardown + 3 Transferable Formulas + Strategy Report baseline
    _combined_all = "\n".join(filter(None, [primary_text, headline_text, description_text, embedded_txt]))
    _has_coa_any = bool(re.search(r"(coa|99%|hplc|purity|cold\s*storage|纯度|冷链)", _combined_all, re.I))
    _has_direct_any = bool(re.search(r"(shop|buy|order|restock|pricing|website|stock|5-8\s*day|kit|10-vial)", _combined_all, re.I))
    result_obj.update(
        _build_default_20dim_and_strategy_pack(
            brand=brand,
            domain=domain,
            top_sku_codes=top_sku_codes,
            has_coa=_has_coa_any,
            has_direct_buy=_has_direct_any,
            combined_text=_combined_all,
            peer_benchmarks=peer_benchmarks,
        )
    )

    # ---- Data-Fed Result-to-Process Context (L2A Objective + Own Slot Posteriors + Own Contrastive Cases + S/A/B/C Visitors + 8D Cross Brief) ----
    from ..engines.intel_cross_analyzer import _infer_competitor_hook_and_sp, get_peer_8d_context_for_internal_engines
    from ..engines.upload_diagnoser import ANDROMEDA_EPISTEMIC_CHARTER_CN, classify_4stage_fault, extract_l2a_objective_features

    l2a_feats = extract_l2a_objective_features(image_bytes, _combined_all)
    inferred_hk, inferred_sp, _ = _infer_competitor_hook_and_sp(_combined_all)
    slot_post = con.execute(
        """
        SELECT slot_key, settled_runs_n, profitable_wins_n, paid_orders_cnt, realized_cps_usd,
               cash_poas_ratio, alpha_post, beta_post
        FROM creative_slot_posteriors
        WHERE country_code = ? AND hook_tag = ? AND (selling_point_tag = ? OR selling_point_tag = '*')
        ORDER BY hierarchy_level DESC, settled_runs_n DESC
        LIMIT 1
        """,
        (str(target_country or "US").upper(), inferred_hk, inferred_sp),
    ).fetchone()
    slot_settled_n = round(float(slot_post["settled_runs_n"] or 0.0), 1) if slot_post else 0.0
    slot_alpha = float(slot_post["alpha_post"] or 1.5) if slot_post else 1.5
    slot_beta = float(slot_post["beta_post"] or 3.5) if slot_post else 3.5
    slot_win_pct = round((slot_alpha / max(0.01, slot_alpha + slot_beta)) * 100.0, 1)
    slot_poas = round(float(slot_post["cash_poas_ratio"] or 0.0), 2) if slot_post else 0.0

    # Own real winner & pitfall contrastive cases (scoped cleanly for buyer/admin)
    case_scope_sql = "WHERE site_id = ?" if (viewer_role != "ADMIN" and eff_site_id) else ""
    case_scope_params = [eff_site_id] if (viewer_role != "ADMIN" and eff_site_id) else []
    own_cases_rows = con.execute(
        f"""
        SELECT case_id, source_cr_id, polarity, hook_tag, selling_point_tag, cash_poas_ratio,
               realized_cps_usd, failure_stage, title_cn, lesson_summary_cn
        FROM contrastive_case_vault
        {case_scope_sql}
        ORDER BY CASE WHEN hook_tag = ? THEN 0 ELSE 1 END, polarity DESC, cash_poas_ratio DESC
        LIMIT 6
        """,
        [*case_scope_params, inferred_hk],
    ).fetchall()
    is_admin_viewer = str(viewer_role or "").strip().upper() == "ADMIN"
    own_winners = [dict(r) for r in own_cases_rows if str(r["polarity"] or "").upper() == "POSITIVE_WINNER"][:3]
    own_pitfalls = [dict(r) for r in own_cases_rows if str(r["polarity"] or "").upper() != "POSITIVE_WINNER"][:3]
    if not is_admin_viewer:
        for _case_row in own_winners + own_pitfalls:
            _case_row.pop("cash_poas_ratio", None)

    # Site baseline comparison & frequency/decay metrics for LIVE_CREATIVE_DIAGNOSIS
    site_base_row = (
        con.execute(
            """
            SELECT COALESCE(SUM(spend_usd), 0) AS sp,
                   COALESCE(SUM(impressions), 0) AS impr,
                   COALESCE(SUM(link_clicks), 0) AS clk
            FROM v_ad_canonical_latest
            WHERE site_id = ?
            """,
            (eff_site_id,),
        ).fetchone()
        if eff_site_id
        else None
    )
    site_base_ctr = (
        round(int(site_base_row["clk"] or 0) * 100.0 / int(site_base_row["impr"] or 1), 2)
        if (site_base_row and int(site_base_row["impr"] or 0) > 0)
        else None
    )
    site_base_cpm = (
        round(float(site_base_row["sp"] or 0.0) * 1000.0 / int(site_base_row["impr"] or 1), 2)
        if (site_base_row and int(site_base_row["impr"] or 0) > 0)
        else None
    )
    site_ord_row = (
        con.execute(
            "SELECT COUNT(CASE WHEN payment_status = 'PAID' THEN 1 END) AS paid_n, COUNT(*) AS tot_n FROM unified_orders WHERE site_id = ? AND is_internal_test = 0",
            (eff_site_id,),
        ).fetchone()
        if eff_site_id
        else None
    )
    site_cashier_pay_rate = (
        round(int(site_ord_row["paid_n"] or 0) * 100.0 / int(site_ord_row["tot_n"] or 1), 1)
        if (site_ord_row and int(site_ord_row["tot_n"] or 0) > 0)
        else None
    )

    if mode != "LIVE_CREATIVE_DIAGNOSIS" and eff_site_id and cited_visitors.get("total_n", 0) == 0:
        cited_visitors = build_cited_visitors(con, site_ids=[eff_site_id])

    live_avg_freq = (
        round(sum(float(a.get("frequency") or 0.0) for a in cited_ads) / len(cited_ads), 2)
        if cited_ads
        else None
    )
    live_spend = round(sum(float(a["spend_usd"] or 0.0) for a in cited_ads), 2)
    live_impr = sum(int(a["impressions"] or 0) for a in cited_ads)
    live_clicks = sum(int(a["link_clicks"] or 0) for a in cited_ads)
    live_ctr = round(live_clicks * 100.0 / live_impr, 2) if live_impr > 0 else 0.0
    live_cpm = round(live_spend * 1000.0 / live_impr, 2) if live_impr > 0 else 0.0
    live_sf = cited_visitors.get("store_funnel") or {}
    live_clean_vis = int(live_sf.get("valid_visitors") or 0) or sum(int(a.get("landing_page_views") or 0) for a in cited_ads)
    live_clean_rate = min(100.0, round(live_clean_vis * 100.0 / live_clicks, 1)) if (live_clicks > 0 and live_clean_vis > 0) else None
    live_paid_n = sum(1 for o in cited_orders if str(o.get("payment_status") or "").upper() == "PAID")
    live_fault_4s = (
        classify_4stage_fault(
            spend_usd=live_spend,
            impressions=live_impr,
            link_clicks=live_clicks,
            ctr_pct=live_ctr,
            clean_visit_rate_pct=live_clean_rate,
            flagship_pct=cited_visitors.get("flagship_device_pct") if cited_visitors.get("total_n", 0) > 0 else None,
            b2b_score=(cited_visitors.get("tier_a") or {}).get("b2b_persona_score") if cited_visitors.get("total_n", 0) > 0 else None,
            checkouts=max(len(cited_orders), int(live_sf.get("checkout") or 0)),
            cashier_entries=max(len(cited_orders), int(live_sf.get("cashier") or 0)),
            paid_orders=max(live_paid_n, int(live_sf.get("orders") or 0)),
            stage1_spend_usd=float(c_rule.get("stage1_spend_usd") or 22.0),
            breakeven_cpa_usd=float(c_rule.get("fallback_breakeven_cpa") or 100.0),
        )
        if mode == "LIVE_CREATIVE_DIAGNOSIS"
        else None
    )
    peer_8d_ctx = get_peer_8d_context_for_internal_engines(con, sku_codes=top_sku_codes, limit=3)

    own_data_feedback = {
        "inferred_gene_slot": {"hook_tag": inferred_hk, "selling_point_tag": inferred_sp, "country_code": str(target_country or "US").upper()},
        "slot_posterior": {
            "settled_runs_n": slot_settled_n,
            "shrunk_win_rate_pct": slot_win_pct,
            **({"cash_poas_ratio": slot_poas} if is_admin_viewer else {}),
            "learning_phase_cn": "冷启动先验（样本<50）" if slot_settled_n < 50 else "贝叶斯已收敛",
        },
        "site_baseline": {
            "site_avg_ctr_pct": site_base_ctr,
            "site_avg_cpm_usd": site_base_cpm,
            "site_cashier_pay_rate_pct": site_cashier_pay_rate,
            "live_frequency": live_avg_freq,
            "live_cpm_usd": live_cpm if mode == "LIVE_CREATIVE_DIAGNOSIS" else None,
            "fatigue_warning": bool(live_avg_freq and live_avg_freq >= 3.2),
        },
        "visitor_sa_summary": {
            "source_mode": cited_visitors.get("source_mode", "EMPTY"),
            "total_n": cited_visitors.get("total_n", 0),
            "flagship_device_pct": cited_visitors.get("flagship_device_pct", 0.0),
            "residential_network_pct": cited_visitors.get("residential_network_pct", 0.0),
            "deep_browse_pct": cited_visitors.get("deep_browse_pct", 0.0),
            "b2b_persona_score": (cited_visitors.get("tier_a") or {}).get("b2b_persona_score"),
            "tier_c_tech_alerts": cited_visitors.get("tier_c_tech_alerts") or [],
            "note_cn": cited_visitors.get("note_cn") or "暂无关联访客画像记录",
        },
        "fault_4stage": live_fault_4s,
        "own_winners": own_winners,
        "own_pitfalls": own_pitfalls,
        "external_cross_brief": external_cross_context if isinstance(external_cross_context, dict) else None,
        "peer_8d_price_benchmarks": peer_8d_ctx.get("landing_price_samples") or [],
        "l2a_objective_features": l2a_feats,
    }
    result_obj["manual_peer_selection"] = {
        "enabled": manual_peer_enabled,
        "selected_folder_name": str(selected_folder_name or "").strip(),
        "selected_intel_ids": [str(x) for x in (selected_intel_ids or [])],
        "matched_count": len(peer_benchmarks),
    }
    result_obj["copy_intensity"] = str(copy_intensity or "AGGRESSIVE").strip().upper()
    result_obj["own_data_feedback"] = own_data_feedback
    result_obj["l2a_objective_features"] = l2a_feats

    # Two-Stage Deep Multimodal 20-Dimension Extraction + Strategy Synthesis
    router = LLMRouter(settings)
    if router.public_status()["active"]:
        sku_brief = [
            {
                "sku": s["sku_code"],
                "spec": s.get("spec_label"),
                "retail_usd": s.get("retail_price_usd"),
            }
            for s in demand["all_skus"][:9]
        ]
        peer_brief = [
            {
                "page_name": p["page_name"],
                "running_days": p["max_running_days"],
                "funnel": p["funnel_badge"],
                "hook_angle": p.get("hook_angle", ""),
                "headline": p["headline"],
                "ad_text": p["ad_text"][:220],
            }
            for p in peer_benchmarks[:3]
        ]
        live_funnel_ctx = {
            "ads_rows": len(cited_ads),
            "spend_usd": live_spend,
            "impressions": live_impr,
            "cpm_usd": live_cpm,
            "ctr_pct": live_ctr,
            "frequency": live_avg_freq,
            "link_clicks": live_clicks,
            "landing_page_views": sum((a["landing_page_views"] or 0) for a in cited_ads),
            "adds_to_cart": sum(int(a.get("adds_to_cart") or 0) for a in cited_ads),
            "adds_of_payment_info": sum(int(a.get("adds_of_payment_info") or 0) for a in cited_ads),
            "checkout_orders": len(cited_orders),
            "paid_orders": live_paid_n,
            "fault_4stage": live_fault_4s,
            "site_baseline": own_data_feedback["site_baseline"],
            "visitor_sa_profile": own_data_feedback["visitor_sa_summary"],
            "own_slot_posterior": own_data_feedback["slot_posterior"],
            "own_winners": [{"title": w["title_cn"], "lesson": w["lesson_summary_cn"]} for w in own_winners],
            "own_pitfalls": [{"title": p["title_cn"], "lesson": p["lesson_summary_cn"]} for p in own_pitfalls],
            "l2a_objective": l2a_feats,
            "external_8d_cross_brief": external_cross_context if isinstance(external_cross_context, dict) else peer_8d_ctx.get("landing_price_samples", [])[:2],
        }
        sys_prompt = (
            "你是拥有一线实战经验的跨境多肽品牌创意策略总监。\n"
            "请结合上传素材原图、三槽位文案、本站在售真实 SKU 货盘、我方实盘反馈数据（含独立站高净值直购访客画像、频次与同站基线、自家历史正负案例库及竞品 8 维价盘/链路对撞）以及右侧存活百天的同行真图，完成【Stage 1：20维心理与结构深度拆解 + 改图与 3 套差异化高转化文案处方】：\n"
            "1. 精准核验画面瓶贴、规格、背景与文字，并结合我方实盘漏斗、客群纯度与频次衰退给出【🟢 保留优势项】与【🔴 必改项（按『【问题】... → 【改法】...』写透）】；如果存在收银台掉单或前端加载异常报警，明确区分非素材问题；\n"
            "2. 深度填满 `twenty_dim_teardown` 关键维度：重点剖析『Hook抗划走心理学原因（价格锚定/去中间商让利/实验权威）』、『本质卖点 vs 表面主张』、『问题-证明-结果结构缺失哪一段』、『是否前置排除了低预算零散围观客以精准筛选高客单买家』、『适合漏斗阶段（如 BOF 卖点前置至 TOF 筛客）』；\n"
            "3. 提炼 3 套 `transferable_formulas`（可迁移创意公式：含结构公式、适用阶段、有效原因、贴合我方品牌的画面脚本）与 3 条 `pitfalls_to_avoid`；\n"
            "4. 给出 3 套彻底打破同质化、紧扣当前素材画面独有元素且在切入视角/首句钩子/段落节奏/篇幅长短上【显著分化】的 `copy_prescriptions`（严禁千篇一律套用死模板或固定四段式套路！必须严格按用户提示词里本次抽签分配的 3 个 `style_code` 与反重复避重指纹撰写，并在 `visual_anchor_cn` 写明从当前原图中提取的独特画面锚点）；\n"
            "5. 给出可直接复制给外部生图工具（ChatGPT / Gemini / Flux）的 `ai_image_edit_prompt`：生成 1:1 正方形商业信息流广告海报或高清西林瓶/彩盖盒实拍，严禁绿色 WhatsApp 询价条、处方药全称、针头注射器或人体皮肤。\n"
            "6. 【文案与创意引用尺度从宽原则】：充分尊重投手的创意发挥、科研免责声明（如 Not for human consumption / For research use only）与自主营销/节日活动表述，严禁乱判违规；仅对真封号大雷做明确提醒。\n\n"
            f"{GUARD_PLAIN_CHINESE_CN}\n\n"
            f"{build_role_finance_guard(viewer_role)}\n\n"
            f"{GUARD_PEPTIDE_AD_COMPLIANCE_CN}\n\n"
            f"{GUARD_EPISTEMIC_HONESTY_CN}"
        )
        exclusive_brand_on = bool(int((site or {}).get("enforce_exclusive_brand") or 0))
        brand_ctx_line = (
            f"投放站点：{eff_site_id} · 专属蓝V对客品牌：{brand}（注意：链接域名 {domain} 仅作为给 Meta 审核看的轮换域名，切勿拿域名核对画面 Logo；本站已开启独占蓝V模式，瓶贴/Logo/COA 必须使用 {brand}，若出现其他品牌名或旧共牌名请在 must_fix_points 提示更换为 {brand}）\n"
            if exclusive_brand_on
            else f"投放站点：{eff_site_id} · 对客展示品牌：{brand}（注意：链接域名 {domain} 仅作为给 Meta 审核看的轮换域名，给客户展示的瓶贴/Logo/COA 使用 {brand}，切勿误判域名与品牌不符！）\n"
        )
        anti_homo_block = build_anti_homogenization_prompt_block(
            selected_trio=selected_trio,
            memory=copy_memory,
            lang_tag=str(c_rule.get("default_lang_tag") or "英文"),
            sku_catalog_brief=sku_brief,
        )
        trio_json_hint = ",\n".join(
            f'    {{"style_code": "{a["style_code"]}", "style_badge": "{a["style_badge"]}", "angle": "{a["style_badge"]}（结合图面的具体切入角度）", "primary_text": "...", "headline_text": "...", "description_text": "..."}}'
            for a in selected_trio[:3]
        )
        prompt = (
            f"当前诊断模式：{mode} | 目标市场：{target_country}（语言：{c_rule.get('default_lang_tag') or '英文'}）\n"
            f"{brand_ctx_line}"
            f"本站真实在售全部 SKU 与售价（核对瓶贴型号/价格，严禁编造不存在的赠品）：{json.dumps(sku_brief, ensure_ascii=False)}\n"
            f"手动指定的收藏同行参考样本（若为空数组则严禁臆造同行比对）：{json.dumps(peer_brief, ensure_ascii=False)}\n"
            f"文案商业进攻尺度档位：{str(copy_intensity or 'AGGRESSIVE').upper()}\n"
            f"当前输入文案：主文案={primary_text} | 标题={headline_text} | 副标题={description_text}\n"
            f"历史实盘花费与转化漏斗：{json.dumps(scrub_pii_payload(live_funnel_ctx), ensure_ascii=False)}\n"
            f"本地合规与防撞图扫描结果：{summary_reason}\n"
            f"{anti_homo_block}\n"
            f"{mem_block}\n{domain_block}\n\n"
            "请严格返回以下 JSON：\n"
            "{\n"
            '  "headline_verdict_cn": "一句话核心结论：能否直投或头号策略亮点/必改点",\n'
            '  "detected_elements_summary_cn": "一句话识别出的画面核心视觉与文字元素",\n'
            '  "visual_anchor_cn": "20-40字总结当前图片最独特的SKU/形态/活动锚点，文案必须围绕它展开",\n'
            '  "keep_good_points": ["做对了保留的元素1（讲明心理学/转化原因）", "做对了保留的元素2"],\n'
            '  "must_fix_points": ["【错在哪】... → 【怎么改】...", "【错在哪】... → 【怎么改】..."],\n'
            '  "twenty_dim_teardown": {\n'
            '    "素材形式": "...", "Hook类型": "...", "Hook具体表达方式": "...", "Hook抗划走原因": "...",\n'
            '    "Hook对应Persona": "...", "投放意图": "...", "核心信息主张": "...", "主张类型": "...",\n'
            '    "本质卖点": "...", "主要Persona": "...", "是否具备问题证明结果结构": "完整 或 部分（缺少：...）",\n'
            '    "是否包含社会证明": "...", "是否排除某类人群": "是（排除了...） 或 否（...）",\n'
            '    "是否前三秒出现产品": "...", "广告感判断": "...", "CTA类型": "...", "适合投放阶段": "..."\n'
            '  },\n'
            '  "transferable_formulas": [\n'
            '    {"title": "公式1：...", "structure_formula": "...", "funnel_stage": "...", "why_it_works": "...", "our_script_example": "..."},\n'
            '    {"title": "公式2：...", "structure_formula": "...", "funnel_stage": "...", "why_it_works": "...", "our_script_example": "..."}\n'
            '  ],\n'
            '  "pitfalls_to_avoid": ["必避误区1", "必避误区2", "必避误区3"],\n'
            '  "ai_image_edit_prompt": "【方式A：传原图给 ChatGPT/Gemini 改图】...\\n\\n【方式B：Midjourney/Flux 英文重绘 Prompt】...",\n'
            '  "copy_prescriptions": [\n'
            f"{trio_json_hint}\n"
            "  ]\n"
            "}"
        )
        ai_out = router.generate_json(
            prompt,
            system_prompt=sys_prompt,
            image_bytes=image_bytes,
            use_pro=(mode == "COMPETITOR_TEARDOWN"),
            reasoning_effort=None,
        )
        if ai_out:
            result_obj["ai_live_powered"] = True
            result_obj["ai_model_used"] = router.public_status()["pro_model" if mode == "COMPETITOR_TEARDOWN" else "model"]
            det_hard_fixes = [f for f in result_obj["must_fix_points"] if f.startswith("【违规必改】") or f.startswith("【撞图必改】")]
            if ai_out.get("headline_verdict_cn"):
                ai_verdict = str(ai_out["headline_verdict_cn"]).replace("体检通过", "存在必改项" if hard_cnt > 0 else "体检通过")
                if hard_cnt > 0 and "必改" not in ai_verdict and "违规" not in ai_verdict:
                    ai_verdict = f"触发 {hard_cnt} 项必改红线：{ai_verdict}"
                result_obj["headline_verdict_cn"] = ai_verdict
            if ai_out.get("detected_elements_summary_cn"):
                result_obj["detected_elements_summary_cn"] = str(ai_out["detected_elements_summary_cn"])
            if ai_out.get("visual_anchor_cn"):
                result_obj["visual_anchor_cn"] = str(ai_out["visual_anchor_cn"]).strip()[:120]
            if isinstance(ai_out.get("keep_good_points"), list) and ai_out["keep_good_points"]:
                result_obj["keep_good_points"] = [str(x) for x in ai_out["keep_good_points"][:4]]
            if isinstance(ai_out.get("must_fix_points"), list) and ai_out["must_fix_points"]:
                merged_fixes = list(det_hard_fixes)
                for x in ai_out["must_fix_points"]:
                    sx = str(x)
                    if sx not in merged_fixes:
                        merged_fixes.append(sx)
                result_obj["must_fix_points"] = merged_fixes[:6]
                result_obj["visual_tweak_instructions"] = result_obj["must_fix_points"][:3]
            if isinstance(ai_out.get("twenty_dim_teardown"), dict) and ai_out["twenty_dim_teardown"]:
                merged_20 = dict(result_obj["twenty_dim_teardown"])
                for dk, dv in ai_out["twenty_dim_teardown"].items():
                    if dv is not None and str(dv).strip():
                        merged_20[str(dk)] = str(dv).strip()
                result_obj["twenty_dim_teardown"] = merged_20
            if isinstance(ai_out.get("transferable_formulas"), list) and ai_out["transferable_formulas"]:
                valid_f = [
                    {
                        "title": str(f.get("title") or "可迁移创意公式"),
                        "structure_formula": str(f.get("structure_formula") or ""),
                        "funnel_stage": str(f.get("funnel_stage") or "TOF / MOF"),
                        "why_it_works": str(f.get("why_it_works") or ""),
                        "our_script_example": str(f.get("our_script_example") or ""),
                    }
                    for f in ai_out["transferable_formulas"][:3]
                    if isinstance(f, dict) and f.get("structure_formula")
                ]
                if valid_f:
                    result_obj["transferable_formulas"] = valid_f
            if isinstance(ai_out.get("pitfalls_to_avoid"), list) and ai_out["pitfalls_to_avoid"]:
                result_obj["pitfalls_to_avoid"] = [str(p) for p in ai_out["pitfalls_to_avoid"][:4] if str(p).strip()]
            if ai_out.get("ai_image_edit_prompt"):
                result_obj["ai_image_edit_prompt"] = str(ai_out["ai_image_edit_prompt"])
            if isinstance(ai_out.get("copy_prescriptions"), list) and ai_out["copy_prescriptions"]:
                all_site_doms = collect_all_site_domains(reg)
                is_es_lang = "西" in str(c_rule.get("default_lang_tag") or "")

                def _parse_lab_copies(raw_list: list[Any]) -> list[dict[str, str]]:
                    out_list: list[dict[str, str]] = []
                    used_codes: set[str] = set()
                    for idx_c, c in enumerate(raw_list[:3]):
                        if not isinstance(c, dict) or not c.get("primary_text"):
                            continue
                        pt_raw = sanitize_ad_copy_prohibitions(str(c.get("primary_text") or ""), all_site_doms, is_spanish=is_es_lang)
                        hl_raw = sanitize_ad_copy_prohibitions(str(c.get("headline_text") or ""), all_site_doms, is_spanish=is_es_lang)
                        ds_raw = sanitize_ad_copy_prohibitions(str(c.get("description_text") or ""), all_site_doms, is_spanish=is_es_lang)
                        if not pt_raw:
                            continue
                        scan_c = scan_deterministic_compliance_and_duplicates(
                            reg, site_id=eff_site_id, combined_text=f"{pt_raw}\n{hl_raw}\n{ds_raw}"
                        )
                        if scan_c["hard_violations"]:
                            continue
                        slot_meta = selected_trio[idx_c % len(selected_trio)]
                        cand_code = str(c.get("style_code") or slot_meta["style_code"]).strip().upper()
                        if cand_code in used_codes:
                            cand_code = slot_meta["style_code"]
                        used_codes.add(cand_code)
                        meta_ref = ANGLE_BY_CODE.get(cand_code) or slot_meta
                        badge = str(c.get("style_badge") or meta_ref["style_badge"]).strip()
                        out_list.append(
                            {
                                "style_code": cand_code,
                                "style_badge": badge,
                                "intensity": str(copy_intensity or "AGGRESSIVE").strip().upper(),
                                "angle": str(c.get("angle") or f"{badge}（{meta_ref['angle_title_cn']}）").strip(),
                                "primary_text": pt_raw,
                                "headline_text": hl_raw,
                                "description_text": ds_raw,
                            }
                        )
                    return out_list

                valid_copies = _parse_lab_copies(ai_out["copy_prescriptions"])
                if valid_copies:
                    homog_audit = audit_generated_copies_for_homogenization(valid_copies, copy_memory)
                    if homog_audit["needs_rewrite"]:
                        rewrite_prompt = build_targeted_dedup_rewrite_prompt(
                            original_prompt=(
                                f"目标市场：{target_country}（语言：{c_rule.get('default_lang_tag') or '英文'}）| 品牌：{brand}\n"
                                f"{anti_homo_block}\n{DUAL_COPY_PROHIBITION_PROMPT_CN}\n"
                                '请仅返回严格 JSON：{"visual_anchor_cn": "...", "copy_prescriptions": ['
                                + trio_json_hint
                                + "]}"
                            ),
                            draft_copies=valid_copies,
                            audit_report=homog_audit,
                            selected_trio=selected_trio,
                        )
                        rw_out = router.generate_json(
                            rewrite_prompt,
                            system_prompt=sys_prompt,
                            image_bytes=image_bytes,
                            use_pro=False,
                            reasoning_effort="low",
                        )
                        if isinstance(rw_out, dict) and isinstance(rw_out.get("copy_prescriptions"), list):
                            rw_valid = _parse_lab_copies(rw_out["copy_prescriptions"])
                            if rw_valid:
                                rw_audit = audit_generated_copies_for_homogenization(rw_valid, copy_memory)
                                if rw_audit["max_similarity"] <= homog_audit["max_similarity"]:
                                    valid_copies = rw_valid
                    # Pad any missing slot (<3) from matched diverse fallback instead of discarding valid LLM copies
                    if len(valid_copies) < 3:
                        existing_codes = {x["style_code"] for x in valid_copies}
                        for fb_item in copy_prescriptions:
                            if len(valid_copies) >= 3:
                                break
                            if fb_item.get("style_code") not in existing_codes:
                                valid_copies.append(fb_item)
                                existing_codes.add(str(fb_item.get("style_code") or ""))
                    result_obj["copy_prescriptions"] = valid_copies[:3]
                    result_obj["prefill_for_link_page"].update(
                        {
                            "primary_text": valid_copies[0]["primary_text"],
                            "headline_text": valid_copies[0]["headline_text"],
                            "description_text": valid_copies[0]["description_text"],
                        }
                    )
            all_site_doms_final = collect_all_site_domains(reg)
            is_es_final = "西" in str(c_rule.get("default_lang_tag") or "")
            result_obj["copy_prescriptions"] = [
                sanitize_copy_dict_prohibitions(cp_it, all_site_doms_final, is_spanish=is_es_final)
                for cp_it in (result_obj.get("copy_prescriptions") or [])
            ]
            if isinstance(result_obj.get("prefill_for_link_page"), dict):
                result_obj["prefill_for_link_page"] = sanitize_copy_dict_prohibitions(
                    result_obj["prefill_for_link_page"], all_site_doms_final, is_spanish=is_es_final
                )
            if isinstance(result_obj.get("transferable_formulas"), list):
                result_obj["transferable_formulas"] = [
                    sanitize_copy_dict_prohibitions(fm_it, all_site_doms_final, is_spanish=is_es_final)
                    for fm_it in result_obj["transferable_formulas"]
                ]

            # Stage 2: Unrestricted Strategy Report synthesis (full LLM prose on COMPETITOR_TEARDOWN, instant structured assembly otherwise)
            td = result_obj["twenty_dim_teardown"]
            if mode == "COMPETITOR_TEARDOWN":
                stage2_sys = (
                    "你是跨境多肽品牌首席创意策略官。请基于 Stage 1 提取的 20 维拆解结果与我方真实在售货盘，撰写一份深度《竞品素材综合策略与可迁移落地报告》（纯正 Markdown，约 1200~2000 字）：\n"
                    "包含三章：\n"
                    "## 一、竞品广告整体策略洞察（Hook心理、本质卖点、人群筛选与排除机制、BOF卖点前置至TOF漏斗逻辑、结构缺失点）\n"
                    "## 二、3套可迁移创意公式（每套含 📐结构公式、🎯适用阶段、✅有效原因、💬贴合我方品牌的实拍/设计脚本）\n"
                    "## 三、针对我方品牌的落地建议（TOP3优先测试形式、Angle A/B/C中英双语Hook库、TOF/MOF/BOF打法矩阵表、3大必避误区）\n\n"
                    f"{GUARD_PLAIN_CHINESE_CN}\n\n"
                    f"{GUARD_PEPTIDE_AD_COMPLIANCE_CN}\n\n"
                    f"{GUARD_EPISTEMIC_HONESTY_CN}\n"
                    "- 严禁把审核域名写成产品品牌名或放进任何示范 Hook/广告文案。"
                )
                stage2_usr = (
                    f"我方对客品牌：{brand}（切勿将任何域名写入示范文案）| 在售核心SKU：{json.dumps(sku_brief, ensure_ascii=False)}\n"
                    f"Stage 1 20维定性提取：{json.dumps(td, ensure_ascii=False)}\n"
                    f"同品类百天同行参考：{json.dumps(peer_brief, ensure_ascii=False)}"
                )
                s2_md = router.generate_text(stage2_usr, system_prompt=stage2_sys, use_pro=True, reasoning_effort=None)
                if s2_md and len(s2_md.strip()) >= 80:
                    result_obj["strategy_report_md"] = sanitize_ad_copy_prohibitions(
                        s2_md.strip(), all_site_doms_final, is_spanish=is_es_final
                    )
            else:
                result_obj["strategy_report_md"] = (
                    "### 一、20维策略与漏斗筛客洞察\n"
                    f"- **抗划走心理机制**：{td.get('Hook抗划走原因', '-')}\n"
                    f"- **本质卖点与主张**：{td.get('本质卖点', '-')}（表面主张：{td.get('核心信息主张', '-')}）\n"
                    f"- **人群前置筛选**：{td.get('是否排除某类人群', '-')} | **结构完整度**：{td.get('是否具备问题证明结果结构', '-')}\n"
                    f"- **建议漏斗阶段**：{td.get('适合投放阶段', '-')}\n\n"
                    "### 二、可迁移创意公式\n"
                    + "\n".join(
                        f"- **{f['title']}**（{f['funnel_stage']}）：`{f['structure_formula']}` → {f['our_script_example']}"
                        for f in result_obj["transferable_formulas"]
                    )
                    + "\n\n### 三、必避创意误区\n"
                    + "\n".join(f"- ⚠️ {p}" for p in result_obj["pitfalls_to_avoid"])
                )

    evidence = make_evidence_trace(
        summary_reason_cn=summary_reason,
        formula_breakdown=[
            {"label": d["dim"], "raw_value": d["note"], "weight": 0.25, "contribution": d["score"]}
            for d in result_obj["four_dim_breakdown"]
        ],
        cited_ads=cited_ads,
        cited_orders=cited_orders,
        cited_visitors=cited_visitors,
        cited_benchmarks=cited_benchmarks,
        viewer_role=viewer_role,
    )

    now = utc_now_iso()
    con.execute(
        """
        INSERT INTO creative_lab_analyses (
            analysis_id, user_id, site_id, scene_mode, source_cr_id,
            image_path, image_md5, image_phash, input_payload_json, result_json, evidence_trace_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            analysis_id,
            user_id,
            eff_site_id,
            mode,
            source_cr_id,
            saved_rel_path,
            img_md5,
            img_phash,
            json.dumps(
                scrub_pii_payload(
                    {
                        "target_country": target_country,
                        "primary_text": primary_text,
                        "headline_text": headline_text,
                        "description_text": description_text,
                    }
                ),
                ensure_ascii=False,
            ),
            json.dumps(result_obj, ensure_ascii=False),
            json.dumps(evidence, ensure_ascii=False),
            now,
        ),
    )
    con.commit()

    return {
        "ok": True,
        "analysis_id": analysis_id,
        "quota_consumed": 0,
        "injected_memory_ids": mem_ids,
        "uploaded_thumbnail_url": f"/api/media/lab/{analysis_id}" if saved_rel_path else None,
        "result": result_obj,
        "evidence_trace": evidence,
        "created_at": now,
    }


def list_creative_lab_history(con: sqlite3.Connection, user_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    """Return Creative Lab history enriched with live `spawned_global_cr_id` horse-race outcome feedback."""
    where = "WHERE user_id = ?" if user_id else ""
    params: list[Any] = [user_id, limit] if user_id else [limit]
    rows = con.execute(
        f"SELECT * FROM creative_lab_analyses {where} ORDER BY created_at DESC LIMIT ?",
        params,
    ).fetchall()

    # Load live horse-race map only if any lab record has spawned a live creative
    spawned_ids = {str(r["spawned_global_cr_id"]) for r in rows if r["spawned_global_cr_id"]}
    hr_by_cr: dict[str, dict[str, Any]] = {}
    if spawned_ids:
        try:
            from ..engines.horse_race_engine import build_horse_race_war_room

            target_site_ids = sorted({cid.split("_", 1)[0] for cid in spawned_ids if "_" in cid})
            war = build_horse_race_war_room(
                DynamicRegistry(con),
                site_ids=target_site_ids if target_site_ids else None,
                viewer_role="BUYER",
            )
            for cr_item in (war.get("all_scored_creatives") or []):
                hr_by_cr[str(cr_item["global_cr_id"])] = cr_item
        except Exception:
            hr_by_cr = {}

    out = []
    for r in rows:
        d = dict(r)
        d["result"] = json.loads(d.get("result_json") or "{}")
        ev_raw = json.loads(d.get("evidence_trace_json") or "{}")
        if user_id is not None and isinstance(ev_raw, dict):
            ev_raw = scrub_evidence_for_role(ev_raw, "BUYER")
            d["evidence_trace_json"] = json.dumps(ev_raw, ensure_ascii=False)
        d["evidence_trace"] = ev_raw
        d["uploaded_thumbnail_url"] = f"/api/media/lab/{d['analysis_id']}" if d.get("image_path") else None
        sp_id = d.get("spawned_global_cr_id")
        if sp_id:
            hr = hr_by_cr.get(str(sp_id))
            if hr:
                d["spawned_creative_outcome"] = {
                    "global_cr_id": sp_id,
                    "store_cr_code": hr.get("store_cr_code"),
                    "verdict_code": hr.get("verdict_code"),
                    "verdict_badge_cn": hr.get("verdict_badge_cn"),
                    "cpqi_usd": hr.get("cpqi_usd"),
                    "spend_usd": hr.get("spend_usd"),
                    "qualified_high_intent_cnt": hr.get("qualified_high_intent_cnt"),
                    "paid_orders_cnt": hr.get("paid_orders_cnt"),
                    "score_personal": hr.get("score_personal"),
                }
            else:
                cv = con.execute(
                    "SELECT global_cr_id, store_cr_code, lifecycle_state FROM creatives_vault WHERE global_cr_id = ?",
                    (sp_id,),
                ).fetchone()
                if cv:
                    d["spawned_creative_outcome"] = {
                        "global_cr_id": cv["global_cr_id"],
                        "store_cr_code": cv["store_cr_code"],
                        "verdict_code": "PENDING_LAUNCH",
                        "verdict_badge_cn": "🆕 已发号待上新",
                        "cpqi_usd": None,
                        "spend_usd": 0.0,
                        "qualified_high_intent_cnt": 0,
                        "paid_orders_cnt": 0,
                    }
        out.append(d)
    return out


PRESET_COMMERCIAL_POSTER_TEMPLATE = (
    "Create a high-converting 1:1 square (1024x1024) commercial social feed advertisement poster for '{brand} PEPTIDES' "
    "using a crisp 5-zone commercial poster composition (bold graphic ad poster + photorealistic 3D studio product rendering, rich depth — NOT a bare plain snapshot):\n"
    "1. [ZONE 1 - TOP BRAND HEADER]: Clean molecular icon + '{brand} PEPTIDES' header + bold sans-serif headline.\n"
    "2. [ZONE 2 - SUBHEADLINE & PROMO BADGE]: Clear value proposition + realistic metallic badge matching live store promo ({promo_note}; NEVER invent fake percentage discounts or free samples).\n"
    "3. [ZONE 3 - DEPTH BACKGROUND]: Modern illuminated biotech cleanroom / cold-chain warehouse / precision HPLC lab backdrop with sharp rim lighting.\n"
    "4. [ZONE 4 - HERO PRODUCT]: Foreground clear glass lyophilized vials (bottom 1/3 showing crisp white freeze-dried powder cake) or 10-vial blister kit tray; each vial label strictly displays 3 legible lines: '{brand}' + real SKU code ({sku_hint}) + mg spec, zero cramped micro-text.\n"
    "5. [ZONE 5 - BOTTOM 4-ICON TRUST BAR]: Clean horizontal framed bar reading '99%+ Batch COA | Cold-Chain Stock | 5-8 Day US Delivery | Direct Online Order'.\n"
    "STRICT EXCLUSIONS: NO syringes, NO needles, NO human skin/body before-after, NO full prescription drug names, NO green WhatsApp inquiry bar.\n"
)


def generate_creative_lab_image(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    user_id: str,
    viewer_role: str = "BUYER",
    site_id: str | None = None,
    edit_prompt: str = "",
    lab_analysis_id: str | None = None,
    target_country: str = "US",
    model_override: str | None = None,
) -> dict[str, Any]:
    """On-demand Nano Banana commercial poster generation (`POST /api/creative-lab/generate-image`).
    NEVER auto-triggered during creative analysis — invoked ONLY when the user clicks `[点击生成图片]`.
    Combines preset 5-zone 1:1 commercial poster template + user/AI edit prompt + site brand rules,
    saves safely under `data/uploads/nano_banana/`, and registers a reusable `creative_lab_analyses` ID
    for zero-reupload handoff to 【生成投放链接】.
    """
    reg = DynamicRegistry(con)
    site = reg.get_site(site_id) if site_id else None
    if not site:
        allowed = reg.get_user_active_site_ids(user_id, viewer_role)
        site = reg.get_site(allowed[0]) if allowed else (reg.list_sites(active_only=True)[0] if reg.list_sites(active_only=True) else None)
    eff_site_id = site["site_id"] if site else None
    brand = str((site or {}).get("current_brand_name") or "VialCove").strip()

    promo_note = "transparent factory-direct tiered pricing"
    raw_promos = (site or {}).get("active_promos_json")
    if raw_promos:
        try:
            po = json.loads(raw_promos) if isinstance(raw_promos, str) else raw_promos
            if isinstance(po, dict) and po.get("tiers"):
                promo_note = " / ".join(str(t) for t in po["tiers"][:3])
        except ValueError:
            pass

    demand = rank_skus_by_market_demand_and_margin(reg, country_code=target_country, viewer_role=viewer_role)
    top_sku_codes = [s["sku_code"] for s in demand["recommended_top_skus"][:3]] or ["RT40", "TR30", "NAD100"]

    ref_bytes: bytes | None = None
    ref_mime = "image/png"
    parent_primary_text = ""
    parent_headline = ""
    parent_desc = ""
    clean_lab_id = str(lab_analysis_id or "").strip() or None
    if clean_lab_id:
        lab_row = con.execute(
            "SELECT user_id, site_id, image_path, result_json FROM creative_lab_analyses WHERE analysis_id = ?",
            (clean_lab_id,),
        ).fetchone()
        if lab_row:
            if viewer_role != "ADMIN" and str(lab_row["user_id"]) != str(user_id):
                raise PermissionError("无权引用他人审图记录进行生图")
            rel_img = str(lab_row["image_path"] or "").strip()
            if rel_img:
                cand_path = (settings.root_dir.resolve() / rel_img).resolve()
                if cand_path.is_relative_to(settings.root_dir.resolve()) and cand_path.exists():
                    ref_bytes = cand_path.read_bytes()
                    ref_mime = "image/jpeg" if cand_path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
            try:
                res_j = json.loads(lab_row["result_json"] or "{}")
                pf = res_j.get("prefill_for_link_page") or {}
                parent_primary_text = str(pf.get("primary_text") or "")
                parent_headline = str(pf.get("headline_text") or "")
                parent_desc = str(pf.get("description_text") or "")
                if not edit_prompt.strip() and res_j.get("ai_image_edit_prompt"):
                    edit_prompt = str(res_j["ai_image_edit_prompt"])
            except ValueError:
                pass

    preset_block = PRESET_COMMERCIAL_POSTER_TEMPLATE.format(
        brand=brand,
        promo_note=promo_note,
        sku_hint=", ".join(top_sku_codes),
    )
    final_prompt = (
        f"{preset_block}\n"
        f"SPECIFIC EDIT / CREATIVE BRIEF FOR THIS POSTER:\n"
        f"{(edit_prompt or '').strip() or 'Generate a sharp 1:1 commercial poster matching the brand and SKU specs above.'}"
    )

    router = LLMRouter(settings)
    gen_res = router.generate_image_nano_banana(
        final_prompt,
        reference_image_bytes=ref_bytes,
        reference_mime=ref_mime,
        model_override=model_override,
        output_subdir="nano_banana",
    )
    if not gen_res.get("ok"):
        return {
            "ok": False,
            "error": gen_res.get("error") or "生图失败",
            "model": gen_res.get("model") or router.public_status().get("image_model"),
            "prompt_used": final_prompt,
        }

    # Register generated poster as a first-class reusable `creative_lab_analyses` artifact for 1-click preview & link studio handoff
    gen_analysis_id = f"NBG_{uuid.uuid4().hex[:10]}"
    rel_path = str(gen_res["rel_path"])
    abs_gen = (settings.root_dir.resolve() / rel_path).resolve()
    raw_gen = abs_gen.read_bytes() if abs_gen.exists() else b""
    g_md5, g_phash = compute_bytes_md5_and_phash(raw_gen) if raw_gen else (None, None)
    now = utc_now_iso()
    inferred_l1 = _infer_draft_l1_tags(f"{parent_primary_text} {edit_prompt}", top_sku_codes)
    prefill = {
        "lab_analysis_id": gen_analysis_id,
        "uploaded_thumbnail_url": f"/api/media/lab/{gen_analysis_id}",
        "site_id": eff_site_id,
        "target_country": target_country,
        "primary_text": parent_primary_text,
        "headline_text": parent_headline,
        "description_text": parent_desc,
        **inferred_l1,
    }
    con.execute(
        """
        INSERT INTO creative_lab_analyses (
            analysis_id, user_id, site_id, scene_mode, source_cr_id,
            image_path, image_md5, image_phash, input_payload_json, result_json, evidence_trace_json, created_at
        ) VALUES (?, ?, ?, 'NANO_BANANA_IMAGE_GEN', ?, ?, ?, ?, ?, ?, '{}', ?)
        """,
        (
            gen_analysis_id,
            user_id,
            eff_site_id,
            clean_lab_id,
            rel_path,
            g_md5,
            g_phash,
            json.dumps({"edit_prompt": edit_prompt[:1500], "model": gen_res["model"], "target_country": target_country}, ensure_ascii=False),
            json.dumps({"generated_image_url": f"/api/media/lab/{gen_analysis_id}", "prefill_for_link_page": prefill, "model": gen_res["model"]}, ensure_ascii=False),
            now,
        ),
    )
    con.commit()

    return {
        "ok": True,
        "generated_analysis_id": gen_analysis_id,
        "image_url": f"/api/media/lab/{gen_analysis_id}",
        "download_filename": gen_res["filename"],
        "mime_type": gen_res["mime_type"],
        "model": gen_res["model"],
        "latency_ms": gen_res["latency_ms"],
        "file_size_bytes": gen_res["file_size_bytes"],
        "prompt_used": final_prompt,
        "prefill_for_link_page": prefill,
        "created_at": now,
    }
