# Firmware Architecture — RP2350A

Target: RP2350A wrist hub, one MCU total, zero MCUs on the fingers (per
`sentrix_mark2.html` Phase 4). Firmware emits **raw absolute field**; it never
baselines, fuses, or applies calibration. It is **topology-driven**: it reads a
minimal descriptor from flash and frames a flat array of `n_mag`/`n_dyn` samples
keyed by `sensor_id`. The same image survives any layout revision that does not
rewire the buses.

## Core/peripheral allocation

| Resource | Use |
|---|---|
| Core 0 | acquisition orchestration: scheduler, trigger, frame assembly |
| Core 1 | USB device stack, control endpoint, health monitor |
| PIO0 SM0–2 | finger buses 0–2 (thumb/index/middle, I3C) |
| PIO1 SM0–2 | finger buses 3–4 + palm bus (ring/pinky/palm, I3C) |
| PIO2 SM0 | camera genlock strobe generation + edge capture |
| DMA | PIO RX FIFO → ring buffers; ring buffer → USB TX |
| Timer | free-running 64-bit µs counter = device master clock |

## Sensor polling

- Each finger bus is an independent I3C segment driven by one PIO state machine.
  >2 sensors per segment → I3C with dynamic address assignment (defeats the
  BMM350 two-I²C-address limit, `sentrix_mark2.html` A7).
- A single **I3C broadcast CCC** latches a synchronized measurement across all
  sensors → intra-array skew < 50 µs. Read-back is DMA'd round-robin afterward.
- The CPU never bit-bangs a bus. PIO + DMA do the transfers; Core 0 only assembles.

## Timing model

- One on-device time domain: the µs timer. `t_capture_us` is sampled at the
  **broadcast-trigger edge** (the measurement-latch instant), NOT at read-out, so
  read-back jitter never contaminates the timestamp.
- Three cadences, kept as separate timestamped streams (never gridded at the edge):
  - field 400 Hz, dynamics ≥1.6 kHz (LIS2DW12 hardware FIFO, batched), health 1–10 Hz.
- Camera strobe: PIO emits a pulse train; every emitted edge is timestamped against
  the master clock and pushed as a `sync` frame. This is the genlock evidence.

## Frame construction (descriptor-driven)

Firmware stores a **minimal** descriptor in flash: `{bus_id, wire_sensor_id,
sensor_type, enabled, channel_layout}` per sensor — enough to poll and frame.
The rich spatial descriptor (positions, neighbors, clusters, rasterization) lives
**host-side only**; firmware never needs geometry, so a geometry-only layout change
is a host descriptor swap with no firmware rebuild.

Frame = `sentrix_frame_hdr_t` + payload (`sentrix_mag_sample_t[n_mag]` + validity
bitmap, or `sentrix_dyn_sample_t[n_dyn]`). See `contracts/c/sentrix_frame.h`.

## Health / status

Low-rate `health` frame: per-bus error/NACK counts, per-sensor dropout bitmap, die
temperature, supply mV, USB over/underruns, buffer high-water, uptime,
`fw/descriptor/calib_version`. Feeds host QA + SentrixSync `source` confidence.

## Configuration model

Config in flash, overridable via USB control endpoint: ODR per modality, enabled
sensor set, strobe rate/phase, FIFO batch size, descriptor ref, calib ref. No
compile-time sensor constants.

## Calibration storage

Per-unit bundle in a dedicated flash region (or external QSPI): baseline, gain,
offset, soft-iron, temp coefficients, serials, `calib_version` + hash. **Firmware
stores and reports it; never applies it.** Host pairs raw bytes with the bundle.

## Module layout

The current bring-up firmware is a flat module set (see `firmware/README.md`):

```
firmware/
  include/sentrix_frame.h   on-wire structs (vendored from /contracts/c, byte-identical)
  src/wire.{h,c}            framing/CRC + frame builders (CONTRACT-CRITICAL; host parity test)
  src/sensors/bmm350.{h,c}  TMR magnetometer: regmap, ODR, burst read (NO calib math)
  src/sensors/lis2dw12.{h,c} accel + FIFO + die temp
  src/acquire.{h,c}         latch, descriptor-driven frame assembly, 64-bit µs timestamp
  src/strobe.{h,c}          PIO genlock pulse + edge timestamping (sync frames)
  src/usb.{h,c}             TinyUSB vendor: bulk-IN stream + control endpoint
  src/config.{h,c}          minimal topology descriptor + calibration bundle in flash
  src/health.{h,c}          error counters, thermal, status frames
  src/main.c                cooperative bring-up loop (production: core0 acquire / core1 USB)
  CMakeLists.txt            Pico SDK build
```

The PIO I3C bus layer (`bus/`) and a HAL split are folded into `acquire.c`/`main.c`
for the 2-sensor I²C bring-up and graduate to their own modules once the PIO I3C
buses are validated on silicon.

## Scale-up note

When this graduates to robot skin: replace the USB transport with a CAN-FD or
10BASE-T1S backend behind the **same on-wire frame** (`R4` in the risk register —
freeze the frame, swap transport). Distributed nodes use STM32G0B1/G0C1 (real
FDCAN); the wrist/aggregator becomes STM32G4. Firmware modules above are unchanged
except `transport/`.

## Language

C + Pico SDK for v1 bring-up (PIO + I3C examples abundant, lowest silicon-bring-up
risk). Frame structs generated from `contracts/c/sentrix_frame.h`. Rust
(embassy/rp-hal) is a v2 option once the board is stable.
