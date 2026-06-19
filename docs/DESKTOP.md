# Desktop Capture Architecture

Python-first host engine (matches the rest of the stack: pyarrow/mcap/pydantic
already in use; bandwidth ~150 kB/s/glove is trivial). Engine is a headless
library; CLI and GUI are thin clients on top. A Rust/C extension is the documented
escape hatch if framing decode profiles hot.

**What is wired today:** the decode → record path is real and tested
(`transport` → `capture` → `record` → `raw.parquet`), driven hardware-free by
`devicesim` replaying a real Sim episode over the real wire. The live USB backend
(pyusb), camera capture, the ring-buffer draining thread, and the web GUI are
documented seams — the module table marks each.

## Modules (`src/sentrixcapture/`)

| Module | Responsibility |
|---|---|
| `transport.py` | USB framing decode; delegates to the shared `sentrix_contracts.wire` codec. `read_stream` decodes a chunked/live byte source. **Real, tested.** |
| `devicesim.py` | hardware-free driver: replays a real Sim episode over the real wire (`replay_parquet`) + a synth generator. **Real, tested.** |
| `capture.py` | orchestration: byte stream → decode → bucket (field/sync/health) → `raw.parquet` + sync evidence + health + descriptor snapshot + manifest. **Real, tested.** |
| `record.py` | raw → Parquet (`t_capture_us` + sensor_id columns), self-describing KV meta. **Real, tested.** MCAP writer pending. |
| `sync_evidence.py` | collect strobe edges → `sync_evidence.parquet`. |
| `session.py` | session lifecycle, manifest authoring. |
| `descriptors.py` | load + validate topology, resolve `sensor_id → geometry/neighbors/cluster`. |
| `storage.py` | on-disk raw dataset layout (see STORAGE_LAYOUT.md). |
| `qa.py` | live dropout/thermal/link gate (flag bad takes live). Display-only metrics, never persisted. |
| `viz.py` | topology-driven heatmap helpers (needs descriptor for placement); display-only. |
| `discovery.py` | enumerate USB gloves, read descriptor + calib, identify by serial → `device_uid`. **Seam** (needs the `usb` extra). |
| `ingest.py` | bounded ring buffer fan-out (record/qa/viz). Interface defined; live draining thread pending. |
| `camera.py` | RGB/RGB-D capture, encode, align frame PTS to strobe edges. **Seam** (needs the `camera` extra). |
| `cli.py` | `version`, `discover`, `record`, `inspect`, `validate-descriptor`. |

## Data flow

```
USB → transport.decode → ingest.ring ─┬─► record.write   (raw, un-zeroed → disk)
                                       ├─► qa.monitor     (live gate)
                                       └─► viz.publish    (web UI, topology-driven)
camera.capture → camera.encode → video.mp4
camera frame PTS  ─┐
strobe edges      ─┴─► sync_evidence → sync_evidence.parquet + frames.parquet
session.finalize → manifest.json (+ hashes of descriptor/calib/artifacts)
```

`viz` and `qa` may compute `|B|`, ΔB-vs-baseline, per-cluster shear/centroid for
display — **topology-driven via the descriptor** — but these are never written as
data. Only raw is recorded.

## User workflows

1. **Plug & identify** — `discover`: read descriptor + calib, show device + topology.
2. **Configure session** — operator/task/environment/consent metadata, select
   devices + cameras, set ODR/strobe.
3. **Live preview** — heatmap + accel scope + video + QA lights (link, dropout,
   intra-array skew, thermal).
4. **Record** — start/stop, strobe-aligned; QA gate flags dropouts/thermal live.
5. **Finalize** — manifest written, artifacts hashed; ready for SentrixSync ingest.

## CLI vs GUI

- **Library first** (scriptable capture farms, CI, reproducible runs).
- **CLI second** (`sentrixcapture …`).
- **GUI third**: local web app (FastAPI + WebSocket + WebGL/canvas heatmap),
  cross-platform, decoupled from the engine. No logic in the GUI.

## Cameras & genlock

Capture via platform SDK (`pyrealsense2` / GStreamer / OpenCV). The firmware strobe
drives camera trigger-in where supported (true genlock); otherwise each captured
frame's PTS is mapped to the nearest strobe edge in `frames.parquet`
(`pts → strobe_seq`). SentrixSync then reconciles vision↔tactile from the shared
strobe evidence — Capture only records the mapping, never reconciles.

## Storage format

Raw artifact MUST match SentrixSim's contract so Sync ingests unchanged:
`raw.parquet` = `t_capture_us` + `mag.<sid>.*` + `dyn.<sid>.*` + validity +
diagnostics; `raw.mcap` = channelized. See STORAGE_LAYOUT.md.
