"""Daily analysis: per-buyer full-funnel & POAS diagnosis, plus cross-site Boss Internal Reference."""
from __future__ import annotations

import json

from . import coach, creative, funnel, i18n, metrics, planner, rules, stage as stage_mod, tracking, util
from .i18n import N_, _
from .planner import make_rec
from .util import div

GAP_UPLOADS = ("meta", "woo", "behavior")


def _window(con, cfg, buyer, start, end) -> dict:
    a = metrics.account(con, buyer.id, start, end)
    out = a.as_dict()
    if metrics.has_orders(con, buyer.id):
        vip_thr = float(cfg.domain.get("vip_order_threshold_usd") or cfg.settings["economics"].get("vip_order_threshold", 600.0))
        o = metrics.orders(con, buyer.id, start, end, cfg.s("orders", "failed_statuses"), vip_threshold=vip_thr)
        prof = metrics.peptides_profit_summary(cfg, con, buyer, start, end)
        out.update(
            store_orders=o["paid"],
            store_net=o["net"],
            store_aov=o["aov"],
            blended_roas=div(o["net"], a.spend),
            store_meta_orders=o["meta_orders"],
            store_meta_net=o["meta_net"],
            utm_roas=div(o["meta_net"], a.spend) if o["meta_orders"] else None,
            net_profit=prof["net_profit"],
            poas=prof["poas"],
            vip_orders=prof["vip_orders"],
            pending_orders=prof["pending_orders"],
        )
    else:
        out.update(
            store_orders=None,
            store_net=None,
            store_aov=None,
            blended_roas=None,
            store_meta_orders=None,
            store_meta_net=None,
            utm_roas=None,
            net_profit=None,
            poas=None,
            vip_orders=None,
            pending_orders=None,
        )
    return out


def data_gaps(cfg, con, buyer, as_of: str, requested: str, econ: dict) -> list[dict]:
    gaps = []
    if as_of < requested:
        n = util.days_between(as_of, requested)
        gaps.append(
            {
                "kind": "meta",
                "what": _("Meta ads export"),
                "detail": _("latest ad data is {as_of}, {days} day(s) behind {requested}", as_of=as_of, days=n, requested=requested),
            }
        )
    w7 = util.shift(as_of, -6)
    first = metrics.data_span(con, buyer.id)[0]
    have = {
        r["date"]
        for r in con.execute("SELECT DISTINCT date FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ?", (buyer.id, w7, as_of))
    }
    missing = [d for d in util.daterange(max(w7, first or w7), as_of) if d not in have]
    if missing:
        gaps.append(
            {
                "kind": "meta",
                "what": _("Meta ads export"),
                "detail": _(
                    "no rows for {dates} (fine if nothing ran those days; otherwise re-export the last 7 days)",
                    dates=_(", ").join(missing),
                ),
            }
        )
    o_last = metrics.orders_coverage(con, buyer.id)[1]
    if not o_last:
        gaps.append({"kind": "woo", "what": _("WooCommerce orders export"), "detail": _("never uploaded")})
    elif o_last < util.shift(as_of, -1):
        gaps.append(
            {"kind": "woo", "what": _("WooCommerce orders export"), "detail": _("order exports on file cover up to {date}", date=o_last)}
        )
    b = con.execute("SELECT MAX(date_end) d FROM behavior WHERE buyer_id=?", (buyer.id,)).fetchone()["d"]
    if not b:
        gaps.append({"kind": "behavior", "what": _("Site behaviour export"), "detail": _("never uploaded (landing-page diagnosis is off)")})
    elif b < util.shift(as_of, -7):
        gaps.append({"kind": "behavior", "what": _("Site behaviour export"), "detail": _("latest is {date}", date=b)})
    for col, label in (("lpv", N_("Landing page views")), ("atc", N_("Adds to cart")), ("ic", N_("Checkouts initiated"))):
        n = con.execute(
            f"SELECT COUNT({col}) n FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ?", (buyer.id, w7, as_of)
        ).fetchone()["n"]
        if not n:
            gaps.append({"kind": "column", "what": _("Meta export column"), "detail": _("'{column}' is not in the export", column=_(label))})
    if not con.execute(
        "SELECT 1 FROM entity_attrs WHERE buyer_id=? AND level='adset' AND budget IS NOT NULL LIMIT 1", (buyer.id,)
    ).fetchone() and not con.execute(
        "SELECT 1 FROM entity_attrs WHERE buyer_id=? AND level='campaign' AND budget IS NOT NULL LIMIT 1", (buyer.id,)
    ).fetchone():
        gaps.append(
            {
                "kind": "column",
                "what": _("Meta export column"),
                "detail": _("no 'Ad set budget' / 'Campaign budget' column: current budgets are estimated from recent spend"),
            }
        )
    if econ["margin_assumed"]:
        gaps.append(
            {
                "kind": "margin",
                "what": _("Gross margin"),
                "detail": _("assumed {margin:.0%}; set gross_margin_pct for {buyer} in config/buyers.toml", margin=econ["margin"], buyer=buyer.id),
            }
        )
    return gaps


def finish_recs(recs: list[dict]) -> None:
    order = {rid: i for i, rid in enumerate(rules.DISPLAY_ORDER)}
    for r in recs:
        r["learn"] = rules.learn(r["rule"])
        r["rule_name"] = rules.name(r["rule"])
    recs.sort(key=lambda r: (r["priority"], order[r["rule"]], str(r["entity_id"] or "")))


def run_buyer(cfg, con, buyer, requested: str) -> dict:
    cur = util.cur_symbol(cfg.s("general", "currency"))
    first, last = metrics.data_span(con, buyer.id)
    base = {
        "buyer": {
            "id": buyer.id,
            "name": buyer.label,
            "site": buyer.site,
            "experience": buyer.experience,
            "persona": buyer.persona,
            "product": buyer.product,
        },
        "requested_date": requested,
        "currency": cur,
    }
    if not first or first > requested:
        base.update(
            status="no_data",
            as_of=None,
            recs=[],
            gaps=[{"kind": "meta", "what": _("Meta ads export"), "detail": _("nothing uploaded yet (see docs/02-daily-upload-guide.md)")}],
        )
        return base
    as_of = min(requested, last)
    econ = metrics.economics(cfg, con, buyer, as_of)
    track = tracking.check(cfg, con, buyer, as_of, cur)
    stg = stage_mod.evaluate(cfg, con, buyer, as_of, econ, track)
    plan = planner.plan(cfg, con, buyer, as_of, econ, track, stg, cur)
    crea = creative.analyze(cfg, con, buyer, as_of, econ, plan, cur)
    fun = funnel.analyze(cfg, con, buyer, as_of, econ, cur)
    gaps = data_gaps(cfg, con, buyer, as_of, requested, econ)

    recs: list[dict] = []
    for c in track["checks"]:
        if c["level"] in ("warn", "fail"):
            recs.append(
                make_rec(
                    c["rule"], c.get("priority") or (1 if c["level"] == "fail" else 2), "account",
                    "tracking:" + c["rule"], _("Tracking"), "fix", c["title"], c["detail"], c["fix"],
                    "high" if c["level"] == "fail" else "medium",
                )
            )
    recs += plan["recs"] + crea["recs"] + fun["recs"]
    stale = [g for g in gaps if g["kind"] in GAP_UPLOADS]
    if stale:
        recs.append(
            make_rec(
                "D1", 1 if as_of < util.shift(requested, -1) else 3, "account", "data", _("Uploads"), "hygiene",
                _("Uploads are missing or out of date"),
                _("; ").join(_("{what}: {detail}", what=g["what"], detail=g["detail"]) for g in stale) + _("."),
                _("Upload today's files (docs/02-daily-upload-guide.md). The Meta export should always cover the last 7 days."),
                "high",
            )
        )
    if econ["margin_assumed"]:
        recs.append(
            make_rec(
                "D2", 2, "account", "margin", _("Economics"), "owner", _("Confirm the gross margin for this site"),
                _("Breakeven ROAS {be_roas:.2f} and every decision below assume a {margin:.0%} margin.", be_roas=econ["be_roas"], margin=econ["margin"]),
                _("Owner: give the real figure (revenue minus product cost, shipping and payment fees, as a share of revenue) and Claude will set gross_margin_pct for {buyer}.", buyer=buyer.id),
                "high",
            )
        )
    finish_recs(recs)

    score = coach.scorecard(cfg, con, buyer, as_of, crea, track, recs)

    w = lambda n: util.shift(as_of, -(n - 1))  # noqa: E731
    windows = {
        "d1": _window(con, cfg, buyer, as_of, as_of),
        "d3": _window(con, cfg, buyer, w(3), as_of),
        "d7": _window(con, cfg, buyer, w(7), as_of),
        "p7": _window(con, cfg, buyer, util.shift(as_of, -13), util.shift(as_of, -7)),
        "d14": _window(con, cfg, buyer, w(14), as_of),
    }
    peptides7 = metrics.peptides_profit_summary(cfg, con, buyer, w(7), as_of)
    freq_max = float(cfg.settings["creative"].get("fatigue_frequency_max", 2.3))
    high_freq_ads = [
        {"name": x["name"], "adset": x["adset"], "freq": round(x["freq7"], 2), "ctr": x["ctr"]}
        for x in crea["board"]
        if x.get("freq7") is not None and x["freq7"] > freq_max
    ]
    peptides7["high_freq_ads"] = high_freq_ads
    peptides7["checkout_breaker"] = plan.get("checkout_breaker") or fun.get("checkout_breaker")
    peptides7["buyer_question"] = coach.buyer_daily_question(buyer, windows["d1"], windows["d7"], peptides7, stg, fun)

    series = metrics.daily(con, buyer.id, w(14), as_of)
    od = metrics.orders_daily(con, buyer.id, w(14), as_of)
    for d in series:
        d["store_orders"] = od.get(d["date"], {}).get("orders")
        d["store_net"] = od.get(d["date"], {}).get("net")

    base.update(
        status="ok",
        as_of=as_of,
        stale_days=util.days_between(as_of, requested),
        econ=econ,
        tracking=track,
        stage=stg,
        plan=plan,
        creative=crea,
        funnel=fun,
        peptides=peptides7,
        gaps=gaps,
        recs=recs,
        scorecard=score,
        windows=windows,
        series=series,
        notes=[
            dict(r)
            for r in con.execute(
                "SELECT date, author, text FROM notes WHERE buyer_id=? AND date>=? ORDER BY id DESC LIMIT 5",
                (buyer.id, util.shift(as_of, -3)),
            )
        ],
    )
    return base


def persist(con, analysis: dict) -> None:
    if analysis.get("status") != "ok":
        return
    bid, day = analysis["buyer"]["id"], analysis["as_of"]
    existing = {
        (r["rule_id"], r["level"], r["entity_id"]): r
        for r in con.execute(
            "SELECT id, rule_id, level, entity_id, status FROM recommendations WHERE buyer_id=? AND date=?", (bid, day)
        )
    }
    keys = set()
    for r in analysis["recs"]:
        key = (r["rule"], r["level"], r["entity_id"])
        keys.add(key)
        vals = (
            r["priority"], r["entity_name"], r["action"], r["title"], r["why"], r["how"], r["learn"], r["confidence"],
            r["current_budget"], r["proposed_budget"], json.dumps(r["evidence"], default=str),
        )
        if key in existing:
            con.execute(
                "UPDATE recommendations SET priority=?, entity_name=?, action=?, title=?, why=?, how=?, learn=?, "
                "confidence=?, current_budget=?, proposed_budget=?, evidence=? WHERE id=?",
                (*vals, existing[key]["id"]),
            )
            r["id"], r["status"] = existing[key]["id"], existing[key]["status"]
        else:
            cur = con.execute(
                "INSERT INTO recommendations (buyer_id, date, rule_id, level, entity_id, priority, entity_name, action, "
                "title, why, how, learn, confidence, current_budget, proposed_budget, evidence) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (bid, day, *key, *vals),
            )
            r["id"], r["status"] = cur.lastrowid, "proposed"
    for key, row in existing.items():
        if key not in keys and row["status"] == "proposed":
            con.execute("DELETE FROM recommendations WHERE id=?", (row["id"],))
    st = analysis["stage"]
    con.execute(
        "INSERT OR REPLACE INTO stage_history (buyer_id, date, stage, name, facts) VALUES (?,?,?,?,?)",
        (bid, day, st["stage"], st["name"], json.dumps(st["facts"], default=str)),
    )
    hist = con.execute(
        "SELECT date, stage FROM stage_history WHERE buyer_id=? AND date<=? ORDER BY date DESC", (bid, day)
    ).fetchall()
    since = day
    for h in hist:
        if h["stage"] != st["stage"]:
            break
        since = h["date"]
    st["since"] = since
    st["previous_stage"] = next((h["stage"] for h in hist if h["date"] < since), None)
    con.commit()


def attach(con, analysis: dict) -> None:
    if analysis.get("status") != "ok":
        return
    bid, day = analysis["buyer"]["id"], analysis["as_of"]
    existing = {
        (r["rule_id"], r["level"], r["entity_id"]): r
        for r in con.execute(
            "SELECT id, rule_id, level, entity_id, status FROM recommendations WHERE buyer_id=? AND date=?", (bid, day)
        )
    }
    for r in analysis["recs"]:
        row = existing.get((r["rule"], r["level"], r["entity_id"]))
        r["id"], r["status"] = (row["id"], row["status"]) if row else (None, "proposed")
    st = analysis["stage"]
    hist = con.execute(
        "SELECT date, stage FROM stage_history WHERE buyer_id=? AND date<=? ORDER BY date DESC", (bid, day)
    ).fetchall()
    since = day
    for h in hist:
        if h["stage"] != st["stage"]:
            break
        since = h["date"]
    st["since"] = since
    st["previous_stage"] = next((h["stage"] for h in hist if h["date"] < since), None)


IDEA = {
    "angle": N_("angle '{value}' (run by {buyers}: {ads} ads, ROAS {roas:.2f}, {purchases:.0f} purchases)"),
    "hook": N_("hook '{value}' (run by {buyers}: {ads} ads, ROAS {roas:.2f}, {purchases:.0f} purchases)"),
}


def cross_site_ideas(ok: list[dict], tags: list[dict]) -> None:
    tested: dict[str, set] = {}
    for t in tags:
        for b in t["buyers"]:
            tested.setdefault(b, set()).add((t["type"], t["value"]))
    for a in ok:
        bid = a["buyer"]["id"]
        if a["stage"]["stage"] < 2:
            continue
        own = a["windows"]["d14"].get("roas") or 0
        ideas = [
            t
            for t in tags
            if t["type"] in ("angle", "hook")
            and len([b for b in t["buyers"] if b != bid]) >= 2
            and t["purchases"] >= 10
            and t["roas"] is not None
            and t["roas"] >= a["econ"]["be_roas"]
            and t["roas"] > own * 1.15
            and (t["type"], t["value"]) not in tested.get(bid, set())
        ]
        ideas.sort(key=lambda t: -t["roas"])
        ideas = ideas[:3]
        if not ideas:
            continue
        lines = _("; ").join(
            _(IDEA[t["type"]], value=t["value"], buyers=_(", ").join(t["buyers"]), ads=t["ads"], roas=t["roas"], purchases=t["purchases"])
            for t in ideas
        )
        a["recs"].append(
            make_rec(
                "C9", 3, "account", "cross-site", _("Ideas from the other sites"), "test",
                _("Test what works on other sites: {ideas}", ideas=_(", ").join(repr(t["value"]) for t in ideas)),
                _("Last 14 days, patterns this site has not run: {ideas}. This site's own 14-day ROAS is {roas:.2f}.", ideas=lines, roas=own),
                _(
                    "Ask the buyer of the best-performing site for the creative and its brief, adapt it to this site's "
                    "product, and add it as a new ad in the ad set that is already working. One idea at a time."
                ),
                "low", evidence={"ideas": ideas},
            )
        )


def _build_boss_briefing(ok: list[dict]) -> dict:
    """Aggregate global Peptides POAS, US vs PR scissors, B2B $600+ mix, fatigue & SKU profitability."""
    tot_spend = sum(a["windows"]["d7"].get("spend") or 0.0 for a in ok)
    tot_net_rev = sum((a.get("peptides") or {}).get("net_revenue") or 0.0 for a in ok)
    tot_net_profit = sum((a.get("peptides") or {}).get("net_profit") or 0.0 for a in ok)
    tot_reserve = sum((a.get("peptides") or {}).get("rolling_reserve") or 0.0 for a in ok)
    tot_vip_orders = sum((a.get("peptides") or {}).get("vip_orders") or 0 for a in ok)
    tot_vip_net = sum((a.get("peptides") or {}).get("vip_net") or 0.0 for a in ok)
    tot_pending = sum((a.get("peptides") or {}).get("pending_orders") or 0 for a in ok)

    reg_agg: dict[str, dict] = {}
    sku_agg: dict[str, dict] = {}
    high_freq_all: list[dict] = []
    breaker_sites: list[str] = []

    for a in ok:
        pep = a.get("peptides") or {}
        if (pep.get("checkout_breaker") or {}).get("active"):
            breaker_sites.append(a["buyer"]["name"])
        for hf in pep.get("high_freq_ads") or []:
            high_freq_all.append({**hf, "buyer": a["buyer"]["name"], "site": a["buyer"]["site"]})
        for reg, rdata in (pep.get("regions") or {}).items():
            b = reg_agg.setdefault(reg, {"region": reg, "spend": 0.0, "impressions": 0.0, "paid": 0, "net": 0.0, "vip": 0})
            b["spend"] += rdata.get("spend") or 0.0
            b["impressions"] += rdata.get("impressions") or 0.0
            b["paid"] += rdata.get("paid") or 0
            b["net"] += rdata.get("net") or 0.0
            b["vip"] += rdata.get("vip") or 0
        for sk in pep.get("sku_sales") or []:
            s = sku_agg.setdefault(
                sk["sku"],
                {"sku": sk["sku"], "name": sk["name"], "tier_tag": sk.get("tier_tag", ""), "qty": 0.0, "revenue": 0.0, "net_profit": 0.0},
            )
            s["qty"] += sk["qty"]
            s["revenue"] += sk["revenue"]
            s["net_profit"] += sk["net_profit"]

    for reg, b in reg_agg.items():
        b["cpm"] = div(b["spend"] * 1000.0, b["impressions"])
        b["aov"] = div(b["net"], b["paid"])
        b["poas"] = div(b["net"] * 0.64, b["spend"]) if b["spend"] > 0 else None

    top_skus = sorted(sku_agg.values(), key=lambda x: -x["net_profit"])
    return {
        "spend7": round(tot_spend, 2),
        "net_revenue7": round(tot_net_rev, 2),
        "net_profit7": round(tot_net_profit, 2),
        "rolling_reserve7": round(tot_reserve, 2),
        "global_poas7": div(tot_net_profit, tot_spend) if tot_spend > 0 else None,
        "vip_orders7": tot_vip_orders,
        "vip_net7": round(tot_vip_net, 2),
        "vip_share7": div(tot_vip_net, tot_net_rev),
        "pending_orders7": tot_pending,
        "breaker_sites": breaker_sites,
        "regions": reg_agg,
        "top_skus": top_skus,
        "high_freq_ads": high_freq_all,
    }


def run_all(cfg, con, requested: str, buyer_ids: list[str] | None = None, store: bool = True) -> dict:
    analyses = []
    for b in cfg.buyers:
        if buyer_ids and b.id not in buyer_ids:
            continue
        analyses.append(run_buyer(cfg, con, b, requested))
    ok = [a for a in analyses if a.get("status") == "ok"]
    as_of_max = max((a["as_of"] for a in ok), default=requested)
    tags = creative.tag_table(con, as_of_max, [b.id for b in cfg.buyers]) if ok else []
    cross_site_ideas(ok, tags)
    for a in ok:
        finish_recs(a["recs"])
        (persist if store else attach)(con, a)
    case = coach.case_of_the_day(ok, requested)
    boss_briefing = _build_boss_briefing(ok) if ok else {}
    return {"date": requested, "analyses": analyses, "tags": tags, "case": case, "boss_briefing": boss_briefing}


def translations(cfg, con, requested: str, buyer_ids: list[str] | None = None, only: list[str] | None = None) -> dict:
    out = {}
    for code in only if only is not None else i18n.written(cfg):
        with i18n.use(code):
            out[code] = run_all(cfg, con, requested, buyer_ids, store=False)
    return out
