/* health.h - error counters + status frame assembly. */
#ifndef SENTRIX_HEALTH_H
#define SENTRIX_HEALTH_H
#include <stddef.h>
#include <stdint.h>

void   health_init(uint16_t n_buses);
void   health_bus_error(uint16_t bus);
void   health_usb_overrun(void);
void   health_set_die_temp(float c);
/* Build a framed HEALTH packet into out; returns length. */
size_t health_build(uint8_t *out, size_t out_cap, uint64_t now_us, uint32_t calib_version);

#endif
