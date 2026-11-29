"""Robust CSV / TSV / XLSX table reader with utf-8-sig -> gb18030 -> gbk fallback decoding,
scientific-notation ID guard, and fuzzy bilingual header matching.
Upgraded from legacy V2.1 readers.py to satisfy PRD V3.0 Section 7.3.1.
"""
from __future__ import annotations

import csv
import io
import math
import re
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

SCI_ID_RE = re.compile(r"^\d(\.\d+)?[eE]\+?\d+$")
_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_REL_NS = "{http://schemas.openxmlformats.org/officeDocument/schemas/2006/relationships}id"
_REL_NS_ALT = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_DATE_FMT_IDS = set(range(14, 23)) | set(range(45, 48))
_PCT_FMT_IDS = {9, 10}


class TableParseError(ValueError):
    """Actionable error when an uploaded CSV/XLSX cannot be parsed."""


def decode_bytes_robust(raw: bytes) -> tuple[str, str]:
    """Decode export bytes trying UTF-16 BOM -> UTF-8-SIG -> UTF-8 -> GB18030 -> GBK -> CP1252."""
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16"
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("cp1252", errors="replace"), "cp1252"


def norm_header(h: str) -> str:
    """Normalize column header: lowercase, strip currency tags like '(USD)', collapse punctuation."""
    s = str(h or "").strip().lower()
    s = re.sub(r"\([a-z]{3}\)|（[a-z]{3}）", "", s)
    s = re.sub(r"[\s_\-/:：()（）\[\]【】·.]+", " ", s).strip()
    return s


def clean_meta_id(v: object) -> str:
    s = str(v or "").strip()
    if s.startswith('="') and s.endswith('"'):
        s = s[2:-1]
    elif s.startswith("='") and s.endswith("'"):
        s = s[2:-1]
    s = s.strip("'\"")
    for prefix in ("ad:", "adset:", "campaign:", "act_"):
        if s.lower().startswith(prefix):
            s = s[len(prefix):]
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".")[0]
    return s


def is_scientific_corrupted_id(v: str) -> bool:
    return bool(v and SCI_ID_RE.match(v.strip()))


def parse_float(v: object, default: float = 0.0) -> float:
    if v is None:
        return default
    if isinstance(v, (int, float)):
        val = float(v)
        return val if math.isfinite(val) else default
    s = str(v).strip()
    if not s or s in {"-", "—", "–", "N/A", "n/a", "null", "None"}:
        return default
    s = re.sub(r"[$€£¥,%\s]", "", s)
    try:
        val = float(s)
        return val if math.isfinite(val) else default
    except ValueError:
        return default


def _sniff_delimiter(header_line: str) -> str:
    best, best_count = ",", 0
    for delim in (",", "\t", ";", "|"):
        n = header_line.count(delim)
        if n > best_count:
            best, best_count = delim, n
    return best


def _is_comment_line(line: str) -> bool:
    s = line.strip()
    if not s.startswith("#"):
        return False
    return s == "#" or s.startswith("# ") or not any(ch in s for ch in ",\t;|")


def read_csv_bytes(raw: bytes) -> tuple[list[str], list[dict[str, str]], str]:
    text, enc = decode_bytes_robust(raw)
    lines = text.splitlines()
    start = 0
    while start < len(lines) and (not lines[start].strip() or _is_comment_line(lines[start])):
        start += 1
    body = lines[start:]
    if not body:
        raise TableParseError("上传的 CSV 文件内容为空")
    delim = _sniff_delimiter(body[0])
    rows = list(csv.reader(io.StringIO("\n".join(body)), delimiter=delim))
    hi = next((i for i, r in enumerate(rows) if sum(1 for c in r if c.strip()) >= 2), None)
    if hi is None:
        raise TableParseError("未能识别有效表头行，请检查 CSV 分隔符或格式")
    headers = _unique_headers([c.strip() for c in rows[hi]])
    out: list[dict[str, str]] = []
    for r in rows[hi + 1 :]:
        if not any(c.strip() for c in r):
            continue
        padded = list(r) + [""] * max(0, len(headers) - len(r))
        out.append({headers[i]: padded[i].strip() for i in range(len(headers))})
    return headers, out, enc


def _col_index(ref: str) -> int:
    m = re.match(r"[A-Z]+", ref or "")
    if not m:
        return 0
    n = 0
    for ch in m.group(0):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_xlsx_bytes(raw: bytes) -> tuple[list[str], list[dict[str, str]], str]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise TableParseError("无效的 .xlsx 文件（若为旧版 .xls 请另存为 CSV 或 XLSX）") from exc
    with zf:
        names = set(zf.namelist())
        try:
            shared: list[str] = []
            if "xl/sharedStrings.xml" in names:
                root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in root.findall("m:si", _NS):
                    shared.append("".join(t.text or "" for t in si.iter("{%s}t" % _NS["m"])))
            date_styles: set[int] = set()
            pct_styles: set[int] = set()
            if "xl/styles.xml" in names:
                sroot = ET.fromstring(zf.read("xl/styles.xml"))
                custom = {int(nf.get("numFmtId")): nf.get("formatCode", "") for nf in sroot.findall("m:numFmts/m:numFmt", _NS)}
                for i, xf in enumerate(sroot.findall("m:cellXfs/m:xf", _NS)):
                    fid = int(xf.get("numFmtId", "0"))
                    code = custom.get(fid, "")
                    clean_code = re.sub(r'"[^"]*"|\[[^\]]*\]', "", code.lower()) if code else ""
                    if fid in _DATE_FMT_IDS or (clean_code and re.search(r"[ymdh]", clean_code)):
                        date_styles.add(i)
                    elif fid in _PCT_FMT_IDS or ("%" in clean_code):
                        pct_styles.add(i)
            sheet = None
            if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
                wb = ET.fromstring(zf.read("xl/workbook.xml"))
                first = wb.find("m:sheets/m:sheet", _NS)
                if first is not None:
                    rid = first.get(_REL_NS_ALT) or first.get(_REL_NS)
                    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
                    for rel in rels:
                        if rel.get("Id") == rid:
                            target = rel.get("Target", "")
                            sheet = target.lstrip("/") if target.startswith("/") else "xl/" + target
            if not sheet or sheet not in names:
                cands = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
                if not cands:
                    raise TableParseError("XLSX 内未找到工作表")
                sheet = cands[0]
            root = ET.fromstring(zf.read(sheet))
        except ET.ParseError as exc:
            raise TableParseError(f"XLSX XML 结构损坏，无法解析：{exc}") from exc
        raw_rows: list[list[str]] = []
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
                    s_attr = c.get("s", "0")
                    is_num_cell = t in (None, "n")
                    if is_num_cell and str(s_attr).isdigit() and int(s_attr) in date_styles:
                        try:
                            dt = datetime(1899, 12, 30) + timedelta(days=float(val))
                            val = dt.strftime("%Y-%m-%d %H:%M:%S") if dt.time() != datetime.min.time() else dt.strftime("%Y-%m-%d")
                        except (ValueError, OverflowError):
                            pass
                    elif is_num_cell and str(s_attr).isdigit() and int(s_attr) in pct_styles:
                        try:
                            val = f"{round(float(val) * 100.0, 4):g}%"
                        except ValueError:
                            pass
                    elif is_num_cell and re.fullmatch(r"-?\d+\.0", val):
                        val = val[:-2]
                else:
                    val = ""
                cells[idx] = val
            if cells:
                width = max(cells) + 1
                raw_rows.append([str(cells.get(i, "")).strip() for i in range(width)])
    hi = next((i for i, r in enumerate(raw_rows) if sum(1 for c in r if c) >= 2), None)
    if hi is None:
        raise TableParseError("XLSX 内未找到有效表头")
    headers = _unique_headers(raw_rows[hi])
    out = []
    for r in raw_rows[hi + 1 :]:
        if not any(r):
            continue
        padded = list(r) + [""] * max(0, len(headers) - len(r))
        out.append({headers[i]: padded[i] for i in range(len(headers))})
    return headers, out, "xlsx"


def _unique_headers(headers: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    uniq: list[str] = []
    for h in headers:
        base = h or "col"
        if base in seen:
            seen[base] += 1
            uniq.append(f"{base}__{seen[base]}")
        else:
            seen[base] = 1
            uniq.append(base)
    return uniq


def read_any_table(raw: bytes, filename: str = "upload.csv") -> tuple[list[str], list[dict[str, str]], str]:
    ext = Path(filename or "upload.csv").suffix.lower()
    if ext == ".xlsx" or raw.startswith(b"PK\x03\x04"):
        return read_xlsx_bytes(raw)
    return read_csv_bytes(raw)
