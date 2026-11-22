"""Offline External Ad Library Batch Ingestor (`app/ingestors/meta_adlib_ingestor.py`).
Unified onto `intel_creatives` (Single External Competitor Table — zero dead legacy tables!):
- 100% OFFLINE file import ONLY (zero direct HTTP scraping to Meta / FB domains).
- Supports Apify JSON/CSV, Klipio ZIP/CSV, AdsLeadz ZIP/CSV, AdScoop, and open-source parser exports.
- Computes `days_running`, `phash` variant folding (`collation_count` sum), and longevity tiering:
  * `EVERGREEN_WINNER`: `is_active = 1` and (`days_running >= 30` or (`days_running >= 21` and `collation_count >= 5`))
  * `SCALING_POTENTIAL`: `is_active = 1` and (`days_running >= 14` or `collation_count >= 3`)
  * `SHORT_LIVED_CHURN`: `is_active = 0` and `days_running < 7` (stored with `archived = 1` as contrast sample)
  * `OBSERVING`: everything else.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from PIL import Image, ImageDraw

from ..config.dynamic_registry import utc_now_iso
from ..settings import AppSettings
from ..utils.image_hash import compute_bytes_md5_and_phash, phash_similarity
from ..utils.table_reader import TableParseError, decode_bytes_robust, parse_float, read_csv_bytes


def _parse_any_date(val: Any) -> datetime | None:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        ts = float(val)
        if ts > 1e12:
            ts /= 1000.0
        if ts > 1e8:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        return None
    s = str(val).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{10,13}", s):
        ts = float(s)
        if ts > 1e12:
            ts /= 1000.0
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y"):
        try:
            return datetime.strptime(s[:19], fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _parse_bool_active(val: Any, end_date_dt: datetime | None) -> int:
    if isinstance(val, bool):
        return 1 if val else 0
    if isinstance(val, (int, float)):
        return 1 if int(val) != 0 else 0
    s = str(val or "").strip().lower()
    if s in {"1", "true", "yes", "active", "running", "在投", "运行中"}:
        return 1
    if s in {"0", "false", "no", "inactive", "stopped", "paused", "已停投", "已关停"}:
        return 0
    return 0 if end_date_dt is not None else 1


def classify_longevity_tier(is_active: int, days_running: int, collation_count: int) -> str:
    if is_active == 1 and (days_running >= 30 or (days_running >= 21 and collation_count >= 5)):
        return "EVERGREEN_WINNER"
    if is_active == 1 and (days_running >= 14 or collation_count >= 3):
        return "SCALING_POTENTIAL"
    if is_active == 0 and days_running < 7:
        return "SHORT_LIVED_CHURN"
    return "OBSERVING"


def _detect_source_tool(raw_item: dict[str, Any], hint: str = "") -> str:
    if hint and hint.upper() != "AUTO":
        return hint.upper()
    keys = {k.lower() for k in raw_item.keys()}
    if "adarchiveid" in keys or "totalactivetime" in keys or "collationcount" in keys:
        return "APIFY"
    if "image_file" in keys or "klipio" in str(raw_item).lower():
        return "KLIPIO"
    if "image_name" in keys or ("ad_text" in keys and "link_url" in keys):
        return "ADSLEADZ"
    if "adscoop" in str(raw_item).lower():
        return "ADSCOOP"
    return "OFFLINE_IMPORT"


def _synthesize_placeholder_card_png(ad_id: str, page_name: str, headline: str) -> bytes:
    """Create a deterministic offline card thumbnail when text-only CSV/JSON exports omit image files."""
    digest = hashlib.md5(f"{ad_id}|{page_name}|{headline}".encode("utf-8")).digest()
    im = Image.new("RGB", (360, 360), (24 + digest[0] % 48, 38 + digest[1] % 56, 68 + digest[2] % 64))
    draw = ImageDraw.Draw(im)
    draw.rectangle([24, 24, 336, 336], outline=(148, 163, 184), width=2)
    draw.rectangle([42, 62, 318, 152], fill=(241, 245, 249))
    draw.rectangle([62, 184, 298, 292], fill=(37 + digest[3] % 90, 99, 195))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _normalize_adlib_record(raw: dict[str, Any], source_hint: str = "AUTO", now_dt: datetime | None = None) -> dict[str, Any]:
    now = now_dt or datetime.now(timezone.utc)
    snap = raw.get("snapshot") if isinstance(raw.get("snapshot"), dict) else {}
    flat = {**snap, **raw}

    def pick(*names: str, default: Any = "") -> Any:
        lower_map = {str(k).lower(): v for k, v in flat.items()}
        for n in names:
            if n in flat and flat[n] not in (None, ""):
                return flat[n]
            ln = n.lower()
            if ln in lower_map and lower_map[ln] not in (None, ""):
                return lower_map[ln]
        return default

    ad_id = str(pick("adArchiveId", "ad_archive_id", "archive_id", "ad_id", "id", "library_id", default="")).strip()
    page_name = str(pick("pageName", "page_name", "advertiser", "brand", "page", default="Unknown Advertiser")).strip()
    body = pick("adContent", "ad_content", "ad_text", "body", "primary_text", "creative_body", "text", default="")
    if isinstance(body, dict):
        body = body.get("text") or body.get("markup") or json.dumps(body, ensure_ascii=False)
    body = str(body or "").strip()

    title = str(pick("adTitle", "ad_title", "title", "headline", "link_title", default="")).strip()
    desc = str(pick("adDescription", "ad_description", "description", "link_description", default="")).strip()
    cta = str(pick("adCallToActionType", "cta_type", "cta", "call_to_action", default="SHOP_NOW")).strip()
    link_url = str(pick("linkUrl", "link_url", "landing_url", "url", "website", default="")).strip()
    country = str(pick("country", "country_code", "reachedCountries", default="US")).strip().upper()
    if country.startswith("["):
        country = "US"
    country = country[:4] or "US"

    img_urls: list[str] = []
    raw_imgs = pick("imageUrls", "image_urls", "images", "image_url", "image", default=[])
    if isinstance(raw_imgs, str):
        if raw_imgs.startswith("["):
            try:
                raw_imgs = json.loads(raw_imgs)
            except ValueError:
                raw_imgs = [raw_imgs]
        else:
            raw_imgs = [u.strip() for u in raw_imgs.split(",") if u.strip()]
    if isinstance(raw_imgs, list):
        for u in raw_imgs:
            if isinstance(u, str) and u.strip():
                img_urls.append(u.strip())
            elif isinstance(u, dict):
                cand = u.get("original_image_url") or u.get("resized_image_url") or u.get("url")
                if cand:
                    img_urls.append(str(cand))
    cards = flat.get("cards")
    if isinstance(cards, list):
        for c in cards:
            if isinstance(c, dict):
                if c.get("original_image_url"):
                    img_urls.append(str(c["original_image_url"]))
                if not title and c.get("title"):
                    title = str(c["title"])
                if not body and c.get("body"):
                    body = str(c["body"])

    image_file_ref = str(pick("image_file", "image_name", "local_image", "filename", default="")).strip()
    start_dt = _parse_any_date(pick("startDate", "start_date", "startDateFormatted", "ad_delivery_start_time", "created_at", default=""))
    end_dt = _parse_any_date(pick("endDate", "end_date", "endDateFormatted", "ad_delivery_stop_time", default=""))
    is_active = _parse_bool_active(pick("isActive", "is_active", "status", "active", default=""), end_dt)

    explicit_days = pick("days_running", "daysRunning", "active_days", default=None)
    total_active_sec = pick("totalActiveTime", "total_active_time", default=None)
    if explicit_days is not None and str(explicit_days).strip() != "":
        days_running = max(0, int(round(parse_float(explicit_days))))
    elif total_active_sec is not None and parse_float(total_active_sec) > 0:
        sec_val = parse_float(total_active_sec)
        days_running = max(1, int(round(sec_val / 86400.0))) if sec_val > 500 else int(round(sec_val))
    elif start_dt is not None:
        ref_end = now if (is_active == 1 or end_dt is None) else end_dt
        days_running = max(0, int((ref_end - start_dt).total_seconds() // 86400))
    else:
        days_running = 0

    collation = max(1, int(round(parse_float(pick("collationCount", "collation_count", "duplicates", "ad_count", default=1), default=1.0))))
    if not ad_id:
        seed = f"{page_name}|{title}|{body[:80]}|{start_dt.isoformat() if start_dt else ''}"
        ad_id = "adlib_" + hashlib.md5(seed.encode("utf-8")).hexdigest()[:12]

    tier = classify_longevity_tier(is_active, days_running, collation)
    landing_domain = ""
    if link_url:
        try:
            landing_domain = (urlparse(link_url if "://" in link_url else f"https://{link_url}").hostname or "").lower().removeprefix("www.")
        except ValueError:
            landing_domain = ""

    return {
        "ad_archive_id": ad_id,
        "source_tool": _detect_source_tool(flat, source_hint),
        "page_name": page_name,
        "country_code": country,
        "ad_content": body,
        "ad_title": title,
        "ad_description": desc,
        "cta_type": cta,
        "link_url": link_url,
        "landing_domain": landing_domain,
        "image_urls": img_urls[:6],
        "image_file_ref": image_file_ref,
        "start_date": start_dt.strftime("%Y-%m-%d") if start_dt else "",
        "end_date": end_dt.strftime("%Y-%m-%d") if end_dt else "",
        "is_active": is_active,
        "days_running": days_running,
        "collation_count": collation,
        "longevity_tier": tier,
    }


def ingest_adlib_file_bytes(
    settings: AppSettings,
    con: sqlite3.Connection,
    raw_bytes: bytes,
    filename: str = "competitor_ads.json",
    source_tool: str = "AUTO",
) -> dict[str, Any]:
    """Offline ingest JSON / CSV / ZIP export from external Ad Library tools directly into `intel_creatives`."""
    ext = Path(filename or "ads.json").suffix.lower()
    raw_records: list[dict[str, Any]] = []
    zip_images: dict[str, bytes] = {}

    if ext == ".zip" or raw_bytes.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                for name in zf.namelist():
                    low = name.lower()
                    if low.endswith("/") or "__macosx" in low:
                        continue
                    data = zf.read(name)
                    if low.endswith(".json"):
                        txt, _ = decode_bytes_robust(data)
                        parsed = json.loads(txt)
                        if isinstance(parsed, list):
                            raw_records.extend(x for x in parsed if isinstance(x, dict))
                        elif isinstance(parsed, dict):
                            arr = parsed.get("items") or parsed.get("ads") or parsed.get("data") or [parsed]
                            raw_records.extend(x for x in arr if isinstance(x, dict))
                    elif low.endswith(".csv"):
                        _, rows, _ = read_csv_bytes(data)
                        raw_records.extend(rows)
                    elif low.endswith((".png", ".jpg", ".jpeg", ".webp")):
                        zip_images[Path(name).name.lower()] = data
        except zipfile.BadZipFile as exc:
            raise TableParseError("无效的 ZIP 压缩包文件") from exc
    elif ext == ".json" or raw_bytes.lstrip().startswith((b"[", b"{")):
        txt, _ = decode_bytes_robust(raw_bytes)
        try:
            parsed = json.loads(txt)
        except ValueError as exc:
            raise TableParseError(f"JSON 格式解析失败: {exc}") from exc
        if isinstance(parsed, list):
            raw_records = [x for x in parsed if isinstance(x, dict)]
        elif isinstance(parsed, dict):
            arr = parsed.get("items") or parsed.get("ads") or parsed.get("data") or [parsed]
            raw_records = [x for x in arr if isinstance(x, dict)]
    else:
        _, rows, _ = read_csv_bytes(raw_bytes)
        raw_records = rows

    if not raw_records:
        raise TableParseError("文件中未解析出任何竞品广告记录，请检查导出格式是否为 Apify / Klipio / AdsLeadz JSON/CSV/ZIP")

    offline_dir = settings.intel_media_dir / "offline"
    offline_dir.mkdir(parents=True, exist_ok=True)
    now = utc_now_iso()

    existing_phashes: list[tuple[int, str, str]] = [
        (int(r["id"]), str(r["ext_ad_id"]), str(r["phash"]))
        for r in con.execute("SELECT id, ext_ad_id, phash FROM intel_creatives WHERE phash IS NOT NULL AND phash != ''").fetchall()
    ]

    tier_counts = {"EVERGREEN_WINNER": 0, "SCALING_POTENTIAL": 0, "SHORT_LIVED_CHURN": 0, "OBSERVING": 0}
    imported_cnt = 0
    folded_variants = 0

    for raw in raw_records:
        rec = _normalize_adlib_record(raw, source_hint=source_tool)
        ref_name = Path(rec["image_file_ref"]).name.lower() if rec["image_file_ref"] else ""
        matched_img_bytes = None
        if ref_name and ref_name in zip_images:
            matched_img_bytes = zip_images[ref_name]
        else:
            aid_low = rec["ad_archive_id"].lower()
            for zname, zbytes in zip_images.items():
                if aid_low in zname:
                    matched_img_bytes = zbytes
                    ref_name = zname
                    break

        md5_hex = None
        img_phash = None
        sha256_hex = None
        if matched_img_bytes:
            md5_hex, img_phash = compute_bytes_md5_and_phash(matched_img_bytes)
            sha256_hex = hashlib.sha256(matched_img_bytes).hexdigest()
            if img_phash:
                folded_row_id = None
                for row_id, eid, eph in existing_phashes:
                    if eid != rec["ad_archive_id"] and phash_similarity(img_phash, eph) >= 0.94:
                        folded_row_id = row_id
                        break
                if folded_row_id is not None:
                    row_f = con.execute(
                        "SELECT collation_count, max_running_days, funnel_intel_json FROM intel_creatives WHERE id = ?",
                        (folded_row_id,),
                    ).fetchone()
                    if row_f:
                        new_coll = int(row_f["collation_count"] or 1) + int(rec["collation_count"] or 1)
                        new_days = max(int(row_f["max_running_days"] or 0), int(rec["days_running"] or 0))
                        try:
                            fi = json.loads(row_f["funnel_intel_json"] or "{}")
                        except ValueError:
                            fi = {}
                        is_act = int(fi.get("is_active", 1))
                        fi["longevity_tier"] = classify_longevity_tier(is_act, new_days, new_coll)
                        con.execute(
                            """
                            UPDATE intel_creatives
                            SET collation_count = ?, max_running_days = ?, seen_ads_count = seen_ads_count + 1,
                                funnel_intel_json = ?, last_seen_at = ?
                            WHERE id = ?
                            """,
                            (new_coll, new_days, json.dumps(fi, ensure_ascii=False), now, folded_row_id),
                        )
                    folded_variants += 1
                    continue

        safe_ext = Path(ref_name).suffix if ref_name and Path(ref_name).suffix else ".png"
        safe_id = re.sub(r"[^A-Za-z0-9_\-]", "_", rec["ad_archive_id"])[:48]
        rel_img_path = f"offline/{safe_id}{safe_ext}"
        abs_img_path = settings.intel_media_dir / rel_img_path
        if matched_img_bytes:
            abs_img_path.write_bytes(matched_img_bytes)
            if img_phash:
                existing_phashes.append((-1, rec["ad_archive_id"], img_phash))
        elif not abs_img_path.exists():
            synth = _synthesize_placeholder_card_png(rec["ad_archive_id"], rec["page_name"], rec["ad_title"])
            abs_img_path.write_bytes(synth)
            md5_hex, _ = compute_bytes_md5_and_phash(synth)
            sha256_hex = hashlib.sha256(synth).hexdigest()

        funnel_meta = {
            "longevity_tier": rec["longevity_tier"],
            "is_active": rec["is_active"],
            "ad_description": rec["ad_description"],
            "end_date": rec["end_date"],
            "image_urls": rec["image_urls"],
            "funnel_type": "STOREFRONT_LP" if rec["link_url"] else "INQUIRY_FORM",
            "funnel_badge": "独立站直购" if rec["link_url"] else "外部导入样本",
        }
        archived_flag = 1 if rec["longevity_tier"] == "SHORT_LIVED_CHURN" else 0
        cluster_key = f"adlib:{rec['ad_archive_id']}"

        con.execute(
            """
            INSERT INTO intel_creatives (
                cluster_key, ext_ad_id, provider, keyword, countries_json,
                page_name, landing_domain, link_url, ad_text, headline, cta,
                collation_count, image_path, sha256, md5, phash, started_at,
                max_running_days, seen_ads_count, seen_ad_ids_json,
                funnel_type, funnel_badge, funnel_intel_json,
                ai_tagged, archived, first_seen_at, last_seen_at
            ) VALUES (?, ?, ?, 'OFFLINE_IMPORT', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, 0, ?, ?, ?)
            ON CONFLICT(cluster_key) DO UPDATE SET
                provider = excluded.provider,
                page_name = excluded.page_name,
                ad_text = COALESCE(NULLIF(excluded.ad_text, ''), intel_creatives.ad_text),
                headline = COALESCE(NULLIF(excluded.headline, ''), intel_creatives.headline),
                max_running_days = MAX(intel_creatives.max_running_days, excluded.max_running_days),
                collation_count = MAX(intel_creatives.collation_count, excluded.collation_count),
                funnel_intel_json = excluded.funnel_intel_json,
                archived = excluded.archived,
                last_seen_at = excluded.last_seen_at
            """,
            (
                cluster_key,
                rec["ad_archive_id"],
                rec["source_tool"],
                json.dumps([rec["country_code"]], ensure_ascii=False),
                rec["page_name"],
                rec["landing_domain"],
                rec["link_url"],
                rec["ad_content"],
                rec["ad_title"],
                rec["cta_type"],
                rec["collation_count"],
                rel_img_path,
                sha256_hex,
                md5_hex,
                img_phash,
                rec["start_date"],
                rec["days_running"],
                json.dumps([rec["ad_archive_id"]], ensure_ascii=False),
                funnel_meta["funnel_type"],
                funnel_meta["funnel_badge"],
                json.dumps(funnel_meta, ensure_ascii=False),
                archived_flag,
                now,
                now,
            ),
        )
        tier_counts[rec["longevity_tier"]] = tier_counts.get(rec["longevity_tier"], 0) + 1
        imported_cnt += 1

    con.commit()
    return {
        "ok": True,
        "filename": filename,
        "imported_count": imported_cnt,
        "folded_duplicate_variants": folded_variants,
        "tier_breakdown": tier_counts,
        "eligible_for_tagging": tier_counts["EVERGREEN_WINNER"] + tier_counts["SCALING_POTENTIAL"] + tier_counts["SHORT_LIVED_CHURN"],
        "skipped_observing_noise": tier_counts["OBSERVING"],
    }
