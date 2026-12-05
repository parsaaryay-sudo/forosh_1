from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit,
                               QMessageBox, QSpinBox, QVBoxLayout)
from app.core import jalali


class NewPeriodDialog(QDialog):
    """دکمه‌ی «ایجاد ماه/سال جدید»: builds the day rows for a month or a whole year."""
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("ایجاد ماه / سال جدید")
        self.setLayoutDirection(Qt.RightToLeft)
        f = QFormLayout()
        self.branch = QComboBox()
        self.branch.addItem("همه‌ی شعبه‌ها", 0)
        for b in ctx.repo.branches():
            self.branch.addItem(b["name"], b["id"])
        self.year = QSpinBox()
        self.year.setRange(1300, 1600)
        self.year.setValue(ctx.period.year)
        self.month = QComboBox()
        for i, n in enumerate(jalali.MONTHS):
            self.month.addItem(n, i + 1)
        self.month.setCurrentIndex(ctx.period.month - 1)
        self.whole = QCheckBox("کل سال (۱۲ ماه)")
        self.whole.toggled.connect(lambda on: self.month.setEnabled(not on))
        f.addRow("شعبه", self.branch)
        f.addRow("سال", self.year)
        f.addRow("ماه", self.month)
        f.addRow("", self.whole)
        v = QVBoxLayout(self)
        v.addLayout(f)
        v.addWidget(QLabel("فروشنده‌های فعال ماه قبل به ماه جدید منتقل می‌شوند."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _ok(self):
        ids = [self.branch.currentData()] if self.branch.currentData() else [b["id"] for b in self.ctx.repo.branches()]
        y = self.year.value()
        for b in ids:
            if self.whole.isChecked():
                self.ctx.repo.ensure_year(b, y)
            else:
                self.ctx.repo.ensure_month(b, y, self.month.currentData())
        self.ctx.period.year = y
        if not self.whole.isChecked():
            self.ctx.period.month = self.month.currentData()
        self.ctx.changed()
        self.accept()


class LockDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.s = settings
        self.setWindowTitle("ورود به برنامه")
        self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("رمز عبور را وارد کنید:"))
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setLayoutDirection(Qt.LeftToRight)
        v.addWidget(self.pw)
        self.err = QLabel("")
        self.err.setStyleSheet("color:#E5484D;")
        v.addWidget(self.err)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._check)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.pw.returnPressed.connect(self._check)

    def _check(self):
        if self.s.check_password(self.pw.text()):
            self.accept()
        else:
            self.err.setText("رمز اشتباه است")
            self.pw.clear()
