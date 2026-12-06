"""Pure decision helper for classifying remote GitHub Release assets on retry."""

from __future__ import annotations

from typing import Any, Mapping


def asset_action(
    remote: Mapping[str, Any] | None,
    *,
    draft: bool,
    size: int,
    digest: str,
) -> str:
    if remote is None:
        return "upload" if draft else "fail"
    if (
        remote.get("state") == "uploaded"
        and remote.get("size") == size
        and remote.get("digest") == digest
    ):
        return "keep"
    if draft and remote.get("state") == "starter" and remote.get("size") == 0:
        return "replace_empty"
    return "fail"
