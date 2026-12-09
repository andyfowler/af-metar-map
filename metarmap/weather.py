"""Fetch and parse METARs from aviationweather.gov.

Every field is optional in practice: reports arrive with no flight category
(no visibility reported), 'VRB' wind directions, '10+' visibilities, missing
temperatures. Parsing never raises for one bad station; it skips the field.
"""

import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Dict, Iterable, Optional

CATEGORIES = ("VFR", "MVFR", "IFR", "LIFR")


@dataclass
class Report:
    station: str
    category: str = ""          # one of CATEGORIES, or "" when not given
    temp_c: Optional[float] = None
    wind_kt: int = 0
    gust_kt: int = 0
    lightning: bool = False     # thunderstorm in present weather, or LTG in remarks
    lat: Optional[float] = None
    lon: Optional[float] = None
    raw: str = ""


def _text(el, tag):
    child = el.find(tag)
    if child is None or child.text is None:
        return ""
    return child.text.strip()


def _num(text):
    try:
        return float(text.replace("+", ""))
    except (ValueError, AttributeError):
        return None


def has_lightning(wx_string, raw):
    """Thunderstorm (TS, VCTS, TSRA...) in present weather, or LTG in remarks.

    Remarks like TSB15E30 (storm began and ended) and TSNO (sensor out) are not
    current weather, so only the present-weather group counts for TS.
    """
    if any("TS" in token for token in wx_string.upper().split()):
        return True
    upper = raw.upper()
    remarks = upper.split(" RMK ", 1)[1] if " RMK " in upper else ""
    return any(token.startswith("LTG") for token in remarks.split())


def parse(content) -> Dict[str, Report]:
    root = ET.fromstring(content)
    reports = {}
    for metar in root.iter("METAR"):
        station = _text(metar, "station_id")
        if not station:
            continue
        category = _text(metar, "flight_category").upper()
        wind = _num(_text(metar, "wind_speed_kt"))
        gust = _num(_text(metar, "wind_gust_kt"))
        raw = _text(metar, "raw_text")
        reports[station] = Report(
            station=station,
            category=category if category in CATEGORIES else "",
            temp_c=_num(_text(metar, "temp_c")),
            wind_kt=int(wind) if wind is not None else 0,
            gust_kt=int(gust) if gust is not None else 0,
            lightning=has_lightning(_text(metar, "wx_string"), raw),
            lat=_num(_text(metar, "latitude")),
            lon=_num(_text(metar, "longitude")),
            raw=raw,
        )
    return reports


def fetch(url_template: str, stations: Iterable[str], user_agent: str, timeout: float = 20) -> bytes:
    url = url_template.format(ids=",".join(stations))
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()
