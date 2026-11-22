"""Languages: English is the code's own text, every other language is a catalogue, and nothing but wording depends on it."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import helpers
from adlab import demo, i18n, webdata
from adlab.i18n import _, n_

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import i18n_check  # noqa: E402

from test_portal import Site  # noqa: E402


class Words(unittest.TestCase):
    def test_english_is_the_text_itself(self):
        self.assertEqual(_("Raise {name} to {amount}", name="A", amount="$5"), "Raise A to $5")
        self.assertEqual(_("100% {literal}"), "100% {literal}")  # no values: the text is taken as written
        self.assertEqual((n_("{n} day", "{n} days", 1), n_("{n} day", "{n} days", 3)), ("1 day", "3 days"))

    def test_another_language_comes_from_its_catalogue_and_falls_back_to_english(self):
        real = i18n.LOCALE
        with tempfile.TemporaryDirectory() as tmp:
            i18n.LOCALE = Path(tmp)
            (Path(tmp) / "zh.json").write_text(json.dumps({"Raise {name} to {amount}": "将 {name} 提至 {amount}", "{n} days": "{n} 天"}),
                                               encoding="utf-8")
            i18n.catalog.cache_clear()
            try:
                with i18n.use("zh"):
                    self.assertEqual(_("Raise {name} to {amount}", name="A", amount="$5"), "将 A 提至 $5")
                    self.assertEqual(n_("{n} day", "{n} days", 3), "3 天")
                    self.assertEqual(_("Not in the catalogue"), "Not in the catalogue")
                    with i18n.use("en"):
                        self.assertEqual(_("{n} days", n=2), "2 days")
                    self.assertEqual(i18n.current(), "zh")
                with i18n.use("fr"):  # unsupported language: falls back to English
                    self.assertEqual(i18n.current(), "en")
            finally:
                i18n.LOCALE = real
                i18n.catalog.cache_clear()
        self.assertEqual(i18n.current(), "en")

    def test_the_test_language_marks_every_letter_but_no_value_and_can_be_undone(self):
        with i18n.use(i18n.PSEUDO):
            marked = _("ROAS {roas:.2f} on {name}; see {{braces}}", roas=1.5, name="Broad US")
            self.assertEqual(marked, "ŔÓÀŚ 1.50 óń Broad US; śéé {ḃŕàćéś}")
            self.assertEqual(i18n.plain(marked), "ROAS 1.50 on Broad US; see {braces}")
            self.assertEqual(i18n.plain(_("would raise").capitalize()), "Would raise")

    def test_which_language_a_visitor_gets(self):
        tmp, cfg, con = helpers.workspace()
        con.close()
        try:
            general = cfg.settings["general"]
            self.assertEqual(i18n.enabled(cfg), ["en", "zh"])
            self.assertEqual([i18n.pick(cfg, x) for x in ("zh", "fr", None, "xx")], ["zh", "zh", "zh", "zh"])
            general["languages"], general["default_language"] = ["zh", "klingon", "zh", "en"], "en"
            self.assertEqual(i18n.enabled(cfg), ["en", "zh"])
            self.assertEqual([i18n.pick(cfg, x) for x in ("fr", None, "zh")], ["en", "en", "zh"])
            general["pseudo_language"] = True
            self.assertEqual(i18n.pick(cfg, "xx"), "xx")
        finally:
            tmp.cleanup()


class Catalogues(unittest.TestCase):
    def test_every_text_in_the_code_has_a_translation_in_every_language(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = i18n_check.check_keys(None)
        self.assertEqual(code, 0, out.getvalue())

    def test_the_collector_reads_python_pages_and_the_page_shell(self):
        py, js = i18n_check.python_keys(), i18n_check.js_keys()
        self.assertIn("{n} purchases", py)                      # util.plural(n, one, many)
        self.assertIn("Pixel misses purchases the store received", py)  # N_() in a table
        self.assertIn("Who adds a site", py)                    # the open choices file
        self.assertIn("Language", js)
        self.assertIn("Skip to content", js)                    # data-t in index.html


class PagesInALanguage(unittest.TestCase):
    def setUp(self):
        self.tmp, self.cfg, con = helpers.workspace(buyers=("b1", "b2"))
        con.close()
        self.cfg.settings["general"]["pseudo_language"] = True
        self.site = Site(self.cfg)

    def tearDown(self):
        self.site.close()
        self.tmp.cleanup()

    def test_the_data_says_which_languages_there_are_and_answers_in_the_one_asked_for(self):
        d = self.site.data()
        self.assertEqual((d["lang"], [x["code"] for x in d["languages"]]), ("zh", ["en", "zh"]))
        self.assertEqual(d["languages"][1], {"code": "zh", "name": "中文", "locale": "zh-CN"})
        self.assertEqual(json.loads(self.site.call("/api/data?lang=en")[1])["lang"], "en")
        self.assertEqual(json.loads(self.site.call("/api/data?lang=fr")[1])["lang"], "zh")
        en_d = json.loads(self.site.call("/api/data?lang=en")[1])
        xx = json.loads(self.site.call("/api/data?lang=xx")[1])
        self.assertEqual((xx["stages"][1]["name"], i18n.plain(xx["stages"][1]["name"])), ("Śééďíńĝ", en_d["stages"][1]["name"]))
        self.assertEqual(i18n.plain(xx["choices"][0]["title"]), en_d["choices"][0]["title"])
        self.assertEqual(i18n.plain(xx["sites"][0]["gaps"][0]["what"]), "Meta ads export")
        self.assertEqual(xx["sites"][0]["gaps"][0]["kind"], "meta")

    def test_refusals_and_documents_are_worded_in_the_visitor_s_language(self):
        code, body, _h = self.site.call("/api/note?lang=xx", {"buyer": "b1", "text": " "})
        self.assertEqual((code, i18n.plain(json.loads(body)["error"])), (400, "write the note first"))
        self.assertNotEqual(json.loads(body)["error"], "write the note first")
        code, body, _h = self.site.call("/api/site?lang=xx", {"name": "", "site": "store.example"})
        self.assertEqual((code, i18n.plain(json.loads(body)["error"])), (400, "Enter the buyer's name."))
        page = self.site.call("/doc/b1?lang=xx")[1]
        self.assertIn("Ńóťĥíńĝ ýéť", page)
        self.assertIn("暂无内容", self.site.call("/doc/b1")[1])
        self.assertIn("Nothing yet", self.site.call("/doc/b1?lang=en")[1])

    def test_the_pages_own_catalogues_are_served_and_nothing_else_from_that_folder(self):
        for code in ("zh",):
            status, body, headers = self.site.call(f"/lang/{code}.json")
            self.assertEqual((status, headers["Content-Type"]), (200, "application/json"))
            self.assertIsInstance(json.loads(body), dict)
        for path in ("/lang/es.json", "/lang/xx.json", "/lang/../app.js", "/lang/zh.json.bak", "/lang/"):
            self.assertEqual(self.site.call(path)[0], 404, path)


class EveryLanguageSameAnalysis(unittest.TestCase):
    """On the demo sandbox: the daily run writes each language, and only the wording differs."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name) / "demo"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = demo.run(cls.root, "2026-11-16", 24, 7)
        assert code == 0, out.getvalue()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_each_language_has_its_folder_with_the_same_recommendations(self):
        folder = self.root / "reports" / "2026-11-16"
        en = json.loads((folder / "b1.facts.json").read_text(encoding="utf-8"))
        for code in ("zh",):
            other = json.loads((folder / code / "b1.facts.json").read_text(encoding="utf-8"))
            self.assertEqual([(r["id"], r["rule"], r["action"], r["priority"], r["status"]) for r in other["recs"]],
                             [(r["id"], r["rule"], r["action"], r["priority"], r["status"]) for r in en["recs"]], code)
            self.assertEqual((other["stage"]["stage"], other["plan"]["totals"], other["windows"]), (en["stage"]["stage"], en["plan"]["totals"], en["windows"]))
            self.assertNotEqual(other["recs"][0]["why"], en["recs"][0]["why"], code)
            self.assertTrue((folder / code / "b1.md").exists() and (folder / code / "team.md").exists())

    def test_nothing_but_the_wording_depends_on_the_language(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = i18n_check.check_pseudo(str(self.root), None, None, 40)
        self.assertEqual(code, 0, out.getvalue()[:3000])

    def test_the_pages_show_a_site_in_the_language_asked_for(self):
        from adlab import config, db
        cfg = config.load(self.root)
        con = db.connect(cfg.db_path)
        try:
            en, zh = webdata.payload(cfg, con, lang="en"), webdata.payload(cfg, con)
        finally:
            con.close()
        self.assertEqual((en["lang"], zh["lang"]), ("en", "zh"))
        self.assertEqual([r["id"] for r in zh["sites"][0]["recs"]], [r["id"] for r in en["sites"][0]["recs"]])
        self.assertNotEqual(zh["sites"][0]["stage"]["name"], en["sites"][0]["stage"]["name"])
        self.assertNotEqual(zh["case"]["question"], en["case"]["question"])


if __name__ == "__main__":
    unittest.main()
