"""Reports -> LED frames. Pure functions: no hardware and no clock, so they run
in tests on any machine. A frame is a list of (r, g, b) floats, one per LED,
before global brightness.
"""

import math
import random

from . import colors
from .colors import BLACK

CATEGORY, TEMPERATURE = "category", "temperature"


def positions(leds, lons):
    """West-to-east position of each LED, 0.0-1.0, from longitudes.

    lons maps station -> longitude. LEDs without one (NULL, never reported)
    take the average of their nearest known neighbours in strip order.
    """
    raw = [lons.get(code) if code != "NULL" else None for code in leds]
    known = [i for i, v in enumerate(raw) if v is not None]
    if not known:
        n = max(len(leds) - 1, 1)
        return [i / n for i in range(len(leds))]
    filled = []
    for i, v in enumerate(raw):
        if v is None:
            before = [raw[k] for k in known if k < i][-1:]
            after = [raw[k] for k in known if k > i][:1]
            near = before + after
            v = sum(near) / len(near)
        filled.append(v)
    lo, hi = min(filled), max(filled)
    span = (hi - lo) or 1.0
    return [(v - lo) / span for v in filled]


def wind_factor(report, cfg, t, x):
    """Brightness multiplier for a slow pulse; 1.0 when calm.

    Each pulse dims and recovers, then holds at full brightness for
    cfg.wind_pause seconds. Deeper and quicker at strong_wind_knots. The
    pulses drift west to east across the state rather than all in step.
    """
    if not cfg.wind_pulse:
        return 1.0
    wind = max(report.wind_kt, report.gust_kt)
    if wind >= cfg.strong_wind_knots:
        depth, pulse = cfg.strong_wind_depth, 1.6
    elif wind >= cfg.wind_knots:
        depth, pulse = cfg.wind_depth, 2.5
    else:
        return 1.0
    cycle = pulse + cfg.wind_pause
    u = (t - x * cycle * 0.5) % cycle
    if u >= pulse:
        return 1.0
    return 1.0 - depth * (0.5 - 0.5 * math.cos(2 * math.pi * u / pulse))


def lightning_flash(i, t):
    """A quick double flicker at a random moment in each 4 s, per LED."""
    bucket = int(t // 4)
    rng = random.Random(i * 7919 + bucket * 104729)
    dt = (t % 4) - rng.uniform(0.2, 3.4)
    return 0 <= dt < 0.07 or 0.16 <= dt < 0.24


def category_color(report, cfg, t, x, i):
    base = cfg.category_colors.get(report.category)
    if base is None:
        return BLACK
    if cfg.lightning and report.lightning and lightning_flash(i, t):
        return cfg.lightning_color
    return colors.scale(base, wind_factor(report, cfg, t, x))


def temperature_color(report, cfg):
    return colors.scale(colors.temperature(report.temp_c), cfg.temperature_level)


def view_frame(view, leds, reports, cfg, t, xs):
    frame = []
    for i, code in enumerate(leds):
        report = reports.get(code)
        if report is None:
            frame.append(BLACK)
        elif view == CATEGORY:
            frame.append(category_color(report, cfg, t, xs[i], i))
        else:
            frame.append(temperature_color(report, cfg))
    return frame


def _clamp(v):
    return 0.0 if v < 0 else 1.0 if v > 1 else v


def pan(old, new, xs, progress, edge, east_to_west=False):
    """Transition: a soft-edged band of darkness sweeps across the state,
    taking the old view out, then sweeps again bringing the new view in.

    progress 0 = all old, 0.5 = all dark, 1 = all new. Fades are squared so
    they look even to the eye rather than dropping off at the end.
    """
    out = []
    for c_old, c_new, x in zip(old, new, xs):
        if east_to_west:
            x = 1.0 - x
        if progress < 0.5:
            front = -edge + progress * 2 * (1 + edge)
            f, c = _clamp((x - front) / edge), c_old
        else:
            front = (progress - 0.5) * 2 * (1 + edge)
            f, c = _clamp((front - x) / edge), c_new
        out.append(colors.scale(c, f * f))
    return out


def timeline(elapsed, cfg):
    """Where the view cycle is: (view, None, None) while a view shows, or
    (from_view, to_view, progress) during a transition."""
    steps = [(CATEGORY, cfg.category_seconds), ("to-" + TEMPERATURE, cfg.transition_seconds),
             (TEMPERATURE, cfg.temperature_seconds), ("to-" + CATEGORY, cfg.transition_seconds)]
    e = elapsed % sum(s for _, s in steps)
    for name, length in steps:
        if e < length:
            if name.startswith("to-"):
                to = name[3:]
                return (CATEGORY if to == TEMPERATURE else TEMPERATURE), to, e / length
            return name, None, None
        e -= length
    return CATEGORY, None, None


def frame_at(elapsed, leds, reports, cfg, xs):
    a, b, progress = timeline(elapsed, cfg)
    if b is None:
        return view_frame(a, leds, reports, cfg, elapsed, xs)
    return pan(view_frame(a, leds, reports, cfg, elapsed, xs),
               view_frame(b, leds, reports, cfg, elapsed, xs),
               xs, progress, cfg.pan_edge, cfg.pan_direction == "east-to-west")
