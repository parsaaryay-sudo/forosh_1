"""Rule-based Persian insights (offline)."""
from __future__ import annotations
from app.core import jalali
from app.core.numbers import money
from app.services import calculations as C


def month_insights(year: int, month: int, days, prev_days, summary: C.MonthSummary,
                   prev_summary: C.MonthSummary | None, year_ago_summary: C.MonthSummary | None,
                   sellers: dict[int, str], unit: str = "تومان", target: float | None = None) -> list[str]:
    out: list[str] = []
    mname = jalali.month_name(month)
    if summary.active_days == 0:
        return [f"برای {mname} {year} هنوز داده‌ای ثبت نشده است."]
    if prev_summary and prev_summary.total_sales:
        g = C.growth_pct(summary.total_sales, prev_summary.total_sales)
        pm = jalali.month_name(jalali.prev_month(year, month)[1])
        word = "بیشتر" if g >= 0 else "کمتر"
        out.append(f"فروش {mname} {abs(g):.0f}٪ {word} از {pm} بود.")
    if year_ago_summary and year_ago_summary.total_sales:
        g = C.growth_pct(summary.total_sales, year_ago_summary.total_sales)
        word = "رشد" if g >= 0 else "افت"
        out.append(f"نسبت به {mname} سال قبل {abs(g):.0f}٪ {word} داشته‌ایم.")
    wd = C.weekday_averages(days)
    if any(wd):
        best = max(range(7), key=lambda i: wd[i])
        worst = min((i for i in range(7) if wd[i] > 0), key=lambda i: wd[i], default=None)
        out.append(f"بهترین روز هفته {jalali.WEEKDAYS[best]} است.")
        if worst is not None and worst != best:
            out.append(f"ضعیف‌ترین روز هفته {jalali.WEEKDAYS[worst]} است.")
    if summary.best_day:
        out.append(f"بهترین روز ماه {jalali.format_fa(summary.best_day[0])} با فروش {money(summary.best_day[1], unit)} بود.")
    ranked = sorted([s for s in summary.sellers if s.amount > 0], key=lambda s: -s.amount)
    if ranked:
        top = ranked[0]
        out.append(f"{top.name} با سهم {top.share*100:.0f}٪ بیشترین فروش ماه را داشت.")
        best_avg = max((s for s in ranked if s.customers), key=lambda s: s.avg_per_customer, default=None)
        if best_avg and best_avg.seller_id != top.seller_id:
            out.append(f"{best_avg.name} بالاترین میانگین فروش به ازای هر مشتری را دارد.")
    if summary.total_glass and summary.gross_sales:
        out.append(f"کسری شیشه {summary.total_glass/summary.gross_sales*100:.1f}٪ از فروش ناخالص ماه است.")
    if target:
        pct = summary.total_sales / target * 100
        out.append(f"{pct:.0f}٪ هدف ماهانه محقق شده است." if pct < 100 else "هدف ماهانه محقق شد. 🎯")
    return out
