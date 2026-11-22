# Trainee handbook · start here

You are learning to run paid Meta ads for independent stores selling lyophilized research peptides (US Mainland + Puerto Rico, C-end single kits & $600+ B2B clinic/lab wholesale). The job is
not pressing buttons in Ads Manager. The job is deciding **what to change, what to leave alone, and
why**, using incomplete numbers, with someone else's money.

This folder teaches that in the order you will need it.

| File | What you get from it | When |
|---|---|---|
| `01-daily-routine.md` | What to look at every morning, in order, in 15 minutes | Day 1 |
| `02-metric-map.md` | Every number in the brief: what it tells you, what moves it, what to do about it | Week 1 |
| `03-diagnosis-tree.md` | "Cost per purchase went up": how to find out why, step by step | Week 1–2 |
| `04-mental-models.md` | The eight ideas experienced buyers think with | Week 2, reread monthly |
| `05-four-week-plan.md` | What to practise each week, and how you will know you have it | Start now |

Also read `docs/04-pixel-stabilisation.md` (the stages every site goes through) and keep
`docs/06-rulebook.md` open: every recommendation in a brief carries a rule code, and the rulebook
explains the principle behind it.

## How you will actually learn

Reading explains; only practice builds judgment. Three habits do most of the work.

**1. Answer before you look.** Each team summary ends with a *case of the day*: a real situation from
one of the five accounts, with the recommendation hidden. Write your answer first, then open it.
The gap between your answer and the reasoning is the lesson.

**2. Make forecasts and get scored.** Intuition is prediction. Once a day, write down a forecast
with how sure you are:

```
python -m adlab trainee predict --who <you> --buyer b2 --metric cpa --below 35 --days 7 --confidence 70
```

("I am 70% sure buyer 2's cost per purchase over the next 7 days will be under $35.") The system
scores it when the data arrives: `python -m adlab trainee score`. You are aiming for calibration: of
the things you call 70% likely, about 70% should happen. Most beginners are far too sure.

**3. Read the review log.** `python -m adlab rec list --reviewed` shows what happened seven days
after each past recommendation, followed or not. This is where you see which calls were right and
what a wrong call looks like.

## The three questions

When you open any account, ask in this order. Do not move to the next until the current one is a yes.

1. **Can I trust these numbers?** (Tracking checks.)
2. **Is there enough data to judge?** (Purchases, spend relative to cost per purchase, days running.)
3. **Where is the weakest link?** (Creative → click → page → cart → checkout → payment.)

Most beginner mistakes are answering question 3 without asking 1 and 2.

## Words you will hear

| Word | Meaning |
|---|---|
| Pixel | Meta's tracking code on the site; reports what visitors do after an ad |
| Conversions API | The same events sent from the server, so blockers and browsers lose fewer |
| Learning phase | The period after launch or an edit when Meta is still working out who to show the ad set to; ends after about 50 purchases in 7 days |
| Campaign / ad set / ad | Objective and (sometimes) budget / audience, budget and optimisation / the creative itself |
| CBO / ABO | Budget set on the campaign (Meta splits it) / budget set on each ad set (you split it) |
| ROAS | Revenue ÷ ad spend |
| Breakeven | The ROAS (or cost per purchase) at which a sale neither makes nor loses money |
| Creative | The image or video plus its text |
| Hook | The first three seconds of a video, or the first line of the text |
| Fatigue | An ad's results fading because its audience has seen it too often |
| UTM | Tags on the ad's link that tell the store where a visitor came from |
