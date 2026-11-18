# Rulebook

Generated from `adlab/rules.py` by `python -m adlab rulebook`. Thresholds live in `config/settings.toml`.

## Tracking

### T1 · Pixel counts more purchases than the store has orders

Meta can only report a purchase if the store produced an order. When Meta shows more purchases than the store has paid orders, the event is firing more than once (pixel and Conversions API without a shared event ID, or a thank-you page that fires again on reload). Inflated purchases make every ad look better than it is, and they teach Meta's delivery system to find the wrong people. Fix tracking before touching budgets: decisions made on wrong numbers are wrong decisions.

### T2 · Pixel misses purchases the store received

If orders that arrived with Meta UTMs outnumber the purchases Meta reports, the pixel is losing events (ad blockers, consent banners, a checkout hosted on another domain, no Conversions API). Lost events starve the learning phase: Meta needs about 50 purchases a week per ad set and it can only count the ones it sees. Server-side events (Conversions API) recover most of the loss.

### T3 · Purchase value sent to Meta does not match order value

ROAS is purchase value divided by spend, so a wrong value means a wrong ROAS even when the purchase count is right. Typical causes: value sent without currency or in another currency, tax and shipping included on one side only, or a fixed placeholder value.

### T4 · A funnel event is missing or out of order

The funnel is a chain: view content → add to cart → initiate checkout → purchase. Each step can only be smaller than the one before. A step that is zero or larger than its parent means that event is not installed correctly. Missing steps hide where shoppers drop out, and remove signals Meta uses to learn.

### T5 · Many clicks never become landing page views

A link click is counted when someone taps the ad; a landing page view is counted when the page (and the pixel) has loaded. A large gap means people leave before the page appears: usually a slow page on mobile, sometimes accidental clicks from low-quality placements. You pay for every click, so this is money lost before the shopper has seen anything.

### T6 · Orders cannot be traced back to ads

Meta's own numbers are one opinion about which ad caused a sale. UTM parameters on every ad give a second, independent record inside WooCommerce: this order came from this ad. With both, we can see refunds and real revenue per ad, and catch tracking problems. Without them we are trusting a single source.

### T7 · Ad sets use different attribution settings

An ad set on '7-day click, 1-day view' counts more purchases than one on '1-day click' for the same real result. Comparing them is comparing different rulers. Keep one attribution setting per account.

### T0 · No order data to check the pixel against

Until the store's orders are uploaded, the only purchase count we have is Meta's own. That is enough to start, not enough to trust for scaling. The orders export is what turns 'Meta says' into 'we know'.

## Structure

### L1 · Budget is spread over too many ad sets

Meta's delivery system learns per ad set, and it needs roughly 50 purchases in 7 days in one ad set to leave the learning phase. Splitting a small budget across many ad sets gives each one a trickle of purchases, so none of them ever learns. Fewer, better-funded ad sets stabilise faster. The number of ad sets you can afford is: (daily budget × 7) ÷ (50 × cost per purchase).

### L2 · Hands off: this ad set was edited recently

Every significant edit (a large budget change, a new ad, a targeting change, pausing for a week) sends an ad set back into learning, where results are less stable and cost more. The most common beginner mistake is reacting to one or two days of noise with an edit, which creates the instability they were reacting to. After an edit, wait a few days unless the ad set is clearly burning money.

### L3 · Ad set is funded below one purchase a day

An ad set whose daily budget is below the cost of one purchase cannot produce a purchase on most days. It will stay in 'learning limited' forever and its results will be pure noise. Either fund it properly or merge it into a stronger ad set.

### L4 · What this budget can and cannot achieve

The budget needed for ONE ad set to leave learning is about 50 × cost per purchase ÷ 7 per day. If the cap is below that, the account can still be profitable, but it will run in 'learning limited' and should be judged on the steadiness of its cost per purchase, with all budget concentrated in one ad set.

## Budget

### B0 · Configured budgets exceed the campaign cap

The cap is the owner's limit on risk. Staying inside it is the one rule that does not depend on performance.

### B1 · Scale a proven winner, one step at a time

We raise a budget only when it is very likely that the true cost per purchase is under target, not when a couple of lucky days make it look that way. And we raise in steps of about 20%: a large jump restarts learning and usually raises cost, because the extra money has to reach people who are less likely to buy. Winners are scaled slowly; that is how they stay winners.

### B2 · Reduce a likely loser

When the data says an ad set is probably losing money but is not yet conclusive, we lower its budget instead of pausing: the loss is limited while more evidence arrives.

### B3 · Stop a clear money-burner

A useful stop-loss: once an ad set has spent about three times the breakeven cost per purchase without paying for itself, the chance that it is secretly a winner is very small. Stopping it is not a judgment on the idea, it frees budget for the next test. Deciding the stop-loss BEFORE launching is what keeps emotion out of it.

### B4 · Everything is losing: the cause is upstream of the ads

When one ad set loses, question the ad set. When all of them lose, the cause sits before or after the ads: tracking, page speed, the product page, the checkout, the offer or the price. Swapping ads in that situation burns budget on tests that cannot succeed. Keep one ad set alive at a low budget so the pixel keeps collecting data and you can see whether a fix works, and put the effort where the leak is.

### B5 · The cap is holding back a profitable campaign

When a campaign keeps beating target and its budget is already at the cap, the limit is the cap, not the ads. That is a decision for the owner: more budget will buy more sales at a somewhat higher cost per purchase (the next dollar always buys a little less than the average dollar).

### B6 · Put freed budget into a new test, not back into the same ads

Budget released by pausing a loser is best used to buy new information: a new creative or angle inside the strongest ad set. Spending below the cap is also a valid choice: a cap is a ceiling, not a target.

### B7 · No daily cap is set for this campaign

Without a cap from the owner the system will never recommend an increase. It can still say what to cut.

### B8 · Lifetime budget cannot be checked against a daily cap

A lifetime budget lets Meta spend unevenly across days, so a daily limit cannot be verified. Daily budgets keep spend predictable and comparable.

### B9 · Actual spend went above the daily cap

Meta treats a daily budget as an average: it may spend noticeably more on a good day and less on another, balancing over the week. If the cap must never be crossed on any single day, set the budget in Ads Manager below the cap to leave room for that.

### B10 · Where extra budget stops paying for itself

Average ROAS tells you whether the campaign as a whole makes money. Marginal ROAS tells you whether the NEXT dollar does. As spend rises, each extra dollar buys fewer purchases; the best budget is where the next dollar just breaks even, which is always lower than the budget where average ROAS hits breakeven.

## Creative

### C1 · Creative fatigue: the same people have seen it too often

Every ad wears out. The sign is a click-through rate that keeps falling from its own peak while cost rises. The fix is a fresh version of what worked (new first three seconds, new opening line, same proven message), prepared BEFORE the old one dies, and added as a new ad rather than by editing the old one.

### C2 · The first three seconds are not stopping the scroll

Hook rate (3-second plays ÷ impressions) measures whether people stop for the video. If they do not stop, nothing after second three matters. Change the opening: movement, a close-up of texture, a surprising claim about the ingredient, a face. Keep the body of the video.

### C3 · Lots of clicks, few sales: the ad promises something the page does not deliver

A high click rate with a low purchase rate usually means curiosity, not intent: the ad attracts people who are not shoppers, or the landing page does not continue the story the ad started. Match the first screen of the page to the ad's promise, or make the ad more specific about what is being sold and its price.

### C4 · Few clicks, but the clickers buy: a strong message with a weak wrapper

This ad filters well: the people who respond are real buyers. It needs a wider door, not a new message. Test a stronger thumbnail or opening on the same content.

### C5 · Pause an ad that has spent enough to prove it does not sell

Inside an ad set the budget flows to whichever ads Meta predicts will perform. An ad that has spent well past the breakeven cost per purchase with no sale is taking that budget from its siblings.

### C6 · The test pipeline is thin

Creative is the biggest lever a media buyer controls, and winners are found by volume: most new ads fail, so a steady flow of tests is what guarantees there is always a next winner when the current one fatigues. A simple rhythm: every week, two or three new variations of the current best ad.

### C7 · Ad copy uses wording that risks rejection

A rejected ad costs days; a restricted account costs everything, and both reset learning. For skincare, describe how skin looks and feels rather than promising to treat a condition, and never tell the reader what is wrong with their skin.

### C8 · Ads cannot be matched to creatives

The ad name is the only thing that links a row of numbers to the picture or video behind it. A shared naming convention costs ten seconds per ad and makes every later question answerable.

### C9 · Another site found something that works: test it here

Five buyers testing separately is five times the learning speed, but only if results are shared. A format or angle that wins on several sites is the cheapest test available to the others.

## Funnel

### F1 · The biggest leak in the funnel

Cost per purchase is the product of a chain: cost per click ÷ (landing rate × add-to-cart rate × checkout rate × purchase rate). Improving the weakest link lifts the whole result, and it is usually cheaper to fix the page than to find a better ad. Compare each step with the other sites and with the site's own past to find which link is weak.

### F2 · Many orders fail or are abandoned at payment

A shopper who reaches payment has already decided to buy. Losing them there is the most expensive leak of all, because all the ad spend has already been paid. Check that the payment methods buyers expect are offered, that no cost appears for the first time at the last step, and that the gateway is not declining cards.

### F3 · Refunds are eating the revenue

ROAS in Ads Manager is counted at the moment of purchase and never sees refunds. Real profitability is revenue after refunds. A rising refund rate often traces back to an ad that over-promises.

### F4 · A landing page loses visitors before they engage

The same ad sent to two pages can give very different results. Pages with a high bounce and short engagement are failing in the first screen: slow loading, a headline that does not match the ad, or no clear next step.

## Data

### D1 · Data is missing or out of date

A recommendation is only as fresh as the data under it. Meta also revises recent days as late purchases are attributed, which is why each upload covers the last 7 days rather than only yesterday.

### D2 · Profit margin is an assumption

Breakeven ROAS is 1 ÷ gross margin. Every scale, hold and stop decision is measured against it, so an assumed margin means assumed decisions. One real number per site fixes this.
