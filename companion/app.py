"""Speak & Conquer companion.

Serves the microphone page, sends each spoken command plus game state to the LLM,
forwards the resulting actions to the OpenRA VoiceBridge, and updates the in-game overlay.

Run:  uv run uvicorn app:app --port 8000      then open http://localhost:8000 in Chrome.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from llm import make_provider

def load_env_file(path: Path) -> None:
    """Loads KEY=value lines from companion/.env (git-ignored) without overriding real env vars."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)


load_env_file(Path(__file__).parent / ".env")

BRIDGE = os.environ.get("BRIDGE_URL", "http://localhost:8787")
log = logging.getLogger("companion")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

app = FastAPI()
http = httpx.AsyncClient(timeout=10)
# Grok is the commander when an xAI key is configured, Claude otherwise.
provider_name = os.environ.get("LLM_PROVIDER") or ("grok" if os.environ.get("XAI_API_KEY") else "claude")
provider = make_provider(provider_name)
lock = asyncio.Lock()


class Command(BaseModel):
    text: str
    preannounced: bool = False  # the voice helper already put the order in the overlay


class Overlay(BaseModel):
    status: str | None = None
    order: str | None = None
    hq: str | None = None
    done: str | None = None
    clear: bool | None = None
    live: str | None = None


async def overlay(**fields):
    try:
        await http.post(f"{BRIDGE}/overlay", json={k: v for k, v in fields.items() if v is not None})
    except httpx.HTTPError:
        pass


LABELS = {"attack_move": "attack-move", "move": "move", "attack": "attack", "stop": "stop",
          "deploy": "deploy", "rally": "rally point", "produce": "build", "camera": "camera"}


def summarize(actions: list, result: dict) -> str:
    """Short line of what was actually executed, e.g. 'attack-move x4 via 3 waypoints · build 2 1tnk · camera'."""
    results = result.get("results", [])
    parts: list[str] = []
    for i, a in enumerate(actions):
        r = results[i] if i < len(results) else {}
        t = a.get("type", "?")
        label = LABELS.get(t, t)
        if not r.get("ok", True):
            parts.append(f"{label} FAILED")
            continue
        if t == "produce":
            parts.append(f"build {a.get('count', 1)}x {a.get('item')}")
        elif t == "camera":
            parts.append("camera")
        else:
            n = r.get("count", len(a.get("units", [])))
            via = f" via {len(a['via'])} waypoints" if a.get("via") else ""
            parts.append(f"{label} x{n}{via}")
    # Merge identical consecutive parts ("attack-move x1" four times -> "attack-move x4").
    merged: list[str] = []
    for p in parts:
        if merged and p.startswith("attack-move x1") and merged[-1].startswith("attack-move x"):
            head, _, rest = merged[-1].partition(" x")
            num, _, tail = rest.partition(" ")
            merged[-1] = f"{head} x{int(num) + 1}" + (f" {tail}" if tail else "")
        else:
            merged.append(p)
    return " | ".join(merged) if merged else "no orders"


@app.get("/")
async def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/api/info")
async def info():
    try:
        health = (await http.get(f"{BRIDGE}/health")).json()
    except httpx.HTTPError:
        health = {"ok": False, "inGame": False}
    return {"provider": provider.name, "model": getattr(provider, "model", ""), "bridge": health}


@app.post("/api/overlay")
async def set_overlay(o: Overlay):
    await overlay(status=o.status, order=o.order, hq=o.hq, done=o.done, clear=o.clear, live=o.live)
    return {"ok": True}


@app.post("/api/command")
async def command(c: Command):
    text = c.text.strip()
    if not text:
        return {"ok": False, "error": "empty"}

    async with lock:  # one command at a time keeps "those" consistent
        t0 = time.monotonic()
        if not c.preannounced:
            await overlay(status="THINKING", order=text)
        try:
            state = (await http.get(f"{BRIDGE}/state")).json()
        except Exception:
            await overlay(status="LISTENING", hq="Game not ready.", done="")
            return {"ok": False, "error": "game not ready"}
        try:
            decision = await provider.decide(text, state)
        except Exception as e:  # show LLM failures in game instead of crashing
            log.exception("LLM failed")
            await overlay(status="LISTENING", hq="Comms failure, say again.", done=str(e)[:80])
            return {"ok": False, "error": str(e)}

        actions = decision.get("actions", [])
        result = {}
        if actions:
            result = (await http.post(f"{BRIDGE}/command", json=actions)).json()

        failed = [r for r in result.get("results", []) if not r.get("ok")]
        reply = decision.get("reply") or ("Unable to comply." if not actions else "Roger.")
        if failed:
            reply += f" ({failed[0].get('error')})"

        elapsed = time.monotonic() - t0
        log.info("%.1fs | %s -> %s | %s", elapsed, text, reply, actions)
        await overlay(status="LISTENING", hq=reply, done=summarize(actions, result))
        return {"ok": True, "reply": reply, "actions": actions, "result": result, "seconds": round(elapsed, 1)}
