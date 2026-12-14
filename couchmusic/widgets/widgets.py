"""Kleine Widgets: SeekBar und Toast."""
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QPen, QBrush, QPainter
from PyQt6.QtWidgets import QSizePolicy, QLabel

from .. import config
from .base import Surface


class SeekBar(Surface):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.frac = 0.0
        self.setFixedHeight(8)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_fraction(self, frac):
        try:
            self.frac = max(0.0, min(1.0, float(frac)))
        except Exception:
            self.frac = 0.0
        self.update()

    def on_paint(self, p, w, h):
        y = h / 2.0
        clear = QPen(QColor(0, 0, 0, 0))
        # Spur
        p.setPen(clear); p.setBrush(QBrush(QColor(*config.RGB_LINE)))
        p.drawRoundedRect(0, int(y - 3), w, 6, 3, 3)
        # Fortschritt
        fw = int(w * self.frac)
        if fw > 0:
            p.setBrush(QBrush(QColor(*config.RGB_ACCENT)))
            p.drawRoundedRect(0, int(y - 3), fw, 6, 3, 3)
            p.setBrush(QBrush(QColor(255, 255, 255, 235)))
            p.drawEllipse(int(fw - 6), int(y - 6), 12, 12)


class Toast(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setVisible(False)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._t = QTimer(self); self._t.setSingleShot(True)
        self._t.timeout.connect(lambda: self.setVisible(False))

    def show_text(self, text, ms=1600):
        self.setText("  " + text + "  ")
        self.adjustSize()
        if self.parent():
            pw, ph = self.parent().width(), self.parent().height()
            self.move((pw - self.width()) // 2, ph - self.height() - 90)
        self.setVisible(True)
        self.raise_()
        self._t.start(ms)
