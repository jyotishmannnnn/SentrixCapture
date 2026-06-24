"""CAPMCAP-1 — MCAP writer for the host capture path.

Serializes decoded raw frames (the same `FieldFrame` / `DynFrame` / `SyncEdge` /
`HealthFrame` the wire codec produces) into a self-describing MCAP log, using the
ecosystem channel convention:

  * tactile_field   - BMM350 field frames (per-sensor bx/by/bz [+ die temp])
  * dynamics_accel  - LIS2DW12 acceleration frames (per-sensor ax/ay/az)
  * sync_strobe     - hardware sync edges (strobe_seq + edge)
  * health          - device health/telemetry frames

Messages are JSON with JSON-Schema-declared channels; `log_time` is the device
hub clock in nanoseconds (`t_capture_us * 1000`). Timestamps are device-local and
un-corrected (synchronization is SentrixSync's job). `mcap` is an optional
dependency, imported lazily.

Note: `dynamics_temp` (a separate per-sensor temperature stream) is intentionally
absent — Capture's `DynSample` carries no temperature; BMM350 die temperature, when
present, rides inside `tactile_field` as `temp_c`.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Sequence

from sentrix_contracts import DynFrame, FieldFrame, HealthFrame, SyncEdge

_TACTILE_SCHEMA = {
    "type": "object",
    "properties": {
        "t_us": {"type": "integer"},
        "frame_id": {"type": "integer"},
        "trigger_id": {"type": "integer"},
        "sensor_ids": {"type": "array", "items": {"type": "string"}},
        "B_uT": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
        "temp_c": {"type": "array", "items": {"type": ["number", "null"]}},
        "valid": {"type": "array", "items": {"type": "boolean"}},
        "saturated": {"type": "boolean"},
        "descriptor_version": {"type": "integer"},
        "calib_version": {"type": "integer"},
    },
}
_ACCEL_SCHEMA = {
    "type": "object",
    "properties": {
        "t_us": {"type": "integer"},
        "frame_id": {"type": "integer"},
        "sensor_ids": {"type": "array", "items": {"type": "string"}},
        "accel_g": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}},
        "dt_us": {"type": "array", "items": {"type": "integer"}},
        "valid": {"type": "array", "items": {"type": "boolean"}},
    },
}
_SYNC_SCHEMA = {
    "type": "object",
    "properties": {
        "t_us": {"type": "integer"},
        "strobe_seq": {"type": "integer"},
        "edge": {"type": "string"},
    },
}
_HEALTH_SCHEMA = {
    "type": "object",
    "properties": {
        "t_us": {"type": "integer"},
        "die_temp_c": {"type": ["number", "null"]},
        "supply_mv": {"type": ["integer", "null"]},
        "usb_overruns": {"type": "integer"},
        "usb_underruns": {"type": "integer"},
        "buffer_highwater": {"type": "integer"},
        "uptime_us": {"type": "integer"},
        "bus_errors": {"type": "array", "items": {"type": "integer"}},
        "dropout_mask": {"type": "array", "items": {"type": "boolean"}},
        "fw_version": {"type": "string"},
        "descriptor_version": {"type": "integer"},
        "calib_version": {"type": "integer"},
    },
}

CHANNELS = ("tactile_field", "dynamics_accel", "sync_strobe", "health")


def _ns(t_us: int) -> int:
    return int(t_us) * 1000


def _field_msg(fr: FieldFrame) -> dict:
    return {
        "t_us": int(fr.t_capture_us),
        "frame_id": int(fr.frame_id),
        "trigger_id": int(fr.trigger_id),
        "sensor_ids": [s.sensor_id for s in fr.sensors],
        "B_uT": [[float(s.bx), float(s.by), float(s.bz)] for s in fr.sensors],
        "temp_c": [None if s.temp_c is None else float(s.temp_c) for s in fr.sensors],
        "valid": [bool(v) for v in (fr.frame_valid or [True] * len(fr.sensors))],
        "saturated": bool(any(fr.sat_mask)) if fr.sat_mask else False,
        "descriptor_version": int(fr.descriptor_version),
        "calib_version": int(fr.calib_version),
    }


def _dyn_msg(fr: DynFrame) -> dict:
    return {
        "t_us": int(fr.t_capture_us),
        "frame_id": int(fr.frame_id),
        "sensor_ids": [s.sensor_id for s in fr.samples],
        "accel_g": [[float(s.ax), float(s.ay), float(s.az)] for s in fr.samples],
        "dt_us": [int(s.dt_us) for s in fr.samples],
        "valid": [bool(v) for v in (fr.frame_valid or [True] * len(fr.samples))],
    }


def _sync_msg(e: SyncEdge) -> dict:
    return {"t_us": int(e.t_capture_us), "strobe_seq": int(e.strobe_seq), "edge": str(e.edge)}


def _health_msg(h: HealthFrame) -> dict:
    return {
        "t_us": int(h.t_capture_us),
        "die_temp_c": None if h.die_temp_c is None else float(h.die_temp_c),
        "supply_mv": None if h.supply_mv is None else int(h.supply_mv),
        "usb_overruns": int(h.usb_overruns),
        "usb_underruns": int(h.usb_underruns),
        "buffer_highwater": int(h.buffer_highwater),
        "uptime_us": int(h.uptime_us),
        "bus_errors": [int(x) for x in (h.bus_errors or [])],
        "dropout_mask": [bool(x) for x in (h.dropout_mask or [])],
        "fw_version": str(h.fw_version),
        "descriptor_version": int(h.descriptor_version),
        "calib_version": int(h.calib_version),
    }


def write_mcap(out_path: str | Path, *,
               fields: Sequence[FieldFrame] = (),
               dyns: Sequence[DynFrame] = (),
               edges: Sequence[SyncEdge] = (),
               healths: Sequence[HealthFrame] = (),
               descriptor=None, meta: dict | None = None) -> Path:
    """Write decoded frames to an MCAP log. All four channels are registered
    (self-describing) even when a stream is empty. Returns the output path.

    Requires the optional `mcap` dependency (install ``sentrixcapture[mcap]``).
    """
    try:
        from mcap.writer import Writer
    except ImportError as e:  # pragma: no cover - environment-dependent
        raise ImportError(
            "write_mcap requires the optional 'mcap' dependency "
            "(install sentrixcapture[mcap])") from e

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with open(out_path, "wb") as fh:
        w = Writer(fh)
        w.start()

        def reg(topic: str, schema: dict) -> int:
            sid = w.register_schema(name=topic, encoding="jsonschema",
                                    data=json.dumps(schema).encode())
            return w.register_channel(topic=topic, message_encoding="json", schema_id=sid)

        ch = {
            "tactile_field": reg("tactile_field", _TACTILE_SCHEMA),
            "dynamics_accel": reg("dynamics_accel", _ACCEL_SCHEMA),
            "sync_strobe": reg("sync_strobe", _SYNC_SCHEMA),
            "health": reg("health", _HEALTH_SCHEMA),
        }

        md = dict(meta or {})
        if descriptor is not None:
            md.setdefault("descriptor_version", str(descriptor.descriptor_version))
            if descriptor.descriptor_hash:
                md.setdefault("descriptor_hash", str(descriptor.descriptor_hash))
        md.setdefault("tool", "SentrixCapture")
        w.add_metadata("sentrixcapture", {k: str(v) for k, v in md.items()})

        def emit(topic: str, frame, builder) -> None:
            data = json.dumps(builder(frame)).encode()
            ns = _ns(frame.t_capture_us)
            w.add_message(ch[topic], log_time=ns, publish_time=ns, data=data)

        for fr in fields:
            emit("tactile_field", fr, _field_msg)
        for fr in dyns:
            emit("dynamics_accel", fr, _dyn_msg)
        for e in edges:
            emit("sync_strobe", e, _sync_msg)
        for h in healths:
            emit("health", h, _health_msg)

        w.finish()
    return out_path


def write_mcap_from_frames(frames: Iterable, out_path: str | Path, *,
                           descriptor=None, meta: dict | None = None) -> Path:
    """Convenience: split a mixed decoded-frame stream (as produced by
    ``transport.read_stream`` / ``iter_frames``) by type and write the MCAP."""
    fields: list[FieldFrame] = []
    dyns: list[DynFrame] = []
    edges: list[SyncEdge] = []
    healths: list[HealthFrame] = []
    for fr in frames:
        if isinstance(fr, FieldFrame):
            fields.append(fr)
        elif isinstance(fr, DynFrame):
            dyns.append(fr)
        elif isinstance(fr, SyncEdge):
            edges.append(fr)
        elif isinstance(fr, HealthFrame):
            healths.append(fr)
    return write_mcap(out_path, fields=fields, dyns=dyns, edges=edges,
                      healths=healths, descriptor=descriptor, meta=meta)
