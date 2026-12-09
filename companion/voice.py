"""Background voice helper: microphone -> speech detection -> local Whisper -> companion.

No window, no browser. Every finished sentence is sent to the companion (/api/command),
which asks the LLM and drives the game. Status is shown in the in-game overlay.

Env:
  WAKE_WORD      e.g. "commander"; when set, only sentences starting with it are orders (default: off)
  WHISPER_MODEL  Hugging Face MLX Whisper model (default: mlx-community/whisper-small.en-mlx)
  MIC_DEVICE     input device name or index (default: system default)
  COMPANION_URL  default http://localhost:8000
"""

from __future__ import annotations

import collections
import os
import queue
import re
import signal
import sys
import time

import httpx
import mlx_whisper
import numpy as np
import sounddevice as sd
import webrtcvad

RATE = 16000
FRAME_MS = 30
FRAME = RATE * FRAME_MS // 1000          # samples per VAD frame
START_FRAMES = 6                         # ~180 ms of speech starts an utterance
END_SILENCE_FRAMES = 25                  # ~750 ms of silence ends it
PREROLL_FRAMES = 10                      # keep ~300 ms before speech started
MAX_SECONDS = 15

COMPANION = os.environ.get("COMPANION_URL", "http://localhost:8000")
MODEL = os.environ.get("WHISPER_MODEL", "mlx-community/whisper-small.en-mlx")
WAKE_WORD = os.environ.get("WAKE_WORD", "").strip().lower()
DEVICE = os.environ.get("MIC_DEVICE") or None
if DEVICE and DEVICE.isdigit():
    DEVICE = int(DEVICE)

# Biases Whisper toward game vocabulary.
VOCAB = ("Commander, tanks, medium tanks, light tanks, riflemen, rocket soldiers, harvester, MCV, "
         "refinery, power plant, barracks, war factory, Tesla coil, flame tower, pillbox, ore field, "
         "attack, attack-move, flank, retreat, rally point, north, south, east, west.")

# Whisper hallucinates these on silence/noise.
JUNK = {"", "you", "thank you", "thanks for watching", "bye", "okay", "uh", "um", "hmm"}

http = httpx.Client(timeout=30)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def overlay(**fields):
    try:
        http.post(f"{COMPANION}/api/overlay", json=fields, timeout=2)
    except httpx.HTTPError:
        pass


def transcribe(audio: np.ndarray) -> str:
    result = mlx_whisper.transcribe(audio, path_or_hf_repo=MODEL, language="en",
                                    initial_prompt=VOCAB, condition_on_previous_text=False,
                                    no_speech_threshold=0.6)
    return (result.get("text") or "").strip()


def strip_wake_word(text: str) -> str | None:
    """Returns the order without the wake word, or None if it should be ignored."""
    if not WAKE_WORD:
        return text
    m = re.match(rf"^\W*(hey\W+)?{re.escape(WAKE_WORD)}\b[\W]*(.*)$", text, re.IGNORECASE)
    return m.group(2).strip() if m and m.group(2).strip() else None


def main():
    vad = webrtcvad.Vad(2)
    frames: queue.Queue[bytes] = queue.Queue()

    def callback(indata, n, t, status):
        frames.put(bytes(indata))

    log(f"loading Whisper model {MODEL} (first run downloads it)…")
    transcribe(np.zeros(RATE // 2, dtype=np.float32))  # warm up so the first order is fast
    log(f"listening on mic: {sd.query_devices(DEVICE, 'input')['name']}"
        + (f" · wake word '{WAKE_WORD}'" if WAKE_WORD else " · no wake word"))
    overlay(status="LISTENING", heard="", reply="")

    preroll: collections.deque[bytes] = collections.deque(maxlen=PREROLL_FRAMES)
    voiced: list[bytes] = []
    speaking = False
    run = silence = 0

    with sd.RawInputStream(samplerate=RATE, blocksize=FRAME, channels=1, dtype="int16",
                           device=DEVICE, callback=callback):
        while True:
            frame = frames.get()
            if len(frame) != FRAME * 2:
                continue
            is_speech = vad.is_speech(frame, RATE)

            if not speaking:
                preroll.append(frame)
                run = run + 1 if is_speech else 0
                if run >= START_FRAMES:
                    speaking, voiced, silence = True, list(preroll), 0
                    overlay(status="HEARING")
                continue

            voiced.append(frame)
            silence = 0 if is_speech else silence + 1
            too_long = len(voiced) * FRAME_MS / 1000 > MAX_SECONDS
            if silence < END_SILENCE_FRAMES and not too_long:
                continue

            speaking, run = False, 0
            preroll.clear()
            audio = np.frombuffer(b"".join(voiced), dtype=np.int16).astype(np.float32) / 32768.0
            t0 = time.monotonic()
            text = transcribe(audio)
            log(f"heard ({time.monotonic() - t0:.1f}s): {text!r}")

            if text.lower().strip(" .!?,") in JUNK:
                overlay(status="LISTENING")
                continue

            order = strip_wake_word(text)
            if order is None:
                log("ignored (no wake word)")
                overlay(status="LISTENING")
                continue

            # Drain audio captured while busy so we don't act on stale speech.
            while not frames.empty():
                frames.get_nowait()
            try:
                resp = http.post(f"{COMPANION}/api/command", json={"text": order})
                r = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                log(f"HQ: {r.get('reply') or r.get('error') or resp.status_code} ({r.get('seconds')}s)")
            except Exception as e:  # never let one bad order kill the mic
                log(f"command failed: {e}")
                overlay(status="LISTENING", heard=order, reply="Comms failure, say again.")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        main()
    except KeyboardInterrupt:
        overlay(status="", heard="", reply="")
        sys.exit(0)
