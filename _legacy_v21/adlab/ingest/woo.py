"""WooCommerce orders export loader (English & Chinese CSV/XLSX, strict PII scrubbing)."""
from __future__ import annotations

import csv
import secrets
from datetime import datetime
from urllib.parse import urlsplit

from .. import util
from ..i18n import _

STATUS_ALIASES = {
    "pending-payment": "pending",
    "awaiting-payment": "pending",
    "待付款": "pending",
    "等待付款": "pending",
    "canceled": "cancelled",
    "已取消": "cancelled",
    "complete": "completed",
    "已完成": "completed",
    "payment-failed": "failed",
    "fail": "failed",
    "失败": "failed",
    "支付失败": "failed",
    "refund": "refunded",
    "已退款": "refunded",
    "hold": "on-hold",
    "onhold": "on-hold",
    "保留": "on-hold",
    "挂起": "on-hold",
    "in-progress": "processing",
    "处理中": "processing",
}
ARCHIVE_FIELDS = [
    "order_id", "created", "status", "total", "refund", "discount", "shipping", "currency", "payment_method",
    "country", "coupon", "utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "source_type",
    "device", "landing_page", "sku", "item_name", "qty", "line_total",
]


def _salt(cfg) -> str:
    path = cfg.root / "data" / ".salt"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(16), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


def norm_status(v) -> str:
    s = str(v or "").strip().lower()
    if s.startswith("wc-"):
        s = s[3:]
    s = s.replace(" ", "-").replace("_", "-")
    return STATUS_ALIASES.get(s, s)


def norm_country(v) -> str | None:
    s = util.clean_text(v, 60)
    if not s:
        return None
    low = s.lower()
    if low in {"pr", "pri", "puerto rico", "波多黎各"}:
        return "PR"
    if low in {"us", "usa", "united states", "united states of america", "美国", "美国本土"}:
        return "US"
    return s.upper()[:2]


def page_path(v) -> str | None:
    """Landing page without its query string or fragment: those can carry emails and tokens."""
    s = util.clean_text(v, 500)
    if not s:
        return None
    parts = urlsplit(s)
    if parts.scheme and parts.netloc:
        return f"{parts.scheme}://{parts.netloc}{parts.path}"[:300]
    return (parts.path or s.split("?")[0].split("#")[0])[:300]


def load(cfg, con, buyer, path, headers, rows, fmap, res, scrubbed_path) -> None:
    from . import IngestError

    def col(row, fld):
        h = fmap.get(fld)
        return row.get(h, "") if h else ""

    order, conflict = util.infer_date_order(col(r, "created") for r in rows)
    amb = (order + "!") if order else cfg.s("orders", "ambiguous_date_order")
    paid_statuses = set(cfg.s("orders", "paid_statuses"))
    salt = _salt(cfg)
    now = datetime.now().isoformat(timespec="seconds")

    orders: dict[str, dict] = {}
    bad_dates = 0
    for row in rows:
        oid = util.clean_text(col(row, "order_id"), 60).lstrip("#")
        if not oid:
            continue
        o = orders.get(oid)
        if o is None:
            dt = util.parse_datetime(col(row, "created"), amb)
            if dt is None:
                bad_dates += 1
                continue
            status = norm_status(col(row, "status")) or "unknown"
            total = util.num0(col(row, "total"))
            refund = abs(util.num0(col(row, "refund")))
            if status == "refunded" and refund == 0:
                refund = total
            paid = 1 if (status in paid_statuses or status == "refunded") else 0
            email = str(col(row, "email")).strip()
            wa_raw = str(col(row, "whatsapp_lead")).strip().lower()
            wa_lead = 1 if wa_raw in {"1", "yes", "true", "y", "是", "已跟进"} else 0

            def text(fld, limit=120):
                return util.clean_text(col(row, fld), limit) or None

            o = dict(
                order_id=oid,
                date=dt.date().isoformat(),
                created_at=dt.isoformat(timespec="seconds"),
                status=status,
                paid=paid,
                total=total,
                refund=refund,
                net=(total - refund) if paid else 0.0,
                discount=abs(util.num0(col(row, "discount"))),
                shipping=util.num0(col(row, "shipping")),
                currency=(text("currency", 8) or "").upper() or None,
                payment_method=text("payment_method"),
                customer_key=util.hash_email(email, salt) if "@" in email else None,
                country=norm_country(col(row, "country")),
                coupon=text("coupon"),
                utm_source=text("utm_source"),
                utm_medium=text("utm_medium"),
                utm_campaign=text("utm_campaign", 200),
                utm_content=text("utm_content", 200),
                utm_term=text("utm_term", 200),
                source_type=text("source_type"),
                device=(text("device", 40) or "").lower() or None,
                landing_page=page_path(col(row, "landing_page")),
                whatsapp_lead=wa_lead,
                items=[],
            )
            orders[oid] = o
        name = util.clean_text(col(row, "item_name"), 200)
        sku = util.clean_text(col(row, "sku"), 80)
        if name or sku:
            qty = util.parse_num(col(row, "qty"))
            o["items"].append(
                dict(
                    sku=sku or None,
                    name=name or None,
                    qty=qty if qty is not None else 1.0,
                    total=util.parse_num(col(row, "line_total")),
                )
            )

    if not orders:
        if bad_dates:
            raise IngestError(
                _(
                    "None of the {count} order dates could be read (example: '{example}'). "
                    "Export dates as YYYY-MM-DD HH:MM, or set [orders] ambiguous_date_order in config/settings.toml.",
                    count=bad_dates,
                    example=col(rows[0], "created"),
                )
            )
        raise IngestError(_("No orders found in the file."))

    for o in orders.values():
        con.execute(
            "INSERT OR REPLACE INTO orders (buyer_id, order_id, date, created_at, status, paid, total, refund, net, "
            "discount, shipping, currency, payment_method, customer_key, country, coupon, utm_source, utm_medium, "
            "utm_campaign, utm_content, utm_term, source_type, device, landing_page, whatsapp_lead, items, src_file, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                buyer.id, o["order_id"], o["date"], o["created_at"], o["status"], o["paid"], o["total"], o["refund"],
                o["net"], o["discount"], o["shipping"], o["currency"], o["payment_method"], o["customer_key"],
                o["country"], o["coupon"], o["utm_source"], o["utm_medium"], o["utm_campaign"], o["utm_content"],
                o["utm_term"], o["source_type"], o["device"], o["landing_page"], o["whatsapp_lead"],
                sum(i["qty"] or 0 for i in o["items"]), path.name, now,
            ),
        )
        con.execute("DELETE FROM order_items WHERE buyer_id=? AND order_id=?", (buyer.id, o["order_id"]))
        for it in o["items"]:
            con.execute(
                "INSERT INTO order_items (buyer_id, order_id, sku, name, qty, total) VALUES (?,?,?,?,?,?)",
                (buyer.id, o["order_id"], it["sku"], it["name"], it["qty"], it["total"]),
            )

    dates = sorted(o["date"] for o in orders.values())
    res.rows, res.date_min, res.date_max = len(orders), dates[0], dates[-1]
    paid_n = sum(o["paid"] for o in orders.values())
    res.message = _("{orders} orders ({paid} paid)", orders=len(orders), paid=paid_n)

    keep = [(f, fmap[f]) for f in ARCHIVE_FIELDS if f in fmap]
    email_h = fmap.get("email")
    with open(scrubbed_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([h for _f, h in keep] + (["customer_key"] if email_h else []))
        for row in rows:
            out = [
                (page_path(row.get(h, "")) or "") if f == "landing_page" else util.clean_text(row.get(h, ""), 300)
                for f, h in keep
            ]
            if email_h:
                e = str(row.get(email_h, "")).strip()
                out.append(util.hash_email(e, salt) if "@" in e else "")
            w.writerow(out)
    dropped = len(headers) - len(keep)
    if dropped:
        res.message = _(
            "{orders} orders ({paid} paid); {dropped} other column(s), including any personal data, were not kept",
            orders=len(orders),
            paid=paid_n,
            dropped=dropped,
        )

    if conflict:
        res.warnings.append(
            _("Order dates mix day-first and month-first spellings, so some may be read wrongly. Export dates as YYYY-MM-DD.")
        )
    if bad_dates:
        res.warnings.append(_("{count} rows had an unreadable date and were skipped.", count=bad_dates))
    if "status" not in fmap:
        res.warnings.append(_("No order status column: every order is treated as unpaid. Add 'Order Status' to the export."))
    if not any(f in fmap for f in ("utm_source", "utm_content", "utm_campaign")):
        res.warnings.append(
            _(
                "No attribution columns (utm_source / utm_campaign / utm_content). Without them orders cannot be tied "
                "back to ads - add the WooCommerce order-attribution fields to the export (docs/03-naming-and-utm.md)."
            )
        )
    currencies = {o["currency"] for o in orders.values() if o["currency"]}
    if len(currencies) > 1:
        res.warnings.append(
            _("Orders are in several currencies ({currencies}); totals are added as-is.", currencies=_(", ").join(sorted(currencies)))
        )
