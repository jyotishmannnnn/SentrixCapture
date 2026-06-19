/* config.c - default Mark2_v1-ish bring-up descriptor. On real hardware this is
 * loaded from a flash region (written at provisioning); the static table here is
 * the power-on default so the board streams without a host push. Bus assignment is
 * illustrative (two HW I2C buses + PIO buses needed for the full 21 — see DESKTOP/
 * FIRMWARE docs); wire_id order MUST match the host descriptor's magnetic order. */
#include "config.h"

/* Minimal 2-sensor default for first bring-up; extend to the full Layout B map
 * once the PIO I3C buses are validated. */
static const sensor_cfg_t MAG[] = {
    { SENS_BMM350, i2c0, 0x14, 0 },
    { SENS_BMM350, i2c0, 0x15, 1 },
};
static const sensor_cfg_t DYN[] = {
    { SENS_LIS2DW12, i2c1, 0x18, 0 },
};

static const device_config_t CFG = {
    .descriptor_version = 0,      /* set to the host handle for the active revision */
    .calib_version = 1,
    .n_mag = (uint16_t)(sizeof(MAG) / sizeof(MAG[0])),
    .n_dyn = (uint16_t)(sizeof(DYN) / sizeof(DYN[0])),
    .mag = MAG, .dyn = DYN,
    .odr_field_hz = 400.0f, .odr_dyn_hz = 1600.0f, .strobe_hz = 100.0f,
};

const device_config_t *config_active(void) { return &CFG; }
