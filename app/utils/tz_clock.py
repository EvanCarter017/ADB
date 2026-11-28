"""Constant Fixed US-West (`UTC-8`) 24-Hour Settlement Clock (`app/utils/tz_clock.py`).
Per explicit operational requirement:
- Uses a 100% FIXED, CONSTANT `UTC-8` offset year-round (`00:00 PT` = `16:00 北京时间` every single day, 365 days/year).
- NO winter/summer DST (`PST`/`PDT`) shifts — every settlement cycle is strictly 24.000 hours.
- Retains legacy `Asia/Shanghai` (`UTC+8`) ad-account UTC-window helper for historical +8 accounts.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo

PT_TZ_NAME = "UTC-8"
BJT_TZ_NAME = "Asia/Shanghai"
PT_TZ: tzinfo = timezone(timedelta(hours=-8), name="UTC-8")
BJT_TZ: tzinfo = timezone(timedelta(hours=8), name="UTC+8")
UTC_TZ = timezone.utc


def safe_zoneinfo(tz_name: str | None, fallback: str = PT_TZ_NAME) -> tzinfo:
    name = (tz_name or "").strip() or fallback
    low = name.lower()
    if low in {"utc-8", "utc-08", "utc-08:00", "gmt-8", "gmt-08", "gmt-08:00", "-08:00", "us-west-fixed", "america/los_angeles", "pst", "pt"}:
        return PT_TZ
    if low in {"asia/shanghai", "asia/hong_kong", "asia/taipei", "utc+8", "utc+08", "utc+08:00", "gmt+8", "gmt+08", "gmt+08:00", "+08:00"}:
        return BJT_TZ
    if low in {"utc", "gmt", "z", "utc+0", "utc+00:00", "+00:00"}:
        return UTC_TZ
    # Generic fixed offset parsing like `UTC-05:00`, `UTC+09:00`, `-07:00`, `+05:30`
    cleaned = low.replace("utc", "").replace("gmt", "").strip()
    if len(cleaned) >= 2 and cleaned[0] in ("+", "-"):
        sign = 1 if cleaned[0] == "+" else -1
        rest = cleaned[1:]
        parts = rest.split(":")
        if len(parts) in (1, 2) and all(p.isdigit() for p in parts):
            hrs = int(parts[0])
            mins = int(parts[1]) if len(parts) == 2 else 0
            if hrs <= 14 and mins < 60:
                return timezone(timedelta(hours=sign * hrs, minutes=sign * mins))
    try:
        return ZoneInfo(name)
    except Exception:
        return PT_TZ


def parse_iso_to_utc(ts: str | datetime | None) -> datetime:
    """Parse ISO-8601 timestamp (with Z or explicit offset) into aware UTC datetime."""
    if ts is None:
        return datetime.now(UTC_TZ)
    if isinstance(ts, datetime):
        if ts.tzinfo is None:
            return ts.replace(tzinfo=UTC_TZ)
        return ts.astimezone(UTC_TZ)
    raw = str(ts).strip()
    if not raw:
        return datetime.now(UTC_TZ)
    if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
        try:
            d = date.fromisoformat(raw)
            return datetime.combine(d, time(12, 0), tzinfo=PT_TZ).astimezone(UTC_TZ)
        except ValueError:
            pass
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC_TZ)
        return dt.astimezone(UTC_TZ)
    except ValueError:
        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%m/%d/%Y %H:%M:%S",
            "%m/%d/%Y %H:%M",
            "%Y/%m/%d %H:%M:%S",
            "%Y/%m/%d %H:%M",
            "%m/%d/%Y",
        ):
            try:
                return datetime.strptime(raw, fmt).replace(tzinfo=UTC_TZ)
            except ValueError:
                continue
        return datetime.now(UTC_TZ)


def to_settlement_date_pt(ts: str | datetime | None) -> str:
    """Convert any UTC/offset timestamp into its constant `UTC-8` settlement date (`YYYY-MM-DD`).
    Cutoff is fixed year-round at `00:00 UTC-8` (`16:00` Beijing time).
    """
    if isinstance(ts, str):
        s = ts.strip()
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            return s
    dt_utc = parse_iso_to_utc(ts)
    return dt_utc.astimezone(PT_TZ).strftime("%Y-%m-%d")


def to_account_local_date(ts: str | datetime | None, account_tz: str = PT_TZ_NAME) -> str:
    dt_utc = parse_iso_to_utc(ts)
    return dt_utc.astimezone(safe_zoneinfo(account_tz)).strftime("%Y-%m-%d")


def account_day_utc_window(local_date_str: str, account_tz: str = PT_TZ_NAME) -> tuple[str, str]:
    """Return `[start_utc_iso, end_utc_iso]` covering 00:00:00..23:59:59 of `local_date_str` in `account_tz`."""
    tz = safe_zoneinfo(account_tz)
    d = date.fromisoformat(local_date_str[:10])
    start_local = datetime.combine(d, time(0, 0, 0), tzinfo=tz)
    next_local = datetime.combine(d + timedelta(days=1), time(0, 0, 0), tzinfo=tz)
    end_local = next_local - timedelta(seconds=1)
    start_utc = start_local.astimezone(UTC_TZ).strftime("%Y-%m-%dT%H:%M:%SZ")
    end_utc = end_local.astimezone(UTC_TZ).strftime("%Y-%m-%dT%H:%M:%SZ")
    return start_utc, end_utc


def pt_now(now_utc: datetime | None = None) -> datetime:
    base = parse_iso_to_utc(now_utc) if now_utc is not None else datetime.now(UTC_TZ)
    return base.astimezone(PT_TZ)


def bjt_now(now_utc: datetime | None = None) -> datetime:
    base = parse_iso_to_utc(now_utc) if now_utc is not None else datetime.now(UTC_TZ)
    return base.astimezone(BJT_TZ)


def bjt_date_str(now_utc: datetime | None = None) -> str:
    return bjt_now(now_utc).strftime("%Y-%m-%d")


def next_0900_bjt_utc(now_utc: datetime | None = None) -> datetime:
    """Return the next upcoming 09:00:00 Beijing Time (`UTC+8`, i.e., `01:00:00 UTC`) as an aware UTC datetime.
    Strictly decoupled from host machine local timezone and from the `UTC-8` financial settlement clock.
    - If `now_utc` is strictly before today's `09:00:00 BJT`, returns today's `09:00:00 BJT` in UTC.
    - If `now_utc` is at or after today's `09:00:00 BJT`, returns tomorrow's `09:00:00 BJT` in UTC.
    """
    base_utc = parse_iso_to_utc(now_utc) if now_utc is not None else datetime.now(UTC_TZ)
    dt_bjt = base_utc.astimezone(BJT_TZ)
    target_bjt = datetime.combine(dt_bjt.date(), time(9, 0, 0), tzinfo=BJT_TZ)
    if dt_bjt >= target_bjt:
        target_bjt = datetime.combine(dt_bjt.date() + timedelta(days=1), time(9, 0, 0), tzinfo=BJT_TZ)
    return target_bjt.astimezone(UTC_TZ)


def next_0900_bjt_iso(now_utc: datetime | None = None) -> str:
    return next_0900_bjt_utc(now_utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def last_passed_0900_bjt_utc(now_utc: datetime | None = None) -> datetime:
    """Return the most recent 09:00:00 Beijing Time (`UTC+8`) at or before `now_utc` as aware UTC datetime."""
    base_utc = parse_iso_to_utc(now_utc) if now_utc is not None else datetime.now(UTC_TZ)
    dt_bjt = base_utc.astimezone(BJT_TZ)
    slot_bjt = datetime.combine(dt_bjt.date(), time(9, 0, 0), tzinfo=BJT_TZ)
    if dt_bjt < slot_bjt:
        slot_bjt = datetime.combine(dt_bjt.date() - timedelta(days=1), time(9, 0, 0), tzinfo=BJT_TZ)
    return slot_bjt.astimezone(UTC_TZ)


def format_bjt_0900_slot_cn(target_utc_iso: str | None = None, now_utc: datetime | None = None) -> str:
    """Format a 09:00 BJT target timestamp cleanly as '今日 09:00（北京时间 MM-DD 09:00）' or '明日 09:00（北京时间 MM-DD 09:00）'."""
    cur_bjt = bjt_now(now_utc)
    tgt_utc = parse_iso_to_utc(target_utc_iso) if target_utc_iso else next_0900_bjt_utc(now_utc)
    tgt_bjt = tgt_utc.astimezone(BJT_TZ)
    mmdd = tgt_bjt.strftime("%m-%d %H:%M")
    delta_days = (tgt_bjt.date() - cur_bjt.date()).days
    if delta_days == 0:
        return f"今日 {tgt_bjt.strftime('%H:%M')}（北京时间 {mmdd}）"
    if delta_days == 1:
        return f"明日 {tgt_bjt.strftime('%H:%M')}（北京时间 {mmdd}）"
    return f"北京时间 {mmdd}"


def today_pt_str(now_utc: datetime | None = None) -> str:
    return pt_now(now_utc).strftime("%Y-%m-%d")


def expand_store_daily_end_date(
    end_date_pt: str | None,
    store_timezone: str | None,
    *,
    now_utc: datetime | None = None,
) -> str | None:
    """Align WordPress `daily_rows` upper date bound when a store records daily keys in an eastern timezone
    (e.g. `Asia/Shanghai`, UTC+8 = +16h ahead of canonical `UTC-8`).
    Between `00:00 BJT` and `15:59 BJT` (`08:00~23:59 PT`), WordPress already stamps live visitors with
    `store_today = pt_today + 1 day`, even though 100% of those visitors belong to `pt_today`.
    Whenever `end_date_pt` covers `pt_today` (`end_date_pt >= pt_today`) and `store_today > pt_today`,
    extend the upper bound to `max(end_date_pt, store_today)` so live daytime/evening traffic is never chopped off.
    """
    if not end_date_pt:
        return None
    end_norm = str(end_date_pt)[:10]
    pt_today = today_pt_str(now_utc)
    if end_norm < pt_today:
        return end_norm
    tz_name = str(store_timezone or "").strip()
    if not tz_name:
        return end_norm
    cur_utc = now_utc.astimezone(UTC_TZ) if (now_utc and now_utc.tzinfo) else (now_utc.replace(tzinfo=UTC_TZ) if now_utc else datetime.now(UTC_TZ))
    store_today = cur_utc.astimezone(safe_zoneinfo(tz_name, fallback=PT_TZ_NAME)).strftime("%Y-%m-%d")
    return max(end_norm, store_today)


def pt_date_range(days: int, now_utc: datetime | None = None) -> tuple[str, str]:
    end_d = pt_now(now_utc).date()
    start_d = end_d - timedelta(days=max(0, days - 1))
    return start_d.isoformat(), end_d.isoformat()


def yesterday_pt_str(now_utc: datetime | None = None) -> str:
    """Latest fully settled US-West (UTC-8) settlement date (`T-1`)."""
    return (pt_now(now_utc).date() - timedelta(days=1)).isoformat()


def pt_settled_date_range(days: int, now_utc: datetime | None = None) -> tuple[str, str]:
    """Settled rolling N-day window ending on `yesterday_pt` (`T-1`), excluding unsettled intraday `today_pt`."""
    end_d = pt_now(now_utc).date() - timedelta(days=1)
    start_d = end_d - timedelta(days=max(0, days - 1))
    return start_d.isoformat(), end_d.isoformat()


def pt_week_bounds(period_key: str | None = None, now_utc: datetime | None = None) -> tuple[str, str, str]:
    if period_key and "-W" in period_key:
        yr_s, wk_s = period_key.split("-W", 1)
        monday = date.fromisocalendar(int(yr_s), int(wk_s), 1)
        sunday = monday + timedelta(days=6)
        return period_key, monday.isoformat(), sunday.isoformat()
    if period_key and len(period_key) >= 10 and period_key[4] == "-" and period_key[7] == "-":
        d = date.fromisoformat(period_key[:10])
    else:
        d = pt_now(now_utc).date()
    iso_y, iso_w, _ = d.isocalendar()
    monday = date.fromisocalendar(iso_y, iso_w, 1)
    sunday = monday + timedelta(days=6)
    return f"{iso_y}-W{iso_w:02d}", monday.isoformat(), sunday.isoformat()


def pt_month_bounds(period_key: str | None = None, now_utc: datetime | None = None) -> tuple[str, str, str]:
    if period_key and len(period_key) == 7 and period_key[4] == "-":
        yr, mo = int(period_key[:4]), int(period_key[5:7])
    elif period_key and len(period_key) >= 10 and period_key[4] == "-" and period_key[7] == "-":
        d = date.fromisoformat(period_key[:10])
        yr, mo = d.year, d.month
    else:
        d = pt_now(now_utc).date()
        yr, mo = d.year, d.month
    first = date(yr, mo, 1)
    nxt = date(yr + 1, 1, 1) if mo == 12 else date(yr, mo + 1, 1)
    last = nxt - timedelta(days=1)
    return f"{yr:04d}-{mo:02d}", first.isoformat(), last.isoformat()


def is_legacy_plus8_timezone(tz_name: str | None) -> bool:
    s = (tz_name or "").strip().lower()
    return s in {"asia/shanghai", "asia/hong_kong", "asia/chongqing", "asia/taipei", "utc+8", "gmt+8", "etc/gmt-8"}


def get_dual_clock_status(now_utc: datetime | None = None) -> dict[str, Any]:
    """Build real-time constant `UTC-8` / `BJT` dual-clock status & fixed 24h cutoff countdown."""
    base_utc = parse_iso_to_utc(now_utc) if now_utc is not None else datetime.now(UTC_TZ)
    dt_pt = base_utc.astimezone(PT_TZ)
    dt_bjt = base_utc.astimezone(BJT_TZ)

    next_pt_midnight = datetime.combine(dt_pt.date() + timedelta(days=1), time(0, 0, 0), tzinfo=PT_TZ)
    secs_left = max(0, int((next_pt_midnight.astimezone(UTC_TZ) - base_utc).total_seconds()))
    hrs_left = secs_left // 3600
    mins_left = (secs_left % 3600) // 60

    pt_mins = dt_pt.hour * 60 + dt_pt.minute
    if 0 <= pt_mins < 15:
        anchor_hint = "00:00 美西日切点（固定北京 16:00）：上传昨日结算表"
    elif 15 <= pt_mins <= 60:
        anchor_hint = "00:15–01:00 美西操作窗（固定北京 16:15–17:00）：止损空烧计划，主力 +20% 预算"
    elif 60 < pt_mins < 240:
        anchor_hint = "美区深夜期：新广告统一排期 04:00 PT（固定北京 20:00）启动"
    elif 240 <= pt_mins < 570:
        anchor_hint = "美区早盘跑量段"
    elif 570 <= pt_mins <= 630:
        anchor_hint = "09:30–10:30 PT 盘中巡检窗（固定北京 01:30–02:30）"
    else:
        anchor_hint = f"恒定 24h 结算周期（每日固定 16:00 北京切日）· 距下次日切 {hrs_left}h {mins_left:02d}m"

    anchors = [
        {
            "key": "DAILY_CUTOFF",
            "pt_window": "00:00 PT",
            "bjt_window": "固定北京 16:00",
            "title": "每日固定结算点",
            "action": "上传结算表，刷新素材表现与日报",
        },
        {
            "key": "GOLDEN_ACTION",
            "pt_window": "00:15–01:00 PT",
            "bjt_window": "固定北京 16:15–17:00",
            "title": "止损与调预算窗",
            "action": "关停超标空烧计划，盈利主力 +20% 预算",
        },
        {
            "key": "NEW_TEST_LAUNCH",
            "pt_window": "04:00 PT",
            "bjt_window": "固定北京 20:00",
            "title": "新广告默认排期点",
            "action": "避开 00:00–03:30 PT 美区熟睡低质流量",
        },
        {
            "key": "INTRADAY_CHECK",
            "pt_window": "09:30–10:30 PT",
            "bjt_window": "固定北京 01:30–02:30",
            "title": "盘中巡检窗",
            "action": "按需上传盘中表排查消耗异常",
        },
    ]

    # Multi-timezone live display matrix for active target markets (display-only; settlement stays locked to fixed UTC-8)
    tz_defs = [
        ("BJT", "北京", "Asia/Shanghai", 8, False),
        ("PT", "美西", "America/Los_Angeles", -8, True),
        ("MT", "美山", "America/Denver", -7, True),
        ("CT", "美中", "America/Chicago", -6, True),
        ("ET", "美东", "America/New_York", -5, True),
        ("PR", "波多黎各", "America/Puerto_Rico", -4, False),
    ]

    def _buyer_phase_cn(hour: int) -> str:
        if 0 <= hour < 6:
            return "深夜休息"
        if 6 <= hour < 9:
            return "清晨刚醒"
        if 9 <= hour < 17:
            return "日间活跃"
        if 17 <= hour < 22:
            return "晚间黄金转化期"
        return "夜间放缓"

    market_zones: list[dict[str, Any]] = []
    for code, label_cn, iana_name, std_off_h, _supports_dst in tz_defs:
        try:
            zi = ZoneInfo(iana_name)
            dt_z = base_utc.astimezone(zi)
            off_td = dt_z.utcoffset() or timedelta(hours=std_off_h)
            dst_td = dt_z.dst() or timedelta(0)
            off_h = int(round(off_td.total_seconds() / 3600.0))
            is_dst_z = dst_td.total_seconds() != 0
        except Exception:
            dt_z = base_utc.astimezone(timezone(timedelta(hours=std_off_h)))
            off_h = std_off_h
            is_dst_z = False
        off_str = f"UTC{off_h:+d}"
        market_zones.append(
            {
                "code": code,
                "label_cn": label_cn,
                "iana": iana_name,
                "date": dt_z.strftime("%Y-%m-%d"),
                "time": dt_z.strftime("%H:%M:%S"),
                "hhmm": dt_z.strftime("%H:%M"),
                "utc_offset_hours": off_h,
                "utc_offset_label": off_str,
                "is_dst": is_dst_z,
                "dst_label_cn": "夏令时" if is_dst_z else ("全年恒定" if not _supports_dst else "冬令时"),
                "buyer_phase_cn": "国内作业时段" if code == "BJT" else _buyer_phase_cn(dt_z.hour),
            }
        )

    return {
        "canonical_timezone": PT_TZ_NAME,
        "pt_tz_abbr": "UTC-8",
        "is_dst": False,
        "pt_utc_offset_hours": -8,
        "utc_epoch_ms": int(base_utc.timestamp() * 1000),
        "pt_date": dt_pt.strftime("%Y-%m-%d"),
        "settled_pt_date": (dt_pt.date() - timedelta(days=1)).isoformat(),
        "pt_time": dt_pt.strftime("%H:%M:%S"),
        "pt_display": dt_pt.strftime("%m-%d %H:%M 美西(UTC-8)"),
        "bjt_date": dt_bjt.strftime("%Y-%m-%d"),
        "bjt_time": dt_bjt.strftime("%H:%M:%S"),
        "bjt_display": dt_bjt.strftime("%m-%d %H:%M 北京"),
        "market_zones": market_zones,
        "seconds_to_pt_cutoff": secs_left,
        "cutoff_countdown_cn": f"距 16:00 固定日切 {hrs_left}h {mins_left:02d}m",
        "cutoff_bjt_time": "16:00",
        "recommended_schedule_pt": "04:00 PT",
        "recommended_schedule_bjt": "北京 20:00",
        "current_anchor_hint": anchor_hint,
        "anchors": anchors,
    }
