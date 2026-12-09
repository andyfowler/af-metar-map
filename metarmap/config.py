"""config.ini and airports.txt."""

import configparser
import datetime
from dataclasses import dataclass, field
from typing import Dict, List

from . import colors


def load_airports(path) -> List[str]:
    """One LED per non-comment line, in strip order. 'NULL' = no airport."""
    leds = []
    with open(path) as f:
        for n, line in enumerate(f, 1):
            code = line.split("#", 1)[0].strip().upper()
            if not code:
                if line.strip() and line.lstrip().startswith("#"):
                    continue
                raise ValueError("%s:%d: blank line. Every LED needs a line; use NULL for no airport" % (path, n))
            if not code.isalnum() or not 3 <= len(code) <= 4:
                raise ValueError("%s:%d: %r is not an airport code" % (path, n, code))
            leds.append(code)
    return leds


def _hhmm(text):
    h, m = text.strip().split(":")
    return datetime.time(int(h), int(m))


@dataclass
class Config:
    led_count: int = 50
    pin: str = "D18"
    order: str = "RGB"
    brightness: float = 0.3
    fps: float = 30.0
    on_time: datetime.time = datetime.time(7, 0)
    off_time: datetime.time = datetime.time(22, 5)
    url: str = "https://aviationweather.gov/api/data/metar?format=xml&ids={ids}"
    user_agent: str = "af-metar-map"
    refresh_seconds: float = 300
    retry_seconds: float = 60
    stale_seconds: float = 1800
    category_seconds: float = 120
    temperature_seconds: float = 60
    transition_seconds: float = 5
    pan_edge: float = 0.35
    pan_direction: str = "west-to-east"
    wind_pulse: bool = True
    wind_knots: int = 15
    strong_wind_knots: int = 25
    wind_depth: float = 0.65
    strong_wind_depth: float = 0.85
    wind_pause: float = 1.0
    lightning: bool = True
    temperature_level: float = 0.55
    category_colors: Dict[str, tuple] = field(default_factory=lambda: {
        "VFR": (0, 100, 0), "MVFR": (0, 0, 150), "IFR": (100, 0, 0), "LIFR": (100, 0, 100)})
    lightning_color: tuple = (205, 215, 225)


def load(path) -> Config:
    p = configparser.ConfigParser(inline_comment_prefixes=("#", ";"))
    with open(path) as f:
        p.read_file(f)
    c = Config()
    if p.has_section("leds"):
        s = p["leds"]
        c.led_count = s.getint("count", c.led_count)
        c.pin = s.get("pin", c.pin)
        c.order = s.get("order", c.order).upper()
        c.brightness = s.getfloat("brightness", c.brightness)
        c.fps = s.getfloat("fps", c.fps)
    if p.has_section("schedule"):
        s = p["schedule"]
        c.on_time = _hhmm(s.get("on", "07:00"))
        c.off_time = _hhmm(s.get("off", "22:05"))
    if p.has_section("weather"):
        s = p["weather"]
        c.url = s.get("url", c.url)
        c.user_agent = s.get("user_agent", c.user_agent)
        c.refresh_seconds = s.getfloat("refresh_minutes", c.refresh_seconds / 60) * 60
        c.retry_seconds = s.getfloat("retry_seconds", c.retry_seconds)
        c.stale_seconds = s.getfloat("stale_minutes", c.stale_seconds / 60) * 60
    if p.has_section("views"):
        s = p["views"]
        c.category_seconds = s.getfloat("category_seconds", c.category_seconds)
        c.temperature_seconds = s.getfloat("temperature_seconds", c.temperature_seconds)
        c.transition_seconds = s.getfloat("transition_seconds", c.transition_seconds)
        c.pan_edge = s.getfloat("pan_edge", c.pan_edge)
        c.pan_direction = s.get("pan_direction", c.pan_direction)
        c.temperature_level = s.getfloat("temperature_level", c.temperature_level)
    if p.has_section("wind"):
        s = p["wind"]
        c.wind_pulse = s.getboolean("pulse", c.wind_pulse)
        c.wind_knots = s.getint("knots", c.wind_knots)
        c.strong_wind_knots = s.getint("strong_knots", c.strong_wind_knots)
        c.wind_depth = s.getfloat("depth", c.wind_depth)
        c.strong_wind_depth = s.getfloat("strong_depth", c.strong_wind_depth)
        c.wind_pause = s.getfloat("pause_seconds", c.wind_pause)
    if p.has_section("lightning"):
        c.lightning = p["lightning"].getboolean("flash", c.lightning)
        if "color" in p["lightning"]:
            c.lightning_color = colors.parse_hex(p["lightning"]["color"])
    if p.has_section("colors"):
        for cat in c.category_colors:
            if cat.lower() in p["colors"]:
                c.category_colors[cat] = colors.parse_hex(p["colors"][cat.lower()])
    if c.pan_direction not in ("west-to-east", "east-to-west"):
        raise ValueError("pan_direction must be west-to-east or east-to-west")
    return c
