"""Local git repositories: branch, last commit and uncommitted changes."""
from __future__ import annotations

from pathlib import Path

from .util import run, which


def _find(cfg: dict) -> list:
    found = []
    for raw in cfg.get("paths", []):
        path = Path(raw).expanduser()
        if (path / ".git").exists():
            found.append(path)
    for raw in cfg.get("scan", []):
        base = Path(raw).expanduser()
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            if (child / ".git").exists():
                found.append(child)
            elif child.is_dir() and not child.name.startswith("."):
                found.extend(g for g in sorted(child.iterdir()) if (g / ".git").exists())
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
        code, out = run([git, "-C", str(path), "log", "-1", "--format=%ct%x1f%s"], timeout=5)
        if code != 0 or "\x1f" not in out:
            continue
        stamp, subject = out.split("\x1f", 1)
        _, branch = run([git, "-C", str(path), "rev-parse", "--abbrev-ref", "HEAD"], timeout=5)
        _, status = run([git, "-C", str(path), "status", "--porcelain"], timeout=5)
        repos.append({
            "name": path.name,
            "branch": branch[:40],
            "last_commit": int(stamp) if stamp.isdigit() else 0,
            "subject": subject[:80],
            "changes": len([l for l in status.splitlines() if l.strip()]),
        })
    repos.sort(key=lambda r: -r["last_commit"])
    return repos[:12]
