"""Made-up data for trying the screen without a Mac (and for screenshots)."""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from .state import State


def _iso(days: float = 0, hour: int = 9) -> str:
    base = datetime.now().astimezone().replace(hour=hour, minute=0, second=0, microsecond=0)
    return (base + timedelta(days=days)).isoformat()


class DemoState(State):
    demo = True

    def __init__(self, cfg: dict, data_dir):
        cfg = dict(cfg)
        cfg["dock"] = ["Safari", "Notes", "Music", "Messages", "Calendar", "Terminal"]
        cfg["home"] = {
            "scenes": [
                {"name": "Morning", "icon": "sun"},
                {"name": "Focus", "icon": "focus"},
                {"name": "Movie", "icon": "film"},
                {"name": "Night", "icon": "moon"},
            ],
            "rooms": [
                {"name": "Living room", "devices": [
                    {"name": "Ceiling", "icon": "bulb"}, {"name": "Floor lamp", "icon": "lamp"},
                    {"name": "LED strip", "icon": "strip"}, {"name": "TV", "icon": "tv"}]},
                {"name": "Bedroom", "devices": [
                    {"name": "Bed lamp", "icon": "lamp"}, {"name": "Ceiling", "icon": "bulb"},
                    {"name": "Blinds", "icon": "blinds"}, {"name": "Heater", "icon": "thermo"}]},
                {"name": "Desk", "devices": [
                    {"name": "Desk lamp", "icon": "lamp"}, {"name": "Light bar", "icon": "strip"},
                    {"name": "Speaker", "icon": "speaker"}, {"name": "Fan", "icon": "fan"}]},
            ],
        }
        cfg["deck"] = {"pages": [
            {"name": "Work", "icon": "briefcase", "keys": [
                {"label": "Browser", "icon": "globe"}, {"label": "Notes", "icon": "gem"}, {"label": "Assistant", "icon": "sparkle"},
                {"label": "Code", "icon": "branch"}, {"label": "Chat", "icon": "chat"}, {"label": "Video", "icon": "video"},
                {"label": "", "icon": "prev"}, {"label": "Music", "icon": "play", "accent": "green"}, {"label": "", "icon": "next"},
                {"label": "", "icon": "mute"}, {"label": "Mic", "icon": "mic-off", "action": {"type": "mic"}}, {"label": "", "icon": "screenshot"},
                {"label": "New note", "icon": "note"}, {"label": "Focus", "icon": "focus"}, {"label": "Night", "icon": "moon", "accent": "on"},
                {"label": "Lock", "icon": "lock"}, {"label": "Daily start", "icon": "bolt"}, {"label": "Timer", "icon": "clock"}]},
            {"name": "Stream", "icon": "broadcast", "keys": []},
            {"name": "Night", "icon": "moon", "keys": []},
        ]}
        super().__init__(cfg, data_dir)
        self.vol, self.bright, self.muted, self.mic = 45, 70, False, 0
        self.playing = False
        self.assumed.update({"living-room-ceiling": True, "living-room-floor-lamp": True, "bedroom-heater": True})
        self.scene_active.update(id="scene-night", at=time.time())

    def snapshot(self) -> dict:
        snap = super().snapshot()
        snap.update({
            "name": "Mac mini",
            "weather": {"temp": 4, "feels": 1, "icon": "cloud", "label": "Cloudy", "high": 6, "low": 1, "rain": 40,
                        "sunrise": "08:31", "sunset": "16:29", "hours": [
                {"hour": "11", "temp": 4, "icon": "cloud", "rain": 10}, {"hour": "13", "temp": 5, "icon": "cloud-sun", "rain": 10},
                {"hour": "15", "temp": 6, "icon": "cloud-sun", "rain": 20}, {"hour": "17", "temp": 4, "icon": "rain", "rain": 60},
                {"hour": "19", "temp": 3, "icon": "rain", "rain": 50}, {"hour": "21", "temp": 2, "icon": "moon", "rain": 10}],
                        "days": [{"day": "Today", "icon": "cloud", "high": 6, "low": 1, "rain": 40},
                                 {"day": "Mon", "icon": "rain", "high": 7, "low": 3, "rain": 80},
                                 {"day": "Tue", "icon": "cloud-sun", "high": 8, "low": 2, "rain": 20},
                                 {"day": "Wed", "icon": "sun", "high": 9, "low": 1, "rain": 0},
                                 {"day": "Thu", "icon": "snow", "high": 2, "low": -3, "rain": 60},
                                 {"day": "Fri", "icon": "cloud", "high": 4, "low": 0, "rain": 30}]},
            "projects": [
                {"id": "garden", "name": "Garden studio", "color": "#9b6af0", "status": "active", "progress": 40, "subtitle": "Build season",
                 "open": ["Order timber", "Pick roof felt", "Book electrician", "Sketch shelves"], "open_count": 6, "notes": 18},
                {"id": "podcast", "name": "Podcast S2", "color": "#f07aa3", "status": "active", "progress": None, "subtitle": "Recording",
                 "open": ["Guest list", "New intro music", "Edit episode 3"], "open_count": 5, "notes": 22},
                {"id": "trip", "name": "Lisbon trip", "color": "#f0b45e", "status": "active", "progress": None, "subtitle": "In 21 days",
                 "open": ["Book hotel", "Pack list"], "open_count": 2, "notes": 6, "badge": "21d"},
                {"id": "thesis", "name": "Thesis", "color": "#5fa8f0", "status": "active", "progress": 70, "subtitle": "Chapter 4",
                 "open": ["Results figures", "Send draft"], "open_count": 2, "notes": 41},
                {"id": "portfolio", "name": "Portfolio site", "color": "#6fd3a8", "status": "active", "progress": None, "subtitle": "Redesign",
                 "open": ["Case study photos"], "open_count": 1, "notes": 9},
                {"id": "running", "name": "Half marathon", "color": "#d9d9e3", "status": "active", "progress": 55, "subtitle": "Week 7 of 12",
                 "open": [], "open_count": 0, "notes": 4},
            ],
            "vault": {"notes": 214, "inbox": 3},
            "repos": [
                {"name": "garden-planner", "branch": "main", "last_commit": int(time.time() - 3600 * 5), "subject": "Add watering log", "changes": 2,
                 "github": True, "stars": 4, "issues": 1, "language": "Python"},
                {"name": "dotfiles", "branch": "main", "last_commit": int(time.time() - 86400 * 3), "subject": "Tidy zsh", "changes": 0},
                {"name": "thesis-models", "branch": "dev", "last_commit": int(time.time() - 86400 * 12), "subject": "Tune solver", "changes": 0},
                {"name": "site", "branch": "main", "last_commit": int(time.time() - 86400 * 30), "subject": "New fonts", "changes": 0},
            ],
            "agenda": [
                {"title": "Dentist", "start": _iso(0, 15), "end": _iso(0, 16), "all_day": False},
                {"title": "Board game night", "start": _iso(1, 19), "end": _iso(1, 23), "all_day": False},
            ],
            "media": {"source": "youtube", "app": "YouTube", "state": "playing" if self.playing else "paused",
                      "title": "Night Drive (live session)", "artist": "Sample Artist", "artwork": "", "id": "",
                      "position": 84, "duration": 221, "volume": 70, "controls": True, "js": True, "next": [
                          {"title": "Coastline", "by": "Sample Artist", "id": ""},
                          {"title": "Slow Morning", "by": "Another Band", "id": ""},
                          {"title": "Paper Planes (acoustic)", "by": "The Examples", "id": ""},
                          {"title": "City Lights", "by": "Demo Trio", "id": ""},
                          {"title": "Afterglow", "by": "Placeholder", "id": ""}]},
            "players": {"spotify": True, "youtube": True},
            "history": [{"title": "Low Tide", "artist": "Sample Artist", "source": "spotify", "app": "Spotify", "artwork": "", "id": "", "at": int(time.time() - 600)},
                        {"title": "Northern Roads", "artist": "The Examples", "source": "spotify", "app": "Spotify", "artwork": "", "id": "", "at": int(time.time() - 900)},
                        {"title": "Desk Session 04", "artist": "Demo Trio", "source": "youtube", "app": "YouTube", "artwork": "", "id": "", "at": int(time.time() - 2400)}],
            "system": {"cpu": 12, "mem_used": 9.8e9, "mem_total": 16e9, "disk_free": 212e9, "disk_total": 494e9, "uptime": 3 * 86400,
                       "volume": self.vol, "muted": self.muted, "mic": self.mic, "brightness": self.bright},
            "outputs": {"devices": ["Mac mini Speakers", "AirPods Pro", "Living Room"], "current": "Mac mini Speakers"},
            "batteries": [
                {"name": "iPhone", "kind": "phone", "level": 82}, {"name": "AirPods Pro", "kind": "earbuds", "level": 64},
                {"name": "Magic Trackpad", "kind": "trackpad", "level": 18}, {"name": "iPad", "kind": "tablet", "level": 93}],
            "apps": ["Safari", "Notes", "Music", "Messages", "Terminal", "Finder"],
            "feeds": [{
                "id": "assistant", "title": "Assistant", "kind": "panel", "updated": _iso(), "stale": False,
                "status": {"label": "Nothing to approve", "state": "ok"},
                "metric": {"label": "this week", "value": 62, "max": 100, "unit": "%"},
                "items": [{"label": "Morning digest", "value": "07:00", "state": "ok"},
                          {"label": "Inbox tidy", "value": "Mon", "state": "ok"},
                          {"label": "Price watch", "value": "", "state": "wait"}],
                "people": [{"name": "Ada", "state": "ok"}, {"name": "Ben", "state": "off"}, {"name": "Cleo", "state": "off"},
                           {"name": "Dev", "state": "off"}, {"name": "Eli", "state": "off"}, {"name": "Fay", "state": "off"}],
            }],
            "errors": {},
        })
        snap["dock"] = [{"name": n, "running": n in snap["apps"]} for n in self.cfg["dock"]]
        return snap

    def demo_action(self, payload: dict) -> bool:
        kind = payload.get("type")
        if kind == "volume":
            self.vol = int(payload.get("value", self.vol))
        elif kind == "brightness":
            self.bright = int(payload.get("value", self.bright))
        elif kind == "mute":
            self.muted = not self.muted
        elif kind == "mic":
            self.mic = 0 if self.mic else 70
        elif kind == "media":
            self.playing = not self.playing if payload.get("command") == "playpause" else self.playing
        elif kind == "device":
            self.set_device(str(payload.get("id")), payload.get("on") if isinstance(payload.get("on"), bool) else None)
        elif kind == "scene":
            self.scene_active.update(id=str(payload.get("id")), at=time.time())
        return True
