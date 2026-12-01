"""Live weather lookup via Open-Meteo (free, no API key required)."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Dict, Optional


def _wmo_to_condition(code: int) -> str:
    """Map WMO weather code to simplified stylist condition."""
    if code in (0, 1):
        return "sunny"
    if code in (2, 3, 45, 48):
        return "cloudy"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99):
        return "rainy"
    if code in (71, 73, 75, 77, 85, 86):
        return "snowy"
    return "cloudy"


def fetch_weather_for_city(city: str) -> Dict[str, object]:
    """Resolve city coordinates and fetch current temperature & condition."""
    clean_city = (city or "").strip()
    if not clean_city:
        raise ValueError("City name is required.")

    geo_url = (
        "https://geocoding-api.open-meteo.com/v1/search?name="
        + urllib.parse.quote(clean_city)
        + "&count=1&language=en&format=json"
    )
    req = urllib.request.Request(geo_url, headers={"User-Agent": "AtelierWardrobe/1.0"})
    with urllib.request.urlopen(req, timeout=6) as resp:
        geo_data = json.loads(resp.read().decode("utf-8"))

    results = geo_data.get("results") or []
    if not results:
        raise ValueError(f"Could not find location '{clean_city}'.")

    loc = results[0]
    lat = loc["latitude"]
    lon = loc["longitude"]
    label_parts = [loc.get("name"), loc.get("admin1"), loc.get("country_code")]
    display_name = ", ".join(p for p in label_parts if p)

    wx_url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m"
        "&temperature_unit=fahrenheit&wind_speed_unit=mph"
    )
    wx_req = urllib.request.Request(wx_url, headers={"User-Agent": "AtelierWardrobe/1.0"})
    with urllib.request.urlopen(wx_req, timeout=6) as resp:
        wx_data = json.loads(resp.read().decode("utf-8"))

    cur = wx_data.get("current") or {}
    temp_f = round(float(cur.get("temperature_2m", 68)))
    feels_f = round(float(cur.get("apparent_temperature", temp_f)))
    wind_mph = round(float(cur.get("wind_speed_10m", 0)))
    precip = float(cur.get("precipitation", 0))
    code = int(cur.get("weather_code", 0))

    condition = _wmo_to_condition(code)
    if condition == "cloudy" and wind_mph >= 16:
        condition = "windy"
    if precip > 0.1 and condition not in ("rainy", "snowy"):
        condition = "rainy"
    if temp_f >= 82 and condition == "sunny":
        condition = "hot"

    return {
        "city": display_name,
        "temp_f": temp_f,
        "temp_c": round((temp_f - 32) * 5 / 9),
        "feels_like_f": feels_f,
        "wind_mph": wind_mph,
        "condition": condition,
        "summary": f"{temp_f}°F ({round((temp_f - 32) * 5 / 9)}°C) · {condition.title()} · Wind {wind_mph} mph",
    }
