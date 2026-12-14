"""Datenspeicher (eine Quelle der Wahrheit): library.json, atomar."""
import os
import json
import tempfile
from . import config


def load_data():
    data = {"playlists": [], "radios": [], "favorites": [], "history": [],
            "settings": dict(config.DEFAULT_SETTINGS)}
    try:
        with open(config.LIB_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        for k in ("playlists", "radios", "favorites", "history"):
            if isinstance(raw.get(k), list):
                data[k] = raw[k]
        if isinstance(raw.get("settings"), dict):
            data["settings"].update(raw["settings"])
    except Exception:
        pass
    # Favoriten: nur sinnvolle Einträge (Track mit url ODER Quelle mit spec)
    data["favorites"] = [f for f in data["favorites"]
                         if isinstance(f, dict) and (f.get("url") or f.get("spec"))]
    return data


def save_data(data):
    try:
        os.makedirs(config.LIB_DIR, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=config.LIB_DIR, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, config.LIB_FILE)
    except Exception:
        pass
