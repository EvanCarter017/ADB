"""Creative analysis: winners, visual fatigue (CTR decay & Frequency > 2.3), and hot-reloaded Peptides copy compliance."""
from __future__ import annotations

import re
import statistics

from . import config, metrics, naming, stats, util
from .i18n import N_, _
from .planner import make_rec
from .util import div, money, pct

LABELS = {
    "winner": N_("Winner"),
    "clickbait": N_("Clicks, no sales"),
    "gem": N_("Few clicks, strong buyers"),
    "dud": N_("Weak on both"),
    "average": N_("Average"),
    "early": N_("Too early to judge"),
}


def _sentences(first: str, *more: str) -> str:
    out = first
    for sentence in more:
        out = _("{text} {sentence}", text=out, sentence=sentence)
    return out


def lint_copy(text: str, compliance: list[dict]) -> list[dict]:
    """Scan ad copy against compliance rules."""
    hits = []
    for rule in compliance:
        for pat in rule.get("patterns", []):
            try:
                m = re.search(pat, text or "", re.I)
            except re.error:
                m = re.search(re.escape(str(pat)), text or "", re.I)
            if m:
                hits.append(
                    {
                        "id": rule["id"],
                        "severity": rule.get("severity", "medium"),
                        "match": m.group(0),
                        "why": _(rule["why"]) if rule.get("why") else "",
                        "suggest": _(rule["suggest"]) if rule.get("suggest") else "",
                    }
                )
                break
    return hits


def _median(values):
    vals = [v for v in values if v is not None]
    return statistics.median(vals) if vals else None


def analyze(cfg, con, buyer, as_of: str, econ: dict, plan: dict, cur: str = "$") -> dict:
    cr, ev = cfg.settings["creative"], cfg.settings["evidence"]
    w7, w3 = util.shift(as_of, -6), util.shift(as_of, -2)
    ads7 = metrics.agg(con, buyer.id, w7, as_of, "ad")
    ads3 = metrics.agg(con, buyer.id, w3, as_of, "ad")
    ads2 = metrics.agg(con, buyer.id, util.shift(as_of, -1), as_of, "ad")
    acc7 = metrics.account(con, buyer.id, w7, as_of)
    first = metrics.first_seen(con, buyer.id, "ad")
    at_ad = metrics.latest_attrs(con, buyer.id, "ad", util.shift(as_of, 1))
    assets = {}
    for r in con.execute(
        "SELECT code, filename, path, media_type, phash, compliance_status FROM creative_assets WHERE buyer_id=? AND code IS NOT NULL",
        (buyer.id,),
    ):
        assets.setdefault(r["code"], []).append(dict(r))
    copy = {r["ad_id"]: dict(r) for r in con.execute("SELECT * FROM ad_copy WHERE buyer_id=?", (buyer.id,))}
    order_by_ad = metrics.orders_by(con, buyer.id, w7, as_of, "ad_id")
    paused_adsets = {r["id"] for c in plan["campaigns"] for r in c["rows"] if r["action"] in ("pause", "merge")}
    upstream = any(c.get("mode") == "upstream" for c in plan["campaigns"])
    live_adsets = {r["id"] for c in plan["campaigns"] for r in c["rows"]}
    breaker_active = bool((plan.get("checkout_breaker") or {}).get("active"))

    # Hot-reload compliance rules so runtime updates to compliance_rules.json / compliance.toml apply immediately
    hot_rules, _json_rules = config.load_compliance_bundle(cfg.root)
    rules_in_force = hot_rules or cfg.compliance

    be_cpa = econ.get("be_cpa")
    prior_cpa = acc7.cpa if acc7.purchases >= 5 and acc7.cpa else be_cpa
    min_impr, min_clicks = ev["min_impressions_creative"], ev["min_clicks_cvr"]
    freq_max = float(cr.get("fatigue_frequency_max", 2.3))

    active = {
        k: a
        for k, a in ads2.items()
        if a.spend > 0
        and a.adset_id in live_adsets
        and at_ad.get(k, {}).get("delivery") in (None, "active", "learning", "learning_limited")
    }
    judged = [ads7[k] for k in active if k in ads7 and ads7[k].impressions >= min_impr]
    med_ctr = _median([a.ctr for a in judged])
    med_cvr = _median([a.cvr for a in judged if a.link_clicks >= min_clicks])

    board: list[dict] = []
    recs: list[dict] = []
    pattern = cfg.s("naming", "ad_pattern")
    unnamed, no_file = [], []

    for ad_id in sorted(active, key=lambda k: -ads7[k].spend if k in ads7 else 0):
        a7 = ads7.get(ad_id)
        if a7 is None:
            continue
        a3 = ads3.get(ad_id, metrics.Agg())
        name = a7.ad_name or ad_id
        tags = naming.parse_ad_name(name)
        code = tags.get("code")
        age = util.days_between(first[ad_id], as_of) + 1 if ad_id in first else None
        if not naming.is_compliant(name, pattern):
            unnamed.append(name)
        if code and code not in assets:
            no_file.append(_("{code} ({ad})", code=code, ad=name))

        enough_impr = a7.impressions >= min_impr
        enough_clicks = a7.link_clicks >= min_clicks
        if not enough_impr or not enough_clicks or med_ctr is None or med_cvr is None or not med_cvr:
            cls = "early"
        else:
            hi_ctr, lo_ctr = (a7.ctr or 0) >= med_ctr * 1.2, (a7.ctr or 0) <= med_ctr * 0.8
            hi_cvr, lo_cvr = (a7.cvr or 0) >= med_cvr * 1.2, (a7.cvr or 0) <= med_cvr * 0.6
            if hi_ctr and lo_cvr:
                cls = "clickbait"
            elif lo_ctr and hi_cvr and a7.purchases >= 3:
                cls = "gem"
            elif lo_ctr and lo_cvr:
                cls = "dud"
            elif ((a7.ctr or 0) >= med_ctr and (a7.cvr or 0) >= med_cvr) and a7.purchases >= 3:
                cls = "winner"
            else:
                cls = "average"

        # Fatigue: 10d vs 3d CTR z-test OR narrow-pool frequency > 2.3
        fatigue = None
        if age and age >= cr["fatigue_min_age_days"]:
            series = metrics.daily(con, buyer.id, util.shift(as_of, -12), as_of, "ad", ad_id)
            base, now_ = series[:-3], series[-3:]
            n1, n2 = sum(d["impressions"] for d in base), sum(d["impressions"] for d in now_)
            if n1 >= 3 * min_impr and n2 >= min_impr:
                c1, c2 = sum(d["link_clicks"] for d in base), sum(d["link_clicks"] for d in now_)
                p1, p2 = c1 / n1, c2 / n2
                pooled = (c1 + c2) / (n1 + n2)
                se = (pooled * (1 - pooled) * (1 / n1 + 1 / n2)) ** 0.5
                z = (p1 - p2) / se if se > 0 else 0.0
                if p1 > 0 and 1 - p2 / p1 >= cr["fatigue_ctr_drop"] and z >= 2.5:
                    fatigue = {"base_ctr": p1, "now_ctr": p2, "drop": 1 - p2 / p1, "z": z, "freq": a7.freq}
        if fatigue is None and a7.freq is not None and a7.freq > freq_max and enough_impr and (age or 0) >= 5:
            fatigue = {
                "base_ctr": a7.ctr or 0.0,
                "now_ctr": a3.ctr or a7.ctr or 0.0,
                "drop": max(0.15, 1.0 - ((a3.ctr or a7.ctr or 0.01) / max(a7.ctr or 0.01, 1e-6))),
                "z": 2.6,
                "freq": a7.freq,
            }

        text = " ".join(str(copy.get(ad_id, {}).get(f) or "") for f in ("body", "headline", "description"))
        lint = lint_copy(text, rules_in_force) if text.strip() else []
        o = order_by_ad.get(ad_id)

        board.append(
            {
                "ad_id": ad_id, "name": name, "adset": a7.adset_name, "code": code, "tags": tags, "age_days": age,
                "class": cls, "label": _(LABELS[cls]),
                "spend7": a7.spend, "impressions7": a7.impressions, "freq7": a7.freq, "ctr": a7.ctr, "cpc": a7.cpc, "cvr": a7.cvr,
                "purchases7": a7.purchases, "cpa7": a7.cpa, "roas7": a7.roas, "roas3": a3.roas,
                "hook_rate": a7.hook_rate if a7.is_video else None, "hold_rate": a7.hold_rate if a7.is_video else None,
                "store_orders7": o["orders"] if o else None, "store_net7": o["net"] if o else None,
                "fatigue": fatigue, "lint": lint, "files": [f["path"] for f in assets.get(code, [])] if code else [],
            }
        )

        ad_in = {"ad": name, "adset": a7.adset_name}
        high = [h for h in lint if h["severity"] == "high"]
        if lint:
            recs.append(
                make_rec(
                    "C7", 1 if high else 3, "ad", ad_id, name, "fix", _("'{ad}' in '{adset}': copy wording to change", **ad_in),
                    _("; ").join(_("“{match}” ({rule}: {why})", match=h["match"], rule=h["id"], why=h["why"]) for h in lint),
                    _sentences(
                        *dict.fromkeys(h["suggest"] for h in lint),
                        _("Publish the corrected copy as a new ad so the running one is not reset mid-flight."),
                    ),
                    "medium",
                )
            )

        if a7.adset_id in paused_adsets:
            continue

        if fatigue:
            below = (a3.roas or 0) < econ["be_roas"] and a3.spend > 0
            why = _(
                "Click rate was {before} over the 10 days before and is {now} over the last 3 days "
                "(−{drop:.0%}, too large to be chance), after {days} days running.",
                before=pct(fatigue["base_ctr"], 2), now=pct(fatigue["now_ctr"], 2), drop=fatigue["drop"], days=age,
            )
            if a3.roas is not None and a7.roas is not None:
                why = _sentences(why, _("3-day ROAS {roas3:.2f} vs 7-day {roas7:.2f}.", roas3=a3.roas, roas7=a7.roas))
            recs.append(
                make_rec(
                    "C1", 2, "ad", ad_id, name, "refresh", _("'{ad}' in '{adset}' is wearing out: prepare its replacement", **ad_in),
                    why,
                    _(
                        "It is already below breakeven over the last 3 days, so replace it now: brief 2–3 variations that "
                        "keep the message and change the first three seconds / first line / main image, add them as NEW "
                        "ads in one batch, then pause this one."
                    )
                    if below
                    else _(
                        "Keep it running while it is still profitable, and prepare the replacement now: brief 2–3 variations "
                        "that keep the message and change the first three seconds / first line / main image, add them as "
                        "NEW ads in one batch."
                    ),
                    "medium", evidence=fatigue,
                )
            )
        if a7.is_video and a7.impressions >= min_impr and (a7.hook_rate or 0) < cr["hook_rate_min"]:
            why = _("Only {hook_rate} of impressions watch 3 seconds (aim for {target}+).", hook_rate=pct(a7.hook_rate, 0), target=pct(cr["hook_rate_min"], 0))
            if a7.hold_rate is not None:
                why = _sentences(why, _("Of those who do, {hold_rate} watch to the end or 15 seconds.", hold_rate=pct(a7.hold_rate, 0)))
            recs.append(
                make_rec(
                    "C2", 3, "ad", ad_id, name, "refresh", _("'{ad}' in '{adset}': the opening does not stop the scroll", **ad_in),
                    why,
                    _("Re-cut the first 3 seconds only: start on movement or the product in use, put the key claim on screen as text, and remove any logo intro."),
                    "medium",
                )
            )
        if cls == "clickbait":
            recs.append(
                make_rec(
                    "C3", 2, "ad", ad_id, name, "fix", _("'{ad}' in '{adset}' gets clicks but few sales", **ad_in),
                    _(
                        "Click rate {ctr} (account median {median_ctr}), but only {cvr} of clicks buy "
                        "(median {median_cvr}); {clicks:.0f} clicks, {purchases:.0f} purchases.",
                        ctr=pct(a7.ctr, 2), median_ctr=pct(med_ctr, 2), cvr=pct(a7.cvr, 2), median_cvr=pct(med_cvr, 2),
                        clicks=a7.link_clicks, purchases=a7.purchases,
                    ),
                    _(
                        "Open the ad and its landing page side by side. The page's first screen must repeat the ad's promise "
                        "(same product, same claim, same offer). If they already match, make the ad state the price or who it "
                        "is for, so it stops attracting the merely curious."
                    ),
                    "medium",
                )
            )
        if cls == "gem":
            recs.append(
                make_rec(
                    "C4", 3, "ad", ad_id, name, "test", _("'{ad}' in '{adset}' converts well but few people click", **ad_in),
                    _("Click rate {ctr} (median {median_ctr}), yet {cvr} of clickers buy (median {median_cvr}).", ctr=pct(a7.ctr, 2), median_ctr=pct(med_ctr, 2), cvr=pct(a7.cvr, 2), median_cvr=pct(med_cvr, 2)),
                    _("Keep the message; test a stronger thumbnail, opening line or first frame on a copy of this ad."),
                    "medium",
                )
            )
        if not breaker_active and be_cpa and a7.has("purchases") and a7.purchases == 0 and a7.spend >= ev["spend_multiple_cut"] * be_cpa:
            siblings = [x for k, x in ads7.items() if x.adset_id == a7.adset_id and k != ad_id and x.purchases > 0 and k in active]
            p_b = stats.prob_cpa_at_most(0, a7.spend, be_cpa, prior_cpa)
            if siblings and p_b is not None and p_b <= ev["p_cut"]:
                recs.append(
                    make_rec(
                        "C5", 2, "ad", ad_id, name, "pause", _("Pause ad '{ad}' in '{adset}'", **ad_in),
                        _(
                            "{spend} spent in 7 days ({multiple:.1f}× the breakeven cost per purchase) with no "
                            "purchase, while {selling} other ad(s) in the same ad set are selling.",
                            spend=money(a7.spend, cur), multiple=a7.spend / be_cpa, selling=len(siblings),
                        ),
                        _("Switch this ad off. Its budget flows to the ads that sell. Pausing one ad is a light edit."),
                        "high" if p_b <= 0.05 else "medium", evidence={"p_be": p_b},
                    )
                )

    new_ads = [k for k, d0 in first.items() if util.shift(as_of, -6) <= d0 <= as_of]
    span_first = metrics.data_span(con, buyer.id)[0]
    if active and not upstream and span_first and util.days_between(span_first, as_of) >= 7 and len(new_ads) < cr["min_new_ads_per_week"]:
        best = max((b for b in board if b["class"] in ("winner", "average")), key=lambda b: b["purchases7"], default=None)
        recs.append(
            make_rec(
                "C6", 2, "account", "account", buyer.label, "test", _("Launch new creative tests this week"),
                _(
                    "{started} new ad(s) started in the last 7 days; the working rhythm is at least {rhythm} a week. {live} ad(s) are live.",
                    started=len(new_ads), rhythm=cr["min_new_ads_per_week"], live=len(active),
                ),
                _(
                    "Make 2–3 variations of your best ad ('{ad}'): same message, different opening. Add them together, in the ad set that is already working.",
                    ad=best["name"],
                )
                if best
                else _("Make 2–3 variations of your best ad: same message, different opening. Add them together, in the ad set that is already working."),
                "medium",
            )
        )

    if unnamed or no_file:
        parts = []
        if unnamed:
            parts.append(_("{count} live ad name(s) do not follow the convention (e.g. '{example}')", count=len(unnamed), example=unnamed[0]))
        if no_file:
            files = _(", ").join(no_file[:4])
            parts.append(
                _("{count} creative(s) have no file on record ({files}…)", count=len(no_file), files=files)
                if len(no_file) > 4
                else _("{count} creative(s) have no file on record ({files})", count=len(no_file), files=files)
            )
        recs.append(
            make_rec(
                "C8", 3, "account", "account", buyer.label, "hygiene", _("Name ads by the convention and upload their files"),
                _("; ").join(parts) + _("."),
                _(
                    "Name new ads `CODE_FORMAT_angle_hook_version` (example: C012_VID_ingredient-story_h3_v2) and upload each "
                    "image/video once, with a file name that starts with the same code. Renaming an existing ad is safe: "
                    "a name change is not an edit that restarts learning."
                ),
                "high",
            )
        )

    naming_ok = div(len(active) - len(unnamed), len(active))
    return {
        "board": board,
        "recs": recs,
        "median_ctr": med_ctr,
        "median_cvr": med_cvr,
        "new_ads_7d": len(new_ads),
        "active_ads": len(active),
        "naming_ok": naming_ok,
        "missing_files": no_file,
    }


def tag_table(con, as_of: str, buyer_ids: list[str], min_spend: float = 100.0) -> list[dict]:
    start = util.shift(as_of, -13)
    rows = con.execute(
        "SELECT buyer_id, ad_name, SUM(spend) spend, SUM(impressions) impressions, SUM(link_clicks) link_clicks, "
        "SUM(purchases) purchases, SUM(purchase_value) value FROM ad_daily WHERE date BETWEEN ? AND ? "
        "GROUP BY buyer_id, ad_id",
        (start, as_of),
    ).fetchall()
    acc: dict[tuple, dict] = {}
    for r in rows:
        if r["buyer_id"] not in buyer_ids:
            continue
        tags = naming.parse_ad_name(r["ad_name"])
        for t in ("format", "angle", "hook"):
            if not tags.get(t):
                continue
            k = (t, tags[t])
            a = acc.setdefault(
                k,
                {"type": t, "value": tags[t], "spend": 0.0, "impressions": 0.0, "link_clicks": 0.0, "purchases": 0.0, "value_sum": 0.0, "buyers": set(), "ads": 0},
            )
            a["spend"] += r["spend"] or 0
            a["impressions"] += r["impressions"] or 0
            a["link_clicks"] += r["link_clicks"] or 0
            a["purchases"] += r["purchases"] or 0
            a["value_sum"] += r["value"] or 0
            a["buyers"].add(r["buyer_id"])
            a["ads"] += 1
    out = []
    for a in acc.values():
        if a["spend"] < min_spend:
            continue
        out.append(
            {
                "type": a["type"], "value": a["value"], "spend": a["spend"], "ads": a["ads"],
                "buyers": sorted(a["buyers"]), "ctr": div(a["link_clicks"], a["impressions"]),
                "cvr": div(a["purchases"], a["link_clicks"]), "cpa": div(a["spend"], a["purchases"]),
                "roas": div(a["value_sum"], a["spend"]), "purchases": a["purchases"],
            }
        )
    out.sort(key=lambda x: (x["type"], -(x["roas"] or 0)))
    return out
