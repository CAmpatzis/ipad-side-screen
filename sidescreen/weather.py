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


LABELS = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy", 45: "Fog", 48: "Fog",
          51: "Drizzle", 53: "Drizzle", 55: "Drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
          61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
          71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Showers", 81: "Showers",
          82: "Heavy showers", 85: "Snow showers", 86: "Snow showers", 95: "Thunderstorm", 96: "Thunderstorm",
          99: "Thunderstorm"}


def fetch(cfg: dict) -> dict:
    lat, lon = cfg.get("latitude"), cfg.get("longitude")
    if lat is None or lon is None:
        return {}
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,apparent_temperature,weather_code,is_day",
        "hourly": "temperature_2m,weather_code,is_day,precipitation_probability",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset",
        "timezone": "auto",
        "forecast_days": 6,
    }
    if cfg.get("unit") == "fahrenheit":
        params["temperature_unit"] = "fahrenheit"
    url = API + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=10) as resp:
        data = json.load(resp)
    return parse(data)


def parse(data: dict) -> dict:
    cur = data["current"]
    hourly = data["hourly"]
    now = cur["time"][:13]
    try:
        start = next(i for i, t in enumerate(hourly["time"]) if t[:13] >= now)
    except StopIteration:
        start = 0
    hours = []
    rain = hourly.get("precipitation_probability") or []
    for i in range(start + 1, min(start + 13, len(hourly["time"])), 2):
        hours.append({
            "hour": datetime.fromisoformat(hourly["time"][i]).strftime("%H"),
            "temp": round(hourly["temperature_2m"][i]),
            "icon": icon_for(hourly["weather_code"][i], bool(hourly["is_day"][i])),
            "rain": rain[i] if i < len(rain) and rain[i] is not None else None,
        })
    daily = data["daily"]
    days = []
    for i, day in enumerate(daily["time"][:6]):
        days.append({
            "day": "Today" if i == 0 else datetime.fromisoformat(day).strftime("%a"),
            "icon": icon_for(daily["weather_code"][i]) if daily.get("weather_code") else "cloud",
            "high": round(daily["temperature_2m_max"][i]),
            "low": round(daily["temperature_2m_min"][i]),
            "rain": (daily.get("precipitation_probability_max") or [None] * 6)[i],
        })
    clock = lambda key: daily[key][0][11:16] if daily.get(key) else ""  # noqa: E731
    return {
        "temp": round(cur["temperature_2m"]),
        "feels": round(cur.get("apparent_temperature", cur["temperature_2m"])),
        "icon": icon_for(cur["weather_code"], bool(cur.get("is_day", 1))),
        "label": LABELS.get(cur["weather_code"], ""),
        "high": days[0]["high"] if days else None,
        "low": days[0]["low"] if days else None,
        "rain": days[0]["rain"] if days else None,
        "sunrise": clock("sunrise"),
        "sunset": clock("sunset"),
        "hours": hours,
        "days": days,
    }
