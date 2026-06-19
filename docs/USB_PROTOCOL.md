# USB Transport Protocol

Transport for firmware → host. USB FS, vendor-specific class. Two pipes: a **bulk
IN** endpoint for the frame stream and a **control** endpoint for commands. The
**frame contract is transport-agnostic** — the same `sentrix_frame_hdr_t` + payload
moves over CAN-FD / 10BASE-T1S at scale-up. Only this framing wrapper is USB-specific.

## Endpoints

| EP | Dir | Type | Use |
|---|---|---|---|
| 0x00 | both | control | vendor commands (below) |
| 0x81 | IN | bulk | frame stream (field/dyn/sync/health) |
| 0x01 | OUT | bulk | reserved (host→device config blobs) |

## Wire framing (bulk IN)

Each USB transfer carries one or more length-delimited packets:

```
+--------+--------+----------------+-----------------+--------+
| MAGIC  | VER    | LEN (u16 LE)   | PAYLOAD (LEN B) | CRC32  |
| 0x5A78 | u8 =1  | bytes of pyld  | sentrix frame   | u32 LE |
+--------+--------+----------------+-----------------+--------+
```

- `MAGIC` = `0x5A 0x78` ("Zx"). Resync point if the stream is corrupted.
- `PAYLOAD` = one decoded frame: `sentrix_frame_hdr_t` followed by the type-specific
  body and trailing bitmaps (see `contracts/c/sentrix_frame.h`).
- `CRC32` over `VER..PAYLOAD` (IEEE 802.3). On mismatch the host drops the packet,
  increments a decode-error counter (surfaced in QA), and resyncs on next `MAGIC`.
- Little-endian throughout; floats IEEE-754 binary32.

## Frame types on the stream

| frame_type | struct | rate |
|---|---|---|
| 0x01 field | `sentrix_field_frame_hdr_t` + `mag_sample[n_mag]` + valid bitmap | 400 Hz |
| 0x02 dyn | `sentrix_dyn_frame_hdr_t` + `dyn_sample[n_dyn]` + valid bitmap | batched ≥1.6 kHz |
| 0x03 sync | `sentrix_sync_frame_t` | per strobe edge |
| 0x04 health | `sentrix_health_frame_hdr_t` + `bus_errors[]` + dropout bitmap | 1–10 Hz |

`n_mag`/`n_dyn` are carried in the frame (from the descriptor) — the host never
assumes a count.

## Control commands (EP0 vendor requests)

| bRequest | Name | Data | Notes |
|---|---|---|---|
| 0x01 | GET_INFO | → `{fw_version, descriptor_version, calib_version, uid}` | identity |
| 0x02 | GET_DESCRIPTOR | → minimal topology blob (CBOR) | host fetches full JSON by version |
| 0x03 | GET_CALIBRATION | → calibration bundle blob (CBOR) | raw, for pairing only |
| 0x04 | SET_CONFIG | ← `{odr_field, odr_dyn, strobe_hz, strobe_phase, enabled_mask, fifo_batch}` | |
| 0x05 | START | ← `{streams_mask}` | begins bulk IN |
| 0x06 | STOP | — | flushes & halts |
| 0x07 | GET_HEALTH | → one `health` frame | on-demand snapshot |
| 0x08 | SYNC_ARM | ← `{strobe_hz, phase_us}` | arm genlock strobe |

## Flow control & integrity

- Double-buffered DMA into the bulk FIFO; host drains in a dedicated thread.
- Firmware reports `usb_overruns`/`buffer_highwater` in health; host gates the
  session on overrun.
- `frame_id` is monotonic per stream → the host detects drops as gaps (never
  fabricates the missing frame; flags it, consistent with the no-fabricated-gaps
  rule downstream).
- Bandwidth budget (Mark2_v1): field 21×(2+4×3+4+1)=399 B/frame × 400 Hz ≈ 160 kB/s
  worst case before bitmap; dynamics 3×18 B batched ≈ 30 kB/s; trivial for FS
  (≈1.2 MB/s usable).

## Versioning

`VER` (framing) and `schema_version` (frame) are independent. Host refuses a frame
`schema_version` it does not implement and logs it; it tolerates unknown
`frame_type` by skipping via `LEN`.
