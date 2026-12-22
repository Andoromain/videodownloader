"""Thème clair / sombre de l'application."""
import subprocess

from PyQt5.QtCore import QObject, QSettings, pyqtSignal
from PyQt5.QtGui import QColor, QPalette

import windows
from icons import ICONS_DIR

SYSTEM, LIGHT, DARK = "system", "light", "dark"
SETTINGS_KEY = "theme"
COLORS = {
    LIGHT: {
        "window": "#f6f7f9", "surface": "#ffffff", "sidebar": "#eef0f4",
        "border": "#dfe3e8", "text": "#1f2933", "muted": "#66717f",
        "disabled": "#a9b1bb", "hover": "#e4e8ee", "selection": "#e3edfd",
        "accent": "#2563eb", "accent_hover": "#1d4ed8", "track": "#e5e8ed",
        "active": "#2563eb", "waiting": "#a15c07", "paused": "#66717f",
        "complete": "#15803d", "error": "#c62828", "removed": "#66717f",
    },
    DARK: {
        "window": "#1b1e23", "surface": "#22262c", "sidebar": "#181a1f",
        "border": "#343a43", "text": "#e6e9ed", "muted": "#9aa4b1",
        "disabled": "#5d6672", "hover": "#2d323a", "selection": "#28395a",
        "accent": "#3b7cf0", "accent_hover": "#5a92f5", "track": "#363c46",
        "active": "#74a5fb", "waiting": "#e9ae55", "paused": "#9aa4b1",
        "complete": "#5cc983", "error": "#f28b82", "removed": "#9aa4b1",
    },
}
STYLE = """
QMainWindow, QDialog, QMessageBox {{ background: {window}; }}
QMenuBar {{ background: {window}; border-bottom: 1px solid {border}; padding: 2px 6px; }}
QMenuBar::item {{ padding: 5px 10px; border-radius: 5px; background: transparent; }}
QMenuBar::item:selected {{ background: {hover}; }}
QMenu {{ background: {surface}; border: 1px solid {border}; padding: 5px; }}
QMenu::item {{ padding: 6px 26px 6px 10px; border-radius: 5px; }}
QMenu::item:selected {{ background: {selection}; color: {text}; }}
QMenu::item:disabled {{ color: {disabled}; }}
QMenu::separator {{ height: 1px; background: {border}; margin: 5px 6px; }}
QToolBar {{ background: {window}; border: none; border-bottom: 1px solid {border};
    padding: 8px 10px; spacing: 4px; }}
QToolBar::separator {{ width: 1px; background: {border}; margin: 5px 6px; }}
QToolButton {{ padding: 7px 10px; border-radius: 6px; border: none; }}
QToolButton:hover {{ background: {hover}; }}
QToolButton:disabled {{ color: {disabled}; background: transparent; }}
QToolButton#primary, QPushButton:default, QPushButton#primary {{
    background: {accent}; color: white; border: 1px solid {accent}; font-weight: 600; }}
QToolButton#primary:hover, QPushButton:default:hover, QPushButton#primary:hover {{
    background: {accent_hover}; }}
QPushButton {{ background: {surface}; border: 1px solid {border}; border-radius: 6px;
    padding: 7px 16px; }}
QPushButton:hover {{ background: {hover}; }}
QPushButton:disabled, QPushButton:default:disabled {{
    background: {track}; border-color: {border}; color: {disabled}; }}
QWidget#sidebar {{ background: {sidebar}; border-right: 1px solid {border}; }}
QLabel#brand {{ font-size: 15px; font-weight: 700; }}
QLabel#muted {{ color: {muted}; }}
QLabel#title {{ font-size: 17px; font-weight: 600; }}
QListWidget#filters {{ background: transparent; border: none; outline: none; }}
QTableView, QTableWidget {{ background: {surface}; border: none; outline: none;
    selection-background-color: {selection}; selection-color: {text}; }}
QTableWidget {{ border: 1px solid {border}; border-radius: 6px; }}
QHeaderView {{ background: {surface}; border: none; }}
QHeaderView::section {{ background: {surface}; color: {muted}; border: none;
    border-bottom: 1px solid {border}; border-right: 1px solid {border};
    padding: 9px 8px; font-weight: 600; }}
QWidget#empty {{ background: {surface}; }}
QLineEdit, QPlainTextEdit, QSpinBox, QComboBox, QDateTimeEdit {{
    background: {surface}; border: 1px solid {border}; border-radius: 6px;
    padding: 6px 8px; selection-background-color: {accent}; selection-color: white; }}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus,
QDateTimeEdit:focus {{ border: 1px solid {accent}; }}
QLineEdit:disabled, QDateTimeEdit:disabled {{ background: {window}; color: {disabled}; }}
QComboBox::drop-down, QDateTimeEdit::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow, QDateTimeEdit::down-arrow {{
    image: url("{icons_dir}/chevron-down.svg"); width: 14px; height: 14px; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; width: 24px; }}
QSpinBox::up-arrow {{ image: url("{icons_dir}/chevron-up.svg"); width: 12px; height: 12px; }}
QSpinBox::down-arrow {{ image: url("{icons_dir}/chevron-down.svg"); width: 12px; height: 12px; }}
QTableWidget::item {{ padding: 6px 8px; border-bottom: 1px solid {border}; }}
QComboBox QAbstractItemView {{ background: {surface}; border: 1px solid {border};
    selection-background-color: {selection}; selection-color: {text}; }}
QStatusBar {{ background: {window}; border-top: 1px solid {border}; color: {muted}; }}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ color: {muted}; padding: 4px 10px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle {{ background: {border}; border-radius: 4px; min-height: 30px;
    min-width: 30px; margin: 1px; }}
QScrollBar::handle:hover {{ background: {disabled}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QToolTip {{ background: {surface}; color: {text}; border: 1px solid {border}; padding: 4px; }}
"""


def system_prefers_dark():
    """Lit le réglage du bureau ; clair si le réglage est absent."""
    if windows.ACTIVE:
        return windows.prefers_dark()
    try:
        result = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            capture_output=True, text=True, timeout=2, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "prefer-dark" in result.stdout


def build_palette(colors):
    palette = QPalette()
    roles = {
        QPalette.Window: "window", QPalette.WindowText: "text",
        QPalette.Base: "surface", QPalette.AlternateBase: "window",
        QPalette.Text: "text", QPalette.Button: "surface",
        QPalette.ButtonText: "text", QPalette.Highlight: "accent",
        QPalette.ToolTipBase: "surface", QPalette.ToolTipText: "text",
        QPalette.Link: "accent",
    }
    for role, name in roles.items():
        palette.setColor(role, QColor(colors[name]))
    palette.setColor(QPalette.HighlightedText, QColor("white"))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(colors["disabled"]))
    if hasattr(QPalette, "PlaceholderText"):
        palette.setColor(QPalette.PlaceholderText, QColor(colors["muted"]))
    return palette


class Theme(QObject):
    """Applique le thème choisi et prévient les vues lors d'un changement."""

    changed = pyqtSignal()

    def __init__(self, app):
        super().__init__(app)
        self._app = app
        self._settings = QSettings("videodownloader", "videodownloader")
        saved = self._settings.value(SETTINGS_KEY, SYSTEM)
        self.mode = saved if saved in (SYSTEM, LIGHT, DARK) else SYSTEM
        self.colors = COLORS[LIGHT]
        app.setStyle("Fusion")
        self._apply()

    def set_mode(self, mode):
        self.mode = mode
        self._settings.setValue(SETTINGS_KEY, mode)
        self._apply()

    def _apply(self):
        dark = self.mode == DARK or (
            self.mode == SYSTEM and system_prefers_dark())
        self.colors = COLORS[DARK if dark else LIGHT]
        self._app.setPalette(build_palette(self.colors))
        self._app.setStyleSheet(STYLE.format(
            icons_dir=ICONS_DIR.replace("\\", "/"), **self.colors))
        self.changed.emit()
