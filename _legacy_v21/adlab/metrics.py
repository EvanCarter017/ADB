"""Aggregations, POAS net-profit accounting, US/PR regional splits, and checkout circuit breaker."""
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
    """Summed metrics for one entity over one window, with derived ratios as properties."""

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
        self.avg_freq = kw.get("avg_freq")

    def has(self, *fields: str) -> bool:
        return not (self.missing & set(fields))

    def _ratio(self, num: str, den: str, scale: float = 1.0):
        if not self.has(num, den):
            return None
        return div(getattr(self, num) * scale, getattr(self, den))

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
    @property
    def freq(self):
        if self.has("impressions", "reach") and self.reach > 0:
            return div(self.impressions, self.reach)
        return self.avg_freq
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
    def cvr(self): return self._ratio("purchases", "link_clicks")
    @property
    def hook_rate(self): return self._ratio("video_3s", "impressions")
    @property
    def hold_rate(self): return self._ratio("thruplays", "video_3s")
    @property
    def is_video(self): return self.video_3s > 0

    def as_dict(self) -> dict:
        out = {f: (None if f in self.missing else getattr(self, f)) for f in SUMS}
        for p in ("cpm", "cpc", "cpa", "roas", "aov", "freq", "ctr", "lpv_rate", "atc_rate", "ic_rate", "pur_rate", "cvr", "hook_rate", "hold_rate"):
            out[p] = getattr(self, p)
        out.update(active_days=self.active_days, first=self.first, last=self.last, missing=sorted(self.missing))
        return out


def combine(aggs: list["Agg"]) -> "Agg":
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
        f"MAX(campaign_id) campaign_id, MAX(campaign_name) campaign_name, {sums}, AVG(frequency) AS avg_freq, "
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
    where, params = "", ()
    if level != "account":
        where, params = f"AND {_LEVEL_COL[level]}=?", (entity_id,)
    sums = ", ".join(f"SUM({f}) AS {f}" for f in SUMS)
    rows = {
        r["date"]: dict(r)
        for r in con.execute(
            f"SELECT date, {sums} FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ? {where} GROUP BY date",
            (buyer_id, start, end, *params),
        )
    }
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
    return {
        r["k"]: r["d"]
        for r in con.execute(
            f"SELECT {col} k, MIN(date) d FROM ad_daily WHERE buyer_id=? AND spend > 0 GROUP BY k", (buyer_id,)
        )
    }


def latest_attrs(con, buyer_id: str, level: str, as_of: str) -> dict[str, dict]:
    rows = con.execute(
        "SELECT e.* FROM entity_attrs e JOIN (SELECT entity_id, MAX(date) d FROM entity_attrs "
        "WHERE buyer_id=? AND level=? AND date<=? GROUP BY entity_id) m ON m.entity_id=e.entity_id AND m.d=e.date "
        "WHERE e.buyer_id=? AND e.level=?",
        (buyer_id, level, as_of, buyer_id, level),
    )
    return {r["entity_id"]: dict(r) for r in rows}


def last_significant_edit(con, buyer_id: str, as_of: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for ent, a in latest_attrs(con, buyer_id, "adset", as_of).items():
        if a.get("last_edit") and a["last_edit"] <= as_of:
            out[ent] = a["last_edit"]
    for r in con.execute(
        "SELECT entity_id, MAX(date) d FROM changes WHERE buyer_id=? AND level='adset' AND date<=? "
        "AND (change_type IN ('budget_big','budget_small','resumed','new_adset') OR change_type LIKE 'new_ad:%') "
        "GROUP BY entity_id",
        (buyer_id, as_of),
    ):
        if r["entity_id"] not in out or r["d"] > out[r["entity_id"]]:
            out[r["entity_id"]] = r["d"]
    return out


# ---- orders & Peptides POAS / B2B / US-PR regional analytics -------------------

def orders(con, buyer_id: str, start: str, end: str, failed_statuses: list[str], vip_threshold: float = 600.0) -> dict:
    r = con.execute(
        "SELECT COUNT(*) attempts, SUM(paid) paid, SUM(CASE WHEN paid=1 THEN total ELSE 0 END) gross, "
        "SUM(net) net, SUM(CASE WHEN paid=1 THEN refund ELSE 0 END) refunds, "
        "SUM(CASE WHEN paid=1 AND refund>0 THEN 1 ELSE 0 END) refunded_orders, "
        "SUM(CASE WHEN paid=1 AND channel='meta_paid' THEN 1 ELSE 0 END) meta_orders, "
        "SUM(CASE WHEN paid=1 AND channel='meta_paid' THEN net ELSE 0 END) meta_net, "
        "SUM(CASE WHEN paid=1 AND channel='meta_paid' AND ad_id IS NOT NULL THEN 1 ELSE 0 END) meta_with_ad, "
        "SUM(CASE WHEN paid=1 AND channel IS NOT NULL AND channel<>'unknown' THEN 1 ELSE 0 END) attributed, "
        "SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) pending, "
        "SUM(CASE WHEN paid=1 AND total>=? THEN 1 ELSE 0 END) vip_orders, "
        "SUM(CASE WHEN paid=1 AND total>=? THEN net ELSE 0 END) vip_net, "
        "SUM(CASE WHEN whatsapp_lead=1 THEN 1 ELSE 0 END) whatsapp_leads, "
        "COUNT(DISTINCT date) days "
        "FROM orders WHERE buyer_id=? AND date BETWEEN ? AND ?",
        (vip_threshold, vip_threshold, buyer_id, start, end),
    ).fetchone()
    out = {k: (r[k] or 0) for k in r.keys()}
    if failed_statuses:
        q = ",".join("?" * len(failed_statuses))
        out["failed"] = con.execute(
            f"SELECT COUNT(*) n FROM orders WHERE buyer_id=? AND date BETWEEN ? AND ? AND status IN ({q})",
            (buyer_id, start, end, *failed_statuses),
        ).fetchone()["n"]
    else:
        out["failed"] = 0
    out["aov"] = div(out["gross"], out["paid"])
    out["refund_rate"] = div(out["refunds"], out["gross"])
    out["fail_rate"] = div(out["failed"], out["failed"] + out["paid"])
    out["vip_share"] = div(out["vip_net"], out["net"])
    return out


def peptides_profit_summary(cfg, con, buyer, start: str, end: str) -> dict:
    """Compute SKU-level COGS, high-risk gateway deductions (7.5% + 10% + 2.5%), POAS, VIP B2B, and US vs PR split."""
    vip_thr = float(cfg.domain.get("vip_order_threshold_usd") or cfg.settings["economics"].get("vip_order_threshold", 600.0))
    ded = cfg.domain.get("payment_risk_deductions") or {}
    gw_fee_pct = float(ded.get("gateway_fee_pct", cfg.settings["economics"].get("gateway_fee_pct", 0.075)))
    reserve_pct = float(ded.get("rolling_reserve_pct", cfg.settings["economics"].get("rolling_reserve_pct", 0.10)))
    cb_pct = float(ded.get("chargeback_buffer_pct", cfg.settings["economics"].get("chargeback_buffer_pct", 0.025)))

    sku_map = cfg.sku_map()
    a = account(con, buyer.id, start, end)
    o = orders(con, buyer.id, start, end, cfg.s("orders", "failed_statuses"), vip_threshold=vip_thr)

    # Calculate SKU-level COGS + domestic shipping on paid orders
    item_rows = con.execute(
        "SELECT oi.sku, oi.name, SUM(oi.qty) qty, SUM(oi.total) rev, COUNT(DISTINCT o.order_id) ord_cnt "
        "FROM order_items oi JOIN orders o ON o.buyer_id=oi.buyer_id AND o.order_id=oi.order_id "
        "WHERE o.buyer_id=? AND o.date BETWEEN ? AND ? AND o.paid=1 AND o.net>0 "
        "GROUP BY oi.sku, oi.name",
        (buyer.id, start, end),
    ).fetchall()

    sku_sales: list[dict] = []
    item_cogs_total = 0.0
    covered_rev = 0.0
    for ir in item_rows:
        sku_code = (ir["sku"] or "").upper()
        qty = float(ir["qty"] or 0.0)
        rev = float(ir["rev"] or 0.0)
        spec = sku_map.get(sku_code)
        if spec:
            unit_cost = float(spec.get("cogs_usd", 0.0)) + float(spec.get("us_fulfillment_usd", 0.0))
            cost = qty * unit_cost
            covered_rev += rev
            item_cogs_total += cost
            net_contrib = rev * (1.0 - gw_fee_pct - cb_pct) - cost
            sku_sales.append(
                {
                    "sku": sku_code,
                    "name": spec.get("name") or ir["name"] or sku_code,
                    "tier_tag": spec.get("tier_tag", ""),
                    "qty": qty,
                    "revenue": round(rev, 2),
                    "cogs": round(cost, 2),
                    "net_profit": round(net_contrib, 2),
                }
            )
        elif rev > 0:
            fallback_cost_ratio = max(0.10, 1.0 - cfg.margin(buyer) - gw_fee_pct - cb_pct)
            cost = rev * fallback_cost_ratio
            covered_rev += rev
            item_cogs_total += cost
            sku_sales.append(
                {
                    "sku": sku_code or "CUSTOM",
                    "name": ir["name"] or sku_code or "Custom Kit",
                    "tier_tag": "常规组合",
                    "qty": qty,
                    "revenue": round(rev, 2),
                    "cogs": round(cost, 2),
                    "net_profit": round(rev * (1.0 - gw_fee_pct - cb_pct) - cost, 2),
                }
            )

    net_rev = float(o["net"] or 0.0)
    uncovered_rev = max(0.0, net_rev - covered_rev)
    if uncovered_rev > 0:
        fallback_cost_ratio = max(0.10, 1.0 - cfg.margin(buyer) - gw_fee_pct - cb_pct)
        item_cogs_total += uncovered_rev * fallback_cost_ratio

    gateway_fee = net_rev * gw_fee_pct
    chargeback_buf = net_rev * cb_pct
    rolling_reserve = net_rev * reserve_pct
    net_profit = net_rev - item_cogs_total - gateway_fee - chargeback_buf
    cash_after_reserve = net_profit - rolling_reserve

    sku_sales.sort(key=lambda x: -x["net_profit"])

    # Regional US vs PR (Puerto Rico) breakdown
    ad_reg_rows = con.execute(
        "SELECT COALESCE(country, 'US') reg, SUM(spend) spend, SUM(impressions) impr, SUM(link_clicks) clicks, "
        "SUM(purchases) pur, SUM(purchase_value) val "
        "FROM ad_daily WHERE buyer_id=? AND date BETWEEN ? AND ? GROUP BY COALESCE(country, 'US')",
        (buyer.id, start, end),
    ).fetchall()
    ord_reg_rows = con.execute(
        "SELECT COALESCE(country, 'US') reg, SUM(paid) paid, SUM(net) net, "
        "SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) pending, "
        "SUM(CASE WHEN paid=1 AND total>=? THEN 1 ELSE 0 END) vip "
        "FROM orders WHERE buyer_id=? AND date BETWEEN ? AND ? GROUP BY COALESCE(country, 'US')",
        (vip_thr, buyer.id, start, end),
    ).fetchall()

    regions: dict[str, dict] = {}
    for rr in ad_reg_rows:
        reg = rr["reg"] if rr["reg"] in ("US", "PR") else "OTHER"
        b = regions.setdefault(reg, {"region": reg, "spend": 0.0, "impressions": 0.0, "clicks": 0.0, "paid": 0, "net": 0.0, "pending": 0, "vip": 0})
        b["spend"] += float(rr["spend"] or 0.0)
        b["impressions"] += float(rr["impr"] or 0.0)
        b["clicks"] += float(rr["clicks"] or 0.0)
    for orow in ord_reg_rows:
        reg = orow["reg"] if orow["reg"] in ("US", "PR") else "OTHER"
        b = regions.setdefault(reg, {"region": reg, "spend": 0.0, "impressions": 0.0, "clicks": 0.0, "paid": 0, "net": 0.0, "pending": 0, "vip": 0})
        b["paid"] += int(orow["paid"] or 0)
        b["net"] += float(orow["net"] or 0.0)
        b["pending"] += int(orow["pending"] or 0)
        b["vip"] += int(orow["vip"] or 0)

    for reg, b in regions.items():
        b["cpm"] = div(b["spend"] * 1000.0, b["impressions"])
        b["aov"] = div(b["net"], b["paid"])
        est_reg_profit = b["net"] * cfg.margin(buyer)
        b["poas"] = div(est_reg_profit, b["spend"]) if b["spend"] > 0 else None

    return {
        "net_revenue": round(net_rev, 2),
        "cogs_and_shipping": round(item_cogs_total, 2),
        "gateway_fee": round(gateway_fee, 2),
        "chargeback_buffer": round(chargeback_buf, 2),
        "rolling_reserve": round(rolling_reserve, 2),
        "net_profit": round(net_profit, 2),
        "cash_after_reserve": round(cash_after_reserve, 2),
        "poas": div(net_profit, a.spend) if a.spend > 0 and has_orders(con, buyer.id) else None,
        "cash_poas": div(cash_after_reserve, a.spend) if a.spend > 0 and has_orders(con, buyer.id) else None,
        "vip_threshold": vip_thr,
        "vip_label": cfg.domain.get("vip_order_label", "B2B 批发/诊所大客户 ($600+)"),
        "vip_orders": int(o["vip_orders"]),
        "vip_net": round(float(o["vip_net"]), 2),
        "vip_share": o["vip_share"],
        "pending_orders": int(o["pending"]),
        "failed_orders": int(o["failed"]),
        "whatsapp_leads": int(o["whatsapp_leads"]),
        "sku_sales": sku_sales,
        "regions": regions,
    }


def checkout_breaker(cfg, con, buyer_id: str, as_of: str) -> dict:
    """Detect 3rd/4th-party payment gateway collapse (normal IC, surging WooCommerce Pending/Failed)."""
    w7 = util.shift(as_of, -6)
    a7 = account(con, buyer_id, w7, as_of)
    min_att = int(cfg.settings["orders"].get("checkout_breaker_min_attempts", 5))
    fail_thr = float(cfg.settings["orders"].get("checkout_breaker_fail_rate", 0.35))

    if not has_orders(con, buyer_id):
        return {"active": False, "pending": 0, "failed": 0, "paid": 0, "fail_rate": None, "ic": a7.ic}

    o7 = orders(con, buyer_id, w7, as_of, cfg.s("orders", "failed_statuses"))
    attempts = int(o7["paid"] + o7["failed"])
    fail_rate = o7["fail_rate"] or 0.0
    pending = int(o7["pending"])
    failed = int(o7["failed"])
    paid = int(o7["paid"])

    active = False
    if attempts >= min_att and fail_rate >= fail_thr and failed >= 3 and (pending >= 2 or a7.ic >= 5):
        active = True
    elif a7.ic >= 6 and paid == 0 and failed >= 2:
        active = True

    return {
        "active": active,
        "pending": pending,
        "failed": failed,
        "paid": paid,
        "attempts": attempts,
        "fail_rate": o7["fail_rate"],
        "ic": a7.ic,
        "whatsapp_leads": int(o7.get("whatsapp_leads", 0)),
    }


def orders_daily(con, buyer_id: str, start: str, end: str) -> dict[str, dict]:
    return {
        r["date"]: {"orders": r["n"] or 0, "net": r["net"] or 0.0}
        for r in con.execute(
            "SELECT date, SUM(paid) n, SUM(net) net FROM orders WHERE buyer_id=? AND date BETWEEN ? AND ? GROUP BY date",
            (buyer_id, start, end),
        )
    }


def orders_by(con, buyer_id: str, start: str, end: str, col: str) -> dict[str, dict]:
    assert col in ("ad_id", "adset_id", "campaign_id")
    return {
        r["k"]: {"orders": r["n"] or 0, "net": r["net"] or 0.0}
        for r in con.execute(
            f"SELECT {col} k, SUM(paid) n, SUM(net) net FROM orders WHERE buyer_id=? AND date BETWEEN ? AND ? "
            f"AND {col} IS NOT NULL GROUP BY k",
            (buyer_id, start, end),
        )
    }


def has_orders(con, buyer_id: str) -> bool:
    return con.execute("SELECT 1 FROM orders WHERE buyer_id=? LIMIT 1", (buyer_id,)).fetchone() is not None


def orders_span(con, buyer_id: str) -> tuple[str | None, str | None]:
    r = con.execute("SELECT MIN(date) a, MAX(date) b FROM orders WHERE buyer_id=?", (buyer_id,)).fetchone()
    return r["a"], r["b"]


def orders_coverage(con, buyer_id: str) -> tuple[str | None, str | None]:
    first, last = orders_span(con, buyer_id)
    if not first:
        return None, None
    cover = last
    for r in con.execute(
        "SELECT date_max, ingested_at FROM files WHERE buyer_id=? AND kind='woo' AND status IN ('ok','warn') "
        "AND date_max IS NOT NULL",
        (buyer_id,),
    ):
        loaded = r["ingested_at"][:10]
        if 0 <= util.days_between(r["date_max"], loaded) <= 7:
            cover = max(cover, util.shift(loaded, -1))
    return first, cover


def economics(cfg, con, buyer, as_of: str) -> dict:
    """Breakeven and target numbers for a site, incorporating Peptides high-risk gateway margins."""
    margin = cfg.margin(buyer)
    margin_assumed = not buyer.gross_margin_pct
    start = util.shift(as_of, -13)
    o = orders(con, buyer.id, start, as_of, [])
    a = account(con, buyer.id, start, as_of)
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
        "margin": margin,
        "margin_assumed": margin_assumed,
        "aov": aov,
        "aov_source": src,
        "be_roas": be_roas,
        "target_roas": target_roas,
        "be_cpa": aov * margin if aov else None,
        "target_cpa": aov / target_roas if aov else None,
    }
