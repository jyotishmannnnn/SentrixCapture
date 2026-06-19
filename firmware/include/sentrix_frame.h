/* sentrix_frame.h - on-wire raw frame contract (VENDORED from
 * contracts/c/sentrix_frame.h; keep byte-identical). Little-endian, packed.
 * Parity with the host codec (sentrix_contracts.wire) is pinned by the host
 * test tests/test_firmware_parity.py. */
#ifndef SENTRIX_FRAME_H
#define SENTRIX_FRAME_H
#include <stdint.h>

#define SENTRIX_FRAME_SCHEMA_VERSION 1u
typedef uint16_t sentrix_sensor_id_t;

typedef enum {
    SENTRIX_FRAME_FIELD  = 0x01,
    SENTRIX_FRAME_DYN    = 0x02,
    SENTRIX_FRAME_SYNC   = 0x03,
    SENTRIX_FRAME_HEALTH = 0x04
} sentrix_frame_type_t;

#define SENTRIX_ST_SATURATED (1u << 0)
#define SENTRIX_ST_OVERFLOW  (1u << 1)
#define SENTRIX_ST_COMM_ERR  (1u << 2)
#define SENTRIX_ST_STALE     (1u << 3)

#pragma pack(push, 1)
typedef struct {
    uint8_t  frame_type;
    uint8_t  schema_version;
    uint16_t descriptor_version;
    uint32_t calib_version;
    uint64_t frame_id;
    uint64_t t_capture_us;        /* at measurement latch, not read-out */
} sentrix_frame_hdr_t;            /* 24 */

typedef struct {
    sentrix_sensor_id_t sensor_id;
    float bx, by, bz, temp_c;     /* RAW ABSOLUTE, un-zeroed (uT / degC) */
    uint8_t status;
} sentrix_mag_sample_t;           /* 19 */

typedef struct {
    sentrix_frame_hdr_t hdr;      /* frame_type = FIELD */
    uint64_t trigger_id;
    uint16_t n_mag;
    uint8_t  range_flag;
    uint8_t  _pad;
    /* sentrix_mag_sample_t samples[n_mag]; then validity bitmap ceil(n_mag/8) */
} sentrix_field_frame_hdr_t;      /* 36 */

typedef struct {
    sentrix_sensor_id_t sensor_id;
    float ax, ay, az;
    uint32_t dt_us;
} sentrix_dyn_sample_t;           /* 18 */

typedef struct {
    sentrix_frame_hdr_t hdr;      /* frame_type = DYN */
    uint16_t n_dyn;
    uint16_t _pad;
} sentrix_dyn_frame_hdr_t;        /* 28 */

typedef struct {
    sentrix_frame_hdr_t hdr;      /* frame_type = SYNC */
    uint64_t strobe_seq;
    uint8_t  edge;                /* 0 rising, 1 falling */
    uint8_t  _pad[7];
} sentrix_sync_frame_t;           /* 40 */

typedef struct {
    sentrix_frame_hdr_t hdr;      /* frame_type = HEALTH */
    int16_t  die_temp_c_x100;
    uint16_t supply_mv;
    uint32_t usb_overruns;
    uint32_t usb_underruns;
    uint32_t buffer_highwater;
    uint64_t uptime_us;
    uint16_t n_buses;
    uint16_t _pad;
    /* uint32_t bus_errors[n_buses]; then dropout bitmap */
} sentrix_health_frame_hdr_t;     /* 52 */
#pragma pack(pop)

#endif /* SENTRIX_FRAME_H */
