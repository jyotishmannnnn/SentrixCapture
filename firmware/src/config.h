/* config.h - minimal topology descriptor in flash. The firmware needs only the
 * bus map + sensor count + wire ids; the RICH spatial descriptor lives host-side,
 * so a geometry-only layout change needs no firmware rebuild. */
#ifndef SENTRIX_CONFIG_H
#define SENTRIX_CONFIG_H
#include <stdint.h>
#include "hardware/i2c.h"

typedef enum { SENS_BMM350 = 0, SENS_LIS2DW12 = 1 } sensor_kind_t;

typedef struct {
    sensor_kind_t kind;
    i2c_inst_t   *bus;
    uint8_t       addr;
    uint16_t      wire_id;     /* per-modality u16 index, == host WireMap order */
} sensor_cfg_t;

typedef struct {
    uint16_t descriptor_version;   /* numeric handle; full id via host manifest */
    uint32_t calib_version;
    uint16_t n_mag;
    uint16_t n_dyn;
    const sensor_cfg_t *mag;       /* n_mag entries, in wire order */
    const sensor_cfg_t *dyn;       /* n_dyn entries, in wire order */
    float    odr_field_hz;
    float    odr_dyn_hz;
    float    strobe_hz;
} device_config_t;

/* Returns the active config (read from flash on real hw; static default here). */
const device_config_t *config_active(void);

#endif
