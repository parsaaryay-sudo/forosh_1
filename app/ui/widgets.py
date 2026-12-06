from __future__ import annotations
from PySide6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget)
from app.core import jalali, numbers


def shadow(w: QWidget, strong: bool = False):
    e = QGraphicsDropShadowEffect(w)
    e.setBlurRadius(24 if strong else 16)
    e.setOffset(0, 3)
    e.setColor(QColor(0, 0, 0, 40))
    w.setGraphicsEffect(e)


def fade_in(w: QWidget, ms: int = 220):
    try:
        from PySide6.QtCharts import QChartView
        if w.findChildren(QChartView):     # QGraphicsView inside a graphics effect is unstable -> skip
            return
    except ImportError:
        pass
    eff = QGraphicsOpacityEffect(w)
    w.setGraphicsEffect(eff)
    a = QPropertyAnimation(eff, b"opacity", w)
    a.setDuration(ms)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.finished.connect(lambda: w.setGraphicsEffect(None))
    a.start(QPropertyAnimation.DeleteWhenStopped)
    w._fade = a


class Card(QFrame):
    def __init__(self, title: str = "", parent=None, with_shadow: bool = True):
        super().__init__(parent)
        self.setObjectName("card")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(16, 14, 16, 14)
        self.v.setSpacing(10)
        self.head = QHBoxLayout()
        self.title = QLabel(title)
        self.title.setObjectName("cardTitle")
        self.head.addWidget(self.title)
        self.head.addStretch()
        self.v.addLayout(self.head)
        if with_shadow:
            shadow(self)


class KpiCard(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("kpi")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(4)
        self.t = QLabel(title)
        self.t.setObjectName("kpiTitle")
        self.val = QLabel("—")
        self.val.setObjectName("kpiValue")
        self.sub = QLabel("")
        self.sub.setObjectName("muted")
        for w in (self.t, self.val, self.sub):
            v.addWidget(w)
        shadow(self)

    def set(self, value: str, sub: str = "", sub_color: str | None = None):
        self.val.setText(value)
        self.sub.setText(sub)
        self.sub.setStyleSheet(f"color:{sub_color};" if sub_color else "")


class Toast(QLabel):
    """Small non-blocking message shown at the bottom of a parent widget."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setStyleSheet("background:#1F2A44;color:white;padding:10px 18px;border-radius:12px;")
        self.hide()
        self._t = QTimer(self, singleShot=True, timeout=self.hide)

    def show_msg(self, text: str, ms: int = 3500, warn: bool = False):
        self.setStyleSheet(f"background:{'#B7791F' if warn else '#1F2A44'};color:white;padding:10px 18px;border-radius:12px;")
        self.setText(text)
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 24)
        self.show()
        self.raise_()
        self._t.start(ms)


class PeriodBar(QFrame):
    """Branch / year / month / custom range selector shared by pages."""
    changed = Signal()

    def __init__(self, ctx, show_range: bool = True, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("topbar")
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(10)
        self.branch = QComboBox()
        self.year = QComboBox()
        self.month = QComboBox()
        self.month.addItems([f"{i + 1} - {n}" for i, n in enumerate(jalali.MONTHS)])
        for lab, w in (("شعبه", self.branch), ("سال", self.year), ("ماه", self.month)):
            h.addWidget(QLabel(lab))
            h.addWidget(w)
        self.range_chk = QCheckBox("بازه‌ی دلخواه")
        self.start = QLineEdit()
        self.end = QLineEdit()
        for e, ph in ((self.start, "از 1405/09/01"), (self.end, "تا 1405/09/30")):
            e.setPlaceholderText(ph)
            e.setMaximumWidth(130)
            e.setLayoutDirection(Qt.LeftToRight)
            e.setEnabled(False)
        h.addSpacing(8)
        if show_range:
            h.addWidget(self.range_chk)
            h.addWidget(self.start)
            h.addWidget(self.end)
        h.addStretch()
        self.refresh_lists()
        self._wire()

    def refresh_lists(self):
        p = self.ctx.period
        for w in (self.branch, self.year, self.month):
            w.blockSignals(True)
        self.branch.clear()
        self.branch.addItem("همه‌ی شعبه‌ها", 0)
        for b in self.ctx.repo.branches():
            self.branch.addItem(b["name"], b["id"])
        self.year.clear()
        for y in self.ctx.repo.years():
            self.year.addItem(self.ctx.digits(str(y)), y)
        self.branch.setCurrentIndex(max(0, self.branch.findData(p.branch_id)))
        self.year.setCurrentIndex(max(0, self.year.findData(p.year)))
        self.month.setCurrentIndex(p.month - 1)
        for w in (self.branch, self.year, self.month):
            w.blockSignals(False)

    def _wire(self):
        for w in (self.branch, self.year, self.month):
            w.currentIndexChanged.connect(self._emit)
        self.range_chk.toggled.connect(self._range_toggled)
        self.start.editingFinished.connect(self._emit)
        self.end.editingFinished.connect(self._emit)

    def _range_toggled(self, on: bool):
        self.start.setEnabled(on)
        self.end.setEnabled(on)
        if on and not self.start.text():
            ds = jalali.month_dates(self.ctx.period.year, self.ctx.period.month)
            self.start.setText(ds[0].replace("-", "/"))
            self.end.setText(ds[-1].replace("-", "/"))
        self._emit()

    @staticmethod
    def _parse(txt: str) -> str | None:
        t = numbers.to_en_digits(txt).strip().replace("/", "-")
        try:
            y, m, d = (int(x) for x in t.split("-"))
            return jalali.iso(y, m, d) if jalali.is_valid(y, m, d) else None
        except ValueError:
            return None

    def _emit(self, *_):
        p = self.ctx.period
        p.branch_id = self.branch.currentData() or 0
        p.year = self.year.currentData() or p.year
        p.month = self.month.currentIndex() + 1
        p.range_on = self.range_chk.isChecked()
        if p.range_on:
            s, e = self._parse(self.start.text()), self._parse(self.end.text())
            if s and e and s <= e:
                p.start, p.end = s, e
            else:
                p.range_on = False
        self.ctx.settings["last_branch"] = p.branch_id
        self.ctx.bus.period_changed.emit()
        self.changed.emit()


def h1(text: str) -> QLabel:
    l = QLabel(text)
    l.setObjectName("h1")
    return l


def button(text: str, primary: bool = False, icon=None) -> QPushButton:
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    if icon is not None:
        b.setIcon(icon)
    b.setCursor(Qt.PointingHandCursor)
    return b
