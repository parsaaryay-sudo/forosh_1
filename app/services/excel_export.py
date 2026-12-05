"""Excel (live formulas, RTL), and CSV export."""
from __future__ import annotations
import csv
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

from app.core import jalali

FONT = "Vazirmatn"
HEAD_FILL = PatternFill("solid", fgColor="1F3A5F")
FRI_FILL = PatternFill("solid", fgColor="FDECEA")
SUM_FILL = PatternFill("solid", fgColor="E8EEF7")
thin = Side(style="thin", color="C9D1DC")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
NUM = "#,##0"


def _style(c, bold=False, fill=None, color=None, fmt=None, align="center"):
    c.font = Font(name=FONT, bold=bold, color=color, size=10)
    c.alignment = Alignment(horizontal=align, vertical="center", readingOrder=2)
    c.border = BORDER
    if fill:
        c.fill = fill
    if fmt:
        c.number_format = fmt


def write_month_sheet(ws, branch_name: str, year: int, month: int, sellers: list[tuple[int, str]], days) -> None:
    """Layout (RTL): A=تاریخ B=روز  then [مبلغ, تعداد] per seller, then کسری شیشه, فروش روز."""
    ws.sheet_view.rightToLeft = True
    n = len(sellers)
    last_col = 2 + 2 * n + 2
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_col)
    ws["A1"] = f"فروش {branch_name} - {jalali.month_name(month)} {year}"
    ws["A1"].font = Font(name=FONT, bold=True, size=13)
    ws["A1"].alignment = Alignment(horizontal="center", readingOrder=2)
    heads = ["تاریخ", "روز"]
    for _, name in sellers:
        heads += [f"{name} - مبلغ", f"{name} - مشتری"]
    heads += ["کسری شیشه", "فروش روز"]
    for i, h in enumerate(heads, 1):
        c = ws.cell(row=2, column=i, value=h)
        _style(c, True, HEAD_FILL, "FFFFFF")
        ws.column_dimensions[L(i)].width = 14 if i > 2 else 12
    by_date = {d.date: d for d in days}
    first = 3
    dates = jalali.month_dates(year, month)
    amount_cols = [3 + 2 * i for i in range(n)]
    glass_col = 3 + 2 * n
    total_col = glass_col + 1
    for r, iso in enumerate(dates, first):
        y, m, d = jalali.parse_iso(iso)
        fri = jalali.weekday_index(y, m, d) == 6
        fill = FRI_FILL if fri else None
        _style(ws.cell(r, 1, f"{y}/{m:02d}/{d:02d}"), fill=fill)
        _style(ws.cell(r, 2, jalali.weekday_name(y, m, d)), fill=fill)
        dd = by_date.get(iso)
        for i, (sid, _) in enumerate(sellers):
            a, c = dd.entries.get(sid, (None, None)) if dd else (None, None)
            _style(ws.cell(r, 3 + 2 * i, a), fill=fill, fmt=NUM)
            _style(ws.cell(r, 4 + 2 * i, c), fill=fill, fmt=NUM)
        _style(ws.cell(r, glass_col, (dd.glass or None) if dd else None), fill=fill, fmt=NUM)
        amounts = "+".join(f"{L(c)}{r}" for c in amount_cols) or "0"
        _style(ws.cell(r, total_col, f"={amounts}-N({L(glass_col)}{r})"), True, fill, fmt=NUM)
    last = first + len(dates) - 1
    r = last + 1
    # totals row (live formulas)
    _style(ws.cell(r, 1, "جمع ماه"), True, SUM_FILL)
    _style(ws.cell(r, 2, ""), fill=SUM_FILL)
    for c in range(3, total_col + 1):
        _style(ws.cell(r, c, f"=SUM({L(c)}{first}:{L(c)}{last})"), True, SUM_FILL, fmt=NUM)
    # per-seller summary block
    r += 2
    for j, h in enumerate(["فروشنده", "جمع فروش", "جمع مشتری", "میانگین فروش هر مشتری",
                           "مبلغ حضور", "تعداد روز حضور", "میانگین فروش روزانه (روزهای حضور)"], 1):
        _style(ws.cell(r, j, h), True, HEAD_FILL, "FFFFFF")
    ws.column_dimensions["A"].width = 18
    total_rng = f"{L(total_col)}{first}:{L(total_col)}{last}"
    sum_first = r + 1
    for i, (sid, name) in enumerate(sellers):
        rr = r + 1 + i
        ac, cc = L(3 + 2 * i), L(4 + 2 * i)
        arng, crng = f"{ac}{first}:{ac}{last}", f"{cc}{first}:{cc}{last}"
        _style(ws.cell(rr, 1, name), True)
        _style(ws.cell(rr, 2, f"=SUM({arng})"), fmt=NUM)
        _style(ws.cell(rr, 3, f"=SUM({crng})"), fmt=NUM)
        _style(ws.cell(rr, 4, f"=IF(C{rr}=0,0,B{rr}/C{rr})"), fmt=NUM)
        _style(ws.cell(rr, 5, f'=SUMIFS({total_rng},{arng},"<>0",{arng},"<>")'), fmt=NUM)
        _style(ws.cell(rr, 6, f'=COUNTIFS({arng},"<>0",{arng},"<>")'), fmt=NUM)
        _style(ws.cell(rr, 7, f"=IF(F{rr}=0,0,B{rr}/F{rr})"), fmt=NUM)
    rr = r + 1 + n + 1
    labels = [("برآورد فروش ماه", f"=SUM({total_rng})"),
              ("جمع مشتری ماه", f"=SUM({L(4)}{sum_first}:{L(4)}{sum_first})" if False else f"=SUM(C{sum_first}:C{sum_first + n - 1})"),
              ("جمع کسری شیشه ماه", f"=SUM({L(glass_col)}{first}:{L(glass_col)}{last})")]
    for k, (lab, f) in enumerate(labels):
        _style(ws.cell(rr + k, 1, lab), True, SUM_FILL)
        _style(ws.cell(rr + k, 2, f), True, SUM_FILL, fmt=NUM)
    ws.freeze_panes = ws.cell(first, 3)


def export_month_xlsx(path: str, items: list[dict], year: int, month: int) -> None:
    """items: [{'branch': str, 'sellers': [(id, name)], 'days': [DayData]}]"""
    wb = Workbook()
    wb.remove(wb.active)
    for it in items:
        ws = wb.create_sheet(title=it["branch"][:31].replace("/", "-"))
        write_month_sheet(ws, it["branch"], year, month, it["sellers"], it["days"])
    wb.save(path)


def export_year_xlsx(path: str, items_by_month: dict[int, list[dict]], year: int) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    for m in range(1, 13):
        for it in items_by_month.get(m, []):
            title = f"{jalali.month_name(m)}-{it['branch']}"[:31].replace("/", "-")
            ws = wb.create_sheet(title=title)
            write_month_sheet(ws, it["branch"], year, m, it["sellers"], it["days"])
    if not wb.sheetnames:
        wb.create_sheet("خالی")
    wb.save(path)


def export_csv(path: str, rows) -> None:
    """Raw data: one row per (branch, date, seller)."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["branch", "date", "weekday", "seller", "amount", "customers", "glass_deduction", "note"])
        for r in rows:
            w.writerow(r)
