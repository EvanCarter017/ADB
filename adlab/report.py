"""Render analysis facts as Markdown briefs: one per buyer, plus a team summary for the owner."""
from __future__ import annotations

import json
from pathlib import Path

from . import i18n, util
from .i18n import N_, _
from .util import delta, money, num, pct, prob, ratio, spark

ICON = {"ok": "✅", "info": "ℹ️", "warn": "⚠️", "fail": "❌"}

# Texts for the values the analysis carries as keys. They are only marked here: this module is imported
# once while the language changes per document, so each is translated where it is read (see _label).
ACTION_WORD = {"scale": N_("Raise"), "cut": N_("Lower"), "pause": N_("Pause"), "hold": N_("Hold"), "trim": N_("Trim (cap)"),
               "keep": N_("Keep"), "merge": N_("Merge")}
PRIORITY_TITLE = {1: N_("Priority 1 · do today"), 2: N_("Priority 2 · this week"), 3: N_("Priority 3 · when the above is done")}
TRACKING_HEALTH = {"ok": N_("Tracking **OK**"), "warn": N_("Tracking **WARN**"), "fail": N_("Tracking **FAIL**")}
# how much purchase signal the pixel gets (stage.py), with the yardstick it is read against
SIGNAL_TEXT = {"none": N_("none; full signal is about 50 a week per ad set"),
               "thin": N_("thin; full signal is about 50 a week per ad set"),
               "building": N_("building; full signal is about 50 a week per ad set"),
               "full": N_("full; full signal is about 50 a week per ad set")}
# where an ad set stands in Meta's learning phase (planner.py)
LEARNING_WORD = {"learning": N_("learning"), "learning_limited": N_("learning limited"), "out of learning": N_("out of learning"),
                 "learning (inferred)": N_("learning (inferred)"), "out of learning (inferred)": N_("out of learning (inferred)")}
BUDGET_KIND = {"cbo": N_("campaign budget"), "abo": N_("ad set budgets"), "unknown": N_("budget type unknown")}
CONFIDENCE = {"low": N_("confidence low"), "medium": N_("confidence medium"), "high": N_("confidence high")}
# the parts of an ad name that the naming convention defines (creative.tag_table)
TAG_WORD = {"format": N_("format"), "angle": N_("angle"), "hook": N_("hook")}


def _label(table: dict, value, other: str) -> str:
    """The text of a key in the language in force; ``other`` is shown for a value the table does not know."""
    return _(table[value]) if value in table else other


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |")
    return out


def _prob(p) -> str:
    return prob(p)


def buyer_brief(a: dict) -> str:
    b = a["buyer"]
    cur = a.get("currency", "$")
    L: list[str] = [_("# Daily brief · {buyer} · {site}", buyer=b["name"], site=b["site"] or b["id"]), ""]
    if a.get("status") != "ok":
        L += [_("**No ad data has been uploaded for this buyer yet.**"), "",
              _("Upload the Meta ads export, the WooCommerce orders export and the creatives "
                "(see `{guide}`), then run `{command}`.", guide="docs/02-daily-upload-guide.md", command="python -m adlab daily"), ""]
        return "\n".join(L)

    st, tr, econ, w = a["stage"], a["tracking"], a["econ"], a["windows"]
    if a["stale_days"]:
        # "day(s)" is how the English has always read; another language words {days} its own way
        data = _("Data through **{date}** — **{days} day(s) behind** the requested {requested_date}",
                 date=a["as_of"], days=a["stale_days"], requested_date=a["requested_date"])
    else:
        data = _("Data through **{date}**", date=a["as_of"])
    if st.get("since"):
        stage = _("Stage **{stage} · {name}** since {since}", stage=st["stage"], name=st["name"], since=st["since"])
    else:
        stage = _("Stage **{stage} · {name}**", stage=st["stage"], name=st["name"])
    tracking = _label(TRACKING_HEALTH, tr["health"], _("Tracking **{health}**", health=tr["health"].upper()))
    L += [_(" · ").join([data, stage, tracking]), "", _("> **Focus at this stage:** {focus}", focus=st["focus"]), ""]

    # ---- 30 seconds ----
    top = [r for r in a["recs"] if r["priority"] == 1][:3] or a["recs"][:3]
    L += [_("## Today in 30 seconds"), ""]
    if top:
        for i, r in enumerate(top, 1):
            # the first sentence of the reason: how a sentence ends, and what follows it, is the language's own
            first = r["why"].split(_(". "))[0].rstrip(_("."))
            L.append(_("{number}. **{title}** — {reason}.", number=i, title=r["title"], reason=first))
    else:
        L.append(_("Nothing needs changing today. Leave the account alone and prepare next week's creatives."))
    L.append("")

    # ---- scoreboard ----
    d1, d3, d7, p7 = w["d1"], w["d3"], w["d7"], w["p7"]

    def row(label, key, fmt, better_high=True):
        return [label, fmt(d1.get(key)), fmt(d3.get(key)), fmt(d7.get(key)), fmt(p7.get(key)), delta(d7.get(key), p7.get(key))]

    m = lambda x: money(x, cur)  # noqa: E731
    rows = [
        row(_("Spend"), "spend", m), row(_("Purchases (Meta)"), "purchases", num),
        row(_("Cost per purchase"), "cpa", m), row(_("ROAS (Meta)"), "roas", ratio),
        row(_("Store orders, all sources"), "store_orders", num), row(_("Store revenue after refunds"), "store_net", m),
        row(_("Blended ROAS (store revenue ÷ ad spend)"), "blended_roas", ratio),
        row(_("ROAS on UTM-tagged orders only"), "utm_roas", ratio),
        row(_("CPM"), "cpm", m), row(_("Click rate"), "ctr", lambda x: pct(x, 2)),
        row(_("Landing rate"), "lpv_rate", lambda x: pct(x, 0)), row(_("Purchases per click"), "cvr", lambda x: pct(x, 2)),
    ]
    L += [_("## Scoreboard"), ""] + \
         _table(["", _("Yesterday"), _("3 days"), _("7 days"), _("Previous 7"), _("7d vs previous")], rows) + [""]
    if econ["margin_assumed"]:
        breakeven = _("Breakeven ROAS **{roas:.2f}** ({margin:.0%} margin, ASSUMED)", roas=econ["be_roas"], margin=econ["margin"])
    else:
        breakeven = _("Breakeven ROAS **{roas:.2f}** ({margin:.0%} margin)", roas=econ["be_roas"], margin=econ["margin"])
    if econ["aov"]:
        order_value = _("order value {order_value} ({source})", order_value=m(econ["aov"]), source=econ["aov_source"])
    else:
        order_value = _("order value unknown ({source})", source=econ["aov_source"])
    L += [_(" · ").join([breakeven, _("target ROAS **{roas:.2f}**", roas=econ["target_roas"]),
                         _("breakeven cost per purchase **{cost_per_purchase}**", cost_per_purchase=m(econ["be_cpa"])),
                         _("target **{target_cost_per_purchase}**", target_cost_per_purchase=m(econ["target_cpa"])),
                         order_value]) + _("."), ""]
    s = a["series"]
    cpa_series = [util.div(d["spend"], d["purchases"]) for d in s]
    L += [_("14-day trend ({first_day} → {last_day}): spend `{spend}` · purchases `{purchases}` · cost per purchase `{cost_per_purchase}`",
            first_day=s[0]["date"][5:], last_day=s[-1]["date"][5:], spend=spark([d["spend"] for d in s]),
            purchases=spark([d["purchases"] for d in s]), cost_per_purchase=spark(cpa_series)), "",
          _("*Three ROAS figures, three questions.* Meta ROAS: what Meta credits to the ads (generous: includes "
            "view-through). UTM ROAS: orders that provably arrived from an ad click (strict). Blended: everything the "
            "store sold ÷ ad spend (the business truth, but includes sales the ads did not cause). "
            "The real effect of the ads lies between the strict and the generous figure."), ""]

    # ---- pixel & tracking ----
    f = st["facts"]
    L += [_("## Pixel and tracking"), ""]
    if f:
        need = f.get("daily_budget_to_exit_learning")
        signal = _label(SIGNAL_TEXT, st["signal"], _("{signal}; full signal is about 50 a week per ad set", signal=st["signal"]))
        if f.get("volatility") is not None:
            regularity = _("- Regularity: sales on **{days7}/7** and **{days14}/14** days · day-to-day swing: {swing:.1f}× luck",
                           days7=f["sale_days7"], days14=f["sale_days14"], swing=f["volatility"])
        else:
            regularity = _("- Regularity: sales on **{days7}/7** and **{days14}/14** days · day-to-day swing: not measurable yet",
                           days7=f["sale_days7"], days14=f["sale_days14"])
        L += [_("- Signal: **{purchases:.0f} purchases in 7 days** ({signal}) · {per_day:.1f} a day",
                purchases=f["p7"], signal=signal, per_day=f["purchases_per_day"]),
              regularity,
              _("- History: {days} days of data, {purchases:.0f} purchases in total",
                days=f["days_of_data"], purchases=f["lifetime_purchases"])]
        if need and f.get("cpa_ref_source") == "actual":
            L.append(_("- One ad set needs about **{budget}/day** to collect 50 purchases a week at the current "
                       "cost per purchase ({cost_per_purchase}).", budget=m(need), cost_per_purchase=m(f["cpa_ref"])))
        elif need:
            L.append(_("- One ad set needs about **{budget}/day** to collect 50 purchases a week at the TARGET "
                       "cost per purchase ({cost_per_purchase}).", budget=m(need), cost_per_purchase=m(f["cpa_ref"])))
    if st["blockers"]:
        L += ["", _("**What stands between this site and the next stage:**")] + [f"- {x}" for x in st["blockers"]]
    L += ["", _("**Tracking checks**"), ""]
    for c in tr["checks"]:
        L.append(_("- {icon} **{title}** — {detail}", icon=ICON[c["level"]], title=c["title"], detail=c["detail"]))
        if c["fix"] and c["level"] in ("warn", "fail"):
            L.append("  " + _("- Fix: {fix}", fix=c["fix"]))
    L.append("")

    # ---- budget plan ----
    L += [_("## Budget plan"), ""]
    if not a["plan"]["campaigns"]:
        L += [_("No campaign spent in the last two days."), ""]
    for c in a["plan"]["campaigns"]:
        cap = _("Cap {cap}/day", cap=m(c["cap"])) if c["cap"] is not None else _("Cap **not set**")
        if c["estimated"]:
            set_now = _("set in Ads Manager {budget}/day (estimated from spend)", budget=m(c["current_total"]))
        else:
            set_now = _("set in Ads Manager {budget}/day", budget=m(c["current_total"]))
        kind = _(BUDGET_KIND[c["type"]])
        L += [f"### {c['name']}", "",
              _(" · ").join([cap, set_now, _("**plan {budget}/day**", budget=m(c["proposed_total"])),
                             _("spent yesterday {spend}", spend=m(c["spend_yesterday"])),
                             _("7-day ROAS {roas}", roas=ratio(c["roas7"])), kind]), ""]
        rows = []
        if c.get("campaign_row"):
            r = c["campaign_row"]
            rows.append([_("**Campaign budget**"), "", m(c["spend7"]), num(c["purchases7"]), m(c["cpa7"]), ratio(c["roas7"]),
                         _prob(r["p_target"]), m(r["current"]), m(r["proposed"]), _label(ACTION_WORD, r["action"], r["action"]),
                         r["reason"]])
        for r in c["rows"]:
            now_b = m(r["current"]) if r["current"] is not None else "–"
            plan_b = m(r["proposed"]) if r["proposed"] is not None else "–"
            rows.append([r["name"], _label(LEARNING_WORD, r["learning"], r["learning"].replace("_", " ")), m(r["spend7"]),
                         num(r["purchases7"]), m(r["cpa7"]), ratio(r["roas7"]), _prob(r["p_target"]), now_b, plan_b,
                         _label(ACTION_WORD, r["action"], r["action"]), r["reason"]])
        L += _table([_("Ad set"), _("Learning phase"), _("Spend 7d"), _("Purch."), _("Cost/purch."), _("ROAS"), _("P(beats target)"),
                     _("Now/day"), _("Plan/day"), _("Action"), _("Why")], rows)
        if c["cap"] is not None and c.get("lifetime"):
            L += ["", _("Cap {cap}/day cannot be checked: this campaign runs on a lifetime budget "
                        "(the daily figures above are estimates from spend).", cap=m(c["cap"]))]
        elif c["cap"] is not None and c["proposed_total"] <= c["cap"] + 1e-6:
            L += ["", _("Plan total {plan} ≤ cap {cap} ✔", plan=m(c["proposed_total"]), cap=m(c["cap"]))]
        elif c["cap"] is not None:
            L += ["", _("Plan total {plan} > cap {cap} ✘", plan=m(c["proposed_total"]), cap=m(c["cap"]))]
        L.append("")
    L += [_("*P(beats target)* is the probability that the ad set's true cost per purchase is at or under target, given "
            "how much data it has. Below 20% on breakeven it is reduced, below 5% stopped, above 80% raised."), ""]

    # ---- actions ----
    L += [_("## Actions"), ""]
    novice = b.get("experience") == "novice"
    n = 0
    for pr in (1, 2, 3):
        group = [r for r in a["recs"] if r["priority"] == pr]
        if not group:
            continue
        L += ["### " + _(PRIORITY_TITLE[pr]), ""]
        for r in group:
            n += 1
            byline = [f"`{r['rule']}`", _label(CONFIDENCE, r["confidence"], _("confidence {level}", level=r["confidence"]))]
            if r.get("id"):
                byline.append(f"#{r['id']}")
            L += [f"**{n}. {r['title']}**  ", _(" · ").join(byline), "",
                  _("- **Why:** {why}", why=r["why"]), _("- **Do:** {how}", how=r["how"])]
            if novice or pr == 1:
                L.append(_("- **Learn:** {learn}", learn=r["learn"]))
            else:
                L.append(_("- **Principle:** {principle} (rulebook `{rule}`)", principle=r["rule_name"], rule=r["rule"]))
            L.append("")
    if n == 0:
        L += [_("No action needed."), ""]

    # ---- funnel ----
    fun = a["funnel"]
    L += [_("## Funnel"), ""]
    rows = [[_("CPM"), m(fun["cpm_now"]), m(fun["cpm_prev"]), m(fun["cpm_peer"]), ""]]
    for t in fun["table"]:
        flag = ""
        ref = min([x for x in (t["vs_prev"], t["vs_peer"]) if x is not None], default=None)
        if not t["enough"]:
            flag = _("too little data")
        elif ref is not None and ref < 0.75:
            flag = _("⚠️ weak")
        rows.append([t["label"], pct(t["now"], 2), pct(t["prev"], 2), pct(t["peer"], 2), flag])
    L += _table([_("Step"), _("Last 7 days"), _("Previous 7"), _("Other sites (median)"), ""], rows) + [""]
    if fun.get("orders7"):
        o = fun["orders7"]
        L += [_("Store, last 7 days: {paid:.0f} paid orders · {failed:.0f} failed/pending/cancelled "
                "({fail_rate} of attempts) · average order {order_value} · refunds {refund_rate} of revenue.",
                paid=o["paid"], failed=o["failed"], fail_rate=pct(o["fail_rate"], 0), order_value=m(o["aov"]),
                refund_rate=pct(o["refund_rate"], 1)), ""]
    if fun.get("pages"):
        rows = [[p["key"], num(p["sessions"]), pct(p["bounce"], 0),
                 _("{seconds}s", seconds=num(p["avg_sec"])) if p["avg_sec"] else "–",
                 pct(p["atc_rate"], 1), pct(p["cvr"], 2)] for p in fun["pages"]]
        L += [_("**Landing pages (paid traffic, last 7 days)**"), ""] + \
             _table([_("Page"), _("Sessions"), _("Bounce"), _("Avg. engaged time"), _("Add to cart"), _("Buy")], rows) + [""]
    if fun.get("devices"):
        L += [_("Devices: {devices}", devices=_(" · ").join(
            _("{device} {sessions} sessions, {buy_rate} buy", device=d["key"], sessions=num(d["sessions"]), buy_rate=pct(d["cvr"], 2))
            for d in fun["devices"])), ""]

    # ---- creative ----
    cr = a["creative"]
    L += [_("## Creative board"), ""]
    if cr["board"]:
        rows = []
        for x in cr["board"]:
            notes = []
            if x["fatigue"]:
                notes.append(_("fatigue: click rate −{drop:.0%}", drop=x["fatigue"]["drop"]))
            if x["lint"]:
                notes.append(_("copy: {findings}", findings=_(", ").join(h["id"] for h in x["lint"])))
            if x["code"] and not x["files"]:
                notes.append(_("no file"))
            if not x["code"]:
                notes.append(_("no creative code in name"))
            rows.append([x["name"], x["adset"] or "", _("{days}d", days=x["age_days"]) if x["age_days"] else "–", m(x["spend7"]),
                         pct(x["ctr"], 2), pct(x["hook_rate"], 0) if x["hook_rate"] is not None else "–",
                         pct(x["cvr"], 2), num(x["purchases7"]), m(x["cpa7"]), ratio(x["roas7"]), x["label"],
                         _("; ").join(notes)])
        L += _table([_("Ad"), _("Ad set"), _("Age"), _("Spend 7d"), _("Click rate"), _("Hook"), _("Buy/click"), _("Purch."),
                     _("Cost/purch."), _("ROAS"), _("Verdict"), _("Notes")], rows)
        L += ["", _("Account medians for ads with enough data: click rate {click_rate}, purchases per "
                    "click {buy_rate}. New ads in the last 7 days: {new_ads}.",
                    click_rate=pct(cr["median_ctr"], 2), buy_rate=pct(cr["median_cvr"], 2), new_ads=cr["new_ads_7d"]), ""]
    else:
        L += [_("No live ads."), ""]

    # ---- coaching ----
    sc = a["scorecard"]
    L += [_("## Coaching"), "", _("**This week's focus:** {focus}", focus=sc["focus"]), ""]
    yes = lambda v: "–" if v is None else (_("yes") if v else _("no"))  # noqa: E731
    if sc["last_upload"]:
        data = _("- Data: ad data on {days}/{expected} of the last days · last Meta upload {uploaded}",
                 days=sc["data_days"], expected=sc["data_days_expected"], uploaded=sc["last_upload"][:16].replace("T", " "))
    else:
        data = _("- Data: ad data on {days}/{expected} of the last days · last Meta upload never",
                 days=sc["data_days"], expected=sc["data_days_expected"])
    if sc["response_rate"] is not None:
        answered = _("- Recommendations in the last 14 days: {made} · answered: {answered} ({share})",
                     made=sc["recs_14d"], answered=sc["recs_answered_14d"], share=pct(sc["response_rate"], 0))
    else:
        answered = _("- Recommendations in the last 14 days: {made} · answered: {answered}",
                     made=sc["recs_14d"], answered=sc["recs_answered_14d"])
    L += [
        data,
        _("- Ad names follow the convention: {share} · creatives without a file: {missing} · orders traceable to ads: {traceable}",
          share=pct(sc["naming_ok"], 0), missing=sc["missing_files"], traceable=yes(sc["utm_ok"])),
        _("- Significant edits in 7 days: {edits} ({while_learning} on ad sets still learning) · new ads launched: {new_ads}",
          edits=sc["significant_edits_7d"], while_learning=sc["edits_while_learning_7d"], new_ads=sc["new_ads_7d"]),
        answered,
        "",
    ]
    if a.get("notes"):
        L += [_("**Recent notes from the buyer**"), ""] + \
             [_("- {date}: {note}", date=x["date"], note=util.clean_text(x["text"], 600)) for x in a["notes"]] + [""]

    # ---- gaps ----
    if a["gaps"]:
        L += [_("## Data gaps"), ""] + [_("- **{what}:** {detail}", what=g["what"], detail=g["detail"]) for g in a["gaps"]] + [""]

    L += ["---", "",
          _("Record what you did on the site's Today tab (Done / Not doing), or `{done_command}` · `{reject_command}`. "
            "Rule explanations: `{rulebook}`.", done_command="python -m adlab rec done <#>",
            reject_command='python -m adlab rec reject <#> --note "why"', rulebook="docs/06-rulebook.md"), ""]
    return "\n".join(L)


def team_summary(result: dict, cfg) -> str:
    cur = util.cur_symbol(cfg.s("general", "currency"))
    m = lambda x: money(x, cur)  # noqa: E731
    L = [_("# Team summary · {date}", date=result["date"]), ""]
    ok = [a for a in result["analyses"] if a.get("status") == "ok"]
    missing = [a for a in result["analyses"] if a.get("status") != "ok"]

    L += [_("## Sites at a glance"), ""]
    rows = []
    for a in ok:
        w = a["windows"]["d7"]
        t = a["plan"]["totals"]
        p1 = sum(1 for r in a["recs"] if r["priority"] == 1)
        rows.append([
            a["buyer"]["name"], _("{stage} · {name}", stage=a["stage"]["stage"], name=a["stage"]["name"]),
            ICON[a["tracking"]["health"]],
            a["as_of"][5:] + (" ⏳" if a["stale_days"] else ""), m(w["spend"]), num(w["purchases"]), m(w["cpa"]),
            ratio(w["roas"]), ratio(w.get("blended_roas")), f"{a['econ']['be_roas']:.2f}",
            _("{budget} / {cap}", budget=m(t["current"]), cap=m(t["cap"])) if t["cap"] is not None
            else _("{budget} / no cap", budget=m(t["current"])),
            m(t["proposed"]), str(p1),
        ])
    for a in missing:
        rows.append([a["buyer"]["name"], _("no data"), "–", "–", "–", "–", "–", "–", "–", "–", "–", "–", "–"])
    L += _table([_("Buyer"), _("Stage"), _("Tracking"), _("Data to"), _("Spend 7d"), _("Purch. 7d"), _("Cost/purch."),
                 _("ROAS (Meta)"), _("Blended ROAS"), _("Breakeven"), _("Budget set / cap"), _("Plan"), _("P1")], rows) + [""]
    tot_spend = sum(a["windows"]["d7"]["spend"] or 0 for a in ok)  # a site without that column has None
    tot_p = sum(a["windows"]["d7"]["purchases"] or 0 for a in ok)  # a site without that column has None
    tot_v = sum(a["windows"]["d7"]["purchase_value"] or 0 for a in ok)  # a site without that column has None
    if ok:
        L += [_("All sites, 7 days: {spend} spent · {purchases:.0f} purchases · cost per purchase "
                "{cost_per_purchase} · ROAS {roas}.", spend=m(tot_spend), purchases=tot_p,
                cost_per_purchase=m(util.div(tot_spend, tot_p)), roas=ratio(util.div(tot_v, tot_spend))), ""]

    # ---- owner decisions ----
    owner = [(a, r) for a in ok for r in a["recs"] if r["action"] == "owner"]
    L += [_("## Needs the owner's decision"), ""]
    if owner:
        for a, r in owner:
            L += [_("- **{buyer}** · {title} (`{rule}`)", buyer=a["buyer"]["name"], title=r["title"], rule=r["rule"]),
                  f"  - {r['why']}", f"  - {r['how']}"]
    else:
        L.append(_("Nothing today."))
    L.append("")

    # ---- stage tracker ----
    L += [_("## Pixel stage tracker"), ""]
    rows = []
    for a in ok:
        st = a["stage"]
        f = st["facts"]
        rows.append([a["buyer"]["name"], _("{stage} · {name}", stage=st["stage"], name=st["name"]),
                     st.get("since", "")[5:] if st.get("since") else "",
                     f"{f.get('p7', 0):.0f}", f"{f.get('sale_days7', 0)}/7", f"{f.get('sale_days14', 0)}/14",
                     f"{f['volatility']:.1f}×" if f.get("volatility") is not None else "–",
                     st["blockers"][0] if st["blockers"] else _("none")])
    L += _table([_("Buyer"), _("Stage"), _("Since"), _("Purch. 7d"), _("Sale days"), _("Sale days 14"), _("Swing vs luck"),
                 _("Main blocker")], rows) + [""]
    L += [_("Stages: 0 Setup → 1 Seeding → 2 Learning → 3 Stabilising → 4 Consistent sales → 5 Scaling "
            "(definitions in `{guide}`).", guide="docs/04-pixel-stabilisation.md"), ""]

    # ---- priority 1 per buyer ----
    L += [_("## Priority-1 actions by buyer"), ""]
    any_p1 = False
    for a in ok:
        p1 = [r for r in a["recs"] if r["priority"] == 1]
        if p1:
            any_p1 = True
            L.append(f"**{a['buyer']['name']}**")
            L += [_("- {title} (`{rule}`)", title=r["title"], rule=r["rule"]) for r in p1]
            L.append("")
    if not any_p1:
        L += [_("None."), ""]

    # ---- cross-site learning ----
    L += [_("## What the sites can learn from each other"), ""]
    if len(ok) >= 2:
        rows = []
        for a in ok:
            t = {x["key"]: x["now"] for x in a["funnel"]["table"]}
            rows.append([a["buyer"]["name"], m(a["funnel"]["cpm_now"]), pct(t.get("ctr"), 2), pct(t.get("lpv_rate"), 0),
                         pct(t.get("atc_rate"), 1), pct(t.get("ic_rate"), 0), pct(t.get("pur_rate"), 0),
                         m(a["windows"]["d7"]["cpa"])])
        L += [_("**Funnel side by side (last 7 days)** — the lowest figure in a column is that site's cheapest improvement."), ""]
        L += _table([_("Buyer"), _("CPM"), _("Click rate"), _("Landing rate"), _("Add to cart"), _("To checkout"), _("To purchase"),
                     _("Cost/purch.")], rows) + [""]
    if result["tags"]:
        rows = [[_label(TAG_WORD, t["type"], t["type"]), t["value"], _(", ").join(t["buyers"]), str(t["ads"]), m(t["spend"]),
                 pct(t["ctr"], 2), pct(t["cvr"], 2), m(t["cpa"]), ratio(t["roas"])] for t in result["tags"]]
        L += [_("**Creative patterns across sites (last 14 days, from ad names)**"), ""]
        L += _table([_("Tag"), _("Value"), _("Run by"), _("Ads"), _("Spend"), _("Click rate"), _("Buy/click"), _("Cost/purch."),
                     _("ROAS")], rows) + [""]
    else:
        L += [_("No creative patterns yet: they appear once ads are named by the convention (`{guide}`).",
                guide="docs/03-naming-and-utm.md"), ""]

    # ---- trainee ----
    L += [_("## Trainee corner · case of the day"), ""]
    c = result.get("case")
    if c:
        L += [_("**Topic:** {topic} · **Account:** {account} · **Subject:** {subject}",
                topic=c["topic"], account=c["buyer"], subject=c["entity"]), "",
              _("**Situation.** {situation}", situation=c["situation"]), "",
              _("**Your call.** {question}", question=c["question"]), "",
              "<details><summary>" + _("What the system recommends, and why") + "</summary>", "",
              _("**Recommendation.** {answer}", answer=c["answer"]), "",
              _("**Principle.** {principle}", principle=c["principle"]), "", "</details>", "",
              _("Write your answer down before opening the fold. Then log one forecast: `{command}`.",
                command="python -m adlab trainee predict --who <you> --buyer " + c["buyer_id"]
                        + " --metric cpa --below <number> --days 7 --confidence 70"), ""]
    else:
        L += [_("No case today."), ""]

    # ---- uploads ----
    L += [_("## Upload status"), ""]
    rows = []
    for a in result["analyses"]:
        if a.get("status") != "ok":
            rows.append([a["buyer"]["name"], _("nothing uploaded"), ""])
        else:
            gaps = _("; ").join(_("{what}: {detail}", what=g["what"], detail=g["detail"]) for g in a["gaps"]) or _("complete")
            rows.append([a["buyer"]["name"], a["as_of"], gaps])
    L += _table([_("Buyer"), _("Ad data to"), _("Gaps")], rows) + [""]
    return "\n".join(L)


def _jsonable(o):
    if isinstance(o, set):
        return sorted(o)
    if isinstance(o, Path):
        return str(o)
    if hasattr(o, "as_dict"):
        return o.as_dict()
    return str(o)


def _write(folder: Path, result: dict, cfg) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for a in result["analyses"]:
        p = folder / f"{a['buyer']['id']}.md"
        p.write_text(buyer_brief(a), encoding="utf-8")
        (folder / f"{a['buyer']['id']}.facts.json").write_text(
            json.dumps(a, indent=1, default=_jsonable, ensure_ascii=False), encoding="utf-8")
        written.append(p)
    team = folder / "team.md"
    team.write_text(team_summary(result, cfg), encoding="utf-8")
    written.append(team)
    return written


def write_all(cfg, result: dict, translations: dict | None = None) -> list[Path]:
    """Write reports/<date>/ in English, and reports/<date>/<code>/ for each further language
    (``translations`` comes from ``analyze.translations``). Returns the English files."""
    folder = cfg.reports / result["date"]
    written = _write(folder, result, cfg)
    for code, translated in (translations or {}).items():
        with i18n.use(code):
            _write(folder / code, translated, cfg)
    return written
