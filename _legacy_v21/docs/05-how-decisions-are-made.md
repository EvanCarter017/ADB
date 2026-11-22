# How decisions are made

Every recommendation in a brief is produced by a rule you can read (`docs/06-rulebook.md`), from
numbers you can check (`reports/<date>/<buyer>.facts.json`), against thresholds you can change
(`config/settings.toml`). This page explains the reasoning behind the rules.

## 1. The yardstick: breakeven and target

```
breakeven ROAS            = 1 ÷ gross margin                 (60% margin → 1.67)
target ROAS               = breakeven ROAS × buffer          (buffer 1.25 → 2.08)
breakeven cost/purchase   = average order value × gross margin
target cost/purchase      = average order value ÷ target ROAS
```

Gross margin is what is left of revenue after product cost, shipping and payment fees, before ad
spend. It is set per site in `config/buyers.toml`. Until it is set, 60% is assumed and every brief says so.
Average order value comes from the store's own orders (last 14 days) once there are at least ten.

Below breakeven, each sale loses money. Between breakeven and target, the site makes a little.
Above target, there is room to grow.

## 2. Three ROAS figures

| Figure | What it counts | Bias |
|---|---|---|
| Meta ROAS | Everything Meta attributes to the ads, including people who only saw an ad | Generous |
| UTM ROAS | Store orders that arrived through an ad click | Strict |
| Blended ROAS | All store revenue ÷ ad spend | Includes sales the ads did not cause |

The true effect of the ads lies between the strict and the generous figure. Ad-level decisions use
Meta's numbers (only Meta has them per ad), which is exactly why the tracking checks must pass first.

## 3. "Do we know enough to act?"

A new ad set that has spent $40 and sold once has a cost per purchase of $40. One that has spent $800
and sold twenty times also has $40. They are not the same situation: the first number could easily
be luck, the second could not.

For each ad set the system computes **the probability that its true cost per purchase is at or below
a threshold**, given how much it has spent and sold.

- Purchases are modelled as arriving at an unknown rate per dollar (a Poisson process).
- Before any data, the system assumes the ad set is like the account average, with the weight of a
  single purchase. This pulls tiny samples toward the average and fades as data arrives.
- After observing spend and purchases, the uncertainty about the rate is a Gamma distribution, and
  the probability is read off it. (`adlab/stats.py`, `prob_cpa_at_most`.)

Decisions, from the last 7 days of each ad set:

| Verdict | Condition (defaults) | Action |
|---|---|---|
| Stop | Spent ≥ 3× breakeven cost/purchase AND under 5% chance of being at breakeven | Pause. Exception: if it was profitable the week before, lower it (−25%) and look for what changed first |
| Lower | Spent ≥ 2× breakeven cost/purchase AND under 20% chance, AND at least 3 days old | −25% |
| Raise | ≥ 5 purchases AND over 80% chance of beating TARGET, AND last 3 days not below breakeven | +20% |
| Hold | Anything else | No change |

"Hold" is the most common verdict, by design. With small budgets most ad sets, most days, have not
yet shown enough to justify an edit, and every edit has a cost (section 5).

Overrides:

- **Tracking red, or store orders not uploaded → nothing is raised.** Unchecked numbers are not scaled.
- **Pixel missing purchases (T2 red) → nothing is lowered or stopped either**: the true result is better than shown.
- **No cap → nothing is raised.**
- **Lifetime budget → nothing is raised**: it cannot be planned per day.
- **Budget changed within 3 days → hands off**, unless it has hit the stop rule. This includes the
  plan's own raises: after a raise, the next one comes no sooner than three days later.
- **A metric missing from the export is unknown, not zero.** No verdict is given on a column that was not exported.

## 4. The budget plan and the cap

The owner sets a daily cap per campaign (`config/budgets.csv`, or `python -m adlab cap …`).

- Caps are read for **today**, the day the plan is applied, so a cap set this morning governs this
  morning's plan even though the data is yesterday's.
- Every ad set that is switched on with a daily budget counts toward the total, including one that
  did not spend in the last two days.
- The proposed budgets of a campaign **never sum to more than its cap**. If the winners' raises do
  not fit, the raises are shrunk. If what is configured today is already above the cap, the plan
  trims it and says so first.
- **A cap is a ceiling, not a target.** When nothing has earned the money, the plan spends less.
- Budget freed by pausing is not handed to the remaining ad sets automatically. It is either left
  unspent or used for one new creative test.
- Meta treats a daily budget as an average and can overspend on a single day. The brief flags days
  that went more than 10% over the cap.

A campaign is planned in one of three modes:

| Mode | When | Plan |
|---|---|---|
| Normal | The budget can feed the ad sets it has | Each ad set on its own evidence |
| Consolidate | More ad sets than the budget can feed (see the playbook), and the site is not yet consistent | Merge into the strongest ad set(s); reduce the total if the group is below breakeven |
| Upstream | Every live ad set is a clear loser | Keep one alive, stop the rest, and fix tracking / page / checkout: the ads are not the cause |

## 5. Why changes are small and rare

A significant edit sends an ad set back into learning, where results are more expensive and less
stable. So: budget steps of about 20%, three days of hands off after an edit, new creatives in
batches. The planner prefers one deliberate restructure (consolidation) over many small edits.

## 6. Is it stable, or is it luck?

Daily purchases bounce around even when nothing changes. The brief reports the swing as a multiple of
what chance alone would produce (observed scatter of daily purchases around "spend ÷ overall cost per
purchase", divided by the scatter a constant cost would give). About 1× is pure luck. Above 2×,
something real is moving results: an edit, a fatigued ad, a tracking fault, a page change.

## 7. Creatives: two questions, not one

| | Clickers buy | Clickers do not buy |
|---|---|---|
| **Earns clicks** | Winner: make variations | Promise and page do not match: fix the page or make the ad more specific |
| **Does not earn clicks** | Strong message, weak wrapper: new opening or thumbnail | Retire |

Each ad is placed in this grid against the account's own medians, and only once it has enough
impressions (1,000) and clicks (30) for the rates to mean something. Fatigue is flagged when the last
3 days' click rate is at least 30% below the 10 days before, and the gap is too large to be chance.

## 8. The funnel as a chain

```
cost per purchase = cost per click ÷ (landing rate × add-to-cart rate × checkout rate × purchase rate)
```

Each rate is compared with the site's previous week and with the median of the other sites. The step
furthest below its reference is named, with what cost per purchase would be if that one step were at
the reference level. This is usually the cheapest improvement available, and it is why five sites in
one database are worth more than five separate spreadsheets.

## 9. Where extra budget stops paying

Average ROAS says whether a campaign makes money. Marginal ROAS says whether the next dollar does.
Once a site is consistent and has enough days with different spend levels, the system fits a simple
curve (purchases = a × spend^b) and estimates the spend at which the next dollar just breaks even.
It is labelled as a direction to test, not a forecast, because past budgets were raised when results
were good, which flatters the curve.

## 10. The feedback loop

Every recommendation is stored. Seven days later the system looks at what happened to that ad set,
whether or not the advice was followed (`python -m adlab rec list --reviewed`). Rules that are often
wrong get their thresholds changed in `config/settings.toml`; that file's history is the record of
what the team has learned about its own accounts.

## What the system does not know

- **Why** an ad works. It sees numbers; Claude's review of the actual creative adds the reading.
- Anything outside the uploads: stock problems, a competitor's sale, a site outage. Put these in the daily note.
- Causes. A before/after comparison shows what happened next, not what would have happened otherwise.
- Meta's future behaviour. Thresholds such as "50 purchases a week" and "20% steps" are Meta's
  published guidance and common practice; they are starting points to be checked against your own review log.
