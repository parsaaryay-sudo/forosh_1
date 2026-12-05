"""Import from the user's existing Excel layout.

Layout (per sheet = one branch, header on row 2):
  فروش روز | کسری شیشه | [تعداد, مبلغ] x N sellers | روز | تاریخ
The header of the *amount* column carries the seller's name; count headers are 'تعداد7' / 'مشتریان X'.
Formulas are never evaluated: raw cell values are read and everything is recalculated by the app.
"""
from __future__ import annotations
import io
import re
import warnings
from dataclasses import dataclass, field
from datetime import date, datetime

from openpyxl import load_workbook

from app.core import jalali
from app.core.numbers import to_en_digits
from app.services.calculations import DayData
from app.services import validation


class PasswordRequired(Exception):
    pass


class WrongPassword(Exception):
    pass


PLACEHOLDER_RE = re.compile(r"^(column\s*\d*|col\s*\d*|تعداد\s*\d*|مشتریان?\s*\d*|فروشنده\s*\d*|خالی|unnamed.*)?$", re.I)


@dataclass
class SellerColumn:
    col_amount: int                     # 1-based column index
    col_count: int
    raw_name: str
    name: str                           # suggested/edited name
    placeholder: bool
    has_data: bool = False
    include: bool = True


@dataclass
class SheetPlan:
    sheet_name: str
    branch_name: str
    sellers: list[SellerColumn]
    days: list[DayData]                 # seller_id in entries == amount column index
    issues: list[str] = field(default_factory=list)      # structural problems
    warnings: list[validation.Warn] = field(default_factory=list)   # suspicious data
    include: bool = True


@dataclass
class ImportPlan:
    path: str
    sheets: list[SheetPlan]


def _open_workbook(path: str, password: str | None):
    try:
        import msoffcrypto  # type: ignore
        with open(path, "rb") as f:
            of = msoffcrypto.OfficeFile(f)
            if of.is_encrypted():
                if not password:
                    raise PasswordRequired()
                try:
                    of.load_key(password=password)
                    buf = io.BytesIO()
                    of.decrypt(buf)
                except Exception as e:  # msoffcrypto raises various errors for bad passwords
                    raise WrongPassword() from e
                buf.seek(0)
                return load_workbook(buf, data_only=False)
    except ImportError:
        pass
    except (PasswordRequired, WrongPassword):
        raise
    except Exception:
        # not an OLE-encrypted file (plain .xlsx zip) -> normal path
        pass
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return load_workbook(path, data_only=False)


def _norm_header(v) -> str:
    return re.sub(r"\s+", " ", str(v).replace("\u200c", " ").replace("ي", "ی").replace("ك", "ک")).strip() if v is not None else ""


def _num(v):
    """Raw cell -> number or None. Formulas/text are ignored (reported elsewhere)."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = to_en_digits(v).replace(",", "").strip()
        if s == "" or s.startswith("="):
            return None
        try:
            return float(s)
        except ValueError:
            return None
    return None


def parse_date_cell(v) -> tuple[int, int, int] | None:
    if v is None:
        return None
    if isinstance(v, (datetime, date)):
        d = v.date() if isinstance(v, datetime) else v
        return jalali.from_gregorian(d)
    s = to_en_digits(str(v)).strip()
    m = re.match(r"^(\d{4})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{1,2})$", s)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def _suggest_branch(sheet_name: str, title: str | None) -> str:
    for src in (title or "", sheet_name):
        m = re.search(r"شعبه\s*(?:ی|ي)?\s*(.+)$", _norm_header(src))
        if m and m.group(1).strip():
            return m.group(1).strip()
    return _norm_header(sheet_name)


def _clean_seller_name(count_hdr: str, amount_hdr: str) -> tuple[str, bool]:
    a = _norm_header(amount_hdr)
    if a and not PLACEHOLDER_RE.match(a):
        return a, False
    c = re.sub(r"^(تعداد|مشتریان|مشتری)\s*", "", _norm_header(count_hdr)).strip()
    if c and not re.fullmatch(r"\d*", c) and not PLACEHOLDER_RE.match(c):
        return c, False
    return a or "", True


def parse_sheet(ws) -> SheetPlan:
    header_row = 2
    headers = {c.column: _norm_header(c.value) for c in ws[header_row] if c.value is not None}
    issues: list[str] = []

    def find(*needles):
        for col, h in headers.items():
            if any(n in h for n in needles):
                return col
        return None

    c_total = find("فروش روز")
    c_glass = find("کسری")
    c_date = find("تاریخ")
    c_day = next((col for col, h in headers.items() if h in ("روز", "روز هفته")), None)
    if not c_date or not c_glass:
        issues.append("ستون «تاریخ» یا «کسری شیشه» در ردیف ۲ پیدا نشد؛ ساختار شیت پشتیبانی نمی‌شود.")
        return SheetPlan(ws.title, _suggest_branch(ws.title, None), [], [], issues, [], include=False)

    first = c_glass + 1
    last = (c_day or c_date) - 1
    cols = list(range(first, last + 1))
    if len(cols) % 2:
        issues.append("تعداد ستون‌های فروشنده‌ها زوج نیست؛ جفت‌های «تعداد/مبلغ» ممکن است جابه‌جا خوانده شوند.")
        cols = cols[:len(cols) - 1]
    sellers: list[SellerColumn] = []
    for i in range(0, len(cols), 2):
        cc, ac = cols[i], cols[i + 1]
        name, ph = _clean_seller_name(headers.get(cc, ""), headers.get(ac, ""))
        sellers.append(SellerColumn(ac, cc, headers.get(ac, ""), name or f"فروشنده {i//2 + 1}", ph))

    title = None
    for c in ws[1]:
        if c.value:
            title = str(c.value)
            break

    days: list[DayData] = []
    seen_dates: set[str] = set()
    for row in ws.iter_rows(min_row=header_row + 1):
        cells = {c.column: c.value for c in row}
        dparts = parse_date_cell(cells.get(c_date))
        if dparts is None:
            continue                                  # summary rows / blanks
        y, m, d = dparts
        label = f"{y}/{m}/{d}"
        if not jalali.is_valid(y, m, d):
            has_vals = any(_num(cells.get(s.col_amount)) or _num(cells.get(s.col_count)) for s in sellers)
            issues.append(f"تاریخ نامعتبر «{label}» ({jalali.month_name(m) if 1 <= m <= 12 else m} "
                          f"{jalali.days_in_month(y, m) if 1 <= m <= 12 else '?'} روز دارد) نادیده گرفته شد"
                          + (" ⚠ ولی داده داشت!" if has_vals else "."))
            continue
        iso = jalali.iso(y, m, d)
        if iso in seen_dates:
            issues.append(f"تاریخ تکراری {label}؛ ردیف دوم نادیده گرفته شد.")
            continue
        seen_dates.add(iso)
        dd = DayData(iso, glass=_num(cells.get(c_glass)) or 0.0)
        for s in sellers:
            a, c = _num(cells.get(s.col_amount)), _num(cells.get(s.col_count))
            if a is not None or c is not None:
                dd.entries[s.col_amount] = (a, int(c) if c is not None else None)
                s.has_data = True
        # weekday label in the sheet vs real weekday
        dayname = _norm_header(cells.get(c_day)).replace(" ", "") if c_day else ""
        real = jalali.weekday_name(y, m, d).replace("‌", "")
        if dayname and dayname != real:
            issues.append(f"{label}: روز هفته در اکسل «{dayname}» ولی واقعی «{real}» است (واقعی استفاده می‌شود).")
        # hard-coded day total that differs from the recalculated one
        if c_total:
            tv = cells.get(c_total)
            if isinstance(tv, (int, float)) and abs(tv - dd.total()) > 0.5:
                issues.append(f"{label}: «فروش روز» در اکسل عدد ثابت {tv:,.0f} است (فرمول پاک شده)، "
                              f"ولی جمع محاسبه‌شده {dd.total():,.0f} است.")
        # formulas inside input cells
        for s in sellers:
            for cidx in (s.col_amount, s.col_count):
                v = cells.get(cidx)
                if isinstance(v, str) and v.strip().startswith("="):
                    issues.append(f"{label}: سلول ورودی حاوی فرمول است و نادیده گرفته شد.")
        days.append(dd)

    for s in sellers:
        s.include = s.has_data or not s.placeholder
    names = {s.col_amount: s.name for s in sellers}
    warns = validation.scan_days(days, names)
    return SheetPlan(ws.title, _suggest_branch(ws.title, title), sellers, days, issues, warns,
                     include=any(s.has_data for s in sellers) or bool(days))


def read_workbook(path: str, password: str | None = None) -> ImportPlan:
    wb = _open_workbook(path, password)
    return ImportPlan(path, [parse_sheet(ws) for ws in wb.worksheets if ws.sheet_state == "visible"])


def apply_import(repo, plan: ImportPlan, overwrite: bool = True) -> dict:
    """Write the (user-confirmed) plan into the DB. Returns counts."""
    stats = {"branches": 0, "sellers": 0, "days": 0, "entries": 0}
    repo.db.backup(tag="before-import")
    for sp in plan.sheets:
        if not sp.include:
            continue
        bid = repo.add_branch(sp.branch_name)
        stats["branches"] += 1
        sid_of: dict[int, int] = {}
        for sc in sp.sellers:
            if sc.include and sc.name.strip():
                sid_of[sc.col_amount] = repo.add_seller(bid, sc.name)
                stats["sellers"] += 1
        months = {(d.date[:4], d.date[5:7]) for d in sp.days}
        for y, m in months:
            repo.ensure_month(bid, int(y), int(m))
            for sid in sid_of.values():
                repo.add_month_seller(bid, f"{y}-{m}", sid)
        for d in sp.days:
            stats["days"] += 1
            if d.glass or overwrite:
                repo.set_glass(bid, d.date, d.glass)
            for col, (a, c) in d.entries.items():
                if col in sid_of:
                    repo.set_entry(bid, d.date, sid_of[col], a, c)
                    stats["entries"] += 1
    return stats
