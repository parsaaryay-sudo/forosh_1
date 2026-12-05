"""Pure calculation functions (no DB, no UI) - fully unit-testable."""
from __future__ import annotations
from dataclasses import dataclass, field
from statistics import mean
from app.core import jalali


@dataclass
class DayData:
    date: str                                   # ISO Jalali
    glass: float = 0.0
    note: str = ""
    entries: dict[int, tuple[float | None, int | None]] = field(default_factory=dict)  # seller_id -> (amount, customers)

    def gross(self) -> float:
        return sum((a or 0) for a, _ in self.entries.values())

    def total(self) -> float:
        """فروش روز = جمع فروش فروشنده‌ها − کسری شیشه"""
        return self.gross() - (self.glass or 0)

    def customers(self) -> int:
        return sum((c or 0) for _, c in self.entries.values())

    def has_data(self) -> bool:
        return any((a or 0) or (c or 0) for a, c in self.entries.values()) or bool(self.glass)

    def is_present(self, seller_id: int) -> bool:
        a = self.entries.get(seller_id, (None, None))[0]
        return bool(a)  # non-empty and non-zero


@dataclass
class SellerSummary:
    seller_id: int
    name: str
    amount: float = 0.0
    customers: int = 0
    avg_per_customer: float = 0.0
    presence_amount: float = 0.0     # مبلغ حضور
    presence_days: int = 0
    avg_daily: float = 0.0           # میانگین فروش روزانه در روزهای حضور
    share: float = 0.0               # سهم از کل (0..1)


@dataclass
class MonthSummary:
    sellers: list[SellerSummary]
    total_sales: float               # برآورد فروش ماه = Σ فروش روز
    gross_sales: float
    total_customers: int
    total_glass: float
    active_days: int
    avg_daily_sales: float
    avg_per_customer: float
    best_day: tuple[str, float] | None
    worst_day: tuple[str, float] | None


def safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def summarize_month(days: list[DayData], sellers: dict[int, str]) -> MonthSummary:
    summaries = {sid: SellerSummary(sid, name) for sid, name in sellers.items()}
    total = gross = glass = 0.0
    customers = 0
    day_totals: list[tuple[str, float]] = []
    for d in days:
        dt = d.total()
        total += dt
        gross += d.gross()
        glass += d.glass or 0
        customers += d.customers()
        if d.has_data():
            day_totals.append((d.date, dt))
        for sid, (a, c) in d.entries.items():
            s = summaries.get(sid)
            if s is None:
                continue
            s.amount += a or 0
            s.customers += int(c or 0)
            if a:  # present: non-zero sale
                s.presence_amount += dt
                s.presence_days += 1
    for s in summaries.values():
        s.avg_per_customer = safe_div(s.amount, s.customers)
        s.avg_daily = safe_div(s.amount, s.presence_days)
        s.share = safe_div(s.amount, gross)
    best = max(day_totals, key=lambda x: x[1]) if day_totals else None
    worst = min(day_totals, key=lambda x: x[1]) if day_totals else None
    return MonthSummary(
        sellers=list(summaries.values()), total_sales=total, gross_sales=gross,
        total_customers=customers, total_glass=glass, active_days=len(day_totals),
        avg_daily_sales=safe_div(total, len(day_totals)),
        avg_per_customer=safe_div(gross, customers), best_day=best, worst_day=worst)


def growth_pct(current: float, previous: float) -> float | None:
    if not previous:
        return None
    return (current - previous) / abs(previous) * 100.0


def weekday_averages(days: list[DayData]) -> list[float]:
    """Average day sale for each weekday index 0..6 (شنبه..جمعه), only days that have data."""
    buckets: list[list[float]] = [[] for _ in range(7)]
    for d in days:
        if d.has_data():
            y, m, dd = jalali.parse_iso(d.date)
            buckets[jalali.weekday_index(y, m, dd)].append(d.total())
    return [mean(b) if b else 0.0 for b in buckets]


def cumulative(days: list[DayData]) -> list[float]:
    out, run = [], 0.0
    for d in days:
        run += d.total()
        out.append(run)
    return out
