/* lis2dw12.c - raw accel read (1.6 kHz high-perf). FIFO batching is a bring-up TODO. */
#include "sensors/lis2dw12.h"

static int rd(i2c_inst_t *bus, uint8_t addr, uint8_t reg, uint8_t *buf, size_t n) {
    if (i2c_write_blocking(bus, addr, &reg, 1, true) < 0) return -1;
    return i2c_read_blocking(bus, addr, buf, n, false) < 0 ? -1 : 0;
}

int lis2dw12_init(i2c_inst_t *bus, uint8_t addr) {
    uint8_t id = 0;
    if (rd(bus, addr, LIS2DW12_REG_WHOAMI, &id, 1) || id != LIS2DW12_WHOAMI) return -1;
    /* CTRL1 = ODR 1600 Hz high-performance (0x94: ODR=1001, MODE=01, LP=00). */
    uint8_t c1[2] = {LIS2DW12_REG_CTRL1, 0x94};
    return i2c_write_blocking(bus, addr, c1, 2, false) < 0 ? -1 : 0;
}

int lis2dw12_read(i2c_inst_t *bus, uint8_t addr, float out[3]) {
    uint8_t b[6];
    if (rd(bus, addr, LIS2DW12_REG_OUT_X_L, b, sizeof(b))) return -1;
    for (int i = 0; i < 3; i++) {
        int16_t raw = (int16_t)((uint16_t)b[2 * i] | ((uint16_t)b[2 * i + 1] << 8));
        out[i] = (float)(raw >> 2) * LIS2DW12_G_PER_LSB;   /* 14-bit left-justified */
    }
    return 0;
}
