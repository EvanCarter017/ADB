"""Languages.

English is the language of the source code. Every other language is a catalogue,
``adlab/locale/<code>.json``, that maps an English text to its translation; a text without an entry
stays English. Adding a language is adding a catalogue (and its twin for the pages,
``adlab/web/lang/<code>.json``) and listing the code under ``[general] languages`` in the settings.

    _("Raise {name} to {amount}/day", name=n, amount=m)   translate, then fill in
    n_("{n} day", "{n} days", n)                           the same, choosing by number
    N_("Seeding")                                          only mark a text in a table; translate it where
                                                           it is used, with _(value)

The language in force is set around a piece of work with ``use("zh")``. The daily run produces its text
once per language that way; the pages ask for the language their visitor chose.

``xx`` is a test language: it swaps every translated letter for an accented look-alike, so text that
never went through ``_`` stands out as plain letters, and ``plain()`` turns the result back into
English to prove that nothing but the wording depends on the language.
"""
from __future__ import annotations

import contextvars
import json
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from string import Formatter

LOCALE = Path(__file__).resolve().parent / "locale"
DEFAULT = "en"
PSEUDO = "xx"
# Each language under its own name, as the language switch shows it; `locale` is what the browser formats dates with.
LANGUAGES = {
    "en": {"name": "English", "locale": "en-GB"},
    "zh": {"name": "中文", "locale": "zh-CN"},
    "es": {"name": "Español", "locale": "es"},
}

_lang = contextvars.ContextVar("adlab_lang", default=DEFAULT)
_PLAIN = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_MARKED = "àḃćďéḟĝĥíĵķĺḿńóṕɋŕśťúṽẃẍýźÀḂĆĎÉḞĜĤÍĴĶĹḾŃÓṔɊŔŚŤÚṼẂẌÝŹ"
_TO_MARKED = str.maketrans(_PLAIN, _MARKED)
_TO_PLAIN = str.maketrans(_MARKED, _PLAIN)


@lru_cache(maxsize=None)
def catalog(code: str) -> dict:
    path = LOCALE / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def known(code: str) -> bool:
    return code == DEFAULT or code == PSEUDO or (code in LANGUAGES and (LOCALE / f"{code}.json").exists())


def enabled(cfg) -> list[str]:
    """English first, then the languages the settings ask for that have a catalogue."""
    extra = [c for c in cfg.settings["general"].get("languages", []) if c != DEFAULT and c != PSEUDO and known(c)]
    return [DEFAULT] + list(dict.fromkeys(extra))


def written(cfg) -> list[str]:
    """The further languages the daily run words the analysis in: the enabled ones, and the test language
    when the settings switch it on (``pseudo_language = true``, for checking only)."""
    return enabled(cfg)[1:] + ([PSEUDO] if cfg.settings["general"].get("pseudo_language") else [])


def pick(cfg, wanted: str | None) -> str:
    """The language to answer a visitor in: the one they asked for if it is enabled, else the workspace default."""
    langs = enabled(cfg)
    if wanted in langs or (wanted == PSEUDO and cfg.settings["general"].get("pseudo_language")):
        return wanted
    first = cfg.settings["general"].get("default_language", DEFAULT)
    return first if first in langs else DEFAULT


def current() -> str:
    return _lang.get()


@contextmanager
def use(code: str | None):
    token = _lang.set(code if code and known(code) else DEFAULT)
    try:
        yield
    finally:
        _lang.reset(token)


def _mark(template: str) -> str:
    """Accent the letters of a template, leaving its {placeholders} as they are."""
    out = []
    for text, field, spec, conv in Formatter().parse(template):
        out.append(text.replace("{", "{{").replace("}", "}}").translate(_TO_MARKED))
        if field is not None:
            out.append("{" + field + (f"!{conv}" if conv else "") + (f":{spec}" if spec else "") + "}")
    return "".join(out)


def plain(text: str) -> str:
    """Undo the test language: what the same text would have been in English."""
    return text.translate(_TO_PLAIN)


def _(text: str, /, **values) -> str:
    code = _lang.get()
    if code == PSEUDO:
        return _mark(text).format(**values) if values else text.translate(_TO_MARKED)
    if code != DEFAULT:
        text = catalog(code).get(text, text)  # an empty translation is allowed: Chinese puts no space between sentences
    return text.format(**values) if values else text


def n_(one: str, many: str, n, /, **values) -> str:
    """Singular or plural by ``n``, which is also available to the text as {n}."""
    return _(one if n == 1 else many, n=n, **values)


def N_(text: str) -> str:
    return text
