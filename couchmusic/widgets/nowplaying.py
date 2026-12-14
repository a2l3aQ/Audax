"""Player. Gleichmäßiger Blur über die ganze Fläche, Platten oben, darunter
Titel/Interpret und ein Steuerband (Seekbar + Button-Reihe). Fokus zwei
vertikale Zonen: Seekbar (oben) und Button-Reihe (unten). In der Reihe von links
nach rechts: Shuffle, Repeat, Vorheriger, Play/Pause, Nächster, Lautsprecher.
Ohne Eingabe verschwindet der Fokus; dann ist nur die Seekbar sichtbar.

Tasten: Hoch/Runter = Zone; Links/Rechts = Seekbar spult bzw. Button wählen
(im Lautstärke-/Seek-/Vol-Modus regeln); OK = aktivieren; Space = Pause; A =
Optionen-Modal; Zurück = Tab-Navigation; [ ] = Titel."""
import math
from PyQt6.QtCore import Qt, QTimer, QPointF, QRectF, pyqtSignal
from PyQt6.QtGui import QColor, QPen, QBrush, QFont, QPolygonF
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel

from .. import config
from .. import sounds
from .base import Surface


class _NextRow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.idx = QLabel(""); self.idx.setObjectName("nextidx")
        self.title = QLabel(""); self.title.setObjectName("nextrow")
        self.artist = QLabel(""); self.artist.setObjectName("nextartist")
        self.artist.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(14)
        lay.addWidget(self.idx); lay.addWidget(self.title, 1); lay.addWidget(self.artist)

    def set(self, n, title, artist):
        self.idx.setText(str(n) if title else "")
        self.title.setText(title or ""); self.artist.setText(artist or "")


class NowPlaying(Surface):
    seek_rel = pyqtSignal(int)
    volume = pyqtSignal(int)
    toggle = pyqtSignal()
    menu = pyqtSignal()              # Zurück -> Tabs
    options = pyqtSignal()           # A -> Modal
    prevtrack = pyqtSignal()
    nexttrack = pyqtSignal()
    shuffle_toggle = pyqtSignal()
    repeat_cycle = pyqtSignal()

    def __init__(self, analyzer=None, parent=None):
        super().__init__(parent)
        self.setObjectName("nowplaying")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        from .deckstage import PlatterField
        self.field = PlatterField()
        self.analyzer = analyzer
        self.live = False
        self.playing = False
        self.sh = False; self.rep = "off"
        self.bg_cur = None; self.bg_prev = None; self.bg_fade = 1.0
        self.bass = 0.0

        self.zone = 0                # 0 = Seekbar, 1 = Button-Reihe
        self.btn = 3                 # Index in _btns(); Standard = Play
        self.vol_mode = False
        self.focus_active = False
        self.frac = 0.0; self.vol_frac = 0.85; self.vol_pct = 85

        self.title = QLabel("\u2014"); self.title.setObjectName("nptitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignHCenter); self.title.setWordWrap(True)
        self.artist = QLabel(""); self.artist.setObjectName("npartist")
        self.artist.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.live_badge = QLabel("\u25cf  LIVE"); self.live_badge.setObjectName("nplive")
        self.live_badge.setAlignment(Qt.AlignmentFlag.AlignHCenter); self.live_badge.setVisible(False)

        self.band = QWidget(); self.band.setFixedHeight(170)

        self.next_head = QLabel("ALS N\u00c4CHSTES"); self.next_head.setObjectName("nexthead")
        self.next_rows = [_NextRow() for _ in range(3)]
        self.nextbox = QWidget(); self.nextbox.setFixedHeight(config.UNIT * 21)
        nbox = QVBoxLayout(self.nextbox); nbox.setSpacing(config.UNIT // 2)
        nbox.setContentsMargins(0, 0, 0, 0)
        nbox.addWidget(self.next_head)
        for r in self.next_rows:
            nbox.addWidget(r)
        nbox.addStretch(1)

        g = config.GUTTER; u = config.UNIT
        lay = QVBoxLayout(self); lay.setContentsMargins(g, u * 3, g, u * 3); lay.setSpacing(u)
        lay.addStretch(5)
        lay.addWidget(self.title)
        lay.addWidget(self.artist)
        lay.addWidget(self.live_badge)
        lay.addWidget(self.band)
        lay.addSpacing(u)
        lay.addWidget(self.nextbox)

        self._idle = QTimer(self); self._idle.setSingleShot(True)
        self._idle.timeout.connect(self._go_idle)
        self._timer = QTimer(self); self._timer.timeout.connect(self._tick)
        self._timer.start(16)        # ~60 fps, weiche Animation
        self._last = None

    # ---- Fokus / Buttons ----
    def _btns(self):
        return ["play", "vol"] if self.live else ["shuffle", "repeat", "prev", "play", "next", "vol"]

    def _btn_name(self):
        b = self._btns(); self.btn = max(0, min(self.btn, len(b) - 1)); return b[self.btn]

    def reset_focus(self):
        self.focus_active = False; self.vol_mode = False; self.zone = 0
        self.btn = self._btns().index("play"); self._idle.stop(); self.update()

    def _wake(self):
        """Erste Eingabe holt den Fokus zurück (auf die Seekbar bzw. Reihe)."""
        self.focus_active = True
        self.zone = 1 if self.live else 0
        self.btn = self._btns().index("play")
        self._kick_idle()

    def _kick_idle(self):
        self.focus_active = True; self._idle.start(config.IDLE_MS); self.update()

    def _go_idle(self):
        self.focus_active = False; self.vol_mode = False; self.update()

    def _set_zone(self, d):
        if self.live:
            self.zone = 1; return
        self.zone = max(0, min(self.zone + d, 1))
        if self.zone == 1 and self.btn != self._btns().index("vol"):
            self.btn = self._btns().index("play")
        self.vol_mode = False

    def _select(self, d):
        b = self._btns(); self.btn = max(0, min(self.btn + d, len(b) - 1))

    def _activate(self):
        if self.zone == 0 and not self.live:
            self.toggle.emit(); return
        name = self._btn_name()
        if name == "play":
            self.toggle.emit()
        elif name == "prev":
            self.prevtrack.emit()
        elif name == "next":
            self.nexttrack.emit()
        elif name == "shuffle":
            self.shuffle_toggle.emit()
        elif name == "repeat":
            self.repeat_cycle.emit()
        elif name == "vol":
            self.vol_mode = True

    # ---- Tasten ----
    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Space:
            sounds.play("toggle"); self.toggle.emit(); self._kick_idle(); return
        if k == Qt.Key.Key_A:
            sounds.play("open"); self.options.emit(); return
        if k == Qt.Key.Key_BracketLeft:
            sounds.play("move"); self.prevtrack.emit(); self._kick_idle(); return
        if k == Qt.Key.Key_BracketRight:
            sounds.play("move"); self.nexttrack.emit(); self._kick_idle(); return
        if not self.focus_active:
            if k in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right,
                     Qt.Key.Key_Return, Qt.Key.Key_Enter):
                sounds.play("move"); self._wake(); return
            if k == Qt.Key.Key_Escape:
                sounds.play("back"); self.menu.emit(); return
            return super().keyPressEvent(e)
        self._kick_idle()
        if self.vol_mode:
            if k == Qt.Key.Key_Left:
                sounds.play("move"); self.volume.emit(-1)
            elif k == Qt.Key.Key_Right:
                sounds.play("move"); self.volume.emit(1)
            elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape, Qt.Key.Key_Down):
                self.vol_mode = False
            elif k == Qt.Key.Key_Up:
                self.vol_mode = False; self._set_zone(-1)
            self.update(); return
        if k == Qt.Key.Key_Up:
            sounds.play("move"); self._set_zone(-1)
        elif k == Qt.Key.Key_Down:
            sounds.play("move"); self._set_zone(1)
        elif k == Qt.Key.Key_Left:
            sounds.play("move"); self.seek_rel.emit(-10) if self.zone == 0 and not self.live else self._select(-1)
        elif k == Qt.Key.Key_Right:
            sounds.play("move"); self.seek_rel.emit(10) if self.zone == 0 and not self.live else self._select(1)
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            sounds.play("select"); self._activate()
        elif k == Qt.Key.Key_Escape:
            sounds.play("back"); self.menu.emit()
        else:
            return super().keyPressEvent(e)
        self.update()

    # ---- Malen ----
    def on_paint(self, p, w, h):
        p.setRenderHint(p.RenderHint.SmoothPixmapTransform, True)
        if self.bg_prev is not None and self.bg_fade < 1.0:
            self._blur(p, w, h, self.bg_prev, 1.0 - self.bg_fade)
        if self.bg_cur is not None:
            self._blur(p, w, h, self.bg_cur, self.bg_fade if self.bg_prev is not None else 1.0)
        ov = max(60, config.BG_OVERLAY_A - int(self.bass * config.BASS_DIM))
        p.setPen(QPen(QColor(0, 0, 0, 0)))
        p.setBrush(QBrush(QColor(config.RGB_BG[0], config.RGB_BG[1], config.RGB_BG[2], ov)))
        p.drawRect(0, 0, w, h)
        top = config.UNIT * 3
        bottom = self.title.y() if self.title.y() > top else int(h * 0.5)
        self.field.paint(p, 0, top, w, max(60, bottom - top), self.live)
        self._band(p)

    def _band(self, p):
        g = self.band.geometry()
        if g.width() <= 0:
            return
        x0, x1 = g.x(), g.x() + g.width()
        seek_y = g.y() + 16
        ctrl_y = g.y() + g.height() - 30
        # Seekbar (Dicke zeigt Fokus)
        if not self.live:
            seek_foc = self.focus_active and self.zone == 0
            th = 9 if seek_foc else 4
            p.setPen(QPen(QColor(0, 0, 0, 0)))
            p.setBrush(QBrush(QColor(*config.RGB_LINE)))
            p.drawRoundedRect(x0, int(seek_y - th / 2), x1 - x0, th, th / 2, th / 2)
            fw = int((x1 - x0) * self.frac)
            if fw > 0:
                p.setBrush(QBrush(QColor(*config.RGB_ACCENT)))
                p.drawRoundedRect(x0, int(seek_y - th / 2), fw, th, th / 2, th / 2)
                kr = 9 if seek_foc else 6
                p.setBrush(QBrush(QColor(255, 255, 255, 240)))
                p.drawEllipse(QPointF(x0 + fw, seek_y), kr, kr)
            self._times(p, x0, x1, seek_y + 22)
        # Lautstärke-Slider, wenn der Lautsprecher fokussiert ist
        if self.focus_active and self.zone == 1 and self._btn_name() == "vol":
            self._vol_slider(p, (x0 + x1) / 2.0, ctrl_y - 52)
        # Button-Reihe nur bei aktivem Fokus
        if self.focus_active:
            self._controls(p, (x0 + x1) / 2.0, ctrl_y)

    def _times(self, p, x0, x1, y):
        f = QFont("DejaVu Sans Mono"); f.setPixelSize(config.FS_NP_TIME); p.setFont(f)
        p.setPen(QPen(QColor(*config.rgb(config.TEXT_DIM))))
        p.drawText(x0, int(y), self._fmt(self._pos))
        dur = self._fmt(self._dur) if self._dur else "\u2014"
        adv = p.fontMetrics().horizontalAdvance(dur)
        p.drawText(int(x1 - adv), int(y), dur)

    def _vol_slider(self, p, cx, y):
        w = 360; x0 = cx - w / 2.0
        th = 9 if self.vol_mode else 5
        p.setPen(QPen(QColor(0, 0, 0, 0))); p.setBrush(QBrush(QColor(*config.RGB_LINE)))
        p.drawRoundedRect(int(x0), int(y - th / 2), w, th, th / 2, th / 2)
        fw = int(w * self.vol_frac)
        p.setBrush(QBrush(QColor(*config.RGB_ACCENT)))
        p.drawRoundedRect(int(x0), int(y - th / 2), fw, th, th / 2, th / 2)
        p.setBrush(QBrush(QColor(255, 255, 255, 240)))
        p.drawEllipse(QPointF(x0 + fw, y), 8, 8)
        f = QFont("DejaVu Sans Mono"); f.setPixelSize(config.FS_NP_TIME); p.setFont(f)
        p.setPen(QPen(QColor(*config.rgb(config.TEXT_DIM))))
        p.drawText(int(x0 + w + 16), int(y + 7), "%d%%" % self.vol_pct)

    def _controls(self, p, cx, cy):
        b = self._btns(); n = len(b)
        sp = 120; R = 40
        total = (n - 1) * sp
        sx = cx - total / 2.0
        text = QColor(*config.RGB_TEXT); dim = QColor(*config.rgb(config.TEXT_DIM))
        black = QColor(*config.RGB_BG)
        for i, name in enumerate(b):
            x = sx + i * sp
            sel = self.zone == 1 and i == self.btn
            base = text if name == "play" else dim
            if sel:
                p.setPen(QPen(QColor(0, 0, 0, 0))); p.setBrush(QBrush(text))
                p.drawEllipse(QPointF(x, cy), R, R)
                col = black
            else:
                col = base
            self._icon(p, name, x, cy, col)

    def _icon(self, p, name, cx, cy, col):
        p.save()
        oc = QColor(0, 0, 0)
        s = 18
        outlined = False

        def filled(poly_or_rect, rounded=None):
            p.setPen(QPen(oc, 3.0) if outlined else QPen(QColor(0, 0, 0, 0)))
            p.setBrush(QBrush(col))
            if rounded is not None:
                p.drawRoundedRect(poly_or_rect, rounded, rounded)
            else:
                p.drawPolygon(poly_or_rect)

        def stroke(draw):
            p.setBrush(Qt.BrushStyle.NoBrush)
            if outlined:
                p.setPen(QPen(oc, 6.0)); draw()
            p.setPen(QPen(col, 3.0)); draw()

        if name == "play":
            if self.playing:
                bw = s * 0.62; gap = s * 0.42; r = bw * 0.45
                filled(QRectF(cx - gap - bw, cy - s, bw, 2 * s), rounded=r)
                filled(QRectF(cx + gap, cy - s, bw, 2 * s), rounded=r)
            else:
                pen = QPen(col, 3.0); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen); p.setBrush(QBrush(col))
                p.drawPolygon(QPolygonF([QPointF(cx - s * 0.55, cy - s * 0.92),
                                         QPointF(cx - s * 0.55, cy + s * 0.92),
                                         QPointF(cx + s * 0.95, cy)]))
        elif name == "prev":
            filled(QRectF(cx - s, cy - s, s * 0.32, 2 * s), rounded=2)
            filled(QPolygonF([QPointF(cx + s, cy - s), QPointF(cx + s, cy + s), QPointF(cx - s * 0.4, cy)]))
        elif name == "next":
            filled(QRectF(cx + s * 0.68, cy - s, s * 0.32, 2 * s), rounded=2)
            filled(QPolygonF([QPointF(cx - s, cy - s), QPointF(cx - s, cy + s), QPointF(cx + s * 0.4, cy)]))
        elif name == "shuffle":
            p.setPen(QPen(col, 3.0)); p.setBrush(QBrush(col))
            if self.sh:
                p.drawLine(QPointF(cx - s, cy - s * 0.7), QPointF(cx + s, cy + s * 0.7))
                p.drawLine(QPointF(cx - s, cy + s * 0.7), QPointF(cx + s, cy - s * 0.7))
                for ex, ey in ((cx + s, cy + s * 0.7), (cx + s, cy - s * 0.7)):
                    p.drawPolygon(QPolygonF([QPointF(ex, ey), QPointF(ex - s*0.5, ey - s*0.25), QPointF(ex - s*0.5, ey + s*0.25)]))
            else:
                for dy in (-s*0.35, s*0.35):
                    p.drawLine(QPointF(cx - s*0.6, cy + dy), QPointF(cx + s*0.6, cy + dy))
                    p.drawPolygon(QPolygonF([QPointF(cx + s*0.6, cy + dy), QPointF(cx + s*0.2, cy + dy - s*0.25), QPointF(cx + s*0.2, cy + dy + s*0.25)]))
        elif name == "repeat":
            p.setPen(QPen(col, 3.0)); p.setBrush(QBrush(col))
            p.drawArc(int(cx - s), int(cy - s), int(2 * s), int(2 * s), 40 * 16, 280 * 16)
            if self.rep != "off":
                head = QPolygonF([QPointF(cx + s * 0.75, cy - s * 0.95), QPointF(cx + s * 1.18, cy - s * 0.5),
                                  QPointF(cx + s * 0.42, cy - s * 0.45)])
                p.drawPolygon(head)
                if self.rep == "one":
                    f = QFont("DejaVu Sans Mono"); f.setPixelSize(18); f.setBold(True); p.setFont(f)
                    p.setPen(QPen(col)); p.drawText(int(cx - 6), int(cy + 7), "1")
        elif name == "vol":
            p.setPen(QPen(QColor(0, 0, 0, 0))); p.setBrush(QBrush(col))
            p.drawRoundedRect(QRectF(cx - s * 0.95, cy - s * 0.45, s * 0.45, s * 0.9), 2, 2)
            p.drawPolygon(QPolygonF([QPointF(cx - s * 0.5, cy - s * 0.45), QPointF(cx + s * 0.2, cy - s),
                                     QPointF(cx + s * 0.2, cy + s), QPointF(cx - s * 0.5, cy + s * 0.45)]))
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col, 2.6))
            for rr in (s * 0.7, s * 1.15):
                p.drawArc(int(cx + s * 0.1 - rr), int(cy - rr), int(rr * 2), int(rr * 2), -52 * 16, 104 * 16)
        p.restore()

    def _blur(self, p, w, h, pix, alpha):
        if pix is None or pix.isNull():
            return
        p.save(); p.setOpacity(max(0.0, min(1.0, alpha)))
        s = pix.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                       Qt.TransformationMode.SmoothTransformation)
        p.drawPixmap(int((w - s.width()) / 2), int((h - s.height()) / 2), s)
        p.restore()

    def _tick(self):
        import time
        now = time.monotonic()
        dt = 0.016 if self._last is None else max(0.001, min(0.1, now - self._last))
        self._last = now
        self.field.tick(dt)
        if self.bg_fade < 1.0:
            self.bg_fade = min(1.0, self.bg_fade + config.BG_FADE_K * dt)
        lvl = self.analyzer.level() if (self.analyzer is not None and self.playing and not self._paused()) else 0.0
        self.bass += (lvl - self.bass) * config.BASS_EASE
        self.update()

    def _paused(self):
        return not self.playing

    # ---- Zustand ----
    def set_track(self, title, artist):
        self.title.setText(title or "\u2014"); self.artist.setText(artist or "")

    def set_playing(self, playing):
        self.playing = bool(playing); self.update()

    def set_modes(self, shuffle, repeat):
        self.sh = bool(shuffle); self.rep = repeat; self.update()

    def set_live(self, live):
        self.live = bool(live)
        self.live_badge.setVisible(self.live)
        self.next_head.setText("" if self.live else "ALS N\u00c4CHSTES")
        if self.live:
            for r in self.next_rows:
                r.set(0, "", "")
            self.zone = 1
        self.btn = max(0, min(self.btn, len(self._btns()) - 1))
        self.update()

    def set_volume(self, gain):
        try:
            gain = float(gain)
        except Exception:
            gain = 0.85
        self.vol_pct = int(round(gain * 100))
        self.vol_frac = max(0.0, min(1.0, gain / 1.4))
        self.update()

    _pos = 0; _dur = 0

    def set_progress(self, pos, dur, live=False):
        self._pos = pos or 0; self._dur = dur or 0
        if not live and dur and dur > 0:
            self.frac = max(0.0, min(1.0, (pos or 0) / dur))
        elif not live:
            self.frac = 0.0

    def set_nextup(self, items):
        for i, r in enumerate(self.next_rows):
            if i < len(items) and not self.live:
                t, a = items[i]; r.set(i + 1, t, a)
            else:
                r.set(0, "", "")
        self.next_head.setText("" if self.live else "ALS N\u00c4CHSTES")

    def set_items(self, items, live):
        self.live = bool(live); self.field.set_items(items)

    def set_background(self, pix):
        if pix is None or pix is self.bg_cur:
            return
        self.bg_prev = self.bg_cur; self.bg_cur = pix; self.bg_fade = 0.0

    @staticmethod
    def _fmt(s):
        try:
            s = int(s)
        except Exception:
            return "0:00"
        if s < 0:
            s = 0
        h, rem = divmod(s, 3600); m, sec = divmod(rem, 60)
        return ("%d:%02d:%02d" % (h, m, sec)) if h else ("%d:%02d" % (m, sec))
