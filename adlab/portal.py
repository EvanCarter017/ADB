"""The team's pages in the browser.

One small application (adlab/web/) and the handful of requests it makes:

    GET  api/data            everything the pages show (see webdata.payload)
    POST api/rec             record what was done with a recommendation: done, not doing (with a reason), decided, reopened
    POST api/note            a buyer's daily note
    POST api/forecast        a trainee forecast;  POST api/forecast/delete removes one that is not yet scored
    POST api/feedback        a note about the pages themselves, or a verdict on an open design choice
    POST api/site            add a site (a buyer with a store);  POST api/site/delete takes back one with nothing stored
    POST upload?buyer=&name= one raw export; it is checked the moment it lands and the verdict comes back
    GET  doc/<buyer>, doc/team   the same brief as one printable document
    GET  lang/<code>.json    the pages' own texts in another language

Every request may carry ?lang=<code>: the answer (analysis text, verdicts on uploads, refusals) is then worded
in that language when the workspace enables it, in the workspace default otherwise.

Two ways to run it:

- **One address** (default). `/` is the application; every site is reachable from it. Whoever can reach
  the address can see and change everything, so access is decided in front of it: loopback only, a web
  server that asks for a password, or a VPN.
- **Private links** (`--private-links`). Each buyer gets `/u/<token>/`, which shows and accepts changes
  for their own site only; the owner gets `/owner/<token>/`, which shows everything. Nothing is served
  at `/`.

The server has no TLS of its own.
"""
from __future__ import annotations

import hmac
import json
import re
import secrets
import shutil
import threading
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import coach, config, db, i18n, ingest, mdhtml, metrics, sites, util, webdata
from .i18n import _
from .ingest import MEDIA_EXT, NOTE_EXT
from .ingest.readers import TABLE_EXT

MAX_UPLOAD = 400 * 1024 * 1024
MAX_JSON = 16 * 1024
# Uploads stop before the disk is full: other things on the machine need the space too.
MIN_FREE_BYTES = 5 * 1024 ** 3
MIN_FREE_SHARE = 0.05
ALLOWED_EXT = TABLE_EXT | MEDIA_EXT | NOTE_EXT
STATIC = {"index.html": "text/html; charset=utf-8", "app.css": "text/css; charset=utf-8", "app.js": "text/javascript; charset=utf-8"}
FONT = re.compile(r"[A-Za-z0-9._-]+\.(woff2|txt)")
CATALOGUE = re.compile(r"[a-z]{2}\.json")
CSP = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
REC_STATUS = {"done", "rejected", "accepted", "proposed"}
_LOCK = threading.Lock()


def safe_name(raw: str) -> str | None:
    name = Path(unquote(raw or "")).name.strip()
    name = re.sub(r"[^A-Za-z0-9._ \-()]+", "_", name)[:150].strip(" .")
    if not name or name.startswith(".") or Path(name).suffix.lower() not in ALLOWED_EXT:
        return None
    if name.lower() in {"readme.txt", "readme.md"}:
        return None
    return name


def disk_has_room(cfg) -> bool:
    usage = shutil.disk_usage(cfg.root)
    return usage.free >= max(MIN_FREE_BYTES, usage.total * MIN_FREE_SHARE)


def _stamp(path: Path):
    try:
        st = path.stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def load_tokens(cfg) -> dict:
    path = cfg.root / "data" / "portal_tokens.json"
    tokens = json.loads(path.read_text()) if path.exists() else {}
    changed = False
    for b in cfg.buyers:
        if b.id not in tokens:
            tokens[b.id], changed = secrets.token_urlsafe(18), True
    if "_owner" not in tokens:
        tokens["_owner"], changed = secrets.token_urlsafe(18), True
    if changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(tokens, indent=1), encoding="utf-8")
    return tokens


class Refused(Exception):
    """A request the pages can explain to the person: (HTTP status, sentence)."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code, self.message = code, message


# ---- the changes the pages can make; each takes the caller's buyer scope (None = everything) ----

def set_rec(con, body: dict, scope: str | None) -> dict:
    try:
        rid = int(body.get("id"))
    except (TypeError, ValueError):
        raise Refused(400, _("which recommendation?")) from None
    status, note = body.get("status"), webdata.clip(body.get("note"), 600)
    if status not in REC_STATUS:
        raise Refused(400, _("unknown status"))
    row = con.execute("SELECT id, buyer_id, action FROM recommendations WHERE id=?", (rid,)).fetchone()
    if not row or (scope and row["buyer_id"] != scope):
        raise Refused(404, _("this recommendation was replaced by a newer analysis; reload the page"))
    if row["action"] == "owner" and scope:
        raise Refused(403, _("this one is the owner's decision"))
    if status in ("rejected", "accepted") and len(note) < 3:
        raise Refused(400, _("write the reason first") if status == "rejected" else _("write the decision first"))
    if status == "proposed":
        con.execute("UPDATE recommendations SET status='proposed', decided_at=NULL, decision_note=NULL WHERE id=?", (rid,))
    else:
        con.execute("UPDATE recommendations SET status=?, decided_at=?, decision_note=? WHERE id=?",
                    (status, datetime.now().isoformat(timespec="seconds"), note or None, rid))
    con.commit()
    return {"ok": True}


def _buyer(cfg, body: dict, scope: str | None):
    bid = str(body.get("buyer", ""))
    found = next((b for b in cfg.buyers if b.id == bid), None)
    if not found or (scope and bid != scope):
        raise Refused(404, _("unknown site"))
    return found


def add_note(cfg, con, body: dict, scope: str | None) -> dict:
    buyer, text = _buyer(cfg, body, scope), webdata.clip(body.get("text"), 800)
    if not text:
        raise Refused(400, _("write the note first"))
    con.execute("INSERT INTO notes (buyer_id, date, author, text, created_at) VALUES (?,?,?,?,?)",
                (buyer.id, date.today().isoformat(), buyer.id, text, datetime.now().isoformat(timespec="seconds")))
    con.commit()
    return {"ok": True}


def add_forecast(cfg, con, body: dict, scope: str | None) -> dict:
    buyer, who = _buyer(cfg, body, scope), webdata.clip(body.get("who"), 40)
    try:
        threshold, days, conf = float(body.get("threshold")), int(body.get("days", 7)), float(body.get("confidence"))
    except (TypeError, ValueError):
        raise Refused(400, _("enter the number you expect")) from None
    if not who:
        raise Refused(400, _("say who is forecasting"))
    if body.get("metric") not in coach.METRICS or body.get("op") not in ("below", "above"):
        raise Refused(400, _("unknown measure"))
    if not threshold > 0 or not 1 <= days <= 30 or not 50 <= conf <= 99:
        raise Refused(400, _("the number must be above zero, the period 1 to 30 days, and how sure 50 to 99"))
    last = metrics.data_span(con, buyer.id)[1]
    made = last or (date.today() - timedelta(days=1)).isoformat()
    cur = con.execute(
        "INSERT INTO predictions (who, buyer_id, made_on, metric, op, threshold, window_days, due, confidence) VALUES (?,?,?,?,?,?,?,?,?)",
        (who, buyer.id, made, body["metric"], body["op"], threshold, days, util.shift(made, days), conf / 100.0))
    con.commit()
    return {"ok": True, "id": cur.lastrowid}


def delete_forecast(con, body: dict, scope: str | None) -> dict:
    try:
        fid = int(body.get("id"))
    except (TypeError, ValueError):
        raise Refused(400, _("which forecast?")) from None
    row = con.execute("SELECT buyer_id, resolved FROM predictions WHERE id=?", (fid,)).fetchone()
    if not row or (scope and row["buyer_id"] != scope):
        raise Refused(404, _("that forecast is no longer there"))
    if row["resolved"]:
        raise Refused(409, _("a scored forecast stays on the record"))
    con.execute("DELETE FROM predictions WHERE id=?", (fid,))
    con.commit()
    return {"ok": True}


def latest_report(cfg, name: str, lang: str = i18n.DEFAULT) -> tuple[str, str] | None:
    folder = webdata.latest_folder(cfg)
    f = webdata.in_language(folder, name, lang) if folder else None
    return (folder.name, f.read_text(encoding="utf-8")) if f and f.exists() else None


def make_handler(cfg, private_links: bool = False):
    tokens = load_tokens(cfg) if private_links else {}
    buyers_file = cfg.root / "config" / "buyers.toml"
    seen = {"stamp": _stamp(buyers_file)}

    def buyer(bid: str):
        return next((b for b in cfg.buyers if b.id == bid), None)

    def follow_config():
        """Sites can be added while the pages run (here, or with `adlab site add`): follow the file."""
        stamp = _stamp(buyers_file)
        if stamp == seen["stamp"]:
            return
        with _LOCK:
            try:
                cfg.buyers = config.load_buyers(buyers_file)
            except (OSError, ValueError):
                return  # caught halfway through an edit: keep the list as it was and look again next time
            seen["stamp"] = stamp
            if private_links:
                tokens.update(load_tokens(cfg))

    def who(token: str) -> str | None:
        found = None
        for key, val in list(tokens.items()):
            if (key == "_owner" or buyer(key)) and hmac.compare_digest(val.encode(), token.encode()):
                found = key
        return found

    class Handler(BaseHTTPRequestHandler):
        server_version = "adlab"

        def log_message(self, fmt, *args):  # quiet: private links must not end up in logs
            pass

        def _send(self, code: int, data: bytes | str, ctype: str = "text/html; charset=utf-8", extra: dict | None = None):
            data = data.encode("utf-8") if isinstance(data, str) else data
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store" if ctype.startswith(("text/html", "application/json")) else "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self.send_header("Content-Security-Policy", CSP)
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _json(self, code: int, payload: dict):
            self._send(code, json.dumps(payload, ensure_ascii=False, default=str), "application/json")

        def _redirect(self, where: str):
            self._send(302, "", extra={"Location": where})

        def _route(self):
            """Return (who, rest of the path, query, base address of the application for this visitor)."""
            url = urlparse(self.path)
            parts = [p for p in url.path.split("/") if p]
            query = parse_qs(url.query)
            if not private_links:
                return "all", parts, query, "/"
            if len(parts) >= 2 and parts[0] in ("u", "owner"):
                ident = who(parts[1])
                if ident and ((parts[0] == "owner") == (ident == "_owner")):
                    return ident, parts[2:], query, f"/{parts[0]}/{parts[1]}/"
            return None, [], {}, ""

        def _lang(self, query: dict) -> str:
            return i18n.pick(cfg, (query.get("lang") or [None])[0])

        def _not_found(self):
            hint = _("Use the private link you were given.") if private_links else _("Start from the first page:") + ' <a href="/">adlab</a>'
            return self._send(404, mdhtml.page(_("Not found"), f"<h1>{_('Not found')}</h1><p>{hint}</p>", i18n.current()))

        def _drain(self, length: int):
            """Read and discard a request body, so the sender gets the answer instead of a broken connection."""
            while length > 0:
                chunk = self.rfile.read(min(1 << 20, length))
                if not chunk:
                    break
                length -= len(chunk)

        def _same_site(self) -> bool:
            """A page on another website must not be able to post here through a visitor's browser."""
            origin = self.headers.get("Origin")
            return origin is None or urlparse(origin).netloc == (self.headers.get("Host") or "")

        def _document(self, name: str, title: str, base: str, back: str):
            rep = latest_report(cfg, name, i18n.current())
            nav = f'<nav><a href="{base}{back}">{_("← Back to the pages")}</a></nav>'
            body = mdhtml.render(rep[1]) if rep else f"<h1>{_('Nothing yet')}</h1><p>{_('It appears after the first analysis run.')}</p>"
            return self._send(200, mdhtml.page(title, nav + body, i18n.current()))

        def do_GET(self):
            follow_config()
            ident, rest, query, base = self._route()
            with i18n.use(self._lang(query)):
                return self._get(ident, rest, base)

        def _get(self, ident, rest, base):
            if not ident:
                return self._not_found()
            scope = None if ident in ("all", "_owner") else ident
            if not rest:
                if private_links and not urlparse(self.path).path.endswith("/"):
                    return self._redirect(base)  # relative addresses in the page need the trailing slash
                rest = ["index.html"]
            if len(rest) == 1 and rest[0] in STATIC:
                return self._send(200, (webdata.WEB / rest[0]).read_bytes(), STATIC[rest[0]])
            if len(rest) == 2 and rest[0] == "fonts" and FONT.fullmatch(rest[1]) and (webdata.WEB / "fonts" / rest[1]).is_file():
                return self._send(200, (webdata.WEB / "fonts" / rest[1]).read_bytes(),
                                  "font/woff2" if rest[1].endswith(".woff2") else "text/plain; charset=utf-8")
            if len(rest) == 2 and rest[0] == "lang" and CATALOGUE.fullmatch(rest[1]) and (webdata.WEB / "lang" / rest[1]).is_file():
                return self._send(200, (webdata.WEB / "lang" / rest[1]).read_bytes(), "application/json")
            if rest == ["api", "data"]:
                con = db.connect(cfg.db_path)
                try:
                    role = "all" if ident == "all" else "owner" if ident == "_owner" else "buyer"
                    return self._json(200, webdata.payload(cfg, con, scope, role, i18n.current()))
                finally:
                    con.close()
            if len(rest) == 2 and rest[0] == "doc":
                if rest[1] == "team" and not scope:
                    return self._document("team.md", _("Team summary"), base, "#/team")
                b = buyer(rest[1])
                if b and (not scope or b.id == scope):
                    return self._document(f"{b.id}.md", _("Brief · {name}", name=b.label), base, f"#/site/{b.id}/today")
            if not private_links:  # addresses of the earlier pages keep working
                if rest == ["team"]:
                    return self._redirect("/#/team")
                if len(rest) >= 2 and rest[0] == "b" and buyer(rest[1]):
                    return self._redirect(f"/#/site/{rest[1]}/{'today' if rest[2:] == ['brief'] else 'upload'}")
            return self._not_found()

        do_HEAD = do_GET

        def _upload(self, buyer, name: str | None, length: int):
            if not name:
                self._drain(length)
                return self._json(400, {"error": _("this file type is not accepted (CSV, XLSX, images, videos, notes.txt)")})
            if not disk_has_room(cfg):
                self._drain(length)
                return self._json(507, {"error": _("the server is short of disk space, so nothing was stored. Tell the owner.")})
            folder = cfg.inbox / buyer.id
            folder.mkdir(parents=True, exist_ok=True)
            tmp = folder / f".{secrets.token_hex(6)}.part"
            remaining = length
            with tmp.open("wb") as fh:
                while remaining > 0:
                    chunk = self.rfile.read(min(1 << 20, remaining))
                    if not chunk:
                        break
                    fh.write(chunk)
                    remaining -= len(chunk)
            if remaining:
                tmp.unlink(missing_ok=True)
                return self._json(400, {"error": _("the upload was interrupted, please try again")})
            target = folder / name
            if target.exists():
                target = folder / f"{datetime.now().strftime('%H%M%S')}_{name}"
            tmp.rename(target)
            with _LOCK:
                con = db.connect(cfg.db_path)
                try:
                    results = ingest.ingest_inbox(cfg, con, [buyer.id])
                finally:
                    con.close()
            return self._json(200, {"results": [
                {"name": r.name, "kind": r.kind, "status": r.status, "message": r.message, "rows": r.rows,
                 "date_min": r.date_min, "date_max": r.date_max, "warnings": r.warnings, "text": r.line().strip()} for r in results]})

        def do_POST(self):
            follow_config()
            ident, rest, query, _base = self._route()
            with i18n.use(self._lang(query)):
                return self._post(ident, rest, query)

        def _post(self, ident, rest, query):
            if not ident:
                return self._json(404, {"error": _("not found")})
            scope = None if ident in ("all", "_owner") else ident
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            is_upload = rest == ["upload"]
            if length < 0 or length > (MAX_UPLOAD if is_upload else MAX_JSON):
                return self._json(413, {"error": _("file too large (limit 400 MB)") if is_upload else _("that is too long")})
            if not self._same_site():
                self._drain(length)
                return self._json(403, {"error": _("changes are only accepted from these pages themselves")})
            if is_upload:
                b = buyer((query.get("buyer") or [""])[0])
                if not b or (scope and b.id != scope):
                    self._drain(length)
                    return self._json(404, {"error": _("unknown site")})
                return self._upload(b, safe_name((query.get("name") or [""])[0]), length)
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                body = None
            if not isinstance(body, dict):
                return self._json(400, {"error": _("the request could not be read")})
            if rest == ["api", "feedback"]:
                if scope:
                    return self._json(403, {"error": _("feedback on the pages goes through the owner")})
                with _LOCK:
                    return self._json(*webdata.add_feedback(cfg, body))
            if rest in (["api", "site"], ["api", "site", "delete"]):
                if scope:
                    return self._json(403, {"error": _("which sites there are is the owner's to decide")})
                with _LOCK:
                    con = db.connect(cfg.db_path)
                    try:
                        if rest[-1] == "delete":
                            sites.remove(cfg, con, str(body.get("id", "")))
                            return self._json(200, {"ok": True})
                        added = sites.add(cfg, body.get("name"), body.get("site"), body.get("experience") or "intermediate")
                        seen["stamp"] = _stamp(buyers_file)
                        if private_links:
                            tokens.update(load_tokens(cfg))
                        return self._json(200, {"ok": True, "id": added.id})
                    except sites.Refused as e:
                        return self._json(e.code, {"error": e.message, "field": e.field})
                    finally:
                        con.close()
            actions = {("api", "rec"): lambda con: set_rec(con, body, scope),
                       ("api", "note"): lambda con: add_note(cfg, con, body, scope),
                       ("api", "forecast"): lambda con: add_forecast(cfg, con, body, scope),
                       ("api", "forecast", "delete"): lambda con: delete_forecast(con, body, scope)}
            action = actions.get(tuple(rest))
            if not action:
                return self._json(404, {"error": _("not found")})
            with _LOCK:
                con = db.connect(cfg.db_path)
                try:
                    return self._json(200, action(con))
                except Refused as e:
                    return self._json(e.code, {"error": e.message})
                finally:
                    con.close()

    return Handler, tokens


def serve(cfg, host: str, port: int, private_links: bool = False) -> int:
    handler, tokens = make_handler(cfg, private_links)
    httpd = ThreadingHTTPServer((host, port), handler)
    base = f"http://{host}:{port}"
    local = host in ("127.0.0.1", "localhost", "::1")
    if private_links:
        print(f"adlab running on {base}, private links only  (Ctrl+C to stop)\n")
        for b in cfg.buyers:
            print(f"  {b.label:<16} {base}/u/{tokens[b.id]}/")
        print(f"  {'Owner (all)':<16} {base}/owner/{tokens['_owner']}/\n")
        if not local:
            print("  Note: no HTTPS here. A link sent over plain HTTP can be read on the way.\n")
    else:
        print(f"adlab running on {base}/  (Ctrl+C to stop)\n")
        if not local:
            print("  Note: anyone who can reach this address can see every site and record decisions, notes and uploads.\n"
                  "  With real data, keep it on 127.0.0.1 behind a web server that asks for a password\n"
                  "  (see deploy/), or use --private-links.\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
    return 0
