#!/usr/bin/env python3
"""Generate model-readable FFT/STFT plots from a rendered FLAC file."""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

DEFAULT_SAMPLE_RATE = 48_000
FFT_CONFIGS = ((2_048, 512), (4_096, 1_024), (16_384, 4_096))
PLOT_NAMES = [
    f"imperial_garden_fft_{n_fft}_hann.png" for n_fft, _ in FFT_CONFIGS
] + ["imperial_garden_chromagram.png", "imperial_garden_dynamics.png"]
REPORT_NAME = "imperial_garden_fft_report.json"


def probe_audio(path: Path, ffprobe: str) -> dict[str, Any]:
    """Read the source audio stream properties without resampling or downmixing."""
    command = [
        ffprobe, "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=sample_rate,channels,channel_layout",
        "-show_entries", "format=duration", "-of", "json", str(path),
    ]
    completed = subprocess.run(command, check=True, capture_output=True, text=True, timeout=30)
    payload = json.loads(completed.stdout)
    streams = payload.get("streams", [])
    if not streams:
        raise ValueError(f"No audio stream found in {path}")
    stream = streams[0]
    return {
        "sample_rate_hz": int(stream["sample_rate"]),
        "channels": int(stream["channels"]),
        "channel_layout": stream.get("channel_layout"),
        "duration_seconds": float(payload.get("format", {}).get("duration", 0.0)),
    }


def decode_audio(path: Path, ffmpeg: str, sample_rate: int) -> np.ndarray:
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        "-acodec", "pcm_f32le", "-f", "f32le", "pipe:1",
    ]
    completed = subprocess.run(command, check=True, capture_output=True, timeout=300)
    audio = np.frombuffer(completed.stdout, dtype="<f4").astype(np.float32, copy=True)
    if audio.size < sample_rate:
        raise ValueError(f"Decoded audio is unexpectedly short: {audio.size} samples")
    if not np.all(np.isfinite(audio)):
        raise ValueError("Decoded audio contains NaN or infinite samples")
    return audio


def stft_log_magnitude(
    audio: np.ndarray, sample_rate: int, n_fft: int, hop: int, max_columns: int = 5_000
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return log-frequency magnitude (linear amplitude), frequencies and time centers."""
    window = np.hanning(n_fft + 1)[:-1].astype(np.float32)  # periodic Hann
    padded = np.pad(audio, (n_fft // 2, n_fft // 2), mode="reflect")
    frames_view = sliding_window_view(padded, n_fft)[::hop]
    frame_count = frames_view.shape[0]
    frequencies = np.fft.rfftfreq(n_fft, d=1.0 / sample_rate)
    magnitude = np.empty((n_fft // 2 + 1, frame_count), dtype=np.float32)
    window_scale = 2.0 / float(window.sum())

    # Chunk FFTs to keep memory bounded even for the 16,384-point transform.
    batch_frames = max(16, min(128, 2_097_152 // n_fft))
    for first in range(0, frame_count, batch_frames):
        last = min(first + batch_frames, frame_count)
        frames = np.asarray(frames_view[first:last], dtype=np.float32)
        transformed = np.fft.rfft(frames * window[None, :], axis=1)
        magnitude[:, first:last] = (np.abs(transformed) * window_scale).T.astype(np.float32)

    # Average adjacent display columns only; the underlying FFT uses the stated hop.
    group = max(1, math.ceil(frame_count / max_columns))
    if group > 1:
        groups = math.ceil(frame_count / group)
        padded_columns = groups * group - frame_count
        if padded_columns:
            magnitude = np.pad(magnitude, ((0, 0), (0, padded_columns)), mode="edge")
        magnitude = magnitude.reshape(magnitude.shape[0], groups, group).mean(axis=2)
    times = np.arange(magnitude.shape[1], dtype=np.float32) * (hop * group / sample_rate)

    # Interpolate FFT bins to a fixed logarithmic frequency grid for model-readable plots.
    f_min = 30.0
    f_max = min(16_000.0, sample_rate / 2.0)
    log_frequencies = np.geomspace(f_min, f_max, 720)
    right = np.searchsorted(frequencies, log_frequencies, side="right")
    right = np.clip(right, 1, len(frequencies) - 1)
    left = right - 1
    denominator = np.maximum(frequencies[right] - frequencies[left], 1e-12)
    fraction = ((log_frequencies - frequencies[left]) / denominator).astype(np.float32)
    log_magnitude = (
        magnitude[left, :] * (1.0 - fraction[:, None])
        + magnitude[right, :] * fraction[:, None]
    )
    return log_magnitude, log_frequencies, times


def frequency_tick_labels(ax: Any, f_min: float, f_max: float) -> None:
    candidates = [31.25, 62.5, 125, 250, 500, 1_000, 2_000, 4_000, 8_000, 16_000]
    ticks = [value for value in candidates if f_min <= value <= f_max]
    ax.set_yticks(np.log10(ticks))
    ax.set_yticklabels([f"{int(value)}" if value < 1000 else f"{value / 1000:g}k" for value in ticks])


def save_spectrogram(
    magnitude: np.ndarray,
    log_frequencies: np.ndarray,
    times: np.ndarray,
    duration: float,
    n_fft: int,
    hop: int,
    output_path: Path,
    sample_rate: int,
) -> None:
    db = 20.0 * np.log10(np.maximum(magnitude, 1e-7))
    f_min, f_max = float(log_frequencies[0]), float(log_frequencies[-1])
    fig, ax = plt.subplots(figsize=(18, 8), constrained_layout=True)
    image = ax.imshow(
        db,
        origin="lower",
        aspect="auto",
        interpolation="nearest",
        extent=(0.0, duration, np.log10(f_min), np.log10(f_max)),
        cmap="magma",
        vmin=-90.0,
        vmax=0.0,
    )
    frequency_tick_labels(ax, f_min, f_max)
    ax.set_xlim(0.0, duration)
    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("Frequency (Hz, logarithmic)")
    ax.set_title(
        f"Imperial Garden — STFT magnitude | Hann window | N={n_fft:,} | hop={hop:,} | {sample_rate / 1000:g} kHz mono downmix"
    )
    fig.colorbar(image, ax=ax, label="Magnitude (dBFS, approximate single-sided amplitude)")
    fig.savefig(output_path, dpi=150, facecolor="white")
    plt.close(fig)


def save_chromagram(
    magnitude: np.ndarray, log_frequencies: np.ndarray, times: np.ndarray, output_path: Path
) -> None:
    midi_numbers = np.rint(69.0 + 12.0 * np.log2(log_frequencies / 440.0)).astype(int)
    pitch_classes = midi_numbers % 12
    energy = magnitude * magnitude
    chroma = np.vstack([energy[pitch_classes == pc, :].sum(axis=0) for pc in range(12)])
    chroma_db = 10.0 * np.log10(np.maximum(chroma, 1e-12))
    names = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"]
    fig, ax = plt.subplots(figsize=(18, 5), constrained_layout=True)
    image = ax.imshow(
        chroma_db,
        origin="lower",
        aspect="auto",
        interpolation="nearest",
        extent=(float(times[0]), float(times[-1]) if times.size > 1 else 0.0, -0.5, 11.5),
        cmap="viridis",
    )
    ax.set_yticks(range(12))
    ax.set_yticklabels(names)
    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("Pitch class")
    ax.set_title("Imperial Garden — FFT-derived chroma energy (12 pitch classes)")
    fig.colorbar(image, ax=ax, label="Summed spectral energy (dB, relative)")
    fig.savefig(output_path, dpi=150, facecolor="white")
    plt.close(fig)


def save_dynamics(audio: np.ndarray, sample_rate: int, output_path: Path) -> dict[str, float]:
    window = sample_rate
    hop = sample_rate // 10
    starts = np.arange(0, max(1, audio.size - window + 1), hop, dtype=np.int64)
    squared = np.square(audio, dtype=np.float64)
    cumulative = np.concatenate(([0.0], np.cumsum(squared)))
    rms = np.sqrt((cumulative[starts + window] - cumulative[starts]) / window)
    rms_db = 20.0 * np.log10(np.maximum(rms, 1e-9))
    times = (starts + window / 2) / sample_rate
    fig, ax = plt.subplots(figsize=(18, 4.5), constrained_layout=True)
    ax.plot(times, rms_db, linewidth=1.1)
    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("1-second RMS (dBFS)")
    ax.set_title("Imperial Garden — loudness envelope (1 s RMS, 100 ms hop)")
    ax.grid(True, alpha=0.25)
    fig.savefig(output_path, dpi=150, facecolor="white")
    plt.close(fig)
    return {
        "rms_dbfs_min": round(float(np.min(rms_db)), 3),
        "rms_dbfs_median": round(float(np.median(rms_db)), 3),
        "rms_dbfs_max": round(float(np.max(rms_db)), 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path, help="Rendered FLAC input")
    parser.add_argument("--output-dir", type=Path, default=Path("build"))
    parser.add_argument("--sample-rate", type=int, default=DEFAULT_SAMPLE_RATE)
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    parser.add_argument("--ffprobe", default=shutil.which("ffprobe") or "ffprobe")
    args = parser.parse_args()

    if not args.audio.is_file():
        parser.error(f"Input audio does not exist: {args.audio}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    source_audio = probe_audio(args.audio, args.ffprobe)
    audio = decode_audio(args.audio, args.ffmpeg, args.sample_rate)
    duration = audio.size / args.sample_rate

    report: dict[str, Any] = {
        "input_file": args.audio.name,
        "source_audio": source_audio,
        "analysis": {
            "sample_rate_hz": args.sample_rate,
            "channels": 1,
            "channel_handling": "mono downmix",
            "resampled": source_audio["sample_rate_hz"] != args.sample_rate,
            "source_channels_downmixed": source_audio["channels"] > 1,
        },
        # Retain explicit compatibility fields; these describe analysis, not source.
        "sample_rate_hz": args.sample_rate,
        "analysis_sample_rate_hz": args.sample_rate,
        "analysis_channels": "mono downmix",
        "duration_seconds": round(duration, 3),
        "window": "periodic Hann",
        "spectrograms": [],
        "plots": [],
    }
    magnitudes_for_chroma: np.ndarray | None = None
    chroma_frequencies: np.ndarray | None = None
    chroma_times: np.ndarray | None = None

    for n_fft, hop in FFT_CONFIGS:
        magnitude, log_frequencies, times = stft_log_magnitude(
            audio, args.sample_rate, n_fft, hop
        )
        output_name = f"imperial_garden_fft_{n_fft}_hann.png"
        output_path = args.output_dir / output_name
        save_spectrogram(
            magnitude, log_frequencies, times, duration, n_fft, hop, output_path, args.sample_rate
        )
        report["spectrograms"].append(
            {
                "file": output_name,
                "fft_size": n_fft,
                "hop_length": hop,
                "frequency_bin_width_hz": round(args.sample_rate / n_fft, 6),
                "window": "periodic Hann",
                "display_frequency_range_hz": [30, min(16_000, args.sample_rate // 2)],
                "display_time_columns": int(magnitude.shape[1]),
            }
        )
        if n_fft == 4_096:
            magnitudes_for_chroma = magnitude
            chroma_frequencies = log_frequencies
            chroma_times = times

    if magnitudes_for_chroma is None or chroma_frequencies is None or chroma_times is None:
        raise RuntimeError("The 4096-point STFT required for chromagram was not generated")

    chroma_name = "imperial_garden_chromagram.png"
    save_chromagram(
        magnitudes_for_chroma,
        chroma_frequencies,
        chroma_times,
        args.output_dir / chroma_name,
    )
    report["plots"].append(chroma_name)

    dynamics_name = "imperial_garden_dynamics.png"
    report["dynamics"] = save_dynamics(audio, args.sample_rate, args.output_dir / dynamics_name)
    report["plots"].append(dynamics_name)

    missing = [name for name in PLOT_NAMES if not (args.output_dir / name).is_file()]
    if missing:
        raise RuntimeError(f"Expected analysis images were not created: {missing}")

    report_path = args.output_dir / REPORT_NAME
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "success", "report": REPORT_NAME, "images": PLOT_NAMES}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
