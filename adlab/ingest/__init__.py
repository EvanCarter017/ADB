"""Inbox processing: recognise each dropped file, load it, archive it, and say what happened.

Design rules
- Buyers upload raw platform exports. The file NAME does not matter; the columns decide what it is.
- Loading is idempotent: the same ad/day or order can arrive many times, the latest version wins.
- A file that cannot be used is moved to ``_rejected/`` next to a plain-language reason and fix.
- Every verdict (message, warning, reason for a rejection) is worded where it is created, in the language
  in force (``adlab.i18n``). What happens to a file never depends on that wording: ``kind`` and ``status`` say it.
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import util
from ..config import Buyer, Config
from ..i18n import _
from . import readers

MEDIA_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".mov", ".webm", ".m4v"}
NOTE_EXT = {".txt", ".md"}


@dataclass
class Result:
    name: str
    buyer_id: str
    kind: str = "unknown"
    status: str = "ok"  # ok | warn | error | duplicate
    message: str = ""
    rows: int = 0
    date_min: str | None = None
    date_max: str | None = None
    warnings: list[str] = field(default_factory=list)

    def line(self) -> str:
        mark = {"ok": "OK  ", "warn": "WARN", "error": "FAIL", "duplicate": "DUP "}.get(self.status, self.status)
        span = f" [{self.date_min} → {self.date_max}]" if self.date_min else ""
        out = f"  {mark} {self.buyer_id}/{self.name}: {self.kind}{span} {self.message}".rstrip()
        for w in self.warnings:
            out += f"\n         - {w}"
        return out


class IngestError(Exception):
    """Raised with a message a buyer can act on."""


def build_map(headers: list[str], aliases: dict[str, list[str]]) -> dict[str, str]:
    """internal field -> original header, using the alias lists in config/columns.toml."""
    normed: dict[str, str] = {}
    for h in headers:
        normed.setdefault(util.norm_header(h), h)
    out: dict[str, str] = {}
    for fld, names in aliases.items():
        for alias in names:
            if alias.startswith("*"):
                suffix = alias[1:].strip()
                hit = next((orig for n, orig in normed.items() if n == suffix or n.endswith(" " + suffix)), None)
            else:
                hit = normed.get(alias)
            if hit:
                out[fld] = hit
                break
    return out


def detect_kind(headers: list[str], columns: dict) -> tuple[str | None, dict[str, str]]:
    meta = build_map(headers, columns.get("meta", {}))
    if "spend" in meta and "impressions" in meta:
        return "meta", meta
    woo = build_map(headers, columns.get("woo", {}))
    if "order_id" in woo and "created" in woo and ("status" in woo or "total" in woo):
        return "woo", woo
    beh = build_map(headers, columns.get("behavior", {}))
    if "sessions" in beh:
        return "behavior", beh
    return None, {}


def _inbox_files(folder: Path) -> list[Path]:
    if not folder.exists():
        return []
    out = []
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.name.startswith(".") or p.suffix.lower() in {".part", ".tmp", ".crdownload"}:
            continue
        rel = p.relative_to(folder).parts
        if any(part.startswith("_") for part in rel[:-1]):
            continue
        if p.name.lower() in {"readme.md", "readme.txt"}:
            continue
        out.append(p)
    return out


def _archive_path(cfg: Config, buyer_id: str, name: str, now: datetime) -> Path:
    folder = cfg.archive / buyer_id / now.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{now.strftime('%H%M%S')}_{name}"


def _reject(path: Path, reason: str) -> None:
    folder = path.parent / "_rejected" if path.parent.name != "_rejected" else path.parent
    folder.mkdir(exist_ok=True)
    target = folder / path.name
    if target.exists():
        target = folder / f"{datetime.now().strftime('%H%M%S')}_{path.name}"
    shutil.move(str(path), str(target))
    (folder / (target.name + ".reason.txt")).write_text(reason + "\n", encoding="utf-8")


def ingest_file(cfg: Config, con, buyer: Buyer, path: Path, now: datetime | None = None) -> Result:
    """Load one file. Never raises for bad input: the Result carries the explanation."""
    from . import behavior, creatives, meta, woo  # local import: avoids a cycle

    now = now or datetime.now()
    res = Result(name=path.name, buyer_id=buyer.id)
    ext = path.suffix.lower()
    sha = util.sha256_file(path)

    prior = con.execute(
        "SELECT ingested_at, kind FROM files WHERE sha=? AND buyer_id=? AND status IN ('ok','warn')", (sha, buyer.id)
    ).fetchone()
    if prior:
        res.kind, res.status = prior["kind"], "duplicate"
        res.message = _("identical file already loaded on {when} - skipped", when=prior["ingested_at"][:16])
        path.unlink()
        return res

    try:
        if ext in MEDIA_EXT:
            res.kind = "creative"
            creatives.load(cfg, con, buyer, path, sha, now, res)
        elif ext in NOTE_EXT and path.stem.lower().startswith("note"):
            res.kind = "note"
            text = path.read_text(encoding="utf-8", errors="replace").strip()
            if text:
                con.execute(
                    "INSERT INTO notes (buyer_id, date, author, text, created_at) VALUES (?,?,?,?,?)",
                    (buyer.id, now.date().isoformat(), buyer.id, text, now.isoformat(timespec="seconds")),
                )
            res.rows = 1
            res.message = _("note saved")
            shutil.move(str(path), str(_archive_path(cfg, buyer.id, path.name, now)))
        elif ext in readers.TABLE_EXT:
            headers, rows, preamble = readers.read_table(path)
            headers = [h for h in headers if h]
            kind, fmap = detect_kind(headers, cfg.columns)
            if kind is None:
                found = _(", ").join(headers[:12])  # the file's own column labels, as typed
                if len(headers) > 12:
                    found = _("{columns} …", columns=found)
                raise IngestError(_(
                    "I could not tell what this file is. Expected one of: a Meta Ads export "
                    "(needs 'Amount spent' and 'Impressions'), a WooCommerce orders export (needs an order id, "
                    "a date and a status or total), or a site-behaviour export (needs 'Sessions'). "
                    "Columns found: {columns}. "
                    "See docs/02-daily-upload-guide.md.", columns=found))
            res.kind = kind
            if not rows:
                raise IngestError(_("The file has a header but no data rows. Check the date range of the export."))
            if kind == "meta":
                meta.load(cfg, con, buyer, path, headers, rows, fmap, res)
                shutil.move(str(path), str(_archive_path(cfg, buyer.id, path.name, now)))
            elif kind == "woo":
                scrubbed = _archive_path(cfg, buyer.id, Path(path.name).stem + ".scrubbed.csv", now)
                woo.load(cfg, con, buyer, path, headers, rows, fmap, res, scrubbed)
                path.unlink()  # the raw file holds customer details; only the scrubbed copy is kept
            else:
                behavior.load(cfg, con, buyer, path, headers, rows, fmap, preamble, res)
                shutil.move(str(path), str(_archive_path(cfg, buyer.id, path.name, now)))
        elif ext:
            raise IngestError(_(
                "File type '{extension}' is not supported. Upload CSV/XLSX exports, "
                "images (png/jpg/webp/gif) or videos (mp4/mov/webm).", extension=ext))
        else:  # a name without an ending
            raise IngestError(_(
                "File type 'none' is not supported. Upload CSV/XLSX exports, "
                "images (png/jpg/webp/gif) or videos (mp4/mov/webm)."))
        if res.warnings and res.status == "ok":
            res.status = "warn"
    except (IngestError, readers.ReadError) as exc:
        con.rollback()
        res.status, res.message = "error", str(exc)
        if path.exists():
            _reject(path, str(exc))
    except Exception as exc:  # a damaged file must cost one file, never the whole day's run
        con.rollback()
        res.status = "error"
        # what Python itself said stays as it is, inside a sentence the buyer can read
        res.message = _("The file could not be read ({error}). It is probably damaged or was "
                        "saved in an unusual format: export it again and upload the fresh download.",
                        error=f"{type(exc).__name__}: {exc}")
        if path.exists():
            _reject(path, res.message)
    # " | " below packs the message and its warnings into one column: storage layout, not text.
    con.execute(
        "INSERT OR REPLACE INTO files (sha, buyer_id, kind, name, rows, date_min, date_max, status, message, ingested_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (sha, buyer.id, res.kind, res.name, res.rows, res.date_min, res.date_max, res.status,
         (res.message + (" | " + " | ".join(res.warnings) if res.warnings else ""))[:2000],
         now.isoformat(timespec="seconds")),
    )
    con.commit()
    return res


def ingest_inbox(cfg: Config, con, buyer_ids: list[str] | None = None, now: datetime | None = None) -> list[Result]:
    """Process every waiting file for the given buyers (default: all)."""
    from . import post

    results: list[Result] = []
    for buyer in cfg.buyers:
        if buyer_ids and buyer.id not in buyer_ids:
            continue
        files = _inbox_files(cfg.inbox / buyer.id)
        touched: list[Result] = []
        for path in files:
            r = ingest_file(cfg, con, buyer, path, now)
            results.append(r)
            if r.status in ("ok", "warn"):
                touched.append(r)
        if touched:
            post.after_ingest(cfg, con, buyer, touched)
            con.commit()
    return results
