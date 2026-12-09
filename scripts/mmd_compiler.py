#!/usr/bin/env python3
"""Compile MIDI Markdown tracks into a standards-compliant multi-track MIDI file.

The upstream CLI currently assumes its Track AST nodes are dictionaries during
success reporting and compiles only document-level events. This adapter uses
the public parser/expander objects and writes one real MIDI track per MMD track.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import mido
from mido import Message, MetaMessage, MidiFile, MidiTrack

from midi_markdown.expansion.expander import CommandExpander
from midi_markdown.parser.ast_nodes import MIDICommand
from midi_markdown.parser.parser import MMDParser


def _priority(message: Message | MetaMessage) -> int:
    if message.is_meta:
        if message.type in {"set_tempo", "time_signature", "key_signature"}:
            return 0
        return 1
    return {
        "control_change": 2,
        "program_change": 3,
        "note_off": 4,
        "note_on": 5,
    }.get(message.type, 6)


def _message_from_event(event: dict[str, Any], default_channel: int) -> Message | MetaMessage | None:
    event_type = str(event.get("type", "")).lower()
    channel_value = event.get("channel")
    channel = int(channel_value if channel_value not in (None, 0) else default_channel) - 1
    channel = max(0, min(15, channel))

    data1 = event.get("data1", 0)
    data2 = event.get("data2", 0)
    when = int(event.get("time", 0))

    if event_type == "note_on":
        return Message("note_on", channel=channel, note=int(data1), velocity=int(data2 or 0), time=when)
    if event_type == "note_off":
        return Message("note_off", channel=channel, note=int(data1), velocity=int(data2 or 0), time=when)
    if event_type in {"pc", "program_change"}:
        return Message("program_change", channel=channel, program=int(data1), time=when)
    if event_type in {"cc", "control_change"}:
        return Message("control_change", channel=channel, control=int(data1), value=int(data2), time=when)
    if event_type in {"pb", "pitch_bend"}:
        value = int(data1)
        # MMD stores the unsigned 0..16383 MIDI pitch-bend value; Mido uses
        # the signed -8192..8191 representation.
        if 0 <= value <= 16383:
            value -= 8192
        return Message("pitchwheel", channel=channel, pitch=value, time=when)
    if event_type in {"cp", "channel_pressure"}:
        return Message("aftertouch", channel=channel, value=int(data1), time=when)
    if event_type in {"pp", "poly_pressure"}:
        return Message("polytouch", channel=channel, note=int(data1), value=int(data2), time=when)
    if event_type == "tempo":
        bpm = float(data1)
        if bpm <= 0:
            raise ValueError(f"Tempo must be positive, got {bpm}")
        return MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=when)
    return None


def _collect_text_meta(track_ast: Any, expander: CommandExpander) -> list[tuple[int, MetaMessage]]:
    collected: list[tuple[int, MetaMessage]] = []
    for node in track_ast.events:
        if not isinstance(node, dict) or node.get("type") != "timed_event":
            continue
        tick = expander._resolve_timing(node.get("timing"))
        for command in node.get("commands", []):
            if not isinstance(command, MIDICommand):
                continue
            if command.type == "key_signature":
                key_sig = command.params.get("key_sig")
                children = getattr(key_sig, "children", [])
                key_name = str(children[0]) if children else str(key_sig or "C")
                is_minor = any(str(child).lower() in {"m", "min", "minor"} for child in children[1:])
                if is_minor:
                    key_name += "m"
                # Mido encodes major/minor in the key string (for example D or Dm).
                collected.append((tick, MetaMessage("key_signature", key=key_name, time=0)))
                continue
            if command.type not in {"marker", "text", "lyric", "cue_point", "cuepoint"}:
                continue
            text = str(command.params.get("text", ""))
            if command.type == "marker":
                meta_type = "marker"
            elif command.type == "lyric":
                meta_type = "lyrics"
            elif command.type in {"cue_point", "cuepoint"}:
                meta_type = "cue_marker"
            else:
                meta_type = "text"
            collected.append((tick, MetaMessage(meta_type, text=text, time=0)))
    return collected


def compile_file(source: Path, destination: Path) -> dict[str, Any]:
    parser = MMDParser()
    document = parser.parse_file(source)
    frontmatter = document.frontmatter or {}
    ppq = int(frontmatter.get("ppq", 480))
    tempo = float(frontmatter.get("tempo", 120))
    time_signature = frontmatter.get("time_signature", [4, 4])
    if not isinstance(time_signature, (list, tuple)) or len(time_signature) != 2:
        raise ValueError("time_signature must contain numerator and denominator")
    numerator, denominator = int(time_signature[0]), int(time_signature[1])

    if ppq <= 0 or tempo <= 0 or numerator <= 0 or denominator <= 0:
        raise ValueError("PPQ, tempo, and time signature values must be positive")

    midi = MidiFile(type=1, ticks_per_beat=ppq, charset="utf-8")
    source_tracks = list(document.tracks)
    if not source_tracks and document.events:
        # Keep simple single-track MMD documents supported as well.
        from midi_markdown.parser.ast_nodes import Track

        source_tracks = [Track(name="Main", events=document.events)]

    if not source_tracks:
        raise ValueError("The MMD document contains no tracks or events")

    total_events = 0
    note_count = 0

    for track_index, track_ast in enumerate(source_tracks):
        default_channel = int(track_ast.channel or frontmatter.get("default_channel", 1))
        expander = CommandExpander(
            ppq=ppq,
            tempo=tempo,
            time_signature=(numerator, denominator),
            source_file=str(source),
        )

        for name, value in (document.defines or {}).items():
            expander.symbol_table.define(name, value)

        expanded = expander.process_ast(track_ast.events)
        timeline: list[tuple[int, int, int, Message | MetaMessage]] = []
        sequence = 0

        for event in expanded:
            converted = _message_from_event(event, default_channel)
            if converted is None:
                continue
            absolute_tick = int(event.get("time", 0))
            converted.time = 0
            timeline.append((absolute_tick, _priority(converted), sequence, converted))
            sequence += 1
            total_events += 1
            if converted.type == "note_on" and converted.velocity > 0:
                note_count += 1

        for tick, meta in _collect_text_meta(track_ast, expander):
            timeline.append((tick, 1, sequence, meta))
            sequence += 1

        output_track = MidiTrack()
        midi.tracks.append(output_track)
        output_track.append(MetaMessage("track_name", name=str(track_ast.name), time=0))

        if track_index == 0:
            output_track.append(
                MetaMessage(
                    "time_signature",
                    numerator=numerator,
                    denominator=denominator,
                    clocks_per_click=24,
                    notated_32nd_notes_per_beat=8,
                    time=0,
                )
            )

        timeline.sort(key=lambda item: (item[0], item[1], item[2]))
        previous_tick = 0
        for absolute_tick, _, _, message in timeline:
            if absolute_tick < previous_tick:
                raise ValueError(f"Non-monotonic event time in track {track_ast.name}")
            message.time = absolute_tick - previous_tick
            output_track.append(message)
            previous_tick = absolute_tick

        output_track.append(MetaMessage("end_of_track", time=0))

    destination.parent.mkdir(parents=True, exist_ok=True)
    midi.save(destination)

    check = MidiFile(destination, charset="utf-8")
    return {
        "tracks": len(check.tracks),
        "events": total_events,
        "notes": note_count,
        "ticks_per_beat": check.ticks_per_beat,
        "duration_seconds": round(check.length, 3),
        "format": check.type,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = compile_file(args.source, args.destination)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
