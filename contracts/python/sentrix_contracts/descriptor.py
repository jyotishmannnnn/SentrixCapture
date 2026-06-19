"""Topology descriptor - runtime model. All spatial knowledge lives here so the
rest of the stack stays layout-agnostic. A new hardware revision is a new JSON
file, not a code change."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class Sensor:
    sensor_id: str
    sensor_type: str
    modality: str                      # magnetic | dynamics | thermal
    channels: tuple[str, ...]
    bus_id: int
    bus_kind: str
    body_region: str | None = None
    finger: str | None = None
    segment: str | None = None
    position_m: tuple[float, float, float] | None = None
    local_frame: tuple[tuple[float, float, float], ...] | None = None
    cluster_id: str | None = None
    neighbors: tuple[str, ...] = ()
    units: dict[str, str] = field(default_factory=dict)
    calibration_ref: str | None = None


@dataclass(frozen=True)
class Cluster:
    id: str
    members: tuple[str, ...]
    geometry: str | None = None
    rasterization: dict[str, Any] | None = None


@dataclass
class Descriptor:
    descriptor_version: str
    device_class: str
    modalities: tuple[str, ...]
    sensors: dict[str, Sensor]               # keyed by sensor_id, insertion-ordered
    clusters: dict[str, Cluster]
    regions: dict[str, tuple[str, ...]]
    frame: dict[str, Any]
    descriptor_hash: str | None = None
    calibration_bundle_ref: str | None = None
    _neighbor_radius_m: float | None = None

    # ---- counts (NEVER hardcode these elsewhere) -------------------------
    def ids(self, modality: str | None = None) -> list[str]:
        return [s.sensor_id for s in self.sensors.values()
                if modality is None or s.modality == modality]

    @property
    def n_mag(self) -> int:
        return len(self.ids("magnetic"))

    @property
    def n_dyn(self) -> int:
        return len(self.ids("dynamics"))

    # ---- topology queries (consumed by topology-DEPENDENT derived signals) ----
    def neighbors(self, sensor_id: str) -> list[str]:
        s = self.sensors[sensor_id]
        if s.neighbors:
            return list(s.neighbors)
        # derive from positions within radius if no explicit graph
        if s.position_m is None or self._neighbor_radius_m is None:
            return []
        out = []
        for other in self.sensors.values():
            if other.sensor_id == sensor_id or other.modality != s.modality:
                continue
            if other.position_m is None:
                continue
            if _dist(s.position_m, other.position_m) <= self._neighbor_radius_m:
                out.append(other.sensor_id)
        return out

    def cluster_of(self, sensor_id: str) -> Cluster | None:
        cid = self.sensors[sensor_id].cluster_id
        return self.clusters.get(cid) if cid else None

    def positions(self, ids: Iterable[str]) -> list[tuple[float, float, float]]:
        return [self.sensors[i].position_m for i in ids]

    def region(self, region_id: str) -> tuple[str, ...]:
        return self.regions.get(region_id, ())


def _dist(a, b) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def bundled_descriptor_path(version: str) -> Path:
    """Path to a descriptor JSON shipped with the contracts package
    (contracts/descriptors/<version>.json). The single cross-stack source of
    topology; consumed by SentrixCapture, SentrixSim, and DataEngine."""
    p = Path(__file__).resolve().parents[2] / "descriptors" / f"{version}.json"
    if not p.exists():
        raise FileNotFoundError(f"bundled descriptor not found: {p}")
    return p


def load_descriptor(path: str | Path) -> Descriptor:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    sensors: dict[str, Sensor] = {}
    for sd in raw["sensors"]:
        sensors[sd["sensor_id"]] = Sensor(
            sensor_id=sd["sensor_id"],
            sensor_type=sd["sensor_type"],
            modality=sd["modality"],
            channels=tuple(sd["channels"]),
            bus_id=sd["bus"]["id"],
            bus_kind=sd["bus"]["kind"],
            body_region=sd.get("body_region"),
            finger=sd.get("finger"),
            segment=sd.get("segment"),
            position_m=tuple(sd["position_m"]) if sd.get("position_m") else None,
            local_frame=tuple(tuple(r) for r in sd["local_frame"]) if sd.get("local_frame") else None,
            cluster_id=sd.get("cluster_id"),
            neighbors=tuple(sd.get("neighbors", ())),
            units=sd.get("units", {}),
            calibration_ref=sd.get("calibration_ref"),
        )
    clusters = {
        c["id"]: Cluster(
            id=c["id"], members=tuple(c["members"]),
            geometry=c.get("geometry"), rasterization=c.get("rasterization"),
        )
        for c in raw.get("clusters", [])
    }
    regions = {r["id"]: tuple(r["members"]) for r in raw.get("regions", [])}
    ng = raw.get("neighborhood_graph", {})
    return Descriptor(
        descriptor_version=raw["descriptor_version"],
        device_class=raw["device_class"],
        modalities=tuple(raw["modalities"]),
        sensors=sensors,
        clusters=clusters,
        regions=regions,
        frame=raw.get("frame", {}),
        descriptor_hash=raw.get("descriptor_hash"),
        calibration_bundle_ref=raw.get("calibration_bundle_ref"),
        _neighbor_radius_m=ng.get("neighbor_radius_m"),
    )
