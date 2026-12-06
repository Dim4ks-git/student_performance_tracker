#!/usr/bin/env python3
"""Assemble and verify the deterministic whole-project release ZIP."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
FIXED_FILE_MODE = (stat.S_IFREG | 0o644) << 16


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_zip_member(zf: zipfile.ZipFile, member: str) -> str:
    h = hashlib.sha256()
    with zf.open(member, "r") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def first_parent_count(repo_root: Path, sha: str) -> int:
    result = subprocess.run(
        ["git", "rev-list", "--first-parent", "--count", sha],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"git rev-list --first-parent --count {sha} failed: {result.stderr.strip()}"
        )
    raw = result.stdout.strip()
    if not raw.isdigit():
        raise ValueError(f"Unexpected commit count output: {raw!r}")
    count = int(raw)
    if not (1 <= count <= 65535):
        raise ValueError(f"Commit count out of valid range 1..65535: {count}")
    return count


def list_tracked_files(repo_root: Path, sha: str) -> list[str]:
    result = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", "-z", sha],
        cwd=repo_root,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"git ls-tree failed for {sha}: {result.stderr.decode('utf-8', errors='replace').strip()}"
        )
    entries = [
        raw.decode("utf-8")
        for raw in result.stdout.split(b"\x00")
        if raw
    ]
    return entries


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build and verify deterministic student-performance-tracker-<version>.zip."
    )
    parser.add_argument("--sha", required=True, help="Full 40-character lowercase commit SHA")
    parser.add_argument("--payload", required=True, help="Directory holding the 5 verified payload files")
    parser.add_argument("--out", required=True, help="Output directory for the completed ZIP")
    args = parser.parse_args(argv)

    sha = args.sha
    if not SHA_RE.fullmatch(sha):
        raise ValueError(f"Invalid --sha value: {sha!r}")

    repo_root = Path(__file__).resolve().parents[2]
    payload_dir = Path(args.payload).resolve()
    out_dir = Path(args.out).resolve()

    if not payload_dir.is_dir():
        raise FileNotFoundError(f"Payload directory not found: {payload_dir}")

    receipt_path = payload_dir / "build.json"
    if not receipt_path.is_file():
        raise FileNotFoundError(f"Missing build.json in payload directory: {payload_dir}")

    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("schema") != 1:
        raise ValueError(f"Unsupported build.json schema: {receipt.get('schema')!r}")
    if receipt.get("repo_sha") != sha:
        raise ValueError(
            f"build.json repo_sha ({receipt.get('repo_sha')!r}) does not match --sha ({sha!r})"
        )

    expected_version = f"1.0.{first_parent_count(repo_root, sha)}"
    version = receipt.get("version")
    if version != expected_version:
        raise ValueError(
            f"build.json version ({version!r}) does not match checkout count ({expected_version!r})"
        )

    msi_name = f"StudentApp-{version}-windows-x64.msi"
    rpm_name = f"studentapp-{version}-1.x86_64.rpm"
    expected_payload = sorted(
        [
            msi_name,
            rpm_name,
            "compose.yaml",
            "build.json",
            "SHA256SUMS.txt",
        ]
    )

    actual_entries = list(payload_dir.iterdir())
    non_files = [p.name for p in actual_entries if not p.is_file()]
    if non_files:
        raise ValueError(f"Unexpected non-file entries in payload directory: {sorted(non_files)}")
    actual_names = sorted(p.name for p in actual_entries)
    if actual_names != expected_payload:
        raise ValueError(
            f"Payload directory contents mismatch.\nExpected: {expected_payload}\nActual:   {actual_names}"
        )

    tracked_files = list_tracked_files(repo_root, sha)
    reserved_conflicts = [
        p for p in tracked_files if p == "distribution" or p.startswith("distribution/")
    ]
    if reserved_conflicts:
        raise RuntimeError(
            f"Git tree already owns reserved distribution/ path(s): {reserved_conflicts[:5]}"
        )

    prefix = f"student-performance-tracker-{version}/"
    zip_name = f"student-performance-tracker-{version}.zip"
    out_dir.mkdir(parents=True, exist_ok=True)
    final_zip = out_dir / zip_name

    fd, tmp_name = tempfile.mkstemp(prefix=f".{zip_name}.", suffix=".tmp", dir=out_dir)
    os.close(fd)
    tmp_zip = Path(tmp_name)

    try:
        archive_cmd = [
            "git",
            "archive",
            "--format=zip",
            "-0",
            f"--prefix={prefix}",
            f"--output={tmp_zip}",
            sha,
        ]
        result = subprocess.run(archive_cmd, cwd=repo_root, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"git archive failed: {result.stderr.strip()}")

        with zipfile.ZipFile(tmp_zip, mode="a") as zf:
            for basename in expected_payload:
                info = zipfile.ZipInfo(
                    filename=f"{prefix}distribution/{basename}",
                    date_time=FIXED_ZIP_TIME,
                )
                info.compress_type = zipfile.ZIP_STORED
                info.create_system = 3
                info.external_attr = FIXED_FILE_MODE
                zf.writestr(info, (payload_dir / basename).read_bytes(), compress_type=zipfile.ZIP_STORED)

        os.replace(tmp_zip, final_zip)
    except Exception:
        tmp_zip.unlink(missing_ok=True)
        raise

    # Reopen and thoroughly verify the published ZIP
    with zipfile.ZipFile(final_zip, mode="r") as zf:
        bad_member = zf.testzip()
        if bad_member is not None:
            raise RuntimeError(f"Corrupted ZIP member detected: {bad_member}")

        file_members = [name for name in zf.namelist() if not name.endswith("/")]
        if len(file_members) != len(set(file_members)):
            raise RuntimeError("Duplicate file entries found in generated ZIP")

        repo_members: list[str] = []
        dist_members: list[str] = []
        for member in file_members:
            if not member.startswith(prefix):
                raise RuntimeError(f"ZIP entry missing expected prefix {prefix!r}: {member!r}")
            rel = member[len(prefix) :]
            if rel.startswith("distribution/"):
                dist_members.append(rel)
            else:
                repo_members.append(rel)

        if sorted(repo_members) != sorted(tracked_files):
            missing = sorted(set(tracked_files) - set(repo_members))
            extra = sorted(set(repo_members) - set(tracked_files))
            raise RuntimeError(
                f"Archived tracked tree mismatch: missing={missing[:5]}, extra={extra[:5]}"
            )

        expected_dist = sorted(f"distribution/{b}" for b in expected_payload)
        if sorted(dist_members) != expected_dist:
            raise RuntimeError(
                f"Archived distribution/ mismatch: expected={expected_dist}, actual={sorted(dist_members)}"
            )

        for installer_name in (msi_name, rpm_name):
            expected_hash = sha256_file(payload_dir / installer_name)
            archived_hash = sha256_zip_member(zf, f"{prefix}distribution/{installer_name}")
            if archived_hash != expected_hash:
                raise RuntimeError(
                    f"Hash mismatch for archived {installer_name}: {archived_hash} != {expected_hash}"
                )

    print(
        f"Verified {final_zip} ({len(file_members)} files: "
        f"{len(repo_members)} tracked + {len(dist_members)} distribution)"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
