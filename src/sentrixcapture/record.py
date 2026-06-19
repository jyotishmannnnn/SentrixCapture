"""Raw recording: decoded frames -> raw.parquet, byte-compatible with SentrixSim.

Columns are generated FROM THE DESCRIPTOR (sentrix_contracts.columns), never
hardcoded. Raw absolute field only - no baseline subtraction, no derived signals.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from sentrix_contracts import Descriptor, FieldFrame, column_for, mag_columns, dyn_columns


def build_table_columns(desc: Descriptor) -> list[str]:
    """Full ordered column list for raw.parquet given a descriptor."""
    base = ["t_capture_us", "frame_index", "trigger_id"]
    payload = mag_columns(desc) + dyn_columns(desc)
    valid = [f"{s.sensor_id}.valid" for s in desc.sensors.values()]
    tail = ["sat_any", "dropout_any", "calib_version", "descriptor_version"]
    return base + payload + valid + tail


def field_frames_to_arrays(desc: Descriptor, frames: Iterable[FieldFrame]) -> dict[str, list]:
    """Project field frames into a column->values dict. Dynamics columns are left
    for a separate join (recorded at native rate in MCAP); here filled NaN unless
    a co-sampled dyn value is supplied upstream."""
    cols = {c: [] for c in build_table_columns(desc)}
    for fr in frames:
        by_id = {s.sensor_id: s for s in fr.sensors}
        cols["t_capture_us"].append(fr.t_capture_us)
        cols["frame_index"].append(fr.frame_id)
        cols["trigger_id"].append(fr.trigger_id)
        cols["calib_version"].append(fr.calib_version)
        cols["descriptor_version"].append(desc.descriptor_version)
        sat_any = bool(any(fr.sat_mask)) if fr.sat_mask else False
        drop_any = bool(any(fr.dropout_mask)) if fr.dropout_mask else False
        cols["sat_any"].append(sat_any)
        cols["dropout_any"].append(drop_any)
        for s in desc.sensors.values():
            if s.modality == "magnetic":
                samp = by_id.get(s.sensor_id)
                cols[column_for(s.sensor_id, "bx")].append(samp.bx if samp else float("nan"))
                cols[column_for(s.sensor_id, "by")].append(samp.by if samp else float("nan"))
                cols[column_for(s.sensor_id, "bz")].append(samp.bz if samp else float("nan"))
                if "temp" in s.channels:
                    cols[column_for(s.sensor_id, "temp")].append(
                        (samp.temp_c if samp and samp.temp_c is not None else float("nan")))
                cols[f"{s.sensor_id}.valid"].append(samp is not None)
            elif s.modality == "dynamics":
                # placeholder; dynamics joined separately (native rate in MCAP)
                for ch in ("ax", "ay", "az"):
                    cols[column_for(s.sensor_id, ch)].append(float("nan"))
                if "temp" in s.channels:
                    cols[f"dyn.{s.sensor_id}.temp_c"].append(float("nan"))
                cols[f"{s.sensor_id}.valid"].append(True)
    return cols


def write_parquet(desc: Descriptor, frames: Iterable[FieldFrame], out: str | Path,
                  descriptor_hash: str = "", calib_hash: str = "") -> Path:
    import pyarrow as pa
    import pyarrow.parquet as pq

    import json
    cols = field_frames_to_arrays(desc, list(frames))
    table = pa.table(cols)
    bmm_ids = [s.sensor_id for s in desc.sensors.values() if s.modality == "magnetic"]
    lis_ids = [s.sensor_id for s in desc.sensors.values() if s.modality == "dynamics"]
    # sentrix_capture_meta is a JSON blob carrying the per-modality sensor order, so
    # DataEngine's self-describing resolver and SentrixSync's adapter both resolve
    # this artifact exactly like SentrixSim output (the Real ~= Sim contract).
    meta = {
        b"sentrix_capture_meta": json.dumps({
            "tool": "SentrixCapture", "version": "0.1.0",
            "descriptor_version": desc.descriptor_version,
            "descriptor_hash": descriptor_hash,
            "bmm_sensor_ids": bmm_ids, "lis_sensor_ids": lis_ids,
        }).encode(),
        b"sentrix_descriptor_version": desc.descriptor_version.encode(),
        b"sentrix_descriptor_hash": descriptor_hash.encode(),
        b"sentrix_calib_hash": calib_hash.encode(),
        b"ts_column": b"t_capture_us",
    }
    table = table.replace_schema_metadata(meta)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, out, compression="zstd")
    return out
