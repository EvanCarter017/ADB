"""Per-buyer coaching, habit scorecards, and Peptides daily combat case & quiz bank."""
from __future__ import annotations

import hashlib

from . import metrics, rules, util
from .i18n import N_, _
from .util import div

FOCUS_BY_AREA = {
    "Tracking": N_("Trustworthy numbers. Until tracking checks pass, spend your time in Events Manager, not Ads Manager."),
    "Structure": N_("Patience and concentration. Fewer ad sets, fewer edits, longer waits between changes."),
    "Budget": N_("Budget discipline. Change budgets only on the plan's evidence, in small steps, inside the cap."),
    "Creative": N_("Creative output. Winners come from volume: keep a weekly rhythm of new variations."),
    "Funnel": N_("The page, not the ad. Walk through the purchase on a phone every day until the weak step is fixed."),
    "Data": N_("Complete, on-time data. The analysis is only as good as what is uploaded."),
}


def scorecard(cfg, con, buyer, as_of: str, creative: dict, tracking: dict, recs: list[dict]) -> dict:
    w7 = util.shift(as_of, -6)
    ln = cfg.settings["learning"]
    days_with_data = con.execute(
        "SELECT COUNT(DISTINCT date) n FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ?",
        (buyer.id, w7, as_of),
    ).fetchone()["n"]
    first = metrics.data_span(con, buyer.id)[0]
    expected = min(7, util.days_between(first, as_of) + 1) if first else 0
    last_upload = con.execute(
        "SELECT MAX(ingested_at) t FROM files WHERE buyer_id=? AND kind='meta' AND status IN ('ok','warn')",
        (buyer.id,),
    ).fetchone()["t"]
    changes = con.execute(
        "SELECT entity_id, change_type, date FROM changes WHERE buyer_id=? AND date BETWEEN ? AND ? AND level='adset' "
        "AND (change_type IN ('budget_big','resumed') OR change_type LIKE 'new_ad:%')",
        (buyer.id, w7, as_of),
    ).fetchall()
    adset7 = metrics.agg(con, buyer.id, w7, as_of, "adset")
    in_learning = sum(
        1 for c in changes if c["entity_id"] in adset7 and adset7[c["entity_id"]].purchases < ln["exit_events"]
    )
    edit_days = len({(c["entity_id"], c["date"]) for c in changes})
    decided = con.execute(
        "SELECT status, COUNT(*) n FROM recommendations WHERE buyer_id=? AND date BETWEEN ? AND ? GROUP BY status",
        (buyer.id, util.shift(as_of, -14), util.shift(as_of, -1)),
    ).fetchall()
    dec = {r["status"]: r["n"] for r in decided}
    total = sum(dec.values())
    answered = total - dec.get("proposed", 0)

    areas: dict[str, int] = {}
    shown: dict[str, str] = {}
    for r in recs:
        if r["priority"] <= 2:
            area = rules.RULES[r["rule"]].area
            areas[area] = areas.get(area, 0) + (3 if r["priority"] == 1 else 1)
            shown[area] = rules.area(r["rule"])
    focus_area = max(areas, key=areas.get) if areas else None
    if not focus_area:
        focus = _("Nothing urgent. Use the time to prepare next week's creative tests.")
    else:
        focus = _(FOCUS_BY_AREA[focus_area]) if focus_area in FOCUS_BY_AREA else None

    t6 = next((c for c in tracking["checks"] if c["rule"] == "T6"), None)
    return {
        "data_days": days_with_data,
        "data_days_expected": expected,
        "last_upload": last_upload,
        "naming_ok": creative.get("naming_ok"),
        "missing_files": len(creative.get("missing_files", [])),
        "utm_ok": None if t6 is None else t6["level"] == "ok",
        "significant_edits_7d": edit_days,
        "edits_while_learning_7d": in_learning,
        "new_ads_7d": creative.get("new_ads_7d"),
        "recs_14d": total,
        "recs_answered_14d": answered,
        "recs_done_14d": dec.get("done", 0) + dec.get("accepted", 0),
        "response_rate": div(answered, total),
        "focus_area": shown.get(focus_area),
        "focus": focus,
    }


QUESTIONS = {
    "scale": N_("Would you raise this budget today? By how much, and what would make you wait instead?"),
    "cut": N_("Do you lower the budget, pause, or wait? What is the cost of each choice if you are wrong?"),
    "pause": N_("How much more would you let this spend before stopping it, and why that number?"),
    "hold": N_("It is tempting to change something. What exactly would you change, and what would that change cost?"),
    "consolidate": N_("How many ad sets can this budget feed? Work it out before reading on."),
    "refresh": N_("Is this ad dying, or is this a bad few days? Which numbers tell the two apart?"),
    "fix": N_("Where in the chain from impression to order is the problem, and how do you know it is not the ad?"),
    "trim": N_("The total is above the cap. Which ad sets give up budget first, and on what basis?"),
    "test": N_("What would you test next, and what result would make you call it a winner?"),
    "owner": N_("What information does the owner need to decide this, and what would you recommend?"),
    "hygiene": N_("Why does a naming convention matter to the numbers you will read next month?"),
}


def buyer_daily_question(buyer, d1: dict, d7: dict, peptides: dict, stage: dict, funnel: dict) -> dict:
    """Generate a tailored Peptides real-combat drill question & answer key for each buyer's daily card."""
    breaker = (peptides.get("checkout_breaker") or {}).get("active")
    persona = getattr(buyer, "persona", "") or ""
    t5_low = any(t["key"] == "lpv_rate" and t["now"] is not None and t["now"] < 0.68 for t in funnel.get("table", []))

    if breaker or (peptides.get("pending_orders") or 0) >= 3:
        return {
            "scenario": (
                f"某组多肽广告今日花费 $85 暂无线上直接成单，但带来了 4 个独立站发起结账（其中 2 单在 WooCommerce 卡 Pending）"
                f"且 WhatsApp 新增 3 个询问 10 盒 Tirzepatide (TZ-15-KIT) 混批价的诊所客户。"
                f"结合本站近 7 日已卡 {peptides.get('pending_orders', 0)} 笔 Pending 订单的现状，此时该关停、改预算还是保持不动观察 T+3 回溯？为什么？"
            ),
            "answer": (
                "标准操盘答案：【严禁关停或乱改预算，必须保持原预算不动并观察 T+3 延迟归因回溯！】"
                "原因：1）花费 $85 拿到 4 个 IC + 3 个 10 盒混批询盘，证明前端盲标素材与受众找人极准；"
                "2）卡 Pending 属于三四手高风控收单通道风控拦截或异步 Webhook 延迟，此时关广告等于自毁刚跑出来的 B2B 受众簇；"
                "3）诊所大客户习惯核验 Janoshik COA 盲测编码后在 24~72h 内走备用链接或电汇打款（单笔 >=$600 净利即可覆盖数日花费），"
                "应立即联动客服进 WhatsApp 发备用收款链接催付，待 T+3 订单状态转 Completed 后自动回溯归因。"
            ),
        }
    if "高频乱改" in persona or stage.get("stage", 0) <= 2 and "b2" in buyer.id:
        return {
            "scenario": (
                "你手头日预算上限 $220，却拆了 6 个 ABO 广告组（每组 $30~$35），今天上午看其中两组各花了 $25 没出单，"
                "忍不住把预算改成 $50 又换了受众词，结果全部挂上『学习期受限 (Learning limited)』且 CPM 飙升。请算出 $220 预算最多能养活几个广告组？"
            ),
            "answer": (
                "标准操盘答案：按整盒 Kit 目标 CPA $85 计算，单个广告组退出机器学习期每周需约 50 单，即周预算需 50×$85=$4,250（约 $607/天）才能跑满信号；"
                "$220/天预算拆 6 个组每组每周仅能分到 2~3 单，永远卡死在学习期受限！正确做法是立即将预算合并收拢进表现最强的 1~2 个广告组，"
                "一次改完后严格执行『3 天静默锁定期（Hands-off）』，严禁盘中手痒频繁改价重置算法。"
            ),
        }
    if t5_low or "标题党" in persona:
        return {
            "scenario": (
                "某条广告用『70% OFF Flash Sale』吸睛，CTR 高达 2.9%，但外链点击到落地页浏览量（Click -> LPV）折损了 48%，"
                "且进站访客看到 10 支装整盒 Kit 批发价后 0 加购结账。这里同时踩中了哪两个致命坑？该如何整改？"
            ),
            "answer": (
                "标准操盘答案：踩中两大深坑：1）『Click -> LPV 严重折损』：优先排查合规斗篷（Cloaking）路由是否误杀了美国本土/波多黎各 T-Mobile/AT&T 真实买家蜂窝住宅 IP，或跨国首屏加载超时；"
                "2）『C 端噱头与 B2B 落地页严重错配』：低价折扣词招来贪便宜散客，进站看到 $165~$320 整盒冻干 Kit 直接跳失，不仅白烧点击费还污染像素人群画像。"
                "整改：修好斗篷白名单后，素材首屏必须亮出『10 Vials Kit · Tiered Clinic Bulk · Janoshik 99%+ COA』提前筛出精准买家。"
            ),
        }
    if "新手" in persona or buyer.experience == "novice":
        return {
            "scenario": (
                "看到兄弟站点 b1 的一张冻干瓶+COA 素材爆单，你想直接把原图下载下来改个文件名传到自己的独立 BM 账户里跟投，"
                "并在文案里写上『Semaglutide / S3maglutide Weight Loss Syringe Included』。这样做会引发什么灾难？"
            ),
            "answer": (
                "标准操盘答案：会引发双重灭顶之灾：1）『跨站同源素材连坐封户』：仅改文件名甚至微调亮度，图片底层感知哈希（pHash 相似度 > 85%）依然高度一致，"
                "Meta 机器视觉会判定两个独立 BM 背后是同一操盘主体，一旦单户风控直接跨 BM 关联连坐团灭；"
                "2）『一类药名谐音 + 针具医疗词秒炸户』：S3maglutide 谐音变体、Weight Loss 与 Syringe 均属必死红线。必须使用无敏感词盲标实拍或内部代号（GLP-S Research Kit），"
                "且跨站借鉴创意必须重拍/重构构图比例、调色温对比度并抹除 EXIF 元数据，确保 pHash 相似度 <= 85%。"
            ),
        }
    return {
        "scenario": (
            f"你的主力系列本周跑出高 ROAS，其中美本（US）CPM $48，波多黎各（PR）CPM 仅 $24 且出了 2 笔满 $600 的诊所混批大单，"
            f"但主推胜图近 7 日展示频次（Frequency）已升至 2.45。在严守单站 site_cap 上限的前提下，今天该怎么扩量与换血？"
        ),
        "answer": (
            "标准操盘答案：1）扩量铁律：单次加预算幅度严格锁死 <= +20%，且全站各系列总预算之和绝不可突破 site_cap 硬上限；"
            "2）地区与 SKU 倾斜：利用波多黎各（USPS 本土免清关、低 CPM 高净利 POAS）剪刀差优势，将冗余测试配额向 RT-10-KIT / TZ-15-KIT 整盒阶梯批发的 US+PR 组合倾斜；"
            "3）防疲劳换血：频次 > 2.3 说明窄受众池已审美疲劳，切勿直接编辑在投老广告，应在同组一次性批量上新 2~3 套全新构图（如换冷链防震包装或无菌配制台实拍）承接流量。"
        ),
    }


def case_of_the_day(analyses: list[dict], date: str) -> dict | None:
    """Pick one real situation from today's data as a teaching case (stable for a given date)."""
    pool = []
    for a in analyses:
        for r in a.get("recs", []):
            if r["priority"] <= 2 and r["action"] in QUESTIONS and r["rule"] not in ("B7", "B8", "C8", "D1", "D2"):
                pool.append((a["buyer"]["id"], a["buyer"]["name"], r))
    if not pool:
        return None
    by_rule: dict[str, list] = {}
    for item in pool:
        by_rule.setdefault(item[2]["rule"], []).append(item)
    rule_ids = sorted(by_rule)
    seed = int(hashlib.sha256(date.encode()).hexdigest(), 16)
    rule_id = rule_ids[seed % len(rule_ids)]
    bid, bname, r = sorted(by_rule[rule_id], key=lambda x: (x[2]["priority"], x[0]))[0]
    return {
        "buyer_id": bid,
        "buyer": bname,
        "rule": rule_id,
        "topic": rules.name(rule_id),
        "entity": r["entity_name"],
        "situation": r["why"],
        "question": _(QUESTIONS[r["action"]]),
        "answer": _("{title}. {how}", title=r["title"], how=r["how"]),
        "principle": rules.learn(rule_id),
    }


METRICS = {"cpa", "roas", "poas", "purchases", "spend", "ctr", "cvr"}


def resolve_predictions(con, as_of: str) -> list[dict]:
    out = []
    for p in con.execute("SELECT * FROM predictions WHERE resolved=0 AND due<=?", (as_of,)).fetchall():
        last = metrics.data_span(con, p["buyer_id"])[1]
        if not last or last < p["due"]:
            continue
        start = util.shift(p["due"], -(p["window_days"] - 1))
        if p["level"] == "account" or not p["entity_id"]:
            a = metrics.account(con, p["buyer_id"], start, p["due"])
        else:
            a = metrics.agg(con, p["buyer_id"], start, p["due"], p["level"]).get(p["entity_id"])
        actual = getattr(a, p["metric"], None) if a else None
        if actual is None:
            continue
        came_true = int(actual < p["threshold"]) if p["op"] == "below" else int(actual > p["threshold"])
        con.execute("UPDATE predictions SET resolved=1, came_true=?, actual=? WHERE id=?", (came_true, actual, p["id"]))
        out.append({**dict(p), "actual": actual, "came_true": came_true})
    con.commit()
    return out


def calibration(con, who: str | None = None) -> dict:
    where, params = ("WHERE resolved=1 AND who=?", (who,)) if who else ("WHERE resolved=1", ())
    rows = con.execute(f"SELECT who, confidence, came_true FROM predictions {where}", params).fetchall()
    if not rows:
        return {"n": 0}
    brier = sum((r["confidence"] - r["came_true"]) ** 2 for r in rows) / len(rows)
    buckets: dict[str, list] = {}
    for r in rows:
        c = r["confidence"]
        b = "50–59%" if c < 0.6 else "60–69%" if c < 0.7 else "70–79%" if c < 0.8 else "80–89%" if c < 0.9 else "90–100%"
        buckets.setdefault(b, []).append(r["came_true"])
    table = [{"said": b, "n": len(v), "happened": sum(v) / len(v)} for b, v in sorted(buckets.items())]
    return {"n": len(rows), "brier": brier, "table": table, "hit_rate": sum(r["came_true"] for r in rows) / len(rows)}
