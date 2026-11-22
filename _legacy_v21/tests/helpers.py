"""Shared test fixtures: a throw-away workspace with one or more buyers."""
from __future__ import annotations

import csv
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from adlab import config, db  # noqa: E402


def workspace(buyers=("b1",), caps: dict | None = None, margin: float | None = 0.6):
    """Return (tmpdir handle, cfg, con). Keep the handle alive for the duration of the test."""
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "config").mkdir()
    lines = []
    for b in buyers:
        lines += ["[[buyer]]", f'id = "{b}"', f'name = "Buyer {b}"', "aov_hint = 50.0"]
        if margin:
            lines.append(f"gross_margin_pct = {margin}")
        lines.append("")
    (root / "config" / "buyers.toml").write_text("\n".join(lines), encoding="utf-8")
    with (root / "config" / "budgets.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["buyer_id", "campaign", "daily_cap", "effective_from", "note"])
        for (buyer, campaign), cap in (caps or {}).items():
            w.writerow([buyer, campaign, cap, "2000-01-01", ""])
    cfg = config.load(root)
    for b in cfg.buyers:
        (cfg.inbox / b.id).mkdir(parents=True)
    con = db.connect(cfg.db_path)
    return tmp, cfg, con


META_COLS = ["Day", "Campaign name", "Campaign ID", "Ad set name", "Ad set ID", "Ad name", "Ad ID", "Ad set delivery",
             "Ad set budget", "Ad set budget type", "Amount spent (USD)", "Impressions", "Reach", "Link clicks",
             "Landing page views", "Content views", "Adds to cart", "Checkouts initiated", "Purchases",
             "Purchases conversion value"]


def meta_row(day, ad="111000000000000001", adset="222000000000000001", camp="333000000000000001", spend=50.0,
             impressions=4000, clicks=60, lpv=50, vc=45, atc=8, ic=4, purchases=2, value=100.0, budget="50",
             delivery="Active", ad_name="C001_IMG_story_h1_v1", adset_name="Ad set A", camp_name="Campaign A"):
    return [day, camp_name, camp, adset_name, adset, ad_name, ad, delivery, budget, "Daily" if budget else "",
            f"{spend:.2f}", impressions, int(impressions / 1.2), clicks, lpv, vc, atc, ic, purchases or "",
            f"{value:.2f}" if purchases else ""]


def write_csv(path: Path, header: list, rows: list[list]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return path
