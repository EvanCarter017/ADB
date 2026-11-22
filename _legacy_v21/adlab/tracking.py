"""Pixel and tracking health: can today's numbers be trusted?

Every check compares two things that must agree if tracking works (Meta's count vs the store's
orders, one funnel step vs the next). The result gates the budget planner: when tracking is
broken, nothing is scaled.
"""
from __future__ import annotations

from . import metrics, util
from .i18n import _
from .util import div, money, pct

UTM_TEMPLATE = "utm_source=facebook&utm_medium=paid&utm_campaign={{campaign.id}}&utm_term={{adset.id}}&utm_content={{ad.id}}"
_ORDER = {"ok": 0, "info": 0, "warn": 1, "fail": 2}


def _present(con, buyer_id, start, end, column) -> bool:
    r = con.execute(
        f"SELECT COUNT({column}) n FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ?", (buyer_id, start, end)
    ).fetchone()
    return (r["n"] or 0) > 0


def _utm_fix() -> str:
    """How to tag the ads, for the two checks that end in the same instruction."""
    return _("Paste this into the 'URL parameters' box (Tracking section) of every ad: `{parameters}`. "
             "Do all ads in one sitting, together with any other edit planned for today.", parameters=UTM_TEMPLATE)


def check(cfg, con, buyer, as_of: str, cur: str = "$") -> dict:
    t = cfg.settings["tracking"]
    start = util.shift(as_of, -6)
    a = metrics.account(con, buyer.id, start, as_of)
    checks: list[dict] = []
    priority_override: dict[str, int] = {}

    def add(rule, level, title, detail, fix=""):
        checks.append({"rule": rule, "level": level, "title": title, "detail": detail, "fix": fix,
                       "priority": priority_override.get(rule)})

    facts: dict = {"window": [start, as_of], "meta_purchases": a.purchases}

    # ---- Meta vs the store ---------------------------------------------------
    # Coverage, not "last order date": a store with no orders on the newest days is still covered for
    # those days, and that is exactly when an over-counting pixel shows.
    o_first, o_last = metrics.orders_coverage(con, buyer.id)
    if a.impressions > 0 and not a.has("purchases"):
        add("T0", "warn", _("The Meta export has no Purchases column"),
            _("Without it there is no purchase count to judge ads on or to check against the store."),
            _("Add 'Purchases' and 'Purchases conversion value' to the saved export (docs/02-daily-upload-guide.md)."))
    elif not o_first:
        add("T0", "warn", _("No store orders uploaded yet"),
            _("Meta's purchase count cannot be verified against the store."),
            _("Upload the WooCommerce orders export (docs/02-daily-upload-guide.md)."))
    else:
        w_start = max(start, o_first)
        w_end = min(as_of, o_last)
        overlap = util.days_between(w_start, w_end) + 1
        if overlap < 3:
            add("T0", "warn", _("Store orders do not cover the last 7 days"),
                _("Order exports on file cover {first} → {last}; ad data is being judged up to {date}.",
                  first=o_first, last=o_last, date=as_of),
                _("Upload a fresh orders export covering the last 7 days."))
        else:
            aw = metrics.account(con, buyer.id, w_start, w_end)
            o = metrics.orders(con, buyer.id, w_start, w_end, cfg.s("orders", "failed_statuses"))
            facts.update(store_paid=o["paid"], store_meta_orders=o["meta_orders"], compare_window=[w_start, w_end],
                         meta_purchases_cmp=aw.purchases, store_net=o["net"])
            # T1 over-count
            if aw.purchases > o["paid"] * t["over_count_ratio"] and aw.purchases - o["paid"] >= 3:
                if o["paid"]:
                    detail = _("Meta reports {purchases:.0f} purchases for {start} → {end}; the store has only "
                               "{paid:.0f} paid orders from ALL sources ({ratio:.2f}× when it can never exceed 1×).",
                               purchases=aw.purchases, start=w_start, end=w_end, paid=o["paid"],
                               ratio=aw.purchases / o["paid"])
                else:
                    detail = _("Meta reports {purchases:.0f} purchases for {start} → {end}; the store has no paid order "
                               "at all in that period.", purchases=aw.purchases, start=w_start, end=w_end)
                add("T1", "fail", _("Pixel is over-counting purchases"), detail,
                    _("In Events Manager → Test events, place one test order and count how many Purchase events arrive. "
                      "If two: give the pixel and the Conversions API the same event_id so they de-duplicate, and make "
                      "sure the thank-you page fires Purchase once per order, not on every reload."))
            elif o["meta_orders"] >= 10 and aw.purchases > 1.8 * o["meta_orders"]:
                add("T1", "warn", _("Meta claims far more purchases than arrived through ad clicks"),
                    _("Meta reports {purchases:.0f} purchases for {start} → {end}; {orders:.0f} paid orders carry Meta "
                      "UTMs ({ratio:.1f}×). Some gap is normal (people who saw an ad and bought "
                      "later without clicking), but nearly double usually means duplicate Purchase events.",
                      purchases=aw.purchases, start=w_start, end=w_end, orders=o["meta_orders"],
                      ratio=aw.purchases / o["meta_orders"]),
                    _("Place one test order and watch Events Manager → Test events: exactly one Purchase should arrive. "
                      "Also compare the '1-day view' share in Ads Manager's attribution comparison."))
            else:
                add("T1", "ok", _("Purchase count is plausible"),
                    _("Meta {purchases:.0f} vs store {paid:.0f} paid orders (all sources) for {start} → {end}.",
                      purchases=aw.purchases, paid=o["paid"], start=w_start, end=w_end))
            # T2 under-count (needs UTM-attributed orders)
            if o["meta_orders"] >= 5:
                r = div(aw.purchases, o["meta_orders"])
                if r is not None and r < t["under_count_ratio"]:
                    add("T2", "fail" if r < 0.5 else "warn", _("Pixel is missing purchases"),
                        _("{orders:.0f} paid orders arrived with Meta UTMs in {start} → {end}, but Meta reports only "
                          "{purchases:.0f} purchases ({share:.0%}).",
                          orders=o["meta_orders"], start=w_start, end=w_end, purchases=aw.purchases, share=r),
                        _("Enable the Conversions API (server-side events) in the WooCommerce Meta integration, check "
                          "that the Purchase event fires on the order-received page for every payment method, and "
                          "check the consent banner is not blocking the pixel by default."))
                else:
                    add("T2", "ok", _("Pixel sees the orders that came from Meta"),
                        _("Meta {purchases:.0f} vs {orders:.0f} UTM-attributed paid orders.",
                          purchases=aw.purchases, orders=o["meta_orders"]))
            # T3 value
            if o["paid"] >= 5 and aw.purchases >= 5 and aw.aov and o["aov"]:
                r = aw.aov / o["aov"]
                if r < t["value_ratio_low"] or r > t["value_ratio_high"]:
                    add("T3", "warn", _("Purchase value does not match order value"),
                        _("Average value Meta receives per purchase is {meta_value}; average paid order in the "
                          "store is {store_value} ({ratio:.2f}×).",
                          meta_value=money(aw.aov, cur), store_value=money(o["aov"], cur), ratio=r),
                        _("Check the value and currency parameters of the Purchase event: send the order total in the "
                          "account currency, and decide once whether tax and shipping are included."))
                else:
                    add("T3", "ok", _("Purchase value matches order value"),
                        _("Meta {meta_value} vs store {store_value} per order.",
                          meta_value=money(aw.aov, cur), store_value=money(o["aov"], cur)))
            # T6 UTM coverage
            if o["paid"] >= 5:
                cov = div(o["attributed"], o["paid"])
                if cov is not None and cov < t["utm_coverage_min"]:
                    add("T6", "warn", _("Most orders carry no traffic source"),
                        _("Only {share} of paid orders have attribution data.", share=pct(cov, 0)),
                        _("Make sure WooCommerce order attribution is switched on (WooCommerce → Settings → Advanced → "
                          "Features) and that the orders export includes the attribution / UTM fields."))
                elif aw.purchases >= 3 and o["meta_orders"] == 0:
                    add("T6", "warn", _("No order carries Meta UTM parameters"),
                        _("Meta reports {purchases:.0f} purchases for {start} → {end}, but not one store order is tagged "
                          "as coming from a paid Meta ad. The ads have no URL parameters, so the store cannot say which "
                          "ad sold what.", purchases=aw.purchases, start=w_start, end=w_end),
                        _utm_fix())
                elif o["meta_orders"] >= 3 and (div(o["meta_with_ad"], o["meta_orders"]) or 0) < t["utm_coverage_min"]:
                    add("T6", "warn", _("Meta orders cannot be tied to a specific ad"),
                        _("{orders:.0f} paid orders came from Meta, but only {with_ad:.0f} carry an ad ID.",
                          orders=o["meta_orders"], with_ad=o["meta_with_ad"]),
                        _utm_fix())
                else:
                    add("T6", "ok", _("Orders can be traced back to ads"),
                        _("{share} of paid orders have a source; {with_ad:.0f} of {orders:.0f} Meta orders carry an ad ID.",
                          share=pct(cov, 0), with_ad=o["meta_with_ad"], orders=o["meta_orders"]))

    # ---- funnel event sanity (Meta's own events) -------------------------------
    has = {c: _present(con, buyer.id, start, as_of, c) for c in ("lpv", "view_content", "atc", "ic", "link_clicks")}
    problems = []
    if has["view_content"] and a.lpv >= 100 and a.view_content == 0:
        problems.append(_("ViewContent has not fired once in 7 days although the landing page had {views:.0f} views",
                          views=a.lpv))
    if has["atc"] and a.purchases >= 3 and a.atc == 0:
        problems.append(_("AddToCart is zero although there were {purchases:.0f} purchases", purchases=a.purchases))
    if has["ic"] and a.purchases >= 3 and a.ic == 0:
        problems.append(_("InitiateCheckout is zero although there were {purchases:.0f} purchases", purchases=a.purchases))
    elif has["ic"] and a.purchases >= 5 and a.purchases > a.ic * 1.05:
        problems.append(_("more purchases ({purchases:.0f}) than checkouts started ({checkouts:.0f})",
                          purchases=a.purchases, checkouts=a.ic))
    if has["atc"] and has["ic"] and a.ic >= 10 and a.ic > a.atc * 1.5 and a.atc > 0:
        problems.append(_("more checkouts started ({checkouts:.0f}) than adds to cart ({carts:.0f})",
                          checkouts=a.ic, carts=a.atc))
    if problems:
        # each problem is a clause of its own; the separator and the full stop belong to the language too
        add("T4", "warn", _("Funnel events are missing or out of order"), _("; ").join(problems) + _("."),
            _("Open Events Manager → Test events, walk through the site as a shopper (product page → add to cart → "
              "checkout → order) and confirm each event appears once, in that order."))
    elif any(has[c] for c in ("view_content", "atc", "ic")) and a.impressions > 0:
        add("T4", "ok", _("Funnel events fire in a sensible order"),
            _("content views {views:.0f} → carts {carts:.0f} → checkouts {checkouts:.0f} → purchases {purchases:.0f} "
              "(7 days).", views=a.view_content, carts=a.atc, checkouts=a.ic, purchases=a.purchases))

    # T5 landing-page-view rate
    if has["lpv"] and has["link_clicks"] and a.link_clicks >= 100:
        r = a.lpv_rate or 0
        if r < t["lpv_rate_min"]:
            if r < 0.5:
                priority_override["T5"] = 1
            add("T5", "warn", _("Many clicks never reach the page"),
                _("Only {share} of link clicks became landing page views ({views:.0f} of {clicks:.0f}). "
                  "About {wasted} of the last 7 days' spend paid for clicks that saw nothing.",
                  share=pct(r, 0), views=a.lpv, clicks=a.link_clicks, wasted=money(a.spend * (1 - r), cur)),
                _("Test the landing page on a phone over mobile data (PageSpeed Insights). Compress images, remove "
                  "heavy apps/scripts above the fold, and check placements: a very low rate on one placement points to "
                  "accidental clicks there."))
        elif r > 1.2:
            add("T5", "warn", _("More landing page views than clicks"),
                _("{views:.0f} landing page views from {clicks:.0f} link clicks.", views=a.lpv, clicks=a.link_clicks),
                _("PageView is probably firing twice (two copies of the pixel on the site). "
                  "Check with the Meta Pixel Helper."))
        else:
            add("T5", "ok", _("Clicks are reaching the page"),
                _("{share} of link clicks became landing page views.", share=pct(r, 0)))

    # T7 attribution settings
    attrs = metrics.latest_attrs(con, buyer.id, "adset", util.shift(as_of, 1))
    recent = {r["k"] for r in con.execute(
        "SELECT DISTINCT adset_id k FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ? AND spend>0",
        (buyer.id, start, as_of))}
    settings = {a_["attribution"] for k, a_ in attrs.items() if k in recent and a_.get("attribution")}
    if len(settings) > 1:
        # the settings themselves are Meta's own wording from the export and stay as they were typed
        add("T7", "warn", _("Ad sets use different attribution settings"),
            _("In use: {settings}.", settings=_("; ").join(sorted(settings))),
            _("Use one attribution setting for all ad sets (the default 7-day click, 1-day view is fine) so their "
              "numbers are comparable."))

    worst = max((_ORDER[c["level"]] for c in checks), default=0)
    health = {0: "ok", 1: "warn", 2: "fail"}[worst]
    return {"health": health, "checks": checks, "facts": facts}
