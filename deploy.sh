#!/bin/sh
# Copy this repo to the Pi, run the tests there, and (re)start the service.
#   ./deploy.sh              deploy and restart
#   ./deploy.sh --preview    deploy, then run the on-device preview instead
# HOST defaults to afowler@wallpi.local (mDNS; works on whatever LAN the Pi is on).
set -eu
HOST=${HOST:-afowler@wallpi.local}
DIR=af-metar-map
cd "$(dirname "$0")"

python3 -m unittest discover -s tests >/dev/null 2>&1 || { echo "tests fail here; not deploying" >&2; exit 1; }
rsync -a --delete --exclude .git --exclude __pycache__ --exclude '*.log' ./ "$HOST:$DIR/"
ssh "$HOST" "cd $DIR && python3 -m unittest discover -s tests 2>&1 | tail -1"

if [ "${1:-}" = --preview ]; then
  ssh "$HOST" "cd $DIR && DELAY=${DELAY:-0} nohup setsid sh tools/preview-on-pi.sh >/dev/null 2>&1 </dev/null &"
  echo "preview running; log: ssh $HOST cat $DIR/preview.log"
  exit 0
fi

# The service replaces the old cron-driven metar.py. Never run both.
ssh "$HOST" "set -e
  crontab -l >/dev/null 2>&1 && { crontab -l > ~/crontab.before-af-metar-map; crontab -r; echo 'removed old crontab (saved in ~/crontab.before-af-metar-map)'; } || true
  sudo pkill -f '[/]metarmap/metar[.]py' || true  # brackets: don't match this shell's own command line
  sudo cp $DIR/systemd/metarmap.service /etc/systemd/system/metarmap.service
  sudo systemctl daemon-reload
  sudo systemctl enable --quiet metarmap
  sudo systemctl restart metarmap
  sleep 8
  systemctl --no-pager --lines=8 status metarmap | sed -n '1,3p;/metarmap\\[/p'"
