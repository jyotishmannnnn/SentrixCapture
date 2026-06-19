/* acquire.h - sensor scheduler + frame assembly. */
#ifndef SENTRIX_ACQUIRE_H
#define SENTRIX_ACQUIRE_H
#include <stddef.h>
#include <stdint.h>
#include "config.h"

void   acquire_init(const device_config_t *cfg);
/* Read all magnetic sensors at one latch instant, assemble a framed FIELD packet
 * into out; returns packet length (0 on overflow). Timestamp is taken at latch. */
size_t acquire_field(const device_config_t *cfg, uint8_t *out, size_t out_cap,
                     uint64_t now_us, uint64_t frame_id);

#endif
