"""Shared Deterministic Compliance & pHash/MD5 Duplicate Scanner (`app/ai/compliance_scanner.py`).

Single source of truth used identically by both:
- `app/ai/pre_launch_gate.py` (`audit_and_prepare_link_package`)
- `app/ai/creative_analyzer.py` (`_scan_compliance_and_duplicates`)
"""
from __future__ import annotations

import re
from typing import Any

from ..config.dynamic_registry import DynamicRegistry
from ..utils.image_hash import phash_similarity

PCT_OFF_RE = re.compile(r"(\d{1,2})\s*%\s*off", re.IGNORECASE)
SKU_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2,4}\d{1,3})(?![A-Za-z0-9])")
SYRINGE_NEEDLE_RE = re.compile(
    r"\b(syringe|syringes|needle|needles|hypodermic|subcutaneous)\b|注射器|针头",
    re.IGNORECASE,
)
NEGATED_DISCLAIMER_RE = re.compile(
    r"(?:\b(?:not\s+for|not\s+intended\s+for|non[\-\s]|no|zero|without|never|avoid|exclude|excluding)\s*$|非|无|不含|严禁|禁出现|去掉)\s*$",
    re.IGNORECASE,
)
KNOWN_SKU_TYPOS = {"MOST10": "MOTS10", "TRZ30": "TR30", "RTA40": "RT40"}
ZERO_PHASH = "0000000000000000"

# ---- V4 Round-2 §2.7 Dual-Prohibition Iron Laws (Zero Site Domains / URLs + Zero Installment / BNPL Terms) ----
URL_OR_DOMAIN_RE = re.compile(
    r"(?:https?://[^\s,;)）\"'<>]+|\bwww\.[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?(?:\.[a-z]{2,})+(?:/[^\s,;)）\"'<>]*)?|\b[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.(?:com|net|org|shop|store|io|co|biz|info|online|site|xyz)\b(?:/[^\s,;)）\"'<>]*)?)",
    re.IGNORECASE,
)

INSTALLMENT_BNPL_RE = re.compile(
    r"(?:\b(?:klarna|afterpay|affirm|clearpay|sezzle|zip\s*pay|paypal\s+pay\s+later|pay\s+in\s+4|4[\s\-]?pay|4\s*pagos(?:\s+sin\s+inter[eé]s)?|4\s+interest[\s\-]?free(?:\s+payments?)?|interest[\s\-]?free\s+payments?|installments?|instalments?|split\s+payments?|buy\s+now[\s,\-]*pay\s+later|bnpl)\b|分期付款|免息分期|先买后付|分期)",
    re.IGNORECASE,
)

DUAL_COPY_PROHIBITION_PROMPT_CN = (
    "【全站广告文案双禁令铁律（最高优先级，违者自动作废）】：\n"
    "1. 严禁出现任何站点域名或网址：所有主文案、标题、副标题中绝对禁止出现任何站点域名（包括本站或兄弟站域名，以及任何 http://、https://、www. 或 .com/.net/.org/.shop/.store/.io 域名后缀）！行动号召一律改为引导点击广告下方按钮（如 Tap 'Shop Now' below / Toca 'Comprar ahora' abajo）。\n"
    "2. 严禁出现任何分期付款 / 先买后付词汇：我方独立站无分期通道，绝对禁止出现 Klarna、Afterpay、Affirm、Clearpay、Sezzle、Zip Pay、PayPal Pay Later、Pay in 4、4-Pay、4 pagos、4 interest-free、installment(s)、instalment(s)、split payment、Buy Now Pay Later、BNPL、分期、分期付款、先买后付、免息分期 等词，仅可提信用卡/借记卡、Apple Pay 等真实直付方式。"
)


def collect_all_site_domains(reg_or_con: Any) -> list[str]:
    """Collect all registered site domains from `sites.active_clean_domain` (dynamic, never hardcoded)."""
    con = reg_or_con.con if hasattr(reg_or_con, "con") else reg_or_con
    domains: list[str] = []
    seen: set[str] = set()
    try:
        rows = con.execute("SELECT active_clean_domain, store_api_base_url FROM sites").fetchall()
    except Exception:
        return []
    for r in rows:
        for col in ("active_clean_domain", "store_api_base_url"):
            raw = str(r[col] or "").strip().lower()
            if not raw or "待填" in raw or raw.startswith("local://"):
                continue
            host = re.sub(r"^https?://", "", raw).split("/", 1)[0].split("?", 1)[0].strip()
            bare = host[4:] if host.startswith("www.") else host
            for cand in (host, bare):
                if cand and "." in cand and cand not in seen and not cand.endswith(".local"):
                    seen.add(cand)
                    domains.append(cand)
    return domains


def sanitize_ad_copy_prohibitions(
    text: str,
    site_domains: list[str] | set[str] | tuple[str, ...] | None = None,
    *,
    is_spanish: bool = False,
) -> str:
    """Deterministic post-processor enforcing §2.7 Dual Prohibitions:
    1) Strips all registered site domains and any generic URLs/domains (`.com/.net/.org/.shop/.store/.io`, `http://`, `www.`),
       replacing dangling CTA tails cleanly with button-tap CTAs (`Tap 'Shop Now' below`).
    2) Strips all installment / BNPL payment terms (`Klarna`, `Afterpay`, `Affirm`, `Pay in 4`, `installment`, `分期`, etc.)
       and tidies dangling punctuation/connectors.
    """
    if not text:
        return ""
    s = str(text)
    cta_en = "Tap 'Shop Now' below"
    cta_es = "Toca 'Comprar ahora' abajo"
    cta_repl = cta_es if is_spanish else cta_en

    # 1. Strip explicit site domains (longest first so `www.foo.com` matches before `foo.com`)
    dom_list = sorted({str(d or "").strip().lower() for d in (site_domains or []) if str(d or "").strip()}, key=len, reverse=True)
    dom_patterns = [re.escape(d) for d in dom_list]
    dom_patterns.append(URL_OR_DOMAIN_RE.pattern)
    combined_dom_pat = "(?:" + "|".join(dom_patterns) + ")"

    # Replace common CTA tails like `-> dalhoben.com`, `at dalhoben.com`, `en dalhoben.com`, `(dalhoben.com)`
    s = re.sub(rf"\s*\(\s*{combined_dom_pat}\s*\)", "", s, flags=re.IGNORECASE)
    s = re.sub(
        rf"(?:\s*(?:->|→|=>)\s*|\s+\b(?:at|on|via|visit|en)\s+){combined_dom_pat}\.?",
        f" — {cta_repl}.",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(combined_dom_pat, "", s, flags=re.IGNORECASE)

    # 2. Strip installment / BNPL phrases along with any dangling conjunction/separator
    s = re.sub(
        rf"(?:\s*(?:&|\+|/|·|\||,|、|，|\band\b|\bor\b|\by\b|\bwith\b)\s*)*{INSTALLMENT_BNPL_RE.pattern}(?:\s*(?:supported|available|accepted|options?|plans?|financing|checkout|ready|支持|可选))?",
        "",
        s,
        flags=re.IGNORECASE,
    )

    # 3. Clean up punctuation artifacts while preserving intentional line breaks
    cleaned_lines: list[str] = []
    for ln in s.splitlines():
        ln = re.sub(r"[ \t]{2,}", " ", ln)
        ln = re.sub(r"\s+([,.;:!?])", r"\1", ln)
        ln = re.sub(r"(?:·|\||&|/)\s*(?:·|\||&|/)", "·", ln)
        ln = re.sub(r"\s*(?:->|→|=>)\s*$", "", ln)
        ln = re.sub(r"^\s*(?:·|\||&|/|,)\s*", "", ln)
        ln = re.sub(r"\s*(?:·|\||&|/)\s*$", "", ln)
        ln = re.sub(r"\.\.+", ".", ln)
        cleaned_lines.append(ln.strip())
    out = "\n".join(cleaned_lines)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out


def sanitize_copy_dict_prohibitions(
    copy_obj: dict[str, Any],
    site_domains: list[str] | set[str] | tuple[str, ...] | None = None,
    *,
    is_spanish: bool = False,
) -> dict[str, Any]:
    """Sanitize all ad-copy text fields inside a copy prescription / suggestion dict."""
    if not isinstance(copy_obj, dict):
        return copy_obj
    out = dict(copy_obj)
    for k in ("primary_text", "headline_text", "headline", "description_text", "description", "ad_copy", "our_script_example"):
        if k in out and isinstance(out[k], str) and out[k].strip():
            out[k] = sanitize_ad_copy_prohibitions(out[k], site_domains, is_spanish=is_spanish)
    return out


def _is_negated_disclaimer(text: str, match_start: int) -> bool:
    """Ignore harmless compliance disclaimers like 'Not for human consumption', 'Non-injectable', 'No needles'."""
    prefix = text[max(0, match_start - 28):match_start]
    return bool(NEGATED_DISCLAIMER_RE.search(prefix))


def scan_deterministic_compliance_and_duplicates(
    reg: DynamicRegistry,
    *,
    site_id: str | None,
    combined_text: str,
    page_name_used: str = "",
    md5_hex: str | None = None,
    phash_hex: str | None = None,
    is_competitor_teardown: bool = False,
) -> dict[str, Any]:
    """Run all deterministic image fingerprint, lexicon, brand-leak, promo, and SKU checks."""
    con = reg.con
    text_blob = combined_text or ""
    page_txt = page_name_used or ""
    clean_md5 = str(md5_hex or "").strip() or None
    clean_phash = str(phash_hex or "").strip() or None
    if clean_phash == ZERO_PHASH:
        clean_phash = None

    hard_violations: list[dict[str, str]] = []
    soft_penalties: list[dict[str, str]] = []
    duplicates: list[dict[str, Any]] = []

    # ---- 1. Vault Duplicate / Blacklist / Cross-Site pHash & Peer Anti-Theft Checks (skip on competitor teardown) ----
    if (not is_competitor_teardown) and (clean_md5 or clean_phash):
        max_cross_sim = reg.get_float("phash_cross_site_max_sim", 0.80)
        bl_min_sim = reg.get_float("phash_blacklist_min_sim", 0.85)

        peer_creatives = con.execute(
            """
            SELECT c.global_cr_id, c.site_id, s.site_display_name, c.file_md5, c.image_phash,
                   c.lifecycle_state, c.cohort_mode, c.alpha_score
            FROM creatives_vault c
            LEFT JOIN sites s ON s.site_id = c.site_id
            WHERE c.store_cr_code IS NOT NULL
              AND c.lifecycle_state NOT IN ('DRAFT', 'HARD_BLOCKED', 'ARCHIVED_DUP', 'LEGACY_ARCHIVED')
            """
        ).fetchall()

        vault_hard_added = False
        for pc in peer_creatives:
            row_md5 = str(pc["file_md5"] or "").strip()
            row_ph = str(pc["image_phash"] or "").strip()
            is_exact_md5 = bool(clean_md5 and row_md5 and row_md5 == clean_md5)
            sim = (
                1.0
                if is_exact_md5
                else (
                    phash_similarity(clean_phash, row_ph)
                    if (clean_phash and row_ph and row_ph != ZERO_PHASH)
                    else 0.0
                )
            )
            sim_pct = 100.0 if is_exact_md5 else round(sim * 100.0, 1)
            is_other_site = bool(site_id and pc["site_id"] != site_id)
            is_bl = pc["lifecycle_state"] == "BLACKLISTED" or pc["cohort_mode"] == "legacy_falsified"
            same_site_scoped = bool(site_id and pc["site_id"] == site_id)

            if is_other_site and (is_exact_md5 or sim > max_cross_sim):
                if not vault_hard_added:
                    hard_violations.append(
                        {
                            "code": "CROSS_SITE_PHASH_COLLISION",
                            "match": f"{pc['global_cr_id']} (相似度 {sim_pct}%)",
                            "reason": f"跨站点撞图必改项：与站点 {pc['site_id']} 素材 {pc['global_cr_id']} 画面相似度达 {sim_pct}%（上限 {max_cross_sim*100:.0f}%），严禁多站混用同源图导致关联风险。",
                        }
                    )
                    vault_hard_added = True
                duplicates.append(
                    {
                        "matched_global_cr_id": pc["global_cr_id"],
                        "matched_site_id": pc["site_id"],
                        "matched_site_name": pc["site_display_name"] or pc["site_id"],
                        "matched_lifecycle_state": pc["lifecycle_state"],
                        "similarity_pct": sim_pct,
                        "thumbnail_url": "",
                        "historical_score": float(pc["alpha_score"] or 0.0),
                        "reason_cn": f"与兄弟站点 {pc['site_display_name'] or pc['site_id']} 在投图高度相似，跨站混用有防关联风险",
                    }
                )
            elif is_bl and (is_exact_md5 or sim > bl_min_sim):
                if not vault_hard_added:
                    hard_violations.append(
                        {
                            "code": "BLACKLISTED_WASTE_CREATIVE",
                            "match": f"{pc['global_cr_id']} (相似度 {sim_pct}%)",
                            "reason": f"命中全队已证伪停用废图库 ({pc['global_cr_id']}，相似度 {sim_pct}% > {bl_min_sim*100:.0f}%)，严禁重复空烧历史确认不出单的废图。",
                        }
                    )
                    vault_hard_added = True
                duplicates.append(
                    {
                        "matched_global_cr_id": pc["global_cr_id"],
                        "matched_site_id": pc["site_id"],
                        "matched_site_name": pc["site_display_name"] or pc["site_id"],
                        "matched_lifecycle_state": pc["lifecycle_state"],
                        "similarity_pct": sim_pct,
                        "thumbnail_url": f"/api/media/creative/{pc['global_cr_id']}" if same_site_scoped else "",
                        "historical_score": float(pc["alpha_score"] or 0.0),
                        "reason_cn": "与全局已证伪停用废图高度雷同，请更换全新构图避免重复空烧",
                    }
                )
            elif (not is_other_site) and (is_exact_md5 or sim > bl_min_sim):
                if not vault_hard_added:
                    hard_violations.append(
                        {
                            "code": "DUPLICATE_VAULT_CREATIVE",
                            "match": f"{pc['global_cr_id']} (相似度 {sim_pct}%)",
                            "reason": f"命中资产底库同图防重门禁：与已入库素材 {pc['global_cr_id']} 相似度达 {sim_pct}%（>{bl_min_sim*100:.0f}%），禁止把历史老图或在跑同图重复上传占赛马位。",
                        }
                    )
                    vault_hard_added = True
                duplicates.append(
                    {
                        "matched_global_cr_id": pc["global_cr_id"],
                        "matched_site_id": pc["site_id"],
                        "matched_site_name": pc["site_display_name"] or pc["site_id"],
                        "matched_lifecycle_state": pc["lifecycle_state"],
                        "similarity_pct": sim_pct,
                        "thumbnail_url": f"/api/media/creative/{pc['global_cr_id']}" if same_site_scoped else "",
                        "historical_score": float(pc["alpha_score"] or 0.0),
                        "reason_cn": "与本站历史素材高度重复",
                    }
                )

        duplicates.sort(key=lambda x: -x["similarity_pct"])
        duplicates = duplicates[:4]

        # Unconditional pHash + MD5 anti-theft gate against active `intel_creatives` (> 0.88)
        active_peers = con.execute(
            "SELECT id, page_name, md5, phash FROM intel_creatives WHERE archived = 0"
        ).fetchall()
        for peer_row in active_peers:
            peer_md5 = str(peer_row["md5"] or "").strip()
            peer_ph = str(peer_row["phash"] or "").strip()
            peer_sim = (
                1.0
                if (clean_md5 and peer_md5 and peer_md5 == clean_md5)
                else (
                    phash_similarity(clean_phash, peer_ph)
                    if (clean_phash and peer_ph and peer_ph != ZERO_PHASH)
                    else 0.0
                )
            )
            if peer_sim > 0.88:
                hard_violations.append(
                    {
                        "code": "DIRECT_PEER_IMAGE_THEFT",
                        "match": f"同行原图 #{peer_row['id']} ({peer_row['page_name'] or 'Peer'} · 相似度 {peer_sim*100:.1f}%)",
                        "reason": "防盗图硬拦截：严禁直接上传未重构的外部同行原图占测试槽！请先对照同行长寿图更换台面、视角与本站品牌瓶贴后再上传。",
                    }
                )
                break

    # ---- 2. Bare Syringe / Needle Deterministic Block (skip harmless negations like 'no needles') ----
    for m_needle in SYRINGE_NEEDLE_RE.finditer(text_blob):
        if _is_negated_disclaimer(text_blob, m_needle.start()):
            continue
        item_n = {
            "code": "BANNED_SYRINGE_VISUAL_OR_TEXT",
            "match": m_needle.group(0),
            "reason": "检测到针头/注射器/皮下注射相关高危词，二创或上新请去掉，改用纯西林瓶展示。",
        }
        if is_competitor_teardown:
            soft_penalties.append(item_n)
        else:
            hard_violations.append(item_n)
        break

    site = reg.get_site(site_id) if site_id else None
    cur_brand = str((site or {}).get("current_brand_name") or "").strip()
    seen_brand_blocks: set[str] = set()

    # ---- 3. Dynamic Compliance & Deprecated/Peer Brand Lexicon ----
    lexicon = reg.list_lexicon(site_id=site_id, active_only=True)
    for entry in lexicon:
        etype = entry["entry_type"]
        pat = entry["pattern_text"]
        sev = entry["severity"]
        target_haystack = page_txt if etype == "BAD_PAGE_REGEX" else text_blob
        if not target_haystack:
            continue
        try:
            matches = list(re.finditer(pat, target_haystack, re.IGNORECASE))
        except re.error:
            matches = list(re.finditer(re.escape(pat), target_haystack, re.IGNORECASE))
        m = next((mx for mx in matches if not _is_negated_disclaimer(target_haystack, mx.start())), None)
        if m:
            matched_low = m.group(0).strip().lower()
            if etype == "DEPRECATED_BRAND_WORD":
                if cur_brand and matched_low == cur_brand.lower():
                    continue
                seen_brand_blocks.add(matched_low)
            item = {
                "code": etype,
                "match": m.group(0),
                "reason": entry.get("reason_note") or f"命中合规词库规则 [{etype}]",
            }
            if sev == "HARD_BLOCK" and not is_competitor_teardown:
                hard_violations.append(item)
            else:
                soft_penalties.append(item)

    # ---- 4. Sibling-Site Brand Leak & Active Promo Integrity (when `site_id` is provided) ----
    if site:
        exclusive_on = bool(int(site.get("enforce_exclusive_brand") or 0))
        # If this site switched to its own dedicated Blue-V brand (not VialCove) with `enforce_exclusive_brand=1`,
        # catch accidental leftover shared `VialCove` text/OCR on this site's creatives!
        if (
            exclusive_on
            and cur_brand
            and cur_brand.lower() != "vialcove"
            and "vialcove" not in seen_brand_blocks
            and re.search(r"\bvialcove\b", text_blob, re.I)
        ):
            seen_brand_blocks.add("vialcove")
            hard_violations.append(
                {
                    "code": "BRAND_MISMATCH",
                    "match": "VialCove",
                    "reason": f"独立蓝V品牌隔离必改项：本站已切换为专属蓝V品牌 '{cur_brand}'，禁止继续混用共牌期旧名 'VialCove'，请更换为 '{cur_brand}' 瓶贴/Logo。",
                }
            )
        for other_site in reg.list_sites(active_only=True):
            if other_site["site_id"] != site_id and other_site["current_brand_name"]:
                obrand = other_site["current_brand_name"].strip()
                obrand_low = obrand.lower()
                if obrand_low == cur_brand.lower() or obrand_low in ("pendingbrand", "vialcove") or obrand_low in seen_brand_blocks:
                    continue
                if len(obrand) >= 4 and re.search(re.escape(obrand), text_blob, re.I):
                    seen_brand_blocks.add(obrand_low)
                    hard_violations.append(
                        {
                            "code": "CROSS_SITE_BRAND_LEAK",
                            "match": obrand,
                            "reason": f"跨站串牌必改项：文案或图片出现了兄弟站点 {other_site['site_id']} 的专属品牌词 '{obrand}'（本站对客品牌为 '{cur_brand}'）。",
                        }
                    )

        promos = site.get("active_promos") or {}
        max_pct_allowed = float(promos.get("max_equiv_discount_pct") or 15.0)
        allow_free_samples = bool(promos.get("allow_free_samples", False))
        for m_pct in PCT_OFF_RE.finditer(text_blob):
            claimed_pct = float(m_pct.group(1))
            if claimed_pct > max_pct_allowed:
                hard_violations.append(
                    {
                        "code": "FAKE_DISCOUNT_OVERCLAIM",
                        "match": m_pct.group(0),
                        "reason": f"虚假折扣必改项：宣称 '{m_pct.group(0)}' 超出本站当前真实最高折算力度 ({max_pct_allowed:g}% OFF)。",
                    }
                )
        if not allow_free_samples and re.search(r"\bfree\s+samples?\b", text_blob, re.I):
            hard_violations.append(
                {
                    "code": "FAKE_FREE_SAMPLE_CLAIM",
                    "match": "FREE SAMPLES",
                    "reason": "本站当前未开启免费小样活动，禁止写 'FREE SAMPLES' 招来低意向白嫖流量。",
                }
            )

    # ---- 5. SKU Code Spelling Typo & Mg Specification Consistency ----
    sku_map = {
        r["sku_code"].upper(): dict(r)
        for r in con.execute("SELECT sku_code, spec_label, retail_price_usd FROM sku_catalog_margins").fetchall()
    }
    for bad_sku, right_sku in KNOWN_SKU_TYPOS.items():
        if re.search(rf"\b{bad_sku}\b", text_blob, re.I):
            hard_violations.append(
                {
                    "code": "SKU_SPELLING_TYPO",
                    "match": bad_sku,
                    "reason": f"瓶贴/文案商品代号拼写错误：检测到 '{bad_sku}'（正确应为 '{right_sku}'）。",
                }
            )

    detected_skus = sorted(
        {m.group(1).upper() for m in SKU_TOKEN_RE.finditer(text_blob) if m.group(1).upper() in sku_map}
    )
    for sk in detected_skus:
        spec_lbl = str(sku_map[sk].get("spec_label") or "")
        expected_mg = re.match(r"(\d+)\s*mg", spec_lbl, re.I)
        if expected_mg:
            mg_val = expected_mg.group(1)
            wrong_mg = re.search(rf"\b{sk}\s*[-:]?\s*(\d+)\s*mg\b", text_blob, re.I)
            if wrong_mg and wrong_mg.group(1) != mg_val:
                hard_violations.append(
                    {
                        "code": "SKU_MG_MISMATCH",
                        "match": wrong_mg.group(0),
                        "reason": f"规格毫克数不符：{sk} 标准规格为 {spec_lbl}，文案误写为 {wrong_mg.group(1)}mg。",
                    }
                )

    # ---- 6. V4 Round-2 §2.7 Dual-Prohibition Checks (Site Domains/URLs + Installment/BNPL Terms) ----
    if text_blob:
        all_site_domains = collect_all_site_domains(reg)
        domain_match_val = ""
        for dom in all_site_domains:
            m_sd = re.search(re.escape(dom), text_blob, re.IGNORECASE)
            if m_sd and not _is_negated_disclaimer(text_blob, m_sd.start()):
                domain_match_val = m_sd.group(0)
                break
        if not domain_match_val:
            for m_url in URL_OR_DOMAIN_RE.finditer(text_blob):
                if not _is_negated_disclaimer(text_blob, m_url.start()):
                    domain_match_val = m_url.group(0)
                    break
        if domain_match_val:
            item_dom = {
                "code": "BANNED_DOMAIN_OR_URL_IN_COPY",
                "match": domain_match_val,
                "reason": "【文案禁令】所有广告文案（主文案/标题/副标题）严禁出现任何站点域名或网址（请改用引导点击广告下方按钮，如 Tap 'Shop Now' below）。",
            }
            if is_competitor_teardown:
                soft_penalties.append(item_dom)
            else:
                hard_violations.append(item_dom)

        already_has_pay_block = any(
            v.get("code") in ("BANNED_FAKE_PAYMENT_CLAIM", "BANNED_INSTALLMENT_PAYMENT_TERM")
            for v in (hard_violations + soft_penalties)
        )
        if not already_has_pay_block:
            for m_bnpl in INSTALLMENT_BNPL_RE.finditer(text_blob):
                if _is_negated_disclaimer(text_blob, m_bnpl.start()):
                    continue
                item_bnpl = {
                    "code": "BANNED_FAKE_PAYMENT_CLAIM",
                    "match": m_bnpl.group(0),
                    "reason": "【无分期付款铁律】我方独立站无分期/先买后付通道，所有文案严禁出现 Klarna / Afterpay / Affirm / Pay in 4 / installment / 分期付款 等词汇。",
                }
                if is_competitor_teardown:
                    soft_penalties.append(item_bnpl)
                else:
                    hard_violations.append(item_bnpl)
                break

    return {
        "hard_violations": hard_violations,
        "soft_penalties": soft_penalties,
        "duplicates": duplicates,
        "detected_skus": detected_skus,
    }
