# SentrixCapture

> The physical-hardware capture layer for the Sentrix Mark 2 visuotactile glove.
> Turns live sensor hardware into raw per-device episode artifacts that are
> **byte-compatible with SentrixSim output** and ingest unchanged into SentrixSync.

```
Hardware → sentrix-glove-fw → USB → SentrixCapture → raw artifacts ─┐
                                                                     ├→ SentrixSync → SentrixDataEngine
SentrixSim (synthetic, same artifacts) ──────────────────────────────┘
                          ▲
                   sentrix-contracts  (raw frame + topology descriptor; shared by all)
```

## What this repo is

The missing layer between physical glove hardware and `SentrixSync`. It owns
everything that turns real sensor bytes into the artifact shape the existing
stack already consumes:

- **Firmware** (`firmware/` — intended to graduate to its own `sentrix-glove-fw` repo)
- **Desktop capture engine** (`src/sentrixcapture/`): discovery, USB ingest,
  camera recording, live topology-driven visualization, QA, session manifests,
  raw dataset recording.

Shared contracts (raw frame schema, USB framing, topology descriptor,
calibration bundle) are **no longer vendored here** — they live in the standalone
**`sentrix-contracts`** package (extracted CON-1, validated ecosystem-wide CON-2;
see `../SentrixContracts`). Capture depends on it (`sentrix-contracts>=0.1.0`) and
imports `sentrix_contracts.wire` for the on-wire codec.

## What this repo is NOT

- Not a clock-reconciliation engine (that is SentrixSync — Capture records
  device-local timestamps + raw sync evidence only).
- Not a dataset materialization / export / validation engine (that is
  SentrixDataEngine).
- Does **not** baseline-subtract, fuse, or calibrate at the edge. Raw absolute
  field only — calibration is *stored and reported*, never applied.
- Does **not** persist derived signals as canonical data. Derived signals are
  computed for live QA/viz only and recomputed downstream from raw.

## Core principle: topology-driven, not Layout-B-hardcoded

Sensor **types** are fixed (Bosch BMM350, ST LIS2DW12). Sensor **count, position,
clustering, and body region are not.** Every layout fact lives in a versioned
topology descriptor (shipped in `sentrix-contracts`, e.g. `Mark2_v1`); no code
anywhere contains `sensor_3 = index` or `float tactile[21][3]`. A new hardware
revision is a new descriptor file — zero code change.

See `docs/ARCHITECTURE.md` for the full design and `docs/MIGRATION.md` for the
plan to make Sim/Sync/DataEngine topology-driven too.

## Quick start (host engine)

```
pip install -e ../SentrixContracts        # standalone shared contracts
pip install -e ".[dev]"                    # capture host engine + tests
sentrixcapture inspect Mark2_v1            # topology summary (bundled descriptor)
# hardware-free: replay a SentrixSim episode over the REAL wire -> session
sentrixcapture record --from-sim <episode.parquet> --descriptor Mark2_v1 \
    --session s001 --out ./captures
# live USB (needs firmware + `usb` extra) drops in behind the same path
```

Tests: `pytest` (12 passing; `test_firmware_parity.py` pins firmware↔host byte
parity). See `docs/{ARCHITECTURE,FIRMWARE,DESKTOP,USB_PROTOCOL,STORAGE_LAYOUT,MIGRATION}.md`.

## Status

v0.1.0. **Real, tested host capture path**: shared wire codec
(`sentrix_contracts.wire`) + device simulator + `transport`/`capture` →
`raw.parquet` that ingests unchanged into SentrixSync and DataEngine (verified
end-to-end, values bit-faithful). **Real firmware** (`firmware/`, RP2350 + Pico SDK)
mirroring the byte-parity-anchored wire contract; on-silicon bring-up pending. Live
USB backend + camera genlock + web GUI are the remaining seams. Bandwidth target
~150 kB/s/glove; USB FS.
