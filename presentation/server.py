#!/usr/bin/env python3
"""Serve the Speak & Conquer deck and launch the game from the "Start demo" button.

  GET  /            the deck (presentation/)
  GET  /shared/...  files from docs/assets/ (video, logo, commanders, screenshot)
  GET  /api/demo    {"status": "idle" | "running"}
  POST /api/demo    starts scripts/play.sh in the background (no-op if the game is already up)
"""
import http.server
import json
import os
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHARED = ROOT / "docs" / "assets"
LOGS = ROOT / "logs"
PORT = int(os.environ.get("PORT", "8100"))

game = None  # subprocess.Popen of play.sh


def game_running() -> bool:
    if game is not None and game.poll() is None:
        return True
    try:  # the game may have been started outside the deck; its voice bridge answers on :8787
        urllib.request.urlopen("http://127.0.0.1:8787/state", timeout=0.3)
        return True
    except Exception:
        return False


def start_game() -> str:
    global game
    if game_running():
        return "running"
    LOGS.mkdir(exist_ok=True)
    log = open(LOGS / "demo.log", "ab")
    game = subprocess.Popen(
        ["bash", str(ROOT / "scripts" / "play.sh")],
        cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        start_new_session=True,  # keep the game alive if the deck server stops
    )
    return "started"


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HERE), **kwargs)

    def translate_path(self, path):
        p = urllib.parse.unquote(path.split("?", 1)[0].split("#", 1)[0])
        if p.startswith("/shared/"):
            target = (SHARED / p[len("/shared/"):]).resolve()
            return str(target) if SHARED in target.parents else str(HERE / "__missing__")
        return super().translate_path(path)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, body: dict, code: int = 200):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/api/demo"):
            return self._json({"status": "running" if game_running() else "idle"})
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/demo"):
            return self._json({"status": start_game()})
        self.send_error(404)

    def log_message(self, fmt, *args):
        if args and "/api/" in str(args[0]):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Deck on http://localhost:{PORT}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
