"""Store Bilateral Probe & Link Registration API Client (`app/integrations/store_link_api.py`).
Implements PRD V3.0 Section 2.3.2 & Section 7.2:
- Iron Law #2: Ad Brain NEVER fabricates raw `cr` codes in isolation; it submits a signed
  idempotent request (`X-AdBrain-Signature` HMAC-SHA256 + `idempotency_key`) to the store's
  `register-link` API, receiving the store-issued `Cxxxx` and macro-bound `tracking_url`.
- Supports seamless `auto | live | mock` dual-mode so local/offline operation issues deterministic
  store-simulated `C0001..Cxxxx` records per site with full idempotency and dynamic options.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..settings import AppSettings

UTM_MACRO_SUFFIX = (
    "utm_source={{site_source_name}}&utm_medium=paid&utm_campaign={{campaign.id}}"
    "&utm_term={{adset.id}}&utm_content={{ad.id}}&placement={{placement}}&ad_name={{ad.name}}"
)


def compute_hmac_signature(secret: str, raw_body: bytes) -> str:
    return hmac.new((secret or "local-hmac-secret").encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


class StoreLinkAPIClient:
    def __init__(self, settings: AppSettings, con: sqlite3.Connection):
        self.settings = settings
        self.con = con
        self.reg = DynamicRegistry(con)
        self._mock_file: Path = settings.data_dir / "mock_store_backend.json"

    def _load_mock_state(self) -> dict[str, Any]:
        if self._mock_file.exists():
            try:
                return json.loads(self._mock_file.read_text(encoding="utf-8"))
            except ValueError:
                pass
        return {"sites": {}, "idempotency": {}}

    def _save_mock_state(self, state: dict[str, Any]) -> None:
        self._mock_file.parent.mkdir(parents=True, exist_ok=True)
        self._mock_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    def _is_mock_for_site(self, site: dict[str, Any]) -> bool:
        mode = self.settings.store_link_api_mode
        base_url = str(site.get("store_api_base_url") or "").strip()
        if mode == "mock" or not base_url or base_url.startswith("local://") or "mock" in base_url.lower():
            return True
        return False

    def _default_mock_options(self, site: dict[str, Any]) -> dict[str, Any]:
        skus = [
            {
                "value": r["sku_code"].lower(),
                "label": (
                    f"单品页: {r['sku_code']} ({r['spec_label']}) — ${r['retail_price_usd']:g}"
                    if float(r["retail_price_usd"] or 0.0) > 0
                    else f"单品页: {r['sku_code']} ({r['spec_label']}) — 待配售价"
                ),
            }
            for r in self.con.execute(
                "SELECT sku_code, spec_label, retail_price_usd FROM sku_catalog_margins WHERE is_promoted_focus = 1 ORDER BY (retail_price_usd > 0) DESC, sku_code LIMIT 20"
            ).fetchall()
        ]
        return {
            "site_id": site["site_id"],
            "domain": site["active_clean_domain"],
            "hooks": ["发货速度", "现货库存", "工厂源头", "价格阶梯", "冷链纯度"],
            "formats": ["单图", "轮播图", "视频"],
            "selling_points": ["纯度", "信任", "性价比", "冷链", "隐私包装"],
            "languages": ["英文", "西班牙语", "法语", "德语", "阿拉伯语"],
            "categories": [
                {"value": "bestselling", "label": "专辑页: Bestselling (全站热销合集)"},
                {"value": "glp-research-series", "label": "专辑页: GLP Research Series (核心代谢系列)"},
                {"value": "repair-recovery-kits", "label": "专辑页: Repair & Recovery Kits (修复组合专辑)"},
                {"value": "wholesale-10vial-kits", "label": "专辑页: 10-Vial Blister Kits (10支吸塑盒专区)"},
            ],
            "products": skus,
            "mode": "MOCK_STORE_ISSUER",
        }

    # 1. GET /api/v1/ad-brain/sites/{site_id}/link-options
    def get_link_options(self, site_id: str) -> dict[str, Any]:
        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")
        if not self._is_mock_for_site(site):
            url = f"{site['store_api_base_url'].rstrip('/')}/api/v1/ad-brain/sites/{site_id}/link-options"
            sig = compute_hmac_signature(site["store_api_hmac_secret"], site_id.encode("utf-8"))
            try:
                resp = httpx.get(
                    url,
                    headers={"X-AdBrain-Signature": sig},
                    timeout=self.settings.store_link_api_timeout,
                )
                resp.raise_for_status()
                data = resp.json()
                payload = data.get("data") if isinstance(data, dict) and "data" in data else data
                payload["mode"] = "LIVE_STORE_API"
                return payload
            except Exception:
                if self.settings.store_link_api_mode == "live":
                    raise
        return self._default_mock_options(site)

    def _build_tracking_url(self, domain: str, landing_type: str, landing_value: str, cr_code: str) -> str:
        clean_dom = domain.strip().rstrip("/").removeprefix("https://").removeprefix("http://").removeprefix("www.")
        val = (landing_value or "bestselling").strip().strip("/")
        if str(landing_type).upper() == "PRODUCT":
            path = f"product/{val}/"
        else:
            path = f"product-category/{val}/"
        return f"https://www.{clean_dom}/{path}?cr={cr_code}&{UTM_MACRO_SUFFIX}"

    # 2. POST /api/v1/ad-brain/sites/{site_id}/creatives/register-link
    def register_creative_link(self, site_id: str, request_payload: dict[str, Any]) -> dict[str, Any]:
        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")
        idem_key = str(request_payload.get("idempotency_key") or "").strip()
        if not idem_key:
            raise ValueError("缺少 idempotency_key 幂等键，拒绝请求独立站生链 API")

        raw_body = json.dumps(request_payload, ensure_ascii=False).encode("utf-8")
        sig = compute_hmac_signature(site["store_api_hmac_secret"], raw_body)

        if not self._is_mock_for_site(site):
            url = f"{site['store_api_base_url'].rstrip('/')}/api/v1/ad-brain/sites/{site_id}/creatives/register-link"
            try:
                resp = httpx.post(
                    url,
                    content=raw_body,
                    headers={"Content-Type": "application/json", "X-AdBrain-Signature": sig},
                    timeout=self.settings.store_link_api_timeout,
                )
                resp.raise_for_status()
                body = resp.json()
                out = body.get("data") if isinstance(body, dict) and "data" in body else body
                out["issuer_mode"] = "LIVE_STORE_API"
                return out
            except Exception:
                if self.settings.store_link_api_mode == "live":
                    raise

        # Local deterministic Store Simulator (honors idempotency_key & per-site sequential C0001..Cxxxx)
        state = self._load_mock_state()
        if idem_key in state["idempotency"]:
            cached = dict(state["idempotency"][idem_key])
            cached["idempotent_replay"] = True
            return cached

        existing_max = 0
        for r in self.con.execute(
            "SELECT store_cr_code FROM creatives_vault WHERE site_id = ? AND store_cr_code IS NOT NULL",
            (site_id,),
        ).fetchall():
            code_str = str(r["store_cr_code"] or "")
            if code_str.upper().startswith("C") and code_str[1:].isdigit():
                existing_max = max(existing_max, int(code_str[1:]))

        site_bucket = state["sites"].setdefault(site_id, {"seq": existing_max, "links": {}, "reclaimed": []})
        site_bucket["seq"] = max(int(site_bucket.get("seq") or 0), existing_max) + 1
        cr_code = f"C{site_bucket['seq']:04d}"

        l_type = str(request_payload.get("landing_type") or "CATEGORY").upper()
        l_val = str(request_payload.get("landing_value") or "bestselling").strip()
        tracking_url = self._build_tracking_url(site["active_clean_domain"], l_type, l_val, cr_code)
        now = utc_now_iso()

        issued = {
            "site_id": site_id,
            "cr_code": cr_code,
            "landing_type": l_type,
            "landing_value": l_val,
            "landing_label": f"{'单品页' if l_type == 'PRODUCT' else '专辑页'}: {l_val}",
            "tracking_url": tracking_url,
            "created_at_gmt": now,
            "issuer_mode": "MOCK_STORE_ISSUER",
            "signature_verified": bool(sig),
        }
        site_bucket["links"][cr_code] = issued
        state["idempotency"][idem_key] = issued
        self._save_mock_state(state)
        return issued

    # 3. PATCH /api/v1/ad-brain/sites/{site_id}/creatives/{cr_code}/landing
    def update_creative_landing(
        self,
        site_id: str,
        cr_code: str,
        landing_type: str,
        landing_value: str,
    ) -> dict[str, Any]:
        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")
        payload = {"landing_type": landing_type.upper(), "landing_value": landing_value.strip()}
        raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        sig = compute_hmac_signature(site["store_api_hmac_secret"], raw_body)

        new_url = None
        if not self._is_mock_for_site(site):
            url = f"{site['store_api_base_url'].rstrip('/')}/api/v1/ad-brain/sites/{site_id}/creatives/{cr_code}/landing"
            try:
                resp = httpx.patch(
                    url,
                    content=raw_body,
                    headers={"Content-Type": "application/json", "X-AdBrain-Signature": sig},
                    timeout=self.settings.store_link_api_timeout,
                )
                resp.raise_for_status()
                body = resp.json()
                data = body.get("data") if isinstance(body, dict) and "data" in body else body
                new_url = data.get("tracking_url")
            except Exception:
                if self.settings.store_link_api_mode == "live":
                    raise

        if not new_url:
            new_url = self._build_tracking_url(site["active_clean_domain"], payload["landing_type"], payload["landing_value"], cr_code)

        global_cr_id = f"{site_id}_{cr_code}"
        self.con.execute(
            """
            UPDATE creatives_vault
            SET landing_type = ?,
                landing_value = ?,
                tracking_url = ?,
                url_needs_meta_sync = 1
            WHERE global_cr_id = ?
            """,
            (payload["landing_type"], payload["landing_value"], new_url, global_cr_id),
        )
        self.con.commit()
        return {
            "global_cr_id": global_cr_id,
            "cr_code": cr_code,
            "landing_type": payload["landing_type"],
            "landing_value": payload["landing_value"],
            "tracking_url": new_url,
            "url_needs_meta_sync": 1,
            "alert_banner": "⚠️ 落地页已变更！请立即复制新链接前往 Meta 广告后台替换所有在投旧链接！",
        }

    # 4. GET /api/v1/ad-brain/sites/{site_id}/reclaimed-ads
    def sync_reclaimed_ads(self, site_id: str, manual_items: list[dict[str, str]] | None = None) -> dict[str, Any]:
        """Pull manual '去素材库归位' mappings (`ad_id -> cr_code`) and backfill orphan snapshots/visitors/orders."""
        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")

        items = list(manual_items or [])
        if not items and not self._is_mock_for_site(site):
            url = f"{site['store_api_base_url'].rstrip('/')}/api/v1/ad-brain/sites/{site_id}/reclaimed-ads"
            sig = compute_hmac_signature(site["store_api_hmac_secret"], site_id.encode("utf-8"))
            try:
                resp = httpx.get(url, headers={"X-AdBrain-Signature": sig}, timeout=self.settings.store_link_api_timeout)
                resp.raise_for_status()
                body = resp.json()
                items = body.get("data") if isinstance(body, dict) and "data" in body else body
            except Exception:
                if self.settings.store_link_api_mode == "live":
                    raise

        now = utc_now_iso()
        synced_count = 0
        direct_backfilled = 0
        backfilled_ads = 0
        backfilled_orders = 0

        for it in items:
            ad_id = str(it.get("ad_id") or it.get("meta_ad_id") or "").strip()
            cr_code = str(it.get("cr_code") or it.get("reclaimed_cr_code") or "").strip().upper()
            ad_name = str(it.get("ad_name") or it.get("meta_ad_name") or it.get("campaign_name_raw") or "").strip()
            if (not ad_id and not ad_name) or not cr_code:
                continue
            global_cr_id = f"{site_id}_{cr_code}"
            exists = self.con.execute("SELECT 1 FROM creatives_vault WHERE global_cr_id = ?", (global_cr_id,)).fetchone()
            if not exists:
                continue
            synthetic_key = ad_id or f"NAME::{ad_name}"
            self.con.execute(
                """
                INSERT INTO store_reclaimed_ads_map (site_id, meta_ad_id, meta_ad_name, reclaimed_cr_code, global_cr_id, synced_at_gmt)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(site_id, meta_ad_id) DO UPDATE SET
                    meta_ad_name = COALESCE(NULLIF(excluded.meta_ad_name,''), meta_ad_name),
                    reclaimed_cr_code = excluded.reclaimed_cr_code,
                    global_cr_id = excluded.global_cr_id,
                    synced_at_gmt = excluded.synced_at_gmt
                """,
                (site_id, synthetic_key, ad_name, cr_code, global_cr_id, now),
            )
            synced_count += 1
            cur = self.con.execute(
                """
                UPDATE ad_insights_snapshots
                SET global_cr_id = ?,
                    is_unregistered_wild = 0,
                    cohort_mode = CASE
                        WHEN COALESCE(cohort_mode, '') = 'legacy_unverified' AND UPPER(COALESCE(country_code, 'US')) IN ('US', 'PR') THEN 'standard_abo'
                        ELSE COALESCE(NULLIF(cohort_mode, ''), 'standard_abo')
                    END
                WHERE site_id = ?
                  AND (
                      (? != '' AND ad_id = ?)
                      OR (
                          ? = ''
                          AND ? != ''
                          AND (COALESCE(ad_id, '') = '' OR is_unregistered_wild = 1)
                          AND COALESCE(NULLIF(ad_name, ''), campaign_name_raw) = ?
                      )
                  )
                  AND (COALESCE(global_cr_id, '') != ? OR is_unregistered_wild = 1)
                """,
                (global_cr_id, site_id, ad_id, ad_id, ad_id, ad_name, ad_name, global_cr_id),
            )
            direct_backfilled += max(0, int(cur.rowcount or 0))

        from ..ingestors.store_sync import ingest_store_bridge_payload, reconcile_all_attributions

        self.con.commit()
        rec = reconcile_all_attributions(self.con, site_id=site_id)
        backfilled_ads = direct_backfilled + int(rec.get("stitched_ad_snapshots") or 0)
        backfilled_orders = int(rec.get("stitched_orders") or 0)
        return {
            "ok": True,
            "site_id": site_id,
            "synced_mappings": synced_count,
            "reclaimed_count": backfilled_ads,
            "backfilled_ad_snapshots": backfilled_ads,
            "backfilled_orders": backfilled_orders,
            "reconciliation": rec,
        }

    # 5. GET /api/v1/ad-brain/sites/{site_id}/pull (or WordPress `/wp-json/adbrain-bridge/v1/pull`)
    def pull_adbrain_bridge(
        self,
        site_id: str,
        *,
        override_payload: dict[str, Any] | None = None,
        days: int = 7,
    ) -> dict[str, Any]:
        """Pull live `AdBrain_Bridge` truth (`valid_visitors`, 4-tier `intent`, `cashier`, 15-D `profiles`, `ads_map`, `orders`)
        from the independent store and weld it into local SQLite via `reconcile_all_attributions`.
        """
        from ..ingestors.store_sync import ingest_store_bridge_payload

        site = self.reg.get_site(site_id)
        if not site:
            raise ValueError(f"未知站点: {site_id}")

        if override_payload is not None:
            res = ingest_store_bridge_payload(self.reg, site_id, override_payload)
            res["bridge_mode"] = "DIRECT_PAYLOAD"
            return res

        if not self._is_mock_for_site(site):
            base = site["store_api_base_url"].rstrip("/")
            sig = compute_hmac_signature(site["store_api_hmac_secret"], f"{site_id}:{days}".encode("utf-8"))
            candidate_urls = [
                f"{base}/api/v1/ad-brain/sites/{site_id}/pull?days={days}",
                f"{base}/wp-json/adbrain-bridge/v1/pull?site_id={site_id}&days={days}",
            ]
            last_err: Exception | None = None
            for url in candidate_urls:
                try:
                    resp = httpx.get(
                        url,
                        headers={"X-AdBrain-Signature": sig},
                        timeout=self.settings.store_link_api_timeout,
                    )
                    resp.raise_for_status()
                    body = resp.json()
                    data = body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else body
                    if isinstance(data, dict):
                        res = ingest_store_bridge_payload(self.reg, site_id, data)
                        res["bridge_mode"] = "LIVE_STORE_BRIDGE"
                        return res
                except Exception as exc:
                    last_err = exc
            if self.settings.store_link_api_mode == "live" and last_err is not None:
                raise last_err

        # Mock / offline mode: check if mock state has queued bridge data, then reconcile
        state = self._load_mock_state()
        mock_bridge = (state.get("sites", {}).get(site_id) or {}).get("bridge_snapshot") or {}
        res = ingest_store_bridge_payload(self.reg, site_id, mock_bridge if isinstance(mock_bridge, dict) else {})
        res["bridge_mode"] = "MOCK_BRIDGE_RECONCILE"
        return res
