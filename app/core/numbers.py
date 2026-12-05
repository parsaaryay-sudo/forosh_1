"""Persian/Arabic digit handling and money formatting."""
from __future__ import annotations

_FA = "۰۱۲۳۴۵۶۷۸۹"
_AR = "٠١٢٣٤٥٦٧٨٩"
_TO_EN = {ord(c): str(i) for i, c in enumerate(_FA)}
_TO_EN.update({ord(c): str(i) for i, c in enumerate(_AR)})
_TO_EN.update({ord("٬"): ",", ord("،"): ",", ord("٫"): ".", ord("\u200c"): None})
_TO_FA = {ord(str(i)): c for i, c in enumerate(_FA)}


def to_en_digits(s: str) -> str:
    return str(s).translate(_TO_EN)


def to_fa_digits(s: str) -> str:
    return str(s).translate(_TO_FA)


def parse_number(text) -> float | None:
    """Parse user text ('۱,۲۳۴,۵۰۰' / '1234500') to a number. Empty -> None. Invalid -> ValueError."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    t = to_en_digits(text).strip().replace(",", "").replace(" ", "")
    if t == "":
        return None
    return float(t)


def group(n, fa: bool = False) -> str:
    """Thousands separator, no decimals unless needed."""
    if n is None:
        return ""
    n = round(float(n), 2)
    s = f"{int(n):,}" if n == int(n) else f"{n:,.2f}"
    return to_fa_digits(s) if fa else s


def money(n, unit: str = "تومان", fa: bool = False, rial_factor: float = 1.0) -> str:
    """Stored values are in the app's base unit. `rial_factor` converts for display."""
    if n is None:
        return ""
    return f"{group(float(n) * rial_factor, fa)} {unit}".strip()


def compact(n: float, fa: bool = False) -> str:
    """12,500,000 -> '12.5M' style, in Persian words (میلیون / هزار)."""
    a = abs(n)
    if a >= 1e9:
        s = f"{n/1e9:.1f} میلیارد"
    elif a >= 1e6:
        s = f"{n/1e6:.1f} میلیون"
    elif a >= 1e3:
        s = f"{n/1e3:.0f} هزار"
    else:
        s = f"{n:.0f}"
    s = s.replace(".0 ", " ")
    return to_fa_digits(s) if fa else s
