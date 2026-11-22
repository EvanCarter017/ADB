# The daily routine (15 minutes)

Same order every day. The order matters more than the speed: each step decides whether the next one
is worth doing.

## Before you open anything

Write one line: *what do I expect to see today, and what did I change yesterday?* If you changed
nothing, you should expect roughly yesterday's numbers. Surprises are where you learn.

## 1 · Is the data in? (1 minute)

Open the team summary (`reports/<date>/team.md`), section **Upload status**.

- A site whose data is a day behind is judged on old numbers. Chase the upload first.
- Never act on a brief marked "behind".

## 2 · Can the numbers be trusted? (2 minutes)

Brief → **Pixel and tracking → Tracking checks.**

- All green: continue.
- Any red: stop here for that site. Today's job is the fix written under the check. Do not touch budgets.
- Amber: read it, note it, continue with care.

## 3 · Where is the site on its road? (1 minute)

Top line of the brief: **stage**, and **what stands between this site and the next stage.**

The stage tells you what kind of day this is. In stages 0–2 the right action is usually "nothing, and
fix the page". In stages 4–5 it is "small steps". If you find yourself wanting to do a stage-5 thing
on a stage-1 site, stop.

## 4 · The scoreboard, right to left (3 minutes)

Read **7 days** and **previous 7** first, then 3 days, and yesterday last.

- Yesterday alone means almost nothing. One day is mostly luck.
- A change that shows in 7 days vs previous 7 is real enough to explain.
- Compare the three ROAS lines. If Meta's ROAS is far above the UTM figure, be suspicious of tracking.
- Look at the trend strips. Is spend steady? Did purchases stop on particular days?

Ask: **which single number changed most, and what is upstream of it?** (See `03-diagnosis-tree.md`.)

## 5 · The budget plan (3 minutes)

For each campaign, read the row for each ad set: spend, purchases, **P(beats target)**, action, why.

- Check the plan total against the cap. It must never exceed it.
- For every "Hold", read the reason. "Too few purchases to judge" is an answer, not a failure.
- For every "Raise" or "Pause", make sure you could explain it to the owner in one sentence.
- Before you apply anything: when was this ad set last edited? If it was in the last 3 days, wait.

## 6 · Actions, top to bottom (3 minutes)

Priority 1 first. For each: read **Why**, then **Do**, then **Learn**.

- Do the priority-1 items today. One edit per ad set per day at most.
- After doing one: press **Done** on it (Today tab). If you decide not to: **Not doing**, with the reason in one line.
  (From the command line: `python -m adlab rec done <#>`, `python -m adlab rec reject <#> --note "reason"`.)
  Disagreeing is allowed. Disagreeing silently is not: the note is how the system and the team learn.

## 7 · Creatives (2 minutes)

**Creative board:** which ads are winners, which are wearing out, which have copy problems.

- Is at least one new batch of creatives in preparation this week? If not, that is today's real task.
- Open the actual ad next to its numbers. Numbers say *that* it works; only looking says *why*.

## Before you close

- Write the daily note: what you changed and why (the site's Upload tab, or `python -m adlab note <buyer> "…"`).
- Log one forecast (`python -m adlab trainee predict …`).
- Do the case of the day in the team summary.

## What you do NOT do daily

| Temptation | Why not |
|---|---|
| Check Ads Manager every hour | Intraday numbers are noise; they only produce edits you will regret |
| Pause an ad after one bad day | One day proves nothing; the edit restarts learning |
| Raise a budget because yesterday was great | Same |
| Launch a new ad set for each new idea | Splits the budget; add the ad to the working ad set |
| Change several things at once | You will never know which one made the difference |
| Edit a running ad's text or image | It becomes a new ad to Meta and loses its history: add a new ad instead |

## Weekly (Monday, 30 minutes)

1. Upload the site-behaviour export; read the landing-page table.
2. Read `python -m adlab rec list --reviewed`: what happened after last week's recommendations?
3. Read the cross-site tables in the team summary: which angle or format is winning elsewhere?
4. Plan this week's creative batch (2–3 variations of the best ad).
5. `python -m adlab trainee score`: how calibrated were your forecasts?
