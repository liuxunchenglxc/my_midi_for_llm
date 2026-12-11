#!/usr/bin/env python3
"""Build MMD -> MIDI -> WAV -> FLAC, reporting failures without failing CI."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get("SOURCE_FILE", str(ROOT / "compositions" / "imperial_garden.mmd"))).expanduser().resolve()
BUILD = Path(os.environ.get("BUILD_DIR", str(ROOT / "build")))
MIDI = BUILD / "imperial_garden.mid"
WAV = BUILD / "imperial_garden.wav"
FLAC = BUILD / "imperial_garden.flac"
REPORT = BUILD / "report.json"
LOG = BUILD / "build.log"
FFT_REPORT = BUILD / "imperial_garden_fft_report.json"
FFT_PLOTS = [
    BUILD / "imperial_garden_fft_2048_hann.png",
    BUILD / "imperial_garden_fft_4096_hann.png",
    BUILD / "imperial_garden_fft_16384_hann.png",
    BUILD / "imperial_garden_chromagram.png",
    BUILD / "imperial_garden_dynamics.png",
]
D_PENTATONIC_PITCH_CLASSES = {2, 4, 6, 9, 11}  # D, E, F#, A, B
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def describe_key_signature(message: Any) -> dict[str, str]:
    """Normalize Mido's key string (for example, 'D' or 'Dm') into key and mode."""
    key = str(message.key)
    return {"key": key, "mode": "minor" if key.endswith("m") else "major"}


class BuildRecorder:
    def __init__(self) -> None:
        self.steps: list[dict[str, Any]] = []
        self.log_lines: list[str] = []

    def step(self, name: str, command: list[str], timeout: int = 300) -> bool:
        self.log_lines.append(f"$ {' '.join(command)}")
        try:
            completed = subprocess.run(
                command,
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if completed.stdout:
                self.log_lines.append(completed.stdout.rstrip())
            if completed.stderr:
                self.log_lines.append(completed.stderr.rstrip())
            self.steps.append({"name": name, "status": "success"})
            return True
        except Exception as exc:  # noqa: BLE001 - CI must record and continue.
            stdout = getattr(exc, "stdout", None)
            stderr = getattr(exc, "stderr", None)
            details = f"{type(exc).__name__}: {exc}"
            if stdout:
                details += f"\nstdout:\n{stdout}"
            if stderr:
                details += f"\nstderr:\n{stderr}"
            self.log_lines.append(f"[FAILED] {name}\n{details}")
            self.steps.append({"name": name, "status": "failed", "error": details})
            return False

    def note(self, name: str, status: str, details: str | None = None) -> None:
        entry: dict[str, Any] = {"name": name, "status": status}
        if details:
            entry["details"] = details
        self.steps.append(entry)
        self.log_lines.append(f"[{status.upper()}] {name}: {details or ''}")


def find_soundfont() -> Path | None:
    configured = os.environ.get("SOUNDFONT", "").strip()
    if configured:
        candidate = Path(configured).expanduser()
        # An explicitly requested SoundFont must never silently fall back to a
        # different library; parallel renders must be reproducible and distinct.
        return candidate if candidate.is_file() else None

    candidates = [
        Path("/usr/share/sounds/sf2/FluidR3_GM.sf2"),
        Path("/usr/share/sounds/sf2/TimGM6mb.sf2"),
        Path("/usr/share/soundfonts/default-GM.sf2"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def inspect_midi(path: Path) -> dict[str, Any]:
    import mido

    midi = mido.MidiFile(path, charset="utf-8")
    note_on_count = 0
    programs: list[dict[str, int]] = []
    track_info: list[dict[str, Any]] = []
    melody_violations: list[dict[str, Any]] = []
    melody_tracks_checked: list[str] = []
    arrangement_violations: list[dict[str, Any]] = []
    arrangement_tracks_checked: list[str] = []
    key_signatures: list[dict[str, str]] = []
    configured_lead_track = os.environ.get("EXPERIMENT_LEAD_TRACK", "").strip().lower()

    for index, track in enumerate(midi.tracks):
        track_notes = 0
        track_name = track.name or f"track_{index}"
        is_featured_melody = (track_name.lower() == configured_lead_track) if configured_lead_track else (track_name.lower() in {"cello", "violin"})
        has_pitched_notes = False
        if is_featured_melody:
            melody_tracks_checked.append(track_name)

        for message in track:
            if message.type == "note_on" and message.velocity > 0:
                note_on_count += 1
                track_notes += 1
                has_pitched_notes = True
                if message.note % 12 not in D_PENTATONIC_PITCH_CLASSES and track_name.lower() != "master":
                    violation = {
                        "track": track_name,
                        "midi_note": message.note,
                        "pitch": f"{NOTE_NAMES[message.note % 12]}{message.note // 12 - 1}",
                    }
                    arrangement_violations.append(violation)
                    if is_featured_melody:
                        melody_violations.append(violation)
            elif message.type == "key_signature":
                key_signatures.append({"track": track_name, **describe_key_signature(message)})
            elif message.type == "program_change":
                programs.append(
                    {"track": index, "channel": message.channel + 1, "program": message.program}
                )

        if has_pitched_notes and track_name.lower() != "master":
            arrangement_tracks_checked.append(track_name)
        track_info.append(
            {"index": index, "name": track_name, "events": len(track), "notes": track_notes}
        )

    scale_validation = {
        "scale": "D major pentatonic",
        "pitch_classes": ["D", "E", "F#", "A", "B"],
        "checked_tracks": melody_tracks_checked,
        "out_of_scale_notes": melody_violations,
        "valid": bool(melody_tracks_checked) and not melody_violations,
    }
    arrangement_scale_validation = {
        "scale": "D major pentatonic (all pitched tracks)",
        "pitch_classes": ["D", "E", "F#", "A", "B"],
        "checked_tracks": arrangement_tracks_checked,
        "out_of_scale_notes": arrangement_violations,
        "valid": bool(arrangement_tracks_checked) and not arrangement_violations,
    }
    return {
        "format": midi.type,
        "ticks_per_beat": midi.ticks_per_beat,
        "tracks": track_info,
        "track_count": len(midi.tracks),
        "note_on_count": note_on_count,
        "duration_seconds": round(midi.length, 3),
        "program_changes": programs,
        "key_signatures": key_signatures,
        "key_signature_validation": {
            "expected": "D major",
            "found": key_signatures,
            "valid": bool(key_signatures) and all(item["key"] == "D" and item["mode"] == "major" for item in key_signatures),
        },
        "melody_scale_validation": scale_validation,
        "arrangement_scale_validation": arrangement_scale_validation,
    }


def measure_ebu_r128(ffmpeg: str, audio_path: Path) -> tuple[float, float]:
    """Return integrated loudness (LUFS) and true peak (dBFS)."""
    result = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostats",
            "-i",
            str(audio_path),
            "-filter_complex",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        timeout=180,
    )
    if result.returncode != 0:
        raise RuntimeError(f"EBU R128 analysis failed for {audio_path}: {result.stderr[-1200:]}")

    integrated_match = re.findall(r"\bI:\s*(-?\d+(?:\.\d+)?)\s+LUFS", result.stderr)
    peak_match = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s+dBFS", result.stderr)
    if not integrated_match or not peak_match:
        raise ValueError(f"Could not read EBU R128 metrics for {audio_path}")
    return float(integrated_match[-1]), float(peak_match[-1])


def write_summary(report: dict[str, Any]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    variant_id = os.environ.get("EXPERIMENT_VARIANT", "baseline")
    variant_labels = {
        "harp": "Harp（竖琴主导）",
        "piano": "Piano（钢琴主导）",
        "violin": "Violin（小提琴主导）",
        "baseline": "Baseline",
    }
    variant_label = variant_labels.get(variant_id, variant_id)
    soundfont_id = os.environ.get("EXPERIMENT_SOUNDFONT_ID", "unknown")
    soundfont_label = os.environ.get("EXPERIMENT_SOUNDFONT_LABEL", os.environ.get("SOUNDFONT_NAME", "unknown"))
    lines = [
        f"## 构建检查 · {variant_label} / {soundfont_label}",
        "",
        f"- **编曲版本：** {variant_label}（{variant_id}）",
        f"- **音色库：** {soundfont_label}（{soundfont_id}）",
        f"- **状态：** **{report['status']}**",
        f"- **源 MMD：** {SOURCE.relative_to(ROOT)}",
    ]
    midi_info = report.get("midi")
    if midi_info:
        lines.extend(
            [
                f"- MIDI：{midi_info['track_count']} 轨，{midi_info['note_on_count']} 个音符事件",
                f"- MIDI 时长：{midi_info['duration_seconds']} 秒",
            ]
        )
    audio_info = report.get("audio")
    if audio_info:
        lines.extend(
            [
                f"- FLAC：{audio_info.get('duration_seconds', 'unknown')} 秒",
                f"- 采样率：{audio_info.get('sample_rate', 'unknown')} Hz",
                f"- 声道：{audio_info.get('channels', 'unknown')}",
                f"- 文件大小：{audio_info.get('size_bytes', 'unknown')} bytes",
            ]
        )
    spectral = report.get("spectral_analysis")
    if spectral:
        lines.extend(
            [
                "",
                "### FFT 频谱图",
                "",
                "- " + ", ".join(item["file"] for item in spectral.get("spectrograms", [])),
                "- " + ", ".join(spectral.get("plots", [])),
                "- " + FFT_REPORT.name,
            ]
        )
    lines.extend(["", "### 阶段记录", ""])
    for step in report["steps"]:
        lines.append(f"- **{step['status']}** — {step['name']}")
        error = step.get("error") or step.get("details")
        if error:
            lines.append(f"  - {str(error).splitlines()[0]}")
    lines.extend(["", "构建脚本已捕获异常；完整日志和 report.json 随 Artifact 上传。", ""])
    with Path(summary_path).open("a", encoding="utf-8") as stream:
        stream.write("\n".join(lines))


def main() -> int:
    BUILD.mkdir(parents=True, exist_ok=True)
    recorder = BuildRecorder()
    report: dict[str, Any] = {
        "composition": "御苑闲庭",
        "experiment": {
            "variant": os.environ.get("EXPERIMENT_VARIANT", "baseline"),
            "soundfont_id": os.environ.get("EXPERIMENT_SOUNDFONT_ID", "unknown"),
            "soundfont_label": os.environ.get("EXPERIMENT_SOUNDFONT_LABEL", os.environ.get("SOUNDFONT_NAME", "unknown")),
            "lead_track": os.environ.get("EXPERIMENT_LEAD_TRACK", "").strip() or None,
        },
        "source": str(SOURCE.relative_to(ROOT)),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "partial_failure",
        "steps": recorder.steps,
    }

    compile_ok = False
    try:
        # Never let an output from an earlier run masquerade as this run's result.
        for generated in (MIDI, WAV, FLAC, FFT_REPORT, *FFT_PLOTS):
            generated.unlink(missing_ok=True)

        if not SOURCE.is_file():
            recorder.note("source", "failed", f"Missing source file: {SOURCE}")
        else:
            report["source_sha256"] = sha256(SOURCE)
            mmdc = shutil.which("mmdc")
            if not mmdc:
                recorder.note("MMD validation", "failed", "mmdc executable not found")
                recorder.note("MMD compilation", "skipped", "Compiler unavailable")
            else:
                validated = recorder.step("MMD validation", [mmdc, "validate", str(SOURCE)])
                if validated:
                    midi_input = os.environ.get("MIDI_INPUT", "").strip()
                    if midi_input:
                        input_path = Path(midi_input).expanduser()
                        if not input_path.is_file():
                            compiled = False
                            recorder.note(
                                "MMD compilation", "failed",
                                f"Canonical MIDI input does not exist: {input_path}",
                            )
                        else:
                            shutil.copy2(input_path, MIDI)
                            compiled = True
                            recorder.note(
                                "MMD compilation", "success",
                                f"Reused canonical MIDI from {input_path}",
                            )
                    else:
                        compiled = recorder.step(
                            "MMD compilation",
                            [
                                sys.executable,
                                str(ROOT / "scripts" / "mmd_compiler.py"),
                                str(SOURCE),
                                str(MIDI),
                            ],
                        )
                else:
                    compiled = False
                    recorder.note("MMD compilation", "skipped", "Source validation failed")

                if compiled and MIDI.is_file():
                    try:
                        report["midi"] = inspect_midi(MIDI)
                        report["midi_sha256"] = sha256(MIDI)
                        if report["midi"]["track_count"] < 4:
                            raise ValueError(
                                f"Expected a multi-track arrangement, found {report['midi']['track_count']} tracks"
                            )
                        if report["midi"]["note_on_count"] < 100:
                            raise ValueError(
                                f"Expected a complete composition, found only {report['midi']['note_on_count']} notes"
                            )
                        if report["midi"]["duration_seconds"] < 60:
                            raise ValueError(
                                f"Composition is unexpectedly short: {report['midi']['duration_seconds']} seconds"
                            )
                        key_check = report["midi"]["key_signature_validation"]
                        if not key_check["valid"]:
                            raise ValueError(f"MIDI must declare D major key signature; found {key_check['found']}")
                        recorder.note("D major key signature verification", "success", "D major key signature verified")
                        scale_check = report["midi"]["melody_scale_validation"]
                        if not scale_check["valid"]:
                            raise ValueError(
                                f"Featured melody must use D pentatonic only; found {scale_check['out_of_scale_notes'][:12]}"
                            )
                        arrangement_check = report["midi"]["arrangement_scale_validation"]
                        if not arrangement_check["valid"]:
                            raise ValueError(
                                f"Every pitched track must use D pentatonic only; found {arrangement_check['out_of_scale_notes'][:12]}"
                            )
                        recorder.note(
                            "Pentatonic melody verification",
                            "success",
                            f"D-E-F#-A-B verified in {', '.join(scale_check['checked_tracks'])}",
                        )
                        recorder.note(
                            "D pentatonic arrangement verification",
                            "success",
                            f"All note events verified in {', '.join(arrangement_check['checked_tracks'])}",
                        )
                        recorder.note(
                            "MIDI inspection",
                            "success",
                            f"{report['midi']['track_count']} tracks / {report['midi']['note_on_count']} notes / {report['midi']['duration_seconds']} seconds",
                        )
                        compile_ok = True
                    except Exception as exc:  # noqa: BLE001 - Preserve diagnostics.
                        recorder.note("MIDI inspection", "failed", f"{type(exc).__name__}: {exc}")
                else:
                    recorder.note("MIDI inspection", "failed", "Compiler did not create MIDI")

        if compile_ok:
            fluidsynth = shutil.which("fluidsynth")
            ffmpeg = shutil.which("ffmpeg")
            soundfont = find_soundfont()
            render_ok = False
            if not fluidsynth:
                recorder.note("FluidSynth rendering", "failed", "fluidsynth executable not found")
            elif not soundfont:
                recorder.note("FluidSynth rendering", "failed", "General MIDI SoundFont not found")
            else:
                rendered = recorder.step(
                    "FluidSynth rendering",
                    [
                        fluidsynth, "-ni", "-g", "0.90", "-r", "48000", "-O", "float", "-F",
                        str(WAV), str(soundfont), str(MIDI),
                    ],
                    timeout=600,
                )
                if rendered and WAV.is_file() and WAV.stat().st_size > 44:
                    report["soundfont"] = str(soundfont)
                    report["soundfont_name"] = os.environ.get("SOUNDFONT_NAME", soundfont.stem)
                    report["soundfont_sha256"] = sha256(soundfont)
                    render_ok = True
                else:
                    recorder.note("WAV verification", "failed", "FluidSynth did not create a valid WAV")

            if render_ok:
                if not ffmpeg:
                    recorder.note("FLAC encoding", "failed", "ffmpeg executable not found")
                else:
                    input_lufs, input_true_peak = measure_ebu_r128(ffmpeg, WAV)
                    target_lufs = -20.0
                    target_true_peak = -1.0

                    # FluidSynth renders 32-bit float WAV. Keep all gain processing in float;
                    # quantize exactly once, at the final 16-bit FLAC boundary.
                    # A modest FluidSynth gain increase gives the renderer healthier
                    # operating level without changing MIDI velocity layers or dynamics.
                    # Use constant gain rather than dynamic compression so the
                    # performance's natural dynamics remain intact.
                    requested_gain_db = target_lufs - input_lufs
                    peak_limited_gain_db = target_true_peak - input_true_peak
                    applied_gain_db = min(requested_gain_db, peak_limited_gain_db)
                    report["normalization"] = {
                        "method": "constant_gain",
                        "target_integrated_lufs": target_lufs,
                        "target_true_peak_dbfs": target_true_peak,
                        "input_integrated_lufs": round(input_lufs, 2),
                        "input_true_peak_dbfs": round(input_true_peak, 2),
                        "applied_gain_db": round(applied_gain_db, 3),
                    }
                    recorder.note(
                        "Loudness pre-analysis",
                        "success",
                        f"{input_lufs:.1f} LUFS / {input_true_peak:.1f} dBFS true peak; applying {applied_gain_db:+.2f} dB constant gain",
                    )

                    encoded = recorder.step(
                        "FLAC encoding",
                        [
                            ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(WAV),
                            "-af",
                            (
                                f"volume={applied_gain_db:.3f}dB:precision=float,"
                                "aresample=48000:osf=s16:dither_method=triangular"
                            ),
                            "-ar", "48000", "-sample_fmt", "s16",
                            "-c:a", "flac", "-compression_level", "8",
                            "-metadata", "title=御苑闲庭",
                            "-metadata", "artist=GPT Music Lab",
                            "-metadata", "album=GPT Music Lab · 御苑闲庭",
                            "-metadata", "date=" + str(datetime.now(timezone.utc).year),
                            "-metadata", "genre=Instrumental",
                            "-metadata", "copyright=Copyright (c) 2026 GPT Music Lab",
                            "-metadata", "license=https://creativecommons.org/licenses/by-nc-sa/4.0/",
                            "-metadata", "comment=" + f"48-bar D-pentatonic arrangement rendered from MMD using {os.environ.get('SOUNDFONT_NAME', soundfont.stem)}.",
                            "-metadata", "track=1/1",
                            str(FLAC),
                        ],
                        timeout=600,
                    )
                    if encoded and FLAC.is_file() and FLAC.stat().st_size > 1000:
                        probe = shutil.which("ffprobe")
                        if not probe:
                            raise RuntimeError("ffprobe executable not found")
                        result = subprocess.run(
                            [
                                probe, "-v", "error", "-show_entries", "format=duration,size:format_tags=title,artist,album,date,genre,comment,track,copyright,license",
                                "-show_entries", "stream=codec_name,sample_rate,channels",
                                "-of", "json", str(FLAC),
                            ],
                            check=True, capture_output=True, text=True, timeout=60,
                        )
                        metadata = json.loads(result.stdout)
                        stream_info = metadata.get("streams", [{}])[0]
                        format_info = metadata.get("format", {})
                        report["audio"] = {
                            "codec": stream_info.get("codec_name"),
                            "sample_rate": int(stream_info["sample_rate"])
                            if stream_info.get("sample_rate") else None,
                            "channels": stream_info.get("channels"),
                            "duration_seconds": round(float(format_info["duration"]), 3)
                            if format_info.get("duration") else None,
                            "size_bytes": int(format_info.get("size", FLAC.stat().st_size)),
                        }
                        tags = {
                            str(key).lower(): str(value)
                            for key, value in format_info.get("tags", {}).items()
                        }
                        required_tags = ("title", "artist", "album", "date", "genre", "comment", "track", "copyright", "license")
                        missing_tags = [key for key in required_tags if not tags.get(key)]
                        if missing_tags:
                            raise ValueError(f"FLAC metadata tags missing: {missing_tags}")
                        report["audio"]["tags"] = tags
                        recorder.note(
                            "FLAC metadata verification",
                            "success",
                            "Verified tags: " + ", ".join(required_tags),
                        )
                        if report["audio"]["duration_seconds"] is None or report["audio"]["duration_seconds"] < 60:
                            raise ValueError("Rendered FLAC duration is shorter than one minute")

                        integrated_lufs, true_peak_dbfs = measure_ebu_r128(ffmpeg, FLAC)
                        report["audio"]["integrated_loudness_lufs"] = integrated_lufs
                        report["audio"]["true_peak_dbfs"] = true_peak_dbfs
                        report["normalization"]["output_integrated_lufs"] = integrated_lufs
                        report["normalization"]["output_true_peak_dbfs"] = true_peak_dbfs

                        # Verify constant-gain behavior rather than requiring an
                        # unreachable LUFS target when the true-peak ceiling limits gain.
                        expected_output_lufs = input_lufs + applied_gain_db
                        loudness_delta = abs(integrated_lufs - expected_output_lufs)
                        report["normalization"]["expected_output_integrated_lufs"] = round(expected_output_lufs, 2)
                        report["normalization"]["loudness_target_reachable"] = (
                            requested_gain_db <= peak_limited_gain_db
                        )
                        report["normalization"]["output_vs_expected_lufs_delta"] = round(loudness_delta, 2)
                        if loudness_delta > 0.5:
                            raise ValueError(
                                "Constant-gain loudness verification failed: "
                                f"expected {expected_output_lufs:.1f} LUFS, measured {integrated_lufs:.1f} LUFS"
                            )
                        if true_peak_dbfs > -0.5:
                            raise ValueError(f"True peak exceeds safe ceiling: {true_peak_dbfs} dBFS")

                        recorder.note(
                            "Loudness verification", "success",
                            f"{integrated_lufs:.1f} LUFS integrated / {true_peak_dbfs:.1f} dBFS true peak; "
                            f"{'LUFS target reached' if requested_gain_db <= peak_limited_gain_db else 'gain limited by true-peak ceiling'}; "
                            "constant gain preserves dynamic range",
                        )
                        report["flac_sha256"] = sha256(FLAC)

                        analysis_ok = recorder.step(
                            "FFT spectrogram generation",
                            [
                                sys.executable,
                                str(ROOT / "scripts" / "analyze_audio.py"),
                                str(FLAC),
                                "--output-dir",
                                str(BUILD),
                            ],
                            timeout=600,
                        )
                        if not analysis_ok or not FFT_REPORT.is_file():
                            raise RuntimeError("FFT spectrogram generation failed or its JSON report is missing")
                        spectral_report = json.loads(FFT_REPORT.read_text(encoding="utf-8"))
                        missing_plots = [path.name for path in FFT_PLOTS if not path.is_file()]
                        if missing_plots:
                            raise RuntimeError(f"FFT analysis did not create all expected PNG files: {missing_plots}")
                        report["spectral_analysis"] = spectral_report
                        recorder.note(
                            "FFT image verification",
                            "success",
                            f"{len(FFT_PLOTS)} PNG images and {FFT_REPORT.name} verified",
                        )
                    else:
                        recorder.note("FLAC verification", "failed", "FLAC file missing or unexpectedly small")
        else:
            recorder.note("Audio rendering", "skipped", "MIDI compilation or inspection did not pass")
    except Exception as exc:  # noqa: BLE001 - A top-level guard keeps Actions quiet.
        recorder.note(
            "Unexpected build exception",
            "failed",
            f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=5)}",
        )

    required = {
        "MMD validation",
        "MMD compilation",
        "MIDI inspection",
        "Pentatonic melody verification",
        "D pentatonic arrangement verification",
        "Loudness pre-analysis",
        "FluidSynth rendering",
        "FLAC encoding",
        "FLAC metadata verification",
        "Loudness verification",
        "FFT spectrogram generation",
    }
    successful = {step["name"] for step in recorder.steps if step["status"] == "success"}
    has_failures = any(step["status"] == "failed" for step in recorder.steps)
    report["status"] = (
        "success"
        if required.issubset(successful) and not has_failures and FLAC.is_file()
        else "partial_failure"
    )
    report["steps"] = recorder.steps
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    LOG.write_text("\n\n".join(recorder.log_lines) + "\n", encoding="utf-8")
    write_summary(report)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
