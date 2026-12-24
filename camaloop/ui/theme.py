# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""The dark theme, taken from khavishauckaloo.github.io.

Near-black surfaces, a monospace face, pill-shaped buttons and a light accent,
so the video is the brightest thing on screen. Green marks what is switched
on, and a tally red is kept for one thing only: the camera being live to
other applications.
"""

import os

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor, QFont, QFontDatabase, QIcon, QPainter,
    QPainterPath, QPalette, QPen, QPixmap,
)
from PyQt5.QtWidgets import QApplication

INK = "#131313"
VOID = "#0b0b0b"
PANEL = "#181818"
RAISED = "#202020"
HOVER = "#2f2f2f"
LINE = "#2c2c2c"
EDGE = "#3a3a3a"
TEXT = "#eeeeee"
MUTED = "#a0a0a0"
FAINT = "#6b6b6b"
ACCENT = "#e5e7eb"
ACCENT_DIM = "#8a8a8a"
ON_ACCENT = "#111111"
GREEN = "#3ecf6e"
LIVE = "#ef5b5b"
OK = GREEN

_MONO = ["Liberation Mono", "Cousine", "JetBrains Mono", "DejaVu Sans Mono", "Monospace"]


def _first_available(candidates):
    families = set(QFontDatabase().families())
    for name in candidates:
        if name in families:
            return name
    return candidates[-1]


def mono_font(size: int = 9) -> QFont:
    font = QFont(_first_available(_MONO))
    font.setPointSize(size)
    return font


STYLESHEET = f"""
QWidget {{
    background: {INK};
    color: {TEXT};
    font-size: 10pt;
}}

QMainWindow, QDialog {{ background: {INK}; }}

QLabel {{ background: transparent; }}
QLabel[role="heading"] {{ font-size: 13pt; font-weight: 600; }}
QLabel[role="sub"] {{ color: {MUTED}; }}
QLabel[role="note"] {{ color: {FAINT}; font-size: 9pt; }}
QLabel[role="value"] {{ color: {ACCENT}; }}

/* --- panels ----------------------------------------------------------- */
QFrame[role="panel"] {{
    background: {PANEL};
    border: 1px solid {LINE};
    border-radius: 8px;
}}
QFrame[role="bar"] {{
    background: {PANEL};
    border: 1px solid {LINE};
    border-radius: 8px;
}}
QFrame[role="divider"] {{ background: {LINE}; max-height: 1px; border: none; }}

/* --- tabs ------------------------------------------------------------- */
QTabWidget::pane {{ border: none; top: -1px; }}
QTabBar::tab {{
    background: transparent;
    color: {MUTED};
    padding: 11px 26px;
    margin-right: 6px;
    border: none;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}
QTabBar::tab:hover:!selected {{ color: {TEXT}; }}

/* --- buttons ---------------------------------------------------------- */
QPushButton {{
    background: {RAISED};
    border: 1px solid {LINE};
    border-radius: 17px;
    padding: 8px 18px;
    min-height: 18px;
    color: {TEXT};
}}
QPushButton:hover {{ background: {HOVER}; border-color: {ACCENT}; }}
QPushButton:pressed {{ background: {INK}; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:checked {{
    background: {ACCENT}; color: {ON_ACCENT}; font-weight: 600;
}}
QPushButton:disabled {{ color: {FAINT}; background: {PANEL}; border-color: {LINE}; }}
QPushButton[tone="primary"] {{
    background: {ACCENT}; color: {ON_ACCENT}; border: none; font-weight: 600;
}}
QPushButton[tone="primary"]:hover {{ background: #ffffff; }}
QPushButton[tone="primary"]:disabled {{ background: {ACCENT_DIM}; color: #333333; }}
QPushButton[tone="live"] {{
    background: {LIVE}; color: {ON_ACCENT}; border: none; font-weight: 600;
}}
QPushButton[tone="live"]:hover {{ background: #ff7a7a; }}
QPushButton[tone="live"]:disabled {{ background: #3a2323; color: #8a6a6a; }}
QPushButton[tone="danger"] {{ color: {LIVE}; }}
QPushButton[tone="danger"]:hover {{ background: #2a1c1c; border-color: #5a3030; }}
QPushButton[compact="1"] {{ padding: 6px 4px; font-size: 12pt; }}

QPushButton[tone="quiet"] {{ background: transparent; border-color: transparent; color: {MUTED}; }}
QPushButton[tone="quiet"]:hover {{ background: {RAISED}; color: {TEXT}; }}

QToolButton {{ background: transparent; border: none; border-radius: 6px; padding: 2px; }}
QToolButton:hover {{ background: {HOVER}; }}

/* --- inputs ----------------------------------------------------------- */
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{
    background: {RAISED};
    border: 1px solid {LINE};
    border-radius: 8px;
    padding: 8px 12px;
    selection-background-color: {ACCENT};
    selection-color: {ON_ACCENT};
}}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {ACCENT};
}}
/* The drop-down subcontrol is left alone on purpose: styling it at all stops
   Fusion drawing the arrow, and a CSS border triangle does not render here. */
QComboBox QAbstractItemView {{
    background: {RAISED};
    border: 1px solid {LINE};
    selection-background-color: {HOVER};
    outline: none;
    padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 14px; border: none; }}

/* --- sliders ---------------------------------------------------------- */
QSlider::groove:horizontal {{
    height: 3px; background: {LINE}; border-radius: 2px;
}}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {TEXT};
    width: 13px; height: 13px;
    margin: -6px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{ background: {ACCENT}; }}
QSlider::groove:horizontal:disabled {{ background: {LINE}; }}
QSlider::sub-page:horizontal:disabled {{ background: {FAINT}; }}
QSlider::handle:horizontal:disabled {{ background: {FAINT}; }}

/* --- checkboxes ------------------------------------------------------- */
QCheckBox {{ spacing: 10px; padding: 2px 0; background: transparent; }}
QCheckBox::indicator {{
    width: 15px; height: 15px;
    border: 1px solid {ACCENT_DIM};
    border-radius: 4px;
    background: {RAISED};
}}
QCheckBox::indicator:checked {{ background: {GREEN}; border-color: {GREEN}; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}

QRadioButton {{ spacing: 10px; padding: 3px 0; background: transparent; }}
QRadioButton::indicator {{
    width: 15px; height: 15px;
    border: 1px solid {ACCENT_DIM};
    border-radius: 8px;
    background: {RAISED};
}}
QRadioButton::indicator:checked {{
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5,
                fx:0.5, fy:0.5, stop:0 {ACCENT}, stop:0.45 {ACCENT},
                stop:0.5 {RAISED}, stop:1 {RAISED});
    border-color: {ACCENT};
}}
QRadioButton::indicator:hover {{ border-color: {ACCENT}; }}
QListWidget {{
    background: {PANEL};
    border: 1px solid {LINE};
    border-radius: 8px;
    padding: 6px;
    outline: none;
}}
QListWidget::item {{ padding: 9px 12px; border-radius: 6px; color: {MUTED}; }}
QListWidget::item:selected {{ background: {HOVER}; color: {TEXT}; }}
QListWidget::item:hover {{ color: {TEXT}; }}

/* --- tables ----------------------------------------------------------- */
QTableWidget {{
    background: {PANEL};
    border: 1px solid {LINE};
    border-radius: 8px;
    gridline-color: transparent;
    selection-background-color: {HOVER};
    selection-color: {TEXT};
    outline: none;
}}
QTableWidget::item {{ padding: 12px 14px; border-bottom: 1px solid {LINE}; }}
QTableWidget::item:selected {{ background: {HOVER}; }}
QHeaderView::section {{
    background: {PANEL};
    text-align: left;
    color: {MUTED};
    padding: 12px 14px;
    border: none;
    border-bottom: 1px solid {LINE};
    font-weight: 500;
}}

/* --- scrollbars ------------------------------------------------------- */
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #4a4a4a; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #8a8a8a; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #4a4a4a; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QProgressBar {{
    background: {VOID}; border: 1px solid {EDGE}; border-radius: 6px;
    min-height: 22px; text-align: center;
}}
QProgressBar::chunk {{ background: #2e9e56; border-radius: 5px; }}

/* --- misc ------------------------------------------------------------- */
QToolTip {{
    background: {RAISED}; color: {TEXT};
    border: 1px solid {LINE}; padding: 6px 8px; border-radius: 6px;
}}
QStatusBar {{ background: {PANEL}; border-top: 1px solid {LINE}; color: {MUTED}; }}
QStatusBar::item {{ border: none; }}
QMenu {{ background: {RAISED}; border: 1px solid {LINE}; padding: 5px; }}
QMenu::item {{ padding: 9px 28px 9px 16px; border-radius: 5px; }}
QMenu::item:selected {{ background: {HOVER}; }}
QPlainTextEdit {{ font-size: 9pt; }}
"""


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")

    font = QFont(_first_available(_MONO))
    font.setPointSize(10)
    app.setFont(font)

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(INK))
    palette.setColor(QPalette.WindowText, QColor(TEXT))
    palette.setColor(QPalette.Base, QColor(RAISED))
    palette.setColor(QPalette.AlternateBase, QColor(PANEL))
    palette.setColor(QPalette.Text, QColor(TEXT))
    palette.setColor(QPalette.Button, QColor(RAISED))
    palette.setColor(QPalette.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.HighlightedText, QColor(ON_ACCENT))
    palette.setColor(QPalette.ToolTipBase, QColor(RAISED))
    palette.setColor(QPalette.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(FAINT))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(FAINT))
    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(FAINT))
    app.setPalette(palette)

    app.setStyleSheet(STYLESHEET)


# --------------------------------------------------------------------------
# The application icon
# --------------------------------------------------------------------------

ICON_PATHS = (
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "packaging", "camaloop.svg",
    ),
    "/usr/share/icons/hicolor/scalable/apps/camaloop.svg",
    os.path.expanduser("~/.local/share/icons/hicolor/scalable/apps/camaloop.svg"),
)


def draw_icon(size: int = 256) -> QPixmap:
    """The mark, painted rather than loaded.

    The installed file is used when it is there, but a tray icon that
    silently turns into nothing because a file was not copied is worse than
    one that is always drawn, so this is the fallback. It draws the same
    shapes as packaging/camaloop.svg.
    """
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.scale(size / 64.0, size / 64.0)

    body = QPainterPath()
    body.addRoundedRect(QRectF(2, 2, 60, 60), 14, 14)
    painter.fillPath(body, QColor("#1e1e1e"))
    painter.setPen(QPen(QColor("#e5e7eb"), 3))
    painter.drawPath(body)

    # The second camera, behind: the one other applications see.
    painter.setPen(QPen(QColor("#a0a0a0"), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    ghost = QPainterPath(QPointF(20, 17))
    ghost.lineTo(45, 17)
    ghost.quadTo(51, 17, 51, 23)
    ghost.lineTo(51, 36)
    painter.drawPath(ghost)

    # The real camera, in front.
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#e5e7eb"))
    painter.drawRoundedRect(QRectF(11, 23, 34, 26), 6, 6)
    painter.setBrush(QColor("#111111"))
    painter.drawEllipse(QRectF(19, 27, 18, 18))
    painter.setBrush(QColor("#3ecf6e"))
    painter.drawEllipse(QRectF(24, 32, 8, 8))
    painter.setBrush(QColor("#ffffff"))
    painter.drawEllipse(QRectF(28.5, 32, 3, 3))

    painter.end()
    return pixmap


def app_icon() -> QIcon:
    """The installed icon if it is there, otherwise one painted on the spot."""
    for candidate in ICON_PATHS:
        if os.path.isfile(candidate):
            icon = QIcon(candidate)
            if not icon.isNull() and icon.availableSizes():
                return icon
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(draw_icon(size))
    return icon
