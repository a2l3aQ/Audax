"""Navigations-Overlay: oben eine Tab-Leiste (SoundCloud / Radio), darunter die
Inhaltsliste. Links/Rechts wechselt den Tab. Die App füllt die Liste je nach Tab
und Unteransicht. Hintergrund stark abgedunkelt -> Text gut lesbar."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPen, QBrush, QPainter, QFont
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel

from .. import config
from .. import sounds
from .lists import NavList


class TabBar(QWidget):
    def __init__(self, names, parent=None):
        super().__init__(parent)
        self.setObjectName("tabbar")
        self.names = names; self.active = 0
        self.setFixedHeight(int(config.FS_TAB_ON * 2.0) + 28)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)

    def set_active(self, i):
        self.active = i; self.update()

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width(); h = self.height(); n = len(self.names)
        seg = (w - 2 * config.GUTTER) / max(1, n)
        base = QFont("DejaVu Sans Mono"); 
        for i, name in enumerate(self.names):
            cx = config.GUTTER + seg * (i + 0.5)
            on = (i == self.active)
            f = QFont(base); f.setPixelSize(config.FS_TAB_ON if on else config.FS_TAB)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
            p.setFont(f)
            p.setPen(QPen(QColor(*config.RGB_TEXT) if on else QColor(*config.rgb(config.TEXT_FAINT))))
            r = self.boundingRectF(p, name)
            p.drawText(int(cx - r / 2), int(h * 0.56), name)
            if on:
                p.setPen(QPen(QColor(*config.RGB_TEXT), 3))
                uw = min(seg * 0.5, r + 16)
                p.drawLine(int(cx - uw / 2), int(h * 0.74), int(cx + uw / 2), int(h * 0.74))
        p.end()

    @staticmethod
    def boundingRectF(p, text):
        return p.fontMetrics().horizontalAdvance(text)


class Drawer(QWidget):
    tab_changed = pyqtSignal(int)

    def __init__(self, tabs, parent=None):
        super().__init__(parent)
        self.setObjectName("drawer"); self.setVisible(False)
        self.tabs = tabs; self.active = 0
        self.bar = TabBar(tabs)
        self.subtitle = QLabel(""); self.subtitle.setObjectName("drawersub"); self.subtitle.setVisible(False)
        self.list = NavList(); self.list.setObjectName("drawerlist")
        lay = QVBoxLayout(self); lay.setContentsMargins(0, config.UNIT * 5, 0, config.UNIT * 3); lay.setSpacing(config.UNIT)
        lay.addWidget(self.bar); lay.addWidget(self.subtitle); lay.addWidget(self.list, 1)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(QPen(QColor(0, 0, 0, 0))); p.setBrush(QBrush(QColor(0, 0, 0, config.DRAWER_DIM_A)))
        p.drawRect(0, 0, self.width(), self.height()); p.end()

    def resizeEvent(self, _e):
        if self.parent():
            self.setGeometry(0, 0, self.parent().width(), self.parent().height())

    def _switch(self, d):
        n = len(self.tabs)
        self.active = (self.active + d) % n
        self.bar.set_active(self.active)
        sounds.play("tab")
        self.tab_changed.emit(self.active)

    def set_active(self, i):
        self.active = i % len(self.tabs); self.bar.set_active(self.active)

    def set_subtitle(self, text):
        self.subtitle.setText(text or ""); self.subtitle.setVisible(bool(text))

    def open(self):
        if self.parent():
            self.setGeometry(0, 0, self.parent().width(), self.parent().height())
        self.setVisible(True); self.raise_(); self.list.setFocus()
        sounds.play("open")

    def close(self):
        self.setVisible(False)
