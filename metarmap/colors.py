"""Colours. Every colour in this program is (r, g, b), 0-255, in true RGB order.

The strip's own byte order is set once, in config.ini ([leds] order), and only
the LED driver deals with it.
"""

import math

Color = tuple  # (r, g, b)

BLACK = (0, 0, 0)

# Temperature palette: two ramps that meet at 0 C with a hard break, so a light
# is plainly either above freezing (warm side) or at/below it (cold side).
# (degrees C, colour). Beyond the last stop the colour holds.
WARM = [(0, (255, 200, 0)), (6, (255, 150, 0)), (12, (255, 100, 0)),
        (20, (255, 45, 0)), (28, (255, 0, 0))]
COLD = [(0, (0, 230, 255)), (-5, (0, 140, 255)), (-10, (40, 40, 255)),
        (-16, (120, 0, 255)), (-22, (190, 0, 235)), (-28, (255, 0, 190))]


def parse_hex(text):
    """'#00ff00' or '0,255,0' -> (0, 255, 0)."""
    text = text.strip()
    if text.startswith("#"):
        h = text[1:]
        if len(h) != 6:
            raise ValueError("colour must be #rrggbb: %r" % text)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    parts = [int(p) for p in text.split(",")]
    if len(parts) != 3 or not all(0 <= p <= 255 for p in parts):
        raise ValueError("colour must be r,g,b (0-255): %r" % text)
    return tuple(parts)


def lerp(a, b, f):
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def scale(c, f):
    return tuple(x * f for x in c)


def _ramp(stops, t):
    if abs(t) >= abs(stops[-1][0]):
        return stops[-1][1]
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if abs(t0) <= abs(t) <= abs(t1):
            return lerp(c0, c1, (t - t0) / (t1 - t0))
    return stops[0][1]


def temperature(t_c):
    """Colour for a temperature in C. Exactly 0 counts as freezing."""
    if t_c is None or (isinstance(t_c, float) and math.isnan(t_c)):
        return BLACK
    return _ramp(WARM, t_c) if t_c > 0 else _ramp(COLD, t_c)
