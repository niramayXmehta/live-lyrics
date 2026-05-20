"""
live_sarvam.py
==============
Live mic → Sarvam streaming → prints transcript in real time.

Three concurrent tasks:
  sender   — continuously sends 0.5s audio chunks to the WebSocket
  flusher  — forces a response every FLUSH_SEC seconds (no VAD dependency)
  receiver — prints transcripts as they arrive

VAD is tuned to NOT fire on brief singing pauses (stretched syllables,
breaths between lines). The flusher is the trigger, not VAD.

Change MODE:
    "translit"    →  Roman / English
    "transcribe"  →  Gujarati script

SETUP:
    pip install sarvamai python-dotenv sounddevice numpy

USAGE:
    python live_sarvam.py
"""

import asyncio
import base64
import io
import os
import struct
import sys
import numpy as np
from dotenv import load_dotenv
from sarvamai import AsyncSarvamAI
import sounddevice as sd


# ── Config ────────────────────────────────────────────────────────────────────

SAMPLE_RATE  = 16000
CHUNK_FRAMES = 8000     # 0.5s per chunk sent to websocket
FLUSH_SEC    = 2        # force a response every N seconds regardless of VAD
LANGUAGE     = "gu-IN"
MODEL        = "saaras:v3"
MODE         = "translit"   # "transcribe" for Gujarati script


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


# ── Main ──────────────────────────────────────────────────────────────────────

async def main():
    load_dotenv()
    api_key = os.getenv("sarvam_token")
    if not api_key:
        print("sarvam_token not found"); sys.exit(1)

    client  = AsyncSarvamAI(api_subscription_key=api_key)
    audio_q = asyncio.Queue()
    loop    = asyncio.get_running_loop()

    def audio_callback(indata, frames, time_info, status):
        pcm = (indata[:, 0] * 32767).astype(np.int16).tobytes()
        loop.call_soon_threadsafe(audio_q.put_nowait, pcm)

    async with client.speech_to_text_streaming.connect(
        model          = MODEL,
        mode           = MODE,
        language_code  = LANGUAGE,
        sample_rate    = SAMPLE_RATE,
        flush_signal   = True,

        # VAD tuned for singing — don't end a segment on a brief pause.
        # A stretched syllable or breath between lines should not look like silence.
        # negative_frames_count: how many silence frames in the window before segment ends.
        # negative_frames_window: the sliding window size.
        # Setting both high means it takes a long unbroken silence to fire VAD.
        negative_speech_threshold = "0.15",  # frame rarely classified as silence
        negative_frames_count     = "80",    # needs 80 silence frames in window
        negative_frames_window    = "120",   # large window to count over
    ) as ws:

        async def sender():
            """Continuously feed audio chunks into the WebSocket."""
            while True:
                pcm = await audio_q.get()
                await ws.transcribe(
                    audio       = pcm_to_wav_b64(pcm),
                    encoding    = "audio/wav",
                    sample_rate = SAMPLE_RATE,
                )

        async def flusher():
            """Force a response every FLUSH_SEC seconds.
            This is the main trigger — we don't rely on VAD to fire."""
            while True:
                await asyncio.sleep(FLUSH_SEC)
                await ws.flush()

        async def receiver():
            """Print transcripts as they arrive."""
            async for msg in ws:
                if msg.type == "data":
                    text = (msg.data.transcript or "").strip()
                    if text:
                        print(text)

        with sd.InputStream(
            samplerate = SAMPLE_RATE,
            channels   = 1,
            dtype      = "float32",
            blocksize  = CHUNK_FRAMES,
            callback   = audio_callback,
        ):
            print(f"  mode: {MODE}  |  flush every {FLUSH_SEC}s  |  Ctrl+C to stop\n")
            await asyncio.gather(sender(), flusher(), receiver())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n  Stopped.\n")