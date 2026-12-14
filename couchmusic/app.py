"""Couch Music — Player als Basis. Zurück öffnet die Tab-Navigation (SoundCloud /
Radio), A öffnet das Optionen-Modal. Aktionen laufen über eigene Modals. In der
Navigation: OK = primär (abspielen/öffnen/suchen), A = Kontext-Modal, Zurück =
zurück/zu. Links/Rechts wechselt den Tab. Space ist überall Pause."""
import shutil
import random
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QPixmap, QImage, QPainter
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QLabel,
                             QGraphicsScene, QGraphicsPixmapItem, QGraphicsBlurEffect)

from . import config, store, model
from . import soundcloud as sc
from . import sounds
from .audio import Deck
from .engine import Engine
from .analyzer import AudioAnalyzer
from .threads import ExploreThread, ImportThread, CoverThread, RelatedThread, SearchThread, TitleResolveThread
from .widgets.nowplaying import NowPlaying
from .widgets.drawer import Drawer
from .widgets.modal import Modal, InputOverlay

TAB_SC, TAB_RADIO = range(2)
TABS = ["SoundCloud", "Radio"]
KIND_LABEL = {"tracks": "Tracks", "playlists": "Playlists", "people": "Leute", "tags": "Tags"}


def make_blurred(pix, radius=40, base=560):
    if pix is None or pix.isNull():
        return None
    try:
        src = pix.scaled(base, base, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                         Qt.TransformationMode.SmoothTransformation)
        scene = QGraphicsScene(); item = QGraphicsPixmapItem(src)
        eff = QGraphicsBlurEffect(); eff.setBlurRadius(radius); item.setGraphicsEffect(eff)
        scene.addItem(item)
        out = QImage(src.size(), QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(QColor(*config.RGB_BG))
        pnt = QPainter(out); scene.render(pnt); pnt.end()
        return QPixmap.fromImage(out)
    except Exception:
        return None


class App(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.setWindowTitle("Couch Music")

        d = store.load_data()
        self.playlists = d["playlists"]; self.radios = d["radios"]; self.history = d["history"]
        self.settings = d["settings"]
        self.sc_history = self.settings.get("sc_history", []) if isinstance(self.settings.get("sc_history"), list) else []
        self.sc_faves = self.settings.get("sc_faves", []) if isinstance(self.settings.get("sc_faves"), list) else []
        if self.settings.get("sc_client_id"):
            sc.set_client_id(self.settings["sc_client_id"])

        self.tab = TAB_SC; self.dnav = []; self.tab_nav = {}
        self._tmp = None; self._ask_cb = None
        self.explore_token = 0; self.import_token = 0; self.related_token = 0; self.search_token = 0
        self._more_spec = None; self._more_page = 0; self._more_busy = False; self._more_token = 0
        self._threads = []
        self._cover_seq = 0; self._cover_jobs = {}
        self.deck_cover = [None, None]; self.deck_bg = [None, None]; self.deck_ctoken = [0, 0]

        self.analyzer = AudioAnalyzer()
        sounds.init(config.SOUNDS_DIR or None,
                    self.settings.get("ui_sound_volume", config.UI_SOUND_VOLUME),
                    config.UI_SOUNDS)
        ytdl = shutil.which("yt-dlp")
        self.engine = Engine(self, [Deck(ytdl), Deck(ytdl)])
        self.engine.autoplay = bool(self.settings.get("autoplay", True))
        self.engine.shuffle = bool(self.settings.get("shuffle", False))
        self.engine.repeat = self.settings.get("repeat", "off")
        self.engine.set_user_gain(self.settings.get("volume", 85) / 100.0)
        self._vol0 = self.settings.get("volume", 85) / 100.0

        self._build_ui(); self._wire(); self._style()

        self.frame = QTimer(self); self.frame.timeout.connect(self.engine.frame); self.frame.start(config.FRAME_MS)
        self.poll = QTimer(self); self.poll.timeout.connect(self.engine.poll); self.poll.start(config.POLL_MS)

    # ============================ UI ============================
    def _build_ui(self):
        self.now = NowPlaying(analyzer=self.analyzer, parent=self)
        self.now.set_volume(self.engine.user_gain)
        self.now.set_modes(self.engine.shuffle, self.engine.repeat)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        lay.addWidget(self.now, 1)

        self.drawer = Drawer(TABS, self)
        self.modal = Modal(self)
        self.input = InputOverlay(self)

    def _wire(self):
        self.now.seek_rel.connect(self.engine.seek)
        self.now.volume.connect(self._on_volume)
        self.now.toggle.connect(self.engine.toggle_pause)
        self.now.prevtrack.connect(self.engine.prev)
        self.now.nexttrack.connect(self.engine.next)
        self.now.shuffle_toggle.connect(self._shuffle_toggle)
        self.now.repeat_cycle.connect(self._repeat_cycle)
        self.now.menu.connect(self._open_drawer)       # Zurück -> Tabs
        self.now.options.connect(self._player_options) # A -> Modal

        self.drawer.tab_changed.connect(self._tab_changed)
        self.drawer.list.activate.connect(self._drawer_activate)
        self.drawer.list.back.connect(self._drawer_back)
        self.drawer.list.to_player.connect(self._drawer_to_player)
        self.drawer.list.top_reset.connect(self._drawer_reset)
        self.drawer.list.menu.connect(self._drawer_menu)
        self.drawer.list.pause.connect(self.engine.toggle_pause)
        self.drawer.list.hswitch.connect(self._drawer_hswitch)

        self.modal.closed.connect(self._refocus)
        self.modal.pause.connect(self.engine.toggle_pause)
        self.input.submitted.connect(self._input_done)
        self.input.cancelled.connect(self._refocus)

    def _shuffle_toggle(self):
        self.engine.set_shuffle(not self.engine.shuffle)

    def _repeat_cycle(self):
        order = ["off", "one", "all"]
        self.engine.set_repeat(order[(order.index(self.engine.repeat) + 1) % 3])

    # ============================ Drawer ============================
    def _open_drawer(self, tab=None):
        if tab is None or tab is False:
            tab = self.tab
        self.tab = tab; self.drawer.set_active(tab)
        self.dnav = self.tab_nav.get(tab) or [self._root_view(tab)]
        self.tab_nav[tab] = self.dnav
        self._render_drawer(); self.drawer.open()

    def _close_drawer(self):
        self.drawer.close(); self.now.reset_focus(); self.now.setFocus()

    def _tab_changed(self, i):
        self.tab_nav[self.tab] = self.dnav            # aktuellen Tab-State merken
        self.tab = i; self.drawer.set_active(i)
        self.dnav = self.tab_nav.get(i) or [self._root_view(i)]
        self.tab_nav[i] = self.dnav
        self._render_drawer()

    def _root_view(self, tab):
        return {TAB_SC: {"v": "sc_root"}, TAB_RADIO: {"v": "radio_root"}}[tab]

    def _push(self, view):
        if self.dnav:
            self.dnav[-1]["cursor"] = self.drawer.list.currentRow()
        self.dnav.append(view); self._render_drawer()

    def _drawer_to_player(self):
        # Escape: aktuelle Cursor-Position + State merken, zurück zum Player
        v = self._view()
        if v is not None:
            v["cursor"] = self.drawer.list.currentRow()
        self.tab_nav[self.tab] = self.dnav
        self._close_drawer()

    def _drawer_reset(self):
        # Hoch in die Tab-Namen: State dieses Tabs verwerfen, sauber zum Player
        self.tab_nav.pop(self.tab, None)
        self.dnav = [self._root_view(self.tab)]
        self._close_drawer()

    def _drawer_back(self):
        if len(self.dnav) > 1:
            self.dnav[-1]["cursor"] = self.drawer.list.currentRow()
            self.dnav.pop(); self._render_drawer()
        else:
            self._close_drawer()

    def _view(self):
        return self.dnav[-1] if self.dnav else {"v": "sc_root"}

    def _view_label(self, entry):
        vt = entry["v"]
        if vt == "sc_search":
            return "Suchen"
        if vt == "sc_mod":
            return KIND_LABEL.get(entry.get("kind"), entry.get("kind", ""))
        if vt == "sc_results":
            return entry.get("query", "")
        if vt == "browse":
            fr = entry.get("fr") or {}
            return fr.get("title", "")
        if vt == "profile":
            return entry.get("title", "Profil")
        if vt == "playlist":
            i = entry.get("i")
            if i is not None and 0 <= i < len(self.playlists):
                return self.playlists[i]["name"]
            return "Playlist"
        if vt == "radio_manage":
            return "Sender bearbeiten"
        return None

    def _render_drawer(self):
        v = self._view(); lst = self.drawer.list; lst.clear()
        vt = v["v"]

        # early-out for deleted playlist
        if vt == "playlist" and v["i"] >= len(self.playlists):
            self.dnav = [self._root_view(self.tab)]; self.tab_nav[self.tab] = self.dnav
            return self._render_drawer()

        # ---- breadcrumb from nav stack ----
        parts = []
        prev = None
        for entry in self.dnav:
            label = self._view_label(entry)
            if label and label != prev:
                parts.append(label)
                prev = label
        sub = "  \u203a  ".join(parts)
        if vt in ("playlist", "radio_manage"):
            sub += "  (\u2039 \u203a verschiebt)"

        # ---- navigation for sub-views ----
        if len(self.dnav) > 1:
            lst.add_plain("Schließen", ("home",))
            lst.add_plain("Zurück", ("up",))

        # ---- view content ----
        if vt == "sc_root":
            lst.add_plain("Suchen", ("search",))
            lst.add_plain("Favoriten", ("favlist",))
            lst.add_plain("Playlists", ("pllist",))
            lst.add_plain("Verlauf", ("schistlist",))
        elif vt == "sc_search":
            for k in ("tracks", "playlists", "people", "tags"):
                lst.add_plain(KIND_LABEL[k], ("scmod", k))
            lst.add_plain("Link \u00f6ffnen", ("sclink",))
        elif vt == "sc_mod":
            kind = v["kind"]
            lst.add_plain("Neue Suche", ("scnew", kind))
            hh = [(i, h) for i, h in enumerate(self.sc_history) if h.get("kind") == kind]
            if hh:
                lst.add_sep("Verlauf")
                for i, h in hh:
                    lst.add_plain(h["q"], ("schist", i), indent=1)
            else:
                lst.add_sep("Noch nichts gesucht")
        elif vt == "sc_results":
            self._render_entries(lst, v)
        elif vt == "browse":
            fr = v["fr"]
            lst.add_plain("Als Playlist speichern", ("import",))
            self._render_entries(lst, fr)
        elif vt == "radio_root":
            if not self.radios:
                lst.add_sep("Noch kein Sender")
            for i, st in enumerate(self.radios):
                self._atom_row(lst, dict(st, etype="station"), ("st", i))
            lst.add_sep("")
            lst.add_plain("Neuer Sender", ("radionew",))
            lst.add_plain("Sender verwalten", ("stmanage",))
            lst.add_plain("Verlauf", ("rhistlist",))
        elif vt == "radio_manage":
            if not self.radios:
                lst.add_sep("Noch kein Sender")
            for i, st in enumerate(self.radios):
                lst.add_plain(st.get("title", "?"), ("stedit", i))
        elif vt == "profile":
            lst.add_plain("Uploads", ("pcat", "tracks"))
            lst.add_plain("Playlists", ("pcat", "sets"))
            lst.add_plain("Likes", ("pcat", "likes"))
            lst.add_plain("Reposts", ("pcat", "reposts"))
            lst.add_plain("Alles", ("pcat", ""))
        elif vt == "playlist":
            pl = self.playlists[v["i"]]
            lst.add_plain("Alle abspielen", ("plplay",))
            lst.add_plain("Mischen", ("plshuffle",))
            lst.add_plain("Playlist verwalten", ("plmenu",))
            lst.add_sep("%d Titel" % len(pl.get("tracks", [])))
            for i, t in enumerate(pl.get("tracks", [])):
                lst.add_plain(model.display_title(t), ("t", i), trailing=(t.get("uploader") or ""))
        elif vt == "favlist":
            if not self.sc_faves:
                lst.add_sep("Noch nichts favorisiert")
            for i, e in enumerate(self.sc_faves):
                self._atom_row(lst, e, ("fav", i))
        elif vt == "pllist":
            for i, pl in enumerate(self.playlists):
                lst.add_plain(pl["name"], ("pl", i), trailing="%d" % len(pl.get("tracks", [])))
            lst.add_plain("Neue Playlist", ("plnew",))
        elif vt == "schistlist":
            hh = [(i, t) for i, t in enumerate(self.history) if t.get("kind") in ("soundcloud", "url")]
            if not hh:
                lst.add_sep("Noch nichts gespielt")
            for i, t in hh:
                lst.add_plain(model.display_title(t), ("h", i), trailing=(t.get("uploader") or ""))
        elif vt == "rhistlist":
            rh = [(i, t) for i, t in enumerate(self.history) if t.get("kind") in ("radio", "radiosong")]
            if not rh:
                lst.add_sep("Noch nichts gespielt")
            for i, t in rh:
                lst.add_plain(t.get("title", "?"), ("h", i))

        self.drawer.set_subtitle(sub)
        self.tab_nav[self.tab] = self.dnav
        cur = v.get("cursor")
        if cur is not None and 0 <= cur < lst.count() and (lst.item(cur).flags() & Qt.ItemFlag.ItemIsSelectable):
            lst.setCurrentRow(cur)
        else:
            lst.select_first()
        if self.drawer.isVisible() and not self.input.isVisible() and not self.modal.isVisible():
            self.drawer.list.setFocus()

    # ---- Einheitliche Atome: track / set / person / station ----
    @staticmethod
    def _atom_kind(e):
        et = e.get("etype")
        if et in ("set", "playlist"):
            return "set"
        if et in ("drill", "user", "people", "person"):
            return "person"
        if et == "station":
            return "station"
        return "track"

    def _atom_row(self, lst, e, payload, indent=0):
        title = model.display_title(e)
        sub = e.get("uploader") or ""
        if self._atom_kind(e) == "person":
            lst.add_plain(title, payload, indent=indent)
        else:
            lst.add_plain(title, payload, trailing=sub, indent=indent)

    def _render_entries(self, lst, v):
        ents = v.get("entries", [])
        for i, e in enumerate(ents):
            kind = self._atom_kind(e)
            tag = "set" if kind == "set" else ("drill" if kind == "person" else "track")
            self._atom_row(lst, e, (tag, i))
        if v.get("loading") and not ents:
            lst.add_sep("l\u00e4dt \u2026")
        elif not ents:
            lst.add_sep("nichts gefunden")
        elif v.get("more"):
            lst.add_sep(""); lst.add_plain("Mehr laden", ("more",))

    # ============================ Drawer: OK (primär) ============================
    def _drawer_activate(self):
        p = self.drawer.list.payload()
        if not p:
            return
        self.dnav[-1]["cursor"] = self.drawer.list.currentRow()
        v = self._view(); k = p[0]
        if k == "home":
            self._drawer_reset(); return
        if k == "up":
            self._drawer_back(); return
        if k == "search":
            self._push({"v": "sc_search"})
        elif k == "scmod":
            self._push({"v": "sc_mod", "kind": p[1]})
        elif k == "scnew":
            self._tmp = {"kind": p[1]}; self._ask("%s suchen:" % KIND_LABEL[p[1]], self._do_search_text)
        elif k == "sclink":
            self._ask("SoundCloud-Link:", self._do_link)
        elif k == "schist":
            h = self.sc_history[p[1]]; self._start_search(h["kind"], h["q"])
        elif k == "fav":
            self._fav_open(self.sc_faves[p[1]])
        elif k == "track":
            self._play([model.entry_to_track(self._entries(v)[p[1]])], 0, station=True)
        elif k == "set":
            e = self._entries(v)[p[1]]; self._open_browse(model.display_title(e), e["url"])
        elif k == "drill":
            e = self._entries(v)[p[1]]; self._open_profile(model.display_title(e), e.get("url"))
        elif k == "pcat":
            base = v.get("base", ""); suf = p[1]
            labels = {"tracks": "Uploads", "sets": "Playlists", "likes": "Likes",
                      "reposts": "Reposts", "": "Alles"}
            url = base + ("/" + suf if suf else "")
            self._open_browse(labels.get(suf, "Alles"), url)
        elif k == "more":
            self._browse_more(v)
        elif k == "import":
            self._browse_import(v["fr"])
        elif k == "st":
            self._play(self.radios, p[1])          # Sender spielt sofort
        elif k == "radionew":
            self._tmp = {}; self._ask("Sender-Name:", self._radio_name)
        elif k == "stmanage":
            self._push({"v": "radio_manage"})
        elif k == "stedit":
            self._station_modal(p[1])
        elif k == "pl":
            self._push({"v": "playlist", "i": p[1]})
        elif k == "plnew":
            self._tmp = None; self._ask("Name der Playlist:", self._create_playlist)
        elif k == "plplay":
            self._play(self.playlists[v["i"]]["tracks"], 0)
        elif k == "plshuffle":
            self._shuffle_play(self.playlists[v["i"]]["tracks"])
        elif k == "plmenu":
            self._playlist_modal(v["i"])
        elif k == "t":
            self._play(self.playlists[v["i"]]["tracks"], p[1])
        elif k == "h":
            self._hist_activate(p[1])
        elif k == "favlist":
            self._push({"v": "favlist"})
        elif k == "pllist":
            self._push({"v": "pllist"})
        elif k == "schistlist":
            self._push({"v": "schistlist"})
        elif k == "rhistlist":
            self._push({"v": "rhistlist"})

    # ============================ Links/Rechts: verschieben oder Tab ============================
    @staticmethod
    def _entries(v):
        if "entries" in v:
            return v.get("entries") or []
        fr = v.get("fr") or {}
        return fr.get("entries") or []

    def _open_profile(self, name, url):
        base = model.sc_user_base(url) or (url or "").split("?")[0].rstrip("/")
        self._push({"v": "profile", "title": name or "Profil", "base": base})

    def _drawer_hswitch(self, d):
        p = self.drawer.list.payload(); v = self._view(); vt = v["v"]
        if vt == "favlist" and p and p[0] == "fav":
            j = self._reorder_list(self.sc_faves, p[1], d)
            self.settings["sc_faves"] = self.sc_faves; self._save()
            self._render_drawer(); self._select_payload(("fav", j)); return
        if vt == "pllist" and p and p[0] == "pl":
            j = self._reorder_list(self.playlists, p[1], d); self._save()
            self._render_drawer(); self._select_payload(("pl", j)); return
        if vt == "playlist" and p and p[0] == "t":
            j = self._reorder_list(self.playlists[v["i"]]["tracks"], p[1], d); self._save()
            self._render_drawer(); self._select_payload(("t", j)); return
        if vt == "radio_manage" and p and p[0] == "stedit":
            j = self._reorder_list(self.radios, p[1], d); self._save()
            self._render_drawer(); self._select_payload(("stedit", j)); return
        self.dnav[-1]["cursor"] = self.drawer.list.currentRow()
        self.drawer._switch(d)

    @staticmethod
    def _reorder_list(arr, i, d):
        j = i + d
        if 0 <= i < len(arr) and 0 <= j < len(arr):
            arr[i], arr[j] = arr[j], arr[i]; return j
        return i

    def _select_payload(self, payload):
        L = self.drawer.list
        for i in range(L.count()):
            if L.item(i).data(256) == payload:
                L.setCurrentRow(i); return

    # ============================ Drawer: A (Kontext-Modal) ============================
    def _drawer_menu(self):
        p = self.drawer.list.payload()
        if not p:
            return
        self.dnav[-1]["cursor"] = self.drawer.list.currentRow()
        v = self._view(); k = p[0]
        if k == "track":
            self._track_modal(self._entries(v)[p[1]], v)
        elif k in ("set", "drill"):
            self._entry_modal(self._entries(v)[p[1]])
        elif k == "fav":
            e = self.sc_faves[p[1]]
            if e.get("etype") in ("set", "drill", "user", "people"):
                self._entry_modal(e)
            else:
                self._track_modal(e, {})
        elif k == "schist":
            self._schist_modal(p[1])
        elif k == "st":
            self._station_modal(p[1])
        elif k == "stedit":
            self._station_modal(p[1])
        elif k == "pl":
            self._playlist_modal(p[1])
        elif k == "t":
            self._track_modal(self.playlists[v["i"]]["tracks"][p[1]],
                              {"list": self.playlists[v["i"]]["tracks"], "idx": p[1], "pl": v["i"]})
        elif k == "h":
            self._hist_activate(p[1])

    def _schist_modal(self, i):
        h = self.sc_history[i]
        self.modal.open_modal(h["q"], [
            {"type": "act", "label": "Erneut suchen", "fn": lambda: self._start_search(h["kind"], h["q"])},
            {"type": "act", "label": "Löschen", "fn": lambda: self._del_schist(i)},
        ])

    def _del_schist(self, i):
        if 0 <= i < len(self.sc_history):
            del self.sc_history[i]; self.settings["sc_history"] = self.sc_history; self._save()
        self._render_drawer(); self._refocus()

    def _entry_modal(self, e):
        is_person = self._atom_kind(e) == "person"
        if is_person:
            open_fn = lambda: self._open_profile(model.display_title(e), e.get("url"))
        else:
            open_fn = lambda: self._open_browse(model.display_title(e), e["url"])
        ctrls = [{"type": "act", "label": "\u00d6ffnen", "fn": open_fn},
                 {"type": "check", "label": "Favorit", "checked": self._is_fav(e),
                  "fn": lambda val: self._toggle_fav(e, val)}]
        self.modal.open_modal(model.display_title(e), ctrls)

    def _fav_open(self, e):
        if self._atom_kind(e) == "person":
            self._open_profile(model.display_title(e), e.get("url"))
        elif self._atom_kind(e) == "set":
            self._open_browse(model.display_title(e), e["url"])
        else:
            self._play([model.entry_to_track(e)], 0, station=True)

    # ============================ Favoriten ============================
    def _is_fav(self, e):
        u = e.get("url")
        return bool(u) and any(f.get("url") == u for f in self.sc_faves)

    def _toggle_fav(self, e, val):
        u = e.get("url")
        if not u:
            self._refocus(); return
        self.sc_faves = [f for f in self.sc_faves if f.get("url") != u]
        if val:
            keep = {k: e.get(k) for k in ("etype", "title", "url", "uploader", "kind", "sc_id", "thumbnail", "duration")
                    if e.get(k) is not None}
            keep.setdefault("etype", "track")
            self.sc_faves.insert(0, keep)
        self.settings["sc_faves"] = self.sc_faves; self._save()
        self._render_drawer(); self._refocus()

    # ============================ SoundCloud-Suche ============================
    def _do_search_text(self, q):
        q = q.strip()
        if q:
            self._start_search(self._tmp.get("kind", "tracks"), q)
        else:
            self._refocus()

    def _start_search(self, kind, q):
        self.sc_history = [h for h in self.sc_history if not (h["q"] == q and h["kind"] == kind)]
        self.sc_history.insert(0, {"q": q, "kind": kind}); del self.sc_history[20:]
        self.settings["sc_history"] = self.sc_history; self._save()
        if not self.drawer.isVisible():
            self.tab = TAB_SC; self.drawer.set_active(TAB_SC); self.dnav = [self._root_view(TAB_SC)]; self.drawer.open()
        view = {"v": "sc_results", "kind": kind, "query": q, "entries": [], "more": False, "loading": True}
        if self._view()["v"] == "sc_results":
            self.dnav[-1] = view
        else:
            self.dnav.append(view)
        self._render_drawer()
        self.search_token += 1; tok = self.search_token
        t = SearchThread(kind, q, tok)
        t.done.connect(self._on_search); t.error.connect(lambda m, k: self._toast("Suche fehlgeschlagen"))
        t.finished.connect(lambda t=t: self._drop(t)); self._threads.append(t); t.start()

    def _on_search(self, entries, used_cid, token):
        if token != self.search_token:
            return
        if used_cid:
            self._persist_cid(used_cid)
        for v in reversed(self.dnav):
            if v["v"] == "sc_results":
                v["entries"] = entries; v["loading"] = False; break
        if self.drawer.isVisible():
            self._render_drawer()

    def _do_link(self, url):
        url = url.strip()
        if not url:
            self._refocus(); return
        cls = model.classify_sc_url(url)
        if cls in ("track", "other"):
            t = model.make_track(url)
            if t:
                self._play([t], 0, station=True); self._resolve_titles([t])
        elif cls == "user":
            self._open_profile(self._sc_title(url), url)
        else:
            self._open_browse(self._sc_title(url), url)

    def _open_browse(self, title, url):
        cls = model.classify_sc_url(url); is_user = (cls == "user")
        fr = self._frame(title, {"type": "url", "value": url}, True, is_user, model.sc_user_base(url) if is_user else None)
        self._push({"v": "browse", "fr": fr})
        self._browse_load(fr, reset=True)

    @staticmethod
    def _sc_title(url):
        import re
        p = re.sub(r"^https?://[^/]+/", "", url).strip("/").replace("/sets/", "  ").replace("/", " ").replace("-", " ")
        return p or url

    def _frame(self, title, spec, importable, is_user=False, user_base=None):
        return {"v": "browse", "title": title, "spec": spec, "importable": importable,
                "is_user": is_user, "user_base": user_base, "entries": [], "page": 0,
                "more": True, "loading": True, "etype": None}

    def _browse_load(self, fr, reset):
        if reset:
            fr["entries"] = []; fr["page"] = 0; fr["more"] = True
        fr["page"] += 1; fr["loading"] = True
        start = (fr["page"] - 1) * config.PAGE_SIZE + 1
        self.explore_token += 1; tok = self.explore_token
        if self.drawer.isVisible():
            self._render_drawer()
        t = ExploreThread(fr["spec"], start, config.PAGE_SIZE, tok)
        t.done.connect(lambda e, m, k, f=fr: self._on_browse(f, e, m, k))
        t.error.connect(lambda msg, k, f=fr: self._on_browse(f, [], False, k))
        t.finished.connect(lambda t=t: self._drop(t)); self._threads.append(t); t.start()
        self._browse_token = tok

    def _on_browse(self, fr, entries, more, token):
        if token != getattr(self, "_browse_token", -1):
            return
        fr["entries"] += entries; fr["more"] = more; fr["loading"] = False
        if self.drawer.isVisible():
            self._render_drawer()

    def _browse_more(self, v):
        fr = v.get("fr") or v
        self._browse_load(fr, reset=False)

    def _browse_import(self, fr):
        if fr["spec"]["type"] == "search":
            tracks = [model.entry_to_track(e) for e in fr["entries"] if e["etype"] == "track"]
            if tracks:
                self.playlists.append({"name": fr["title"][:40], "tracks": tracks}); self._save(); self._toast("Importiert")
            return
        self.import_token += 1; tok = self.import_token; self._toast("Importiere …")
        t = ImportThread(fr["spec"]["value"], fr["title"][:40], tok)
        t.done.connect(self._on_import); t.error.connect(lambda m, k: self._toast("Import fehlgeschlagen"))
        t.finished.connect(lambda t=t: self._drop(t)); self._threads.append(t); t.start()

    def _on_import(self, tracks, title, token):
        if token != self.import_token:
            return
        if tracks:
            self.playlists.append({"name": title, "tracks": tracks}); self._save()
            self._toast("Importiert (%d)" % len(tracks)); self._resolve_titles(tracks)
        else:
            self._toast("Nichts gefunden")

    def _resolve_titles(self, tracks):
        need = [t for t in tracks if t.get("url") and (not (t.get("title") or "").strip()
                or (t.get("title") or "").lower().startswith(("http", "api-v2", "track ", "api.")))]
        if not need:
            return
        self.resolve_token = getattr(self, "resolve_token", 0) + 1; tok = self.resolve_token
        t = TitleResolveThread(need, tok)
        t.done.connect(self._on_resolve); t.finished.connect(lambda t=t: self._drop(t))
        self._threads.append(t); t.start()

    def _on_resolve(self, updates, token):
        if token != getattr(self, "resolve_token", -1) or not updates:
            return
        by = {u["url"]: u for u in updates if u.get("title")}
        if not by:
            return
        def patch(tr):
            u = by.get(tr.get("url"))
            if not u:
                return False
            tr["title"] = u["title"]
            for k in ("uploader", "duration", "thumbnail", "sc_id"):
                if u.get(k) is not None:
                    tr[k] = u[k]
            return True
        changed = False
        for pl in self.playlists:
            for tr in pl.get("tracks", []):
                changed = patch(tr) or changed
        for tr in self.engine.queue:
            patch(tr)
        for f in self.sc_faves:
            patch(f)
        if changed:
            self.settings["sc_faves"] = self.sc_faves; self._save()
        if self.engine.current_track:
            self.ui_current()
        if self.drawer.isVisible():
            self._render_drawer()

    # ============================ Track-Modal & Add-to ============================
    def _track_modal(self, entry, ctx):
        t = model.entry_to_track(entry) if entry.get("etype") else dict(entry)
        ctrls = [{"type": "act", "label": "Abspielen", "fn": lambda: self._play_from_ctx(t, ctx, station=True)},
                 {"type": "act", "label": "Zur Warteschlange", "fn": lambda: self._enqueue(t)},
                 {"type": "check", "label": "Favorit", "checked": self._is_fav(t),
                  "fn": lambda val: self._toggle_fav(dict(t, etype="track"), val)},
                 {"type": "act", "label": "Zu Playlist…", "fn": lambda: self._addto_modal(t)}]
        if t.get("kind") == "soundcloud":
            ctrls.append({"type": "act", "label": "Ähnliche abspielen", "fn": lambda: self._start_station(t)})
            if model.sc_profile_url(t):
                ctrls.append({"type": "act", "label": "Profil öffnen",
                              "fn": lambda: self._open_browse(t.get("uploader") or "Profil", model.sc_profile_url(t))})
        if ctx.get("pl") is not None:
            ctrls.append({"type": "act", "label": "Aus Playlist entfernen",
                          "fn": lambda: self._remove_from_pl(ctx["pl"], ctx["idx"])})
        self.modal.open_modal(t.get("title", "Titel"), ctrls)

    def _play_from_ctx(self, t, ctx, station=False):
        lst = ctx.get("list"); idx = ctx.get("idx")
        if lst is not None and idx is not None:
            self._play(lst, idx, station=False)
        else:
            self._play([t], 0, station=station)

    def _addto_modal(self, t):
        ctrls = [{"type": "header", "label": "Zu Playlist"}]
        for i, pl in enumerate(self.playlists):
            inside = any(x.get("url") == t.get("url") for x in pl.get("tracks", []))
            ctrls.append({"type": "check", "label": pl["name"], "checked": inside,
                          "fn": (lambda val, i=i: self._set_in_pl(t, i, val))})
        ctrls.append({"type": "act", "label": "Neue Playlist", "fn": lambda: self._ask("Name:", lambda s: self._create_with(t, s))})
        ctrls.append({"type": "act", "label": "Fertig", "fn": self._refocus})
        self.modal.open_modal("Zu Playlist", ctrls)

    def _set_in_pl(self, t, i, val):
        pl = self.playlists[i]; tr = pl.setdefault("tracks", [])
        exists = any(x.get("url") == t.get("url") for x in tr)
        if val and not exists:
            tr.append({k: t.get(k) for k in ("title", "url", "kind", "duration", "thumbnail", "uploader", "sc_id") if t.get(k) is not None})
        elif not val and exists:
            pl["tracks"] = [x for x in tr if x.get("url") != t.get("url")]
        self._save()

    # ============================ Radio / Playlist Modals ============================
    def _station_modal(self, i):
        st = self.radios[i]
        self.modal.open_modal(st.get("title", "Sender"), [
            {"type": "act", "label": "Abspielen", "fn": lambda: self._play(self.radios, i)},
            {"type": "check", "label": "Favorit", "checked": bool(st.get("fav")),
             "fn": lambda val: self._set_fav_radio(i, val)},
            {"type": "act", "label": "Umbenennen", "fn": lambda: self._ask("Neuer Name:", lambda s: self._radio_edit(i, "title", s), st.get("title", ""))},
            {"type": "act", "label": "URL ändern", "fn": lambda: self._ask("Stream-URL:", lambda s: self._radio_edit(i, "url", s), st.get("url", ""))},
            {"type": "act", "label": "Löschen", "fn": lambda: self._radio_del(i)},
        ])

    def _playlist_modal(self, i):
        pl = self.playlists[i]
        self.modal.open_modal(pl["name"], [
            {"type": "act", "label": "Alle abspielen", "fn": lambda: self._play(pl["tracks"], 0)},
            {"type": "act", "label": "Mischen", "fn": lambda: self._shuffle_play(pl["tracks"])},
            {"type": "act", "label": "Umbenennen", "fn": lambda: self._ask("Neuer Name:", lambda s: self._rename_pl(i, s), pl["name"])},
            {"type": "act", "label": "Löschen", "fn": lambda: self._del_pl(i)},
        ])

    def _set_fav_radio(self, i, val):
        self.radios[i]["fav"] = bool(val); self._save(); self._render_drawer(); self._refocus()

    def _radio_name(self, name):
        name = name.strip()
        if not name:
            self._refocus(); return
        self._tmp = {"title": name}; self._ask("Stream-URL:", self._radio_url)

    def _radio_url(self, url):
        url = url.strip()
        if url:
            self.radios.append({"title": self._tmp.get("title", url), "url": url, "kind": "radio"}); self._save()
        if self.tab == TAB_RADIO:
            self.dnav = [self._root_view(TAB_RADIO)]
        self._render_drawer(); self._refocus()

    def _radio_edit(self, i, key, val):
        val = val.strip()
        if val:
            self.radios[i][key] = val; self._save()
        self._render_drawer(); self._refocus()

    def _radio_del(self, i):
        if 0 <= i < len(self.radios):
            del self.radios[i]; self._save()
        self.dnav = [self._root_view(self.tab)]; self._render_drawer(); self._refocus()

    # ============================ Playlists ============================
    def _create_playlist(self, name):
        name = name.strip()
        if name:
            self.playlists.append({"name": name, "tracks": []}); self._save()
        self._render_drawer(); self._refocus()

    def _create_with(self, t, name):
        name = name.strip()
        if name:
            self.playlists.append({"name": name, "tracks": [dict(t)]}); self._save(); self._toast("Gespeichert")
        self._refocus()

    def _rename_pl(self, i, name):
        name = name.strip()
        if name:
            self.playlists[i]["name"] = name; self._save()
        self._render_drawer(); self._refocus()

    def _del_pl(self, i):
        if 0 <= i < len(self.playlists):
            del self.playlists[i]; self._save()
        self.dnav = [self._root_view(self.tab)]; self._render_drawer(); self._refocus()

    def _remove_from_pl(self, pl_i, idx):
        pl = self.playlists[pl_i]
        if 0 <= idx < len(pl["tracks"]):
            del pl["tracks"][idx]; self._save()
        self._render_drawer(); self._refocus()

    # ============================ Verlauf ============================
    def _hist_activate(self, i):
        e = self.history[i]
        if e.get("kind") == "radiosong":
            self.modal.open_modal(e.get("title", "Radio-Song"), [
                {"type": "act", "label": "Auf SoundCloud suchen", "fn": lambda: self._search_in_drawer("tracks", e.get("title", ""))},
            ])
        else:
            self._track_modal(e, {"list": self.history, "idx": i})

    def _search_in_drawer(self, kind, q):
        self.tab = TAB_SC; self.drawer.set_active(TAB_SC); self.dnav = [self._root_view(TAB_SC)]
        if not self.drawer.isVisible():
            self.drawer.open()
        self._start_search(kind, q)

    # ============================ Player-Optionen (A) ============================
    def _player_options(self):
        e = self.engine
        if e.current_track is None:
            self._open_drawer(); return
        if e.live:
            ctrls = []
            q = e.radio_query()
            if q:
                ctrls.append({"type": "act", "label": "Auf SoundCloud suchen", "fn": lambda: self._search_in_drawer("tracks", q)})
            ctrls.append({"type": "act", "label": "Sender wählen", "fn": lambda: self._open_drawer(TAB_RADIO)})
            self.modal.open_modal("Radio", ctrls); return
        rep = {"off": 0, "one": 1, "all": 2}[e.repeat]
        ct = e.current_track
        ctrls = [
            {"type": "act", "label": "Warteschlange", "fn": self._queue_modal},
            {"type": "act", "label": "Zur Warteschlange", "fn": lambda: self._enqueue(ct)},
            {"type": "check", "label": "Favorit", "checked": self._is_fav(ct),
             "fn": lambda val: self._toggle_fav(dict(ct, etype="track"), val)},
            {"type": "act", "label": "Zu Playlist…", "fn": lambda: self._addto_modal(ct)},
            {"type": "sel", "label": "Shuffle", "opts": [("Aus", False), ("An", True)],
             "idx": 1 if e.shuffle else 0, "fn": e.set_shuffle},
            {"type": "sel", "label": "Wiederholen", "opts": [("Aus", "off"), ("Track", "one"), ("Liste", "all")],
             "idx": rep, "fn": e.set_repeat},
            {"type": "sel", "label": "Autoplay", "opts": [("An", True), ("Aus", False)],
             "idx": 0 if e.autoplay else 1, "fn": e.set_autoplay},
        ]
        if ct.get("kind") == "soundcloud":
            ctrls.append({"type": "act", "label": "Ähnliche abspielen", "fn": lambda: self._start_station(ct)})
            if model.sc_profile_url(ct):
                ctrls.append({"type": "act", "label": "Profil öffnen", "fn": lambda: self._open_browse(ct.get("uploader") or "Profil", model.sc_profile_url(ct))})
        self.modal.open_modal("Optionen", ctrls)

    def _queue_modal(self):
        def build():
            ctrls = []
            for i, t in enumerate(self.engine.queue):
                ctrls.append({"type": "act", "label": t.get("title", "?"),
                              "move": True, "current": (i == self.engine.qindex),
                              "fn": (lambda i=i: self.engine.jump(i))})
            if not ctrls:
                ctrls = [{"type": "act", "label": "leer", "fn": self._refocus}]
            return ctrls
        self.modal.open_modal("Warteschlange (\u2039 \u203a verschiebt)", build(),
                              reorder=lambda i, dd: self.engine.move_queue(i, dd), rebuild=build)

    def _enqueue(self, t):
        self.engine.enqueue(dict(t)); self._refocus()

    # ============================ Wiedergabe ============================
    def _play(self, tracks, idx, station=False):
        tracks = [t for t in tracks if t]
        if not tracks:
            return
        self.engine.play_list(tracks, idx, station=station)
        self._close_all()

    def _shuffle_play(self, tracks):
        tracks = [t for t in tracks if t]
        if not tracks:
            return
        self.engine.shuffle = True
        self._play(tracks, random.randrange(len(tracks)))

    def _start_station(self, track):
        self.engine.start_station(track); self._close_all()

    def _close_all(self):
        self.modal.setVisible(False); self.input.setVisible(False); self.drawer.close()
        self.now.reset_focus(); self.now.setFocus()

    # ============================ Eingabe ============================
    def _ask(self, prompt, cb, initial=""):
        self._ask_cb = cb; self.input.open_input(prompt, initial)

    def _input_done(self, text):
        cb = self._ask_cb; self._ask_cb = None
        if cb:
            cb(text)

    def _refocus(self):
        if self.modal.isVisible():
            self.modal.list.setFocus()
        elif self.drawer.isVisible():
            self.drawer.list.setFocus()
        else:
            self.now.setFocus()

    # ============================ Engine-Host ============================
    def ui_current(self):
        e = self.engine; t = e.current_track
        if t is None:
            return
        if e.live:
            self.now.set_track(e.current_title or t.get("title", ""), t.get("title", ""))
        else:
            self.now.set_track(t.get("title", "\u2014"), t.get("uploader") or model.source_label(t))
        self.now.set_live(e.live); self.now.set_playing(e.playing and not e.paused)
        self.now.set_modes(e.shuffle, e.repeat)
        self._refresh_nextup(); self.ui_stage()

    def ui_progress(self, pos, dur, live):
        if not self.drawer.isVisible() and not self.modal.isVisible():
            self.now.set_progress(pos, dur, live)

    def ui_stage(self):
        e = self.engine; fg = e.fg_deck()
        self.now.set_background(self.deck_bg[fg]); self.now.set_playing(e.playing and not e.paused)
        items = []
        if e.live:
            t = e.current_track
            if t:
                items.append({"key": t.get("url", "live"), "cover": self.deck_cover[e.cur],
                              "playing": e.playing and not e.paused, "gain": 1.0, "role": "center"})
        elif e.fading:
            tf = e.decks[e.fade_from].track; tt = e.decks[e.fade_to].track
            if tf:
                items.append({"key": tf.get("url"), "cover": self.deck_cover[e.fade_from],
                              "playing": not e.paused, "gain": e.decks[e.fade_from].gain, "role": "outgoing"})
            if tt:
                items.append({"key": tt.get("url"), "cover": self.deck_cover[e.fade_to],
                              "playing": not e.paused, "gain": e.decks[e.fade_to].gain, "role": "incoming"})
        else:
            t = e.current_track
            if t:
                items.append({"key": t.get("url"), "cover": self.deck_cover[e.cur],
                              "playing": e.playing and not e.paused, "gain": 1.0, "role": "center"})
        self.now.set_items(items, e.live)

    def ui_modes(self):
        self.settings["autoplay"] = self.engine.autoplay; self.settings["shuffle"] = self.engine.shuffle
        self.settings["repeat"] = self.engine.repeat; self._save()
        self.now.set_modes(self.engine.shuffle, self.engine.repeat)

    def ui_toast(self, text):
        self._toast(text)

    def cover(self, deck_idx, track):
        # altes Cover/Bg NICHT nullen -> kein Schwarz-Flackern beim Radio-Refresh
        self._cover_seq += 1; seq = self._cover_seq
        self.deck_ctoken[deck_idx] = seq; self._cover_jobs[seq] = deck_idx
        if track.get("thumbnail") or track.get("kind") in ("soundcloud", "url", "radio"):
            ct = CoverThread(track, seq)
            ct.got.connect(self._on_cover); ct.finished.connect(lambda ct=ct: self._drop(ct))
            self._threads.append(ct); ct.start()

    def _on_cover(self, data, seq):
        idx = self._cover_jobs.pop(seq, None)
        if idx is None or seq != self.deck_ctoken[idx]:
            return
        pix = QPixmap()
        if pix.loadFromData(data):
            self.deck_cover[idx] = pix; self.deck_bg[idx] = make_blurred(pix); self.ui_stage()

    def push_history(self, track):
        if not track or not track.get("url"):
            return
        u = track["url"]; self.history = [h for h in self.history if h.get("url") != u]
        self.history.insert(0, {k: track.get(k) for k in ("title", "url", "kind", "duration", "thumbnail", "uploader") if track.get(k) is not None})
        del self.history[config.HISTORY_CAP:]; self._save()
        if self.drawer.isVisible() and self._view()["v"] == "radio_root":
            self._render_drawer()

    def radio_song(self, text):
        text = (text or "").strip()
        if not text:
            return
        self.history = [h for h in self.history if not (h.get("kind") == "radiosong" and h.get("title") == text)]
        self.history.insert(0, {"title": text, "kind": "radiosong"}); del self.history[config.HISTORY_CAP:]; self._save()
        if self.drawer.isVisible() and self._view()["v"] == "radio_root":
            self._render_drawer()

    def want_continuation(self, seed, station_on):
        if self._more_spec and not self._more_busy:
            self._more_busy = True; self._more_page += 1; self._more_token += 1; tok = self._more_token
            start = (self._more_page - 1) * config.PAGE_SIZE + 1
            t = ExploreThread(dict(self._more_spec), start, config.PAGE_SIZE, tok)
            t.done.connect(self._on_more); t.error.connect(self._on_more_err)
            t.finished.connect(lambda t=t: self._drop(t)); self._threads.append(t); t.start()
        elif station_on and seed and seed.get("kind") == "soundcloud":
            self.related_token += 1; tok = self.related_token
            t = RelatedThread(seed, tok); t.done.connect(self._on_related)
            t.finished.connect(lambda t=t: self._drop(t)); self._threads.append(t); t.start()
        else:
            self.engine.continuation_idle()

    def _on_more(self, entries, more, token):
        if token != self._more_token:
            return
        self._more_busy = False
        tracks = [model.entry_to_track(e) for e in entries if e.get("etype") == "track"]
        if not more or not tracks:
            self._more_spec = None
        self.engine.add_tracks(tracks) if tracks else self.engine.continuation_idle()

    def _on_more_err(self, msg, token):
        if token == self._more_token:
            self._more_busy = False; self._more_spec = None; self.engine.continuation_idle()

    def _on_related(self, entries, used_cid, token):
        if token != self.related_token:
            return
        if used_cid:
            self._persist_cid(used_cid)
        tracks = [model.entry_to_track(e) for e in entries]
        self.engine.add_tracks(tracks) if tracks else self.engine.continuation_idle()

    def _persist_cid(self, cid):
        sc.set_client_id(cid)
        if self.settings.get("sc_client_id") != sc.SC_CID:
            self.settings["sc_client_id"] = sc.SC_CID or ""; self._save()

    def queue_changed(self):
        self._refresh_nextup()

    def persist(self):
        self._save()

    def _refresh_nextup(self):
        self.now.set_nextup([(t.get("title", "?"), t.get("uploader") or model.source_label(t))
                             for t in self.engine.nextup(3)])

    # ============================ Status ============================
    def _on_volume(self, dirn):
        self.engine.change_volume(dirn)
        self.now.set_volume(self.engine.user_gain)
        self.settings["volume"] = int(round(self.engine.user_gain * 100)); self._save()

    def _toast(self, text):
        pass

    # ============================ Misc ============================
    def _save(self):
        store.save_data({"playlists": self.playlists, "radios": self.radios,
                         "favorites": [], "history": self.history, "settings": self.settings})

    def _drop(self, t):
        try:
            self._threads.remove(t)
        except ValueError:
            pass

    def resizeEvent(self, e):
        for w in (getattr(self, "drawer", None), getattr(self, "modal", None), getattr(self, "input", None)):
            if w is not None:
                w.setGeometry(0, 0, self.width(), self.height())
        super().resizeEvent(e)

    def closeEvent(self, e):
        for fn in (self.frame.stop, self.poll.stop, self.analyzer.close, sounds.close, self.engine.terminate):
            try:
                fn()
            except Exception:
                pass
        e.accept()

    def _style(self):
        from .style import STYLE
        self.setStyleSheet(STYLE)
