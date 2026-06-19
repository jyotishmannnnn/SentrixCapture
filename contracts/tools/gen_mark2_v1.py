"""Generate the canonical Mark2_v1 topology descriptor FROM SentrixSim's own
build_topology, so the shared descriptor is geometrically byte-faithful to the
simulator (guarantees value-identical migration). Run once with the shared venv:

    python contracts/tools/gen_mark2_v1.py

Overwrites contracts/descriptors/Mark2_v1.json.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sentrixsim.params import ParameterRegistry
from sentrixsim.topology import build_topology

SIM = Path(__file__).resolve().parents[3] / "SentrixSim"
OUT = Path(__file__).resolve().parents[1] / "descriptors" / "Mark2_v1.json"

_GEOM = {"quad": "quad", "triangle": "triangle", "pair": "pair", "coarse_grid": "grid"}
_TYPE = {"bmm350": "BMM350", "lis2dtw12": "LIS2DW12"}


def main() -> None:
    reg = ParameterRegistry.load(SIM / "configs" / "parameters.yaml")
    topo = build_topology(SIM / "configs" / "topology_layoutB.yaml", reg)

    fingers_in_order: list[str] = []
    bmm_by_finger: dict[str, list[str]] = {}
    for s in topo.bmm_sites:
        if s.finger not in fingers_in_order:
            fingers_in_order.append(s.finger)
        bmm_by_finger.setdefault(s.finger, []).append(s.sensor_id)
    bus_of = {f: i for i, f in enumerate(fingers_in_order)}

    sensors = []
    for s in topo.sites:  # sid order == simulator stream order
        is_palm = s.finger == "palm"
        if s.kind == "bmm350":
            chan, units, neigh = ["bx", "by", "bz"], {"b": "uT"}, \
                [x for x in bmm_by_finger[s.finger] if x != s.sensor_id]
            modality = "magnetic"
        else:
            chan, units, neigh = ["ax", "ay", "az", "temp"], {"a": "g", "temp": "degC"}, []
            modality = "dynamics"
        sensors.append({
            "sensor_id": s.sensor_id,
            "sensor_type": _TYPE[s.kind],
            "modality": modality,
            "channels": chan,
            "units": units,
            "bus": {"id": bus_of[s.finger], "kind": "i3c", "address": "dynamic"},
            "body_region": "palm" if is_palm else "fingertip",
            "finger": None if is_palm else s.finger,
            "segment": None if is_palm else "distal",
            "position_m": [round(float(c) / 1000.0, 9) for c in s.position_mm],
            "local_frame": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
            "cluster_id": s.finger,
            "neighbors": neigh,
            "calibration_ref": s.sensor_id,
        })

    clusters = []
    for f in fingers_in_order:
        role = next(s.role for s in topo.bmm_sites if s.finger == f)
        clusters.append({
            "id": f,
            "members": bmm_by_finger[f],
            "geometry": _GEOM.get(role, "irregular"),
        })

    desc = {
        "schema_version": "1.0",
        "descriptor_version": "Mark2_v1",
        "descriptor_hash": "sha256:" + "0" * 64,
        "device_class": "glove",
        "body": {"kind": "human_hand_right", "notes": "Layout B; generated from SentrixSim build_topology"},
        "frame": {"origin": "wrist_hub",
                  "axes": {"x": "ulnar_to_radial", "y": "proximal_to_distal", "z": "dorsal_to_palmar"},
                  "units": "m"},
        "modalities": ["magnetic", "dynamics"],
        "neighborhood_graph": {"neighbor_radius_m": 0.006},
        "calibration_bundle_ref": "calib/Mark2_v1_unit-PLACEHOLDER.json",
        "clusters": clusters,
        "regions": [
            {"id": "fingertips_all",
             "members": [s["sensor_id"] for s in sensors
                         if s["body_region"] == "fingertip" and s["modality"] == "magnetic"]},
            {"id": "palm",
             "members": [s["sensor_id"] for s in sensors if s["body_region"] == "palm"]},
        ],
        "sensors": sensors,
    }

    body = {k: v for k, v in desc.items() if k != "descriptor_hash"}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    desc["descriptor_hash"] = "sha256:" + hashlib.sha256(canon).hexdigest()

    OUT.write_text(json.dumps(desc, indent=2), encoding="utf-8")
    n_mag = sum(1 for s in sensors if s["modality"] == "magnetic")
    n_dyn = sum(1 for s in sensors if s["modality"] == "dynamics")
    print(f"wrote {OUT}  n_mag={n_mag} n_dyn={n_dyn} hash={desc['descriptor_hash'][:19]}")


if __name__ == "__main__":
    main()
