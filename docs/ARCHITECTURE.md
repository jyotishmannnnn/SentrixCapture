# SentrixCapture — Architecture

## Why this repo exists

Walking `Hardware → RP2350 → ??? → SentrixSync`, the `???` is an unowned, cohesive
responsibility cluster: firmware, USB transport, device discovery, camera capture,
session orchestration, device descriptors, calibration bundles, capture-time QA,
and raw-dataset recording. None of the three existing repos can own it without
violating its charter:

- **SentrixSim** is pure deterministic synthetic physics — no I/O, no device.
- **SentrixSync** is modality-neutral and never reads payloads — the inverse of Capture.
- **SentrixDataEngine** is downstream and projection-only — wrong side of the pipeline.

SentrixSim's own memory states the intent: *"A real glove/camera producer can later
replace it behind SentrixSync's adapter contract with no change downstream."*
SentrixCapture is that producer plus everything needed to drive and record it.

## Position

```
Hardware → sentrix-glove-fw → USB → SentrixCapture → raw artifacts ─┐
                                                                     ├→ SentrixSync → SentrixDataEngine
SentrixSim (synthetic, same artifacts) ──────────────────────────────┘
                          ▲
                   sentrix-contracts (raw frame + topology descriptor + columns)
```

Recommended physical split (one repo today, seams in place):
`sentrix-glove-fw` (firmware), `SentrixCapture` (host), `sentrix-contracts` (shared).

## The keystone decision: topology-driven, not Layout-B-driven

The stack originally hardcoded Layout B (`[21,3]`, `[3,3]`, `tactile.bNN`,
`dyn.<finger>`), which would break on the first hardware revision. SentrixCapture is
built descriptor-first, and that discipline has now been propagated upstream across
Sim/Sync/DataEngine (the migration in MIGRATION.md is complete):

- **Counts** (`n_mag`, `n_dyn`) come from a `Descriptor` at runtime.
- **Columns** are `sensor_id`-keyed (`mag.<sid>.bx_uT`), position-free.
- **Frames** carry a flat list of `sensor_id`-tagged samples.
- **Topology-dependent** derived signals (shear, centroid, gradient, pressure map,
  slip direction, common-mode rejection) read neighbors/positions/clusters from the
  descriptor. **Topology-independent** ones (|B|, ΔB, dB/dt, |A|) never do.
- A new revision (`Mark2_v2`, `RobotSkin_v1`, …) is a new descriptor JSON — zero code.

## What is stored

Raw absolute `Bx By Bz` / `Ax Ay Az` + per-sensor temp + validity/diagnostics +
timestamps + frame/trigger ids + descriptor + calibration bundle + sync evidence +
health. **Nothing derived.** Derived signals are computed for live QA/viz only and
recomputed downstream from raw + descriptor + calibration. Persist the formula and
version, never the output.

## Layering of computation

| Layer | Computes | Persists? |
|---|---|---|
| Firmware | raw + validity/sat flags; optional crude vibration hint (health) | raw only |
| Capture (this repo) | live QA + viz (|B|, ΔB, cluster shear/centroid) | raw only |
| Sync | reference grid + 3-component confidence (NO physics) | indices + confidence |
| DataEngine | canonical Silver = raw (+ optional calibrated raw, derived Gold) | raw + optional derived (versioned) |
| ML | tactile images, learned contact/slip, tokenization | never canonical |

## Interfaces

- firmware → host: `docs/USB_PROTOCOL.md`.
- host → Sync: `raw.parquet` (`t_capture_us` + `sensor_id` columns) + descriptor +
  calibration + `sync_evidence.parquet` + `health.parquet` + session manifest,
  ingested by `SentrixCaptureAdapter` (≈ `SentrixSimAdapter`).
- all → contracts: `sentrix_contracts`.

See FIRMWARE.md, DESKTOP.md, STORAGE_LAYOUT.md, MIGRATION.md.
