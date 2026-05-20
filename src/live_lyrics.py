"""
live_lyrics.py
==============
Sing → lyrics auto-scroll in terminal.

Streams mic audio to Sarvam (translit mode) → fuzzy matches each
transcript against the lyric JSON → advances and displays current line.

Lyric JSON format (one file per bhajan):
{
  "title": "Dole Dole",
  "lines": [
    { "display": "Dole dole jyaan dashe digpaala",
      "match":   "dole dole jyaan dashe digpaala" },
    ...
  ]
}
  display  — shown on screen exactly as written (can have emoji, spacing etc)
  match    — plain lowercase text used for fuzzy matching against transcript

USAGE:
    python live_lyrics.py dole_dole.json

Press Ctrl+C to stop.
"""

import asyncio
import base64
import io
import json
import os
import struct
import sys
import numpy as np
from dotenv import load_dotenv
from sarvamai import AsyncSarvamAI
from rapidfuzz import fuzz
import sounddevice as sd


# ── Config ────────────────────────────────────────────────────────────────────

SAMPLE_RATE  = 16000
CHUNK_FRAMES = 8000      # 0.5s per chunk
FLUSH_SEC    = 2         # force transcript every N seconds
LANGUAGE     = "gu-IN"
MODEL        = "saaras:v3"
MODE         = "translit" # Roman output → match against display/match fields

LOOKAHEAD    = 3         # how many lines ahead to search
THRESHOLD    = 60        # minimum score to advance


# ── WAV helper ────────────────────────────────────────────────────────────────

def pcm_to_wav_b64(pcm_bytes: bytes, sr: int = SAMPLE_RATE) -> str:
    n = len(pcm_bytes)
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
    buf.write(pcm_bytes)
    return base64.b64encode(buf.getvalue()).decode()


# ── Lyric helpers ─────────────────────────────────────────────────────────────

def load_bhajan(path: str):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["title"], data["lines"]


def try_advance(transcript: str, lines: list, current: int) -> tuple[int, float]:
    """
    Forward-only fuzzy match.
    Looks at lines[current : current+LOOKAHEAD].
    Returns (new_index, score). If no advance, returns (current, score).
    """
    window_end = min(current + 1 + LOOKAHEAD, len(lines))
    window     = lines[current + 1 : window_end]  # only look AHEAD, not current

    best_score = 0.0
    best_rel   = 0

    for i, line in enumerate(window):
        score = fuzz.partial_ratio(transcript.lower(), line["match"].lower())
        if score > best_score:
            best_score = score
            best_rel   = i + 1   # +1 because window starts at current+1

    # Also score current line — if we're clearly still on it, don't advance
    stay_score = fuzz.partial_ratio(transcript.lower(), lines[current]["match"].lower())

    if best_score >= THRESHOLD and best_score > stay_score + 10:
        return current + best_rel, best_score

    return current, stay_score


# ── Terminal display ──────────────────────────────────────────────────────────

def render(title: str, lines: list, idx: int, last_heard: str):
    os.system("clear")
    total = len(lines)

    print(f"\n  ♫  {title}   [{idx + 1} / {total}]")
    print(f"  {'─' * 52}\n")

    # Previous line (dimmed context)
    if idx > 0:
        print(f"  \033[2m{lines[idx - 1]['display']}\033[0m")

    # Current line — bright
    print(f"\n  \033[1m▶  {lines[idx]['display']}\033[0m\n")

    # Next line (dimmed context)
    if idx + 1 < total:
        print(f"  \033[2m{lines[idx + 1]['display']}\033[0m")

    print(f"\n  {'─' * 52}")
    print(f"  heard: {last_heard[:60]}" if last_heard else "")


# ── Main ──────────────────────────────────────────────────────────────────────

async def main():
    if len(sys.argv) < 2:
        print("Usage: python live_lyrics.py dole_dole.json")
        sys.exit(1)

    load_dotenv()
    api_key = os.getenv("sarvam_token")
    if not api_key:
        print("sarvam_token not found"); sys.exit(1)

    path = sys.argv[1]
    if not os.path.exists(path):
        print(f"File not found: {path}"); sys.exit(1)

    title, lines = load_bhajan(path)
    total        = len(lines)
    current      = 0
    last_heard   = ""

    client  = AsyncSarvamAI(api_subscription_key=api_key)
    audio_q = asyncio.Queue()
    loop    = asyncio.get_running_loop()

    def audio_callback(indata, frames, time_info, status):
        pcm = (indata[:, 0] * 32767).astype(np.int16).tobytes()
        loop.call_soon_threadsafe(audio_q.put_nowait, pcm)

    render(title, lines, current, last_heard)

    async with client.speech_to_text_streaming.connect(
        model         = MODEL,
        mode          = MODE,
        language_code = LANGUAGE,
        sample_rate   = SAMPLE_RATE,
        flush_signal  = True,
    ) as ws:

        async def sender():
            while True:
                pcm = await audio_q.get()
                await ws.transcribe(
                    audio       = pcm_to_wav_b64(pcm),
                    encoding    = "audio/wav",
                    sample_rate = SAMPLE_RATE,
                )

        async def flusher():
            while True:
                await asyncio.sleep(FLUSH_SEC)
                await ws.flush()

        async def receiver():
            nonlocal current, last_heard
            async for msg in ws:
                if msg.type != "data":
                    continue
                text = (msg.data.transcript or "").strip()
                if not text:
                    continue

                last_heard = text

                if current < total - 1:
                    new_idx, score = try_advance(text, lines, current)
                    if new_idx != current:
                        current = new_idx

                render(title, lines, current, last_heard)

        with sd.InputStream(
            samplerate = SAMPLE_RATE,
            channels   = 1,
            dtype      = "float32",
            blocksize  = CHUNK_FRAMES,
            callback   = audio_callback,
        ):
            print(f"\n  Mic open — sing!   Ctrl+C to stop.\n")
            await asyncio.gather(sender(), flusher(), receiver())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        os.system("clear")
        print("\n\n  Jai Swaminarayan.\n")
