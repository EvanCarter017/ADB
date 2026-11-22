"""Languages layer for Peptides Ad Brain V2.1.

Defaults to Simplified Chinese (``zh``) for full cross-border Peptides operations while keeping
internal calculation keys language-independent.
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
LANGUAGES = {
    "en": {"name": "English", "locale": "en-GB"},
    "zh": {"name": "中文", "locale": "zh-CN"},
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
    extra = [c for c in cfg.settings["general"].get("languages", []) if c != DEFAULT and c != PSEUDO and known(c)]
    return [DEFAULT] + list(dict.fromkeys(extra))


def written(cfg) -> list[str]:
    return enabled(cfg)[1:] + ([PSEUDO] if cfg.settings["general"].get("pseudo_language") else [])


def pick(cfg, wanted: str | None) -> str:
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
    out = []
    for text, field, spec, conv in Formatter().parse(template):
        out.append(text.replace("{", "{{").replace("}", "}}").translate(_TO_MARKED))
        if field is not None:
            out.append("{" + field + (f"!{conv}" if conv else "") + (f":{spec}" if spec else "") + "}")
    return "".join(out)


def plain(text: str) -> str:
    return text.translate(_TO_PLAIN)


def _(text: str, /, **values) -> str:
    code = _lang.get()
    if code == PSEUDO:
        return _mark(text).format(**values) if values else text.translate(_TO_MARKED)
    if code != DEFAULT:
        text = catalog(code).get(text, text)
    return text.format(**values) if values else text


def n_(one: str, many: str, n, /, **values) -> str:
    return _(one if n == 1 else many, n=n, **values)


def N_(text: str) -> str:
    return text
