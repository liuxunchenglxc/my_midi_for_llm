#!/usr/bin/env python3
"""MOSS-Music listening review; supports local CPU and Kaggle CUDA execution."""
from __future__ import annotations

import hashlib
import json
import math
import os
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

PROMPT = """You are an experienced music-production listening analyst. Your job is to listen to the supplied audio and identify the most useful, evidence-based improvements for the arrangement, instrumentation, timbre, performance feel, and mix.

This is a diagnostic listening task, not a promotional review or a music-appreciation essay. Do not try to make the track sound better in words. Prioritize accurate observations and actionable findings over compliments.

EVIDENCE AND SCOPE
- Base every claim only on audible evidence in the supplied audio. Do not infer facts from the filename, title, track description, presumed composer intent, or outside information.
- The supplied audio is MONO. Do not describe left/right placement, stereo width, panning, or instruments positioned on either side of the soundstage.
- Identify sound sources conservatively. Name an instrument only when its timbre is reasonably clear. Otherwise describe the audible register, timbre, attack, sustain, and musical role, and explicitly mark the source as uncertain.
- Do not guess exact BPM, key, scale, chord names, pitches, time signature, playing technique, room type, recording venue, or production equipment. These require separate verification.
- Do not claim that a passage uses or avoids a particular scale. Describe only the audible melodic character.
- Separate (a) what you can clearly hear, (b) your interpretation of why it may be a problem, and (c) subjective taste. Do not present a preference as an objective defect.
- Never invent timestamps. Use approximate mm:ss locations only when you can confidently locate the event in the full recording. Otherwise say that the location is uncertain.

LISTENING PRIORITIES
1. Melody and phrasing: Is the foreground idea easy to follow? Does it have a recognizable contour or motif? Do phrases breathe and resolve naturally? Does the melodic material develop, repeat meaningfully, or become monotonous?
2. Arrangement and voice interaction: Is the lead masked by accompaniment? Do layers compete in the same register? Are there unnecessary overlaps, excessive density, weak bass support, or passages where an important voice disappears?
3. Timbre and articulation: Do sounds feel natural and distinct? Are attacks too sharp, notes too short or too sustained, transitions awkward, or tones harsh, hollow, synthetic, or muddy? Describe the audible evidence rather than guessing the instrument.
4. Dynamics and form: Does the music change enough over time? Are entrances, exits, transitions, build-ups, returns, and the ending convincing? Does the texture become static or unexpectedly crowded?
5. Audio defects: Listen for clipping, distortion, clicks, noise, abrupt cuts, truncated decays, unintended silence, or other clearly audible rendering faults.

OUTPUT LANGUAGE
Write the final report in Simplified Chinese. The instructions are in English, but the report must be natural, precise Chinese.

OUTPUT FORMAT
一、整体听感
用两三句话概括实际听到的主要声音、织体和变化。避免空泛的风格标签。

二、最值得修改的问题
最多列出三个，按对听感的影响从高到低排序。每项必须包含：
- 时间位置：尽可能给出约 mm:ss–mm:ss；无法确认时写“位置不确定”。
- 听到的现象：描述可复听的声音事实，而不是先下结论。
- 问题判断：说明它可能属于旋律、编曲、声部平衡、音色、动态或渲染问题；不确定时明确标注。
- 听感影响：说明它怎样影响旋律辨识度、层次、连贯性、空间感或情绪推进。
- 修改建议：给出幅度尽可能小、可直接尝试的调整方向；不要假定你知道原始 MIDI 或工程设置。
- 置信度：高 / 中 / 低，并说明不确定性的来源。

三、值得保留的部分
最多指出一项真正有辨识度的优点，并给出对应的听觉依据和大致位置。

四、无法可靠判断的内容
列出因单声道输入、音源相似、音质或其他限制而无法确认的事项。不要把“无法判断”写成“没有问题”。

重要原则：
- 不要为了凑足三个问题而强行批评。如果没有明确问题，就写“本次没有找到足够可靠的修改点”，同时说明审听覆盖范围。
- 也不要因为没有把握就笼统宣布“没有显著缺陷”或“制作完美”。
- 每个修改建议必须对应前面描述的听觉现象。没有证据支持的建议不要提出。
- 不要使用“层次丰富”“融合度极高”“声场宽广”“录音高保真”等套话，除非紧接着给出具体、可复听的依据。
- 不要编造乐器、声部、录音环境、乐理信息或不存在的制作细节。
- 先找问题，再决定是否有值得保留的优点；不需要刻意保持赞美与批评的篇幅平衡。"""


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
    for stale in (REPORT_JSON, REPORT_MD, AUDIO_WAV, BUILD / "music_review.raw.txt"):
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
            prompt_file.write_text(PROMPT, encoding="utf-8")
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
