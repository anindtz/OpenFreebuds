from PyQt6.QtWidgets import QLabel, QWidget


class OfbQListHeader(QLabel):
    def __init__(self, parent: QWidget, text: str = ""):
        super().__init__(parent)
        self.setStyleSheet("font-weight: bold;"
                           "font-size: 11px;"
                           "padding: 16px 22px 6px 22px;"
                           "color: palette(highlight)")
        self.setText(text)

    def setText(self, a0: str):
        super().setText(a0.upper())
