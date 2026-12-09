#!/usr/bin/env python3
"""MOSS-Music listening review; supports local CPU and Kaggle CUDA execution."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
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

PROMPT = "You are an evidence-driven listening analyst for MIDI-based music production. Analyse the supplied audio and identify only the most useful, audible, actionable improvements.\n\nIMPORTANT: THIS IS A SYNTHESIZED MIDI RENDER, NOT A LIVE RECORDING.\nThe verified source/render context is appended after these instructions. The audio was produced by rendering MIDI through FluidSynth with a General MIDI SoundFont. The model input is a mono downmix. There is no live pianist, cellist, violinist, microphone, preamplifier, acoustic recording room, or recorded piano pedal performance.\n\nHOW TO USE THE VERIFIED CONTEXT\n- The track inventory, MIDI note counts, GM program assignments, scale validation and section timeline come from the current build report and MMD source. They are authoritative about what was encoded in the MIDI, not about what is perceptually audible.\n- A MIDI track can exist while being too quiet, masked, or timbrally difficult to distinguish. If you cannot clearly hear a listed part, say \"not clearly distinguishable in the rendered mix\" or \"possibly masked\"; never claim that the track is absent from the source.\n- Do not refer to an imaginary \"basic description\", \"track description\", score notes, or prior listening report. Only the verified context below is available.\n- Use the supplied section timeline to anchor approximate timestamps. Do not invent exact timestamps or claim greater precision than the audio supports.\n- Do not repeat tempo, scale, pitch, key, chord or note-count facts as if you inferred them by ear. The build report has already verified the MIDI facts; focus on the rendered sound.\n\nRENDER-AWARE DIAGNOSTIC RULES\n- Evaluate audible balance, masking, register overlap, melodic prominence, phrase shape, texture density, entrances and exits, note length, articulation, velocity/expression balance, GM patch suitability, and the ending.\n- Suggestions must be implementable in this project's MMD/MIDI workflow: small changes to note velocity, CC7/CC11 expression, register, voicing, note density, note duration, event timing, track entrances/exits, or GM program choice.\n- If timing looseness would help, describe a specific, modest MIDI event-timing adjustment. Do not describe a human performer adding rubato.\n- If dynamics need shaping, describe MIDI velocity or controller changes. Do not attribute them to a pianist's touch, bowing, breathing or physical technique.\n- Do not recommend microphone placement, preamps, acoustic treatment, recording-room changes, piano pedals, or live-performance technique. Those are not part of this rendering process.\n- Do not recommend EQ, compression, reverb plugins or mastering changes unless you can tie the proposal to a processing control that is actually available in this repository. A perceived thin or bright timbre may be a GM SoundFont/patch characteristic; label that uncertainty instead of inventing a recording-chain fault.\n- The model receives mono audio. Do not describe left/right position, stereo width, panning, or stereo imaging.\n- Never claim you inspected a waveform, spectrogram, score, or MIDI unless that material is explicitly included in the verified context. Do not claim repeated listening or measurement you did not perform.\n- Separate audible fact, interpretation, and subjective preference. Name an instrument only when its timbre is reasonably identifiable; otherwise describe register, attack, sustain and musical role.\n- Do not force three criticisms. If no reliable change is supported, say so.\n\nOUTPUT LANGUAGE: Simplified Chinese.\n\nOUTPUT FORMAT\n一、整体听感\n用两三句话概括实际听到的主要声音、前景声部、织体和段落变化。\n\n二、声部可辨识度\n逐一检查已列出的 MIDI 声部。每项使用以下一种状态：清晰可辨、可辨但偏弱、与其他声部混杂、未能可靠辨识。给出简短的听觉依据；不要把“未能辨识”写成“源文件不存在”。\n\n三、最值得尝试的 MMD 修改\n最多三项，按预期听感收益排序。每项必须写：\n- 位置：优先使用已提供的段落名和近似 mm:ss 时间范围。\n- 可复听现象：描述音频中实际出现的声音。\n- 判断：说明可能属于声部平衡、遮蔽、音区、音色、节奏、织体、段落衔接或尾声问题。\n- 最小改动：指出要调整的 MIDI 声部及方向；优先给相对变化，不要凭空编造音符或控制器的当前数值。\n- 预期作用：说明怎样改善可辨识度、层次或段落推进。\n- 置信度：高 / 中 / 低，并说明不确定性。\n\n四、值得保留的部分\n最多指出两项，必须对应清楚的听觉证据。\n\n五、无法可靠判断的内容\n列出单声道输入、GM 音色相似性、混音遮蔽或其他输入限制导致的判断边界。\n\n最终一致性检查：\n- 不要在整体听感中说结尾自然淡出，又在修改建议中无证据地说结尾硬切。\n- 不要把音色库合成音误写成真实钢琴录音。\n- 不要把 MIDI 中存在但听不清的声部说成不存在。\n- 每条修改建议都必须对应前面描述的听觉现象；没有证据就不提出。"

GM_PROGRAM_NAMES = {
    0: "Acoustic Grand Piano",
    4: "Electric Piano 1",
    40: "Violin",
    42: "Cello",
    48: "String Ensemble 1",
    89: "Warm Pad",
}


def format_review_time(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    minutes, remainder = divmod(total, 60)
    return f"{minutes:02d}:{remainder:02d}"


def build_verified_composition_context(audio_duration_seconds: float | None) -> tuple[dict[str, Any], str]:
    """Build model context only from this run's generated report and MMD source."""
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
        else:
            prompt_lines.append(
                f"- MIDI note-event duration: {float(midi_duration):.2f} seconds."
            )

    program_by_track: dict[int, int] = {}
    for item in midi.get("program_changes", []) or []:
        try:
            program_by_track[int(item["track"])] = int(item["program"])
        except (KeyError, TypeError, ValueError):
            continue

    for track in midi.get("tracks", []) or []:
        try:
            note_count = int(track.get("notes", 0))
            track_index = int(track.get("index", -1))
        except (TypeError, ValueError):
            continue
        name = str(track.get("name", "")).strip()
        if not name or note_count <= 0 or name.lower() == "master":
            continue
        program = program_by_track.get(track_index)
        item = {
            "index": track_index,
            "name": name,
            "note_count": note_count,
            "gm_program_zero_based": program,
            "gm_patch": GM_PROGRAM_NAMES.get(program, "unknown") if program is not None else None,
        }
        context["tracks"].append(item)

    if context["tracks"]:
        prompt_lines.append(
            "- Active MIDI tracks below are verified source parts, not a claim that every part is audible:"
        )
        for track in context["tracks"]:
            patch = track["gm_patch"] or "patch not listed"
            program = (
                f", GM program {track['gm_program_zero_based']}"
                if track["gm_program_zero_based"] is not None else ""
            )
            prompt_lines.append(
                f"  • {track['name']}: {track['note_count']} note events; {patch}{program}."
            )
    else:
        prompt_lines.append("- The build report did not expose a reliable active-track inventory.")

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
            + "). This is source metadata, not an instruction to guess pitches by ear."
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

    if source_text:
        tempo_match = re.search(
            r"(?m)^tempo:\s*([0-9]+(?:\.[0-9]+)?)\s*$", source_text
        )
        ppq_match = re.search(r"(?m)^ppq:\s*(\d+)\s*$", source_text)
        signature_match = re.search(
            r"(?m)^time_signature:\s*\[\s*(\d+)\s*,\s*(\d+)\s*\]\s*$",
            source_text,
        )
        tempo = float(tempo_match.group(1)) if tempo_match else 0.0
        ppq = int(ppq_match.group(1)) if ppq_match else 480
        beats_per_bar = int(signature_match.group(1)) if signature_match else 4

        master_match = re.search(
            r"(?ms)^@track\s+master\b(.*?)(?=^@track\b|\Z)", source_text
        )
        markers: list[dict[str, Any]] = []
        if master_match and tempo > 0 and ppq > 0:
            current_position: tuple[int, int, int] | None = None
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
                        ((bar - 1) * beats_per_bar)
                        + (beat - 1)
                        + (tick / ppq)
                    ) * 60.0 / tempo
                    markers.append({
                        "label": marker_match.group(1),
                        "bar": bar,
                        "start_seconds": start_seconds,
                    })

            markers.sort(key=lambda item: item["start_seconds"])
            for index, marker in enumerate(markers):
                if index + 1 < len(markers):
                    end_seconds = markers[index + 1]["start_seconds"]
                else:
                    end_seconds = float(midi_duration or marker["start_seconds"])
                section = {
                    "label": marker["label"],
                    "bar": marker["bar"],
                    "start_seconds": round(marker["start_seconds"], 3),
                    "end_seconds": round(max(marker["start_seconds"], end_seconds), 3),
                    "time_range": (
                        format_review_time(marker["start_seconds"])
                        + "–"
                        + format_review_time(max(marker["start_seconds"], end_seconds))
                    ),
                }
                context["sections"].append(section)

    if context["sections"]:
        prompt_lines.append("- MMD section timeline (approximate; use it to anchor locations):")
        for section in context["sections"]:
            prompt_lines.append(
                f"  • {section['time_range']} {section['label']} "
                f"(starts at bar {section['bar']})."
            )
    else:
        prompt_lines.append("- No reliable MMD section timeline was available for this run.")

    prompt_lines.extend([
        "- Treat track inventory as a list of encoded parts, not proof of audibility.",
        "- If a source part is hard to hear, describe it as weak, masked or not clearly distinguishable; do not call it absent.",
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
            "review_profile": "evidence-first listening diagnosis",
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
            review["runtime"]["review_profile"] = "MIDI-render-aware evidence-first diagnosis v2"
            review["runtime"]["prompt_version"] = 2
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
                    "--max-tokens", "1024",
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
            review["result_file"] = "music_review.md"
            review["inference"] = {
                "max_seconds": max_seconds,
                "max_tokens": 1024,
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
