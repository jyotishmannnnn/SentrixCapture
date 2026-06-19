/* acquire.c - poll sensors and build raw field frames.
 *
 * On real hardware the latch is an I3C broadcast trigger so all sensors sample on
 * one edge (<50 us intra-array skew); the round-robin read-back below then DMAs the
 * results. The timestamp is taken at the latch, never at read-out. Raw absolute
 * field only — no baseline, no calibration applied here. */
#include "acquire.h"
#include "wire.h"
#include "sensors/bmm350.h"
#include "sensors/lis2dw12.h"
#include "health.h"

#define MAX_MAG 64

void acquire_init(const device_config_t *cfg) {
    for (uint16_t i = 0; i < cfg->n_mag; i++)
        if (bmm350_init(cfg->mag[i].bus, cfg->mag[i].addr) != 0)
            health_bus_error(i);
    for (uint16_t i = 0; i < cfg->n_dyn; i++)
        lis2dw12_init(cfg->dyn[i].bus, cfg->dyn[i].addr);
}

size_t acquire_field(const device_config_t *cfg, uint8_t *out, size_t out_cap,
                     uint64_t now_us, uint64_t frame_id) {
    if (cfg->n_mag > MAX_MAG) return 0;
    sentrix_mag_sample_t samples[MAX_MAG];
    uint8_t valid[(MAX_MAG + 7) / 8];
    for (size_t i = 0; i < sizeof(valid); i++) valid[i] = 0;

    for (uint16_t i = 0; i < cfg->n_mag; i++) {
        float b[3], t;
        sentrix_mag_sample_t *s = &samples[i];
        s->sensor_id = cfg->mag[i].wire_id;
        s->status = 0;
        if (bmm350_read(cfg->mag[i].bus, cfg->mag[i].addr, b, &t) == 0) {
            s->bx = b[0]; s->by = b[1]; s->bz = b[2]; s->temp_c = t;
            valid[i >> 3] |= (uint8_t)(1u << (i & 7));
        } else {
            s->bx = s->by = s->bz = s->temp_c = 0.0f;
            s->status = SENTRIX_ST_COMM_ERR;
            health_bus_error(i);
        }
    }

    sentrix_frame_hdr_t hdr;
    hdr.frame_type = SENTRIX_FRAME_FIELD;
    hdr.schema_version = SENTRIX_FRAME_SCHEMA_VERSION;
    hdr.descriptor_version = cfg->descriptor_version;
    hdr.calib_version = cfg->calib_version;
    hdr.frame_id = frame_id;
    hdr.t_capture_us = now_us;
    return sentrix_build_field(out, out_cap, &hdr, frame_id, samples,
                               cfg->n_mag, valid, 0);
}
