"""Collects everything the screen shows into one snapshot."""
from __future__ import annotations

import re
import time
from datetime import datetime
from pathlib import Path

from collections import deque

from . import calendar_ics, feeds, gitrepos, macos, player, vault, weather
from .util import Source


def _when(value: str):
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.astimezone()


def slug(*parts: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", " ".join(parts).lower()).strip("-")[:60]


def normalise(cfg: dict) -> dict:
    """Give every scene, device, deck page and key a stable id."""
    for scene in cfg["home"].get("scenes", []):
        scene.setdefault("id", slug("scene", scene.get("name", "")))
    for room in cfg["home"].get("rooms", []):
        for device in room.get("devices", []):
            device.setdefault("id", slug(room.get("name", ""), device.get("name", "")))
    for page in cfg["deck"].get("pages", []):
        page.setdefault("id", slug(page.get("name", "page")))
        for index, key in enumerate(page.get("keys", [])):
            key.setdefault("id", f"{page['id']}-{index}")
    for link in cfg.get("links", []):
        link.setdefault("id", slug(link.get("name", "link")))
    return cfg


class State:
    def __init__(self, cfg: dict, data_dir: Path):
        self.cfg = normalise(cfg)
        self.data_dir = data_dir
        self.home_override: dict = {}
        self.assumed: dict = {}
        self.scene_active = {"id": None, "at": 0.0}
        self.last_source = None
        self.history: deque = deque(maxlen=12)
        c = self.cfg
        self.sources = {
            "system": Source("system", macos.system, 3, blocking_first=True),
            "brightness": Source("brightness", lambda: macos.get_brightness(c["brightness"]), 30, blocking_first=True),
            "spotify": Source("spotify", player.spotify, 2, blocking_first=True),
            "youtube": Source("youtube", lambda: player.youtube(c.get("browser", "")), 3, blocking_first=True),
            "github": Source("github", lambda: gitrepos.github(c.get("github", {}).get("user", "")), 900),
            "apps": Source("apps", macos.running_apps, 10, blocking_first=True),
            "outputs": Source("outputs", macos.outputs, 30),
            "vault": Source("vault", lambda: vault.scan(c["vault"]), 30),
            "repos": Source("repos", lambda: gitrepos.scan(c["repos"]), 60),
            "calendar": Source("calendar", lambda: calendar_ics.fetch(c["calendars"]), 600),
            "weather": Source("weather", lambda: weather.fetch(c["weather"]), 900),
            "reminders": Source("reminders", self._reminders, 300),
            "batteries": Source("batteries", macos.batteries, 60),
            "home": Source("home", self._home_states, 90),
            "feeds": Source("feeds", lambda: feeds.read(data_dir / "feeds"), 15, blocking_first=True),
            "shortcuts": Source("shortcuts", macos.list_shortcuts, 60, blocking_first=True),
        }

    # --- HomeKit shortcuts -------------------------------------------------
    @staticmethod
    def device_names(device: dict) -> dict:
        """Shortcut names for a device: '<base> On', '<base> Off', '<base>' (toggle), '<base> State'."""
        base = device.get("shortcut") or f"Side {device.get('name', '')}"
        return {"on": device.get("on") or f"{base} On", "off": device.get("off") or f"{base} Off",
                "toggle": device.get("toggle") or base, "state": device.get("state") or f"{base} State"}

    @staticmethod
    def scene_name(scene: dict) -> str:
        return scene.get("shortcut") or f"Side {scene.get('name', '')}"

    def shortcut_set(self) -> set:
        return set(self.sources["shortcuts"].get() or [])

    # --- slow collectors -------------------------------------------------
    def _reminders(self) -> list:
        rem = self.cfg["reminders"]
        return macos.reminders(rem.get("lists", [])) if rem.get("enabled") else []

    def _home_states(self) -> dict:
        states = {}
        available = set(macos.list_shortcuts())
        for room in self.cfg["home"].get("rooms", []):
            for device in room.get("devices", []):
                name = self.device_names(device)["state"]
                if name in available:
                    code, out = macos.run_shortcut(name, timeout=20)
                    if code == 0:
                        states[device["id"]] = macos.read_state(out)
        return states

    # --- lookups used by actions ----------------------------------------
    def project_url(self, project_id: str):
        for project in (self.sources["vault"].value or {}).get("projects", []):
            if project["id"] == project_id:
                return project["url"]
        return None

    def device(self, device_id: str):
        for room in self.cfg["home"].get("rooms", []):
            for device in room.get("devices", []):
                if device["id"] == device_id:
                    return device
        return None

    def scene(self, scene_id: str):
        return next((s for s in self.cfg["home"].get("scenes", []) if s["id"] == scene_id), None)

    def key(self, key_id: str):
        for page in self.cfg["deck"].get("pages", []):
            for key in page.get("keys", []):
                if key["id"] == key_id:
                    return key
        return None

    def allowed_apps(self) -> set:
        names = set(self.cfg.get("dock", []))
        for page in self.cfg["deck"].get("pages", []):
            for key in page.get("keys", []):
                if key.get("action", {}).get("type") == "app":
                    names.add(key["action"].get("name", ""))
        names.update(self.sources["apps"].value or [])
        return {n for n in names if n}

    def set_device(self, device_id: str, on):
        """Remember what we just did; toggles without a state shortcut flip a best guess."""
        if on is None:
            on = not self.assumed.get(device_id, False)
        self.assumed[device_id] = on
        self.home_override[device_id] = (on, time.time())

    # --- snapshot ----------------------------------------------------------
    def _home(self) -> dict:
        states = self.sources["home"].get() or {}
        available = self.shortcut_set()
        now = time.time()
        rooms = []
        for room in self.cfg["home"].get("rooms", []):
            devices = []
            for d in room.get("devices", []):
                on, level = states.get(d["id"], (self.assumed.get(d["id"]), None))
                override = self.home_override.get(d["id"])
                if override and now - override[1] < 120:
                    on = override[0]
                names = self.device_names(d)
                ready = getattr(self, "demo", False) or names["toggle"] in available or (names["on"] in available and names["off"] in available)
                devices.append({"id": d["id"], "name": d.get("name", ""), "icon": d.get("icon", "bulb"), "on": on, "level": level,
                                "ready": ready, "needs": None if ready else names["on"], "favorite": bool(d.get("favorite"))})
            rooms.append({"name": room.get("name", ""), "devices": devices})
        active = self.scene_active["id"] if now - self.scene_active["at"] < 3600 else None
        scenes = [{"id": s["id"], "name": s.get("name", ""), "icon": s.get("icon", "sparkle"), "active": s["id"] == active,
                   "ready": getattr(self, "demo", False) or self.scene_name(s) in available}
                  for s in self.cfg["home"].get("scenes", [])]
        return {"scenes": scenes, "rooms": rooms}

    def _deck(self, system: dict) -> list:
        pages = []
        for page in self.cfg["deck"].get("pages", []):
            keys = []
            for key in page.get("keys", [])[:18]:
                kind = key.get("action", {}).get("type")
                led = None
                if kind == "mic":
                    led = "alert" if system.get("mic") == 0 else None
                elif kind == "mute":
                    led = "alert" if system.get("muted") else None
                keys.append({"id": key["id"], "label": key.get("label", ""), "icon": key.get("icon", "bolt"), "led": led,
                             "accent": key.get("accent")})
            pages.append({"id": page["id"], "name": page.get("name", ""), "icon": page.get("icon", "grid"), "keys": keys})
        return pages

    def media(self) -> dict:
        """What the screen shows as playing, and the raw state of each player."""
        sp, yt = self.sources["spotify"].get(), self.sources["youtube"].get()
        shown = player.pick(sp, yt, self.last_source)
        if shown and shown.get("state") == "playing":
            self.last_source = shown["source"]
            entry = {"title": shown.get("title", ""), "artist": shown.get("artist", ""), "source": shown["source"],
                     "app": shown.get("app", ""), "artwork": shown.get("artwork", ""), "id": shown.get("id", "")}
            if entry["title"] and (not self.history or self.history[0]["title"] != entry["title"]):
                self.history.appendleft(dict(entry, at=int(time.time())))
        return {"shown": shown, "spotify": sp, "youtube": yt}

    def snapshot(self) -> dict:
        s = {name: src.get() for name, src in self.sources.items()}
        playing = self.media()
        system = dict(s["system"] or {})
        system["brightness"] = s["brightness"]
        vault_data = s["vault"] or {}
        projects = [{k: v for k, v in p.items() if k != "url"} for p in vault_data.get("projects", [])]
        for extra in self.cfg.get("extra_projects", [])[:6]:
            projects.append({
                "id": slug("extra", extra.get("name", "")),
                "name": str(extra.get("name", ""))[:40],
                "color": str(extra.get("color", "")),
                "status": "active",
                "progress": None,
                "subtitle": str(extra.get("subtitle", ""))[:80],
                "open": [str(x)[:80] for x in extra.get("open", [])][:6],
                "open_count": len(extra.get("open", [])),
                "badge": str(extra.get("badge", ""))[:8],
            })
        feed_list = s["feeds"] or []
        agenda = list(s["calendar"] or [])
        for feed in feed_list:
            agenda.extend(feed.get("events", []))
        now = datetime.now().astimezone()
        now_iso = now.isoformat()
        unique = {}
        for event in agenda:
            start, end = _when(event["start"]), _when(event["end"])
            if start and end and end >= now:
                unique[(start, event["title"])] = dict(event, _start=start)
        agenda = [{k: v for k, v in e.items() if k != "_start"} for e in sorted(unique.values(), key=lambda e: e["_start"])]
        running = s["apps"] or []
        dock = [{"name": name, "running": name in running} for name in self.cfg.get("dock", [])]
        errors = {name: src.error for name, src in self.sources.items() if src.error}
        return {
            "name": self.cfg.get("name", "Mac"),
            "time": now_iso,
            "weather": s["weather"] or None,
            "projects": projects,
            "vault": {"notes": vault_data.get("notes"), "inbox": vault_data.get("inbox")} if vault_data.get("notes") is not None else None,
            "repos": gitrepos.merge(s["repos"] or [], s["github"] or []),
            "agenda": agenda[:8],
            "reminders": (s["reminders"] or [])[:8],
            "media": playing["shown"],
            "players": {"spotify": bool(playing["spotify"]), "youtube": bool(playing["youtube"])},
            "history": [h for h in self.history if not playing["shown"] or h["title"] != playing["shown"].get("title")][:8],
            "system": system,
            "outputs": s["outputs"],
            "batteries": s["batteries"] or [],
            "apps": running[:12],
            "dock": dock,
            "home": self._home(),
            "deck": self._deck(system),
            "feeds": [f for f in feed_list if f["kind"] == "panel"],
            "power": {"restart": bool(self.cfg["power"].get("restart")), "shutdown": bool(self.cfg["power"].get("shutdown"))},
            "errors": errors,
        }
