from __future__ import annotations
import glob
import os
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from app.paths import resource_path

LIGHT = dict(bg="#F4F6FA", surface="#FFFFFF", surface2="#EEF2F8", text="#1B2433", muted="#6B778C",
             border="#DDE3EC", primary="#3B6EF5", primary_text="#FFFFFF", accent="#12B886",
             danger="#E5484D", warn="#F5A623", friday="#FDECEA", incomplete="#FFF4D6", grid="#E6EBF2",
             sidebar="#1F2A44", sidebar_text="#C9D3E6", sidebar_active="#3B6EF5", shadow="#00000022")
DARK = dict(bg="#11151D", surface="#1A2030", surface2="#222A3D", text="#E8ECF4", muted="#8D99AE",
            border="#2B3550", primary="#6C93FF", primary_text="#0B1020", accent="#2FD6A1",
            danger="#FF6B70", warn="#FFC155", friday="#3A2530", incomplete="#3D3520", grid="#2B3550",
            sidebar="#0D1118", sidebar_text="#A5B1C8", sidebar_active="#6C93FF", shadow="#00000066")
SERIES = ["#3B6EF5", "#12B886", "#F5A623", "#E5484D", "#9B5DE5", "#00B4D8", "#F15BB5", "#8AC926", "#FF7F51"]

_font_family = "Tahoma"


def palette(name: str) -> dict:
    return DARK if name == "dark" else LIGHT


def load_fonts() -> str:
    global _font_family
    fam = None
    for f in sorted(glob.glob(resource_path("app", "assets", "fonts", "*.ttf"))):
        fid = QFontDatabase.addApplicationFont(f)
        if fid >= 0 and fam is None:
            fams = QFontDatabase.applicationFontFamilies(fid)
            fam = fams[0] if fams else None
    _font_family = fam or "Tahoma"      # Tahoma/Segoe UI fallback if the font file is missing
    return _font_family


def font_family() -> str:
    return _font_family


def icon(name: str, color: str = "#FFFFFF"):
    try:
        import qtawesome as qta
        return qta.icon(name, color=color)
    except Exception:
        return QIcon()


def qss(p: dict) -> str:
    return f"""
* {{ font-family: '{_font_family}'; font-size: 13px; }}
QMainWindow, QDialog, QWidget#page {{ background: {p['bg']}; color: {p['text']}; }}
QWidget {{ color: {p['text']}; }}
QLabel {{ background: transparent; }}
QFrame#sidebar {{ background: {p['sidebar']}; border: none; }}
QPushButton#nav {{ background: transparent; color: {p['sidebar_text']}; border: none; border-radius: 10px;
    padding: 11px 14px; text-align: right; font-size: 14px; }}
QPushButton#nav:hover {{ background: rgba(255,255,255,0.08); }}
QPushButton#nav:checked {{ background: {p['sidebar_active']}; color: {p['primary_text'] if p is DARK else '#FFFFFF'}; font-weight: bold; }}
QLabel#brand {{ color: #FFFFFF; font-size: 17px; font-weight: bold; padding: 6px 4px; }}
QFrame#card, QFrame#kpi {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 14px; }}
QFrame#topbar {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 14px; }}
QLabel#kpiTitle {{ color: {p['muted']}; font-size: 12px; }}
QLabel#kpiValue {{ font-size: 20px; font-weight: bold; }}
QLabel#h1 {{ font-size: 20px; font-weight: bold; }}
QLabel#muted {{ color: {p['muted']}; }}
QLabel#cardTitle {{ font-size: 14px; font-weight: bold; }}
QPushButton {{ background: {p['surface2']}; border: 1px solid {p['border']}; border-radius: 9px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {p['primary']}; }}
QPushButton:disabled {{ color: {p['muted']}; }}
QPushButton#primary {{ background: {p['primary']}; color: {p['primary_text']}; border: none; font-weight: bold; }}
QPushButton#primary:hover {{ background: {p['primary']}; opacity: .9; }}
QPushButton#danger {{ background: {p['danger']}; color: white; border: none; }}
QToolButton {{ background: transparent; border: none; border-radius: 8px; padding: 5px; }}
QToolButton:hover {{ background: {p['surface2']}; }}
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit {{ background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: 9px; padding: 6px 10px; min-height: 20px; selection-background-color: {p['primary']}; }}
QComboBox:focus, QLineEdit:focus {{ border-color: {p['primary']}; }}
QComboBox QAbstractItemView {{ background: {p['surface']}; border: 1px solid {p['border']}; selection-background-color: {p['primary']};
    selection-color: {p['primary_text']}; }}
QTableView {{ background: {p['surface']}; alternate-background-color: {p['surface']}; gridline-color: {p['grid']};
    border: 1px solid {p['border']}; border-radius: 10px; selection-background-color: {p['primary']}33; selection-color: {p['text']}; }}
QTableView::item:selected {{ background: {p['primary']}44; color: {p['text']}; }}
QHeaderView::section {{ background: {p['surface2']}; color: {p['text']}; padding: 7px; border: none;
    border-bottom: 1px solid {p['border']}; border-left: 1px solid {p['border']}; font-weight: bold; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 5px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {p['border']}; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QCheckBox {{ spacing: 8px; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; padding: 8px 16px; border-radius: 9px; margin: 2px; color: {p['muted']}; }}
QTabBar::tab:selected {{ background: {p['primary']}; color: {p['primary_text']}; }}
QToolTip {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['border']}; padding: 6px; }}
QMessageBox, QDialog {{ background: {p['surface']}; }}
QProgressBar {{ border: 1px solid {p['border']}; border-radius: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {p['primary']}; border-radius: 6px; }}
"""
