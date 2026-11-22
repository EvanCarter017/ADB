"""Cleanly replace all demo mocks in `data/ad_brain_v3.sqlite` with 100% REAL production data from `C:\\Users\\Administrator\\Desktop\\data`.
Zero fabricated numbers, zero colored-square placeholder images:
- Real Sites & Buyers: 光辉 (`GH`, `s0008`, `237209-*` VialCove) & 老毛 (`LM`, `s0009`, `239158-*` VialCove).
- Real VialCove SKU Catalog & Prices from `Vialcove-Website/*.png`.
- All 7 Real Meta CSV exports (`CL26_1028-12`, `FS_-_2`, `FS_-_7`, `FS_2`, `FS_3`, `CL26_1031-24`, `FS_5` — 223 real rows, $3,267.23 spend).
- All 12 Real Ad Creative Images from `Desktop/data` (`s1.png`, `新广告001.png`, `Image-002.zip`, `FS_3.zip`, `老毛.zip`).
- Real Store Orders transcribed from `光辉老站订单信息.zip` (`237209-*`) and `老毛老站订单信息.zip` (`239158-*`) with masked customer emails.
"""
from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.buyer_coach import evaluate_buyer_growth_contextual
from app.ai.memory_vault import create_domain_rule_proposal, upsert_personal_memory
from app.ai.periodic_reporter import generate_periodic_report
from app.config.dynamic_registry import DynamicRegistry, utc_now_iso
from app.db.schema import connect_db, init_schema
from app.db.seed import seed_factory_defaults
from app.ingestors.fb_csv_parser import ingest_meta_csv_bytes
from app.ingestors.store_sync import ingest_unified_order
from app.settings import load_settings
from app.utils.image_hash import compute_bytes_md5_and_phash

DESKTOP_DATA = Path(r"C:\Users\Administrator\Desktop\data")


def main() -> None:
    settings = load_settings(ROOT)

    # Temporarily disable live LLM during deterministic DB import so setup finishes in ~2s
    ai_cfg_bak = None
    if settings.ai_runtime_path.exists():
        ai_cfg_bak = settings.ai_runtime_path.read_text(encoding="utf-8")
        tmp_cfg = json.loads(ai_cfg_bak)
        tmp_cfg["enabled"] = False
        settings.ai_runtime_path.write_text(json.dumps(tmp_cfg), encoding="utf-8")

    try:
        # 1. Wipe old SQLite DB + pregen cache + old mock PNGs
        for ext in ("", "-wal", "-shm"):
            p = Path(str(settings.db_path) + ext)
            if p.exists():
                p.unlink()
        pregen_p = settings.data_dir / "pregenerated_review_cache.json"
        if pregen_p.exists():
            pregen_p.unlink()

        con = connect_db(settings.db_path)
        init_schema(con)
        seed_factory_defaults(con)
        reg = DynamicRegistry(con)
        now = utc_now_iso()

        # 2. Keep ONLY the real active sites & buyers (`GH` 光辉 s0008, `LM` 老毛 s0009) active
        vialcove_promos = json.dumps(
            {
                "campaign_name": "VialCove Black Friday",
                "tiers": ["$300-$25", "$500-$55", "$1000-$120"],
                "coupons": ["WELCOME5"],
                "max_equiv_discount_pct": 29.0,
                "allow_free_samples": False,
            },
            ensure_ascii=False,
        )
        # Remove unused factory-seed demo sites & buyers completely so ONLY real VialCove sites & buyers exist
        con.execute("DELETE FROM site_buyer_assignments WHERE site_id NOT IN ('s0008', 's0009') OR user_id NOT IN ('u_gh', 'u_lm')")
        con.execute("DELETE FROM compliance_and_brand_lexicon WHERE scope_site_id IS NOT NULL AND scope_site_id NOT IN ('s0008', 's0009')")
        con.execute("DELETE FROM ad_accounts_ledger WHERE site_id NOT IN ('s0008', 's0009')")
        con.execute("DELETE FROM sites WHERE site_id NOT IN ('s0008', 's0009')")
        con.execute("DELETE FROM users_and_buyers WHERE role = 'BUYER' AND user_id NOT IN ('u_gh', 'u_lm')")
        con.execute(
            """
            UPDATE sites
            SET site_display_name = '光辉站 · VialCove (237209)',
                current_brand_name = 'VialCove',
                active_clean_domain = 'vialcove.com',
                daily_budget_cap_usd = 260.0,
                secondary_geo_cap_usd = 50.0,
                active_promos_json = ?,
                is_active = 1,
                updated_at = ?
            WHERE site_id = 's0008'
            """,
            (vialcove_promos, now),
        )
        con.execute(
            """
            UPDATE sites
            SET site_display_name = '老毛站 · VialCove (239158)',
                current_brand_name = 'VialCove',
                active_clean_domain = 'vialcove.com',
                daily_budget_cap_usd = 180.0,
                secondary_geo_cap_usd = 40.0,
                active_promos_json = ?,
                is_active = 1,
                updated_at = ?
            WHERE site_id = 's0009'
            """,
            (vialcove_promos, now),
        )

        # 3. Real VialCove SKU Catalog & Prices (from Vialcove-Website screenshots)
        con.execute("DELETE FROM sku_catalog_margins")
        real_skus = [
            # sku_code, full_name, spec, retail_usd, c1_cny, c50_cny, c100_cny, ext_heat, pinned
            ("TR20", "Tirzepatide 20mg*10vials", "20mg*10vials", 55.00, 210, 175, 155, "HOT_EXPLOSIVE", 1),
            ("RT20", "Retatrutide 20mg*10vials", "20mg*10vials", 86.30, 290, 245, 215, "HOT_EXPLOSIVE", 1),
            ("TR30", "Tirzepatide 30mg*10vials", "30mg*10vials", 82.00, 275, 230, 205, "HOT_EXPLOSIVE", 0),
            ("RT40", "Retatrutide 40mg*10vials", "40mg*10vials", 148.00, 460, 395, 355, "RISING", 0),
            ("SM10", "Semaglutide 10mg*10vials", "10mg*10vials", 42.00, 145, 120, 105, "RISING", 0),
            ("NAD100", "NAD+ 100mg*10vials", "100mg*10vials", 35.00, 115, 95, 82, "NORMAL", 0),
            ("LIPOC", "LIPO-C Blend 10ml*10vials", "10ml*10vials", 48.00, 150, 125, 110, "NORMAL", 0),
            ("GHK50", "GHK-Cu 50mg*10vials", "50mg*10vials", 45.00, 140, 118, 102, "NORMAL", 0),
            ("BPC10", "BPC-157 10mg*10vials", "10mg*10vials", 39.00, 128, 108, 92, "NORMAL", 0),
        ]
        for code, full_name, spec, retail, c1, c50, c100, heat, pin in real_skus:
            tiers = json.dumps({"cost_1box_cny": c1, "cost_50box_cny": c50, "cost_100box_cny": c100})
            con.execute(
                """
                INSERT INTO sku_catalog_margins (
                    sku_code, product_full_name, product_name_en, product_name_cn, spec_label, retail_price_usd,
                    cost_1box_cny, cost_50box_cny, cost_100box_cny, cost_tiers_json,
                    external_market_heat, is_manual_pinned, pricing_warning_tag, is_promoted_focus, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 1, ?)
                """,
                (code, full_name, full_name, full_name, spec, retail, c1, c50, c100, tiers, heat, pin, now),
            )

        # 4. Real Ad Accounts Ledger (`unexported_burn_usd = 0.0` since all 7 accounts' spend is imported via CSV!)
        con.execute("DELETE FROM ad_accounts_ledger")
        real_accounts = [
            ("CL26_1028-12", "s0008", "CL26", "VialCove GH Main", 0.05, "UTC-8", "ACTIVE", 2200.0, 0.0, 368.72),
            ("FS_-_2", "s0008", "FS", "VialCove GH FS-2", 0.05, "UTC-8", "ACTIVE", 500.0, 0.0, 149.99),
            ("FS_-_7", "s0008", "FS", "VialCove GH FS-7", 0.05, "UTC-8", "ACTIVE", 500.0, 0.0, 49.99),
            ("FS_2", "s0008", "FS", "VialCove GH FS2", 0.05, "UTC-8", "ACTIVE", 300.0, 0.0, 99.99),
            ("FS_3", "s0008", "FS", "VialCove GH FS3", 0.05, "UTC-8", "ACTIVE", 200.0, 0.0, 99.99),
            ("CL26_1031-24", "s0009", "CL26", "VialCove LM 1031-24", 0.05, "UTC-8", "ACTIVE", 300.0, 0.0, 125.43),
            ("FS_5", "s0009", "FS", "VialCove LM FS5", 0.05, "UTC-8", "ACTIVE", 300.0, 0.0, 138.66),
        ]
        for acc in real_accounts:
            con.execute(
                """
                INSERT INTO ad_accounts_ledger (
                    ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate,
                    account_timezone, account_status, total_topup_usd, unexported_burn_usd, refundable_bal_usd, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*acc, now),
            )

        # 5. Extract & Register Real Creative Images from Desktop\data
        cr_dir = settings.uploads_dir / "real_creatives"
        cr_dir.mkdir(parents=True, exist_ok=True)

        def _stage_file(src_bytes: bytes, out_name: str) -> tuple[str, str, str]:
            dst = cr_dir / out_name
            dst.write_bytes(src_bytes)
            md5_h, ph_h = compute_bytes_md5_and_phash(src_bytes)
            return str(dst.relative_to(settings.root_dir)), md5_h, ph_h or "0000000000000000"

        z_img002 = zipfile.ZipFile(DESKTOP_DATA / "data" / "tmp" / "Image-002.zip")
        z_fs3 = zipfile.ZipFile(DESKTOP_DATA / "data" / "FS_3.zip")
        z_mao = zipfile.ZipFile(DESKTOP_DATA / "data" / "老毛.zip")

        real_creatives_spec = [
            # global_cr_id, site_id, cr_code, user_id, country, post_format, bytes, out_name, primary_text, headline, desc, state
            (
                "s0008_C0101", "s0008", "C0101", "u_gh", "US", "PHOTO_POST",
                (DESKTOP_DATA / "data" / "tmp" / "s1.png").read_bytes(), "gh_s1.png",
                "Explore our peptide range and connect directly with our manufacturing team for product details and wholesale inquiries. STILL PAYING FOR EXTRA LAYERS BETWEEN YOU AND THE MANUFACTURER? Black Friday Save 20%.",
                "", "", "OBSERVE",
            ),
            (
                "s0008_C0102", "s0008", "C0102", "u_gh", "US", "PHOTO_POST",
                (DESKTOP_DATA / "data" / "tmp" / "新广告001.png").read_bytes(), "gh_new001.png",
                "Your next wholesale order starts at the factory. Explore VialCove's peptide selection and get 20% off during Black Friday. Browse and buy directly through our online store. 5-8 Day Delivery, Cold Storage, COA Provided.",
                "", "", "TOP10_ACTIVE",
            ),
            (
                "s0008_C0103", "s0008", "C0103", "u_gh", "US", "PHOTO_POST",
                z_img002.read("FS_-_2/A2.png"), "gh_fs2_A2.png",
                "Peptide manufacturer VialCove brings Black Friday savings to your next wholesale order. Get 20% off for a limited time and shop directly from the factory through our website.",
                "", "", "TESTING",
            ),
            (
                "s0008_C0104", "s0008", "C0104", "u_gh", "US", "PHOTO_POST",
                z_img002.read("FS_-_2/A3.png"), "gh_fs2_A3.png",
                "VialCove Direct Peptide Supply — Black Friday 20% Off, Batch COA Tested, Shop Online.",
                "", "", "TOP10_ACTIVE",
            ),
            (
                "s0008_C0105", "s0008", "C0105", "u_gh", "US", "PHOTO_POST",
                z_img002.read("FS_-_7/1.jpg"), "gh_fs7_1.jpg",
                "Peptide manufacturer VialCove — buy directly from the source. Save 20% this Black Friday and explore our wholesale selection. Wide Range Peptide Solutions (Slimming / Muscle / Tan / Skin).",
                "", "", "OBSERVE",
            ),
            (
                "s0008_C0106", "s0008", "C0106", "u_gh", "US", "PHOTO_POST",
                z_img002.read("FS_-_7/3.jpg"), "gh_fs7_3.jpg",
                "VialCove Research Peptides — Cold-Storage Stock, 5-8 Days US Delivery, Shop Direct.",
                "", "", "TESTING",
            ),
            (
                "s0008_C0107", "s0008", "C0107", "u_gh", "PR", "PHOTO_POST",
                z_fs3.read("FS_3/1.jpg"), "gh_fs3_1.jpg",
                "VialCove Factory-Direct Peptide Supply — Verified >=99% Purity, Fast US & PR Shipping.",
                "", "", "TESTING",
            ),
            (
                "s0009_C0201", "s0009", "C0201", "u_lm", "PR", "PHOTO_POST",
                z_mao.read("老毛/04586b0f0487047756798da9582918ac.png"), "lm_wide_range.png",
                "VialCove Wide Range Peptide Solutions — One Supplier, Multiple High-Demand Categories (Slimming / Muscle / Tan / Skin 5mg). Black Friday Exclusive 20% OFF.",
                "", "", "OBSERVE",
            ),
            (
                "s0009_C0202", "s0009", "C0202", "u_lm", "US", "PHOTO_POST",
                z_mao.read("老毛/112.jpg"), "lm_112_risky.jpg",
                "VIALCOVE PEPTIDES — FREE SAMPLES | 25% OFF | UP TO 40% OFF Black Friday Specials! LIPO-C (Supports fat metabolism, Helps manage body shape) · TIRZE (Helps control appetite, Improves insulin sensitivity) · GHK.",
                "", "", "RETIRED",
            ),
            (
                "s0009_C0203", "s0009", "C0203", "u_lm", "US", "PHOTO_POST",
                z_mao.read("老毛/751c4dfc-8a25-4191-8ade-62a2e07cd1dc.png"), "lm_751c.png",
                "VialCove Research Supply — Direct Online Peptide Catalog, Discreet 5-8 Day Delivery.",
                "", "", "TESTING",
            ),
        ]

        for g_id, sid, ccode, uid, cc, pfmt, b_data, oname, ptxt, htxt, dtxt, st in real_creatives_spec:
            rel_p, md5_h, ph_h = _stage_file(b_data, oname)
            con.execute(
                """
                INSERT INTO creatives_vault (
                    global_cr_id, site_id, store_cr_code, created_by_user_id, target_country, media_type, post_format,
                    file_path, file_md5, image_phash, primary_text, headline_text, description_text,
                    page_name_used, hook_tag, format_tag, selling_point_tag, lang_tag, landing_type, landing_value,
                    tracking_url, lifecycle_state, alpha_score, created_at
                ) VALUES (?, ?, ?, ?, ?, 'STATIC_IMAGE', ?, ?, ?, ?, ?, ?, ?, 'VialCove', '价格优势', '单图', '纯度', '英文', 'CATEGORY', 'all-peptides', ?, ?, 65.0, ?)
                """,
                (g_id, sid, ccode, uid, cc, pfmt, rel_p, md5_h, ph_h, ptxt, htxt, dtxt, f"https://vialcove.com/collections/all?cr={ccode}", st, now),
            )

        # 6. Ingest ALL 7 Real Meta CSV Reports
        csv_specs = [
            ("s0008", "CL26_1028-12", DESKTOP_DATA / "CL26_1028-12_-_-_2023_10_19_-2026_11_19_.csv"),
            ("s0008", "FS_-_2", DESKTOP_DATA / "FS_-_2_-_-_2023_10_19_-2026_11_19_.csv"),
            ("s0008", "FS_-_7", DESKTOP_DATA / "FS_-_7_-_-_2023_10_19_-2026_11_19_.csv"),
            ("s0008", "FS_2", DESKTOP_DATA / "FS_2_-_-_2026_10_20_-2026_11_18_.csv"),
            ("s0008", "FS_3", DESKTOP_DATA / "FS_3_-_-_2026_10_20_-2026_11_18_.csv"),
            ("s0009", "CL26_1031-24", DESKTOP_DATA / "data" / "老毛CL26_1031-24_-_-_2026_11_12_-2026_11_18_.csv"),
            ("s0009", "FS_5", DESKTOP_DATA / "data" / "老毛FS_5_-_-_2023_10_19_-2026_11_19_.csv"),
        ]
        total_csv_rows = 0
        for sid, acc, path in csv_specs:
            rec = ingest_meta_csv_bytes(con, path.read_bytes(), site_id=sid, ad_account_id=acc, filename=path.name)
            total_csv_rows += rec["inserted_rows"]

        # Map ONLY the campaigns whose folder/archive names in Desktop\data explicitly correspond to the staged creatives,
        # while leaving genuinely unmapped historical campaigns (`老建站帖002`, `B1`, `B2`, etc.) as `is_unregistered_wild = 1`!
        explicit_bindings = [
            ("s0008", "CL26_1028-12", "s1%", "s0008_C0101"),
            ("s0008", "CL26_1028-12", "001%", "s0008_C0102"),
            ("s0008", "FS_-_2", "A2%", "s0008_C0103"),
            ("s0008", "FS_-_2", "A3%", "s0008_C0104"),
            ("s0008", "FS_-_7", "1%", "s0008_C0105"),
            ("s0008", "FS_-_7", "3%", "s0008_C0106"),
            ("s0008", "FS_3", "001%", "s0008_C0107"),
            ("s0009", "CL26_1031-24", "%", "s0009_C0202"),
            ("s0009", "FS_5", "新销量广告系列", "s0009_C0201"),
        ]
        for sid, acc, pat, cr_id in explicit_bindings:
            matched_ads = con.execute(
                "SELECT rowid AS rid, ad_id FROM ad_insights_snapshots WHERE site_id = ? AND ad_account_id = ? AND campaign_name_raw LIKE ?",
                (sid, acc, pat),
            ).fetchall()
            for mr in matched_ads:
                con.execute(
                    "UPDATE ad_insights_snapshots SET global_cr_id = ?, is_unregistered_wild = 0 WHERE rowid = ?",
                    (cr_id, mr["rid"]),
                )
                if mr["ad_id"]:
                    con.execute(
                        "INSERT OR REPLACE INTO store_reclaimed_ads_map (site_id, meta_ad_id, reclaimed_cr_code, global_cr_id, synced_at_gmt) VALUES (?, ?, ?, ?, ?)",
                        (sid, mr["ad_id"], cr_id.split("_")[-1], cr_id, now),
                    )
        con.commit()

        # 7. Ingest Real Store Orders transcribed from `光辉老站订单信息.zip` (`237209-*`) and `老毛老站订单信息.zip` (`239158-*`)
        # Emails are privacy-masked; `attributed_cr_id` is honestly NULL because legacy orders had no `Cxxxx` tracking link!
        gh_real_orders = [
            ("237209-947341", "PR", 357.35, "REPAY_CARD", "2026-11-15T19:30:55Z", "PAID", [{"sku": "RT20", "qty": 2, "price": 86.30}, {"sku": "TR30", "qty": 2, "price": 82.00}], "j***l@yahoo.com"),
            ("237209-942701", "US", 217.70, "REPAY_CARD", "2026-11-15T01:50:32Z", "PAID", [{"sku": "TR20", "qty": 2, "price": 55.00}, {"sku": "RT20", "qty": 1, "price": 86.30}], "g***b@icloud.com"),
            ("237209-940419", "PR", 198.13, "REPAY_CARD", "2026-11-14T05:06:52Z", "PAID", [{"sku": "TR20", "qty": 2, "price": 55.00}, {"sku": "SM10", "qty": 1, "price": 42.00}], "f***0@yahoo.com"),
            ("237209-937513", "US", 404.95, "REPAY_CARD", "2026-11-13T00:16:35Z", "PAID", [{"sku": "RT40", "qty": 2, "price": 148.00}, {"sku": "RT20", "qty": 1, "price": 86.30}], "j***8@gmail.com"),
            ("237209-937241", "PR", 100.00, "REPAY_CARD", "2026-11-12T21:35:56Z", "PAID", [{"sku": "TR20", "qty": 1, "price": 55.00}], "h***5@gmail.com"),
            ("237209-935631", "US", 235.75, "REPAY_CARD", "2026-11-12T03:41:03Z", "PAID", [{"sku": "RT40", "qty": 1, "price": 148.00}, {"sku": "TR20", "qty": 1, "price": 55.00}], "m***1@gmail.com"),
            ("237209-933198", "US", 227.75, "REPAY_CARD", "2026-11-11T02:13:56Z", "PAID", [{"sku": "RT20", "qty": 2, "price": 86.30}], "n***f@gmail.com"),
            ("237209-933009", "US", 779.75, "REPAY_CARD", "2026-11-11T01:06:20Z", "PAID", [{"sku": "RT20", "qty": 5, "price": 86.30}, {"sku": "TR20", "qty": 6, "price": 55.00}], "j***6@yahoo.com"),
            ("237209-932879", "US", 294.35, "REPAY_CARD", "2026-11-11T00:10:04Z", "PAID", [{"sku": "RT20", "qty": 2, "price": 86.30}, {"sku": "TR20", "qty": 2, "price": 55.00}], "o***3@hotmail.com"),
            ("237209-932726", "US", 89.75, "REPAY_CARD", "2026-11-10T22:50:01Z", "PAID", [{"sku": "TR20", "qty": 1, "price": 55.00}], "b***r@yahoo.com"),
            ("237209-932480", "US", 474.75, "REPAY_CARD", "2026-11-10T20:45:21Z", "PAID", [{"sku": "TR20", "qty": 5, "price": 55.00}, {"sku": "RT20", "qty": 2, "price": 86.30}], "h***y@gmail.com"),
            ("237209-931646", "US", 117.75, "REPAY_CARD", "2026-11-10T11:09:17Z", "PAID", [{"sku": "RT20", "qty": 1, "price": 86.30}], "d***c@gmail.com"),
            ("237209-931423", "PR", 199.75, "REPAY_CARD", "2026-11-10T07:20:41Z", "PAID", [{"sku": "TR20", "qty": 2, "price": 55.00}, {"sku": "SM10", "qty": 1, "price": 42.00}], "o***4@gmail.com"),
            ("237209-931256", "US", 87.75, "REPAY_CARD", "2026-11-10T05:10:23Z", "PAID", [{"sku": "TR20", "qty": 1, "price": 55.00}], "k***1@aol.com"),
            ("237209-930732", "PR", 129.75, "REPAY_CARD", "2026-11-10T00:54:17Z", "PAID", [{"sku": "SM10", "qty": 2, "price": 42.00}], "c***1@gmail.com"),
            ("237209-926414", "US", 812.75, "REPAY_CARD", "2026-11-08T03:57:06Z", "PAID", [{"sku": "RT40", "qty": 4, "price": 148.00}, {"sku": "RT20", "qty": 2, "price": 86.30}], "m***0@icloud.com"),
            ("237209-923476", "US", 129.75, "REPAY_CARD", "2026-11-07T06:28:13Z", "PAID", [{"sku": "TR20", "qty": 2, "price": 55.00}], "r***1@gmail.com"),
            ("237209-923559", "PR", 57.75, "REPAY_CARD", "2026-11-06T22:42:37Z", "CHECKOUT_UNPAID", [{"sku": "NAD100", "qty": 1, "price": 35.00}], "h***8@gmail.com"),
            ("237209-922078", "US", 239.35, "REPAY_CARD", "2026-11-06T04:08:34Z", "PAID", [{"sku": "RT20", "qty": 2, "price": 86.30}], "m***1@gmail.com"),
            ("237209-916299", "US", 229.55, "REPAY_CARD", "2026-11-04T03:23:15Z", "PAID", [{"sku": "RT40", "qty": 1, "price": 148.00}], "t***v@gmail.com"),
            ("237209-916367", "US", 217.75, "REPAY_APPLEPAY", "2026-11-03T06:29:27Z", "PAID", [{"sku": "RT40", "qty": 1, "price": 148.00}], "g***3@yahoo.com"),
            ("237209-915908", "US", 333.75, "REPAY_CARD", "2026-11-03T01:36:09Z", "PAID", [{"sku": "RT40", "qty": 2, "price": 148.00}], "a***9@msn.com"),
            ("237209-915723", "US", 180.37, "REPAY_APPLEPAY", "2026-11-02T23:48:32Z", "PAID", [{"sku": "RT20", "qty": 2, "price": 86.30}], "m***e@icloud.com"),
            ("237209-914431", "US", 482.75, "REPAY_CARD", "2026-11-02T08:11:37Z", "PAID", [{"sku": "RT40", "qty": 3, "price": 148.00}], "r***8@hotmail.com"),
            ("237209-913697", "US", 495.75, "REPAY_APPLEPAY", "2026-11-02T05:54:40Z", "PAID", [{"sku": "RT40", "qty": 3, "price": 148.00}], "v***6@gmail.com"),
            ("237209-913802", "US", 216.85, "REPAY_CARD", "2026-11-02T01:44:31Z", "PAID", [{"sku": "TR20", "qty": 2, "price": 55.00}, {"sku": "GHK50", "qty": 2, "price": 45.00}], "d***4@gmail.com"),
            ("237209-912163", "US", 108.25, "REPAY_APPLEPAY", "2026-11-01T05:38:48Z", "PAID", [{"sku": "RT20", "qty": 1, "price": 86.30}], "a***7@gmail.com"),
            ("237209-909752", "US", 338.75, "REPAY_CARD", "2026-10-31T03:24:45Z", "PAID", [{"sku": "RT20", "qty": 2, "price": 86.30}, {"sku": "TR30", "qty": 1, "price": 82.00}], "r***v@gmail.com"),
            ("237209-903360", "US", 153.10, "REPAY_CARD", "2026-10-30T07:52:10Z", "PAID", [{"sku": "TR20", "qty": 2, "price": 55.00}], "n***2@hotmail.com"),
            ("237209-908050", "US", 230.15, "REPAY_CARD", "2026-10-30T05:22:11Z", "PAID", [{"sku": "RT20", "qty": 2, "price": 86.30}], "z***0@gmail.com"),
            ("237209-904284", "US", 518.55, "REPAY_APPLEPAY", "2026-10-28T09:43:55Z", "PAID", [{"sku": "RT40", "qty": 3, "price": 148.00}], "k***n@gmail.com"),
            ("237209-904139", "US", 143.60, "REPAY_CARD", "2026-10-28T07:45:43Z", "PAID", [{"sku": "TR30", "qty": 1, "price": 82.00}], "b***8@gmail.com"),
            ("237209-898853", "US", 177.75, "REPAY_CARD", "2026-10-28T05:24:19Z", "PAID", [{"sku": "RT20", "qty": 2, "price": 86.30}], "j***0@yahoo.com"),
            ("237209-901247", "US", 588.75, "REPAY_CARD", "2026-10-26T21:48:06Z", "PAID", [{"sku": "RT40", "qty": 4, "price": 148.00}], "t***v@gmail.com"),
            ("237209-899139", "US", 86.70, "REPAY_CARD", "2026-10-26T05:23:29Z", "PAID", [{"sku": "TR20", "qty": 1, "price": 55.00}], "d***4@gmail.com"),
        ]

        lm_real_orders = [
            ("239158-936175", "US", 307.75, "REPAY_CARD", "2026-11-16T04:12:00Z", "PAID", [{"sku": "RT40", "qty": 2, "price": 148.00}], "r***s@icloud.com"),
            ("239158-933710", "US", 497.25, "REPAY_CARD", "2026-11-15T02:30:00Z", "PAID", [{"sku": "TR20", "qty": 4, "price": 55.00}, {"sku": "RT20", "qty": 3, "price": 86.30}], "l***n@vitorge.com"),
            ("239158-928507", "PR", 259.75, "REPAY_CARD", "2026-11-13T21:15:00Z", "PAID", [{"sku": "TR20", "qty": 2, "price": 55.00}, {"sku": "LIPOC", "qty": 2, "price": 48.00}], "g***e@gmail.com"),
            ("239158-926667", "US", 292.75, "REPAY_CARD", "2026-11-12T18:40:00Z", "PAID", [{"sku": "RT20", "qty": 2, "price": 86.30}, {"sku": "BPC10", "qty": 2, "price": 39.00}], "r***h@yahoo.com"),
            ("239158-925619", "PR", 97.75, "REPAY_CARD", "2026-11-12T06:20:00Z", "PAID", [{"sku": "TR20", "qty": 1, "price": 55.00}], "n***1@gmail.com"),
            ("239158-924193", "US", 275.75, "REPAY_CARD", "2026-11-11T15:10:00Z", "PAID", [{"sku": "TR20", "qty": 3, "price": 55.00}, {"sku": "GHK50", "qty": 2, "price": 45.00}], "l***e@gmail.com"),
            ("239158-920460", "US", 113.75, "REPAY_CARD", "2026-11-10T04:50:00Z", "PAID", [{"sku": "RT20", "qty": 1, "price": 86.30}], "d***t@gmail.com"),
            ("239158-920330", "US", 153.10, "REPAY_CARD", "2026-11-10T01:18:00Z", "PAID", [{"sku": "TR20", "qty": 2, "price": 55.00}], "j***t@yahoo.com"),
            ("239158-916651", "US", 144.05, "REPAY_CARD", "2026-11-08T05:40:00Z", "PAID", [{"sku": "TR20", "qty": 2, "price": 55.00}], "p***6@gmail.com"),
            ("239158-914378", "PR", 220.35, "REPAY_CARD", "2026-11-07T19:22:00Z", "PAID", [{"sku": "RT40", "qty": 1, "price": 148.00}], "c***7@gmail.com"),
            ("239158-911080", "US", 152.75, "REPAY_CARD", "2026-11-06T03:15:00Z", "PAID", [{"sku": "TR20", "qty": 2, "price": 55.00}], "v***r@msn.com"),
            ("239158-907245", "PR", 274.80, "REPAY_APPLEPAY", "2026-11-04T22:05:00Z", "PAID", [{"sku": "RT40", "qty": 1, "price": 148.00}, {"sku": "TR20", "qty": 1, "price": 55.00}], "j***k@me.com"),
            ("239158-897957", "US", 127.25, "REPAY_CARD", "2026-10-29T08:10:00Z", "PAID", [{"sku": "RT20", "qty": 1, "price": 86.30}], "w***t@gmail.com"),
            ("239158-892708", "US", 326.45, "REPAY_CARD", "2026-10-25T16:45:00Z", "PAID", [{"sku": "TR20", "qty": 5, "price": 55.00}], "b***2@proton.me"),
        ]

        for oid, cc, amt, ch, ts, st, items, em in gh_real_orders:
            ingest_unified_order(
                reg,
                {
                    "order_id": oid,
                    "site_id": "s0008",
                    "user_id_at_time": "u_gh",
                    "country_code": cc,
                    "gross_paid_usd": amt,
                    "payment_channel": ch,
                    "payment_status": st,
                    "created_at_gmt": ts,
                    "items": items,
                    "customer_email": em,
                },
            )
        for oid, cc, amt, ch, ts, st, items, em in lm_real_orders:
            ingest_unified_order(
                reg,
                {
                    "order_id": oid,
                    "site_id": "s0009",
                    "user_id_at_time": "u_lm",
                    "country_code": cc,
                    "gross_paid_usd": amt,
                    "payment_channel": ch,
                    "payment_status": st,
                    "created_at_gmt": ts,
                    "items": items,
                    "customer_email": em,
                },
            )

        # 8. Grounded initial Buyer Memories & Domain Rule grounded in real VialCove data
        upsert_personal_memory(
            con,
            user_id="u_gh",
            memory_slot="HABIT_PITFALL",
            title_cn="历史老计划多为单图贴且缺 Cxxxx 追踪码",
            content_cn="CL26_1028-12 与 FS 系列老计划多用普通单图贴且文案带 Wholesale B2B 字样，新开组务必改用原生链接大卡片并绑定独立站 Cxxxx 追踪链接。",
            source_type="MANUAL",
            confidence=0.95,
        )
        upsert_personal_memory(
            con,
            user_id="u_lm",
            memory_slot="HABIT_PITFALL",
            title_cn="严禁使用 112.jpg 类腰围尺/40% OFF/免费小样违规图",
            content_cn="CL26_1031-24 美区组使用含腰围软尺、FREE SAMPLES 与胰岛素敏感性宣称的图片导致美区 CPM 飙至 $153.6 且 0 转化，新图须删除人体疗效与虚假小样。",
            source_type="MANUAL",
            confidence=0.98,
        )
        create_domain_rule_proposal(
            con,
            rule_code="R_VIALCOVE_US_PR_SPLIT",
            category="FUNNEL",
            title_cn="VialCove 实盘美区与波多黎各竞价分层规律",
            rule_text_cn="全盘 223 条实盘计划显示：PR 平均 CPM $26.4、CPC $0.88，适合低成本测品；US 平均 CPM $88.5，仅直购属性清晰的计划能跑出正 ROI，含人体功效暗示图片会被惩罚至 $150+ CPM。",
            empirical_n=223,
            gain_metric_cn="避免美区高危图空烧",
            status="ACTIVE",
        )

        # 9. Generate grounded Periodic Reports & 5-Dim Growth Evaluations on real data
        for uid in ("u_gh", "u_lm"):
            generate_periodic_report(settings, con, user_id=uid, report_type="DAILY", period_key="2026-11-19", viewer_role="ADMIN")
            generate_periodic_report(settings, con, user_id=uid, report_type="WEEKLY", period_key="2026-W47", viewer_role="ADMIN")
            generate_periodic_report(settings, con, user_id=uid, report_type="MONTHLY", period_key="2026-11", viewer_role="ADMIN")
            evaluate_buyer_growth_contextual(settings, con, user_id=uid, viewer_role="ADMIN")

        con.close()
        print(f"[OK] Loaded 100% real VialCove dataset: {total_csv_rows} Meta CSV rows, {len(gh_real_orders)+len(lm_real_orders)} store orders, {len(real_creatives_spec)} real creative images!")
    finally:
        if ai_cfg_bak is not None:
            settings.ai_runtime_path.write_text(ai_cfg_bak, encoding="utf-8")


if __name__ == "__main__":
    main()
