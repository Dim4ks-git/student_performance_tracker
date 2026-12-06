#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Usage: bash StudentApp/packaging/test-rpm.sh <rpm-path>" >&2
  exit 2
fi

rpm_path="$1"
if [ ! -f "$rpm_path" ]; then
  echo "RPM file not found: $rpm_path" >&2
  exit 1
fi

if [ ! -f "/.dockerenv" ] && [ ! -f "/run/.containerenv" ]; then
  echo "Refusing to run outside a disposable container" >&2
  exit 1
fi

if [ -n "$(command -v java || true)" ]; then
  echo "Expected system java to be absent before RPM install, found: $(command -v java)" >&2
  exit 1
fi

dnf -y install "$rpm_path"
dnf -y install xorg-x11-server-Xvfb xorg-x11-xauth xdotool

if [ -n "$(command -v java || true)" ]; then
  echo "Expected system java to remain absent after RPM install, found: $(command -v java)" >&2
  exit 1
fi

pkg_meta="$(rpm -q --qf '%{NAME} %{VERSION} %{RELEASE} %{ARCH}\n' studentapp)"
echo "Installed RPM metadata: ${pkg_meta}"

rpm_files="$(rpm -ql studentapp)"

find_exact_one() {
  local pattern="$1"
  local label="$2"
  local matches
  matches="$(printf '%s\n' "$rpm_files" | grep -E "$pattern" || true)"
  local count
  count="$(printf '%s\n' "$matches" | sed '/^$/d' | wc -l)"
  if [ "$count" -ne 1 ]; then
    echo "Expected exactly 1 ${label} matching ${pattern}, found ${count}:" >&2
    printf '%s\n' "$matches" >&2
    exit 1
  fi
  printf '%s' "$matches"
}

launcher="$(find_exact_one '/bin/StudentApp$' 'launcher')"
compose_file="$(find_exact_one '/backend/compose\.yaml$' 'backend Compose file')"
libjvm="$(find_exact_one '/lib/server/libjvm\.so$' 'bundled libjvm.so')"

desktop_entry=""
while IFS= read -r candidate; do
  if [ -f "$candidate" ]; then
    desktop_entry="$candidate"
    break
  fi
done < <(printf '%s\n' "$rpm_files" | grep -E '\.desktop$' || true)

if [ -z "$desktop_entry" ]; then
  echo "Expected at least one .desktop file in studentapp RPM" >&2
  exit 1
fi

for path in "$launcher" "$compose_file" "$libjvm" "$desktop_entry"; do
  if [ ! -f "$path" ]; then
    echo "Expected installed file does not exist: $path" >&2
    exit 1
  fi
done
if [ ! -x "$launcher" ]; then
  echo "Installed launcher is not executable: $launcher" >&2
  exit 1
fi

echo "Verified launcher: $launcher"
echo "Verified compose:  $compose_file"
echo "Verified libjvm:   $libjvm"
echo "Verified desktop:  $desktop_entry"

tmp_home="$(mktemp -d)"
trap 'rm -rf "$tmp_home"' EXIT

xvfb-run -a bash -euo pipefail -c '
  launcher="$1"
  tmp_home="$2"
  app_pid=""
  cleanup() {
    if [ -n "$app_pid" ] && kill -0 "$app_pid" 2>/dev/null; then
      kill "$app_pid" 2>/dev/null || true
      wait "$app_pid" 2>/dev/null || true
    fi
  }
  trap cleanup EXIT

  (
    unset JAVA_HOME
    export HOME="$tmp_home"
    cd "$tmp_home"
    exec "$launcher"
  ) &
  app_pid=$!

  win_ids="$(timeout 60s xdotool search --sync --onlyvisible --name "^Student Form$")"
  win_id="${win_ids%%$'\''\n'\''*}"
  if [ -z "$win_id" ]; then
    echo "Timed out waiting for visible Student Form window" >&2
    exit 1
  fi
  win_title="$(xdotool getwindowname "$win_id")"
  echo "Observed virtual display window ${win_id}: ${win_title}"
' _ "$launcher" "$tmp_home"
