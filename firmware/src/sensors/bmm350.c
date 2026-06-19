/* bmm350.c - raw magnetometer read. No baseline subtraction, no calibration. */
#include "sensors/bmm350.h"

static int rd(i2c_inst_t *bus, uint8_t addr, uint8_t reg, uint8_t *buf, size_t n) {
    if (i2c_write_blocking(bus, addr, &reg, 1, true) < 0) return -1;
    return i2c_read_blocking(bus, addr, buf, n, false) < 0 ? -1 : 0;
}

static int32_t s24(const uint8_t *p) {  /* LSB-first 24-bit two's complement */
    int32_t v = (int32_t)p[0] | ((int32_t)p[1] << 8) | ((int32_t)p[2] << 16);
    if (v & 0x00800000) v |= 0xFF000000;
    return v;
}

int bmm350_init(i2c_inst_t *bus, uint8_t addr) {
    uint8_t id = 0;
    if (rd(bus, addr, BMM350_REG_CHIP_ID, &id, 1) || id != BMM350_CHIP_ID) return -1;
    uint8_t cmd[2] = {BMM350_REG_PMU_CMD, BMM350_PMU_NORMAL};
    return i2c_write_blocking(bus, addr, cmd, 2, false) < 0 ? -1 : 0;
}

int bmm350_read(i2c_inst_t *bus, uint8_t addr, float out[3], float *temp_c) {
    uint8_t b[12];                       /* X(3) Y(3) Z(3) T(3) */
    if (rd(bus, addr, BMM350_REG_DATA_X, b, sizeof(b))) return -1;
    out[0] = (float)s24(b + 0) * BMM350_UT_PER_LSB;
    out[1] = (float)s24(b + 3) * BMM350_UT_PER_LSB;
    out[2] = (float)s24(b + 6) * BMM350_UT_PER_LSB;
    if (temp_c) *temp_c = (float)s24(b + 9) * 0.00125f;   /* refine scale on-target */
    return 0;
}
