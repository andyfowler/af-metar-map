"""Run with: python3 -m unittest discover -s tests   (no hardware needed)"""

import os
import unittest

from metarmap import colors, config, render, weather

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "metars-2026-12-09.xml")


class Airports(unittest.TestCase):
    def test_mapping_matches_the_original_except_two_typos(self):
        leds = config.load_airports(os.path.join(ROOT, "airports.txt"))
        with open(os.path.join(ROOT, "legacy", "airports"), newline="") as f:
            original = [x.strip() for x in f.read().split("\n")]
        self.assertEqual(len(leds), 50)
        self.assertEqual(leds[43], "NULL")
        diffs = {i: (a, b) for i, (a, b) in enumerate(zip(original, leds)) if a != b}
        self.assertEqual(diffs, {9: ("KONZ", "KOZW"), 47: ("KMRS", "KMBS")})

    def test_blank_line_is_an_error(self):
        path = os.path.join(ROOT, "tests", "blank.tmp")
        with open(path, "w") as f:
            f.write("KDTW\n\nKARB\n")
        try:
            with self.assertRaises(ValueError):
                config.load_airports(path)
        finally:
            os.remove(path)

    def test_config_loads(self):
        cfg = config.load(os.path.join(ROOT, "config.ini"))
        self.assertEqual(cfg.category_colors["MVFR"], (0, 0, 150))
        self.assertEqual(cfg.order, "RGB")
        self.assertEqual(cfg.refresh_seconds, 300)


class Parse(unittest.TestCase):
    def setUp(self):
        with open(FIXTURE, "rb") as f:
            self.r = weather.parse(f.read())

    def test_fixture(self):
        self.assertEqual(len(self.r), 48)
        self.assertEqual(self.r["KYIP"].category, "")
        self.assertEqual(self.r["KY31"].category, "LIFR")
        self.assertAlmostEqual(self.r["KDTW"].lon, -83.3312, places=3)
        self.assertFalse(any(x.lightning for x in self.r.values()))

    def test_missing_and_odd_fields(self):
        xml = b"""<response><data>
          <METAR><station_id>KAAA</station_id><flight_category></flight_category>
            <wind_speed_kt>VRB</wind_speed_kt><temp_c></temp_c></METAR>
          <METAR><flight_category>VFR</flight_category></METAR>
          <METAR><station_id>KBBB</station_id><flight_category>XYZ</flight_category>
            <wx_string>-TSRA BR</wx_string><wind_gust_kt>31</wind_gust_kt></METAR>
        </data></response>"""
        r = weather.parse(xml)
        self.assertEqual(set(r), {"KAAA", "KBBB"})
        self.assertEqual((r["KAAA"].category, r["KAAA"].wind_kt, r["KAAA"].temp_c), ("", 0, None))
        self.assertEqual(r["KBBB"].category, "")
        self.assertTrue(r["KBBB"].lightning)
        self.assertEqual(r["KBBB"].gust_kt, 31)

    def test_lightning(self):
        self.assertTrue(weather.has_lightning("VCTS", ""))
        self.assertTrue(weather.has_lightning("", "METAR KX 1Z 10SM CLR RMK AO2 LTG DSNT W"))
        self.assertFalse(weather.has_lightning("", "METAR KX 1Z 10SM RMK AO2 TSB15E30 TSNO"))
        self.assertFalse(weather.has_lightning("BR", "METAR KTTS 1Z 3SM BR"))


class Palette(unittest.TestCase):
    def test_hard_break_at_freezing(self):
        warm, cold = colors.temperature(0.1), colors.temperature(0)
        self.assertGreater(warm[0], 200)   # gold: lots of red
        self.assertLess(cold[0], 1)        # cyan: no red
        self.assertEqual(colors.temperature(None), colors.BLACK)

    def test_holds_beyond_the_ends(self):
        self.assertEqual(colors.temperature(50), colors.WARM[-1][1])
        self.assertEqual(colors.temperature(-50), colors.COLD[-1][1])


class Render(unittest.TestCase):
    def setUp(self):
        self.cfg = config.Config()

    def test_pan_ends(self):
        old, new, xs = [(100, 0, 0)] * 3, [(0, 0, 100)] * 3, [0.0, 0.5, 1.0]
        self.assertEqual(render.pan(old, new, xs, 0.0, 0.35), old)
        self.assertEqual(render.pan(old, new, xs, 0.5, 0.35), [(0, 0, 0)] * 3)
        self.assertEqual(render.pan(old, new, xs, 1.0, 0.35), new)

    def test_pan_sweeps_west_first(self):
        old, new, xs = [(100, 0, 0)] * 2, [(0, 0, 100)] * 2, [0.0, 1.0]
        mid = render.pan(old, new, xs, 0.3, 0.35)
        self.assertLess(mid[0][0], mid[1][0])

    def test_timeline(self):
        c = self.cfg
        self.assertEqual(render.timeline(0, c), ("category", None, None))
        self.assertEqual(render.timeline(122.5, c)[:2], ("category", "temperature"))
        self.assertEqual(render.timeline(130, c), ("temperature", None, None))
        self.assertEqual(render.timeline(187.5, c)[:2], ("temperature", "category"))
        self.assertEqual(render.timeline(190, c), ("category", None, None))

    def test_wind_pulse_then_pause(self):
        calm = weather.Report("KA", category="VFR", wind_kt=5)
        windy = weather.Report("KA", category="VFR", wind_kt=18)
        factors = [render.wind_factor(windy, self.cfg, t / 10, 0) for t in range(35)]
        self.assertEqual(render.wind_factor(calm, self.cfg, 1.0, 0), 1.0)
        self.assertAlmostEqual(min(factors), 0.35, places=2)   # bottom of the pulse
        self.assertEqual(factors[26:], [1.0] * 9)               # then a 1 s pause at full

    def test_positions_fill_gaps(self):
        xs = render.positions(["KA", "NULL", "KC"], {"KA": -86.0, "KC": -82.0})
        self.assertEqual(xs, [0.0, 0.5, 1.0])

    def test_unknown_station_is_dark(self):
        f = render.view_frame("category", ["KZZZ", "NULL"], {}, self.cfg, 0, [0, 1])
        self.assertEqual(f, [(0, 0, 0), (0, 0, 0)])


if __name__ == "__main__":
    unittest.main()
