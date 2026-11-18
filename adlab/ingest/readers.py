"""Read raw exports (CSV / TSV / XLSX) into (headers, rows, preamble) without third-party libraries.

Exports are accepted exactly as the platform produced them: buyers never reformat anything.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

from ..i18n import _

TABLE_EXT = {".csv", ".tsv", ".txt", ".xlsx"}


class ReadError(Exception):
    """Raised with a message a buyer can act on, in the language in force."""


def _decode(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "utf-8"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("cp1252", errors="replace")


def _sniff_delimiter(header_line: str) -> str:
    """The header line decides: whichever candidate separator appears most often in it."""
    best, best_count = ",", 0
    for delim in (",", "\t", ";", "|"):
        n = header_line.count(delim)
        if n > best_count:
            best, best_count = delim, n
    return best


def _is_comment_line(line: str) -> bool:
    """'# Start date: 20261110' is a comment; '#,Order,Total' or '#1234,...' is data."""
    s = line.strip()
    if not s.startswith("#"):
        return False
    return s == "#" or s.startswith("# ") or not any(ch in s for ch in ",\t;|")


def _is_comment_row(row: list[str]) -> bool:
    return bool(row) and row[0].lstrip().startswith("#") and not any(c.strip() for c in row[1:])


def _read_csv(path: Path) -> tuple[list[str], list[list[str]], list[str]]:
    text = _decode(path.read_bytes())
    lines = text.splitlines()
    preamble: list[str] = []
    start = 0
    # GA4 exports start with '# ...' comment lines; keep them (they carry the date range).
    while start < len(lines) and (not lines[start].strip() or _is_comment_line(lines[start])):
        if lines[start].strip():
            preamble.append(lines[start].strip())
        start += 1
    body = lines[start:]
    if not body:
        raise ReadError(_("The file is empty."))
    delim = _sniff_delimiter(body[0])
    # Re-join and let the csv module handle quoted cells that contain line breaks (ad copy does).
    rows = list(csv.reader(io.StringIO("\n".join(body)), delimiter=delim))
    # header = first row with at least 2 non-empty cells
    hi = next((i for i, r in enumerate(rows) if sum(1 for c in r if c.strip()) >= 2), None)
    if hi is None:
        raise ReadError(_("Could not find a header row."))
    headers = [c.strip() for c in rows[hi]]
    data: list[list[str]] = []
    for r in rows[hi + 1:]:
        if not any(c.strip() for c in r):
            # Exports with a comment preamble (GA4) may append further tables after a blank line.
            if preamble and data:
                break
            continue
        if _is_comment_row(r):
            continue
        data.append(r)
    return headers, data, preamble


_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_DATE_FMT_IDS = set(range(14, 23)) | set(range(45, 48))


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _read_xlsx(path: Path) -> tuple[list[str], list[list[str]], list[str]]:
    """Minimal XLSX reader: first worksheet, strings/numbers/dates. Enough for platform exports."""
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise ReadError(_("Not a valid .xlsx file (it may be an old .xls - export as CSV or XLSX instead)."))
    with zf:
        names = set(zf.namelist())
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", _NS):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % _NS["m"])))
        date_styles: set[int] = set()
        if "xl/styles.xml" in names:
            sroot = ET.fromstring(zf.read("xl/styles.xml"))
            custom = {}
            for nf in sroot.findall("m:numFmts/m:numFmt", _NS):
                custom[int(nf.get("numFmtId"))] = nf.get("formatCode", "")
            for i, xf in enumerate(sroot.findall("m:cellXfs/m:xf", _NS)):
                fid = int(xf.get("numFmtId", "0"))
                code = custom.get(fid, "")
                if fid in _DATE_FMT_IDS or (code and re.search(r"[ymdh]", re.sub(r'"[^"]*"|\[[^\]]*\]', "", code.lower()))):
                    date_styles.add(i)
        sheet = None
        if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
            wb = ET.fromstring(zf.read("xl/workbook.xml"))
            first = wb.find("m:sheets/m:sheet", _NS)
            if first is not None:
                rid = first.get(_REL_NS)
                rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
                for rel in rels:
                    if rel.get("Id") == rid:
                        target = rel.get("Target", "")
                        sheet = target.lstrip("/") if target.startswith("/") else "xl/" + target
        if not sheet or sheet not in names:
            cands = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
            if not cands:
                raise ReadError(_("No worksheet found in the .xlsx file."))
            sheet = cands[0]
        root = ET.fromstring(zf.read(sheet))
        rows: list[list[str]] = []
        for row in root.iter("{%s}row" % _NS["m"]):
            cells: dict[int, str] = {}
            pos = 0
            for c in row.findall("m:c", _NS):
                ref = c.get("r")
                idx = _col_index(ref) if ref else pos
                pos = idx + 1
                t = c.get("t")
                v = c.find("m:v", _NS)
                if t == "s" and v is not None and v.text is not None:
                    val = shared[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter("{%s}t" % _NS["m"]))
                elif v is not None and v.text is not None:
                    val = v.text
                    if t is None and int(c.get("s", "0")) in date_styles:
                        try:
                            dt = datetime(1899, 12, 30) + timedelta(days=float(val))
                            val = dt.strftime("%Y-%m-%d %H:%M:%S") if dt.time() != datetime.min.time() else dt.strftime("%Y-%m-%d")
                        except (ValueError, OverflowError):
                            pass
                    elif t is None and re.fullmatch(r"-?\d+\.0", val):
                        val = val[:-2]
                else:
                    val = ""
                cells[idx] = val
            if cells:
                width = max(cells) + 1
                rows.append([cells.get(i, "") for i in range(width)])
    preamble = []
    while rows and rows[0] and str(rows[0][0]).lstrip().startswith("#"):
        preamble.append(" ".join(c for c in rows.pop(0) if c).strip())
    hi = next((i for i, r in enumerate(rows) if sum(1 for c in r if str(c).strip()) >= 2), None)
    if hi is None:
        raise ReadError(_("Could not find a header row."))
    headers = [str(c).strip() for c in rows[hi]]
    data = [r for r in rows[hi + 1:] if any(str(c).strip() for c in r)]
    return headers, data, preamble


def read_table(path: Path) -> tuple[list[str], list[dict[str, str]], list[str]]:
    """Return (headers, list of row dicts keyed by ORIGINAL header, preamble lines)."""
    ext = path.suffix.lower()
    if ext == ".xlsx":
        headers, data, preamble = _read_xlsx(path)
    elif ext in {".csv", ".tsv", ".txt"}:
        headers, data, preamble = _read_csv(path)
    else:
        raise ReadError(_("Unsupported table format '{extension}'.", extension=ext))
    # de-duplicate repeated header names so no column silently overwrites another
    seen: dict[str, int] = {}
    uniq: list[str] = []
    for h in headers:
        if h in seen:
            seen[h] += 1
            uniq.append(f"{h}__{seen[h]}")
        else:
            seen[h] = 1
            uniq.append(h)
    rows = []
    for r in data:
        r = list(r) + [""] * (len(uniq) - len(r))
        rows.append({uniq[i]: (r[i].strip() if isinstance(r[i], str) else r[i]) for i in range(len(uniq))})
    return uniq, rows, preamble
