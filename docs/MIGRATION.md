# Migration Plan — making Sim / Sync / DataEngine topology-driven

Goal: remove every Layout-B assumption from the stack so a new hardware revision is
a new descriptor JSON, not a code change — while keeping `Real ≈ Sim` exact.

The current Layout-B leaks (from the repo memories):

| Repo | Leak | Where |
|---|---|---|
| SentrixSim | `B_read_uT[T,21,3]`, `accel_read_g[T,3,3]`; columns `tactile.bNN.{bx,by,bz}_uT`, `dyn.<finger>.{ax,ay,az}_g` | `core_types.py` Episode `aligned`; `layers/l7_export/parquet.py`; L2/L3/L4 sized 21/3 |
| SentrixSync | none structural (already modality-neutral); descriptor not carried as provenance | `SentrixSimAdapter`, `Session`/`DeviceRegistration` |
| SentrixDataEngine | `ParquetPayloadResolver` maps `payload_kind → tactile.bNN` columns | `resolve/` resolvers; derived exporters absent |

Strategy: introduce `sentrix_contracts` as the shared dependency, bump schema
versions in lockstep, ship a **compatibility view** so old datasets still read, then
retire the legacy column scheme.

## Phase 0 — extract `sentrix-contracts` (no behavior change)

1. Publish `contracts/python/sentrix_contracts` as an installable package
   (`Descriptor`, frames, `columns`). Vendored here for v0.1.0.
2. Author descriptors for existing fixtures: `Mark2_v1.json` (done) is the canonical
   Layout B and reproduces today's 21+3 exactly.
3. Add a `legacy_view` projector (done in `columns.py`) mapping
   `mag.<sid>.* → tactile.bNN.*` and `dyn.<sid>.* → dyn.<finger>.*`.

## Phase 1 — SentrixSim becomes descriptor-driven (producer parity) ✅ DONE

Status: complete. `pipeline.simulate` loads the shared `Mark2_v1` descriptor and
builds topology via `topology.from_descriptor`; `generator`/`l4` take `dyn_fingers`
from the descriptor; export is sensor_id-keyed (`mag.<sid>.*`, `dyn.<sid>.*`) with a
`--legacy-columns` shim; `meta` carries descriptor_version/hash + sensor_ids.
`Mark2_v1.json` is generated from `build_topology` (`contracts/tools/gen_mark2_v1.py`)
so the swap is **value-identical** — `B_lsb` bit-identical across all events
(verified). Acceptance gate met: `Mark2_tiny` (6 BMM + 1 LIS) runs simulate→export
with zero code change (`tests/test_pipeline_and_export.py`). 23 Sim tests pass.

Backward compatible; bump `Episode` schema + exporter contract together.

1. Add `sentrix_contracts` dep. Load a `Descriptor` (default `Mark2_v1`) instead of
   the `21`/`3` constants.
2. **Generalize layers** L2 (dipole field), L3 (BMM350), L4 (LIS2DW12):
   - replace fixed `[T,21,3]`/`[T,3,3]` with `[T, desc.n_mag, 3]` / `[T, desc.n_dyn, 3]`;
   - drive magnet/sensor geometry from `desc.sensors[*].position_m` / `local_frame`
     instead of the hardcoded fingertip map.
3. **Episode schema** (`core_types.py`): add `descriptor_version` + `descriptor_hash`
   to `meta`; keep `aligned` arrays but document them as `[T, n_mag, 3]` (shape from
   descriptor). Add a `sensor_ids` ordering list to `meta` so columns are resolvable.
4. **Parquet exporter**: emit `mag.<sensor_id>.*` / `dyn.<sensor_id>.*` via
   `sentrix_contracts.columns`. Write `legacy_view` columns too behind
   `--legacy-columns` for one release, then drop.
5. MCAP exporter: channels unchanged; payloads become sensor_id-keyed.
6. Fix the `l4_lis2dtw12` → `lis2dw12` naming nit while touching L4.
7. Tests: a `Mark2_v1` run must be value-identical to the pre-migration run
   (golden test); add a second descriptor (`Mark2_v2_fewer`, e.g. 12 sensors) that
   runs end-to-end with **no code change** — the acceptance test for topology-drive.

## Phase 2 — SentrixSync carries the descriptor as opaque provenance ✅ DONE

Status: complete. `DeviceDescriptor` gained opaque `topology_ref` / `topology_hash`
(never consumed — C6 discipline). `SentrixSimAdapter.from_parquet` auto-fills them
from the producer's parquet KV meta; they round-trip through the Session manifest
verbatim. `CONTRACT_VERSION` 1.0.1→1.1.0 (MINOR, additive), `SENTRIXSYNC_VERSION`
0.3.0→0.4.0. Sync still never branches on topology (modality-neutrality intact).
Verified end-to-end: real Sim episode → adapter → Session manifest carries
`topology_hash` matching the canonical `Mark2_v1` hash. 215 Sync tests pass.

### Original plan

1. Rename/parameterize the adapter ts column: `SentrixSimAdapter` and a new
   `SentrixCaptureAdapter` both accept `ts_column` (`t_master_us` for Sim,
   `t_capture_us` for Capture). Better: a single `RawEpisodeAdapter(ts_column=…)`.
2. `DeviceRegistration` / `Session`: add `descriptor_version`, `descriptor_hash`,
   `calibration_hash` fields, carried verbatim into the manifest. Sync never reads
   their content — pure provenance pass-through (mirrors existing `calibration_refs`).
3. Stream keys stay `{device}::{stream}`; `stream_id` values (`tactile_field`,
   `dynamics_accel`) are unchanged and topology-independent.
4. Sync's confidence `source` component can read the Capture `health` stream
   (dropout/sat) — already allowed via producer-asserted source confidence.
5. No change to clock models, graph reconciliation, or the as-of join.

## Phase 3 — SentrixDataEngine resolver becomes descriptor-driven ✅ DONE (core)

Status: the resolver migration (step 1–2) is complete. `ParquetPayloadResolver` is
now **self-describing** — it reads `bmm_sensor_ids`/`lis_sensor_ids` from the parquet
KV metadata and builds canonical `mag.<sid>.*` / `dyn.<sid>.*` columns; `payload_kind`
selects the modality, the column set/order come from the file, so any sensor count
resolves with no code change. Legacy `tactile.bNN` datasets still resolve via
fallback. Verified end-to-end: real Sim output for Mark2_v1 (21/3) and Mark2_tiny
(6/1) both resolve through DataEngine with matching values. 35 DataEngine tests pass
(4 new in `tests/test_resolver_topology.py`). Steps 3 (optional derived-feature
exporter consuming descriptor spatial parts) and 4 (descriptor packaged as provenance)
remain as follow-ups; canonical Silver stays topology-agnostic (sensor_id-keyed).

### Original plan

1. `ParquetPayloadResolver` / `McapPayloadResolver`: replace the hardcoded
   `payload_kind → tactile.bNN` mapping with a `Descriptor`-driven map built from
   `columns.mag_columns()` / `dyn_columns()`. The resolver takes the descriptor
   (resolved from the session's `descriptor_hash`) and discovers columns by pattern
   (`columns.parse_column`), so any `n_mag`/`n_dyn` resolves with no code change.
2. `CanonicalStream.shape` becomes `[n_mag, 3]` etc. derived from the descriptor,
   not a constant. Silver stays topology-agnostic (keyed by sensor_id).
3b. **Descriptor packaged as provenance ✅ DONE.** `pipeline._topology_provenance`
   pulls `{device_id, topology_ref, topology_hash}` from the Session descriptors into
   `canonical.extra["topology"]`; stamped into Silver KV (`b"topology"`),
   `manifest.json`, `provenance.sidecar.json`, and the datacard `## Topology` section.
   Closed loop verified end-to-end (Sim→Sync→DataEngine, hash == canonical Mark2_v1).
   37 DataEngine tests pass.

3. **Derived-feature exporter ✅ DONE** (`exporters/derived.py`, opt-in `formats=("derived",)`).
   The only DataEngine component consuming the descriptor's spatial parts (positions,
   clusters), loaded via the session `topology_ref` from `sentrix_contracts`. Projects
   topology-dependent proxies per cluster — normal_proxy, shear_x/y/mag, centroid_x/y_m
   (ΔB vs per-sensor median baseline). Records `{formulas, derived_version,
   descriptor_hash, baseline_method, clusters}` in KV meta. Canonical Silver untouched.
   41 DataEngine tests pass; validated on real `press` (contacted-finger cluster
   dominates; centroid within cluster bounds). Tactile-image rasterization deferred.
4. Package the descriptor + calibration bundle as first-class provenance artifacts
   (fits the existing Merkle/Ed25519 datacard flow).
5. Backward read: a `--legacy-columns` resolver path keeps old `tactile.bNN` datasets
   readable; new datasets are sensor_id-keyed. Bump `SCHEMA_VERSION` (Silver) once.

## Phase 4 — retire the legacy scheme

After one release with both column schemes: drop `--legacy-columns` writers (keep a
read shim for archives), make `descriptor_hash` mandatory in manifests, and document
`Mark2_v1` as the reference descriptor.

## Ordering & compatibility

```
P0 contracts ─► P1 Sim ─► (P2 Sync ∥ P3 DataEngine) ─► P4 retire legacy
```

- P0 is non-breaking (additive package).
- P1, P3 bump schema versions; ship `legacy_view` so old artifacts keep working.
- P2 is additive (new fields ignored by old code; modality-neutrality preserved).
- Acceptance gate for the whole migration: run the full pipeline on a **second
  descriptor with a different sensor count/positions** (`Mark2_v2`) end-to-end —
  Sim → Sync → DataEngine — with **zero code changes**. If that passes, the stack is
  topology-driven.

## Risk notes

- **Golden-value drift**: P1 must be value-identical for `Mark2_v1`; gate with a
  golden test before touching geometry generalization.
- **Resolver pattern collisions**: `columns.parse_column` is the single source of
  truth for column ↔ (sensor_id, channel); both Sim and DataEngine must use it (no
  ad-hoc regex).
- **Sync purity**: resist the temptation to let Sync compute spatial things from the
  descriptor it now carries. It carries the hash; it does not interpret topology.
