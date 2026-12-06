from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QScrollArea,
                               QToolButton, QVBoxLayout, QWidget)
from app.core import jalali
from app.services import calculations as C
from app.services.insights import month_insights
from app.ui import charts, theme
from app.ui.widgets import Card, KpiCard, PeriodBar, fade_in, h1


class ChartCard(Card):
    def __init__(self, title: str, parent=None):
        super().__init__(title, parent, with_shadow=False)
        self.body = QVBoxLayout()
        self.v.addLayout(self.body)
        self.save_btn = QToolButton()
        self.save_btn.setText("ذخیره PNG")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_png)
        self.head.addWidget(self.save_btn)
        self.widget: QWidget | None = None

    def set_widget(self, w: QWidget):
        if self.widget is not None:
            self.body.removeWidget(self.widget)
            self.widget.deleteLater()
        self.widget = w
        self.body.addWidget(w)

    def save_png(self):
        if self.widget is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره نمودار", f"{self.title.text()}.png", "PNG (*.png)")
        if path:
            self.widget.grab().save(path, "PNG")


class DashboardPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.ctx = ctx
        self.dirty = True
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)
        root.addWidget(h1("داشبورد"))
        self.bar = PeriodBar(ctx)
        root.addWidget(self.bar)
        self.bar.changed.connect(self.refresh)
        ctx.bus.data_changed.connect(self._mark_dirty)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget()
        inner.setObjectName("page")
        self.lay = QVBoxLayout(inner)
        self.lay.setSpacing(14)
        scroll.setWidget(inner)
        root.addWidget(scroll, 1)

        kp = QGridLayout()
        kp.setSpacing(12)
        self.k_total = KpiCard("جمع فروش")
        self.k_growth = KpiCard("رشد نسبت به ماه قبل")
        self.k_avg = KpiCard("میانگین فروش روزانه")
        self.k_cust = KpiCard("جمع مشتری")
        self.k_per = KpiCard("میانگین فروش هر مشتری")
        self.k_best = KpiCard("بهترین روز")
        for i, k in enumerate((self.k_total, self.k_growth, self.k_avg, self.k_cust, self.k_per, self.k_best)):
            kp.addWidget(k, i // 3, i % 3)
        self.lay.addLayout(kp)

        self.ins = Card("بینش هوشمند")
        self.ins_label = QLabel("")
        self.ins_label.setWordWrap(True)
        self.ins.v.addWidget(self.ins_label)
        self.lay.addWidget(self.ins)

        self.c_trend = ChartCard("روند فروش روزانه")
        self.c_donut = ChartCard("سهم فروشنده‌ها")
        self.c_sellers = ChartCard("مقایسه‌ی فروشنده‌ها")
        self.metric_cb = QComboBox()
        self.metric_cb.addItems(list(charts.METRICS))
        self.c_sellers.head.insertWidget(1, self.metric_cb)
        self.metric_cb.currentIndexChanged.connect(self._sellers_chart)
        self.c_week = ChartCard("میانگین بر اساس روز هفته")
        self.c_heat = ChartCard("هیت‌مپ تقویمی")
        self.c_two = ChartCard("مقایسه‌ی دو شعبه")
        self.b1, self.b2 = QComboBox(), QComboBox()
        self.c_two.head.insertWidget(1, self.b1)
        self.c_two.head.insertWidget(2, self.b2)
        self.b1.currentIndexChanged.connect(self._two_chart)
        self.b2.currentIndexChanged.connect(self._two_chart)
        self.c_year = ChartCard("فروش سالانه")
        self.c_glass = ChartCard("کسری شیشه")
        self.c_cum = ChartCard("تجمعی نسبت به هدف")
        self.target = QDoubleSpinBox()
        self.target.setRange(0, 1e15)
        self.target.setDecimals(0)
        self.target.setGroupSeparatorShown(True)
        self.target.setSuffix(" هدف")
        self.target.setLayoutDirection(Qt.LeftToRight)
        self.c_cum.head.insertWidget(1, self.target)
        self._target_loading = False
        self.target.editingFinished.connect(self._save_target)

        self.lay.addWidget(self.c_trend)
        grid = QGridLayout()
        grid.setSpacing(14)
        cards = [self.c_donut, self.c_sellers, self.c_week, self.c_heat, self.c_two, self.c_cum, self.c_year, self.c_glass]
        for i, c in enumerate(cards):
            grid.addWidget(c, i // 2, i % 2)
        self.lay.addLayout(grid)
        self.lay.addStretch()
        ctx.bus.theme_changed.connect(self._mark_dirty)

    # ---------------------------------------------------------
    def _mark_dirty(self):
        self.dirty = True
        if self.isVisible():
            self.refresh()

    def showEvent(self, e):
        super().showEvent(e)
        self.bar.refresh_lists()
        if self.dirty:
            self.refresh()

    def _pal(self):
        return theme.palette(self.ctx.settings["theme"])

    def _period_days(self):
        p, a = self.ctx.period, self.ctx.analytics
        if p.range_on:
            return a.days(p.branch_id, p.start, p.end)
        return a.month_days(p.branch_id, p.year, p.month)

    def refresh(self):
        self.dirty = False
        ctx, p, a = self.ctx, self.ctx.period, self.ctx.analytics
        pal = self._pal()
        days = self._period_days()
        names = a.seller_names(p.branch_id, None if p.range_on else p.ym)
        s = C.summarize_month(days, names)
        self.summary, self.days = s, days
        # previous period for growth
        if p.range_on:
            prev_s = None
        else:
            py, pm = jalali.prev_month(p.year, p.month)
            prev_s = a.month_summary(p.branch_id, py, pm)
        ya = None if p.range_on else a.month_summary(p.branch_id, p.year - 1, p.month)

        self.k_total.set(ctx.money(s.total_sales), f"{ctx.num(s.active_days)} روز فعال")
        g = C.growth_pct(s.total_sales, prev_s.total_sales) if prev_s else None
        if g is None:
            self.k_growth.set("—", "داده‌ی ماه قبل موجود نیست")
        else:
            up = g >= 0
            self.k_growth.set(f"{'▲' if up else '▼'} {ctx.digits(f'{abs(g):.1f}')}٪", "نسبت به ماه قبل",
                              pal["accent"] if up else pal["danger"])
            self.k_growth.val.setStyleSheet(f"color:{pal['accent'] if up else pal['danger']};")
        self.k_avg.set(ctx.money(s.avg_daily_sales))
        self.k_cust.set(ctx.num(s.total_customers))
        self.k_per.set(ctx.money(s.avg_per_customer))
        if s.best_day:
            self.k_best.set(jalali.format_fa(s.best_day[0]) if not ctx.settings["fa_digits"] else ctx.digits(jalali.format_fa(s.best_day[0])),
                            ctx.money(s.best_day[1]))
        else:
            self.k_best.set("—")

        # insights
        if p.range_on:
            lines = ["برای بازه‌ی دلخواه، بینش ماهانه نمایش داده نمی‌شود."]
        else:
            lines = month_insights(p.year, p.month, days, None, s, prev_s, ya, names, ctx.unit,
                                   ctx.repo.get_target(p.branch_id, p.ym))
        self.ins_label.setText("<br>".join("• " + ctx.digits(l) for l in lines))

        # charts
        self.c_trend.set_widget(charts.trend_chart(ctx, days, pal))
        self.c_donut.set_widget(charts.donut_chart(ctx, s, pal))
        self._sellers_chart()
        self.c_week.set_widget(charts.weekday_chart(ctx, days, pal))
        if p.range_on:
            self.c_heat.set_widget(QLabel("هیت‌مپ فقط در حالت ماهانه نمایش داده می‌شود."))
        else:
            self.c_heat.set_widget(charts.HeatmapWidget(ctx, days, p.year, p.month, pal))
        self._fill_branch_combos()
        self._two_chart()
        cur = a.year_monthly_totals(p.branch_id, p.year)
        prev = a.year_monthly_totals(p.branch_id, p.year - 1)
        self.c_year.set_widget(charts.year_chart(ctx, p.year, cur, prev, pal))
        self.c_glass.set_widget(charts.glass_chart(ctx, a.glass_series(p.branch_id, 18, (p.year, p.month)), pal))
        self._target_loading = True
        t = ctx.repo.get_target(p.branch_id, p.ym) or 0
        self.target.setValue(t * ctx.settings.unit_factor())
        self._target_loading = False
        self.c_cum.set_widget(charts.cumulative_chart(ctx, days, t or None, pal))

    def _sellers_chart(self):
        if hasattr(self, "summary"):
            self.c_sellers.set_widget(charts.sellers_bar(self.ctx, self.summary, self.metric_cb.currentText(), self._pal()))

    def _fill_branch_combos(self):
        bs = self.ctx.repo.branches()
        for cb, idx in ((self.b1, 0), (self.b2, 1)):
            cb.blockSignals(True)
            cur = cb.currentData()
            cb.clear()
            for b in bs:
                cb.addItem(b["name"], b["id"])
            if cur is not None and cb.findData(cur) >= 0:
                cb.setCurrentIndex(cb.findData(cur))
            elif len(bs) > idx:
                cb.setCurrentIndex(idx)
            cb.blockSignals(False)

    def _two_chart(self):
        p, a = self.ctx.period, self.ctx.analytics
        if self.b1.count() == 0:
            return
        da = a.month_days(self.b1.currentData(), p.year, p.month)
        db = a.month_days(self.b2.currentData(), p.year, p.month)
        self.c_two.set_widget(charts.compare_branches_chart(self.ctx, da, db, self.b1.currentText(), self.b2.currentText(), self._pal()))

    def _save_target(self):
        if self._target_loading:
            return
        p = self.ctx.period
        f = self.ctx.settings.unit_factor()
        self.ctx.repo.set_target(p.branch_id, p.ym, self.target.value() / f if f else 0)
        self.refresh()
