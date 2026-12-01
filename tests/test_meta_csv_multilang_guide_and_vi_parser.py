"""Regression tests for Multi-Language Meta CSV Export Fields Guide (ZH / EN / VI)
and Vietnamese Meta Ads Manager CSV header parsing (`app/ingestors/fb_csv_parser.py`).
"""
from __future__ import annotations

from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient

from app.db.schema import connect_db
from app.ingestors.fb_csv_parser import ingest_meta_csv_bytes
from app.main import create_app

ROOT = Path(__file__).resolve().parent.parent


def test_vietnamese_meta_csv_header_parsing_and_inapp_exclusion(tmp_path: Path):
    app = create_app(tmp_path)
    with TestClient(app):
        pass

    # Exact real Meta Ads Manager Vietnamese header set (including In-App Purchases trap column)
    vi_csv = (
        '"Lượt bắt đầu báo cáo","Lượt kết thúc báo cáo","Tên quảng cáo","Mã quảng cáo","Phân phối quảng cáo",'
        '"Kết quả","Chỉ báo kết quả","Chi phí trên mỗi kết quả","Ngân sách nhóm quảng cáo","Loại ngân sách nhóm quảng cáo",'
        '"Số tiền đã chi tiêu (USD)","Lượt hiển thị","Người tiếp cận","Kết thúc","Lượt chỉnh sửa quan trọng gần đây nhất",'
        '"Xếp thứ tự chất lượng","Xếp thứ tự tỷ lệ chuyển đổi","Tên nhóm quảng cáo","Tên chiến dịch","ID nhóm quảng cáo",'
        '"CPM (Chi phí trên mỗi 1.000 lượt hiển thị) (USD)","Tần suất","Lượt click ra ngoài","Lượt click ra ngoài duy nhất",'
        '"Lượt click vào liên kết","CTR (tất cả)","CTR (tỷ lệ click vào liên kết)","CPC (tất cả) (USD)",'
        '"CPC (chi phí trên mỗi lượt click vào liên kết) (USD)","Lượt xem trang đích","Lượt thêm vào giỏ hàng",'
        '"Lượt bắt đầu thanh toán","Lượt thêm thông tin thanh toán","Lượt mua hàng trong ứng dụng",'
        '"ROAS (Lợi nhuận trên chi tiêu quảng cáo) của lượt mua hàng trong ứng dụng","Lượt mua",'
        '"Giá trị chuyển đổi của lượt mua","Kết quả (ban đầu)","Chỉ báo kết quả (ban đầu)"\n'
        '2026-11-25,2026-11-25,GH_US_ABO_C0005_SingleMedia_1125,120255635323469901,active,'
        '2,actions:offsite_conversion.fb_pixel_purchase,22.5,45,"Hàng ngày",'
        '45.0,1200,980,"Đang diễn ra",2026-11-26T02:50:45-0800,'
        'above_average,average,"Nhóm quảng cáo Doanh số mới","Chiến dịch Doanh số mới",120255635323460400,'
        '37.5,1.22,36,34,38,3.8,3.17,1.0,1.18,30,6,3,2,99,15.5,2,396.0,,\n'
        '2026-11-25,2026-11-25,GH_PR_ABO_C0011_SingleMedia_1125,120255635323469902,inactive,'
        '0,,,35,"Hàng ngày",'
        '12.5,400,350,"Đang diễn ra",2026-11-26T03:10:28-0800,'
        '-,-,"Nhóm PR","Chiến dịch PR",120255635543120400,'
        '31.25,1.14,10,9,11,2.9,2.75,1.1,1.14,8,1,0,0,77,9.0,0,0,,\n'
    ).encode("utf-8-sig")

    with closing(connect_db(app.state.settings.db_path)) as con:
        res = ingest_meta_csv_bytes(
            con,
            vi_csv,
            site_id="s0008",
            ad_account_id="FS_-_2",
            filename="vi_ads_export.csv",
        )
        assert res["inserted_rows"] == 2
        assert res["missing_recommended_columns"] == []

        rows = {
            r["ad_id"]: dict(r)
            for r in con.execute(
                "SELECT * FROM ad_insights_snapshots WHERE batch_id = ?",
                (res["batch_id"],),
            ).fetchall()
        }
        r1 = rows["120255635323469901"]
        assert r1["spend_usd"] == 45.0
        assert r1["impressions"] == 1200
        assert r1["outbound_clicks"] == 36
        assert r1["unique_outbound_clicks"] == 34
        assert r1["landing_page_views"] == 30
        assert r1["adds_to_cart"] == 6
        assert r1["checkouts_initiated"] == 3
        assert r1["adds_of_payment_info"] == 2
        # Critical: must take `Lượt mua` (=2), NEVER `Lượt mua hàng trong ứng dụng` (=99)!
        assert r1["fb_purchases"] == 2
        assert r1["fb_purchase_value_usd"] == 396.0
        assert r1["budget_type"] == "ABO"
        assert r1["delivery_status"] == "ACTIVE"
        assert r1["global_cr_id"] == "s0008_C0005"

        r2 = rows["120255635323469902"]
        assert r2["country_code"] == "PR"
        assert r2["delivery_status"] == "PAUSED"
        assert r2["fb_purchases"] == 0  # must NOT read 77 from in-app purchases!


def test_multilang_csv_fields_guide_button_and_modal_contract():
    app_js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "app" / "static" / "styles.css").read_text(encoding="utf-8")
    idx_html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")

    # Button next to file input & modal trigger
    assert 'id="btn-csv-fields-guide"' in app_js
    assert 'id="btn-quick-csv-fields-guide"' in app_js
    assert "function openMetaCsvFieldsGuideModal(" in app_js
    assert ".csv-file-row" in css
    assert ".csv-guide-kw-chip" in css

    # All 3 languages present (ZH / EN / VI) with authentic Meta Ads Manager search terms
    for token in (
        "简体中文",
        "English",
        "Tiếng Việt",
        "已花费金额",
        "Amount spent",
        "Số tiền đã chi tiêu",
        "Lượt xem trang đích",
        "Lượt bắt đầu thanh toán",
        "Lượt mua trên trang web",
        "Mã quảng cáo",
        "Lượt phát video trong tối thiểu 3 giây",
        "Phân phối quảng cáo",
    ):
        assert token in app_js, f"Missing expected guide token: {token}"

    # Cache-buster bumped cleanly (>= 451 & CSS/JS parity)
    import re
    css_m = re.search(r"styles\.css\?v=(\d+)", idx_html)
    js_m = re.search(r"app\.js\?v=(\d+)", idx_html)
    assert css_m and js_m and css_m.group(1) == js_m.group(1) and int(css_m.group(1)) >= 451
