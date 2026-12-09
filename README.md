# af-metar-map

A framed Michigan sectional chart with an LED at each of 49 airports, driven
by a Raspberry Pi Zero W (`wallpi`). Every few minutes it alternates between
two views:

- **Flight category, 2 minutes.** Green VFR, blue MVFR, red IFR, magenta
  LIFR. Windy airports pulse slowly, dimming and recovering with a pause
  between pulses (from 15 kt, sustained or gust), deeper and quicker from
  25 kt. Thunderstorms and lightning flicker white.
- **Temperature, 1 minute.** Gold through orange to red above 0 °C (red
  from 28 °C); ice cyan through blue and violet to magenta-purple at or below
  it (from −28 °C). The hard break at 0 °C shows
  at a glance which places are freezing.

Between the views, a soft-edged band of darkness sweeps across the state from
west to east, taking one view out and bringing the next in (5 s).

The lights are on 07:00–22:05 local time. If no weather has been fetched for
30 minutes, they go off rather than show old weather. LEDs with no report, or
a report without a flight category (often a missing visibility), stay dark.

## Files

| file | what |
|---|---|
| `airports.txt` | **the light map**: line order is the LED index (first line = LED 0) |
| `config.ini` | every setting: colours, timings, brightness, hours, thresholds |
| `metarmap/` | the program (Python 3.9, stdlib + Adafruit NeoPixel) |
| `systemd/metarmap.service` | runs it at boot, restarts it if it dies |
| `deploy.sh` | copy to the Pi, test there, restart (`--preview` for a demo) |
| `tests/` | `python3 -m unittest discover -s tests`, no hardware needed |
| `legacy/` | the prueker/METARMap 1.6.3 setup found on the card, for reference |

## The light map

`airports.txt` is the one thing that can't be rebuilt from anywhere else.
Never delete a line: change it to `NULL` instead, or every LED after it shifts
by one. A test checks it against the original, `legacy/airports`; the only
differences are two typos fixed on 2026-12-09: LED 9 `KONZ`→`KOZW` (Howell)
and LED 47 `KMRS`→`KMBS` (Saginaw). LED 43 has no airport.

## The Pi

- Raspberry Pi Zero W, Raspberry Pi OS Bullseye (Debian 11, 32-bit),
  hostname `wallpi`, user `afowler` (SSH key only), time
  zone America/Detroit. Strip on GPIO 18, 50 × WS2811, **RGB** byte order.
- Wi-Fi: `/etc/wpa_supplicant/wpa_supplicant.conf` lists the networks it
  joins. To add a network without a screen, drop a full
  `wpa_supplicant.conf` on the SD card's boot partition. It replaces the
  existing one at next boot, so list every network. Network names and
  passwords stay out of this repo.
- Logs: `journalctl -u metarmap -f`. One line per fetch (which airports had
  no report or no category), and frame timing every 10 minutes.
- **OS status:** fully updated on 2026-12-09 to Bullseye's last packages
  (Debian 11 LTS ended August 2026; the Raspberry Pi kernel is frozen at
  6.1.21). Nothing more will come, so the next step is a fresh install of
  current 32-bit Raspberry Pi OS on a new card, with the LED libraries in a
  virtual environment.
- SSH is key-only (`/etc/ssh/sshd_config.d/10-key-only.conf`), with no root
  login.
- Python libraries were installed system-wide with `sudo pip3`
  (adafruit-circuitpython-neopixel, Adafruit-Blinka, rpi-ws281x).

## Changing things

Edit `config.ini` or `airports.txt` here, then `./deploy.sh`. To try a change
without committing to it, `./deploy.sh --preview`: a red/green/blue check, the
temperature palette spread across the state, then a shortened cycle with
made-up wind and lightning at Grand Rapids, Muskegon, Lansing, Kalamazoo and
Benton Harbor. Afterwards whatever ran before takes over again.

Weather comes from `aviationweather.gov/api/data/metar` (XML). The old
`cgi-bin/data/dataserver.php` endpoint that METARMap used is gone (404).
