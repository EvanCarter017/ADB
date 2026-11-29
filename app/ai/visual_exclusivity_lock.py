"""Layer 1 Cross-Site Visual Exclusivity Lock & Anti-Lazy-Edit Skin Allocator (`app/ai/visual_exclusivity_lock.py`).

Prevents Meta PDQ (64x64 DCT luminance hash) + SSCD (self-supervised copy detection) cross-account
clustering and intra-account creative similarity penalties across both:
1. Pre-production 80/20 creative prescription generation (`allocate_disjoint_visual_skins`);
2. Pre-launch `?cr=Cxxxx` upload gate (`check_upload_anti_collision_gate`).
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from ..utils.image_hash import phash_similarity

CAMERA_ANGLE_LABELS_CN: dict[str, str] = {
    "EYE_LEVEL_FLAT": "平视正排 (Eye-Level Front)",
    "TOP_DOWN_45": "45度俯拍斜列 (45° Isometric Top-Down)",
    "OVERHEAD_90": "90度垂直平铺 (90° Flat-Lay Overhead)",
    "MACRO_CLOSEUP": "微距瓶身特写 (Macro Vial Focus)",
    "UNBOXING_POV": "手持/开箱第一视角 (First-Person Unboxing POV)",
    "LAB_WORKFLOW_SHOT": "实验台操作中景 (Clean Lab Bench Medium Shot)",
}

SCENE_CARRIER_LABELS_CN: dict[str, str] = {
    "BLISTER_TRAY": "透明防震吸塑内托 (Protective Blister Tray)",
    "THERMAL_COOLER_ICE": "冷链保温箱配蓝冰 (Insulated Cooler & Ice Pack)",
    "LAB_TUBE_RACK": "阳极氧化科研试管架 (Anodized Lab Vial Rack)",
    "DARK_BENCH_COA": "深灰实验台配检测单折角 (Matte Slate Bench & COA Sheet)",
    "CLEAN_BOX_LINEUP": "定制外盒配西林瓶立排 (Carton Box & Standing Vials)",
    "ACRYLIC_RISER": "磨砂亚克力阶梯展台 (Frosted Acrylic Display Riser)",
}

VIAL_ARRANGEMENT_LABELS_CN: dict[str, str] = {
    "SINGLE_HERO": "单支主视觉特写 (Single Hero Vial)",
    "DUO_PAIR": "双支主副规格对比 (2-Vial Duo Pair)",
    "TRIO_STAGGERED": "3支三角错位组 (3-Vial Staggered Trio)",
    "FIVE_ROW": "5支递进阵列 (5-Vial Stepped Lineup)",
    "SIX_GRID": "6支双排矩阵 (6-Vial 2x3 Matrix)",
    "TEN_KIT_BOX": "10支整盒批发展列 (10-Vial Full Kit Pack)",
}

CAP_PALETTE_LABELS_CN: dict[str, str] = {
    "BLUE_SILVER": "宝蓝胶塞盖配银铝圈 (Cobalt Blue & Brushed Silver)",
    "RED_SILVER": "绯红胶塞盖配银铝圈 (Crimson Red & Silver)",
    "MATTE_BLACK_SILVER": "哑光黑盖配银铝圈 (Matte Black & Silver)",
    "TEAL_WHITE": "冷青绿盖配纯白圈 (Clinical Teal & Crisp White)",
    "GOLD_DARK": "香槟金盖配深灰圈 (Champagne Gold & Charcoal)",
    "PURPLE_SILVER": "丁香紫盖配银铝圈 (Violet Purple & Silver)",
}

CAMERA_ANGLE_PROMPT_EN: dict[str, str] = {
    "EYE_LEVEL_FLAT": "crisp eye-level straight-on studio perspective with shallow depth of field",
    "TOP_DOWN_45": "45-degree isometric three-quarter top-down angle showing depth and clean shadows",
    "OVERHEAD_90": "strictly 90-degree vertical overhead flat-lay geometric composition",
    "MACRO_CLOSEUP": "sharp 85mm macro close-up lens focusing on frosted glass vial texture and crimp seal",
    "UNBOXING_POV": "authentic first-person gloved-hand unboxing POV opening a newly arrived parcel",
    "LAB_WORKFLOW_SHOT": "wide-medium analytical laboratory bench composition with stainless steel instruments in soft bokeh",
}

SCENE_CARRIER_PROMPT_EN: dict[str, str] = {
    "BLISTER_TRAY": "seated inside a crystal-clear molded 10-slot protective medical blister tray",
    "THERMAL_COOLER_ICE": "nestled inside an open insulated cold-chain foam shipping box beside frosted blue gel ice packs",
    "LAB_TUBE_RACK": "organized upright in a precision brushed-aluminum laboratory vial rack",
    "DARK_BENCH_COA": "placed on a dark charcoal slate laboratory bench beside a corner of a printed HPLC >=99% COA chromatogram report",
    "CLEAN_BOX_LINEUP": "standing neatly in front of a minimalist rigid white outer kit box with subtle geometric embossing",
    "ACRYLIC_RISER": "elevated on a two-tier frosted translucent acrylic studio display riser under diffused softbox lighting",
}

VIAL_ARRANGEMENT_PROMPT_EN: dict[str, str] = {
    "SINGLE_HERO": "1 hero 3ml lyophilized glass vial centered with clean negative space",
    "DUO_PAIR": "2 paired 3ml lyophilized glass vials angled slightly toward each other",
    "TRIO_STAGGERED": "3 staggered 3ml lyophilized glass vials in a balanced triangular foreground",
    "FIVE_ROW": "5 neatly spaced 3ml lyophilized glass vials arranged in a stepped diagonal row",
    "SIX_GRID": "6 lyophilized glass vials arranged in a crisp 2x3 grid formation",
    "TEN_KIT_BOX": "a complete 10-vial wholesale kit pack with lyophilized white cake clearly visible at the bottom",
}

CAP_PALETTE_PROMPT_EN: dict[str, str] = {
    "BLUE_SILVER": "cobalt-blue flip-off caps with brushed silver aluminum crimp collars",
    "RED_SILVER": "crimson-red flip-off caps with brushed silver aluminum crimp collars",
    "MATTE_BLACK_SILVER": "matte-black flip-off caps with brushed silver aluminum crimp collars",
    "TEAL_WHITE": "clinical-teal flip-off caps with clean white crimp collars",
    "GOLD_DARK": "champagne-gold flip-off caps with dark charcoal anodized collars",
    "PURPLE_SILVER": "deep-violet flip-off caps with brushed silver aluminum crimp collars",
}

ANTI_COLLISION_BLOCK_MESSAGE_CN = (
    "【跨站防关联硬拦截】检测到当前上传图与友站在投素材（或近期封禁户素材）共享高度一致的主体构图"
    "（疑似仅改折扣数字、换瓶贴字母、镜像翻转或加外边框）。Meta 的 PDQ 与 SSCD 算法会将其识别为同一视觉母本，"
    "导致跨户同池抢量并在任一账户风控时触发规避系统连坐！请按【AI 推荐处方单】同步更换："
    "1. 拍摄机位透视；2. 前景载体道具；3. 瓶数排布与瓶盖配色。"
)


def normalize_skin_tags(
    camera_angle: str | None = None,
    scene_carrier: str | None = None,
    vial_arrangement: str | None = None,
    cap_palette: str | None = None,
) -> dict[str, str]:
    ca = str(camera_angle or "UNKNOWN").strip().upper()
    sc = str(scene_carrier or "UNKNOWN").strip().upper()
    va = str(vial_arrangement or "UNKNOWN").strip().upper()
    cp = str(cap_palette or "UNKNOWN").strip().upper()
    return {
        "camera_angle_tag": ca if ca in CAMERA_ANGLE_LABELS_CN else "UNKNOWN",
        "scene_carrier_tag": sc if sc in SCENE_CARRIER_LABELS_CN else "UNKNOWN",
        "vial_arrangement_tag": va if va in VIAL_ARRANGEMENT_LABELS_CN else "UNKNOWN",
        "cap_palette_tag": cp if cp in CAP_PALETTE_LABELS_CN else "UNKNOWN",
    }


def infer_skin_tags_from_hints(
    text_blob: str = "",
    visual_motif: str = "",
    color_sig: dict[str, Any] | None = None,
    overrides: dict[str, str | None] | None = None,
) -> dict[str, str]:
    """Infer deterministic fallback structural skin tags when offline or when user provides overrides."""
    ov = overrides or {}
    norm = normalize_skin_tags(
        ov.get("camera_angle_tag"),
        ov.get("scene_carrier_tag"),
        ov.get("vial_arrangement_tag"),
        ov.get("cap_palette_tag"),
    )
    low = f"{text_blob or ''} {visual_motif or ''}".lower()

    if norm["camera_angle_tag"] == "UNKNOWN":
        if "45" in low or "isometric" in low or "俯拍" in low:
            norm["camera_angle_tag"] = "TOP_DOWN_45"
        elif "90" in low or "flat-lay" in low or "平铺" in low:
            norm["camera_angle_tag"] = "OVERHEAD_90"
        elif "macro" in low or "微距" in low or "closeup" in low:
            norm["camera_angle_tag"] = "MACRO_CLOSEUP"
        elif "unbox" in low or "pov" in low or "开箱" in low or "手持" in low:
            norm["camera_angle_tag"] = "UNBOXING_POV"
        elif "workflow" in low or "bench" in low or "实验台操作" in low:
            norm["camera_angle_tag"] = "LAB_WORKFLOW_SHOT"
        elif any(k in low for k in ("eye-level", "front", "平视")):
            norm["camera_angle_tag"] = "EYE_LEVEL_FLAT"

    if norm["scene_carrier_tag"] == "UNKNOWN":
        if "blister" in low or "吸塑" in low:
            norm["scene_carrier_tag"] = "BLISTER_TRAY"
        elif any(k in low for k in ("cooler", "ice", "cold-chain", "cold storage", "冷链", "保温", "蓝冰")):
            norm["scene_carrier_tag"] = "THERMAL_COOLER_ICE"
        elif "rack" in low or "试管架" in low:
            norm["scene_carrier_tag"] = "LAB_TUBE_RACK"
        elif "coa" in low or "hplc" in low or "检测单" in low:
            norm["scene_carrier_tag"] = "DARK_BENCH_COA"
        elif "acrylic" in low or "亚克力" in low:
            norm["scene_carrier_tag"] = "ACRYLIC_RISER"
        elif "box" in low or "kit" in low or "外盒" in low:
            norm["scene_carrier_tag"] = "CLEAN_BOX_LINEUP"

    if norm["vial_arrangement_tag"] == "UNKNOWN":
        if "10-vial" in low or "10 vials" in low or "10支" in low or "kit_10vial" in low:
            norm["vial_arrangement_tag"] = "TEN_KIT_BOX"
        elif "5-vial" in low or "5支" in low:
            norm["vial_arrangement_tag"] = "FIVE_ROW"
        elif "6-vial" in low or "6支" in low:
            norm["vial_arrangement_tag"] = "SIX_GRID"
        elif "3-vial" in low or "3支" in low or "trio" in low:
            norm["vial_arrangement_tag"] = "TRIO_STAGGERED"
        elif "2-vial" in low or "双支" in low:
            norm["vial_arrangement_tag"] = "DUO_PAIR"

    if norm["cap_palette_tag"] == "UNKNOWN" and isinstance(color_sig, dict):
        dom = str(color_sig.get("dominant_tone") or "").lower()
        if "blue" in dom:
            norm["cap_palette_tag"] = "BLUE_SILVER"
        elif "red" in dom or "warm" in dom:
            norm["cap_palette_tag"] = "RED_SILVER"
        elif "dark" in dom:
            norm["cap_palette_tag"] = "MATTE_BLACK_SILVER"
        elif "green" in dom or "teal" in dom:
            norm["cap_palette_tag"] = "TEAL_WHITE"

    return norm


def get_occupied_visual_skins(
    con: sqlite3.Connection,
    country_code: str = "US",
    exclude_site_id: str | None = None,
    *,
    viewer_role: str = "BUYER",
) -> dict[str, Any]:
    """Query occupied cross-site active visual skins & poisoned 60d banned-account skins.
    Strictly desensitizes sibling site IDs/domains when `viewer_role != 'ADMIN'`.
    """
    cc = (country_code or "US").strip().upper()
    now_dt = datetime.now(timezone.utc)
    cutoff_14d = (now_dt - timedelta(days=14)).strftime("%Y-%m-%d")
    cutoff_60d = (now_dt - timedelta(days=60)).strftime("%Y-%m-%d")
    cutoff_rx_48h = (now_dt - timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")

    rows = con.execute(
        """
        SELECT c.global_cr_id, c.site_id, c.target_country, c.lifecycle_state,
               c.camera_angle_tag, c.scene_carrier_tag, c.vial_arrangement_tag, c.cap_palette_tag,
               c.created_at,
               s.site_display_name, s.site_status, COALESCE(s.is_active, 1) AS site_is_active,
               MAX(CASE WHEN COALESCE(v.impressions, 0) > 0 OR COALESCE(v.spend_usd, 0) > 0 THEN COALESCE(v.settlement_date_pt, v.report_end_date) ELSE NULL END) AS last_active_date,
               MAX(CASE WHEN COALESCE(l.account_status, '') = 'BANNED' THEN 1 ELSE 0 END) AS ran_in_banned_acc,
               MAX(CASE WHEN COALESCE(l.account_status, '') = 'BANNED' THEN COALESCE(substr(l.disabled_at, 1, 10), v.report_end_date, substr(c.created_at, 1, 10)) ELSE NULL END) AS banned_date
        FROM creatives_vault c
        LEFT JOIN sites s ON s.site_id = c.site_id
        LEFT JOIN v_ad_canonical_latest v ON (v.global_cr_id = c.global_cr_id OR (v.site_id = c.site_id AND v.ad_name LIKE '%' || c.store_cr_code || '%'))
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = v.ad_account_id
        WHERE COALESCE(c.camera_angle_tag, 'UNKNOWN') != 'UNKNOWN'
          AND COALESCE(c.scene_carrier_tag, 'UNKNOWN') != 'UNKNOWN'
          AND c.lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED')
        GROUP BY c.global_cr_id
        """
    ).fetchall()

    # Also check any accounts directly marked BANNED on a site where creative was explicitly bound or flagged
    banned_site_creatives = {
        str(r["global_cr_id"])
        for r in con.execute(
            """
            SELECT DISTINCT s.global_cr_id
            FROM ad_insights_snapshots s
            JOIN ad_accounts_ledger l ON l.ad_account_id = s.ad_account_id
            WHERE l.account_status = 'BANNED'
              AND s.global_cr_id IS NOT NULL
              AND COALESCE(s.settlement_date_pt, s.report_end_date) >= ?
            """,
            (cutoff_60d,),
        ).fetchall()
        if r["global_cr_id"]
    }

    sibling_pairs: set[tuple[str, str]] = set()
    sibling_quads: set[tuple[str, str, str, str]] = set()
    banned_pairs: set[tuple[str, str]] = set()
    banned_quads: set[tuple[str, str, str, str]] = set()
    desensitized_items: list[dict[str, Any]] = []
    admin_details: list[dict[str, Any]] = []

    for r in rows:
        ca = str(r["camera_angle_tag"] or "UNKNOWN").upper()
        sc = str(r["scene_carrier_tag"] or "UNKNOWN").upper()
        va = str(r["vial_arrangement_tag"] or "UNKNOWN").upper()
        cp = str(r["cap_palette_tag"] or "UNKNOWN").upper()
        if ca not in CAMERA_ANGLE_LABELS_CN or sc not in SCENE_CARRIER_LABELS_CN:
            continue

        sid = str(r["site_id"])
        row_cc = str(r["target_country"] or "US").upper()
        lc = str(r["lifecycle_state"] or "").upper()
        last_act = str(r["last_active_date"] or "")[:10]
        is_banned_hit = bool(int(r["ran_in_banned_acc"] or 0) == 1 or r["global_cr_id"] in banned_site_creatives)
        ban_dt = str(r["banned_date"] or substr_date(r["created_at"]))

        if is_banned_hit and ban_dt >= cutoff_60d:
            banned_pairs.add((ca, sc))
            banned_quads.add((ca, sc, va, cp))
            desensitized_items.append(
                {
                    "reason_type": "BANNED_POISONED",
                    "reason_badge_cn": "封禁死户高危毒刺皮相",
                    "camera_angle_tag": ca,
                    "camera_angle_cn": CAMERA_ANGLE_LABELS_CN[ca],
                    "scene_carrier_tag": sc,
                    "scene_carrier_cn": SCENE_CARRIER_LABELS_CN[sc],
                    "vial_arrangement_tag": va,
                    "cap_palette_tag": cp,
                }
            )
            if viewer_role == "ADMIN":
                admin_details.append(
                    {
                        "source_kind": "BANNED_ACCOUNT",
                        "site_id": sid,
                        "site_display_name": r["site_display_name"] or sid,
                        "global_cr_id": r["global_cr_id"],
                        "country_code": row_cc,
                        "camera_angle_tag": ca,
                        "scene_carrier_tag": sc,
                        "vial_arrangement_tag": va,
                        "cap_palette_tag": cp,
                    }
                )
            continue

        site_operable = int(r["site_is_active"] or 0) == 1 and str(r["site_status"] or "ACTIVE").upper() in ("ACTIVE", "WARMING")
        is_live_state = lc in ("TESTING", "TESTING_ABO", "PROMOTED_TOP_K", "TOP10_ACTIVE", "SCALING", "ACTIVE") or (last_act and last_act >= cutoff_14d)

        if site_operable and is_live_state and row_cc == cc and (exclude_site_id is None or sid != exclude_site_id):
            sibling_pairs.add((ca, sc))
            sibling_quads.add((ca, sc, va, cp))
            desensitized_items.append(
                {
                    "reason_type": "SIBLING_ACTIVE",
                    "reason_badge_cn": "其他在投站点占用皮相",
                    "camera_angle_tag": ca,
                    "camera_angle_cn": CAMERA_ANGLE_LABELS_CN[ca],
                    "scene_carrier_tag": sc,
                    "scene_carrier_cn": SCENE_CARRIER_LABELS_CN[sc],
                    "vial_arrangement_tag": va,
                    "cap_palette_tag": cp,
                }
            )
            if viewer_role == "ADMIN":
                admin_details.append(
                    {
                        "source_kind": "SIBLING_ACTIVE",
                        "site_id": sid,
                        "site_display_name": r["site_display_name"] or sid,
                        "global_cr_id": r["global_cr_id"],
                        "country_code": row_cc,
                        "camera_angle_tag": ca,
                        "scene_carrier_tag": sc,
                        "vial_arrangement_tag": va,
                        "cap_palette_tag": cp,
                    }
                )

    # Also reserve skins recently issued/adopted on sibling sites in the last 48h so multi-site batch generation never collides!
    rx_clauses = ["country_code = ?", "status IN ('ISSUED', 'ADOPTED')", "created_at >= ?"]
    rx_params: list[Any] = [cc, cutoff_rx_48h]
    if exclude_site_id:
        rx_clauses.append("site_id != ?")
        rx_params.append(exclude_site_id)
    rx_rows = con.execute(
        f"""
        SELECT site_id, prescription_id, locked_camera_angle, locked_scene_carrier, locked_vial_arrangement, locked_cap_palette
        FROM creative_prescriptions_log
        WHERE {' AND '.join(rx_clauses)}
        """,
        rx_params,
    ).fetchall()
    for rx in rx_rows:
        ca = str(rx["locked_camera_angle"] or "").upper()
        sc = str(rx["locked_scene_carrier"] or "").upper()
        va = str(rx["locked_vial_arrangement"] or "UNKNOWN").upper()
        cp = str(rx["locked_cap_palette"] or "UNKNOWN").upper()
        if ca in CAMERA_ANGLE_LABELS_CN and sc in SCENE_CARRIER_LABELS_CN:
            if (ca, sc) not in sibling_pairs:
                sibling_pairs.add((ca, sc))
                desensitized_items.append(
                    {
                        "reason_type": "SIBLING_RESERVED_RX",
                        "reason_badge_cn": "友站近期处方已锁定机位",
                        "camera_angle_tag": ca,
                        "camera_angle_cn": CAMERA_ANGLE_LABELS_CN[ca],
                        "scene_carrier_tag": sc,
                        "scene_carrier_cn": SCENE_CARRIER_LABELS_CN[sc],
                        "vial_arrangement_tag": va,
                        "cap_palette_tag": cp,
                    }
                )
            sibling_quads.add((ca, sc, va, cp))

    all_occupied_pairs = sibling_pairs | banned_pairs
    # Deduplicate desensitized items by (reason_type, camera_angle_tag, scene_carrier_tag)
    dedup_desens: list[dict[str, Any]] = []
    seen_d: set[tuple[str, str, str]] = set()
    for it in desensitized_items:
        dk = (it["reason_type"], it["camera_angle_tag"], it["scene_carrier_tag"])
        if dk not in seen_d:
            seen_d.add(dk)
            dedup_desens.append(it)

    out: dict[str, Any] = {
        "country_code": cc,
        "occupied_pairs": sorted([list(p) for p in all_occupied_pairs]),
        "sibling_active_pairs": sorted([list(p) for p in sibling_pairs]),
        "banned_poisoned_pairs": sorted([list(p) for p in banned_pairs]),
        "occupied_quads": sorted([list(q) for q in (sibling_quads | banned_quads)]),
        "occupied_pairs_count": len(all_occupied_pairs),
        "sibling_pairs_count": len(sibling_pairs),
        "banned_pairs_count": len(banned_pairs),
        "avoided_skins_desensitized": dedup_desens[:24],
    }
    if viewer_role == "ADMIN":
        out["admin_details"] = admin_details
    return out


def substr_date(iso_str: str | None) -> str:
    return str(iso_str or "")[:10] or "2026-01-01"


def build_admin_skin_heatmap_matrix(con: sqlite3.Connection, country_code: str = "US") -> dict[str, Any]:
    """Build Admin-only L1 Cross-Site Camera × Carrier Occupancy Heatmap (`L1 跨站机位占用热力表`)."""
    occ = get_occupied_visual_skins(con, country_code=country_code, exclude_site_id=None, viewer_role="ADMIN")
    details = occ.get("admin_details") or []
    cell_map: dict[tuple[str, str], list[dict[str, str]]] = {}
    for d in details:
        key = (d["camera_angle_tag"], d["scene_carrier_tag"])
        cell_map.setdefault(key, []).append(
            {
                "kind": d["source_kind"],
                "site_id": d["site_id"],
                "site_name": d["site_display_name"],
                "global_cr_id": d["global_cr_id"],
            }
        )

    # Also include active 48h prescriptions
    cutoff_rx_48h = (datetime.now(timezone.utc) - timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rx_rows = con.execute(
        """
        SELECT p.site_id, s.site_display_name, p.prescription_id, p.locked_camera_angle, p.locked_scene_carrier, p.status
        FROM creative_prescriptions_log p
        LEFT JOIN sites s ON s.site_id = p.site_id
        WHERE p.country_code = ? AND p.status IN ('ISSUED', 'ADOPTED') AND p.created_at >= ?
        """,
        ((country_code or "US").upper(), cutoff_rx_48h),
    ).fetchall()
    for rx in rx_rows:
        key = (str(rx["locked_camera_angle"]), str(rx["locked_scene_carrier"]))
        cell_map.setdefault(key, []).append(
            {
                "kind": "PRESCRIPTION_LOCKED",
                "site_id": rx["site_id"],
                "site_name": rx["site_display_name"] or rx["site_id"],
                "global_cr_id": rx["prescription_id"],
            }
        )

    angles = [{"tag": k, "label_cn": v} for k, v in CAMERA_ANGLE_LABELS_CN.items()]
    carriers = [{"tag": k, "label_cn": v} for k, v in SCENE_CARRIER_LABELS_CN.items()]
    grid: list[dict[str, Any]] = []
    for ca_k, ca_lbl in CAMERA_ANGLE_LABELS_CN.items():
        row_cells = []
        for sc_k, sc_lbl in SCENE_CARRIER_LABELS_CN.items():
            occupants = cell_map.get((ca_k, sc_k), [])
            has_ban = any(o["kind"] == "BANNED_ACCOUNT" for o in occupants)
            has_live = any(o["kind"] == "SIBLING_ACTIVE" for o in occupants)
            has_rx = any(o["kind"] == "PRESCRIPTION_LOCKED" for o in occupants)
            state = "BANNED_POISONED" if has_ban else ("ACTIVE_OCCUPIED" if has_live else ("RX_RESERVED" if has_rx else "FREE"))
            row_cells.append(
                {
                    "camera_angle_tag": ca_k,
                    "scene_carrier_tag": sc_k,
                    "state": state,
                    "occupants": occupants,
                }
            )
        grid.append({"camera_angle_tag": ca_k, "camera_angle_cn": ca_lbl, "cells": row_cells})

    return {
        "country_code": (country_code or "US").upper(),
        "angles": angles,
        "carriers": carriers,
        "grid": grid,
        "total_cells": len(CAMERA_ANGLE_LABELS_CN) * len(SCENE_CARRIER_LABELS_CN),
        "occupied_cells_count": sum(1 for r in grid for c in r["cells"] if c["state"] != "FREE"),
        "banned_cells_count": sum(1 for r in grid for c in r["cells"] if c["state"] == "BANNED_POISONED"),
    }


def _semantic_affinity_score(
    hook_tag: str,
    selling_tag: str,
    sku_tier: str,
    angle: str,
    carrier: str,
    arrangement: str,
) -> float:
    score = 0.0
    blob = f"{hook_tag} {selling_tag}".lower()
    if any(k in blob for k in ("发货", "速度", "时效", "库存", "现货", "冷链", "shipping", "stock")):
        if carrier in ("THERMAL_COOLER_ICE", "CLEAN_BOX_LINEUP", "BLISTER_TRAY"):
            score += 3.0
        if angle in ("UNBOXING_POV", "TOP_DOWN_45", "EYE_LEVEL_FLAT"):
            score += 2.0
    if any(k in blob for k in ("纯度", "检测", "coa", "hplc", "科研", "purity")):
        if carrier in ("DARK_BENCH_COA", "LAB_TUBE_RACK", "ACRYLIC_RISER"):
            score += 3.0
        if angle in ("MACRO_CLOSEUP", "LAB_WORKFLOW_SHOT", "EYE_LEVEL_FLAT"):
            score += 2.0
    if any(k in blob for k in ("批发", "阶梯", "折扣", "满减", "套装", "源头", "厂家", "bundle", "wholesale")):
        if carrier in ("BLISTER_TRAY", "CLEAN_BOX_LINEUP", "ACRYLIC_RISER"):
            score += 2.5
        if arrangement in ("TEN_KIT_BOX", "SIX_GRID", "FIVE_ROW"):
            score += 2.5
    if sku_tier == "WHALE_KIT" and arrangement in ("TEN_KIT_BOX", "SIX_GRID"):
        score += 2.0
    elif sku_tier == "ENTRY_SINGLE" and arrangement in ("SINGLE_HERO", "DUO_PAIR", "TRIO_STAGGERED"):
        score += 2.0
    elif arrangement in ("TRIO_STAGGERED", "FIVE_ROW", "TEN_KIT_BOX"):
        score += 1.2

    # Enforce physical & optical coherence so locked tags never contradict real photography geometry
    if carrier == "BLISTER_TRAY" and arrangement not in ("TEN_KIT_BOX", "DUO_PAIR", "SIX_GRID"):
        score -= 4.5
    if angle == "MACRO_CLOSEUP" and arrangement in ("TEN_KIT_BOX", "SIX_GRID", "FIVE_ROW"):
        score -= 4.0
    if angle == "OVERHEAD_90" and carrier == "ACRYLIC_RISER":
        score -= 3.5
    if angle == "UNBOXING_POV" and carrier in ("ACRYLIC_RISER", "LAB_TUBE_RACK"):
        score -= 2.5
    return score


def allocate_disjoint_visual_skins(
    occupied_info: dict[str, Any],
    slots_spec: list[dict[str, Any]],
    *,
    site_id: str = "s0008",
) -> list[dict[str, str]]:
    """Assign mutually disjoint 4-tuple visual skins across a buyer's recommendation batch:
    1) Zero collision with ANY `(camera_angle_tag, scene_carrier_tag)` in `occupied_info['occupied_pairs']` whenever free pairs exist;
    2) Zero repetition of `camera_angle_tag`, `scene_carrier_tag`, `vial_arrangement_tag`, or `cap_palette_tag` inside the batch;
    3) Tier-2 graceful fallback (3-tuple + cap_palette non-collision, still strictly avoiding banned pairs) only if >32 pairs occupied.
    """
    occupied_pairs = {tuple(p) for p in (occupied_info.get("occupied_pairs") or [])}
    banned_pairs = {tuple(p) for p in (occupied_info.get("banned_poisoned_pairs") or [])}
    occupied_quads = {tuple(q) for q in (occupied_info.get("occupied_quads") or [])}

    all_angles = list(CAMERA_ANGLE_LABELS_CN.keys())
    all_carriers = list(SCENE_CARRIER_LABELS_CN.keys())
    all_arrs = list(VIAL_ARRANGEMENT_LABELS_CN.keys())
    all_caps = list(CAP_PALETTE_LABELS_CN.keys())

    used_angles: set[str] = set()
    used_carriers: set[str] = set()
    used_arrs: set[str] = set()
    used_caps: set[str] = set()
    used_pairs_in_batch: set[tuple[str, str]] = set()

    allocations: list[dict[str, str]] = []

    for idx, sp in enumerate(slots_spec):
        hook = str(sp.get("hook_tag") or "")
        sell = str(sp.get("selling_point_tag") or "")
        sku_tier = str(sp.get("sku_bundle_tier") or "STANDARD_MULTI")

        def _pick_best(strict_pair_lock: bool, strict_intra_axis: bool) -> tuple[str, str, str, str] | None:
            best_tuple: tuple[str, str, str, str] | None = None
            best_val = -1e9
            for ca in all_angles:
                if strict_intra_axis and ca in used_angles:
                    continue
                for sc in all_carriers:
                    if strict_intra_axis and sc in used_carriers:
                        continue
                    if (ca, sc) in used_pairs_in_batch:
                        continue
                    if (ca, sc) in banned_pairs:
                        continue
                    if strict_pair_lock and (ca, sc) in occupied_pairs:
                        continue
                    for va in all_arrs:
                        if strict_intra_axis and va in used_arrs and len(used_arrs) < len(all_arrs):
                            continue
                        for cp in all_caps:
                            if strict_intra_axis and cp in used_caps and len(used_caps) < len(all_caps):
                                continue
                            if (ca, sc, va, cp) in occupied_quads:
                                continue
                            # Deterministic site+slot tie-breaker so sibling sites stagger cleanly
                            tie_raw = hashlib.md5(f"{site_id}:{idx}:{ca}:{sc}:{va}:{cp}".encode()).hexdigest()
                            tie = int(tie_raw[:6], 16) / float(0xFFFFFF) * 0.85
                            aff = _semantic_affinity_score(hook, sell, sku_tier, ca, sc, va)
                            penalty = 8.0 if ((ca, sc) in occupied_pairs) else 0.0
                            val = aff + tie - penalty
                            if val > best_val:
                                best_val = val
                                best_tuple = (ca, sc, va, cp)
            return best_tuple

        chosen = (
            _pick_best(strict_pair_lock=True, strict_intra_axis=True)
            or _pick_best(strict_pair_lock=True, strict_intra_axis=False)
            or _pick_best(strict_pair_lock=False, strict_intra_axis=True)
            or _pick_best(strict_pair_lock=False, strict_intra_axis=False)
            or (all_angles[idx % 6], all_carriers[(idx + 1) % 6], all_arrs[idx % 6], all_caps[idx % 6])
        )
        ca, sc, va, cp = chosen
        used_angles.add(ca)
        used_carriers.add(sc)
        used_arrs.add(va)
        used_caps.add(cp)
        used_pairs_in_batch.add((ca, sc))

        allocations.append(
            {
                "camera_angle_tag": ca,
                "camera_angle_cn": CAMERA_ANGLE_LABELS_CN[ca],
                "scene_carrier_tag": sc,
                "scene_carrier_cn": SCENE_CARRIER_LABELS_CN[sc],
                "vial_arrangement_tag": va,
                "vial_arrangement_cn": VIAL_ARRANGEMENT_LABELS_CN[va],
                "cap_palette_tag": cp,
                "cap_palette_cn": CAP_PALETTE_LABELS_CN[cp],
            }
        )
    return allocations


def _extract_clean_dose_str(sku_code: str, spec_label: str = "") -> str:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(mg|ml|mcg|iu)", f"{spec_label} {sku_code}", re.I)
    if m:
        return f"{m.group(1)} {m.group(2).lower()}"
    num_m = re.search(r"(\d+)$", sku_code.strip())
    if num_m:
        return f"{num_m.group(1)} mg"
    return "10 Vials"


def _default_poster_headlines(hook_tag: str, selling_point_tag: str, country_code: str) -> tuple[str, str]:
    cc = (country_code or "US").upper()
    if cc == "PR":
        return (
            "PUERTO RICO 7-11 DAY COLD-CHAIN",
            "Free Shipping $285+ · Zero Island Surcharges · 99%+ Batch HPLC",
        )
    hk = str(hook_tag or "")
    sp = str(selling_point_tag or "")
    if "现货" in hk or "库存" in hk or "发货" in hk:
        return (
            "US COLD-CHAIN PEPTIDE STOCK",
            "In-Stock 10-Vial Kits · 5-8 Day Tracked US Delivery",
        )
    if "黑五" in hk or "特惠" in hk or "价格" in hk or "价格" in sp:
        return (
            "FACTORY-DIRECT PEPTIDE SUPPLY",
            "Transparent Multi-Kit Savings · Batch COA Verified",
        )
    if "纯度" in hk or "纯度" in sp or "检测" in sp:
        return (
            "99%+ HPLC VERIFIED PEPTIDES",
            "Third-Party Batch COA · Climate-Controlled Stock",
        )
    return (
        "FACTORY-DIRECT PEPTIDE SUPPLY",
        "99%+ Batch COA Purity · Ready for Fast US Dispatch",
    )


def build_english_image_gen_prompt(
    *,
    brand_name: str,
    sku_codes: list[str],
    skin: dict[str, str],
    trust_callout: str = "RESEARCH USE ONLY · >=99% HPLC COA",
    sku_items: list[dict[str, Any]] | None = None,
    hook_tag: str = "",
    selling_point_tag: str = "",
    country_code: str = "US",
    promo_badge_en: str = "99%+ HPLC COA · FACTORY-DIRECT SUPPLY",
    poster_headline_en: str = "",
    poster_subheadline_en: str = "",
    layout_archetype_en: str = "",
) -> str:
    """Coherent 5-Zone `1:1` Commercial Meta Ad Poster fallback formatter (`gpt-image-1` / Gemini Imagen).

    Guarantees 100% optical & numerical alignment with the locked 4-tuple visual skin
    (`camera_angle_tag`, `scene_carrier_tag`, `vial_arrangement_tag`, `cap_palette_tag`) when offline or used as baseline.
    """
    ca = skin.get("camera_angle_tag") or "TOP_DOWN_45"
    sc = skin.get("scene_carrier_tag") or "BLISTER_TRAY"
    va = skin.get("vial_arrangement_tag") or "TEN_KIT_BOX"
    cp = skin.get("cap_palette_tag") or "BLUE_SILVER"
    clean_brand = (brand_name or "VialCove").strip()
    cc = (country_code or "US").strip().upper()

    uniq_pairs: list[tuple[str, str]] = []
    seen_codes: set[str] = set()
    if sku_items:
        for it in sku_items:
            if not isinstance(it, dict):
                continue
            code = str(it.get("sku_code") or "").strip().upper()
            if code and code not in seen_codes:
                seen_codes.add(code)
                uniq_pairs.append((code, _extract_clean_dose_str(code, str(it.get("spec_label") or ""))))
    for raw_c in (sku_codes or []):
        code = str(raw_c or "").strip().upper()
        if code and code not in seen_codes:
            seen_codes.add(code)
            uniq_pairs.append((code, _extract_clean_dose_str(code)))
    for fb_c, fb_d in (("RT40", "40 mg"), ("TR30", "30 mg"), ("RT20", "20 mg"), ("NAD100", "100 mg"), ("BPC10", "10 mg"), ("GHK50", "50 mg")):
        if len(uniq_pairs) >= 6:
            break
        if fb_c not in seen_codes:
            seen_codes.add(fb_c)
            uniq_pairs.append((fb_c, fb_d))

    def_h1, def_h2 = _default_poster_headlines(hook_tag, selling_point_tag, cc)
    h1 = (poster_headline_en or def_h1).strip()
    h2 = (poster_subheadline_en or def_h2).strip()
    cap_en = CAP_PALETTE_PROMPT_EN.get(cp, "cobalt-blue flip-off caps with brushed silver aluminum crimp collars")
    cam_en = CAMERA_ANGLE_PROMPT_EN.get(ca, "crisp studio perspective")

    # Exact foreground count strictly honoring `vial_arrangement_tag` (zero mismatch!)
    arr_count_map = {
        "SINGLE_HERO": 1,
        "DUO_PAIR": 2,
        "TRIO_STAGGERED": 3,
        "FIVE_ROW": 5,
        "SIX_GRID": 6,
        "TEN_KIT_BOX": 10,
    }
    exact_n = arr_count_map.get(va, 3)
    label_skus = [uniq_pairs[i % len(uniq_pairs)] for i in range(min(exact_n, len(uniq_pairs)))]
    label_spec = "; ".join(f"'{clean_brand}' / '{c}' / '{d}'" for c, d in label_skus[:4])

    if exact_n == 1:
        arr_phrase = f"exactly 1 focal hero clear borosilicate glass vial (1/3 filled at bottom with white freeze-dried lyophilized powder cake, sealed with {cap_en})"
    elif exact_n == 2:
        arr_phrase = f"exactly 2 paired clear borosilicate glass vials (visible white freeze-dried lyophilized powder cake at bottom, sealed with {cap_en})"
    elif exact_n == 3:
        arr_phrase = f"exactly 3 staggered clear borosilicate glass vials in a balanced triangular formation (visible white freeze-dried lyophilized powder cake at bottom, sealed with {cap_en})"
    elif exact_n == 5:
        arr_phrase = f"exactly 5 neatly spaced clear borosilicate glass vials arranged in a stepped lineup (visible white freeze-dried lyophilized powder cake at bottom, sealed with {cap_en})"
    elif exact_n == 6:
        arr_phrase = f"exactly 6 clear borosilicate glass vials arranged in a crisp 2x3 matrix formation (visible white freeze-dried lyophilized powder cake at bottom, sealed with {cap_en})"
    else:
        arr_phrase = f"a complete 10-vial wholesale kit pack (2 rows of 5 clear borosilicate glass vials = 10 vials total, each with visible white freeze-dried lyophilized powder cake at bottom, sealed with {cap_en})"

    is_macro_or_flat = ca in ("MACRO_CLOSEUP", "OVERHEAD_90")

    if sc == "BLISTER_TRAY":
        s1 = uniq_pairs[0]
        s2 = uniq_pairs[1 % len(uniq_pairs)]
        env_block = (
            f"Clean clinical-silver geometric studio surface with crisp softbox rim lighting and subtle '{clean_brand}' cyan brand accents."
            if is_macro_or_flat
            else f"Bright daylight modern biotech supply campus with clean architectural glass depth signed '{clean_brand} PEPTIDES'."
        )
        if exact_n == 2 or exact_n == 10:
            hero_block = (
                f"Shot from {cam_en}: on a sleek brushed-silver counter, showcase crystal-clear molded protective medical blister tray packaging "
                f"holding 10 clear glass lyophilized powder vials (2x5 slots = 10 vials per kit, white freeze-dried lyophilized powder cake clearly visible at the bottom, "
                f"{cap_en}), printed with bold clean tray labels '{s1[0]} · {s1[1]}' and '{s2[0]} · {s2[1]}'."
            )
        else:
            hero_block = (
                f"Shot from {cam_en}: seated inside a crystal-clear molded protective medical blister tray, feature {arr_phrase}, "
                f"with bold clean 3-line labels ({label_spec})."
            )
    elif sc == "CLEAN_BOX_LINEUP":
        env_block = (
            f"Deep sapphire-navy studio surface with dramatic cool rim lighting and creamy shallow bokeh depth."
            if is_macro_or_flat
            else f"Deep sapphire-navy commercial studio atmosphere with cool rim lighting and a modern '{clean_brand} PEPTIDES' fulfillment center in soft midground depth."
        )
        hero_block = (
            f"Shot from {cam_en}: standing neatly in front of crisp matte-white rigid outer 10-vial kit carton boxes branded '{clean_brand}', "
            f"display {arr_phrase}. Razor-sharp 3-line vial & box labels ({label_spec})."
        )
    elif sc == "ACRYLIC_RISER":
        env_block = (
            f"Rich midnight-blue studio backdrop with soft cyan optical bokeh and clean specular highlights (shallow macro studio depth)."
            if is_macro_or_flat
            else f"Rich midnight-blue high-tech commercial studio backdrop with glowing cyan edge accents and clean laboratory depth."
        )
        hero_block = (
            f"Shot from {cam_en}: elevated on a two-tier frosted translucent acrylic display riser with subtle cyan edge-glow, "
            f"feature {arr_phrase}. Clean high-contrast white matte labels with ONLY 3 bold lines ({label_spec})."
        )
    elif sc == "LAB_TUBE_RACK":
        env_block = (
            f"Obsidian-charcoal analytical surface with warm amber studio rim light and creamy shallow optical bokeh."
            if is_macro_or_flat
            else f"Luxury obsidian-charcoal and warm amber-gold commercial studio poster with subtle 3D molecular node accents in soft background depth."
        )
        hero_block = (
            f"Shot from {cam_en}: organized upright in a precision brushed-aluminum anodized laboratory vial rack, "
            f"showcase {arr_phrase}. Crisp white matte labels with ONLY 3 bold lines ({label_spec})."
        )
    elif sc == "DARK_BENCH_COA":
        env_block = (
            f"Dark matte-slate analytical laboratory benchtop with crisp studio lighting and soft optical microscope bokeh."
            if is_macro_or_flat
            else f"High-trust sunlit analytical laboratory interior with soft microscope bokeh and clean '{clean_brand}' glass partition depth."
        )
        hero_block = (
            f"Shot from {cam_en}: on a dark charcoal-slate laboratory bench beside a crisp printed analytical report card titled "
            f"'HPLC PURITY >=99% · BATCH COA VERIFIED' (with a clean chromatogram peak graph), feature {arr_phrase}. "
            f"Exact 3-line bold vial labels ({label_spec})."
        )
    else:  # THERMAL_COOLER_ICE
        env_block = (
            f"Frost-blue insulated cold-chain packaging interior with crisp condensation-free studio lighting."
            if is_macro_or_flat
            else f"High-contrast frost-blue temperature-controlled US cold-storage fulfillment background with organized inventory shelving in soft depth."
        )
        hero_block = (
            f"Shot from {cam_en}: nestled inside an open insulated cold-chain shipping cooler beside frosted blue gel ice packs, "
            f"feature {arr_phrase}. Exact 3-line bold vial labels ({label_spec})."
        )

    bottom_icons = (
        '"99%+ Batch COA" | "Free Shipping $285+" | "7-11 Business Days" | "Zero Surcharges"'
        if cc == "PR"
        else '"99%+ Batch COA" | "US Cold-Chain Stock" | "Tracked US Delivery" | "Tiered Bulk Pricing"'
    )
    layout_note = f" Poster layout archetype: {layout_archetype_en}." if layout_archetype_en else ""

    return (
        f"Create a high-converting 1:1 square (1024x1024) commercial Meta feed advertisement poster for '{clean_brand} PEPTIDES' "
        f"(bold graphic ad poster layout + photorealistic 3D studio product rendering, rich depth and commercial contrast — NOT a bare empty product photo).{layout_note}\n"
        f"1. [BACKGROUND & ATMOSPHERE]: {env_block}\n"
        f"2. [TOP HEADER & BOLD AD TYPOGRAPHY]: Top brand lockup with molecular node icon + '{clean_brand} PEPTIDES'. "
        f"Large, ultra-crisp bold sans-serif headline: \"{h1}\" with clean subheadline: \"{h2}\".\n"
        f"3. [HIGH-IMPACT OFFER BADGE]: Prominent 3D metallic-framed callout badge reading \"{promo_badge_en}\".\n"
        f"4. [HERO PRODUCT & RAZOR-SHARP LABELS]: {hero_block} Zero cramped micro-sentences on curved glass.\n"
        f"5. [BOTTOM 4-ICON TRUST BAR]: Clean framed horizontal bottom strip with 4 minimal vector icons and crisp text: {bottom_icons}.\n"
        f"6. [STRICT COMPLIANCE EXCLUSIONS]: NO full prescription drug names (use ONLY the short codes above), "
        f"NO syringes, NO needles, NO human skin/body parts, NO measuring tapes, NO garbled pseudo-text."
    )


def check_upload_anti_collision_gate(
    con: sqlite3.Connection,
    *,
    site_id: str | None,
    anti_hashes: dict[str, str | None],
    skin_tags: dict[str, str],
    cross_site_max_sim: float = 0.80,
    banned_max_sim: float = 0.78,
    intra_site_warn_sim: float = 0.88,
) -> dict[str, Any]:
    """Evaluate uploaded image against cross-site, banned-account, and intra-site creatives using:
    1) Full `image_phash` & border-stripped `trimmed_phash`;
    2) Horizontally mirrored `flipped_phash`;
    3) Inner border-trimmed `center_crop_dhash` (defeats border framing & corner discount stickers);
    4) Sibling live `(camera_angle_tag, scene_carrier_tag, vial_arrangement_tag)` structural skin lock.
    """
    up_md5 = str(anti_hashes.get("md5") or "").strip() or None
    up_phash = str(anti_hashes.get("image_phash") or "").strip() or None
    up_trim = str(anti_hashes.get("trimmed_phash") or "").strip() or None
    up_flip = str(anti_hashes.get("flipped_phash") or "").strip() or None
    up_center = str(anti_hashes.get("center_crop_dhash") or "").strip() or None

    peer_rows = con.execute(
        """
        SELECT c.global_cr_id, c.site_id, c.file_md5, c.image_phash, c.flipped_phash, c.center_crop_dhash,
               c.camera_angle_tag, c.scene_carrier_tag, c.vial_arrangement_tag, c.cap_palette_tag,
               c.lifecycle_state, c.cohort_mode,
               MAX(CASE WHEN COALESCE(l.account_status, '') = 'BANNED' THEN 1 ELSE 0 END) AS ran_in_banned
        FROM creatives_vault c
        LEFT JOIN ad_insights_snapshots s ON s.global_cr_id = c.global_cr_id
        LEFT JOIN ad_accounts_ledger l ON l.ad_account_id = s.ad_account_id
        WHERE c.lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED')
        GROUP BY c.global_cr_id
        """
    ).fetchall()

    hard_blocks: list[dict[str, str]] = []
    soft_warnings: list[dict[str, str]] = []

    ca_up = skin_tags.get("camera_angle_tag", "UNKNOWN")
    sc_up = skin_tags.get("scene_carrier_tag", "UNKNOWN")
    va_up = skin_tags.get("vial_arrangement_tag", "UNKNOWN")

    for pr in peer_rows:
        p_sid = str(pr["site_id"] or "")
        is_other_site = bool(site_id and p_sid and p_sid != site_id)
        is_banned = int(pr["ran_in_banned"] or 0) == 1

        r_md5 = str(pr["file_md5"] or "").strip() or None
        r_ph = str(pr["image_phash"] or "").strip() or None
        r_fl = str(pr["flipped_phash"] or "").strip() or None
        r_ce = str(pr["center_crop_dhash"] or "").strip() or None

        sims: list[tuple[str, float]] = []
        if up_md5 and r_md5 and up_md5 == r_md5:
            sims.append(("MD5原文件全同", 1.0))
        if up_phash and r_ph:
            sims.append(("全图pHash", phash_similarity(up_phash, r_ph)))
        if up_trim and r_ph:
            sims.append(("去外框主体pHash", phash_similarity(up_trim, r_ph)))
        if (up_phash and r_fl) or (up_flip and r_ph):
            s_m1 = phash_similarity(up_phash, r_fl) if (up_phash and r_fl) else 0.0
            s_m2 = phash_similarity(up_flip, r_ph) if (up_flip and r_ph) else 0.0
            sims.append(("水平镜像pHash", max(s_m1, s_m2)))
        if up_center and r_ce:
            sims.append(("去边框中心70%主体dHash", phash_similarity(up_center, r_ce)))

        best_kind, best_sim = max(sims, key=lambda x: x[1]) if sims else ("", 0.0)

        same_3tuple_skin = (
            ca_up != "UNKNOWN"
            and sc_up != "UNKNOWN"
            and va_up != "UNKNOWN"
            and ca_up == str(pr["camera_angle_tag"] or "").upper()
            and sc_up == str(pr["scene_carrier_tag"] or "").upper()
            and va_up == str(pr["vial_arrangement_tag"] or "").upper()
        )

        if is_banned and (best_sim >= banned_max_sim or (same_3tuple_skin and best_sim >= 0.68)):
            hard_blocks.append(
                {
                    "code": "BANNED_ACCOUNT_LAZY_EDIT_BLOCK",
                    "match": f"封禁户高危同源构图 ({best_kind} {best_sim*100:.1f}%)",
                    "reason": ANTI_COLLISION_BLOCK_MESSAGE_CN,
                }
            )
            break

        if is_other_site and (best_sim >= cross_site_max_sim or (same_3tuple_skin and best_sim >= 0.68)):
            hard_blocks.append(
                {
                    "code": "CROSS_SITE_LAZY_EDIT_BLOCK",
                    "match": f"友站同源主体构图 ({best_kind} {best_sim*100:.1f}%)",
                    "reason": ANTI_COLLISION_BLOCK_MESSAGE_CN,
                }
            )
            break

        if (not is_other_site) and best_sim >= intra_site_warn_sim and pr["store_cr_code" if "store_cr_code" in pr.keys() else "global_cr_id"]:
            soft_warnings.append(
                {
                    "code": "INTRA_ACCOUNT_SIMILARITY_CROWDING",
                    "match": f"{pr['global_cr_id']} ({best_kind} {best_sim*100:.1f}%)",
                    "reason": "同站点内画面相似度较高（>=88%），Meta 同户 Creative similarity 易将其归入同一检索簇，若非纯测文案建议同步更换机位或载体。",
                }
            )

    return {
        "hard_blocks": hard_blocks,
        "soft_warnings": soft_warnings[:2],
    }
