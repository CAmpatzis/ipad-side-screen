"""Weather from Open-Meteo (free, no API key)."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime

API = "https://api.open-meteo.com/v1/forecast"


def icon_for(code: int, is_day: bool = True) -> str:
    if code == 0:
        return "sun" if is_day else "moon"
    if code in (1, 2):
        return "cloud-sun" if is_day else "cloud"
    if code == 3:
        return "cloud"
    if code in (45, 48):
        return "fog"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code >= 95:
        return "storm"
    if code >= 51:
        return "rain"
    return "cloud"


def fetch(cfg: dict) -> dict:
    lat, lon = cfg.get("latitude"), cfg.get("longitude")
    if lat is None or lon is None:
        return {}
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,weather_code,is_day",
        "hourly": "temperature_2m,weather_code,is_day",
        "daily": "temperature_2m_max,temperature_2m_min",
        "timezone": "auto",
        "forecast_days": 2,
    }
    if cfg.get("unit") == "fahrenheit":
        params["temperature_unit"] = "fahrenheit"
    url = API + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=10) as resp:
        data = json.load(resp)
    cur = data["current"]
    hourly = data["hourly"]
    now = cur["time"][:13]
    try:
        start = next(i for i, t in enumerate(hourly["time"]) if t[:13] >= now)
    except StopIteration:
        start = 0
    hours = []
    for i in range(start + 3, min(start + 13, len(hourly["time"])), 3):
        hours.append({
            "hour": datetime.fromisoformat(hourly["time"][i]).strftime("%H"),
            "temp": round(hourly["temperature_2m"][i]),
            "icon": icon_for(hourly["weather_code"][i], bool(hourly["is_day"][i])),
        })
    return {
        "temp": round(cur["temperature_2m"]),
        "icon": icon_for(cur["weather_code"], bool(cur.get("is_day", 1))),
        "high": round(data["daily"]["temperature_2m_max"][0]),
        "low": round(data["daily"]["temperature_2m_min"][0]),
        "hours": hours,
    }
