"""Feeds: small JSON files that any tool can drop into data/feeds/.

Use them for anything the Mac can't see by itself, such as an AI assistant's
scheduled jobs or a calendar exported by another tool. See docs/feeds.md.
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

STATES = {"ok", "wait", "alert", "off"}
MAX_FILE = 64 * 1024
STALE_AFTER = 6 * 3600


def _text(value, limit: int = 120) -> str:
    return str(value)[:limit] if value is not None else ""


def _state(value) -> str:
    return value if value in STATES else "off"


def _clean(raw: dict, feed_id: str, mtime: float) -> dict:
    feed: dict = {
        "id": feed_id,
        "title": _text(raw.get("title") or feed_id, 40),
        "kind": "agenda" if raw.get("kind") == "agenda" else "panel",
        "updated": _text(raw.get("updated"), 40),
        "stale": time.time() - mtime > STALE_AFTER,
    }
    status = raw.get("status")
    if isinstance(status, dict):
        feed["status"] = {"label": _text(status.get("label"), 60), "state": _state(status.get("state"))}
    metric = raw.get("metric")
    if isinstance(metric, dict) and isinstance(metric.get("value"), (int, float)):
        top = metric.get("max") if isinstance(metric.get("max"), (int, float)) and metric.get("max") > 0 else 100
        feed["metric"] = {
            "label": _text(metric.get("label"), 40),
            "value": metric["value"],
            "max": top,
            "unit": _text(metric.get("unit"), 6),
        }
    items = raw.get("items") if isinstance(raw.get("items"), list) else []
    feed["items"] = [
        {"label": _text(i.get("label"), 60), "value": _text(i.get("value"), 30), "state": _state(i.get("state"))}
        for i in items[:12] if isinstance(i, dict) and i.get("label")
    ]
    people = raw.get("people") if isinstance(raw.get("people"), list) else []
    feed["people"] = [
        {"name": _text(p.get("name"), 20), "state": _state(p.get("state"))}
        for p in people[:12] if isinstance(p, dict) and p.get("name")
    ]
    events = raw.get("events") if isinstance(raw.get("events"), list) else []
    clean_events = []
    for ev in events[:30]:
        if not isinstance(ev, dict) or not ev.get("start"):
            continue
        try:
            datetime.fromisoformat(str(ev["start"]))
        except ValueError:
            continue
        clean_events.append({
            "title": _text(ev.get("title") or "Event"),
            "start": _text(ev["start"], 40),
            "end": _text(ev.get("end") or ev["start"], 40),
            "all_day": bool(ev.get("all_day")),
        })
    feed["events"] = clean_events
    return feed


def read(folder: Path) -> list:
    if not folder.is_dir():
        return []
    feeds = []
    for path in sorted(folder.glob("*.json"))[:20]:
        try:
            if path.stat().st_size > MAX_FILE:
                continue
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(raw, dict):
            feeds.append(_clean(raw, path.stem[:40], path.stat().st_mtime))
    return feeds
