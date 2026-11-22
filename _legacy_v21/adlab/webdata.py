"""What the browser pages show: one JSON-ready dict built from the latest saved analysis and the database."""
from __future__ import annotations

import json
import re
import secrets
from datetime import date, datetime, timezone
from pathlib import Path

from . import ai_engine, coach, creative, i18n, mdhtml, metrics, sites
from .i18n import N_, _

WEB = Path(__file__).resolve().parent / "web"

STAGES = [
    {"n": 0, "name": N_("Setup"), "when": N_("Tracking checks fail, or under 3 days of data, or no purchase yet")},
    {"n": 1, "name": N_("Seeding"), "when": N_("Under 10 purchases in 14 days, or sales on fewer than 3 of the last 7 days")},
    {"n": 2, "name": N_("Learning"), "when": N_("Regular purchases, but not yet on 6 of 7 days")},
    {"n": 3, "name": N_("Stabilising"), "when": N_("Sales on 6+ of 7 days; cost still swings or is below breakeven")},
    {"n": 4, "name": N_("Consistent sales"), "when": N_("Sales on 13+ of 14 days, swings no bigger than luck, at or above breakeven")},
    {"n": 5, "name": N_("Scaling"), "when": N_("Stage 4, plus 14-day ROAS above target and about 50 purchases a week")},
]
DROP_WINDOW = {"video_3s", "thruplays", "video_p25", "video_p50", "video_p75", "video_p100", "clicks_all",
               "outbound_clicks", "api", "missing", "reach", "hook_rate", "hold_rate"}
SERIES_KEEP = ("date", "spend", "purchases", "purchase_value", "store_orders", "store_net", "link_clicks", "impressions")
ANALYST_HEADING = "## Analyst notes (Claude)"

MAX_FEEDBACK = 1024 * 1024
VERDICTS = {"", "keep", "alternative", "other"}
NOTE_ID = re.compile(r"n[0-9a-z]{4,20}")


def clip(value, limit: int) -> str:
    return str(value or "").strip()[:limit]


def latest_folder(cfg) -> Path | None:
    if not cfg.reports.exists():
        return None
    folders = sorted(p for p in cfg.reports.iterdir() if p.is_dir() and any(p.glob("b*.facts.json") or p.glob("*.facts.json")))
    return folders[-1] if folders else None


def uploaded_today(con, buyer_id: str) -> set:
    today = date.today().isoformat()
    return {
        r["kind"]
        for r in con.execute(
            "SELECT DISTINCT kind FROM files WHERE buyer_id=? AND ingested_at>=? AND status IN ('ok','warn')",
            (buyer_id, today),
        )
    }


def upload_state(con, buyer_id: str) -> dict:
    ads_to = metrics.data_span(con, buyer_id)[1]
    orders_to = metrics.orders_span(con, buyer_id)[1]
    beh = con.execute("SELECT MAX(date_end) d FROM behavior WHERE buyer_id=?", (buyer_id,)).fetchone()["d"]
    recent = [
        dict(r)
        for r in con.execute(
            "SELECT name, kind, status, message, ingested_at AS at FROM files WHERE buyer_id=? ORDER BY ingested_at DESC, name DESC LIMIT 8",
            (buyer_id,),
        )
    ]
    return {"today": sorted(uploaded_today(con, buyer_id)), "ads_to": ads_to, "orders_to": orders_to, "behavior_to": beh, "recent": recent}


def in_language(folder: Path, name: str, lang: str) -> Path:
    translated = folder / lang / name
    return translated if lang != i18n.DEFAULT and translated.exists() else folder / name


def analyst_notes(folder: Path, buyer_id: str, lang: str = i18n.DEFAULT) -> str:
    for brief in dict.fromkeys((in_language(folder, f"{buyer_id}.md", lang), folder / f"{buyer_id}.md")):
        text = brief.read_text(encoding="utf-8") if brief.exists() else ""
        if ANALYST_HEADING in text:
            body = text.split(ANALYST_HEADING, 1)[1]
            body = re.split(r"^## ", body, maxsplit=1, flags=re.M)[0].strip()
            if body:
                return mdhtml.render(body)
    return ""


def _slim(a: dict) -> dict:
    a = dict(a)
    if "windows" in a:
        a["windows"] = {k: {m: v for m, v in w.items() if m not in DROP_WINDOW} for k, w in a["windows"].items()}
    if "series" in a:
        a["series"] = [{k: d.get(k) for k in SERIES_KEEP} for d in a["series"]]
    return a


def _site(cfg, con, buyer, folder: Path | None, lang: str = i18n.DEFAULT) -> dict:
    a = None
    facts = in_language(folder, f"{buyer.id}.facts.json", lang) if folder else None
    if facts and facts.exists():
        try:
            a = _slim(json.loads(facts.read_text(encoding="utf-8")))
        except ValueError:
            a = None
    if a is None:
        a = {
            "status": "no_data",
            "as_of": None,
            "recs": [],
            "gaps": [{"kind": "meta", "what": _("Meta ads export"), "detail": _("nothing analysed yet")}],
        }
    a["buyer"] = {
        "id": buyer.id,
        "name": buyer.label,
        "site": buyer.site,
        "experience": buyer.experience,
        **({"persona": buyer.persona} if buyer.persona else {}),
    }
    ids = [r["id"] for r in a.get("recs", []) if r.get("id")]
    if ids:
        rows = {
            r["id"]: r
            for r in con.execute(
                f"SELECT id, status, decided_at, decision_note FROM recommendations WHERE id IN ({','.join('?' * len(ids))})",
                ids,
            )
        }
        for r in a["recs"]:
            row = rows.get(r.get("id"))
            r["live"] = bool(row)
            if row:
                r.update(status=row["status"], decided_at=row["decided_at"], decision_note=row["decision_note"])
    a["notes"] = [
        dict(r)
        for r in con.execute("SELECT date, author, text FROM notes WHERE buyer_id=? ORDER BY id DESC LIMIT 8", (buyer.id,))
    ]
    a["upload"] = upload_state(con, buyer.id)
    a["removable"] = a["status"] == "no_data" and sites.is_empty(cfg, con, buyer.id)
    a["analyst_html"] = analyst_notes(folder, buyer.id, lang) if folder else ""
    return a


def feedback_path(cfg) -> Path:
    return cfg.root / "data" / "feedback.jsonl"


def feedback_view(cfg) -> dict:
    notes, verdicts = {}, {}
    path = feedback_path(cfg)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("kind") == "note":
                notes[e["id"]] = {k: e.get(k, "") for k in ("id", "screen", "target", "text", "at")}
            elif e.get("kind") == "delete":
                notes.pop(e.get("id"), None)
            elif e.get("kind") == "requirement":
                verdicts[e["id"]] = {"verdict": e.get("verdict", ""), "comment": e.get("comment", "")}
    return {"notes": list(reversed(list(notes.values()))), "verdicts": verdicts}


def feedback_entry(body: dict) -> dict | None:
    kind, now = body.get("kind"), datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="seconds")
    if kind == "note":
        text = clip(body.get("text"), 2000)
        if not text:
            return None
        given = str(body.get("id", ""))
        return {
            "kind": "note",
            "id": given if NOTE_ID.fullmatch(given) else "n" + secrets.token_hex(5),
            "screen": clip(body.get("screen"), 200),
            "target": clip(body.get("target"), 200),
            "text": text,
            "at": now.date().isoformat(),
            "ts": stamp,
        }
    if kind == "delete" and NOTE_ID.fullmatch(str(body.get("id", ""))):
        return {"kind": "delete", "id": body["id"], "ts": stamp}
    if kind == "requirement" and re.fullmatch(r"R\d{1,3}", str(body.get("id", ""))) and body.get("verdict", "") in VERDICTS:
        return {"kind": "requirement", "id": body["id"], "verdict": body.get("verdict", ""), "comment": clip(body.get("comment"), 400), "ts": stamp}
    return None


def add_feedback(cfg, body: dict) -> tuple[int, dict]:
    entry = feedback_entry(body)
    if not entry:
        return 400, {"error": _("that is not a note")}
    path = feedback_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > MAX_FEEDBACK:
        return 507, {"error": _("the feedback file is full; tell the owner")}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return 200, {"ok": True, "id": entry["id"]}


def payload(cfg, con, buyer_scope: str | None = None, role: str = "all", lang: str | None = None, authenticated: bool = False) -> dict:
    lang = i18n.pick(cfg, lang)
    with i18n.use(lang):
        return _payload(cfg, con, buyer_scope, role, lang, authenticated)


def _payload(cfg, con, buyer_scope: str | None, role: str, lang: str, authenticated: bool) -> dict:
    folder = latest_folder(cfg)
    buyers = [b for b in cfg.buyers if not buyer_scope or b.id == buyer_scope]
    sites_list = [_site(cfg, con, b, folder, lang) for b in buyers]
    everyone = [_site(cfg, con, b, folder, lang) for b in cfg.buyers] if buyer_scope else sites_list
    ok_all = [a for a in everyone if a.get("status") == "ok"]
    as_of = max((a["as_of"] for a in ok_all), default=None)
    case = coach.case_of_the_day(ok_all, folder.name) if folder and ok_all else None
    if buyer_scope and case and case["buyer_id"] != buyer_scope:
        case = None
    where, params = ("WHERE buyer_id=?", (buyer_scope,)) if buyer_scope else ("", ())
    forecasts = [dict(r) for r in con.execute(f"SELECT * FROM predictions {where} ORDER BY id DESC LIMIT 200", params)]
    choices = json.loads((WEB / "requirements.json").read_text(encoding="utf-8"))
    fb = feedback_view(cfg) if not buyer_scope else {"notes": [], "verdicts": {}}
    words = lambda q: {**q, **{k: _(q[k]) for k in ("title", "choice", "alternative") if q.get(k)}}  # noqa: E731

    boss_briefing = {}
    if not buyer_scope and folder:
        tf = in_language(folder, "team.facts.json", lang)
        if tf.exists():
            try:
                boss_briefing = json.loads(tf.read_text(encoding="utf-8")).get("boss_briefing", {})
            except ValueError:
                boss_briefing = {}

    return {
        "brand": cfg.domain.get("short_brand", "Peptides Ad Brain V2.1"),
        "platform_name": cfg.domain.get("platform_name", "Peptides Ad Brain V2.1"),
        "authenticated": authenticated,
        "ai": ai_engine.public_ai_status(cfg.root, is_owner=not buyer_scope),
        "synthetic": (cfg.root / ".adlab-demo").exists(),
        "role": role,
        "lang": lang,
        "ui_language_switch": bool(cfg.settings["general"].get("ui_language_switch", False)),
        "languages": [{"code": c, **i18n.LANGUAGES[c]} for c in i18n.enabled(cfg)],
        "date": folder.name if folder else None,
        "currency": next((a["currency"] for a in ok_all if a.get("currency")), "$"),
        "stages": [{"n": st["n"], "name": _(st["name"]), "when": _(st["when"])} for st in STAGES],
        "sites": sites_list,
        "boss_briefing": boss_briefing,
        "tags": creative.tag_table(con, as_of, [b.id for b in cfg.buyers]) if as_of and not buyer_scope else [],
        "case": case,
        "forecasts": forecasts,
        "calibration": coach.calibration(con),
        "metrics": sorted(coach.METRICS),
        "choices": [words(q) for q in choices.get("tentative", [])] if not buyer_scope else [],
        "verdicts": fb["verdicts"],
        "feedback": fb["notes"],
    }
