"""Legacy Historical CSV & Creative Image Archive Importer + Lossless Cohort Migrator
(`app/ingestors/legacy_archive_importer.py`).

Supports:
1. Scanning `D:\\Ad Brain\\legacy_import\\{creatives,csv}` (or any supplied folder / zip) with full Chinese/English
   Meta CSV column compatibility, registering 100% of historical original images (`file_md5` + `phash_64` + L1/L2B),
   matching campaign/ad names to creative codes or filenames, and classifying into the 4 PRD Chapter 二 cohorts.
2. Losslessly reconciling existing pre-AI records in `data/ad_brain_v3.sqlite` (including completing any unstaged
   real creative images from `Desktop\\data` if present) and generating the plain-language 《存量数据分仓体检清单》.
"""
from __future__ import annotations

import json
import re
import sqlite3
import zipfile
from pathlib import Path
from typing import Any

from ..config.dynamic_registry import DynamicRegistry, utc_now_iso
from ..engines.horse_race_engine import (
    compute_image_color_signature,
    infer_l1_and_l2b_features,
    reclassify_legacy_cohorts_and_audit,
)
from ..settings import AppSettings
from ..utils.image_hash import compute_bytes_md5_and_phash
from .fb_csv_parser import CR_CODE_RE, ingest_meta_csv_bytes, strip_copy_suffix

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _stage_legacy_image_bytes(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    site_id: str,
    store_cr_code: str,
    image_bytes: bytes,
    out_filename: str,
    primary_text: str = "(历史存量归档素材)",
    target_country: str = "US",
    created_by_user_id: str | None = None,
) -> str:
    """Write image to `uploads/legacy_creatives/`, compute MD5 + 64-bit pHash + color signature, and upsert `creatives_vault`."""
    cr_dir = settings.uploads_dir / "real_creatives"
    cr_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", out_filename)
    dst = cr_dir / safe_name
    if not dst.exists():
        dst.write_bytes(image_bytes)

    rel_path = str(dst.relative_to(settings.root_dir))
    md5_hex, phash_hex = compute_bytes_md5_and_phash(image_bytes)
    csig_json = json.dumps(compute_image_color_signature(image_bytes))
    inferred = infer_l1_and_l2b_features(primary_text, "")
    global_cr_id = f"{site_id}_{store_cr_code.upper()}"
    now = utc_now_iso()

    con.execute(
        """
        INSERT INTO creatives_vault (
            global_cr_id, site_id, store_cr_code, created_by_user_id, target_country, media_type, post_format,
            file_path, file_md5, image_phash, color_signature_json, primary_text, headline_text, description_text,
            page_name_used, hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
            tracking_url, lifecycle_state, cohort_mode, concept_id,
            l1_product_line, l1_offer_structure, l1_target_tier,
            l2b_product_display, l2b_scene_setting, l2b_layout_type, l2b_selling_points_json,
            alpha_score, created_at
        ) VALUES (
            ?, ?, ?, ?, ?, 'STATIC_IMAGE', 'PHOTO_POST',
            ?, ?, ?, ?, ?, '', '',
            'Official Store', '现货库存', '单图', '纯度', '英文', 'CATEGORY', 'all-peptides',
            ?, 'RETIRED', 'legacy_unverified', ?,
            ?, ?, ?,
            ?, ?, ?, ?,
            50.0, ?
        )
        ON CONFLICT(global_cr_id) DO UPDATE SET
            file_path = excluded.file_path,
            file_md5 = excluded.file_md5,
            image_phash = excluded.image_phash,
            color_signature_json = excluded.color_signature_json
        """,
        (
            global_cr_id,
            site_id,
            store_cr_code.upper(),
            created_by_user_id,
            target_country.upper(),
            rel_path,
            md5_hex,
            phash_hex or "0000000000000000",
            csig_json,
            primary_text,
            f"https://store.local/collections/all?cr={store_cr_code.upper()}",
            inferred["concept_id"],
            inferred["l1_product_line"],
            inferred["l1_offer_structure"],
            inferred["l1_target_tier"],
            inferred["l2b_product_display"],
            inferred["l2b_scene_setting"],
            inferred["l2b_layout_type"],
            json.dumps(inferred["l2b_selling_points"], ensure_ascii=False),
            now,
        ),
    )
    return global_cr_id


def import_legacy_folder(
    settings: AppSettings,
    con: sqlite3.Connection,
    legacy_dir: Path,
    *,
    default_site_id: str | None = None,
) -> dict[str, Any]:
    """Scan `legacy_dir/{creatives,csv}` (and nested zips), stage all images with MD5+pHash, ingest CSVs, and classify into 4 cohorts."""
    reg = DynamicRegistry(con)
    sites = reg.list_sites(active_only=True)
    fallback_site = default_site_id or (sites[0]["site_id"] if sites else "s0008")
    known_site_ids = {s["site_id"].lower(): s["site_id"] for s in sites}

    imported_cr_ids: list[str] = []
    stem_to_cr: dict[tuple[str, str], str] = {}
    seq_counter = 800

    def _infer_site(path_str: str) -> str:
        low = path_str.lower()
        for sid_low, sid_real in known_site_ids.items():
            if sid_low in low:
                return sid_real
        if any(k in low for k in ("老毛", "lm", "239158", "fs_5", "1031-24")):
            return "s0009" if "s0009" in known_site_ids else fallback_site
        if any(k in low for k in ("光辉", "gh", "237209", "1028-12", "fs_2", "fs_3", "fs_-_")):
            return "s0008" if "s0008" in known_site_ids else fallback_site
        return fallback_site

    creatives_sub = legacy_dir / "creatives" if (legacy_dir / "creatives").exists() else legacy_dir
    csv_sub = legacy_dir / "csv" if (legacy_dir / "csv").exists() else legacy_dir

    # 1. Ingest all raw image files & zip archives under `creatives_sub`
    image_entries: list[tuple[str, str, bytes]] = []
    if creatives_sub.exists():
        for fp in sorted(creatives_sub.rglob("*")):
            if not fp.is_file():
                continue
            ext = fp.suffix.lower()
            if ext in IMAGE_EXTS:
                image_entries.append((str(fp.relative_to(legacy_dir)), fp.name, fp.read_bytes()))
            elif ext == ".zip":
                with zipfile.ZipFile(fp) as zf:
                    for zi in zf.infolist():
                        if not zi.is_dir() and Path(zi.filename).suffix.lower() in IMAGE_EXTS:
                            image_entries.append((f"{fp.name}/{zi.filename}", Path(zi.filename).name, zf.read(zi.filename)))

    for rel_hint, fname, raw_b in image_entries:
        sid = _infer_site(rel_hint)
        m_code = CR_CODE_RE.search(fname)
        if m_code:
            cr_code = m_code.group(1).upper()
        else:
            seq_counter += 1
            cr_code = f"C{seq_counter:04d}"
        gid = _stage_legacy_image_bytes(
            settings,
            con,
            site_id=sid,
            store_cr_code=cr_code,
            image_bytes=raw_b,
            out_filename=f"leg_{sid}_{fname}",
        )
        imported_cr_ids.append(gid)
        stem_clean = Path(fname).stem.strip().lower()
        stem_to_cr[(sid, stem_clean)] = gid

    # 2. Ingest all CSV / XLSX files under `csv_sub`
    csv_receipts: list[dict[str, Any]] = []
    if csv_sub.exists():
        for cfp in sorted(csv_sub.rglob("*")):
            if cfp.is_file() and cfp.suffix.lower() in {".csv", ".xlsx", ".tsv"}:
                sid = _infer_site(str(cfp.relative_to(legacy_dir)))
                rec = ingest_meta_csv_bytes(
                    con,
                    cfp.read_bytes(),
                    site_id=sid,
                    filename=cfp.name,
                    allow_incomplete_columns=True,
                )
                csv_receipts.append(rec)

                # Match unbound wild rows whose stripped campaign/ad name matches a creative filename stem!
                wilds = con.execute(
                    "SELECT snapshot_id, campaign_name_raw, ad_name FROM ad_insights_snapshots WHERE batch_id = ? AND is_unregistered_wild = 1",
                    (rec["batch_id"],),
                ).fetchall()
                for wr in wilds:
                    base_c = strip_copy_suffix(wr["campaign_name_raw"] or "").lower()
                    ad_n = strip_copy_suffix(wr["ad_name"] or "").lower()
                    hit_gid = stem_to_cr.get((sid, ad_n)) or stem_to_cr.get((sid, base_c))
                    if hit_gid:
                        con.execute(
                            "UPDATE ad_insights_snapshots SET global_cr_id = ?, is_unregistered_wild = 0 WHERE snapshot_id = ?",
                            (hit_gid, wr["snapshot_id"]),
                        )
    con.commit()

    audit = reclassify_legacy_cohorts_and_audit(
        reg,
        legacy_cr_ids=imported_cr_ids if imported_cr_ids else None,
        treat_all_existing_as_legacy=not bool(imported_cr_ids),
        root_dir=settings.root_dir,
    )
    audit["imported_images_from_folder"] = len(imported_cr_ids)
    audit["imported_csv_files_from_folder"] = len(csv_receipts)
    return audit


def reconcile_and_migrate_workspace_legacy_data(
    settings: AppSettings,
    con: sqlite3.Connection,
    *,
    desktop_data_dir: Path | None = Path(r"C:\Users\Administrator\Desktop\data"),
) -> dict[str, Any]:
    """Losslessly reconcile pre-AI historical VialCove data in `ad_brain_v3.sqlite`:
    - Stages any unstaged real creative original images (`FS_3/2.jpg`, `老毛/88bbe5...jpg`) so 100% of the 12 real
      creative images have `MD5 + pHash_64` in `creatives_vault`;
    - Aligns campaign series bindings (`新广告01%` -> `s0008_C0102`, `FS_3` `1%`/`2%` -> `s0008_C0107`/`s0008_C0108`,
      leaving `001` with `HK` rows as unbound `legacy_unverified`);
    - Imports `D:\\Ad Brain\\legacy_import` as well if present;
    - Runs `reclassify_legacy_cohorts_and_audit` and returns the human-readable 《存量数据分仓体检清单》.
    """
    reg = DynamicRegistry(con)
    now = utc_now_iso()

    # 1. If `Desktop\data` is present on this machine and `s0008` / `s0009` exist, ensure all 12 real images & exact bindings are complete
    site_ids_present = {r["site_id"] for r in con.execute("SELECT site_id FROM sites").fetchall()}
    if desktop_data_dir and desktop_data_dir.exists() and {"s0008", "s0009"}.issubset(site_ids_present):
        z_fs3_path = desktop_data_dir / "data" / "FS_3.zip"
        z_mao_path = desktop_data_dir / "data" / "老毛.zip"
        if z_fs3_path.exists():
            with zipfile.ZipFile(z_fs3_path) as z_fs3:
                if "FS_3/2.jpg" in z_fs3.namelist():
                    _stage_legacy_image_bytes(
                        settings,
                        con,
                        site_id="s0008",
                        store_cr_code="C0108",
                        image_bytes=z_fs3.read("FS_3/2.jpg"),
                        out_filename="gh_fs3_2.jpg",
                        primary_text="VialCove Direct Factory Research Peptides — Verified >=99% Purity, Cold-Chain US & PR Dispatch.",
                        target_country="PR",
                        created_by_user_id="u_gh",
                    )
        if z_mao_path.exists():
            with zipfile.ZipFile(z_mao_path) as z_mao:
                if "老毛/88bbe5a20d1dc62ede8bcf4536743ce2.jpg" in z_mao.namelist():
                    _stage_legacy_image_bytes(
                        settings,
                        con,
                        site_id="s0009",
                        store_cr_code="C0204",
                        image_bytes=z_mao.read("老毛/88bbe5a20d1dc62ede8bcf4536743ce2.jpg"),
                        out_filename="lm_88bbe5.jpg",
                        primary_text="VialCove Wholesale Peptide Selection — Direct Online Restock & COA Verified.",
                        target_country="US",
                        created_by_user_id="u_lm",
                    )

        # Fix historical campaign bindings so `001` (which ran HK tests without a matching image) is properly unbound wild -> `legacy_unverified`,
        # while `新广告01%` binds to `新广告001.png` (`s0008_C0102`), and `FS_3` `1%` / `2%` bind to `FS_3/1.jpg` (`s0008_C0107`) & `FS_3/2.jpg` (`s0008_C0108`)!
        con.execute(
            """
            UPDATE ad_insights_snapshots
            SET global_cr_id = NULL, is_unregistered_wild = 1, cohort_mode = 'legacy_unverified'
            WHERE site_id = 's0008' AND ad_account_id IN ('CL26_1028-12', 'FS_3') AND campaign_name_raw LIKE '001%'
            """
        )
        con.execute(
            "DELETE FROM store_reclaimed_ads_map WHERE site_id = 's0008' AND global_cr_id IN ('s0008_C0102', 's0008_C0107')"
        )
        precise_bindings = [
            ("s0008", "CL26_1028-12", "新广告01%", "s0008_C0102"),
            ("s0008", "FS_3", "1%", "s0008_C0107"),
            ("s0008", "FS_3", "2%", "s0008_C0108"),
        ]
        for sid, acc, pat, gid in precise_bindings:
            rows = con.execute(
                "SELECT snapshot_id, ad_id FROM ad_insights_snapshots WHERE site_id = ? AND ad_account_id = ? AND campaign_name_raw LIKE ?",
                (sid, acc, pat),
            ).fetchall()
            for mr in rows:
                con.execute(
                    "UPDATE ad_insights_snapshots SET global_cr_id = ?, is_unregistered_wild = 0 WHERE snapshot_id = ?",
                    (gid, mr["snapshot_id"]),
                )
                if mr["ad_id"]:
                    con.execute(
                        "INSERT OR REPLACE INTO store_reclaimed_ads_map (site_id, meta_ad_id, reclaimed_cr_code, global_cr_id, synced_at_gmt) VALUES (?, ?, ?, ?, ?)",
                        (sid, mr["ad_id"], gid.split("_")[-1], gid, now),
                    )
        con.commit()

    # 2. Also check `D:\Ad Brain\legacy_import` if the user placed extra files there
    legacy_import_dir = settings.root_dir / "legacy_import"
    if legacy_import_dir.exists() and any(legacy_import_dir.rglob("*")):
        return import_legacy_folder(settings, con, legacy_import_dir)

    # 3. Reclassify all existing pre-AI historical records and generate full audit report
    return reclassify_legacy_cohorts_and_audit(
        reg,
        treat_all_existing_as_legacy=True,
        root_dir=settings.root_dir,
    )
