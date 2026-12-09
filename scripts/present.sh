#!/usr/bin/env bash
# Speak & Conquer: start the presentation server and open the deck full screen in Chrome.
#   PORT=8100 (default)
# Keys in the deck: → / Space / PageDown next, ← / PageUp back, F full screen.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${PORT:-8100}"
URL="http://localhost:$PORT/"

PORT="$PORT" python3 "$ROOT/presentation/server.py" & srv=$!
trap 'kill $srv 2>/dev/null' EXIT INT TERM
for _ in $(seq 50); do curl -s --max-time 1 "$URL" >/dev/null && break; sleep 0.1; done

if [ -d "/Applications/Google Chrome.app" ]; then
  # Separate profile so the app-mode and full-screen flags apply even if Chrome is already open.
  open -na "Google Chrome" --args --app="$URL" --start-fullscreen --no-first-run \
    --autoplay-policy=no-user-gesture-required --user-data-dir="${TMPDIR:-/tmp}/speak-and-conquer-deck"
else
  open "$URL"
fi
echo "Presenting on $URL (Ctrl-C to stop)"
wait $srv
