#!/bin/sh
# Runs ON the Pi: pause whatever drives the LEDs, run `metarmap --preview`,
# then put things back. Detached from SSH, so a dropped connection can't leave
# the map dark:  nohup setsid sh tools/preview-on-pi.sh >/dev/null 2>&1 &
cd "$(dirname "$0")/.." || exit 1
LOG=preview.log
: > "$LOG"
sleep "${DELAY:-0}"

had_service=no
if systemctl is-active --quiet metarmap 2>/dev/null; then
  had_service=yes
  sudo systemctl stop metarmap
fi
crontab -l > /tmp/metarmap-crontab.bak 2>/dev/null && crontab -r
sudo pkill -f '[/]metarmap/metar[.]py' 2>/dev/null
sudo pkill -f '[/]metarmap/pixelsoff[.]py' 2>/dev/null
sleep 1

sudo timeout 180 /usr/bin/python3 -m metarmap --preview >> "$LOG" 2>&1
echo "preview exit $?" >> "$LOG"

if [ -s /tmp/metarmap-crontab.bak ]; then
  crontab /tmp/metarmap-crontab.bak
  [ -x /bin/sh ] && /bin/sh "$HOME/metarmap/refresh.sh"
fi
[ "$had_service" = yes ] && sudo systemctl start metarmap
echo "restored" >> "$LOG"
