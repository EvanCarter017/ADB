"""Rebuild the live Peptides Ad Brain V2.1 workspace with 7-day (+ 7-day baseline) realistic Peptides data
and generate the `sample_data/` drag-and-drop test pack (English/Chinese Meta CSV, WooCommerce CSV, test PNGs).
"""
from __future__ import annotations

import csv
import math
import random
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, PngImagePlugin

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adlab import cli, compliance_gate, config
from adlab.demo import GA_HEADERS, META_HEADERS, UTM

WOO_COLS = [
    "Order ID", "Order Date", "Order Status", "Order Total", "Order Refund Amount", "Cart Discount Amount",
    "Order Shipping Amount", "Order Currency", "Payment Method Title", "Customer Email", "Billing First Name",
    "Billing Last Name", "Billing Phone", "Billing Address 1", "Billing Country", "Coupon Code", "SKU", "Item Name",
    "Quantity", "Item Cost", "Customer Note",
    "_wc_order_attribution_utm_source", "_wc_order_attribution_utm_medium",
    "_wc_order_attribution_utm_campaign", "_wc_order_attribution_utm_term", "_wc_order_attribution_utm_content",
    "_wc_order_attribution_source_type", "_wc_order_attribution_device_type", "_wc_order_attribution_session_entry",
]

SKU_CATALOG = [
    ("RT-10-KIT", "Retatrutide 10mg × 10 Vials Kit", 320.0, "/product/glp3-ret-10mg-kit/"),
    ("TZ-15-KIT", "Tirzepatide 15mg × 10 Vials Kit", 260.0, "/product/glp2-tirz-15mg-kit/"),
    ("SM-05-KIT", "Semaglutide 5mg × 10 Vials Kit", 165.0, "/product/glp1-sema-5mg-kit/"),
    ("BPC-TB-KIT", "BPC-157 5mg + TB-500 5mg Repair Blend Kit", 185.0, "/product/repair-blend-10vial-kit/"),
    ("GHK-CU-50", "GHK-Cu 50mg Lyophilized Kit", 135.0, "/product/ghk-cu-50mg-kit/"),
    ("CJC-IPA-KIT", "CJC-1295 + Ipamorelin 5mg/5mg Kit", 210.0, "/product/cjc-ipa-blend-kit/"),
]


def draw_distinct_peptide_creative(path: Path, variant_idx: int, label_code: str, metadata_text: str = "") -> None:
    """Draw a visually distinct 640x640 research-kit creative PNG so cross-site DCT pHashes stay well below 0.85."""
    size = 640
    rng = random.Random(variant_idx * 7919 + 17)
    bg_palettes = [
        ((16, 32, 58), (232, 240, 252)),
        ((248, 246, 240), (26, 74, 66)),
        ((34, 24, 52), (242, 214, 152)),
        ((235, 244, 238), (22, 48, 84)),
        ((46, 34, 26), (226, 238, 246)),
        ((18, 52, 56), (250, 232, 208)),
        ((244, 236, 248), (64, 28, 78)),
        ((28, 38, 44), (192, 236, 214)),
    ]
    bg, fg = bg_palettes[variant_idx % len(bg_palettes)]
    img = Image.new("RGB", (size, size), bg)
    draw = ImageDraw.Draw(img)

    # Unique 4x4 macro luminance matrix per variant_idx guarantees cross-site pHash similarity stays < 0.70
    cell = size // 4
    for gy in range(4):
        for gx in range(4):
            if rng.random() < 0.5:
                shade = tuple(max(0, min(255, c + rng.randint(-55, 55))) for c in fg)
                draw.rectangle([gx * cell + 6, gy * cell + 6, (gx + 1) * cell - 6, (gy + 1) * cell - 6], fill=shade)

    # Draw stylized blind-label lyophilized vial silhouette
    vx = 120 + (variant_idx * 73) % 280
    vy = 150 + (variant_idx * 53) % 180
    draw.rectangle([vx + 22, vy - 26, vx + 78, vy], fill=(190, 198, 210))
    draw.rectangle([vx, vy, vx + 100, vy + 170], fill=(245, 248, 252), outline=(80, 95, 115), width=4)
    draw.rectangle([vx + 8, vy + 55, vx + 92, vy + 115], fill=(42, 108, 158))
    draw.text((vx + 16, vy + 76), label_code, fill=(255, 255, 255))

    # Add deterministic micro-accent bars so every creative has its own crisp visual signature
    for _ in range(5):
        x0 = rng.randint(20, 520)
        y0 = rng.randint(20, 560)
        draw.rectangle([x0, y0, x0 + rng.randint(30, 95), y0 + rng.randint(12, 36)], fill=(rng.randint(40, 220), rng.randint(60, 210), rng.randint(80, 230)))

    pnginfo = PngImagePlugin.PngInfo()
    pnginfo.add_text("Software", "Peptides Ad Brain V2.1 Creative Studio")
    if metadata_text:
        pnginfo.add_text("Description", metadata_text)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG", pnginfo=pnginfo)


def make_cross_site_clone(src_png: Path, dst_png: Path) -> None:
    """Create a mildly brightness/contrast-adjusted copy with a different MD5 but DCT pHash similarity > 0.90."""
    with Image.open(src_png) as im:
        rgb = ImageEnhance.Brightness(im.convert("RGB")).enhance(1.06)
        rgb = ImageEnhance.Contrast(rgb).enhance(0.97)
        info = PngImagePlugin.PngInfo()
        info.add_text("Comment", "Re-exported creative with altered timestamp & color curve")
        dst_png.parent.mkdir(parents=True, exist_ok=True)
        rgb.save(dst_png, format="PNG", pnginfo=info)


def build_workspace(end_str: str = "2026-11-17") -> None:
    for folder in ("data", "reports", "archive", "creatives", "inbox", "buyers", "sample_data"):
        target = ROOT / folder
        if target.exists():
            shutil.rmtree(target)

    end_day = date.fromisoformat(end_str)
    days = [(end_day - timedelta(days=13 - i)).isoformat() for i in range(14)]  # 14 days: 7 baseline + 7 current

    # Write budgets.csv matching buyers.toml site_caps
    caps_rows = [
        ["b1", "*", "1500", days[0], "阿杰 稳健B2B大单站上限"],
        ["b1", "__SITE__", "1500", days[0], "阿杰 整站总上限硬锁"],
        ["b2", "*", "900", days[0], "小林 ABO测款站上限"],
        ["b2", "__SITE__", "900", days[0], "小林 整站总上限硬锁"],
        ["b3", "*", "1100", days[0], "大伟 诊所复购站上限"],
        ["b3", "__SITE__", "1100", days[0], "大伟 整站总上限硬锁"],
        ["b4", "*", "800", days[0], "思思 C端转B2B站上限"],
        ["b4", "__SITE__", "800", days[0], "思思 整站总上限硬锁"],
        ["b5", "*", "600", days[0], "阿凯 新手带教站上限"],
        ["b5", "__SITE__", "600", days[0], "阿凯 整站总上限硬锁"],
    ]
    with (ROOT / "config" / "budgets.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["buyer_id", "campaign", "daily_cap", "effective_from", "note"])
        w.writerows(caps_rows)

    cfg = config.load(ROOT)
    cli.cmd_init(cfg, None)

    safe_body = "Janoshik 99%+ batch COA verified (blind verification code). 10-Vial Lyophilized Research Kit — US & Puerto Rico 48h domestic cold-chain dispatch. $600+ clinic & lab tiered bulk pricing."
    safe_head = "99%+ COA Verified · $600+ Clinic Bulk Kit"
    risky_body = "Pure Semaglutide 10mg subcutaneous injection syringe kit for rapid weight loss — lose weight in 7 days!"

    # Define 5 distinct buyer account profiles matching the 5 personas
    accounts = {
        "b1": {
            "notes": "今日操盘记录：主力诊所混批组 lookalike_clinic_vip600_1pct 稳定出 B2B 大单（含波多黎各 PR 诊所补货），保持冷却期不动；已安排设计师替换频次 >2.4 的旧盲标视频。",
            "campaigns": [
                {
                    "id": "1202100000000001",
                    "name": "B1_SALES_US_PR_ClinicBulk_ABO",
                    "cbo": None,
                    "adsets": [
                        {
                            "id": "1202101000000001",
                            "name": "lookalike_clinic_vip600_1pct_US",
                            "budget": 420.0,
                            "delivery": "Active",
                            "last_edit_idx": 1,
                            "country": "US",
                            "cpm": 26.0,
                            "lpv_r": 0.86,
                            "atc_r": 0.16,
                            "ic_r": 0.58,
                            "pur_r": 0.56,
                            "vip_share": 0.48,
                            "ads": [
                                ("1202101100000001", "C101_IMG_coa-verified_bulk600_v1", 0.021, 1.25, False, 0.0, None, safe_body, safe_head, 0, 1.35),
                                ("1202101200000001", "C102_VID_vial-macro_usstock_v1", 0.019, 1.10, True, 0.38, None, safe_body, safe_head, 1, 1.15),
                            ],
                        },
                        {
                            "id": "1202102000000001",
                            "name": "broad_puerto_rico_PR_domestic48h",
                            "budget": 240.0,
                            "delivery": "Active",
                            "last_edit_idx": 1,
                            "country": "PR",
                            "cpm": 15.8,
                            "lpv_r": 0.85,
                            "atc_r": 0.17,
                            "ic_r": 0.60,
                            "pur_r": 0.58,
                            "vip_share": 0.42,
                            "ads": [
                                ("1202102100000001", "C103_IMG_us-warehouse_pr48h_v1", 0.022, 1.30, False, 0.0, None, safe_body, safe_head, 1, 1.40),
                                ("1202102200000001", "C104_VID_coa-verified_bulk600_v2", 0.020, 0.90, True, 0.34, 6, safe_body, safe_head, 0, 2.55),  # high freq + decaying CTR
                            ],
                        },
                    ],
                }
            ],
            "pay_fail": 0.06,
            "cloaking_drop": False,
        },
        "b2": {
            "notes": "今日操盘记录：早上看 CPA 波动把 3 个广告组预算各改了一次，另外新拆了两个受众组测 GHK-Cu。",
            "campaigns": [
                {
                    "id": "1202200000000001",
                    "name": "B2_SALES_US_Fragmented_ABO",
                    "cbo": None,
                    "adsets": [
                        {
                            "id": f"120220{idx}000000001",
                            "name": name,
                            "budget": 95.0,
                            "delivery": "Learning limited",
                            "last_edit_idx": edit_idx,
                            "country": "US" if idx < 5 else "PR",
                            "cpm": 28.5 if idx < 5 else 17.2,
                            "lpv_r": 0.82,
                            "atc_r": 0.12,
                            "ic_r": 0.48,
                            "pur_r": pur_r,
                            "vip_share": 0.18,
                            "ads": [
                                (f"120220{idx}100000001", f"C20{idx}_IMG_vial-macro_h1_v1", 0.016, 1.0, False, 0.0, None, safe_body, safe_head, idx % 6, 1.28),
                                (f"120220{idx}200000001", f"C21{idx}_VID_coldchain-pack_h2_v1", 0.015, 0.95, True, 0.29, None, safe_body, safe_head, (idx + 1) % 6, 1.25),
                            ],
                        }
                        for idx, (name, edit_idx, pur_r) in enumerate(
                            [
                                ("interest_biohacking_podcasters", 12, 0.42),
                                ("interest_peptide_forum_readers", 13, 0.35),
                                ("interest_longevity_clinics", 12, 0.38),
                                ("interest_sports_rehab_labs", 11, 0.32),
                                ("broad_pr_wellness_buyers", 13, 0.45),
                            ],
                            start=1,
                        )
                    ],
                }
            ],
            "pay_fail": 0.08,
            "cloaking_drop": False,
        },
        "b3": {
            "notes": "今日操盘记录：broad_cold_retatrutide_test 虽然连续几天没出线上单，但我觉得素材拍得很好，再扛两天看看会不会突然爆大单。",
            "campaigns": [
                {
                    "id": "1202300000000001",
                    "name": "B3_SALES_US_PR_Blend_ABO",
                    "cbo": None,
                    "adsets": [
                        {
                            "id": "1202301000000001",
                            "name": "vip_retarget_coa_buyers_US",
                            "budget": 320.0,
                            "delivery": "Active",
                            "last_edit_idx": 1,
                            "country": "US",
                            "cpm": 25.0,
                            "lpv_r": 0.85,
                            "atc_r": 0.16,
                            "ic_r": 0.56,
                            "pur_r": 0.55,
                            "vip_share": 0.40,
                            "ads": [
                                ("1202301100000001", "C301_IMG_coa-verified_blend_v1", 0.020, 1.25, False, 0.0, None, safe_body, safe_head, 3, 1.32),
                                ("1202301200000001", "C302_VID_bulk-tier600_lab_v1", 0.018, 1.10, True, 0.35, None, safe_body, safe_head, 5, 1.25),
                            ],
                        },
                        {
                            "id": "1202302000000001",
                            "name": "broad_cold_dead_angle_holdon",
                            "budget": 280.0,
                            "delivery": "Active",
                            "last_edit_idx": 1,
                            "country": "US",
                            "cpm": 31.0,
                            "lpv_r": 0.78,
                            "atc_r": 0.03,
                            "ic_r": 0.15,
                            "pur_r": 0.0,  # sunk-cost money burner!
                            "vip_share": 0.0,
                            "ads": [
                                ("1202302100000001", "C303_IMG_generic-box_h3_v1", 0.011, 0.0, False, 0.0, None, safe_body, safe_head, 2, 2.48),
                            ],
                        },
                    ],
                }
            ],
            "pay_fail": 0.07,
            "cloaking_drop": False,
        },
        "b4": {
            "notes": "今日操盘记录：新上了一条主打低价单支体验噱头的图片广告，点击率冲到 3.1%，但不知道为什么独立站光有浏览没人加购结账。",
            "campaigns": [
                {
                    "id": "1202400000000001",
                    "name": "B4_SALES_US_RetailHook_Mismatch",
                    "cbo": None,
                    "adsets": [
                        {
                            "id": "1202401000000001",
                            "name": "broad_us_bargain_hook",
                            "budget": 260.0,
                            "delivery": "Active",
                            "last_edit_idx": 2,
                            "country": "US",
                            "cpm": 22.0,
                            "lpv_r": 0.84,
                            "atc_r": 0.035,  # severe LPV -> ATC mismatch (C-end bargain traffic hitting 10-Vial Kit pricing)
                            "ic_r": 0.30,
                            "pur_r": 0.35,
                            "vip_share": 0.08,
                            "ads": [
                                ("1202401100000001", "C401_IMG_cheap-teaser_h1_v1", 0.031, 0.35, False, 0.0, None, safe_body, "$19 Sample Look — Click Here", 2, 1.45),
                                ("1202401200000001", "C402_IMG_risky-copy_h2_v1", 0.026, 0.45, False, 0.0, None, risky_body, "7-Day Transformation", 2, 1.38),
                            ],
                        },
                        {
                            "id": "1202402000000001",
                            "name": "pr_domestic_kit_test",
                            "budget": 140.0,
                            "delivery": "Active",
                            "last_edit_idx": 2,
                            "country": "PR",
                            "cpm": 15.5,
                            "lpv_r": 0.85,
                            "atc_r": 0.05,
                            "ic_r": 0.38,
                            "pur_r": 0.42,
                            "vip_share": 0.15,
                            "ads": [
                                ("1202402100000001", "C403_IMG_us-warehouse_pr_v1", 0.019, 1.1, False, 0.0, None, safe_body, safe_head, 4, 1.22),
                            ],
                        },
                    ],
                }
            ],
            "pay_fail": 0.09,
            "cloaking_drop": False,
        },
        "b5": {
            "notes": "今日操盘记录：今天后台好几个客户在 WhatsApp 发截图说信用卡付款一直转圈卡 Pending，我正犹豫要不要把广告组先关掉止损。",
            "campaigns": [
                {
                    "id": "1202500000000001",
                    "name": "B5_SALES_US_PR_Starter_OverCap",
                    "cbo": None,
                    "adsets": [
                        {
                            "id": "1202501000000001",
                            "name": "clinic_bulk_high_ic_gateway_victim",
                            "budget": 420.0,
                            "delivery": "Active",
                            "last_edit_idx": 1,
                            "country": "US",
                            "cpm": 24.0,
                            "lpv_r": 0.51,  # Cloaking residential IP false-positive drop (T5)
                            "atc_r": 0.22,
                            "ic_r": 0.68,
                            "pur_r": 0.14,  # Gateway meltdown -> lots of IC, very few completed online orders, lots of wc-pending!
                            "vip_share": 0.35,
                            "ads": [
                                ("1202501100000001", "C501_IMG_coa-verified_bulk600_v1", 0.022, 1.0, False, 0.0, None, safe_body, safe_head, 0, 1.30),
                                ("1202501200000001", "Promo image copy 2", 0.017, 0.9, False, 0.0, None, safe_body, safe_head, 1, 1.25),  # non-compliant ad name (C8)
                            ],
                        },
                        {
                            "id": "1202502000000001",
                            "name": "pr_clinic_whatsapp_leads",
                            "budget": 310.0,  # 420 + 310 = $730 > $600 site_cap! Triggers B0 & site_cap hard lock
                            "delivery": "Active",
                            "last_edit_idx": 1,
                            "country": "PR",
                            "cpm": 15.2,
                            "lpv_r": 0.54,
                            "atc_r": 0.20,
                            "ic_r": 0.65,
                            "pur_r": 0.18,
                            "vip_share": 0.30,
                            "ads": [
                                ("1202502100000001", "C502_VID_us-warehouse_pr48h_v1", 0.021, 1.0, True, 0.35, None, safe_body, safe_head, 1, 1.28),
                            ],
                        },
                    ],
                }
            ],
            "pay_fail": 0.68,  # 3rd/4th-party payment gateway Pending meltdown -> triggers Checkout Circuit Breaker!
            "cloaking_drop": True,
        },
    }

    rng = random.Random(20261117)
    creative_variant = 0
    b1_primary_creative_path: Path | None = None

    for bid, spec in accounts.items():
        buyer_obj = cfg.buyer(bid)
        inbox = cfg.inbox / bid
        ad_rows_initial: list[list] = []
        ad_rows_rolling: list[list] = []
        woo_rows: list[list] = []
        ga_rows: list[list] = []
        order_seq = int(bid[1:]) * 10000

        # Track unique creative codes to generate distinct PNG assets
        seen_codes: list[str] = []
        for camp in spec["campaigns"]:
            for adset in camp["adsets"]:
                for _aid, aname, *_rest in adset["ads"]:
                    prefix = aname.split("_")[0]
                    if prefix.startswith("C") and prefix[1:].isdigit() and prefix not in seen_codes:
                        seen_codes.append(prefix)

        for code in seen_codes:
            creative_variant += 1
            cpath = inbox / f"{code}_peptides_asset.png"
            draw_distinct_peptide_creative(cpath, creative_variant, code)
            if bid == "b1" and b1_primary_creative_path is None:
                b1_primary_creative_path = cpath

        for di, day in enumerate(days):
            for camp in spec["campaigns"]:
                for adset in camp["adsets"]:
                    n_ads = len(adset["ads"])
                    for aid, aname, base_ctr, cvr_mult, is_vid, hook_r, fat_from, body, head, sku_idx, freq_hint in adset["ads"]:
                        spend = round((adset["budget"] / n_ads) * rng.uniform(0.92, 1.05), 2)
                        impr = max(250, int(spend / adset["cpm"] * 1000 * rng.uniform(0.94, 1.06)))
                        freq = round(freq_hint * (1.0 + (0.04 * max(0, di - 7) if fat_from else 0.0)), 2)
                        reach = max(100, int(impr / freq))
                        ctr = base_ctr * ((0.88 ** (di - fat_from)) if (fat_from is not None and di > fat_from) else 1.0)
                        clicks = max(4, int(round(impr * ctr)))
                        lpv = max(2, int(round(clicks * adset["lpv_r"])))
                        vc = max(1, int(round(lpv * 0.92)))
                        atc = int(round(lpv * adset["atc_r"]))
                        ic = min(atc, int(round(atc * adset["ic_r"])))
                        raw_pur = ic * adset["pur_r"] * cvr_mult
                        true_p = int(math.floor(raw_pur + (0.45 if (di + int(aid[-4:])) % 2 == 0 else 0.1)))
                        if adset["pur_r"] == 0.0:
                            true_p = 0

                        sku, item_name, unit_price, page_path = SKU_CATALOG[sku_idx % len(SKU_CATALOG)]
                        total_val = 0.0
                        for p_i in range(true_p):
                            order_seq += 1
                            is_vip = rng.random() < adset["vip_share"]
                            qty = rng.choice([3, 4, 5]) if is_vip else rng.choice([1, 2])
                            order_total = round(unit_price * qty * (0.88 if qty >= 3 else 1.0), 2)
                            if is_vip and order_total < 620:
                                qty = max(qty, math.ceil(640 / unit_price))
                                order_total = round(unit_price * qty * 0.90, 2)
                            total_val += order_total
                            wa_note = "WhatsApp VIP Clinic Restock Confirmed" if is_vip and p_i == 0 else ""
                            ts = f"{day} {10 + (order_seq % 12):02d}:{(order_seq * 7) % 60:02d}:15"
                            woo_rows.append([
                                order_seq, ts, "wc-completed", f"{order_total:.2f}", "0", "0", "0.00", "USD",
                                "High-Risk Card Gateway A", f"clinic{order_seq}@peptidelab.org", "Lab", f"Buyer{order_seq}",
                                "+1-787-555-0199" if adset["country"] == "PR" else "+1-305-555-0144",
                                "100 Bio Park", adset["country"], "", sku, item_name, qty, f"{order_total:.2f}", wa_note,
                                "facebook", "paid", camp["id"], adset["id"], aid, "utm", "mobile", page_path,
                            ])

                        # Generate wc-pending / wc-failed orders (especially heavy on b5 for Checkout Circuit Breaker)
                        unpaid_ic = max(0, ic - true_p)
                        n_fail = int(round(unpaid_ic * spec["pay_fail"]))
                        if bid == "b5" and di >= 7:
                            n_fail = max(n_fail, 2)
                        for f_i in range(n_fail):
                            order_seq += 1
                            st = "wc-pending" if f_i % 3 != 2 else "wc-failed"
                            qty = 3 if f_i == 0 else 1
                            pend_total = round(unit_price * qty, 2)
                            wa_note = "WhatsApp Inquiry: 10 Kits bulk quote pending gateway callback" if st == "wc-pending" else ""
                            ts = f"{day} {11 + (order_seq % 10):02d}:{(order_seq * 11) % 60:02d}:40"
                            woo_rows.append([
                                order_seq, ts, st, f"{pend_total:.2f}", "0", "0", "0.00", "USD",
                                "3rd-Party Gateway Channel-3", f"pending{order_seq}@clinic.org", "Clinic", f"Lead{order_seq}",
                                "+1-305-555-0188", "200 Research Ave", adset["country"], "", sku, item_name, qty,
                                f"{pend_total:.2f}", wa_note,
                                "facebook", "paid", camp["id"], adset["id"], aid, "utm", "mobile", page_path,
                            ])

                        v3 = int(impr * hook_r) if is_vid else 0
                        thru = int(v3 * 0.28) if is_vid else 0
                        last_edit = days[min(adset["last_edit_idx"], di)]

                        def make_meta_row(rep_p: int, rep_v: float, snap_day_idx: int) -> list:
                            edit_str = days[min(adset["last_edit_idx"], snap_day_idx)]
                            return [
                                day, day, day, camp["name"], camp["id"], adset["name"], adset["id"], aname, aid,
                                "Active", adset["delivery"], "Active",
                                "Using ad set budget", "", f"{adset['budget']:g}", "Daily",
                                "Highest volume", "7-day click or 1-day view", edit_str,
                                f"{spend:.2f}", impr, reach, f"{freq:.2f}",
                                f"{spend / impr * 1000:.2f}", clicks, f"{clicks / impr * 100:.2f}",
                                f"{spend / clicks:.2f}", lpv, vc, atc, ic,
                                rep_p or "", f"{rep_v:.2f}" if rep_p else "",
                                f"{rep_v / spend:.2f}" if rep_p and spend else "",
                                v3 or "", thru or "", int(v3 * 0.7) or "", int(v3 * 0.45) or "", int(v3 * 0.3) or "", int(v3 * 0.18) or "",
                                "Average", "Above average" if ctr >= 0.019 else "Average", "Average",
                                body, head, "SHOP_NOW", f"https://{buyer_obj.site}{page_path}", UTM,
                                adset["country"],
                            ]

                        # Simulate T+3 delayed B2B conversion backfill on day index 10 (3 days before end_day):
                        # Initial export up to day 10 missed a late $960 B2B order that settled on T+3 in the rolling 7-day export!
                        if di <= 10:
                            init_p = max(0, true_p - 1) if (bid == "b1" and di == 10 and aid.endswith("1100000001")) else true_p
                            init_v = max(0.0, total_val - 864.0) if init_p < true_p else total_val
                            ad_rows_initial.append(make_meta_row(init_p, round(init_v, 2), 10))
                        if di >= 7:
                            ad_rows_rolling.append(make_meta_row(true_p, round(total_val, 2), 13))

                        ga_rows.append([
                            day.replace("-", ""), page_path, "mobile", "facebook / paid", lpv,
                            int(lpv * (0.35 if spec["cloaking_drop"] else 0.62)),
                            0.65 if spec["cloaking_drop"] else 0.38,
                            21.0 if spec["cloaking_drop"] else 54.0,
                            atc, ic, true_p, round(total_val, 2),
                        ])

        meta_cols_with_country = META_HEADERS + ["Country"]
        with (inbox / f"01_meta_backfill_{days[0]}_to_{days[10]}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(meta_cols_with_country)
            w.writerows(ad_rows_initial)
        with (inbox / f"02_meta_rolling7_{days[7]}_to_{days[13]}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(meta_cols_with_country)
            w.writerows(ad_rows_rolling)
        with (inbox / f"10_woocommerce_orders_{days[13]}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(WOO_COLS)
            w.writerows(woo_rows)
        with (inbox / f"20_ga4_landing_pages_{days[13]}.csv").open("w", newline="", encoding="utf-8") as fh:
            fh.write(f"# Landing page report\n# Start date: {days[0].replace('-', '')}\n# End date: {days[13].replace('-', '')}\n\n")
            w = csv.writer(fh)
            w.writerow(GA_HEADERS)
            w.writerows(ga_rows)
        (inbox / "notes.txt").write_text(spec["notes"] + "\n", encoding="utf-8")

    # Run full daily pipeline + rulebook generation
    class DailyArgs:
        buyer = None
        date = end_str
        no_ingest = False

    rc = cli.cmd_daily(config.load(ROOT), DailyArgs)
    if rc != 0:
        raise RuntimeError(f"cmd_daily exited with {rc}")

    class RulebookArgs:
        rule = None
        write = True

    cli.cmd_rulebook(config.load(ROOT), RulebookArgs)

    # Now build `sample_data/` drag-and-drop test pack!
    build_sample_data(ROOT / "sample_data", end_str, ROOT / "creatives" / "b1")


def build_sample_data(sample_dir: Path, end_str: str, b1_creatives_dir: Path) -> None:
    sample_dir.mkdir(parents=True, exist_ok=True)
    # 1. English Meta CSV sample
    en_cols = [
        "Day", "Campaign name", "Campaign ID", "Ad set name", "Ad set ID", "Ad name", "Ad ID",
        "Campaign delivery", "Ad set delivery", "Ad delivery", "Ad set budget", "Ad set budget type",
        "Attribution setting", "Last significant edit", "Amount spent (USD)", "Impressions", "Reach", "Frequency",
        "Link clicks", "Landing page views", "Content views", "Adds to cart", "Checkouts initiated",
        "Purchases", "Purchases conversion value", "Body", "Headline", "Website URL", "URL parameters", "Country",
    ]
    with (sample_dir / "meta_ads_en_sample.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(en_cols)
        w.writerow([
            end_str, "B1_SALES_US_PR_ClinicBulk_ABO", "1202100000000001",
            "lookalike_clinic_vip600_1pct_US", "1202101000000001",
            "C101_IMG_coa-verified_bulk600_v1", "1202101100000001",
            "Active", "Active", "Active", "420", "Daily", "7-day click or 1-day view", "2026-11-05",
            "215.40", "8240", "6100", "1.35", "178", "154", "142", "26", "15", "4", "1920.00",
            "Janoshik 99%+ batch COA verified. 10-Vial Research Kit — US & PR 48h domestic dispatch.",
            "99%+ Lab COA · $600+ Clinic Bulk Pricing",
            "https://peptides-westlab.com/product/glp3-ret-10mg-kit/", UTM, "US",
        ])
        w.writerow([
            end_str, "B1_SALES_US_PR_ClinicBulk_ABO", "1202100000000001",
            "broad_puerto_rico_PR_domestic48h", "1202102000000001",
            "C103_IMG_us-warehouse_pr48h_v1", "1202102100000001",
            "Active", "Active", "Active", "240", "Daily", "7-day click or 1-day view", "2026-11-05",
            "118.20", "7480", "5340", "1.40", "164", "141", "130", "24", "14", "3", "1180.00",
            "Puerto Rico & US Mainland 48h domestic stock. Blind-tested >99% COA.",
            "US & PR 48h Domestic Stock · Bulk Kits",
            "https://peptides-westlab.com/product/glp2-tirz-15mg-kit/", UTM, "PR",
        ])

    # 2. Authentic Chinese Meta Ads Manager CSV sample
    zh_cols = [
        "单日", "广告系列名称", "广告系列编号", "广告组名称", "广告组编号", "广告名称", "广告编号",
        "广告系列投放状态", "广告组投放状态", "广告投放状态", "广告组预算", "广告组预算类型",
        "归因设置", "上次重大编辑", "花费金额 (USD)", "展示次数", "覆盖人数", "频次",
        "链接点击量", "落地页浏览量", "内容查看次数", "加入购物车", "发起结账",
        "购物次数", "购物转化价值", "正文", "标题", "网址", "网址参数", "国家/地区",
    ]
    with (sample_dir / "meta_ads_zh_sample.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(zh_cols)
        w.writerow([
            end_str, "B2_SALES_US_Fragmented_ABO", "1202200000000001",
            "interest_biohacking_podcasters", "1202201000000001",
            "C201_IMG_vial-macro_h1_v1", "1202201100000001",
            "投放中", "学习期受限", "投放中", "95", "单日预算", "点击后 7 天或浏览后 1 天", "2026-11-16",
            "92.50", "3280", "2520", "1.30", "54", "45", "41", "6", "3", "1", "680.00",
            "Janoshik 99%+ 纯度盲测可查 · 10支装冻干科研整盒 · 美东/美西本土仓48h直发",
            "满 $600 享实验室/诊所混批底价",
            "https://us-lyolab-direct.com/product/glp3-ret-10mg-kit/", UTM, "美国",
        ])
        w.writerow([
            end_str, "B2_SALES_US_Fragmented_ABO", "1202200000000001",
            "broad_pr_wellness_buyers", "1202205000000001",
            "C205_IMG_vial-macro_h1_v1", "1202205100000001",
            "投放中", "学习期受限", "投放中", "95", "单日预算", "点击后 7 天或浏览后 1 天", "2026-11-16",
            "88.00", "5120", "4010", "1.28", "86", "73", "66", "11", "6", "2", "940.00",
            "美国全境及波多黎各本土现货免清关 · 10支整盒阶梯混批",
            "Janoshik >99% COA · 本土 48h 隐私直发",
            "https://us-lyolab-direct.com/product/glp2-tirz-15mg-kit/", UTM, "波多黎各",
        ])

    # 3. WooCommerce Orders CSV sample (with B2B $600+ VIP, PR slice, and wc-pending orders)
    with (sample_dir / "woocommerce_orders_sample.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(WOO_COLS)
        w.writerow([
            "99001", f"{end_str} 14:22:10", "wc-completed", "960.00", "0", "0", "0.00", "USD",
            "High-Risk Card Gateway A", "director@sanjuancare.pr", "Carlos", "Rivera", "+1-787-555-0192",
            "88 Ashford Ave", "PR", "", "RT-10-KIT", "Retatrutide 10mg × 10 Vials Kit", 3, "960.00",
            "WhatsApp VIP B2B Clinic Bulk Order",
            "facebook", "paid", "1202100000000001", "1202102000000001", "1202102100000001", "utm", "mobile",
            "/product/glp3-ret-10mg-kit/",
        ])
        w.writerow([
            "99002", f"{end_str} 15:08:45", "wc-pending", "780.00", "0", "0", "0.00", "USD",
            "3rd-Party Gateway Channel-3", "purchasing@westcoastlab.us", "Sarah", "Miller", "+1-310-555-0133",
            "450 Wilshire Blvd", "US", "", "TZ-15-KIT", "Tirzepatide 15mg × 10 Vials Kit", 3, "780.00",
            "WhatsApp Lead: Gateway timeout, waiting for backup payment link",
            "facebook", "paid", "1202500000000001", "1202501000000001", "1202501100000001", "utm", "mobile",
            "/product/glp2-tirz-15mg-kit/",
        ])

    # 4. Creative Test Pack (Green Pass / Sensitive Peptide + Syringe Block / Cross-Site pHash > 85% Block)
    cpack = sample_dir / "creatives_test_pack"
    cpack.mkdir(parents=True, exist_ok=True)
    draw_distinct_peptide_creative(
        cpack / "C901_IMG_blind-vial-coa_h1_v1.png",
        variant_idx=99,
        label_code="GLP3-COA",
        metadata_text="Janoshik 99.4% Purity COA Verified · 10-Vial Research Kit · US Domestic 48h Dispatch",
    )
    draw_distinct_peptide_creative(
        cpack / "C902_IMG_s3maglutide-syringe_violation.png",
        variant_idx=103,
        label_code="RX-INJ",
        metadata_text="Pure S3maglutide 10mg Subcutaneous Syringe Injection — Lose Weight Fast Rx Only",
    )
    b1_stored = sorted(b1_creatives_dir.glob("C101*"))
    if not b1_stored:
        raise RuntimeError("Expected b1 C101 creative in creatives/b1/")
    clone_path = cpack / "C903_IMG_cross-site-clone_of_b1.png"
    make_cross_site_clone(b1_stored[0], clone_path)

    # Sanity-assert that C903 has different MD5 and pHash similarity > 0.85 against b1's C101!
    md5_orig, ph_orig = compliance_gate.compute_md5_and_phash(b1_stored[0])
    md5_clone, ph_clone = compliance_gate.compute_md5_and_phash(clone_path)
    sim = compliance_gate.phash_similarity(ph_orig, ph_clone)
    assert md5_orig != md5_clone, "Clone should have a modified MD5 to prove perceptual pHash detection"
    assert sim > 0.85, f"Expected cross-site clone pHash similarity > 0.85, got {sim:.3f}"

    (sample_dir / "README.md").write_text(
        "# Peptides Ad Brain V2.1 — 可直接拖拽测试样本包 (`sample_data/`)\n\n"
        "打开任一投手站点的 **「上传 (Upload)」** 标签页，可直接将以下样本文件拖入验证：\n\n"
        "1. **`meta_ads_en_sample.csv`**：英文版 Meta Ads Manager 按天导出样本（含美区 `US` 与波多黎各 `PR` 多肽整盒 Kit 投放数据）。\n"
        "2. **`meta_ads_zh_sample.csv`**：纯中文表头 Meta 广告管理工具导出样本（`单日`、`广告系列名称`、`花费金额 (USD)`、`学习期受限` 等自动模糊识别）。\n"
        "3. **`woocommerce_orders_sample.csv`**：WooCommerce 订单导出样本（含 `$960` `RT-10-KIT` 波多黎各诊所混批大单、三四手通道 `wc-pending` 卡单与 WhatsApp 询盘备注，自动脱敏客户隐私字段）。\n"
        "4. **`creatives_test_pack/C901_IMG_blind-vial-coa_h1_v1.png`**：【绿灯放行样本】盲标冻干西林瓶 + Janoshik 99%+ 纯度 COA 合规素材。\n"
        "5. **`creatives_test_pack/C902_IMG_s3maglutide-syringe_violation.png`**：【红灯拦截样本 — 敏感词/针具违规】内含数字谐音变体 `S3maglutide` + `Subcutaneous Syringe` + `Lose Weight`，拖入任意站点立即触发 3 秒防炸 BM 安检门红灯拦截！\n"
        "6. **`creatives_test_pack/C903_IMG_cross-site-clone_of_b1.png`**：【红灯拦截样本 — 跨站 pHash > 85% 防关联】基于 `b1`（阿杰）在投爆款图微调亮度对比度并重写元数据（MD5 已改变，但视觉感知哈希相似度 > 90%），拖入 `b2`～`b5` 任意其他站点立即触发 **跨站防关联连坐封户红线** 拦截！\n",
        encoding="utf-8",
    )
    print(f"Seeded workspace through {end_str} and generated sample_data/ (clone pHash similarity = {sim:.1%}).")


if __name__ == "__main__":
    build_workspace()
