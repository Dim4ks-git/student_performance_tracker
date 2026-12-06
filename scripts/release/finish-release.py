#!/usr/bin/env python3
"""Verify release assets, resume draft uploads safely, and publish the GitHub Release."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from asset_state import asset_action

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
TAG_RE = re.compile(r"^v(1\.0\.[1-9][0-9]*)$")
DESKTOP_RE = re.compile(r"^ghcr\.io/[a-z0-9_.-]+/student-app@sha256:[0-9a-f]{64}$")
ID_RE = re.compile(r"^[0-9]+$")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return f"sha256:{h.hexdigest()}"


def parse_json_stream(raw: str) -> Any:
    decoder = json.JSONDecoder()
    pos = 0
    length = len(raw)
    chunks: list[Any] = []
    while pos < length:
        while pos < length and raw[pos].isspace():
            pos += 1
        if pos >= length:
            break
        obj, pos = decoder.raw_decode(raw, pos)
        chunks.append(obj)
    if len(chunks) == 0:
        raise RuntimeError("Empty JSON response from gh CLI")
    if len(chunks) == 1:
        return chunks[0]
    merged: list[Any] = []
    for chunk in chunks:
        if isinstance(chunk, list):
            merged.extend(chunk)
        else:
            merged.append(chunk)
    return merged


def run_gh(
    args: list[str], *, timeout: float | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gh", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def fetch_release(repo: str, release_id: str, *, tag: str, marker: str) -> dict[str, Any]:
    res = run_gh(["api", f"repos/{repo}/releases/{release_id}"])
    if res.returncode != 0:
        raise RuntimeError(
            f"Failed to fetch release {release_id}: {res.stderr.strip() or res.stdout.strip()}"
        )
    data = json.loads(res.stdout)
    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected release JSON type: {type(data).__name__}")
    if data.get("tag_name") != tag:
        raise RuntimeError(
            f"Release {release_id} tag_name {data.get('tag_name')!r} != expected {tag!r}"
        )
    body = data.get("body") or ""
    if marker not in body:
        raise RuntimeError(f"Release {release_id} body is missing expected provenance marker")
    if not isinstance(data.get("draft"), bool):
        raise RuntimeError(f"Release {release_id} has non-boolean draft field: {data.get('draft')!r}")
    return data


def fetch_assets(
    repo: str, release_id: str, expected_names: set[str]
) -> dict[str, dict[str, Any]]:
    res = run_gh(["api", "--paginate", f"repos/{repo}/releases/{release_id}/assets?per_page=100"])
    if res.returncode != 0:
        raise RuntimeError(
            f"Failed to list assets for release {release_id}: {res.stderr.strip() or res.stdout.strip()}"
        )
    parsed = parse_json_stream(res.stdout)
    assets: list[dict[str, Any]] = []
    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, list):
                assets.extend(item)
            elif isinstance(item, dict):
                assets.append(item)
    else:
        raise RuntimeError(f"Unexpected assets JSON type: {type(parsed).__name__}")

    by_name: dict[str, dict[str, Any]] = {}
    for asset in assets:
        name = asset.get("name")
        if not isinstance(name, str) or not name:
            raise RuntimeError(f"Remote asset missing valid name: {asset!r}")
        if name in by_name:
            raise RuntimeError(f"Duplicate remote asset name found on release {release_id}: {name!r}")
        if name not in expected_names:
            raise RuntimeError(f"Unexpected extra remote asset on release {release_id}: {name!r}")
        by_name[name] = asset
    return by_name


def delete_asset(repo: str, asset_id: int) -> None:
    res = run_gh(["api", "-X", "DELETE", f"repos/{repo}/releases/assets/{asset_id}"])
    if res.returncode != 0:
        raise RuntimeError(
            f"Failed to delete empty placeholder asset {asset_id}: {res.stderr.strip() or res.stdout.strip()}"
        )


def upload_asset_once(repo: str, tag: str, file_path: Path, timeout: float) -> tuple[bool, str]:
    try:
        res = run_gh(
            ["release", "upload", tag, str(file_path), "--repo", repo],
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return False, "upload timed out"
    if res.returncode != 0:
        return False, res.stderr.strip() or res.stdout.strip() or f"exit {res.returncode}"
    return True, ""


def read_release_tip_sha(repo: str) -> str:
    res = run_gh(["api", f"repos/{repo}/git/ref/heads/release"])
    if res.returncode != 0:
        raise RuntimeError(
            f"Failed to read refs/heads/release: {res.stderr.strip() or res.stdout.strip()}"
        )
    data = json.loads(res.stdout)
    tip_sha = (data.get("object") or {}).get("sha")
    if not isinstance(tip_sha, str) or not SHA_RE.fullmatch(tip_sha):
        raise RuntimeError(f"Invalid refs/heads/release tip SHA: {tip_sha!r}")
    return tip_sha


def verify_local_assets(
    public_dir: Path, expected_assets: dict[str, str], version: str
) -> dict[str, dict[str, Any]]:
    required_names = {
        f"StudentApp-{version}-windows-x64.msi",
        f"studentapp-{version}-1.x86_64.rpm",
        f"student-performance-tracker-{version}.zip",
    }
    if set(expected_assets.keys()) != required_names:
        raise ValueError(
            f"target.json assets mismatch: expected {sorted(required_names)}, got {sorted(expected_assets.keys())}"
        )

    if not public_dir.is_dir():
        raise FileNotFoundError(f"Public asset directory not found: {public_dir}")

    entries = list(public_dir.iterdir())
    non_files = [p.name for p in entries if not p.is_file()]
    if non_files:
        raise ValueError(f"Unexpected non-file entries in {public_dir}: {sorted(non_files)}")

    actual_names = {p.name for p in entries}
    if actual_names != required_names:
        raise ValueError(
            f"Local public directory files mismatch: expected {sorted(required_names)}, got {sorted(actual_names)}"
        )

    local_info: dict[str, dict[str, Any]] = {}
    for name in sorted(required_names):
        expected_digest = expected_assets[name]
        if not isinstance(expected_digest, str) or not DIGEST_RE.fullmatch(expected_digest):
            raise ValueError(f"Invalid expected digest for {name}: {expected_digest!r}")
        path = public_dir / name
        actual_digest = sha256_file(path)
        if actual_digest != expected_digest:
            raise ValueError(
                f"Local hash mismatch for {name}: {actual_digest} != {expected_digest}"
            )
        size = path.stat().st_size
        if size <= 0:
            raise ValueError(f"Local asset {name} is empty")
        local_info[name] = {"path": path, "size": size, "digest": actual_digest}
    return local_info


def classify_all(
    local_info: dict[str, dict[str, Any]],
    remote_map: dict[str, dict[str, Any]],
    *,
    draft: bool,
) -> dict[str, str]:
    decisions: dict[str, str] = {}
    for name in sorted(local_info.keys()):
        info = local_info[name]
        decisions[name] = asset_action(
            remote_map.get(name),
            draft=draft,
            size=info["size"],
            digest=info["digest"],
        )
    return decisions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify/upload GitHub Release assets safely and publish when complete."
    )
    parser.add_argument("--id", required=True, help="Numeric GitHub Release ID")
    parser.add_argument("--target", required=True, help="Path to target.json")
    parser.add_argument("--dir", required=True, help="Path to public/ asset directory")
    args = parser.parse_args(argv)

    release_id = args.id
    if not ID_RE.fullmatch(release_id):
        raise ValueError(f"Invalid --id value: {release_id!r}")

    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if not repo or "/" not in repo:
        raise ValueError("GITHUB_REPOSITORY must be set to owner/repo")
    if not os.environ.get("GH_TOKEN"):
        raise ValueError("GH_TOKEN must be set")

    upload_timeout = float(os.environ.get("FINISH_RELEASE_UPLOAD_TIMEOUT", "300"))

    target_path = Path(args.target).resolve()
    target = json.loads(target_path.read_text(encoding="utf-8"))
    tag = target.get("tag", "")
    sha = target.get("sha", "")
    desktop = target.get("desktop", "")
    expected_assets = target.get("assets")

    tag_match = TAG_RE.fullmatch(str(tag))
    if not tag_match:
        raise ValueError(f"Invalid tag in target.json: {tag!r}")
    version = tag_match.group(1)
    if not SHA_RE.fullmatch(str(sha)):
        raise ValueError(f"Invalid sha in target.json: {sha!r}")
    if not DESKTOP_RE.fullmatch(str(desktop)):
        raise ValueError(f"Invalid desktop ref in target.json: {desktop!r}")
    if not isinstance(expected_assets, dict):
        raise ValueError("target.json missing assets object")

    marker = f"<!-- student-performance-tracker sha={sha} desktop={desktop} -->"
    local_info = verify_local_assets(Path(args.dir).resolve(), expected_assets, version)
    expected_names = set(local_info.keys())

    release = fetch_release(repo, release_id, tag=tag, marker=marker)
    is_draft = bool(release["draft"])
    remote_map = fetch_assets(repo, release_id, expected_names)

    # Classify the complete set before performing any mutation
    decisions = classify_all(local_info, remote_map, draft=is_draft)
    failed = {name: act for name, act in decisions.items() if act == "fail"}
    if failed:
        raise RuntimeError(
            f"Aborting before any mutation due to failed asset classification (draft={is_draft}): {failed}"
        )

    if not is_draft:
        print(
            f"Release {release_id} ({tag}) is already public with all 3 assets matching; no writes needed.",
            file=sys.stderr,
        )
        for name in sorted(expected_names):
            url = remote_map[name].get("browser_download_url")
            if not isinstance(url, str) or not url:
                raise RuntimeError(f"Published asset {name} missing browser_download_url")
            print(url)
        return 0

    for name in sorted(expected_names):
        action = decisions[name]
        info = local_info[name]
        if action == "keep":
            print(f"Keeping matching uploaded asset: {name}", file=sys.stderr)
            continue

        if action == "replace_empty":
            placeholder_id = remote_map[name].get("id")
            if not isinstance(placeholder_id, int):
                raise RuntimeError(f"Empty placeholder {name} missing numeric id")
            print(f"Deleting empty placeholder {name} (id={placeholder_id})", file=sys.stderr)
            delete_asset(repo, placeholder_id)

        print(f"Uploading asset: {name}", file=sys.stderr)
        ok, reason = upload_asset_once(repo, tag, info["path"], upload_timeout)
        if not ok:
            print(
                f"Upload call for {name} did not complete cleanly ({reason}); rereading remote state",
                file=sys.stderr,
            )
            reread_rel = fetch_release(repo, release_id, tag=tag, marker=marker)
            reread_assets = fetch_assets(repo, release_id, expected_names)
            reread_action = asset_action(
                reread_assets.get(name),
                draft=bool(reread_rel["draft"]),
                size=info["size"],
                digest=info["digest"],
            )
            if reread_action == "keep":
                print(f"Reread confirmed {name} uploaded successfully remotely.", file=sys.stderr)
                continue
            if reread_action == "replace_empty":
                placeholder_id = reread_assets[name].get("id")
                if not isinstance(placeholder_id, int):
                    raise RuntimeError(f"Empty placeholder {name} missing numeric id on retry")
                delete_asset(repo, placeholder_id)
            elif reread_action != "upload":
                raise RuntimeError(
                    f"Cannot recover upload of {name}; remote classification is {reread_action!r}"
                )

            print(f"Retrying upload once for {name}", file=sys.stderr)
            ok_retry, reason_retry = upload_asset_once(repo, tag, info["path"], upload_timeout)
            if not ok_retry:
                reread_rel2 = fetch_release(repo, release_id, tag=tag, marker=marker)
                reread_assets2 = fetch_assets(repo, release_id, expected_names)
                if (
                    asset_action(
                        reread_assets2.get(name),
                        draft=bool(reread_rel2["draft"]),
                        size=info["size"],
                        digest=info["digest"],
                    )
                    != "keep"
                ):
                    raise RuntimeError(f"Retry upload failed for {name}: {reason_retry}")

    # Reread release and all assets before publishing
    release = fetch_release(repo, release_id, tag=tag, marker=marker)
    remote_map = fetch_assets(repo, release_id, expected_names)
    post_decisions = classify_all(local_info, remote_map, draft=bool(release["draft"]))
    if any(act != "keep" for act in post_decisions.values()):
        raise RuntimeError(f"Assets incomplete after upload pass: {post_decisions}")

    if release["draft"]:
        tip_sha = read_release_tip_sha(repo)
        make_latest = "true" if tip_sha == sha else "false"
        print(
            f"Publishing draft release {release_id} ({tag}, make_latest={make_latest})",
            file=sys.stderr,
        )
        patch_res = run_gh(
            [
                "api",
                "-X",
                "PATCH",
                f"repos/{repo}/releases/{release_id}",
                "-F",
                "draft=false",
                "-f",
                f"make_latest={make_latest}",
            ]
        )
        if patch_res.returncode != 0:
            print(
                f"PATCH release {release_id} returned non-zero ({patch_res.stderr.strip()}); rereading final state",
                file=sys.stderr,
            )

    # Final verification reread
    final_release = fetch_release(repo, release_id, tag=tag, marker=marker)
    if final_release["draft"] is not False:
        raise RuntimeError(f"Release {release_id} is still a draft after publish")
    final_assets = fetch_assets(repo, release_id, expected_names)
    final_decisions = classify_all(local_info, final_assets, draft=False)
    if any(act != "keep" for act in final_decisions.values()):
        raise RuntimeError(f"Final published release asset verification failed: {final_decisions}")

    for name in sorted(expected_names):
        url = final_assets[name].get("browser_download_url")
        if not isinstance(url, str) or not url:
            raise RuntimeError(f"Published asset {name} missing browser_download_url")
        print(url)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
