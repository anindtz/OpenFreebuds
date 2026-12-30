from typing import Optional

from PyQt6.QtCore import pyqtSlot, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QWidget, QBoxLayout, QScrollArea, QLabel, QVBoxLayout, QFrame

from openfreebuds_qt.utils.qt_utils import widget_with_layout
from openfreebuds_qt.app.widget import OfbQListItem
from openfreebuds_qt.app.widget.list_header import OfbQListHeader


class OfbQtSettingsTabHelper:
    class Entry:
        def __init__(self, label: str, content: QWidget, section):
            self.label = label
            self.list_item = OfbQListItem(section.root, section.root.tr(label))
            self.content = content
            self.section: OfbQtSettingsTabHelper.Section = section

            section.root_layout.addWidget(self.list_item)
            section.items.append(self)

    class Section:
        def __init__(self, parent: QWidget, label: str, index: int):
            self.label = label
            self.items: list[OfbQtSettingsTabHelper.Entry] = []
            self.index: int = index

            self.root, self.root_layout = widget_with_layout(parent, QBoxLayout.Direction.Down)
            self.list_item: OfbQListHeader = OfbQListHeader(self.root, self.root.tr(label)) if label else None
            self.root_layout.addWidget(self.list_item)

        def set_visible(self, visible: bool):
            self.root.setVisible(visible)

    def __init__(self, tabs_root: QWidget, body_root: QWidget):
        self.tabs_root = tabs_root
        self.root = body_root

        self.root_layout = QBoxLayout(QBoxLayout.Direction.Down)
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(0)
        self.root.setLayout(self.root_layout)

        self.tabs_layout = QBoxLayout(QBoxLayout.Direction.Down)
        self.tabs_layout.setContentsMargins(0, 0, 0, 0)
        self.tabs_layout.setSpacing(0)
        self.tabs_root.setLayout(self.tabs_layout)

        self._active_entry: Optional[OfbQtSettingsTabHelper.Entry] = None
        self._sections: list[OfbQtSettingsTabHelper.Section] = [
            OfbQtSettingsTabHelper.Section(self.tabs_root, "", 0)
        ]

    def set_active_tab(self, section: int, tab: int):
        if self._active_entry is not None:
            self._active_entry.list_item.set_active(False)
            self._active_entry.content.setVisible(False)

        new_active = self._sections[section].items[tab]
        new_active.list_item.set_active(True)
        new_active.content.setVisible(True)
        new_active.content.setFocus()

        self._active_entry = new_active

    @property
    def active_tab(self):
        return self._active_entry

    def _wrap_page(self, label: str, content: QWidget, title: bool = True) -> QWidget:
        # Page frame: title + padded, scrollable body around the settings module
        scroll = QScrollArea(self.root)
        scroll.setObjectName("page_scroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget(scroll)
        body.setObjectName("page_scroll_body")
        lay = QVBoxLayout(body)
        if title:
            lay.setContentsMargins(28, 22, 28, 24)
            lay.setSpacing(10)
            title_label = QLabel(label.rstrip("…").rstrip("."), body)
            title_label.setObjectName("page_title")
            lay.addWidget(title_label)
        else:
            lay.setContentsMargins(0, 0, 0, 0)
        content.setParent(body)
        lay.addWidget(content)
        lay.addStretch(1)
        scroll.setWidget(body)
        return scroll

    def add_tab(self, label: str, content: QWidget, wrap: bool = True, title: bool = True):
        if wrap:
            content = self._wrap_page(label, content, title)
        section_num = len(self._sections) - 1
        tab = len(self._sections[section_num].items)
        entry = OfbQtSettingsTabHelper.Entry(label=label,
                                             content=content,
                                             section=self._sections[section_num])

        @pyqtSlot()
        def _activate(*_):
            self.set_active_tab(section_num, tab)

        @pyqtSlot()
        def _kbd_activate(e: QKeyEvent):
            if e.key() in [Qt.Key.Key_Return, Qt.Key.Key_Space]:
                _activate(e)
            elif e.key() == Qt.Key.Key_Down:
                entry.list_item.focusNextChild()
            elif e.key() == Qt.Key.Key_Up:
                entry.list_item.focusPreviousChild()

        entry.list_item.label.mousePressEvent = _activate
        entry.list_item.label.keyPressEvent = _kbd_activate
        self.root_layout.addWidget(content)
        content.setVisible(False)

        return entry

    def add_section(self, label: str):
        section = len(self._sections)
        entry = OfbQtSettingsTabHelper.Section(self.tabs_root, label=label, index=section)
        # self.tabs_layout.addWidget(entry.list_item)
        self._sections.append(entry)
        return entry

    def finalize_list(self):
        self.tabs_layout.insertStretch(-1, 1)
