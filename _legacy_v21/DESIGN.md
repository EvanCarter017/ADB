# adlab team pages: design record

Written from the built pages in `adlab/web/` (2026-11-17). Product facts are in `PRODUCT.md`; choices
still open are in `adlab/web/requirements.json`.

## What kind of surface this is

**Operate.** People come to do a morning job beside Ads Manager and leave. So the interface is first a
plain working tool: a rail to move between sites, tabs inside a site, tables, standard buttons and
forms. Nothing has to be learned before it can be used.

Light theme only, chosen from the scene of use: daytime, at a desk, next to Ads Manager's white screen.

## The one thing that is this product's own

**The stage track.** Six segments, pale to deep green, for the six stages from a new pixel to scaling
(Setup, Seeding, Learning, Stabilising, Consistent sales, Scaling). The current stage is the tall
segment. When tracking fails, the stage the *reported* numbers would give is drawn as outlines, so the
gap between "what Meta says" and "what can be trusted" is visible.

It appears three times at three sizes: the stage board on the Team page (five sites on one scale), the
site header, and as a numbered square in the rail. Everything else is conventional on purpose.

A second, smaller device: the **evidence bars** in the budget plan. Two bars per ad set (chance of
beating target, chance of breaking even) with ticks at the lines where the plan changes its mind
(80% to raise; 20% to lower, 5% to stop).

## Colour, by job

| Token | Value | Job |
|---|---|---|
| `--rail` | `#10362b` | The shell: navigation rail and phone top bar |
| `--ground` / `--panel` | `#eef2ef` / `#ffffff` | Page ground (green-grey tint) and work surfaces |
| `--ink`, `--ink-2`, `--ink-3` | `#13201a`, `#3f4e47`, `#5a6962` | Text: primary, secondary, quiet (all ≥ 4.5:1 on both surfaces) |
| `--brand` | `#1a6a4d` | Primary buttons, selected tab, "raise", focus |
| `--s0` … `--s5` | grey, then four greens to `#0c573a` | The six stages |
| `--fail` | `#b42318` | Tracking fails, stop, below breakeven |
| `--warn` | `#8a5300` | Needs a look: lower, weakest step, something missing |

Rule: **colour marks exceptions.** A check that passes is quiet grey with a tick; only what needs
attention is red or amber, and always with an icon and a word, never colour alone. Green is free to
mean progress and action because "fine" does not use it.

## Type

IBM Plex Sans, served from the application's own folder (weights 400, 500, 600), so every visitor and
every screenshot sees the same letters and the same tabular figures. One family for everything.

Fixed scale in rem: 11, 12, 13, 14 (interface text), 16, 19, 23 (page title). Numbers in tables use
tabular figures and align right. Sentence case everywhere; no all-caps labels.

## Layout

- **Rail** (244 px, sticky): Team, the sites (stage number, name, domain, open actions for today,
  a mark when tracking fails), a quiet "Add a site" at the end of that list, Trainee, Feedback.
- **Team**: summary line, stage board, owner decisions, funnel side by side, creative patterns, uploads.
- **Site**: a header that never changes between tabs (buyer, site, stage track with this stage's
  focus, tracking state, budget against cap, 7-day ROAS against breakeven), then seven tabs. The site
  opens on **Today**: the actions, in priority order, with the scoreboard beside them.
- Panels are bordered, not shadowed. Only the note composer and the toast float, and they use shadow only.

Breakpoints change structure, never type size:

| Width | Change |
|---|---|
| ≤ 1320 px | Stage names in the board header become numbers |
| ≤ 1180 px | Side columns move under the main column |
| ≤ 1150 px | The stage board becomes one block per site |
| ≤ 900 px | The rail becomes a drawer behind a menu button; a top bar carries the sandbox label |
| ≤ 520 px | The scoreboard drops its 3-day column |

## Components and their states

| Component | States |
|---|---|
| Action | open, expanded (Why / Do / Learn), done (struck, Undo), not doing (reason shown, Reopen), reason form with validation |
| Button | default, hover, active, focus-visible, disabled; primary only for the one committing action in a form |
| Chip | neutral, brand, warn, fail; always text, icon when it carries a state |
| Check / upload result | passes (quiet), check (amber), fails or refused (red), each with its fix |
| Forms | label above, error under the field with what to do, focus moves to the field in error |
| Empty states | say what will appear and what makes it appear |
| Add a site | a page, not a dialog: three fields, each with its own message; what the server refuses (a store already listed) appears under its field and the form keeps what was typed; beside it, what happens next. On success the new site opens on its Upload tab |
| Remove this site | offered in the header of a site only while nothing is stored for it; no confirmation, the toast carries Undo |
| Toast | names the result; carries Undo for anything that removes or closes something |

**Language switch.** A plain select at the foot of the rail, each language under its own name
(English, 中文, Español), so it can be found by someone who cannot read the current one. The choice
is the visitor's and is remembered in their browser; the pages redraw in place. Text length differs
(Spanish runs about a quarter longer, Chinese shorter), so labels were checked in all three at every
breakpoint.

Keyboard: skip link, visible focus ring, arrow keys across tabs, Escape closes the drawer, the reason
form and the note composer; focus returns to the control that opened them.

Motion: 150–220 ms, only to show a change (chevron turn, drawer, a new upload result settling). None
when the system asks for reduced motion.

## Copy

Plain words in the product's own vocabulary ("Done", "Not doing", "Record decision", "Purchases per
click"). Every refusal says what to do next. Dates are written "16 Nov"; money with the currency sign.

## Trade-offs taken, on purpose

- The Web Interface Guidelines ask for Title Case on headings and buttons. Sentence case is used
  instead, throughout, because the team reads it as instruction text and several readers are not
  native English speakers.
- Figures are written one way in every language (1,234.50, $ before the amount), so a number in the
  pages is the number in the brief and in Ads Manager. Dates follow the language.
- Chinese is set in the reader's own system face: a web font for it would weigh megabytes. Figures and
  Latin words inside Chinese text stay in Plex.
- Filters inside a tab (creative verdict, tag type) are not in the address; tabs and sites are.
- Impeccable's command-line engine was not run (it would download a separate program); its written
  guidance was followed directly.

## How it works underneath

The pages are static files plus one request for data. `api/data` returns everything a visitor may see,
built from the last saved analysis with today's decisions, notes, uploads and forecasts laid over it.
Every change is one small POST; after it the pages ask for the data again and redraw, so what is on
screen is always what is stored. Nothing is kept in the browser except the trainee's draft answer and
the name used for forecasts.

States that had to be designed, not just the full sandbox: a workspace with no analysis yet (the
board lists the buyers, each site opens on Upload), a site without data beside sites with data, a
recommendation replaced by a newer run, a server that cannot be reached (message with Try again), a
change that is refused (the toast says why).

## Files

| File | What it is |
|---|---|
| `adlab/web/index.html`, `app.css`, `app.js` | The pages. No build step, no outside requests |
| `adlab/web/fonts/` | IBM Plex Sans (SIL Open Font License, `fonts/OFL.txt`) |
| `adlab/web/requirements.json` | The open design choices shown on the Feedback page |
| `adlab/webdata.py` | Builds what the pages show |
| `adlab/portal.py` | Serves the files, the data, the changes, uploads, and the brief as one document |
| `adlab/sites.py` | Adds a site to `config/buyers.toml` and takes back one with nothing stored |
| `adlab/i18n.py`, `adlab/locale/`, `adlab/web/lang/` | The language layer and its catalogues; `adlab/locale/GLOSSARY.md` fixes the terms |
| `tools/i18n_check.py` | Proves English is unchanged, that only wording depends on the language, and that no text lacks a translation |
| `tests/test_portal.py` | What the server shows and accepts, including private links and limits |
| `tests/browser/` | Headless-browser checks: `run.sh flows` (every form and button), `languages` (switching, layout in Chinese and Spanish), `pseudo` (every screen in a test language, to find text that cannot be translated yet) |
