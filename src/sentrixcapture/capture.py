"""Capture orchestration: device byte stream -> decode -> record -> session manifest.

Ties the real host path together. The byte source is hardware-agnostic: a real USB
backend or the device simulator both yield wire bytes that decode identically.
Raw only (no baseline/derived); device-local timestamps; sync evidence recorded,
never reconciled (that is SentrixSync's job).
"""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from sentrix_contracts import (Descriptor, DynFrame, FieldFrame, HealthFrame,
                               SyncEdge, WireMap)

from . import descriptors, record, storage, transport
from .session import DeviceRecord, Session
from .sync_evidence import write_evidence


@dataclass
class CaptureResult:
    session_dir: Path
    manifest_path: Path
    raw_path: Path
    n_field: int
    n_sync: int
    n_health: int
    sync_evidence_path: Path | None = None
    health_path: Path | None = None
    mcap_path: Path | None = None
    n_dyn: int = 0
    extras: dict = field(default_factory=dict)


def record_session(desc: Descriptor, byte_chunks: Iterable[bytes], *,
                   out_root: str | Path, session_id: str, device_uid: str,
                   descriptor_path: str | Path, descriptor_hash: str,
                   calibration_ref: str = "", operator: dict | None = None,
                   task: dict | None = None, emit_mcap: bool = False) -> CaptureResult:
    wm = WireMap.from_descriptor(desc)
    fields: list[FieldFrame] = []
    dyns: list[DynFrame] = []
    edges: list[SyncEdge] = []
    healths: list[HealthFrame] = []
    for fr in transport.read_stream(byte_chunks, wm):
        if isinstance(fr, FieldFrame):
            fields.append(fr)
        elif isinstance(fr, DynFrame):
            dyns.append(fr)
        elif isinstance(fr, SyncEdge):
            edges.append(fr)
        elif isinstance(fr, HealthFrame):
            healths.append(fr)

    dev_dir = storage.device_dir(out_root, session_id, device_uid)
    dev_dir.mkdir(parents=True, exist_ok=True)

    raw_path = record.write_parquet(desc, fields, dev_dir / "raw.parquet",
                                    descriptor_hash=descriptor_hash)
    shutil.copyfile(descriptor_path, dev_dir / "descriptor.json")

    sync_path = None
    if edges:
        sync_path = write_evidence(edges, dev_dir / "sync_evidence.parquet")
    health_path = None
    if healths:
        health_path = _write_health(healths, dev_dir / "health.parquet")

    mcap_path = None
    if emit_mcap:
        from . import mcap_writer
        mcap_path = mcap_writer.write_mcap(
            dev_dir / "raw.mcap", fields=fields, dyns=dyns, edges=edges,
            healths=healths, descriptor=desc,
            meta={"descriptor_hash": descriptor_hash, "session_id": session_id,
                  "device_uid": device_uid})

    sess = Session(
        session_id=session_id,
        created_utc=datetime.now(timezone.utc).isoformat(),
        operator=operator or {}, task=task or {},
        devices=[DeviceRecord(
            device_uid=device_uid, descriptor=desc, descriptor_hash=descriptor_hash,
            descriptor_ref="descriptor.json", calibration_ref=calibration_ref,
            raw_ref="raw.parquet",
            raw_mcap_ref="raw.mcap" if mcap_path else "",
            sync_evidence_ref="sync_evidence.parquet" if sync_path else "",
            health_ref="health.parquet" if health_path else "")],
        sync={"method": "hardware_strobe", "strobe_master_device": device_uid,
              "evidence_refs": [f"devices/{device_uid}/sync_evidence.parquet"] if sync_path else []},
    )
    manifest_path = sess.write(out_root)
    return CaptureResult(
        session_dir=storage.session_root(out_root, session_id),
        manifest_path=manifest_path, raw_path=raw_path,
        n_field=len(fields), n_sync=len(edges), n_health=len(healths),
        sync_evidence_path=sync_path, health_path=health_path,
        mcap_path=mcap_path, n_dyn=len(dyns))


def record_replay(sim_parquet: str | Path, descriptor: str, *,
                  out_root: str | Path, session_id: str,
                  device_uid: str = "glove_sim", **kw) -> CaptureResult:
    """Replay a SentrixSim raw episode through the real wire + host path."""
    from . import devicesim
    desc_path = descriptors.descriptor_path(descriptor) \
        if not str(descriptor).endswith(".json") else Path(descriptor)
    desc = descriptors.load(str(descriptor))
    desc_hash = descriptors.compute_hash(desc_path)
    byte_stream = devicesim.replay_parquet(sim_parquet, desc)
    return record_session(desc, [byte_stream], out_root=out_root, session_id=session_id,
                          device_uid=device_uid, descriptor_path=desc_path,
                          descriptor_hash=desc_hash, **kw)


def _write_health(healths: list[HealthFrame], out: Path) -> Path:
    import pyarrow as pa
    import pyarrow.parquet as pq
    tbl = pa.table({
        "t_capture_us": [h.t_capture_us for h in healths],
        "die_temp_c": [h.die_temp_c for h in healths],
        "supply_mv": [h.supply_mv for h in healths],
        "usb_overruns": [h.usb_overruns for h in healths],
    })
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(tbl, out, compression="zstd")
    return out
