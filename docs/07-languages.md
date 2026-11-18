# Languages

English is the default and the language everything is stored in. The pages and the text of the daily
analysis are also offered in the languages listed under `[general] languages` in `config/settings.toml`
(Chinese and Spanish to begin with). A visitor picks a language in the pages; the choice is remembered in
their browser. `default_language` is what a new visitor sees.

## How it works

- **English lives in the code.** Every text a person reads is written in English where it is produced
  and passed through a translate function. A language is a catalogue that maps each English text to its
  translation: `adlab/locale/<code>.json` for the analysis, `adlab/web/lang/<code>.json` for the pages.
  A text without an entry stays English.
- **The daily run words the analysis once per language.** The numbers are computed the same way each
  time; only the wording differs. English goes to `reports/<date>/` and the database as before, each
  further language to `reports/<date>/<code>/`. Decisions recorded in the pages belong to the
  recommendation, not to a language.
- **What stays as typed:** names of campaigns, ad sets and ads, notes, decisions, feedback. Numbers and
  money are written the same way in every language (1,234.50), so a figure in the pages always matches
  the figure in the brief. Dates in the pages follow the language.
- **Not translated:** the command line, the database, and what Claude reads (`*.facts.json` in English).
  An upload is answered in the language of the person uploading, and that answer is what is kept.

## Adding a language

1. Add it to `LANGUAGES` in `adlab/i18n.py` (its name in the language itself, and its browser locale).
2. `python3 tools/i18n_check.py keys --dump /tmp/texts` writes every text; translate into
   `adlab/locale/<code>.json` and `adlab/web/lang/<code>.json`, keeping every `{placeholder}`.
3. `python3 tools/i18n_check.py keys` must report nothing missing.
4. Add the code to `languages` in `config/settings.toml`; the next daily run writes it.
   `python -m adlab translate` writes it for the last analysed day without waiting.

Use the words Meta Ads Manager itself shows in that language (ad set, learning phase, ROAS, cost per
purchase), so that what the brief says matches the screen the buyer has open.

## Writing text in the Python code

```python
from .i18n import N_, _, n_

_("Raise {name} from {old} to {new} a day", name=n, old=money(a, cur), new=money(b, cur))
n_("{n} ad set", "{n} ad sets", count)                # {n} is filled in for you
util.plural(x, "{n} purchase", "{n} purchases")       # for amounts that may be fractional or missing
STAGE_NAMES = [N_("Setup"), N_("Seeding")]            # a table: mark now, translate when used: _(STAGE_NAMES[i])
```

Rules that keep every language correct:

1. **Whole thoughts.** Translate a sentence or a clause with its numbers as placeholders. Never build a
   sentence from words (`"raise" if up else "lower"` inside another text): write both sentences.
2. **Placeholders have names** that say what they hold (`{campaign}`, `{spend}`, `{days}`), with the
   number formatting inside the text (`{roas:.2f}`) or done before (`money(...)`).
3. **Punctuation and joining words that the code adds are text too.** A full stop appended to a sentence,
   the `"; "` between two findings, `" ("` … `")"`: each goes through `_()`, because Chinese writes
   them differently (。；（）) and puts no space between sentences.
4. **No decision may depend on wording.** Never test `"column" in message` or compare a label. Carry a
   key beside the text (`kind`, `id`) and test that.
5. **Tables at module level are marked with `N_()`** and translated at the moment they are read, because
   the module is imported once and the language changes per request.
6. Names, ids, file names, SQL, log lines and command-line output are not text in this sense.

## Writing text in the pages (`adlab/web/app.js`)

```js
tx('Note saved')                                    // plain string: toasts, titles, anything escaped later
Tx('Budget plan')                                   // the same, escaped for use inside HTML
Tx('Analysis of {date}', { date: dayLong(D.date) }) // values are escaped too
Hx('{count} waiting for the owner', { count: `<a href="#owner">${Txn('{n} decision', '{n} decisions', n)}</a>` })  // values are HTML you built
txn('{n} day', '{n} days', n)  /  Txn(...)          // by number; {n} is filled in
txc('tab', 'Today')  /  Txc(...)                    // one English word with two meanings: name the use
```

The first argument is always a plain quoted string, never a template or a variable, so the texts can be
collected automatically. Static text in `index.html` carries `data-t="English text"` (or `data-t-label` for an
`aria-label`) and is replaced when the language is known. The same rules apply as in Python: whole thoughts, named placeholders, no
decision that depends on wording.

## Checking

```
python3 tools/i18n_check.py english SANDBOX GOLDEN   English output is byte for byte what it was
python3 tools/i18n_check.py pseudo SANDBOX           the analysis in a test language: differs in wording only,
                                                     and lists text that is not translatable yet
python3 tools/i18n_check.py keys                     every text has a translation in every catalogue
```

The test language (`xx`) accents every translated letter. In the pages it is switched on with
`?lang=xx` in the address when `pseudo_language = true` is set under `[general]`; anything still in plain letters
has not been made translatable.
