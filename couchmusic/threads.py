"""Hintergrund-Threads: SoundCloud-Suche/Browse, Cover, Related, Import."""
import re
import urllib.request
from PyQt6.QtCore import QThread, pyqtSignal

from . import soundcloud as sc
from . import model


def _ydl(opts):
    import yt_dlp
    base = {"quiet": True, "no_warnings": True, "skip_download": True}
    base.update(opts)
    return yt_dlp.YoutubeDL(base)


class ExploreThread(QThread):
    # entries, more, token
    done = pyqtSignal(list, bool, int)
    error = pyqtSignal(str, int)

    def __init__(self, spec, start, count, token):
        super().__init__()
        self.spec = dict(spec); self.start_idx = start; self.count = count; self.token = token

    def run(self):
        try:
            typ = self.spec.get("type")
            if typ == "search":
                target = "scsearch%d:%s" % (self.start_idx + self.count - 1, self.spec["value"])
            else:
                target = self.spec["value"]
            with _ydl({"extract_flat": True, "playliststart": self.start_idx,
                       "playlistend": self.start_idx + self.count - 1}) as ydl:
                info = ydl.extract_info(target, download=False)
            entries = self._parse(info)
            more = len(entries) >= self.count
            self.done.emit(entries, more, self.token)
        except Exception as e:
            self.error.emit(str(e), self.token)

    def _parse(self, info):
        out = []
        for e in (info.get("entries") or []):
            if not e:
                continue
            url = e.get("url") or e.get("webpage_url") or ""
            etype = "track"
            it = (e.get("ie_key") or e.get("_type") or "").lower()
            low = url.lower()
            if "playlist" in (e.get("_type") or "") or "/sets/" in low:
                etype = "set"
            elif "soundclouduser" in it or model.classify_sc_url(url) == "user":
                etype = "drill"
            out.append({"etype": etype, "title": e.get("title") or model.title_from_url(url) or url,
                        "url": url, "kind": "soundcloud",
                        "uploader": e.get("uploader"),
                        "duration": e.get("duration"),
                        "thumbnail": e.get("thumbnail"),
                        "sc_id": e.get("id") if str(e.get("id") or "").isdigit() else None})
        return out


class ImportThread(QThread):
    done = pyqtSignal(list, str, int)
    error = pyqtSignal(str, int)

    def __init__(self, url, title, token):
        super().__init__()
        self.url = url; self.title = title; self.token = token

    def run(self):
        try:
            with _ydl({"extract_flat": True}) as ydl:
                info = ydl.extract_info(self.url, download=False)
            tracks = []
            for e in (info.get("entries") or []):
                if not e:
                    continue
                u = e.get("url") or e.get("webpage_url")
                if not u:
                    continue
                tracks.append({"title": e.get("title") or model.title_from_url(u) or u, "url": u, "kind": "soundcloud",
                               "duration": e.get("duration"), "thumbnail": e.get("thumbnail"),
                               "uploader": e.get("uploader"),
                               "sc_id": e.get("id") if str(e.get("id") or "").isdigit() else None})
            self.done.emit(tracks, self.title, self.token)
        except Exception as e:
            self.error.emit(str(e), self.token)


class CoverThread(QThread):
    got = pyqtSignal(bytes, int)

    def __init__(self, track, token):
        super().__init__()
        self.track = dict(track); self.token = token

    def run(self):
        try:
            thumb = self.track.get("thumbnail")
            kind = self.track.get("kind")
            url = self.track.get("url", "")
            if not thumb and kind == "radio":
                thumb = self._azuracast(url)
            if not thumb and kind in ("soundcloud", "url"):
                try:
                    with _ydl({"noplaylist": True}) as ydl:
                        info = ydl.extract_info(url, download=False)
                    thumb = (info or {}).get("thumbnail")
                    if not thumb and (info or {}).get("thumbnails"):
                        thumb = info["thumbnails"][-1].get("url")
                except Exception:
                    thumb = None
            if not thumb:
                return
            req = urllib.request.Request(thumb, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=10).read()
            if data:
                self.got.emit(data, self.token)
        except Exception:
            pass

    @staticmethod
    def _azuracast(url):
        import json
        m = re.match(r"(https?://[^/]+)/(?:public|listen|radio)/([^/?#]+)", url or "")
        if not m:
            return None
        api = "%s/api/nowplaying/%s" % (m.group(1), m.group(2))
        try:
            req = urllib.request.Request(api, headers={"User-Agent": "Mozilla/5.0"})
            info = json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8", "replace"))
            if isinstance(info, list) and info:
                info = info[0]
            return (info or {}).get("now_playing", {}).get("song", {}).get("art")
        except Exception:
            return None


class RelatedThread(QThread):
    # entries, used_client_id, token
    done = pyqtSignal(list, str, int)

    def __init__(self, seed_track, token):
        super().__init__()
        self.seed = dict(seed_track); self.token = token

    def run(self):
        try:
            cid = sc.client_id()
            if not cid:
                self.done.emit([], "", self.token); return
            entries, used = sc.related(self.seed, cid, limit=40)
            self.done.emit(entries, used or "", self.token)
        except Exception:
            self.done.emit([], sc.SC_CID or "", self.token)


class SearchThread(QThread):
    # entries, used_client_id, token
    done = pyqtSignal(list, str, int)
    error = pyqtSignal(str, int)

    def __init__(self, kind, query, token):
        super().__init__()
        self.kind = kind; self.query = query; self.token = token

    def run(self):
        try:
            cid = sc.client_id()
            entries, used = sc.search(self.kind, self.query, cid, limit=30)
            if entries or self.kind != "tracks":
                self.done.emit(entries, used or "", self.token); return
        except Exception:
            pass
        # Fallback: Tracks über yt-dlp
        try:
            with _ydl({"extract_flat": True, "playlistend": 30}) as ydl:
                info = ydl.extract_info("scsearch30:" + self.query, download=False)
            out = []
            for e in (info.get("entries") or []):
                if not e:
                    continue
                u = e.get("url") or e.get("webpage_url")
                if not u:
                    continue
                out.append({"etype": "track", "title": e.get("title") or model.title_from_url(u) or u, "url": u,
                            "kind": "soundcloud", "uploader": e.get("uploader"),
                            "duration": e.get("duration"), "thumbnail": e.get("thumbnail"),
                            "sc_id": e.get("id") if str(e.get("id") or "").isdigit() else None})
            self.done.emit(out, sc.SC_CID or "", self.token)
        except Exception as e:
            self.error.emit(str(e), self.token)


class TitleResolveThread(QThread):
    # liste von {url,title,uploader,duration,thumbnail,sc_id}, token
    done = pyqtSignal(list, int)

    def __init__(self, tracks, token, limit=60):
        super().__init__()
        self.tracks = [dict(t) for t in tracks]; self.token = token; self.limit = limit

    def run(self):
        out = []
        n = 0
        for t in self.tracks:
            if n >= self.limit:
                break
            title = (t.get("title") or "").strip()
            looks_resolved = title and not title.lower().startswith(("http", "api-v2", "track ", "api."))
            if looks_resolved:
                continue
            u = t.get("url")
            if not u:
                continue
            n += 1
            try:
                with _ydl({"noplaylist": True}) as ydl:
                    info = ydl.extract_info(u, download=False)
                out.append({"url": u, "title": info.get("title") or title,
                            "uploader": info.get("uploader"),
                            "duration": info.get("duration"),
                            "thumbnail": info.get("thumbnail"),
                            "sc_id": info.get("id") if str(info.get("id") or "").isdigit() else t.get("sc_id")})
            except Exception:
                continue
        self.done.emit(out, self.token)
