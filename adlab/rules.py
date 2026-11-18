"""The rulebook: every recommendation the system can make, with the principle behind it.

A recommendation always has three parts:
  why   - the numbers from this account, today (written by the code that fires the rule)
  how   - the concrete steps in Ads Manager or on the site
  learn - the principle, stated once here so the team reads the same explanation every time

`python -m adlab rulebook` prints this file as a document, so the docs can never drift from the code.
"""
from __future__ import annotations

from dataclasses import dataclass

from .i18n import N_, _


@dataclass(frozen=True)
class Rule:
    id: str
    area: str
    name: str
    learn: str


_RULES = [
    # ---------------- tracking: can we trust the numbers? ----------------
    Rule("T1", N_("Tracking"), N_("Pixel counts more purchases than the store has orders"),
         N_("Meta can only report a purchase if the store produced an order. When Meta shows more purchases than "
         "the store has paid orders, the event is firing more than once (pixel and Conversions API without a "
         "shared event ID, or a thank-you page that fires again on reload). Inflated purchases make every ad "
         "look better than it is, and they teach Meta's delivery system to find the wrong people. "
         "Fix tracking before touching budgets: decisions made on wrong numbers are wrong decisions.")),
    Rule("T2", N_("Tracking"), N_("Pixel misses purchases the store received"),
         N_("If orders that arrived with Meta UTMs outnumber the purchases Meta reports, the pixel is losing "
         "events (ad blockers, consent banners, a checkout hosted on another domain, no Conversions API). "
         "Lost events starve the learning phase: Meta needs about 50 purchases a week per ad set and it can "
         "only count the ones it sees. Server-side events (Conversions API) recover most of the loss.")),
    Rule("T3", N_("Tracking"), N_("Purchase value sent to Meta does not match order value"),
         N_("ROAS is purchase value divided by spend, so a wrong value means a wrong ROAS even when the purchase "
         "count is right. Typical causes: value sent without currency or in another currency, tax and shipping "
         "included on one side only, or a fixed placeholder value.")),
    Rule("T4", N_("Tracking"), N_("A funnel event is missing or out of order"),
         N_("The funnel is a chain: view content → add to cart → initiate checkout → purchase. Each step can only "
         "be smaller than the one before. A step that is zero or larger than its parent means that event is not "
         "installed correctly. Missing steps hide where shoppers drop out, and remove signals Meta uses to learn.")),
    Rule("T5", N_("Tracking"), N_("Many clicks never become landing page views"),
         N_("A link click is counted when someone taps the ad; a landing page view is counted when the page (and the "
         "pixel) has loaded. A large gap means people leave before the page appears: usually a slow page on mobile, "
         "sometimes accidental clicks from low-quality placements. You pay for every click, so this is money lost "
         "before the shopper has seen anything.")),
    Rule("T6", N_("Tracking"), N_("Orders cannot be traced back to ads"),
         N_("Meta's own numbers are one opinion about which ad caused a sale. UTM parameters on every ad give a second, "
         "independent record inside WooCommerce: this order came from this ad. With both, we can see refunds and "
         "real revenue per ad, and catch tracking problems. Without them we are trusting a single source.")),
    Rule("T7", N_("Tracking"), N_("Ad sets use different attribution settings"),
         N_("An ad set on '7-day click, 1-day view' counts more purchases than one on '1-day click' for the same "
         "real result. Comparing them is comparing different rulers. Keep one attribution setting per account.")),
    Rule("T0", N_("Tracking"), N_("No order data to check the pixel against"),
         N_("Until the store's orders are uploaded, the only purchase count we have is Meta's own. That is enough to "
         "start, not enough to trust for scaling. The orders export is what turns 'Meta says' into 'we know'.")),

    # ---------------- learning phase and structure ----------------
    Rule("L1", N_("Structure"), N_("Budget is spread over too many ad sets"),
         N_("Meta's delivery system learns per ad set, and it needs roughly 50 purchases in 7 days in one ad set to "
         "leave the learning phase. Splitting a small budget across many ad sets gives each one a trickle of "
         "purchases, so none of them ever learns. Fewer, better-funded ad sets stabilise faster. The number of ad "
         "sets you can afford is: (daily budget × 7) ÷ (50 × cost per purchase).")),
    Rule("L2", N_("Structure"), N_("Hands off: this ad set was edited recently"),
         N_("Every significant edit (a large budget change, a new ad, a targeting change, pausing for a week) sends an "
         "ad set back into learning, where results are less stable and cost more. The most common beginner "
         "mistake is reacting to one or two days of noise with an edit, which creates the instability they were "
         "reacting to. After an edit, wait a few days unless the ad set is clearly burning money.")),
    Rule("L3", N_("Structure"), N_("Ad set is funded below one purchase a day"),
         N_("An ad set whose daily budget is below the cost of one purchase cannot produce a purchase on most days. "
         "It will stay in 'learning limited' forever and its results will be pure noise. Either fund it properly "
         "or merge it into a stronger ad set.")),
    Rule("L4", N_("Structure"), N_("What this budget can and cannot achieve"),
         N_("The budget needed for ONE ad set to leave learning is about 50 × cost per purchase ÷ 7 per day. If the "
         "cap is below that, the account can still be profitable, but it will run in 'learning limited' and should "
         "be judged on the steadiness of its cost per purchase, with all budget concentrated in one ad set.")),

    # ---------------- budget ----------------
    Rule("B0", N_("Budget"), N_("Configured budgets exceed the campaign cap"),
         N_("The cap is the owner's limit on risk. Staying inside it is the one rule that does not depend on performance.")),
    Rule("B1", N_("Budget"), N_("Scale a proven winner, one step at a time"),
         N_("We raise a budget only when it is very likely that the true cost per purchase is under target, not when a "
         "couple of lucky days make it look that way. And we raise in steps of about 20%: a large jump restarts "
         "learning and usually raises cost, because the extra money has to reach people who are less likely to buy. "
         "Winners are scaled slowly; that is how they stay winners.")),
    Rule("B2", N_("Budget"), N_("Reduce a likely loser"),
         N_("When the data says an ad set is probably losing money but is not yet conclusive, we lower its budget "
         "instead of pausing: the loss is limited while more evidence arrives.")),
    Rule("B3", N_("Budget"), N_("Stop a clear money-burner"),
         N_("A useful stop-loss: once an ad set has spent about three times the breakeven cost per purchase without "
         "paying for itself, the chance that it is secretly a winner is very small. Stopping it is not a judgment "
         "on the idea, it frees budget for the next test. Deciding the stop-loss BEFORE launching is what keeps "
         "emotion out of it.")),
    Rule("B4", N_("Budget"), N_("Everything is losing: the cause is upstream of the ads"),
         N_("When one ad set loses, question the ad set. When all of them lose, the cause sits before or after the "
         "ads: tracking, page speed, the product page, the checkout, the offer or the price. Swapping ads in that "
         "situation burns budget on tests that cannot succeed. Keep one ad set alive at a low budget so the pixel "
         "keeps collecting data and you can see whether a fix works, and put the effort where the leak is.")),
    Rule("B5", N_("Budget"), N_("The cap is holding back a profitable campaign"),
         N_("When a campaign keeps beating target and its budget is already at the cap, the limit is the cap, not the "
         "ads. That is a decision for the owner: more budget will buy more sales at a somewhat higher cost per "
         "purchase (the next dollar always buys a little less than the average dollar).")),
    Rule("B6", N_("Budget"), N_("Put freed budget into a new test, not back into the same ads"),
         N_("Budget released by pausing a loser is best used to buy new information: a new creative or angle inside "
         "the strongest ad set. Spending below the cap is also a valid choice: a cap is a ceiling, not a target.")),
    Rule("B7", N_("Budget"), N_("No daily cap is set for this campaign"),
         N_("Without a cap from the owner the system will never recommend an increase. It can still say what to cut.")),
    Rule("B8", N_("Budget"), N_("Lifetime budget cannot be checked against a daily cap"),
         N_("A lifetime budget lets Meta spend unevenly across days, so a daily limit cannot be verified. "
         "Daily budgets keep spend predictable and comparable.")),
    Rule("B9", N_("Budget"), N_("Actual spend went above the daily cap"),
         N_("Meta treats a daily budget as an average: it may spend noticeably more on a good day and less on another, "
         "balancing over the week. If the cap must never be crossed on any single day, set the budget in Ads "
         "Manager below the cap to leave room for that.")),
    Rule("B10", N_("Budget"), N_("Where extra budget stops paying for itself"),
         N_("Average ROAS tells you whether the campaign as a whole makes money. Marginal ROAS tells you whether the "
         "NEXT dollar does. As spend rises, each extra dollar buys fewer purchases; the best budget is where the "
         "next dollar just breaks even, which is always lower than the budget where average ROAS hits breakeven.")),

    # ---------------- creative ----------------
    Rule("C1", N_("Creative"), N_("Creative fatigue: the same people have seen it too often"),
         N_("Every ad wears out. The sign is a click-through rate that keeps falling from its own peak while cost "
         "rises. The fix is a fresh version of what worked (new first three seconds, new opening line, same proven "
         "message), prepared BEFORE the old one dies, and added as a new ad rather than by editing the old one.")),
    Rule("C2", N_("Creative"), N_("The first three seconds are not stopping the scroll"),
         N_("Hook rate (3-second plays ÷ impressions) measures whether people stop for the video. If they do not "
         "stop, nothing after second three matters. Change the opening: movement, a close-up of texture, a "
         "surprising claim about the ingredient, a face. Keep the body of the video.")),
    Rule("C3", N_("Creative"), N_("Lots of clicks, few sales: the ad promises something the page does not deliver"),
         N_("A high click rate with a low purchase rate usually means curiosity, not intent: the ad attracts people "
         "who are not shoppers, or the landing page does not continue the story the ad started. Match the first "
         "screen of the page to the ad's promise, or make the ad more specific about what is being sold and its price.")),
    Rule("C4", N_("Creative"), N_("Few clicks, but the clickers buy: a strong message with a weak wrapper"),
         N_("This ad filters well: the people who respond are real buyers. It needs a wider door, not a new message. "
         "Test a stronger thumbnail or opening on the same content.")),
    Rule("C5", N_("Creative"), N_("Pause an ad that has spent enough to prove it does not sell"),
         N_("Inside an ad set the budget flows to whichever ads Meta predicts will perform. An ad that has spent well "
         "past the breakeven cost per purchase with no sale is taking that budget from its siblings.")),
    Rule("C6", N_("Creative"), N_("The test pipeline is thin"),
         N_("Creative is the biggest lever a media buyer controls, and winners are found by volume: most new ads "
         "fail, so a steady flow of tests is what guarantees there is always a next winner when the current one "
         "fatigues. A simple rhythm: every week, two or three new variations of the current best ad.")),
    Rule("C7", N_("Creative"), N_("Ad copy uses wording that risks rejection"),
         N_("A rejected ad costs days; a restricted account costs everything, and both reset learning. For skincare, "
         "describe how skin looks and feels rather than promising to treat a condition, and never tell the reader "
         "what is wrong with their skin.")),
    Rule("C8", N_("Creative"), N_("Ads cannot be matched to creatives"),
         N_("The ad name is the only thing that links a row of numbers to the picture or video behind it. A shared "
         "naming convention costs ten seconds per ad and makes every later question answerable.")),
    Rule("C9", N_("Creative"), N_("Another site found something that works: test it here"),
         N_("Five buyers testing separately is five times the learning speed, but only if results are shared. A "
         "format or angle that wins on several sites is the cheapest test available to the others.")),

    # ---------------- funnel / site ----------------
    Rule("F1", N_("Funnel"), N_("The biggest leak in the funnel"),
         N_("Cost per purchase is the product of a chain: cost per click ÷ (landing rate × add-to-cart rate × "
         "checkout rate × purchase rate). Improving the weakest link lifts the whole result, and it is usually "
         "cheaper to fix the page than to find a better ad. Compare each step with the other sites and with the "
         "site's own past to find which link is weak.")),
    Rule("F2", N_("Funnel"), N_("Many orders fail or are abandoned at payment"),
         N_("A shopper who reaches payment has already decided to buy. Losing them there is the most expensive leak "
         "of all, because all the ad spend has already been paid. Check that the payment methods buyers expect are "
         "offered, that no cost appears for the first time at the last step, and that the gateway is not declining cards.")),
    Rule("F3", N_("Funnel"), N_("Refunds are eating the revenue"),
         N_("ROAS in Ads Manager is counted at the moment of purchase and never sees refunds. Real profitability is "
         "revenue after refunds. A rising refund rate often traces back to an ad that over-promises.")),
    Rule("F4", N_("Funnel"), N_("A landing page loses visitors before they engage"),
         N_("The same ad sent to two pages can give very different results. Pages with a high bounce and short "
         "engagement are failing in the first screen: slow loading, a headline that does not match the ad, or no "
         "clear next step.")),

    # ---------------- data hygiene ----------------
    Rule("D1", N_("Data"), N_("Data is missing or out of date"),
         N_("A recommendation is only as fresh as the data under it. Meta also revises recent days as late purchases "
         "are attributed, which is why each upload covers the last 7 days rather than only yesterday.")),
    Rule("D2", N_("Data"), N_("Profit margin is an assumption"),
         N_("Breakeven ROAS is 1 ÷ gross margin. Every scale, hold and stop decision is measured against it, so an "
         "assumed margin means assumed decisions. One real number per site fixes this.")),
]

RULES: dict[str, Rule] = {r.id: r for r in _RULES}

# Order in which recommendations of equal priority are listed: trust the numbers first, stop the
# bleeding second, then structure, funnel, budget moves, creative, and housekeeping last.
DISPLAY_ORDER = [
    "T1", "T2", "T3", "T4", "T5", "T6", "T7", "T0", "B0", "B4", "B3", "L1", "F2", "F1", "B2", "B1", "L2", "L3",
    "C7", "C5", "C1", "C3", "C2", "C4", "C6", "F3", "F4", "B5", "B6", "B8", "B9", "B7", "L4", "B10", "C9", "C8",
    "D1", "D2",
]
assert set(DISPLAY_ORDER) == set(RULES), "every rule needs a place in DISPLAY_ORDER"


def learn(rule_id: str) -> str:
    return _(RULES[rule_id].learn)


def name(rule_id: str) -> str:
    return _(RULES[rule_id].name)


def area(rule_id: str) -> str:
    return _(RULES[rule_id].area)


def rulebook_markdown() -> str:
    out = ["# Rulebook", "",
           "Generated from `adlab/rules.py` by `python -m adlab rulebook`. Thresholds live in `config/settings.toml`.", ""]
    area = None
    for r in _RULES:
        if r.area != area:
            area = r.area
            out += [f"## {area}", ""]
        out += [f"### {r.id} · {r.name}", "", r.learn, ""]
    return "\n".join(out)
