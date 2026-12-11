#!/usr/bin/env python3
"""Enforce pairwise differences between independent MIDI arrangements."""
from __future__ import annotations

import argparse
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import mido

VARIANTS = {
    "harp": {"lead": "harp", "label": "海棠映日（竖琴主奏）"},
    "piano": {"lead": "piano", "label": "晴光拾阶（钢琴主奏）"},
    "violin": {"lead": "violin", "label": "花影流光（小提琴主奏）"},
}
D_MAJOR_PENTATONIC = {2, 4, 6, 9, 11}
LEAD_SHARE_MIN_PERCENT = 40.0
LEAD_SHARE_MAX_PERCENT = 58.0


def collect(path: Path):
    midi = mido.MidiFile(path, charset="utf-8")
    all_events = Counter()
    by_track = defaultdict(Counter)
    programs = defaultdict(list)
    max_tick = 0
    for index, track in enumerate(midi.tracks):
        name = track.name or f"track_{index}"
        tick = 0
        active = defaultdict(list)
        for msg in track:
            tick += msg.time
            max_tick = max(max_tick, tick)
            if msg.type == "program_change":
                programs[name].append(msg.program)
            elif msg.type == "note_on" and msg.velocity > 0:
                active[(msg.channel, msg.note)].append(tick)
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                key = (msg.channel, msg.note)
                if not active[key]:
                    continue
                start = active[key].pop(0)
                duration = tick - start
                if duration <= 0:
                    raise ValueError(f"Non-positive note duration: {path}/{name}/{key}")
                event = (start, key[1], duration)
                all_events[event] += 1
                by_track[name][event] += 1
        dangling = {str(k): v for k, v in active.items() if v}
        if dangling:
            raise ValueError(f"Unreleased MIDI notes in {path}/{name}: {dangling}")
    if not all_events:
        raise ValueError(f"No note events found in {path}")
    expected_ticks = 48 * 4 * midi.ticks_per_beat
    if max_tick != expected_ticks:
        raise ValueError(f"Expected exactly 48 bars ({expected_ticks} ticks), found {max_tick} ticks in {path}")
    unique_programs = {program for values in programs.values() for program in values}
    if len(unique_programs) < 6:
        raise ValueError(f"Expected at least 6 distinct GM instruments, found {len(unique_programs)} in {path}")
    if any(pitch % 12 not in D_MAJOR_PENTATONIC for _, pitch, _ in all_events):
        raise ValueError(f"Out-of-D-major-pentatonic note found in {path}")
    return all_events, dict(by_track), {
        "track_count": len(midi.tracks),
        "note_event_count": sum(all_events.values()),
        "duration_seconds": round(midi.length, 3),
        "tracks": {name: sum(events.values()) for name, events in by_track.items()},
        "programs": dict(programs),
    }


def difference(a: Counter, b: Counter):
    na, nb = sum(a.values()), sum(b.values())
    shared = sum((a & b).values())
    return round(100 * (1 - shared / max(na, nb)), 3), shared, na, nb


def validate(build_dir: Path, minimum: float, maximum: float):
    parsed = {}
    for variant, meta in VARIANTS.items():
        path = build_dir / variant / "fluidr3" / "imperial_garden.mid"
        if not path.is_file():
            raise FileNotFoundError(f"Missing canonical MIDI: {path}")
        all_events, tracks, info = collect(path)
        lead = meta["lead"]
        if not tracks.get(lead):
            raise ValueError(f"Lead track '{lead}' missing or empty in {path}")
        info["lead_track"] = lead
        info["lead_note_event_count"] = sum(tracks[lead].values())
        info["lead_share_percent"] = round(100 * info["lead_note_event_count"] / info["note_event_count"], 2)
        parsed[variant] = (all_events, tracks, info)

    lead_share_failures = []
    for variant, (_, _, info) in parsed.items():
        share = info["lead_share_percent"]
        passed = LEAD_SHARE_MIN_PERCENT <= share <= LEAD_SHARE_MAX_PERCENT
        info["lead_share_pass"] = passed
        if not passed:
            lead_share_failures.append(
                f"{variant}: lead share={share:.2f}% "
                f"(required {LEAD_SHARE_MIN_PERCENT:.1f}%–{LEAD_SHARE_MAX_PERCENT:.1f}%)"
            )

    pairs, failures = [], list(lead_share_failures)
    names = list(VARIANTS)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ea, ta, ia = parsed[a]
            eb, tb, ib = parsed[b]
            total = difference(ea, eb)
            lead = difference(ta[VARIANTS[a]["lead"]], tb[VARIANTS[b]["lead"]])
            row = {
                "a": a, "b": b,
                "total_difference_percent": total[0],
                "total_shared_events": total[1],
                "a_total_notes": total[2], "b_total_notes": total[3],
                "lead_difference_percent": lead[0],
                "lead_shared_events": lead[1],
                "a_lead_notes": lead[2], "b_lead_notes": lead[3],
                "pass": minimum <= total[0] <= maximum and minimum <= lead[0] <= maximum,
            }
            pairs.append(row)
            if not row["pass"]:
                failures.append(f"{a}/{b}: total={total[0]}%, lead={lead[0]}% (required {minimum}%–{maximum}%)")

    result = {
        "minimum_difference_percent": minimum,
        "maximum_difference_percent": maximum,
        "lead_share_bounds_percent": [LEAD_SHARE_MIN_PERCENT, LEAD_SHARE_MAX_PERCENT],
        "event_identity": ["absolute_onset_tick", "pitch", "duration_ticks"],
        "ignored_fields": ["velocity", "program", "track_name", "channel"],
        "variants": {key: parsed[key][2] for key in names},
        "pairwise": pairs,
        "passed": not failures,
        "failures": failures,
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, default=Path("build"))
    parser.add_argument("--min-difference", type=float, default=38.2)
    parser.add_argument("--max-difference", type=float, default=61.8)
    parser.add_argument("--output", type=Path, default=Path("build/arrangement_difference.json"))
    args = parser.parse_args()
    result = validate(args.build_dir, args.min_difference, args.max_difference)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rows = [
        "| 比较 | 总谱差异 | 主奏差异 | 总谱音符数 | 主奏音符数 | 验收 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for item in result["pairwise"]:
        rows.append(
            f"| {item['a']} / {item['b']} | {item['total_difference_percent']:.3f}% "
            f"| {item['lead_difference_percent']:.3f}% "
            f"| {item['a_total_notes']}/{item['b_total_notes']} "
            f"| {item['a_lead_notes']}/{item['b_lead_notes']} "
            f"| {'PASS' if item['pass'] else 'FAIL'} |"
        )
    summary = "## 三套独立编曲的音符差异验收\n\n" + "\n".join(rows)
    track_rows = [
        "| 编曲 | 主奏轨道 | 各轨道音符事件数 | 总计 | 主奏占比 | 比例验收 |",
        "|---|---|---|---:|---:|---|",
    ]
    for variant, meta in VARIANTS.items():
        info = result["variants"][variant]
        per_track = "、".join(f"{name}: {count}" for name, count in info["tracks"].items())
        track_rows.append(
            f"| {variant} | {meta['lead']} | {per_track} | {info['note_event_count']} | {info['lead_share_percent']:.2f}% | {'PASS' if info['lead_share_pass'] else 'FAIL'} |"
        )
    summary += "\n\n## 各声部音符事件数\n\n" + "\n".join(track_rows)
    summary += f"\n\n差异范围：{args.min_difference:.1f}%–{args.max_difference:.1f}%；主奏占比范围：{LEAD_SHARE_MIN_PERCENT:.1f}%–{LEAD_SHARE_MAX_PERCENT:.1f}%。音符事件身份只使用绝对起点、音高和时值，忽略力度、音色、轨道名和 channel。主奏占比是防止独奏化/伴奏过量的结构护栏，不是质量评分。每套作品另须恰好 48 小节、至少 6 种 GM 乐器，并且所有音高属于 D 大调五声音阶（D、E、F#、A、B）。"
    summary += f"\n\n**总体结果：{'PASS' if result['passed'] else 'FAIL'}**。"
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with Path(path).open("a", encoding="utf-8") as f:
            f.write(summary + "\n")
    print(summary)
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
