#!/usr/bin/env python3
"""GitHub Actions orchestration for persistent CPU preparation and Kaggle T4 review."""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(os.environ.get("MOSS_BUILD_DIR", str(ROOT / "build")))
RUNTIME_KERNEL = "moss-music-runtime"
REVIEW_KERNEL = "moss-music-review"
KAGGLE_PUSH_TIMEOUT = 7200
PREPARE_POLL_TIMEOUT = 5 * 60 * 60
REVIEW_POLL_TIMEOUT = 3 * 60 * 60
KAGGLE_CLI_VERSION = "2.2.5"
AUDIO_URL = os.environ.get(
    "MOSS_AUDIO_URL",
    "https://github.com/liuxunchenglxc/my_midi_for_llm/"
    "releases/download/latest-audio/imperial-garden-fluidr3.flac",
)


def run(command, *, check=True, timeout=1800, cwd=None):
    print("$ " + " ".join(command), flush=True)
    result = subprocess.run(
        command, cwd=str(cwd or ROOT), text=True, encoding="utf-8",
        errors="replace", capture_output=True, timeout=timeout, check=False,
    )
    if result.stdout:
        print(result.stdout.rstrip(), flush=True)
    if result.stderr:
        print(result.stderr.rstrip(), file=sys.stderr, flush=True)
    if check and result.returncode != 0:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(command)}\n"
            + (result.stderr or result.stdout)[-5000:]
        )
    return result


def ensure_cli():
    # Kaggle CLI 2.2.5 imports six at startup, although six is missing from its
    # declared install requirements. Install it explicitly and smoke-test the
    # actual API module before any Kaggle request is made.
    run(
        [
            sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
            "--upgrade", "kaggle==" + KAGGLE_CLI_VERSION, "six",
        ],
        timeout=900,
    )
    run(
        [
            sys.executable, "-c",
            "import six; from kaggle.api.kaggle_api_extended import KaggleApi; "
            "print('Kaggle CLI import check passed')",
        ],
        timeout=120,
    )


def require_token():
    token = os.environ.get("KAGGLE_API_TOKEN", "").strip()
    if not token:
        print("KAGGLE_API_TOKEN is not configured; Kaggle MOSS review is skipped.", flush=True)
        return False
    if not token.startswith("KGAT_"):
        raise RuntimeError("KAGGLE_API_TOKEN does not look like a Kaggle access token (expected KGAT_ prefix)")
    return True


def init_metadata(folder):
    folder.mkdir(parents=True, exist_ok=True)
    run(["kaggle", "kernels", "init", "-p", str(folder)], timeout=120)
    meta_path = folder / "kernel-metadata.json"
    if not meta_path.is_file():
        raise RuntimeError("Kaggle CLI did not create kernel-metadata.json")
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    kernel_id = metadata.get("id", "")
    if not isinstance(kernel_id, str) or "/" not in kernel_id:
        raise RuntimeError("Could not resolve Kaggle account name from kernel-metadata.json")
    owner = kernel_id.split("/", 1)[0].strip()
    if not owner:
        raise RuntimeError("Kaggle CLI returned an empty account name")
    return metadata, owner


def write_metadata(folder, metadata, *, owner, slug, title, code_file, gpu, kernel_sources=None):
    metadata.update(
        {
            "id": f"{owner}/{slug}",
            "title": title,
            "code_file": code_file,
            "language": "python",
            "kernel_type": "script",
            "is_private": True,
            "enable_gpu": gpu,
            "enable_tpu": False,
            "enable_internet": True,
            "machine_shape": "NvidiaTeslaT4" if gpu else "",
            "dataset_sources": [],
            "competition_sources": [],
            "kernel_sources": kernel_sources or [],
            "model_sources": [],
        }
    )
    (folder / "kernel-metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return f"{owner}/{slug}"


def push_kernel(folder, kernel_id, *, gpu, timeout_seconds):
    command = [
        "kaggle", "kernels", "push", "-p", str(folder),
        "--timeout", str(timeout_seconds),
    ]
    if gpu:
        command.extend(["--accelerator", "NvidiaTeslaT4"])
    result = run(command, timeout=1800)
    output = (result.stdout or "") + "\n" + (result.stderr or "")
    match = re.search(r"Kernel version\s+(\d+)\s+successfully pushed", output, re.IGNORECASE)
    if not match:
        raise RuntimeError("Kaggle did not confirm a new kernel version was pushed.")
    versioned_id = kernel_id + "/" + match.group(1)
    print(f"[kaggle] waiting for {versioned_id}", flush=True)
    return versioned_id


def read_kernel_status(kernel_id):
    result = run(["kaggle", "kernels", "status", kernel_id], check=False, timeout=120)
    output = (result.stdout or "") + "\n" + (result.stderr or "")
    match = re.search(r'has status\s+"([^"]+)"', output, re.IGNORECASE)
    status = match.group(1).upper().split(".")[-1] if match else ""
    return result, status, output


def wait_for_kernel(kernel_id, max_seconds):
    started = time.monotonic()
    last_status = ""
    while time.monotonic() - started < max_seconds:
        result, status, output = read_kernel_status(kernel_id)
        if status and status != last_status:
            print(f"[kaggle] {kernel_id}: {status}", flush=True)
            last_status = status
        if status == "COMPLETE":
            return status
        if status in {"ERROR", "FAILED", "CANCELLED", "CANCELED"}:
            logs = run(["kaggle", "kernels", "logs", kernel_id], check=False, timeout=180)
            detail = (logs.stdout or "") + (logs.stderr or "")
            raise RuntimeError(f"Kaggle kernel finished with status {status}.\n{detail[-8000:]}")
        if result.returncode != 0 and not status:
            raise RuntimeError("Could not query Kaggle kernel status:\n" + output[-5000:])
        time.sleep(30)
    raise TimeoutError(f"Kaggle kernel timed out after {max_seconds // 60} minutes: {kernel_id}")


def prepare():
    if not require_token():
        raise RuntimeError("Add KAGGLE_API_TOKEN as a GitHub Actions repository secret, then rerun this workflow.")
    ensure_cli()
    with tempfile.TemporaryDirectory(prefix="kaggle-moss-prepare-") as temp:
        folder = Path(temp)
        metadata, owner = init_metadata(folder)
        kernel_id = f"{owner}/{RUNTIME_KERNEL}"
        _, status, status_output = read_kernel_status(kernel_id)
        if status == "COMPLETE":
            print("[runtime] persistent CPU runtime is already complete; reusing it.", flush=True)
            return 0
        if status in {"QUEUED", "PENDING", "STARTING", "RUNNING"}:
            print("[runtime] an existing CPU preparation is active; waiting for it.", flush=True)
            wait_for_kernel(kernel_id, PREPARE_POLL_TIMEOUT)
            return 0

        prepare_source_path = ROOT / "scripts" / "kaggle_moss_prepare.py"
        prepare_source = prepare_source_path.read_text(encoding="utf-8")
        compile(prepare_source, str(prepare_source_path), "exec")
        shutil.copy2(prepare_source_path, folder / "prepare.py")
        kernel_id = write_metadata(
            folder, metadata, owner=owner, slug=RUNTIME_KERNEL,
            title="MOSS Music Runtime", code_file="prepare.py", gpu=False,
        )
        if status_output.strip():
            print("[runtime] prior runtime status was " + (status or "unknown") + "; submitting a CPU-only version.", flush=True)
        versioned = push_kernel(folder, kernel_id, gpu=False, timeout_seconds=KAGGLE_PUSH_TIMEOUT)
        wait_for_kernel(versioned, PREPARE_POLL_TIMEOUT)
        print(
            "\n[complete] CPU-only Kaggle runtime prepared and persisted.\n"
            f"Attach this private runtime to inference kernel: {kernel_id}",
            flush=True,
        )
    return 0


GPU_KERNEL_TEMPLATE = r'''#!/usr/bin/env python3
"""Kaggle T4 inference entry point. The MOSS review module is embedded at push time."""
from __future__ import annotations

import base64
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

AUDIO_URL = __AUDIO_URL__
EMBEDDED_MUSIC_REVIEW = __EMBEDDED_MUSIC_REVIEW__
EMBEDDED_BUILD_REPORT_JSON = __EMBEDDED_BUILD_REPORT_JSON__
EMBEDDED_MMD_SOURCE_PATH = __EMBEDDED_MMD_SOURCE_PATH__
EMBEDDED_MMD_SOURCE = __EMBEDDED_MMD_SOURCE__
EMBEDDED_MIDI_BASE64 = __EMBEDDED_MIDI_BASE64__


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, value):
        for stream in self.streams:
            stream.write(value)
        return len(value)

    def flush(self):
        for stream in self.streams:
            stream.flush()


def require(command):
    if shutil.which(command) is None:
        raise RuntimeError(f"Required command not found in Kaggle image: {command}")


def locate_runtime():
    input_root = Path("/kaggle/input")
    manifests = list(input_root.rglob("runtime_manifest.json"))
    if not manifests:
        raise RuntimeError(
            "Persistent CPU runtime was not found under /kaggle/input. "
            "Run the GitHub Actions workflow Prepare Kaggle MOSS Runtime first."
        )
    manifest_path = manifests[0]
    root = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    models = root / "models"
    for filename, details in manifest["model_files"].items():
        model_path = root / details["path"]
        if not model_path.is_file() or model_path.stat().st_size < details["size_bytes"]:
            raise RuntimeError(f"Persistent model file is missing or incomplete: {model_path}")
    executable = root / manifest["hot_step_executable"]
    engine_dir = root / manifest["hot_step_engine_dir"]
    if not executable.is_file() or not (engine_dir / executable.name).is_file():
        raise RuntimeError(f"Persistent ace-caption executable is missing: {executable}")
    return manifest, models, executable, engine_dir


def choose_gpu():
    result = subprocess.run(
        [
            "nvidia-smi", "--query-gpu=index,name,memory.free,memory.total",
            "--format=csv,noheader,nounits",
        ],
        text=True, capture_output=True, check=True, timeout=30,
    )
    devices = []
    for line in result.stdout.splitlines():
        fields = [part.strip() for part in line.split(",")]
        if len(fields) != 4:
            continue
        index, name, free, total = fields
        devices.append(
            {"index": int(index), "name": name, "free_mib": int(free), "total_mib": int(total)}
        )
    if not devices:
        raise RuntimeError("nvidia-smi did not report a CUDA GPU")
    selected = max(devices, key=lambda item: item["free_mib"])
    print("[GPU] visible devices:", json.dumps(devices), flush=True)
    print(f"[GPU] selecting CUDA{selected['index']} ({selected['free_mib']} MiB free)", flush=True)
    return devices, selected


def main():
    working = Path("/kaggle/working")
    build = working / "build"
    build.mkdir(parents=True, exist_ok=True)
    # Pass the exact build manifest and MMD source to the embedded review module
    # so both CPU and Kaggle backends use the same verified arrangement context.
    if EMBEDDED_BUILD_REPORT_JSON:
        embedded_report = json.loads(EMBEDDED_BUILD_REPORT_JSON)
        (build / "report.json").write_text(
            json.dumps(embedded_report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    if EMBEDDED_MIDI_BASE64:
        midi_path = build / "imperial_garden.mid"
        midi_path.write_bytes(base64.b64decode(EMBEDDED_MIDI_BASE64, validate=True))
        if midi_path.stat().st_size < 100:
            raise RuntimeError("Embedded MIDI source is missing or unexpectedly small")
    if EMBEDDED_MMD_SOURCE_PATH and EMBEDDED_MMD_SOURCE:
        source_path = (working / EMBEDDED_MMD_SOURCE_PATH).resolve()
        try:
            source_path.relative_to(working.resolve())
        except ValueError as exc:
            raise RuntimeError("Embedded MMD source path escapes the Kaggle working directory") from exc
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_text(EMBEDDED_MMD_SOURCE, encoding="utf-8")
    status_path = working / "moss_runner_status.json"
    log_path = working / "moss_inference.log"

    with log_path.open("w", encoding="utf-8", buffering=1) as log_stream:
        tee_out = Tee(sys.__stdout__, log_stream)
        tee_err = Tee(sys.__stderr__, log_stream)
        with contextlib.redirect_stdout(tee_out), contextlib.redirect_stderr(tee_err):
            try:
                require("curl")
                require("ffmpeg")
                require("ffprobe")
                try:
                    import mido  # noqa: F401
                except ImportError:
                    subprocess.run(
                        [
                            sys.executable, "-m", "pip", "install",
                            "--disable-pip-version-check", "mido>=1.3.0,<2",
                        ],
                        check=True, timeout=180,
                    )
                manifest, models, executable, engine_dir = locate_runtime()
                devices, selected = choose_gpu()

                audio = build / "imperial_garden.flac"
                if not audio.is_file() or audio.stat().st_size < 1000:
                    print("[audio] downloading current FLAC release", flush=True)
                    subprocess.run(
                        [
                            "curl", "--fail", "--location", "--show-error",
                            "--retry", "5", "--retry-all-errors",
                            "--connect-timeout", "30",
                            "--output", str(audio), AUDIO_URL,
                        ],
                        check=True, timeout=600,
                    )
                if not audio.is_file() or audio.stat().st_size < 1000:
                    raise RuntimeError("Could not obtain a valid FLAC from the latest-audio release")

                os.environ["MOSS_BACKEND"] = "CUDA"
                os.environ["MOSS_BACKEND_DEVICE"] = f"CUDA{selected['index']}"
                os.environ["MOSS_GPU_DEVICES"] = "; ".join(
                    f"CUDA{item['index']} {item['name']} {item['free_mib']}/{item['total_mib']} MiB free"
                    for item in devices
                )
                os.environ["MOSS_MODELS_DIR"] = str(models)
                os.environ["MOSS_EXECUTABLE"] = str(executable)
                os.environ["MOSS_ENGINE_DIR"] = str(engine_dir)
                os.environ["MOSS_RUNTIME_DIR"] = str(working / "moss-runtime-tmp")
                os.environ["MOSS_HOT_STEP_ARCHIVE_SHA256"] = manifest["hot_step_archive_sha256"]
                os.environ["MOSS_BUILD_DIR"] = str(build)
                os.environ["MOSS_AUDIO_PATH"] = str(audio)
                print(
                    "[runtime] HOT-Step " + manifest["hot_step_version"]
                    + "; CUDA backend; Q8_0 preferred, Q4_K_M OOM fallback; F16 audio tower",
                    flush=True,
                )

                namespace = {
                    "__name__": "embedded_music_review",
                    "__file__": "/kaggle/working/scripts/music_review.py",
                }
                exec(compile(EMBEDDED_MUSIC_REVIEW, namespace["__file__"], "exec"), namespace)
                exit_code = int(namespace["main"]())
                review_path = build / "music_review.json"
                review = (
                    json.loads(review_path.read_text(encoding="utf-8"))
                    if review_path.is_file()
                    else {"status": "failed", "error": "music_review.json was not produced"}
                )
                status = {
                    "status": review.get("status", "failed"),
                    "music_review_exit_code": exit_code,
                    "selected_gpu": selected,
                    "visible_gpus": devices,
                    "quantization": review.get("language_model_quantization"),
                    "created_at_epoch": time.time(),
                }
                status_path.write_text(
                    json.dumps(status, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                print("[runner] " + json.dumps(status, ensure_ascii=False), flush=True)
            except Exception as exc:
                status = {
                    "status": "failed",
                    "error": type(exc).__name__ + ": " + str(exc),
                    "created_at_epoch": time.time(),
                }
                status_path.write_text(
                    json.dumps(status, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                print("[runner] " + json.dumps(status, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
'''


def append_summary(markdown):
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a", encoding="utf-8") as stream:
            stream.write(markdown.rstrip() + "\n")


def save_skipped(reason):
    BUILD.mkdir(parents=True, exist_ok=True)
    review = {
        "status": "skipped",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "model": "OpenMOSS-Team/MOSS-Music-8B-Instruct",
        "reason": reason,
        "runtime": {"backend": "Kaggle CUDA", "review_profile": "blind subjective listening impression v8"},
    }
    (BUILD / "music_review.json").write_text(
        json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (BUILD / "music_review.md").write_text(
        "# MOSS-Music 听音评审\n\n**状态：skipped**\n\n"
        + reason
        + "\n\n设置 GitHub Actions 仓库密钥 KAGGLE_API_TOKEN，然后手动运行 "
        "Prepare Kaggle MOSS Runtime 工作流一次，即可启用后续 T4 听音评审。\n",
        encoding="utf-8",
    )
    report_path = BUILD / "report.json"
    if report_path.is_file():
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["music_review"] = review
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except Exception as exc:
            print("[kaggle-moss] could not merge skipped state into build/report.json: " + str(exc))
    append_summary("## MOSS-Music 听音评审\n\n**skipped**\n\n" + reason)
    return 0


def review():
    if not require_token():
        return save_skipped("未配置 Kaggle API Token，本次仅跳过 MOSS 听音；音乐渲染、FLAC 发布与 FFT 构建照常完成。")
    BUILD.mkdir(parents=True, exist_ok=True)
    # This function is idempotent: a completed persistent CPU runtime is reused;
    # if it is absent or failed, CPU-only preparation runs before any GPU request.
    prepare()
    with tempfile.TemporaryDirectory(prefix="kaggle-moss-review-") as temp:
        temp_root = Path(temp)
        kernel_folder = temp_root / "kernel"
        kernel_folder.mkdir()
        metadata, owner = init_metadata(kernel_folder)
        runtime_id = f"{owner}/{RUNTIME_KERNEL}"

        music_source_path = ROOT / "scripts" / "music_review.py"
        music_source = music_source_path.read_text(encoding="utf-8")
        compile(music_source, str(music_source_path), "exec")
        build_report_path = BUILD / "report.json"
        build_report = (
            json.loads(build_report_path.read_text(encoding="utf-8"))
            if build_report_path.is_file() else {}
        )
        mmd_source_path = ""
        mmd_source_text = ""
        midi_path = BUILD / "imperial_garden.mid"
        if not midi_path.is_file() or midi_path.stat().st_size < 100:
            raise RuntimeError("The exact built MIDI file is required for source-audited Kaggle review.")
        midi_base64 = base64.b64encode(midi_path.read_bytes()).decode("ascii")
        source_rel = str(build_report.get("source", "")).strip()
        if source_rel:
            candidate = (ROOT / source_rel).resolve()
            try:
                candidate.relative_to(ROOT.resolve())
                if candidate.is_file():
                    mmd_source_path = source_rel
                    mmd_source_text = candidate.read_text(encoding="utf-8")
            except (OSError, ValueError):
                pass

        embedded = GPU_KERNEL_TEMPLATE.replace("__AUDIO_URL__", json.dumps(AUDIO_URL))
        embedded = embedded.replace(
            "__EMBEDDED_MUSIC_REVIEW__", json.dumps(music_source, ensure_ascii=False)
        )
        embedded = embedded.replace(
            "__EMBEDDED_BUILD_REPORT_JSON__", json.dumps(json.dumps(build_report, ensure_ascii=False))
        )
        embedded = embedded.replace(
            "__EMBEDDED_MMD_SOURCE_PATH__", json.dumps(mmd_source_path, ensure_ascii=False)
        )
        embedded = embedded.replace(
            "__EMBEDDED_MMD_SOURCE__", json.dumps(mmd_source_text, ensure_ascii=False)
        )
        embedded = embedded.replace(
            "__EMBEDDED_MIDI_BASE64__", json.dumps(midi_base64)
        )
        # Validate the fully rendered single-file Kaggle script on the CPU runner
        # before uploading it or reserving any Kaggle GPU time.
        compile(embedded, "kaggle_moss_inference.py", "exec")
        (kernel_folder / "inference.py").write_text(embedded, encoding="utf-8")
        kernel_id = write_metadata(
            kernel_folder, metadata, owner=owner, slug=REVIEW_KERNEL,
            title="MOSS Music Review", code_file="inference.py", gpu=True,
            kernel_sources=[runtime_id],
        )
        versioned = push_kernel(
            kernel_folder, kernel_id, gpu=True, timeout_seconds=KAGGLE_PUSH_TIMEOUT
        )
        wait_for_kernel(versioned, REVIEW_POLL_TIMEOUT)

        output_dir = temp_root / "output"
        output_dir.mkdir()
        run(
            ["kaggle", "kernels", "output", versioned, "-p", str(output_dir), "--force"],
            timeout=1800,
        )
        review_json_files = list(output_dir.rglob("music_review.json"))
        review_md_files = list(output_dir.rglob("music_review.md"))
        prompt_files = list(output_dir.rglob("music_review.prompt.txt"))
        status_files = list(output_dir.rglob("moss_runner_status.json"))
        runner_status = (
            json.loads(status_files[0].read_text(encoding="utf-8"))
            if status_files else None
        )
        if status_files:
            shutil.copy2(status_files[0], BUILD / "kaggle_runner_status.json")
        inference_logs = list(output_dir.rglob("moss_inference.log"))
        if inference_logs:
            shutil.copy2(inference_logs[0], BUILD / "kaggle_moss_inference.log")
        if not review_json_files:
            raise RuntimeError(
                "Kaggle GPU kernel completed but did not return music_review.json. "
                "Runner status: " + json.dumps(runner_status, ensure_ascii=False)
            )
        review_data = json.loads(review_json_files[0].read_text(encoding="utf-8"))
        if runner_status is not None:
            review_data["kaggle_runner"] = runner_status
        (BUILD / "music_review.json").write_text(
            json.dumps(review_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        if prompt_files:
            shutil.copy2(prompt_files[0], BUILD / "music_review.prompt.txt")
        if review_md_files:
            shutil.copy2(review_md_files[0], BUILD / "music_review.md")
        else:
            (BUILD / "music_review.md").write_text(
                "# MOSS-Music 听音评审\n\nGPU Notebook 未返回 Markdown 报告；请检查 music_review.json 与 Kaggle 日志。\n",
                encoding="utf-8",
            )

        if review_data.get("status") != "success":
            error = review_data.get("error") or (
                (review_data.get("kaggle_runner") or {}).get("error")
            ) or "Kaggle MOSS inference did not complete successfully"
            append_summary("## MOSS-Music 听音评审\n\n**failed**\n\n" + str(error))
            raise RuntimeError(str(error))

        report_path = BUILD / "report.json"
        if report_path.is_file():
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["music_review"] = review_data
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        markdown = (BUILD / "music_review.md").read_text(encoding="utf-8")
        append_summary(markdown)
        print(
            "[complete] Kaggle MOSS inference succeeded: "
            + str(review_data.get("language_model_quantization"))
            + " on " + str((review_data.get("runtime") or {}).get("device")),
            flush=True,
        )
    return 0


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in {"prepare", "review"}:
        print("Usage: python scripts/kaggle_moss.py prepare|review", file=sys.stderr)
        return 2
    try:
        return prepare() if sys.argv[1] == "prepare" else review()
    except Exception as exc:
        print(f"[kaggle-moss] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
