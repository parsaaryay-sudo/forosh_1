"""Monthly PDF report (with charts) via QPdfWriter + QPainter - no extra dependencies."""
from __future__ import annotations
from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen
from app.core import jalali
from app.services import calculations as C
from app.ui import charts, theme

PAL = theme.LIGHT


def export_month_pdf(ctx, path: str, branch_id: int, year: int, month: int):
    a = ctx.analytics
    ym = f"{year:04d}-{month:02d}"
    days = a.month_days(branch_id, year, month)
    names = a.seller_names(branch_id, ym)
    s = C.summarize_month(days, names)
    py, pm = jalali.prev_month(year, month)
    prev = a.month_summary(branch_id, py, pm)
    bname = "همه‌ی شعبه‌ها" if not branch_id else ctx.repo.db.one("SELECT name FROM branches WHERE id=?", (branch_id,))["name"]

    w = QPdfWriter(path)
    w.setResolution(120)
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Millimeter)
    w.setTitle(f"گزارش فروش {jalali.month_name(month)} {year}")
    p = QPainter(w)
    p.setLayoutDirection(Qt.RightToLeft)
    W, H = w.width(), w.height()
    ctx_digits = ctx.digits

    def font(sz, bold=False):
        f = QFont(theme.font_family(), sz)
        f.setBold(bold)
        return f

    y = 0
    p.setFont(font(20, True))
    p.setPen(QColor(PAL["text"]))
    p.drawText(QRectF(0, y, W, 60), Qt.AlignRight | Qt.AlignVCenter, ctx_digits(f"گزارش فروش {jalali.month_name(month)} {year} - {bname}"))
    y += 70
    p.setPen(QPen(QColor(PAL["primary"]), 4))
    p.drawLine(0, y, W, y)
    y += 20

    g = C.growth_pct(s.total_sales, prev.total_sales)
    kpis = [("جمع فروش", ctx.money(s.total_sales)),
            ("رشد نسبت به ماه قبل", "—" if g is None else ctx_digits(f"{g:+.1f}٪")),
            ("میانگین فروش روزانه", ctx.money(s.avg_daily_sales)),
            ("جمع مشتری", ctx.num(s.total_customers)),
            ("میانگین هر مشتری", ctx.money(s.avg_per_customer)),
            ("کسری شیشه", ctx.money(s.total_glass))]
    cw = W / 3
    for i, (t, v) in enumerate(kpis):
        r = QRectF(W - (i % 3 + 1) * cw + 6, y + (i // 3) * 120, cw - 12, 108)
        p.setPen(QPen(QColor(PAL["border"]), 2))
        p.setBrush(QColor(PAL["surface2"]))
        p.drawRoundedRect(r, 14, 14)
        p.setPen(QColor(PAL["muted"]))
        p.setFont(font(9))
        p.drawText(r.adjusted(10, 8, -10, 0), Qt.AlignRight | Qt.AlignTop, t)
        p.setPen(QColor(PAL["text"]))
        p.setFont(font(12, True))
        p.drawText(r.adjusted(10, 0, -10, -10), Qt.AlignRight | Qt.AlignBottom, v)
    y += 250

    # seller table
    heads = ["فروشنده", "جمع فروش", "مشتری", "میانگین/مشتری", "مبلغ حضور", "میانگین روزانه"]
    colw = [W * 0.22, W * 0.17, W * 0.1, W * 0.17, W * 0.17, W * 0.17]
    def row(vals, yy, bold=False, fill=None):
        x = W
        for v, cwid in zip(vals, colw):
            x -= cwid
            r = QRectF(x, yy, cwid, 44)
            if fill:
                p.fillRect(r, QColor(fill))
            p.setPen(QColor("#FFFFFF" if fill == PAL["primary"] else PAL["text"]))
            p.setFont(font(9, bold))
            p.drawText(r.adjusted(6, 0, -6, 0), Qt.AlignCenter, v)
        p.setPen(QPen(QColor(PAL["border"]), 1))
        p.drawLine(0, int(yy + 44), W, int(yy + 44))
    row(heads, y, True, PAL["primary"])
    y += 44
    for sl in s.sellers:
        row([sl.name, ctx.money(sl.amount, unit=False), ctx.num(sl.customers), ctx.money(sl.avg_per_customer, unit=False),
             ctx.money(sl.presence_amount, unit=False), ctx.money(sl.avg_daily, unit=False)], y)
        y += 44
    y += 24

    # charts: render offscreen without animation
    charts.ANIMATE = False
    try:
        items = [charts.trend_chart(ctx, days, PAL), charts.donut_chart(ctx, s, PAL),
                 charts.weekday_chart(ctx, days, PAL), charts.sellers_bar(ctx, s, "فروش", PAL)]
        hm = charts.HeatmapWidget(ctx, days, year, month, PAL)
        items.insert(2, hm)
        first = True
        for w_ in items:
            hgt = 560 if first else 520
            if y + hgt > H:
                w.newPage()
                y = 0
            w_.resize(int(W * 0.7), int(hgt * 0.7))
            pix = w_.grab()
            p.drawPixmap(QRectF(0, y, W, hgt).toRect(), pix)
            y += hgt + 16
            first = False
    finally:
        charts.ANIMATE = True
    p.end()
