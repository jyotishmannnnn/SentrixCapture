# sentrix-glove-fw

RP2350A wrist-hub firmware for the Sentrix Mark 2 glove. Emits **raw absolute
field** over USB FS using the shared wire contract (`include/sentrix_frame.h` +
`src/wire.c`), byte-identical to `sentrix_contracts.wire` (pinned by the host
`tests/test_firmware_parity.py`).

Topology-driven: counts/bus map/sensor ids come from a minimal descriptor in flash
(`src/config.c`), never compile-time constants. Calibration is stored and reported,
**never applied** (raw-only rule).

## Layout

```
include/sentrix_frame.h   vendored on-wire structs (== contracts/c/sentrix_frame.h)
src/wire.{h,c}            framing + CRC32 + frame builders (CONTRACT-CRITICAL)
src/sensors/bmm350.{h,c}  TMR magnetometer: regmap, ODR, burst read (no calib math)
src/sensors/lis2dw12.{h,c} accel + FIFO + die temp
src/acquire.{h,c}         scheduler: I3C broadcast latch, frame assembly, timestamps
src/usb.{h,c}             TinyUSB vendor: bulk-IN stream + control endpoint
src/strobe.{h,c}          PIO genlock pulse + edge timestamping (sync frames)
src/health.{h,c}          error counters, die temp, status frames
src/config.{h,c}          minimal topology descriptor + calibration bundle in flash
src/main.c                core0 acquisition / core1 USB+housekeeping bring-up
CMakeLists.txt            Pico SDK build
```

## Build (on a machine with the Pico SDK)

```
export PICO_SDK_PATH=/path/to/pico-sdk
cmake -B build -DPICO_BOARD=pico2 -DPICO_PLATFORM=rp2350-arm-s
cmake --build build           # -> build/sentrix_glove_fw.uf2
```

## Status

Bring-up pending on real silicon. The wire framer is verified for byte parity
against the host codec via the host parity test; sensor/PIO/USB layers are written
against the RP2350 + Pico SDK + TinyUSB APIs and require on-target validation
(bus timing, I3C DAA, USB enumeration). Not compiled in this environment (no ARM
toolchain / SDK here).
