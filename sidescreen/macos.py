"""Everything that talks to macOS. Each function degrades to None/[] off a Mac."""
from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Optional

from .util import IS_MAC, log, osascript, run, which

SEP = "\x1f"  # unit separator: safe delimiter for AppleScript output

# --- system -------------------------------------------------------------


def volume() -> dict:
    code, out = osascript("get volume settings")
    if code != 0:
        return {}
    values = dict(part.strip().split(":", 1) for part in out.split(",") if ":" in part)
    try:
        return {
            "volume": int(values.get("output volume", 0)),
            "muted": values.get("output muted", "false").strip() == "true",
            "mic": int(values.get("input volume", 0) or 0),
        }
    except ValueError:
        return {}


def system() -> dict:
    if not IS_MAC:
        return {}
    info: dict = {}
    code, out = run(["ps", "-A", "-o", "%cpu="])
    if code == 0:
        total = sum(float(x.replace(",", ".")) for x in out.split() if x)
        info["cpu"] = min(100, round(total / (os.cpu_count() or 1)))
    code, mem = run(["sysctl", "-n", "hw.memsize"])
    code2, vm = run(["vm_stat"])
    if code == 0 and code2 == 0:
        page = int(re.search(r"page size of (\d+)", vm).group(1)) if "page size of" in vm else 16384

        def pages(label: str) -> int:
            m = re.search(label + r":\s+(\d+)", vm)
            return int(m.group(1)) if m else 0

        used = (pages("Pages active") + pages("Pages wired down") + pages("Pages occupied by compressor")) * page
        info["mem_total"] = int(mem)
        info["mem_used"] = used
    data_volume = "/System/Volumes/Data" if os.path.isdir("/System/Volumes/Data") else "/"
    usage = shutil.disk_usage(data_volume)
    info["disk_free"] = usage.free
    info["disk_total"] = usage.total
    code, boot = run(["sysctl", "-n", "kern.boottime"])
    m = re.search(r"sec = (\d+)", boot)
    if m:
        info["uptime"] = int(time.time() - int(m.group(1)))
    info.update(volume())
    return info


def set_volume(level: int) -> bool:
    return osascript("on run argv\nset volume output volume (item 1 of argv as integer)\nend run", str(level))[0] == 0


def toggle_mute() -> bool:
    return osascript("set volume output muted not (output muted of (get volume settings))")[0] == 0


_mic_level = {"value": 70}


def toggle_mic() -> bool:
    current = volume().get("mic", 0)
    if current > 0:
        _mic_level["value"] = current
        target = 0
    else:
        target = _mic_level["value"] or 70
    return osascript("on run argv\nset volume input volume (item 1 of argv as integer)\nend run", str(target))[0] == 0


# --- brightness -----------------------------------------------------------

_brightness = {"value": None}


def brightness_method(cfg: dict) -> str:
    method = cfg.get("method", "auto")
    if method != "auto":
        return method
    if which("m1ddc"):
        return "m1ddc"
    if which("brightness"):
        return "brightness"
    return "keys"


def get_brightness(cfg: dict) -> Optional[int]:
    if brightness_method(cfg) == "m1ddc":
        code, out = run([which("m1ddc"), "get", "luminance"], timeout=3)
        if code == 0 and out.strip().isdigit():
            _brightness["value"] = int(out.strip())
    return _brightness["value"]


def set_brightness(cfg: dict, level: int) -> bool:
    method = brightness_method(cfg)
    ok = False
    if method == "m1ddc":
        ok = run([which("m1ddc"), "set", "luminance", str(level)], timeout=3)[0] == 0
    elif method == "brightness":
        ok = run([which("brightness"), f"{level / 100:.2f}"], timeout=3)[0] == 0
    elif method == "keys":
        # Apple displays: step with the brightness keys (16 steps from 0 to 100).
        before = _brightness["value"] if _brightness["value"] is not None else 50
        steps = round((level - before) / 6.25)
        key = 144 if steps > 0 else 145
        script = "on run argv\ntell application \"System Events\"\nrepeat (item 1 of argv as integer) times\nkey code (item 2 of argv as integer)\nend repeat\nend tell\nend run"
        ok = steps == 0 or osascript(script, str(abs(steps)), str(key))[0] == 0
    if ok:
        _brightness["value"] = level
    return ok


# --- power ----------------------------------------------------------------


def power(command: str) -> bool:
    if command == "display_off":
        return run(["pmset", "displaysleepnow"])[0] == 0
    if command == "sleep":
        return run(["pmset", "sleepnow"])[0] == 0
    if command == "lock":
        ok = osascript('tell application "System Events" to keystroke "q" using {control down, command down}')[0] == 0
        return ok or run(["pmset", "displaysleepnow"])[0] == 0
    if command == "restart":
        return osascript('tell application "System Events" to restart')[0] == 0
    if command == "shutdown":
        return osascript('tell application "System Events" to shut down')[0] == 0
    return False


def screenshot() -> bool:
    target = Path.home() / "Desktop" / time.strftime("Side Screen %Y-%m-%d at %H.%M.%S.png")
    return run(["screencapture", "-x", str(target)], timeout=10)[0] == 0


# --- media (Spotify) ------------------------------------------------------

SPOTIFY_STATE = """
if application "Spotify" is running then
  tell application "Spotify"
    set s to player state as string
    if s is "stopped" then return "stopped"
    set t to current track
    set d to character id 31
    return s & d & (name of t) & d & (artist of t) & d & (album of t) & d & (artwork url of t) & d & (player position as string) & d & ((duration of t) as string)
  end tell
end if
return "off"
"""


def _number(value: str) -> float:
    try:
        return float(value.replace(",", "."))
    except ValueError:
        return 0.0


def media() -> Optional[dict]:
    code, out = osascript(SPOTIFY_STATE, timeout=3)
    if code != 0 or out in ("", "off"):
        return None
    if out == "stopped":
        return {"app": "Spotify", "state": "stopped"}
    parts = out.split(SEP)
    if len(parts) < 7:
        return None
    artwork = parts[4] if parts[4].startswith("https://") else ""
    return {
        "app": "Spotify",
        "state": parts[0],
        "title": parts[1][:120],
        "artist": parts[2][:120],
        "album": parts[3][:120],
        "artwork": artwork,
        "position": round(_number(parts[5])),
        "duration": round(_number(parts[6]) / 1000),
    }


def media_command(command: str) -> bool:
    verbs = {"playpause": "playpause", "next": "next track", "previous": "previous track"}
    if command not in verbs:
        return False
    return osascript(f'tell application "Spotify" to {verbs[command]}')[0] == 0


# --- sound output -----------------------------------------------------------


def outputs() -> Optional[dict]:
    tool = which("SwitchAudioSource")
    if not tool:
        return None
    code, out = run([tool, "-a", "-t", "output"])
    code2, current = run([tool, "-c", "-t", "output"])
    if code != 0:
        return None
    return {"devices": [d for d in out.splitlines() if d][:6], "current": current}


def set_output(name: str) -> bool:
    tool = which("SwitchAudioSource")
    available = (outputs() or {}).get("devices", [])
    return bool(tool) and name in available and run([tool, "-t", "output", "-s", name])[0] == 0


# --- apps -------------------------------------------------------------------

APP_DIRS = ("/Applications", "/System/Applications", "/System/Applications/Utilities", str(Path.home() / "Applications"))


def running_apps() -> list:
    code, out = run(["lsappinfo", "visibleProcessList"], timeout=3)
    names = re.findall(r'"([^"]+)"', out) if code == 0 else []
    if not names:
        code, out = osascript('tell application "System Events" to get name of every application process whose background only is false')
        names = [n.strip() for n in out.split(",")] if code == 0 else []
    seen = []
    for name in names:
        name = name.replace("_", " ") if name.endswith(".app") else name
        if name and name not in seen:
            seen.append(name)
    return seen


def app_path(name: str) -> Optional[Path]:
    for folder in APP_DIRS:
        candidate = Path(folder) / f"{name}.app"
        if candidate.exists():
            return candidate
    return None


def open_app(name: str) -> bool:
    return run(["open", "-a", name])[0] == 0


def quit_app(name: str) -> bool:
    return osascript("on run argv\ntell application (item 1 of argv) to quit\nend run", name)[0] == 0


def open_url(url: str, browser: str = "") -> bool:
    args = ["open", "-a", browser, url] if browser else ["open", url]
    return run(args)[0] == 0


def app_icon(name: str, cache_dir: Path) -> Optional[Path]:
    safe = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()
    target = cache_dir / f"{safe}.png"
    if target.exists():
        return target
    path = app_path(name)
    if not path:
        return None
    try:
        with open(path / "Contents" / "Info.plist", "rb") as fh:
            info = plistlib.load(fh)
    except (OSError, plistlib.InvalidFileException):
        return None
    icon = info.get("CFBundleIconFile")
    if not icon:
        return None
    icns = path / "Contents" / "Resources" / (icon if icon.endswith(".icns") else icon + ".icns")
    if not icns.exists():
        return None
    cache_dir.mkdir(parents=True, exist_ok=True)
    code, _ = run(["sips", "-s", "format", "png", "-Z", "128", str(icns), "--out", str(target)], timeout=10)
    return target if code == 0 and target.exists() else None


# --- batteries ----------------------------------------------------------------


def _kind(name: str) -> str:
    low = name.lower()
    for key, kind in (("trackpad", "trackpad"), ("keyboard", "keyboard"), ("mouse", "mouse"),
                      ("airpods", "earbuds"), ("beats", "earbuds"), ("iphone", "phone"), ("ipad", "tablet")):
        if key in low:
            return kind
    return "device"


def batteries() -> list:
    if not IS_MAC:
        return []
    found: list = []
    # Magic Keyboard / Trackpad / Mouse
    code, out = run(["ioreg", "-r", "-l", "-k", "BatteryPercent"], timeout=4)
    if code == 0:
        for block in out.split("+-o ")[1:]:
            name = re.search(r'"Product" = "([^"]+)"', block)
            level = re.search(r'"BatteryPercent" = (\d+)', block)
            if name and level:
                found.append({"name": name.group(1), "kind": _kind(name.group(1)), "level": int(level.group(1))})
    # AirPods and other Bluetooth audio
    code, out = run(["system_profiler", "SPBluetoothDataType", "-json"], timeout=8)
    if code == 0:
        try:
            data = json.loads(out).get("SPBluetoothDataType", [{}])[0]
            for entry in data.get("device_connected", []) or []:
                for name, props in entry.items():
                    levels = [props.get(k) for k in ("device_batteryLevelLeft", "device_batteryLevelRight", "device_batteryLevelMain")]
                    nums = [int(v.rstrip("%")) for v in levels if isinstance(v, str) and v.rstrip("%").isdigit()]
                    if nums and not any(b["name"] == name for b in found):
                        found.append({"name": name, "kind": _kind(name), "level": min(nums)})
        except (ValueError, IndexError, AttributeError):
            pass
    # iPhone / iPad paired with this Mac (needs libimobiledevice)
    idevice_id, ideviceinfo = which("idevice_id"), which("ideviceinfo")
    if idevice_id and ideviceinfo:
        for flag in ("-l", "-n"):
            code, out = run([idevice_id, flag], timeout=5)
            for udid in out.split() if code == 0 else []:
                net = ["-n"] if flag == "-n" else []
                _, name = run([ideviceinfo, *net, "-u", udid, "-k", "DeviceName"], timeout=5)
                _, level = run([ideviceinfo, *net, "-u", udid, "-q", "com.apple.mobile.battery", "-k", "BatteryCurrentCapacity"], timeout=5)
                if name and level.isdigit() and not any(b["name"] == name for b in found):
                    found.append({"name": name, "kind": _kind(name) if _kind(name) != "device" else "phone", "level": int(level)})
    return found[:8]


# --- reminders -------------------------------------------------------------------

REMINDERS = """
on run argv
  set d to character id 31
  set out to ""
  tell application "Reminders"
    set wanted to argv
    repeat with l in lists
      if (count of wanted) is 0 or wanted contains (name of l as string) then
        repeat with r in (reminders of l whose completed is false)
          set dd to due date of r
          if dd is missing value then
            set delta to ""
          else
            set delta to ((dd - (current date)) as integer) as string
          end if
          set out to out & (name of r) & d & delta & d & (name of l) & linefeed
        end repeat
      end if
    end repeat
  end tell
  return out
end run
"""


def reminders(lists: list) -> list:
    code, out = osascript(REMINDERS, *[str(x) for x in lists], timeout=20)
    if code != 0:
        return []
    now = time.time()
    items = []
    for line in out.splitlines():
        parts = line.split(SEP)
        if len(parts) != 3 or not parts[0].strip():
            continue
        due = None
        if parts[1].lstrip("-").isdigit():
            due = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now + int(parts[1])))
        items.append({"title": parts[0].strip()[:120], "due": due, "list": parts[2][:60]})
    items.sort(key=lambda r: (r["due"] is None, r["due"] or ""))
    return items[:30]


# --- Shortcuts (HomeKit and anything else) ----------------------------------------


def run_shortcut(name: str, timeout: float = 30) -> tuple:
    return run(["shortcuts", "run", name], timeout=timeout)


def list_shortcuts() -> list:
    code, out = run(["shortcuts", "list"], timeout=10)
    return [line.strip() for line in out.splitlines() if line.strip()] if code == 0 else []


def read_state(output: str) -> tuple:
    """Turn a state shortcut's output into (on, level)."""
    text = output.strip().lower()
    if not text:
        return None, None
    if text in ("on", "true", "yes", "open"):
        return True, None
    if text in ("off", "false", "no", "closed"):
        return False, None
    try:
        value = float(text.replace(",", ".").rstrip("%"))
    except ValueError:
        return None, None
    if value <= 1:
        return value > 0, None
    return value > 0, int(min(value, 100))


def obsidian_new_note(vault_name: str, folder: str) -> bool:
    from urllib.parse import quote

    name = time.strftime("Quick note %Y-%m-%d %H.%M")
    path = f"{folder}/{name}" if folder else name
    return run(["open", f"obsidian://new?vault={quote(vault_name)}&file={quote(path)}"])[0] == 0


def python_app() -> str:
    """The app macOS shows in Privacy & Security for this Python."""
    app = Path(sys.base_prefix) / "Resources" / "Python.app"
    return str(app if app.exists() else Path(sys.executable).resolve())


def blocked_folders(cfg: dict) -> list:
    """Configured folders that exist but macOS won't let this process read."""
    blocked = []
    for raw in [cfg.get("vault", {}).get("path", "")] + list(cfg.get("repos", {}).get("scan", [])):
        if not raw:
            continue
        try:
            os.listdir(os.path.expanduser(raw))
        except PermissionError:
            blocked.append(raw)
        except OSError:
            pass  # missing folders are fine
    return blocked


def warm_up(cfg: dict) -> None:
    """Touch each protected thing once so macOS asks for permission while someone is at the Mac."""
    if not IS_MAC:
        return
    osascript('tell application "System Events" to get name of first application process', timeout=30)
    media()
    if cfg.get("reminders", {}).get("enabled"):
        osascript('tell application "Reminders" to count lists', timeout=30)
    blocked = blocked_folders(cfg)
    if blocked:
        log.warning("macOS blocks reading %s. Give Full Disk Access to %s, then run ./side restart",
                    ", ".join(blocked), python_app())
    list_shortcuts()
