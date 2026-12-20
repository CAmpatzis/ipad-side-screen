"""Git repositories: local ones (branch, last commit, uncommitted changes) and public ones on GitHub."""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import datetime
from pathlib import Path

from .util import run, which

GITHUB_USER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")


def _find(cfg: dict) -> list:
    found = []
    for raw in cfg.get("paths", []):
        path = Path(raw).expanduser()
        if (path / ".git").exists():
            found.append(path)
    for raw in cfg.get("scan", []):
        base = Path(raw).expanduser()
        try:
            children = sorted(base.iterdir())
        except OSError:  # missing, or macOS privacy protection
            continue
        for child in children:
            try:
                if (child / ".git").exists():
                    found.append(child)
                elif child.is_dir() and not child.name.startswith("."):
                    found.extend(g for g in sorted(child.iterdir()) if (g / ".git").exists())
            except OSError:
                continue
    unique = []
    for path in found:
        if path not in unique:
            unique.append(path)
    return unique[:30]


def scan(cfg: dict) -> list:
    git = which("git")
    if not git:
        return []
    repos = []
    for path in _find(cfg):
        code, out = run([git, "-C", str(path), "log", "-4", "--format=%ct%x1f%s"], timeout=5)
        commits = []
        for line in out.split("\n") if code == 0 else []:  # not splitlines(): it also splits on \x1c-\x1e
            stamp_s, _, subj = line.partition("\x1f")
            if stamp_s.isdigit():
                commits.append({"at": int(stamp_s), "subject": subj[:80]})
        if not commits:
            continue
        stamp, subject = str(commits[0]["at"]), commits[0]["subject"]
        _, branch = run([git, "-C", str(path), "rev-parse", "--abbrev-ref", "HEAD"], timeout=5)
        _, status = run([git, "-C", str(path), "status", "--porcelain"], timeout=5)
        repos.append({
            "name": path.name,
            "branch": branch[:40],
            "last_commit": int(stamp) if stamp.isdigit() else 0,
            "subject": subject[:80],
            "changes": len([l for l in status.splitlines() if l.strip()]),
            "commits": commits,
        })
    repos.sort(key=lambda r: -r["last_commit"])
    return repos[:12]


def github(user: str) -> list:
    """Public repositories of a GitHub user, most recently pushed first. No token needed."""
    if not user or not GITHUB_USER.match(user):
        return []
    req = urllib.request.Request(
        f"https://api.github.com/users/{user}/repos?sort=pushed&per_page=12",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "ipad-side-screen"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return parse_github(json.load(resp))


def parse_github(data) -> list:
    repos = []
    for r in data if isinstance(data, list) else []:
        if not isinstance(r, dict) or r.get("private") or r.get("archived"):
            continue
        try:
            pushed = int(datetime.fromisoformat(str(r.get("pushed_at", "")).replace("Z", "+00:00")).timestamp())
        except ValueError:
            pushed = 0
        repos.append({
            "name": str(r.get("name", ""))[:60],
            "description": str(r.get("description") or "")[:100],
            "language": str(r.get("language") or "")[:20],
            "stars": int(r.get("stargazers_count") or 0),
            "issues": int(r.get("open_issues_count") or 0),
            "pushed": pushed,
            "fork": bool(r.get("fork")),
        })
    return repos


def merge(local: list, remote: list) -> list:
    """One list: local repos first-class, GitHub adds stars/issues and repos not cloned here."""
    by_name = {r["name"].lower(): r for r in remote}
    out = []
    for r in local:
        gh = by_name.pop(r["name"].lower(), None)
        item = dict(r, github=bool(gh))
        if gh:
            item.update(stars=gh["stars"], issues=gh["issues"], language=gh["language"], description=gh["description"])
        out.append(item)
    for gh in remote:
        if gh["name"].lower() in by_name and not gh["fork"]:
            out.append({"name": gh["name"], "branch": "", "last_commit": gh["pushed"], "subject": gh["description"],
                        "changes": 0, "github": True, "remote_only": True, "stars": gh["stars"], "issues": gh["issues"],
                        "language": gh["language"], "description": gh["description"]})
    out.sort(key=lambda r: -r["last_commit"])
    return out[:12]
