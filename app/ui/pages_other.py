from __future__ import annotations
import os
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget, QHeaderView, QApplication)
from app.core import jalali
from app.db.database import Database, app_data_dir, backups_dir
from app.services import calculations as C
from app.services import excel_export, excel_import
from app.settings import UNIT_RIAL
from app.ui import charts, pdf_report, theme
from app.ui.widgets import Card, PeriodBar, button, h1
from app.version import APP_DISPLAY_NAME, APP_NAME, APP_VERSION


def _table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.verticalHeader().hide()
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.setLayoutDirection(Qt.RightToLeft)
    return t


def _item(text, align=Qt.AlignCenter, color=None):
    it = QTableWidgetItem(text)
    it.setTextAlignment(align)
    if color:
        it.setForeground(QColor(color))
    return it


class _Page(QWidget):
    def __init__(self, ctx, title):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        self.dirty = True
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(20, 16, 20, 16)
        self.root.setSpacing(12)
        self.root.addWidget(h1(title))
        ctx.bus.data_changed.connect(self._dirty)

    def _dirty(self):
        self.dirty = True
        if self.isVisible():
            self.refresh()

    def showEvent(self, e):
        super().showEvent(e)
        if hasattr(self, "bar"):
            self.bar.refresh_lists()
        if self.dirty:
            self.refresh()


# ---------------------------------------------------------------- monthly report
class ReportPage(_Page):
    def __init__(self, ctx):
        super().__init__(ctx, "گزارش ماهانه")
        self.bar = PeriodBar(ctx, show_range=False)
        self.root.addWidget(self.bar)
        self.bar.changed.connect(self.refresh)
        row = QHBoxLayout()
        self.b_xlsx = button("خروجی اکسل این ماه", True)
        self.b_pdf = button("خروجی PDF (با نمودار)")
        row.addWidget(self.b_xlsx)
        row.addWidget(self.b_pdf)
        row.addStretch()
        self.root.addLayout(row)
        self.table = _table(["فروشنده", "جمع فروش", "جمع مشتری", "میانگین فروش هر مشتری", "مبلغ حضور",
                             "روز حضور", "میانگین فروش روزانه (روزهای حضور)", "سهم"])
        self.root.addWidget(self.table, 1)
        self.totals = QLabel("")
        self.totals.setObjectName("h1")
        self.totals.setWordWrap(True)
        self.root.addWidget(self.totals)
        self.b_xlsx.clicked.connect(self.export_xlsx)
        self.b_pdf.clicked.connect(self.export_pdf)

    def refresh(self):
        self.dirty = False
        c, p = self.ctx, self.ctx.period
        s = c.analytics.month_summary(p.branch_id, p.year, p.month)
        self.table.setRowCount(len(s.sellers))
        for i, sl in enumerate(s.sellers):
            vals = [sl.name, c.money(sl.amount, False), c.num(sl.customers), c.money(sl.avg_per_customer, False),
                    c.money(sl.presence_amount, False), c.num(sl.presence_days), c.money(sl.avg_daily, False),
                    c.digits(f"{sl.share*100:.0f}٪")]
            for j, v in enumerate(vals):
                self.table.setItem(i, j, _item(v))
        self.totals.setText(f"برآورد فروش ماه: {c.money(s.total_sales)}   |   جمع مشتری: {c.num(s.total_customers)}   |   "
                            f"جمع کسری شیشه: {c.money(s.total_glass)}")

    def _items(self, branch_ids, year, month):
        out = []
        for b in branch_ids:
            bn = self.ctx.repo.db.one("SELECT name FROM branches WHERE id=?", (b,))["name"]
            sellers = [(r["id"], r["name"]) for r in self.ctx.repo.month_sellers(b, f"{year:04d}-{month:02d}")]
            out.append({"branch": bn, "sellers": sellers, "days": self.ctx.repo.load_month(b, year, month)})
        return out

    def export_xlsx(self):
        p = self.ctx.period
        ids = [p.branch_id] if p.branch_id else [b["id"] for b in self.ctx.repo.branches()]
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره اکسل", f"فروش-{p.year}-{p.month:02d}.xlsx", "Excel (*.xlsx)")
        if path:
            excel_export.export_month_xlsx(path, self._items(ids, p.year, p.month), p.year, p.month)
            QMessageBox.information(self, "انجام شد", "فایل اکسل ساخته شد.")

    def export_pdf(self):
        p = self.ctx.period
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره PDF", f"گزارش-{p.year}-{p.month:02d}.pdf", "PDF (*.pdf)")
        if path:
            pdf_report.export_month_pdf(self.ctx, path, p.branch_id, p.year, p.month)
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))


# ---------------------------------------------------------------- year comparison
class ComparePage(_Page):
    def __init__(self, ctx):
        super().__init__(ctx, "مقایسه‌ی سال‌ها")
        self.bar = PeriodBar(ctx, show_range=False)
        self.bar.month.setEnabled(False)
        self.root.addWidget(self.bar)
        self.bar.changed.connect(self.refresh)
        self.chart_host = QVBoxLayout()
        self.root.addLayout(self.chart_host, 3)
        self.table = _table(["ماه", "سال جاری", "همان ماه سال قبل", "رشد سالانه"])
        self.root.addWidget(self.table, 2)
        self.chart = None

    def refresh(self):
        self.dirty = False
        c, p = self.ctx, self.ctx.period
        pal = theme.palette(c.settings["theme"])
        cur = c.analytics.year_monthly_totals(p.branch_id, p.year)
        prev = c.analytics.year_monthly_totals(p.branch_id, p.year - 1)
        if self.chart:
            self.chart_host.removeWidget(self.chart)
            self.chart.deleteLater()
        self.chart = charts.year_chart(c, p.year, cur, prev, pal)
        self.chart_host.addWidget(self.chart)
        self.table.setRowCount(12)
        for i in range(12):
            g = C.growth_pct(cur[i], prev[i])
            gt, col = ("—", None) if g is None else (c.digits(f"{'▲' if g >= 0 else '▼'} {abs(g):.1f}٪"), pal["accent"] if g >= 0 else pal["danger"])
            for j, (v, cl) in enumerate(((jalali.MONTHS[i], None), (c.money(cur[i], False), None), (c.money(prev[i], False), None), (gt, col))):
                self.table.setItem(i, j, _item(v, color=cl))


# ---------------------------------------------------------------- sellers & branches
class SellersPage(_Page):
    def __init__(self, ctx):
        super().__init__(ctx, "فروشنده‌ها و شعبه‌ها")
        h = QHBoxLayout()
        self.root.addLayout(h, 1)
        cb = Card("شعبه‌ها")
        self.branches = QListWidget()
        cb.v.addWidget(self.branches)
        r = QHBoxLayout()
        for txt, fn in (("افزودن", self.add_branch), ("تغییر نام", self.rename_branch), ("فعال/غیرفعال", self.toggle_branch), ("حذف", self.del_branch)):
            b = button(txt)
            b.clicked.connect(fn)
            r.addWidget(b)
        cb.v.addLayout(r)
        cs = Card("فروشنده‌های شعبه‌ی انتخاب‌شده")
        self.sellers = QListWidget()
        cs.v.addWidget(self.sellers)
        r2 = QHBoxLayout()
        for txt, fn in (("افزودن", self.add_seller), ("تغییر نام", self.rename_seller), ("فعال/غیرفعال", self.toggle_seller), ("حذف", self.del_seller)):
            b = button(txt)
            b.clicked.connect(fn)
            r2.addWidget(b)
        cs.v.addLayout(r2)
        h.addWidget(cb)
        h.addWidget(cs)
        self.root.addWidget(QLabel("نکته: فروشنده‌ی غیرفعال به ماه‌های جدید منتقل نمی‌شود ولی داده‌ی قبلی او حفظ می‌شود. حذف فروشنده، تمام داده‌های او را پاک می‌کند."))
        self.branches.currentRowChanged.connect(self._load_sellers)

    def refresh(self):
        self.dirty = False
        cur = self._bid()
        self.branches.blockSignals(True)
        self.branches.clear()
        for b in self.ctx.repo.branches(only_active=False):
            it = QListWidgetItem(b["name"] + ("" if b["active"] else "  (غیرفعال)"))
            it.setData(Qt.UserRole, b["id"])
            self.branches.addItem(it)
            if b["id"] == cur:
                self.branches.setCurrentItem(it)
        self.branches.blockSignals(False)
        if self.branches.currentRow() < 0 and self.branches.count():
            self.branches.setCurrentRow(0)
        self._load_sellers()

    def _bid(self):
        it = self.branches.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _sid(self):
        it = self.sellers.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _load_sellers(self, *_):
        self.sellers.clear()
        b = self._bid()
        if b is None:
            return
        for s in self.ctx.repo.sellers(b):
            it = QListWidgetItem(s["name"] + ("" if s["active"] else "  (غیرفعال)"))
            it.setData(Qt.UserRole, s["id"])
            self.sellers.addItem(it)

    def _ask(self, title, default=""):
        t, ok = QInputDialog.getText(self, title, "نام:", text=default)
        return t.strip() if ok and t.strip() else None

    def add_branch(self):
        n = self._ask("شعبه‌ی جدید")
        if n:
            b = self.ctx.repo.add_branch(n)
            y, m = self.ctx.period.year, self.ctx.period.month
            self.ctx.repo.ensure_month(b, y, m)
            self.ctx.changed()

    def rename_branch(self):
        b = self._bid()
        n = b and self._ask("تغییر نام شعبه", self.branches.currentItem().text().split("  (")[0])
        if n:
            self.ctx.repo.rename_branch(b, n)
            self.ctx.changed()

    def toggle_branch(self):
        b = self._bid()
        if b:
            row = self.ctx.repo.db.one("SELECT active FROM branches WHERE id=?", (b,))
            self.ctx.repo.set_branch_active(b, not row["active"])
            self.ctx.changed()

    def del_branch(self):
        b = self._bid()
        if b and QMessageBox.warning(self, "حذف شعبه", "شعبه با تمام فروشنده‌ها و داده‌هایش حذف می‌شود. ادامه می‌دهید؟",
                                     QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            self.ctx.repo.db.backup(tag="before-delete")
            self.ctx.repo.delete_branch(b)
            self.ctx.changed()

    def add_seller(self):
        b = self._bid()
        n = b and self._ask("فروشنده‌ی جدید")
        if n:
            sid = self.ctx.repo.add_seller(b, n)
            p = self.ctx.period
            self.ctx.repo.add_month_seller(b, p.ym, sid)
            self.ctx.changed()

    def rename_seller(self):
        s = self._sid()
        n = s and self._ask("تغییر نام فروشنده", self.sellers.currentItem().text().split("  (")[0])
        if n:
            self.ctx.repo.rename_seller(s, n)
            self.ctx.changed()

    def toggle_seller(self):
        s = self._sid()
        if s:
            row = self.ctx.repo.db.one("SELECT active FROM sellers WHERE id=?", (s,))
            self.ctx.repo.set_seller_active(s, not row["active"])
            self.ctx.changed()

    def del_seller(self):
        s = self._sid()
        if s and QMessageBox.warning(self, "حذف فروشنده", "تمام داده‌ی ثبت‌شده‌ی این فروشنده حذف می‌شود. (پیشنهاد: به‌جای حذف، غیرفعال کنید.) ادامه؟",
                                     QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            self.ctx.repo.db.backup(tag="before-delete")
            self.ctx.repo.delete_seller(s)
            self.ctx.changed()


# ---------------------------------------------------------------- import preview
class ImportPreviewDialog(QDialog):
    def __init__(self, plan, parent=None):
        super().__init__(parent)
        self.plan = plan
        self.setWindowTitle("پیش‌نمایش ورود از اکسل")
        self.resize(900, 640)
        self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("نام شعبه و فروشنده‌ها را تأیید یا اصلاح کنید. ستون‌های بدون نام واقعی (مثل Column1) را حذف یا نام‌گذاری کنید."))
        self.tabs = QTabWidget()
        v.addWidget(self.tabs, 1)
        self.widgets = []
        for sp in plan.sheets:
            w = QWidget()
            l = QVBoxLayout(w)
            top = QHBoxLayout()
            inc = QCheckBox("وارد شود")
            inc.setChecked(sp.include)
            bn = QLineEdit(sp.branch_name)
            top.addWidget(inc)
            top.addWidget(QLabel("نام شعبه:"))
            top.addWidget(bn, 1)
            l.addLayout(top)
            t = QTableWidget(len(sp.sellers), 4)
            t.setHorizontalHeaderLabels(["وارد شود", "عنوان ستون در اکسل", "نام فروشنده", "داده دارد؟"])
            t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            for i, s in enumerate(sp.sellers):
                ci = QTableWidgetItem()
                ci.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                ci.setCheckState(Qt.Checked if s.include else Qt.Unchecked)
                t.setItem(i, 0, ci)
                t.setItem(i, 1, _item(s.raw_name or "(خالی)", color="#B7791F" if s.placeholder else None))
                t.setItem(i, 2, QTableWidgetItem(s.name))
                t.setItem(i, 3, _item("بله" if s.has_data else "خیر"))
                t.item(i, 1).setFlags(Qt.ItemIsEnabled)
                t.item(i, 3).setFlags(Qt.ItemIsEnabled)
            l.addWidget(t)
            rep = QPlainTextEdit()
            rep.setReadOnly(True)
            lines = [f"⚠ {i}" for i in sp.issues] + [f"• {w_.date}: {w_.message}" for w_ in sp.warnings]
            rep.setPlainText("\n".join(lines) if lines else "✓ مشکلی پیدا نشد.")
            l.addWidget(QLabel(f"گزارش داده‌ی مشکوک ({len(lines)} مورد) - فقط اطلاع‌رسانی است و مانع ذخیره نمی‌شود:"))
            l.addWidget(rep, 1)
            self.tabs.addTab(w, sp.sheet_name)
            self.widgets.append((inc, bn, t))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("ذخیره در برنامه")
        bb.button(QDialogButtonBox.Cancel).setText("انصراف")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _ok(self):
        for sp, (inc, bn, t) in zip(self.plan.sheets, self.widgets):
            sp.include = inc.isChecked()
            sp.branch_name = bn.text().strip() or sp.branch_name
            for i, s in enumerate(sp.sellers):
                s.include = t.item(i, 0).checkState() == Qt.Checked
                s.name = t.item(i, 2).text().strip() or s.name
        self.accept()


# ---------------------------------------------------------------- import / export / backup
class DataIOPage(_Page):
    def __init__(self, ctx):
        super().__init__(ctx, "ورود / خروج داده")
        g = QGridLayout()
        g.setSpacing(14)
        self.root.addLayout(g)
        c1 = Card("ورود از اکسل")
        c1.v.addWidget(QLabel("فایل اکسل با ساختار فعلی (هر شیت = یک شعبه) را انتخاب کنید. فرمول‌ها اجرا نمی‌شوند و محاسبات توسط برنامه انجام می‌شود."))
        b = button("وارد کردن از اکسل…", True)
        b.clicked.connect(self.do_import)
        c1.v.addWidget(b)
        c2 = Card("خروجی")
        for txt, fn in (("اکسل ماه جاری", self.x_month), ("اکسل کل سال", self.x_year), ("PDF گزارش ماهانه", self.x_pdf), ("CSV داده‌ی خام", self.x_csv)):
            bb = button(txt)
            bb.clicked.connect(fn)
            c2.v.addWidget(bb)
        c3 = Card("پشتیبان‌گیری")
        self.bk_info = QLabel("")
        c3.v.addWidget(self.bk_info)
        r = QHBoxLayout()
        b1, b2, b3 = button("پشتیبان‌گیری الان", True), button("بازیابی (Restore)…"), button("باز کردن پوشه‌ی پشتیبان")
        b1.clicked.connect(self.do_backup)
        b2.clicked.connect(self.do_restore)
        b3.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(backups_dir()))))
        for x in (b1, b2, b3):
            r.addWidget(x)
        c3.v.addLayout(r)
        g.addWidget(c1, 0, 0)
        g.addWidget(c2, 0, 1)
        g.addWidget(c3, 1, 0, 1, 2)
        self.root.addStretch()

    def refresh(self):
        self.dirty = False
        bks = Database.list_backups()
        self.bk_info.setText(f"تعداد نسخه‌های پشتیبان: {self.ctx.digits(str(len(bks)))}  (روزانه خودکار، ۳۰ نسخه‌ی آخر نگه‌داشته می‌شود)")

    def do_import(self):
        path, _ = QFileDialog.getOpenFileName(self, "انتخاب فایل اکسل", "", "Excel (*.xlsx *.xlsm)")
        if not path:
            return
        pw = None
        while True:
            try:
                plan = excel_import.read_workbook(path, pw)
                break
            except excel_import.PasswordRequired:
                pw, ok = QInputDialog.getText(self, "فایل رمزدار", "رمز فایل اکسل را وارد کنید:", QLineEdit.Password)
                if not ok:
                    return
            except excel_import.WrongPassword:
                pw, ok = QInputDialog.getText(self, "رمز اشتباه", "رمز اشتباه بود. دوباره وارد کنید:", QLineEdit.Password)
                if not ok:
                    return
            except Exception as e:
                import logging
                logging.exception("import failed")
                QMessageBox.critical(self, "خطا", f"خواندن فایل ممکن نشد:\n{e}")
                return
        dlg = ImportPreviewDialog(plan, self)
        if dlg.exec():
            st = excel_import.apply_import(self.ctx.repo, plan)
            self.ctx.changed()
            QMessageBox.information(self, "انجام شد", f"{st['branches']} شعبه، {st['sellers']} فروشنده، {st['days']} روز و {st['entries']} ورودی ذخیره شد.\n(پیش از ورود، یک نسخه‌ی پشتیبان گرفته شد.)")

    def _ids(self):
        p = self.ctx.period
        return [p.branch_id] if p.branch_id else [b["id"] for b in self.ctx.repo.branches()]

    def _items(self, y, m):
        out = []
        for b in self._ids():
            bn = self.ctx.repo.db.one("SELECT name FROM branches WHERE id=?", (b,))["name"]
            sellers = [(r["id"], r["name"]) for r in self.ctx.repo.month_sellers(b, f"{y:04d}-{m:02d}")]
            out.append({"branch": bn, "sellers": sellers, "days": self.ctx.repo.load_month(b, y, m)})
        return out

    def x_month(self):
        p = self.ctx.period
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره", f"فروش-{p.year}-{p.month:02d}.xlsx", "Excel (*.xlsx)")
        if path:
            excel_export.export_month_xlsx(path, self._items(p.year, p.month), p.year, p.month)
            QMessageBox.information(self, "انجام شد", "ذخیره شد.")

    def x_year(self):
        p = self.ctx.period
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره", f"فروش-{p.year}.xlsx", "Excel (*.xlsx)")
        if path:
            excel_export.export_year_xlsx(path, {m: self._items(p.year, m) for m in range(1, 13)}, p.year)
            QMessageBox.information(self, "انجام شد", "ذخیره شد.")

    def x_pdf(self):
        p = self.ctx.period
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره", f"گزارش-{p.year}-{p.month:02d}.pdf", "PDF (*.pdf)")
        if path:
            pdf_report.export_month_pdf(self.ctx, path, p.branch_id, p.year, p.month)
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def x_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره", "sales-raw.csv", "CSV (*.csv)")
        if not path:
            return
        rows = self.ctx.repo.db.query(
            """SELECT b.name bn, r.date, s.name sn, e.amount, e.customers, r.glass_deduction, r.note
               FROM daily_records r JOIN branches b ON b.id=r.branch_id
               LEFT JOIN seller_entries e ON e.record_id=r.id LEFT JOIN sellers s ON s.id=e.seller_id
               WHERE e.id IS NOT NULL OR r.glass_deduction<>0 OR r.note<>'' ORDER BY b.name, r.date, s.sort_order""")
        data = []
        for r in rows:
            y, m, d = jalali.parse_iso(r["date"])
            data.append([r["bn"], r["date"], jalali.weekday_name(y, m, d), r["sn"] or "", r["amount"] if r["amount"] is not None else "",
                         r["customers"] if r["customers"] is not None else "", r["glass_deduction"], r["note"]])
        excel_export.export_csv(path, data)
        QMessageBox.information(self, "انجام شد", f"{len(data)} ردیف ذخیره شد.")

    def do_backup(self):
        p = self.ctx.db.backup()
        self.refresh()
        QMessageBox.information(self, "پشتیبان", f"ساخته شد:\n{p}")

    def do_restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "انتخاب نسخه‌ی پشتیبان", str(backups_dir()), "Database (*.db)")
        if path and QMessageBox.warning(self, "بازیابی", "داده‌ی فعلی با این نسخه جایگزین می‌شود (از داده‌ی فعلی هم یک نسخه گرفته می‌شود). ادامه؟",
                                        QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            self.ctx.db.restore(path)
            self.ctx.changed()
            QMessageBox.information(self, "انجام شد", "بازیابی انجام شد.")


# ---------------------------------------------------------------- settings
class SettingsPage(_Page):
    def __init__(self, ctx, main_window):
        super().__init__(ctx, "تنظیمات")
        self.mw = main_window
        c = Card("ظاهر و واحدها")
        f = QFormLayout()
        self.theme = QCheckBox("تم تیره")
        self.theme.setChecked(ctx.settings["theme"] == "dark")
        self.theme.toggled.connect(lambda on: main_window.set_theme("dark" if on else "light"))
        self.data_unit, self.disp_unit = QComboBox(), QComboBox()
        for cb, key in ((self.data_unit, "data_unit"), (self.disp_unit, "display_unit")):
            cb.addItems(list(UNIT_RIAL))
            cb.setCurrentText(ctx.settings[key])
            cb.currentTextChanged.connect(lambda t, k=key: (ctx.settings.__setitem__(k, t), ctx.changed()))
        self.digits = QCheckBox("نمایش اعداد فارسی")
        self.digits.setChecked(ctx.settings["fa_digits"])
        self.digits.toggled.connect(lambda on: (ctx.settings.__setitem__("fa_digits", on), ctx.changed()))
        self.outl = QDoubleSpinBox()
        self.outl.setRange(1.5, 100)
        self.outl.setValue(ctx.settings["outlier_factor"])
        self.outl.valueChanged.connect(lambda v: (ctx.settings.__setitem__("outlier_factor", v), ctx.changed()))
        f.addRow(self.theme)
        f.addRow("واحدی که اعداد با آن وارد می‌شوند", self.data_unit)
        f.addRow("واحد نمایش پول", self.disp_unit)
        f.addRow(self.digits)
        f.addRow("هشدار مبلغ غیرمعمول (چند برابر میانگین)", self.outl)
        c.v.addLayout(f)
        self.root.addWidget(c)

        c2 = Card("قفل برنامه")
        self.lock_state = QLabel("")
        c2.v.addWidget(self.lock_state)
        r = QHBoxLayout()
        b1, b2 = button("تنظیم / تغییر رمز", True), button("حذف رمز")
        b1.clicked.connect(self.set_pw)
        b2.clicked.connect(self.rm_pw)
        r.addWidget(b1)
        r.addWidget(b2)
        r.addStretch()
        c2.v.addLayout(r)
        self.root.addWidget(c2)

        c3 = Card("درباره")
        c3.v.addWidget(QLabel(f"{APP_DISPLAY_NAME}  —  نسخه‌ی {APP_VERSION}"))
        c3.v.addWidget(QLabel(f"داده‌ها: {app_data_dir()}"))
        ob = button("باز کردن پوشه‌ی داده و لاگ")
        ob.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(app_data_dir()))))
        c3.v.addWidget(ob)
        c3.v.addWidget(QLabel("این برنامه کاملاً آفلاین است و هیچ داده‌ای ارسال نمی‌کند."))
        self.root.addWidget(c3)
        self.root.addStretch()
        self.refresh()

    def refresh(self):
        self.dirty = False
        self.lock_state.setText("قفل فعال است." if self.ctx.settings.has_password() else "قفل غیرفعال است.")

    def set_pw(self):
        a, ok = QInputDialog.getText(self, "رمز جدید", "رمز عبور:", QLineEdit.Password)
        if ok and a:
            b, ok2 = QInputDialog.getText(self, "تکرار رمز", "رمز را دوباره وارد کنید:", QLineEdit.Password)
            if ok2 and a == b:
                self.ctx.settings.set_password(a)
                self.refresh()
            elif ok2:
                QMessageBox.warning(self, "خطا", "رمزها یکسان نیستند.")

    def rm_pw(self):
        if self.ctx.settings.has_password():
            a, ok = QInputDialog.getText(self, "حذف رمز", "رمز فعلی:", QLineEdit.Password)
            if ok and self.ctx.settings.check_password(a):
                self.ctx.settings.set_password(None)
                self.refresh()
            elif ok:
                QMessageBox.warning(self, "خطا", "رمز اشتباه است.")
