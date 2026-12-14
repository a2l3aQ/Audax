"""Modal-Overlay für Aktionen: Buttons (act), Selektoren (sel), Checkboxen (check).
Jede Aktion sauber getrennt; Links/Rechts schalten Selektoren (kein OK/Zurück)."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPen, QBrush, QPainter
from PyQt6.QtWidgets import QWidget, QFrame, QVBoxLayout, QLabel, QListWidget, QListWidgetItem

from .. import config
from .. import sounds

ROLE = Qt.ItemDataRole.UserRole

try:
    from PyQt6.QtWidgets import QStyledItemDelegate, QStyle

    class _CurrentBorderDelegate(QStyledItemDelegate):
        """Innere Border um den 'current'-Eintrag; invertiert wenn ausgewählt."""
        def paint(self, painter, option, index):
            super().paint(painter, option, index)
            c = index.data(ROLE)
            if not (isinstance(c, dict) and c.get("current")):
                return
            sel = bool(option.state & QStyle.StateFlag.State_Selected)
            col = QColor(0, 0, 0) if sel else QColor(244, 244, 245)
            r = option.rect.adjusted(5, 4, -6, -5)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setBrush(Qt.BrushStyle.NoBrush); painter.setPen(QPen(col, 3))
            painter.drawRoundedRect(r, 7, 7)
            painter.restore()
    _HAVE_DELEGATE = True
except Exception:
    _HAVE_DELEGATE = False


class _MList(QListWidget):
    activate = pyqtSignal()
    close = pyqtSignal()
    pause = pyqtSignal()
    hsel = pyqtSignal(int)
    _NAV = (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Home, Qt.Key.Key_End)

    def __init__(self, parent=None):
        super().__init__(parent)
        from PyQt6.QtGui import QFont
        f = QFont("DejaVu Sans Mono"); f.setPixelSize(int(config.FS_ROW)); self.setFont(f)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        if _HAVE_DELEGATE:
            try:
                self.setItemDelegate(_CurrentBorderDelegate(self))
            except Exception:
                pass

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Space:
            self.pause.emit(); return
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            sounds.play("select"); self.activate.emit(); return
        if k in (Qt.Key.Key_Escape, Qt.Key.Key_A):
            sounds.play("back"); self.close.emit(); return
        if k == Qt.Key.Key_Left:
            sounds.play("move"); self.hsel.emit(-1); return
        if k == Qt.Key.Key_Right:
            sounds.play("move"); self.hsel.emit(1); return
        if k in self._NAV:
            sounds.play("move")
            super().keyPressEvent(e); self._skip(1 if k in (Qt.Key.Key_Down, Qt.Key.Key_End) else -1); return
        super().keyPressEvent(e)

    def _skip(self, d):
        n = self.count(); r = self.currentRow(); g = 0
        while 0 <= r < n and g < n:
            if self.item(r).flags() & Qt.ItemFlag.ItemIsSelectable:
                break
            r += d; g += 1
        if 0 <= r < n:
            self.setCurrentRow(r)


class Modal(QWidget):
    closed = pyqtSignal()
    pause = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("overlay"); self.setVisible(False)
        self.controls = []
        self._reorder = None; self._rebuild = None
        self.panel = QFrame(self); self.panel.setObjectName("modalpanel")
        self.title = QLabel("", self.panel); self.title.setObjectName("modaltitle")
        self.list = _MList(self.panel); self.list.setObjectName("modallist")
        lay = QVBoxLayout(self.panel); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        lay.addWidget(self.title); lay.addWidget(self.list, 1)
        self.list.activate.connect(self._activate)
        self.list.close.connect(self.close_modal)
        self.list.hsel.connect(self._hsel)
        self.list.pause.connect(self.pause.emit)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(QPen(QColor(0, 0, 0, 0))); p.setBrush(QBrush(QColor(0, 0, 0, 170)))
        p.drawRect(0, 0, self.width(), self.height()); p.end()

    def _place(self):
        if self.parent():
            self.setGeometry(0, 0, self.parent().width(), self.parent().height())
        w = min(config.MODAL_W, int(self.width() * 0.82))
        rows = max(1, sum(1 for c in self.controls if c.get("type") != "header"))
        h = min(int(self.height() * 0.8), 160 + rows * 84 + 120)
        self.panel.setGeometry((self.width() - w) // 2, (self.height() - h) // 2, w, h)

    def open_modal(self, title, controls, reorder=None, rebuild=None):
        self.controls = controls; self.title.setText(title)
        self._reorder = reorder; self._rebuild = rebuild
        self._render(); self._place()
        self.setVisible(True); self.raise_()
        self._select_current_or_first(); self.list.setFocus()
        sounds.play("open")

    def _select_current_or_first(self):
        for i, c in enumerate(self.controls):
            if isinstance(c, dict) and c.get("current"):
                self.list.setCurrentRow(i); return
        self._select_first()

    def _select_first(self):
        for i in range(self.list.count()):
            if self.list.item(i).flags() & Qt.ItemFlag.ItemIsSelectable:
                self.list.setCurrentRow(i); return

    def _text(self, c):
        t = c["type"]
        if t == "sel":
            return "%s   \u2039 %s \u203a" % (c["label"], c["opts"][c["idx"]][0])
        if t == "check":
            return ("\u25a3  " if c.get("checked") else "\u25a2  ") + c["label"]
        return c["label"]

    def _render(self):
        from PyQt6.QtGui import QFont
        hf = QFont("DejaVu Sans Mono"); hf.setPixelSize(int(config.FS_SUB))
        self.list.clear()
        for c in self.controls:
            if c.get("type") == "header":
                it = QListWidgetItem(c["label"])
                it.setFlags(Qt.ItemFlag.ItemIsEnabled & ~Qt.ItemFlag.ItemIsSelectable)
                it.setFont(hf)
            else:
                it = QListWidgetItem(self._text(c))
            it.setData(ROLE, c)
            self.list.addItem(it)

    def _cur(self):
        it = self.list.currentItem()
        return it.data(ROLE) if it else None

    def _hsel(self, d):
        c = self._cur()
        if isinstance(c, dict) and self._reorder is not None and c.get("move"):
            row = self.list.currentRow()
            ni = self._reorder(row, d)
            if self._rebuild is not None:
                self.controls = self._rebuild(); self._render()
            if ni is not None and 0 <= ni < self.list.count():
                self.list.setCurrentRow(ni)
            return
        if isinstance(c, dict) and c.get("type") == "sel" and c["opts"]:
            c["idx"] = (c["idx"] + d) % len(c["opts"])
            self.list.currentItem().setText(self._text(c)); c["fn"](c["opts"][c["idx"]][1])

    def _activate(self):
        c = self._cur()
        if not isinstance(c, dict):
            return
        t = c["type"]
        if t == "act":
            self.close_modal(); c["fn"]()
        elif t == "sel":
            c["idx"] = (c["idx"] + 1) % len(c["opts"])
            self.list.currentItem().setText(self._text(c)); c["fn"](c["opts"][c["idx"]][1])
        elif t == "check":
            c["checked"] = not c.get("checked"); self.list.currentItem().setText(self._text(c)); c["fn"](c["checked"])

    def close_modal(self):
        self.setVisible(False); sounds.play("close"); self.closed.emit()


class InputOverlay(QWidget):
    submitted = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        from PyQt6.QtWidgets import QLineEdit
        self.setObjectName("overlay"); self.setVisible(False)
        self.panel = QFrame(self); self.panel.setObjectName("modalpanel")
        self.prompt = QLabel("", self.panel); self.prompt.setObjectName("modaltitle")
        self.edit = QLineEdit(self.panel); self.edit.setObjectName("input")
        lay = QVBoxLayout(self.panel); lay.setContentsMargins(config.PANEL_GUTTER, config.UNIT * 3,
                                                               config.PANEL_GUTTER, config.UNIT * 3)
        lay.setSpacing(config.UNIT * 2)
        lay.addWidget(self.prompt); lay.addWidget(self.edit)
        self.edit.returnPressed.connect(self._ok)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setPen(QPen(QColor(0, 0, 0, 0))); p.setBrush(QBrush(QColor(0, 0, 0, 170)))
        p.drawRect(0, 0, self.width(), self.height()); p.end()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.setVisible(False); self.cancelled.emit()
        else:
            super().keyPressEvent(e)

    def open_input(self, prompt, initial=""):
        if self.parent():
            self.setGeometry(0, 0, self.parent().width(), self.parent().height())
        w = min(config.MODAL_W, int(self.width() * 0.82))
        self.panel.setGeometry((self.width() - w) // 2, int(self.height() * 0.32), w, 220)
        self.prompt.setText(prompt); self.edit.setText(initial)
        self.setVisible(True); self.raise_(); self.edit.setFocus(); self.edit.selectAll()

    def _ok(self):
        self.setVisible(False); self.submitted.emit(self.edit.text())
