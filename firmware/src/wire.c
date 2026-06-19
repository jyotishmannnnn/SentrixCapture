/* wire.c - framing + CRC32 + frame builders. Mirrors sentrix_contracts.wire and
 * the byte layout pinned by tests/test_firmware_parity.py. RP2350 is little-endian,
 * so the #pragma pack(1) structs serialize directly with memcpy. */
#include "wire.h"
#include <string.h>

/* --- zlib-compatible CRC32 (reflected, table-on-the-fly) --- */
uint32_t sentrix_crc32(const uint8_t *data, size_t len) {
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int k = 0; k < 8; k++)
            crc = (crc >> 1) ^ (0xEDB88320u & (uint32_t)(-(int32_t)(crc & 1)));
    }
    return crc ^ 0xFFFFFFFFu;
}

size_t sentrix_frame_packet(uint8_t *out, const uint8_t *payload, uint16_t payload_len) {
    size_t o = 0;
    out[o++] = SENTRIX_WIRE_MAGIC0;
    out[o++] = SENTRIX_WIRE_MAGIC1;
    /* CRC covers VER..payload (head), matching the host. */
    size_t head_start = o;
    out[o++] = SENTRIX_WIRE_FRAMING_VERSION;
    out[o++] = (uint8_t)(payload_len & 0xFF);
    out[o++] = (uint8_t)((payload_len >> 8) & 0xFF);
    memcpy(out + o, payload, payload_len);
    o += payload_len;
    uint32_t crc = sentrix_crc32(out + head_start, (size_t)(3 + payload_len));
    out[o++] = (uint8_t)(crc & 0xFF);
    out[o++] = (uint8_t)((crc >> 8) & 0xFF);
    out[o++] = (uint8_t)((crc >> 16) & 0xFF);
    out[o++] = (uint8_t)((crc >> 24) & 0xFF);
    return o;
}

static size_t bitmap_bytes(uint16_t n) { return (size_t)((n + 7) / 8); }

size_t sentrix_build_field(uint8_t *out, size_t out_cap,
                           const sentrix_frame_hdr_t *hdr, uint64_t trigger_id,
                           const sentrix_mag_sample_t *samples, uint16_t n_mag,
                           const uint8_t *valid, uint8_t range_flag) {
    /* payload = field_frame_hdr (36) + n_mag*19 + bitmap */
    size_t payload_len = sizeof(sentrix_field_frame_hdr_t)
                       + (size_t)n_mag * sizeof(sentrix_mag_sample_t)
                       + bitmap_bytes(n_mag);
    if (payload_len + 9 > out_cap) return 0;

    /* Build payload in place after the 5-byte framing prefix to avoid a temp. */
    uint8_t *p = out + 5;
    sentrix_field_frame_hdr_t fh;
    fh.hdr = *hdr;
    fh.hdr.frame_type = SENTRIX_FRAME_FIELD;
    fh.hdr.schema_version = SENTRIX_FRAME_SCHEMA_VERSION;
    fh.trigger_id = trigger_id;
    fh.n_mag = n_mag;
    fh.range_flag = range_flag;
    fh._pad = 0;
    memcpy(p, &fh, sizeof(fh));
    size_t off = sizeof(fh);
    memcpy(p + off, samples, (size_t)n_mag * sizeof(sentrix_mag_sample_t));
    off += (size_t)n_mag * sizeof(sentrix_mag_sample_t);
    size_t nb = bitmap_bytes(n_mag);
    if (valid) memcpy(p + off, valid, nb);
    else { for (size_t i = 0; i < nb; i++) p[off + i] = 0xFF; /* trim spare top bits */
           if (n_mag % 8) p[off + nb - 1] = (uint8_t)((1u << (n_mag % 8)) - 1); }
    off += nb;

    /* Now finalize framing (prefix + CRC) around the in-place payload. */
    uint8_t tmp[5];
    tmp[0] = SENTRIX_WIRE_MAGIC0; tmp[1] = SENTRIX_WIRE_MAGIC1;
    tmp[2] = SENTRIX_WIRE_FRAMING_VERSION;
    tmp[3] = (uint8_t)(off & 0xFF); tmp[4] = (uint8_t)((off >> 8) & 0xFF);
    memcpy(out, tmp, 5);
    uint32_t crc = sentrix_crc32(out + 2, 3 + off);
    uint8_t *c = out + 5 + off;
    c[0] = (uint8_t)(crc & 0xFF); c[1] = (uint8_t)((crc >> 8) & 0xFF);
    c[2] = (uint8_t)((crc >> 16) & 0xFF); c[3] = (uint8_t)((crc >> 24) & 0xFF);
    return 5 + off + 4;
}

size_t sentrix_build_sync(uint8_t *out, size_t out_cap, uint64_t t_capture_us,
                          uint64_t strobe_seq, uint8_t edge) {
    if (sizeof(sentrix_sync_frame_t) + 9 > out_cap) return 0;
    sentrix_sync_frame_t s;
    memset(&s, 0, sizeof(s));
    s.hdr.frame_type = SENTRIX_FRAME_SYNC;
    s.hdr.schema_version = SENTRIX_FRAME_SCHEMA_VERSION;
    s.hdr.t_capture_us = t_capture_us;
    s.strobe_seq = strobe_seq;
    s.edge = edge;
    return sentrix_frame_packet(out, (const uint8_t *)&s, (uint16_t)sizeof(s));
}
