"""Echtzeit-Waveform vom System-Monitor (Tiefpass auf Bass/Kick). Optional."""
from collections import deque

WAVE_RATE = 200
WAVE_SECONDS = 3.0
WAVE_SIZE = int(WAVE_RATE * WAVE_SECONDS)
WAVE_SMOOTH = 0.7


class AudioAnalyzer:
    def __init__(self):
        self.wave = deque([0.0] * WAVE_SIZE, maxlen=WAVE_SIZE)
        self.ok = False
        self._stream = None
        self._np = None
        self._sr = 48000
        self._group = 240
        self._peak = 0.05
        self._lp = 0.0
        self._tail = None
        try:
            import numpy as np
            import sounddevice as sd
        except Exception:
            return
        self._np = np
        self._sd = sd
        self._start()

    def _find_monitor(self):
        try:
            for i, d in enumerate(self._sd.query_devices()):
                if d.get("max_input_channels", 0) > 0 and "monitor" in d["name"].lower():
                    return i
        except Exception:
            pass
        return None

    def _start(self):
        for device in (self._find_monitor(), None):
            try:
                self._stream = self._sd.InputStream(device=device, channels=1, dtype="float32",
                                                    blocksize=0, latency="low", callback=self._cb)
                self._stream.start()
                try:
                    self._sr = int(self._stream.samplerate) or 48000
                except Exception:
                    self._sr = 48000
                self._group = max(1, self._sr // WAVE_RATE)
                self.ok = True
                return
            except Exception:
                self._stream = None
        self.ok = False

    def _cb(self, indata, frames, time_info, status):
        try:
            np = self._np
            s = indata[:, 0]
            if self._tail is not None and self._tail.size:
                s = np.concatenate((self._tail, s))
            g = self._group
            n = (s.size // g) * g
            self._tail = s[n:].copy() if s.size > n else None
            if n == 0:
                return
            dec = s[:n].reshape(-1, g).mean(axis=1)
            peak = float(np.max(np.abs(dec)))
            self._peak = max(peak, self._peak * 0.999, 0.02)
            gain = 1.0 / self._peak
            a = WAVE_SMOOTH
            lp = self._lp
            for v in dec:
                lp += a * (float(v) * gain - lp)
                self.wave.append(-1.0 if lp < -1.0 else (1.0 if lp > 1.0 else lp))
            self._lp = lp
        except Exception:
            pass

    def level(self):
        """Geglätteter Bass-/Kick-Pegel der letzten ~100 ms, 0..1."""
        if not self.ok:
            return 0.0
        try:
            w = self.wave
            n = min(len(w), 22)
            if n == 0:
                return 0.0
            tail = list(w)[-n:]
            e = sum(abs(v) for v in tail) / n
            return 0.0 if e < 0.0 else (1.0 if e > 1.0 else e)
        except Exception:
            return 0.0

    def close(self):
        try:
            if self._stream is not None:
                self._stream.stop(); self._stream.close()
        except Exception:
            pass
