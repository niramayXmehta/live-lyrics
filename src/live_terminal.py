"""
live_terminal.py
================
Live bhajan lyric tracker — local IndicConformer, terminal display.

Mic → IndicConformer RNNT (Gujarati) → HK transliteration →
fuzzy match → terminal auto-scrolls to current line.

JSON format (from build_json.py):
    { "title": "...", "lines": [ { "display": "...", "match": "..." } ] }

SETUP:
    pip install sounddevice numpy torch torchaudio transformers
                librosa rapidfuzz indic-transliteration

USAGE:
    python live_terminal.py ../lyrics/dole_dole_en.json

Press Ctrl+C to stop.
"""

import sys
import json
import queue
import time
import os
import numpy as np
import torch
from rapidfuzz import fuzz
# indic-transliteration not needed — IndicConformer outputs Gujarati,
# matched directly against the 'guj' field in the JSON.


# ── Config ────────────────────────────────────────────────────────────────────

CHUNK_SEC       = 3
SAMPLE_RATE     = 16000
LOOKAHEAD       = 2
LANGUAGE        = "gu"

# Advance thresholds — same logic as before
JUMP_THRESHOLDS = {
    1: (65, 0),    # jump 1: score >= 65
    2: (80, 15),   # jump 2: score >= 80 AND > stay + 15
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def load_bhajan(path: str):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["title"], data["lines"]




def clear():
    os.system("cls" if os.name == "nt" else "clear")


# ── Terminal display ──────────────────────────────────────────────────────────

def render(title: str, lines: list, idx: int, last_heard: str, last_score: float):
    clear()
    total = len(lines)

    print(f"\n  ♫  {title}   [{idx + 1} / {total}]")
    print(f"  {'─' * 52}\n")

    # Previous line — dimmed
    if idx > 0:
        print(f"  \033[2m{lines[idx - 1]['display']}\033[0m")

    # Current line — bold
    print(f"\n  \033[1m▶  {lines[idx]['display']}\033[0m\n")

    # Next 2 lines — dimmed
    if idx + 1 < total:
        print(f"  \033[2m{lines[idx + 1]['display']}\033[0m")
    if idx + 2 < total:
        print(f"  \033[2m{lines[idx + 2]['display']}\033[0m")

    print(f"\n  {'─' * 52}")
    if last_heard:
        print(f"  heard: {last_heard[:60]}  ({last_score:.0f}%)")
    print(f"\n  [Ctrl+C to stop]")


def render_end(title: str):
    clear()
    print(f"\n  {'─' * 52}")
    print(f"\n  ♫  {title}")
    print(f"\n  Jai Swaminarayan.")
    print(f"\n  {'─' * 52}\n")


# ── Fuzzy match ───────────────────────────────────────────────────────────────

def try_advance(heard_gu: str, lines: list, current: int) -> tuple[int, float]:
    """
    Forward-only match. heard_gu is Gujarati script directly from IndicConformer.
    Matches against lines[i]['guj'] which is the original Gujarati from build_json.py.
    No transliteration needed — same script both sides.
    """
    stay_score  = fuzz.partial_ratio(heard_gu, lines[current]["guj"])
    window_end  = min(current + 1 + LOOKAHEAD, len(lines))
    best_score  = 0.0
    best_jump   = 0

    for i, line in enumerate(lines[current + 1 : window_end], start=1):
        score = fuzz.partial_ratio(heard_gu, line["guj"])
        if score > best_score:
            best_score = score
            best_jump  = i

    if best_jump == 0:
        return current, stay_score

    min_score, min_gap = JUMP_THRESHOLDS.get(best_jump, (95, 25))
    if best_score >= min_score and best_score > stay_score + min_gap:
        return current + best_jump, best_score

    return current, stay_score


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: python live_terminal.py ../lyrics/dole_dole_en.json")
        sys.exit(1)

    path = sys.argv[1]
    if not os.path.exists(path):
        print(f"❌  File not found: {path}")
        sys.exit(1)

    title, lines = load_bhajan(path)
    total = len(lines)

    print(f"\n  Loading IndicConformer…")
    from transformers import AutoModel
    model = AutoModel.from_pretrained(
        "ai4bharat/indic-conformer-600m-multilingual",
        trust_remote_code=True
    )
    model.eval()
    print("  Model ready.\n")

    import sounddevice as sd

    audio_q     = queue.Queue()
    current_idx = 0
    last_score  = 0.0
    last_heard  = ""

    def audio_callback(indata, frames, time_info, status):
        audio_q.put(indata[:, 0].copy())

    render(title, lines, current_idx, last_heard, last_score)
    print("\n  Starting mic — sing when ready…\n")
    time.sleep(1)

    chunk_frames = CHUNK_SEC * SAMPLE_RATE
    stream = sd.InputStream(
        samplerate = SAMPLE_RATE,
        channels   = 1,
        dtype      = "float32",
        blocksize  = chunk_frames,
        callback   = audio_callback,
    )
    stream.start()

    try:
        while True:
            try:
                audio_np = audio_q.get(timeout=10)
            except queue.Empty:
                continue

            # Skip silence
            if float(np.sqrt(np.mean(audio_np ** 2))) < 0.005:
                continue

            # Run RNNT — outputs Gujarati script
            wav_tensor = torch.tensor(audio_np).unsqueeze(0)
            try:
                raw = model(wav_tensor, LANGUAGE, "rnnt")
            except Exception as e:
                continue

            gu_text = (raw or "").strip()
            if not gu_text:
                continue

            last_heard = gu_text   # shown in terminal as "heard:"

            if current_idx >= total - 1:
                render_end(title)
                continue

            current_idx, last_score = try_advance(gu_text, lines, current_idx)
            render(title, lines, current_idx, last_heard, last_score)

    except KeyboardInterrupt:
        stream.stop()
        print("\n\n  Stopped. Jai Swaminarayan.\n")


if __name__ == "__main__":
    main()