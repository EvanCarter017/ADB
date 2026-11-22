"""End to end: synthetic raw exports for five different situations go through the real pipeline,
and each situation must produce the diagnosis it was built to provoke."""
import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

import helpers  # noqa: F401
from adlab import analyze, cli, config, db, demo, report

END = "2026-11-16"


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name) / "demo"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = demo.run(cls.root, END, 24, 7)
        assert code == 0, out.getvalue()
        cls.cfg = config.load(cls.root)
        cls.con = db.connect(cls.cfg.db_path)
        cls.result = analyze.run_all(cls.cfg, cls.con, END)
        cls.by = {a["buyer"]["id"]: a for a in cls.result["analyses"]}

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        cls.tmp.cleanup()

    def rules(self, buyer):
        return {r["rule"] for r in self.by[buyer]["recs"]}

    def test_every_plan_respects_its_cap(self):
        for bid, a in self.by.items():
            for c in a["plan"]["campaigns"]:
                self.assertIsNotNone(c["cap"], bid)
                self.assertLessEqual(c["proposed_total"], c["cap"] + 1e-6, f"{bid} {c['name']}")

    def test_healthy_site_is_scaled_in_steps(self):
        a = self.by["b1"]
        self.assertGreaterEqual(a["stage"]["stage"], 4)
        self.assertEqual(a["tracking"]["health"], "ok")
        raises = [r for r in a["recs"] if r["rule"] == "B1"]
        self.assertTrue(raises)
        for r in raises:
            self.assertLessEqual(r["proposed_budget"], r["current_budget"] * 1.2 + 1e-6, "never more than one 20% step")
        self.assertIn("C1", self.rules("b1"), "the decaying ad is caught")
        self.assertIn("F4", self.rules("b1"), "the weak landing page is caught")

    def test_fragmented_site_is_told_to_consolidate(self):
        a = self.by["b2"]
        self.assertEqual(a["plan"]["campaigns"][0]["mode"], "consolidate")
        self.assertIn("L1", self.rules("b2"))
        self.assertLessEqual(sum(1 for r in a["plan"]["campaigns"][0]["rows"] if r["action"] == "keep"), 1)

    def test_double_firing_pixel_blocks_scaling(self):
        a = self.by["b3"]
        self.assertEqual(a["tracking"]["health"], "fail")
        self.assertIn("T1", self.rules("b3"))
        self.assertEqual(a["stage"]["stage"], 0, "numbers are not trusted, whatever they say")
        self.assertGreater(a["stage"]["reported_stage"], 0)
        self.assertNotIn("B1", self.rules("b3"))
        self.assertLessEqual(a["plan"]["totals"]["proposed"], a["plan"]["totals"]["current"])

    def test_new_site_with_broken_page_is_not_told_to_swap_ads(self):
        a = self.by["b4"]
        self.assertLessEqual(a["stage"]["stage"], 1)
        self.assertTrue({"B4", "T5", "T6"} <= self.rules("b4"), self.rules("b4"))
        self.assertFalse({"C6", "C9", "B1"} & self.rules("b4"), "no new tests while the cause is upstream")
        live = [r for c in a["plan"]["campaigns"] for r in c["rows"] if (r["proposed"] or 0) > 0]
        self.assertEqual(len(live), 1, "one ad set is kept alive so the pixel keeps collecting data")

    def test_checkout_leak_and_over_cap_and_risky_copy(self):
        a = self.by["b5"]
        self.assertTrue({"B0", "F2", "C7"} <= self.rules("b5"), self.rules("b5"))
        f1 = [r for r in a["recs"] if r["rule"] == "F1"]
        self.assertTrue(f1 and f1[0]["evidence"]["step"] == "pur_rate", "the leak is located at the purchase step")
        self.assertEqual(next(r for r in a["recs"] if r["rule"] == "C7")["priority"], 1)

    def test_rerun_is_idempotent_and_keeps_decisions(self):
        before = {r["id"]: r["status"] for r in self.con.execute("SELECT id, status FROM recommendations")}
        some = next(iter(before))
        self.con.execute("UPDATE recommendations SET status='done' WHERE id=?", (some,))
        self.con.commit()
        analyze.run_all(self.cfg, self.con, END)
        after = {r["id"]: r["status"] for r in self.con.execute("SELECT id, status FROM recommendations")}
        self.assertEqual(set(before), set(after), "same recommendations, same ids")
        self.assertEqual(after[some], "done", "a recorded decision survives a re-run")

    def test_reports_are_written_and_clean(self):
        paths = report.write_all(self.cfg, self.result)
        self.assertEqual(len(paths), 6)
        for p in paths:
            text = p.read_text(encoding="utf-8")
            self.assertGreater(len(text), 500, p.name)
            for junk in (" None", "nan", "{", "Traceback"):
                self.assertNotIn(junk, re.sub(r"\{\{[a-z.]+\}\}", "", text), f"{p.name} contains {junk!r}")
        facts = json.loads((self.cfg.reports / END / "b1.facts.json").read_text())
        self.assertEqual(facts["as_of"], END)

    def test_no_customer_details_in_database_or_archive(self):
        dump = "\n".join(self.con.iterdump())
        self.assertNotIn("@example.com", dump)
        self.assertNotIn("Example Street", dump)
        for p in self.cfg.archive.rglob("*"):
            if p.is_file() and p.suffix == ".csv":
                text = p.read_text(encoding="utf-8")
                self.assertNotIn("@example.com", text, p.name)
                self.assertNotIn("Example Street", text, p.name)
        self.assertFalse(list(self.cfg.inbox.rglob("*orders*")), "raw order files do not linger in the inbox")

    def test_analysis_of_an_earlier_day_and_of_a_day_without_data(self):
        past = analyze.run_buyer(self.cfg, self.con, self.cfg.buyer("b1"), "2026-11-05")
        self.assertEqual((past["status"], past["as_of"]), ("ok", "2026-11-05"))
        ahead = analyze.run_buyer(self.cfg, self.con, self.cfg.buyer("b1"), "2026-11-20")
        self.assertEqual((ahead["as_of"], ahead["stale_days"]), (END, 4))
        d1 = [r for r in ahead["recs"] if r["rule"] == "D1"]
        self.assertTrue(d1 and d1[0]["priority"] == 1, "stale data is the first thing the brief says")

    def test_cli_commands_run(self):
        home = ["--home", str(self.root)]
        for argv in (["status"], ["caps"], ["rec", "list"], ["creative", "list", "b1"], ["rulebook"],
                     ["trainee", "case", "--date", END, "--answer"],
                     ["trainee", "predict", "--who", "t", "--buyer", "b1", "--metric", "cpa", "--below", "30",
                      "--confidence", "70"], ["trainee", "score"], ["note", "b1", "test note"],
                     ["cap", "b1", "*", "320", "--effective", "2026-11-17"], ["daily", "--date", END, "--no-ingest"]):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = cli.main(home + argv)
            self.assertEqual(code, 0, f"{argv}: {out.getvalue()[-400:]}")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(home + ["cap", "nobody", "*", "10"]), 2, "unknown buyer is a clean error")


if __name__ == "__main__":
    unittest.main()
