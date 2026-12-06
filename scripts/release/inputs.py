#!/usr/bin/env python3
"""Generate versioned build.json receipt and pinned compose.yaml for desktop packaging."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
RUN_ID_RE = re.compile(r"^[0-9]+$")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

MODEL_IMAGE_PLACEHOLDER = (
    "ghcr.io/${GHCR_OWNER:-dim4ks-git}/student-model:${STUDENT_MODEL_VERSION:-main}"
)
SERVICE_IMAGE_PLACEHOLDER = (
    "ghcr.io/${GHCR_OWNER:-dim4ks-git}/study-service:${STUDY_SERVICE_VERSION:-main}"
)
PORT_PLACEHOLDER = '"${STUDY_SERVICE_PORT:-8000}:8000"'
PORT_PINNED = '"127.0.0.1:8000:8000"'


def require_env(name: str, pattern: re.Pattern[str]) -> str:
    value = os.environ.get(name, "")
    if not pattern.fullmatch(value):
        raise ValueError(f"Invalid or missing {name}: {value!r}")
    return value


def first_parent_count(repo_root: Path, sha: str) -> int:
    result = subprocess.run(
        ["git", "rev-list", "--first-parent", "--count", sha],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise ValueError(
            f"git rev-list --first-parent --count {sha} failed: {result.stderr.strip()}"
        )
    raw = result.stdout.strip()
    if not raw.isdigit():
        raise ValueError(f"Unexpected commit count output: {raw!r}")
    count = int(raw)
    if not (1 <= count <= 65535):
        raise ValueError(f"First-parent commit count out of MSI range 1..65535: {count}")
    return count


def render_compose(
    template_text: str, model_image: str, service_image: str
) -> str:
    replacements = [
        (MODEL_IMAGE_PLACEHOLDER, model_image),
        (SERVICE_IMAGE_PLACEHOLDER, service_image),
        (PORT_PLACEHOLDER, PORT_PINNED),
    ]
    for needle, _ in replacements:
        occurrences = template_text.count(needle)
        if occurrences != 1:
            raise ValueError(
                f"Expected exactly 1 occurrence of {needle!r} in docker-compose.yml, found {occurrences}"
            )

    rendered = template_text
    for needle, replacement in replacements:
        rendered = rendered.replace(needle, replacement, 1)
    return rendered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Emit build.json and pinned compose.yaml from root docker-compose.yml."
    )
    parser.add_argument("--out", required=True, help="Output directory for build.json and compose.yaml")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[2]
    compose_source = repo_root / "docker-compose.yml"
    if not compose_source.is_file():
        raise FileNotFoundError(f"Missing root Compose file: {compose_source}")

    repository = require_env("GITHUB_REPOSITORY", REPO_RE)
    repo_sha = require_env("GITHUB_SHA", SHA_RE)
    ci_run_id = require_env("GITHUB_RUN_ID", RUN_ID_RE)
    model_digest = require_env("MODEL_DIGEST", DIGEST_RE)
    service_digest = require_env("SERVICE_DIGEST", DIGEST_RE)

    owner_lower = repository.split("/", 1)[0].lower()
    model_image = f"ghcr.io/{owner_lower}/student-model@{model_digest}"
    service_image = f"ghcr.io/{owner_lower}/study-service@{service_digest}"

    count = first_parent_count(repo_root, repo_sha)
    version = f"1.0.{count}"

    template_text = compose_source.read_text(encoding="utf-8")
    rendered_compose = render_compose(template_text, model_image, service_image)

    receipt = {
        "schema": 1,
        "repository": repository,
        "repo_sha": repo_sha,
        "ci_run_id": ci_run_id,
        "version": version,
        "model_image": model_image,
        "service_image": service_image,
    }
    receipt_text = json.dumps(receipt, indent=2) + "\n"

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "build.json").write_text(receipt_text, encoding="utf-8")
    (out_dir / "compose.yaml").write_text(rendered_compose, encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
