# Speak & Conquer

Voice control for real-time strategy games. Talk to your army in plain language — an LLM turns what you say into in-game orders for [OpenRA](https://github.com/OpenRA/OpenRA).

> "Send those three tanks to flank their refinery."
> "Build two more harvesters and set the rally point here."

Built at the [Grok Build Prague Hackathon](https://luma.com/spacexsi-il7n) on 9 December 2026.

## How it works

1. **Push to talk** — hold a key and speak.
2. **Speech to text** — audio is transcribed.
3. **LLM with tools** — the transcript, plus a summary of the game state (your units, selection, cursor position, visible enemies), goes to an LLM that calls game-action tools.
4. **Orders in OpenRA** — tool calls become regular OpenRA orders, so they go through the normal order system.

Simple commands ("select all tanks", "attack here") take a fast path; complex ones go to the LLM.

## Setup (macOS)

OpenRA lives in `openra/` as a git submodule pointing at our fork, [jakub-zovi/OpenRA](https://github.com/jakub-zovi/OpenRA) (branch `bleed`).

```sh
git clone --recurse-submodules https://github.com/jakub-zovi/speak-and-conquer.git
cd speak-and-conquer

# OpenRA needs the .NET 10 SDK. This installs it into ~/.dotnet without sudo:
curl -sSL https://dot.net/v1/dotnet-install.sh | bash -s -- --channel 10.0
export DOTNET_ROOT=$HOME/.dotnet PATH=$HOME/.dotnet:$PATH

cd openra
make
./launch-game.sh Game.Mod=ra
```

On first launch, click **Quick Install** to download the Red Alert game content.

## Status

Work in progress.

## Website

https://jakub-zovi.github.io/speak-and-conquer/
