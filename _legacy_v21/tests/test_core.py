"""Parsing, statistics, naming and copy-lint: the small pure functions everything else stands on."""
import math
import unittest

import helpers  # noqa: F401  (puts the repo on sys.path)
from adlab import config, creative, naming, stats, util


class Parsing(unittest.TestCase):
    def test_headers_are_normalised(self):
        self.assertEqual(util.norm_header("Amount spent (USD)"), "amount spent")
        self.assertEqual(util.norm_header("CPM (cost per 1,000 impressions) (EUR)"), "cpm cost per 1 000 impressions")
        self.assertEqual(util.norm_header("_wc_order_attribution_utm_source"), "wc order attribution utm source")
        self.assertEqual(util.norm_header("﻿Day"), "day")
        self.assertEqual(util.norm_header("Video plays at 25%"), "video plays at 25")

    def test_numbers(self):
        self.assertEqual(util.parse_num("1,234.50"), 1234.5)
        self.assertEqual(util.parse_num("1.234,50"), 1234.5)
        self.assertEqual(util.parse_num("12,5"), 12.5)
        self.assertEqual(util.parse_num("12,345,678"), 12345678)
        self.assertEqual(util.parse_num("$45.10"), 45.1)
        self.assertEqual(util.parse_num("(12.00)"), -12.0)
        self.assertEqual(util.parse_num("-10.00"), -10.0)
        self.assertEqual(util.parse_num("3.2%"), 3.2)
        self.assertEqual(util.parse_num("$500.00 Lifetime"), 500.0)
        self.assertEqual(util.parse_num("1.5E+3"), 1500.0)
        for blank in ("", "-", None, "N/A", "Using campaign budget", "Above average"):
            self.assertIsNone(util.parse_num(blank), blank)
        self.assertEqual(util.num0(""), 0.0)

    def test_dates(self):
        self.assertEqual(util.parse_date("2026-11-16"), "2026-11-16")
        self.assertEqual(util.parse_date("20261116"), "2026-11-16")
        self.assertEqual(util.parse_date("2026-11-16 14:03:22"), "2026-11-16")
        self.assertEqual(util.parse_date("2026-11-16T14:03:22+00:00"), "2026-11-16")
        self.assertEqual(util.parse_date("11/16/2026 2:03 PM"), "2026-11-16")
        self.assertEqual(util.parse_date("16/11/2026"), "2026-11-16")          # unambiguous: day > 12
        self.assertEqual(util.parse_date("03/04/2026"), "2026-03-04")          # ambiguous: default month first
        self.assertEqual(util.parse_date("03/04/2026", "dmy"), "2026-04-03")
        self.assertEqual(util.parse_date("November 16, 2026"), "2026-11-16")
        self.assertIsNone(util.parse_date("not a date"))

    def test_ratio_of_nothing_is_none_not_zero(self):
        self.assertIsNone(util.div(5, 0))
        self.assertIsNone(util.div(None, 3))
        self.assertEqual(util.money(None), "–")
        self.assertEqual(util.prob(0.004), "under 1%")
        self.assertEqual(util.prob(0.999), "over 99%")


class Statistics(unittest.TestCase):
    def test_incomplete_gamma_against_known_values(self):
        self.assertAlmostEqual(stats.gammainc_q(1, 4), math.exp(-4), places=10)
        self.assertAlmostEqual(stats.gammainc_q(3, 2), 0.6766764162, places=8)
        # Q(a, x) for integer a equals the Poisson CDF: P(Poisson(x) <= a-1)
        pois = sum(math.exp(-25) * 25 ** k / math.factorial(k) for k in range(30))
        self.assertAlmostEqual(stats.gammainc_q(30, 25), pois, places=8)

    def test_probability_moves_the_right_way(self):
        # same CPA, more data -> more certainty
        few = stats.prob_cpa_at_most(2, 40, 30, prior_cpa=30)
        many = stats.prob_cpa_at_most(40, 800, 30, prior_cpa=30)
        self.assertGreater(many, few)
        self.assertGreater(many, 0.9)
        # no purchases after a lot of spend -> almost certainly not profitable
        self.assertLess(stats.prob_cpa_at_most(0, 150, 30, prior_cpa=30), 0.01)
        # nothing spent -> the answer is just the prior, never an error
        self.assertTrue(0 < stats.prob_cpa_at_most(0, 0, 30, prior_cpa=30) < 1)
        self.assertIsNone(stats.prob_cpa_at_most(1, 10, None, prior_cpa=30))

    def test_volatility_is_about_one_for_steady_poisson_and_large_for_jumps(self):
        import random
        rng = random.Random(1)
        spend = [100.0] * 14

        def pois(lam):
            k, p, limit = 0, 1.0, math.exp(-lam)
            while True:
                p *= rng.random()
                if p <= limit:
                    return k
                k += 1
        vals = []
        for _ in range(200):
            vals.append(stats.volatility(spend, [pois(5) for _ in spend]))
        mean = sum(v for v in vals if v is not None) / len(vals)
        self.assertTrue(0.8 < mean < 1.2, mean)
        jumpy = stats.volatility(spend, [0, 0, 0, 0, 0, 0, 0, 12, 11, 13, 12, 10, 12, 11])
        self.assertGreater(jumpy, 3)
        self.assertIsNone(stats.volatility([100] * 3, [1, 2, 1]))

    def test_response_curve_recovers_a_known_exponent(self):
        spend = [50 + 10 * i for i in range(20)]
        purchases = [0.4 * s ** 0.7 for s in spend]
        curve = stats.response_curve(spend, purchases)
        self.assertAlmostEqual(curve["b"], 0.7, places=6)
        best = stats.profit_max_spend(curve, aov=50, margin=0.6)
        # at the optimum the next dollar returns exactly one dollar of margin
        marginal = 50 * 0.6 * curve["a"] * curve["b"] * best ** (curve["b"] - 1)
        self.assertAlmostEqual(marginal, 1.0, places=6)
        self.assertIsNone(stats.response_curve([100] * 20, [5] * 20))  # spend never moved


class NamingAndLint(unittest.TestCase):
    def test_ad_name_parts(self):
        t = naming.parse_ad_name("C012_VID_ingredient-story_h3_v2")
        self.assertEqual(t, {"code": "C012", "format": "video", "angle": "ingredient-story", "hook": "h3", "version": "v2"})
        self.assertEqual(naming.parse_ad_name("New video 1"), {})
        self.assertEqual(naming.parse_ad_name("b1 | C07_IMG_x")["code"], "C07", "spaces around separators are tolerated")
        self.assertEqual(naming.code_from_filename("c012_story.mp4"), "C012")
        self.assertIsNone(naming.code_from_filename("final_video.mp4"))
        self.assertIsNone(naming.code_from_filename("C0123456.mp4"))

    def test_default_pattern_accepts_the_documented_example(self):
        pat = config.DEFAULTS["naming"]["ad_pattern"]
        self.assertTrue(naming.is_compliant("C012_VID_ingredient-story_h3_v2", pat))
        self.assertFalse(naming.is_compliant("New video 1 - copy", pat))

    def test_copy_lint_flags_risky_wording_and_passes_safe_wording(self):
        rules_ = config.load().compliance
        hits = creative.lint_copy(
            "Pure Semaglutide 10mg subcutaneous injection for weight loss. Before and after transformation!",
            rules_,
        )
        ids = {h["id"] for h in hits}
        self.assertTrue({"fatal-peptide-drug", "medical-injection-claim", "before-after-personal-attr"} <= ids, ids)
        self.assertEqual(
            creative.lint_copy("GLP-3 Lyophilized 10-Vial Research Kit. Janoshik 99%+ batch COA verified.", rules_),
            [],
        )
        self.assertEqual(creative.lint_copy("US domestic 48h cold-chain dispatch · $600+ clinic tiered bulk.", rules_), [])


if __name__ == "__main__":
    unittest.main()
