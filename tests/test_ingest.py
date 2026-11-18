"""Ingest: raw exports in, clean rows out, and a clear explanation whenever a file cannot be used."""
import csv
import unittest
import zipfile

import helpers
from helpers import META_COLS, meta_row, workspace, write_csv
from adlab import ingest


def run(cfg, con):
    return ingest.ingest_inbox(cfg, con)


class MetaExport(unittest.TestCase):
    def setUp(self):
        self.tmp, self.cfg, self.con = workspace()
        self.inbox = self.cfg.inbox / "b1"

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_loads_and_ignores_totals_row(self):
        rows = [[""] * len(META_COLS)]  # the summary row Ads Manager puts on top
        rows[0][10] = "100.00"
        rows += [meta_row("2026-11-15"), meta_row("2026-11-16", spend=60, purchases=3, value=150)]
        write_csv(self.inbox / "export.csv", META_COLS, rows)
        (r,) = run(self.cfg, self.con)
        self.assertEqual((r.kind, r.status, r.rows), ("meta", "ok", 2))
        got = self.con.execute("SELECT SUM(spend) s, SUM(purchases) p FROM ad_daily").fetchone()
        self.assertEqual((got["s"], got["p"]), (110.0, 5.0))
        self.assertFalse((self.inbox / "export.csv").exists(), "processed files leave the inbox")
        self.assertTrue(list((self.cfg.archive / "b1").rglob("*export.csv")), "…and are archived")

    def test_reupload_replaces_instead_of_adding(self):
        write_csv(self.inbox / "a.csv", META_COLS, [meta_row("2026-11-16", spend=50, purchases=2)])
        run(self.cfg, self.con)
        # next morning Meta has restated the day: one more purchase was attributed
        write_csv(self.inbox / "b.csv", META_COLS, [meta_row("2026-11-16", spend=50, purchases=3, value=150)])
        run(self.cfg, self.con)
        got = self.con.execute("SELECT COUNT(*) n, SUM(spend) s, SUM(purchases) p FROM ad_daily").fetchone()
        self.assertEqual((got["n"], got["s"], got["p"]), (1, 50.0, 3.0))

    def test_identical_file_is_recognised(self):
        for name in ("a.csv", "copy_of_a.csv"):
            write_csv(self.inbox / name, META_COLS, [meta_row("2026-11-16")])
        results = run(self.cfg, self.con)
        self.assertEqual(sorted(r.status for r in results), ["duplicate", "ok"])

    def test_extra_breakdown_rows_are_summed_with_a_warning(self):
        rows = [meta_row("2026-11-16", spend=30, purchases=1, value=50), meta_row("2026-11-16", spend=20, purchases=1, value=50)]
        write_csv(self.inbox / "by_placement.csv", META_COLS, rows)
        (r,) = run(self.cfg, self.con)
        self.assertEqual(r.status, "warn")
        got = self.con.execute("SELECT spend, purchases FROM ad_daily").fetchone()
        self.assertEqual((got["spend"], got["purchases"]), (50.0, 2.0))

    def test_ids_mangled_by_excel_are_rejected_with_the_reason(self):
        write_csv(self.inbox / "resaved.csv", META_COLS, [meta_row("2026-11-16", ad="1.20212E+17")])
        (r,) = run(self.cfg, self.con)
        self.assertEqual(r.status, "error")
        self.assertIn("Excel", r.message)
        self.assertEqual(self.con.execute("SELECT COUNT(*) n FROM ad_daily").fetchone()["n"], 0)
        reason = self.inbox / "_rejected" / "resaved.csv.reason.txt"
        self.assertTrue(reason.exists())
        self.assertIn("Excel", reason.read_text())

    def test_missing_ids_and_missing_day_get_specific_instructions(self):
        write_csv(self.inbox / "no_ids.csv", ["Day", "Campaign name", "Amount spent (USD)", "Impressions"],
                  [["2026-11-16", "X", "10", "1000"]])
        write_csv(self.inbox / "no_day.csv", [c for c in META_COLS if c != "Day"], [meta_row("2026-11-16")[1:]])
        by_name = {r.name: r for r in run(self.cfg, self.con)}
        self.assertIn("Ad ID", by_name["no_ids.csv"].message)
        self.assertIn("Breakdown", by_name["no_day.csv"].message)

    def test_a_column_that_was_not_exported_is_stored_as_unknown_not_zero(self):
        cols = [c for c in META_COLS if c != "Adds to cart"]
        row = meta_row("2026-11-16")
        del row[META_COLS.index("Adds to cart")]
        write_csv(self.inbox / "thin.csv", cols, [row])
        (r,) = run(self.cfg, self.con)
        self.assertEqual(r.status, "warn")
        self.assertIsNone(self.con.execute("SELECT atc FROM ad_daily").fetchone()["atc"])

    def test_settings_are_a_snapshot_and_budget_changes_are_detected(self):
        # a 3-day export taken on the 14th: budget 50 on every row
        write_csv(self.inbox / "1.csv", META_COLS, [meta_row(f"2026-11-{d}", budget="50") for d in (12, 13, 14)])
        run(self.cfg, self.con)
        # the export taken on the 16th shows TODAY's budget (80) on every row, including old days
        write_csv(self.inbox / "2.csv", META_COLS, [meta_row(f"2026-11-{d}", budget="80") for d in (14, 15, 16)])
        run(self.cfg, self.con)
        snaps = [(r["date"], r["budget"]) for r in self.con.execute(
            "SELECT date, budget FROM entity_attrs WHERE level='adset' ORDER BY date")]
        self.assertEqual(snaps, [("2026-11-14", 50.0), ("2026-11-16", 80.0)], "history is kept, not overwritten")
        ch = self.con.execute("SELECT change_type, old_value, new_value, date FROM changes").fetchall()
        self.assertEqual([(c["change_type"], c["old_value"], c["new_value"], c["date"]) for c in ch],
                         [("budget_big", "50", "80", "2026-11-16")])

    def test_xlsx_export_is_read(self):
        path = self.inbox / "export.xlsx"
        row = meta_row("2026-11-16")
        cells = lambda vals, r: "".join(  # noqa: E731
            f'<c r="{chr(65 + i) if i < 26 else "A" + chr(65 + i - 26)}{r}" t="inlineStr"><is><t>{v}</t></is></c>'
            for i, v in enumerate(vals))
        sheet = ('<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                 f'<sheetData><row r="1">{cells(META_COLS, 1)}</row><row r="2">{cells(row, 2)}</row></sheetData></worksheet>')
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("xl/worksheets/sheet1.xml", sheet)
        (r,) = run(self.cfg, self.con)
        self.assertEqual((r.kind, r.rows), ("meta", 1))
        self.assertEqual(self.con.execute("SELECT ad_id FROM ad_daily").fetchone()["ad_id"], "111000000000000001")


class Orders(unittest.TestCase):
    COLS = ["Order ID", "Order Date", "Order Status", "Order Total", "Order Refund Amount", "Customer Email",
            "Billing First Name", "Billing Phone", "Billing Address 1", "Billing Country", "SKU", "Item Name", "Quantity",
            "_wc_order_attribution_utm_source", "_wc_order_attribution_utm_medium", "_wc_order_attribution_utm_content"]

    def setUp(self):
        self.tmp, self.cfg, self.con = workspace()
        self.inbox = self.cfg.inbox / "b1"

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_orders_statuses_refunds_items_and_ad_link(self):
        write_csv(self.inbox / "meta.csv", META_COLS, [meta_row("2026-11-16")])
        rows = [
            ["#501", "2026-11-16 09:00:00", "wc-completed", "60.00", "0", "ann@example.com", "Ann", "+1 555", "1 Street", "US",
             "BAK-30", "Bakuchiol", "1", "facebook", "paid", "111000000000000001"],
            ["#501", "2026-11-16 09:00:00", "wc-completed", "60.00", "0", "ann@example.com", "Ann", "+1 555", "1 Street", "US",
             "SQU-50", "Squalane", "2", "facebook", "paid", "111000000000000001"],   # second line item, same order
            ["502", "2026-11-16 10:00:00", "wc-refunded", "40.00", "", "bob@example.com", "Bob", "", "", "DE", "", "", "", "google", "organic", ""],
            ["503", "2026-11-16 11:00:00", "wc-failed", "55.00", "0", "cy@example.com", "Cy", "", "", "US", "", "", "", "facebook", "paid", ""],
            ["504", "2026-11-16 12:00:00", "wc-processing", "30.00", "-10.00", "ann@example.com", "Ann", "", "", "US", "", "", "", "", "", ""],
        ]
        write_csv(self.inbox / "orders.csv", self.COLS, rows)
        res = {r.kind: r for r in run(self.cfg, self.con)}
        self.assertEqual(res["woo"].rows, 4)
        o = {r["order_id"]: dict(r) for r in self.con.execute("SELECT * FROM orders")}
        self.assertEqual((o["501"]["paid"], o["501"]["net"], o["501"]["items"]), (1, 60.0, 3.0))
        self.assertEqual((o["501"]["channel"], o["501"]["ad_id"], o["501"]["adset_id"]),
                         ("meta_paid", "111000000000000001", "222000000000000001"))
        self.assertEqual((o["502"]["paid"], o["502"]["refund"], o["502"]["net"], o["502"]["channel"]), (1, 40.0, 0.0, "other"))
        self.assertEqual((o["503"]["paid"], o["503"]["net"]), (0, 0.0))
        self.assertEqual((o["504"]["refund"], o["504"]["net"], o["504"]["channel"]), (10.0, 20.0, "unknown"))
        self.assertEqual(o["501"]["customer_key"], o["504"]["customer_key"], "same shopper, same key")
        self.assertEqual(self.con.execute("SELECT COUNT(*) n FROM order_items WHERE order_id='501'").fetchone()["n"], 2)

    def test_no_personal_data_survives(self):
        write_csv(self.inbox / "orders.csv", self.COLS, [
            ["501", "2026-11-16 09:00:00", "wc-completed", "60.00", "0", "ann.secret@example.com", "Annabel", "+1 555 0199",
             "1 Hidden Street", "US", "", "", "", "", "", ""]])
        run(self.cfg, self.con)
        self.assertFalse((self.inbox / "orders.csv").exists(), "the raw file is not kept")
        dump = "\n".join(self.con.iterdump())
        archived = "".join(p.read_text() for p in self.cfg.archive.rglob("*") if p.is_file())
        for secret in ("ann.secret", "Annabel", "555 0199", "Hidden Street"):
            self.assertNotIn(secret, dump)
            self.assertNotIn(secret, archived)
        with next(self.cfg.archive.rglob("*.scrubbed.csv")).open() as fh:
            header = next(csv.reader(fh))
        self.assertIn("customer_key", header)
        self.assertIn("Billing Country", header)

    def test_order_status_update_replaces_the_order(self):
        base = ["501", "2026-11-16 09:00:00", "wc-processing", "60.00", "0", "", "", "", "", "US", "", "", "", "", "", ""]
        write_csv(self.inbox / "a.csv", self.COLS, [base])
        run(self.cfg, self.con)
        later = list(base)
        later[2], later[4] = "wc-refunded", "60.00"
        write_csv(self.inbox / "b.csv", self.COLS, [later])
        run(self.cfg, self.con)
        got = self.con.execute("SELECT COUNT(*) n, MAX(status) s, SUM(net) net FROM orders").fetchone()
        self.assertEqual((got["n"], got["s"], got["net"]), (1, "refunded", 0.0))


class BehaviourCreativesAndUnknown(unittest.TestCase):
    def setUp(self):
        self.tmp, self.cfg, self.con = workspace()
        self.inbox = self.cfg.inbox / "b1"

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_ga4_export_with_comment_header(self):
        (self.inbox / "ga4.csv").write_text(
            "# ----\n# Landing page\n# Start date: 20261110\n# End date: 20261116\n# ----\n\n"
            "Landing page,Device category,Sessions,Engaged sessions,Bounce rate,Average engagement time per session,Ecommerce purchases\n"
            "/product/a/,mobile,200,90,55%,41.5,6\n/product/a/,desktop,50,30,0.4,60,3\n\n# second table\nfoo,bar\n1,2\n",
            encoding="utf-8")
        (r,) = run(self.cfg, self.con)
        self.assertEqual((r.kind, r.rows, r.date_min, r.date_max), ("behavior", 2, "2026-11-10", "2026-11-16"))
        rows = {x["device"]: dict(x) for x in self.con.execute("SELECT * FROM behavior")}
        self.assertAlmostEqual(rows["mobile"]["bounce_rate"], 0.55)
        self.assertAlmostEqual(rows["desktop"]["bounce_rate"], 0.40)
        self.assertEqual(rows["mobile"]["purchases"], 6)

    def test_creative_file_is_filed_and_linked_by_code(self):
        (self.inbox / "C012_story.png").write_bytes(b"\x89PNG fake image bytes")
        (self.inbox / "final-cut.mp4").write_bytes(b"fake video bytes")
        res = {r.name: r for r in run(self.cfg, self.con)}
        self.assertEqual(res["C012_story.png"].status, "ok")
        self.assertEqual(res["final-cut.mp4"].status, "warn", "stored, but flagged: no creative code in the name")
        rows = {r["filename"]: r["code"] for r in self.con.execute("SELECT filename, code FROM creative_assets")}
        self.assertEqual(rows, {"C012_story.png": "C012", "final-cut.mp4": None})
        self.assertTrue((self.cfg.creatives / "b1" / "C012_story.png").exists())

    def test_unrecognised_table_is_rejected_with_help(self):
        write_csv(self.inbox / "mystery.csv", ["foo", "bar"], [["1", "2"]])
        (r,) = run(self.cfg, self.con)
        self.assertEqual(r.status, "error")
        self.assertIn("could not tell what this file is", r.message)
        self.assertTrue((self.inbox / "_rejected" / "mystery.csv").exists())
        self.assertEqual(run(self.cfg, self.con), [], "rejected files are not retried on every run")


if __name__ == "__main__":
    unittest.main()
