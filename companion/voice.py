"""Background voice helper: microphone -> speech detection -> local Whisper -> companion.

No window, no browser. Every finished sentence is sent to the companion (/api/command),
which asks the LLM and drives the game. Status is shown in the in-game overlay.

Env:
  PUSH_TO_TALK   1 (default): record only while SPACE is held in the game; 0: always listening
  WAKE_WORD      e.g. "commander"; when set, only sentences starting with it are orders (default: off)
  WHISPER_MODEL  Hugging Face MLX Whisper model (default: mlx-community/whisper-large-v3-turbo)
  MIC_DEVICE     input device name or index (default: system default)
  COMPANION_URL  default http://localhost:8000
"""

from __future__ import annotations

import collections
import os
import queue
import re
import signal
import threading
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
BRIDGE = os.environ.get("BRIDGE_URL", "http://localhost:8787")
MODEL = os.environ.get("WHISPER_MODEL", "mlx-community/whisper-large-v3-turbo")
PUSH_TO_TALK = os.environ.get("PUSH_TO_TALK", "1") != "0"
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


WHISPER_LOCK = threading.Lock()  # live previews and the final pass share one model


def transcribe(audio: np.ndarray) -> str:
    with WHISPER_LOCK:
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


class LivePreview:
    """While SPACE is held, re-transcribes the audio so far about twice a second
    and shows it in the overlay, so the player sees words appear as they speak."""

    INTERVAL = 0.45   # seconds between previews
    MIN_AUDIO = 0.5   # don't bother before half a second of speech

    def __init__(self):
        self.generation = 0
        self.busy = False
        self.last = 0.0

    def begin(self):
        self.generation += 1
        self.last = time.monotonic()
        overlay(live="...")

    def end(self):
        self.generation += 1  # any preview still running is now stale and won't be shown

    def maybe_update(self, voiced: list[bytes]):
        now = time.monotonic()
        if self.busy or now - self.last < self.INTERVAL or len(voiced) * FRAME_MS / 1000 < self.MIN_AUDIO:
            return
        self.busy, self.last = True, now
        gen, chunk = self.generation, b"".join(voiced)

        def run():
            try:
                text = transcribe(np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0)
                if gen == self.generation and text:
                    overlay(live=text)
            finally:
                self.busy = False

        threading.Thread(target=run, daemon=True).start()


def ptt_poller(state: dict):
    """Polls the game for the push-to-talk key (SPACE held in the game window)."""
    client = httpx.Client(timeout=0.5)
    while True:
        try:
            state["held"] = client.get(f"{BRIDGE}/ptt").json().get("held", False)
        except Exception:
            state["held"] = False
        time.sleep(0.03)


def order_worker(orders: queue.Queue):
    """Sends finished orders to the companion one by one, so recording never blocks."""
    while True:
        order = orders.get()
        try:
            resp = http.post(f"{COMPANION}/api/command", json={"text": order, "preannounced": True})
            r = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            log(f"HQ: {r.get('reply') or r.get('error') or resp.status_code} ({r.get('seconds')}s)")
        except Exception as e:  # never let one bad order kill the mic
            log(f"command failed: {e}")
            overlay(status="LISTENING", order=order, hq="Comms failure, say again.")


# Set once the speech model can transcribe. Recording starts before this.
model_ready = threading.Event()
model_error: dict[str, str | None] = {"msg": None}


def load_model():
    """Downloads (first run) and warms up Whisper. The microphone does not wait for this."""
    log(f"loading Whisper model {MODEL} (first run downloads it)…")
    try:
        transcribe(np.zeros(RATE // 2, dtype=np.float32))
    except Exception as e:  # keep the mic loop alive so the failure is visible
        model_error["msg"] = str(e)
        log(f"speech model failed: {e}")
        overlay(status="SPEECH MODEL FAILED")
    else:
        log("speech model ready")
        overlay(status="LISTENING")
    model_ready.set()


def handle_utterance(voiced: list[bytes], orders: queue.Queue):
    if len(voiced) * FRAME_MS < 300:  # a tap, not an order
        overlay(status="LISTENING", live="")
        return
    if not model_ready.is_set():
        overlay(status="LOADING SPEECH MODEL")
        model_ready.wait()
    if model_error["msg"]:
        overlay(status="SPEECH MODEL FAILED")
        return
    audio = np.frombuffer(b"".join(voiced), dtype=np.int16).astype(np.float32) / 32768.0
    t0 = time.monotonic()
    text = transcribe(audio)
    log(f"heard ({time.monotonic() - t0:.1f}s): {text!r}")

    if text.lower().strip(" .!?,") in JUNK:
        overlay(status="LISTENING", live="")
        return

    order = strip_wake_word(text)
    if order is None:
        log("ignored (no wake word)")
        overlay(status="LISTENING", live="")
        return

    overlay(status="THINKING", order=order, live="")
    orders.put(order)


def main():
    vad = webrtcvad.Vad(2)
    frames: queue.Queue[bytes] = queue.Queue()
    orders: queue.Queue[str] = queue.Queue()
    ptt = {"held": False}
    live = LivePreview()

    def callback(indata, n, t, status):
        frames.put(bytes(indata))

    mode = "push-to-talk (hold SPACE in the game)" if PUSH_TO_TALK else "always listening"
    log(f"mic: {sd.query_devices(DEVICE, 'input')['name']} · {mode}"
        + (f" · wake word '{WAKE_WORD}'" if WAKE_WORD else ""))
    overlay(status="LOADING SPEECH MODEL", clear=True)

    threading.Thread(target=load_model, daemon=True).start()
    threading.Thread(target=order_worker, args=(orders,), daemon=True).start()
    if PUSH_TO_TALK:
        threading.Thread(target=ptt_poller, args=(ptt,), daemon=True).start()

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

            if PUSH_TO_TALK:
                held = ptt["held"]
                if held and not speaking:
                    speaking, voiced = True, list(preroll)
                    overlay(status="HEARING")
                    live.begin()
                elif held:
                    voiced.append(frame)
                    live.maybe_update(voiced)
                elif speaking:
                    speaking = False
                    voiced.append(frame)
                    live.end()
                    handle_utterance(voiced, orders)
                    preroll.clear()
                else:
                    preroll.append(frame)
                if speaking and len(voiced) * FRAME_MS / 1000 > MAX_SECONDS * 2:
                    speaking = False
                    live.end()
                    handle_utterance(voiced, orders)
                continue

            # Always-listening mode: voice activity detection decides start and end.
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
            handle_utterance(voiced, orders)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        main()
    except KeyboardInterrupt:
        overlay(status="")
        sys.exit(0)
