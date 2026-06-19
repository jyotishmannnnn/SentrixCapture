/* sentrix_frame.h - on-wire raw frame contract (firmware + host decoder).
 *
 * Count-agnostic, sensor_id-keyed. NO position, NO finger, NO Layout-B constant
 * appears here. n_mag / n_dyn come from the descriptor at runtime. Bump
 * SENTRIX_FRAME_SCHEMA_VERSION and the JSON schema together if this changes.
 *
 * Endianness: little-endian on the wire. Floats are IEEE-754 binary32.
 * Framing (magic/len/crc) is defined in docs/USB_PROTOCOL.md, not here.
 */
#ifndef SENTRIX_FRAME_H
#define SENTRIX_FRAME_H

#include <stdint.h>

#define SENTRIX_FRAME_SCHEMA_VERSION 1u

/* sensor_id is a fixed-width opaque token on the wire (the descriptor maps it to
 * the human-readable id like "m07"). 2 bytes supports 65535 sensors -> humanoid
 * skin scale. The host resolves wire_id -> descriptor sensor_id via the manifest. */
typedef uint16_t sentrix_sensor_id_t;

typedef enum {
    SENTRIX_FRAME_FIELD  = 0x01,
    SENTRIX_FRAME_DYN    = 0x02,
    SENTRIX_FRAME_SYNC   = 0x03,
    SENTRIX_FRAME_HEALTH = 0x04
} sentrix_frame_type_t;

/* Per-sensor status bits */
#define SENTRIX_ST_SATURATED (1u << 0)
#define SENTRIX_ST_OVERFLOW  (1u << 1)
#define SENTRIX_ST_COMM_ERR  (1u << 2)
#define SENTRIX_ST_STALE     (1u << 3)

#pragma pack(push, 1)

/* Common header prefix for every frame on the wire (after the transport framing). */
typedef struct {
    uint8_t  frame_type;       /* sentrix_frame_type_t */
    uint8_t  schema_version;   /* SENTRIX_FRAME_SCHEMA_VERSION */
    uint16_t descriptor_version; /* numeric handle; full id resolved via manifest */
    uint32_t calib_version;
    uint64_t frame_id;         /* monotonic per stream */
    uint64_t t_capture_us;     /* device-local us at MEASUREMENT LATCH, not read-out */
} sentrix_frame_hdr_t;

typedef struct {
    sentrix_sensor_id_t sensor_id;
    float    bx;               /* RAW ABSOLUTE field, un-zeroed (uT) */
    float    by;
    float    bz;
    float    temp_c;
    uint8_t  status;           /* SENTRIX_ST_* */
} sentrix_mag_sample_t;

typedef struct {
    sentrix_frame_hdr_t hdr;   /* frame_type = SENTRIX_FRAME_FIELD */
    uint64_t trigger_id;       /* I3C broadcast latch group */
    uint16_t n_mag;            /* from descriptor */
    uint8_t  range_flag;
    uint8_t  _pad;
    /* followed by: sentrix_mag_sample_t samples[n_mag];
     *              then a validity bitmap: ceil(n_mag/8) bytes (1=valid) */
} sentrix_field_frame_hdr_t;

typedef struct {
    sentrix_sensor_id_t sensor_id;
    float    ax;
    float    ay;
    float    az;
    uint32_t dt_us;            /* offset from hdr.t_capture_us for FIFO batches */
} sentrix_dyn_sample_t;

typedef struct {
    sentrix_frame_hdr_t hdr;   /* frame_type = SENTRIX_FRAME_DYN */
    uint16_t n_dyn;
    uint16_t _pad;
    /* followed by: sentrix_dyn_sample_t samples[n_dyn]; then validity bitmap */
} sentrix_dyn_frame_hdr_t;

typedef struct {
    sentrix_frame_hdr_t hdr;   /* frame_type = SENTRIX_FRAME_SYNC; calib/desc may be 0 */
    uint64_t strobe_seq;
    uint8_t  edge;             /* 0 = rising, 1 = falling */
    uint8_t  _pad[7];
} sentrix_sync_frame_t;

typedef struct {
    sentrix_frame_hdr_t hdr;   /* frame_type = SENTRIX_FRAME_HEALTH */
    int16_t  die_temp_c_x100;  /* centi-degrees C */
    uint16_t supply_mv;
    uint32_t usb_overruns;
    uint32_t usb_underruns;
    uint32_t buffer_highwater;
    uint64_t uptime_us;
    uint16_t n_buses;
    uint16_t _pad;
    /* followed by: uint32_t bus_errors[n_buses]; then dropout bitmap ceil(n_sensors/8) */
} sentrix_health_frame_hdr_t;

#pragma pack(pop)

#endif /* SENTRIX_FRAME_H */
