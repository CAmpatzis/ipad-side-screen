"""python3 -m sidescreen [serve|pair|check|restart|unpair]"""
from __future__ import annotations

import argparse
import logging
import os
import socket
import subprocess
import sys

from . import __version__, macos
from .auth import Auth, local_hostname
from .config import DATA_DIR, config_path, load
from .util import IS_MAC, which


def _address(cfg: dict) -> str:
    host = (local_hostname() or socket.gethostname().split(".")[0]).lower()
    return f"http://{host}.local:{cfg['port']}"


def cmd_serve(args) -> int:
    from .server import SideScreen
    from .state import State

    cfg = load()
    log_file = DATA_DIR / "server.log"
    if log_file.exists() and log_file.stat().st_size > 5 * 1024 * 1024:
        log_file.write_text("")  # keep the log small
    auth = Auth(DATA_DIR)
    if args.demo:
        from .demo import DemoState

        state = DemoState(cfg, DATA_DIR)
    else:
        state = State(cfg, DATA_DIR)
    logger = logging.getLogger("sidescreen")
    if args.demo or (not auth.devices() and not auth.code_pending()):
        logger.info("pairing code: %s (valid 10 minutes)", auth.new_code())
    if IS_MAC and not args.demo:
        blocked = macos.blocked_folders(cfg)
        if blocked:
            logger.warning("macOS blocks reading %s. Give Full Disk Access to %s, then run ./side restart",
                           ", ".join(blocked), macos.python_app())
    SideScreen(cfg, state, auth).serve(reload=not args.no_reload)
    return 0


def cmd_pair(args) -> int:
    cfg = load()
    code = Auth(DATA_DIR).new_code()
    print(f"Open {_address(cfg)} on the screen and enter: {code}")
    print("The code works once and expires in 10 minutes.")
    return 0


def cmd_unpair(args) -> int:
    count = Auth(DATA_DIR).revoke_all()
    print(f"Removed {count} paired screen(s).")
    return 0


def cmd_restart(args) -> int:
    label = f"gui/{os.getuid()}/io.github.ipad-side-screen"
    if subprocess.call(["launchctl", "kickstart", "-k", label]) != 0:
        print("Not installed as a service. Run ./install.sh first.")
        return 1
    print("Restarted.")
    return 0


def cmd_check(args) -> int:
    """Show what works. Running it from the background service also triggers macOS permission prompts."""
    cfg = load()
    from . import gitrepos, vault, weather

    def line(name, ok, note=""):
        print(f"{'✓' if ok else '·'} {name:<14} {note}")

    print(f"iPad Side Screen {__version__} · config: {config_path()}")
    if not IS_MAC:
        print("Not a Mac: Mac controls are off. Use --demo to try the screen.")
    v = vault.scan(cfg["vault"])
    line("vault", v["notes"] is not None, f"{len(v['projects'])} projects" if v["notes"] is not None else "set vault.path")
    line("repos", True, f"{len(gitrepos.scan(cfg['repos']))} found")
    line("volume", bool(macos.volume()), "")
    line("spotify", macos.media() is not None, "open Spotify to test")
    line("batteries", bool(macos.batteries()), "")
    line("brightness", True, macos.brightness_method(cfg["brightness"]))
    line("audio output", bool(which("SwitchAudioSource")), "brew install switchaudio-osx")
    line("iOS batteries", bool(which("ideviceinfo")), "brew install libimobiledevice")
    try:
        w = weather.fetch(cfg["weather"])
        line("weather", bool(w), "set weather.latitude/longitude" if not w else f"{w['temp']}°")
    except Exception as exc:  # network errors
        line("weather", False, type(exc).__name__)
    if cfg["reminders"].get("enabled"):
        line("reminders", bool(macos.reminders(cfg["reminders"].get("lists", []))), "")
    if IS_MAC:
        blocked = macos.blocked_folders(cfg)
        line("folders", not blocked, ("blocked: " + ", ".join(blocked)) if blocked else "")
        if blocked:
            print(f"\nGive Full Disk Access to:\n  {macos.python_app()}\n"
                  "System Settings → Privacy & Security → Full Disk Access → +, press ⌘⇧G, paste the path.\n"
                  "Then run ./side restart")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="sidescreen", description="iPad Side Screen")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd")
    serve = sub.add_parser("serve", help="run the server (default)")
    serve.add_argument("--demo", action="store_true", help="made-up data, no Mac needed")
    serve.add_argument("--no-reload", action="store_true")
    sub.add_parser("pair", help="print a pairing code")
    sub.add_parser("unpair", help="forget all paired screens")
    sub.add_parser("check", help="test each data source")
    sub.add_parser("restart", help="restart the background service")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(message)s")
    if args.cmd in (None, "serve"):
        if args.cmd is None:
            args.demo, args.no_reload = False, False
        return cmd_serve(args)
    return {"pair": cmd_pair, "unpair": cmd_unpair, "check": cmd_check, "restart": cmd_restart}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
