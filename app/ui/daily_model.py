"""Editable spreadsheet-like model for one branch-month (QTableView + Model)."""
from __future__ import annotations
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QUndoCommand, QUndoStack
from app.core import jalali, numbers
from app.services import calculations as C
from app.services import validation as V
from app.ui import theme


class CellCmd(QUndoCommand):
    def __init__(self, model, row, col, old, new):
        super().__init__("ویرایش سلول")
        self.m, self.row, self.col, self.old, self.new = model, row, col, old, new

    def redo(self):
        self.m._apply(self.row, self.col, self.new)

    def undo(self):
        self.m._apply(self.row, self.col, self.old)


class DailyModel(QAbstractTableModel):
    rejected = Signal(str)
    edited = Signal()

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.stack = QUndoStack(self)
        self.branch_id = 0
        self.year = self.month = 0
        self.sellers: list[tuple[int, str]] = []
        self.days: list[C.DayData] = []
        self.typical: float | None = None
        self.pal = theme.palette(ctx.settings["theme"])

    # ---------- loading
    def load(self, branch_id: int, year: int, month: int):
        repo = self.ctx.repo
        repo.ensure_month(branch_id, year, month)             # auto-create the month if missing
        self.beginResetModel()
        self.branch_id, self.year, self.month = branch_id, year, month
        ym = f"{year:04d}-{month:02d}"
        self.sellers = [(r["id"], r["name"]) for r in repo.month_sellers(branch_id, ym)]
        self.days = repo.load_month(branch_id, year, month)
        by = {d.date: d for d in self.days}
        self.days = [by.get(i) or C.DayData(i) for i in jalali.month_dates(year, month)]
        self.stack.clear()
        self._retypical()
        self.endResetModel()

    def set_palette(self, name: str):
        self.pal = theme.palette(name)
        if self.rowCount():
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self.columnCount() - 1))

    def _retypical(self):
        self.typical = V.typical_amount(self.days)

    # ---------- structure
    @property
    def glass_col(self):
        return 2 + 2 * len(self.sellers)

    @property
    def total_col(self):
        return self.glass_col + 1

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.days)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 4 + 2 * len(self.sellers)

    def kind(self, col: int):
        if col == 0:
            return "date"
        if col == 1:
            return "weekday"
        if col == self.glass_col:
            return "glass"
        if col == self.total_col:
            return "total"
        return "amount" if (col - 2) % 2 == 0 else "customers"

    def seller_of(self, col: int) -> int:
        return self.sellers[(col - 2) // 2][0]

    def flags(self, index):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if self.kind(index.column()) in ("amount", "customers", "glass"):
            f |= Qt.ItemIsEditable
        return f

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            k = self.kind(section)
            if k == "date":
                return "تاریخ"
            if k == "weekday":
                return "روز"
            if k == "glass":
                return "کسری شیشه"
            if k == "total":
                return "فروش روز"
            name = self.sellers[(section - 2) // 2][1]
            return f"{name}\n{'مبلغ فروش' if k == 'amount' else 'تعداد مشتری'}"
        if orientation == Qt.Horizontal and role == Qt.TextAlignmentRole:
            return Qt.AlignCenter
        return None

    # ---------- data
    def row_warnings(self, row: int) -> list[str]:
        d = self.days[row]
        out = []
        for sid, name in self.sellers:
            a, c = d.entries.get(sid, (None, None))
            for m in V.validate_entry(a, c, self.typical, self.ctx.settings["outlier_factor"]):
                out.append(f"{name}: {m}")
        if d.glass and d.glass < 0:
            out.append("کسری شیشه منفی است")
        return out

    def _incomplete(self, row) -> bool:
        d = self.days[row]
        return any((a and not c) or (c and not a) for a, c in d.entries.values())

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        d = self.days[r]
        k = self.kind(c)
        y, m, dd = jalali.parse_iso(d.date)
        if role == Qt.DisplayRole or role == Qt.EditRole:
            if k == "date":
                return self.ctx.digits(f"{y}/{m:02d}/{dd:02d}")
            if k == "weekday":
                return jalali.weekday_name(y, m, dd)
            if k == "total":
                v = d.total() if d.has_data() else None
                return None if v is None else self.ctx.money(v, unit=False)
            val = self._value(d, c, k)
            if val is None:
                return ""
            if role == Qt.EditRole:
                return numbers.group(val)
            if k == "amount" or k == "glass":
                return self.ctx.money(val, unit=False)
            return self.ctx.num(val)
        if role == Qt.TextAlignmentRole:
            return Qt.AlignCenter
        if role == Qt.BackgroundRole:
            if self._incomplete(r):
                return QBrush(QColor(self.pal["incomplete"]))
            if jalali.weekday_index(y, m, dd) == 6:
                return QBrush(QColor(self.pal["friday"]))
            if k == "total":
                return QBrush(QColor(self.pal["surface2"]))
            return None
        if role == Qt.ForegroundRole:
            if k in ("amount", "customers", "glass") and self.row_warnings(r):
                a = self._value(d, c, k)
                if a is not None and (a < 0 or (k == "amount" and self.typical and a > self.typical * self.ctx.settings["outlier_factor"])):
                    return QBrush(QColor(self.pal["danger"]))
            return None
        if role == Qt.FontRole and k == "total":
            f = QFont(theme.font_family())
            f.setBold(True)
            return f
        if role == Qt.ToolTipRole:
            w = self.row_warnings(r)
            return "⚠ " + "\n⚠ ".join(w) if w else None
        return None

    def _value(self, d: C.DayData, col: int, k: str):
        if k == "glass":
            return d.glass or None
        a, cu = d.entries.get(self.seller_of(col), (None, None))
        return a if k == "amount" else cu

    # ---------- editing (all changes go through the undo stack)
    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or not index.isValid():
            return False
        k = self.kind(index.column())
        if k not in ("amount", "customers", "glass"):
            return False
        try:
            num = numbers.parse_number(value)
        except ValueError:
            self.rejected.emit("مقدار واردشده عدد معتبر نیست")
            return False
        if k == "customers" and num is not None:
            num = int(round(num))
        old = self._value(self.days[index.row()], index.column(), k)
        if old == num:
            return False
        self.stack.push(CellCmd(self, index.row(), index.column(), old, num))
        if num is not None and num < 0:
            self.rejected.emit("هشدار: عدد منفی وارد شد")
        return True

    def _apply(self, row: int, col: int, value):
        d = self.days[row]
        k = self.kind(col)
        repo = self.ctx.repo
        if k == "glass":
            d.glass = value or 0.0
            repo.set_glass(self.branch_id, d.date, d.glass)
        else:
            sid = self.seller_of(col)
            a, cu = d.entries.get(sid, (None, None))
            if k == "amount":
                a = value
            else:
                cu = value
            if a is None and cu is None:
                d.entries.pop(sid, None)
            else:
                d.entries[sid] = (a, cu)
            repo.set_entry(self.branch_id, d.date, sid, a, cu)
        self._retypical()
        self.dataChanged.emit(self.index(row, 0), self.index(row, self.columnCount() - 1))
        self.edited.emit()
        self.ctx.changed()

    # ---------- day operations
    def snapshot(self, row: int):
        d = self.days[row]
        return {"glass": d.glass, "entries": dict(d.entries)}

    def apply_snapshot(self, row: int, snap: dict, only_cells: bool = False):
        self.stack.beginMacro("چسباندن روز")
        for i, (sid, _) in enumerate(self.sellers):
            a, cu = snap["entries"].get(sid, (None, None))
            self._set_cell(row, 2 + 2 * i, a)
            self._set_cell(row, 3 + 2 * i, cu)
        self._set_cell(row, self.glass_col, snap["glass"] or None)
        self.stack.endMacro()

    def clear_row(self, row: int):
        self.apply_snapshot(row, {"glass": 0, "entries": {}})

    def _set_cell(self, row, col, value):
        k = self.kind(col)
        old = self._value(self.days[row], col, k)
        if old != value:
            self.stack.push(CellCmd(self, row, col, old, value))

    def clear_cells(self, indexes):
        self.stack.beginMacro("پاک کردن")
        for ix in indexes:
            if self.kind(ix.column()) in ("amount", "customers", "glass"):
                self._set_cell(ix.row(), ix.column(), None)
        self.stack.endMacro()

    def paste_text(self, start: QModelIndex, text: str):
        rows = [r.split("\t") for r in text.replace("\r", "").split("\n") if r != ""]
        self.stack.beginMacro("چسباندن")
        for i, cells in enumerate(rows):
            for j, t in enumerate(cells):
                r, c = start.row() + i, start.column() + j
                if r >= self.rowCount() or c >= self.columnCount():
                    continue
                k = self.kind(c)
                if k not in ("amount", "customers", "glass"):
                    continue
                try:
                    v = numbers.parse_number(t)
                except ValueError:
                    continue
                if k == "customers" and v is not None:
                    v = int(round(v))
                self._set_cell(r, c, v)
        self.stack.endMacro()

    def month_warnings(self):
        return V.scan_days(self.days, dict(self.sellers), self.ctx.settings["outlier_factor"])


class FooterModel(QAbstractTableModel):
    """One fixed 'جمع' row aligned with the main table's columns."""
    def __init__(self, main: DailyModel, parent=None):
        super().__init__(parent)
        self.m = main
        main.modelReset.connect(self._reset)
        main.dataChanged.connect(lambda *_: self.dataChanged.emit(self.index(0, 0), self.index(0, max(0, self.columnCount() - 1))))

    def _reset(self):
        self.beginResetModel()
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 1

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self.m.columnCount()

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        c = index.column()
        k = self.m.kind(c)
        if role == Qt.DisplayRole:
            if k == "date":
                return "جمع ماه"
            if k == "weekday":
                return ""
            if k == "glass":
                return self.m.ctx.money(sum(d.glass or 0 for d in self.m.days), unit=False)
            if k == "total":
                return self.m.ctx.money(sum(d.total() for d in self.m.days), unit=False)
            sid = self.m.seller_of(c)
            if k == "amount":
                return self.m.ctx.money(sum((d.entries.get(sid, (0, 0))[0] or 0) for d in self.m.days), unit=False)
            return self.m.ctx.num(sum((d.entries.get(sid, (0, 0))[1] or 0) for d in self.m.days))
        if role == Qt.TextAlignmentRole:
            return Qt.AlignCenter
        if role == Qt.BackgroundRole:
            return QBrush(QColor(self.m.pal["surface2"]))
        if role == Qt.FontRole:
            f = QFont(theme.font_family())
            f.setBold(True)
            return f
        return None
