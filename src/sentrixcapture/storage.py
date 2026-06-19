"""On-disk layout helpers (see docs/STORAGE_LAYOUT.md)."""
from __future__ import annotations

from pathlib import Path


def session_root(out_root: str | Path, session_id: str) -> Path:
    return Path(out_root) / f"session={session_id}"


def device_dir(out_root: str | Path, session_id: str, device_uid: str) -> Path:
    return session_root(out_root, session_id) / "devices" / device_uid


def camera_dir(out_root: str | Path, session_id: str, cam_id: str) -> Path:
    return session_root(out_root, session_id) / "cameras" / cam_id
