# Speak & Conquer: Blue Alert — project site and demo

Date: 2026-12-09

## Intent

A one-page site that hackathon judges and social-media visitors understand in seconds: **you command your whole army with your voice, no mouse or keyboard.** It must link to the GitHub repo so people can download and play.

## Goals

- Hero states the core claim and shows the game in action (looping demo clip; screenshot until the clip exists).
- "Blue Alert" identity, using the Allied eagle emblem (user's call): cold blue Allied-style military look matching the snowy in-game map — snow white, steel grey panels, Allied blue, heavy condensed military type, war-room console details (bevels, scanlines).
- Show real voice orders paired with what HQ did, echoing the in-game HUD lines (`YOU:` / `HQ:` / `> build 5x e1`).
- Short "How it works": push to talk, Whisper speech-to-text, LLM with game tools, OpenRA orders.
- Screenshot gallery, setup steps, credits, prominent GitHub download button.
- Works on phones (social traffic) and on a projector.

## Non-goals

- The cinematic trailer (later).
- Any build tooling, framework or backend.

## Anti-goals

- Over-engineering: this is a hackathon page. No asset optimisation passes or size budgets; it just needs to work on phones.

## Approaches considered

1. **Rewrite the single static `docs/index.html` (chosen).** Already served by GitHub Pages, no build step, one file plus `docs/assets/`.
2. Astro/Vite site: adds tooling and deploy setup for one page; no benefit to judges.

Demo:

1. **Script that sends timed text orders to the companion's `POST /api/command` (chosen).** Runs the real pipeline (game state, LLM, orders, voice panel) — only speech-to-text is skipped. Repeatable for retakes.
2. Script that posts straight to the game bridge `localhost:8787/command`: skips the LLM and the HQ replies, so it would not show the product.

## Decided

- Site: `docs/index.html` rewritten; assets in `docs/assets/` (screenshots, `eagle.png` (the Allied eagle from the game's load screen), `demo.mp4`, `demo.webm`, `demo-poster.jpg`).
- Demo script: `scripts/demo.sh` (curl) sends about 5 orders with pauses, e.g. build five riflemen and three light tanks, set rally point, send tanks to attack-move on the enemy refinery, flank with infantry. Requires `scripts/play.sh` running.
- Recording: user records with macOS screen recording; Claude converts with `ffmpeg` to a muted looping MP4 plus a poster frame. No size tuning.
- Video tag: `autoplay muted loop playsinline`, poster fallback.

## Left to the builder

- Exact fonts (Google Fonts, condensed military display face plus a mono for the HUD lines), palette values.
- Exact demo order wording and timings (tune against the real game).
- Open Graph / Twitter card meta with a screenshot so social posts get a preview image.
