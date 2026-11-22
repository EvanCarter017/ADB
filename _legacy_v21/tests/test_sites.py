"""Adding a site, and taking back one that has nothing stored, without disturbing the hand-written config file."""
from __future__ import annotations

import tomllib
import unittest

import helpers
from adlab import config, sites

HAND_WRITTEN = '''# One block per media buyer.
#   id   short code used for folder names

[[buyer]]
id = "b1"
name = "Buyer 1"
site = "site1.example"
# gross_margin_pct = 0.60   # <- set the real figure
product = "plant-based skincare ingredients"

# the second store opened in March
[[buyer]]
id = "b2"
name = "Buyer 2"
site = "site2.example"
gross_margin_pct = 0.55
product = "plant-based skincare ingredients"
'''


class Sites(unittest.TestCase):
    def setUp(self):
        self.tmp, self.cfg, self.con = helpers.workspace(buyers=("b1", "b2"))
        self.file = self.cfg.root / "config" / "buyers.toml"
        self.file.write_text(HAND_WRITTEN, encoding="utf-8")
        self.cfg.buyers = config.load_buyers(self.file)

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def refused(self, field, code, *args):
        with self.assertRaises(sites.Refused) as caught:
            sites.add(self.cfg, *args)
        self.assertEqual((caught.exception.field, caught.exception.code), (field, code), caught.exception.message)

    def test_whatever_is_pasted_becomes_a_domain(self):
        for raw, want in (("https://www.Store.Example/shop?x=1", "store.example"), (" shop.store.example. ", "shop.store.example"),
                          ("store.example:8443/cart", "store.example"), ("xn--bcher-kva.example", "xn--bcher-kva.example")):
            self.assertEqual(sites.clean_site(raw), want, raw)

    def test_a_site_is_appended_and_nothing_else_in_the_file_changes(self):
        b = sites.add(self.cfg, '  Dana  "D" O\\Kafor ', "https://www.Verdant-Roots.example/shop", "novice")
        self.assertEqual((b.id, b.name, b.site, b.experience, b.product, b.gross_margin_pct),
                         ("b3", 'Dana "D" O\\Kafor', "verdant-roots.example", "novice", "plant-based skincare ingredients", None))
        text = self.file.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(HAND_WRITTEN))
        self.assertEqual([x["id"] for x in tomllib.loads(text)["buyer"]], ["b1", "b2", "b3"])
        self.assertEqual([x.id for x in self.cfg.buyers], ["b1", "b2", "b3"])
        self.assertEqual(config.load(self.cfg.root).buyer("b3").name, 'Dana "D" O\\Kafor')
        self.assertTrue((self.cfg.inbox / "b3" / "README.txt").exists())
        self.assertIn("verdant-roots.example", (self.cfg.buyers_dir / "b3" / "profile.md").read_text(encoding="utf-8"))

    def test_what_cannot_be_a_site_is_refused_with_the_field_to_fix(self):
        self.refused("name", 400, " ", "store.example")
        self.refused("site", 400, "Dana", "not a domain")
        self.refused("site", 400, "Dana", "localhost")
        self.refused("site", 400, "Dana", 'x".example')
        self.refused("experience", 400, "Dana", "store.example", "expert")
        self.refused("site", 409, "Dana", "HTTPS://WWW.SITE2.EXAMPLE/")
        self.assertEqual(self.file.read_text(encoding="utf-8"), HAND_WRITTEN)

    def test_there_is_a_limit_to_how_many(self):
        real, sites.MAX_SITES = sites.MAX_SITES, 3
        try:
            sites.add(self.cfg, "Third", "third.example")
            self.refused("", 409, "Fourth", "fourth.example")
        finally:
            sites.MAX_SITES = real

    def test_an_id_is_not_reused_while_an_earlier_site_left_files_behind(self):
        (self.cfg.creatives / "b3").mkdir(parents=True)
        self.assertEqual(sites.add(self.cfg, "Dana", "store.example").id, "b4")

    def test_a_site_with_nothing_stored_can_be_taken_back_exactly(self):
        b = sites.add(self.cfg, "Dana", "store.example")
        self.assertTrue(sites.is_empty(self.cfg, self.con, b.id))
        sites.remove(self.cfg, self.con, b.id)
        self.assertEqual(self.file.read_text(encoding="utf-8"), HAND_WRITTEN)
        self.assertEqual([x.id for x in self.cfg.buyers], ["b1", "b2"])
        self.assertFalse((self.cfg.inbox / b.id).exists() or (self.cfg.buyers_dir / b.id).exists())
        self.assertEqual(sites.add(self.cfg, "Dana", "store.example").id, "b3")

    def test_a_block_in_the_middle_goes_without_taking_its_neighbour_s_comment(self):
        sites.remove(self.cfg, self.con, "b1")
        text = self.file.read_text(encoding="utf-8")
        self.assertIn("# the second store opened in March\n[[buyer]]\nid = \"b2\"", text)
        self.assertTrue(text.startswith("# One block per media buyer."))
        self.assertEqual([x.id for x in config.load_buyers(self.file)], ["b2"])

    def test_a_site_with_anything_stored_stays(self):
        b = sites.add(self.cfg, "Dana", "store.example")
        self.con.execute("INSERT INTO notes (buyer_id, date, author, text, created_at) VALUES (?,?,?,?,?)",
                         (b.id, "2026-11-10", b.id, "Paused ad set X.", "2026-11-10T09:00:00"))
        self.con.commit()
        with self.assertRaises(sites.Refused) as caught:
            sites.remove(self.cfg, self.con, b.id)
        self.assertEqual(caught.exception.code, 409)
        self.con.execute("DELETE FROM notes")
        self.con.commit()
        (self.cfg.inbox / b.id / "export.csv").write_text("a,b\n", encoding="utf-8")
        self.assertFalse(sites.is_empty(self.cfg, self.con, b.id))
        with self.assertRaises(sites.Refused):
            sites.remove(self.cfg, self.con, "nobody")
        self.assertEqual([x.id for x in config.load_buyers(self.file)], ["b1", "b2", b.id])

    def test_a_config_file_that_cannot_be_read_is_left_alone(self):
        self.file.write_text(HAND_WRITTEN + "\n[[buyer]]\nid = \n", encoding="utf-8")
        broken = self.file.read_text(encoding="utf-8")
        self.refused("", 500, "Dana", "store.example")
        self.assertEqual(self.file.read_text(encoding="utf-8"), broken)


if __name__ == "__main__":
    unittest.main()
