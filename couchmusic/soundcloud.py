"""SoundCloud API v2: client_id scrapen (wie yt-dlp), resolve, related/Station."""
import re
import json
import urllib.request
import urllib.parse
import urllib.error

SC_CID = None
_ASSET_RE = re.compile(r'<script[^>]+src="(https://[^"]+sndcdn\.com/assets/[^"]+\.js)"')
_CID_RES = [re.compile(r'client_id\s*[:=]\s*"([0-9a-zA-Z]{32})"'),
            re.compile(r'[,{]client_id:"([0-9a-zA-Z]{32})"')]


def set_client_id(cid):
    global SC_CID
    if cid:
        SC_CID = cid


def _get(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace")


def scrape_client_id():
    try:
        html = _get("https://soundcloud.com/")
    except Exception:
        return None
    for src in reversed(_ASSET_RE.findall(html)):
        try:
            js = _get(src)
        except Exception:
            continue
        for rx in _CID_RES:
            m = rx.search(js)
            if m:
                return m.group(1)
    return None


def client_id(force=False):
    global SC_CID
    if SC_CID and not force:
        return SC_CID
    cid = scrape_client_id()
    if cid:
        SC_CID = cid
    return SC_CID


def _api(path, params, cid):
    q = dict(params); q["client_id"] = cid
    url = "https://api-v2.soundcloud.com" + path + "?" + urllib.parse.urlencode(q)
    return json.loads(_get(url))


def resolve_id(url, cid):
    try:
        data = _api("/resolve", {"url": url}, cid)
    except Exception:
        return None
    return data.get("id") if isinstance(data, dict) else None


def track_id(track, cid):
    if track.get("sc_id"):
        return track["sc_id"]
    m = re.search(r"/tracks/(\d+)", track.get("url", "") or "")
    if m:
        return int(m.group(1))
    return resolve_id(track.get("url", ""), cid)


def track_to_entry(t):
    if not isinstance(t, dict) or t.get("kind") != "track":
        return None
    url = t.get("permalink_url")
    if not url:
        return None
    dur = t.get("duration")
    return {"title": t.get("title") or url, "url": url, "kind": "soundcloud",
            "uploader": (t.get("user") or {}).get("username"),
            "duration": (dur / 1000.0 if dur else None),
            "thumbnail": t.get("artwork_url"), "sc_id": t.get("id")}


def related(track, cid, limit=40):
    """(entries, used_client_id). Erneuert client_id einmal bei 401/403."""
    tid = track_id(track, cid)
    if not tid:
        return [], cid
    path = "/tracks/%s/related" % tid
    params = {"limit": limit, "offset": 0, "linked_partitioning": 1}
    try:
        data = _api(path, params, cid)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            cid = client_id(force=True)
            if not cid:
                return [], cid
            try:
                data = _api(path, params, cid)
            except Exception:
                return [], cid
        else:
            return [], cid
    except Exception:
        return [], cid
    coll = data.get("collection") if isinstance(data, dict) else None
    out = []
    for t in (coll or []):
        e = track_to_entry(t)
        if e:
            out.append(e)
    return out, cid


def _user_to_entry(u):
    url = u.get("permalink_url")
    if not url:
        return None
    return {"etype": "drill", "title": u.get("username") or url, "url": url,
            "kind": "soundcloud", "uploader": None, "is_user": True}


def _set_to_entry(p):
    url = p.get("permalink_url")
    if not url:
        return None
    n = p.get("track_count")
    sub = (p.get("user") or {}).get("username")
    return {"etype": "set", "title": p.get("title") or url, "url": url,
            "kind": "soundcloud", "uploader": sub, "count": n}


def search(kind, query, cid, limit=30):
    """kind: 'tracks'|'playlists'|'people'|'tags'. (entries, used_cid)."""
    if not cid:
        cid = client_id()
    if not cid:
        return [], cid
    q = query.strip()
    if kind == "tags":
        path = "/search/tracks"; params = {"q": q if q.startswith("#") else ("#" + q)}
        mapper = lambda t: track_to_entry_e(t)
    elif kind == "playlists":
        path = "/search/playlists"; params = {"q": q}; mapper = _set_to_entry
    elif kind == "people":
        path = "/search/users"; params = {"q": q}; mapper = _user_to_entry
    else:
        path = "/search/tracks"; params = {"q": q}; mapper = track_to_entry_e
    params.update({"limit": limit, "offset": 0, "linked_partitioning": 1})
    try:
        data = _api(path, params, cid)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            cid = client_id(force=True)
            if not cid:
                return [], cid
            try:
                data = _api(path, params, cid)
            except Exception:
                return [], cid
        else:
            return [], cid
    except Exception:
        return [], cid
    coll = data.get("collection") if isinstance(data, dict) else None
    out = []
    for it in (coll or []):
        e = mapper(it)
        if e:
            out.append(e)
    return out, cid


def track_to_entry_e(t):
    e = track_to_entry(t)
    if e:
        e = dict(e); e["etype"] = "track"
    return e
