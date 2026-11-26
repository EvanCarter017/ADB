"""Hot-reloadable Dynamic Configuration Registry (`app/config/dynamic_registry.py`).
All live operational parameters, country market rules, compliance & brand lexicons,
payment channel templates, and M:N buyer-site time-sliced assignments are queried and
updated through this layer — zero business literals hardcoded in engines.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


OPERABLE_ACCOUNT_STATUSES: set[str] = {"ACTIVE", "PAUSED_OPERABLE"}
NON_OPERABLE_ACCOUNT_STATUSES: set[str] = {"BANNED", "RETIRED", "LEGACY_READONLY"}
ALL_ACCOUNT_STATUSES: set[str] = OPERABLE_ACCOUNT_STATUSES | NON_OPERABLE_ACCOUNT_STATUSES

OPERABLE_SITE_STATUSES: set[str] = {"ACTIVE", "WARMING"}
NON_OPERABLE_SITE_STATUSES: set[str] = {"RETIRED_LEGACY"}
ALL_SITE_STATUSES: set[str] = OPERABLE_SITE_STATUSES | NON_OPERABLE_SITE_STATUSES

ATTRIBUTION_MODES: set[str] = {"BOUND_VERIFIED", "LEGACY_UNBOUND"}

ACCOUNT_STATUS_LABELS_CN: dict[str, str] = {
    "ACTIVE": "在投（ACTIVE）",
    "PAUSED_OPERABLE": "备用/暂停可操作",
    "BANNED": "已封归档",
    "RETIRED": "已停用退租户",
    "LEGACY_READONLY": "历史只读死户",
}

SITE_STATUS_LABELS_CN: dict[str, str] = {
    "ACTIVE": "正常在投",
    "WARMING": "养站预热中",
    "RETIRED_LEGACY": "历史停用老站（仅作基线复盘）",
}

ATTRIBUTION_MODE_LABELS_CN: dict[str, str] = {
    "BOUND_VERIFIED": "新站探针闭环数据（已绑 ?cr=Cxxxx）",
    "LEGACY_UNBOUND": "老站未绑码历史基线数据",
}


def normalize_account_status(raw: str | None, default: str = "ACTIVE") -> str:
    s = str(raw or "").strip().upper()
    if s in ALL_ACCOUNT_STATUSES:
        return s
    if s in {"DISABLED", "SUSPENDED", "CLOSED"}:
        return "BANNED"
    if s in {"ARCHIVED", "READONLY", "LEGACY"}:
        return "LEGACY_READONLY"
    if s in {"PAUSED", "STANDBY", "BACKUP"}:
        return "PAUSED_OPERABLE"
    return default


def normalize_site_status(raw: str | None, *, is_active: int | bool | None = 1, default: str = "ACTIVE") -> str:
    s = str(raw or "").strip().upper()
    if s in ALL_SITE_STATUSES:
        return s
    if is_active is not None and not bool(int(is_active)):
        return "RETIRED_LEGACY"
    return default


def normalize_attribution_mode(raw: str | None, default: str = "BOUND_VERIFIED") -> str:
    s = str(raw or "").strip().upper()
    if s in ATTRIBUTION_MODES:
        return s
    return default


def is_account_operable(account_status: str | None) -> bool:
    if not isinstance(account_status, str) or not account_status.strip():
        return False
    return account_status.strip().upper() in OPERABLE_ACCOUNT_STATUSES


def is_site_operable(site_status: str | None) -> bool:
    if not isinstance(site_status, str) or not site_status.strip():
        return False
    return site_status.strip().upper() in OPERABLE_SITE_STATUSES


def is_asset_operable(account_status: str | None, site_status: str | None) -> bool:
    """Centralized circuit-breaker gate: True ONLY when both ad account and storefront are operable."""
    acc = account_status.strip().upper() if isinstance(account_status, str) and account_status.strip() else None
    st = site_status.strip().upper() if isinstance(site_status, str) and site_status.strip() else None
    return (acc in OPERABLE_ACCOUNT_STATUSES) and (st in OPERABLE_SITE_STATUSES)


class DynamicRegistry:
    def __init__(self, con: sqlite3.Connection):
        self.con = con

    # ---- Hyperparameters & Dictionaries (Table 9) ----
    def get_hyperparam(self, key: str, default: Any = None) -> Any:
        row = self.con.execute(
            "SELECT config_value_json FROM system_hyperparams_and_dicts WHERE config_key = ?",
            (key,),
        ).fetchone()
        if not row:
            return default
        raw = row["config_value_json"]
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return raw

    def get_float(self, key: str, default: float) -> float:
        val = self.get_hyperparam(key, default)
        try:
            return float(val)
        except (TypeError, ValueError):
            return default

    def get_int(self, key: str, default: int) -> int:
        val = self.get_hyperparam(key, default)
        try:
            return int(float(val))
        except (TypeError, ValueError):
            return default

    def get_bool(self, key: str, default: bool = False) -> bool:
        val = self.get_hyperparam(key, default)
        if isinstance(val, bool):
            return val
        if isinstance(val, (int, float)):
            return bool(val)
        if isinstance(val, str):
            low = val.strip().lower()
            if low in ("1", "true", "yes", "on"):
                return True
            if low in ("0", "false", "no", "off", ""):
                return False
        return default

    def set_hyperparam(self, key: str, value: Any, description_cn: str | None = None) -> None:
        now = utc_now_iso()
        serialized = json.dumps(value, ensure_ascii=False)
        existing = self.con.execute(
            "SELECT description_cn FROM system_hyperparams_and_dicts WHERE config_key = ?",
            (key,),
        ).fetchone()
        desc = description_cn if description_cn is not None else (existing["description_cn"] if existing else key)
        self.con.execute(
            """
            INSERT INTO system_hyperparams_and_dicts (config_key, config_value_json, description_cn, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(config_key) DO UPDATE SET
                config_value_json = excluded.config_value_json,
                description_cn = excluded.description_cn,
                updated_at = excluded.updated_at
            """,
            (key, serialized, desc, now),
        )
        self.con.commit()

    def list_hyperparams(self) -> list[dict[str, Any]]:
        rows = self.con.execute(
            "SELECT config_key, config_value_json, description_cn, updated_at FROM system_hyperparams_and_dicts ORDER BY config_key"
        ).fetchall()
        out = []
        for r in rows:
            try:
                parsed = json.loads(r["config_value_json"])
            except ValueError:
                parsed = r["config_value_json"]
            out.append(
                {
                    "config_key": r["config_key"],
                    "value": parsed,
                    "raw_json": r["config_value_json"],
                    "description_cn": r["description_cn"],
                    "updated_at": r["updated_at"],
                }
            )
        return out

    # ---- Country Market Rules (Table 4) ----
    def list_country_rules(self, active_only: bool = False) -> list[dict[str, Any]]:
        where = "WHERE is_active = 1" if active_only else ""
        rows = self.con.execute(
            f"SELECT * FROM country_market_rules {where} ORDER BY CASE market_tier WHEN 'TIER_1_PRIMARY' THEN 0 ELSE 1 END, country_code"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_country_rule(self, country_code: str) -> dict[str, Any]:
        cc = (country_code or "US").strip().upper()
        row = self.con.execute(
            "SELECT * FROM country_market_rules WHERE country_code = ?",
            (cc,),
        ).fetchone()
        if row:
            return dict(row)
        us_row = self.con.execute("SELECT * FROM country_market_rules WHERE country_code = 'US'").fetchone()
        if us_row:
            fallback = dict(us_row)
            fallback["country_code"] = cc
            return fallback
        return {
            "country_code": cc,
            "country_name_cn": cc,
            "market_tier": "TIER_1_PRIMARY",
            "default_lang_tag": "英文",
            "shipping_cost_usd": 55.0,
            "fallback_breakeven_cpa": 117.05,
            "vso_target_ratio": 0.65,
            "single_test_abo_usd": 25.0,
            "daily_new_creatives_cnt": 2,
            "stage1_spend_usd": 22.0,
            "stage1_min_ctr_pct": 1.5,
            "stage1_max_cpc_usd": 4.5,
            "stage1_min_lpv_rate_pct": 55.0,
            "stage2_spend_usd": 45.0,
            "whale_cart_threshold_usd": 250.0,
            "is_active": 1,
        }

    def upsert_country_rule(self, payload: dict[str, Any]) -> dict[str, Any]:
        cc = str(payload["country_code"]).strip().upper()
        cur = self.get_country_rule(cc)
        merged = {**cur, **payload, "country_code": cc, "updated_at": utc_now_iso()}
        self.con.execute(
            """
            INSERT INTO country_market_rules (
                country_code, country_name_cn, market_tier, default_lang_tag, shipping_cost_usd,
                fallback_breakeven_cpa, vso_target_ratio, single_test_abo_usd, daily_new_creatives_cnt,
                stage1_spend_usd, stage1_min_ctr_pct, stage1_max_cpc_usd, stage1_min_lpv_rate_pct,
                stage2_spend_usd, whale_cart_threshold_usd, is_active, updated_at
            ) VALUES (
                :country_code, :country_name_cn, :market_tier, :default_lang_tag, :shipping_cost_usd,
                :fallback_breakeven_cpa, :vso_target_ratio, :single_test_abo_usd, :daily_new_creatives_cnt,
                :stage1_spend_usd, :stage1_min_ctr_pct, :stage1_max_cpc_usd, :stage1_min_lpv_rate_pct,
                :stage2_spend_usd, :whale_cart_threshold_usd, :is_active, :updated_at
            )
            ON CONFLICT(country_code) DO UPDATE SET
                country_name_cn = excluded.country_name_cn,
                market_tier = excluded.market_tier,
                default_lang_tag = excluded.default_lang_tag,
                shipping_cost_usd = excluded.shipping_cost_usd,
                fallback_breakeven_cpa = excluded.fallback_breakeven_cpa,
                vso_target_ratio = excluded.vso_target_ratio,
                single_test_abo_usd = excluded.single_test_abo_usd,
                daily_new_creatives_cnt = excluded.daily_new_creatives_cnt,
                stage1_spend_usd = excluded.stage1_spend_usd,
                stage1_min_ctr_pct = excluded.stage1_min_ctr_pct,
                stage1_max_cpc_usd = excluded.stage1_max_cpc_usd,
                stage1_min_lpv_rate_pct = excluded.stage1_min_lpv_rate_pct,
                stage2_spend_usd = excluded.stage2_spend_usd,
                whale_cart_threshold_usd = excluded.whale_cart_threshold_usd,
                is_active = excluded.is_active,
                updated_at = excluded.updated_at
            """,
            merged,
        )
        self.con.commit()
        return self.get_country_rule(cc)

    # ---- Payment Channels (Table 6) ----
    def list_payment_channels(self, active_only: bool = False) -> list[dict[str, Any]]:
        where = "WHERE is_active = 1" if active_only else ""
        rows = self.con.execute(f"SELECT * FROM payment_channels {where} ORDER BY channel_code").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["rescue_templates"] = json.loads(d.get("rescue_templates_json") or "{}")
            except ValueError:
                d["rescue_templates"] = {}
            out.append(d)
        return out

    def get_payment_channel(self, channel_code: str | None) -> dict[str, Any]:
        code = (channel_code or "REPAY_CARD").strip().upper()
        row = self.con.execute("SELECT * FROM payment_channels WHERE channel_code = ?", (code,)).fetchone()
        if not row:
            row = self.con.execute("SELECT * FROM payment_channels ORDER BY is_active DESC LIMIT 1").fetchone()
        if not row:
            return {
                "channel_code": code,
                "display_name": code,
                "fee_rate": 0.12,
                "reserve_rate": 0.10,
                "reserve_days": 180,
                "is_rate_provisional": 0,
                "rescue_templates": {},
            }
        d = dict(row)
        try:
            d["rescue_templates"] = json.loads(d.get("rescue_templates_json") or "{}")
        except ValueError:
            d["rescue_templates"] = {}
        return d

    def upsert_payment_channel(self, payload: dict[str, Any]) -> dict[str, Any]:
        code = str(payload["channel_code"]).strip().upper()
        existing = self.con.execute("SELECT * FROM payment_channels WHERE channel_code = ?", (code,)).fetchone()
        base = dict(existing) if existing else {
            "channel_code": code,
            "display_name": code,
            "fee_rate": 0.12,
            "reserve_rate": 0.0,
            "reserve_days": 0,
            "is_rate_provisional": 0,
            "rescue_templates_json": "{}",
            "is_active": 1,
            "effective_from": utc_now_iso()[:10],
        }
        if "rescue_templates" in payload and isinstance(payload["rescue_templates"], dict):
            payload = {**payload, "rescue_templates_json": json.dumps(payload["rescue_templates"], ensure_ascii=False)}
        merged = {**base, **{k: v for k, v in payload.items() if k in base}, "channel_code": code}
        self.con.execute(
            """
            INSERT INTO payment_channels (
                channel_code, display_name, fee_rate, reserve_rate, reserve_days,
                is_rate_provisional, rescue_templates_json, is_active, effective_from
            ) VALUES (
                :channel_code, :display_name, :fee_rate, :reserve_rate, :reserve_days,
                :is_rate_provisional, :rescue_templates_json, :is_active, :effective_from
            )
            ON CONFLICT(channel_code) DO UPDATE SET
                display_name = excluded.display_name,
                fee_rate = excluded.fee_rate,
                reserve_rate = excluded.reserve_rate,
                reserve_days = excluded.reserve_days,
                is_rate_provisional = excluded.is_rate_provisional,
                rescue_templates_json = excluded.rescue_templates_json,
                is_active = excluded.is_active,
                effective_from = excluded.effective_from
            """,
            merged,
        )
        self.con.commit()
        return self.get_payment_channel(code)

    # ---- Compliance & Deprecated Brand Lexicon (Table 8) ----
    def list_lexicon(self, site_id: str | None = None, active_only: bool = True) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if active_only:
            clauses.append("is_active = 1")
        if site_id:
            clauses.append("(scope_site_id IS NULL OR scope_site_id = '' OR scope_site_id = ?)")
            params.append(site_id)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.con.execute(
            f"SELECT * FROM compliance_and_brand_lexicon {where} ORDER BY severity, entry_type, lexicon_id DESC",
            params,
        ).fetchall()
        return [dict(r) for r in rows]

    def add_lexicon_entry(
        self,
        entry_type: str,
        pattern_text: str,
        severity: str = "HARD_BLOCK",
        scope_site_id: str | None = None,
        reason_note: str = "",
    ) -> dict[str, Any]:
        now = utc_now_iso()
        cur = self.con.execute(
            """
            INSERT INTO compliance_and_brand_lexicon (
                entry_type, scope_site_id, pattern_text, severity, reason_note, is_active, updated_at
            ) VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (entry_type.strip().upper(), (scope_site_id or "").strip() or None, pattern_text.strip(), severity.strip().upper(), reason_note.strip(), now),
        )
        self.con.commit()
        row = self.con.execute("SELECT * FROM compliance_and_brand_lexicon WHERE lexicon_id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def toggle_lexicon_entry(self, lexicon_id: int, is_active: bool) -> None:
        self.con.execute(
            "UPDATE compliance_and_brand_lexicon SET is_active = ?, updated_at = ? WHERE lexicon_id = ?",
            (1 if is_active else 0, utc_now_iso(), lexicon_id),
        )
        self.con.commit()

    # ---- Sites & M:N Time-Sliced Buyer Assignments (Tables 1, 2, 3) ----
    def list_sites(self, active_only: bool = False, *, operable_only: bool = False) -> list[dict[str, Any]]:
        where = "WHERE s.is_active = 1" if active_only else ""
        rows = self.con.execute(
            f"""
            SELECT s.*,
                   a.user_id AS primary_user_id,
                   a.roxy_folder_code,
                   a.effective_from_gmt,
                   u.buyer_code AS primary_buyer_code,
                   u.display_name AS primary_buyer_name
            FROM sites s
            LEFT JOIN site_buyer_assignments a
              ON a.site_id = s.site_id AND a.effective_to_gmt IS NULL AND a.assignment_role = 'PRIMARY_BUYER'
            LEFT JOIN users_and_buyers u
              ON u.user_id = a.user_id
            {where}
            ORDER BY s.site_id
            """
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            for jcol in ("allowed_devices_json", "allowed_publishers_json", "active_promos_json"):
                try:
                    d[jcol.replace("_json", "")] = json.loads(d.get(jcol) or "null")
                except ValueError:
                    d[jcol.replace("_json", "")] = None
            st_norm = normalize_site_status(d.get("site_status"), is_active=d.get("is_active", 1))
            d["site_status"] = st_norm
            d["site_status_cn"] = SITE_STATUS_LABELS_CN.get(st_norm, st_norm)
            d["site_is_operable"] = bool(int(d.get("is_active", 1))) and is_site_operable(st_norm)
            # Dual-layer daily budget cap governance (Iron Law #4)
            default_cap = float(
                d["default_daily_budget_cap_usd"]
                if d.get("default_daily_budget_cap_usd") is not None
                else (d.get("daily_budget_cap_usd") or 250.0)
            )
            override_raw = d.get("admin_override_budget_cap_usd")
            override_cap = float(override_raw) if (override_raw is not None and str(override_raw).strip() != "") else None
            eff_cap = round(override_cap if override_cap is not None else default_cap, 2)
            d["default_daily_budget_cap_usd"] = round(default_cap, 2)
            d["admin_override_budget_cap_usd"] = round(override_cap, 2) if override_cap is not None else None
            d["effective_budget_cap_usd"] = eff_cap
            d["daily_budget_cap_usd"] = eff_cap
            if operable_only and not d["site_is_operable"]:
                continue
            out.append(d)
        return out

    def set_site_budget_cap_override(
        self,
        site_id: str,
        *,
        admin_override_budget_cap_usd: float | None = None,
        default_daily_budget_cap_usd: float | None = None,
        updated_by: str = "u_admin",
    ) -> dict[str, Any]:
        """Update dual-layer budget caps (`default_daily_budget_cap_usd` and/or `admin_override_budget_cap_usd`).
        Passing `admin_override_budget_cap_usd=None` clears the override and falls back to default cap.
        """
        site = self.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")
        now = utc_now_iso()
        new_default = (
            round(float(default_daily_budget_cap_usd), 2)
            if default_daily_budget_cap_usd is not None
            else float(site["default_daily_budget_cap_usd"])
        )
        if new_default <= 0:
            raise ValueError("默认预算上限必须大于 0")
        new_override: float | None = None
        if admin_override_budget_cap_usd is not None:
            new_override = round(float(admin_override_budget_cap_usd), 2)
            if new_override <= 0:
                raise ValueError("主管修改预算上限必须大于 0")
        eff_cap = new_override if new_override is not None else new_default
        self.con.execute(
            """
            UPDATE sites
            SET default_daily_budget_cap_usd = ?,
                admin_override_budget_cap_usd = ?,
                daily_budget_cap_usd = ?,
                budget_override_by = ?,
                budget_override_updated_at = ?,
                updated_at = ?
            WHERE site_id = ?
            """,
            (
                new_default,
                new_override,
                eff_cap,
                updated_by if new_override is not None else None,
                now if new_override is not None else None,
                now,
                site_id,
            ),
        )
        self.con.commit()
        return self.get_site(site_id) or {}

    def get_site(self, site_id: str) -> dict[str, Any] | None:
        sites = [s for s in self.list_sites(active_only=False) if s["site_id"] == site_id]
        return sites[0] if sites else None

    def get_user_active_site_ids(self, user_id: str, role: str, *, operable_only: bool = False) -> list[str]:
        if role == "ADMIN":
            rows = self.con.execute("SELECT site_id, is_active, site_status FROM sites WHERE is_active = 1 ORDER BY site_id").fetchall()
        else:
            rows = self.con.execute(
                """
                SELECT DISTINCT a.site_id, s.is_active, s.site_status
                FROM site_buyer_assignments a
                JOIN sites s ON s.site_id = a.site_id
                WHERE a.user_id = ? AND a.effective_to_gmt IS NULL AND s.is_active = 1
                ORDER BY a.site_id
                """,
                (user_id,),
            ).fetchall()
        out_ids: list[str] = []
        for r in rows:
            st = normalize_site_status(r["site_status"] if "site_status" in r.keys() else "ACTIVE", is_active=r["is_active"])
            if operable_only and not is_site_operable(st):
                continue
            out_ids.append(str(r["site_id"]))
        return out_ids

    def resolve_buyer_at_time(self, site_id: str, event_time_gmt: str | None = None) -> str | None:
        """Resolve who was the responsible PRIMARY_BUYER on `site_id` at `event_time_gmt` (preserves handover history!)."""
        ts = event_time_gmt or utc_now_iso()
        row = self.con.execute(
            """
            SELECT user_id
            FROM site_buyer_assignments
            WHERE site_id = ?
              AND assignment_role = 'PRIMARY_BUYER'
              AND effective_from_gmt <= ?
              AND (effective_to_gmt IS NULL OR effective_to_gmt > ?)
            ORDER BY effective_from_gmt DESC
            LIMIT 1
            """,
            (site_id, ts, ts),
        ).fetchone()
        if row:
            return row["user_id"]
        cur = self.con.execute(
            """
            SELECT user_id FROM site_buyer_assignments
            WHERE site_id = ? AND assignment_role = 'PRIMARY_BUYER' AND effective_to_gmt IS NULL
            LIMIT 1
            """,
            (site_id,),
        ).fetchone()
        return cur["user_id"] if cur else None

    def assign_or_handover_site(
        self,
        site_id: str,
        new_user_id: str,
        assignment_role: str = "PRIMARY_BUYER",
        roxy_folder_code: str = "",
        assigned_by: str = "u_admin",
        at_gmt: str | None = None,
    ) -> dict[str, Any]:
        """Time-sliced M:N assignment: closes previous active PRIMARY_BUYER record at `at_gmt` and opens new one."""
        ts = at_gmt or utc_now_iso()
        role_norm = assignment_role.strip().upper()
        if role_norm == "PRIMARY_BUYER":
            self.con.execute(
                """
                UPDATE site_buyer_assignments
                SET effective_to_gmt = ?
                WHERE site_id = ? AND assignment_role = 'PRIMARY_BUYER' AND effective_to_gmt IS NULL
                """,
                (ts, site_id),
            )
        else:
            self.con.execute(
                """
                UPDATE site_buyer_assignments
                SET effective_to_gmt = ?
                WHERE site_id = ? AND user_id = ? AND assignment_role = ? AND effective_to_gmt IS NULL
                """,
                (ts, site_id, new_user_id, role_norm),
            )
        cur = self.con.execute(
            """
            INSERT INTO site_buyer_assignments (
                site_id, user_id, assignment_role, roxy_folder_code, effective_from_gmt, effective_to_gmt, assigned_by
            ) VALUES (?, ?, ?, ?, ?, NULL, ?)
            """,
            (site_id, new_user_id, role_norm, roxy_folder_code, ts, assigned_by),
        )
        self.con.commit()
        row = self.con.execute("SELECT * FROM site_buyer_assignments WHERE assignment_id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)
