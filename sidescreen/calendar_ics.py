"""Upcoming events from iCalendar (.ics) feeds, e.g. a calendar's private address.

Handles the common cases: timed and all-day events, time zones, and simple
RRULEs (DAILY/WEEKLY/MONTHLY/YEARLY with INTERVAL, COUNT, UNTIL, BYDAY).
"""
from __future__ import annotations

import urllib.request
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python < 3.9
    ZoneInfo = None

MAX_BYTES = 5 * 1024 * 1024
DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _unfold(text: str) -> list:
    lines: list = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _unescape(value: str) -> str:
    return value.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def _parse_dt(params: dict, value: str, local_tz):
    value = value.strip()
    if params.get("VALUE") == "DATE" or (len(value) == 8 and value.isdigit()):
        return datetime.strptime(value[:8], "%Y%m%d").date()
    utc = value.endswith("Z")
    stamp = datetime.strptime(value.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    if utc:
        return stamp.replace(tzinfo=timezone.utc)
    tzid = params.get("TZID")
    if tzid and ZoneInfo:
        try:
            return stamp.replace(tzinfo=ZoneInfo(tzid))
        except Exception:
            pass
    return stamp.replace(tzinfo=local_tz)


def _as_dt(value, local_tz) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, time.min).replace(tzinfo=local_tz)


def _add_months(value, months: int):
    month = value.month - 1 + months
    year = value.year + month // 12
    month = month % 12 + 1
    day = min(value.day, 28 if month == 2 else 30 if month in (4, 6, 9, 11) else 31)
    return value.replace(year=year, month=month, day=day)


def _occurrences(start, rule: dict, window_end: datetime, local_tz):
    freq = rule.get("FREQ")
    interval = max(1, int(rule.get("INTERVAL", "1") or 1))
    count = int(rule["COUNT"]) if rule.get("COUNT", "").isdigit() else None
    until = None
    if rule.get("UNTIL"):
        until = _as_dt(_parse_dt({}, rule["UNTIL"], local_tz), local_tz)
    bydays = [DAYS[d[-2:]] for d in rule.get("BYDAY", "").split(",") if d[-2:] in DAYS]
    produced = 0
    current = start
    for _ in range(5000):
        if freq == "WEEKLY" and bydays:
            week_start = current - timedelta(days=current.weekday())
            candidates = sorted(week_start + timedelta(days=d) for d in bydays)
            candidates = [c for c in candidates if c >= start]
        else:
            candidates = [current]
        for cand in candidates:
            cand_dt = _as_dt(cand, local_tz)
            if (until and cand_dt > until) or cand_dt > window_end or (count is not None and produced >= count):
                return
            produced += 1
            yield cand
        if freq == "DAILY":
            current = current + timedelta(days=interval)
        elif freq == "WEEKLY":
            current = current + timedelta(weeks=interval)
        elif freq == "MONTHLY":
            current = _add_months(current, interval)
        elif freq == "YEARLY":
            current = _add_months(current, 12 * interval)
        else:
            return


def parse(text: str, now: datetime, days: int = 14) -> list:
    local_tz = now.tzinfo or datetime.now().astimezone().tzinfo
    window_end = now + timedelta(days=days)
    events = []
    current: Optional[dict] = None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            current = {}
            continue
        if line == "END:VEVENT":
            if current is not None:
                events.append(current)
            current = None
            continue
        if current is None or ":" not in line:
            continue
        head, value = line.split(":", 1)
        name, *rest = head.split(";")
        params = dict(p.split("=", 1) for p in rest if "=" in p)
        if name in ("DTSTART", "DTEND"):
            try:
                current[name] = _parse_dt(params, value, local_tz)
            except ValueError:
                pass
        elif name == "SUMMARY":
            current["SUMMARY"] = _unescape(value)
        elif name == "RRULE":
            current["RRULE"] = dict(p.split("=", 1) for p in value.split(";") if "=" in p)
        elif name == "STATUS":
            current["STATUS"] = value.strip().upper()
        elif name == "RECURRENCE-ID":
            current["OVERRIDE"] = True

    out = []
    for ev in events:
        if "DTSTART" not in ev or ev.get("STATUS") == "CANCELLED" or ev.get("OVERRIDE"):
            continue
        start = ev["DTSTART"]
        all_day = not isinstance(start, datetime)
        end = ev.get("DTEND") or (start + timedelta(days=1) if all_day else start + timedelta(hours=1))
        length = _as_dt(end, local_tz) - _as_dt(start, local_tz)
        starts = _occurrences(start, ev["RRULE"], window_end, local_tz) if ev.get("RRULE") else [start]
        for occ in starts:
            occ_start = _as_dt(occ, local_tz)
            occ_end = occ_start + length
            if occ_end <= now or occ_start > window_end:
                continue
            out.append({
                "title": (ev.get("SUMMARY") or "Event")[:120],
                "start": occ_start.isoformat(),
                "end": occ_end.isoformat(),
                "all_day": all_day,
            })
    out.sort(key=lambda e: e["start"])
    return out[:20]


def fetch(urls: list, timeout: float = 10.0) -> list:
    now = datetime.now().astimezone()
    events = []
    for url in urls:
        if not isinstance(url, str) or not url.startswith(("https://", "http://", "webcal://")):
            continue
        url = "https://" + url[len("webcal://"):] if url.startswith("webcal://") else url
        req = urllib.request.Request(url, headers={"User-Agent": "ipad-side-screen"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            continue
        events.extend(parse(body.decode("utf-8", errors="replace"), now))
    events.sort(key=lambda e: e["start"])
    return events[:20]
