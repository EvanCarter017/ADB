"""Command line: `python -m adlab <command>`.

Daily use is one command:  python -m adlab daily
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from . import analyze, coach, config, db, i18n, ingest, metrics, report, review, rules, sites, util


def _con(cfg):
    return db.connect(cfg.db_path)


def _yesterday() -> str:
    return (date.today() - timedelta(days=1)).isoformat()


def cmd_init(cfg, args) -> int:
    for b in cfg.buyers:
        sites.prepare(cfg, b)
    for d in (cfg.archive, cfg.reports, cfg.root / "data"):
        d.mkdir(parents=True, exist_ok=True)
    _con(cfg).close()
    print(f"Ready at {cfg.root}")
    print(f"  buyers: {', '.join(b.id for b in cfg.buyers)}")
    print(f"  database: {cfg.db_path}")
    print("  next: drop exports into inbox/<buyer>/ and run `python -m adlab daily`")
    return 0


def cmd_ingest(cfg, args) -> int:
    con = _con(cfg)
    try:
        results = ingest.ingest_inbox(cfg, con, [args.buyer] if args.buyer else None)
    finally:
        con.close()
    if not results:
        print("Inbox is empty.")
    for r in results:
        print(r.line())
    return 1 if any(r.status == "error" for r in results) else 0


def cmd_status(cfg, args) -> int:
    con = _con(cfg)
    try:
        today = date.today().isoformat()
        print(f"Upload status on {today} (ad data expected through {_yesterday()})\n")
        for b in cfg.buyers:
            first, last = metrics.data_span(con, b.id)
            _, o_last = metrics.orders_span(con, b.id)
            beh = con.execute("SELECT MAX(date_end) d FROM behavior WHERE buyer_id=?", (b.id,)).fetchone()["d"]
            ncre = con.execute("SELECT COUNT(*) n FROM creative_assets WHERE buyer_id=?", (b.id,)).fetchone()["n"]
            up = con.execute(
                "SELECT COUNT(*) n FROM files WHERE buyer_id=? AND ingested_at>=? AND status IN ('ok','warn')",
                (b.id, today),
            ).fetchone()["n"]
            waiting = len(ingest._inbox_files(cfg.inbox / b.id))
            rejected = (
                len(list((cfg.inbox / b.id / "_rejected").glob("*.reason.txt")))
                if (cfg.inbox / b.id / "_rejected").exists()
                else 0
            )
            flag = "OK " if last and last >= _yesterday() else "LATE" if last else "NONE"
            print(
                f"  {flag} {b.id:<8} {b.label:<18} ads→{last or '–':<10} orders→{o_last or '–':<10} behaviour→{beh or '–':<10} "
                f"creatives:{ncre:<3} loaded today:{up} waiting:{waiting} rejected:{rejected}"
            )
    finally:
        con.close()
    return 0


def cmd_daily(cfg, args) -> int:
    con = _con(cfg)
    try:
        if not args.no_ingest:
            results = ingest.ingest_inbox(cfg, con, [args.buyer] if args.buyer else None)
            if results:
                print("Ingest:")
                for r in results:
                    print(r.line())
                print()
        day = args.date or _yesterday()
        result = analyze.run_all(cfg, con, day, [args.buyer] if args.buyer else None)
        resolved = coach.resolve_predictions(con, day)
        reviewed = review.run(cfg, con, day)
        paths = report.write_all(cfg, result, analyze.translations(cfg, con, day, [args.buyer] if args.buyer else None))
    finally:
        con.close()

    print(f"Analysis for {day}:")
    for a in result["analyses"]:
        if a.get("status") != "ok":
            print(f"  {a['buyer']['id']:<8} no data")
            continue
        p1 = sum(1 for r in a["recs"] if r["priority"] == 1)
        t = a["plan"]["totals"]
        print(
            f"  {a['buyer']['id']:<8} stage {a['stage']['stage']} {a['stage']['name']:<16} tracking {a['tracking']['health']:<4} "
            f"data→{a['as_of']} recs {len(a['recs'])} (P1: {p1})  budget {t['current']:.0f}→{t['proposed']:.0f}"
            + (f" / cap {t['cap']:.0f}" if t["cap"] is not None else " / cap not set")
        )
    if reviewed:
        print(f"\nReviewed {len(reviewed)} past recommendation(s): `python -m adlab rec list --reviewed`")
    if resolved:
        print(f"Scored {len(resolved)} trainee forecast(s): `python -m adlab trainee score`")
    print(f"\nReports: {paths[-1].parent}")
    for p in paths:
        print(f"  {p.relative_to(cfg.root)}")
    others = i18n.enabled(cfg)[1:]
    if others:
        print(f"  the same in {', '.join(others)}: one folder each beside them")
    return 0


def cmd_cap(cfg, args) -> int:
    eff = args.effective or date.today().isoformat()
    config.append_cap(cfg, args.buyer, args.campaign, args.amount, eff, args.note or "")
    scope = "every campaign without its own cap" if args.campaign == "*" else f"campaign '{args.campaign}'"
    print(f"Cap set: {args.buyer} · {scope} · {args.amount:g}/day from {eff}")
    return 0


def cmd_caps(cfg, args) -> int:
    if not cfg.caps:
        print('No caps set. Use: python -m adlab cap <buyer> <campaign id | name | "*" | "__SITE__"> <amount>')
        return 0
    for c in sorted(cfg.caps, key=lambda c: (c.buyer_id, c.campaign, c.effective_from)):
        print(f"  {c.buyer_id:<8} {c.campaign:<40} {c.daily_cap:>8g}/day  from {c.effective_from}  {c.note}")
    return 0


def cmd_rec(cfg, args) -> int:
    con = _con(cfg)
    try:
        if args.rec_cmd == "list":
            where, params = ["1=1"], []
            if args.buyer:
                where.append("buyer_id=?")
                params.append(args.buyer)
            if args.date:
                where.append("date=?")
                params.append(args.date)
            if args.status:
                where.append("status=?")
                params.append(args.status)
            if args.reviewed:
                where.append("reviewed_at IS NOT NULL")
            elif not args.date and not args.status:
                last = con.execute("SELECT MAX(date) d FROM recommendations").fetchone()["d"]
                where.append("date=?")
                params.append(last)
            rows = con.execute(
                f"SELECT * FROM recommendations WHERE {' AND '.join(where)} ORDER BY buyer_id, date, priority, id",
                params,
            ).fetchall()
            for r in rows:
                print(
                    f"#{r['id']:<5} {r['date']} {r['buyer_id']:<6} P{r['priority']} {r['rule_id']:<4} [{r['status']:<8}] {r['title']}"
                )
                if args.reviewed and r["outcome_note"]:
                    print(f"        → {r['outcome']}: {r['outcome_note'].split(' | ')[0]}")
            if not rows:
                print("No recommendations match.")
            return 0
        status = {"done": "done", "accept": "accepted", "reject": "rejected", "reopen": "proposed"}[args.rec_cmd]
        n = 0
        for rid in args.ids:
            cur = con.execute(
                "UPDATE recommendations SET status=?, decided_at=?, decision_note=? WHERE id=?",
                (status, datetime.now().isoformat(timespec="seconds"), args.note, rid),
            )
            n += cur.rowcount
            if not cur.rowcount:
                print(f"  #{rid}: not found")
        con.commit()
        print(f"{n} recommendation(s) marked {status}.")
        return 0
    finally:
        con.close()


def cmd_note(cfg, args) -> int:
    cfg.buyer(args.buyer)
    con = _con(cfg)
    try:
        con.execute(
            "INSERT INTO notes (buyer_id, date, author, text, created_at) VALUES (?,?,?,?,?)",
            (
                args.buyer,
                args.date or date.today().isoformat(),
                args.author or "owner",
                args.text,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        con.commit()
    finally:
        con.close()
    print("Note saved.")
    return 0


def cmd_creative(cfg, args) -> int:
    cfg.buyer(args.buyer)
    con = _con(cfg)
    try:
        if args.creative_cmd == "list":
            rows = con.execute(
                "SELECT a.code, a.filename, a.media_type, a.first_seen, a.phash, a.compliance_status, "
                "(SELECT GROUP_CONCAT(tag_type || '=' || tag_value, ', ') FROM creative_tags t "
                " WHERE t.buyer_id=a.buyer_id AND t.code=a.code) tags "
                "FROM creative_assets a WHERE a.buyer_id=? ORDER BY a.first_seen DESC, a.filename",
                (args.buyer,),
            ).fetchall()
            for r in rows:
                if args.untagged and r["tags"]:
                    continue
                print(
                    f"  {r['code'] or '(no code)':<8} {r['media_type']:<6} {r['first_seen']}  "
                    f"{r['filename']}  [{r['tags'] or 'untagged'}]  gate:{r['compliance_status'] or 'ok'}"
                )
            if not rows:
                print("No creative files on record.")
            return 0
        code = args.code.upper()
        for pair in args.tags:
            if "=" not in pair:
                print(f"Tags are written key=value (got '{pair}').")
                return 2
            k, v = pair.split("=", 1)
            con.execute(
                "INSERT OR REPLACE INTO creative_tags (buyer_id, code, tag_type, tag_value, source) VALUES (?,?,?,?, 'manual')",
                (args.buyer, code, k.strip().lower(), v.strip().lower()),
            )
        con.commit()
        print(f"{code}: {len(args.tags)} tag(s) saved.")
        return 0
    finally:
        con.close()


def cmd_trainee(cfg, args) -> int:
    con = _con(cfg)
    try:
        if args.trainee_cmd == "predict":
            cfg.buyer(args.buyer)
            if args.metric not in coach.METRICS:
                print(f"Metric must be one of: {', '.join(sorted(coach.METRICS))}")
                return 2
            if (args.below is None) == (args.above is None):
                print("Give exactly one of --below or --above.")
                return 2
            if not 50 <= args.confidence <= 99:
                print("Confidence is how sure you are that your statement comes true: 50 (coin flip) to 99.")
                return 2
            _, last = metrics.data_span(con, args.buyer)
            made = last or _yesterday()
            due = util.shift(made, args.days)
            op, thr = ("below", args.below) if args.below is not None else ("above", args.above)
            con.execute(
                "INSERT INTO predictions (who, buyer_id, made_on, metric, op, threshold, window_days, due, confidence, note) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (args.who, args.buyer, made, args.metric, op, thr, args.days, due, args.confidence / 100.0, args.note),
            )
            con.commit()
            print(
                f"Logged: {args.who} is {args.confidence}% sure that {args.buyer}'s {args.days}-day {args.metric} "
                f"ending {due} will be {op} {thr:g}. It will be scored automatically."
            )
            return 0
        if args.trainee_cmd == "score":
            coach.resolve_predictions(con, _yesterday())
            cal = coach.calibration(con, args.who)
            if not cal["n"]:
                print("No scored forecasts yet.")
                return 0
            print(
                f"{cal['n']} scored forecast(s) · right {cal['hit_rate']:.0%} of the time · Brier score {cal['brier']:.3f} "
                "(0 = perfect, 0.25 = coin flip)"
            )
            for row in cal["table"]:
                print(f"  said {row['said']:<8} → happened {row['happened']:.0%}  (n={row['n']})")
            print("Well calibrated means: of the things you call 70% likely, about 70% happen.")
            return 0
        day = args.date or _yesterday()
        with i18n.use(i18n.pick(cfg, None)):
            result = analyze.run_all(cfg, con, day)
        c = result.get("case")
        if not c:
            print("No case available for that date.")
            return 0
        print(
            f"Topic: {c['topic']}\nAccount: {c['buyer']} · {c['entity']}\n\nSituation: {c['situation']}\n\nYour call: {c['question']}\n"
        )
        if args.answer:
            print(f"Recommendation: {c['answer']}\n\nPrinciple: {c['principle']}")
        else:
            print("(run again with --answer to see the recommendation and the principle)")
        return 0
    finally:
        con.close()


def cmd_rulebook(cfg, args) -> int:
    text = rules.rulebook_markdown()
    if args.write:
        path = cfg.root / "docs" / "06-rulebook.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"Wrote {path}")
    else:
        print(text)
    return 0


def cmd_translate(cfg, args) -> int:
    others = i18n.written(cfg)
    if not others:
        print("No further language is enabled: see [general] languages in config/settings.toml.")
        return 0
    days = (
        sorted(p.name for p in cfg.reports.iterdir() if p.is_dir() and any(p.glob("*.facts.json")))
        if cfg.reports.exists()
        else []
    )
    day = args.date or (days[-1] if days else None)
    if not day or not (cfg.reports / day).is_dir():
        print("No analysis to translate yet. Run `python -m adlab daily` first.")
        return 1
    con = _con(cfg)
    try:
        for code, result in analyze.translations(cfg, con, day).items():
            with i18n.use(code):
                report._write(cfg.reports / day / code, result, cfg)
            print(f"  {code}: {(cfg.reports / day / code).relative_to(cfg.root)}/")
    finally:
        con.close()
    return 0


def cmd_site(cfg, args) -> int:
    if args.site_cmd == "list":
        for b in cfg.buyers:
            print(f"  {b.id:<8} {b.label:<24} {b.site or '(no address)':<32} {b.experience}")
        return 0
    try:
        if args.site_cmd == "add":
            b = sites.add(cfg, args.name, args.site, args.experience)
            print(f"Added {b.id}: {b.label} · {b.site} ({b.experience})")
            print(f"  uploads go to inbox/{b.id}/ or the site's Upload tab; it joins the next `python -m adlab daily`")
            print(
                f'  still the owner\'s to set: the daily cap (python -m adlab cap {b.id} "*" <amount>) and '
                "gross_margin_pct in config/buyers.toml"
            )
        else:
            con = _con(cfg)
            try:
                b = sites.remove(cfg, con, args.id)
            finally:
                con.close()
            print(f"Removed {b.id}: {b.label} · {b.site}")
    except sites.Refused as e:
        print(e.message, file=sys.stderr)
        return 1
    return 0


def cmd_serve(cfg, args) -> int:
    from . import portal

    return portal.serve(cfg, args.host, args.port, args.private_links, auth=args.auth)


def cmd_demo(cfg, args) -> int:
    from . import demo

    return demo.run(Path(args.dir).resolve() if args.dir else cfg.root / "demo", args.end, args.days, args.seed)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="adlab",
        description="Peptides Ad Brain V2.1 — 多肽广告全局数据大脑与千人千面投手带教系统",
    )
    p.add_argument("--home", help="project folder (default: this repository, or $ADLAB_HOME)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="create folders, database and upload links").set_defaults(fn=cmd_init)

    s = sub.add_parser("ingest", help="load everything waiting in inbox/")
    s.add_argument("--buyer")
    s.set_defaults(fn=cmd_ingest)

    sub.add_parser("status", help="who has uploaded what").set_defaults(fn=cmd_status)

    s = sub.add_parser("daily", help="ingest + analyse + write the briefs (the one daily command)")
    s.add_argument("--date", help="analyse this day (YYYY-MM-DD). Default: yesterday")
    s.add_argument("--buyer")
    s.add_argument("--no-ingest", action="store_true")
    s.set_defaults(fn=cmd_daily)

    s = sub.add_parser("cap", help="set a campaign's or site's daily budget cap")
    s.add_argument("buyer")
    s.add_argument("campaign", help='campaign ID, exact name, "*" for buyer default, or "__SITE__" for site total cap')
    s.add_argument("amount", type=float)
    s.add_argument("--effective", help="YYYY-MM-DD (default today)")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_cap)
    sub.add_parser("caps", help="list caps").set_defaults(fn=cmd_caps)

    s = sub.add_parser("rec", help="the decision journal")
    rs = s.add_subparsers(dest="rec_cmd", required=True)
    l = rs.add_parser("list")
    l.add_argument("--buyer")
    l.add_argument("--date")
    l.add_argument("--status")
    l.add_argument("--reviewed", action="store_true", help="show recommendations whose outcome has been reviewed")
    for name in ("done", "accept", "reject", "reopen"):
        x = rs.add_parser(name)
        x.add_argument("ids", nargs="+", type=int)
        x.add_argument("--note")
    s.set_defaults(fn=cmd_rec)

    s = sub.add_parser("note", help="record what was changed in an account and why")
    s.add_argument("buyer")
    s.add_argument("text")
    s.add_argument("--date")
    s.add_argument("--author")
    s.set_defaults(fn=cmd_note)

    s = sub.add_parser("creative", help="creative files and tags")
    cs = s.add_subparsers(dest="creative_cmd", required=True)
    l = cs.add_parser("list")
    l.add_argument("buyer")
    l.add_argument("--untagged", action="store_true")
    t = cs.add_parser("tag")
    t.add_argument("buyer")
    t.add_argument("code")
    t.add_argument("tags", nargs="+", help="key=value")
    s.set_defaults(fn=cmd_creative)

    s = sub.add_parser("trainee", help="case of the day and forecast scoring")
    ts = s.add_subparsers(dest="trainee_cmd", required=True)
    c = ts.add_parser("case")
    c.add_argument("--date")
    c.add_argument("--answer", action="store_true")
    pr = ts.add_parser("predict")
    pr.add_argument("--who", required=True)
    pr.add_argument("--buyer", required=True)
    pr.add_argument("--metric", required=True)
    pr.add_argument("--below", type=float)
    pr.add_argument("--above", type=float)
    pr.add_argument("--days", type=int, default=7)
    pr.add_argument("--confidence", type=float, required=True)
    pr.add_argument("--note")
    sc = ts.add_parser("score")
    sc.add_argument("--who")
    s.set_defaults(fn=cmd_trainee)

    s = sub.add_parser("rulebook", help="print every rule and the principle behind it")
    s.add_argument("--write", action="store_true", help="write docs/06-rulebook.md")
    s.set_defaults(fn=cmd_rulebook)

    s = sub.add_parser("translate", help="write the last analysed day again in the further languages")
    s.add_argument("--date")
    s.set_defaults(fn=cmd_translate)

    s = sub.add_parser("site", help="list the sites, add one, or remove one that has nothing stored yet")
    ss = s.add_subparsers(dest="site_cmd", required=True)
    ss.add_parser("list")
    x = ss.add_parser("add")
    x.add_argument("name", help="the buyer's name")
    x.add_argument("site", help="the store's domain")
    x.add_argument("--experience", choices=sites.EXPERIENCE, default="intermediate")
    x = ss.add_parser("remove")
    x.add_argument("id")
    s.set_defaults(fn=cmd_site)

    s = sub.add_parser("serve", help="the team's pages in the browser: every site, decisions, uploads, trainee")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument(
        "--private-links",
        action="store_true",
        help="nothing at /: one secret link per buyer (own site only) and one for the owner",
    )
    s.add_argument(
        "--auth",
        action="store_true",
        help="require login session (admin / buyer RBAC with strict 403 cross-site isolation)",
    )
    s.set_defaults(fn=cmd_serve)

    s = sub.add_parser("demo", help="build a sandbox with synthetic Peptides data for five buyers and run the pipeline")
    s.add_argument("--dir")
    s.add_argument("--end", help="last day of synthetic data (default yesterday)")
    s.add_argument("--days", type=int, default=14)
    s.add_argument("--seed", type=int, default=7)
    s.set_defaults(fn=cmd_demo)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = config.load(args.home)
        return args.fn(cfg, args)
    except (KeyError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
