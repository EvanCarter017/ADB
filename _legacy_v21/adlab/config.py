"""Configuration loading for Peptides Ad Brain V2.1.

Everything a non-developer or super-admin may want to change lives in plain TOML/JSON/CSV under ``config/``.
Code defaults below are merged underneath, so a missing key never crashes a run.
"""
from __future__ import annotations

import copy
import csv
import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULTS: dict = {
    "general": {
        "currency": "USD",
        "upload_deadline_hour": 10,
        "languages": ["zh", "en"],
        "default_language": "zh",
        "ui_language_switch": False,
    },
    "economics": {
        "gross_margin_pct": 0.64,
        "target_buffer": 1.25,
        "vip_order_threshold": 600.0,
        "gateway_fee_pct": 0.075,
        "rolling_reserve_pct": 0.10,
        "chargeback_buffer_pct": 0.025,
    },
    "learning": {
        "exit_events": 50,
        "window_days": 7,
        "hands_off_days": 3,
        "significant_budget_change": 0.20,
    },
    "budget": {"scale_step": 0.20, "cut_step": 0.25, "min_budget_cpa_multiple": 1.0},
    "evidence": {
        "min_purchases_to_scale": 5,
        "p_scale": 0.80,
        "p_cut": 0.20,
        "p_pause": 0.05,
        "spend_multiple_cut": 2.0,
        "spend_multiple_pause": 3.0,
        "min_days_before_cut": 3,
        "min_impressions_creative": 1000,
        "min_clicks_cvr": 30,
    },
    "tracking": {
        "over_count_ratio": 1.10,
        "under_count_ratio": 0.70,
        "value_ratio_low": 0.80,
        "value_ratio_high": 1.25,
        "lpv_rate_min": 0.65,
        "utm_coverage_min": 0.80,
    },
    "stage": {
        "seeding_max_p14": 10,
        "stabilizing_sale_days_7": 6,
        "consistent_sale_days_14": 13,
        "volatility_max": 2.0,
        "full_signal_p7": 50,
    },
    "creative": {
        "fatigue_ctr_drop": 0.30,
        "fatigue_min_age_days": 7,
        "fatigue_frequency_max": 2.3,
        "min_new_ads_per_week": 2,
        "hook_rate_min": 0.25,
        "hold_rate_min": 0.15,
    },
    "orders": {
        "paid_statuses": ["processing", "completed"],
        "failed_statuses": ["failed", "pending", "cancelled", "on-hold"],
        "checkout_breaker_fail_rate": 0.35,
        "checkout_breaker_min_attempts": 5,
        "ambiguous_date_order": "mdy",
    },
    "naming": {
        "ad_pattern": r"^[A-Z]{1,3}\d{2,4}_[A-Za-z]{2,5}_[a-z0-9-]+(_[a-z0-9-]+)?(_v\d+)?$",
    },
}


@dataclass
class Buyer:
    id: str
    name: str = ""
    site: str = ""
    ad_account_id: str = ""
    pixel_id: str = ""
    timezone: str = "UTC"
    experience: str = "intermediate"
    gross_margin_pct: float | None = None
    aov_hint: float | None = None
    target_roas: float | None = None
    site_cap: float | None = None
    persona: str = ""
    password: str = ""
    product: str = "Lyophilized Research Peptides Kits (US & PR)"

    @property
    def label(self) -> str:
        return self.name or self.id


@dataclass
class Cap:
    buyer_id: str
    campaign: str  # campaign id, exact campaign name, "*" for buyer campaign default, or "__SITE__" for site total cap
    daily_cap: float
    effective_from: str
    note: str = ""


@dataclass
class Config:
    root: Path
    settings: dict
    buyers: list[Buyer]
    columns: dict
    compliance: list[dict]
    caps: list[Cap] = field(default_factory=list)
    domain: dict = field(default_factory=dict)

    # ---- paths ---------------------------------------------------------
    @property
    def db_path(self) -> Path:
        return self.root / "data" / "adlab.sqlite"

    @property
    def inbox(self) -> Path:
        return self.root / "inbox"

    @property
    def archive(self) -> Path:
        return self.root / "archive"

    @property
    def creatives(self) -> Path:
        return self.root / "creatives"

    @property
    def reports(self) -> Path:
        return self.root / "reports"

    @property
    def buyers_dir(self) -> Path:
        return self.root / "buyers"

    # ---- lookups -------------------------------------------------------
    def buyer(self, buyer_id: str) -> Buyer:
        for b in self.buyers:
            if b.id == buyer_id:
                return b
        raise KeyError(f"Unknown buyer '{buyer_id}'. Known: {', '.join(b.id for b in self.buyers)}")

    def s(self, section: str, key: str):
        return self.settings[section][key]

    def margin(self, buyer: Buyer) -> float:
        m = buyer.gross_margin_pct
        return float(m) if m else float(self.s("economics", "gross_margin_pct"))

    def cap_for(self, buyer_id: str, campaign_id: str, campaign_name: str, as_of: str) -> tuple[float | None, str]:
        """Daily cap in force for a campaign on ``as_of``."""
        specific: Cap | None = None
        default: Cap | None = None
        name_l = (campaign_name or "").strip().lower()
        for c in self.caps:
            if c.buyer_id != buyer_id or c.effective_from > as_of:
                continue
            key = c.campaign.strip()
            if key.upper() == "__SITE__":
                continue
            if key == "*":
                if default is None or c.effective_from >= default.effective_from:
                    default = c
            elif key == str(campaign_id) or key.lower() == name_l:
                if specific is None or c.effective_from >= specific.effective_from:
                    specific = c
        if specific:
            return specific.daily_cap, "campaign"
        if default:
            return default.daily_cap, "buyer default"
        return None, "not set"

    def site_cap_for(self, buyer_id: str, as_of: str) -> float | None:
        """Site-wide total daily budget ceiling across all campaigns of ``buyer_id``."""
        site_row: Cap | None = None
        for c in self.caps:
            if c.buyer_id == buyer_id and c.effective_from <= as_of and c.campaign.strip().upper() == "__SITE__":
                if site_row is None or c.effective_from >= site_row.effective_from:
                    site_row = c
        if site_row is not None:
            return site_row.daily_cap
        try:
            b = self.buyer(buyer_id)
            return float(b.site_cap) if b.site_cap is not None else None
        except KeyError:
            return None

    def sku_map(self) -> dict[str, dict]:
        return {
            str(item["sku"]).upper(): item
            for item in (self.domain.get("seed_sku_catalog") or [])
            if isinstance(item, dict) and item.get("sku")
        }


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _read_toml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("rb") as fh:
        return tomllib.load(fh)


def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def find_root(explicit: str | None = None) -> Path:
    """Project root = --home, else $ADLAB_HOME, else the folder that contains this package."""
    if explicit:
        return Path(explicit).resolve()
    env = os.environ.get("ADLAB_HOME")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parent.parent


def load_caps(path: Path) -> list[Cap]:
    caps: list[Cap] = []
    if not path.exists():
        return caps
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for i, row in enumerate(csv.DictReader(fh), start=2):
            buyer_id = (row.get("buyer_id") or "").strip()
            if not buyer_id or buyer_id.startswith("#"):
                continue
            try:
                cap = float(str(row.get("daily_cap", "")).replace(",", "").strip())
            except ValueError:
                raise ValueError(f"{path}: line {i}: daily_cap '{row.get('daily_cap')}' is not a number")
            if cap < 0:
                raise ValueError(f"{path}: line {i}: daily_cap cannot be negative")
            caps.append(
                Cap(
                    buyer_id=buyer_id,
                    campaign=(row.get("campaign") or "*").strip() or "*",
                    daily_cap=cap,
                    effective_from=(row.get("effective_from") or "0000-00-00").strip() or "0000-00-00",
                    note=(row.get("note") or "").strip(),
                )
            )
    return caps


def load_buyers(path: Path) -> list[Buyer]:
    """The buyers in ``config/buyers.toml``, checked. Supports dynamic 1..N sites & 1..M buyers."""
    buyers: list[Buyer] = []
    seen: set[str] = set()
    allowed = set(Buyer.__dataclass_fields__)
    for raw in _read_toml(path).get("buyer", []):
        bid = str(raw.get("id", "")).strip()
        if not bid or not bid.replace("_", "").replace("-", "").isalnum():
            raise ValueError(f"config/buyers.toml: buyer id '{bid}' must be letters/digits/-/_ only")
        if bid in seen:
            raise ValueError(f"config/buyers.toml: duplicate buyer id '{bid}'")
        seen.add(bid)
        m = raw.get("gross_margin_pct")
        if m is not None and not (0 < float(m) < 1):
            raise ValueError(
                f"config/buyers.toml: gross_margin_pct for '{bid}' is {m}; "
                "write it as a share between 0 and 1 (0.64 for 64%)"
            )
        sc = raw.get("site_cap")
        if sc is not None and float(sc) < 0:
            raise ValueError(f"config/buyers.toml: site_cap for '{bid}' cannot be negative")
        kwargs = {k: v for k, v in raw.items() if k in allowed}
        if sc is not None:
            kwargs["site_cap"] = float(sc)
        buyers.append(Buyer(**kwargs))
    return buyers


def load_compliance_bundle(root_path: Path) -> tuple[list[dict], dict]:
    """Hot-load compliance rules from both compliance_rules.json and compliance.toml."""
    repo_cfg = Path(__file__).resolve().parent.parent / "config"
    cfg_dir = root_path / "config"
    toml_rules = (
        _read_toml(cfg_dir / "compliance.toml") or _read_toml(repo_cfg / "compliance.toml")
    ).get("rule", [])
    json_rules = _read_json(cfg_dir / "compliance_rules.json") or _read_json(repo_cfg / "compliance_rules.json")

    merged_rules = list(toml_rules)
    existing_ids = {r.get("id") for r in merged_rules}

    for section_key in ("category_1_fatal_peptide_drugs", "category_2_medical_injection_claims"):
        sec = json_rules.get(section_key)
        if not isinstance(sec, dict):
            continue
        rid = sec.get("id") or section_key
        patterns = list(sec.get("variant_regexes") or [])
        for term in sec.get("terms") or []:
            escaped = str(term).strip()
            if escaped:
                patterns.append(escaped)
        if rid not in existing_ids:
            merged_rules.append(
                {
                    "id": rid,
                    "severity": sec.get("severity", "high"),
                    "why": sec.get("why", ""),
                    "suggest": sec.get("suggest", ""),
                    "patterns": patterns,
                }
            )
        else:
            for mr in merged_rules:
                if mr.get("id") == rid:
                    seen_p = set(mr.get("patterns") or [])
                    mr["patterns"] = list(mr.get("patterns") or []) + [p for p in patterns if p not in seen_p]
    return merged_rules, json_rules


def load(root: str | Path | None = None) -> Config:
    root_path = find_root(str(root) if root else None)
    cfg_dir = root_path / "config"
    repo_cfg = Path(__file__).resolve().parent.parent / "config"

    settings = _merge(DEFAULTS, _read_toml(cfg_dir / "settings.toml"))
    buyers = load_buyers(cfg_dir / "buyers.toml")

    gm = settings["economics"]["gross_margin_pct"]
    if not (0 < float(gm) < 1):
        raise ValueError(
            f"config/settings.toml: [economics] gross_margin_pct is {gm}; "
            "write it as a share between 0 and 1 (0.64 for 64%)"
        )
    columns = _read_toml(cfg_dir / "columns.toml") or _read_toml(repo_cfg / "columns.toml")
    compliance, _json_comp = load_compliance_bundle(root_path)
    domain = _read_json(cfg_dir / "domain_profile.json") or _read_json(repo_cfg / "domain_profile.json")
    caps = load_caps(cfg_dir / "budgets.csv")
    return Config(
        root=root_path,
        settings=settings,
        buyers=buyers,
        columns=columns,
        compliance=compliance,
        caps=caps,
        domain=domain,
    )


def append_cap(cfg: Config, buyer_id: str, campaign: str, daily_cap: float, effective_from: str, note: str = "") -> None:
    cfg.buyer(buyer_id)  # validates
    if daily_cap < 0:
        raise ValueError("daily_cap cannot be negative")
    path = cfg.root / "config" / "budgets.csv"
    new = not path.exists() or path.stat().st_size == 0
    if not new and not path.read_bytes().endswith((b"\n", b"\r")):
        with path.open("a", encoding="utf-8") as fh:
            fh.write("\n")
    with path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["buyer_id", "campaign", "daily_cap", "effective_from", "note"])
        w.writerow([buyer_id, campaign, f"{daily_cap:g}", effective_from, note])
    cfg.caps = load_caps(path)
