/* lis2dw12.h - ST LIS2DW12 accelerometer (high-bandwidth dynamics channel). */
#ifndef SENTRIX_LIS2DW12_H
#define SENTRIX_LIS2DW12_H
#include <stdint.h>
#include "hardware/i2c.h"

#define LIS2DW12_ADDR        0x18
#define LIS2DW12_REG_WHOAMI  0x0F
#define LIS2DW12_WHOAMI      0x44
#define LIS2DW12_REG_CTRL1   0x20
#define LIS2DW12_REG_OUT_X_L 0x28   /* 14-bit left-justified, LSB-first XYZ */
#define LIS2DW12_G_PER_LSB   (0.000244f)   /* +/-2g, 14-bit, high-perf */

int lis2dw12_init(i2c_inst_t *bus, uint8_t addr);
int lis2dw12_read(i2c_inst_t *bus, uint8_t addr, float out[3]);

#endif
