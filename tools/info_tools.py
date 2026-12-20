"""Handy free tools that need no API key: weather, prayer times, maths, currency and Wikipedia."""
from __future__ import annotations

import ast
import json
import math
import operator
import os
import re
import urllib.request
from typing import Any
from urllib.parse import quote, urlencode

from security.permissions import Risk

DEFAULT_CITY = "Bahawalpur"


def default_city() -> str:
    return os.getenv("JARVIS_CITY", "").strip() or DEFAULT_CITY


def _get_json(url: str, timeout: float = 15.0) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": "JARVIS/2.0", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _fail(what: str, exc: Exception) -> str:
    return f"{what} service failed ({type(exc).__name__}). Try again in a moment, or use web_search."


# ------------------------------------------------------------------ weather
def _sky(code: Any) -> str:
    try:
        code = int(code)
    except (TypeError, ValueError):
        return "unknown"
    if code == 0:
        return "clear sky"
    if code in (1, 2, 3):
        return "partly cloudy" if code < 3 else "overcast"
    if code in (45, 48):
        return "fog"
    if 51 <= code <= 57:
        return "drizzle"
    if 61 <= code <= 67 or 80 <= code <= 82:
        return "rain"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    if code >= 95:
        return "thunderstorm"
    return "unknown"


def weather(city: str = "") -> str:
    place = (str(city).strip() or default_city()).split(",")[0].strip()
    try:
        geo = _get_json("https://geocoding-api.open-meteo.com/v1/search?"
                        + urlencode({"name": place, "count": 1, "language": "en", "format": "json"}))
        hits = geo.get("results") or []
        if not hits:
            return f"City '{place}' was not found. Try another spelling."
        hit = hits[0]
        data = _get_json("https://api.open-meteo.com/v1/forecast?" + urlencode({
            "latitude": hit["latitude"], "longitude": hit["longitude"], "timezone": "auto", "forecast_days": 3,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        }))
    except Exception as exc:
        return _fail("Weather", exc)
    cur, daily = data.get("current") or {}, data.get("daily") or {}
    lines = [f"Weather in {hit.get('name', place)}, {hit.get('country', '')}: {_sky(cur.get('weather_code'))}, "
             f"{cur.get('temperature_2m')} C (feels like {cur.get('apparent_temperature')} C), "
             f"humidity {cur.get('relative_humidity_2m')}%, wind {cur.get('wind_speed_10m')} km/h."]
    days, low, high, rain = (daily.get(k) or [] for k in ("time", "temperature_2m_min", "temperature_2m_max",
                                                        "precipitation_probability_max"))
    for i, day in enumerate(days[:3]):
        pick = lambda seq: seq[i] if i < len(seq) else "?"  # noqa: E731
        lines.append(f"{day}: {pick(low)} to {pick(high)} C, rain chance {pick(rain)}%")
    return "\n".join(lines)


# ------------------------------------------------------------------ prayer times
def prayer_times(city: str = "", country: str = "Pakistan") -> str:
    place = (str(city).strip() or default_city()).split(",")[0].strip()
    try:
        data = _get_json("https://api.aladhan.com/v1/timingsByCity?"
                         + urlencode({"city": place, "country": country or "Pakistan", "method": 1, "school": 1}))
        timings = data["data"]["timings"]
        date = (data["data"].get("date") or {}).get("readable", "today")
    except Exception as exc:
        return _fail("Prayer times", exc)
    names = ("Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha")
    body = ", ".join(f"{n} {str(timings.get(n, '?'))[:5]}" for n in names)
    return f"Prayer times for {place} on {date} (Karachi method, Hanafi Asr): {body}"


# ------------------------------------------------------------------ calculator (safe: no eval)
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_FUNCS = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan, "log": math.log,
          "log10": math.log10, "abs": abs, "round": round, "min": min, "max": max, "floor": math.floor,
          "ceil": math.ceil}
_CONSTS = {"pi": math.pi, "e": math.e}
_MAX_EXPONENT = 1000
_MAX_BITS = 4000


def _eval(node: ast.AST) -> Any:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _eval(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (
            abs(right) > _MAX_EXPONENT or (isinstance(left, int) and left.bit_length() * abs(right) > _MAX_BITS)
        ):
            raise ValueError("number too large")
        return _BIN[type(node.op)](left, right)
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS
            and not node.keywords and len(node.args) <= 3):
        return _FUNCS[node.func.id](*[_eval(arg) for arg in node.args])
    raise ValueError("unsupported expression")


def calculate(expression: str) -> str:
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", str(expression).strip()).replace("^", "**")  # 1,000 -> 1000
    if not text or len(text) > 200:
        return "Give a maths expression (max 200 characters), for example: 15% of 2400 is 0.15*2400"
    try:
        result = _eval(ast.parse(text, mode="eval"))
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError):
        return "I could not calculate that. Use numbers, + - * / ** % and functions like sqrt(), round()."
    if isinstance(result, float) and result.is_integer() and abs(result) < 1e15:
        result = int(result)
    elif isinstance(result, float):
        result = round(result, 10)
    return f"{text} = {result}"


# ------------------------------------------------------------------ currency
def convert_currency(amount: Any, from_currency: str, to_currency: str) -> str:
    try:
        value = float(str(amount).replace(",", ""))
    except ValueError:
        return "The amount must be a number."
    src, dst = str(from_currency).strip().upper(), str(to_currency).strip().upper()
    if len(src) != 3 or len(dst) != 3 or not (src + dst).isalpha():
        return "Use 3-letter currency codes, for example USD and PKR."
    try:
        data = _get_json(f"https://open.er-api.com/v6/latest/{src}")
        rate = float(data["rates"][dst])
        stamp = str(data.get("time_last_update_utc", ""))[:16]
    except Exception as exc:
        return _fail("Currency", exc)
    return f"{value:g} {src} = {value * rate:,.2f} {dst} (1 {src} = {rate:,.4f} {dst}; rates updated {stamp}; source: open.er-api.com)"


# ------------------------------------------------------------------ Wikipedia
def wiki(topic: str, lang: str = "en") -> str:
    language = lang if lang in ("en", "ur", "hi", "ar") else "en"
    query = str(topic).strip()
    if not query:
        return "Give a topic."
    try:
        found = _get_json(f"https://{language}.wikipedia.org/w/api.php?"
                          + urlencode({"action": "opensearch", "search": query, "limit": 1, "format": "json"}))
        titles = found[1]
        if not titles:
            return "No Wikipedia article found. Try web_search."
        page = _get_json(f"https://{language}.wikipedia.org/api/rest_v1/page/summary/"
                         + quote(titles[0].replace(" ", "_"), safe=""))
    except Exception as exc:
        return _fail("Wikipedia", exc)
    url = ((page.get("content_urls") or {}).get("desktop") or {}).get("page", "")
    return f"{page.get('title', titles[0])}\n{page.get('extract', '')}\n{url}".strip()


def register_info_tools(registry: Any) -> None:
    registry.register("weather", "Current weather and 3-day forecast. args: city (optional, default is the user's city)",
                      Risk.LOW, weather)
    registry.register("prayer_times", "Today's prayer (namaz) times. args: city (optional), country (optional)",
                      Risk.LOW, prayer_times)
    registry.register("calculate", "Exact maths. args: expression, e.g. 0.15*2400 or sqrt(144)+2^3",
                      Risk.LOW, calculate)
    registry.register("convert_currency", "Live currency conversion. args: amount, from_currency, to_currency (e.g. USD, PKR)",
                      Risk.LOW, convert_currency)
    registry.register("wiki", "Wikipedia summary of a person, place or thing. args: topic, lang ('en' or 'ur')",
                      Risk.LOW, wiki)
