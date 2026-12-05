"""Jalali (Persian) calendar helpers.

Uses `jdatetime` when it is installed (as in the shipped exe); otherwise falls back to an
internal 33-year-cycle implementation so the core logic and tests also run without it.
"""
from __future__ import annotations
from datetime import date

MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
          "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
# Index 0 = شنبه ... 6 = جمعه  (Python weekday(): Mon=0 .. Sun=6)
WEEKDAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]
_PY_TO_FA = {5: 0, 6: 1, 0: 2, 1: 3, 2: 4, 3: 5, 4: 6}

try:  # pragma: no cover - depends on environment
    import jdatetime as _jd
except Exception:  # pragma: no cover
    _jd = None


# ---- fallback arithmetic (Borkowski-style 33 year cycle) ---------------------------------
def _g2j(gy: int, gm: int, gd: int):
    g_dm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 + gd + g_dm[gm - 1]
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm, jd = 1 + days // 31, 1 + days % 31
    else:
        jm, jd = 7 + (days - 186) // 30, 1 + (days - 186) % 30
    return jy, jm, jd


def _j2g(jy: int, jm: int, jd: int):
    jy += 1595
    days = -355668 + 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + jd
    days += (jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    sal_a = [0, 31, 29 if (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0 else 28,
             31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > sal_a[gm]:
        gd -= sal_a[gm]
        gm += 1
    return gy, gm, gd
# ------------------------------------------------------------------------------------------


def is_leap(year: int) -> bool:
    if _jd is not None:
        return year % 33 in (1, 5, 9, 13, 17, 22, 26, 30)
    return (date(*_j2g(year + 1, 1, 1)) - date(*_j2g(year, 1, 1))).days == 366


def days_in_month(year: int, month: int) -> int:
    if not 1 <= month <= 12:
        raise ValueError("month must be 1..12")
    if month <= 6:
        return 31
    if month <= 11:
        return 30
    return 30 if is_leap(year) else 29


def is_valid(year: int, month: int, day: int) -> bool:
    return 1 <= month <= 12 and 1 <= day <= days_in_month(year, month)


def to_gregorian(year: int, month: int, day: int) -> date:
    if _jd is not None:
        g = _jd.date(year, month, day).togregorian()
        return g
    return date(*_j2g(year, month, day))


def from_gregorian(d: date) -> tuple[int, int, int]:
    if _jd is not None:
        j = _jd.date.fromgregorian(date=d)
        return j.year, j.month, j.day
    return _g2j(d.year, d.month, d.day)


def today() -> tuple[int, int, int]:
    return from_gregorian(date.today())


def weekday_index(year: int, month: int, day: int) -> int:
    """0 = شنبه ... 6 = جمعه"""
    return _PY_TO_FA[to_gregorian(year, month, day).weekday()]


def weekday_name(year: int, month: int, day: int) -> str:
    return WEEKDAYS[weekday_index(year, month, day)]


def iso(year: int, month: int, day: int) -> str:
    return f"{year:04d}-{month:02d}-{day:02d}"


def parse_iso(s: str) -> tuple[int, int, int]:
    y, m, d = s.split("-")
    return int(y), int(m), int(d)


def month_name(month: int) -> str:
    return MONTHS[month - 1]


def month_dates(year: int, month: int) -> list[str]:
    return [iso(year, month, d) for d in range(1, days_in_month(year, month) + 1)]


def prev_month(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def next_month(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def format_fa(iso_date: str) -> str:
    y, m, d = parse_iso(iso_date)
    return f"{d} {month_name(m)} {y}"
