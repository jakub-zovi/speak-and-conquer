#!/usr/bin/env bash
# Speak & Conquer: scripted demo for screen recording.
# Sends spoken-style orders to the companion as text, so the real pipeline runs
# (game state -> LLM -> orders -> in-game voice panel); only speech-to-text is skipped.
#
#   VOICE=0 scripts/play.sh      # in one terminal: game + companion, no mic
#   scripts/demo.sh [delay]      # in another: start recording, then this (default delay 3s)
set -uo pipefail
API="${API:-http://localhost:8000}"
DELAY="${1:-3}"

if ! curl -s --max-time 1 "$API/api/info" >/dev/null; then
  echo "Companion not reachable at $API. Start the game first: VOICE=0 scripts/play.sh" >&2
  exit 1
fi

# order | seconds to wait afterwards
ORDERS=(
  "Build five infantry units and three light tanks.|12"
  "Set the rally point in front of the war factory.|6"
  "Send all tanks to attack the enemy ore refinery.|10"
  "Infantry, flank to the right and follow the tanks.|10"
  "Build two more harvesters.|6"
)

echo "Starting in ${DELAY}s..."
sleep "$DELAY"

for entry in "${ORDERS[@]}"; do
  text="${entry%|*}"; pause="${entry##*|}"
  echo "YOU: $text"
  body=$(printf '{"text": "%s"}' "$text")
  curl -s --max-time 60 -X POST -H 'Content-Type: application/json' -d "$body" "$API/api/command" || echo "(order failed, continuing)"
  echo
  sleep "$pause"
done
echo "Demo done."
