"""SQLite schema and connection helper.

One central database holds every buyer's data (keyed by ``buyer_id``) so cross-site
learning and cross-site pHash anti-association checks are a plain query, while per-buyer
analysis and RBAC isolation are strictly scoped by ``buyer_id``.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    sha TEXT NOT NULL, buyer_id TEXT NOT NULL, kind TEXT, name TEXT, rows INTEGER,
    date_min TEXT, date_max TEXT, status TEXT, message TEXT, ingested_at TEXT,
    PRIMARY KEY (sha, buyer_id)
);

-- Meta Ads, one row per ad per day. Re-uploading a day replaces it (Meta restates recent days / T+3 backfill).
CREATE TABLE IF NOT EXISTS ad_daily (
    buyer_id TEXT NOT NULL, date TEXT NOT NULL, ad_id TEXT NOT NULL,
    ad_name TEXT, adset_id TEXT, adset_name TEXT, campaign_id TEXT, campaign_name TEXT,
    country TEXT,
    spend REAL DEFAULT 0, impressions REAL DEFAULT 0, reach REAL DEFAULT 0, frequency REAL,
    clicks_all REAL DEFAULT 0, link_clicks REAL DEFAULT 0, outbound_clicks REAL DEFAULT 0, lpv REAL DEFAULT 0,
    view_content REAL DEFAULT 0, atc REAL DEFAULT 0, ic REAL DEFAULT 0, api REAL DEFAULT 0,
    purchases REAL DEFAULT 0, purchase_value REAL DEFAULT 0,
    video_3s REAL DEFAULT 0, thruplays REAL DEFAULT 0,
    video_p25 REAL DEFAULT 0, video_p50 REAL DEFAULT 0, video_p75 REAL DEFAULT 0, video_p100 REAL DEFAULT 0,
    video_avg_sec REAL,
    quality_rank TEXT, engagement_rank TEXT, conversion_rank TEXT,
    src_file TEXT, src_through TEXT, updated_at TEXT,
    PRIMARY KEY (buyer_id, date, ad_id)
);
CREATE INDEX IF NOT EXISTS ix_ad_daily_adset ON ad_daily (buyer_id, adset_id, date);
CREATE INDEX IF NOT EXISTS ix_ad_daily_campaign ON ad_daily (buyer_id, campaign_id, date);

-- Settings of campaigns / ad sets / ads as they were on a given day (budget, delivery, learning).
CREATE TABLE IF NOT EXISTS entity_attrs (
    buyer_id TEXT NOT NULL, date TEXT NOT NULL, level TEXT NOT NULL, entity_id TEXT NOT NULL,
    name TEXT, delivery TEXT, budget REAL, budget_type TEXT, bid_strategy TEXT, objective TEXT,
    attribution TEXT, last_edit TEXT,
    PRIMARY KEY (buyer_id, date, level, entity_id)
);

CREATE TABLE IF NOT EXISTS ad_copy (
    buyer_id TEXT NOT NULL, ad_id TEXT NOT NULL, body TEXT, headline TEXT, description TEXT,
    cta TEXT, url TEXT, url_params TEXT, preview_link TEXT, updated_at TEXT,
    PRIMARY KEY (buyer_id, ad_id)
);

-- WooCommerce orders. No names, emails or addresses are stored: customer_key is a one-way hash.
CREATE TABLE IF NOT EXISTS orders (
    buyer_id TEXT NOT NULL, order_id TEXT NOT NULL, date TEXT, created_at TEXT, status TEXT,
    paid INTEGER DEFAULT 0, total REAL DEFAULT 0, refund REAL DEFAULT 0, net REAL DEFAULT 0,
    discount REAL DEFAULT 0, shipping REAL DEFAULT 0, currency TEXT, payment_method TEXT,
    customer_key TEXT, country TEXT, coupon TEXT,
    utm_source TEXT, utm_medium TEXT, utm_campaign TEXT, utm_content TEXT, utm_term TEXT,
    source_type TEXT, device TEXT, landing_page TEXT,
    channel TEXT, ad_id TEXT, adset_id TEXT, campaign_id TEXT,
    whatsapp_lead INTEGER DEFAULT 0,
    items REAL DEFAULT 0, src_file TEXT, updated_at TEXT,
    PRIMARY KEY (buyer_id, order_id)
);
CREATE INDEX IF NOT EXISTS ix_orders_date ON orders (buyer_id, date);

CREATE TABLE IF NOT EXISTS order_items (
    buyer_id TEXT NOT NULL, order_id TEXT NOT NULL, sku TEXT, name TEXT, qty REAL, total REAL
);
CREATE INDEX IF NOT EXISTS ix_order_items ON order_items (buyer_id, order_id);

-- On-site behaviour (GA4-style). A row covers date_start..date_end for one slice.
CREATE TABLE IF NOT EXISTS behavior (
    buyer_id TEXT NOT NULL, date_start TEXT NOT NULL, date_end TEXT NOT NULL,
    landing_page TEXT NOT NULL DEFAULT '', device TEXT NOT NULL DEFAULT '', source_medium TEXT NOT NULL DEFAULT '',
    sessions REAL DEFAULT 0, users REAL DEFAULT 0, engaged_sessions REAL DEFAULT 0,
    bounce_rate REAL, avg_engagement_sec REAL, views REAL DEFAULT 0,
    view_item REAL DEFAULT 0, add_to_cart REAL DEFAULT 0, begin_checkout REAL DEFAULT 0,
    purchases REAL DEFAULT 0, revenue REAL DEFAULT 0, src_file TEXT,
    PRIMARY KEY (buyer_id, date_start, date_end, landing_page, device, source_medium)
);

CREATE TABLE IF NOT EXISTS creative_assets (
    buyer_id TEXT NOT NULL, filename TEXT NOT NULL, code TEXT, path TEXT, media_type TEXT,
    sha TEXT, md5 TEXT, phash TEXT, compliance_status TEXT DEFAULT 'ok', compliance_notes TEXT,
    first_seen TEXT,
    PRIMARY KEY (buyer_id, filename)
);

-- One value per tag type per creative code: format, angle, hook, version, plus anything added by hand.
CREATE TABLE IF NOT EXISTS creative_tags (
    buyer_id TEXT NOT NULL, code TEXT NOT NULL, tag_type TEXT NOT NULL, tag_value TEXT, source TEXT,
    PRIMARY KEY (buyer_id, code, tag_type)
);

-- What changed in the account. 'auto' rows are inferred by comparing consecutive days.
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    buyer_id TEXT NOT NULL, date TEXT NOT NULL, level TEXT, entity_id TEXT, entity_name TEXT,
    change_type TEXT, old_value TEXT, new_value TEXT, source TEXT DEFAULT 'auto',
    UNIQUE (buyer_id, date, level, entity_id, change_type)
);

CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    buyer_id TEXT NOT NULL, date TEXT NOT NULL, author TEXT, text TEXT, created_at TEXT
);

-- The decision journal: every recommendation, what the buyer did with it, and how it turned out.
CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    buyer_id TEXT NOT NULL, date TEXT NOT NULL, rule_id TEXT NOT NULL, priority INTEGER,
    level TEXT NOT NULL, entity_id TEXT NOT NULL, entity_name TEXT,
    action TEXT, title TEXT, why TEXT, how TEXT, learn TEXT, confidence TEXT,
    current_budget REAL, proposed_budget REAL, evidence TEXT,
    status TEXT DEFAULT 'proposed', decided_at TEXT, decision_note TEXT,
    outcome TEXT, outcome_note TEXT, reviewed_at TEXT,
    UNIQUE (buyer_id, date, rule_id, level, entity_id)
);

CREATE TABLE IF NOT EXISTS stage_history (
    buyer_id TEXT NOT NULL, date TEXT NOT NULL, stage INTEGER, name TEXT, facts TEXT,
    PRIMARY KEY (buyer_id, date)
);

-- Trainee calibration: write a forecast, the system scores it when the date arrives.
CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    who TEXT NOT NULL, buyer_id TEXT NOT NULL, made_on TEXT NOT NULL,
    metric TEXT NOT NULL, op TEXT NOT NULL, threshold REAL NOT NULL,
    window_days INTEGER NOT NULL, due TEXT NOT NULL, confidence REAL NOT NULL,
    level TEXT DEFAULT 'account', entity_id TEXT DEFAULT '',
    resolved INTEGER DEFAULT 0, came_true INTEGER, actual REAL, note TEXT
);
"""


def _ensure_columns(con: sqlite3.Connection, table: str, wanted: dict[str, str]) -> None:
    existing = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
    added = False
    for col, ddl in wanted.items():
        if col not in existing:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
            added = True
    if added:
        con.commit()


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    _ensure_columns(con, "ad_daily", {"src_through": "TEXT", "country": "TEXT"})
    _ensure_columns(con, "orders", {"whatsapp_lead": "INTEGER DEFAULT 0"})
    _ensure_columns(
        con,
        "creative_assets",
        {
            "md5": "TEXT",
            "phash": "TEXT",
            "compliance_status": "TEXT DEFAULT 'ok'",
            "compliance_notes": "TEXT",
        },
    )
    return con
