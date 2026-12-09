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

PROMPT = "You are a critical listening analyst for music rendered from a verified MIDI arrangement. Your task is to compare the audible result with the supplied source facts, then recommend only small, valid, directly actionable MMD edits.\n\nTHIS IS NOT A LIVE RECORDING.\nThe audio is a FluidSynth render of the current MIDI file using the FluidR3 GM SoundFont. The model receives a 16 kHz mono downmix. There was no live performer, microphone, preamplifier, acoustic recording room, piano pedal, or live performance technique.\n\nSOURCE FACTS ARE AUTHORITATIVE.\nThe context appended below is extracted from the exact MIDI and MMD used for this render. It includes:\n- Exact active tracks and note counts.\n- The GM sound assigned to each track.\n- The bars and sections in which each track actually has notes.\n- Pitch range, note velocity range and controller ranges.\n- The composition's declared role for each section.\n- The validated allowed pitch classes.\n\nThe source facts describe what was encoded. The audio alone determines what is perceptually prominent or masked. Do not confuse those two kinds of evidence.\n\nNON-NEGOTIABLE SOURCE CONSTRAINTS\n1. The only allowed pitch classes are D, E, F#, A and B. Every pitched track has already passed this validation. Do not propose G, G#, C#, F, C, or any other pitch class. Do not invent chord names or passing notes. If you propose adding or changing notes, spell out their pitch classes and confirm they all belong to D, E, F#, A, B. When unsure, suggest a non-pitch change such as relative velocity or CC11 instead.\n2. Do not propose delaying, removing or adding a track unless you first compare the proposal with that track's verified bar range and section note counts. Never say a part enters at a time that contradicts the supplied schedule.\n3. Do not alter the declared role of a section merely because a different instrument sounds louder. Instead, compare intended lead role with perceived foreground: for example, if the piano dominates while cello is the intended Theme A lead, report this as a possible balance/masking mismatch.\n4. Existing source material is not a request to add more notes. Do not add a chord, arpeggio or flourish just to make the ending feel more conclusive. The ending's intended thinning and decay are part of the arrangement; recommend changing them only when a clear audible defect supports it.\n5. Every recommendation must target an existing track and a specific existing section. If the context gives no evidence for a change, do not recommend it.\n\nWHAT YOU MAY RECOMMEND\nLimit proposals to modest edits available in MMD: relative note velocity, CC11 expression, note duration, note density, register, voicing using only allowed pitches, or a small number of event-timing changes. Avoid recommending new instruments or an orchestration rewrite. Do not invent current controller values; use the verified values in the context or express a small relative adjustment.\n\nLISTENING METHOD AND CLAIMS\n- Compare the perceived foreground and background with the declared section roles and the verified note activity. Explicitly report meaningful mismatches.\n- Distinguish clearly audible, audible but weak, masked/mixed, and not reliably identifiable. A source track can exist without being individually audible.\n- Describe attack, sustain, register, rhythmic activity, density, balance, and transitions in audible terms.\n- The mono input provides no evidence about stereo placement, panning or stereo width.\n- Do not claim to inspect a waveform, spectrogram or score. Do not claim exact pitch, chord, BPM or note facts by ear.\n- Do not recommend microphone placement, preamps, acoustic treatment, piano pedals, live rubato, bowing, breathing or physical playing technique.\n- Do not recommend EQ, compression, reverb plugins or mastering changes; they are not editable source controls in this workflow.\n- Avoid generic praise and unsupported fault claims. Do not force three recommendations.\n- Do not group multiple distinct MMD sections into one vague time span. Use the exact supplied section title and its approximate time range.\n- If the report's audible claim conflicts with source facts, state the mismatch rather than changing the source facts to fit the perception.\n\nOUTPUT LANGUAGE: Simplified Chinese.\n\nOUTPUT FORMAT\n一、整体听感\n两三句话概括实际听到的前景、伴奏、织体密度和段落变化。不要自行补充调性、和弦或演奏方式。\n\n二、源安排与实际听感对照\n逐段检查六个段落。每段写出：\n- 源文件指定的主要角色（来自 MMD 标注）。\n- 实际听到的前景声部或声音层；无法确认时明确写出。\n- 是否存在“预期主奏未能突出”或“伴奏反而占据前景”的差异。\n不能用源文件中的轨道存在性代替听觉证据。\n\n三、最值得尝试的 MMD 修改\n最多两项，按预期改善幅度排序。每项必须写：\n- 精确段落：使用上下文中的段落名和时间范围，不得跨段合并。\n- 听觉证据：描述实际可复听的现象。\n- 源文件核对：指出对应轨道当前确实在哪些小节有音符、音区/力度大致如何。\n- 最小改动：只提出一条具体改动，指定已有轨道和作用范围；不得给出违反音阶或轨道时间表的方案。\n- 预期作用与置信度：说明预期改善什么，以及判断的不确定性。\n\n四、值得保留的部分\n最多两项，给出明确听觉证据。\n\n五、无法可靠判断的内容\n列出单声道、GM 音色相似性、声部遮蔽等限制。\n\n六、建议自检\n逐条确认：\n- 每条建议使用的都是现有轨道。\n- 每条建议位于该轨道实际有音符的小节范围内。\n- 新增或修改的音高全部属于 D、E、F#、A、B；没有提出音高变化时写“未提出音高变化”。\n- 没有出现录音链、真人演奏或物理演奏建议。\n- 没有把源文件意图或轨道统计伪装成实际听觉发现。\n\n没有通过自检的建议必须删除，不能用免责声明保留。"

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
            count = sum(1 for item in notes if start_tick <= item[0] < end_tick)
            section_counts.append({
                "label": section["label"],
                "time_range": section["time_range"],
                "note_count": count,
            })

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
            "label": marker["label"],
            "bar": int(marker["bar"]),
            "end_bar_exclusive": end_bar,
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
        prompt_lines.append("- MMD section timeline and declared roles (declared intent, not proof of what is audible):")
        for section in context["sections"]:
            intent = section.get("declared_intent") or "No role annotation"
            prompt_lines.append(
                f"  • {section['time_range']} {section['label']} "
                f"(bars {section['bar']}–{section['end_bar_exclusive'] - 1}): {intent}"
            )
    else:
        prompt_lines.append("- No reliable MMD section timeline was available for this run.")

    if context["tracks"]:
        prompt_lines.append("- Exact track activity from the generated MIDI (section counts are note onsets):")
        for track in context["tracks"]:
            counts = "; ".join(
                f"{item['label']}: {item['note_count']} notes"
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
            prompt_lines.append(
                f"  • {track['name']}: {track['note_count']} notes; "
                f"GM {track['gm_program_zero_based']} {track['gm_patch']}; "
                f"active bars {track['start_bar']}–{track['end_bar']}; "
                f"pitch {track['pitch_min']}–{track['pitch_max']}; "
                f"velocity min/median/max {track['velocity_min']}/{track['velocity_median']}/{track['velocity_max']}; "
                f"CC7 range {cc7}; CC11 range {cc11}; {counts}."
            )
    else:
        prompt_lines.append("- No reliable MIDI track profile could be generated.")

    prompt_lines.extend([
        "- Treat all MIDI profiles and section roles as source facts. Judge audibility only from the audio.",
        "- Never suggest an entry/exit change that contradicts the verified active bars.",
        "- The pitch whitelist is absolute: D, E, F#, A, B only. Never suggest or name an out-of-set pitch/chord.",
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
    r"(?<![A-Za-z0-9])([A-G](?:#|b)?(?:maj7|m7b5|m7|m|dim7|dim|aug|sus\d*|add\d*)?\d*(?:/[A-G](?:#|b)?)?)(?![A-Za-z0-9])"
)


def audit_model_recommendations(body: str, context: dict[str, Any]) -> dict[str, Any]:
    """Flag obvious violations; this is a guardrail, not a semantic proof."""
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

    schedule_terms = ("推迟", "延迟", "提前", "后移", "移除", "删除", "移到", "移至", "改到", "进入时间", "才进入", "之后进入", "再进入", "延后")
    track_aliases = {
        "piano": ("钢琴", "piano"),
        "cello": ("大提琴", "cello"),
        "violin": ("小提琴", "violin"),
        "string_ensemble": ("弦乐群", "弦乐合奏", "string ensemble", "string_ensemble"),
        "warm_synth_pad": ("暖垫", "合成器铺底", "warm pad", "warm_synth_pad"),
        "electric_piano": ("电钢琴", "electric piano", "electric_piano"),
    }
    schedule_change_lines = []
    for line in body.splitlines():
        if any(term in line for term in schedule_terms):
            mentioned_tracks = [
                track for track, aliases in track_aliases.items()
                if any(alias.lower() in line.lower() for alias in aliases)
            ]
            if mentioned_tracks:
                schedule_change_lines.append({
                    "line": line.strip(),
                    "tracks_to_check": mentioned_tracks,
                })

    warnings = []
    if out_of_scale:
        warnings.append(
            "听音建议出现未经允许的音高或和弦标记：" + ", ".join(sorted(out_of_scale))
        )
    if out_of_scope:
        warnings.append(
            "听音建议涉及本仓库不可编辑的现场录音或演奏环节：" + ", ".join(out_of_scope)
        )
    if schedule_change_lines:
        warnings.append(
            "听音建议涉及轨道进入/退出时间调整，必须先与实际 MIDI 小节范围核对。"
        )

    return {
        "allowed_pitch_classes": ["D", "E", "F#", "A", "B"],
        "out_of_scale_tokens": sorted(out_of_scale),
        "out_of_workflow_terms": out_of_scope,
        "track_schedule_change_mentions": schedule_change_lines,
        "warnings": warnings,
        "scope": "Heuristic text scan only; it does not prove that the remaining recommendations are musically valid.",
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
    if warnings:
        lines.append("**发现需要人工复核的事项；相关建议不要直接用于修改 MMD：**")
        lines.extend("- " + item for item in warnings)
    else:
        lines.append("未发现明确的超出音阶或工作流范围的词项；这只是规则扫描，不代表建议已经通过音乐性验证。")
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
            "review_profile": "MIDI-render-aware source-audited diagnosis v3",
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
            review["runtime"]["review_profile"] = "MIDI-render-aware source-audited diagnosis v3"
            review["runtime"]["prompt_version"] = 3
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
                "max_tokens": 1400,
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
