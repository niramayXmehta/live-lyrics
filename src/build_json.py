"""
build_json.py
=============
Converts Gujarati lyric .txt files into bhajan JSON files
ready for live_terminal.py and live_lyrics.py.

Uses indic-transliteration (HK scheme) — pure rule-based script
conversion, no AI, no word changes, offline, instant.

Each line produces three fields:
    display  — shown on screen (edit freely for styling)
    match    — HK Roman, used by live_lyrics.py (Sarvam translit mode)
               TODO: rename to "eng" in live_lyrics.py when convenient
    guj      — original Gujarati script, used by live_terminal.py (IndicConformer)

Naming convention:
    lyrics/dole_dole_gu.txt  →  lyrics/dole_dole_en.json

Re-runnable — overrides existing JSON so you can update the .txt
and re-run to regenerate at any time.

SETUP:
    pip install indic-transliteration

USAGE:
    python src/build_json.py lyrics/b1_gu.txt
    python src/build_json.py lyrics/*_gu.txt
"""

import json
import os
import sys

from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate


# ── Config ────────────────────────────────────────────────────────────────────

SOURCE = sanscript.GUJARATI
TARGET = sanscript.HK


# ── Helpers ───────────────────────────────────────────────────────────────────

def output_path(input_path: str) -> str:
    """
    lyrics/b1_gu.txt          →  lyrics/b1_en.json
    lyrics/dole_dole_gu.txt   →  lyrics/dole_dole_en.json
    """
    base = os.path.splitext(input_path)[0]
    if base.endswith("_gu"):
        base = base[:-3] + "_en"
    return base + ".json"


def title_from_path(input_path: str) -> str:
    """lyrics/dole_dole_gu.txt  →  Dole Dole"""
    name = os.path.splitext(os.path.basename(input_path))[0]
    if name.endswith("_gu"):
        name = name[:-3]
    return name.replace("_", " ").title()


def to_hk(text: str) -> str:
    return transliterate(text.strip(), SOURCE, TARGET).strip()


# ── Per-file conversion ───────────────────────────────────────────────────────

def convert(input_path: str) -> None:
    out   = output_path(input_path)
    title = title_from_path(input_path)

    with open(input_path, encoding="utf-8") as f:
        raw_lines = [l.rstrip("\n") for l in f]

    lines = [l for l in raw_lines if l.strip()]

    print(f"\n  {os.path.basename(input_path)}  →  {os.path.basename(out)}")
    print(f"  Title : {title}")
    print(f"  Lines : {len(lines)}\n")

    result = []
    for line in lines:
        roman = to_hk(line)
        print(f"  {line}")
        print(f"  → {roman}\n")
        result.append({
            "display": roman,           # edit this for styling — shown on screen
            "match":   roman.lower(),   # HK Roman — used by live_lyrics.py (Sarvam)
            "guj":     line.strip(),    # Gujarati script — used by live_terminal.py (IndicConformer)
        })

    data = {"title": title, "lines": result}

    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"  ✓  Saved → {out}  ({len(result)} lines)\n")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: python src/build_json.py lyrics/b1_gu.txt")
        sys.exit(1)

    input_files = sys.argv[1:]
    missing = [p for p in input_files if not os.path.exists(p)]
    if missing:
        for p in missing:
            print(f"❌  Not found: {p}")
        sys.exit(1)

    print(f"\n  Building JSON for {len(input_files)} file(s)…")
    for path in input_files:
        convert(path)
    print("  Done.\n")


if __name__ == "__main__":
    main()