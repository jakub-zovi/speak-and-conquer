#!/usr/bin/env bash
# Speak & Conquer: start the voice helpers in the background and launch the game.
#   MAP=speak-and-conquer-snow (default) | speak-and-conquer
#   WAKE_WORD=commander        only act on sentences starting with "commander" (default: off)
#   VOICE=0                    don't start the mic helper (type/curl orders instead)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOGS="$ROOT/logs"; mkdir -p "$LOGS"
export DOTNET_ROOT="${DOTNET_ROOT:-$HOME/.dotnet}" PATH="$HOME/.dotnet:$PATH"
MAP="${MAP:-speak-and-conquer-snow}"

pids=()
cleanup() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null; done; }
trap cleanup EXIT INT TERM

cd "$ROOT/companion"
if ! curl -s --max-time 1 localhost:8000/api/info >/dev/null; then
  uv run uvicorn app:app --port 8000 >"$LOGS/companion.log" 2>&1 & pids+=($!)
fi
if [ "${VOICE:-1}" != "0" ]; then
  uv run python voice.py >"$LOGS/voice.log" 2>&1 & pids+=($!)
fi

cd "$ROOT/openra"
# Edge scrolling is off: there is no mouse, and a parked pointer would drag the camera away.
./launch-game.sh Game.Mod=ra Launch.Map="$MAP" Game.ViewportEdgeScroll=False Graphics.VSync=False "$@"
