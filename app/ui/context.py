from __future__ import annotations
from dataclasses import dataclass
from PySide6.QtCore import QObject, Signal
from app.core import jalali, numbers
from app.db.database import Database
from app.services.analytics import Analytics
from app.services.repository import Repository
from app.settings import Settings


class Bus(QObject):
    data_changed = Signal()
    theme_changed = Signal()
    period_changed = Signal()


@dataclass
class Period:
    branch_id: int = 0          # 0 = all branches
    year: int = 1405
    month: int = 1
    range_on: bool = False
    start: str = ""             # ISO Jalali
    end: str = ""

    @property
    def ym(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"


class AppContext:
    def __init__(self, db: Database, settings: Settings):
        self.db, self.settings = db, settings
        self.repo = Repository(db)
        self.analytics = Analytics(self.repo)
        self.bus = Bus()
        y, m, _ = jalali.today()
        self.period = Period(0, y, m)

    # ---- formatting honouring unit + digits settings
    def money(self, v, unit: bool = True) -> str:
        if v is None:
            return ""
        s = self.settings
        txt = numbers.group(float(v) * s.unit_factor(), s["fa_digits"])
        return f"{txt} {s['display_unit']}" if unit else txt

    def num(self, v) -> str:
        return numbers.group(v, self.settings["fa_digits"])

    def digits(self, s: str) -> str:
        return numbers.to_fa_digits(s) if self.settings["fa_digits"] else s

    @property
    def unit(self) -> str:
        return self.settings["display_unit"]

    def changed(self):
        self.bus.data_changed.emit()
