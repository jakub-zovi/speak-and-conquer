#!/usr/bin/env bash
# Launch OpenRA straight into the Speak & Conquer map, voice-only setup.
set -euo pipefail
cd "$(dirname "$0")/../openra"
export DOTNET_ROOT="${DOTNET_ROOT:-$HOME/.dotnet}" PATH="$HOME/.dotnet:$PATH"
# Edge scrolling is off: there is no mouse, and a parked pointer would drag the camera away.
exec ./launch-game.sh Game.Mod=ra Launch.Map=speak-and-conquer Game.ViewportEdgeScroll=False "$@"
