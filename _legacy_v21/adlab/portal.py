"""Web server & multi-tenant RBAC gateway for Peptides Ad Brain V2.1.

Supports three access modes:
1. Default local mode (`python -m adlab serve`): single team workspace.
2. Private links (`--private-links`): secret URL per buyer (`/u/<token>/`) and owner (`/owner/<token>/`).
3. RBAC Login (`--auth`): username/password session login (`admin` super-admin + dynamic `b1..bM` media buyers)
   with strict HTTP 403 Forbidden enforcement on any cross-site access attempt.
"""
from __future__ import annotations

import hmac
import html
import json
import os
import re
import secrets
import shutil
import threading
from datetime import date, datetime, timedelta
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import ai_engine, analyze, coach, config, db, i18n, ingest, mdhtml, metrics, report, sites, util, webdata
from .i18n import _
from .ingest import MEDIA_EXT, NOTE_EXT
from .ingest.readers import TABLE_EXT

MAX_UPLOAD = 400 * 1024 * 1024
MAX_JSON = 16 * 1024
MIN_FREE_BYTES = 5 * 1024 ** 3
MIN_FREE_SHARE = 0.05
ALLOWED_EXT = TABLE_EXT | MEDIA_EXT | NOTE_EXT
STATIC = {"index.html": "text/html; charset=utf-8", "app.css": "text/css; charset=utf-8", "app.js": "text/javascript; charset=utf-8"}
FONT = re.compile(r"[A-Za-z0-9._-]+\.(woff2|txt)")
CATALOGUE = re.compile(r"[a-z]{2}\.json")
CSP = "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
REC_STATUS = {"done", "rejected", "accepted", "proposed"}
_LOCK = threading.Lock()


def safe_name(raw: str) -> str | None:
    name = Path(unquote(raw or "")).name.strip()
    name = re.sub(r"[^\w.\- ()]+", "_", name)[:150].strip(" .")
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
    tokens = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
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
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def set_rec(con, body: dict, scope: str | None, strict_403: bool = False) -> dict:
    try:
        rid = int(body.get("id"))
    except (TypeError, ValueError):
        raise Refused(400, _("which recommendation?")) from None
    status, note = body.get("status"), webdata.clip(body.get("note"), 600)
    if status not in REC_STATUS:
        raise Refused(400, _("unknown status"))
    row = con.execute("SELECT id, buyer_id, action FROM recommendations WHERE id=?", (rid,)).fetchone()
    if not row:
        raise Refused(404, _("this recommendation was replaced by a newer analysis; reload the page"))
    if scope and row["buyer_id"] != scope:
        if strict_403:
            raise Refused(403, "403 越权拦截：严禁访问或修改其他站点的策略指令")
        raise Refused(404, _("this recommendation was replaced by a newer analysis; reload the page"))
    if row["action"] == "owner" and scope:
        raise Refused(403, _("this one is the owner's decision"))
    if status in ("rejected", "accepted") and len(note) < 3:
        raise Refused(400, _("write the reason first") if status == "rejected" else _("write the decision first"))
    if status == "proposed":
        con.execute("UPDATE recommendations SET status='proposed', decided_at=NULL, decision_note=NULL WHERE id=?", (rid,))
    else:
        con.execute(
            "UPDATE recommendations SET status=?, decided_at=?, decision_note=? WHERE id=?",
            (status, datetime.now().isoformat(timespec="seconds"), note or None, rid),
        )
    con.commit()
    return {"ok": True}


def _buyer(cfg, body: dict, scope: str | None, strict_403: bool = False):
    bid = str(body.get("buyer", ""))
    found = next((b for b in cfg.buyers if b.id == bid), None)
    if not found:
        raise Refused(404, _("unknown site"))
    if scope and bid != scope:
        if strict_403:
            raise Refused(403, "403 越权拦截：物理隔离开启，无权操作其他独立 BM 站点")
        raise Refused(404, _("unknown site"))
    return found


def add_note(cfg, con, body: dict, scope: str | None, strict_403: bool = False) -> dict:
    buyer, text = _buyer(cfg, body, scope, strict_403), webdata.clip(body.get("text"), 800)
    if not text:
        raise Refused(400, _("write the note first"))
    con.execute(
        "INSERT INTO notes (buyer_id, date, author, text, created_at) VALUES (?,?,?,?,?)",
        (buyer.id, date.today().isoformat(), buyer.id, text, datetime.now().isoformat(timespec="seconds")),
    )
    con.commit()
    return {"ok": True}


def add_forecast(cfg, con, body: dict, scope: str | None, strict_403: bool = False) -> dict:
    buyer, who = _buyer(cfg, body, scope, strict_403), webdata.clip(body.get("who"), 40)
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
        (who, buyer.id, made, body["metric"], body["op"], threshold, days, util.shift(made, days), conf / 100.0),
    )
    con.commit()
    return {"ok": True, "id": cur.lastrowid}


def delete_forecast(con, body: dict, scope: str | None, strict_403: bool = False) -> dict:
    try:
        fid = int(body.get("id"))
    except (TypeError, ValueError):
        raise Refused(400, _("which forecast?")) from None
    row = con.execute("SELECT buyer_id, resolved FROM predictions WHERE id=?", (fid,)).fetchone()
    if not row:
        raise Refused(404, _("that forecast is no longer there"))
    if scope and row["buyer_id"] != scope:
        if strict_403:
            raise Refused(403, "403 越权拦截：无权删除其他站点预测记录")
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


def _login_page_html(cfg) -> str:
    brand = html.escape(cfg.domain.get("platform_name", "Peptides Ad Brain V2.1 — 多肽广告全局数据大脑"))
    buyer_tags = "".join(
        f'<button type="button" class="tag" data-u="{html.escape(b.id)}">{html.escape(b.id)} ({html.escape(b.label.split()[0])})</button>'
        for b in cfg.buyers[:8]
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>安全登录 · Peptides Ad Brain V2.1</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background: #eef2ef; color: #13201a; margin: 0; display: flex; min-height: 100vh; align-items: center; justify-content: center; padding: 20px; }}
  .card {{ width: 100%; max-width: 440px; background: #fff; border: 1px solid #d5ded9; border-radius: 10px; padding: 32px; box-sizing: border-box; box-shadow: 0 8px 24px rgba(16, 54, 43, 0.06); }}
  .badge {{ display: inline-block; background: #e6f2ed; color: #10362b; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 99px; margin-bottom: 12px; }}
  h1 {{ font-size: 20px; margin: 0 0 8px; color: #10362b; line-height: 1.4; }}
  p.sub {{ font-size: 13px; color: #5a6962; margin: 0 0 22px; line-height: 1.5; }}
  label {{ display: block; font-size: 13px; font-weight: 600; margin-bottom: 6px; }}
  input {{ width: 100%; box-sizing: border-box; padding: 10px 12px; border: 1px solid #b8c7bf; border-radius: 6px; font-size: 14px; margin-bottom: 16px; }}
  input:focus {{ outline: 2px solid #1a6a4d; border-color: #1a6a4d; }}
  button.primary {{ width: 100%; background: #1a6a4d; color: #fff; border: 0; border-radius: 6px; padding: 11px; font-size: 14px; font-weight: 600; cursor: pointer; transition: background .15s; }}
  button.primary:hover {{ background: #10362b; }}
  button.primary:disabled {{ opacity: 0.7; cursor: wait; }}
  .err {{ color: #b42318; background: #fef3f2; border: 1px solid #fecdca; border-radius: 6px; padding: 8px 12px; font-size: 13px; margin-bottom: 14px; display: none; }}
  .hint {{ margin-top: 20px; padding-top: 16px; border-top: 1px solid #e6ece8; font-size: 12px; color: #5a6962; line-height: 1.8; }}
  .tag {{ display: inline-block; background: #f2f5f3; color: #13201a; border: 1px solid #dce4df; border-radius: 4px; padding: 1px 7px; margin: 2px 4px 2px 0; font-family: monospace; font-size: 12px; cursor: pointer; }}
  .tag:hover {{ border-color: #1a6a4d; background: #e6f2ed; }}
</style>
</head>
<body>
  <div class="card">
    <span class="badge">纯离线物理防关联 · 多租户 RBAC 隔离</span>
    <h1>{brand}</h1>
    <p class="sub">超管登录查看全局经营决策内参并动态增删 1..N 站点；投手子账号登录仅可见所属独立 BM 作战与训练卡。</p>
    <div class="err" id="err"></div>
    <form id="f">
      <label for="u">登录账号 (超管 admin 或投手 ID)</label>
      <input id="u" name="username" autocomplete="username" placeholder="admin 或 b1 / b2 ..." autofocus required>
      <label for="p">安全密码</label>
      <input id="p" name="password" type="password" autocomplete="current-password" placeholder="请输入密码" required>
      <button class="primary" id="btn" type="submit">进入多肽数据大脑</button>
    </form>
    <div class="hint">
      <div><strong>超管总控账号：</strong><button type="button" class="tag" data-u="admin">admin</button> / <span class="tag" style="cursor:default">peptides888</span></div>
      <div><strong>在册投手账号：</strong>{buyer_tags}（默认密码 <span class="tag" style="cursor:default">buyer123</span>，点击账号名可快速填入）</div>
    </div>
  </div>
  <script>
    document.querySelectorAll('[data-u]').forEach(el => el.addEventListener('click', () => {{
      document.getElementById('u').value = el.dataset.u;
      const p = document.getElementById('p');
      p.focus(); p.select();
    }}));
    document.getElementById('f').addEventListener('submit', async e => {{
      e.preventDefault();
      const err = document.getElementById('err'), btn = document.getElementById('btn');
      err.style.display = 'none';
      btn.disabled = true; btn.textContent = '正在验证身份并进入工作台…';
      try {{
        const r = await fetch('/api/login', {{
          method: 'POST',
          credentials: 'same-origin',
          headers: {{'Content-Type': 'application/json'}},
          body: JSON.stringify({{username: document.getElementById('u').value.trim(), password: document.getElementById('p').value}})
        }});
        const j = await r.json().catch(() => ({{}}));
        if (!r.ok) {{
          err.textContent = j.error || '账号或密码错误';
          err.style.display = 'block';
          btn.disabled = false; btn.textContent = '进入多肽数据大脑';
          document.getElementById('p').select();
          return;
        }}
        const targetHash = j.role === 'buyer' ? ('#/site/' + j.buyer + '/today') : '#/team';
        if (location.pathname === '/') {{
          location.hash = targetHash;
          location.reload();
        }} else {{
          location.replace('/' + targetHash);
        }}
      }} catch (ex) {{
        err.textContent = '网络连接异常，请重试';
        err.style.display = 'block';
        btn.disabled = false; btn.textContent = '进入多肽数据大脑';
      }}
    }});
  </script>
</body>
</html>"""


def make_handler(cfg, private_links: bool = False, auth: bool = False):
    tokens = load_tokens(cfg) if private_links else {}
    sessions_file = cfg.root / "data" / "portal_sessions.json"
    sessions: dict[str, str] = {}
    if auth and sessions_file.exists():
        try:
            loaded_s = json.loads(sessions_file.read_text(encoding="utf-8"))
            if isinstance(loaded_s, dict):
                sessions.update({str(k): str(v) for k, v in loaded_s.items()})
        except Exception:
            pass

    def save_sessions():
        if not auth:
            return
        try:
            sessions_file.parent.mkdir(parents=True, exist_ok=True)
            sessions_file.write_text(json.dumps(sessions, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    buyers_file = cfg.root / "config" / "buyers.toml"
    seen = {"stamp": _stamp(buyers_file)}

    def buyer(bid: str):
        return next((b for b in cfg.buyers if b.id == bid), None)

    def follow_config():
        stamp = _stamp(buyers_file)
        if stamp == seen["stamp"]:
            return
        with _LOCK:
            try:
                cfg.buyers = config.load_buyers(buyers_file)
            except (OSError, ValueError):
                return
            seen["stamp"] = stamp
            if private_links:
                tokens.update(load_tokens(cfg))

    def who(token: str) -> str | None:
        found = None
        for key, val in list(tokens.items()):
            if (key == "_owner" or buyer(key)) and hmac.compare_digest(val.encode(), token.encode()):
                found = key
        return found

    def verify_credentials(username: str, password: str) -> str | None:
        admin_pass = os.environ.get("PEPTIDES_ADMIN_PASS") or str(cfg.settings["general"].get("admin_password", "peptides888"))
        default_buyer_pass = os.environ.get("PEPTIDES_BUYER_PASS") or str(cfg.settings["general"].get("buyer_default_password", "buyer123"))
        u = (username or "").strip()
        p = password or ""
        if u == "admin" and hmac.compare_digest(p.encode("utf-8"), admin_pass.encode("utf-8")):
            return "_owner"
        b = buyer(u)
        if b:
            expected = b.password or default_buyer_pass
            if hmac.compare_digest(p.encode("utf-8"), expected.encode("utf-8")):
                return b.id
        return None

    class Handler(BaseHTTPRequestHandler):
        server_version = "PeptidesAdBrain/2.1"

        def log_message(self, fmt, *args):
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

        def _json(self, code: int, payload: dict, extra: dict | None = None):
            self._send(code, json.dumps(payload, ensure_ascii=False, default=str), "application/json", extra=extra)

        def _redirect(self, where: str):
            self._send(302, "", extra={"Location": where})

        def _session_ident(self) -> str | None:
            auth_hdr = self.headers.get("Authorization") or ""
            if auth_hdr.lower().startswith("bearer "):
                tok = auth_hdr[7:].strip()
                ident = sessions.get(tok)
                if ident == "_owner" or (ident and buyer(ident)):
                    return ident
            raw_cookie = self.headers.get("Cookie") or ""
            if raw_cookie:
                c = SimpleCookie()
                try:
                    c.load(raw_cookie)
                except Exception:
                    return None
                if "pab_session" in c:
                    tok = c["pab_session"].value
                    ident = sessions.get(tok)
                    if ident == "_owner" or (ident and buyer(ident)):
                        return ident
            return None

        def _route(self):
            url = urlparse(self.path)
            parts = [p for p in url.path.split("/") if p]
            query = parse_qs(url.query)
            if auth:
                return self._session_ident(), parts, query, "/"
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
            hint = _("Use the private link you were given.") if private_links else _("Start from the first page:") + ' <a href="/">Peptides Ad Brain</a>'
            return self._send(404, mdhtml.page(_("Not found"), f"<h1>{_('Not found')}</h1><p>{hint}</p>", i18n.current()))

        def _drain(self, length: int):
            while length > 0:
                chunk = self.rfile.read(min(1 << 20, length))
                if not chunk:
                    break
                length -= len(chunk)

        def _same_site(self) -> bool:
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
                return self._get(ident, rest, query, base)

        def _get(self, ident, rest, query, base):
            if auth and not ident:
                if rest == ["login"]:
                    return self._send(200, _login_page_html(cfg))
                if not rest or rest == ["index.html"]:
                    return self._redirect("/login")
                if len(rest) == 2 and rest[0] == "fonts" and FONT.fullmatch(rest[1]) and (webdata.WEB / "fonts" / rest[1]).is_file():
                    return self._send(200, (webdata.WEB / "fonts" / rest[1]).read_bytes(), "font/woff2" if rest[1].endswith(".woff2") else "text/plain; charset=utf-8")
                return self._json(401, {"error": "401 未登录：请先验证超管或投手账号"})

            if not ident:
                return self._not_found()
            scope = None if ident in ("all", "_owner") else ident
            if rest == ["login"] and auth:
                return self._redirect("/")
            if not rest:
                if private_links and not urlparse(self.path).path.endswith("/"):
                    return self._redirect(base)
                rest = ["index.html"]
            if len(rest) == 1 and rest[0] in STATIC:
                return self._send(200, (webdata.WEB / rest[0]).read_bytes(), STATIC[rest[0]])
            if len(rest) == 2 and rest[0] == "fonts" and FONT.fullmatch(rest[1]) and (webdata.WEB / "fonts" / rest[1]).is_file():
                return self._send(
                    200,
                    (webdata.WEB / "fonts" / rest[1]).read_bytes(),
                    "font/woff2" if rest[1].endswith(".woff2") else "text/plain; charset=utf-8",
                )
            if len(rest) == 2 and rest[0] == "lang" and CATALOGUE.fullmatch(rest[1]) and (webdata.WEB / "lang" / rest[1]).is_file():
                return self._send(200, (webdata.WEB / "lang" / rest[1]).read_bytes(), "application/json")
            if rest == ["api", "data"]:
                asked_buyer = (query.get("buyer") or [None])[0]
                if scope and asked_buyer and asked_buyer != scope:
                    return self._json(403, {"error": "403 越权拦截：严禁跨站读取其他独立 BM 站点数据"})
                con = db.connect(cfg.db_path)
                try:
                    role = "all" if ident == "all" else "owner" if ident == "_owner" else "buyer"
                    effective_scope = scope or (asked_buyer if asked_buyer and buyer(asked_buyer) else None)
                    return self._json(200, webdata.payload(cfg, con, effective_scope, role, i18n.current(), authenticated=bool(auth)))
                finally:
                    con.close()
            if len(rest) == 2 and rest[0] == "doc":
                if rest[1] == "team":
                    if scope:
                        return self._json(403, {"error": "403 越权拦截：老板全局内参仅限超管查看"}) if auth else self._not_found()
                    return self._document("team.md", _("Team summary"), base, "#/team")
                b = buyer(rest[1])
                if b:
                    if scope and b.id != scope:
                        return self._json(403, {"error": "403 越权拦截：严禁查看其他投手作战卡"}) if auth else self._not_found()
                    return self._document(f"{b.id}.md", _("Brief · {name}", name=b.label), base, f"#/site/{b.id}/today")
            if not private_links:
                if rest == ["team"]:
                    return self._redirect("/#/team")
                if len(rest) >= 2 and rest[0] == "b" and buyer(rest[1]):
                    return self._redirect(f"/#/site/{rest[1]}/{'today' if rest[2:] == ['brief'] else 'upload'}")
            return self._not_found()

        do_HEAD = do_GET

        def _upload(self, buyer_obj, name: str | None, length: int):
            if not name:
                self._drain(length)
                return self._json(400, {"error": _("this file type is not accepted (CSV, XLSX, images, videos, notes.txt)")})
            if not disk_has_room(cfg):
                self._drain(length)
                return self._json(507, {"error": _("the server is short of disk space, so nothing was stored. Tell the owner.")})
            folder = cfg.inbox / buyer_obj.id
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
                    results = ingest.ingest_inbox(cfg, con, [buyer_obj.id])
                finally:
                    con.close()
            return self._json(
                200,
                {
                    "results": [
                        {
                            "name": r.name,
                            "kind": r.kind,
                            "status": r.status,
                            "message": r.message,
                            "rows": r.rows,
                            "date_min": r.date_min,
                            "date_max": r.date_max,
                            "warnings": r.warnings,
                            "text": r.line().strip(),
                        }
                        for r in results
                    ]
                },
            )

        def do_POST(self):
            follow_config()
            ident, rest, query, _base = self._route()
            with i18n.use(self._lang(query)):
                return self._post(ident, rest, query)

        def _post(self, ident, rest, query):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1

            if rest == ["api", "login"]:
                if length < 0 or length > MAX_JSON:
                    return self._json(413, {"error": _("that is too long")})
                try:
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    return self._json(400, {"error": _("the request could not be read")})
                matched = verify_credentials(str(body.get("username", "")), str(body.get("password", "")))
                if not matched:
                    return self._json(401, {"error": "账号或密码错误，请核对超管或投手凭证"})
                tok = secrets.token_urlsafe(24)
                sessions[tok] = matched
                save_sessions()
                role = "owner" if matched == "_owner" else "buyer"
                return self._json(
                    200,
                    {"ok": True, "role": role, "buyer": None if matched == "_owner" else matched, "token": tok},
                    extra={"Set-Cookie": f"pab_session={tok}; Path=/; HttpOnly; SameSite=Lax"},
                )

            if rest == ["api", "logout"]:
                self._drain(max(0, length))
                raw_cookie = self.headers.get("Cookie") or ""
                if raw_cookie:
                    c = SimpleCookie()
                    try:
                        c.load(raw_cookie)
                        if "pab_session" in c:
                            sessions.pop(c["pab_session"].value, None)
                            save_sessions()
                    except Exception:
                        pass
                return self._json(
                    200,
                    {"ok": True},
                    extra={"Set-Cookie": "pab_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"},
                )

            if auth and not ident:
                self._drain(max(0, length))
                return self._json(401, {"error": "401 未登录：请先登录"})

            if not ident:
                self._drain(max(0, length))
                return self._json(404, {"error": _("not found")})

            scope = None if ident in ("all", "_owner") else ident
            is_upload = rest == ["upload"]
            if length < 0 or length > (MAX_UPLOAD if is_upload else MAX_JSON):
                return self._json(413, {"error": _("file too large (limit 400 MB)") if is_upload else _("that is too long")})
            if not self._same_site():
                self._drain(length)
                return self._json(403, {"error": _("changes are only accepted from these pages themselves")})
            if is_upload:
                target_bid = (query.get("buyer") or [""])[0]
                b = buyer(target_bid)
                if not b:
                    self._drain(length)
                    return self._json(404, {"error": _("unknown site")})
                if scope and b.id != scope:
                    self._drain(length)
                    return self._json(403 if auth else 404, {"error": "403 越权拦截：严禁向其他独立 BM 站点上传文件" if auth else _("unknown site")})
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
            if rest in (["api", "ai", "config"], ["api", "ai", "test"]):
                if scope:
                    return self._json(403, {"error": "403 权限拦截：仅超级管理员可配置或测试全局 AI 密钥，配置后全员自动共享使用"})
                try:
                    with _LOCK:
                        if rest[-1] == "test":
                            return self._json(200, ai_engine.test_connection(cfg.root, override=body))
                        saved = ai_engine.save_ai_config(cfg.root, body)
                    test_res = None
                    if body.get("test") and saved.get("configured"):
                        test_res = ai_engine.test_connection(cfg.root)
                    return self._json(200, {"ok": True, "ai": saved, "test": test_res})
                except ai_engine.AIError as e:
                    return self._json(400, {"error": str(e)})
            if rest in (["api", "ai", "brief"], ["api", "ai", "chat"]):
                target = str(body.get("buyer") or body.get("target") or "").strip()
                if scope:
                    if not target:
                        target = scope
                    if target != scope:
                        return self._json(403, {"error": "403 越权拦截：投手仅可使用 AI 参谋分析本站点数据"})
                else:
                    if rest[-1] == "brief" and not buyer(target):
                        return self._json(404, {"error": _("unknown site")})
                    if rest[-1] == "chat":
                        if not target:
                            target = "team"
                        if target != "team" and not buyer(target):
                            return self._json(404, {"error": _("unknown site")})
                try:
                    con = db.connect(cfg.db_path)
                    try:
                        if rest[-1] == "brief":
                            return self._json(200, ai_engine.generate_site_brief(cfg, con, target))
                        return self._json(200, ai_engine.ask_copilot(cfg, con, str(body.get("question") or ""), target))
                    finally:
                        con.close()
                except ai_engine.AIError as e:
                    return self._json(400, {"error": str(e)})
            if rest == ["api", "analyze"]:
                with _LOCK:
                    cfg_live = config.load(cfg.root)
                    cfg.buyers = cfg_live.buyers
                    cfg.caps = cfg_live.caps
                    con = db.connect(cfg_live.db_path)
                    try:
                        ingest.ingest_inbox(cfg_live, con, [scope] if scope else None)
                        max_day_row = con.execute("SELECT MAX(date) d FROM ad_daily").fetchone()
                        as_of = str(body.get("date") or (max_day_row["d"] if max_day_row and max_day_row["d"] else "") or (date.today() - timedelta(days=1)).isoformat())
                        res_all = analyze.run_all(cfg_live, con, as_of)
                        report.write_all(cfg_live, res_all)
                        for code in i18n.enabled(cfg_live):
                            if code == i18n.DEFAULT:
                                continue
                            with i18n.use(code):
                                tr = analyze.run_all(cfg_live, con, as_of, persist=False)
                                report.write_all(cfg_live, tr, folder=cfg_live.reports / as_of / code)
                        return self._json(200, {"ok": True, "date": as_of})
                    finally:
                        con.close()
            if rest == ["api", "cap"]:
                if scope:
                    return self._json(403, {"error": "403 权限拦截：仅老板（admin）可设定站点每日预算硬上限"})
                target_b = buyer(str(body.get("buyer") or ""))
                if not target_b:
                    return self._json(404, {"error": _("unknown site")})
                try:
                    cap_val = float(body.get("cap"))
                except (TypeError, ValueError):
                    return self._json(400, {"error": "请输入大于 0 的每日预算上限金额（USD）"})
                if cap_val <= 0:
                    return self._json(400, {"error": "每日预算上限必须大于 0"})
                with _LOCK:
                    import csv as _csv

                    bpath = cfg.root / "config" / "budgets.csv"
                    write_hdr = not bpath.exists() or bpath.stat().st_size == 0
                    eff = str(body.get("effective_from") or "2020-01-01")
                    with bpath.open("a", newline="", encoding="utf-8") as fh:
                        w = _csv.writer(fh)
                        if write_hdr:
                            w.writerow(["buyer_id", "campaign", "daily_cap", "effective_from", "note"])
                        w.writerow([target_b.id, "*", f"{cap_val:g}", eff, "owner web cap"])
                        w.writerow([target_b.id, "__SITE__", f"{cap_val:g}", eff, "owner web site_cap"])
                    cfg.caps = config.load(cfg.root).caps
                return self._json(200, {"ok": True, "buyer": target_b.id, "cap": cap_val})
            actions = {
                ("api", "rec"): lambda con: set_rec(con, body, scope, strict_403=auth),
                ("api", "note"): lambda con: add_note(cfg, con, body, scope, strict_403=auth),
                ("api", "forecast"): lambda con: add_forecast(cfg, con, body, scope, strict_403=auth),
                ("api", "forecast", "delete"): lambda con: delete_forecast(con, body, scope, strict_403=auth),
            }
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


def serve(cfg, host: str, port: int, private_links: bool = False, auth: bool = False) -> int:
    handler, tokens = make_handler(cfg, private_links, auth=auth)
    httpd = ThreadingHTTPServer((host, port), handler)
    base = f"http://{host}:{port}"
    brand = cfg.domain.get("platform_name", "Peptides Ad Brain V2.1")
    if auth:
        print(f"[{brand}] RBAC 安全工作台已启动: {base}/  (按 Ctrl+C 停止)\n")
        print("  超管账号 : admin / peptides888")
        print(f"  投手账号 : {', '.join(b.id for b in cfg.buyers)} / buyer123\n")
    elif private_links:
        print(f"[{brand}] 私密隔离链接模式已启动: {base}  (按 Ctrl+C 停止)\n")
        for b in cfg.buyers:
            print(f"  {b.label:<22} {base}/u/{tokens[b.id]}/")
        print(f"  {'超管全局视角':<22} {base}/owner/{tokens['_owner']}/\n")
    else:
        print(f"[{brand}] 本地工作台已启动: {base}/  (按 Ctrl+C 停止)\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
    return 0
