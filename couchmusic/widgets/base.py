"""Gemeinsame Paint-Basis. Jede Fläche füllt zuerst opak ihren Hintergrund
(verhindert schwarze Ein-Frame-Blitzer)."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPen, QBrush, QPainter
from PyQt6.QtWidgets import QWidget

from .. import config


def fill_bg(p, w, h, rgb=config.RGB_BG):
    p.setPen(QPen(QColor(0, 0, 0, 0)))
    p.setBrush(QBrush(QColor(*rgb)))
    p.drawRect(0, 0, w, h)


class Surface(QWidget):
    """QWidget, das seinen Hintergrund garantiert selbst opak malt."""
    BG = config.RGB_BG

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAutoFillBackground(False)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        fill_bg(p, self.width(), self.height(), self.BG)
        self.on_paint(p, self.width(), self.height())
        p.end()

    def on_paint(self, p, w, h):
        pass
