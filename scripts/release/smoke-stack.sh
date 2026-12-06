#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Usage: bash scripts/release/smoke-stack.sh <payload-dir>" >&2
  exit 2
fi

payload_dir="$1"
compose_file="${payload_dir}/compose.yaml"
build_json="${payload_dir}/build.json"
project_name="student-release-smoke"
timeout_seconds="${SMOKE_TIMEOUT_SECONDS:-120}"

if [ ! -d "$payload_dir" ]; then
  echo "Missing payload directory: ${payload_dir}" >&2
  exit 1
fi
if [ ! -f "$compose_file" ]; then
  echo "Missing Compose file: ${compose_file}" >&2
  exit 1
fi
if [ ! -f "$build_json" ]; then
  echo "Missing build receipt: ${build_json}" >&2
  exit 1
fi

docker_cfg_dir="$(mktemp -d)"
export DOCKER_CONFIG="$docker_cfg_dir"
stack_started=0

dump_diagnostics() {
  echo "=== docker compose ps -a (${project_name}) ===" >&2
  docker compose -p "$project_name" -f "$compose_file" ps -a >&2 || true
  echo "=== docker compose logs (${project_name}) ===" >&2
  docker compose -p "$project_name" -f "$compose_file" logs --no-color >&2 || true
}

cleanup() {
  local exit_code=$?
  if [ "$stack_started" -eq 1 ]; then
    echo "Tearing down disposable Compose project ${project_name}..." >&2
    docker compose -p "$project_name" -f "$compose_file" down -v --remove-orphans >&2 || true
  fi
  if [ -n "${docker_cfg_dir:-}" ] && [ -d "$docker_cfg_dir" ]; then
    rm -rf "$docker_cfg_dir"
  fi
  exit "$exit_code"
}
trap cleanup EXIT

echo "Validating rendered Compose configuration against ${build_json}..." >&2
compose_json="$(docker compose -p "$project_name" -f "$compose_file" config --format json)"

COMPOSE_CONFIG_JSON="$compose_json" python3 - "$build_json" <<'PY'
import json
import os
import re
import sys
from pathlib import Path

MODEL_REF_RE = re.compile(r"^ghcr\.io/[a-z0-9_.-]+/student-model@sha256:[0-9a-f]{64}$")
SERVICE_REF_RE = re.compile(r"^ghcr\.io/[a-z0-9_.-]+/study-service@sha256:[0-9a-f]{64}$")

receipt = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
model_image = receipt.get("model_image")
service_image = receipt.get("service_image")

if not isinstance(model_image, str) or not MODEL_REF_RE.fullmatch(model_image):
    sys.exit(f"Invalid model_image in build.json: {model_image!r}")
if not isinstance(service_image, str) or not SERVICE_REF_RE.fullmatch(service_image):
    sys.exit(f"Invalid service_image in build.json: {service_image!r}")

config = json.loads(os.environ["COMPOSE_CONFIG_JSON"])
services = config.get("services")
if not isinstance(services, dict):
    sys.exit("Rendered Compose config missing 'services' mapping")

model_svc = services.get("student-model")
api_svc = services.get("study-service")
if not isinstance(model_svc, dict):
    sys.exit("Rendered Compose config missing 'student-model' service")
if not isinstance(api_svc, dict):
    sys.exit("Rendered Compose config missing 'study-service' service")

actual_model_image = model_svc.get("image")
actual_service_image = api_svc.get("image")
if actual_model_image != model_image:
    sys.exit(
        f"student-model image mismatch: compose has {actual_model_image!r}, build.json has {model_image!r}"
    )
if actual_service_image != service_image:
    sys.exit(
        f"study-service image mismatch: compose has {actual_service_image!r}, build.json has {service_image!r}"
    )

top_volumes = config.get("volumes")
if not isinstance(top_volumes, dict) or "model_bundle" not in top_volumes:
    sys.exit("Rendered Compose config missing top-level 'model_bundle' volume")


def has_volume_mount(svc: dict, source: str, target: str, require_ro: bool = False) -> bool:
    for entry in svc.get("volumes") or []:
        if isinstance(entry, dict):
            if entry.get("source") == source and entry.get("target") == target:
                if not require_ro or entry.get("read_only") is True:
                    return True
        elif isinstance(entry, str):
            parts = entry.split(":")
            if len(parts) >= 2 and parts[0] == source and parts[1] == target:
                if not require_ro or (len(parts) >= 3 and "ro" in parts[2].split(",")):
                    return True
    return False


if not has_volume_mount(model_svc, "model_bundle", "/target", require_ro=False):
    sys.exit("student-model service must mount volume 'model_bundle' at '/target'")
if not has_volume_mount(api_svc, "model_bundle", "/model", require_ro=True):
    sys.exit("study-service service must mount volume 'model_bundle' at '/model' read-only")

depends_on = api_svc.get("depends_on")
if not isinstance(depends_on, dict):
    sys.exit("study-service missing 'depends_on' mapping")
model_dep = depends_on.get("student-model")
if not isinstance(model_dep, dict) or model_dep.get("condition") != "service_completed_successfully":
    sys.exit(
        f"study-service must depend on student-model with condition 'service_completed_successfully', got {model_dep!r}"
    )

env = api_svc.get("environment")
study_model_dir = None
if isinstance(env, dict):
    study_model_dir = env.get("STUDY_MODEL_DIR")
elif isinstance(env, list):
    for item in env:
        if isinstance(item, str) and item.startswith("STUDY_MODEL_DIR="):
            study_model_dir = item.split("=", 1)[1]
            break
if study_model_dir != "/model/bundle":
    sys.exit(
        f"study-service must set STUDY_MODEL_DIR=/model/bundle, got {study_model_dir!r}"
    )

ports = api_svc.get("ports") or []
port_ok = False
for port in ports:
    if isinstance(port, dict):
        published = str(port.get("published", ""))
        target = str(port.get("target", ""))
        host_ip = port.get("host_ip")
        protocol = port.get("protocol", "tcp")
        if (
            published == "8000"
            and target == "8000"
            and protocol == "tcp"
            and host_ip in ("127.0.0.1", None, "")
        ):
            port_ok = True
            break
    elif isinstance(port, str):
        if port in ("127.0.0.1:8000:8000", "8000:8000"):
            port_ok = True
            break
if not port_ok:
    sys.exit(f"study-service must publish host port 8000 -> container port 8000 (tcp), got {ports!r}")

print(f"Verified Compose config: student-model={model_image}")
print(f"Verified Compose config: study-service={service_image}")
PY

echo "Pulling pinned backend images anonymously via Compose..." >&2
docker compose -p "$project_name" -f "$compose_file" pull

stack_started=1
echo "Starting disposable Compose stack (${project_name})..." >&2
if ! docker compose -p "$project_name" -f "$compose_file" up -d; then
  echo "docker compose up -d failed for ${project_name}" >&2
  dump_diagnostics
  exit 1
fi

echo "Polling POST http://127.0.0.1:8000/v1/study-check-ins (timeout=${timeout_seconds}s)..." >&2
if ! python3 - "$timeout_seconds" <<'PY'
import http.client
import json
import math
import sys
import time
import urllib.error
import urllib.request

try:
    timeout_seconds = float(sys.argv[1])
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError
except ValueError:
    sys.exit(f"Invalid timeout_seconds: {sys.argv[1]!r}")

url = "http://127.0.0.1:8000/v1/study-check-ins"
payload = json.dumps(
    {
        "previous_exam_score": 73.4,
        "attendance_percentage": None,
        "study_hours_per_day": 3.42,
        "practice_tests_completed": 0,
        "revision_frequency": "Rarely",
    },
    separators=(",", ":"),
).encode("utf-8")

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
deadline = time.monotonic() + timeout_seconds
last_error = "no response received"

while time.monotonic() < deadline:
    remaining = deadline - time.monotonic()
    req_timeout = min(5.0, max(0.5, remaining))
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with opener.open(req, timeout=req_timeout) as resp:
            status = resp.status
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        body_preview = exc.read(512).decode("utf-8", errors="replace")
        last_error = f"HTTP {exc.code}: {body_preview}"
    except (
        urllib.error.URLError,
        TimeoutError,
        ConnectionError,
        http.client.HTTPException,
        OSError,
    ) as exc:
        last_error = f"{type(exc).__name__}: {exc}"
    else:
        if status != 200:
            last_error = f"HTTP {status}: {raw[:512].decode('utf-8', errors='replace')}"
        else:
            try:
                body = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                sys.exit(f"Response assertion failed: invalid JSON body: {exc}")

            if not isinstance(body, dict):
                sys.exit(f"Response assertion failed: expected JSON object, got {type(body).__name__}")

            score = body.get("estimated_exam_score")
            if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
                sys.exit(
                    f"Response assertion failed: estimated_exam_score must be a finite number, got {score!r}"
                )

            model_version = body.get("model_version")
            if not isinstance(model_version, str) or not model_version.strip():
                sys.exit(
                    f"Response assertion failed: model_version must be a nonempty string, got {model_version!r}"
                )

            recommendation = body.get("recommendation")
            if not isinstance(recommendation, dict):
                sys.exit(
                    f"Response assertion failed: recommendation must be a JSON object, got {recommendation!r}"
                )

            for field in ("action", "reason", "follow_up"):
                val = recommendation.get(field)
                if not isinstance(val, str) or not val.strip():
                    sys.exit(
                        f"Response assertion failed: recommendation.{field} must be a nonempty string, got {val!r}"
                    )

            print(
                f"Smoke check passed: HTTP 200, estimated_exam_score={score}, "
                f"model_version={model_version!r}, recommendation fields verified"
            )
            sys.exit(0)

    sleep_for = min(1.0, max(0.0, deadline - time.monotonic()))
    if sleep_for > 0:
        time.sleep(sleep_for)

sys.exit(
    f"Timed out after {timeout_seconds:g}s waiting for valid HTTP 200 prediction from {url} "
    f"(last error: {last_error})"
)
PY
then
  dump_diagnostics
  exit 1
fi
