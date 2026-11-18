"""Where is each site on the road from "new pixel" to "consistent sales"?

Stages (one per site, because each site has its own pixel):

  0 Setup        tracking is not trustworthy yet, or there is not enough data / no purchase at all
  1 Seeding      first purchases are arriving, too few and too irregular to learn from
  2 Learning     regular purchases, but not yet nearly every day
  3 Stabilising  sales nearly every day; cost per purchase still swings or is not yet profitable
  4 Consistent   sales every day, swings no bigger than luck, at or above breakeven
  5 Scaling      consistent AND above target with full signal (about 50 purchases a week)

The stage decides what the buyer should be doing, which is why every brief opens with it.
"""
from __future__ import annotations

from . import metrics, stats, util
from .i18n import N_, _
from .util import div

# Both tables hold the English text; the language changes per request, so translate where they are read: _(NAMES[i]).
NAMES = [N_("Setup"), N_("Seeding"), N_("Learning"), N_("Stabilising"), N_("Consistent sales"), N_("Scaling")]
FOCUS = [
    N_("Make the numbers trustworthy. Do not judge ads or change budgets until tracking checks pass."),
    N_("Get the first purchases flowing into ONE ad set. Few ads, one audience, no edits. Fix the page before the ads."),
    N_("Concentrate signal: fewer ad sets, steady budget, hands off. Add creatives in batches, not daily."),
    N_("Remove what causes the swings: fatigue, fragmented budget, weak funnel steps. Change one thing at a time."),
    N_("Protect what works. Raise budget in small steps and keep a pipeline of fresh creatives ready."),
    N_("Find the budget where the next dollar still pays for itself. Scale in steps, watch marginal results."),
]


def evaluate(cfg, con, buyer, as_of: str, econ: dict, tracking: dict) -> dict:
    s = cfg.settings["stage"]
    first, _last = metrics.data_span(con, buyer.id)
    if not first or first > as_of:
        return {"stage": 0, "name": _(NAMES[0]), "focus": _(FOCUS[0]), "reported_stage": 0, "facts": {},
                "blockers": [_("No ad data yet: upload the first Meta export.")], "signal": "none"}

    if not metrics.account(con, buyer.id, first, as_of).has("purchases"):
        return {"stage": 0, "name": _(NAMES[0]), "focus": _(FOCUS[0]), "reported_stage": 0, "facts": {}, "signal": "none",
                "blockers": [_("The Meta export has no Purchases column, so the site's progress cannot be measured. "
                               "Add it to the saved export.")]}
    series = metrics.daily(con, buyer.id, util.shift(as_of, -13), as_of)
    last7 = series[-7:]
    p7 = sum(d["purchases"] for d in last7)
    p14 = sum(d["purchases"] for d in series)
    sale_days7 = sum(1 for d in last7 if d["purchases"] >= 1)
    sale_days14 = sum(1 for d in series if d["purchases"] >= 1)
    spend7 = sum(d["spend"] for d in last7)
    spend14 = sum(d["spend"] for d in series)
    value7 = sum(d["purchase_value"] for d in last7)
    value14 = sum(d["purchase_value"] for d in series)
    roas7, roas14 = div(value7, spend7), div(value14, spend14)
    vol = stats.volatility([d["spend"] for d in series], [d["purchases"] for d in series])
    days_of_data = util.days_between(first, as_of) + 1
    lifetime = con.execute(
        "SELECT SUM(purchases) p FROM ad_daily WHERE buyer_id=? AND date<=?", (buyer.id, as_of)).fetchone()["p"] or 0

    be, target = econ["be_roas"], econ["target_roas"]
    blockers: list[str] = []
    if days_of_data < 3 or lifetime == 0:
        reported = 0
        if lifetime == 0:
            blockers.append(_("No purchase recorded yet."))
        if days_of_data < 3:
            blockers.append(_("Only {days} day(s) of data; need at least 3.", days=days_of_data))
    elif p14 < s["seeding_max_p14"] or sale_days7 < 3:
        reported = 1
        if p14 < s["seeding_max_p14"]:
            blockers.append(_("{purchases:.0f} purchases in the last 14 days; need {needed} to count as learning.",
                              purchases=p14, needed=s["seeding_max_p14"]))
        if sale_days7 < 3:
            blockers.append(_("Sales on {days} of the last 7 days; need at least 3.", days=sale_days7))
    elif sale_days7 < s["stabilizing_sale_days_7"] or days_of_data < 14:
        reported = 2
        if sale_days7 < s["stabilizing_sale_days_7"]:
            blockers.append(_("Sales on {days} of the last 7 days; need {needed}.",
                              days=sale_days7, needed=s["stabilizing_sale_days_7"]))
        if days_of_data < 14:
            blockers.append(_("{days} days of history; need 14 to judge stability.", days=days_of_data))
    else:
        steady_days = sale_days14 >= s["consistent_sale_days_14"]
        steady_cost = vol is not None and vol <= s["volatility_max"]
        profitable = roas7 is not None and roas7 >= be
        if not (steady_days and steady_cost and profitable):
            reported = 3
            if not steady_days:
                blockers.append(_("Sales on {days} of the last 14 days; need {needed}.",
                                  days=sale_days14, needed=s["consistent_sale_days_14"]))
            if not steady_cost:
                if vol is not None:
                    blockers.append(_("Daily results swing {swing:.1f}× what luck alone would produce; need "
                                      "{limit:.1f}× or less.", swing=vol, limit=s["volatility_max"]))
                else:
                    blockers.append(_("Daily results swing too much to measure what luck alone would produce; need "
                                      "{limit:.1f}× or less.", limit=s["volatility_max"]))
            if not profitable:
                blockers.append(_("7-day ROAS {roas:.2f} is below breakeven {breakeven:.2f}.", roas=roas7, breakeven=be)
                                if roas7 is not None else _("No ROAS yet."))
        elif roas14 is not None and roas14 >= target and p7 >= s["full_signal_p7"]:
            reported = 5
        else:
            reported = 4
            if roas14 is None or roas14 < target:
                blockers.append(_("14-day ROAS {roas:.2f} is below target {target:.2f}.", roas=roas14, target=target)
                                if roas14 is not None else _("No ROAS yet."))
            if p7 < s["full_signal_p7"]:
                blockers.append(_("{purchases:.0f} purchases in 7 days; full signal is {needed} a week.",
                                  purchases=p7, needed=s["full_signal_p7"]))

    stage = reported
    if tracking["health"] == "fail" and reported > 0:
        stage = 0
        blockers.insert(0, _("Tracking check failed, so reported numbers are not trusted "
                             "(on reported numbers the site would be at stage {stage} · {name}).",
                             stage=reported, name=_(NAMES[reported])))

    signal = "none" if p7 == 0 else "thin" if p7 < 10 else "building" if p7 < s["full_signal_p7"] else "full"
    cpa_ref = div(spend14, p14) if p14 >= 5 else econ.get("target_cpa")
    exit_events = cfg.s("learning", "exit_events")
    need_per_adset = exit_events * cpa_ref / 7 if cpa_ref else None

    return {
        "stage": stage, "name": _(NAMES[stage]), "focus": _(FOCUS[stage]), "reported_stage": reported,
        "blockers": blockers, "signal": signal,
        "facts": {
            "p7": p7, "p14": p14, "sale_days7": sale_days7, "sale_days14": sale_days14,
            "roas7": roas7, "roas14": roas14, "volatility": vol, "days_of_data": days_of_data,
            "lifetime_purchases": lifetime, "cpa_ref": cpa_ref, "cpa_ref_source": "actual" if p14 >= 5 else "target", "daily_budget_to_exit_learning": need_per_adset,
            "purchases_per_day": p7 / 7.0,
        },
    }
