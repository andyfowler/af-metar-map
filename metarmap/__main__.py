"""Run the map: python3 -m metarmap [--config config.ini] [--preview]

Runs as root (the LED driver needs /dev/mem). One process draws continuously;
a background thread fetches the weather, so a slow or failed fetch never stalls
the animation. The last good weather is kept until it is stale_minutes old.
"""

import argparse
import dataclasses
import datetime
import os
import signal
import threading
import time

from . import config as configmod
from . import render, weather
from .colors import BLACK

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def log(*args):
    print(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), *args, flush=True)


class Strip:
    """The LED strip. Applies global brightness and skips unchanged frames."""

    def __init__(self, cfg):
        import board
        import neopixel
        self.brightness = cfg.brightness
        self.px = neopixel.NeoPixel(getattr(board, cfg.pin), cfg.led_count, brightness=1.0,
                                    auto_write=False, pixel_order=getattr(neopixel, cfg.order))
        self.last = None

    def show(self, frame):
        out = [tuple(max(0, min(255, int(round(v * self.brightness)))) for v in c) for c in frame]
        out += [(0, 0, 0)] * (len(self.px) - len(out))
        if out == self.last:
            return
        for i, c in enumerate(out[:len(self.px)]):
            self.px[i] = c
        self.px.show()
        self.last = out

    def fill(self, rgb, seconds=0):
        self.last = None
        self.px.brightness = 1.0
        self.px.fill(tuple(int(v * self.brightness) for v in rgb))
        self.px.show()
        time.sleep(seconds)

    def off(self):
        self.show([BLACK] * len(self.px))


class Weather(threading.Thread):
    def __init__(self, cfg, leds, active):
        super().__init__(daemon=True)
        self.cfg, self.stations, self.active = cfg, [c for c in leds if c != "NULL"], active
        self.lock = threading.Lock()
        self.reports, self.lons, self.updated = {}, {}, None
        self.stop = threading.Event()

    def snapshot(self):
        with self.lock:
            return self.reports, dict(self.lons), self.updated

    def run(self):
        while not self.stop.is_set():
            if not self.active():
                self.stop.wait(30)
                continue
            try:
                reports = weather.parse(weather.fetch(self.cfg.url, self.stations, self.cfg.user_agent))
                missing = [s for s in self.stations if s not in reports]
                no_cat = sorted(s for s, r in reports.items() if not r.category)
                with self.lock:
                    self.reports = reports
                    self.lons.update({s: r.lon for s, r in reports.items() if r.lon is not None})
                    self.updated = time.monotonic()
                log("weather: %d reports; none for %s; no category for %s"
                    % (len(reports), ",".join(missing) or "-", ",".join(no_cat) or "-"))
                self.stop.wait(self.cfg.refresh_seconds)
            except Exception as e:  # network, HTTP, XML: keep the last good data
                log("weather: fetch failed: %r" % e)
                self.stop.wait(self.cfg.retry_seconds)


def on_hours(cfg, now=None):
    t = (now or datetime.datetime.now()).time()
    if cfg.on_time <= cfg.off_time:
        return cfg.on_time <= t < cfg.off_time
    return t >= cfg.on_time or t < cfg.off_time


DEMO = {  # --preview only: weather today's skies won't show
    "KGRR": {"wind_kt": 17},
    "KMKG": {"wind_kt": 16, "gust_kt": 22},
    "KLAN": {"wind_kt": 22, "gust_kt": 31},
    "KAZO": {"lightning": True},
    "KBEH": {"lightning": True},
}


def with_demo(reports):
    out = dict(reports)
    for s, changes in DEMO.items():
        if s in out:
            out[s] = dataclasses.replace(out[s], **changes)
    return out


def run(cfg, leds, strip, wx, stop, duration=None, demo=False, ignore_schedule=False):
    period = 1.0 / cfg.fps
    start = time.monotonic()
    shown, intro_from = False, None
    frames, busy, slow, report_at = 0, 0.0, 0, start + 600

    def report_timing():
        if frames:
            log("frames: %d, average %.1f ms, %d over the %.0f ms budget"
                % (frames, busy / frames * 1000, slow, period * 1000))

    while not stop.is_set():
        tick = time.monotonic()
        elapsed = tick - start
        if duration is not None and elapsed >= duration:
            break
        if tick >= report_at:
            report_timing()
            frames, busy, slow, report_at = 0, 0.0, 0, tick + 600
        reports, lons, updated = wx.snapshot()
        fresh = updated is not None and tick - updated < cfg.stale_seconds
        if not ((ignore_schedule or on_hours(cfg)) and fresh):
            if shown:
                log("lights off: %s" % ("schedule" if fresh else "no fresh weather"))
            shown, intro_from = False, None
            strip.off()
            stop.wait(1.0)
            continue
        if demo:
            reports = with_demo(reports)
        xs = render.positions(leds, lons)
        if not shown:
            shown, intro_from = True, elapsed
            log("lights on")
        frame = render.frame_at(elapsed, leds, reports, cfg, xs)
        if intro_from is not None:  # first light: the second half of a pan, in from black
            p = 0.5 + (elapsed - intro_from) / cfg.transition_seconds / 2
            if p >= 1:
                intro_from = None
            else:
                frame = render.pan([BLACK] * len(leds), frame, xs, p, cfg.pan_edge,
                                   cfg.pan_direction == "east-to-west")
        strip.show(frame)
        spent = time.monotonic() - tick
        frames, busy = frames + 1, busy + spent
        slow += spent > period
        stop.wait(max(0.0, period - spent))
    report_timing()


def preview(cfg, leds, strip, wx, stop):
    log("preview: red, green, blue for 3 s each")
    for rgb in ((150, 0, 0), (0, 150, 0), (0, 0, 150)):
        if stop.is_set():
            return
        strip.fill(rgb, 3)
    strip.off()
    for _ in range(60):
        if wx.snapshot()[2] is not None or stop.is_set():
            break
        time.sleep(0.5)
    reports, lons, _ = wx.snapshot()
    xs = render.positions(leds, lons)
    log("preview: temperature palette, -28 C in the west to +30 C in the east, 20 s")
    temps = [-28 + 58 * x for x in xs]
    fake = {code: weather.Report(code, temp_c=round(t)) for code, t in zip(leds, temps) if code != "NULL"}
    strip.show(render.view_frame(render.TEMPERATURE, leds, fake, cfg, 0, xs))
    stop.wait(20)
    log("preview: the real cycle, shortened to 20 s per view, with demo wind and lightning")
    short = dataclasses.replace(cfg, category_seconds=20, temperature_seconds=20)
    run(short, leds, strip, wx, stop, duration=2 * (20 + cfg.transition_seconds) + 5, demo=True,
        ignore_schedule=True)


def main():
    ap = argparse.ArgumentParser(prog="metarmap")
    ap.add_argument("--config", default=os.path.join(HERE, "config.ini"))
    ap.add_argument("--airports", default=os.path.join(HERE, "airports.txt"))
    ap.add_argument("--preview", action="store_true", help="colour test, palette, then a short demo cycle")
    args = ap.parse_args()

    cfg = configmod.load(args.config)
    leds = configmod.load_airports(args.airports)
    if len(leds) > cfg.led_count:
        raise SystemExit("airports.txt has %d LEDs but [leds] count is %d" % (len(leds), cfg.led_count))
    log("metarmap: %d LEDs, %d airports" % (len(leds), sum(c != "NULL" for c in leds)))

    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: stop.set())
    strip = Strip(cfg)
    wx = Weather(cfg, leds, active=lambda: args.preview or on_hours(cfg, datetime.datetime.now() + datetime.timedelta(minutes=10)))
    wx.start()
    try:
        if args.preview:
            preview(cfg, leds, strip, wx, stop)
        else:
            run(cfg, leds, strip, wx, stop)
    finally:
        wx.stop.set()
        strip.off()
        log("stopped; LEDs off")


if __name__ == "__main__":
    main()
