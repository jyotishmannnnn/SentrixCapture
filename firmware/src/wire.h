/* wire.h - USB framing + CRC32 + frame builders. CONTRACT-CRITICAL: output must
 * be byte-identical to sentrix_contracts.wire (host). */
#ifndef SENTRIX_WIRE_H
#define SENTRIX_WIRE_H
#include <stddef.h>
#include <stdint.h>
#include "sentrix_frame.h"

#define SENTRIX_WIRE_MAGIC0 0x5A
#define SENTRIX_WIRE_MAGIC1 0x78
#define SENTRIX_WIRE_FRAMING_VERSION 1u

/* zlib-compatible CRC32 (reflected poly 0xEDB88320, init/final 0xFFFFFFFF). */
uint32_t sentrix_crc32(const uint8_t *data, size_t len);

/* Wrap `payload` as MAGIC|VER|LEN|payload|CRC32 into `out` (must hold
 * payload_len + 9). Returns total packet length. */
size_t sentrix_frame_packet(uint8_t *out, const uint8_t *payload, uint16_t payload_len);

/* Build a complete framed FIELD packet into `out`. `samples` length == n_mag,
 * `valid` is an n_mag-bit little-endian bitmap (NULL => all valid). Returns packet
 * length, or 0 if it would exceed `out_cap`. */
size_t sentrix_build_field(uint8_t *out, size_t out_cap,
                           const sentrix_frame_hdr_t *hdr, uint64_t trigger_id,
                           const sentrix_mag_sample_t *samples, uint16_t n_mag,
                           const uint8_t *valid, uint8_t range_flag);

size_t sentrix_build_sync(uint8_t *out, size_t out_cap, uint64_t t_capture_us,
                          uint64_t strobe_seq, uint8_t edge);

#endif /* SENTRIX_WIRE_H */
