"""
sarvam_compare.py
=================
Sends spoken and sung bhajan audio to Sarvam Saaras v3 via the Batch API.
No 30s file limit. Handles files up to 1 hour.

Runs two jobs (one per mode) — both audio files uploaded to each:

    Job 1: mode=transcribe  →  Gujarati script output
    Job 2: mode=translit    →  Roman/English output

The SDK's wait_until_complete() handles polling. Results are saved to
../output/transcripts/ and also printed to the terminal.

SETUP:
    pip install sarvamai python-dotenv

USAGE:
    python sarvam_compare.py
"""

import os
import sys
import json
import time

from dotenv import load_dotenv
from sarvamai import SarvamAI


# ── Config ────────────────────────────────────────────────────────────────────

LANGUAGE    = "gu-IN"
MODEL       = "saaras:v3"
MODES       = ["transcribe", "translit"]
OUTPUT_DIR  = "output/transcripts"

AUDIO_FILES = {
    "SPOKEN": "audio/bhajan_speak.m4a",
    "SUNG":   "audio/bhajan_sing.m4a",
}


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    load_dotenv()
    api_key = os.getenv("sarvam_token")
    if not api_key:
        print("❌  sarvam_token not found in .env")
        sys.exit(1)

    client = SarvamAI(api_subscription_key=api_key)

    # Check audio files exist before starting any jobs
    missing = [p for p in AUDIO_FILES.values() if not os.path.exists(p)]
    if missing:
        for p in missing:
            print(f"❌  Missing: {p}")
        sys.exit(1)

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    W = 60
    print(f"\n{'═' * W}")
    print(f"  SARVAM SAARAS v3  —  SPOKEN vs SUNG  (Batch API)")
    print(f"  model={MODEL}  lang={LANGUAGE}")
    print(f"{'═' * W}\n")

    results = {}   # mode → { label → transcript }

    for mode in MODES:
        mode_output_dir = os.path.join(OUTPUT_DIR, mode)
        os.makedirs(mode_output_dir, exist_ok=True)

        print(f"  [{mode}]  Creating job...", end=" ", flush=True)

        job = client.speech_to_text_job.create_job(
            model=MODEL,
            mode=mode,
            language_code=LANGUAGE,
        )

        job.upload_files(file_paths=list(AUDIO_FILES.values()))
        job.start()

        print(f"submitted. Waiting for completion...", end=" ", flush=True)
        t0 = time.perf_counter()
        job.wait_until_complete()
        elapsed = time.perf_counter() - t0
        print(f"done ({elapsed:.1f}s)")

        # Download JSON outputs to mode subfolder
        job.download_outputs(output_dir=mode_output_dir)

        # Read back the downloaded JSON files and extract transcripts
        results[mode] = {}
        for label, audio_path in AUDIO_FILES.items():
            base     = os.path.splitext(os.path.basename(audio_path))[0]
            json_path = os.path.join(mode_output_dir, f"{base}.json")

            if not os.path.exists(json_path):
                results[mode][label] = f"[no output file found at {json_path}]"
                continue

            with open(json_path, encoding="utf-8") as f:
                data = json.load(f)

            # transcript is at the top level
            results[mode][label] = data.get("transcript", "[transcript key not found]")

    # ── Print results ─────────────────────────────────────────────────────────

    print(f"\n{'═' * W}")
    print(f"  RESULTS")
    print(f"{'═' * W}")

    for mode in MODES:
        print(f"\n  ── {mode} ──")
        for label in AUDIO_FILES:
            text = results.get(mode, {}).get(label, "[missing]")
            print(f"\n  {label}:")
            # Word-wrap at ~75 chars
            words, line = text.split(), "    "
            for w in words:
                if len(line) + len(w) + 1 > 76:
                    print(line)
                    line = "    " + w + " "
                else:
                    line += w + " "
            if line.strip():
                print(line)

    print(f"\n  Output JSON files saved to: {OUTPUT_DIR}/")
    print(f"{'═' * W}\n")


if __name__ == "__main__":
    main()