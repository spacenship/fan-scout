"""KST time helpers. Everything user-facing is shown in Asia/Seoul time with a Korean weekday."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

KST = timezone(timedelta(hours=9), "KST")
WEEKDAYS_KO = "월화수목금토일"


def now() -> datetime:
    return datetime.now(KST)


def to_kst(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)  # naive values from Korean sites are KST
    return dt.astimezone(KST)


def parse(value: str | int | float | None) -> datetime | None:
    """Parse ISO 8601, RFC 2822, X's 'Wed Oct 10 20:19:24 +0000 2018', epoch (s/ms), 'YYYY-MM-DD HH:MM:SS'."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit() and len(value) >= 10):
        n = float(value)
        if n > 1e12:
            n /= 1000
        return datetime.fromtimestamp(n, KST)
    s = str(value).strip()
    try:
        return to_kst(datetime.fromisoformat(s.replace("Z", "+00:00")))
    except ValueError:
        pass
    try:
        return to_kst(parsedate_to_datetime(s))
    except (TypeError, ValueError):
        pass
    for fmt in ("%a %b %d %H:%M:%S %z %Y", "%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M", "%Y.%m.%d", "%Y%m%d%H%M%S", "%Y%m%d"):
        try:
            return to_kst(datetime.strptime(s, fmt))
        except ValueError:
            continue
    return None


def fmt(dt: datetime | None, with_time: bool = True) -> str:
    if dt is None:
        return "(시각 불명)"
    dt = to_kst(dt)
    day = f"{dt:%Y-%m-%d} ({WEEKDAYS_KO[dt.weekday()]})"
    return f"{day} {dt:%H:%M}" if with_time else day


def weekday(d: date) -> str:
    return WEEKDAYS_KO[d.weekday()]


_REL = re.compile(r"^(\d+)\s*(m|h|d|w)$")


def parse_since(value: str | None, default_hours: float = 72) -> datetime:
    """'24h', '3d', '90m', '1w', or a date/datetime. Returns an aware KST datetime."""
    if not value:
        return now() - timedelta(hours=default_hours)
    m = _REL.match(value.strip().lower())
    if m:
        n, unit = int(m.group(1)), m.group(2)
        delta = {"m": timedelta(minutes=n), "h": timedelta(hours=n), "d": timedelta(days=n), "w": timedelta(weeks=n)}[unit]
        return now() - delta
    dt = parse(value)
    if dt is None:
        raise ValueError(f"기간을 이해하지 못했습니다: {value!r} (예: 24h, 3d, 2026-12-01)")
    return dt


def parse_day(value: str) -> date:
    """'today', 'tomorrow', '+3', '-1', '2026-12-05', '20261205', '12/5' (this year)."""
    v = value.strip().lower()
    today = now().date()
    if v in ("today", "오늘"):
        return today
    if v in ("tomorrow", "내일"):
        return today + timedelta(days=1)
    if v in ("yesterday", "어제"):
        return today - timedelta(days=1)
    if re.fullmatch(r"[+-]\d+", v):
        return today + timedelta(days=int(v))
    m = re.fullmatch(r"(\d{1,2})[/.](\d{1,2})", v)
    if m:
        return date(today.year, int(m.group(1)), int(m.group(2)))
    for f in ("%Y-%m-%d", "%Y%m%d", "%Y.%m.%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(v, f).date()
        except ValueError:
            continue
    raise ValueError(f"날짜를 이해하지 못했습니다: {value!r}")
