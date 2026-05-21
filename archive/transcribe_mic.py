"""
transcribe_mic.py
=================
Listens to mic, transcribes in Gujarati via IndicConformer RNNT,
saves everything to a timestamped txt file.

USAGE:
    python transcribe_mic.py

Press Ctrl+C to stop.
"""

import time
import queue
import os
import numpy as np

CHUNK_SEC   = 4
SAMPLE_RATE = 16000
LANGUAGE    = "gu"

audio_queue: queue.Queue = queue.Queue()


def audio_callback(indata, frames, time_info, status):
    audio_queue.put(indata[:, 0].copy())


def main():
    from transformers import AutoModel
    import torch
    import sounddevice as sd

    print("\n  Loading IndicConformer...", end=" ", flush=True)
    model = AutoModel.from_pretrained(
        "ai4bharat/indic-conformer-600m-multilingual",
        trust_remote_code=True
    )
    model.eval()
    print("done.\n")

    out_path = f"transcript_{time.strftime('%Y%m%d_%H%M%S')}.txt"
    out_file = open(out_path, "w", encoding="utf-8")
    out_file.write(f"Started: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    out_file.write("─" * 50 + "\n\n")
    out_file.flush()

    print(f"  Saving to: {out_path}")
    print("  Listening — press Ctrl+C to stop.\n")

    chunk_frames = CHUNK_SEC * SAMPLE_RATE
    stream = sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="float32",
        blocksize=chunk_frames,
        callback=audio_callback,
    )
    stream.start()

    try:
        while True:
            try:
                audio_np = audio_queue.get(timeout=10)
            except queue.Empty:
                continue

            # Skip silence
            rms = float(np.sqrt(np.mean(audio_np ** 2)))
            if rms < 0.005:
                continue

            wav = torch.tensor(audio_np).unsqueeze(0)
            try:
                raw = model(wav, LANGUAGE, "rnnt")
            except Exception as e:
                print(f"  [error: {e}]")
                continue

            text = (raw or "").strip()
            if not text:
                continue

            t = time.strftime("%H:%M:%S")
            line = f"[{t}]  {text}"
            print(f"  {line}")
            out_file.write(line + "\n")
            out_file.flush()

    except KeyboardInterrupt:
        stream.stop()
        out_file.write(f"\n\nStopped: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        out_file.close()
        print(f"\n  Stopped. Saved to {out_path}\n")


if __name__ == "__main__":
    main()
