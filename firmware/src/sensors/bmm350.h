/* bmm350.h - Bosch BMM350 TMR magnetometer. Raw read only (NO calibration). */
#ifndef SENTRIX_BMM350_H
#define SENTRIX_BMM350_H
#include <stdint.h>
#include "hardware/i2c.h"

#define BMM350_ADDR_LOW   0x14
#define BMM350_ADDR_HIGH  0x15
#define BMM350_REG_CHIP_ID 0x00
#define BMM350_REG_PMU_CMD 0x06
#define BMM350_REG_DATA_X  0x31   /* 24-bit signed per axis, LSB-first, X,Y,Z,T */
#define BMM350_PMU_NORMAL  0x01
#define BMM350_CHIP_ID     0x33
/* Datasheet field LSB (uT/LSB) after 24-bit -> field conversion; refine on-target. */
#define BMM350_UT_PER_LSB  0.0625f

int  bmm350_init(i2c_inst_t *bus, uint8_t addr);
/* Read one sample into out[3] = {bx,by,bz} uT and *temp_c. Returns 0 on success. */
int  bmm350_read(i2c_inst_t *bus, uint8_t addr, float out[3], float *temp_c);

#endif
