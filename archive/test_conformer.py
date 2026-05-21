"""
IndicConformer Gujarati Test
=============================
Uses ai4bharat/indic-conformer-600m-multilingual with CTC decoding.

CTC = no hallucination. Each audio frame independently predicts a character.
No autoregressive decoder, so it can't spiral like Whisper does.

SETUP:
    pip install transformers torch torchaudio indic-transliteration

FILES NEEDED (same folder):
    bhajan_speak.m4a
    bhajan_sing.m4a

USAGE:
    python test_conformer.py
"""

import time
import torch
import torchaudio
import warnings
warnings.filterwarnings("ignore")

from transformers import AutoModel
from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate


# ── Config ────────────────────────────────────────────────────────────────────

MODEL_ID     = "ai4bharat/indic-conformer-600m-multilingual"
LANGUAGE     = "gu"
FILES        = {"SPOKEN": "bhajan_speak.m4a", "SUNG": "bhajan_sing.m4a"}
TARGET_SR    = 16000


# ── Helpers ───────────────────────────────────────────────────────────────────

def load_wav(path: str) -> torch.Tensor:
    import librosa
    audio, _ = librosa.load(path, sr=TARGET_SR, mono=True)
    return torch.tensor(audio).unsqueeze(0)


def to_roman(text: str) -> str:
    if not text or text.startswith("["):
        return text
    has_gujarati = any('\u0A80' <= c <= '\u0AFF' for c in text)
    if has_gujarati:
        return transliterate(text, sanscript.GUJARATI, sanscript.ITRANS)
    return text   # already Roman


# ── Main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import os

    print(f"\n  Loading {MODEL_ID}...")
    print("  (first run downloads ~2.4GB — subsequent runs use cache)\n")

    model = AutoModel.from_pretrained(MODEL_ID, trust_remote_code=True)
    model.eval()

    print("=" * 60)
    print("  IndicConformer — CTC decoding (no hallucination)")
    print("=" * 60)

    for label, filepath in FILES.items():
        if not os.path.exists(filepath):
            print(f"\n⚠️  Missing: {filepath} — skipping {label}")
            continue

        print(f"\n{'─'*60}")
        print(f"  🎵  {label}  ({filepath})")
        print(f"{'─'*60}")

        wav      = load_wav(filepath)
        duration = wav.shape[1] / TARGET_SR

        # CTC decoding — fast, no hallucination
        t0  = time.perf_counter()
        out_ctc = model(wav, LANGUAGE, "ctc")
        t_ctc   = time.perf_counter() - t0

        # RNNT decoding — slower, slightly more accurate
        t0  = time.perf_counter()
        out_rnnt = model(wav, LANGUAGE, "rnnt")
        t_rnnt   = time.perf_counter() - t0

        for tag, raw, elapsed in [("CTC ", out_ctc, t_ctc), ("RNNT", out_rnnt, t_rnnt)]:
            raw   = (raw or "").strip()
            roman = to_roman(raw)
            rtf   = elapsed / duration if duration > 0 else 0
            viable = "✅" if rtf < 1.0 else "⚠️  use server"

            print(f"\n  [{tag}]")
            print(f"  Raw   : {raw or '(empty)'}")
            if roman != raw:
                print(f"  Roman : {roman}")
            print(f"  RTF   : {rtf:.2f}x  {viable}  ({elapsed:.1f}s for {duration:.1f}s audio)")

    print("\n" + "=" * 60)
    print("  Compare Roman output against your b1_en.txt lines.")
    print("  CTC should not repeat/hallucinate — if it does, the")
    print("  audio itself has real repetition, not model drift.")
    print("=" * 60 + "\n")