#!/usr/bin/env python3
"""Prepare persistent MOSS-Music model weights and HOT-Step CUDA runtime on CPU."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

OUTPUT = Path(os.environ.get("MOSS_PREPARE_DIR", "/kaggle/working/moss_runtime"))
MODELS = OUTPUT / "models"
HOTSTEP = OUTPUT / "hotstep"

HOT_STEP_VERSION = "v1.6.0"
HOT_STEP_URL = (
    "https://github.com/scragnog/HOT-Step-CPP/releases/download/"
    + HOT_STEP_VERSION
    + "/HOT-Step-CPP-"
    + HOT_STEP_VERSION
    + "-linux-x64-cuda12.8.tar.gz"
)
HOT_STEP_SHA256 = "7d67cf8414fadc8f46b2a0ac62697936f5760b8d2821e136336cb97748ee08c3"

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
MIN_BYTES = {
    "moss-lm-q8_0.gguf": 8_000_000_000,
    "moss-lm-q4_k_m.gguf": 5_000_000_000,
    "moss-aud-f16.gguf": 1_500_000_000,
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, destination: Path, minimum: int) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and destination.stat().st_size >= minimum:
        print(f"[cache] {destination.name}: {destination.stat().st_size:,} bytes", flush=True)
        return
    destination.unlink(missing_ok=True)
    print(f"[download] {destination.name}", flush=True)
    result = subprocess.run(
        [
            "curl", "--fail", "--location", "--show-error",
            "--retry", "5", "--retry-all-errors",
            "--connect-timeout", "30",
            "--output", str(destination), url,
        ],
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"download failed for {destination.name}: curl exit {result.returncode}")
    size = destination.stat().st_size if destination.exists() else 0
    if size < minimum:
        raise RuntimeError(f"incomplete {destination.name}: {size:,} bytes (minimum {minimum:,})")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    HOTSTEP.mkdir(parents=True, exist_ok=True)

    for name, url in MODEL_URLS.items():
        download(url, MODELS / name, MIN_BYTES[name])

    archive = OUTPUT / f"HOT-Step-CPP-{HOT_STEP_VERSION}-linux-x64-cuda12.8.tar.gz"
    download(HOT_STEP_URL, archive, 250_000_000)
    actual_sha = sha256_file(archive)
    if actual_sha.lower() != HOT_STEP_SHA256:
        raise RuntimeError(
            "HOT-Step CUDA archive SHA256 mismatch: "
            f"expected {HOT_STEP_SHA256}, got {actual_sha}"
        )

    extracted = HOTSTEP / "extracted"
    if extracted.exists():
        shutil.rmtree(extracted)
    extracted.mkdir(parents=True)
    print("[extract] HOT-Step CUDA runtime", flush=True)
    with tarfile.open(archive, "r:gz") as package:
        package.extractall(extracted, filter="data")

    candidates = [
        item for item in extracted.rglob("ace-caption")
        if item.is_file() and item.parent.name == "engine"
    ]
    if not candidates:
        raise RuntimeError("ace-caption not found in the CUDA runtime archive")
    executable = candidates[0]
    executable.chmod(executable.stat().st_mode | 0o111)

    archive.unlink(missing_ok=True)
    files = {}
    total_bytes = 0
    for name in MODEL_URLS:
        path = MODELS / name
        files[name] = {
            "path": str(path.relative_to(OUTPUT)),
            "size_bytes": path.stat().st_size,
        }
        total_bytes += path.stat().st_size

    runtime_bytes = sum(p.stat().st_size for p in HOTSTEP.rglob("*") if p.is_file())
    total_bytes += runtime_bytes
    manifest = {
        "schema_version": 1,
        "model": "OpenMOSS-Team/MOSS-Music-8B-Instruct",
        "model_files": files,
        "audio_tower_quantization": "F16",
        "language_model_quantizations": ["Q8_0", "Q4_K_M"],
        "hot_step_version": HOT_STEP_VERSION,
        "hot_step_archive_sha256": actual_sha,
        "hot_step_executable": str(executable.relative_to(OUTPUT)),
        "hot_step_engine_dir": str(executable.parent.relative_to(OUTPUT)),
        "prepared_on": "Kaggle CPU-only Notebook",
        "total_output_bytes": total_bytes,
    }
    (OUTPUT / "runtime_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (OUTPUT / "README.txt").write_text(
        "Persistent MOSS-Music runtime for liuxunchenglxc/my_midi_for_llm.\n"
        "Prepared on a CPU-only Kaggle kernel. The CUDA runtime is loaded only by\n"
        "the separate NvidiaTeslaT4 inference kernel. Audio tower remains F16.\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2), flush=True)
    print(f"[complete] persistent runtime payload: {total_bytes / (1024**3):.2f} GiB", flush=True)
    if total_bytes > 18_000_000_000:
        raise RuntimeError("runtime output exceeds the conservative 19 GiB safety limit")


if __name__ == "__main__":
    main()
