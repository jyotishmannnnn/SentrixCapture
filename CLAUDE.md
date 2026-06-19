# SentrixCapture — Repository Memory

> Physical-hardware capture layer for the Sentrix Mark 2 glove. Producer of raw
> per-device episodes **from real hardware**, byte-compatible with SentrixSim
> output. See root `../CLAUDE.md` for ecosystem context.

## Role in the ecosystem

The missing layer between physical hardware and SentrixSync:

```
Hardware → sentrix-glove-fw → USB → SentrixCapture → raw artifacts ─┐
                                                                     ├→ SentrixSync → SentrixDataEngine
SentrixSim (synthetic, same artifacts) ──────────────────────────────┘
                          ▲
                   sentrix-contracts (raw frame + topology descriptor; shared)
```

SentrixCapture is the **real producer** that SentrixSim was always a stand-in for.
Its output ingests through SentrixSync's adapter contract with no downstream change
(`SentrixCaptureAdapter` ≈ `SentrixSimAdapter`; converge on one `RawEpisodeAdapter`).

- Version: v0.1.0. Python 3.11+ host. Firmware: C / Pico SDK (RP2350A).
- Deps (host): numpy, pyarrow, pydantic, pyyaml, mcap, libusb/pyusb, jsonschema;
  cameras via pyrealsense2 / opencv / gstreamer; GUI via fastapi + websockets.

## Repo layout

```
contracts/          shared schema (intended to graduate to `sentrix-contracts`)
  schemas/*.json    topology_descriptor, calibration_bundle, raw_frame, session_manifest
  descriptors/      Mark2_v1.json (Layout B) + future revisions
  c/sentrix_frame.h on-wire frame structs (firmware + host decoder)
  python/sentrix_contracts/  Descriptor, frames, column naming (shared by host + Sim)
firmware/           RP2350 firmware (see docs/FIRMWARE.md). Own toolchain.
src/sentrixcapture/ host engine: discovery, transport, ingest, camera, sync_evidence,
                    session, record, qa, viz, descriptors, storage, cli
docs/               ARCHITECTURE, FIRMWARE, DESKTOP, USB_PROTOCOL, STORAGE_LAYOUT, MIGRATION
```

## Core principle: topology-driven, never Layout-B-hardcoded

Sensor **types** fixed (BMM350, LIS2DW12). Count / position / clustering / body
region are **not**. Every layout fact lives in a versioned topology descriptor.
No code anywhere contains `sensor_3 = index` or `float tactile[21][3]`.
`n_mag`/`n_dyn` come from `Descriptor` at runtime; columns are `sensor_id`-keyed
(`mag.<sid>.bx_uT`, `dyn.<sid>.ax_g`). A new hardware revision = a new descriptor
JSON, zero code change. Topology-dependent derived signals read neighbors /
positions / clusters from the descriptor; topology-independent ones never do.

## Data flow

```
USB ─► transport(decode) ─► ingest(ring buffer) ─┬─► record  → raw.parquet/.mcap (raw, un-zeroed)
                                                  ├─► qa      → live dropout/skew/thermal gate
                                                  └─► viz     → topology-driven heatmap (needs descriptor)
camera ─► encode ─► video.mp4 ; strobe edges ─► sync_evidence ─► sync_evidence.parquet
session ─► manifest.json (devices + descriptor/calib/video refs + sync + metadata)
```

## What must never be changed casually

- **Raw frame contract** (`contracts/schemas/raw_frame.schema.json`,
  `contracts/c/sentrix_frame.h`): count-agnostic, sensor_id-keyed, raw absolute
  field. Frozen across transports (USB now, CAN-FD/T1S later) — migration is a
  transport swap, not a reframe.
- **At-rest column convention** (`columns.py`): `mag.<sensor_id>.*`,
  `dyn.<sensor_id>.*`. SentrixSync reads only `t_capture_us`; DataEngine's
  descriptor-driven resolver maps these columns. Renaming breaks resolution.
- **Topology descriptor schema**: all spatial knowledge; consumed by viz + derived
  signals + (as opaque provenance) Sync, and by DataEngine's derived exporters.
- **Calibration is stored, never applied at the edge.** Raw absolute field only.

## Critical rules (mirror the ecosystem's)

1. **Raw absolute field out.** No baseline subtraction, no fusion, no calibration
   applied in firmware or host. Downstream subtracts baseline / applies gains.
2. **Device-local timestamps.** Capture records `t_capture_us` (at measurement
   latch) + raw sync evidence (strobe edges). It does NOT reconcile clocks.
3. **Payloads to disk, refs downstream.** Capture writes the bulk artifact;
   SentrixSync carries it by reference, never inline.
4. **Derived signals are ephemeral here.** Computed for QA/viz only; never
   persisted as canonical data. Recompute downstream from raw + descriptor + calib.
5. **Topology from descriptors, not code.** No fixed sensor counts/positions.
6. **One-way flow.** Depends on `sentrix_contracts` only; never imports SentrixSync
   or SentrixDataEngine.

## Explicit non-goals (what Capture must never become)

- A clock-reconciliation / sync engine (SentrixSync).
- A dataset materialization / export / validation / packaging engine (DataEngine).
- A payload resolver for downstream, an autolabeler, or a feature store.
- A derived-signal persistence layer.

## Interfaces

- **firmware → host:** versioned binary USB framing (`docs/USB_PROTOCOL.md`).
- **host → SentrixSync:** `raw.parquet` (`t_capture_us` + sensor_id-keyed columns),
  `raw.mcap`, topology descriptor, calibration bundle, `sync_evidence.parquet`,
  `health.parquet`, `session manifest`. Ingested via `SentrixCaptureAdapter`.
- **all → contracts:** `sentrix_contracts` (frame + descriptor + columns).

## Wire codec + capture path (real, tested)

- **`sentrix_contracts.wire`** — authoritative on-wire codec (framing MAGIC|VER|LEN|
  payload|CRC32 + packed `sentrix_frame.h` structs). Encode/decode FieldFrame/DynFrame/
  SyncEdge/HealthFrame; `WireMap` maps u16 wire index ↔ string sensor_id from a
  descriptor. Host and firmware share it; byte parity pinned by
  `tests/test_firmware_parity.py`.
- **`devicesim.py`** — hardware-free driver: `replay_parquet` re-emits a real Sim
  episode as wire bytes; `synth_stream` for demos.
- **`transport.py`** — `read_stream(chunks, wiremap)` decodes a (chunked/live) byte
  source into frames (delegates to the shared codec).
- **`capture.py`** — `record_session` / `record_replay`: device bytes → decode → bucket
  (field/sync/health) → `raw.parquet` (sensor_id-keyed, self-describing meta) +
  `sync_evidence.parquet` + `health.parquet` + descriptor snapshot + session manifest.
- CLI: `sentrixcapture record --from-sim <episode.parquet> --descriptor Mark2_v1
  --session sNNN --out <dir>`.
- **Verified end-to-end**: Sim → wire → host → `raw.parquet`, ingested unchanged by
  both SentrixSync (topology auto-filled) and DataEngine's resolver, values bit-faithful.

## Firmware (`firmware/`, RP2350 + Pico SDK)

Real C: `wire.c` (byte-identical framer, anchored by the host parity test), `bmm350.c`/
`lis2dw12.c` (raw reads, no calibration), `acquire.c` (latch + frame assembly),
`usb.c` (TinyUSB vendor bulk-IN + control), `strobe.c` (genlock), `health.c`,
`config.c` (flash descriptor — minimal 2-sensor I²C bring-up map; full Layout-B PIO
I3C map pending), `main.c` (single-core cooperative bring-up loop), `CMakeLists.txt`.
Written against the Pico SDK + TinyUSB APIs; on-target bring-up (PIO I3C buses, USB
enumeration, sensor timing) pending — not compiled in this env (no ARM toolchain).

## Status / open items

- Host capture path + wire codec: real and tested (12 tests). Firmware: real source,
  bring-up pending on silicon.
- Pending: live USB backend (pyusb) into `transport.read_stream`; camera genlock
  capture + `frames.parquet`; web-GUI heatmap; full Layout-B bus map in `config.c`
  (PIO I3C); MCAP recording at native dynamics rate.
- Naming nit to fix upstream: SentrixSim module `l4_lis2dtw12` vs part **LIS2DW12**.
