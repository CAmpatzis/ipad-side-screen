"""Everything the screen can make the Mac do.

The screen only sends ids and numbers. Commands, shortcut names, apps and
URLs come from config.json on the Mac, so a request can never run anything
that isn't already listed there.
"""
from __future__ import annotations

import time

from . import macos, player
from .state import State

POWER = {"lock", "sleep", "display_off", "restart", "shutdown"}
MEDIA = player.COMMANDS


class ActionError(Exception):
    pass


def _level(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ActionError("level must be a number")
    return max(0, min(100, int(round(value))))


def _str(payload: dict, key: str, limit: int = 80) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value or len(value) > limit:
        raise ActionError(f"{key} missing")
    return value


def run_action(state: State, action: dict, payload: dict = None) -> bool:
    """Run a configured action (from a deck key, scene or device)."""
    cfg = state.cfg
    kind = action.get("type")
    if kind == "app":
        return macos.open_app(action.get("name", ""))
    if kind == "link":
        link = next((l for l in cfg.get("links", []) if l["id"] == action.get("id")), None)
        return bool(link) and macos.open_url(link["url"], link.get("browser", cfg.get("browser", "")))
    if kind == "url":
        return macos.open_url(action.get("url", ""), action.get("browser", cfg.get("browser", "")))
    if kind == "shortcut":
        return macos.run_shortcut(action.get("name", ""))[0] == 0
    if kind == "media" and action.get("command") in MEDIA:
        return media(state, action["command"], action.get("value", 0), action.get("source"))
    if kind == "power":
        return power(state, action.get("command", ""))
    if kind == "mute":
        state.sources["system"].invalidate()
        return macos.toggle_mute()
    if kind == "mic":
        state.sources["system"].invalidate()
        return macos.toggle_mic()
    if kind == "screenshot":
        return macos.screenshot()
    if kind == "note":
        v = cfg["vault"]
        return macos.obsidian_new_note(v.get("name") or "", v.get("inbox_folder", ""))
    if kind == "scene":
        scene = state.scene(action.get("id", ""))
        return bool(scene) and activate_scene(state, scene)
    if kind == "device":
        return handle(state, {"type": "device", "id": action.get("id", "")})
    raise ActionError("unknown action")


def media(state: State, command: str, value: int = 0, source=None) -> bool:
    """Send a play/pause/seek/volume command to Spotify or the YouTube tab, whichever is showing."""
    playing = state.media()
    if source is None:
        source = (playing["shown"] or {}).get("source", "spotify")
    if source == "youtube":
        ok = player.youtube_command(state.cfg.get("browser", ""), playing["youtube"], command, int(value))
        if not ok and playing["youtube"] and not playing["youtube"].get("controls"):
            raise ActionError("Turn on Allow JavaScript from Apple Events in your browser")
        state.sources["youtube"].invalidate()
        return ok
    ok = player.spotify_command(command, int(value))
    state.sources["spotify"].invalidate()
    return ok


def power(state: State, command: str) -> bool:
    if command not in POWER:
        raise ActionError("unknown power command")
    if command in ("restart", "shutdown") and not state.cfg["power"].get(command):
        raise ActionError(f"{command} is turned off in config.json")
    return macos.power(command)


def activate_scene(state: State, scene: dict) -> bool:
    name = state.scene_name(scene)
    if name not in state.shortcut_set():
        raise ActionError(f"Create the shortcut “{name}” first")
    ok = macos.run_shortcut(name)[0] == 0
    if ok:
        state.scene_active.update(id=scene["id"], at=time.time())
        state.sources["home"].invalidate()
    return ok


def handle(state: State, payload: dict) -> bool:
    if not isinstance(payload, dict):
        raise ActionError("bad request")
    if getattr(state, "demo", False):
        return state.demo_action(payload)
    kind = payload.get("type")
    cfg = state.cfg

    if kind == "volume":
        state.sources["system"].invalidate()
        return macos.set_volume(_level(payload.get("value")))
    if kind == "brightness":
        state.sources["brightness"].invalidate()
        return macos.set_brightness(cfg["brightness"], _level(payload.get("value")))
    if kind in ("mute", "mic", "screenshot", "note"):
        return run_action(state, {"type": kind})
    if kind == "media":
        command = payload.get("command")
        if command not in MEDIA:
            raise ActionError("unknown media command")
        value = payload.get("value", 0)
        if command in player.LIMITS:
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise ActionError("value must be a number")
            low, high = player.LIMITS[command]
            value = int(max(low, min(high, value)))
        source = payload.get("source")
        if source not in (None, "spotify", "youtube"):
            raise ActionError("unknown player")
        return media(state, command, value, source)
    if kind == "power":
        return power(state, _str(payload, "command", 20))
    if kind == "output":
        state.sources["outputs"].invalidate()
        return macos.set_output(_str(payload, "name"))
    if kind == "app":
        name = _str(payload, "name")
        if name not in state.allowed_apps():
            raise ActionError("app not allowed")
        if payload.get("command") == "quit":
            state.sources["apps"].invalidate()
            return macos.quit_app(name)
        return macos.open_app(name)
    if kind == "project":
        url = state.project_url(_str(payload, "id", 120))
        if not url:
            raise ActionError("unknown project")
        return macos.open_url(url)
    if kind == "key":
        key = state.key(_str(payload, "id"))
        if not key:
            raise ActionError("unknown key")
        return run_action(state, key.get("action", {}))
    if kind == "scene":
        scene = state.scene(_str(payload, "id"))
        if not scene:
            raise ActionError("unknown scene")
        return activate_scene(state, scene)
    if kind == "device":
        device = state.device(_str(payload, "id"))
        if not device:
            raise ActionError("unknown device")
        want = payload.get("on")
        if not isinstance(want, bool):
            want = not state.assumed.get(device["id"], False)
        names = state.device_names(device)
        available = state.shortcut_set()
        if isinstance(want, bool) and names["on"] in available and names["off"] in available:
            name = names["on"] if want else names["off"]
        elif names["toggle"] in available:
            name, want = names["toggle"], None
        else:
            raise ActionError(f"Create the shortcut “{names['on']}” first")
        ok = macos.run_shortcut(name, timeout=20)[0] == 0
        if ok:
            state.set_device(device["id"], want)
        return ok
    raise ActionError("unknown action")
