import json
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock

from sidescreen import actions, calendar_ics, feeds, gitrepos, macos, player, vault, weather
from sidescreen.auth import Auth, host_allowed
from sidescreen.config import load
from sidescreen.state import State


class VaultTest(unittest.TestCase):
    def test_frontmatter(self):
        meta = vault.parse_frontmatter('---\ntype: project\nprogress: 25\ncolor: "#7A3FD1"\ntags:\n  - a\n  - b\nrel: [x, "y"]\n---\nbody')
        self.assertEqual(meta["progress"], 25)
        self.assertEqual(meta["color"], "#7A3FD1")
        self.assertEqual(meta["tags"], ["a", "b"])
        self.assertEqual(meta["rel"], ["x", "y"])

    def test_open_items(self):
        text = "> > - [ ] Fix [[Hoodie base block|the hoodie]] → [[Link]]\n- [x] done\n- [ ] Plain **bold**"
        self.assertEqual(vault.open_items(text), ["Fix the hoodie", "Plain bold"])

    def test_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp, "01 Projects", "Garden")
            proj.mkdir(parents=True)
            (proj / "Garden.md").write_text("---\nstatus: active\nprogress: 40\n---\n- [ ] Order timber\n")
            (proj / "Notes.md").write_text("x")
            Path(tmp, "00 Inbox").mkdir()
            Path(tmp, "00 Inbox", "clip.md").write_text("x")
            data = vault.scan({"path": tmp, "name": "V", "projects_folder": "01 Projects", "inbox_folder": "00 Inbox"})
        self.assertEqual(data["inbox"], 1)
        self.assertEqual(data["notes"], 3)
        project = data["projects"][0]
        self.assertEqual((project["name"], project["progress"], project["open"]), ("Garden", 40, ["Order timber"]))
        self.assertTrue(project["url"].startswith("obsidian://open?vault=V&file=01%20Projects"))


ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
SUMMARY:Game night\\, again
DTSTART;TZID=Europe/Berlin:20270110T160000
DTEND;TZID=Europe/Berlin:20270110T200000
RRULE:FREQ=WEEKLY;INTERVAL=3;COUNT=3
END:VEVENT
BEGIN:VEVENT
SUMMARY:Holiday
DTSTART;VALUE=DATE:20270105
DTEND;VALUE=DATE:20270106
END:VEVENT
BEGIN:VEVENT
SUMMARY:Cancelled
STATUS:CANCELLED
DTSTART:20270104T100000Z
END:VEVENT
END:VCALENDAR
"""


class CalendarTest(unittest.TestCase):
    def test_parse(self):
        now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        events = calendar_ics.parse(ICS, now, days=60)
        titles = [e["title"] for e in events]
        self.assertEqual(titles, ["Holiday", "Game night, again", "Game night, again", "Game night, again"])
        self.assertTrue(events[0]["all_day"])
        self.assertTrue(events[2]["start"].startswith("2027-01-31T16:00"))


class AuthTest(unittest.TestCase):
    def test_pair_once_and_lockout(self):
        with tempfile.TemporaryDirectory() as tmp:
            auth = Auth(Path(tmp))
            self.assertFalse(auth.code_pending())
            code = auth.new_code()
            self.assertTrue(auth.code_pending())
            token = auth.pair(code)
            self.assertFalse(auth.code_pending())
            self.assertTrue(auth.check(token))
            self.assertIsNone(auth.pair(code))  # single use
            self.assertFalse(auth.check("nope"))
            code = auth.new_code()
            for _ in range(5):
                auth.pair("000000" if code != "000000" else "111111")
            self.assertIsNone(auth.pair(code))  # locked out even with the right code
            stored = json.loads(Path(tmp, "devices.json").read_text())
            self.assertNotIn(token, json.dumps(stored))  # only hashes on disk

    def test_hosts(self):
        allowed = {"mac.local", "192.168.1.5"}
        self.assertTrue(host_allowed("mac.local:8787", allowed))
        self.assertTrue(host_allowed("127.0.0.1:8787", allowed))
        self.assertFalse(host_allowed("evil.example", allowed))
        self.assertFalse(host_allowed(None, allowed))


class FeedsTest(unittest.TestCase):
    def test_sanitise(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "a.json").write_text(json.dumps({
                "title": "T" * 100, "status": {"label": "ok", "state": "weird"},
                "items": [{"label": "x", "state": "ok"}] * 30,
                "events": [{"title": "e", "start": "2027-01-01T10:00:00+01:00"}, {"title": "bad", "start": "nope"}],
            }))
            Path(tmp, "b.json").write_text("not json")
            out = feeds.read(Path(tmp))
        self.assertEqual(len(out), 1)
        self.assertEqual(len(out[0]["title"]), 40)
        self.assertEqual(out[0]["status"]["state"], "off")
        self.assertEqual(len(out[0]["items"]), 12)
        self.assertEqual([e["title"] for e in out[0]["events"]], ["e"])


def make_state(tmp):
    cfg = load(Path(tmp, "missing.json"))
    cfg["dock"] = ["Safari"]
    cfg["home"] = {"scenes": [{"name": "Night"}], "rooms": [{"name": "Desk", "devices": [{"name": "Lamp"}]}]}
    return State(cfg, Path(tmp))


class ActionsTest(unittest.TestCase):
    def test_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = make_state(tmp)
            with self.assertRaises(actions.ActionError):
                actions.handle(state, {"type": "shell", "cmd": "rm -rf /"})
            with self.assertRaises(actions.ActionError):
                actions.handle(state, {"type": "app", "name": "Terminal"})
            with self.assertRaises(actions.ActionError):
                actions.handle(state, {"type": "power", "command": "format"})
            with self.assertRaises(actions.ActionError):
                actions.handle(state, {"type": "volume", "value": "loud"})
            with mock.patch.object(macos, "set_volume", return_value=True) as setv:
                self.assertTrue(actions.handle(state, {"type": "volume", "value": 250}))
                setv.assert_called_with(100)

    def test_device_shortcuts(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = make_state(tmp)
            state.sources["shortcuts"].value = ["Side Lamp On", "Side Lamp Off"]
            state.sources["shortcuts"].updated = time.time()
            device_id = state.cfg["home"]["rooms"][0]["devices"][0]["id"]
            with mock.patch.object(macos, "run_shortcut", return_value=(0, "")) as run:
                self.assertTrue(actions.handle(state, {"type": "device", "id": device_id, "on": False}))
                run.assert_called_with("Side Lamp Off", timeout=20)
            with self.assertRaises(actions.ActionError):
                actions.handle(state, {"type": "scene", "id": "scene-night"})  # shortcut not made yet


class PlayerTest(unittest.TestCase):
    def test_youtube_tab(self):
        good = json.dumps({"state": "playing", "title": "Song", "by": "Band", "id": "abcdefghijk", "t": 61.4, "d": 200, "vol": 40,
                           "next": [{"title": "Next one", "by": "X", "id": "bad id"}, {"title": ""}]})
        out = "\x1e".join([
            "\x1f".join(["11", "22", "https://www.youtube.com/watch?v=abcdefghijk", "(3) Song - YouTube", good]),
            "\x1f".join(["11", "23", "https://music.youtube.com/watch?v=x", "Other - YouTube Music", "!"]),
        ])
        tabs = [player.from_tab(t) for t in player.parse_tabs(out)]
        self.assertEqual(tabs[0]["state"], "playing")
        self.assertEqual(tabs[0]["position"], 61)
        self.assertEqual(tabs[0]["artwork"], "https://i.ytimg.com/vi/abcdefghijk/hqdefault.jpg")
        self.assertEqual(tabs[0]["next"], [{"title": "Next one", "by": "X", "id": ""}])  # bad ids dropped
        self.assertEqual(tabs[1]["title"], "Other")
        self.assertFalse(tabs[1]["controls"])  # JavaScript from Apple Events is off

    def test_pick(self):
        sp = {"source": "spotify", "state": "paused"}
        yt = {"source": "youtube", "state": "playing"}
        self.assertIs(player.pick(sp, yt, "spotify"), yt)
        self.assertIs(player.pick(sp, dict(yt, state="paused"), "spotify"), sp)
        self.assertIsNone(player.pick(None, None, None))

    def test_media_action_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = make_state(tmp)
            with self.assertRaises(actions.ActionError):
                actions.handle(state, {"type": "media", "command": "eval"})
            with self.assertRaises(actions.ActionError):
                actions.handle(state, {"type": "media", "command": "volume", "value": "max"})
            with mock.patch.object(player, "spotify_command", return_value=True) as cmd:
                self.assertTrue(actions.handle(state, {"type": "media", "command": "volume", "value": 400, "source": "spotify"}))
                cmd.assert_called_with("volume", 100)


class WeatherTest(unittest.TestCase):
    def test_parse(self):
        data = {
            "current": {"time": "2026-12-20T10:00", "temperature_2m": 4.4, "apparent_temperature": 1.2, "weather_code": 3, "is_day": 1},
            "hourly": {"time": [f"2026-12-20T{h:02d}:00" for h in range(24)], "temperature_2m": [4] * 24,
                       "weather_code": [61] * 24, "is_day": [1] * 24, "precipitation_probability": [70] * 24},
            "daily": {"time": ["2026-12-20", "2026-12-21"], "weather_code": [3, 0], "temperature_2m_max": [6.2, 8],
                      "temperature_2m_min": [0.6, 2], "precipitation_probability_max": [40, 0],
                      "sunrise": ["2026-12-20T08:31", "x"], "sunset": ["2026-12-20T16:29", "x"]},
        }
        w = weather.parse(data)
        self.assertEqual((w["temp"], w["feels"], w["label"], w["high"], w["sunrise"]), (4, 1, "Cloudy", 6, "08:31"))
        self.assertEqual(w["hours"][0], {"hour": "11", "temp": 4, "icon": "rain", "rain": 70})
        self.assertEqual(w["days"][1]["day"], "Mon")


class GithubTest(unittest.TestCase):
    def test_merge(self):
        remote = gitrepos.parse_github([
            {"name": "side", "pushed_at": "2026-12-20T08:00:00Z", "stargazers_count": 3, "language": "Python"},
            {"name": "other", "pushed_at": "2026-12-01T08:00:00Z"},
            {"name": "secret", "private": True, "pushed_at": "2026-12-20T08:00:00Z"},
        ])
        merged = gitrepos.merge([{"name": "Side", "branch": "main", "last_commit": 1, "subject": "x", "changes": 2}], remote)
        self.assertEqual([r["name"] for r in merged], ["other", "Side"])
        self.assertEqual(merged[1]["stars"], 3)
        self.assertEqual(gitrepos.github("bad/user"), [])


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from sidescreen.demo import DemoState
        from sidescreen.server import Handler, SideScreen
        from http.server import ThreadingHTTPServer

        cls.tmp = tempfile.TemporaryDirectory()
        cfg = load(Path(cls.tmp.name, "missing.json"))
        cls.auth = Auth(Path(cls.tmp.name))
        app = SideScreen(cfg, DemoState(cfg, Path(cls.tmp.name)), cls.auth)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.httpd.app = app
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.tmp.cleanup()

    def req(self, method, path, body=None, headers=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        hdrs = {"Host": f"127.0.0.1:{self.port}"}
        hdrs.update(headers or {})
        data = json.dumps(body).encode() if body is not None else None
        if data:
            hdrs["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=hdrs)
        res = conn.getresponse()
        return res.status, dict(res.getheaders()), res.read()

    def test_flow(self):
        status, headers, _ = self.req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        self.assertEqual(self.req("GET", "/api/state")[0], 401)
        self.assertEqual(self.req("GET", "/../sidescreen/auth.py")[0], 404)
        self.assertEqual(self.req("GET", "/", headers={"Host": "evil.example"})[0], 403)
        code = self.auth.new_code()
        self.assertEqual(self.req("POST", "/api/pair", {"code": code})[0], 403)  # no custom header
        status, headers, _ = self.req("POST", "/api/pair", {"code": code}, {"X-Side-Screen": "1"})
        self.assertEqual(status, 200)
        cookie = headers["Set-Cookie"].split(";")[0]
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        status, _, body = self.req("GET", "/api/state", headers={"Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertIn("home", json.loads(body))
        status, _, _ = self.req("POST", "/api/action", {"type": "volume", "value": 30}, {"Cookie": cookie, "X-Side-Screen": "1"})
        self.assertEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
