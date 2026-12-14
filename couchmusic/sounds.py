"""UI-Sounds aus dem Steam Decky 'AudioLoader'-Soundpack (oder Steams eigenen
Deck-UI-Sounds). Geringe Latenz: eine persistente mpv-Instanz spielt die WAVs
(kein Prozess-Start pro Ton). Fallback: paplay/pw-play/ffplay/aplay. Lautstärke
aus config.UI_SOUND_VOLUME (0..1). Alles best effort und wirft nie."""
import os
import glob
import shutil
import subprocess

from . import config

_enabled = False
_volume = 0.5
_dir = None
_mpv = None             # persistente mpv-Instanz (bevorzugt)
_player = None          # ("paplay"|"pw-play"|"ffplay"|"aplay", pfad) als Fallback
_cache = {}

_EVENTS = {
    "move":   ["deck_ui_navigation.wav", "navigation.wav", "focus.wav", "deck_ui_misc_01.wav"],
    "select": ["deck_ui_default_activation.wav", "confirmation_positive.wav",
               "deck_ui_into_game_detail.wav", "activation.wav"],
    "back":   ["deck_ui_out_of_game_detail.wav", "back.wav", "deck_ui_navigation.wav"],
    "open":   ["deck_ui_show_modal.wav", "deck_ui_into_game_detail.wav", "show.wav"],
    "close":  ["deck_ui_hide_modal.wav", "deck_ui_out_of_game_detail.wav", "hide.wav"],
    "toggle": ["deck_ui_switch_toggle_on.wav", "toggle_on.wav", "deck_ui_default_activation.wav"],
    "tab":    ["deck_ui_tab_transition_01.wav", "bumper_or_trigger.wav", "deck_ui_navigation.wav"],
}
_PLAYERS = ("paplay", "pw-play", "ffplay", "aplay")


def _candidate_dirs(explicit):
    home = os.path.expanduser("~")
    cands = []
    if explicit:
        cands.append(explicit)
    if os.environ.get("CM_SOUNDS_DIR"):
        cands.append(os.environ["CM_SOUNDS_DIR"])
    cands += sorted(glob.glob(os.path.join(home, "homebrew", "sounds", "*")))
    cands.append(os.path.join(home, "homebrew", "sounds"))
    cands += [os.path.join(home, ".steam", "steam", "steamui", "sounds"),
              os.path.join(home, ".local", "share", "Steam", "steamui", "sounds"),
              "/usr/share/sounds/couchmusic"]
    return cands


def _has_wav(d):
    try:
        return bool(d) and os.path.isdir(d) and any(f.endswith(".wav") for f in os.listdir(d))
    except OSError:
        return False


def init(directory=None, volume=None, enabled=True):
    global _enabled, _volume, _dir, _player, _mpv, _cache
    _cache = {}; _mpv = None; _player = None
    _volume = max(0.0, min(1.0, float(volume if volume is not None else config.UI_SOUND_VOLUME)))
    if not enabled:
        _enabled = False; return
    _dir = next((d for d in _candidate_dirs(directory) if _has_wav(d)), None)
    if _dir is None:
        _enabled = False; return
    # Bevorzugt persistente mpv-Instanz (warm -> niedrige Latenz)
    try:
        import mpv
        _mpv = mpv.MPV(vid="no", ytdl=False, audio_buffer=0.05, cache="no")
        try:
            _mpv.volume = int(round(_volume * 100))
        except Exception:
            pass
        _enabled = True; return
    except Exception:
        _mpv = None
    name = next((p for p in _PLAYERS if shutil.which(p)), None)
    if name:
        _player = (name, shutil.which(name)); _enabled = True
    else:
        _enabled = False


def set_volume(vol):
    global _volume
    _volume = max(0.0, min(1.0, float(vol)))
    if _mpv is not None:
        try:
            _mpv.volume = int(round(_volume * 100))
        except Exception:
            pass


def _file_for(event):
    if event in _cache:
        return _cache[event]
    path = None
    if _dir:
        for name in _EVENTS.get(event, []):
            cand = os.path.join(_dir, name)
            if os.path.isfile(cand):
                path = cand; break
        if path is None:
            for name in _EVENTS.get(event, [])[:1]:
                hits = glob.glob(os.path.join(_dir, "*%s*.wav" % name.split(".")[0].split("_")[-1]))
                if hits:
                    path = hits[0]; break
    _cache[event] = path
    return path


def _cmd(path):
    name = _player[0]
    if name == "paplay":
        return [_player[1], "--volume=%d" % int(round(_volume * 65536)), path]
    if name == "pw-play":
        return [_player[1], "--volume=%.3f" % _volume, path]
    if name == "ffplay":
        return [_player[1], "-nodisp", "-autoexit", "-loglevel", "quiet",
                "-volume", str(int(round(_volume * 100))), path]
    return [_player[1], "-q", path]


def play(event):
    if not _enabled or _volume <= 0.0:
        return
    path = _file_for(event)
    if not path:
        return
    try:
        if _mpv is not None:
            _mpv.command("loadfile", path, "replace")
        else:
            subprocess.Popen(_cmd(path), stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    except Exception:
        pass


def close():
    global _mpv
    if _mpv is not None:
        try:
            _mpv.terminate()
        except Exception:
            pass
        _mpv = None
