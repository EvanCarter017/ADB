# Pixel stabilisation playbook

Goal: take each site from a new pixel to consistent daily sales as fast as its budget allows, and know
at every moment what is holding it back.

"Stabilising the pixel" is two separate jobs. Most wasted weeks come from doing the second before the first.

1. **Trustworthy tracking.** The pixel reports every purchase once, with the right value.
2. **Enough steady signal.** Meta's delivery system receives a regular flow of purchases in one place,
   with few interruptions, so it can learn who buys.

## The stages

One stage per site. The daily brief opens with it; the team summary tracks all five.

| Stage | Name | You are here when… | What to do | What NOT to do |
|---|---|---|---|---|
| 0 | Setup | Tracking checks fail, or under 3 days of data, or no purchase yet | Fix tracking until every check is green | Judge ads, change budgets |
| 1 | Seeding | Under 10 purchases in 14 days, or sales on fewer than 3 of the last 7 days | One campaign, one ad set, 2–4 ads. Fix the page before the ads | Open more ad sets, test audiences, edit daily |
| 2 | Learning | Regular purchases, but not yet on 6 of 7 days (or under 14 days of history) | Concentrate budget, keep it steady, add creatives in batches | React to single days |
| 3 | Stabilising | Sales on 6+ of 7 days; cost still swings or is below breakeven | Remove causes of swings: fatigue, fragmentation, funnel leaks. One change at a time | Scale |
| 4 | Consistent sales | Sales on 13+ of 14 days, swings no bigger than luck, at or above breakeven | Protect it. Small budget steps. Keep a creative pipeline | Restructure what works |
| 5 | Scaling | Stage 4, plus 14-day ROAS above target and about 50 purchases a week | Find where the next dollar stops paying | Double budgets |

Thresholds are in `[stage]` of `config/settings.toml`.

## Job 1: trustworthy tracking (stage 0)

The system runs these checks every day. A red check blocks every budget increase for that site, and
so does a missing orders export: numbers that have not been checked against the store are not scaled.

| Check | Compares | Red or amber means |
|---|---|---|
| T1 Over-count | Meta purchases vs ALL paid store orders | Purchase fires more than once (pixel + Conversions API without a shared event ID; thank-you page reload) |
| T2 Under-count | Meta purchases vs store orders that carry Meta UTMs | Events are being lost (blockers, consent banner, off-site checkout, no Conversions API) |
| T3 Value | Average value Meta receives vs average order in the store | Wrong currency, tax/shipping mismatch, placeholder value |
| T4 Funnel order | View content → add to cart → checkout → purchase | An event is missing or duplicated |
| T5 Landing rate | Landing page views ÷ link clicks | Slow page, or accidental clicks |
| T6 Traceability | Share of orders with a source and an ad ID | Order attribution off, or ads without URL parameters |
| T7 Attribution | Attribution setting across ad sets | Ad sets are being measured with different rulers |

Setup checklist for a new site, in order:

1. One pixel on the site, installed once (Meta Pixel Helper shows exactly one).
2. Conversions API enabled in the WooCommerce Meta integration, with deduplication (same event ID from
   browser and server).
3. In Events Manager → Test events, walk through as a shopper: ViewContent → AddToCart →
   InitiateCheckout → Purchase. Each appears once, in order, and Purchase carries the order total and currency.
4. Place one real test order per payment method.
5. URL parameters on every ad; one test click; confirm the order shows the source in WooCommerce.
6. Ad account time zone = WooCommerce time zone. Otherwise "yesterday" means different hours on each side.

## Job 2: enough steady signal (stages 1–3)

### The one calculation that matters

An ad set leaves the learning phase after roughly **50 purchases in 7 days**. So:

```
budget one ad set needs per day  =  50 × cost per purchase ÷ 7
ad sets a budget can feed        =  daily budget × 7 ÷ (50 × cost per purchase)
```

At a $30 cost per purchase, one ad set needs about $214 a day. A $120 daily cap feeds 0.56 of an ad
set. Splitting it over six ad sets gives each one about 5 purchases a week: none of them will ever learn.

The brief prints both numbers for each site. When the cap is below what one ad set needs, there are
two honest options, and the choice belongs to the owner:

- **Keep the cap.** Run one ad set, accept "learning limited", and judge progress by how steady the
  cost per purchase is. Slower, cheaper, perfectly workable.
- **Raise the cap for a limited time** (two weeks is typical) to finish learning sooner. Only once
  tracking is green and the funnel has no obvious leak; otherwise the extra money teaches Meta nothing.

### What speeds a site up

| Lever | Why it works |
|---|---|
| One campaign, one ad set, broad audience | All purchases land in one place |
| 2–4 strong creatives, not 10 | Budget is not split into slivers; each ad gets enough delivery |
| Fix the weakest funnel step | Same spend, more purchases, more signal. Often the fastest lever of all |
| Recover lost events (Conversions API) | More of the purchases that already happen get counted |
| A stable budget | Delivery settles |
| New creatives added in one batch per week | One learning restart instead of five |

### What slows a site down

| Habit | What it does |
|---|---|
| Editing every day | Each significant edit restarts learning |
| Budget jumps above about 20% | Same |
| New ad sets for every idea | Fragments the signal |
| Pausing and un-pausing | A week off restarts learning; short pauses still disturb delivery |
| Judging on one or two days | Leads to all of the above |

**Significant edits** (they restart learning): a large budget change, a change to targeting, to the
optimisation event or bid strategy, adding or changing an ad, pausing the ad set for a week or more.
The system detects budget changes, new ads and pauses from the daily exports, reads Meta's
"Last significant edit" column when it is exported, and tells you to keep your hands off an ad set
for 3 days after an edit unless it has hit its stop-loss.

### Optimise for purchases from day one

The ad sets should be optimised for the Purchase event even when purchases are few. Optimising for an
earlier event (add to cart) to "warm up the pixel" teaches Meta to find people who add to cart, which
is a different crowd. The exception is a site with no purchases at all after its stop-loss has been
reached: that is a page or offer problem, not a pixel problem.

## How the swing is measured

"Is it stable?" is a statistical question. If cost per purchase were perfectly constant, daily
purchases would still vary by chance. The brief reports the day-to-day swing as a multiple of that
chance variation: about 1× means only luck; above 2× means something real is moving the results.
(Details in `docs/05-how-decisions-are-made.md`.)

## Reading the stage tracker

Each morning the team summary lists, per site: stage, days in stage, purchases in 7 days, sale days,
swing, and the single main blocker. The blocker is the answer to "what would move this site to the
next stage". If the same blocker stays for a week, the work is not addressing it.
