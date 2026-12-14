"""Zentrale Konstanten: Pfade, Timings, Größen, Farb-Tokens."""
import os

# --- Speicher ---
LIB_DIR = os.path.expanduser("~/.local/share/couchmusic")
LIB_FILE = os.path.join(LIB_DIR, "library.json")
DEFAULT_SETTINGS = {"autoplay": True, "shuffle": False, "repeat": "off",
                    "volume": 85, "sc_client_id": ""}

# --- Engine-Timings (ms) ---
CROSSFADE_MS = 6000          # automatischer Crossfade am Track-Ende
MANUAL_FADE_MS = 1500        # Crossfade bei "Weiter"
FRAME_MS = 33                # Fade-/Animations-Takt (~30 fps)
POLL_MS = 150                # Status-Poll
NEAR_END_SEC = CROSSFADE_MS / 1000.0 + 0.4
WATCHDOG_POLLS = 120         # ~18 s bis "übersprungen", wenn nichts startet
STALL_POLLS = 100            # ~15 s ohne Fortschritt -> skip
RADIO_COVER_POLLS = 130      # ~20 s Cover/Now-Playing-Refresh im Radio
HISTORY_CAP = 200
PAGE_SIZE = 30

# --- Player-Animation (zeitbasiert: frameratenunabhängig & weich) ---
SPIN_RPM = 26.0             # Plattendrehzahl (realistisch; 33⅓ wäre flott)
SPIN_DPS = SPIN_RPM * 6.0   # -> Grad/s
SPIN_K = 2.4                # Anlauf/Auslauf der Drehung (1/s)
SLIDE_K = 7.0               # Reingleiten/Rausgleiten der Platten (1/s)
ALPHA_K = 8.0               # Ein-/Ausblenden der Platten (1/s)
BG_FADE_K = 2.6             # Hintergrund-Blur-Überblendung (1/s)
ENTER_FROM = 2.6            # Start-x neuer Platte (rechts außerhalb)
LEAVE_TO = -3.2             # Ziel-x ausscheidender Platte (links außerhalb)

PAUSE_FADE_MS = 1000        # weiches Leiser/Lauter bei Pause/Play
IDLE_MS = 6000              # ohne Eingabe verschwindet der Fokus
BASS_DIM = 42               # max. Aufhellung des Overlays im Bass-Takt
BASS_EASE = 0.16            # Glättung der Bass-Reaktion

# --- Stream ---
STREAM_RECONNECT = "reconnect=1,reconnect_streamed=1,reconnect_delay_max=5"

# --- Farb-Tokens (monochrom, ruhig, „von Hand" statt bunt) ---
BG        = "#0a0b0d"        # Fenster-Hintergrund (immer opak gefüllt)
BG_RAIL   = "#0a0b0d"
BG_CARD   = "#0a0b0d"
BG_CARD_SEL = "#f4f4f5"      # Auswahl: weiß (Schrift wird schwarz)
BG_PANEL  = "#0a0b0d"
LINE      = "#23252b"
TEXT      = "#f4f4f5"
TEXT_DIM  = "#b6b8bd"
TEXT_FAINT = "#6b6e76"
ACCENT    = "#f4f4f5"        # monochrom: Fortschritt/Fader in Weiß
ACCENT_2  = "#f4f4f5"
LIVE      = "#ff6a5a"        # einziger Farbtupfer: LIVE

# RGB-Tupel für QPainter (vermeidet QSS-Parsing in Custom-Paint)
def rgb(hexs):
    h = hexs.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

RGB_BG = rgb(BG)
RGB_CARD = rgb(BG_CARD)
RGB_TEXT = rgb(TEXT)
RGB_ACCENT = rgb(ACCENT)
RGB_LINE = rgb(LINE)

# --- UI-Maße (eine Quelle der Wahrheit) — für TV/Couch skaliert ---
GUTTER = 56
PANEL_GUTTER = 40
UNIT = 10

FS_TITLE = 50
FS_ROW = 46                  # Listenzeile (groß für TV)
FS_SUB = 27
FS_MINI = 22
FS_INPUT = 46
FS_TAB = 54                  # Navbar-Tab (doppelt so groß)
FS_TAB_ON = 60               # aktiver Tab

FS_NP_TITLE = 46
FS_NP_ARTIST = 27
FS_NP_LIVE = 18
FS_NP_TIME = 21
FS_TRANSPORT = 34
FS_TRANSPORT_PLAY = 46
FS_NEXT_HEAD = 22
FS_NEXT_ROW = 30
FS_NEXT_IDX = 24
FS_NEXT_ARTIST = 24

ROW_PAD_V = 14               # vertikaler Zeilenabstand
SUB_PAD_T = 24
SUB_PAD_B = 8

DRAWER_W_FRAC = 0.46         # Breite der Tab-Navigation (Anteil der Fensterbreite)
DRAWER_W_MIN = 560
MODAL_W = 900                # Modalbreite (TV)
BG_OVERLAY_A = 150           # gleichmäßige Abdunklung über dem Blur (Player)
DRAWER_DIM_A = 236           # Abdunklung hinter der Navigation (Text gut lesbar)

# --- UI-Sounds (Steam Decky AudioLoader / Deck-UI-Sounds) ---
UI_SOUNDS = True             # UI-Töne abspielen
UI_SOUND_VOLUME = 0.28        # Lautstärke der UI-Töne (0..1)
SOUNDS_DIR = ""              # leer = automatisch (~/homebrew/sounds/...), oder Pfad / CM_SOUNDS_DIR
