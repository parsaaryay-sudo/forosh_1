from __future__ import annotations
import logging
import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QInputDialog, QLabel, QMainWindow,
                               QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget)
from app.db.database import Database
from app.paths import resource_path
from app.settings import Settings
from app.ui import theme
from app.ui.context import AppContext
from app.ui.dialogs import LockDialog
from app.ui.pages_daily import DailyPage
from app.ui.pages_dashboard import DashboardPage
from app.ui.pages_other import ComparePage, DataIOPage, ReportPage, SellersPage, SettingsPage
from app.ui.widgets import fade_in
from app.version import APP_DISPLAY_NAME, APP_VERSION

NAV = [("داشبورد", "mdi6.view-dashboard-outline"), ("ثبت روزانه", "mdi6.table-edit"),
       ("گزارش ماهانه", "mdi6.file-chart-outline"), ("مقایسه‌ی سال‌ها", "mdi6.chart-timeline-variant"),
       ("فروشنده‌ها و شعبه‌ها", "mdi6.account-group-outline"), ("ورود / خروج داده", "mdi6.swap-vertical"),
       ("تنظیمات", "mdi6.cog-outline")]


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{APP_DISPLAY_NAME} {APP_VERSION}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1360, 840)
        ico = resource_path("app", "assets", "icon.ico")
        self.setWindowIcon(QIcon(ico))

        central = QWidget()
        self.setCentralWidget(central)
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(220)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(12, 16, 12, 12)
        sv.setSpacing(4)
        brand = QLabel("🧴 " + APP_DISPLAY_NAME)
        brand.setObjectName("brand")
        sv.addWidget(brand)
        sv.addSpacing(10)
        self.stack = QStackedWidget()
        self.pages = [DashboardPage(ctx), DailyPage(ctx), ReportPage(ctx), ComparePage(ctx), SellersPage(ctx),
                      DataIOPage(ctx), SettingsPage(ctx, self)]
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        for i, ((title, ic), page) in enumerate(zip(NAV, self.pages)):
            b = QPushButton("  " + title)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b, i)
            self.nav_buttons.append(b)
            sv.addWidget(b)
            self.stack.addWidget(page)
        sv.addStretch()
        ver = QLabel(f"نسخه {APP_VERSION}")
        ver.setStyleSheet("color:#7886A3;")
        sv.addWidget(ver)
        self.group.idClicked.connect(self.goto)
        h.addWidget(side)
        h.addWidget(self.stack, 1)
        self.apply_theme(ctx.settings["theme"])
        self.goto(0)

    def goto(self, i: int):
        self.nav_buttons[i].setChecked(True)
        self.stack.setCurrentIndex(i)
        fade_in(self.pages[i])

    def apply_theme(self, name: str):
        p = theme.palette(name)
        QApplication.instance().setStyleSheet(theme.qss(p))
        for b, (_, ic) in zip(self.nav_buttons, NAV):
            b.setIcon(theme.icon(ic, p["sidebar_text"]))
        self.pages[1].apply_theme(name)

    def set_theme(self, name: str):
        self.ctx.settings["theme"] = name
        self.apply_theme(name)
        self.ctx.bus.theme_changed.emit()

    def closeEvent(self, e):
        try:
            self.ctx.db.close()
        finally:
            super().closeEvent(e)


def run() -> int:
    from app.logging_setup import setup_logging
    setup_logging()
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    app.setApplicationName("ParfumSales")
    fam = theme.load_fonts()
    app.setFont(QFont(fam, 10))
    settings = Settings()
    app.setStyleSheet(theme.qss(theme.palette(settings["theme"])))
    if settings.has_password():
        dlg = LockDialog(settings)
        if not dlg.exec():
            return 0
    db = Database()
    ctx = AppContext(db, settings)
    try:
        db.daily_backup_if_needed()                  # automatic daily backup, keeps last 30
    except Exception:
        logging.exception("daily backup failed")
    created = ctx.repo.ensure_current_month_all()    # new Jalali month -> rows are created automatically
    win = MainWindow(ctx)
    win.show()
    if not ctx.repo.branches(only_active=False):
        r = QMessageBox.question(win, "خوش آمدید", "هنوز شعبه‌ای ثبت نشده است.\nمی‌خواهید داده‌های اکسل فعلی را وارد کنید؟\n(«نه» = ساخت دستی شعبه)")
        win.goto(5 if r == QMessageBox.Yes else 4)
    return app.exec()
