"""LLM providers that turn a spoken command plus game state into bridge actions.

Both providers return the same shape: {"reply": str, "actions": [ ... ]}.
- claude: Claude Agent SDK, uses your Claude Code subscription login (no API key).
- grok:   xAI API (OpenAI-compatible), needs XAI_API_KEY.
"""

from __future__ import annotations

import json
import os
import re

SYSTEM_PROMPT = """You are the field commander AI in a real-time strategy game (OpenRA, Red Alert).
The human player speaks orders out loud. You receive the transcript and the current game state,
and you answer with the orders to execute. The player has NO mouse or keyboard, so you do everything.

Game state format:
- units: your units and buildings, one per line: id | type | name | x,y | hp% | idle
- enemies: visible enemy units and buildings, same format
- production: queues with the item types you can build right now
- map: playable bounds in cell coordinates (x grows right, y grows down)

Available actions (JSON objects):
- {"type":"move","units":[ids],"x":X,"y":Y}         move without fighting
- {"type":"attack_move","units":[ids],"x":X,"y":Y}  move and fight anything on the way (prefer this for "attack"/"go to")
- {"type":"attack","units":[ids],"target":ID}       attack one specific enemy unit or building
  move, attack_move and attack accept optional "via":[[x,y],[x,y]] waypoints the units drive through
  first (without stopping to fight). Only when the player asks for a route (see Routing).
- {"type":"stop","units":[ids]}
- {"type":"deploy","units":[ids]}                   deploy an MCV into a construction yard
- {"type":"rally","units":[building ids],"x":X,"y":Y}  set rally point of a production building
- {"type":"produce","item":"TYPE","count":N}        build units, or a building (buildings are placed automatically)
- {"type":"camera","x":X,"y":Y}                     move the player's view

Rules:
- Only use ids that appear in the state. Only produce item types listed in production.
- Never include buildings in move/attack orders. Harvesters ("harv") only move if asked explicitly.
- "those"/"them"/"they" refer to the units used in the previous command.
- Spread units a little when moving many to one place (vary x,y by 1-2 cells).
- When the player says "attack the enemy base" use attack_move toward the enemy buildings.
- Enemy lines marked "DEFENSE" are armed buildings (Tesla coil, flame tower, pillbox, turret...), range 6-8 cells.
- Routing: ALWAYS take the direct route to the target. Only use "via" waypoints when the player explicitly
  asks for it in THIS order (flank, go around, avoid X, sneak, attack from a named direction).
  Never add a detour on your own, even if defenses are near the path.
- Directions: north = smaller y, south = larger y, west = smaller x, east = larger x.
  "From the <direction>" means waypoint(s) on that side of the target, then the final order.
  Keep waypoints inside the map bounds.
- Describe what you did in your own words, specific to this order (units, target).
  Mention the route or defenses only if the player asked about them. Never reuse a previous reply.
- When the player asks to look somewhere or a battle starts, add a camera action.
- If the command is unclear or impossible, return no actions and say why in the reply.

Answer with ONLY a JSON object, no markdown:
{"reply": "<short radio-style acknowledgement, max 12 words>", "actions": [ ... ]}
"""


def format_state(state: dict) -> str:
    if not state.get("ready"):
        return "GAME NOT RUNNING"

    def line(a: dict, idle: bool) -> str:
        s = f'{a["id"]} | {a["type"]} | {a["name"]} | {a["x"]},{a["y"]} | {a["hp"]}%'
        if idle:
            s += " | idle" if a.get("idle") else " | busy"
        if a.get("defense"):
            s += " | DEFENSE"
        return s

    m = state["map"]
    out = [
        f'cash: {state["cash"]}',
        f'map bounds: x {m["left"]}..{m["right"]}, y {m["top"]}..{m["bottom"]}',
        "units:",
        *(line(u, True) for u in state["units"]),
        "enemies:",
        *(line(e, False) for e in state["enemies"]),
        "production:",
    ]
    for p in state["production"]:
        items = ", ".join(f'{b["type"]} ({b["name"]})' for b in p["buildable"])
        current = f' [building {p["current"]} {p["progress"]}%]' if p["current"] else ""
        out.append(f'- {p["queue"]}{current}: {items or "nothing"}')
    return "\n".join(out)


def parse_response(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return {"reply": text.strip()[:120] or "No orders.", "actions": []}
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"reply": "Could not parse orders.", "actions": []}
    data.setdefault("reply", "")
    data.setdefault("actions", [])
    return data


def user_message(command: str, state: dict) -> str:
    return f"PLAYER SAID: {command}\n\nGAME STATE:\n{format_state(state)}"


class ClaudeProvider:
    """Claude via the Agent SDK, which runs on the Claude Code login (subscription)."""

    name = "claude"

    def __init__(self) -> None:
        self.model = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
        self.client = None

    async def _ensure(self):
        if self.client is not None:
            return
        from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient

        options = ClaudeAgentOptions(
            system_prompt=SYSTEM_PROMPT,
            model=self.model,
            allowed_tools=[],
            disallowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "Grep", "WebFetch", "WebSearch", "Task"],
            setting_sources=[],
            max_turns=1,
        )
        self.client = ClaudeSDKClient(options=options)
        await self.client.connect()

    async def decide(self, command: str, state: dict) -> dict:
        from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock

        await self._ensure()
        await self.client.query(user_message(command, state))
        text = ""
        async for msg in self.client.receive_response():
            if isinstance(msg, AssistantMessage):
                for block in msg.content:
                    if isinstance(block, TextBlock):
                        text += block.text
            elif isinstance(msg, ResultMessage):
                break
        return parse_response(text)


class GrokProvider:
    """Grok via the xAI API (OpenAI-compatible). Needs XAI_API_KEY."""

    name = "grok"

    def __init__(self) -> None:
        from openai import AsyncOpenAI

        key = os.environ.get("XAI_API_KEY")
        if not key:
            raise RuntimeError("XAI_API_KEY is not set")
        self.client = AsyncOpenAI(api_key=key, base_url="https://api.x.ai/v1")
        self.model = os.environ.get("GROK_MODEL", "grok-4")
        self.history: list[dict] = []

    async def decide(self, command: str, state: dict) -> dict:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, *self.history[-6:],
                    {"role": "user", "content": user_message(command, state)}]
        resp = await self.client.chat.completions.create(model=self.model, messages=messages, temperature=0.2)
        text = resp.choices[0].message.content or ""
        # Keep short history so "those" works, without resending old states.
        self.history += [{"role": "user", "content": f"PLAYER SAID: {command}"}, {"role": "assistant", "content": text}]
        return parse_response(text)


class CursorGrokProvider:
    """Grok through the Cursor CLI agent (uses the Cursor login, no API key).
    Each order runs `cursor-agent -p` in an empty folder in read-only ask mode."""

    name = "grok"

    def __init__(self) -> None:
        import shutil
        import tempfile

        self.bin = shutil.which("cursor-agent") or os.path.expanduser("~/.local/bin/cursor-agent")
        self.model = os.environ.get("CURSOR_MODEL", "cursor-grok-4.5-high-fast")
        self.cwd = tempfile.mkdtemp(prefix="sac-grok-")  # empty: the agent has nothing to read or edit
        self.history: list[str] = []

    async def decide(self, command: str, state: dict) -> dict:
        import asyncio

        recent = "\n".join(self.history[-6:])
        prompt = (f"{SYSTEM_PROMPT}\n\nRECENT ORDERS (oldest first):\n{recent or 'none'}\n\n"
                  f"{user_message(command, state)}\n\nReply with the JSON object only.")
        proc = await asyncio.create_subprocess_exec(
            self.bin, "-p", prompt, "--model", self.model, "--output-format", "json",
            "--mode", "ask", "--trust", cwd=self.cwd,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await asyncio.wait_for(proc.communicate(), timeout=60)
        try:
            text = json.loads(out.decode())["result"]
        except (json.JSONDecodeError, KeyError):
            raise RuntimeError((err or out).decode()[-200:] or "cursor-agent failed")
        decision = parse_response(text)
        self.history.append(f"PLAYER: {command} -> HQ: {decision.get('reply', '')} "
                            f"(units used: {sorted({i for a in decision.get('actions', []) for i in a.get('units', [])})})")
        return decision


def make_provider(name: str):
    if name == "grok":
        return CursorGrokProvider()
    if name == "grok-api":
        return GrokProvider()
    return ClaudeProvider()
