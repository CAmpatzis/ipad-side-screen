"""Pairing and sessions.

A screen pairs once with a 6-digit code. It then gets a random device token
in an HttpOnly cookie. Only a SHA-256 hash of each token is stored on disk.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import secrets
import socket
import threading
import time
from pathlib import Path
from typing import Optional

PAIR_TTL = 10 * 60
MAX_FAILURES = 5
FAILURE_WINDOW = 15 * 60


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class Auth:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.devices_file = data_dir / "devices.json"
        self.pair_file = data_dir / "pair.json"
        self._lock = threading.Lock()
        self._failures: list = []

    # --- storage -------------------------------------------------------
    def _read(self, path: Path, default):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return default

    def _write(self, path: Path, data) -> None:
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        tmp.chmod(0o600)
        tmp.replace(path)

    def devices(self) -> list:
        return self._read(self.devices_file, [])

    # --- pairing -------------------------------------------------------
    def new_code(self) -> str:
        code = f"{secrets.randbelow(10**6):06d}"
        self._write(self.pair_file, {"hash": _hash(code), "expires": time.time() + PAIR_TTL})
        return code

    def code_pending(self) -> bool:
        return self._read(self.pair_file, {}).get("expires", 0) > time.time()

    def locked_out(self) -> bool:
        now = time.time()
        self._failures = [t for t in self._failures if now - t < FAILURE_WINDOW]
        return len(self._failures) >= MAX_FAILURES

    def pair(self, code: str, label: str = "screen") -> Optional[str]:
        with self._lock:
            if self.locked_out():
                return None
            pending = self._read(self.pair_file, {})
            valid = (
                isinstance(code, str)
                and code.isdigit()
                and len(code) == 6
                and pending.get("expires", 0) > time.time()
                and hmac.compare_digest(_hash(code), pending.get("hash", ""))
            )
            if not valid:
                self._failures.append(time.time())
                return None
            try:
                self.pair_file.unlink()  # a code works once
            except OSError:
                pass
            token = secrets.token_urlsafe(32)
            devices = self.devices()
            devices.append({"hash": _hash(token), "label": label[:60], "created": int(time.time())})
            self._write(self.devices_file, devices)
            return token

    def check(self, token: Optional[str]) -> bool:
        if not token or len(token) > 128:
            return False
        digest = _hash(token)
        return any(hmac.compare_digest(digest, d.get("hash", "")) for d in self.devices())

    def revoke_all(self) -> int:
        count = len(self.devices())
        self._write(self.devices_file, [])
        return count


def local_hostname() -> str:
    """The Mac's Bonjour name (what <name>.local resolves to)."""
    from .util import IS_MAC, run

    if not IS_MAC:
        return ""
    code, out = run(["scutil", "--get", "LocalHostName"], timeout=3)
    return out.strip() if code == 0 else ""


def default_hosts(port: int) -> set:
    """Host header values we answer to. Anything else is refused (DNS rebinding)."""
    hosts = {"localhost", "127.0.0.1", "[::1]"}
    bonjour = local_hostname()
    if bonjour:
        hosts.update({bonjour.lower(), f"{bonjour.lower()}.local"})
    name = socket.gethostname()
    if name:
        short = name.split(".")[0]
        hosts.update({name.lower(), short.lower(), f"{short.lower()}.local"})
    try:
        for info in socket.getaddrinfo(name, None):
            hosts.add(info[4][0])
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("192.0.2.1", 9))  # no packet is sent; this only picks the LAN address
        hosts.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    return hosts


def host_allowed(host_header: Optional[str], allowed: set) -> bool:
    if not host_header:
        return False
    host = host_header.strip().lower()
    if host.startswith("["):
        host = host.split("]")[0] + "]"
    elif host.count(":") == 1:
        host = host.split(":")[0]
    if host in allowed:
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False
