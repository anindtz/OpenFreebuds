import tempfile
from pathlib import Path

from PyQt6.QtGui import QPalette


def muted_color(palette: QPalette, weight: float = 0.55) -> str:
    """Text color blended toward the base color, for secondary text and borders."""
    t, b = palette.text().color(), palette.base().color()
    mix = [round(t.getRgb()[i] * weight + b.getRgb()[i] * (1 - weight)) for i in range(3)]
    return "#%02x%02x%02x" % tuple(mix)


PAGE_STYLE = """
QWidget#page_root, QScrollArea#page_scroll, QWidget#page_scroll_body {
    background: palette(window);
    border: none;
}
QLabel#page_title {
    font-size: 22px;
    font-weight: 600;
    padding-bottom: 4px;
}

QGroupBox {
    background: palette(base);
    border: 1px solid %BORDER%;
    border-radius: 12px;
    margin-top: 26px;
    padding: 12px 10px 8px 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 6px;
    top: 4px;
    color: palette(highlight);
    font-weight: 700;
}

QComboBox, QLineEdit {
    border: 1px solid %BORDER%;
    border-radius: 8px;
    padding: 4px 10px;
    min-height: 22px;
    background: palette(base);
}
QComboBox:hover, QLineEdit:hover { border-color: %MUTED%; }
QComboBox:focus, QLineEdit:focus { border-color: palette(highlight); }
QComboBox:disabled { color: %MUTED%; background: palette(window); }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow {
    image: url(%ARROW%);
    width: 10px; height: 10px;
    margin-right: 10px;
}
QComboBox QAbstractItemView {
    border: 1px solid %BORDER%;
    border-radius: 8px;
    padding: 4px;
    background: palette(base);
    selection-background-color: palette(highlight);
    selection-color: palette(highlighted-text);
    outline: none;
}

QPushButton {
    border: 1px solid %BORDER%;
    border-radius: 8px;
    padding: 6px 16px;
    background: palette(base);
}
QPushButton:hover { background: palette(alternate-base); border-color: %MUTED%; }
QPushButton:pressed { background: %BORDER%; }
QPushButton:disabled { color: %MUTED%; }
QPushButton::menu-indicator { width: 0; }

QCheckBox, QRadioButton { spacing: 10px; padding: 3px 0; }
QCheckBox::indicator, QRadioButton::indicator {
    width: 16px; height: 16px;
    border: 1px solid %MUTED%;
    background: palette(base);
}
QCheckBox::indicator { border-radius: 5px; }
QRadioButton::indicator { border-radius: 9px; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    background: palette(highlight);
    border-color: palette(highlight);
}
QCheckBox:disabled, QRadioButton:disabled { color: %MUTED%; }
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled { border-color: %BORDER%; }

QTableWidget, QTableView, QTreeWidget, QTreeView, QListWidget, QListView {
    border: 1px solid %BORDER%;
    border-radius: 10px;
    background: palette(base);
    alternate-background-color: palette(alternate-base);
    gridline-color: %BORDER%;
    selection-background-color: palette(highlight);
    selection-color: palette(highlighted-text);
    padding: 4px;
}
QHeaderView::section {
    background: palette(base);
    border: none;
    border-bottom: 1px solid %BORDER%;
    padding: 6px 8px;
    font-weight: 600;
}

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: %BORDER%; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: %MUTED%; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""


_ARROW_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 10 10">'
              '<path d="M1.5 3.5 L5 7 L8.5 3.5" fill="none" stroke="{color}" stroke-width="1.6" '
              'stroke-linecap="round" stroke-linejoin="round"/></svg>')


def _arrow_path(color: str) -> str:
    folder = Path(tempfile.gettempdir()) / "openfreebuds-ui"
    folder.mkdir(exist_ok=True)
    path = folder / f"arrow_{color.lstrip('#')}.svg"
    if not path.exists():
        path.write_text(_ARROW_SVG.format(color=color))
    return path.as_posix()


def page_style(palette: QPalette) -> str:
    muted = muted_color(palette)
    return (PAGE_STYLE
            .replace("%MUTED%", muted)
            .replace("%BORDER%", muted_color(palette, 0.16))
            .replace("%ARROW%", _arrow_path(muted)))
