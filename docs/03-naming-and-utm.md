# Naming and tracking conventions

Names are the only link between a row of numbers and the thing it describes. A shared convention costs
ten seconds per ad and makes three things automatic: matching an ad to its creative file, comparing
the same creative across ad sets, and comparing angles and formats across all five sites.

## Ad name

```
{CODE}_{FORMAT}_{ANGLE}_{HOOK}_{VERSION}
C012_VID_ingredient-story_h3_v2
```

| Part | Meaning | Rules |
|---|---|---|
| `CODE` | The creative's ID | 1–3 letters + 2–4 digits (`C012`). One code per creative idea. The same creative in another ad set keeps the same code. **This is the only part that is strictly required.** |
| `FORMAT` | What kind of asset | `IMG` image · `VID` video · `UGC` creator video · `CAR` carousel · `GIF` · `COL` collection |
| `ANGLE` | The argument the ad makes | lower-case words joined by hyphens, from the list below |
| `HOOK` | Which opening | `h1`, `h2`, … (number your openings per creative) |
| `VERSION` | Iteration of the same creative | `v1`, `v2`, … |

Use underscores between parts and hyphens inside a part. Renaming an existing ad is safe.

### Angle vocabulary

Use these words so that all five sites can be compared. Add a new one when none fits, and tell the team.

| Angle | The ad says… |
|---|---|
| `ingredient-story` | where the plant comes from, how it is extracted, why this one |
| `lab-certificate` | proof: certificate of analysis, purity, batch testing |
| `texture-closeup` | what it looks and feels like |
| `routine-demo` | how to use it, step by step |
| `problem-solution` | a skin concern and how the ingredient addresses its appearance |
| `comparison` | this ingredient versus a familiar one (e.g. bakuchiol and retinol) |
| `ugc-review` | a customer or creator speaking in their own words |
| `founder-story` | who makes it and why |
| `offer-bundle` | price, bundle, free shipping, deadline |
| `sustainability` | sourcing, vegan, packaging |

## Creative file name

Starts with the same `CODE`: `C012_ingredient-story.mp4`, `C012_first-frame.jpg`. Anything after the
code is free text.

## Campaign and ad set names (recommended)

```
Campaign:  {BUYER}_{OBJECTIVE}_{COUNTRY}_{STRATEGY}_{YYMMDD}     B1_SALES_US_broad_261001
Ad set:    {AUDIENCE}_{DETAIL}                                    broad_all_25-54
```

These are not parsed strictly; they only need to be readable and stable. Budget caps in
`config/budgets.csv` can refer to a campaign by its exact name or, better, by its ID.

## URL parameters (every ad)

```
utm_source=facebook&utm_medium=paid&utm_campaign={{campaign.id}}&utm_term={{adset.id}}&utm_content={{ad.id}}
```

`{{…}}` are Meta's dynamic parameters; Meta replaces them with the real IDs on each click. WooCommerce
stores these values on the order, and the system uses them to tie each order to a campaign, an ad set
and an ad. That gives a second, independent count of sales per ad, plus refunds per ad, which Ads
Manager cannot show.

## How compliance is measured

Each buyer's brief shows the share of live ads whose names follow the convention and how many
creatives have no file on record. The pattern is `ad_pattern` in `config/settings.toml`.
