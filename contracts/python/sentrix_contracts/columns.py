"""At-rest column-naming convention - the topology-driven replacement for the
Layout-B-hardcoded `tactile.bNN.*` / `dyn.<finger>.*` scheme.

Columns are keyed by the stable, position-free `sensor_id`. The descriptor maps
sensor_id -> finger/segment/position. A layout change therefore changes the SET
of columns (driven by the descriptor) but never requires a code change in any
producer or resolver.

  magnetic:  mag.<sensor_id>.bx_uT, .by_uT, .bz_uT, [.temp_c]
  dynamics:  dyn.<sensor_id>.ax_g,  .ay_g,  .az_g

A compatibility VIEW (legacy `tactile.bNN` / `dyn.<finger>`) can be generated for
old consumers, but it is never canonical.
"""
from __future__ import annotations

import re
from .descriptor import Descriptor, Sensor

_UNIT_SUFFIX = {"bx": "uT", "by": "uT", "bz": "uT", "ax": "g", "ay": "g", "az": "g", "temp": "c"}
_COL_RE = re.compile(r"^(mag|dyn)\.(?P<sid>[a-z0-9_]+)\.(?P<chan>bx|by|bz|ax|ay|az|temp)_(?P<unit>uT|g|c)$")


def column_for(sensor_id: str, channel: str) -> str:
    """sensor_id + channel -> canonical column name."""
    prefix = "mag" if channel in ("bx", "by", "bz", "temp") else "dyn"
    suffix = _UNIT_SUFFIX[channel]
    return f"{prefix}.{sensor_id}.{channel}_{suffix}"


def parse_column(col: str) -> tuple[str, str] | None:
    """canonical column -> (sensor_id, channel), or None if not a payload column."""
    m = _COL_RE.match(col)
    if not m:
        return None
    return m.group("sid"), m.group("chan")


def mag_columns(desc: Descriptor) -> list[str]:
    cols: list[str] = []
    for s in desc.sensors.values():
        if s.modality != "magnetic":
            continue
        for ch in ("bx", "by", "bz"):
            cols.append(column_for(s.sensor_id, ch))
        if "temp" in s.channels:
            cols.append(column_for(s.sensor_id, "temp"))
    return cols


def dyn_columns(desc: Descriptor) -> list[str]:
    cols: list[str] = []
    for s in desc.sensors.values():
        if s.modality != "dynamics":
            continue
        for ch in ("ax", "ay", "az"):
            cols.append(column_for(s.sensor_id, ch))
        if "temp" in s.channels:
            # temperature rides on the dynamics sensor (LIS2DW12 die temp) ->
            # dyn.<sid>.temp_c, NOT mag.* (column_for would mis-route temp to mag)
            cols.append(f"dyn.{s.sensor_id}.temp_c")
    return cols


def legacy_view(desc: Descriptor) -> dict[str, str]:
    """Optional compatibility map: canonical column -> legacy Layout-B name.
    `mag.m07.bx_uT -> tactile.b07.bx_uT`; `dyn.a00.ax_g -> dyn.thumb.ax_g`.
    Only emit this for old consumers; it bakes position back in and is non-canonical.
    """
    out: dict[str, str] = {}
    mag_ord = 0
    for s in desc.sensors.values():
        if s.modality == "magnetic":
            for ch in ("bx", "by", "bz"):
                out[column_for(s.sensor_id, ch)] = f"tactile.b{mag_ord:02d}.{ch}_uT"
            if "temp" in s.channels:
                out[column_for(s.sensor_id, "temp")] = f"tactile.b{mag_ord:02d}.temp_c"
            mag_ord += 1
        elif s.modality == "dynamics" and s.finger:
            for ch in ("ax", "ay", "az"):
                out[column_for(s.sensor_id, ch)] = f"dyn.{s.finger}.{ch}_g"
    return out
