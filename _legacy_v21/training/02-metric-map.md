# Metric map

Every number in the brief, in the order a shopper experiences the ad. For each: what it tells you,
what moves it, and what you can do about it.

The useful habit: **never read a metric alone.** Read it with the one before it and the one after it
in the chain. A number is only "bad" relative to something: the site's own last week, the other
sites, or breakeven.

## The chain

```
impressions → clicks → landing page views → add to cart → checkout → purchase → (refund)
     CPM        CTR        landing rate      cart rate   checkout rate  purchase rate
```

```
cost per purchase = (CPM ÷ 1000) ÷ (CTR × landing rate × cart rate × checkout rate × purchase rate)
```

If one rate halves, cost per purchase doubles. That is the whole reason to look at each step.

## Cost of attention

| Metric | Tells you | Moved by | Your lever |
|---|---|---|---|
| **CPM** (cost per 1,000 impressions) | What the auction charges to reach this audience | Audience size and competition, season, ad quality rankings | Mostly not yours. Broader audience; better creative lowers it a little. Never judge an ad on CPM alone |
| **Frequency** (impressions ÷ reach) | How often the same people see it | Small audience, long-running ad | Fresh creative, broader audience |
| **Quality / engagement / conversion ranking** | How Meta rates the ad against competitors for the same audience | The creative and the page | "Below average" on conversion ranking with good clicks points at the page |

## Does the ad earn attention?

| Metric | Tells you | Moved by | Your lever |
|---|---|---|---|
| **Hook rate** (3-second plays ÷ impressions; video) | Whether people stop scrolling | The first three seconds | Re-cut the opening only |
| **Hold rate** (ThruPlays ÷ 3-second plays) | Whether the video keeps them | Pacing, length, payoff | Shorten; move the proof earlier |
| **Click rate / CTR** (link clicks ÷ impressions) | Whether the message makes people want to see more | Creative, offer, audience fit | New angle or hook. Compare with the account median, not a universal number |
| **Cost per click** | CPM and CTR combined | Both | Whichever of the two moved |

A high click rate is not the goal. An ad can be very clickable and attract people who never buy.

## Does the page keep them?

| Metric | Tells you | Moved by | Your lever |
|---|---|---|---|
| **Landing rate** (landing page views ÷ link clicks) | How many clickers actually see the page | Page speed on mobile, accidental clicks | Speed up the page. Below about 65% is money lost before anyone has seen anything |
| **Bounce / engaged time** (behaviour export) | Whether the first screen matches what the ad promised | Headline, image, load speed | Make the first screen repeat the ad |
| **Add-to-cart rate** (carts ÷ page views) | Whether the product page convinces | Price visibility, proof, reviews, delivery info | The product page, on a phone |

## Do they finish?

| Metric | Tells you | Moved by | Your lever |
|---|---|---|---|
| **Checkout rate** (checkouts ÷ carts) | Whether the cart puts people off | Shipping cost appearing late, forced account, distractions | Show costs early; shorten the path |
| **Purchase rate** (purchases ÷ checkouts) | Whether paying works | Payment methods, form length, errors, trust | Test every payment method yourself |
| **Failed / pending orders** (store) | People who tried to pay and could not | Gateway declines, missing methods | Read the order notes in WooCommerce |
| **Purchases per click** | The whole after-click journey in one number | All of the above | Use it to compare ads; use the steps to find the cause |

## Did it pay?

| Metric | Tells you | Watch out |
|---|---|---|
| **Cost per purchase** | What one sale costs in ads | Compare with **breakeven** and **target** cost per purchase, shown under the scoreboard |
| **Average order value** | What one sale brings | Bundles and free-shipping thresholds raise it; it changes breakeven |
| **ROAS (Meta)** | Revenue Meta credits ÷ spend | Generous: includes people who only saw the ad |
| **ROAS on UTM-tagged orders** | Store orders that arrived by ad click ÷ spend | Strict: misses cross-device and view-through |
| **Blended ROAS** | All store revenue ÷ spend | Includes sales the ads did not cause |
| **Refund rate** | Revenue that came back | Ads Manager never sees it. A rising rate often traces to an over-promising ad |

## How sure are we?

| Number | Tells you |
|---|---|
| **Purchases in 7 days** | How much evidence there is. Under about 5 per ad set, almost nothing can be concluded |
| **P(beats target)** | Probability the true cost per purchase is at or under target, given the data so far. Over 80% → raise. It is low for new ad sets even when they look good, and that is correct |
| **Sale days (x/7, x/14)** | Regularity. A site that sells 20 a week on two days is not stable |
| **Swing vs luck** | Day-to-day variation as a multiple of pure chance. About 1× is only luck; above 2× something real is happening |
| **Stage** | Which of these numbers deserves your attention today |

## Three combinations worth memorising

| You see | It usually means | Look at |
|---|---|---|
| CTR up, purchases per click down | The ad attracts curiosity, not buyers | Ad promise vs page first screen |
| CPM up, CTR down, frequency up | Fatigue | Creative board; prepare variations |
| Everything steady, purchases down | Something after the click broke | Landing rate, failed orders, tracking checks |
