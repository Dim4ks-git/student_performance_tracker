# syntax=docker/dockerfile:1

FROM --platform=$BUILDPLATFORM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

COPY student_model/requirements.txt ./student_model/requirements.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r student_model/requirements.txt

COPY student_model/ ./student_model/

RUN mkdir -p /out \
    && python -m compileall -q student_model \
    && python -m student_model.validate student_model/datasets/student_exam_performance_copy.csv > /tmp/validation.json \
    && python -m student_model.finalize student_model/datasets/student_exam_performance_copy.csv /tmp/validation.json /out/bundle

ARG COMPONENT_VERSION=dev
ARG COMPONENT_SHA=local
ARG COMPONENT_COMMIT_COUNT=0
ARG REPO_SHA=local
ARG GIT_REF=local
ARG RUN_NUMBER=0
ARG BUILD_DATE=""

RUN COMPONENT_VERSION="${COMPONENT_VERSION}" \
    COMPONENT_SHA="${COMPONENT_SHA}" \
    COMPONENT_COMMIT_COUNT="${COMPONENT_COMMIT_COUNT}" \
    REPO_SHA="${REPO_SHA}" \
    GIT_REF="${GIT_REF}" \
    RUN_NUMBER="${RUN_NUMBER}" \
    BUILD_DATE="${BUILD_DATE}" \
    python -c 'import datetime, json, os, platform; from pathlib import Path; out = Path("/out"); manifest = json.loads((out / "bundle" / "manifest.json").read_text(encoding="utf-8")); metadata = {"component": "student_model", "version": os.environ["COMPONENT_VERSION"], "component_sha": os.environ["COMPONENT_SHA"], "component_commit_count": int(os.environ["COMPONENT_COMMIT_COUNT"]), "repo_sha": os.environ["REPO_SHA"], "git_ref": os.environ["GIT_REF"], "run_number": int(os.environ["RUN_NUMBER"]), "built_at": os.environ["BUILD_DATE"] or datetime.datetime.now(datetime.timezone.utc).isoformat(), "python_version": platform.python_version(), "model_version": manifest["model_version"], "dataset_sha256": manifest["dataset_sha256"]}; (out / "build_metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")' \
    && cd /out \
    && find . -type f ! -name 'SHA256SUMS.txt' -print0 \
       | sort -z \
       | xargs -0 sha256sum > SHA256SUMS.txt

FROM alpine:3.21 AS runtime

LABEL org.opencontainers.image.title="student-model" \
      org.opencontainers.image.description="Verified student_model bundle init container"

WORKDIR /model

COPY --from=builder /out/bundle /model/bundle
COPY --from=builder /out/build_metadata.json /model/build_metadata.json
COPY --from=builder /out/SHA256SUMS.txt /model/SHA256SUMS.txt
COPY student_model/install-bundle.sh /usr/local/bin/install-bundle.sh

RUN chmod +x /usr/local/bin/install-bundle.sh

ENTRYPOINT ["/usr/local/bin/install-bundle.sh"]
