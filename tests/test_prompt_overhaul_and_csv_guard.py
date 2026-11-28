"""Regression tests for Phase 0 + Phase 1 AI Prompt Overhaul, Review Hub dedup, and CSV cross-account lock."""
from __future__ import annotations

import pytest

from app.ai.battle_planner import CHIEF_STRATEGIST_SYSTEM_PROMPT
from app.ai.copy_diversifier import build_lightweight_opener_fingerprint_block
from app.ai.memory_vault import build_personal_memory_prompt_block, upsert_personal_memory
from app.ai.prompt_guardrails import (
    CANONICAL_LAYOUT_TYPE_ENUM_CN,
    CANONICAL_TARGET_TIER_ENUM_CN,
    GUARD_EPISTEMIC_HONESTY_CN,
    GUARD_OPERABILITY_AND_48H_CN,
    GUARD_PEPTIDE_AD_COMPLIANCE_CN,
    GUARD_PLAIN_CHINESE_CN,
    build_role_finance_guard,
)
from app.ai.review_hub import (
    _assemble_mounted_context,
    _build_strategist_prompts,
    _default_follow_up_questions,
    _render_clean_chinese_executive_brief,
)
from fastapi.testclient import TestClient

from app.config.dynamic_registry import DynamicRegistry
from app.db.schema import connect_db
from app.ingestors.fb_csv_parser import TableParseError, ingest_meta_csv_bytes
from app.main import create_app


def _make_seeded_db(tmp_path, monkeypatch):
    db_path = tmp_path / "data" / "test_overhaul.sqlite"
    monkeypatch.setenv("ADBRAIN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ADBRAIN_DB_PATH", str(db_path))
    monkeypatch.setenv("ADBRAIN_UPLOADS_DIR", str(tmp_path / "data" / "uploads"))
    monkeypatch.setenv("ADBRAIN_SCRAPERS_CONFIG", str(tmp_path / "config" / "scrapers.local.json"))
    monkeypatch.setenv("STORE_LINK_API_MODE", "mock")
    monkeypatch.setenv("SEED_DEMO_RECORDS", "0")
    app = create_app(tmp_path)
    with TestClient(app):
        pass
    return connect_db(db_path)


def test_1_prompt_guardrails_role_separation_and_compliance_accuracy():
    admin_fin = build_role_finance_guard("ADMIN")
    buyer_fin = build_role_finance_guard("BUYER")
    assert "POAS" in admin_fin and "拿货成本" in admin_fin
    assert "严禁在任何文字或表格中提及工厂进货成本" in buyer_fin
    assert "严禁出现「保本线" in buyer_fin

    assert "2.2 倍" in GUARD_OPERABILITY_AND_48H_CN and "48 小时" in GUARD_OPERABILITY_AND_48H_CN
    assert "HPLC >=99% Batch COA Verified" in GUARD_PEPTIDE_AD_COMPLIANCE_CN
    assert "10-Vial Lyophilized Kits" in GUARD_PEPTIDE_AD_COMPLIANCE_CN
    assert "不提供任何分期付款" in GUARD_PEPTIDE_AD_COMPLIANCE_CN
    assert "仅统计独立站首单实付（不含老客/私域回购）" in GUARD_EPISTEMIC_HONESTY_CN
    assert "ABO" in GUARD_PLAIN_CHINESE_CN and "CBO" in GUARD_PLAIN_CHINESE_CN
    assert "ABO" in CHIEF_STRATEGIST_SYSTEM_PROMPT
    assert CANONICAL_TARGET_TIER_ENUM_CN and CANONICAL_LAYOUT_TYPE_ENUM_CN


def test_2_review_hub_multiday_ad_dedup_no_ghost_sites_and_first_order_benchmarks(tmp_path, monkeypatch):
    con = _make_seeded_db(tmp_path, monkeypatch)
    try:
        reg = DynamicRegistry(con)
        # Ensure s0010 has 1 active account and 1 creative C0004
        con.execute(
            """
            INSERT OR REPLACE INTO ad_accounts_ledger (
                ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate, account_timezone, account_status, updated_at
            ) VALUES ('29215217651474027', 's0010', 'HS_TEST', 'MG', 0.05, 'America/Los_Angeles', 'ACTIVE', '2026-11-28T00:00:00Z')
            """
        )
        con.execute(
            """
            INSERT OR REPLACE INTO creatives_vault (
                global_cr_id, site_id, store_cr_code, file_path, file_md5, image_phash, hook_tag, format_tag,
                selling_point_tag, lang_tag, landing_type, landing_value, primary_text, headline_text, description_text, post_format, created_at
            ) VALUES (
                's0010_C0004', 's0010', 'C0004', 'uploads/c0004.png', 'md5_c0004', '0123456789abcdef', '质量', '单图',
                '纯度', '英文', 'CATEGORY', 'bestselling', 'HPLC >=99% COA 10-Vial Kits', 'Batch Verified', 'Direct Online', 'SINGLE_IMAGE', '2026-11-24T00:00:00Z'
            )
            """
        )
        # Ingest 3 separate daily CSV rows for the EXACT same Ad ID across 3 days (tests real end-to-end pipeline!)
        csv_3d = (
            "Reporting starts,Reporting ends,Campaign ID,Campaign name,Ad set name,Ad ID,Ad name,Country,Amount spent (USD),Impressions,Outbound clicks,Adds to cart,Checkouts initiated,Adds of payment info,Purchases,Frequency\n"
            "2026-11-25,2026-11-25,120256561976470285,MG_US_ABO_Test,MG_US_ABO_C0004_1125,120256561976490285,MG_US_ABO_C0004_SingleMedia_1125,US,20.00,200,10,4,1,1,0,1.12\n"
            "2026-11-26,2026-11-26,120256561976470285,MG_US_ABO_Test,MG_US_ABO_C0004_1125,120256561976490285,MG_US_ABO_C0004_SingleMedia_1125,US,30.00,200,10,4,1,1,0,1.14\n"
            "2026-11-27,2026-11-27,120256561976470285,MG_US_ABO_Test,MG_US_ABO_C0004_1125,120256561976490285,MG_US_ABO_C0004_SingleMedia_1125,US,33.85,200,10,4,1,1,0,1.15\n"
        ).encode("utf-8")
        ing = ingest_meta_csv_bytes(
            con,
            csv_3d,
            site_id="s0010",
            ad_account_id="29215217651474027",
            filename="mg_3d.csv",
        )
        assert ing["inserted_rows"] == 3
        buyer_row = con.execute("SELECT user_id FROM users_and_buyers WHERE role='BUYER' LIMIT 1").fetchone()
        buyer_uid = buyer_row["user_id"] if buyer_row else None
        ch_row = con.execute("SELECT channel_code FROM payment_channels LIMIT 1").fetchone()
        ch_code = ch_row["channel_code"] if ch_row else None
        # Insert 1 genuine paid first order for s0010_C0004
        con.execute(
            """
            INSERT INTO unified_orders (
                order_id, order_source, site_id, user_id_at_time, attributed_cr_id, attributed_ad_id,
                attribution_method, attribution_mode, customer_hash, country_code, is_internal_test,
                payment_status, payment_channel, items_json, subtotal_usd, shipping_paid_usd,
                gross_paid_usd, snapshot_fx_rate, cogs_100box_usd, shipping_cost_usd,
                acct_net_profit_usd, cash_net_profit_usd, settlement_date_pt, created_at_gmt
            ) VALUES (
                'ord_test_1', 'STORE', 's0010', ?, 's0010_C0004', '120256561976490285',
                'CR_CODE', 'BOUND_VERIFIED', 'cust_hash_test_1', 'US', 0,
                'PAID', ?, '[{"sku":"RT10","qty":1}]', 300.0, 15.0,
                315.0, 7.2, 110.0, 18.0, 150.0, 118.0, '2026-11-26', '2026-11-26T20:00:00Z'
            )
            """,
            (buyer_uid, ch_code),
        )
        con.commit()

        mg_user = {"user_id": buyer_uid or "u_mg", "role": "BUYER", "allowed_site_ids": ["s0010"]}
        mctx = _assemble_mounted_context(reg, user_ctx=mg_user, site_ids=["s0010"], days=7)
        c4_rows = [a for a in mctx["cited_ads"] if a["ad_name"] == "MG_US_ABO_C0004_SingleMedia_1125"]
        assert len(c4_rows) == 1, f"Expected 1 deduplicated row across 3 days, got {len(c4_rows)}"
        assert round(c4_rows[0]["spend_usd"], 2) == 83.85
        assert c4_rows[0]["effective_purchases"] == 1

        # Verify BUYER brief has no 保本/盈亏平衡, has first-order benchmarks, and static-image label
        brief_buyer = _render_clean_chinese_executive_brief(mctx, "BUYER")
        assert "保本" not in brief_buyer and "盈亏平衡" not in brief_buyer
        assert "8%~12%" not in brief_buyer and "70%~80%" not in brief_buyer
        assert ">=4.5%" in brief_buyer and "40%~60%" in brief_buyer and "仅计首单" in brief_buyer
        assert "形式:静态图" in brief_buyer

        # Verify follow-ups have ZERO hardcoded ghost sites
        for r in ("ADMIN", "BUYER"):
            for pk in ("us_high_cpm_diagnosis", "cross_site_roi_audit", None):
                fups = _default_follow_up_questions(r, pk, "CPM", mctx)
                joined = " ".join(fups)
                assert "老宅站" not in joined
                assert "光辉站 C0005" not in joined

        # Verify ADMIN vs BUYER prompt financial guardrails
        sys_admin, _ = _build_strategist_prompts(
            role="ADMIN", personal_mem_block="", domain_rule_block="", mounted_ctx=mctx, question="复盘", preset_key=None
        )
        sys_buyer, _ = _build_strategist_prompts(
            role="BUYER", personal_mem_block="", domain_rule_block="", mounted_ctx=mctx, question="复盘", preset_key=None
        )
        sys_deep, _ = _build_strategist_prompts(
            role="ADMIN", personal_mem_block="", domain_rule_block="", mounted_ctx=mctx, question="全盘诊断", preset_key="full_funnel_9sec_diagnosis"
        )
        assert "主管全局财务视野" in sys_admin
        assert "投手财务脱敏红线" in sys_buyer
        assert "账户健康度" not in sys_admin and "1%-3%" not in sys_admin
        assert "8%~12%" not in sys_admin and "70%~80%" not in sys_admin
        assert "4 段极速实战顾问" in sys_admin and "九段" not in sys_admin
        assert "5 段全盘穿透实战战报" in sys_deep and "仅计首单不含回购" in sys_deep
    finally:
        con.close()


def test_3_personal_memory_filters_stale_auto_sql_shaming(tmp_path, monkeypatch):
    con = _make_seeded_db(tmp_path, monkeypatch)
    try:
        upsert_personal_memory(
            con,
            user_id="u_mg",
            memory_slot="HABIT_PITFALL",
            title_cn="近7天待办落实率偏低",
            content_cn="近7天日报待办落实率 0.0%，请按时勾选。",
            source_type="AUTO_SQL",
        )
        upsert_personal_memory(
            con,
            user_id="u_mg",
            memory_slot="STRENGTH_ZONE",
            title_cn="彩盖10支盒实拍强项",
            content_cn="美区西林瓶与COA检测实拍点击率稳定高于4%。",
            source_type="MANUAL",
        )
        blk, _ = build_personal_memory_prompt_block(con, "u_mg", limit=8)
        assert "待办落实率 0.0%" not in blk
        assert "彩盖10支盒实拍强项" in blk
        fp_blk = build_lightweight_opener_fingerprint_block(con, "s0010")
        assert len(fp_blk) <= 450
    finally:
        con.close()


def test_4_fb_csv_parser_blocks_cross_account_and_cross_site_ad_id_collision(tmp_path, monkeypatch):
    con = _make_seeded_db(tmp_path, monkeypatch)
    try:
        reg = DynamicRegistry(con)
        # Register 2 active accounts on s0008 and 1 active account on s0010
        for acc, sid in (("1716222130226813", "s0008"), ("2023807204960477", "s0008"), ("29215217651474027", "s0010")):
            con.execute(
                """
                INSERT OR REPLACE INTO ad_accounts_ledger (
                    ad_account_id, site_id, vendor_code, owner_entity_name, topup_fee_rate, account_timezone, account_status, updated_at
                ) VALUES (?, ?, 'HS_TEST', 'T', 0.05, 'America/Los_Angeles', 'ACTIVE', '2026-11-28T00:00:00Z')
                """,
                (acc, sid),
            )
        con.commit()

        csv_bytes = (
            "Reporting starts,Reporting ends,Campaign ID,Campaign name,Ad set name,Ad ID,Ad name,Country,Amount spent (USD),Impressions,Outbound clicks,Adds to cart,Purchases\n"
            "2026-11-26,2026-11-26,120299990000111111,GH_US_ABO_Test,GH_US_ABO_C0001,120299990000222222,GH_US_ABO_C0001_SingleMedia_1126,US,25.50,400,14,3,0\n"
        ).encode("utf-8")

        # 1) Legitimate upload to s0008 / 1716222130226813 succeeds
        res_ok = ingest_meta_csv_bytes(
            con,
            csv_bytes,
            site_id="s0008",
            ad_account_id="1716222130226813",
            filename="gh_1126.csv",
        )
        assert res_ok["inserted_rows"] == 1

        # 2) Wrong dropdown on SAME site (2023807204960477) MUST hard-block and rollback
        with pytest.raises(TableParseError) as exc_same:
            ingest_meta_csv_bytes(
                con,
                csv_bytes,
                site_id="s0008",
                ad_account_id="2023807204960477",
                filename="gh_1126_wrong_acc.csv",
            )
        assert "防串户拦截" in str(exc_same.value)
        assert con.execute("SELECT COUNT(*) FROM ad_insights_snapshots WHERE ad_account_id = '2023807204960477'").fetchone()[0] == 0

        # 3) Wrong site upload (s0010 / 29215217651474027) MUST hard-block and rollback
        with pytest.raises(TableParseError) as exc_cross:
            ingest_meta_csv_bytes(
                con,
                csv_bytes,
                site_id="s0010",
                ad_account_id="29215217651474027",
                filename="gh_1126_wrong_site.csv",
            )
        assert "防串户拦截" in str(exc_cross.value)
        assert con.execute("SELECT COUNT(*) FROM ad_insights_snapshots WHERE site_id = 's0010'").fetchone()[0] == 0

        # 4) Re-uploading next day to legitimate owning account 1716222130226813 succeeds cleanly
        csv_day2 = csv_bytes.replace(b"2026-11-26", b"2026-11-27").replace(b"25.50", b"31.00")
        res_day2 = ingest_meta_csv_bytes(
            con,
            csv_day2,
            site_id="s0008",
            ad_account_id="1716222130226813",
            filename="gh_1127.csv",
        )
        assert res_day2["inserted_rows"] == 1
    finally:
        con.close()
