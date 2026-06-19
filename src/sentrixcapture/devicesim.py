"""Device simulator — drives the host with the REAL wire protocol, no hardware.

Two sources:
  * replay_parquet: re-emit a real SentrixSim raw episode (sensor_id columns) as
    framed wire packets — the end-to-end "Real ≈ Sim over the wire" driver.
  * synth_stream: a self-contained generator for smoke/demos.

This is what stands in for `sentrix-glove-fw` until silicon exists; it speaks the
identical byte format (sentrix_contracts.wire), so the host path is exercised for
real and the firmware only has to match the same codec.
"""
from __future__ import annotations

from pathlib import Path

from sentrix_contracts import (Descriptor, FieldFrame, HealthFrame, MagSample,
                               SyncEdge, WireMap, encode_field, encode_health,
                               encode_sync, parse_column)


def replay_parquet(parquet_path: str | Path, desc: Descriptor, *,
                   calib_version: int = 1, strobe_period: int = 4,
                   emit_health_every: int = 200) -> bytes:
    """Re-emit a SentrixSim raw parquet as a wire byte stream (field frames +
    periodic genlock strobe edges + health frames)."""
    import pyarrow.parquet as pq

    t = pq.read_table(parquet_path)
    names = set(t.column_names)
    cols = {c: t.column(c).to_pylist() for c in t.column_names}
    n = t.num_rows
    wm = WireMap.from_descriptor(desc)
    mag_ids = wm.mag_ids
    desc_ver = _descriptor_version_handle(desc)

    ts = cols.get("t_capture_us") or cols.get("t_master_us")
    fidx = cols.get("frame_index") or list(range(n))
    trig = cols.get("trigger_id") or fidx

    out = bytearray()
    strobe_seq = 0
    for i in range(n):
        sensors = []
        for sid in mag_ids:
            bx = cols.get(f"mag.{sid}.bx_uT", [0.0] * n)[i]
            by = cols.get(f"mag.{sid}.by_uT", [0.0] * n)[i]
            bz = cols.get(f"mag.{sid}.bz_uT", [0.0] * n)[i]
            tc = cols.get(f"mag.{sid}.temp_c", [0.0] * n)[i] if f"mag.{sid}.temp_c" in names else 0.0
            sensors.append(MagSample(sid, bx, by, bz, tc))
        fr = FieldFrame(frame_id=int(fidx[i]), trigger_id=int(trig[i]),
                        t_capture_us=int(ts[i]), calib_version=calib_version,
                        descriptor_version=desc_ver, sensors=sensors)
        out += encode_field(fr, wm)
        if strobe_period and i % strobe_period == 0:
            out += encode_sync(SyncEdge(strobe_seq=strobe_seq,
                                        t_capture_us=int(ts[i]), edge="rising"))
            strobe_seq += 1
        if emit_health_every and i % emit_health_every == 0:
            out += encode_health(HealthFrame(t_capture_us=int(ts[i]), die_temp_c=42.0,
                                             supply_mv=3300, calib_version=calib_version))
    return bytes(out)


def synth_stream(desc: Descriptor, n: int = 64, *, t0: int = 0, step_us: int = 2500,
                 calib_version: int = 1) -> bytes:
    """Self-contained constant-field stream (no parquet needed)."""
    wm = WireMap.from_descriptor(desc)
    desc_ver = _descriptor_version_handle(desc)
    out = bytearray()
    for i in range(n):
        sensors = [MagSample(sid, 10.0 + j, 20.0, 30.0, 25.0)
                   for j, sid in enumerate(wm.mag_ids)]
        out += encode_field(FieldFrame(frame_id=i, trigger_id=i,
                                       t_capture_us=t0 + i * step_us,
                                       calib_version=calib_version,
                                       descriptor_version=desc_ver, sensors=sensors), wm)
    return bytes(out)


def _descriptor_version_handle(desc: Descriptor) -> int:
    """u16 numeric handle for the descriptor version (full id resolved via the
    session manifest). Deterministic from the version string."""
    return sum(ord(c) for c in desc.descriptor_version) % 65536
