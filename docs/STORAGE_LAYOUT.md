# Storage Layout

One session = one directory. Raw artifacts are byte-compatible with SentrixSim
output so SentrixSync ingests them unchanged. **Raw only** — no derived signals,
no baseline subtraction.

```
session=<session_id>/
  manifest.json                      # session_manifest.schema.json
  metadata.json                      # operator / task / environment / consent (also folded into manifest)
  devices/<device_uid>/
    raw.parquet                      # SentrixSync ingest target (see columns below). WRITTEN today.
    raw.mcap                         # channelized mirror of raw.parquet. Manifest ref reserved; writer pending.
    descriptor.json                  # topology snapshot used this session (or ref+hash in manifest)
    calibration.json                 # per-unit bundle used this session (or ref+hash)
    health.parquet                   # status-frame timeline
    sync_evidence.parquet            # strobe edges: t_capture_us, strobe_seq, edge
  cameras/<cam_id>/
    video.mp4                        # H.264/AV1
    frames.parquet                   # pts_us, strobe_seq  (genlock mapping)
    intrinsics.json                  # optional
  checksums.sha256                   # per-file hashes; roots referenced from manifest
```

## `raw.parquet` columns (topology-driven, sensor_id-keyed)

| Column | Type | Notes |
|---|---|---|
| `t_capture_us` | int64 | device-local µs at measurement latch. **Sync reads only this.** |
| `frame_index` | int64 | monotonic field-frame index |
| `trigger_id` | int64 | I3C broadcast latch group |
| `mag.<sensor_id>.bx_uT` | float32 | RAW absolute, un-zeroed. One triplet per magnetic sensor. |
| `mag.<sensor_id>.by_uT` | float32 | |
| `mag.<sensor_id>.bz_uT` | float32 | |
| `mag.<sensor_id>.temp_c` | float32 | per-sensor temperature |
| `dyn.<sensor_id>.ax_g` | float32 | per dynamics sensor (zero-order-hold or as-of at field grid; raw dynamics also in MCAP at native rate) |
| `dyn.<sensor_id>.ay_g` | float32 | |
| `dyn.<sensor_id>.az_g` | float32 | |
| `<sensor_id>.valid` | bool | per-sensor validity |
| `sat_any` | bool | any-sensor saturation this frame |
| `dropout_any` | bool | any-sensor dropout this frame |
| `calib_version` | int32 | |
| `descriptor_version` | string | resolves to the descriptor in the manifest |

Column SET is generated from the descriptor via `sentrix_contracts.columns`
(`mag_columns()` / `dyn_columns()`). A layout change changes the columns present,
never the producing code. Parquet KV metadata mirrors SentrixSim's:
`sentrix_capture_meta`, `sentrix_descriptor_hash`, `sentrix_calib_hash`, `streams`.

Legacy `tactile.bNN` / `dyn.<finger>` columns are NOT written. A compatibility view
(`columns.legacy_view`) can be projected for old consumers but is non-canonical.

## `raw.mcap` channels (writer pending; channel spec below)

- `tactile_field` (400 Hz) — full `FieldFrame` JSON, sensor_id-keyed.
- `dynamics_accel` (native ≥1.6 kHz) — `DynFrame`, un-resampled.
- `dynamics_temp` (50 Hz).
- `sync_strobe` — `SyncEdge` records.
- `health` — `HealthFrame` records.

`log_time` = `t_capture_us × 1000` ns (matches SentrixSim's MCAP convention).

## Humanoid-scale note

At thousands of taxels, shard `raw.parquet` by `body_region` (one part file per
region) and activate SentrixDataEngine's sub-frame bucketing. The column convention
and manifest are unchanged; only physical partitioning changes.
