# Blue Alert Site and Demo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rewrite the GitHub Pages site as a "Speak & Conquer: Blue Alert" landing page and add a scripted demo for recording.

**Architecture:** One static `docs/index.html` with inline CSS and assets in `docs/assets/`. `scripts/demo.sh` sends timed text orders to the companion's `POST /api/command` while the game runs.

**Tech Stack:** HTML/CSS (Google Fonts), bash + curl, `sips`/`ffmpeg` for image and video conversion.

**Spec:** `specs/2026-12-09-blue-alert-site-design.md`

## Global Constraints

- Name is "Speak & Conquer", subtitle "Blue Alert".
- Core claim on the hero: command your whole army with your voice, no mouse or keyboard.
- GitHub link: `https://github.com/jakub-zovi/speak-and-conquer`.
- No build tooling, framework or backend. No asset size tuning.
- Must work at phone width (16px side gutter, no horizontal scroll) and on a projector.
- Do not read or modify anything under `openra/` (its `AGENTS.md` forbids agents). The user copies the eagle out.

## Review Focus

- Video file missing (before the recording exists): hero shows the screenshot poster, no broken player.
- Phone width 375px: hero, orders log and gallery stack in one column; no sideways scroll.
- Companion not running when `demo.sh` starts: script exits with a clear message instead of firing orders into nothing.
- A demo order fails (LLM error): script prints the response and keeps going so the take is not ruined.
- Social link preview: `og:image` is an absolute URL so X/LinkedIn render it.

---

### Task 1: Assets

**Files:**
- Create: `docs/assets/eagle.png`, `docs/assets/screenshot-base.png`

- [ ] **Step 1:** Wait until the user has copied `loadscreen-2x.png` into `docs/assets/`. Crop the eagle (left 512x512 region of the 1024x512 image) to `docs/assets/eagle.png` with `sips --cropToHeightWidth 512 512 --cropOffset 0 0`, then delete the copied `loadscreen-2x.png`.
- [ ] **Step 2:** Copy the user's screenshot (session image `1.png`) to `docs/assets/screenshot-base.png`. Add more screenshots as `screenshot-*.png` when the user provides them.
- [ ] **Step 3: Verify:** `sips -g pixelWidth -g pixelHeight docs/assets/*.png` shows the eagle at 512x512.

### Task 2: Landing page

**Files:**
- Modify: `docs/index.html` (full rewrite)

**Interfaces:**
- Consumes: `assets/eagle.png`, `assets/screenshot-*.png`, optional `assets/demo.mp4`, `assets/demo-poster.jpg`.

Sections, in order:
1. **Hero:** eagle, "SPEAK & CONQUER" with "BLUE ALERT" under it, the line "Command your whole army with your voice. No mouse. No keyboard.", a `<video autoplay muted loop playsinline poster="assets/screenshot-base.png">` with `<source src="assets/demo.mp4">`, and two buttons: "Download on GitHub" and "How it works" (anchor).
2. **Orders log:** 4 voice orders in the HUD style (`YOU:` white, `HQ:` green, `> build 5x e1 | build 3x 1tnk` grey mono), each paired with what happened. Use the real one from the screenshot first.
3. **How it works:** 4 steps: hold space and talk, local Whisper transcribes, Grok/Claude with game tools picks orders, OpenRA executes them as normal orders.
4. **Gallery:** the screenshots in a responsive grid.
5. **Get it:** setup commands from README (clone with submodules, .NET 10, `make`, `scripts/play.sh`) and the GitHub button.
6. **Footer:** Grok Build Prague Hackathon, 9 December 2026; built on OpenRA; "Red Alert is a trademark of EA; fan project."

Look: snow white / steel grey / Allied blue (`#1f4fa8`-ish) palette as `:root` tokens; condensed military display font (e.g. "Black Ops One" or "Oswald") plus "IBM Plex Mono" for HUD lines; beveled steel panels like the sidebar, subtle scanline overlay on the video frame. Add `og:title`, `og:description`, `og:image` = `https://jakub-zovi.github.io/speak-and-conquer/assets/screenshot-base.png`, `twitter:card=summary_large_image`.

- [ ] **Step 1:** Write the page.
- [ ] **Step 2: Verify:** open `docs/index.html` in the browser at 1440px and 375px wide; screenshot both. Expected: no horizontal scroll, poster shows in place of the missing video, all images load.
- [ ] **Step 3: Commit**

```bash
git add docs/
git commit -m "Redesign site as Speak & Conquer: Blue Alert"
```

### Task 3: Demo script

**Files:**
- Create: `scripts/demo.sh`

**Interfaces:**
- Consumes: companion `POST http://localhost:8000/api/command` with JSON `{"text": "<order>"}`; health check `GET /api/info`.

- [ ] **Step 1:** Write `scripts/demo.sh`: `set -euo pipefail`; exit with "Start the game first: VOICE=0 scripts/play.sh" if `curl -s --max-time 1 localhost:8000/api/info` fails; then a list of (order, pause seconds) pairs sent one by one with `curl -s -X POST -H 'Content-Type: application/json'`, printing each order and the response, and not stopping on a failed order. Orders:
  1. "Build five infantry units and three light tanks." (pause 12)
  2. "Set the rally point in front of the war factory." (pause 6)
  3. "Send all tanks to attack the enemy ore refinery." (pause 10)
  4. "Infantry, flank to the right and follow the tanks." (pause 10)
  5. "Build two more harvesters." (pause 6)
  Optional first argument `DELAY` (default 3) seconds before the first order so the user can start recording.
- [ ] **Step 2: Verify:** with the companion stopped, `scripts/demo.sh` prints the start message and exits non-zero. With `VOICE=0 scripts/play.sh` running, orders appear in the in-game voice panel and units act. Tune wording and pauses until each order succeeds.
- [ ] **Step 3:** Add a "Record the demo" section to README: run `VOICE=0 scripts/play.sh`, start Cmd-Shift-5 recording, run `scripts/demo.sh`.
- [ ] **Step 4: Commit**

```bash
git add scripts/demo.sh README.md
git commit -m "Add scripted demo for recording"
```

### Task 4: Drop in the recording (after the user records)

- [ ] **Step 1:** Convert the user's `.mov` with `ffmpeg -i in.mov -an -c:v libx264 -pix_fmt yuv420p -movflags +faststart docs/assets/demo.mp4`, and grab a poster with `ffmpeg -ss 2 -i docs/assets/demo.mp4 -frames:v 1 docs/assets/demo-poster.jpg`.
- [ ] **Step 2:** Point the video `poster` at `assets/demo-poster.jpg`.
- [ ] **Step 3: Verify:** page opens, video autoplays muted and loops on desktop and iPhone Safari.
- [ ] **Step 4: Commit** `git add docs/ && git commit -m "Add demo clip to site"`.
