"""Look back at past recommendations: what happened in the 7 days after each one?

This is the system's own report card and the team's best teaching material. It is a before/after
comparison, not an experiment: it shows what happened, not what would have happened otherwise.
"""
from __future__ import annotations

import json
from datetime import datetime

from . import metrics, util
from .i18n import _
from .util import money

REVIEWABLE = ("scale", "cut", "pause")


def run(cfg, con, as_of: str) -> list[dict]:
    cur = util.cur_symbol(cfg.s("general", "currency"))
    out = []
    rows = con.execute(
        "SELECT * FROM recommendations WHERE reviewed_at IS NULL AND date<=? AND level IN ('adset','campaign','ad') "
        f"AND action IN ({','.join('?' * len(REVIEWABLE))})", (util.shift(as_of, -7), *REVIEWABLE)).fetchall()
    last_data = {}
    for r in rows:
        if r["buyer_id"] not in last_data:
            last_data[r["buyer_id"]] = metrics.data_span(con, r["buyer_id"])[1]
        if not last_data[r["buyer_id"]] or last_data[r["buyer_id"]] < util.shift(r["date"], 7):
            continue  # the week after this recommendation is not fully on file yet: judge it later, not wrongly now
        try:
            buyer = cfg.buyer(r["buyer_id"])
        except KeyError:
            continue
        econ = metrics.economics(cfg, con, buyer, r["date"])
        before = metrics.agg(con, r["buyer_id"], util.shift(r["date"], -6), r["date"], r["level"]).get(r["entity_id"])
        after = metrics.agg(con, r["buyer_id"], util.shift(r["date"], 1), util.shift(r["date"], 7), r["level"]).get(r["entity_id"])
        if before is None:
            continue
        a_spend = after.spend if after else 0.0
        a_pur = after.purchases if after else 0.0
        a_roas = after.roas if after else None
        followed = r["status"] in ("done", "accepted")
        be = econ["be_roas"]
        # The note is worded in the language in force. The daily run reviews once, in English, and that is the
        # wording the database keeps; `outcome` is the key, never the note.
        spent = money(a_spend, cur)
        bought = util.plural(a_pur, "{n} purchase", "{n} purchases")
        if r["action"] == "pause":
            if a_spend < 0.15 * before.spend:
                outcome = "stopped"
                note = _("Stopped. It had been spending {spend} a week for {purchases}.", spend=money(before.spend, cur),
                         purchases=util.plural(before.purchases, "{n} purchase", "{n} purchases"))
            elif a_roas is not None and a_roas >= be:
                outcome = "recovered"
                note = _("Kept running and recovered: {spend} for {purchases:.0f} purchases, ROAS {roas:.2f} "
                         "(breakeven {be_roas:.2f}). The stop rule was too early here.",
                         spend=spent, purchases=a_pur, roas=a_roas, be_roas=be)
            elif a_roas is not None:
                outcome = "kept_burning"
                note = _("Kept running: another {spend} for {purchases}, ROAS {roas:.2f} (breakeven {be_roas:.2f}).",
                         spend=spent, purchases=bought, roas=a_roas, be_roas=be)
            else:
                outcome = "kept_burning"
                note = _("Kept running: another {spend} for {purchases} (breakeven {be_roas:.2f}).",
                         spend=spent, purchases=bought, be_roas=be)
        elif r["action"] == "scale":
            grew = a_spend > before.spend * 1.08
            moved = {"before": money(before.spend, cur), "after": spent, "roas_before": before.roas or 0, "roas_after": a_roas}
            if a_roas is None:
                outcome, note = "no_data", _("No spend after the recommendation.")
            elif a_roas >= be and grew:
                outcome = "held_up"
                note = _("Spend {before} → {after} a week; ROAS {roas_before:.2f} → {roas_after:.2f}. Scaling held.", **moved)
            elif a_roas >= be:
                outcome = "not_scaled_still_good"
                note = _("Spend {before} → {after} a week; ROAS {roas_before:.2f} → {roas_after:.2f}. "
                         "Budget was not raised; it stayed profitable, so the room was real.", **moved)
            else:
                outcome = "degraded"
                note = _("Spend {before} → {after} a week; ROAS {roas_before:.2f} → {roas_after:.2f}, "
                         "below breakeven {be_roas:.2f}.", be_roas=be, **moved)
        else:  # cut
            if a_roas is not None and a_roas >= be:
                outcome = "recovered"
                note = _("ROAS recovered to {roas:.2f} on {spend} spend.", roas=a_roas, spend=spent)
            elif a_roas is not None:
                outcome = "still_weak"
                note = _("Still weak after 7 days: {spend} for {purchases}, ROAS {roas:.2f}. Next step is to stop it.",
                         spend=spent, purchases=bought, roas=a_roas)
            else:
                outcome = "still_weak"
                note = _("Still weak after 7 days: {spend} for {purchases}. Next step is to stop it.",
                         spend=spent, purchases=bought)
        detail = {"followed": followed, "before": {"spend": before.spend, "purchases": before.purchases, "roas": before.roas},
                  "after": {"spend": a_spend, "purchases": a_pur, "roas": a_roas}}
        con.execute("UPDATE recommendations SET outcome=?, outcome_note=?, reviewed_at=? WHERE id=?",
                    (outcome, note + " | " + json.dumps(detail), datetime.now().isoformat(timespec="seconds"), r["id"]))
        out.append({"id": r["id"], "buyer_id": r["buyer_id"], "date": r["date"], "title": r["title"], "rule": r["rule_id"],
                    "status": r["status"], "followed": followed, "outcome": outcome, "note": note})
    con.commit()
    return out
