"""Ein Deck = eine mpv-Instanz. Reine Audio-Primitive, keine UI/Engine-Logik."""
from . import config


class Deck:
    def __init__(self, ytdl_path=None):
        import mpv
        opts = dict(vid="no", ytdl=True, ytdl_format="bestaudio/best", terminal=False,
                    stream_lavf_o=config.STREAM_RECONNECT)
        if ytdl_path:
            opts["script_opts"] = "ytdl_hook-ytdl_path=%s" % ytdl_path
        self.mpv = mpv.MPV(**opts)
        try:
            self.mpv.keep_open = "yes"
        except Exception:
            pass
        self.track = None
        self.user_gain = 0.85
        self._g = 0.0
        self._pm = 1.0
        self._set_vol()

    def load(self, track):
        self.track = track
        self.mpv.pause = True
        self.mpv.command("loadfile", track["url"], "replace")

    def play(self):
        try:
            self.mpv.pause = False
        except Exception:
            pass

    def pause(self, p):
        try:
            self.mpv.pause = bool(p)
        except Exception:
            pass

    def stop(self):
        self.track = None
        self.set_gain(0.0)
        try:
            self.mpv.command("stop")
        except Exception:
            pass

    def seek(self, delta):
        try:
            self.mpv.command("seek", delta, "relative")
        except Exception:
            pass

    def set_gain(self, g):
        self._g = max(0.0, min(1.0, g)); self._set_vol()

    def set_user_gain(self, ug):
        self.user_gain = max(0.0, min(1.5, ug)); self._set_vol()

    def set_pause_mul(self, m):
        self._pm = max(0.0, min(1.0, m)); self._set_vol()

    def _set_vol(self):
        try:
            self.mpv.volume = max(0.0, min(150.0, self._g * self.user_gain * self._pm * 100.0))
        except Exception:
            pass

    @property
    def gain(self):
        return self._g

    def time(self):
        try:
            return self.mpv.time_pos, self.mpv.duration
        except Exception:
            return None, None

    @property
    def eof(self):
        try:
            return bool(self.mpv.eof_reached)
        except Exception:
            return False

    @property
    def buffering(self):
        try:
            return bool(self.mpv.paused_for_cache)
        except Exception:
            return False

    def metadata(self):
        try:
            return self.mpv.metadata or {}
        except Exception:
            return {}

    def terminate(self):
        try:
            self.mpv.terminate()
        except Exception:
            pass
