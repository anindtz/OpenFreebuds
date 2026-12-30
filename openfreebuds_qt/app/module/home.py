import json
import os
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, \
    QProgressBar, QCheckBox, QSizePolicy, QButtonGroup, QApplication
from qasync import asyncSlot

from openfreebuds import OfbEventKind, IOpenFreebuds
from openfreebuds_qt.app.module.common import OfbQtCommonModule
from openfreebuds_qt.config import OfbQtConfigParser
from openfreebuds_qt.constants import ASSETS_PATH
from openfreebuds_qt.qt_i18n import get_anc_level_names, get_eq_preset_names
from openfreebuds_qt.utils.core_event import OfbCoreEvent
from openfreebuds_qt.utils.icon.qt_icon import get_img_colored
from openfreebuds_qt.utils.qt_utils import qt_error_handler, blocked_signals

HOME_STYLE = """
#home_root { background: palette(window); }
QFrame#card {
    background: palette(base);
    border: 1px solid palette(midlight);
    border-radius: 14px;
}
QLabel#device_title { font-size: 22px; font-weight: 600; }
QLabel#status_pill {
    padding: 3px 10px;
    border-radius: 10px;
    background: palette(highlight);
    color: palette(highlighted-text);
    font-size: 12px;
    font-weight: 600;
}
QLabel#status_pill[off="true"] {
    background: palette(mid);
    color: palette(window-text);
}
QLabel#card_title {
    font-size: 12px;
    font-weight: 700;
    color: palette(highlight);
    letter-spacing: 1px;
}
QLabel#batt_value { font-size: 21px; font-weight: 600; }
QLabel#batt_label, QLabel#muted { color: %MUTED%; }
QCheckBox { spacing: 10px; }
QCheckBox::indicator {
    width: 16px; height: 16px;
    border: 1px solid %MUTED%;
    border-radius: 5px;
    background: palette(base);
}
QCheckBox::indicator:checked {
    background: palette(highlight);
    border-color: palette(highlight);
}
QProgressBar {
    border: none;
    border-radius: 3px;
    background: palette(alternate-base);
    max-height: 6px;
    min-height: 6px;
}
QProgressBar::chunk { border-radius: 3px; background: palette(highlight); }
QProgressBar[low="true"]::chunk { background: #d9534f; }
QPushButton#mode_button {
    border: 1px solid palette(midlight);
    border-radius: 12px;
    padding: 14px 8px 10px 8px;
    background: palette(base);
    text-align: center;
}
QPushButton#mode_button:hover { background: palette(alternate-base); }
QPushButton#mode_button:checked {
    background: palette(highlight);
    color: palette(highlighted-text);
    border-color: palette(highlight);
}
QPushButton#chip {
    border: 1px solid palette(midlight);
    border-radius: 9px;
    padding: 6px 14px;
    background: palette(base);
}
QPushButton#chip:hover { background: palette(alternate-base); }
QPushButton#chip:checked {
    background: palette(highlight);
    color: palette(highlighted-text);
    border-color: palette(highlight);
}
"""


def _tr(text: str) -> str:
    return QApplication.translate("OfbQtHomeModule", text)


class _Card(QFrame):
    def __init__(self, parent: QWidget, title: str = ""):
        super().__init__(parent)
        self.setObjectName("card")
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(18, 14, 18, 16)
        self.layout_.setSpacing(10)
        if title:
            label = QLabel(title.upper(), self)
            label.setObjectName("card_title")
            self.layout_.addWidget(label)


def _device_image(name: str) -> Path:
    """
    Picture for one device part. User-supplied pictures win over the bundled renders:
    $XDG_DATA_HOME/openfreebuds/device-images/<variant>/<name>, where <variant> is
    the "ui.device_image_variant" config value (default "white"), then the folder itself.
    """
    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    user_dir = data_home / "openfreebuds" / "device-images"
    variant = OfbQtConfigParser.get_instance().get("ui", "device_image_variant", "white")
    for candidate in (user_dir / variant / name, user_dir / name):
        if candidate.is_file():
            return candidate
    return ASSETS_PATH / "render" / name


class _BatteryTile(QWidget):
    RENDER_HEIGHT = 105

    def __init__(self, parent: QWidget, label: str, icon_name: str, text_color, render: str = ""):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.render = QLabel(self)
        self.render.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.render.setFixedHeight(self.RENDER_HEIGHT)
        if render:
            dpr = self.devicePixelRatioF()
            pix = QPixmap(str(_device_image(render)))
            pix = pix.scaledToHeight(round(self.RENDER_HEIGHT * dpr), Qt.TransformationMode.SmoothTransformation)
            pix.setDevicePixelRatio(dpr)
            self.render.setPixmap(pix)
        lay.addWidget(self.render)

        head = QHBoxLayout()
        head.setSpacing(6)
        icon = QLabel(self)
        icon.setPixmap(get_img_colored(icon_name, text_color, "icon/main_window", (18, 18)))
        name = QLabel(label, self)
        name.setObjectName("batt_label")
        head.addWidget(icon)
        head.addWidget(name)
        head.addStretch(1)
        lay.addLayout(head)

        self.value = QLabel("--", self)
        self.value.setObjectName("batt_value")
        lay.addWidget(self.value)

        self.bar = QProgressBar(self)
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)

    def set_level(self, level):
        try:
            value = int(level)
        except (TypeError, ValueError):
            self.value.setText("--")
            self.bar.setValue(0)
            return
        self.value.setText(f"{value}%")
        self.bar.setValue(value)
        self.bar.setProperty("low", "true" if value <= 20 else "false")
        self.bar.style().unpolish(self.bar)
        self.bar.style().polish(self.bar)


class OfbQtHomeModule(OfbQtCommonModule):
    def __init__(self, parent: QWidget, context):
        super().__init__(parent, context)
        self.setObjectName("home_root")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        pal = context.palette()
        t, b = pal.text().color(), pal.base().color()
        muted = "#%02x%02x%02x" % tuple(round(t.getRgb()[i] * 0.55 + b.getRgb()[i] * 0.45) for i in range(3))
        self.setStyleSheet(HOME_STYLE.replace("%MUTED%", muted))

        self.anc_level_names = get_anc_level_names()
        self.eq_names = get_eq_preset_names()
        self._eq_options: list[str] = []
        self._level_options: list[str] = []

        text_color = context.palette().text().color().getRgb()
        hl_text_color = context.palette().highlightedText().color().getRgb()
        self._icon_colors = (text_color, hl_text_color)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        # Header
        header = QHBoxLayout()
        header.setSpacing(12)
        self.device_title = QLabel("OpenFreebuds", self)
        self.device_title.setObjectName("device_title")
        self.status_pill = QLabel(_tr("Not connected"), self)
        self.status_pill.setObjectName("status_pill")
        header.addWidget(self.device_title)
        header.addWidget(self.status_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addStretch(1)
        root.addLayout(header)

        # Disconnected state
        self.empty_card = _Card(self)
        empty_text = QLabel(_tr("Earbuds are not connected. Open the case near this laptop, "
                                "or pick a device in “Select device”."), self.empty_card)
        empty_text.setWordWrap(True)
        empty_text.setObjectName("muted")
        self.empty_card.layout_.addWidget(empty_text)
        root.addWidget(self.empty_card)

        # Battery
        self.battery_card = _Card(self, _tr("Battery"))
        batt_row = QHBoxLayout()
        batt_row.setSpacing(28)
        self.batt_l = _BatteryTile(self.battery_card, _tr("Left"), "batt_l", text_color, "bud_l.png")
        self.batt_c = _BatteryTile(self.battery_card, _tr("Case"), "batt_c", text_color, "case.png")
        self.batt_r = _BatteryTile(self.battery_card, _tr("Right"), "batt_r", text_color, "bud_r.png")
        for tile in (self.batt_l, self.batt_c, self.batt_r):
            batt_row.addWidget(tile, 1)
        self.battery_card.layout_.addLayout(batt_row)
        root.addWidget(self.battery_card)

        # Noise control
        self.anc_card = _Card(self, _tr("Noise control"))
        mode_row = QHBoxLayout()
        mode_row.setSpacing(10)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}
        for code, icon_name, label in (
                ("cancellation", "anc_on", _tr("Noise cancelling")),
                ("awareness", "anc_awr", _tr("Awareness")),
                ("normal", "anc_off", _tr("Off")),
        ):
            btn = QPushButton(label, self.anc_card)
            btn.setObjectName("mode_button")
            btn.setCheckable(True)
            btn.setIconSize(QSize(28, 28))
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("icon_name", icon_name)
            btn.clicked.connect(lambda _, c=code: self._on_mode(c))
            self.mode_group.addButton(btn)
            self.mode_buttons[code] = btn
            mode_row.addWidget(btn)
        self.anc_card.layout_.addLayout(mode_row)
        self._refresh_mode_icons()

        self.level_root = QWidget(self.anc_card)
        level_lay = QHBoxLayout(self.level_root)
        level_lay.setContentsMargins(0, 4, 0, 0)
        level_lay.setSpacing(8)
        level_label = QLabel(_tr("Level"), self.level_root)
        level_label.setObjectName("muted")
        level_lay.addWidget(level_label)
        self.level_chips_lay = QHBoxLayout()
        self.level_chips_lay.setSpacing(6)
        level_lay.addLayout(self.level_chips_lay)
        level_lay.addStretch(1)
        self.level_group = QButtonGroup(self)
        self.level_group.setExclusive(True)
        self.anc_card.layout_.addWidget(self.level_root)
        root.addWidget(self.anc_card)

        # Sound
        self.sound_card = _Card(self, _tr("Sound"))
        eq_row = QHBoxLayout()
        eq_row.setSpacing(8)
        eq_label = QLabel(_tr("Equalizer"), self.sound_card)
        eq_label.setObjectName("muted")
        eq_row.addWidget(eq_label)
        self.eq_chips_lay = QHBoxLayout()
        self.eq_chips_lay.setSpacing(6)
        eq_row.addLayout(self.eq_chips_lay)
        eq_row.addStretch(1)
        self.eq_group = QButtonGroup(self)
        self.eq_group.setExclusive(True)
        self.eq_root = QWidget(self.sound_card)
        self.eq_root.setLayout(eq_row)
        self.sound_card.layout_.addWidget(self.eq_root)

        self.low_latency_toggle = QCheckBox(_tr("Low latency mode (for games and video)"), self.sound_card)
        self.low_latency_toggle.toggled.connect(self._on_low_latency)
        self.sound_card.layout_.addWidget(self.low_latency_toggle)
        root.addWidget(self.sound_card)

        root.addStretch(1)
        self._set_connected(False)

    # ---- helpers ----

    def _refresh_mode_icons(self):
        text_color, hl_color = self._icon_colors
        for btn in self.mode_buttons.values():
            color = hl_color if btn.isChecked() else text_color
            btn.setIcon(QIcon(get_img_colored(btn.property("icon_name"), color, "icon/main_window")))

    def _set_connected(self, connected: bool):
        self._connected = connected
        self.empty_card.setVisible(not connected)
        self.battery_card.setVisible(connected)
        self.anc_card.setVisible(connected)
        self.sound_card.setVisible(connected)
        self.status_pill.setText(_tr("Connected") if connected else _tr("Not connected"))
        self.status_pill.setProperty("off", "false" if connected else "true")
        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

    @staticmethod
    def _clear_chips(layout: QHBoxLayout, group: QButtonGroup):
        for btn in group.buttons():
            group.removeButton(btn)
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _make_chip(self, parent: QWidget, text: str, checked: bool, callback) -> QPushButton:
        chip = QPushButton(text, parent)
        chip.setObjectName("chip")
        chip.setCheckable(True)
        chip.setChecked(checked)
        chip.setCursor(Qt.CursorShape.PointingHandCursor)
        chip.clicked.connect(callback)
        return chip

    # ---- update ----

    async def update_ui(self, event: OfbCoreEvent):
        async with qt_error_handler("OfbQtHomeModule_UpdateUi", self.ctx):
            force = False
            if event.kind_match(OfbEventKind.STATE_CHANGED):
                state = await self.ofb.get_state()
                connected = state == IOpenFreebuds.STATE_CONNECTED
                self._set_connected(connected)
                force = True
                if connected:
                    title, _ = await self.ofb.get_device_tags()
                    self.device_title.setText(title)
                elif state == IOpenFreebuds.STATE_WAIT:
                    self.device_title.setText("OpenFreebuds")
                    self.status_pill.setText(_tr("Connecting…"))

            if event.is_changed("battery", "") or force:
                battery = await self.ofb.get_property("battery")
                self.battery_card.setVisible(self._connected and battery is not None)
                if battery is not None:
                    is_tws = "case" in battery
                    self.batt_l.setVisible(is_tws)
                    self.batt_r.setVisible(is_tws)
                    self.batt_c.render.setVisible(is_tws)
                    self.batt_l.set_level(battery.get("left"))
                    self.batt_r.set_level(battery.get("right"))
                    self.batt_c.set_level(battery.get("case" if is_tws else "global"))

            if event.is_changed("anc") or force:
                anc = await self.ofb.get_property("anc")
                self.anc_card.setVisible(self._connected and anc is not None)
                if anc is not None:
                    self._update_anc(anc)

            if event.is_changed("sound") or force:
                options = await self.ofb.get_property("sound", "equalizer_preset_options")
                current = await self.ofb.get_property("sound", "equalizer_preset")
                self.eq_root.setVisible(options is not None)
                if options is not None:
                    self._update_eq(options.split(","), current)

            if event.is_changed("config", "low_latency") or force:
                value = await self.ofb.get_property("config", "low_latency")
                self.low_latency_toggle.setVisible(value is not None)
                with blocked_signals(self.low_latency_toggle):
                    self.low_latency_toggle.setChecked(value == "true")
                    self.low_latency_toggle.setEnabled(True)

    def _update_anc(self, anc: dict):
        mode = anc.get("mode")
        for code, btn in self.mode_buttons.items():
            btn.setChecked(code == mode)
        self._refresh_mode_icons()

        level = anc.get("level")
        options_raw = anc.get("level_options")
        self.level_root.setVisible(level is not None and bool(options_raw))
        if level is None or not options_raw:
            return
        options = options_raw.split(",")
        if options == self._level_options:
            for btn in self.level_group.buttons():
                btn.setChecked(btn.property("code") == level)
            return
        self._level_options = options
        self._clear_chips(self.level_chips_lay, self.level_group)
        for code in options:
            chip = self._make_chip(self.level_root, self.anc_level_names.get(code, code), code == level,
                                   lambda _, c=code: self._on_level(c))
            chip.setProperty("code", code)
            self.level_group.addButton(chip)
            self.level_chips_lay.addWidget(chip)

    def _update_eq(self, options: list[str], current: Optional[str]):
        if options == self._eq_options:
            for btn in self.eq_group.buttons():
                btn.setChecked(btn.property("code") == current)
            return
        self._eq_options = options
        self._clear_chips(self.eq_chips_lay, self.eq_group)
        for code in options:
            chip = self._make_chip(self.eq_root, self.eq_names.get(code, code), code == current,
                                   lambda _, c=code: self._on_eq(c))
            chip.setProperty("code", code)
            self.eq_group.addButton(chip)
            self.eq_chips_lay.addWidget(chip)

    # ---- actions ----

    @asyncSlot()
    async def _on_mode(self, code: str):
        async with qt_error_handler("OfbQtHomeModule_SetMode", self.ctx):
            await self.ofb.set_property("anc", "mode", code)

    @asyncSlot()
    async def _on_level(self, code: str):
        async with qt_error_handler("OfbQtHomeModule_SetLevel", self.ctx):
            await self.ofb.set_property("anc", "level", code)

    @asyncSlot()
    async def _on_eq(self, code: str):
        async with qt_error_handler("OfbQtHomeModule_SetEq", self.ctx):
            await self.ofb.set_property("sound", "equalizer_preset", code)

    @asyncSlot(bool)
    async def _on_low_latency(self, value: bool):
        async with qt_error_handler("OfbQtHomeModule_SetLowLatency", self.ctx):
            self.low_latency_toggle.setEnabled(False)
            await self.ofb.set_property("config", "low_latency", json.dumps(value))
