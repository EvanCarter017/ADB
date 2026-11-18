"""Aggregations over the central database. Everything here is a plain sum or a ratio of sums.

Ratios are always computed from summed numerators and denominators (never by averaging daily
ratios), and return None when the denominator is zero - a missing number is shown as "–", not 0.
"""
from __future__ import annotations

from . import util
from .i18n import _
from .util import div

SUMS = [
    "spend", "impressions", "reach", "clicks_all", "link_clicks", "outbound_clicks", "lpv",
    "view_content", "atc", "ic", "api", "purchases", "purchase_value",
    "video_3s", "thruplays", "video_p25", "video_p50", "video_p75", "video_p100",
]
_LEVEL_COL = {"account": "'account'", "campaign": "campaign_id", "adset": "adset_id", "ad": "ad_id"}


class Agg:
    """Summed metrics for one entity over one window, with the derived ratios as properties.

    ``missing`` lists metrics whose column was not in any export for the window. Those are unknown,
    not zero: every ratio that needs one returns None, and callers must not judge on them.
    """

    def __init__(self, **kw):
        for f in SUMS:
            setattr(self, f, float(kw.get(f) or 0.0))
        self.missing: set[str] = set(kw.get("missing") or ())
        self.key = kw.get("key")
        self.ad_name = kw.get("ad_name")
        self.adset_id = kw.get("adset_id")
        self.adset_name = kw.get("adset_name")
        self.campaign_id = kw.get("campaign_id")
        self.campaign_name = kw.get("campaign_name")
        self.active_days = int(kw.get("active_days") or 0)
        self.first = kw.get("first")
        self.last = kw.get("last")

    def has(self, *fields: str) -> bool:
        return not (self.missing & set(fields))

    def _ratio(self, num: str, den: str, scale: float = 1.0):
        if not self.has(num, den):
            return None
        return div(getattr(self, num) * scale, getattr(self, den))

    # cost
    @property
    def cpm(self): return self._ratio("spend", "impressions", 1000)
    @property
    def cpc(self): return self._ratio("spend", "link_clicks")
    @property
    def cpa(self): return self._ratio("spend", "purchases")
    @property
    def roas(self): return self._ratio("purchase_value", "spend")
    @property
    def aov(self): return self._ratio("purchase_value", "purchases")
    # funnel
    @property
    def ctr(self): return self._ratio("link_clicks", "impressions")
    @property
    def lpv_rate(self): return self._ratio("lpv", "link_clicks")
    @property
    def atc_rate(self): return self._ratio("atc", "lpv")
    @property
    def ic_rate(self): return self._ratio("ic", "atc")
    @property
    def pur_rate(self): return self._ratio("purchases", "ic")
    @property
    def cvr(self):
        """Purchases per link click: the whole post-click funnel in one number."""
        return self._ratio("purchases", "link_clicks")
    # video
    @property
    def hook_rate(self): return self._ratio("video_3s", "impressions")
    @property
    def hold_rate(self): return self._ratio("thruplays", "video_3s")
    @property
    def is_video(self): return self.video_3s > 0

    def as_dict(self) -> dict:
        out = {f: (None if f in self.missing else getattr(self, f)) for f in SUMS}
        for p in ("cpm", "cpc", "cpa", "roas", "aov", "ctr", "lpv_rate", "atc_rate", "ic_rate", "pur_rate", "cvr",
                  "hook_rate", "hold_rate"):
            out[p] = getattr(self, p)
        out.update(active_days=self.active_days, first=self.first, last=self.last, missing=sorted(self.missing))
        return out


def combine(aggs: list["Agg"]) -> "Agg":
    """Sum several entities into one (used to judge a group of ad sets as a whole)."""
    out = Agg()
    for a in aggs:
        for f in SUMS:
            setattr(out, f, getattr(out, f) + getattr(a, f))
        out.active_days = max(out.active_days, a.active_days)
    if aggs:
        out.missing = set.intersection(*(a.missing for a in aggs))
    return out


def agg(con, buyer_id: str, start: str, end: str, level: str = "account", where: str = "", params: tuple = ()) -> dict[str, Agg]:
    col = _LEVEL_COL[level]
    sums = ", ".join(f"SUM({f}) AS {f}, COUNT({f}) AS n_{f}" for f in SUMS)
    sql = (
        f"SELECT {col} AS key, MAX(ad_name) ad_name, MAX(adset_id) adset_id, MAX(adset_name) adset_name, "
        f"MAX(campaign_id) campaign_id, MAX(campaign_name) campaign_name, {sums}, "
        f"COUNT(DISTINCT CASE WHEN spend > 0 THEN date END) active_days, MIN(date) first, MAX(date) last "
        f"FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ? {where} GROUP BY key"
    )
    out = {}
    for r in con.execute(sql, (buyer_id, start, end, *params)):
        d = dict(r)
        d["missing"] = {f for f in SUMS if not d.pop("n_" + f)}
        out[d["key"]] = Agg(**d)
    return out


def account(con, buyer_id: str, start: str, end: str) -> Agg:
    return agg(con, buyer_id, start, end, "account").get("account") or Agg(key="account")


def daily(con, buyer_id: str, start: str, end: str, level: str = "account", entity_id: str | None = None) -> list[dict]:
    """One dict per calendar day in [start, end], zero-filled, for the account or one entity."""
    where, params = "", ()
    if level != "account":
        where, params = f"AND {_LEVEL_COL[level]}=?", (entity_id,)
    sums = ", ".join(f"SUM({f}) AS {f}" for f in SUMS)
    rows = {r["date"]: dict(r) for r in con.execute(
        f"SELECT date, {sums} FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ? {where} GROUP BY date",
        (buyer_id, start, end, *params))}
    out = []
    for day in util.daterange(start, end):
        base = {f: 0.0 for f in SUMS}
        base.update({k: (v or 0.0) for k, v in rows.get(day, {}).items() if k != "date"})
        base["date"] = day
        out.append(base)
    return out


def data_span(con, buyer_id: str) -> tuple[str | None, str | None]:
    r = con.execute("SELECT MIN(date) a, MAX(date) b FROM ad_daily WHERE buyer_id=?", (buyer_id,)).fetchone()
    return r["a"], r["b"]


def first_seen(con, buyer_id: str, level: str) -> dict[str, str]:
    col = _LEVEL_COL[level]
    return {r["k"]: r["d"] for r in con.execute(
        f"SELECT {col} k, MIN(date) d FROM ad_daily WHERE buyer_id=? AND spend > 0 GROUP BY k", (buyer_id,))}


def latest_attrs(con, buyer_id: str, level: str, as_of: str) -> dict[str, dict]:
    """Most recent settings snapshot per entity, not later than ``as_of``."""
    rows = con.execute(
        "SELECT e.* FROM entity_attrs e JOIN (SELECT entity_id, MAX(date) d FROM entity_attrs "
        "WHERE buyer_id=? AND level=? AND date<=? GROUP BY entity_id) m ON m.entity_id=e.entity_id AND m.d=e.date "
        "WHERE e.buyer_id=? AND e.level=?", (buyer_id, level, as_of, buyer_id, level))
    return {r["entity_id"]: dict(r) for r in rows}


def last_significant_edit(con, buyer_id: str, as_of: str) -> dict[str, str]:
    """Ad set id -> date of the last edit after which the ad set should be left alone.

    Reported by Meta ('Last significant edit') or inferred from uploads. Every budget change counts,
    including a small one: the planner's own 20% raise must start the waiting period too, otherwise
    following the plan daily would compound the raises.
    """
    out: dict[str, str] = {}
    for ent, a in latest_attrs(con, buyer_id, "adset", as_of).items():
        if a.get("last_edit") and a["last_edit"] <= as_of:
            out[ent] = a["last_edit"]
    for r in con.execute(
        "SELECT entity_id, MAX(date) d FROM changes WHERE buyer_id=? AND level='adset' AND date<=? "
        "AND (change_type IN ('budget_big','budget_small','resumed','new_adset') OR change_type LIKE 'new_ad:%') "
        "GROUP BY entity_id",
        (buyer_id, as_of)):
        if r["entity_id"] not in out or r["d"] > out[r["entity_id"]]:
            out[r["entity_id"]] = r["d"]
    return out


# ---- orders (the store's own truth) ----------------------------------------

def orders(con, buyer_id: str, start: str, end: str, failed_statuses: list[str]) -> dict:
    r = con.execute(
        "SELECT COUNT(*) attempts, SUM(paid) paid, SUM(CASE WHEN paid=1 THEN total ELSE 0 END) gross, "
        "SUM(net) net, SUM(CASE WHEN paid=1 THEN refund ELSE 0 END) refunds, "
        "SUM(CASE WHEN paid=1 AND refund>0 THEN 1 ELSE 0 END) refunded_orders, "
        "SUM(CASE WHEN paid=1 AND channel='meta_paid' THEN 1 ELSE 0 END) meta_orders, "
        "SUM(CASE WHEN paid=1 AND channel='meta_paid' THEN net ELSE 0 END) meta_net, "
        "SUM(CASE WHEN paid=1 AND channel='meta_paid' AND ad_id IS NOT NULL THEN 1 ELSE 0 END) meta_with_ad, "
        "SUM(CASE WHEN paid=1 AND channel IS NOT NULL AND channel<>'unknown' THEN 1 ELSE 0 END) attributed, "
        "COUNT(DISTINCT date) days "
        "FROM orders WHERE buyer_id=? AND date BETWEEN ? AND ?", (buyer_id, start, end)).fetchone()
    out = {k: (r[k] or 0) for k in r.keys()}
    if failed_statuses:
        q = ",".join("?" * len(failed_statuses))
        out["failed"] = con.execute(
            f"SELECT COUNT(*) n FROM orders WHERE buyer_id=? AND date BETWEEN ? AND ? AND status IN ({q})",
            (buyer_id, start, end, *failed_statuses)).fetchone()["n"]
    else:
        out["failed"] = 0
    out["aov"] = div(out["gross"], out["paid"])
    out["refund_rate"] = div(out["refunds"], out["gross"])
    out["fail_rate"] = div(out["failed"], out["failed"] + out["paid"])
    return out


def orders_daily(con, buyer_id: str, start: str, end: str) -> dict[str, dict]:
    return {r["date"]: {"orders": r["n"] or 0, "net": r["net"] or 0.0} for r in con.execute(
        "SELECT date, SUM(paid) n, SUM(net) net FROM orders WHERE buyer_id=? AND date BETWEEN ? AND ? GROUP BY date",
        (buyer_id, start, end))}


def orders_by(con, buyer_id: str, start: str, end: str, col: str) -> dict[str, dict]:
    assert col in ("ad_id", "adset_id", "campaign_id")
    return {r["k"]: {"orders": r["n"] or 0, "net": r["net"] or 0.0} for r in con.execute(
        f"SELECT {col} k, SUM(paid) n, SUM(net) net FROM orders WHERE buyer_id=? AND date BETWEEN ? AND ? "
        f"AND {col} IS NOT NULL GROUP BY k", (buyer_id, start, end))}


def has_orders(con, buyer_id: str) -> bool:
    return con.execute("SELECT 1 FROM orders WHERE buyer_id=? LIMIT 1", (buyer_id,)).fetchone() is not None


def orders_span(con, buyer_id: str) -> tuple[str | None, str | None]:
    r = con.execute("SELECT MIN(date) a, MAX(date) b FROM orders WHERE buyer_id=?", (buyer_id,)).fetchone()
    return r["a"], r["b"]


def orders_coverage(con, buyer_id: str) -> tuple[str | None, str | None]:
    """(first day, last day) that the uploaded order exports cover.

    The last ORDER date understates coverage when the store had no orders on the newest days. An export
    loaded within 7 days of its newest order is taken to run up to the day before it was loaded, so those
    empty days count as zero orders rather than as "no data". An old backfill covers only what it contains.
    """
    first, last = orders_span(con, buyer_id)
    if not first:
        return None, None
    cover = last
    for r in con.execute(
            "SELECT date_max, ingested_at FROM files WHERE buyer_id=? AND kind='woo' AND status IN ('ok','warn') "
            "AND date_max IS NOT NULL", (buyer_id,)):
        loaded = r["ingested_at"][:10]
        if 0 <= util.days_between(r["date_max"], loaded) <= 7:
            cover = max(cover, util.shift(loaded, -1))
    return first, cover


# ---- unit economics -----------------------------------------------------------

def economics(cfg, con, buyer, as_of: str) -> dict:
    """Breakeven and target numbers for a site, and where each input came from."""
    margin = cfg.margin(buyer)
    margin_assumed = not buyer.gross_margin_pct
    start = util.shift(as_of, -13)
    o = orders(con, buyer.id, start, as_of, [])
    a = account(con, buyer.id, start, as_of)
    # `src` says in words where the order value came from; it is read, never tested
    if o["paid"] >= 10:
        aov, src = o["aov"], _("store orders, last 14 days")
    elif a.purchases >= 10 and a.aov:
        aov, src = a.aov, _("Meta-reported purchases, last 14 days")
    elif buyer.aov_hint:
        aov, src = float(buyer.aov_hint), _("aov_hint in config/buyers.toml (too few orders so far)")
    elif o["paid"] > 0:
        aov, src = o["aov"], _("only {orders:.0f} store orders so far", orders=o["paid"])
    else:
        aov, src = None, _("unknown")
    be_roas = 1.0 / margin
    target_roas = float(buyer.target_roas) if buyer.target_roas else be_roas * float(cfg.s("economics", "target_buffer"))
    return {
        "margin": margin, "margin_assumed": margin_assumed, "aov": aov, "aov_source": src,
        "be_roas": be_roas, "target_roas": target_roas,
        "be_cpa": aov * margin if aov else None,
        "target_cpa": aov / target_roas if aov else None,
    }
