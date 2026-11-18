"""Meta Ads Manager / Ads Reporting export loader (ad level, daily breakdown)."""
from __future__ import annotations

import re
from datetime import datetime

from .. import util
from ..i18n import N_, _
from ..naming import parse_ad_name
from . import post

SUM_FIELDS = [
    "spend", "impressions", "reach", "clicks_all", "link_clicks", "outbound_clicks", "lpv",
    "view_content", "atc", "ic", "api", "purchases", "purchase_value",
    "video_3s", "thruplays", "video_p25", "video_p50", "video_p75", "video_p100",
]
# field -> the column as Ads Manager labels it. The label is only ever shown to the buyer (in the hint about
# missing columns), so it is worded in their language; what is read from a file is decided by the field
# and its aliases in config/columns.toml, never by this label.
RECOMMENDED = {
    "link_clicks": N_("Link clicks"),
    "lpv": N_("Landing page views"),
    "atc": N_("Adds to cart"),
    "ic": N_("Checkouts initiated"),
    "purchases": N_("Purchases"),
    "purchase_value": N_("Purchases conversion value"),
    "adset_delivery": N_("Ad set delivery"),
    "adset_budget": N_("Ad set budget"),
}
_SCI = re.compile(r"^\d(\.\d+)?[eE]\+?\d+$")


def clean_id(v) -> str:
    s = str(v or "").strip()
    s = s.strip("'\"")
    if s.startswith('="') and s.endswith('"'):
        s = s[2:-1]
    for prefix in ("ad:", "adset:", "campaign:", "act_"):
        if s.lower().startswith(prefix):
            s = s[len(prefix):]
    if re.fullmatch(r"\d+\.0", s):
        s = s[:-2]
    return s


def norm_delivery(v) -> str | None:
    s = str(v or "").strip().lower().replace("_", " ")
    if not s or s == "-":
        return None
    if "learning limited" in s:
        return "learning_limited"
    if "learning" in s:
        return "learning"
    if any(k in s for k in ("inactive", "paused", " off", "archived", "deleted")) or s == "off":
        return "paused"
    if "not delivering" in s:
        return "not_delivering"
    if "reject" in s or "disapproved" in s:
        return "rejected"
    if "review" in s or "pending" in s or "processing" in s or "preparing" in s:
        return "in_review"
    if "completed" in s:
        return "completed"
    if "error" in s or "issue" in s:
        return "error"
    if "active" in s:
        return "active"
    return s[:30]


def _budget(value, type_value) -> tuple[float | None, str | None]:
    raw = str(value or "").strip().lower()
    typ = str(type_value or "").strip().lower()
    if "campaign" in raw or "campaign" in typ:
        return None, "campaign"  # ad set funded by a campaign budget (CBO / Advantage campaign budget)
    if "ad set" in raw or "adset" in raw or "ad set" in typ:
        return None, "adset"  # campaign whose budgets live on its ad sets (ABO)
    amount = util.parse_num(value)
    if "lifetime" in typ or "lifetime" in raw:
        return amount, "lifetime"
    if amount is None:
        return None, None
    return amount, "daily"


def _seconds(v) -> float | None:
    s = str(v or "").strip()
    if ":" in s:
        try:
            parts = [float(p) for p in s.split(":")]
        except ValueError:
            return None
        sec = 0.0
        for p in parts:
            sec = sec * 60 + p
        return sec
    return util.parse_num(s)


def load(cfg, con, buyer, path, headers, rows, fmap, res) -> None:
    from . import IngestError

    def col(row, fld):
        h = fmap.get(fld)
        return row.get(h, "") if h else ""

    if "ad_id" in fmap:
        level = "ad"
    elif "adset_id" in fmap:
        level = "adset"
    elif "campaign_id" in fmap:
        level = "campaign"
    else:
        raise IngestError(_(
            "This looks like a Meta Ads export but it has no ID columns. In Ads Manager open "
            "Columns → Customize columns and tick 'Campaign ID', 'Ad set ID' and 'Ad ID', then export again. "
            "(Names change, IDs do not - they are how days are stitched together.)"
        ))
    if level == "ad":
        missing = [n for f, n in (("adset_id", _("Ad set ID")), ("campaign_id", _("Campaign ID"))) if f not in fmap]
        if missing:
            raise IngestError(_("The ad-level export is missing: {columns}. Add the column(s) and export again.",
                                columns=_(", ").join(missing)))
    if "date" not in fmap and not ("date_start" in fmap and "date_end" in fmap):
        raise IngestError(_(
            "There is no date column. In Ads Manager choose Breakdown → Time → Day before exporting, "
            "so every row is one ad on one day."
        ))

    now = datetime.now().isoformat(timespec="seconds")
    stale_rows = 0
    id_field = {"ad": "ad_id", "adset": "adset_id", "campaign": "campaign_id"}[level]
    merged: dict[tuple[str, str], dict] = {}
    skipped_summary = 0
    multi_day_rows = 0
    for row in rows:
        ent = clean_id(col(row, id_field))
        if not ent:
            skipped_summary += 1  # totals row
            continue
        if _SCI.match(ent):
            raise IngestError(_(
                "IDs are damaged (found '{id}'). This happens when the export is opened and re-saved in Excel, "
                "which turns long IDs into scientific notation. Upload the file exactly as downloaded.", id=ent
            ))
        if "date" in fmap:
            day = util.parse_date(col(row, "date"))
        else:
            start, end = util.parse_date(col(row, "date_start")), util.parse_date(col(row, "date_end"))
            if start and end and start != end:
                multi_day_rows += 1
                continue
            day = start
        if not day:
            continue
        key = (day, ent)
        rec = merged.get(key)
        if rec is None:
            rec = {f: 0.0 for f in SUM_FIELDS}
            rec.update(
                date=day,
                ad_id=clean_id(col(row, "ad_id")), ad_name=util.clean_text(col(row, "ad_name")),
                adset_id=clean_id(col(row, "adset_id")), adset_name=util.clean_text(col(row, "adset_name")),
                campaign_id=clean_id(col(row, "campaign_id")), campaign_name=util.clean_text(col(row, "campaign_name")),
                video_avg_sec=_seconds(col(row, "video_avg_sec")),
                quality_rank=str(col(row, "quality_rank")).strip() or None,
                engagement_rank=str(col(row, "engagement_rank")).strip() or None,
                conversion_rank=str(col(row, "conversion_rank")).strip() or None,
                _row=row, _dups=0,
            )
            merged[key] = rec
        else:
            rec["_dups"] += 1
        for f in SUM_FIELDS:
            rec[f] += util.num0(col(row, f))

    if multi_day_rows and not merged:
        raise IngestError(_(
            "Each row covers several days (Reporting starts ≠ Reporting ends). "
            "Choose Breakdown → Time → Day before exporting so the system sees one row per ad per day."
        ))
    if not merged:
        raise IngestError(_("No usable rows: every row was missing an ID or a date."))

    dates = sorted({k[0] for k in merged})
    res.date_min, res.date_max = dates[0], dates[-1]
    res.rows = len(merged)

    # ---- ad_daily (ad level only: ad rows sum up to every other level) ----
    if level == "ad":
        # A metric whose column was not in the export is stored as NULL ("not provided"), never as 0,
        # so tracking checks can tell "the event never fired" from "the column was not exported".
        def val(rec, f):
            return rec[f] if f in fmap else None

        cols = ["buyer_id", "date", "ad_id", "ad_name", "adset_id", "adset_name", "campaign_id", "campaign_name",
                *SUM_FIELDS, "frequency", "video_avg_sec", "quality_rank", "engagement_rank", "conversion_rank",
                "src_file", "src_through", "updated_at"]
        updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c not in ("buyer_id", "date", "ad_id"))
        # Meta restates recent days, so the export that reaches furthest forward knows best. A row is
        # replaced only by an export whose newest day is the same or later than the one it came from;
        # files can therefore be dropped in any order.
        sql = (f"INSERT INTO ad_daily ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))}) "
               f"ON CONFLICT (buyer_id, date, ad_id) DO UPDATE SET {updates} "
               "WHERE ad_daily.src_through IS NULL OR excluded.src_through >= ad_daily.src_through")
        for rec in merged.values():
            freq = util.div(rec["impressions"], rec["reach"]) if "reach" in fmap else None
            cur = con.execute(sql, (
                buyer.id, rec["date"], rec["ad_id"], rec["ad_name"], rec["adset_id"], rec["adset_name"],
                rec["campaign_id"], rec["campaign_name"], *[val(rec, f) for f in SUM_FIELDS], freq,
                rec["video_avg_sec"], rec["quality_rank"], rec["engagement_rank"], rec["conversion_rank"],
                path.name, res.date_max, now))
            if cur.rowcount == 0:
                stale_rows += 1

    # ---- settings snapshot (budget / delivery / learning) ----
    # Meta prints the CURRENT budget and delivery status on every row of an export, whatever day the
    # row is about. So settings are stored once per upload, dated at the newest day in the file;
    # the history of budgets and statuses comes from comparing one upload with the next.
    snapshot_day = res.date_max
    # An export of OLD days loaded after newer ones still shows today's settings, so it says nothing
    # about what the settings were back then: it must not create or rewrite an old snapshot.
    newest_on_file = con.execute("SELECT MAX(date) d FROM entity_attrs WHERE buyer_id=?", (buyer.id,)).fetchone()["d"]
    write_settings = not (newest_on_file and newest_on_file > snapshot_day)
    significant = float(cfg.s("learning", "significant_budget_change"))

    def put_attr(lvl, ent_id, name, delivery=None, budget=None, budget_type=None, bid=None,
                 objective=None, attribution=None, last_edit=None):
        if not ent_id or not write_settings:
            return
        before = con.execute(
            "SELECT delivery, budget, budget_type FROM entity_attrs WHERE buyer_id=? AND date=? AND level=? AND entity_id=?",
            (buyer.id, snapshot_day, lvl, ent_id)).fetchone()
        if before is not None and lvl in ("campaign", "adset"):
            # a second upload on the same day with different settings: keep the change, then the new value
            post.compare_settings(con, buyer.id, snapshot_day, lvl, ent_id, name, dict(before),
                                  {"delivery": delivery, "budget": budget, "budget_type": budget_type}, significant)
        con.execute(
            "INSERT INTO entity_attrs (buyer_id, date, level, entity_id, name, delivery, budget, budget_type, "
            "bid_strategy, objective, attribution, last_edit) VALUES (?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT (buyer_id, date, level, entity_id) DO UPDATE SET "
            "name=COALESCE(excluded.name, name), delivery=COALESCE(excluded.delivery, delivery), "
            "budget=COALESCE(excluded.budget, budget), budget_type=COALESCE(excluded.budget_type, budget_type), "
            "bid_strategy=COALESCE(excluded.bid_strategy, bid_strategy), objective=COALESCE(excluded.objective, objective), "
            "attribution=COALESCE(excluded.attribution, attribution), last_edit=COALESCE(excluded.last_edit, last_edit)",
            (buyer.id, snapshot_day, lvl, ent_id, name or None, delivery, budget, budget_type, bid, objective,
             attribution, last_edit),
        )

    newest: dict[tuple[str, str], dict] = {}
    for rec in merged.values():
        for lvl, fld in (("campaign", "campaign_id"), ("adset", "adset_id"), ("ad", "ad_id")):
            ent = rec[fld]
            if ent and ((lvl, ent) not in newest or rec["date"] >= newest[(lvl, ent)]["date"]):
                newest[(lvl, ent)] = rec
    for (lvl, ent), rec in newest.items():
        row = rec["_row"]
        bid = str(col(row, "bid_strategy")).strip() or None
        if lvl == "campaign":
            b, bt = _budget(col(row, "campaign_budget"), col(row, "campaign_budget_type"))
            put_attr("campaign", ent, rec["campaign_name"],
                     delivery=norm_delivery(col(row, "campaign_delivery")) or (norm_delivery(col(row, "ad_delivery")) if level == "campaign" else None),
                     budget=b, budget_type=bt, bid=bid, objective=str(col(row, "objective")).strip() or None)
        elif lvl == "adset":
            b, bt = _budget(col(row, "adset_budget"), col(row, "adset_budget_type"))
            put_attr("adset", ent, rec["adset_name"],
                     delivery=norm_delivery(col(row, "adset_delivery")) or (norm_delivery(col(row, "ad_delivery")) if level == "adset" else None),
                     budget=b, budget_type=bt, bid=bid, attribution=str(col(row, "attribution")).strip() or None,
                     last_edit=util.parse_date(col(row, "last_edit")))
        else:
            put_attr("ad", ent, rec["ad_name"], delivery=norm_delivery(col(row, "ad_delivery")))

    # ---- ad copy and name-derived creative tags (latest row per ad wins) ----
    if level == "ad":
        latest: dict[str, dict] = {}
        for rec in merged.values():
            cur = latest.get(rec["ad_id"])
            if cur is None or rec["date"] >= cur["date"]:
                latest[rec["ad_id"]] = rec
        has_copy = any(f in fmap for f in ("body", "headline", "url", "cta"))
        for ad_id, rec in latest.items():
            row = rec["_row"]
            if has_copy:
                con.execute(
                    "INSERT INTO ad_copy (buyer_id, ad_id, body, headline, description, cta, url, url_params, preview_link, updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT (buyer_id, ad_id) DO UPDATE SET "
                    "body=COALESCE(NULLIF(excluded.body,''), body), headline=COALESCE(NULLIF(excluded.headline,''), headline), "
                    "description=COALESCE(NULLIF(excluded.description,''), description), cta=COALESCE(NULLIF(excluded.cta,''), cta), "
                    "url=COALESCE(NULLIF(excluded.url,''), url), url_params=COALESCE(NULLIF(excluded.url_params,''), url_params), "
                    "preview_link=COALESCE(NULLIF(excluded.preview_link,''), preview_link), updated_at=excluded.updated_at",
                    (buyer.id, ad_id, str(col(row, "body")), str(col(row, "headline")), str(col(row, "description")),
                     str(col(row, "cta")), str(col(row, "url")), str(col(row, "url_params")), str(col(row, "preview_link")), now),
                )
            tags = parse_ad_name(rec["ad_name"])
            if tags.get("code"):
                for t, v in tags.items():
                    if t == "code" or not v:
                        continue
                    # never overwrite a tag someone set by hand
                    con.execute(
                        "INSERT INTO creative_tags (buyer_id, code, tag_type, tag_value, source) VALUES (?,?,?,?, 'name') "
                        "ON CONFLICT (buyer_id, code, tag_type) DO UPDATE SET tag_value=excluded.tag_value "
                        "WHERE creative_tags.source='name'",
                        (buyer.id, tags["code"], t, v),
                    )

    # ---- feedback for the buyer: one whole sentence per case, never a sentence put together from `level` ----
    if level == "adset":
        res.message = _("adset-level export: stored budgets/delivery for {rows} rows (performance comes from the ad-level export)",
                        rows=len(merged))
    elif level == "campaign":
        res.message = _("campaign-level export: stored budgets/delivery for {rows} rows (performance comes from the ad-level export)",
                        rows=len(merged))
    else:
        res.message = _("{count} ad-days", count=len(merged))
    dup_rows = sum(r["_dups"] for r in merged.values())
    if dup_rows:
        res.warnings.append(_(
            "{count} extra rows shared an ad and day (an extra breakdown such as placement or age was on) - "
            "they were summed. Reach is approximate in that case; remove the extra breakdown from the saved report.",
            count=dup_rows
        ))
    if multi_day_rows:
        res.warnings.append(_("{count} rows covered more than one day and were ignored.", count=multi_day_rows))
    if stale_rows:
        res.warnings.append(_("{count} ad-days were already on file from a more recent export and were left as they are.",
                              count=stale_rows))
    if not write_settings:
        res.warnings.append(_(
            "Budgets and delivery status were not taken from this file: settings from a later upload "
            "({date}) are already on record, and an export always shows today's settings.", date=newest_on_file))
    if level == "ad":
        missing = [_(name) for f, name in RECOMMENDED.items() if f not in fmap]
        if missing:
            res.warnings.append(_("Missing recommended columns: {columns} (see docs/02-daily-upload-guide.md).",
                                  columns=_(", ").join(missing)))
    if skipped_summary > 1:
        if level == "adset":
            res.warnings.append(_("{count} rows had no adset id and were ignored.", count=skipped_summary))
        elif level == "campaign":
            res.warnings.append(_("{count} rows had no campaign id and were ignored.", count=skipped_summary))
        else:
            res.warnings.append(_("{count} rows had no ad id and were ignored.", count=skipped_summary))
