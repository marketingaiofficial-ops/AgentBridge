"""Toolkits that need no sign-in: Hacker News and Weather. Good for testing."""
from .base import Toolkit, ToolError, http, s, i

# ---------------- Hacker News ----------------
hackernews = Toolkit(
    "hackernews", "Hacker News", "Read top stories, items and search Hacker News.",
    "#ff6600", {"type": "none"}, "https://github.com/HackerNews/API")

HN = "https://hacker-news.firebaseio.com/v0"


def _story(item):
    return {k: item.get(k) for k in ("id", "title", "url", "score", "by", "descendants", "time") if item}


@hackernews.tool("HACKERNEWS_GET_TOP_STORIES", "Get the current top stories on Hacker News.",
                 {"limit": i("How many stories (1-30)", default=10)})
def hn_top(args, creds):
    limit = max(1, min(int(args.get("limit", 10)), 30))
    ids = http("GET", f"{HN}/topstories.json")[:limit]
    return [_story(http("GET", f"{HN}/item/{sid}.json")) for sid in ids]


@hackernews.tool("HACKERNEWS_GET_ITEM", "Get a story or comment by its id.",
                 {"id": i("Item id")}, ["id"])
def hn_item(args, creds):
    item = http("GET", f"{HN}/item/{int(args['id'])}.json")
    if not item:
        raise ToolError("Item not found")
    return item


@hackernews.tool("HACKERNEWS_SEARCH", "Full-text search of Hacker News stories.",
                 {"query": s("Search text"), "limit": i("Max results (1-30)", default=10)}, ["query"])
def hn_search(args, creds):
    data = http("GET", "https://hn.algolia.com/api/v1/search",
                params={"query": args["query"], "tags": "story",
                        "hitsPerPage": max(1, min(int(args.get("limit", 10)), 30))})
    return [{"id": h["objectID"], "title": h.get("title"), "url": h.get("url"),
             "points": h.get("points"), "author": h.get("author")} for h in data.get("hits", [])]


# ---------------- Weather ----------------
weather = Toolkit(
    "weather", "Weather", "Current weather and forecasts for any city (Open-Meteo).",
    "#0ea5e9", {"type": "none"}, "https://open-meteo.com/")

WMO = {0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Rime fog",
       51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle", 61: "Light rain", 63: "Rain",
       65: "Heavy rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow", 80: "Rain showers",
       81: "Rain showers", 82: "Violent rain showers", 95: "Thunderstorm", 96: "Thunderstorm with hail",
       99: "Thunderstorm with hail"}


def _geocode(city):
    data = http("GET", "https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1})
    if not data or not data.get("results"):
        raise ToolError(f"City not found: {city}")
    r = data["results"][0]
    return r["latitude"], r["longitude"], f"{r['name']}, {r.get('country', '')}".strip(", ")


@weather.tool("WEATHER_GET_CURRENT", "Get the current weather for a city.",
              {"city": s("City name, e.g. 'Ahmedabad'")}, ["city"])
def weather_current(args, creds):
    lat, lon, place = _geocode(args["city"])
    data = http("GET", "https://api.open-meteo.com/v1/forecast", params={
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code"})
    c = data["current"]
    return {"place": place, "temperature_c": c["temperature_2m"], "humidity_pct": c["relative_humidity_2m"],
            "wind_kmh": c["wind_speed_10m"], "conditions": WMO.get(c["weather_code"], "Unknown")}


@weather.tool("WEATHER_GET_FORECAST", "Get a daily forecast for a city.",
              {"city": s("City name"), "days": i("Number of days (1-7)", default=3)}, ["city"])
def weather_forecast(args, creds):
    lat, lon, place = _geocode(args["city"])
    days = max(1, min(int(args.get("days", 3)), 7))
    data = http("GET", "https://api.open-meteo.com/v1/forecast", params={
        "latitude": lat, "longitude": lon, "forecast_days": days, "timezone": "auto",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code"})
    d = data["daily"]
    return {"place": place, "days": [
        {"date": d["time"][n], "max_c": d["temperature_2m_max"][n], "min_c": d["temperature_2m_min"][n],
         "rain_mm": d["precipitation_sum"][n], "conditions": WMO.get(d["weather_code"][n], "Unknown")}
        for n in range(len(d["time"]))]}
