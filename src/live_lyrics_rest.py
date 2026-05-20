"""
live_lyrics_rest.py
===================
REST version of live_lyrics.py — no WebSocket, no streaming.

Collects 2-second mic chunks → Sarvam REST API → fuzzy match → advance line.
Simpler code, cleaner matching on complete phrases vs partial words.

Lyric JSON format (one file per bhajan):
{
  "title": "Dole Dole",
  "lines": [
    { "display": "Dole dole jyaan dashe digpaala",
      "match":   "dole dole jyaan dashe digpaala" },
    ...
  ]
}
  display  — shown on screen exactly as written
  match    — plain lowercase, used only for fuzzy matching

SETUP:
    pip install httpx sounddevice numpy rapidfuzz python-dotenv

USAGE:
    python live_lyrics_rest.py dole_dole.json

Press Ctrl+C to stop.
"""

import asyncio
import io
import json
import os
import struct
import sys
import time
import numpy as np
import httpx
from dotenv import load_dotenv
from rapidfuzz import fuzz
import sounddevice as sd


# ── Config ────────────────────────────────────────────────────────────────────

SAMPLE_RATE  = 16000
CHUNK_SEC    = 2.5                       # seconds of audio per REST call
CHUNK_FRAMES = SAMPLE_RATE * CHUNK_SEC # 24000 samples = 2.5 seconds
LANGUAGE     = "gu-IN"
MODEL        = "saaras:v3"
MODE         = "translit"              # Roman output → matches display/match fields
LOOKAHEAD    = 2                       # lines ahead to search
THRESHOLD    = 60                      # minimum score to advance
SILENCE_RMS  = 0.005                   # skip REST call if quieter than this
SARVAM_URL   = "https://api.sarvam.ai/speech-to-text"


# ── WAV helper ────────────────────────────────────────────────────────────────

def pcm_to_wav(audio_np: np.ndarray, sr: int = SAMPLE_RATE) -> bytes:
    """Convert float32 numpy array → WAV bytes ready to POST."""
    pcm = (audio_np * 32767).astype(np.int16).tobytes()
    n   = len(pcm)
    buf = io.BytesIO()
    buf.write(b"RIFF");              buf.write(struct.pack("<I", 36 + n))
    buf.write(b"WAVE")
    buf.write(b"fmt ");              buf.write(struct.pack("<I", 16))
    buf.write(struct.pack("<H", 1))  # PCM
    buf.write(struct.pack("<H", 1))  # mono
    buf.write(struct.pack("<I", sr))
    buf.write(struct.pack("<I", sr * 2))
    buf.write(struct.pack("<H", 2))
    buf.write(struct.pack("<H", 16))
    buf.write(b"data");              buf.write(struct.pack("<I", n))
    buf.write(pcm)
    return buf.getvalue()


# ── Sarvam REST call ──────────────────────────────────────────────────────────

async def transcribe(audio_np: np.ndarray, api_key: str) -> str:
    """
    POST 2-second audio chunk to Sarvam REST endpoint.
    Returns the transcript string, or an error tag like [timeout].
    """
    wav_bytes = pcm_to_wav(audio_np)

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                SARVAM_URL,
                headers={"api-subscription-key": api_key},
                files={"file": ("audio.wav", wav_bytes, "audio/wav")},
                data={
                    "model":         MODEL,
                    "language_code": LANGUAGE,
                    "mode":          MODE,
                },
                timeout=10.0,
            )
            response.raise_for_status()
            data = response.json()
            return (data.get("transcript") or "").strip()

    except httpx.TimeoutException:
        return "[timeout]"
    except httpx.HTTPStatusError as e:
        return f"[HTTP {e.response.status_code}]"
    except Exception as e:
        return f"[error: {e}]"


# ── Lyric helpers ─────────────────────────────────────────────────────────────

def load_bhajan(path: str):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["title"], data["lines"]


def try_advance(transcript: str, lines: list, current: int) -> tuple[int, float]:
    """
    Forward-only fuzzy match.
    Looks AHEAD only — lines[current+1 : current+1+LOOKAHEAD].
    Returns (new_index, score). If no advance, returns (current, stay_score).

    Advance condition:
      best_score >= THRESHOLD  AND  best_score > stay_score + 10
    The +10 margin stops the pointer jumping when the difference is marginal.
    """
    window_end = min(current + 1 + LOOKAHEAD, len(lines))
    window     = lines[current + 1 : window_end]

    best_score = 0.0
    best_rel   = 0

    for i, line in enumerate(window):
        score = fuzz.partial_ratio(transcript.lower(), line["match"].lower())
        if score > best_score:
            best_score = score
            best_rel   = i + 1   # +1 because window starts at current+1

    # Score current line — only advance if clearly better than staying
    stay_score = fuzz.partial_ratio(transcript.lower(), lines[current]["match"].lower())

    if best_score >= THRESHOLD and best_score > stay_score + 10:
        return current + best_rel, best_score

    return current, stay_score


# ── Terminal display ──────────────────────────────────────────────────────────

def render(title: str, lines: list, idx: int, last_heard: str, status: str = ""):
    os.system("cls" if os.name == "nt" else "clear")
    total = len(lines)

    print(f"\n  ♫  {title}   [{idx + 1} / {total}]")
    print(f"  {'─' * 54}\n")

    # Previous line — dimmed context
    if idx > 0:
        print(f"  \033[2m{lines[idx - 1]['display']}\033[0m")

    # Current line — bold, full brightness
    print(f"\n  \033[1m▶  {lines[idx]['display']}\033[0m\n")

    # Next line — dimmed context
    if idx + 1 < total:
        print(f"  \033[2m{lines[idx + 1]['display']}\033[0m")

    print(f"\n  {'─' * 54}")
    if last_heard:
        print(f"  heard : {last_heard[:60]}")
    if status:
        print(f"  status: {status}")
    print(f"\n  [Ctrl+C to stop]\n")


# ── Main ──────────────────────────────────────────────────────────────────────

async def main():
    if len(sys.argv) < 2:
        print("Usage: python live_lyrics_rest.py dole_dole.json")
        sys.exit(1)

    load_dotenv()
    api_key = os.getenv("sarvam_token")
    if not api_key:
        print("❌  sarvam_token not found in .env")
        sys.exit(1)

    path = sys.argv[1]
    if not os.path.exists(path):
        print(f"❌  File not found: {path}")
        sys.exit(1)

    title, lines = load_bhajan(path)
    total      = len(lines)
    current    = 0
    last_heard = ""

    audio_q = asyncio.Queue()
    loop    = asyncio.get_running_loop()

    # Audio callback fires every 0.5s — puts raw float32 chunk in queue
    def audio_callback(indata, frames, time_info, status):
        loop.call_soon_threadsafe(audio_q.put_nowait, indata[:, 0].copy())

    render(title, lines, current, last_heard, "Starting mic...")

    with sd.InputStream(
        samplerate = SAMPLE_RATE,
        channels   = 1,
        dtype      = "float32",
        blocksize  = SAMPLE_RATE // 2,   # 0.5s callbacks → 8 per 4s window
        callback   = audio_callback,
    ):
        render(title, lines, current, last_heard, "Listening — sing when ready...")

        buffer     = []   # accumulates 0.5s chunks
        buffer_len = 0    # total samples in buffer

        while True:
            # ── Accumulate until we have CHUNK_SEC seconds of audio ──────────
            chunk = await audio_q.get()
            buffer.append(chunk)
            buffer_len += len(chunk)

            if buffer_len < CHUNK_FRAMES:
                continue   # not enough audio yet — keep collecting

            # ── We have a full 4-second window ────────────────────────────────
            audio_np   = np.concatenate(buffer)
            buffer     = []
            buffer_len = 0

            # Silence check — no point calling the API if nobody is singing
            rms = float(np.sqrt(np.mean(audio_np ** 2)))
            if rms < SILENCE_RMS:
                render(title, lines, current, last_heard, "Silence...")
                continue

            # ── POST to Sarvam REST ───────────────────────────────────────────
            render(title, lines, current, last_heard, "Sending to Sarvam...")
            t0         = time.perf_counter()
            transcript = await transcribe(audio_np, api_key)
            elapsed    = time.perf_counter() - t0

            # API error — log and move on, don't stall
            if transcript.startswith("["):
                render(title, lines, current, last_heard, f"API: {transcript}")
                continue

            last_heard = transcript

            # ── Fuzzy match → advance pointer if confident ───────────────────
            if current < total - 1:
                new_idx, score = try_advance(transcript, lines, current)
                if new_idx != current:
                    current = new_idx

            render(
                title, lines, current, last_heard,
                f"API: {elapsed:.2f}s  |  chunk: {CHUNK_SEC}s"
            )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        os.system("cls" if os.name == "nt" else "clear")
        print("\n\n  Jai Swaminarayan.\n")
