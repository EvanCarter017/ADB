"""Adding and removing a site without hand-editing ``config/buyers.toml``.

A site here is one buyer with one store, one ad account and one pixel: a ``[[buyer]]`` block in the
config file plus that buyer's folders. Adding appends a block; nothing already in the file is touched.
Removing is only for a site added by mistake: it is refused as soon as anything is stored for the site.

Caps and margins are not set here. They are the owner's decisions and have their own path
(``adlab cap``, ``gross_margin_pct`` in the config file).
"""
from __future__ import annotations

import json
import os
import re
import tomllib
from datetime import date
from pathlib import Path

from . import config
from .config import Buyer
from .i18n import _

MAX_SITES = 40
EXPERIENCE = ("novice", "intermediate", "senior")
_DOMAIN = re.compile(r"(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
_TABLE = re.compile(r"\s*\[")
_BUYER = re.compile(r"\s*\[\[\s*buyer\s*\]\]")

PROFILE_TEMPLATE = """# {name} · coaching profile

Maintained by Claude after each daily review. The scorecard in the daily brief is automatic;
this file is the human-readable memory of how this buyer works and what they are practising.

- Site: {site}
- Experience: {experience}
- Started with the system: {today}

## Strengths
- (to be observed)

## Recurring patterns to work on
- (to be observed)

## Current focus (one thing at a time)
- (set after the first week of data)

## Log
- {today}: profile created.
"""

INBOX_README = """Drop today's files for {name} in this folder. File names do not matter.

Every day
  1. Meta Ads export  - saved report "adlab daily", last 7 days, ad level, broken down by day (CSV or XLSX)
  2. WooCommerce orders export - last 7 days (CSV)
Once a week
  3. Site behaviour export (GA4 landing-page report, last 7 days, with the Date dimension)
When something is new
  4. Each new image / video, named starting with its creative code, e.g. C012_ingredient-story.mp4
  5. Optional: notes.txt saying what you changed in the account and why

Full instructions: docs/02-daily-upload-guide.md
Files that cannot be read are moved to _rejected/ with a .reason.txt explaining the fix.
"""

BLOCK = """
[[buyer]]
id = {id}
name = {name}
site = {site}
ad_account_id = ""
pixel_id = ""
timezone = "UTC"
experience = {experience}
# gross_margin_pct = 0.60   # <- set the real figure and remove the '#'; until then the margin is ASSUMED and flagged
product = {product}
"""


class Refused(ValueError):
    """A request that cannot be carried out, in words for the person: which field, what to do, HTTP status."""

    def __init__(self, field: str, message: str, code: int = 400):
        super().__init__(message)
        self.field, self.message, self.code = field, message, code


def clean_name(raw) -> str:
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", str(raw or "")).split())[:40].strip()


def clean_site(raw) -> str:
    """'https://www.Store.Example/shop?x=1' -> 'store.example'. People paste whatever is in the address bar."""
    s = re.sub(r"^[a-z][a-z0-9+.-]*://", "", str(raw or "").strip().lower())
    return re.split(r"[/?#:\s]", s, maxsplit=1)[0].strip(".").removeprefix("www.")


def _file(cfg) -> Path:
    return cfg.root / "config" / "buyers.toml"


def _folders(cfg, buyer_id: str):
    """(folder, the one file this module writes into it)."""
    return ((cfg.inbox / buyer_id, "README.txt"), (cfg.creatives / buyer_id, None), (cfg.buyers_dir / buyer_id, "profile.md"))


def _write(path: Path, text: str) -> None:
    tomllib.loads(text)  # never leave a file the next run cannot read
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _on_file(cfg) -> list[Buyer]:
    try:
        return config.load_buyers(_file(cfg))
    except ValueError as e:  # includes a file that is not valid TOML
        raise Refused("", _("The list of sites on the server cannot be read, so nothing was changed. Tell Claude: "
                            "config/buyers.toml needs a look ({error}).", error=e), 500) from None


def next_id(cfg, taken: set[str]) -> str:
    """b6 after b5. An id is never reused while folders of an earlier site with that id are still there."""
    numbers = [int(m.group(1)) for i in taken if (m := re.fullmatch(r"b(\d+)", i))]
    n = max(numbers or [len(taken)]) + 1
    while f"b{n}" in taken or any((d / f"b{n}").exists() for d in (cfg.inbox, cfg.creatives, cfg.buyers_dir, cfg.archive)):
        n += 1
    return f"b{n}"


def prepare(cfg, buyer: Buyer) -> None:
    """The folders a buyer needs, with the upload instructions and an empty coaching profile."""
    (cfg.inbox / buyer.id).mkdir(parents=True, exist_ok=True)
    (cfg.creatives / buyer.id).mkdir(parents=True, exist_ok=True)
    readme = cfg.inbox / buyer.id / "README.txt"
    if not readme.exists():
        readme.write_text(INBOX_README.format(name=buyer.label), encoding="utf-8")
    prof = cfg.buyers_dir / buyer.id / "profile.md"
    if not prof.exists():
        prof.parent.mkdir(parents=True, exist_ok=True)
        prof.write_text(PROFILE_TEMPLATE.format(name=buyer.label, site=buyer.site or "(not set)",
                                                experience=buyer.experience, today=date.today().isoformat()),
                        encoding="utf-8")


def add(cfg, name, site, experience="intermediate") -> Buyer:
    """Append one site to the config file, create its folders, and bring ``cfg.buyers`` up to date."""
    name, site = clean_name(name), clean_site(site)
    if len(name) < 2:
        raise Refused("name", _("Enter the buyer's name."))
    if not _DOMAIN.fullmatch(site):
        raise Refused("site", _("Enter the store's address as a domain, for example store.example."))
    if experience not in EXPERIENCE:
        raise Refused("experience", _("Choose one of the three levels."))
    current = _on_file(cfg)
    for b in current:
        if b.site.strip().lower() == site:
            raise Refused("site", _("This store is already in the list, under {name}.", name=b.label), 409)
    if len(current) >= MAX_SITES:
        raise Refused("", _("There are already {count} sites, the most these pages take. Tell Claude if more are needed.", count=len(current)), 409)
    bid = next_id(cfg, {b.id for b in current})
    products = {b.product for b in current}
    product = products.pop() if len(products) == 1 else ""  # one product line across every site: the new one shares it
    q = lambda v: json.dumps(v, ensure_ascii=False)  # a JSON string is a valid TOML basic string
    path = _file(cfg)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    block = BLOCK.format(id=q(bid), name=q(name), site=q(site), experience=q(experience), product=q(product))
    _write(path, text.rstrip("\n") + "\n" + block if text.strip() else block.lstrip("\n"))
    cfg.buyers = _on_file(cfg)
    prepare(cfg, cfg.buyer(bid))
    return cfg.buyer(bid)


def is_empty(cfg, con, buyer_id: str) -> bool:
    """True while nothing has been stored for the site: no upload, note, forecast or analysis, no file of its own."""
    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        columns = [c[1] for c in con.execute(f'PRAGMA table_info("{table}")')]
        if "buyer_id" in columns and con.execute(f'SELECT 1 FROM "{table}" WHERE buyer_id=? LIMIT 1', (buyer_id,)).fetchone():
            return False
    for folder, ours in _folders(cfg, buyer_id):
        if folder.is_dir() and any(p.is_file() and p.name != ours for p in folder.rglob("*")):
            return False
    return True


def remove(cfg, con, buyer_id: str) -> Buyer:
    """Take a site that has nothing stored back out of the config file. Everything else in the file stays as written."""
    current = _on_file(cfg)
    index = next((i for i, b in enumerate(current) if b.id == buyer_id), None)
    if index is None:
        raise Refused("", _("That site is no longer there."), 404)
    if not is_empty(cfg, con, buyer_id):
        raise Refused("", _("This site already has uploads, notes or analysis, so it stays on the record. "
                            "Ask Claude to retire it."), 409)
    path = _file(cfg)
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    tables = [i for i, line in enumerate(lines) if _TABLE.match(line)]
    blocks = [i for i in tables if _BUYER.match(lines[i])]
    unsafe = Refused("", _("The site could not be taken out of config/buyers.toml safely, so nothing was changed. Ask Claude to remove it."), 500)
    if len(blocks) != len(current):
        raise unsafe
    start = blocks[index]
    end = next((i for i in tables if i > start), len(lines))
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith("#")):
        end -= 1  # comments and blank lines after the block's last setting lead into what follows: they stay
    if start > 0 and not lines[start - 1].strip():
        start -= 1
    new = "".join(lines[:start] + lines[end:])
    before, after = tomllib.loads(text), tomllib.loads(new)
    expected = [b for b in before.get("buyer", []) if b.get("id") != buyer_id]
    if after.get("buyer", []) != expected or {k: v for k, v in after.items() if k != "buyer"} != {k: v for k, v in before.items() if k != "buyer"}:
        raise unsafe
    gone = current[index]
    _write(path, new)
    cfg.buyers = _on_file(cfg)
    for folder, ours in _folders(cfg, buyer_id):
        if ours:
            (folder / ours).unlink(missing_ok=True)
        if folder.is_dir():
            for sub in sorted((p for p in folder.rglob("*") if p.is_dir()), reverse=True):
                _rmdir(sub)
            _rmdir(folder)
    return gone


def _rmdir(folder: Path) -> None:
    try:
        folder.rmdir()
    except OSError:
        pass  # not empty after all: leave it
