"""sentrix_contracts - shared, topology-driven contracts for the Sentrix stack.

The single source of truth for:
  - the raw frame schema (count-agnostic, sensor_id-keyed),
  - the topology descriptor + per-unit calibration bundle,
  - the at-rest column-naming convention.

Imported by SentrixCapture (host), SentrixSim (synthetic producer), and the
descriptor-driven resolver in SentrixDataEngine. NOTHING here knows Layout B;
all counts/positions come from a Descriptor instance at runtime.

Intended to graduate into a standalone `sentrix-contracts` package; vendored
inside SentrixCapture for v0.1.0.
"""

from .descriptor import Descriptor, Sensor, Cluster, load_descriptor, bundled_descriptor_path
from .frame import (
    FieldFrame,
    DynFrame,
    SyncEdge,
    HealthFrame,
    MagSample,
    DynSample,
    SCHEMA_VERSION,
)
from .columns import mag_columns, dyn_columns, column_for, parse_column
from .wire import (
    WireMap,
    frame_packet,
    iter_frames,
    iter_packets,
    decode_payload,
    encode_field,
    encode_dyn,
    encode_sync,
    encode_health,
)

__all__ = [
    "Descriptor",
    "Sensor",
    "Cluster",
    "load_descriptor",
    "bundled_descriptor_path",
    "FieldFrame",
    "DynFrame",
    "SyncEdge",
    "HealthFrame",
    "MagSample",
    "DynSample",
    "SCHEMA_VERSION",
    "mag_columns",
    "dyn_columns",
    "column_for",
    "parse_column",
    "WireMap",
    "frame_packet",
    "iter_frames",
    "iter_packets",
    "decode_payload",
    "encode_field",
    "encode_dyn",
    "encode_sync",
    "encode_health",
]

__version__ = "0.1.0"
