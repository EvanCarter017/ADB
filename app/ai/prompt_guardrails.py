"""Unified Role-Aware Composable AI Prompt Guardrails (`app/ai/prompt_guardrails.py`).

Single source of truth replacing cross-module monolithic boilerplate so:
- `ADMIN` gets full financial margin / POAS visibility while `BUYER` stays strictly COGS/POAS-isolated;
- Normal media-buyer language (`ABO`, `CBO`, `CTR`, `CPM`, `ROAS`, `UTC-8`) is allowed while raw DB tokens,
  `X/10` health scores, `0-100` scores, and `S/A/B/C` opaque grades are strictly banned;
- Peptide compliance strictly aligns with live `compliance_and_brand_lexicon` & active `domain_rule_memory`
  (zero URLs/domains, zero BNPL/installments, hard-block medical/GLP/syringe/body-comparison, while protecting
  compliant `>=99% COA`, `10-Vial Kits`, and `NAD100/GHK50/LIPOC/BPC10/TR/RT/SM` product codes);
- 48h US new-creative guard, shadow-throttling exemption (`CPM >= 2.2x` account avg + `CTR < 0.7%`),
  dead-asset protection, legacy-unbound one-way isolation, and missing-CSV zero-spend protection stay aligned.
"""
from __future__ import annotations

# 1. Plain business Chinese & zero opaque scores/grades/DB tokens
GUARD_PLAIN_CHINESE_CN = (
    "【语言与输出红线】：\n"
    "- 全程使用直白、干练的跨境投手业务中文；严禁暴露任何数据库列名、代码变量、内部状态码或毫秒耗时"
    "（如 `is_operable`、`global_cr_id`、`store_cr_code`、`LEGACY_UNBOUND`、`BOUND_VERIFIED`、"
    "`UNATTRIBUTED`、`UNREGISTERED`、`is_unregistered_wild`、`AUTO_SQL`、`b2b_persona_score`、`CPQI`、`cited_ads` 等），"
    "严禁罗列 18 位长串数字 ID，不要在正文首行重复打印报告大标题。\n"
    "- 允许自然使用投手日常标准术语（如 `ABO`、`CBO`、`CTR`、`CPM`、`ROAS`、`UTC-8`），"
    "严禁输出 `X/10` 健康度打分、`0-100` 能力打分或 `S/A/B/C` 神秘评级。"
)


# 2. Role-aware financial visibility & strict BUYER RBAC isolation
def build_role_finance_guard(role: str | None) -> str:
    if str(role or "").strip().upper() == "ADMIN":
        return (
            "【主管全局财务视野】：\n"
            "- 当前服务对象为投放主管/业务负责人：对外统一称单均成本基准为「预警线」；"
            "允许并鼓励穿透分析含号商点位的真实总支出、SKU 拿货成本档位、扣费后账面/当期现金毛利及现金毛利回报比（POAS），直指真实净盈亏。"
        )
    return (
        "【投手财务脱敏红线（最高优先级）】：\n"
        "- 当前服务对象为一线投手：对外统一称单均成本阈值为「预警线」（严禁出现「保本线 / 保本成本 / 盈亏平衡」字样）；"
        "严禁在任何文字或表格中提及工厂进货成本（COGS）、毛利额、净利润或现金回报比（POAS），"
        "统一仅使用面板广告花费、首单实收销售额、账面营收 ROAS 与预警线单均成本。"
    )


# 3. Asset operability, legacy-unbound isolation, missing-CSV guard & 48h protection with shadow-throttling exemption
GUARD_OPERABILITY_AND_48H_CN = (
    "【资产状态与防误杀红线】：\n"
    "- 死户防鞭尸：凡标记为已封禁/停用的历史账户或旧站，严禁下达「关停、调预算、换链接」等操作指令；"
    "旧户赢家仅提炼卖点供当前在投活户换皮重拍，亏损仅作避坑总结。\n"
    "- 老站防误杀：老站未绑追踪码的历史记录若点击率达标但账面 0 成交，可能存在私域漏记，严禁直接判死刑，仅提示可在活户绑新追踪码小预算重测。\n"
    "- 未导表防算假成本：若已有站内实付订单但对应时段广告花费为 `$0.00`（尚未上传花费 CSV），"
    "必须写明「待上传最新花费报表后核算单均成本」，严禁写出「单均成本 `$0.00`」或「比预警线省 `$XX`」。\n"
    "- 美区新图 48 小时保护与软风控豁免：美区 30% 测试池新图未跑满 `48 小时` 且外链点击率 `>= 0.8%`、进站率 `>= 75%` 时，"
    "严禁仅因首日 0 实付提前乱关（唯独花费已达本国早盘线如美区 `$22` / 波多黎各 `$18`，且千展成本飙至同户均值 `2.2 倍` 以上同时点击率 `< 0.7%` 的擦边软风控废片可提前止损）。"
)


# 4. Peptide ad copy dual prohibitions & exact live-lexicon compliance boundary
GUARD_PEPTIDE_AD_COMPLIANCE_CN = (
    "【广告文案双禁令与多肽精确合规边界】：\n"
    "- 禁令 A（零域名/零 URL）：所有广告正文、标题、副标题或改写建议严禁出现任何独立站域名或网址"
    "（含 `.com/.net/.org/.shop/.store/.io`、`http`、`www` 等），行动号召统一引导点击下方按钮"
    "（如 `Tap 'Shop Now' below` / `Toca 'Comprar ahora' abajo`）。\n"
    "- 禁令 B（零分期承诺）：我方独立站不提供任何分期付款 / 先买后付（BNPL）通道！严禁出现 `Klarna`、`Afterpay`、`Affirm`、"
    "`Clearpay`、`Sezzle`、`Zip Pay`、`Pay in 4`、`4-Pay`、`4 pagos`、`installment`、`split payment`、`BNPL`、`分期付款`、`先买后付` 等虚假承诺；"
    "仅可提真实支持的信用卡/借记卡直付与 `Apple Pay`。\n"
    "- 硬封禁词（绝对禁用）：严禁直白减肥/治病词（`slimming`、`weight loss`、`lose weight`、`fat burn`、`cure`、`treat`、`FDA approved`）、"
    "GLP 处方药全称及商品名（`Semaglutide`、`Tirzepatide`、`Retatrutide`、`Ozempic`、`Wegovy`、`Mounjaro`、`Zepbound`）、"
    "注射器械词（`syringe`、`needle`、`injection`、`subcutaneous`）及量腰软尺/身材对比/赤裸肌肉画面。\n"
    "- 正向合规可用武器（核心打法，严禁误杀）：优先采用圈内规格代号（`NAD100`、`GHK50`、`LIPOC`、`BPC10` / `BPC-157`、`TR20/30`、`RT20/40`、`SM10`）、"
    "`10-Vial Lyophilized Kits`（10 支装西林瓶 / 无药名彩盖盒实拍）、`HPLC >=99% Batch COA Verified`（批次纯度检测背书），"
    "以合规门面稳健过审，后端承接官网透明直购或 WhatsApp 私域批发。\n"
    "- 波多黎各（PR）专线物流与合规时效口径：主打「直航波多黎各免岛屿附加费、满 `$285` 免运费、全程冷链保护」，"
    "时效承诺统一写为稳妥真实的 **7–11 个工作日（7–11 días）**，严禁承诺偏激进的 5–8 天时效以防催单客诉与争议拒付。"
)


# 5. Epistemic honesty, cold-start grounding & black-box discipline
GUARD_EPISTEMIC_HONESTY_CN = (
    "【数据溯源与黑箱边界】：\n"
    "- 引用指标必须 100% 源自输入实盘数据，所有漏斗转化与成交率严格仅统计独立站首单实付（不含老客/私域回购）；"
    "当历史结案样本、正负案例或客服原声为空（冷启动期）时，如实基于当前漏斗与团队操盘铁律推导，严禁伪造历史胜率或在小样本下编造「预计每周多出 XX 单」的算命数字。\n"
    "- 严禁把高千展或不起量武断归因为平台内部检索层名词；涉及竞价池偏好的推断须标注【业务工作假设】，一切以实盘单均成本、站内高意向成本与真实回款为准。"
)


# Canonical visual/tier/layout enums shared across recommender prompts so System & User never drift
CANONICAL_TARGET_TIER_ENUM_CN = "适合诊所实验室采购 | 适合整盒批发进货 | 适合科研直购"
CANONICAL_LAYOUT_TYPE_ENUM_CN = "上下背书条海报 | 10支装主图 | 痛点对比图 | 阶梯价目卡"


def compose_guardrails(
    *,
    role: str | None = "BUYER",
    include_finance: bool = True,
    include_operability: bool = True,
    include_ad_compliance: bool = False,
    include_epistemic: bool = True,
) -> str:
    """Compose a compact, non-contradictory guardrail block tailored to the caller's role and task."""
    parts = [GUARD_PLAIN_CHINESE_CN]
    if include_finance:
        parts.append(build_role_finance_guard(role))
    if include_operability:
        parts.append(GUARD_OPERABILITY_AND_48H_CN)
    if include_ad_compliance:
        parts.append(GUARD_PEPTIDE_AD_COMPLIANCE_CN)
    if include_epistemic:
        parts.append(GUARD_EPISTEMIC_HONESTY_CN)
    return "\n\n".join(parts)
