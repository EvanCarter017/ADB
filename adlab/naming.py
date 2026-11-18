"""Ad naming convention: {CODE}_{FORMAT}_{ANGLE}_{HOOK}_{VERSION}

Example: ``C012_VID_ingredient-story_h3_v2``

Only CODE is essential: it ties an ad to its creative file (``C012_anything.mp4``) and lets the same
creative be compared across ad sets and across buyers. The other parts make "which angle / format /
hook wins?" answerable without anyone tagging ads by hand.
"""
from __future__ import annotations

import re

CODE_RE = re.compile(r"^[A-Za-z]{1,3}\d{2,4}$")
FORMATS = {
    "IMG": "image", "IMAGE": "image", "STATIC": "image", "VID": "video", "VIDEO": "video",
    "UGC": "ugc-video", "CAR": "carousel", "CRSL": "carousel", "GIF": "gif", "COL": "collection",
    "REEL": "video", "SLIDE": "slideshow",
}


def parse_ad_name(name: str) -> dict[str, str]:
    """Return {'code','format','angle','hook','version'} for whatever parts the name contains."""
    out: dict[str, str] = {}
    tokens = [t.strip() for t in re.split(r"[_|]+", (name or "").strip()) if t.strip()]
    if not tokens:
        return out
    idx = next((i for i, t in enumerate(tokens) if CODE_RE.match(t)), None)
    if idx is None:
        return out
    out["code"] = tokens[idx].upper()
    rest = tokens[idx + 1:]
    free: list[str] = []
    for t in rest:
        up = t.upper()
        if up in FORMATS and "format" not in out:
            out["format"] = FORMATS[up]
        elif re.fullmatch(r"[vV]\d+", t) and "version" not in out:
            out["version"] = t.lower()
        elif re.fullmatch(r"[hH](ook)?-?\d+", t) and "hook" not in out:
            out["hook"] = t.lower()
        else:
            free.append(t.lower())
    if free:
        out["angle"] = free[0]
    if len(free) > 1 and "hook" not in out:
        out["hook"] = free[1]
    return out


def code_from_filename(filename: str) -> str | None:
    m = re.match(r"^([A-Za-z]{1,3}\d{2,4})(?![A-Za-z0-9])", filename)
    return m.group(1).upper() if m else None


def is_compliant(name: str, pattern: str) -> bool:
    try:
        return re.match(pattern, name or "") is not None
    except re.error:
        return False
