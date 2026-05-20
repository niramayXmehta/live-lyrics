"""
Whisper Gujarati Bhajan Tester
==============================
Tests three models (tiny, medium, large-v3) on your audio clip
so you can compare accuracy vs speed before building the live app.

SETUP (run once):
    pip install faster-whisper

USAGE:
    python test_whisper_gujarati.py path/to/your_bhajan.m4a

Supports: .m4a, .mp3, .wav, .ogg
"""

import sys
import time
from pathlib import Path

try:
    from faster_whisper import WhisperModel
except ImportError:
    print("❌  faster-whisper not installed. Run: pip install faster-whisper")
    sys.exit(1)


# ── Config ──────────────────────────────────────────────────────────────────

MODELS_TO_TEST = [
    ("tiny",     "Fastest, least accurate"),
    ("medium",   "Sweet spot — try this first"),
    ("large-v3", "Most accurate, ~2× slower than medium"),
]

LANGUAGE = "gu"   # Gujarati
CHUNK_SECONDS = 1.5   # Simulated live chunk size


# ── Helpers ─────────────────────────────────────────────────────────────────

def format_time(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m:02d}:{s:02d}"


def transcribe_full(model_size: str, audio_path: str) -> dict:
    """Transcribe the whole file and return segments + timing."""
    print(f"\n  Loading {model_size}...", end=" ", flush=True)

    # device="auto" picks MPS on Apple Silicon, CPU otherwise
    model = WhisperModel(model_size, device="auto", compute_type="int8")
    print("done.")

    start = time.perf_counter()
    segments, info = model.transcribe(
        audio_path,
        language=LANGUAGE,
        beam_size=5,
        vad_filter=True,          # skip silence automatically
        vad_parameters=dict(min_silence_duration_ms=500),
    )
    segments = list(segments)   # force evaluation
    elapsed = time.perf_counter() - start

    return {
        "model": model_size,
        "segments": segments,
        "elapsed": elapsed,
        "audio_duration": info.duration,
        "language_probability": info.language_probability,
    }


def simulate_live_chunks(segments, chunk_size: float = CHUNK_SECONDS):
    """
    Show what the live app would 'see' at each chunk boundary.
    Groups segments by which chunk they fall into.
    """
    if not segments:
        return []

    audio_duration = max(s.end for s in segments)
    chunks = []
    t = 0.0
    while t < audio_duration:
        chunk_end = t + chunk_size
        # Words that ended within this chunk
        chunk_text = " ".join(
            s.text.strip()
            for s in segments
            if s.start >= t and s.end <= chunk_end
        ).strip()
        if chunk_text:
            chunks.append((t, chunk_end, chunk_text))
        t = chunk_end
    return chunks


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: python test_whisper_gujarati.py path/to/bhajan.m4a")
        sys.exit(1)

    audio_path = sys.argv[1]
    if not Path(audio_path).exists():
        print(f"❌  File not found: {audio_path}")
        sys.exit(1)

    print(f"\n🎵  File  : {audio_path}")
    print(f"🌐  Lang  : Gujarati (gu)")
    print(f"⏱️   Chunk : {CHUNK_SECONDS}s  (simulated live window)\n")
    print("=" * 60)

    results = []

    for model_size, description in MODELS_TO_TEST:
        print(f"\n▶  Model: {model_size}  —  {description}")
        print("-" * 60)

        try:
            result = transcribe_full(model_size, audio_path)
        except Exception as e:
            print(f"  ⚠️  Failed: {e}")
            continue

        segments   = result["segments"]
        elapsed    = result["elapsed"]
        duration   = result["audio_duration"]
        lang_prob  = result["language_probability"]
        rtf        = elapsed / duration if duration > 0 else 0  # real-time factor

        print(f"\n  Audio duration   : {format_time(duration)}")
        print(f"  Inference time   : {elapsed:.1f}s  (RTF {rtf:.2f}x)")
        print(f"  Language conf    : {lang_prob*100:.0f}%")
        print(f"  Segments found   : {len(segments)}")

        if rtf < 1.0:
            print(f"  ✅  Faster than real-time — live use is viable")
        else:
            print(f"  ⚠️  Slower than real-time — may lag live")

        print(f"\n  ── Full transcription ──")
        for seg in segments:
            print(f"  [{format_time(seg.start)} → {format_time(seg.end)}]  {seg.text.strip()}")

        print(f"\n  ── Simulated live chunks ({CHUNK_SECONDS}s each) ──")
        chunks = simulate_live_chunks(segments)
        if chunks:
            for (t_start, t_end, text) in chunks:
                print(f"  [{format_time(t_start)}–{format_time(t_end)}]  {text}")
        else:
            print("  (no speech detected)")

        results.append({
            "model": model_size,
            "rtf": rtf,
            "segments": len(segments),
            "lang_prob": lang_prob,
        })

    # ── Summary ──────────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"  {'Model':<12}  {'RTF':>6}  {'Segments':>9}  {'Lang conf':>10}")
    print(f"  {'-'*12}  {'-'*6}  {'-'*9}  {'-'*10}")
    for r in results:
        viable = "✅" if r["rtf"] < 1.0 else "⚠️ "
        print(
            f"  {r['model']:<12}  {r['rtf']:>5.2f}x  {r['segments']:>9}  "
            f"{r['lang_prob']*100:>9.0f}%  {viable}"
        )

    print("\n💡  Next step:")
    print("    If medium/large-v3 transcription looks recognisably Gujarati,")
    print("    we build the live app with faster-whisper + rapidfuzz matching.")
    print("    If not, we fall back to tap-at-verse-boundary mode.\n")


if __name__ == "__main__":
    main()