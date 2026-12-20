from __future__ import annotations

import copy
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
DATA_DIR = Path(os.environ.get("SIDESCREEN_DATA", ROOT / "data"))

DEFAULTS: dict = {
    "port": 8787,
    "bind": "0.0.0.0",
    "allowed_hosts": [],
    "name": "Mac",
    "weather": {"latitude": None, "longitude": None, "unit": "celsius"},
    "vault": {"path": "", "name": "", "projects_folder": "01 Projects", "inbox_folder": "00 Inbox"},
    "extra_projects": [],
    "repos": {"paths": [], "scan": []},
    "github": {"user": ""},
    "calendars": [],
    "reminders": {"enabled": False, "lists": []},
    "browser": "Safari",
    "dock": [],
    "links": [],
    "brightness": {"method": "auto"},
    "power": {"restart": True, "shutdown": True},
    "home": {"scenes": [], "rooms": []},
    "deck": {
        "pages": [
            {
                "id": "media",
                "name": "Media",
                "icon": "music",
                "keys": [
                    {"id": "prev", "label": "Previous", "icon": "prev", "action": {"type": "media", "command": "previous"}},
                    {"id": "play", "label": "Play", "icon": "play", "action": {"type": "media", "command": "playpause"}},
                    {"id": "next", "label": "Next", "icon": "next", "action": {"type": "media", "command": "next"}},
                    {"id": "mute", "label": "Mute", "icon": "mute", "action": {"type": "mute"}},
                    {"id": "lock", "label": "Lock", "icon": "lock", "action": {"type": "power", "command": "lock"}},
                    {"id": "sleep", "label": "Sleep", "icon": "moon", "action": {"type": "power", "command": "sleep"}},
                ],
            }
        ]
    },
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def config_path() -> Path:
    return Path(os.environ.get("SIDESCREEN_CONFIG", ROOT / "config.json"))


def load(path: Path = None) -> dict:
    path = path or config_path()
    user: dict = {}
    if path.exists():
        with open(path, encoding="utf-8") as fh:
            user = json.load(fh)
        if not isinstance(user, dict):
            raise ValueError("config.json must contain a JSON object")
    cfg = _merge(DEFAULTS, user)
    cfg["port"] = int(cfg["port"])
    return cfg
