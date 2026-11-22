"""Funnel diagnosis & 3rd/4th-party Checkout Circuit Breaker."""
from __future__ import annotations

import statistics

from . import metrics, util
from .i18n import N_, _
from .planner import make_rec
from .util import div, money, pct

STEPS = [
    ("ctr", N_("Click rate (clicks ÷ impressions)"), "impressions"),
    ("lpv_rate", N_("Landing rate (page views ÷ clicks)"), "link_clicks"),
    ("atc_rate", N_("Add-to-cart rate (carts ÷ page views)"), "lpv"),
    ("ic_rate", N_("Checkout rate (checkouts ÷ carts)"), "atc"),
    ("pur_rate", N_("Purchase rate (purchases ÷ checkouts)"), "ic"),
]
MIN_DENOM = {"ctr": 2000, "lpv_rate": 100, "atc_rate": 100, "ic_rate": 20, "pur_rate": 15}
STEP_NAMES = {
    "ctr": N_("click rate"),
    "atc_rate": N_("add-to-cart rate"),
    "ic_rate": N_("checkout rate"),
    "pur_rate": N_("purchase rate"),
}
ADVICE = {
    "atc_rate": N_(
        "The product page is not convincing visitors to add to cart. Check on a phone: is the price visible "
        "without scrolling? Are reviews, the ingredient list and proof (percentages, certificates) near the "
        "button? Does the first screen repeat what the ad promised? Is delivery time and cost stated?"
    ),
    "ic_rate": N_(
        "Shoppers add to cart and stop. Usual causes: shipping cost shown for the first time in the cart, a "
        "cart page full of distractions, or a forced account. Show the free-shipping threshold on the product "
        "page and send 'add to cart' straight to checkout."
    ),
    "pur_rate": N_(
        "Shoppers start checkout and do not finish. Check payment methods (card, PayPal, local wallets), the "
        "number of form fields, error messages on mobile, and any cost that appears only at the last step."
    ),
    "ctr": N_(
        "The ads are not earning clicks compared with the reference. This is a creative problem: see the creative "
        "board for which ads to refresh."
    ),
}
PAID_HINTS = ("facebook", "instagram", "meta", "fb", "ig", "paid")


def peer_medians(con, cfg, as_of: str, exclude: str) -> dict:
    start = util.shift(as_of, -13)
    vals: dict[str, list[float]] = {k: [] for k, _label, _denom in STEPS}
    vals["cpm"] = []
    for b in cfg.buyers:
        if b.id == exclude:
            continue
        a = metrics.account(con, b.id, start, as_of)
        if a.link_clicks < 100:
            continue
        for key, _label, denom in STEPS:
            if getattr(a, denom) >= MIN_DENOM[key] and getattr(a, key) is not None:
                vals[key].append(getattr(a, key))
        if a.cpm:
            vals["cpm"].append(a.cpm)
    return {k: (statistics.median(v) if len(v) >= 2 else None) for k, v in vals.items()}


def analyze(cfg, con, buyer, as_of: str, econ: dict, cur: str = "$") -> dict:
    w7 = util.shift(as_of, -6)
    now = metrics.account(con, buyer.id, w7, as_of)
    prev = metrics.account(con, buyer.id, util.shift(as_of, -13), util.shift(as_of, -7))
    peers = peer_medians(con, cfg, as_of, buyer.id)
    breaker = metrics.checkout_breaker(cfg, con, buyer.id, as_of)
    recs: list[dict] = []
    table = []
    worst = None
    for key, label, denom in STEPS:
        v = getattr(now, key)
        pv = getattr(prev, key) if getattr(prev, denom) >= MIN_DENOM[key] else None
        pm = peers.get(key)
        enough = getattr(now, denom) >= MIN_DENOM[key]
        vs_prev = div(v, pv) if enough and v is not None else None
        vs_peer = div(v, pm) if enough and v is not None else None
        table.append(
            {"key": key, "label": _(label), "now": v, "prev": pv, "peer": pm, "enough": enough, "vs_prev": vs_prev, "vs_peer": vs_peer}
        )
        if key == "lpv_rate" or not enough:
            continue
        ref = min([x for x in (vs_prev, vs_peer) if x is not None], default=None)
        if ref is not None and ref < 0.75 and (worst is None or ref < worst[0]):
            against_peers = vs_peer is not None and vs_peer == ref
            worst = (ref, key, label, v, against_peers, pm if against_peers else pv)
    if worst:
        ref, key, label, v, against_peers, refval = worst
        step = _(label)
        if against_peers:
            why = _(
                "{step}: {now} over the last 7 days, against {reference} for the other sites' median ({share:.0%} of it).",
                step=step, now=pct(v, 1), reference=pct(refval, 1), share=ref,
            )
        else:
            why = _(
                "{step}: {now} over the last 7 days, against {reference} for its own previous week ({share:.0%} of it).",
                step=step, now=pct(v, 1), reference=pct(refval, 1), share=ref,
            )
        if now.cpa:
            saving = _(
                "If this step were at the reference level, cost per purchase would be about {reduced} instead "
                "of {current}, with the same ads.",
                reduced=money(now.cpa * ref, cur), current=money(now.cpa, cur),
            )
            why = _("{sentence} {next_sentence}", sentence=why, next_sentence=saving)
        recs.append(
            make_rec(
                "F1", 1 if ref < 0.5 else 2, "account", "funnel:" + key, step, "fix",
                _("Weakest funnel step: {step}", step=_(STEP_NAMES[key])),
                why, _(ADVICE[key]), "medium" if ref >= 0.5 else "high", evidence={"ratio": ref, "step": key},
            )
        )

    orders7 = orders14 = None
    if metrics.has_orders(con, buyer.id):
        failed = cfg.s("orders", "failed_statuses")
        orders7 = metrics.orders(con, buyer.id, w7, as_of, failed)
        orders14 = metrics.orders(con, buyer.id, util.shift(as_of, -13), as_of, failed)
        attempts = orders7["failed"] + orders7["paid"]
        if breaker["active"] or (attempts >= 8 and (orders7["fail_rate"] or 0) >= 0.25):
            lost = orders7["failed"] * (orders7["aov"] or econ.get("aov") or 0)
            if lost:
                why = _(
                    "{failed:.0f} failed / pending / cancelled against {paid:.0f} paid orders in 7 days: roughly "
                    "{lost} of orders that were one step from done.",
                    failed=orders7["failed"], paid=orders7["paid"], lost=money(lost, cur),
                )
            else:
                why = _(
                    "{failed:.0f} failed / pending / cancelled against {paid:.0f} paid orders in 7 days.",
                    failed=orders7["failed"], paid=orders7["paid"],
                )
            recs.append(
                make_rec(
                    "F2", 1, "account", "funnel:payment", _("Payment step"), "fix",
                    _("{share} of order attempts fail or are abandoned at payment", share=pct(orders7["fail_rate"], 0)),
                    why,
                    _(
                        "In WooCommerce → Orders, filter by Failed and Pending and read the order notes: they show the gateway's "
                        "reason. Place a test order with each payment method on a phone. Make sure the methods your buyers "
                        "use are offered and that no fee appears only at the last step."
                    ),
                    "high" if (orders7["fail_rate"] or 0) >= 0.35 or breaker["active"] else "medium",
                    evidence={"fail_rate": orders7["fail_rate"], "circuit_breaker": breaker["active"], "pending": orders7.get("pending", 0)},
                )
            )
        if orders14["paid"] >= 10 and (orders14["refund_rate"] or 0) >= 0.08:
            recs.append(
                make_rec(
                    "F3", 2, "account", "funnel:refunds", _("Refunds"), "fix",
                    _("Refunds are {share} of revenue", share=pct(orders14["refund_rate"], 0)),
                    _(
                        "{refunds} refunded on {refunded:.0f} of {paid:.0f} paid orders in 14 days. "
                        "Ads Manager's ROAS does not see this.",
                        refunds=money(orders14["refunds"], cur), refunded=orders14["refunded_orders"], paid=orders14["paid"],
                    ),
                    _(
                        "List the refunded orders by product and by ad (utm_content). If one product or one ad dominates, "
                        "the claim in that ad or on that page is setting expectations the product does not meet."
                    ),
                    "medium", evidence={"refund_rate": orders14["refund_rate"]},
                )
            )

    pages, devices = [], []
    rows = con.execute(
        "SELECT landing_page, device, source_medium, sessions, engaged_sessions, bounce_rate, avg_engagement_sec, "
        "add_to_cart, purchases, revenue FROM behavior WHERE buyer_id=? AND date_end>=? AND date_start<=?",
        (buyer.id, w7, as_of),
    ).fetchall()
    if rows:
        has_source = any(r["source_medium"] for r in rows)
        use = [r for r in rows if (not has_source) or any(h in r["source_medium"] for h in PAID_HINTS)]
        by_page: dict[str, dict] = {}
        by_dev: dict[str, dict] = {}
        for r in use:
            for key, store in ((r["landing_page"], by_page), (r["device"], by_dev)):
                if not key:
                    continue
                a = store.setdefault(
                    key, {"sessions": 0.0, "bounce_w": 0.0, "bw": 0.0, "eng_w": 0.0, "add_to_cart": 0.0, "purchases": 0.0, "revenue": 0.0}
                )
                s = r["sessions"] or 0
                a["sessions"] += s
                if r["bounce_rate"] is not None:
                    a["bounce_w"] += r["bounce_rate"] * s
                    a["bw"] += s
                if r["avg_engagement_sec"] is not None:
                    a["eng_w"] += r["avg_engagement_sec"] * s
                a["add_to_cart"] += r["add_to_cart"] or 0
                a["purchases"] += r["purchases"] or 0
                a["revenue"] += r["revenue"] or 0

        def finish(store):
            out = []
            for k, a in store.items():
                out.append(
                    {
                        "key": k, "sessions": a["sessions"], "bounce": div(a["bounce_w"], a["bw"]),
                        "avg_sec": div(a["eng_w"], a["sessions"]), "cvr": div(a["purchases"], a["sessions"]),
                        "atc_rate": div(a["add_to_cart"], a["sessions"]), "purchases": a["purchases"],
                    }
                )
            return sorted(out, key=lambda x: -x["sessions"])

        pages, devices = finish(by_page)[:8], finish(by_dev)
        big = [p for p in pages if p["sessions"] >= 100 and p["bounce"] is not None]
        if len(big) >= 2:
            med = statistics.median(p["bounce"] for p in big)
            bad = max(big, key=lambda p: p["bounce"])
            best = min(big, key=lambda p: p["bounce"])
            sells_worse = bad["cvr"] is None or best["cvr"] is None or bad["cvr"] < best["cvr"]
            if bad["bounce"] >= max(0.6, med * 1.2) and bad["key"] != best["key"] and sells_worse:
                recs.append(
                    make_rec(
                        "F4", 2, "account", "page:" + bad["key"][:80], bad["key"], "fix",
                        _("Landing page {page} loses {bounce} of visitors immediately", page=bad["key"], bounce=pct(bad["bounce"], 0)),
                        _(
                            "{sessions:.0f} sessions in 7 days, bounce {bounce}, conversion {conversion}. "
                            "For comparison {other_page} bounces {other_bounce} and converts {other_conversion}.",
                            sessions=bad["sessions"], bounce=pct(bad["bounce"], 0), conversion=pct(bad["cvr"], 2),
                            other_page=best["key"], other_bounce=pct(best["bounce"], 0), other_conversion=pct(best["cvr"], 2),
                        ),
                        _(
                            "Compare the first screen of the two pages on a phone. Either send the ads to the better page, "
                            "or rebuild the weak page's first screen to match it (headline = the ad's promise, product "
                            "image, price, one button)."
                        ),
                        "medium", evidence={"bounce": bad["bounce"], "median": med},
                    )
                )
        mob = next((d for d in devices if d["key"].startswith("mob")), None)
        desk = next((d for d in devices if d["key"].startswith("desk")), None)
        if mob and desk and mob["sessions"] >= 200 and desk["sessions"] >= 100 and mob["cvr"] is not None and desk["cvr"]:
            if mob["cvr"] < 0.4 * desk["cvr"]:
                recs.append(
                    make_rec(
                        "F4", 2, "account", "device:mobile", _("Mobile experience"), "fix",
                        _("Mobile visitors convert far worse than desktop visitors"),
                        _(
                            "Mobile: {mobile_sessions:.0f} sessions, {mobile_buy} buy. Desktop: {desktop_sessions:.0f} "
                            "sessions, {desktop_buy} buy. Almost all Meta traffic is mobile.",
                            mobile_sessions=mob["sessions"], mobile_buy=pct(mob["cvr"], 2),
                            desktop_sessions=desk["sessions"], desktop_buy=pct(desk["cvr"], 2),
                        ),
                        _(
                            "Walk through the whole purchase on a phone: page speed, button size, sticky add-to-cart, "
                            "keyboard type on checkout fields, wallet payments (Apple Pay / Google Pay)."
                        ),
                        "medium",
                    )
                )

    return {
        "table": table,
        "recs": recs,
        "peers": peers,
        "orders7": orders7,
        "orders14": orders14,
        "checkout_breaker": breaker,
        "pages": pages,
        "devices": devices,
        "cpm_now": now.cpm,
        "cpm_prev": prev.cpm,
        "cpm_peer": peers.get("cpm"),
    }
