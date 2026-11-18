"""Steps that run after a batch of files is loaded for a buyer.

1. relink_orders   - classify each order's channel and tie it to the ad / ad set / campaign via UTMs.
2. detect_changes  - infer what the buyer changed in the account by comparing consecutive days.
"""
from __future__ import annotations

import re

from .. import util

META_SOURCES = {"facebook", "fb", "instagram", "ig", "meta", "an", "audience_network", "messenger", "threads",
                "facebook.com", "instagram.com", "m.facebook.com", "l.facebook.com", "lm.facebook.com", "l.instagram.com"}
PAID_MEDIA = {"paid", "cpc", "ppc", "paid_social", "paidsocial", "paid-social", "social_paid", "ads", "ad",
              "paid social", "cpm", "facebook_ads", "meta_ads"}
_DIGITS = re.compile(r"\d{8,}")


def classify_channel(utm_source, utm_medium, source_type, has_ad_link: bool) -> str:
    src = (utm_source or "").strip().lower()
    med = (utm_medium or "").strip().lower()
    st = (source_type or "").strip().lower()
    is_meta = src in META_SOURCES or "facebook" in src or "instagram" in src
    if has_ad_link:
        return "meta_paid"
    if is_meta and (med in PAID_MEDIA or "paid" in med):
        return "meta_paid"
    if is_meta:
        return "meta_other"
    if not src and not med and not st:
        return "unknown"
    return "other"


def relink_orders(con, buyer_id: str) -> None:
    ads = {r["ad_id"]: (r["adset_id"], r["campaign_id"]) for r in con.execute(
        "SELECT ad_id, MAX(adset_id) adset_id, MAX(campaign_id) campaign_id FROM ad_daily WHERE buyer_id=? GROUP BY ad_id",
        (buyer_id,))}
    adsets = {r["adset_id"]: r["campaign_id"] for r in con.execute(
        "SELECT adset_id, MAX(campaign_id) campaign_id FROM ad_daily WHERE buyer_id=? GROUP BY adset_id", (buyer_id,))}
    campaigns = {r["campaign_id"] for r in con.execute(
        "SELECT DISTINCT campaign_id FROM ad_daily WHERE buyer_id=?", (buyer_id,))}
    camp_by_name = {(r["campaign_name"] or "").strip().lower(): r["campaign_id"] for r in con.execute(
        "SELECT campaign_name, MAX(campaign_id) campaign_id FROM ad_daily WHERE buyer_id=? GROUP BY campaign_name",
        (buyer_id,)) if (r["campaign_name"] or "").strip()}

    def first_known(text, known):
        for m in _DIGITS.findall(text or ""):
            if m in known:
                return m
        return None

    for o in con.execute(
        "SELECT order_id, utm_source, utm_medium, utm_campaign, utm_content, utm_term, source_type FROM orders WHERE buyer_id=?",
        (buyer_id,)).fetchall():
        ad_id = first_known(o["utm_content"], ads)
        adset_id = first_known(o["utm_term"], adsets)
        utm_camp = (o["utm_campaign"] or "").strip().lower()
        campaign_id = first_known(o["utm_campaign"], campaigns) or (camp_by_name.get(utm_camp) if utm_camp else None)
        if ad_id:
            adset_id = adset_id or ads[ad_id][0]
            campaign_id = campaign_id or ads[ad_id][1]
        if adset_id and not campaign_id:
            campaign_id = adsets.get(adset_id)
        channel = classify_channel(o["utm_source"], o["utm_medium"], o["source_type"],
                                   bool(ad_id or adset_id or campaign_id))
        con.execute(
            "UPDATE orders SET channel=?, ad_id=?, adset_id=?, campaign_id=? WHERE buyer_id=? AND order_id=?",
            (channel, ad_id, adset_id, campaign_id, buyer_id, o["order_id"]),
        )


LIVE_STATES = {"active", "learning", "learning_limited"}


def add_change(con, buyer_id, day, level, ent, name, ctype, old, new) -> None:
    con.execute(
        "INSERT OR IGNORE INTO changes (buyer_id, date, level, entity_id, entity_name, change_type, old_value, new_value, source) "
        "VALUES (?,?,?,?,?,?,?,?, 'auto')",
        (buyer_id, day, level, ent, name, ctype, None if old is None else str(old), None if new is None else str(new)),
    )


def compare_settings(con, buyer_id, day, level, ent, name, old: dict, new: dict, significant: float) -> None:
    """Record what changed between two settings snapshots of one campaign or ad set."""
    ob, nb = old.get("budget"), new.get("budget")
    if ob and nb and abs(nb - ob) / ob > 0.005 and old.get("budget_type") == new.get("budget_type"):
        ctype = "budget_big" if abs(nb - ob) / ob > significant + 1e-9 else "budget_small"
        add_change(con, buyer_id, day, level, ent, name, ctype, f"{ob:g}", f"{nb:g}")
    od, nd = old.get("delivery"), new.get("delivery")
    if od and nd and od != nd:
        if od == "paused" and nd in LIVE_STATES:
            add_change(con, buyer_id, day, level, ent, name, "resumed", od, nd)
        elif od in LIVE_STATES and nd == "paused":
            add_change(con, buyer_id, day, level, ent, name, "paused", od, nd)
        elif od in {"learning", "learning_limited"} and nd == "active":
            add_change(con, buyer_id, day, level, ent, name, "learning_exit", od, nd)
        elif od == "active" and nd in {"learning", "learning_limited"}:
            add_change(con, buyer_id, day, level, ent, name, "learning_reentered", od, nd)


def detect_changes(con, buyer_id: str, start: str, end: str, significant: float) -> None:
    """Write inferred account edits for days in [start, end] into ``changes`` (idempotent)."""
    first = con.execute("SELECT MIN(date) d FROM ad_daily WHERE buyer_id=?", (buyer_id,)).fetchone()["d"]
    if not first:
        return

    def add(day, level, ent, name, ctype, old, new):
        add_change(con, buyer_id, day, level, ent, name, ctype, old, new)

    # budget / delivery changes: compare each settings snapshot with the one before it
    rows = con.execute(
        "SELECT date, level, entity_id, name, delivery, budget, budget_type FROM entity_attrs "
        "WHERE buyer_id=? AND level IN ('campaign','adset') AND date BETWEEN ? AND ? ORDER BY level, entity_id, date",
        (buyer_id, util.shift(start, -14), end)).fetchall()
    prev = None
    for r in rows:
        if prev is not None and prev["level"] == r["level"] and prev["entity_id"] == r["entity_id"] and r["date"] >= start:
            compare_settings(con, buyer_id, r["date"], r["level"], r["entity_id"], r["name"], dict(prev), dict(r), significant)
        prev = r

    # new ads inside an existing ad set (adding a creative is a significant edit), and new ad sets
    for r in con.execute(
        "SELECT a.ad_id, a.adset_id, MIN(a.date) first_day, MAX(a.ad_name) ad_name, MAX(a.adset_name) adset_name, "
        "(SELECT MIN(date) FROM ad_daily x WHERE x.buyer_id=a.buyer_id AND x.adset_id=a.adset_id) adset_first "
        "FROM ad_daily a WHERE a.buyer_id=? GROUP BY a.ad_id, a.adset_id HAVING first_day BETWEEN ? AND ?",
        (buyer_id, start, end)).fetchall():
        if r["first_day"] > first and r["adset_first"] < r["first_day"]:
            add(r["first_day"], "adset", r["adset_id"], r["adset_name"], "new_ad:" + r["ad_id"], None, r["ad_name"])
    for r in con.execute(
        "SELECT adset_id, MAX(adset_name) name, MAX(campaign_id) campaign_id, MIN(date) first_day FROM ad_daily "
        "WHERE buyer_id=? GROUP BY adset_id HAVING first_day BETWEEN ? AND ?", (buyer_id, start, end)).fetchall():
        if r["first_day"] > first:
            add(r["first_day"], "adset", r["adset_id"], r["name"], "new_adset", None, r["name"])


def after_ingest(cfg, con, buyer, results) -> None:
    kinds = {r.kind for r in results}
    if kinds & {"meta", "woo"}:
        relink_orders(con, buyer.id)
    meta = [r for r in results if r.kind == "meta" and r.date_min]
    if meta:
        start = min(r.date_min for r in meta)
        end = max(r.date_max for r in meta)
        detect_changes(con, buyer.id, start, end, float(cfg.s("learning", "significant_budget_change")))
