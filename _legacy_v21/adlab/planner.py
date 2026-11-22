"""Budget planner: ABO/CBO solver with Bayesian evidence, checkout circuit-breaker protection,
single-step <= +20% scaling lock, and hard site_cap / campaign_cap assertions.
"""
from __future__ import annotations

import math
from datetime import date

from . import metrics, stats, util
from .i18n import N_, _
from .util import div, money, pct, prob

LIVE = {"active", "learning", "learning_limited", None}

LEARNING_TEXT = {
    "learning": N_("learning"),
    "learning_limited": N_("learning_limited"),
    "active": N_("out of learning"),
}


def _sentences(*parts: str) -> str:
    return _(" ").join(p for p in parts if p)


def _sentence(clause: str) -> str:
    return clause[:1].upper() + clause[1:] + _(".")


def _quoted(names) -> str:
    return _(", ").join(_("'{name}'", name=n) for n in names)


def make_rec(rule, priority, level, entity_id, entity_name, action, title, why, how,
             confidence="medium", current=None, proposed=None, evidence=None) -> dict:
    return {
        "rule": rule, "priority": priority, "level": level, "entity_id": str(entity_id), "entity_name": entity_name,
        "action": action, "title": title, "why": why, "how": how, "confidence": confidence,
        "current_budget": current, "proposed_budget": proposed, "evidence": evidence or {},
    }


def _floor_money(x: float) -> float:
    """Round a budget DOWN (never up: rounding must not push a plan over its cap)."""
    step = 1.0 if x >= 20 else 0.5
    return float(math.floor(x / step + 1e-9) * step)


def judge(cfg, a7, a3, econ, prior_cpa, days_since_edit, prev7=None) -> dict:
    """Verdict for one ad set (or a group) from its last 7 days."""
    ev, ln = cfg.settings["evidence"], cfg.settings["learning"]
    be_cpa, target_cpa = econ.get("be_cpa"), econ.get("target_cpa")
    out = {"action": "hold", "reason": "", "p_target": None, "p_be": None, "would": None}
    if not a7.has("purchases"):
        out["reason"] = _("the export has no Purchases column, so results cannot be judged: add it to the saved export")
        return out
    if not be_cpa or not target_cpa:
        out["reason"] = _("no order value yet, so there is no breakeven to judge against")
        return out
    p_t = stats.prob_cpa_at_most(a7.purchases, a7.spend, target_cpa, prior_cpa)
    p_b = stats.prob_cpa_at_most(a7.purchases, a7.spend, be_cpa, prior_cpa)
    out["p_target"], out["p_be"] = p_t, p_b
    burner = a7.spend >= ev["spend_multiple_pause"] * be_cpa and p_b <= ev["p_pause"]
    loser = (
        a7.spend >= ev["spend_multiple_cut"] * be_cpa
        and p_b <= ev["p_cut"]
        and a7.active_days >= ev["min_days_before_cut"]
    )
    winner = a7.purchases >= ev["min_purchases_to_scale"] and p_t >= ev["p_scale"]
    fading = winner and a3.spend > 0 and a3.has("purchase_value") and (a3.roas or 0) < econ["be_roas"]
    recent = days_since_edit is not None and 0 <= days_since_edit < ln["hands_off_days"]

    was_good = (
        prev7 is not None
        and prev7.has("purchases", "purchase_value")
        and prev7.purchases >= ev["min_purchases_to_scale"]
        and (prev7.roas or 0) >= econ["be_roas"]
    )
    if burner and was_good:
        out["action"] = "cut"
        out["reason"] = _(
            "spent {multiple:.1f}× the breakeven cost per purchase for {purchases} this week, but it was profitable "
            "the week before (ROAS {roas:.2f}): something changed. Lower it now and find the cause (a worn-out ad, "
            "a page change) before stopping it",
            multiple=a7.spend / be_cpa,
            purchases=util.plural(a7.purchases, "{n} purchase", "{n} purchases"),
            roas=prev7.roas,
        )
    elif burner:
        out["action"] = "pause"
        out["reason"] = _(
            "spent {multiple:.1f}× the breakeven cost per purchase for {purchases}; {chance} chance it is profitable",
            multiple=a7.spend / be_cpa,
            purchases=util.plural(a7.purchases, "{n} purchase", "{n} purchases"),
            chance=prob(p_b),
        )
    elif recent and loser:
        out["would"] = "cut"
        out["reason"] = _(
            "edited {days} day(s) ago: wait {wait} days before the next change (it currently looks like a loser)",
            days=days_since_edit,
            wait=ln["hands_off_days"],
        )
    elif recent and winner:
        out["would"] = "scale"
        out["reason"] = _(
            "edited {days} day(s) ago: wait {wait} days before the next change (it currently looks like a winner)",
            days=days_since_edit,
            wait=ln["hands_off_days"],
        )
    elif loser:
        out["action"] = "cut"
        out["reason"] = _("{chance} chance the true cost per purchase is at or below breakeven", chance=prob(p_b))
    elif winner and fading:
        out["would"] = "scale"
        out["reason"] = _(
            "strong week, but the last 3 days are below breakeven (ROAS {roas:.2f}): "
            "wait for it to recover before adding budget",
            roas=a3.roas or 0,
        )
    elif winner:
        out["action"] = "scale"
        out["reason"] = _(
            "{chance} chance the true cost per purchase beats target, on {purchases:.0f} purchases",
            chance=prob(p_t),
            purchases=a7.purchases,
        )
    elif a7.purchases < ev["min_purchases_to_scale"]:
        out["reason"] = _(
            "{purchases} in 7 days is too few to judge (chance of beating target {chance})",
            purchases=util.plural(a7.purchases, "{n} purchase", "{n} purchases"),
            chance=prob(p_t),
        )
    else:
        out["reason"] = _(
            "between breakeven and target: chance of beating target {chance_target}, "
            "of at least breaking even {chance_breakeven}",
            chance_target=prob(p_t),
            chance_breakeven=prob(p_b),
        )
    return out


def _enforce_cap(rows: list[dict], cap: float | None) -> bool:
    """Make the proposed budgets fit under the cap. Returns True if a raise had to be reduced."""
    limited = False
    if cap is None:
        return limited
    total = sum(r["proposed"] or 0.0 for r in rows)
    if total > cap + 1e-6:
        raises = [r for r in rows if r["action"] == "scale"]
        raise_sum = sum(r["proposed"] - r["current"] for r in raises)
        if raise_sum > 0:
            keep = max(0.0, 1 - (total - cap) / raise_sum)
            for r in raises:
                r["proposed"] = r["current"] + (r["proposed"] - r["current"]) * keep
            limited = True
        total = sum(r["proposed"] or 0.0 for r in rows)
    if total > cap + 1e-6:
        pool = [r for r in rows if (r["proposed"] or 0) > 0 and r["action"] != "scale"] or [
            r for r in rows if (r["proposed"] or 0) > 0
        ]
        pool_sum = sum(r["proposed"] for r in pool)
        factor = max(0.0, (cap - (total - pool_sum)) / pool_sum) if pool_sum > 0 else 0.0
        for r in pool:
            r["proposed"] = r["proposed"] * factor
            if r["action"] in ("hold", "scale", "keep"):
                r["action"] = "trim"
                r["reason"] = _("trimmed to bring the campaign under its cap; {reason}", reason=r["reason"])
        total = sum(r["proposed"] or 0.0 for r in rows)
        if total > cap + 1e-6:
            factor = cap / total
            for r in rows:
                if (r["proposed"] or 0) > 0:
                    r["proposed"] = r["proposed"] * factor
                    if r["action"] != "trim":
                        r["action"] = "trim"
                        r["reason"] = _("trimmed to bring the campaign under its cap; {reason}", reason=r["reason"])
    for r in rows:
        if r["proposed"] is not None and r["current"] is not None and abs(r["proposed"] - r["current"]) > 1e-9:
            r["proposed"] = _floor_money(r["proposed"])
        if r["action"] == "scale" and r["proposed"] <= r["current"]:
            r["action"], r["proposed"], r["would"] = "hold", r["current"], "scale"
            r["reason"] = (
                _("would raise, but the campaign is already at its cap")
                if limited
                else _("would raise, but the step is smaller than the smallest budget unit")
            )
    return limited


def _enforce_site_cap(campaigns: list[dict], recs: list[dict], site_cap: float | None, cur: str = "$") -> bool:
    """Enforce site-wide ceiling: sum(c['proposed_total'] for c in campaigns) <= site_cap."""
    if site_cap is None or not campaigns:
        return False
    total_prop = sum(c["proposed_total"] or 0.0 for c in campaigns)
    if total_prop <= site_cap + 1e-6:
        return False

    factor = site_cap / total_prop if total_prop > 0 else 0.0
    for c in campaigns:
        if c["type"] == "cbo" and c.get("campaign_row"):
            cr = c["campaign_row"]
            new_p = _floor_money((cr["proposed"] or 0.0) * factor)
            cr["proposed"] = new_p
            if cr["action"] in ("scale", "hold"):
                cr["action"] = "trim" if new_p < (cr["current"] or 0.0) else "hold"
                cr["reason"] = _("trimmed to bring the site under its total cap; {reason}", reason=cr["reason"])
            c["proposed_total"] = new_p
        else:
            for r in c["rows"]:
                if (r["proposed"] or 0.0) > 0:
                    r["proposed"] = _floor_money(r["proposed"] * factor)
                    if r["action"] in ("scale", "hold", "keep"):
                        r["action"] = "trim" if r["proposed"] < (r["current"] or 0.0) else "hold"
                        r["reason"] = _("trimmed to bring the site under its total cap; {reason}", reason=r["reason"])
            c["proposed_total"] = sum(r["proposed"] or 0.0 for r in c["rows"])
        c["limited_by_cap"] = True

    # Sync recommendation proposed_budget values or drop invalidated B1 scale recs
    row_by_id = {r["id"]: r for c in campaigns for r in c["rows"]}
    camp_by_id = {c["campaign_id"]: c for c in campaigns}
    kept_recs: list[dict] = []
    for rec in recs:
        if rec["rule"] == "B1":
            target_obj = camp_by_id.get(rec["entity_id"], {}).get("campaign_row") if rec["level"] == "campaign" else row_by_id.get(rec["entity_id"])
            if target_obj and (target_obj["proposed"] or 0.0) <= (target_obj["current"] or 0.0):
                continue
            if target_obj:
                rec["proposed_budget"] = target_obj["proposed"]
                rec["title"] = _(
                    "Raise '{name}' from {old} to {new}/day",
                    name=rec["entity_name"],
                    old=money(target_obj["current"], cur),
                    new=money(target_obj["proposed"], cur),
                )
        kept_recs.append(rec)
    recs[:] = kept_recs
    return True


def plan(cfg, con, buyer, as_of: str, econ: dict, tracking: dict, stage: dict, cur: str = "$") -> dict:
    bd, ln, ev = cfg.settings["budget"], cfg.settings["learning"], cfg.settings["evidence"]
    w7, w3, w14 = util.shift(as_of, -6), util.shift(as_of, -2), util.shift(as_of, -13)
    acc14 = metrics.account(con, buyer.id, w14, as_of)
    be_cpa, target_cpa = econ.get("be_cpa"), econ.get("target_cpa")
    prior_cpa = acc14.cpa if acc14.purchases >= 5 and acc14.cpa else be_cpa

    adset7 = metrics.agg(con, buyer.id, w7, as_of, "adset")
    adset3 = metrics.agg(con, buyer.id, w3, as_of, "adset")
    adset2 = metrics.agg(con, buyer.id, util.shift(as_of, -1), as_of, "adset")
    adset_prev = metrics.agg(con, buyer.id, w14, util.shift(as_of, -7), "adset")
    camp_prev = metrics.agg(con, buyer.id, w14, util.shift(as_of, -7), "campaign")
    camp7 = metrics.agg(con, buyer.id, w7, as_of, "campaign")
    camp3 = metrics.agg(con, buyer.id, w3, as_of, "campaign")
    camp14 = metrics.agg(con, buyer.id, w14, as_of, "campaign")
    camp1 = metrics.agg(con, buyer.id, as_of, as_of, "campaign")
    attrs_day = util.shift(as_of, 1)
    cap_day = max(as_of, date.today().isoformat())
    at_adset = metrics.latest_attrs(con, buyer.id, "adset", attrs_day)
    at_camp = metrics.latest_attrs(con, buyer.id, "campaign", attrs_day)
    first_adset = metrics.first_seen(con, buyer.id, "adset")
    edits = metrics.last_significant_edit(con, buyer.id, attrs_day)
    camp_edits = {
        r["entity_id"]: r["d"]
        for r in con.execute(
            "SELECT entity_id, MAX(date) d FROM changes WHERE buyer_id=? AND level='campaign' AND date<=? "
            "AND change_type IN ('budget_big','budget_small') GROUP BY entity_id",
            (buyer.id, attrs_day),
        )
    }

    def since(day):
        return max(0, util.days_between(day, as_of))

    tracking_fail = tracking["health"] == "fail"
    unverified = any(c["rule"] == "T0" and c["level"] != "ok" for c in tracking["checks"])
    undercount = any(c["rule"] == "T2" and c["level"] == "fail" for c in tracking["checks"])
    breaker = metrics.checkout_breaker(cfg, con, buyer.id, as_of)
    no_raise = tracking_fail or unverified or breaker["active"]

    def no_raise_reason():
        if breaker["active"]:
            return _(
                "would raise, but checkout circuit breaker is active: fix the payment gateway and clear pending orders first"
            )
        if tracking_fail:
            return _("would raise, but tracking checks are failing: fix tracking first")
        return _(
            "would raise, but Meta's purchase count cannot be checked against store orders yet: "
            "upload the orders export first"
        )

    conf_cap = "medium" if unverified else "high"

    def soften(v, ent_agg=None):
        """Protect ad sets from false-kill when pixel misses purchases OR 3rd/4th-party checkout gateway melts down."""
        if undercount and v["action"] in ("pause", "cut"):
            return {
                **v,
                "would": v["action"],
                "action": "hold",
                "reason": _(
                    "looks like a loser, but the pixel is missing purchases, so the true result is better "
                    "than shown: fix tracking before judging"
                ),
            }
        if breaker["active"] and v["action"] in ("pause", "cut"):
            has_checkout_intent = ent_agg is not None and ent_agg.ic >= 6
            if has_checkout_intent:
                return {
                    **v,
                    "would": v["action"],
                    "action": "hold",
                    "breaker_protected": True,
                    "reason": _(
                        "checkout circuit breaker active ({pending} pending / {failed} failed store orders): "
                        "frozen at current budget to avoid killing a good ad set while the payment gateway is down",
                        pending=breaker["pending"],
                        failed=breaker["failed"],
                    ),
                }
        return v

    def conf(level):
        return level if level != "high" else conf_cap

    recs: list[dict] = []
    campaigns: list[dict] = []
    empty = metrics.Agg()

    by_campaign: dict[str, list[str]] = {}
    idle: set[str] = set()
    for sid, a in adset2.items():
        if a.spend > 0 and at_adset.get(sid, {}).get("delivery") in LIVE:
            by_campaign.setdefault(a.campaign_id, []).append(sid)
    newest_snapshot = max((a["date"] for a in at_adset.values()), default=None)
    home = {
        r["k"]: r["c"]
        for r in con.execute(
            "SELECT adset_id k, MAX(campaign_id) c FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ? GROUP BY adset_id",
            (buyer.id, w14, as_of),
        )
    }
    for sid, at in at_adset.items():
        cid_ = home.get(sid)
        if (
            cid_
            and at["date"] == newest_snapshot
            and at.get("delivery") in ("active", "learning", "learning_limited")
            and at.get("budget_type") == "daily"
            and (at.get("budget") or 0) > 0
            and at_camp.get(cid_, {}).get("delivery") != "paused"
            and sid not in by_campaign.get(cid_, [])
        ):
            by_campaign.setdefault(cid_, []).append(sid)
            idle.add(sid)

    site_cap = cfg.site_cap_for(buyer.id, cap_day)

    for cid, sids in sorted(by_campaign.items(), key=lambda kv: -(camp7.get(kv[0], empty).spend)):
        c7, c3, c14 = camp7.get(cid, empty), camp3.get(cid, empty), camp14.get(cid, empty)
        cname = c7.campaign_name or cid
        cap, cap_src = cfg.cap_for(buyer.id, cid, cname, cap_day)
        if cap is None and site_cap is not None and len(by_campaign) == 1:
            cap, cap_src = site_cap, "site cap"
        ca = at_camp.get(cid, {})
        types = {at_adset.get(s, {}).get("budget_type") for s in sids}
        lifetime = ca.get("budget_type") == "lifetime" or "lifetime" in types
        if (ca.get("budget_type") in ("daily", "lifetime") and ca.get("budget")) or "campaign" in types:
            ctype = "cbo"
        elif any(at_adset.get(s, {}).get("budget") for s in sids):
            ctype = "abo"
        else:
            ctype = "unknown"

        def est_daily(agg3):
            return div(agg3.spend, max(1, agg3.active_days)) or 0.0

        rows: list[dict] = []
        estimated = False
        for sid in sids:
            a7, a3 = adset7.get(sid, empty), adset3.get(sid, empty)
            at = at_adset.get(sid, {})
            dse = since(edits[sid]) if sid in edits else None
            age = util.days_between(first_adset[sid], as_of) + 1 if sid in first_adset else None
            v = soften(judge(cfg, a7, a3, econ, prior_cpa, dse, adset_prev.get(sid)), a7)
            if sid in idle:
                v = {**v, "reason": _("{reason}; switched on but did not spend in the last 2 days", reason=v["reason"])}
            if lifetime and v["action"] == "scale":
                v = {
                    **v,
                    "action": "hold",
                    "would": "scale",
                    "reason": _("would raise, but this campaign runs on a lifetime budget, which cannot be planned per day"),
                }
            delivery = at.get("delivery")
            if delivery in LEARNING_TEXT:
                learning = _(LEARNING_TEXT[delivery])
            elif a7.purchases < ln["exit_events"]:
                learning = _("learning (inferred)")
            else:
                learning = _("out of learning (inferred)")
            if ctype == "cbo":
                current = None
            elif at.get("budget") and at.get("budget_type") == "daily":
                current = float(at["budget"])
            else:
                current, estimated = est_daily(a3), True
            rows.append(
                {
                    "level": "adset",
                    "id": sid,
                    "name": a7.adset_name or at.get("name") or sid,
                    "current": current,
                    "proposed": current,
                    "action": v["action"],
                    "reason": v["reason"],
                    "would": v["would"],
                    "breaker_protected": bool(v.get("breaker_protected")),
                    "p_target": v["p_target"],
                    "p_be": v["p_be"],
                    "spend7": a7.spend,
                    "purchases7": a7.purchases,
                    "cpa7": a7.cpa,
                    "roas7": a7.roas,
                    "roas3": a3.roas,
                    "learning": learning,
                    "age_days": age,
                    "days_since_edit": dse,
                }
            )

        entry = {
            "campaign_id": cid,
            "name": cname,
            "type": ctype,
            "cap": cap,
            "cap_source": cap_src,
            "mode": "normal",
            "estimated": estimated,
            "lifetime": lifetime,
            "spend_yesterday": camp1.get(cid, empty).spend,
            "spend7": c7.spend,
            "purchases7": c7.purchases,
            "cpa7": c7.cpa,
            "roas7": c7.roas,
            "rows": rows,
        }
        cpa_est = (
            c14.cpa
            if c14.purchases >= 5 and c14.cpa
            else acc14.cpa
            if acc14.purchases >= 5 and acc14.cpa
            else target_cpa
        )
        limited_by_cap = False

        def base_text(r):
            spend = money(r["spend7"], cur)
            bought = util.plural(r["purchases7"], "{n} purchase", "{n} purchases")
            if r["cpa7"] and r["roas7"] is not None:
                week = _("7 days: {spend} spent, {purchases} at {cpa}, ROAS {roas:.2f}.", spend=spend, purchases=bought, cpa=money(r["cpa7"], cur), roas=r["roas7"])
            elif r["cpa7"]:
                week = _("7 days: {spend} spent, {purchases} at {cpa}.", spend=spend, purchases=bought, cpa=money(r["cpa7"], cur))
            elif r["roas7"] is not None:
                week = _("7 days: {spend} spent, {purchases}, ROAS {roas:.2f}.", spend=spend, purchases=bought, roas=r["roas7"])
            else:
                week = _("7 days: {spend} spent, {purchases}.", spend=spend, purchases=bought)
            return _sentences(week, _("Breakeven cost per purchase is {breakeven}, target {target}.", breakeven=money(be_cpa, cur), target=money(target_cpa, cur)))

        def evidence(r):
            return {"p_target": r["p_target"], "p_be": r["p_be"], "spend7": r["spend7"], "purchases7": r["purchases7"]}

        def pause_rec(r):
            return make_rec(
                "B3", 1, "adset", r["id"], r["name"], "pause", _("Pause ad set '{name}'", name=r["name"]),
                _sentences(base_text(r), _sentence(r["reason"])),
                _("Ads Manager → switch the ad set off. Do not delete it: its history stays useful."),
                conf("high" if (r["p_be"] or 1) <= 0.02 else "medium"), r["current"], 0.0, evidence(r),
            )

        if ctype == "cbo":
            current_total = float(ca["budget"]) if ca.get("budget") and ca.get("budget_type") == "daily" else None
            if current_total is None:
                current_total, entry["estimated"] = est_daily(c3), True
            dse_c = since(camp_edits[cid]) if cid in camp_edits else None
            cv = soften(judge(cfg, c7, c3, econ, prior_cpa, dse_c, camp_prev.get(cid)), c7)
            proposed_total, c_action, c_reason = current_total, cv["action"], cv["reason"]
            if c_action == "scale":
                if cap is None:
                    c_action, c_reason = "hold", _("would raise, but no daily cap is set")
                elif no_raise:
                    c_action, c_reason = "hold", no_raise_reason()
                elif lifetime:
                    c_action, c_reason = "hold", _("would raise, but a lifetime budget cannot be planned per day")
                else:
                    proposed_total = current_total * (1 + bd["scale_step"])
                    if proposed_total > cap:
                        proposed_total, limited_by_cap = cap, True
                    if _floor_money(proposed_total) <= current_total:
                        c_action, c_reason, proposed_total = "hold", _("would raise, but the campaign is already at its cap"), current_total
            elif c_action in ("cut", "pause"):
                proposed_total = current_total * (0.5 if c_action == "pause" else 1 - bd["cut_step"])
                if c_action == "pause":
                    c_reason = _("{reason}; halve it now and review whether to stop the campaign", reason=c_reason)
                c_action = "cut"
            if cap is not None and proposed_total > cap + 1e-6:
                proposed_total = cap
                if c_action == "hold":
                    c_action, c_reason = "trim", _("trimmed to the cap; {reason}", reason=c_reason)
            if abs(proposed_total - current_total) > 1e-9:
                proposed_total = _floor_money(proposed_total)
            entry["campaign_row"] = {
                "level": "campaign", "id": cid, "name": cname, "current": current_total, "proposed": proposed_total,
                "action": c_action, "reason": c_reason, "p_target": cv["p_target"], "p_be": cv["p_be"],
                "breaker_protected": bool(cv.get("breaker_protected")),
            }
            live_after = [r for r in rows if r["action"] != "pause"]
            for r in rows:
                if r["action"] == "pause" and not live_after:
                    r["action"] = "hold"
                    r["reason"] = _("{reason} (every ad set is losing: see the campaign row)", reason=r["reason"])
                elif r["action"] == "pause":
                    recs.append(pause_rec(r))
                elif r["action"] in ("scale", "cut"):
                    r["reason"] = _("{reason} (budget is set at campaign level)", reason=r["reason"])
                    r["action"] = "hold"
            cr = entry["campaign_row"]
            if cr["action"] == "scale":
                recs.append(
                    make_rec(
                        "B1", 2, "campaign", cid, cname, "scale",
                        _("Raise '{name}' from {old} to {new}/day", name=cname, old=money(cr["current"], cur), new=money(cr["proposed"], cur)),
                        _sentences(
                            _(
                                "7 days: {spend} spent, {purchases:.0f} purchases at {cpa} (target {target_cpa}), "
                                "ROAS {roas:.2f} (target {target_roas:.2f}).",
                                spend=money(c7.spend, cur), purchases=c7.purchases, cpa=money(c7.cpa, cur),
                                target_cpa=money(target_cpa, cur), roas=c7.roas or 0, target_roas=econ["target_roas"],
                            ),
                            _sentence(cr["reason"]),
                            _("The step is limited by the cap.") if limited_by_cap else "",
                        ),
                        _("Ads Manager → campaign → Budget. Change only the budget, nothing else, and leave it for 3 days."),
                        conf("high" if (cr["p_target"] or 0) >= 0.9 and c7.purchases >= 10 else "medium"),
                        cr["current"], cr["proposed"], {"p_target": cr["p_target"]},
                    )
                )
            elif cr["action"] == "cut":
                recs.append(
                    make_rec(
                        "B2", 1, "campaign", cid, cname, "cut",
                        _("Lower '{name}' from {old} to {new}/day", name=cname, old=money(cr["current"], cur), new=money(cr["proposed"], cur)),
                        _sentences(
                            _(
                                "7 days: {spend} spent, {purchases:.0f} purchases, ROAS {roas:.2f} (breakeven {breakeven_roas:.2f}).",
                                spend=money(c7.spend, cur), purchases=c7.purchases, roas=c7.roas or 0, breakeven_roas=econ["be_roas"],
                            ),
                            _sentence(cr["reason"]),
                        ),
                        _(
                            "Ads Manager → campaign → Budget. Then read the funnel and creative sections: the budget is "
                            "not the cause, lowering it only limits the loss."
                        ),
                        conf("medium"), cr["current"], cr["proposed"], {"p_be": cr["p_be"]},
                    )
                )
            if cpa_est and len(rows) >= 2 and current_total > 0 and stage["stage"] <= 3:
                allowed = max(1, math.ceil(current_total * 7 / (ln["exit_events"] * cpa_est) - 1e-9))
                if len(rows) > allowed:
                    per = current_total * 7 / cpa_est
                    recs.append(
                        make_rec(
                            "L1", 2, "campaign", cid, cname, "consolidate",
                            _("'{campaign}' feeds {adsets} ad sets on a budget that supports {allowed}", campaign=cname, adsets=len(rows), allowed=allowed),
                            _(
                                "{budget}/day buys about {purchases:.0f} purchases a week at {cpa} each; "
                                "an ad set needs about {needed} a week to finish learning.",
                                budget=money(current_total, cur), purchases=per, cpa=money(cpa_est, cur), needed=ln["exit_events"],
                            ),
                            _("Move the best ads into the strongest ad set and switch the others off, in one go."),
                            "medium", current_total, None,
                        )
                    )
        else:
            floor_budget = bd["min_budget_cpa_multiple"] * target_cpa if target_cpa else 0.0
            rest = [r for r in rows if r["action"] != "pause"]
            current_total = sum(r["current"] or 0.0 for r in rows)
            for r in rows:
                if r["action"] == "pause":
                    r["proposed"] = 0.0

            if not rest:
                entry["mode"] = "upstream"
                best = max(rows, key=lambda r: ((r["p_be"] or 0), r["purchases7"]))
                best["action"], best["proposed"] = "keep", best["current"]
                best["reason"] = _(
                    "the least bad of the set: keep it running at the same budget so the pixel keeps "
                    "collecting data while the real cause is fixed"
                )
                for r in rows:
                    if r is not best:
                        r["proposed"] = 0.0
                _enforce_cap(rows, cap)
                acc7 = metrics.account(con, buyer.id, w7, as_of)
                acc_bought = util.plural(acc7.purchases, "{n} purchase", "{n} purchases")
                if acc7.cpa:
                    account_week = _(
                        "Account-wide, 7 days: {spend} for {purchases} = {cpa} each, against a breakeven of {breakeven}.",
                        spend=money(acc7.spend, cur), purchases=acc_bought, cpa=money(acc7.cpa, cur), breakeven=money(be_cpa, cur),
                    )
                else:
                    account_week = _(
                        "Account-wide, 7 days: {spend} for {purchases}, against a breakeven of {breakeven}.",
                        spend=money(acc7.spend, cur), purchases=acc_bought, breakeven=money(be_cpa, cur),
                    )
                recs.append(
                    make_rec(
                        "B4", 1, "campaign", cid, cname, "fix",
                        _("Every ad set in '{campaign}' is losing: the ads are not the cause", campaign=cname),
                        _sentences(
                            _("All {adsets} live ad sets are far above breakeven.", adsets=len(rows)),
                            account_week,
                            _("When everything loses at once, look before and after the ad: tracking, page speed, product page, checkout, price."),
                        ),
                        _(
                            "Keep only '{name}' running at {budget}/day and switch the other {others} off. Do not launch new "
                            "ads yet. Work through the tracking and funnel items in this brief first; the kept ad set is how "
                            "you will see whether the fix worked.",
                            name=best["name"], budget=money(best["proposed"], cur), others=len(rows) - 1,
                        ),
                        conf("high"), current_total, sum(r["proposed"] or 0 for r in rows),
                    )
                )
                for r in rows:
                    if r is not best:
                        recs.append(pause_rec(r))
            else:
                rest_total = sum(r["current"] or 0.0 for r in rest)
                allowed = max(1, math.ceil(rest_total * 7 / (ln["exit_events"] * cpa_est) - 1e-9)) if cpa_est and rest_total > 0 else len(rest)
                starving = any(at_adset.get(r["id"], {}).get("delivery") == "learning_limited" for r in rest)
                if len(rest) > allowed and (stage["stage"] <= 3 or starving):
                    entry["mode"] = "consolidate"
                    g7 = metrics.combine([adset7.get(r["id"], empty) for r in rest])
                    g3 = metrics.combine([adset3.get(r["id"], empty) for r in rest])
                    gv = soften(judge(cfg, g7, g3, econ, prior_cpa, None), g7)
                    factor = 0.5 if gv["action"] == "pause" else (1 - bd["cut_step"]) if gv["action"] == "cut" else 1.0
                    target_total = rest_total * factor
                    if cap is not None:
                        target_total = min(target_total, cap)
                    ranked = sorted(rest, key=lambda r: (-(r["p_target"] or 0), -r["purchases7"]))
                    keepers, merged = ranked[:allowed], ranked[allowed:]
                    each = _floor_money(target_total / len(keepers))
                    knames = _quoted(k["name"] for k in keepers)
                    for r in keepers:
                        r["action"], r["proposed"] = "keep", each
                        r["reason"] = _(
                            "strongest of the group ({chance} chance of beating target): "
                            "receives the consolidated budget and the best ads of the others",
                            chance=prob(r["p_target"]),
                        )
                    for r in merged:
                        r["action"], r["proposed"] = "merge", 0.0
                        r["reason"] = _("merged into {keepers}: on its own it gets too few purchases to learn", keepers=knames)
                    _enforce_cap(rows, cap)
                    per = rest_total * 7 / cpa_est
                    new_total = sum(r["proposed"] or 0 for r in rows)
                    why = _(
                        "{budget}/day buys about {purchases:.0f} purchases a week at {cpa} each. Spread over {adsets} "
                        "ad sets that is about {each:.0f} per ad set per week; an ad set needs about {needed} to "
                        "finish learning.",
                        budget=money(rest_total, cur), purchases=per, cpa=money(cpa_est, cur), adsets=len(rest),
                        each=per / len(rest), needed=ln["exit_events"],
                    )
                    if factor < 1:
                        why = _sentences(
                            why,
                            _(
                                "Together these ad sets are below breakeven (7 days: {spend} for {purchases:.0f} purchases, "
                                "ROAS {roas:.2f} against {breakeven_roas:.2f}), so the combined budget is also reduced by "
                                "{cut:.0%} until the cause is fixed.",
                                spend=money(g7.spend, cur), purchases=g7.purchases, roas=g7.roas or 0,
                                breakeven_roas=econ["be_roas"], cut=1 - factor,
                            ),
                        )
                    keeper_ids = {k["id"] for k in keepers}
                    in_keepers = {
                        r_["n"]
                        for r_ in con.execute(
                            "SELECT DISTINCT ad_name n FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ? AND adset_id IN (%s)"
                            % ",".join("?" * len(keeper_ids)),
                            (buyer.id, w14, as_of, *keeper_ids),
                        )
                    }
                    merged_ids = [m["id"] for m in merged]
                    carry = (
                        [
                            r_["n"]
                            for r_ in con.execute(
                                "SELECT ad_name n, SUM(purchases) p FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ? "
                                "AND adset_id IN (%s) GROUP BY ad_name HAVING p >= 2 ORDER BY p DESC"
                                % ",".join("?" * len(merged_ids)),
                                (buyer.id, w14, as_of, *merged_ids),
                            )
                            if r_["n"] not in in_keepers
                        ][:3]
                        if merged_ids
                        else []
                    )
                    carry_text = (
                        _("Ads worth carrying over: {ads}.", ads=_quoted(carry))
                        if carry
                        else _("The keeper already runs the ads that sold in the other ad sets.")
                    )
                    if abs(new_total - current_total) > 1:
                        title = _("Consolidate '{campaign}' from {adsets} ad sets into {allowed} at {budget}/day", campaign=cname, adsets=len(rest), allowed=allowed, budget=money(new_total, cur))
                    else:
                        title = _("Consolidate '{campaign}' from {adsets} ad sets into {allowed}", campaign=cname, adsets=len(rest), allowed=allowed)
                    recs.append(
                        make_rec(
                            "L1", 1, "campaign", cid, cname, "consolidate",
                            title, why,
                            _sentences(
                                _("Keep {keepers} at {budget}/day and switch the other {others} ad set(s) off.", keepers=knames, budget=money(each, cur), others=len(merged)),
                                carry_text,
                                _("Do it in one sitting, then make no change for 7 days: this restarts learning on purpose, with enough budget in one place to finish it."),
                            ),
                            "high" if len(rest) >= allowed * 2 else "medium", current_total, new_total,
                            {"allowed": allowed, "purchases_per_week": per, "group_factor": factor},
                        )
                    )
                    for r in rows:
                        if r["action"] == "pause":
                            recs.append(pause_rec(r))
                else:
                    for r in rest:
                        c = r["current"] or 0.0
                        if r["action"] == "cut":
                            if floor_budget and c <= floor_budget:
                                r["action"], r["proposed"] = "pause", 0.0
                                r["reason"] = _("{reason}; it is already at the smallest useful budget, so stop it rather than starve it", reason=r["reason"])
                            else:
                                r["proposed"] = max(floor_budget, c * (1 - bd["cut_step"]))
                        elif r["action"] == "scale":
                            if cap is None:
                                r["action"], r["would"] = "hold", "scale"
                                r["reason"] = _("would raise ({reason}), but no daily cap is set for this campaign", reason=r["reason"])
                            elif no_raise:
                                r["action"], r["would"] = "hold", "scale"
                                r["reason"] = no_raise_reason()
                            else:
                                r["proposed"] = c * (1 + bd["scale_step"])
                    for r in rows:
                        if r["action"] == "pause":
                            r["proposed"] = 0.0
                    limited_by_cap = _enforce_cap(rows, cap)
                    for r in rows:
                        if r["action"] == "scale":
                            recs.append(
                                make_rec(
                                    "B1", 2, "adset", r["id"], r["name"], "scale",
                                    _("Raise '{name}' from {old} to {new}/day", name=r["name"], old=money(r["current"], cur), new=money(r["proposed"], cur)),
                                    _sentences(
                                        base_text(r), _sentence(r["reason"]),
                                        _("The step is smaller than usual because the campaign cap is close.") if limited_by_cap else "",
                                    ),
                                    _("Ads Manager → ad set → Budget. Change only the budget, and leave the ad set alone for 3 days."),
                                    conf("high" if (r["p_target"] or 0) >= 0.9 and r["purchases7"] >= 10 else "medium"),
                                    r["current"], r["proposed"], evidence(r),
                                )
                            )
                        elif r["action"] == "cut":
                            recs.append(
                                make_rec(
                                    "B2", 2, "adset", r["id"], r["name"], "cut",
                                    _("Lower '{name}' from {old} to {new}/day", name=r["name"], old=money(r["current"], cur), new=money(r["proposed"], cur)),
                                    _sentences(base_text(r), _sentence(r["reason"])),
                                    _("Ads Manager → ad set → Budget. Review again in 3 days."),
                                    conf("medium"), r["current"], r["proposed"], evidence(r),
                                )
                            )
                        elif r["action"] == "pause":
                            recs.append(pause_rec(r))
                        elif r["would"] and r["days_since_edit"] is not None and r["days_since_edit"] < ln["hands_off_days"]:
                            recs.append(
                                make_rec(
                                    "L2", 3, "adset", r["id"], r["name"], "hold", _("Leave '{name}' alone for now", name=r["name"]),
                                    _sentences(base_text(r), _sentence(r["reason"])),
                                    _("No change until {date}. Write down what you expect to see by then.", date=util.shift(as_of, ln["hands_off_days"] - r["days_since_edit"])),
                                    "high", r["current"], r["current"], evidence(r),
                                )
                            )
                        if (
                            r["action"] in ("hold", "scale")
                            and not estimated
                            and target_cpa
                            and 0 < (r["current"] or 0) < bd["min_budget_cpa_multiple"] * target_cpa
                        ):
                            recs.append(
                                make_rec(
                                    "L3", 2, "adset", r["id"], r["name"], "consolidate",
                                    _("'{name}' is funded below one purchase a day", name=r["name"]),
                                    _("Budget {budget}/day against a target cost per purchase of {target}.", budget=money(r["current"], cur), target=money(target_cpa, cur)),
                                    _("Merge its ads into the strongest ad set of the campaign, or fund it to at least {target}/day if the cap allows.", target=money(target_cpa, cur)),
                                    "medium", r["current"], None,
                                )
                            )
                    freed = sum((r["current"] or 0) - (r["proposed"] or 0) for r in rows if r["action"] in ("pause", "cut", "trim"))
                    raised = sum((r["proposed"] or 0) - (r["current"] or 0) for r in rows if r["action"] == "scale")
                    over = max(0.0, current_total - cap) if cap is not None else 0.0
                    spare = freed - raised - over
                    if spare >= max(5.0, 0.1 * current_total):
                        keepers = [r for r in rows if r["action"] != "pause"]
                        best = max(keepers, key=lambda r: (r["p_target"] or 0), default=None)
                        if best:
                            use_it = _(
                                "Either leave it unspent, or use it for ONE new creative test inside '{name}': add "
                                "2–3 new ads there in a single batch rather than opening another ad set.",
                                name=best["name"],
                            )
                        else:
                            use_it = _(
                                "Either leave it unspent, or use it for ONE new creative test: add 2–3 new ads "
                                "there in a single batch rather than opening another ad set."
                            )
                        recs.append(
                            make_rec(
                                "B6", 3, "campaign", cid, cname, "test",
                                _("{amount}/day is freed in '{campaign}'", amount=money(spare, cur), campaign=cname),
                                _("The plan releases {amount}/day that no current ad set has earned.", amount=money(spare, cur)),
                                use_it, "medium", None, None,
                            )
                        )
            proposed_total = sum(r["proposed"] or 0.0 for r in rows)

        entry["current_total"], entry["proposed_total"] = current_total, proposed_total
        entry["limited_by_cap"] = limited_by_cap
        campaigns.append(entry)

        if cap is None:
            if str(cid).isdigit():
                set_cap = _("Owner: tell Claude the limit, or run {command}.", command=f"`python -m adlab cap {buyer.id} {cid} <amount>`")
            else:
                set_cap = _(
                    "Owner: tell Claude the limit, or run {command} (applies to all of this buyer's campaigns).",
                    command=f'`python -m adlab cap {buyer.id} "*" <amount>`',
                )
            recs.append(
                make_rec(
                    "B7", 2, "campaign", cid, cname, "owner", _("Set a daily cap for '{campaign}'", campaign=cname),
                    _(
                        "This campaign is spending about {budget}/day and has no cap in config/budgets.csv, "
                        "so its total budget will never be raised by a recommendation.",
                        budget=money(current_total, cur),
                    ),
                    set_cap, "high", current_total, None,
                )
            )
        elif current_total > cap * 1.005:
            if entry["estimated"]:
                configured = _("Budgets in Ads Manager add up to {total}/day (estimated from recent spend); the cap is {cap}/day.", total=money(current_total, cur), cap=money(cap, cur))
            else:
                configured = _("Budgets in Ads Manager add up to {total}/day; the cap is {cap}/day.", total=money(current_total, cur), cap=money(cap, cur))
            recs.append(
                make_rec(
                    "B0", 1, "campaign", cid, cname, "trim",
                    _("'{campaign}' is set {amount}/day above its cap", campaign=cname, amount=money(current_total - cap, cur)),
                    configured,
                    _("Apply the budget plan below today: it brings the total to {total}/day.", total=money(proposed_total, cur)),
                    "high", current_total, proposed_total,
                )
            )
        if lifetime:
            recs.append(
                make_rec(
                    "B8", 2, "campaign", cid, cname, "owner", _("'{campaign}' uses a lifetime budget", campaign=cname),
                    _("A lifetime budget cannot be checked against a daily cap."),
                    _("Switch the campaign (or its ad sets) to a daily budget, or tell Claude the daily equivalent."),
                    "high",
                )
            )
        strong = (c7.roas or 0) >= econ["target_roas"] and c7.purchases >= ev["min_purchases_to_scale"]
        if cap is not None and strong and not no_raise and not lifetime and (limited_by_cap or current_total >= cap * 0.95):
            recs.append(
                make_rec(
                    "B5", 3, "campaign", cid, cname, "owner", _("'{campaign}' is profitable and at its cap", campaign=cname),
                    _(
                        "7-day ROAS {roas:.2f} against a target of {target_roas:.2f} on {purchases:.0f} purchases, "
                        "with {budget} of the {cap} daily cap in use.",
                        roas=c7.roas, target_roas=econ["target_roas"], purchases=c7.purchases,
                        budget=money(current_total, cur), cap=money(cap, cur),
                    ),
                    _(
                        "Owner decision: raising the cap by 20% (to {new_cap}) is the next safe step. "
                        "Expect cost per purchase to rise a little as spend grows.",
                        new_cap=money(cap * 1.2, cur),
                    ),
                    conf("medium"), cap, None,
                )
            )
        if cap is not None:
            days = con.execute(
                "SELECT date, SUM(spend) s FROM ad_daily WHERE buyer_id=? AND campaign_id=? AND date BETWEEN ? AND ? "
                "GROUP BY date HAVING s > ?",
                (buyer.id, cid, w7, as_of, cap * 1.10),
            ).fetchall()
            entry["over_cap_days"] = [(d["date"], d["s"]) for d in days]
            if days:
                worst = max(days, key=lambda d: d["s"])
                recs.append(
                    make_rec(
                        "B9", 2 if worst["s"] > cap * 1.25 else 3, "campaign", cid, cname, "owner",
                        _("'{campaign}' spent more than 10% above its cap on {days} of the last 7 days", campaign=cname, days=len(days)),
                        _("Highest: {spend} on {date} against a cap of {cap}.", spend=money(worst["s"], cur), date=worst["date"], cap=money(cap, cur)),
                        _(
                            "If the budgets set in Ads Manager are above the cap, the budget plan in the buyer's brief fixes it. "
                            "If they are not, this is Meta's daily flexibility: set the budget about 20% below the cap if it "
                            "must never be crossed on any single day."
                        ),
                        "high", cap, None,
                    )
                )

    # ---- Enforce site-level hard cap across ALL campaigns of this buyer ----
    _enforce_site_cap(campaigns, recs, site_cap, cur)

    facts = stage.get("facts", {})
    need = facts.get("daily_budget_to_exit_learning")
    total_budget = sum(c["current_total"] or 0 for c in campaigns)
    sum_camp_caps = sum(c["cap"] for c in campaigns if c["cap"] is not None)
    all_capped = bool(campaigns) and all(c["cap"] is not None for c in campaigns)
    effective_total_cap = (
        min(sum_camp_caps, site_cap)
        if (all_capped and site_cap is not None)
        else site_cap
        if site_cap is not None
        else (sum_camp_caps if all_capped else None)
    )

    if need and campaigns and stage["stage"] <= 3 and effective_total_cap is not None and effective_total_cap < need:
        if facts.get("cpa_ref_source") == "actual":
            needed = _(
                "At the current cost per purchase of {cpa}, {purchases} purchases a week costs about {budget}/day in a single ad set.",
                cpa=money(facts["cpa_ref"], cur), purchases=ln["exit_events"], budget=money(need, cur),
            )
        else:
            needed = _(
                "At the TARGET cost per purchase of {cpa}, {purchases} purchases a week costs about {budget}/day in a single ad set.",
                cpa=money(facts["cpa_ref"], cur), purchases=ln["exit_events"], budget=money(need, cur),
            )
        recs.append(
            make_rec(
                "L4", 3, "account", "account", buyer.label, "owner",
                _("The caps total {caps}/day; one ad set needs about {budget}/day to finish learning", caps=money(effective_total_cap, cur), budget=money(need, cur)),
                _sentences(needed, _("The caps buy about {purchases:.0f} purchases a week at that cost.", purchases=effective_total_cap * 7 / facts["cpa_ref"])),
                _(
                    "Two valid choices. (a) Keep the caps: run everything in one ad set, accept 'learning limited', and judge "
                    "the site on steady cost per purchase. (b) Raise the cap toward that figure for two weeks to finish "
                    "learning faster, but only once tracking checks pass and the funnel has no obvious leak."
                ),
                "medium", effective_total_cap, None,
            )
        )

    if stage["stage"] >= 4 and econ.get("aov"):
        series = metrics.daily(con, buyer.id, util.shift(as_of, -27), as_of)
        curve = stats.response_curve([d["spend"] for d in series], [d["purchases"] for d in series])
        if curve and 0 < curve["b"] < 1 and curve["r2"] >= 0.3:
            best = stats.profit_max_spend(curve, econ["aov"], econ["margin"])
            now_spend = sum(d["spend"] for d in series[-7:]) / 7
            if best and abs(best - now_spend) / max(now_spend, 1) > 0.2:
                if best > now_spend:
                    title = _("Estimated profit-maximising spend is about {best}/day (above today's {now})", best=money(best, cur), now=money(now_spend, cur))
                else:
                    title = _("Estimated profit-maximising spend is about {best}/day (below today's {now})", best=money(best, cur), now=money(now_spend, cur))
                recs.append(
                    make_rec(
                        "B10", 3, "account", "account", buyer.label, "owner",
                        title,
                        _(
                            "Over the last 28 days, 10% more spend bought about {gain:.0f}% more purchases "
                            "(fit quality R² {r2:.2f} on {days} days). With an order value of {order_value} and a {margin} "
                            "margin, the next dollar stops paying for itself near {best}/day.",
                            gain=curve["b"] * 10, r2=curve["r2"], days=curve["n"], order_value=money(econ["aov"], cur),
                            margin=pct(econ["margin"], 0), best=money(best, cur),
                        ),
                        _(
                            "Treat this as a direction, not a forecast: it comes from past days, when budgets were raised "
                            "because results were good. Test it with one 20% step, hold for 4 days, and compare."
                        ),
                        "low", now_spend, None, curve,
                    )
                )

    proposed_sum = sum(c["proposed_total"] or 0.0 for c in campaigns)

    # Hard Mathematical Assertions: never breach campaign cap, never breach site_cap, never raise > +20%
    max_scale_mult = 1.0 + float(bd["scale_step"])
    for c in campaigns:
        if c["cap"] is not None:
            assert (c["proposed_total"] or 0.0) <= c["cap"] + 1e-6, f"Campaign {c['name']} exceeded cap {c['cap']}"
        if c.get("campaign_row") and c["campaign_row"]["action"] == "scale":
            assert c["campaign_row"]["proposed"] <= c["campaign_row"]["current"] * max_scale_mult + 1e-6
        for r in c["rows"]:
            if r["action"] == "scale" and r["current"] is not None and r["proposed"] is not None:
                assert r["proposed"] <= r["current"] * max_scale_mult + 1e-6, f"AdSet {r['name']} scaled > +20%"
    if site_cap is not None:
        assert proposed_sum <= site_cap + 1e-6, f"Site {buyer.id} total proposed {proposed_sum} > site_cap {site_cap}"

    return {
        "campaigns": campaigns,
        "recs": recs,
        "checkout_breaker": breaker,
        "totals": {
            "current": total_budget,
            "cap": effective_total_cap,
            "site_cap": site_cap,
            "proposed": proposed_sum,
        },
    }
