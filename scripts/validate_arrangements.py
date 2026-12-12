#!/usr/bin/env python3
"""Validate arrangement differences, rhythmic independence, and per-track coverage."""
from __future__ import annotations

import argparse
import json
import math
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

import mido

VARIANTS = {
    "harp": {"lead": "harp", "label": "海棠映日（竖琴主奏）"},
    "piano": {"lead": "piano", "label": "晴光拾阶（钢琴主奏）"},
    "violin": {"lead": "violin", "label": "花影流光（小提琴主奏）"},
}
D_MAJOR_PENTATONIC = {2, 4, 6, 9, 11}
LEAD_SHARE_MIN_PERCENT = 40.0
LEAD_SHARE_MAX_PERCENT = 58.0
LEAD_ONSET_DIFFERENCE_MIN_PERCENT = 35.0


def coverage_threshold_for_rank(rank: int) -> float:
    """Strict per-track threshold, based on the instrument's MIDI track order."""
    if rank <= 3:
        return 95.0
    if rank <= 6:
        return 80.0
    return 60.0


def quarter_note_coverage(
    intervals: Iterable[tuple[int, int]],
    ppq: int,
    total_ticks: int,
) -> dict[str, Any]:
    """Count quarter-note bins touched by note sounding intervals.

    The denominator is inferred from the actual MIDI timeline and PPQ. A note
    crossing a quarter-note boundary covers both bins; a gap with no active
    note is a rest and contributes nothing to the numerator.
    """
    if ppq <= 0:
        raise ValueError(f"PPQ must be positive, got {ppq}")
    if total_ticks <= 0:
        raise ValueError(f"MIDI timeline must be positive, got {total_ticks} ticks")
    total_groups = math.ceil(total_ticks / ppq)
    covered: set[int] = set()
    for start, end in intervals:
        if end <= start:
            raise ValueError(f"Non-positive note interval: start={start}, end={end}")
        first = max(0, start // ppq)
        last = min(total_groups - 1, (end - 1) // ppq)
        if last >= first:
            covered.update(range(first, last + 1))
    count = len(covered)
    percent = 100.0 * count / total_groups
    return {
        "covered_quarter_notes": count,
        "total_quarter_notes": total_groups,
        "coverage_percent": round(percent, 2),
    }


def collect(path: Path):
    midi = mido.MidiFile(path, charset="utf-8")
    all_events: Counter = Counter()
    by_track: dict[str, Counter] = defaultdict(Counter)
    track_onsets: dict[str, Counter] = defaultdict(Counter)
    track_bar_counts: dict[str, Counter] = defaultdict(Counter)
    track_intervals: dict[str, list[tuple[int, int]]] = defaultdict(list)
    programs: dict[str, list[int]] = defaultdict(list)
    note_track_order: list[str] = []
    max_tick = 0

    for index, track in enumerate(midi.tracks):
        name = track.name or f"track_{index}"
        tick = 0
        active: dict[tuple[int, int], list[int]] = defaultdict(list)
        has_notes = False
        for msg in track:
            tick += msg.time
            max_tick = max(max_tick, tick)
            if msg.type == "program_change":
                programs[name].append(msg.program)
            elif msg.type == "note_on" and msg.velocity > 0:
                if not has_notes and name.lower() != "master":
                    note_track_order.append(name)
                    has_notes = True
                active[(msg.channel, msg.note)].append(tick)
                track_onsets[name][tick] += 1
                track_bar_counts[name][tick // (4 * midi.ticks_per_beat) + 1] += 1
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
                track_intervals[name].append((start, tick))
        dangling = {str(key): values for key, values in active.items() if values}
        if dangling:
            raise ValueError(f"Unreleased MIDI notes in {path}/{name}: {dangling}")

    if not all_events:
        raise ValueError(f"No note events found in {path}")

    # The project remains a 48-bar 4/4 work, but the coverage denominator is
    # calculated from the actual file length rather than a hard-coded 192.
    expected_ticks = 48 * 4 * midi.ticks_per_beat
    if max_tick != expected_ticks:
        raise ValueError(
            f"Expected exactly 48 bars ({expected_ticks} ticks), found {max_tick} ticks in {path}"
        )

    unique_programs = {program for values in programs.values() for program in values}
    if len(unique_programs) < 6:
        raise ValueError(f"Expected at least 6 distinct GM instruments, found {len(unique_programs)} in {path}")
    if any(pitch % 12 not in D_MAJOR_PENTATONIC for _, pitch, _ in all_events):
        raise ValueError(f"Out-of-D-major-pentatonic note found in {path}")

    total_quarter_groups = math.ceil(max_tick / midi.ticks_per_beat)
    per_track_coverage: dict[str, dict[str, Any]] = {}
    coverage_failures: list[str] = []
    for rank, name in enumerate(note_track_order, start=1):
        threshold = coverage_threshold_for_rank(rank)
        metrics = quarter_note_coverage(track_intervals[name], midi.ticks_per_beat, max_tick)
        passed = metrics["coverage_percent"] > threshold
        per_track_coverage[name] = {
            "rank": rank,
            **metrics,
            "required_strictly_greater_than_percent": threshold,
            "passed": passed,
        }
        if not passed:
            coverage_failures.append(
                f"{name} (rank {rank}) coverage={metrics['coverage_percent']:.2f}% "
                f"must be >{threshold:.1f}%"
            )

    time_signature = (4, 4)
    for track in midi.tracks:
        for msg in track:
            if msg.type == "time_signature":
                time_signature = (msg.numerator, msg.denominator)
                break
        else:
            continue
        break
    bar_ticks = midi.ticks_per_beat * 4 * time_signature[0] / time_signature[1]
    duration_bars = max_tick / bar_ticks if bar_ticks else 0.0

    return all_events, dict(by_track), dict(track_onsets), dict(track_bar_counts), {
        "track_count": len(midi.tracks),
        "instrument_track_count": len(note_track_order),
        "note_event_count": sum(all_events.values()),
        "duration_seconds": round(midi.length, 3),
        "duration_bars": round(duration_bars, 3),
        "ppq": midi.ticks_per_beat,
        "timeline_ticks": max_tick,
        "quarter_note_groups": total_quarter_groups,
        "tracks": {name: sum(events.values()) for name, events in by_track.items()},
        "programs": dict(programs),
        "track_order": note_track_order,
        "track_coverage": per_track_coverage,
        "coverage_pass": not coverage_failures,
        "coverage_failures": coverage_failures,
    }


def difference(a: Counter, b: Counter):
    na, nb = sum(a.values()), sum(b.values())
    shared = sum((a & b).values())
    return round(100 * (1 - shared / max(na, nb)), 3), shared, na, nb


def validate(build_dir: Path, minimum: float, maximum: float, onset_minimum: float = LEAD_ONSET_DIFFERENCE_MIN_PERCENT):
    parsed = {}
    for variant, meta in VARIANTS.items():
        path = build_dir / variant / "fluidr3" / "imperial_garden.mid"
        if not path.is_file():
            raise FileNotFoundError(f"Missing canonical MIDI: {path}")
        all_events, tracks, onsets, bars, info = collect(path)
        lead = meta["lead"]
        if not tracks.get(lead):
            raise ValueError(f"Lead track '{lead}' missing or empty in {path}")
        info["lead_track"] = lead
        info["lead_note_event_count"] = sum(tracks[lead].values())
        info["lead_share_percent"] = round(100 * info["lead_note_event_count"] / info["note_event_count"], 2)
        info["lead_bar_note_counts"] = [bars.get(lead, Counter()).get(i, 0) for i in range(1, 49)]
        info["lead_onset_event_count"] = sum(onsets.get(lead, Counter()).values())
        parsed[variant] = (all_events, tracks, onsets, bars, info)

    lead_share_failures = []
    coverage_failures = []
    for variant, (_, _, _, _, info) in parsed.items():
        share = info["lead_share_percent"]
        share_passed = LEAD_SHARE_MIN_PERCENT <= share <= LEAD_SHARE_MAX_PERCENT
        info["lead_share_pass"] = share_passed
        if not share_passed:
            lead_share_failures.append(
                f"{variant}: lead share={share:.2f}% "
                f"(required {LEAD_SHARE_MIN_PERCENT:.1f}%–{LEAD_SHARE_MAX_PERCENT:.1f}%)"
            )
        for failure in info["coverage_failures"]:
            coverage_failures.append(f"{variant}: {failure}")

    pairs = []
    failures = list(lead_share_failures) + list(coverage_failures)
    names = list(VARIANTS)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ea, ta, oa, _, ia = parsed[a]
            eb, tb, ob, _, ib = parsed[b]
            total = difference(ea, eb)
            lead = difference(ta[VARIANTS[a]["lead"]], tb[VARIANTS[b]["lead"]])
            onset = difference(oa[VARIANTS[a]["lead"]], ob[VARIANTS[b]["lead"]])
            row = {
                "a": a,
                "b": b,
                "total_difference_percent": total[0],
                "total_shared_events": total[1],
                "a_total_notes": total[2],
                "b_total_notes": total[3],
                "lead_difference_percent": lead[0],
                "lead_shared_events": lead[1],
                "a_lead_notes": lead[2],
                "b_lead_notes": lead[3],
                "lead_onset_difference_percent": onset[0],
                "lead_shared_onsets": onset[1],
                "a_lead_onsets": onset[2],
                "b_lead_onsets": onset[3],
                "pass": minimum <= total[0] <= maximum and minimum <= lead[0] <= maximum and onset[0] >= onset_minimum,
            }
            pairs.append(row)
            if not row["pass"]:
                failures.append(
                    f"{a}/{b}: total={total[0]}%, lead={lead[0]}%, lead_onsets={onset[0]}% "
                    f"(minimum onset difference {onset_minimum:.1f}%)"
                )

    result = {
        "minimum_difference_percent": minimum,
        "maximum_difference_percent": maximum,
        "lead_share_bounds_percent": [LEAD_SHARE_MIN_PERCENT, LEAD_SHARE_MAX_PERCENT],
        "lead_onset_difference_minimum_percent": onset_minimum,
        "coverage_method": "quarter-note bins intersected by actual note sounding intervals (note_on to note_off); denominator is inferred from MIDI timeline ticks / PPQ",
        "coverage_thresholds_by_track_rank": {"1-3": 95.0, "4-6": 80.0, "7+": 60.0},
        "event_identity": ["absolute_onset_tick", "pitch", "duration_ticks"],
        "rhythmic_identity": ["absolute_onset_tick"],
        "ignored_fields": ["velocity", "program", "track_name", "channel"],
        "variants": {key: parsed[key][4] for key in names},
        "pairwise": pairs,
        "passed": not failures,
        "failures": failures,
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, default=Path("build"))
    parser.add_argument("--min-difference", type=float, default=38.2)
    parser.add_argument("--max-difference", type=float, default=100.0)
    parser.add_argument("--min-lead-onset-difference", type=float, default=LEAD_ONSET_DIFFERENCE_MIN_PERCENT)
    parser.add_argument("--output", type=Path, default=Path("build/arrangement_difference.json"))
    args = parser.parse_args()
    result = validate(args.build_dir, args.min_difference, args.max_difference, args.min_lead_onset_difference)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rows = [
        "| 比较 | 总谱差异 | 主奏音符差异 | 主奏起点差异 | 验收 |",
        "|---|---:|---:|---:|---|",
    ]
    for item in result["pairwise"]:
        rows.append(
            f"| {item['a']} / {item['b']} | {item['total_difference_percent']:.3f}% "
            f"| {item['lead_difference_percent']:.3f}% | {item['lead_onset_difference_percent']:.3f}% "
            f"| {'PASS' if item['pass'] else 'FAIL'} |"
        )
    summary = "## 三套独立编曲的差异验收\n\n" + "\n".join(rows)
    coverage_rows = [
        "| 编曲 | 轨道顺序 | 音符轨道 | 覆盖四分音符组 | 总组数（动态） | 覆盖率 | 要求 | 验收 |",
        "|---|---:|---|---:|---:|---:|---:|---|",
    ]
    for variant, meta in VARIANTS.items():
        info = result["variants"][variant]
        for track_name in info["track_order"]:
            metric = info["track_coverage"][track_name]
            coverage_rows.append(
                f"| {variant} | {metric['rank']} | {track_name} | {metric['covered_quarter_notes']} "
                f"| {metric['total_quarter_notes']} | {metric['coverage_percent']:.2f}% "
                f"| >{metric['required_strictly_greater_than_percent']:.1f}% "
                f"| {'PASS' if metric['passed'] else 'FAIL'} |"
            )
    summary += "\n\n## 各音轨四分音符覆盖率\n\n" + "\n".join(coverage_rows)
    summary += (
        "\n\n覆盖率按 MIDI 实际音符区间计算：每个音符从 note_on 到 note_off 的发声区间与四分音符时间格相交，即覆盖该格；"
        "无音符的时间格作为休止，不计入覆盖数。总组数由 MIDI 时间轴长度和 PPQ 动态推导，不固定写成 192。"
    )
    track_rows = [
        "| 编曲 | 总音符事件 | 主奏音符 | 主奏占比 | 覆盖验收 |",
        "|---|---:|---:|---:|---|",
    ]
    for variant, meta in VARIANTS.items():
        info = result["variants"][variant]
        track_rows.append(
            f"| {variant} | {info['note_event_count']} | {info['lead_note_event_count']} "
            f"| {info['lead_share_percent']:.2f}% | {'PASS' if info['coverage_pass'] else 'FAIL'} |"
        )
    summary += "\n\n## 音符结构检查\n\n" + "\n".join(track_rows)
    summary += (
        f"\n\n差异下限：{args.min_difference:.1f}%；主奏起点差异下限：{args.min_lead_onset_difference:.1f}%；"
        f"主奏占比范围：{LEAD_SHARE_MIN_PERCENT:.1f}%–{LEAD_SHARE_MAX_PERCENT:.1f}%。"
        "每套作品仍须恰好 48 小节、至少 6 种 GM 乐器、所有音高在 D 大调五声音阶内。"
    )
    summary += f"\n\n**总体结果：{'PASS' if result['passed'] else 'FAIL'}**。"
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as stream:
            stream.write(summary + "\n")
    print(summary)
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
