"""Peptides Ad Brain V2.1 — Full acceptance test suite covering:
1. Dynamic 1..N sites & 1..M buyers (6th site / 6th buyer and beyond, no hardcoded 5 limit)
2. Strict cross-site 403 RBAC isolation (`--auth` mode: admin vs b1..bM)
3. Hard budget locks: `sum(proposed) <= site_cap` across multi-campaign sites & single-step raise `<= +20%`
4. Cross-site `pHash > 85%` anti-association block (even when MD5 differs)
5. Leetspeak variants (`S3maglutide`) & zero-restart hot-reload of `compliance_rules.json`
6. T+3 delayed B2B (`$600+`) attribution backfill without spend double-counting
7. 3rd/4th-party checkout `Pending` meltdown Circuit Breaker freezing `pause`/`cut` into `hold`
8. Pure offline Chinese Meta CSV parsing, POAS (`7.5%+10%+2.5%`) accounting, US/PR split & zero Meta API guarantee
"""
from __future__ import annotations

import json
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, PngImagePlugin

import helpers
from adlab import analyze, compliance_gate, config, creative, db, i18n, ingest, metrics, portal

REPO_ROOT = Path(__file__).resolve().parent.parent


class AuthClient:
    """HTTP client with cookie jar for testing `--auth` RBAC sessions."""

    def __init__(self, base: str):
        self.base = base
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, path: str, body=None, headers: dict | None = None) -> tuple[int, str]:
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode("utf-8"))
        req_headers = {"Origin": self.base, **(headers or {})}
        req = urllib.request.Request(
            self.base + path,
            data=data,
            headers=req_headers,
            method="POST" if data is not None else "GET",
        )
        try:
            with self.opener.open(req, timeout=10) as resp:
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", "replace")


def _make_seeded_test_workspace() -> tuple[tempfile.TemporaryDirectory, config.Config]:
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    shutil.copytree(REPO_ROOT / "config", root / "config")
    cfg = config.load(root)
    for b in cfg.buyers:
        (cfg.inbox / b.id).mkdir(parents=True, exist_ok=True)
        (cfg.creatives / b.id).mkdir(parents=True, exist_ok=True)
    con = db.connect(cfg.db_path)
    con.close()
    return tmp, cfg


def _draw_test_vial_png(path: Path, seed_offset: int = 0, text_meta: str = "") -> None:
    img = Image.new("RGB", (480, 480), (20, 38, 68))
    d = ImageDraw.Draw(img)
    d.rectangle([40 + seed_offset, 50, 240 + seed_offset, 420], fill=(236, 242, 250))
    d.ellipse([230, 110 + seed_offset, 430, 330 + seed_offset], fill=(46, 134, 168))
    d.rectangle([80, 180, 210, 260], fill=(28, 86, 132))
    info = PngImagePlugin.PngInfo()
    if text_meta:
        info.add_text("Description", text_meta)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG", pnginfo=info)


class PeptidesAdBrainV21Acceptance(unittest.TestCase):
    def test_1_dynamic_6th_site_and_6th_buyer_no_hardcoded_5_limit(self):
        """Super admin can dynamically add 6th and 7th sites/buyers (`b6`, `b7`), and `b6` can immediately log in."""
        tmp, cfg = _make_seeded_test_workspace()
        handler, _ = portal.make_handler(cfg, auth=True)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            admin = AuthClient(base)
            st, body = admin.call("/api/login", {"username": "admin", "password": "peptides888"})
            self.assertEqual(st, 200, body)
            self.assertEqual(len(json.loads(admin.call("/api/data")[1])["sites"]), 5)

            # Add 6th site + buyer (`b6`)
            st6, body6 = admin.call("/api/site", {"name": "老周", "site": "peptides-eastcoast.com", "experience": "senior"})
            self.assertEqual((st6, json.loads(body6)), (200, {"ok": True, "id": "b6"}))

            # Add 7th site + buyer (`b7`)
            st7, body7 = admin.call("/api/site", {"name": "阿琳", "site": "pr-lyoclinic.com", "experience": "intermediate"})
            self.assertEqual((st7, json.loads(body7)), (200, {"ok": True, "id": "b7"}))

            all_sites = [s["buyer"]["id"] for s in json.loads(admin.call("/api/data")[1])["sites"]]
            self.assertEqual(all_sites, ["b1", "b2", "b3", "b4", "b5", "b6", "b7"])

            # Verify 6th buyer `b6` can immediately authenticate and sees ONLY `b6`
            b6_client = AuthClient(base)
            st_login, _ = b6_client.call("/api/login", {"username": "b6", "password": "buyer123"})
            self.assertEqual(st_login, 200)
            b6_data = json.loads(b6_client.call("/api/data")[1])
            self.assertEqual(b6_data["role"], "buyer")
            self.assertEqual([s["buyer"]["id"] for s in b6_data["sites"]], ["b6"])
        finally:
            httpd.shutdown()
            httpd.server_close()
            tmp.cleanup()

    def test_2_cross_site_rbac_403_isolation(self):
        """Buyer `b1` gets strict HTTP 403 when attempting to view or mutate `b2` or owner endpoints."""
        tmp, cfg = _make_seeded_test_workspace()
        con = db.connect(cfg.db_path)
        cur = con.execute(
            "INSERT INTO recommendations (buyer_id, date, rule_id, level, entity_id, action, title) "
            "VALUES ('b2', '2026-11-17', 'B3', 'adset', 's2', 'pause', 'Pause loser')"
        )
        b2_rec_id = cur.lastrowid
        con.commit()
        con.close()

        handler, _ = portal.make_handler(cfg, auth=True)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            anon = AuthClient(base)
            self.assertEqual(anon.call("/api/data")[0], 401)

            b1 = AuthClient(base)
            self.assertEqual(b1.call("/api/login", {"username": "b1", "password": "wrong"})[0], 401)
            self.assertEqual(b1.call("/api/login", {"username": "b1", "password": "buyer123"})[0], 200)

            # Allowed on own site b1
            own = json.loads(b1.call("/api/data")[1])
            self.assertEqual([s["buyer"]["id"] for s in own["sites"]], ["b1"])
            self.assertEqual(b1.call("/api/note", {"buyer": "b1", "text": "b1 normal log"})[0], 200)
            self.assertEqual(b1.call("/doc/b1")[0], 200)

            # Strictly 403 Forbidden on cross-site (`b2`) or owner resources
            self.assertEqual(b1.call("/api/data?buyer=b2")[0], 403)
            self.assertEqual(b1.call("/doc/b2")[0], 403)
            self.assertEqual(b1.call("/doc/team")[0], 403)
            self.assertEqual(b1.call("/upload?buyer=b2&name=export.csv", b"a,b\n1,2\n")[0], 403)
            self.assertEqual(b1.call("/api/note", {"buyer": "b2", "text": "intrude"})[0], 403)
            self.assertEqual(b1.call("/api/rec", {"id": b2_rec_id, "status": "done"})[0], 403)
            self.assertEqual(b1.call("/api/site", {"name": "New", "site": "extra.example"})[0], 403)
        finally:
            httpd.shutdown()
            httpd.server_close()
            tmp.cleanup()

    def test_3_site_cap_hard_lock_and_20pct_single_step_scaling_lock(self):
        """Across multiple winning campaigns, `sum(proposed) <= site_cap` AND every raise step is `<= +20%`."""
        tmp, cfg, con = helpers.workspace(
            buyers=("b1",),
            caps={("b1", "*"): 600.0, ("b1", "__SITE__"): 750.0},
            margin=0.65,
        )
        try:
            rows = []
            woo_rows = []
            oid = 1000
            for d in range(1, 15):
                day = f"2026-11-{d:02d}"
                for cid, cname, sid, aid in (
                    ("333000000000000001", "Camp_US_RT10", "222000000000000001", "111000000000000001"),
                    ("333000000000000002", "Camp_PR_TZ15", "222000000000000002", "111000000000000002"),
                ):
                    rows.append(
                        helpers.meta_row(
                            day, ad=aid, adset=sid, camp=cid, spend=420.0, impressions=16000, clicks=320,
                            lpv=280, vc=250, atc=45, ic=26, purchases=12, value=3120.0, budget="420",
                            ad_name="C101_IMG_coa-verified_h1_v1", adset_name=f"Set_{cname}", camp_name=cname,
                        )
                    )
                    for _ in range(12):
                        oid += 1
                        woo_rows.append([oid, f"{day} 12:00:00", "wc-completed", "260.00", "facebook", "paid", cid, sid, aid])

            helpers.write_csv(cfg.inbox / "b1" / "meta.csv", helpers.META_COLS, rows)
            helpers.write_csv(
                cfg.inbox / "b1" / "woo.csv",
                ["Order ID", "Order Date", "Order Status", "Order Total", "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"],
                woo_rows,
            )
            ingest.ingest_inbox(cfg, con, ["b1"])
            res = analyze.run_buyer(cfg, con, cfg.buyer("b1"), "2026-11-14")
            self.assertLessEqual(res["plan"]["totals"]["proposed"], 750.0 + 1e-6)
            self.assertEqual(res["plan"]["totals"]["site_cap"], 750.0)

            with (cfg.root / "config" / "budgets.csv").open("a", encoding="utf-8") as fh:
                fh.write("b1,__SITE__,1200,2026-11-01,expanded site cap\n")
            cfg2 = config.load(cfg.root)
            res2 = analyze.run_buyer(cfg2, con, cfg2.buyer("b1"), "2026-11-14")
            raises = [r for r in res2["recs"] if r["rule"] == "B1"]
            self.assertTrue(raises, "Profitable ad sets should receive a B1 scale recommendation when inside site_cap")
            for r in raises:
                self.assertLessEqual(r["proposed_budget"], r["current_budget"] * 1.20 + 1e-6)
            self.assertLessEqual(res2["plan"]["totals"]["proposed"], 1200.0 + 1e-6)
        finally:
            con.close()
            tmp.cleanup()

    def test_4_cross_site_phash_above_85pct_anti_association_block(self):
        """Uploading a visually similar creative (`pHash > 85%`, different MD5) to another site triggers red block."""
        tmp, cfg = _make_seeded_test_workspace()
        con = db.connect(cfg.db_path)
        try:
            orig = cfg.inbox / "b1" / "C701_IMG_coa-verified_v1.png"
            _draw_test_vial_png(orig, seed_offset=0)
            r1 = ingest.ingest_file(cfg, con, cfg.buyer("b1"), orig)
            self.assertEqual(r1.status, "ok", r1.message)

            stored_b1 = next((cfg.creatives / "b1").glob("C701*"))
            clone = cfg.inbox / "b2" / "C801_IMG_reused_template_v1.png"
            with Image.open(stored_b1) as im:
                tweaked = ImageEnhance.Brightness(im.convert("RGB")).enhance(1.07)
                info = PngImagePlugin.PngInfo()
                info.add_text("Comment", "Different binary hash for b2")
                tweaked.save(clone, format="PNG", pnginfo=info)

            md5_a, ph_a = compliance_gate.compute_md5_and_phash(stored_b1)
            md5_b, ph_b = compliance_gate.compute_md5_and_phash(clone)
            self.assertNotEqual(md5_a, md5_b)
            self.assertGreater(compliance_gate.phash_similarity(ph_a, ph_b), 0.85)

            r2 = ingest.ingest_file(cfg, con, cfg.buyer("b2"), clone)
            self.assertEqual(r2.status, "error")
            self.assertIn("触发跨站防关联红线", r2.message)
            self.assertTrue((cfg.inbox / "b2" / "_rejected" / clone.name).exists())
        finally:
            con.close()
            tmp.cleanup()

    def test_5_semaglutide_variant_and_hot_reload_compliance_gate(self):
        """Leetspeak variants + prohibited claims are blocked AND `compliance_rules.json` hot-reloads without restart."""
        tmp, cfg = _make_seeded_test_workspace()
        con = db.connect(cfg.db_path)
        try:
            bad_img = cfg.inbox / "b1" / "C702_IMG_bad_vial.png"
            _draw_test_vial_png(bad_img, seed_offset=40, text_meta="S3maglutide 10mg Weight Loss Rx Only")
            res_bad = ingest.ingest_file(cfg, con, cfg.buyer("b1"), bad_img)
            self.assertEqual(res_bad.status, "error")
            self.assertIn("防炸 BM 安检门红灯拦截", res_bad.message)

            # Hot-reload verification: append a new prohibited code to compliance_rules.json WITHOUT reloading `cfg`
            novel_term = "NOVELCODE99X"
            self.assertEqual(compliance_gate.scan_text_violations(cfg.root, f"Lab kit {novel_term} in stock"), [])

            rules_path = cfg.root / "config" / "compliance_rules.json"
            data = json.loads(rules_path.read_text(encoding="utf-8"))
            data["category_1_fatal_peptide_drugs"]["terms"].append(novel_term)
            rules_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

            hits = compliance_gate.scan_text_violations(cfg.root, f"Lab kit {novel_term} in stock")
            self.assertTrue(hits, "Expected hot-reloaded compliance_rules.json to catch NOVELCODE99X immediately")

            hot_img = cfg.inbox / "b1" / "C703_IMG_hot_reload.png"
            _draw_test_vial_png(hot_img, seed_offset=85, text_meta=f"Batch {novel_term} COA")
            res_hot = ingest.ingest_file(cfg, con, cfg.buyer("b1"), hot_img)
            self.assertEqual(res_hot.status, "error")
            self.assertIn(novel_term, res_hot.message)
        finally:
            con.close()
            tmp.cleanup()

    def test_6_t_plus_3_delayed_b2b_large_order_backfill(self):
        """T+3 rolling export backfills a late `$960` B2B order onto Day T without double-counting spend."""
        tmp, cfg = _make_seeded_test_workspace()
        con = db.connect(cfg.db_path)
        try:
            day_t = "2026-11-14"
            helpers.write_csv(
                cfg.inbox / "b1" / "01_day_t.csv",
                helpers.META_COLS,
                [helpers.meta_row(day_t, spend=140.0, clicks=95, lpv=82, atc=12, ic=6, purchases=0, value=0.0, budget="140")],
            )
            ingest.ingest_inbox(cfg, con, ["b1"])
            before = metrics.account(con, "b1", day_t, day_t)
            self.assertEqual((before.spend, before.purchases, before.purchase_value), (140.0, 0.0, 0.0))

            rolling_rows = [
                helpers.meta_row(day_t, spend=140.0, clicks=95, lpv=82, atc=12, ic=6, purchases=1, value=960.0, budget="140"),
                helpers.meta_row("2026-11-15", spend=140.0, clicks=90, lpv=78, atc=10, ic=5, purchases=1, value=320.0, budget="140"),
                helpers.meta_row("2026-11-16", spend=140.0, clicks=92, lpv=80, atc=11, ic=5, purchases=1, value=320.0, budget="140"),
                helpers.meta_row("2026-11-17", spend=140.0, clicks=96, lpv=84, atc=13, ic=6, purchases=1, value=640.0, budget="140"),
            ]
            helpers.write_csv(cfg.inbox / "b1" / "02_rolling_t_plus_3.csv", helpers.META_COLS, rolling_rows)
            helpers.write_csv(
                cfg.inbox / "b1" / "03_woo_t_plus_3.csv",
                ["Order ID", "Order Date", "Order Status", "Order Total", "Billing Country", "SKU", "Item Name", "Quantity",
                 "Customer Note", "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"],
                [
                    ["88001", f"{day_t} 16:40:00", "wc-completed", "960.00", "PR", "RT-10-KIT",
                     "Retatrutide 10mg × 10 Vials Kit", "3", "WhatsApp B2B Clinic Confirmed",
                     "facebook", "paid", "333000000000000001", "222000000000000001", "111000000000000001"],
                ],
            )
            ingest.ingest_inbox(cfg, con, ["b1"])

            after = metrics.account(con, "b1", day_t, day_t)
            self.assertEqual(after.spend, 140.0, "Spend on Day T must be replaced, never double-counted")
            self.assertEqual((after.purchases, after.purchase_value), (1.0, 960.0))

            prof = metrics.peptides_profit_summary(cfg, con, cfg.buyer("b1"), day_t, day_t)
            self.assertEqual(prof["vip_orders"], 1)
            self.assertGreater(prof["poas"], 3.4)
        finally:
            con.close()
            tmp.cleanup()

    def test_7_checkout_pending_circuit_breaker_freezes_pause(self):
        """When WooCommerce `wc-pending` spikes during 3rd/4th-party gateway failure, high-IC ad sets are frozen (`hold`)."""
        tmp, cfg = _make_seeded_test_workspace()
        con = db.connect(cfg.db_path)
        try:
            with (cfg.root / "config" / "budgets.csv").open("w", encoding="utf-8") as fh:
                fh.write("buyer_id,campaign,daily_cap,effective_from,note\nb5,*,500,2026-11-01,cap\n")
            cfg = config.load(cfg.root)

            meta_rows = []
            woo_rows = []
            oid = 5000
            for d in range(11, 18):
                day = f"2026-11-{d:02d}"
                meta_rows.append(
                    helpers.meta_row(
                        day, spend=120.0, impressions=6000, clicks=130, lpv=110, vc=100, atc=22, ic=10,
                        purchases=0, value=0.0, budget="120", adset_name="High_IC_Clinic_Set",
                    )
                )
                for p in range(3):
                    oid += 1
                    st = "wc-pending" if p < 2 else ("wc-completed" if d == 11 else "wc-failed")
                    woo_rows.append([
                        oid, f"{day} 13:00:00", st, "780.00", "US", "TZ-15-KIT", "Tirzepatide 15mg × 10 Vials Kit",
                        "3", "WhatsApp follow-up needed", "facebook", "paid",
                        "333000000000000001", "222000000000000001", "111000000000000001",
                    ])

            helpers.write_csv(cfg.inbox / "b5" / "meta.csv", helpers.META_COLS, meta_rows)
            helpers.write_csv(
                cfg.inbox / "b5" / "woo.csv",
                ["Order ID", "Order Date", "Order Status", "Order Total", "Billing Country", "SKU", "Item Name",
                 "Quantity", "Customer Note", "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"],
                woo_rows,
            )
            ingest.ingest_inbox(cfg, con, ["b5"])

            with i18n.use("zh"):
                res = analyze.run_buyer(cfg, con, cfg.buyer("b5"), "2026-11-17")
            self.assertTrue(res["funnel"]["checkout_breaker"]["active"])
            row = res["plan"]["campaigns"][0]["rows"][0]
            self.assertEqual(row["action"], "hold", f"Expected circuit breaker to freeze pause into hold, got {row}")
            self.assertIn(row["would"], ("pause", "cut"))
            f2 = [r for r in res["recs"] if r["rule"] == "F2"]
            self.assertTrue(f2 and "收银台通道异常熔断预警" in f2[0]["title"], f2)
        finally:
            con.close()
            tmp.cleanup()

    def test_8_chinese_csv_ingest_sample_pack_and_zero_meta_api(self):
        """Verify Chinese Meta CSV ingestion, live 7-day workspace & sample_data pack, and zero Meta API dependencies."""
        forbidden_api = ("graph.facebook.com", "facebook_business", "Marketing API")
        for py in (REPO_ROOT / "adlab").rglob("*.py"):
            src = py.read_text(encoding="utf-8")
            for term in forbidden_api:
                self.assertNotIn(term, src, f"{py} must never reference official Meta API ({term})")

        tmp, cfg = _make_seeded_test_workspace()
        con = db.connect(cfg.db_path)
        try:
            zh_sample = REPO_ROOT / "sample_data" / "meta_ads_zh_sample.csv"
            self.assertTrue(zh_sample.exists(), "sample_data/meta_ads_zh_sample.csv must exist")
            copied = cfg.inbox / "b2" / "meta_zh.csv"
            shutil.copy2(zh_sample, copied)
            r = ingest.ingest_file(cfg, con, cfg.buyer("b2"), copied)
            self.assertEqual((r.status, r.kind, r.rows), ("ok", "meta", 2), r.message)
            countries = {row["country"] for row in con.execute("SELECT country FROM ad_daily WHERE buyer_id='b2'")}
            self.assertEqual(countries, {"US", "PR"})
        finally:
            con.close()
            tmp.cleanup()

        live_cfg = config.load(REPO_ROOT)
        self.assertTrue(live_cfg.db_path.exists())
        live_con = db.connect(live_cfg.db_path)
        try:
            n_buyers = live_con.execute("SELECT COUNT(DISTINCT buyer_id) c FROM ad_daily").fetchone()["c"]
            self.assertEqual(n_buyers, 5)
            prof_b1 = metrics.peptides_profit_summary(live_cfg, live_con, live_cfg.buyer("b1"), "2026-11-11", "2026-11-17")
            self.assertGreater(prof_b1["vip_orders"], 10)
            self.assertGreater(prof_b1["poas"], 1.0)
            self.assertIn("PR", prof_b1["regions"])
            self.assertIn("US", prof_b1["regions"])
        finally:
            live_con.close()

    def test_9_shared_openai_config_and_role_isolated_ai_copilot(self):
        """Super Admin configures OpenAI once (form or .env upload); all buyers share Vision & Copilot with strict 403 isolation."""
        from http.server import BaseHTTPRequestHandler

        vision_mode = {"verdict": "block"}

        class MockOpenAIHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(n).decode("utf-8"))
                auth_hdr = self.headers.get("Authorization", "")
                if auth_hdr != "Bearer sk-test-shared-openai-9988":
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b'{"error":{"message":"invalid key"}}')
                    return
                msgs = payload.get("messages") or []
                is_vision = any(isinstance(m.get("content"), list) for m in msgs)
                if is_vision:
                    content = json.dumps(
                        {
                            "verdict": vision_mode["verdict"],
                            "risk_items": ["画面出现胰岛素针具"] if vision_mode["verdict"] == "block" else [],
                            "summary": "西林瓶与桌面特写",
                            "remediation": "请裁掉针具仅保留未开封冻干瓶",
                        },
                        ensure_ascii=False,
                    )
                else:
                    content = "【今日唯一核心动作】：保持主力诊所混批组冷却期不动，将释放预算向高净利 RT-10-KIT 倾斜。"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8"))

        mock_llm = ThreadingHTTPServer(("127.0.0.1", 0), MockOpenAIHandler)
        llm_base = f"http://127.0.0.1:{mock_llm.server_address[1]}/v1"
        threading.Thread(target=mock_llm.serve_forever, daemon=True).start()

        tmp, cfg = _make_seeded_test_workspace()
        handler, _ = portal.make_handler(cfg, auth=True)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            admin = AuthClient(base)
            b1 = AuthClient(base)
            self.assertEqual(admin.call("/api/login", {"username": "admin", "password": "peptides888"})[0], 200)
            self.assertEqual(b1.call("/api/login", {"username": "b1", "password": "buyer123"})[0], 200)

            # 1. Buyer cannot configure or test AI credentials (403)
            self.assertEqual(b1.call("/api/ai/config", {"api_key": "sk-hack"})[0], 403)
            self.assertEqual(b1.call("/api/ai/test", {})[0], 403)

            # 2. Super Admin imports `.env` style config with test=True
            raw_env = f"OPENAI_API_KEY=sk-test-shared-openai-9988\nOPENAI_BASE_URL={llm_base}\nOPENAI_MODEL=gpt-4o\n"
            st_cfg, body_cfg = admin.call("/api/ai/config", {"raw_config": raw_env, "test": True})
            self.assertEqual(st_cfg, 200, body_cfg)
            res_cfg = json.loads(body_cfg)
            self.assertTrue(res_cfg["ai"]["active"])
            self.assertEqual(res_cfg["ai"]["masked_key"], "sk-tes...9988")
            self.assertTrue(res_cfg["test"]["ok"])

            # 3. Buyer sees `active: true` but NEVER sees `masked_key` or `base_url`
            b1_ai = json.loads(b1.call("/api/data")[1])["ai"]
            self.assertTrue(b1_ai["active"])
            self.assertNotIn("masked_key", b1_ai)
            self.assertNotIn("base_url", b1_ai)

            # 4. Buyer shares AI Copilot on own site `b1` (200), strictly blocked on `b2` or `team` (403)
            st_chat, body_chat = b1.call("/api/ai/chat", {"target": "b1", "question": "今日该如何操作？"})
            self.assertEqual(st_chat, 200, body_chat)
            self.assertIn("今日唯一核心动作", json.loads(body_chat)["answer"])
            self.assertEqual(b1.call("/api/ai/chat", {"target": "b2", "question": "偷看b2"})[0], 403)
            self.assertEqual(b1.call("/api/ai/chat", {"target": "team", "question": "偷看全局"})[0], 403)
            self.assertEqual(b1.call("/api/ai/brief", {"buyer": "b2"})[0], 403)
            self.assertEqual(b1.call("/api/ai/brief", {"buyer": "b1"})[0], 200)

            # 5. Shared Vision Gate intercepts risky image pixels uploaded by any buyer!
            img_path = Path(tmp.name) / "C999_IMG_clean_filename.png"
            _draw_test_vial_png(img_path, seed_offset=12)
            st_up, body_up = b1.call("/upload?buyer=b1&name=C999_IMG_clean_filename.png", img_path.read_bytes())
            self.assertEqual(st_up, 200)
            up_res = json.loads(body_up)["results"][0]
            self.assertEqual(up_res["status"], "error")
            self.assertIn("OpenAI Vision 多模态安检门红灯拦截", up_res["message"])
        finally:
            httpd.shutdown()
            httpd.server_close()
            mock_llm.shutdown()
            mock_llm.server_close()
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
