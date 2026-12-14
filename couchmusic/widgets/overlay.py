"""A-Menü als Overlay-Panel (rechts angedockt, abgedunkelter Hintergrund).
Aktionen: 'act' (Label + fn) und 'sel' (Label + Optionen, ‹ › umschaltbar)."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPen, QBrush, QPainter
from PyQt6.QtWidgets import QWidget, QFrame, QVBoxLayout, QLabel, QListWidgetItem

from .lists import NavList, ROLE
from .. import config


class MenuList(NavList):
    change = pyqtSignal(int)

    def keyPressEvent(self, event):
        k = event.key()
        if k == Qt.Key.Key_Left:
            self.change.emit(-1); return
        if k == Qt.Key.Key_Right:
            self.change.emit(1); return
        super().keyPressEvent(event)


class OverlayMenu(QWidget):
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("overlay")
        self.setVisible(False)
        self.actions_ = []
        self.panel = QFrame(self); self.panel.setObjectName("menupanel")
        self.title = QLabel("", self.panel); self.title.setObjectName("menutitle")
        self.list = MenuList(rail=False, parent=self.panel); self.list.setObjectName("menulist")
        lay = QVBoxLayout(self.panel); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        lay.addWidget(self.title); lay.addWidget(self.list, 1)
        self.list.activate.connect(self._activate)
        self.list.back.connect(self.close_menu)
        self.list.change.connect(self._change)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(QPen(QColor(0, 0, 0, 0))); p.setBrush(QBrush(QColor(0, 0, 0, 150)))
        p.drawRect(0, 0, self.width(), self.height())
        p.end()

    def resizeEvent(self, _e):
        if self.parent():
            self.setGeometry(0, 0, self.parent().width(), self.parent().height())
        w = min(config.MENU_W_MAX, max(config.MENU_W_MIN, int(self.width() * 0.42)))
        self.panel.setGeometry(self.width() - w, 0, w, self.height())

    def open_menu(self, title, actions):
        self.actions_ = actions
        self.title.setText(title)
        self._render()
        if self.parent():
            self.setGeometry(0, 0, self.parent().width(), self.parent().height())
            w = min(config.MENU_W_MAX, max(config.MENU_W_MIN, int(self.width() * 0.42)))
            self.panel.setGeometry(self.width() - w, 0, w, self.height())
        self.setVisible(True); self.raise_()
        self.list.select_first(); self.list.setFocus()

    def _label(self, a):
        if a["type"] == "sel":
            return "%s      \u2039 %s \u203a" % (a["label"], a["opts"][a["idx"]][0])
        return a["label"]

    def _render(self):
        self.list.clear()
        for a in self.actions_:
            if a.get("type") == "header":
                self.list.add_header(a["label"]); continue
            it = QListWidgetItem(self._label(a))
            it.setData(ROLE, a)
            self.list.addItem(it)
        self.list.select_first()

    def _change(self, direction):
        a = self.list.payload()
        if isinstance(a, dict) and a.get("type") == "sel" and a["opts"]:
            a["idx"] = (a["idx"] + direction) % len(a["opts"])
            self.list.currentItem().setText(self._label(a))
            a["fn"](a["opts"][a["idx"]][1])

    def _activate(self):
        a = self.list.payload()
        if not isinstance(a, dict):
            return
        if a["type"] == "act":
            self.close_menu()
            a["fn"]()
        elif a["type"] == "sel":
            a["idx"] = (a["idx"] + 1) % len(a["opts"])
            self.list.currentItem().setText(self._label(a))
            a["fn"](a["opts"][a["idx"]][1])

    def close_menu(self):
        self.setVisible(False)
        self.closed.emit()