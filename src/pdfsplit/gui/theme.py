"""Visual styling for the desktop application.

All colours and metrics live here so the widgets stay free of magic numbers.
"""
from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase

# -- palette ---------------------------------------------------------------
BG = "#F4F6FA"
CARD = "#FFFFFF"
BORDER = "#E2E8F0"
BORDER_STRONG = "#CBD5E1"
TEXT = "#0F172A"
TEXT_MUTED = "#64748B"
ACCENT = "#2563EB"
ACCENT_HOVER = "#1D4ED8"
ACCENT_SOFT = "#EFF4FF"
SUCCESS = "#15803D"
SUCCESS_SOFT = "#ECFDF3"
WARNING = "#B45309"
WARNING_SOFT = "#FFFBEB"
DANGER = "#B91C1C"
DANGER_SOFT = "#FEF2F2"

UI_FAMILIES = ["Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", "Arial"]
MONO_FAMILIES = ["Cascadia Mono", "Consolas", "Courier New"]

STYLESHEET = f"""
QWidget {{
    color: {TEXT};
    font-size: 13px;
}}
QMainWindow, #Root {{
    background-color: {BG};
}}
#Header {{
    background-color: {CARD};
    border-bottom: 1px solid {BORDER};
}}
#AppTitle {{
    font-size: 19px;
    font-weight: 600;
    color: {TEXT};
}}
#AppSubtitle {{
    font-size: 12px;
    color: {TEXT_MUTED};
}}
#AppBadge {{
    background-color: {ACCENT};
    color: white;
    border-radius: 8px;
    font-size: 11px;
    font-weight: 700;
    padding: 6px 4px;
}}
QFrame#Card {{
    background-color: {CARD};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QLabel#CardTitle {{
    font-size: 12px;
    font-weight: 700;
    color: {TEXT_MUTED};
    letter-spacing: 0.4px;
}}
QLabel#FieldLabel {{
    font-size: 12px;
    color: {TEXT_MUTED};
}}
QLabel#Hint {{
    font-size: 11px;
    color: {TEXT_MUTED};
}}
QLabel#Value {{
    font-size: 13px;
    font-weight: 600;
}}
QLabel#PageTitle {{
    font-size: 15px;
    font-weight: 600;
}}
QLabel#FileName {{
    font-size: 13px;
    font-weight: 600;
}}
QPushButton {{
    background-color: {CARD};
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 13px;
}}
QPushButton:hover {{
    background-color: #F8FAFC;
    border-color: {ACCENT};
}}
QPushButton:pressed {{
    background-color: {ACCENT_SOFT};
}}
QPushButton:disabled {{
    color: #94A3B8;
    background-color: #F8FAFC;
    border-color: {BORDER};
}}
QPushButton#Primary {{
    background-color: {ACCENT};
    color: white;
    border: 1px solid {ACCENT};
    font-weight: 600;
    padding: 9px 16px;
}}
QPushButton#Primary:hover {{
    background-color: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton#Primary:disabled {{
    background-color: #BFDBFE;
    border-color: #BFDBFE;
    color: #EFF6FF;
}}
QPushButton#Link {{
    border: none;
    background-color: transparent;
    color: {ACCENT};
    padding: 4px 2px;
    font-size: 12px;
}}
QPushButton#Link:hover {{
    color: {ACCENT_HOVER};
    text-decoration: underline;
}}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {CARD};
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    padding: 6px 8px;
    selection-background-color: {ACCENT};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border-color: {ACCENT};
}}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
    background-color: #F8FAFC;
    color: #94A3B8;
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    border: 1px solid {BORDER};
    border-radius: 8px;
    background-color: {CARD};
    selection-background-color: {ACCENT_SOFT};
    selection-color: {TEXT};
    padding: 4px;
    outline: none;
}}
QProgressBar {{
    border: none;
    border-radius: 5px;
    background-color: #E8EDF5;
    height: 10px;
    text-align: center;
    font-size: 10px;
    color: transparent;
}}
QProgressBar::chunk {{
    border-radius: 5px;
    background-color: {ACCENT};
}}
QTabWidget::pane {{
    border: none;
    background-color: transparent;
}}
QTabBar::tab {{
    background-color: transparent;
    color: {TEXT_MUTED};
    padding: 8px 16px;
    margin-right: 4px;
    border-bottom: 2px solid transparent;
    font-size: 13px;
}}
QTabBar::tab:selected {{
    color: {TEXT};
    font-weight: 600;
    border-bottom: 2px solid {ACCENT};
}}
QTabBar::tab:hover {{
    color: {TEXT};
}}
QTableWidget {{
    background-color: {CARD};
    border: 1px solid {BORDER};
    border-radius: 10px;
    gridline-color: transparent;
    selection-background-color: {ACCENT_SOFT};
    selection-color: {TEXT};
    alternate-background-color: #FAFBFD;
}}
QTableWidget::item {{
    padding: 6px 8px;
    border-bottom: 1px solid #F1F5F9;
}}
QHeaderView::section {{
    background-color: #F8FAFC;
    color: {TEXT_MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 8px;
    font-size: 11px;
    font-weight: 700;
}}
QPlainTextEdit#Log {{
    background-color: {CARD};
    border: 1px solid {BORDER};
    border-radius: 10px;
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 11px;
    color: #334155;
    padding: 6px;
}}
QScrollArea {{
    background-color: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background-color: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background-color: #CBD5E1;
    border-radius: 5px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background-color: #94A3B8;
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0px;
}}
QScrollArea#LeftScroll {{
    background-color: {BG};
    border: none;
}}
QScrollArea#LeftScroll QWidget#qt_scrollarea_viewport {{
    background-color: {BG};
}}
QWidget#LeftBody {{
    background-color: {BG};
}}
QStatusBar {{
    background-color: {CARD};
    border-top: 1px solid {BORDER};
    color: {TEXT_MUTED};
    font-size: 11px;
}}
QToolTip {{
    background-color: {TEXT};
    color: white;
    border: none;
    padding: 6px 8px;
    border-radius: 6px;
}}
"""


def ui_font(size: int = 10, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(UI_FAMILIES)
    font.setPointSize(size)
    font.setWeight(weight)
    return font


def mono_font(size: int = 9) -> QFont:
    font = QFont()
    font.setFamilies(MONO_FAMILIES)
    font.setPointSize(size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def available_families() -> list[str]:
    return list(QFontDatabase.families())
