"""Aggregations across branches / months / years for dashboards and reports."""
from __future__ import annotations
from app.core import jalali
from app.services import calculations as C
from app.services.repository import Repository


class Analytics:
    def __init__(self, repo: Repository):
        self.repo = repo

    # branch_id None / 0  -> all active branches merged
    def _branch_ids(self, branch_id):
        return [branch_id] if branch_id else [b["id"] for b in self.repo.branches()]

    def seller_names(self, branch_id, ym_prefix: str | None = None) -> dict[int, str]:
        out = {}
        multi = not branch_id
        for bid in self._branch_ids(branch_id):
            bname = self.repo.db.one("SELECT name FROM branches WHERE id=?", (bid,))["name"]
            rows = self.repo.month_sellers(bid, ym_prefix) if ym_prefix else self.repo.sellers(bid)
            for r in rows:
                out[r["id"]] = f"{r['name']} ({bname})" if multi else r["name"]
        return out

    def days(self, branch_id, start: str, end: str) -> list[C.DayData]:
        merged: dict[str, C.DayData] = {}
        for bid in self._branch_ids(branch_id):
            for d in self.repo.load_days(bid, start, end):
                m = merged.get(d.date)
                if m is None:
                    merged[d.date] = C.DayData(d.date, d.glass, d.note, dict(d.entries))
                else:
                    m.glass += d.glass
                    m.entries.update(d.entries)
        return [merged[k] for k in sorted(merged)]

    def month_days(self, branch_id, year, month):
        ds = jalali.month_dates(year, month)
        return self.days(branch_id, ds[0], ds[-1])

    def month_summary(self, branch_id, year, month) -> C.MonthSummary:
        ym = f"{year:04d}-{month:02d}"
        return C.summarize_month(self.month_days(branch_id, year, month), self.seller_names(branch_id, ym))

    def range_summary(self, branch_id, start: str, end: str) -> C.MonthSummary:
        return C.summarize_month(self.days(branch_id, start, end), self.seller_names(branch_id))

    def year_monthly_totals(self, branch_id, year) -> list[float]:
        days = self.days(branch_id, f"{year:04d}-01-01", f"{year:04d}-12-31")
        out = [0.0] * 12
        for d in days:
            out[int(d.date[5:7]) - 1] += d.total()
        return out

    def year_monthly_glass(self, branch_id, year) -> list[float]:
        days = self.days(branch_id, f"{year:04d}-01-01", f"{year:04d}-12-31")
        out = [0.0] * 12
        for d in days:
            out[int(d.date[5:7]) - 1] += d.glass or 0
        return out

    def glass_series(self, branch_id, months_back: int = 18, upto: tuple[int, int] | None = None):
        y, m = upto or jalali.today()[:2]
        pts = []
        for _ in range(months_back):
            pts.append((y, m))
            y, m = jalali.prev_month(y, m)
        pts.reverse()
        cache: dict[int, list[float]] = {}
        out = []
        for yy, mm in pts:
            if yy not in cache:
                cache[yy] = self.year_monthly_glass(branch_id, yy)
            out.append((yy, mm, cache[yy][mm - 1]))
        return out
