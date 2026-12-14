"""Reine Helfer: Track-Objekte, Formatierung, URL-Klassifizierung."""
import re


def fmt_time(s):
    try:
        s = int(s)
    except Exception:
        return "0:00"
    if s < 0:
        s = 0
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def make_track(url, title=None, kind=None):
    url = (url or "").strip()
    if not url:
        return None
    if kind is None:
        kind = "soundcloud" if "soundcloud.com" in url else "url"
    return {"title": title or url, "url": url, "kind": kind,
            "duration": None, "thumbnail": None, "uploader": None, "sc_id": None}


def source_label(track):
    k = track.get("kind")
    return {"soundcloud": "SoundCloud", "radio": "Radio", "url": "Link",
            "radiosong": "Radio"}.get(k, "Lokal")


def source_icon(track):
    """Glyph je Quelle (für Listen)."""
    return {"soundcloud": "\u2601", "radio": "\u25cf", "url": "\u2197",
            "radiosong": "\u266a"}.get(track.get("kind"), "\u266a")


def entry_to_track(e):
    return {"title": display_title(e), "url": e.get("url"),
            "kind": e.get("kind", "soundcloud"), "duration": e.get("duration"),
            "thumbnail": e.get("thumbnail"), "uploader": e.get("uploader"),
            "sc_id": e.get("sc_id")}


def _humanize(slug):
    s = re.sub(r"[-_]+", " ", slug or "").strip()
    s = re.sub(r"\s+", " ", s)
    return s.title() if s else ""


def title_from_url(url):
    """Lesbarer Name aus einem SoundCloud-/Web-Link (ohne Netz)."""
    u = (url or "").split("?")[0].rstrip("/")
    if not u:
        return ""
    m = re.search(r"api[-.]v2\.soundcloud\.com/tracks/(\d+)", u)
    if m:
        return "Track " + m.group(1)
    seg = u.rsplit("/", 1)[-1]
    if seg in ("likes", "sets", "tracks", "reposts"):
        parts = [p for p in u.split("/") if p]
        seg = parts[-2] if len(parts) >= 2 else seg
    h = _humanize(seg)
    return h or u


def display_title(e):
    """Titel eines Eintrags; fällt auf den Link-Slug zurück statt rohe URL."""
    t = (e.get("title") or "").strip()
    if t and not t.lower().startswith(("http", "api-v2", "api.")):
        return t
    return title_from_url(e.get("url") or "") or t or (e.get("url") or "?")


def classify_sc_url(url):
    u = (url or "").split("?")[0].rstrip("/")
    if not u or "soundcloud.com" not in u:
        return "other"
    tail = u.split("soundcloud.com/", 1)[-1]
    parts = [p for p in tail.split("/") if p]
    if not parts:
        return "other"
    if parts[-1] in ("likes",):
        return "userlikes"
    if "sets" in parts:
        return "set"
    if len(parts) == 1:
        return "user"
    if len(parts) == 2:
        return "track"
    return "other"


def sc_user_base(url):
    m = re.match(r"(https?://(?:www\.|m\.)?soundcloud\.com/[^/?#]+)", url or "")
    return m.group(1) if m else None


def sc_profile_url(track):
    return sc_user_base(track.get("url", "") or "")
