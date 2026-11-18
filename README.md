# adlab · daily ad analysis for five media buyers

Meta Ads + WooCommerce, plant-based skincare ingredients. Each buyer uploads the day's raw exports;
the system returns a brief that says what to change, what to leave alone, and why, always inside the
owner's daily budget caps.

No installation: Python 3.11+ and nothing else.

## Start

```bash
python -m adlab demo        # builds demo/ with synthetic data for five invented sites and runs everything
```

Open `demo/reports/<date>/team.md`, then the five buyer briefs next to it. Each demo site has a
different problem (healthy and scalable, fragmented budget, double-counting pixel, new site with a
slow page, checkout failures above its cap), so every part of the system has something to show.

## Going live

1. **Edit `config/buyers.toml`**: names, sites, experience level, and above all `gross_margin_pct`
   per site (revenue left after product cost, shipping and payment fees). Everything is measured
   against breakeven, and breakeven is 1 ÷ margin. The number of sites is not fixed: add one with
   `python -m adlab site add "Buyer name" store.example` or on the "Add a site" page; either appends
   a block to this file and creates the buyer's folders.
2. **Set the caps**: `python -m adlab cap b1 "*" 150` gives every campaign of buyer `b1` a $150 daily
   cap; use a campaign ID or exact name instead of `"*"` for a specific one. Without a cap, a
   campaign is never given a raise.
3. **Buyers do the one-time setup** in `docs/02-daily-upload-guide.md` (saved export, URL parameters,
   orders export) and follow `docs/03-naming-and-utm.md` for new ads.
4. **Every day**: files into `inbox/<buyer>/` (or on the site's Upload tab, see "In the browser"),
   then:

```bash
python -m adlab daily       # reads the inbox, analyses, writes reports/<yesterday>/
```

With Claude Code, say "run the daily": `CLAUDE.md` tells Claude how to run it, review the creatives,
add its own notes and report back.

## What a buyer uploads

| File | How often |
|---|---|
| Meta ads export (ad level, by day, last 7 days) | Daily |
| WooCommerce orders export (last 7 days, all statuses) | Daily |
| Site behaviour export (landing pages) | Weekly |
| New creative files, named by creative code | When launched |
| A note on what was changed | When something changed |

About three minutes a day. Files go up exactly as downloaded; names do not matter.

## What comes back

`reports/<date>/<buyer>.md`, one per buyer:

- **Stage** of the site (Setup → Seeding → Learning → Stabilising → Consistent sales → Scaling) and
  what stands between it and the next one
- **Scoreboard**: yesterday, 3 days, 7 days, previous 7; Meta's ROAS next to the store's own
- **Tracking checks**: does the pixel agree with the store?
- **Budget plan**: every ad set with its evidence, action and reason; total checked against the cap
- **Actions** in priority order, each with *Why* (this account's numbers), *Do* (the steps), *Learn* (the principle)
- **Funnel**: each step against last week and against the other sites
- **Creative board**: winners, fading ads, copy risks
- **Coaching**: this buyer's habits and focus

`reports/<date>/team.md` for the owner: all sites at a glance, decisions that need the owner, the
stage tracker, what the sites can learn from each other, the trainee's case of the day, upload status.

## In the browser

```bash
python -m adlab serve       # http://127.0.0.1:8765/
```

One address for the whole team.

- **Team:** all sites on one stage board, the decisions waiting for the owner, the funnel side by
  side, creative patterns across sites, who has uploaded.
- **Each site:** opens on today's actions, each with Why / Do / Learn and buttons for Done and Not
  doing (with a reason). Budget plan against the cap, tracking checks, funnel, creatives, coaching
  and upload are tabs beside it. Uploads are checked the moment they land.
- **Add a site:** at the end of the list of sites. It asks for the buyer's name, the store's domain
  and the buyer's experience; the site then waits on its Upload tab for the first exports. A site
  added by mistake can be removed there while nothing is stored for it. Caps and margins are not
  set in the form; they stay the owner's decision.
- **Trainee:** the case of the day, and forecasts that are scored automatically.
- **Language:** English by default; each visitor can switch to Chinese or Spanish at the foot of the
  list of sites. The daily analysis text is written in every enabled language (`docs/07-languages.md`).
- **Feedback:** notes about the pages themselves (hold Alt and click anything).

What people do in the pages is stored where the rest of the system reads it: decisions with the
recommendations, notes with the buyer, forecasts for scoring.

- **On a server:** `deploy/` holds the two files that run it permanently: a systemd service on the
  loopback address and an nginx site in front of it on a public port.
- **Access:** the pages have no login of their own. Anyone who can reach the address sees every site
  and can record decisions and upload. With real data, put a password in front (two lines, in
  `deploy/adlab-preview.nginx`) and use HTTPS.
- **One site per person:** `python -m adlab serve --private-links` serves nothing at `/` and gives
  each buyer a secret link that shows and changes their own site only, and the owner one for everything.

## Where to read more

| Document | For |
|---|---|
| `docs/01-system-overview.md` | How it fits together; what was added and why; next steps |
| `docs/02-daily-upload-guide.md` | Buyers |
| `docs/03-naming-and-utm.md` | Buyers |
| `docs/04-pixel-stabilisation.md` | Everyone: the road to consistent sales |
| `docs/05-how-decisions-are-made.md` | The reasoning and statistics behind the rules |
| `docs/06-rulebook.md` | Every rule and its principle |
| `PRODUCT.md`, `DESIGN.md` | What the browser pages are for, and why they look and behave as they do |
| `training/00-start-here.md` | The trainee |
| `CLAUDE.md` | Claude's operating manual |

## Guarantees and tests

```bash
python -m unittest discover -s tests
```

- The budget plan never exceeds a campaign's cap, never raises a campaign that has no cap, and never
  raises anything while tracking checks fail or before store orders have been uploaded (checked on
  150 random accounts). A cap set today governs today's plan.
- Re-uploading a day replaces it; an older export can never overwrite a newer one; nothing is double counted.
- Order files are read by allowlist: no customer name, email, phone, address or note reaches the
  database or the archive, whatever the columns are called.
- A metric that was not exported is treated as unknown, never as zero.
- The five demo situations each produce the diagnosis they were built to provoke.
- `tests/test_regressions.py` pins every defect found by an independent review of the first version.

## Data and privacy

`data/`, `inbox/`, `archive/`, `creatives/` and `reports/` are excluded from git. Raw order files are
deleted after loading; only a copy without personal data is archived.
