#!/usr/bin/env python3
"""CPU-only MOSS-Music listening review for the rendered FLAC."""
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
BUILD = ROOT / "build"
AUDIO = BUILD / "imperial_garden.flac"
REPORT_JSON = BUILD / "music_review.json"
REPORT_MD = BUILD / "music_review.md"
BUILD_REPORT = BUILD / "report.json"

HOT_STEP_VERSION = "v1.6.0"
HOT_STEP_URL = (
    "https://github.com/scragnog/HOT-Step-CPP/releases/download/"
    + HOT_STEP_VERSION
    + "/HOT-Step-CPP-"
    + HOT_STEP_VERSION
    + "-linux-x64-cpu.tar.gz"
)
HOT_STEP_SHA256 = "c4c675203fbbe8247e6500ef651be6ee999a58b22ac3d22d1566f087bbf58a00"

MODEL_URLS = {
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
    "moss-lm-q4_k_m.gguf": 5_000_000_000,
    "moss-aud-f16.gguf": 1_500_000_000,
}

PROMPT = """请仅根据你实际听到的音频，写一份具体、审慎的中文音乐听觉评审。不要把文件名、作品说明或创作者意图当作听觉证据，也不要为了完整而编造听到的内容。

请覆盖以下方面：
1. 整体听感：作品呈现出的气质、空间感、情绪变化，以及整体连贯性。
2. 音色与配器：实际听到的乐器或音色、各声部承担的角色、音色是否自然，声部之间是否互相遮蔽。
3. 旋律：主旋律是否清晰、是否容易记忆，乐句的呼吸和收束是否自然，是否能听出五声音阶式的旋律特征。请依据听感判断，不要因为提示中提到五声音阶就默认它成立。
4. 节奏与结构：脉动是否稳定，疏密变化是否合理，段落之间是否有可辨识的过渡、发展与回归。
5. 混音与渲染：音量平衡、低频堆积、高频刺耳、混响、空间定位、起音与延音、突兀的静音或音色切换，以及可能的失真。
6. 主要问题：如确实听到明显问题，按影响排序列出最多三项，并解释对应的声音或段落；没有足够把握的问题就明确写没有发现，不要凑数。
7. 值得保留的优点：列出最多三项有具体听觉依据的旋律、织体、音色或动态处理；避免空泛赞美。

把明确听到的现象与主观解释区分开。无法确认的乐器或细节请明确写为不确定。不要臆测精确 BPM、调号或音符名称；不要只给泛泛的赞美，也不要将个人审美偏好说成客观错误。最后给出一段简短的综合判断。"""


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

    lines = [
        "# MOSS-Music 听音评审",
        "",
        "- 状态：**" + str(review.get("status", "unknown")) + "**",
        "- 模型：MOSS-Music-8B-Instruct，Q4_K_M 语言模型 + F16 音频塔",
        "- 推理引擎：HOT-Step CPP " + HOT_STEP_VERSION + "，Linux CPU / GGML",
        "- 输入：build/imperial_garden.flac",
    ]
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
        "- 模型：MOSS-Music-8B-Instruct（Q4_K_M + F16 Audio Tower）",
        "- 运行方式：HOT-Step CPP ace-caption / CPU",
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
    models_dir = Path(
        os.environ.get(
            "MOSS_MODELS_DIR",
            str(Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "moss-models"),
        )
    )
    review: dict[str, Any] = {
        "status": "failed",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": "OpenMOSS-Team/MOSS-Music-8B-Instruct",
        "language_model_quantization": "Q4_K_M",
        "audio_tower_quantization": "F16",
        "runtime": {
            "project": "scragnog/HOT-Step-CPP",
            "version": HOT_STEP_VERSION,
            "backend": "CPU",
            "binary": "ace-caption",
            "archive_sha256_expected": HOT_STEP_SHA256,
        },
        "audio": {"path": "build/imperial_garden.flac"},
    }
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
                raise RuntimeError("ffmpeg was not found; MOSS-Music needs it to decode FLAC")

            models_dir.mkdir(parents=True, exist_ok=True)
            for filename, url in MODEL_URLS.items():
                download(url, models_dir / filename, MIN_MODEL_BYTES[filename])
            review["models"] = {
                name: {
                    "path": str(models_dir / name),
                    "size_bytes": (models_dir / name).stat().st_size,
                }
                for name in MODEL_URLS
            }

            runner_temp = Path(os.environ.get("RUNNER_TEMP", "/tmp"))
            runtime_root = runner_temp / "moss-music-runtime"
            extract_root = runtime_root / "extracted"
            runtime_root.mkdir(parents=True, exist_ok=True)
            archive = runtime_root / ("HOT-Step-CPP-" + HOT_STEP_VERSION + "-linux-x64-cpu.tar.gz")
            download(HOT_STEP_URL, archive, 140_000_000)
            archive_sha = sha256_file(archive)
            review["runtime"]["archive_sha256"] = archive_sha
            if archive_sha.lower() != HOT_STEP_SHA256:
                raise RuntimeError(
                    "HOT-Step CPU archive SHA256 mismatch: expected "
                    + HOT_STEP_SHA256 + ", got " + archive_sha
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
            command = [
                str(executable),
                "--models", str(models_dir),
                "--lm", str(models_dir / "moss-lm-q4_k_m.gguf"),
                "--family", "moss",
                "--src-audio", str(AUDIO),
                "--ffmpeg", ffmpeg,
                "--mode", "prose",
                "--prompt-file", "prose=" + str(prompt_file),
                "--max-seconds", str(max_seconds),
                "--max-tokens", "640",
                "--temperature", "0",
                "--rep-penalty", "1.0",
                "--freq-penalty", "0.3",
                "--seed", "20261209",
                "-o", str(output_file),
            ]
            env = os.environ.copy()
            engine_dir = str(executable.parent)
            env["LD_LIBRARY_PATH"] = engine_dir + os.pathsep + env.get("LD_LIBRARY_PATH", "")
            env.setdefault("OMP_NUM_THREADS", str(os.cpu_count() or 4))

            log(
                "starting MOSS-Music on " + format(duration, ".1f") + "s FLAC"
                if duration is not None else "starting MOSS-Music"
            )
            return_code, output = run_command(command, timeout=55 * 60, env=env)
            if return_code != 0:
                raise RuntimeError(
                    "ace-caption exited with code " + str(return_code) + ":\n"
                    + "\n".join(output[-20:])
                )
            if not output_file.is_file():
                raise RuntimeError("ace-caption finished without creating a report file")
            body = output_file.read_text(encoding="utf-8", errors="replace").strip()
            if not body:
                raise RuntimeError("ace-caption finished with an empty listening report")
            review["status"] = "success"
            review["result_file"] = "build/music_review.md"
            review["inference"] = {
                "max_seconds": max_seconds,
                "max_tokens": 640,
                "temperature": 0.0,
                "seed": 20261209,
            }
            log("listening review completed")
    except Exception as exc:
        review["status"] = "failed"
        review["error"] = type(exc).__name__ + ": " + str(exc)
        log(review["error"])

    persist(review, body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
