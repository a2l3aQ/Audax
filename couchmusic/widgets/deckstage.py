"""PlatterField: zeichnet die Platten in ein Rechteck (Hintergrund kommt vom
Player). Platten rutschen weich von rechts rein, stehen NUR NEBENEINANDER (kein
Überlappen, kein Schatten, kein Crossfader). Drehung startet erst nach dem
Einrasten und läuft realistisch. Bewegung ist zeitbasiert (frameratenunabhängig)."""
import math
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QColor, QPen, QBrush, QPainter, QPixmap, QPainterPath

from .. import config

ROLE_X = {"center": 0.0, "incoming": 1.0, "outgoing": -1.0}


class PlatterField:
    def __init__(self):
        self.platters = []
        self.dual = False

    def set_items(self, items):
        keys = {it["key"] for it in items}
        for p in self.platters:
            if p["key"] not in keys and not p["leaving"]:
                p["leaving"] = True; p["target_x"] = config.LEAVE_TO; p["target_alpha"] = 0.0
        for it in items:
            p = self._find(it["key"])
            if p is None:
                p = {"key": it["key"], "x": config.ENTER_FROM, "alpha": 0.0,
                     "spin": 0.0, "spin_vel": 0.0, "leaving": False, "disc": None, "disc_r": 0}
                self.platters.append(p)
            if it.get("cover") is not p.get("cover"):
                p["disc"] = None
            p["cover"] = it.get("cover"); p["playing"] = bool(it.get("playing"))
            p["role"] = it.get("role", "center"); p["gain"] = float(it.get("gain", 0.0))
            p["leaving"] = False; p["target_alpha"] = 1.0
            p["target_x"] = ROLE_X.get(p["role"], 0.0)
        ins = any(it.get("role") == "incoming" for it in items)
        outs = any(it.get("role") == "outgoing" for it in items)
        self.dual = bool(ins and outs)

    def _find(self, key):
        for p in self.platters:
            if p["key"] == key:
                return p
        return None

    def tick(self, dt=None):
        if dt is None:
            dt = config.FRAME_MS / 1000.0
        ep = 1.0 - math.exp(-config.SLIDE_K * dt)
        ea = 1.0 - math.exp(-config.ALPHA_K * dt)
        es = 1.0 - math.exp(-config.SPIN_K * dt)
        alive = []
        for p in self.platters:
            p["x"] += (p["target_x"] - p["x"]) * ep
            p["alpha"] += (p["target_alpha"] - p["alpha"]) * ea
            settled = abs(p["x"] - p["target_x"]) < 0.05
            spins = (not p["leaving"]) and settled and p["playing"] and p["gain"] >= 0.45
            target_vel = config.SPIN_DPS if spins else 0.0
            p["spin_vel"] += (target_vel - p["spin_vel"]) * es
            p["spin"] = (p["spin"] + p["spin_vel"] * dt) % 360.0
            if p["leaving"] and p["alpha"] < 0.03:
                continue
            alive.append(p)
        self.platters = alive

    # ---- Malen ----
    def paint(self, p, x, y, w, h, live):
        cx0 = x + w / 2.0
        cy = y + h * 0.5
        r = max(48.0, min(h * 0.40, w * 0.135))
        slot = r * 1.28                       # garantiert nebeneinander
        order = sorted(self.platters, key=lambda q: (0 if q["leaving"] else 1, q["alpha"]))
        for q in order:
            self._platter(p, cx0 + q["x"] * slot, cy, r, q)

    def _disc(self, q, lr):
        """Vor-maskiertes, kreisrundes Cover (kantenglatt) zum Rotieren cachen."""
        d = max(2, int(lr * 2))
        if q.get("disc") is not None and q.get("disc_r") == d:
            return q["disc"]
        cov = q.get("cover")
        if cov is None or cov.isNull():
            q["disc"] = None; return None
        ss = 2
        D = d * ss
        out = QPixmap(D, D); out.fill(QColor(0, 0, 0, 0))
        pp = QPainter(out)
        pp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        path = QPainterPath(); path.addEllipse(0, 0, D, D); pp.setClipPath(path)
        sc = cov.scaled(D, D, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation)
        pp.drawPixmap(int((D - sc.width()) / 2), int((D - sc.height()) / 2), sc)
        pp.end()
        out = out.scaled(d, d, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
        q["disc"] = out; q["disc_r"] = d
        return out

    def _platter(self, p, cx, cy, r, q):
        a = max(0.0, min(1.0, q["alpha"]))
        if a <= 0.02:
            return
        clear = QPen(QColor(0, 0, 0, 0))
        p.save(); p.setOpacity(a)
        p.setPen(clear); p.setBrush(QBrush(QColor(16, 16, 19)))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(255, 255, 255, 13), 1.0))
        for f in (0.94, 0.86, 0.78, 0.70, 0.62, 0.54):
            p.drawEllipse(QPointF(cx, cy), r * f, r * f)
        lr = r * 0.46
        disc = self._disc(q, lr)
        if disc is not None:
            p.save(); p.translate(cx, cy); p.rotate(q["spin"]); p.setPen(clear)
            p.drawPixmap(int(-lr), int(-lr), int(lr * 2), int(lr * 2), disc)
            p.restore()
        else:
            p.setPen(clear); p.setBrush(QBrush(QColor(*config.RGB_ACCENT)))
            p.drawEllipse(QPointF(cx, cy), lr, lr)
            p.setBrush(QBrush(QColor(20, 20, 24))); p.drawEllipse(QPointF(cx, cy), lr * 0.86, lr * 0.86)
        # Marker (dreht mit)
        p.save(); p.translate(cx, cy); p.rotate(q["spin"])
        p.setPen(QPen(QColor(255, 255, 255, 50), 2.0))
        p.drawLine(QPointF(0, -lr * 0.32), QPointF(0, -lr * 0.92))
        p.restore()
        # Spindel + Rand
        p.setPen(clear); p.setBrush(QBrush(QColor(9, 9, 11)))
        p.drawEllipse(QPointF(cx, cy), max(3.0, r * 0.035), max(3.0, r * 0.035))
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(255, 255, 255, 24), 1.5))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.restore()
