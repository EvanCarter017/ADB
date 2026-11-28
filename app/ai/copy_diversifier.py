"""Anti-Homogenization Ad Copy Diversification Engine (`app/ai/copy_diversifier.py`).

Solves cross-creative & cross-site copy homogenization across all 3 Ad Brain copy pipelines:
1. `pre_launch_gate.py` -> `generate_companion_copy_for_creative` (生成/重新生成配套文案)
2. `pre_launch_gate.py` -> `precheck_creative_readonly` (生链前只读预检)
3. `creative_analyzer.py` -> `analyze_creative_standalone` & `_three_copy_prescriptions` (素材解析改优)

Design Pillars (confirmed by user):
- 1.A: Completely unlocks the legacy fixed 3-template lock via a 12-archetype dynamic angle & structure pool
       (Group A structured narrative/value, Group B proof/fulfillment/offer/Q&A, Group C punchy micro-hooks),
       grounded strictly in the uploaded image's unique visual elements (`visual_anchor_cn`) + store real SKUs.
- 2.A: Cross-site + same-site anti-repetition memory (same creative's prior version + same site last 8 +
       peer sister sites last 8) + hard cliché banlist + post-generation lexical overlap guard with 1-shot rewrite.
- 3.A: Supports optional lightweight buyer `direction_hint` while keeping 1-click zero-friction auto-rotation.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from typing import Any

from .compliance_scanner import sanitize_copy_dict_prohibitions


# ---- 1. Hard Cliché Banlist (overused boilerplate phrases seen in live DB) ----
CLICHE_BAN_EN: tuple[str, ...] = (
    "Stop paying ... middleman markups",
    "Why pay $300+ per single kit",
    "Whether you need individual vials or...",
    "Whether your facility needs...",
    "Skip the broker fees",
    "Pure specs. Factory-direct numbers.",
    "FRESH LOT DISPATCHING NOW",
    "unlocks true factory-direct pricing",
    "wreck your lab budget",
)

CLICHE_BAN_ES: tuple[str, ...] = (
    "¿Todavía pagando sobreprecios de revendedores",
    "¿Pagando 3x más por los mismos kits",
    "Corta al intermediario",
    "LOTE FRESCO EN STOCK",
)

CLICHE_DETECT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"stop\s+paying\s+(?:\d+%?|massive|insane|huge|300%|400%)\s+(?:middleman|reseller|broker)\s+markup", re.I),
    re.compile(r"why\s+pay\s+\$?\d+\+?\s+per\s+single\s+kit", re.I),
    re.compile(r"whether\s+(?:you|your\s+(?:facility|lab))\s+needs?\s+(?:single|individual)\s+vials", re.I),
    re.compile(r"skip\s+the\s+(?:broker|middleman)\s+fees", re.I),
    re.compile(r"pure\s+specs\.\s*factory[\-\s]direct\s+numbers", re.I),
    re.compile(r"fresh\s+lot\s+dispatching\s+now", re.I),
    re.compile(r"¿\s*(?:todav[ií]a\s+pagando\s+sobreprecios|pagando\s+3x\s+m[aá]s)", re.I),
    re.compile(r"corta\s+al\s+intermediario", re.I),
    re.compile(r"lote\s+fresco\s+en\s+stock", re.I),
)


# ---- 2. Dynamic 12-Archetype Angle & Structure Pool (3 Orthogonal Groups) ----
# Group A: Structured value/narrative/argument (>=3 paragraphs separated by \n\n)
# Group B: Proof/fulfillment/offer/Q&A (scannable mid-length, distinct structure)
# Group C: High-CTR micro/shorthand/pattern-interrupt (2-5 punchy lines)
COPY_ANGLE_POOL: list[dict[str, Any]] = [
    # ---- Group A ----
    {
        "group": "A",
        "style_code": "VISUAL_ANCHOR_DEEPDIVE",
        "style_badge": "看图主推·单品深挖体",
        "angle_title_cn": "看图直击 · 主推规格深度拆解",
        "structure_guide_cn": "3 段式清晰排版（每段空一行）：第1段直接点名当前画面最核心的 SKU/规格或视觉亮点；第2段说明为何复购买盘集中在这一规格（纯度批次/包装/适用采购节奏）；第3段给出无门槛下单行动号召。",
        "tone_guide_cn": "克制、专业、像懂行的产品经理在拆解货盘，禁止夸张感叹号轰炸。",
        "tags": ("purity", "lab", "sku", "product", "single", "纯度", "单品", "规格"),
    },
    {
        "group": "A",
        "style_code": "COST_MATH_BREAKDOWN",
        "style_badge": "精算对比·账单拆解体",
        "angle_title_cn": "精算对比 · 单瓶 vs 多盒成本账",
        "structure_guide_cn": "3 段式（每段空一行）：第1段用具体采购算账方式开场（对比单瓶试单与整盒/多盒阶梯单价差距，禁止喊“Stop paying middleman markups”套话）；第2段列出 3 条实打实的透明价格/无起订量优势；第3段引导点击查看实时阶梯价。",
        "tone_guide_cn": "理性、算账直给、数据感强，精准吸引精打细算的高客单复购买家。",
        "tags": ("price", "discount", "tier", "wholesale", "价格", "比价", "阶梯", "划算"),
    },
    {
        "group": "A",
        "style_code": "BUYER_SWITCH_STORY",
        "style_badge": "老客换源·痛点自述体",
        "angle_title_cn": "老客换源 · 采购踩坑后的真实对比",
        "structure_guide_cn": "3 段式（每段空一行）：第1段用真实采购场景痛点切入（例如等报价慢、批次纯度含糊、补货断档）；第2段自然过渡到换成官网透明直购后的3个省心变化；第3段自然收口引导查看现货目录。",
        "tone_guide_cn": "像海外实验室/工作室采购员口吻的真实分享（Native Feed 感），低广告味、高停留。",
        "tags": ("story", "pain", "trust", "lab", "coa", "信任", "痛点", "复购"),
    },
    {
        "group": "A",
        "style_code": "CLINIC_WHOLESALE_INVITE",
        "style_badge": "小B采购·阶梯拿货体",
        "angle_title_cn": "小B采购 · 透明批发与灵活起订",
        "structure_guide_cn": "3 段式（每段空一行）：第1段直呼高频补货/工作室/分销采购需求；第2段拆解 1 支起试单 + 10 支整盒自动叠折 + 官网直接结算（无需私信等业务员报价）；第3段引导查看当前在售热销清单。",
        "tone_guide_cn": "利落 B2B 供货商质感，突出效率、稳定供货与阶梯让利。",
        "tags": ("wholesale", "bulk", "clinic", "price", "bestselling", "批发", "诊所", "整盒"),
    },
    # ---- Group B ----
    {
        "group": "B",
        "style_code": "COA_BATCH_PROOF",
        "style_badge": "批次溯源·质检铁证体",
        "angle_title_cn": "批次溯源 · 先验报告再下单",
        "structure_guide_cn": "中短篇幅 2–3 紧凑段：开篇直接提出“下单前先核对同批次 HPLC 报告”的反常规承诺，结合画面上的具体规格说明纯度校验、冻干成型与可追溯批号，结尾引导进站查看检测与库存。",
        "tone_guide_cn": "硬核实验质检风，零浮夸形容词，用可验证细节建立信任。",
        "tags": ("coa", "purity", "lab", "hplc", "质检", "纯度", "报告"),
    },
    {
        "group": "B",
        "style_code": "FULFILLMENT_SPEED_LOCK",
        "style_badge": "极速履约·现货时效体",
        "angle_title_cn": "极速履约 · 现货直发与妥投保障",
        "structure_guide_cn": "中短篇幅 2–3 紧凑段：聚焦“现货即发、防震温控保护、全程追踪时效与顺滑直付（信用卡/Apple Pay）”四大履约确定性，针对目标市场（US 或 PR）写明本地收货体验，结尾短促促单。",
        "tone_guide_cn": "干脆利落、强确定性、消除跨境采购的等待与清关焦虑。",
        "tags": ("ship", "fast", "stock", "delivery", "us", "pr", "物流", "现货", "时效", "发货"),
    },
    {
        "group": "B",
        "style_code": "PROMO_EVENT_FLASH",
        "style_badge": "活动节点·限时特惠体",
        "angle_title_cn": "活动节点 · 画面促销与组合直降",
        "structure_guide_cn": "中短篇幅：紧扣当前图片里的活动主题/折扣信息/热卖合集（若图中有黑五/节日/满减/特价标签必须精准呼应；若无特定节日则聚焦当前周期阶梯直降），用短句把省钱机制讲透，不写虚假倒计时。",
        "tone_guide_cn": "高转化促销节奏，信息密度高、优惠一眼看懂。",
        "tags": ("promo", "sale", "black friday", "holiday", "discount", "price", "黑五", "活动", "折扣", "满减", "买赠"),
    },
    {
        "group": "B",
        "style_code": "QA_OBJECTION_BUSTER",
        "style_badge": "问答破冰·打消顾虑体",
        "angle_title_cn": "快问快答 · 3 秒扫清下单疑虑",
        "structure_guide_cn": "采用 3 组超短 Q&A 对话排版（如“能单支试买还是必须整盒？”、“价格透明吗要私信问吗？”、“怎么核验批次纯度？”），一问一答干脆有力，最后 1 行收口引导点击。",
        "tone_guide_cn": "极强可读性，打破信息流千篇一律的段落感，专治高点击低加购。",
        "tags": ("qa", "trust", "purity", "ship", "price", "问答", "顾虑", "转化"),
    },
    # ---- Group C ----
    {
        "group": "C",
        "style_code": "SPEC_GRID_MICRO",
        "style_badge": "极简规格·行家暗号体",
        "angle_title_cn": "行家暗号 · 纯规格直给极简体",
        "structure_guide_cn": "3–4 行极简高穿透结构：第1行直接亮出图片中真实出现的核心规格代号（严禁照抄图中没有的占位 SKU）；第2行用简短分隔符给出纯度+发货+阶梯价硬核参数；第3行一句高张力钩子收口。",
        "tone_guide_cn": "极致克制、零废话、熟客一眼秒懂，专拉高 CTR 与精准买盘自筛。",
        "tags": ("sku", "short", "insider", "极简", "短句", "行话", "爆点"),
    },
    {
        "group": "C",
        "style_code": "TWO_LINE_CONTRAST",
        "style_badge": "两句反差·极短钩子体",
        "angle_title_cn": "两句反差 · 高张力短句破冰",
        "structure_guide_cn": "全篇仅 2–4 句短平快强反差：先用 1 句戳破行业低效现状（切忌用 middleman markups 套话，换用如隐藏报价/漫长等待/盲盒纯度/强制高起订量等角度），紧接 1–2 句给出当前图片对应的直给解法 + CTA。",
        "tone_guide_cn": "强节奏、零冗余、手机信息流首屏无需点“展开”即可全览。",
        "tags": ("short", "hook", "ctr", "price", "contrast", "反差", "极短", "短句"),
    },
    {
        "group": "C",
        "style_code": "SINGLE_SKU_SPOTLIGHT",
        "style_badge": "爆款聚焦·单点直给体",
        "angle_title_cn": "爆款聚焦 · 锁定核心主力型号",
        "structure_guide_cn": "3–4 行精悍聚光灯结构：不罗列大串杂乱品名，只聚焦画面里最吸睛的 1–2 个主力型号与规格，讲清“为什么老客直接奔着这个型号下单”，配简洁行动指引。",
        "tone_guide_cn": "单点打穿，避免选择困难，拉升单品落地页与热销榜点击率。",
        "tags": ("product", "single", "hero", "sku", "单品", "爆款", "主推"),
    },
    {
        "group": "C",
        "style_code": "RESTOCK_BULLETIN",
        "style_badge": "补货快讯·实验室简报体",
        "angle_title_cn": "补货快讯 · 内部清单播报体",
        "structure_guide_cn": "3–5 行“内部库存/补货简报”质感（像库存系统通知而非传统广告语）：用简洁条目写出本批在库主力规格、检测状态与发运窗口，最后一句自然提示点击锁定库存。",
        "tone_guide_cn": "原生简报体，反广告感极强，在同质化信息流中视觉与语感辨识度拉满。",
        "tags": ("stock", "restock", "ship", "lab", "补货", "库存", "快讯", "简报"),
    },
]

ANGLE_BY_CODE: dict[str, dict[str, Any]] = {a["style_code"]: a for a in COPY_ANGLE_POOL}


# ---- 3. Cross-Site + Same-Site Anti-Repetition Memory Collector (2.A) ----
def _extract_opener(primary_text: str, max_len: int = 115) -> str:
    txt = str(primary_text or "").strip()
    if not txt:
        return ""
    for ln in txt.splitlines():
        clean = ln.strip()
        if clean:
            return clean[:max_len]
    return txt[:max_len]


def collect_recent_copy_memory(
    con: sqlite3.Connection | None,
    *,
    site_id: str,
    exclude_global_cr_id: str | None = None,
    previous_copies: list[dict[str, Any]] | None = None,
    same_site_limit: int = 8,
    cross_site_limit: int = 8,
) -> dict[str, Any]:
    """Collect recent ad copies from:
    1) Current creative's own previous version (when regenerating)
    2) Same site's last N creatives (creatives_vault + creative_lab_analyses)
    3) Peer sister sites' last N creatives (2.A full cross-site deduplication)
    """
    previous_self: list[dict[str, str]] = []
    same_site_items: list[dict[str, str]] = []
    cross_site_items: list[dict[str, str]] = []
    used_style_counts: dict[str, int] = {}
    avoid_self_styles: set[str] = set()

    def _pack_copy(src_id: str, sid: str, item: dict[str, Any]) -> dict[str, str] | None:
        if not isinstance(item, dict):
            return None
        pt = str(item.get("primary_text") or "").strip()
        hl = str(item.get("headline_text") or item.get("headline") or "").strip()
        if not pt and not hl:
            return None
        sc = str(item.get("style_code") or "").strip().upper()
        return {
            "source_id": src_id,
            "site_id": sid,
            "style_code": sc,
            "angle": str(item.get("angle") or item.get("style_badge") or "").strip()[:60],
            "headline": hl[:100],
            "opener": _extract_opener(pt, 115),
            "primary_text": pt[:600],
        }

    # 1. Prior version of current creative (explicit or loaded from DB)
    if previous_copies:
        for item in previous_copies[:6]:
            packed = _pack_copy(str(exclude_global_cr_id or "PREV"), site_id, item)
            if packed:
                previous_self.append(packed)
                if packed["style_code"]:
                    avoid_self_styles.add(packed["style_code"])

    if con is None:
        return {
            "previous_self": previous_self,
            "same_site": same_site_items,
            "cross_site": cross_site_items,
            "used_style_counts": used_style_counts,
            "avoid_self_styles": sorted(avoid_self_styles),
        }

    seen_same_sources: set[str] = set()
    seen_cross_sources: set[str] = set()
    seen_opener_keys: set[str] = set()

    def _register_entry(src_id: str, row_sid: str, copies: list[Any], is_self: bool) -> None:
        if not isinstance(copies, list) or not copies:
            return
        if is_self:
            if not previous_self:
                for it in copies[:4]:
                    pk = _pack_copy(src_id, row_sid, it)
                    if pk:
                        previous_self.append(pk)
                        if pk["style_code"]:
                            avoid_self_styles.add(pk["style_code"])
            return

        is_same = str(row_sid or "") == str(site_id or "")
        if is_same:
            if src_id in seen_same_sources or len(seen_same_sources) >= same_site_limit:
                return
            added_any = False
            for it in copies[:3]:
                pk = _pack_copy(src_id, row_sid, it)
                if not pk:
                    continue
                if pk["style_code"]:
                    used_style_counts[pk["style_code"]] = used_style_counts.get(pk["style_code"], 0) + 1
                okey = f"{pk['opener'][:50].lower()}|{pk['headline'][:40].lower()}"
                if okey not in seen_opener_keys:
                    seen_opener_keys.add(okey)
                    same_site_items.append(pk)
                    added_any = True
            if added_any:
                seen_same_sources.add(src_id)
        else:
            if src_id in seen_cross_sources or len(seen_cross_sources) >= cross_site_limit:
                return
            added_any = False
            for it in copies[:3]:
                pk = _pack_copy(src_id, row_sid, it)
                if not pk:
                    continue
                if pk["style_code"]:
                    used_style_counts[pk["style_code"]] = used_style_counts.get(pk["style_code"], 0) + 1
                okey = f"{pk['opener'][:50].lower()}|{pk['headline'][:40].lower()}"
                if okey not in seen_opener_keys:
                    seen_opener_keys.add(okey)
                    cross_site_items.append(pk)
                    added_any = True
            if added_any:
                seen_cross_sources.add(src_id)

    try:
        cv_rows = con.execute(
            """
            SELECT global_cr_id, site_id, ai_audit_json
            FROM creatives_vault
            WHERE ai_audit_json IS NOT NULL AND ai_audit_json LIKE '%copy_suggestions%'
            ORDER BY created_at DESC
            LIMIT 80
            """
        ).fetchall()
        for r in cv_rows:
            gid = str(r["global_cr_id"] or "")
            rsid = str(r["site_id"] or "")
            try:
                aj = json.loads(r["ai_audit_json"] or "{}")
            except ValueError:
                continue
            if not isinstance(aj, dict):
                continue
            sugs = aj.get("copy_suggestions")
            if not isinstance(sugs, list) or not sugs:
                continue
            is_self = bool(exclude_global_cr_id and gid == exclude_global_cr_id)
            _register_entry(gid, rsid, sugs, is_self=is_self)
    except Exception:
        pass

    try:
        lab_rows = con.execute(
            """
            SELECT analysis_id, site_id, result_json
            FROM creative_lab_analyses
            WHERE result_json IS NOT NULL AND result_json LIKE '%copy_prescriptions%'
            ORDER BY created_at DESC
            LIMIT 40
            """
        ).fetchall()
        for lr in lab_rows:
            aid = str(lr["analysis_id"] or "")
            lsid = str(lr["site_id"] or "")
            try:
                rj = json.loads(lr["result_json"] or "{}")
            except ValueError:
                continue
            if not isinstance(rj, dict):
                continue
            cps = rj.get("copy_prescriptions")
            if not isinstance(cps, list) or not cps:
                continue
            _register_entry(aid, lsid, cps, is_self=False)
    except Exception:
        pass

    return {
        "previous_self": previous_self,
        "same_site": same_site_items,
        "cross_site": cross_site_items,
        "used_style_counts": used_style_counts,
        "avoid_self_styles": sorted(avoid_self_styles),
    }


# ---- 4. Dynamic 3-Angle Selector ----
def select_diverse_angle_trio(
    *,
    seed_key: str,
    hook_tag: str = "",
    selling_point_tag: str = "",
    landing_type: str = "",
    landing_value: str = "",
    direction_hint: str = "",
    memory: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Pick 1 angle from Group A, 1 from Group B, 1 from Group C.
    Penalizes angles used on this creative's prior version and recent cross-site/same-site creatives,
    while rewarding alignment with hook/selling-point/landing/direction_hint + deterministic per-creative jitter.
    """
    mem = memory or {}
    used_counts: dict[str, int] = dict(mem.get("used_style_counts") or {})
    avoid_self: set[str] = set(mem.get("avoid_self_styles") or [])
    signal_blob = " ".join(
        [
            str(hook_tag or ""),
            str(selling_point_tag or ""),
            str(landing_type or ""),
            str(landing_value or ""),
            str(direction_hint or ""),
        ]
    ).lower()

    selected: list[dict[str, Any]] = []
    for grp in ("A", "B", "C"):
        candidates = [a for a in COPY_ANGLE_POOL if a["group"] == grp]
        scored: list[tuple[float, dict[str, Any]]] = []
        for a in candidates:
            code = a["style_code"]
            score = 0.0
            # Strong avoidance of this creative's own previous styles on regeneration
            if code in avoid_self:
                score -= 100.0
            # Penalize styles recently overused across site & peer sites
            score -= 14.0 * float(used_counts.get(code, 0))
            # Soft relevance boost from tags & direction_hint
            for tg in a.get("tags") or ():
                if tg and tg in signal_blob:
                    score += 8.0
            # Special boost if single product landing page
            if str(landing_type or "").upper() == "PRODUCT" and code in ("VISUAL_ANCHOR_DEEPDIVE", "SINGLE_SKU_SPOTLIGHT"):
                score += 10.0
            # Strong boost if direction_hint explicitly mentions promo/event
            if direction_hint and any(k in direction_hint.lower() for k in ("黑五", "促销", "活动", "买赠", "折扣", "black friday", "sale", "promo", "off")):
                if code == "PROMO_EVENT_FLASH":
                    score += 18.0
            # Controlled per-creative / per-regen hash jitter so different images rotate cleanly
            h = int(hashlib.sha256(f"{seed_key}|{grp}|{code}".encode("utf-8")).hexdigest()[:8], 16)
            jitter = (h % 1000) / 100.0  # 0.00 .. 9.99
            score += jitter
            scored.append((score, a))
        scored.sort(key=lambda x: x[0], reverse=True)
        selected.append(scored[0][1])
    return selected


# ---- 5. Prompt Block Builder (Visual-First + Banned Clichés + Cross-Site Memory) ----
def build_anti_homogenization_prompt_block(
    *,
    selected_trio: list[dict[str, Any]],
    memory: dict[str, Any] | None,
    lang_tag: str = "英文",
    direction_hint: str = "",
    sku_catalog_brief: list[dict[str, Any]] | None = None,
) -> str:
    """Build the unified anti-homogenization instruction block injected into ALL 3 LLM copy pipelines."""
    is_es = "西" in str(lang_tag or "") or str(lang_tag or "").strip().upper() == "ES"
    mem = memory or {}
    cliches = CLICHE_BAN_ES if is_es else CLICHE_BAN_EN

    lines: list[str] = [
        "【核心去同质化铁律（最高优先级：严禁产出千篇一律的模板套话）】：",
        "1. 强制看图锚定（先看图再动笔）：仔细读取上传素材画面中的真实元素——包括画面印出的具体型号代号/mg规格、产品形态（单支实拍/10支吸塑盒/彩盖阵列/对比图/价格表/实验室场景/促销横幅）、活动优惠信息与视觉氛围。先把看到的独特画面要点凝练进 JSON 字段 `visual_anchor_cn`（20–40字中文），再让 3 套文案各自紧扣这张图真实出现的内容来写，绝不照搬图中不存在的泛泛占位词！",
        "2. 严禁高频陈词滥调黑名单：以下已被用烂的模板句式及其同义换皮一律禁止出现——",
        "   禁用套话：" + " | ".join(f'"{c}"' for c in cliches),
        "3. 3 套文案必须在【切入视角、首句钩子形态、段落节奏与字数篇幅、Emoji 风格】上彻底拉开差距，本次为当前素材抽签分配的 3 个差异化视角如下（请严格按此 3 组 `style_code` 与结构分化撰写）：",
    ]
    for idx, a in enumerate(selected_trio[:3], 1):
        lines.append(
            f"   - 方案{idx} [`{a['style_code']}` · {a['style_badge']}]：{a['angle_title_cn']}\n"
            f"     结构要求：{a['structure_guide_cn']}\n"
            f"     语气要求：{a['tone_guide_cn']}"
        )

    if str(direction_hint or "").strip():
        lines.append(
            f"4. 【投手本次自定义方向微调（优先响应）】：{str(direction_hint).strip()}\n"
            "   请将上述微调要求自然融入本次生成的 3 套文案中，同时仍严格保持 3 套文案各自的结构、开头与篇幅差异化。"
        )

    if sku_catalog_brief:
        sku_lines = ", ".join(
            f"{s.get('sku')}({s.get('spec') or ''}{' $' + str(s.get('retail_usd')) if s.get('retail_usd') else ''})"
            for s in sku_catalog_brief[:10]
            if s.get("sku")
        )
        if sku_lines:
            lines.append(
                f"5. 本站真实在售货盘参考（仅优先写图片里实际展示的 SKU；若图上无具体型号，可从以下真实在售品中按落地页匹配挑选，严禁编造不存在的赠品或价格）：{sku_lines}"
            )

    # Inject concise cross-site + same-site + previous-self negative opener memory (trimmed to prevent context bloat)
    neg_lines: list[str] = []
    prev_self = mem.get("previous_self") or []
    if prev_self:
        neg_lines.append("【本素材上一版已用标题/开头（重生成严禁复写）】：")
        for it in prev_self[:3]:
            neg_lines.append(f"   - [旧版] 标题: {str(it.get('headline', ''))[:48]} | 开头: {' '.join(str(it.get('opener', '')).split()[:8])}")

    same_items = mem.get("same_site") or []
    if same_items:
        neg_lines.append("【本站近期已用开头（严禁撞句）】：")
        for it in same_items[:5]:
            neg_lines.append(f"   - 标题: {str(it.get('headline', ''))[:44]} | 开头: {' '.join(str(it.get('opener', '')).split()[:8])}")

    cross_items = mem.get("cross_site") or []
    if cross_items:
        neg_lines.append("【兄弟站近期已用开头（跨站避重）】：")
        for it in cross_items[:5]:
            neg_lines.append(f"   - 标题: {str(it.get('headline', ''))[:44]} | 开头: {' '.join(str(it.get('opener', '')).split()[:8])}")

    if neg_lines:
        lines.append("6. 【跨站反重复避重指纹（最高警戒）】：")
        lines.extend(neg_lines)
        lines.append("   -> 铁律：新生成的 3 套文案中，每一套的首句前 8 个词、核心标题结构和段落骨架都必须与上述指纹及彼此明显不同！")

    return "\n".join(lines)


def build_lightweight_opener_fingerprint_block(
    con: sqlite3.Connection,
    site_id: str,
    *,
    lang_tag: str = "英文",
    max_items: int = 6,
) -> str:
    """Ultra-compact (~250 chars) recent-14d opener fingerprint block for recommender & reuse advisor."""
    try:
        mem = collect_recent_copy_memory(con, site_id=site_id)
    except sqlite3.Error:
        return ""
    openers: list[str] = []
    seen: set[str] = set()
    for bucket in (mem.get("same_site") or [], mem.get("cross_site") or []):
        for it in bucket:
            raw_op = str(it.get("opener") or it.get("headline") or "").strip()
            if not raw_op:
                continue
            words = raw_op.split()[:8]
            fp = " ".join(words).strip(" ,.;:!?\"'")
            key = fp.lower()
            if fp and len(fp) >= 8 and key not in seen:
                seen.add(key)
                openers.append(f'"{fp}..."')
                if len(openers) >= max_items:
                    break
        if len(openers) >= max_items:
            break
    if not openers:
        return ""
    is_es = "西" in str(lang_tag or "") or str(lang_tag or "").strip().upper() == "ES"
    cliches = (CLICHE_BAN_ES if is_es else CLICHE_BAN_EN)[:4]
    fp_str = " | ".join(f"{i}. {op}" for i, op in enumerate(openers, 1))
    cl_str = " / ".join(f'"{c}"' for c in cliches)
    return (
        f"【近 14 天已用开头句避重指纹（新文案首句严禁与以下句式雷同）】：{fp_str}\n"
        f"【禁用陈词】：{cl_str}"
    )


# ---- 6. Post-Generation Lexical Overlap & Cliché Audit ----
_WORD_RE = re.compile(r"[a-z0-9áéíóúüñ]{2,}", re.I)
_STOP_WORDS = {
    "the", "and", "for", "with", "your", "our", "from", "that", "this", "are", "you", "all",
    "now", "get", "tap", "shop", "below", "vialcove", "kits", "kit", "vials", "vial", "research",
    "los", "las", "para", "con", "por", "una", "del", "que", "tus", "sin", "ahora", "abajo", "toca", "comprar",
}


def _content_tokens(text: str) -> list[str]:
    return [w.lower() for w in _WORD_RE.findall(str(text or "")) if w.lower() not in _STOP_WORDS]


def _jaccard(a: set[Any], b: set[Any]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / float(len(a | b))


def _shingles(tokens: list[str], n: int = 3) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def _pair_similarity(text_a: str, text_b: str) -> float:
    ta = _content_tokens(text_a)
    tb = _content_tokens(text_b)
    if not ta or not tb:
        return 0.0
    tok_sim = _jaccard(set(ta), set(tb))
    bi_sim = _jaccard(_shingles(ta, 2), _shingles(tb, 2))
    return round(0.55 * tok_sim + 0.45 * bi_sim, 4)


def audit_generated_copies_for_homogenization(
    copies: list[dict[str, Any]],
    memory: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Detect whether newly generated copies collide with:
    1) Hard banned clichés
    2) Previous version of the same creative, same-site recent copies, or cross-site recent copies
    3) Sibling copies within the same 3-pack
    """
    mem = memory or {}
    refs: list[dict[str, str]] = []
    for bucket_name in ("previous_self", "same_site", "cross_site"):
        for it in (mem.get(bucket_name) or []):
            refs.append({**it, "_bucket": bucket_name})

    flagged: list[dict[str, Any]] = []
    max_sim = 0.0

    for idx, c in enumerate(copies):
        pt = str(c.get("primary_text") or "")
        hl = str(c.get("headline_text") or "")
        opener = _extract_opener(pt, 130)
        reasons: list[str] = []

        # 1. Cliché detection
        for pat in CLICHE_DETECT_PATTERNS:
            m = pat.search(f"{pt}\n{hl}")
            if m:
                reasons.append(f"命中禁用套话「{m.group(0)}」")
                max_sim = max(max_sim, 0.90)
                break

        # 2. Historical & cross-site collision check
        best_ref_sim = 0.0
        best_ref_note = ""
        for rf in refs:
            op_sim = _pair_similarity(opener, rf.get("opener") or "")
            hl_sim = _pair_similarity(hl, rf.get("headline") or "")
            body_sim = _jaccard(
                _shingles(_content_tokens(pt), 3),
                _shingles(_content_tokens(rf.get("primary_text") or ""), 3),
            )
            eff = max(op_sim, hl_sim * 0.9, body_sim)
            if eff > best_ref_sim:
                best_ref_sim = eff
                best_ref_note = f"{rf.get('_bucket')}:{rf.get('source_id')} (首句相似度 {op_sim:.2f} / 标题 {hl_sim:.2f})"
        max_sim = max(max_sim, best_ref_sim)
        if best_ref_sim >= 0.52:
            reasons.append(f"与近期文案撞车：{best_ref_note}")

        # 3. Intra-trio collision check
        for j in range(idx):
            other = copies[j]
            sib_op = _pair_similarity(opener, _extract_opener(str(other.get("primary_text") or ""), 130))
            sib_hl = _pair_similarity(hl, str(other.get("headline_text") or ""))
            max_sim = max(max_sim, sib_op)
            if sib_op >= 0.50 or sib_hl >= 0.65:
                reasons.append(f"与本组第 {j + 1} 套文案开头/标题过于雷同（相似度 {max(sib_op, sib_hl):.2f}）")
                break

        if reasons:
            flagged.append({"index": idx, "angle": str(c.get("angle") or ""), "reasons": reasons})

    return {
        "needs_rewrite": bool(flagged),
        "flagged": flagged,
        "max_similarity": round(max_sim, 4),
    }


def build_targeted_dedup_rewrite_prompt(
    *,
    original_prompt: str,
    draft_copies: list[dict[str, Any]],
    audit_report: dict[str, Any],
    selected_trio: list[dict[str, Any]],
) -> str:
    """Build a surgical 1-shot rewrite prompt when initial LLM output collides with recent copies or clichés."""
    issues_txt = "\n".join(
        f"- 第 {f['index'] + 1} 套（{f['angle']}）：{'；'.join(f['reasons'])}"
        for f in (audit_report.get("flagged") or [])
    )
    prev_json = json.dumps(
        [
            {
                "style_code": c.get("style_code"),
                "angle": c.get("angle"),
                "headline_text": c.get("headline_text"),
                "primary_text": str(c.get("primary_text") or "")[:240],
            }
            for c in draft_copies[:3]
        ],
        ensure_ascii=False,
    )
    trio_codes = ", ".join(f"{a['style_code']}({a['style_badge']})" for a in selected_trio[:3])
    compact_orig = str(original_prompt or "")
    if len(compact_orig) > 1400:
        compact_orig = (
            compact_orig[:650].rstrip()
            + "\n...（中段示例已压缩，务必严格保留以下输出约束与 JSON 结构）...\n"
            + compact_orig[-550:].lstrip()
        )
    return (
        f"{compact_orig}\n\n"
        f"【紧急纠偏重写要求（初稿发生撞句，请彻底换开头与句型重写）】：\n"
        f"初稿问题：\n{issues_txt}\n"
        f"刚才的初稿摘要（严禁再沿用这些开头和标题）：{prev_json}\n"
        f"请严格使用视角 [{trio_codes}] 重新撰写 3 套完全不同开头、不同句型、不同标题切入点的全新合规文案，并保持原有严格 JSON 格式输出。"
    )


# ---- 7. Multi-Bank Diverse Deterministic Fallback (All 12 Angles × EN & ES) ----
def _build_single_fallback_copy(
    *,
    angle_meta: dict[str, Any],
    brand: str,
    skus: list[str],
    lang_tag: str,
    intensity: str,
    target_country: str = "US",
    landing_value: str = "",
) -> dict[str, str]:
    """Render one clean, compliance-safe, non-cliché copy for a specific angle from the 12-angle pool.
    Guaranteed ZERO domains/URLs and ZERO installment/BNPL terms!
    All Group A templates strictly contain >= 3 `\\n\\n`-separated blocks.
    """
    code = angle_meta["style_code"]
    badge = angle_meta["style_badge"]
    sku_list = [s.upper() for s in (skus or []) if s] or ["RT40", "TR30", "NAD100"]
    hero_sku = sku_list[0]
    pair_sku = " & ".join(sku_list[:2]) if len(sku_list) >= 2 else hero_sku
    sku_comma = ", ".join(sku_list[:3])
    sku_pipe = " | ".join(sku_list[:4])
    tier_lvl = str(intensity or "AGGRESSIVE").strip().upper()
    is_es = "西" in str(lang_tag or "") or str(lang_tag or "").strip().upper() == "ES"
    cc_up = str(target_country or "US").strip().upper()
    ship_en = "tracked air delivery to Puerto Rico" if cc_up == "PR" else "5–8 day tracked U.S. arrival"
    ship_es = "envío aéreo rastreado directo desde EE. UU. a Puerto Rico" if cc_up == "PR" else "entrega rastreada de 5–8 días en EE. UU."

    if is_es:
        es_bank: dict[str, tuple[str, str, str]] = {
            "VISUAL_ANCHOR_DEEPDIVE": (
                f"Enfoque del catálogo {brand}: {hero_sku} (y línea {sku_comma}) en presentación liofilizada lista para reposición.\n\n"
                f"Cada vial sale con control de lote verificable por HPLC (>=99%), empaque protector antigolpes y opción de pedir desde 1 vial o escalar por cajas de 10 unidades.\n\n"
                f"Revisa disponibilidad y tabla de precios transparente en línea — toca 'Comprar ahora' abajo.",
                f"{hero_sku} y {pair_sku} · Pureza >=99% en {brand}",
                f"1 vial o caja de 10 · {ship_es}",
            ),
            "COST_MATH_BREAKDOWN": (
                f"Haz la cuenta antes de reponer {sku_comma}: comprar por caja de 10 viales reduce drásticamente tu costo unitario frente a pedidos sueltos.\n\n"
                f"En {brand} ves la escala de volumen directamente en pantalla:\n"
                f"• 1 vial disponible para validar lote sin compromiso\n"
                f"• Descuento escalonado automático desde cajas de 10 unidades\n"
                f"• Pago directo seguro con Apple Pay o Tarjeta\n\n"
                f"Calcula tu ahorro real en el catálogo activo — toca 'Comprar ahora' abajo.",
                f"Compara el costo por vial · {sku_comma} ({brand})",
                "Precios de volumen visibles online · Sin cotizaciones por DM",
            ),
            "BUYER_SWITCH_STORY": (
                f"Cotizaciones lentas por mensaje, pureza sin respaldo y reposiciones que se retrasan semanas: por eso tantos compradores técnicos cambian de proveedor.\n\n"
                f"Con {brand} simplificas el abastecimiento de {sku_comma}: inventario activo visible al instante, COA vinculado por número de lote y {ship_es}.\n\n"
                f"Explora la reposición actual y compara tú mismo — toca 'Comprar ahora' abajo.",
                f"Abastecimiento claro y sin demoras · {brand}",
                f"COA por lote >=99% · {ship_es}",
            ),
            "CLINIC_WHOLESALE_INVITE": (
                f"Suministro recurrente de {sku_comma} diseñado para laboratorios, estudios y pedidos por volumen.\n\n"
                f"Escala de 1 vial de prueba a múltiples cajas de 10 unidades con tarifa de planta visible en línea, empaque discreto térmico y salida rápida en 24–48 horas.\n\n"
                f"Consulta las tarifas por volumen vigentes hoy — toca 'Comprar ahora' abajo.",
                f"Tarifas por volumen {brand} · {sku_comma}",
                "Desde 1 vial hasta cajas de 10 · Tarjeta y Apple Pay",
            ),
            "COA_BATCH_PROOF": (
                f"Antes de confirmar tu orden de {sku_comma}, verifica la pureza real de tu lote.\n\n"
                f"✓ Reporte HPLC (>=99%) emparejado por número de lote en {brand}\n"
                f"✓ Liofilización uniforme en blíster protector\n"
                f"✓ Compra directa con Apple Pay o Tarjeta\n\n"
                f"Revisa los lotes verificados disponibles — toca 'Comprar ahora' abajo.",
                f"Pureza verificada por lote · {pair_sku} ({brand})",
                "Respaldo HPLC >=99% · Inventario activo",
            ),
            "FULFILLMENT_SPEED_LOCK": (
                f"Inventario listo para despacho inmediato en {brand}: {sku_comma}.\n\n"
                f"Empaque térmico antigolpes, guía de rastreo desde la salida y {ship_es} sin trámites complejos.\n\n"
                f"Asegura tu reposición hoy con pago seguro — toca 'Comprar ahora' abajo.",
                f"Despacho rápido hoy · {sku_comma}",
                f"{ship_es} · Empaque discreto protector",
            ),
            "PROMO_EVENT_FLASH": (
                f"Tarifas especiales activas por volumen en los más pedidos de {brand}: {sku_comma}.\n\n"
                f"Combina viales individuales o cajas de 10 unidades con descuento automático en carrito — sin cupones ocultos ni espera por cotización.\n\n"
                f"Mira las ofertas vigentes ahora — toca 'Comprar ahora' abajo.",
                f"Oferta activa por volumen · {pair_sku}",
                "Descuento automático en carrito · Apple Pay y Tarjeta",
            ),
            "QA_OBJECTION_BUSTER": (
                f"¿Puedo pedir solo 1 vial o tiene que ser caja de 10? Tú eliges — ambos están habilitados.\n"
                f"¿Hay que escribir por DM para ver precios? No, toda la escala de {sku_comma} está publicada.\n"
                f"¿Tiene respaldo analítico? Sí, COA HPLC >=99% por lote en {brand}.\n\n"
                f"Compruébalo directo en el catálogo — toca 'Comprar ahora' abajo.",
                f"3 respuestas rápidas sobre {brand} ({pair_sku})",
                f"Precios públicos · COA por lote · {ship_es}",
            ),
            "SPEC_GRID_MICRO": (
                f"{sku_pipe}\n"
                f"HPLC >=99% por lote · 1 vial o caja de 10 · {ship_es}.\n"
                f"Tarifas públicas en {brand} — toca 'Comprar ahora' abajo.",
                f"{sku_pipe} · Catálogo directo {brand}",
                "COA por lote · Pago inmediato seguro",
            ),
            "TWO_LINE_CONTRAST": (
                f"Cero espera por cotizaciones privadas. Cero dudas sobre el lote.\n"
                f"{sku_comma} en stock real con precios escalonados y COA verificable en {brand} — toca 'Comprar ahora' abajo.",
                f"Stock real y tarifa pública · {pair_sku}",
                f"{brand} · {ship_es}",
            ),
            "SINGLE_SKU_SPOTLIGHT": (
                f"Disponible hoy: {hero_sku} (y serie {pair_sku}) en {brand}.\n"
                f"Pureza HPLC >=99%, opción por vial o caja de 10 y despacho rastreado.\n"
                f"Toca 'Comprar ahora' abajo para ver inventario actual.",
                f"{hero_sku} en stock · {brand}",
                f"1 vial o 10 viales/caja · {ship_es}",
            ),
            "RESTOCK_BULLETIN": (
                f"Aviso de reposición {brand}:\n"
                f"• Activos hoy: {sku_pipe}\n"
                f"• Pureza: >=99% HPLC con reporte por lote\n"
                f"• Salida: {ship_es}\n"
                f"Toca 'Comprar ahora' abajo para asegurar tus unidades.",
                f"Reposición activa · {sku_comma}",
                f"{brand} · Inventario verificado",
            ),
        }
        pt, hl, ds = es_bank[code]
    else:
        en_bank: dict[str, tuple[str, str, str]] = {
            "VISUAL_ANCHOR_DEEPDIVE": (
                f"Closer look at {brand}'s most-reordered lineup: {hero_sku} alongside {sku_comma} in clean lyophilized format.\n\n"
                f"Built for consistent bench results: every lot ships with batch-specific >=99% HPLC documentation, protective trays, and flexible single-vial or 10-vial box quantities.\n\n"
                f"Review live specs and transparent tier pricing online — tap 'Shop Now' below.",
                f"{hero_sku} & {pair_sku} · Verified >=99% Spec Sheet",
                f"{brand} · Single Vials or 10-Vial Boxes · {ship_en}",
            ),
            "COST_MATH_BREAKDOWN": (
                f"Run the per-vial math before your next {sku_comma} restock: stepping up from single vials to a 10-vial box cuts unit cost immediately at checkout.\n\n"
                f"Here is how {brand} keeps procurement straightforward:\n"
                f"• Start with 1 vial to verify lot quality, or unlock multi-box volume breaks\n"
                f"• Live tiered numbers posted upfront — no DM quote chains\n"
                f"• Instant checkout via Apple Pay & major cards\n\n"
                f"Check the live per-vial breakdown — tap 'Shop Now' below.",
                f"Per-Vial Tier Math · {sku_comma} ({brand})",
                "Published Volume Breaks · 1-Vial or 10-Vial Kits · Card & Apple Pay",
            ),
            "BUYER_SWITCH_STORY": (
                f"Waiting days for a private price list, guessing at batch purity, and chasing delayed tracking numbers slows every project down.\n\n"
                f"That is why repeat technical buyers move their {sku_comma} restocks to {brand}: published tiered rates, lot-matched >=99% HPLC reports, and reliable {ship_en}.\n\n"
                f"See what is ready to ship today — tap 'Shop Now' below.",
                f"A Cleaner Way to Restock {pair_sku} · {brand}",
                f"Lot-Matched COA · Published Tiers · {ship_en}",
            ),
            "CLINIC_WHOLESALE_INVITE": (
                f"Built for repeat buyers, research groups, and multi-kit restocks covering {sku_comma}.\n\n"
                f"{brand} lets you test a single vial first or lock in 10-vial wholesale boxes with automatic volume tiers directly online — zero sales calls, zero hidden minimums.\n\n"
                f"Browse active wholesale stock — tap 'Shop Now' below.",
                f"Flexible Wholesale Supply · {sku_comma} ({brand})",
                "1-Vial Trial to Multi-Box Tiers · Direct Online Checkout",
            ),
            "COA_BATCH_PROOF": (
                f"Verify the analytical sheet before placing your {sku_comma} order.\n\n"
                f"✓ Independent >=99% HPLC verification matched to each lot number\n"
                f"✓ Clean lyophilized cakes sealed in crush-resistant trays\n"
                f"✓ Fast direct checkout with Apple Pay & major cards\n\n"
                f"Inspect current verified lots at {brand} — tap 'Shop Now' below.",
                f"Lot-Matched >=99% HPLC COA · {pair_sku}",
                f"{brand} Verified Inventory · {ship_en}",
            ),
            "FULFILLMENT_SPEED_LOCK": (
                f"Ready for dispatch today from {brand}: {sku_comma}.\n\n"
                f"Every parcel leaves in discrete, shock-protected thermal packaging with end-to-end tracking and {ship_en} — no customs friction.\n\n"
                f"Lock in your shipment now — tap 'Shop Now' below.",
                f"Ready to Ship Today · {sku_comma}",
                f"{ship_en} · Thermal-Protected Packaging · Card & Apple Pay",
            ),
            "PROMO_EVENT_FLASH": (
                f"Volume savings are active right now on {brand}'s bestselling {sku_comma} lineup.\n\n"
                f"Mix single vials or scale into 10-vial boxes with automatic cart tier reductions — transparent pricing, ready stock, and fast tracked dispatch.\n\n"
                f"View live savings before allocations rotate — tap 'Shop Now' below.",
                f"Live Tier Savings · {pair_sku} ({brand})",
                "Automatic Multi-Box Breaks · Ready Inventory · Secure Checkout",
            ),
            "QA_OBJECTION_BUSTER": (
                f"Q: Single vial or 10-vial box only? A: Both are live online.\n"
                f"Q: Do I have to DM for wholesale numbers? A: No — every tier for {sku_comma} is posted openly.\n"
                f"Q: Batch verification included? A: Yes, lot-matched >=99% HPLC COA on {brand}.\n\n"
                f"See live inventory for yourself — tap 'Shop Now' below.",
                f"3 Quick Answers Before Ordering {pair_sku}",
                f"{brand} · Transparent Pricing · {ship_en}",
            ),
            "SPEC_GRID_MICRO": (
                f"{sku_pipe}\n"
                f"Lot-matched >=99% HPLC | Single vials & 10-vial boxes | {ship_en}.\n"
                f"Live catalog open at {brand} — tap 'Shop Now' below.",
                f"{sku_pipe} · {brand} Live Specs",
                "Verified Batch COA · Transparent Online Tiers",
            ),
            "TWO_LINE_CONTRAST": (
                f"No private quote forms. No unverified mystery batches.\n"
                f"Just {sku_comma} in ready stock with published volume pricing and batch HPLC docs — tap 'Shop Now' below.",
                f"Published Pricing. Verified Lots. ({pair_sku})",
                f"{brand} · {ship_en}",
            ),
            "SINGLE_SKU_SPOTLIGHT": (
                f"In focus today at {brand}: {hero_sku} (plus {pair_sku}).\n"
                f"Verified >=99% HPLC purity, single-vial or 10-vial box tiers, and {ship_en}.\n"
                f"Tap 'Shop Now' below to view current stock.",
                f"{hero_sku} Ready to Ship · {brand}",
                f">=99% Batch COA · Direct Online Checkout",
            ),
            "RESTOCK_BULLETIN": (
                f"{brand} Inventory Bulletin:\n"
                f"• Active codes: {sku_pipe}\n"
                f"• Purity check: >=99% HPLC lot-matched\n"
                f"• Delivery: {ship_en}\n"
                f"Tap 'Shop Now' below to view live allocation.",
                f"Inventory Update · {sku_comma} Live",
                f"{brand} · Verified Batches · Card & Apple Pay",
            ),
        }
        pt, hl, ds = en_bank[code]

    return {
        "style_code": code,
        "style_badge": badge,
        "intensity": tier_lvl,
        "angle": f"{badge}（{angle_meta['angle_title_cn']}）",
        "primary_text": pt,
        "headline_text": hl,
        "description_text": ds,
    }


def build_diverse_fallback_prescriptions(
    *,
    brand: str,
    skus: list[str],
    lang_tag: str = "英文",
    intensity: str = "AGGRESSIVE",
    selected_trio: list[dict[str, Any]] | None = None,
    seed_key: str = "",
    hook_tag: str = "",
    selling_point_tag: str = "",
    landing_type: str = "",
    landing_value: str = "",
    direction_hint: str = "",
    target_country: str = "US",
    memory: dict[str, Any] | None = None,
    site_domains: list[str] | None = None,
) -> list[dict[str, str]]:
    """Build 3 genuinely varied, compliance-safe fallback ad copies across Group A / B / C."""
    trio = selected_trio or select_diverse_angle_trio(
        seed_key=seed_key or f"{brand}|{'-'.join(skus or [])}|{lang_tag}|{hook_tag}|{selling_point_tag}",
        hook_tag=hook_tag,
        selling_point_tag=selling_point_tag,
        landing_type=landing_type,
        landing_value=landing_value,
        direction_hint=direction_hint,
        memory=memory,
    )
    is_es = "西" in str(lang_tag or "") or str(lang_tag or "").strip().upper() == "ES"
    out: list[dict[str, str]] = []
    for meta in trio[:3]:
        item = _build_single_fallback_copy(
            angle_meta=meta,
            brand=brand,
            skus=skus,
            lang_tag=lang_tag,
            intensity=intensity,
            target_country=target_country,
            landing_value=landing_value,
        )
        if site_domains is not None:
            item = sanitize_copy_dict_prohibitions(item, site_domains, is_spanish=is_es)
        out.append(item)
    return out
