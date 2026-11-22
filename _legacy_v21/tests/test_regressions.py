"""Regression tests for defects found by an independent review (November 2026).

Each test reproduces one way the system could have given a wrong budget instruction, lost data,
or kept personal data, and pins the corrected behaviour.
"""
import contextlib
import io
import unittest
import zipfile
from datetime import date

import helpers
from helpers import META_COLS, meta_row, workspace, write_csv
from test_planner import AS_OF, ECON, OK, add_adset, stage
from adlab import analyze, cli, config, ingest, mdhtml, metrics, planner, review, tracking, util

ORDER_COLS = ["Order ID", "Order Date", "Order Status", "Order Total", "_wc_order_attribution_utm_source",
              "_wc_order_attribution_utm_medium", "_wc_order_attribution_utm_content"]


def week(budget="100", purchases=6, spend=100.0, last=16, days=7, **kw):
    return [meta_row(f"2026-11-{d:02d}", spend=spend, purchases=purchases, value=purchases * 50.0, budget=budget, **kw)
            for d in range(last - days + 1, last + 1)]


class Base(unittest.TestCase):
    caps = {("b1", "*"): 300}

    def setUp(self):
        self.tmp, self.cfg, self.con = workspace(caps=self.caps)
        self.inbox = self.cfg.inbox / "b1"
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.con.close)

    def load(self):
        return ingest.ingest_inbox(self.cfg, self.con)

    def plan(self, trk=OK, st=4):
        return planner.plan(self.cfg, self.con, self.cfg.buyer("b1"), AS_OF, ECON, trk, stage(st))


class CapsAndBudgets(Base):
    def test_a_cap_set_today_governs_todays_plan(self):
        add_adset(self.con, "b1", "camp", "winner", 100, 100, 6)
        config.append_cap(self.cfg, "b1", "*", 100, date.today().isoformat(), "lowered this morning")
        row = self.plan()["campaigns"][0]["rows"][0]
        self.assertEqual(self.plan()["campaigns"][0]["cap"], 100)
        self.assertLessEqual(row["proposed"], 100, "the plan must not exceed a cap set today")

    def test_appending_a_cap_to_a_file_without_final_newline(self):
        path = self.cfg.root / "config" / "budgets.csv"
        path.write_text("buyer_id,campaign,daily_cap,effective_from,note\nb1,*,300,2026-01-01,owner", encoding="utf-8")
        config.append_cap(self.cfg, "b1", "*", 100, "2026-11-01", "lowered")
        self.assertEqual(config.load(self.cfg.root).cap_for("b1", "x", "x", "2026-11-16")[0], 100)

    def test_margin_written_as_a_percentage_is_refused(self):
        p = self.cfg.root / "config" / "buyers.toml"
        p.write_text(p.read_text().replace("gross_margin_pct = 0.6", "gross_margin_pct = 60"), encoding="utf-8")
        with self.assertRaises(ValueError):
            config.load(self.cfg.root)

    def test_following_a_raise_starts_the_waiting_period(self):
        write_csv(self.inbox / "1.csv", META_COLS, week(budget="100", last=15))
        self.load()
        write_csv(self.inbox / "2.csv", META_COLS, week(budget="120", last=16))   # the buyer applied +20%
        self.load()
        row = self.plan()["campaigns"][0]["rows"][0]
        self.assertEqual(row["current"], 120.0)
        self.assertEqual((row["action"], row["would"]), ("hold", "scale"), "no second raise the next day")
        self.assertEqual(row["days_since_edit"], 0)

    def test_export_with_todays_partial_day_shows_the_current_budget(self):
        write_csv(self.inbox / "a.csv", META_COLS, week(budget="100", last=16))
        self.load()
        write_csv(self.inbox / "b.csv", META_COLS, week(budget="125", last=17))   # exported during the 17th
        self.load()
        row = self.plan()["campaigns"][0]["rows"][0]
        self.assertEqual(row["current"], 125.0, "the plan starts from what is configured now")
        self.assertNotEqual(row["action"], "scale", "a budget changed yesterday is left alone")

    def test_first_upload_with_a_partial_day_still_knows_the_budget(self):
        write_csv(self.inbox / "a.csv", META_COLS, week(budget="125", last=17))
        self.load()
        camp = self.plan()["campaigns"][0]
        self.assertEqual((camp["type"], camp["estimated"], camp["rows"][0]["current"]), ("abo", False, 125.0))

    def test_switched_on_ad_set_that_did_not_spend_still_counts_toward_the_cap(self):
        self.cfg.caps[0].daily_cap = 100
        rows = week(budget="80", adset="A", adset_name="A", ad="A1")
        rows += [meta_row(f"2026-11-{d}", spend=60, purchases=1, value=50, budget="60", adset="B", adset_name="B", ad="B1")
                 for d in (10, 11, 12, 13, 14)]          # B is on, with a budget, and idle on the 15th and 16th
        write_csv(self.inbox / "a.csv", META_COLS, rows)
        self.load()
        out = self.plan()
        camp = out["campaigns"][0]
        self.assertEqual(camp["current_total"], 140.0)
        self.assertLessEqual(camp["proposed_total"], 100.0)
        self.assertIn("B0", {r["rule"] for r in out["recs"]})

    def test_lifetime_budget_is_never_raised(self):
        add_adset(self.con, "b1", "camp", "life", 3000, 100, 6, budget_type="lifetime")
        out = self.plan()
        row = out["campaigns"][0]["rows"][0]
        self.assertEqual(row["action"], "hold")
        self.assertNotIn("B1", {r["rule"] for r in out["recs"]})
        self.assertIn("B8", {r["rule"] for r in out["recs"]})

    def test_nothing_is_raised_before_store_orders_exist(self):
        add_adset(self.con, "b1", "camp", "winner", 100, 100, 6)
        trk = tracking.check(self.cfg, self.con, self.cfg.buyer("b1"), AS_OF)
        self.assertTrue(any(c["rule"] == "T0" and c["level"] == "warn" for c in trk["checks"]))
        row = self.plan(trk)["campaigns"][0]["rows"][0]
        self.assertEqual(row["action"], "hold")
        self.assertIn("orders", row["reason"])

    def test_small_budget_raise_is_not_rounded_away(self):
        add_adset(self.con, "b1", "camp", "tiny", 4, 4, 1)   # CPA 4
        row = self.plan()["campaigns"][0]["rows"][0]
        self.assertEqual((row["action"], row["proposed"]), ("scale", 4.5))

    def test_a_good_ad_set_with_one_bad_week_is_lowered_not_stopped(self):
        add_adset(self.con, "b1", "camp", "faded", 100, 100, 0.3)                    # this week: 2 purchases for 700
        for i in range(7, 14):                                                       # the week before: 5 a day
            self.con.execute(
                "INSERT INTO ad_daily (buyer_id, date, ad_id, adset_id, adset_name, campaign_id, campaign_name, spend, "
                "impressions, link_clicks, purchases, purchase_value) VALUES ('b1',?,?,?,?,?,?,?,?,?,?,?)",
                (util.shift(AS_OF, -i), "faded-ad", "faded", "faded", "camp", "camp", 100, 7000, 110, 5, 250))
        self.con.commit()
        row = self.plan()["campaigns"][0]["rows"][0]
        self.assertEqual(row["action"], "cut")
        self.assertIn("week before", row["reason"])


class MissingColumns(Base):
    def test_no_purchases_column_means_no_verdict(self):
        cols = [c for c in META_COLS if c not in ("Purchases", "Purchases conversion value")]
        drop = [META_COLS.index("Purchases"), META_COLS.index("Purchases conversion value")]
        rows = [[v for i, v in enumerate(r) if i not in drop] for r in week(spend=200)]
        write_csv(self.inbox / "thin.csv", cols, rows)
        self.load()
        a = analyze.run_buyer(self.cfg, self.con, self.cfg.buyer("b1"), AS_OF)
        rules = {r["rule"] for r in a["recs"]}
        self.assertFalse({"B3", "B4", "B2", "B1"} & rules, f"no budget verdict without purchases: {rules}")
        self.assertIn("T0", rules)
        self.assertEqual(a["stage"]["stage"], 0)
        self.assertIsNone(a["windows"]["d7"]["purchases"], "shown as unknown, not as zero")
        self.assertIsNone(a["windows"]["d7"]["roas"])

    def test_missing_checkout_column_is_not_reported_as_a_zero_rate(self):
        cols = [c for c in META_COLS if c != "Checkouts initiated"]
        i = META_COLS.index("Checkouts initiated")
        write_csv(self.inbox / "thin.csv", cols, [r[:i] + r[i + 1:] for r in week()])
        self.load()
        acc = metrics.account(self.con, "b1", "2026-11-10", AS_OF)
        self.assertIsNone(acc.ic_rate)
        self.assertIsNone(acc.pur_rate)
        self.assertIsNotNone(acc.cpa)


class IngestOrderAndHistory(Base):
    def test_older_export_cannot_overwrite_a_restated_day(self):
        newer = week(last=16)
        newer[5][META_COLS.index("Purchases")] = 4             # 11-15 restated upward
        older = week(last=15)
        older[6][META_COLS.index("Purchases")] = 1             # what Meta said about 11-15 a day earlier
        for first, second in (("a_newer.csv", "b_older.csv"), ("b_newer.csv", "a_older.csv")):
            self.con.execute("DELETE FROM ad_daily")
            self.con.execute("DELETE FROM files")
            self.con.commit()
            write_csv(self.inbox / first, META_COLS, newer if "newer" in first else older)
            write_csv(self.inbox / second, META_COLS, newer if "newer" in second else older)
            self.load()
            got = self.con.execute("SELECT purchases FROM ad_daily WHERE date='2026-11-15'").fetchone()["purchases"]
            self.assertEqual(got, 4.0, f"order {first} then {second}")

    def test_second_upload_on_the_same_day_keeps_the_budget_change(self):
        write_csv(self.inbox / "morning.csv", META_COLS, week(budget="50"))
        self.load()
        write_csv(self.inbox / "evening.csv", META_COLS, week(budget="100", purchases=7))
        self.load()
        ch = [(c["change_type"], c["old_value"], c["new_value"]) for c in self.con.execute("SELECT * FROM changes")]
        self.assertEqual(ch, [("budget_big", "50", "100")])

    def test_late_backfill_does_not_rewrite_old_settings(self):
        write_csv(self.inbox / "1.csv", META_COLS, week(budget="50", last=9))
        self.load()
        write_csv(self.inbox / "2.csv", META_COLS, week(budget="80", last=16))
        self.load()
        write_csv(self.inbox / "3.csv", META_COLS, week(budget="80", last=9, purchases=5))   # old days, today's settings
        (r,) = self.load()
        self.assertTrue(any("settings from a later upload" in w for w in r.warnings))
        snaps = [(s["date"], s["budget"]) for s in self.con.execute(
            "SELECT date, budget FROM entity_attrs WHERE level='adset' ORDER BY date")]
        self.assertEqual(snaps, [("2026-11-09", 50.0), ("2026-11-16", 80.0)])

    def test_damaged_file_costs_one_file_not_the_run(self):
        with zipfile.ZipFile(self.inbox / "broken.xlsx", "w") as z:
            z.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData><row><c t='inlineStr'><is><t>Day")
        write_csv(self.inbox / "good.csv", META_COLS, week())
        res = {r.name: r for r in self.load()}
        self.assertEqual((res["broken.xlsx"].status, res["good.csv"].status), ("error", "ok"))
        self.assertTrue((self.inbox / "_rejected" / "broken.xlsx").exists())
        self.assertEqual(self.load(), [], "it is not retried forever")

    def test_behaviour_reupload_with_other_dimensions_replaces(self):
        (self.inbox / "a.csv").write_text(
            "Date,Landing page,Device category,Sessions,Ecommerce purchases\n"
            "20261116,/p/,mobile,500,15\n20261116,/p/,desktop,200,6\n", encoding="utf-8")
        self.load()
        (self.inbox / "b.csv").write_text(
            "Date,Landing page,Sessions,Ecommerce purchases\n20261116,/p/,700,21\n", encoding="utf-8")
        self.load()
        got = self.con.execute("SELECT SUM(sessions) s, SUM(purchases) p FROM behavior").fetchone()
        self.assertEqual((got["s"], got["p"]), (700.0, 21.0))


class OrdersAndPrivacy(Base):
    def test_day_first_dates_are_read_consistently_across_the_file(self):
        rows = [[str(500 + d), f"{d:02d}/11/2026 10:00", "wc-completed", "50", "", "", ""] for d in range(5, 17)]
        write_csv(self.inbox / "orders.csv", ORDER_COLS, rows)
        self.load()
        months = {r["date"][5:7] for r in self.con.execute("SELECT date FROM orders")}
        self.assertEqual(months, {"11"}, "05/11 is 5 November because 16/11 is in the same file")
        self.assertEqual(util.parse_date("16-11-2026"), "2026-11-16")

    def test_status_labels_are_understood(self):
        rows = [["1", "2026-11-16 10:00", "Pending payment", "50", "", "", ""],
                ["2", "2026-11-16 10:00", "Canceled", "50", "", "", ""],
                ["3", "2026-11-16 10:00", "Failed", "50", "", "", ""],
                ["4", "2026-11-16 10:00", "Completed", "50", "", "", ""]]
        write_csv(self.inbox / "orders.csv", ORDER_COLS, rows)
        self.load()
        o = metrics.orders(self.con, "b1", AS_OF, AS_OF, self.cfg.s("orders", "failed_statuses"))
        self.assertEqual((o["failed"], o["paid"]), (3, 1))

    def test_unusual_personal_columns_and_urls_do_not_leak(self):
        cols = ORDER_COLS + ["Billing Name", "Ship To Name", "Billing Street", "Billing Town", "Mobile", "Tel",
                             "Order Notes", "_wc_order_attribution_session_entry"]
        write_csv(self.inbox / "orders.csv", cols, [[
            "1", "2026-11-16 10:00", "wc-completed", "50", "facebook", "paid", "",
            "Zelda Quartz", "Zelda Q.", "9 Secret Lane", "Hiddenville", "+44 7700 900123", "020 7946 0000",
            "leave with neighbour Quentin", "https://shop.example/p/oil/?billing_email=zelda@example.org&x=1"]])
        self.load()
        dump = "\n".join(self.con.iterdump())
        archived = "".join(p.read_text() for p in self.cfg.archive.rglob("*") if p.is_file())
        for secret in ("Zelda", "Secret Lane", "Hiddenville", "7700", "7946", "Quentin", "zelda@example.org"):
            self.assertNotIn(secret, dump, secret)
            self.assertNotIn(secret, archived, secret)
        self.assertEqual(self.con.execute("SELECT landing_page FROM orders").fetchone()[0], "https://shop.example/p/oil/")

    def test_blank_campaign_name_does_not_claim_untagged_orders(self):
        cols = [c for c in META_COLS if c != "Campaign name"]
        write_csv(self.inbox / "meta.csv", cols, [r[:1] + r[2:] for r in week()])
        write_csv(self.inbox / "orders.csv", ORDER_COLS, [
            ["1", "2026-11-16 10:00", "wc-completed", "50", "", "", ""],
            ["2", "2026-11-16 11:00", "wc-completed", "50", "google", "organic", ""]])
        self.load()
        got = {r["order_id"]: (r["channel"], r["campaign_id"]) for r in self.con.execute("SELECT * FROM orders")}
        self.assertEqual(got, {"1": ("unknown", None), "2": ("other", None)})


class TrackingCoverage(Base):
    def test_overcounting_pixel_is_caught_when_the_store_had_no_recent_orders(self):
        rows = [meta_row(f"2026-11-{d}", spend=100, purchases=(3 if d <= 13 else 8), value=150) for d in range(10, 17)]
        write_csv(self.inbox / "meta.csv", META_COLS, rows)
        orders = [[f"{d}{i}", f"2026-11-{d} 10:00", "wc-completed", "50", "", "", ""] for d in range(10, 14) for i in range(3)]
        write_csv(self.inbox / "orders.csv", ORDER_COLS, orders)
        self.load()
        # the orders export was loaded on the morning of the 17th: the 14th-16th are covered, with zero orders
        self.con.execute("UPDATE files SET ingested_at='2026-11-17T08:00:00' WHERE kind='woo'")
        self.con.commit()
        trk = tracking.check(self.cfg, self.con, self.cfg.buyer("b1"), AS_OF)
        t1 = next(c for c in trk["checks"] if c["rule"] == "T1")
        self.assertEqual((trk["health"], t1["level"]), ("fail", "fail"))
        self.assertIn("36", t1["detail"])
        self.assertFalse([r for r in self.plan(trk)["recs"] if r["action"] == "scale"])


class ReviewAndRendering(Base):
    def test_a_recommendation_is_not_judged_before_its_follow_up_week_exists(self):
        write_csv(self.inbox / "meta.csv", META_COLS, week(last=12))
        self.load()
        self.con.execute(
            "INSERT INTO recommendations (buyer_id, date, rule_id, priority, level, entity_id, entity_name, action, title) "
            "VALUES ('b1','2026-11-09','B3',1,'adset','222000000000000001','Ad set A','pause','Pause it')")
        self.con.commit()
        self.assertEqual(review.run(self.cfg, self.con, "2026-11-16"), [])
        self.assertIsNone(self.con.execute("SELECT reviewed_at FROM recommendations").fetchone()[0])
        write_csv(self.inbox / "meta2.csv", META_COLS, week(last=16))
        self.load()
        done = review.run(self.cfg, self.con, "2026-11-16")
        self.assertEqual([d["outcome"] for d in done], ["recovered"], "it kept running and was profitable")

    def test_names_from_uploads_cannot_inject_html_into_reports(self):
        evil = "Camp\n<details open ontoggle=alert(1)>"
        write_csv(self.inbox / "meta.csv", META_COLS, week(camp_name=evil))
        self.load()
        name = self.con.execute("SELECT DISTINCT campaign_name FROM ad_daily").fetchone()[0]
        self.assertNotIn("\n", name)
        html = mdhtml.render(f"## Budget\n\n{evil}\n\n<script>x</script>\n\n<details><summary>ok</summary>\n\nbody\n\n</details>\n")
        self.assertNotIn("<details open", html)
        self.assertNotIn("<script>", html)
        self.assertIn("<details><summary>ok</summary>", html)

    def test_suggested_cap_command_uses_the_campaign_id(self):
        self.cfg.caps.clear()
        write_csv(self.inbox / "meta.csv", META_COLS, week(camp_name='x"; rm -rf ~; "'))
        self.load()
        rec = next(r for r in self.plan()["recs"] if r["rule"] == "B7")
        self.assertIn("cap b1 333000000000000001 <amount>", rec["how"])
        self.assertNotIn("rm -rf", rec["how"])


if __name__ == "__main__":
    unittest.main()
