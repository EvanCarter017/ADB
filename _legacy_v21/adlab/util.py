"""Small parsing and formatting helpers shared by every module."""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timedelta

from .i18n import _

_CURRENCY_SUFFIX = re.compile(r"[(（]\s*[A-Za-z]{3}\s*[)）]\s*$")
_NON_ALNUM = re.compile(r"[\W_]+")  # letters and digits of any script are kept: headers may be Chinese or Spanish


def norm_header(h: str) -> str:
    """'Amount spent (USD)' -> 'amount spent'; '_wc_order_attribution_utm_source' -> 'wc order attribution utm source';
    'Nombre de la campaña' -> 'nombre de la campaña'; '花费金额 (USD)' -> '花费金额'."""
    s = str(h or "").strip().lstrip("﻿")
    s = _CURRENCY_SUFFIX.sub("", s)
    s = _NON_ALNUM.sub(" ", s.lower())
    return s.strip()


_NUM_TOKEN = re.compile(r"[-+]?\d[\d.,]*(?:[eE][-+]?\d+)?")


def parse_num(v) -> float | None:
    """Tolerant number parser: '1,234.50', '$12', '3.2%', '50.00 Daily' -> float; '-', '', text -> None."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s or s in {"-", "--", "—", "N/A", "n/a", "null", "None"}:
        return None
    s = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d)", "", s)  # '1 234,50' -> '1234,50'
    m = _NUM_TOKEN.search(s)
    if not m:
        return None
    neg = (s.startswith("(") and s.endswith(")")) or "-" in s[:m.start()] or "\u2212" in s[:m.start()]
    s = m.group(0).rstrip(".,")
    if s.startswith("-"):
        neg, s = True, s[1:]
    if "," in s and "." in s:
        # whichever separator comes last is the decimal mark
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        # '1,234' / '12,345,678' are thousands; '12,5' is a decimal comma
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


def num0(v) -> float:
    x = parse_num(v)
    return 0.0 if x is None else x


_DATE_FORMATS_ISO = ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d", "%Y.%m.%d")
_DT_TAILS = ("", " %H:%M:%S", " %H:%M", "T%H:%M:%S", "T%H:%M", " %I:%M %p", " %I:%M:%S %p")


def parse_datetime(v, ambiguous: str = "mdy") -> datetime | None:
    """Parse the date/time spellings that Meta, WooCommerce and GA4 exports actually use."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    s = str(v).strip()
    if not s:
        return None
    s = re.sub(r"(?<=:\d{2})(\.\d+)?(Z|[+-]\d{2}:?\d{2})$", "", s)  # drop fractional seconds / UTC offset after a time
    for base in _DATE_FORMATS_ISO:
        for tail in _DT_TAILS:
            try:
                return datetime.strptime(s, base + tail)
            except ValueError:
                pass
    m = re.match(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(.*)$", s)
    if m:
        a, b, y, rest = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
        if ambiguous == "dmy!":      # decided for the whole file: no per-row guessing
            d, mo = a, b
        elif ambiguous == "mdy!":
            mo, d = a, b
        elif a > 12:
            d, mo = a, b
        elif b > 12:
            mo, d = a, b
        elif ambiguous == "dmy":
            d, mo = a, b
        else:
            mo, d = a, b
        try:
            base_dt = datetime(y, mo, d)
        except ValueError:
            return None
        rest = rest.strip()
        if rest:
            for tail in ("%H:%M:%S", "%H:%M", "%I:%M %p", "%I:%M:%S %p"):
                try:
                    t = datetime.strptime(rest, tail)
                    return base_dt.replace(hour=t.hour, minute=t.minute, second=t.second)
                except ValueError:
                    pass
        return base_dt
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%B %d, %Y %I:%M %p", "%b %d, %Y %I:%M %p"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


_SLASH_DATE = re.compile(r"^\s*(\d{1,2})[/.\-](\d{1,2})[/.\-]\d{4}")


def infer_date_order(values) -> tuple[str | None, bool]:
    """Look at a whole column of dates written like 05/11/2026 and decide once whether the day or the
    month comes first. Returns (order or None if nothing settles it, conflict flag)."""
    dmy = mdy = False
    for v in values:
        m = _SLASH_DATE.match(str(v or ""))
        if not m:
            continue
        a, b = int(m.group(1)), int(m.group(2))
        if a > 12:
            dmy = True
        elif b > 12:
            mdy = True
    if dmy and mdy:
        return None, True
    return ("dmy" if dmy else "mdy" if mdy else None), False


def clean_text(v, limit: int = 300) -> str:
    """One-line, control-character-free text for names that come from uploaded files."""
    return re.sub(r"[\x00-\x1f\x7f\u2028\u2029]+", " ", str(v or "")).strip()[:limit]


def parse_date(v, ambiguous: str = "mdy") -> str | None:
    dt = parse_datetime(v, ambiguous)
    return dt.date().isoformat() if dt else None


def d(iso: str) -> date:
    return date.fromisoformat(iso)


def shift(iso: str, days: int) -> str:
    return (d(iso) + timedelta(days=days)).isoformat()


def days_between(a: str, b: str) -> int:
    """b - a in days."""
    return (d(b) - d(a)).days


def daterange(start: str, end: str) -> list[str]:
    n = days_between(start, end)
    return [shift(start, i) for i in range(n + 1)] if n >= 0 else []


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_email(email: str, salt: str) -> str:
    return hashlib.sha256((salt + "|" + email.strip().lower()).encode()).hexdigest()[:16]


def div(a, b) -> float | None:
    """Safe ratio: None when the denominator is missing or zero (never a fake 0)."""
    if a is None or b is None or b == 0:
        return None
    return a / b


# ---- formatting ------------------------------------------------------------

def money(x, cur: str = "$", dp: int = 2) -> str:
    if x is None:
        return "–"
    if abs(x) >= 1000:
        return f"{cur}{x:,.0f}"
    return f"{cur}{x:,.{dp}f}"


def pct(x, dp: int = 1) -> str:
    return "–" if x is None else f"{x * 100:.{dp}f}%"


def plural(n, one: str, many: str) -> str:
    """plural(n, "{n} purchase", "{n} purchases") -> '1 purchase', '0 purchases', '12 purchases', in the language in force.
    Both texts are written out so that each language can word them in its own way."""
    n = 0 if n is None else n
    return _(one if round(n) == 1 else many, n=f"{n:.0f}")


def prob(x) -> str:
    """Probability as words a reader will not misread: never '0%' or '100%'."""
    if x is None:
        return "–"
    if x < 0.01:
        return _("under 1%")
    if x > 0.99:
        return _("over 99%")
    return f"{x * 100:.0f}%"


def num(x, dp: int = 0) -> str:
    if x is None:
        return "–"
    return f"{x:,.{dp}f}"


def ratio(x, dp: int = 2) -> str:
    return "–" if x is None else f"{x:.{dp}f}"


def delta(now, before) -> str:
    """Relative change as '+12%' / '-8%'; '–' when either side is missing."""
    if now is None or before in (None, 0):
        return "–"
    ch = (now - before) / abs(before)
    return f"{ch * 100:+.0f}%"


_BARS = "▁▂▃▄▅▆▇█"


def spark(values) -> str:
    vals = [v for v in values if v is not None]
    if not vals:
        return ""
    lo, hi = min(vals), max(vals)
    out = []
    for v in values:
        if v is None:
            out.append("·")
        elif hi == lo:
            out.append(_BARS[0] if hi == 0 else _BARS[3])
        else:
            out.append(_BARS[min(7, int((v - lo) / (hi - lo) * 7.999))])
    return "".join(out)


CURRENCY_SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "AUD": "A$", "CAD": "C$", "JPY": "¥", "CNY": "¥"}


def cur_symbol(code: str) -> str:
    return CURRENCY_SYMBOLS.get((code or "").upper(), (code or "") + " ")
