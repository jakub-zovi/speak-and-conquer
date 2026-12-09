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

## Status

Work in progress.

## Website

https://jakub-zovi.github.io/speak-and-conquer/
