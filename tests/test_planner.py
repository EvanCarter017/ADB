"""Budget planner: the guarantees the owner relies on, checked on many random accounts."""
import random
import unittest

import helpers
from helpers import workspace
from adlab import planner, util

AS_OF = "2026-11-16"
ECON = {"margin": 0.6, "margin_assumed": False, "aov": 50.0, "aov_source": "test", "be_roas": 1 / 0.6,
        "target_roas": 1.25 / 0.6, "be_cpa": 30.0, "target_cpa": 24.0}
OK = {"health": "ok", "checks": []}
FAIL = {"health": "fail", "checks": []}


def stage(n):
    return {"stage": n, "facts": {}}


def add_adset(con, buyer, camp, adset, budget, spend_per_day, purchases_per_day, days=7, delivery="active",
              budget_type="daily", campaign_budget=None, value_per_purchase=50.0):
    for i in range(days):
        day = util.shift(AS_OF, -i)
        con.execute(
            "INSERT INTO ad_daily (buyer_id, date, ad_id, ad_name, adset_id, adset_name, campaign_id, campaign_name, "
            "spend, impressions, link_clicks, lpv, atc, ic, purchases, purchase_value) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (buyer, day, adset + "-ad", "C001_IMG_x_h1_v1", adset, adset, camp, camp, spend_per_day,
             spend_per_day * 70, spend_per_day * 1.1, spend_per_day, 6, 4, purchases_per_day,
             purchases_per_day * value_per_purchase))
    con.execute("INSERT OR REPLACE INTO entity_attrs (buyer_id, date, level, entity_id, name, delivery, budget, budget_type) "
                "VALUES (?,?,?,?,?,?,?,?)", (buyer, AS_OF, "adset", adset, adset, delivery,
                                            None if campaign_budget else budget, "campaign" if campaign_budget else budget_type))
    if campaign_budget:
        con.execute("INSERT OR REPLACE INTO entity_attrs (buyer_id, date, level, entity_id, name, delivery, budget, budget_type) "
                    "VALUES (?,?,?,?,?,?,?,?)", (buyer, AS_OF, "campaign", camp, camp, "active", campaign_budget, "daily"))
    con.commit()


class Guarantees(unittest.TestCase):
    def test_random_accounts_never_exceed_the_cap(self):
        rng = random.Random(42)
        checked = 0
        for trial in range(150):
            cap = rng.choice([None, 40, 80, 150, 300, 600])
            tmp, cfg, con = workspace(caps={("b1", "*"): cap} if cap is not None else None)
            try:
                for c in range(rng.randint(1, 2)):
                    cbo = rng.random() < 0.25
                    n = rng.randint(1, 6)
                    for s in range(n):
                        budget = rng.choice([10, 20, 40, 80, 150])
                        cpa = rng.choice([8, 15, 22, 30, 45, 90, 400])
                        add_adset(con, "b1", f"camp{c}", f"c{c}s{s}", budget, budget * rng.uniform(0.9, 1.05),
                                  round(budget / cpa * rng.uniform(0.6, 1.4)),
                                  delivery=rng.choice(["active", "learning", "learning_limited"]),
                                  campaign_budget=(n * 40 if cbo else None))
                tracking = rng.choice([OK, OK, FAIL])
                st = stage(rng.randint(0, 5))
                out = planner.plan(cfg, con, cfg.buyer("b1"), AS_OF, ECON, tracking, st)
                for camp in out["campaigns"]:
                    checked += 1
                    cur, prop = camp["current_total"], camp["proposed_total"]
                    msg = f"trial {trial} cap {cap} {camp['mode']} {camp['type']} cur {cur} prop {prop}"
                    self.assertGreaterEqual(prop, 0, msg)
                    if cap is None:
                        self.assertLessEqual(prop, cur + 1e-6, "no cap -> never a higher total: " + msg)
                    else:
                        self.assertLessEqual(prop, cap + 1e-6, "plan above cap: " + msg)
                    if tracking is FAIL:
                        self.assertLessEqual(prop, cur + 1e-6, "tracking failing -> nothing is raised: " + msg)
                        self.assertFalse([r for r in camp["rows"] if r["action"] == "scale"], msg)
                    for r in camp["rows"]:
                        if r["proposed"] is not None:
                            self.assertGreaterEqual(r["proposed"], 0, msg)
                    # every budget recommendation carries the numbers shown in the plan table
                for rec in out["recs"]:
                    if rec["action"] == "scale":
                        self.assertGreater(rec["proposed_budget"], rec["current_budget"])
                    if rec["action"] in ("cut", "pause"):
                        self.assertLess(rec["proposed_budget"], rec["current_budget"] or float("inf"))
            finally:
                con.close()
                tmp.cleanup()
        self.assertGreater(checked, 150)


class Behaviour(unittest.TestCase):
    def plan(self, build, cap=300, tracking=OK, st=4):
        tmp, cfg, con = workspace(caps={("b1", "*"): cap} if cap is not None else None)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(con.close)
        build(con)
        return planner.plan(cfg, con, cfg.buyer("b1"), AS_OF, ECON, tracking, stage(st))

    def test_winner_is_raised_one_step_and_loser_is_stopped(self):
        def build(con):
            add_adset(con, "b1", "camp", "winner", 100, 100, 6)     # CPA ~17 vs target 24
            add_adset(con, "b1", "camp", "burner", 60, 60, 0)        # 420 spent, nothing sold
        out = self.plan(build)
        rows = {r["id"]: r for r in out["campaigns"][0]["rows"]}
        self.assertEqual((rows["winner"]["action"], rows["winner"]["proposed"]), ("scale", 120.0))
        self.assertEqual((rows["burner"]["action"], rows["burner"]["proposed"]), ("pause", 0.0))
        self.assertEqual({r["rule"] for r in out["recs"]} >= {"B1", "B3"}, True)

    def test_raise_is_limited_by_the_cap(self):
        out = self.plan(lambda con: add_adset(con, "b1", "camp", "winner", 100, 100, 6), cap=110)
        row = out["campaigns"][0]["rows"][0]
        self.assertEqual((row["action"], row["proposed"]), ("scale", 110.0))
        self.assertIn("B5", {r["rule"] for r in out["recs"]}, "owner is told the cap is the limit")

    def test_without_a_cap_nothing_is_raised_and_the_owner_is_asked(self):
        out = self.plan(lambda con: add_adset(con, "b1", "camp", "winner", 100, 100, 6), cap=None)
        row = out["campaigns"][0]["rows"][0]
        self.assertEqual((row["action"], row["proposed"]), ("hold", 100.0))
        self.assertIn("B7", {r["rule"] for r in out["recs"]})

    def test_broken_tracking_blocks_scaling(self):
        out = self.plan(lambda con: add_adset(con, "b1", "camp", "winner", 100, 100, 6), tracking=FAIL)
        row = out["campaigns"][0]["rows"][0]
        self.assertEqual(row["action"], "hold")
        self.assertIn("tracking", row["reason"])

    def test_over_cap_configuration_is_trimmed_to_the_cap(self):
        def build(con):
            add_adset(con, "b1", "camp", "a", 150, 150, 5)   # CPA 30: between breakeven and target -> hold
            add_adset(con, "b1", "camp", "b", 150, 150, 5)
        out = self.plan(build, cap=200)
        camp = out["campaigns"][0]
        self.assertEqual(camp["current_total"], 300.0)
        self.assertLessEqual(camp["proposed_total"], 200.0)
        self.assertGreaterEqual(camp["proposed_total"], 198.0, "trimmed to the cap, not far below it")
        self.assertIn("B0", {r["rule"] for r in out["recs"]})

    def test_two_days_of_bad_luck_do_not_trigger_anything(self):
        # one purchase from 60 of spend: looks bad, proves nothing
        out = self.plan(lambda con: add_adset(con, "b1", "camp", "new", 30, 30, 0.5, days=2))
        row = out["campaigns"][0]["rows"][0]
        self.assertEqual(row["action"], "hold")
        self.assertEqual([r for r in out["recs"] if r["action"] in ("pause", "cut", "scale")], [])

    def test_recently_edited_ad_set_is_left_alone(self):
        def build(con):
            add_adset(con, "b1", "camp", "winner", 100, 100, 6)
            con.execute("UPDATE entity_attrs SET last_edit=? WHERE entity_id='winner'", (util.shift(AS_OF, -1),))
            con.commit()
        out = self.plan(build)
        row = out["campaigns"][0]["rows"][0]
        self.assertEqual((row["action"], row["would"]), ("hold", "scale"))
        self.assertIn("L2", {r["rule"] for r in out["recs"]})

    def test_fragmented_budget_is_consolidated_not_paused_piece_by_piece(self):
        def build(con):
            for i in range(5):
                add_adset(con, "b1", "camp", f"s{i}", 20, 20, 1 if i == 0 else 0.6, delivery="learning_limited")
        out = self.plan(build, cap=100, st=2)
        camp = out["campaigns"][0]
        self.assertEqual(camp["mode"], "consolidate")
        actions = sorted(r["action"] for r in camp["rows"])
        self.assertEqual(actions, ["keep", "merge", "merge", "merge", "merge"])
        keeper = next(r for r in camp["rows"] if r["action"] == "keep")
        self.assertEqual(keeper["id"], "s0", "the strongest ad set keeps the budget")
        self.assertLessEqual(camp["proposed_total"], 100)
        self.assertIn("L1", {r["rule"] for r in out["recs"]})
        self.assertNotIn("B3", {r["rule"] for r in out["recs"]})

    def test_when_everything_loses_one_ad_set_is_kept_alive(self):
        def build(con):
            add_adset(con, "b1", "camp", "bad1", 40, 40, 0.15)
            add_adset(con, "b1", "camp", "bad2", 40, 40, 0)
        out = self.plan(build, cap=80, st=1)
        camp = out["campaigns"][0]
        self.assertEqual(camp["mode"], "upstream")
        rows = {r["id"]: r for r in camp["rows"]}
        self.assertEqual((rows["bad1"]["action"], rows["bad1"]["proposed"]), ("keep", 40.0))
        self.assertEqual((rows["bad2"]["action"], rows["bad2"]["proposed"]), ("pause", 0.0))
        self.assertIn("B4", {r["rule"] for r in out["recs"]})

    def test_campaign_budget_is_planned_at_campaign_level(self):
        def build(con):
            add_adset(con, "b1", "camp", "a", None, 90, 5, campaign_budget=150)
            add_adset(con, "b1", "camp", "b", None, 60, 4, campaign_budget=150)
        out = self.plan(build, cap=170)
        camp = out["campaigns"][0]
        self.assertEqual(camp["type"], "cbo")
        self.assertEqual((camp["campaign_row"]["action"], camp["proposed_total"]), ("scale", 170.0))


if __name__ == "__main__":
    unittest.main()
