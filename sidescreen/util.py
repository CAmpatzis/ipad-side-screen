from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Optional

log = logging.getLogger("sidescreen")

IS_MAC = sys.platform == "darwin"

# launchd starts us with a minimal PATH; Homebrew tools live here.
EXTRA_PATHS = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/sbin", "/sbin")


def which(name: str) -> Optional[str]:
    found = shutil.which(name)
    if found:
        return found
    for folder in EXTRA_PATHS:
        candidate = os.path.join(folder, name)
        if os.access(candidate, os.X_OK):
            return candidate
    return None


LAST_STDERR = threading.local()


def run(args: list, timeout: float = 5.0, input_text: Optional[str] = None) -> tuple:
    """Run a command without a shell. Returns (exit_code, stdout). stderr is kept per thread."""
    LAST_STDERR.text = ""
    try:
        proc = subprocess.run(
            args,
            input=input_text,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        LAST_STDERR.text = proc.stderr.strip()[:300]
        return proc.returncode, proc.stdout.strip()
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        log.debug("command failed: %s (%s)", args[0], exc)
        return -1, ""


def last_error() -> str:
    return getattr(LAST_STDERR, "text", "")


def osascript(script: str, *argv: str, timeout: float = 5.0) -> tuple:
    """Run AppleScript. Values go in as argv, never pasted into the script."""
    if not IS_MAC:
        return -1, ""
    return run(["osascript", "-e", script, *argv], timeout=timeout)


class Source:
    """A cached value that refreshes in the background once it is older than ttl."""

    def __init__(self, name: str, fn: Callable[[], Any], ttl: float, blocking_first: bool = False):
        self.name = name
        self.fn = fn
        self.ttl = ttl
        self.blocking_first = blocking_first
        self.value: Any = None
        self.error: Optional[str] = None
        self._last_message = ""
        self.updated = 0.0
        self._lock = threading.Lock()
        self._busy = False

    def _refresh(self) -> None:
        try:
            self.value = self.fn()
            if self.error:
                log.info("source %s works again", self.name)
            self.error = None
            self._last_message = ""
        except Exception as exc:  # a broken source must never take the server down
            message = str(exc)
            if message != self._last_message:  # say it once, not every refresh
                log.warning("source %s failed: %s", self.name, message)
                self._last_message = message
            self.error = type(exc).__name__
        finally:
            self.updated = time.time()
            with self._lock:
                self._busy = False

    def get(self) -> Any:
        stale = time.time() - self.updated > self.ttl
        if stale:
            with self._lock:
                start = not self._busy
                if start:
                    self._busy = True
            if start:
                if self.updated == 0 and self.blocking_first:
                    self._refresh()
                else:
                    threading.Thread(target=self._refresh, daemon=True).start()
        return self.value

    def invalidate(self) -> None:
        self.updated = 0.0
