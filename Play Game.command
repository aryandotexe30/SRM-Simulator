#!/bin/bash
# Starts a local web server for Open City and opens it in your browser.
cd "$(dirname "$0")/web" || exit 1
PORT=8765
while lsof -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; do PORT=$((PORT+1)); done
echo "Open City running at http://localhost:$PORT  (close this window to stop)"
( sleep 1; open "http://localhost:$PORT/" ) &
exec python3 serve.py $PORT
