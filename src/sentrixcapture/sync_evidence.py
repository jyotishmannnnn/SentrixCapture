"""Collect strobe edges (and optional shared-event markers) -> sync_evidence.parquet.

This is the evidence SentrixSync consumes (HARDWARE_PTP / SHARED_EVENT). Capture
records edges with device-local t_capture_us; it does NOT reconcile clocks.
"""
from __future__ import annotations

from pathlib import Path

from sentrix_contracts import SyncEdge


def write_evidence(edges: list[SyncEdge], out: str | Path) -> Path:
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pa.table({
        "strobe_seq": [e.strobe_seq for e in edges],
        "t_capture_us": [e.t_capture_us for e in edges],
        "edge": [e.edge for e in edges],
    })
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, out, compression="zstd")
    return out
