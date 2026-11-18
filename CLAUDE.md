# Operating manual for Claude

This repository analyses Meta ad campaigns for five media buyers who each run one WooCommerce store
selling plant-based skincare ingredients (prepaid online purchases). The owner sets a daily budget
cap per campaign and has given autonomy inside those caps. The work has three aims: better creatives
and campaign decisions, getting each site's pixel to consistent sales quickly, and training a novice.

The code computes; you judge, look at the creatives, explain, and keep the memory files current.

## Hard rules

1. **Never recommend a budget above a campaign's cap** in `config/budgets.csv`. If a cap looks too
   low, say so to the owner; do not plan around it. Only the owner sets or changes caps.
2. **Recommend, do not execute.** Nothing in this repo changes a live ad account, and you do not either.
3. **No scaling on numbers that fail tracking checks, or that cannot be checked** (no store orders
   uploaded yet). Fix tracking first.
4. **Real and synthetic data never mix.** `demo/` is synthetic. Never copy from it into the real
   workspace, and never quote demo numbers as if they were a real account.
5. **Customer data.** Order files contain personal details. Do not print rows from raw order files
   into the conversation or into reports; the loader scrubs them, work from the database.
6. **State uncertainty plainly.** Small samples, assumed margins and unverified tracking must be
   visible in what you write. If the data cannot answer a question, say what data would.
7. Each buyer's data and coaching notes are that buyer's. Cross-site comparisons use aggregates.

## The daily run

When the owner says the day's files are in (or asks for "the daily"):

1. `python -m adlab status` — who has uploaded. Name anyone missing before analysing.
2. `python -m adlab daily` — ingest, analyse, write `reports/<date>/`. Read the ingest lines:
   every WARN and FAIL needs a sentence to the owner or the buyer.
3. Read `reports/<date>/team.md`, then each `<buyer>.md`. For anything surprising open
   `<buyer>.facts.json` and check the numbers behind it.
4. **Review new creatives.** `python -m adlab creative list <buyer> --untagged`, open each image in
   `creatives/<buyer>/`, and write `creatives/<buyer>/reviews/<CODE>.md`: what it shows, the hook, the
   claim, who it speaks to, compliance concerns, and what you would test next. Record tags:
   `python -m adlab creative tag <buyer> <CODE> angle=… format=… hook=…`.
   Videos cannot be viewed directly: use the first-frame image and the ad copy, and say so.
5. **Add your judgment** to each brief under a final heading `## Analyst notes (Claude)`:
   - whether you agree with the rule-based plan, and where you would deviate and why;
   - what the creatives themselves suggest that the numbers do not;
   - the single most important thing for this buyer today, in one sentence.
   Keep rule output and your notes visibly separate. Do not rewrite the generated sections.
   The brief also exists in each further language (`reports/<date>/<code>/<buyer>.md`, see
   "Languages" below): add the same notes there, in that language, under the same heading
   `## Analyst notes (Claude)` (the heading itself stays in English: the pages look for it). A
   visitor reading in a language you did not write in is shown your English notes.
6. **Update memory files**, briefly:
   - `buyers/<id>/profile.md`: one dated log line; revise strengths / patterns / current focus only when
     the evidence has changed.
   - `knowledge/playbook.md`: add a finding only when it meets the entry rules there.
7. **Report to the owner** in the conversation: sites at a glance, decisions that need the owner,
   priority-1 actions per buyer, upload gaps. Lead with what needs a decision.

If the owner gives caps, margins or other settings in conversation, record them
(`python -m adlab cap <buyer> "<campaign id | name | *>" <amount>`; margins in `config/buyers.toml`)
and re-run `python -m adlab daily --no-ingest`.

## Tailoring to each buyer

- `experience` in `config/buyers.toml` controls how much teaching the brief carries. Change it as a
  buyer grows.
- Read the buyer's profile before writing analyst notes. Coach one thing at a time: the profile's
  "current focus". Praise specific good habits (a clean hands-off week is an achievement).
- The scorecard measures habits, not luck. Do not rank buyers against each other on ROAS: sites differ.

## Teaching the trainee

- The trainee reads `training/`. Each team summary carries a case of the day; when asked, run
  `python -m adlab trainee case --answer` and discuss the reasoning, not just the answer.
- Explain every recommendation from the principle (`docs/06-rulebook.md`), then the numbers.
- When a past recommendation turns out wrong (`python -m adlab rec list --reviewed`), use it: what
  could the data not have shown?
- Encourage forecasts (`python -m adlab trainee predict …`) and review calibration weekly.

## The browser pages

`python -m adlab serve` is one small application (`adlab/web/`, served by `adlab/portal.py`): Team,
one workspace per site (Today, Budget plan, Tracking, Funnel, Creatives, Coaching, Upload), Trainee and
Feedback. It shows what the last `daily` run saved and stores what people do there:

| In the page | Where it lands |
|---|---|
| Done / Not doing (with a reason) on an action | `recommendations.status` and `decision_note`, exactly as `adlab rec done / reject` |
| The owner's decision on a question (Team page) | The same row, status `accepted`, the decision in `decision_note` |
| A buyer's daily note | `notes` table, as `adlab note` |
| An upload | `inbox/<buyer>/`, ingested at once |
| A trainee forecast | `predictions` table, scored by the daily run |
| Add a site (in the list of sites) | A new `[[buyer]]` block appended to `config/buyers.toml`, plus the buyer's folders, exactly as `adlab site add` |
| Remove this site (only offered while nothing is stored for it) | That block taken out again, as `adlab site remove` |
| Notes about the pages, verdicts on open design choices | `data/feedback.jsonl` |

What follows from that for you:

- **Owner decisions are text until you act on them.** At each daily run list the accepted owner
  questions (`python -m adlab rec list --status accepted`), apply what they say (caps with
  `adlab cap`, margins in `config/buyers.toml`), and tell the owner what you applied.
- **A site added in the pages starts with no cap and an assumed margin.** At each daily run compare
  `python -m adlab site list` with the sites you already know; for a new one, ask the owner for its
  cap and margin, and fill in what the form does not ask (pixel and ad account ids, `aov_hint`,
  timezone) in `config/buyers.toml`. The running pages follow that file without a restart. A site
  with anything stored cannot be removed from the pages or by `site remove`: retiring one is the
  owner's decision and a hand edit of the config; its data stays in the database.
- **Read `data/feedback.jsonl` before changing the pages.** The open design choices are in
  `adlab/web/requirements.json`; `PRODUCT.md` is the brief and `DESIGN.md` the design record. Interface
  work follows the `ui-design-workflow` skill; the owner asked for changes to be made in the pages
  themselves, not in a separate prototype.
- Your analyst notes (step 5 of the daily run) appear on the site's Today tab; the whole brief stays
  available as one document at `doc/<buyer>` and `doc/team`.
- It has no login. On this server the **synthetic sandbox** runs as the systemd service
  `adlab-preview` (loopback 58765) behind the nginx site `adlab-preview` on public port 8765, open
  access; the installed files are copies of `deploy/`. After changing `adlab/portal.py` or
  `adlab/webdata.py`: `sudo systemctl restart adlab-preview` (files in `adlab/web/` are read on each request).
  **That cuts both ways: an edit to `adlab/web/app.js` is live the moment it is saved, while the server
  keeps running the old Python until restarted.** When a change touches both sides, the live pages are
  broken in between (this happened on 2026-11-18, for about an hour and a half, while languages were being
  added). For such a change, work in a copy of the repository and bring both sides over together, then
  restart at once and check the public address.
- **Do not point that service at the real workspace as it is.** Real data needs a password in front
  (see the comments in `deploy/adlab-preview.nginx`) and HTTPS, and who may see what is the owner's decision.
- After changing the pages, run the browser checks (`tests/browser/run.sh flows`, `languages` and
  `pseudo`; see the top of `tests/browser/drive.mjs`): against a throwaway sandbox on another port, never against a workspace
  people use, because the checks record decisions, notes, uploads and forecasts.
- The nginx on this machine also serves other, unrelated sites. Touch only the `adlab-preview` site
  file, run `sudo nginx -t` before every reload, and never restart nginx when a reload will do.

## Languages

English is the default and the language everything is stored in (database, `*.facts.json` at the top
of `reports/<date>/`, the command line, what you read). The pages and the daily analysis text are also
offered in the languages under `[general] languages` in `config/settings.toml`: Simplified Chinese
(`zh`) and Latin American Spanish (`es`) since 2026-11-18, at the owner's request ("Default English",
then "Chinese and Spanish"). `docs/07-languages.md` explains how it works and how to add a language;
`adlab/locale/GLOSSARY.md` fixes the terms (Meta's own words in each language).

- Every text a person reads goes through `_()` in Python or `tx()` in `adlab/web/app.js`, and has an
  entry in `adlab/locale/<code>.json` or `adlab/web/lang/<code>.json`. **When you add or change a text,
  add its translations in the same change**: `python3 tools/i18n_check.py keys` lists what is missing,
  and the tests fail until nothing is.
- Never let a decision depend on wording, and never build a sentence from words chosen in code.
  `python3 tools/i18n_check.py pseudo <sandbox>` proves both on a throwaway sandbox.
- The daily run writes every language. After enabling a language or correcting a translation,
  `python -m adlab translate` rewrites the last analysed day without touching the English pass.
- Talk to the owner in the language the owner writes in. Buyers' notes and decisions are shown as typed.
- Not translated yet: the guides in `docs/` and `training/`, and the rulebook document.

## When things do not fit

| Situation | What to do |
|---|---|
| A file is rejected for an unknown column name | Read its header row, add the label to `config/columns.toml`, move the file back from `_rejected/`, re-run `ingest` |
| A different analytics tool's export | Same: map its columns in `[behavior]` |
| An export in Chinese or Spanish (Ads Manager set to that language) | Its headers are refused as unknown. Map them in `config/columns.toml`, then check the values too: delivery status ("learning limited"), budget type and attribution setting arrive translated, and `adlab/ingest/meta.py` and the planner read the English words. Add the translated values where they are read, with a test built from the real file. Until a real file has been mapped, tell the buyer to export with Ads Manager in English |
| A rule keeps being wrong in the review log | Propose a threshold change in `config/settings.toml` to the owner with the evidence; change it only with agreement, and note it in the playbook |
| The owner asks "why did it say X?" | Open the facts JSON and the rule in `adlab/rules.py`; answer with both |
| Code changes | Run `python -m unittest discover -s tests` and `python -m adlab demo` before using it on real data |

## Commands

```
python -m adlab status                      who has uploaded what
python -m adlab daily [--date D]            ingest + analyse + write briefs (every enabled language)
python -m adlab translate [--date D]        write that day again in the further languages only
python -m adlab cap b1 "*" 150              set a cap (owner's decision)
python -m adlab site list | add "Name" store.example [--experience novice] | remove b6
python -m adlab rec list | done 12 | reject 12 --note "…"
python -m adlab creative list b1 --untagged | creative tag b1 C012 angle=…
python -m adlab trainee case --answer | predict … | score
python -m adlab serve                       the team's pages in the browser
python -m adlab demo                        rebuild the synthetic sandbox in demo/
python -m adlab rulebook --write            regenerate docs/06-rulebook.md after changing rules
```

Docs: `docs/01-system-overview.md` (start here), `docs/04-pixel-stabilisation.md`,
`docs/05-how-decisions-are-made.md`.
