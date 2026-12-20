"""Read projects from an Obsidian vault.

Each folder in the projects folder is one project. Its main note is
`<Folder>/<Folder>.md`; frontmatter gives status, progress and colour, and
unchecked `- [ ]` tasks anywhere in that note are its open items.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]")
MDLINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
OPEN_TASK = re.compile(r"^[\s>]*[-*] \[ \] (.+)$")
SKIP_DIRS = {".obsidian", ".trash", ".git"}


def _scalar(raw: str):
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    if value in ("true", "false"):
        return value == "true"
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value


def parse_frontmatter(text: str) -> dict:
    """Small YAML subset: scalars, inline lists and block lists."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    data: dict = {}
    key = None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith((" ", "\t")) and line.strip().startswith("- ") and key:
            if not isinstance(data.get(key), list):
                data[key] = []
            data[key].append(_scalar(line.strip()[2:]))
            continue
        if ":" not in line or line.startswith((" ", "\t")):
            continue
        key, raw = line.split(":", 1)
        key = key.strip()
        raw = raw.strip()
        if raw.startswith("[") and raw.endswith("]"):
            data[key] = [_scalar(v) for v in raw[1:-1].split(",") if v.strip()]
        elif raw:
            data[key] = _scalar(raw)
        else:
            data[key] = None
    return data


def clean(text: str) -> str:
    text = WIKILINK.sub(lambda m: (m.group(2) or m.group(1)).strip(), text)
    text = MDLINK.sub(r"\1", text)
    text = re.sub(r"[*_`]{1,3}", "", text)
    return re.sub(r"\s+", " ", text).strip()


def open_items(text: str) -> list:
    items = []
    for line in text.splitlines():
        match = OPEN_TASK.match(line)
        if match:
            item = clean(match.group(1))
            item = re.split(r"\s+(?:→|->)\s+", item)[0]  # drop trailing "→ [[link]]"
            if item:
                items.append(item)
    return items


def _md_files(folder: Path):
    for path in folder.rglob("*.md"):
        if not SKIP_DIRS.intersection(path.parts):
            yield path


def scan(cfg: dict) -> dict:
    vault = Path(cfg.get("path") or "").expanduser()
    if not cfg.get("path") or not vault.is_dir():
        return {"projects": [], "notes": None, "inbox": None}
    name = cfg.get("name") or vault.name
    projects = []
    root = vault / cfg.get("projects_folder", "01 Projects")
    if root.is_dir():
        for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
            main = folder / f"{folder.name}.md"
            notes = list(_md_files(folder))
            if not main.exists():
                continue
            text = main.read_text(encoding="utf-8", errors="replace")
            meta = parse_frontmatter(text)
            items = open_items(text)
            rel = main.relative_to(vault).as_posix()[:-3]
            progress = meta.get("progress")
            projects.append({
                "id": folder.name,
                "name": folder.name,
                "color": str(meta.get("color") or ""),
                "status": str(meta.get("status") or "active"),
                "progress": progress if isinstance(progress, (int, float)) and progress > 0 else None,
                "subtitle": clean(str(meta.get("summary") or ""))[:80],
                "open": items[:8],
                "open_count": len(items),
                "notes": len(notes),
                "updated": max((p.stat().st_mtime for p in notes), default=0),
                "url": f"obsidian://open?vault={quote(name)}&file={quote(rel)}",
            })
    order = {"active": 0, "paused": 1, "done": 2}
    projects.sort(key=lambda p: (order.get(p["status"], 1), -p["updated"]))
    inbox = vault / cfg.get("inbox_folder", "00 Inbox")
    return {
        "projects": projects,
        "notes": sum(1 for _ in _md_files(vault)),
        "inbox": sum(1 for _ in _md_files(inbox)) if inbox.is_dir() else None,
    }
