# System overview

## What it is

A repository that turns each buyer's daily exports into a brief that says what to change, what to
leave alone, and why. One central database for all five sites; one inbox, one brief and one coaching
profile per buyer.

Platforms: **Meta Ads** (Facebook / Instagram), **WooCommerce** stores, prepaid online purchases.
Python standard library and SQLite only: nothing to install, nothing to keep updated.

## The daily loop

```
 buyers                       repository                                   people
 ──────                       ──────────                                   ──────
 Meta export ─┐
 Woo orders  ─┼─► inbox/<buyer>/ ─► ingest ─► data/adlab.sqlite ─► analysis ─► reports/<date>/<buyer>.md ─► buyer
 behaviour   ─┤   (or Upload tab)    │              ▲                 │         reports/<date>/team.md   ─► owner, trainee
 creatives   ─┘                      │              │                 │
                                     ▼              │                 ▼
                              archive/ (scrubbed)   └──── decision journal ◄── "done / rejected + why"
                                                          reviewed after 7 days
```

1. **Ingest** recognises each file by its columns, loads it, replaces restated days, removes personal
   data from order files, and files the raw copy. Unusable files are set aside with the reason and the fix.
2. **Analysis** runs per buyer: unit economics → tracking checks → stage → budget plan → creative
   board → funnel diagnosis → coaching scorecard. Then across buyers: funnel side by side, creative
   patterns, ideas to transfer, the trainee's case of the day.
3. **Reports** are Markdown, with every number also saved as JSON for audit.
4. **Claude's review** (see `CLAUDE.md`) adds what rules cannot: looking at the creatives themselves,
   weighing recommendations against each other, and updating each buyer's coaching profile and the
   shared playbook.
5. **Feedback**: buyers mark recommendations done or rejected; seven days later the system records
   what happened either way.

## Layout

| Path | Contents |
|---|---|
| `adlab/` | The code. `python -m adlab --help` |
| `config/buyers.toml` | The buyers, one site each: site, experience, margin. `python -m adlab site add` or the "Add a site" page appends one |
| `config/budgets.csv` | Daily caps per campaign, with dates |
| `adlab/locale/`, `adlab/web/lang/` | The translations (Chinese, Spanish); see `docs/07-languages.md` |
| `config/settings.toml` | Every threshold, with a comment explaining it |
| `config/columns.toml` | Which export column names are recognised |
| `config/compliance.toml` | Anti-ban ad-copy & creative compliance gate (`compliance_rules.json` + pHash) |
| `inbox/<buyer>/` | Where files are dropped |
| `archive/<buyer>/` | Processed files (order files only as scrubbed copies) |
| `creatives/<buyer>/` | Images and videos, plus Claude's written reviews |
| `buyers/<buyer>/profile.md` | Coaching profile, maintained after each review |
| `knowledge/playbook.md` | What the team has learned across sites |
| `reports/<date>/` | Briefs, team summary, facts JSON |
| `docs/` | Upload guide, conventions, pixel playbook, method, rulebook |
| `training/` | Trainee handbook |
| `demo/` | Sandbox with synthetic data (created by `python -m adlab demo`) |
| `deploy/` | Service and nginx files that keep the browser pages running on a server |
| `PRODUCT.md`, `DESIGN.md` | Brief and design record for the browser pages |
| `adlab/web/` | The browser pages (static files; `adlab/portal.py` serves them and stores what people do there) |
| `tests/browser/` | Headless-browser checks of the pages |
| `tests/` | `python -m unittest discover -s tests` |

## How the requirements are met

| Requirement | Where |
|---|---|
| Daily data for five buyers → actionable insights | `python -m adlab daily` → `reports/<date>/` |
| Creatives, behaviour, ad metrics, downstream data all used | Four loaders in `adlab/ingest/`; orders are tied to ads through UTMs |
| Recommendations on creatives, structure, budget, with rationale | Every recommendation has Why / Do / Learn; `docs/06-rulebook.md` |
| Daily budget limit per campaign, full autonomy inside it | `config/budgets.csv`; plan never exceeds the cap (tested on random accounts) |
| Stabilise the five pixels quickly | Tracking checks, stage model, blockers, the 50-purchases calculation: `docs/04-pixel-stabilisation.md` |
| Optimal balance against budget | Budget needed to exit learning vs the cap; cap-binding notices; diminishing-returns estimate once consistent |
| Train a novice | `training/`, case of the day, scored forecasts, review log |
| Per-buyer tailoring | Separate brief, scorecard, focus, profile; teaching depth follows `experience` |
| Central database and cross-site learning | One SQLite file; funnel side by side; creative patterns by tag; transferable ideas |
| Streamlined submission | Raw exports, any file name, instant validation; folder or the site's Upload tab |

## Features added beyond the brief, and why

| Feature | Reason |
|---|---|
| **Pixel vs store reconciliation** | "Stabilise the pixel" is meaningless if the pixel double-counts. A failed check blocks all scaling |
| **Decision journal with 7-day review** | Without it nobody learns whether the advice was right, including the system |
| **Automatic change detection** | Edits restart learning; inferring them from daily exports means buyers do not have to log them |
| **Three planning modes** | Stops the classic failure of pausing ad sets one by one when the real problem is fragmentation or the page |
| **Ad-copy compliance check** | Controlled peptide names, syringe visuals and weight-loss claims trigger instant BM bans |
| **Personal data by allowlist** | Order exports contain customer details the analysis never needs: only recognised, non-personal fields are read or kept |
| **Scored forecasts for the trainee** | Calibration practice is the fastest known way to build judgment |
| **Upload with instant feedback** | A wrong export is fixed while the buyer still has Ads Manager open |
| **Decisions recorded in the pages** | Done / Not doing with a reason, and the owner's decisions, land in the decision journal without the command line |
| **Synthetic sandbox** | Lets the team learn the system, and lets every code change be tested end to end, without touching real data |
| **Rulebook generated from code** | The explanation can never drift from what the system actually does |

## Recommended next steps (each needs a decision or access from the owner)

| Next step | Benefit | Needs |
|---|---|---|
| **1. Direct connections** to Meta Marketing API, WooCommerce REST API, GA4 Data API | Removes the daily manual upload entirely; also pulls ad copy and thumbnails automatically | Read-only credentials per site; then it is built and verified against the live accounts |
| **2. Scheduled daily run + delivery** | Briefs are ready before the team starts | A time, and where to deliver (email, chat, shared folder) |
| **3. Video frame extraction** | Claude can review videos, not only images | `ffmpeg` installed on this machine |
| **4. Breakdown exports** (placement, age, country) weekly | Finds wasted placements and strong segments | One more saved export per buyer |
| **5. Product-level margin** | Breakeven per product instead of per site | Cost per SKU |
| **6. Multi-currency / time-zone handling** | Needed only if sites differ | Tell Claude which sites differ |

Not recommended now: automatic changes to live ad accounts. The system proposes; a person applies.
That keeps a human check on every dollar and is how the buyers and the trainee learn.

## Limits to keep in mind

- The export column names in `config/columns.toml` follow Meta's and WooCommerce's usual English
  labels. The first real files may contain a label that is not listed; adding it is a one-line change.
- The behaviour loader expects a GA4-style table. Another analytics tool needs its column names added.
- Thresholds are starting heuristics. The review log is how they get tuned to these accounts.
- The analysis date defaults to yesterday on this machine's clock (UTC). Ad accounts and stores should
  share one time zone.
- An order file that cannot be read is moved to `inbox/<buyer>/_rejected/` as it is, customer details
  included, so the buyer can see it and fix the export. Delete it once the corrected file has loaded.
- The browser pages (`python -m adlab serve`) have no login and no HTTPS of their own: whoever can reach
  the address sees every site and can record decisions, notes and uploads. That suits the sandbox. Real data needs a
  password and HTTPS in front, or `--private-links` so that each buyer only opens their own page.
- Videos cannot be viewed by Claude directly (no `ffmpeg` on this machine): buyers upload a first-frame
  image with each video, and the review says when it is based on the still and the copy only.
