#!/usr/bin/env python3
"""MOSS-Music listening review; supports local CPU and Kaggle CUDA execution."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(os.environ.get("MOSS_BUILD_DIR", str(ROOT / "build")))
AUDIO = Path(os.environ.get("MOSS_AUDIO_PATH", str(BUILD / "imperial_garden.flac")))
AUDIO_WAV = BUILD / "music_review_input.wav"
MIDI = BUILD / "imperial_garden.mid"
REPORT_JSON = BUILD / "music_review.json"
REPORT_MD = BUILD / "music_review.md"
BUILD_REPORT = BUILD / "report.json"
PROMPT_OUTPUT = BUILD / "music_review.prompt.txt"

HOT_STEP_VERSION = "v1.6.0"
HOT_STEP_CPU_URL = (
    "https://github.com/scragnog/HOT-Step-CPP/releases/download/"
    + HOT_STEP_VERSION
    + "/HOT-Step-CPP-"
    + HOT_STEP_VERSION
    + "-linux-x64-cpu.tar.gz"
)
HOT_STEP_CPU_SHA256 = "c4c675203fbbe8247e6500ef651be6ee999a58b22ac3d22d1566f087bbf58a00"

MODEL_URLS = {
    "moss-lm-q8_0.gguf": (
        "https://huggingface.co/scragnog/"
        "MOSS-Music-8B-Instruct-GGUF/resolve/main/moss-lm-q8_0.gguf"
    ),
    "moss-lm-q4_k_m.gguf": (
        "https://huggingface.co/nerualdreming/"
        "MOSS-Music-8B-Instruct-GGUF/resolve/main/moss-lm-q4_k_m.gguf"
    ),
    "moss-aud-f16.gguf": (
        "https://huggingface.co/scragnog/"
        "MOSS-Music-8B-Instruct-GGUF/resolve/main/moss-aud-f16.gguf"
    ),
}
MIN_MODEL_BYTES = {
    "moss-lm-q8_0.gguf": 8_000_000_000,
    "moss-lm-q4_k_m.gguf": 5_000_000_000,
    "moss-aud-f16.gguf": 1_500_000_000,
}
CPU_THREADS = 4

PROMPT = """You are a critical listening analyst for a MIDI composition rendered with FluidSynth. Compare what is audible in the supplied audio with the exact source facts. Do not treat a successful build or a plausible description as proof that the arrangement is correct.

INPUT FACTS
- Audio is a FluidSynth render of the exact MIDI and MMD supplied in the appended context, using FluidR3 GM SoundFont.
- The model receives a 16 kHz mono downmix. Stereo placement, panning and stereo width cannot be assessed.
- The context is generated from the matching MIDI, MMD and build report. It contains an explicit section map, a section-by-track note-onset/overlap matrix, and editable controller data.
- The permitted pitch classes are D, E, F#, A and B only.

HARD SOURCE-FACT RULES
1. The source matrix is authoritative. A section has two different counts: note onsets (new attacks) and overlapping notes (MIDI notes whose durations intersect the section). Zero onsets means no new note begins in that section; a note that began earlier may still sustain into it. An overlapping-note count of 0 means no MIDI note-on duration is active in that section; a release tail from an earlier note-off may still be audible, but it is not an actively sustained part or inner voice. Never infer silence from zero onsets alone. A positive overlap count proves only that source notes can sound, not that the rendered part is individually identifiable.
2. Keep musical bars and clock time separate. "Bar 13" is a measure number, not 13 seconds. Use only the computed clock-time ranges printed in the section map. Never convert a bar number into seconds by reading the same number as a timestamp.
3. Preserve all six section boundaries exactly. Do not merge development and reprise, or move the ending. The last musical section ends at the MMD/MIDI end time. The FLAC may contain a short render tail after the last note; that tail is not a new musical section.
4. Distinguish MMD intent from hearing. A declared lead role is the composition's intention, not evidence that the instrument is audible. If the intended lead is masked, describe the audible mismatch; do not rewrite the source facts.
5. The MIDI is the source of exact pitches, bars, velocities and controller events. Do not claim to infer those exact values by ear.

WHAT CAN BE CHANGED IN THIS WORKFLOW
Only propose these source-level edits:
- velocity_delta: change existing MIDI note velocities by a small signed integer delta, between -6 and +6, applied only to existing notes in the specified bars;
- cc11_set: change an existing CC11 expression event to a specified value from 1 to 127, with the current value verified at that exact bar.
CC11 is expression/volume control. It does not change a sound's harmonic spectrum, patch timbre, filter cutoff, release time or reverb.
Do not recommend legato, bowing, pedal use, performance technique, EQ, filtering, compression, reverb, mastering, panning, stereo placement, patch replacement, high-frequency/harmonic changes, new instruments, new notes, new chords, arpeggios, register changes, note-density changes or track-entry changes. These are outside this review's approved edit contract.
Do not use p/mp/f dynamic labels as if they were encoded in the source. Use numeric MIDI velocity values only.
If the audio does not provide specific audible evidence for a valid edit, return an empty recommendations array. An empty array is better than an invented or speculative edit.
Never invent current values. Select only an existing track, section and bar range in the supplied context. A proposed edit outside the track's note activity or without the required existing CC11 event is invalid.

LISTENING ANALYSIS
- Describe actual foreground, background, register, attack, sustain, rhythmic activity, density, masking and transitions.
- For each section, state the MMD-declared role, then describe what is actually audible. Mark uncertain sources as "not reliably identifiable".
- Do not infer audibility from the track list or role labels.
- Do not claim to have inspected a score, waveform, spectrogram or separate stem. Do not make exact pitch/chord/BPM claims by ear.
- Avoid generic praise, unsupported defect claims and forced recommendations.
- For each named section, use its exact section title and its printed time range. Never substitute bar numbers for seconds.
- Do not mention a track as audible in a section when its matrix count is zero.

OUTPUT LANGUAGE: Simplified Chinese.

OUTPUT SECTIONS
一、整体听感
Use two or three sentences. Describe only what is audible.

二、六段源安排与听感对照
Write exactly six separate subsections, in the same order as the section map. For each, include:
- exact section name, clock-time range and bar range;
- declared role;
- tracks with zero overlapping notes (state that no active MIDI note overlaps the section; identify any audible residue as a release tail, not an active part); separately identify tracks with zero new note onsets but notes carried in from an earlier section;
- audible foreground/background if identifiable, otherwise state the uncertainty;
- any intended-lead versus perceived-foreground mismatch.
Do not merge sections.

三、可执行修改结论
Do not write free-form edit instructions here. State only whether the structured recommendations below contain any candidate edits. The machine-readable recommendations block is the sole authority for proposed edits.

四、值得保留的部分
At most two items, each supported by a specific audible observation.

五、无法可靠判断的内容
State relevant limits, especially mono downmix, GM timbre similarity and masking.

MACHINE-READABLE EDIT CONTRACT
At the very end, output exactly one block in this form, with valid JSON between the two marker lines and no Markdown code fence:
BEGIN_RECOMMENDATIONS_JSON
{"recommendations":[]}
END_RECOMMENDATIONS_JSON

The recommendations array may contain zero, one or two objects. Each object must use exactly this schema:
{
  "section_id": "S2",
  "track_id": "cello",
  "start_bar": 5,
  "end_bar": 12,
  "parameter": "velocity_delta",
  "delta": 2,
  "audible_evidence": "A concise, concrete observation from the audio."
}
For parameter "velocity_delta", delta must be an integer from -6 to +6 excluding zero. The bar range must be inside the named section and overlap existing notes on that track.
For parameter "cc11_set", use this schema instead:
{
  "section_id": "S6",
  "track_id": "warm_synth_pad",
  "start_bar": 41,
  "end_bar": 41,
  "parameter": "cc11_set",
  "bar": 41,
  "current_value": 36,
  "value": 40,
  "audible_evidence": "A concise, concrete observation from the audio."
}
A cc11_set edit is valid only when the exact track already has a CC11 event in that bar and current_value exactly matches the source context. The new value may differ by at most 8.
Never add extra keys. Do not include proposed pitches or chord names. If uncertain, output {"recommendations":[]}.

Do not write a self-check claiming that your own suggestions passed. The external source audit, not the model, decides whether any candidate is valid."""

GM_PROGRAM_NAMES = {
    0: "Acoustic Grand Piano",
    4: "Electric Piano 1",
    40: "Violin",
    42: "Cello",
    48: "String Ensemble 1",
    89: "Warm Pad",
}

PITCH_CLASS_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def midi_note_name(note: int) -> str:
    return PITCH_CLASS_NAMES[note % 12] + str(note // 12 - 1)


def format_review_time(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    minutes, remainder = divmod(total, 60)
    return f"{minutes:02d}:{remainder:02d}"


def read_midi_track_profiles(
    midi_path: Path,
    sections: list[dict[str, Any]],
    report_midi: dict[str, Any],
    tempo_bpm: float,
    beats_per_bar: int,
) -> list[dict[str, Any]]:
    """Extract auditable per-track note, range, velocity and controller facts."""
    if not midi_path.is_file():
        return []
    import mido

    midi_file = mido.MidiFile(str(midi_path), charset="utf-8")
    ticks_per_beat = int(midi_file.ticks_per_beat or report_midi.get("ticks_per_beat", 480))
    ticks_per_bar = ticks_per_beat * beats_per_bar
    reported = {
        int(item.get("index", -1)): item
        for item in report_midi.get("tracks", [])
        if isinstance(item, dict)
    }
    profiles: list[dict[str, Any]] = []

    for track_index, track in enumerate(midi_file.tracks):
        track_report = reported.get(track_index, {})
        track_name = str(track.name or track_report.get("name") or f"track_{track_index}")
        active_notes: dict[int, list[tuple[int, int]]] = {}
        notes: list[tuple[int, int, int, int]] = []
        controllers: dict[int, list[tuple[int, int]]] = {7: [], 11: []}
        current_tick = 0

        for message in track:
            current_tick += int(message.time)
            if message.type == "note_on" and message.velocity > 0:
                active_notes.setdefault(int(message.note), []).append(
                    (current_tick, int(message.velocity))
                )
            elif message.type == "note_off" or (
                message.type == "note_on" and int(message.velocity) == 0
            ):
                stack = active_notes.get(int(message.note), [])
                if stack:
                    start_tick, velocity = stack.pop(0)
                    notes.append((start_tick, current_tick, int(message.note), velocity))
            elif message.type == "control_change" and message.control in controllers:
                controllers[int(message.control)].append(
                    (current_tick, int(message.value))
                )

        if not notes or track_name.lower() == "master":
            continue

        starts = [item[0] for item in notes]
        ends = [item[1] for item in notes]
        pitches = [item[2] for item in notes]
        velocities = sorted(item[3] for item in notes)
        sorted_durations = sorted(max(0, item[1] - item[0]) for item in notes)
        first_tick = min(starts)
        last_tick = max(ends)
        first_bar = first_tick // ticks_per_bar + 1
        last_bar = max(1, (max(0, last_tick - 1)) // ticks_per_bar + 1)

        section_counts: list[dict[str, Any]] = []
        for section in sections:
            start_tick = int(round(float(section["start_seconds"]) * tempo_bpm / 60.0 * ticks_per_beat))
            end_tick = int(round(float(section["end_seconds"]) * tempo_bpm / 60.0 * ticks_per_beat))
            section_notes = [item for item in notes if start_tick <= item[0] < end_tick]
            overlapping_notes = [
                item for item in notes
                if item[0] < end_tick and item[1] > start_tick
            ]
            carry_in_notes = [
                item for item in overlapping_notes
                if item[0] < start_tick
            ]
            velocities_in_section = sorted(item[3] for item in section_notes)
            section_counts.append({
                "section_id": section.get("id"),
                "label": section["label"],
                "time_range": section["time_range"],
                "note_count": len(section_notes),
                "note_overlap_count": len(overlapping_notes),
                "carry_in_count": len(carry_in_notes),
                "velocity_min": min(velocities_in_section) if velocities_in_section else None,
                "velocity_median": round(statistics.median(velocities_in_section), 1) if velocities_in_section else None,
                "velocity_max": max(velocities_in_section) if velocities_in_section else None,
            })

        bar_velocities: dict[int, list[int]] = {}
        for start_tick, _, _, velocity in notes:
            bar_number = start_tick // ticks_per_bar + 1
            bar_velocities.setdefault(bar_number, []).append(velocity)
        velocity_by_bar = {
            str(bar): {
                "note_count": len(values),
                "min": min(values),
                "max": max(values),
                "median": round(statistics.median(values), 1),
            }
            for bar, values in sorted(bar_velocities.items())
        }
        cc11_events = [
            {"bar": tick // ticks_per_bar + 1, "tick": tick, "value": value}
            for tick, value in sorted(controllers[11])
        ]

        expected_notes = int(track_report.get("notes", len(notes)))
        if expected_notes != len(notes):
            raise RuntimeError(
                f"MIDI profile mismatch for {track_name}: parsed {len(notes)} notes, "
                f"build report says {expected_notes}"
            )
        section_note_total = sum(item["note_count"] for item in section_counts)
        if section_note_total != len(notes):
            raise RuntimeError(
                f"Section timeline does not cover every note in {track_name}: "
                f"{section_note_total}/{len(notes)} note onsets were assigned."
            )

        profile = {
            "index": track_index,
            "name": track_name,
            "note_count": len(notes),
            "gm_program_zero_based": next(
                (
                    int(item["program"])
                    for item in report_midi.get("program_changes", [])
                    if int(item.get("track", -1)) == track_index
                ),
                None,
            ),
            "pitch_min": midi_note_name(min(pitches)),
            "pitch_max": midi_note_name(max(pitches)),
            "velocity_min": min(velocities),
            "velocity_median": round(statistics.median(velocities), 1),
            "velocity_max": max(velocities),
            "median_note_duration_beats": round(
                statistics.median(sorted_durations) / ticks_per_beat, 2
            ),
            "start_bar": int(first_bar),
            "end_bar": int(last_bar),
            "first_note_seconds": round(first_tick / ticks_per_beat * 60.0 / tempo_bpm, 3),
            "last_note_end_seconds": round(last_tick / ticks_per_beat * 60.0 / tempo_bpm, 3),
            "notes_by_bar": {str(bar): data["note_count"] for bar, data in velocity_by_bar.items()},
            "velocity_by_bar": velocity_by_bar,
            "cc11_events": cc11_events,
            "cc7_range": (
                [min(value for _, value in controllers[7]), max(value for _, value in controllers[7])]
                if controllers[7] else None
            ),
            "cc11_range": (
                [min(value for _, value in controllers[11]), max(value for _, value in controllers[11])]
                if controllers[11] else None
            ),
            "notes_by_section": section_counts,
        }
        profile["gm_patch"] = GM_PROGRAM_NAMES.get(profile["gm_program_zero_based"], "unknown")
        profiles.append(profile)

    return profiles


def build_verified_composition_context(audio_duration_seconds: float | None) -> tuple[dict[str, Any], str]:
    """Build model context only from this run's generated report, MIDI and MMD source."""
    context: dict[str, Any] = {
        "render_chain": "MIDI rendered with FluidSynth and FluidR3 GM SoundFont",
        "model_input": "16 kHz mono downmix of the rendered FLAC",
        "audio_duration_seconds": audio_duration_seconds,
        "tracks": [],
        "sections": [],
    }
    prompt_lines = [
        "VERIFIED SOURCE AND RENDER CONTEXT",
        "- This is a FluidSynth-rendered MIDI composition using the FluidR3 GM SoundFont, not a live acoustic recording.",
        "- The model input is a 16 kHz mono downmix. Stereo placement cannot be assessed.",
        "- The only allowed pitch classes are D, E, F#, A and B; all pitched tracks passed the build validation.",
    ]

    try:
        report = json.loads(BUILD_REPORT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        report = {}

    midi = report.get("midi", {}) if isinstance(report, dict) else {}
    midi_duration = midi.get("duration_seconds")
    if midi_duration is not None:
        context["midi_duration_seconds"] = float(midi_duration)
        if audio_duration_seconds is not None:
            prompt_lines.append(
                f"- MIDI note-event duration: {float(midi_duration):.2f} seconds; "
                f"rendered audio duration: {audio_duration_seconds:.2f} seconds."
            )

    source_rel = str(report.get("source", "")).strip() if isinstance(report, dict) else ""
    source_text = ""
    if source_rel:
        candidate = (ROOT / source_rel).resolve()
        try:
            candidate.relative_to(ROOT.resolve())
            if candidate.is_file():
                source_text = candidate.read_text(encoding="utf-8")
        except (OSError, ValueError):
            source_text = ""

    if not source_text:
        raise RuntimeError(
            "The matching MMD source could not be loaded from build/report.json; "
            "MOSS review requires the exact source file for v3 context."
        )

    tempo_match = re.search(
        r"(?m)^tempo:\s*([0-9]+(?:\.[0-9]+)?)\s*$", source_text
    )
    ppq_match = re.search(r"(?m)^ppq:\s*(\d+)\s*$", source_text)
    signature_match = re.search(
        r"(?m)^time_signature:\s*\[\s*(\d+)\s*,\s*(\d+)\s*\]\s*$",
        source_text,
    )
    tempo = float(tempo_match.group(1)) if tempo_match else 76.0
    ppq = int(ppq_match.group(1)) if ppq_match else int(midi.get("ticks_per_beat", 480))
    signature_top = int(signature_match.group(1)) if signature_match else 4
    signature_bottom = int(signature_match.group(2)) if signature_match else 4
    ticks_per_bar = ppq * signature_top

    master_match = re.search(
        r"(?ms)^@track\s+master\b(.*?)(?=^@track\b|\Z)", source_text
    )
    markers: list[dict[str, Any]] = []
    current_position: tuple[int, int, int] | None = None
    current_marker: dict[str, Any] | None = None
    if master_match and tempo > 0 and ppq > 0:
        for line in master_match.group(1).splitlines():
            position_match = re.match(
                r"^\s*\[(\d+)\.(\d+)\.(\d+)\]\s*$", line
            )
            if position_match:
                current_position = tuple(int(value) for value in position_match.groups())
                continue
            marker_match = re.match(r'^\s*-\s*marker\s+"([^"]+)"', line)
            if marker_match and current_position:
                bar, beat, tick = current_position
                start_seconds = (
                    ((bar - 1) * signature_top)
                    + (beat - 1)
                    + (tick / ppq)
                ) * 60.0 / tempo
                current_marker = {
                    "label": marker_match.group(1),
                    "bar": bar,
                    "start_seconds": start_seconds,
                    "declared_intent": None,
                }
                markers.append(current_marker)
                continue
            text_match = re.match(r'^\s*-\s*text\s+("(?:[^"\\]|\\.)*")', line)
            if text_match and current_marker is not None:
                try:
                    current_marker["declared_intent"] = json.loads(text_match.group(1))
                except json.JSONDecodeError:
                    current_marker["declared_intent"] = text_match.group(1).strip('"')

    markers.sort(key=lambda item: item["start_seconds"])
    for index, marker in enumerate(markers):
        if index + 1 < len(markers):
            end_seconds = markers[index + 1]["start_seconds"]
            end_bar = int(markers[index + 1]["bar"])
        else:
            end_seconds = float(midi_duration or marker["start_seconds"])
            end_bar = int((midi_duration or marker["start_seconds"]) * tempo / (60.0 * signature_top)) + 1
        section = {
            "id": f"S{index + 1}",
            "label": marker["label"],
            "bar": int(marker["bar"]),
            "end_bar_exclusive": end_bar,
            "end_bar": max(int(marker["bar"]), end_bar - 1),
            "start_seconds": round(marker["start_seconds"], 3),
            "end_seconds": round(max(marker["start_seconds"], end_seconds), 3),
            "time_range": (
                format_review_time(marker["start_seconds"])
                + "–"
                + format_review_time(max(marker["start_seconds"], end_seconds))
            ),
            "declared_intent": marker["declared_intent"],
        }
        context["sections"].append(section)

    if not context["sections"]:
        raise RuntimeError("The MMD master track did not provide a usable section timeline.")

    context["tracks"] = read_midi_track_profiles(
        MIDI, context["sections"], midi, tempo, signature_top
    )
    expected_track_count = sum(
        1 for item in midi.get("tracks", [])
        if int(item.get("notes", 0)) > 0 and str(item.get("name", "")).lower() != "master"
    )
    if expected_track_count and len(context["tracks"]) != expected_track_count:
        raise RuntimeError(
            f"MIDI source profile count mismatch: parsed {len(context['tracks'])} "
            f"active tracks, build report says {expected_track_count}"
        )

    validation = (
        midi.get("arrangement_scale_validation")
        or midi.get("melody_scale_validation")
        or {}
    )
    if validation.get("valid") is True:
        pitch_classes = validation.get("pitch_classes") or []
        scale_name = validation.get("scale") or "validated source pitch set"
        context["scale_validation"] = {
            "scale": scale_name,
            "pitch_classes": list(pitch_classes),
            "valid": True,
        }
        prompt_lines.append(
            "- Build validation confirms the encoded pitch set: "
            + str(scale_name) + " ("
            + ", ".join(str(note) for note in pitch_classes)
            + "). Any proposed new pitch must belong to this exact set."
        )

    if context["sections"]:
        prompt_lines.append("SECTION MAP — CLOCK TIME AND MUSICAL BARS ARE DIFFERENT UNITS:")
        prompt_lines.append("Use only the printed clock-time range. Never read a bar number as a number of seconds.")
        for section in context["sections"]:
            intent = section.get("declared_intent") or "No role annotation"
            prompt_lines.append(
                f"  • {section['id']} | {section['label']} | bars {section['bar']}–{section['end_bar']} "
                f"| clock {section['time_range']} "
                f"| exact {section['start_seconds']:.3f}–{section['end_seconds']:.3f}s "
                f"| declared role: {intent}"
            )
        for section in context["sections"][1:]:
            prompt_lines.append(
                f"UNIT CHECK: bar {section['bar']} begins at {section['start_seconds']:.3f}s "
                f"(clock {section['time_range']}); it does not begin at {section['bar']} seconds."
            )
    else:
        prompt_lines.append("- No reliable MMD section timeline was available for this run.")

    if context["tracks"]:
        prompt_lines.append("SECTION-BY-TRACK NOTE MATRIX (exact MIDI counts shown as onsets/overlapping notes; 0 overlapping notes means no active MIDI note (release tails may remain), while 0 onsets may still include a sustained carry-in):")
        header = "section | " + " | ".join(track["name"] for track in context["tracks"])
        prompt_lines.append("  " + header)
        for section in context["sections"]:
            cells = []
            for track in context["tracks"]:
                profile_item = next(
                    (item for item in track["notes_by_section"] if item.get("section_id") == section.get("id")),
                    None,
                )
                cells.append(
                    f"{profile_item['note_count']}/{profile_item.get('note_overlap_count', profile_item['note_count'])}"
                    if profile_item else "0/0"
                )
            prompt_lines.append(
                "  " + section["id"] + " " + section["label"] + " (" + section["time_range"] + ") | "
                + " | ".join(cells)
            )
        prompt_lines.append("TRACK PROFILES AND EDITABLE SOURCE DATA:")
        for track in context["tracks"]:
            counts = "; ".join(
                f"{item['section_id']} {item['label']}: {item['note_count']} onsets, "
                f"{item.get('note_overlap_count', item['note_count'])} overlapping notes "
                f"({item.get('carry_in_count', 0)} carried in); onset velocity "
                f"{item['velocity_min']}/{item['velocity_median']}/{item['velocity_max']}" 
                for item in track["notes_by_section"]
            )
            cc7 = (
                f"{track['cc7_range'][0]}–{track['cc7_range'][1]}"
                if track["cc7_range"] else "not specified"
            )
            cc11 = (
                f"{track['cc11_range'][0]}–{track['cc11_range'][1]}"
                if track["cc11_range"] else "not specified"
            )
            cc11_by_bar = ", ".join(
                f"bar {item['bar']}={item['value']}" for item in track["cc11_events"]
            ) or "none"
            prompt_lines.append(
                f"  • {track['name']}: {track['note_count']} notes; "
                f"GM {track['gm_program_zero_based']} {track['gm_patch']}; "
                f"active bars {track['start_bar']}–{track['end_bar']}; "
                f"first note {track['first_note_seconds']:.3f}s; last note ends {track['last_note_end_seconds']:.3f}s; "
                f"pitch {track['pitch_min']}–{track['pitch_max']}; "
                f"velocity min/median/max {track['velocity_min']}/{track['velocity_median']}/{track['velocity_max']}; "
                f"CC7 range {cc7}; CC11 range {cc11}; CC11 events by bar: {cc11_by_bar}; "
                f"section notes: {counts}."
            )
    else:
        prompt_lines.append("- No reliable MIDI track profile could be generated.")

    prompt_lines.extend([
        "- Every bar/time mapping and every zero/nonzero track count above is authoritative.",
        "- Matrix values are shown as note onsets/overlapping notes. Zero onsets means no new attack, not necessarily silence; only zero overlapping notes proves no source note can sound.",
        "- Only velocity_delta and cc11_set are valid edit parameters; any other operation is out of scope.",
        "- The pitch whitelist is absolute: D, E, F#, A, B only. The edit contract does not permit note additions or pitch changes.",
    ])
    return context, "\n".join(prompt_lines)



def log(message: str) -> None:
    print("[music-review] " + message, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def append_summary(markdown: str) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as stream:
            stream.write(markdown.rstrip() + "\n")

PITCH_OR_CHORD_TOKEN = re.compile(
    r"(?<![A-Za-z0-9])([A-G](?:#|b)?(?:maj7|m7b5|m7|m|dim7|dim|aug|sus\d*|add\d*)?(?:[0-8])?(?:/[A-G](?:#|b)?)?)(?![A-Za-z0-9])"
)

TRACK_ALIASES = {
    "piano": ("钢琴", "piano"),
    "cello": ("大提琴", "cello"),
    "violin": ("小提琴", "violin"),
    "string_ensemble": ("弦乐群", "弦乐合奏", "string ensemble", "string_ensemble"),
    "warm_synth_pad": ("暖垫", "合成器垫音", "合成器铺底", "warm pad", "warm_synth_pad"),
    "electric_piano": ("电钢琴", "electric piano", "electric_piano"),
}

def _normalise_audit_text(value: str) -> str:
    return re.sub(r"[\s　|｜:：,，.。()（）\[\]【】]", "", str(value)).lower()


def _section_aliases(section: dict[str, Any]) -> list[str]:
    label = str(section.get("label", ""))
    first = re.split(r"[｜|]", label, maxsplit=1)[0].strip()
    aliases = [first]
    if first.startswith("主题"):
        aliases.append(first.replace(" ", ""))
    return [value for value in aliases if value]


def _clock_time_to_seconds(value: str) -> float:
    minute, second = value.split(":", 1)
    return int(minute) * 60 + int(second)


def _recommendation_payload(body: str) -> tuple[dict[str, Any] | None, str | None]:
    if body.count("BEGIN_RECOMMENDATIONS_JSON") != 1 or body.count("END_RECOMMENDATIONS_JSON") != 1:
        return None, "必须且只能包含一个结构化建议 JSON 块。"
    match = re.search(
        r"BEGIN_RECOMMENDATIONS_JSON\s*(\{.*?\})\s*END_RECOMMENDATIONS_JSON",
        body,
        flags=re.DOTALL,
    )
    if not match:
        return None, "缺少 BEGIN_RECOMMENDATIONS_JSON / END_RECOMMENDATIONS_JSON 结构化建议块。"
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        return None, "结构化建议 JSON 无法解析：" + str(exc)
    if not isinstance(payload, dict) or not isinstance(payload.get("recommendations"), list):
        return None, "结构化建议必须是包含 recommendations 数组的 JSON 对象。"
    if len(payload["recommendations"]) > 2:
        return None, "结构化建议超过两项上限。"
    return payload, None


def _is_source_intent_only_statement(line: str) -> bool:
    """Do not treat an MMD-declared role as a claim about what the audio contains."""
    source_intent = re.search(
        r"(?:MMD|源文件|源安排|创作意图|declared role).{0,48}"
        r"(?:标注|声明|指定|设计|设定|意图|角色|内声部|主奏|作为|declared|intended)",
        line,
        flags=re.IGNORECASE,
    )
    audible_claim = re.search(
        r"实际听|听到|听见|可听|可辨|音频中|混音中|听感|audible|heard in the audio",
        line,
        flags=re.IGNORECASE,
    )
    return bool(source_intent and not audible_claim)


def audit_model_recommendations(body: str, context: dict[str, Any]) -> dict[str, Any]:
    """Fail closed unless source claims and machine-readable edit candidates pass deterministic checks."""
    allowed = {"D", "E", "F#", "A", "B"}
    out_of_scale: set[str] = set()
    for match in PITCH_OR_CHORD_TOKEN.finditer(body):
        token = match.group(1)
        pitches = re.findall(r"[A-G](?:#|b)?", token)
        if any(pitch not in allowed for pitch in pitches):
            out_of_scale.add(token)

    live_terms = (
        "麦克风", "话筒", "前级放大器", "录音室", "录音环境",
        "钢琴踏板", "踏板控制", "rubato", "preamplifier",
        "microphone placement", "recording room", "bowing technique",
    )
    out_of_scope = sorted({term for term in live_terms if term.lower() in body.lower()})

    unsupported_edit_terms = (
        "legato", "高频泛音", "泛音", "滤波", "均衡器", "混响",
        "reverb", "panning", "声像", "压缩", "mastering", "音色",
    )
    recommendation_text = body
    section_three = re.search(r"三、(?:可执行修改结论|最值得尝试的 MMD 修改)(.*?)(?:四、|MACHINE-READABLE EDIT CONTRACT|BEGIN_RECOMMENDATIONS_JSON)", body, re.DOTALL)
    if section_three:
        recommendation_text = section_three.group(1)
    unsupported = sorted({
        term for term in unsupported_edit_terms
        if term.lower() in recommendation_text.lower()
        and (term.lower() == "legato" or re.search(
            r"(?:调整|降低|提高|增强|削减|改变|优化|延长|缩短)[^\n]{0,20}" + re.escape(term),
            recommendation_text,
            flags=re.IGNORECASE,
        ))
    })

    schedule_terms = ("推迟", "延迟", "提前", "后移", "移除", "删除", "移到", "移至", "改到", "进入时间", "才进入", "之后进入", "再进入", "延后")
    schedule_change_lines = []
    for line in body.splitlines():
        if any(term in line for term in schedule_terms):
            mentioned_tracks = [
                track for track, aliases in TRACK_ALIASES.items()
                if any(alias.lower() in line.lower() for alias in aliases)
            ]
            if mentioned_tracks:
                schedule_change_lines.append({
                    "line": line.strip(),
                    "tracks_to_check": mentioned_tracks,
                })

    sections = context.get("sections", []) if isinstance(context, dict) else []
    tracks = context.get("tracks", []) if isinstance(context, dict) else []
    section_by_id = {str(section.get("id")): section for section in sections if section.get("id")}
    track_by_name = {str(track.get("name")): track for track in tracks}
    section_conflicts: list[dict[str, Any]] = []
    time_range_mismatches: list[dict[str, Any]] = []
    bar_range_mismatches: list[dict[str, Any]] = []
    track_time_conflicts: list[dict[str, Any]] = []
    missing_sections: list[dict[str, Any]] = []

    for line_number, line in enumerate(body.splitlines(), start=1):
        normal_line = _normalise_audit_text(line)
        mentioned_sections = [
            section for section in sections
            if any(_normalise_audit_text(alias) in normal_line for alias in _section_aliases(section))
        ]
        mentioned_tracks = [
            track for track in tracks
            if any(
                _normalise_audit_text(alias) in normal_line
                for alias in TRACK_ALIASES.get(str(track.get("name")), (str(track.get("name")),))
            )
        ]

        if len(mentioned_sections) == 1:
            section = mentioned_sections[0]
            time_ranges = re.findall(
                r"(?<!\d)(\d{1,2}:\d{2})\s*[–—-]\s*(\d{1,2}:\d{2})(?!\d)",
                line,
            )
            for start_text, end_text in time_ranges:
                claimed_start = _clock_time_to_seconds(start_text)
                claimed_end = _clock_time_to_seconds(end_text)
                expected_start = float(section.get("start_seconds", claimed_start))
                expected_end = float(section.get("end_seconds", claimed_end))
                if abs(claimed_start - expected_start) > 1.1 or abs(claimed_end - expected_end) > 1.1:
                    time_range_mismatches.append({
                        "line_number": line_number,
                        "section_id": section.get("id"),
                        "section": section.get("label"),
                        "claimed": start_text + "–" + end_text,
                        "expected": section.get("time_range"),
                    })
            bar_ranges = re.findall(r"(?<!\d)(\d+)\s*[–—-]\s*(\d+)\s*小节", line)
            for start_text, end_text in bar_ranges:
                claimed_start = int(start_text)
                claimed_end = int(end_text)
                expected_start = int(section.get("bar", claimed_start))
                expected_end = int(section.get("end_bar", section.get("end_bar_exclusive", claimed_end + 1) - 1))
                if claimed_start < expected_start or claimed_end > expected_end:
                    bar_range_mismatches.append({
                        "line_number": line_number,
                        "section_id": section.get("id"),
                        "section": section.get("label"),
                        "claimed": [claimed_start, claimed_end],
                        "allowed": [expected_start, expected_end],
                    })

        for track in mentioned_tracks:
            track_name = str(track.get("name"))
            for section in mentioned_sections:
                if _is_source_intent_only_statement(line):
                    continue
                section_id = str(section.get("id"))
                track_section = next(
                    (
                        item for item in track.get("notes_by_section", [])
                        if str(item.get("section_id")) == section_id
                    ),
                    None,
                )
                count = int(track_section.get("note_overlap_count", track_section.get("note_count", 0))) if track_section else 0
                if count == 0:
                    positive_claim = re.search(
                        r"突出|主导|接管|接续|演奏|出现|可辨|听到|听见|旋律|主奏|承担|形成|持续|响起|前景|作为",
                        line,
                    )
                    negative_claim = re.search(
                        r"未|没有|并非|不在|不含|不存在|无法|未能|缺席|无音符|残响|释放尾音|release tail|尾音",
                        line,
                    )
                    if positive_claim and not negative_claim:
                        section_conflicts.append({
                            "line_number": line_number,
                            "section_id": section_id,
                            "section": section.get("label"),
                            "track": track_name,
                            "source_overlap_count": 0,
                            "line": line.strip(),
                        })

            if re.search(r"进入|接续|开始|出现|加入|接管|接手|起奏|响起", line):
                time_mentions = []
                time_mentions.extend(
                    float(value) for value in re.findall(r"(?<!\d)(\d+(?:\.\d+)?)\s*秒", line)
                )
                time_mentions.extend(
                    _clock_time_to_seconds(value)
                    for value in re.findall(r"(?<!\d)(\d{1,2}:\d{2})(?!\d)", line)
                )
                first_note = track.get("first_note_seconds")
                last_note = track.get("last_note_end_seconds")
                if first_note is not None and last_note is not None:
                    for claimed_time in time_mentions:
                        if claimed_time < float(first_note) - 1.1 or claimed_time > float(last_note) + 1.1:
                            track_time_conflicts.append({
                                "line_number": line_number,
                                "track": track_name,
                                "claimed_seconds": claimed_time,
                                "source_activity_seconds": [float(first_note), float(last_note)],
                                "line": line.strip(),
                            })

    # Build section blocks from both separate headings and inline section labels.
    # This accepts the compact one-paragraph format used by the earlier MOSS runs.
    analysis_body = body.split("BEGIN_RECOMMENDATIONS_JSON", 1)[0]
    section_blocks: dict[str, list[tuple[int, str]]] = {
        str(section.get("id")): [] for section in sections
    }
    current_section_id: str | None = None
    ignored_chars = set("|｜:：,，.。()（）[]【】")

    def normalized_with_positions(value: str) -> tuple[str, list[int]]:
        normalized_chars: list[str] = []
        original_positions: list[int] = []
        for position, char in enumerate(value.lower()):
            if re.match(r"\s", char) or char in ignored_chars:
                continue
            normalized_chars.append(char)
            original_positions.append(position)
        return "".join(normalized_chars), original_positions

    for line_number, line in enumerate(analysis_body.splitlines(), start=1):
        normalized_line, original_positions = normalized_with_positions(line)
        mentions: list[tuple[int, int, str, int]] = []
        for section in sections:
            section_id = str(section.get("id"))
            for alias in _section_aliases(section):
                normalized_alias, _ = normalized_with_positions(alias)
                if not normalized_alias:
                    continue
                search_from = 0
                while True:
                    found = normalized_line.find(normalized_alias, search_from)
                    if found < 0:
                        break
                    original_start = original_positions[found]
                    original_end = original_positions[found + len(normalized_alias) - 1] + 1
                    mentions.append((original_start, original_end, section_id, len(normalized_alias)))
                    search_from = found + 1

        # Deduplicate aliases that point to the same section at the same text position.
        by_start: dict[int, tuple[int, int, str, int]] = {}
        for mention in sorted(mentions, key=lambda item: (item[0], -item[3])):
            existing = by_start.get(mention[0])
            if existing is None or mention[3] > existing[3]:
                by_start[mention[0]] = mention
        ordered_mentions = sorted(by_start.values(), key=lambda item: item[0])

        if ordered_mentions:
            first_start = ordered_mentions[0][0]
            if current_section_id is not None and first_start > 0:
                prefix = line[:first_start].strip()
                if prefix:
                    section_blocks.setdefault(current_section_id, []).append((line_number, prefix))

            for index, (mention_start, _, section_id, _) in enumerate(ordered_mentions):
                next_start = (
                    ordered_mentions[index + 1][0]
                    if index + 1 < len(ordered_mentions)
                    else len(line)
                )
                segment = line[mention_start:next_start].strip()
                if segment:
                    section_blocks.setdefault(section_id, []).append((line_number, segment))
                current_section_id = section_id
        elif current_section_id is not None:
            section_blocks.setdefault(current_section_id, []).append((line_number, line))

    for section in sections:
        section_id = str(section.get("id"))
        block_lines = section_blocks.get(section_id, [])
        if not block_lines:
            continue

        # A section heading and the instrument claim often occupy separate lines.
        # Evaluate every instrument claim in the current section's complete block.
        for track in tracks:
            track_name = str(track.get("name"))
            aliases = TRACK_ALIASES.get(track_name, (track_name,))
            track_section = next(
                (
                    item for item in track.get("notes_by_section", [])
                    if str(item.get("section_id")) == section_id
                ),
                None,
            )
            source_overlap_count = int(track_section.get("note_overlap_count", track_section.get("note_count", 0))) if track_section else 0
            if source_overlap_count != 0:
                continue
            for line_number, line in block_lines:
                if not any(_normalise_audit_text(alias) in _normalise_audit_text(line) for alias in aliases):
                    continue
                if _is_source_intent_only_statement(line):
                    continue
                positive_claim = re.search(
                    r"突出|主导|接管|接续|演奏|出现|可辨|听到|听见|旋律|主奏|承担|形成|持续|响起|前景|作为",
                    line,
                )
                negative_claim = re.search(
                    r"未|没有|并非|不在|不含|不存在|无法|未能|缺席|无音符|未进入|残响|释放尾音|release tail|尾音",
                    line,
                )
                if positive_claim and not negative_claim:
                    if not any(
                        item.get("section_id") == section_id
                        and item.get("track") == track_name
                        and item.get("line") == line.strip()
                        for item in section_conflicts
                    ):
                        section_conflicts.append({
                            "line_number": line_number,
                            "section_id": section_id,
                            "section": section.get("label"),
                            "track": track_name,
                            "source_overlap_count": 0,
                            "line": line.strip(),
                            "audit_scope": "section_block",
                        })

        # The range may be printed on a separate line underneath the heading.
        for line_number, line in block_lines:
            time_ranges = re.findall(
                r"(?<!\d)(\d{1,2}:\d{2})\s*[–—-]\s*(\d{1,2}:\d{2})(?!\d)",
                line,
            )
            for start_text, end_text in time_ranges:
                claimed_start = _clock_time_to_seconds(start_text)
                claimed_end = _clock_time_to_seconds(end_text)
                expected_start = float(section.get("start_seconds", claimed_start))
                expected_end = float(section.get("end_seconds", claimed_end))
                if abs(claimed_start - expected_start) > 1.1 or abs(claimed_end - expected_end) > 1.1:
                    if not any(
                        item.get("section_id") == section_id and item.get("claimed") == start_text + "–" + end_text
                        for item in time_range_mismatches
                    ):
                        time_range_mismatches.append({
                            "line_number": line_number,
                            "section_id": section_id,
                            "section": section.get("label"),
                            "claimed": start_text + "–" + end_text,
                            "expected": section.get("time_range"),
                            "audit_scope": "section_block",
                        })
            bar_ranges = re.findall(r"(?<!\d)(\d+)\s*[–—-]\s*(\d+)\s*小节", line)
            for start_text, end_text in bar_ranges:
                claimed_start = int(start_text)
                claimed_end = int(end_text)
                expected_start = int(section.get("bar", claimed_start))
                expected_end = int(section.get("end_bar", section.get("end_bar_exclusive", claimed_end + 1) - 1))
                if claimed_start < expected_start or claimed_end > expected_end:
                    if not any(
                        item.get("section_id") == section_id and item.get("claimed") == [claimed_start, claimed_end]
                        for item in bar_range_mismatches
                    ):
                        bar_range_mismatches.append({
                            "line_number": line_number,
                            "section_id": section_id,
                            "section": section.get("label"),
                            "claimed": [claimed_start, claimed_end],
                            "allowed": [expected_start, expected_end],
                            "audit_scope": "section_block",
                        })

    normal_body = _normalise_audit_text(body)
    for section in sections:
        if not any(_normalise_audit_text(alias) in normal_body for alias in _section_aliases(section)):
            missing_sections.append({
                "section_id": section.get("id"),
                "section": section.get("label"),
            })

    freeform_edit_claims: list[str] = []
    if section_three:
        section_three_text = section_three.group(1).strip()
        for line in section_three_text.splitlines():
            has_action = re.search(r"建议|推荐|提高|提升|降低|增加|减少|调整|修改|延长|缩短|减弱|增强", line)
            has_target = re.search(r"钢琴|大提琴|小提琴|弦乐|合成器|垫音|CC11|力度|velocity", line, re.IGNORECASE)
            has_negation = re.search(r"没有|不建议|无须|不需要|暂无|无候选|不作修改", line)
            if has_action and has_target and not has_negation:
                freeform_edit_claims.append(line.strip())

    payload, payload_error = _recommendation_payload(body)
    structured_errors: list[str] = []
    validated_recommendations: list[dict[str, Any]] = []
    if payload_error:
        structured_errors.append(payload_error)
    else:
        for index, recommendation in enumerate(payload["recommendations"], start=1):
            prefix = f"第 {index} 项建议："
            if not isinstance(recommendation, dict):
                structured_errors.append(prefix + "必须是 JSON 对象。")
                continue
            section_id = str(recommendation.get("section_id", ""))
            track_id = str(recommendation.get("track_id", ""))
            section = section_by_id.get(section_id)
            track = track_by_name.get(track_id)
            if section is None:
                structured_errors.append(prefix + "section_id 不存在：" + section_id)
                continue
            if track is None:
                structured_errors.append(prefix + "track_id 不存在：" + track_id)
                continue
            start_value = recommendation.get("start_bar")
            end_value = recommendation.get("end_bar")
            if (
                isinstance(start_value, bool) or not isinstance(start_value, int)
                or isinstance(end_value, bool) or not isinstance(end_value, int)
            ):
                structured_errors.append(prefix + "必须提供整数 start_bar 和 end_bar。")
                continue
            start_bar = start_value
            end_bar = end_value
            section_start = int(section["bar"])
            section_end = int(section["end_bar"]) if "end_bar" in section else int(section["end_bar_exclusive"]) - 1
            if start_bar < section_start or end_bar > section_end or start_bar > end_bar:
                structured_errors.append(
                    prefix + f"小节范围 {start_bar}–{end_bar} 超出段落边界 {section_start}–{section_end}。"
                )
                continue
            notes_by_bar = {
                int(bar): int(count) for bar, count in track.get("notes_by_bar", {}).items()
            }
            scoped_note_count = sum(
                count for bar, count in notes_by_bar.items() if start_bar <= bar <= end_bar
            )
            if scoped_note_count <= 0:
                structured_errors.append(prefix + "指定范围内该轨道没有 MIDI 音符。")
                continue
            parameter = recommendation.get("parameter")
            evidence = str(recommendation.get("audible_evidence", "")).strip()
            if len(evidence) < 12:
                structured_errors.append(prefix + "audible_evidence 过短或缺失。")
                continue

            if parameter == "velocity_delta":
                expected_keys = {"section_id", "track_id", "start_bar", "end_bar", "parameter", "delta", "audible_evidence"}
                if set(recommendation) != expected_keys:
                    structured_errors.append(prefix + "velocity_delta 字段集合不符合规定 schema。")
                    continue
                delta = recommendation.get("delta")
                if isinstance(delta, bool) or not isinstance(delta, int):
                    structured_errors.append(prefix + "velocity_delta 必须提供整数 delta。")
                    continue
                if not 1 <= abs(delta) <= 6:
                    structured_errors.append(prefix + "velocity_delta 必须是 -6 至 +6 之间的非零整数。")
                    continue
                scoped_velocity = [
                    item for bar, item in track.get("velocity_by_bar", {}).items()
                    if start_bar <= int(bar) <= end_bar
                ]
                if not scoped_velocity:
                    structured_errors.append(prefix + "缺少指定小节的 velocity 源数据。")
                    continue
                minimum = min(int(item["min"]) for item in scoped_velocity)
                maximum = max(int(item["max"]) for item in scoped_velocity)
                if minimum + int(delta) < 1 or maximum + int(delta) > 127:
                    structured_errors.append(prefix + "力度改动会使 MIDI velocity 超出 1–127。")
                    continue
            elif parameter == "cc11_set":
                expected_keys = {"section_id", "track_id", "start_bar", "end_bar", "parameter", "bar", "current_value", "value", "audible_evidence"}
                if set(recommendation) != expected_keys:
                    structured_errors.append(prefix + "cc11_set 字段集合不符合规定 schema。")
                    continue
                bar = recommendation.get("bar")
                current_value = recommendation.get("current_value")
                new_value = recommendation.get("value")
                if isinstance(bar, bool) or not isinstance(bar, int) or not start_bar <= bar <= end_bar:
                    structured_errors.append(prefix + "cc11_set 必须提供范围内的整数 bar。")
                    continue
                if any(isinstance(v, bool) or not isinstance(v, int) for v in (current_value, new_value)):
                    structured_errors.append(prefix + "cc11_set 的 current_value/value 必须是整数。")
                    continue
                if not (1 <= current_value <= 127 and 1 <= new_value <= 127):
                    structured_errors.append(prefix + "CC11 数值必须位于 1–127。")
                    continue
                if abs(new_value - current_value) > 8 or new_value == current_value:
                    structured_errors.append(prefix + "CC11 单次改动必须为 1–8。")
                    continue
                existing_values = [
                    int(item["value"]) for item in track.get("cc11_events", [])
                    if int(item["bar"]) == bar
                ]
                if current_value not in existing_values:
                    structured_errors.append(
                        prefix + f"bar {bar} 没有匹配 current_value={current_value} 的既有 CC11 事件。"
                    )
                    continue
            else:
                structured_errors.append(prefix + "只允许 velocity_delta 或 cc11_set。")
                continue

            validated_recommendations.append(dict(recommendation))

    warnings: list[str] = []
    if out_of_scale:
        warnings.append("听音文本出现未经允许的音高或和弦标记：" + ", ".join(sorted(out_of_scale)))
    if out_of_scope:
        warnings.append("听音文本涉及本仓库不可编辑的现场录音或演奏环节：" + ", ".join(out_of_scope))
    if unsupported:
        warnings.append("建议区出现超出 MMD 修改契约的演奏/音色/效果器操作：" + ", ".join(unsupported))
    if schedule_change_lines:
        warnings.append("听音文本涉及轨道进入/退出时间调整，超出本轮允许的编辑契约。")
    if section_conflicts:
        warnings.append("段落与轨道事实冲突：模型把该段落音符数为 0 的轨道描述成实际演奏或前景声部。")
    if time_range_mismatches:
        warnings.append("段落时码错误：模型给出的段落时间范围与 MMD marker 时间线不一致。")
    if bar_range_mismatches:
        warnings.append("段落小节范围错误：模型把段落或建议范围扩展到实际 marker 边界之外。")
    if track_time_conflicts:
        warnings.append("轨道进入时间错误：模型声称轨道在没有 MIDI 音符的时刻开始或接续。")
    if missing_sections:
        warnings.append("段落评审不完整：模型没有逐一覆盖所有 MMD 段落。")
    if freeform_edit_claims:
        warnings.append("建议区包含未进入结构化 JSON 契约的自由文本修改指令。")
    if structured_errors:
        warnings.extend(structured_errors)

    global_failure = bool(warnings)
    approved = validated_recommendations if not global_failure else []
    if global_failure:
        audit_status = "rejected"
    elif approved:
        audit_status = "passed"
    else:
        audit_status = "no_recommendations"

    return {
        "allowed_pitch_classes": ["D", "E", "F#", "A", "B"],
        "out_of_scale_tokens": sorted(out_of_scale),
        "out_of_workflow_terms": out_of_scope,
        "unsupported_edit_terms": unsupported,
        "track_schedule_change_mentions": schedule_change_lines,
        "source_section_track_conflicts": section_conflicts,
        "section_time_range_mismatches": time_range_mismatches,
        "section_bar_range_mismatches": bar_range_mismatches,
        "track_entry_time_conflicts": track_time_conflicts,
        "missing_sections": missing_sections,
        "freeform_edit_claims": freeform_edit_claims,
        "structured_recommendation_errors": structured_errors,
        "validated_recommendations": validated_recommendations,
        "approved_recommendations": approved,
        "status": audit_status,
        "warnings": warnings,
        "scope": "Deterministic source checks gate structured edit candidates; audio audibility and musical value still require listening review.",
    }


def persist(review: dict[str, Any], body: str = "") -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(
        json.dumps(review, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    runtime = review.get("runtime", {})
    lines = [
        "# MOSS-Music 听音评审",
        "",
        "- 状态：**" + str(review.get("status", "unknown")) + "**",
        "- 模型：MOSS-Music-8B-Instruct，"
        + str(review.get("language_model_quantization", "Q4_K_M"))
        + " 语言模型 + F16 音频塔",
        "- 推理引擎：HOT-Step CPP " + HOT_STEP_VERSION + "，"
        + str(runtime.get("backend", "CPU")) + " / GGML",
        "- 输入：" + str(AUDIO),
    ]
    if runtime.get("device"):
        lines.append("- 计算设备：" + str(runtime["device"]))
    duration = review.get("audio", {}).get("duration_seconds")
    if duration is not None:
        lines.append("- 音频时长：" + format(duration, ".2f") + " 秒")
    lines.extend(["", "## 模型听音结果", ""])
    if body.strip():
        lines.append(body.strip())
    elif review.get("error"):
        lines.append("听音评审未完成：" + str(review["error"]))
    else:
        lines.append("本次运行没有生成听音文本。")
    audit = review.get("recommendation_audit", {})
    warnings = audit.get("warnings", [])
    lines.extend(["", "## 建议约束扫描", ""])
    if audit.get("status") == "passed":
        lines.append("**结构化候选修改已通过源文件范围审计。** 通过审计不等于音乐性必然改善，仍需进行 A/B 渲染比较。")
        lines.extend("- " + json.dumps(item, ensure_ascii=False) for item in audit.get("approved_recommendations", []))
    elif audit.get("status") == "no_recommendations":
        lines.append("模型没有提出达到结构化契约的修改建议；本轮保留编曲，不为制造改动而改动。")
    else:
        lines.append("**本轮听音结果未通过源事实/修改契约审计；所有候选修改均不可直接应用。**")
        lines.extend("- " + item for item in warnings)
        for key, title in (
            ("source_section_track_conflicts", "段落/轨道冲突"),
            ("section_time_range_mismatches", "段落时间范围冲突"),
            ("section_bar_range_mismatches", "段落小节范围冲突"),
            ("track_entry_time_conflicts", "轨道进入时间冲突"),
            ("missing_sections", "未覆盖段落"),
            ("freeform_edit_claims", "自由文本建议"),
            ("structured_recommendation_errors", "结构化建议问题"),
        ):
            items = audit.get(key, [])
            if items:
                lines.append("")
                lines.append("**" + title + "：**")
                lines.extend("- " + json.dumps(item, ensure_ascii=False) for item in items)
    lines.extend([
        "",
        "## 结果解释",
        "",
        "这是基于渲染后 FLAC 的模型听觉描述，不是客观音频质量测量。模型意见应与 MIDI 结构检查、响度测量和人工聆听结合判断。Q4_K_M 量化权重相对 Q8_0 的质量差异尚无独立对照结果。",
        "",
    ])
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")

    if BUILD_REPORT.exists():
        try:
            build_report = json.loads(BUILD_REPORT.read_text(encoding="utf-8"))
            build_report["music_review"] = review
            BUILD_REPORT.write_text(
                json.dumps(build_report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except Exception as exc:
            log("could not merge into build/report.json: " + str(exc))

    summary = [
        "## MOSS-Music 听音评审",
        "",
        "- 状态：**" + str(review.get("status", "unknown")) + "**",
        "- 模型：MOSS-Music-8B-Instruct（"
        + str(review.get("language_model_quantization", "Q4_K_M"))
        + " + F16 Audio Tower）",
        "- 运行方式：HOT-Step CPP ace-caption / "
        + str(runtime.get("backend", "CPU"))
        + ((" / " + str(runtime.get("device"))) if runtime.get("device") else ""),
    ]
    if duration is not None:
        summary.append("- 音频时长：" + format(duration, ".2f") + " 秒")
    summary.extend(["", body.strip() if body.strip() else str(review.get("error", "无听音文本。")), ""])
    if warnings:
        summary.extend(["", "### 建议约束扫描", *("- " + item for item in warnings), ""])
    append_summary("\n".join(summary))


def run_command(
    command: list[str],
    *,
    timeout: int = 3600,
    env: dict[str, str] | None = None,
) -> tuple[int, list[str]]:
    """Stream process output to Actions and emit a heartbeat every minute."""
    log("$ " + " ".join(command))
    process = subprocess.Popen(
        command,
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        env=env,
    )
    output: list[str] = []

    def forward() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            clean = line.rstrip()
            output.append(clean)
            log(clean)

    reader = threading.Thread(target=forward, daemon=True)
    reader.start()
    start = time.monotonic()
    while process.poll() is None:
        try:
            process.wait(timeout=60)
        except subprocess.TimeoutExpired:
            elapsed = int(time.monotonic() - start)
            log("still running (" + str(elapsed // 60) + " min elapsed)")
            if elapsed >= timeout:
                process.kill()
                reader.join(timeout=10)
                raise subprocess.TimeoutExpired(command, timeout, output="\n".join(output[-30:]))
    reader.join(timeout=30)
    return int(process.returncode or 0), output


def download(url: str, destination: Path, minimum_size: int, timeout: int = 3600) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and destination.stat().st_size >= minimum_size:
        log("cache hit: " + destination.name + " (" + str(destination.stat().st_size) + " bytes)")
        return
    if destination.exists():
        destination.unlink()
    log("downloading " + destination.name)
    command = [
        "curl", "--fail", "--location", "--show-error", "--progress-bar",
        "--retry", "5", "--retry-all-errors", "--connect-timeout", "30",
        "--continue-at", "-", "--output", str(destination), url,
    ]
    return_code, output = run_command(command, timeout=timeout)
    if return_code != 0:
        raise RuntimeError(
            "download failed for " + destination.name + " (exit " + str(return_code) + "):\n"
            + "\n".join(output[-12:])
        )
    if not destination.is_file() or destination.stat().st_size < minimum_size:
        raise RuntimeError("downloaded file is incomplete: " + str(destination))


def audio_duration(path: Path) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    result = subprocess.run(
        [
            ffprobe, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    try:
        return float(result.stdout.strip())
    except ValueError:
        return None


def main() -> int:
    BUILD.mkdir(parents=True, exist_ok=True)
    for stale in (REPORT_JSON, REPORT_MD, AUDIO_WAV, BUILD / "music_review.raw.txt", PROMPT_OUTPUT):
        stale.unlink(missing_ok=True)
    backend_mode = os.environ.get("MOSS_BACKEND", "CPU").strip().upper()
    use_cuda = backend_mode == "CUDA"
    backend_device = os.environ.get("MOSS_BACKEND_DEVICE", "CUDA0") if use_cuda else "CPU"
    if backend_mode not in {"CPU", "CUDA"}:
        raise ValueError("MOSS_BACKEND must be CPU or CUDA")
    models_dir = Path(
        os.environ.get(
            "MOSS_MODELS_DIR",
            str(Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "moss-models"),
        )
    )
    model_filenames = (
        ("moss-lm-q8_0.gguf", "moss-lm-q4_k_m.gguf", "moss-aud-f16.gguf")
        if use_cuda
        else ("moss-lm-q4_k_m.gguf", "moss-aud-f16.gguf")
    )
    review: dict[str, Any] = {
        "status": "failed",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": "OpenMOSS-Team/MOSS-Music-8B-Instruct",
        "language_model_quantization": "Q8_0 (Q4_K_M fallback)" if use_cuda else "Q4_K_M",
        "audio_tower_quantization": "F16",
        "runtime": {
            "project": "scragnog/HOT-Step-CPP",
            "version": HOT_STEP_VERSION,
            "backend": "CUDA" if use_cuda else "CPU",
            "device": backend_device,
            "binary": "ace-caption",
            "cpu_threads_requested": CPU_THREADS,
            "prompt_language": "English",
            "report_language": "Simplified Chinese",
            "review_profile": "MIDI-render-aware section-matrix diagnosis v4",
            "archive_sha256_expected": os.environ.get(
                "MOSS_HOT_STEP_ARCHIVE_SHA256", HOT_STEP_CPU_SHA256
            ),
        },
        "audio": {"path": str(AUDIO)},
    }
    if use_cuda:
        review["runtime"]["gpu_devices"] = os.environ.get("MOSS_GPU_DEVICES", "")
    body = ""

    try:
        if not AUDIO.is_file() or AUDIO.stat().st_size < 1000:
            review["status"] = "skipped"
            review["error"] = "本次构建没有生成有效 FLAC，跳过模型听音。"
        else:
            review["audio"]["size_bytes"] = AUDIO.stat().st_size
            review["audio"]["sha256"] = sha256_file(AUDIO)
            duration = audio_duration(AUDIO)
            review["audio"]["duration_seconds"] = duration

            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                raise RuntimeError("ffmpeg was not found; MOSS-Music input preparation requires it")

            # HOT-Step CPP v1.6.0's Linux ace-caption wraps its FFmpeg command in
            # Windows-style outer quotes. Passing FLAC therefore fails with:
            #   sh: 1: /usr/bin/ffmpeg -y ...: not found
            # Feed ace-caption a canonical WAV instead; WAV is read directly and
            # bypasses that broken CLI transcoding path.
            log("preparing mono 16 kHz PCM WAV for MOSS-Music")
            converted = subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(AUDIO), "-map", "0:a:0", "-vn",
                    "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
                    str(AUDIO_WAV),
                ],
                capture_output=True,
                text=True,
                timeout=300,
            )
            if converted.returncode != 0:
                raise RuntimeError(
                    "FFmpeg FLAC-to-WAV conversion failed: "
                    + converted.stderr[-2000:]
                )
            if not AUDIO_WAV.is_file() or AUDIO_WAV.stat().st_size <= 44:
                raise RuntimeError("FFmpeg did not create a valid MOSS input WAV")
            wav_duration = audio_duration(AUDIO_WAV)
            if wav_duration is None:
                raise RuntimeError("Could not read the converted MOSS input WAV duration")
            if duration is not None and abs(wav_duration - duration) > 0.5:
                raise RuntimeError(
                    "MOSS input WAV duration mismatch: source="
                    + format(duration, ".3f") + "s, wav="
                    + format(wav_duration, ".3f") + "s"
                )
            review["model_input"] = {
                "path": str(AUDIO_WAV),
                "codec": "pcm_s16le",
                "sample_rate": 16000,
                "channels": 1,
                "duration_seconds": wav_duration,
                "size_bytes": AUDIO_WAV.stat().st_size,
                "sha256": sha256_file(AUDIO_WAV),
            }

            models_dir.mkdir(parents=True, exist_ok=True)
            for filename in model_filenames:
                download(MODEL_URLS[filename], models_dir / filename, MIN_MODEL_BYTES[filename])
            review["models"] = {
                name: {
                    "path": str(models_dir / name),
                    "size_bytes": (models_dir / name).stat().st_size,
                }
                for name in model_filenames
            }

            runner_temp = Path(os.environ.get("RUNNER_TEMP", "/tmp"))
            runtime_root = Path(
                os.environ.get("MOSS_RUNTIME_DIR", str(runner_temp / "moss-music-runtime"))
            )
            runtime_root.mkdir(parents=True, exist_ok=True)
            configured_executable = os.environ.get("MOSS_EXECUTABLE")
            if configured_executable:
                executable = Path(configured_executable).resolve()
                if not executable.is_file():
                    raise RuntimeError("Configured ace-caption executable does not exist: " + str(executable))
                try:
                    executable.chmod(executable.stat().st_mode | 0o111)
                except OSError:
                    # Kaggle kernel inputs are read-only. Copy only the executable
                    # when the mounted output did not preserve its executable bit.
                    copied_executable = runtime_root / "ace-caption"
                    shutil.copy2(executable, copied_executable)
                    copied_executable.chmod(copied_executable.stat().st_mode | 0o111)
                    executable = copied_executable
                log("using prebuilt HOT-Step executable: " + str(executable))
                archive_sha = os.environ.get("MOSS_HOT_STEP_ARCHIVE_SHA256", "")
                if archive_sha:
                    review["runtime"]["archive_sha256"] = archive_sha
            else:
                extract_root = runtime_root / "extracted"
                archive = runtime_root / ("HOT-Step-CPP-" + HOT_STEP_VERSION + "-linux-x64-cpu.tar.gz")
                download(HOT_STEP_CPU_URL, archive, 140_000_000)
                archive_sha = sha256_file(archive)
                review["runtime"]["archive_sha256"] = archive_sha
                if archive_sha.lower() != HOT_STEP_CPU_SHA256:
                    raise RuntimeError(
                        "HOT-Step CPU archive SHA256 mismatch: expected "
                        + HOT_STEP_CPU_SHA256 + ", got " + archive_sha
                    )
                if extract_root.exists():
                    shutil.rmtree(extract_root)
                extract_root.mkdir(parents=True, exist_ok=True)
                log("extracting HOT-Step CPP CPU runtime")
                subprocess.run(
                    ["tar", "-xzf", str(archive), "-C", str(extract_root)],
                    check=True,
                    timeout=300,
                )
                candidates = [
                    path for path in extract_root.rglob("ace-caption")
                    if path.is_file() and path.parent.name == "engine"
                ]
                if not candidates:
                    raise RuntimeError("ace-caption was not found in the HOT-Step CPU release archive")
                executable = candidates[0]
                executable.chmod(executable.stat().st_mode | 0o111)

            prompt_file = runtime_root / "music-review-prompt-zh.txt"
            context_data, context_prompt = build_verified_composition_context(duration)
            review["verified_composition_context"] = context_data
            review["runtime"]["review_profile"] = "MIDI-render-aware section-matrix diagnosis v4"
            review["runtime"]["prompt_version"] = 4
            prompt_text = PROMPT + "\n\n" + context_prompt + "\n"
            review["runtime"]["prompt_sha256"] = hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()
            prompt_file.write_text(prompt_text, encoding="utf-8")
            PROMPT_OUTPUT.write_text(prompt_text, encoding="utf-8")
            output_file = BUILD / "music_review.raw.txt"
            output_file.unlink(missing_ok=True)

            max_seconds = 420
            if duration is not None:
                max_seconds = min(420, max(1, math.ceil(duration) + 3))
            def run_model(lm_path: Path) -> str:
                command = [
                    str(executable),
                    "--models", str(models_dir),
                    "--lm", str(lm_path),
                    "--family", "moss",
                    "--src-audio", str(AUDIO_WAV),
                    "--mode", "prose",
                    "--prompt-file", "prose=" + str(prompt_file),
                    "--max-seconds", str(max_seconds),
                    "--max-tokens", "1400",
                    "--temperature", "0",
                    "--rep-penalty", "1.0",
                    "--freq-penalty", "0.3",
                    "--seed", "20261209",
                    "-o", str(output_file),
                ]
                env = os.environ.copy()
                engine_dir = os.environ.get("MOSS_ENGINE_DIR", str(executable.parent))
                env["LD_LIBRARY_PATH"] = engine_dir + os.pathsep + env.get("LD_LIBRARY_PATH", "")
                env["GGML_N_THREADS"] = str(CPU_THREADS)
                env["OMP_NUM_THREADS"] = str(CPU_THREADS)
                if use_cuda:
                    env["GGML_BACKEND"] = backend_device
                else:
                    env.pop("GGML_BACKEND", None)
                log("requesting GGML_N_THREADS=" + str(CPU_THREADS))
                log("requesting GGML_BACKEND=" + (backend_device if use_cuda else "default CPU"))
                return_code, output = run_command(command, timeout=55 * 60, env=env)
                if return_code != 0:
                    raise RuntimeError(
                        "ace-caption exited with code " + str(return_code) + ":\n"
                        + "\n".join(output[-35:])
                    )
                backend_line = next((line for line in output if "MOSS backend:" in line), "")
                if not backend_line:
                    raise RuntimeError(
                        "ace-caption did not report MOSS backend initialization:\n"
                        + "\n".join(output[-35:])
                    )
                if use_cuda and "CUDA" not in backend_line.upper():
                    raise RuntimeError("MOSS did not initialize a CUDA backend: " + backend_line)
                if not use_cuda and "CPU" not in backend_line.upper():
                    raise RuntimeError("MOSS CPU backend mismatch: " + backend_line)
                expected_threads = "CPU threads: " + str(CPU_THREADS)
                if expected_threads not in backend_line:
                    raise RuntimeError(
                        "MOSS backend thread count mismatch; expected "
                        + expected_threads + ", actual backend line: " + backend_line
                    )
                review["runtime"]["cpu_threads_actual"] = CPU_THREADS
                review["runtime"]["backend_line"] = backend_line
                if not output_file.is_file():
                    raise RuntimeError("ace-caption finished without creating a report file")
                result = output_file.read_text(encoding="utf-8", errors="replace").strip()
                if not result:
                    raise RuntimeError("ace-caption finished with an empty listening report")
                return result

            log(
                "starting MOSS-Music on " + format(duration, ".1f") + "s FLAC"
                if duration is not None else "starting MOSS-Music"
            )
            candidate_models = (
                [("Q8_0", models_dir / "moss-lm-q8_0.gguf"),
                 ("Q4_K_M", models_dir / "moss-lm-q4_k_m.gguf")]
                if use_cuda
                else [("Q4_K_M", models_dir / "moss-lm-q4_k_m.gguf")]
            )
            body = ""
            for index, (quantization, lm_path) in enumerate(candidate_models):
                output_file.unlink(missing_ok=True)
                try:
                    body = run_model(lm_path)
                    review["language_model_quantization"] = quantization
                    review["runtime"]["selected_quantization"] = quantization
                    log("selected language-model quantization: " + quantization)
                    break
                except Exception as model_exc:
                    message = str(model_exc).lower()
                    oom_signals = (
                        "out of memory", "cuda error 2", "cuda_error_out_of_memory",
                        "cudamalloc", "failed to allocate", "allocation failed",
                        "not enough memory", "alloc failed", "cublas_status_alloc_failed",
                        "cuda malloc failed", "out of device memory",
                    )
                    is_oom = any(signal in message for signal in oom_signals)
                    if use_cuda and index == 0 and is_oom:
                        log("Q8_0 ran out of available GPU memory; retrying with Q4_K_M")
                        continue
                    raise
            if not body:
                raise RuntimeError("MOSS inference completed without a report body")
            review["status"] = "success"
            review["recommendation_audit"] = audit_model_recommendations(
                body, review.get("verified_composition_context", {})
            )
            review["result_file"] = "music_review.md"
            review["inference"] = {
                "max_seconds": max_seconds,
                "max_tokens": 1800,
                "temperature": 0.0,
                "seed": 20261209,
                "language_model": review["language_model_quantization"],
            }
            log("listening review completed")
    except Exception as exc:
        review["status"] = "failed"
        review["error"] = type(exc).__name__ + ": " + str(exc)
        log(review["error"])

    persist(review, body)
    # A caught inference exception must still be visible as a failed Actions step.
    # The job uses if: always() on uploads, so diagnostics remain available.
    return 1 if review.get("status") == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
