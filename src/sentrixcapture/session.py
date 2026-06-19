"""Session lifecycle + manifest authoring (session_manifest.schema.json)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sentrix_contracts import Descriptor, mag_columns, dyn_columns


@dataclass
class DeviceRecord:
    device_uid: str
    descriptor: Descriptor
    descriptor_hash: str
    descriptor_ref: str
    calibration_ref: str = ""
    calibration_hash: str = ""
    raw_ref: str = "raw.parquet"
    raw_mcap_ref: str = "raw.mcap"
    health_ref: str = "health.parquet"
    sync_evidence_ref: str = "sync_evidence.parquet"

    def streams(self) -> list[dict[str, Any]]:
        d = self.descriptor
        return [
            {"stream_id": "tactile_field", "payload_kind": "magnetic",
             "nominal_rate_hz": 400.0, "units": "uT", "shape": [d.n_mag, 3]},
            {"stream_id": "dynamics_accel", "payload_kind": "dynamics",
             "nominal_rate_hz": 1600.0, "units": "g", "shape": [d.n_dyn, 3]},
        ]

    def to_manifest(self) -> dict[str, Any]:
        return {
            "device_uid": self.device_uid,
            "device_class": self.descriptor.device_class,
            "descriptor_version": self.descriptor.descriptor_version,
            "descriptor_ref": self.descriptor_ref,
            "descriptor_hash": self.descriptor_hash,
            "calibration_ref": self.calibration_ref,
            "calibration_hash": self.calibration_hash,
            "raw_ref": self.raw_ref,
            "raw_mcap_ref": self.raw_mcap_ref,
            "health_ref": self.health_ref,
            "sync_evidence_ref": self.sync_evidence_ref,
            "ts_column": "t_capture_us",
            "streams": self.streams(),
        }


@dataclass
class Session:
    session_id: str
    created_utc: str
    devices: list[DeviceRecord] = field(default_factory=list)
    cameras: list[dict[str, Any]] = field(default_factory=list)
    operator: dict[str, Any] = field(default_factory=dict)
    task: dict[str, Any] = field(default_factory=dict)
    environment: dict[str, Any] = field(default_factory=dict)
    sync: dict[str, Any] = field(default_factory=dict)

    def manifest(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0",
            "session_id": self.session_id,
            "created_utc": self.created_utc,
            "capture_tool": {"name": "SentrixCapture", "version": "0.1.0"},
            "operator": self.operator,
            "task": self.task,
            "environment": self.environment,
            "devices": [d.to_manifest() for d in self.devices],
            "cameras": self.cameras,
            "sync": self.sync,
        }

    def write(self, root: str | Path) -> Path:
        root = Path(root) / f"session={self.session_id}"
        root.mkdir(parents=True, exist_ok=True)
        out = root / "manifest.json"
        out.write_text(json.dumps(self.manifest(), indent=2), encoding="utf-8")
        return out
