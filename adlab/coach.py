"""Per-buyer coaching and trainee material.

Each buyer runs their own account, so each gets their own scorecard: not "how good are the results"
(the market decides much of that) but "how good are the habits" - the part a person controls.
"""
from __future__ import annotations

import hashlib

from . import metrics, rules, util
from .i18n import N_, _
from .util import div

# Keyed by the area as rules.py writes it (English, never shown from here): the key picks the text, the reader
# gets the area's name from rules.area() and the text through _().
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
        (buyer.id, w7, as_of)).fetchone()["n"]
    first = metrics.data_span(con, buyer.id)[0]
    expected = min(7, util.days_between(first, as_of) + 1) if first else 0
    last_upload = con.execute(
        "SELECT MAX(ingested_at) t FROM files WHERE buyer_id=? AND kind='meta' AND status IN ('ok','warn')",
        (buyer.id,)).fetchone()["t"]
    changes = con.execute(
        "SELECT entity_id, change_type, date FROM changes WHERE buyer_id=? AND date BETWEEN ? AND ? AND level='adset' "
        "AND (change_type IN ('budget_big','resumed') OR change_type LIKE 'new_ad:%')", (buyer.id, w7, as_of)).fetchall()
    adset7 = metrics.agg(con, buyer.id, w7, as_of, "adset")
    in_learning = sum(1 for c in changes
                      if c["entity_id"] in adset7 and adset7[c["entity_id"]].purchases < ln["exit_events"])
    edit_days = len({(c["entity_id"], c["date"]) for c in changes})
    decided = con.execute(
        "SELECT status, COUNT(*) n FROM recommendations WHERE buyer_id=? AND date BETWEEN ? AND ? GROUP BY status",
        (buyer.id, util.shift(as_of, -14), util.shift(as_of, -1))).fetchall()
    dec = {r["status"]: r["n"] for r in decided}
    total = sum(dec.values())
    answered = total - dec.get("proposed", 0)

    areas: dict[str, int] = {}   # weighed under the area's English name, so the language cannot change the choice
    shown: dict[str, str] = {}   # the same area as the reader sees it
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
        "data_days": days_with_data, "data_days_expected": expected, "last_upload": last_upload,
        "naming_ok": creative.get("naming_ok"), "missing_files": len(creative.get("missing_files", [])),
        "utm_ok": None if t6 is None else t6["level"] == "ok",
        "significant_edits_7d": edit_days, "edits_while_learning_7d": in_learning,
        "new_ads_7d": creative.get("new_ads_7d"),
        "recs_14d": total, "recs_answered_14d": answered, "recs_done_14d": dec.get("done", 0) + dec.get("accepted", 0),
        "response_rate": div(answered, total),
        "focus_area": shown.get(focus_area), "focus": focus,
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
    rule_id = rule_ids[seed % len(rule_ids)]  # rotate the topic day by day
    bid, bname, r = sorted(by_rule[rule_id], key=lambda x: (x[2]["priority"], x[0]))[0]
    return {
        "buyer_id": bid, "buyer": bname, "rule": rule_id, "topic": rules.name(rule_id),
        "entity": r["entity_name"], "situation": r["why"], "question": _(QUESTIONS[r["action"]]),
        # the title is a headline without a full stop; what joins it to the steps is the language's own
        "answer": _("{title}. {how}", title=r["title"], how=r["how"]), "principle": rules.learn(rule_id),
    }


# ---- trainee forecasts: the fastest way to build intuition is to be scored on your guesses --------

METRICS = {"cpa", "roas", "purchases", "spend", "ctr", "cvr"}


def resolve_predictions(con, as_of: str) -> list[dict]:
    """Score every forecast whose due date has data. Returns the newly resolved ones."""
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
    """Brier score and a simple calibration table for resolved forecasts (lower Brier = better; 0.25 = coin flip)."""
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
