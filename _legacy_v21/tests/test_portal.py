"""The browser pages: one address by default, private links as an option; what they show and what they may change."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import helpers
from adlab import config, db, demo, portal, sites, webdata


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Site:
    """The pages on a free loopback port for the duration of one test."""

    def __init__(self, cfg, private_links=False):
        handler, self.tokens = portal.make_handler(cfg, private_links)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def call(self, path, body=None, headers=None):
        """GET, or POST when a body is given (dict → JSON, bytes → raw). Returns (status, text, headers)."""
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        req = urllib.request.Request(self.base + path, data=data, headers=headers or {}, method="POST" if data is not None else "GET")
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=10) as r:
                return r.status, r.read().decode("utf-8", "replace"), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace"), e.headers

    def data(self, prefix=""):
        return json.loads(self.call(prefix + "/api/data")[1])


class EmptyWorkspace(unittest.TestCase):
    private_links = False

    def setUp(self):
        self.tmp, self.cfg, con = helpers.workspace(buyers=("b1", "b2"))
        con.close()
        self.site = Site(self.cfg, self.private_links)

    def tearDown(self):
        self.site.close()
        self.tmp.cleanup()

    def con(self):
        return db.connect(self.cfg.db_path)


class OneAddress(EmptyWorkspace):
    def test_the_application_and_its_files_are_served(self):
        code, body, headers = self.site.call("/")
        self.assertEqual(code, 200)
        self.assertIn('src="app.js"', body)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        for path in ("/app.js", "/app.css", "/fonts/ibm-plex-sans-latin-400.woff2", "/doc/b1", "/doc/team"):
            self.assertEqual(self.site.call(path)[0], 200, path)

    def test_nothing_else_is_served(self):
        for path in ("/requirements.json", "/webdata.py", "/fonts/../app.js", "/fonts/x.woff2", "/api/nothing", "/doc/nobody",
                     "/b/nobody", "/u/anything", "/owner/anything", "/../config/buyers.toml"):
            self.assertEqual(self.site.call(path)[0], 404, path)

    def test_a_workspace_without_analysis_still_shows_every_buyer(self):
        d = self.site.data()
        self.assertEqual((d["role"], d["date"], d["synthetic"]), ("all", None, False))
        self.assertEqual([(s["buyer"]["id"], s["status"]) for s in d["sites"]], [("b1", "no_data"), ("b2", "no_data")])
        self.assertEqual(d["sites"][0]["upload"], {"today": [], "ads_to": None, "orders_to": None, "behavior_to": None, "recent": []})
        self.assertTrue(d["choices"])
        (self.cfg.root / ".adlab-demo").write_text("x")
        self.assertTrue(self.site.data()["synthetic"])

    def test_addresses_of_the_earlier_pages_lead_into_the_new_ones(self):
        for old, new in (("/team", "/#/team"), ("/b/b1", "/#/site/b1/upload"), ("/b/b1/brief", "/#/site/b1/today")):
            code, _, headers = self.site.call(old)
            self.assertEqual((code, headers["Location"]), (302, new), old)

    def test_an_upload_is_checked_on_the_spot_and_shows_up(self):
        csv_text = ",".join(helpers.META_COLS) + "\n" + ",".join(str(x) for x in helpers.meta_row("2026-11-10")) + "\n"
        code, body, _ = self.site.call("/upload?buyer=b1&name=export.csv", csv_text.encode())
        self.assertEqual(code, 200)
        result = json.loads(body)["results"][0]
        self.assertEqual((result["status"], result["kind"], result["date_min"]), ("ok", "meta", "2026-11-10"))
        up = self.site.data()["sites"][0]["upload"]
        self.assertEqual((up["today"], up["ads_to"], up["recent"][0]["name"]), (["meta"], "2026-11-10", "export.csv"))
        self.assertEqual(self.site.call("/upload?buyer=b1&name=notes.exe", b"x")[0], 400)
        self.assertEqual(self.site.call("/upload?buyer=nobody&name=export.csv", b"x")[0], 404)

    def test_another_website_cannot_change_anything_through_a_visitor(self):
        elsewhere = {"Origin": "http://elsewhere.example"}
        self.assertEqual(self.site.call("/upload?buyer=b1&name=export.csv", b"a,b\n1,2\n", elsewhere)[0], 403)
        self.assertEqual(self.site.call("/api/note", {"buyer": "b1", "text": "hello"}, elsewhere)[0], 403)
        self.assertEqual([p.name for p in (self.cfg.inbox / "b1").iterdir()], [])
        self.assertEqual(self.site.data()["sites"][0]["notes"], [])
        self.assertEqual(self.site.call("/api/note", {"buyer": "b1", "text": "Paused ad set X."}, {"Origin": self.site.base})[0], 200)

    def test_uploads_stop_before_the_disk_is_full(self):
        real = portal.MIN_FREE_BYTES
        portal.MIN_FREE_BYTES = 1 << 62
        try:
            code, body, _ = self.site.call("/upload?buyer=b1&name=export.csv", b"a,b\n1,2\n")
        finally:
            portal.MIN_FREE_BYTES = real
        self.assertEqual(code, 507)
        self.assertTrue("磁盘空间" in json.loads(body)["error"] or "disk space" in json.loads(body)["error"])
        self.assertEqual([p.name for p in (self.cfg.inbox / "b1").iterdir()], [])

    def test_a_site_can_be_added_and_is_usable_at_once(self):
        code, body, _ = self.site.call("/api/site", {"name": "Dana Okafor", "site": "https://www.store.example/shop", "experience": "novice"})
        self.assertEqual((code, json.loads(body)), (200, {"ok": True, "id": "b3"}))
        added = self.site.data()["sites"][-1]
        self.assertEqual((added["buyer"], added["status"], added["removable"]),
                         ({"id": "b3", "name": "Dana Okafor", "site": "store.example", "experience": "novice"}, "no_data", True))
        code, body, _ = self.site.call("/api/site", {"name": "Someone Else", "site": "store.example"})
        self.assertEqual((code, json.loads(body)["field"]), (409, "site"))
        code, body, _ = self.site.call("/api/site", {"name": "", "site": "other.example"})
        self.assertEqual((code, json.loads(body)["field"]), (400, "name"))
        self.assertEqual(self.site.call("/api/site", {"name": "Someone", "site": "other.example"}, {"Origin": "http://elsewhere.example"})[0], 403)
        self.assertEqual(self.site.call("/doc/b3")[0], 200)
        self.assertEqual(self.site.call("/b/b3")[2]["Location"], "/#/site/b3/upload")
        self.assertEqual(self.site.call("/api/note", {"buyer": "b3", "text": "First campaign goes live on Monday."})[0], 200)
        self.assertFalse(self.site.data()["sites"][-1]["removable"])
        self.assertEqual(self.site.call("/api/site/delete", {"id": "b3"})[0], 409)  # it has a note now: it stays on the record
        self.assertEqual(len(self.site.data()["sites"]), 3)

    def test_a_site_added_by_mistake_can_be_taken_back(self):
        self.site.call("/api/site", {"name": "Dana", "site": "store.example"})
        self.assertEqual(self.site.call("/api/site/delete", {"id": "b3"})[0], 200)
        self.assertEqual([s["buyer"]["id"] for s in self.site.data()["sites"]], ["b1", "b2"])
        self.assertEqual(self.site.call("/api/site/delete", {"id": "b3"})[0], 404)
        self.assertEqual(self.site.call("/upload?buyer=b3&name=export.csv", b"a,b\n1,2\n")[0], 404)

    def test_the_pages_follow_a_site_added_from_the_command_line(self):
        sites.add(config.load(self.cfg.root), "Dana", "store.example")  # another process, as `adlab site add` is
        self.assertEqual([s["buyer"]["id"] for s in self.site.data()["sites"]], ["b1", "b2", "b3"])
        self.assertEqual(self.site.call("/api/note", {"buyer": "b3", "text": "Pixel installed."})[0], 200)

    def test_a_note_is_stored_with_its_buyer(self):
        self.assertEqual(self.site.call("/api/note", {"buyer": "b2", "text": "  "})[0], 400)
        self.assertEqual(self.site.call("/api/note", {"buyer": "nobody", "text": "x"})[0], 404)
        self.assertEqual(self.site.call("/api/note", {"buyer": "b2", "text": "Lowered ad set B to $30."})[0], 200)
        notes = {s["buyer"]["id"]: [n["text"] for n in s["notes"]] for s in self.site.data()["sites"]}
        self.assertEqual(notes, {"b1": [], "b2": ["Lowered ad set B to $30."]})

    def test_a_forecast_is_logged_checked_and_removable_until_scored(self):
        good = {"who": "Eli", "buyer": "b1", "metric": "cpa", "op": "below", "threshold": 30, "days": 7, "confidence": 70}
        for bad in ({**good, "who": ""}, {**good, "threshold": 0}, {**good, "metric": "luck"}, {**good, "confidence": 100},
                    {**good, "buyer": "nobody"}, {**good, "threshold": "soon"}):
            self.assertIn(self.site.call("/api/forecast", bad)[0], (400, 404), bad)
        code, body, _ = self.site.call("/api/forecast", good)
        self.assertEqual(code, 200)
        fid = json.loads(body)["id"]
        f = self.site.data()["forecasts"][0]
        self.assertEqual((f["who"], f["metric"], f["op"], f["threshold"], f["confidence"], f["resolved"]), ("Eli", "cpa", "below", 30.0, 0.7, 0))
        con = self.con()
        con.execute("UPDATE predictions SET resolved=1, came_true=1, actual=28 WHERE id=?", (fid,))
        con.commit()
        con.close()
        self.assertEqual(self.site.call("/api/forecast/delete", {"id": fid})[0], 409)  # a scored forecast stays on the record
        self.assertEqual(self.site.data()["calibration"]["n"], 1)
        second = json.loads(self.site.call("/api/forecast", good)[1])["id"]
        self.assertEqual(self.site.call("/api/forecast/delete", {"id": second})[0], 200)
        self.assertEqual([x["id"] for x in self.site.data()["forecasts"]], [fid])

    def test_feedback_on_the_pages_is_kept_within_limits(self):
        note = {"kind": "note", "id": "nabc123", "screen": "#/team", "target": "Stage board", "text": "Make the track taller."}
        self.assertEqual(self.site.call("/api/feedback", note)[0], 200)
        self.site.call("/api/feedback", {"kind": "requirement", "id": "R3", "verdict": "keep"})
        self.site.call("/api/feedback", {"kind": "requirement", "id": "R3", "verdict": "alternative", "comment": "Buyers see their own site."})
        d = self.site.data()
        self.assertEqual([(n["id"], n["target"]) for n in d["feedback"]], [("nabc123", "Stage board")])
        self.assertEqual(d["verdicts"], {"R3": {"verdict": "alternative", "comment": "Buyers see their own site."}})
        self.site.call("/api/feedback", {"kind": "delete", "id": "nabc123"})
        self.assertEqual(self.site.data()["feedback"], [])
        self.site.call("/api/feedback", note)  # Undo in the page sends the same note again
        self.assertEqual(len(self.site.data()["feedback"]), 1)
        for bad in ({"kind": "note", "text": " "}, {"kind": "requirement", "id": "R1", "verdict": "delete everything"}, {"kind": "delete", "id": "../x"}):
            self.assertEqual(self.site.call("/api/feedback", bad)[0], 400, bad)
        self.assertEqual(self.site.call("/api/feedback", {"kind": "note", "text": "a" * (portal.MAX_JSON + 10)})[0], 413)
        real = webdata.MAX_FEEDBACK
        webdata.MAX_FEEDBACK = 100
        try:
            self.assertEqual(self.site.call("/api/feedback", {"kind": "note", "text": "one more"})[0], 507)
        finally:
            webdata.MAX_FEEDBACK = real


class PrivateLinks(EmptyWorkspace):
    private_links = True

    def test_only_the_links_open_anything(self):
        for path in ("/", "/api/data", "/team", "/app.js", "/doc/b1"):
            self.assertEqual(self.site.call(path)[0], 404, path)
        t = self.site.tokens
        code, _, headers = self.site.call(f"/u/{t['b1']}")
        self.assertEqual((code, headers["Location"]), (302, f"/u/{t['b1']}/"))  # the page's own addresses need the slash
        for path in (f"/u/{t['b1']}/", f"/u/{t['b1']}/app.js", f"/u/{t['b1']}/doc/b1", f"/owner/{t['_owner']}/", f"/owner/{t['_owner']}/doc/team"):
            self.assertEqual(self.site.call(path)[0], 200, path)

    def test_a_buyer_link_is_not_an_owner_link(self):
        t = self.site.tokens
        self.assertEqual(self.site.call(f"/owner/{t['b1']}/")[0], 404)
        self.assertEqual(self.site.call(f"/u/{t['_owner']}/")[0], 404)

    def test_a_buyer_link_shows_and_changes_one_site_only(self):
        t = self.site.tokens
        mine, owner = f"/u/{t['b1']}", f"/owner/{t['_owner']}"
        d = self.site.data(mine)
        self.assertEqual((d["role"], [s["buyer"]["id"] for s in d["sites"]], d["choices"], d["tags"]), ("buyer", ["b1"], [], []))
        self.assertEqual([s["buyer"]["id"] for s in self.site.data(owner)["sites"]], ["b1", "b2"])
        self.assertEqual(self.site.call(mine + "/api/note", {"buyer": "b2", "text": "not mine"})[0], 404)
        self.assertEqual(self.site.call(mine + "/upload?buyer=b2&name=export.csv", b"a,b\n")[0], 404)
        self.assertEqual(self.site.call(mine + "/api/feedback", {"kind": "note", "text": "hello"})[0], 403)
        self.assertEqual(self.site.call(mine + "/doc/b2")[0], 404)
        self.assertEqual(self.site.call(mine + "/doc/team")[0], 404)
        self.assertEqual(self.site.call(mine + "/api/note", {"buyer": "b1", "text": "mine"})[0], 200)
        con = self.con()
        cur = con.execute("INSERT INTO recommendations (buyer_id, date, rule_id, level, entity_id, action, title) VALUES ('b2','2026-11-16','B3','adset','1','pause','x')")
        con.execute("INSERT INTO recommendations (buyer_id, date, rule_id, level, entity_id, action, title) VALUES ('b1','2026-11-16','L4','account','b1','owner','cap')")
        con.commit()
        other, owners = cur.lastrowid, cur.lastrowid + 1
        con.close()
        self.assertEqual(self.site.call(mine + "/api/rec", {"id": other, "status": "done"})[0], 404)
        self.assertEqual(self.site.call(mine + "/api/rec", {"id": owners, "status": "accepted", "note": "raise it"})[0], 403)
        self.assertEqual(self.site.call(owner + "/api/rec", {"id": owners, "status": "accepted", "note": "Keep the cap."})[0], 200)


    def test_only_the_owner_adds_a_site_and_the_new_buyer_gets_a_link_of_their_own(self):
        t = self.site.tokens
        mine, owner = f"/u/{t['b1']}", f"/owner/{t['_owner']}"
        self.assertEqual(self.site.call(mine + "/api/site", {"name": "Dana", "site": "store.example"})[0], 403)
        self.assertEqual(self.site.call(owner + "/api/site", {"name": "Dana", "site": "store.example"})[0], 200)
        d = self.site.data(f"/u/{t['b3']}")
        self.assertEqual((d["role"], [s["buyer"]["id"] for s in d["sites"]]), ("buyer", ["b3"]))
        self.assertEqual(self.site.call(f"/u/{t['b3']}/api/site/delete", {"id": "b3"})[0], 403)
        self.assertEqual(self.site.call(owner + "/api/site/delete", {"id": "b3"})[0], 200)
        self.assertEqual(self.site.call(f"/u/{t['b3']}/")[0], 404)  # the link of a site that is gone opens nothing


class LivePages(unittest.TestCase):
    """On a full sandbox: what the pages show, and that a decision made in the page lands where the review reads it."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name) / "demo"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = demo.run(cls.root, "2026-11-16", 24, 7)
        assert code == 0, out.getvalue()
        cls.cfg = config.load(cls.root)
        cls.site = Site(cls.cfg)

    @classmethod
    def tearDownClass(cls):
        cls.site.close()
        cls.tmp.cleanup()

    def rec_row(self, rid):
        con = db.connect(self.cfg.db_path)
        try:
            return dict(con.execute("SELECT status, decided_at, decision_note FROM recommendations WHERE id=?", (rid,)).fetchone())
        finally:
            con.close()

    def test_every_site_arrives_complete(self):
        d = self.site.data()
        self.assertEqual((d["date"], d["synthetic"], len(d["sites"])), ("2026-11-16", True, 5))
        for s in d["sites"]:
            self.assertEqual(s["status"], "ok")
            for key in ("stage", "tracking", "plan", "recs", "funnel", "creative", "scorecard", "windows", "series", "upload", "notes"):
                self.assertIn(key, s, s["buyer"]["id"])
            self.assertTrue(all(r["live"] and r["status"] == "proposed" or r["status"] != "proposed" for r in s["recs"]))
            self.assertNotIn("video_p25", s["windows"]["d7"])
        self.assertTrue(d["tags"])
        self.assertEqual(d["case"]["buyer_id"], "b3")
        self.assertEqual([x["n"] for x in d["stages"]], [0, 1, 2, 3, 4, 5])

    def test_a_decision_in_the_page_is_the_decision_on_record(self):
        s = next(x for x in self.site.data()["sites"] if x["buyer"]["id"] == "b5")
        rec = next(r for r in s["recs"] if r["action"] in ("pause", "fix"))
        self.assertEqual(self.site.call("/api/rec", {"id": rec["id"], "status": "rejected", "note": ""})[0], 400)
        self.assertEqual(self.site.call("/api/rec", {"id": rec["id"], "status": "rejected", "note": "Owner wants it running until Friday."})[0], 200)
        row = self.rec_row(rec["id"])
        self.assertEqual((row["status"], row["decision_note"]), ("rejected", "Owner wants it running until Friday."))
        shown = next(r for x in self.site.data()["sites"] for r in x["recs"] if r["id"] == rec["id"])
        self.assertEqual((shown["status"], shown["decision_note"]), ("rejected", "Owner wants it running until Friday."))
        self.assertEqual(self.site.call("/api/rec", {"id": rec["id"], "status": "done"})[0], 200)
        self.assertEqual(self.rec_row(rec["id"])["status"], "done")
        self.assertEqual(self.site.call("/api/rec", {"id": rec["id"], "status": "proposed"})[0], 200)
        self.assertEqual(self.rec_row(rec["id"]), {"status": "proposed", "decided_at": None, "decision_note": None})
        self.assertEqual(self.site.call("/api/rec", {"id": 10 ** 9, "status": "done"})[0], 404)
        self.assertEqual(self.site.call("/api/rec", {"id": rec["id"], "status": "deleted"})[0], 400)

    def test_the_owner_s_decision_is_stored_with_its_question(self):
        s = next(x for x in self.site.data()["sites"] if x["buyer"]["id"] == "b2")
        q = next(r for r in s["recs"] if r["action"] == "owner")
        self.assertEqual(self.site.call("/api/rec", {"id": q["id"], "status": "accepted", "note": ""})[0], 400)
        self.assertEqual(self.site.call("/api/rec", {"id": q["id"], "status": "accepted", "note": "Keep the cap for two more weeks."})[0], 200)
        self.assertEqual(self.rec_row(q["id"])["decision_note"], "Keep the cap for two more weeks.")
        self.site.call("/api/rec", {"id": q["id"], "status": "proposed"})

    def test_claude_s_own_notes_reach_the_page_and_the_document_stays_available(self):
        folder = webdata.latest_folder(self.cfg)
        brief = folder / "b1.md"
        original = brief.read_text(encoding="utf-8")
        try:
            brief.write_text(original + "\n## Analyst notes (Claude)\n\nI agree with the plan. **One thing today:** refresh the fading ad.\n", encoding="utf-8")
            notes = next(x for x in self.site.data()["sites"] if x["buyer"]["id"] == "b1")["analyst_html"]
            self.assertIn("<strong>One thing today:</strong>", notes)
            self.assertNotIn("Analyst notes (Claude)", notes)
        finally:
            brief.write_text(original, encoding="utf-8")
        code, body, _ = self.site.call("/doc/b1")
        self.assertEqual(code, 200)
        self.assertIn("预算计划", body)
        self.assertIn('href="/#/site/b1/today"', body)
        self.assertIn("老板全局经营决策", self.site.call("/doc/team")[1])


if __name__ == "__main__":
    unittest.main()
