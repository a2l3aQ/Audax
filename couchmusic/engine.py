"""Doppel-Deck-Crossfade-Engine. Reine Logik, ruft den Host (App) über Callbacks.

Der Host stellt bereit:
  ui_current()                  – aktueller Track gewechselt
  ui_progress(pos, dur, live)
  ui_stage()                    – DeckStage-Status neu einspeisen
  ui_modes()                    – Autoplay/Shuffle/Repeat geändert
  ui_toast(text)
  cover(deck_idx, track)        – Cover für ein Deck asynchron laden
  history(track) / radio_song(text)
  want_continuation(seed, station_on)  – Liste läuft aus: nachladen (Host entscheidet wie)
  queue_changed()               – Warteschlange/Next-up neu rendern
  persist()
"""
import math
import random
from . import config


class Engine:
    def __init__(self, host, decks):
        self.host = host
        self.decks = decks                 # [Deck, Deck]
        self.cur = 0
        self.user_gain = 0.85
        self.autoplay = True; self.shuffle = False; self.repeat = "off"

        self.queue = []; self.base_queue = []; self.qindex = -1
        self.preload_idx = None
        self.fading = False; self.fade_g = 0.0; self.fade_from = 0; self.fade_to = 1
        self.fade_ms = config.CROSSFADE_MS

        self.live = False; self.playing = False; self.paused = False
        self.buffering = False; self.loading = False
        self.current_track = None; self.current_title = ""
        self.station_on = False
        self._cont_busy = False; self._fail = 0
        self._wd = 0; self._stall = 0; self._last_pos = -1.0
        self._radio_poll = 0; self._radio_song = ""
        self._pause_mul = 1.0; self._pause_target = 1.0

    # ---- Einstellungen ----
    def set_user_gain(self, g):
        self.user_gain = max(0.0, min(1.4, g))
        for d in self.decks:
            d.set_user_gain(self.user_gain)

    def change_volume(self, direction):
        self.set_user_gain(self.user_gain + 0.05 * direction)
        self.host.ui_toast("Lautstärke %d%%" % int(round(self.user_gain * 100)))

    def set_autoplay(self, v):
        self.autoplay = bool(v); self._arm_preload(); self.host.ui_modes()

    def set_repeat(self, v):
        self.repeat = v; self._arm_preload(); self.host.ui_modes()

    def set_shuffle(self, v):
        self.shuffle = bool(v)
        if self.playing and self.queue:
            self.reshuffle()
        self.host.ui_modes()

    # ---- Wiedergabe starten ----
    def play_list(self, tracks, idx, station=False):
        if not (0 <= idx < len(tracks)):
            return
        base = list(tracks)
        self.base_queue = base
        self.station_on = bool(station)
        self._cont_busy = False
        if self.shuffle and len(base) > 1:
            chosen = base[idx]
            rest = [t for j, t in enumerate(base) if j != idx]
            random.shuffle(rest)
            self.queue = [chosen] + rest
            start = 0
        else:
            self.queue = list(base)
            start = idx
        self._fail = 0
        self._start_index(start)

    def start_station(self, track):
        self.play_list([dict(track)], 0, station=True)
        self._request_continuation(force=True)

    def jump(self, i):
        if 0 <= i < len(self.queue):
            self._fail = 0
            self._start_index(i)

    def _next_index(self):
        if not self.queue:
            return None
        if self.repeat == "one":
            return self.qindex
        ni = self.qindex + 1
        if ni < len(self.queue):
            return ni
        if self.repeat == "all":
            return 0
        return None

    def _start_index(self, i):
        if not (0 <= i < len(self.queue)):
            return
        self.fading = False; self.fade_g = 0.0
        track = self.queue[i]
        self.qindex = i
        self.live = track.get("kind") == "radio"
        self.loading = True; self.playing = True; self.paused = False; self.buffering = False
        self._wd = 0; self._stall = 0; self._last_pos = -1.0; self._radio_song = ""
        d = self.decks[self.cur]; o = self.decks[1 - self.cur]
        o.stop()
        self._pause_mul = 1.0; self._pause_target = 1.0; self._apply_pm()
        try:
            d.load(track); d.set_gain(1.0); d.play()
            self.host.cover(self.cur, track)
        except Exception:
            self._skip_failed(); return
        self.preload_idx = None
        self.current_track = track; self.current_title = track.get("title", "")
        self.host.ui_current()
        if not self.live:
            self._arm_preload()
        self._request_continuation()

    def _arm_preload(self):
        if self.live:
            self.preload_idx = None
            return
        ni = self._next_index()
        if ni is None or ni == self.qindex:
            self.preload_idx = None
            return
        o = self.decks[1 - self.cur]
        if self.preload_idx == ni and o.track is not None:
            return
        try:
            o.load(self.queue[ni]); o.set_gain(0.0)
            self.preload_idx = ni
            self.host.cover(1 - self.cur, self.queue[ni])
        except Exception:
            self.preload_idx = None
        self.host.ui_stage()

    def _begin_crossfade(self, target, ms):
        if target is None or not (0 <= target < len(self.queue)):
            return
        if self.live:
            self._start_index(target); return
        o = self.decks[1 - self.cur]
        if self.preload_idx != target or o.track is None:
            try:
                o.load(self.queue[target]); o.set_gain(0.0)
                self.preload_idx = target
                self.host.cover(1 - self.cur, self.queue[target])
            except Exception:
                self._skip_failed(); return
        o.play()
        self.fade_from = self.cur; self.fade_to = 1 - self.cur
        self.fade_g = 0.0; self.fade_ms = ms; self.fading = True
        self.qindex = target; self.loading = False
        self.current_track = self.queue[target]; self.current_title = self.current_track.get("title", "")
        self._wd = 0
        self.host.ui_current()

    def tick_fade(self):
        """~30 fps; vom Host getrieben, no-op wenn nicht im Fade."""
        if not self.fading:
            return
        self.fade_g = min(1.0, self.fade_g + config.FRAME_MS / max(1.0, self.fade_ms))
        g = self.fade_g
        self.decks[self.fade_to].set_gain(math.sin(g * math.pi / 2))
        self.decks[self.fade_from].set_gain(math.cos(g * math.pi / 2))
        self.host.ui_stage()
        if g >= 1.0:
            self.fading = False
            self.decks[self.fade_from].stop()
            self.cur = self.fade_to
            self.preload_idx = None
            self.host.push_history(self.current_track)   # Autoplay-/Skip-Track in den Verlauf
            self._arm_preload()
            self._request_continuation()

    # ---- Transport ----
    def next(self):
        if self.live:
            return
        ni = self._next_index()
        if ni is not None:
            self._begin_crossfade(ni, config.MANUAL_FADE_MS)

    def prev(self):
        if self.live:
            return
        pi = self.qindex - 1
        if pi < 0:
            if self.repeat == "all" and self.queue:
                pi = len(self.queue) - 1
            else:
                return
        self._start_index(pi)

    def toggle_pause(self):
        if self.current_track is None:
            return
        if not self.paused:
            self.paused = True
            self._pause_target = 0.0          # weich ausblenden, dann mpv pausieren
        else:
            self.paused = False
            self._pause_target = 1.0
            for d in self._fade_decks():
                d.pause(False)                # sofort weiterlaufen, Gain rampt hoch
        self.host.ui_stage()

    def _fade_decks(self):
        if self.fading:
            return [self.decks[self.fade_from], self.decks[self.fade_to]]
        return [self.decks[self.cur]]

    def _apply_pm(self):
        for d in self.decks:
            d.set_pause_mul(self._pause_mul)

    def frame(self):
        """Vom Host ~30–60 fps getrieben: Pause-Rampe + Crossfade."""
        self._pause_step()
        self.tick_fade()

    def _pause_step(self):
        pm, tg = self._pause_mul, self._pause_target
        if abs(pm - tg) < 1e-3:
            if pm != tg:
                self._pause_mul = tg; self._apply_pm()
            if tg <= 0.0 and self.paused:
                for d in self._fade_decks():
                    d.pause(True)
            return
        step = config.FRAME_MS / max(1.0, config.PAUSE_FADE_MS)
        self._pause_mul = min(tg, pm + step) if pm < tg else max(tg, pm - step)
        self._apply_pm()

    def seek(self, delta):
        if not self.live:
            self.decks[self.cur].seek(delta)

    # ---- Skip / Watchdog ----
    def _skip_failed(self):
        self._fail += 1
        if not self.queue or self._fail > len(self.queue):
            self.playing = False; self.host.ui_toast("Nichts abspielbar"); self.host.ui_stage(); return
        ni = self._next_index()
        if ni is None:
            self.playing = False; self.host.ui_stage(); return
        self.host.ui_toast("Übersprungen")
        self._start_index(ni)

    # ---- Nachladen (Pagination/Station) ----
    def _request_continuation(self, force=False):
        if self.live or not self.queue:
            return
        if not force and self.qindex < len(self.queue) - 2:
            return
        if self._cont_busy:
            return
        self._cont_busy = True
        self.host.want_continuation(self.current_track, self.station_on)

    def add_tracks(self, tracks):
        """Vom Host nach Pagination/Related aufgerufen."""
        self._cont_busy = False
        have = {t.get("url") for t in self.queue}
        have |= {t.get("sc_id") for t in self.queue if t.get("sc_id")}
        fresh = [t for t in tracks
                 if t.get("url") not in have and not (t.get("sc_id") and t.get("sc_id") in have)]
        if not fresh:
            return
        if self.shuffle:
            random.shuffle(fresh)
        self.queue += fresh; self.base_queue += fresh
        self._arm_preload()
        self.host.queue_changed()

    def continuation_idle(self):
        self._cont_busy = False

    def enqueue(self, track):
        """Einzelnen Track ans Ende der Warteschlange (oder sofort starten)."""
        if not track:
            return
        if not self.queue or not self.playing or self.live:
            self.play_list([track], 0)
            return
        have = {t.get("url") for t in self.queue} | {t.get("sc_id") for t in self.queue if t.get("sc_id")}
        if track.get("url") in have or (track.get("sc_id") and track.get("sc_id") in have):
            self.host.ui_toast("Schon in der Warteschlange"); return
        self.queue.append(track); self.base_queue.append(track)
        self._arm_preload(); self.host.queue_changed(); self.host.ui_toast("Zur Warteschlange")

    def move_queue(self, i, d):
        """Track in der Warteschlange um eine Position verschieben."""
        j = i + d
        if not (0 <= i < len(self.queue) and 0 <= j < len(self.queue)):
            return i
        self.queue[i], self.queue[j] = self.queue[j], self.queue[i]
        if self.current_track in self.queue:
            self.qindex = self.queue.index(self.current_track)
        self.preload_idx = None; self._arm_preload(); self.host.queue_changed()
        return j

    def reshuffle(self):
        if not self.queue or self.current_track is None:
            return
        cur = self.current_track
        rest = [t for t in self.base_queue if t is not cur]
        if self.shuffle:
            random.shuffle(rest)
        self.queue = [cur] + rest
        self.qindex = 0
        self.preload_idx = None
        self._arm_preload()
        self.host.queue_changed()

    # ---- Poll (~150 ms) ----
    def poll(self):
        d = self.decks[self.cur]
        pos, dur = d.time()
        self.buffering = d.buffering

        if self.loading:
            if pos and pos > 0:
                self.loading = False; self._fail = 0; self._wd = 0
                self.host.push_history(self.current_track)
                self.host.ui_stage()
            else:
                self._wd += 1
                if self._wd > config.WATCHDOG_POLLS and not self.buffering:
                    self._wd = 0; self._skip_failed(); return

        if (not self.live and self.playing and not self.paused and not self.fading):
            if self.autoplay:
                if (dur and pos is not None and pos > 1.0 and self.repeat != "one"
                        and (dur - pos) <= config.NEAR_END_SEC and self.preload_idx is not None):
                    self._begin_crossfade(self.preload_idx, config.CROSSFADE_MS)
                elif d.eof:
                    if self.repeat == "one":
                        self._start_index(self.qindex)
                    else:
                        ni = self._next_index()
                        if ni is not None:
                            self._start_index(ni)
                        else:
                            self.playing = False; self.host.ui_stage()
            elif d.eof:
                self.playing = False; self.host.ui_stage()

        self.host.ui_progress(pos or 0, dur or 0, self.live)
        self._request_continuation()

        # Artist nachziehen (eingefügte SoundCloud-Links)
        ct = self.current_track
        if ct is not None and not ct.get("uploader") and ct.get("kind") in ("soundcloud", "url"):
            md = d.metadata()
            art = md.get("uploader") or md.get("artist") or md.get("ARTIST") or md.get("Artist")
            if art:
                ct["uploader"] = art; self.host.ui_current()

        # Radio: Now-Playing-Song aus ICY-Metadaten
        if self.live and self.playing and not self.paused:
            md = d.metadata()
            icy = (md.get("icy-title") or md.get("title") or md.get("Title") or "").strip()
            if icy and icy != self._radio_song:
                self._radio_song = icy
                self.current_title = icy
                self.host.radio_song(icy)
                self.host.ui_current()
            self._radio_poll += 1
            if self._radio_poll % config.RADIO_COVER_POLLS == 0 and self.current_track:
                self.host.cover(self.cur, self.current_track)

        # Hänger erkennen
        if (not self.loading and self.playing and not self.paused and not self.buffering
                and not self.live and not self.fading):
            if pos is not None and abs(pos - self._last_pos) < 0.01:
                self._stall += 1
                if self._stall >= config.STALL_POLLS:
                    self._stall = 0; self._skip_failed()
            else:
                self._stall = 0
            if pos is not None:
                self._last_pos = pos
        else:
            self._stall = 0

    # ---- Status für UI ----
    def fg_deck(self):
        return self.fade_to if self.fading else self.cur

    def radio_query(self):
        s = (self._radio_song or self.current_title or "").strip()
        return s or None

    def nextup(self, n=3):
        out = []
        if self.live or not self.queue:
            return out
        i = self.qindex + 1
        while i < len(self.queue) and len(out) < n:
            t = self.queue[i]
            out.append(t)
            i += 1
        return out

    def terminate(self):
        for d in self.decks:
            d.terminate()
