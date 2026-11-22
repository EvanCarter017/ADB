# Diagnosis tree

"Cost per purchase went up." "Sales stopped." "ROAS halved." Every one of these is a symptom. This
page is the procedure for finding the cause. Work down it; do not jump to the ad.

## Step 0 · Is it real?

| Question | If no |
|---|---|
| Is the comparison 7 days against the previous 7 (not yesterday against the day before)? | Widen the window. One day is noise |
| Did the site have at least about 10 purchases in the window? | Too little data to diagnose. Wait, or look at the earlier steps of the funnel, which have more volume |
| Are the tracking checks green? | Fix tracking. The "change" may be a counting change |
| Is the data complete (no missing days, export covers the window)? | Get the upload |

Only when all four are yes is there something to explain.

## Step 1 · Did anything change on our side?

Check the daily notes and the detected changes (significant edits in the coaching section).

- An edit in the last 3–5 days → the ad set is relearning. This is the most common cause. Wait.
- Budget raised sharply → expect cost per purchase to rise.
- New creative added → delivery shifted to it; judge after a few days.
- Site changed (theme, plugin, price, shipping, stock) → go straight to step 3.

## Step 2 · Find the step that moved

Open the **Funnel** table: last 7 days, previous 7, other sites.

```
          CPM ── CTR ── landing rate ── cart rate ── checkout rate ── purchase rate
           │      │          │              │              │                │
        auction  creative   speed         product        cart            payment
```

Find the one rate that moved most against its reference. Then:

| Step that moved | Likely causes, most common first | Check | Fix |
|---|---|---|---|
| **CPM up** | Season or competition; audience too small; fatigue (with frequency up) | Did CPM rise on the other sites too? Then it is the market | Market: nothing, re-check breakeven. Otherwise broaden or refresh |
| **CTR down** | Creative fatigue; new weaker ad taking delivery; audience saturated | Creative board: which ad's click rate fell? Frequency? | New variations of the winner, added as new ads |
| **Landing rate down** | Page got slower (new app, big images); a placement sending accidental clicks | Load the page on a phone on mobile data | Speed; exclude the placement |
| **Cart rate down** | Page changed; price or stock changed; ad promise no longer matches the page; traffic quality fell (CTR went up at the same time?) | Compare the page with last week; behaviour export by landing page | Restore, or align page and ad |
| **Checkout rate down** | Shipping cost or threshold changed; cart page changed | Walk through as a shopper | Show costs earlier |
| **Purchase rate down** | Payment method failing; gateway declines; checkout error on mobile | Failed/pending orders in WooCommerce and their notes | Fix the gateway; add the missing method |
| **Order value down** | Discount running; cheaper product getting the traffic | Orders by product | Bundle, threshold, or send traffic to the better product |
| **Nothing moved, purchases down** | Tracking lost events | Tracking checks; Meta purchases vs store orders | Events Manager |

## Step 3 · One site or all of them?

Open the team summary's side-by-side funnel table.

- The same step fell on several sites → it is outside your account (season, platform change, a
  shared supplier or plugin). Do not "fix" your ads.
- Only your site → it is yours. Continue.

## Step 4 · One ad set or all of them?

Budget plan table, per ad set.

- One ad set got worse, the others did not → the cause is in that ad set (its edit, its audience, its ads).
- All ad sets got worse together → the cause is before or after the ads: tracking, page, checkout,
  price. Changing ads will not help. (Rule `B4`.)

## Step 5 · One ad or all of them?

Creative board, within the ad set that moved.

- One ad faded → fatigue or a weak new ad. Prepare its replacement.
- All faded together → audience or page, not creative.

## Step 6 · Decide, and write down what you expect

Change **one** thing. Write: what I changed, what I expect to see, by when.
Log it as a forecast. In 3–7 days you will know whether your diagnosis was right, which is the only
way diagnosis gets better.

## Worked example

> Site 5: cost per purchase rose from $32 to $55 in a week.

- Step 0: 33 purchases in 7 days, tracking green, data complete. Real.
- Step 1: no edits in the notes.
- Step 2: CPM, CTR, landing rate, cart rate all within 5% of last week. **Purchase rate 23%, other
  sites 55–60%.**
- Step 3: only this site.
- Store data: 57% of order attempts failed or stayed pending.
- Diagnosis: payment. Not the ads. Pausing ad sets would have cost a week and fixed nothing.
- Action: read the failed orders' notes, test each payment method, fix the gateway. Expect purchase
  rate back above 45% within three days of the fix; forecast logged.
