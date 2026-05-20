"""
rapidfuzz_validate.py
=====================
Validates whether RNNT sung output fuzzy-matches correctly
against the romanised lyric sheet (b1_en.txt).

USAGE:
    python rapidfuzz_validate.py

REQUIRES:
    pip install rapidfuzz
    b1_en.txt in same folder
"""

from rapidfuzz import fuzz, process

# ── Paste your RNNT sung Roman output here ───────────────────────────────────

RNNT_OUTPUT = (
    "Dole Dole jAdashe digapADevo mArA harisvAmIno darabAra revo mArA "
    "harisvAmIno darabAra he AvyA dhAma thakI dharaNIya jevo mArA "
    "harisvAmIno darabAra revo mArA harisvAmIno darabAra"
)

# ── Load lyric sheet ──────────────────────────────────────────────────────────

with open("b1_en.txt", encoding="utf-8") as f:
    lines = [l.strip() for l in f if l.strip()]

# ── Match each lyric line against the full RNNT output ───────────────────────

print("\n" + "=" * 65)
print("  RAPIDFUZZ VALIDATION — RNNT sung output vs b1_en.txt")
print("=" * 65)
print(f"\n  RNNT output:\n  {RNNT_OUTPUT}\n")
print(f"  {'#':<4}  {'Score':>6}  {'Lyric line'}")
print(f"  {'-'*4}  {'-'*6}  {'-'*50}")

scores = []
for i, line in enumerate(lines):
    score = fuzz.partial_ratio(RNNT_OUTPUT.lower(), line.lower())
    scores.append((i, score, line))

scores.sort(key=lambda x: x[1], reverse=True)

for rank, (i, score, line) in enumerate(scores):
    bar = "██" if score >= 80 else ("▓▓" if score >= 60 else "░░")
    flag = " ← top match" if rank == 0 else ""
    print(f"  {i+1:<4}  {score:>5}%  {bar}  {line}{flag}")

# ── Sliding window: simulate what the live app sees ──────────────────────────

print(f"\n{'=' * 65}")
print("  SLIDING WINDOW — does it track line by line?")
print(f"{'=' * 65}")
print("  (Splits RNNT output into 4-word windows, matches each)\n")

words = RNNT_OUTPUT.split()
window_size = 4

print(f"  {'Window':<30}  {'Best line':>4}  {'Score':>6}  {'Lyric'}")
print(f"  {'-'*30}  {'-'*4}  {'-'*6}  {'-'*30}")

for i in range(len(words) - window_size + 1):
    window = " ".join(words[i:i + window_size])
    best = process.extractOne(
        window.lower(),
        [l.lower() for l in lines],
        scorer=fuzz.partial_ratio
    )
    if best:
        best_score = best[1]
        best_line_idx = [l.lower() for l in lines].index(best[0])
        print(f"  {window:<30}  L{best_line_idx+1:<3}  {best_score:>5}%  {lines[best_line_idx]}")

print(f"\n{'=' * 65}")
print("  Scores above 70% on partial_ratio = matchable in live app.")
print("  Sliding window should show line index advancing forward.")
print(f"{'=' * 65}\n")