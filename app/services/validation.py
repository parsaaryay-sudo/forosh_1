"""Soft validation: warnings only, never blocks saving."""
from __future__ import annotations
from dataclasses import dataclass
from statistics import mean
from app.services.calculations import DayData


@dataclass
class Warn:
    date: str
    seller_id: int | None
    kind: str
    message: str


def validate_entry(amount, customers, typical_amount: float | None = None, factor: float = 5.0) -> list[str]:
    msgs: list[str] = []
    if amount is not None and amount < 0:
        msgs.append("مبلغ منفی وارد شده است")
    if customers is not None and customers < 0:
        msgs.append("تعداد مشتری منفی است")
    if amount and not customers:
        msgs.append("مبلغ ثبت شده ولی تعداد مشتری صفر/خالی است")
    if customers and not amount:
        msgs.append("تعداد مشتری ثبت شده ولی مبلغ صفر/خالی است")
    if amount and typical_amount and amount > typical_amount * factor:
        msgs.append(f"مبلغ بیش از {factor:g} برابر میانگین معمول است")
    return msgs


def typical_amount(days: list[DayData]) -> float | None:
    vals = [a for d in days for a, _ in d.entries.values() if a and a > 0]
    return mean(vals) if vals else None


def scan_days(days: list[DayData], names: dict[int, str], factor: float = 5.0) -> list[Warn]:
    out: list[Warn] = []
    typ = typical_amount(days)
    for d in days:
        for sid, (a, c) in d.entries.items():
            for m in validate_entry(a, c, typ, factor):
                out.append(Warn(d.date, sid, "entry", f"{names.get(sid, sid)}: {m}"))
        # identical values for several sellers on the same day
        nz = [(sid, a, c) for sid, (a, c) in d.entries.items() if a or c]
        if len(nz) >= 3:
            # small customer counts (e.g. 4, 6) repeat naturally; only flag larger repeated values
            for idx, label, min_value in ((1, "مبلغ", 1), (2, "تعداد", 10)):
                counts: dict[float, int] = {}
                for t in nz:
                    v = t[idx]
                    if v and v >= min_value:
                        counts[v] = counts.get(v, 0) + 1
                if any(n >= 3 for n in counts.values()):
                    out.append(Warn(d.date, None, "duplicate",
                                    f"{label} یکسان برای چند فروشنده در یک روز (مشکوک به کپی/خطا)"))
        if d.glass and d.glass < 0:
            out.append(Warn(d.date, None, "glass", "کسری شیشه منفی است"))
        if d.glass and d.glass > d.gross() > 0:
            out.append(Warn(d.date, None, "glass", "کسری شیشه از کل فروش روز بیشتر است"))
    return out


def incomplete_dates(days: list[DayData]) -> set[str]:
    """Rows that have only one half of a pair (amount without customers or vice versa)."""
    bad = set()
    for d in days:
        for a, c in d.entries.values():
            if (a and not c) or (c and not a):
                bad.add(d.date)
    return bad
