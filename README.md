# Bhajan Live Lyrics — Project Notes

Live, automated lyrics display for Gujarati bhajans. Mic picks up singing,
lines advance automatically. No operator required mid-song.

---

## The Problem

Traditional karaoke/Spotify-style sync is pre-timed against a fixed recording.
That doesn't work for live Sabha singing where:

- Tempo varies every performance
- No reference recording exists to align against
- Nobody is free to manually tap-advance lyrics mid-song

What's needed is real-time speech detection during singing — the system listens
to live audio and figures out where in the lyric sheet the singers currently are.

---

## Core Pipeline (current)

```
Live mic
    ↓
3-second audio chunks
    ↓
IndicConformer RNNT (local, Gujarati)
    ↓
Gujarati script output
    ↓
rapidfuzz partial_ratio match against "guj" field in lyric JSON
    ↓
forward-only pointer advances line index
    ↓
"display" field shown on screen (prev dimmed, current bold, next 2 dimmed)
```

Key constraint: the lyric pointer only ever moves forward. A bad ASR chunk
causes a pause, not a jump back. The system only needs to detect "have we
moved past line N?" — not perfectly transcribe everything.

---

## ASR Model Decisions

### Whisper — evaluated, not used

Tested faster-whisper large-v3 on spoken and sung Gujarati.

- Spoken: clean output, matchable
- Sung: hallucination on longer audio

Whisper is seq2seq — the decoder generates tokens autoregressively, influenced
by prior output not just audio. On ambiguous singing audio it can loop, repeating
phrases that aren't there. Chunking to 7s mitigates but doesn't eliminate this.
`repetition_penalty` was rejected because bhajans genuinely repeat lines.

Whisper medium confuses Gujarati for Hindi (outputs Devanagari — unusable).
Large-v3 at 2.5× RTF locally is too slow. Groq API would fix the speed but
hallucination is an architectural issue, not a speed issue.

**Verdict: not chosen.**

### Sarvam Saaras v3 — evaluated, kept as parallel option

Cloud API. WebSocket streaming. Indian-built, Gujarati-native.

Tested both `transcribe` (Gujarati output) and `translit` (Roman output directly).
Processing latency was good (~0.18s per segment). Main issue was VAD — stretched
syllables in singing look like silence to the VAD, which fires too early, sends
a fragment, and misses the next phrase while processing.

Mitigation attempted: three concurrent asyncio tasks (sender / flusher / receiver),
flush every 2s to force output regardless of VAD. Works for speech. For singing
with held notes it still misfires.

The translit mode is interesting: Roman output directly from the API, no
indic-transliteration step needed. If used, match against the "match" field in
the JSON. TODO: rename "match" to "eng" in live_lyrics.py when convenient —
the field is currently named "match" to avoid breaking things.

**Verdict: viable for speech, has VAD issues for singing. Kept as live_lyrics.py.
Primary path is IndicConformer.**

### IndicConformer (ai4bharat/indic-conformer-600m-multilingual) — chosen

AI4Bharat / IIT Madras. 600M parameters, MIT licensed. Trained on all 22
Indian scheduled languages including Gujarati. First run downloads ~2.4GB,
cached after that. Model is gated on HuggingFace — request access then
`huggingface-cli login`.

Uses RNNT decoding — not autoregressive seq2seq, cannot hallucinate in the
way Whisper does. Repeated output means the audio actually repeated.

Tested results on Dole Dole bhajan:
- CTC: fast but breaks words on vowel elongation (e.g. "daraba revo" instead
  of "darabAra revo")
- RNNT: cleaner on sung audio, words stay whole. RTF ~0.04× (basically instant)

RNNT chosen over CTC for live singing.

Outputs Gujarati script directly → matched against "guj" field in JSON.
No transliteration step at all in the matching path. This is cleaner than
the original approach (which went Gujarati → HK Roman on both sides).

**Verdict: chosen as primary ASR.**

---

## Matching Strategy

### Forward-only pointer with score differential

Lookahead window is 2 lines. Advance rules:

```
jump 1 line  →  score >= 65
jump 2 lines →  score >= 80  AND  score > stay_score + 15
```

Lookahead was originally 6, then 3, now 2. Reduced because:
- The display only shows 2 lines ahead, so jumping to a line not on screen
  makes no sense
- Repeated refrains were causing false jumps too far ahead

Larger jumps require both high absolute confidence AND clearly beating the
stay-put score. This prevents the refrain from matching a distant line.

### Why partial_ratio

`rapidfuzz partial_ratio` handles:
- Vowel elongation from singing ("jAdashe" vs "jyAM dashe")
- Word merges ("digapADevo" vs "digapADa")
- Partial phrase matches within the lookahead window

### Chunk size

Currently 3s. 2s is too short for a full sung phrase (held notes eat the
window). 4s adds unnecessary lag. 3s gives a complete phrase with ~0.5-1s
latency.

---

## Lyric JSON Format

One file per bhajan. Flat ordered array — no chorus markers, no (2), no ...
Every repeated line written out explicitly.

```json
{
  "title": "Dole Dole",
  "lines": [
    {
      "display": "Dole dole jyaan dashe digpaala",
      "match":   "dole dole jyaan dashe digpaala",
      "guj":     "ડોલે ડોલે જ્યાં દશે દિગ્પાળ"
    }
  ]
}
```

- `guj`     — Gujarati script. Used by live_terminal.py (IndicConformer) for matching
- `match`   — HK Roman (indic-transliteration). Used by live_lyrics.py (Sarvam) for matching
              TODO: rename to "eng" in live_lyrics.py when convenient
- `display` — shown on screen exactly as written. Edit freely — emoji, spacing, capitalisation,
              anything. Never used for matching.

### Why three fields

IndicConformer outputs Gujarati → match Gujarati to Gujarati directly, no noise.
Sarvam translit outputs Roman → match Roman to Roman directly.
Both display from the same "display" field.
Keeping both fields means either ASR path works with the same JSON.

---

## Lyric JSON Generation (build_json.py)

Takes a Gujarati .txt file (one line per lyric line), runs
indic-transliteration HK scheme on each line, outputs JSON with all three
fields. Offline, instant, no API.

Why indic-transliteration over Sarvam transliterate API:
- Sarvam is a translation/interpretation model, not pure script conversion.
  It changes words rather than just converting script.
- indic-transliteration is rule-based, deterministic, identical output every
  time. "ડોલે" always becomes "Dole".
- No API key, no network, no cost.

Why HK scheme over ITRANS:
- ITRANS produces "harisvaameeno" — phonetically precise but reads awkwardly
- HK is cleaner for display and matching purposes

After generating: edit "display" fields for styling. "match" and "guj" never
need to be touched manually.

Naming convention:
```
lyrics/dole_dole_gu.txt  →  lyrics/dole_dole_en.json
```

Run from root:
```bash
python src/build_json.py lyrics/dole_dole_gu.txt
python src/build_json.py lyrics/*_gu.txt   # all at once
```

---

## Terminal Display

```
  ♫  Dole Dole   [3 / 19]
  ─────────────────────────────────────────────────────

  dimmed   evo maaraa hariswaameeno darabaara

  BOLD ▶   he aavyaa dhaama thakee dharaNeeyaa

  dimmed   jevo maaraa hariswaameeno darabaara
  dimmed   evo maaraa hariswaameeno darabaara

  ─────────────────────────────────────────────────────
  heard: he Avyo dhAma thakI dharaNIye  (78%)
```

Previous line (context), current (bold), next 2 (dimmed). Lookahead and
display are deliberately in sync — you can only jump to lines you can see.

---

## Files

| File | Purpose |
|---|---|
| `src/live_terminal.py` | **Primary live script** — IndicConformer RNNT, terminal display |
| `src/live_lyrics.py` | Sarvam WebSocket version — kept as parallel path |
| `src/live_sarvam.py` | Raw Sarvam streaming debug/test script |
| `src/build_json.py` | Gujarati .txt → lyric JSON (indic-transliteration HK) |
| `src/sarvam_compare.py` | Batch API accuracy test — spoken vs sung, both modes |
| `src/test_conformer.py` | Standalone IndicConformer CTC+RNNT test on audio files |
| `src/bhajan_compare.py` | Chunked Whisper transcription of spoken vs sung audio |
| `src/whisper.py` | Tests Whisper tiny/medium/large-v3 on a single audio file |
| `src/gu_to_en.py` | Old one-off Gujarati→ITRANS converter (superseded by build_json.py) |
| `src/transcribe_mic.py` | Simple mic → IndicConformer transcript dump |
| `lyrics/*_gu.txt` | Gujarati source lyric files |
| `lyrics/*_en.json` | Generated lyric JSONs (run build_json.py to regenerate) |

---

## Setup

```bash
pip install sounddevice numpy torch torchaudio transformers librosa \
            rapidfuzz indic-transliteration python-dotenv sarvamai

huggingface-cli login   # one time — IndicConformer is gated
```

.env file (project root):
```
sarvam_token=your_key_here
```

---

## Running

Build lyric JSON from Gujarati text:
```bash
python src/build_json.py lyrics/dole_dole_gu.txt
```

Run live with IndicConformer:
```bash
python src/live_terminal.py lyrics/dole_dole_en.json
```

Run live with Sarvam:
```bash
python src/live_lyrics.py lyrics/dole_dole_en.json
```

All scripts run from project root. No ../ paths anywhere.

---

## What's Left to Build

### Immediate
- Build and test lyric JSONs for all bhajans (have the _gu.txt files, just
  need to run build_json.py and check output)
- Real-world test of live_terminal.py while actually singing — tune
  JUMP_THRESHOLDS if it advances too eagerly or gets stuck
- Test Sarvam VAD behaviour on actual singing to see if the 2s flush approach
  is good enough

### Next
- React frontend — fullscreen display for audience screen (monitor/TV)
  - Two views: user (audience-facing) and admin (singer's laptop)
  - User view: current line full brightness, next 2 dimmed, nothing else
  - Admin view: match score, manual forward/back, bhajan switcher, pause mic
- FastAPI backend — wraps the current Python pipeline, exposes WebSocket
  for the frontend
- End-of-bhajan screen: clears display, shows bhajan title + smruti image
  (image path defined in JSON)

### Design notes for frontend (when we get there)
- Aesthetic: devotional, cinematic — not generic SaaS. BAPS media energy.
- Typography first — romanised lyrics need a font that reads well at distance
- Dark mode default for display screen, light mode for admin
- Subtle fade between lines, not instant cut
- Local only — backend on singer's laptop, frontend on second screen.
  No cloud needed. Model is 2.4GB local, mic must be same machine as backend.

### Known issues / still open
- Harmonium interludes: ASR produces nothing during instrument-only passages.
  Display holds on last matched line. Acceptable for now.
- Stanza skipping: if singers skip 2+ stanzas, the 2-line lookahead can't
  auto-recover. Admin manual jump needed (not built yet).
- Multiple voices singing together: degrades ASR accuracy. Mitigated by
  needing only line-level detection.
- Chunk size 3s may need tuning per bhajan depending on singing pace.
- "match" field should be renamed "eng" in live_lyrics.py — currently kept
  as "match" to avoid breaking the Sarvam path.