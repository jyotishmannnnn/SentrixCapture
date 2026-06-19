"""Decoded raw-frame dataclasses, shared by the host decoder and SentrixSim.

These mirror raw_frame.schema.json and contracts/c/sentrix_frame.h. Count-agnostic
and sensor_id-keyed: a frame carries a list of samples tagged by sensor_id; no
position, no fixed array dimension.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SCHEMA_VERSION = 1


@dataclass
class MagSample:
    sensor_id: str
    bx: float
    by: float
    bz: float
    temp_c: float | None = None
    status: int = 0


@dataclass
class DynSample:
    sensor_id: str
    ax: float
    ay: float
    az: float
    dt_us: int = 0


@dataclass
class FieldFrame:
    frame_id: int
    trigger_id: int
    t_capture_us: int
    calib_version: int
    descriptor_version: int
    sensors: list[MagSample] = field(default_factory=list)
    frame_valid: list[bool] = field(default_factory=list)
    sat_mask: list[bool] = field(default_factory=list)
    dropout_mask: list[bool] = field(default_factory=list)
    schema_version: int = SCHEMA_VERSION

    @property
    def n_mag(self) -> int:
        return len(self.sensors)


@dataclass
class DynFrame:
    frame_id: int
    t_capture_us: int
    samples: list[DynSample] = field(default_factory=list)
    frame_valid: list[bool] = field(default_factory=list)
    schema_version: int = SCHEMA_VERSION

    @property
    def n_dyn(self) -> int:
        return len(self.samples)


@dataclass
class SyncEdge:
    strobe_seq: int
    t_capture_us: int
    edge: str  # "rising" | "falling"


@dataclass
class HealthFrame:
    t_capture_us: int
    bus_errors: list[int] = field(default_factory=list)
    dropout_mask: list[bool] = field(default_factory=list)
    die_temp_c: float | None = None
    supply_mv: int | None = None
    usb_overruns: int = 0
    usb_underruns: int = 0
    buffer_highwater: int = 0
    uptime_us: int = 0
    fw_version: str = ""
    descriptor_version: int = 0
    calib_version: int = 0
