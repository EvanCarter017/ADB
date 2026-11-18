"""On-site behaviour export loader (GA4-style: landing page / device / source rows with sessions)."""
from __future__ import annotations

import re

from .. import util
from ..i18n import _

SUMS = ["sessions", "users", "engaged_sessions", "views", "view_item", "add_to_cart", "begin_checkout", "purchases", "revenue"]


def _rate(v) -> float | None:
    x = util.parse_num(v)
    if x is None:
        return None
    return x / 100.0 if x > 1.0 or "%" in str(v) else x


def _seconds(v) -> float | None:
    s = str(v or "").strip()
    if not s:
        return None
    if ":" in s:
        try:
            sec = 0.0
            for p in s.split(":"):
                sec = sec * 60 + float(p)
            return sec
        except ValueError:
            return None
    m = re.fullmatch(r"(?:(\d+)\s*m)?\s*(?:(\d+(?:\.\d+)?)\s*s)?", s)
    if m and (m.group(1) or m.group(2)):
        return float(m.group(1) or 0) * 60 + float(m.group(2) or 0)
    return util.parse_num(s)


def _preamble_range(preamble: list[str]) -> tuple[str | None, str | None]:
    start = end = None
    for line in preamble:
        m = re.search(r"start[ _]date\D*(\d{4}-?\d{2}-?\d{2})", line, re.I)
        if m:
            start = util.parse_date(m.group(1))
        m = re.search(r"end[ _]date\D*(\d{4}-?\d{2}-?\d{2})", line, re.I)
        if m:
            end = util.parse_date(m.group(1))
    return start, end


def load(cfg, con, buyer, path, headers, rows, fmap, preamble, res) -> None:
    from . import IngestError

    def col(row, fld):
        h = fmap.get(fld)
        return row.get(h, "") if h else ""

    p_start, p_end = _preamble_range(preamble)
    if "date" not in fmap and not (p_start and p_end):
        raise IngestError(_(
            "This behaviour export has no Date column and no date range in its header lines, so I cannot tell "
            "which day(s) it covers. Add the 'Date' dimension to the report, or export from GA4 so the "
            "'# Start date / # End date' lines are included."
        ))

    merged: dict[tuple, dict] = {}
    for row in rows:
        first = str(next(iter(row.values()), "")).strip().lower()
        if first in {"total", "totals", "grand total"}:
            continue
        if "date" in fmap:
            day = util.parse_date(col(row, "date"))
            if not day:
                continue
            ds = de = day
        else:
            ds, de = p_start, p_end
        key = (ds, de, util.clean_text(col(row, "landing_page")).split("?")[0], util.clean_text(col(row, "device"), 40).lower(),
               util.clean_text(col(row, "source_medium"), 120).lower())
        rec = merged.setdefault(key, {f: 0.0 for f in SUMS} | {"_bounce_w": 0.0, "_eng_w": 0.0, "_w": 0.0})
        sessions = util.num0(col(row, "sessions"))
        for f in SUMS:
            rec[f] += util.num0(col(row, f))
        if "engaged_sessions" not in fmap:
            er = _rate(col(row, "engagement_rate"))
            if er is not None:
                rec["engaged_sessions"] += er * sessions
        br = _rate(col(row, "bounce_rate"))
        if br is not None:
            rec["_bounce_w"] += br * sessions
            rec["_w"] += sessions
        sec = _seconds(col(row, "avg_engagement_sec"))
        if sec is not None:
            rec["_eng_w"] += sec * sessions

    if not merged:
        raise IngestError(_("No usable rows in the behaviour export."))

    # A second export of the same days with other dimensions (say, without Device) must replace the
    # first one, not sit next to it and double the sessions.
    for ds, de in {(k[0], k[1]) for k in merged}:
        con.execute("DELETE FROM behavior WHERE buyer_id=? AND date_start=? AND date_end=?", (buyer.id, ds, de))
    for (ds, de, lp, dev, sm), rec in merged.items():
        s = rec["sessions"]
        if rec["_w"] > 0:
            bounce = rec["_bounce_w"] / rec["_w"]
        elif s > 0 and rec["engaged_sessions"] > 0:
            bounce = max(0.0, 1 - rec["engaged_sessions"] / s)
        else:
            bounce = None
        avg_sec = rec["_eng_w"] / s if s > 0 and rec["_eng_w"] > 0 else None
        con.execute(
            "INSERT OR REPLACE INTO behavior (buyer_id, date_start, date_end, landing_page, device, source_medium, "
            "sessions, users, engaged_sessions, bounce_rate, avg_engagement_sec, views, view_item, add_to_cart, "
            "begin_checkout, purchases, revenue, src_file) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (buyer.id, ds, de, lp, dev, sm, s, rec["users"], rec["engaged_sessions"], bounce, avg_sec, rec["views"],
             rec["view_item"], rec["add_to_cart"], rec["begin_checkout"], rec["purchases"], rec["revenue"], path.name),
        )

    starts = sorted(k[0] for k in merged)
    ends = sorted(k[1] for k in merged)
    res.rows, res.date_min, res.date_max = len(merged), starts[0], ends[-1]
    dims = [d for d in ("landing_page", "device", "source_medium") if d in fmap]
    if dims:
        # what the rows are broken down by; English shows the field names themselves
        names = {"landing_page": _("landing_page"), "device": _("device"), "source_medium": _("source_medium")}
        res.message = _("{count} rows by {dimensions}", count=len(merged), dimensions=_(" × ").join(names[d] for d in dims))
    else:
        res.message = _("{count} rows by site total", count=len(merged))
    if "date" not in fmap and p_start != p_end:
        res.warnings.append(_(
            "No Date column: stored as one block for {start} → {end}. Add the 'Date' dimension for daily trends.",
            start=p_start, end=p_end
        ))
    if "landing_page" not in fmap:
        res.warnings.append(_("No landing-page column: page-level diagnosis is not possible with this export."))
