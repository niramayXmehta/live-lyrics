"""
Bhajan ASR Comparison: Spoken vs Sung (v3)
==========================================
Transcribes whole file in chunks — simulates live app behaviour,
avoids hallucinated repetitions from feeding long audio at once.

SETUP:
    pip install faster-whisper librosa soundfile indic-transliteration numpy

FILES NEEDED (same folder):
    bhajan_speak.m4a
    bhajan_sing.m4a

USAGE:
    python bhajan_compare.py
"""

import time
import warnings
import numpy as np
warnings.filterwarnings("ignore")

from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate


# ── Config ────────────────────────────────────────────────────────────────────

CHUNK_SEC    = 7     # seconds per chunk — long enough for a full line
OVERLAP_SEC  = 1     # overlap between chunks so we don't cut words mid-syllable
MODEL_SIZE   = "large-v3"


# ── Transliteration ───────────────────────────────────────────────────────────

def to_roman(text: str) -> str:
    if not text or text.startswith("["):
        return text
    has_gujarati   = any('\u0A80' <= c <= '\u0AFF' for c in text)
    has_devanagari = any('\u0900' <= c <= '\u097F' for c in text)
    if has_gujarati:
        return transliterate(text, sanscript.GUJARATI, sanscript.ITRANS)
    elif has_devanagari:
        return "[⚠️  Devanagari — model confused Gujarati for Hindi]"
    return text


# ── Chunked transcription ────────────────────────────────────────────────────

def load_audio(path: str, sr: int = 16000):
    """Load any audio format as a 16kHz mono numpy array."""
    import librosa
    audio, _ = librosa.load(path, sr=sr, mono=True)
    return audio, sr


def transcribe_chunked(audio: np.ndarray, sr: int, model) -> list[dict]:
    """
    Split audio into overlapping chunks, transcribe each, return list of:
        { chunk_index, start_sec, end_sec, raw, roman }
    """
    chunk_samples   = int(CHUNK_SEC   * sr)
    overlap_samples = int(OVERLAP_SEC * sr)
    step            = chunk_samples - overlap_samples

    chunks = []
    i = 0
    start = 0
    while start < len(audio):
        end   = min(start + chunk_samples, len(audio))
        chunk = audio[start:end]

        segments, _ = model.transcribe(
            chunk,
            language="gu",
            beam_size=5,
            vad_filter=True,            # fine per-chunk — only skips silent chunks
            no_speech_threshold=0.5,
        )
        raw = " ".join(s.text.strip() for s in segments).strip()

        chunks.append({
            "idx":       i,
            "start_sec": round(start / sr, 1),
            "end_sec":   round(end   / sr, 1),
            "raw":       raw,
            "roman":     to_roman(raw),
        })

        i     += 1
        start += step

    return chunks


# ── Main ─────────────────────────────────────────────────────────────────────

FILES = {"SPOKEN": "bhajan_speak.m4a", "SUNG": "bhajan_sing.m4a"}

def fmt(t): 
    return f"{int(t//60):02d}:{t%60:04.1f}"

if __name__ == "__main__":
    import os
    from faster_whisper import WhisperModel

    print(f"\n  Loading {MODEL_SIZE}...", end=" ", flush=True)
    model = WhisperModel(MODEL_SIZE, device="auto", compute_type="int8")
    print("done.\n")

    print("=" * 65)
    print(f"  BHAJAN CHUNKED TRANSCRIPTION  (chunk={CHUNK_SEC}s, overlap={OVERLAP_SEC}s)")
    print("=" * 65)

    for label, filepath in FILES.items():
        if not os.path.exists(filepath):
            print(f"\n⚠️  Missing: {filepath} — skipping")
            continue

        print(f"\n{'─'*65}")
        print(f"  🎵  {label}  ({filepath})")
        print(f"{'─'*65}")

        audio, sr = load_audio(filepath)
        duration  = len(audio) / sr
        print(f"  Duration: {fmt(duration)}  ({len(audio)} samples @ {sr}Hz)\n")

        t0     = time.perf_counter()
        chunks = transcribe_chunked(audio, sr, model)
        elapsed = time.perf_counter() - t0

        full_roman = []
        for c in chunks:
            tag = f"[{fmt(c['start_sec'])}–{fmt(c['end_sec'])}]"
            if c["raw"]:
                print(f"  {tag}")
                print(f"    Raw   : {c['raw']}")
                if c["roman"] != c["raw"]:
                    print(f"    Roman : {c['roman']}")
                full_roman.append(c["roman"] or c["raw"])
            else:
                print(f"  {tag}  (silence / no speech)")

        print(f"\n  ── Full Roman transcript ──")
        print(f"  {' / '.join(full_roman)}")
        print(f"\n  Total inference: {elapsed:.1f}s for {duration:.1f}s audio  (RTF {elapsed/duration:.2f}x)")

    print("\n" + "=" * 65)
    print("  Compare the Full Roman lines against your b1_en.txt.")
    print("  Each chunk = what the live app sees every 7 seconds.")
    print("=" * 65 + "\n")