# Speak & Conquer: Blue Alert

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

(cd openra && make)
```

If `openra/` is empty, the submodule was not fetched. Run `git submodule update --init --depth 1`.

On first launch, click **Quick Install** to download the Red Alert game content. That artwork is not in git. It lands in `~/Library/Application Support/OpenRA`.

`openra/bin` is built on this machine and is not in git. After you pull, run `(cd openra && make)` again. A pull can change the voice panel while the old binary is what launches, and the game then crashes looking for a widget the new layout no longer has.

## Play

```sh
scripts/play.sh        # game opens straight into the Speak & Conquer map
scripts/companion.sh   # voice companion on http://localhost:8000
```

The first `scripts/play.sh` downloads the Whisper model (`mlx-community/whisper-large-v3-turbo`, about 1.6 GB) into `~/.cache/huggingface`. Until that finishes, the panel says **LOADING SPEECH MODEL**. Holding Space still paints **recording**, because the game draws that label itself. Speech from that hold is kept and transcribed once the model is ready, so the first order can sit there for a while. Later launches use the cached model.

Open http://localhost:8000 in Chrome, click **Start listening**, and talk.

The commander is Claude through your Claude Code login by default (no API key).

To use Grok, create an API key at https://console.x.ai (API Keys), then:

```sh
cp companion/.env.example companion/.env   # git-ignored
# edit companion/.env and set XAI_API_KEY=xai-...
scripts/play.sh                            # Grok is used automatically when the key is set
```

## Record the demo

```sh
VOICE=0 scripts/play.sh   # game + companion, no mic
scripts/demo.sh           # in another terminal, after starting a screen recording (Cmd-Shift-5)
```

`demo.sh` sends five scripted orders as text to the companion, so the LLM, the game orders and the voice panel all run for real.

## Presentation

```sh
scripts/present.sh   # deck on http://localhost:8100, opened full screen in Chrome
```

→ / Space / PageDown next slide, ← / PageUp back, F full screen. The **Start demo** button on the live-demo slide runs `scripts/play.sh`.

## Pieces

- `openra/OpenRA.Mods.Common/Traits/World/VoiceBridge.cs`: HTTP API inside the game on `localhost:8787` (`GET /state`, `POST /command`, `POST /overlay`).
- `openra/OpenRA.Mods.Common/Widgets/Logic/Ingame/VoiceOverlayLogic.cs`: the big on-screen voice panel.
- `openra/mods/ra/maps/speak-and-conquer/`: small map with both bases pre-built; the enemy is the normal bot.
- `companion/`: mic page, LLM prompt and bridge client.

## Status

Work in progress.

## Website

https://jakub-zovi.github.io/speak-and-conquer/
