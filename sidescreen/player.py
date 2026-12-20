"""What's playing: Spotify through AppleScript, YouTube and YouTube Music through the browser.

YouTube needs one browser setting: View → Developer → Allow JavaScript from Apple Events.
Without it the screen still shows the video's title, but can't control it.
The JavaScript sent to the browser is fixed text in this file; only whole numbers are filled in.
"""
from __future__ import annotations

import json
import re
from typing import Optional

import logging

from .macos import SEP, _number
from .util import last_error, osascript

log = logging.getLogger("sidescreen")
_status = {"text": ""}


def _report(text: str) -> None:
    """Log what the YouTube link is doing, once per change."""
    if text != _status["text"]:
        _status["text"] = text
        log.info("youtube: %s", text)

BROWSERS = {"Brave Browser", "Google Chrome", "Microsoft Edge", "Chromium", "Vivaldi"}
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
TAB_END = "\x1e"

# --- Spotify ------------------------------------------------------------------

SPOTIFY_STATE = """
if application "Spotify" is running then
  tell application "Spotify"
    set s to player state as string
    if s is "stopped" then return "stopped"
    set t to current track
    set d to character id 31
    return s & d & (name of t) & d & (artist of t) & d & (album of t) & d & (artwork url of t) & d & (player position as string) & d & ((duration of t) as string) & d & (sound volume as string) & d & (shuffling as string) & d & (repeating as string)
  end tell
end if
return "off"
"""


def spotify() -> Optional[dict]:
    code, out = osascript(SPOTIFY_STATE, timeout=3)
    if code != 0 or out in ("", "off"):
        return None
    if out == "stopped":
        return {"source": "spotify", "app": "Spotify", "state": "stopped"}
    parts = out.split(SEP)
    if len(parts) < 10:
        return None
    return {
        "source": "spotify",
        "app": "Spotify",
        "state": parts[0],
        "title": parts[1][:120],
        "artist": parts[2][:120],
        "album": parts[3][:120],
        "artwork": parts[4] if parts[4].startswith("https://") else "",
        "position": round(_number(parts[5])),
        "duration": round(_number(parts[6]) / 1000),
        "volume": round(_number(parts[7])),
        "shuffle": parts[8] == "true",
        "repeat": parts[9] == "true",
        "controls": True,
    }


def spotify_command(command: str, value: int = 0) -> bool:
    verbs = {
        "playpause": "playpause",
        "play": "play",
        "pause": "pause",
        "next": "next track",
        "previous": "previous track",
        "seek": f"set player position to (player position + {int(value)})",
        "seekto": f"set player position to {int(value)}",
        "volume": f"set sound volume to {int(value)}",
        "shuffle": "set shuffling to not shuffling",
        "repeat": "set repeating to not repeating",
    }
    if command not in verbs:
        return False
    return osascript(f'if application "Spotify" is running then tell application "Spotify" to {verbs[command]}')[0] == 0


# --- YouTube in the browser -------------------------------------------------------

# Runs in each YouTube tab. The browser runs it apart from the page's own scripts, so it can't
# use YouTube's player API; it reads the <video> element and the page instead, and clicks
# YouTube's own buttons where that keeps the page in step.
STATE_JS = r"""(() => {
  const v = document.querySelector('#movie_player video, ytmusic-player video, video');
  if (!v) return '';
  const music = location.hostname === 'music.youtube.com';
  const txt = (el) => ((el && el.textContent) || '').trim().replace(/\s+/g, ' ').slice(0, 120);
  const vid = (href) => { try { return new URL(href, location.href).searchParams.get('v') || ''; } catch (e) { return ''; } };
  let title = '', by = '', next = [];
  if (music) {
    title = txt(document.querySelector('ytmusic-player-bar .title'));
    by = txt(document.querySelector('ytmusic-player-bar .byline')).split(' • ')[0];
    const q = [...document.querySelectorAll('ytmusic-player-queue-item')];
    const cur = q.findIndex((i) => i.hasAttribute('selected'));
    next = q.slice(cur + 1, cur + 9).map((i) => ({ title: txt(i.querySelector('.song-title')), by: txt(i.querySelector('.byline')), id: '' }));
  } else {
    title = txt(document.querySelector('ytd-watch-metadata h1, #title h1, h1.title'));
    by = txt(document.querySelector('ytd-watch-metadata ytd-channel-name a, #owner ytd-channel-name a, ytd-video-owner-renderer ytd-channel-name'));
    const pl = [...document.querySelectorAll('ytd-playlist-panel-video-renderer')];
    const cur = pl.findIndex((i) => i.hasAttribute('selected'));
    if (cur >= 0) next = pl.slice(cur + 1, cur + 9).map((i) => { const a = i.querySelector('a[href*="watch?v="]'); return { title: txt(i.querySelector('#video-title')), by: txt(i.querySelector('#byline')), id: a ? vid(a.href) : '' }; });
    if (!next.length) next = [...document.querySelectorAll('#related ytd-compact-video-renderer, #related yt-lockup-view-model, ytd-watch-next-secondary-results-renderer yt-lockup-view-model')].slice(0, 8).map((i) => {
      const a = i.querySelector('a[href*="watch?v="]');
      const h = i.querySelector('#video-title, h3');
      return { title: txt(h) || (h && h.getAttribute('title')) || (a && a.title) || '', by: txt(i.querySelector('ytd-channel-name #text, ytd-channel-name, .yt-content-metadata-view-model__metadata-text, [class*="metadata-text"]')), id: a ? vid(a.href) : '' };
    });
  }
  const d = isFinite(v.duration) ? v.duration : 0;
  return JSON.stringify({ state: v.paused || v.ended ? 'paused' : 'playing', title: title, by: by, id: vid(location.href), t: v.currentTime, d: d,
    vol: Math.round(v.volume * 100), muted: v.muted, music: music, ad: !!document.querySelector('.ad-showing'), next: next.filter((n) => n.title) });
})()"""

_V = "const v = document.querySelector('#movie_player video, ytmusic-player video, video'); if (!v) return 'no';"
_BTN = ("const btn = (sel) => { const b = document.querySelector(sel); if (b && b.offsetParent) { b.click(); return true; } return false; };")
COMMAND_JS = {
    "playpause": _V + _BTN + " if (!btn('.ytp-play-button, ytmusic-player-bar #play-pause-button')) { v.paused ? v.play() : v.pause(); } return 'ok';",
    "play": _V + " if (v.paused) v.play(); return 'ok';",
    "pause": _V + " if (!v.paused) v.pause(); return 'ok';",
    "next": _V + _BTN + " return btn('.ytp-next-button, ytmusic-player-bar .next-button') ? 'ok' : 'no';",
    "previous": _V + _BTN + " if (v.currentTime > 5) { v.currentTime = 0; return 'ok'; }"
                            " return btn('.ytp-prev-button, ytmusic-player-bar .previous-button') ? 'ok' : (v.currentTime = 0, 'ok');",
    "seek": _V + " v.currentTime = Math.max(0, v.currentTime + {n}); return 'ok';",
    "seekto": _V + " v.currentTime = {n}; return 'ok';",
    "volume": _V + " v.muted = false; v.volume = {n} / 100; return 'ok';",
    "pick": _V + " const n = {n}; const music = location.hostname === 'music.youtube.com';"
                 " let list = [...document.querySelectorAll(music ? 'ytmusic-player-queue-item' : 'ytd-playlist-panel-video-renderer')];"
                 " let cur = list.findIndex((i) => i.hasAttribute('selected'));"
                 " if (!music && cur < 0) { list = [...document.querySelectorAll('#related ytd-compact-video-renderer, #related yt-lockup-view-model, ytd-watch-next-secondary-results-renderer yt-lockup-view-model')]; cur = -1; }"
                 " const el = list[cur + 1 + n]; if (!el) return 'no';"
                 " const a = el.querySelector('a[href*=\"watch?v=\"]');"
                 " if (!music && a) a.click(); else (el.querySelector('ytmusic-play-button-renderer') || el).click(); return 'ok';",
}

STATE_SCRIPT = """
on run argv
  set js to item 1 of argv
  set d to character id 31
  set e to character id 30
  if application "{app}" is not running then return "off"
  set out to ""
  tell application "{app}"
    repeat with w in windows
      repeat with t in tabs of w
        set u to URL of t
        if u contains "youtube.com/watch" or u starts with "https://music.youtube.com/" then
          set r to "!"
          try
            set r to execute t javascript js
          end try
          if r is missing value then set r to ""
          set out to out & (id of w as string) & d & (id of t as string) & d & u & d & (title of t) & d & r & e
        end if
      end repeat
    end repeat
  end tell
  return out
end run
"""

COMMAND_SCRIPT = """
on run argv
  set js to item 1 of argv
  set wid to (item 2 of argv) as integer
  set tid to (item 3 of argv) as integer
  if application "{app}" is not running then return "off"
  tell application "{app}"
    set t to (first tab of (first window whose id is wid) whose id is tid)
    set r to execute t javascript js
  end tell
  if r is missing value then return ""
  return r
end run
"""


def _app(browser: str) -> Optional[str]:
    return browser if browser in BROWSERS else None


def parse_tabs(out: str) -> list:
    tabs = []
    for chunk in out.split(TAB_END):
        parts = chunk.strip("\n").split(SEP)
        if len(parts) < 5:
            continue
        wid, tid, url, title, raw = parts[0], parts[1], parts[2], parts[3], SEP.join(parts[4:])
        if not (wid.isdigit() and tid.isdigit()):
            continue
        tab = {"window": int(wid), "tab": int(tid), "url": url[:300], "tab_title": title[:160], "js": raw != "!"}
        if raw and raw != "!":
            try:
                tab["player"] = json.loads(raw)
            except ValueError:
                pass
        tabs.append(tab)
    return tabs


def _clean_title(title: str) -> str:
    return re.sub(r"^\(\d+\)\s*", "", re.sub(r"\s*-\s*YouTube( Music)?$", "", title)).strip()


def from_tab(tab: dict) -> dict:
    """Turn one browser tab into the screen's media shape."""
    music = tab["url"].startswith("https://music.youtube.com/")
    p = tab.get("player")
    base = {"source": "youtube", "app": "YouTube Music" if music else "YouTube", "music": music,
            "window": tab["window"], "tab": tab["tab"]}
    if not p:
        return dict(base, state="unknown", title=_clean_title(tab["tab_title"]), artist="", controls=False,
                    js=tab["js"], next=[])
    vid = str(p.get("id", ""))
    vid = vid if VIDEO_ID.match(vid) else ""
    next_items = []
    for item in (p.get("next") or [])[:8]:
        if not isinstance(item, dict) or not item.get("title"):
            continue
        nid = str(item.get("id", ""))
        next_items.append({"title": str(item["title"])[:120], "by": str(item.get("by", ""))[:80],
                           "id": nid if VIDEO_ID.match(nid) else ""})
    return dict(
        base,
        state="playing" if p.get("state") == "playing" else "paused",
        title=str(p.get("title") or _clean_title(tab["tab_title"]))[:120],
        artist=str(p.get("by", ""))[:120],
        id=vid,
        artwork=f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else "",
        position=round(float(p.get("t") or 0)),
        duration=round(float(p.get("d") or 0)),
        volume=round(float(p.get("vol") or 0)),
        muted=bool(p.get("muted")),
        ad=bool(p.get("ad")),
        controls=True,
        js=True,
        next=next_items,
    )


def youtube(browser: str) -> Optional[dict]:
    app = _app(browser)
    if not app:
        return None
    code, out = osascript(STATE_SCRIPT.replace("{app}", app), STATE_JS, timeout=4)
    if code != 0:
        err = last_error()
        _report(f"macOS won't let the server control {app}: allow it in System Settings → Privacy & Security → Automation"
                if "-1743" in err or "Not authorized" in err else f"{app} script failed: {err or code}")
        return None
    if out == "off":
        _report(f"{app} isn't open")
        return None
    tabs = [from_tab(t) for t in parse_tabs(out)]
    if not tabs:
        _report("no YouTube tab open")
        return None
    playing = [t for t in tabs if t["state"] == "playing"]
    best = (playing or tabs)[0]
    _report("connected, controls on" if best.get("controls") else
            f"tab found, but {app} blocks scripts: turn on View → Developer → Allow JavaScript from Apple Events"
            if not best.get("js") else "tab found, player not ready")
    return best


def youtube_command(browser: str, target: dict, command: str, value: int = 0) -> bool:
    app = _app(browser)
    js = COMMAND_JS.get(command)
    if not app or not js or not target or not target.get("controls"):
        return False
    script = "(() => { " + js.replace("{n}", str(int(value))) + " })()"
    code, out = osascript(COMMAND_SCRIPT.replace("{app}", app), script, str(int(target["window"])), str(int(target["tab"])), timeout=4)
    return code == 0 and out == "ok"


# --- choosing what to show ----------------------------------------------------------

LIMITS = {"seek": (-60, 60), "seekto": (0, 86400), "volume": (0, 100), "pick": (0, 7)}
COMMANDS = {"playpause", "play", "pause", "next", "previous", "shuffle", "repeat"} | set(LIMITS)


def pick(spotify_state: Optional[dict], youtube_state: Optional[dict], last: Optional[str]) -> Optional[dict]:
    """Show whatever is playing; when nothing is, show what played last."""
    found = {m["source"]: m for m in (spotify_state, youtube_state) if m}
    playing = [m for m in found.values() if m.get("state") == "playing"]
    if len(playing) == 1:
        return playing[0]
    if playing:
        return found.get(last) or playing[0]
    if last in found and found[last].get("state") != "stopped":
        return found[last]
    for m in found.values():
        if m.get("state") not in ("stopped", None):
            return m
    return spotify_state or youtube_state
