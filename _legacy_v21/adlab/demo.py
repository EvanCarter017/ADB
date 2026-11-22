"""Sandbox with SYNTHETIC data, kept apart from the real workspace (default folder: demo/).

It writes raw files in the same shapes the platforms export (Meta Ads Manager CSV, WooCommerce
orders CSV, GA4 landing-page CSV, creative images) and pushes them through the real pipeline:
inbox → ingest → analysis → briefs. Five buyers, five deliberately different situations, so every
part of the system has something to say. None of these numbers describe a real account.
"""
from __future__ import annotations

import csv
import math
import random
import shutil
import struct
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

META_HEADERS = [
    "Reporting starts", "Reporting ends", "Day", "Campaign name", "Campaign ID", "Ad set name", "Ad set ID",
    "Ad name", "Ad ID", "Campaign delivery", "Ad set delivery", "Ad delivery", "Campaign budget",
    "Campaign budget type", "Ad set budget", "Ad set budget type", "Bid strategy", "Attribution setting",
    "Last significant edit", "Amount spent (USD)", "Impressions", "Reach", "Frequency",
    "CPM (cost per 1,000 impressions) (USD)", "Link clicks", "CTR (link click-through rate)",
    "CPC (cost per link click) (USD)", "Landing page views", "Content views", "Adds to cart",
    "Checkouts initiated", "Purchases", "Purchases conversion value", "Purchase ROAS (return on ad spend)",
    "3-second video plays", "ThruPlays", "Video plays at 25%", "Video plays at 50%", "Video plays at 75%",
    "Video plays at 100%", "Quality ranking", "Engagement rate ranking", "Conversion rate ranking",
    "Body", "Headline", "Call to action", "Website URL", "URL parameters",
]
WOO_HEADERS = [
    "Order ID", "Order Date", "Order Status", "Order Total", "Order Refund Amount", "Cart Discount Amount",
    "Order Shipping Amount", "Order Currency", "Payment Method Title", "Customer Email", "Billing First Name",
    "Billing Last Name", "Billing Phone", "Billing Address 1", "Billing Country", "Coupon Code", "SKU", "Item Name",
    "Quantity", "Item Cost", "_wc_order_attribution_utm_source", "_wc_order_attribution_utm_medium",
    "_wc_order_attribution_utm_campaign", "_wc_order_attribution_utm_term", "_wc_order_attribution_utm_content",
    "_wc_order_attribution_source_type", "_wc_order_attribution_device_type", "_wc_order_attribution_session_entry",
]
GA_HEADERS = ["Date", "Landing page", "Device category", "Session source / medium", "Sessions", "Engaged sessions",
              "Bounce rate", "Average engagement time per session", "Add to carts", "Checkouts", "Ecommerce purchases",
              "Total revenue"]
UTM = "utm_source=facebook&utm_medium=paid&utm_campaign={{campaign.id}}&utm_term={{adset.id}}&utm_content={{ad.id}}"
PRODUCTS = [
    ("RT-10-KIT", "Retatrutide 10mg × 10 Vials Kit", "/product/glp3-research-kit-10x10/"),
    ("TZ-15-KIT", "Tirzepatide 15mg × 10 Vials Kit", "/product/glp2-bulk-kit-15x10/"),
    ("SM-05-KIT", "Semaglutide 5mg × 10 Vials Kit", "/product/glp1-starter-kit-5x10/"),
    ("BPC-TB-KIT", "BPC-157 5mg + TB-500 5mg Repair Blend Kit", "/product/recovery-blend-kit/"),
]


@dataclass
class Ad:
    name: str
    ctr: float = 0.015
    cvr: float = 1.0            # multiplier on the ad set's purchase rate
    video: bool = False
    hook: float = 0.32
    fatigue_from: int | None = None   # day index from which CTR decays 6% a day
    launch: int = 0
    weight: float = 1.0
    body: str = "Janoshik 99%+ purity COA verified. 10-Vial Lyophilized Research Kit — US & PR domestic 48h dispatch."
    headline: str = "99%+ Lab COA · $600+ Clinic Bulk Pricing"
    page: int = 0


@dataclass
class AdSet:
    name: str
    budget: float
    ads: list[Ad]
    quality: float = 1.0
    delivery: str = "Active"
    launch: int = 0
    budget_from: dict = field(default_factory=dict)   # day index -> new budget
    last_edit: int | None = None


@dataclass
class Campaign:
    name: str
    adsets: list[AdSet]
    cbo: float | None = None


@dataclass
class Site:
    buyer: str
    name: str
    domain: str
    experience: str
    margin: float | None
    aov: float
    cap: float | None
    campaigns: list[Campaign]
    history: int | None = None        # days of history (None = full)
    cpm: float = 15.0
    lpv: float = 0.84
    vc: float = 0.9
    atc: float = 0.14
    ic: float = 0.55
    pur: float = 0.55
    double_fire: float = 0.0
    utm: bool = True
    pay_fail: float = 0.06
    organic: float = 1.5
    behaviour: bool = True
    creatives: bool = True
    bad_page: int | None = None


def sites() -> list[Site]:
    risky = "Pure Semaglutide 10mg subcutaneous injection for rapid weight loss. Lose weight in 7 days!"
    return [
        Site("b1", "阿杰", "peptides-westlab.com", "senior", 0.60, 60, 300, cpm=14, atc=0.15, pur=0.60, bad_page=2,
             campaigns=[Campaign("B1_SALES_US_PR_bulk_261001", [
                 AdSet("broad_clinic_lab_28-58", 120, [
                     Ad("C001_VID_coa-verified_h1_v1", ctr=0.019, video=True, hook=0.36, fatigue_from=10, weight=1.4),
                     Ad("C002_IMG_vial-macro_h2_v1", ctr=0.016),
                     Ad("C003_VID_coldchain-pack_h1_v2", ctr=0.014, video=True, hook=0.14, page=2)]),
                 AdSet("lookalike_vip600_1pct", 100, [
                     Ad("C001_VID_coa-verified_h1_v1", ctr=0.018, video=True, hook=0.35),
                     Ad("C004_IMG_bulk-tier600_h3_v1", ctr=0.013, cvr=1.25)]),
             ])]),
        Site("b2", "小林", "us-lyolab-direct.com", "intermediate", 0.60, 55, 120, cpm=16, atc=0.14, ic=0.55, pur=0.55, lpv=0.80,
             campaigns=[Campaign("B2_SALES_US_abo_split_261005", [
                 AdSet(f"interest_{n}", 20, [Ad(a, ctr=c), Ad(b, ctr=c * 0.9)], quality=q, delivery="Learning limited",
                       last_edit=le)
                 for n, a, b, c, q, le in [
                     ("biohacking-lab", "C010_IMG_coa-verified_h1_v1", "C011_VID_us-warehouse_h1_v1", 0.016, 1.15, None),
                     ("peptide-clinic", "C010_IMG_coa-verified_h1_v1", "C012_IMG_bulk-tier600_h2_v1", 0.015, 1.0, None),
                     ("longevity-md", "C011_VID_us-warehouse_h1_v1", "C013_IMG_vial-macro_h1_v1", 0.014, 0.9, None),
                     ("compounding-lab", "C012_IMG_bulk-tier600_h2_v1", "C013_IMG_vial-macro_h1_v1", 0.015, 1.0, None),
                     ("sports-recovery", "C010_IMG_coa-verified_h1_v1", "C014_VID_coldchain-pack_h2_v1", 0.016, 0.15, None),
                     ("wellness-center", "C011_VID_us-warehouse_h1_v1", "C014_VID_coldchain-pack_h2_v1", 0.013, 0.95, None)]
             ])]),
        Site("b3", "大伟", "janopure-peptides.com", "intermediate", 0.60, 60, 200, cpm=15, atc=0.115, pur=0.5, double_fire=0.85,
             campaigns=[Campaign("B3_SALES_US_cbo_kit_261003", cbo=150, adsets=[
                 AdSet("advantage_broad_us", 0, [Ad("C020_VID_coa-verified_h2_v1", ctr=0.017, video=True),
                                                 Ad("C021_IMG_bulk-tier600_h1_v1", ctr=0.015)]),
                 AdSet("retarget_ic_30d", 0, [Ad("C022_IMG_us-warehouse_h1_v1", ctr=0.02, cvr=1.2)]),
             ])]),
        Site("b4", "思思", "biovials-express.com", "novice", None, 50, 80, history=6, cpm=17, lpv=0.47, atc=0.10, pur=0.5,
             utm=False, behaviour=False, creatives=False, organic=1.2,
             campaigns=[Campaign("New peptide test campaign", [
                 AdSet("US 25-45 retail bargain", 40, [Ad("New video 1", ctr=0.014, video=True, hook=0.3), Ad("Image test", ctr=0.012)],
                       delivery="Learning"),
                 AdSet("Broad US+PR", 40, [Ad("New video 1 - copy", ctr=0.013, video=True, hook=0.3)], delivery="Learning"),
             ])]),
        Site("b5", "阿凯", "pacific-researchkit.com", "novice", None, 58, 200, cpm=15, atc=0.15, ic=0.6, pur=0.24, pay_fail=0.5,
             campaigns=[Campaign("B5_SALES_US_PR_broad_261008", [
                 AdSet("broad_us_pr_all", 100, [Ad("C030_VID_us-warehouse_h1_v1", ctr=0.02, video=True, hook=0.4),
                                                Ad("C031_IMG_coa-verified_h1_v1", ctr=0.016)]),
                 AdSet("interest_fitness_clinic", 90, [Ad("C031_IMG_coa-verified_h1_v1", ctr=0.015),
                                                       Ad("C032_IMG_risky-claim_h1_v1", ctr=0.022, cvr=0.7, body=risky,
                                                          headline="Rapid Transformation in 7 Days")]),
                 AdSet("lookalike_visitors_5pct", 70, [Ad("C033_IMG_bulk-tier600_h3_v1", ctr=0.012)], quality=0.05),
             ])]),
    ]


# ---- random helpers -----------------------------------------------------------

def _binom(rng: random.Random, n: int, p: float) -> int:
    p = max(0.0, min(1.0, p))
    if n <= 0 or p <= 0:
        return 0
    if n < 60:
        return sum(1 for _ in range(n) if rng.random() < p)
    mean, sd = n * p, math.sqrt(n * p * (1 - p))
    return int(max(0, min(n, round(rng.gauss(mean, sd)))))


def _png(path: Path, rgb: tuple[int, int, int], size: int = 96, tag: str = "") -> None:
    """Write a deterministic, visually distinct PNG per (site, code) so cross-site pHashes do not collide."""
    h = zlib.crc32(tag.encode("utf-8")) if tag else 0
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            # Quadrant/stripe modulation keyed by `tag` gives distinct low-frequency DCT structure
            bx = (x * 4) // size
            by = (y * 4) // size
            bit = (h >> ((by * 4 + bx) % 24)) & 3
            delta = (bit - 1) * 45 + ((x + y) % 17 if (h & 1) else (x * 2) % 19)
            r = max(0, min(255, rgb[0] + delta))
            g = max(0, min(255, rgb[1] - delta // 2))
            b = max(0, min(255, rgb[2] + (delta if (bx ^ by) & 1 else -delta)))
            row.extend((r, g, b))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(ctag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctag + data + struct.pack(">I", zlib.crc32(ctag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    path.write_bytes(png)


# ---- simulation -----------------------------------------------------------------

def simulate(site: Site, days: list[str], seed: int):
    """Return (ad_rows_by_day, orders, behaviour_rows, ids). ad rows carry true per-day metrics."""
    rng = random.Random(f"{seed}-{site.buyer}")
    n = len(days)
    start = 0 if site.history is None else max(0, n - site.history)
    num = int(site.buyer[1:])
    ids = {}
    ad_rows: list[dict] = []
    orders: list[dict] = []
    order_no = 1000 * num
    page_stats: dict[tuple, dict] = {}

    for ci, camp in enumerate(site.campaigns):
        cid = f"1202{num}0{ci}0000000000"
        for si, adset in enumerate(camp.adsets):
            sid = f"1202{num}0{ci}{si + 1}000000000"
            for ai, ad in enumerate(adset.ads):
                ids[(ci, si, ai)] = (cid, sid, f"1202{num}0{ci}{si + 1}{ai + 1}00000000")

    for di in range(start, n):
        day = days[di]
        for ci, camp in enumerate(site.campaigns):
            live_sets = [(si, s) for si, s in enumerate(camp.adsets) if di >= max(s.launch, start)]
            for si, adset in live_sets:
                budget = adset.budget
                for from_day, b in sorted(adset.budget_from.items()):
                    if di >= from_day:
                        budget = b
                if camp.cbo:
                    w = [1.6 if i == 0 else 1.0 for i, _ in live_sets]
                    budget = camp.cbo * w[[i for i, _ in live_sets].index(si)] / sum(w)
                spend_set = budget * rng.uniform(0.93, 1.04)
                live_ads = [(ai, a) for ai, a in enumerate(adset.ads) if di >= max(a.launch, start)]
                wsum = sum(a.weight for _, a in live_ads)
                for ai, ad in live_ads:
                    cid, sid, aid = ids[(ci, si, ai)]
                    spend = round(spend_set * ad.weight / wsum * rng.uniform(0.9, 1.1), 2)
                    impressions = int(spend / site.cpm * 1000 * rng.uniform(0.92, 1.08))
                    ctr = ad.ctr
                    if ad.fatigue_from is not None and di > ad.fatigue_from:
                        ctr *= 0.94 ** (di - ad.fatigue_from)
                    clicks = _binom(rng, impressions, ctr)
                    lpv = _binom(rng, clicks, site.lpv)
                    vc = _binom(rng, lpv, site.vc)
                    atc = _binom(rng, lpv, site.atc)
                    ic = _binom(rng, atc, site.ic)
                    weak_page = site.bad_page is not None and ad.page == site.bad_page
                    true_p = _binom(rng, ic, site.pur * adset.quality * ad.cvr * (0.45 if weak_page else 1.0))
                    value = 0.0
                    sku, pname, path = PRODUCTS[ad.page % len(PRODUCTS)]
                    for _ in range(true_p):
                        total = round(site.aov * rng.lognormvariate(0, 0.25), 2)
                        value += total
                        order_no += 1
                        tracked = site.utm and rng.random() < 0.85
                        status = rng.choice(["completed", "completed", "processing"])
                        refund = total if rng.random() < 0.03 else 0.0
                        orders.append(dict(
                            id=order_no, day=day, minute=rng.randrange(0, 1440), status="refunded" if refund else status,
                            total=total, refund=refund, sku=sku, item=pname, page=path,
                            src="facebook" if tracked else ("l.facebook.com" if not site.utm else ""),
                            med="paid" if tracked else ("referral" if not site.utm else ""),
                            camp=cid if tracked else "", term=sid if tracked else "", content=aid if tracked else "",
                            stype="utm" if tracked else ("referral" if not site.utm else "typein"), dev="mobile"))
                    for _ in range(_binom(rng, max(0, ic - true_p), site.pay_fail)):
                        order_no += 1
                        tracked = site.utm and rng.random() < 0.85
                        orders.append(dict(
                            id=order_no, day=day, minute=rng.randrange(0, 1440), status=rng.choice(["failed", "pending", "cancelled"]),
                            total=round(site.aov * rng.lognormvariate(0, 0.25), 2), refund=0.0, sku=sku, item=pname, page=path,
                            src="facebook" if tracked else "", med="paid" if tracked else "", camp=cid if tracked else "",
                            term=sid if tracked else "", content=aid if tracked else "", stype="utm" if tracked else "typein",
                            dev="mobile"))
                    extra = _binom(rng, true_p, site.double_fire)
                    reported = true_p + extra
                    reported_value = value * (reported / true_p) if true_p else 0.0
                    v3 = _binom(rng, impressions, ad.hook) if ad.video else 0
                    thru = _binom(rng, v3, 0.22) if ad.video else 0
                    ad_rows.append(dict(
                        di=di, day=day, ci=ci, si=si, ai=ai, cid=cid, sid=sid, aid=aid, spend=spend, impressions=impressions,
                        reach=int(impressions / rng.uniform(1.15, 1.4)), clicks=clicks, lpv=lpv, vc=vc, atc=atc, ic=ic,
                        purchases=reported, value=round(reported_value, 2), v3=v3, thru=thru,
                        p25=int(v3 * 0.7), p50=int(v3 * 0.45), p75=int(v3 * 0.3), p100=int(v3 * 0.18)))
                    # behaviour: paid sessions land on the ad's page
                    bounce = 0.82 if site.bad_page is not None and ad.page == site.bad_page else rng.uniform(0.42, 0.55)
                    for dev, share in (("mobile", 0.88), ("desktop", 0.12)):
                        k = (day, path, dev, "facebook / paid")
                        st = page_stats.setdefault(k, dict(sessions=0, engaged=0, eng_sec=0.0, atc=0, co=0, pur=0, rev=0.0))
                        sess = int(round(lpv * share))
                        st["sessions"] += sess
                        st["engaged"] += int(round(sess * (1 - bounce)))
                        st["eng_sec"] += sess * (18 if bounce > 0.7 else rng.uniform(38, 62))
                        st["atc"] += int(round(atc * share)); st["co"] += int(round(ic * share))
                        st["pur"] += int(round(true_p * share)); st["rev"] += value * share
        # organic / direct orders and sessions
        for _ in range(_binom(rng, 6, site.organic / 6)):
            order_no += 1
            sku, pname, path = rng.choice(PRODUCTS)
            src, med, stype = rng.choice([("google", "organic", "organic"), ("(direct)", "(none)", "typein"),
                                          ("newsletter", "email", "utm")])
            orders.append(dict(id=order_no, day=day, minute=rng.randrange(0, 1440), status="completed",
                               total=round(site.aov * rng.lognormvariate(0, 0.25), 2), refund=0.0, sku=sku, item=pname,
                               page=path, src=src, med=med, camp="", term="", content="", stype=stype,
                               dev=rng.choice(["mobile", "desktop"])))
        k = (day, "/", "desktop", "google / organic")
        page_stats[k] = dict(sessions=rng.randint(40, 80), engaged=30, eng_sec=45.0 * 60, atc=4, co=2, pur=1, rev=site.aov)

    beh = []
    for (day, path, dev, sm), st in sorted(page_stats.items()):
        if st["sessions"] <= 0:
            continue
        beh.append([day.replace("-", ""), path, dev, sm, st["sessions"], st["engaged"],
                    round(1 - st["engaged"] / st["sessions"], 4), round(st["eng_sec"] / st["sessions"], 1),
                    st["atc"], st["co"], st["pur"], round(st["rev"], 2)])
    return ad_rows, orders, beh, ids


def write_meta_export(path: Path, site: Site, days: list[str], ad_rows: list[dict], from_i: int, to_i: int) -> None:
    """One export file covering day indexes [from_i, to_i], with settings as they stood on day to_i."""
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(META_HEADERS)
        for r in ad_rows:
            if not from_i <= r["di"] <= to_i:
                continue
            camp = site.campaigns[r["ci"]]
            adset = camp.adsets[r["si"]]
            ad = adset.ads[r["ai"]]
            budget = adset.budget
            for from_day, b in sorted(adset.budget_from.items()):
                if to_i >= from_day:
                    budget = b
            last_edit = days[min(adset.last_edit, to_i)] if adset.last_edit is not None else days[max(adset.launch, 0)]
            for from_day in adset.budget_from:
                if to_i >= from_day:
                    last_edit = max(last_edit, days[from_day])
            for a in adset.ads:
                if 0 < a.launch <= to_i:
                    last_edit = max(last_edit, days[a.launch])
            spend, impr, clicks = r["spend"], r["impressions"], r["clicks"]
            w.writerow([
                r["day"], r["day"], r["day"], camp.name, r["cid"], adset.name, r["sid"], ad.name, r["aid"],
                "Active", adset.delivery, "Active",
                f"{camp.cbo:g}" if camp.cbo else "Using ad set budget", "Daily" if camp.cbo else "",
                "Using campaign budget" if camp.cbo else f"{budget:g}", "" if camp.cbo else "Daily",
                "Highest volume", "7-day click or 1-day view", last_edit,
                f"{spend:.2f}", impr, r["reach"], f"{impr / max(r['reach'], 1):.2f}",
                f"{spend / impr * 1000:.2f}" if impr else "", clicks, f"{clicks / impr * 100:.2f}" if impr else "",
                f"{spend / clicks:.2f}" if clicks else "", r["lpv"], r["vc"], r["atc"], r["ic"],
                r["purchases"] or "", f"{r['value']:.2f}" if r["purchases"] else "",
                f"{r['value'] / spend:.2f}" if r["purchases"] and spend else "",
                r["v3"] or "", r["thru"] or "", r["p25"] or "", r["p50"] or "", r["p75"] or "", r["p100"] or "",
                "Average", "Above average" if ad.ctr >= 0.017 else "Average", "Average",
                ad.body, ad.headline, "SHOP_NOW", f"https://{site.domain}{PRODUCTS[ad.page % len(PRODUCTS)][2]}",
                UTM if site.utm else "",
            ])


def write_orders(path: Path, orders: list[dict], days_in: set[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(WOO_HEADERS)
        for o in orders:
            if o["day"] not in days_in:
                continue
            when = datetime.fromisoformat(o["day"]) + timedelta(minutes=o["minute"])
            w.writerow([
                o["id"], when.strftime("%Y-%m-%d %H:%M:%S"), "wc-" + o["status"], f"{o['total']:.2f}",
                f"{o['refund']:.2f}" if o["refund"] else "0", "0", "4.90", "USD", "Credit card",
                f"customer{o['id']}@example.com", "Demo", f"Customer {o['id']}", "+1 555 0100", "1 Example Street", "US", "",
                o["sku"], o["item"], 1, f"{o['total'] - 4.90:.2f}", o["src"], o["med"], o["camp"], o["term"], o["content"],
                o["stype"], o["dev"], o["page"],
            ])


def run(root: Path, end: str | None, n_days: int, seed: int) -> int:
    from . import cli, config, db

    end_day = date.fromisoformat(end) if end else date.today() - timedelta(days=1)
    days = [(end_day - timedelta(days=n_days - 1 - i)).isoformat() for i in range(n_days)]
    if root.exists():
        marker = root / ".adlab-demo"
        if not marker.exists():
            print(f"Refusing to overwrite {root}: it was not created by `adlab demo`.")
            return 2
        shutil.rmtree(root)
    (root / "config").mkdir(parents=True)
    (root / ".adlab-demo").write_text("Synthetic sandbox created by `python -m adlab demo`. Safe to delete.\n")
    all_sites = sites()

    lines = ["# SYNTHETIC demo buyers - not real accounts.", ""]
    for s in all_sites:
        lines += ["[[buyer]]", f'id = "{s.buyer}"', f'name = "{s.name}"', f'site = "{s.domain}"',
                  f'experience = "{s.experience}"', f"aov_hint = {s.aov}", 'product = "多肽科研冻干制剂与诊所混批"']
        if s.margin:
            lines.append(f"gross_margin_pct = {s.margin}")
        lines.append("")
    (root / "config" / "buyers.toml").write_text("\n".join(lines), encoding="utf-8")
    with (root / "config" / "budgets.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["buyer_id", "campaign", "daily_cap", "effective_from", "note"])
        for s in all_sites:
            if s.cap is not None:
                w.writerow([s.buyer, "*", f"{s.cap:g}", days[0], "demo cap"])

    cfg = config.load(root)
    cli.cmd_init(cfg, None)
    palette = [(30, 88, 168), (24, 132, 112), (186, 118, 34), (88, 62, 148), (44, 110, 140)]
    for s in all_sites:
        ad_rows, orders, beh, _ = simulate(s, days, seed)
        inbox = cfg.inbox / s.buyer
        n = len(days)
        # one backfill export, then a rolling 7-day export for each of the last 3 days (as a buyer would upload)
        first = min(r["di"] for r in ad_rows)
        if n - 4 >= first:
            write_meta_export(inbox / f"01_meta_backfill_to_{days[n - 4]}.csv", s, days, ad_rows, first, n - 4)
        for k, to_i in enumerate(range(n - 3, n), start=2):
            write_meta_export(inbox / f"{k:02d}_meta_last7_{days[to_i]}.csv", s, days, ad_rows, max(first, to_i - 6), to_i)
        write_orders(inbox / "10_orders_all.csv", orders, set(days))
        if s.behaviour:
            with (inbox / "20_ga4_landing_pages.csv").open("w", newline="", encoding="utf-8") as fh:
                fh.write(f"# ----------------------------------------\n# Landing page\n# Start date: {days[-14].replace('-', '')}\n"
                         f"# End date: {days[-1].replace('-', '')}\n# ----------------------------------------\n\n")
                w = csv.writer(fh)
                w.writerow(GA_HEADERS)
                keep = {d.replace("-", "") for d in days[-14:]}
                w.writerows(r for r in beh if r[0] in keep)
        if s.creatives:
            codes = sorted({a.name.split("_")[0] for c in s.campaigns for st in c.adsets for a in st.ads})
            for i, code in enumerate(codes):
                if s.buyer == "b5" and code == "C033":
                    continue  # one creative deliberately left without a file
                _png(inbox / f"{code}_demo.png", palette[(i + int(s.buyer[1:])) % len(palette)], tag=f"{s.buyer}-{code}")
        (inbox / "notes.txt").write_text("今日日志：严守机器学习冷却期，未做计划外人工改动。\n", encoding="utf-8")

    print("\n--- demo: running the daily pipeline on synthetic data ---\n")

    class A:  # the same arguments `python -m adlab daily` would receive
        buyer = None
        date = days[-1]
        no_ingest = False

    code = cli.cmd_daily(config.load(root), A)
    print(f"\nSandbox: {root}\nOpen {root / 'reports' / days[-1] / 'team.md'} first. "
          f"To explore: python -m adlab --home {root} status")
    return code
