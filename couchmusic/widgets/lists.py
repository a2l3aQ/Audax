"""Controller-Liste. Hoch/Runter bewegt, OK aktiviert, Zurück geht zurück,
A öffnet die Navigation, Links/Rechts wechseln den Tab (kein OK/Zurück)."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QListWidget, QListWidgetItem

from .. import config
from .. import sounds

ROLE = Qt.ItemDataRole.UserRole


def _font(px):
    f = QFont("DejaVu Sans Mono"); f.setPixelSize(int(px)); return f


class NavList(QListWidget):
    activate = pyqtSignal()
    back = pyqtSignal()
    menu = pyqtSignal()             # A
    pause = pyqtSignal()            # Space
    hswitch = pyqtSignal(int)       # Links/Rechts (-1 / +1)
    to_player = pyqtSignal()        # Escape: State + Cursor merken, zum Player
    top_reset = pyqtSignal()        # hoch in den Tab-Namen: State löschen, zum Player

    _NAV = (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Home,
            Qt.Key.Key_End, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setUniformItemSizes(False)
        self.setFont(_font(config.FS_ROW))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def keyPressEvent(self, event):
        k = event.key()
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            sounds.play("select"); self.activate.emit(); return
        if k == Qt.Key.Key_Escape:
            sounds.play("back"); self.to_player.emit(); return
        if k == Qt.Key.Key_A:
            sounds.play("open"); self.menu.emit(); return
        if k == Qt.Key.Key_Space:
            self.pause.emit(); return
        if k == Qt.Key.Key_Left:
            sounds.play("move"); self.hswitch.emit(-1); return
        if k == Qt.Key.Key_Right:
            sounds.play("move"); self.hswitch.emit(1); return
        if k == Qt.Key.Key_Up:
            if self.currentRow() <= self._first_sel():
                sounds.play("back"); return
            sounds.play("move"); super().keyPressEvent(event); self._skip_headers(-1); return
        if k in self._NAV:
            sounds.play("move")
            super().keyPressEvent(event)
            self._skip_headers(1 if k in (Qt.Key.Key_Down, Qt.Key.Key_End, Qt.Key.Key_PageDown) else -1)
            return
        super().keyPressEvent(event)

    def _first_sel(self):
        for i in range(self.count()):
            it = self.item(i)
            if it is not None and (it.flags() & Qt.ItemFlag.ItemIsSelectable):
                return i
        return 0

    def _skip_headers(self, direction):
        n = self.count(); row = self.currentRow(); guard = 0
        while 0 <= row < n and guard < n:
            it = self.item(row)
            if it is not None and (it.flags() & Qt.ItemFlag.ItemIsSelectable):
                break
            row += direction; guard += 1
        if 0 <= row < n:
            self.setCurrentRow(row)

    # ---- Aufbau-Helfer ----
    def add_plain(self, title, payload, trailing="", indent=0):
        pad = "    " * max(0, int(indent))
        it = QListWidgetItem(); it.setData(ROLE, payload); self.addItem(it)
        text = pad + title
        if trailing:
            text += "\u2003\u2003" + trailing
        it.setText(text)
        return it

    def add_sep(self, text=""):
        it = QListWidgetItem(text)
        it.setFlags(Qt.ItemFlag.ItemIsEnabled & ~Qt.ItemFlag.ItemIsSelectable)
        it.setData(ROLE, ("__header__",))
        it.setFont(_font(config.FS_SUB))
        self.addItem(it)

    def select_first(self):
        first = None
        for i in range(self.count()):
            it = self.item(i)
            if it is not None and (it.flags() & Qt.ItemFlag.ItemIsSelectable):
                if first is None:
                    first = i
                if it.data(ROLE) != ("up",):
                    self.setCurrentRow(i); return
        self.setCurrentRow(first if first is not None else 0)

    def payload(self):
        it = self.currentItem()
        return it.data(ROLE) if it else None
