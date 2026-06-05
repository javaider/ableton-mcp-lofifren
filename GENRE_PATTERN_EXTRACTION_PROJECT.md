# Genre Bass-Pattern Extraction — Project (north star)

## Problem
Hand-authoring genre bass profiles (the `house` profile from the `rhythm_pattern` work)
means **guessing** the rhythm. We want genre profiles whose rhythm / register /
root-dominance are **extracted from real reference clips**, not from intuition.

## Sourcing reality
The personal library has **zero** loose `.mid` files. The real material is Ableton
**`.alc` Core Library clips** — gzipped XML, parseable with Python **stdlib only**
(`gzip` + `xml.etree.ElementTree`). Tier 1 source = Ableton Live 12 Core Library
basslines, e.g. `…/Core Library/MIDI Clips/Tonal/Bassline/FM Deep House F Min 122 bpm.alc`.

## v1 (this commit)
`scripts/extract_bass_pattern.py` — read **ONE** `.alc` bass clip → bass-filter gate
(median ≤ C3, monophonic) → **1/16-quantized `rhythm_pattern`** + the minimal pitch
fields the engine's rhythm path needs (`range`, `register_preference`,
`chord_tone_priority`) → **print** a paste-ready profile. **Propose-only**: it does not
write into `personalities.py` and does not touch the engine.

**First real extraction falsified the intuition.** `house_deep` (from *FM Deep House F Min*)
does **not** match the hand-authored `house` guess: the guess avoided the downbeat
(`0.5/1.5/2.5/3.5`, 4 notes); the real clip **hits beats 1 and 3** and is **2× denser**
(8 notes), with only position `3.5` overlapping. This is **N=1** (one vendor clip) — a
falsified assumption, not an established "deep house hits the downbeat" genre rule.

## Out of scope (later)
- Pitch-contour extraction (would require an engine change).
- Aggregating multiple clips into a representative pattern.
- `.mid` / live-clip loaders — modularize the inline `.alc` parser only when a 2nd loader exists.
- Auto-registration into `personalities.py`.
- Multi-bar pattern tiling (the engine's rhythm path is single-bar by design).
