# Four-week plan

Each week has one skill, a daily exercise, and a test you can pass or fail. Move on when you pass,
not when the week ends. In weeks 1 and 2 you do not edit any live account.

## Week 1 · Read

**Skill:** read a brief in the right order and say what kind of day it is for each site.

- Read `00-start-here.md`, `01-daily-routine.md`, `02-metric-map.md`.
- Every morning, do the daily routine on all five briefs. Do not open Ads Manager.
- For each site, write two lines: *stage and why; the one number I would watch.*
- Do the case of the day. Log one forecast a day.
- Explore the sandbox: `python -m adlab demo`, then read `demo/reports/<date>/`. Five invented
  sites, each with a different problem. Find the problem in each before reading the actions.

**Pass when:** given any brief with the Actions section hidden, you can state the stage, whether the
numbers can be trusted, and whether there is enough data to act, in under three minutes, and you are
right four times out of five.

## Week 2 · Diagnose

**Skill:** go from a symptom to a cause using the funnel, without blaming the ad first.

- Read `03-diagnosis-tree.md` and `docs/04-pixel-stabilisation.md`.
- Each day pick the site whose cost per purchase changed most (7 days vs previous 7) and write the
  diagnosis using steps 0–5 of the tree. Then compare with the brief's priority-1 actions.
- In Events Manager (read-only), watch Test events while a buyer walks through a site. See each event arrive.
- Walk through each of the five sites on your phone, from ad to payment page. Note every hesitation.
- Forecasts: now forecast a funnel step, not just cost per purchase.

**Pass when:** your written diagnosis names the same weakest link as the brief on four of five days,
and when it differs you can say what evidence each side is using.

## Week 3 · Decide

**Skill:** make the budget and creative calls yourself, and defend them.

- Read `04-mental-models.md` and `docs/05-how-decisions-are-made.md`.
- Before reading the budget plan, write your own for one site: each ad set → raise / hold / lower /
  pause, the new budget, and one sentence of reasoning. Check that it fits the cap. Then compare.
- Shadow one buyer: apply the day's priority-1 actions together, record them
  (Done or Not doing on the site's Today tab), write the daily note.
- Look at five live creatives next to their numbers. For each, say why you think it performs as it
  does, then write a brief for one variation (same message, new opening).
- Read the review log (`python -m adlab rec list --reviewed`) and find one recommendation that turned
  out wrong. Work out what the data could not have shown.

**Pass when:** your plans stay inside the cap every time, your "raise" and "pause" calls match the
system's on at least 80% of ad sets, and for the rest you can argue your case with numbers.

## Week 4 · Operate

**Skill:** run one site's daily cycle end to end, supervised.

- Take over the daily upload, the routine, the actions and the note for one site (ideally one at
  stage 2–3, where discipline matters most and the stakes are moderate).
- One edit per ad set per day at most. Every edit gets a line in the note: what, why, what you expect, by when.
- Plan and launch one creative batch: 2–3 variations of the current best ad, named by the convention,
  files uploaded.
- Friday: 15-minute review with the owner. Stage movement, what you changed, what you expected, what
  happened, your forecast score.

**Pass when:** a week passes with complete uploads, no edit inside a hands-off window, no budget above
the cap, a note for every change, and a forecast calibration that is improving (when you say 70%,
between 55% and 85% of those come true).

## After week 4

- Keep the forecast habit. It is the cheapest training there is.
- Once a month, reread `04-mental-models.md` and pick the one you ignored most.
- Start contributing to `knowledge/playbook.md`: one line per thing the team has learned that is not
  yet written down.

## What your scorecard measures

The **Coaching** section of each brief tracks habits, not luck: complete uploads, naming, edits made
while an ad set was still learning, new ads launched per week, and whether recommendations get an
answer. Results depend partly on the market. These depend only on you.
