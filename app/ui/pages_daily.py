from __future__ import annotations
from PySide6.QtCore import QModelIndex, QTimer, Qt
from PySide6.QtGui import QKeySequence, QShortcut, QGuiApplication
from PySide6.QtWidgets import (QAbstractItemDelegate, QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QStyledItemDelegate, QTableView, QVBoxLayout, QWidget, QMessageBox)
from app.core import jalali, numbers
from app.ui import theme
from app.ui.daily_model import DailyModel, FooterModel
from app.ui.widgets import PeriodBar, Toast, button, h1


class ThousandsEdit(QLineEdit):
    """Accepts Persian/Arabic/English digits and shows thousands separators while typing."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLayoutDirection(Qt.LeftToRight)
        self.setAlignment(Qt.AlignCenter)
        self.textEdited.connect(self._fmt)

    def _fmt(self, text: str):
        t = numbers.to_en_digits(text)
        neg = t.strip().startswith("-")
        keep = "".join(ch for ch in t if ch.isdigit() or ch == ".")
        if not keep:
            self.setText("-" if neg else "")
            return
        ip, _, fp = keep.partition(".")
        s = f"{int(ip or '0'):,}" + (("." + fp) if "." in keep else "")
        self.setText(("-" if neg else "") + s)


class NumberDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        return ThousandsEdit(parent)

    def setEditorData(self, editor, index):
        editor.setText(str(index.data(Qt.EditRole) or ""))
        editor.selectAll()

    def setModelData(self, editor, model, index):
        model.setData(index, editor.text(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class SheetView(QTableView):
    """Excel-like navigation: Enter -> down, Tab -> next cell, arrows, Delete, Ctrl+C/V."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditTriggers(QAbstractItemView.AnyKeyPressed | QAbstractItemView.DoubleClicked |
                             QAbstractItemView.EditKeyPressed)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setAlternatingRowColors(False)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(36)
        self.horizontalHeader().setDefaultSectionSize(112)
        self.horizontalHeader().setMinimumHeight(50)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.setItemDelegate(NumberDelegate(self))
        self.setLayoutDirection(Qt.RightToLeft)

    def closeEditor(self, editor, hint):
        if hint == QAbstractItemDelegate.SubmitModelCache:        # Enter pressed
            super().closeEditor(editor, QAbstractItemDelegate.NoHint)
            cur = self.currentIndex()
            nxt = self.model().index(min(cur.row() + 1, self.model().rowCount() - 1), cur.column())
            QTimer.singleShot(0, lambda: self.setCurrentIndex(nxt))
        else:
            super().closeEditor(editor, hint)

    def keyPressEvent(self, e):
        if self.state() != QAbstractItemView.EditingState:
            if e.key() in (Qt.Key_Return, Qt.Key_Enter):
                cur = self.currentIndex()
                self.setCurrentIndex(self.model().index(min(cur.row() + 1, self.model().rowCount() - 1), cur.column()))
                return
            if e.key() == Qt.Key_Delete:
                self.model().clear_cells(self.selectedIndexes())
                return
            if e.matches(QKeySequence.Copy):
                ix = sorted(self.selectedIndexes(), key=lambda i: (i.row(), i.column()))
                if ix:
                    rows: dict[int, list[str]] = {}
                    for i in ix:
                        rows.setdefault(i.row(), []).append(str(i.data(Qt.EditRole) or ""))
                    QGuiApplication.clipboard().setText("\n".join("\t".join(v) for v in rows.values()))
                return
            if e.matches(QKeySequence.Paste):
                cur = self.currentIndex()
                if cur.isValid():
                    self.model().paste_text(cur, QGuiApplication.clipboard().text())
                return
        super().keyPressEvent(e)


class FooterView(QTableView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.horizontalHeader().hide()
        self.verticalHeader().hide()
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.verticalHeader().setDefaultSectionSize(38)
        self.setFixedHeight(40)
        self.setLayoutDirection(Qt.RightToLeft)


class MonthSellersDialog(QDialog):
    def __init__(self, ctx, branch_id: int, ym: str, parent=None):
        super().__init__(parent)
        self.ctx, self.b, self.ym = ctx, branch_id, ym
        self.setWindowTitle("فروشنده‌های این ماه")
        self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("فروشنده‌هایی که در جدول این ماه نمایش داده می‌شوند را انتخاب کنید:"))
        self.lst = QListWidget()
        cur = {r["id"] for r in ctx.repo.month_sellers(branch_id, ym)}
        for r in ctx.repo.sellers(branch_id):
            it = QListWidgetItem(r["name"] + ("" if r["active"] else "  (غیرفعال)"))
            it.setData(Qt.UserRole, r["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if r["id"] in cur else Qt.Unchecked)
            self.lst.addItem(it)
        v.addWidget(self.lst)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _ok(self):
        for i in range(self.lst.count()):
            it = self.lst.item(i)
            sid = it.data(Qt.UserRole)
            if it.checkState() == Qt.Checked:
                self.ctx.repo.add_month_seller(self.b, self.ym, sid)
            else:
                self.ctx.repo.remove_month_seller(self.b, self.ym, sid)
        self.accept()


class DailyPage(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.ctx = ctx
        self.clip = None
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(12)
        v.addWidget(h1("ثبت روزانه فروش"))
        self.bar = PeriodBar(ctx, show_range=False)
        v.addWidget(self.bar)
        self.bar.changed.connect(self.reload)

        tools = QHBoxLayout()
        self.b_undo = button("↶ بازگردانی")
        self.b_redo = button("↷ تکرار")
        self.b_copy = button("کپی روز")
        self.b_paste = button("چسباندن روز")
        self.b_clear = button("پاک کردن روز")
        self.b_sellers = button("فروشنده‌های ماه…")
        self.b_new = button("ایجاد ماه/سال جدید…", primary=True)
        for b in (self.b_undo, self.b_redo, self.b_copy, self.b_paste, self.b_clear, self.b_sellers):
            tools.addWidget(b)
        tools.addStretch()
        self.status = QLabel("")
        self.status.setObjectName("muted")
        tools.addWidget(self.status)
        tools.addWidget(self.b_new)
        v.addLayout(tools)

        self.model = DailyModel(ctx)
        self.view = SheetView()
        self.view.setModel(self.model)
        self.foot_model = FooterModel(self.model)
        self.foot = FooterView()
        self.foot.setModel(self.foot_model)
        v.addWidget(self.view, 1)
        v.addWidget(self.foot)

        self.view.horizontalScrollBar().valueChanged.connect(self.foot.horizontalScrollBar().setValue)
        self.view.horizontalHeader().sectionResized.connect(lambda i, o, n: self.foot.setColumnWidth(i, n))
        self.model.modelReset.connect(self._sync_cols)
        self.model.rejected.connect(lambda m: self.toast.show_msg(m, warn=True))
        self.model.edited.connect(self._update_status)

        self.toast = Toast(self)
        self.b_undo.clicked.connect(self.model.stack.undo)
        self.b_redo.clicked.connect(self.model.stack.redo)
        self.b_copy.clicked.connect(self._copy_day)
        self.b_paste.clicked.connect(self._paste_day)
        self.b_clear.clicked.connect(self._clear_day)
        self.b_sellers.clicked.connect(self._month_sellers)
        self.b_new.clicked.connect(self._new_period)
        QShortcut(QKeySequence.Undo, self, activated=self.model.stack.undo)
        QShortcut(QKeySequence.Redo, self, activated=self.model.stack.redo)
        self.model.stack.canUndoChanged.connect(self.b_undo.setEnabled)
        self.model.stack.canRedoChanged.connect(self.b_redo.setEnabled)
        self.b_undo.setEnabled(False)
        self.b_redo.setEnabled(False)
        self.dirty = True

    # ---- loading
    def _branch(self) -> int | None:
        p = self.ctx.period
        if p.branch_id:
            return p.branch_id
        bs = self.ctx.repo.branches()
        return bs[0]["id"] if bs else None

    def showEvent(self, e):
        super().showEvent(e)
        self.bar.refresh_lists()
        self.reload()

    def reload(self):
        b = self._branch()
        if b is None:
            self.status.setText("ابتدا یک شعبه بسازید (صفحه‌ی فروشنده‌ها و شعبه‌ها)")
            return
        p = self.ctx.period
        self.model.load(b, p.year, p.month)
        self._sync_cols()
        y, m, d = jalali.today()
        if (y, m) == (p.year, p.month):
            ix = self.model.index(d - 1, 2 if self.model.sellers else 0)
            self.view.setCurrentIndex(ix)
            self.view.scrollTo(ix)
        self._update_status()

    def _sync_cols(self):
        for c in range(self.model.columnCount()):
            self.foot.setColumnWidth(c, self.view.columnWidth(c))
        self.view.horizontalHeader().setFixedHeight(54)

    def _update_status(self):
        w = len(self.model.month_warnings())
        self.status.setText(f"{self.ctx.digits(str(w))} هشدار در این ماه" if w else "✓ بدون هشدار")

    def apply_theme(self, name: str):
        self.model.set_palette(name)

    # ---- actions
    def _row(self) -> int:
        r = self.view.currentIndex().row()
        return r if r >= 0 else 0

    def _copy_day(self):
        self.clip = self.model.snapshot(self._row())
        self.toast.show_msg("روز کپی شد؛ روی روز مقصد بروید و «چسباندن روز» بزنید")

    def _paste_day(self):
        if self.clip is None:
            self.toast.show_msg("ابتدا یک روز را کپی کنید", warn=True)
            return
        self.model.apply_snapshot(self._row(), self.clip)

    def _clear_day(self):
        r = self._row()
        if QMessageBox.question(self, "پاک کردن", f"داده‌های روز {self.model.days[r].date} پاک شود؟") == QMessageBox.Yes:
            self.model.clear_row(r)

    def _month_sellers(self):
        p = self.ctx.period
        b = self._branch()
        if b and MonthSellersDialog(self.ctx, b, p.ym, self).exec():
            self.reload()

    def _new_period(self):
        from app.ui.dialogs import NewPeriodDialog
        dlg = NewPeriodDialog(self.ctx, self)
        if dlg.exec():
            self.bar.refresh_lists()
            self.reload()
