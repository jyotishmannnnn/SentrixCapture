"""Topology-driven live visualization. Places sensor responses in space using the
descriptor (position_m, clusters) - the heatmap layout is NOT hardcoded.

Computes display-only derived signals (|B|, dB vs baseline, per-cluster shear /
centroid). NONE are persisted. Real renderer serves a local web UI (WebGL).
"""
from __future__ import annotations

import math

from sentrix_contracts import Descriptor, FieldFrame


def magnitudes(frame: FieldFrame) -> dict[str, float]:
    return {s.sensor_id: math.sqrt(s.bx * s.bx + s.by * s.by + s.bz * s.bz)
            for s in frame.sensors}


def cluster_centroid(desc: Descriptor, cluster_id: str, response: dict[str, float]):
    """Response-weighted centroid over sensor positions - TOPOLOGY-DEPENDENT
    (reads positions from the descriptor)."""
    cl = desc.clusters[cluster_id]
    num = [0.0, 0.0, 0.0]
    wsum = 0.0
    for sid in cl.members:
        pos = desc.sensors[sid].position_m
        w = response.get(sid, 0.0)
        if pos is None:
            continue
        wsum += w
        for k in range(3):
            num[k] += w * pos[k]
    if wsum == 0:
        return None
    return tuple(n / wsum for n in num)
