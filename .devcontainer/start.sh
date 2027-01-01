#!/bin/sh
# start.sh - start the stack and the console each time the codespace starts.
#
# The console starts even when the stack has a problem, because its Overview
# screen shows which part is not answering.
#
# Author: Colile

CONSOLE=http://127.0.0.1:8010/health/live
LOG=/tmp/sentinel-console.log

sh "$(dirname "$0")/wait-for-docker.sh" || exit 1
cd "$(dirname "$0")/../c_sentinel-ir" || exit 1

python scripts/manage.py --quiet start
result=$?

if ! curl --silent --fail --output /dev/null "$CONSOLE"; then
  setsid nohup .venv/bin/python -m console.main > "$LOG" 2>&1 < /dev/null &
fi
if ! curl --silent --fail --output /dev/null --retry 30 --retry-delay 1 --retry-all-errors "$CONSOLE"; then
  echo "Error: the console did not start. See $LOG"
  exit 1
fi
echo "Console: open port 8010 in the Ports tab"
exit $result
