# adlab team pages: product brief

The pages the team opens in a browser. This brief covers the interface only; what the analysis computes
is described in `docs/01-system-overview.md`.

## Who uses it, and for what

| Person | Comes here to | How often |
|---|---|---|
| Media buyer (five, one site each) | Upload the day's exports, see what to change today and why, record what they did | Every morning, 5–15 minutes, beside Ads Manager |
| Owner | See all five sites at once, settle the decisions only the owner can make (caps, margins) | Daily glance, weekly review |
| Trainee | Work the case of the day, log a forecast, read other sites' reasoning | Daily |

Surface mode: **Operate**. People arrive with a task and leave when it is done.

## What the interface must make possible (confirmed)

1. One address for the whole team; every site reachable from every page.
2. Per site: stage on the road to consistent sales, what blocks the next stage, and today's actions in
   priority order, each with *Why* (this account's numbers), *Do* (the steps) and *Learn* (the principle).
3. Budget plan per campaign, always shown against the owner's daily cap, with the evidence behind each line.
4. Tracking checks: does the pixel agree with the store.
5. Funnel, creative board and coaching for each buyer.
6. Upload of raw exports with an immediate verdict per file, and a daily note.
7. Owner view: all sites side by side, decisions waiting for the owner, what the sites can learn from each other.
8. Trainee view: case of the day and scored forecasts.
9. Synthetic data is always labelled as such.
10. The list of sites can grow: a site is added from the pages, and one added by mistake can be taken
    back while nothing is stored for it. (Asked by the owner, 2026-11-18: "Can Sites be added?")

11. English by default; each visitor can read the pages and the daily analysis in Chinese or Spanish.
    (Owner, 2026-11-18: "Default English", then "Chinese and Spanish".) Names, notes and decisions stay
    as typed; figures are written the same way in every language.

## Carried over from the first version (must not be lost)

Home with five buyers, stage, blocker and upload status; team summary; upload page with instant checks
and note; the full content of the daily brief (stage, scoreboard, tracking, budget plan, actions, funnel,
creative board, coaching).

## Problems observed in the first version (evidence: screenshots of 2026-11-17)

- The brief is one document about 4,700 px tall. The first action a buyer must take sits below the
  scoreboard, the tracking section and the budget plan.
- In the budget table the *Why* column is squeezed to a few characters per line and runs out of its cell.
- Status marks are emoji; where the font is missing they show as empty boxes.
- Actions can only be recorded from the command line, which buyers do not use.
- Uploading and reading are separate pages with no shared context; there is no way to move between
  sites or sections without going back to the home page.
- On a phone the scoreboard and budget tables run off the screen.

## Boundary

- No login of its own: who can reach the pages is decided in front of the server.
- Nothing in the pages changes a live ad account. The budget plan is a proposal a person applies in Ads Manager.
- The analysis, the rules and the budget-cap guarantees are unchanged by the interface.
- Choices that are not settled are listed in `adlab/web/requirements.json` and on the Feedback page.

## History

- 2026-11-17, first version: the daily brief rendered as one long document per buyer, with a separate upload page.
- 2026-11-17, redesign through the UI design workflow, first as a prototype on sandbox data. The
  owner's answer was "No need to separate", so the redesign replaced the first pages the same day.
  The problems listed above are what it was built to fix.
- 2026-11-18, languages: a switch at the foot of the list of sites; every text of the pages and of the
  daily analysis goes through a translation layer, with Simplified Chinese and Latin American Spanish
  as the first two catalogues. The guides and the training material are still English only.
- 2026-11-18, "Add a site" at the end of the list of sites, with removal limited to sites that have
  nothing stored. Caps and margins deliberately stay out of the form: they are the owner's decisions
  and keep their own path.
