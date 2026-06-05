"""Tier 1 bass-pattern extractor — ONE .alc bass clip -> paste-ready bass profile.

Reads a single Ableton .alc clip (gzipped XML, stdlib only), extracts a
1/16-quantized rhythm_pattern + the minimal pitch fields the engine's
rhythm_pattern path needs, and PRINTS a paste-ready PERSONALITIES entry plus a
short analysis block. Propose-only: it never writes into personalities.py.

    python scripts/extract_bass_pattern.py ["<path.alc>"] [--root F] [--name house_deep]

Scope (v1, deliberately small): single clip, rhythm extraction. No reusable
loader module, no multi-bar tiling, no engine changes. See
GENRE_PATTERN_EXTRACTION_PROJECT.md.
"""
import sys
import os
import gzip
import re
import argparse
import statistics
import xml.etree.ElementTree as ET

DEFAULT_CLIP = (r"C:/ProgramData/Ableton/Live 12 Suite/Resources/Core Library/"
                r"MIDI Clips/Tonal/Bassline/FM Deep House F Min 122 bpm.alc")

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_TO_PC = {"C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4,
              "F": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8, "A": 9,
              "A#": 10, "BB": 10, "B": 11}
GRID = 0.25          # 1/16 note in beats
BAR = 4.0            # 4/4
C3 = 48              # bass-register cutoff (median must be <= this)


def note_name(m):
    return NAMES[m % 12] + str(m // 12 - 1)


def quant(x):
    return round(x / GRID) * GRID


# --- inline .alc parse (kept inline on purpose; modularize only with a 2nd loader) ---
def load_alc(path):
    xml = gzip.decompress(open(path, "rb").read()).decode("utf-8", "replace")
    root = ET.fromstring(xml)
    notes = []
    for kt in root.iter("KeyTrack"):
        mk = kt.find("MidiKey")
        if mk is None:
            continue
        pitch = int(mk.get("Value"))
        for ev in kt.iter("MidiNoteEvent"):
            if ev.get("IsEnabled", "true") == "false":
                continue
            notes.append({
                "pitch": pitch,
                "start_time": float(ev.get("Time")),
                "duration": float(ev.get("Duration")),
                "velocity": int(round(float(ev.get("Velocity")))),
            })

    def gv(tag, default=None):
        e = root.find(".//" + tag)
        return float(e.get("Value")) if e is not None else default

    notes.sort(key=lambda n: n["start_time"])
    return notes, gv("LoopStart", 0.0), gv("LoopEnd", None)


def root_from_filename(fn):
    m = re.search(r"\b([A-G][#b]?)\s*(min|minor|maj|major)\b", fn, re.I)
    return m.group(1) if m else None


def register_pref(median_pitch):
    # Absolute bass register, anchored on the project's C3 (48) cutoff.
    # NOT relative to the clip's own min/max (that is circular — the median
    # always sits mid within its own range, so a low clip would read "mid").
    if median_pitch <= 43:        # <= G2 — low / sub bass
        return "low"
    if median_pitch <= 51:        # G#2..D#3 — around the C3 cutoff
        return "mid"
    return "high"                 # E3+ — upper-register bass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip", nargs="?", default=DEFAULT_CLIP)
    ap.add_argument("--root", default=None, help="chord root, e.g. F (default: parse from filename)")
    ap.add_argument("--name", default="house_deep")
    args = ap.parse_args()

    if not os.path.exists(args.clip):
        print("NO SUCH CLIP: {0}".format(args.clip)); sys.exit(2)

    notes, loop_start, loop_end = load_alc(args.clip)
    if not notes:
        print("NO NOTES in clip"); sys.exit(2)

    fn = os.path.basename(args.clip)
    root_tok = args.root or root_from_filename(fn)
    if root_tok is None:
        print("Could not determine root key from filename; pass --root"); sys.exit(2)
    root_pc = NOTE_TO_PC[root_tok.upper()]

    # --- clip length / bar handling ---
    span = (loop_end - loop_start) if loop_end is not None else (
        max(n["start_time"] for n in notes) - loop_start + BAR)
    bars = max(1, int(round(span / BAR)))
    if bars > 1:
        per_bar = {}
        for n in notes:
            b = int((n["start_time"] - loop_start) // BAR)
            per_bar.setdefault(b, []).append(round((n["start_time"] - loop_start) % BAR, 3))
        differ = any(sorted(per_bar.get(b, [])) != sorted(per_bar.get(0, [])) for b in per_bar)
        print("NOTE: clip is {0} bars; bars differ = {1}. Reducing to BAR 1 only "
              "(no multi-bar tiling by design).".format(bars, differ))
        notes = [n for n in notes if int((n["start_time"] - loop_start) // BAR) == 0]

    # fold onsets into one 4-beat window
    for n in notes:
        n["fold"] = round((n["start_time"] - loop_start) % BAR, 6)

    # --- bass filter gate ---
    pitches = [n["pitch"] for n in notes]
    median_p = int(statistics.median(pitches))
    onset_slots = {}
    for n in notes:
        onset_slots.setdefault(round(n["fold"], 3), 0)
        onset_slots[round(n["fold"], 3)] += 1
    max_per_onset = max(onset_slots.values())
    monophonic = max_per_onset <= 1
    if median_p > C3 or not monophonic:
        print("PROBABLY NOT BASS — median {0} ({1}) {2}; max notes/onset = {3} {4}".format(
            median_p, note_name(median_p),
            "<= C3 OK" if median_p <= C3 else "> C3 FAIL",
            max_per_onset, "(monophonic OK)" if monophonic else "(POLYPHONIC FAIL)"))
        sys.exit(1)

    # --- quantize onsets -> rhythm_pattern (dedupe collisions, keep first) ---
    seen, pattern, residual = set(), [], 0.0
    for n in sorted(notes, key=lambda x: x["fold"]):
        bp = quant(n["fold"]) % BAR
        residual += abs(n["fold"] - quant(n["fold"]))
        dur = max(GRID, quant(n["duration"]))
        if bp in seen:
            continue
        seen.add(bp)
        pattern.append((round(bp, 3), round(dur, 3)))
    pattern.sort()

    # --- derived fields ---
    lo, hi = min(pitches), max(pitches)
    root_hits = sum(1 for p in pitches if p % 12 == root_pc)
    root_frac = round(root_hits / len(pitches), 2)
    vlo, vhi = min(n["velocity"] for n in notes), max(n["velocity"] for n in notes)
    regpref = register_pref(median_p)

    # --- analysis block ---
    print("=" * 64)
    print("SOURCE: {0}".format(fn))
    print("notes: {0}   bars: {1}   key root: {2}".format(len(notes), bars, root_tok))
    print("pitch range: {0}..{1}  (midi {2}-{3})   median: {4}  -> <= C3 ? {5}".format(
        note_name(lo), note_name(hi), lo, hi, note_name(median_p), median_p <= C3))
    print("monophonic onsets: {0}   root fraction: {1}".format(monophonic, root_frac))
    print("quantization residual (groove discarded): {0:.3f} beats total, "
          "{1:.3f} avg/note".format(residual, residual / len(notes)))
    print("=" * 64)

    # --- paste-ready profile (only fields the engine actually requires) ---
    pat_str = ", ".join("({0}, {1})".format(bp, d) for bp, d in pattern)
    print("Paste into MCP_Server/personalities.py PERSONALITIES (engine-required fields only):\n")
    print('    "{0}": {{'.format(args.name))
    print('        "role": "bass",')
    print('        "name": "House Deep",')
    print('        "range": ({0}, {1}),'.format(lo, hi))
    print('        "register_preference": "{0}",'.format(regpref))
    print('        "chord_tone_priority": {0},               # root-dominance = clip root fraction'.format(root_frac))
    print('        "velocity_range": ({0}, {1}),             # derived from clip'.format(vlo, vhi))
    print('        "walking_density": "low",                 # engine-required; unused on rhythm path')
    print('        "syncopation": 0.0,                       # engine-required; unused on rhythm path')
    print('        "ghost_note_chance": 0.0,                 # engine-required; unused on rhythm path')
    print('        "rhythm_pattern": [{0}],'.format(pat_str))
    print('        "description": "Extracted deep-house bass (FM Deep House F Min) - '
          '1/16-quantized rhythm, root-dominance {0:.2f}",'.format(root_frac))
    print('    },')
    print()
    print('# optional BROWSER_HINTS line:')
    print('    "{0}":         ["bass", "sub bass", "analog bass", "synth bass", "house bass"],'.format(args.name))


if __name__ == "__main__":
    main()
