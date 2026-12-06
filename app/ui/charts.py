"""Charts built with Qt Charts (PySide6.QtCharts).

Why Qt Charts: it ships with PySide6 (no extra numpy/matplotlib in the exe -> smaller & faster start),
it renders text through Qt itself so Persian shaping/RTL works with the embedded Vazirmatn font
without arabic-reshaper / python-bidi, and it gives built-in animation, hover tooltips, and
easy light/dark theming. Every chart can be saved as PNG through QWidget.grab().
"""
from __future__ import annotations
from PySide6.QtCharts import (QAreaSeries, QBarCategoryAxis, QBarSeries, QBarSet, QChart, QChartView,
                              QHorizontalBarSeries, QLineSeries, QPieSeries, QScatterSeries, QValueAxis)
from PySide6.QtCore import QMargins, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QCursor, QFont, QGradient, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget
from app.core import jalali
from app.services import calculations as C
from app.ui import theme


ANIMATE = True      # switched off while rendering PDF/PNG exports


def _font(size=10, bold=False):
    f = QFont(theme.font_family(), size)
    f.setBold(bold)
    return f


def new_chart(pal, title="", legend=True) -> QChart:
    ch = QChart()
    ch.setAnimationOptions(QChart.SeriesAnimations if ANIMATE else QChart.NoAnimation)
    ch.setBackgroundBrush(QBrush(QColor(pal["surface"])))
    ch.setBackgroundPen(QPen(Qt.NoPen))
    ch.setBackgroundRoundness(10)
    ch.setMargins(QMargins(4, 4, 4, 4))
    ch.setTitle(title)
    ch.setTitleFont(_font(11, True))
    ch.setTitleBrush(QBrush(QColor(pal["text"])))
    ch.legend().setVisible(legend)
    ch.legend().setAlignment(Qt.AlignBottom)
    ch.legend().setFont(_font(9))
    ch.legend().setLabelColor(QColor(pal["text"]))
    return ch


def style_axis(ax, pal, title=""):
    ax.setLabelsFont(_font(9))
    ax.setLabelsBrush(QBrush(QColor(pal["muted"])))
    ax.setGridLineColor(QColor(pal["grid"]))
    ax.setLinePenColor(QColor(pal["border"]))
    if title:
        ax.setTitleText(title)
        ax.setTitleFont(_font(9))
        ax.setTitleBrush(QBrush(QColor(pal["muted"])))


def view(chart: QChart) -> QChartView:
    v = QChartView(chart)
    v.setRenderHint(QPainter.Antialiasing)
    v.setMinimumHeight(300)
    v.setLayoutDirection(Qt.LeftToRight)      # chart geometry itself stays LTR; text is shaped by Qt
    return v


def _tip(series, fmt):
    def h(point, state):
        if state:
            QToolTip.showText(QCursor.pos(), fmt(point))
        else:
            QToolTip.hideText()
    series.hovered.connect(h)


def _pen(color, w=2.5):
    p = QPen(QColor(color))
    p.setWidthF(w)
    p.setCapStyle(Qt.RoundCap)
    return p


def trend_chart(ctx, days: list[C.DayData], pal) -> QChartView:
    f = ctx.settings.unit_factor()
    ch = new_chart(pal, "روند فروش روزانه")
    line = QLineSeries()
    line.setName("فروش روز")
    line.setPen(_pen(pal["primary"], 3))
    pts = [(i + 1, d.total() * f, d.date) for i, d in enumerate(days) if d.has_data()]
    for x, y, _ in pts:
        line.append(x, y)
    base = QLineSeries()
    for x, _, _ in pts:
        base.append(x, 0)
    area = QAreaSeries(line, base)
    base.setParent(ch)          # QAreaSeries only points at `base`; keep it alive as long as the chart
    area._keep = (line, base)
    area.setName("")
    g = QLinearGradient(0, 0, 0, 1)
    g.setCoordinateMode(QGradient.ObjectMode)
    c1, c2 = QColor(pal["primary"]), QColor(pal["primary"])
    c1.setAlpha(110)
    c2.setAlpha(5)
    g.setColorAt(0, c1)
    g.setColorAt(1, c2)
    area.setBrush(QBrush(g))
    area.setPen(QPen(Qt.NoPen))
    ch.addSeries(area)
    ch.addSeries(line)
    avg = sum(y for _, y, _ in pts) / len(pts) if pts else 0
    if pts:
        al = QLineSeries()
        al.setName(f"میانگین ({ctx.num(round(avg))})")
        p = _pen(pal["warn"], 1.6)
        p.setStyle(Qt.DashLine)
        al.setPen(p)
        al.append(1, avg)
        al.append(max(len(days), 2), avg)
        ch.addSeries(al)
        best = max(pts, key=lambda t: t[1])
        worst = min(pts, key=lambda t: t[1])
        for (pt, name, col) in ((best, "بهترین روز", pal["accent"]), (worst, "بدترین روز", pal["danger"])):
            s = QScatterSeries()
            s.setName(name)
            s.setMarkerSize(12)
            s.setColor(QColor(col))
            s.setBorderColor(QColor(pal["surface"]))
            s.append(pt[0], pt[1])
            ch.addSeries(s)
    _tip(line, lambda p: next((f"{jalali.format_fa(dt)}\n{ctx.num(round(p.y()))} {ctx.unit}" for x, y, dt in pts if x == round(p.x())), ""))
    ax, ay = QValueAxis(), QValueAxis()
    ax.setRange(1, max(len(days), 2))
    ax.setTickCount(min(max(len(days), 2), 11))
    ax.setLabelFormat("%d")
    ay.setLabelFormat("%.0f")
    ay.setMin(0)
    style_axis(ax, pal, "روز")
    style_axis(ay, pal, ctx.unit)
    ch.addAxis(ax, Qt.AlignBottom)
    ch.addAxis(ay, Qt.AlignLeft)
    for s in ch.series():
        s.attachAxis(ax)
        s.attachAxis(ay)
    # hide the helper area/base legend entry
    ch.legend().markers(area)[0].setVisible(False)
    return view(ch)


def donut_chart(ctx, summary: C.MonthSummary, pal) -> QChartView:
    ch = new_chart(pal, "سهم هر فروشنده از فروش")
    s = QPieSeries()
    s.setHoleSize(0.5)
    for i, sl in enumerate(sorted([x for x in summary.sellers if x.amount > 0], key=lambda x: -x.amount)):
        part = s.append(sl.name, sl.amount)
        part.setColor(QColor(theme.SERIES[i % len(theme.SERIES)]))
        part.setBorderColor(QColor(pal["surface"]))
        part.setLabelVisible(sl.share > 0.06)
        part.setLabelColor(QColor(pal["text"]))
        part.setLabelFont(_font(9))
        part.setLabel(f"{sl.name} {ctx.digits(str(round(sl.share * 100)))}٪")
        part.hovered.connect(lambda state, p=part, sl=sl: (
            QToolTip.showText(QCursor.pos(), f"{sl.name}\n{ctx.money(sl.amount)}\nسهم: {sl.share*100:.1f}٪")
            if state else QToolTip.hideText(), p.setExploded(state)))
    ch.addSeries(s)
    ch.legend().setAlignment(Qt.AlignRight)
    return view(ch)


METRICS = {"فروش": "amount", "تعداد مشتری": "customers", "میانگین هر مشتری": "avg_per_customer"}


def sellers_bar(ctx, summary: C.MonthSummary, metric: str, pal) -> QChartView:
    f = ctx.settings.unit_factor()
    key = METRICS[metric]
    ch = new_chart(pal, f"مقایسه فروشنده‌ها - {metric}", legend=False)
    rows = sorted([s for s in summary.sellers], key=lambda s: getattr(s, key))
    bs = QBarSet(metric)
    bs.setColor(QColor(pal["primary"]))
    for s in rows:
        v = getattr(s, key)
        bs.append(v * f if key != "customers" else v)
    series = QHorizontalBarSeries()
    series.append(bs)
    series.setLabelsVisible(True)
    series.setLabelsFormat("@value")
    series.setLabelsPosition(QHorizontalBarSeries.LabelsOutsideEnd)
    series.hovered.connect(lambda st, i, b: QToolTip.showText(QCursor.pos(), f"{rows[i].name}\n{ctx.num(round(bs.at(i)))}") if st else QToolTip.hideText())
    ch.addSeries(series)
    cat = QBarCategoryAxis()
    cat.append([r.name for r in rows])
    style_axis(cat, pal)
    val = QValueAxis()
    val.setLabelFormat("%.0f")
    val.setMin(0)
    style_axis(val, pal, ctx.unit if key != "customers" else "نفر")
    ch.addAxis(cat, Qt.AlignLeft)
    ch.addAxis(val, Qt.AlignBottom)
    series.attachAxis(cat)
    series.attachAxis(val)
    return view(ch)


def weekday_chart(ctx, days, pal) -> QChartView:
    f = ctx.settings.unit_factor()
    avgs = C.weekday_averages(days)
    ch = new_chart(pal, "میانگین فروش بر اساس روز هفته", legend=False)
    bs = QBarSet("میانگین")
    bs.setColor(QColor(pal["accent"]))
    for v in avgs:
        bs.append(v * f)
    s = QBarSeries()
    s.append(bs)
    s.setBarWidth(0.6)
    s.hovered.connect(lambda st, i, b: QToolTip.showText(QCursor.pos(), f"{jalali.WEEKDAYS[i]}\n{ctx.num(round(avgs[i] * f))} {ctx.unit}") if st else QToolTip.hideText())
    ch.addSeries(s)
    cat = QBarCategoryAxis()
    cat.append(jalali.WEEKDAYS)
    style_axis(cat, pal)
    val = QValueAxis()
    val.setLabelFormat("%.0f")
    val.setMin(0)
    style_axis(val, pal, ctx.unit)
    ch.addAxis(cat, Qt.AlignBottom)
    ch.addAxis(val, Qt.AlignLeft)
    s.attachAxis(cat)
    s.attachAxis(val)
    return view(ch)


def compare_branches_chart(ctx, days_a, days_b, name_a, name_b, pal) -> QChartView:
    f = ctx.settings.unit_factor()
    ch = new_chart(pal, "مقایسه دو شعبه (فروش روزانه)")
    ax, ay = QValueAxis(), QValueAxis()
    n = max(len(days_a), len(days_b), 2)
    for name, days, col in ((name_a, days_a, pal["primary"]), (name_b, days_b, pal["warn"])):
        s = QLineSeries()
        s.setName(f"{name} ({ctx.money(sum(d.total() for d in days))})")
        s.setPen(_pen(col, 2.6))
        for i, d in enumerate(days):
            if d.has_data():
                s.append(i + 1, d.total() * f)
        _tip(s, lambda p, name=name: f"{name} - روز {ctx.digits(str(round(p.x())))}\n{ctx.num(round(p.y()))} {ctx.unit}")
        ch.addSeries(s)
    ax.setRange(1, n)
    ax.setTickCount(min(n, 11))
    ax.setLabelFormat("%d")
    ay.setLabelFormat("%.0f")
    ay.setMin(0)
    style_axis(ax, pal, "روز")
    style_axis(ay, pal, ctx.unit)
    ch.addAxis(ax, Qt.AlignBottom)
    ch.addAxis(ay, Qt.AlignLeft)
    for s in ch.series():
        s.attachAxis(ax)
        s.attachAxis(ay)
    return view(ch)


def year_chart(ctx, this_year: int, cur: list[float], prev: list[float], pal) -> QChartView:
    f = ctx.settings.unit_factor()
    ch = new_chart(pal, f"فروش ماهانه {ctx.digits(str(this_year))} و مقایسه با سال قبل")
    s = QBarSeries()
    b_prev, b_cur = QBarSet(ctx.digits(str(this_year - 1))), QBarSet(ctx.digits(str(this_year)))
    b_prev.setColor(QColor(pal["border"]))
    b_cur.setColor(QColor(pal["primary"]))
    for a, b in zip(prev, cur):
        b_prev.append(a * f)
        b_cur.append(b * f)
    s.append(b_prev)
    s.append(b_cur)

    def tip(st, i, bset):
        if not st:
            return QToolTip.hideText()
        g = C.growth_pct(cur[i], prev[i])
        gt = "—" if g is None else f"{'▲' if g >= 0 else '▼'} {abs(g):.0f}٪"
        QToolTip.showText(QCursor.pos(), f"{jalali.MONTHS[i]}\n{ctx.digits(str(this_year))}: {ctx.num(round(cur[i]*f))}\n"
                                         f"{ctx.digits(str(this_year-1))}: {ctx.num(round(prev[i]*f))}\nرشد سالانه: {gt}")
    s.hovered.connect(tip)
    ch.addSeries(s)
    cat = QBarCategoryAxis()
    cat.append(jalali.MONTHS)
    style_axis(cat, pal)
    val = QValueAxis()
    val.setLabelFormat("%.0f")
    val.setMin(0)
    style_axis(val, pal, ctx.unit)
    ch.addAxis(cat, Qt.AlignBottom)
    ch.addAxis(val, Qt.AlignLeft)
    s.attachAxis(cat)
    s.attachAxis(val)
    return view(ch)


def glass_chart(ctx, series: list[tuple[int, int, float]], pal) -> QChartView:
    f = ctx.settings.unit_factor()
    ch = new_chart(pal, "روند کسری شیشه در طول زمان", legend=False)
    line = QLineSeries()
    line.setPen(_pen(pal["danger"], 3))
    pts = QScatterSeries()
    pts.setColor(QColor(pal["danger"]))
    pts.setMarkerSize(9)
    for i, (y, m, v) in enumerate(series):
        line.append(i, v * f)
        pts.append(i, v * f)
    _tip(pts, lambda p: (lambda y, m, v: f"{jalali.MONTHS[m-1]} {ctx.digits(str(y))}\n{ctx.num(round(v*f))} {ctx.unit}")(*series[int(round(p.x()))]))
    ch.addSeries(line)
    ch.addSeries(pts)
    cat = QBarCategoryAxis()
    cat.append([f"{jalali.MONTHS[m-1][:4]} {ctx.digits(str(y))[-2:]}" for y, m, _ in series])
    style_axis(cat, pal)
    cat.setLabelsAngle(-60)
    val = QValueAxis()
    val.setLabelFormat("%.0f")
    val.setMin(0)
    style_axis(val, pal, ctx.unit)
    ch.addAxis(cat, Qt.AlignBottom)
    ch.addAxis(val, Qt.AlignLeft)
    for s in (line, pts):
        s.attachAxis(cat)
        s.attachAxis(val)
    return view(ch)


def cumulative_chart(ctx, days, target: float | None, pal) -> QChartView:
    f = ctx.settings.unit_factor()
    ch = new_chart(pal, "فروش تجمعی ماه نسبت به هدف")
    cum = C.cumulative(days)
    last = max((i for i, d in enumerate(days) if d.has_data()), default=-1)
    s = QLineSeries()
    s.setName("تجمعی")
    s.setPen(_pen(pal["primary"], 3))
    for i in range(last + 1):
        s.append(i + 1, cum[i] * f)
    ch.addSeries(s)
    n = max(len(days), 2)
    ymax = (cum[last] if last >= 0 else 0) * f
    if target:
        t = QLineSeries()
        t.setName(f"هدف ({ctx.money(target)})")
        p = _pen(pal["accent"], 2)
        p.setStyle(Qt.DashLine)
        t.setPen(p)
        t.append(1, target * f / n)
        t.append(n, target * f)
        ch.addSeries(t)
        ymax = max(ymax, target * f)
    _tip(s, lambda p: f"روز {ctx.digits(str(round(p.x())))}\n{ctx.num(round(p.y()))} {ctx.unit}")
    ax, ay = QValueAxis(), QValueAxis()
    ax.setRange(1, n)
    ax.setTickCount(min(n, 11))
    ax.setLabelFormat("%d")
    ay.setRange(0, ymax * 1.08 or 1)
    ay.setLabelFormat("%.0f")
    style_axis(ax, pal, "روز")
    style_axis(ay, pal, ctx.unit)
    ch.addAxis(ax, Qt.AlignBottom)
    ch.addAxis(ay, Qt.AlignLeft)
    for sr in ch.series():
        sr.attachAxis(ax)
        sr.attachAxis(ay)
    return view(ch)


class HeatmapWidget(QWidget):
    """Calendar heat-map: one cell per day, colour = sales intensity (شنبه on the right)."""
    def __init__(self, ctx, days, year, month, pal, parent=None):
        super().__init__(parent)
        self.ctx, self.days, self.year, self.month, self.pal = ctx, days, year, month, pal
        self.setMinimumHeight(300)
        self.setMouseTracking(True)
        self.cells: list[tuple[QRectF, C.DayData | None, int]] = []

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.pal
        p.fillRect(self.rect(), QColor(pal["surface"]))
        p.setPen(QColor(pal["text"]))
        p.setFont(_font(11, True))
        p.drawText(QRectF(0, 6, self.width(), 26), Qt.AlignCenter, f"نقشه‌ی گرمایی فروش {jalali.month_name(self.month)} {self.ctx.digits(str(self.year))}")
        first = jalali.weekday_index(self.year, self.month, 1)
        n = jalali.days_in_month(self.year, self.month)
        rows = (first + n + 6) // 7
        top, left = 62, 12
        cw = (self.width() - 2 * left) / 7
        ch = min(52, (self.height() - top - 10) / max(rows, 1))
        mx = max((d.total() for d in self.days if d.has_data()), default=0) or 1
        p.setFont(_font(9))
        p.setPen(QColor(pal["muted"]))
        for c in range(7):
            x = left + (6 - c) * cw
            p.drawText(QRectF(x, 36, cw, 22), Qt.AlignCenter, jalali.WEEKDAYS[c])
        self.cells = []
        by = {int(d.date[8:]): d for d in self.days}
        base, hi = QColor(pal["surface2"]), QColor(pal["primary"])
        for day in range(1, n + 1):
            idx = first + day - 1
            r, c = idx // 7, idx % 7
            rect = QRectF(left + (6 - c) * cw + 3, top + r * ch + 3, cw - 6, ch - 6)
            d = by.get(day)
            if d and d.has_data():
                t = max(0.0, min(1.0, d.total() / mx))
                col = QColor(int(base.red() + (hi.red() - base.red()) * t), int(base.green() + (hi.green() - base.green()) * t),
                             int(base.blue() + (hi.blue() - base.blue()) * t))
            else:
                col = base
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(rect, 8, 8)
            lum = col.red() * 0.3 + col.green() * 0.59 + col.blue() * 0.11
            p.setPen(QColor("#FFFFFF" if lum < 140 else pal["text"]))
            p.setFont(_font(9))
            p.drawText(rect, Qt.AlignCenter, self.ctx.digits(str(day)))
            self.cells.append((rect, d, day))

    def mouseMoveEvent(self, e):
        for rect, d, day in self.cells:
            if rect.contains(QPointF(e.position())):
                txt = f"{jalali.WEEKDAYS[jalali.weekday_index(self.year, self.month, day)]} {self.ctx.digits(str(day))} {jalali.month_name(self.month)}"
                txt += f"\n{self.ctx.money(d.total())}" if d and d.has_data() else "\nبدون داده"
                QToolTip.showText(QCursor.pos(), txt, self)
                return
        QToolTip.hideText()
