#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "Usage: bash scripts/release/open-draft.sh <target.json> <notes.md>" >&2
  exit 2
fi

target_json="$1"
notes_md="$2"

if [ ! -f "$target_json" ]; then
  echo "Missing target.json: $target_json" >&2
  exit 1
fi
if [ ! -f "$notes_md" ]; then
  echo "Missing notes.md: $notes_md" >&2
  exit 1
fi
if [ -z "${GITHUB_REPOSITORY:-}" ]; then
  echo "GITHUB_REPOSITORY must be set" >&2
  exit 1
fi
if [ -z "${GH_TOKEN:-}" ]; then
  echo "GH_TOKEN must be set" >&2
  exit 1
fi

repo="$GITHUB_REPOSITORY"

mapfile -t meta < <(
  python3 - "$target_json" "$notes_md" <<'PY'
import json
import re
import sys
from pathlib import Path

target = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
notes = Path(sys.argv[2]).read_text(encoding="utf-8")

tag = target.get("tag", "")
sha = target.get("sha", "")
desktop = target.get("desktop", "")

if not re.fullmatch(r"v1\.0\.[1-9][0-9]*", str(tag)):
    sys.exit(f"Invalid tag in target.json: {tag!r}")
if not re.fullmatch(r"[0-9a-f]{40}", str(sha)):
    sys.exit(f"Invalid sha in target.json: {sha!r}")
if not re.fullmatch(r"ghcr\.io/[a-z0-9_.-]+/student-app@sha256:[0-9a-f]{64}", str(desktop)):
    sys.exit(f"Invalid desktop ref in target.json: {desktop!r}")

marker = f"<!-- student-performance-tracker sha={sha} desktop={desktop} -->"
if marker not in notes:
    sys.exit(f"notes.md does not contain expected provenance marker: {marker}")

print(tag)
print(sha)
print(marker)
PY
)

tag="${meta[0]}"
sha="${meta[1]}"
marker="${meta[2]}"

resolve_remote_tag() {
  local raw
  if ! raw="$(git ls-remote origin "refs/tags/${tag}" "refs/tags/${tag}^{}")"; then
    echo "Failed to look up remote tag refs/tags/${tag}" >&2
    return 1
  fi

  python3 - "$tag" "$raw" <<'PY'
import sys

tag = sys.argv[1]
raw = sys.argv[2]
direct = None
peeled = None

for line in raw.splitlines():
    line = line.strip()
    if not line:
        continue
    parts = line.split()
    if len(parts) < 2:
        continue
    obj_sha, ref = parts[0], parts[1]
    if ref == f"refs/tags/{tag}^{{}}":
        peeled = obj_sha
    elif ref == f"refs/tags/{tag}":
        direct = obj_sha

resolved = peeled or direct or ""
print(resolved)
PY
}

verify_or_create_tag() {
  local current_sha
  current_sha="$(resolve_remote_tag)"
  if [ -n "$current_sha" ]; then
    if [ "$current_sha" != "$sha" ]; then
      echo "Remote tag ${tag} points to ${current_sha}, expected ${sha}; refusing to move tag" >&2
      exit 1
    fi
    echo "Verified existing remote tag ${tag} -> ${current_sha}" >&2
    return 0
  fi

  echo "Creating lightweight tag ${tag} at ${sha}" >&2
  if ! gh api -X POST "repos/${repo}/git/refs" \
    -f "ref=refs/tags/${tag}" \
    -f "sha=${sha}" >&2; then
    echo "Tag creation returned non-zero; rereading remote ref to check final state" >&2
  fi

  current_sha="$(resolve_remote_tag)"
  if [ "$current_sha" != "$sha" ]; then
    echo "Remote tag ${tag} after create resolved to '${current_sha}', expected ${sha}" >&2
    exit 1
  fi
  echo "Confirmed remote tag ${tag} -> ${current_sha}" >&2
}

lookup_release() {
  local raw
  if ! raw="$(gh api --paginate "repos/${repo}/releases?per_page=100")"; then
    echo "Failed to list releases for ${repo}" >&2
    return 1
  fi

  python3 - "$tag" "$marker" "$raw" <<'PY'
import json
import sys

tag = sys.argv[1]
marker = sys.argv[2]
raw = sys.argv[3]

decoder = json.JSONDecoder()
pos = 0
length = len(raw)
releases = []

while pos < length:
    while pos < length and raw[pos].isspace():
        pos += 1
    if pos >= length:
        break
    chunk, pos = decoder.raw_decode(raw, pos)
    if isinstance(chunk, list):
        for item in chunk:
            if isinstance(item, list):
                releases.extend(item)
            elif isinstance(item, dict):
                releases.append(item)
    elif isinstance(chunk, dict):
        releases.append(chunk)
    else:
        sys.exit(f"Unexpected releases API JSON element: {type(chunk).__name__}")

matches = [r for r in releases if r.get("tag_name") == tag]
if len(matches) == 0:
    print("ABSENT")
    sys.exit(0)
if len(matches) > 1:
    sys.exit(f"Found {len(matches)} releases for tag {tag}; expected at most 1")

rel = matches[0]
body = rel.get("body") or ""
if marker not in body:
    sys.exit(f"Release {rel.get('id')} for tag {tag} has mismatched provenance marker")

rel_id = rel.get("id")
if not isinstance(rel_id, int) or isinstance(rel_id, bool):
    sys.exit(f"Release for tag {tag} has non-integer id: {rel_id!r}")

state = "draft" if rel.get("draft") else "public"
print(f"FOUND:{rel_id}:{state}")
PY
}

verify_or_create_tag

status_line="$(lookup_release)"
if [ "$status_line" = "ABSENT" ]; then
  echo "Creating draft release for ${tag}" >&2
  if ! gh release create "$tag" \
    --repo "$repo" \
    --verify-tag \
    --draft \
    --title "Student Performance Tracker ${tag}" \
    --notes-file "$notes_md" >&2; then
    echo "gh release create returned non-zero; rereading releases to check final state" >&2
  fi
  for _attempt in 1 2 3 4 5; do
    status_line="$(lookup_release)"
    if [[ "$status_line" == FOUND:* ]]; then
      break
    fi
    sleep 2
  done
fi

if [[ "$status_line" != FOUND:* ]]; then
  echo "Release for ${tag} not found after creation attempt" >&2
  exit 1
fi

IFS=':' read -r _ release_id release_state <<< "$status_line"

final_tag_sha="$(resolve_remote_tag)"
if [ "$final_tag_sha" != "$sha" ]; then
  echo "Remote tag ${tag} resolved to '${final_tag_sha}', expected ${sha}" >&2
  exit 1
fi

echo "Resolved ${release_state} release ID ${release_id} for ${tag}" >&2
printf '%s\n' "$release_id"
